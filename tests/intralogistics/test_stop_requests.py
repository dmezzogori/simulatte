"""Stop requests while moving (spec §8.3).

An interrupt received while a kinematic vehicle moves stops it at the first node of its horizon where it can be at
rest given its speed and deceleration. The arc being traversed keeps its profile, so the vehicle passes the end of
that arc at the speed planned for it. At rest the executor withdraws its pending request, releases what lies ahead,
emits ``agv.move_interrupted`` and raises the interrupt. The battery level stops nothing (design §5.7).

The arcs are 10 m at ``Kinematics(1.5, 0.8, 0.8)``: a braking distance of 1.40625 m, so a run that passes a node at
1.5 m/s rests at the next node.

Every world runs :class:`FullReplay`; worlds with a ``ReservationController`` also run :class:`TrafficInvariants`.
"""

from __future__ import annotations

import math
import random
import re
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.events import (
    AgvMoveInterrupted,
    AgvMoveStarted,
    TrafficReleased,
    TrafficReserved,
    TrafficWaitStarted,
)
from simulatte.intralogistics.fleet import FleetCoordinator
from simulatte.intralogistics.kinematics import Kinematics
from simulatte.intralogistics.order import OrderStatus
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import FreeFlowController
from simulatte.intralogistics.travel import TravelOutcome
from simulatte.intralogistics.warehouse import Warehouse
from tests.intralogistics.test_travel import Plain, World, run_of, steady, vehicle
from tests.intralogistics.traffic_support import legacy_world as world
from tests.intralogistics.test_travel_motion import arrivals, at_rest, side_line
from tests.intralogistics.traffic_support import FullReplay, TrafficInvariants, build, line

CASES = [(False, 0.0), (True, 0.0), (True, 25.0)]
"""``(reserve, lookahead_margin)``: free flow; reservation with the braking distance; reservation holding 25 m more."""


def interrupt_after(w: World, process: Any, first: float, second: float, fired: list[float]) -> None:
    """Interrupt `process` `second` after `first`, in two timers so that the second one is created at `first`."""

    def later() -> Any:
        yield w.env.timeout(first)
        yield w.env.timeout(second)
        fired.append(w.env.now)
        process.interrupt("cancelled")

    w.env.process(later())


# --- interrupts ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("reserve", "margin"), CASES)
def test_an_interrupt_on_a_cruising_arc_passes_its_end_at_speed_and_stops_at_the_end_of_the_next(
    reserve: bool, margin: float
) -> None:
    """Cancelled at 10.0 on arc 2 of 6, which was entered at 1.5 m/s: the arc keeps its profile, N2 is passed at speed,
    and the AGV rests at N3, wherever the horizon lies (spec §8.3)."""
    w = world(lambda env: line(env, 7), {"A": "N0"}, reserve=reserve, lookahead_margin=margin)
    process = w.go("A", "N6")
    w.interrupt(process, 10.0)
    w.env.run()
    assert w.caught == {"A": "cancelled"} and not w.outcomes
    durations = [arc.duration for arc in run_of(3)]
    now, times = 0.0, []
    for duration in durations:
        now += duration
        times.append(now)
    assert [node for node, _ in arrivals(w)] == ["N1", "N2", "N3"]
    assert [t for _, t in arrivals(w)] == pytest.approx(times, rel=1e-12)
    started = {e.from_node: e for e in w.of(AgvMoveStarted)}
    assert started["N2"].motion["v0"] == 1.5 and at_rest(started["N2"].motion)  # N2 passed at speed, N3 at rest
    assert w.agvs["A"].current_node == w.nodes["N3"] and w.agvs["A"].motion is None
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert (interrupted.node, interrupted.reason, interrupted.t) == ("N3", "cancelled", arrivals(w)[-1][1])
    assert interrupted.deltas.ops == (("set", "A", "route", None),)  # the interrupted travel's route ends with it
    assert w.agvs["A"].battery.level == 970.0  # the three arcs covered, nothing more


@pytest.mark.parametrize(("margin", "farthest"), [(10.0, "N4"), (25.0, "N5")])
def test_an_interrupt_releases_every_claim_ahead_at_the_stop(margin: float, farthest: str) -> None:
    """The look-ahead margin makes the AGV hold claims beyond N3; the stop at N3 releases them at that instant."""
    w = world(lambda env: line(env, 7), {"A": "N0"}, lookahead_margin=margin)
    process = w.go("A", "N6")
    w.interrupt(process, 10.0)
    w.env.run()
    stop = arrivals(w)[-1][1]
    reserved = {resource for e in w.of(TrafficReserved) for resource in e.resources}
    released = {resource for e in w.of(TrafficReleased) for resource in e.resources}
    assert farthest in reserved
    assert released | {"N3"} == reserved | {"N0"}  # all but the node of the stop, and the start node
    ahead = {"N3~N4", "N4", "N4~N5", "N5", "N5~N6", "N6"}
    assert {e.t for e in w.of(TrafficReleased) if ahead & set(e.resources)} == {stop}
    assert w.held("A") == ["N3"] and not w.controller._pending and not w.of(TrafficWaitStarted)


def test_an_interrupt_stops_at_the_first_node_a_braking_distance_on_with_short_arcs() -> None:
    """With 1 m arcs the claims reach the next arc and the braking distance beyond it (three nodes past the arc being
    traversed), but the stop request truncates the plan at the first node 1.40625 m on from the end of that arc: the
    second one."""
    w = world(
        lambda env: build(
            env, [(f"P{i}", float(i), 0.0) for i in range(31)], [(f"P{i}", f"P{i + 1}") for i in range(30)]
        ),
        {"A": "P0"},
    )
    process = w.go("A", "P30")
    w.interrupt(process, 6.0)
    w.env.run()
    (interrupted,) = w.of(AgvMoveInterrupted)
    reached = sum(1 for _, t in arrivals(w) if t <= 6.0)  # the AGV is on P<reached>, on the arc to P<reached + 1>
    started = {e.from_node: e for e in w.of(AgvMoveStarted)}
    assert started[f"P{reached}"].motion["v0"] == 1.5 and f"P{reached + 1}" in started  # cruising, and passes it
    assert interrupted.node == f"P{reached + 3}"
    assert at_rest(started[f"P{reached + 2}"].motion) and w.held("A") == [interrupted.node]


def test_an_interrupt_on_an_arc_that_ends_at_rest_stops_at_its_end() -> None:
    """F brakes for N2 because L stands on N3. Cancelled on that arc with the claim of the next arc pending, F rests at
    N2 as planned, withdraws the claim and does not wait."""
    w = world(side_line, {"L": "N3", "F": "N0"}, hold_back_dead_ends=False)
    process = w.go("F", "N4")
    w.interrupt(process, 10.0)
    w.env.run()
    assert w.caught == {"F": "cancelled"}
    assert [node for node, _ in arrivals(w, "F")] == ["N1", "N2"]
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert (interrupted.node, interrupted.t) == ("N2", arrivals(w, "F")[-1][1])
    assert w.held("F") == ["N2"] and not w.controller._pending and not w.of(TrafficWaitStarted)


@pytest.mark.parametrize("reserve", [False, True])
def test_an_interrupt_on_a_profile_without_limits_stops_at_the_end_of_the_arc(reserve: bool) -> None:
    w = world(lambda env: line(env, 5), {"A": "N0"}, reserve=reserve, agv_type=vehicle(profile=Plain()))
    process = w.go("A", "N4")
    w.interrupt(process, 2.0)
    w.env.run()
    assert arrivals(w) == [("N1", 5.0)]
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert (interrupted.node, interrupted.t) == ("N1", 5.0)
    assert w.agvs["A"].battery.level == 990.0


def test_a_second_interrupt_before_rest_is_dropped() -> None:
    """The first interrupt fixes the stop (N3); the second, received while the AGV still moves, changes nothing, and
    neither does a third one received after N2 was passed. Only the first cause is raised and reported."""
    w = world(lambda env: line(env, 7), {"A": "N0"})
    process = w.go("A", "N6")
    w.interrupt(process, 10.0, "first")
    w.interrupt(process, 12.0, "second")
    w.interrupt(process, 16.0, "third")  # on N2 -> N3, the arc that brakes
    w.env.run()
    assert w.caught == {"A": "first"}
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert (interrupted.node, interrupted.reason) == ("N3", "first")
    assert [node for node, _ in arrivals(w)] == ["N1", "N2", "N3"]


@pytest.mark.parametrize(
    ("first", "stop"),
    [
        (True, "N3"),  # the interrupt sorts before the arrival at N2: it counts as received before it
        (False, "N4"),  # the arrival at N2 sorts first: the arc N2 -> N3 was entered with its profile fixed
    ],
)
def test_interrupt_at_the_instant_of_arrival(first: bool, stop: str) -> None:
    """An interrupt that falls on the instant the AGV reaches N2, which it passes at speed. Event order at one instant
    decides: an interrupt delivered before the arrival is a stop request received while moving, so the plan from N2
    already ends at N3; delivered after it, the arc N2 -> N3 has been entered with a profile that passes N3 at speed.
    Either way the AGV rests at the first node where it can, and the order is deterministic."""
    reference = world(lambda env: line(env, 7), {"A": "N0"})
    reference.go("A", "N6")
    reference.env.run()
    t1, t2 = (t for node, t in arrivals(reference) if node in ("N1", "N2"))
    w = world(lambda env: line(env, 7), {"A": "N0"})
    process = w.go("A", "N6")
    fired: list[float] = []
    if first:
        w.interrupt(process, t2)
        fired.append(t2)
    else:
        interrupt_after(w, process, t1, t2 - t1, fired)
    w.env.run()
    assert fired == [t2]
    assert w.caught == {"A": "cancelled"}
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert interrupted.node == stop
    assert arrivals(w)[1] == ("N2", t2)
    assert w.held("A") == [stop]


def test_an_interrupt_at_the_instant_of_arrival_at_rest() -> None:
    """The arrival at N2 (rest to rest) and the interrupt share the instant 10.0: the interrupt, delivered first,
    takes effect at N2 at that instant. Delivered after the arrival, the AGV has left and rests at N3."""
    outcomes = {}
    for first in (True, False):
        w = world(lambda env: line(env, 5), {"A": "N0"}, agv_type=vehicle(profile=Plain()))
        process = w.go("A", "N4")
        fired: list[float] = []
        if first:
            w.interrupt(process, 10.0)
            fired.append(10.0)
        else:
            interrupt_after(w, process, 5.0, 5.0, fired)
        w.env.run()
        (interrupted,) = w.of(AgvMoveInterrupted)
        outcomes[first] = (interrupted.node, interrupted.t)
    assert outcomes == {True: ("N2", 10.0), False: ("N3", 15.0)}


# A seeded sweep of random lines. The bundle check of the fixture at the end of the test (every layout prepared) costs
# more than the sweep on the older interpreters under coverage; the layouts are of one family, so a fixed sample of
# them keeps the check at a bounded cost.
@pytest.mark.sampled_bundles(every=25)
@pytest.mark.parametrize("reserve", [False, True])
def test_a_stop_request_rests_at_the_first_node_a_braking_distance_beyond_the_end_of_the_arc(reserve: bool) -> None:
    """Seeded sweep: a lone AGV on a straight line of random arc lengths and limits, interrupted at a random time. The
    stop node is computed apart from the executor: the arc being traversed ends at ``ref`` at the speed its profile
    says, and the AGV rests at the first node at least ``v ** 2 / (2 * decel)`` beyond ``ref``, or at ``ref`` when that
    speed is 0. No plan is refused (``plan_run`` raises when the AGV cannot stop within the plan), and every arc
    entered after the arc being traversed is covered by the plan to that node."""
    rng = random.Random(20260521)
    for case in range(80):
        count = rng.randint(3, 12)
        arcs = [rng.choice([0.4, 1.0, 2.5, 7.0, 12.0]) * rng.uniform(0.9, 1.1) for _ in range(count)]
        xs = [sum(arcs[:i]) for i in range(count + 1)]
        v_max, accel, decel = rng.uniform(0.5, 3.0), rng.uniform(0.3, 2.0), rng.uniform(0.3, 2.0)
        profile = TrapezoidalProfile(v_max, accel, decel, battery_degradation_fn=lambda level: 1.0)
        points = [(f"P{i}", x, 0.0) for i, x in enumerate(xs)]
        links = [(f"P{i}", f"P{i + 1}") for i in range(count)]
        margin = rng.choice([0.0, 0.0, 6.0])

        def run(
            interrupt: float | None,
            points: Any = points,
            links: Any = links,
            profile: Any = profile,
            margin: float = margin,
        ) -> World:
            w = world(
                lambda env: build(env, points, links),
                {"A": "P0"},
                reserve=reserve,
                agv_type=vehicle(profile=profile),
                lookahead_margin=margin if reserve else 0.0,
            )
            process = w.go("A", f"P{count}")
            if interrupt is not None:
                w.interrupt(process, interrupt)
            w.env.run()
            return w

        reference = run(None)
        total = arrivals(reference)[-1][1]
        at = rng.uniform(0.0, total * 0.97)
        w = run(at)
        assert w.caught == {"A": "cancelled"}, case
        (interrupted,) = w.of(AgvMoveInterrupted)
        moving = [e for e in w.of(AgvMoveStarted) if e.t <= at < e.t_end][0]
        description = moving.motion
        speed = max(0.0, description["v0"] + sum(duration * a for duration, a in description["phases"]))
        ref = int(moving.to_node[1:])
        stop = ref
        if speed > 1e-9:
            while xs[stop] - xs[ref] < speed**2 / (2 * decel) * (1 - 1e-9) and stop < count:
                stop += 1
        assert interrupted.node == f"P{stop}", (case, at, speed)
        started = {e.from_node: e for e in w.of(AgvMoveStarted)}
        assert at_rest(started[f"P{stop - 1}"].motion) or stop == ref  # the plan ends at rest at the stop node


# --- the mission recovers as before -------------------------------------------------------------------------------


def mission_world(
    reserve: bool, *, loaded: bool
) -> tuple[Environment, FleetCoordinator, Any, Warehouse, AGV, FullReplay, SKU]:
    """Six 10 m arcs, a warehouse at each end; the order goes from ``N0`` to ``N6`` and the AGV starts on ``N0`` (to
    carry cargo) or on ``N6`` (to drive empty to the origin)."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    declared = line(env, 7)
    sku = SKU(id="SKU-A", weight=5.0, volume=0.1)
    origin = Warehouse(
        env=env,
        name="WH-ORIGIN",
        input_bays=[declared.ref("N0")],
        output_bays=[declared.ref("N0")],
        n_slots=2,
        products=[sku],
        initial_inventory={sku: 100},
        pick_time=1.0,
        put_time=1.0,
    )
    destination = Warehouse(
        env=env,
        name="WH-DEST",
        input_bays=[declared.ref("N6")],
        output_bays=[declared.ref("N6")],
        n_slots=2,
        products=[sku],
        initial_inventory={sku: 0},
        pick_time=1.0,
        put_time=1.0,
    )
    kind = AGVType(
        name="cart",
        speed_profile=steady(),
        battery_capacity=1000.0,
        weight_capacity=100.0,
        volume_capacity=10.0,
        load_time=1.0,
        unload_time=1.0,
        length=0.0,
    )
    agv = AGV(env=env, agv_type=kind, agv_id="A", initial_node=declared.ref("N0" if loaded else "N6"))
    controller: Any = ReservationController(env=env, graph=declared.graph) if reserve else FreeFlowController()
    fleet = FleetCoordinator(
        env=env,
        graph=declared.graph,
        fleet=[agv],
        warehouses=[origin, destination],
        charging_stations=[],
        traffic_controller=controller,
        default_metrics=False,
    )
    if reserve:
        TrafficInvariants(env, controller)
    order = fleet.create_order(sku=sku, quantity=10, origin=origin, destination=destination)
    fleet.submit(order)
    return env, fleet, order, origin, agv, replay, sku


@pytest.mark.parametrize("reserve", [False, True])
@pytest.mark.parametrize("loaded", [True, False])
def test_a_cancelled_mission_recovers_after_a_stop_at_the_first_feasible_node(reserve: bool, loaded: bool) -> None:
    """The order is cancelled on arc 2 of the six, at cruising speed. The AGV rests at N3 (from N0) or N3 (from N6),
    returns the cargo it carries to the origin, and ends idle with the order ``CANCELLED``."""
    env, fleet, order, origin, agv, replay, sku = mission_world(reserve, loaded=loaded)
    t0 = 2.0 if loaded else 0.0  # the AGV that starts at the origin picks (1) and loads (1) first

    def cancel() -> Any:
        yield env.timeout(t0 + 12.0)
        fleet.cancel(order)

    env.process(cancel())
    env.run()
    moves = [e for e in replay.events if isinstance(e, AgvMoveStarted)]
    assert moves[0].t == t0 and moves[0].loaded is loaded
    (interrupted,) = [e for e in replay.events if isinstance(e, AgvMoveInterrupted)]
    assert (interrupted.node, interrupted.reason) == ("N3", "cancelled")
    assert interrupted.t == pytest.approx(t0 + 7.604166666666667 + 6.666666666666667 + 7.604166666666667, rel=1e-12)
    assert order.status is OrderStatus.CANCELLED and agv.state is AGVState.IDLE and agv.current_load is None
    assert origin.get_inventory_level(sku) == 100  # the cargo is back (or was never taken)
    assert agv.battery.level < 1000.0


# --- the battery --------------------------------------------------------------------------------------------------


def weak(depletion: Any = None, *, capacity: float = 1000.0, threshold: float = 0.05, profile: Any = None) -> AGVType:
    return AGVType(
        name="weak",
        speed_profile=steady() if profile is None else profile,
        battery_capacity=capacity,
        weight_capacity=100.0,
        volume_capacity=10.0,
        depletion_fn=depletion,
        critical_battery_threshold=threshold,
        length=0.0,
    )


@pytest.mark.parametrize("reserve", [False, True])
def test_a_critical_level_found_at_the_goal_arrives(reserve: bool) -> None:
    """A critical level on arrival at the goal does not change the outcome (spec §8.2): the travel arrives."""
    kind = weak(lambda distance, load, speed: distance * 60.0, threshold=0.5)
    w = world(lambda env: line(env, 2), {"A": "N0"}, reserve=reserve, agv_type=kind)
    w.go("A", "N1")
    w.env.run()
    assert w.outcomes == {"A": TravelOutcome.ARRIVED} and w.agvs["A"].battery.is_critical


class Fixed:
    """Limits fixed at `kin`, whatever the load and the battery level."""

    def __init__(self, kin: Kinematics) -> None:
        self.kin = kin

    def limits(self, load_weight: float, battery_level: float) -> Kinematics:
        return self.kin

    def travel_time(self, distance: float, *args: Any, **kwargs: Any) -> float:
        return distance


NAN, INF = math.nan, math.inf


@pytest.mark.parametrize("reserve", [False, True])
@pytest.mark.parametrize(
    ("kin", "problem"),
    [
        (Kinematics(NAN, 0.8, 0.8), "finite"),
        (Kinematics(1.5, NAN, 0.8), "finite"),
        (Kinematics(1.5, 0.8, NAN), "finite"),
        (Kinematics(INF, 0.8, 0.8), "finite"),
        (Kinematics(1.5, INF, 0.8), "finite"),
        (Kinematics(1.5, 0.8, INF), "finite"),
        (Kinematics(1.5, 0.8, -0.8), "negative"),
        (Kinematics(0.0, 0.8, -0.8), "negative"),
        (Kinematics(1.5, 0.8, 0.0), "a stop cannot be planned"),
    ],
)
def test_invalid_sampled_limits_raise_naming_the_profile_and_the_values(
    reserve: bool, kin: Kinematics, problem: str
) -> None:
    w = world(lambda env: line(env, 3), {"A": "N0"}, reserve=reserve, agv_type=vehicle(profile=Fixed(kin)))
    w.go("A", "N2")
    with pytest.raises(ValueError, match=rf"Fixed\.limits\(.*\) returned {re.escape(repr(kin))}: .*{problem}"):
        w.env.run()
    assert not w.of(AgvMoveStarted)


@pytest.mark.parametrize(
    "kin",
    [Kinematics(0.0, 0.8, 0.8), Kinematics(1.5, 0.0, 0.8), Kinematics(1.5, -0.8, 0.8), Kinematics(0.0, 0.8, 0.0)],
)
def test_limits_with_a_top_speed_or_acceleration_not_positive_stall_as_before(kin: Kinematics) -> None:
    """A non-positive ``v_max`` or ``accel`` is a vehicle that cannot move (spec §9.1): the run stalls, whatever the
    deceleration, until an interrupt."""
    w = world(lambda env: line(env, 3), {"A": "N0"}, agv_type=vehicle(profile=Fixed(kin)))
    w.interrupt(w.go("A", "N2"), 5.0)
    w.env.run()
    assert w.caught == {"A": "cancelled"}
    (started,) = w.of(AgvMoveStarted)
    assert started.t_end == math.inf


# --- fix round 1: one estimate for the check at rest, the horizon and charger reachability --------------------------


# --- fix round 1: the trail clears with the controller's on a roomy node --------------------------------------------


def long_vehicle_line(roomy: str | None) -> World:
    """``N0 ... N5`` of 10 m arcs with the vehicle on N3; it is 100 m long, longer than the line, so on a node of
    capacity 1 its body overlaps everything it has driven over; `roomy` names a node of capacity 2."""
    capacities = {} if roomy is None else {roomy: 2}
    return world(lambda env: line(env, 6, capacities=capacities), {"A": "N3"}, agv_type=vehicle(length=100.0))


def holds(w: World) -> list[str]:
    return sorted(w.held("A"))


def test_an_agv_stopped_on_a_roomy_node_holds_only_that_node() -> None:
    """Driven N3 to N0, then towards N5 and cancelled 1 s in, the AGV rests at N2. On a node of capacity 1 its body,
    100 m long, overlaps all it has driven over (control, below). On N2 of capacity 2 the trail clears (§6.6): it
    overlaps N2 only, and the claims it held ahead (N3 and the segment) are released with the rest."""
    results = {}
    for roomy in (None, "N2"):
        w = long_vehicle_line(roomy)
        w.go("A", "N0")
        w.env.run()
        everything = holds(w)
        assert everything == ["N0", "N0~N1", "N1", "N1~N2", "N2", "N2~N3", "N3"]
        process = w.go("A", "N5", at=w.env.now)
        w.interrupt(process, 1.0)
        w.env.run()
        assert w.agvs["A"].current_node == w.nodes["N2"] and w.caught == {"A": "cancelled"}
        results[roomy] = holds(w)
        if roomy:
            assert not w.fleet._executor._trail(w.agvs["A"]).entries and not w.controller._pending
    assert results[None] == everything
    assert results["N2"] == ["N2"]


def test_a_later_travel_over_the_old_trail_holds_nothing_ahead_of_it() -> None:
    """After an ordinary arrival on N4 (capacity 2) the AGV holds N4 only and its trail is empty. Driving back towards
    N0 and cancelled 1 s in, it rests at N2 and holds what its 100 m body overlaps behind it on this trip: N2 to N4.
    Nothing lies ahead of it (N0 to N1~N2)."""
    w = world(lambda env: line(env, 8, capacities={"N4": 2}), {"A": "N5"}, agv_type=vehicle(length=100.0))
    nodes = w.nodes
    agv = w.agvs["A"]
    w.go("A", "N0")
    w.env.run()
    w.go("A", "N4", at=w.env.now)
    w.env.run()
    assert holds(w) == ["N4"] and not w.fleet._executor._trail(agv).entries
    process = w.go("A", "N0", at=w.env.now)
    w.interrupt(process, 1.0)
    w.env.run()
    assert agv.current_node == nodes["N2"] and w.caught == {"A": "cancelled"}
    assert holds(w) == ["N2", "N2~N3", "N3", "N3~N4", "N4"]
