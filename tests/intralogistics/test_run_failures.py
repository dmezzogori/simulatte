"""Energy and deadlocks end the run (design §5.7, companion E-03): a drain that would take a battery below zero, and a
deadlock that no resolution breaks, fail it with a ``RunFailure`` at that event, leaving the model as it was; travels
plan to their claim horizon whatever the battery.

Every world runs :class:`FullReplay`; worlds with a ``ReservationController`` also run :class:`TrafficInvariants`.
The arcs are 10 m; ``TrapezoidalProfile(1.5, 0.8, 0.8)`` covers one from rest to rest in :data:`ARRIVAL`.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.events import RunFailed
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.builders import build_simple_system
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    AgvMoveEnded,
    AgvMoveStarted,
    ChargingEnded,
    TrafficDeadlock,
    TrafficReserved,
)
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import (
    FreeFlowController,
    KeepWaiting,
    Reaction,
    Reroute,
    TrafficView,
    TrafficWait,
)
from simulatte.intralogistics.travel import TravelOutcome
from tests.intralogistics.test_idle_traffic import SKU_A, lane
from tests.intralogistics.test_travel_motion import arrivals
from tests.intralogistics.traffic_support import FullReplay
from tests.intralogistics.traffic_support import TravelWorld as World
from tests.intralogistics.traffic_support import build, line, steady, vehicle, world

ARRIVAL = 8.541666666666668
"""The time of a 10 m arc from rest to rest under ``TrapezoidalProfile(1.5, 0.8, 0.8)`` as the travel executor plans
it: one unit in the last place above the profile's ``travel_time`` of 8.541666666666666."""


def cart(battery: float, **changes: Any) -> AGVType:
    """:func:`vehicle` of length 0 with `battery` and ``TrapezoidalProfile(1.5, 0.8, 0.8)``, with `changes`."""
    return dataclasses.replace(vehicle(battery=battery, profile=TrapezoidalProfile(1.5, 0.8, 0.8)), **changes)


def fails(w: World) -> RunFailure:
    """Run `w` and return the ``RunFailure`` that ends the run."""
    with pytest.raises(RunFailure) as caught:
        w.env.run()
    return caught.value


# --- battery ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("reserve", [False, True])
def test_a_drain_below_zero_fails_the_run_at_the_arrival(reserve: bool) -> None:
    """A battery of 9 for a 10 m arc of 10: the run fails at the arrival, before ``agv.move_ended``, with the vehicle
    on its departure node, its motion set, its holdings and its level as they were (E-03)."""
    w = world(lambda env: line(env, 2), {"A": "N0"}, reserve=reserve, agv_type=cart(9.0))
    w.go("A", "N1")
    failure = fails(w)
    agv = w.agvs["A"]
    assert failure.kind == "battery_depleted" and w.env.now == failure.diagnosis.time == ARRIVAL
    assert agv.current_node == w.nodes["N0"] and agv.motion is not None and agv.battery.level == 9.0
    assert not w.of(AgvMoveEnded) and len(w.of(AgvMoveStarted)) == 1
    diagnosis = failure.diagnosis
    assert diagnosis.vehicles == ("A",)
    assert diagnosis.held == ((("A", tuple(w.held("A"))),) if reserve else ())
    assert diagnosis.missions == () and diagnosis.requested == ()
    assert dict(diagnosis.detail or {}) == {
        "level": 9.0,
        "needed": 10.0,
        "cause": "arc",
        "mission": None,
        "purpose": "travel",
        "arc": "N0->N1",
        "distance": 10.0,
        "route": ("N0", "N1"),
        "node": "N0",
    }
    (failed,) = [e for e in w.replay.events if isinstance(e, RunFailed)]  # emitted with the diagnosis, last
    assert (failed.kind, failed.diagnosis["detail"]["arc"]) == ("battery_depleted", "N0->N1")
    assert w.replay.events[-1] is failed


def test_a_drain_to_exactly_zero_is_legal() -> None:
    """A battery of 10 for the same arc: the vehicle arrives with a level of 0."""
    w = world(lambda env: line(env, 2), {"A": "N0"}, agv_type=cart(10.0))
    w.go("A", "N1")
    w.env.run()
    assert w.outcomes == {"A": TravelOutcome.ARRIVED} and w.agvs["A"].battery.level == 0.0
    assert arrivals(w) == [("N1", ARRIVAL)]


def test_rounding_below_zero_is_tolerated() -> None:
    """A depletion that returns the level plus 1e-13 takes the battery below zero by rounding only: the level is 0 and
    the run goes on (the tolerance is 1e-9 of the capacity)."""
    w = world(lambda env: line(env, 2), {"A": "N0"}, agv_type=cart(10.0, depletion_fn=lambda d, w, s: 10.0 + 1e-13))
    w.go("A", "N1")
    w.env.run()
    assert w.outcomes == {"A": TravelOutcome.ARRIVED} and w.agvs["A"].battery.level == 0.0


@pytest.mark.parametrize("energy", [-1.0, math.nan])
def test_a_depletion_that_is_negative_or_nan_raises_naming_the_arc(energy: float) -> None:
    """The depletion function is user code: an energy below zero or NaN is refused at the arrival, with the level and
    the vehicle's node unchanged."""
    w = world(lambda env: line(env, 2), {"A": "N0"}, agv_type=cart(10.0, depletion_fn=lambda d, w, s: energy))
    w.go("A", "N1")
    with pytest.raises(ValueError, match=r"AGVType 'cart': depletion_fn returned .* for the arc N0->N1 .* >= 0"):
        w.env.run()
    assert w.agvs["A"].battery.level == 10.0 and w.agvs["A"].current_node == w.nodes["N0"]


def test_idle_power_that_overdraws_fails_at_the_accrual() -> None:
    """An idle power of 1 over 10 s at rest, with a level of 5: the run fails when the travel that starts at 10
    accounts it, before it moves, with the level unchanged and no ``agv.battery_changed``."""
    w = world(lambda env: line(env, 2), {"A": "N0"}, agv_type=cart(5.0, idle_power=1.0))
    w.go("A", "N1", at=10.0)
    failure = fails(w)
    agv = w.agvs["A"]
    assert (failure.kind, failure.diagnosis.time) == ("battery_depleted", 10.0)
    assert agv.battery.level == 5.0 and agv.current_node == w.nodes["N0"] and agv.motion is None
    assert not w.of(AgvBatteryChanged, AgvMoveStarted)
    detail = dict(failure.diagnosis.detail or {})
    assert (detail["cause"], detail["level"], detail["needed"], detail["arc"], detail["distance"]) == (
        "idle",
        5.0,
        10.0,
        None,
        0.0,
    )
    assert (detail["node"], detail["route"]) == ("N0", ("N0", "N1"))


def test_idle_power_that_overdraws_at_a_charge_keeps_the_slot() -> None:
    """A station's recharge accounts the idle power when it starts, on the vehicle's place: an overdraw there fails the
    run and the place stays taken, as it was at the failure."""
    stations: list[ChargingStation] = []

    def shape(env: Any) -> Any:
        declared = line(env, 2)
        stations.append(ChargingStation(env=env, name="C", node=declared.ref("N0"), n_slots=1))
        return declared

    w = world(shape, {"A": "N0"}, agv_type=cart(5.0, idle_power=1.0))
    (station,) = stations

    def charge() -> Any:
        yield w.env.timeout(10.0)
        station.reserve(w.agvs["A"])
        station.arrive(w.agvs["A"])
        yield from station.recharge(w.agvs["A"])

    w.env.process(charge())
    failure = fails(w)
    assert (failure.kind, failure.diagnosis.time) == ("battery_depleted", 10.0)
    assert station.snapshot()["slots_in_use"] == 1 and not w.of(ChargingEnded)


def test_a_run_plans_through_a_low_battery() -> None:
    """Three arcs with a battery of 30: the level at N2 is 10, critical at 0.18.0's threshold of 0.5, where the old
    energy horizon ended the plan at rest. The run now passes N2 at speed: the arrival times equal those with a full
    battery, and the vehicle arrives with a level of 0."""
    found = []
    for battery in (1000.0, 30.0):
        kind = vehicle(battery=battery, profile=steady())
        w = world(lambda env: line(env, 4), {"A": "N0"}, agv_type=kind)
        w.go("A", "N3")
        w.env.run()
        assert w.outcomes == {"A": TravelOutcome.ARRIVED}
        found.append((arrivals(w), w.agvs["A"].battery.level))
    (full, _), (low, level) = found
    assert low == full and [node for node, _ in low] == ["N1", "N2", "N3"] and level == 0.0


# --- a vehicle at rest that cannot move for want of energy (review B1) ------------------------------------------


@pytest.mark.parametrize("reserve", [False, True])
def test_the_builders_vehicle_at_rest_with_an_empty_battery_fails_the_run(reserve: bool) -> None:
    """``build_simple_system`` with one vehicle and a battery of 25, two transfers: the first delivery leaves the level
    at exactly 0 on ``WH_B_IN``, where the default profile's speed, proportional to the level, is 0. The builder's
    charging slot, asking the route cost of the vehicle to the station, finds it at 0 off a station's node, and the run
    fails at that instant (cause ``empty``, Task 13 part 4, fix round 2), before any segment starts, instead of
    stalling for ever and returning as completed. Before the rule, the charge was decided and its travel failed at its
    start, naming the arc ``WH_B_IN->N3`` and the 5 it needs."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    controller = ReservationController(env=env, graph=env.layout.graph()) if reserve else FreeFlowController()
    system = build_simple_system(
        env, n_agvs=1, agv_battery_capacity=25.0, traffic_controller=controller, agv_length=1.0
    )
    (agv,) = system.agvs
    requests = [system.transfer() for _ in range(2)]
    with pytest.raises(RunFailure) as caught:
        env.run()
    failure = caught.value
    assert env.failure is failure and failure.kind == "battery_depleted"
    assert failure.diagnosis.time == env.now == pytest.approx(22.8)
    first, second = requests
    assert first.mission is not None and first.mission.state is MissionState.CONCLUDED and second.open
    assert agv.battery.level == 0.0 and agv.current_node.id == "WH_B_IN" and agv.motion is None
    diagnosis = failure.diagnosis
    assert diagnosis.vehicles == (agv.id,)
    assert diagnosis.held == (((agv.id, tuple(r.id for r in controller.ledger.held(agv))),) if reserve else ())
    detail = dict(diagnosis.detail or {})
    assert (detail["level"], detail["needed"], detail["cause"], detail["arc"], detail["distance"]) == (
        0.0,
        0.0,
        "empty",
        None,
        0.0,
    )
    assert detail["node"] == "WH_B_IN" and detail["route"] == ()
    assert bool(diagnosis.held and diagnosis.held[0][1]) is reserve  # under reservation it holds at least its node
    assert isinstance(replay.events[-1], RunFailed) and len(replay.of(RunFailed)) == 1
    assert not [e for e in replay.of(AgvMoveStarted) if e.t_end == math.inf]


def test_a_level_set_to_zero_by_the_tolerance_fails_the_next_run() -> None:
    """A depletion of the level plus 1e-13 leaves the battery at 0 by the tolerance on N1. The next travel, at 5, cannot
    move the vehicle (the profile's speed is proportional to the level): it fails at its start, naming the arc."""
    w = world(lambda env: line(env, 3), {"A": "N0"}, agv_type=cart(10.0, depletion_fn=lambda d, w, s: 10.0 + 1e-13))
    w.go("A", "N1")
    w.go("A", "N2", at=5.0 + ARRIVAL)
    failure = fails(w)
    agv = w.agvs["A"]
    assert w.outcomes == {"A": TravelOutcome.ARRIVED}
    assert (failure.kind, failure.diagnosis.time) == ("battery_depleted", 5.0 + ARRIVAL)
    assert agv.battery.level == 0.0 and agv.current_node == w.nodes["N1"] and agv.motion is None
    detail = dict(failure.diagnosis.detail or {})
    assert (detail["level"], detail["cause"], detail["arc"], detail["node"]) == (0.0, "arc", "N1->N2", "N1")
    assert detail["needed"] == 10.0 + 1e-13
    assert len(w.of(AgvMoveStarted)) == 1


@pytest.mark.parametrize("reserve", [False, True])
def test_a_vehicle_that_comes_to_rest_empty_before_a_turn_fails_as_it_comes_to_rest(reserve: bool) -> None:
    """A battery of 10 empties on N0 to N1, where a turn of 3 s stops the vehicle: the run fails as it comes to rest
    on N1, before the turn and before any claim asked at rest, not 3 s later. Under reservation the diagnosis holds
    what the ledger holds, ``N1~N2`` and ``N2`` included: the run's look-ahead claimed them at its start, at 0."""
    w = world(lambda env: line(env, 3), {"A": "N0"}, reserve=reserve, agv_type=cart(10.0, turn_time=lambda angle: 3.0))
    w.go("A", "N2")
    failure = fails(w)
    assert (failure.kind, failure.diagnosis.time, w.env.now) == ("battery_depleted", ARRIVAL, ARRIVAL)
    detail = dict(failure.diagnosis.detail or {})
    assert (detail["level"], detail["needed"], detail["arc"], detail["node"]) == (0.0, 10.0, "N1->N2", "N1")
    held = failure.diagnosis.held
    if reserve:
        assert held == (("A", ("N1", "N1~N2", "N2")),) and held[0][1] == tuple(w.held("A"))
        assert [(e.t, e.resources) for e in w.of(TrafficReserved)] == [(0.0, ("N0~N1", "N1")), (0.0, ("N1~N2", "N2"))]
    else:
        assert held == ()


def test_a_turn_whose_idle_power_empties_the_battery_fails_after_the_turn() -> None:
    """With idle power, the turn is the one thing that changes the level at rest: a vehicle that arrives on N1 with
    the 3 units its turn of 3 s drains comes out of the turn at 0, cannot move, and fails at the end of the turn."""
    battery = 10.0 + ARRIVAL + 3.0
    w = world(
        lambda env: line(env, 3),
        {"A": "N0"},
        agv_type=cart(battery, turn_time=lambda angle: 3.0, idle_power=1.0),
    )
    w.go("A", "N2")
    failure = fails(w)
    assert (failure.kind, failure.diagnosis.time) == ("battery_depleted", ARRIVAL + 3.0)
    detail = dict(failure.diagnosis.detail or {})
    assert (detail["level"], detail["needed"], detail["arc"]) == (0.0, 10.0, "N1->N2")


def test_an_empty_battery_fails_even_for_an_arc_that_costs_nothing_at_rest() -> None:
    """A level of exactly 0 fails a run that cannot move whatever the next arc costs: here the depletion is 0 at speed
    0 (10 on the move), so the level covers it, and only the empty battery makes it a failure (otherwise it stalls)."""
    w = world(
        lambda env: line(env, 3),
        {"A": "N0"},
        agv_type=cart(10.0, depletion_fn=lambda distance, weight, speed: 10.0 if speed > 0 else 0.0),
    )
    w.go("A", "N1")
    w.go("A", "N2", at=100.0)
    failure = fails(w)
    assert (failure.kind, failure.diagnosis.time) == ("battery_depleted", 100.0)
    detail = dict(failure.diagnosis.detail or {})
    assert (detail["level"], detail["needed"], detail["arc"]) == (0.0, 0.0, "N1->N2")


class RestToRest:
    """A profile without limits (the executor moves it rest to rest, arc by arc): ``1.5 * factor(level)`` m/s, and an
    infinite travel time where that speed is not positive. The default factor is the battery level."""

    def __init__(self, factor: Any = None) -> None:
        self.factor = factor or (lambda level: level)

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        speed = 1.5 * self.factor(battery_level)
        return distance / speed if speed > 0.0 else math.inf


@pytest.mark.parametrize("reserve", [False, True])
@pytest.mark.parametrize("profile", ["kinematic", "rest_to_rest"])
def test_a_vehicle_at_rest_with_a_level_of_zero_fails_at_the_start_of_its_run(profile: str, reserve: bool) -> None:
    """A battery of 10 empties to exactly 0 on the first arc; the travel onwards from N1 cannot move the vehicle, with
    a profile that has limits and with one that moves rest to rest, under free flow and under reservation: the run
    fails at its start."""
    speed = TrapezoidalProfile(1.5, 0.8, 0.8) if profile == "kinematic" else RestToRest()
    w = world(lambda env: line(env, 3), {"A": "N0"}, reserve=reserve, agv_type=cart(10.0, speed_profile=speed))
    w.go("A", "N1")
    w.go("A", "N2", at=100.0)
    failure = fails(w)
    assert (failure.kind, failure.diagnosis.time, w.env.now) == ("battery_depleted", 100.0, 100.0)
    detail = dict(failure.diagnosis.detail or {})
    assert (detail["level"], detail["needed"], detail["arc"]) == (0.0, 10.0, "N1->N2")
    assert w.agvs["A"].current_node == w.nodes["N1"] and w.agvs["A"].motion is None
    assert len(w.of(AgvMoveStarted)) == 1
    assert failure.diagnosis.held == ((("A", tuple(w.held("A"))),) if reserve else ())


@pytest.mark.parametrize("profile", ["kinematic", "rest_to_rest"])
@pytest.mark.parametrize(("battery", "fails_run"), [(1000.0, False), (5.0, True)])
def test_a_vehicle_stalled_for_another_reason_stalls_unless_its_arc_needs_more_than_its_level(
    profile: str, battery: float, fails_run: bool
) -> None:
    """A profile that cannot move the vehicle at any battery level. With a level of 1000 the arc's energy at speed 0
    (10) is covered: the segment stalls as before (spec §8.3) and the run goes on. With a level of 5 it is not: the run
    fails at the start of the run, before any segment."""
    speed = (
        TrapezoidalProfile(1.5, 0.8, 0.8, load_speed_factor_fn=lambda weight: 0.0)
        if profile == "kinematic"
        else RestToRest(lambda level: 0.0)
    )
    w = world(lambda env: line(env, 2), {"A": "N0"}, agv_type=cart(battery, speed_profile=speed))
    w.go("A", "N1")
    if fails_run:
        failure = fails(w)
        assert (failure.kind, failure.diagnosis.time) == ("battery_depleted", 0.0)
        detail = dict(failure.diagnosis.detail or {})
        assert (detail["level"], detail["needed"], detail["arc"]) == (5.0, 10.0, "N0->N1")
        assert not w.of(AgvMoveStarted)
    else:
        w.env.run(until=50.0)
        (started,) = w.of(AgvMoveStarted)
        motion = w.agvs["A"].motion
        assert started.t_end == math.inf and motion is not None and motion["stalled"]
        assert w.env.failure is None and w.agvs["A"].battery.level == battery


# --- deadlocks --------------------------------------------------------------------------------------------------


class Refuses:
    """A policy whose every reaction fails: keep waiting when blocked; in a deadlock, a reroute of B, then of A, which
    the travels' hooks refuse (the line has no detour)."""

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> tuple[Reaction, ...]:
        return (KeepWaiting(),)

    def on_deadlock(self, waits: Any, view: TrafficView) -> list[tuple[AGV, Reaction]]:
        return [(wait.agv, Reroute()) for wait in sorted(waits, key=lambda wait: wait.agv.id, reverse=True)]

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> Node | None:
        return None


def swap_and_a_lane(env: Any) -> Any:
    """``N0``-``N1`` (the line of two nodes the deadlocked pair swaps on) and, apart, the lane ``M0`` to ``M3``."""
    return build(
        env,
        [("N0", 0, 0), ("N1", 10, 0), ("M0", 0, 50), ("M1", 10, 50), ("M2", 20, 50), ("M3", 30, 50)],
        [("N0", "N1"), ("M0", "M1"), ("M1", "M2"), ("M2", "M3")],
    )


def test_an_unresolved_deadlock_fails_the_run() -> None:
    """A and B swap ends at 1.0 while C travels on its own lane. B's stop completes the deadlock; no reroute succeeds:
    ``traffic.deadlock`` with the action ``unresolved``, then the run fails at that instant. The diagnosis names A and
    B with their holdings and what their claims still need, as the ledger has them, and the victims tried in order;
    C, moving elsewhere, keeps its holdings and its motion."""
    w = world(swap_and_a_lane, {"A": "N0", "B": "N1", "C": "M0"}, policy=Refuses())
    w.go("C", "M3")
    w.go("A", "N1", at=1.0)
    w.go("B", "N0", at=1.0)
    seen: dict[str, Any] = {}

    def at_report(event: TrafficDeadlock) -> None:
        seen["C"] = w.held("C")
        seen["motion"] = w.agvs["C"].motion

    w.env.bus.subscribe(at_report, (TrafficDeadlock,))
    failure = fails(w)
    assert (failure.kind, failure.diagnosis.time, w.env.now) == ("deadlock", 1.0, 1.0)
    (deadlock,) = w.of(TrafficDeadlock)
    assert (deadlock.agvs, deadlock.victim, deadlock.action) == (("A", "B"), None, "unresolved")
    diagnosis = failure.diagnosis
    assert diagnosis.vehicles == ("A", "B")
    ledger, pending = w.controller.ledger, w.controller._pending
    assert diagnosis.held == tuple((name, tuple(w.held(name))) for name in ("A", "B"))
    assert diagnosis.requested == tuple(
        (name, tuple(item.resource.id for item in ledger.needed(w.agvs[name], pending[w.agvs[name]].request.claim)))
        for name in ("A", "B")
    )
    assert diagnosis.held == (("A", ("N0",)), ("B", ("N1",))) and all(ids for _, ids in diagnosis.requested)
    assert dict(diagnosis.detail or {}) == {"victims_tried": ("B", "A")}
    assert w.held("C") == seen["C"] and w.agvs["C"].motion is seen["motion"] is not None
    assert w.agvs["C"].state is AGVState.UNLOADED_TRAVEL


# --- a failed run stops at the failure (design §5.7) -------------------------------------------------------------


def test_a_failed_mission_leaves_everything_as_it_was_and_run_failed_is_the_last_event() -> None:
    """A mission whose battery cannot cover the way back from its pickup: the run fails at that arrival. The mission's
    cleanup does not run (the mission stays in progress, the pallet on its vehicle), ``run.failed`` is the last event,
    and every later run raises the same failure without processing anything."""
    buffers: dict[str, Buffer] = {}

    def shape(env: Environment) -> Any:
        declared = lane(env)
        buffers["source"] = Buffer(
            env=env, name="WH-D", node=declared.ref("D"), capacity=4, source=[SKU_A], pick_time=1.0, put_time=1.0
        )
        buffers["sink"] = Buffer(
            env=env, name="WH-S", node=declared.ref("S"), capacity=4, sink=True, pick_time=1.0, put_time=1.0
        )
        return declared

    m = world(shape, {"A": "S"}, agv_type=cart(25.0))
    agv = m.agvs["A"]
    pallet = buffers["source"].available(SKU_A)
    assert pallet is not None
    mission = m.fleet.assign(pallet, buffers["sink"].positions[0], agv)
    failure = fails_mission(m)
    assert m.env.failure is failure and failure.kind == "battery_depleted"
    assert failure.diagnosis.time == 50.479166666666664 and dict(failure.diagnosis.detail or {})["arc"] == "D->M"
    assert isinstance(m.replay.events[-1], RunFailed) and len(m.replay.of(RunFailed)) == 1
    assert mission.state is MissionState.LOADED_TRAVEL and m.fleet.current(agv) is mission and agv.pallet is pallet
    assert agv.state is AGVState.LOADED_TRAVEL and agv.motion is not None
    now, events = m.env.now, len(m.replay.events)
    with pytest.raises(RunFailure) as again:
        m.env.run()
    assert again.value is failure and m.env.now == now and len(m.replay.events) == events


def fails_mission(m: Any) -> RunFailure:
    with pytest.raises(RunFailure) as caught:
        m.env.run()
    return caught.value


def test_an_unrelated_arrival_at_the_failure_instant_is_not_processed() -> None:
    """The world of the unresolved deadlock above, with A and B starting at 7.604166666666667, the instant C arrives at
    M1 (as a run without them shows), started first so that their starts are queued before C's arrival. The deadlock
    fails the run at that instant, before C's arrival is processed: C
    keeps the holdings it had at the report, its motion and its node M0, and ``run.failed`` is the last event."""
    at = 7.604166666666667
    alone = world(swap_and_a_lane, {"A": "N0", "B": "N1", "C": "M0"}, policy=Refuses())
    alone.go("C", "M3")
    alone.env.run()
    assert [(e.node, e.t) for e in alone.of(AgvMoveEnded)][0] == ("M1", at)

    w = world(swap_and_a_lane, {"A": "N0", "B": "N1", "C": "M0"}, policy=Refuses())
    w.go("A", "N1", at=at)  # A's and B's starts are queued before C's arrival, at the same instant
    w.go("B", "N0", at=at)
    w.go("C", "M3")
    seen: dict[str, Any] = {}
    w.env.bus.subscribe(lambda event: seen.setdefault("C", w.held("C")), (TrafficDeadlock,))
    failure = fails(w)
    assert (failure.kind, failure.diagnosis.time) == ("deadlock", at)
    assert w.held("C") == seen["C"] and not w.of(AgvMoveEnded, agv="C")
    assert w.agvs["C"].current_node == w.nodes["M0"] and w.agvs["C"].motion is not None
    assert isinstance(w.replay.events[-1], RunFailed)


def two_lanes(env: Any) -> Any:
    """``N0 - N1`` and, apart, ``M0 - M1``, both 10 m."""
    return build(env, [("N0", 0, 0), ("N1", 10, 0), ("M0", 0, 50), ("M1", 10, 50)], [("N0", "N1"), ("M0", "M1")])


def test_two_batteries_emptied_at_one_instant_give_one_failure() -> None:
    """A and B, each with 9 for an arc of 10, arrive at the same instant: the first arrival processed fails the run
    and the second is not processed; one ``run.failed``."""
    w = world(two_lanes, {"A": "N0", "B": "M0"}, agv_type=cart(9.0))
    w.go("A", "N1")
    w.go("B", "M1")
    failure = fails(w)
    assert failure.diagnosis.vehicles == ("A",) and failure.diagnosis.time == ARRIVAL
    assert len([e for e in w.replay.events if isinstance(e, RunFailed)]) == 1
    assert isinstance(w.replay.events[-1], RunFailed)
    assert w.agvs["B"].battery.level == 9.0 and w.agvs["B"].motion is not None
