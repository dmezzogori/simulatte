"""The row rule of the reference policies (at most one active mission per staging row): the view's row queries
``PlantView.row_of``, ``vehicle_row`` and ``held_rows``, which mirror its aisle queries, and the deadlock at the dock
that a C policy without the row rule meets on a plant of one staging area per dock.
"""

from __future__ import annotations

from typing import Any

import pytest

from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.control import Assign
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    MissionConcluded,
    MissionConfirmed,
    MissionStateChanged,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Position
from simulatte.intralogistics.plant import Order, Plant, build_plant, plant_environment
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.control import PlantTrigger
from simulatte.intralogistics.plant.view import PlantView
from tests.intralogistics.plant.policies import AssignmentNearest, test_controller
from tests.intralogistics.plant.support import (
    POINT_VEHICLES,
    SR01_ROWS,
    approx,
    checked_run,
    fixed_demand,
    orders_of,
    sr01_config,
    sr03a_config,
)

STEPS = 100_000
"""The cap of SimPy steps of each run: the small reference plant to 2100 takes about 3,000."""


def plant_of(config: PlantConfig, rows: Any, **slots: Any) -> Plant:
    """`config` with ``test_controller`` (`slots` replacing its slots) and the fixed demand of `rows`."""
    env = plant_environment(config)
    return build_plant(
        env, config, controller=test_controller(config, **slots), demand=fixed_demand(orders_of(config, *rows))
    )


def rows_of(plant: Plant) -> dict[str, str]:
    """Each node id of a staging row (its access nodes and positions) and the id of the row's lane zone, from the
    network's declaration."""
    zones = plant.network.zones
    return {
        member: zone
        for zone in zones
        if zone.startswith("lane:")
        for member in zones[zone]["members"]
        if isinstance(member, str)
    }


def test_row_of_names_the_lane_zone_of_a_staging_position() -> None:
    """``PlantView.row_of``: the row of a staging position is its row's lane zone, ``lane:SA<g>.<a>:<r>``, the
    same for the row's 11 positions and different for each row; a rack slot, a line's stand position, a truck position
    and a position of another plant's staging area have no row. ``vehicle_row`` of a vehicle without a node is None."""
    config = sr01_config()
    plant = plant_of(config, SR01_ROWS[:1])
    view = plant.coordinator.view
    ghost = AGV(env=plant.env, agv_type=plant.fleets["C"].vehicles[0].agv_type, initial_node=None)
    other = plant_of(config, ())
    other.env.activate()
    checked_run(plant, steps=STEPS, until=1810.0)()  # the truck of order 1 is at its dock from 1800
    assert plant.env.failure is None
    for area in plant.areas:
        for row, lane in enumerate(area.lanes()):
            positions = [position for position in area.positions if area.address(position)[0] == row]
            assert len(positions) == 11 and {view.row_of(position) for position in positions} == {lane.zone.id}
            assert all(position.node in lane.nodes for position in positions)
    assert [view.row_of(area.positions[0]) for area in plant.areas] == ["lane:SA0.0:1", "lane:SA0.1:1"]
    assert {view.row_of(position) for area in plant.areas for position in area.positions} == {
        f"lane:SA0.{a}:{r}" for a in (0, 1) for r in (1, 2, 3)
    }
    (truck,) = [dock.truck for dock in view.docks() if dock.truck is not None]
    others: list[Position] = [*plant.racks[0].positions, *truck.positions, plant.lines[0].stand.positions[0]]
    assert [view.row_of(position) for position in others] == [None] * len(others)
    assert view.row_of(other.areas[0].positions[0]) is None  # a staging area that is not this plant's
    assert view.vehicle_row(ghost) is None


def test_a_row_is_held_by_a_vehicle_in_it_and_by_a_mission_until_concluded() -> None:
    """``PlantView.held_rows``, which the reference policies' row rule reads: in the small reference plant to 2100
    with the test policies,
    B-1 drops order 1's pallets into ``area-0.0`` and order 2's into ``area-0.1``, C-1 loads order 1's truck from
    ``area-0.0`` from 1800, and from 2023.3, with ``area-0.0`` freed, B-1 drops order 3's first pallets there. At every
    mission change and departure, a row is held for C-1 exactly while B-1 is in it (``vehicle_row``, by the node its
    motion goes to) or a B mission of B-1, confirmed and not concluded, has its destination there; and for B-1 exactly
    while C-1 is in it or a C mission of C-1, confirmed and not concluded, has its origin there: a C mission holds its
    row on its loaded travel to the truck, after its vehicle has left the row. A vehicle never holds a row for itself,
    and A-1, which never enters a row, sees both. At each ask of the C slot at which ``ROW_LEFT`` was raised by B-1's
    departure out of a row after its drop-off, B-1 is out of that row and the row is not held for C-1 (B-1's next
    mission, if any, holds its own row)."""
    config = sr01_config()
    asked: list[tuple[float, frozenset[object], str | None, frozenset[str]]] = []

    class Recording(AssignmentNearest):
        def decide(self, view: PlantView) -> Assign | None:
            raised = frozenset(subject for trigger, subject in view.raised() if trigger is PlantTrigger.ROW_LEFT)
            if raised:
                b, c = view.fleet_of("B").vehicles[0], view.fleet_of("C").vehicles[0]
                asked.append((view.now, raised, view.vehicle_row(b), view.held_rows(c)))
            return super().decide(view)

    plant = plant_of(config, SR01_ROWS[:3], missions_c=Recording())
    env = plant.env
    view = plant.coordinator.view
    a, b, c = (plant.fleets[role].vehicles[0] for role in "ABC")
    row_at = rows_of(plant)
    missions: dict[str, list[Mission]] = {"B-1": [], "C-1": []}
    samples: list[tuple[float, str | None, str | None, frozenset[str], frozenset[str], frozenset[str]]] = []
    moves: list[tuple[str, str | None, str | None]] = []  # (vehicle, row it goes to, vehicle_row at the departure)
    departures: list[AgvMoveStarted] = []

    def keep(event: MissionConfirmed) -> None:
        if event.agv in missions:
            agv = b if event.agv == "B-1" else c
            mission = next(m for m in (*agv.queue, agv.mission) if m is not None and m.id == event.mission)
            missions[event.agv].append(mission)

    def sample(event: Any) -> None:
        if isinstance(event, AgvMoveStarted):
            departures.append(event)
            if event.agv in ("B-1", "C-1"):
                moves.append((event.agv, row_at.get(event.to_node), view.vehicle_row(b if event.agv == "B-1" else c)))
        if isinstance(event, (MissionStateChanged, MissionConcluded, MissionConfirmed, AgvMoveStarted)):
            samples.append(
                (
                    float(event.t),
                    view.vehicle_row(b),
                    view.vehicle_row(c),
                    view.held_rows(b),
                    view.held_rows(c),
                    view.held_rows(a),
                )
            )

    env.bus.subscribe(keep, (MissionConfirmed,))
    env.bus.subscribe(sample, "*")
    checked_run(plant, steps=STEPS, until=2100.0)()
    assert env.failure is None
    orders = plant.orders()
    assert orders[0].completed and [order.area for order in orders] == [plant.areas[0], plant.areas[1], plant.areas[0]]
    assert len(missions["B-1"]) == 14 and len(missions["C-1"]) == 6  # order 3's first two B missions by 2100

    # vehicle_row reads the node the motion goes to: a vehicle departing out of a row is out of it from the departure
    assert moves and all(row == found for _, row, found in moves)
    assert {row for agv, row, _ in moves if agv == "B-1"} > {None} and {row for agv, row, _ in moves if agv == "C-1"}

    # the samples against the missions' states and the vehicles' rows, recomputed at the end from the missions' times
    def live(mission: Mission, t: float) -> bool:
        confirmed, concluded = mission.confirmed_at, mission.concluded_at
        return confirmed is not None and confirmed <= t and (concluded is None or t < concluded)

    both = 0
    for t, b_row, c_row, held_b, held_c, held_a in samples:
        if any(m.concluded_at == t or m.confirmed_at == t for m in (*missions["B-1"], *missions["C-1"])):
            continue  # an instant at which a mission changes: its state at the sample is not its state at the end
        by_b = {view.row_of(m.destination) for m in missions["B-1"] if live(m, t)} | {b_row}
        by_c = {view.row_of(m.origin) for m in missions["C-1"] if live(m, t)} | {c_row}
        assert held_c == by_b - {None}, t
        assert held_b == by_c - {None}, t
        assert held_a == held_b | held_c, t
        both += bool(held_b) and bool(held_c)
    assert both  # from 2023.3 B-1 drops order 3 into area-0.0 while C-1 carries order 1's last pallet out of it

    # a C mission holds its row on its loaded travel, after C-1 has left the row
    loaded = [
        (t, held_b)
        for t, _, c_row, held_b, _, _ in samples
        for m in missions["C-1"]
        if c_row is None and m.picked_up_at is not None and m.picked_up_at < t and live(m, t)
    ]
    assert loaded and all(held for _, held in loaded)

    # ROW_LEFT: at each departure of B-1 out of a row, B-1 is out of it and the row it left is not held for C-1
    out = [
        (float(e.t), row_at[e.from_node])
        for e in departures
        if e.agv == "B-1" and e.from_node in row_at and e.to_node not in row_at
    ]
    assert len(out) == 13  # one departure out of a row after each drop-off concluded by 2100
    at_ask = {t: (b_row, held_c) for t, raised, b_row, held_c in asked}
    for t, row in out:
        assert t in at_ask, t
        b_row, held_c = at_ask[t]
        assert b_row is None and row not in held_c, (t, row, held_c)
    assert any(held_c for _, held_c in at_ask.values())  # B-1's next mission holds its own row at some of them


def test_the_row_queries_at_a_row_left_of_order_1() -> None:
    """The row queries at the instant of ``ROW_LEFT``: the small reference plant's order 1 with the test policies; at
    B-1's first departure out of ``lane:SA0.0:3`` (after its first drop-off, at (3, 11)) the C slot is asked with
    ``ROW_LEFT`` raised (subject ``area-0.0``), B-1 is out of the row and nothing holds ``lane:SA0.0:3`` for C-1; B-1's
    second mission, already confirmed for (2, 11), holds ``lane:SA0.0:2``."""
    config = sr01_config()
    asked: list[tuple[float, frozenset[object], str | None, frozenset[str]]] = []

    class Recording(AssignmentNearest):
        def decide(self, view: PlantView) -> Assign | None:
            raised = frozenset(subject for trigger, subject in view.raised() if trigger is PlantTrigger.ROW_LEFT)
            b, c = view.fleet_of("B").vehicles[0], view.fleet_of("C").vehicles[0]
            asked.append((view.now, raised, view.vehicle_row(b), view.held_rows(c)))
            return super().decide(view)

    plant = plant_of(config, SR01_ROWS[:1], missions_c=Recording())
    view = plant.coordinator.view
    left: list[float] = []
    row_at = rows_of(plant)

    def on(event: AgvMoveStarted) -> None:
        if event.agv == "B-1" and row_at.get(event.from_node) == "lane:SA0.0:3" and event.to_node not in row_at:
            left.append(float(event.t))

    plant.env.bus.subscribe(on, (AgvMoveStarted,))
    checked_run(plant, steps=STEPS, until=1200.0)()
    assert plant.env.failure is None
    first = left[0]
    (ask,) = [entry for entry in asked if entry[0] == approx(first)]
    assert ask[1] == {plant.areas[0]} and ask[2] is None and ask[3] == frozenset({"lane:SA0.0:2"})
    assert view.held_rows(plant.fleets["C"].vehicles[0]) == frozenset()  # at 1200 B-1 is out of the area, idle


class RowRule(AssignmentNearest):
    """The test policies' missions C with the row rule, as ``ByAssignmentNearestVehicle`` has it: the pallets
    of the current column by decreasing row, skipping those in a row held for the vehicle the policy would give them."""

    def decide(self, view: PlantView) -> Assign | None:
        vehicles = view.free_vehicles(view.fleet_of("C"))
        for order in sorted((o for o in view.orders() if o.truck is not None), key=lambda o: o.assignment or 0):
            destination, truck = view.truck_position(order), order.truck
            if destination is None or truck is None:
                continue
            holder = view.dedicated_to(truck)
            allowed = [agv for agv in vehicles if holder in (None, agv) and view.dedication(agv) in (None, truck)]
            for pallet in view.pick_pallets(order):
                origin = pallet.holder
                assert isinstance(origin, Position)
                costs = [
                    (view.route_cost(agv, view.start_node(agv, pick_up=origin), origin), n, agv)
                    for n, agv in enumerate(allowed)
                ]
                costs = [cost for cost in costs if cost[0] < float("inf")]
                agv = min(costs, key=lambda cost: cost[:2])[2] if costs else None
                if agv is not None and view.row_of(origin) not in view.held_rows(agv):
                    return Assign(pallet, destination, agv)
        return None


class NearestPallet(AssignmentNearest):
    """Missions C that a researcher might write: for the orders whose truck is at its dock, by assignment sequence,
    each free C vehicle in fleet order takes the pick pallet of least route cost from where it is; with `row_rule`,
    skipping the pallets in a row held for it."""

    def __init__(self, *, row_rule: bool) -> None:
        self.row_rule = row_rule

    def decide(self, view: PlantView) -> Assign | None:
        for order in sorted((o for o in view.orders() if o.truck is not None), key=lambda o: o.assignment or 0):
            destination, truck = view.truck_position(order), order.truck
            if destination is None or truck is None:
                continue
            for agv in view.free_vehicles(view.fleet_of("C")):
                if view.dedicated_to(truck) not in (None, agv) or view.dedication(agv) not in (None, truck):
                    continue
                held = view.held_rows(agv) if self.row_rule else frozenset()
                costs = []
                for n, pallet in enumerate(view.pick_pallets(order)):
                    origin = pallet.holder
                    assert isinstance(origin, Position)
                    if view.row_of(origin) not in held:
                        costs.append((view.route_cost(agv, view.start_node(agv, pick_up=origin), origin), n, pallet))
                costs = [cost for cost in costs if cost[0] < float("inf")]
                if costs:
                    return Assign(min(costs, key=lambda cost: cost[:2])[2], destination, agv)
        return None


SEED_7144 = (
    Order(1, 734.633703174313, (("S1", 6),), 1934.633703174313, 0.0, 2534.6337031743133),
    Order(2, 857.9404921709975, (("S1", 1), ("S2", 5)), 2057.9404921709975, 0.0, 2657.9404921709975),
    Order(3, 965.6518997183169, (("S2", 6),), 2165.651899718317, 0.0, 2765.651899718317),
    Order(4, 1020.4083965265219, (("S1", 4), ("S2", 2)), 2220.4083965265218, 0.0, 2820.4083965265218),
    Order(5, 1370.3996829709336, (("S1", 4), ("S2", 2)), 2570.3996829709336, 0.0, 3170.3996829709336),
    Order(6, 1745.6563576844674, (("S1", 6),), 2945.6563576844674, 0.0, 3545.6563576844674),
    Order(7, 2033.5125058846188, (("S1", 1), ("S2", 5)), 3233.512505884619, 0.0, 3833.512505884619),
    Order(8, 2154.6796327156126, (("S2", 6),), 3354.6796327156126, 0.0, 3954.6796327156126),
    Order(9, 2316.0647071063104, (("S1", 4), ("S2", 2)), 3516.0647071063104, 0.0, 4116.06470710631),
    Order(10, 2663.9229536286916, (("S1", 3), ("S2", 3)), 3863.9229536286916, 0.0, 4463.922953628691),
)
"""The ten orders that a drawn demand (interarrival exponential of mean 200 s) issued for seed 7144 on the transverse
plant with three vehicles a fleet, as written by the run's demand trace: a fixed demand, so the case does not
depend on the interpreter's ``random``."""

SEED_7125 = (
    Order(1, 273.7365942126188, (("S1", 5), ("S2", 1)), 1473.736594212619, 0.0, 2073.736594212619),
    Order(2, 338.6705180650243, (("S1", 5), ("S2", 1)), 1538.6705180650242, 0.0, 2138.670518065024),
    Order(3, 737.5207167215942, (("S2", 6),), 1937.5207167215942, 0.0, 2537.520716721594),
    Order(4, 1228.414640794528, (("S1", 1), ("S2", 5)), 2428.414640794528, 0.0, 3028.414640794528),
    Order(5, 1329.999959316591, (("S1", 4), ("S2", 2)), 2529.9999593165912, 0.0, 3129.9999593165912),
    Order(6, 1838.493003933983, (("S1", 1), ("S2", 5)), 3038.493003933983, 0.0, 3638.493003933983),
    Order(7, 1899.4762739712603, (("S1", 2), ("S2", 4)), 3099.4762739712605, 0.0, 3699.4762739712605),
    Order(8, 1972.5087488634153, (("S1", 4), ("S2", 2)), 3172.5087488634153, 0.0, 3772.5087488634153),
    Order(9, 2364.699502328518, (("S1", 1), ("S2", 5)), 3564.699502328518, 0.0, 4164.699502328518),
    Order(10, 2396.0658468339116, (("S2", 6),), 3596.0658468339116, 0.0, 4196.065846833912),
    Order(11, 2528.657761828041, (("S2", 6),), 3728.657761828041, 0.0, 4328.657761828041),
    Order(12, 3147.810268733267, (("S1", 5), ("S2", 1)), 4347.810268733267, 0.0, 4947.810268733267),
)
"""The twelve orders that a drawn demand (interarrival exponential of mean 300 s, on the transverse plant) issued for
seed 7125 before 3432 s, written as a fixed demand."""


def dock_case(case: str, *, row_rule: bool) -> Plant:
    """The transverse plant (``sr03a_config()``: two docks of one staging area each) with point vehicles, under
    ``WaitOnly`` with a horizon of 3600 s, the test policies and one of two missions C policies. ``"three"``: three
    vehicles a fleet and three places in each parking area, the test policies' missions C (:class:`RowRule` when
    `row_rule`), the orders of :data:`SEED_7144`. ``"two"``: the plant's own fleets, two C vehicles,
    :class:`NearestPallet`, the orders of :data:`SEED_7125`."""
    overrides: dict[str, Any] = {"run.warm_up": 0, "run.observation_duration": 3600}
    if case == "three":
        overrides |= {"fleets.N_A": 3, "fleets.N_B": 3, "fleets.N_C": 3, "run.seed": 7144}
        overrides |= {f"network.parking_capacity.{role}": 3 for role in "ABC"}
        missions_c: Any = RowRule() if row_rule else AssignmentNearest()
        orders = SEED_7144
    else:
        overrides |= {"run.seed": 7125}
        missions_c, orders = NearestPallet(row_rule=row_rule), SEED_7125
    config = sr03a_config().with_overrides({**POINT_VEHICLES, **overrides})
    env = plant_environment(config)
    controller = test_controller(config, missions_c=missions_c)
    return build_plant(env, config, controller=controller, demand=fixed_demand(orders))


@pytest.mark.parametrize(
    ("case", "failed_at", "requested", "held", "completed"),
    [
        (
            "three",
            3025.9563576844694,
            [("C-2", ["C:5~SA1.0:2.out", "C:5", "C:5~D1", "D1"]), ("C-3", ["lane:SA1.0:2", "C:5~D1", "C:5"])],
            [("C-2", ["lane:SA1.0:2", "SA1.0:2.out"]), ("C-3", ["D1"])],
            8,
        ),
        (
            "two",
            3432.422826062125,
            [("C-1", ["lane:SA1.0:2", "C:5~D1", "C:5"]), ("C-2", ["C:5~SA1.0:2.out", "C:5", "C:5~D1", "D1"])],
            [("C-1", ["D1"]), ("C-2", ["lane:SA1.0:2", "SA1.0:2.out"])],
            8,
        ),
    ],
)
def test_without_the_row_rule_c_vehicles_deadlock_in_pairs_at_a_dock_with_one_area(
    case: str, failed_at: float, requested: list[Any], held: list[Any], completed: int
) -> None:
    """With one staging area per dock the dock stands at the height of
    its area's row 2, so the dock node ``D1`` (one place, a service node) is joined to backbone C only at ``C:5``, the
    junction of row 2 of ``SA1.0``, and is the node before that junction on the way from the dock into the row. A C
    policy without the row rule gives the C vehicle standing on ``D1`` after its drop-off a pallet in row 2 while
    another C vehicle is in that row: the first waits on ``D1`` for the row's zone, the second, loaded, waits in the row
    for ``C:5`` and ``D1``, and the run fails ``deadlock`` naming the two (in ``three``, two of the fleet's three).
    ``three``: seed 7144's orders (three vehicles a fleet, the test policies' missions C, at 3025.96).
    ``two``: the plant's two C vehicles with a C policy that gives each free vehicle the pick pallet nearest to it (seed
    7125, at 3432.42). With the row rule added to the same policy the same orders run to 3600 with no failure, eight of
    them completed."""
    plant = dock_case(case, row_rule=False)
    network = plant.network
    assert network.capacities["D1"] == 1 and "D1" in network.service_nodes
    (d1,) = [node for node in network.graph.nodes if node.id == "D1"]
    assert {target.id for target, _ in network.graph.outgoing(d1)} == {"C:5"}
    (row2,) = [n for n in network.graph.nodes if n.id == "SA1.0:2.out"]
    assert {target.id for target, _ in network.graph.outgoing(row2)} >= {"C:5"} and row2.y == d1.y
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS)()
    error = failed.value
    diagnosis = error.diagnosis
    assert error.kind == "deadlock" and diagnosis.time == approx(failed_at)
    assert list(diagnosis.vehicles) == [agv for agv, _ in requested]
    assert [(agv, list(resources)) for agv, resources in diagnosis.requested] == requested
    assert [(agv, list(resources)) for agv, resources in diagnosis.held] == held
    in_row = next(agv for agv, resources in held if "lane:SA1.0:2" in resources)
    at_dock = next(agv for agv, resources in held if resources == ["D1"])
    vehicles = {agv.id: agv for agv in plant.fleets["C"].vehicles}
    assert vehicles[in_row].pallet is not None and vehicles[at_dock].pallet is None  # loaded in the row, empty on D1

    plant = dock_case(case, row_rule=True)
    checked_run(plant, steps=STEPS)()
    assert plant.env.now == plant.horizon == 3600.0 and plant.env.failure is None
    assert sum(order.completed for order in plant.orders()) == completed
