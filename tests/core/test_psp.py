from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.job import ProductionJob
from simulatte.psp import PreShopPool
from simulatte.server import Server
from simulatte.shopfloor import OperationStarted, ShopFloor


def test_psp_add_remove_sets_exit_time() -> None:
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1], due_date=5)
    psp = PreShopPool(env=env, shopfloor=sf)

    assert len(psp) == 0
    psp.add(job)
    assert len(psp) == 1

    removed = psp.remove()
    assert removed is job
    assert job.psp_exit_at == env.now


def test_psp_signal_new_job_triggers_event() -> None:
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1], due_date=5)
    psp = PreShopPool(env=env, shopfloor=sf)

    events = []

    def listener():
        while True:
            j = yield psp.new_job
            events.append(j)

    env.process(listener())
    # Prime the listener so it is waiting on the current new_job event
    env.run(until=0.0001)
    psp.add(job)
    env.run(until=0.1)

    assert events == [job]


def test_psp_contains() -> None:
    """PSP __contains__ should return True for jobs in the pool."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1], due_date=5)
    job2 = ProductionJob(env=env, sku="B", servers=[server], processing_times=[1], due_date=5)
    psp = PreShopPool(env=env, shopfloor=sf)

    psp.add(job1)
    assert job1 in psp
    assert job2 not in psp


def test_psp_getitem() -> None:
    """PSP __getitem__ should return job by index."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1], due_date=5)
    job2 = ProductionJob(env=env, sku="B", servers=[server], processing_times=[1], due_date=5)
    psp = PreShopPool(env=env, shopfloor=sf)

    psp.add(job1)
    psp.add(job2)
    assert psp[0] is job1
    assert psp[1] is job2


def test_psp_empty() -> None:
    """PSP empty property should reflect pool state."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1], due_date=5)
    psp = PreShopPool(env=env, shopfloor=sf)

    assert psp.empty
    psp.add(job)
    assert not psp.empty


def test_psp_remove_specific_job() -> None:
    """PSP remove with specific job should remove that job."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1], due_date=5)
    job2 = ProductionJob(env=env, sku="B", servers=[server], processing_times=[1], due_date=5)
    psp = PreShopPool(env=env, shopfloor=sf)

    psp.add(job1)
    psp.add(job2)

    removed = psp.remove(job=job2)
    assert removed is job2
    assert job2 not in psp
    assert job1 in psp


def test_psp_remove_specific_job_not_found() -> None:
    """PSP remove with job not in pool should raise ValueError."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1], due_date=5)
    job2 = ProductionJob(env=env, sku="B", servers=[server], processing_times=[1], due_date=5)
    psp = PreShopPool(env=env, shopfloor=sf)

    psp.add(job1)

    with pytest.raises(ValueError, match="not found"):
        psp.remove(job=job2)


def test_psp_new_job_multiple_consumers_can_double_remove() -> None:
    """Multiple listeners to new_job can race and double-remove the same job.

    This test demonstrates the hazard: `new_job` is a broadcast signal and all
    waiting consumers will receive the same job instance. If more than one
    consumer attempts to `remove(job=...)`, the second one will raise.
    """
    from simulatte.typing import ProcessGenerator

    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    def consumer() -> ProcessGenerator:
        while True:
            job: ProductionJob = yield psp.new_job
            psp.remove(job=job)

    env.process(consumer())
    env.process(consumer())

    # Ensure both consumers are waiting on the current new_job event.
    env.run(until=0.0001)

    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[1], due_date=5)
    psp.add(job)

    with pytest.raises(ValueError, match="not found"):
        env.run(until=0.1)


def test_psp_release_removes_and_adds_to_shopfloor() -> None:
    """release() should remove job from PSP, add to shopfloor, and start processing."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[5], due_date=20)
    psp.add(job)

    assert job in psp
    assert job not in sf.jobs

    psp.release(job)

    assert job not in psp
    assert job in sf.jobs
    assert sf.wip[server] == pytest.approx(5.0)

    env.run()
    assert job.done


def test_psp_release_sets_exit_timestamp() -> None:
    """release() should set psp_exit_at on the job."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[5], due_date=20)
    psp.add(job)
    psp.release(job)

    assert job.psp_exit_at == env.now


def test_psp_release_job_not_found() -> None:
    """release() should raise ValueError if job is not in the pool."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[5], due_date=20)

    with pytest.raises(ValueError, match="not found"):
        psp.release(job)


def test_psp_jobs_starting_at() -> None:
    """jobs_starting_at() should return only jobs whose routing starts at the given server."""
    env = Environment()
    sf = ShopFloor(env=env)
    server1 = Server(env=env, capacity=1, shopfloor=sf)
    server2 = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    job_s1 = ProductionJob(env=env, sku="A", servers=[server1, server2], processing_times=[3, 4], due_date=20)
    job_s2 = ProductionJob(env=env, sku="B", servers=[server2, server1], processing_times=[3, 4], due_date=20)
    job_s1b = ProductionJob(env=env, sku="C", servers=[server1], processing_times=[5], due_date=20)

    psp.add(job_s1)
    psp.add(job_s2)
    psp.add(job_s1b)

    starting_at_s1 = psp.jobs_starting_at(server1)
    assert starting_at_s1 == [job_s1, job_s1b]

    starting_at_s2 = psp.jobs_starting_at(server2)
    assert starting_at_s2 == [job_s2]


def test_psp_jobs_starting_at_empty() -> None:
    """jobs_starting_at() should return empty list when no jobs match."""
    env = Environment()
    sf = ShopFloor(env=env)
    server1 = Server(env=env, capacity=1, shopfloor=sf)
    server2 = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    job = ProductionJob(env=env, sku="A", servers=[server1], processing_times=[5], due_date=20)
    psp.add(job)

    assert psp.jobs_starting_at(server2) == []


def test_psp_on_arrival_callback() -> None:
    """on_arrival() should invoke callback each time a job is added."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    received: list[ProductionJob] = []

    def on_arrival(job: ProductionJob, pool: PreShopPool) -> None:
        received.append(job)

    psp.on_arrival(on_arrival)

    job1 = ProductionJob(env=env, sku="A", servers=[server], processing_times=[5], due_date=20)
    psp.add(job1)

    job2 = ProductionJob(env=env, sku="B", servers=[server], processing_times=[5], due_date=20)
    psp.add(job2)

    assert received == [job1, job2]


def test_psp_on_arrival_no_priming_needed() -> None:
    """on_arrival() should work without env.run() between registration and add."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    received: list[ProductionJob] = []
    psp.on_arrival(lambda job, pool: received.append(job))

    # Add immediately without priming — callback should still fire
    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[5], due_date=20)
    psp.add(job)

    assert received == [job]


def test_psp_on_arrival_multiple_callbacks() -> None:
    """Multiple on_arrival() callbacks should all be invoked in registration order."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    calls_a: list[ProductionJob] = []
    calls_b: list[ProductionJob] = []

    psp.on_arrival(lambda job, pool: calls_a.append(job))
    psp.on_arrival(lambda job, pool: calls_b.append(job))

    job = ProductionJob(env=env, sku="A", servers=[server], processing_times=[5], due_date=20)
    psp.add(job)

    assert calls_a == [job]
    assert calls_b == [job]


def test_psp_remove_emits_exit_reason_and_location() -> None:
    from simulatte.events import Event
    from simulatte.psp import PspExited

    env = Environment(debug=True)
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    jobs = [ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=5.0) for _ in range(3)]
    seen: list[Event] = []
    env.bus.subscribe(seen.append, (PspExited,))
    for job in jobs:
        psp.add(job)

    psp.remove()
    psp.remove(job=jobs[2], reason="postponed")
    psp.release(jobs[1])

    assert [(e.job, e.reason) for e in seen if isinstance(e, PspExited)] == [
        (jobs[0].id, "removed"),
        (jobs[2].id, "postponed"),
        (jobs[1].id, "released"),
    ]
    locations = {job.id: env.entities.snapshot()[job.id]["location"] for job in jobs}
    # released and postponed jobs are in transit; a removed job is nowhere
    assert locations == {jobs[0].id: None, jobs[1].id: "transit", jobs[2].id: "transit"}


CHANGES: dict[str, Callable[[Any, Any, Any, Any], object]] = {
    "psp.add": lambda psp, floor, pooled, new: psp.add(new),
    "psp.remove": lambda psp, floor, pooled, new: psp.remove(job=pooled),
    "psp.release": lambda psp, floor, pooled, new: psp.release(pooled),
    "shopfloor.add": lambda psp, floor, pooled, new: floor.add(new),
    "ProductionJob": lambda psp, floor, pooled, new: ProductionJob(
        env=psp.env, sku="B", servers=floor.servers, processing_times=[1.0], due_date=9.0
    ),
}


@pytest.mark.parametrize("heard", [False, True], ids=["unheard", "digest"])
@pytest.mark.parametrize("change", CHANGES)
def test_a_change_by_a_subscriber_is_refused_and_changes_nothing(change: str, heard: bool) -> None:
    """Refused whether or not anybody listens to the events of the call; made after the run, it succeeds."""
    env = Environment()
    if heard:
        env.enable_digest()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)
    first, pooled, new = (
        ProductionJob(env=env, sku="A", servers=[server], processing_times=[1.0], due_date=5.0) for _ in range(3)
    )
    psp.add(pooled)
    unchanged: list[bool] = []

    def react(event: OperationStarted) -> None:
        before = env.entities.snapshot()
        with pytest.raises(RuntimeError, match=r"a subscriber only observes.*env\.at_settle"):
            CHANGES[change](psp, sf, pooled, new)
        unchanged.append(env.entities.snapshot() == before)

    env.bus.subscribe(react, (OperationStarted,))
    sf.add(first)
    env.run()
    assert unchanged == [True]
    before = env.entities.snapshot()
    CHANGES[change](psp, sf, pooled, new)
    assert env.entities.snapshot() != before
