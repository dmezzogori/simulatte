from __future__ import annotations

from collections.abc import Callable
from functools import partial
from unittest.mock import Mock

import pytest

from simulatte.dispatching_rules import planned_slack_time
from simulatte.environment import Environment
from simulatte.job import ProductionJob
from simulatte.policies.slar import Slar
from simulatte.policies.slar_limit import SlarLimit
from simulatte.psp import PreShopPool
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor


def test_slar_release_when_server_empty() -> None:
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    # Add a job to shopfloor and process it
    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=10.0)
    sf.add(job1)

    # Advance env so server is busy when psp.add fires on_arrival(starvation_avoidance).
    # Without this, job2 would be released on arrival rather than by the
    # idle-prevention branch when job1 completes — the case under test.
    env.run(until=0.01)

    # Add a candidate job to PSP (starts at same server)
    job2 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=20.0)
    psp.add(job2)
    assert job2 in psp.jobs  # not released by starvation_avoidance

    # Run until job1 finishes - this triggers job_processing_end
    env.run(until=2)

    # job2 should be released from PSP when server becomes empty
    assert job2 not in psp.jobs


def test_slar_release_when_queue_has_one() -> None:
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    # Add two jobs to shopfloor - one processing, one waiting
    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[2.0], due_date=10.0)
    job2 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[2.0], due_date=15.0)
    sf.add(job1)
    sf.add(job2)

    # Advance env so server is busy when psp.add fires on_arrival(starvation_avoidance).
    env.run(until=0.01)

    # Add candidate job to PSP
    job3 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=20.0)
    psp.add(job3)
    assert job3 in psp.jobs  # not released by starvation_avoidance

    # At t=2 job1 finishes: queue has exactly 1 (job2) -> postponed release of job3
    # scheduled with a ~0.001 delay. Run past the delay.
    env.run(until=3)

    assert job3 not in psp.jobs


def test_slar_no_release_when_no_candidates() -> None:
    env = Environment()
    sf = ShopFloor(env=env)
    server1 = Server(env=env, capacity=1, shopfloor=sf)
    server2 = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    # Add jobs to server1 and server2 so neither is idle when psp.add fires
    # the on_arrival(starvation_avoidance) callback.
    job1 = ProductionJob(env=env, sku="A", servers=[server1], processing_times=[1.0], due_date=10.0)
    blocker = ProductionJob(env=env, sku="B", servers=[server2], processing_times=[100.0], due_date=1000.0)
    sf.add(job1)
    sf.add(blocker)
    env.run(until=0.01)

    # Add candidate job to PSP that starts at server2 (different server)
    job2 = ProductionJob(env=env, sku="B", servers=[server2], processing_times=[1.0], due_date=20.0)
    psp.add(job2)

    # Run until job1 finishes
    env.run(until=2)

    # job2 should stay in PSP because it doesn't start at server1
    assert job2 in psp.jobs


def test_slar_selects_minimum_pst_job() -> None:
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    # Add processing job
    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=10.0)
    sf.add(job1)

    # Advance env so server is busy when psp.add fires on_arrival(starvation_avoidance);
    # otherwise both candidates would be released on arrival, bypassing the
    # idle-prevention branch (and its minimum-PST selection) under test.
    env.run(until=0.01)

    # Add two candidate jobs with different due dates (affects PST)
    job_urgent = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=5.0)
    job_relaxed = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=50.0)
    psp.add(job_urgent)
    psp.add(job_relaxed)
    assert job_urgent in psp.jobs and job_relaxed in psp.jobs  # neither released by starvation_avoidance

    env.run(until=2)

    # The urgent job (lower PST/more urgent) should be released; the relaxed
    # one stays in PSP because the idle-prevention branch only releases one.
    assert job_urgent not in psp.jobs
    assert job_relaxed in psp.jobs


def test_slar_negative_pst_release() -> None:
    """Urgent-in-PSP branch: release a negative-PST PSP job when all queued jobs are non-urgent.

    Covers the branch where:
    - Queue has 2+ jobs (not empty, not has_one)
    - All queued jobs have positive PST (non-urgent)
    - An urgent job (negative PST) in PSP gets released (min proc-time).
    """
    env = Environment()
    sf = ShopFloor(env=env)
    # Use capacity=2 so multiple jobs can queue while two are processing
    server = Server(env=env, capacity=2, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    # Two long-running jobs with far due dates (positive PST)
    processing_job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[5.0], due_date=1000.0)
    processing_job2 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[5.0], due_date=1000.0)
    sf.add(processing_job1)
    sf.add(processing_job2)

    # Three queued jobs with far due dates (positive PST).
    # When one processing job finishes, a queued job starts, leaving 2 in queue
    # -> triggers the urgent-in-PSP branch (non-empty queue, all non-urgent).
    queued_job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=1000.0)
    queued_job2 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=1000.0)
    queued_job3 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=1000.0)
    sf.add(queued_job1)
    sf.add(queued_job2)
    sf.add(queued_job3)

    # Wait until queue has 3 jobs
    env.run(until=0.1)
    assert len(server.queue) == 3

    # Candidate urgent PSP job (negative PST, short proc time)
    urgent_job = ProductionJob(
        env=env,
        sku="A",
        servers=[server],
        processing_times=[0.5],
        due_date=env.now - 10.0,  # already past due -> negative PST
    )
    psp.add(urgent_job)

    # At t=5 one processing job finishes. Queue now has 2 non-urgent jobs, so
    # the urgent-in-PSP branch releases urgent_job immediately.
    env.run(until=6)

    assert urgent_job not in list(psp.jobs)


def test_slar_no_release_when_urgent_job_in_queue() -> None:
    """Covers the branch where the queued mix contains at least one urgent job.

    When a queued job is already urgent and the queue length is >= 2, SLAR
    skips both the urgent-in-PSP branch (priority will dispatch the queued
    urgent next) and the drain-safety-net branch. No release happens.
    """
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    # Processing job, slow, non-urgent due date
    job_proc = ProductionJob(env=env, sku="A", servers=[server], processing_times=[2.0], due_date=1000.0)
    # Two queued jobs: one urgent (past due), one non-urgent
    job_urgent_q = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=-10.0)
    job_normal_q = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=1000.0)
    sf.add(job_proc)
    sf.add(job_urgent_q)
    sf.add(job_normal_q)

    # Advance env so server is busy when psp.add fires on_arrival(starvation_avoidance).
    env.run(until=0.01)

    # PSP candidate (non-urgent) that would be picked if any SLAR branch triggered
    psp_candidate = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=1000.0)
    psp.add(psp_candidate)

    # Run past completion of job_proc at t=2. Queue at trigger moment has 2 jobs,
    # one urgent -> urgent-insertion skipped, drain-safety-net skipped (len != 1).
    env.run(until=3)

    assert psp_candidate in list(psp.jobs)


def test_slar_no_psp_candidate_for_postponed_release() -> None:
    """Covers the branch where queue has exactly 1 but PSP has no candidate.

    Drain-safety-net attempts a postponed release but finds no PSP job starting
    at the triggering server, so nothing happens.
    """
    env = Environment()
    sf = ShopFloor(env=env)
    server_a = Server(env=env, capacity=1, shopfloor=sf)
    server_b = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    # Two jobs on server_a (one processes, one queues) -> queue == 1 at completion.
    # Block server_b too so starvation_avoidance doesn't release other_psp on arrival.
    job1 = ProductionJob(env=env, sku="A", servers=[server_a], processing_times=[2.0], due_date=1000.0)
    job2 = ProductionJob(env=env, sku="A", servers=[server_a], processing_times=[2.0], due_date=1000.0)
    blocker_b = ProductionJob(env=env, sku="C", servers=[server_b], processing_times=[100.0], due_date=1000.0)
    sf.add(job1)
    sf.add(job2)
    sf.add(blocker_b)
    env.run(until=0.01)

    # PSP candidate starts at a DIFFERENT server -> no release possible.
    other_psp = ProductionJob(env=env, sku="B", servers=[server_b], processing_times=[1.0], due_date=1000.0)
    psp.add(other_psp)

    env.run(until=3)

    assert other_psp in list(psp.jobs)


def test_slar_postponed_release_delay() -> None:
    """has_one-queue branch: PSP candidate is released via a postponed SimPy process.

    At the completion tick the PSP job is still in PSP; after the 0.001 delay
    it has been moved to the shopfloor.
    """
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    # Two jobs on server: one processing, one queued -> queue will have exactly 1
    # when job1 finishes.
    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[2.0], due_date=10.0)
    job2 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[2.0], due_date=15.0)
    sf.add(job1)
    sf.add(job2)

    # Advance env so server is busy when psp.add fires on_arrival(starvation_avoidance).
    env.run(until=0.01)

    # PSP candidate
    job3 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=20.0)
    psp.add(job3)

    # Stop between the completion event (t=2.0) and the postponed release
    # timeout (t=2.001). job3 should already be removed from PSP but not yet
    # added to the shopfloor.
    env.run(until=2.0005)
    assert job3 not in psp.jobs
    assert job3 not in sf.jobs

    # After the timeout elapses, the shopfloor has received job3.
    env.run(until=2.1)
    assert job3 in sf.jobs


@pytest.mark.parametrize("policy", [Slar, partial(SlarLimit, wl_norm=100.0)], ids=["slar", "slar_limit"])
def test_slar_postponed_job_is_out_of_the_pool_for_the_next_rule(policy: Callable[..., Slar]) -> None:
    """A rule called after SLAR at the same end of an operation finds the postponed job gone, and releases another."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    policy(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    pools: list[list[ProductionJob]] = []

    def release_oldest(_job: ProductionJob, _server: Server) -> None:
        pools.append(list(psp.jobs))
        psp.release(pools[-1][0])

    sf.on_processing_end(release_oldest)

    # One job processing and one queued: at t=2 one job is left in the queue.
    sf.add(ProductionJob(env=env, sku="A", servers=[server], processing_times=[2.0], due_date=1000.0))
    sf.add(ProductionJob(env=env, sku="A", servers=[server], processing_times=[2.0], due_date=1000.0))
    env.run(until=0.01)

    postponed = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=100.0)
    other = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=200.0)
    psp.add(postponed)
    psp.add(other)

    env.run(until=2.0005)
    assert pools == [[other]]
    assert other in sf.jobs
    assert postponed not in sf.jobs

    env.run(until=2.1)
    assert postponed in sf.jobs


def test_slar_pst_priority_orders_queue_correctly() -> None:
    """Jobs in the server queue must be ordered by PST when using SLAR's priority policy.

    This verifies the integration between the PST dispatching rule and the
    ServerPriorityRequest, ensuring that jobs with lower PST (more urgent)
    are processed before jobs with higher PST.
    """
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    pst_policy = planned_slack_time(allowance=2.0)

    # Blocker occupies the server so subsequent jobs queue up
    blocker = ProductionJob(
        env=env,
        sku="BLOCK",
        servers=[server],
        processing_times=[10.0],
        due_date=1000.0,
        priority_policy=pst_policy,
    )
    sf.add(blocker)
    env.run(until=0.01)

    # Add three jobs with different due dates (and thus different PSTs).
    # Lower due_date -> lower PST -> more urgent -> should process first.
    job_relaxed = ProductionJob(
        env=env,
        sku="RELAXED",
        servers=[server],
        processing_times=[1.0],
        due_date=50.0,
        priority_policy=pst_policy,
    )
    job_medium = ProductionJob(
        env=env,
        sku="MEDIUM",
        servers=[server],
        processing_times=[1.0],
        due_date=20.0,
        priority_policy=pst_policy,
    )
    job_urgent = ProductionJob(
        env=env,
        sku="URGENT",
        servers=[server],
        processing_times=[1.0],
        due_date=8.0,
        priority_policy=pst_policy,
    )
    # Add in non-PST order to verify priority sorting, not insertion order
    sf.add(job_relaxed)
    sf.add(job_medium)
    sf.add(job_urgent)

    env.run()

    # Verify processing order: urgent first, then medium, then relaxed
    urgent_exit = job_urgent.servers_exit_at[server]
    medium_exit = job_medium.servers_exit_at[server]
    relaxed_exit = job_relaxed.servers_exit_at[server]
    assert urgent_exit is not None and medium_exit is not None and relaxed_exit is not None
    assert urgent_exit < medium_exit
    assert medium_exit < relaxed_exit


def test_slar_urgent_psp_job_processes_before_non_urgent_queued() -> None:
    """An urgent PSP job released into the queue should process before
    a non-urgent queued job, thanks to PST-based priority ordering.

    When the trigger fires with queue=1 (non-urgent) and an urgent PSP job exists,
    the urgent-insertion branch releases the urgent job immediately. The priority
    policy ensures the urgent job gets the server first.
    """
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    pst_policy = planned_slack_time(allowance=2.0)
    Slar(shopfloor=sf, psp=psp, router=Mock(), allowance_factor=2)

    job1 = ProductionJob(
        env=env,
        sku="J1",
        servers=[server],
        processing_times=[5.0],
        due_date=100.0,
        priority_policy=pst_policy,
    )
    job2 = ProductionJob(
        env=env,
        sku="J2",
        servers=[server],
        processing_times=[3.0],
        due_date=50.0,
        priority_policy=pst_policy,
    )
    sf.add(job1)
    sf.add(job2)

    # PSP candidate with a very tight due date (urgent, negative PST).
    # The urgent-insertion branch releases it immediately; priority ordering
    # puts it ahead of job2.
    job3 = ProductionJob(
        env=env,
        sku="J3",
        servers=[server],
        processing_times=[2.0],
        due_date=3.0,
        priority_policy=pst_policy,
    )
    psp.add(job3)

    env.run()

    # Urgent job3 must process before non-urgent job2
    j3_exit = job3.servers_exit_at[server]
    j2_exit = job2.servers_exit_at[server]
    assert j3_exit is not None and j2_exit is not None
    assert j3_exit < j2_exit
