"""Motion descriptions and the movement events of AGVs (spec §6.4 ``agv.move_*``, §6.5)."""

from __future__ import annotations

import dataclasses
import math
from typing import Any

import pytest
import simpy

from simulatte.environment import Environment
from simulatte.events import DomainEvent
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.events import AgvMoveEnded, AgvMoveInterrupted, AgvMoveStarted
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.policies import NearestIdle
from simulatte.intralogistics.speed import LINEAR_MOTION, TrapezoidalProfile, describe_motion
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.traffic import FreeFlowController

from tests.intralogistics.test_entities import SKU_A, _agv_type, _line_graph
from tests.intralogistics.test_fleet_events import FleetReplay
from tests.intralogistics.test_travel import steady
from tests.intralogistics.traffic_support import FullReplay, TrafficInvariants, World, declare, line


def agv_heading(nodes: Any, source: str, target: str) -> float:
    """The heading of the chord from `source` to `target` among `nodes`."""
    by_id = {node.id: node for node in nodes}
    a, b = by_id[source], by_id[target]
    return math.atan2(b.y - a.y, b.x - a.x)


def _system(env: Environment, agv_type: AGVType | None = None) -> tuple[Coordinator, AGV, Buffer, Buffer, World]:
    """The line OUT - C1 - C2 - IN declared on the layout of `env`, with a source buffer WH-A of SKU-A on OUT and a
    sink buffer WH-B on IN (two positions each, pick and put 1.0, the times of the warehouses they replace), one AGV
    at C1 (`agv_type`, default ``_agv_type()``) in a fleet whose coordinator dispatches with ``NearestIdle``."""
    world = declare(env, _line_graph()[1])
    source, sink = (
        Buffer(env=env, name=name, node=world.ref(node), capacity=2, pick_time=1.0, put_time=1.0, **kind)
        for name, node, kind in (("WH-A", "OUT", {"source": [SKU_A]}), ("WH-B", "IN", {"sink": True}))
    )
    agv = AGV(env=env, agv_type=agv_type or _agv_type(), initial_node=world.ref("C1"))
    fleet = Fleet(env=env, graph=world.graph, vehicles=[agv])
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle()))
    return coordinator, agv, source, sink, world


def _request(coordinator: Coordinator, source: Buffer, sink: Buffer) -> None:
    """Open a transport request of a pallet of SKU-A from `source` to `sink`."""
    pallet = source.available(SKU_A)
    assert pallet is not None
    coordinator.request(pallet, sink)


def _travel(fleet: Fleet, agv: AGV, goal: Any, *, loaded: bool, at: float = 0.0, caught: list[object]) -> Any:
    """A travel of `agv` to `goal` from the time `at` through the fleet's travel executor, in the state a mission
    gives it, then ``IDLE``; the cause of an interrupt the travel raises again goes to `caught`."""
    env = fleet.env
    if at:
        yield env.timeout(at - env.now)
    agv.transition_to(AGVState.LOADED_TRAVEL if loaded else AGVState.UNLOADED_TRAVEL)
    try:
        yield from fleet.executor.travels.travel(agv, goal, loaded=loaded)
    except simpy.Interrupt as interrupt:
        caught.append(interrupt.cause)
    agv.transition_to(AGVState.IDLE)


def _position(description: Any, t: float) -> tuple[float, float, float]:
    """Position and speed at time `t` along a trapezoidal description, integrated phase by phase, and the time at
    which the curve stops."""
    v_max, accel, decel, distance = (description[k] for k in ("v_max", "accel", "decel", "distance"))
    v_peak = min(v_max, math.sqrt(2 * distance * accel * decel / (accel + decel)))
    t_accel, t_decel = v_peak / accel, v_peak / decel
    d_accel, d_decel = v_peak**2 / (2 * accel), v_peak**2 / (2 * decel)
    t_cruise = (distance - d_accel - d_decel) / v_peak
    duration = t_accel + t_cruise + t_decel
    if t <= t_accel:
        return accel * t**2 / 2, accel * t, duration
    if t <= t_accel + t_cruise:
        return d_accel + v_peak * (t - t_accel), v_peak, duration
    s = t - t_accel - t_cruise
    return d_accel + v_peak * t_cruise + v_peak * s - decel * s**2 / 2, v_peak - decel * s, duration


@pytest.mark.parametrize(
    ("profile", "distance", "load_weight", "battery_level", "speed_limit"),
    [
        (TrapezoidalProfile(2.0, 1.0, 1.0), 10.0, 0.0, 1.0, None),  # cruise phase
        (TrapezoidalProfile(2.0, 1.0, 1.5), 1.0, 0.0, 1.0, None),  # triangular: v_max not reached
        (TrapezoidalProfile(3.0, 0.5, 2.0), 25.0, 0.0, 0.8, 1.2),  # battery-scaled, speed-limited
        (TrapezoidalProfile(3.0, 1.0, 1.0, load_speed_factor_fn=lambda w: 1 / (1 + w)), 12.0, 3.0, 1.0, None),
    ],
)
def test_trapezoidal_motion_integrates_to_travel_time(
    profile: TrapezoidalProfile, distance: float, load_weight: float, battery_level: float, speed_limit: float | None
) -> None:
    travel_time = profile.travel_time(distance, load_weight, battery_level, speed_limit)
    description = profile.motion(distance, load_weight, battery_level, speed_limit)
    assert description["curve"] == "trapezoidal" and description["distance"] == distance

    position, speed, duration = _position(description, travel_time)
    assert abs(duration - travel_time) <= 1e-9
    assert abs(position - distance) <= 1e-9
    assert abs(speed) <= 1e-9
    samples = [_position(description, travel_time * i / 100)[0] for i in range(101)]
    assert samples == sorted(samples)  # never moves backwards


def test_motion_reuses_the_factors_of_travel_time() -> None:
    calls: list[str] = []
    profile = TrapezoidalProfile(
        2.0,
        1.0,
        1.0,
        battery_degradation_fn=lambda level: calls.append("battery") or level,
        load_speed_factor_fn=lambda weight: calls.append("load") or 1.0,
    )
    profile.travel_time(10.0, 0.0, 0.5)
    assert calls == ["battery", "load"]
    assert profile.motion(10.0, 0.0, 0.5) == {
        "curve": "trapezoidal",
        "v_max": 1.0,
        "accel": 0.5,
        "decel": 1.0,
        "distance": 10.0,
    }
    assert calls == ["battery", "load"]  # same segment: no second call of the user functions
    profile.motion(10.0, 0.0, 0.25)  # other arguments: computed afresh
    assert calls == ["battery", "load", "battery", "load"]


def test_motion_edge_cases() -> None:
    profile = TrapezoidalProfile(2.0, 1.0, 1.0, battery_degradation_fn=lambda level: 0.0)
    assert profile.motion(0.0) == {"curve": "trapezoidal", "v_max": 2.0, "accel": 1.0, "decel": 1.0, "distance": 0.0}
    assert profile.travel_time(5.0) == math.inf  # a non-positive factor stalls the AGV
    assert profile.motion(5.0)["v_max"] == 0.0

    class Constant:
        def travel_time(self, distance: float, *args: object, **kwargs: object) -> float:
            return distance

        def motion(self, distance: float, *args: object) -> dict[str, object]:
            return {"curve": "constant", "speed": 1.0, "distance": distance}

    class Opaque:
        def travel_time(self, distance: float, *args: object, **kwargs: object) -> float:
            return distance

    assert describe_motion(Constant(), 3.0, 0.0, 1.0, None) == {"curve": "constant", "speed": 1.0, "distance": 3.0}
    assert describe_motion(Opaque(), 3.0, 0.0, 1.0, None) is LINEAR_MOTION


def test_move_events_carry_the_segment() -> None:
    env = Environment(debug=True)
    replay = FleetReplay(env)
    coordinator, agv, wh_a, wh_b, world = _system(env)
    seen: list[DomainEvent] = []
    env.bus.subscribe(seen.append, (AgvMoveStarted, AgvMoveEnded))
    observed: list[Any] = []
    env.bus.subscribe(lambda event: observed.append(agv.snapshot()["motion"]), (AgvMoveStarted,))
    _request(coordinator, wh_a, wh_b)
    env.run()

    started, ended = seen[0], seen[1]
    assert isinstance(started, AgvMoveStarted) and isinstance(ended, AgvMoveEnded)
    assert (started.t, started.from_node, started.to_node, started.loaded) == (0, "C1", "OUT", False)
    assert started.t_end == 4.5
    assert started.motion == {  # the run of one arc, rest to rest (spec §9.2, §11.3)
        "curve": "piecewise",
        "v0": 0.0,
        "phases": ((2.0, 1.0), (0.5, 0.0), (2.0, -1.0)),
        "distance": 5.0,
    }
    assert observed[0] == {"from": "C1", "to": "OUT", "t_start": 0.0, "t_end": 4.5, "description": started.motion}
    assert (ended.t, ended.node, ended.battery) == (4.5, "OUT", 995.0)
    assert ended.deltas.ops == (
        ("set", agv.id, "node", "OUT"),
        ("remove", "C1", "agvs", agv.id),
        ("insert", "OUT", "agvs", 0, agv.id),
        ("set", agv.id, "battery", 995.0),
        ("set", agv.id, "motion", None),
        ("set", agv.id, "heading", agv_heading(world.canonical_graph().nodes, "C1", "OUT")),
        ("set", agv.id, "route", None),  # OUT is the route's last node: the travel's route ends with it
    )
    assert [e.loaded for e in seen if isinstance(e, AgvMoveStarted)] == [False, True, True, True]
    assert agv.motion is None and replay.events > 10


def test_move_started_after_the_claim_is_granted() -> None:
    """An AGV starts its segment only once it holds the claim of the next node; the blocker's tail frees C1 1 m into
    its first segment."""
    env = Environment(debug=True)
    FleetReplay(env)
    world = declare(env, _line_graph()[1])
    sized = dataclasses.replace(_agv_type(), length=1.0)
    blocker, waiter = (AGV(env=env, agv_type=sized, initial_node=world.ref(node)) for node in ("C1", "OUT"))
    traffic = ReservationController(graph=world.graph, env=env)
    fleet = Fleet(env=env, graph=world.graph, vehicles=[blocker, waiter], traffic_controller=traffic)
    started: list[tuple[float, str, str, str]] = []

    def on_started(event: AgvMoveStarted) -> None:
        agv = blocker if event.agv == blocker.id else waiter
        to_node = next(node for node in nodes if node.id == event.to_node)
        assert to_node in traffic.ledger.held(agv)  # granted before the segment starts
        started.append((event.t, event.agv, event.from_node, event.to_node))

    env.bus.subscribe(on_started, (AgvMoveStarted,))
    env.activate()
    nodes = [world.node(name) for name in ("OUT", "C1", "C2", "IN")]
    out, c1, c2, end = nodes
    # The waiter asks first and waits for C1, which the blocker holds until its tail has cleared it.
    env.process(fleet.executor.travels.travel(waiter, c1, loaded=False))
    env.process(fleet.executor.travels.travel(blocker, end, loaded=False))
    env.run()

    assert started == [
        (0, blocker.id, "C1", "C2"),
        (pytest.approx(math.sqrt(2.0)), waiter.id, "OUT", "C1"),  # 1 m at acceleration 1 from rest
        (3.5, blocker.id, "C2", "IN"),  # the blocker passes C2 at speed: 2 m accelerating, then 3 m at 2 m/s
    ]
    assert (waiter.current_node, blocker.current_node) == (c1, end)


def test_a_shared_profile_describes_each_run_with_the_limits_sampled_at_its_start() -> None:
    """The two AGVs share one profile whose speed scales with the battery. The blocker (full battery) runs at up to
    2 m/s; the waiter (half battery) waits for C1 while the blocker uses the profile, then starts with its own limits,
    1 m/s at acceleration 0.5 (spec §9.2)."""
    env = Environment(debug=True)
    shared = AGVType(
        name="shared",
        speed_profile=TrapezoidalProfile(2.0, 1.0, 1.0),
        battery_capacity=1000.0,
        weight_capacity=100.0,
        volume_capacity=10.0,
        length=0.0,
    )
    world = declare(env, _line_graph()[1])
    blocker, waiter = (AGV(env=env, agv_type=shared, initial_node=world.ref(node)) for node in ("C1", "OUT"))
    waiter.battery.level = 500.0
    traffic = ReservationController(graph=world.graph, env=env)
    fleet = Fleet(env=env, graph=world.graph, vehicles=[blocker, waiter], traffic_controller=traffic)
    started: list[AgvMoveStarted] = []
    env.bus.subscribe(started.append, (AgvMoveStarted,))
    env.activate()
    c1, end = world.node("C1"), world.node("IN")
    env.process(fleet.executor.travels.travel(waiter, c1, loaded=False))
    env.process(fleet.executor.travels.travel(blocker, end, loaded=False))
    env.run()

    def peak(description: Any) -> float:
        speeds, speed = [description["v0"]], description["v0"]
        for duration, accel in description["phases"]:
            speed += duration * accel
            speeds.append(speed)
        return max(speeds)

    peaks = {agv.id: [peak(event.motion) for event in started if event.agv == agv.id] for agv in (blocker, waiter)}
    assert peaks == {blocker.id: [2.0, 2.0], waiter.id: [1.0]}
    (waiting,) = [event for event in started if event.agv == waiter.id]
    assert waiting.motion["phases"][0] == (2.0, 0.5)  # accelerating at 0.5 for 2 s


@pytest.mark.parametrize("cause", ["cancelled", "breakdown", None])
def test_interrupted_move_ends_at_the_next_node(cause: str | None) -> None:
    """An interrupt during a segment takes effect at its end node (spec §8.3): the travel C1 -> OUT, interrupted
    half-way."""
    env = Environment(debug=True)
    replay = FleetReplay(env)
    world = declare(env, _line_graph()[1])
    agv = AGV(env=env, agv_type=_agv_type(), initial_node=world.ref("C1"))
    fleet = Fleet(env=env, graph=world.graph, vehicles=[agv])
    interrupted: list[AgvMoveInterrupted] = []
    env.bus.subscribe(interrupted.append, (AgvMoveInterrupted,))
    env.activate()
    caught: list[object] = []
    process = env.process(_travel(fleet, agv, world.node("OUT"), loaded=False, caught=caught))
    env.run(until=2.0)  # half-way through C1 -> OUT
    assert agv.motion is not None and agv.motion["to"] == "OUT"

    process.interrupt(cause)
    env.run(until=4.5 + 1e-9)

    first = interrupted[0]
    assert (first.t, first.agv, first.node, first.reason) == (4.5, agv.id, "OUT", cause or "interrupted")
    assert first.deltas.ops == ()  # agv.move_ended cleared the motion
    assert agv.current_node == world.node("OUT") and env.entities.bind_node(world.node("OUT")).agvs[0] == agv.id
    env.run()
    assert caught == [cause] and agv.state is AGVState.IDLE
    assert replay.events > 5


def test_stalled_segment_ends_at_infinity() -> None:
    env = Environment(debug=True)
    FleetReplay(env)
    stalled = TrapezoidalProfile(2.0, 1.0, 1.0, load_speed_factor_fn=lambda weight: 0.0)
    agv_type = AGVType(
        name="stalled", speed_profile=stalled, battery_capacity=1000.0, weight_capacity=100.0, volume_capacity=10.0
    )
    coordinator, agv, wh_a, wh_b, _ = _system(env, agv_type)
    started: list[AgvMoveStarted] = []
    env.bus.subscribe(started.append, (AgvMoveStarted,))
    _request(coordinator, wh_a, wh_b)
    env.run(until=100)

    assert started[0].t_end == math.inf
    assert agv.motion is not None
    assert (agv.motion["t_end"], agv.motion["stalled"]) == (math.inf, True)


@pytest.mark.parametrize("reserve", [False, True])
def test_a_loaded_travel_stopped_rests_at_the_first_feasible_node_and_the_energy_is_that_of_the_arcs_covered(
    reserve: bool,
) -> None:
    """Spec §17 (stop requests): six 10 m arcs at 0.5 energy per metre, a loaded travel from 2.0 (after a pick-up and a
    load of 1 s each) stopped at 14.0 on the second arc at cruising speed. The AGV rests at ``N3``, the first node it
    can stop at, having paid for 3 arcs (15) and no more."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    world = line(env, 7)
    kind = AGVType(
        name="cart",
        speed_profile=steady(),
        battery_capacity=1000.0,
        weight_capacity=100.0,
        volume_capacity=10.0,
        load_time=1.0,
        unload_time=1.0,
        depletion_fn=lambda distance, load_weight, speed: 0.5 * distance,
        length=0.0,
    )
    agv = AGV(env=env, agv_type=kind, agv_id="A", initial_node=world.ref("N0"))
    controller: Any = ReservationController(env=env, graph=world.graph) if reserve else FreeFlowController()
    fleet = Fleet(env=env, graph=world.graph, vehicles=[agv], traffic_controller=controller)
    if reserve:
        TrafficInvariants(env, controller)
    env.activate()
    caught: list[object] = []
    process = env.process(_travel(fleet, agv, world.node("N6"), loaded=True, at=2.0, caught=caught))

    def cancel() -> Any:
        yield env.timeout(14.0)  # 12 s into the first arcs
        process.interrupt("cancelled")

    env.process(cancel())
    env.run()

    started = replay.of(AgvMoveStarted)
    assert started[0].loaded and started[0].t == 2.0
    (interrupted,) = replay.of(AgvMoveInterrupted)
    assert (interrupted.node, interrupted.reason) == ("N3", "cancelled")
    outbound = [e for e in replay.of(AgvMoveEnded) if e.t <= interrupted.t]
    assert [(e.node, e.battery) for e in outbound] == [("N1", 995.0), ("N2", 990.0), ("N3", 985.0)]
    assert caught == ["cancelled"] and agv.state is AGVState.IDLE
    assert agv.current_node is not None and agv.current_node.id == "N3"
    assert agv.battery.level == 985.0
