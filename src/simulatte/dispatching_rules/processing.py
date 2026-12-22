"""Processing-time and baseline dispatching rules.

Stateless ``(job, server) -> float`` rules that order a queue from local
processing information — or, for first-come-first-served, defer entirely to
arrival order. Lower numeric value = served first.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from simulatte.job import ProductionJob
    from simulatte.server import Server


def shortest_processing_time(job: ProductionJob, server: Server) -> float:
    """Shortest Processing Time at *server*.

    Returns ``job.routing[server]``. Jobs with shorter processing times
    at the candidate server are served first.

    Reference: Conway, Maxwell & Miller (1967), Theory of Scheduling.

    Args:
        job: The queued job.
        server: The server whose queue is sorted.

    Returns:
        The job's processing time at ``server``; lower is served first.
    """
    return job.routing[server]


def first_come_first_served(job: ProductionJob, server: Server) -> float:
    """First Come First Served.

    Returns ``0.0`` for every job, so the SimPy key tuple's ``time``
    component (entry timestamp) does the tiebreaking. Equivalent to
    the Router's no-rule default but explicit at the call site.

    Args:
        job: The queued job.
        server: The server whose queue is sorted.

    Returns:
        0.0 for every job.
    """
    return 0.0
