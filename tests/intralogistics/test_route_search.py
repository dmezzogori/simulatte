"""Searches by length that are continued from one origin (``route_search.py``) and the routers that keep them.

Every answer is compared with the oracle of ``route_oracle.py``, today's search: the same nodes by identity, the same
cost to the last bit, None in the same cases. Where the routes cannot show whether a kept search was used, the tests
count the router's states.
"""

from __future__ import annotations

import copy as copying
import dataclasses
import functools
import gc
import heapq
import math
import pickle
import random
import struct
from types import SimpleNamespace
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics import CongestionAwareRouter, FastestRouter
from simulatte.intralogistics import route_search, routing
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.route_search import (
    DEFAULT_MAX_STATES,
    LengthSearch,
    SearchStates,
    reusable,
)
from simulatte.intralogistics.routing import Route, RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.traffic import FreeFlowController, TrafficView, _FreeFlowView
from simulatte.intralogistics.traffic_view import ReservationView
from simulatte.layout import Explicit
from tests.intralogistics.random_worlds import graph_of, world_spec
from tests.intralogistics.route_oracle import CheckingRouter, oracle_route, oracle_shortest_path
from tests.intralogistics.test_routing import Vehicle, cart, mesh, reservation_view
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


def free_view(graph: LayoutGraph) -> TrafficView:
    controller = FreeFlowController()
    controller.register_fleet(SimpleNamespace(graph=graph))  # type: ignore[arg-type]
    return controller.view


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


# --- Step 1: a continued search gives the path today's search gives ---------------------------------------------


@pytest.mark.parametrize("seed", WORLD_SEEDS)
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
            search = LengthSearch(graph, origin)
            for destination in order:
                asked = (destination, copy(destination)) if name == "random" else (destination, destination)
                for question in asked:
                    assert same_path(search.reach(question), expected[destination]), (name, origin, destination)
            for destination in order:
                assert same_path(search.reach(destination), expected[destination]), (name, origin, destination)


def test_the_sample_of_worlds_has_destinations_without_a_route() -> None:
    """The sweep above asks for nodes that cannot be reached (one-way arcs) in some worlds, not only outside nodes."""
    counted = 0
    for seed in WORLD_SEEDS[:40]:
        graph = world_graph(seed)
        search = LengthSearch(graph, graph.nodes[0])
        counted += sum(search.reach(node) is None for node in graph.nodes)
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
    search = LengthSearch(graph, n["A"])
    assert oracle_shortest_path(graph, n["A"], n["D"]) is None
    assert search.reach(n["D"]) is None and search.reach(outside) is None
    want = oracle_shortest_path(graph, n["A"], equal)
    assert want is not None and want[0][-1] is n["C"]
    assert same_path(search.reach(equal), want)
    assert same_path(search.reach(n["B"]), oracle_shortest_path(graph, n["A"], n["B"]))
    assert search.reach(n["D"]) is None and search.reach(outside) is None
    later = LengthSearch(graph, n["A"])
    assert same_path(later.reach(n["B"]), oracle_shortest_path(graph, n["A"], n["B"]))
    assert later.reach(n["D"]) is None and same_path(later.reach(equal), want) and later.reach(outside) is None


def test_a_search_from_an_equal_copy_starts_its_paths_with_the_copy_as_todays_search_does() -> None:
    graph, n = built_mesh()
    origin = copy(n["N00"])
    search = LengthSearch(graph, origin)
    for node in graph.nodes:
        want = oracle_shortest_path(graph, origin, node)
        assert same_path(search.reach(node), want)
    assert search.reach(n["N00"]) == (origin,) and search.reach(n["N00"])[0] is origin  # type: ignore[index]


def test_a_search_from_a_node_outside_the_graph_is_refused() -> None:
    graph, _ = built_mesh()
    with pytest.raises(ValueError, match="node 'nowhere' is not in the graph"):
        LengthSearch(graph, Node("nowhere", 0.0, 0.0))


def test_a_search_is_continued_only_as_far_as_the_farthest_destination_asked() -> None:
    """Two destinations asked one after the other pop as many entries as today's search for each pops, in total that
    of the farther one."""
    graph, n = built_mesh()
    origin, near, far = n["N00"], n["N11"], n["N44"]
    popped: list[str] = []

    def counting(original: Any, who: str) -> Any:
        def pop(heap: list[Any]) -> Any:
            popped.append(who)
            return original(heap)

        return pop

    search = LengthSearch(graph, origin)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(route_search, "heappop", counting(route_search.heappop, "continued"))
        patch.setattr(heapq, "heappop", counting(heapq.heappop, "oracle"))
        search.reach(near)
        first = len(popped)
        oracle_shortest_path(graph, origin, near)
        assert popped.count("oracle") == first
        search.reach(far)
        oracle_shortest_path(graph, origin, far)
    assert 0 < first < popped.count("continued") == popped.count("oracle") - first


# --- Step 2: the store of states --------------------------------------------------------------------------------


def line_graph(name: str = "G") -> LayoutGraph:
    a, b = Node(f"{name}a", 0.0, 0.0), Node(f"{name}b", 1.0, 0.0)
    return LayoutGraph([a, b], [Arc(a, b)])


class TestSearchStates:
    def test_a_state_is_made_once_per_key_and_kept(self) -> None:
        states: SearchStates[object] = SearchStates(4)
        graph = line_graph()
        made: list[object] = []

        def make() -> object:
            made.append(object())
            return made[-1]

        first = states.get(graph, ("k", 1), make)
        assert states.get(graph, ("k", 1), make) is first and made == [first] and len(states) == 1
        assert states.get(graph, ("k", 2), make) is not first and len(states) == 2

    def test_the_least_recently_used_state_is_discarded_beyond_the_bound(self) -> None:
        states: SearchStates[str] = SearchStates(3)
        graph = line_graph()
        for key in "abc":
            states.get(graph, key, lambda key=key: key)
        states.get(graph, "a", lambda: "again")  # a is now the most recently used
        states.get(graph, "d", lambda: "d")
        assert len(states) == 3
        assert states.get(graph, "b", lambda: "b made again") == "b made again"  # b went, not a
        assert states.get(graph, "a", lambda: "a made again") == "a"
        assert states.get(graph, "c", lambda: "c made again") == "c made again"  # c went when b came back

    def test_the_bound_counts_the_states_of_every_graph(self) -> None:
        states: SearchStates[str] = SearchStates(2)
        one, two = line_graph("one"), line_graph("two")
        assert states.get(one, "k", lambda: "one") == "one"
        assert states.get(two, "k", lambda: "two") == "two"  # the same key on another graph is another state
        assert len(states) == 2
        states.get(two, "l", lambda: "two l")
        assert len(states) == 2 and states.get(one, "k", lambda: "one again") == "one again"

    @pytest.mark.parametrize("first", ["len", "get", "discard"])
    def test_the_states_of_a_graph_go_with_the_graph(self, first: str) -> None:
        """They are dropped at the next use of the store, whichever it is."""
        states: SearchStates[str] = SearchStates(8)
        kept, dropped = line_graph("kept"), line_graph("dropped")
        for key in "abc":
            states.get(dropped, key, lambda key=key: key)
        states.get(kept, "a", lambda: "kept")
        assert len(states) == 4 and len(states._watches) == 2
        del dropped
        gc.collect()
        if first == "get":
            assert states.get(kept, "b", lambda: "b") == "b" and len(states._states) == 2
        elif first == "discard":
            states.discard(kept, "b")
            assert len(states._states) == 1
        assert len(states) == len(states._states) == (2 if first == "get" else 1)
        assert states.get(kept, "a", lambda: "made again") == "kept" and len(states._watches) == 1

    def test_a_store_that_is_collected_before_its_graph_leaves_the_graph_alone(self) -> None:
        graph = line_graph()
        states: SearchStates[str] = SearchStates(2)
        states.get(graph, "a", lambda: "a")
        del states
        gc.collect()
        del graph
        gc.collect()  # the graph's callback finds no store

    def test_a_discarded_state_is_made_again(self) -> None:
        states: SearchStates[str] = SearchStates(2)
        graph, other = line_graph(), line_graph("other")
        states.get(graph, "a", lambda: "a")
        states.discard(graph, "a")
        states.discard(graph, "never made")
        states.discard(other, "a")  # a graph the store has never seen
        assert len(states) == 0 and states.get(graph, "a", lambda: "made again") == "made again"

    def test_a_bound_of_zero_keeps_nothing(self) -> None:
        states: SearchStates[str] = SearchStates(0)
        graph = line_graph()
        assert states.get(graph, "a", lambda: "a") == "a"
        assert states.get(graph, "a", lambda: "made again") == "made again" and len(states) == 0

    @pytest.mark.parametrize("bound", [-1, 1.5, True, "8"])
    def test_the_bound_is_a_non_negative_integer(self, bound: Any) -> None:
        with pytest.raises(ValueError, match="max_states must be an integer >= 0"):
            SearchStates(bound)


# --- Step 3: which requests are answered from a kept state --------------------------------------------------------


def views() -> list[tuple[str, TrafficView, dict[str, Node]]]:
    """The built-in views over the layout-built mesh: free flow and an activated reservation controller."""
    graph, nodes = built_mesh()
    view, by_id = reservation_view(mesh()[0])
    return [("free", free_view(graph), nodes), ("reservation", view, by_id)]


def states_of(router: Any) -> int:
    return len(router._states)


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

    def test_a_request_with_something_to_avoid_is_searched_as_today(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        router = ShortestDistanceRouter()
        route = ask(router, view, n["N00"], n["N44"], agv=None, avoid=frozenset({n["N11"]}))
        assert route is not None and n["N11"] not in route.nodes and states_of(router) == 0

    def test_a_graph_written_by_hand_is_searched_as_today(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        graph, nodes = mesh()
        router = ShortestDistanceRouter()
        hand = free_view(graph)
        assert ask(router, hand, nodes[0], nodes[-1], agv=None) is not None
        assert states_of(router) == 0

    def test_a_view_that_is_not_built_in_is_searched_as_today(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        """A route by length reads only ``view.graph``, so the routes are equal whether a state is used or not: the
        count of states shows it is not, for a wrapper and for a subclass of the view's own class."""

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
        assert states_of(router) == 0
        ask(router, view, n["N00"], n["N44"], agv=None)
        assert states_of(router) == 1

    def test_an_origin_that_is_an_equal_copy_is_searched_as_today(
        self, kind: str, view: TrafficView, n: dict[str, Node]
    ) -> None:
        """A copy's route starts with the copy, as today; it is never answered from the state of the graph's own node,
        before or after that state exists."""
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

    def test_astar_is_searched_as_today(self, kind: str, view: TrafficView, n: dict[str, Node]) -> None:
        router = ShortestDistanceRouter("astar")
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=None)
        assert states_of(router) == 0

    def test_the_algorithm_is_read_at_each_request(self, kind: str, view: TrafficView, n: dict[str, Node]) -> None:
        router = ShortestDistanceRouter()
        ask(router, view, n["N00"], n["N22"], agv=None)
        router.algorithm = "astar"
        for destination in n.values():
            ask(router, view, n["N00"], destination, agv=None)
            ask(router, view, n["N11"], destination, agv=None)
        assert states_of(router) == 1  # A* used none, and made none
        router.algorithm = "dijkstra"
        ask(router, view, n["N00"], n["N44"], agv=None)
        assert states_of(router) == 1
        later = ShortestDistanceRouter("astar")
        later.algorithm = "dijkstra"
        ask(later, view, n["N00"], n["N44"], agv=None)
        assert states_of(later) == 1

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
    assert routing._BY_LENGTH._states.max_states == 0


@pytest.mark.parametrize("router", [ShortestDistanceRouter, FastestRouter])
def test_a_bound_that_is_not_a_non_negative_integer_is_refused(router: Any) -> None:
    with pytest.raises(ValueError, match="max_states must be an integer >= 0"):
        router(max_states=-1)


def test_a_subclass_that_does_not_call_the_constructor_searches_as_today() -> None:
    """A user's subclass with its own constructor still routes; it keeps no state."""

    class Own(ShortestDistanceRouter):
        def __init__(self) -> None:
            self.algorithm = "dijkstra"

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
        assert states_of(router) == 1 and states_of(routing._BY_LENGTH) == 0
        ask(router, view, n["N00"], n["N00"], agv=None)
        assert states_of(router) == 1

    def test_the_same_node_with_something_to_avoid(self) -> None:
        """Routed by length with `avoid` ignored, as today; not from a state."""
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

    def test_the_by_length_router_keeps_nothing_across_fastest_routers(self) -> None:
        graph, n = built_mesh()
        view = free_view(graph)
        one, two = FastestRouter(), FastestRouter(max_states=0)
        for destination in n.values():
            ask(one, view, n["N00"], destination, agv=None)
            ask(two, view, n["N00"], destination, agv=None)
        assert states_of(one) == 1 and states_of(two) == 0 and states_of(routing._BY_LENGTH) == 0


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


# --- the four conditions, directly ---------------------------------------------------------------------------------


def test_reusable_holds_the_four_conditions() -> None:
    graph, n = built_mesh()
    view = free_view(graph)
    request = RouteRequest(None, n["N00"], n["N44"])
    assert reusable(graph, request, view)
    assert not reusable(graph, dataclasses.replace(request, avoid=frozenset({n["N11"]})), view)
    assert not reusable(graph, dataclasses.replace(request, origin=copy(n["N00"])), view)
    assert not reusable(graph, dataclasses.replace(request, origin=Node("outside", 9.0, 9.0)), view)
    hand, nodes = mesh()
    assert not reusable(hand, RouteRequest(None, nodes[0], nodes[1]), free_view(hand))
    assert not reusable(graph, request, SimpleNamespace(graph=graph))  # type: ignore[arg-type]
    assert not reusable(graph, request, type("Sub", (_FreeFlowView,), {})(None))  # type: ignore[arg-type]
    reservation, _ = reservation_view(mesh()[0])
    assert type(reservation) is ReservationView
    resolved = reservation.graph
    origin = next(node for node in resolved.nodes if node.id == "N00")
    assert reusable(resolved, RouteRequest(None, origin, origin), reservation)


# --- (e): what can be raised inside a continued search -------------------------------------------------------------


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
    the router, and the next request searches from the start and answers as today."""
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
        ShortestDistanceRouter("astar", max_states=7),
        FastestRouter(max_states=5),
        CongestionAwareRouter(base=ShortestDistanceRouter(max_states=3), wait_weight=0.0),
        CongestionAwareRouter(),
    ]


def stores(router: Any) -> list[SearchStates[Any]]:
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
            astar = isinstance(router, ShortestDistanceRouter) and router.algorithm == "astar"
            assert [len(store) for store in stores(router)] == [
                0 if astar else min(len(n), store.max_states) for store in stores(router)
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
        if isinstance(router, ShortestDistanceRouter):
            assert clone.algorithm == router.algorithm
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
    states: SearchStates[str] = SearchStates(2)
    with pytest.raises(AttributeError):
        states.max_states = 1  # type: ignore[misc]
    assert states.max_states == 2


# --- the cost of a route kept from a search is that of the whole path, as today -------------------------------------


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
