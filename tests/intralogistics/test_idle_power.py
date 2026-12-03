"""Idle power in travels, missions and charging (spec §9.5).

``AGVType.idle_power`` is energy per unit time in every state except ``CHARGING_WAIT`` and ``CHARGING``. It accrues
lazily: the level is brought up to date at each event of the AGV that reads or changes the battery, with
``agv.battery_changed`` when an accrual outside a move changes it; the drain of a move is folded into
``agv.move_ended``. A drain that would take the level below zero fails the run (design §5.7).

Every world runs :class:`FullReplay`, which compares the replayed battery of every AGV with the live one after each
event; worlds with a ``ReservationController`` also run :class:`TrafficInvariants`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from simpy.events import ProcessGenerator

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    AgvMoveEnded,
    AgvMoveStarted,
    ChargingStarted,
    TrafficWaitEnded,
    TrafficWaitStarted,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.policies import NearestIdle, StayInPlace, ThresholdThenFull
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.travel import TravelOutcome
from tests.intralogistics.test_stop_requests import weak
from tests.intralogistics.test_travel import Plain, World, vehicle, world
from tests.intralogistics.test_turning import run_l, turning
from tests.intralogistics.traffic_support import FullReplay, build, declare, line
from tests.intralogistics.traffic_support import World as Declared


def powered(power: float, **options: Any) -> AGVType:
    """The standard test vehicle (battery 1000, depletion 1 per metre) with `power` of idle power."""
    return replace(vehicle(), idle_power=power, **options)


def side_branch(env: Environment) -> Declared:
    """``N0 - N1 - N2`` with ``S`` hanging off ``N1``: a vehicle on ``N1`` blocks the line until it moves to ``S``."""
    return build(
        env, [("N0", 0, 0), ("N1", 10, 0), ("N2", 20, 0), ("S", 10, 10)], [("N0", "N1"), ("N1", "N2"), ("N1", "S")]
    )


def changes(w: World, agv: str) -> list[tuple[float, float]]:
    return [(e.t, e.battery) for e in w.of(AgvBatteryChanged, agv=agv)]


# --- waits, moves ------------------------------------------------------------------------------------------------


def test_a_traffic_wait_of_20_costs_10_and_is_accounted_at_the_next_energy_check() -> None:
    w = world(side_branch, {"F": "N0", "L": "N1"}, reserve=True, agv_type=powered(0.5))
    w.go("F", "N2")
    w.go("L", "S", at=20.0)
    w.env.run()
    assert w.outcomes == {"F": TravelOutcome.ARRIVED, "L": TravelOutcome.ARRIVED}
    (started,) = w.of(TrafficWaitStarted, agv="F")
    (ended,) = w.of(TrafficWaitEnded, agv="F")
    assert (started.t, ended.t) == (0.0, 20.0)
    assert changes(w, "F") == [(20.0, 990.0)]  # nothing is emitted while it waits: the check at 20 finds the level
    assert changes(w, "L") == [(20.0, 990.0)]  # the blocker idled for 20 before its own travel
    assert w.events.index(w.of(AgvBatteryChanged, agv="F")[0]) < w.events.index(w.of(AgvMoveStarted, agv="F")[0])


def test_the_drain_of_a_move_is_folded_into_move_ended_and_nothing_is_emitted_inside_it() -> None:
    w = world(side_branch, {"F": "N0", "L": "N1"}, reserve=True, agv_type=powered(0.5))
    w.go("F", "N2")
    w.go("L", "S", at=20.0)
    w.env.run()
    started, ended = w.of(AgvMoveStarted, agv="F"), w.of(AgvMoveEnded, agv="F")
    # Each arc: its depletion of 10, then 0.5 per second of its duration (FullReplay replays the level at every event).
    level = 990.0
    for begin, event in zip(started, ended):
        level -= 10.0
        level -= 0.5 * (event.t - begin.t)
        assert event.battery == pytest.approx(level, rel=1e-12)
    assert ended[-1].battery == pytest.approx(990.0 - 20.0 - 0.5 * (ended[-1].t - 20.0), rel=1e-12)
    first_start = w.events.index(started[0])
    last_end = w.events.index(ended[-1])
    assert not [e for e in w.events[first_start:last_end] if isinstance(e, AgvBatteryChanged) and e.agv == "F"]


@pytest.mark.parametrize("reserve", [False, True])
def test_a_turn_wait_is_accounted_when_it_ends(reserve: bool) -> None:
    w = run_l(turning(turn_time=lambda angle: 4.0, idle_power=0.5), reserve=reserve)
    first, second = w.of(AgvMoveStarted)
    ended = w.of(AgvMoveEnded)
    ((t, battery),) = changes(w, "A")
    assert t == second.t == ended[0].t + 4.0
    assert battery == ended[0].battery - 2.0
    assert ended[1].battery < battery - 10.0  # the second arc drains again
    assert first.t == 0.0


def test_a_profile_without_limits_accrues_over_a_wait_and_in_a_move() -> None:
    w = world(side_branch, {"F": "N0", "L": "N1"}, reserve=True, agv_type=powered(0.5, speed_profile=Plain()))
    w.go("F", "N2")
    w.go("L", "S", at=20.0)
    w.env.run()
    assert changes(w, "F") == [(20.0, 990.0)]
    assert [e.battery for e in w.of(AgvMoveEnded, agv="F")] == [990.0 - 10.0 - 2.5, 990.0 - 20.0 - 5.0]


# --- the default changes nothing ---------------------------------------------------------------------------------


def test_without_idle_power_nothing_is_emitted_and_no_level_is_computed(monkeypatch: pytest.MonkeyPatch) -> None:
    causes: list[str] = []
    original = AGV._consume

    def recorded(self: AGV, amount: float, cause: str, **context: Any) -> None:
        causes.append(cause)
        original(self, amount, cause, **context)

    monkeypatch.setattr(AGV, "_consume", recorded)
    w = world(side_branch, {"F": "N0", "L": "N1"}, reserve=True, agv_type=vehicle())
    w.go("F", "N2")
    w.go("L", "S", at=20.0)
    w.env.run()
    assert w.outcomes == {"F": TravelOutcome.ARRIVED, "L": TravelOutcome.ARRIVED}
    assert causes == ["arc"] * 3  # the arcs only: no idle power is drained
    assert not w.of(AgvBatteryChanged)
    assert [e.battery for e in w.of(AgvMoveEnded, agv="F")] == [990.0, 980.0]
    assert w.agvs["L"].battery.level == 990.0


# --- the plan expects the idle drain -----------------------------------------------------------------------------


@pytest.mark.parametrize("reserve", [False, True])
def test_no_energy_stop_is_raised_while_the_battery_is_ample(reserve: bool) -> None:
    w = world(
        lambda env: line(env, 8),
        {"A": "N0"},
        reserve=reserve,
        agv_type=powered(2.0),
        lookahead_margin=25.0 if reserve else 0.0,
    )
    w.go("A", "N7")
    w.env.run()
    assert w.outcomes == {"A": TravelOutcome.ARRIVED}
    assert len(w.of(AgvMoveEnded)) == 7
    assert w.agvs["A"].battery.level == pytest.approx(1000.0 - 70.0 - 2.0 * w.env.now, rel=1e-12)


@pytest.mark.parametrize("reserve", [False, True])
def test_a_battery_that_idle_power_empties_during_a_run_fails_it_at_that_arrival(reserve: bool) -> None:
    """Idle power of 20 per second empties the 1000 within the run. The arc from N6 drains its 10, then the idle power
    of its move would take the level below zero: the run fails at that arrival, before ``agv.move_ended``, with the
    AGV on N6 and the level it had there (design §5.7). No level ever went below zero."""
    kind = replace(weak(capacity=1000.0), idle_power=20.0)
    w = world(lambda env: line(env, 11), {"A": "N0"}, reserve=reserve, agv_type=kind)
    w.go("A", "N10")
    with pytest.raises(RunFailure) as caught:
        w.env.run()
    levels = [e.battery for e in w.of(AgvMoveEnded)]
    assert levels == sorted(levels, reverse=True) and min(levels) > 0.0
    assert [e.node for e in w.of(AgvMoveEnded)][-1] == "N6" and w.agvs["A"].current_node == w.nodes["N6"]
    detail = dict(caught.value.diagnosis.detail or {})
    assert (caught.value.kind, detail["cause"], detail["arc"], detail["distance"]) == (
        "battery_depleted",
        "idle",
        "N6->N7",
        10.0,
    )
    assert (detail["node"], detail["route"]) == ("N6", ("N6", "N7", "N8", "N9", "N10"))
    # neither drain of the move is kept, as no event reports them: the detail gives the recorded level and the move's
    # whole need, the arc's 10 and its idle power
    assert detail["level"] == w.agvs["A"].battery.level == levels[-1] < detail["needed"]


def critical_run(reserve: bool, capacity: float, power: float) -> tuple[World, RunFailure | None]:
    """``N0 ... N40`` of 10 m arcs, depletion 1 per metre, critical at 5 %, `power` of idle power: a travel to N40,
    with the ``RunFailure`` that ended it, if any."""
    w = world(
        lambda env: line(env, 41), {"A": "N0"}, reserve=reserve, agv_type=powered(power, battery_capacity=capacity)
    )
    w.go("A", "N40")
    try:
        w.env.run()
    except RunFailure as failure:
        return w, failure
    return w, None


def arrivals(w: World) -> list[tuple[float, str, float]]:
    return [(e.t, e.node, e.battery) for e in w.of(AgvMoveEnded)]


def test_with_idle_power_the_two_controllers_fail_at_the_same_arrival() -> None:
    """Battery 250 with idle power 0.5: both controllers pass the same nodes at the same times with the same levels,
    and the run fails at the same arrival with the same diagnosis apart from the holdings."""
    (free, free_failure), (reserved, reserved_failure) = critical_run(False, 250.0, 0.5), critical_run(True, 250.0, 0.5)
    assert free_failure is not None and reserved_failure is not None
    assert arrivals(free) == arrivals(reserved)
    assert free_failure.diagnosis.time == reserved_failure.diagnosis.time
    assert free_failure.diagnosis.detail == reserved_failure.diagnosis.detail
    assert free.agvs["A"].current_node == reserved.agvs["A"].current_node == free.nodes["N18"]


@pytest.mark.parametrize("reserve", [False, True])
def test_without_idle_power_a_critical_level_does_not_stop_the_vehicle(reserve: bool) -> None:
    """With the default idle power of 0: battery 420 arrives at N40 with 20 left; battery 250 passes the nodes where
    its level is critical at speed, reaches N25 with 0 and fails the run on the next arc (design §5.7)."""
    w, failure = critical_run(reserve, 420.0, 0.0)
    assert w.outcomes == {"A": TravelOutcome.ARRIVED} and failure is None
    assert w.agvs["A"].battery.level == 20.0
    w, failure = critical_run(reserve, 250.0, 0.0)
    assert failure is not None and dict(failure.diagnosis.detail or {})["arc"] == "N25->N26"
    assert w.agvs["A"].current_node == w.nodes["N25"] and w.agvs["A"].battery.level == 0.0


# --- charging ----------------------------------------------------------------------------------------------------


def station_world(power: float, *, swap: bool = False, fleet: bool = False) -> tuple[Environment, FullReplay, Any, Any]:
    """Two vehicles ``A`` and ``B`` on ``N0`` of a two-node line, at the level 50 of a battery of 100, and a station of
    one place on ``N0`` (with a swap pool of one when `swap`). With `fleet` they are the vehicles of a fleet whose
    coordinator moves a vehicle off the station once it has charged (``StayInPlace``), and the run is activated; without
    it they and the station stand alone, for the station's own swap."""
    env = Environment(debug=True)
    declared = line(env, 2)
    kind = replace(vehicle(), idle_power=power, battery_capacity=100.0)
    agvs = [AGV(env=env, agv_type=kind, agv_id=name, initial_node=declared.ref("N0")) for name in ("A", "B")]
    for agv in agvs:
        agv.battery.level = 50.0
    replay = FullReplay(env, from_snapshot=True)  # after the levels were set: they were not events
    station = ChargingStation(
        env=env,
        name="CS",
        node=declared.ref("N0"),
        n_slots=1,
        supports_swap=swap,
        swap_pool_size=1 if swap else 0,
        swap_time=5.0,
    )
    if fleet:
        fleet_ = Fleet(env=env, graph=declared.graph, vehicles=agvs, charging_stations=[station])
        Coordinator(env=env, fleets=[fleet_], controller=Controller(rest=StayInPlace()))
        env.activate()
        return env, replay, fleet_, station
    env.activate()
    return env, replay, agvs, station


def battery_changes(replay: FullReplay, agv: str) -> list[tuple[float, float]]:
    return [(e.t, e.battery) for e in replay.of(AgvBatteryChanged) if e.agv == agv]


def test_time_spent_charging_does_not_drain_but_time_queued_for_a_slot_does() -> None:
    env, replay, fleet, station = station_world(0.5, fleet=True)
    a, b = fleet.vehicles

    def charge(agv: AGV) -> ProcessGenerator:
        yield env.timeout(10.0)
        fleet.charge(agv, station)

    env.process(charge(a))
    env.process(charge(b))
    env.run(until=65.0)
    assert (b.state, [v.id for v in station.queue]) == (AGVState.CHARGING_WAIT, ["B"])
    env.run()
    # A brings its level up to date at the start of its charge, 50 - 0.5 * 10, and charges for 55; it holds the place
    # until the rest slot has moved it off the node, at once. B, queued in CHARGING_WAIT for those 55, drains meanwhile:
    # its level at the start of its charge is 50 - 0.5 * 65, and it charges for 82.5 (only CHARGING stops idle power,
    # design W48).
    assert battery_changes(replay, "A") == [(10.0, 45.0), (65.0, 100.0)]
    assert battery_changes(replay, "B") == [(65.0, 50.0 - 0.5 * 65.0), (65.0 + (100.0 - (50.0 - 0.5 * 65.0)), 100.0)]
    assert [(e.agv, float(e.t)) for e in replay.of(ChargingStarted)] == [("A", 10.0), ("B", 65.0)]


def test_a_recharge_outside_the_charging_state_does_not_drain_while_it_charges_but_does_while_it_waits() -> None:
    """Restated on the station's places (plan 1c, Task 18): A, ``IDLE`` and not ``CHARGING``, recharges on its place
    from 50 at 0 to 50; B's request is queued, and B, ``IDLE``, waits for the place until A leaves at 50 (the queue of
    W48, where 0.18.0 waited for a slot), then charges from 25 for 75 without draining. 10 after B's end each drains
    again from where its charge, or A's departure, left it."""
    env, replay, (a, b), station = station_world(0.5)

    def charge(agv: AGV) -> ProcessGenerator:
        station.arrive(agv)
        yield from station.recharge(agv)
        granted = station.leave(agv)
        if granted is not None:
            env.process(charge(granted))

    station.reserve(a)
    station.request(b)
    env.process(charge(a))
    env.run()
    assert battery_changes(replay, "A") == [(50.0, 100.0)]
    # B waited 50 in IDLE: 50 - 25; then charges 75 without draining.
    assert battery_changes(replay, "B") == [(50.0, 25.0), (125.0, 100.0)]
    env.run(until=env.now + 10.0)
    a.accrue_idle_power()
    b.accrue_idle_power()
    assert (a.battery.level, b.battery.level) == (57.5, 95.0)  # A went idle at 50, B at 125


def test_a_swap_restores_the_level_and_time_counts_again_from_its_end() -> None:
    env, replay, (a, _), station = station_world(0.5, swap=True)
    env.process(station.swap(a))
    env.run(until=6.0)
    assert battery_changes(replay, "A") == [(5.0, 100.0)]
    env.run(until=15.0)
    a.accrue_idle_power()
    assert a.battery.level == 95.0


# --- missions and replay -----------------------------------------------------------------------------------------


def mission_world(
    power: float,
) -> tuple[Environment, FullReplay, Coordinator, AGV, Callable[[], TransportRequest], ChargingStation]:
    """``WH_A_OUT - CORRIDOR - WH_B_IN`` with a charging station on ``WH_B_IN``; the vehicle unloads for 20. The pallet
    of the source is for the sink, asked for by calling the function returned; the coordinator charges at 0.2 (the
    type's low threshold of 0.18.0)."""
    env = Environment(debug=True)
    a_out, corridor, b_in = Node("WH_A_OUT", 0.0, 0.0), Node("CORRIDOR", 5.0, 0.0), Node("WH_B_IN", 10.0, 0.0)
    declared = declare(env, LayoutGraph([a_out, corridor, b_in], [Arc(a_out, corridor), Arc(corridor, b_in)]))
    sku = SKU(id="SKU-A", weight=5.0, volume=0.1)
    source = Buffer(env=env, name="WH-A", node=declared.ref("WH_A_OUT"), capacity=1, initial={sku: 1}, pick_time=1.0)
    sink = Buffer(env=env, name="WH-B", node=declared.ref("WH_B_IN"), capacity=1, put_time=1.0)
    kind = AGVType(
        name="test-type",
        speed_profile=TrapezoidalProfile(max_speed=10.0, acceleration=1000.0, deceleration=1000.0),
        battery_capacity=100.0,
        load_time=3.0,
        unload_time=20.0,
        idle_power=power,
    )
    agv = AGV(env=env, agv_type=kind, agv_id="AGV-1", initial_node=declared.ref("WH_A_OUT"))
    agv.battery.level = 50.0
    replay = FullReplay(env, from_snapshot=True)  # after the level was set: it was not an event
    charger = ChargingStation(env=env, name="CS-1", node=declared.ref("WH_B_IN"), n_slots=1)
    fleet = Fleet(env=env, graph=declared.graph, vehicles=[agv], charging_stations=[charger])
    coordinator = Coordinator(
        env=env,
        fleets=[fleet],
        controller=Controller(charging=ThresholdThenFull(threshold=0.2), dispatch=NearestIdle()),
    )
    env.activate()

    def ask() -> TransportRequest:
        pallet = source.positions[0].pallet
        assert pallet is not None
        return coordinator.request(pallet, sink)

    return env, replay, coordinator, agv, ask, charger


def test_a_mission_with_idle_waits_and_a_charge_replays_the_battery_at_every_event() -> None:
    env, replay, coordinator, agv, ask, charger = mission_world(1.0)
    opened: list[TransportRequest] = []

    def later() -> ProcessGenerator:
        yield env.timeout(10.0)
        opened.append(ask())

    env.process(later())
    env.run()
    (request,) = opened
    assert request.mission is not None and request.mission.state is MissionState.CONCLUDED
    # The idle time before the mission, the pick and the load wait, the unload wait: all accounted as they are read.
    changed = battery_changes(replay, "AGV-1")
    assert changed[0] == (14.0, 36.0)  # 10 idle, the pick (1) and the load (3), found at the energy check
    assert len(replay.of(ChargingStarted)) == 1
    assert charger.total_recharges == 1 and agv.battery.level == 100.0
    assert agv.state is AGVState.IDLE


def test_the_low_battery_check_after_a_mission_finds_the_level_the_unload_wait_drained() -> None:
    """After delivery the level, as last accounted, is above the threshold; the 21 spent putting and unloading took it
    below. The charging slot reads the level now, so the vehicle charges."""
    env, replay, coordinator, agv, ask, charger = mission_world(1.0)
    request = ask()
    env.run()
    started = replay.of(ChargingStarted)
    assert len(started) == 1 and charger.total_recharges == 1
    assert request.mission is not None
    delivered = request.mission.concluded_at
    assert delivered is not None
    assert started[0].t == delivered  # charging begins when the unload is done
    before = [e for e in replay.of(AgvBatteryChanged) if e.agv == "AGV-1" and e.t == delivered]
    assert before and before[0].battery <= 0.2 * 100.0


def test_the_vehicle_shows_the_level_now_without_accounting_it() -> None:
    """Idle at 1 per second for 12: the level now is 38 of 100 while the level as last accounted stays 50, and nothing
    is emitted (a read is an observer). 0.18.0's ``agv_report`` row is the vehicle's own read now."""
    env, replay, coordinator, agv, ask, charger = mission_world(1.0)
    env.run(until=12.0)
    assert agv.battery_level_now() == 38.0 and coordinator.view.level(agv) == 38.0
    assert agv.battery.level == 50.0 and not replay.of(AgvBatteryChanged)


def test_the_same_mission_without_idle_power_does_not_charge() -> None:
    env, replay, coordinator, agv, ask, charger = mission_world(0.0)
    request = ask()
    env.run()
    assert request.mission is not None and request.mission.state is MissionState.CONCLUDED
    assert not replay.of(ChargingStarted) and not replay.of(AgvBatteryChanged)
    assert agv.battery.level == pytest.approx(40.0, abs=1e-9)
