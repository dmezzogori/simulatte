"""Searches by length that are continued from one origin (``route_search.py``) and the routers that keep them.

Every answer is compared with the oracle of ``route_oracle.py``, the oracle's search: the same nodes by identity, the
same cost to the last bit, None in the same cases. Where the routes cannot show whether a kept search was used, the
tests count the router's states.
"""

from __future__ import annotations

import contextlib
import copy as copying
import dataclasses
import functools
import gc
import heapq
import math
import pickle
import random
import struct
import sys
import time
import weakref
from collections import Counter
from collections.abc import Callable, Iterator
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics import CongestionAwareRouter, FastestRouter, route_search, routing
from simulatte.intralogistics.agv import AGVType
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.kinematics import Kinematics
from simulatte.intralogistics.route_search import (
    DEFAULT_MAX_STATES,
    LengthSearch,
    SearchStates,
    TimedSearch,
    TurningSearch,
    index_of,
)
from simulatte.intralogistics.routing import Route, RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import Disposition, TrafficView, _FreeFlowView
from simulatte.intralogistics.traffic_view import ReservationView
from simulatte.layout import Explicit
from tests.intralogistics.random_worlds import graph_of, world_spec
from tests.intralogistics.route_oracle import CheckingRouter, _ScaledView, oracle_route, oracle_shortest_path
from tests.intralogistics.test_routing import Vehicle, cart, free_view, mesh, octagon, opposed_mesh, reservation_view
from tests.intralogistics.traffic_support import declare

WORLD_SEEDS = range(9920100, 9920300)
"""The graphs of 200 random worlds (graphs only, nothing is run)."""


def world_graph(seed: int) -> LayoutGraph:
    """The layout-built graph of the random world of `seed`, with its block length."""
    spec = world_spec(seed)
    env = Environment()
    env.layout.set_network(Explicit(graph_of(spec), block_length=spec.block_length))
    graph = env.layout.prepare().network.graph
    assert graph._layout_frozen
    return graph


def built_mesh() -> tuple[LayoutGraph, dict[str, Node]]:
    """The hand-written 5 x 5 mesh of ``test_routing`` (one-way arcs, missing arcs, longer arcs) built by a layout."""
    graph = declare(Environment(), mesh()[0]).canonical_graph()
    return graph, {node.id: node for node in graph.nodes}


def same_path(got: tuple[Node, ...] | None, want: tuple[tuple[Node, ...], float] | None) -> bool:
    """Whether `got` is the path of the oracle's answer `want`: both None, or the same node objects."""
    if want is None or got is None:
        return got is None and want is None
    return len(got) == len(want[0]) and all(a is b for a, b in zip(got, want[0], strict=True))


def copy(node: Node) -> Node:
    """A node equal to `node` that is not the same object."""
    duplicate = dataclasses.replace(node)
    assert duplicate == node and duplicate is not node
    return duplicate


def length_search(graph: LayoutGraph, origin: Node) -> LengthSearch:
    return LengthSearch(index_of(graph, origin)[0], origin)


def path_to(search: LengthSearch, graph: LayoutGraph, destination: Node) -> tuple[Node, ...] | None:
    """The path `search` answers for `destination` (its cost computed by ``graph.path_length``)."""
    found = search.reach(destination, graph.path_length)
    return None if found is None else found[0]


def sampled(seeds: range) -> list[Any]:
    """The seeds of a sweep over drawn graphs, with the check of the layout bundle on the first twenty only: it costs
    more than the sweep, and the bundles are of one family."""
    return [*seeds[:20], *(pytest.param(seed, marks=pytest.mark.unchecked_bundles) for seed in seeds[20:])]


# --- a continued search gives the path the oracle's search gives ---------------------------------------------


# A sweep over many worlds' graphs whose lines the other tests of this file cover: without coverage tracing
# (`pause_coverage`, see `tests/conftest.py`), which costs five times its time on the interpreters before 3.14.
@pytest.mark.pause_coverage
@pytest.mark.parametrize("seed", sampled(WORLD_SEEDS))
def test_a_continued_search_gives_the_oracles_path_in_any_order_of_destinations(seed: int) -> None:
    """From every origin, every node is asked in a random order (each as itself and then as an equal copy), in the
    order of increasing distance (a node outside the graph last) and of decreasing distance (the nodes without a
    route and the node outside the graph first), each twice in a row; then all of them again from the finished
    search. Every answer is the oracle's path, by identity; the destination equal to the origin is the origin."""
    graph = world_graph(seed)
    nodes = graph.nodes
    outside = Node("outside", 1e6, 1e6)
    rng = random.Random(seed)
    for origin in nodes:
        expected = {node: oracle_shortest_path(graph, origin, node) for node in nodes}
        expected[outside] = None
        assert expected[origin] == ((origin,), 0.0)
        by_distance = sorted(
            (node for node in nodes if expected[node] is not None),
            key=lambda node: expected[node][1],  # type: ignore[index]
        )
        without = [node for node in nodes if expected[node] is None]
        orders = {
            "random": rng.sample(nodes, len(nodes)),
            "increasing": [*by_distance, *without, outside],
            "decreasing": [outside, *without, *reversed(by_distance)],
        }
        for name, order in orders.items():
            search = length_search(graph, origin)
            for destination in order:
                asked = (destination, copy(destination)) if name == "random" else (destination, destination)
                for question in asked:
                    assert same_path(path_to(search, graph, question), expected[destination]), (
                        name,
                        origin,
                        destination,
                    )
            for destination in order:
                assert same_path(path_to(search, graph, destination), expected[destination]), (
                    name,
                    origin,
                    destination,
                )


# Each of these layouts is also prepared, and its bundle checked at the end, by the sweep's own item for its seed: a
# sample is enough here.
@pytest.mark.sampled_bundles(every=10)
@pytest.mark.pause_coverage
def test_the_sample_of_worlds_has_destinations_without_a_route() -> None:
    """The sweep above asks for nodes that cannot be reached (one-way arcs) in some worlds, not only outside nodes."""
    counted = 0
    for seed in WORLD_SEEDS[:40]:
        graph = world_graph(seed)
        search = length_search(graph, graph.nodes[0])
        counted += sum(path_to(search, graph, node) is None for node in graph.nodes)
    assert counted > 0


def one_way() -> tuple[LayoutGraph, dict[str, Node]]:
    """``A`` to ``B`` one way, ``B`` -- ``C`` both ways, ``D`` to ``A`` one way, built by a layout: from ``A``, ``B``
    and ``C`` have a route and ``D`` has none."""
    nodes = {name: Node(name, x, 0.0) for name, x in [("A", 0.0), ("B", 1.0), ("C", 2.0), ("D", -1.0)]}
    a, b, c, d = (nodes[name] for name in "ABCD")
    hand = LayoutGraph(nodes.values(), [Arc(a, b, bidirectional=False), Arc(b, c), Arc(d, a, bidirectional=False)])
    graph = declare(Environment(), hand).canonical_graph()
    return graph, {node.id: node for node in graph.nodes}


def test_a_destination_outside_the_graph_or_without_a_route_is_none_before_and_after_others() -> None:
    graph, n = one_way()
    outside, equal = Node("outside", 50.0, 50.0), copy(n["C"])
    search = length_search(graph, n["A"])
    assert oracle_shortest_path(graph, n["A"], n["D"]) is None
    assert path_to(search, graph, n["D"]) is None and path_to(search, graph, outside) is None
    want = oracle_shortest_path(graph, n["A"], equal)
    assert want is not None and want[0][-1] is n["C"]
    assert same_path(path_to(search, graph, equal), want)
    assert same_path(path_to(search, graph, n["B"]), oracle_shortest_path(graph, n["A"], n["B"]))
    assert path_to(search, graph, n["D"]) is None and path_to(search, graph, outside) is None
    later = length_search(graph, n["A"])
    assert same_path(path_to(later, graph, n["B"]), oracle_shortest_path(graph, n["A"], n["B"]))
    assert (
        path_to(later, graph, n["D"]) is None
        and same_path(path_to(later, graph, equal), want)
        and path_to(later, graph, outside) is None
    )


def test_a_search_from_an_equal_copy_starts_its_paths_with_the_copy_as_the_oracles_search_does() -> None:
    graph, n = built_mesh()
    origin = copy(n["N00"])
    search = length_search(graph, origin)
    for node in graph.nodes:
        want = oracle_shortest_path(graph, origin, node)
        assert same_path(path_to(search, graph, node), want)
    assert path_to(search, graph, n["N00"]) == (origin,) and path_to(search, graph, n["N00"])[0] is origin  # type: ignore[index]


def test_a_node_outside_the_graph_has_a_route_to_itself_only() -> None:
    graph, n = built_mesh()
    view, nowhere = free_view(graph), Node("nowhere", 0.0, 0.0)
    for router, agv in ((ShortestDistanceRouter(), None), (FastestRouter(), None), (FastestRouter(), driver(cart()))):
        assert ask(router, view, nowhere, copy(nowhere), agv=agv) == Route((nowhere,), 0.0)
        assert ask(router, view, nowhere, n["N00"], agv=agv) is None
        assert states_of(router) == 0


def test_a_search_is_continued_only_as_far_as_the_farthest_destination_asked() -> None:
    """Two destinations asked one after the other pop as many entries as the oracle's search for each pops, in total
    that of the farther one."""
    graph, n = built_mesh()
    origin, near, far = n["N00"], n["N11"], n["N44"]
    popped: list[str] = []

    def counting(original: Any, who: str) -> Any:
        def pop(heap: list[Any]) -> Any:
            popped.append(who)
            return original(heap)

        return pop

    search = length_search(graph, origin)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(route_search, "heappop", counting(route_search.heappop, "continued"))
        patch.setattr(heapq, "heappop", counting(heapq.heappop, "oracle"))
        path_to(search, graph, near)
        first = len(popped)
        oracle_shortest_path(graph, origin, near)
        assert popped.count("oracle") == first
        path_to(search, graph, far)
        oracle_shortest_path(graph, origin, far)
    assert 0 < first < popped.count("continued") == popped.count("oracle") - first


# --- the store of states --------------------------------------------------------------------------------


def line_graph(name: str = "G") -> LayoutGraph:
    a, b = Node(f"{name}a", 0.0, 0.0), Node(f"{name}b", 1.0, 0.0)
    return LayoutGraph([a, b], [Arc(a, b)])


def get(states: SearchStates, graph: LayoutGraph, key: Any, value: Any) -> Any:
    """The state of `key` on `graph`, `value` if there is none."""
    return states.continued(graph, key, lambda: value, lambda state: state)


def collect_until(done: Callable[[], bool]) -> bool:
    """Collect garbage until `done`, at most ten times: whether it became so. A collector that traces may take more than
    one collection to free an object and to tell its weak references."""
    for _ in range(10):
        if done():
            return True
        gc.collect()
    return done()


class TestSearchStates:
    def test_a_state_is_made_once_per_key_and_kept(self) -> None:
        states = SearchStates(4)
        graph = line_graph()
        made: list[object] = []

        def make() -> object:
            made.append(object())
            return made[-1]

        def asked(key: Any) -> object:
            return states.continued(graph, key, make, lambda state: state)

        first = asked(("k", 1))
        assert asked(("k", 1)) is first and made == [first] and len(states) == 1
        assert asked(("k", 2)) is not first and len(states) == 2

    def test_the_least_recently_used_state_is_discarded_beyond_the_bound(self) -> None:
        states = SearchStates(3)
        graph = line_graph()
        for key in "abc":
            get(states, graph, key, key)
        get(states, graph, "a", "again")  # a is now the most recently used
        get(states, graph, "d", "d")
        assert len(states) == 3
        assert get(states, graph, "b", "b made again") == "b made again"  # b went, not a
        assert get(states, graph, "a", "a made again") == "a"
        assert get(states, graph, "c", "c made again") == "c made again"  # c went when b came back

    def test_the_bound_counts_the_states_of_each_graph(self) -> None:
        states = SearchStates(2)
        one, two = line_graph("one"), line_graph("two")
        assert get(states, one, "k", "one") == "one"
        assert get(states, two, "k", "two") == "two"  # the same key on another graph is another state
        assert len(states) == 2
        for key in "lm":
            get(states, two, key, f"two {key}")
        assert len(states) == 3 and get(states, one, "k", "one again") == "one"
        assert get(states, two, "k", "two again") == "two again"

    @pytest.mark.parametrize("first", ["len", "get"])
    def test_the_states_of_a_graph_go_with_the_graph(self, first: str) -> None:
        states = SearchStates(8)
        kept, dropped = line_graph("kept"), line_graph("dropped")
        for key in "abc":
            get(states, dropped, key, key)
        get(states, kept, "a", "kept")
        assert len(states) == 4 and len(states._states) == 2
        del dropped
        assert collect_until(lambda: len(states._states) == 1)
        if first == "get":
            assert get(states, kept, "b", "b") == "b"
        assert len(states) == (2 if first == "get" else 1)
        assert get(states, kept, "a", "made again") == "kept" and len(states._states) == 1

    def test_a_store_that_is_collected_before_its_graph_leaves_the_graph_alone(self) -> None:
        graph = line_graph()
        states = SearchStates(2)
        get(states, graph, "a", "a")
        del states
        gc.collect()
        del graph
        gc.collect()  # the graph's callback finds no store

    def test_a_state_whose_request_raised_is_made_again(self) -> None:
        states = SearchStates(2)
        graph, other = line_graph(), line_graph("other")

        def refuse(state: str) -> None:
            raise ArithmeticError(state)

        get(states, graph, "a", "a")
        for asked, key, state in ((graph, "a", "a"), (graph, "never made", "new"), (other, "a", "new")):
            with pytest.raises(ArithmeticError, match=state):
                states.continued(asked, key, lambda: "new", refuse)
        assert len(states) == 0 and get(states, graph, "a", "made again") == "made again"

    def test_a_state_is_out_of_the_store_while_it_is_asked_and_goes_back_as_the_most_recently_used(self) -> None:
        states = SearchStates(2)
        graph = line_graph()

        def outer(state: str) -> str:
            assert len(states) == 0
            assert get(states, graph, "a", "inner") == "inner"
            assert get(states, graph, "b", "b") == "b"
            return state

        assert states.continued(graph, "a", lambda: "outer", outer) == "outer"  # in place of "inner", after "b"
        assert len(states) == 2
        get(states, graph, "c", "c")  # beyond the bound: "b" goes
        assert get(states, graph, "a", "made again") == "outer" and get(states, graph, "c", "made again") == "c"
        assert len(states) == 2

    def test_a_graph_collected_while_a_state_is_asked_loses_its_states(self) -> None:
        """A request's user code can run meanwhile; the state asked is kept."""
        states = SearchStates(8)
        kept, dropped = line_graph("kept"), [line_graph("dropped")]
        get(states, dropped[0], "a", "a")
        get(states, kept, "a", "kept")

        def drop(state: str) -> str:
            dropped.clear()
            assert collect_until(lambda: len(states._states) == 1)
            return state

        assert states.continued(kept, "a", lambda: "made again", drop) == "kept"
        assert len(states) == len(states._states) == 1

    def test_a_bound_of_zero_keeps_nothing(self) -> None:
        states = SearchStates(0)
        graph = line_graph()
        assert get(states, graph, "a", "a") == "a"
        assert get(states, graph, "a", "made again") == "made again" and len(states) == 0

    @pytest.mark.parametrize("bound", [-1, 1.5, True, "8"])
    def test_the_bound_is_a_non_negative_integer(self, bound: Any) -> None:
        with pytest.raises(ValueError, match="max_states must be an integer >= 0"):
            SearchStates(bound)


# --- which requests are answered from a kept state --------------------------------------------------------


def views() -> list[tuple[str, TrafficView, dict[str, Node]]]:
    """The built-in views over the layout-built mesh: free flow and an activated reservation controller."""
    graph, nodes = built_mesh()
    view, by_id = reservation_view(mesh()[0])
    return [("free", free_view(graph), nodes), ("reservation", view, by_id)]


def states_of(router: Any) -> int:
    return len(router._states)


def kept_by(router: Any) -> dict[Any, Any]:
    """The searches `router` keeps, by graph and key."""
    return {(id(graph), key): search for graph, kept in router._states._states.items() for key, search in kept.items()}


def ask(router: Any, view: TrafficView, origin: Node, destination: Node, **fields: Any) -> Route | None:
    """`router`'s answer, checked against the oracle (nodes by identity, cost by bits)."""
    return CheckingRouter(router).route(RouteRequest(origin=origin, destination=destination, **fields), view)


@pytest.mark.parametrize(("kind", "view", "n"), views(), ids=["free", "reservation"])
class TestEligibility:
    def test_requests_from_one_origin_share_one_state(self, kind: str, view: TrafficView, n: dict[str, Node]) -> None:
        router = ShortestDistanceRouter()
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=None)
        assert states_of(router) == 1
        ask(router, view, n["N44"], n["N00"], agv=None)
        assert states_of(router) == 2

    def test_a_request_with_something_to_avoid_is_searched_as_in_the_oracle(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        router = ShortestDistanceRouter()
        route = ask(router, view, n["N00"], n["N44"], agv=None, avoid=frozenset({n["N11"]}))
        assert route is not None and n["N11"] not in route.nodes and states_of(router) == 0

    def test_a_graph_written_by_hand_is_searched_as_in_the_oracle(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        graph, nodes = mesh()
        router = ShortestDistanceRouter()
        hand = free_view(graph)
        assert ask(router, hand, nodes[0], nodes[-1], agv=None) is not None
        assert states_of(router) == 0

    def test_a_view_that_is_not_built_in_is_answered_from_the_state_of_its_graph(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        """A route by length reads only ``view.graph``, whatever the view: a wrapper and a subclass of the view's own
        class share the state of the view they are made from."""

        class Wrapper:
            def __init__(self, inner: TrafficView) -> None:
                self._inner = inner

            def __getattr__(self, name: str) -> Any:
                return getattr(self._inner, name)

        subclass = type("Sub", (type(view),), {})
        derived = subclass.__new__(subclass)
        derived.__dict__.update(view.__dict__)
        router = ShortestDistanceRouter()
        for other in (Wrapper(view), derived):
            for destination in n.values():
                ask(router, other, n["N00"], destination, agv=None)  # type: ignore[arg-type]
        assert states_of(router) == 1
        ask(router, view, n["N00"], n["N44"], agv=None)
        assert states_of(router) == 1

    def test_an_origin_that_is_an_equal_copy_is_searched_as_in_the_oracle(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        """A copy's route starts with the copy, as in the oracle; it is never answered from the state of the graph's own
        node, before or after that state exists."""
        router = ShortestDistanceRouter()
        twin = copy(n["N00"])
        route = ask(router, view, twin, n["N44"], agv=None)
        assert route is not None and route.nodes[0] is twin and states_of(router) == 0
        ask(router, view, n["N00"], n["N44"], agv=None)
        route = ask(router, view, twin, n["N44"], agv=None)
        assert route is not None and route.nodes[0] is twin and states_of(router) == 1

    def test_a_destination_that_is_an_equal_copy_or_outside_the_graph(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        """The route's last node is the graph's own object; outside the graph there is no route, before and after
        other requests from the same origin (case a)."""
        router = ShortestDistanceRouter()
        outside, twin = Node("outside", 70.0, 70.0), copy(n["N34"])
        assert ask(router, view, n["N00"], outside, agv=None) is None
        route = ask(router, view, n["N00"], twin, agv=None)
        assert route is not None and route.nodes[-1] is n["N34"]
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=None)
        assert ask(router, view, n["N00"], outside, agv=None) is None
        route = ask(router, view, n["N00"], twin, agv=None)
        assert route is not None and route.nodes[-1] is n["N34"] and states_of(router) == 1

    def test_more_origins_than_the_bound(self, kind: str, view: TrafficView, n: dict[str, Node]) -> None:
        router = ShortestDistanceRouter(max_states=3)
        origins = list(n.values())[:10]
        for _ in range(2):
            for origin in origins:
                for destination in list(n.values())[::3]:
                    ask(router, view, origin, destination, agv=None)
                assert states_of(router) <= 3
        assert states_of(router) == 3

    def test_a_bound_of_zero_keeps_no_state(self, kind: str, view: TrafficView, n: dict[str, Node]) -> None:
        router = ShortestDistanceRouter(max_states=0)
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=None)
        assert states_of(router) == 0


def test_a_router_shared_by_two_fleets_on_one_graph_shares_its_states() -> None:
    graph, n = built_mesh()
    router = ShortestDistanceRouter()
    one, two = free_view(graph), free_view(graph)
    for destination in n.values():
        ask(router, one, n["N00"], destination, agv=None)
        ask(router, two, n["N00"], destination, agv=None)
    assert states_of(router) == 1


def test_a_router_shared_by_two_environments_keeps_a_state_per_graph() -> None:
    """Two environments build equal graphs of equal nodes: the states of one are never used for the other, whose routes
    are made of its own nodes."""
    (one, n1), (two, n2) = built_mesh(), built_mesh()
    router = ShortestDistanceRouter()
    for destination in n1.values():
        ask(router, free_view(one), n1["N00"], destination, agv=None)
    route = ask(router, free_view(two), n2["N00"], n2["N44"], agv=None)
    assert route is not None and all(node is n2[node.id] for node in route.nodes)
    assert states_of(router) == 2


def test_the_default_bound() -> None:
    assert DEFAULT_MAX_STATES >= 512
    assert ShortestDistanceRouter()._states.max_states == DEFAULT_MAX_STATES
    assert FastestRouter()._states.max_states == DEFAULT_MAX_STATES


@pytest.mark.parametrize("router", [ShortestDistanceRouter, FastestRouter])
def test_a_bound_that_is_not_a_non_negative_integer_is_refused(router: Any) -> None:
    with pytest.raises(ValueError, match="max_states must be an integer >= 0"):
        router(max_states=-1)


def test_a_subclass_that_does_not_call_the_constructor_searches_as_in_the_oracle() -> None:
    """A user's subclass with its own constructor still routes; it keeps no state."""

    class Own(ShortestDistanceRouter):
        def __init__(self) -> None:
            pass

    class Faster(FastestRouter):
        def __init__(self) -> None:
            pass

    graph, n = built_mesh()
    view = free_view(graph)
    for router in (Own(), Faster()):
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=None)
        assert router._states is None


class TestFastestRouterByLength:
    def test_requests_without_an_agv_continue_the_routers_own_state(self) -> None:
        graph, n = built_mesh()
        view = free_view(graph)
        router = FastestRouter()
        for destination in [n["N44"], n["N12"], copy(n["N30"]), Node("outside", 9.0, 9.0), n["N03"], n["N44"]]:
            ask(router, view, n["N00"], destination, agv=None)
        assert states_of(router) == 1
        ask(router, view, n["N00"], n["N00"], agv=None)
        assert states_of(router) == 1

    def test_the_same_node_with_something_to_avoid(self) -> None:
        """Routed by length with `avoid` ignored, as in the oracle; not from a state."""
        graph, n = built_mesh()
        view = free_view(graph)
        router = FastestRouter()
        agv = Vehicle("V", cart(), SimpleNamespace(level=1.0, capacity=1.0), None)
        for who in (None, agv):
            route = ask(router, view, n["N22"], n["N22"], agv=who, avoid=frozenset({n["N22"]}))
            assert route == Route((n["N22"],), 0.0) and route.nodes[0] is n["N22"]  # type: ignore[union-attr]
        assert states_of(router) == 0
        route = ask(router, view, n["N22"], n["N22"], agv=agv)  # a request with an AGV makes no state by length
        assert route == Route((n["N22"],), 0.0) and states_of(router) == 0

    def test_two_fastest_routers_keep_states_of_their_own(self) -> None:
        graph, n = built_mesh()
        view = free_view(graph)
        one, two = FastestRouter(), FastestRouter(max_states=0)
        for destination in n.values():
            ask(one, view, n["N00"], destination, agv=None)
            ask(two, view, n["N00"], destination, agv=None)
        assert states_of(one) == 1 and states_of(two) == 0


class TestCongestionAwareOverShortestDistance:
    def agv(self) -> Any:
        return Vehicle("V", cart(), SimpleNamespace(level=1.0, capacity=1.0), None)

    def test_a_request_with_a_penalty_creates_no_state(self) -> None:
        graph, n = built_mesh()
        view = free_view(graph)
        router = CongestionAwareRouter(base=ShortestDistanceRouter(), wait_weight=2.5)
        agv = self.agv()
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=agv)
        assert states_of(router.base) == 0

    @pytest.mark.parametrize("weightless", ["no agv", "wait_weight 0"])
    def test_a_request_without_a_penalty_is_answered_by_the_base_from_a_state(self, weightless: str) -> None:
        graph, n = built_mesh()
        view = free_view(graph)
        router = CongestionAwareRouter(
            base=ShortestDistanceRouter(), wait_weight=0.0 if weightless == "wait_weight 0" else 1.0
        )
        agv = None if weightless == "no agv" else self.agv()
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=agv)
        assert states_of(router.base) == 1

    def test_requests_with_and_without_a_penalty_mixed(self) -> None:
        graph, n = built_mesh()
        view = free_view(graph)
        router = CongestionAwareRouter(base=ShortestDistanceRouter(), wait_weight=1.0)
        agv = self.agv()
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=None)
            ask(router, view, n["N00"], destination, agv=agv)
        assert states_of(router.base) == 1


class LongerInto(LayoutGraph):
    """A graph whose ``length`` adds 2.5 to every arc that enters a node of the third column."""

    def length(self, source: Node, target: Node) -> float:
        return super().length(source, target) + (2.5 if target.id.startswith("N2") else 0.0)


class FewerNeighbors(LayoutGraph):
    """A graph whose ``neighbors`` leaves out every node of the second row."""

    def neighbors(self, node: Node) -> list[Node]:
        return [neighbor for neighbor in super().neighbors(node) if not neighbor.id.endswith("1")]


def sealed(cls: type[LayoutGraph]) -> tuple[LayoutGraph, dict[str, Node]]:
    """The layout-built mesh sealed again as `cls` with ``_from_layout``: read-only, not exactly a ``LayoutGraph``."""
    graph, n = built_mesh()
    arcs = [arc for node in graph.nodes for _, arc in graph.outgoing(node)]
    subclassed = cls._from_layout(graph.nodes, arcs)
    assert subclassed._layout_frozen and type(subclassed) is cls
    return subclassed, n


ROUTERS_BY_LENGTH = [ShortestDistanceRouter, FastestRouter]


@pytest.mark.parametrize("cls", [LongerInto, FewerNeighbors])
@pytest.mark.parametrize("router_type", ROUTERS_BY_LENGTH)
def test_a_subclass_of_the_layout_graph_creates_no_state(cls: type[LayoutGraph], router_type: Any) -> None:
    graph, n = sealed(cls)
    view = free_view(graph)
    router = router_type()
    for origin in n.values():
        for destination in n.values():
            router.route(RouteRequest(None, origin, destination), view)
    assert states_of(router) == 0


@pytest.mark.parametrize("cls", [LongerInto, FewerNeighbors])
@pytest.mark.parametrize("router_type", ROUTERS_BY_LENGTH)
def test_a_subclass_of_the_layout_graph_gives_the_oracles_routes(cls: type[LayoutGraph], router_type: Any) -> None:
    graph, n = sealed(cls)
    view = free_view(graph)
    router = router_type()
    for origin in n.values():
        for destination in n.values():
            ask(router, view, origin, destination, agv=None)


class Recording(LayoutGraph):
    """A graph that records the nodes whose ``neighbors`` it is asked."""

    asked: list[Node]

    def neighbors(self, node: Node) -> list[Node]:
        self.asked.append(node)
        return super().neighbors(node)


@pytest.mark.parametrize("kind", [None, "limits", "turn_time"])
def test_a_request_reads_a_graph_that_no_layout_built_only_as_far_as_it_searches(kind: str | None) -> None:
    """On a line of 30 nodes each request asks for the neighbours of the nodes before its destination, once each, and
    of no node beyond: a near request does not pay for the size of the network."""
    line = [Node(f"N{i:02}", float(i), 0.0) for i in range(30)]
    graph = Recording(line, [Arc(u, v) for u, v in zip(line, line[1:])])
    agv = None if kind is None else driver(kind_type(kind), heading=0.0)
    for distance in (3, 7, 3):
        graph.asked = []
        route = FastestRouter().route(RouteRequest(agv, line[0], line[distance]), free_view(graph))
        assert route is not None and route.nodes == tuple(line[: distance + 1])
        assert graph.asked == line[:distance]


# --- the conditions on the graph and the origin, directly ----------------------------------------------------------


def test_a_search_may_be_kept_from_the_own_nodes_of_a_graph_a_layout_built() -> None:
    graph, n = built_mesh()
    index, kept = index_of(graph, n["N00"])
    assert kept and index.nodes == list(graph.nodes)
    assert index_of(graph, n["N44"]) == (index, True)  # one index for every origin
    assert index_of(graph, copy(n["N00"])) == (index, False)
    outside = Node("outside", 9.0, 9.0)
    alone, kept = index_of(graph, outside)
    assert not kept and alone.nodes == [outside]
    hand, nodes = mesh()
    first, kept = index_of(hand, nodes[0])
    assert not kept and index_of(hand, nodes[0])[0] is not first
    subclassed, m = sealed(LongerInto)
    assert not index_of(subclassed, m["N00"])[1]
    reservation, _ = reservation_view(mesh()[0])
    assert type(reservation) is ReservationView
    resolved = reservation.graph
    origin = next(node for node in resolved.nodes if node.id == "N00")
    assert index_of(resolved, origin)[1]


@pytest.mark.unchecked_bundles  # the fixture that checks every layout bundle keeps each prepared layout, and its graph
def test_a_graph_is_freed_with_what_the_searches_keep_of_it() -> None:
    """Neither the index of a graph nor a kept search holds the graph: once nothing else does it is freed, and with it
    its index and the searches the routers kept."""
    routers = (ShortestDistanceRouter(), FastestRouter())
    graph, n = built_mesh()
    for agv in (None, *(driver(kind_type(kind), heading=0.0) for kind in KINDS)):
        for router in routers:
            ask(router, free_view(graph), n["N00"], n["N44"], agv=agv)
    assert [states_of(router) for router in routers] == [1, 1 + len(KINDS)]
    held = [weakref.ref(graph), weakref.ref(n["N22"])]
    held += [weakref.ref(search._best) for router in routers for search in kept_by(router).values()]
    del graph, n
    assert collect_until(lambda: all(ref() is None for ref in held))
    assert collect_until(lambda: all(not router._states._states for router in routers))


# --- what can be raised inside a continued search -------------------------------------------------------------


class Interrupt(BaseException):
    """Stands for what can interrupt a search by length that calls no user code: ``KeyboardInterrupt``,
    ``MemoryError``."""


def interrupting(after: int) -> Any:
    """A ``heappop`` that raises :class:`Interrupt` at its `after`-th call."""
    calls = [0]
    original = route_search.heappop

    def pop(heap: list[Any]) -> Any:
        calls[0] += 1
        if calls[0] == after:
            raise Interrupt
        return original(heap)

    return pop


@pytest.mark.parametrize("after", [1, 2, 7])
def test_a_state_whose_continuation_raised_is_discarded(after: int) -> None:
    """A state interrupted part-way through a continuation is half relaxed; it is discarded before the exception leaves
    the router, and the next request searches from the start and answers as in the oracle."""
    graph, n = built_mesh()
    view = free_view(graph)
    router = ShortestDistanceRouter()
    ask(router, view, n["N00"], n["N01"], agv=None)
    ask(router, view, n["N44"], n["N43"], agv=None)
    assert states_of(router) == 2
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(route_search, "heappop", interrupting(after))
        with pytest.raises(Interrupt):
            router.route(RouteRequest(None, n["N00"], n["N40"]), view)
    assert states_of(router) == 1
    for destination in n.values():
        ask(router, view, n["N00"], destination, agv=None)
    assert states_of(router) == 2
    fresh = FastestRouter()
    with pytest.MonkeyPatch.context() as patch:  # a state made by the interrupted request goes too
        patch.setattr(route_search, "heappop", interrupting(after))
        with pytest.raises(Interrupt):
            fresh.route(RouteRequest(None, n["N10"], n["N40"]), view)
    assert states_of(fresh) == 0


def test_a_fastest_routers_state_whose_continuation_raised_is_discarded() -> None:
    graph, n = built_mesh()
    view = free_view(graph)
    router = FastestRouter()
    ask(router, view, n["N00"], n["N01"], agv=None)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(route_search, "heappop", interrupting(3))
        with pytest.raises(Interrupt):
            router.route(RouteRequest(None, n["N00"], n["N40"]), view)
    assert states_of(router) == 0
    assert oracle_route(router, RouteRequest(None, n["N00"], n["N40"]), view) == ask(
        router, view, n["N00"], n["N40"], agv=None
    )


def test_a_route_is_a_new_object_at_each_request() -> None:
    graph, n = built_mesh()
    view = free_view(graph)
    router = ShortestDistanceRouter()
    first = ask(router, view, n["N00"], n["N44"], agv=None)
    second = ask(router, view, n["N00"], n["N44"], agv=None)
    assert first == second and first is not second
    assert first is not None and math.isfinite(first.cost)


# --- a router is pickled and copied as one with the same settings and no kept state -------------------------------


def used_routers() -> list[Any]:
    return [
        ShortestDistanceRouter(),
        ShortestDistanceRouter(max_states=7),
        FastestRouter(max_states=5),
        CongestionAwareRouter(base=ShortestDistanceRouter(max_states=3), wait_weight=0.0),
        CongestionAwareRouter(),
    ]


def stores(router: Any) -> list[SearchStates]:
    """The stores of `router`, and of its base for a congestion-aware one."""
    return [router.base._states] if isinstance(router, CongestionAwareRouter) else [router._states]


def answer_all(router: Any, view: TrafficView, n: dict[str, Node]) -> None:
    """Every pair of nodes, without an AGV, checked against the oracle: the graph's own node objects, cost by bits."""
    for origin in n.values():
        for destination in n.values():
            route = ask(router, view, origin, destination, agv=None)
            assert route is None or all(node is n[node.id] for node in route.nodes)


@pytest.mark.parametrize("how", ["pickle", "deepcopy"])
@pytest.mark.parametrize("used", [False, True], ids=["unused", "used"])
def test_a_pickled_or_deep_copied_router_has_its_settings_and_no_state(how: str, used: bool) -> None:
    graph, n = built_mesh()
    view = free_view(graph)
    for router in used_routers():
        if used:
            answer_all(router, view, n)
            assert [len(store) for store in stores(router)] == [
                min(len(n), store.max_states) for store in stores(router)
            ]
        clone = pickle.loads(pickle.dumps(router)) if how == "pickle" else copying.deepcopy(router)
        assert type(clone) is type(router)
        for original, copied in zip(stores(router), stores(clone), strict=True):
            assert copied is not original and copied.max_states == original.max_states and len(copied) == 0
        if isinstance(router, CongestionAwareRouter):
            assert (clone.wait_weight, clone.horizon, type(clone.base)) == (
                router.wait_weight,
                router.horizon,
                type(router.base),
            )
        answer_all(clone, view, n)
        other, m = built_mesh()  # another environment's graph of equal nodes
        answer_all(clone, free_view(other), m)


def test_a_shallow_copy_of_a_router_shares_its_states() -> None:
    """``copy.copy`` copies the router, not the store: the copy uses the states the original kept, which is exact as a
    router shared by two fleets is (the keys carry everything a route depends on)."""
    graph, n = built_mesh()
    view = free_view(graph)
    router = ShortestDistanceRouter()
    answer_all(router, view, n)
    clone = copying.copy(router)
    assert clone._states is router._states and len(router._states) == len(n)
    answer_all(clone, view, n)
    assert len(router._states) == len(n)


def build_with_router(env: Environment, router: Any) -> Any:
    from simulatte.intralogistics.builders import build_simple_system

    return build_simple_system(env, router=router)


def extract_one(system: Any) -> int:
    return 1


def test_a_parallel_runner_takes_a_builder_that_carries_a_used_router() -> None:
    """The builder of a parallel ``Runner`` is pickled into the workers, the router with it."""
    from simulatte.runner import Runner

    router = ShortestDistanceRouter()
    graph, n = built_mesh()
    answer_all(router, free_view(graph), n)  # it has states now
    runner = Runner(
        builder=functools.partial(build_with_router, router=router),
        seeds=[1, 2],
        parallel=True,
        progress=False,
        extract_fn=extract_one,
        n_jobs=2,
    )
    assert runner.run(until=50.0) == [1, 1]


def test_the_bound_of_a_store_is_fixed_at_construction() -> None:
    states = SearchStates(2)
    with pytest.raises(AttributeError):
        states.max_states = 1  # type: ignore[misc]
    assert states.max_states == 2


# --- the cost of a route kept from a search is that of the whole path, as in the oracle -------------------------------


def test_the_cost_is_the_fsum_of_the_path_not_the_cost_the_search_accumulated() -> None:
    """Arcs of 0.1, 0.2 and 0.3 m: the search accumulates 0.6000000000000001, the route's cost is the ``fsum``, 0.6,
    asked first and after nearer destinations from the same origin."""
    nodes = {name: Node(name, x, 0.0) for name, x in [("A", 0.0), ("B", 0.05), ("C", 0.1), ("D", 0.15)]}
    a, b, c, d = (nodes[name] for name in "ABCD")
    hand = LayoutGraph(nodes.values(), [Arc(a, b, length=0.1), Arc(b, c, length=0.2), Arc(c, d, length=0.3)])
    graph = declare(Environment(), hand).canonical_graph()
    n = {node.id: node for node in graph.nodes}
    view = free_view(graph)
    assert 0.1 + 0.2 + 0.3 != math.fsum([0.1, 0.2, 0.3])
    for order in (["D"], ["B", "C", "D"]):
        for router in (ShortestDistanceRouter(), FastestRouter()):
            for name in order:
                route = ask(router, view, n["A"], n[name], agv=None)
            assert route is not None and struct.pack("d", route.cost) == struct.pack("d", 0.6)
            assert states_of(router) == 1


# --- an interruption in the middle of an expansion -----------------------------------------------------------------


def interrupting_push(after: int) -> Any:
    """A ``heappush`` that raises :class:`Interrupt` at its `after`-th call."""
    calls = [0]
    original = route_search.heappush

    def push(heap: list[Any], item: Any) -> None:
        calls[0] += 1
        if calls[0] == after:
            raise Interrupt
        original(heap, item)

    return push


@pytest.mark.parametrize("after", [1, 2, 3, 5, 11])
def test_a_state_interrupted_inside_an_expansion_is_discarded(after: int) -> None:
    """An interruption at ``heappush`` leaves a node with a best cost and no entry in the heap: kept, the state would
    never pop it. The next requests from that origin answer as the oracle does."""
    graph, n = built_mesh()
    view = free_view(graph)
    router = ShortestDistanceRouter()
    ask(router, view, n["N00"], n["N01"], agv=None)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(route_search, "heappush", interrupting_push(after))
        with pytest.raises(Interrupt):
            router.route(RouteRequest(None, n["N00"], n["N44"]), view)
    left = states_of(router)
    answer_all(router, view, n)  # the routes first: they are what a kept half-relaxed state would get wrong
    assert left == 0


# === the searches by time of the fastest router ======================================================================

TIMED_WORLD_SEEDS = range(9920300, 9920500)
"""The graphs of 200 more random worlds, for the searches by time (graphs only, nothing is run)."""


class Log:
    """The calls of the user's callables of one vehicle type, as ``(name, arguments)`` in the order they were made."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []


class LimitedProfile:
    """A profile with the limits ``fn(load_weight, battery_level)``, by default slower with a load."""

    def __init__(self, log: Log | None = None, fn: Any = None) -> None:
        self.log = log or Log()
        self.fn = fn or (lambda load, level: Kinematics(1.3 - 0.02 * load, 0.6, 0.7))

    def limits(self, load_weight: float, battery_level: float) -> Kinematics:
        self.log.calls.append(("limits", (load_weight, battery_level)))
        return self.fn(load_weight, battery_level)


class TimedProfile:
    """A profile without limits whose travel time depends on the load, the battery level and the speed limit; for a
    length in `refuse` it returns NaN."""

    def __init__(self, log: Log | None = None, refuse: frozenset[float] = frozenset()) -> None:
        self.log = log or Log()
        self.refuse = refuse

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        self.log.calls.append(("travel_time", (distance, load_weight, battery_level, speed_limit)))
        if distance in self.refuse:
            return math.nan
        speed = 1.2 if speed_limit is None else min(1.2, speed_limit)
        return distance / (speed * (1.0 - 0.01 * load_weight) * (0.5 + 0.5 * battery_level))


class Turning:
    """The callable `name` of a vehicle type (``turn_time`` or ``corner_speed``): ``fn(angle)``, its calls recorded."""

    def __init__(self, name: str, fn: Any, log: Log) -> None:
        self.name, self.fn, self.log = name, fn, log

    def __call__(self, angle: float) -> float:
        self.log.calls.append((self.name, (angle,)))
        return self.fn(angle)


def pause(angle: float) -> float:
    """A turn time: 2 s for a sharp turn, a little for any other."""
    return 2.0 if angle > 1.0 else 0.3 * angle


def cornering(angle: float) -> float:
    """A corner speed: 0.4 m/s through a turn of more than half a radian, no cap below."""
    return 0.4 if angle > 0.5 else math.inf


KINDS = ("limits", "turn_time", "corner_speed", "both", "plain", "plain_turning")
"""Vehicle types: limits without a turning model, with ``turn_time``, with ``corner_speed``, with both; no limits
without and with ``turn_time``."""


def kind_type(
    kind: str, log: Log | None = None, *, profile: Any = None, turn_time: Any = pause, corner_speed: Any = cornering
) -> AGVType:
    """A vehicle type of `kind` whose callables record their calls in `log`; `profile` replaces the default one."""
    log = log or Log()
    if profile is None:
        profile = TimedProfile(log) if kind.startswith("plain") else LimitedProfile(log)
    turns = kind in ("turn_time", "both", "plain_turning")
    corners = kind in ("corner_speed", "both")
    return AGVType(
        name=kind,
        speed_profile=profile,
        battery_capacity=1.0,
        turn_time=Turning("turn_time", turn_time, log) if turns else None,
        corner_speed=Turning("corner_speed", corner_speed, log) if corners else None,
    )


def driver(agv_type: AGVType, *, heading: float | None = None, level: float = 1.0, name: str = "V") -> Any:
    return Vehicle(name, agv_type, SimpleNamespace(level=level, capacity=1.0), heading)


def same_route(got: Route | None, want: Route | None) -> bool:
    """Both None, or the same node objects and the same cost to the last bit."""
    if got is None or want is None:
        return got is None and want is None
    nodes = len(got.nodes) == len(want.nodes) and all(a is b for a, b in zip(got.nodes, want.nodes, strict=True))
    return nodes and struct.pack("d", got.cost) == struct.pack("d", want.cost)


def entering(graph: LayoutGraph, origin: Node, rng: random.Random) -> float | None:
    """A heading drawn for a vehicle at `origin`: unknown, east, any, or that of an arc into the origin."""
    choices: list[float | None] = [None, 0.0, rng.uniform(-math.pi, math.pi)]
    into = [node for node in graph.nodes if any(target == origin for target, _ in graph.outgoing(node))]
    if into:
        choices.append(routing.arc_direction(rng.choice(into), origin))
    return rng.choice(choices)


def interleaved(lists: list[list[Any]]) -> list[Any]:
    """The items of `lists` taken one from each in turn."""
    out = []
    for i in range(max(map(len, lists), default=0)):
        out.extend(items[i] for items in lists if i < len(items))
    return out


ORACLE = FastestRouter()  # read by the oracle for its type only


def expect(agv: Any, origin: Node, destination: Node, view: TrafficView, load: float = 0.0) -> Route | None:
    return oracle_route(ORACLE, RouteRequest(agv, origin, destination, load_weight=load), view)


def by_cost(expected: dict[Node, Route | None], nodes: list[Node]) -> tuple[list[Node], list[Node]]:
    """The nodes with a route by increasing cost of the oracle's route, and those without."""
    reached = sorted((node for node in nodes if expected[node] is not None), key=lambda node: expected[node].cost)  # type: ignore[union-attr]
    return reached, [node for node in nodes if expected[node] is None]


# --- a continued search by time gives the route the oracle's search gives ---------------------------------------


# A sweep over many worlds' graphs whose lines the other tests of this file cover: without coverage tracing
# (`pause_coverage`, see `tests/conftest.py`), which costs five times its time on the interpreters before 3.14.
@pytest.mark.pause_coverage
@pytest.mark.parametrize("seed", sampled(TIMED_WORLD_SEEDS))
def test_a_continued_search_by_time_gives_the_oracles_route_in_any_order(seed: int) -> None:
    """Six vehicle types (:data:`KINDS`), each from three origins with a heading, a load and a battery level drawn.
    Every node and a node outside the graph are asked of one router per order, the requests of all eighteen
    interleaved: in a random order (each destination as itself and then as an equal copy), in increasing and in
    decreasing order of the oracle's cost (the nodes without a route and the outside node last, first), each twice in
    a row; then all of them again. Every answer is the oracle's, nodes by identity and cost by bits, and the router
    keeps one state per vehicle type and origin."""
    graph = world_graph(seed)
    view = free_view(graph)
    nodes = graph.nodes
    outside = Node("outside", 1e6, 1e6)
    rng = random.Random(seed)
    asked = []
    for kind in KINDS:
        agv_type = kind_type(kind)
        for origin in rng.sample(nodes, min(3, len(nodes))):
            agv = driver(agv_type, heading=entering(graph, origin, rng), level=rng.choice([1.0, 0.55]))
            load = rng.choice([0.0, 4.0])
            expected = {node: expect(agv, origin, node, view, load) for node in [*nodes, outside]}
            asked.append((agv, origin, load, expected))
    increasing, decreasing = [], []
    for i, (_, _, _, expected) in enumerate(asked):
        reached, without = by_cost(expected, nodes)
        increasing.append([(i, node) for node in [*reached, *without, outside]])
        decreasing.append([(i, node) for node in [outside, *without, *reversed(reached)]])
    orders = {
        "random": rng.sample(
            [(i, node) for i in range(len(asked)) for node in [*nodes, outside]], len(asked) * (len(nodes) + 1)
        ),
        "increasing": interleaved(increasing),
        "decreasing": interleaved(decreasing),
    }
    for name, order in orders.items():
        router = FastestRouter()
        for i, destination in order:
            agv, origin, load, expected = asked[i]
            twice = (
                (destination, copy(destination))
                if name == "random" and destination is not outside
                else (destination,) * 2
            )
            for question in twice:
                route = router.route(RouteRequest(agv, origin, question, load_weight=load), view)
                assert same_route(route, expected[destination]), (name, agv.agv_type.name, origin, destination)
        for agv, origin, load, expected in asked:
            for destination, want in expected.items():
                assert same_route(router.route(RouteRequest(agv, origin, destination, load_weight=load), view), want)
        assert states_of(router) == len(asked)


# Each of these layouts is also prepared, and its bundle checked at the end, by the sweep's own item for its seed: a
# sample is enough here.
@pytest.mark.sampled_bundles(every=10)
@pytest.mark.pause_coverage
def test_the_sample_of_worlds_has_turns_and_destinations_without_a_route() -> None:
    """The sweep above meets routes that turn and nodes without a route in its first 20 worlds."""
    turned = unreachable = 0
    for seed in TIMED_WORLD_SEEDS[:20]:
        graph = world_graph(seed)
        log = Log()
        agv = driver(kind_type("both", log), heading=0.0)
        for node in graph.nodes:
            unreachable += expect(agv, graph.nodes[0], node, free_view(graph)) is None
        turned += sum(name == "turn_time" and args[0] > 0.0 for name, args in log.calls)
    assert turned > 0 and unreachable > 0


def built_octagon() -> tuple[LayoutGraph, dict[str, Node]]:
    """The octagon of ``test_routing`` built by a layout: a ring of eight gentle turns through ``A``, and ``X``, ``A``,
    ``Y`` at a sharp angle."""
    graph = declare(Environment(), octagon()[0]).canonical_graph()
    return graph, {node.id: node for node in graph.nodes}


@pytest.mark.parametrize(
    "order", [("V3", "A", "Y", "V7"), ("Y", "V3", "A", "V7"), ("V7", "Y", "V1"), ("Y",)], ids=lambda o: "-".join(o)
)
@pytest.mark.parametrize("kind", ["plain_turning", "both"])
@pytest.mark.parametrize("heading", [0.0, math.pi / 2], ids=["east", "north"])
def test_a_walk_cut_to_a_simple_path_is_answered_as_in_the_oracle_before_and_after_other_destinations(
    heading: float, kind: str, order: tuple[str, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    """From ``X`` the search walks round the octagon to reach ``Y``, since the sharp turn at ``A`` costs more than the
    ring; the route is the walk cut where it returns to ``A``, re-costed. Destinations on the ring are asked before and
    after ``Y`` (``V7`` is popped before ``Y``, ``V1`` and ``V3`` long before), every one twice; each answer is the
    oracle's, and all come from one state. Heading east at ``X`` the first turn is free; heading north it costs the
    sharp turn's time, which the re-costed cut walk pays too."""
    graph, n = built_octagon()
    view = free_view(graph)
    walks: list[tuple[Node, ...]] = []
    cut = route_search._without_loops

    def spy(path: Any) -> tuple[Node, ...]:
        walks.append(tuple(path))
        return cut(path)

    monkeypatch.setattr(route_search, "_without_loops", spy)
    agv = driver(kind_type(kind, turn_time=lambda angle: 100.0 if angle > 1.0 else 0.0), heading=heading)
    router = FastestRouter()
    for name in [*order, *order]:
        route = ask(router, view, n["X"], n[name], agv=agv)
        assert route is not None and len(set(route.nodes)) == len(route.nodes)
    assert walks and all(walk.count(n["A"]) == 2 and walk[-1] is n["Y"] for walk in walks)
    assert len(walks) == 2 * order.count("Y")
    assert states_of(router) == 1


@pytest.mark.parametrize("kind", ["turn_time", "plain_turning"])
def test_a_search_to_its_origin(kind: str) -> None:
    graph, n = built_mesh()
    agv = driver(kind_type(kind), heading=0.0)
    timing = routing._Timing(agv, 0.0)
    index, _ = index_of(graph, n["N22"])
    for search in (TimedSearch(index, n["N22"]), TurningSearch(index, n["N22"], 0.0)):
        assert search.reach(n["N22"], timing) == ((n["N22"],), 0.0)
        assert search.reach(copy(n["N22"]), timing) == ((n["N22"],), 0.0)


# --- the user's callables are called only with the arguments the oracle's search uses ---------------------------------


# A sweep over many worlds' graphs whose lines the other tests of this file cover: without coverage tracing
# (`pause_coverage`, see `tests/conftest.py`), which costs five times its time on the interpreters before 3.14.
@pytest.mark.pause_coverage
@pytest.mark.parametrize("seed", TIMED_WORLD_SEEDS[:40])
def test_a_continued_search_calls_the_users_callables_only_as_the_oracles_search_would(seed: int) -> None:
    """For each kind of vehicle, from one origin, every node asked of one router in the three orders (the random one
    with each node twice). After each request, the arguments the router's callables have been called with are among
    those of the oracle's searches for the requests made so far: no leg or turn beyond the farthest destination asked
    is priced. Over the sequence they are called at most as many times as by the oracle's searches, and ``limits``
    exactly as often, with the same arguments, in the same order."""
    graph = world_graph(seed)
    view = free_view(graph)
    nodes = graph.nodes
    rng = random.Random(seed)
    origin = rng.choice(nodes)
    for kind in KINDS:
        log = Log()
        agv = driver(kind_type(kind, log), heading=entering(graph, origin, rng), level=0.55)
        calls: dict[Node, list[tuple[str, tuple[Any, ...]]]] = {}
        expected: dict[Node, Route | None] = {}
        for node in nodes:
            log.calls.clear()
            expected[node] = expect(agv, origin, node, view, 4.0)
            calls[node] = list(log.calls)
        reached, without = by_cost(expected, nodes)
        orders = [rng.sample(nodes * 2, 2 * len(nodes)), [*reached, *without], [*without, *reversed(reached)]]
        for order in orders:
            router = FastestRouter()
            allowed: set[tuple[str, tuple[Any, ...]]] = set()
            made, oracle_made = 0, 0
            log.calls.clear()
            for destination in order:
                allowed.update(calls[destination])
                oracle_made += len(calls[destination])
                route = router.route(RouteRequest(agv, origin, destination, load_weight=4.0), view)
                assert same_route(route, expected[destination])
                assert set(log.calls) <= allowed, (kind, destination)
                made += len(log.calls)
                assert [c for c in log.calls if c[0] == "limits"] == [c for c in calls[destination] if c[0] == "limits"]
                log.calls.clear()
            assert made <= oracle_made


# --- the keys ---------------------------------------------------------------------------------------------


def states_after(view: TrafficView, n: dict[str, Node], vehicles: list[tuple[Any, float]]) -> int:
    """Every node asked from ``N00`` for each of `vehicles` (``(agv, load_weight)``), the requests interleaved, each
    checked against the oracle; the number of states the router keeps then."""
    router = FastestRouter()
    for destination in n.values():
        for agv, load in vehicles:
            ask(router, view, n["N00"], destination, agv=agv, load_weight=load)
    for agv, load in vehicles:  # and again, from the finished states
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=agv, load_weight=load)
    return states_of(router)


def limited(fn: Any, kind: str = "limits") -> AGVType:
    return kind_type(kind, profile=LimitedProfile(fn=fn))


RIGHT = math.pi / 2


@pytest.mark.parametrize(("view_kind", "view", "n"), views(), ids=["free", "reservation"])
class TestKeys:
    def test_a_level_that_changes_v_max_makes_another_state(
        self, view_kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        for kind in ("limits", "both"):
            agv_type = limited(lambda load, level: Kinematics(0.8 + level, 0.6, 0.7), kind)
            vehicles = [(driver(agv_type, level=level, heading=0.0), 0.0) for level in (1.0, 0.5)]
            assert states_after(view, n, vehicles) == 2

    def test_a_level_that_changes_only_accel_shares_the_state_without_a_turning_model(
        self, view_kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        """Without a turning model only ``v_max`` times a leg; with one, ``accel`` prices a turn."""
        for kind, states in (("limits", 1), ("turn_time", 2), ("corner_speed", 2)):
            agv_type = limited(lambda load, level: Kinematics(1.3, 0.3 + level, 0.7), kind)
            vehicles = [(driver(agv_type, level=level, heading=0.0), 0.0) for level in (1.0, 0.5)]
            assert states_after(view, n, vehicles) == states

    def test_a_load_that_changes_v_max_makes_another_state(
        self, view_kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        for kind in ("limits", "turn_time"):
            agv_type = kind_type(kind)  # v_max 1.3 - 0.02 * load
            vehicles = [(driver(agv_type, heading=0.0), load) for load in (0.0, 4.0)]
            assert states_after(view, n, vehicles) == 2

    def test_a_load_that_changes_only_decel(self, view_kind: str, view: TrafficView, n: dict[str, Node]) -> None:
        for kind, states in (("limits", 1), ("corner_speed", 2), ("both", 2)):
            agv_type = limited(lambda load, level: Kinematics(1.3, 0.6, 0.9 - 0.05 * load), kind)
            vehicles = [(driver(agv_type, heading=RIGHT), load) for load in (0.0, 4.0)]
            assert states_after(view, n, vehicles) == states

    def test_a_load_or_a_level_without_limits_makes_another_state(
        self, view_kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        for kind in ("plain", "plain_turning"):
            agv_type = kind_type(kind)
            vehicles = [
                (driver(agv_type, level=level, heading=0.0), load)
                for load, level in ((0.0, 1.0), (4.0, 1.0), (4.0, 0.5))
            ]
            assert states_after(view, n, vehicles) == 3

    def test_the_heading_counts_only_with_a_turning_model(
        self, view_kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        for kind, states in (("limits", 1), ("plain", 1), ("turn_time", 3), ("corner_speed", 3), ("plain_turning", 3)):
            agv_type = kind_type(kind)
            vehicles = [(driver(agv_type, heading=heading), 0.0) for heading in (None, 0.0, RIGHT)]
            assert states_after(view, n, vehicles) == states

    def test_two_types_with_equal_numbers(self, view_kind: str, view: TrafficView, n: dict[str, Node]) -> None:
        """A state is the type's for a vehicle without limits or with a turning model (its callables are the type's);
        with limits and no turning model only ``v_max`` counts, so two types share it, which is exact."""
        for kind, states in (("plain", 2), ("plain_turning", 2), ("both", 2), ("limits", 1)):
            vehicles = [(driver(kind_type(kind), heading=0.0, name=name), 0.0) for name in ("V1", "V2")]
            assert states_after(view, n, vehicles) == states

    def test_two_vehicles_of_one_type_share_a_state(
        self, view_kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        """Nothing of a vehicle besides its type, the load, the battery level and, with a turning model, the heading
        times a leg or a turn: two vehicles that agree on those share a state, exactly."""
        for kind in KINDS:
            agv_type = kind_type(kind)
            vehicles = [(driver(agv_type, heading=0.0, level=0.5, name=name), 4.0) for name in ("V1", "V2")]
            assert states_after(view, n, vehicles) == 1

    def test_a_stalled_vehicle_has_no_route_before_and_after_a_moving_one(
        self, view_kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        for kind in ("limits", "both"):
            agv_type = limited(lambda load, level: Kinematics(1.3 if level > 0.2 else 0.0, 0.6, 0.7), kind)
            stalled, moving = driver(agv_type, level=0.1, heading=0.0), driver(agv_type, level=0.9, heading=0.0)
            router = FastestRouter()
            for destination in n.values():
                if destination is n["N00"]:
                    continue
                assert ask(router, view, n["N00"], destination, agv=stalled) is None
                assert ask(router, view, n["N00"], destination, agv=moving) is not None
                assert ask(router, view, n["N00"], destination, agv=stalled) is None
            assert states_of(router) == 1


# --- the numbers of a key are floats ------------------------------------------------------------------------------


class Signed(float):
    """A subclass of ``float``: equal to the float, but not exactly one."""


def numbers_of(router: Any) -> list[tuple[type, ...]]:
    """The types of the numbers of every key the router keeps (the last item of a key by time)."""
    return [key[-1] for _, key in kept_by(router) if key[0] != "length"]


def test_the_numbers_of_a_key_are_floats_or_ints_each_in_its_own_state() -> None:
    """``1`` and ``1.0`` are equal and hash alike, so they would share a state: the type of each number is in the key,
    and an ``int`` makes a state of its own. A ``bool``, a ``Decimal``, a numpy scalar and a subclass of ``float`` make
    none (the ``Decimal`` raises as in the oracle, a float divided by it)."""
    graph, n = built_mesh()
    view = free_view(graph)
    router = FastestRouter()
    ints = limited(lambda load, level: Kinematics(1, 0.6, 1) if load > 0 else Kinematics(1.0, 0.6, 1.0), "turn_time")
    for load in (0.0, 1.0, 0.0):  # equal limits, a float and an int
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=driver(ints, heading=0.0), load_weight=load)
    assert states_of(router) == 2 and sorted(map(str, numbers_of(router))) == sorted(
        map(str, [(float, float, float, float), (int, float, int, float)])
    )
    others: list[Any] = [True, Decimal("1.5"), Signed(1.5)]
    numpy = pytest.importorskip("numpy")
    others.append(numpy.float64(1.5))
    for value in others:
        agv_type = limited(lambda load, level, value=value: Kinematics(value, 0.6, 0.7))
        for destination in n.values():
            try:
                ask(router, view, n["N00"], destination, agv=driver(agv_type))
            except TypeError:  # float / Decimal, as in the oracle
                assert type(value) is Decimal and destination is not n["N00"]
    for kind, fields, heading in (
        ("plain", {"load_weight": Signed(4.0)}, None),
        ("turn_time", {}, Signed(0.0)),
        ("turn_time", {}, 2**53 + 2),
    ):
        agv = driver(kind_type(kind), heading=heading)
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=agv, **fields)
    assert states_of(router) == 2


@pytest.mark.parametrize("kind", ["limits", "turn_time", "corner_speed", "both"])
def test_limits_that_are_no_floats_round_as_in_the_oracle(kind: str) -> None:
    """Single-precision limits: the times of the legs and of the turns are rounded to single precision where they are
    computed from them, with and without a penalty. No search is kept for such a vehicle."""
    numpy = pytest.importorskip("numpy")
    graph, n = built_mesh()
    view = free_view(graph)
    limits = Kinematics(*(numpy.float32(value) for value in (1.3, 0.6, 0.7)))
    agv = driver(limited(lambda load, level: limits, kind), heading=0.7)
    router = CongestionAwareRouter(wait_weight=1.7)
    single = 0
    for origin in n.values():
        for destination in n.values():
            ask(router, view, origin, destination, agv=agv)
            route = ask(router.base, view, origin, destination, agv=agv)
            single += route is not None and type(route.cost) is numpy.float32
    assert single > 300 and states_of(router.base) == 0


def test_the_librarys_trapezoidal_profile_with_an_int_deceleration_is_answered_from_a_kept_search() -> None:
    """``TrapezoidalProfile(1.5, 0.5, 1)`` passes its deceleration through as the ``int`` 1: with a turning model the
    requests are answered from one kept search, as the oracle answers them."""
    graph, n = built_mesh()
    view = free_view(graph)
    profile = TrapezoidalProfile(1.5, 0.5, 1, battery_degradation_fn=lambda level: 1.0)
    assert type(profile.limits(0.0, 1.0).decel) is int
    agv = driver(kind_type("turn_time", profile=profile), heading=0.0)
    router = FastestRouter()
    made: list[Any] = []
    original = route_search.TurningSearch.__init__

    def counting(self: Any, *args: Any, **options: Any) -> None:
        made.append(self)
        original(self, *args, **options)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(route_search.TurningSearch, "__init__", counting)
        for origin in (n["N00"], n["N22"]):
            for destination in n.values():
                ask(router, view, origin, destination, agv=agv)
    assert len(made) == 2 and states_of(router) == 2


@pytest.mark.parametrize("field", ["load", "level"])
def test_a_load_or_a_level_of_minus_zero_has_a_search_of_its_own(field: str) -> None:
    """A ``travel_time`` that reads the sign of the load (or of the level) times the legs at 0.0 and at -0.0
    differently; the two zeros are equal and would share a state: a request with -0.0 is searched as if no state were
    kept, before and after a state of 0.0 exists."""

    class Sign:
        def travel_time(
            self,
            distance: float,
            load_weight: float = 0.0,
            battery_level: float = 1.0,
            speed_limit: float | None = None,
        ) -> float:
            signed = load_weight if field == "load" else battery_level
            return distance / (1.0 if math.copysign(1.0, signed) > 0 else 0.5)

    graph, n = built_mesh()
    view = free_view(graph)
    agv_type = kind_type("plain", profile=Sign())
    router = FastestRouter()
    for zero in (-0.0, 0.0, -0.0):
        agv = driver(agv_type, level=zero if field == "level" else 1.0)
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=agv, load_weight=zero if field == "load" else 0.0)
    assert states_of(router) == 1


def test_the_two_zeros_of_a_heading_share_a_state() -> None:
    """``heading_change`` gives the same value from 0.0 and from -0.0: one state serves both, as the oracle answers."""
    graph, n = built_mesh()
    view = free_view(graph)
    for kind in ("turn_time", "plain_turning"):
        agv_type = kind_type(kind, turn_time=lambda angle: 0.7 * angle)
        router = FastestRouter()
        for heading in (0.0, -0.0, 0.0):
            for destination in n.values():
                ask(router, view, n["N00"], destination, agv=driver(agv_type, heading=heading))
        assert states_of(router) == 1


# --- a callable that asks the router again while its search is being continued -------------------------------------


@pytest.mark.parametrize("callable_name", ["travel_time", "turn_time", "corner_speed"])
@pytest.mark.parametrize("nested", ["N11", "N22", "N01", "N43"])
def test_a_callable_that_asks_the_router_again_never_continues_the_search_it_is_called_from(
    callable_name: str, nested: str
) -> None:
    """Every third call of the callable asks the same router, for the same vehicle and origin (so under the same key),
    a route to `nested`. The request inside searches on a state of its own; the one outside goes on with its own and
    answers as the oracle does, and so do all later requests."""
    graph, n = built_mesh()
    view = free_view(graph)
    router = FastestRouter()
    live, depth, calls, inner = [False], [0], [0], []
    holder: dict[str, Any] = {}

    def again() -> None:
        calls[0] += 1
        if live[0] and depth[0] == 0 and calls[0] % 3 == 0:
            depth[0] += 1
            try:
                inner.append(router.route(RouteRequest(holder["agv"], n["N00"], n[nested]), view))
            finally:
                depth[0] -= 1

    class Nosy:
        def travel_time(
            self,
            distance: float,
            load_weight: float = 0.0,
            battery_level: float = 1.0,
            speed_limit: float | None = None,
        ) -> float:
            again()
            return distance / (1.2 if speed_limit is None else min(1.2, speed_limit))

    def turn(angle: float) -> float:
        if callable_name == "turn_time":
            again()
        return 0.3 * angle

    def corner(angle: float) -> float:
        if callable_name == "corner_speed":
            again()
        return 0.4 if angle > 0.5 else math.inf

    if callable_name == "travel_time":
        agv_type = kind_type("plain_turning", profile=Nosy(), turn_time=turn)
    else:
        agv_type = kind_type("both", turn_time=turn, corner_speed=corner)
    agv = holder["agv"] = driver(agv_type, heading=0.0)
    for destination in [*n.values(), *n.values()]:
        live[0] = False
        want = expect(agv, n["N00"], destination, view)
        live[0] = True
        got = router.route(RouteRequest(agv, n["N00"], destination), view)
        assert same_route(got, want), destination
    live[0] = False
    assert inner and all(same_route(route, expect(agv, n["N00"], n[nested], view)) for route in inner)
    assert states_of(router) == 1


# --- the AGV type whose identity is in a key is kept alive by the state --------------------------------------------


AGV_TYPES = 60
"""The types every run of the tests below makes at least, each of callables no other has."""
KIND_RUN = 20
"""The types of one kind made in a row: a type's id can be given only to a type whose key it can equal, that of the
same kind, so the one dropped just before the next is made is of its kind."""
ID_REUSES = 5
"""The ids of dropped types that must come round again, under a small bound, for the test of the real ids to have shown
a type that gets the id of a dropped one."""
AGV_TYPES_CAP = 300
"""The types made at most while waiting for those ids to come round again."""
AGV_TYPES_SECONDS = 30.0
"""The time after which no more types are made while waiting for those ids (the types before that are made whatever it
takes): under PyPy a type costs a full collection, 0.4 s on the heap of the whole suite, so 300 would take two minutes,
past the limit of a test, before the test could skip."""


def ask_with_a_new_type(router: Any, view: TrafficView, n: dict[str, Node], made: int) -> int:
    """The `made`-th type, of callables no other has and a kind in runs of :data:`KIND_RUN`, asked from one origin for
    some destinations (each answer checked against the oracle) and dropped; its `id`."""
    kind = ("plain", "plain_turning", "turn_time")[made // KIND_RUN % 3]
    agv_type = kind_type(
        kind,
        profile=Scaled(1.0 + made / 7) if kind.startswith("plain") else None,
        turn_time=lambda angle, i=made: (0.1 + i / 50) * angle,
    )
    agv = driver(agv_type, heading=0.0)
    for destination in list(n.values())[::4]:
        ask(router, view, n["N00"], destination, agv=agv)
    identity = id(agv_type)
    del agv_type, agv
    if sys.implementation.name != "cpython":
        gc.collect()  # CPython frees a dropped type at once (these have no cycles); a collector that traces does not
    return identity


@pytest.mark.parametrize("bound", [1, 4, DEFAULT_MAX_STATES])
def test_a_type_made_and_dropped_never_lends_its_state_to_a_type_that_gets_its_id(bound: int) -> None:
    """Types of different callables, each made, asked from one origin and dropped: a dropped type's id can be given to
    a later one (CPython reuses addresses; when and how often depends on the allocator), and the state keyed by it
    must not answer the new type. The state keeps its type alive, so no id is given again while the state is kept:
    under the default bound none comes round; under a small bound states are discarded and types dropped, and types
    are made until :data:`ID_REUSES` ids have come round again, at least :data:`AGV_TYPES`, at most
    :data:`AGV_TYPES_CAP` and none started after :data:`AGV_TYPES_SECONDS`. Every answer is the oracle's whether or not
    an id came round; if the interpreter gave too few again, the test could not show a type getting a dropped type's id
    and is skipped for that (the next test gives the ids round whatever the allocator does)."""
    graph, n = built_mesh()
    view = free_view(graph)
    router = FastestRouter(max_states=bound)
    ids: set[int] = set()
    seen_again = made = 0
    small = bound < DEFAULT_MAX_STATES
    deadline = time.monotonic() + AGV_TYPES_SECONDS
    while made < AGV_TYPES or (
        small and seen_again < ID_REUSES and made < AGV_TYPES_CAP and time.monotonic() < deadline
    ):
        identity = ask_with_a_new_type(router, view, n, made)
        seen_again += identity in ids
        ids.add(identity)
        made += 1
    assert states_of(router) == min(bound, made)
    if not small:
        assert seen_again == 0  # every type is kept alive by its state, so no id is given again
    elif seen_again < ID_REUSES:
        pytest.skip(f"{sys.implementation.name} gave {seen_again} of {made} types the id of a dropped one")


class Recycling:
    """An ``id`` that numbers the vehicle types as an allocator would that gives a dropped object's address to the next
    object made: a number goes back when its type is collected and the next type takes the last one that went back. Any
    other object has its own ``id``. A collected type is found by its dead weak reference when the next type is
    numbered, not by a callback: on PyPy a weak reference's callback run inside ``gc.collect()`` hung the CI lane."""

    def __init__(self) -> None:
        self._numbers: dict[int, int] = {}
        self._watches: dict[int, weakref.ref[Any]] = {}
        self._free: list[int] = []
        self._next = 1
        self.recycled = 0

    def __call__(self, obj: object) -> int:
        if not isinstance(obj, AGVType):
            return id(obj)
        for dead in [real for real, watch in self._watches.items() if watch() is None]:
            self._drop(dead)
        real = id(obj)
        if real not in self._numbers:
            if self._free:
                self.recycled += 1
                number = self._free.pop()
            else:
                number, self._next = self._next, self._next + 1
            self._numbers[real] = number
            self._watches[real] = weakref.ref(obj)
        return self._numbers[real]

    def _drop(self, real: int) -> None:
        self._free.append(self._numbers.pop(real))
        del self._watches[real]


@pytest.mark.parametrize("bound", [1, 4, DEFAULT_MAX_STATES])
def test_a_type_that_is_given_the_id_of_a_dropped_one_gets_no_answer_of_its_state(
    bound: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same sixty types with the key of a state made from :class:`Recycling` numbers, so that the id of a dropped
    type comes round again as often as an allocator gives an address again, on every interpreter: a state that did not
    keep its type alive would answer the next type, and every answer is checked against the oracle. Under a small bound
    numbers come round (states are discarded and types dropped); under the default bound none does."""
    numbers = Recycling()
    monkeypatch.setattr(routing, "id", numbers, raising=False)
    graph, n = built_mesh()
    view = free_view(graph)
    router = FastestRouter(max_states=bound)
    for made in range(AGV_TYPES):
        ask_with_a_new_type(router, view, n, made)
    assert states_of(router) == min(bound, AGV_TYPES)
    assert (numbers.recycled == 0) == (bound == DEFAULT_MAX_STATES)


class Scaled:
    """A profile without limits: ``distance * factor``."""

    def __init__(self, factor: float) -> None:
        self.factor = factor

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance * self.factor


# --- the time path's eligibility, and the speed limit of each direction ----------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_something_to_avoid_makes_no_search_by_time_and_a_view_of_another_graph_its_own(kind: str) -> None:
    """A request with something to avoid is searched on its own. A view written by the user and a subclass of the
    free-flow view that show another graph over the same nodes are answered from the searches of that graph. Each answer
    is the oracle's."""
    graph, n = built_mesh()
    view = free_view(graph)
    agv = driver(kind_type(kind), heading=0.0)
    router = FastestRouter()
    for destination in n.values():
        ask(router, view, n["N00"], destination, agv=agv, avoid=frozenset({n["N11"]}))
    assert states_of(router) == 0
    scaled = _ScaledView(view)
    subclass = type("Sub", (_FreeFlowView,), {"graph": property(lambda self: scaled.graph)})
    for destination in n.values():
        ask(router, scaled, n["N00"], destination, agv=agv)  # type: ignore[arg-type]
        ask(router, subclass(None), n["N00"], destination, agv=agv)
    assert states_of(router) == 1
    for destination in n.values():
        ask(router, view, n["N00"], destination, agv=agv)
    assert states_of(router) == 2


@pytest.mark.parametrize("kind", KINDS)
def test_each_direction_of_a_pair_of_one_way_arcs_has_its_own_speed_limit(kind: str) -> None:
    """Every pair of neighbours of the opposed mesh is joined by two one-way arcs of different speed limits: a leg read
    with the other direction's limit costs differently. Every pair of nodes, one router, as the oracle answers."""
    view, nodes = reservation_view(opposed_mesh()[0])
    agv = driver(kind_type(kind), heading=0.0, level=0.8)
    router = FastestRouter()
    for origin in nodes.values():
        for destination in nodes.values():
            ask(router, view, origin, destination, agv=agv, load_weight=2.0)
    assert states_of(router) == len(nodes)


# --- a callable that raises --------------------------------------------------------------------------------


def sharpest(graph: LayoutGraph) -> float:
    """The largest heading change between two arcs that follow each other in `graph` without turning back."""
    changes = [
        routing.heading_change(routing.arc_direction(u, v), routing.arc_direction(v, w))
        for u in graph.nodes
        for v, _ in graph.outgoing(u)
        for w, _ in graph.outgoing(v)
        if w != u
    ]
    return max(changes)


def refusing(angle: float, at: float) -> float:
    if abs(angle - at) < 1e-9:
        raise RuntimeError(f"no turn of {angle!r}")
    return pause(angle)


@pytest.mark.parametrize("order", ["increasing", "decreasing", "random"])
@pytest.mark.parametrize(
    "case", ["turn_time raises", "corner_speed raises", "travel_time NaN", "travel_time NaN turning"]
)
def test_a_callable_that_fails_for_one_leg_or_turn_raises_where_the_oracles_search_raises(
    case: str, order: str
) -> None:
    """A ``turn_time`` or a ``corner_speed`` that raises for the sharpest turn of the mesh, a ``travel_time`` that
    returns NaN for one length: every node asked twice from one router, in three orders. The first request whose search
    reaches the failing leg or turn raises the oracle's exception, the same request repeated raises it again, and a
    request that does not reach it is answered as the oracle answers; a state whose search raised is discarded. The
    failing turn or leg is one of several leaving the node being expanded, so the search that raises has relaxed some
    of them and not the others."""
    graph, n = built_mesh()
    view = free_view(graph)
    at = sharpest(graph)
    longest = max(arc.length for node in graph.nodes for _, arc in graph.outgoing(node))  # type: ignore[type-var]
    if case == "turn_time raises":
        agv_type = kind_type("turn_time", turn_time=functools.partial(refusing, at=at))
    elif case == "corner_speed raises":
        agv_type = kind_type("corner_speed", corner_speed=functools.partial(refusing, at=at))
    else:
        kind = "plain_turning" if case.endswith("turning") else "plain"
        agv_type = kind_type(kind, profile=TimedProfile(refuse=frozenset({longest})))
    agv = driver(agv_type)
    origin = n["N22"]
    outcomes = {}
    for node in n.values():
        try:
            outcomes[node] = expect(agv, origin, node, view)
        except (RuntimeError, ValueError):
            outcomes[node] = "raised"
    answered = sorted((node for node in n.values() if outcomes[node] != "raised"), key=lambda node: outcomes[node].cost)  # type: ignore[union-attr]
    raising = [node for node in n.values() if outcomes[node] == "raised"]
    assert len(answered) > 1 and raising
    destinations = {
        "increasing": [*answered, *raising],
        "decreasing": [*raising, *reversed(answered)],
        "random": random.Random(len(case)).sample(list(n.values()), len(n)),
    }[order]
    router = FastestRouter()
    for destination in destinations:
        for _ in range(2):
            try:
                ask(router, view, origin, destination, agv=agv)  # a difference from the oracle is an AssertionError
            except (RuntimeError, ValueError):
                assert outcomes[destination] == "raised"
                assert states_of(router) == 0
            else:
                assert outcomes[destination] != "raised"
                assert destination is origin or states_of(router) == 1


@pytest.mark.parametrize("order", ["increasing", "random"])
@pytest.mark.parametrize("kind", ["plain", "plain_turning"])
def test_when_several_legs_and_turns_of_one_expansion_fail_the_first_to_fail_is_the_oracles(
    kind: str, order: str
) -> None:
    """Every leg of 2 m or more has a NaN travel time (they are of three lengths) and, with the turning model, every
    turn of more than 2 radians raises, so that many expansions meet several failures: the one that raises is the first
    of them in the order of ``graph.outgoing``, the leg's time before the turn's, as in the oracle. Every node is asked
    from every origin of one router, each twice."""
    graph, n = built_mesh()
    view = free_view(graph)
    lengths = frozenset(arc.length for node in graph.nodes for _, arc in graph.outgoing(node) if arc.length >= 2.0)  # type: ignore[operator]
    assert len(lengths) == 3

    def sharp(angle: float) -> float:
        if angle > 2.0:
            raise RuntimeError(f"no turn of {angle!r}")
        return 0.3 * angle

    agv = driver(kind_type(kind, profile=TimedProfile(refuse=lengths), turn_time=sharp), heading=RIGHT)
    router = FastestRouter()
    raised: list[str] = []
    rng = random.Random(9920299)
    for origin in n.values():
        destinations = list(n.values()) if order == "increasing" else rng.sample(list(n.values()), len(n))
        if order == "increasing":
            destinations.sort(key=lambda node: math.hypot(node.x - origin.x, node.y - origin.y))
        for destination in destinations:
            for _ in range(2):
                try:
                    ask(router, view, origin, destination, agv=agv)
                except (RuntimeError, ValueError) as error:
                    raised.append(type(error).__name__)
    assert raised.count("ValueError") > 0 and (raised.count("RuntimeError") > 0) == (kind == "plain_turning")


def test_limits_that_raise_are_sampled_before_any_state_is_looked_up() -> None:
    """A ``limits`` that returns a negative ``decel`` with a load: every request with the load raises the oracle's
    exception, again when repeated, before and after requests without it; the state of the requests without the load
    is neither made nor discarded by them."""
    graph, n = built_mesh()
    view = free_view(graph)
    agv = driver(limited(lambda load, level: Kinematics(1.3, 0.6, -0.1 if load > 5.0 else 0.7)))
    router = FastestRouter()
    for destination in n.values():
        for load in (9.0, 9.0, 0.0, 9.0):
            if destination is n["N00"]:
                ask(router, view, n["N00"], destination, agv=agv, load_weight=load)  # the same node: no limits sampled
                continue
            kept = list(kept_by(router).values())
            if load > 5.0:
                with pytest.raises(ValueError, match="decel must not be negative"):
                    ask(router, view, n["N00"], destination, agv=agv, load_weight=load)
                assert all(a is b for a, b in zip(kept_by(router).values(), kept, strict=True))
            else:
                ask(router, view, n["N00"], destination, agv=agv, load_weight=load)
    assert states_of(router) == 1


# --- ties between states of the turning search --------------------------------------------------------------


def fork() -> tuple[LayoutGraph, dict[str, Node]]:
    """One-way arcs of 5 m, built by a layout: ``O`` to ``A`` and to ``B``, both to ``D``, ``D`` to ``E``. ``A`` is
    above the line and ``B`` further below it, so the turns through ``A`` and through ``B`` differ, and with a turn time
    of 0 the states (``A``, ``O``) and (``B``, ``O``) tie, and so do (``D``, ``A``) and (``D``, ``B``)."""
    nodes = {
        name: Node(name, x, y) for name, x, y in [("O", 0, 0), ("A", 1, 1), ("B", 1, -2), ("D", 2, 0), ("E", 3, 0)]
    }
    o, a, b, d, e = (nodes[name] for name in "OABDE")
    arcs = [Arc(u, v, bidirectional=False, length=5.0) for u, v in [(o, a), (o, b), (a, d), (b, d), (d, e)]]
    graph = declare(Environment(), LayoutGraph(nodes.values(), arcs)).canonical_graph()
    return graph, {node.id: node for node in graph.nodes}


@pytest.mark.parametrize("order", [("A", "B", "D", "E"), ("E", "D", "B", "A"), ("D", "A"), ("B", "D")])
def test_tied_states_pop_by_node_id_then_by_the_node_before(order: tuple[str, ...]) -> None:
    graph, n = fork()
    view = free_view(graph)
    agv = driver(kind_type("plain_turning", turn_time=lambda angle: 0.0))
    router = FastestRouter()
    for name in order:
        ask(router, view, n["O"], n[name], agv=agv)
    route = ask(router, view, n["O"], n["E"], agv=agv)
    assert route is not None and [node.id for node in route.nodes] == ["O", "A", "D", "E"]
    assert states_of(router) == 1


def crossed() -> tuple[LayoutGraph, dict[str, Node]]:
    """One-way arcs of 5 m, built by a layout: ``O`` to ``A`` and to ``B``, ``A`` to ``D``, ``B`` to ``C``, ``C`` to
    ``E``. With a turn time of 0 the states (``D``, ``A``) and (``C``, ``B``) tie: the node id puts (``C``, ``B``)
    first, the id of the node before would put (``D``, ``A``) first. The turn at ``C`` towards ``E`` is a right
    angle, every other turn half of one."""
    nodes = {
        name: Node(name, x, y) for name, x, y in [("O", 0, 0), ("A", 1, 1), ("B", 1, -1), ("D", 2, 1), ("C", 2, -1)]
    }
    nodes["E"] = Node("E", 2, -3)
    o, a, b, c, d, e = (nodes[name] for name in "OABCDE")
    arcs = [Arc(u, v, bidirectional=False, length=5.0) for u, v in [(o, a), (o, b), (a, d), (b, c), (c, e)]]
    graph = declare(Environment(), LayoutGraph(nodes.values(), arcs)).canonical_graph()
    return graph, {node.id: node for node in graph.nodes}


@pytest.mark.parametrize("order", [("D", "C", "D"), ("C", "D"), ("E", "D")])
def test_a_tie_between_states_of_two_nodes_is_broken_by_the_node_id_first(order: tuple[str, ...]) -> None:
    """The turn at ``C`` raises: (``C``, ``B``) pops before (``D``, ``A``) and is expanded before ``D`` is reached, so a
    request for ``D`` raises, as in the oracle; were the node before compared first, ``D`` would be answered."""
    graph, n = crossed()
    view = free_view(graph)
    right = routing.heading_change(routing.arc_direction(n["B"], n["C"]), routing.arc_direction(n["C"], n["E"]))
    agv = driver(kind_type("plain_turning", turn_time=lambda angle: refusing(angle, right) * 0.0))
    router = FastestRouter()
    for name in order:
        if name == "C":
            assert ask(router, view, n["O"], n[name], agv=agv) is not None
        else:
            with pytest.raises(RuntimeError, match="no turn of"):
                ask(router, view, n["O"], n[name], agv=agv)


@pytest.mark.parametrize("order", [("D", "E", "D", "E"), ("E", "D", "E", "D"), ("B", "E", "A", "D")])
def test_a_callable_that_raises_for_one_of_two_tied_states(order: tuple[str, ...]) -> None:
    """The turn at ``D`` towards ``E`` raises when ``D`` was entered from ``B``: (``D``, ``A``) is popped first and
    answers ``D``; ``E`` is reached only after (``D``, ``B``) is expanded, so a request for ``E`` raises, as in the
    oracle."""
    graph, n = fork()
    view = free_view(graph)
    from_b = routing.heading_change(routing.arc_direction(n["B"], n["D"]), routing.arc_direction(n["D"], n["E"]))
    agv = driver(kind_type("plain_turning", turn_time=lambda angle: refusing(angle, from_b) * 0.0))
    router = FastestRouter()
    for name in order:
        if name == "E":
            with pytest.raises(RuntimeError, match="no turn of"):
                ask(router, view, n["O"], n[name], agv=agv)
            assert states_of(router) == 0
        else:
            route = ask(router, view, n["O"], n[name], agv=agv)
            assert route is not None and states_of(router) == 1


# --- interruptions in the middle of an expansion --------------------------------------------------------------------


@pytest.mark.parametrize("after", [1, 2, 3, 5, 11])
@pytest.mark.parametrize("kind", ["limits", "plain", "both", "plain_turning"])
def test_a_search_by_time_interrupted_inside_an_expansion_is_discarded(kind: str, after: int) -> None:
    """An interruption at ``heappush`` leaves a node or a state with a best cost and no entry in the heap: kept, the
    search would never pop it. The next requests from that origin answer as the oracle does."""
    graph, n = built_mesh()
    view = free_view(graph)
    agv = driver(kind_type(kind), heading=0.0)
    router = FastestRouter()
    ask(router, view, n["N00"], n["N01"], agv=agv)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(route_search, "heappush", interrupting_push(after))
        with pytest.raises(Interrupt):
            router.route(RouteRequest(agv, n["N00"], n["N44"]), view)
    left = states_of(router)
    for origin in n.values():  # the routes first: they are what a kept half-relaxed state would get wrong
        for destination in n.values():
            ask(router, view, origin, destination, agv=agv)
    assert left == 0


# --- the congestion-aware router ------------------------------------------------------------------


@pytest.mark.parametrize("base", [FastestRouter, ShortestDistanceRouter])
def test_a_request_with_a_penalty_neither_makes_nor_uses_a_state_of_the_base(base: Any) -> None:
    """The base first keeps states from requests without a penalty (no AGV; ``wait_weight`` 0, which go to the base and
    are answered from a state); then requests with a penalty, from the same origin, leave its states as they were.
    Every answer is the oracle's."""
    graph, n = built_mesh()
    view = free_view(graph)
    router = CongestionAwareRouter(base=base(), wait_weight=2.5)
    weightless = CongestionAwareRouter(base=router.base, wait_weight=0.0)
    agv = driver(kind_type("both"), heading=0.0)
    for destination in n.values():
        ask(router, view, n["N00"], destination, agv=None)
        ask(weightless, view, n["N00"], destination, agv=agv)
    kept = kept_by(router.base)
    assert len(kept) == (2 if base is FastestRouter else 1)
    for origin in (n["N00"], n["N44"]):
        for destination in n.values():
            ask(router, view, origin, destination, agv=agv)
    assert kept_by(router.base) == kept
    assert all(kept_by(router.base)[key] is state for key, state in kept.items())


@pytest.mark.parametrize("kind", KINDS)
def test_a_request_with_a_penalty_on_a_fresh_base_makes_no_state(kind: str) -> None:
    graph, n = built_mesh()
    view = free_view(graph)
    router = CongestionAwareRouter(wait_weight=1.5)
    agv = driver(kind_type(kind), heading=0.0)
    for destination in n.values():
        ask(router, view, n["N00"], destination, agv=agv)
    assert states_of(router.base) == 0


# --- pickling and copying a used fastest router -----------------------------------------------------------------


@pytest.mark.parametrize("how", ["pickle", "deepcopy"])
def test_a_used_fastest_router_is_pickled_and_copied_with_its_bound_and_no_state(how: str) -> None:
    graph, n = built_mesh()
    view = free_view(graph)
    router = FastestRouter(max_states=9)
    vehicles = [driver(kind_type(kind), heading=0.0) for kind in ("limits", "both", "plain")]
    for agv in vehicles:
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=agv)
    assert states_of(router) == 3
    clone = pickle.loads(pickle.dumps(router)) if how == "pickle" else copying.deepcopy(router)
    assert clone._states is not router._states and clone._states.max_states == 9 and states_of(clone) == 0
    other, m = built_mesh()  # another environment's graph of equal nodes
    for agv in vehicles:
        for graph_view, nodes in ((view, n), (free_view(other), m)):
            for destination in nodes.values():
                route = ask(clone, graph_view, nodes["N00"], destination, agv=agv)
                assert route is not None and all(node is nodes[node.id] for node in route.nodes)
    assert states_of(clone) == 6


# === the cost of each route a kept search has answered ===============================================================


@contextlib.contextmanager
def counted_path_lengths(graph: LayoutGraph) -> Iterator[Counter[tuple[str, str]]]:
    """While open, ``graph.path_length`` is the class's method counted per (first node id, last node id) of its path:
    an attribute of the instance, which hides the method of the class."""
    calls: Counter[tuple[str, str]] = Counter()
    method = LayoutGraph.path_length

    def path_length(path: Any) -> float:
        calls[path[0].id, path[-1].id] += 1
        return method(graph, path)

    graph.path_length = path_length  # type: ignore[method-assign]
    try:
        yield calls
    finally:
        del graph.path_length


BY_LENGTH = ShortestDistanceRouter()  # read by the oracle for its type only


def sweep_kept_costs(graph: LayoutGraph, origins: list[Node], rng: random.Random) -> None:
    """From each of `origins`, every node of `graph` and a node outside it are asked of a new router of each kind that
    routes by length (the shortest-distance router; the fastest router, without an AGV) in three orders: random (each
    destination as itself and as an equal copy, one before the other in turn), increasing and decreasing cost of the
    oracle's route (the nodes without a route and the outside node last, first). Each destination is asked again three
    requests later, between others, and all once more at the end. Every answer is the oracle's, nodes by identity and
    cost by bits; ``path_length`` is called once per destination that has a route, the origin included, and never for
    one without; the state keeps a cost for exactly those destinations."""
    view = free_view(graph)
    nodes = graph.nodes
    outside = Node("outside", 1e6, 1e6)
    for origin in origins:
        expected = {node: oracle_route(BY_LENGTH, RouteRequest(None, origin, node), view) for node in nodes}
        expected[outside] = None
        reached, without = by_cost(expected, list(nodes))
        orders = {
            "random": rng.sample([*nodes, outside], len(nodes) + 1),
            "increasing": [*reached, *without, outside],
            "decreasing": [outside, *without, *reversed(reached)],
        }
        for name, order in orders.items():
            asked: list[Node] = []
            for i, destination in enumerate(order):
                if name == "random" and destination is not outside:
                    pair = [destination, copy(destination)]
                    asked.extend(pair if i % 2 else reversed(pair))
                else:
                    asked.append(destination)
                if i >= 3:
                    asked.append(order[i - 3])
            asked.extend(order)
            for router in (ShortestDistanceRouter(), FastestRouter()):
                with counted_path_lengths(graph) as calls:
                    for destination in asked:
                        route = router.route(RouteRequest(None, origin, destination), view)
                        assert same_route(route, expected[destination]), (name, type(router), origin, destination)
                assert calls == Counter({(origin.id, node.id): 1 for node in reached})
                (search,) = kept_by(router).values()
                assert sum(not math.isnan(cost) for cost in search._costs) == len(reached)


# A sweep over many worlds' graphs whose lines the other tests of this file cover: without coverage tracing
# (`pause_coverage`, see `tests/conftest.py`), which costs five times its time on the interpreters before 3.14.
@pytest.mark.pause_coverage
@pytest.mark.parametrize("seed", sampled(WORLD_SEEDS))
def test_a_kept_cost_is_the_oracles_however_often_and_in_whatever_order_it_is_asked(seed: int) -> None:
    graph = world_graph(seed)
    rng = random.Random(seed)
    sweep_kept_costs(graph, rng.sample(graph.nodes, min(5, len(graph.nodes))), rng)


UNEVEN = (0.1, 0.2, 0.3, 0.7)
"""Arc lengths whose sums in some orders differ from their ``fsum``: 0.1 + 0.2 + 0.3 is 0.6000000000000001."""


def uneven_lattice(size: int = 6) -> LayoutGraph:
    """A `size` x `size` lattice built by a layout, nodes 0.05 m apart, both-way arcs of the lengths :data:`UNEVEN` by
    turns."""
    at = {(i, j): Node(f"L{i}{j}", 0.05 * i, 0.05 * j) for i in range(size) for j in range(size)}
    arcs = []
    for (i, j), node in at.items():
        for turn, (di, dj) in enumerate(((1, 0), (0, 1))):
            other = at.get((i + di, j + dj))
            if other is not None:
                arcs.append(Arc(node, other, length=UNEVEN[(3 * i + 5 * j + turn) % len(UNEVEN)]))
    return declare(Environment(), LayoutGraph(at.values(), arcs)).canonical_graph()


def test_a_kept_cost_on_a_lattice_where_the_fsum_and_the_sum_the_search_accumulates_differ() -> None:
    graph = uneven_lattice()
    differ = 0
    for origin in graph.nodes:
        for destination in graph.nodes:
            found = oracle_shortest_path(graph, origin, destination)
            assert found is not None
            differ += struct.pack("d", found[1]) != struct.pack("d", graph.path_length(found[0]))
    assert differ > 0
    sweep_kept_costs(graph, list(graph.nodes), random.Random(len(graph.nodes)))


def test_the_kept_cost_is_the_float_computed_first() -> None:
    """A ``path_length`` that answers differently at each call: every later answer is the first one's float."""
    graph, n = built_mesh()
    view = free_view(graph)
    answers = iter([0.30000000000000004, 0.3, 0.0, 7.0])
    graph.path_length = lambda path: next(answers)  # type: ignore[method-assign]
    router = ShortestDistanceRouter()
    for _ in range(3):
        route = router.route(RouteRequest(None, n["N00"], n["N44"]), view)
        assert route is not None and struct.pack("d", route.cost) == struct.pack("d", 0.30000000000000004)
    route = router.route(RouteRequest(None, n["N00"], n["N33"]), view)
    assert route is not None and struct.pack("d", route.cost) == struct.pack("d", 0.3)
    del graph.path_length


@pytest.mark.parametrize("cost", [0.0, math.nan])
def test_a_cost_of_zero_is_kept_and_a_cost_that_is_nan_is_computed_again(cost: float) -> None:
    graph, n = built_mesh()
    calls: list[tuple[Node, ...]] = []

    def cost_of(path: tuple[Node, ...]) -> float:
        calls.append(path)
        return cost

    search = length_search(graph, n["N00"])
    for destination in (n["N00"], n["N44"], n["N00"], copy(n["N00"]), n["N44"], copy(n["N44"])):
        found = search.reach(destination, cost_of)
        assert found is not None and found[0][-1] is n[destination.id]
        assert struct.pack("d", found[1]) == struct.pack("d", cost)
    assert len(calls) == (2 if cost == 0.0 else 6)


def test_a_cost_of_that_raises_keeps_nothing() -> None:
    graph, n = built_mesh()
    search = length_search(graph, n["N00"])

    def refusing(path: tuple[Node, ...]) -> float:
        raise OverflowError("intermediate overflow in fsum")

    with pytest.raises(OverflowError):
        search.reach(n["N44"], refusing)
    assert all(math.isnan(cost) for cost in search._costs)
    found = search.reach(n["N44"], graph.path_length)
    assert found is not None and same_route(
        Route(*found), oracle_route(BY_LENGTH, RouteRequest(None, n["N00"], n["N44"]), free_view(graph))
    )


@pytest.mark.parametrize("router_type", ROUTERS_BY_LENGTH)
@pytest.mark.parametrize(
    "how",
    [
        "bound",
        "interruption",
        # the fixture that checks every layout bundle keeps each prepared layout, and so its graph, until the end
        pytest.param("collected graph", marks=pytest.mark.unchecked_bundles),
        "pickle",
        "deepcopy",
    ],
)
def test_a_discarded_state_keeps_no_cost(router_type: Any, how: str) -> None:
    """The costs go with the state that kept them (its array is collected; a pickled or copied router starts without
    them while the original keeps its own), and the next request from the origin computes its cost again, once."""
    graph, n = built_mesh()
    view = free_view(graph)
    router = original = router_type(max_states=1) if how == "bound" else router_type()
    near, far = n["N01"], n["N44"]
    ask(router, view, n["N00"], near, agv=None)
    (search,) = kept_by(router).values()
    costs = weakref.ref(search._costs)
    del search
    if how == "bound":
        ask(router, view, n["N10"], near, agv=None)
    elif how == "interruption":
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(route_search, "heappop", interrupting(2))
            with pytest.raises(Interrupt):
                router.route(RouteRequest(None, n["N00"], far), view)
    elif how == "collected graph":
        del graph, view, n, near, far
        gc.collect()
        graph, n = built_mesh()
        view = free_view(graph)
        near = n["N01"]
        assert len(router._states) == 0
    else:
        router = pickle.loads(pickle.dumps(router)) if how == "pickle" else copying.deepcopy(router)
    gc.collect()
    assert (costs() is not None) == (router is not original)
    with counted_path_lengths(graph) as calls:
        for _ in range(3):
            route = router.route(RouteRequest(None, n["N00"], near), view)
    assert calls == Counter({("N00", "N01"): 1})
    assert same_route(route, oracle_route(router, RouteRequest(None, n["N00"], near), view))
    if router is not original:
        with counted_path_lengths(graph) as calls:
            original.route(RouteRequest(None, n["N00"], near), view)
        assert not calls


@pytest.mark.parametrize("router_type", ROUTERS_BY_LENGTH)
def test_two_origins_two_graphs_and_two_routers_keep_costs_of_their_own(router_type: Any) -> None:
    (one, n1), (two, n2) = built_mesh(), built_mesh()
    views = {"one": free_view(one), "two": free_view(two)}
    first, second = router_type(), router_type()
    with counted_path_lengths(one) as calls_one, counted_path_lengths(two) as calls_two:
        for _ in range(3):
            for router in (first, second):
                for origin in ("N00", "N44"):
                    for name, n in (("one", n1), ("two", n2)):
                        route = router.route(RouteRequest(None, n[origin], n["N22"]), views[name])
                        assert route is not None and route.nodes[0] is n[origin] and route.nodes[-1] is n["N22"]
    assert calls_one == calls_two == Counter({("N00", "N22"): 2, ("N44", "N22"): 2})  # once per router
    for name, n in (("one", n1), ("two", n2)):
        for origin in ("N00", "N44"):
            ask(first, views[name], n[origin], n["N22"], agv=None)


@pytest.mark.parametrize("router_type", ROUTERS_BY_LENGTH)
def test_a_router_that_keeps_no_search_computes_every_cost(router_type: Any) -> None:
    graph, n = built_mesh()
    view = free_view(graph)
    router = router_type(max_states=0)
    with counted_path_lengths(graph) as calls:
        for _ in range(3):
            for destination in (n["N44"], n["N00"], n["N12"]):
                assert router.route(RouteRequest(None, n["N00"], destination), view) is not None
    assert calls == Counter({("N00", "N44"): 3, ("N00", "N00"): 3, ("N00", "N12"): 3})


def crowded(u: Node, v: Node) -> bool:
    """The legs that the patched free-flow view of the next test calls blocked."""
    return v.id.endswith("2") or u.id.startswith("N3")


def test_a_congestion_aware_router_over_a_shortest_distance_base_reads_a_kept_cost_only_without_a_penalty() -> None:
    """The free-flow view is patched so that some legs are blocked by a moving vehicle: a request with a penalty costs
    more than its path length. Requests without a penalty (no AGV, ``wait_weight`` 0) are answered from the base's
    kept cost; a request with a penalty calls ``path_length`` every time, its cost is the oracle's (with the penalties)
    and it leaves the kept costs as they were."""
    graph, n = built_mesh()
    view = free_view(graph)
    holder = driver(kind_type("limits"), name="holder")
    base = ShortestDistanceRouter()
    penalised = CongestionAwareRouter(base=base, wait_weight=2.5)
    weightless = CongestionAwareRouter(base=base, wait_weight=0.0)
    agv = driver(kind_type("limits"), heading=0.0)
    destinations = [n["N44"], n["N42"], n["N24"], n["N04"]]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(_FreeFlowView, "blockers", lambda self, agv, u, v: ((u, (holder,)),) if crowded(u, v) else ())
        patch.setattr(_FreeFlowView, "disposition", lambda self, agv: Disposition.MOVING)
        patch.setattr(_FreeFlowView, "mean_hold", lambda self, resource: 3.0)
        lengths = {node: ask(base, view, n["N00"], node, agv=None) for node in destinations}
        (search,) = kept_by(base).values()
        kept = bytes(search._costs)
        with counted_path_lengths(graph) as calls:
            for _ in range(3):
                for destination in destinations:
                    assert same_route(ask(penalised, view, n["N00"], destination, agv=None), lengths[destination])
                    assert same_route(ask(weightless, view, n["N00"], destination, agv=agv), lengths[destination])
            assert sum(calls.values()) == 3 * 2 * len(destinations)  # the oracle's only
            calls.clear()
            costlier = 0
            for _ in range(3):
                for destination in destinations:
                    route = ask(penalised, view, n["N00"], destination, agv=agv)
                    assert route is not None
                    costlier += route.cost > lengths[destination].cost  # type: ignore[union-attr]
            assert sum(calls.values()) == 3 * 2 * len(destinations)  # the router's and the oracle's
        assert costlier > 0 and bytes(search._costs) == kept and len(base._states) == 1
