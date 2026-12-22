"""The eight exclusive vehicle states and the explicit travel host of the travel executor.

A vehicle is in exactly one state at a time, and its durations sum to the observed time. The travel executor enters
``TRAFFIC_WAIT`` when a claim leaves it waiting and restores the state it found when the wait ends; a recharge waits for
the station's place in ``CHARGING_WAIT`` and charges in ``CHARGING``. The executor reads nothing of
whatever runs its travels beyond the members of :class:`~simulatte.intralogistics.travel.TravelHost`.
"""

from __future__ import annotations

import ast
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from simpy.events import ProcessGenerator

import simulatte.intralogistics.travel as travel_module
from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, BUSY_STATES, AGVState
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveInterrupted,
    AgvRouted,
    AgvStateChanged,
    TrafficWaitEnded,
    TrafficWaitStarted,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import LayoutGraph, Node
from simulatte.intralogistics.lanes import Lane
from simulatte.intralogistics.policies import StayInPlace
from simulatte.intralogistics.routing import Route, RouteRequest, Router, ShortestDistanceRouter
from simulatte.intralogistics.traffic import FreeFlowController, Reaction, TrafficController, TrafficView, TrafficWait
from simulatte.intralogistics.traffic_policy import WaitOnly
from simulatte.intralogistics.travel import TravelExecutor, TravelHost, TravelOutcome
from tests.intralogistics.traffic_support import FullReplay, line, t_layout, vehicle, world

EIGHT = {
    "IDLE",
    "UNLOADED_TRAVEL",
    "LOADED_TRAVEL",
    "SERVICE",
    "TRAFFIC_WAIT",
    "OPERATIONAL_WAIT",
    "CHARGING_WAIT",
    "CHARGING",
}


def test_the_vehicle_states_are_the_eight_of_the_design() -> None:
    assert {s.name for s in AGVState} == EIGHT
    assert {s.name for s in BUSY_STATES} == {
        "UNLOADED_TRAVEL",
        "LOADED_TRAVEL",
        "SERVICE",
        "TRAFFIC_WAIT",
        "OPERATIONAL_WAIT",
    }


def states_of(events: list[Any], agv: str) -> list[tuple[float, str, str]]:
    return [(float(e.t), e.previous, e.state) for e in events if isinstance(e, AgvStateChanged) and e.agv == agv]


def blocked_on_t_layout() -> Any:
    """A from ``STORE_OUT`` to ``LINE_IN`` under ``ReservationController`` with ``WaitOnly``, behind B idle on ``C1``
    (which never makes way); B leaves for ``PARK`` at 12.5."""
    return world(t_layout, {"A": "STORE_OUT", "B": "C1"}, policy=WaitOnly())


def test_a_traffic_wait_is_spent_in_traffic_wait_and_the_travel_state_comes_back_after_it() -> None:
    w = blocked_on_t_layout()
    w.go("A", "LINE_IN")
    w.go("B", "PARK", at=12.5)
    w.env.run()
    a = w.agvs["A"]
    assert w.outcomes["A"] is TravelOutcome.ARRIVED
    assert a.state_durations[AGVState.TRAFFIC_WAIT] == 12.5
    (started,) = w.of(TrafficWaitStarted, agv="A")
    (ended,) = w.of(TrafficWaitEnded, agv="A")
    assert (float(started.t), float(ended.t)) == (0.0, 12.5)
    assert states_of(w.events, "A") == [
        (0.0, "IDLE", "UNLOADED_TRAVEL"),
        (0.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"),
        (12.5, "TRAFFIC_WAIT", "UNLOADED_TRAVEL"),
        (float(w.env.now), "UNLOADED_TRAVEL", "IDLE"),
    ]
    # the state changes at the instants of the wait's events: after ``traffic.wait_started``, and as the controller
    # ends the wait, after ``traffic.wait_ended``
    events = w.events
    changes = [i for i, e in enumerate(events) if isinstance(e, AgvStateChanged) and e.agv == "A"]
    entered, left = changes[1], changes[2]
    assert events.index(started) < entered and events.index(ended) == left - 1
    for agv in w.agvs.values():
        assert math.fsum(agv._durations_now().values()) == w.env.now


def test_an_interrupt_during_a_wait_restores_the_travel_state_before_move_interrupted() -> None:
    w = blocked_on_t_layout()
    process = w.go("A", "LINE_IN")
    w.interrupt(process, at=5.0)
    w.env.run()
    a = w.agvs["A"]
    assert w.caught["A"] == "cancelled"
    assert a.state_durations[AGVState.TRAFFIC_WAIT] == 5.0
    assert states_of(w.events, "A") == [
        (0.0, "IDLE", "UNLOADED_TRAVEL"),
        (0.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"),
        (5.0, "TRAFFIC_WAIT", "UNLOADED_TRAVEL"),
        (5.0, "UNLOADED_TRAVEL", "IDLE"),
    ]
    events = w.events
    restored = next(i for i, e in enumerate(events) if isinstance(e, AgvStateChanged) and e.previous == "TRAFFIC_WAIT")
    (ended,) = w.of(TrafficWaitEnded, agv="A")
    (interrupted,) = w.of(AgvMoveInterrupted, agv="A")
    assert ended.reason == "interrupted"
    assert events.index(ended) < restored < events.index(interrupted)
    assert math.fsum(a._durations_now().values()) == w.env.now


def test_a_recharge_waits_in_charging_wait_and_charges_in_charging() -> None:
    env = Environment(debug=True)
    declared = line(env, 2)
    kind = vehicle(battery=100.0)
    agvs = [AGV(env=env, agv_type=kind, agv_id=name, initial_node=declared.ref("N0")) for name in "AB"]
    for agv in agvs:
        agv.battery.level = 50.0
    replay = FullReplay(env, from_snapshot=True)
    station = ChargingStation(env=env, name="CS", node=declared.ref("N0"), n_slots=1)
    fleet = Fleet(env=env, graph=declared.graph, vehicles=agvs, charging_stations=[station])
    Coordinator(env=env, fleets=[fleet], controller=Controller(rest=StayInPlace()))
    env.activate()
    for agv in agvs:
        fleet.charge(agv, station)
    env.run()
    a, b = agvs
    # A charges 50 at once; B waits those 50 for the place, which A frees by leaving the station's node, then
    # charges 50. Each is moved off the station's node when its charge ends.
    assert (a.state_durations[AGVState.CHARGING_WAIT], a.state_durations[AGVState.CHARGING]) == (0.0, 50.0)
    assert (b.state_durations[AGVState.CHARGING_WAIT], b.state_durations[AGVState.CHARGING]) == (50.0, 50.0)
    assert states_of(replay.events, "B")[:3] == [
        (0.0, "IDLE", "CHARGING_WAIT"),
        (50.0, "CHARGING_WAIT", "CHARGING"),
        (100.0, "CHARGING", "IDLE"),
    ]
    assert [e.reason for e in replay.of(AgvRouted)] == ["rest", "rest"]
    for agv in agvs:
        assert math.fsum(agv._durations_now().values()) == env.now > 100.0


def test_utilization_counts_the_five_busy_states() -> None:
    env = Environment()
    line(env, 1)
    agv = AGV(env=env, agv_type=vehicle(), agv_id="A")
    order = [
        AGVState.UNLOADED_TRAVEL,
        AGVState.LOADED_TRAVEL,
        AGVState.SERVICE,
        AGVState.TRAFFIC_WAIT,
        AGVState.OPERATIONAL_WAIT,
        AGVState.CHARGING_WAIT,
        AGVState.CHARGING,
    ]  # one unit in each, IDLE first
    for state in order:
        env.run(until=env.now + 1.0)
        agv.transition_to(state)
    env.run(until=env.now + 1.0)
    assert agv.utilization() == 5 / 8
    assert all(duration == 1.0 for duration in agv._durations_now().values())
    assert math.fsum(agv._durations_now().values()) == env.now == 8.0


# The travel host


def _host_members() -> set[str]:
    tree = ast.parse(Path(travel_module.__file__).read_text(encoding="utf-8"))
    (protocol,) = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "TravelHost"]
    return {node.name for node in protocol.body if isinstance(node, ast.FunctionDef)}


def test_the_executor_reads_its_host_only() -> None:
    """``travel.py`` names no attribute of its host outside the members of ``TravelHost``, whether the host is held as
    ``host`` or as an attribute ``host``, and no identifier of the module names a fleet."""
    members = _host_members()
    assert members == {
        "env",
        "graph",
        "router",
        "traffic_controller",
        "lookahead_margin",
        "parking_areas",
        "service_nodes",
        "lanes",
        "head",
        "departed",
        "may_give_up",
        "give_ups",
    }
    tree = ast.parse(Path(travel_module.__file__).read_text(encoding="utf-8"))
    read: set[str] = set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            names.add(node.attr)
            value = node.value
            if (isinstance(value, ast.Name) and value.id == "host") or (
                isinstance(value, ast.Attribute) and value.attr == "host"
            ):
                read.add(node.attr)
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.alias):
            names.add(node.asname or node.name)
        elif isinstance(node, ast.keyword) and node.arg is not None:
            names.add(node.arg)
    assert read, "the executor reads its host through `host`"
    assert read <= members, read - members
    assert not {name for name in names if "fleet" in name.lower()}


class MinimalHost:
    """A travel host with the members of ``TravelHost`` and nothing else: what runs travels without a coordinator."""

    __slots__ = ("departures", "env", "graph", "lookahead_margin", "parking_areas", "router", "traffic_controller")

    def __init__(self, env: Environment, graph: LayoutGraph, controller: TrafficController, router: Router) -> None:
        self.env = env
        self.graph = graph
        self.traffic_controller = controller
        self.router = router
        self.lookahead_margin = 0.0
        self.parking_areas = ()
        self.departures: list[tuple[str, str]] = []

    @property
    def service_nodes(self) -> frozenset[Node]:
        return frozenset()

    @property
    def lanes(self) -> Mapping[Node, Lane]:
        return {}

    def head(self, agv: AGV) -> tuple[Node, ...]:
        return ()

    def departed(self, agv: AGV, node: Node) -> None:
        self.departures.append((agv.id, node.id))

    def may_give_up(self, agv: AGV, retry_after: float) -> bool:
        return not agv.loaded

    def give_ups(self, agv: AGV) -> int:
        return 0


def minimal_world() -> tuple[Environment, MinimalHost, AGV, dict[str, Node], FullReplay]:
    env = Environment(debug=True)
    declared = t_layout(env)
    agv = AGV(env=env, agv_type=vehicle(), agv_id="A", initial_node=declared.ref("PARK"))
    replay = FullReplay(env, from_snapshot=True)
    controller = FreeFlowController()
    env.activate()
    graph = declared.canonical_graph()
    host = MinimalHost(env, graph, controller, ShortestDistanceRouter())
    controller.register_fleet(host)  # ty: ignore[invalid-argument-type]  # the free-flow view reads the host's graph
    return env, host, agv, {node.id: node for node in graph.nodes}, replay


def test_a_minimal_host_drives_a_travel_with_the_expected_arrival_times() -> None:
    env, host, agv, nodes, replay = minimal_world()
    executor = TravelExecutor(host)
    checked: TravelHost = host  # a minimal class is a TravelHost
    assert checked is host
    assert executor.component == "MinimalHost"  # without a component, the host's class name
    outcomes: list[object] = []

    def run() -> ProcessGenerator:
        outcomes.append((yield from executor.travel(agv, nodes["LINE_IN"], loaded=False)))

    env.process(run())
    env.run()
    assert outcomes == [TravelOutcome.ARRIVED]
    assert [(float(e.t), e.node) for e in replay.of(AgvMoveEnded)] == [
        (7.604166666666667, "C1"),
        (14.270833333333334, "C2"),
        (21.875, "LINE_IN"),
    ]
    assert host.departures == [("A", "PARK"), ("A", "C1"), ("A", "C2")]


@pytest.mark.parametrize("where", ["tail", "head", "lane", "lane_tail"])
def test_a_minimal_hosts_lanes_compose_its_travel(where: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """A host's lanes, heads and tails compose its travels (``lane_route``): without lane nodes a head or a tail does
    not change the route; a lane node that the router's only route crosses leaves the travel without a route, unless
    the travel's tail goes along it."""
    env, host, agv, nodes, replay = minimal_world()
    executor = TravelExecutor(host)
    tail: tuple[Node, ...] = ()
    if where in ("tail", "lane_tail"):
        tail = (nodes["C2"], nodes["LINE_IN"])
    if where == "head":
        monkeypatch.setattr(MinimalHost, "head", lambda self, agv: (nodes["PARK"], nodes["C1"]))
    if where in ("lane", "lane_tail"):
        lanes = dict.fromkeys([nodes["C2"]] if where == "lane" else [nodes["C2"], nodes["LINE_IN"]], object())
        monkeypatch.setattr(MinimalHost, "lanes", property(lambda self: lanes))
    outcomes: list[object] = []

    def run() -> ProcessGenerator:
        outcomes.append((yield from executor.travel(agv, nodes["LINE_IN"], loaded=False, tail=tail)))

    env.process(run())
    if where == "lane":
        with pytest.raises(ValueError, match="no route from PARK to LINE_IN for A, a travel its fleet validated"):
            env.run()
        assert agv.current_node == nodes["PARK"] and not host.departures
        return
    env.run()
    assert outcomes == [TravelOutcome.ARRIVED]
    assert [(float(e.t), e.node) for e in replay.of(AgvMoveEnded)][-1] == (21.875, "LINE_IN")
    assert host.departures == [("A", "PARK"), ("A", "C1"), ("A", "C2")]


def test_a_travel_that_gives_up_asks_the_host_with_the_policys_delay() -> None:
    """The ``give_up`` hook of a waiting travel asks the host's ``may_give_up`` with the delay of the give-up, and the
    ``give_ups`` hook reads the host's ``give_ups``."""
    w = blocked_on_t_layout()
    asked: list[tuple[str, float]] = []
    host = w.fleet.executor

    def may_give_up(agv: AGV, retry_after: float) -> bool:
        asked.append((agv.id, retry_after))
        return False

    host.may_give_up = may_give_up
    host.give_ups = lambda agv: 7
    w.go("A", "LINE_IN")
    w.env.run(until=1.0)
    hooks = w.hooks("A")
    assert hooks.give_ups() == 7
    assert hooks.give_up(2.5) is False
    assert asked == [("A", 2.5)]


class LoadRecorder(ShortestDistanceRouter):
    """The shortest-distance router, recording the load weight of every request."""

    def __init__(self) -> None:
        super().__init__()
        self.weights: list[float] = []

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        self.weights.append(request.load_weight)
        return super().route(request, view)


class WaitRecorder(WaitOnly):
    """``WaitOnly``, recording the vehicle and ``loaded`` of every wait it is asked about."""

    def __init__(self) -> None:
        self.loaded: list[tuple[str, bool]] = []

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Sequence[Reaction]:
        self.loaded.append((wait.agv.id, wait.loaded))
        return super().on_blocked(wait, view)


def test_a_travel_reads_the_cargo_only_through_load_weight_and_loaded(monkeypatch: pytest.MonkeyPatch) -> None:
    """The executor reads what its vehicle carries through ``AGV.load_weight`` and ``AGV.loaded`` alone, so a vehicle
    whose cargo is not a pallet (``agv.pallet``) travels with its weight and waits as loaded. It never reads
    ``agv.pallet``."""
    monkeypatch.setattr(AGV, "load_weight", property(lambda self: 7.5))
    monkeypatch.setattr(AGV, "loaded", property(lambda self: True))
    router = LoadRecorder()
    policy = WaitRecorder()
    w = world(t_layout, {"A": "STORE_OUT", "B": "C1"}, policy=policy, router=router)
    a = w.agvs["A"]
    assert a.pallet is None

    def carry() -> ProcessGenerator:
        a.transition_to(AGVState.LOADED_TRAVEL)
        w.outcomes["A"] = yield from w.fleet.executor.travels.travel(a, w.nodes["LINE_IN"], loaded=True)

    w.env.process(carry())
    w.env.run(until=1.0)
    assert w.hooks("A").loaded() is True
    assert policy.loaded == [("A", True)]
    assert router.weights and set(router.weights) == {7.5}
    tree = ast.parse(Path(travel_module.__file__).read_text(encoding="utf-8"))
    read = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    assert "pallet" not in read


def test_the_mission_executor_is_the_host_of_its_fleets_travels() -> None:
    env = Environment()
    declared = line(env, 2)
    agv = AGV(env=env, agv_type=vehicle(), agv_id="A", initial_node=declared.ref("N0"))
    fleet = Fleet(env=env, graph=declared.graph, vehicles=[agv])
    env.activate()
    host: TravelHost = fleet.executor
    assert host.lanes == {}
    assert host.head(agv) == ()
    assert fleet.vehicles == (agv,)
    assert host.may_give_up(agv, 1.0) is False  # neither a mission nor a move
    assert host.give_ups(agv) == 0
    travels = fleet.executor.travels
    assert isinstance(travels, TravelExecutor) and travels.host is fleet.executor
    assert travels.component == "MissionExecutor"


def test_a_travel_of_a_vehicle_without_a_node_raises() -> None:
    env, host, _, nodes, _ = minimal_world()
    stray = AGV(env=env, agv_type=vehicle(), agv_id="S")
    with pytest.raises(RuntimeError, match="S has no current node"):
        next(TravelExecutor(host).travel(stray, nodes["LINE_IN"], loaded=False))
