"""A frozen copy of the standard search of ``simulatte.intralogistics.travel`` as one loop over the candidates, and
the check against it.

This file is never edited to follow ``travel.py``: it is the oracle against which the idle search that examines its
candidates in ranked order is compared, search by search. :func:`oracle_standard_target` is the ``standard_target`` that
asks the router for every candidate in node order and keeps the best, and :func:`oracle_check_route` its
``_check_route``; the baseline is the source these were copied from, unchanged except for names. It imports from the
library only types (``Node``, ``Segment``) and ``RouteRequest``; the fleet, the controller, its view and the router are
used through their own methods.

Below the copy are :class:`CheckedSearches`, which, while active, makes every call of the library's standard search
call both functions and fails on a different answer, and :func:`checked_idle_worlds`, which runs random worlds with
every search checked.
"""

from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.network import Segment
from simulatte.intralogistics.routing import RouteRequest
from tests.intralogistics import random_worlds
from tests.intralogistics.random_worlds import RunRecord, WorldSpec, run_world
from tests.intralogistics.route_oracle import VARIANTS, WEIGHTED_WAIT_WEIGHT, CheckingRouter, impose

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.mission import MissionExecutor
    from simulatte.intralogistics.routing import Route


def _require_current_node(agv: AGV) -> Node:
    """Return the AGV's current node, or fail on a broken mission invariant: the baseline's ``_require_current_node``,
    which the search calls on its host, kept here since the host of a ``Fleet``, ``MissionExecutor``, has no such
    method."""
    if agv.current_node is None:
        raise RuntimeError(f"{agv.agv_id} has no current node")
    return agv.current_node


def oracle_check_route(fleet: Fleet, route: Route, origin: Node, destination: Node) -> None:
    """Raise `ValueError`, naming the router's class, unless `route` is a simple path of arcs from `origin` to
    `destination` through the nodes of the fleet's graph themselves: an AGV moves to canonical nodes only, so a node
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
        graph = fleet.graph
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
            f"{type(fleet.router).__name__} returned an invalid route from {origin.id} to {destination.id}: {problem}"
        )


def oracle_standard_target(
    fleet: Fleet,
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

    A candidate is any node other than the AGV's that has a free slot now, that the fleet's router reaches with a
    first claim admissible now, and that does not lie ahead on the remaining route of an AGV in `concerned` unless it
    would still have a free slot for each of them after the move. The cheapest by router cost wins, ties by node id.

    With `idle` (the AGV will be idle on arrival) the node of a parking area with a free slot is taken first, cheapest
    first; failing that, the node is not a service node, not the root of a dead-end branch (an idle AGV there stops
    every vehicle that holds back for the branch; members stay valid) and not the node of a parking area that is full. A
    node that a pending claim names is not taken either unless it keeps a free slot for each of those claims after the
    move, and neither is a node whose route ends with a leg that needs a segment, zone or corridor named by a pending
    claim: an idle AGV moved out of one wait's way must not fill what another wait needs. Nor is a node whose route ends
    with a leg that needs a zone or corridor its holders make inadmissible for the AGV now: a node inside a full zone is
    no free rest, and the AGV would stop short of it and block the way. `purpose` and `load_weight` are those of the
    move the search is for; the router is asked with them, so that the search and the move make the same request apart
    from the destination. Nodes in `exclude` are never taken (a make-way move does not go back to a node the AGV made
    way from). With `roomy` (the fallback of a make-way move) the candidates are the service nodes and roots of capacity
    above 1, under every other rule except one: the segment of the last leg may be named by a pending claim, since the
    AGV comes to rest on a node with room, where its trail clears.
    """
    controller = fleet.traffic_controller
    view = controller.view
    origin = _require_current_node(agv)
    ahead = [view.route_of(other)[1:] for other in concerned]
    parking: set[Node] = set()  # nodes of parking areas with a free slot
    full: set[Node] = set()  # nodes of parking areas that are all full
    service: frozenset[Node] = frozenset()
    if idle:
        for area in fleet.parking_areas:
            (parking if area.available > 0 else full).add(area.node)
        full -= parking
        service = fleet.service_nodes
    best: Node | None = None
    best_key: tuple[int, float, str] | None = None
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
        route = fleet.router.route(RouteRequest(agv, origin, node, load_weight, purpose=purpose), view)
        if route is None:
            continue
        oracle_check_route(fleet, route, origin, node)
        if idle and any(
            view.pending(resource) > 0
            for resource in view.resources(route.nodes[-2], node)
            if not isinstance(resource, Node) and not (roomy and isinstance(resource, Segment))
        ):
            continue
        if idle and any(
            not isinstance(resource, (Node, Segment)) for resource, _ in view.blockers(agv, route.nodes[-2], node)
        ):
            continue  # a node inside a full zone or a corridor held the other way is no free rest
        if not view.admissible(agv, controller.next_claim(agv, route.nodes, 0)):
            continue
        key = (rank, route.cost, node.id)
        if best_key is None or key < best_key:
            best, best_key = node, key
    return best


# --- the checking wrapper -----------------------------------------------------------------------------------------


class SearchMismatch(AssertionError):
    """The library's standard search and the oracle answered one call differently."""


def orders(cost: object) -> bool:
    """Whether the ranked search may order a candidate of this cost: an exact ``float`` other than NaN, or an exact
    ``int``; a cost of any other type does not order. Written here from the rule, not taken from ``travel.py``."""
    return (type(cost) is float and cost == cost) or type(cost) is int


def _outcome(call: Callable[[], Node | None]) -> tuple[str, Any]:
    try:
        return "answered", call()
    except Exception as error:
        return "raised", error


def _describe_outcome(outcome: tuple[str, Any]) -> str:
    kind, value = outcome
    if kind == "raised":
        return f"raised {type(value).__name__}({value})"
    return "found no node" if value is None else f"found {value.id}"


def controller_state(fleet: Fleet) -> Any:
    """What the search may not change, as comparable values: for a ``ReservationController`` its counters, its queue,
    its pending claims and the holdings of its ledger; for every controller the state of every entity of the
    environment (vehicles, facilities, segments, zones)."""
    controller = fleet.traffic_controller
    entities = {entity: dict(fields) for entity, fields in fleet.env.entities.snapshot().items()}
    ledger = getattr(controller, "ledger", None)
    if ledger is None:
        return entities
    holdings = {
        resource.id: {agv.id: direction for agv, direction in held.items()}
        for resource, held in ledger._holders.items()
    }
    queue = [(waiting.agv.id, waiting.key, waiting.request.claim) for waiting in controller._queue]
    pending = {agv.id: (waiting.key, waiting.stopped, waiting.reviews) for agv, waiting in controller._pending.items()}
    counters = (controller._revision, controller._changes, controller._counter)
    return entities, holdings, queue, pending, counters, {agv.id: list(held) for agv, held in ledger._held.items()}


class CheckedSearches:
    """While active (a context manager), every call of the library's standard search calls the search under test and
    :func:`oracle_standard_target` (given the fleet of the host) with the same arguments, the search under test first,
    and raises :class:`SearchMismatch` (an ``AssertionError`` naming the call) when one returns another node (by
    identity) than the other, when one raises and the other does not, or when both raise exceptions of different types.
    Otherwise it returns the answer of the search under test, or raises its exception.

    The search under test is reached through every binding of the name ``standard_target`` in a module of
    ``simulatte`` (``travel.py`` uses it under that name, and ``fleet.py`` imports it); `bindings` lists the modules.

    Counts: `searches`, `none` (searches that found no node), `unordered` (searches in which some routed candidate
    has a cost that does not order, so the search under test examines the candidates in node order and compares keys
    among those that pass only; read from the routes the router returns to the search under test), `raised` and
    `by_purpose`. `differences` keeps every message.

    With `calls` (a list that the test's user callables append to), the calls made during the search under test must be,
    as a multiset, among those made during the oracle's search: never an argument the oracle's search does not use. The
    rule holds in a run where no user code raises: when such code raises, the search under test can go on to candidates
    that the oracle's search, stopped by the exception, never reached. `observed` adds up the calls of each side. With
    `pure`, the state of :func:`controller_state` is compared before and after each of the two functions.
    """

    def __init__(
        self,
        *,
        search: Callable[..., Node | None] | None = None,
        calls: list[Any] | None = None,
        pure: bool = False,
    ) -> None:
        self.searches = 0
        self.none = 0
        self.unordered = 0
        self.raised = 0
        self.by_purpose: Counter[str] = Counter()
        self.differences: list[str] = []
        self.observed = {"ranked": 0, "oracle": 0}
        self.bindings: list[str] = []
        self._calls = calls
        self._pure = pure
        self._given = search
        self._library: Callable[..., Node | None] | None = None
        self._search: Callable[..., Node | None] | None = None

    def __enter__(self) -> CheckedSearches:
        from simulatte.intralogistics import travel

        library = travel.standard_target
        self._library, self._search = library, self._given or library
        for name, module in sorted(sys.modules.items()):
            if (name == "simulatte" or name.startswith("simulatte.")) and getattr(module, "standard_target", None) is (
                library
            ):
                module.standard_target = self  # type: ignore[attr-defined]
                self.bindings.append(name)
        return self

    def __exit__(self, *exc_info: object) -> None:
        for name in self.bindings:
            sys.modules[name].standard_target = self._library  # type: ignore[attr-defined]

    def __call__(self, host: MissionExecutor, agv: AGV, **options: Any) -> Node | None:
        assert self._search is not None, "use CheckedSearches as a context manager"
        fleet = host.fleet
        search = self._search
        self.searches += 1
        self.by_purpose[options.get("purpose", "step_aside")] += 1
        calls = self._calls
        start = 0 if calls is None else len(calls)
        before = controller_state(fleet) if self._pure else None
        costs: list[object] = []
        answer = _outcome(lambda: self._observed(fleet, costs, lambda: search(host, agv, **options)))
        middle = 0 if calls is None else len(calls)
        if self._pure:
            self._compare_state(before, fleet, "the search under test", agv, options)
        expected = _outcome(lambda: oracle_standard_target(fleet, agv, **options))
        if self._pure:
            self._compare_state(before, fleet, "the oracle", agv, options)
        if not all(orders(cost) for cost in costs):
            self.unordered += 1
        if calls is not None:
            ranked, oracle = Counter(map(_hashable, calls[start:middle])), Counter(map(_hashable, calls[middle:]))
            self.observed["ranked"] += middle - start
            self.observed["oracle"] += len(calls) - middle
            if not ranked <= oracle:
                self._fail(agv, options, f"calls the oracle does not make: {sorted(map(str, ranked - oracle))[:5]}")
        problem = self._difference(answer, expected)
        if problem is not None:
            self._fail(agv, options, problem)
        kind, value = answer
        if kind == "raised":
            self.raised += 1
            raise value
        if value is None:
            self.none += 1
        return value

    @staticmethod
    def _observed(fleet: Fleet, costs: list[object], call: Callable[[], Node | None]) -> Node | None:
        """Run `call` with the router's ``route`` shadowed on the instance (its type unchanged) by one that keeps the
        cost of each route it returns in `costs`."""
        router = fleet.router
        had = "route" in vars(router)
        inner = router.route

        def route(request: RouteRequest, view: Any) -> Route | None:
            found = inner(request, view)
            if found is not None:
                costs.append(found.cost)
            return found

        router.route = route  # type: ignore[method-assign]
        try:
            return call()
        finally:
            if had:
                router.route = inner  # type: ignore[method-assign]
            else:
                del router.route

    @staticmethod
    def _difference(answer: tuple[str, Any], expected: tuple[str, Any]) -> str | None:
        (kind, got), (expected_kind, want) = answer, expected
        if kind != expected_kind:
            return f"the search {_describe_outcome(answer)}, the oracle {_describe_outcome(expected)}"
        if kind == "raised":
            if type(got) is not type(want):
                return f"the search {_describe_outcome(answer)}, the oracle {_describe_outcome(expected)}"
            return None
        if got is not want:
            return f"the search {_describe_outcome(answer)}, the oracle {_describe_outcome(expected)}"
        return None

    def _compare_state(self, before: Any, fleet: Fleet, who: str, agv: AGV, options: dict[str, Any]) -> None:
        if controller_state(fleet) != before:
            self._fail(agv, options, f"{who} changed the state of the controller or of an entity")

    def _fail(self, agv: AGV, options: dict[str, Any], problem: str) -> None:
        now = float(agv.env.now)
        node = agv.current_node
        where = None if node is None else node.id
        message = f"standard search for {agv.id} at {where}, t={now}, {options}: {problem}"
        self.differences.append(message)
        raise SearchMismatch(message)


def _hashable(call: Any) -> Any:
    return call if isinstance(call, (str, tuple, int, float)) else repr(call)


# --- random worlds with every search checked -----------------------------------------------------------------------

IDLE_VARIANTS = (*VARIANTS, "checked_routes")
"""The conditions `checked_idle_worlds` can impose from outside the draw: those of the route checks
(``route_oracle.VARIANTS``) and ``checked_routes``, every router wrapped in a
:class:`~tests.intralogistics.route_oracle.CheckingRouter` (a router that is not of a built-in type, whose routes the
search checks in pass 1, and each of which is compared with the route oracle). ``wrapped_view`` and ``equal_origin``
wrap the routers too, as the route checks do."""


class LoadSensitivePlain(random_worlds.Plain):
    """A profile without limits whose travel time depends on the load and on the battery level, for the ``plain``
    variant (the drawn ``Plain`` ignores both): a share of the speed is lost to the load and to a low battery. The
    same profile as the ``plain`` variant of ``route_oracle.py``."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        speed = self.speed if speed_limit is None else min(self.speed, speed_limit)
        return distance / (speed * (1.0 - 0.01 * load_weight) * (0.5 + 0.5 * max(battery_level, 0.0)))


@dataclass(frozen=True)
class CheckedIdleRun:
    """A run of `checked_idle_worlds`: the world as run (variants imposed), its controller and router, the counts of
    its :class:`CheckedSearches` (``observed`` only with `calls`) and the record."""

    spec: WorldSpec
    controller: str
    router: str
    searches: int
    none: int
    unordered: int
    raised: int
    by_purpose: dict[str, int]
    observed: dict[str, int]
    record: RunRecord


def checked_idle_worlds(
    seeds: Iterable[int],
    *,
    variants: Iterable[str] = (),
    routers: Iterable[str] = random_worlds.ROUTERS,
    controllers: Iterable[str] = ("reservation",),
    calls: list[Any] | None = None,
    pure: bool = False,
    search: Callable[..., Node | None] | None = None,
) -> Iterator[CheckedIdleRun]:
    """Run the random world of each seed under each controller and router with every call of the standard search
    checked by a :class:`CheckedSearches`, and the `variants` (names of :data:`IDLE_VARIANTS`) imposed. Each run is one
    :func:`~tests.intralogistics.random_worlds.run_world`; the routers are built, and the search wrapped, from outside,
    by replacing ``make_router`` of ``random_worlds`` and the bindings of the search for the length of the run, so that
    no draw, record or fingerprint changes. Without a router variant the routers are of the built-in types exactly. A
    difference raises ``AssertionError`` after the run in which it happened (the first one stops the run). `calls`,
    `pure` and `search` are passed to the wrapper."""
    variants = tuple(variants)
    unknown = set(variants) - set(IDLE_VARIANTS)
    if unknown:
        raise ValueError(f"unknown variants {sorted(unknown)}")
    controllers, routers = tuple(controllers), tuple(routers)
    for seed in seeds:
        spec = impose(random_worlds.world_spec(seed), variants)
        for controller in controllers:
            for router in routers:
                yield _checked_idle_run(spec, controller, router, variants, calls, pure, search)


def _checked_idle_run(
    spec: WorldSpec,
    controller: str,
    router: str,
    variants: tuple[str, ...],
    calls: list[Any] | None,
    pure: bool,
    search: Callable[..., Node | None] | None,
) -> CheckedIdleRun:
    from simulatte.intralogistics import CongestionAwareRouter, FastestRouter, ShortestDistanceRouter

    shared: list[Any] = []
    wrapped = bool({"checked_routes", "wrapped_view", "equal_origin"} & set(variants))

    def builtin() -> Any:
        if "weighted" in variants and router == "congestion":
            return CongestionAwareRouter(base=ShortestDistanceRouter(), wait_weight=WEIGHTED_WAIT_WEIGHT)
        if "astar" in variants and router != "fastest":
            astar = ShortestDistanceRouter("astar")
            return astar if router == "shortest" else CongestionAwareRouter(base=astar)
        return {"shortest": ShortestDistanceRouter, "fastest": FastestRouter, "congestion": CongestionAwareRouter}[
            router
        ]()

    def make_router(name: str) -> Any:
        if "shared" in variants:
            if not shared:
                shared.append(builtin())
            inner = shared[0]
        else:
            inner = builtin()
        if not wrapped:
            return inner
        return CheckingRouter(inner, wrap_view="wrapped_view" in variants, equal_origin="equal_origin" in variants)

    original_router, original_plain = random_worlds.make_router, random_worlds.Plain
    random_worlds.make_router = make_router
    if "plain" in variants:
        random_worlds.Plain = LoadSensitivePlain  # type: ignore[misc]
    checked = CheckedSearches(search=search, calls=calls, pure=pure)
    try:
        with checked:
            record = run_world(spec, router=router, controller=controller)  # type: ignore[arg-type]
    finally:
        random_worlds.make_router, random_worlds.Plain = original_router, original_plain
    if checked.differences:
        raise AssertionError(f"seed {spec.seed}, {controller}, {router}: {checked.differences[0]}")
    return CheckedIdleRun(
        spec,
        controller,
        router,
        checked.searches,
        checked.none,
        checked.unordered,
        checked.raised,
        dict(checked.by_purpose),
        dict(checked.observed),
        record,
    )
