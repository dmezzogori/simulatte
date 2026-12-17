"""Scenario: a reusable description of a shop environment and its order stream.

A Scenario captures everything about the *environment* — shop type (routing
structure), machine count, arrival process, per-family service-time
distributions, and per-family due-date offsets/rules — independent of the
*control method* (immediate, LumsCor, DRACO, …). Any ``build_*_system`` in
:mod:`simulatte.builders` accepts a Scenario, so methods and shops vary
independently.

Product-mix heterogeneity is expressed via the :class:`SkuFamily` entries in
``Scenario.families``: each family carries its own service-time distribution,
due-date offset, due-date rule, and mix weight, so a single Scenario can model
several product types arriving on one shared stream.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, TypedDict

from simulatte.collectors import CurrentWorkloadCollector, ServerTimeSeries
from simulatte.distributions import (
    Distribution,
    Exponential,
    TruncatedErlang,
    Uniform,
    arrival_rate_for_utilization,
    general_flow_shop_routing,
    pure_flow_shop_routing,
    pure_job_shop_routing,
    twk_due_date,
)
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Callable, Sequence
    from typing import Unpack

    from simulatte.environment import Environment
    from simulatte.psp import PreShopPool
    from simulatte.router import RoutingSource, ScalarSource


class ShopType(Enum):
    """Standard workload-control benchmark shop types (by routing directedness)."""

    PJS = "pure_job_shop"  # random length U[1,M], undirected (random order)
    GFS = "general_flow_shop"  # random length U[1,M], directed (sorted by index)
    PFS = "pure_flow_shop"  # fixed length M, fully directed (all machines, fixed order)


_ROUTING = {
    ShopType.PJS: pure_job_shop_routing,
    ShopType.GFS: general_flow_shop_routing,
    ShopType.PFS: pure_flow_shop_routing,
}

_DEFAULT_SERVICE_TIME = TruncatedErlang(rate=2.0, shape=2, max_value=4.0)


class _ShopKwargs(TypedDict, total=False):
    """Shop-level ``Scenario`` fields shared by the presets and ``Scenario.single``."""

    n_servers: int
    target_utilization: float
    arrival_process: Callable[[float], ScalarSource]
    arrival_rate: float | None


class _PresetKwargs(_ShopKwargs, total=False):
    """``Scenario`` fields accepted by the shop-type presets (``shop_type`` is fixed)."""

    families: tuple[SkuFamily, ...]
    due_date_offset: Distribution


class _SingleShopKwargs(_ShopKwargs, total=False):
    """``Scenario`` fields accepted by ``Scenario.single`` (``families`` is built from its arguments)."""

    shop_type: ShopType


class _SingleFamilyKwargs(TypedDict, total=False):
    name: str
    service_time: Distribution
    due_date_offset: Distribution
    twk_allowance_factor: float


@dataclass(frozen=True)
class SkuFamily:
    """One product family: its routing, service-time distribution, due-date, and mix weight.

    Attributes:
        name: The family's name, used as the SKU of its jobs; unique within a :class:`Scenario`.
        weight: Its share of the product mix, relative to the other families' weights; greater than 0.
        service_time: The processing time of each operation. Defaults to a 2-Erlang of nominal mean 1, truncated at 4.
        routing_factory: A function from the server pool to a routing description, replacing the shop type's
            routing. It requires ``expected_routing_length``.
        expected_routing_length: The mean number of operations per order, used to derive the arrival rate;
            greater than 0. None takes the shop type's value.
        due_date_offset: The due-date offset of its jobs; None takes the scenario's ``due_date_offset``.
        twk_allowance_factor: When set, the due date is set by total work content
            (:func:`~simulatte.distributions.twk_due_date` with this factor) instead of ``due_date_offset``.

    Raises:
        ValueError: ``weight`` or ``expected_routing_length`` is not greater than 0, or ``routing_factory`` is
            given without ``expected_routing_length``.
    """

    name: str = "F1"
    weight: float = 1.0
    service_time: Distribution = _DEFAULT_SERVICE_TIME
    routing_factory: Callable[[Sequence[Server]], RoutingSource] | None = None
    expected_routing_length: float | None = None
    due_date_offset: Distribution | None = None
    twk_allowance_factor: float | None = None

    def __post_init__(self) -> None:
        if self.weight <= 0:
            msg = f"weight must be positive, got {self.weight}"
            raise ValueError(msg)
        if self.routing_factory is not None and self.expected_routing_length is None:
            msg = "SkuFamily with a custom routing_factory must set expected_routing_length."
            raise ValueError(msg)
        if self.expected_routing_length is not None and self.expected_routing_length <= 0:
            msg = f"expected_routing_length must be positive, got {self.expected_routing_length}"
            raise ValueError(msg)

    def routing_for(self, shop_type: ShopType) -> Callable[[Sequence[Server]], RoutingSource]:
        """Return this family's routing factory: ``routing_factory``, or the shop type's default.

        A factory maps the server pool to a routing description (managed: it draws from the
        router's ``<router>/routing/<sku>`` stream) or to a ``() -> Sequence[Server]`` callable
        (opaque: recorded in ``env.opaque_sampler_owners``).

        Args:
            shop_type: The shop type whose default routing applies when no factory is set.

        Returns:
            The factory.
        """
        return self.routing_factory or _ROUTING[shop_type]

    def mean_routing_length(self, shop_type: ShopType, n_servers: int) -> float:
        """Return the expected number of operations per order, E[L].

        Args:
            shop_type: The shop type: ``n_servers`` for a pure flow shop, ``(n_servers + 1) / 2`` otherwise.
            n_servers: The number of servers.

        Returns:
            ``expected_routing_length`` when set, otherwise the shop type's value.
        """
        if self.expected_routing_length is not None:
            return self.expected_routing_length
        if shop_type is ShopType.PFS:
            return float(n_servers)
        return (n_servers + 1) / 2


@dataclass(frozen=True)
class Scenario:
    """Immutable description of a shop environment and its order stream.

    Attributes:
        shop_type: The routing of the shop: :attr:`ShopType.PJS` (pure job shop, the default),
            :attr:`ShopType.GFS` (general flow shop) or :attr:`ShopType.PFS` (pure flow shop).
        n_servers: The number of single-capacity servers, at least 1.
        arrival_process: Factory producing the inter-arrival distribution. It is
            called with the resolved arrival **rate** (orders per time unit, from
            ``resolved_arrival_rate``) and must return a distribution description
            (or a zero-argument sampler) of **inter-arrival times** whose mean is
            ``1 / rate``. The default ``Exponential`` satisfies this (Poisson
            arrivals: ``Exponential(rate)`` has mean ``1 / rate``). Passing a
            factory whose mean is not ``1 / rate`` — e.g. ``Erlang``, whose
            ``Erlang(rate)`` has mean ``shape / rate`` — silently breaks the
            ``target_utilization`` calibration even though it satisfies the
            declared type.
        arrival_rate: Explicit arrival rate (orders per time unit) that overrides
            the mix-weighted derivation when not ``None``; ``resolved_arrival_rate``
            returns it verbatim, skipping the ρ→λ derivation.
        target_utilization: Target steady-state shop utilization ρ, a fraction in
            ``(0, 1]``; drives the arrival-rate derivation unless ``arrival_rate``
            is set.
        families: The product mix (one or more ``SkuFamily`` entries); each carries
            its own service time, due-date offset/rule, and mix weight.
        due_date_offset: Default due-date offset distribution applied to families
            that do not set their own ``due_date_offset``.
    """

    shop_type: ShopType = ShopType.PJS
    n_servers: int = 6
    target_utilization: float = 0.90
    families: tuple[SkuFamily, ...] = (SkuFamily(),)
    due_date_offset: Distribution = Uniform(low=30.0, high=45.0)
    arrival_process: Callable[[float], ScalarSource] = Exponential
    arrival_rate: float | None = None

    def __post_init__(self) -> None:
        if not self.families:
            msg = "Scenario must have at least one SkuFamily."
            raise ValueError(msg)
        names = [f.name for f in self.families]
        if len(set(names)) != len(names):
            msg = f"SkuFamily names must be unique, got {names}"
            raise ValueError(msg)
        if self.n_servers < 1:
            msg = f"n_servers must be >= 1, got {self.n_servers}"
            raise ValueError(msg)
        if not 0 < self.target_utilization <= 1:
            msg = f"target_utilization must be in (0, 1], got {self.target_utilization}"
            raise ValueError(msg)

    @classmethod
    def pure_job_shop(cls, **overrides: Unpack[_PresetKwargs]) -> Scenario:
        """Return a scenario of a pure job shop: a random number of servers in random order.

        Args:
            **overrides: Other fields of the scenario (``n_servers``, ``target_utilization``, ``families``, ...).

        Returns:
            The scenario.
        """
        return cls(shop_type=ShopType.PJS, **overrides)

    @classmethod
    def general_flow_shop(cls, **overrides: Unpack[_PresetKwargs]) -> Scenario:
        """Return a scenario of a general flow shop: a random number of servers in the order of their index.

        Args:
            **overrides: Other fields of the scenario (``n_servers``, ``target_utilization``, ``families``, ...).

        Returns:
            The scenario.
        """
        return cls(shop_type=ShopType.GFS, **overrides)

    @classmethod
    def pure_flow_shop(cls, **overrides: Unpack[_PresetKwargs]) -> Scenario:
        """Return a scenario of a pure flow shop: every server, in the same order.

        Args:
            **overrides: Other fields of the scenario (``n_servers``, ``target_utilization``, ``families``, ...).

        Returns:
            The scenario.
        """
        return cls(shop_type=ShopType.PFS, **overrides)

    @classmethod
    def single(
        cls,
        *,
        service_time: Distribution | None = None,
        due_date_offset: Distribution | None = None,
        twk_allowance_factor: float | None = None,
        name: str = "F1",
        **shop: Unpack[_SingleShopKwargs],
    ) -> Scenario:
        """Convenience for the common one-product case: build a single-family Scenario.

        ``name`` is always forwarded (it has a default), while ``service_time``,
        ``due_date_offset``, and ``twk_allowance_factor`` are forwarded only when
        non-None, so ``SkuFamily``'s own defaults fill the rest. ``**shop``
        forwards shop-level kwargs (``shop_type``, ``n_servers``,
        ``target_utilization``, ``arrival_rate``, ...).

        Args:
            service_time: The family's processing time of each operation; None keeps the default.
            due_date_offset: The family's due-date offset; None takes the scenario's default.
            twk_allowance_factor: When set, due dates by total work content with this factor.
            name: The family's name.
            **shop: Shop-level fields of the scenario.

        Returns:
            The scenario, with one family.
        """
        family_kwargs: _SingleFamilyKwargs = {"name": name}
        if service_time is not None:
            family_kwargs["service_time"] = service_time
        if due_date_offset is not None:
            family_kwargs["due_date_offset"] = due_date_offset
        if twk_allowance_factor is not None:
            family_kwargs["twk_allowance_factor"] = twk_allowance_factor
        return cls(families=(SkuFamily(**family_kwargs),), **shop)

    def resolved_arrival_rate(self) -> float:
        """The exponential arrival rate (explicit override, else mix-weighted derivation).

        The returned rate (orders per time unit) is fed to ``arrival_process`` in
        ``build_router``, which expects a sampler of inter-arrival times with mean
        ``1 / rate`` (the default ``Exponential`` satisfies this).

        Returns:
            ``arrival_rate`` when set, otherwise the rate that gives ``target_utilization`` for the mix's mean work
            per order.
        """
        if self.arrival_rate is not None:
            return self.arrival_rate
        total_weight = math.fsum(f.weight for f in self.families)
        expected_work = math.fsum(
            (f.weight / total_weight) * f.mean_routing_length(self.shop_type, self.n_servers) * f.service_time.mean
            for f in self.families
        )
        # expected_work already encodes Σ wᵢ·E[Lᵢ]·E[pᵢ] (work per job), so we pass it as the
        # length arg with an identity mean_processing_time=1.0; the helper reduces to ρ·M / expected_work.
        return arrival_rate_for_utilization(
            self.target_utilization,
            n_servers=self.n_servers,
            mean_routing_length=expected_work,
            mean_processing_time=1.0,
        )

    def build_floor(
        self,
        env: Environment,
        *,
        prefix: str = "",
        default_metrics: bool = True,
        collect_workload: bool = False,
        collect_time_series: bool = False,
        retain_job_history: bool = False,
    ) -> tuple[ShopFloor, tuple[Server, ...]]:
        """Create the ShopFloor and ``n_servers`` single-capacity servers.

        The entities are named ``f"{prefix}shopfloor"`` and ``f"{prefix}wc-{i}"`` (``i`` from 0), so systems built
        with different prefixes can share an environment. `collect_workload` attaches a
        :class:`~simulatte.collectors.CurrentWorkloadCollector` to the shop floor and `collect_time_series` a
        :class:`~simulatte.collectors.ServerTimeSeries` to each server; ``env.collectors`` lists them.

        Args:
            env: The simulation environment.
            prefix: Prefix of the entity ids.
            default_metrics: Attach the shop floor's default EMA collector.
            collect_workload: Attach a :class:`~simulatte.collectors.CurrentWorkloadCollector` to the shop floor.
            collect_time_series: Attach a :class:`~simulatte.collectors.ServerTimeSeries` to each server.
            retain_job_history: Servers keep references to the jobs they completed.

        Returns:
            The shop floor and its servers.
        """
        shop_floor = ShopFloor(env=env, name=f"{prefix}shopfloor", default_metrics=default_metrics)
        servers = tuple(
            Server(
                env=env,
                capacity=1,
                shopfloor=shop_floor,
                retain_job_history=retain_job_history,
                name=f"{prefix}wc-{i}",
            )
            for i in range(self.n_servers)
        )
        if collect_workload:
            CurrentWorkloadCollector(shop_floor).attach(env)
        if collect_time_series:
            for server in servers:
                ServerTimeSeries(server).attach(env)
        return shop_floor, servers

    def build_router(
        self,
        env: Environment,
        shop_floor: ShopFloor,
        servers: Sequence[Server],
        *,
        psp: PreShopPool | None,
        priority_policies: Callable[..., float] | None = None,
        prefix: str = "",
    ) -> Router:
        """Assemble the Router from the family mix: arrival process, per-family routing,
        service-time distributions, and due-date offsets/rules.

        Args:
            env: The simulation environment.
            shop_floor: The shop floor the router feeds jobs into.
            servers: The server pool the routings and service-time maps are built
                over. Its length **must** equal ``self.n_servers``: that count
                drives the arrival-rate derivation (via ``resolved_arrival_rate``,
                used for both the expected routing length E[L] and the machine
                count M), so a mismatch would silently miscalibrate utilization.
            psp: The pre-shop pool, or ``None`` for immediate release.
            priority_policies: Optional priority policy callable for the router.
            prefix: Prefix of the router's id, ``f"{prefix}router"``.

        Returns:
            The router; it starts generating jobs when the environment runs.

        Raises:
            ValueError: If ``len(servers) != self.n_servers``.
        """
        if len(servers) != self.n_servers:
            msg = (
                f"len(servers)={len(servers)} != Scenario.n_servers={self.n_servers}: "
                "n_servers is used to derive the arrival rate (expected routing length E[L] "
                "and machine count M), so a different actual server pool would silently "
                f"miscalibrate utilization; construct the Scenario with n_servers={len(servers)} instead."
            )
            raise ValueError(msg)
        rate = self.resolved_arrival_rate()
        due_date_rule = {
            f.name: twk_due_date(f.twk_allowance_factor) for f in self.families if f.twk_allowance_factor is not None
        } or None
        return Router(
            env=env,
            shopfloor=shop_floor,
            servers=servers,
            psp=psp,
            inter_arrival_distribution=self.arrival_process(rate),
            sku_distributions={f.name: f.weight for f in self.families},
            sku_routings={f.name: f.routing_for(self.shop_type)(servers) for f in self.families},
            sku_service_times={f.name: {server: f.service_time for server in servers} for f in self.families},
            due_date_offset_distribution={f.name: (f.due_date_offset or self.due_date_offset) for f in self.families},
            due_date_rule=due_date_rule,
            priority_policies=priority_policies,
            name=f"{prefix}router",
        )
