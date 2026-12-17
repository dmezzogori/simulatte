"""Charging in the plant, and the run of the small plant with batteries (``sr02_config()``) to its horizon.

Only two pieces of charging are the plant's: the first decision point of every vehicle at activation, and the
revocation of a C vehicle's C missions and the end of its dedication when it is sent to charge. The rest (the
queue at a full station, the place held until departure, no mission before leaving the station, the pre-emption of a
rest move) is the generic layer's, exercised here through the plant.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import pytest
import simpy

from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.control import Charge, InvalidDecision, Trigger
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    AgvRouted,
    ChargingEnded,
    ChargingLeft,
    ChargingReserved,
    ChargingStarted,
    DecisionApplied,
    MissionConcluded,
    MissionConfirmed,
    MissionRevoked,
    TrafficReleased,
    MissionStarted,
    ParkingLeft,
)
from simulatte.intralogistics.lanes import lane_route
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, create_pallet
from simulatte.intralogistics.plant import (
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    REFERENCE_POLICIES,
    CustomComposer,
    DedicationEnded,
    DedicationStarted,
    DemandConfig,
    DemandSummary,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    Plant,
    PlantCollectors,
    PlantConfig,
    PlantView,
    ProductionConfig,
    Profiles,
    RunConfig,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    demand_shares,
    mission_type,
    plant_controller,
    plant_environment,
    prepare_demand,
    size,
)
from simulatte.intralogistics.plant.builder import _travel_bound
from simulatte.intralogistics.routing import RouteRequest
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    SR01_POLICIES,
    SR01_ROWS,
    IdleSlot,
    PlantInvariants,
    Watching,
    approx,
    checked_run,
    fixed_demand,
    orders_of,
    plant_with,
    recorded,
    FixedComposer,
    named_controller,
    sr01_config,
    sr02_config,
    sr03a_config,
    sr03b_config,
    sr04_config,
    timed_order,
    until,
    until_done,
)

STEPS = 100_000
SEED = 9950300
"""The first seed of this module's runs."""


# --- The small plant with batteries: the first charges and the run to the horizon ------------------------------------


@dataclass
class Sr02:
    """One run of the small plant with batteries with the test policies: the plant, its invariants, the steps, every
    event, the missions by id and the battery level of each vehicle when its charge started."""

    plant: Plant
    invariants: PlantInvariants
    steps: int = 0
    events: list[DomainEvent] = field(default_factory=list)
    missions: dict[str, Mission] = field(default_factory=dict)
    arrival_level: dict[str, float] = field(default_factory=dict)


def run_sr02() -> Sr02:
    """``sr02_config()`` with ``test_controller`` (charging ``ThresholdThenFull(0.2)``) and the fixed demand of
    :data:`SR01_ROWS`, with ``PlantInvariants`` after every event, to its horizon, bounded by :data:`STEPS`."""
    config = sr02_config()
    env = plant_environment(config)
    plant = build_plant(
        env, config, controller=test_controller(config), demand=fixed_demand(orders_of(config, *SR01_ROWS))
    )
    found = Sr02(plant, PlantInvariants(plant))
    vehicles = {agv.id: agv for fleet in plant.fleets.values() for agv in fleet.vehicles}

    def confirmed(event: MissionConfirmed) -> None:
        found.missions[event.mission] = next(m for m in vehicles[event.agv].queue if m.id == event.mission)

    def started(event: ChargingStarted) -> None:
        level = vehicles[event.agv].battery_level_now()
        assert level is not None
        found.arrival_level[event.agv] = level

    env.bus.subscribe(confirmed, (MissionConfirmed,))
    env.bus.subscribe(started, (ChargingStarted,))
    env.bus.subscribe(found.events.append, "*")
    found.steps = checked_run(plant, steps=STEPS)()
    return found


def test_sr02_charges_before_any_mission() -> None:
    """In the small plant with batteries, at 0 every vehicle is idle with level 0.20, at the threshold, and
    is sent to the station of its interface; its parking place is freed when it leaves the parking node. Each arrives
    after 11 m (1 + 2 + 1 + 1 + 5 + 1), at 13.0, with 0.2 - 0.0011 = 0.1989 kWh, charges for (1 - 0.1989) / 0.001 =
    801.1 s, not 800 s, to 814.1, and takes no mission before its ``charging.left``; its station place is freed when it
    leaves the station's node."""
    found = run_sr02()
    plant, events = found.plant, found.events
    assert plant.env.failure is None
    vehicles = {agv.id: interface for interface in ("A", "B", "C") for agv in plant.fleets[interface].vehicles}
    assert sorted(vehicles) == ["A-1", "B-1", "C-1"]

    decided = [(e.t, e.slot, e.decision, e.subjects) for e in events if isinstance(e, DecisionApplied) and e.t == 0]
    assert decided == [
        (0, "charging", "charge", (agv, f"station-{interface}")) for agv, interface in sorted(vehicles.items())
    ]
    for agv, interface in vehicles.items():
        own = [e for e in events if getattr(e, "agv", None) == agv]
        (reserved,) = [e for e in own if isinstance(e, ChargingReserved)]
        assert (reserved.t, reserved.station, reserved.from_queue) == (0, f"station-{interface}", False)
        # the parking place is freed when the vehicle leaves the parking node, not at the decision
        left_parking = next(e for e in own if isinstance(e, ParkingLeft))
        first_move = next(e for e in own if isinstance(e, AgvMoveStarted))
        assert left_parking.area == f"parking-{interface}"
        assert first_move.from_node == f"P{interface}" and first_move.seq < left_parking.seq
        assert left_parking.t == 0
        # 11 m to the station, at 13.0, with 0.1989 kWh
        (charging,) = [e for e in own if isinstance(e, ChargingStarted)]
        travelled = [e for e in own if isinstance(e, AgvMoveStarted) and e.seq < charging.seq]
        assert sum(e.motion["distance"] for e in travelled) == pytest.approx(11.0, abs=1e-12)
        assert travelled[-1].to_node == f"S{interface}"
        assert charging.t == approx(13.0) and charging.station == f"station-{interface}"
        assert found.arrival_level[agv] == pytest.approx(0.1989, abs=1e-12)
        # 801.1 s of charge, to 814.1 (814.0999999999999 in floats)
        (ended,) = [e for e in own if isinstance(e, ChargingEnded)]
        assert ended.t == approx(814.1) and ended.t - charging.t == approx(801.1)
        # the station place is freed when the vehicle leaves the station's node
        (left_station,) = [e for e in own if isinstance(e, ChargingLeft)]
        leaving = next(e for e in own if isinstance(e, AgvMoveStarted) and e.seq > ended.seq)
        assert leaving.from_node == f"S{interface}" and leaving.seq < left_station.seq
        assert left_station.t == approx(814.1)
        # no mission before it left the station
        confirmed = [e for e in own if isinstance(e, MissionConfirmed)]
        assert confirmed and all(e.seq > left_station.seq for e in confirmed)
    assert all(not isinstance(e, MissionConfirmed) or e.t > 814.0 for e in events)


def test_sr02_runs_to_its_horizon_with_test_policies() -> None:
    """The small plant with batteries with ``test_controller`` (battery active, ``ThresholdThenFull(0.2)``) and the
    fixed demand of :data:`SR01_ROWS` runs to 3600 s with ``PlantInvariants`` after every event and no failure. Each
    vehicle charges once, at the start; after the charges no vehicle reaches the threshold again before 3600. Orders 1
    to 3 complete at the instants of the small reference plant: the trucks arrive at their appointments and the
    vehicles, charged by 814.1, catch up with order 1 within its lead."""
    found = run_sr02()
    plant, events = found.plant, found.events
    env = plant.env
    failed = [event for event in events if isinstance(event, RunFailed)]
    assert env.now == plant.horizon == 3600.0 and env.failure is None and failed == []
    assert found.steps < STEPS and found.invariants.checked == len(events)
    # the size of the run, releases left out: a vehicle with a body lets go of several resources in one release
    assert sum(not isinstance(event, TrafficReleased) for event in events) > 7_500
    charges = Counter(e.agv for e in events if isinstance(e, ChargingStarted))
    assert charges == Counter({"A-1": 1, "B-1": 1, "C-1": 1})
    orders = plant.orders()
    assert [order.completed for order in orders] == [True, True, True, False, False]
    assert [order.loading_end for order in orders[:3]] == [approx(2052.3), approx(2653.9), approx(3252.3)]
    done = Counter((m.agv.id, mission_type(m.origin)) for m in found.missions.values() if m.concluded_at is not None)
    assert done == Counter({("A-1", "A"): 30, ("B-1", "B"): 30, ("C-1", "C"): 18})
    for fleet in plant.fleets.values():
        for agv in fleet.vehicles:
            level = agv.battery_level_now()
            assert level is not None and 0.2 < level < 1.0
    concluded = [e for e in events if isinstance(e, MissionConcluded)]
    assert concluded and min(e.t for e in concluded) > 814.1


# --- helpers of the scripted cases ------------------------------------------------------------------------------------


def stock(plant: Plant, count: int, sku: str = "S1") -> list[Pallet]:
    """`count` pallets of `sku` in the slots of rack 0 at level 0, by span, then place, then side."""
    rack = plant.racks[0]
    slots = [rack.slot(span, place, side, 0) for span in range(2) for place in range(3) for side in ("left", "right")]
    return [create_pallet(slot, plant.coordinator.skus[sku]) for slot in slots[:count]]


class ChargeWhenReady:
    """A charging slot that sends `name` to charge at the station `station` (by key of ``plant.stations``) once, when it
    is ready to start a queued mission (``VEHICLE_READY``), and decides nothing else."""

    listens = frozenset({Trigger.VEHICLE_READY})

    def __init__(self, plant: Any, name: str, station: str) -> None:
        self.plant, self.name, self.station = plant, name, station
        self.sent: float | None = None

    def decide(self, view: PlantView) -> Charge | None:
        if self.sent is not None:
            return None
        for agv in view.ready_vehicles():
            if agv.id == self.name:
                self.sent = view.now
                return Charge(agv, self.plant().stations[self.station], 1.0)
        return None


# --- A C vehicle sent to charge loses its queued C missions and its truck --------------------------------------------


def test_a_dedicated_vehicle_sent_to_charge_loses_its_truck() -> None:
    """In the small plant with batteries with dedicated C, two C vehicles, ``ThresholdThenFull(0.2)`` and the other
    vehicles at 0.9: order X of three pallets in column 11, its truck at the dock. C-1, called V1 below, at 0.2005, is
    given the pallet at (3, 11) and, queued, those at (2, 11) and (1, 11); the first confirmation dedicates it to X. The
    mission brings V1 below the threshold and completes; before the next would start, the charging slot sends V1 to
    charge: the two queued missions are revoked (``mission.revoked``, ``MISSION_REVOKED``), never started, their pallets
    still committed to X's order in staging; ``dedication.ended`` with ``charging`` and ``DEDICATION_ENDED`` (subject
    X). C-2's mission for X is then accepted and dedicates C-2. V1, charged, is not dedicated to X: its mission for X is
    refused ``truck_dedicated`` while C-2 holds X, and accepted once C-2 is sent to charge; the truck's departure ends
    V1's new dedication with ``departed``. The levels stay above 0, so no revocation is refused (the fleet layer's
    behaviour at 0 is not asserted here)."""
    config = sr02_config().with_overrides(
        {
            "fleets.management_C": "dedicated",
            "fleets.N_C": 2,
            "network.parking_capacity.C": 2,
            "energy.initial_charge": 0.9,
            "run.seed": SEED + 1,
        }
    )
    watching = Watching(MISSIONS_C_TRIGGERS)
    plant = plant_with(
        config, [timed_order(1, 600.0, (("S1", 3),), arrival=650.0)], missions_ab=IdleSlot(), missions_c=watching
    )
    env, area = plant.env, plant.areas[0]
    v1, v2 = plant.fleets["C"].vehicles
    assert v1.battery is not None
    v1.battery.level = 0.2005  # before activation, as the builder sets it
    invariants = PlantInvariants(plant)
    pallets = stock(plant, 3)
    view = plant.coordinator.view
    fleet_b, fleet_c = plant.fleets["B"], plant.fleets["C"]
    (b,) = fleet_b.vehicles
    events: list[DomainEvent] = recorded(plant, MissionRevoked, DedicationStarted, DedicationEnded, ChargingReserved)
    levels: dict[str, float] = {}
    found: dict[str, Any] = {}

    def concluded(event: MissionConcluded) -> None:
        if event.agv == v1.id and "first" not in levels:
            level = v1.battery_level_now()
            assert level is not None
            levels["first"] = level

    env.bus.subscribe(concluded, (MissionConcluded,))

    def refused(call: Any) -> str:
        with pytest.raises(InvalidDecision) as error:
            call()
        return error.value.rule

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        (order,) = plant.orders()
        for pallet in pallets:
            yield from until_done(env, fleet_b.assign(pallet, view.drop_position(order), b))
        truck = order.truck
        assert truck is not None
        staged = {p.holder: p for p in pallets}
        third, second, first = (staged[area.position(row, 10)] for row in range(3))  # rows 1, 2, 3 of column 11
        found["start"] = v1.battery_level_now()
        current = fleet_c.assign(first, view.truck_position(order), v1)
        found["dedicated"] = (view.dedication(v1), view.dedicated_to(truck))
        found["v2 before"] = refused(lambda: fleet_c.assign(second, truck.positions[5], v2))
        queued = [fleet_c.assign(second, view.truck_position(order), v1, after=current)]
        queued.append(fleet_c.assign(third, view.truck_position(order), v1, after=queued[0]))
        found["queued"] = queued
        yield from until_done(env, current)
        while view.dedication(v1) is not None:
            yield env.timeout(0.5)
        found["revoked"] = [
            (m.state.value, m.started_at, view.commitment(m.pallet) is order, m.pallet.holder in area.positions)
            for m in queued
        ]
        found["pick"] = view.pick_pallets(order)
        taking = fleet_c.assign(second, view.truck_position(order), v2)
        found["v2"] = (view.dedication(v2), view.dedicated_to(truck))
        while not fleet_c.charging(v1):
            yield env.timeout(0.5)
        while fleet_c.charging(v1):
            yield env.timeout(0.5)
        yield from until_done(env, taking)
        refusal = refused(lambda: fleet_c.assign(third, view.truck_position(order), v1))
        found["v1 after"] = (view.dedication(v1), refusal)
        fleet_c.charge(v2, plant.stations["C"], 1.0)
        found["v2 charging"] = (view.dedication(v2), view.dedicated_to(truck))
        last = fleet_c.assign(third, view.truck_position(order), v1)
        found["v1 again"] = (view.dedication(v1), view.dedicated_to(truck))
        yield from until_done(env, last)
        found["end"] = (order.completed, view.dedication(v1), view.dedicated_to(truck))

    env.process(script())
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert env.failure is None and invariants.checked > 0
    (order,) = plant.orders()
    truck_id = f"truck-order-{order.sequence}"
    assert found["start"] > 0.2 and 0 < levels["first"] <= 0.2  # below the threshold during the mission
    assert [getattr(t, "id", None) for t in found["dedicated"]] == [truck_id, v1.id]
    assert found["v2 before"] == "truck_dedicated"
    queued = found["queued"]
    assert found["revoked"] == [("revoked", None, True, True)] * 2
    assert set(found["pick"]) == {m.pallet for m in queued}
    assert [getattr(t, "id", None) for t in found["v2"]] == [truck_id, v2.id]
    assert found["v1 after"] == (None, "truck_dedicated")
    assert found["v2 charging"] == (None, None)
    assert [getattr(t, "id", None) for t in found["v1 again"]] == [truck_id, v1.id]
    assert found["end"] == (True, None, None)
    # the charge at the end of V1's first mission: the revocations, the last first, the dedication, then the place
    revoked = [e for e in events if isinstance(e, MissionRevoked)]
    assert [e.mission for e in revoked] == [queued[1].id, queued[0].id]  # the last first
    charge_at = revoked[0].t
    at_charge = [(type(e).__name__, getattr(e, "agv", None)) for e in events if e.t == charge_at]
    assert at_charge == [
        ("MissionRevoked", v1.id),
        ("MissionRevoked", v1.id),
        ("DedicationEnded", v1.id),
        ("ChargingReserved", v1.id),
    ]
    ends = [(e.agv, e.truck, e.reason) for e in events if isinstance(e, DedicationEnded)]
    assert ends == [(v1.id, truck_id, "charging"), (v2.id, truck_id, "charging"), (v1.id, truck_id, "departed")]
    starts = [(e.agv, e.truck) for e in events if isinstance(e, DedicationStarted)]
    assert starts == [(v1.id, truck_id), (v2.id, truck_id), (v1.id, truck_id)]
    assert {(charge_at, "mission_revoked", m.id) for m in queued} <= set(watching.raised)
    assert (charge_at, "dedication_ended", truck_id) in watching.raised


# --- Physical changes of an instant come before its decision round ---------------------------------------------------


class Asked:
    """A barrier slot that wraps `slot` (None: decides nothing, listening to `listens`) and appends ``("asked", name,
    seen)`` to `log` at each ask at or after `since`, `seen` being what `look(view)` returns then."""

    def __init__(
        self,
        name: str,
        log: list[Any],
        slot: Any = None,
        *,
        listens: frozenset[StrEnum] = frozenset(),
        since: float = 0.0,
        look: Any = None,
    ) -> None:
        self.name, self.log, self.slot, self.since, self.look = name, log, slot, since, look
        self.listens = slot.listens if slot is not None else listens

    def decide(self, view: PlantView) -> Any:
        if view.now >= self.since:
            self.log.append(("asked", self.name, None if self.look is None else self.look(view)))
        return None if self.slot is None else self.slot.decide(view)


T_SAME = 100.0
"""The instant of the same-instant scenario: four physical changes at once."""

CONFIRM_B = 58.89999999999999
"""When B-1 is given its mission so that its drop-off ends at exactly :data:`T_SAME`: :func:`find_confirmations`."""

CONFIRM_A = 73.10000000000001
"""When A-1 is given its mission so that it concludes at exactly :data:`T_SAME`: :func:`find_confirmations`."""


@dataclass
class SameInstant:
    """One run of the same-instant scenario: the plant, its invariants (when observed), the log of asks and events from
    :data:`T_SAME`, and the missions ``A``, ``B`` and ``queued``."""

    plant: Plant
    invariants: PlantInvariants | None
    log: list[Any]
    missions: dict[str, Mission]
    staged: Pallet


def run_same_instant(confirm_b: float, confirm_a: float, *, observed: bool = True) -> SameInstant:
    """The same-instant scenario (``sr02_config()`` with the vehicles at 0.9 and A-1 at 0.2005; order 1 of one pallet
    issued at 1, its truck arriving at :data:`T_SAME`; order 2 of one pallet issued at ``T_SAME - 5``; two S1 pallets
    stocked in rack 0's second span), run to ``T_SAME + 1``: B-1 is given order 1's stocked pallet at `confirm_b`, A-1
    order 1's produced pallet at `confirm_a` (to rack 0's first slot), and B-1 a queued B mission for order 2 at
    ``T_SAME - 4``. With `observed`, ``PlantInvariants`` are attached."""
    config = sr02_config().with_overrides({"energy.initial_charge": 0.9, "run.seed": SEED + 2})
    rows = [timed_order(1, 1.0, (("S1", 1),), arrival=T_SAME), timed_order(2, T_SAME - 5.0, (("S1", 1),))]
    log: list[Any] = []
    plant: Plant

    def physical(view: PlantView) -> tuple[Any, ...]:
        truck = plant.docks[0].truck
        ready = plant.stands[0].position.pallet
        return (
            staged.holder is plant.areas[0].position(2, 10),
            None if truck is None else truck.id,
            None if ready is None else (ready.id, float(ready.created_at)),
        )

    base = test_controller(config)
    slots = {
        "area_assignment": Asked("area_assignment", log, base.area_assignment, since=T_SAME, look=physical),
        "charging": Asked("charging", log, base.charging, since=T_SAME, look=physical),
        "missions_ab": Asked(
            "missions_ab",
            log,
            listens=MISSIONS_AB_TRIGGERS,
            since=T_SAME,
            look=lambda view: view.free_vehicles(view.fleet_of("A")),
        ),
        "missions_c": Asked("missions_c", log, listens=MISSIONS_C_TRIGGERS, since=T_SAME),
        "rest": Asked("rest", log, base.rest, since=T_SAME),
    }
    plant = plant_with(config, rows, **slots)
    env = plant.env
    (a,), (b,) = plant.fleets["A"].vehicles, plant.fleets["B"].vehicles
    assert a.battery is not None
    a.battery.level = 0.2005
    invariants = PlantInvariants(plant) if observed else None
    rack = plant.racks[0]
    staged = create_pallet(rack.slot(1, 2, "right", 0), plant.coordinator.skus["S1"])
    later = create_pallet(rack.slot(1, 1, "right", 0), plant.coordinator.skus["S1"])
    view = plant.coordinator.view
    missions: dict[str, Mission] = {}
    env.bus.subscribe(lambda event: log.append(("event", event)) if event.t >= T_SAME else None, "*")

    def script() -> Iterator[simpy.Event]:
        yield from until(env, confirm_b)
        first = plant.orders()[0]
        missions["B"] = plant.fleets["B"].assign(staged, view.drop_position(first), b)
        yield from until(env, confirm_a)
        pallet = plant.stands[0].position.pallet
        assert pallet is not None
        missions["A"] = plant.fleets["A"].assign(pallet, rack.slot(0, 0, "left", 0), a)
        yield from until(env, T_SAME - 4.0)
        _, second = plant.orders()
        if missions["B"].concluded_at is None:
            missions["queued"] = plant.fleets["B"].assign(later, view.drop_position(second), b, after=missions["B"])

    env.process(script())
    checked_run(plant, steps=STEPS, until=T_SAME + 1.0)()
    return SameInstant(plant, invariants, log, missions, staged)


def find_confirmations(bound: int = 60) -> tuple[float, float]:
    """Find :data:`CONFIRM_B` and :data:`CONFIRM_A` again: the instants at which B-1's drop-off and A-1's conclusion end
    at exactly :data:`T_SAME`. A mission's end is a sum of phases rounded at each step, so no confirmation instant can
    be computed: the durations are measured once (B given at 20, A at 30), then the floats around ``T_SAME - duration``
    are tried, nearest first, at most `bound` units in the last place on each side, B first (A at its guess), then A (B
    at the instant found). ``AssertionError`` when none is found."""
    probe = run_same_instant(20.0, 30.0, observed=False)
    b_end, a_end = probe.missions["B"].dropped_off_at, probe.missions["A"].concluded_at
    assert b_end is not None and a_end is not None
    guess_b, guess_a = T_SAME - (b_end - 20.0), T_SAME - (a_end - 30.0)

    def search(guess: float, end: Callable[[float], float | None]) -> float:
        unit = math.ulp(guess)
        for step in sorted(range(-bound, bound + 1), key=abs):
            if end(guess + step * unit) == T_SAME:
                return guess + step * unit
        raise AssertionError(f"no instant within {bound} ulps of {guess!r} ends at {T_SAME}")

    confirm_b = search(guess_b, lambda c: run_same_instant(c, guess_a, observed=False).missions["B"].dropped_off_at)
    confirm_a = search(guess_a, lambda c: run_same_instant(confirm_b, c, observed=False).missions["A"].concluded_at)
    return confirm_b, confirm_a


def test_the_confirmation_instants_of_the_same_instant_scenario_are_found_again() -> None:
    """:func:`find_confirmations` finds :data:`CONFIRM_B` and :data:`CONFIRM_A`, so that a change of the motion code
    that moves them is seen here, with the instants to use instead."""
    assert find_confirmations() == (CONFIRM_B, CONFIRM_A)


def test_physical_updates_of_an_instant_come_before_its_round() -> None:
    """:func:`run_same_instant` with ``ThresholdThenFull(0.2)``. At t = 100, at the same engine
    instant: B-1's drop-off of order 1's pallet at (3, 11) ends, with a B mission for order 2 queued behind it; order
    1's truck, first in its dock's queue, arrives; A-1 concludes its A mission below the threshold; and order 2's
    pallet becomes ready on the line (its batch assigned at its release, 95). The missions are given at
    :data:`CONFIRM_B` and :data:`CONFIRM_A` so that both end at exactly 100.0 (:func:`find_confirmations`), and the
    test checks they did.

    A-1's ``mission.concluded`` comes before the first slot is asked at 100, and then the pallet is in staging, the
    truck admitted and the new pallet on the stand. The slots are asked in the round's order: area assignment
    (``PALLET_STORED``), charging (A-1 sent to charge), missions A and B (A-1 not among ``free_vehicles``), missions
    C, rest. B-1's queued mission starts at 100, after the charging slot was asked, in the end of the round."""
    found = run_same_instant(CONFIRM_B, CONFIRM_A)
    plant, log, missions = found.plant, found.log, found.missions
    a = plant.fleets["A"].vehicles[0]
    assert plant.env.failure is None and found.invariants is not None and found.invariants.checked > 0
    # the four physical changes at exactly 100.0
    assert missions["B"].dropped_off_at == T_SAME and missions["A"].concluded_at == T_SAME
    level = a.battery_level_now()
    assert level is not None and level < 0.2
    asked = [entry for entry in log if entry[0] == "asked"]
    first_ask = log.index(asked[0])
    concluded = next(
        index
        for index, entry in enumerate(log)
        if entry[0] == "event" and isinstance(entry[1], MissionConcluded) and entry[1].mission == missions["A"].id
    )
    assert concluded < first_ask
    assert asked[0][1] == "area_assignment"
    assert asked[0][2] == (True, "truck-order-1", ("pallet-3", T_SAME))  # staged, admitted, ready: before any slot
    order = [name for _, name, _ in asked]
    firsts = [name for index, name in enumerate(order) if name not in order[:index]]
    assert firsts == ["area_assignment", "charging", "missions_ab", "missions_c", "rest"]
    events = [entry[1] for entry in log if entry[0] == "event"]
    applied = [e for e in events if isinstance(e, DecisionApplied)]
    assert [(e.t, e.slot, e.decision, e.subjects[0]) for e in applied][0] == (T_SAME, "charging", "charge", a.id)
    (free_a,) = {seen for _, name, seen in asked if name == "missions_ab"}
    assert free_a == ()  # A-1, sent to charge, is not free
    # no queued mission starts before the charging slot was asked
    charging_asked = log.index(next(entry for entry in log if entry[:2] == ("asked", "charging")))
    started = [
        index
        for index, entry in enumerate(log)
        if entry[0] == "event" and isinstance(entry[1], MissionStarted) and entry[1].t == T_SAME
    ]
    assert [log[index][1].mission for index in started] == [missions["queued"].id]
    assert started[0] > charging_asked
    assert missions["queued"].started_at == T_SAME


def test_a_shared_c_vehicle_sent_to_charge_loses_its_queued_missions() -> None:
    """Under shared management of C (``sr02_config()``, the vehicles at 0.9): C-1 is given two C missions for order 1's
    truck, the second queued after the first, outside a round. In the round that follows, before the first starts, the
    charging slot sends C-1 to charge: both missions are revoked, the last first, never started, their pallets still
    committed to the order in staging and listed again by ``pick_pallets``; no ``dedication.*`` event, since nothing was
    dedicated."""
    config = sr02_config().with_overrides({"energy.initial_charge": 0.9, "run.seed": SEED + 3})
    plant: Plant
    charging = ChargeWhenReady(lambda: plant, "C-1", "C")
    plant = plant_with(
        config,
        [timed_order(1, 600.0, (("S1", 2),), arrival=650.0)],
        missions_ab=IdleSlot(),
        missions_c=IdleSlot(),
        charging=charging,
    )
    env, area = plant.env, plant.areas[0]
    invariants = PlantInvariants(plant)
    pallets = stock(plant, 2)
    view = plant.coordinator.view
    fleet_b, fleet_c = plant.fleets["B"], plant.fleets["C"]
    (b,), (c,) = fleet_b.vehicles, fleet_c.vehicles
    events: list[DomainEvent] = recorded(plant, MissionRevoked, DedicationStarted, DedicationEnded, ChargingReserved)
    found: dict[str, Any] = {}

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        (order,) = plant.orders()
        for pallet in pallets:
            yield from until_done(env, fleet_b.assign(pallet, view.drop_position(order), b))
        first, second = view.pick_pallets(order)
        current = fleet_c.assign(first, view.truck_position(order), c)
        queued = fleet_c.assign(second, view.truck_position(order), c, after=current)
        found["missions"] = (current, queued)
        yield env.timeout(1.0)
        found["after"] = (
            [(m.state.value, m.started_at) for m in (current, queued)],
            [(view.commitment(p) is order, p.holder in area.positions) for p in (first, second)],
            set(view.pick_pallets(order)) == {first, second},
            c.queue,
            fleet_c.charging(c),
        )

    env.process(script())
    checked_run(plant, steps=STEPS, until=1200.0)()
    assert env.failure is None and invariants.checked > 0
    current, queued = found["missions"]
    states, committed, listed, queue, charging_now = found["after"]
    assert states == [("revoked", None), ("revoked", None)]
    assert committed == [(True, True), (True, True)] and listed and queue == () and charging_now
    assert [(type(e).__name__, getattr(e, "mission", None)) for e in events] == [
        ("MissionRevoked", queued.id),
        ("MissionRevoked", current.id),
        ("ChargingReserved", None),
    ]
    assert events[0].t == charging.sent == current.confirmed_at


def test_an_a_vehicle_sent_to_charge_keeps_its_queued_mission() -> None:
    """Only C missions are revoked by a charge (``sr02_config()``, the vehicles at 0.9): at 605 the missions slot gives
    A-1 the A mission of order 1's first pallet; in the same round, before it starts, the charging slot sends A-1 to
    charge at ``station-A``. The mission is not revoked: it stays in A-1's queue through the charge and starts after it,
    its unloaded travel routed from the station's node, where the charge left the vehicle (the expected origin
    recomputed)."""
    config = sr02_config().with_overrides({"energy.initial_charge": 0.9, "run.seed": SEED + 4})
    plant: Plant
    charging = ChargeWhenReady(lambda: plant, "A-1", "A")
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 1),))], charging=charging)
    env = plant.env
    invariants = PlantInvariants(plant)
    (a,) = plant.fleets["A"].vehicles
    events: list[DomainEvent] = []
    env.bus.subscribe(lambda event: events.append(event) if getattr(event, "agv", None) == a.id else None, "*")
    during: list[tuple[str, ...]] = []
    env.bus.subscribe(
        lambda event: during.append(tuple(m.id for m in a.queue)) if event.agv == a.id else None, (ChargingStarted,)
    )
    checked_run(plant, steps=STEPS, until=1200.0)()
    assert env.failure is None and invariants.checked > 0
    (confirmed,) = [e for e in events if isinstance(e, MissionConfirmed)][:1]
    assert charging.sent == approx(605.0) == confirmed.t
    assert not [e for e in events if isinstance(e, MissionRevoked)]
    assert during == [(confirmed.mission,)]  # still queued while it charges
    left = next(e for e in events if isinstance(e, ChargingLeft))
    started = next(e for e in events if isinstance(e, MissionStarted) and e.mission == confirmed.mission)
    leg = next(e for e in events if isinstance(e, AgvRouted) and e.seq > started.seq)
    ended = next(e for e in events if isinstance(e, ChargingEnded))
    assert started.t == ended.t and (leg.origin, leg.reason) == ("SA", "travel") and left.seq > started.seq


# --- EnergyAware by its registry name takes the reserve the plant derives --------------------------------------------


def truckload_battery_config(hours: int) -> PlantConfig:
    """The truckload plant: orders of a truckload (33 pallets over 12 SKUs, automatic profiles) about
    every 15 minutes, every count left to the sizer, and a battery of 0.1 kWh at 0.0001 kWh a metre (1,000 m of
    range), charged at 0.001 kWh a second; `hours` of observation, no warm-up."""
    vehicle = {
        "v_loaded": 1,
        "v_unloaded": 1,
        "acceleration": 0.5,
        "deceleration": 0.5,
        "t_pickup_base": 4,
        "t_dropoff_base": 4,
        "vehicle_length": 0,
        "min_gap": 0,
    }
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    config = PlantConfig(
        demand=DemandConfig(
            sku_count=12,
            Q=33,
            composition=Profiles(
                profile_count=4,
                profile_mode="automatic",
                code_shares={"A": 0.2, "B": 0.3, "C": 0.5},
                pallet_shares={"A": 0.5, "B": 0.3, "C": 0.2},
                profiles_per_sku_min=1,
                profiles_per_sku_max=2,
                profile_seed=1,
                concentration_mode="simplified",
            ),
            order_interarrival_time=Dist.exponential(900),
            order_lead_time=Dist.constant(2400),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=1800,
        ),
        production=ProductionConfig(pallet_production_time=20),
        docks=DockConfig(staging_areas_by_dock=2),
        warehouse=WarehouseConfig(warehouse_layout="longitudinal", rack_span_positions=3, n_levels=4, search_radius=1),
        network=NetworkConfig(d_1=5, d_2=5, d_3=5),
        fleets=FleetsConfig(
            A=VehicleConfig(**vehicle, **lift),
            B=VehicleConfig(**vehicle, **lift),
            C=VehicleConfig(**vehicle),
            management_AB="separate",
            management_C="shared",
        ),
        energy=EnergyConfig(
            battery="active", E_max=0.1, consumption_by_meter=0.0001, charging_rate=0.001, initial_charge=1
        ),
        run=RunConfig(warm_up=0, observation_duration=hours * 3600, seed=42),
    )
    config = prepare_demand(config).config
    report = size(
        DemandSummary.from_config(config, pallet_shares=demand_shares(config)), Targets.from_config(config), config
    )
    assert report.ok, report.errors
    return report.config


def run_truckload(hours: int, charging: object, traffic: str) -> tuple[Plant, PlantCollectors]:
    """The truckload plant (:func:`truckload_battery_config`) with the policies of ``SR01_POLICIES`` but `charging` and
    `traffic`, the built-in demand and the plant's KPIs, run to its horizon (bounded by :data:`STEPS` per hour)."""
    config = truckload_battery_config(hours)
    controller = plant_controller(**{**SR01_POLICIES, "charging": charging, "traffic": traffic})
    plant = build_plant(plant_environment(config), config, controller=controller, demand=builtin_demand())
    collectors = plant.attach_kpis()
    checked_run(plant, steps=STEPS * hours)()
    return plant, collectors


def test_energy_aware_by_name_does_not_empty_a_battery() -> None:
    """The truckload plant with ``charging="EnergyAware"`` and ``StandardTrafficPolicy``. With a reserve of 0 the run
    fails ``battery_depleted``: a mission given to a vehicle on a rest move starts with no ``VEHICLE_READY``, so the
    policy's ready rule never sees it, and B-1 is sent to charge from a staging row with too little left to arrive. By
    its name the policy takes the reserve the plant derives from its network: the run reaches its hour with every
    fleet that spent more than its initial energy charged."""
    plant, collectors = run_truckload(1, "EnergyAware", "StandardTrafficPolicy")
    env = plant.env
    assert env.failure is None and env.now == plant.horizon == 3600.0
    for key, kpis in collectors.fleets.items():
        scalars = kpis.scalars()
        if scalars[f"fleet-{key}/energy_consumed"] > 0.1 * len(plant.fleets[key].vehicles):
            assert scalars[f"fleet-{key}/charges"] >= 1, key
    assert collectors.fleets["B"].scalars()["fleet-B/charges"] >= 1


@pytest.mark.parametrize("name", sorted(REFERENCE_POLICIES["charging"]))
def test_every_named_charging_policy_keeps_the_batteries(name: str) -> None:
    """The truckload plant with an active battery, run to its horizon of two hours under each named charging policy
    of the registry and ``StandardTrafficPolicy`` (the traffic policy for fleets that charge: under ``WaitOnly`` two
    vehicles of one fleet can deadlock where one leaves its station to park while the other leaves the parking area to
    charge, a known limit of the plant), ends with no
    failure, and every fleet that spent more than the energy its vehicles started with (each of the three) has
    charged."""
    plant, collectors = run_truckload(2, name, "StandardTrafficPolicy")
    env = plant.env
    assert env.failure is None and env.now == plant.horizon == 7200.0
    needed = []
    for key, kpis in collectors.fleets.items():
        scalars = kpis.scalars()
        if scalars[f"fleet-{key}/energy_consumed"] > 0.1 * len(plant.fleets[key].vehicles):
            needed.append(key)
            assert scalars[f"fleet-{key}/charges"] >= 1, key
    assert needed == ["A", "B", "C"]


@pytest.mark.timeout(120)  # at most about 6 s a network (the load plant's), serially
@pytest.mark.parametrize(
    "scenario",
    [
        pytest.param(sr01_config, id="sr01-and-sr02"),
        pytest.param(sr03a_config, id="sr03a"),
        pytest.param(sr03b_config, id="sr03b"),
        pytest.param(sr04_config, id="sr04"),
        pytest.param(lambda: truckload_battery_config(1), id="truckload"),
    ],
)
def test_no_travel_is_longer_than_the_bound_of_the_reserve(scenario: Callable[[], PlantConfig]) -> None:
    """The bound of the derived reserve, against the routes as the fleet layer composes them: on each reference network
    and the truckload plant's, every
    travel ``lane_route`` composes with the fleet's ``ShortestDistanceRouter`` is at most ``D + 2 * W``
    (``_travel_bound``), the term of each of the four travels in the named ``EnergyAware``'s reserve. The travels run
    between every two of: the nodes outside the rows (no way out or in), and, for each row and side, the position
    farthest from that side, with the way out of the row by that side or the way into it (its approach). A travel from
    or to a nearer position of the row has the same route outside the rows and a shorter way in the row."""
    config = scenario()
    env = plant_environment(config)
    composer = FixedComposer() if isinstance(config.demand.composition, CustomComposer) else None
    plant = build_plant(env, config, controller=named_controller(config), demand=builtin_demand(composer=composer))
    env.activate()
    fleet = plant.fleets["C"]
    lanes, graph, view = fleet.executor.lane_nodes, fleet.graph, fleet.traffic_controller.view
    ends: list[tuple[tuple[Any, ...], tuple[Any, ...], Any]] = [
        ((), (), node) for node in graph.nodes if node not in lanes
    ]
    for area in plant.areas:
        farthest: dict[tuple[Any, str], tuple[Any, ...]] = {}
        for position in area.positions:
            for operation in ("drop_off", "pick_up"):
                path = area.approach(position, operation)
                known = farthest.get((path[0], operation))
                if known is None or graph.path_length(path) > graph.path_length(known):
                    farthest[(path[0], operation)] = path
        ends += [(path[::-1], path, path[-1]) for path in farthest.values()]
    bound, longest, composed = _travel_bound(plant.network), 0.0, 0
    for head, _, origin in ends:
        for _, tail, destination in ends:
            if origin == destination:
                continue
            route = lane_route(
                fleet.router, view, RouteRequest(None, origin, destination), lane_nodes=lanes, head=head, tail=tail
            )
            if route is not None:
                composed += 1
                longest = max(longest, graph.path_length(route.nodes))
    assert composed > len(ends) and lanes
    assert longest <= bound, (longest, bound)
