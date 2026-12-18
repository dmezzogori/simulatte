"""Travel execution: moving an AGV along a route through the claims of its traffic controller.

:class:`TravelExecutor` runs the travels of whatever runs missions, its :class:`TravelHost`: it reads
the host's members and nothing else. For one travel it asks the host's router for a route, emits ``agv.routed``,
requests claims from the controller and waits, at rest and in ``TRAFFIC_WAIT``, while the claim it needs next is
pending. A vehicle whose profile reports kinematic limits moves in runs: it keeps claims one arc plus its braking
distance ahead, plans its speeds from its node to the last node it holds and passes nodes at speed. A
profile without limits traverses each arc rest to rest with its travel time and motion description. At a node the
AGV type's ``corner_speed`` caps the speed and its ``turn_time`` makes the vehicle stop and wait at rest before it
leaves. An arc for which a grant names a pass (``Granted.passings``) is crossed under the lower cap the pass gives
it. An interrupt received while moving truncates the plan at the first node of the horizon where the vehicle can be
at rest. A run plans to its claim horizon whatever the battery level: each arc's energy is drained on
arrival, and a drain that would take the level below zero fails the run.
With a controller that controls occupancy it keeps a trail of the nodes and segments behind the vehicle and
releases each when the tail clears it. A waiting travel answers the controller through its
:class:`~simulatte.intralogistics.traffic.WaitHooks`: it accepts a reroute or a step aside by staging the new route.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum, auto
from heapq import heapify, heappop
from typing import TYPE_CHECKING, NoReturn, Protocol, cast

import simpy

from simulatte._wire import FrozenMap, freeze, frozen_map, wire_float
from simulatte.events import Deltas
from simulatte.intralogistics.battery import Depleted
from simulatte.intralogistics.events import AgvMoveEnded, AgvMoveInterrupted, AgvMoveStarted, AgvRouted
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.kinematics import backward_pass, plan_run
from simulatte.intralogistics.lanes import lane_route, _row_junctions
from simulatte.intralogistics.network import Segment
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import (
    CongestionAwareRouter,
    FastestRouter,
    Route,
    RouteRequest,
    ShortestDistanceRouter,
    cannot_move,
    checked_limits,
    checked_turning,
    heading_changes,
)
from simulatte.intralogistics.speed import KinematicProfile, describe_motion
from simulatte.intralogistics.traffic import GaveUp, Granted, Rerouted, WaitHooks
from simulatte.intralogistics.traffic_view import ReservationView

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Sequence

    from simpy.events import ProcessGenerator, Timeout

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.battery import Battery
    from simulatte.intralogistics.graph import LayoutGraph
    from simulatte.intralogistics.kinematics import ArcProfile, Kinematics
    from simulatte.intralogistics.network import Claim, Resource
    from simulatte.intralogistics.parking import ParkingArea
    from simulatte.intralogistics.routing import Router
    from simulatte.intralogistics.speed import MotionDescription
    from simulatte.intralogistics.traffic import ClaimRequest, Passing, TrafficController

__all__ = ["TravelExecutor", "TravelHost", "TravelOutcome", "estimate_arc_energy", "standard_target"]


class TravelHost(Protocol):
    """What the travel executor reads of whatever runs its travels: a fleet's ``MissionExecutor``. The
    executor reads these members and nothing else.

    ``lane_nodes``, :meth:`head` and the ``tail`` of :meth:`TravelExecutor.travel` compose the routes into and out of
    lanes (:func:`~simulatte.intralogistics.lanes.lane_route`): with no lane node a travel asks its
    router once, as it always did.
    """

    @property
    def env(self) -> Environment:
        """The environment of the travels."""
        ...

    @property
    def graph(self) -> LayoutGraph:
        """The graph the travels run on: the layout's resolved graph, whose nodes are the canonical ones."""
        ...

    @property
    def router(self) -> Router:
        """The router of the travels and of the standard search."""
        ...

    @property
    def traffic_controller(self) -> TrafficController:
        """The controller that grants the travels' claims."""
        ...

    @property
    def lookahead_margin(self) -> float:
        """Distance added to the braking distance of a kinematic vehicle when its travels claim ahead."""
        ...

    @property
    def parking_areas(self) -> Sequence[ParkingArea]:
        """The parking areas the standard search for an idle vehicle prefers."""
        ...

    @property
    def service_nodes(self) -> frozenset[Node]:
        """The nodes an idle vehicle should not rest on."""
        ...

    @property
    def lane_nodes(self) -> frozenset[Node]:
        """The nodes of every lane; empty while there are no lanes."""
        ...

    def head(self, agv: AGV) -> tuple[Node, ...]:
        """The in-row path out from `agv`'s node, which a travel of `agv` must start with, or ``()``."""
        ...

    def departed(self, agv: AGV, node: Node) -> None:
        """`agv` leaves `node` for another node: called for every node it leaves, as each of its moves along an arc
        starts, the travel's goal included (a step aside can pass through the goal and come back to it). What the
        host holds at the goal for the travel in progress it keeps through such a departure, and releases when the
        travel ends away from the goal, as ``MissionExecutor`` does for the parking place of a rest move."""
        ...

    def may_give_up(self, agv: AGV, retry_after: float) -> bool:
        """Whether the waiting travel of `agv` may give up now, to retry after `retry_after` (the ``give_up`` hook).

        On a true answer the controller ends the wait with a give-up and the travel returns ``GAVE_UP``, which carries
        no delay, so a host that honours the delay keeps `retry_after` from this call. The answer does not decide how
        the travel ends: an interrupt delivered at the same instant wins, and the travel ends with the interrupt, not
        with ``GAVE_UP``. A host that stores `retry_after` here must clear it when the travel ends any other way."""
        ...

    def give_ups(self, agv: AGV) -> int:
        """The give-ups that count against a traffic policy's bound for `agv`'s travel so far (the ``give_ups`` hook):
        ``MissionExecutor`` answers its mission's for a mission's travel, for a rest or make-way move the vehicle's
        give-ups of moves since its last move that arrived or mission that concluded, and for a charge's travel
        the charge's."""
        ...


class TravelOutcome(Enum):
    """How a travel ended. A travel for which the router finds no route raises ``ValueError`` naming the
    router."""

    ARRIVED = auto()
    GAVE_UP = auto()


_OWN_REASONS = frozenset({"make_way", "rest", "charging"})
"""Purposes that ``agv.routed`` reports as its reason; every other purpose is reported as ``travel``."""

_BUILT_IN_ROUTERS = frozenset({ShortestDistanceRouter, FastestRouter, CongestionAwareRouter})
"""The router types whose routes are paths of the graph's own nodes and arcs by construction: the standard search
checks their routes only for the candidates it examines (an instance of a subclass is checked as any other router's).
For ``CongestionAwareRouter`` this holds only because its constructor refuses (``TypeError``) a base that is not exactly
a ``ShortestDistanceRouter`` or a ``FastestRouter``: its routes are its base's paths."""

_TOLERANCE = 1e-9
"""Relative slack when comparing a clear point with the odometer at the end of an arc."""

_STOP_SLACK = 1e-12
"""Relative slack on the braking distance when a stop request looks for the first node at which the AGV can be at rest,
the slack :func:`~simulatte.intralogistics.kinematics.plan_run` allows an entry speed."""


def estimate_arc_energy(
    battery: Battery, kin: Kinematics, length: float, load_weight: float, speed_limit: float | None
) -> float:
    """The energy estimated for an arc of `length` under the limits `kin`: the battery's depletion function
    at the arc cap ``u = min(v_max, speed_limit)``, at speed 0 for a vehicle that cannot move. The view's energy
    estimate (``View.energy``) uses it."""
    cap = kin.v_max if speed_limit is None else min(kin.v_max, speed_limit)
    return battery.estimate_energy(length, load_weight, max(cap, 0.0))


def _level_pct(agv: AGV) -> float:
    """The battery level of `agv` as a share of its capacity, the level its speed profile reads; 1.0 for a vehicle
    without a battery, which moves as with a full one."""
    battery = agv.battery
    return 1.0 if battery is None else battery.level_pct


def _arc_energy(agv: AGV, current: Node, next_node: Node, distance: float, load_weight: float, speed: float) -> float:
    """The energy of the arc from `current` to `next_node` by the battery's depletion function at `speed`; user code,
    so a value below zero or NaN raises `ValueError` naming the type and the arc. Not called for a vehicle without a
    battery."""
    battery = agv.battery
    assert battery is not None
    energy = battery.estimate_energy(distance, load_weight, speed)
    if not energy >= 0:
        raise ValueError(
            f"AGVType {agv.agv_type.name!r}: depletion_fn returned {energy} for the arc "
            f"{current.id}->{next_node.id} (distance {distance}, load {load_weight}, speed {speed}); it must be >= 0"
        )
    return energy


def _reached(clear: float, odometer: float) -> bool:
    """Whether the odometer value `odometer` has reached the clear point `clear`, allowing for rounding in the summed
    lengths."""
    return clear <= odometer + _TOLERANCE * max(1.0, abs(odometer))


def _check_route(host: TravelHost, route: Route, origin: Node, destination: Node) -> None:
    """Raise `ValueError`, naming the router's class, unless `route` is a simple path of arcs from `origin` to
    `destination` through the nodes of the host's graph themselves: an AGV moves to canonical nodes only, so a node
    equal to the graph's and another object is refused here, before any move."""
    nodes = route.nodes
    problem = None
    if not nodes or nodes[0] != origin:
        problem = f"it does not start at {origin.id}"
    elif nodes[-1] != destination:
        problem = f"it does not end at {destination.id}"
    elif len(set(nodes)) != len(nodes):
        problem = "it visits a node twice"
    elif len(nodes) == 1 and nodes[0] is not origin:  # the origin is the AGV's node, a node of the graph
        problem = f"its node {origin.id} is not the node of that id in the host's graph (equal to it, another object)"
    else:
        graph = host.graph
        for u, v in zip(nodes, nodes[1:]):
            arc = graph.arc_between(u, v)
            if arc is None:
                problem = f"there is no arc from {u.id} to {v.id}"
                break
            if arc.source is not u or arc.target is not v:  # the arcs of the resolved graph join its own nodes
                copy = u if arc.source is not u else v
                problem = (
                    f"its node {copy.id} is not the node of that id in the host's graph (equal to it, another object)"
                )
                break
    if problem is not None:
        raise ValueError(
            f"{type(host.router).__name__} returned an invalid route from {origin.id} to {destination.id}: {problem}"
        )


def _described(profile: ArcProfile) -> MotionDescription:
    """:meth:`ArcProfile.description` as the canonical map :func:`~simulatte._wire.freeze` makes of it.

    When the entry speed, the length and every phase value are exact floats, which ``freeze`` keeps as they are, the
    map is built directly with the phases as they are (tuples), without ``freeze``'s recursion over them; otherwise
    (a profile without phases, or numbers of another type) it is the plain description, which ``freeze`` converts. A
    profile has no phases when its arc is so short that every phase rounds to a duration of 0.
    """
    phases, v_in, length = profile.phases, profile.v_in, profile.length
    if not phases or type(v_in) is not float or type(length) is not float:
        return profile.description()
    for duration, accel in phases:
        if type(duration) is not float or type(accel) is not float:
            return profile.description()
    return frozen_map({"curve": "piecewise", "distance": length, "phases": phases, "v0": v_in})


def _node_of(agv: AGV) -> Node:
    """The node of `agv`, which every travel starts from and every vehicle at rest stands on; `RuntimeError` without
    one."""
    node = agv.current_node
    if node is None:
        raise RuntimeError(f"{agv.agv_id} has no current node")
    return node


def _first_claim_blocked(controller: ReservationController, agv: AGV, claim: Claim) -> bool:
    """Whether an item of `claim` that `agv` does not hold yet has holders that make it inadmissible for `agv` now: the
    first test of ``ReservationController``'s admissibility, which calls no user code; a claim it holds is never
    admissible."""
    ledger = controller.ledger
    return any(ledger.blockers(agv, item) for item in ledger.needed(agv, claim))


def standard_target(
    host: TravelHost,
    agv: AGV,
    *,
    concerned: Sequence[AGV] = (),
    idle: bool = False,
    purpose: str = "step_aside",
    load_weight: float = 0.0,
    exclude: Collection[Node] = (),
    roomy: bool = False,
) -> Node | None:
    """The node of the standard search for `agv`, or None when no node qualifies.

    A candidate is any node other than the AGV's that has a free slot now, that the host's router reaches with a
    first claim admissible now, and that does not lie ahead on the remaining route of an AGV in `concerned` unless it
    would still have a free slot for each of them after the move. The cheapest by router cost wins, ties by node id.

    With `idle` (the AGV will be idle on arrival) the node of a parking area with a free slot is taken first, cheapest
    first; failing that, the node is not a service node, not the root of a dead-end branch (an idle AGV there stops
    every vehicle that holds back for the branch; members stay valid) and not the node of a parking area that is full.
    A node that a pending claim names is not taken either unless it keeps a free slot for each of those claims after
    the move, and neither is a node whose route ends with a leg that needs a segment, zone or corridor named by a
    pending claim: an idle AGV moved out of one wait's way must not fill what another wait needs. Nor is a node whose
    route ends with a leg that needs a zone or corridor its holders make inadmissible for the AGV now: a node inside a
    full zone is no free rest, and the AGV would stop short of it and block the way.
    `purpose` and `load_weight` are those of the move the search is for; the router is asked with them, so that the
    search and the move make the same request apart from the destination. Nodes in `exclude` are never
    taken (a make-way move does not go back to a node the AGV made way from). With `roomy` (the fallback of a make-way
    move) the candidates are the service nodes and roots of capacity above 1, under every other rule except
    one: the segment of the last leg may be named by a pending claim, since the AGV comes to rest on a node with room,
    where its trail clears.

    The node returned is the candidate of least key ``(rank, cost, node id)`` among those that pass every check (rank
    0 for the node of a parking area with a free slot when `idle`, else 1); keys differ in their node ids. The order in
    which candidates are examined is not specified; the result is.

    Routes are composed with the host's lanes (:func:`~simulatte.intralogistics.lanes.lane_route`): each starts with
    ``host.head(agv)`` and has no other lane node, so a node of a lane is never a candidate.

    Unless it answers at once (last paragraph), the search asks the router once for each node that passes the checks
    that need no route, or twice when the host has lane nodes and the plain route crosses a row, in the order of
    ``view.graph.nodes``, and keeps each node that has a route with its key. It then
    examines the kept candidates from the least key up and returns the first that passes the checks of its route; those
    checks read the controller and the host without changing them, so the first that passes is the one of least key
    among all that pass. When the cost of a route is NaN or not exactly a ``float`` or an ``int`` (a subclass of either
    does not count), the candidates are examined in node order instead and their keys compared among those that pass
    only, so that no two costs are compared that the rule does not compare. A route is checked as a simple path of the
    host's graph from the AGV's node to the candidate, through the graph's own nodes (``ValueError`` otherwise). When
    the router's type is exactly one of the three built-in routers and the view's graph is the host's graph, a route is
    checked only when its candidate is examined: those routers return paths along the arcs of the view's graph, so the
    check cannot fail for them. Any other router's route, and every route under a view that shows another graph, is
    checked when the router returns it, so an invalid one raises wherever its candidate ranks.

    What user code can observe: ``route.cost`` is read for every routed candidate. Every router call of a search comes
    before the first check of a route that reads the controller or the view (the view's ``resources``, ``blockers``
    and ``admissible``, the controller's ``next_claim``, and a ``priority_fn`` through ``admissible``); with a router
    that is not built in, each of its routes is checked as it is returned, between the router calls. The user code
    those checks reach (a controller's ``priority_fn``, a custom view or controller) is called for the examined
    candidates only, and how many times it is called is not specified, so it must be a pure function of the model's
    state, as a function of the AGV alone is. An exception it raises for a candidate leaves the search only if that
    candidate is examined.

    Under the built-in controller and its own view (their types exactly ``ReservationController`` and its view, the
    view's graph the host's), the search relies on a property of that controller: a claim with an item that its
    holders make inadmissible for the AGV now (a blocked item, as ``view.blockers`` reports them) is never admissible.
    Every candidate's first claim holds the items of the leg by which its route leaves the AGV's node, so when every
    arc leaving that node has a blocked item now no candidate can pass, and an idle search (`idle`) answers None at
    once: it does not ask the router, reads no route cost, makes none of the checks above and calls no user code they
    would reach. The answer is the one the whole search gives when that search answers; where it would raise, from
    the router or from the check of an invalid route of a router that is not built in, the search answers None
    instead. A search that is not idle is not cut short. Under that controller and view, an examined candidate's
    first claim is also tested for a blocked item right after the check of its route and before every other check,
    once per distinct claim of the search; a candidate refused there reads neither the view nor ``priority_fn``,
    which the controller's own admissibility test does not read for such a claim either. Any other controller or view
    gets the whole search.
    """
    controller = host.traffic_controller
    view = controller.view
    origin = _node_of(agv)
    # the built-in controller and its own view, on the host's graph: a claim with a blocked item is never admissible
    built_in = type(controller) is ReservationController and type(view) is ReservationView and view.graph is host.graph
    if idle and built_in and all(view.blockers(agv, origin, target) for target, _ in host.graph.outgoing(origin)):
        return None  # every candidate's first claim holds the items of a leg leaving `origin`, all of them blocked
    ahead = [view.route_of(other)[1:] for other in concerned]
    lane_nodes, head = host.lane_nodes, host.head(agv)
    parking: set[Node] = set()  # nodes of parking areas with a free slot
    full: set[Node] = set()  # nodes of parking areas that are all full
    service: frozenset[Node] = frozenset()
    if idle:
        for area in host.parking_areas:
            (parking if area.available > 0 else full).add(area.node)
        full -= parking
        service = host.service_nodes
    # a built-in router's routes on the host's own graph are checked when examined, any other route when returned
    checked = type(host.router) not in _BUILT_IN_ROUTERS or view.graph is not host.graph
    keys: list[tuple[tuple[int, float, str], int]] = []  # each routed candidate's key and its index in `found`
    found: list[tuple[Node, Route]] = []
    ordered = True  # every cost is an exact float other than NaN or an exact int
    for node in view.graph.nodes:
        if node == origin or node in full or node in exclude:
            continue
        rank = 0 if node in parking else 1
        excluded = bool(rank) and (node in service or (idle and view.branch_root(node)))
        if roomy:
            if not excluded or view.capacity(node) < 2:
                continue  # the fallback looks only at service nodes and roots with room
        elif excluded:
            continue
        free = view.capacity(node) - len(view.holders(node))
        if free < 1:
            continue
        on_routes = sum(1 for route in ahead if node in route)
        if on_routes and free - 1 < on_routes:
            continue
        if idle:
            named = view.pending(node)
            if named and free - 1 < named:
                continue
        request = RouteRequest(agv, origin, node, load_weight, purpose=purpose)
        route = lane_route(host.router, view, request, lane_nodes=lane_nodes, head=head)
        if route is None:
            continue
        if checked:
            _check_route(host, route, origin, node)
        cost = route.cost
        if ordered and not ((type(cost) is float and cost == cost) or type(cost) is int):
            ordered = False
        keys.append(((rank, cost, node.id), len(found)))
        found.append((node, route))

    reserving = cast("ReservationController", controller)  # read only under the built-in controller
    first_claims: dict[Claim, bool] = {}  # under the built-in controller, whether each first claim tested is blocked

    def passes(node: Node, route: Route) -> bool:
        """The checks of a candidate's route; both ways of examining the candidates below call this one function. The
        route is checked first; under the built-in controller its first claim is then tested for a blocked item, once
        per distinct claim of the search, and the other checks follow in the order in which the search made them
        before it ranked its candidates."""
        if not checked:
            _check_route(host, route, origin, node)
        claim = None
        if built_in:
            claim = controller.next_claim(agv, route.nodes, 0)
            blocked = first_claims.get(claim)
            if blocked is None:
                blocked = first_claims[claim] = _first_claim_blocked(reserving, agv, claim)
            if blocked:
                return False
        if idle and any(
            view.pending(resource) > 0
            for resource in view.resources(route.nodes[-2], node)
            if not isinstance(resource, Node) and not (roomy and isinstance(resource, Segment))
        ):
            return False
        if idle and any(
            not isinstance(resource, (Node, Segment)) for resource, _ in view.blockers(agv, route.nodes[-2], node)
        ):
            return False  # a node inside a full zone or a corridor held the other way is no free rest
        return view.admissible(agv, controller.next_claim(agv, route.nodes, 0) if claim is None else claim)

    if ordered:
        heapify(keys)  # the keys differ in their node ids; the index, in node order, would break a tie as the loop does
        while keys:
            node, route = found[heappop(keys)[1]]
            if passes(node, route):
                return node
        return None
    # A cost that does not order: the candidates in node order, their keys compared among those that pass only.
    best: Node | None = None
    best_key: tuple[int, float, str] | None = None
    for key, index in keys:
        node, route = found[index]
        if passes(node, route) and (best_key is None or key < best_key):
            best, best_key = node, key
    return best


def blocked_ways(host: TravelHost, agv: AGV) -> frozenset[Resource] | None:
    """The resources that block every way out of the node of `agv`, or None when they do not explain an idle search
    that finds nothing.

    Under the built-in controller and its own view on the host's graph (the condition of :func:`standard_target`'s
    shortcut), when every arc leaving the node has a blocked item now (``view.blockers``), the blocked resources of all
    those arcs: no candidate of an idle search can pass until another vehicle releases one of them. None otherwise
    (some arc has no blocked item, the node has no arc, or another controller or view): then nothing names what keeps
    the search from a node."""
    controller = host.traffic_controller
    view = controller.view
    built_in = type(controller) is ReservationController and type(view) is ReservationView and view.graph is host.graph
    if not built_in:
        return None
    origin = _node_of(agv)
    found: set[Resource] = set()
    arcs = host.graph.outgoing(origin)
    for target, _ in arcs:
        leg = view.blockers(agv, origin, target)
        if not leg:
            return None
        found.update(resource for resource, _ in leg)
    return frozenset(found) if arcs else None


class _Trail:
    """The odometer of an AGV and the clear points of the nodes and segments behind it.

    It lives as long as the AGV: what a travel leaves held behind the vehicle is released by the next one.
    """

    def __init__(self) -> None:
        self.odometer = 0.0
        self.entries: dict[Resource, float] = {}


@dataclass(slots=True)
class _ArcPlan:
    """How one arc is traversed: its length and load, the duration (``inf`` when stalled), the motion description,
    the elapsed time at which the front has covered a distance into the arc, and the planned speed at its end node."""

    length: float
    load_weight: float
    duration: float
    description: MotionDescription
    time_at: Callable[[float], float]
    exit_speed: float = 0.0


class TravelExecutor:
    """Runs the travels of the AGVs of one host through its traffic controller and router.

    `component` is the name its log messages are recorded under (a travel without a route logs an error); None, the
    default, is the host's class name. A host whose own messages use a fixed name passes it, so that a subclass of the
    host does not change it.
    """

    def __init__(self, host: TravelHost, *, component: str | None = None) -> None:
        self.host = host
        self.component = type(host).__name__ if component is None else component
        self._trails: dict[AGV, _Trail] = {}
        self._resolutions: dict[tuple[AGV, Node], int] = {}
        self._trips: dict[AGV, _Trip] = {}  # the travel in progress of each AGV, which :meth:`stop_node` reads
        # the host's lane nodes and graph, and the junctions of the rows :meth:`tail_junctions` found for them, by the
        # first node of a tail
        self._junctions_of: tuple[frozenset[Node], LayoutGraph, dict[Node, frozenset[Node]]] | None = None

    def travel(
        self, agv: AGV, goal: Node, *, loaded: bool, purpose: str = "travel", tail: tuple[Node, ...] = ()
    ) -> ProcessGenerator:
        """Move `agv` to `goal` and return a :class:`TravelOutcome`.

        `loaded` is passed to ``agv.move_started`` and selects the load weight of the arcs; `purpose` goes to the router
        and, for ``make_way``, ``rest`` and ``charging``, is the reason of ``agv.routed``. `tail` is the fixed in-row
        end of the route, from an access node to `goal`; every route of the travel is composed with it and with
        ``host.head(agv)`` (:func:`~simulatte.intralogistics.lanes.lane_route`), and while the AGV stands on its head or
        on its tail no reroute or step aside is offered. A router that finds no route raises ``ValueError`` naming it,
        after the battery check that fails the run for an empty battery. An AGV already at the goal
        arrives at once, without events, whatever the tail. When a claim leaves the AGV waiting it is in
        ``TRAFFIC_WAIT`` until the wait ends, then back in the state it was in. An interrupt
        while waiting for a claim takes effect at once; one received while moving takes effect where the AGV comes to
        rest: the end of the arc for a profile without limits, the first node of the horizon at which a run can be at
        rest given its speed and deceleration. The arc being traversed keeps its profile, so the AGV passes
        its end at the speed planned for it. Either way the AGV is at rest at a node and ``agv.move_interrupted`` is
        emitted before the interrupt is raised again. A turn wait is a wait at rest, so an interrupt received during it
        takes effect at once.

        An interrupt announced with nodes to pass (:meth:`stop_beyond`) does not bring the AGV to rest on one of
        them while the route has a later node and the run is not stalled: received while moving, or while waiting or
        turning on such a node, it takes effect at the first later node that is not one, which the travel claims on to;
        until then it refuses a reroute, a step aside and a give-up. A wait that has already ended with one of these,
        not carried out yet, decides the way on: the interrupt takes effect where the AGV stands.
        """
        host = self.host
        if agv.current_node == goal:
            return TravelOutcome.ARRIVED
        trip = _Trip(self, agv, goal, loaded, purpose, tail)
        self._trips[agv] = trip
        try:
            return (yield from trip.run())
        finally:
            del self._trips[agv]
            # The hooks' bound methods hold the trip: without this the finished trip, its plans and its profiles are
            # cyclic garbage that only a full collection frees.
            del trip.hooks
            # Every travel ends here. A route still set was not cleared by an event of the trip (``agv.move_ended`` at
            # its last node, ``agv.move_interrupted``): the AGV's next ``agv.state_changed`` clears it.
            # A travel that a failure ends leaves the vehicle as it was.
            if host.env.failure is None:
                agv._end_route()

    def stop_node(self, agv: AGV, passing: frozenset[Node] = frozenset()) -> Node:
        """The node at which an interrupt received now would bring `agv` to rest: its node
        when it has no travel or is at rest (waiting, turning, stalled); on an arc, the first node of the plan from the
        arc's end on whose distance from that end covers the braking distance at the speed planned there (the arc's end
        for a profile without limits), or the node a stop request already chose. Pure: it changes nothing.

        `passing` are nodes the AGV does not come to rest on while its route has a later node (the junctions of
        the row that the work which interrupts it enters first): such a node gives way to the first later node of the
        route that is not one of them, also for an AGV waiting or turning on it at rest (not for a stalled one, nor for
        one whose wait has ended with a give-up, a reroute or a step aside not carried out yet). Once
        :meth:`stop_beyond` announced the interrupt, the nodes it gave are used instead of `passing`."""
        trip = self._trips.get(agv)
        if trip is None:
            return _node_of(agv)
        return trip.route[trip.stop_position(passing)]

    def stop_beyond(self, agv: AGV, passing: frozenset[Node]) -> None:
        """Announce the interrupt about to be sent to the travel of `agv` (if it has one): it brings the AGV to rest as
        :meth:`stop_node` with `passing` says. The first announcement of a travel holds."""
        trip = self._trips.get(agv)
        if trip is not None and trip.passing is None:
            trip.passing = passing

    def tail_junctions(self, tail: tuple[Node, ...]) -> frozenset[Node]:
        """The two junctions of the row that `tail` enters (:attr:`~simulatte.intralogistics.lanes.Lane.junctions`,
        :func:`~simulatte.intralogistics.lanes._row_junctions`), or none for an empty tail or one that does not start
        on a lane node. Kept by the tail's access node; what is kept assumes that the host's lane nodes and graph are
        fixed after activation, and is dropped when either is another object than the last time."""
        if not tail:
            return frozenset()
        host = self.host
        lane_nodes, graph = host.lane_nodes, host.graph
        known = self._junctions_of
        if known is None or known[0] is not lane_nodes or known[1] is not graph:
            known = self._junctions_of = (lane_nodes, graph, {})
        junctions = known[2].get(tail[0])
        if junctions is None:
            junctions = known[2][tail[0]] = _row_junctions(graph, lane_nodes, tail[0])
        return junctions

    def _trail(self, agv: AGV) -> _Trail:
        trail = self._trails.get(agv)
        if trail is None:
            trail = self._trails[agv] = _Trail()
        return trail

    # Motion of one arc

    def _start_segment(
        self,
        agv: AGV,
        source: Node,
        target: Node,
        travel_time: float,
        description: MotionDescription,
        loaded: bool,
    ) -> None:
        """Set the AGV's active motion and emit ``agv.move_started``.

        `description` is the speed profile's description of the segment. A non-finite travel time ends at ``+inf``
        and marks the segment ``stalled``.
        """
        env = self.host.env
        t_start = float(env.now)
        motion: dict[str, object] = {"from": source.id, "to": target.id, "t_start": t_start}
        if math.isfinite(travel_time):
            t_end = motion["t_end"] = t_start + travel_time
        else:
            t_end = motion["t_end"] = math.inf
            motion["stalled"] = True
        frozen_description = cast("FrozenMap", freeze(description))
        motion["description"] = frozen_description
        frozen = cast("FrozenMap", freeze(motion))
        agv.motion = frozen
        if env.wants(AgvMoveStarted):
            env.emit(
                AgvMoveStarted(
                    agv=agv.id,
                    from_node=source.id,
                    to_node=target.id,
                    t_end=t_end,
                    motion=frozen_description,
                    loaded=loaded,
                    deltas=Deltas.build().set(agv.id, "motion", frozen).done(),
                )
            )

    def _end_segment(
        self, agv: AGV, node: Node, *, moved: bool = True, source: Node | None = None, last: bool = False
    ) -> None:
        """Move the AGV to `node` at the end of a segment, clear its motion and emit ``agv.move_ended``.

        With `source`, the node the segment started from, the AGV's heading becomes the direction of the chord from
        `source` to `node`. With `moved` false (a stalled segment stopped at its
        departure node `node`) only the motion is cleared: no relocation, and the battery is unchanged.
        With `last`, `node` is the last node of the route: the route is done and cleared with the same event.
        """
        if moved:
            relocated = agv._relocate(node)  # validates the node before changing anything
        else:
            agv._validate_node(node)
            relocated = None
        agv.motion = None
        if relocated is not None and source is not None:
            agv.heading = math.atan2(node.y - source.y, node.x - source.x)
        cleared = last and agv._clear_route()
        env = self.host.env
        if env.wants(AgvMoveEnded):
            level = agv.battery
            battery = None if level is None else wire_float(level.level)
            if relocated is None:
                build = Deltas.build().set(agv.id, "motion", None)
            else:
                build = agv._node_deltas(node, *relocated)
                if battery is not None:
                    build.set(agv.id, "battery", battery)
                build.set(agv.id, "motion", None)
                heading = agv.heading
                build.set(agv.id, "heading", None if heading is None else wire_float(heading))
            if cleared:
                build.set(agv.id, "route", None)
            env.emit(AgvMoveEnded(agv=agv.id, node=node.id, battery=battery, deltas=build.done()))

    def _interrupted(self, agv: AGV, cause: object) -> None:
        """Emit ``agv.move_interrupted`` at the node where the interrupted AGV is at rest; the travel ends, and the
        event's deltas clear its route."""
        cleared = agv._clear_route()
        env = self.host.env
        if env.wants(AgvMoveInterrupted):
            node = agv.current_node
            env.emit(
                AgvMoveInterrupted(
                    agv=agv.id,
                    node=None if node is None else node.id,
                    reason=cause if isinstance(cause, str) else "interrupted",
                    deltas=Deltas.build().set(agv.id, "route", None).done() if cleared else Deltas.EMPTY,
                )
            )


class _Trip:
    """One travel of one AGV: its current route, the claims it holds ahead and the hooks it gives the controller."""

    def __init__(
        self, executor: TravelExecutor, agv: AGV, goal: Node, loaded: bool, purpose: str, tail: tuple[Node, ...]
    ) -> None:
        host = executor.host
        self.executor = executor
        self.host = host
        self.env = host.env
        self.controller: TrafficController = host.traffic_controller
        self.occupancy = bool(self.controller.controls_occupancy)
        self.agv = agv
        self.goal = goal
        self.loaded = loaded
        self.purpose = purpose
        self.tail = tail  # the fixed in-row end of the routes to the goal
        self.route: tuple[Node, ...] = ()
        self.index = 0  # position of the AGV's node in the route
        self.horizon = 0  # position of the last node the granted claims cover
        self.request: ClaimRequest | None = None
        self.staged: Route | None = None
        self.interrupt: simpy.Interrupt | None = None
        # Trail entries a grant took out of the trail (they lie ahead), with their clear points: those the body still
        # overlaps go back into the trail when the trip comes to rest without having reached them. A segment leaves it
        # when the body as it arrived has left the segment, which the controller is told with ``cleared``.
        self.lifted: dict[Resource, float] = {}
        # The route's arcs: lengths, speed limits and the distance from the route's start to each node.
        self.lengths: tuple[float, ...] = ()
        self.speed_limits: tuple[float | None, ...] = ()
        self.offsets: tuple[float, ...] = ()
        # The heading change at each node of the route before the arc leaving it (None: the heading is unknown, which
        # turns for free), the position of the node whose turn was served already, and the values the type's turning
        # callables gave for the nodes of this route.
        self.turns: tuple[float | None, ...] = ()
        agv_type = agv.agv_type
        self.turning = agv_type.corner_speed is not None or agv_type.turn_time is not None
        self.turned = -1
        self.corner_caps: dict[int, float] = {}
        self.turn_waits: dict[int, float] = {}
        # The run. A profile with limits moves in runs that start and end at rest; one without them
        # moves rest to rest, arc by arc, with a look-ahead of 0.
        self.kinematic = isinstance(agv.agv_type.speed_profile, KinematicProfile)
        self.kin: Kinematics | None = None  # the limits sampled when the run started from rest
        self.stalled = False  # the sampled limits cannot move the AGV
        self.stuck = False  # the run that starts at rest on the AGV's node cannot move it (either kind of profile)
        self.lookahead = 0.0  # the distance claimed beyond the end of the next arc
        self.speed = 0.0  # the planned speed at the AGV's node: 0 at rest
        self.moving = False  # on an arc, between its departure and its arrival
        self.end = 0  # position of the node where the plan ends at rest; it never moves back within a run
        self.plan_from = 0  # position of the node the profiles start from
        self.profiles: tuple[ArcProfile, ...] = ()
        self.stop_at: int | None = None  # the first node where the AGV can be at rest after a stop request while moving
        # The nodes a stop request does not bring the AGV to rest on while the route has a later node, from the
        # announcement of the interrupt (``TravelExecutor.stop_beyond``); None until one is announced.
        self.passing: frozenset[Node] | None = None
        self.arrival_speed = 0.0  # the planned speed at the end of the arc being traversed
        self.load_weight = 0.0  # the load weight of the run, read when it starts from rest
        # Per route and run: the arc caps ``min(v_max, speed_limit)`` under the run's limits, lowered on the arcs of
        # :attr:`passings`, filled when first asked for and dropped when the route, the limits or the passings change.
        self.arc_caps: list[float] | None = None
        # The passes the grants named on arcs of the route, by the route position where the arc starts; each holds for
        # that one crossing, and they are dropped with the claims they came with.
        self.passings: dict[int, Passing] = {}
        self.hooks = WaitHooks(
            route=self._remaining,
            loaded=self._carrying,
            resolutions=self._resolutions,
            give_ups=self._give_ups,
            try_reroute=self._try_reroute,
            try_step_aside=self._try_step_aside,
            give_up=self._give_up,
        )

    # The loop

    def run(self) -> ProcessGenerator:
        agv = self.agv
        origin = _node_of(agv)
        if not self._adopt(origin, self.goal, self.purpose if self.purpose in _OWN_REASONS else "travel"):
            agv._fail_if_emptied(moving=True)  # an empty battery, not the network, may be why no route was found
            self._no_route(origin)
        while True:
            if self.index == len(self.route) - 1:
                self._settle()
                here = self.route[-1]
                if here == self.goal:
                    self.executor._resolutions.pop((agv, self.goal), None)
                    return TravelOutcome.ARRIVED
                # Arrived where a step aside led: route to the goal again.
                if not self._adopt(here, self.goal, "travel"):
                    agv._fail_if_emptied(moving=True)  # as for the first route
                    self._no_route(here)
                continue

            current, next_node = self.route[self.index], self.route[self.index + 1]
            plan: _ArcPlan | None = None
            slowed = False  # the rest plan was made with the slow arc of this position
            level = 1.0  # the battery level the rest plan was made with
            if self.speed == 0.0:  # at rest: the turn, then a run starts here
                agv.accrue_idle_power()  # idle power over the waits at rest is accounted before the level is read
                self.load_weight = self._load()
                kin: Kinematics | None = None
                if self.kinematic:
                    kin = self._limits()
                    stalled = self.stuck = cannot_move(kin)
                else:
                    level = _level_pct(agv)
                    plan = self._rest_plan(current, next_node, level)
                    slowed = self.index in self.passings
                    stalled = self.stuck = not math.isfinite(plan.duration)
                if stalled:  # as the vehicle comes to rest, before a turn and before any claim ahead
                    self._check_stall_energy(current, next_node)
                if self.turned != self.index:  # the turn at this node, at rest, once
                    self.turned = self.index
                    wait = self._turn_wait(self.index)
                    if wait > 0.0:
                        self._claim_ahead()  # the claim is asked for on arrival and stays pending during the turn
                        yield from self._turn(wait)
                        agv.accrue_idle_power()  # the limits and the plan of the run read the level after the turn
                        kin = None
                        if agv.agv_type.idle_power:  # the only change of the turn: its idle power lowers the level
                            if self.kinematic:
                                kin = self._limits()
                                stalled = self.stuck = cannot_move(kin)
                            if stalled:
                                self._check_stall_energy(current, next_node)
                self._start_run(kin)

            if self.request is not None or self.horizon < self._claim_end():
                self._claim_ahead()  # otherwise there is nothing to take and nothing to ask for
            if self.horizon == self.index:  # at rest at the horizon with a pending request
                outcome = yield from self._wait()
                if outcome is not None:
                    return outcome
                continue  # granted, or the route changed: claim again from rest

            if plan is None:
                plan = self._run_plan()
            elif not slowed and self.index in self.passings:  # granted with a pass since the plan was made, at `level`
                plan = self._rest_plan(current, next_node, level)
            yield from self._traverse(current, next_node, plan)
            if self.speed > 0.0:  # passed at speed: a stop request takes effect where the run ends at rest
                continue
            if self.interrupt is not None and not self._passes():
                self._settle()
                self.executor._interrupted(agv, self.interrupt.cause)
                raise self.interrupt

    def _check_stall_energy(self, current: Node, next_node: Node) -> None:
        """A run that starts at rest here cannot move the AGV. When the battery is empty, or when it does not cover the
        energy of the next arc at speed 0 (within the tolerance of a drain), the run fails now with ``battery_depleted``
        and the level unchanged, as a drain of that energy would: the stalled segment would otherwise wait
        for ever and the run end as if completed. A vehicle that cannot move with energy enough stalls, and
        so does one without a battery.

        It is called as the vehicle comes to rest, before a turn wait and before any claim ahead, and again after a
        turn wait only for a type with idle power, the one thing a turn changes (limits and plans are pure)."""
        agv, index = self.agv, self.index
        battery = agv.battery
        if battery is None:
            return
        distance = self.lengths[index]
        energy = _arc_energy(agv, current, next_node, distance, self.load_weight, 0.0)
        if battery.level > 0.0 and battery._covers(energy):
            return
        agv._depleted(Depleted(battery.level, energy), "arc", self.purpose, (current, next_node), distance, ())

    def _rest_plan(self, current: Node, next_node: Node, battery_pct: float) -> _ArcPlan:
        """The rest-to-rest plan of the arc from the profile's ``travel_time`` and motion description at the battery
        level `battery_pct`, a share of the capacity.

        On an arc of :attr:`passings` the speed limit given to both is the pass's cap of the arc's length over its
        travel time without the pass, which already respects the arc's own limit, and no more than that limit. An arc
        whose travel time without the pass is not finite and positive is not slowed, nor one whose cap is not below
        that speed.
        """
        agv = self.agv
        graph = self.host.graph
        distance = graph.length(current, next_node)
        load_weight = self.load_weight
        arc = graph.arc_between(current, next_node)
        assert arc is not None
        speed_limit = arc.speed_limit
        profile = agv.agv_type.speed_profile
        travel_time = profile.travel_time(distance, load_weight, battery_pct, speed_limit=speed_limit)
        slow = self.passings.get(self.index)
        if slow is not None and math.isfinite(travel_time) and travel_time > 0:
            speed = distance / travel_time
            cap = slow.cap(speed)
            if cap < speed:
                speed_limit = cap if speed_limit is None else min(cap, speed_limit)
                travel_time = profile.travel_time(distance, load_weight, battery_pct, speed_limit=speed_limit)
        # Described now, with the arguments the travel time was just computed from.
        description = describe_motion(profile, distance, load_weight, battery_pct, speed_limit)
        return _ArcPlan(distance, load_weight, travel_time, description, lambda covered: travel_time)

    # Turning

    def _turning(self, name: str, node: int) -> float | None:
        """What the AGV type's callable `name` says for the heading change at position `node` of the route, validated;
        None when the type has none or the heading is unknown."""
        agv_type = self.agv.agv_type
        function = getattr(agv_type, name)
        if function is None:
            return None
        angle = self.turns[node]
        if angle is None:
            return None
        return checked_turning(agv_type, name, angle)

    def _turn_wait(self, node: int) -> float:
        """The time the AGV waits at rest at position `node` before it leaves: ``turn_time`` of the heading change."""
        wait = self.turn_waits.get(node)
        if wait is None:
            wait = self.turn_waits[node] = self._turning("turn_time", node) or 0.0
        return wait

    def _node_cap(self, node: int) -> float:
        """The cap on the speed through the interior position `node` of the route that the turn imposes: 0 where the AGV
        waits to turn, else ``corner_speed`` of the heading change (infinity for none)."""
        cap = self.corner_caps.get(node)
        if cap is None:
            if self._turn_wait(node) > 0.0:
                cap = 0.0
            else:
                cap = self._turning("corner_speed", node)
                cap = math.inf if cap is None else cap
            self.corner_caps[node] = cap
        return cap

    def _turn(self, wait: float) -> ProcessGenerator:
        """Wait `wait` at rest on the AGV's node. It is not a traffic wait: the controller is not told, and the AGV
        holds what its body overlaps and the claims it holds ahead. An interrupt takes effect at once.

        A turn is served once per node and route. A reroute or a step aside gives a new route: its first arc is a new
        direction, so the AGV turns again towards it, measured from the heading it still has (a wait does not change
        it), even if it had turned already towards the first arc of the route it left.

        The idle power drained during the wait is accounted after it, before the limits of the run are sampled. An
        interrupt received on a node of :attr:`passing` that the route goes on from becomes a stop request beyond it
        (:meth:`_stop_at_rest`) and the turn goes on.
        """
        agv = self.agv
        timer = self.env.timeout(wait)
        while True:
            try:
                yield timer
                return
            except simpy.Interrupt as interrupt:
                if self._stop_at_rest(interrupt):
                    continue
                self._settle()
                self.executor._interrupted(agv, interrupt.cause)
                raise

    # Runs

    def _limits(self) -> Kinematics:
        """The limits a run that starts now would sample: the profile's at the load and the battery level now.

        Raises `ValueError`, naming the profile and the values, when a value is not finite, when ``decel`` is negative,
        or when ``decel`` is 0 while ``v_max`` and ``accel`` are positive (a stop cannot be planned). A ``v_max`` or
        ``accel`` that is not positive (0 or negative) is a vehicle that cannot move: its run stalls.
        """
        profile = cast("KinematicProfile", self.agv.agv_type.speed_profile)
        return checked_limits(profile, self.load_weight, _level_pct(self.agv))

    def _arc_caps(self) -> list[float]:
        """The cap ``min(v_max, speed_limit)`` of every arc of the route under the run's limits, lowered to the pass's
        cap on the arcs of :attr:`passings`; computed once per route and run, and again when a grant names a pass."""
        caps = self.arc_caps
        if caps is None:
            kin = self.kin
            assert kin is not None
            v_max = kin.v_max
            caps = self.arc_caps = [v_max if limit is None else min(v_max, limit) for limit in self.speed_limits]
            for position, slow in self.passings.items():
                caps[position] = slow.cap(caps[position])
        return caps

    def _forget_arc_caps(self) -> None:
        """Drop the arc caps of :meth:`_arc_caps`: the route or the limits changed, or a grant carried a pass."""
        self.arc_caps = None

    def _start_run(self, kin: Kinematics | None = None) -> None:
        """A run starts from rest at the AGV's node: sample the limits of a kinematic profile for the whole run, set the
        look-ahead (its braking distance plus the host's margin, 0 when the limits cannot move the AGV or for a
        profile without limits) and drop the previous plan.

        `kin` are limits the profile gave for the same load and battery level just before (at rest, with no turn wait
        since): they are taken as the run's instead of asking the profile again, which assumes that its ``limits`` is
        pure.
        """
        self.end = self.plan_from = self.index
        self.profiles = ()
        if self.interrupt is None:  # a stop request that goes on past a node of `passing` is kept
            self.stop_at = None
        if not self.kinematic:
            return
        kin = self.kin = self._limits() if kin is None else kin
        self._forget_arc_caps()
        self.stalled = cannot_move(kin)
        self.lookahead = 0.0 if self.stalled else kin.v_max**2 / (2 * kin.decel) + self.host.lookahead_margin

    def _run_plan(self) -> _ArcPlan:
        """The plan of the next arc of a run.

        The run is planned from the AGV's node and planned speed to the end node, which is the horizon, and never nearer
        than the end of the plan in force; after a stop request it is the node where the AGV can be at rest
        (:meth:`_stop`), whatever the plan in force was. The battery level does not shorten it. The plan
        is kept while that end does not move, so under free flow it is computed once per run. Arc caps are
        ``min(v_max, speed_limit)``, node caps the smaller cap of the two arcs at the node. A stalled run gets an arc
        that is never left.
        """
        index, agv = self.index, self.agv
        length, load_weight, speed_limit = self.lengths[index], self.load_weight, self.speed_limits[index]
        kin = self.kin
        assert kin is not None
        if self.stalled:
            profile = agv.agv_type.speed_profile
            description = describe_motion(profile, length, load_weight, _level_pct(agv), speed_limit)
            return _ArcPlan(length, load_weight, math.inf, description, lambda covered: math.inf)
        end = max(self.end, self.horizon)
        if self.stop_at is not None:  # a stop beyond the horizon is planned to as the claims come
            end = min(self.stop_at, end)
        if end != self.end or not self.profiles:
            caps = self._arc_caps()[index:end]
            node_caps = [self.speed, *self._interior_caps(index + 1, caps), 0.0]
            self.profiles = plan_run(self.speed, self.lengths[index:end], caps, node_caps, kin)
            self.plan_from, self.end = index, end
        profile = self.profiles[index - self.plan_from]
        return _ArcPlan(length, load_weight, profile.duration, _described(profile), profile.time_at, profile.v_out)

    def _interior_caps(self, first: int, arcs: Sequence[float]) -> list[float]:
        """The caps of the nodes between consecutive arcs of `arcs`, which starts with the arc that enters position
        `first`: the smaller cap of the two arcs and the turn's. A type that does not turn has no turn cap
        (it would be infinity)."""
        if not self.turning:
            return [min(before, after) for before, after in zip(arcs, arcs[1:])]
        return [min(before, after, self._node_cap(first + i)) for i, (before, after) in enumerate(zip(arcs, arcs[1:]))]

    def _stop(self, node: int, speed: float) -> None:
        """A stop request received while moving (an interrupt). `node` is the position of the next node
        event, where the AGV passes at the planned speed `speed`: the end of the arc being traversed.

        No further claim is requested. The plan is cut at the first node from `node` on, within the plan in force, whose
        distance from `node` is at least the braking distance ``speed ** 2 / (2 * decel)``, or at `node` for an AGV
        that arrives at rest. The next node event replans to it; the profile of the arc being traversed is not changed.
        Only the first interrupt of a travel makes a request (:meth:`_sleep`). A node of :attr:`passing` gives way to
        the first later node of the route that is not one: the travel claims on to it (:meth:`_claim_end`).
        """
        self.stop_at = self._stop_from(node, speed, self.passing or frozenset())

    def _stop_from(self, node: int, speed: float, passing: frozenset[Node]) -> int:
        """The position at which a stop request at position `node`, passed at the planned speed `speed`, brings the
        AGV to rest (:meth:`_stop`), past the nodes of `passing` while the route has a later node; pure."""
        stop = node
        if speed > 0.0:
            kin = self.kin
            assert kin is not None  # a vehicle that is moving has sampled limits
            braking = speed**2 / (2 * kin.decel) * (1 - _STOP_SLACK)
            while stop < self.end and self.offsets[stop] - self.offsets[node] < braking:
                stop += 1
        last = len(self.route) - 1
        while stop < last and self.route[stop] in passing:
            stop += 1
        return stop

    def stop_position(self, passing: frozenset[Node] = frozenset()) -> int:
        """The position of the node at which an interrupt received now would bring the AGV to rest: the one a stop
        request already chose; on the arc being traversed, the one :meth:`_stop` would choose; otherwise the position of
        the AGV's node, or past it when it is a node of `passing` and the run is not stalled (:meth:`_stop_at_rest`).
        The nodes an announced interrupt gave (:attr:`passing`) replace `passing` (:meth:`TravelExecutor.stop_node`).

        The AGV's node is its current node: ``agv.move_ended`` is emitted at the end of an arc before the index moves
        on, so a subscriber of that event finds the AGV on the next node of the route (the one it is passing, or at
        rest on)."""
        if self.stop_at is not None:
            return self.stop_at
        if self.passing is not None:
            passing = self.passing
        if self.moving:
            return self._stop_from(self.index + 1, self.arrival_speed, passing)
        here = self._here()
        if self.stuck or self._decided():
            return here
        return self._stop_from(here, 0.0, passing)

    def _decided(self) -> bool:
        """Whether the pending request has ended with a directive (a give-up, a reroute or a step aside) that the travel
        has not carried out yet: its way on is decided, so an interrupt received now takes effect where the AGV stands,
        whatever nodes it was to pass, and the directive is not carried out."""
        request = self.request
        return request is not None and request.event.triggered and not request.granted

    def _here(self) -> int:
        """The position of the AGV's node when it is not on an arc: the index, or the next position between
        ``agv.move_ended`` and the index moving on."""
        return self.index if self.route[self.index] == self.agv.current_node else self.index + 1

    def _going_on(self) -> bool:
        """Whether the travel goes on to a stop past the node it stands on: a stop request does, or an interrupt
        announced by :meth:`TravelExecutor.stop_beyond` and not received yet will (at this instant). Its route is then
        fixed until it gets there, and the travel refuses a reroute, a step aside and a give-up."""
        if self.interrupt is not None:  # received: the travel runs only while it goes on past a node of `passing`
            return True
        return bool(self.passing) and not self.moving and self.stop_position() != self._here()

    def _stop_at_rest(self, interrupt: simpy.Interrupt) -> bool:
        """An interrupt received at rest, waiting or turning: when the AGV stands on a node of :attr:`passing` that the
        route goes on from, its run is not stalled and its way on is not decided already (:meth:`_decided`), it becomes
        the travel's stop request, to the first later node that is not one, and true is returned (the AGV waits or turns
        on, then travels to it); otherwise false, and it takes effect at once."""
        if self.interrupt is not None or self.stuck or self._decided():
            return False
        stop = self._stop_from(self.index, 0.0, self.passing or frozenset())
        if stop == self.index:
            return False
        self.interrupt, self.stop_at = interrupt, stop
        return True

    def _passes(self) -> bool:
        """Whether the AGV, at rest after a stop request, stands on a node of :attr:`passing` before the node at which
        the request brings it to rest: it travels on (:meth:`_stop`)."""
        stop = self.stop_at
        passing = self.passing
        return stop is not None and passing is not None and self.index < stop and self.route[self.index] in passing

    def _claim_end(self) -> int:
        """The last position of the route that the travel claims up to: the stop a stop request chose, else the goal."""
        return len(self.route) - 1 if self.stop_at is None else self.stop_at

    # Routes

    def _load(self) -> float:
        """The load weight of this travel's arcs and route requests: the cargo's when the travel is loaded, else 0."""
        return self.agv.load_weight if self.loaded else 0.0

    def _route(
        self, origin: Node, destination: Node, avoid: frozenset[Resource] = frozenset(), purpose: str | None = None
    ) -> Route | None:
        """The router's route, composed and checked, or None; asked with the travel's purpose unless `purpose` is given.

        It is composed (:func:`~simulatte.intralogistics.lanes.lane_route`) with the host's head of the AGV when
        `origin` is the AGV's node and with the travel's tail when `destination` is the goal."""
        host, agv = self.host, self.agv
        request = RouteRequest(
            agv,
            origin,
            destination,
            self._load(),
            avoid=avoid,
            purpose=self.purpose if purpose is None else purpose,
        )
        head = host.head(agv) if origin == agv.current_node else ()
        tail = self.tail if destination == self.goal else ()
        route = lane_route(host.router, self.controller.view, request, lane_nodes=host.lane_nodes, head=head, tail=tail)
        if route is not None:
            _check_route(host, route, origin, destination)
        return route

    def _in_row(self, here: Node) -> bool:
        """Whether the AGV, on `here`, stands on its head or on the travel's tail, where no reroute or step aside is
        offered: the row's path is fixed."""
        return here in self.tail or here in self.host.head(self.agv)

    def _no_route(self, origin: Node) -> NoReturn:
        """The router found no route from `origin` to the goal for a travel its host accepted: a defect of the router
        or the model, not a failure of the run."""
        raise ValueError(
            f"{type(self.host.router).__name__} returned no route from {origin.id} to {self.goal.id} for "
            f"{self.agv.id}, a travel its fleet validated"
        )

    def _adopt(self, origin: Node, destination: Node, reason: str) -> bool:
        """Route from `origin` to `destination` and follow that route; false, with the error logged under the
        executor's component, when there is none."""
        route = self._route(origin, destination)
        if route is None:
            self.env.error(
                f"No path from {origin.id} to {destination.id} for {self.agv.agv_id}",
                component=self.executor.component,
            )
            return False
        self._follow(route, reason)
        return True

    def _follow(self, route: Route, reason: str) -> None:
        """Make `route` the current route, nothing granted ahead and no pass, and emit ``agv.routed``. The AGV is at
        rest."""
        nodes = self.route = route.nodes
        self.index = self.horizon = self.end = self.plan_from = 0
        self.profiles = ()
        graph = self.host.graph
        lengths: list[float] = []
        limits: list[float | None] = []
        offsets = [0.0]
        for u, v in zip(nodes, nodes[1:]):
            arc = graph.arc_between(u, v)
            assert arc is not None and arc.length is not None
            lengths.append(arc.length)
            limits.append(arc.speed_limit)
            offsets.append(offsets[-1] + arc.length)
        self.lengths, self.speed_limits, self.offsets = tuple(lengths), tuple(limits), tuple(offsets)
        self.passings.clear()
        self._forget_arc_caps()
        # Heading changes matter only to a type that turns; for any other they are never read.
        self.turns = heading_changes(nodes, self.agv.heading) if self.turning else ()
        self.turned = -1
        self.corner_caps, self.turn_waits = {}, {}
        env = self.env
        agv = self.agv
        agv._set_route(nodes, reason)
        if env.wants(AgvRouted):
            env.emit(
                AgvRouted(
                    agv=agv.id,
                    origin=nodes[0].id,
                    destination=nodes[-1].id,
                    nodes=tuple(node.id for node in nodes),
                    cost=wire_float(route.cost),
                    reason=reason,
                    deltas=Deltas.build().set(agv.id, "route", agv.route).done(),
                )
            )

    # Claims

    def _claim_ahead(self) -> None:
        """Request the next claim while none is pending and :meth:`_wants_claim`.

        A pending request already granted (at the instant of a node event, before its callback ran) is taken first,
        at speed as at rest. A grant at once extends the horizon and the step repeats. A request that is not granted at
        once stays pending; its grant is taken by the event's callback, which repeats the step if the AGV is moving
        then, without waking the travel process. A directive is left pending for :meth:`_wait`.
        """
        controller, agv = self.controller, self.agv
        request = self.request
        if request is not None and request.granted:  # granted at this instant, its callback not run yet: take it now
            self._granted(request)
        while self.request is None and self._wants_claim():
            request = self.request = controller.request(
                agv, controller.next_claim(agv, self.route, self.horizon), self.hooks
            )
            if not request.event.triggered:
                self._listen(request)
                return
            self._granted(request)

    def _listen(self, request: ClaimRequest) -> None:
        request.event.callbacks.append(lambda _: self._granted_later(request))

    def _granted_later(self, request: ClaimRequest) -> None:
        """The callback of a request not granted at once: take the grant and, while moving, claim on."""
        if self.request is not request:
            return
        self._granted(request)
        if self.moving:
            self._claim_ahead()

    def _wants_claim(self) -> bool:
        """Whether the route has legs beyond the horizon and the horizon still shapes the speed at the end of the next
        arc, the one entered at the next node event: the horizon lies less than the look-ahead beyond that
        arc's end, or the backward pass from it does not yet give a cap there (:meth:`_capped`). After a stop request,
        only up to the node it chose (:meth:`_claim_end`)."""
        horizon = self.horizon
        if horizon >= self._claim_end():
            return False
        node = self.index + 1 if self.moving else self.index  # where the next arc starts
        if horizon > node:
            beyond = self.offsets[horizon] - self.offsets[node + 1]  # held beyond the end of the next arc
            if beyond >= self.lookahead and self._capped(node + 1):
                return False
        return True

    def _capped(self, first: int) -> bool:
        """Whether the backward pass of :func:`plan_run` over the arcs held, from rest at the horizon back to node
        `first`, reaches the cap of some node at or after `first`.

        From such a node back, the backward pass gives what it gives with any farther horizon, so the plan of the next
        arc is the plan the AGV would have if it held the whole route: under free flow it does. A rounding
        of the braking distance can leave the pass one unit in the last place below ``v_max``; this test then asks for
        one claim more. It uses the planner's own :func:`backward_pass`, so the two cannot disagree. True for a profile
        without limits and for a stalled run, whose look-ahead is 0.
        """
        kin = self.kin
        if kin is None or self.stalled:
            return True
        horizon = self.horizon
        arcs = self._arc_caps()[first - 1 : horizon]
        caps = self._interior_caps(first, arcs) + [0.0]  # the node caps of plan_run
        bounds = backward_pass(self.lengths[first:horizon], caps, kin.decel)
        return any(bound == cap for bound, cap in zip(bounds[:-1], caps[:-1]))

    def _wait(self) -> ProcessGenerator:
        """At rest at the horizon with a pending request, call ``stopped`` (unless the request was
        resolved meanwhile) and wait for its event; None when granted or when the route changed, else the outcome.

        A request still pending after ``stopped`` puts the AGV in ``TRAFFIC_WAIT``; the state it found comes back when
        the controller ends the wait it announced (just after ``traffic.wait_ended``, also when an interrupt withdraws
        the request), else when the event arrives or, at an interrupt, before ``agv.move_interrupted``."""
        controller, agv = self.controller, self.agv
        request = self.request
        assert request is not None
        event = request.event
        if not event.triggered:
            controller.stopped(request)
        if not event.triggered:  # the claim leaves the AGV waiting
            agv._enter_traffic_wait()
            while True:
                try:
                    yield event
                    break
                except simpy.Interrupt as interrupt:
                    if self._stop_at_rest(interrupt):  # on a node of `passing`: it waits on, then travels to the stop
                        continue
                    self._settle()  # a controller that announced the wait ends it here, and the state with it
                    agv._leave_traffic_wait()
                    self.executor._interrupted(agv, interrupt.cause)
                    raise
            agv._leave_traffic_wait()  # nothing left to do when the controller ended the wait it announced
        value = event.value
        if isinstance(value, Granted):
            self._granted(request)  # nothing left to do when the event's callback took the grant already
            return None
        self.request = None
        self._settle()
        if isinstance(value, GaveUp):
            return TravelOutcome.GAVE_UP
        staged = self.staged
        assert staged is not None
        self.staged = None
        self._follow(staged, value.reason if isinstance(value, Rerouted) else "step_aside")
        return None

    def _granted(self, request: ClaimRequest) -> None:
        """Take the grant of `request` if it is still the trip's pending request: extend the horizon by the claim's
        legs, keep the passes the grant names on them and lift the claimed resources out of the trail (they lie ahead
        now, no longer behind the vehicle).

        Both the travel process and the request's event callback call it; the second call finds nothing to do, and so
        does a call for a request the trip has withdrawn or that ended with a directive. The passes are those of the
        grant, decided when it was made, whenever it is taken. They lie beyond the horizon in force before the grant,
        where the plan in force ends at rest, so the vehicle can always slow down for them.
        """
        if self.request is not request or not request.granted:
            return
        self.request = None
        claim = request.claim
        start = self.horizon
        self.horizon += claim.legs
        passings = cast("Granted", request.event.value).passings
        if passings:
            route = self.route
            by_ends = {(slow.segment.a, slow.segment.b): slow for slow in passings}
            added = False
            for k in range(start, self.horizon):
                u, v = route[k], route[k + 1]
                slow = by_ends.get((u, v) if u.id < v.id else (v, u))
                if slow is not None:
                    self.passings[k] = slow
                    added = True
            if added:
                self._forget_arc_caps()
        if self.occupancy:
            entries = self.executor._trail(self.agv).entries
            for item in claim.items:
                clear = entries.pop(item.resource, None)
                if clear is not None:
                    self.lifted[item.resource] = clear

    def _settle(self) -> None:
        """Withdraw a pending request and keep only what the body overlaps; the passes go with the claims ahead."""
        request = self.request
        if request is not None:
            self.controller.withdraw(request)
        self.request = None
        if self.passings:
            self.passings.clear()
            self._forget_arc_caps()
        self._retain()

    def _retain(self) -> None:
        """Keep only what the body overlaps at rest: its node and the trail entries not yet cleared.

        Entries a grant lifted out of the trail that the odometer has not reached go back into it first: the trip came
        to rest before departing onto them, so the body still overlaps them.
        """
        lifted, self.lifted = self.lifted, {}
        if self.occupancy:
            agv = self.agv
            here = _node_of(agv)
            trail = self.executor._trail(agv)
            for resource, clear in lifted.items():
                if resource != here and resource not in trail.entries and not _reached(clear, trail.odometer):
                    trail.entries[resource] = clear
            self.controller.retain(agv, [here, *trail.entries])

    # One arc

    def _traverse(self, current: Node, next_node: Node, plan: _ArcPlan) -> ProcessGenerator:
        """Traverse the arc as `plan` says, releasing each trail entry where the tail clears it."""
        self.executor._start_segment(self.agv, current, next_node, plan.duration, plan.description, self.loaded)
        if math.isfinite(plan.duration):
            yield from self._move(current, next_node, plan)
        else:
            yield from self._stall(current)

    def _stall(self, current: Node) -> ProcessGenerator:
        """A segment with an infinite travel time is never left: nothing is released and no timer runs. A
        vehicle whose battery is empty or does not cover the arc never gets here: its run fails at rest
        (:meth:`_check_stall_energy`).

        A request still pending (a look-ahead claim asked for before the run stalled) is withdrawn, since it can never
        be used, and the controller is told that the AGV cannot move (``idle``): the waits it blocks are
        checked for the stuck condition. An interrupt takes effect at once at the departure node: ``agv.move_ended``
        there clears the motion, the claim ahead goes with ``retain``, then ``agv.move_interrupted`` and the interrupt
        is raised again.
        """
        executor, agv = self.executor, self.agv
        request, self.request = self.request, None
        if request is not None:
            self.controller.withdraw(request)
        if self.interrupt is not None:  # a stop request that was to go on past this node: the run cannot, it ends here
            executor._end_segment(agv, current, moved=False)
            self._retain()
            executor._interrupted(agv, self.interrupt.cause)
            raise self.interrupt
        self.controller.idle(agv)
        try:
            yield self.env.event()  # never triggered
        except simpy.Interrupt as interrupt:
            executor._end_segment(agv, current, moved=False)
            self._retain()
            executor._interrupted(agv, interrupt.cause)
            raise

    def _move(self, current: Node, next_node: Node, plan: _ArcPlan) -> ProcessGenerator:
        """The finite part of :meth:`_traverse`: timers, releases at their clear points, the arrival.

        A clear point is released when the odometer reaches it, at the time the arc's plan gives, also on a later arc of
        the run. On arrival at rest on a node of capacity above 1 the whole trail clears with the arrival releases; a
        node passed at speed keeps the ordinary clear points.

        A segment claimed again while the body lay on it keeps the clear point it had in the trail. The controller is
        told with ``cleared`` that the body as it arrived has left it when the AGV starts its own leg over it, when the
        odometer reaches that clear point (timed with the releases of the arc, so no timer outlives the arc), or when
        the AGV comes to rest on a node of capacity above 1.
        """
        executor, agv, env = self.executor, self.agv, self.env
        distance, travel_time = plan.length, plan.duration
        self.moving = True  # before the host hears of the departure: what it asks of the travel sees it on the arc
        self.arrival_speed = plan.exit_speed
        self.host.departed(agv, current)
        arrival = env.timeout(travel_time)
        at_departure: list[Resource] = []
        inside: dict[float, list[Resource]] = {}
        at_arrival: list[Resource] = []
        trail = executor._trail(agv) if self.occupancy else None
        if trail is not None:
            start, end = trail.odometer, trail.odometer + distance
            extent = self._extent()
            trail.entries.pop(current, None)
            trail.entries[current] = start + extent
            leg: list[Resource] = []  # claimed again: from now on the body on it is taken in the new direction
            for resource in self.controller.view.resources(current, next_node):
                if isinstance(resource, Segment):
                    trail.entries.pop(resource, None)
                    trail.entries[resource] = end + extent
                    if self.lifted.pop(resource, None) is not None:
                        leg.append(resource)
            if leg:
                self.controller.cleared(agv, leg)
            lifted = [(resource, clear) for resource, clear in self.lifted.items() if isinstance(resource, Segment)]
            for resource, clear in [*trail.entries.items(), *lifted]:
                if _reached(clear, start):
                    at_departure.append(resource)
                elif not _reached(clear, end):
                    continue  # still held at the end of this arc
                elif _reached(end, clear):
                    at_arrival.append(resource)
                else:
                    elapsed = plan.time_at(clear - start)
                    if elapsed >= travel_time:
                        at_arrival.append(resource)
                    else:
                        inside.setdefault(elapsed, []).append(resource)
            self._release(trail, at_departure)
            timers = [(env.timeout(elapsed), inside[elapsed]) for elapsed in sorted(inside)]
            for timer, resources in timers:
                yield from self._sleep(timer)
                self._release(trail, resources)
        yield from self._sleep(arrival)
        self.moving = False
        # The arc's energy, then the move's idle power, are drained before ``agv.move_ended``, which reports the level
        # after both; a drain below zero fails the run here, with the AGV on `current` and its motion set. A
        # vehicle without a battery drains nothing.
        if agv.battery is not None:
            avg_speed = distance / travel_time if travel_time > 0 else 0.0
            energy = _arc_energy(agv, current, next_node, distance, plan.load_weight, avg_speed)
            agv._drain_move(energy, travel_time, purpose=self.purpose, arc=(current, next_node), distance=distance)
        executor._end_segment(agv, next_node, source=current, last=self.index + 1 == len(self.route) - 1)
        self.index += 1
        agv._route_from = self.index  # where a failure's diagnosis starts the route (agv._remaining_route)
        self.speed = plan.exit_speed
        if trail is not None:
            trail.odometer += distance
            rested: list[Resource] = []
            if self.speed == 0.0 and self.controller.view.capacity(next_node) > 1:  # at rest with room: all on it
                at_arrival = list(trail.entries)
                rested = [resource for resource in self.lifted if isinstance(resource, Segment)]
                self.lifted.clear()  # claims ahead are not overlapped either: nothing to put back into the trail
            self._release(trail, at_arrival)
            if rested:
                self.controller.cleared(agv, rested)

    def _extent(self) -> float:
        """``length + min_gap``; a type without a length counts as length 0 (``ReservationController`` requires one)."""
        agv_type = self.agv.agv_type
        return (0.0 if agv_type.length is None else agv_type.length) + agv_type.min_gap

    def _sleep(self, timer: Timeout) -> ProcessGenerator:
        """Wait for `timer`; an interrupt meanwhile is remembered (the first one) as a stop request and the wait goes on
        ."""
        while True:
            try:
                yield timer
                return
            except simpy.Interrupt as interrupt:
                if self.interrupt is None:
                    self.interrupt = interrupt
                    self._stop(self.index + 1, self.arrival_speed)

    def _release(self, trail: _Trail, resources: list[Resource]) -> None:
        """Release the given trail entries that are still in the trail. A grant taken while the AGV moves may have
        lifted one of them since the departure scheduled its release: it lies ahead again and stays held. A segment
        whose clear point this is and that a grant lifted, before the departure or since, is reported with
        ``cleared``: the body as it arrived has left it."""
        released = [resource for resource in resources if resource in trail.entries]
        left = [
            resource
            for resource in resources
            if resource not in trail.entries and isinstance(resource, Segment) and resource in self.lifted
        ]
        if released:
            for resource in released:
                del trail.entries[resource]
            self.controller.release(self.agv, released)
        if left:
            for resource in left:
                del self.lifted[resource]
            self.controller.cleared(self.agv, left)

    # Hooks

    def _remaining(self) -> tuple[Node, ...]:
        return self.route[self.index :]

    def _carrying(self) -> bool:
        return self.agv.loaded

    def _resolutions(self) -> int:
        return self.executor._resolutions.get((self.agv, self.goal), 0)

    def _stage(self, route: Route) -> None:
        self.staged = route
        key = (self.agv, self.goal)
        resolutions = self.executor._resolutions
        resolutions[key] = resolutions.get(key, 0) + 1

    def _admissible_now(self, route: Route) -> bool:
        controller = self.controller
        return controller.view.admissible(self.agv, controller.next_claim(self.agv, route.nodes, 0))

    def _try_reroute(self, avoid: frozenset[Resource], max_cost_ratio: float | None) -> bool:
        if self._going_on():  # the route is fixed up to the stop
            return False
        here = self.route[self.index]
        # Standing on the goal in the middle of a step aside means having arrived: nothing to claim.
        if here == self.goal:
            self._stage(Route((here,), 0.0))
            return True
        if self._in_row(here):
            return False
        route = self._route(here, self.goal, avoid)
        if route is None or not self._admissible_now(route):
            return False
        if max_cost_ratio is not None:
            base = self._route(here, self.goal)
            if base is None or route.cost > max_cost_ratio * base.cost:
                return False
        self._stage(route)
        return True

    def _try_step_aside(self, target: Node | None) -> bool:
        here = self.route[self.index]
        if self._going_on() or self._in_row(here):
            return False
        if target is None:
            view = self.controller.view
            concerned: dict[AGV, None] = dict.fromkeys(view.waiting_on(self.agv))
            request = self.request
            for item in () if request is None else request.claim.items:
                concerned.update(dict.fromkeys(view.holders(item.resource)))
            concerned.pop(self.agv, None)
            # A node of the search from which the router finds no route back to the goal is left out and the search
            # made again: the travel would end there (a one-way network). A travel with a tail does not step aside onto
            # either junction of the row its tail enters: its resumed route would wait there for the row, on the
            # row's way out. Lane nodes are never candidates (``lane_route``).
            excluded: set[Node] = set(self.executor.tail_junctions(self.tail))
            while True:
                target = standard_target(
                    self.host,
                    self.agv,
                    concerned=tuple(concerned),
                    purpose="step_aside",
                    load_weight=self._load(),
                    exclude=excluded,
                )
                if target is None or target == self.goal or self._route(target, self.goal) is not None:
                    break
                excluded.add(target)
        if target is None or target == here:
            return False
        route = self._route(here, target, purpose="step_aside")  # as the search asked
        if route is None or not self._admissible_now(route):
            return False
        self._stage(route)
        return True

    def _give_ups(self) -> int:
        return self.host.give_ups(self.agv)

    def _give_up(self, retry_after: float) -> bool:
        return not self._going_on() and self.host.may_give_up(self.agv, retry_after)
