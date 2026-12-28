"""Dispatch order through the real queue of a server.

The tests of each family (``test_processing_rules.py``, ``test_due_date_rules.py``, ``test_slack_rules.py``) check the
number a rule returns. These run a simulation with the rule as the jobs' ``priority_policy``: ``Server.sort_queue``
evaluates ``job.priority(server)`` again for every queued request at each dispatch and serves the lowest value first.

A long blocker holds the server while the jobs A, B and C arrive behind it, in this order. Every expected order differs
from it, since a rule that returned a constant would serve the jobs as they arrived.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import pytest

from simulatte.dispatching_rules import (
    apparent_tardiness_cost,
    cost_over_time,
    critical_ratio,
    earliest_due_date,
    modified_operational_due_date,
    operational_due_date,
    planned_slack_time,
    raghu_rajendran,
    shortest_processing_time,
    slack_per_remaining_operation,
    work_in_next_queue,
)
from simulatte.environment import Environment
from simulatte.job import ProductionJob
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

Rule = Callable[..., float]
BLOCKER_PROCESSING_TIME = 100.0
ARRIVAL_STEP = 0.01


class Queue:
    """Four servers, of which the first is the contended one."""

    def __init__(self, rule: Rule) -> None:
        self.env = Environment()
        self.shopfloor = ShopFloor(env=self.env)
        self.servers = [Server(env=self.env, capacity=1, shopfloor=self.shopfloor) for _ in range(4)]
        self.rule = rule

    def add(
        self, sku: str, servers: Sequence[Server], processing_times: Sequence[float], due_date: float
    ) -> ProductionJob:
        job = ProductionJob(
            env=self.env,
            sku=sku,
            servers=servers,
            processing_times=processing_times,
            due_date=due_date,
            priority_policy=self.rule,
        )
        self.shopfloor.add(job)
        self.env.run(until=self.env.now + ARRIVAL_STEP)
        return job

    def order(self, jobs: Sequence[tuple[Sequence[Server], Sequence[float], float]]) -> str:
        """The order in which `jobs`, each its servers, processing times and due date, leave the first server."""
        contended = self.servers[0]
        self.add("BLOCK", [contended], [BLOCKER_PROCESSING_TIME], 10_000.0)
        added = [self.add(sku, *job) for sku, job in zip("ABC", jobs)]
        self.env.run()
        exits = {job.sku: job.servers_exit_at[contended] for job in added}
        assert None not in exits.values()
        return "".join(sorted(exits, key=lambda sku: exits[sku] or 0.0))


# Each case: the rule, the due date and the processing times of A, B and C (one for each server of the routing), and
# the order. `now` is about 100 at the first dispatch.
CASES = {
    # p: 5, 2, 8.
    "spt": (shortest_processing_time, [(100, [5]), (100, [2]), (100, [8])], "BAC"),
    # d: 50, 30, 40.
    "edd": (earliest_due_date, [(50, [1]), (30, [1]), (40, [1])], "BCA"),
    # d / |R|: 60, 30, 40. By due date alone the order is A, C, B.
    "odd": (operational_due_date, [(60, [1]), (90, [1, 1, 1]), (80, [1, 1])], "BCA"),
    # max(ODD, now + p) with ODD = 5: the order of p.
    "modd, late jobs": (modified_operational_due_date, [(5, [3]), (5, [1]), (5, [2])], "BCA"),
    # max(ODD, now + p) with ODD 130, 150, 120, above now + p. By due date alone the order is A, B, C.
    "modd, jobs with slack": (
        modified_operational_due_date,
        [(130, [1]), (300, [1, 1]), (360, [1, 1, 1])],
        "CAB",
    ),
    # (d - now) / remaining work: 200 / 4 = 50, 60 / 2 = 30, 1100 / 10 = 110.
    "cr": (critical_ratio, [(300, [2, 2]), (160, [1, 1]), (1200, [5, 5])], "BAC"),
    # The lines (d - now) / p of A and B cross at 40: 10 and 13 on arrival, 7.5 and 3 at the dispatch. Priorities kept
    # from the arrival would serve A first.
    "cr, evaluated at the dispatch": (critical_ratio, [(400, [40]), (130, [10])], "BA"),
    # d - now - sum(p + 1): 93, 46, 190.
    "pst": (planned_slack_time(allowance=1.0), [(200, [2, 3]), (150, [1, 1]), (300, [4, 4])], "BAC"),
    # (d - now - sum(p)) / |R|: 80 / 1, 120 / 2, 240 / 2. Without the division the order is A, B, C.
    "s/opn": (slack_per_remaining_operation(allowance=0.0), [(185, [5]), (230, [5, 5]), (350, [5, 5])], "BAC"),
    # Equal p, so the largest index has the smallest slack d - p - now: 195, 95, 35.
    "atc": (
        apparent_tardiness_cost(lookahead=2.0, avg_processing=5.0),
        [(300, [5]), (200, [5]), (140, [5])],
        "CBA",
    ),
    # max(0, 1 - slack / 40) / 5 with slack 35, 20, 5: 0.025, 0.1, 0.175; the highest cost first.
    "covert": (cost_over_time(lookahead=4.0), [(145, [5, 5]), (130, [5, 5]), (115, [5, 5])], "CBA"),
}


@pytest.mark.parametrize(("rule", "jobs", "expected"), CASES.values(), ids=CASES)
def test_the_queue_is_served_in_the_order_of_the_rule(
    rule: Rule, jobs: list[tuple[float, list[float]]], expected: str
) -> None:
    queue = Queue(rule)
    assert queue.order([(queue.servers[: len(times)], times, due_date) for due_date, times in jobs]) == expected


@pytest.mark.parametrize(
    ("rule", "due_date"),
    [(work_in_next_queue, 10_000.0), (raghu_rajendran(utilization=0.0), 500.0)],
    ids=["winq", "rr"],
)
def test_the_queue_is_served_by_the_work_in_the_next_queue(rule: Rule, due_date: float) -> None:
    """The jobs are equal but for their next server, whose queue holds 3, 9 and 6 of work: A, C, B. The other terms of
    Raghu and Rajendran's rule are equal among them, so its look-ahead decides alone."""
    queue = Queue(rule)
    _, *downstream = queue.servers
    for server in downstream:  # Busy past the dispatch, so that the queues stay as they are.
        queue.add("BUSY", [server], [1000.0], 10_000.0)
    for server, work in zip(downstream, (3.0, 9.0, 6.0)):
        queue.add("QUEUED", [server], [work], 10_000.0)
    assert queue.order([([queue.servers[0], server], [5.0, 5.0], due_date) for server in downstream]) == "ACB"
