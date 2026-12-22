"""LUMS-COR release policy for workload-based job release control.

This module implements the LUMS-COR policy for controlling job releases from a Pre-Shop Pool (PSP) to the
shopfloor. The policy balances workload across servers while respecting planned
release dates to meet due date targets.

Reference:
    Land, M. J. (2006). Parameters and sensitivity in workload control.
    International Journal of Production Economics, 104(2), 625-638.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from simulatte.dispatching_rules import planned_slack_time
from simulatte.policies.events import emit_decision
from simulatte.policies.norms import expand_norms, fits_norms
from simulatte.policies.starvation_avoidance import starvation_avoidance
from simulatte.policies.triggers import periodic_trigger
from simulatte.shopfloor import CorrectedWIPStrategy

if TYPE_CHECKING:
    from simulatte.job import ProductionJob
    from simulatte.psp import PreShopPool
    from simulatte.router import Router
    from simulatte.server import Server
    from simulatte.shopfloor import ShopFloor
    from simulatte.typing import ProcessGenerator


class LumsCor:
    """LUMS COR: periodic workload-controlled release with corrected WIP, plus release against starvation.

    Every ``check_timeout`` time units it goes through the pool in order of planned release date and releases
    each job that keeps every server of its routing at or under its norm of corrected WIP. Between two checks,
    a server that finishes an operation with an empty queue, or with one job left, gets a job from the pool.

    Constructing it wires it in: it sets :class:`~simulatte.shopfloor.CorrectedWIPStrategy` on the shop floor
    and planned slack time as the router's priority policy, starts the periodic release, registers the
    starvation release on ``shopfloor.on_processing_end`` and
    :func:`~simulatte.policies.starvation_avoidance.starvation_avoidance` on ``psp.on_arrival``.

    Example:
        ```python
        from simulatte import Environment
        from simulatte.policies.lumscor import LumsCor
        from simulatte.psp import PreShopPool
        from simulatte.scenario import Scenario

        env = Environment(seed=1)
        scenario = Scenario()
        shop_floor, servers = scenario.build_floor(env)
        psp = PreShopPool(env=env, shopfloor=shop_floor)
        router = scenario.build_router(env, shop_floor, servers, psp=psp)
        lumscor = LumsCor(
            shopfloor=shop_floor, psp=psp, router=router,
            wl_norm=10.0, check_timeout=1.0, allowance_factor=2,
        )
        env.run(until=1000)
        ```
    """

    _POSTPONED_DELAY: float = 0.001

    def __init__(
        self,
        *,
        shopfloor: ShopFloor,
        psp: PreShopPool,
        router: Router,
        wl_norm: float | dict[Server, float],
        check_timeout: float,
        allowance_factor: int,
    ) -> None:
        """Initialize LUMS-COR and wire it into the system.

        Self-wiring (like ``Slar``): sets ``CorrectedWIPStrategy``, the PST
        priority rule on ``router``, a periodic release trigger, a
        completion-triggered starvation release, and ``starvation_avoidance`` on
        PSP arrival.

        Args:
            shopfloor: The shopfloor; its WIP strategy is set to corrected here.
            psp: The Pre-Shop Pool to release from.
            router: The router whose ``priority_policies`` is set to PST.
            wl_norm: Per-server workload norm. A scalar is expanded to every
                shopfloor server; a dict is used verbatim. Must cover every
                shopfloor server with a positive, finite value.
            check_timeout: Periodic release interval.
            allowance_factor: Buffer time per server for planned release dates.

        Raises:
            ValueError: If ``wl_norm`` is empty, contains non-positive or
                non-finite values, or misses any shopfloor server.
        """
        shopfloor.set_wip_strategy(CorrectedWIPStrategy())
        self.wl_norm = expand_norms(shopfloor=shopfloor, wl_norm=wl_norm)
        self.allowance_factor = allowance_factor
        router.priority_policies = planned_slack_time(allowance=float(allowance_factor))
        psp.env.process(periodic_trigger(psp, float(check_timeout), self.periodic_release))
        shopfloor.on_processing_end(lambda job, server: self.starvation_release(job, psp))
        psp.on_arrival(starvation_avoidance)

    def periodic_release(self, psp: PreShopPool) -> None:
        """Release jobs from PSP to shopfloor based on workload norms.

        Jobs are considered in order of their planned release date (earliest first).
        A job is released only if adding it would keep each server's corrected WIP
        at or below the configured workload norm.

        This method is designed to be used with `periodic_trigger`.

        Args:
            psp: The Pre-Shop Pool containing candidate jobs.
        """
        shopfloor = psp.shopfloor
        for job in sorted(psp.jobs, key=lambda j: j.planned_release_date(self.allowance_factor)):
            if fits_norms(job, wip=shopfloor.wip, norms=self.wl_norm):
                emit_decision(psp.env, self, job, "release")
                psp.release(job)

    def starvation_release(self, triggering_job: ProductionJob, psp: PreShopPool) -> None:
        """Release a job when a server risks starvation.

        When a server becomes empty or has only one job queued, releases the
        job from PSP with the earliest planned release date that starts at
        that server.

        This method is designed to be used with `on_completion_trigger`.

        Args:
            triggering_job: The job that just finished processing.
            psp: The Pre-Shop Pool to release jobs from.
        """
        server = triggering_job.previous_server
        if server is None or len(server.queue) > 1:
            return
        candidate = min(
            psp.jobs_starting_at(server),
            default=None,
            key=lambda j: j.planned_release_date(self.allowance_factor),
        )
        if candidate is None:
            return
        if server.empty:
            emit_decision(psp.env, self, candidate, "release")
            psp.release(candidate)
        else:
            emit_decision(psp.env, self, candidate, "postpone")
            psp.remove(job=candidate, reason="postponed")
            psp.env.process(self._postponed_release(candidate, psp))

    def _postponed_release(self, job: ProductionJob, psp: PreShopPool) -> ProcessGenerator:
        """Release *job* to the shopfloor after a small delay.

        The delay ensures the job already waiting in the server queue acquires
        the server before the released job requests it, preserving queue order.
        """
        yield psp.env.timeout(self._POSTPONED_DELAY)
        psp.shopfloor.add(job)
