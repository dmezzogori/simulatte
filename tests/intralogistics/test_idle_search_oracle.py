"""The idle search that examines its candidates in ranked order (design §12.2), against a frozen copy of today's.

``idle_search_oracle.py`` holds today's ``standard_target`` and the wrapper that, at every call of the library's search
in a run, calls both and fails on a different answer. These tests show that the wrapper reaches every call and detects
each kind of difference; then they compare the two functions on hand-built scenes with the node expected written out,
count what the ranked search asks of the router, the controller, the view and user callables, and run the wrapper on
random worlds.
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
from simulatte.intralogistics.graph import Node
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
from tests.intralogistics.test_idle_traffic import charger_fork, lane, mission_world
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


def search(fleet: Any, agv: AGV, **options: Any) -> Node | None:
    """The library's search, asserted to give the oracle's node (by identity)."""
    found = standard_target(fleet, agv, **options)
    assert found is oracle_standard_target(fleet, agv, **options)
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


@contextmanager
def logged(monkeypatch: pytest.MonkeyPatch, router_type: type) -> Iterator[list[tuple[str, str]]]:
    """A log of the calls of ``router_type.route`` and of ``travel._check_route``, each with the destination id; the
    class's method is replaced on the class, so a router of that type keeps its type."""
    log: list[tuple[str, str]] = []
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
        from simulatte.intralogistics import fleet

        library = travel.standard_target
        with CheckedSearches() as checked:
            assert checked.bindings == ["simulatte.intralogistics.fleet", "simulatte.intralogistics.travel"]
            assert travel.standard_target is checked and fleet.standard_target is checked
        assert travel.standard_target is library and fleet.standard_target is library

    def test_an_answer_like_the_oracles_is_returned_and_counted(self) -> None:
        w = fan_world()
        with CheckedSearches() as checked:
            assert travel.standard_target(w.fleet, w.agvs["M"], idle=True, purpose="make_way") is w.nodes["P"]
            assert travel.standard_target(w.fleet, w.agvs["M"], exclude=tuple(w.nodes.values())) is None
        assert (checked.searches, checked.none, checked.unordered, checked.raised) == (2, 1, 0, 0)
        assert checked.by_purpose == {"make_way": 1, "step_aside": 1}

    @pytest.mark.parametrize(
        ("wrong", "problem"),
        [
            (lambda fleet, agv, **options: None, "the search found no node, the oracle found P"),
            (lambda fleet, agv, **options: fleet.graph.nodes[2], "the search found Q, the oracle found P"),
            (lambda fleet, agv, **options: Node("P", 10, 0), "the search found P, the oracle found P"),
            (lambda fleet, agv, **options: 1 / 0, "the search raised ZeroDivisionError"),
        ],
        ids=["none", "other-node", "equal-copy", "raised"],
    )
    def test_another_answer_is_a_mismatch(self, wrong: Callable[..., Any], problem: str) -> None:
        w = fan_world()
        with CheckedSearches(search=wrong) as checked, pytest.raises(SearchMismatch, match=problem):
            travel.standard_target(w.fleet, w.agvs["M"])
        assert len(checked.differences) == 1

    def test_exceptions_of_one_type_are_the_same_answer_whatever_their_message(self) -> None:
        router = Forwarding(ShortestDistanceRouter(), "P", lambda found: Route(found.nodes[:1], found.cost))
        w = fan_world(router=router)

        def other_message(fleet: Any, agv: AGV, **options: Any) -> Node | None:
            raise ValueError("another message")

        with CheckedSearches(search=other_message) as checked, pytest.raises(ValueError, match="another message"):
            travel.standard_target(w.fleet, w.agvs["M"])
        assert (checked.raised, checked.differences) == (1, [])

        def other_type(fleet: Any, agv: AGV, **options: Any) -> Node | None:
            raise LookupError("does not end at P")

        with CheckedSearches(search=other_type), pytest.raises(SearchMismatch, match="the oracle raised ValueError"):
            travel.standard_target(w.fleet, w.agvs["M"])

    def test_a_call_the_oracle_does_not_make_is_a_mismatch(self) -> None:
        w = fan_world()
        calls: list[Any] = []

        def extra(fleet: Any, agv: AGV, **options: Any) -> Node | None:
            calls.append(("admissible", "M", ()))
            return standard_target(fleet, agv, **options)

        with CheckedSearches(search=extra, calls=calls), pytest.raises(SearchMismatch, match="calls the oracle"):
            travel.standard_target(w.fleet, w.agvs["M"])

    def test_a_change_of_state_is_a_mismatch(self) -> None:
        w = fan_world()

        def changing(fleet: Any, agv: AGV, **options: Any) -> Node | None:
            fleet.traffic_controller._revision += 1
            return standard_target(fleet, agv, **options)

        with CheckedSearches(search=changing, pure=True), pytest.raises(SearchMismatch, match="changed the state"):
            travel.standard_target(w.fleet, w.agvs["M"])

    def test_it_is_used_as_a_context_manager(self) -> None:
        w = fan_world()
        with pytest.raises(AssertionError, match="context manager"):
            CheckedSearches()(w.fleet, w.agvs["M"])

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
        assert search(w.fleet, w.agvs["M"], idle=idle) is w.nodes["Q"]

    def test_the_cheapest_fails_the_pending_claim_filter_of_its_last_leg(self) -> None:
        """C on the two-slot node P waits for X, which M holds: its pending claim names the segment X~P, the last leg
        of the way to P. An idle M does not take P; a generic search does."""
        w = fan_world({"C": "P"}, capacities={"P": 2})
        c = w.agvs["C"]
        route = (w.nodes["P"], w.nodes["X"])
        request = w.controller.request(c, w.controller.next_claim(c, route, 0), fake_hooks(route))
        assert not request.granted
        assert search(w.fleet, w.agvs["M"], idle=True) is w.nodes["Q"]
        assert search(w.fleet, w.agvs["M"]) is w.nodes["P"]

    def test_equal_costs_the_node_id_decides_and_exclude_is_never_taken(self) -> None:
        w = fan_world()
        m, n = w.agvs["M"], w.nodes
        assert search(w.fleet, m) is n["P"]
        assert search(w.fleet, m, exclude=(n["P"],)) is n["Q"]
        assert search(w.fleet, m, exclude=[n["P"], n["Q"]]) is n["T"]

    def test_a_parking_node_dearer_than_a_plain_node_wins(self) -> None:
        m = mission_world(lane, {"A": "M"}, parking={"PA": ("FAR", 1)})
        assert search(m.fleet, m.agvs["A"], idle=True) is m.nodes["FAR"]  # 25 m against 10 m to D, S and SIDE
        assert search(m.fleet, m.agvs["A"]) is m.nodes["D"]

    def test_roomy_looks_at_service_nodes_with_room(self) -> None:
        m = mission_world(charger_fork, {"A": "Q"}, bays={"WP": "P", "WQ": "Q"}, chargers={"CS": ("CH", 2)})
        a = m.agvs["A"]
        assert search(m.fleet, a, idle=True, purpose="clear_node") is None
        assert search(m.fleet, a, idle=True, purpose="clear_node", roomy=True) is m.nodes["CH"]

    @pytest.mark.parametrize(("capacity", "expected"), [(1, "Q"), (2, "P")])
    def test_a_node_ahead_of_a_concerned_agv_needs_room(self, capacity: int, expected: str) -> None:
        w, nodes = star(capacity)
        m, c = w.agvs["M"], w.agvs["C"]
        assert search(w.fleet, m, concerned=(c,)) is nodes[expected]
        assert search(w.fleet, m, concerned=(c,), idle=True, purpose="make_way") is nodes[expected]

    @pytest.mark.parametrize("idle", [False, True])
    def test_no_candidate_passes(self, idle: bool) -> None:
        """N1 is the only candidate with a route, and the zone that holds it is full."""
        w = world(
            lambda env: line(env, 3, zones={"z": {"members": ["N1", "N2"], "capacity": 1}}),
            {"A": "N0", "B": "N2"},
            derive_corridors=False,
            hold_back_dead_ends=False,
        )
        assert search(w.fleet, w.agvs["A"], idle=idle) is None

    def test_no_candidate_has_a_route(self, monkeypatch: pytest.MonkeyPatch) -> None:
        w = world(
            lambda env: build(env, [("X", 0, 0), ("Y", 10, 0), ("Z", 99, 99)], [("X", "Y")]),
            {"M": "X", "B": "Y"},
        )
        with logged(monkeypatch, ShortestDistanceRouter) as log:
            assert search(w.fleet, w.agvs["M"]) is None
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
            travel.standard_target(w.fleet, w.agvs["M"], idle=True)
            travel.standard_target(w.fleet, w.agvs["M"])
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
            assert standard_target(w.fleet, w.agvs["M"]) is w.nodes["Q"]
        routed = [("route", node) for node in ("P", "Q", "T", "Z")]
        assert log == [*routed, ("check", "P"), ("check", "Q")]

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
            assert search(w.fleet, w.agvs["M"]) is w.nodes["Q"]
        once = [("route", "P"), ("check", "P"), ("route", "Q"), ("check", "Q"), ("route", "T"), ("check", "T")]
        once.append(("route", "Z"))
        assert log[: len(once)] == once  # the search's own calls, before the oracle's

    @pytest.mark.parametrize("odd", ["P", "Q", "T"], ids=["cheapest", "winner", "after-the-winner"])
    def test_an_invalid_route_of_a_custom_router_raises_as_today_wherever_it_ranks(self, odd: str) -> None:
        router = Forwarding(ShortestDistanceRouter(), odd, lambda found: Route(found.nodes[:1], found.cost))
        w = fan_world({"B": "FAR"}, router=router, **FULL_ZONE)
        with pytest.raises(ValueError) as today:
            oracle_standard_target(w.fleet, w.agvs["M"])
        with pytest.raises(ValueError) as ranked:
            standard_target(w.fleet, w.agvs["M"])
        assert (
            str(ranked.value)
            == str(today.value)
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
            (math.inf, False),
            (-0.0, False),
            (10, False),
        ],
        ids=["nan", "none", "str", "decimal", "decimal-nan", "bool", "inf", "minus-zero", "int"],
    )
    @pytest.mark.parametrize("odd", ["P", "T"], ids=["fails", "passes"])
    def test_a_cost_that_does_not_order_takes_todays_loop(
        self, monkeypatch: pytest.MonkeyPatch, cost: Any, unordered: bool, odd: str
    ) -> None:
        """P is inadmissible, Q and T pass. With a cost that does not order on one candidate, every routed candidate
        reaches the admissibility test, as today, and the answer (or the exception) is today's; with one that
        orders, the search stops at the first candidate that passes."""
        router = Forwarding(ShortestDistanceRouter(), odd, lambda found: Route(found.nodes, cost))
        w = fan_world({"B": "FAR"}, router=router, **FULL_ZONE)
        calls: list[Any] = []
        monkeypatch.setattr(w.controller, "view", RecordingView(w.controller.view, calls))
        with CheckedSearches(calls=calls) as checked:
            try:
                travel.standard_target(w.fleet, w.agvs["M"])
            except (TypeError, ArithmeticError):
                pass  # raised by both: today's loop compares a cost that does not order with another
        assert (checked.searches, checked.unordered, checked.differences) == (1, int(unordered), [])
        examined = sum(1 for call in calls if call[0] == "admissible")
        today = 3  # P, Q and T
        if unordered:
            assert checked.observed["ranked"] == checked.observed["oracle"]
            assert examined == 2 * today
        else:
            assert checked.observed["ranked"] < checked.observed["oracle"]
            assert examined < 2 * today


class TestUserCallables:
    def test_priority_fn_is_called_for_fewer_candidates_never_for_a_new_one(self) -> None:
        calls: list[Any] = []

        def priority(agv: AGV) -> float:
            calls.append(("priority", agv.id))
            return 0.0

        w = fan_world(controller={"priority_fn": priority})
        with CheckedSearches(calls=calls) as checked:
            assert travel.standard_target(w.fleet, w.agvs["M"]) is w.nodes["P"]
        assert checked.observed == {"ranked": 1, "oracle": 4}  # P; today P, Q, T and FAR

    @pytest.mark.parametrize(("raises_at", "ranked_raises"), [(1, True), (2, False)])
    def test_a_raising_priority_fn_raises_only_if_reached(self, raises_at: int, ranked_raises: bool) -> None:
        """Today every routed candidate reaches the admissibility test; the ranked search stops at P, which passes."""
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
                standard_target(w.fleet, w.agvs["M"])
        else:
            assert standard_target(w.fleet, w.agvs["M"]) is w.nodes["P"]
        assert count[0] == 1

    def test_a_custom_view_is_read_for_fewer_candidates_never_for_a_new_one(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        w = fan_world()
        calls: list[Any] = []
        monkeypatch.setattr(w.controller, "view", RecordingView(w.controller.view, calls))
        with CheckedSearches(calls=calls) as checked:
            assert travel.standard_target(w.fleet, w.agvs["M"], idle=True) is w.nodes["P"]
        assert checked.observed == {"ranked": 3, "oracle": 4 * 3}  # resources, blockers, admissible: P; P, Q, T, FAR

    @pytest.mark.parametrize(("fail", "ranked_raises"), [(("X", "P"), True), (("X", "T"), False)])
    def test_a_raising_view_raises_only_for_an_examined_candidate(
        self, monkeypatch: pytest.MonkeyPatch, fail: tuple[str, str], ranked_raises: bool
    ) -> None:
        w = fan_world()
        today: list[Any] = []
        monkeypatch.setattr(w.controller, "view", RecordingView(w.controller.view, today, fail))
        with pytest.raises(LookupError):
            oracle_standard_target(w.fleet, w.agvs["M"], idle=True)
        ranked: list[Any] = []
        monkeypatch.setattr(w.controller, "view", RecordingView(w.controller.view._view, ranked, fail))
        if ranked_raises:
            with pytest.raises(LookupError):
                standard_target(w.fleet, w.agvs["M"], idle=True)
        else:
            assert standard_target(w.fleet, w.agvs["M"], idle=True) is w.nodes["P"]
        assert all(call in today for call in ranked)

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

    @pytest.mark.parametrize("seed", PRIORITY[:1])
    def test_separate_runs_of_each_function_count_fewer_priority_calls(
        self, monkeypatch: pytest.MonkeyPatch, seed: int
    ) -> None:
        """Counted in a run of each function alone (the wrapper calls both), the records equal."""
        priority = random_worlds._priority
        counts = []
        records = []
        for function in (travel.standard_target, oracle_standard_target):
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
    """`function` in place of the library's standard search, at every binding."""
    from simulatte.intralogistics import fleet

    patch.setattr(travel, "standard_target", function)
    patch.setattr(fleet, "standard_target", function)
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


@pytest.mark.sampled_bundles(every=25)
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
    def test_the_ranked_search_gives_todays_node(self, seed: int) -> None:
        """50 worlds under reservation control, the three routers in turn: every search of every fleet is checked.
        The oracle checks every route a built-in router gives the search, which the ranked search checks only for the
        candidates it examines: it raised in none (by construction those routes are valid)."""
        (run,) = checked_idle_worlds([seed], routers=(router_of(seed),))
        assert run.searches > 0 or seed in WITHOUT_SEARCHES
        assert run.raised == 0

    @pytest.mark.parametrize("variant", [v for v in IDLE_VARIANTS if v != "shared"])
    def test_the_imposed_variants_give_todays_node(self, variant: str) -> None:
        routers = {"astar": ("shortest", "congestion"), "weighted": ("congestion",)}.get(variant, ROUTERS)
        runs = list(checked_idle_worlds([LIGHT], variants=(variant,), routers=routers))
        assert len(runs) == len(routers)
        assert all(run.searches > 0 for run in runs)

    @pytest.mark.parametrize("seed", TWO_FLEETS[1:2])
    def test_one_router_shared_by_two_fleets_gives_todays_node(self, seed: int) -> None:
        (run,) = checked_idle_worlds([seed], variants=("shared",), routers=(router_of(seed),))
        assert run.searches > 0

    def test_no_search_changes_the_state(self) -> None:
        for run in checked_idle_worlds([FIVE[3]], pure=True, routers=ROUTERS[:1]):
            assert run.searches > 0


def router_of(seed: int) -> str:
    """The router of `seed` in the standing check: the three in turn, in a phase that gives every world of the sample
    with a search under some router one under its own."""
    return ROUTERS[(seed + 1) % len(ROUTERS)]
