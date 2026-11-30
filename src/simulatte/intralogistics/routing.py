"""Routing: the router protocol (spec §10.1) and the shortest-distance, fastest and congestion-aware routers (§10.2)."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol, runtime_checkable

from simulatte.intralogistics.graph import LayoutGraph
from simulatte.intralogistics.route_search import (
    _BUILT_IN_VIEWS,
    DEFAULT_MAX_STATES,
    LengthSearch,
    SearchStates,
    TimedSearch,
    TurningSearch,
    continued,
    reusable,
)
from simulatte.intralogistics.speed import KinematicProfile
from simulatte.intralogistics.traffic import Disposition

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from simulatte.intralogistics.agv import AGV, AGVType
    from simulatte.intralogistics.graph import Arc, Node
    from simulatte.intralogistics.kinematics import Kinematics
    from simulatte.intralogistics.network import Resource
    from simulatte.intralogistics.traffic import TrafficView


@dataclass(frozen=True)
class RouteRequest:
    """What a router is asked (spec §10.1): a route for `agv` from `origin` to `destination` with `load_weight` on
    board, avoiding the resources and nodes in `avoid`. `purpose` names the travel: ``"travel"``, ``"make_way"``,
    ``"step_aside"`` or ``"clear_node"``. `agv` may be None for a request that is not made for a vehicle."""

    agv: AGV | None
    origin: Node
    destination: Node
    load_weight: float = 0.0
    avoid: frozenset[Resource] = frozenset()
    purpose: str = "travel"


@dataclass(frozen=True)
class Route:
    """A router's answer: a simple path from the origin to the destination and its cost in the router's own unit."""

    nodes: tuple[Node, ...]  # a simple path from origin to destination
    cost: float  # the router's own unit; comparable only within one router


@runtime_checkable
class Router(Protocol):
    """Finds routes for the travels of a fleet (spec §10.1); the default is :class:`ShortestDistanceRouter`.

    `route` returns None when there is no route. It must not change the simulation's state: rankings call it for
    candidates that are never travelled. Costs are comparable only within one router.
    """

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None: ...


_HEADING_TOLERANCE = 1e-9
"""Heading changes below this many radians are taken as 0 (spec §9.4)."""


def arc_direction(source: Node, target: Node) -> float:
    """The direction of the chord from `source` to `target` in radians.

    The two nodes of an arc of a resolved network never share a position (spec L16 of the layout-only design), so
    every such arc has a direction. For two nodes at one position, which a graph built by hand and given to a router
    directly can still hold, it returns 0.0, the ``atan2`` of a zero vector.
    """
    return math.atan2(target.y - source.y, target.x - source.x)


def heading_change(heading: float, direction: float) -> float:
    """The change in ``[0, pi]`` from `heading` to `direction`. A change below :data:`_HEADING_TOLERANCE` is 0: rounding
    in the coordinates of collinear nodes is not a turn."""
    change = abs(direction - heading)
    change = min(change, 2 * math.pi - change)
    return 0.0 if change < _HEADING_TOLERANCE else change


def heading_changes(nodes: Sequence[Node], heading: float | None) -> tuple[float | None, ...]:
    """The heading change in ``[0, pi]`` at each node of `nodes` except the last, between the arc that enters it and the
    arc that leaves it (spec §9.4).

    The arc that enters the first node is the one that gave the AGV `heading`; None means it is unknown, and so is the
    change at the first node.
    """
    changes: list[float | None] = []
    for source, target in zip(nodes, nodes[1:]):
        direction = arc_direction(source, target)
        changes.append(None if heading is None else heading_change(heading, direction))
        heading = direction
    return tuple(changes)


class _Leg:
    """The leg from `source` to `target` of a graph that is not exactly a :class:`LayoutGraph`, whose ``length`` asks
    the graph's own ``length`` when it is read: a search reads it where the search over such a graph always called
    ``graph.length``."""

    __slots__ = ("graph", "source", "target")

    def __init__(self, graph: LayoutGraph, source: Node, target: Node) -> None:
        self.graph, self.source, self.target = graph, source, target

    @property
    def length(self) -> float:
        return self.graph.length(self.source, self.target)


def _outgoing(graph: LayoutGraph) -> Callable[[Node], Iterable[tuple[Node, Any]]]:
    """How a search reads the legs leaving a node of `graph`: ``graph.outgoing`` for a graph that is exactly a
    :class:`LayoutGraph`; for any other graph object (a subclass, which may answer ``neighbors`` or ``length``
    differently, or an object that only has those two) ``graph.neighbors`` once per expansion, each neighbour with a
    :class:`_Leg` that asks ``graph.length`` when its length is read."""
    if type(graph) is LayoutGraph:
        return graph.outgoing

    def legs(node: Node) -> list[tuple[Node, _Leg]]:
        return [(neighbor, _Leg(graph, node, neighbor)) for neighbor in graph.neighbors(node)]

    return legs


def shortest_path(
    graph: LayoutGraph,
    origin: Node,
    destination: Node,
    *,
    allowed: Callable[[Node, Node], bool] | None = None,
    heuristic: bool = False,
    weight: Callable[[Node, Node], float] | None = None,
    penalty: Callable[[Node, Node, float], float] | None = None,
) -> tuple[tuple[Node, ...], float] | None:
    """The path of least summed arc length, or ``None``; ties break by node id.

    ``allowed(u, v)`` returning false excludes the leg from ``u`` to ``v``. With ``heuristic`` the search is A* with
    the chord distance to the destination, which never overestimates because an arc is never shorter than its chord.
    ``weight(u, v)``, non-negative, replaces the arc length as the cost of a leg; it is not meant for ``heuristic``,
    whose estimate is a length. ``penalty(u, v, t)``, non-negative, is added to the cost of the leg from ``u`` to ``v``
    when it is expanded at the accumulated cost ``t``; infinite excludes the leg. A penalty makes the answer a
    heuristic: a leg costs differently at different ``t``, which a shortest-path search does not account for.
    """
    if origin == destination:
        return (origin,), 0.0

    def estimate(node: Node) -> float:
        return math.hypot(destination.x - node.x, destination.y - node.y) if heuristic else 0.0

    outgoing = _outgoing(graph)
    best: dict[Node, float] = {origin: 0.0}
    previous: dict[Node, Node] = {}
    heap: list[tuple[float, str, float, Node]] = [(estimate(origin), origin.id, 0.0, origin)]
    while heap:
        _, _, cost, node = heapq.heappop(heap)
        if node == destination:
            path = [node]
            while path[-1] in previous:
                path.append(previous[path[-1]])
            path.reverse()
            return tuple(path), cost
        if cost > best[node]:
            continue
        for neighbor, arc in outgoing(node):
            if allowed is not None and not allowed(node, neighbor):
                continue
            extra = 0.0 if penalty is None else penalty(node, neighbor, cost)
            if extra == math.inf:
                continue
            new_cost = cost + (arc.length if weight is None else weight(node, neighbor)) + extra
            if new_cost < best.get(neighbor, math.inf):
                best[neighbor] = new_cost
                previous[neighbor] = node
                heapq.heappush(heap, (new_cost + estimate(neighbor), neighbor.id, new_cost, neighbor))
    return None


class ShortestDistanceRouter:
    """Cost is the path length (``graph.path_length`` of the route); a leg that needs an avoided resource, or enters an
    avoided node, is excluded.

    With ``"dijkstra"`` the router keeps the search from an origin and continues it for the next destination asked from
    there, which gives the route a new search would give. A kept search also keeps the cost of each route it has
    answered, so a destination asked again gets the float computed the first time, not a new sum. The router keeps at
    most `max_states` searches, the least recently used discarded beyond it; 0 keeps none. Only a request that
    :func:`~simulatte.intralogistics.route_search.reusable` accepts is answered from a kept search: one that avoids
    nothing, on a built-in view of a layout-built graph, from the graph's own node object. A* never is.

    The bound is a count of searches over all the graphs the router has searched, and what a search holds grows with
    its graph: a search by length takes 21 to 22 bytes per node settled everywhere, the kept costs included, and at most
    24.7 at any point (measured with ``tracemalloc`` on CPython 3.14.3, on lattices of 2,562 to 22,562 nodes). The
    default bound of 1,024 therefore holds at most about 25 MB per 1,000 nodes (65 MB on 2,562 nodes), and the layout's
    default limit of 100,000 nodes would give about 2.5 GB (extrapolated, not measured). A graph searched also holds,
    shared by its searches, an index of 270 to 305 bytes per node. Pass a smaller `max_states` for a large graph; 0
    keeps no search. See :data:`~simulatte.intralogistics.route_search.DEFAULT_MAX_STATES`.
    """

    _states: SearchStates[LengthSearch] | None = None  # None for a subclass that does not call this constructor

    def __init__(
        self, algorithm: Literal["dijkstra", "astar"] = "dijkstra", *, max_states: int = DEFAULT_MAX_STATES
    ) -> None:
        if algorithm not in ("dijkstra", "astar"):
            raise ValueError(f"unknown algorithm {algorithm!r}")
        self.algorithm = algorithm
        self._states = SearchStates(max_states)

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        return self._route(request, view, None)

    def _route(
        self, request: RouteRequest, view: TrafficView, penalty: Callable[[Node, Node, float], float] | None
    ) -> Route | None:
        """The route with `penalty` added to the cost of each leg (see :func:`shortest_path`), for
        :class:`CongestionAwareRouter`; its cost is the path length plus the penalties of its legs."""
        return self._search(request, view, penalty, self._states)

    def _search(
        self,
        request: RouteRequest,
        view: TrafficView,
        penalty: Callable[[Node, Node, float], float] | None,
        states: SearchStates[LengthSearch] | None,
    ) -> Route | None:
        """:meth:`_route`, continuing a search kept in `states` where the request allows it (no penalty, Dijkstra,
        :func:`~simulatte.intralogistics.route_search.reusable`)."""
        graph = view.graph
        if (
            penalty is None
            and states is not None
            and states.max_states
            and self.algorithm == "dijkstra"
            and reusable(graph, request, view)
        ):
            origin = request.origin
            destination = request.destination
            found = continued(
                states,
                graph,
                ("dijkstra", id(origin)),
                lambda: LengthSearch(graph, origin),
                lambda search: search.reach(destination, graph.path_length),  # the cost computed once per destination
            )
            return None if found is None else Route(*found)
        found = shortest_path(
            graph,
            request.origin,
            request.destination,
            allowed=_leg_filter(request.avoid, view),
            heuristic=self.algorithm == "astar",
            penalty=penalty,
        )
        if found is None:
            return None
        path = found[0]
        cost = graph.path_length(path)  # an fsum, as every other user of route cost computes it
        if penalty is not None:
            extras, reached = [], 0.0
            for u, v in zip(path, path[1:]):
                extras.append(extra := penalty(u, v, reached))
                reached = reached + graph.length(u, v) + extra  # as the search accumulated it
            cost += math.fsum(extras)
        return Route(path, cost)


def _leg_filter(avoid: frozenset[Resource], view: TrafficView) -> Callable[[Node, Node], bool] | None:
    """The `allowed` argument of :func:`shortest_path` for a request's `avoid`: a leg is excluded when its end node or
    any resource of ``view.resources(u, v)`` is avoided; None when nothing is."""
    if not avoid:
        return None

    def allowed(u: Node, v: Node) -> bool:
        return v not in avoid and not any(resource in avoid for resource in view.resources(u, v))

    return allowed


_State = tuple["Node", "Node | None"]
"""A state of the turning search: a node and the node the arc that entered it came from (None at the origin)."""


_EXACT_INT = 2**53
"""The largest ``int`` a kept search by time takes as a number of its key: a speed cap is kept as a float, which holds
every ``int`` up to this size exactly."""


class _Timing:
    """The times a request's AGV needs for a leg and for a turn (spec §10.2).

    The limits of a profile that has them are sampled once, at the request's load and the AGV's battery level now. A
    leg costs ``length / min(v_max, speed_limit)`` with them, else ``travel_time`` of the profile. A turn costs the
    ``turn_time`` of the heading change, plus, for a profile with limits, the time lost slowing from the lower cap ``u``
    of the two arcs to the speed ``c`` the turn allows, and regaining ``u``: ``(u - c) ** 2 / (2 * u) * (1 / accel + 1 /
    decel)`` when ``c < u``. As in the executor, ``c`` is 0 where ``turn_time`` is positive (the vehicle stops) and
    ``corner_speed`` of the heading change otherwise. A profile without limits is at rest at every node: a turn costs
    its ``turn_time`` only. An AGV at the origin is at rest too: the first turn costs ``turn_time`` only.
    """

    def __init__(self, agv: AGV, load_weight: float, view: TrafficView) -> None:
        self.agv_type: AGVType = agv.agv_type
        self.profile = self.agv_type.speed_profile
        self.load_weight = load_weight
        capacity = agv.battery.capacity
        # the level now (the pure read, without accounting), as a share of the capacity like `Battery.level_pct`
        self.level = agv.battery_level_now() / capacity if capacity > 0 else 0.0
        self.view = view
        self.kin = (
            checked_limits(self.profile, load_weight, self.level)
            if isinstance(self.profile, KinematicProfile)
            else None
        )
        self.stalled = self.kin is not None and cannot_move(self.kin)
        self.turn_time = self.agv_type.turn_time
        self.corner_speed = self.agv_type.corner_speed if self.kin is not None else None
        self.turning = self.turn_time is not None or self.corner_speed is not None
        self._built_in_view = type(view) in _BUILT_IN_VIEWS
        self.arcs: LayoutGraph | None = None  # the graph whose arcs are read, if any: see `read_arcs_of`
        self._legs: dict[tuple[Node, Node], tuple[float, float]] = {}

    def read_arcs_of(self, graph: LayoutGraph) -> None:
        """Read the lengths and speed limits of the legs from the arcs of `graph`, the view's graph, where they are
        the view's answers: when the view is exactly one of the two built-in views and the graph exactly a
        :class:`LayoutGraph`. Otherwise (and until this is called) the view is asked."""
        self.arcs = graph if self._built_in_view and type(graph) is LayoutGraph else None

    def leg(self, u: Node, v: Node, arc: Arc | None = None) -> tuple[float, float]:
        """The time of the arc from `u` to `v` and its speed cap ``min(v_max, speed_limit)`` (infinite if no limits).

        The length and the speed limit are the view's. Where they are those of the arc (see :meth:`read_arcs_of`),
        the arc is read instead: `arc` if the caller has it, else the graph's (off the graph, where there is none, the
        view is asked and raises as it does)."""
        leg = self._legs.get((u, v))
        if leg is None:
            graph = self.arcs
            if graph is not None and arc is None:
                arc = graph.arc_between(u, v)
            if graph is not None and arc is not None:
                length, limit = arc.length, arc.speed_limit
                assert length is not None
            else:
                length, limit = self.view.length(u, v), self.view.speed_limit(u, v)
            leg = self._legs[(u, v)] = self.time_of(length, limit)
        return leg

    def time_of(self, length: float, limit: float | None) -> tuple[float, float]:
        """The time of a leg of `length` and speed limit `limit` (None: none) and its speed cap ``min(v_max, limit)``
        (infinite if no limits)."""
        kin = self.kin
        if kin is not None:
            cap = kin.v_max if limit is None else min(kin.v_max, limit)
            return (length / cap, cap)
        time = float(self.profile.travel_time(length, self.load_weight, self.level, speed_limit=limit))
        if not math.isfinite(time) or time < 0:
            name = type(self.profile).__name__
            raise ValueError(
                f"{name}.travel_time({length!r}, {self.load_weight!r}, {self.level!r}, speed_limit={limit!r}) "
                f"returned {time}; it must be finite and >= 0"
            )
        return (time, math.inf)

    def turn(self, angle: float | None, cap_in: float | None, cap_out: float) -> float:
        """The time a turn of `angle` costs between arcs of caps `cap_in` (None: at rest) and `cap_out`; an unknown
        angle turns for free."""
        if angle is None:
            return 0.0
        wait = 0.0 if self.turn_time is None else checked_turning(self.agv_type, "turn_time", angle)
        if self.kin is None or cap_in is None:
            return wait
        u = min(cap_in, cap_out)
        if wait > 0.0:
            c = 0.0
        else:
            c = math.inf if self.corner_speed is None else checked_turning(self.agv_type, "corner_speed", angle)
        if c >= u:
            return wait
        return wait + (u - c) ** 2 / (2 * u) * (1 / self.kin.accel + 1 / self.kin.decel)

    def step(
        self, u: Node, v: Node, heading: float | None, cap_in: float | None, arc: Arc | None = None
    ) -> tuple[float, float | None, float]:
        """The cost of leaving `u` for `v` (along `arc`, if the caller has it) after entering it with `heading` and
        speed cap `cap_in` (None at rest), and the heading and cap after the leg."""
        time, cap = self.leg(u, v, arc)
        direction = arc_direction(u, v)
        return self.turn_from(heading, direction, cap_in, cap) + time, direction, cap

    def turn_from(self, heading: float | None, direction: float, cap_in: float | None, cap_out: float) -> float:
        """The time of the turn from `heading` (None: unknown) into a leg of `direction`, between arcs of caps `cap_in`
        (None: at rest) and `cap_out`."""
        return self.turn(None if heading is None else heading_change(heading, direction), cap_in, cap_out)

    def key(self, origin: Node, heading: float | None) -> tuple[Any, ...] | None:
        """The key of the kept search that answers this timing's requests from `origin` with `heading`: everything the
        time of a leg or a turn depends on besides the graph (spec §5.1), and last the types of its numbers.

        - ``("timed", id(origin), v_max, types)``: limits, no turning model; a leg's time depends on ``v_max``.
        - ``("turning", id(origin), heading, id(agv_type), v_max, accel, decel, types)``: limits and a turning model; a
          turn depends also on the heading entering the origin, on ``turn_time`` and ``corner_speed`` (the type's) and
          on ``accel`` and ``decel``.
        - ``("profile", id(origin), heading if turning else None, id(agv_type), load_weight, level, types)``: no limits;
          a leg's time is the type's ``travel_time`` of the load and the level, a turn its ``turn_time``; the heading
          counts only with a turning model.

        A number of the key (the heading included, when it counts) is exactly a ``float`` or exactly an ``int`` of at
        most 2 ** 53 in size, and its type is in the key, so an ``int`` and an equal ``float`` never share a search.
        Other numbers (a ``bool``, a ``Decimal``, a ``Fraction``, a numpy scalar, a subclass of ``float``) can compare
        equal to a float and compute differently: the key is None and the request is searched as if no search were
        kept. So it is too when the load or the battery level is -0.0, which equals 0.0 but reaches ``travel_time``
        with its sign. ``v_max``, ``accel`` and ``decel`` are never -0.0 here (a vehicle with ``v_max`` or ``accel`` of
        0 has no route, a ``decel`` of 0 is refused for a vehicle that can move); the two zeros of the heading give the
        same heading change.
        """
        kin = self.kin
        if kin is None:
            numbers: tuple[Any, ...] = (self.load_weight, self.level)
            key: tuple[Any, ...] = ("profile", id(origin), heading if self.turning else None, id(self.agv_type))
        elif self.turning:
            numbers = (kin.v_max, kin.accel, kin.decel)
            key = ("turning", id(origin), heading, id(self.agv_type))
        else:
            numbers = (kin.v_max,)
            key = ("timed", id(origin))
        counted = (*numbers, heading) if self.turning and heading is not None else numbers
        for number in counted:
            kind = type(number)
            if not (kind is float or (kind is int and -_EXACT_INT <= number <= _EXACT_INT)):
                return None
        if kin is None and any(number == 0.0 and math.copysign(1.0, number) < 0 for number in numbers):
            return None  # a load or a level of -0.0
        return (*key, *numbers, tuple(type(number) for number in counted))

    def path_cost(
        self,
        nodes: Sequence[Node],
        heading: float | None,
        penalty: Callable[[Node, Node, float], float] | None = None,
    ) -> float:
        """The cost of the walk `nodes`, as the search accumulates it: each leg's time, then its `penalty`."""
        cost, cap_in = 0.0, None
        for u, v in zip(nodes, nodes[1:]):
            before = cost
            time, heading, cap_in = self.step(u, v, heading, cap_in)
            cost += time
            if penalty is not None:
                cost += penalty(u, v, before)
        return cost

    def search(
        self,
        graph: LayoutGraph,
        origin: Node,
        destination: Node,
        heading: float | None,
        allowed: Callable[[Node, Node], bool] | None,
        penalty: Callable[[Node, Node, float], float] | None = None,
    ) -> tuple[tuple[Node, ...], float] | None:
        """Dijkstra over the states (node, node the entering arc came from), for a turn costs by the arc that enters the
        node. Ties break by cost, then node id, then the id of the node the entering arc came from. `penalty` is as for
        :func:`shortest_path`; an excluded leg is not costed at all."""
        outgoing = _outgoing(graph)
        start: _State = (origin, None)
        best: dict[_State, float] = {start: 0.0}
        previous: dict[_State, _State] = {}
        heap: list[tuple[float, str, str, _State]] = [(0.0, origin.id, "", start)]
        while heap:
            cost, _, _, state = heapq.heappop(heap)
            node, before = state
            if node == destination:
                path = [node]
                while state in previous:
                    state = previous[state]
                    path.append(state[0])
                nodes = tuple(reversed(path))
                if len(set(nodes)) != len(nodes):  # a perverse turn time made a loop pay: cut it, as a route is simple
                    nodes = _without_loops(nodes)
                    cost = self.path_cost(nodes, heading, penalty)
                return nodes, cost
            if cost > best[state]:
                continue
            if before is None:
                entering, cap_in = heading, None
            else:
                entering, cap_in = arc_direction(before, node), self.leg(before, node)[1]
            for neighbor, arc in outgoing(node):
                if neighbor == before or (allowed is not None and not allowed(node, neighbor)):
                    continue  # no simple route goes back to the node it came from
                extra = 0.0 if penalty is None else penalty(node, neighbor, cost)
                if extra == math.inf:
                    continue
                time, _, _ = self.step(node, neighbor, entering, cap_in, arc)
                new_cost = cost + time + extra
                key: _State = (neighbor, node)
                if new_cost < best.get(key, math.inf):
                    best[key] = new_cost
                    previous[key] = state
                    heapq.heappush(heap, (new_cost, neighbor.id, node.id, key))
        return None


def _without_loops(path: Sequence[Node]) -> tuple[Node, ...]:
    """`path` with every loop cut at the first visit of the node it returns to."""
    kept: list[Node] = []
    for node in path:
        if node in kept:
            del kept[kept.index(node) + 1 :]
        else:
            kept.append(node)
    return tuple(kept)


def checked_limits(profile: KinematicProfile, load_weight: float, battery_level: float) -> Kinematics:
    """``profile.limits`` for a load and a battery level, checked: ``ValueError``, naming the profile and the values,
    when a value is not finite, when ``decel`` is negative, or when ``decel`` is 0 for a vehicle that can move (a stop
    cannot be planned). The executor and :class:`FastestRouter` both sample limits through this function."""
    kin = profile.limits(load_weight, battery_level)
    v_max, accel, decel = kin.v_max, kin.accel, kin.decel
    if not (math.isfinite(v_max) and math.isfinite(accel) and math.isfinite(decel)):
        problem = "every value must be finite"
    elif decel < 0:
        problem = "decel must not be negative"
    elif decel == 0 and v_max > 0 and accel > 0:
        problem = "decel must be positive for a vehicle that can move, else a stop cannot be planned"
    else:
        return kin
    raise ValueError(f"{type(profile).__name__}.limits({load_weight!r}, {battery_level!r}) returned {kin!r}: {problem}")


def cannot_move(kin: Kinematics) -> bool:
    """Whether the limits `kin` make a vehicle that cannot move: ``v_max`` or ``accel`` is not positive (spec §9.1)."""
    return not (kin.v_max > 0 and kin.accel > 0)


def checked_turning(agv_type: AGVType, name: str, angle: float) -> float:
    """What the AGV type's callable `name` (``turn_time`` or ``corner_speed``) says for the heading change `angle`:
    ``ValueError``, naming the type, for NaN or a negative value, and for an infinite ``turn_time``. An infinite
    ``corner_speed`` is no cap."""
    value = float(getattr(agv_type, name)(angle))
    if math.isnan(value) or value < 0 or (name == "turn_time" and math.isinf(value)):
        allowed = "finite and >= 0" if name == "turn_time" else "not NaN and >= 0"
        raise ValueError(f"AGVType {agv_type.name!r}: {name}({angle}) returned {value}; it must be {allowed}")
    return value


class FastestRouter:
    """Cost is the time the request's AGV needs: its legs at ``min(v_max, speed_limit)``, or by ``travel_time`` for a
    profile without limits, and its turns (spec §10.2); see :class:`_Timing`. The limits are those of the request's load
    and the AGV's battery level now. A vehicle that cannot move (``v_max`` or ``accel`` not positive) has no route.

    The AGV's heading is taken as its heading at the origin: the first arc pays the turn from it, at rest. With a
    turning model (``corner_speed`` for a profile with limits, or ``turn_time``) the search state is the node and the
    arc that entered it, and a node is never left for the node the AGV came from. The route is the least-cost walk
    cut to a simple path: where a turn time makes a walk that returns to a node cheaper, it is cut at the first visit
    and its cost is that of the cut route. It is therefore not guaranteed to be the least-cost simple path.

    A request without an AGV is routed by length, as :class:`ShortestDistanceRouter` does, and its cost is a length:
    a cost is comparable only within one router and one kind of request. A leg is excluded when it enters an avoided
    node or needs an avoided resource, as for :class:`ShortestDistanceRouter`. Ties break by node id.

    The router keeps the search from an origin and continues it for the next destination asked from there, which gives
    the route a new search would give. It keeps at most `max_states` searches of every kind together, the least
    recently used discarded beyond it; 0 keeps none. A request without an AGV continues a search by length, as
    :class:`ShortestDistanceRouter` does. A request with an AGV continues the search kept for everything its times
    depend on (:meth:`_Timing.key`): for a profile with limits the origin and ``v_max``, with a turning model also the
    heading at the origin, the AGV type, ``accel`` and ``decel``; for a profile without limits the origin, the AGV type,
    the load, the battery level and, with a turning model, the heading. The limits are sampled at every request as
    before, so a vehicle that cannot move still has no route. Only a request that
    :func:`~simulatte.intralogistics.route_search.reusable` accepts is answered from a kept search, and only if those
    values are floats or ints (an ``int`` and an equal ``float`` never share a search) and the load and the level are
    not -0.0; a request of :class:`CongestionAwareRouter` that carries a penalty never is. A continued search calls
    ``turn_time``, ``corner_speed`` and ``travel_time`` at most as often as separate searches would, and never with
    other arguments (``limits`` once per request, as before), so ``travel_time`` of a profile without limits must be
    pure, as the other three already must.

    The bound is a count of searches of every kind over all the graphs the router has searched, and what a search holds
    grows with its graph (measured with ``tracemalloc`` on CPython 3.14.3, on lattices of 2,562 to 22,562 nodes): a
    search by time without a turning model takes 13 to 14 bytes per node settled everywhere and at most 16.7 at any
    point, a search by length (for requests without an AGV, which keeps the cost of each route it has answered) 21 to
    22 and at most 24.7, and a search with a turning model 32 bytes per directed arc settled everywhere and at most
    40.5. The default bound of 1,024 therefore holds at most about 17 MB per 1,000 nodes in searches by time, 25 MB in
    searches by length, or about 42 MB per 1,000 arcs with a turning model (44 MB, 65 MB and 210 MB on 2,562 nodes and
    5,024 arcs); the layout's default limit of 100,000 nodes would give about 1.7 GB by time without a turning model and
    2.5 GB by length (extrapolated, not measured). A graph searched by time also holds, shared by its searches, an index
    of 270 to 305 bytes per node and a table of about 210 bytes per arc. Vehicles whose limits follow the battery (the
    default :class:`~simulatte.intralogistics.speed.TrapezoidalProfile` does) or whose profile has no limits give every
    battery level a search of its own, so the router fills its bound with searches that are not asked again. Pass a
    smaller `max_states` for a large graph; 0 keeps no search. See
    :data:`~simulatte.intralogistics.route_search.DEFAULT_MAX_STATES`.
    """

    _states: SearchStates[Any] | None = None  # None for a subclass that does not call this constructor

    def __init__(self, *, max_states: int = DEFAULT_MAX_STATES) -> None:
        self._states = SearchStates(max_states)

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        return self._route(request, view, None)

    def _route(
        self, request: RouteRequest, view: TrafficView, penalty: Callable[[Node, Node, float], float] | None
    ) -> Route | None:
        """The route with `penalty` added to the cost of each leg (see :func:`shortest_path`), for
        :class:`CongestionAwareRouter`; its cost is the time plus the penalties of its legs."""
        agv, origin, destination = request.agv, request.origin, request.destination
        if agv is None or origin == destination:
            return _BY_LENGTH._search(request, view, None, self._states if agv is None else None)
        timing = _Timing(agv, request.load_weight, view)
        if timing.stalled:
            return None
        graph = view.graph
        states = self._states
        if penalty is None and states is not None and states.max_states and reusable(graph, request, view):
            heading = agv.heading
            key = timing.key(origin, heading)
            if key is not None:
                agv_type = None if key[0] == "timed" else timing.agv_type  # kept alive while its id is in a key
                make: Callable[[], TimedSearch | TurningSearch] = (
                    (lambda: TurningSearch(graph, origin, heading, agv_type))
                    if timing.turning
                    else (lambda: TimedSearch(graph, origin, agv_type))
                )
                found = continued(states, graph, key, make, lambda search: search.reach(destination, timing))
                return None if found is None else Route(*found)
        allowed = _leg_filter(request.avoid, view)
        timing.read_arcs_of(graph)
        if timing.turning:
            found = timing.search(graph, origin, destination, agv.heading, allowed, penalty)
        else:
            found = shortest_path(
                graph,
                origin,
                destination,
                allowed=allowed,
                weight=lambda u, v: timing.leg(u, v)[0],
                penalty=penalty,
            )
        return None if found is None else Route(*found)


_BY_LENGTH = ShortestDistanceRouter(max_states=0)
"""The search by length of :class:`FastestRouter`'s requests that are routed by length; it keeps no search itself, a
fastest router keeps its own."""


class _Congestion:
    """The penalty of the legs for one request of :class:`CongestionAwareRouter`:
    ``wait_weight * w * exp(-t / horizon)``, with `w` of a leg read from the view once, however many times the search
    expands it, and infinite where the leg is excluded."""

    def __init__(self, agv: AGV, view: TrafficView, wait_weight: float, horizon: float) -> None:
        self.agv = agv
        self.view = view
        self.wait_weight = wait_weight
        self.horizon = horizon
        self._weights: dict[tuple[Node, Node], float] = {}

    def weight(self, u: Node, v: Node) -> float:
        """The largest, over the resources of the leg from `u` to `v` that are inadmissible for the AGV now, of
        ``(blocking holders + pending claims) * mean_hold``; 0.0 when there are none, infinity when every blocking
        holder of one of them is stranded."""
        weight = self._weights.get((u, v))
        if weight is None:
            view = self.view
            weight = 0.0
            for resource, holders in view.blockers(self.agv, u, v):
                if all(view.disposition(holder) is Disposition.STRANDED for holder in holders):
                    weight = math.inf
                    break
                weight = max(weight, (len(holders) + view.pending(resource)) * view.mean_hold(resource))
            self._weights[(u, v)] = weight
        return weight

    def __call__(self, u: Node, v: Node, reached: float) -> float:
        weight = self.weight(u, v)
        return weight if weight == math.inf else self.wait_weight * weight * math.exp(-reached / self.horizon)


class CongestionAwareRouter:
    """A heuristic that steers a route away from legs that are busy now (spec §10.2); it does not claim an optimum.

    The cost is that of `base` (:class:`FastestRouter`, the default, or :class:`ShortestDistanceRouter`; any other base,
    or a subclass of one of them, raises ``TypeError``) plus, for each leg, ``wait_weight * w * exp(-t / horizon)``.
    `t` is the cost accumulated when the search expands the leg, in the unit of `base`, so a leg far ahead counts less:
    it will have changed by the time the AGV gets there. `w` is the largest, over the resources of the leg that the
    holders make inadmissible for the requesting AGV now (``view.blockers``, which ignores the queue and the gate), of
    ``(blocking holders + pending claims) * mean_hold``. ``view.pending`` counts the requesting AGV's own queued claim
    too, so during a reroute the resource it waits for counts one claim more. A leg with such a resource whose
    blocking holders are all stranded is excluded: no wait for it ends. ``Route.cost`` includes the penalties.

    The penalty depends on the cost at which a leg is reached, which a shortest-path search does not model, and `w` is
    a snapshot of the traffic now: the route is a good one, not the best one. Without an AGV in the request no penalty
    applies, and with ``wait_weight`` 0 the result is the base router's (a leg held by stranded AGVs is then not
    excluded). Where no penalty applies the route and its cost equal the base router's exactly.

    Under this router the reroute ratio of :class:`~simulatte.intralogistics.traffic_policy.StandardTrafficPolicy`
    (``max_detour``) compares costs that include penalties, so it no longer bounds the detour in time.
    """

    def __init__(
        self,
        base: ShortestDistanceRouter | FastestRouter | None = None,
        *,
        wait_weight: float = 1.0,
        horizon: float = 60.0,
    ) -> None:
        if base is None:
            base = FastestRouter()
        # The standard search (`travel._BUILT_IN_ROUTERS`) checks this router's routes only for the candidates it
        # examines, because they are paths of the graph by construction; that holds only while the base is exactly one
        # of these two types.
        if type(base) not in (ShortestDistanceRouter, FastestRouter):
            raise TypeError(f"base must be a ShortestDistanceRouter or a FastestRouter, not {type(base).__name__}")
        if not (math.isfinite(wait_weight) and wait_weight >= 0):
            raise ValueError(f"wait_weight must be finite and >= 0, not {wait_weight!r}")
        if not horizon > 0:
            raise ValueError(f"horizon must be positive, not {horizon!r}")
        self.base = base
        self.wait_weight = wait_weight
        self.horizon = horizon

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        agv = request.agv
        if agv is None or self.wait_weight == 0.0:
            return self.base.route(request, view)
        return self.base._route(request, view, _Congestion(agv, view, self.wait_weight, self.horizon))
