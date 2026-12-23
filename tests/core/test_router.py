from __future__ import annotations

import pytest

from simulatte.environment import Environment
from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor


def test_generate_job_adds_to_psp_and_sets_attributes() -> None:
    sku_dist = {"A": 1.0}

    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    Router(
        env=env,
        shopfloor=sf,
        servers=[server],
        psp=psp,
        inter_arrival_distribution=1.0,
        sku_distributions=sku_dist,
        sku_routings={"A": [server]},  # a fixed routing
        sku_service_times={"A": {server: 2.0}},
        due_date_offset_distribution={"A": 3.0},
    )

    env.run(until=2.1)

    assert len(psp) == 2
    assert env.opaque_sampler_owners == []  # numbers and fixed routings are managed

    for idx, job in enumerate(psp.jobs, start=1):
        assert job.sku == "A"
        assert job._servers == (server,)
        assert job._processing_times == (2.0,)
        assert job.created_at == pytest.approx(idx * 1.0)
        assert job.due_date == pytest.approx(idx * 1.0 + 3.0)
        assert job.done is False
        assert all(v is None for v in job.servers_entry_at.values())
        assert all(v is None for v in job.servers_exit_at.values())


def test_a_routing_that_repeats_a_server_stops_the_run() -> None:
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    Router(
        env=env,
        shopfloor=sf,
        servers=[server],
        psp=None,
        inter_arrival_distribution=1.0,
        sku_distributions={"A": 1.0},
        sku_routings={"A": [server, server]},
        sku_service_times={"A": {server: 2.0}},
        due_date_offset_distribution={"A": 3.0},
    )
    with pytest.raises(ValueError, match="visits each server at most once"):
        env.run(until=1.1)
    assert env.now == 1.0


def test_due_date_rule_overrides_offset_with_work_content() -> None:
    """A per-SKU due_date_rule sets the due date from the job's total work content."""
    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)
    psp = PreShopPool(env=env, shopfloor=sf)

    Router(
        env=env,
        shopfloor=sf,
        servers=[server],
        psp=psp,
        inter_arrival_distribution=lambda: 1.0,
        sku_distributions={"A": 1.0},
        sku_routings={"A": lambda: [server]},
        sku_service_times={"A": {server: lambda: 2.0}},
        due_date_offset_distribution={"A": lambda: 999.0},  # ignored when a rule applies
        due_date_rule={"A": lambda processing_times: 5.0 * sum(processing_times)},
    )

    env.run(until=1.1)

    job = next(iter(psp.jobs))
    # First arrival at t=1.0; total work content 2.0; K=5 -> allowance 10.0 -> due 11.0.
    assert job.created_at == pytest.approx(1.0)
    assert job.due_date == pytest.approx(11.0)


def test_generate_job_directly_to_shopfloor_when_no_psp() -> None:
    """Jobs should go directly to shopfloor when psp is None (push system)."""

    def inter_arrival() -> float:
        return 1.0

    sku_dist = {"A": 1.0}

    def service_val() -> float:
        return 0.5

    def wait_val() -> float:
        return 10.0

    env = Environment()
    sf = ShopFloor(env=env)
    server = Server(env=env, capacity=1, shopfloor=sf)

    Router(
        env=env,
        shopfloor=sf,
        servers=[server],
        psp=None,  # No PSP - jobs go directly to shopfloor
        inter_arrival_distribution=inter_arrival,
        sku_distributions=sku_dist,
        sku_routings={"A": lambda: [server]},
        sku_service_times={"A": {server: service_val}},
        due_date_offset_distribution={"A": wait_val},
    )

    env.run(until=3.6)

    assert len(sf.jobs_done) == 3

    assert [job.created_at for job in sf.jobs_done] == [pytest.approx(1.0), pytest.approx(2.0), pytest.approx(3.0)]
    assert [job.finished_at for job in sf.jobs_done] == [pytest.approx(1.5), pytest.approx(2.5), pytest.approx(3.5)]

    assert server.worked_time == pytest.approx(1.5)
