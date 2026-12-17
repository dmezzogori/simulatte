"""SLAR-Limit release policy: SLAR with a workload-norm limit on urgent insertion."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simulatte.policies.events import PolicyDecision
from simulatte.policies.norms import expand_norms, fits_norms
from simulatte.shopfloor import CorrectedWIPStrategy

from .slar import Slar

if TYPE_CHECKING:  # pragma: no cover
    from simulatte.job import ProductionJob
    from simulatte.psp import PreShopPool
    from simulatte.router import Router
    from simulatte.server import Server
    from simulatte.shopfloor import ShopFloor


class SlarLimit(Slar):
    """SLAR with a workload norm on the release of urgent jobs.

    It differs from :class:`~simulatte.policies.slar.Slar` in its second rule only: the urgent jobs of the pool
    are tried in order of shortest processing time, and the first whose corrected workload (processing time
    divided by the operation's position in the routing) keeps every server of its routing at or under its norm
    is released. If none fits, the third rule may still apply. Constructing it sets
    :class:`~simulatte.shopfloor.CorrectedWIPStrategy` on the shop floor and wires it in as
    :class:`~simulatte.policies.slar.Slar` does.

    Example:
        ```python
        from simulatte import Environment
        from simulatte.policies.slar_limit import SlarLimit
        from simulatte.psp import PreShopPool
        from simulatte.scenario import Scenario

        env = Environment(seed=1)
        scenario = Scenario()
        shop_floor, servers = scenario.build_floor(env)
        psp = PreShopPool(env=env, shopfloor=shop_floor)
        router = scenario.build_router(env, shop_floor, servers, psp=psp)
        slar_limit = SlarLimit(
            shopfloor=shop_floor, psp=psp, router=router,
            wl_norm=5.0,  # scalar norm, expanded to every server (a dict is also accepted)
            allowance_factor=3.0,
        )
        env.run(until=1000)
        ```

    Reference:
        Thürer, M. & Stevenson, M. (2021). Improving superfluous load
        avoidance release (SLAR): A new load-based SLAR mechanism.
        International Journal of Production Economics, 231, 107881.
        https://doi.org/10.1016/j.ijpe.2020.107881
    """

    def __init__(
        self,
        *,
        shopfloor: ShopFloor,
        psp: PreShopPool,
        router: Router,
        wl_norm: float | dict[Server, float],
        allowance_factor: float = 2.0,
    ) -> None:
        """Initialize the SLAR-Limit release policy.

        Args:
            shopfloor: The shopfloor whose completion events drive release
                decisions. Its WIP strategy is set to corrected here.
            psp: The Pre-Shop Pool to release jobs from.
            router: The router whose ``priority_policies`` should be set
                to PST. See `Slar` for details.
            wl_norm: Per-server workload norm (scalar expanded to all
                servers, or dict verbatim). In the urgent-insertion branch,
                an urgent PSP candidate is released only if its corrected
                workload contribution keeps each server in its routing at or
                below its norm. Must cover every shopfloor server with a
                positive, finite value.
            allowance_factor: Slack allowance per operation (parameter
                ``k`` in the SLAR paper). Forwarded to `Slar`.

        Raises:
            ValueError: If ``wl_norm`` is empty, contains non-positive or
                non-finite values, or misses any shopfloor server.
        """
        shopfloor.set_wip_strategy(CorrectedWIPStrategy())
        self.wl_norm = expand_norms(shopfloor=shopfloor, wl_norm=wl_norm)
        super().__init__(shopfloor=shopfloor, psp=psp, router=router, allowance_factor=allowance_factor)

    def _release_urgent_insertion(
        self,
        server: Server,
        candidates: tuple[ProductionJob, ...],
    ) -> bool:
        """Insert the first urgent candidate that fits all workload norms.

        If at least one queued job is already urgent (PST < 0), no
        insertion is needed — the priority rule dispatches it next.
        Otherwise iterates urgent PSP candidates in ascending SPT order
        and releases the first whose corrected workload contribution
        keeps every server in its routing at or below its norm. If no
        urgent candidate fits, the drain safety-net branch may still fire.

        Returns ``True`` iff a job was released.
        """
        if any(self._pst(j, server) < 0 for j in server.queueing_jobs):
            return False
        urgent_by_spt = sorted(
            (j for j in candidates if self._pst(j, server) < 0),
            key=lambda j: j.processing_times[0],
        )
        for job in urgent_by_spt:
            if fits_norms(job, wip=self.shopfloor.wip, norms=self.wl_norm):
                env = self.psp.env
                if env.wants(PolicyDecision):
                    env.emit(PolicyDecision(policy=type(self).__name__, job=job.id, action="release"))
                self.psp.release(job=job)
                return True
        return False
