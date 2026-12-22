"""Routes into and out of staging rows: every router call of the fleet layer goes through ``lane_route``, which composes
the router's route outside the rows with a row's fixed head (the way out by the side a vehicle entered) and fixed tail
(the approach of the position it goes to)."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Literal

import pytest

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.control import Controller, InvalidDecision, Stay, Trigger, Wait
from simulatte.intralogistics.events import AgvMoveInterrupted, AgvRouted, MissionConcluded, TrafficDeadlock
from simulatte.intralogistics.fleet import Fleet, MissionRules
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.lanes import lane_route
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.policies import NearestIdle, RoundRobin, StayInPlace, ThresholdThenFull
from simulatte.intralogistics.routing import Route, RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.traffic import (
    GiveUp,
    KeepWaiting,
    Reroute,
    StayIdle,
    StepAside,
    TrafficView,
    TrafficWait,
)
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
from simulatte.layout import Explicit
from tests.intralogistics import lane_support
from tests.intralogistics.lane_support import LANE_TYPE, LaneWorld, Steady, lane_graph, lane_world, lane_zones
from tests.intralogistics.lane_worlds import LaneMonitor, bounded, reference_of, support_lanes
from tests.intralogistics.pallet_support import SKU_A, PalletInvariants
from tests.intralogistics.traffic_support import FullReplay


def ids(nodes: Any) -> list[str]:
    return [node.id for node in nodes]


class Counting:
    """A shortest-distance router that counts its calls."""

    def __init__(self) -> None:
        self.router = ShortestDistanceRouter()
        self.calls = 0

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        self.calls += 1
        return self.router.route(request, view)


class GivesUp(StandardTrafficPolicy):
    """The standard policy, except that the unloaded waits of `vehicles` give up as soon as they open: the tests make a
    vehicle stop on an access node whose junction is held."""

    def __init__(self, *vehicles: str, retry_after: float = 1.0) -> None:
        super().__init__(retry_after=retry_after)
        self.vehicles = vehicles

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Any:
        if not wait.loaded and wait.agv.id in self.vehicles:
            return (GiveUp(self.retry_after), *super().on_blocked(wait, view))
        return super().on_blocked(wait, view)


class Offers(StandardTrafficPolicy):
    """The standard policy, except that every wait of `vehicle` is offered a reroute around what blocks it, or a step
    aside, at each review (`kind`), and that no idle blocker is asked to make way."""

    def __init__(self, vehicle: str, kind: str) -> None:
        super().__init__()
        self.vehicle = vehicle
        self.kind = kind
        self.offered: list[tuple[float, str]] = []

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Any:
        if wait.agv.id != self.vehicle:
            return super().on_blocked(wait, view)
        node = wait.agv.current_node
        assert node is not None
        self.offered.append((wait.since, node.id))
        around = frozenset(resource for blocker in wait.blockers for resource in blocker.resources)
        return (Reroute(around) if self.kind == "reroute" else StepAside(), KeepWaiting(1.0))

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> StayIdle:
        return StayIdle()


class Departures(MissionRules):
    """Records, at each departure of a vehicle of the fleet, the node left and the vehicle's head after the fleet's own
    handling of the departure."""

    def __init__(self) -> None:
        self.fleet: Fleet | None = None
        self.seen: list[tuple[str, list[str]]] = []

    def departed(self, agv: AGV, node: Node) -> None:
        assert self.fleet is not None
        self.seen.append((node.id, ids(self.fleet.executor.head(agv))))


class Staying(StayInPlace):
    """A rest slot that answers ``Stay`` for the first idle vehicle (the view leaves a stayed one out); with `at`, only
    at those instants, and ``StayInPlace``'s answer at any other."""

    def __init__(self, at: tuple[float, ...] | None = None) -> None:
        super().__init__()
        self.at = at
        self.stays: list[tuple[float, str]] = []

    def decide(self, view: Any) -> Any:
        if self.at is not None and view.now not in self.at:
            return super().decide(view)
        for agv in view.idle_vehicles():
            self.stays.append((view.now, agv.id))
            return Stay(agv)
        return None


class Logged(StayInPlace):
    """``StayInPlace`` with a record of its answers and of the vehicles raised ``WAY_FREED`` when it is asked."""

    def __init__(self) -> None:
        super().__init__()
        self.answers: list[tuple[float, Any]] = []
        self.freed: set[tuple[float, str]] = set()

    def decide(self, view: Any) -> Any:
        self.freed.update((view.now, subject.id) for trigger, subject in view.raised() if trigger is Trigger.WAY_FREED)
        answer = super().decide(view)
        self.answers.append((view.now, answer))
        return answer


def routed(replay: FullReplay, agv: str) -> list[tuple[float, list[str], str]]:
    return [(float(event.t), list(event.nodes), event.reason) for event in replay.of(AgvRouted) if event.agv == agv]


def world(**options: Any) -> tuple[LaneWorld, FullReplay]:
    """An activated lane world with a full replay; `east` adds a buffer of one pallet on ``EB``, `junction` a buffer of
    one pallet on ``SJ0`` whose pick-up takes 10 s more than the base time."""
    east = options.pop("east", False)
    junction = options.pop("junction", False)
    env = Environment(debug=True)
    replay = FullReplay(env)
    PalletInvariants(env)
    w = lane_world(env, **options)
    if east:
        Buffer(env=env, name="east", node=w.ref("EB"), capacity=1, initial={SKU_A: 1})
    if junction:
        Buffer(env=env, name="j", node=w.ref("SJ0"), capacity=1, initial={SKU_A: 1}, pick_time=10.0)
    return w, replay


def holder_area(env: Environment) -> StagingArea:
    found = env.entities.get("AREA")
    assert isinstance(found, StagingArea)
    return found


def holder(w: LaneWorld, name: str) -> Buffer:
    found = w.env.entities.get(name)
    assert isinstance(found, Buffer)
    return found


def pallet_of(buffer: Buffer, index: int = 0) -> Any:
    pallet = buffer.positions[index].pallet
    assert pallet is not None
    return pallet


# --- lane_route --------------------------------------------------------------------------------------------------


def test_lane_route_composes_with_one_or_two_router_calls() -> None:
    w, _ = world(east=True)
    w.env.activate()
    fleet, agv = w.fleets["B"], w.vehicles["B-0"]
    view, lanes = fleet.traffic_controller.view, fleet.executor.lanes
    area = w.area
    assert len(lanes) == 18 and w.node("SJ0") not in lanes and w.node("SA0") in lanes
    tail = area.approach(area.position(1, 2), "drop_off")
    router = Counting()
    shaped = lane_route(router, view, RouteRequest(agv, w.node("SRC"), w.node("P1_2")), lane_nodes=lanes, tail=tail)
    assert shaped is not None and router.calls == 1
    assert ids(shaped.nodes) == ["SRC", "SB", "SJ0", "SJ1", "SA1", "P1_0", "P1_1", "P1_2"] and shaped.cost == 10.0
    router.calls = 0
    plain = router.route(RouteRequest(agv, w.node("EB"), w.node("P1_2")), view)
    assert plain is not None and ids(plain.nodes) == ["EB", "EJ0", "EJ1", "EA1", "P1_3", "P1_2"]  # by the end side
    router.calls = 0
    composed = lane_route(router, view, RouteRequest(agv, w.node("EB"), w.node("P1_2")), lane_nodes=lanes, tail=tail)
    assert composed is not None and router.calls == 2
    assert ids(composed.nodes) == ["EB", "SB", "SJ0", "SJ1", "SA1", "P1_0", "P1_1", "P1_2"] and composed.cost == 15.0
    # with no lane nodes the router is asked once and its answer returned, whatever the head and the tail
    router.calls = 0
    once = lane_route(router, view, RouteRequest(agv, w.node("EB"), w.node("P1_2")), lane_nodes={}, tail=tail)
    assert once == plain and router.calls == 1


def test_lane_route_answers_none_without_a_router_call_where_no_route_has_the_shape() -> None:
    w, _ = world()
    w.env.activate()
    fleet, agv = w.fleets["B"], w.vehicles["B-0"]
    view, lanes, area = fleet.traffic_controller.view, fleet.executor.lanes, w.area
    router = Counting()
    out_start = area.approach(area.position(0, 1), "drop_off")[::-1]  # P0_1, P0_0, SA0
    into_end = area.approach(area.position(0, 3), "pick_up")  # EA0, P0_3
    into_start = area.approach(area.position(0, 0), "drop_off")  # SA0, P0_0
    other_row = area.approach(area.position(1, 3), "pick_up")  # EA1, P1_3

    def ask(origin: str, destination: str, **ends: Any) -> Route | None:
        request = RouteRequest(agv, w.node(origin), w.node(destination))
        return lane_route(router, view, request, lane_nodes=lanes, **ends)

    assert ask("P0_1", "P0_3", head=out_start, tail=into_end) is None  # out by one end, in by the other
    assert ask("P0_1", "P0_0", head=out_start, tail=into_start) is None  # out and in by one end
    assert ask("P0_1", "SNK") is None  # a lane node is no origin without a head
    assert ask("SRC", "P0_1") is None  # nor a destination without a tail
    assert ask("SRC", "SA0") is None
    assert router.calls == 0
    across = ask("P0_1", "P1_3", head=out_start, tail=other_row)
    assert across is not None and router.calls == 2
    assert ids(across.nodes) == [
        *("P0_1", "P0_0", "SA0", "SJ0", "SJ1", "SJ2", "ST"),  # up the one-way start aisle
        *("SRT", "SR2", "SR1", "SR0", "SRB", "SB", "EB", "EJ0", "EJ1", "EA1", "P1_3"),  # down its return aisle
    ]
    with pytest.raises(ValueError, match="the head P0_1, P0_0, SA0 does not start at the origin SNK"):
        ask("SNK", "SRC", head=out_start)
    with pytest.raises(ValueError, match="the tail EA0, P0_3 does not end at the destination SNK"):
        ask("SRC", "SNK", tail=into_end)


# --- the legs of a mission ---------------------------------------------------------------------------------------


def test_a_leg_from_the_junction_of_a_row_enters_the_row() -> None:
    """A holder without rows answers the position's node as its approach. When that node is a junction of the row the
    mission drops off in, the way out of the holder is in no lane, so the leg is not refused as one that leaves a row
    and enters it again."""

    class Approached(Buffer):
        def approach(self, position: Any, operation: Any) -> tuple[Any, ...]:
            return (position.node,)

    env = Environment(debug=True)
    replay = FullReplay(env)
    w = lane_world(env, aisles="two_way")
    own = Approached(env=env, name="OWN", node=env.layout.node("SJ0"), capacity=1, initial={SKU_A: 1})
    env.activate()
    mission = w.fleets["B"].assign(pallet_of(own), w.area.position(0, 1), w.vehicles["B-0"])
    env.run()
    assert not mission.live
    assert [leg[1] for leg in routed(replay, "B-0")][:2] == [["SRC", "SB", "SJ0"], ["SJ0", "SA0", "P0_0", "P0_1"]]


@pytest.mark.parametrize("controller", ["reservation", "free"])
def test_a_drop_off_enters_by_the_drop_off_side(controller: str) -> None:
    """Under either controller, the loaded leg from ``EB`` ends with the start access and the positions before
    ``P(1,2)``, although the router's own route goes by the end side; no node of another row, no end access."""
    w, replay = world(east=True, controller=controller, fleets={"B": ("SRC",)})
    w.env.activate()
    agv = w.vehicles["B-0"]
    mission = w.fleets["B"].assign(pallet_of(holder(w, "east")), w.area.position(1, 2), agv)
    w.env.run()
    assert mission.concluded_at == 26.0
    (_, empty, _), (_, loaded, _) = routed(replay, "B-0")
    assert empty == ["SRC", "SB", "EB"]
    assert loaded == ["EB", "SB", "SJ0", "SJ1", "SA1", "P1_0", "P1_1", "P1_2"]
    lane_nodes = {node.id for node in w.fleets["B"].executor.lane_nodes}
    assert [node for node in loaded if node in lane_nodes] == ["SA1", "P1_0", "P1_1", "P1_2"]
    assert ids(w.fleets["B"].executor.head(agv)) == ["P1_2", "P1_1", "P1_0", "SA1"]


def test_a_vehicle_leaves_by_the_side_it_entered() -> None:
    """A C vehicle picks up at ``P(1,0)`` from the end side and leaves by it although the start side is nearer the
    buffer on ``SB``; a B vehicle's next queued leg starts with the way back from its drop-off."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w = lane_world(env)
    west = Buffer(env=env, name="west", node=w.ref("SB"), capacity=1)
    picked = create_pallet(w.area.position(1, 0), SKU_A)
    env.activate()
    fleet_b, fleet_c = w.fleets["B"], w.fleets["C"]
    b, c = w.vehicles["B-0"], w.vehicles["C-0"]
    view = fleet_c.traffic_controller.view
    plain = fleet_c.router.route(RouteRequest(c, w.node("P1_0"), w.node("SB")), view)
    assert plain is not None and ids(plain.nodes)[:3] == ["P1_0", "SA1", "SJ1"]
    fleet_c.assign(picked, west.positions[0], c)
    first = fleet_b.assign(pallet_of(w.source), w.area.position(0, 1), b)
    second = fleet_b.assign(pallet_of(w.source, 1), w.sink.positions[0], b, after=first)
    env.run()
    assert second.concluded_at is not None and west.positions[0].pallet is picked
    c_legs = routed(replay, "C-0")
    assert c_legs[0][1] == ["SNK", "EB", "EJ0", "EJ1", "EA1", "P1_3", "P1_2", "P1_1", "P1_0"]
    assert c_legs[1][1][:6] == ["P1_0", "P1_1", "P1_2", "P1_3", "EA1", "EJ1"] and "SA1" not in c_legs[1][1]
    b_legs = routed(replay, "B-0")  # its first empty leg is on its goal: the source's node
    assert b_legs[0][1][-3:] == ["SA0", "P0_0", "P0_1"]
    assert b_legs[1][1][:4] == ["P0_1", "P0_0", "SA0", "SJ0"] and "EA0" not in b_legs[1][1]


def test_a_leg_on_its_goal_is_not_travelled_and_the_vehicle_leaves_by_the_side_it_entered() -> None:
    """A vehicle that dropped a pallet off at ``P(0,1)`` from the start side is given that pallet to take to the sink:
    its empty leg, whose tail comes from the end side, is not travelled (it stands on the goal), it picks up there and
    leaves by the start side, as the fleet validated the loaded leg."""
    w, replay = world(fleets={"B": ("SRC",)})
    w.env.activate()
    fleet, agv, position = w.fleets["B"], w.vehicles["B-0"], w.area.position(0, 1)
    pallet = pallet_of(w.source)
    fleet.assign(pallet, position, agv)
    w.env.run()
    assert agv.current_node == position.node and position.pallet is pallet
    router = Counting()
    fleet.router = router
    second = fleet.assign(pallet, w.sink.positions[0], agv)
    assert router.calls == 2  # none for the leg on its goal; the loaded leg's plain route leaves by the end side
    w.env.run()
    assert second.concluded_at is not None and w.sink.positions[0].pallet is None  # the sink removed it
    legs = routed(replay, "B-0")
    assert len(legs) == 2  # the drop-off's loaded leg, then the second mission's loaded leg: no empty leg
    assert legs[1][1][:4] == ["P0_1", "P0_0", "SA0", "SJ0"] and "EA0" not in legs[1][1]


def test_a_departure_into_the_row_keeps_the_record_and_one_out_to_the_junction_clears_it() -> None:
    w, _ = world(fleets={"B": ("SRC",)})
    rules = Departures()
    fleet = w.fleets["B"]
    rules.fleet, fleet.rules = fleet, rules
    w.coordinator.controller = Controller(rest=StayInPlace())
    w.env.activate()
    fleet.assign(pallet_of(w.source), w.area.position(0, 2), w.vehicles["B-0"])
    w.env.run()
    assert rules.seen[:3] == [("SRC", []), ("SB", []), ("SJ0", [])]
    assert rules.seen[3:6] == [("SA0", ["SA0"]), ("P0_0", ["P0_0", "SA0"]), ("P0_1", ["P0_1", "P0_0", "SA0"])]
    assert rules.seen[6:10] == [
        ("P0_2", ["P0_2", "P0_1", "P0_0", "SA0"]),
        ("P0_1", ["P0_1", "P0_0", "SA0"]),
        ("P0_0", ["P0_0", "SA0"]),
        ("SA0", []),  # out to the junction: the record is cleared
    ]
    assert all(head == [] for _, head in rules.seen[10:])


# --- no route crosses a row ---------------------------------------------------------------------------------------


def test_no_route_crosses_a_row() -> None:
    """In a world of one column, a move sent from ``SJ1`` to ``EJ2`` and a make-way move from ``SJ1`` to ``EJ1`` take
    the way around, by the feeders of the end aisle, where the router's route crosses row 1. With one-way aisles the
    router's route crosses a row only to a junction of the end aisle above the row (to any other node going around the
    top road is as short, and the router's ties do not cross the row), so both moves are make-way moves: a rest move
    may not end on a junction."""
    w, replay = world(columns=1, aisles="crossing", fleets={"B": ("SJ1", "SRC")})
    w.env.activate()
    fleet, agv = w.fleets["B"], w.vehicles["B-0"]
    view = fleet.traffic_controller.view
    for target in ("EJ2", "EJ1"):
        plain = fleet.router.route(RouteRequest(agv, w.node("SJ1"), w.node(target)), view)
        assert plain is not None and "P1_0" in ids(plain.nodes)
    fleet.send(agv, w.node("EJ2"), "make_way")
    w.env.run()
    assert routed(replay, "B-0")[0][1] == ["SJ1", "SJ2", "ST", "ET", "ERT", "ER2", "EF2", "EJ2"]
    other = w.vehicles["B-1"]
    fleet.send(other, w.node("SJ1"), "make_way")
    w.env.run()
    assert w.coordinator.make_way(other, w.node("EJ1"))
    w.env.run()
    assert routed(replay, "B-1")[-1][1] == ["SJ1", "SJ2", "ST", "ET", "ERT", "ER2", "ER1", "EF1", "EJ1"]
    with pytest.raises(InvalidDecision, match="finds no route for B-1 to P1_0") as refused:
        fleet.send(other, w.node("P1_0"), "make_way")
    assert refused.value.rule == "unreachable"


def chain_world(env: Environment) -> tuple[Fleet, AGV]:
    """One row of two positions, ``P0_0`` and ``P0_1``, is the only way from ``SB`` to ``EB``: the chain ``SB, SJ0,
    SA0, P0_0, P0_1, EA0, EJ0, EB``, two-way, under free flow. A source buffer ``src`` stands on ``SB``, a sink buffer
    ``out`` on ``EB``, and the vehicle ``B-0`` of a fleet joined to a coordinator starts on ``SB``."""
    chain = ["SB", "SJ0", "SA0", "P0_0", "P0_1", "EA0", "EJ0", "EB"]
    nodes = [Node(name, float(x), 0.0) for x, name in enumerate(chain)]
    arcs = [Arc(a, b, bidirectional=True) for a, b in zip(nodes, nodes[1:])]
    env.layout.set_network(Explicit(LayoutGraph(nodes, arcs), zones=lane_zones(1, 2, "lane")))
    ref = env.layout.node
    StagingArea(env=env, name="AREA", rows=[[ref("P0_0"), ref("P0_1")]], access=[(ref("SA0"), ref("EA0"))])
    Buffer(env=env, name="src", node=ref("SB"), capacity=1, source=[SKU_A])
    Buffer(env=env, name="out", node=ref("EB"), capacity=1, sink=True)
    agv = AGV(env=env, agv_type=LANE_TYPE, agv_id="B-0", initial_node=ref("SB"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
    Coordinator(env=env, fleets=[fleet], controller=Controller())
    return fleet, agv


def test_a_send_whose_only_way_crosses_a_row_is_refused() -> None:
    env = Environment()
    fleet, agv = chain_world(env)
    env.activate()
    target = env.layout.prepare().network.node(env.layout.node("EB").address)
    plain = fleet.router.route(RouteRequest(agv, agv.current_node, target), fleet.traffic_controller.view)  # type: ignore[arg-type]
    assert plain is not None and ids(plain.nodes) == ["SB", "SJ0", "SA0", "P0_0", "P0_1", "EA0", "EJ0", "EB"]
    with pytest.raises(InvalidDecision, match="finds no route for B-0 to EB") as refused:
        fleet.send(agv, target, "rest")
    assert refused.value.rule == "unreachable" and agv.state is AGVState.IDLE


def test_the_view_leaves_a_pallet_on_the_vehicles_own_node_by_the_vehicles_way_out() -> None:
    """A vehicle idle on ``P0_1`` after its drop-off from the start side, and a request for that pallet to the sink on
    ``EB``: the view costs the loaded leg from the vehicle's head, as ``Fleet.assign`` composes it (the leg to the
    pallet is not travelled), not from the pick-up side, so ``NearestIdle`` proposes nothing that the fleet refuses
    (an ``Assign`` costed by the end side, at 3.0, would fail the run ``unreachable``)."""
    env = Environment(debug=True)
    fleet, agv = chain_world(env)
    coordinator = Coordinator.of(env)
    assert coordinator is not None
    coordinator.controller = Controller(dispatch=NearestIdle())
    env.activate()
    area, sink = holder_area(env), env.entities.get("out")
    assert isinstance(sink, Buffer)
    fleet.assign(pallet_of(env.entities.get("src")), area.position(0, 1), agv)  # type: ignore[arg-type]
    env.run()
    position, view = area.position(0, 1), coordinator.view
    assert agv.current_node == position.node and ids(fleet.executor.head(agv)) == ["P0_1", "P0_0", "SA0"]
    assert view.route_cost(agv, view.node(agv), position) == 0.0
    assert view.route_cost(agv, position, sink.positions[0], loaded=True) == math.inf
    request = coordinator.request(position.pallet, sink)  # type: ignore[arg-type]
    env.run()
    assert env.failure is None and request.open and request.mission is None
    with pytest.raises(InvalidDecision) as refused:
        fleet.assign(position.pallet, sink.positions[0], agv)  # type: ignore[arg-type]
    assert refused.value.rule == "unreachable"


def test_a_pallet_on_the_vehicles_own_node_is_dispatched_and_left_by_its_head() -> None:
    """In the lane world the same request is served: the view's cost is that of the route out by the start side, which
    the vehicle travels."""
    w, replay = world(fleets={"B": ("SRC",)})
    w.coordinator.controller = Controller(dispatch=NearestIdle())
    w.env.activate()
    fleet, agv, position = w.fleets["B"], w.vehicles["B-0"], w.area.position(0, 1)
    fleet.assign(pallet_of(w.source), position, agv)
    w.env.run()
    view, head = w.coordinator.view, fleet.executor.head(agv)
    out = lane_route(
        fleet.router,
        fleet.traffic_controller.view,
        RouteRequest(agv, position.node, w.sink.positions[0].node),
        lane_nodes=fleet.executor.lanes,
        head=head,
    )
    assert out is not None and ids(out.nodes)[:4] == ["P0_1", "P0_0", "SA0", "SJ0"]
    assert view.route_cost(agv, position, w.sink.positions[0], loaded=True) == out.cost
    request = w.coordinator.request(position.pallet, w.sink)  # type: ignore[arg-type]
    w.env.run()
    assert request.mission is not None and request.mission.concluded_at is not None and w.env.failure is None
    assert routed(replay, "B-0")[-1][1] == ids(out.nodes)


def test_a_vehicle_placed_on_a_lane_node_is_refused_at_activation() -> None:
    env = Environment()
    lane_world(env, fleets={"B": ("SRC", "P0_1")})
    with pytest.raises(ValueError, match=r"B-1 stands on P0_1, a node of Lane\(area='AREA', row=0\)"):
        env.activate()


# --- the counts of the router's calls -------------------------------------------------------------------------------


def test_the_plain_route_is_kept_when_it_has_the_shape() -> None:
    """A validation and a travel ask the router once for a leg whose plain route has the shape, and twice for one whose
    plain route crosses a row."""
    w, _ = world(east=True, fleets={"B": ("SRC",)})
    w.env.activate()
    fleet, agv = w.fleets["B"], w.vehicles["B-0"]
    router = Counting()
    fleet.router = router
    fleet.assign(pallet_of(holder(w, "east")), w.area.position(1, 2), agv)
    assert router.calls == 1 + 2  # SRC -> EB has the shape; EB -> P(1,2) crosses row 1 by the end side
    router.calls = 0
    w.env.run(until=5.0)
    assert router.calls == 1  # the empty leg
    w.env.run()
    assert router.calls == 1 + 2  # and the loaded leg
    router.calls = 0
    fleet.assign(pallet_of(w.source), w.area.position(2, 0), agv)
    assert router.calls == 1 + 1  # out of row 1 by its start side, round to the source; into row 2 from the start side


# --- a vehicle with no mission in a row -------------------------------------------------------------------------------


def test_a_vehicle_left_in_a_row_is_sent_out() -> None:
    """A vehicle that dropped off at ``P(0,2)`` and has no mission: the standard search finds a node outside the area,
    reached by the start side, so a rest slot that answers ``Stay`` for it at the instant it is raised idle fails the
    run with ``stay_on_service_node``."""
    w, replay = world(fleets={"B": ("SRC",)})
    slot = Staying()
    w.coordinator.controller = Controller(rest=slot)
    w.env.activate()
    agv = w.vehicles["B-0"]
    view = w.coordinator.view
    w.fleets["B"].assign(pallet_of(w.source), w.area.position(0, 2), agv)
    with pytest.raises(RunFailure) as failed:
        w.env.run()
    assert failed.value.kind == "invalid_decision"
    assert failed.value.diagnosis.rule == "stay_on_service_node" and slot.stays == [(10.0, "B-0")]
    target = view.standard_target(agv)
    assert target is not None and target not in w.fleets["B"].executor.lane_nodes
    assert ids(w.fleets["B"].executor.head(agv)) == ["P0_2", "P0_1", "P0_0", "SA0"]
    route = lane_route(
        w.fleets["B"].router,
        w.fleets["B"].traffic_controller.view,
        RouteRequest(agv, w.node("P0_2"), target, purpose="rest"),
        lane_nodes=w.fleets["B"].executor.lanes,
        head=w.fleets["B"].executor.head(agv),
    )
    assert route is not None and ids(route.nodes)[:5] == ["P0_2", "P0_1", "P0_0", "SA0", "SJ0"]
    assert replay.of(MissionConcluded)


def test_a_row_held_by_a_vehicle_with_no_mission_is_not_failed_by_the_round() -> None:
    """``B-0`` leaves row 0 after its drop-off and stops on ``SA0`` while ``C-0`` picks up on the junction ``SJ0`` for
    11 s; its rest move gives up there (a policy that gives up at once). At that instant the standard search finds no
    node: a ``Stay`` is not refused, and ``StayInPlace`` keeps ``B-0`` (no ``Wait``) and moves it out by its head
    when ``C-0`` leaves the junction at 23.0, a release that asks again (``WAY_FREED``); after a ``Stay``, the next
    ``VEHICLE_IDLE`` (``C-0``'s, at the end of its mission) moves it out. The row is not held for ever."""
    for rest in (Staying(at=(13.0,)), Logged()):
        w, replay = world(junction=True, policy=GivesUp("B-0"))
        w.coordinator.controller = Controller(rest=rest)
        w.env.activate()
        b, c = w.vehicles["B-0"], w.vehicles["C-0"]
        w.fleets["B"].assign(pallet_of(w.source), w.area.position(0, 2), b)
        w.fleets["C"].assign(pallet_of(holder(w, "j")), w.sink.positions[0], c)
        w.env.run(until=13.5)
        assert b.current_node == w.node("SA0") and b.state is AGVState.IDLE and w.env.failure is None
        assert w.coordinator.view.standard_target(b) is None  # the junction is held: no way out now
        legs = routed(replay, "B-0")
        assert legs[1] == (10.0, ["P0_2", "P0_1", "P0_0", "SA0", "SJ0", "SJ1", "SJ2", "ST"], "rest")
        w.env.run(until=60.0)
        assert w.env.failure is None
        out = [leg for leg in routed(replay, "B-0") if leg[0] >= 13.0]
        if isinstance(rest, Staying):
            assert rest.stays == [(13.0, "B-0")]  # stayed: legal, not failed
            assert out[0][0] == routed(replay, "C-0")[-1][0] == 51.0  # C-0's rest move: it was raised idle then
        else:
            answers = [(when, answer) for when, answer in rest.answers if 13.0 <= when < 23.0]
            assert answers == [(13.0, None)] and not any(isinstance(answer, Wait) for _, answer in rest.answers)
            assert out[0][0] == 23.0 and (23.0, "B-0") in rest.freed
        assert out[0][1][:2] == ["SA0", "SJ0"]
        assert b.current_node not in w.fleets["B"].executor.lane_nodes and not w.fleets["B"].executor.head(b)


@pytest.mark.parametrize("kind", ["reroute", "step_aside"])
def test_no_reroute_or_step_aside_is_offered_on_a_head(kind: str) -> None:
    """Two-way aisles and a zone ``up`` with hold-back over ``SJ1`` and the segment ``SJ0``-``SJ1``, held by ``C-0``
    idle on ``SJ1`` (no make-way). ``B-0`` leaves row 0 for ``ST``: the claim of its leg onto ``SJ0`` holds ``up`` back,
    so it waits on ``SA0``, though ``SJ0`` is free. A reroute around ``up`` (by ``SB``, ``EB`` and the end aisle) or a
    step aside to ``SB`` would be admissible; both are refused while it stands on its head, and it goes on by its route
    once ``C-0`` has left."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    policy = Offers("B-0", kind)
    w = lane_world(env, aisles="two_way", policy=policy, fleets={"B": ("SRC",), "C": ("SJ1",)})
    zones = lane_zones(3, 4, "lane")
    zones["up"] = {"members": ["SJ1", ("SJ0", "SJ1")], "capacity": 1, "hold_back": True}
    env.layout.set_network(Explicit(lane_graph(3, 4, "two_way"), zones=zones))
    env.activate()
    b = w.vehicles["B-0"]
    mission = w.fleets["B"].assign(pallet_of(w.source), w.area.position(0, 2), b)
    env.run(until=11.0)
    assert mission.concluded_at == 10.0
    w.fleets["B"].send(b, w.node("ST"), "make_way")
    env.run(until=20.0)
    assert policy.offered == [(14.0, "SA0"), (14.0, "SA0")]  # the wait opened, then a review: both offers refused
    assert b.current_node == w.node("SA0") and b.state is AGVState.TRAFFIC_WAIT
    w.fleets["C"].send(w.vehicles["C-0"], w.node("ET"), "make_way")
    env.run(until=60.0)
    legs = routed(replay, "B-0")
    assert legs[1] == (11.0, ["P0_2", "P0_1", "P0_0", "SA0", "SJ0", "SJ1", "SJ2", "ST"], "make_way")
    assert len(legs) == 2 and b.current_node == w.node("ST") and env.failure is None


@pytest.mark.parametrize("tail", [True, False])
def test_a_step_aside_avoids_only_the_junctions_of_the_row_its_travel_enters(tail: bool) -> None:
    """Two-way aisles; ``C-0`` waits on ``EB``, the node before the junction ``EJ0``, and is offered a step aside at
    each review (no idle blocker makes way). The standard search's two cheapest nodes from ``EB`` are ``EJ0`` and
    ``SNK``, both 2 m away, and ``EJ0`` has the lesser id.

    With a tail: ``B-0`` has dropped a pallet off at ``P(0,0)`` and stands idle in row 0, holding its zone; ``C-0``,
    sent at 10 to pick up at ``P(0,3)`` from the end side, waits on ``EB`` from 12, its claim onto ``EJ0`` holding the
    zone back. ``EJ0`` is a junction of the row its tail enters, refused (its route from ``EJ0`` would wait there for
    the row); it steps aside to ``SNK``. Without a tail: ``C-0``, sent at 10 to ``ET``, waits on ``EB`` for a zone
    ``up`` with hold-back over ``EJ1`` and the segment ``EJ0``-``EJ1``, held by ``D-0`` idle on ``EJ1``; its route
    enters no row, so it steps aside to ``EJ0``, a junction too."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w = lane_world(
        env, aisles="two_way", policy=Offers("C-0", "step_aside"), fleets={"B": ("SRC",), "C": ("SNK",), "D": ("EJ1",)}
    )
    zones = lane_zones(3, 4, "lane")
    zones["up"] = {"members": ["EJ1", ("EJ0", "EJ1")], "capacity": 1, "hold_back": True}
    env.layout.set_network(Explicit(lane_graph(3, 4, "two_way"), zones=zones))
    picked = create_pallet(w.area.position(0, 3), SKU_A)
    env.activate()
    b, c = w.vehicles["B-0"], w.vehicles["C-0"]
    if tail:
        mission = w.fleets["B"].assign(pallet_of(w.source), w.area.position(0, 0), b)
        env.run(until=10.0)
        assert mission.concluded_at is not None and b.current_node == w.node("P0_0")
        w.fleets["C"].assign(picked, w.sink.positions[0], c)
    else:
        env.run(until=10.0)
        w.fleets["C"].send(c, w.node("ET"), "rest")
    env.run(until=13.0)
    first, aside = routed(replay, "C-0")[:2]
    if tail:
        assert first == (10.0, ["SNK", "EB", "EJ0", "EA0", "P0_3"], "travel")
        assert aside == (12.0, ["EB", "SNK"], "step_aside")
    else:
        assert first == (10.0, ["SNK", "EB", "EJ0", "EJ1", "EJ2", "ET"], "rest")
        assert aside == (12.0, ["EB", "EJ0"], "step_aside")
    assert env.failure is None


def test_the_junctions_of_a_row_are_its_lanes_junctions() -> None:
    """``tail_junctions`` from either access node of each row gives the row's ``Lane.junctions``, in a two-way lane
    world with a node ``X`` joined both ways to the position ``P1_1``, which the lane resolution accepts and which is
    no junction; for a node that is not a lane node it gives none."""
    env = Environment()
    w = lane_world(env, aisles="two_way")
    graph = lane_graph(3, 4, "two_way")
    x = Node("X", 3.0, 3.0)
    p11 = next(node for node in graph.nodes if node.id == "P1_1")
    arcs = [Arc(source, target, bidirectional=False) for source in graph.nodes for target, _ in graph.outgoing(source)]
    env.layout.set_network(
        Explicit(LayoutGraph([*graph.nodes, x], [*arcs, Arc(p11, x)]), zones=lane_zones(3, 4, "lane"))
    )
    env.activate()
    lanes = w.area.lanes()
    resolved, travels = w.fleets["B"].graph, w.fleets["B"].executor.travels
    assert len(lanes) == 3 and w.node("X") in resolved.neighbors(w.node("P1_1"))
    for lane in lanes:
        for access in (lane.nodes[0], lane.nodes[-1]):
            assert travels.tail_junctions((access,)) == frozenset(lane.junctions)
    assert travels.tail_junctions((w.node("SB"),)) == frozenset()


def test_a_mission_given_up_on_the_access_node_stands_out_its_delay_there_and_retries_by_its_head() -> None:
    w, replay = world(junction=True, policy=GivesUp("B-0", retry_after=3.0))
    rest = Logged()
    w.coordinator.controller = Controller(rest=rest)
    w.env.activate()
    b, c = w.vehicles["B-0"], w.vehicles["C-0"]
    fleet = w.fleets["B"]
    first = fleet.assign(pallet_of(w.source), w.area.position(0, 2), b)
    second = fleet.assign(pallet_of(w.source, 1), w.sink.positions[0], b, after=first)
    w.fleets["C"].assign(pallet_of(holder(w, "j")), w.sink.positions[1], c)
    w.env.run(until=13.5)
    assert b.current_node == w.node("SA0") and b.state is AGVState.TRAFFIC_WAIT and second.give_ups == 1
    assert w.coordinator.view.delayed(b) and not any(
        getattr(answer, "agv", None) is b for _, answer in rest.answers
    )  # the stock rest slot leaves it
    fleet.send(b, w.node("ST"), "make_way")  # a make-way move during the delay starts with the head
    w.env.run(until=14.5)
    assert routed(replay, "B-0")[-1][1][:2] == ["SA0", "SJ0"]
    assert b.current_node == w.node("SA0") and b.state is AGVState.TRAFFIC_WAIT  # the move gave up; the delay goes on
    w.env.run()
    retries = [leg for leg in routed(replay, "B-0") if leg[2] == "travel" and leg[1][-1] == "SRC" and leg[0] > 13.0]
    assert [leg[0] for leg in retries][:1] == [16.0] and all(leg[1][:2] == ["SA0", "SJ0"] for leg in retries)
    assert second.concluded_at is not None and w.env.failure is None


def battery_world(env: Environment, **options: Any) -> tuple[LaneWorld, Fleet, AGV, ChargingStation]:
    """A lane world with the fleet ``C`` of one vehicle on ``SNK`` and a fleet ``K`` of one vehicle ``K-0`` on ``SRC``
    with a battery of 100 and a charging station on ``ST``, joined to the coordinator; not activated."""
    w = lane_world(env, fleets={"C": ("SNK",)}, **options)
    station = ChargingStation(env=env, name="station", node=w.ref("ST"), n_slots=1)
    kind = replace(LANE_TYPE, name="battery", battery_capacity=100.0)
    agv = AGV(env=env, agv_type=kind, agv_id="K-0", initial_node=w.ref("SRC"))
    fleet = Fleet(
        env=env,
        graph=env.layout.graph(),
        vehicles=[agv],
        charging_stations=[station],
        traffic_controller=w.traffic,
        name="K",
    )
    w.coordinator.add(fleet)
    return w, fleet, agv, station


@pytest.mark.parametrize("command", ["assign", "charge"])
@pytest.mark.parametrize(
    ("when", "start", "head"),
    [
        (11.5, "P0_1", ["P0_1", "P0_0", "SA0"]),
        (12.5, "P0_0", ["P0_0", "SA0"]),
        (13.5, "SA0", ["SA0"]),
        (14.5, "SJ0", []),
    ],
)
def test_a_command_given_during_a_move_out_of_a_row_starts_with_the_rest_of_the_head(
    command: str, when: float, start: str, head: list[str]
) -> None:
    """``K-0`` drops off at ``P(0,2)`` and is sent to rest on ``SRT`` at 11; at `when` it is on its way out of row 0
    and an interrupt would stop it at `start`, a later node of its head or the junction beyond it. The view's costs from
    ``view.node``, and an ``assign`` or a ``charge`` given then, start there with the rest of the head."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w, fleet, agv, station = battery_world(env)
    env.activate()
    view, lanes = w.coordinator.view, fleet.executor.lanes
    fleet.assign(pallet_of(w.source), w.area.position(0, 2), agv)
    env.run(until=11.0)
    fleet.send(agv, w.node("SRT"), "rest")
    env.run(until=when)
    assert fleet.start_node(agv) == view.node(agv) == w.node(start)
    goal = w.source.positions[0].node if command == "assign" else station.node
    composed = lane_route(
        fleet.router,
        fleet.traffic_controller.view,
        RouteRequest(agv, w.node(start), goal),
        lane_nodes=lanes,
        head=tuple(w.node(node) for node in head),
    )
    assert composed is not None and view.route_cost(agv, view.node(agv), goal) == composed.cost
    if command == "assign":
        mission = fleet.assign(pallet_of(w.source, 1), w.sink.positions[0], agv)
    else:
        fleet.charge(agv, station, 1.0)
    env.run(until=60.0)
    reason = "travel" if command == "assign" else "charging"
    leg = next(nodes for t, nodes, why in routed(replay, "K-0") if t > when and why == reason)
    assert leg == ids(composed.nodes) and leg[: len(head)] == head
    assert [node for node in leg if w.node(node) in lanes] == head and env.failure is None
    if command == "assign":
        assert mission.concluded_at is not None


def test_a_charge_given_up_on_the_access_node_keeps_its_place_and_retries_by_its_head() -> None:
    """``K-0`` drops off at ``P(0,2)`` and is charged at once at the station on ``ST``; its charge travel stops on
    ``SA0`` while ``C-0`` holds the junction and gives up: it stands out the delay there in ``CHARGING_WAIT`` with its
    place reserved, the rest slot leaves it, and each retry starts with its head."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w, fleet, agv, station = battery_world(env, policy=GivesUp("K-0", retry_after=3.0))
    j = Buffer(env=env, name="j", node=w.ref("SJ0"), capacity=1, initial={SKU_A: 1}, pick_time=10.0)
    rest = Logged()
    w.coordinator.controller = Controller(charging=ThresholdThenFull(threshold=1.0), rest=rest)
    env.activate()
    mission = fleet.assign(pallet_of(w.source), w.area.position(0, 2), agv)
    w.fleets["C"].assign(pallet_of(j), w.sink.positions[0], w.vehicles["C-0"])
    env.run(until=13.5)
    assert mission.concluded_at == 10.0 and fleet.charging(agv)
    assert agv.current_node == w.node("SA0") and agv.state is AGVState.CHARGING_WAIT
    assert w.coordinator.view.delayed(agv) and agv in station.reserved
    env.run(until=60.0)
    charging = [leg for leg in routed(replay, "K-0") if leg[2] == "charging"]
    assert charging[0][1][:5] == ["P0_2", "P0_1", "P0_0", "SA0", "SJ0"]
    retries = [leg for leg in charging if 10.0 < leg[0] < 30.0]
    assert [leg[0] for leg in retries] == [16.0, 19.0, 22.0, 25.0]  # every 3 s: the junction is held until 23
    assert all(leg[1] == ["SA0", "SJ0", "SJ1", "SJ2", "ST"] for leg in retries) and env.failure is None
    left = retries[-1][0]  # the travel that reached the station: until then the rest slot never moved K-0
    assert not any(getattr(answer, "agv", None) is agv for when, answer in rest.answers if when <= left)


# --- a mission that pre-empts a rest move does not start on the junction of its own row ------------------------------


def two_lane_graph(rows: int, columns: int) -> LayoutGraph:
    """The two-way lane graph with passing arcs along both aisles (the plant's two-lane backbones)."""
    graph = lane_graph(rows, columns, "two_way")
    aisle = {f"{side}{name}" for side in "SE" for name in ("B", "T", *(f"J{row}" for row in range(rows)))}
    arcs = [
        Arc(source, target, bidirectional=False, passing=source.id in aisle and target.id in aisle)
        for source in graph.nodes
        for target, _ in graph.outgoing(source)
    ]
    return LayoutGraph(graph.nodes, arcs)


def preempted_world(
    aisles: Literal["loop", "crossing", "two_way", "two_lane"], policy: Any
) -> tuple[LaneWorld, FullReplay, LaneMonitor | None]:
    """Fleet ``C`` with ``C-0`` on ``SNK`` and ``C-1`` on ``ERB`` (on ``ET`` for ``two_way`` and ``two_lane``: two-way
    aisles, those of ``two_lane`` with aisle nodes of capacity 2 and arcs along the aisles that are passing), pallets on
    ``P(1,3)`` and ``P(1,2)``, a sink ``drain`` on ``ST``, a lane monitor except for ``two_lane`` (its reference has
    every node of capacity 1). Activated."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w = lane_world(
        env,
        aisles="two_way" if aisles == "two_lane" else aisles,
        policy=policy,
        fleets={"C": ("SNK", "ET" if aisles in ("two_way", "two_lane") else "ERB")},
    )
    monitor = None
    if aisles == "two_lane":
        capacities = {f"{side}{name}": 2 for side in "SE" for name in ("B", "T", "J0", "J1", "J2")}
        env.layout.set_network(Explicit(two_lane_graph(3, 4), zones=lane_zones(3, 4, "lane"), capacities=capacities))
    else:
        monitor = LaneMonitor(
            env,
            w.traffic,
            list(w.fleets.values()),
            w.vehicles,
            reference=reference_of(
                lane_graph(3, 4, aisles),
                lane_zones(3, 4, "lane"),
                derive_corridors=True,
                rows=support_lanes(3, 4),
            ),
            lanes=support_lanes(3, 4),
            extents=dict.fromkeys(w.vehicles, 0.0),
            plain=set(w.vehicles),
        )
    Buffer(env=env, name="drain", node=w.ref("ST"), capacity=1, sink=True)
    create_pallet(w.area.position(1, 3), SKU_A)
    create_pallet(w.area.position(1, 2), SKU_A)
    env.activate()
    return w, replay, monitor


def run_preempted(w: LaneWorld, from_top: bool) -> tuple[Any, Any, list[str]]:
    """The script of the pre-emption tests: ``C-0`` assigned the pallet of ``P(1,3)`` at 0, to the drain on ``ST``
    (where it stays idle, off the way of ``C-1``), ``C-1`` sent to rest at 3.5 (5.6 with two-way aisles) and assigned
    the pallet of ``P(1,2)`` at 9.2, to the sink; runs to 300 within a bound of steps. Returns both missions and what
    the view predicted at 9.2: ``view.node`` of ``C-1``, with ``pick_up`` the position of ``P(1,2)`` and with
    ``pick_up`` a source position."""
    env, fleet, view = w.env, w.fleets["C"], w.coordinator.view
    c1 = w.vehicles["C-1"]
    first = fleet.assign(position_pallet(w, 1, 3), holder(w, "drain").positions[0], w.vehicles["C-0"])
    env.run(until=5.6 if from_top else 3.5)
    fleet.send(c1, w.node("EB" if from_top else "ET"), "rest")
    env.run(until=9.2)
    origin = w.area.position(1, 2)
    predicted = [view.node(c1).id, view.node(c1, pick_up=origin).id, view.node(c1, pick_up=w.source.positions[0]).id]
    assert fleet.start_node(c1, pick_up=origin).id == predicted[1]
    second = fleet.assign(position_pallet(w, 1, 2), w.sink.positions[0], c1)
    bounded(env, 100_000)
    env.run(until=300.0)
    return first, second, predicted


def position_pallet(w: LaneWorld, row: int, column: int) -> Any:
    pallet = w.area.position(row, column).pallet
    assert pallet is not None
    return pallet


@pytest.mark.parametrize(
    ("aisles", "policy"),
    [
        ("loop", "wait_only"),
        ("crossing", "wait_only"),
        ("loop", "standard"),
        ("two_way", "wait_only"),
        ("two_lane", "wait_only"),
    ],
)
def test_a_mission_that_preempts_a_rest_move_does_not_start_on_the_junction_of_its_row(
    aisles: Literal["loop", "crossing", "two_way", "two_lane"], policy: str
) -> None:
    """``C-0`` is assigned the pallet of ``P(1,3)`` at 0 and picks it up from 8 to 9; ``C-1`` is sent to rest at 3.5 (to
    ``ET`` up the one-way aisle, passing ``EJ0`` at 7.5; with two-way aisles, single-lane or with two lanes, from ``ET``
    down to ``EB`` at 5.6, passing ``EJ2`` at 7.6) and is assigned the pallet of ``P(1,2)`` at 9.2, on its way to
    ``EJ1``, the junction of row 1. Its move does not come to rest there but one node further on its route (``EJ2``;
    ``EJ0`` with two-way aisles), where its mission starts, as ``view.node`` with ``pick_up`` predicts: no deadlock,
    both missions conclude, and no vehicle waits for a row on its access node or junction."""
    w, replay, monitor = preempted_world(aisles, WaitOnly() if policy == "wait_only" else StandardTrafficPolicy())
    env = w.env
    two_way = aisles in ("two_way", "two_lane")
    first, second, predicted = run_preempted(w, two_way)
    beyond = "EJ0" if two_way else "EJ2"
    assert predicted == ["EJ1", beyond, "EJ1"]  # a pick-up outside the row stops the move on EJ1, as before
    assert env.failure is None
    assert first.concluded_at is not None and second.concluded_at is not None
    leg = next(leg for leg in routed(replay, "C-1") if leg[2] == "travel")  # the first travel of its mission
    assert leg[0] == (11.6 if two_way else 11.5) and leg[1][0] == beyond
    assert leg[1][-3:] == ["EA1", "P1_3", "P1_2"]
    if monitor is not None:
        assert monitor.violations == []


class StallsOn(Steady):
    """The lane worlds' constant 1 m/s, except on an arc whose speed limit is 0.5, which no vehicle can travel."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return math.inf if speed_limit == 0.5 else super().travel_time(distance, load_weight, battery_level)


@pytest.mark.parametrize("at_rest", ["waiting", "turning"])
def test_a_mission_given_at_rest_on_a_junction_of_its_row_starts_past_it(
    at_rest: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``B-0`` drops a pallet off at ``P(1,0)``, by ``SJ1`` and ``SA1``, and is sent at 20 to rest on ``ST``: back
    through ``SA1``, ``SJ1``, ``SJ2``. At 25 it stands at rest on ``SJ1``, a junction of row 1: waiting from 22 for
    ``SJ2``, where ``D-0`` stands idle until it is sent off at 30; or turning there from 24 to 26 (a type that turns
    for 2 s). It is assigned the pallet of ``P(1,3)``, in row 1: it waits or turns on, travels to ``SJ2`` and its
    mission starts there, as ``view.node`` with ``pick_up`` predicted."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    if at_rest == "turning":
        monkeypatch.setattr(
            lane_support, "LANE_TYPE", replace(LANE_TYPE, turn_time=lambda angle: 2.0 if abs(angle) > 1e-9 else 0.0)
        )
    waiting = at_rest == "waiting"
    w = lane_world(env, policy=WaitOnly(), fleets={"B": ("SRC",), "D": ("SJ2",)} if waiting else {"B": ("SRC",)})
    create_pallet(w.area.position(1, 3), SKU_A)
    env.activate()
    b, fleet, view = w.vehicles["B-0"], w.fleets["B"], w.coordinator.view
    fleet.assign(pallet_of(w.source), w.area.position(1, 0), b)
    env.run(until=20.0)
    fleet.send(b, w.node("ST"), "rest")
    env.run(until=25.0)
    expected = AGVState.TRAFFIC_WAIT if waiting else AGVState.UNLOADED_TRAVEL
    assert b.current_node == w.node("SJ1") and b.state is expected
    origin = w.area.position(1, 3)
    assert view.node(b) == w.node("SJ1") and view.node(b, pick_up=origin) == w.node("SJ2")
    fleet.assign(position_pallet(w, 1, 3), w.sink.positions[0], b)
    if waiting:
        env.run(until=30.0)
        w.fleets["D"].send(w.vehicles["D-0"], w.node("ET"), "rest")
    env.run(until=40.0)
    rested = 32.0 if waiting else 28.0  # 2 s up from SJ1 once D-0 has left SJ2, or once the turn ended
    leg = next(leg for leg in routed(replay, "B-0") if leg[2] == "travel" and leg[0] > 20.0)
    assert leg[0] == rested and leg[1][0] == "SJ2" and leg[1][-3:] == ["EJ1", "EA1", "P1_3"]
    assert env.failure is None


@pytest.mark.parametrize("kind", ["reroute", "step_aside"])
def test_a_move_that_goes_on_past_a_junction_is_not_rerouted_or_stepped_aside(kind: str) -> None:
    """Two-way aisles. ``D-0`` picks a pallet up on ``SJ2`` until 31 (a buffer whose pick-up takes 30 s more) for a
    drain on ``ET``. ``B-0`` drops a pallet off at ``P(1,0)`` and is sent at 20 to rest on ``ST``; at 21.5, on its way
    to ``SJ1``, it is assigned the pallet of ``P(1,3)``. Its move goes on past ``SJ1``, a junction of row 1, and waits
    there from 22 for ``SJ2``; the wait is offered a reroute (there is a way round ``SJ2``) or a step aside at each
    review and refuses it, and the mission starts on ``SJ2`` once ``D-0`` has left it."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    policy = Offers("B-0", kind)
    w = lane_world(env, aisles="two_way", policy=policy, fleets={"B": ("SRC",), "D": ("SJ2",)})
    Buffer(env=env, name="j2", node=w.ref("SJ2"), capacity=1, initial={SKU_A: 1}, pick_time=30.0)
    Buffer(env=env, name="drain", node=w.ref("ET"), capacity=1, sink=True)
    create_pallet(w.area.position(1, 3), SKU_A)
    env.activate()
    b, fleet = w.vehicles["B-0"], w.fleets["B"]
    w.fleets["D"].assign(pallet_of(holder(w, "j2")), holder(w, "drain").positions[0], w.vehicles["D-0"])
    fleet.assign(pallet_of(w.source), w.area.position(1, 0), b)
    env.run(until=20.0)
    fleet.send(b, w.node("ST"), "rest")
    env.run(until=21.5)
    assert fleet.start_node(b, pick_up=w.area.position(1, 3)) == w.node("SJ2")
    fleet.assign(position_pallet(w, 1, 3), w.sink.positions[0], b)
    env.run(until=40.0)
    on_junction = [offer for offer in policy.offered if offer[0] < 33.0]  # later ones are the mission's own waits
    assert on_junction and all(offer == (22.0, "SJ1") for offer in on_junction)
    leg = next(leg for leg in routed(replay, "B-0") if leg[2] == "travel" and leg[0] > 20.0)
    assert leg[0] == 33.0 and leg[1][0] == "SJ2" and env.failure is None


class VictimFirst(StandardTrafficPolicy):
    """The standard policy, except that no idle vehicle is asked to make way and that a deadlock with ``B-0`` offers
    ``B-0`` a give-up, a reroute or a step aside (`kind`) before the standard attempts."""

    def __init__(self, kind: str) -> None:
        super().__init__()
        self.kind = kind

    def on_deadlock(self, waits: Any, view: TrafficView) -> Any:
        first = []
        for wait in waits:
            if wait.agv.id == "B-0":
                around = frozenset(resource for blocker in wait.blockers for resource in blocker.resources)
                reaction = {"give_up": GiveUp(1.0), "reroute": Reroute(around), "step_aside": StepAside()}[self.kind]
                first.append((wait.agv, reaction))
        return [*first, *super().on_deadlock(waits, view)]

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> StayIdle:
        return StayIdle()


@pytest.mark.parametrize("kind", ["give_up", "reroute", "step_aside"])
def test_a_move_announced_to_go_on_past_a_junction_refuses_a_reaction_before_the_interrupt_arrives(kind: str) -> None:
    """Two-way aisles; ``B-0`` drops a pallet off at ``P(1,0)`` and is sent at 20 to rest on ``ST``; from 22 it waits on
    ``SJ1``, a junction of row 1, for ``SJ2``, where ``D-0`` stands idle. At 25, in one instant, ``D-0`` is sent down to
    ``SB`` and ``B-0`` is assigned the pallet of ``P(1,3)``: ``D-0``'s travel starts before ``B-0``'s interrupt arrives,
    and its first wait, for ``SJ1``, closes a deadlock with ``B-0``, which the policy offers ``B-0`` first. ``B-0``'s
    move is already announced to go on to ``SJ2``, so it refuses; ``D-0`` is rerouted, and ``B-0``'s mission starts on
    ``SJ2``, as validated. (A give-up would end the move on ``SJ1``, and a reroute or a step aside stop it on ``SJ0``,
    the stop's index read on the new route.)"""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w = lane_world(env, aisles="two_way", policy=VictimFirst(kind), fleets={"B": ("SRC",), "D": ("SJ2",)})
    create_pallet(w.area.position(1, 3), SKU_A)
    env.activate()
    b, fleet = w.vehicles["B-0"], w.fleets["B"]
    fleet.assign(pallet_of(w.source), w.area.position(1, 0), b)
    env.run(until=20.0)
    fleet.send(b, w.node("ST"), "rest")
    env.run(until=25.0)
    assert b.current_node == w.node("SJ1") and b.state is AGVState.TRAFFIC_WAIT
    w.fleets["D"].send(w.vehicles["D-0"], w.node("SB"), "rest")
    assert fleet.start_node(b, pick_up=w.area.position(1, 3)) == w.node("SJ2")
    mission = fleet.assign(position_pallet(w, 1, 3), w.sink.positions[0], b)
    env.run(until=60.0)
    (deadlock,) = replay.of(TrafficDeadlock)
    assert float(deadlock.t) == 25.0 and deadlock.victim == "D-0"
    (interrupted,) = [event for event in replay.of(AgvMoveInterrupted) if event.agv == "B-0"]
    assert (float(interrupted.t), interrupted.node) == (27.0, "SJ2")
    leg = next(leg for leg in routed(replay, "B-0") if leg[2] == "travel" and leg[0] > 20.0)
    assert leg[0] == 27.0 and leg[1][0] == "SJ2" and mission.concluded_at is not None and env.failure is None


@pytest.mark.parametrize("kind", ["give_up", "reroute", "step_aside"])
def test_a_reaction_accepted_before_the_announcement_stops_the_move_where_it_stands(kind: str) -> None:
    """The world of the previous test, in the reverse order. At 25 a process sends ``D-0`` down to ``SB``, whose first
    wait closes a deadlock with ``B-0``; the policy offers ``B-0`` the reaction first, and ``B-0``, not yet announced to
    go on, accepts it. In the same instant, after the deadlock and before the reaction is carried out, the process
    assigns ``B-0`` the pallet of ``P(1,3)``. The travel's way on is decided already: ``start_node`` with ``pick_up``
    answers ``SJ1``, where ``B-0`` stands, and the interrupt stops the move there at once, as predicted; the accepted
    reaction is not carried out. (With a prediction of ``SJ2`` a give-up would start the mission on ``SJ1`` without
    ``agv.move_interrupted``, and a reroute or a step aside stop the move on ``SJ0``.)"""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w = lane_world(env, aisles="two_way", policy=VictimFirst(kind), fleets={"B": ("SRC",), "D": ("SJ2",)})
    create_pallet(w.area.position(1, 3), SKU_A)
    env.activate()
    b, fleet = w.vehicles["B-0"], w.fleets["B"]
    fleet.assign(pallet_of(w.source), w.area.position(1, 0), b)
    env.run(until=20.0)
    fleet.send(b, w.node("ST"), "rest")
    predicted: list[Node] = []
    missions: list[Any] = []

    def script() -> Any:
        yield env.timeout(5.0)
        w.fleets["D"].send(w.vehicles["D-0"], w.node("SB"), "rest")
        yield env.timeout(0)  # D-0's travel starts and the deadlock is resolved; B-0's reaction is not carried out yet
        predicted.append(fleet.start_node(b, pick_up=w.area.position(1, 3)))
        missions.append(fleet.assign(position_pallet(w, 1, 3), w.sink.positions[0], b))

    env.process(script())
    env.run(until=80.0)
    (deadlock,) = replay.of(TrafficDeadlock)
    assert (float(deadlock.t), deadlock.victim, deadlock.action) == (25.0, "B-0", kind)
    assert predicted == [w.node("SJ1")]
    (interrupted,) = [event for event in replay.of(AgvMoveInterrupted) if event.agv == "B-0"]
    assert (float(interrupted.t), interrupted.node) == (25.0, "SJ1")
    leg = next(leg for leg in routed(replay, "B-0") if leg[2] == "travel" and leg[0] > 20.0)
    assert leg[0] == 25.0 and leg[1][0] == "SJ1" and missions[0].concluded_at is not None and env.failure is None


@pytest.mark.parametrize("when", [9.2, 12.0])
def test_a_move_whose_run_stalls_on_the_junction_ends_there(when: float, monkeypatch: pytest.MonkeyPatch) -> None:
    """I1's world with the arc from ``EJ1`` to ``EJ2`` one that no vehicle can travel (its travel time is infinite), and
    ``C-0`` on a rest move up the east aisle, which stalls on ``EJ1`` from 9.5. Assigned the pallet of ``P(1,2)`` at
    9.2, as it moves to ``EJ1``, it was to go on to ``EJ2`` (the prediction cannot know that the run will stall); its
    run from ``EJ1`` stalls, and the move ends on ``EJ1`` at 9.5. Assigned at 12, stalled on ``EJ1``, it is predicted
    and stopped there at once. Either way the mission starts on ``EJ1``."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    monkeypatch.setattr(lane_support, "LANE_TYPE", replace(LANE_TYPE, speed_profile=StallsOn()))
    w = lane_world(env, policy=WaitOnly(), fleets={"C": ("ERB",)})
    graph = lane_graph(3, 4, "loop")
    arcs = [
        Arc(source, target, bidirectional=False, speed_limit=0.5 if (source.id, target.id) == ("EJ1", "EJ2") else None)
        for source in graph.nodes
        for target, _ in graph.outgoing(source)
    ]
    env.layout.set_network(Explicit(LayoutGraph(graph.nodes, arcs), zones=lane_zones(3, 4, "lane")))
    agv = w.vehicles["C-0"]
    create_pallet(w.area.position(1, 2), SKU_A)
    env.activate()
    fleet = w.fleets["C"]
    env.run(until=3.5)
    fleet.send(agv, w.node("ET"), "rest")
    env.run(until=when)
    predicted = "EJ2" if when < 9.5 else "EJ1"
    assert fleet.start_node(agv, pick_up=w.area.position(1, 2)) == w.node(predicted)
    fleet.assign(position_pallet(w, 1, 2), w.sink.positions[0], agv)
    env.run(until=15.0)
    leg = next(leg for leg in routed(replay, "C-0") if leg[2] == "travel")
    assert leg[0] == max(when, 9.5) and leg[1][:2] == ["EJ1", "EA1"] and env.failure is None


# --- drop-offs and pick-ups into one row ------------------------------------------------------------------------------


def snapshot(w: LaneWorld) -> Any:
    return (
        {p.id: (p.state, p.reserved_by, p.exit_reserved_by) for p in (*w.area.positions, *w.source.positions)},
        {agv.id: (agv.queue, agv.mission) for agv in w.vehicles.values()},
    )


@pytest.mark.parametrize("second_vehicle", ["C-0", "B-0"])
@pytest.mark.parametrize(
    ("first", "second", "rule"), [(3, 1, "lane_conflict"), (1, 3, "lane_blocked")], ids=["3-then-1", "1-then-3"]
)
def test_two_drop_offs_into_one_row_from_one_side(first: int, second: int, rule: str, second_vehicle: str) -> None:
    w, replay = world()
    w.env.activate()
    b = w.vehicles["B-0"]
    confirmed = w.fleets["B"].assign(pallet_of(w.source), w.area.position(0, first), b)
    other = w.vehicles[second_vehicle]
    after = confirmed if other is b else None
    before, events = snapshot(w), len(replay.events)
    with pytest.raises(InvalidDecision) as refused:
        w.fleets[second_vehicle[0]].assign(pallet_of(w.source, 1), w.area.position(0, second), other, after=after)
    assert refused.value.rule == rule
    assert snapshot(w) == before and len(replay.events) == events


def test_a_pick_up_past_a_reserved_position_is_refused() -> None:
    w, replay = world()
    w.env.activate()
    w.fleets["B"].assign(pallet_of(w.source), w.area.position(0, 2), w.vehicles["B-0"])
    pallet = create_pallet(w.area.position(0, 0), SKU_A)  # picked up from the end side, past the reservation
    before, events = snapshot(w), len(replay.events)
    with pytest.raises(InvalidDecision) as refused:
        w.fleets["C"].assign(pallet, w.sink.positions[0], w.vehicles["C-0"])
    assert refused.value.rule == "lane_blocked"
    assert snapshot(w) == before and len(replay.events) == events


# --- revoke and the mission that follows ------------------------------------------------------------------------


def revoke_world(follower_from_row: bool) -> tuple[LaneWorld, FullReplay, Any, Any]:
    """B-0 idle on ``P(0,2)`` after a drop-off there from the start side, given M1 (the source to ``P(1,2)``) and M2
    after M1 (the pallet on ``P(0,3)`` to the sink when `follower_from_row`, else one of the source's)."""
    w, replay = world(rows=2, columns=4, fleets={"B": ("SRC",)})
    far = create_pallet(w.area.position(0, 3), SKU_A)
    w.env.activate()
    fleet, agv = w.fleets["B"], w.vehicles["B-0"]
    fleet.assign(pallet_of(w.source), w.area.position(0, 2), agv)
    w.env.run()
    assert agv.current_node == w.area.position(0, 2).node
    first = fleet.assign(pallet_of(w.source, 1), w.area.position(1, 2), agv)
    pallet = far if follower_from_row else pallet_of(w.source, 2)
    second = fleet.assign(pallet, w.sink.positions[0], agv, after=first)
    return w, replay, first, second


def test_a_revoke_whose_follower_would_leave_and_enter_one_row_again_is_refused() -> None:
    """Without M1, M2 would start on ``P(0,2)`` and leave row 0 by the start side to pick up on ``P(0,3)`` from the end
    side: no route has that shape, so the revoke is refused and nothing changes."""
    w, replay, first, second = revoke_world(follower_from_row=True)
    fleet = w.fleets["B"]
    before = (snapshot(w), first.state, second.after, w.sink.positions[0].reserved_by)
    events = len(replay.events)
    with pytest.raises(InvalidDecision) as refused:
        fleet.revoke(first)
    assert refused.value.rule == "unreachable"
    assert second.id in str(refused.value) and "AREA/3" in str(refused.value)
    assert (snapshot(w), first.state, second.after, w.sink.positions[0].reserved_by) == before
    assert len(replay.events) == events
    w.env.run()  # the run goes on as confirmed: M1, then M2 from row 1
    assert first.concluded_at is not None and second.concluded_at is not None


def test_a_revoke_whose_follower_stays_reachable_is_applied() -> None:
    w, replay, first, second = revoke_world(follower_from_row=False)
    w.fleets["B"].revoke(first)
    assert first.state.value == "revoked" and second.after is None
    assert w.vehicles["B-0"].queue == (second,)
    w.env.run()
    assert second.concluded_at is not None
    assert routed(replay, "B-0")[-2][1][:4] == ["P0_2", "P0_1", "P0_0", "SA0"]  # out of row 0 by its head


# --- the view ------------------------------------------------------------------------------------------------------


def test_the_view_composes_the_costs_of_positions() -> None:
    env = Environment(debug=True)
    w = lane_world(env)
    create_pallet(w.area.position(0, 0), SKU_A)
    env.activate()
    view, area = w.coordinator.view, w.area
    b, c = w.vehicles["B-0"], w.vehicles["C-0"]
    fleet = w.fleets["C"]
    target = area.position(1, 2)
    composed = lane_route(
        fleet.router,
        fleet.traffic_controller.view,
        RouteRequest(c, w.node("SNK"), target.node),
        lane_nodes=fleet.executor.lanes,
        tail=area.approach(target, "drop_off"),
    )
    assert composed is not None and composed.cost == 17.0
    assert view.route_cost(c, view.node(c), target, loaded=True) == composed.cost  # to drop off: by the start side
    assert view.route_cost(c, view.node(c), target) == 9.0  # to pick up: by the end side
    assert view.route_cost(c, target, w.sink.positions[0], loaded=True) == 21.0  # left by the end side, up EJ1
    assert view.route_cost(c, target, w.sink.positions[0]) == 29.0  # left by the start side, after a drop-off
    assert view.energy(c, view.node(c), target, loaded=True) == 0.0  # no battery; the composed route is walked
    assert view.route_cost(c, w.node("P0_1"), w.node("SNK")) == float("inf")  # not the vehicle's lane node
    assert view.route_cost(c, w.node("SNK"), w.node("P0_1")) == float("inf")  # a lane node, no approach
    assert view.route_cost(c, target, target) == 0.0  # on its goal
    # first_free skips a position whose path from the drop-off side is blocked by the pallet on P(0,0)
    assert view.first_free(area) is area.position(0, 1)
    assert view.first_free(area, b) is area.position(1, 0)
    # a vehicle in a row: its own node is an origin, with its way out
    w.fleets["B"].assign(pallet_of(w.source), area.position(1, 1), b)
    env.run()
    head = w.fleets["B"].executor.head(b)
    assert ids(head) == ["P1_1", "P1_0", "SA1"]
    out = lane_route(
        w.fleets["B"].router,
        w.fleets["B"].traffic_controller.view,
        RouteRequest(b, head[0], w.node("SNK")),
        lane_nodes=w.fleets["B"].executor.lanes,
        head=head,
    )
    assert out is not None and view.route_cost(b, view.node(b), w.node("SNK")) == out.cost
    assert view.route_cost(b, w.node("P1_0"), w.node("SNK")) == float("inf")  # on its head, but not its node


# --- the stock dispatch slots ask both checks ------------------------------------------------------------------------


@pytest.mark.parametrize("dispatch", [NearestIdle, RoundRobin])
def test_a_stock_dispatch_slot_never_proposes_what_the_holders_refuse(dispatch: Any) -> None:
    """A pallet on ``P(0,0)`` blocks the drop-off side of row 0, and the pallet on ``P(1,2)`` the pick-up side of
    ``P(1,0)``. The requests, in opening order: the pallet on ``P(1,0)`` to the sink, the pallet on ``P(1,2)`` to the
    sink, a pallet of the source into the area, a pallet of the source to ``P(0,1)``. The slot passes over the first
    until the pallet on ``P(1,2)`` has left, gives the third the first position the vehicle may drop off at, not
    ``P(0,1)``, and never serves the fourth; nothing is refused."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    w = lane_world(env, fleets={"B": ("SRC",)})
    area = w.area
    create_pallet(area.position(0, 0), SKU_A)
    behind = create_pallet(area.position(1, 0), SKU_A)
    blocking = create_pallet(area.position(1, 2), SKU_A)
    w.coordinator.controller = Controller(dispatch=dispatch())
    env.activate()
    view, b = w.coordinator.view, w.vehicles["B-0"]
    assert view.first_free(area) is area.position(0, 1)  # the position the slot proposed before R3
    assert area.check_reachable(area.position(1, 0), b, "pick_up") == "lane_blocked"
    first = w.coordinator.request(behind, w.sink)
    second = w.coordinator.request(blocking, w.sink)
    third = w.coordinator.request(pallet_of(w.source), area)
    fourth = w.coordinator.request(pallet_of(w.source, 1), area.position(0, 1))
    env.run()
    assert env.failure is None and fourth.open and fourth.mission is None
    missions = [request.mission for request in (first, second, third)]
    assert all(mission is not None and mission.concluded_at is not None for mission in missions)
    assert [mission.id for mission in missions] == ["mission-1", "mission-0", "mission-2"]  # type: ignore[union-attr]
    assert missions[0].confirmed_at >= missions[1].picked_up_at  # type: ignore[union-attr,operator]
    assert missions[2].destination is area.position(1, 0)  # row 0 is closed by P(0,0); P(1,0) is free again
    assert replay.of(MissionConcluded)
