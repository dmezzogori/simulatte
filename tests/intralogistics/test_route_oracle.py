"""The oracle of today's route searches and the router that checks against it (``route_oracle.py``).

The oracle is the instrument that shows a built-in router gives the routes it gave at ``ad27ede``: the same nodes, the
same cost to the last bit, and ``None`` and exceptions in the same cases. These tests show that the instrument
detects a difference of each kind, then run it on random worlds with every fleet's router wrapped.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest

from simulatte.intralogistics import FastestRouter
from simulatte.intralogistics.agv import AGVType
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.routing import Route, RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import FreeFlowController, TrafficView
from tests.intralogistics import route_oracle
from tests.intralogistics.random_worlds import CONTROLLERS, ROUTERS, run_world, world_spec
from tests.intralogistics.route_oracle import (
    VARIANTS,
    CheckedRun,
    CheckingRouter,
    RouteMismatch,
    checked_worlds,
    impose,
    oracle_route,
)

SEEDS = range(9920000, 9920050)
"""The worlds of the standing check: 50 fresh seeds, each under both controllers and the three routers."""
FIRST_FIVE = list(SEEDS)[:5]
TWO_FLEETS = [seed for seed in SEEDS if len(world_spec(seed).fleets) == 2][:5]
"""A router can be shared only by the fleets of a world that has two."""


def free_view(graph: LayoutGraph) -> TrafficView:
    controller = FreeFlowController()
    controller.register_fleet(SimpleNamespace(graph=graph))  # type: ignore[arg-type]
    return controller.view


def square() -> tuple[LayoutGraph, dict[str, Node]]:
    """A(0,0) -- B(1,0) over C(0,1) -- D(1,1), with the arc A to D of length 1.5, and Z(9,9), in no arc."""
    nodes = {name: Node(name, x, y) for name, x, y in [("A", 0, 0), ("B", 1, 0), ("C", 0, 1), ("D", 1, 1), ("Z", 9, 9)]}
    a, b, c, d = (nodes[name] for name in "ABCD")
    arcs = [Arc(a, b), Arc(a, c), Arc(b, d), Arc(c, d), Arc(a, d, length=1.5)]
    return LayoutGraph(nodes.values(), arcs), nodes


class TestCheckingRouter:
    def test_an_honest_router_is_returned_as_it_answers_and_counted(self) -> None:
        graph, n = square()
        view = free_view(graph)
        router = ShortestDistanceRouter()
        checking = CheckingRouter(router)
        request = RouteRequest(None, n["A"], n["D"])
        assert checking.route(request, view) == router.route(request, view) == Route((n["A"], n["D"]), 1.5)
        assert checking.route(RouteRequest(None, n["B"], n["C"]), view) is not None
        assert checking.calls == 2 and checking.differences == []

    def test_a_cost_one_bit_away_is_a_difference(self) -> None:
        graph, n = square()

        class OneBitOff(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                route = super().route(request, view)
                assert route is not None
                return Route(route.nodes, math.nextafter(route.cost, math.inf))

        checking = CheckingRouter(OneBitOff())
        with pytest.raises(RouteMismatch, match=r"cost differs: 1\.5000000000000002 against 1\.5") as found:
            checking.route(RouteRequest(None, n["A"], n["D"]), free_view(graph))
        assert isinstance(found.value, AssertionError)
        assert "travel request A -> D of None, load 0.0, avoiding 0" in str(found.value)
        assert checking.differences == [str(found.value)]

    def test_other_nodes_are_a_difference(self) -> None:
        graph, n = square()

        class Detour(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                return Route((n["A"], n["B"], n["D"]), 2.0)

        with pytest.raises(RouteMismatch, match=r"nodes differ: \['A', 'B', 'D'\] against \['A', 'D'\]"):
            CheckingRouter(Detour()).route(RouteRequest(None, n["A"], n["D"]), free_view(graph))

    def test_equal_nodes_that_are_not_the_same_objects_are_a_difference(self) -> None:
        graph, n = square()

        class Copies(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                route = super().route(request, view)
                assert route is not None
                return Route(tuple(Node(node.id, node.x, node.y) for node in route.nodes), route.cost)

        with pytest.raises(RouteMismatch, match=r"nodes differ \(the same ids, not the same objects\)"):
            CheckingRouter(Copies()).route(RouteRequest(None, n["A"], n["D"]), free_view(graph))

    def test_none_where_the_oracle_finds_a_route_and_the_reverse_are_differences(self) -> None:
        graph, n = square()
        view = free_view(graph)

        class Nothing(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                return None

        with pytest.raises(RouteMismatch, match=r"the router found no route, the oracle found a route of cost 1\.5"):
            CheckingRouter(Nothing()).route(RouteRequest(None, n["A"], n["D"]), view)

        class Always(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                return Route((request.origin, request.destination), 1.0)

        with pytest.raises(RouteMismatch, match=r"the router found a route of cost 1\.0 .*, the oracle found no route"):
            CheckingRouter(Always()).route(RouteRequest(None, n["A"], n["Z"]), view)

    def test_no_route_from_both_is_returned_as_none(self) -> None:
        graph, n = square()
        checking = CheckingRouter(ShortestDistanceRouter())
        assert checking.route(RouteRequest(None, n["A"], n["Z"]), free_view(graph)) is None

    def test_exceptions_must_have_the_same_type_and_message(self) -> None:
        graph, n = square()
        view = free_view(graph)
        request = RouteRequest(None, n["A"], n["D"])

        class Raises(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                raise ValueError("no")

        with pytest.raises(RouteMismatch, match=r"the router raised ValueError\(no\), the oracle found a route"):
            CheckingRouter(Raises()).route(request, view)

        # A view that cannot say what a leg needs, asked about a request with something to avoid: every router of
        # every version has to ask, so both raise the same error, which comes out as it is.
        broken, blocked = exploding(view), avoiding(request)
        with pytest.raises(RuntimeError, match="^boom$"):
            CheckingRouter(ShortestDistanceRouter()).route(blocked, broken)

        class Differs(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                raise RuntimeError("bang")

        class Nothing(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                return None

        with pytest.raises(
            RouteMismatch, match=r"the router raised RuntimeError\(bang\), the oracle RuntimeError\(boom\)"
        ):
            CheckingRouter(Differs()).route(blocked, broken)
        with pytest.raises(RouteMismatch, match=r"the router found no route, the oracle raised RuntimeError\(boom\)"):
            CheckingRouter(Nothing()).route(blocked, broken)
        with pytest.raises(RouteMismatch, match=r"the router raised ValueError\(no\), the oracle RuntimeError"):
            CheckingRouter(Raises()).route(blocked, broken)

    def test_the_request_is_asked_again_on_a_view_that_differs_from_the_graph_when_asked_to(self) -> None:
        graph, n = square()
        view = free_view(graph)
        agv = Vehicle("V", cart(), SimpleNamespace(level=1.0, capacity=1.0), None)
        request = RouteRequest(agv, n["A"], n["D"])  # type: ignore[arg-type]
        seen: list[tuple[type, float]] = []

        class Spy(FastestRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                seen.append((type(view), view.length(n["A"], n["B"])))
                return super().route(request, view)

        plain = CheckingRouter(Spy()).route(request, view)
        assert [kind for kind, _ in seen] == [type(view)]
        seen.clear()
        checking = CheckingRouter(Spy(), wrap_view=True)
        assert checking.route(request, view) == plain  # the answer is that of the request as made
        (scaled, doubled), (real, length) = seen
        assert real is type(view) and scaled is not type(view) and scaled.__name__ == "_ScaledView"
        assert doubled == 2.0 * length == 2.0 and checking.calls == 1

    def test_a_router_that_reads_the_graph_instead_of_the_view_fails_the_view_that_differs(self) -> None:
        graph, n = square()
        view = free_view(graph)
        agv = Vehicle("V", cart(), SimpleNamespace(level=1.0, capacity=1.0), None)
        request = RouteRequest(agv, n["A"], n["D"])  # type: ignore[arg-type]

        class ReadsTheGraph(FastestRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                return super().route(request, free_view(view.graph))  # the answer of the plain view, whatever the view

        assert CheckingRouter(ReadsTheGraph()).route(request, view) is not None  # nothing differs on the real view
        with pytest.raises(RouteMismatch, match="cost differs"):
            CheckingRouter(ReadsTheGraph(), wrap_view=True).route(request, view)

    def test_a_router_that_reuses_an_answer_for_any_view_fails_the_view_that_differs(self) -> None:
        graph, n = square()
        view = free_view(graph)
        agv = Vehicle("V", cart(), SimpleNamespace(level=1.0, capacity=1.0), None)
        request = RouteRequest(agv, n["A"], n["D"])  # type: ignore[arg-type]
        kept: dict[tuple[Node, Node], Route | None] = {}

        class Remembers(FastestRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                key = (request.origin, request.destination)
                if key not in kept:
                    kept[key] = super().route(request, view)
                return kept[key]

        with pytest.raises(RouteMismatch, match="cost differs"):
            CheckingRouter(Remembers(), wrap_view=True).route(request, view)

    def test_an_equal_copy_of_the_origin_is_asked_as_well_and_the_answer_is_that_of_the_request(self) -> None:
        graph, n = square()
        view = free_view(graph)
        origins: list[Node] = []

        class Spy(ShortestDistanceRouter):
            def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
                origins.append(request.origin)
                return super().route(request, view)

        checking = CheckingRouter(Spy(), equal_origin=True)
        route = checking.route(RouteRequest(None, n["A"], n["D"]), view)
        assert route is not None and route.nodes[0] is n["A"]
        assert len(origins) == 2 and origins[0] == n["A"] and origins[0] is not n["A"] and origins[1] is n["A"]
        assert checking.calls == 1  # one request of the fleet, however many the check made

    def test_an_exception_of_the_equal_copy_request_does_not_hide_the_request_itself(self) -> None:
        graph, n = square()
        checking = CheckingRouter(ShortestDistanceRouter(), equal_origin=True)
        with pytest.raises(RuntimeError, match="^boom$"):
            checking.route(avoiding(RouteRequest(None, n["A"], n["D"])), exploding(free_view(graph)))

    def test_a_router_the_oracle_does_not_know_is_refused(self) -> None:
        graph, n = square()
        with pytest.raises(TypeError, match="no oracle for object"):
            oracle_route(object(), RouteRequest(None, n["A"], n["D"]), free_view(graph))


def cart() -> AGVType:
    return AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(1.5, 0.8, 0.8, battery_degradation_fn=lambda level: 1.0),
        battery_capacity=1000.0,
        weight_capacity=100.0,
        volume_capacity=10.0,
    )


class Exploding:
    """A view that answers as `view` does except that it cannot say what a leg needs: ``resources`` raises."""

    def __init__(self, view: TrafficView) -> None:
        self._view = view

    def __getattr__(self, name: str) -> Any:
        return getattr(self._view, name)

    def resources(self, u: Node, v: Node) -> tuple[Any, ...]:
        raise RuntimeError("boom")


def exploding(view: TrafficView) -> TrafficView:
    return Exploding(view)  # type: ignore[return-value]


def avoiding(request: RouteRequest) -> RouteRequest:
    """`request` with something to avoid (nothing the graph has), so that every leg is asked for its resources."""
    return dataclasses.replace(request, avoid=frozenset({"nothing the graph has"}))  # type: ignore[arg-type]


@dataclass(eq=False)
class Vehicle:
    """The parts of an AGV that the fastest router reads; hashable, as a view's ledger would need."""

    id: str
    agv_type: AGVType
    battery: Any
    heading: float | None

    def battery_level_now(self) -> float:
        return self.battery.level


class Plain:
    """A profile with only ``travel_time``, 2 m/s: no limits."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance / 2.0


def octagon() -> tuple[LayoutGraph, tuple[Node, Node, Node]]:
    """A ring of eight gentle turns through ``A``, and ``X``, ``A``, ``Y`` at a sharp angle."""
    a, x, y = Node("A", 0.0, 0.0), Node("X", -10.0, 0.0), Node("Y", -7.0, -7.0)
    ring = [a]
    for k, degrees in enumerate((-45, 0, 45, 90, 135, 180, 225), start=1):
        ring.append(
            Node(
                f"V{k}",
                ring[-1].x + 10 * math.cos(math.radians(degrees)),
                ring[-1].y + 10 * math.sin(math.radians(degrees)),
            )
        )
    arcs = [Arc(u, v) for u, v in zip(ring, [*ring[1:], a])] + [Arc(x, a), Arc(a, y)]
    return LayoutGraph([a, x, y, *ring[1:]], arcs), (a, x, y)


class TestLoopCut:
    def test_the_oracle_cuts_a_walk_that_a_turn_time_made_return_to_a_node(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Eight gentle turns round the octagon through ``A`` cost less than the one sharp turn at ``A`` on the way from
        ``X`` to ``Y``, so the search walks the octagon; the route is cut where it returns to ``A``."""
        graph, (a, x, y) = octagon()
        walks: list[tuple[Node, ...]] = []
        cut = route_oracle._without_loops

        def spy(path: Any) -> tuple[Node, ...]:
            walks.append(tuple(path))
            return cut(path)

        monkeypatch.setattr(route_oracle, "_without_loops", spy)
        agv_type = AGVType(
            name="cart",
            speed_profile=Plain(),
            battery_capacity=1000.0,
            weight_capacity=100.0,
            volume_capacity=10.0,
            turn_time=lambda angle: 100.0 if angle > 1.0 else 0.0,
        )
        agv = Vehicle("V", agv_type, SimpleNamespace(level=1.0, capacity=1.0), None)
        request = RouteRequest(agv=agv, origin=x, destination=y)  # type: ignore[arg-type]
        view = free_view(graph)

        route = oracle_route(FastestRouter(), request, view)

        assert route is not None
        (walk,) = walks
        assert len(set(walk)) < len(walk) and walk.count(a) == 2  # the search's walk went round the octagon
        assert route.nodes == (x, a, y) and len(set(route.nodes)) == len(route.nodes)
        assert route.cost == pytest.approx(5.0 + math.hypot(7.0, 7.0) / 2 + 100.0, rel=1e-12)
        monkeypatch.undo()  # the router itself answers as the oracle does
        assert CheckingRouter(FastestRouter()).route(request, view) == route


_RUNS: dict[tuple[int, str, str], CheckedRun] = {}


def run_of(seed: int, controller: str, router: str) -> CheckedRun:
    """The checked run of `seed` under `controller` and `router`, without variants; those of the seeds that two tests
    use are made once."""
    key = (seed, controller, router)
    if key in _RUNS:
        return _RUNS[key]
    (run,) = checked_worlds([seed], variants=(), controllers=(controller,), routers=(router,))
    if seed in FIRST_FIVE:
        _RUNS[key] = run
    return run


class TestHeadingTolerance:
    def test_a_heading_change_below_the_tolerance_is_no_turn(self) -> None:
        """``C`` is 1e-11 m off the line through ``A`` and ``B``: the turn at ``B`` is 1e-12 radians, which is not a
        turn, so the ``turn_time`` that charges every positive angle charges nothing (no world draws such a node)."""
        a, b, c = Node("A", 0.0, 0.0), Node("B", 10.0, 0.0), Node("C", 20.0, 1e-11)
        graph = LayoutGraph([a, b, c], [Arc(a, b), Arc(b, c)])
        agv_type = AGVType(
            name="cart",
            speed_profile=Plain(),
            battery_capacity=1000.0,
            weight_capacity=100.0,
            volume_capacity=10.0,
            turn_time=lambda angle: 5.0 if angle > 0.0 else 0.0,
        )
        agv = Vehicle("V", agv_type, SimpleNamespace(level=1.0, capacity=1.0), 0.0)
        request = RouteRequest(agv=agv, origin=a, destination=c)  # type: ignore[arg-type]
        view = free_view(graph)
        route = oracle_route(FastestRouter(), request, view)
        assert route == Route((a, b, c), 10.0)  # 20 m at 2 m/s, no turn time
        assert CheckingRouter(FastestRouter()).route(request, view) == route


LONG_RUNS = {(9920008, "reservation", "congestion"), (9920029, "reservation", "congestion")}
"""The runs of the sample that take longest, 6 s without coverage and about 30 s with it on a runner slower than a
workstation, one world each: a run is not divisible, and these get a limit of their own."""


def world_runs(
    *prefix: Any, controllers: tuple[str, ...] = CONTROLLERS, routers: tuple[str, ...] = ROUTERS
) -> list[Any]:
    """The parameters of the runs one world is put through, one test item for each run: `prefix` (ending with the
    seed), then the controller and the router. The runs of a world prepare the same layout (the world's network is
    declared from its draw alone), and the check of one layout per world is what the sweeps kept when one item made all
    the runs: the first run of each group keeps the check of the fixture and the others do not repeat it."""
    pairs = [(controller, router) for controller in controllers for router in routers]
    return [
        pytest.param(
            *prefix,
            controller,
            router,
            marks=[
                *([] if i == 0 else [pytest.mark.unchecked_bundles]),
                *([pytest.mark.timeout(180)] if (prefix[-1], controller, router) in LONG_RUNS else []),
            ],
        )
        for i, (controller, router) in enumerate(pairs)
    ]


def imposed_runs(variant: str, seed: int) -> list[Any]:
    routers = {"astar": ("shortest", "congestion"), "weighted": ("congestion",)}.get(variant, ROUTERS)
    return world_runs(variant, seed, routers=routers)


BASE_RUNS = [param for seed in SEEDS for param in world_runs(seed)]
WRAPPING_RUNS = [param for seed in FIRST_FIVE for param in world_runs(seed)]
AGAIN_RUNS = [
    param for seed in FIRST_FIVE for param in world_runs(seed, controllers=("reservation",), routers=ROUTERS[1:])
]
VARIANT_RUNS = [
    param for variant in VARIANTS if variant != "shared" for seed in FIRST_FIVE for param in imposed_runs(variant, seed)
]
SHARED_RUNS = [param for seed in TWO_FLEETS for param in world_runs(seed)]


# Each run is an item. The runs of a world prepare one layout (see `world_runs`) and the bundle check of the fixture at
# the end would add a sixth to a run's time if every layout were checked, so the check is kept on one layout per world
# and group of runs, as the other sweeps of this directory keep a sample. The runs are whole simulations whose lines
# the rest of the suite covers; tracing them under coverage costs five times their time on the interpreters before
# 3.14, so they run without it (`no_cover` of pytest-cov).
@pytest.mark.sampled_bundles(every=25)
@pytest.mark.no_cover
class TestWorlds:
    @pytest.mark.parametrize(("seed", "controller", "router"), BASE_RUNS)
    def test_the_routers_give_the_oracles_routes(self, seed: int, controller: str, router: str) -> None:
        """50 worlds, both controllers, three routers: every request of every fleet is checked."""
        run = run_of(seed, controller, router)
        assert (run.controller, run.router) == (controller, router)
        assert run.calls > 0

    def test_a_world_is_checked_under_each_controller_and_router_in_turn(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The runs the sweep above makes one at a time are those `checked_worlds` makes of a world, in this order."""
        made: list[tuple[int, str, str]] = []
        monkeypatch.setattr(
            route_oracle,
            "_checked_run",
            lambda spec, controller, router, variants: made.append((spec.seed, controller, router)),
        )
        list(checked_worlds([FIRST_FIVE[0]], variants=()))
        assert made == [(FIRST_FIVE[0], c, r) for c in CONTROLLERS for r in ROUTERS]

    @pytest.mark.parametrize(("seed", "controller", "router"), WRAPPING_RUNS)
    def test_wrapping_the_routers_changes_no_record(self, seed: int, controller: str, router: str) -> None:
        """The record of a run with checking routers equals that of the run without them."""
        run = run_of(seed, controller, router)
        assert run.record == run_world(world_spec(seed), router=run.router, controller=run.controller)  # type: ignore[arg-type]

    @pytest.mark.parametrize(("seed", "controller", "router"), AGAIN_RUNS)
    def test_asking_again_on_a_view_that_differs_changes_no_record(
        self, seed: int, controller: str, router: str
    ) -> None:
        """The run is answered from the real view; the extra request on the other view is discarded."""
        (run,) = checked_worlds([seed], variants=("wrapped_view",), controllers=(controller,), routers=(router,))
        assert run.record == run_world(world_spec(seed), router=run.router, controller=run.controller)  # type: ignore[arg-type]

    @pytest.mark.parametrize(("variant", "seed", "controller", "router"), VARIANT_RUNS)
    def test_the_imposed_variants_give_the_oracles_routes(
        self, variant: str, seed: int, controller: str, router: str
    ) -> None:
        (run,) = checked_worlds([seed], variants=(variant,), controllers=(controller,), routers=(router,))
        assert run.calls > 0

    @pytest.mark.parametrize(("seed", "controller", "router"), SHARED_RUNS)
    def test_one_router_shared_by_two_fleets_gives_the_oracles_routes(
        self, seed: int, controller: str, router: str
    ) -> None:
        (run,) = checked_worlds([seed], variants=("shared",), controllers=(controller,), routers=(router,))
        assert run.calls > 0

    def test_the_set_of_runs_is_the_standing_one(self) -> None:
        """Nothing is run here: the lists of runs that the sweeps above take their items from have the sizes the sample
        has (50 worlds and the first five, both controllers, three routers, 6 variants of 2 to 6 runs, the worlds of two
        fleets), and every variant of the oracle but ``shared`` is in the variants' list."""
        assert [len(runs) for runs in (BASE_RUNS, WRAPPING_RUNS, AGAIN_RUNS, VARIANT_RUNS, SHARED_RUNS)] == [
            300,
            30,
            10,
            150,
            30,
        ]
        assert {run.values[0] for run in VARIANT_RUNS} == {variant for variant in VARIANTS if variant != "shared"}
        assert len(TWO_FLEETS) == 5 and len(FIRST_FIVE) == 5 and len(SEEDS) == 50

    def test_a_variant_is_one_of_those_named_and_the_draw_is_not_touched(self) -> None:
        with pytest.raises(ValueError, match=r"unknown variants \['astarr'\]"):
            list(checked_worlds([FIRST_FIVE[0]], variants=("astarr",)))
        spec = world_spec(FIRST_FIVE[0])
        assert impose(spec, ()) == spec
        for fleet, imposed in zip(spec.fleets, impose(spec, ("turning", "plain")).fleets):
            vehicle = imposed.vehicle
            assert vehicle.corner_speed and vehicle.turn_time and vehicle.profile[0] == "plain"
            assert vehicle.profile[1] == fleet.vehicle.profile[1]  # a plain vehicle keeps the top speed it had
