"""Charging in the plant (companion E-01 to E-09, F-14, F-15, F-21, F-24, §16.2; plan 3b Task 44; acceptance AC-11,
AC-30, AC-48), and the gate of SR-02.

Only two pieces of charging are the plant's: the first decision point of every vehicle at activation (E-04), and the
revocation of a C vehicle's C missions and the end of its dedication when it is sent to charge (E-08). The rest (the
queue at a full station, the place held until departure, no mission before leaving the station, the pre-emption of a
rest move) is the generic layer's, exercised here through the plant.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import pytest
import simpy

from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.control import InvalidDecision
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    ChargingEnded,
    ChargingLeft,
    ChargingReserved,
    ChargingStarted,
    DecisionApplied,
    MissionConcluded,
    MissionConfirmed,
    MissionRevoked,
    MissionStarted,
    ParkingLeft,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, create_pallet
from simulatte.intralogistics.plant import (
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    DedicationEnded,
    DedicationStarted,
    Plant,
    PlantView,
    build_plant,
    mission_type,
    plant_environment,
)
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    IdleSlot,
    PlantInvariants,
    checked_run,
    fixed_demand,
    orders_of,
    plant_with,
    recorded,
    sr02_config,
    timed_order,
)

STEPS = 100_000
SEED = 9950300
"""The first seed of this module's runs."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


# --- SR-02 (§16.2): AC-48 and the gate --------------------------------------------------------------------------------


@dataclass
class Sr02:
    """One run of SR-02 with the test policies: the plant, its invariants, the steps, every event, the missions by id
    and the battery level of each vehicle when its charge started."""

    plant: Plant
    invariants: PlantInvariants
    steps: int = 0
    events: list[DomainEvent] = field(default_factory=list)
    missions: dict[str, Mission] = field(default_factory=dict)
    arrival_level: dict[str, float] = field(default_factory=dict)


def run_sr02() -> Sr02:
    """SR-02 with ``test_controller`` (charging ``ThresholdThenFull(0.2)``) and the fixed demand of §16.1, with
    ``PlantInvariants`` after every event, to its horizon, bounded by :data:`STEPS`."""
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


def test_ac48_sr02_charges_before_any_mission() -> None:
    """AC-48, E-04, E-05, E-06, F-15, F-16 (§16.2): at 0 every vehicle is idle with level 0.20, at the threshold, and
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
        # F-15: no mission before it left the station
        confirmed = [e for e in own if isinstance(e, MissionConfirmed)]
        assert confirmed and all(e.seq > left_station.seq for e in confirmed)
    assert all(not isinstance(e, MissionConfirmed) or e.t > 814.0 for e in events)


def test_sr02_runs_to_its_horizon_with_test_policies() -> None:
    """The gate of Task 44 (§16.2): SR-02 with ``test_controller`` (battery active, ``ThresholdThenFull(0.2)``) and the
    fixed demand of §16.1 runs to 3600 s with ``PlantInvariants`` after every event and no failure. Each vehicle charges
    once, at the start; after the charges no vehicle reaches the threshold again before 3600. Orders 1 to 3 complete
    at the instants of SR-01: the trucks arrive at their appointments and the vehicles, charged by 814.1, catch up
    with order 1 within its lead."""
    found = run_sr02()
    plant, events = found.plant, found.events
    env = plant.env
    failed = [event for event in events if isinstance(event, RunFailed)]
    assert env.now == plant.horizon == 3600.0 and env.failure is None and failed == []
    assert found.steps < STEPS and found.invariants.checked == len(events) > 10_000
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


def until(env: simpy.Environment, t: float) -> Iterator[simpy.Event]:
    """Wait until exactly `t` (the coordinator's ``_until``): a step that would overshoot is shortened, one that falls
    short is completed."""
    delay = t - float(env.now)
    yield env.timeout(delay)
    if env.now < t:
        yield env.timeout(t - env.now)


def until_done(env: simpy.Environment, mission: Mission, field: str = "concluded_at") -> Iterator[simpy.Event]:
    while getattr(mission, field) is None:
        yield env.timeout(0.5)


def stock(plant: Plant, count: int, sku: str = "S1") -> list[Pallet]:
    """`count` pallets of `sku` in the slots of rack 0 at level 0, by span, then place, then side."""
    rack = plant.racks[0]
    slots = [rack.slot(span, place, side, 0) for span in range(2) for place in range(3) for side in ("left", "right")]
    return [create_pallet(slot, plant.coordinator.skus[sku]) for slot in slots[:count]]


class Watching:
    """A barrier slot that listens to `listens`, records the raised pairs of each ask by ids and decides nothing."""

    def __init__(self, listens: frozenset[StrEnum]) -> None:
        self.listens = listens
        self.asked: list[tuple[float, tuple[tuple[str, str | None], ...]]] = []

    def decide(self, view: PlantView) -> None:
        pairs = tuple((str(trigger), getattr(subject, "id", None)) for trigger, subject in view.raised())
        self.asked.append((view.now, pairs))


# --- AC-11, E-08, F-03 ------------------------------------------------------------------------------------------------


def test_ac11_a_dedicated_vehicle_sent_to_charge_loses_its_truck() -> None:
    """AC-11, E-04, E-08, F-03 (SR-02 with dedicated C, two C vehicles, ``ThresholdThenFull(0.2)``, the other vehicles
    at 0.9): order X of three pallets in column 11, its truck at the dock. C-1 (V1), at 0.2005, is given the pallet at
    (3, 11) and, queued, those at (2, 11) and (1, 11); the first confirmation dedicates it to X. The mission brings V1
    below the threshold and completes; before the next would start, the charging slot sends V1 to charge: the two queued
    missions are revoked (``mission.revoked``, ``MISSION_REVOKED``), never started, their pallets still committed to X's
    order in staging; ``dedication.ended`` with ``charging`` and ``DEDICATION_ENDED`` (subject X). C-2's mission for X
    is then accepted and dedicates C-2. V1, charged, is not dedicated to X: its mission for X is refused
    ``truck_dedicated`` while C-2 holds X, and accepted once C-2 is sent to charge; the truck's departure ends V1's new
    dedication with ``departed``. The levels stay above 0, so no revocation is refused (plan 1's behaviour at 0 is not
    asserted here)."""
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
    raised = [pairs for t, pairs in watching.asked if t == charge_at]
    assert raised and {("mission_revoked", m.id) for m in queued} <= set(raised[0])
    assert ("dedication_ended", truck_id) in raised[0]


# --- AC-30, F-21, E-04 ------------------------------------------------------------------------------------------------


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


T30 = 100.0
"""The instant of AC-30: four physical changes at once."""

CONFIRM_B = 58.89999999999999
"""When B-1 is given its mission so that its drop-off ends at exactly :data:`T30` (found by trying the floats around
``100 - 41.1``; the sum of the phases is rounded at each step)."""

CONFIRM_A = 73.10000000000001
"""When A-1 is given its mission so that it concludes at exactly :data:`T30` (found as for :data:`CONFIRM_B`)."""


def test_ac30_physical_updates_then_the_round() -> None:
    """AC-30, F-21, E-04, F-09 (SR-02 with the vehicles at 0.9 and A-1 at 0.2005, ``ThresholdThenFull(0.2)``). At
    t = 100, at the same engine instant: B-1's drop-off of order 1's pallet at (3, 11) ends, with a B mission for order
    2 queued behind it; order 1's truck, first in its dock's queue, arrives; A-1 concludes its A mission below the
    threshold; and order 2's pallet becomes ready on the line (its batch assigned at its release, 95). The missions are
    given at :data:`CONFIRM_B` and :data:`CONFIRM_A` so that both end at exactly 100.0, and the test checks they did.

    When the first slot is asked at 100, the pallet is in staging, the truck admitted and the new pallet on the stand.
    The slots are then asked in the order of F-21: area assignment (``PALLET_STORED``), charging (A-1 sent to charge),
    missions A and B (A-1 not among ``free_vehicles``), missions C, rest. B-1's queued mission starts at 100, after the
    charging slot was asked, in the end of the round."""
    config = sr02_config().with_overrides({"energy.initial_charge": 0.9, "run.seed": SEED + 2})
    rows = [timed_order(1, 1.0, (("S1", 1),), arrival=T30), timed_order(2, T30 - 5.0, (("S1", 1),))]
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
        "area_assignment": Asked("area_assignment", log, base.area_assignment, since=T30, look=physical),
        "charging": Asked("charging", log, base.charging, since=T30, look=physical),
        "missions_ab": Asked(
            "missions_ab",
            log,
            listens=MISSIONS_AB_TRIGGERS,
            since=T30,
            look=lambda view: view.free_vehicles(view.fleet_of("A")),
        ),
        "missions_c": Asked("missions_c", log, listens=MISSIONS_C_TRIGGERS, since=T30),
        "rest": Asked("rest", log, base.rest, since=T30),
    }
    plant = plant_with(config, rows, **slots)
    env = plant.env
    (a,), (b,) = plant.fleets["A"].vehicles, plant.fleets["B"].vehicles
    assert a.battery is not None
    a.battery.level = 0.2005
    invariants = PlantInvariants(plant)
    rack = plant.racks[0]
    staged = create_pallet(rack.slot(1, 2, "right", 0), plant.coordinator.skus["S1"])
    later = create_pallet(rack.slot(1, 1, "right", 0), plant.coordinator.skus["S1"])
    view = plant.coordinator.view
    missions: dict[str, Mission] = {}
    env.bus.subscribe(lambda event: log.append(("event", event)) if event.t >= T30 else None, "*")

    def script() -> Iterator[simpy.Event]:
        yield from until(env, CONFIRM_B)
        first = plant.orders()[0]
        missions["B"] = plant.fleets["B"].assign(staged, view.drop_position(first), b)
        yield from until(env, CONFIRM_A)
        pallet = plant.stands[0].position.pallet
        assert pallet is not None
        missions["A"] = plant.fleets["A"].assign(pallet, rack.slot(0, 0, "left", 0), a)
        yield from until(env, T30 - 4.0)
        _, second = plant.orders()
        missions["queued"] = plant.fleets["B"].assign(later, view.drop_position(second), b, after=missions["B"])

    env.process(script())
    checked_run(plant, steps=STEPS, until=T30 + 1.0)()
    assert env.failure is None and invariants.checked > 0
    # the four physical changes at exactly 100.0
    assert missions["B"].dropped_off_at == T30 and missions["A"].concluded_at == T30
    level = a.battery_level_now()
    assert level is not None and level < 0.2
    asked = [entry for entry in log if entry[0] == "asked"]
    assert asked[0][1] == "area_assignment"
    assert asked[0][2] == (True, "truck-order-1", ("pallet-3", T30))  # staged, admitted, ready: before any slot
    order = [name for _, name, _ in asked]
    firsts = [name for index, name in enumerate(order) if name not in order[:index]]
    assert firsts == ["area_assignment", "charging", "missions_ab", "missions_c", "rest"]
    events = [entry[1] for entry in log if entry[0] == "event"]
    applied = [e for e in events if isinstance(e, DecisionApplied)]
    assert [(e.t, e.slot, e.decision, e.subjects[0]) for e in applied][0] == (T30, "charging", "charge", a.id)
    (free_a,) = {seen for _, name, seen in asked if name == "missions_ab"}
    assert free_a == ()  # A-1, sent to charge, is not free
    # no queued mission starts before the charging slot was asked
    charging_asked = log.index(next(entry for entry in log if entry[:2] == ("asked", "charging")))
    started = [
        index
        for index, entry in enumerate(log)
        if entry[0] == "event" and isinstance(entry[1], MissionStarted) and entry[1].t == T30
    ]
    assert [log[index][1].mission for index in started] == [missions["queued"].id]
    assert started[0] > charging_asked
    assert missions["queued"].started_at == T30
