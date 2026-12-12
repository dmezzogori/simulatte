"""C missions, pick columns and the lanes of a generated area (companion A-13, A-20, A-21, A-31, A-33, A-34, C-05,
F-08, F-10, F-13, T-04 to T-07; plan 3b Task 43; acceptance AC-06 to AC-09, AC-20, AC-36; Review Focus 5).

The missions are decided by the test policies (`policies.py`), by scripted slots, or given through the fleets'
commands, which run the plant's rules; the lane cases of AC-07 give theirs under plan 1's rules (``MissionRules``),
since they test the lanes, not the plant's rules.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import simpy

from simulatte.events import DomainEvent
from simulatte.failures import RunFailure
from simulatte.intralogistics.control import Assign, InvalidDecision, Stay
from simulatte.intralogistics.dock import Truck
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveStarted,
    MissionConfirmed,
    ServicePhase,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TruckDeparted,
)
from simulatte.intralogistics.fleet import MissionRules
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, create_pallet
from simulatte.intralogistics.plant import (
    MISSIONS_C_TRIGGERS,
    PLANT_RULE_IDS,
    AssignArea,
    ColumnDone,
    OrderAssigned,
    OrderCompleted,
    Plant,
    PlantTrigger,
    PlantView,
    TruckAdmitted,
)
from simulatte.intralogistics.policies import NearestParking
from tests.intralogistics.plant.policies import AssignmentNearest
from tests.intralogistics.plant.support import (
    Assigning,
    IdleSlot,
    PlantInvariants,
    checked_run,
    order_by_id,
    plant_with,
    recorded,
    sr01_config,
    timed_order,
)

STEPS = 200_000
SEED = 9950220
"""The first seed of this module's runs (test_trucks holds 9950200 to 9950219)."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


def stock(plant: Plant, count: int, sku: str = "S1") -> list[Pallet]:
    """`count` pallets of `sku` in the slots of rack 0 at level 0, by span, then place, then side."""
    rack = plant.racks[0]
    slots = [rack.slot(span, place, side, 0) for span in range(2) for place in range(3) for side in ("left", "right")]
    return [create_pallet(slot, plant.coordinator.skus[sku]) for slot in slots[:count]]


def until_done(env: simpy.Environment, mission: Mission, field: str = "concluded_at") -> Iterator[simpy.Event]:
    while getattr(mission, field) is None:
        yield env.timeout(0.5)


def moves(plant: Plant) -> list[AgvMoveStarted]:
    return recorded(plant, AgvMoveStarted)


# --- AC-06, A-13, A-20, T-02 ---------------------------------------------------------------------------------------


def test_ac06_a_new_order_behind_a_vehicle_still_in_the_row() -> None:
    """AC-06, A-13, A-20, A-22, T-02, T-03 (orders of one pallet; fleet C slowed to 0.02 m/s loaded, so that it leaves
    row 3 slowly): order 1's last C pick-up, at (3, 11), frees ``area-0.0`` with C-1 still in row 3 and order 1's truck
    at the dock. Assigning order 2 to the area at that instant is valid, and its B mission to (3, 11) is confirmed in
    the same round. B-1 arrives with its pallet while C-1 is in the row and waits for the row's zone on ``B:4``, the
    node before the junction ``B:3``, until C-1 has left the row's access node; it enters row 3 only then. Order 1 stays
    in the dock's queue until its truck leaves; order 2's truck, in the yard from 1001, queues behind it and enters at
    that departure."""
    config = sr01_config().with_overrides({"fleets.C.v_loaded": 0.02, "run.seed": SEED})
    rows = [timed_order(1, 600.0, (("S1", 1),), arrival=1000.0), timed_order(2, 601.0, (("S1", 1),), arrival=1001.0)]
    plant: Plant

    class Area:
        listens = frozenset({PlantTrigger.ORDER_ISSUED, PlantTrigger.AREA_FREED})

        def decide(self, view: PlantView) -> AssignArea | None:
            first, *rest = plant.orders()
            if first.assignment is None:
                return AssignArea(first, plant.areas[0])
            raised = {trigger for trigger, _ in view.raised()}
            if rest and rest[0].assignment is None and PlantTrigger.AREA_FREED in raised:
                seen["freed"] = (view.now, plant.fleets["C"].vehicles[0].current_node.id, first.truck is not None)
                return AssignArea(rest[0], plant.areas[0])
            return None

    seen: dict[str, Any] = {}
    plant = plant_with(config, rows, area_assignment=Area())
    env = plant.env
    invariants = PlantInvariants(plant)
    started = moves(plant)
    waits: list[TrafficWaitStarted] = recorded(plant, TrafficWaitStarted)
    ended: list[TrafficWaitEnded] = recorded(plant, TrafficWaitEnded)
    assigned: list[OrderAssigned] = recorded(plant, OrderAssigned)
    admitted: list[TruckAdmitted] = recorded(plant, TruckAdmitted)
    departed: list[TruckDeparted] = recorded(plant, TruckDeparted)
    confirmed: list[MissionConfirmed] = recorded(plant, MissionConfirmed)
    b = plant.fleets["B"].vehicles[0]
    at: dict[float, str] = {}
    queues: list[tuple[str, tuple[str, ...]]] = []

    def where(event: TrafficWaitStarted) -> None:
        if event.agv == "B-1":
            at[float(event.t)] = b.current_node.id

    def queue(event: DomainEvent) -> None:
        queues.append((type(event).__name__, tuple(o.id for o in plant.coordinator.dock_queue(plant.docks[0]))))

    env.bus.subscribe(where, (TrafficWaitStarted,))
    env.bus.subscribe(queue, (OrderAssigned, TruckDeparted, OrderCompleted))
    checked_run(plant, steps=STEPS, until=3000.0)()
    assert env.failure is None and invariants.checked > 0

    first, second = plant.orders()
    freed_at, c_node, truck_there = seen["freed"]
    assert c_node == "SA0.0:3.11" and truck_there
    assert [(e.t, e.order, e.area) for e in assigned][1] == (freed_at, "order-2", "area-0.0")
    (b_mission,) = [e for e in confirmed if e.agv == "B-1" and e.t == freed_at]
    assert b_mission.destination == plant.areas[0].position(2, 10).id
    left = next(e.t for e in started if e.agv == "C-1" and (e.from_node, e.to_node) == ("SA0.0:3.out", "C:3"))
    (wait,) = [e for e in waits if e.agv == "B-1" and "lane:SA0.0:3" in e.resources]
    assert at[float(wait.t)] == "B:4" and freed_at < wait.t < left
    end = next(e for e in ended if e.agv == "B-1" and e.t >= wait.t)
    entered = next(e.t for e in started if e.agv == "B-1" and e.to_node == "SA0.0:3.in" and e.t > wait.t)
    assert left <= end.t <= entered
    # T-02, T-03: order 2's truck waited in the yard behind order 1's, still in the queue until it left
    assert queues[:4] == [
        ("OrderAssigned", ("order-1",)),
        ("OrderAssigned", ("order-1", "order-2")),
        ("TruckDeparted", ("order-1", "order-2")),
        ("OrderCompleted", ("order-2",)),
    ]
    (leaving,) = [e for e in departed if e.truck == "truck-order-1"]
    assert [(e.t, e.order) for e in admitted] == [(1000.0, "order-1"), (leaving.t, "order-2")]
    assert second.actual_arrival == 1001.0 and second.entered_at == leaving.t == first.loading_end
    assert first.completed and second.completed


# --- AC-07, A-20 to A-22: the lanes of a generated area -------------------------------------------------------------


def lanes_plant(seed: int, **overrides: Any) -> Plant:
    """SR-01 (with `overrides`) and no orders: the slots idle but for ``NearestParking``, the fleets under plan 1's
    rules, so that missions can be scripted to any position."""
    config = sr01_config().with_overrides({"run.seed": seed, **overrides})
    plant = plant_with(config, (), area_assignment=IdleSlot(), missions_ab=IdleSlot(), missions_c=IdleSlot())
    for fleet in plant.fleets.values():
        fleet.rules = MissionRules()
    return plant


def test_ac07_a_b_and_a_c_vehicle_for_one_row() -> None:
    """AC-07 (a), A-20, A-22 (SR-01's network, ``WaitOnly``): B-1 drops off at (2, 10) while C-1 is sent to pick up at
    (2, 11): the row admits one vehicle at a time, and C-1, arriving while B-1 is in the row, waits for the row's zone
    on ``C:1``, the node before the junction ``C:2``, and enters only after B-1 has left by the access node it entered
    by."""
    plant = lanes_plant(SEED + 1)
    env, area = plant.env, plant.areas[0]
    invariants = PlantInvariants(plant)
    (pallet,) = stock(plant, 1)
    staged = create_pallet(area.position(1, 10), plant.coordinator.skus["S1"])
    started = moves(plant)
    waits: list[TrafficWaitStarted] = recorded(plant, TrafficWaitStarted)
    b, c = plant.fleets["B"].vehicles[0], plant.fleets["C"].vehicles[0]
    at: list[tuple[str, str, tuple[str, ...]]] = []
    env.bus.subscribe(lambda e: at.append((e.agv, plant_node(plant, e.agv), tuple(e.resources))), (TrafficWaitStarted,))

    def script() -> Iterator[simpy.Event]:
        dropping = plant.fleets["B"].assign(pallet, area.position(1, 9), b)
        while b.current_node.id != "SA0.0:2.1":  # B-1 in row 2
            yield env.timeout(0.1)
        truck = Truck(env=env, dock=plant.docks[0], capacity=1)
        loading = plant.fleets["C"].assign(staged, truck.positions[0], c)
        yield from until_done(env, dropping)
        yield from until_done(env, loading)

    env.process(script())
    checked_run(plant, steps=STEPS, until=400.0)()
    assert env.failure is None and invariants.checked > 0
    assert at == [("C-1", "C:1", ("lane:SA0.0:2", "C:1~C:2", "C:2"))]
    b_out = next(e.t for e in started if e.agv == "B-1" and e.from_node == "SA0.0:2.in" and e.to_node == "B:2")
    c_in = next(e.t for e in started if e.agv == "C-1" and e.to_node == "SA0.0:2.out")
    assert b_out <= c_in
    assert not [w for w in waits if w.agv == "B-1"]


def plant_node(plant: Plant, agv_id: str) -> str:
    agv = next(a for f in plant.fleets.values() for a in f.vehicles if a.id == agv_id)
    node = agv.current_node
    return "" if node is None else node.id


def test_ac07_three_vehicles_in_one_area() -> None:
    """AC-07 (b), A-20 (two B vehicles): B-1 drops off at (1, 11) while C-1 picks up at (3, 1) and B-2 enters row 2 to
    drop off at (2, 11): three vehicles in ``area-0.0`` at once, one per row, and no ``traffic.wait_started``."""
    plant = lanes_plant(SEED + 2, **{"fleets.N_B": 2, "network.parking_capacity.B": 2})
    env, area, rack = plant.env, plant.areas[0], plant.racks[0]
    invariants = PlantInvariants(plant)
    s1 = plant.coordinator.skus["S1"]
    first, second = (create_pallet(rack.slot(1, place, "left", 0), s1) for place in (2, 1))  # at W0:5 and W0:4
    staged = create_pallet(area.position(2, 0), s1)
    started = moves(plant)
    waits: list[TrafficWaitStarted] = recorded(plant, TrafficWaitStarted)
    b1, b2 = plant.fleets["B"].vehicles
    (c,) = plant.fleets["C"].vehicles
    rows: dict[int, set[str]] = {}
    inside: list[tuple[float, dict[str, int]]] = []

    def count(event: DomainEvent) -> None:
        if not rows:  # the lanes are resolved at activation
            rows.update({r: {node.id for node in lane.nodes} for r, lane in enumerate(area.lanes(), start=1)})
        found = {}
        for agv in (b1, b2, c):
            node = agv.current_node
            for r, nodes in rows.items():
                if node is not None and node.id in nodes:
                    found[agv.id] = r
        inside.append((float(event.t), found))

    env.bus.subscribe(count, (AgvMoveEnded,))
    missions: list[Mission] = []

    def script() -> Iterator[simpy.Event]:
        missions.append(plant.fleets["B"].assign(first, area.position(0, 10), b1))
        while not any(e.agv == "B-1" and (e.from_node, e.to_node) == ("B:4", "B:3") for e in started):  # loaded, down B
            yield env.timeout(0.1)
        missions.append(plant.fleets["B"].assign(second, area.position(1, 10), b2))
        yield env.timeout(15.0)
        truck = Truck(env=env, dock=plant.docks[0], capacity=1)
        missions.append(plant.fleets["C"].assign(staged, truck.positions[0], c))

    env.process(script())
    checked_run(plant, steps=STEPS, until=400.0)()
    assert env.failure is None and invariants.checked > 0
    assert all(m.concluded_at is not None for m in missions) and len(missions) == 3
    assert any(found == {"B-1": 1, "B-2": 2, "C-1": 3} for _, found in inside)
    assert waits == []


def test_ac07_a_b_vehicle_leaves_its_row_while_others_pass() -> None:
    """AC-07 (c), A-20, A-22 (three B vehicles): B-1 finishes its drop-off at (3, 11) while B-2 and B-3 are sent up
    backbone B past the junction ``B:3`` of row 3, both to rest on ``B:4`` (two places; before W72's fix B-3 rested
    on ``W0:out``, now an aisle's node and a service node): B-1 leaves the row by its left access node, the one it
    entered by, and nothing enters row 3 from the end of its drop-off until it has left the row."""
    plant = lanes_plant(SEED + 3, **{"fleets.N_B": 3, "network.parking_capacity.B": 3})
    env, area, rack = plant.env, plant.areas[0], plant.racks[0]
    invariants = PlantInvariants(plant)
    pallet = create_pallet(rack.slot(1, 2, "left", 0), plant.coordinator.skus["S1"])
    started = moves(plant)
    b1, b2, b3 = plant.fleets["B"].vehicles
    found: dict[str, Any] = {}

    def node(node_id: str) -> Any:
        return next(n for n in plant.fleets["B"].graph.nodes if n.id == node_id)

    def script() -> Iterator[simpy.Event]:
        mission = plant.fleets["B"].assign(pallet, area.position(2, 10), b1)
        yield from until_done(env, mission, "dropped_off_at")
        found["dropped"] = float(env.now)
        yield env.timeout(5.0)
        plant.fleets["B"].send(b2, node("B:4"), "rest")
        plant.fleets["B"].send(b3, node("B:4"), "rest")  # W0:out before W72's fix: an aisle's node, a service node

    env.process(script())
    checked_run(plant, steps=STEPS, until=300.0)()
    assert env.failure is None and invariants.checked > 0
    row = {n.id for n in area.lanes()[2].nodes}
    dropped = found["dropped"]
    out = next(e for e in started if e.agv == "B-1" and e.t >= dropped and e.from_node in row and e.to_node not in row)
    assert (out.from_node, out.to_node) == ("SA0.0:3.in", "B:3")
    passing = sorted(e.t for e in started if e.agv in ("B-2", "B-3") and e.from_node == "B:3")
    assert len(passing) == 2 and dropped < passing[0] and passing[-1] - out.t < 5.0
    assert not [e for e in started if e.agv != "B-1" and e.to_node in row and dropped <= e.t <= out.t]
    assert [b2.current_node.id, b3.current_node.id] == ["B:4", "B:4"]  # its two places


def test_ac07_a_path_through_an_occupied_position_is_refused() -> None:
    """AC-07 (d), A-21, F-25: a B mission answered by the missions slot whose in-row path crosses an occupied position,
    to (3, 11) behind a pallet at (3, 10), fails the run with ``invalid_decision``, rule ``lane_blocked`` (the holder's
    rule, before the plant's), companion id A-21; nothing is reserved."""
    config = sr01_config().replace("run.seed", SEED + 4)
    plant: Plant
    answered: list[Assign] = []

    class Across:
        listens = MISSIONS_C_TRIGGERS | {PlantTrigger.AREA_ASSIGNED}

        def decide(self, view: PlantView) -> Assign | None:
            if answered:
                return None
            (b,) = view.fleet_of("B").vehicles
            answered.append(Assign(pallet, plant.areas[0].position(2, 10), b))
            return answered[0]

    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 1),))], missions_ab=Across(), missions_c=IdleSlot())
    (pallet,) = stock(plant, 1)
    blocking = create_pallet(plant.areas[0].position(2, 9), plant.coordinator.skus["S1"])
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", "missions_ab", "lane_blocked")
    assert dict(diagnosis.inputs or {})["rule_id"] == PLANT_RULE_IDS["lane_blocked"] == "A-21"
    assert blocking.holder is plant.areas[0].position(2, 9)
    assert pallet.holder.exit_reserved_by is None and plant.areas[0].position(2, 10).reserved_by is None


# --- AC-08, AC-09, A-31 to A-33 ------------------------------------------------------------------------------------


def staging_plant(seed: int, rows: list[Any], **overrides: Any) -> Plant:
    """SR-01 (with `overrides`) and `rows`: ``ReleaseFirstFree`` assigns the areas, the missions slots are idle, so that
    the missions are given through the fleets' commands under the plant's rules."""
    config = sr01_config().with_overrides({"run.seed": seed, **overrides})
    return plant_with(config, rows, missions_ab=IdleSlot(), missions_c=IdleSlot())


def test_ac08_columns_open_by_history() -> None:
    """AC-08, A-31, A-32, A-33 (an order of 4, its truck at the dock): after the drop-offs at (3, 11), (2, 11) and
    (1, 11), and C's pick-up at (3, 11), ``drop_position`` is (3, 10): column 10 holds only row 3 of the order's
    expected positions, and (3, 11), free and used, is not offered again. The pick column stays 11, and
    ``pick_pallets`` lists (2, 11) then (1, 11), by decreasing row."""
    plant = staging_plant(SEED + 5, [timed_order(1, 600.0, (("S1", 4),), arrival=650.0)])
    env, area = plant.env, plant.areas[0]
    invariants = PlantInvariants(plant)
    pallets = stock(plant, 4)
    view = plant.coordinator.view
    (b,), (c,) = plant.fleets["B"].vehicles, plant.fleets["C"].vehicles
    found: dict[str, Any] = {}

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        (first,) = plant.orders()
        for pallet in pallets[:3]:
            yield from until_done(env, plant.fleets["B"].assign(pallet, view.drop_position(first), b))
        loading = plant.fleets["C"].assign(pallets[0], view.truck_position(first), c)
        yield from until_done(env, loading, "picked_up_at")
        found["after"] = (
            view.drop_position(first),
            [p for p in first.expected if first.column(p) == 10],
            first.used(area.position(2, 10)),
            area.position(2, 10).pallet,
            first.pick_column,
            view.pick_pallets(first),
        )

    env.process(script())
    checked_run(plant, steps=STEPS, until=1000.0)()
    assert env.failure is None and invariants.checked > 0
    assert found["after"] == (
        area.position(2, 9),
        [area.position(2, 9)],
        True,
        None,
        11,
        (pallets[1], pallets[2]),
    )


def test_ac09_the_third_pallet_still_on_board() -> None:
    """AC-09, A-31, A-33 (an order of 4, two B vehicles): with the drop-offs at (3, 11) and (2, 11) done and the third
    pallet on board towards (1, 11), a B mission to (3, 10), current (B-2) or queued after the third (B-1), fails
    ``wrong_position``. C picks the two pallets present; the pick column stays 11 until the third is picked, when
    ``column.done`` (11) is emitted and it becomes 10."""
    plant = staging_plant(
        SEED + 6,
        [timed_order(1, 600.0, (("S1", 4),), arrival=650.0)],
        **{"fleets.N_B": 2, "network.parking_capacity.B": 2},
    )
    env, area = plant.env, plant.areas[0]
    invariants = PlantInvariants(plant)
    pallets = stock(plant, 4)
    view = plant.coordinator.view
    b1, b2 = plant.fleets["B"].vehicles
    (c,) = plant.fleets["C"].vehicles
    done: list[ColumnDone] = recorded(plant, ColumnDone)
    found: dict[str, Any] = {"columns": []}

    def refused(call: Any) -> str:
        with pytest.raises(InvalidDecision) as error:
            call()
        return error.value.rule

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        (first,) = plant.orders()
        fleet = plant.fleets["B"]
        for pallet in pallets[:2]:
            yield from until_done(env, fleet.assign(pallet, view.drop_position(first), b1))
        third = fleet.assign(pallets[2], view.drop_position(first), b1)
        yield from until_done(env, third, "picked_up_at")
        found["on board"] = (third.dropped_off_at, b1.pallet is pallets[2], first.open_column)
        found["current"] = refused(lambda: fleet.assign(pallets[3], area.position(2, 9), b2))
        found["queued"] = refused(lambda: fleet.assign(pallets[3], area.position(2, 9), b1, after=third))
        for pallet in (pallets[0], pallets[1], None):
            if pallet is None:
                yield from until_done(env, third, "dropped_off_at")
                pallet = pallets[2]
            loading = plant.fleets["C"].assign(pallet, view.truck_position(first), c)
            yield from until_done(env, loading, "picked_up_at")
            found["columns"].append((pallet.id, first.pick_column, loading.picked_up_at))
            yield from until_done(env, loading)

    env.process(script())
    checked_run(plant, steps=STEPS, until=1200.0)()
    assert env.failure is None and invariants.checked > 0
    assert found["on board"] == (None, True, 11)
    assert (found["current"], found["queued"]) == ("wrong_position", "wrong_position")
    ids = [p.id for p in pallets[:3]]
    assert [(pallet, column) for pallet, column, _ in found["columns"]] == [(ids[0], 11), (ids[1], 11), (ids[2], 10)]
    assert [(e.t, e.order, e.area, e.column) for e in done] == [
        (approx(found["columns"][2][2]), "order-1", "area-0.0", 11)
    ]


# --- AC-20, T-05 to T-07 -------------------------------------------------------------------------------------------


def test_ac20_one_vehicle_inside_a_truck() -> None:
    """AC-20, T-05, T-06, T-07 (shared C, two C vehicles, an order of 2): C-1 and C-2 are given the two pallets when the
    truck enters; C-2 arrives loaded while C-1 is inside the truck and waits outside the dock node, on ``C:3``, for the
    dock's dead-end branch, claimed whole (``C:4`` and ``D0``, plan 1's network); one vehicle at a time is inside. The
    truck leaves at C-2's exit, 6.8 s after its drop-off, not at the drop-off; each C mission travels the 13.6 m of the
    truck bed once, 6.8 m in and 6.8 m out."""
    config = sr01_config().with_overrides({"fleets.N_C": 2, "network.parking_capacity.C": 2, "run.seed": SEED + 7})
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 2),))])
    env = plant.env
    invariants = PlantInvariants(plant)
    phases: list[ServicePhase] = recorded(plant, ServicePhase)
    departed: list[TruckDeparted] = recorded(plant, TruckDeparted)
    c1, c2 = plant.fleets["C"].vehicles
    waits: list[tuple[str, str, tuple[str, ...], float]] = []
    env.bus.subscribe(
        lambda e: waits.append((e.agv, plant_node(plant, e.agv), tuple(e.resources), float(e.t))), (TrafficWaitStarted,)
    )
    inside: list[tuple[float, str | None]] = []
    missions: dict[str, Mission] = {}

    def watch(event: DomainEvent) -> None:
        truck = plant.docks[0].truck
        if truck is not None:
            inside.append((float(event.t), None if truck.inside is None else truck.inside.id))
        for agv in (c1, c2):
            if agv.mission is not None:
                missions.setdefault(agv.id, agv.mission)

    env.bus.subscribe(watch, "*")
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert env.failure is None and invariants.checked > 0
    first, second = missions["C-1"], missions["C-2"]
    assert (first.confirmed_at, second.confirmed_at) == (1800.0, 1800.0)
    assert first.dropped_off_at is not None and second.dropped_off_at is not None
    (wait,) = [w for w in waits if w[0] == "C-2" and "D0" in w[2]]
    assert wait[:3] == ("C-2", "C:3", ("C:3~C:4", "C:4", "C:4~D0", "D0"))
    assert first.dropped_off_at - 4.0 - 6.8 < wait[3] < first.concluded_at
    assert {who for _, who in inside} == {None, "C-1", "C-2"}
    (leaving,) = departed
    assert leaving.t == approx(second.concluded_at) == approx(second.dropped_off_at + 6.8)
    assert leaving.t > second.dropped_off_at
    for mission in (first, second):
        bed = [(p.phase, p.distance) for p in phases if p.mission == mission.id and p.holder.startswith("truck")]
        assert bed == [("travel_in", 6.8), ("base", 0.0), ("travel_out", 6.8)]


def test_t06_the_bed_phases_have_the_loaded_and_the_unloaded_speed() -> None:
    """T-06 with a truck whose two halves differ in time: fleet C goes at 1 m/s loaded and 2 m/s unloaded, so
    ``travel_in`` (loaded) takes 6.8 s and ``travel_out`` (unloaded) 3.4 s over the same 6.8 m. A test with equal speeds
    cannot see the two phases swapped; the truck leaves 3.4 s after the drop-off."""
    config = sr01_config().with_overrides({"fleets.C.v_unloaded": 2, "run.seed": SEED + 7})
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 1),))])
    invariants = PlantInvariants(plant)
    phases: list[ServicePhase] = recorded(plant, ServicePhase)
    departed: list[TruckDeparted] = recorded(plant, TruckDeparted)
    missions: dict[str, Mission] = {}
    (c1,) = plant.fleets["C"].vehicles
    plant.env.bus.subscribe(lambda e: missions.setdefault(c1.id, c1.mission) if c1.mission else None, "*")
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert plant.env.failure is None and invariants.checked > 0
    mission = missions[c1.id]
    ours = [p for p in phases if p.mission == mission.id and p.holder.startswith("truck")]
    bed = [(p.phase, p.distance, p.duration) for p in ours]
    assert bed == [
        ("travel_in", approx(6.8), approx(6.8)),
        ("base", 0.0, 4.0),
        ("travel_out", approx(6.8), approx(3.4)),
    ]
    assert mission.dropped_off_at is not None
    (leaving,) = departed
    assert leaving.t == approx(mission.dropped_off_at + 3.4)


# --- AC-36, C-05, F-10 ---------------------------------------------------------------------------------------------


def test_ac36_replacing_and_revoking_without_losing_commitments() -> None:
    """AC-36, C-05, F-10: a B mission not started (queued) given another pallet of the same SKU keeps one commitment:
    the order's count is unchanged and the new pallet is committed in place of the old; given a pallet of another SKU
    it fails ``wrong_sku`` and changes nothing. A C mission not started (queued) revoked releases only its
    reservations: its pallet stays committed to its order in staging, ``pick_pallets`` of its order lists it again and
    that of no other order does. The batches and the lines are unchanged throughout."""
    plant = staging_plant(
        SEED + 8,
        [timed_order(1, 600.0, (("S1", 2), ("S2", 1)), arrival=650.0), timed_order(2, 601.0, (("S1", 1),))],
    )
    env = plant.env
    invariants = PlantInvariants(plant)
    s1 = stock(plant, 3)
    (s2,) = (create_pallet(plant.racks[0].slot(1, 2, "right", 0), plant.coordinator.skus["S2"]),)
    view = plant.coordinator.view
    (b,), (c,) = plant.fleets["B"].vehicles, plant.fleets["C"].vehicles
    found: dict[str, Any] = {}

    def production() -> Any:
        return (
            [(batch.id, batch.state, batch.produced) for batch in plant.coordinator.batches()],
            [(line.state, None if line.batch is None else line.batch.id) for line in plant.lines],
        )

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        first, second = plant.orders()
        sku = plant.coordinator.skus["S1"]
        before = production()
        fleet = plant.fleets["B"]
        current = fleet.assign(s1[0], view.drop_position(first), b)
        queued = fleet.assign(s1[1], view.drop_position(first), b, after=current)
        fleet.replace_pallet(queued, s1[2])
        found["replaced"] = (
            first.committed(sku),
            view.commitment(s1[1]),
            view.commitment(s1[2]) is first,
            queued.pallet is s1[2],
            s1[1].holder.exit_reserved_by,
        )
        with pytest.raises(InvalidDecision) as error:
            fleet.replace_pallet(queued, s2)
        found["wrong_sku"] = (error.value.rule, queued.pallet is s1[2], view.commitment(s2), first.committed(sku))
        yield from until_done(env, queued)
        loading = plant.fleets["C"].assign(s1[0], view.truck_position(first), c)
        follower = plant.fleets["C"].assign(s1[2], first.truck.positions[1], c, after=loading)
        found["queued C"] = (view.pick_pallets(first), s1[2].holder.exit_reserved_by is follower)
        plant.fleets["C"].revoke(follower)
        found["revoked"] = (
            view.commitment(s1[2]) is first,
            s1[2].holder is first.area.position(1, 10),
            s1[2].holder.exit_reserved_by,
            first.truck.positions[1].reserved_by,
            view.pick_pallets(first),
            view.pick_pallets(second),
            first.committed(sku),
        )
        found["production"] = (before, production())
        yield from until_done(env, loading)

    env.process(script())
    checked_run(plant, steps=STEPS, until=900.0)()
    assert env.failure is None and invariants.checked > 0
    assert found["replaced"] == (2, None, True, True, None)
    assert found["wrong_sku"] == ("wrong_sku", True, None, 2)
    assert found["queued C"] == ((), True)  # (3, 11) taken by the current mission, (2, 11) by the queued one
    assert found["revoked"] == (True, True, None, None, (s1[2],), (), 2)
    before, after = found["production"]
    assert before == after


# --- Review Focus 5: a B vehicle left on a junction ----------------------------------------------------------------


def test_a_rest_slot_that_leaves_a_b_vehicle_on_a_junction_fails() -> None:
    """Review Focus 5, F-13, A-34 (plan 2 D2): B-1 drops off at (2, 11) and ``NearestParking`` sends it out of the area;
    on its way out of the row, between (2, 1) and the access node ``SA0.0:2.in``, it is given a B mission, which
    interrupts the move (the first node beyond the arc whose distance covers the braking distance is the junction), and
    the mission is revoked before it starts: B-1 comes to rest on the junction ``B:2`` of the row it has just left,
    idle, and is raised ``VEHICLE_IDLE``. A rest slot that answers ``Stay`` for it there (it keeps no memory of its
    answers) fails the run with ``invalid_decision``, slot ``rest``, rule ``stay_on_service_node``, companion id F-13,
    rather than closing the row for the next B vehicle."""
    plant: Plant

    class StayOnJunction(NearestParking):
        def decide(self, view: Any) -> Any:
            for agv in view.idle_vehicles():
                if agv.current_node is not None and agv.current_node.id == "B:2":
                    return Stay(agv)
            return super().decide(view)

    config = sr01_config().replace("run.seed", SEED + 9)
    plant = plant_with(
        config,
        [timed_order(1, 600.0, (("S1", 3),), arrival=2000.0)],
        missions_ab=IdleSlot(),
        missions_c=IdleSlot(),
        rest=StayOnJunction(),
    )
    env = plant.env
    invariants = PlantInvariants(plant)
    pallets = stock(plant, 3)
    started = moves(plant)
    view = plant.coordinator.view
    (b,) = plant.fleets["B"].vehicles
    found: dict[str, Any] = {}

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        (first,) = plant.orders()
        fleet = plant.fleets["B"]
        for pallet in pallets[:2]:
            yield from until_done(env, fleet.assign(pallet, view.drop_position(first), b))
        while not any(e.agv == "B-1" and (e.from_node, e.to_node) == ("SA0.0:2.1", "SA0.0:2.in") for e in started):
            yield env.timeout(0.05)
        interrupting = fleet.assign(pallets[2], view.drop_position(first), b)
        fleet.revoke(interrupting)
        found["revoked"] = (float(env.now), interrupting.state.value, interrupting.started_at)

    env.process(script())
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=900.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", "rest", "stay_on_service_node")
    assert dict(diagnosis.inputs or {})["rule_id"] == "F-13" and invariants.checked > 0
    at, state, started_at = found["revoked"]
    assert state == "revoked" and started_at is None and diagnosis.time > at
    assert b.current_node.id == "B:2" and b.mission is None and not b.queue


# --- the rules of a C mission (F-08, T-04, A-33) --------------------------------------------------------------------


def test_c_mission_refusals() -> None:
    """F-08, T-04, A-33: two docks; order 1 in ``area-0.0`` of ``dock-D0``, its truck absent; order 2, of 4 pallets, in
    ``area-1.0`` of ``dock-D1``, its truck there. A C mission is refused, changing nothing: ``no_order`` for a staged
    pallet committed to no order; ``truck_absent`` for order 1's pallet, into order 2's truck; ``wrong_truck`` for order
    2's pallet to a staging position; ``column_not_current`` for order 2's pallet at (3, 10) while column 11 is not
    done (once (3, 11) is picked: before, its path crosses (3, 11) and the holder's ``lane_blocked`` comes first); and
    ``wrong_truck``, not ``column_not_current``, for that pallet outside the pick column sent to a staging position,
    since the truck rule is checked first. Each has its companion id; order 2's pallet at (3, 11) is accepted."""
    config = sr01_config().with_overrides({"docks.N_docks": 2, "run.seed": SEED + 10})
    rows = [timed_order(1, 600.0, (("S1", 1),), arrival=2000.0), timed_order(2, 601.0, (("S1", 4),), arrival=650.0)]
    plant: Plant
    area_slot = Assigning(lambda: plant, [("order-1", 0), ("order-2", 2)], lambda view: len(view.orders()) == 2)
    plant = plant_with(config, rows, area_assignment=area_slot, missions_ab=IdleSlot(), missions_c=IdleSlot())
    env = plant.env
    invariants = PlantInvariants(plant)
    pallets = stock(plant, 5)
    stray = create_pallet(plant.areas[3].position(2, 10), plant.coordinator.skus["S1"])
    view = plant.coordinator.view
    (b,), (c,) = plant.fleets["B"].vehicles, plant.fleets["C"].vehicles
    found: dict[str, Any] = {}

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        first, second = plant.orders()
        yield from until_done(env, plant.fleets["B"].assign(pallets[0], view.drop_position(first), b))
        for pallet in pallets[1:]:
            yield from until_done(env, plant.fleets["B"].assign(pallet, view.drop_position(second), b))
        target = view.truck_position(second)
        cases = {
            "no_order": (stray, target),
            "truck_absent": (pallets[0], target),
            "wrong_truck": (pallets[1], plant.areas[3].position(0, 10)),
            "lane_blocked": (pallets[4], target),  # (3, 10) behind (3, 11): the holder's rule first (A-21)
        }

        def refuse(name: str, pallet: Pallet, destination: Any, after: Mission | None = None) -> None:
            with pytest.raises(InvalidDecision) as error:
                plant.fleets["C"].assign(pallet, destination, c, after)
            found[name] = (error.value.rule, pallet.holder.exit_reserved_by, destination.reserved_by, c.queue)

        for name, (pallet, destination) in cases.items():
            refuse(name, pallet, destination)
        accepted = plant.fleets["C"].assign(pallets[1], target, c)
        found["accepted"] = accepted.destination.id
        yield from until_done(env, accepted, "picked_up_at")
        # (3, 11) picked, the way to (3, 10) is free; column 11 is not done
        refuse("column_not_current", pallets[4], second.truck.positions[1], accepted)  # queued after it
        # the same pallet, outside the pick column, to a destination that is not its truck: the truck rule first
        refuse("outside the column", pallets[4], plant.areas[3].position(0, 10), accepted)
        yield from until_done(env, accepted)

    env.process(script())
    checked_run(plant, steps=STEPS, until=1300.0)()
    assert env.failure is None and invariants.checked > 0
    for name in ("no_order", "truck_absent", "wrong_truck", "lane_blocked"):
        assert found[name] == (name, None, None, ()), name
    rule, exit_reserved, reserved, queue = found["column_not_current"]
    assert (rule, exit_reserved, reserved, queue) == ("column_not_current", None, None, ())
    assert found["outside the column"] == ("wrong_truck", None, None, ())
    assert [PLANT_RULE_IDS[name] for name in ("no_order", "truck_absent", "wrong_truck", "column_not_current")] == [
        "F-08",
        "F-08",
        "T-04",
        "A-33",
    ]
    assert found["accepted"] == "truck-order-2/0"


def test_an_invalid_c_mission_fails_the_round() -> None:
    """F-25, A-33: a missions C slot that, once (3, 11) is picked, answers a C mission for the pallet at (3, 10) of an
    order of 4 whose column 11 is not done (its way along row 3 is free) fails the run with slot ``missions_c``, rule
    ``column_not_current``, companion id A-33, the mission's type C in the inputs; until then it answers as
    ``AssignmentNearest``."""
    config = sr01_config().replace("run.seed", SEED + 11)
    nearest = AssignmentNearest()

    class Early:
        listens = MISSIONS_C_TRIGGERS

        def decide(self, view: PlantView) -> Assign | None:
            orders = view.orders()
            first = orders[0] if orders else None
            if first is None or first.truck is None or first.area is None:
                return None
            ahead, behind = first.area.position(2, 10), first.area.position(2, 9)
            free = view.free_vehicles(view.fleet_of("C"))
            if first.picked(ahead) and behind.pallet is not None and free:
                return Assign(behind.pallet, view.truck_position(first), free[0])
            return nearest.decide(view)

    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 4),), arrival=1000.0)], missions_c=Early())
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=1500.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule) == (
        "invalid_decision",
        "missions_c",
        "column_not_current",
    )
    inputs = dict(diagnosis.inputs or {})
    assert (inputs["rule_id"], inputs["type"]) == ("A-33", "C")
    assert order_by_id(plant, "order-1").pick_column == 11
