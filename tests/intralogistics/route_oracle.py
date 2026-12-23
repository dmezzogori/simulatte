"""A frozen copy of the route searches of ``simulatte.intralogistics.routing``, each made for one request alone, and
the answer they give.

This file is never edited to follow ``routing.py``: it is the oracle against which the built-in routers, which keep a
search and continue it for the next request, are compared, route by route. The search functions below are copied
unchanged from the baseline except for names (``shortest_path`` is :func:`oracle_shortest_path`; the bodies of the three
``route`` and ``_route`` methods are
:func:`oracle_route`, :func:`_shortest_route` and :func:`_fastest_route`), and so are the helpers the searches call
(``arc_direction``, ``heading_change``, ``checked_limits``, ``cannot_move``, ``checked_turning`` and the heading
tolerance), so that a change to one of them in ``routing.py`` is seen as a difference. It imports from ``routing.py``
only the request and route types (and ``KinematicProfile``, the profile class the copied code tests against, from
``speed.py``). The graph and the view are used through their own methods; a leg's length and speed limit are those of
the view's graph.

Below the copy are :class:`CheckingRouter`, which asks a built-in router and the oracle the same request and fails on
any difference, and :func:`checked_worlds`, which runs random worlds with every fleet's router wrapped in one.
"""

from __future__ import annotations

import dataclasses
import heapq
import math
import struct
import weakref
from collections.abc import Callable, Collection, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from simulatte.intralogistics.graph import Arc, LayoutGraph
from simulatte.intralogistics.routing import Route, RouteRequest
from simulatte.intralogistics.speed import KinematicProfile
from tests.intralogistics import random_worlds
from tests.intralogistics.random_worlds import CONTROLLERS, ROUTERS, RunRecord, WorldSpec, run_world

if TYPE_CHECKING:
    from collections.abc import Sequence

    from simulatte.intralogistics.agv import AGV, AGVType
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.kinematics import Kinematics
    from simulatte.intralogistics.network import Resource
    from simulatte.intralogistics.traffic import TrafficView


_HEADING_TOLERANCE = 1e-9
"""Heading changes below this many radians are taken as 0."""


def arc_direction(source: Node, target: Node) -> float:
    """The direction of the chord from `source` to `target` in radians.

    The two nodes of an arc of a resolved network never share a position, so every such arc has a direction. For two
    nodes at one position, which a graph built by hand and given to a router directly can still hold, it returns 0.0,
    the ``atan2`` of a zero vector.
    """
    return math.atan2(target.y - source.y, target.x - source.x)


def heading_change(heading: float, direction: float) -> float:
    """The change in ``[0, pi]`` from `heading` to `direction`. A change below :data:`_HEADING_TOLERANCE` is 0: rounding
    in the coordinates of collinear nodes is not a turn."""
    change = abs(direction - heading)
    change = min(change, 2 * math.pi - change)
    return 0.0 if change < _HEADING_TOLERANCE else change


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
    """Whether the limits `kin` make a vehicle that cannot move: ``v_max`` or ``accel`` is not positive."""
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


def oracle_shortest_path(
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
        for neighbor in graph.neighbors(node):
            if allowed is not None and not allowed(node, neighbor):
                continue
            extra = 0.0 if penalty is None else penalty(node, neighbor, cost)
            if extra == math.inf:
                continue
            new_cost = cost + (graph.length(node, neighbor) if weight is None else weight(node, neighbor)) + extra
            if new_cost < best.get(neighbor, math.inf):
                best[neighbor] = new_cost
                previous[neighbor] = node
                heapq.heappush(heap, (new_cost + estimate(neighbor), neighbor.id, new_cost, neighbor))
    return None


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


class _Timing:
    """The times a request's AGV needs for a leg and for a turn.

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
        self._legs: dict[tuple[Node, Node], tuple[float, float]] = {}

    def leg(self, u: Node, v: Node) -> tuple[float, float]:
        """The time of the arc from `u` to `v` and its speed cap ``min(v_max, speed_limit)`` (infinite if no limits)."""
        leg = self._legs.get((u, v))
        if leg is None:
            length, limit = _length_and_limit(self.view.graph, u, v)
            kin = self.kin
            if kin is not None:
                cap = kin.v_max if limit is None else min(kin.v_max, limit)
                leg = (length / cap, cap)
            else:
                time = float(self.profile.travel_time(length, self.load_weight, self.level, speed_limit=limit))
                if not math.isfinite(time) or time < 0:
                    name = type(self.profile).__name__
                    raise ValueError(
                        f"{name}.travel_time({length!r}, {self.load_weight!r}, {self.level!r}, speed_limit={limit!r}) "
                        f"returned {time}; it must be finite and >= 0"
                    )
                leg = (time, math.inf)
            self._legs[(u, v)] = leg
        return leg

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

    def step(self, u: Node, v: Node, heading: float | None, cap_in: float | None) -> tuple[float, float | None, float]:
        """The cost of leaving `u` for `v` after entering it with `heading` and speed cap `cap_in` (None at rest), and
        the heading and cap after the leg."""
        time, cap = self.leg(u, v)
        direction = arc_direction(u, v)
        angle = None if heading is None else heading_change(heading, direction)
        return self.turn(angle, cap_in, cap) + time, direction, cap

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
            for neighbor in graph.neighbors(node):
                if neighbor == before or (allowed is not None and not allowed(node, neighbor)):
                    continue  # no simple route goes back to the node it came from
                extra = 0.0 if penalty is None else penalty(node, neighbor, cost)
                if extra == math.inf:
                    continue
                time, _, _ = self.step(node, neighbor, entering, cap_in)
                new_cost = cost + time + extra
                key: _State = (neighbor, node)
                if new_cost < best.get(key, math.inf):
                    best[key] = new_cost
                    previous[key] = state
                    heapq.heappush(heap, (new_cost, neighbor.id, node.id, key))
        return None


def _length_and_limit(graph: LayoutGraph, u: Node, v: Node) -> tuple[float, float | None]:
    """The travelled length and the speed limit of the arc from `u` to `v`; ``ValueError`` when there is none."""
    length, arc = graph.length(u, v), graph.arc_between(u, v)
    assert arc is not None
    return length, arc.speed_limit


def _without_loops(path: Sequence[Node]) -> tuple[Node, ...]:
    """`path` with every loop cut at the first visit of the node it returns to."""
    kept: list[Node] = []
    for node in path:
        if node in kept:
            del kept[kept.index(node) + 1 :]
        else:
            kept.append(node)
    return tuple(kept)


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
        ``(blocking holders + pending claims) * mean_hold``; 0.0 when there are none."""
        weight = self._weights.get((u, v))
        if weight is None:
            view = self.view
            weight = 0.0
            for resource, holders in view.blockers(self.agv, u, v):
                weight = max(weight, (len(holders) + view.pending(resource)) * view.mean_hold(resource))
            self._weights[(u, v)] = weight
        return weight

    def __call__(self, u: Node, v: Node, reached: float) -> float:
        weight = self.weight(u, v)
        return weight if weight == math.inf else self.wait_weight * weight * math.exp(-reached / self.horizon)


def _shortest_route(
    request: RouteRequest, view: TrafficView, penalty: Callable[[Node, Node, float], float] | None
) -> Route | None:
    """``ShortestDistanceRouter._route`` of the baseline."""
    graph = view.graph
    found = oracle_shortest_path(
        graph,
        request.origin,
        request.destination,
        allowed=_leg_filter(request.avoid, view),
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


def _fastest_route(
    request: RouteRequest, view: TrafficView, penalty: Callable[[Node, Node, float], float] | None
) -> Route | None:
    """``FastestRouter._route`` of the baseline."""
    agv, origin, destination = request.agv, request.origin, request.destination
    if agv is None or origin == destination:
        return _shortest_route(request, view, None)
    timing = _Timing(agv, request.load_weight, view)
    if timing.stalled:
        return None
    allowed = _leg_filter(request.avoid, view)
    if timing.turning:
        found = timing.search(view.graph, origin, destination, agv.heading, allowed, penalty)
    else:
        found = oracle_shortest_path(
            view.graph,
            origin,
            destination,
            allowed=allowed,
            weight=lambda u, v: timing.leg(u, v)[0],
            penalty=penalty,
        )
    return None if found is None else Route(*found)


def _is(router: Any, name: str) -> bool:
    """Whether `router` is a built-in router called `name` or a subclass of it; the classes are known by name so that
    this file imports no router."""
    return any(cls.__name__ == name for cls in type(router).__mro__)


def oracle_route(router: Any, request: RouteRequest, view: TrafficView) -> Route | None:
    """The route the oracle's search gives for `request` under the built-in `router` (or a subclass of one, whose own
    ``route`` is not called), computed with the code of this file only. The router's public settings (``base``,
    ``wait_weight``, ``horizon``) are read as the baseline reads them, at each request. A router of another type is a
    ``TypeError``."""
    if _is(router, "ShortestDistanceRouter"):
        return _shortest_route(request, view, None)
    if _is(router, "FastestRouter"):
        return _fastest_route(request, view, None)
    if _is(router, "CongestionAwareRouter"):
        agv = request.agv
        base = router.base
        if agv is None or router.wait_weight == 0.0:
            return oracle_route(base, request, view)
        penalty = _Congestion(agv, view, router.wait_weight, router.horizon)
        if _is(base, "ShortestDistanceRouter"):
            return _shortest_route(request, view, penalty)
        return _fastest_route(request, view, penalty)
    raise TypeError(f"no oracle for {type(router).__name__}")


# --- the checking router -----------------------------------------------------------------------------------------


class RouteMismatch(AssertionError):
    """A router's answer differs from the oracle's."""


def _outcome(call: Callable[[], Route | None]) -> tuple[str, Any]:
    try:
        return "answered", call()
    except Exception as error:
        return "raised", error


def _ids(route: Route) -> list[str]:
    return [node.id for node in route.nodes]


def _difference(answer: tuple[str, Any], expected: tuple[str, Any]) -> str | None:
    """How `answer` (the router's) differs from `expected` (the oracle's), or None when they are the same: the same
    nodes by identity, the same cost to the last bit, both None, or an exception of the same type and message."""
    (kind, got), (expected_kind, want) = answer, expected
    if kind == "raised" or expected_kind == "raised":
        if kind != expected_kind:
            return f"the router {_describe_outcome(answer)}, the oracle {_describe_outcome(expected)}"
        if type(got) is not type(want) or str(got) != str(want):
            return f"the router raised {type(got).__name__}({got}), the oracle {type(want).__name__}({want})"
        return None
    if got is None or want is None:
        if got is want:
            return None
        return f"the router {_describe_outcome(answer)}, the oracle {_describe_outcome(expected)}"
    if len(got.nodes) != len(want.nodes) or not all(a is b for a, b in zip(got.nodes, want.nodes)):
        note = " (the same ids, not the same objects)" if _ids(got) == _ids(want) else ""
        return f"nodes differ{note}: {_ids(got)} against {_ids(want)}"
    if struct.pack("d", got.cost) != struct.pack("d", want.cost):
        return f"cost differs: {got.cost!r} against {want.cost!r}"
    return None


def _describe_outcome(outcome: tuple[str, Any]) -> str:
    kind, value = outcome
    if kind == "raised":
        return f"raised {type(value).__name__}({value})"
    return "found no route" if value is None else f"found a route of cost {value.cost!r} through {_ids(value)}"


def _describe(request: RouteRequest) -> str:
    agv = None if request.agv is None else getattr(request.agv, "id", request.agv)
    return (
        f"{request.purpose} request {request.origin.id} -> {request.destination.id} of {agv}, "
        f"load {request.load_weight!r}, avoiding {len(request.avoid)}"
    )


class _ProxyView:
    """A view that forwards everything to another: not one of the built-in view classes."""

    def __init__(self, view: TrafficView) -> None:
        self._view = view

    def __getattr__(self, name: str) -> Any:
        return getattr(self._view, name)


_SCALED: weakref.WeakKeyDictionary[LayoutGraph, LayoutGraph] = weakref.WeakKeyDictionary()
"""The graph :class:`_ScaledView` shows for each graph, made once."""


def _scaled(graph: LayoutGraph) -> LayoutGraph:
    """A graph of the same node objects as `graph` and built as it was (by a layout or by hand), with every length
    doubled and every speed limit halved (0.7 where an arc has none)."""
    scaled = _SCALED.get(graph)
    if scaled is None:
        arcs = [
            Arc(
                node,
                target,
                bidirectional=False,
                speed_limit=0.7 if arc.speed_limit is None else 0.5 * arc.speed_limit,
                length=2.0 * graph.length(node, target),
            )
            for node in graph.nodes
            for target, arc in graph.outgoing(node)
        ]
        make = LayoutGraph._from_layout if graph._layout_frozen else LayoutGraph
        scaled = _SCALED[graph] = make(graph.nodes, arcs)
    return scaled


class _ScaledView(_ProxyView):
    """A view that is none of the built-in classes and shows another graph (:func:`_scaled`) over the same node objects.
    A router that reads another graph than the view's, or reuses what it found on another view, gives a route that the
    oracle, which asks the view, does not."""

    @property
    def graph(self) -> LayoutGraph:
        return _scaled(self._view.graph)


class CheckingRouter:
    """Wraps a built-in router; ``route`` asks it and the oracle the same request and raises :class:`RouteMismatch`
    (an ``AssertionError`` naming the request) on any difference, else returns the router's own answer, or raises the
    exception both raised. A :class:`~simulatte.intralogistics.routing.CongestionAwareRouter` is wrapped whole: its
    ``base`` is not. `calls` counts the requests; `differences` keeps every message, in case a caller of the router
    catches the error.

    Two variants impose conditions the random worlds do not draw, each by asking more than the request and discarding
    the answers, so that the run itself is answered from the request as made. With `wrap_view` the request is asked
    again on a view that is none of the built-in classes and whose graph has other lengths and speed limits, and the
    router's answer is compared with the oracle's on that view. With `equal_origin` it is asked again from an
    equal copy of its origin node. The request as made is checked in every case.
    """

    def __init__(self, router: Any, *, wrap_view: bool = False, equal_origin: bool = False) -> None:
        self.router = router
        self.calls = 0
        self.differences: list[str] = []
        self._wrap_view = wrap_view
        self._equal_origin = equal_origin

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        self.calls += 1
        if self._equal_origin:
            copied = dataclasses.replace(request, origin=dataclasses.replace(request.origin))
            self._compare_and_discard(copied, view)
        if self._wrap_view:
            self._compare_and_discard(request, _ScaledView(view))  # type: ignore[arg-type]
        return self._compare(request, view)

    def _compare_and_discard(self, request: RouteRequest, view: TrafficView) -> None:
        try:
            self._compare(request, view)
        except RouteMismatch:
            raise
        except Exception:  # raised by both, as the check of the request as made will show
            pass

    def _compare(self, request: RouteRequest, view: TrafficView) -> Route | None:
        answer = _outcome(lambda: self.router.route(request, view))
        expected = _outcome(lambda: oracle_route(self.router, request, view))
        problem = _difference(answer, expected)
        if problem is not None:
            message = f"{type(self.router).__name__} differs from the oracle on {_describe(request)}: {problem}"
            self.differences.append(message)
            raise RouteMismatch(message)
        kind, value = answer
        if kind == "raised":
            raise value
        return value


# --- random worlds with every router checked --------------------------------------------------------------------

VARIANTS = ("shared", "turning", "plain", "weighted", "wrapped_view", "equal_origin")
"""The conditions `checked_worlds` can impose from outside the draw: one router object shared by every fleet of a world,
a turning model (``turn_time`` and ``corner_speed``) on every vehicle, a profile without limits on every vehicle whose
travel time depends on the load and the battery level, a congestion-aware router over a shortest-distance base with a
``wait_weight`` other than 0 and 1, a view that is not a built-in one and shows another graph over the same nodes, and
an origin that is an equal copy of a node."""


@dataclass(frozen=True)
class CheckedRun:
    """A run of `checked_worlds`: the world as run (variants imposed), its controller and router, the number of
    requests the wrapped routers answered, and the record."""

    spec: WorldSpec
    controller: str
    router: str
    calls: int
    record: RunRecord


WEIGHTED_WAIT_WEIGHT = 3.7
"""The ``wait_weight`` of the ``weighted`` variant: not 0 or 1, and not a power of two."""


class _LoadSensitivePlain(random_worlds.Plain):
    """A profile without limits whose travel time depends on the load and on the battery level, for the ``plain``
    variant (the drawn ``Plain`` ignores both): a share of the speed is lost to the load and to a low battery."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        speed = self.speed if speed_limit is None else min(self.speed, speed_limit)
        return distance / (speed * (1.0 - 0.01 * load_weight) * (0.5 + 0.5 * max(battery_level, 0.0)))


def impose(spec: WorldSpec, variants: Iterable[str]) -> WorldSpec:
    """`spec` with the vehicle variants (``turning``, ``plain``) imposed on every fleet; the draw itself is not touched,
    so the seed's world is the same one without them. The ``plain`` profile that depends on load and level is put in
    place by :func:`checked_worlds` for the length of the run."""
    variants = set(variants)
    fleets = []
    for fleet in spec.fleets:
        vehicle = fleet.vehicle
        if "turning" in variants:
            vehicle = dataclasses.replace(vehicle, corner_speed=True, turn_time=True)
        if "plain" in variants and vehicle.profile[0] != "plain":
            vehicle = dataclasses.replace(vehicle, profile=("plain", vehicle.profile[1]))
        fleets.append(dataclasses.replace(fleet, vehicle=vehicle))
    return dataclasses.replace(spec, fleets=tuple(fleets))


def checked_worlds(
    seeds: Iterable[int],
    *,
    variants: Iterable[str],
    controllers: Iterable[str] = CONTROLLERS,
    routers: Iterable[str] = ROUTERS,
) -> Iterator[CheckedRun]:
    """Run the random world of each seed under each controller and router, every fleet's router wrapped in a
    :class:`CheckingRouter`, with the `variants` (names of :data:`VARIANTS`) imposed. Each run is one
    :func:`~tests.intralogistics.random_worlds.run_world`; the routers are wrapped from outside, by replacing the
    ``make_router`` that ``build_world`` calls for the length of the run, so that no draw, record or fingerprint
    changes. A difference from the oracle raises ``AssertionError`` after the run in which it happened (the first one
    stops the run)."""
    variants = tuple(variants)
    unknown = set(variants) - set(VARIANTS)
    if unknown:
        raise ValueError(f"unknown variants {sorted(unknown)}")
    controllers, routers = tuple(controllers), tuple(routers)
    for seed in seeds:
        spec = impose(random_worlds.world_spec(seed), variants)
        for controller in controllers:
            for router in routers:
                yield _checked_run(spec, controller, router, variants)


@contextmanager
def imposed_routers(router: str, variants: Collection[str], *, wrap: bool = True) -> Iterator[list[CheckingRouter]]:
    """For the length of the block every fleet of a random world gets the router called `router` with the router
    `variants` imposed, wrapped in a :class:`CheckingRouter` unless `wrap` is false, and the ``plain`` profile is the
    one that depends on load and level; yields the wrappers, filled as the routers are made. ``make_router`` and
    ``Plain`` of ``random_worlds`` are replaced, and put back at the end."""
    from simulatte.intralogistics import CongestionAwareRouter, ShortestDistanceRouter

    original_router, original_plain = random_worlds.make_router, random_worlds.Plain
    wrappers: list[CheckingRouter] = []
    shared: list[Any] = []

    def builtin() -> Any:
        if "weighted" in variants and router == "congestion":
            return CongestionAwareRouter(base=ShortestDistanceRouter(), wait_weight=WEIGHTED_WAIT_WEIGHT)
        return original_router(router)

    def make_router(name: str) -> Any:
        if "shared" in variants:
            if not shared:
                shared.append(builtin())
            inner = shared[0]
        else:
            inner = builtin()
        if not wrap:
            return inner
        wrapper = CheckingRouter(inner, wrap_view="wrapped_view" in variants, equal_origin="equal_origin" in variants)
        wrappers.append(wrapper)
        return wrapper

    random_worlds.make_router = make_router
    if "plain" in variants:
        random_worlds.Plain = _LoadSensitivePlain  # type: ignore[misc]
    try:
        yield wrappers
    finally:
        random_worlds.make_router, random_worlds.Plain = original_router, original_plain


def _checked_run(spec: WorldSpec, controller: str, router: str, variants: tuple[str, ...]) -> CheckedRun:
    with imposed_routers(router, variants) as wrappers:
        record = run_world(spec, router=router, controller=controller)  # type: ignore[arg-type]
    differences = [message for wrapper in wrappers for message in wrapper.differences]
    if differences:
        raise AssertionError(f"seed {spec.seed}, {controller}, {router}: {differences[0]}")
    return CheckedRun(spec, controller, router, sum(wrapper.calls for wrapper in wrappers), record)
