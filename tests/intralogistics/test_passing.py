"""The travel executor slows a vehicle on the arc where it passes an oncoming one.

A grant that names a :class:`~simulatte.intralogistics.traffic.Passing` lowers the cap of that arc for that crossing:
for a kinematic profile in the run's plan, for a profile without limits as the ``speed_limit`` of the arc's travel time.
"""

from __future__ import annotations

from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGVType
from simulatte.intralogistics.events import AgvMoveEnded, AgvMoveStarted, AgvRouted
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import Reroute, TrafficView, TrafficWait
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.traffic_support import (
    FullReplay,
    TrafficInvariants,
    TravelWorld,
    World,
    declare,
    world,
)


def kinematic() -> TrapezoidalProfile:
    """1 m/s, acceleration and deceleration 0.5 m/s², not slowed by a battery."""
    return TrapezoidalProfile(1.0, 0.5, 0.5, battery_degradation_fn=lambda level: 1.0)


class Steady:
    """A profile without limits: 1 m/s, or the arc's speed limit when it is lower."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance / (1.0 if speed_limit is None else min(1.0, speed_limit))


class Drained:
    """A profile without limits whose speed, in m/s, is the battery's level as a share of its capacity."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance / (battery_level if speed_limit is None else min(battery_level, speed_limit))


def cart(profile: Any = None, *, length: float = 2.0, gap: float = 0.5, **options: Any) -> AGVType:
    """A vehicle of :func:`kinematic` unless `profile` is given, without a battery unless `options` give one."""
    return AGVType(
        name="cart",
        speed_profile=kinematic() if profile is None else profile,
        length=length,
        min_gap=gap,
        **{"battery_capacity": None, **options},
    )


def passing_graph(
    env: Environment,
    points: list[tuple[str, float, float]],
    links: list[tuple[str, str]],
    *,
    speed_limit: float | None = None,
    **network: Any,
) -> World:
    """The ``(id, x, y)`` nodes joined by two-way passing arcs of `speed_limit`; `network` goes to ``Explicit``."""
    nodes = {name: Node(name, x, y) for name, x, y in points}
    arcs = [Arc(nodes[a], nodes[b], speed_limit=speed_limit, passing=True) for a, b in links]
    return declare(env, LayoutGraph(nodes.values(), arcs), **network)


def passing_line(arc: float, arcs: int, **network: Any) -> Any:
    """``N0 ... N{arcs}`` `arc` metres apart, joined by passing arcs; `network` goes to :func:`passing_graph`."""
    points = [(f"N{i}", arc * i, 0.0) for i in range(arcs + 1)]
    links = [(f"N{i}", f"N{i + 1}") for i in range(arcs)]
    return lambda env: passing_graph(env, points, links, **network)


def travels(
    shape: Any, agvs: dict[str, str], *, passing_speed: float | None, agv_type: AGVType, **options: Any
) -> TravelWorld:
    """A world of nodes of capacity 4 under ``WaitOnly``, without derived corridors and, unless `options` say
    otherwise, without the dead-end rule, which would claim the last two legs of a route at once and could add a second
    pass to a meeting."""
    return world(
        shape,
        agvs,
        agv_type=agv_type,
        derive_corridors=False,
        node_capacity=4,
        passing_speed=passing_speed,
        **{"policy": WaitOnly(), "hold_back_dead_ends": False, **options},
    )


def arrival(w: TravelWorld, agv: str) -> float:
    return w.of(AgvMoveEnded, agv=agv)[-1].t


def meeting(
    arc: float,
    total: float,
    *,
    passing_speed: float | None,
    profile: Any = None,
    length: float = 2.0,
    gap: float = 0.5,
    speed_limit: float | None = None,
    **options: Any,
) -> TravelWorld:
    """One vehicle from each end of a line of `total` metres in arcs of `arc` metres and `speed_limit`, both leaving
    at 0; run. `options` go to :func:`travels`."""
    arcs = round(total / arc)
    w = travels(
        passing_line(arc, arcs, speed_limit=speed_limit),
        {"A": "N0", "B": f"N{arcs}"},
        passing_speed=passing_speed,
        agv_type=cart(profile, length=length, gap=gap),
        **options,
    )
    w.go("A", f"N{arcs}")
    w.go("B", "N0")
    w.env.run()
    return w


def head_on(
    arc: float,
    total: float,
    *,
    passing_speed: float | None,
    profile: Any = None,
    length: float = 2.0,
    gap: float = 0.5,
) -> tuple[float, float]:
    """The arrival times of A and B in :func:`meeting`."""
    w = meeting(arc, total, passing_speed=passing_speed, profile=profile, length=length, gap=gap)
    return arrival(w, "A"), arrival(w, "B")


def added(arc: float, total: float, **options: Any) -> tuple[float, float]:
    """The time each vehicle of :func:`head_on` loses to a passing speed of 0.5 m/s."""
    slowed = head_on(arc, total, passing_speed=0.5, **options)
    free = head_on(arc, total, passing_speed=None, **options)
    return slowed[0] - free[0], slowed[1] - free[1]


def duration(event: AgvMoveStarted) -> float:
    return event.t_end - event.t


# --- the cost of a meeting -----------------------------------------------------------------------------------------


def test_the_time_of_one_meeting_is_bounded_on_a_long_arc() -> None:
    # Each vehicle is slowed on one arc to 0.8 m/s: 2.5 s more on the arc and 0.04 s on each side of it.
    first, second = added(10.0, 80.0)
    assert first == pytest.approx(2.58, abs=1e-6)
    assert second == pytest.approx(2.58, abs=1e-6)


def test_the_time_of_one_meeting_on_short_arcs() -> None:
    # Three arcs each at 0.5 m/s: 0.8 s more on each, and 0.25 s on each side of them.
    first, second = added(0.8, 80.0)
    assert first == pytest.approx(2.9, abs=1e-6)
    assert second == pytest.approx(2.9, abs=1e-6)


@pytest.mark.parametrize("arc", [0.2, 0.8, 2.8, 5.6, 10.0, 20.0, 40.0])
def test_the_cost_does_not_grow_with_the_arc(arc: float) -> None:
    length = max(20.0, 2 * arc)  # of the road: enough for the meeting, without hundreds of short arcs
    assert 4.0 <= sum(added(arc, length)) <= 9.0


def test_a_profile_without_limits_is_slowed_too() -> None:
    w = meeting(10.0, 30.0, passing_speed=0.5, profile=Steady())
    assert (arrival(w, "A"), arrival(w, "B")) == (30.0, 32.5)
    starts = w.of(AgvMoveStarted)
    assert [(e.agv, e.t) for e in starts if {e.from_node, e.to_node} == {"N1", "N2"}] == [("A", 10.0), ("B", 10.0)]
    (slowed,) = [e for e in starts if (e.agv, e.from_node) == ("B", "N2")]
    assert duration(slowed) == 12.5


@pytest.mark.parametrize("speed_limit", [1.2, 3.0])
def test_a_limit_the_vehicle_does_not_reach_leaves_the_cost(speed_limit: float) -> None:
    w = meeting(10.0, 30.0, passing_speed=0.5, profile=Steady(), speed_limit=speed_limit)
    assert (arrival(w, "A"), arrival(w, "B")) == (30.0, 32.5)


def test_a_limit_below_the_vehicles_speed_is_the_speed_slowed_from() -> None:
    # At 0.8 m/s an arc takes 12.5 s; with the pass, 2.5 m at 0.5 m/s and 7.5 m at 0.8 m/s take 5 + 9.375 = 14.375 s.
    w = meeting(10.0, 30.0, passing_speed=0.5, profile=Steady(), speed_limit=0.8)
    assert arrival(w, "A") == 37.5
    assert arrival(w, "B") == pytest.approx(12.5 + 14.375 + 12.5)


def test_a_pass_on_one_leg_of_a_longer_claim_slows_that_leg_only() -> None:
    # With the dead-end rule, A claims N1-N2 and N2-N3 at once at 10, while B, just arrived on N2, still holds N2-N3.
    w = meeting(10.0, 30.0, passing_speed=0.5, profile=Steady(), hold_back_dead_ends=True)
    moves = [(e.from_node, e.t, duration(e)) for e in w.of(AgvMoveStarted, agv="A")]
    assert moves == [("N0", 0.0, 10.0), ("N1", 10.0, 10.0), ("N2", 20.0, 12.5)]


# --- no pass, no cost ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("passing_speed", [1.0, 5.0])
def test_a_passing_speed_not_below_the_vehicles_changes_nothing(passing_speed: float) -> None:
    free = meeting(10.0, 80.0, passing_speed=None).events
    assert meeting(10.0, 80.0, passing_speed=passing_speed).events == free


def test_point_vehicles_pass_free() -> None:
    free = meeting(10.0, 80.0, passing_speed=None, length=0.0, gap=0.0).events
    assert meeting(10.0, 80.0, passing_speed=0.5, length=0.0, gap=0.0).events == free


def test_a_stopped_vehicle_on_a_roomy_node_is_passed_free() -> None:
    def run(passing_speed: float | None) -> TravelWorld:
        w = travels(passing_line(10.0, 8), {"A": "N0", "B": "N8"}, passing_speed=passing_speed, agv_type=cart())
        w.go("B", "N4")  # 42 s, then at rest on a node with room for four
        w.go("A", "N8", at=50.0)
        w.env.run()
        return w

    w = run(0.5)
    assert arrival(w, "B") == 42.0
    assert arrival(w, "A") == pytest.approx(132.0)
    assert w.events == run(None).events


def turning_meeting(
    passing_speed: float | None, agv_type: AGVType, *, b_leaves: float, room_on_x: int = 1
) -> TravelWorld:
    """A goes N0, C, X and turns on C; B goes X to C from `b_leaves`; X has room for `room_on_x`."""
    w = travels(
        lambda env: passing_graph(
            env,
            [("N0", 0.0, 0.0), ("C", 10.0, 0.0), ("X", 10.0, 10.0)],
            [("N0", "C"), ("C", "X")],
            capacities={"X": room_on_x},
        ),
        {"A": "N0", "B": "X"},
        passing_speed=passing_speed,
        agv_type=agv_type,
    )
    w.go("A", "X")
    w.go("B", "C", at=b_leaves)
    w.env.run()
    return w


def eight_seconds(angle: float) -> float:
    return 8.0 if angle > 1.0 else 0.0


def test_a_pass_granted_before_a_turn_does_not_replan_with_a_later_battery_level() -> None:
    # B is on X-C when A comes to rest on C at 10: the claim of C-X is granted at once with a pass, before the turn,
    # whose idle power lowers the level. A passing speed of 5 m/s does not slow the arc, so nothing changes.
    agv_type = cart(Drained(), battery_capacity=100.0, idle_power=1.0, turn_time=eight_seconds)
    free = turning_meeting(None, agv_type, b_leaves=5.0, room_on_x=2).events
    assert turning_meeting(5.0, agv_type, b_leaves=5.0, room_on_x=2).events == free


# --- the cap and the plan ------------------------------------------------------------------------------------------


def test_a_pass_granted_while_moving_slows_the_arc_ahead() -> None:
    # A claims 21 m beyond its next arc. Its claim of N2-N3 waits for C to leave N3, which C does at 2 onto N3-N2; it is
    # granted with a pass at 5.16, while A is on N0-N1, so A passes N2 at 0.8 m/s and crosses N2-N3 slowed.
    def run(passing_speed: float | None) -> TravelWorld:
        w = travels(
            passing_line(10.0, 4, capacities={"N3": 1}),
            {"A": "N0", "C": "N3"},
            passing_speed=passing_speed,
            agv_type=cart(),
            lookahead_margin=20.0,
        )
        w.go("A", "N4")
        w.go("C", "N0", at=2.0)
        w.env.run()
        return w

    (slowed,) = [e for e in run(0.5).of(AgvMoveStarted, agv="A") if e.from_node == "N2"]
    (free,) = [e for e in run(None).of(AgvMoveStarted, agv="A") if e.from_node == "N2"]
    assert slowed.motion["v0"] == pytest.approx(0.8)
    assert free.motion["v0"] == 1.0
    assert duration(slowed) > duration(free)


def test_a_stop_request_keeps_the_cap_of_the_arc_ahead() -> None:
    # A is granted N4-N5 with a pass on N3 at 31 and interrupted at 31.5 on N3-N4. Passing N4 at 0.8 m/s, it can
    # stop only on N5: it crosses N4-N5 at 0.8 m/s, then brakes over the last 0.64 m in 1.6 s.
    w = travels(passing_line(10.0, 8), {"A": "N0", "B": "N8"}, passing_speed=0.5, agv_type=cart())
    w.interrupt(w.go("A", "N8"), 31.5)
    w.go("B", "N0")
    w.env.run()
    assert w.caught == {"A": "cancelled"}
    last = w.of(AgvMoveStarted, agv="A")[-1]
    assert (last.from_node, last.to_node, last.motion["v0"]) == ("N4", "N5", pytest.approx(0.8))
    assert duration(last) == pytest.approx((10.0 - 0.64) / 0.8 + 1.6)


def test_the_cap_survives_a_turn_before_the_arc() -> None:
    # A stops on C to turn for 8 s towards X. Its claim of C-X waits for B to leave X, which B does during the turn,
    # onto C-X: the claim is granted with a pass, and A crosses C-X at 0.8 m/s from rest to rest.
    w = turning_meeting(0.5, cart(turn_time=eight_seconds), b_leaves=12.5)
    (into_c,) = w.of(AgvMoveStarted, agv="A")[:1]
    assert into_c.t_end == pytest.approx(12.0)
    (crossing,) = [e for e in w.of(AgvMoveStarted, agv="A") if e.from_node == "C"]
    assert crossing.t == pytest.approx(20.0)
    # 1.6 s up to 0.8 m/s over 0.64 m, 8.72 m at 0.8 m/s, 1.6 s down
    assert duration(crossing) == pytest.approx(1.6 + 8.72 / 0.8 + 1.6)


class RerouteOnce:
    """Reroutes A once round `avoid` when it is blocked; every other wait keeps waiting."""

    def __init__(self) -> None:
        self.avoid: frozenset[Node] = frozenset()
        self.done = False

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> tuple[Any, ...]:
        if wait.agv.id == "A" and not self.done:
            self.done = True
            return (Reroute(self.avoid),)
        return ()

    def on_deadlock(self, waits: Any, view: TrafficView) -> list[Any]:
        return []

    def make_way_target(self, blocker: Any, wait: TrafficWait, view: TrafficView) -> Node | None:
        return None


def free_flow(distance: float) -> float:
    """Rest to rest at :func:`kinematic` over `distance` metres, at least 2 m: 2 s up, 2 s down."""
    return distance + 2.0


class TestANewRoute:
    """With the oncoming vehicle gone, a new route takes its free-flow time."""

    def interrupted(self, passing_speed: float | None) -> TravelWorld:
        # A passes B on N0-N1, is interrupted on it and comes to rest on N2; at 40 it travels on to N3.
        w = travels(passing_line(10.0, 3), {"A": "N0", "B": "N1"}, passing_speed=passing_speed, agv_type=cart())
        w.go("B", "N0")
        w.interrupt(w.go("A", "N3"), 1.0)
        w.go("A", "N3", at=40.0)
        w.env.run()
        assert w.caught == {"A": "cancelled"}
        return w

    def test_after_an_interrupt_and_a_second_travel(self) -> None:
        w, free = self.interrupted(0.5), self.interrupted(None)
        first, *_, last, second = w.of(AgvMoveStarted, agv="A")
        assert (first.from_node, last.to_node, second.from_node, second.t) == ("N0", "N2", "N2", 40.0)
        assert duration(first) > duration(free.of(AgvMoveStarted, agv="A")[0])  # slowed by the pass
        assert arrival(w, "A") == arrival(free, "A") == pytest.approx(40.0 + free_flow(10.0))

    def test_after_a_reroute(self) -> None:
        # A passes B on N0-N1 and waits on N1 for N2, where C stands; rerouted round N2 through D, it is not slowed.
        points = [("N0", 0.0, 0.0), ("N1", 10.0, 0.0), ("N2", 20.0, 0.0), ("N3", 30.0, 0.0), ("D", 20.0, 10.0)]
        links = [("N0", "N1"), ("N1", "N2"), ("N2", "N3"), ("N1", "D"), ("D", "N3")]
        policy = RerouteOnce()
        w = travels(
            lambda env: passing_graph(env, points, links, capacities={"N2": 1}),
            {"A": "N0", "B": "N1", "C": "N2"},
            passing_speed=0.5,
            agv_type=cart(),
            policy=policy,
        )
        policy.avoid = frozenset({w.nodes["N2"]})
        w.go("B", "N0")
        w.go("A", "N3")
        w.env.run()
        assert [(e.reason, e.nodes) for e in w.of(AgvRouted, agv="A")] == [
            ("travel", ("N0", "N1", "N2", "N3")),
            ("blocked", ("N1", "D", "N3")),
        ]
        passed, rerouted, _ = w.of(AgvMoveStarted, agv="A")
        assert duration(passed) > free_flow(10.0)  # slowed by the pass
        assert rerouted.from_node == "N1"
        assert arrival(w, "A") - rerouted.t == pytest.approx(free_flow(2 * 200**0.5))


def test_replay_and_invariants() -> None:
    w = travels(passing_line(10.0, 8), {"A": "N0", "B": "N8"}, passing_speed=0.5, agv_type=cart())
    replay = FullReplay(w.env, from_snapshot=True)
    invariants = TrafficInvariants(w.env, w.controller)
    w.go("A", "N8")
    w.go("B", "N0")
    w.env.run()
    assert arrival(w, "A") == arrival(w, "B") == pytest.approx(82.0 + 2.58)
    assert invariants.checked == len(replay.events) > 0
