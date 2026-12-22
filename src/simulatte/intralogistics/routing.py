"""Routing: the router protocol and the shortest-distance, fastest and congestion-aware routers."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from simulatte.intralogistics.graph import arc_direction
from simulatte.intralogistics.route_search import (
    DEFAULT_MAX_STATES,
    LengthSearch,
    SearchStates,
    TimedSearch,
    TurningSearch,
    index_of,
)
from simulatte.intralogistics.speed import KinematicProfile

if TYPE_CHECKING:
    from collections.abc import Sequence

    from simulatte.intralogistics.agv import AGV, AGVType
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.kinematics import Kinematics
    from simulatte.intralogistics.network import Resource
    from simulatte.intralogistics.route_search import Allowed, Penalty
    from simulatte.intralogistics.traffic import TrafficView


@dataclass(frozen=True)
class RouteRequest:
    """What a router is asked: a route from `origin` to `destination`.

    Attributes:
        agv: The vehicle that will travel; None for a request that is not made for a vehicle.
        origin: The node the route starts from.
        destination: The node it ends at.
        load_weight: The weight on board.
        avoid: Traffic resources and nodes the route must go around; a reroute fills it.
        purpose: What the travel is for: ``"travel"``, ``"rest"``, ``"make_way"``, ``"charging"`` or
            ``"step_aside"``.
    """

    agv: AGV | None
    origin: Node
    destination: Node
    load_weight: float = 0.0
    avoid: frozenset[Resource] = frozenset()
    purpose: str = "travel"


@dataclass(frozen=True)
class Route:
    """A router's answer.

    Attributes:
        nodes: A simple path along the graph's arcs from the origin to the destination.
        cost: The route's cost in the router's own unit, comparable only with costs of the same router.
    """

    nodes: tuple[Node, ...]  # a simple path from origin to destination
    cost: float  # the router's own unit; comparable only within one router


@runtime_checkable
class Router(Protocol):
    """Finds routes for the travels of a fleet: the protocol of a router.

    Give one as ``Fleet(router=...)``; the default is :class:`ShortestDistanceRouter`. Any object with a
    :meth:`route` method is a router.
    """

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        """Find a route for `request`.

        It must not change the simulation's state: slots rank candidates by calling it for routes that are never
        travelled.

        Args:
            request: What is asked.
            view: The traffic view; ``view.graph`` is the graph to search.

        Returns:
            A route along the graph's arcs that honours ``request.avoid``, or None when there is none.
        """
        ...


_HEADING_TOLERANCE = 1e-9
"""Heading changes below this many radians are taken as 0."""


def heading_change(heading: float, direction: float) -> float:
    """The change in ``[0, pi]`` from `heading` to `direction`. A change below :data:`_HEADING_TOLERANCE` is 0: rounding
    in the coordinates of collinear nodes is not a turn."""
    change = abs(direction - heading)
    change = min(change, 2 * math.pi - change)
    return 0.0 if change < _HEADING_TOLERANCE else change


def heading_changes(nodes: Sequence[Node], heading: float | None) -> tuple[float | None, ...]:
    """The heading change in ``[0, pi]`` at each node of `nodes` except the last, between the arc that enters it and the
    arc that leaves it.

    The arc that enters the first node is the one that gave the AGV `heading`; None means it is unknown, and so is the
    change at the first node.
    """
    changes: list[float | None] = []
    for source, target in zip(nodes, nodes[1:]):
        direction = arc_direction(source, target)
        changes.append(None if heading is None else heading_change(heading, direction))
        heading = direction
    return tuple(changes)


class ShortestDistanceRouter:
    """Router whose cost is the length of the route; the default router of a fleet.

    It minimises the summed length of the arcs, and ties break by node id. A leg that needs an avoided resource, or
    enters an avoided node, is excluded.

    The router keeps the search from an origin and continues it for the next destination asked from there; the answer
    is the one a new search gives. The kept searches of a graph hold up to about 25 MB per 1,000 nodes with the default
    `max_states`: pass a smaller one for a large graph.

    Args:
        max_states: The most searches the router keeps on one graph, the least recently used discarded beyond it; 0
            keeps none.
    """

    _states: SearchStates | None = None  # None for a subclass that does not call this constructor

    def __init__(self, *, max_states: int = DEFAULT_MAX_STATES) -> None:
        self._states = SearchStates(max_states)

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        """Find the shortest route for `request`.

        Args:
            request: What is asked.
            view: The traffic view whose graph is searched.

        Returns:
            The route, whose cost is its length, or None when there is none.
        """
        return self._route(request, view, None)

    def _route(self, request: RouteRequest, view: TrafficView, penalty: Penalty | None) -> Route | None:
        """The route with `penalty` added to the cost of each leg, for :class:`CongestionAwareRouter`; its cost is the
        path length plus the penalties of its legs."""
        return _search(request, view, penalty, self._states, None)


def _search(
    request: RouteRequest,
    view: TrafficView,
    penalty: Penalty | None,
    states: SearchStates | None,
    timing: _Timing | None,
) -> Route | None:
    """The route of least time by `timing`, or of least length without one, plus the `penalty` of each leg.

    The search is one kept in `states`, and kept again, for a request that avoids nothing, carries no penalty and starts
    from a graph's own node (:func:`~simulatte.intralogistics.route_search.index_of`), if its timing has a key; any
    other request has a search of its own."""
    graph, origin, destination = view.graph, request.origin, request.destination
    allowed = _leg_filter(request.avoid, view)
    index, own = index_of(graph, origin)
    key = None
    if own and allowed is None and penalty is None and states is not None:
        key = ("length", id(origin)) if timing is None else timing.key(origin)
    kept = key is not None

    def make() -> Any:
        if timing is None:
            return LengthSearch(index, origin, allowed, penalty, kept=kept)
        if timing.turning:
            return TurningSearch(index, origin, timing.heading, timing.agv_type, allowed, penalty, kept=kept)
        return TimedSearch(index, origin, timing.agv_type, allowed, penalty, kept=kept)

    def length_of(path: tuple[Node, ...]) -> float:
        cost = graph.path_length(path)  # an fsum, as every other user of route cost computes it
        if penalty is None:
            return cost
        extras, reached = [], 0.0
        for u, v in zip(path, path[1:]):
            extras.append(extra := penalty(u, v, reached))
            reached = reached + graph.length(u, v) + extra  # as the search accumulated it
        return cost + math.fsum(extras)

    def ask(search: Any) -> tuple[tuple[Node, ...], float] | None:
        return search.reach(destination, length_of if timing is None else timing)

    found = states.continued(graph, key, make, ask) if kept and states is not None else ask(make())
    return None if found is None else Route(*found)


def _leg_filter(avoid: frozenset[Resource], view: TrafficView) -> Allowed | None:
    """The `allowed` argument of a search for a request's `avoid`: a leg is left out when its end node or any resource
    of ``view.resources(u, v)`` is avoided; None when nothing is."""
    if not avoid:
        return None

    def allowed(u: Node, v: Node) -> bool:
        return v not in avoid and not any(resource in avoid for resource in view.resources(u, v))

    return allowed


_EXACT_INT = 2**53
"""The largest ``int`` a kept search by time takes as a number of its key: a speed cap is kept as a float, which holds
every ``int`` up to this size exactly."""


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

    def __init__(self, agv: AGV, load_weight: float) -> None:
        self.agv_type: AGVType = agv.agv_type
        self.profile = self.agv_type.speed_profile
        self.load_weight = load_weight
        battery, level = agv.battery, agv.battery_level_now()
        # the level now (the pure read, without accounting), as a share of the capacity like `Battery.level_pct`; a
        # vehicle without a battery moves as with a full one
        if battery is None or level is None:
            self.level = 1.0
        else:
            self.level = level / battery.capacity if battery.capacity > 0 else 0.0
        self.kin = (
            checked_limits(self.profile, load_weight, self.level)
            if isinstance(self.profile, KinematicProfile)
            else None
        )
        self.stalled = self.kin is not None and cannot_move(self.kin)
        self.turn_time = self.agv_type.turn_time
        self.corner_speed = self.agv_type.corner_speed if self.kin is not None else None
        self.turning = self.turn_time is not None or self.corner_speed is not None
        self.heading = agv.heading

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

    def turn(self, heading: float | None, direction: float, cap_in: float | None, cap_out: float) -> float:
        """The time of the turn from `heading` into a leg of `direction`, between arcs of caps `cap_in` (None: at rest)
        and `cap_out`; from an unknown heading (None) it is free."""
        if heading is None:
            return 0.0
        angle = heading_change(heading, direction)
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

    def key(self, origin: Node) -> tuple[Any, ...] | None:
        """The key of the kept search that answers this timing's requests from `origin`: everything the time of a leg or
        a turn depends on besides the graph, and last the types of its numbers.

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
        kin, heading = self.kin, self.heading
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


class FastestRouter:
    """Router whose cost is the travel time of the request's vehicle.

    Pass it as ``Fleet(router=FastestRouter())`` when arcs have speed limits, vehicles turn slowly, or speed depends
    on load or battery. A leg costs its length at ``min(v_max, speed_limit)``, with the limits of the vehicle's speed
    profile for the request's load and its battery level now, or the profile's ``travel_time`` for a profile without
    limits. With ``corner_speed`` or ``turn_time`` on the vehicle type each turn adds its time, the first one taken
    at rest from the vehicle's heading at the origin. A vehicle that cannot move (``v_max`` or ``accel`` not positive)
    has no route. A request without a vehicle is routed by length.

    The router keeps one search per origin and continues it for the next request; the answer is the one a new search
    gives. ``limits``, ``corner_speed``, ``turn_time`` and ``travel_time`` must be pure functions. The kept searches
    of a graph hold up to about 17 MB per 1,000 nodes with the default `max_states`, or 42 MB per 1,000 arcs with
    turns: pass a smaller `max_states` for a large graph.

    Args:
        max_states: The most searches the router keeps on one graph, the least recently used discarded beyond it; 0
            keeps none.
    """

    # With turns, the route is the least-cost walk cut to a simple path, so it is not guaranteed to be the least-cost
    # simple path, and a node is never left for the node the vehicle came from. Ties break by node id. A search is
    # kept for everything its times depend on (`_Timing.key`), so vehicles whose limits follow the battery level give
    # every level a search of its own.

    _states: SearchStates | None = None  # None for a subclass that does not call this constructor

    def __init__(self, *, max_states: int = DEFAULT_MAX_STATES) -> None:
        self._states = SearchStates(max_states)

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        """Find the fastest route for `request`.

        Args:
            request: What is asked.
            view: The traffic view whose graph is searched.

        Returns:
            The route, whose cost is the vehicle's travel time (a length for a request without a vehicle), or None
            when there is none or the vehicle cannot move.

        Raises:
            ValueError: The speed profile or the vehicle type answers a value that is not allowed, such as a
                negative or NaN time.
        """
        return self._route(request, view, None)

    def _route(self, request: RouteRequest, view: TrafficView, penalty: Penalty | None) -> Route | None:
        """The route with `penalty` added to the cost of each leg, for :class:`CongestionAwareRouter`; its cost is the
        time plus the penalties of its legs."""
        if request.agv is None:
            return _search(request, view, None, self._states, None)
        if request.origin == request.destination:
            return Route((request.origin,), 0.0)
        timing = _Timing(request.agv, request.load_weight)
        return None if timing.stalled else _search(request, view, penalty, self._states, timing)


class _Congestion:
    """The penalty of the legs for one request of :class:`CongestionAwareRouter`:
    ``wait_weight * w * exp(-t / horizon)``, with `w` of a leg read from the view once, however many times the search
    expands it."""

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


class CongestionAwareRouter:
    """A heuristic router that steers a route away from legs that are busy now.

    Use it under :class:`~simulatte.intralogistics.reservation.ReservationController` when traffic is heavy and
    vehicles should spread over alternative routes. Its cost is that of `base` plus, for each leg,
    ``wait_weight * w * exp(-t / horizon)``: `t` is the cost accumulated when the search reaches the leg, so a leg far
    ahead counts less, and `w` is the largest, over the leg's resources that are closed to the vehicle now, of
    ``(blocking holders + pending claims) * mean_hold``. ``Route.cost`` includes the penalties.

    The traffic is read as it is at the request, so the route is a good one, not the best one. Without a vehicle in
    the request, the route and its cost are the base router's.

    Args:
        base: The router whose cost the penalties are added to: a :class:`FastestRouter` (the default) or a
            :class:`ShortestDistanceRouter`.
        wait_weight: The weight of the penalties; 0 gives the base router's result.
        horizon: How far ahead a busy leg still counts, in the unit of the base router's cost.

    Raises:
        TypeError: `base` is neither of the two routers, or is a subclass of one.
        ValueError: `wait_weight` is negative or not finite, or `horizon` is not positive.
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
        """Find a route for `request` that avoids busy legs.

        Args:
            request: What is asked.
            view: The traffic view whose graph and traffic are read.

        Returns:
            The route, whose cost is the base router's plus the penalties of its legs, or None when there is none.
        """
        agv = request.agv
        if agv is None or self.wait_weight == 0.0:
            return self.base.route(request, view)
        return self.base._route(request, view, _Congestion(agv, view, self.wait_weight, self.horizon))
