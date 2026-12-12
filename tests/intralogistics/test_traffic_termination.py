"""Giving up, bounded give-ups and a run that ends (spec §8.2, §8.4, §17; design §5.7, W28).

Give-ups are provoked by :class:`Quitter`, a ``ReservationController`` that offers every claim of a travel to the hooks'
``give_up`` and ends the travel with ``GaveUp`` when the fleet's executor accepts, so that the decision under test is
the executor's. Every world runs ``FullReplay`` and ``TrafficInvariants`` (see ``mission_world``).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import simpy

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.control import Controller, Trigger
from simulatte.intralogistics.events import (
    AgvRouted,
    AgvStateChanged,
    ChargingReserved,
    ChargingStarted,
    MissionStarted,
    MissionStateChanged,
    TrafficDeadlock,
    TrafficWaitStuck,
)
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.mission import Mission, MissionState
from simulatte.intralogistics.policies import NearestIdle, StayInPlace, ThresholdThenFull
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.traffic import (
    Claim,
    ClaimRequest,
    GaveUp,
    GiveUp,
    KeepWaiting,
    TrafficView,
    TrafficWait,
    WaitHooks,
)
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy
from tests.intralogistics.test_idle_traffic import (
    SKU_A,
    Always,
    AssignTo,
    MissionWorld,
    Order,
    idle_times,
    lane,
    mission_world,
)
from tests.intralogistics.test_travel import vehicle
from tests.intralogistics.traffic_support import World as Declared
from tests.intralogistics.traffic_support import build, line, world


class Quitter(ReservationController):
    """Gives up whenever the fleet's executor accepts, for the travels whose goal id is in `quits`, while the travel's
    give-ups are below `max_give_ups`, as ``StandardTrafficPolicy`` offers a give-up.

    `asked` lists ``(agv id, goal id, answer)`` for each claim of such a travel, the answer false for a give-up not
    offered or refused by the ``give_up`` hook; a claim not given up goes on to the real controller."""

    ask_hook = True  # a subclass may end travels with GaveUp without asking the executor

    def __init__(
        self,
        *args: Any,
        quits: frozenset[str] = frozenset(),
        agvs: frozenset[str] | None = None,
        max_give_ups: int = 3,
        **options: Any,
    ) -> None:
        super().__init__(*args, **options)
        self.quits = quits
        self.agvs = agvs  # the AGVs that give up; None: all
        self.max_give_ups = max_give_ups
        self.asked: list[tuple[str, str, bool]] = []

    def request(self, agv: AGV, claim: Claim, hooks: WaitHooks) -> ClaimRequest:
        goal = hooks.route()[-1]
        if goal.id in self.quits and (self.agvs is None or agv.id in self.agvs):
            offered = hooks.give_ups() < self.max_give_ups
            answer = (offered and hooks.give_up(1.0)) if self.ask_hook else True
            self.asked.append((agv.id, goal.id, answer))
            if answer:
                event = simpy.Event(agv.env)
                event.succeed(GaveUp())
                return ClaimRequest(agv, claim, hooks, event)
        return super().request(agv, claim, hooks)


def quit_world(
    shape: Callable[[Environment], Declared],
    agvs: dict[str, str],
    *goals: str,
    only: frozenset[str] | None = None,
    controller_type: type[Quitter] = Quitter,
    max_give_ups: int = 3,
    **kw: Any,
) -> MissionWorld:
    options = {"quits": frozenset(goals), "agvs": only, "max_give_ups": max_give_ups}
    return mission_world(shape, agvs, controller_type=controller_type, controller_options=options, **kw)


def asked(m: MissionWorld) -> list[tuple[str, str, bool]]:
    controller = m.controller
    assert isinstance(controller, Quitter)
    return controller.asked


def mission_of(order: Order) -> Mission:
    mission = order.mission
    assert mission is not None
    return mission


def states(m: MissionWorld, mission: Mission) -> list[tuple[float, str, str]]:
    """``(time, state, reason)`` of each state change of `mission`."""
    return [(float(e.t), e.state, e.reason) for e in m.events(MissionStateChanged) if e.mission == mission.id]


def lane_world(agvs: dict[str, str], *goals: str, **kw: Any) -> MissionWorld:
    """``quit_world`` on ``lane`` with a source on S, a sink on D and ``StayInPlace``, the 0.18.0 world's bays and its
    clearing."""
    options: dict[str, Any] = {"sources": {"WH-S": "S"}, "sinks": {"WH-D": "D"}, "rest": StayInPlace()}
    options.update(kw)
    return quit_world(lane, agvs, *goals, **options)


# --- giving up before pickup (spec §8.2, T24; W28) ------------------------------------------------------------------


@pytest.mark.parametrize("limit", [None, 0, 1])
def test_a_mission_gives_up_at_most_max_give_ups_times(limit: int | None) -> None:
    options = {} if limit is None else {"max_give_ups": limit}
    bound = 3 if limit is None else limit
    m = lane_world({"A": "M"}, "S", **options)
    order = m.order("WH-S", "WH-D")
    m.env.run()

    assert asked(m) == [("A", "S", True)] * bound + [("A", "S", False)]  # the next one is refused
    mission = mission_of(order)
    assert mission.give_ups == bound
    assert order.concluded  # after the last refusal the AGV waits for its claim and goes on
    # each give-up returns the mission to the head of A's queue, A standing out the delay of 1.0 where it stopped; the
    # mission starts again when the delay ends, so each new attempt is one delay later (spec §8.2, W28)
    returned = [time for time, state, reason in states(m, mission) if reason == "gave_up"]
    assert returned == [float(tick) for tick in range(bound)]
    assert [float(e.t) for e in m.events(MissionStarted, agv="A")] == [float(tick) for tick in range(bound + 1)]
    assert [state for _, state, _ in states(m, mission)][:3] == (
        ["unloaded_travel", "confirmed", "unloaded_travel"]
        if bound
        else ["unloaded_travel", "picking_up", "loaded_travel"]
    )


def test_a_give_up_through_the_standard_machinery_returns_the_mission_and_the_run_goes_on() -> None:
    """A blocked unloaded travel with a policy that gives up: the real controller, the real wait, the real hook."""

    class GivesUp(StandardTrafficPolicy):
        def on_blocked(self, wait: TrafficWait, view: TrafficView) -> tuple[Any, ...]:
            return (GiveUp(), KeepWaiting()) if wait.give_ups < self.max_give_ups else (KeepWaiting(),)

    m = mission_world(
        lambda env: line(env, 3),
        {"A": "N0", "B": "N1"},
        sources={"WH-2": "N2"},
        sinks={"WH-0": "N0"},
        controller_options={"policy": GivesUp()},
        rest=StayInPlace(),
    )
    m.coordinator.controller = Controller(dispatch=AssignTo(m.agvs["A"]), rest=StayInPlace())
    order = m.order("WH-2", "WH-0")
    m.env.run(until=50)  # the reviews of A's wait go on; the mission gives up three times, then waits
    mission = mission_of(order)
    assert mission.give_ups == 3
    assert mission.state is MissionState.UNLOADED_TRAVEL
    assert (m.agvs["A"].state, m.agvs["A"].current_node) == (AGVState.TRAFFIC_WAIT, m.nodes["N0"])


def charge_lane(env: Environment) -> Declared:
    """``M`` and ``D`` 10 m apart, with the charger node ``CH`` 4 m from ``M``."""
    return build(env, [("M", 0, 0), ("D", 10, 0), ("CH", 0, 4)], [("M", "D"), ("M", "CH")])


# --- refusals ---------------------------------------------------------------------------------------------------


def test_an_agv_with_cargo_does_not_give_up_a_delivery() -> None:
    m = lane_world({"A": "S"}, "D")
    order = m.order("WH-S", "WH-D")
    m.env.run()
    assert asked(m) == [("A", "D", False)]
    assert order.concluded
    assert mission_of(order).give_ups == 0


# --- travels with no mission ------------------------------------------------------------------------------------


def test_a_repositioning_travel_that_gives_up_ends_idle_in_place(caplog: pytest.LogCaptureFixture) -> None:
    slot = Always()
    m = lane_world({"A": "S"}, "END", rest=slot)
    slot.node = m.nodes["END"]
    order = m.order("WH-S", "WH-D")
    m.env.run()
    a = m.agvs["A"]
    assert asked(m) == [("A", "END", True)]
    assert (a.state, a.current_node) == (AGVState.IDLE, m.nodes["D"]) and order.concluded
    assert [r for r in caplog.records if r.levelname in {"WARNING", "ERROR"}] == []  # giving up is no failure
    assert m.routed("A")[-1] == ("rest", "D", "END")


def test_a_clearing_travel_that_gives_up_ends_idle_in_place() -> None:
    m = lane_world({"A": "S"}, "FAR")
    m.order("WH-S", "WH-D")
    m.env.run()
    a = m.agvs["A"]
    assert asked(m) == [("A", "FAR", True)]
    assert (a.state, a.current_node) == (AGVState.IDLE, m.nodes["D"])
    assert m.routed("A")[-1] == ("rest", "D", "FAR")


def test_a_charging_travel_after_the_mission_gives_up_to_the_bound_keeping_its_place() -> None:
    """A charge's travel may give up, as 0.18.0 let a charging travel after a mission give up (D2 of the investigation
    of the deadlock share; until then the hook refused). A, on D after the delivery, gives up at its first claim three
    times, each time standing out the delay of 1.0 in ``CHARGING_WAIT`` on D with its place at FAR kept (one
    reservation), and the rest slot leaves it there; the give-ups count on the charge, so the fourth is refused
    (``max_give_ups`` 3). A charges once at FAR and is then moved off the charger."""
    m = lane_world(
        {"A": "S"},
        "FAR",
        chargers={"CS": ("FAR", 1)},
        agv_type=vehicle(battery=100.0),
        battery={"A": 38.0},  # low after the delivery
        charging=ThresholdThenFull(),
    )
    m.order("WH-S", "WH-D")
    m.env.run()
    a = m.agvs["A"]
    assert asked(m) == [("A", "FAR", True)] * 3 + [("A", "FAR", False)]
    assert len(m.events(ChargingStarted)) == len(m.events(ChargingReserved)) == 1
    assert [reason for reason, _, _ in m.routed("A")] == ["travel", *["charging"] * 4, "rest"]
    waits = [round(float(e.t), 3) for e in m.events(AgvStateChanged) if e.agv == "A" and e.state == "CHARGING_WAIT"]
    assert waits == [17.208, 18.208, 19.208]
    assert (a.state, a.current_node) == (AGVState.IDLE, m.nodes["END"])


class QuittingX(StandardTrafficPolicy):
    """The AGV ``X`` gives up when it waits; it is asked to make way to `target`, the others to the standard search."""

    def __init__(self, target: Node | None) -> None:
        super().__init__()
        self.target = target

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> tuple[Any, ...]:
        return (GiveUp(), KeepWaiting()) if wait.agv.id == "X" else (KeepWaiting(),)

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> Node | None:
        return self.target if blocker.id == "X" else None


def test_a_make_way_move_that_gives_up_at_once_is_not_repeated_at_the_same_instant() -> None:
    """W waits for X, which makes way towards N3 but is blocked by Y at N2 and gives up on the spot. X idles where it
    started and still blocks W: without the guard of spec §7.10 the idle notification would ask it again, endlessly."""
    policy = QuittingX(None)
    w = world(lambda env: line(env, 4), {"W": "N0", "X": "N1", "Y": "N2"}, make_way=True, policy=policy)
    nodes = w.nodes
    policy.target = nodes["N3"]
    w.go("W", "N1")
    w.env.run()  # returns: nothing repeats
    x = w.agvs["X"]
    assert (x.state, x.current_node) == (AGVState.IDLE, nodes["N1"])
    assert [e.reason for e in w.of(AgvRouted, agv="X")] == ["make_way"]  # one move only
    assert float(w.env.now) == 0.0
    assert [e.agv for e in w.of(TrafficWaitStuck)] == ["W"]  # the wait of W is reported, once


# --- termination (spec §8.4, T23) ---------------------------------------------------------------------------------


def swap() -> MissionWorld:
    """Two AGVs on ``line(2)`` that pick up at their own end and carry to the other: a deadlock with no way out. A third
    request finds no idle AGV. Each end was a warehouse that was both an origin and a destination: a source and a sink
    on its node."""
    m = mission_world(
        lambda env: line(env, 2),
        {"A": "N0", "B": "N1"},
        sources={"W0": "N0", "W1": "N1"},
        sinks={"W0-IN": "N0", "W1-IN": "N1"},
        rest=StayInPlace(),
    )
    m.order("W1", "W0-IN")  # nearest idle AGV: B
    m.order("W0", "W1-IN")  # then A
    return m


def test_two_agvs_swapping_on_a_line_fail_the_run_with_one_unresolved_deadlock() -> None:
    m = swap()
    with pytest.raises(RunFailure) as caught:
        m.env.run()
    assert (caught.value.kind, caught.value.diagnosis.vehicles) == ("deadlock", ("A", "B"))
    (deadlock,) = m.events(TrafficDeadlock)
    assert (deadlock.agvs, deadlock.victim, deadlock.action) == (("A", "B"), None, "unresolved")
    assert [mission_of(o).state for o in m.orders] == [MissionState.LOADED_TRAVEL] * 2  # none failed


def test_a_deadlock_failure_leaves_a_waiting_request_open() -> None:
    """Review M4: that a pending order does not keep the run alive is true by construction once an unresolved deadlock
    fails the run; the failure leaves the third request, which no vehicle could take, open (design §5.7)."""
    m = swap()
    third = m.order("W1", "W0-IN")  # both AGVs are busy
    with pytest.raises(RunFailure) as caught:  # the deadlock ends the run
        m.env.run()
    assert caught.value.kind == "deadlock"
    assert third.request is not None and third.request.open and third.mission is None
    assert m.coordinator.requests == (third.request,)
    assert len(m.events(TrafficDeadlock)) == 1


def test_a_loaded_agv_stuck_behind_an_idle_one_that_cannot_move_leaves_one_stuck_wait_and_the_run_returns() -> None:
    """spec §17: ``N0 - N1 - N2`` with a bay at each end, capacity 1: B idles on N1 with no node to move to."""
    m = mission_world(
        lambda env: line(env, 3), {"A": "N0", "B": "N1"}, sources={"W0": "N0"}, sinks={"W2": "N2"}, rest=StayInPlace()
    )
    order = m.order("W0", "W2")
    m.env.run()
    (stuck,) = m.events(TrafficWaitStuck)
    assert stuck.agv == "A"
    assert mission_of(order).state is MissionState.LOADED_TRAVEL


def diamond(env: Environment) -> Declared:
    """Two parallel chains ``J, a1, b1, K`` and ``J, a2, b2, K`` between the bays ``s`` (off ``J``) and ``t`` (off
    ``K``)."""
    return build(
        env,
        [("s", -10, 0), ("J", 0, 0), ("a1", 10, 10), ("b1", 20, 10), ("a2", 10, -10), ("b2", 20, -10)]
        + [("K", 30, 0), ("t", 40, 0)],
        [("s", "J"), ("J", "a1"), ("a1", "b1"), ("b1", "K"), ("J", "a2"), ("a2", "b2"), ("b2", "K"), ("K", "t")],
    )


@pytest.mark.parametrize("corridors", [False, True], ids=["plain", "corridors"])
def test_a_travel_between_standing_blockers_is_rerouted_at_most_max_resolutions_times(corridors: bool) -> None:
    """spec §7.9: AGVs serving for ever on b1 and b2; with a detour bound that admits the other chain, the loaded AGV
    is rerouted between the two chains at its reviews until its resolutions reach the bound, then waits, and the run
    returns. A serving blocker does not make the wait stuck."""
    m = mission_world(
        diamond,
        {"X": "s", "S1": "b1", "S2": "b2"},
        sources={"A": "s"},
        sinks={"B": "t"},
        agv_type=vehicle(battery=1e7),
        controller_options={"derive_corridors": corridors, "policy": StandardTrafficPolicy(max_detour=10.0)},
        rest=StayInPlace(),
    )
    for name in ("S1", "S2"):
        m.agvs[name].transition_to(AGVState.SERVICE)
    order = m.order("A", "B", at=1.0)
    m.env.run()
    rerouted = [reason for reason, _, _ in m.routed("X") if reason == "blocked"]
    assert len(rerouted) == StandardTrafficPolicy().max_resolutions
    assert not m.events(TrafficWaitStuck)
    assert m.agvs["X"].current_node == m.nodes["a1"]
    assert mission_of(order).state is MissionState.LOADED_TRAVEL
    assert m.env.peek() == float("inf")


class Asking(NearestIdle):
    """``NearestIdle`` that records the triggers raised at each round it is asked in."""

    def __init__(self) -> None:
        self.raised: list[tuple[float, frozenset[Trigger]]] = []

    def decide(self, view: Any) -> Any:
        self.raised.append((float(view.now), frozenset(trigger for trigger, _ in view.raised())))
        return super().decide(view)


def test_no_retry_timer_while_a_serviceable_request_waits_and_dispatch_resumes_when_an_agv_is_idle() -> None:
    """The pending retry loop is removed (design §5.8): the dispatch slot is asked only at an instant with a raised
    trigger (§5.5), no timer is raised while the second request waits, and it is served when A becomes idle."""
    m = lane_world({"A": "S"})
    dispatch = Asking()
    m.coordinator.controller = Controller(dispatch=dispatch, rest=StayInPlace())
    first, second = m.order("WH-S", "WH-D"), m.order("WH-S", "WH-D")
    m.env.run(until=1.5)
    assert second.request is not None and second.request.open
    m.env.run()
    assert first.concluded and second.concluded
    assert all(Trigger.TIMER not in raised for _, raised in dispatch.raised)
    one, two = mission_of(first), mission_of(second)
    assert two.started_at == one.concluded_at
    assert one.concluded_at in idle_times(m, "A")  # served at the instant A became idle


# --- the AGV that gave up makes way before the mission starts again (W61) -----------------------------------------


def head_on(env: Environment) -> Declared:
    """``N0 - N1 - N2 - N3`` along a row with the side node ``SIDE`` off ``N1``."""
    return build(
        env,
        [("N0", 0, 0), ("N1", 10, 0), ("N2", 20, 0), ("N3", 30, 0), ("SIDE", 10, 10)],
        [("N0", "N1"), ("N1", "N2"), ("N2", "N3"), ("N1", "SIDE")],
    )


def test_a_deadlock_give_up_frees_the_way_before_the_order_is_offered_again() -> None:
    """A carries a load from N3 to N0 and B, unloaded, goes to N3 for the same pickup: head on, with no resolution left
    but giving up. B gives up once, at the first give-up instant, makes way to SIDE while it stands out its retry
    delay (W61), and A delivers; B's mission starts again later."""
    m = mission_world(
        head_on,
        {"A": "N3", "B": "N0"},
        sources={"W3": "N3"},
        sinks={"W0": "N0"},
        controller_options={"policy": StandardTrafficPolicy(max_resolutions=0)},
        rest=StayInPlace(),
    )
    first = m.order("W3", "W0")
    second = m.order("W3", "W0")
    m.env.run()  # returns
    returned = [e for e in m.events(MissionStateChanged) if e.reason == "gave_up"]
    assert len(returned) == 1  # not spent three times at one instant
    (deadlock,) = [e for e in m.events(TrafficDeadlock) if e.action == "give_up"]
    assert (deadlock.victim, deadlock.t) == ("B", returned[0].t)
    (way,) = [e for e in m.events(AgvRouted, agv="B") if e.reason == "make_way"]
    assert (way.t, way.origin) == (returned[0].t, "N0")  # B, standing where it stopped, makes way at that instant
    assert first.concluded  # A delivered
    assert second.concluded  # and B's mission went on later


# --- a give-up with cargo on board is a controller error ---------------------------------------------------------


class Bypass(Quitter):
    """Ends the travels it is told to with ``GaveUp`` without asking the executor."""

    ask_hook = False


def test_a_loaded_travel_ended_with_gave_up_is_a_controller_error() -> None:
    m = lane_world({"A": "S"}, "D", controller_type=Bypass)
    order = m.order("WH-S", "WH-D")
    with pytest.raises(RuntimeError, match=r"Bypass ended a travel of A that may not give up"):
        m.env.run()
    assert mission_of(order).state is MissionState.LOADED_TRAVEL  # not ended like a missing route


class GiveUpOnce:
    """Gives up the first blocked travel with a retry delay of 5.0; every later wait keeps waiting."""

    def __init__(self) -> None:
        self.done = False

    def on_blocked(self, wait: TrafficWait, view: Any) -> tuple[Any, ...]:
        if self.done:
            return (KeepWaiting(),)
        self.done = True
        return (GiveUp(5.0),)

    def on_deadlock(self, waits: Any, view: Any) -> list[Any]:
        return []

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: Any) -> Node | None:
        return None


def test_a_mission_on_world_whose_unloaded_travel_gives_up_restarts_after_its_delay() -> None:
    """A mission on ``world()``: A's unloaded travel to the source on LINE_IN waits behind B, idle on C1, and gives up
    at once with a delay of 5.0; B leaves at 2.0, and the mission starts again at 5.0 and concludes. ``world()`` asks
    the library whether a vehicle with a mission may give up, which keeps the mission's retry delay."""
    from simulatte.intralogistics.buffer import Buffer
    from simulatte.intralogistics.events import MissionConcluded, MissionStarted, MissionStateChanged
    from tests.intralogistics.traffic_support import t_layout

    buffers: dict[str, Buffer] = {}

    def shape(env: Environment) -> Declared:
        declared = t_layout(env)
        buffers["source"] = Buffer(env=env, name="SRC", node=declared.ref("LINE_IN"), capacity=1, source=[SKU_A])
        buffers["sink"] = Buffer(env=env, name="SNK", node=declared.ref("STORE_OUT"), capacity=1, sink=True)
        return declared

    w = world(shape, {"A": "STORE_OUT", "B": "C1"}, policy=GiveUpOnce())
    pallet = buffers["source"].positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, buffers["sink"].positions[0], w.agvs["A"])
    w.go("B", "PARK", at=2.0)
    w.env.run()
    (returned,) = [e for e in w.of(MissionStateChanged) if e.reason == "gave_up"]
    assert (float(returned.t), returned.agv) == (0.0, "A")
    assert [float(e.t) for e in w.of(MissionStarted, agv="A")] == [0.0, 5.0]
    assert [e.mission for e in w.of(MissionConcluded)] == [mission.id] and mission.give_ups == 1
