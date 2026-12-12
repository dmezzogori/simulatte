"""`benchmarks/large_fleet.py` (spec §8.4): a small world runs under both controllers and concludes missions, one seed
gives one fingerprint, the network is one-way along the lattice and two-way on the spurs, and the runner reports a run
that fails with exit status 1, its kind and its diagnosis, and a run cut by its budget with exit status 2 (plan 1c,
Review Focus 5). The 8-hour target run is a measurement, not a test (P9)."""

from __future__ import annotations

import collections
import json
import re
import signal
import sys

import pytest

from benchmarks import large_fleet
from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics import MissionState, ReservationController, routing

SMALL = {"grid": 12, "agvs": 10}

# The tests of this file build a world of the benchmark or run it: the lines are the library's, covered by the rest of
# the suite, and tracing them under coverage costs five times their time on the interpreters before 3.14, so they run
# without it (`pause_coverage`, see `tests/conftest.py`).
pytestmark = pytest.mark.pause_coverage


def strongly_connected(graph) -> bool:
    reverse: dict[object, list[object]] = collections.defaultdict(list)
    for node in graph.nodes:
        for other in graph.neighbors(node):
            reverse[other].append(node)
    for adjacent in (graph.neighbors, reverse.__getitem__):
        seen, queue = {graph.nodes[0]}, collections.deque([graph.nodes[0]])
        while queue:
            for other in adjacent(queue.popleft()):
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        if len(seen) != len(graph.nodes):
            return False
    return True


def run(controller: str, *, seed: int = 1, until: float = 120.0) -> tuple[large_fleet.World, str | None]:
    env = Environment(seed=seed, log_level="CRITICAL")
    env.enable_digest()
    world = large_fleet.build_world(env, controller=controller, seed=seed, **SMALL)
    env.run(until=until)
    return world, env.fingerprint().digest


@pytest.mark.parametrize("controller", ["reservation", "free"])
def test_a_small_world_concludes_missions_and_one_seed_gives_one_fingerprint(controller):
    world, digest = run(controller)
    assert any(r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in world.requests)
    assert digest is not None
    assert run(controller)[1] == digest
    assert run(controller, seed=2)[1] != digest


def test_the_lattice_is_one_way_the_spurs_are_two_way_and_every_node_reaches_every_other():
    env = Environment(log_level="CRITICAL")
    world = large_fleet.build_world(env, **SMALL)
    env.activate()
    graph = world.fleet.graph
    assert (world.nodes, world.arcs) == (len(graph.nodes), 294)
    for node in graph.nodes:
        for other in graph.neighbors(node):
            lattice = node.id.startswith("n") and other.id.startswith("n")
            assert (graph.arc_between(other, node) is None) == lattice
    assert strongly_connected(graph)


@pytest.mark.parametrize("cross_every", [1, 4, 11])
def test_sparser_cross_aisles_keep_the_network_strongly_connected(cross_every):
    env = Environment(log_level="CRITICAL")
    world = large_fleet.build_world(env, cross_every=cross_every, **SMALL)
    env.activate()
    assert (cross_every == 1) == (world.arcs == 294)
    assert strongly_connected(world.fleet.graph)


@pytest.mark.parametrize("cross_every", [0, 3])
def test_a_cross_every_that_would_disconnect_the_network_is_refused(cross_every):
    with pytest.raises(ValueError, match="cross_every"):
        large_fleet.build_world(Environment(log_level="CRITICAL"), cross_every=cross_every, **SMALL)


@pytest.mark.parametrize("grid", [10, 13])
def test_a_grid_that_is_odd_or_too_small_is_refused(grid):
    with pytest.raises(ValueError, match="grid"):
        large_fleet.build_world(Environment(log_level="CRITICAL"), grid=grid, agvs=1)


def test_an_odd_grid_is_refused_for_its_own_sake_even_when_its_cross_aisles_pair_up():
    with pytest.raises(ValueError, match="even"):
        large_fleet.build_world(Environment(log_level="CRITICAL"), grid=13, agvs=1, cross_every=4)


def test_an_unknown_controller_or_router_is_refused():
    with pytest.raises(ValueError, match="controller"):
        large_fleet.build_world(Environment(log_level="CRITICAL"), controller="nope", **SMALL)
    with pytest.raises(ValueError, match="router"):
        large_fleet.build_world(Environment(log_level="CRITICAL"), router="nope", **SMALL)


@pytest.mark.parametrize("router", ["astar", "fastest", "congestion"])
def test_every_router_runs_the_small_world(router):
    env = Environment(log_level="CRITICAL")
    world = large_fleet.build_world(env, router=router, **SMALL)
    env.run(until=60.0)
    assert world.requests


def test_the_runner_prints_a_fingerprint_per_slice_and_exits_zero(capsys):
    args = ["--grid", "12", "--agvs", "10", "--until", "120", "--slice", "60", "--digest", "--cross-every", "1"]
    assert large_fleet.main(args) == 0
    out = capsys.readouterr().out
    digest = run("reservation")[1]
    assert f"fingerprint: {digest}" in out
    assert "completed: yes" in out and out.count(digest) == 2
    assert "failures: none" in out


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="the budget alarm needs SIGALRM")
def test_a_run_cut_by_its_budget_exits_two(capsys):
    assert (
        large_fleet.main(["--grid", "12", "--agvs", "10", "--until", "600", "--slice", "60", "--budget", "1e-9"]) == 2
    )
    out = capsys.readouterr().out
    assert "completed: NO, CUT SHORT" in out and "failures: none" in out
    assert signal.getsignal(signal.SIGALRM) is signal.SIG_DFL


def test_a_run_that_fails_exits_one_with_its_kind_and_diagnosis(capsys):
    """Review Focus 5: batteries of 1.0 cannot drive a 3 m arc; the run fails with ``battery_depleted``, the runner
    prints the kind and the diagnosis and exits 1, not 2 (a budget cut)."""
    argv = ["--grid", "12", "--agvs", "10", "--until", "600", "--slice", "60", "--battery", "1.0", "--budget", "600"]
    assert large_fleet.main(argv) == 1
    out = capsys.readouterr().out
    (time,) = printed(out, r"completed: NO, CUT SHORT: run failed at simulated ([\d.]+) s: battery_depleted")
    assert "failures: battery_depleted 1" in out
    (diagnosis,) = printed(out, r"diagnosis: (\{.*\})")
    found = json.loads(diagnosis)
    assert found["detail"]["cause"] == "arc" and len(found["vehicles"]) == 1 and f"{found['time']:.1f}" == time


# The printed counts. A world of 30 AGVs on 12 x 12 at 80 orders per AGV per hour has traffic waits, deadlocks and a
# pending queue that only grows; seed 35 ends at 241 with a deadlock reported unresolved, which fails the run (design
# §5.7: the runner exits 1 and prints its summary up to the failure), seed 5 runs to its end with make-way moves. The
# runner's summary is compared with counts the test takes from the event stream and from its own stepping of an
# identical world (the runner's `events` are the events processed plus those removed from the queue by
# `env.unschedule`).

SPAN, SLICE = 600.0, 100.0


def printed(out: str, pattern: str) -> tuple[str, ...]:
    found = re.search(pattern, out)
    assert found, pattern
    return found.groups()


@pytest.mark.parametrize(("seed", "present", "fails"), [(35, {"unresolved"}, True), (5, {"make_way"}, False)])
def test_the_printed_summary_equals_the_counts_of_an_independent_observer(seed, present, fails, capsys):
    argv = ["--grid", "12", "--agvs", "30", "--rate", "80", "--seed", str(seed), "--until", str(SPAN)]
    argv += ["--slice", str(SLICE)]
    assert large_fleet.main(argv) == (1 if fails else 0)
    out = capsys.readouterr().out

    env = Environment(seed=seed, log_level="CRITICAL")
    count = collections.Counter()
    open_waits: set[str] = set()
    most_open = 0
    completed: set[str] = set()

    def on_event(event):
        nonlocal most_open
        name = type(event).__name__
        if name == "TrafficWaitStarted":
            count["waits"] += 1
            open_waits.add(event.agv)
            most_open = max(most_open, len(open_waits))
        elif name == "TrafficWaitEnded":
            open_waits.discard(event.agv)
        elif name == "TrafficWaitStuck":
            count["stuck"] += 1
        elif name == "TrafficDeadlock":
            count["deadlocks"] += 1
            count["unresolved"] += event.victim is None
        elif name == "AgvRouted":
            count["make_way"] += event.reason == "make_way"
        elif name == "MissionConcluded":
            completed.add(event.mission)

    env.bus.subscribe(on_event, "*")
    world = large_fleet.build_world(env, grid=12, agvs=30, rate=80.0, seed=seed)
    steps = 0
    original_step = env.step

    def step():
        nonlocal steps
        steps += 1
        original_step()

    env.step = step  # type: ignore[method-assign]
    unscheduled = 0
    original_unschedule = env.unschedule

    def unschedule(event):
        nonlocal unscheduled
        original_unschedule(event)
        unscheduled += 1

    env.unschedule = unschedule  # type: ignore[method-assign]
    env.activate()
    largest_pending = 0
    slices = []
    t = 0.0
    failure = None
    while t < SPAN and failure is None:
        t = min(t + SLICE, SPAN)
        try:
            env.run(until=t)
        except RunFailure as error:  # the runner prints no line for the slice the failure ends
            failure = error
            continue
        largest_pending = max(largest_pending, len(world.coordinator.requests))
        slices.append(
            (
                f"{env.now:.0f}",
                str(len(world.requests)),
                str(len(completed)),
                str(len(world.coordinator.requests)),
                str(count["stuck"]),
                f"{world.utilization():.2f}",
            )
        )

    # the world is the stressed one the comment above describes
    assert count["waits"] > 100 and count["deadlocks"] > 5 and all(count[name] > 0 for name in present)
    assert largest_pending > 50 and most_open > 5 and 0 < len(completed) < len(world.requests)
    assert (failure is not None) is fails and (failure is None or failure.kind == "deadlock")
    if failure is not None:
        assert printed(out, r"completed: NO, CUT SHORT: run failed at simulated ([\d.]+) s: deadlock") == (
            f"{env.now:.1f}",
        )

    # one line per slice (sim_s, wall_s, events, subm, done, pend, waits, stuck, dlk, mw, maxopen, util, rss_mb): the
    # calibration reads its pending and done columns
    rows = re.findall(
        r"^ *(\d+) +[\d.]+ +\d+ +(\d+) +(\d+) +(\d+) +\d+ +(\d+) +\d+ +\d+ +\d+ +([\d.]+) +\d+$", out, re.M
    )
    assert rows == slices and len(rows) == (2 if fails else int(SPAN / SLICE))
    assert any(row[3] != "0" for row in rows)  # the pending column is not all zeros

    ((submitted, done, pending, largest),) = re.findall(
        r"orders: submitted (\d+), completed (\d+), pending queue (\d+), "
        r"largest pending queue at the end of a slice (\d+)",
        out,
    )
    assert (int(submitted), int(done), int(pending), int(largest)) == (
        len(world.requests),
        len(completed),
        len(world.coordinator.requests),
        largest_pending,
    )
    assert printed(out, r"events processed: (\d+)") == (str(steps + unscheduled),)
    assert printed(
        out,
        r"traffic: waits (\d+), stuck waits (\d+), deadlocks (\d+) \(([\d.]+) per simulated minute\), "
        r"make-way moves (\d+)",
    ) == (
        str(count["waits"]),
        str(count["stuck"]),
        str(count["deadlocks"]),
        f"{count['deadlocks'] / (env.now / 60):.3f}",  # over the time reached: the failure's for seed 8
        str(count["make_way"]),
    )
    assert printed(out, r"unresolved deadlocks: reported (\d+); largest number of waits open at once (\d+)") == (
        str(count["unresolved"]),
        str(most_open),
    )
    assert printed(out, r"fleet utilization: ([\d.]+)") == (f"{world.utilization():.3f}",)
    assert printed(out, r"simulated time reached: ([\d.]+) s") == (f"{env.now:.1f}",)


def test_the_runner_reports_the_peak_memory_in_megabytes(capsys):
    pytest.importorskip("resource")
    assert large_fleet.main(["--grid", "12", "--agvs", "10", "--until", "10", "--slice", "10"]) == 0
    (peak,) = printed(capsys.readouterr().out, r"peak resident memory: (\d+) MB")
    assert 20 <= int(peak) <= 8192  # an interpreter with the library loaded, not kilobytes and not bytes


def test_rate_is_orders_per_agv_per_hour():
    env = Environment(log_level="CRITICAL")
    world = large_fleet.build_world(env, controller="free", rate=60.0, **SMALL)
    env.run(until=600.0)
    expected = 60.0 * SMALL["agvs"] * 600.0 / 3600.0  # 100 orders, a Poisson count of standard deviation 10
    assert 70 <= len(world.requests) <= 130
    assert expected == 100.0


def test_both_seeds_matter():
    def draw(seed):
        env = Environment(seed=1, log_level="CRITICAL")
        env.enable_digest()
        world = large_fleet.build_world(env, seed=seed, **SMALL)
        env.run(until=60.0)
        return env.fingerprint().digest, tuple(agv.current_node.id for agv in world.agvs)

    one, two = draw(1), draw(2)
    assert one[0] != two[0] and one[1] != two[1]  # the starting nodes and the order stream both follow `seed`


def test_the_order_stream_follows_the_seed():
    def arrivals(seed):
        env = Environment(log_level="CRITICAL")
        world = large_fleet.build_world(env, controller="free", seed=seed, **SMALL)
        env.run(until=300.0)
        return [request.opened_at for request in world.requests]

    assert arrivals(1) == arrivals(1) and arrivals(1) != arrivals(2)


def test_the_controller_and_the_router_are_the_ones_named():
    from simulatte.intralogistics import routing
    from simulatte.intralogistics.traffic import FreeFlowController

    routers = {
        "default": routing.ShortestDistanceRouter,
        "astar": routing.ShortestDistanceRouter,
        "fastest": routing.FastestRouter,
        "congestion": routing.CongestionAwareRouter,
    }
    for name, kind in routers.items():
        router = large_fleet.build_world(Environment(log_level="CRITICAL"), router=name, **SMALL).fleet.router
        assert type(router) is kind
        if kind is routing.ShortestDistanceRouter:
            assert (router.algorithm == "astar") == (name == "astar")
    free = large_fleet.build_world(Environment(log_level="CRITICAL"), controller="free", **SMALL)
    reservation = large_fleet.build_world(Environment(log_level="CRITICAL"), controller="reservation", **SMALL)
    assert type(free.traffic) is FreeFlowController and type(reservation.traffic) is ReservationController


class Asking:
    """The fleet's router with a record of every request: who asked (the module of the caller), what for, and whether a
    kept search answered it (`routing.continued` ran)."""

    def __init__(self, router, answers: list[int]):
        self.router, self.answers = router, answers
        self.asked: list[tuple[str, str, bool, bool]] = []

    def route(self, request, view):
        before = len(self.answers)
        route = self.router.route(request, view)
        frame = sys._getframe(1)
        if frame.f_globals["__name__"] == "simulatte.intralogistics.lanes":  # every caller asks through lane_route
            frame = frame.f_back
        assert frame is not None
        caller = frame.f_globals["__name__"].rsplit(".", 1)[-1]
        self.asked.append((caller, request.purpose, not request.avoid, len(self.answers) > before))
        return route


def ask(monkeypatch, controller: str, router: str) -> tuple[Asking, large_fleet.World]:
    answers: list[int] = []
    continued = routing.continued
    monkeypatch.setattr(routing, "continued", lambda *args: answers.append(1) or continued(*args))
    env = Environment(seed=1, log_level="CRITICAL")
    world = large_fleet.build_world(env, controller=controller, router=router, **SMALL)
    asking = Asking(world.fleet.router, answers)
    # The wrapper is not a built-in router type, so the idle searches of the run check every route as it is returned
    # (the path of a router that is not built in: 1,421 route checks in the reservation world against 47 unwrapped);
    # the router gets the same requests, so the counts of kept searches are the same either way.
    world.fleet.router = asking  # type: ignore[assignment]
    env.run(until=300.0)
    return asking, world


@pytest.mark.parametrize("router", ["default", "fastest"])
@pytest.mark.parametrize("controller", ["reservation", "free"])
def test_the_librarys_own_callers_are_answered_from_kept_searches(controller, router, monkeypatch):
    # The routers' tests call them with requests and views of their own making. This one watches the callers of the
    # library (the view's route costs, which the slots rank by, the fleet's route checks of its commands, the travel and
    # its moves to rest and to make way) on the benchmark world: a caller that handed the router a wrapped view, a copy
    # of a node or a request that avoids something would lose the gain of a kept search with every route and fingerprint
    # unchanged.
    asking, world = ask(monkeypatch, controller, router)
    plain = [asked for asked in asking.asked if asked[2]]
    assert len(plain) > 150 and all(kept for *_, kept in plain)
    callers, purposes = ({asked[0] for asked in plain}, {asked[1] for asked in plain})
    assert callers == {"fleet", "travel", "view"}
    assert purposes == ({"travel", "rest", "make_way"} if controller == "reservation" else {"travel"})
    assert len(world.fleet.router.router._states) > 0


@pytest.mark.parametrize("router", ["astar", "congestion"])
@pytest.mark.parametrize("controller", ["reservation", "free"])
def test_a_search_is_never_kept_for_astar_or_for_a_request_with_a_penalty(controller, router, monkeypatch):
    # every request of this world has an AGV, so a congestion-aware request carries a penalty
    asking, world = ask(monkeypatch, controller, router)
    assert len(asking.asked) > 150 and not any(kept for *_, kept in asking.asked)
    assert len(getattr(asking.router, "base", asking.router)._states) == 0


# The documented world has 2,562 nodes and 4,962 arcs; the check of its layout bundle at the end of the test (see
# `check_bundles`; `pause_coverage` does not reach it) took 47 s of the test's 51 s under CPython 3.11 with coverage,
# traced line by line as on CPython 3.12 and 3.13, on a machine 2.4 times slower than a workstation (measured before
# the 3.12 floor), and the layout cannot be smaller or sampled: one layout.
@pytest.mark.timeout(240)
def test_the_world_has_the_bays_parking_areas_chargers_and_vehicles_it_documents():
    env = Environment(log_level="CRITICAL")
    world = large_fleet.build_world(env, grid=50, agvs=100)
    env.activate()
    assert (len(world.agvs), len(world.sites), world.nodes, world.arcs) == (100, 12, 2562, 4962)
    assert all(len(site.sources) == 2 and len(site.sinks) == 2 for site in world.sites)
    assert all(b.source and not b.sink for site in world.sites for b in site.sources)
    assert all(b.sink and not b.source for site in world.sites for b in site.sinks)
    assert len(world.fleet.parking_areas) == 8 and len(world.fleet.charging_stations) == 6
    assert len({b.node for site in world.sites for b in (*site.sources, *site.sinks)}) == 48
