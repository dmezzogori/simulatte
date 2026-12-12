"""Idle AGVs (spec §7.9 standard search, §7.10): make-way moves, rest moves off service nodes and parking places.

Every world runs :class:`FullReplay` over every event and, with a ``ReservationController``, :class:`TrafficInvariants`.
Worlds with missions are built by :func:`mission_world`: buffers, parking areas and charging stations on named nodes,
one fleet under one coordinator, and an order a transport request opened by :meth:`MissionWorld.order`; worlds that
only drive travels use ``world`` of ``traffic_support``. The move off a service node that 0.18.0 called clearing is
the rest slot's (``StayInPlace``, reason ``rest``).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, cast

import pytest
import simpy

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Assign, Controller, InvalidDecision, Send, Trigger
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.events import (
    AgvMoveInterrupted,
    AgvRouted,
    AgvStateChanged,
    ChargingStarted,
    MissionConcluded,
    MissionStarted,
    ParkingEntered,
    ParkingLeft,
    ParkingReleased,
    ParkingReserved,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.mission import Mission, MissionState
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import NearestIdle, NearestParking, StayInPlace, ThresholdThenFull
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import Route, RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.traffic import (
    ClaimRequest,
    FreeFlowController,
    GaveUp,
    KeepWaiting,
    StepAside,
    TrafficView,
    TrafficWait,
    WaitHooks,
)
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy
from simulatte.intralogistics.travel import TravelOutcome, standard_target
from tests.intralogistics.pallet_support import PalletInvariants
from tests.intralogistics.test_travel import Plain, stalled, vehicle
from tests.intralogistics.traffic_support import (
    FullReplay,
    TrafficInvariants,
    build,
    fake_hooks,
    line,
    t_layout,
    two_junction_corridor,
    world,
)
from tests.intralogistics.traffic_support import World as Declared

SKU_A = SKU(id="SKU-A", weight=5.0, volume=0.1)


# --- worlds with missions --------------------------------------------------------------------------------------------


class Always:
    """A rest slot that sends every vehicle raised ``VEHICLE_IDLE``, idle and not on `node`, to `node` (a parking
    area's node is that area); a vehicle on `node` stays there, and so does one whose rest move ended at this instant
    where it started (``view.move_returned``), as the stock rest slots do."""

    listens = frozenset({Trigger.VEHICLE_IDLE})

    def __init__(self, node: Node | None = None) -> None:
        self.node = node

    def decide(self, view: Any) -> Send | None:
        idle = view.idle_vehicles()
        for trigger, subject in view.raised():
            if trigger is not Trigger.VEHICLE_IDLE or not isinstance(subject, AGV):
                continue
            if view.move_returned(subject) == "rest" or self.node is None:
                continue
            if any(subject is agv for agv in idle) and view.node(subject) != self.node:
                return Send(subject, self.node, "rest")
        return None


class Asked:
    """A dispatch slot asked at ``VEHICLE_IDLE`` that decides nothing and records ``(now, agv id, state)`` for each
    vehicle raised."""

    listens = frozenset({Trigger.VEHICLE_IDLE})

    def __init__(self) -> None:
        self.seen: list[tuple[float, str, AGVState]] = []

    def decide(self, view: Any) -> None:
        for trigger, subject in view.raised():
            if trigger is Trigger.VEHICLE_IDLE and isinstance(subject, AGV):
                self.seen.append((float(view.now), subject.id, subject.state))


class AssignTo:
    """A dispatch slot that gives every open request it can serve to `agv` (``Assign`` applied by the round)."""

    listens = frozenset({Trigger.REQUEST_OPENED})

    def __init__(self, agv: AGV) -> None:
        self.agv = agv

    def decide(self, view: Any) -> Assign | None:
        for request in view.requests():
            position = view.first_free(request.destination)
            if position is not None and request.pallet.request is request and not view.busy(self.agv):
                return Assign(request.pallet, position, self.agv, request=request)
        return None


class Unreachable(ShortestDistanceRouter):
    """A router that finds no route to the nodes in `nodes`."""

    def __init__(self, *nodes: Node) -> None:
        super().__init__()
        self.nodes = nodes

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        if request.destination in self.nodes:
            return None
        return super().route(request, view)


class GivesUpFirst(FreeFlowController):
    """Ends the first travel of a vehicle without a load with ``GaveUp`` at once (a move may give up, with no delay);
    every other travel is granted. On the new layer a travel without a route that validation accepted is an error
    (W42), so a move that fails is one that gives up."""

    def __init__(self) -> None:
        super().__init__()
        self.done = False

    def request(self, agv: AGV, claim: Any, hooks: WaitHooks) -> ClaimRequest:
        if self.done or hooks.loaded():
            return super().request(agv, claim, hooks)
        self.done = True
        assert hooks.give_up(0.0)
        event = simpy.Event(agv.env)
        event.succeed(GaveUp())
        return ClaimRequest(agv, claim, hooks, event)


@dataclass
class Order:
    """An order of 0.18.0: a request to carry a pallet from the source `origin` to `destination`, opened at `at`."""

    origin: Buffer
    destination: Buffer
    at: float
    request: TransportRequest | None = None

    @property
    def mission(self) -> Mission | None:
        return None if self.request is None else self.request.mission

    @property
    def concluded(self) -> bool:
        mission = self.mission
        return mission is not None and mission.state is MissionState.CONCLUDED


@dataclass
class MissionWorld:
    env: Environment
    fleet: Fleet
    coordinator: Coordinator
    nodes: dict[str, Node]
    agvs: dict[str, AGV]
    buffers: dict[str, Buffer]
    areas: dict[str, ParkingArea]
    stations: dict[str, ChargingStation]
    replay: FullReplay
    orders: list[Order] = field(default_factory=list)

    @property
    def controller(self) -> Any:
        return self.fleet.traffic_controller

    def order(self, origin: str, destination: str, *, at: float = 0.0) -> Order:
        """Open a transport request at the absolute time `at` of a pallet of `origin`, a source (of its first SKU), to
        `destination`."""
        made = Order(self.buffers[origin], self.buffers[destination], at)
        self.orders.append(made)

        def open_request() -> None:
            pallet = made.origin.available(made.origin.source[0])
            assert pallet is not None
            made.request = self.coordinator.request(pallet, made.destination)

        self.at(at, open_request)
        return made

    def at(self, time: float, action: Any) -> None:
        def later() -> Any:
            yield self.env.timeout(time - self.env.now)
            action()

        self.env.process(later())

    def events(self, *types: type, agv: str | None = None) -> list[Any]:
        return [e for e in self.replay.of(*types) if agv is None or getattr(e, "agv", None) == agv]

    def states(self, agv: str) -> list[tuple[float, str]]:
        return [(e.t, e.state) for e in self.events(AgvStateChanged, agv=agv)]

    def routed(self, agv: str) -> list[tuple[str, str, str]]:
        """``(reason, origin, destination)`` of each route of `agv`."""
        return [(e.reason, e.origin, e.destination) for e in self.events(AgvRouted, agv=agv)]


def mission_world(
    shape: Callable[[Environment], Declared],
    agvs: dict[str, str],
    *,
    sources: dict[str, str] | None = None,
    sinks: dict[str, str] | None = None,
    parking: dict[str, tuple[str, int]] | None = None,
    chargers: dict[str, tuple[str, int]] | None = None,
    reserve: bool = True,
    traffic: Callable[[Environment, Any], Any] | None = None,
    agv_type: AGVType | None = None,
    battery: dict[str, float] | None = None,
    controller_options: dict[str, Any] | None = None,
    controller_type: type[ReservationController] = ReservationController,
    router: Any = None,
    lookahead_margin: float = 0.0,
    rest: Any = None,
    charging: Any = None,
) -> MissionWorld:
    """An activated world with missions: a source buffer of ``SKU_A`` (capacity 4, pick time 1.0) for each entry of
    `sources` and a sink buffer (capacity 4, put time 1.0) for each entry of `sinks` (name to node id), as the
    warehouses of 0.18.0 had four slots and pick and put times of 1.0; parking areas and charging stations by name to
    ``(node id, size)``; one fleet with the AGVs under a coordinator that dispatches with ``NearestIdle`` and rests with
    `rest` (None: no rest slot, so a vehicle may stay on a service node, as 0.18.0's coordinator did when told not to
    clear service nodes) and charges with `charging`. `traffic` builds the traffic controller from the environment and
    the graph handle (default a `controller_type` with `controller_options`, or ``FreeFlowController`` without
    `reserve`). `battery` sets the level of some AGVs before the replay starts. `shape` declares the graph on the
    environment's layout; ``MissionWorld.nodes`` holds the canonical nodes of the resolved network."""
    env = Environment(debug=True)
    declared = shape(env)
    if traffic is not None:
        controller: Any = traffic(env, declared.graph)
    elif reserve:
        controller = controller_type(env=env, graph=declared.graph, **(controller_options or {}))
    else:
        controller = FreeFlowController()
    kind = agv_type or vehicle()
    vehicles = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=declared.ref(start)) for name, start in agvs.items()
    }
    buffers = {
        name: Buffer(env=env, name=name, node=declared.ref(node), capacity=4, source=[SKU_A], pick_time=1.0)
        for name, node in (sources or {}).items()
    }
    buffers.update(
        {
            name: Buffer(env=env, name=name, node=declared.ref(node), capacity=4, sink=True, put_time=1.0)
            for name, node in (sinks or {}).items()
        }
    )
    areas = {
        name: ParkingArea(env=env, name=name, node=declared.ref(node), capacity=size)
        for name, (node, size) in (parking or {}).items()
    }
    stations = {
        name: ChargingStation(env=env, name=name, node=declared.ref(node), n_slots=size)
        for name, (node, size) in (chargers or {}).items()
    }
    fleet = Fleet(
        env=env,
        graph=declared.graph,
        vehicles=list(vehicles.values()),
        parking_areas=list(areas.values()),
        charging_stations=list(stations.values()),
        traffic_controller=controller,
        router=router,
        lookahead_margin=lookahead_margin,
    )
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=rest, charging=charging)
    )
    for name, level in (battery or {}).items():
        battery_of = vehicles[name].battery
        assert battery_of is not None
        battery_of.level = level
    replay = FullReplay(env, from_snapshot=True)
    PalletInvariants(env)
    if isinstance(controller, ReservationController):
        TrafficInvariants(env, controller)
    env.activate()
    nodes = {node.id: node for node in declared.canonical_graph().nodes}
    return MissionWorld(env, fleet, coordinator, nodes, vehicles, buffers, areas, stations, replay)


def lane(env: Environment) -> Declared:
    """``S - M - D - FAR - END`` along a row with ``SIDE`` hanging off ``M``."""
    return build(
        env,
        [("S", 0, 0), ("M", 10, 0), ("D", 20, 0), ("SIDE", 10, 10), ("FAR", 35, 0), ("END", 50, 0)],
        [("S", "M"), ("M", "D"), ("M", "SIDE"), ("D", "FAR"), ("FAR", "END")],
    )


def _travel(m: MissionWorld, name: str, goal: str) -> Any:
    """A travel of `name` to `goal` by the fleet's travel executor, outside any mission."""
    agv = m.agvs[name]
    agv.transition_to(AGVState.UNLOADED_TRAVEL)
    yield from m.fleet.executor.travels.travel(agv, m.nodes[goal], loaded=False)
    agv.transition_to(AGVState.IDLE)


def chains(fleet: Fleet) -> dict[AGV, set[Node]]:
    """The nodes each vehicle made way from in its current chain of moves (``Coordinator._chains``: no public query
    exists)."""
    return cast(Coordinator, fleet._coordinator)._chains


def failure(m: MissionWorld) -> RunFailure:
    with pytest.raises(RunFailure) as caught:
        m.env.run()
    return caught.value


# --- make way ------------------------------------------------------------------------------------------------------


def test_an_idle_blocker_makes_way_and_goes_idle_again() -> None:
    w = world(t_layout, {"A": "C1", "B": "STORE_OUT"}, make_way=True)
    asked = Asked()
    cast(Coordinator, w.fleet._coordinator).controller = Controller(dispatch=asked)
    w.go("B", "LINE_IN")
    w.env.run()

    a = w.agvs["A"]
    routed = w.of(AgvRouted, agv="A")
    assert [(e.reason, e.origin, e.destination, e.nodes) for e in routed] == [
        ("make_way", "C1", "PARK", ("C1", "PARK"))
    ]
    assert [(e.t, e.state) for e in w.of(AgvStateChanged, agv="A")] == [(0, "UNLOADED_TRAVEL"), (_arrival(w), "IDLE")]
    assert (a.state, a.current_node) == (AGVState.IDLE, w.nodes["PARK"])
    assert w.outcomes == {"B": TravelOutcome.ARRIVED}
    # the round of A's arrival is the only one with A raised idle, and it sees A idle (the hooks of 0.18.0 are gone)
    assert asked.seen == [(_arrival(w), "A", AGVState.IDLE)]
    assert [e.reason for e in w.of(AgvRouted, agv="B")] == ["travel"]
    (started,) = w.of(TrafficWaitStarted)
    assert (started.agv, started.blockers) == ("B", ("A",))


def _arrival(w: Any) -> float:
    """The time A ends its 10 m move to PARK."""
    (ended,) = [e for e in w.of(AgvStateChanged, agv="A") if e.state == "IDLE"]
    return float(ended.t)


def test_make_way_refuses_what_cannot_move() -> None:
    w = world(t_layout, {"A": "C1", "B": "STORE_OUT"}, make_way=True)
    fleet, a, b, nodes = w.fleet, w.agvs["A"], w.agvs["B"], w.nodes
    b.transition_to(AGVState.UNLOADED_TRAVEL)
    assert fleet.make_way(b, nodes["C2"]) is False  # not idle
    assert fleet.make_way(a, nodes["C1"]) is False  # its own node
    assert fleet.make_way(a, concerned=(b,)) is True  # the standard search: C2 and PARK tie, C2 comes first
    assert a.state is AGVState.UNLOADED_TRAVEL  # out of IDLE before make_way returned
    assert fleet.make_way(a, nodes["C2"]) is False  # one move at a time
    assert fleet.make_way(a) is False
    w.env.run()
    assert [e.destination for e in w.of(AgvRouted, agv="A")] == ["C2"]


def test_make_way_without_a_target_leaves_the_agv_idle() -> None:
    w = world(lambda env: line(env, 2), {"A": "N0", "B": "N1"}, make_way=True)
    assert standard_target(w.fleet.executor, w.agvs["A"], idle=True) is None
    assert w.fleet.make_way(w.agvs["A"]) is False
    assert w.agvs["A"].state is AGVState.IDLE
    assert w.of(AgvStateChanged) == []


def test_make_way_takes_the_given_target() -> None:
    w = world(t_layout, {"A": "C1"}, make_way=True)
    assert w.fleet.make_way(w.agvs["A"], w.nodes["C2"]) is True
    w.env.run()
    assert w.agvs["A"].current_node is w.nodes["C2"]
    assert [(e.reason, e.destination) for e in w.of(AgvRouted)] == [("make_way", "C2")]


def test_a_make_way_move_that_fails_ends_idle_where_it_stands() -> None:
    """The move fails at once, its first claim given up (W42: a travel without a route is an error); A is idle where
    it stood, raised idle once."""
    asked = Asked()
    m = mission_world(t_layout, {"A": "C1"}, traffic=lambda env, graph: GivesUpFirst())
    m.coordinator.controller = Controller(dispatch=asked)
    assert m.fleet.make_way(m.agvs["A"], m.nodes["PARK"]) is True
    m.env.run()
    assert m.agvs["A"].state is AGVState.IDLE
    assert m.agvs["A"].current_node is m.nodes["C1"]
    assert [agv for _, agv, _ in asked.seen] == ["A"]


def test_agv_making_way_is_not_dispatched() -> None:
    m = mission_world(lane, {"A": "M"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"})
    a = m.agvs["A"]
    assert m.fleet.make_way(a, m.nodes["SIDE"]) is True
    order = m.order("WH-S", "WH-D")
    m.env.run(until=1.0)
    assert order.request is not None and order.request.open
    assert (order.mission, a.state) == (None, AGVState.UNLOADED_TRAVEL)
    m.env.run()
    assert order.concluded  # served when the move ended and the AGV was idle again
    mission = order.mission
    assert mission is not None and mission.started_at is not None and mission.started_at > 1.0
    states = [state for _, state in m.states("A")]
    assert states[:3] == ["UNLOADED_TRAVEL", "IDLE", "UNLOADED_TRAVEL"]


def test_an_agv_that_becomes_idle_on_a_blocking_node_makes_way() -> None:
    """A mission ends at M with B already waiting for it: the coordinator asks the idle AGV to make way."""
    m = mission_world(lane, {"A": "S", "B": "D"}, sources={"WH-S": "S"}, sinks={"WH-M": "M"})
    m.order("WH-S", "WH-M")  # A carries from S to M
    m.at(2.0, lambda: m.env.process(_travel(m, "B", "S")))  # B wants to pass through M to S
    m.env.run()
    a, b = m.agvs["A"], m.agvs["B"]
    assert b.current_node is m.nodes["S"]
    reasons = [reason for reason, _, _ in m.routed("A")]
    assert reasons[0] == "travel" and "make_way" in reasons
    assert a.state is AGVState.IDLE


@pytest.mark.parametrize("make_way", [True, False])
def test_an_agv_idle_on_a_roomy_exit_port_of_a_corridor_does_not_block_the_opposite_traffic(make_way: bool) -> None:
    """A leaves the corridor onto J2 (capacity 2) and idles there. A port of capacity above 1 keeps no exit record
    (spec §7.5): the corridor goes with A's last member, so B, coming from the other end, passes J2 and the corridor
    without waiting, and A is not asked to move."""
    w = world(
        lambda env: two_junction_corridor(env, capacities={"J2": 2}),
        {"A": "J1", "B": "x2"},
        make_way=make_way,
        derive_corridors=True,
    )
    nodes = w.nodes
    w.go("A", "J2")
    w.go("B", "x1", at=40.0)
    w.env.run()

    assert w.outcomes == {"A": TravelOutcome.ARRIVED, "B": TravelOutcome.ARRIVED}
    assert w.of(TrafficWaitStarted) == []
    assert (w.agvs["A"].current_node, w.agvs["B"].current_node) == (nodes["J2"], nodes["x1"])
    assert [e.reason for e in w.of(AgvRouted, agv="A")] == ["travel"]


# --- the controller guards its review -----------------------------------------------------------------------------


def test_a_review_stops_when_its_wait_ended() -> None:
    w = world(t_layout, {"A": "C1", "B": "STORE_OUT"})
    w.go("B", "LINE_IN")
    w.env.run(until=1.0)
    waiting = w.controller._pending[w.agvs["B"]]
    w.controller.withdraw(waiting.request)
    assert w.controller._pending == {}
    w.controller._review(waiting)  # a review of a wait that is gone changes nothing
    assert waiting.reviews == 0
    assert w.of(TrafficWaitEnded)[-1].reason == "interrupted"


def test_a_review_stops_when_making_way_ended_the_wait() -> None:
    """Making way at a review moves the blocker out of the way synchronously, so the claim is granted inside the
    review: the review must not go on to react, to schedule another review or to report the wait stuck."""
    w = world(t_layout, {"A": "C1", "B": "STORE_OUT"})
    controller, a, park = w.controller, w.agvs["A"], w.nodes["PARK"]
    w.go("B", "LINE_IN")
    w.env.run(until=1.0)
    waiting = controller._pending[w.agvs["B"]]

    def moved_at_once(agv: AGV, target: Node | None = None, *, concerned: Any = ()) -> bool:
        controller.place(agv, park)
        agv.current_node = park  # directly, as a fleet that moves its AGV in no time would
        controller.release(agv, [w.nodes["C1"]])
        return True

    w.fleet.__dict__["make_way"] = moved_at_once  # shadows the method of this instance
    w.env.run(until=31.0)  # the review is due at 30
    assert waiting.reviews == 1 and waiting.timer is None  # no further review was scheduled
    assert controller._pending == {} and w.of(TrafficWaitStuck) == []
    assert [e.reason for e in w.of(TrafficWaitEnded)] == ["granted"]
    w.env.run()
    assert w.outcomes == {"B": TravelOutcome.ARRIVED}
    assert a.current_node is park


# --- service nodes -------------------------------------------------------------------------------------------------


def test_service_nodes_are_the_bays_and_the_charger_nodes() -> None:
    m = mission_world(lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, chargers={"CS": ("SIDE", 1)})
    assert m.fleet.service_nodes == frozenset(m.nodes[name] for name in ("S", "D", "SIDE"))


def test_an_agv_leaves_the_delivery_bay_under_reservation() -> None:
    m = mission_world(lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, rest=StayInPlace())
    order = m.order("WH-S", "WH-D")
    m.env.run()
    a = m.agvs["A"]
    assert order.concluded
    # the cheapest node that is not a service node nor a branch root (M roots the dead ends of the lane)
    assert m.routed("A")[-1] == ("rest", "D", "FAR")
    assert (a.state, a.current_node) == (AGVState.IDLE, m.nodes["FAR"])
    assert m.states("A")[-2:][0][1] == "UNLOADED_TRAVEL"
    assert m.states("A")[-1][1] == "IDLE"


def test_the_rest_move_off_the_bay_is_decided_at_the_instant_of_the_delivery() -> None:
    """The idle hooks of 0.18.0 are gone (design §5.8): the rest slot decides the move off the bay in the round of the
    instant the mission concludes, and the vehicle is idle again, for good, on FAR."""
    m = mission_world(lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, rest=StayInPlace())
    m.order("WH-S", "WH-D")
    m.env.run()
    (concluded,) = m.events(MissionConcluded)
    (rest,) = [e for e in m.events(AgvRouted, agv="A") if e.reason == "rest"]
    assert (rest.t, rest.destination) == (concluded.t, "FAR")
    assert m.agvs["A"].current_node is m.nodes["FAR"] and m.states("A")[-1][1] == "IDLE"


def test_an_agv_stays_on_the_bay_under_free_flow() -> None:
    m = mission_world(lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, reserve=False, rest=StayInPlace())
    m.order("WH-S", "WH-D")
    m.env.run()
    assert m.agvs["A"].current_node is m.nodes["D"]
    assert [reason for reason, _, _ in m.routed("A")] == ["travel"]  # to D; it starts on the origin bay


def test_an_agv_stays_when_the_search_finds_no_node() -> None:
    m = mission_world(
        lambda env: line(env, 2), {"A": "N0"}, sources={"WH-0": "N0"}, sinks={"WH-1": "N1"}, rest=StayInPlace()
    )
    order = m.order("WH-0", "WH-1")
    m.env.run()
    assert order.concluded
    assert m.agvs["A"].current_node is m.nodes["N1"]  # the only other node is a bay too
    assert "rest" not in [reason for reason, _, _ in m.routed("A")]


def test_a_repositioning_target_prevents_clearing() -> None:
    slot = Always()
    m = mission_world(lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, rest=slot)
    slot.node = m.nodes["FAR"]
    m.order("WH-S", "WH-D")
    m.env.run()
    assert m.agvs["A"].current_node is m.nodes["FAR"]
    assert [reason for reason, _, _ in m.routed("A")] == ["travel", "rest"]  # to D, then to FAR


def test_a_rest_slot_that_leaves_the_agv_on_the_delivery_bay_fails_the_run() -> None:
    """No vehicle rests on a service node (design §5.4, W56): a rest slot that names the bay A stands on, from which
    the standard search finds a node, leaves it there, and the round fails the run."""
    slot = Always()
    m = mission_world(lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, rest=slot)
    slot.node = m.nodes["D"]
    m.order("WH-S", "WH-D")
    caught = failure(m)
    assert (caught.kind, caught.diagnosis.slot, caught.diagnosis.rule) == (
        "invalid_decision",
        "rest",
        "stay_on_service_node",
    )
    assert m.agvs["A"].current_node is m.nodes["D"]


def test_a_charged_agv_leaves_the_charger() -> None:
    m = mission_world(
        lane,
        {"A": "S"},
        sources={"WH-S": "S"},
        sinks={"WH-D": "D"},
        chargers={"CS": ("FAR", 1)},
        agv_type=vehicle(battery=100.0),
        battery={"A": 38.0},  # 18 left after the delivery: low, and enough to reach the charger
        rest=StayInPlace(),
        charging=ThresholdThenFull(),
    )
    a = m.agvs["A"]
    m.order("WH-S", "WH-D")
    m.env.run()
    assert len(m.events(ChargingStarted)) == 1
    assert m.routed("A")[-1] == ("rest", "FAR", "END")  # off the charger, to the nearest node that is no bay
    assert a.current_node is m.nodes["END"]


# --- parking -------------------------------------------------------------------------------------------------------


class StepAsideTo(StandardTrafficPolicy):
    """Steps a blocked AGV aside to `target` (None: the standard search) at once."""

    def __init__(self, target: Node | None) -> None:
        super().__init__()
        self.target = target

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Any:
        return (StepAside(self.target), KeepWaiting(None))


def parked(m: MissionWorld, area: str) -> list[str]:
    return list(m.areas[area].snapshot()["parked"])


def test_a_parking_node_gets_its_capacity_from_its_area() -> None:
    m = mission_world(t_layout, {"A": "C1"}, parking={"P": ("PARK", 2)})
    assert m.controller.network.capacity(m.nodes["PARK"]) == 2


def test_agvs_placed_on_a_parking_node_take_no_slot() -> None:
    m = mission_world(t_layout, {"A": "PARK", "B": "PARK"}, parking={"P": ("PARK", 2)})
    assert m.areas["P"].available == 2
    assert m.events(ParkingEntered) == []


def test_repositioning_reserves_the_place_at_the_decision_and_releases_it_at_departure() -> None:
    m = mission_world(
        lane,
        {"A": "S"},
        sources={"WH-S": "S"},
        sinks={"WH-D": "D"},
        parking={"P": ("FAR", 2)},
        rest=NearestParking(),
    )
    area = m.areas["P"]
    seen: list[tuple[float, int]] = []
    m.env.bus.subscribe(lambda e: seen.append((float(e.t), area.available)), (AgvRouted,))
    m.order("WH-S", "WH-D")
    m.env.run(until=60.0)
    a = m.agvs["A"]
    assert a.current_node is m.nodes["FAR"]
    (reserved,) = m.events(ParkingReserved)
    routed = [e for e in m.events(AgvRouted, agv="A")][-1]
    assert (reserved.agv, reserved.area) == ("A", "P")
    assert reserved.t == routed.t  # decided together with the route
    assert [available for t, available in seen if t == reserved.t] == [1]  # reserved before the first event of the move
    (entered,) = m.events(ParkingEntered)
    assert (entered.agv, entered.area) == ("A", "P") and entered.t > reserved.t  # taken on arrival
    assert parked(m, "P") == ["A"] and area.available == 1
    assert m.events(ParkingLeft) == []
    # the next departure from the parking node gives the place back
    m.order("WH-S", "WH-D", at=m.env.now)
    m.env.run(until=m.env.now + 1.0)
    (left,) = m.events(ParkingLeft)
    assert (left.agv, left.area) == ("A", "P")
    assert left.t == [e for e in m.events(AgvRouted, agv="A") if e.origin == "FAR"][0].t
    assert parked(m, "P") == [] and area.available == 2


def test_a_repositioning_travel_that_does_not_arrive_gives_the_slot_back() -> None:
    """The rest move to the parking area gives up at its first claim (W42: a travel without a route is an error) and
    ends on D, where it started: the place reserved at the decision is released (``stopped``)."""
    m = mission_world(
        lane,
        {"A": "S"},
        sources={"WH-S": "S"},
        sinks={"WH-D": "D"},
        parking={"P": ("FAR", 1)},
        traffic=lambda env, graph: GivesUpFirst(),
        rest=NearestParking(),
    )
    m.order("WH-S", "WH-D")
    m.env.run()
    (reserved,) = m.events(ParkingReserved)
    (released,) = m.events(ParkingReleased)
    assert (reserved.t, released.reason) == (released.t, "stopped")
    assert m.events(ParkingEntered) == []
    assert m.areas["P"].available == 1
    assert m.agvs["A"].current_node is m.nodes["D"]


def _interrupt_with_a_mission(m: MissionWorld, after: float) -> None:
    """When A's rest move to END has reserved its place, wait `after`, then assign A a new mission (W47): the move is
    interrupted where A can stop."""
    a = m.agvs["A"]

    def interrupt() -> Any:
        while not m.events(ParkingReserved):
            yield m.env.timeout(0.25)
        yield m.env.timeout(after)
        pallet = m.buffers["WH-S"].available(SKU_A)
        position = m.coordinator.view.first_free(m.buffers["WH-D"])
        assert pallet is not None and position is not None
        m.fleet.assign(pallet, position, a)

    m.env.process(interrupt())


@pytest.mark.parametrize(("interrupt_at", "kept"), [(0.5, False), (1.5, True)])
def test_an_interrupted_idle_move_gives_the_slot_back_even_if_it_ends_on_the_target(
    interrupt_at: float, kept: bool
) -> None:
    """With a rest-to-rest profile (no limits) the interrupt takes effect at the end of the arc: in the first arc (D to
    FAR) that is short of END, the parking node; in the second (FAR to END) the AGV comes to rest on the parking node.
    The interrupt is a mission assigned to A on its rest move (W47), which releases the reservation at once, so A
    keeps no place in either case. (A kinematic vehicle passes a node at speed: see the test below.)"""
    slot = Always()
    m = mission_world(
        lane,
        {"A": "S"},
        sources={"WH-S": "S"},
        sinks={"WH-D": "D"},
        parking={"P": ("END", 1)},
        agv_type=vehicle(profile=Plain()),
        rest=slot,
    )
    slot.node = m.nodes["END"]
    m.order("WH-S", "WH-D")
    _interrupt_with_a_mission(m, 12.0 if kept else 0.5)
    m.env.run()
    (released,) = m.events(ParkingReleased)
    assert (released.agv, released.reason) == ("A", "preempted")
    second = m.events(MissionStarted, agv="A")[1]
    (resumed,) = [e for e in m.events(AgvRouted, agv="A") if e.t == second.t]
    assert resumed.origin == ("END" if kept else "FAR")  # where the interrupted move came to rest


@pytest.mark.parametrize(("interrupt_after", "kept"), [(0.5, False), (12.0, True)])
def test_an_interrupted_idle_move_of_a_kinematic_vehicle_gives_the_slot_back_even_if_it_ends_on_the_target(
    interrupt_after: float, kept: bool
) -> None:
    """The parking node END lies beyond FAR and F2 (15 m, then 7.5 m each). Interrupted in the first arc, the vehicle
    passes FAR at speed and rests at F2, the first node a braking distance (1.40625 m) beyond it; interrupted in the
    second arc it passes F2 at speed and rests at END (spec §8.3). The interrupt is a mission assigned to A on its
    rest move (W47), which releases the reservation at once, also when A comes to rest on END. Where the move comes to
    rest, A holds that node only and has no pending claim (0.18.0's ``TestInterruptSafety``, at mission level)."""
    slot = Always()
    m = mission_world(
        lambda env: build(
            env,
            [
                ("S", 0, 0),
                ("M", 10, 0),
                ("D", 20, 0),
                ("SIDE", 10, 10),
                ("FAR", 35, 0),
                ("F2", 42.5, 0),
                ("END", 50, 0),
            ],
            [("S", "M"), ("M", "D"), ("M", "SIDE"), ("D", "FAR"), ("FAR", "F2"), ("F2", "END")],
        ),
        {"A": "S"},
        sources={"WH-S": "S"},
        sinks={"WH-D": "D"},
        parking={"P": ("END", 1)},
        rest=slot,
    )
    slot.node = m.nodes["END"]
    m.order("WH-S", "WH-D")
    _interrupt_with_a_mission(m, interrupt_after)
    traffic = m.fleet.traffic_controller
    assert isinstance(traffic, ReservationController)
    a, graph = m.agvs["A"], traffic.view.graph
    resources = {r for u in graph.nodes for v, _ in graph.outgoing(u) for r in traffic.view.resources(u, v)}
    at_rest: list[tuple[tuple[str, ...], int]] = []

    def holding(_: Any) -> None:
        held = tuple(getattr(r, "id", repr(r)) for r in traffic.ledger.held(a))
        at_rest.append((held, sum(traffic.view.pending(r) for r in resources)))

    m.env.bus.subscribe(holding, (AgvMoveInterrupted,))
    m.env.run()
    reserved = m.events(ParkingReserved)[0]
    (interrupted,) = [e for e in m.events(AgvMoveInterrupted) if e.t >= reserved.t]
    assert interrupted.node == ("END" if kept else "F2")
    assert at_rest == [((interrupted.node,), 0)]
    (released,) = m.events(ParkingReleased)
    assert (released.agv, released.reason) == ("A", "preempted")


def test_a_full_area_is_not_a_target() -> None:
    m = mission_world(
        lane,
        {"A": "S", "B": "SIDE"},
        sources={"WH-S": "S"},
        sinks={"WH-D": "D"},
        parking={"P": ("FAR", 1)},
        rest=StayInPlace(),
    )
    m.areas["P"].reserve(m.agvs["B"])  # B holds the only place
    assert m.areas["P"].available == 0
    order = m.order("WH-S", "WH-D")
    m.env.run()
    assert order.concluded
    assert [e.agv for e in m.events(ParkingReserved)] == ["B"]  # A took none
    assert m.routed("A")[-1] == ("rest", "D", "END")  # a full area is no target: A goes to the next node
    assert m.fleet.make_way(m.agvs["A"], m.nodes["FAR"]) is False
    assert standard_target(m.fleet.executor, m.agvs["A"], idle=True) is not m.nodes["FAR"]
    with pytest.raises(InvalidDecision, match="no place available"):  # a slot that names it is refused
        m.fleet.send(m.agvs["A"], m.nodes["FAR"], "rest")


class Via(ShortestDistanceRouter):
    """The shortest-distance router, except for the routes named in `fixed` by ``(origin id, destination id)``; the
    node ids of a fixed route are looked up in the view's graph."""

    def __init__(self, fixed: dict[tuple[str, str], tuple[str, ...]]) -> None:
        super().__init__()
        self.fixed = fixed

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        names = self.fixed.get((request.origin.id, request.destination.id))
        if names is None:
            return super().route(request, view)
        nodes = {node.id: node for node in view.graph.nodes}
        path = tuple(nodes[name] for name in names)
        return Route(path, view.graph.path_length(path))


def test_a_step_aside_through_the_goal_keeps_the_parking_slot_of_the_goal() -> None:
    """A rests from S to the parking node G, with a place reserved, as the rest slots send it. X, serving on X1, blocks
    the way; A is sent aside to T along S, Y, G, T, departs from G (the host is told, as for every node a vehicle
    leaves), comes back to G and arrives: the place is still its own (spec §7.10)."""
    policy = StepAsideTo(None)
    m = mission_world(
        lambda env: build(
            env,
            [("S", 0, 0), ("X1", 10, 0), ("G", 20, 0), ("Y", 10, -10), ("T", 30, 0)],
            [("S", "X1"), ("X1", "G"), ("S", "Y"), ("Y", "G"), ("G", "T")],
        ),
        {"A": "S", "X": "X1"},
        parking={"P": ("G", 1)},
        router=Via({("S", "T"): ("S", "Y", "G", "T")}),
        controller_options={"policy": policy, "derive_corridors": False},
    )
    nodes = m.nodes
    policy.target = nodes["T"]
    a = m.agvs["A"]
    fleet = m.fleet
    m.agvs["X"].transition_to(AGVState.SERVICE)
    departures: list[str] = []
    departed = fleet.executor.departed

    def recording(agv: AGV, node: Node) -> None:
        departures.append(node.id)
        departed(agv, node)

    fleet.executor.departed = recording  # type: ignore[method-assign]
    fleet.send(a, m.areas["P"], "rest")
    m.env.run()
    assert departures == ["S", "Y", "G", "T"]
    assert not fleet.busy(a)
    assert [(reason, origin, destination) for reason, origin, destination in m.routed("A")] == [
        ("rest", "S", "G"),
        ("step_aside", "S", "T"),
        ("travel", "T", "G"),  # the way back after a step aside is routed with reason travel, as in 0.18.0
    ]
    assert a.current_node is nodes["G"]
    assert parked(m, "P") == ["A"] and m.areas["P"].available == 0
    assert m.events(ParkingLeft) == []


def test_an_area_of_two_never_lists_three_agvs() -> None:
    m = mission_world(
        lane,
        {"A": "S", "B": "S", "C": "S"},
        sources={"WH-S": "S"},
        sinks={"WH-D": "D"},
        parking={"P": ("FAR", 2)},
        rest=NearestParking(),
        controller_options={"node_capacity": 3},
    )
    listed: list[int] = []
    m.env.bus.subscribe(lambda e: listed.append(len(parked(m, "P"))), (ParkingEntered, ParkingLeft))
    for _ in range(3):
        m.order("WH-S", "WH-D")
    m.env.run()
    assert all(order.concluded for order in m.orders)
    assert max(listed) == 2
    assert len(parked(m, "P")) == 2
    elsewhere = [agv for agv in m.agvs.values() if agv.current_node is not m.nodes["FAR"]]
    assert len(elsewhere) == 1


def test_clearing_takes_a_parking_slot() -> None:
    m = mission_world(
        lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, parking={"P": ("FAR", 1)}, rest=StayInPlace()
    )
    m.order("WH-S", "WH-D")
    m.env.run()
    assert m.routed("A")[-1] == ("rest", "D", "FAR")  # the parking node comes first, though M is nearer
    (entered,) = m.events(ParkingEntered)
    assert entered.agv == "A" and m.areas["P"].available == 0


def test_make_way_takes_a_parking_slot_and_gives_it_back_when_it_does_not_arrive() -> None:
    m = mission_world(t_layout, {"A": "C1"}, parking={"P": ("PARK", 1)}, traffic=lambda env, graph: GivesUpFirst())
    assert m.fleet.make_way(m.agvs["A"], m.nodes["PARK"]) is True  # the move gives up at its first claim
    assert m.areas["P"].available == 0  # reserved at the decision, before the move runs
    m.env.run()
    assert m.areas["P"].available == 1
    assert [e.type_name for e in m.events(ParkingReserved, ParkingReleased)] == ["parking.reserved", "parking.released"]


def test_a_parked_agv_that_makes_way_departs_from_its_slot() -> None:
    m = mission_world(t_layout, {"A": "C1"}, parking={"P": ("PARK", 1)})
    assert m.fleet.make_way(m.agvs["A"], m.nodes["PARK"]) is True
    m.env.run()
    assert parked(m, "P") == ["A"]
    assert m.fleet.make_way(m.agvs["A"], m.nodes["C2"]) is True
    m.env.run()
    assert parked(m, "P") == []
    assert m.areas["P"].available == 1


def test_standard_target_for_an_idle_agv_prefers_the_cheapest_parking_area_with_a_free_slot() -> None:
    m = mission_world(
        lambda env: build(
            env,
            [("O", 0, 0), ("N", 10, 0), ("P1", 20, 0), ("P2", 30, 0), ("P3", 40, 0), ("SB", 0, 10)],
            [("O", "N"), ("N", "P1"), ("P1", "P2"), ("P2", "P3"), ("O", "SB")],
        ),
        {"A": "O", "X": "P1"},
        sinks={"WH": "SB"},
        parking={"A1": ("P1", 1), "A2": ("P2", 1), "A3": ("P3", 1)},
    )
    nodes = m.nodes
    agv = m.agvs["A"]
    assert standard_target(m.fleet.executor, agv) is nodes["N"]  # the generic search takes the nearest node
    assert (
        standard_target(m.fleet.executor, agv, idle=True) is nodes["P2"]
    )  # P1 is nearer, but X took no place: P2 is the cheapest with one
    m.areas["A1"].reserve(m.agvs["X"])
    assert standard_target(m.fleet.executor, agv, idle=True) is nodes["P2"]
    m.areas["A2"].reserve(agv)
    assert standard_target(m.fleet.executor, m.agvs["X"], idle=True) is nodes["P3"]
    assert standard_target(m.fleet.executor, agv, idle=True) is nodes["P3"]


def test_standard_target_for_an_idle_agv_avoids_service_nodes_without_parking() -> None:
    m = mission_world(lane, {"A": "M"}, sinks={"WH-S": "S", "WH-D": "D"})
    agv = m.agvs["A"]
    assert standard_target(m.fleet.executor, agv) is m.nodes["D"]  # the generic search takes the first of the nearest
    assert standard_target(m.fleet.executor, agv, idle=True) is m.nodes["SIDE"]  # S and D are bays


def test_standard_target_for_an_idle_agv_skips_the_node_of_a_full_area() -> None:
    m = mission_world(lane, {"A": "M", "B": "S"}, parking={"P": ("SIDE", 1)})
    m.areas["P"].reserve(m.agvs["B"])
    assert standard_target(m.fleet.executor, m.agvs["A"], idle=True) is m.nodes["D"]


def ring_with_a_tail(env: Environment) -> Declared:
    """The ring ``A0, B0, C0, D0`` with the dead end ``T1, T2`` rooted at ``B0``."""
    return build(
        env,
        [("A0", 0, 0), ("B0", 10, 0), ("C0", 10, 10), ("D0", 0, 10), ("T1", 20, 0), ("T2", 30, 0)],
        [("A0", "B0"), ("B0", "C0"), ("C0", "D0"), ("D0", "A0"), ("B0", "T1"), ("T1", "T2")],
    )


@pytest.mark.parametrize(
    ("others", "parking", "expected"),
    [
        ({"C": "C0"}, None, "D0"),  # B0, as near and first by id, roots the dead end
        ({"C": "C0", "D": "D0"}, None, "T1"),  # members of the branch stay valid
        ({"C": "C0"}, ("B0", 1), "B0"),  # a parking node on the root is taken
    ],
    ids=["root", "member", "parking-root"],
)
def test_standard_target_for_an_idle_agv_skips_a_branch_root_unless_it_is_a_parking_node(
    others: dict[str, str], parking: tuple[str, int] | None, expected: str
) -> None:
    """spec §7.9: an idle AGV does not rest on the root of a dead-end branch unless on a parking node; members of the
    branch are valid targets."""
    m = mission_world(ring_with_a_tail, {"A": "A0", **others}, parking={"P": parking} if parking else None)
    nodes = m.nodes
    agv = m.agvs["A"]
    assert (
        standard_target(m.fleet.executor, agv) is nodes["B0"]
    )  # the generic search takes the nearest node, root or not
    assert standard_target(m.fleet.executor, agv, idle=True) is nodes[expected]


# --- the make-way fallback (spec §7.9) ----------------------------------------------------------------------------


def charger_fork(env: Environment) -> Declared:
    """``P - X - Q`` along a row with ``CH`` hanging off ``X``."""
    return build(env, [("P", 0, 0), ("X", 10, 0), ("Q", 20, 0), ("CH", 10, 10)], [("P", "X"), ("X", "Q"), ("X", "CH")])


def pending_claim(m: MissionWorld, agv: str, *route: str) -> Any:
    """Request the first claim of `route` for `agv`, with hooks that report that route."""
    nodes = tuple(m.nodes[name] for name in route)
    vehicle = m.agvs[agv]
    return m.controller.request(vehicle, m.controller.next_claim(vehicle, nodes, 0), fake_hooks(nodes))


@pytest.mark.parametrize(("slots", "expected"), [(2, "CH"), (1, None)])
def test_make_way_falls_back_to_a_charging_node_with_room(slots: int, expected: str | None) -> None:
    """Idle A on X blocks B's claim from P. Q is a bay, P is taken and the charger node CH is a service node: the
    search finds nothing, and the fallback takes CH when it has two slots, not when it has one."""
    m = mission_world(
        charger_fork,
        {"A": "X", "B": "P"},
        sinks={"WQ": "Q"},
        chargers={"CS": ("CH", slots)},
        controller_options={"hold_back_dead_ends": False},
    )
    request = pending_claim(m, "B", "P", "X", "Q")
    a, b = m.agvs["A"], m.agvs["B"]
    assert standard_target(m.fleet.executor, a, concerned=(b,), idle=True, purpose="make_way") is None
    assert m.fleet.make_way(a, concerned=(b,)) is (expected is not None)
    m.env.run()
    if expected is None:
        assert a.current_node is m.nodes["X"] and not m.events(AgvRouted) and not request.granted
    else:
        assert m.routed("A") == [("make_way", "X", "CH")]
        assert a.current_node is m.nodes["CH"] and request.granted


@pytest.mark.parametrize(("capacity", "expected"), [(2, "R"), (1, None)])
def test_make_way_falls_back_to_a_root_with_room(capacity: int, expected: str | None) -> None:
    """Idle A on X blocks B's dead-end claim from P to Q. R is the root of the bays L1 and L2: the fallback takes it
    when its capacity is above 1."""
    m = mission_world(
        lambda env: build(
            env,
            [("P", 0, 0), ("X", 10, 0), ("Q", 20, 0), ("R", 10, 10), ("L1", 0, 20), ("L2", 20, 20)],
            [("P", "X"), ("X", "Q"), ("X", "R"), ("R", "L1"), ("R", "L2")],
            capacities={"R": capacity},
        ),
        {"A": "X", "B": "P"},
        sinks={"W1": "L1", "W2": "L2"},
    )
    nodes = m.nodes
    pending_claim(m, "B", "P", "X", "Q")
    a, b = m.agvs["A"], m.agvs["B"]
    assert m.controller.view.branch_root(nodes["R"])
    assert standard_target(m.fleet.executor, a, concerned=(b,), idle=True, purpose="make_way") is None
    assert m.fleet.make_way(a, concerned=(b,)) is (expected is not None)
    m.env.run()
    assert a.current_node is nodes[expected or "X"]


@pytest.mark.parametrize(("goal", "expected"), [("Q", "CH"), ("CH", None)])
def test_make_way_does_not_fall_back_to_a_node_whose_last_slot_a_concerned_agv_needs(
    goal: str, expected: str | None
) -> None:
    """C rests on the two-slot charger node CH. When B's route leads to CH, the slot left there is B's, so A does not
    take it; when B goes to Q, A does."""
    m = mission_world(
        charger_fork,
        {"A": "X", "B": "P", "C": "CH"},
        sinks={"WQ": "Q"},
        chargers={"CS": ("CH", 2)},
        controller_options={"hold_back_dead_ends": False},
    )
    pending_claim(m, "B", "P", "X", goal)
    a, b = m.agvs["A"], m.agvs["B"]
    assert m.fleet.make_way(a, concerned=(b,)) is (expected is not None)
    m.env.run()
    assert a.current_node is m.nodes[expected or "X"]


def bay_line(env: Environment, **network: Any) -> Declared:
    """``W - X - CH - Y - BAY`` along a row: two bays at the ends; CH is the root of the dead end ``Y, BAY``."""
    return build(
        env,
        [("W", 0, 0), ("X", 10, 0), ("CH", 20, 0), ("Y", 30, 0), ("BAY", 40, 0)],
        [("W", "X"), ("X", "CH"), ("CH", "Y"), ("Y", "BAY")],
        **network,
    )


@pytest.mark.parametrize("zone", [False, True])
def test_the_fallback_may_arrive_over_a_segment_a_pending_claim_names(zone: bool) -> None:
    """Idle A on BAY blocks B's dead-end claim ``X -> BAY``, which names ``CH~Y``, the last segment of A's way to the
    two-slot charger node CH. The fallback takes CH all the same (A comes to rest there and its trail clears), unless a
    zone on that last leg is named too: a zone or corridor of the last leg still rules a node out."""
    network: dict[str, Any] = {"zones": {"z": {"members": [("CH", "Y")]}}} if zone else {}
    m = mission_world(
        lambda env: bay_line(env, **network),
        {"A": "BAY", "B": "X"},
        sinks={"WW": "W", "WB": "BAY"},
        chargers={"CS": ("CH", 2)},
    )
    nodes = m.nodes
    request = pending_claim(m, "B", "X", "CH", "Y", "BAY")
    a, b = m.agvs["A"], m.agvs["B"]
    assert m.controller.view.pending(m.controller.network.segment(nodes["CH"], nodes["Y"])) == 1
    assert standard_target(m.fleet.executor, a, concerned=(b,), idle=True, purpose="make_way") is None
    assert m.fleet.make_way(a, concerned=(b,)) is not zone
    m.env.run()
    if zone:
        assert a.current_node is nodes["BAY"] and not request.granted
    else:
        assert m.routed("A") == [("make_way", "BAY", "CH")]
        assert a.current_node is nodes["CH"] and request.granted


def test_the_strict_search_still_refuses_a_last_segment_a_pending_claim_names() -> None:
    """CH is a parking node with two slots, a place the strict search may take; the last segment of the way there is
    named by B's pending claim, so the strict search refuses it, and the fallback, which looks only at service nodes and
    roots, does not take it either."""
    m = mission_world(bay_line, {"A": "BAY", "B": "X"}, sinks={"WW": "W", "WB": "BAY"}, parking={"PA": ("CH", 2)})
    pending_claim(m, "B", "X", "CH", "Y", "BAY")
    a, b = m.agvs["A"], m.agvs["B"]
    assert standard_target(m.fleet.executor, a, concerned=(b,), idle=True, purpose="make_way") is None
    assert standard_target(m.fleet.executor, a, concerned=(b,), idle=True, purpose="make_way", roomy=True) is None
    assert m.fleet.make_way(a, concerned=(b,)) is False


def test_clearing_a_service_node_has_no_fallback() -> None:
    """After its delivery A stands on the bay Q. The bay P, the root X and the charger node CH are not places to idle,
    so A stays on Q: the roomy charger node is a fallback of make-way moves only."""
    m = mission_world(
        charger_fork,
        {"A": "P"},
        sources={"WP": "P"},
        sinks={"WQ": "Q"},
        chargers={"CS": ("CH", 2)},
        rest=StayInPlace(),
    )
    order = m.order("WP", "WQ")
    m.env.run()
    a = m.agvs["A"]
    assert order.concluded
    assert (a.state, a.current_node) == (AGVState.IDLE, m.nodes["Q"])
    assert [reason for reason, _, _ in m.routed("A")] == ["travel"]
    assert standard_target(m.fleet.executor, a, idle=True, purpose="rest") is None
    assert standard_target(m.fleet.executor, a, idle=True, purpose="rest", roomy=True) is m.nodes["CH"]


# --- passing a full charging node -------------------------------------------------------------------------------


def bypass_layout(env: Environment, *, bypass: bool) -> Declared:
    """``A - C - B`` along a row with the charger on ``C``, and with `bypass` also ``A - D - B`` around it."""
    points = [("A", 0, 0), ("C", 10, 0), ("B", 20, 0), ("D", 10, 3)]
    links = [("A", "C"), ("C", "B")] + ([("A", "D"), ("D", "B")] if bypass else [])
    if not bypass:
        points = points[:3]
    return build(env, points, links)


@pytest.mark.parametrize(("bypass", "level"), [(False, 80.0), (False, 5.0), (True, 5.0)])
def test_transit_through_full_charging_node(bypass: bool, level: float) -> None:
    """X charges on C (one slot) for 100 - `level` seconds. P, travelling from A to B through C, waits while the slot
    is busy. At its review, at 30, it reroutes when a route around exists. Without one it is reported stuck, at the
    instant X has finished charging and sits idle where it cannot make way, whether that is before or after the
    review."""
    m = mission_world(
        lambda env: bypass_layout(env, bypass=bypass),
        {"X": "C", "P": "A"},
        chargers={"CS": ("C", 1)},
        agv_type=vehicle(battery=100.0),
        battery={"X": level},
    )
    x, p = m.agvs["X"], m.agvs["P"]
    station = m.stations["CS"]

    m.fleet.charge(x, station)  # on its node: no travel; idle at its end, which the round tells the controller
    m.at(1.0, lambda: m.env.process(_travel(m, "P", "B")))
    m.env.run(until=10.0)
    # the slot is busy: P waits, X is not asked to move, nobody is stuck
    (started,) = m.events(TrafficWaitStarted, agv="P")
    assert (started.blockers, started.t) == (("X",), 1.0)
    assert x.state is AGVState.CHARGING
    assert m.events(TrafficWaitStuck) == [] and m.events(AgvRouted, agv="X") == []
    m.env.run(until=29.0)
    assert (x.state is AGVState.CHARGING) is (level == 5.0)  # the long charge is still going at 29
    m.env.run()
    reasons = [e.reason for e in m.events(AgvRouted, agv="P")]
    stuck = m.events(TrafficWaitStuck)
    if bypass:
        assert reasons == ["travel", "blocked"]  # rerouted around the full node at the review, X still charging
        assert p.current_node is m.nodes["B"]
        assert stuck == []
    else:
        assert reasons == ["travel"]
        assert p.current_node is m.nodes["A"]  # no route around and X cannot move: P keeps waiting
        idle_at = [e.t for e in m.events(AgvStateChanged, agv="X") if e.state == "IDLE"]
        assert [(e.t, e.agv) for e in stuck] == [(idle_at[0], "P")]  # reported once, when X became idle
        assert x.state is AGVState.IDLE and x.current_node is m.nodes["C"]
        assert m.events(AgvRouted, agv="X") == []  # X found no node to go to


# --- fix round 1 ---------------------------------------------------------------------------------------------------


def fork(env: Environment) -> Declared:
    """``B0 - S - M - D`` along a row with the leaf ``SL`` off ``S``."""
    return build(
        env,
        [("B0", -10, 0), ("S", 0, 0), ("M", 10, 0), ("D", 20, 0), ("SL", 0, 10)],
        [("B0", "S"), ("S", "M"), ("M", "D"), ("S", "SL")],
    )


def idle_times(m: Any, agv: str) -> list[float]:
    return [float(e.t) for e in m.events(AgvStateChanged, agv=agv) if e.state == "IDLE"]


def make_way_times(m: Any, agv: str) -> list[float]:
    return [float(e.t) for e in m.events(AgvRouted, agv=agv) if e.reason == "make_way"]


# Finding 1: the idle search does not land where another wait needs room


def twin_roots(env: Environment) -> Declared:
    """Two roots ``R1``, ``R2`` joined by an arc, each with a waiting AGV on one side and a dead-end branch on the other
    whose leaf holds an AGV that serves."""
    return build(
        env,
        [
            ("w1", -10, 0),
            ("R1", 0, 0),
            ("n1", 10, 0),
            ("d1", 20, 0),
            ("w2", -10, 20),
            ("R2", 0, 20),
            ("n2", 10, 20),
            ("d2", 20, 20),
        ],
        [("w1", "R1"), ("R1", "n1"), ("n1", "d1"), ("w2", "R2"), ("R2", "n2"), ("n2", "d2"), ("R1", "R2")],
    )


def test_an_idle_agv_is_not_shuttled_between_two_waits() -> None:
    w = world(
        twin_roots, {"A": "R1", "W1": "w1", "W2": "w2", "S1": "d1", "S2": "d2"}, make_way=True, derive_corridors=False
    )
    for name in ("S1", "S2"):
        w.agvs[name].transition_to(AGVState.SERVICE)
    w.go("W1", "d1")
    w.go("W2", "d2")
    w.env.run()  # returns: nothing keeps the simulation going
    a = w.agvs["A"]
    # W1's wait opens before W2 has asked, so A may make one move, to R2. There W2's claim names the node it stands on
    # and R1 is named by W1's: it finds nothing, stays, and is not sent back (before the fix: 101 moves).
    assert len(w.of(AgvRouted, agv="A")) <= 1
    assert a.state is AGVState.IDLE
    assert w.of(TrafficWaitStuck) == []  # the leaves are held by AGVs that serve: not at rest


def test_an_idle_agv_is_not_shuttled_between_two_zones() -> None:
    """The reviewer's shuttle: the line ``P1, A1, A, B, B1, P2`` with the zones ``{A1, A}`` and ``{B, B1}`` of capacity
    2, AGVs serving on A1 and B1, X idle on A, and W1, W2 travelling to A1 and B1. Each arrival of X fills the zone a
    waiter needs; the claims name the zone, not the node X would land on (before the fix: 101 make-way moves until the
    battery was empty)."""
    zones = {"Z1": {"members": ["A1", "A"], "capacity": 2}, "Z2": {"members": ["B", "B1"], "capacity": 2}}
    w = world(
        lambda env: build(
            env,
            [("P1", 0, 0), ("A1", 10, 0), ("A", 20, 0), ("B", 30, 0), ("B1", 40, 0), ("P2", 50, 0)],
            [("P1", "A1"), ("A1", "A"), ("A", "B"), ("B", "B1"), ("B1", "P2")],
            zones=zones,
        ),
        {"X": "A", "S1": "A1", "S2": "B1", "W1": "P1", "W2": "P2"},
        make_way=True,
        derive_corridors=False,
        hold_back_dead_ends=False,
    )
    for name in ("S1", "S2"):
        w.agvs[name].transition_to(AGVState.SERVICE)
    w.go("W1", "A1")
    w.go("W2", "B1")
    w.env.run()  # returns
    x = w.agvs["X"]
    assert len(w.of(AgvRouted, agv="X")) <= 1
    assert x.state is AGVState.IDLE
    assert w.env.peek() == float("inf")
    assert w.of(TrafficWaitStuck) == []  # A1 and B1 are held by AGVs that serve: not at rest
    assert not w.outcomes  # both waits stand


def test_an_agv_does_not_make_way_back_within_a_chain_of_moves_until_its_next_mission() -> None:
    """spec §7.10: X made way from A to B, where it blocks W2's wait: the chain goes on, and a move back to A is
    refused although A is free and reachable. A mission ends the chain."""
    zones = {"Z1": {"members": ["A1", "A"], "capacity": 2}, "Z2": {"members": ["B", "B1"], "capacity": 2}}
    m = mission_world(
        lambda env: build(
            env,
            [("P1", 0, 0), ("A1", 10, 0), ("A", 20, 0), ("B", 30, 0), ("B1", 40, 0), ("P2", 50, 0)],
            [("P1", "A1"), ("A1", "A"), ("A", "B"), ("B", "B1"), ("B1", "P2")],
            zones=zones,
        ),
        {"X": "A", "S1": "A1", "S2": "B1", "W1": "P1", "W2": "P2"},
        sources={"WP1": "P1"},
        sinks={"WP2": "P2"},
        controller_options={"derive_corridors": False, "hold_back_dead_ends": False},
    )
    nodes = m.nodes
    x = m.agvs["X"]
    for name in ("S1", "S2"):
        m.agvs[name].transition_to(AGVState.SERVICE)
    m.env.process(_travel(m, "W1", "A1"))
    m.env.process(_travel(m, "W2", "B1"))
    m.env.run()
    assert m.routed("X") == [("make_way", "A", "B")]
    assert m.controller.view.waiting_on(x) == (m.agvs["W2"],)
    assert m.fleet.make_way(x, nodes["A"]) is False  # A made way from A in this chain
    # X is given the next request through the round, where its mission starts: the chain ends
    m.coordinator.controller = Controller(dispatch=AssignTo(x))
    m.order("WP1", "WP2", at=m.env.now)
    m.env.run(until=m.env.now + 1.0)
    assert x.state is AGVState.UNLOADED_TRAVEL
    assert x not in chains(m.fleet)


def test_a_chain_of_make_way_moves_ends_where_the_agv_blocks_no_wait() -> None:
    """spec §7.10: A made way from M to SIDE and blocks no wait there; the chain ends, and M is a target again."""
    m = mission_world(lane, {"A": "M"})
    a = m.agvs["A"]
    assert m.fleet.make_way(a, m.nodes["SIDE"]) is True
    m.env.run()
    assert a.current_node is m.nodes["SIDE"]
    assert m.fleet.make_way(a, m.nodes["M"]) is True
    m.env.run()
    assert a.current_node is m.nodes["M"]
    assert m.fleet.make_way(a, m.nodes["SIDE"]) is True  # a new chain: a move from M is allowed again
    m.env.run()
    assert a.current_node is m.nodes["SIDE"]


def test_a_chain_of_make_way_moves_cut_short_by_giving_up_ends() -> None:
    """spec §7.10, §8.4: the reduced stress seed 2241 of part B (a comb of 2 m arcs, vehicles 8 m long, a profile
    without limits). A1 waits at N1 for N2, A3 (making way) waits at N4 for N3, and A2, idle and without an order,
    stands between them. Each make-way move of A2 goes one arc towards the bay behind the other group, stops in a
    deadlock and gives up, which a travel without an order always does: A2 is idle again on a node it made way from.
    It is not asked to start another move from there in the same chain, so the moves are bounded, both waits are
    reported stuck behind A2, and the run returns."""
    w = world(
        lambda env: build(
            env,
            [(f"N{i}", 2 * i, 0) for i in range(6)] + [(f"B{i}", 2 * i, 2) for i in range(6)],
            [(f"N{i}", f"N{i + 1}") for i in range(5)] + [(f"N{i}", f"B{i}") for i in range(6)],
        ),
        {"A1": "B0", "A2": "B2", "A3": "B5"},
        make_way=True,
        agv_type=vehicle(length=8.0, profile=Plain(), battery=1e6),
    )
    nodes = w.nodes
    fleet = w.fleet

    def travel(name: str, goal: str) -> Any:  # as the stress ran it: idle and told the controller afterwards
        agv = w.agvs[name]
        agv.transition_to(AGVState.UNLOADED_TRAVEL)
        yield from fleet.executor.travels.travel(agv, nodes[goal], loaded=False)
        agv.transition_to(AGVState.IDLE)
        fleet.traffic_controller.idle(agv)

    w.env.process(travel("A1", "N5"))
    w.env.process(travel("A2", "B5"))
    w.env.run()  # returns: before the rule the moves went on, one per second, for ever
    assert w.env.now == 68.0
    moves = [(e.agv, e.origin, e.destination) for e in w.of(AgvRouted) if e.reason == "make_way"]
    assert len(moves) == 4
    assert [(e.agv, dict(e.blockers)) for e in w.of(TrafficWaitStuck)] == [
        ("A3", {"A2": "IDLE"}),
        ("A1", {"A2": "IDLE"}),
    ]
    a2 = w.agvs["A2"]
    assert a2.state is AGVState.IDLE and a2.current_node in chains(fleet)[a2]
    assert fleet.make_way(a2) is False  # the chain has come back to a node it left


def test_a_spare_agv_keeps_making_way_on_a_ring() -> None:
    """The reviewer's spare AGV: a ring of six nodes with three bays, one AGV of one fleet carrying 60 transfers and an
    idle AGV of a second fleet under the same coordinator and controller, which makes way again and again. Each chain
    ends where it blocks no wait, so it is never left without a target: every request's mission concludes and no stuck
    wait is open at the end. The spare's type is compatible with no pallet, so the requests go to the working fleet,
    as 0.18.0's orders went to the fleet they were submitted to."""
    import random

    env = Environment(debug=True)
    declared = build(
        env,
        [("r0", 0, 0), ("r1", 10, 0), ("r2", 20, 0), ("r3", 20, 10), ("r4", 10, 10), ("r5", 0, 10)]
        + [("L", -10, 0), ("R", 30, 0), ("T", 10, 20)],
        [("r0", "r1"), ("r1", "r2"), ("r2", "r3"), ("r3", "r4"), ("r4", "r5"), ("r5", "r0")]
        + [("L", "r0"), ("R", "r2"), ("T", "r4")],
    )
    controller = ReservationController(env=env, graph=declared.graph)
    kind = vehicle(length=0.0, battery=1e9)
    bays = ["L", "R", "T"]
    sources = {
        bay: Buffer(env=env, name=f"WH-{bay}-OUT", node=declared.ref(bay), capacity=60, source=[SKU_A], pick_time=1.0)
        for bay in bays
    }
    sinks = {
        bay: Buffer(env=env, name=f"WH-{bay}-IN", node=declared.ref(bay), capacity=2, sink=True, put_time=1.0)
        for bay in bays
    }
    working = Fleet(
        env=env,
        graph=declared.graph,
        vehicles=[AGV(env=env, agv_type=kind, agv_id="A", initial_node=declared.ref("L"))],
        traffic_controller=controller,
        name="working",
    )
    spare_kind = dataclasses.replace(kind, compatible=lambda item: False)
    spare = Fleet(
        env=env,
        graph=declared.graph,
        vehicles=[AGV(env=env, agv_type=spare_kind, agv_id="I", initial_node=declared.ref("r1"))],
        traffic_controller=controller,
        name="spare",
    )
    coordinator = Coordinator(
        env=env, fleets=[working, spare], controller=Controller(dispatch=NearestIdle(), rest=StayInPlace())
    )
    replay = FullReplay(env, from_snapshot=True)
    invariants = TrafficInvariants(env, controller)
    PalletInvariants(env)
    rng = random.Random(0)
    requests = []
    for _ in range(60):
        origin, destination = rng.sample(bays, 2)
        pallet = sources[origin].available(SKU_A)
        assert pallet is not None
        requests.append(coordinator.request(pallet, sinks[destination]))
    env.run()
    assert invariants.checked > 0
    assert coordinator.requests == ()
    concluded = [
        request.mission is not None and request.mission.state is MissionState.CONCLUDED for request in requests
    ]
    assert concluded == [True] * 60
    assert {request.mission.agv.id for request in requests if request.mission is not None} == {"A"}
    assert len([e for e in replay.of(AgvRouted) if e.agv == "I" and e.reason == "make_way"]) > 5
    events = replay.events
    for index, stuck in enumerate(events):
        if isinstance(stuck, TrafficWaitStuck):
            assert any(isinstance(e, TrafficWaitEnded) and e.agv == stuck.agv for e in events[index:]), stuck
    assert spare.vehicles[0].state is AGVState.IDLE


@pytest.mark.parametrize(("capacity", "expected"), [(2, "X"), (1, None)])
def test_a_node_named_by_a_pending_claim_is_taken_when_a_slot_remains_for_each(
    capacity: int, expected: str | None
) -> None:
    """W, on its way to g through X, holds back for the zone of g, which G, serving, holds: W's pending claim
    names X. The layout has no dead end; Y is taken by another AGV that serves."""
    w = world(
        lambda env: build(
            env,
            [("w1", -10, 0), ("X", 0, 0), ("g", 10, 0), ("e", 0, 10), ("Y", 0, 30)],
            [("w1", "X"), ("X", "g"), ("X", "e"), ("w1", "Y"), ("g", "Y"), ("e", "Y")],
            capacities={"X": capacity},
            zones={"Z": {"members": ["g"], "hold_back": True}},
        ),
        {"A": "e", "W": "w1", "G": "g", "H": "Y"},
        make_way=True,
        derive_corridors=False,
    )
    nodes = w.nodes
    w.agvs["G"].transition_to(AGVState.SERVICE)
    w.agvs["H"].transition_to(AGVState.SERVICE)
    w.go("W", "g")
    w.env.run(until=1.0)
    assert w.controller.view.pending(nodes["X"]) == 1  # W's claim names X
    found = standard_target(w.fleet.executor, w.agvs["A"], idle=True)
    assert found is (None if expected is None else nodes[expected])
    generic = standard_target(w.fleet.executor, w.agvs["A"])  # without idle the rule does not apply
    assert generic is nodes["X"]


class Recording(ShortestDistanceRouter):
    """A router that records the purpose of every request."""

    def __init__(self) -> None:
        super().__init__()
        self.purposes: list[str] = []

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        self.purposes.append(request.purpose)
        return super().route(request, view)


def test_the_search_and_the_move_use_the_same_purpose() -> None:
    w = world(t_layout, {"A": "C1"}, make_way=True, router=Recording())
    router = w.fleet.router
    assert w.fleet.make_way(w.agvs["A"]) is True
    w.env.run()
    assert set(router.purposes) == {"make_way"}  # the search for the node and the move, not "step_aside"

    m = mission_world(
        lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, router=Recording(), rest=StayInPlace()
    )
    router = m.fleet.router
    m.order("WH-S", "WH-D")
    m.env.run()
    delivered = router.purposes.index("rest")
    assert set(router.purposes[delivered:]) == {"rest"}  # the whole search, the check of the move and the move
    assert "step_aside" not in router.purposes


class Requests(ShortestDistanceRouter):
    """A router that records ``(origin id, destination id, purpose, load weight)`` of every request."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[tuple[str, str, str, float]] = []

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        self.asked.append((request.origin.id, request.destination.id, request.purpose, request.load_weight))
        return super().route(request, view)


def test_the_step_aside_search_and_its_move_ask_the_router_alike() -> None:
    """A, on an unloaded travel, is sent aside by the standard search: the search and the staged move ask with the
    same purpose and load weight (spec §7.9). (0.18.0 gave A cargo on a travel not loaded in name, as the charging
    diversion did; that case is removed with the diversion, design §5.8.)"""
    m = mission_world(
        lambda env: build(
            env,
            [("S", 0, 0), ("X1", 10, 0), ("G", 20, 0), ("Y", 10, -10), ("T", 30, 0)],
            [("S", "X1"), ("X1", "G"), ("S", "Y"), ("Y", "G"), ("G", "T")],
        ),
        {"A": "S", "X": "X1"},
        router=Requests(),
        controller_options={"policy": StepAsideTo(None), "derive_corridors": False},
    )
    m.agvs["X"].transition_to(AGVState.SERVICE)
    m.env.process(_travel(m, "A", "G"))
    m.env.run()
    router = m.fleet.router
    assert isinstance(router, Requests)
    aside = [step for step in m.routed("A") if step[0] == "step_aside"]
    assert len(aside) == 1
    from_s = [(purpose, load) for origin, _, purpose, load in router.asked[1:] if origin == "S"]
    assert set(from_s) == {("step_aside", 0.0)}  # every request of the search and the one of the move


def test_a_purpose_sensitive_router_is_asked_with_the_purpose_of_the_move() -> None:
    class NoStepAside(ShortestDistanceRouter):
        def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
            return None if request.purpose == "step_aside" else super().route(request, view)

    w = world(t_layout, {"A": "C1"}, make_way=True, router=NoStepAside())
    assert w.fleet.make_way(w.agvs["A"]) is True
    w.env.run()
    assert w.agvs["A"].current_node is not w.nodes["C1"]  # the search found a node: the move reached it


# Finding 2: the idle transition on each path asks the AGV to make way at that instant


def test_a_mission_that_ends_idle_on_a_blocking_node_makes_way_at_once() -> None:
    m = mission_world(fork, {"A": "S", "B": "D"}, sources={"WH-S": "S"}, sinks={"WH-M": "M"})
    m.order("WH-S", "WH-M")  # A ends on M
    m.at(3.0, lambda: m.env.process(_travel(m, "B", "S")))  # B waits on M, held by A while it moves and serves
    m.env.run()
    (opened,) = m.events(TrafficWaitStarted, agv="B")
    assert opened.t < idle_times(m, "A")[0]
    assert make_way_times(m, "A") == [idle_times(m, "A")[0]]  # at the transition, not at the review 30 s later


def test_the_end_of_a_make_way_move_that_blocks_another_wait_makes_way_at_once() -> None:
    m = mission_world(
        lambda env: build(
            env,
            [("P", -10, 0), ("Y", 0, 0), ("Z", 10, 0), ("C0", 0, 10), ("E", 0, -10)],
            [("P", "Y"), ("Y", "Z"), ("C0", "Y"), ("Y", "E")],
        ),
        {"A": "P", "C": "C0", "S": "Z"},
    )
    nodes = m.nodes
    m.agvs["S"].transition_to(AGVState.SERVICE)
    m.at(0.5, lambda: m.env.process(_travel(m, "C", "Z")))  # C waits for Y and Z, which S holds
    m.at(2.0, lambda: m.fleet.make_way(m.agvs["A"], nodes["Y"]))
    m.env.run()
    arrival = idle_times(m, "A")[0]
    assert arrival > 2.0
    assert [e.destination for e in m.events(AgvRouted, agv="A")][0] == "Y"
    assert make_way_times(m, "A")[1:] == [arrival]  # the second make-way move starts when the first ends


# Finding 3: the idle case belongs to the controller


class Choosing(StandardTrafficPolicy):
    """The standard policy, but with the make-way target `node` (recorded)."""

    def __init__(self, node: Node | None) -> None:
        super().__init__()
        self.node = node
        self.asked: list[tuple[str, str]] = []

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> Node | None:
        self.asked.append((blocker.id, wait.agv.id))
        return self.node


def test_the_policys_make_way_target_is_used_on_the_idle_path() -> None:
    policy = Choosing(None)
    m = mission_world(
        fork,
        {"A": "S", "B": "D"},
        sources={"WH-S": "S"},
        sinks={"WH-M": "M"},
        controller_options={"policy": policy},
    )
    policy.node = m.nodes["SL"]  # the standard search would take B0
    m.order("WH-S", "WH-M")
    m.at(3.0, lambda: m.env.process(_travel(m, "B", "S")))
    m.env.run()
    assert ("A", "B") in policy.asked
    assert [e.destination for e in m.events(AgvRouted, agv="A") if e.reason == "make_way"] == ["SL"]


def test_free_flow_idle_does_nothing() -> None:
    m = mission_world(lane, {"A": "S"}, reserve=False)
    before = len(m.replay.events)
    assert FreeFlowController().idle(m.agvs["A"]) is None
    assert m.controller.idle(m.agvs["A"]) is None
    assert len(m.replay.events) == before


def test_idle_on_an_agv_that_blocks_nobody_emits_nothing_and_asks_nothing() -> None:
    m = mission_world(lane, {"A": "S", "B": "D"})
    calls: list[AGV] = []
    m.fleet.make_way = lambda agv, target=None, *, concerned=(): calls.append(agv) or False  # type: ignore[method-assign]
    before = len(m.replay.events)
    m.controller.idle(m.agvs["A"])
    assert calls == [] and len(m.replay.events) == before


class Counting(StandardTrafficPolicy):
    def __init__(self) -> None:
        super().__init__()
        self.blocked = 0

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Any:
        self.blocked += 1
        return super().on_blocked(wait, view)


def test_idle_does_not_review_or_schedule_and_reports_a_stuck_wait_once() -> None:
    """An idle notification is not a review: no ``on_blocked``, no review count, no timer. A (idle on S) cannot move,
    so the wait it blocks is reported stuck at once, and only once."""
    policy = Counting()
    m = mission_world(
        fork,
        {"A": "S", "B": "M", "G1": "B0", "G2": "SL"},
        controller_options={"policy": policy},
    )
    for name in ("G1", "G2"):
        m.agvs[name].transition_to(AGVState.SERVICE)
    m.at(0.5, lambda: m.env.process(_travel(m, "B", "S")))
    m.env.run(until=1.0)
    waiting = m.controller._pending[m.agvs["B"]]
    reviews, timer, blocked = waiting.reviews, waiting.timer, policy.blocked
    assert m.events(TrafficWaitStuck) == []  # the first review is due at 30
    m.controller.idle(m.agvs["A"])
    (stuck,) = m.events(TrafficWaitStuck)
    assert (stuck.agv, stuck.t) == ("B", 1.0)
    m.controller.idle(m.agvs["A"])
    assert len(m.events(TrafficWaitStuck)) == 1
    assert (waiting.reviews, waiting.timer, policy.blocked) == (reviews, timer, blocked)


# Finding 4: no clearing while an order is pending


def test_no_clearing_while_an_order_is_pending() -> None:
    m = mission_world(lane, {"A": "S"}, sources={"WH-S": "S"}, sinks={"WH-D": "D"}, rest=StayInPlace())
    first, second = m.order("WH-S", "WH-D"), m.order("WH-S", "WH-D")
    m.env.run()
    assert first.concluded and second.concluded
    assert m.routed("A") == [
        ("travel", "S", "D"),
        ("travel", "D", "S"),  # the second request is served where A stands: no detour in between
        ("travel", "S", "D"),
        ("rest", "D", "FAR"),  # after the last delivery A still leaves the bay
    ]
    one, two = first.mission, second.mission
    assert one is not None and two is not None and two.started_at == one.concluded_at


# Finding 5: the slot goes only when the AGV really leaves the node


def test_a_stalled_first_arc_keeps_the_parking_slot() -> None:
    m = mission_world(lane, {"A": "M"}, parking={"P": ("SIDE", 1)})
    a = m.agvs["A"]
    assert m.fleet.make_way(a, m.nodes["SIDE"]) is True
    m.env.run()
    assert parked(m, "P") == ["A"]
    a.agv_type = vehicle(profile=stalled())  # every arc has an infinite travel time from now on
    assert m.fleet.make_way(a, m.nodes["D"]) is True  # not M, which it made way from; the first arc is SIDE -> M
    m.env.run(until=500.0)
    assert (a.state, a.current_node) == (AGVState.UNLOADED_TRAVEL, m.nodes["SIDE"])  # it never left
    assert parked(m, "P") == ["A"] and m.events(ParkingLeft) == []


def test_a_travel_that_ends_on_the_target_node_keeps_the_slot_whatever_its_outcome() -> None:
    m = mission_world(lane, {"A": "M"}, parking={"P": ("SIDE", 1)}, reserve=False)
    a, target = m.agvs["A"], m.nodes["SIDE"]

    def gives_up_on_the_target(
        agv: AGV, goal: Node, *, loaded: bool, purpose: str = "travel", tail: tuple[Node, ...] = ()
    ) -> Any:
        agv.current_node = goal  # the AGV stands on the target, though the travel did not report an arrival
        return TravelOutcome.GAVE_UP
        yield  # pragma: no cover

    m.fleet.executor.travels.travel = gives_up_on_the_target  # type: ignore[method-assign]
    assert m.fleet.make_way(a, target) is True
    m.env.run()
    assert (a.state, a.current_node) == (AGVState.IDLE, target)
    assert parked(m, "P") == ["A"] and m.events(ParkingLeft) == []


def test_idle_for_an_agv_without_a_fleet_reports_the_stuck_wait() -> None:
    m = mission_world(fork, {"B": "D"})
    outsider = AGV(env=m.env, agv_type=vehicle(), agv_id="X", initial_node=m.env.layout.node("M"))
    m.controller.place(outsider, m.nodes["M"])  # an AGV that no fleet owns holds M
    m.env.process(_travel(m, "B", "S"))
    m.env.run(until=1.0)
    assert m.events(TrafficWaitStuck) == []
    m.controller.idle(outsider)  # nobody can ask it to move
    (stuck,) = m.events(TrafficWaitStuck)
    assert (stuck.agv, stuck.t) == ("B", 1.0)


# --- fix round 2: a make-way move that fails at once is not repeated at the same instant --------------------------


def run_bounded(m: MissionWorld, steps: int = 5000) -> int:
    """Step the environment until its queue is empty or `steps` is reached; the number of steps taken."""
    taken = 0
    while m.env.peek() != float("inf") and taken < steps:
        m.env.step()
        taken += 1
    return taken


def test_a_policy_target_that_the_router_cannot_reach_does_not_loop() -> None:
    policy = Choosing(None)
    m = mission_world(
        fork,
        {"A": "S", "B": "D"},
        sources={"WH-S": "S"},
        sinks={"WH-M": "M"},
        controller_options={"policy": policy},
    )
    policy.node = m.nodes["SL"]
    m.fleet.router = Unreachable(m.nodes["SL"])
    m.order("WH-S", "WH-M")
    m.at(3.0, lambda: m.env.process(_travel(m, "B", "S")))
    assert run_bounded(m) < 5000  # the run ends: nothing repeats without end at one instant
    assert len(policy.asked) < 10
    assert [e.reason for e in m.events(AgvRouted, agv="A")] == ["travel"]  # no make-way move was started
    assert [e.agv for e in m.events(TrafficWaitStuck)] == ["B"]  # the wait is reported stuck, once


def test_make_way_refuses_a_target_the_router_cannot_reach(caplog: pytest.LogCaptureFixture) -> None:
    w = world(t_layout, {"A": "C1"}, make_way=True)
    w.fleet.router = Unreachable(w.nodes["PARK"])
    before = len(w.replay.events)
    assert w.fleet.make_way(w.agvs["A"], w.nodes["PARK"]) is False
    assert w.agvs["A"].state is AGVState.IDLE
    assert len(w.replay.events) == before  # no travel, no state change
    assert [r for r in caplog.records if r.levelname == "ERROR"] == []  # and no error is logged


def test_a_make_way_move_that_ends_at_once_is_not_repeated_at_the_same_instant() -> None:
    """A move that fails at once, where it started: on the new layer a travel without a route is an error (W42), so
    the move that fails is one that gives up at its first claim (it was routed before it gave up)."""
    m = mission_world(fork, {"A": "S"}, traffic=lambda env, graph: GivesUpFirst())
    a, sl = m.agvs["A"], m.nodes["SL"]
    assert m.fleet.make_way(a, sl) is True
    while a.state is not AGVState.IDLE:
        m.env.step()
    assert (m.env.now, a.current_node) == (0, m.nodes["S"])  # the move failed at once, where it started
    assert m.fleet.make_way(a, sl) is False  # not again at this instant
    assert a.state is AGVState.IDLE
    m.env.run(until=2.0)
    assert m.fleet.make_way(a, sl) is True  # a later time: allowed again
    m.env.run()
    assert (a.state, a.current_node) == (AGVState.IDLE, sl)
    assert make_way_times(m, "A") == [0.0, 2.0]


# --- final review: a node inside a full zone is not a free rest (spec §7.9) -----------------------------------------


@pytest.mark.parametrize(("capacity", "hold_back", "expected"), [(1, True, "P"), (1, False, "P"), (2, True, "Q")])
def test_the_idle_search_does_not_take_a_node_inside_a_full_zone(capacity: int, hold_back: bool, expected: str) -> None:
    """``A - B - H - Q`` along a row and ``P`` off ``A``, farther than ``Q``; B and H are bays. Q has two slots and lies
    in the zone Z, held by R resting on Q. With a zone of one the last leg to Q needs Z, which R makes inadmissible,
    so Q is no free rest although its node has a slot (the first claim, from A to B, does not name Z, even with
    `hold_back`): the search takes P. A zone of two has room, and Q, the cheaper, is taken."""
    m = mission_world(
        lambda env: build(
            env,
            [("A", 0, 0), ("B", 10, 0), ("H", 20, 0), ("Q", 30, 0), ("P", 0, 35)],
            [("A", "B"), ("B", "H"), ("H", "Q"), ("A", "P")],
            capacities={"Q": 2},
            zones={"Z": {"members": ["Q"], "capacity": capacity, "hold_back": hold_back}},
        ),
        {"M": "A", "R": "Q"},
        sinks={"WB": "B", "WH": "H"},
        controller_options={"hold_back_dead_ends": False},
    )
    nodes = m.nodes
    m_agv = m.agvs["M"]
    assert standard_target(m.fleet.executor, m_agv, idle=True, purpose="make_way") is nodes[expected]
    assert m.fleet.make_way(m_agv) is True
    m.env.run()
    assert m.routed("M") == [("make_way", "A", expected)]
    assert m_agv.current_node is nodes[expected]


class Steady:
    """A speed profile with only ``travel_time``, at the speed the random world 206 drew."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance / 1.3105759301850175


def test_make_way_moves_into_a_full_zone_do_not_go_on_for_ever() -> None:
    """spec §7.9, §7.10: the control reviewer's random world 206, written out. Three AGVs with vehicles 3 m long on arcs
    of 1 to 4 m, a node c02 of capacity 2 inside the zone Z0 of capacity 1 with hold-back, few nodes where an idle AGV
    may rest. Before the rule every order completed by about 588 s and then the idle AGVs made way to c02 and around
    the ring for ever (4,650 make-way moves in 20,000 s): the mover stopped at the hold-back leg, the AGV resting on c02
    was asked to make way, and so on. With the rule the run returns."""
    points = [
        ("g0_0", 0.0, 0.0),
        ("g0_1", 0.0, 4.0),
        ("g1_0", 4.0, 0.0),
        ("g1_1", 4.0, 4.0),
        ("c01", 2.0, 0.01),
        ("c02", 0.0, 1.3533333333333333),
        ("c03", 0.0, 2.6966666666666663),
        ("c04", 1.0, 4.04),
        ("c05", 2.0, 4.05),
        ("c06", 3.0, 4.06),
        ("s07", 3.29, 2.2),
        ("s08", 3.36, -1.8),
        ("s09", 3.4299999999999997, -1.8),
        ("s10", 2.3000000000000003, -3.6),
        ("s11", 3.57, -1.8),
        ("s12", 2.4400000000000004, -3.6),
        ("s13", 1.3100000000000005, -5.4),
    ]
    links = [
        ("g0_0", "c01"),
        ("c01", "g1_0"),
        ("g0_0", "c02"),
        ("c02", "c03"),
        ("c03", "g0_1"),
        ("g0_1", "c04"),
        ("c04", "c05"),
        ("c05", "c06"),
        ("c06", "g1_1"),
        ("g1_0", "g1_1"),
        ("g1_1", "s07"),
        ("g1_0", "s08"),
        ("g1_0", "s09"),
        ("s09", "s10"),
        ("g1_0", "s11"),
        ("s11", "s12"),
        ("s12", "s13"),
    ]
    env = Environment(seed=206)
    declared = build(
        env,
        points,
        links,
        capacities={"s09": 2, "c02": 2},
        zones={
            "Z0": {"members": ["c02"], "capacity": 1, "hold_back": True},
            "Z1": {"members": ["s07", "g1_1"], "capacity": 2},
        },
    )
    skus = [SKU(id="s0", weight=1.0, volume=0.1), SKU(id="s1", weight=5.0, volume=0.1)]
    pick = {"W0": 4.087572233010311, "W1": 3.620136737085658, "W2": 2.8339490391814226}
    put = {"W0": 2.1525753034549364, "W1": 3.8710510403947316, "W2": 2.142061978885512}
    # the bays the orders of 0.18.0 used: a source on each output bay picked at, a sink on each input bay delivered to;
    # the two bays no order used, c04 (an output bay of W0) and s10 (an input bay of W2), are sinks too, so that the
    # service nodes are 0.18.0's
    sources = {
        node: Buffer(
            env=env, name=f"{site}-OUT-{node}", node=declared.ref(node), capacity=4, source=skus, pick_time=pick[site]
        )
        for site, node in [("W0", "c05"), ("W0", "c03"), ("W1", "g0_1"), ("W1", "g0_0"), ("W2", "s08")]
    }
    sinks = {
        node: Buffer(
            env=env, name=f"{site}-IN-{node}", node=declared.ref(node), capacity=2, sink=True, put_time=put[site]
        )
        for site, node in [("W0", "g1_1"), ("W0", "c03"), ("W1", "s13"), ("W2", "s11"), ("W0", "c04"), ("W2", "s10")]
    }
    kind = AGVType(
        name="t",
        speed_profile=Steady(),
        battery_capacity=1e9,
        load_time=1.0,
        unload_time=1.0,
        length=3.0,
        corner_speed=lambda angle: 0.4 if angle > 0.5 else float("inf"),
    )
    starts = {"agv-c": "s07", "agv-e": "c02", "agv-g": "s12"}
    controller = ReservationController(
        env=env,
        graph=declared.graph,
        derive_corridors=False,
        priority_fn=lambda agv: float(ord(agv.id[-1]) % 3),
    )
    fleet = Fleet(
        env=env,
        graph=declared.graph,
        vehicles=[
            AGV(env=env, agv_type=kind, agv_id=name, initial_node=declared.ref(node)) for name, node in starts.items()
        ],
        charging_stations=[ChargingStation(env=env, name="C0", node=declared.ref("c01"), n_slots=1)],
        traffic_controller=controller,
        lookahead_margin=2.0,
    )
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
    )
    # (time, SKU, origin bay, destination bay): the orders of 0.18.0 (their quantities moved no time), each from the
    # bay it picked at to the bay it delivered to in that run
    plan = [
        (33.358343711731784, 1, "s08", "s13"),
        (45.123767045916495, 0, "s08", "g1_1"),
        (56.52421342593519, 0, "s08", "g1_1"),
        (94.39082497889825, 0, "c05", "s11"),
        (95.95357124882808, 1, "c03", "s13"),
        (127.98471978422121, 1, "s08", "g1_1"),
        (128.0357659140218, 0, "s08", "s13"),
        (163.39789378019483, 0, "c05", "s11"),
        (175.88048954060568, 1, "g0_1", "c03"),
        (196.2717215539972, 0, "g0_0", "c03"),
        (224.79032654852284, 1, "s08", "g1_1"),
        (226.12947217008522, 0, "s08", "g1_1"),
        (331.55905753142736, 0, "c03", "s13"),
        (339.5536548922958, 1, "c05", "s11"),
        (379.2489150787415, 1, "c03", "s13"),
        (433.1794211729264, 1, "s08", "s13"),
        (513.7088749845988, 0, "c03", "s13"),
        (538.2031740496097, 0, "s08", "g1_1"),
        (571.0609561555615, 0, "s08", "g1_1"),
    ]
    requests: list[TransportRequest] = []

    def submit() -> Any:
        for time, sku, origin, destination in plan:
            yield env.timeout(time - env.now)
            pallet = sources[origin].available(skus[sku])
            assert pallet is not None
            requests.append(coordinator.request(pallet, sinks[destination]))

    env.process(submit())
    replay = FullReplay(env, from_snapshot=True)
    TrafficInvariants(env, controller)
    PalletInvariants(env)
    env.run(until=5000.0)
    last = replay.events[-1].t
    assert last < 600.0  # before the rule the moves went on to the end, more than a thousand of them
    assert coordinator.requests == ()
    assert all(r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in requests)
    assert len(requests) == len(plan)
    # 0.18.0 made 23 make-way moves; one of them, agv-c's from the charger node c01 to s07 at 252.989, is a rest move
    # now: the rest slot moves a vehicle at rest on a service node in the round, before the round's end passes it to
    # the traffic controller, which in 0.18.0 asked it to make way (0.18.0 cleared a service node only after a mission)
    assert len([e for e in replay.of(AgvRouted) if e.reason == "make_way"]) == 22
    assert controller._queue == []  # no wait is left open
