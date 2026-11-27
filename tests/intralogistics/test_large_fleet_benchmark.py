"""`benchmarks/large_fleet.py` (spec §8.4): a small world runs under both controllers and completes orders, one seed
gives one fingerprint, the network is one-way along the lattice and two-way on the spurs, and the runner reports a
run cut by its budget with a non-zero exit status. The 8-hour target run is a measurement, not a test (P9)."""

from __future__ import annotations

import collections
import signal

import pytest

from benchmarks import large_fleet
from simulatte.environment import Environment
from simulatte.intralogistics.order import OrderStatus

SMALL = {"grid": 12, "agvs": 10}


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
def test_a_small_world_completes_orders_and_one_seed_gives_one_fingerprint(controller):
    world, digest = run(controller)
    assert any(order.status is OrderStatus.COMPLETED for order in world.orders)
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
    assert world.orders


def test_the_runner_prints_a_fingerprint_per_slice_and_exits_zero(capsys):
    args = ["--grid", "12", "--agvs", "10", "--until", "120", "--slice", "60", "--digest", "--cross-every", "1"]
    assert large_fleet.main(args) == 0
    out = capsys.readouterr().out
    digest = run("reservation")[1]
    assert f"fingerprint: {digest}" in out
    assert "completed: yes" in out and out.count(digest) == 2


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="the budget alarm needs SIGALRM")
def test_a_run_cut_by_its_budget_exits_one(capsys):
    assert (
        large_fleet.main(["--grid", "12", "--agvs", "10", "--until", "600", "--slice", "60", "--budget", "1e-9"]) == 1
    )
    assert "completed: NO, CUT SHORT" in capsys.readouterr().out
    assert signal.getsignal(signal.SIGALRM) is signal.SIG_DFL
