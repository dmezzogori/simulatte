"""The idle search that examines its candidates in ranked order, against a frozen copy of the plain loop.

``idle_search_oracle.py`` holds the plain ``standard_target`` and the wrapper that, at every call of the library's
search in a run, calls both and fails on a different answer. These tests show that the wrapper reaches every call and
detects each kind of difference; then they compare the two functions on hand-built scenes with the node expected written
out, count what the ranked search asks of the router, the controller, the view and user callables, and run the wrapper
on random worlds.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

import pytest

from simulatte.intralogistics import travel
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.network import Claim
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import (
    CongestionAwareRouter,
    FastestRouter,
    Route,
    RouteRequest,
    ShortestDistanceRouter,
)
from simulatte.intralogistics.traffic import TrafficView
from simulatte.intralogistics.travel import standard_target
from tests.intralogistics import random_worlds
from tests.intralogistics.idle_search_oracle import (
    IDLE_VARIANTS,
    CheckedSearches,
    SearchMismatch,
    checked_idle_worlds,
    oracle_standard_target,
    orders,
)
from tests.intralogistics.random_worlds import ROUTERS, run_world, world_spec
from tests.intralogistics.test_idle_traffic import bay_line, charger_fork, lane, mission_world
from tests.intralogistics.test_travel import star
from tests.intralogistics.traffic_support import TravelWorld, build, fake_hooks, line, world
from tests.intralogistics.traffic_support import World as Declared

SEEDS = range(9920500, 9920550)
"""The worlds of the standing check: 50 fresh seeds under ``ReservationController``, each with one of the three routers
in turn (:func:`router_of`), so that the file stays within about a minute."""
WITHOUT_SEARCHES = (9920517, 9920524)
"""The worlds of the sample in which the search is not called under any of the three routers."""
FIVE = list(SEEDS)[1:6]
"""Five worlds of the sample for the checks that run each world twice."""
LIGHT = 9920501
"""A world of the sample that runs in well under a second with searches under every variant, for the variants."""
DECIDING = [
    (9938762, "congestion", "the roomy fallback takes a node whose last segment a pending claim names"),
    (9938831, "fastest", "the node id decides between passing candidates of equal rank and cost"),
    (9938786, "shortest", "a generic search takes a node whose last leg needs a zone or corridor held against it"),
]
"""Worlds in which a rule of the search decides a result, found among 9938600 to 9938999 with each of the three
routers by running the search with the rule broken under the checking wrapper."""
PRIORITY = [seed for seed in SEEDS if world_spec(seed).priority][:3]
"""Worlds whose controller has a ``priority_fn``."""
TWO_FLEETS = [seed for seed in SEEDS if len(world_spec(seed).fleets) == 2][:3]
"""A router can be shared only by the fleets of a world that has two."""


# --- scenes ---------------------------------------------------------------------------------------------------------


def fan(env: Any, **network: Any) -> Declared:
    """``X`` with three neighbours 10 m away, ``P``, ``Q`` and ``T`` (in node order; equal in cost, so ``P`` ranks
    first by id), ``FAR`` 10 m behind ``P`` and ``Z`` in no arc."""
    return build(
        env,
        [("X", 0, 0), ("P", 10, 0), ("Q", 0, 10), ("T", 0, -10), ("FAR", 20, 0), ("Z", 99, 99)],
        [("X", "P"), ("X", "Q"), ("X", "T"), ("P", "FAR")],
        **network,
    )


FULL_ZONE = {"zones": {"z": {"members": ["P", "FAR"], "capacity": 1}}}
"""On :func:`fan`, with an AGV on ``FAR``: the zone is full, so the first claim of the way to ``P`` is inadmissible."""


def fan_world(agvs: dict[str, str] | None = None, *, router: Any = None, **options: Any) -> TravelWorld:
    """``M`` on ``X`` of :func:`fan` (and the AGVs of `agvs`); `options` are the network's (``zones``, ``capacities``)
    and, under ``controller``, the controller's."""
    controller = options.pop("controller", {})
    return world(
        lambda env: fan(env, **options),
        {"M": "X", **(agvs or {})},
        router=router,
        derive_corridors=False,
        hold_back_dead_ends=False,
        **controller,
    )


def search(host: Any, agv: AGV, **options: Any) -> Node | None:
    """The library's search, asserted to give the oracle's node (by identity)."""
    found = standard_target(host, agv, **options)
    assert found is oracle_standard_target(host.fleet, agv, **options)
    return found


class Forwarding:
    """A router of no built-in type that forwards every request to `inner`, changing the answer for `odd` (a
    destination id) by `change`."""

    def __init__(self, inner: Any, odd: str = "", change: Callable[[Route], Route] | None = None) -> None:
        self.inner = inner
        self.odd = odd
        self.change = change

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        found = self.inner.route(request, view)
        if found is not None and self.change is not None and request.destination.id == self.odd:
            return self.change(found)
        return found


class Neighbours:
    """A router of its own: the one-arc route to a neighbour of the origin, its length as the cost; None elsewhere."""

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        origin, destination = request.origin, request.destination
        if view.graph.arc_between(origin, destination) is None:
            return None
        return Route((origin, destination), view.length(origin, destination))


class SubRouter(ShortestDistanceRouter):
    """A subclass of a built-in router that changes nothing."""


class Float(float):
    """A subclass of ``float``: not exactly a float, so its cost does not order."""


class Int(int):
    """A subclass of ``int``: not exactly an int, so its cost does not order."""


def row(env: Any, **network: Any) -> Declared:
    """``X - P - FAR - Y`` along a row, 10 m apart."""
    return build(
        env,
        [("X", 0, 0), ("P", 10, 0), ("FAR", 20, 0), ("Y", 30, 0)],
        [("X", "P"), ("P", "FAR"), ("FAR", "Y")],
        **network,
    )


def row_world(agvs: dict[str, str], **network: Any) -> TravelWorld:
    """``M`` on ``X`` of :func:`row` (and the AGVs of `agvs`); no corridors, no hold-back."""
    return world(lambda env: row(env, **network), {"M": "X", **agvs}, derive_corridors=False, hold_back_dead_ends=False)


class OtherGraph:
    """A view that forwards everything to another but shows `graph`, a graph other than the fleet's."""

    def __init__(self, view: TrafficView, graph: LayoutGraph) -> None:
        self._view = view
        self._graph = graph

    @property
    def graph(self) -> LayoutGraph:
        return self._graph

    def __getattr__(self, name: str) -> Any:
        return getattr(self._view, name)

    def length(self, u: Node, v: Node) -> float:
        return self._graph.length(u, v)


@contextmanager
def logged(monkeypatch: pytest.MonkeyPatch, router_type: type) -> Iterator[list[Any]]:
    """A log of the calls of ``router_type.route`` and of ``travel._check_route``, each with the destination id; the
    class's method is replaced on the class, so a router of that type keeps its type."""
    log: list[Any] = []
    route, check = router_type.route, travel._check_route

    def logged_route(self: Any, request: RouteRequest, view: TrafficView) -> Route | None:
        log.append(("route", request.destination.id))
        return route(self, request, view)

    def logged_check(fleet: Any, found: Route, origin: Node, destination: Node) -> None:
        log.append(("check", destination.id))
        check(fleet, found, origin, destination)

    with monkeypatch.context() as patch:
        patch.setattr(router_type, "route", logged_route)
        patch.setattr(travel, "_check_route", logged_check)
        yield log


class RecordingView:
    """A view that forwards everything to the controller's own and appends its calls of ``resources``, ``blockers`` and
    ``admissible`` to `calls` (ids only); with `fail`, a call of ``blockers`` for that ``(u, v)`` raises."""

    def __init__(self, view: TrafficView, calls: list[Any], fail: tuple[str, str] | None = None) -> None:
        self._view = view
        self._calls = calls
        self._fail = fail

    def __getattr__(self, name: str) -> Any:
        return getattr(self._view, name)

    def resources(self, u: Node, v: Node) -> Any:
        self._calls.append(("resources", u.id, v.id))
        return self._view.resources(u, v)

    def blockers(self, agv: AGV, u: Node, v: Node) -> Any:
        self._calls.append(("blockers", agv.id, u.id, v.id))
        if self._fail == (u.id, v.id):
            raise LookupError(f"blockers of {u.id} -> {v.id}")
        return self._view.blockers(agv, u, v)

    def admissible(self, agv: AGV, claim: Claim) -> bool:
        self._calls.append(("admissible", agv.id, tuple((item.resource.id, item.direction) for item in claim.items)))
        return self._view.admissible(agv, claim)


# --- the wrapper ----------------------------------------------------------------------------------------------------


class TestCheckedSearches:
    def test_it_reaches_every_binding_of_the_library_and_restores_them(self) -> None:
        library = travel.standard_target
        with CheckedSearches() as checked:
            assert checked.bindings == ["simulatte.intralogistics.travel"]
            assert travel.standard_target is checked
        assert travel.standard_target is library

    def test_an_answer_like_the_oracles_is_returned_and_counted(self) -> None:
        w = fan_world()
        with CheckedSearches() as checked:
            assert travel.standard_target(w.fleet.executor, w.agvs["M"], idle=True, purpose="make_way") is w.nodes["P"]
            assert travel.standard_target(w.fleet.executor, w.agvs["M"], exclude=tuple(w.nodes.values())) is None
        assert (checked.searches, checked.none, checked.unordered, checked.raised) == (2, 1, 0, 0)
        assert checked.by_purpose == {"make_way": 1, "step_aside": 1}

    @pytest.mark.parametrize(
        ("wrong", "problem"),
        [
            (lambda host, agv, **options: None, "the search found no node, the oracle found P"),
            (lambda host, agv, **options: host.fleet.graph.nodes[2], "the search found Q, the oracle found P"),
            (lambda host, agv, **options: Node("P", 10, 0), "the search found P, the oracle found P"),
            (lambda host, agv, **options: 1 / 0, "the search raised ZeroDivisionError"),
        ],
        ids=["none", "other-node", "equal-copy", "raised"],
    )
    def test_another_answer_is_a_mismatch(self, wrong: Callable[..., Any], problem: str) -> None:
        w = fan_world()
        with CheckedSearches(search=wrong) as checked, pytest.raises(SearchMismatch, match=problem):
            travel.standard_target(w.fleet.executor, w.agvs["M"])
        assert len(checked.differences) == 1

    def test_exceptions_of_one_type_are_the_same_answer_whatever_their_message(self) -> None:
        router = Forwarding(ShortestDistanceRouter(), "P", lambda found: Route(found.nodes[:1], found.cost))
        w = fan_world(router=router)

        def other_message(host: Any, agv: AGV, **options: Any) -> Node | None:
            raise ValueError("another message")

        with CheckedSearches(search=other_message) as checked, pytest.raises(ValueError, match="another message"):
            travel.standard_target(w.fleet.executor, w.agvs["M"])
        assert (checked.raised, checked.differences) == (1, [])

        def other_type(host: Any, agv: AGV, **options: Any) -> Node | None:
            raise LookupError("does not end at P")

        with CheckedSearches(search=other_type), pytest.raises(SearchMismatch, match="the oracle raised ValueError"):
            travel.standard_target(w.fleet.executor, w.agvs["M"])

    def test_a_call_the_oracle_does_not_make_is_a_mismatch(self) -> None:
        w = fan_world()
        calls: list[Any] = []

        def extra(host: Any, agv: AGV, **options: Any) -> Node | None:
            calls.append(("admissible", "M", ()))
            return standard_target(host, agv, **options)

        with CheckedSearches(search=extra, calls=calls), pytest.raises(SearchMismatch, match="calls the oracle"):
            travel.standard_target(w.fleet.executor, w.agvs["M"])

    def test_a_change_of_state_is_a_mismatch(self) -> None:
        w = fan_world()

        def changing(host: Any, agv: AGV, **options: Any) -> Node | None:
            host.fleet.traffic_controller._revision += 1
            return standard_target(host, agv, **options)

        with CheckedSearches(search=changing, pure=True), pytest.raises(SearchMismatch, match="changed the state"):
            travel.standard_target(w.fleet.executor, w.agvs["M"])

    def test_it_is_used_as_a_context_manager(self) -> None:
        w = fan_world()
        with pytest.raises(AssertionError, match="context manager"):
            CheckedSearches()(w.fleet.executor, w.agvs["M"])

    def test_orders_admits_exact_floats_other_than_nan_and_exact_ints(self) -> None:
        class Float(float):
            pass

        assert [orders(c) for c in (1.5, -0.0, math.inf, 3, 10**400)] == [True] * 5
        assert [orders(c) for c in (math.nan, None, "1", Decimal(1), True, Float(1.0))] == [False] * 6

    def test_a_variant_is_one_of_those_named(self) -> None:
        with pytest.raises(ValueError, match=r"unknown variants \['ranked'\]"):
            list(checked_idle_worlds([FIVE[0]], variants=("ranked",)))


# --- hand-built scenes, each against the oracle and the node expected ----------------------------------------------


class TestScenes:
    @pytest.mark.parametrize("idle", [False, True])
    def test_the_cheapest_fails_and_the_second_passes(self, idle: bool) -> None:
        """P (10 m, first by id) lies in the full zone: without `idle` its first claim is inadmissible, with `idle` the
        blockers filter refuses it first. Q is next."""
        w = fan_world({"B": "FAR"}, **FULL_ZONE)
        assert search(w.fleet.executor, w.agvs["M"], idle=idle) is w.nodes["Q"]

    def test_the_cheapest_fails_the_pending_claim_filter_of_its_last_leg(self) -> None:
        """C on the two-slot node P waits for X, which M holds: its pending claim names the segment X~P, the last leg
        of the way to P. An idle M does not take P; a generic search does."""
        w = fan_world({"C": "P"}, capacities={"P": 2})
        c = w.agvs["C"]
        route = (w.nodes["P"], w.nodes["X"])
        request = w.controller.request(c, w.controller.next_claim(c, route, 0), fake_hooks(route))
        assert not request.granted
        assert search(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["Q"]
        assert search(w.fleet.executor, w.agvs["M"]) is w.nodes["P"]

    def test_equal_costs_the_node_id_decides_and_exclude_is_never_taken(self) -> None:
        w = fan_world()
        m, n = w.agvs["M"], w.nodes
        assert search(w.fleet.executor, m) is n["P"]
        assert search(w.fleet.executor, m, exclude=(n["P"],)) is n["Q"]
        assert search(w.fleet.executor, m, exclude=[n["P"], n["Q"]]) is n["T"]

    def test_equal_costs_the_node_id_decides_not_the_node_order(self) -> None:
        """B comes before A in node order, both 10 m from X: A is taken, with and without `idle`."""
        w = world(
            lambda env: build(env, [("X", 0, 0), ("B", 10, 0), ("A", 0, 10)], [("X", "B"), ("X", "A")]), {"M": "X"}
        )
        assert [node.id for node in w.fleet.graph.nodes] == ["X", "B", "A"]
        assert search(w.fleet.executor, w.agvs["M"]) is w.nodes["A"]
        assert search(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["A"]

    def test_a_parking_node_dearer_than_a_plain_node_wins(self) -> None:
        m = mission_world(lane, {"A": "M"}, parking={"PA": ("FAR", 1)})
        assert search(m.fleet.executor, m.agvs["A"], idle=True) is m.nodes["FAR"]  # 25 m against 10 m to D, S and SIDE
        assert search(m.fleet.executor, m.agvs["A"]) is m.nodes["D"]

    def test_roomy_looks_at_service_nodes_with_room(self) -> None:
        m = mission_world(charger_fork, {"A": "Q"}, sources={"WP": "P"}, sinks={"WQ": "Q"}, chargers={"CS": ("CH", 2)})
        a = m.agvs["A"]
        assert search(m.fleet.executor, a, idle=True, purpose="rest") is None
        assert search(m.fleet.executor, a, idle=True, purpose="rest", roomy=True) is m.nodes["CH"]

    def test_roomy_may_arrive_over_a_segment_a_pending_claim_names(self) -> None:
        """A on BAY; B's pending claim from X to BAY names CH~Y, the last segment of A's way to the two-slot charger
        node CH. The strict search refuses CH, the fallback takes it (``bay_line`` of ``test_idle_traffic``)."""
        m = mission_world(bay_line, {"A": "BAY", "B": "X"}, sinks={"WW": "W", "WB": "BAY"}, chargers={"CS": ("CH", 2)})
        nodes, controller = m.nodes, m.controller
        b = m.agvs["B"]
        route = tuple(nodes[name] for name in ("X", "CH", "Y", "BAY"))
        controller.request(b, controller.next_claim(b, route, 0), fake_hooks(route))
        assert controller.view.pending(controller.network.segment(nodes["CH"], nodes["Y"])) == 1
        options: dict[str, Any] = {"concerned": (b,), "idle": True, "purpose": "make_way"}
        assert search(m.fleet.executor, m.agvs["A"], **options) is None
        assert search(m.fleet.executor, m.agvs["A"], roomy=True, **options) is nodes["CH"]

    def test_the_blockers_filter_counts_zones_and_corridors_not_segments(self) -> None:
        """P and FAR have two slots; B on FAR holds the segment FAR~P towards P (a granted claim), which blocks M's
        way from P to FAR. P is excluded. The blockers filter of an idle search ignores a segment (the first claim,
        X to P, does not need it), so FAR is taken."""
        w = row_world({"B": "FAR"}, capacities={"P": 2, "FAR": 2})
        b, n, controller = w.agvs["B"], w.nodes, w.controller
        route = (n["FAR"], n["P"])
        assert controller.request(b, controller.next_claim(b, route, 0), fake_hooks(route)).granted
        blocked = controller.view.blockers(w.agvs["M"], n["P"], n["FAR"])
        assert [resource.id for resource, _ in blocked] == [controller.network.segment(n["P"], n["FAR"]).id]
        assert search(w.fleet.executor, w.agvs["M"], idle=True, exclude=(n["P"],)) is n["FAR"]

    def test_the_pending_claim_filter_reads_the_last_leg_only(self) -> None:
        """C on the two-slot node P waits for X, which M holds: its pending claim names X~P, the first leg of M's way to
        FAR, not the last. FAR is taken."""
        w = row_world({"C": "P"}, capacities={"P": 2})
        c, n, controller = w.agvs["C"], w.nodes, w.controller
        route = (n["P"], n["X"])
        assert not controller.request(c, controller.next_claim(c, route, 0), fake_hooks(route)).granted
        assert search(w.fleet.executor, w.agvs["M"], idle=True, exclude=(n["P"],)) is n["FAR"]

    @pytest.mark.parametrize(("idle", "expected"), [(False, "FAR"), (True, None)])
    def test_the_blockers_filter_applies_only_with_idle(self, idle: bool, expected: str | None) -> None:
        """The zone of FAR and Y is full (B on Y): the last leg to FAR enters it, the first claim (X to P) does not. A
        generic search takes FAR; an idle one does not."""
        w = row_world({"B": "Y"}, zones={"z": {"members": ["FAR", "Y"], "capacity": 1}})
        found = search(w.fleet.executor, w.agvs["M"], idle=idle, exclude=(w.nodes["P"],))
        assert found is (None if expected is None else w.nodes[expected])

    @pytest.mark.parametrize(("capacity", "expected"), [(1, "Q"), (2, "P")])
    def test_a_node_ahead_of_a_concerned_agv_needs_room(self, capacity: int, expected: str) -> None:
        w, nodes = star(capacity)
        m, c = w.agvs["M"], w.agvs["C"]
        assert search(w.fleet.executor, m, concerned=(c,)) is nodes[expected]
        assert search(w.fleet.executor, m, concerned=(c,), idle=True, purpose="make_way") is nodes[expected]

    @pytest.mark.parametrize("idle", [False, True])
    def test_no_candidate_passes(self, idle: bool) -> None:
        """N1 is the only candidate with a route, and the zone that holds it is full."""
        w = world(
            lambda env: line(env, 3, zones={"z": {"members": ["N1", "N2"], "capacity": 1}}),
            {"A": "N0", "B": "N2"},
            derive_corridors=False,
            hold_back_dead_ends=False,
        )
        assert search(w.fleet.executor, w.agvs["A"], idle=idle) is None

    def test_no_candidate_has_a_route(self, monkeypatch: pytest.MonkeyPatch) -> None:
        w = world(
            lambda env: build(env, [("X", 0, 0), ("Y", 10, 0), ("Z", 99, 99)], [("X", "Y")]),
            {"M": "X", "B": "Y"},
        )
        with logged(monkeypatch, ShortestDistanceRouter) as log:
            assert search(w.fleet.executor, w.agvs["M"]) is None
        assert log == [("route", "Z"), ("route", "Z")]  # asked by the search and by the oracle, never checked

    @pytest.mark.parametrize("scene", ["zone", "pending"])
    def test_the_search_changes_no_state(self, scene: str) -> None:
        """Around one search, the controller's counters, queue, pending claims and holdings and every entity's state
        are what they were, for both functions (the wrapper compares them after each)."""
        if scene == "zone":
            w = fan_world({"B": "FAR"}, **FULL_ZONE)
        else:
            w = fan_world({"C": "P"}, capacities={"P": 2})
            c, route = w.agvs["C"], (w.nodes["P"], w.nodes["X"])
            w.controller.request(c, w.controller.next_claim(c, route, 0), fake_hooks(route))
        with CheckedSearches(pure=True) as checked:
            travel.standard_target(w.fleet.executor, w.agvs["M"], idle=True)
            travel.standard_target(w.fleet.executor, w.agvs["M"])
        assert (checked.searches, checked.differences) == (2, [])


# --- what the ranked search asks of routers, views and user callables -----------------------------------------------


class TestRouters:
    @pytest.mark.parametrize("router_type", [ShortestDistanceRouter, FastestRouter, CongestionAwareRouter])
    def test_a_built_in_routers_routes_are_checked_only_when_examined(
        self, monkeypatch: pytest.MonkeyPatch, router_type: type
    ) -> None:
        """Every candidate is routed first, in node order; then P (cheapest, inadmissible) and Q (passes) are checked
        and examined, T is not."""
        w = fan_world({"B": "FAR"}, router=router_type(), **FULL_ZONE)
        with logged(monkeypatch, router_type) as log:
            assert standard_target(w.fleet.executor, w.agvs["M"]) is w.nodes["Q"]
        routed = [("route", node) for node in ("P", "Q", "T", "Z")]
        assert log == [*routed, ("check", "P"), ("check", "Q")]

    def test_a_built_in_routers_route_is_checked_before_the_filters_of_its_candidate(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An idle search: P fails the blockers filter (the full zone), Q passes. Each examined route is checked before
        any filter reads the view for its candidate."""
        w = fan_world({"B": "FAR"}, **FULL_ZONE)
        with logged(monkeypatch, ShortestDistanceRouter) as log:
            monkeypatch.setattr(w.controller, "view", RecordingView(w.controller.view, log))
            assert standard_target(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["Q"]
        examined = log[[entry[0] for entry in log].index("check") :]
        assert [entry[:2] for entry in examined] == [
            ("check", "P"),
            ("resources", "X"),
            ("blockers", "M"),
            ("check", "Q"),
            ("resources", "X"),
            ("blockers", "M"),
            ("admissible", "M"),
        ]
        assert [entry[-1] for entry in examined if entry[0] in ("resources", "blockers")] == ["P", "P", "Q", "Q"]

    def test_a_view_that_shows_another_graph_has_every_route_checked_as_it_comes(self) -> None:
        """The view's graph has one arc more than the fleet's, X to Z: the built-in router's route to Z is no path of
        the fleet's graph. Its routes are checked as they come, so the search raises at Z, last in node order, as
        the plain loop does, though P ranks first and passes."""
        w = fan_world()
        nodes = list(w.fleet.graph.nodes)
        by = {node.id: node for node in nodes}
        links = [("X", "P"), ("X", "Q"), ("X", "T"), ("P", "FAR"), ("X", "Z")]  # those of `fan`, and X to Z
        w.controller.view = OtherGraph(w.controller.view, LayoutGraph(nodes, [Arc(by[a], by[b]) for a, b in links]))
        with pytest.raises(ValueError) as plain:
            oracle_standard_target(w.fleet, w.agvs["M"])
        with pytest.raises(ValueError) as ranked:
            standard_target(w.fleet.executor, w.agvs["M"])
        assert str(ranked.value) == str(plain.value)

    @pytest.mark.parametrize(
        "make",
        [SubRouter, lambda: Forwarding(ShortestDistanceRouter()), Neighbours],
        ids=["subclass", "wrapper", "own"],
    )
    def test_any_other_routers_routes_are_checked_as_they_come(
        self, monkeypatch: pytest.MonkeyPatch, make: Callable[[], Any]
    ) -> None:
        router = make()
        w = fan_world({"B": "FAR"}, router=router, **FULL_ZONE)
        with logged(monkeypatch, type(router)) as log:
            assert search(w.fleet.executor, w.agvs["M"]) is w.nodes["Q"]
        once = [("route", "P"), ("check", "P"), ("route", "Q"), ("check", "Q"), ("route", "T"), ("check", "T")]
        once.append(("route", "Z"))
        assert log[: len(once)] == once  # the search's own calls, before the oracle's

    @pytest.mark.parametrize("odd", ["P", "Q", "T"], ids=["cheapest", "winner", "after-the-winner"])
    def test_an_invalid_route_of_a_custom_router_raises_as_in_the_oracle_wherever_it_ranks(self, odd: str) -> None:
        router = Forwarding(ShortestDistanceRouter(), odd, lambda found: Route(found.nodes[:1], found.cost))
        w = fan_world({"B": "FAR"}, router=router, **FULL_ZONE)
        with pytest.raises(ValueError) as plain:
            oracle_standard_target(w.fleet, w.agvs["M"])
        with pytest.raises(ValueError) as ranked:
            standard_target(w.fleet.executor, w.agvs["M"])
        assert (
            str(ranked.value)
            == str(plain.value)
            == (f"Forwarding returned an invalid route from X to {odd}: it does not end at {odd}")
        )

    @pytest.mark.parametrize(
        ("cost", "unordered"),
        [
            (math.nan, True),
            (None, True),
            ("far", True),
            (Decimal(10), True),
            (Decimal("NaN"), True),
            (True, True),
            (Float(10.0), True),
            (Int(10), True),
            (math.inf, False),
            (-0.0, False),
            (10, False),
        ],
        ids=[
            "nan",
            "none",
            "str",
            "decimal",
            "decimal-nan",
            "bool",
            "float-subclass",
            "int-subclass",
            "inf",
            "minus-zero",
            "int",
        ],
    )
    @pytest.mark.parametrize("odd", ["P", "T"], ids=["fails", "passes"])
    def test_a_cost_that_does_not_order_is_compared_only_among_candidates_that_pass(
        self, monkeypatch: pytest.MonkeyPatch, cost: Any, unordered: bool, odd: str
    ) -> None:
        """P is inadmissible, Q and T pass. With a cost that does not order on one candidate (NaN, or not exactly a
        float or an int), every routed candidate reaches the admissibility test, in node order, and the answer (or the
        exception) is the plain loop's; with one that orders, the search stops at the first candidate that passes."""
        router = Forwarding(ShortestDistanceRouter(), odd, lambda found: Route(found.nodes, cost))
        w = fan_world({"B": "FAR"}, router=router, **FULL_ZONE)
        calls: list[Any] = []
        monkeypatch.setattr(w.controller, "view", RecordingView(w.controller.view, calls))
        with CheckedSearches(calls=calls) as checked:
            try:
                travel.standard_target(w.fleet.executor, w.agvs["M"])
            except (TypeError, ArithmeticError):
                pass  # raised by both: a cost that does not order compared with another among those that pass
        assert (checked.searches, checked.unordered, checked.differences) == (1, int(unordered), [])
        examined = sum(1 for call in calls if call[0] == "admissible")
        plain = 3  # P, Q and T
        if unordered:
            assert checked.observed["ranked"] == checked.observed["oracle"]
            assert examined == 2 * plain
        else:
            assert checked.observed["ranked"] < checked.observed["oracle"]
            assert examined < 2 * plain


class TestUserCallables:
    def test_priority_fn_is_called_for_fewer_candidates_never_for_a_new_one(self) -> None:
        calls: list[Any] = []

        def priority(agv: AGV) -> float:
            calls.append(("priority", agv.id))
            return 0.0

        w = fan_world(controller={"priority_fn": priority})
        with CheckedSearches(calls=calls) as checked:
            assert travel.standard_target(w.fleet.executor, w.agvs["M"]) is w.nodes["P"]
        assert checked.observed == {"ranked": 1, "oracle": 4}  # P; the plain loop P, Q, T and FAR

    @pytest.mark.parametrize(("raises_at", "ranked_raises"), [(1, True), (2, False)])
    def test_a_raising_priority_fn_raises_only_if_reached(self, raises_at: int, ranked_raises: bool) -> None:
        """In the plain loop every routed candidate reaches the admissibility test; the ranked search stops at P, which
        passes."""
        count = [0]

        def priority(agv: AGV) -> float:
            count[0] += 1
            if count[0] == raises_at:
                raise RuntimeError("priority")
            return 0.0

        w = fan_world(controller={"priority_fn": priority})
        with pytest.raises(RuntimeError):
            oracle_standard_target(w.fleet, w.agvs["M"])
        count[0] = 0
        if ranked_raises:
            with pytest.raises(RuntimeError):
                standard_target(w.fleet.executor, w.agvs["M"])
        else:
            assert standard_target(w.fleet.executor, w.agvs["M"]) is w.nodes["P"]
        assert count[0] == 1

    def test_a_custom_view_is_read_for_fewer_candidates_never_for_a_new_one(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        w = fan_world()
        calls: list[Any] = []
        monkeypatch.setattr(w.controller, "view", RecordingView(w.controller.view, calls))
        with CheckedSearches(calls=calls) as checked:
            assert travel.standard_target(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["P"]
        assert checked.observed == {"ranked": 3, "oracle": 4 * 3}  # resources, blockers, admissible: P; P, Q, T, FAR

    @pytest.mark.parametrize(("fail", "ranked_raises"), [(("X", "P"), True), (("X", "T"), False)])
    def test_a_raising_view_raises_only_for_an_examined_candidate(
        self, monkeypatch: pytest.MonkeyPatch, fail: tuple[str, str], ranked_raises: bool
    ) -> None:
        """The plain loop reaches every routed candidate, so it raises for P and for T; the ranked search examines P
        only."""
        w = fan_world()
        view = w.controller.view
        monkeypatch.setattr(w.controller, "view", RecordingView(view, [], fail))
        with pytest.raises(LookupError):
            oracle_standard_target(w.fleet, w.agvs["M"], idle=True)
        if ranked_raises:
            with pytest.raises(LookupError):
                standard_target(w.fleet.executor, w.agvs["M"], idle=True)
        else:
            assert standard_target(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["P"]

    def test_with_a_raising_view_the_ranked_search_reaches_a_candidate_the_plain_loop_does_not(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The documented difference when user code raises: T is a parking node and ranks first; the view raises
        for P, first in node order. The plain loop raises at P and never reads T's last leg; the ranked search reads it,
        takes T and never reaches P."""
        m = mission_world(fan, {"M": "X"}, parking={"PA": ("T", 1)}, controller_options={"derive_corridors": False})
        view, plain, ranked = m.controller.view, [], []
        monkeypatch.setattr(m.controller, "view", RecordingView(view, plain, ("X", "P")))
        with pytest.raises(LookupError):
            oracle_standard_target(m.fleet, m.agvs["M"], idle=True)
        monkeypatch.setattr(m.controller, "view", RecordingView(view, ranked, ("X", "P")))
        assert standard_target(m.fleet.executor, m.agvs["M"], idle=True) is m.nodes["T"]
        assert ("blockers", "M", "X", "T") in ranked and ("blockers", "M", "X", "T") not in plain
        assert ("blockers", "M", "X", "P") in plain and ("blockers", "M", "X", "P") not in ranked

    @pytest.mark.pause_coverage  # world runs: see TestWorlds
    @pytest.mark.parametrize("seed", PRIORITY[:2])
    def test_in_random_worlds_priority_fn_and_the_view_are_called_for_fewer_candidates(
        self, monkeypatch: pytest.MonkeyPatch, seed: int
    ) -> None:
        calls: list[Any] = []
        priority = random_worlds._priority

        def recording(agv: AGV) -> float:
            calls.append(("priority", agv.id))
            return priority(agv)

        class Recording(ReservationController):
            def __init__(self, **options: Any) -> None:
                super().__init__(**options)
                self.view = RecordingView(self.view, calls)  # type: ignore[assignment]

        monkeypatch.setattr(random_worlds, "_priority", recording)
        monkeypatch.setattr(random_worlds, "ReservationController", Recording)
        runs = list(checked_idle_worlds([seed], calls=calls))
        assert all(run.searches > 0 for run in runs)
        assert all(run.observed["ranked"] <= run.observed["oracle"] for run in runs)
        assert sum(run.observed["ranked"] for run in runs) < sum(run.observed["oracle"] for run in runs)

    @pytest.mark.pause_coverage  # world runs: see TestWorlds
    @pytest.mark.parametrize("seed", PRIORITY[:2])
    def test_a_priority_fn_of_the_agv_alone_gives_the_plain_loops_run_with_fewer_calls(
        self, monkeypatch: pytest.MonkeyPatch, seed: int
    ) -> None:
        """User code the checks reach must be a pure function of the model's state: the worlds' ``priority_fn``, a
        function of the AGV alone, gives the same record under each function, run alone (the wrapper calls both), and is
        called fewer times."""
        priority = random_worlds._priority
        counts = []
        records = []

        def plain_loop(host: Any, agv: AGV, **options: Any) -> Node | None:
            return oracle_standard_target(host.fleet, agv, **options)

        for function in (travel.standard_target, plain_loop):
            count = [0]

            def recording(agv: AGV, count: list[int] = count) -> float:
                count[0] += 1
                return priority(agv)

            with monkeypatch.context() as patch:
                patch.setattr(random_worlds, "_priority", recording)
                with bound(patch, function):
                    records.append(run_world(world_spec(seed)))
            counts.append(count[0])
        assert records[0] == records[1]
        assert 0 < counts[0] < counts[1]


@contextmanager
def bound(patch: pytest.MonkeyPatch, function: Callable[..., Any]) -> Iterator[None]:
    """`function` in place of the library's standard search, at its one binding (``travel``)."""
    patch.setattr(travel, "standard_target", function)
    yield


# --- random worlds ---------------------------------------------------------------------------------------------------


def calls_of(code: Any) -> tuple[Callable[[], int], Callable[[], None]]:
    """Count, independently of any binding, the calls of the function whose code object is `code`."""
    count = [0]
    previous = sys.getprofile()

    def profile(frame: Any, event: str, arg: Any) -> None:
        if event == "call" and frame.f_code is code:
            count[0] += 1

    sys.setprofile(profile)
    return (lambda: count[0]), (lambda: sys.setprofile(previous))


# These runs are whole simulations whose lines the rest of the suite covers: they run without coverage tracing
# (`pause_coverage`, see `tests/conftest.py`), which costs five times their time on the interpreters before 3.14.
@pytest.mark.sampled_bundles(every=25)
@pytest.mark.pause_coverage
class TestWorlds:
    @pytest.mark.parametrize("seed", FIVE)
    def test_the_wrapper_sees_every_search_and_changes_no_record(self, seed: int) -> None:
        """The searches the wrapper saw are the calls of the library's search counted from its code object, and the
        record of the run (events, states, fingerprint) equals that of the run without the wrapper."""
        router = router_of(seed)
        count, stop = calls_of(travel.standard_target.__code__)
        try:
            (run,) = checked_idle_worlds([seed], routers=(router,))
        finally:
            stop()
        assert run.searches == count() > 0
        assert run.record == run_world(world_spec(seed), router=router)

    @pytest.mark.parametrize("seed", SEEDS)
    def test_the_ranked_search_gives_the_plain_loops_node(self, seed: int) -> None:
        """50 worlds under reservation control, the three routers in turn: every search of every fleet is checked.
        The oracle checks every route a built-in router gives the search, which the ranked search checks only for the
        candidates it examines: it raised in none (by construction those routes are valid)."""
        (run,) = checked_idle_worlds([seed], routers=(router_of(seed),))
        assert run.searches > 0 or seed in WITHOUT_SEARCHES
        assert run.raised == 0

    @pytest.mark.parametrize(
        ("seed", "router", "rule"), DECIDING, ids=[f"{seed}-{router}" for seed, router, _ in DECIDING]
    )
    def test_worlds_in_which_a_rule_of_the_search_decides_a_result(self, seed: int, router: str, rule: str) -> None:
        (run,) = checked_idle_worlds([seed], routers=(router,))
        assert run.searches > 0 and run.raised == 0

    @pytest.mark.parametrize("variant", [v for v in IDLE_VARIANTS if v != "shared"])
    def test_the_imposed_variants_give_the_plain_loops_node(self, variant: str) -> None:
        routers = {"astar": ("shortest", "congestion"), "weighted": ("congestion",)}.get(variant, ROUTERS)
        runs = list(checked_idle_worlds([LIGHT], variants=(variant,), routers=routers))
        assert len(runs) == len(routers)
        assert all(run.searches > 0 for run in runs)

    @pytest.mark.parametrize("seed", TWO_FLEETS[1:2])
    def test_one_router_shared_by_two_fleets_gives_the_plain_loops_node(self, seed: int) -> None:
        (run,) = checked_idle_worlds([seed], variants=("shared",), routers=(router_of(seed),))
        assert run.searches > 0

    def test_no_search_changes_the_state(self) -> None:
        for run in checked_idle_worlds([FIVE[3]], pure=True, routers=ROUTERS[:1]):
            assert run.searches > 0


def router_of(seed: int) -> str:
    """The router of `seed` in the standing check: the three in turn, in a phase that gives every world of the sample
    with a search under some router one under its own."""
    return ROUTERS[(seed + 1) % len(ROUTERS)]


# --- no way out -------------------------------------------------------------------------------------------------------


def exits(env: Any, **network: Any) -> Declared:
    """``X`` with two ways out, to ``P`` (10 m) and to ``Q`` (30 m); ``FAR`` and ``W`` hang off ``P``, ``Z`` is in no
    arc."""
    return build(
        env,
        [("X", 0, 0), ("P", 10, 0), ("Q", 0, 30), ("FAR", 20, 0), ("W", 10, 10), ("Z", 99, 99)],
        [("X", "P"), ("X", "Q"), ("P", "FAR"), ("P", "W")],
        **network,
    )


PW_ZONE = {"zones": {"z": {"members": ["P", "W"], "capacity": 1}}}
"""On :func:`exits`, with an AGV on ``W``: the zone is full, so the leg from ``X`` to ``P`` has a blocked item."""

EXITS = {
    "held": ({"B": "P", "C": "Q"}, {}),  # both ways out end on a held node
    "zone": ({"B": "W", "C": "Q"}, PW_ZONE),  # the way to P enters the full zone, the way to Q ends on a held node
    "open": ({"B": "W"}, PW_ZONE),  # the way to Q is free
}


def exits_world(scene: str) -> TravelWorld:
    """``M`` on ``X`` of :func:`exits`, with the AGVs and the zone of `scene` in :data:`EXITS`."""
    agvs, network = EXITS[scene]
    return world(
        lambda env: exits(env, **network),
        {"M": "X", **agvs},
        derive_corridors=False,
        hold_back_dead_ends=False,
    )


class OwnController(ReservationController):
    """A controller of no built-in type that changes nothing."""


class TestNoWayOut:
    """Under the built-in controller and its own view, an idle search for an AGV whose every way out has an item its
    holders make inadmissible answers None before it asks the router; otherwise the search asks the router."""

    @pytest.mark.parametrize("scene", ["held", "zone"])
    def test_none_without_asking_the_router(self, monkeypatch: pytest.MonkeyPatch, scene: str) -> None:
        w = exits_world(scene)
        with logged(monkeypatch, ShortestDistanceRouter) as log:
            assert standard_target(w.fleet.executor, w.agvs["M"], idle=True, purpose="rest") is None
            assert log == []
            assert oracle_standard_target(w.fleet, w.agvs["M"], idle=True, purpose="rest") is None
            assert ("route", "FAR") in log  # the oracle asks the router, for a node it reaches

    def test_a_search_that_is_not_idle_asks_the_router(self, monkeypatch: pytest.MonkeyPatch) -> None:
        w = exits_world("zone")
        with logged(monkeypatch, ShortestDistanceRouter) as log:
            assert standard_target(w.fleet.executor, w.agvs["M"]) is None
        assert [entry for entry in log if entry[0] == "route"] == [("route", node) for node in ("P", "FAR", "Z")]
        assert search(w.fleet.executor, w.agvs["M"]) is None

    def test_a_way_out_that_is_free_asks_the_router(self, monkeypatch: pytest.MonkeyPatch) -> None:
        w = exits_world("open")
        with logged(monkeypatch, ShortestDistanceRouter) as log:
            assert standard_target(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["Q"]
        assert [entry for entry in log if entry[0] == "route"] == [("route", node) for node in ("P", "Q", "FAR", "Z")]
        assert search(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["Q"]

    def test_under_another_controller_the_whole_search_runs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        w = exits_world("zone")
        w.controller.__class__ = OwnController
        assert w.fleet.traffic_controller is w.controller
        with logged(monkeypatch, ShortestDistanceRouter) as log:
            assert standard_target(w.fleet.executor, w.agvs["M"], idle=True) is None
        assert log == [("route", "P"), ("route", "FAR"), ("route", "Z"), ("check", "P"), ("check", "FAR")]
        assert search(w.fleet.executor, w.agvs["M"], idle=True) is None

    def test_under_another_view_the_whole_search_runs_and_reads_it_as_before(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        w = exits_world("zone")
        calls: list[Any] = []
        monkeypatch.setattr(w.controller, "view", RecordingView(w.controller.view, calls))
        with logged(monkeypatch, ShortestDistanceRouter) as log, CheckedSearches(calls=calls) as checked:
            assert travel.standard_target(w.fleet.executor, w.agvs["M"], idle=True) is None
        assert (checked.searches, checked.differences) == (1, [])
        assert log[:3] == [("route", "P"), ("route", "FAR"), ("route", "Z")]

    def test_the_first_claim_is_tested_once_per_distinct_claim(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """P (10 m) and FAR (20 m) share their first claim, which the full zone blocks; Q (30 m) passes. The first
        claim of the two is tested once, before the filters, and an examined route is still checked first."""
        w = exits_world("open")
        tested: list[Claim] = []
        blocked = travel._first_claim_blocked

        def counted(controller: Any, agv: AGV, claim: Claim) -> bool:
            tested.append(claim)
            return blocked(controller, agv, claim)

        monkeypatch.setattr(travel, "_first_claim_blocked", counted)
        with logged(monkeypatch, ShortestDistanceRouter) as log:
            assert standard_target(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["Q"]
        assert [entry for entry in log if entry[0] == "check"] == [("check", "P"), ("check", "FAR"), ("check", "Q")]
        assert len(tested) == len(set(tested)) == 2
        assert search(w.fleet.executor, w.agvs["M"], idle=True) is w.nodes["Q"]

    def test_a_router_that_would_raise_is_not_asked_and_the_answer_is_none(self) -> None:
        """Where the whole search raises (here a router of the user's own that raises for every request), the idle
        search cut short answers None; a search that is not idle still asks the router and raises."""

        class Raising:
            calls = 0

            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                Raising.calls += 1
                raise LookupError(f"no route to {request.destination.id}")

        agvs, network = EXITS["zone"]
        w = world(
            lambda env: exits(env, **network),
            {"M": "X", **agvs},
            router=Raising(),
            derive_corridors=False,
            hold_back_dead_ends=False,
        )
        assert standard_target(w.fleet.executor, w.agvs["M"], idle=True) is None
        assert Raising.calls == 0
        with pytest.raises(LookupError):
            oracle_standard_target(w.fleet, w.agvs["M"], idle=True)
        with pytest.raises(LookupError):
            standard_target(w.fleet.executor, w.agvs["M"])
