"""Missions carried out by a fleet's executor (design §5.3, W25, W28, W41, W42): the mission process and its times, the
give-up of an unloaded travel and its retry delay, the bound on give-ups, queues, vehicles without a battery, the
reasons of ``agv.routed``, and the kind ``fleet`` shared with the old coordinator."""

from __future__ import annotations

import math
from typing import Any

import pytest
import simpy

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import InvalidDecision, Trigger
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    AgvMoveEnded,
    AgvMoveInterrupted,
    AgvRouted,
    ChargingEnded,
    MissionConcluded,
    MissionStarted,
    MissionStateChanged,
    PalletCreated,
    PalletMoved,
    PalletRemoved,
    TrafficWaitEnded,
    TrafficWaitStarted,
)
from simulatte.intralogistics.fleet import Fleet, MissionRules
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.kinematics import Kinematics
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import FastestRouter, Route, RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import (
    ClaimRequest,
    FreeFlowController,
    GaveUp,
    GiveUp,
    KeepWaiting,
    StayIdle,
    TrafficView,
    TrafficWait,
    WaitHooks,
)
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy
from simulatte.layout import Explicit

from tests.intralogistics.pallet_support import SKU_A, PalletInvariants, builder_type, line_world
from tests.intralogistics.traffic_support import FullReplay

DELIVERY = 20.976315789473684
"""The 0.18.0 delivery time of the builder's first order: 4.5 of travel to ``WH_A_OUT``, 1.0 pick and 1.0 load, the
loaded run of 20 m at the level 95 the first leg left, 1.0 put and 1.0 unload."""


def reserving(policy: Any) -> Any:
    """A ``ReservationController`` factory with `policy`, for :func:`line_world`."""
    return lambda env, graph: ReservationController(env=env, graph=graph, policy=policy)


def test_one_mission_runs_in_the_time_of_the_builders_first_order() -> None:
    w = line_world()
    agv = w.agvs["vehicle-0"]
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    assert w.fleet.current(agv) is mission and mission.state is MissionState.UNLOADED_TRAVEL
    w.env.run()
    (started,) = w.of(MissionStarted)
    assert float(started.t) == 0.0
    onto = [e for e in w.of(PalletMoved, pallet=pallet.id) if e.target == agv.id]
    assert [float(e.t) for e in onto] == [6.5]  # 4.5 of travel, 1.0 pick, 1.0 load
    (concluded,) = w.of(MissionConcluded)
    assert float(concluded.t) == DELIVERY == mission.concluded_at
    assert (mission.started_at, mission.picked_up_at, mission.dropped_off_at) == (0.0, 6.5, DELIVERY)
    assert mission.state is MissionState.CONCLUDED and agv.mission is None and agv.state is AGVState.IDLE
    assert math.fsum(agv.state_durations.values()) == DELIVERY
    assert agv.state_durations[AGVState.SERVICE] == 4.0
    # the source refills position 0 when the pallet leaves it; the sink removes the pallet at the conclusion
    initial, refill = w.of(PalletCreated, position="WH-A/0")  # the source's first pallet, then the refill
    assert (float(initial.t), float(refill.t), refill.sku) == (0.0, 6.5, SKU_A.id)
    (removed,) = w.of(PalletRemoved)
    assert (removed.pallet, float(removed.t)) == (pallet.id, DELIVERY)
    assert [(e.previous, e.state, e.reason) for e in w.of(MissionStateChanged)] == [
        ("confirmed", "unloaded_travel", "started"),
        ("unloaded_travel", "picking_up", "arrived"),
        ("picking_up", "loaded_travel", "picked_up"),
        ("loaded_travel", "dropping_off", "arrived"),
        ("dropping_off", "concluded", "dropped_off"),
    ]
    assert w.invariants.checked > 0


class GiveUpOnce:
    """Gives up the first unloaded wait with a retry delay of `retry_after` (2.5), then keeps every wait waiting; never
    moves an idle blocker."""

    def __init__(self, retry_after: float = 2.5) -> None:
        self.given = False
        self.retry_after = retry_after

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> tuple[Any, ...]:
        if not self.given and not wait.loaded:
            self.given = True
            return (GiveUp(self.retry_after),)
        return (KeepWaiting(None),)

    def on_deadlock(self, waits: Any, view: TrafficView) -> list[Any]:
        return []

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> StayIdle:
        return StayIdle()


def give_up_world(retry_after: float = 2.5) -> Any:
    """``vehicle-0`` at ``N2`` goes for the pallet at ``WH_A_OUT``; ``vehicle-1`` stands idle on ``N1`` in its way. The
    give-up's retry delay is `retry_after`."""
    w = line_world(
        vehicles={"vehicle-0": "N2", "vehicle-1": "N1"},
        agv_type=builder_type(length=0.0),
        sides=[("SIDE", 5.0, 5.0, "N1")],
        controller=reserving(GiveUpOnce(retry_after)),
    )
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], w.agvs["vehicle-0"])
    return w, mission


def test_a_given_up_travel_returns_its_mission_and_restarts_after_the_delay() -> None:
    w, mission = give_up_world()
    agv = w.agvs["vehicle-0"]
    seen: list[tuple[Any, ...]] = []

    def during() -> None:
        seen.append((agv.state, agv.wait, mission.state, mission.give_ups, w.fleet.queue(agv), agv.mission))
        w.fleet.send(w.agvs["vehicle-1"], w.nodes["SIDE"], "rest")  # out of the way during the delay

    w.at(1.0, during)
    w.env.run()
    assert seen == [(AGVState.TRAFFIC_WAIT, None, MissionState.CONFIRMED, 1, (mission,), None)]
    (returned,) = [e for e in w.of(MissionStateChanged) if e.reason == "gave_up"]
    assert (float(returned.t), returned.previous, returned.state) == (0.0, "unloaded_travel", "confirmed")
    # the wait ended with the give-up before the vehicle entered the delay: it waits with no open wait
    (ended,) = w.of(TrafficWaitEnded, agv="vehicle-0", reason="gave_up")
    events = w.replay.events
    entered = next(
        i
        for i, e in enumerate(events)
        if getattr(e, "state", None) == "TRAFFIC_WAIT" and getattr(e, "agv", "") == agv.id
    )
    assert events.index(ended) < entered
    assert [s for s in w.states("vehicle-0") if s[2] in ("TRAFFIC_WAIT", "IDLE")][:2] == [
        (0.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"),
        (2.5, "TRAFFIC_WAIT", "IDLE"),
    ]
    assert [float(e.t) for e in w.of(MissionStarted)] == [0.0, 2.5]  # restarted after the delay of the give-up
    assert agv.state_durations[AGVState.TRAFFIC_WAIT] == 2.5
    assert mission.state is MissionState.CONCLUDED and mission.give_ups == 1


def test_a_revocation_during_the_delay_makes_the_vehicle_idle_at_once() -> None:
    w, mission = give_up_world()
    agv = w.agvs["vehicle-0"]
    seen: list[Any] = []

    def revoke() -> None:
        assert agv.state is AGVState.TRAFFIC_WAIT
        w.fleet.revoke(mission)
        seen.append((agv.state, mission.state, w.fleet.queue(agv), w.fleet.busy(agv)))

    w.at(1.0, revoke)
    w.env.run()
    assert seen == [(AGVState.IDLE, MissionState.REVOKED, (), False)]
    assert [float(e.t) for e in w.of(MissionStarted)] == [0.0]  # the delay's end starts nothing
    assert w.states("vehicle-0")[-1] == (1.0, "TRAFFIC_WAIT", "IDLE")
    assert w.source.positions[0].exit_reserved_by is None and w.sink.positions[0].reserved_by is None


@pytest.mark.parametrize(("retry_after", "ready"), [(2.5, 5.5), (10.0, 10.0)], ids=["move-outlasts", "delay-outlasts"])
def test_a_vehicle_in_its_delay_is_sent_out_of_the_way_not_to_rest(retry_after: float, ready: float) -> None:
    """W61: during the retry delay of its give-up (from 0.0), ``vehicle-0`` on ``N2`` may be sent out of the way, not to
    rest (``vehicle_busy``). The move to ``N3`` takes 4.5 (from 1.0 to 5.5) and the delay keeps running: a delay that
    ends during the move leaves the vehicle ready where the move ends, at 5.5, where its mission starts (no
    coordinator); a delay that outlasts the move puts it back in ``TRAFFIC_WAIT`` until 10.0."""
    w, mission = give_up_world(retry_after)
    agv = w.agvs["vehicle-0"]
    refused: list[str] = []

    def during() -> None:
        with pytest.raises(InvalidDecision) as caught:
            w.fleet.send(agv, w.nodes["N3"], "rest")
        refused.append(caught.value.rule)
        w.fleet.send(agv, w.nodes["N3"], "make_way")
        assert w.fleet.delayed(agv) and w.fleet.moving(agv)
        w.fleet.send(w.agvs["vehicle-1"], w.nodes["SIDE"], "rest")  # the blocker leaves too

    w.at(1.0, during)
    w.env.run()
    assert refused == ["vehicle_busy"]
    expected = [
        (0.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"),
        (1.0, "TRAFFIC_WAIT", "UNLOADED_TRAVEL"),
        *([(5.5, "UNLOADED_TRAVEL", "TRAFFIC_WAIT")] if ready > 5.5 else []),
        (ready, "TRAFFIC_WAIT" if ready > 5.5 else "UNLOADED_TRAVEL", "IDLE"),
        (ready, "IDLE", "UNLOADED_TRAVEL"),
    ]
    assert w.states("vehicle-0")[1 : 1 + len(expected)] == expected
    assert [float(e.t) for e in w.of(MissionStarted)] == [0.0, ready]
    assert [(e.reason, e.destination) for e in w.of(AgvRouted, agv="vehicle-0")][1] == ("make_way", "N3")
    assert mission.state is MissionState.CONCLUDED and mission.give_ups == 1


@pytest.mark.parametrize(("revoke_at", "idle_at"), [(3.0, 5.5), (7.0, 7.0)], ids=["during-move", "after-move"])
def test_a_revocation_during_a_make_way_move_in_the_delay(revoke_at: float, idle_at: float) -> None:
    """W61: the mission of a vehicle sent out of the way during its delay (10.0) is revoked on the move (the vehicle is
    ``IDLE`` where the move ends, at 5.5) or in the delay left after it (``IDLE`` at once); nothing starts."""
    w, mission = give_up_world(10.0)
    agv = w.agvs["vehicle-0"]
    w.at(1.0, lambda: w.fleet.send(agv, w.nodes["N3"], "make_way"))
    w.at(revoke_at, lambda: w.fleet.revoke(mission))
    w.env.run()
    assert w.states("vehicle-0")[-1][0::2] == (idle_at, "IDLE")
    assert [float(e.t) for e in w.of(MissionStarted)] == [0.0] and mission.state is MissionState.REVOKED
    assert not w.fleet.delayed(agv) and agv.current_node == w.nodes["N3"]
    assert w.source.positions[0].exit_reserved_by is None and w.sink.positions[0].reserved_by is None


def test_a_charge_decided_during_a_make_way_move_in_the_delay_ends_the_delay() -> None:
    """W61 and W48: ``vehicle-0`` (50 of 100), sent out of the way to ``N3`` during the delay of its give-up (until
    10.0), is told to charge at ``CS`` on the way (2.0). The delay ends at the decision, the move stops at ``N3`` (7.5)
    and the charge travel starts there, in the state the vehicle is in, with no wait again; the delay's own end, at
    10.0, changes nothing. The mission, still at the head of the queue, starts when the charge ends and is concluded."""
    w = line_world(
        vehicles={"vehicle-0": "N2", "vehicle-1": "N1"},
        agv_type=builder_type(length=0.0),
        sides=[("SIDE", 5.0, 5.0, "N1"), ("C", 15.0, 5.0, "N3")],
        stations={"CS": ("C", 1)},
        levels={"vehicle-0": 50.0},
        controller=reserving(GiveUpOnce(10.0)),
    )
    agv, station = w.agvs["vehicle-0"], w.stations["CS"]
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    seen: list[tuple[bool, bool, bool]] = []

    def make_way() -> None:
        w.fleet.send(agv, w.nodes["N3"], "make_way")
        w.fleet.send(w.agvs["vehicle-1"], w.nodes["SIDE"], "rest")  # the blocker leaves too

    def charge() -> None:
        seen.append((w.fleet.delayed(agv), w.fleet.moving(agv), w.fleet.charging(agv)))
        w.fleet.charge(agv, station)
        seen.append((w.fleet.delayed(agv), w.fleet.moving(agv), w.fleet.charging(agv)))

    w.at(1.0, make_way)
    w.at(2.0, charge)
    w.env.run()
    assert seen == [(True, True, False), (False, True, True)]
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert (float(interrupted.t), interrupted.node) == (7.5, "N3")
    (ended,) = w.of(ChargingEnded)
    states = w.states(agv.id)
    assert states[:5] == [
        (0.0, "IDLE", "UNLOADED_TRAVEL"),
        (0.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"),
        (1.0, "TRAFFIC_WAIT", "UNLOADED_TRAVEL"),
        (states[3][0], "UNLOADED_TRAVEL", "CHARGING"),
        (float(ended.t), "CHARGING", "IDLE"),
    ]
    assert 7.5 < states[3][0] and not any(change[0] == 10.0 for change in states)
    assert [float(e.t) for e in w.of(MissionStarted)] == [0.0, float(ended.t)]
    assert mission.state is MissionState.CONCLUDED and mission.give_ups == 1 and not w.fleet.delayed(agv)
    assert [e.reason for e in w.of(AgvRouted, agv=agv.id)][:3] == ["travel", "make_way", "charging"]


def test_the_give_up_bound_ends_in_a_deadlock_failure() -> None:
    """A head-on pair on a line of two nodes, where neither member has a node to be moved to: ``B`` picks up at ``N1``
    and carries its pallet to ``N0``; ``A`` goes from ``N0`` for the other pallet at ``N1``. Each meeting is a deadlock;
    the unloaded ``A`` gives up and restarts after the delay of 1.0, ``max_give_ups`` times, and the meeting after the
    bound is unresolved."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    PalletInvariants(env)
    n0, n1 = Node("N0", 0.0, 0.0), Node("N1", 5.0, 0.0)
    env.layout.set_network(Explicit(LayoutGraph([n0, n1], [Arc(n0, n1, bidirectional=True)])))
    ref = env.layout.node
    kind = builder_type(length=0.0)
    a = AGV(env=env, agv_type=kind, agv_id="A", initial_node=ref("N0"))
    b = AGV(env=env, agv_type=kind, agv_id="B", initial_node=ref("N1"))
    source = Buffer(env=env, name="SRC", node=ref("N1"), capacity=2, source=[SKU_A])
    sink = Buffer(env=env, name="DST", node=ref("N0"), capacity=2, sink=True)
    policy = StandardTrafficPolicy(max_resolutions=0, max_give_ups=2, retry_after=1.0)
    controller = ReservationController(env=env, graph=env.layout.graph(), policy=policy)
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[a, b], traffic_controller=controller)
    env.activate()
    first, second = (position.pallet for position in source.positions)
    assert first is not None and second is not None
    fleet.assign(first, sink.positions[0], b)
    mission = fleet.assign(second, sink.positions[1], a)
    with pytest.raises(RunFailure) as failed:
        env.run()
    assert failed.value.kind == "deadlock" and env.now == 3.0
    assert mission.give_ups == policy.max_give_ups == 2
    returned = [e for e in replay.events if isinstance(e, MissionStateChanged) and e.reason == "gave_up"]
    assert [float(e.t) for e in returned] == [1.0, 2.0]
    assert [float(e.t) for e in replay.events if isinstance(e, MissionStarted) and e.agv == "A"] == [0.0, 2.0, 3.0]


class GivesUpByScript(FreeFlowController):
    """Records the ``give_ups`` hook of every claim requested (one per travel under free flow), then ends the travel
    with ``GaveUp`` after its ``give_up`` hook accepted when the next entry of `script` is true, else grants it."""

    def __init__(self, script: list[bool]) -> None:
        super().__init__()
        self.script = script
        self.seen: list[int] = []

    def request(self, agv: AGV, claim: Any, hooks: WaitHooks) -> ClaimRequest:
        self.seen.append(hooks.give_ups())
        if self.script.pop(0):
            assert hooks.give_up(1.0)
            event = simpy.Event(agv.env)
            event.succeed(GaveUp())
            return ClaimRequest(agv, claim, hooks, event)
        return super().request(agv, claim, hooks)


def test_the_give_ups_of_moves_count_per_vehicle_until_a_move_or_a_mission_completes() -> None:
    """W63: a wait of a rest or make-way move sees the vehicle's give-ups of moves since its last move or mission that
    completed; a mission's travel sees the mission's own give-ups (W28), whatever the moves gave up.

    ``vehicle-0`` on ``N1``: two rest moves and a make-way move to ``X`` give up at their first claim (0, 1, 2 seen);
    the fourth move arrives at 7.5 (3 seen), which resets the count; a move back to ``N1`` gives up (0 seen); the
    mission's unloaded travel sees its mission's 0, gives up, and after the delay of 1.0 sees 1, as does the loaded
    travel; the mission's conclusion resets the count of moves, which the last move sees as 0."""
    script = [True, True, True, False, True, True, False, False, False]
    controller = GivesUpByScript(script)
    w = line_world(controller=lambda env, graph: controller, sides=[("X", 5.0, 5.0, "N1")])
    agv = w.agvs["vehicle-0"]
    x, n1 = w.nodes["X"], w.nodes["N1"]
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    w.at(0.0, lambda: w.fleet.send(agv, x, "rest"))
    w.at(1.0, lambda: w.fleet.send(agv, x, "rest"))
    w.at(2.0, lambda: w.fleet.send(agv, x, "make_way"))
    w.at(3.0, lambda: w.fleet.send(agv, x, "rest"))  # arrives at 7.5
    w.at(10.0, lambda: w.fleet.send(agv, n1, "rest"))  # gives up on X
    missions: list[Any] = []
    w.at(11.0, lambda: missions.append(w.fleet.assign(pallet, w.sink.positions[0], agv)))
    w.at(100.0, lambda: w.fleet.send(agv, n1, "rest"))
    w.env.run()
    (mission,) = missions
    assert controller.seen == [0, 1, 2, 3, 0, 0, 1, 1, 0]
    assert mission.state is MissionState.CONCLUDED and mission.give_ups == 1
    assert agv.current_node == n1 and not script


def test_a_queue_of_two_runs_back_to_back() -> None:
    w = line_world()
    agv = w.agvs["vehicle-0"]
    first_pallet, second_pallet = (position.pallet for position in w.source.positions)
    assert first_pallet is not None and second_pallet is not None
    first = w.fleet.assign(first_pallet, w.sink.positions[0], agv)
    second = w.fleet.assign(second_pallet, w.sink.positions[1], agv, after=first)
    assert w.fleet.queue(agv) == (second,) and second.after is first
    w.env.run()
    assert first.concluded_at == DELIVERY
    assert second.started_at == first.concluded_at  # at once, from where the first ended
    assert [e.mission for e in w.of(MissionStarted)] == [first.id, second.id]
    assert second.state is MissionState.CONCLUDED and agv.queue == ()


class RestToRest:
    """A profile without kinematic limits: each arc is travelled rest to rest with the trapezoidal time."""

    def __init__(self) -> None:
        self.inner = TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0)

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return self.inner.travel_time(distance, load_weight, battery_level, speed_limit)


@pytest.mark.parametrize("router", [None, FastestRouter()], ids=["shortest", "fastest"])
@pytest.mark.parametrize("kinematic", [True, False], ids=["kinematic", "rest-to-rest"])
def test_a_vehicle_without_a_battery_runs_a_mission_at_the_times_of_a_full_battery(
    router: Any, kinematic: bool
) -> None:
    profile: Any = TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0) if kinematic else RestToRest()
    w = line_world(agv_type=builder_type(battery_capacity=None, speed_profile=profile), router=router)
    agv = w.agvs["vehicle-0"]
    assert agv.battery is None and agv.battery_level_now() is None
    initial = w.env.initial_state
    assert initial is not None and (initial["vehicle-0"]["battery"], initial["vehicle-0"]["battery_capacity"]) == (
        None,
        None,
    )
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    w.env.run()
    full = TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0)  # the times at level 1.0
    loaded = full.travel_time(20.0) if kinematic else 4 * full.travel_time(5.0)
    assert mission.concluded_at == full.travel_time(5.0) + 2.0 + loaded + 2.0
    ended = w.of(AgvMoveEnded)
    assert ended and all(e.battery is None for e in ended)
    assert not w.of(AgvBatteryChanged)
    assert agv.snapshot()["battery"] is None


@pytest.mark.parametrize(
    ("command", "reason"),
    [("rest", "rest"), ("make_way", "make_way"), ("charging", "charging"), ("charge", "charging")],
)
def test_the_reason_of_agv_routed_is_the_purpose_of_a_move_or_a_charge(command: str, reason: str) -> None:
    w = line_world(levels={"vehicle-0": 50.0}, stations={"CS": ("N3", 1)}, sides=[("X", 5.0, 5.0, "N1")])
    agv = w.agvs["vehicle-0"]
    if command == "charge":
        w.fleet.charge(agv, w.stations["CS"])
    else:
        w.fleet.send(agv, w.stations["CS"] if command == "charging" else w.nodes["X"], command)  # type: ignore[arg-type]
    w.env.run()
    assert [e.reason for e in w.of(AgvRouted)] == [reason]


def test_a_travel_with_a_pallet_on_board_may_not_give_up() -> None:
    w = line_world(levels={"vehicle-0": 60.0}, stations={"CS": ("N3", 1)})
    agv = w.agvs["vehicle-0"]
    executor = w.fleet.executor
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    answers: list[tuple[float, bool, bool]] = []

    def ask() -> None:
        answers.append((w.env.now, agv.loaded, executor.may_give_up(agv, 1.0)))

    for time in (2.0, 10.0):  # unloaded, then loaded
        w.at(time, ask)
    w.env.run()
    assert answers == [(2.0, False, True), (10.0, True, False)]
    assert mission.state is MissionState.CONCLUDED
    w.fleet.charge(agv, w.stations["CS"])  # a charge's travel may give up (D2), unloaded
    w.at(w.env.now + 1.0, ask)
    w.env.run()
    assert answers[-1][1:] == (False, True)


def test_a_drain_that_fails_the_run_during_a_mission_names_the_mission() -> None:
    w = line_world(levels={"vehicle-0": 8.0})
    agv = w.agvs["vehicle-0"]
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    with pytest.raises(RunFailure) as failed:
        w.env.run()
    failure = failed.value
    assert failure.kind == "battery_depleted"
    diagnosis = failure.diagnosis
    assert diagnosis.detail is not None and diagnosis.detail["mission"] == mission.id
    assert diagnosis.missions == (mission.id,) and diagnosis.detail["cause"] == "arc"
    assert agv.mission is mission and mission.state is MissionState.LOADED_TRAVEL  # left as it was at the failure


def test_a_fleet_has_its_own_state_the_three_traffic_counters() -> None:
    """The state of the kind ``fleet`` is the three traffic counters of its vehicles and no ``pending``, which 0.18.0's
    coordinator, the other class of the kind until plan 1c, Task 18, recorded; a wait of the fleet's vehicle counts in
    the live state, the snapshot and the replay of the deltas."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    nodes = {name: Node(name, 5.0 * i, 0.0) for i, name in enumerate(("W", "N1", "N2", "N3", "E"))}
    arcs = [
        Arc(nodes[a], nodes[b], bidirectional=True) for a, b in (("W", "N1"), ("N1", "N2"), ("N2", "N3"), ("N3", "E"))
    ]
    env.layout.set_network(Explicit(LayoutGraph(nodes.values(), arcs)))
    ref, graph = env.layout.node, env.layout.graph()
    kind = builder_type(length=0.0)
    mover = AGV(env=env, agv_type=kind, agv_id="mover", initial_node=ref("N2"))
    blocker = AGV(env=env, agv_type=kind, agv_id="blocker", initial_node=ref("N1"))
    source = Buffer(env=env, name="SRC", node=ref("W"), capacity=1, source=[SKU_A])
    sink = Buffer(env=env, name="DST", node=ref("E"), capacity=1, sink=True)
    controller = ReservationController(env=env, graph=graph, policy=GiveUpOnce())
    fleet = Fleet(env=env, graph=graph, vehicles=[mover, blocker], traffic_controller=controller, name="new")
    assert type(fleet).kind == "fleet"
    assert list(Fleet.state_schema) == ["waits", "stuck_waits", "deadlocks", "label"]
    assert {Fleet.state_schema[name].wire_type for name in ("waits", "stuck_waits", "deadlocks")} == {"int"}
    env.activate()
    pallet = source.positions[0].pallet
    assert pallet is not None
    fleet.assign(pallet, sink.positions[0], mover)
    env.run(until=1.0)
    waits = [e for e in replay.events if isinstance(e, TrafficWaitStarted)]
    assert [e.agv for e in waits] == ["mover"]
    state = env.entities.snapshot()
    assert "pending" not in fleet.snapshot() and "pending" not in state["new"]
    assert (state["new"]["waits"], state["new"]["stuck_waits"], state["new"]["deadlocks"]) == (1, 0, 0)
    assert replay.state["new"]["waits"] == 1


def test_a_mission_reads_as_its_route_and_state() -> None:
    w = line_world()
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], w.agvs["vehicle-0"])
    assert repr(mission) == f"Mission('mission-0', {pallet.id} WH-A/0 -> WH-B/0, unloaded_travel)" and mission.live
    w.env.run()
    assert not mission.live
    executor = w.fleet.executor
    assert (executor.parking_areas, executor.service_nodes, executor.lane_nodes) == (
        w.fleet.parking_areas,
        w.fleet.service_nodes,
        frozenset(),
    )
    assert w.fleet.service_nodes == {w.nodes["WH_A_OUT"], w.nodes["WH_B_IN"]}


def test_the_executor_refuses_work_its_fleet_would_not_validate() -> None:
    w = line_world(vehicles={"vehicle-0": "N1", "vehicle-1": "N1"}, stations={"CS": ("N3", 1)})
    agv, other = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    first, second = (position.pallet for position in w.source.positions)
    assert first is not None and second is not None
    mission = w.fleet.assign(first, w.sink.positions[0], agv)
    executor = w.fleet.executor
    with pytest.raises(ValueError, match="is not the next mission"):
        executor.start(mission)
    with pytest.raises(ValueError, match="cannot move"):
        executor.move(agv, w.nodes["N3"], "rest")
    with pytest.raises(ValueError, match="cannot charge"):
        executor.charge(agv, w.stations["CS"], 1.0)
    queued = w.fleet.assign(second, w.sink.positions[1], agv, after=mission)
    with pytest.raises(ValueError, match="mission is in progress"):
        executor.start(queued)
    del other


class Forgetful(ShortestDistanceRouter):
    """Finds the routes the fleet asks to validate a command, and none for the travels that follow."""

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        if request.agv.state is AGVState.UNLOADED_TRAVEL:
            return None
        return super().route(request, view)


def test_a_router_that_finds_no_route_for_a_validated_travel_raises_naming_it() -> None:
    w = line_world(router=Forgetful())
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    w.fleet.assign(pallet, w.sink.positions[0], w.agvs["vehicle-0"])
    with pytest.raises(ValueError, match="Forgetful returned no route from N1 to WH_A_OUT"):
        w.env.run()


def test_a_returned_mission_is_raised_to_the_coordinator_and_a_run_without_subscribers_ends_alike() -> None:
    w, mission = give_up_world()
    raised: list[Any] = []

    class Recording:
        def raise_trigger(self, trigger: Any, subject: object | None = None) -> None:
            raised.append((w.env.now, trigger, subject))
            if trigger is Trigger.VEHICLE_READY:
                w.fleet.executor.start(mission)  # what the coordinator does for a ready vehicle

        def make_way(self, agv: AGV, target: Any = None, *, concerned: Any = ()) -> bool:
            return False

    w.fleet._coordinator = Recording()
    w.at(1.0, lambda: w.fleet.send(w.agvs["vehicle-1"], w.nodes["SIDE"], "rest"))
    w.env.run()
    assert (0.0, Trigger.MISSION_RETURNED, mission) in raised and (
        2.5,
        Trigger.VEHICLE_READY,
        w.agvs["vehicle-0"],
    ) in raised
    assert mission.state is MissionState.CONCLUDED

    bare = line_world(
        vehicles={"vehicle-0": "N2", "vehicle-1": "N1"},
        agv_type=builder_type(length=0.0),
        sides=[("SIDE", 5.0, 5.0, "N1")],
        controller=reserving(GiveUpOnce()),
        observed=False,
    )
    pallet = bare.source.positions[0].pallet
    assert pallet is not None
    bare.fleet.assign(pallet, bare.sink.positions[0], bare.agvs["vehicle-0"])
    bare.at(1.0, lambda: bare.fleet.send(bare.agvs["vehicle-1"], bare.nodes["SIDE"], "rest"))
    bare.env.run()
    observed = give_up_world()[0]
    observed.at(1.0, lambda: observed.fleet.send(observed.agvs["vehicle-1"], observed.nodes["SIDE"], "rest"))
    observed.env.run()
    assert bare.env.entities.snapshot() == observed.env.entities.snapshot()


class GivesUpUnasked(FreeFlowController):
    """Ends every travel that `when` selects with ``GaveUp`` at once, without asking its ``give_up`` hook."""

    def __init__(self, when: Any) -> None:
        super().__init__()
        self.when = when

    def request(self, agv: AGV, claim: Any, hooks: WaitHooks) -> ClaimRequest:
        if not self.when(agv, hooks):
            return super().request(agv, claim, hooks)
        event = simpy.Event(agv.env)
        event.succeed(GaveUp())
        return ClaimRequest(agv, claim, hooks, event)


@pytest.mark.parametrize("loaded", [False, True])
def test_a_controller_that_gives_up_without_asking_the_hook_raises(loaded: bool) -> None:
    w = line_world(controller=lambda env, graph: GivesUpUnasked(lambda agv, hooks: hooks.loaded() is loaded))
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    w.fleet.assign(pallet, w.sink.positions[0], w.agvs["vehicle-0"])
    message = "that may not give up" if loaded else "without asking its give_up hook"
    with pytest.raises(RuntimeError, match=message):
        w.env.run()


class AsksOnceThenNot(FreeFlowController):
    """Ends the first travel with ``GaveUp`` after its ``give_up`` hook accepted, and the next one with ``GaveUp``
    without asking."""

    def __init__(self) -> None:
        super().__init__()
        self.travels = 0

    def request(self, agv: AGV, claim: Any, hooks: WaitHooks) -> ClaimRequest:
        self.travels += 1
        if self.travels == 1:
            assert hooks.give_up(2.5)
        event = simpy.Event(agv.env)
        event.succeed(GaveUp())
        return ClaimRequest(agv, claim, hooks, event)


def test_the_delay_of_a_moves_give_up_is_not_kept_for_a_later_mission() -> None:
    """A move may give up, with no delay: a mission's travel that a controller later ends with ``GaveUp`` without asking
    its hook still raises, rather than reuse the move's delay."""
    w = line_world(controller=lambda env, graph: AsksOnceThenNot(), sides=[("X", 5.0, 5.0, "N1")])
    agv = w.agvs["vehicle-0"]
    w.fleet.send(agv, w.nodes["X"], "rest")
    w.env.run()
    assert agv.state is AGVState.IDLE and agv.current_node == w.nodes["N1"]  # the move gave up where it stood
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    w.fleet.assign(pallet, w.sink.positions[0], agv)
    with pytest.raises(RuntimeError, match="without asking its give_up hook"):
        w.env.run()
    assert w.env.now == 0.0 and not [e for e in w.of(MissionStateChanged) if e.reason == "gave_up"]


def test_a_charge_travel_gives_up_keeping_its_place_and_an_unasked_give_up_raises() -> None:
    """Without a coordinator (D2 of the investigation of the deadlock share): a charge's travel whose hook accepted
    gives up, keeps its reserved place and stands out the delay of 2.5 in ``CHARGING_WAIT`` where it stopped (its
    traffic controller is told that it is idle); at 2.5 the travel starts again, and the controller ends it with
    ``GaveUp`` without asking the hook, which raises, as for a mission's travel."""
    w = line_world(levels={"vehicle-0": 60.0}, stations={"CS": ("N3", 1)}, controller=lambda env, g: AsksOnceThenNot())
    agv, station = w.agvs["vehicle-0"], w.stations["CS"]
    w.fleet.charge(agv, station)
    with pytest.raises(RuntimeError, match="without asking its give_up hook"):
        w.env.run()
    assert w.env.now == 2.5 and station.reserved == (agv,) and agv.current_node == w.nodes["N1"]
    assert w.states("vehicle-0") == [
        (0.0, "IDLE", "UNLOADED_TRAVEL"),
        (0.0, "UNLOADED_TRAVEL", "CHARGING_WAIT"),
        (2.5, "CHARGING_WAIT", "UNLOADED_TRAVEL"),
    ]


class Immobile:
    """A kinematic profile that cannot move: a vehicle stalls on its first arc."""

    def travel_time(self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, **_: Any) -> float:
        return math.inf

    def limits(self, load_weight: float, battery_level: float) -> Kinematics:
        return Kinematics(0.0, 0.0, 1.0)


def test_a_vehicle_without_a_battery_that_cannot_move_stalls() -> None:
    w = line_world(
        agv_type=builder_type(battery_capacity=None, speed_profile=Immobile()), sides=[("X", 5.0, 5.0, "N1")]
    )
    agv = w.agvs["vehicle-0"]
    w.fleet.send(agv, w.nodes["X"], "rest")
    w.env.run()  # the stalled segment waits for ever: the run ends with nothing left to do, and nothing failed
    assert w.env.failure is None and agv.motion is not None and agv.motion["stalled"]


def test_a_charge_and_a_mission_given_to_one_moving_vehicle_charge_first() -> None:
    """Both interrupt the move once; the vehicle stops at the node the first decision predicted, charges, then starts
    the mission (a charge before a queued mission keeps it confirmed)."""
    w = line_world(
        levels={"vehicle-0": 90.0},
        sides=[("C", 0.0, 5.0, "WH_A_OUT"), ("F", 25.0, 0.0, "WH_B_IN")],
        stations={"CS": ("C", 1)},
    )
    agv = w.agvs["vehicle-0"]
    w.fleet.send(agv, w.nodes["F"], "make_way")
    predicted: list[str] = []

    def decide() -> None:
        predicted.append(w.fleet.start_node(agv).id)
        pallet = w.source.positions[0].pallet
        assert pallet is not None
        mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
        predicted.append(w.fleet.start_node(agv).id)  # the stop the interrupt chose
        w.fleet.charge(agv, w.stations["CS"])
        assert w.fleet.queue(agv) == (mission,) and w.fleet.charging(agv)

    w.at(2.0, decide)
    w.env.run()
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert predicted == [interrupted.node, interrupted.node]
    reasons = [(e.reason, e.origin) for e in w.of(AgvRouted)]
    assert reasons[1] == ("charging", interrupted.node) and reasons[2][0] == "travel"
    (started,) = w.of(MissionStarted)
    (ended,) = w.of(ChargingEnded)
    assert float(started.t) == float(ended.t)


def test_a_mission_given_from_inside_the_move_it_interrupts_stops_it_at_the_next_node() -> None:
    """``rules.departed`` runs inside the moving vehicle's own travel: the interrupt waits for the travel to yield."""

    predicted: list[str] = []

    class AssignOnDeparture(MissionRules):
        def departed(self, agv: AGV, node: Node) -> None:
            if node.id == "N2" and not agv.queue and agv.mission is None:
                fleet = agv.fleet
                assert isinstance(fleet, Fleet)
                predicted.append(fleet.start_node(agv).id)  # on the arc to N3, passed at speed
                pallet = w.source.positions[0].pallet
                assert pallet is not None
                fleet.assign(pallet, w.sink.positions[0], agv)

    w = line_world(rules=AssignOnDeparture(), sides=[("F", 25.0, 0.0, "WH_B_IN")])
    agv = w.agvs["vehicle-0"]
    w.fleet.send(agv, w.nodes["F"], "rest")
    w.env.run()
    (interrupted,) = w.of(AgvMoveInterrupted)
    (started,) = w.of(MissionStarted)
    assert predicted == [interrupted.node] and float(started.t) == float(interrupted.t)
    assert interrupted.node not in ("N2", "F")


def test_the_start_node_read_at_each_arrival_of_a_move_is_the_node_arrived_at() -> None:
    """Review of task B, I-1: ``agv.move_ended`` is emitted before the travel's index moves on. Read from a subscriber
    of each ``agv.move_ended`` of a rest move from ``N1`` to ``F`` (nodes passed at speed and the goal), ``start_node``
    is the node of the event, not the node just left; with a pick-up outside any row it is the same."""
    w = line_world(sides=[("F", 25.0, 0.0, "WH_B_IN")])
    agv = w.agvs["vehicle-0"]
    read: list[tuple[str, str, str]] = []

    def on(event: Any) -> None:
        if isinstance(event, AgvMoveEnded) and event.agv == agv.id and w.fleet.moving(agv):
            pick_up = w.source.positions[0]
            read.append((event.node, w.fleet.start_node(agv).id, w.fleet.start_node(agv, pick_up=pick_up).id))

    w.env.bus.subscribe(on, "*")
    w.fleet.send(agv, w.nodes["F"], "rest")
    w.env.run()
    assert [node for node, _, _ in read] == ["N2", "N3", "WH_B_IN", "F"]
    assert all(node == start == with_pick_up for node, start, with_pick_up in read)


def test_a_mission_given_as_the_move_starts_starts_where_the_vehicle_stands() -> None:
    w = line_world(sides=[("F", 25.0, 0.0, "WH_B_IN")])
    agv = w.agvs["vehicle-0"]
    w.fleet.send(agv, w.nodes["F"], "rest")
    assert w.fleet.start_node(agv) == w.nodes["N1"]  # not on an arc yet: an interrupt now stops it where it stands
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    w.env.run()
    assert not w.of(AgvMoveInterrupted) and not w.of(AgvRouted, reason="rest")  # the move never left N1
    assert mission.started_at == 0.0 and mission.state is MissionState.CONCLUDED
    assert w.of(AgvRouted)[0].origin == "N1"


def test_a_charge_from_the_stations_node_needs_no_travel() -> None:
    w = line_world(vehicles={"vehicle-0": "N3"}, levels={"vehicle-0": 40.0}, stations={"CS": ("N3", 1)})
    agv = w.agvs["vehicle-0"]
    w.fleet.charge(agv, w.stations["CS"], 0.5)
    assert agv.state is AGVState.IDLE
    w.env.run()
    assert not w.of(AgvRouted) and [float(e.t) for e in w.of(ChargingEnded)] == [10.0]
    assert agv.battery is not None and agv.battery.level == 50.0


def test_the_fleets_own_queries_and_refusals() -> None:
    from simulatte.layout.errors import LayoutError, LayoutNotReady

    env = Environment()
    nodes = [Node("A", 0.0, 0.0), Node("B", 5.0, 0.0)]
    env.layout.set_network(Explicit(LayoutGraph(nodes, [Arc(nodes[0], nodes[1])])))
    kind = builder_type()
    placed = AGV(env=env, agv_type=kind, agv_id="placed", initial_node=env.layout.node("A"))
    nowhere = AGV(env=env, agv_type=kind, agv_id="nowhere")
    source = Buffer(env=env, name="SRC", node=env.layout.node("A"), capacity=1, source=[SKU_A])
    sink = Buffer(env=env, name="DST", node=env.layout.node("B"), capacity=1, sink=True)
    from simulatte.intralogistics.charging import ChargingStation

    station = ChargingStation(env=env, name="CS", node=env.layout.node("B"), n_slots=1)
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[placed, nowhere], charging_stations=[station])
    with pytest.raises(LayoutNotReady):
        fleet.graph
    with pytest.raises(LayoutError, match="read-only"):
        fleet.graph = env.layout.graph()  # type: ignore[assignment]
    env.activate()
    assert fleet.make_way(placed) is False  # without a coordinator
    with pytest.raises(ValueError, match="purpose must be one of"):
        fleet.send(placed, fleet.graph.nodes[1], "park")  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="has no current node"):
        fleet.start_node(nowhere)
    pallet = source.positions[0].pallet
    assert pallet is not None
    for refused in (
        lambda: fleet.assign(pallet, sink.positions[0], nowhere),
        lambda: fleet.send(nowhere, fleet.graph.nodes[1], "rest"),
    ):
        with pytest.raises(InvalidDecision, match="unreachable"):
            refused()
    nowhere_battery = nowhere.battery
    assert nowhere_battery is not None
    nowhere_battery.level = 10.0  # unobserved: no subscriber
    with pytest.raises(InvalidDecision, match="unreachable"):
        fleet.charge(nowhere, station, 1.0)
    rules = MissionRules()
    assert {
        rules.check_assign(fleet, pallet, sink.positions[0], placed, None),
        rules.check_revoke(None),  # type: ignore[arg-type]
        rules.check_replace(None, pallet),  # type: ignore[arg-type]
        rules.check_charge(placed, station),
        rules.confirmed(None),  # type: ignore[arg-type,func-returns-value]
        rules.revoked(None),  # type: ignore[arg-type,func-returns-value]
        rules.replaced(None, pallet),  # type: ignore[arg-type,func-returns-value]
        rules.charging(placed),  # type: ignore[func-returns-value]
        rules.concluded(None),  # type: ignore[arg-type,func-returns-value]
        rules.departed(placed, fleet.graph.nodes[0]),  # type: ignore[func-returns-value]
    } == {None}


def test_a_fleet_with_a_coordinator_asks_it_to_make_way_and_keeps_a_ready_vehicle_from_moves() -> None:
    w = line_world(sides=[("X", 5.0, 5.0, "N1")])
    agv = w.agvs["vehicle-0"]
    asked: list[Any] = []

    class Coordinator:
        def raise_trigger(self, trigger: Any, subject: object | None = None) -> None:
            asked.append((trigger, subject))

        def make_way(self, agv: AGV, target: Any = None, *, concerned: Any = ()) -> bool:
            asked.append(("make_way", agv, target, tuple(concerned)))
            return True

    w.fleet._coordinator = Coordinator()
    assert w.fleet.make_way(agv, w.nodes["X"], concerned=[agv]) is True
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    assert asked == [("make_way", agv, w.nodes["X"], (agv,)), (Trigger.VEHICLE_READY, agv)]
    assert w.fleet.queue(agv) == (mission,) and not w.fleet.busy(agv)
    with pytest.raises(InvalidDecision) as error:
        w.fleet.send(agv, w.nodes["X"], "rest")  # a ready vehicle has a queued mission
    assert error.value.rule == "vehicle_busy"


def test_a_vehicle_that_charges_again_does_not_drain_idle_power() -> None:
    w = line_world(agv_type=builder_type(idle_power=0.5))
    agv = w.agvs["vehicle-0"]
    w.env.run(until=4.0)
    agv.transition_to(AGVState.CHARGING)  # accounts the 4 units idle
    w.env.run(until=10.0)
    agv.transition_to(AGVState.CHARGING)  # still charging: nothing drained
    assert agv.battery is not None and agv.battery.level == 98.0 and agv.battery_level_now() == 98.0
