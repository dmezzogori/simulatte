"""Builders for common jobshop system configurations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simulatte.dispatching_rules import Focus, FocusPriorityRule
from simulatte.environment import Environment
from simulatte.policies.continuous_release import ContinuousRelease
from simulatte.policies.conwip import ConWIP
from simulatte.policies.draco import Draco
from simulatte.policies.lumscor import LumsCor
from simulatte.policies.slar import Slar
from simulatte.policies.slar_limit import SlarLimit
from simulatte.policies.starvation_avoidance import starvation_avoidance
from simulatte.psp import PreShopPool
from simulatte.scenario import Scenario
from simulatte.server import Server
from simulatte.typing import BuiltSystem

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Callable

    from simulatte.job import ProductionJob


def build_immediate_release_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    priority_policies: Callable[..., float] | None = None,
    collect_workload: bool = False,
    collect_time_series: bool = False,
    retain_job_history: bool = False,
) -> BuiltSystem[None]:
    """Build an immediate release (push) system with no workload control.

    Creates a simple push system where jobs enter the shopfloor immediately
    upon arrival without any release control.

    Args:
        env: The simulation environment.
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        priority_policies: Optional callable used to assign job priorities at servers.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``).
        collect_time_series: If True, attach a ``ServerTimeSeries`` (queue length and utilization) to each
            server (listed in ``env.collectors``).
        retain_job_history: If True, servers retain completed job references.

    Returns:
        ``BuiltSystem[None]`` with ``psp=None`` (push system; no release control)
        and ``policy=None`` (no policy object). Unpacks as
        ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_immediate_release_system
        >>> env = Environment(seed=1)
        >>> _, servers, shop_floor, router, _ = build_immediate_release_system(env=env)
        >>> env.run(until=1000)
        >>> print(f"Jobs completed: {len(shop_floor.jobs_done)}")
        Jobs completed: 1529
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env,
        prefix=prefix,
        default_metrics=default_metrics,
        collect_workload=collect_workload,
        collect_time_series=collect_time_series,
        retain_job_history=retain_job_history,
    )
    router = scenario.build_router(env, sf, servers, psp=None, priority_policies=priority_policies, prefix=prefix)
    return BuiltSystem(psp=None, servers=servers, shop_floor=sf, router=router, policy=None)


def build_focus_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    focus_weights: tuple[float, float, float, float, float] = (0.25, 0.25, 0.25, 0.25, 0.0),
    collect_workload: bool = False,
) -> BuiltSystem[None]:
    """Build an immediate-release (push) system that dispatches with FOCUS.

    Jobs enter the shopfloor on arrival (no release control); queue ordering
    at every server uses the FOCUS self-establishing rule (Kasper, Land,
    Teunter 2023, Omega 114, 102726) via ``FocusPriorityRule``. Use this to
    study FOCUS as a standalone dispatching rule, independent of DRACO.

    Args:
        env: The simulation environment.
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        focus_weights: FOCUS mechanism weights ``(w1, w2, w3, w4, w5)`` for
            (pi, omega, psi, gamma, beta); must each be in ``[0, 1]`` and sum
            to 1. Defaults to beta-dormant ``(0.25, 0.25, 0.25, 0.25, 0.0)``.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``).

    Returns:
        ``BuiltSystem[None]`` with ``psp=None`` (push system; no PSP) and
        ``policy=None``. The FOCUS dispatching rule remains reachable via
        ``router.priority_policies``. Unpacks as
        ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_focus_system
        >>> env = Environment(seed=1)
        >>> _, servers, shop_floor, router, _ = build_focus_system(env=env)
        >>> env.run(until=1000)

    References:
        Kasper, A., Land, M., Teunter, R. (2023). Towards system state
        dispatching in high-variety manufacturing. *Omega*, 114, 102726.
        https://doi.org/10.1016/j.omega.2022.102726
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env, prefix=prefix, default_metrics=default_metrics, collect_workload=collect_workload
    )
    priority = FocusPriorityRule(Focus(weights=focus_weights), sf)
    router = scenario.build_router(env, sf, servers, psp=None, priority_policies=priority, prefix=prefix)
    return BuiltSystem(psp=None, servers=servers, shop_floor=sf, router=router, policy=None)


def build_lumscor_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    check_timeout: float,
    wl_norm_level: float,
    allowance_factor: int,
    collect_workload: bool = False,
) -> BuiltSystem[LumsCor]:
    """Build a LumsCor (load-based) pull system with workload control.

    Creates a pull system using the LUMS COR release policy. Jobs are held in a Pre-Shop Pool
    and released only when server workloads stay below configured norms.

    Uses CorrectedWIPStrategy which discounts downstream workload by position,
    and includes starvation avoidance triggers for idle servers.

    Args:
        env: The simulation environment.
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        check_timeout: Time between pool release checks.
        wl_norm_level: Workload norm threshold for each server. Jobs are
            released only if adding them keeps corrected WIP at or below this level.
        allowance_factor: Buffer time per server for due date calculation.
            Higher values result in earlier (more conservative) releases.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``).

    Returns:
        ``BuiltSystem[LumsCor]`` whose ``policy`` is the wired ``LumsCor``
        instance (inspect ``wl_norm``, retune mid-run). Unpacks as
        ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_lumscor_system
        >>> env = Environment(seed=1)
        >>> psp, servers, shop_floor, router, policy = build_lumscor_system(
        ...     env=env, check_timeout=10.0, wl_norm_level=5.0, allowance_factor=2
        ... )
        >>> env.run(until=1000)

    References:
        Land, M.J. (2006). Parameters and sensitivity in workload control.
        International Journal of Production Economics, 104(2), 625-638.
        https://doi.org/10.1016/j.ijpe.2005.03.001
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env, prefix=prefix, default_metrics=default_metrics, collect_workload=collect_workload
    )
    psp = PreShopPool(env=env, shopfloor=sf, name=f"{prefix}psp")
    router = scenario.build_router(env, sf, servers, psp=psp, prefix=prefix)
    # LumsCor self-wires CorrectedWIPStrategy, router.priority_policies (PST),
    # the periodic release trigger, shop_floor.on_processing_end, and
    # psp.on_arrival(starvation_avoidance).
    policy = LumsCor(
        shopfloor=sf,
        psp=psp,
        router=router,
        wl_norm=wl_norm_level,
        check_timeout=check_timeout,
        allowance_factor=allowance_factor,
    )
    return BuiltSystem(psp=psp, servers=servers, shop_floor=sf, router=router, policy=policy)


def build_slar_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    allowance_factor: float,
    collect_workload: bool = False,
) -> BuiltSystem[Slar]:
    """Build a SLAR (Superfluous Load Avoidance Release) pull system.

    Creates a pull system using SLAR release policy based on planned slack
    times (PST). Jobs are released from the Pre-Shop Pool when servers risk
    starvation or when urgent jobs need insertion.

    Release triggers:

        - Starvation avoidance: When queue is empty or has one job, release
          the job with earliest planned start time.
        - Urgent job insertion: When all queued jobs are non-urgent, insert
          the most urgent job with shortest processing time.

    Args:
        env: The simulation environment.
        allowance_factor: Slack allowance per operation (parameter 'k' in paper).
            Higher values provide more buffer time per server.
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``).

    Returns:
        ``BuiltSystem[Slar]`` whose ``policy`` is the wired ``Slar`` instance.
        Unpacks as ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_slar_system
        >>> env = Environment(seed=1)
        >>> psp, servers, shop_floor, router, policy = build_slar_system(
        ...     env=env, allowance_factor=3.0
        ... )
        >>> env.run(until=1000)

    References:
        Land, M.J. & Gaalman, G.J.C. (1998). The performance of workload control
        concepts in job shops: Improving the release method.
        International Journal of Production Economics, 56-57, 347-364.
        https://doi.org/10.1016/S0925-5273(98)00052-8
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env, prefix=prefix, default_metrics=default_metrics, collect_workload=collect_workload
    )
    psp = PreShopPool(env=env, shopfloor=sf, name=f"{prefix}psp")
    router = scenario.build_router(env, sf, servers, psp=psp, prefix=prefix)
    policy = Slar(shopfloor=sf, psp=psp, router=router, allowance_factor=allowance_factor)
    return BuiltSystem(psp=psp, servers=servers, shop_floor=sf, router=router, policy=policy)


def build_slar_limit_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    allowance_factor: float,
    wl_norm_level: float,
    collect_workload: bool = False,
) -> BuiltSystem[SlarLimit]:
    """Build a SLAR-Limit (SLAR with a workload norm) pull system.

    SLAR-Limit adds a workload norm to SLAR's release of urgent jobs: the urgent jobs of the pool are tried in
    order of shortest processing time, and the first whose corrected workload keeps every server of its routing
    at or under the norm is released. If none fits, SLAR's other rules still apply. The shop floor uses
    :class:`~simulatte.shopfloor.CorrectedWIPStrategy`.

    Args:
        env: The simulation environment.
        allowance_factor: Slack allowance per operation (parameter 'k' in
            the SLAR paper).
        wl_norm_level: Workload norm threshold applied uniformly to every
            server. An urgent PSP candidate is released only if adding its
            corrected contribution keeps every server in its routing at or
            below this level.
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``) to
            the shopfloor for workload time-series.

    Returns:
        ``BuiltSystem[SlarLimit]`` whose ``policy`` is the wired ``SlarLimit``
        instance (inspect ``wl_norm``). Unpacks as
        ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_slar_limit_system
        >>> env = Environment(seed=1)
        >>> psp, servers, shop_floor, router, policy = build_slar_limit_system(
        ...     env=env, allowance_factor=3.0, wl_norm_level=5.0
        ... )
        >>> env.run(until=1000)

    References:
        Thürer, M. & Stevenson, M. (2021). Improving superfluous load
        avoidance release (SLAR): A new load-based SLAR mechanism.
        International Journal of Production Economics, 231, 107881.
        https://doi.org/10.1016/j.ijpe.2020.107881
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env, prefix=prefix, default_metrics=default_metrics, collect_workload=collect_workload
    )
    psp = PreShopPool(env=env, shopfloor=sf, name=f"{prefix}psp")
    router = scenario.build_router(env, sf, servers, psp=psp, prefix=prefix)
    # SlarLimit self-wires CorrectedWIPStrategy, router.priority_policies (PST),
    # shop_floor.on_processing_end, and psp.on_arrival(starvation_avoidance).
    policy = SlarLimit(shopfloor=sf, psp=psp, router=router, wl_norm=wl_norm_level, allowance_factor=allowance_factor)
    return BuiltSystem(psp=psp, servers=servers, shop_floor=sf, router=router, policy=policy)


def build_draco_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    wip_target: int,
    loop_target: int,
    focus_weights: tuple[float, float, float, float, float] = (0.25, 0.25, 0.25, 0.25, 0.0),
    total_impact_weights: tuple[float, float, float] = (0.25, 0.25, 0.5),
    collect_workload: bool = False,
) -> BuiltSystem[Draco]:
    """Build a pull system controlled by DRACO, which takes release and dispatching as one decision.

    Each time a server ``k`` finishes an operation, :class:`~simulatte.policies.Draco` scores the jobs queued at
    ``k`` and the pool's jobs whose first server is ``k``, and the winner is processed next at ``k``. The
    policy wires itself into the router, the shop floor and the pool; its page has the score.

    Args:
        env: The simulation environment.
        wip_target: Target number of jobs on the shop floor.
        loop_target: Target number of jobs between a server and the next server of a job's routing, for every
            pair; for a target per pair, construct :class:`~simulatte.policies.Draco` with a dictionary.
        focus_weights: FOCUS mechanism weights ``(w1, w2, w3, w4, w5)``.
        total_impact_weights: ``(w^R, w^A, w^D)`` for the DRACO total
            impact; must sum to 1. Defaults to ``(0.25, 0.25, 0.5)`` — the
            paper's full DRACO configuration (Table 2).
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``).

    Returns:
        ``BuiltSystem[Draco]`` whose ``policy`` is the wired ``Draco`` instance.
        Unpacks as ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_draco_system
        >>> env = Environment(seed=1)
        >>> psp, servers, shop_floor, router, policy = build_draco_system(
        ...     env=env, wip_target=8, loop_target=4
        ... )
        >>> env.run(until=1000)

    References:
        Kasper, A., Land, M., Teunter, R. (2023). Non-hierarchical
        work-in-progress control in manufacturing. *International
        Journal of Production Economics*, 257, 108768.
        https://doi.org/10.1016/j.ijpe.2022.108768
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env, prefix=prefix, default_metrics=default_metrics, collect_workload=collect_workload
    )
    psp = PreShopPool(env=env, shopfloor=sf, name=f"{prefix}psp")
    router = scenario.build_router(env, sf, servers, psp=psp, prefix=prefix)
    # Draco self-wires router.priority_policies, shop_floor.on_processing_end,
    # and psp.on_arrival(starvation_avoidance).
    policy = Draco(
        shopfloor=sf,
        router=router,
        psp=psp,
        focus_weights=focus_weights,
        total_impact_weights=total_impact_weights,
        wip_target=wip_target,
        loop_target=loop_target,
    )
    return BuiltSystem(psp=psp, servers=servers, shop_floor=sf, router=router, policy=policy)


def build_conwip_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    wip_cap: int,
    collect_workload: bool = False,
) -> BuiltSystem[ConWIP]:
    """Build a ConWIP (Constant Work-In-Process) pull system.

    Jobs wait in the Pre-Shop Pool and are released — earliest due date
    first — only while the shop holds fewer than ``wip_cap`` jobs. Release
    is re-checked on every job completion and on every PSP arrival.

    Args:
        env: The simulation environment.
        wip_cap: Maximum number of jobs allowed on the shop floor at once.
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``).

    Returns:
        ``BuiltSystem[ConWIP]`` whose ``policy`` is the wired ``ConWIP`` instance
        (retune ``wip_cap`` mid-run). Unpacks as
        ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_conwip_system
        >>> env = Environment(seed=1)
        >>> psp, servers, shop_floor, router, policy = build_conwip_system(env=env, wip_cap=8)
        >>> env.run(until=1000)

    References:
        Spearman, M. L., Woodruff, D. L. & Hopp, W. J. (1990). CONWIP: a pull
        alternative to kanban. International Journal of Production Research,
        28(5), 879-894.
        https://doi.org/10.1080/00207549008942761
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env, prefix=prefix, default_metrics=default_metrics, collect_workload=collect_workload
    )
    psp = PreShopPool(env=env, shopfloor=sf, name=f"{prefix}psp")
    router = scenario.build_router(env, sf, servers, psp=psp, prefix=prefix)
    policy = ConWIP(shopfloor=sf, psp=psp, wip_cap=wip_cap)
    return BuiltSystem(psp=psp, servers=servers, shop_floor=sf, router=router, policy=policy)


def build_continuous_release_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    wl_norm_level: float,
    allowance_factor: int = 2,
    collect_workload: bool = False,
) -> BuiltSystem[ContinuousRelease]:
    """Build a Continuous Release (workload-controlled) pull system.

    Jobs are held in the Pre-Shop Pool and released continuously — on each
    job completion and on PSP arrival — when their corrected workload
    contribution keeps every server in their routing at or below
    ``wl_norm_level``. Requires ``CorrectedWIPStrategy`` on the shopfloor.

    Args:
        env: The simulation environment.
        wl_norm_level: Corrected workload norm applied uniformly to every server.
        allowance_factor: Buffer time per server for due-date planning.
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``).

    Returns:
        ``BuiltSystem[ContinuousRelease]`` whose ``policy`` is the wired
        ``ContinuousRelease`` instance (inspect ``wl_norm``). Unpacks as
        ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_continuous_release_system
        >>> env = Environment(seed=1)
        >>> psp, servers, shop_floor, router, policy = build_continuous_release_system(
        ...     env=env, wl_norm_level=6.0
        ... )
        >>> env.run(until=1000)

    References:
        Fernandes, N. O. & Carmo-Silva, S. (2011). Workload control under
        continuous order release. International Journal of Production
        Economics, 131(1), 257-262.
        https://doi.org/10.1016/j.ijpe.2010.09.026
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env, prefix=prefix, default_metrics=default_metrics, collect_workload=collect_workload
    )
    psp = PreShopPool(env=env, shopfloor=sf, name=f"{prefix}psp")
    router = scenario.build_router(env, sf, servers, psp=psp, prefix=prefix)
    # ContinuousRelease self-wires CorrectedWIPStrategy, the completion-triggered
    # release, and psp.on_arrival.
    policy = ContinuousRelease(shopfloor=sf, psp=psp, wl_norm=wl_norm_level, allowance_factor=allowance_factor)
    return BuiltSystem(psp=psp, servers=servers, shop_floor=sf, router=router, policy=policy)


def build_starvation_avoidance_system(
    *,
    env: Environment,
    scenario: Scenario | None = None,
    prefix: str = "",
    default_metrics: bool = True,
    collect_workload: bool = False,
) -> BuiltSystem[None]:
    """Build a starvation-avoidance-only pull system.

    The simplest pull policy: a job is released from the Pre-Shop Pool only
    when its first routing server is idle — checked on PSP arrival and again
    on every job completion. There is no workload norm or WIP cap; release is
    driven purely by first-server starvation.

    Args:
        env: The simulation environment.
        scenario: Environment description (shop type, machine count, arrival
            process, service-time, due-date rule). Defaults to a fresh
            ``Scenario()``: a 6-machine pure job shop at rho=0.90.
        prefix: Prefix of every entity id the builder creates: servers
            ``wc-<i>``, ``shopfloor``, ``router`` and ``psp`` (if any) become
            ``f"{prefix}wc-<i>"`` and so on. Use distinct prefixes to build
            several systems in one environment.
        default_metrics: Attach the shop floor's default EMA collector (True by default).
        collect_workload: If True, attach a ``CurrentWorkloadCollector`` (listed in ``env.collectors``).

    Returns:
        ``BuiltSystem[None]`` with ``policy=None``: this builder wires plain
        starvation-avoidance callbacks, so there is no policy object. Unpacks as
        ``psp, servers, shop_floor, router, policy``.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_starvation_avoidance_system
        >>> env = Environment(seed=1)
        >>> psp, servers, shop_floor, router, _ = build_starvation_avoidance_system(env=env)
        >>> env.run(until=1000)
    """
    scenario = Scenario() if scenario is None else scenario
    sf, servers = scenario.build_floor(
        env, prefix=prefix, default_metrics=default_metrics, collect_workload=collect_workload
    )
    psp = PreShopPool(env=env, shopfloor=sf, name=f"{prefix}psp")
    router = scenario.build_router(env, sf, servers, psp=psp, prefix=prefix)

    def _release_idle_first_server(_triggering_job: ProductionJob, _server: Server) -> None:
        for job in list(psp.jobs):
            if job.servers[0].is_idle:
                psp.release(job)

    psp.on_arrival(starvation_avoidance)
    sf.on_processing_end(_release_idle_first_server)
    return BuiltSystem(psp=psp, servers=servers, shop_floor=sf, router=router, policy=None)
