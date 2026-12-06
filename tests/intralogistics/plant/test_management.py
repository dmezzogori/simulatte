"""Shared and dedicated management of the fleets (companion F-02, F-03, F-05, F-14; design W29, W47, W69; plan 3b
Task 44; acceptance AC-10, AC-23).

Under shared management of A and B one fleet ``fleet-AB`` of one type holds every vehicle, each a candidate for both
legs; the first ``N_A`` vehicles start in the parking area of A, the others in that of B (F-05). Under dedicated
management of C, a C vehicle serves one truck from its first confirmed mission for it until the truck leaves or the
vehicle is sent to charge (F-03); the charging half is AC-11, in ``test_charging``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from typing import Any

import pytest
import simpy

from simulatte.events import DomainEvent
from simulatte.intralogistics.control import Assign, InvalidDecision
from simulatte.intralogistics.events import (
    AgvMoveInterrupted,
    AgvMoveStarted,
    AgvRouted,
    DecisionApplied,
    MissionConcluded,
    MissionConfirmed,
    MissionStarted,
    ParkingReleased,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, Position, create_pallet
from simulatte.intralogistics.plant import (
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    PLANT_RULE_IDS,
    DedicationEnded,
    DedicationStarted,
    Plant,
    PlantView,
    mission_type,
)
from tests.intralogistics.plant.support import (
    Assigning,
    IdleSlot,
    PlantInvariants,
    checked_run,
    plant_with,
    recorded,
    sr01_config,
    sr02_config,
    timed_order,
)

STEPS = 200_000
SEED = 9950310
"""The first seed of this module's runs (test_charging holds 9950300 to 9950309)."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


def until_done(env: simpy.Environment, mission: Mission, field: str = "concluded_at") -> Iterator[simpy.Event]:
    while getattr(mission, field) is None:
        yield env.timeout(0.5)


def confirmed_missions(plant: Plant) -> list[Mission]:
    """The missions of the plant's vehicles, in confirmation order, as they are confirmed."""
    found: list[Mission] = []
    vehicles = {agv.id: agv for fleet in plant.fleets.values() for agv in fleet.vehicles}

    def add(event: MissionConfirmed) -> None:
        found.append(next(m for m in vehicles[event.agv].queue if m.id == event.mission))

    plant.env.bus.subscribe(add, (MissionConfirmed,))
    return found


# --- AC-23, F-02, F-05, W29 -------------------------------------------------------------------------------------------


def test_ac23_a_shared_pool_has_no_partition() -> None:
    """AC-23, F-02, F-05, W29 (SR-01 with shared A and B, ``N_A`` = ``N_B`` = 1, the parking areas of A and B of one
    place each): one fleet ``fleet-AB`` of two vehicles of one type; ``AB-1`` starts in ``parking-A`` and ``AB-2`` in
    ``parking-B``. An order of two S1 pallets, its area assigned only once both are stored: first only A requests, and
    both vehicles serve A (``AB-2`` takes the second pallet while ``AB-1`` carries the first); then only B requests, and
    both serve B. No mission is refused ``wrong_fleet``: the run has no failure."""
    config = sr01_config().with_overrides({"fleets.management_AB": "shared", "run.seed": SEED})
    plant: Plant

    def stored(view: PlantView) -> bool:
        return sum(1 for rack in view.racks() for p in rack.positions if p.pallet is not None) == 2

    area = Assigning(lambda: plant, [("order-1", 0)], stored)
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 2),))], area_assignment=area)
    env = plant.env
    invariants = PlantInvariants(plant)
    missions = confirmed_missions(plant)
    assert sorted(plant.fleets) == ["AB", "C"]
    fleet = plant.fleets["AB"]
    assert [agv.id for agv in fleet.vehicles] == ["AB-1", "AB-2"]
    assert len({agv.agv_type for agv in fleet.vehicles}) == 1
    parking = (plant.parking["A"], plant.parking["B"])
    assert fleet.parking_areas == parking and [a.capacity for a in parking] == [1, 1]
    assert [[agv.id for agv in a.parked] for a in parking] == [["AB-1"], ["AB-2"]]
    checked_run(plant, steps=STEPS, until=1800.0)()
    assert env.failure is None and invariants.checked > 0
    ab = [m for m in missions if m.fleet is fleet]
    kinds = [(mission_type(m.origin), m.agv.id) for m in ab]
    assert kinds[:2] == [("A", "AB-1"), ("A", "AB-2")]
    assert sorted(kinds[2:]) == [("B", "AB-1"), ("B", "AB-2")]
    assert all(m.concluded_at is not None for m in ab)
    last_a = max(m.concluded_at for m in ab[:2])
    assert all(m.confirmed_at >= last_a for m in ab[2:])  # only B requests once the area is assigned


# --- AC-10, F-14, W47, W69 --------------------------------------------------------------------------------------------


class PreEmpting:
    """Missions A and B for AC-10: once order 1 has its area, ``AB-1`` takes the stocked pallet to its drop position;
    the first pallet ready on the line goes to ``AB-2``; a later one goes to ``AB-1`` while it is on a move, recording
    where ``view.start_node(AB-1, pick_up=)`` says the move will stop."""

    listens = MISSIONS_AB_TRIGGERS

    def __init__(self) -> None:
        self.stocked: Pallet | None = None  # set once the plant is built
        self.given_b = False
        self.given: list[tuple[str, float, str | None]] = []

    def decide(self, view: PlantView) -> Assign | None:
        fleet = view.fleet_of("A")
        ab1, ab2 = fleet.vehicles
        orders = view.orders()
        if not self.given_b and orders and orders[0].area is not None:
            assert self.stocked is not None
            self.given_b = True
            destination = view.drop_position(orders[0])
            assert destination is not None
            return Assign(self.stocked, destination, ab1)
        for pallet in view.ready_pallets():
            origin = pallet.holder
            if not isinstance(origin, Position) or origin.exit_reserved_by is not None:
                continue
            slot = view.storage(pallet)[0]
            if not self.given:
                self.given.append((ab2.id, view.now, None))
                return Assign(pallet, slot, ab2)
            if fleet.moving(ab1):
                self.given.append((ab1.id, view.now, view.start_node(ab1, pick_up=origin).id))
                return Assign(pallet, slot, ab1)
        return None


def test_ac10_a_vehicle_leaving_an_area_is_pre_empted() -> None:
    """AC-10, F-13, F-14, F-16, W47, W69 (SR-02 with shared A and B, the vehicles at 0.9): ``AB-1`` drops order 1's
    stocked pallet at (3, 11) and ends the B mission with no mission, on a staging position, a service node where a
    ``Stay`` would be invalid; ``NearestParking`` sends it to ``parking-B``, out of the area. Order 2's pallet becomes
    ready at 61 while it is on the backbone, and the missions slot gives it the A mission: the move ends at the node
    ``view.start_node(AB-1, pick_up=)`` predicted at the decision (``agv.move_interrupted``, ``preempted``), the parking
    reservation is released at the decision (``parking.released``, ``preempted``), the move's distance, time and energy
    stay counted (travel, not idle; ``consumption_by_meter`` times its metres), and the unloaded leg is routed from that
    node at the instant the move stopped. Order 1's own pallet goes to ``AB-2``, so that the line is free for order
    2's."""
    config = sr02_config().with_overrides(
        {"fleets.management_AB": "shared", "energy.initial_charge": 0.9, "run.seed": SEED + 1}
    )
    rows = [timed_order(1, 1.0, (("S1", 1),)), timed_order(2, 56.0, (("S1", 1),))]
    slot = PreEmpting()
    plant = plant_with(config, rows, missions_ab=slot)
    slot.stocked = create_pallet(plant.racks[0].slot(1, 2, "right", 0), plant.coordinator.skus["S1"])
    env = plant.env
    invariants = PlantInvariants(plant)
    fleet = plant.fleets["AB"]
    ab1 = fleet.vehicles[0]
    events: list[DomainEvent] = []
    env.bus.subscribe(lambda event: events.append(event) if getattr(event, "agv", None) == ab1.id else None, "*")
    seen: dict[str, tuple[float, dict[str, float]]] = {}

    def look(event: MissionConcluded | MissionStarted) -> None:
        if event.agv == ab1.id:
            level = ab1.battery_level_now()
            assert level is not None
            durations = {state.name: value for state, value in ab1._durations_now().items()}
            seen.setdefault(f"{type(event).__name__}:{event.mission}", (level, durations))

    env.bus.subscribe(look, (MissionConcluded, MissionStarted))
    applied: list[DecisionApplied] = recorded(plant, DecisionApplied)
    checked_run(plant, steps=STEPS, until=200.0)()
    assert env.failure is None and invariants.checked > 0

    ((_, decided_at, predicted),) = [entry for entry in slot.given if entry[0] == ab1.id]
    b_mission, a_mission = [e.mission for e in events if isinstance(e, MissionStarted)][:2]
    (b_end,) = [e for e in events if isinstance(e, MissionConcluded) and e.mission == b_mission]
    destination = plant.areas[0].position(2, 10)
    assert destination.node in fleet.service_nodes  # where it stood at the end of the B mission
    rest = [(e.t, e.subjects) for e in applied if e.slot == "rest" and e.subjects[0] == ab1.id]
    assert rest[0] == (b_end.t, (ab1.id, "parking-B"))
    assert decided_at == approx(61.0) and predicted is not None and not predicted.startswith("SA")  # out of the area
    (released,) = [e for e in events if isinstance(e, ParkingReleased)]
    assert (released.t, released.area, released.reason) == (decided_at, "parking-B", "preempted")
    (interrupted,) = [e for e in events if isinstance(e, AgvMoveInterrupted)]
    assert (interrupted.node, interrupted.reason) == (predicted, "preempted") and interrupted.t >= decided_at
    (started,) = [e for e in events if isinstance(e, MissionStarted) and e.mission == a_mission]
    leg = next(e for e in events if isinstance(e, AgvRouted) and e.seq > started.seq)
    assert started.t == interrupted.t and (leg.origin, leg.reason, leg.t) == (predicted, "travel", started.t)
    # the move's distance, time and energy stay counted
    move = [e for e in events if isinstance(e, AgvMoveStarted) and b_end.seq < e.seq < interrupted.seq]
    metres = sum(e.motion["distance"] for e in move)
    assert metres > 0 and move[-1].to_node == predicted
    level_end, durations_end = seen[f"MissionConcluded:{b_mission}"]
    level_start, durations_start = seen[f"MissionStarted:{a_mission}"]
    assert level_end - level_start == pytest.approx(0.0001 * metres, abs=1e-12)
    assert durations_start["IDLE"] == approx(durations_end["IDLE"])  # the move is travel, not rest
    moving = sum(durations_start[s] - durations_end[s] for s in ("UNLOADED_TRAVEL", "TRAFFIC_WAIT"))
    assert moving == approx(interrupted.t - b_end.t)


# --- F-03: dedicated management of C ----------------------------------------------------------------------------------


class Watching:
    """A barrier slot that listens to `listens`, records the raised pairs of each ask by ids and decides nothing."""

    def __init__(self, listens: frozenset[Any]) -> None:
        self.listens = listens
        self.raised: list[tuple[float, str, str | None]] = []

    def decide(self, view: PlantView) -> None:
        self.raised += [(view.now, str(trigger), getattr(subject, "id", None)) for trigger, subject in view.raised()]


def test_a_dedicated_c_vehicle_serves_one_truck_until_it_leaves() -> None:
    """F-03, F-08, T-05 (SR-01 with dedicated C, two C vehicles, two docks of one area each): orders X and Y of two
    pallets each, their trucks at the docks. C-1's first C mission for X dedicates it (``dedication.started``); C-1's
    mission for Y, queued, is refused ``dedicated_elsewhere``; C-2's mission for X is refused ``truck_dedicated``, its
    mission for Y is accepted and dedicates C-2 to Y; C-1's second mission for X is accepted. X's departure ends C-1's
    dedication with ``departed`` and raises ``DEDICATION_ENDED`` with X as subject; C-1, free of X, is still refused Y,
    which C-2 holds. The refusals change nothing and carry the companion id F-03."""
    config = sr01_config().with_overrides(
        {
            "fleets.management_C": "dedicated",
            "fleets.N_C": 2,
            "network.parking_capacity.C": 2,
            "docks.N_docks": 2,
            "docks.staging_areas_by_dock": 1,
            "run.seed": SEED + 2,
        }
    )
    watching = Watching(MISSIONS_C_TRIGGERS)
    rows = [
        timed_order(1, 600.0, (("S1", 2),), arrival=650.0),
        timed_order(2, 601.0, (("S1", 2),), arrival=651.0),
    ]
    plant = plant_with(config, rows, missions_ab=IdleSlot(), missions_c=watching)
    env = plant.env
    invariants = PlantInvariants(plant)
    rack = plant.racks[0]
    slots = [rack.slot(span, place, "left", 0) for span in range(2) for place in range(2)]
    pallets = [create_pallet(slot, plant.coordinator.skus["S1"]) for slot in slots]
    view = plant.coordinator.view
    fleet_b, fleet_c = plant.fleets["B"], plant.fleets["C"]
    (b,) = fleet_b.vehicles
    c1, c2 = fleet_c.vehicles
    events: list[DomainEvent] = recorded(plant, DedicationStarted, DedicationEnded)
    found: dict[str, Any] = {}

    def refused(call: Any) -> tuple[str, str | None]:
        with pytest.raises(InvalidDecision) as error:
            call()
        return error.value.rule, PLANT_RULE_IDS.get(error.value.rule)

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        x_order, y_order = plant.orders()
        for order, mine in ((x_order, pallets[:2]), (y_order, pallets[2:])):
            for pallet in mine:
                yield from until_done(env, fleet_b.assign(pallet, view.drop_position(order), b))
        x, y = x_order.truck, y_order.truck
        assert x is not None and y is not None
        found["trucks"] = (x.id, y.id, x.dock.id, y.dock.id)
        found["before"] = (view.dedication(c1), view.dedicated_to(x))
        x_first, x_second = view.pick_pallets(x_order)
        y_first, y_second = view.pick_pallets(y_order)
        current = fleet_c.assign(x_first, view.truck_position(x_order), c1)
        found["c1"] = (view.dedication(c1) is x, view.dedicated_to(x) is c1)
        queues = (c1.queue, c2.queue)
        found["elsewhere"] = refused(lambda: fleet_c.assign(y_first, view.truck_position(y_order), c1, after=current))
        found["dedicated"] = refused(lambda: fleet_c.assign(x_second, view.truck_position(x_order), c2))
        found["unchanged"] = (c1.queue, c2.queue) == queues and x_second.holder.exit_reserved_by is None
        taking = fleet_c.assign(y_first, view.truck_position(y_order), c2)
        found["c2"] = (view.dedication(c2) is y, view.dedicated_to(y) is c2)
        last = fleet_c.assign(x_second, view.truck_position(x_order), c1, after=current)
        yield from until_done(env, last)
        yield from until_done(env, taking)
        found["after"] = (x_order.completed, view.dedication(c1), view.dedication(c2) is y)
        found["still"] = refused(lambda: fleet_c.assign(y_second, view.truck_position(y_order), c1))

    env.process(script())
    checked_run(plant, steps=STEPS, until=1500.0)()
    assert env.failure is None and invariants.checked > 0
    x_id, y_id, x_dock, y_dock = found["trucks"]
    assert (x_id, y_id, x_dock, y_dock) == ("truck-order-1", "truck-order-2", "dock-D0", "dock-D1")
    assert found["before"] == (None, None)
    assert found["c1"] == (True, True) and found["c2"] == (True, True)
    assert found["elsewhere"] == ("dedicated_elsewhere", "F-03")
    assert found["dedicated"] == ("truck_dedicated", "F-03")
    assert found["unchanged"]
    assert found["after"] == (True, None, True)
    assert found["still"] == ("truck_dedicated", "F-03")
    assert [(type(e).__name__, e.agv, e.truck, getattr(e, "reason", None)) for e in events] == [
        ("DedicationStarted", c1.id, x_id, None),
        ("DedicationStarted", c2.id, y_id, None),
        ("DedicationEnded", c1.id, x_id, "departed"),
    ]
    (ended,) = [e for e in events if isinstance(e, DedicationEnded)]
    assert (ended.t, "dedication_ended", x_id) in watching.raised


def test_shared_c_vehicles_are_never_dedicated() -> None:
    """F-03 (SR-01, shared C with two C vehicles, one truck): both C vehicles serve the truck, one after the other
    inside (T-05), and neither is ever dedicated: no ``dedication.*`` event, and the view answers None."""
    config = sr01_config().with_overrides({"fleets.N_C": 2, "network.parking_capacity.C": 2, "run.seed": SEED + 3})
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 2),))])
    events: list[DomainEvent] = recorded(plant, DedicationStarted, DedicationEnded)
    missions = confirmed_missions(plant)
    invariants = PlantInvariants(plant)
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert plant.env.failure is None and invariants.checked > 0
    (order,) = plant.orders()
    assert order.completed and events == []
    c = [m for m in missions if mission_type(m.origin) == "C"]
    assert Counter(m.agv.id for m in c) == Counter({"C-1": 1, "C-2": 1})
    view = plant.coordinator.view
    assert [view.dedication(agv) for agv in plant.fleets["C"].vehicles] == [None, None]


def test_the_test_policy_keeps_the_dedication() -> None:
    """F-03, §15 (SR-01 with dedicated C and two C vehicles, one truck): ``AssignmentNearest`` restricts its choice by
    dedication, so its answers are never refused: C-1, dedicated to the truck by its first mission, takes every pallet
    of the order, C-2 none, and the truck's departure ends the dedication with ``departed``."""
    config = sr01_config().with_overrides(
        {
            "fleets.management_C": "dedicated",
            "fleets.N_C": 2,
            "network.parking_capacity.C": 2,
            "run.seed": SEED + 4,
        }
    )
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 2),))])
    events: list[DomainEvent] = recorded(plant, DedicationStarted, DedicationEnded)
    missions = confirmed_missions(plant)
    invariants = PlantInvariants(plant)
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert plant.env.failure is None and invariants.checked > 0
    (order,) = plant.orders()
    assert order.completed
    c = [m for m in missions if mission_type(m.origin) == "C"]
    assert Counter(m.agv.id for m in c) == Counter({"C-1": 2})
    assert [(type(e).__name__, e.agv, e.truck) for e in events] == [
        ("DedicationStarted", "C-1", "truck-order-1"),
        ("DedicationEnded", "C-1", "truck-order-1"),
    ]
    assert events[1].reason == "departed" and events[1].t == approx(order.loading_end)
