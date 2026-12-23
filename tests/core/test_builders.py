from __future__ import annotations

import pytest

from simulatte.builders import (
    build_continuous_release_system,
    build_conwip_system,
    build_draco_system,
    build_focus_system,
    build_immediate_release_system,
    build_lumscor_system,
    build_slar_limit_system,
    build_slar_system,
    build_starvation_avoidance_system,
)
from simulatte.collectors import CurrentWorkloadCollector, ServerTimeSeries
from simulatte.dispatching_rules import shortest_processing_time
from simulatte.environment import Environment
from simulatte.job import ProductionJob
from simulatte.policies.continuous_release import ContinuousRelease
from simulatte.policies.conwip import ConWIP
from simulatte.policies.draco import Draco
from simulatte.policies.lumscor import LumsCor
from simulatte.policies.slar import Slar
from simulatte.policies.slar_limit import SlarLimit
from simulatte.psp import PreShopPool
from simulatte.scenario import Scenario


class TestBuildImmediateReleaseSystem:
    """Tests for the build_immediate_release_system function."""

    def test_shortest_processing_time_returns_processing_time(self) -> None:
        env = Environment()
        _, servers, _, _, _ = build_immediate_release_system(env=env, scenario=Scenario(n_servers=1))
        server = servers[0]
        job = ProductionJob(env=env, sku="F1", servers=[server], processing_times=[2.5], due_date=100.0)
        assert shortest_processing_time(job, server) == 2.5

    def test_build_immediate_release_system_with_shortest_processing_time(self) -> None:
        env = Environment()
        _, _, _, router, _ = build_immediate_release_system(
            env=env, scenario=Scenario(n_servers=3), priority_policies=shortest_processing_time
        )
        assert router.priority_policies is shortest_processing_time

    def test_build_immediate_release_system_basic(self) -> None:
        env = Environment()
        psp, servers, shop_floor, router, _ = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))

        assert psp is None
        assert len(servers) == 3
        assert shop_floor is not None
        assert router is not None
        assert all(server.env is env for server in servers)

    def test_build_immediate_release_system_with_options(self) -> None:
        env = Environment()
        psp, servers, shop_floor, router, _ = build_immediate_release_system(
            env=env,
            scenario=Scenario(n_servers=2, arrival_rate=0.5),
            collect_time_series=True,
        )

        assert psp is None
        assert len(servers) == 2
        # One ServerTimeSeries per server
        series = [c for c in env.collectors if isinstance(c, ServerTimeSeries)]
        assert [c.scope for c in series] == list(servers)


class TestPullSystemBuilders:
    """Tests for the pull system builder functions."""

    def test_build_lumscor_system(self) -> None:
        env = Environment()
        psp, servers, shop_floor, router, _ = build_lumscor_system(
            env=env,
            check_timeout=10.0,
            wl_norm_level=5.0,
            allowance_factor=2,
        )

        assert isinstance(psp, PreShopPool)
        assert router.psp is psp
        assert len(servers) == 6  # Default n_servers
        assert shop_floor is not None
        assert router is not None

    def test_build_slar_system(self) -> None:
        env = Environment()
        psp, servers, shop_floor, router, _ = build_slar_system(
            env=env,
            allowance_factor=3,
        )

        assert isinstance(psp, PreShopPool)
        assert router.psp is psp
        assert len(servers) == 6  # Default n_servers
        assert shop_floor is not None
        assert router is not None

    def test_build_slar_limit_system(self) -> None:
        from simulatte.shopfloor import CorrectedWIPStrategy

        env = Environment()
        psp, servers, shop_floor, router, _ = build_slar_limit_system(
            env=env,
            allowance_factor=3.0,
            wl_norm_level=5.0,
        )

        assert isinstance(psp, PreShopPool)
        assert router.psp is psp
        assert len(servers) == 6  # Default n_servers
        assert shop_floor is not None
        assert router is not None
        # SLAR-Limit requires CorrectedWIPStrategy
        assert isinstance(shop_floor.wip_strategy, CorrectedWIPStrategy)

    def test_build_conwip_system_runs_and_caps_wip(self) -> None:
        peak = 0
        with Environment(seed=42) as env:
            psp, servers, shop_floor, router, _ = build_conwip_system(env=env, wip_cap=8)

            def _sample_wip():
                nonlocal peak
                while True:
                    peak = max(peak, len(shop_floor.jobs))
                    yield env.timeout(0.5)

            env.process(_sample_wip())
            env.run(until=1000.0)

        assert psp is not None
        assert len(servers) == 6
        assert len(shop_floor.jobs_done) > 0
        assert peak > 0, "sampler never observed jobs on the floor"
        assert peak <= 8, f"ConWIP exceeded its WIP cap: peak={peak}"

    def test_build_continuous_release_system_runs(self) -> None:
        with Environment(seed=42) as env:
            psp, servers, shop_floor, router, _ = build_continuous_release_system(
                env=env, wl_norm_level=6.0, allowance_factor=2
            )
            env.run(until=1000.0)

        assert psp is not None
        assert len(servers) == 6
        assert len(shop_floor.jobs_done) > 0

    def test_build_starvation_avoidance_system_runs(self) -> None:
        with Environment(seed=42) as env:
            psp, servers, shop_floor, router, _ = build_starvation_avoidance_system(env=env)
            env.run(until=1000.0)

        assert psp is not None
        assert len(servers) == 6
        # Starvation-only release keeps the first server fed, so some jobs finish.
        assert len(shop_floor.jobs_done) > 0

    def test_starvation_avoidance_system_feeds_an_idle_server_one_job(self) -> None:
        env = Environment(seed=1)
        psp, (server,), shop_floor, _, _ = build_starvation_avoidance_system(
            env=env, scenario=Scenario(n_servers=1, arrival_rate=1e-9)
        )
        first, second, third = (
            ProductionJob(env=env, sku="F1", servers=[server], processing_times=[1.0], due_date=due)
            for due in (30.0, 20.0, 10.0)
        )
        psp.add(first)
        assert first in shop_floor.jobs  # the server is idle, so the arriving job is released at once
        env.run(until=0.5)
        psp.add(second)
        psp.add(third)
        assert list(psp.jobs) == [second, third]

        # Each time the server runs out of work it gets the oldest job of the pool, and only that one.
        env.run(until=1.5)
        assert list(psp.jobs) == [third]
        env.run(until=2.5)
        assert psp.empty


class TestScenarioShopTypes:
    """Builders compose with non-default Scenario shop-type presets."""

    def test_immediate_release_on_pure_job_shop(self) -> None:
        with Environment(seed=42) as env:
            psp, servers, shop_floor, router, _ = build_immediate_release_system(
                env=env, scenario=Scenario.pure_job_shop()
            )
            env.run(until=1000.0)

        assert psp is None  # immediate-release push baseline
        assert len(servers) == 6
        assert len(shop_floor.jobs_done) > 0
        # Pure Job Shop: routing length U[1, M], undirected.
        for job in shop_floor.jobs_done:
            assert 1 <= len(job.servers) <= len(servers)
            assert len(set(job.servers)) == len(job.servers)  # no re-entry

    def test_immediate_release_on_general_flow_shop(self) -> None:
        with Environment(seed=42) as env:
            psp, servers, shop_floor, router, _ = build_immediate_release_system(
                env=env, scenario=Scenario.general_flow_shop()
            )
            env.run(until=1000.0)

        assert psp is None
        assert len(servers) == 6
        assert len(shop_floor.jobs_done) > 0
        # General Flow Shop: variable length, but each routing is directed (ascending index).
        saw_partial_routing = False
        for job in shop_floor.jobs_done:
            indices = [servers.index(s) for s in job.servers]
            assert indices == sorted(indices)
            assert len(set(indices)) == len(indices)
            saw_partial_routing = saw_partial_routing or len(indices) < len(servers)
        assert saw_partial_routing  # at least some orders skip stations (length < M)

    def test_immediate_release_on_pure_flow_shop(self) -> None:
        with Environment(seed=42) as env:
            psp, servers, shop_floor, router, _ = build_immediate_release_system(
                env=env, scenario=Scenario.pure_flow_shop()
            )
            env.run(until=1000.0)

        assert psp is None
        assert len(servers) == 6
        # Pure Flow Shop is stable only because the arrival rate is derived for E[L]=M;
        # if it naively reused the job-shop rate (1/0.641) the queue would explode.
        assert len(shop_floor.jobs_done) > 0
        for job in shop_floor.jobs_done:
            assert list(job.servers) == list(servers)

    def test_immediate_release_pure_job_shop_with_twk_due_dates(self) -> None:
        k = 8.74  # FOCUS pure-job-shop allowance factor (6 work centres)
        with Environment(seed=42) as env:
            psp, servers, shop_floor, router, _ = build_immediate_release_system(
                env=env, scenario=Scenario.single(twk_allowance_factor=k)
            )
            env.run(until=1000.0)

        assert len(shop_floor.jobs_done) > 0
        for job in shop_floor.jobs_done:
            expected_due = job.created_at + k * sum(job.processing_times)
            assert job.due_date == pytest.approx(expected_due)

    def test_lumscor_runs_on_general_flow_shop(self) -> None:
        with Environment(seed=42) as env:
            psp, servers, sf, router, _ = build_lumscor_system(
                env=env,
                scenario=Scenario.general_flow_shop(),
                check_timeout=10.0,
                wl_norm_level=6.0,
                allowance_factor=2,
            )
            env.run(until=1000.0)
        assert len(sf.jobs_done) > 0
        for job in sf.jobs_done:
            idx = [servers.index(s) for s in job.servers]
            assert idx == sorted(idx)


class TestCollectWorkload:
    """Tests for the collect_workload parameter on all builder functions."""

    @staticmethod
    def _workload(env: Environment) -> list[CurrentWorkloadCollector]:
        return [c for c in env.collectors if isinstance(c, CurrentWorkloadCollector)]

    def test_build_immediate_release_collect_workload_false(self) -> None:
        env = Environment()
        _, _, shop_floor, _, _ = build_immediate_release_system(env=env, scenario=Scenario(n_servers=2))
        assert self._workload(env) == []
        assert env.collectors == (shop_floor.metrics,)  # only the default EMA collector

    def test_build_immediate_release_collect_workload_true(self) -> None:
        env = Environment()
        _, _, shop_floor, _, _ = build_immediate_release_system(
            env=env, scenario=Scenario(n_servers=2), collect_workload=True
        )
        assert [c.scope for c in self._workload(env)] == [shop_floor]

    def test_build_lumscor_collect_workload_true(self) -> None:
        env = Environment()
        _, _, shop_floor, _, _ = build_lumscor_system(
            env=env, check_timeout=10.0, wl_norm_level=5.0, allowance_factor=2, collect_workload=True
        )
        assert [c.scope for c in self._workload(env)] == [shop_floor]

    def test_build_slar_collect_workload_true(self) -> None:
        env = Environment()
        _, _, shop_floor, _, _ = build_slar_system(env=env, allowance_factor=3.0, collect_workload=True)
        assert [c.scope for c in self._workload(env)] == [shop_floor]

    def test_build_slar_limit_collect_workload_true(self) -> None:
        env = Environment()
        _, _, shop_floor, _, _ = build_slar_limit_system(
            env=env,
            allowance_factor=3.0,
            wl_norm_level=5.0,
            collect_workload=True,
        )
        assert [c.scope for c in self._workload(env)] == [shop_floor]


class TestBuiltSystemPolicyField:
    """The fifth ``policy`` field exposes the wired release/dispatching policy."""

    def test_lumscor_returns_policy_instance(self) -> None:
        env = Environment()
        result = build_lumscor_system(env=env, check_timeout=10.0, wl_norm_level=5.0, allowance_factor=2)
        assert isinstance(result.policy, LumsCor)
        # Named-field access works alongside positional unpacking.
        assert result.router is result[3]
        assert result.policy is result[4]
        # Identity link: the returned policy is the *same* instance that wired
        # itself into the shop. LumsCor's only bound observable hook is the
        # completion lambda it registers on the shopfloor; its closure captures
        # the policy instance. (_processing_end_callbacks: no public accessor.)
        lambdas = result.shop_floor._processing_end_callbacks
        assert any(
            (closure := getattr(cb, "__closure__", None)) is not None
            and any(cell.cell_contents is result.policy for cell in closure)
            for cb in lambdas
        )

    def test_slar_returns_policy_instance(self) -> None:
        env = Environment()
        result = build_slar_system(env=env, allowance_factor=3.0)
        assert isinstance(result.policy, Slar)
        # Identity link: the completion hook is result.policy._consider_release,
        # a bound method of the returned instance. (_processing_end_callbacks:
        # no public accessor.)
        callbacks = result.shop_floor._processing_end_callbacks
        assert any(getattr(cb, "__self__", None) is result.policy for cb in callbacks)

    def test_slar_limit_returns_policy_instance(self) -> None:
        env = Environment()
        result = build_slar_limit_system(env=env, allowance_factor=3.0, wl_norm_level=5.0)
        assert isinstance(result.policy, SlarLimit)
        # Identity link: same bound completion hook as Slar (inherited).
        callbacks = result.shop_floor._processing_end_callbacks
        assert any(getattr(cb, "__self__", None) is result.policy for cb in callbacks)

    def test_draco_returns_policy_instance(self) -> None:
        env = Environment()
        result = build_draco_system(env=env, wip_target=8, loop_target=4)
        assert isinstance(result.policy, Draco)
        # Identity link: the router's priority rule is result.policy.priority_policy,
        # a bound method of the returned instance.
        assert getattr(result.router.priority_policies, "__self__", None) is result.policy

    def test_conwip_returns_policy_instance(self) -> None:
        env = Environment()
        result = build_conwip_system(env=env, wip_cap=8)
        assert isinstance(result.policy, ConWIP)
        # Identity link: the PSP arrival callback is result.policy.on_arrival_release,
        # a bound method of the returned instance. (_arrival_callbacks: no public
        # accessor on PreShopPool.)
        assert isinstance(result.psp, PreShopPool)
        assert any(getattr(cb, "__self__", None) is result.policy for cb in result.psp._arrival_callbacks)

    def test_continuous_release_returns_policy_instance(self) -> None:
        env = Environment()
        result = build_continuous_release_system(env=env, wl_norm_level=6.0)
        assert isinstance(result.policy, ContinuousRelease)
        # Identity link: the PSP arrival callback is result.policy.on_arrival_release,
        # a bound method of the returned instance. (_arrival_callbacks: no public
        # accessor on PreShopPool.)
        assert isinstance(result.psp, PreShopPool)
        assert any(getattr(cb, "__self__", None) is result.policy for cb in result.psp._arrival_callbacks)

    def test_immediate_release_has_no_policy(self) -> None:
        env = Environment()
        result = build_immediate_release_system(env=env)
        assert result.policy is None

    def test_focus_has_no_policy(self) -> None:
        env = Environment()
        result = build_focus_system(env=env)
        # FOCUS dispatching stays reachable via the router, not as a policy object.
        assert result.policy is None
        assert result.router.priority_policies is not None

    def test_starvation_avoidance_has_no_policy(self) -> None:
        env = Environment()
        result = build_starvation_avoidance_system(env=env)
        assert result.policy is None

    def test_five_target_unpacking_works(self) -> None:
        env = Environment()
        psp, servers, shop_floor, router, policy = build_conwip_system(env=env, wip_cap=8)
        assert isinstance(psp, PreShopPool)
        assert len(servers) == 6
        assert shop_floor is not None
        assert router is not None
        assert isinstance(policy, ConWIP)


@pytest.mark.parametrize(
    "builder,kwargs",
    [
        (build_immediate_release_system, {}),
        (build_focus_system, {}),
        (build_lumscor_system, {"check_timeout": 5.0, "wl_norm_level": 6.0, "allowance_factor": 2}),
        (build_slar_system, {"allowance_factor": 2}),
        (build_slar_limit_system, {"allowance_factor": 2, "wl_norm_level": 6.0}),
        (build_draco_system, {"wip_target": 10.0, "loop_target": 2.0}),
        (build_conwip_system, {"wip_cap": 3}),
        (build_continuous_release_system, {"wl_norm_level": 6.0}),
        (build_starvation_avoidance_system, {}),
    ],
)
def test_builders_can_disable_default_metrics(builder, kwargs) -> None:
    with Environment() as env:
        system = builder(env=env, default_metrics=False, **kwargs)
        assert system.shop_floor.metrics is None
        assert not env.collectors
