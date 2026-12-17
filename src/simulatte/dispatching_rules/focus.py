"""FOCUS dispatching rule (Kasper, Land, Teunter 2023, Omega 114, 102726).

FOCUS is a self-established dispatching rule that combines five weighted
impact mechanisms — SPT (``pi``), starvation response (``omega``), slack
timing (``psi``), pacing (``gamma``), and WIP balancing (``beta``) —
each valued in ``[0, 1]``. The total score is their weighted average,
also in ``[0, 1]``.

The rule is also a building block for higher-level non-hierarchical
policies (see ``simulatte.policies.draco.Draco``).

Mechanism activation:
    Any subset of mechanisms can be deactivated by setting the
    corresponding weight to zero. The remaining (non-zero) weights must
    still sum to 1. The default weights are ``(0.25, 0.25, 0.25, 0.25,
    0.0)`` — beta dormant — the four-mechanism FOCUS. Kasper et al. (2023) report beta as counter-productive in
    their experiments, but it is included here for reproducibility and
    as a building block for future WIP-balance-aware policies.

    The weight tuple is ordered ``(π, ξ, τ, δ, β)`` (DRACO Eq-9 order with
    β appended 5th), NOT the FOCUS paper's Eq-12 order ``(π, β, ξ, τ, δ)``.
    See ``Focus`` for the exact weight tuples that reproduce the Omega
    paper's per-mechanism ablations.

References:
    Kasper, A., Land, M., Teunter, R. (2023). Towards system state
    dispatching in high-variety manufacturing. *Omega*, 114, 102726.
    https://doi.org/10.1016/j.omega.2022.102726
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from simulatte.job import BaseJob
    from simulatte.psp import PreShopPool
    from simulatte.server import Server
    from simulatte.shopfloor import ShopFloor


def _entropy(workloads: Iterable[float]) -> float:
    """Shannon entropy of the normalized workload vector.

    Uses the ``0 · ln 0 = 0`` convention for empty bins. When the total
    workload is zero (idle shop — e.g. at ``t=0`` or briefly between
    jobs), entropy is mathematically undefined; this helper returns
    ``0`` by convention. Downstream, that makes ``Focus.beta``
    return ``0`` for every candidate in the empty-shop regime,
    deferring the decision to ``pi``/``omega``/``psi``/``gamma`` — which
    is consistent with the intuition that "WIP balance" is meaningless
    when there is no WIP. An alternative convention (treating the
    all-zero vector as uniform with ``e = ln |J|``) yields the same
    dispatch outcome (all candidates clip to 0 in ``Focus.beta``),
    so the choice is purely cosmetic — convention (a) keeps the code
    uniform with the bin-level ``0 · ln 0 = 0`` rule.
    """
    total = math.fsum(workloads)
    if total <= 0:
        return 0.0
    return -math.fsum((w / total) * math.log(w / total) for w in workloads if w > 0)


def _delta_entropy(
    *,
    job: BaseJob,
    server: Server,
    workloads: Sequence[float],
    server_index: Mapping[Server, int],
    pre_entropy: float,
) -> float:
    """Change in workload-entropy from hypothetically dispatching *job* at *server*.

    Computes ``c(i) = e(i) - pre_entropy`` where ``e(i)`` is the entropy
    of the perturbed workload vector after the dispatch. The perturbation
    is two-point: ``W'[k] = max(0, W[k] - p_ik)`` and (if a next server
    ``u`` exists in *job*'s routing) ``W'[u] = W[u] + p_iu``.

    The ``max(0, ...)`` clamp at ``k`` handles the PSP-candidate edge
    case: a PSP candidate is not yet in any server's queue or users, so
    ``W[k]`` does not include ``p_ik``. The clamp keeps ``W'[k] ≥ 0``;
    physically this represents "release into k creates load there",
    and the resulting entropy delta still gives the correct dispatch
    signal (releasing into an idle ``k`` increases imbalance, so
    ``c(i) ≤ 0`` and beta = 0 — i.e. beta refuses to pull from PSP for
    balance reasons in that situation).
    """
    k_idx = server_index[server]
    p_ik = job.routing[server]
    u = _next_server_after(job, server)

    w_prime = list(workloads)
    w_prime[k_idx] = max(0.0, w_prime[k_idx] - p_ik)
    if u is not None:
        u_idx = server_index[u]
        w_prime[u_idx] = w_prime[u_idx] + job.routing[u]

    return _entropy(w_prime) - pre_entropy


def _next_server_after(job: BaseJob, server: Server) -> Server | None:
    """The server after *server* in *job*'s routing, or ``None`` if last."""
    servers = job.servers
    try:
        idx = servers.index(server)
    except ValueError:
        return None
    if idx + 1 >= len(servers):
        return None
    return servers[idx + 1]


@dataclass(frozen=True)
class FocusContext:
    """The shop-wide aggregates of one instant that :meth:`Focus.score` reads; made by :meth:`Focus.build_context`.

    ``O`` is the set of orders scanned: queued, in process and, when a pool was given, in the pool.

    Attributes:
        max_pij: Max processing time over all pending ``(i, j)`` pairs in
            the shop (the set ``P`` in the FOCUS paper, Eq 1). ``0`` if no
            pending ops.
        empty_queue_servers: Servers whose ``queue`` is empty at the
            snapshot instant.
        max_positive_slack: Max of ``S_i`` across all jobs in ``O`` with
            positive slack; ``0`` if no positive-slack jobs.
        max_positive_pacing: Max of ``V_i = S_i / |R_i|`` across all jobs
            in ``O`` with positive ``V_i``; ``0`` if none.
        workloads: Per-server workload ``W_j = sum p_xj`` over jobs in
            ``server.queue ∪ server.users`` (full processing time). Indexed
            by ``server_index[server]``.
        server_index: Read-only mapping ``Server -> index into workloads``.
        pre_entropy: Shop-wide workload entropy at the snapshot instant
            (``e_minus`` of the WIP-balancing term); 0 when every server is idle.
        max_positive_c: Max of ``c(i) = e(i) - pre_entropy`` across all
            jobs ``i`` in ``O`` with ``c(i) > 0``; ``0`` if no improving
            dispatch exists. Beta's normalizer.
        c_values: Read-only mapping ``job -> c(i)`` for every job in ``O`` with
            remaining ops, computed in the beta pass at the job's first
            uncompleted server. Empty when ``compute_beta=False``.
    """

    max_pij: float
    empty_queue_servers: frozenset[Server]
    max_positive_slack: float
    max_positive_pacing: float
    workloads: tuple[float, ...]
    server_index: Mapping[Server, int]
    pre_entropy: float
    max_positive_c: float
    c_values: Mapping[BaseJob, float] = field(default_factory=lambda: MappingProxyType({}))


class _StateMemo:
    """Single-entry memo of a FocusContext derived from frozen shop state.

    ``Server.sort_queue`` invokes the priority policy once per queued request
    within one synchronous pass, during which ``env.now`` and the scanned shop
    state are frozen; ``Focus.build_context`` would otherwise recompute an
    identical context once per request. This caches the last context keyed on
    an identity fingerprint of the scanned state — ``now`` plus the identities
    of all queued, in-service, and PSP jobs — rebuilding only when the
    fingerprint changes. The fingerprint provably determines the context: every
    ``FocusContext`` field derives from those jobs and ``now``, and a job's
    ``unfinished_routing`` changes only when it leaves the scanned set.

    The saving is a constant factor when beta is disabled (``build`` is
    ``O(|O|)``) and asymptotically significant (``O(|O|·|J|)`` → ``O(|O|)``)
    when beta is active. The fingerprint is order-sensitive, so a queue
    reorder at the same instant forces a rebuild that is redundant (never
    stale) — an acceptable cost given the win within a sort pass.
    """

    def __init__(
        self,
        shopfloor: ShopFloor,
        *,
        psp: PreShopPool | None,
        build: Callable[[float], FocusContext],
    ) -> None:
        self._shopfloor = shopfloor
        self._psp = psp
        self._build = build
        self._key: tuple[object, ...] | None = None
        self._ctx: FocusContext | None = None

    def _fingerprint(self, now: float) -> tuple[object, ...]:
        servers = self._shopfloor.servers
        return (
            now,
            tuple(j for s in servers for j in s.queueing_jobs),
            tuple(j for s in servers for j in s.current_jobs),
            tuple(self._psp.jobs) if self._psp is not None else (),
        )

    def get(self, now: float) -> FocusContext:
        key = self._fingerprint(now)
        if self._ctx is None or key != self._key:
            self._ctx = self._build(now)
            self._key = key
        return self._ctx


class Focus:
    """FOCUS dispatching rule: the weighted average of five scores of a job at a server, each in [0, 1].

    The five parts, in the order of ``weights``: :meth:`pi` favours short operations, :meth:`omega` favours a job
    whose next server has an empty queue, :meth:`psi` favours a job with little slack to its due date,
    :meth:`gamma` favours a job behind its pace per remaining operation, and :meth:`beta` favours a dispatch
    that balances the workload of the servers. :meth:`score` is their weighted average; higher is more urgent.
    To order queues with it, wrap it in :class:`FocusPriorityRule` and set that as the router's priority policy,
    as :func:`~simulatte.builders.build_focus_system` does. To score many candidates at one instant, compute
    :meth:`build_context` once and pass it to :meth:`score`, as :class:`~simulatte.policies.Draco` does.

    The order of ``weights`` is ``(π, ξ, τ, δ, β)``, not the order ``(π, β, ξ, τ, δ)`` of Eq. 12 of the FOCUS
    paper, so a weight the paper sets to 0 for an ablation is at another index here. Each ablation gives 0 to
    the removed part and 1/4 to the others::

        FOCUS-π : (0.0,  0.25, 0.25, 0.25, 0.25)
        FOCUS-β : (0.25, 0.25, 0.25, 0.25, 0.0 )   # the default
        FOCUS-ξ : (0.25, 0.0,  0.25, 0.25, 0.25)
        FOCUS-τ : (0.25, 0.25, 0.0,  0.25, 0.25)
        FOCUS-δ : (0.25, 0.25, 0.25, 0.0,  0.25)

    The full five-part FOCUS is ``(0.2, 0.2, 0.2, 0.2, 0.2)``.

    Kasper, Land and Teunter (2023), *Omega* 114, 102726, https://doi.org/10.1016/j.omega.2022.102726.

    Args:
        weights: ``(w1, w2, w3, w4, w5)``, the weights of ``pi`` (shortest processing time), ``omega``
            (starvation response), ``psi`` (slack timing), ``gamma`` (pacing) and ``beta`` (WIP balancing).
            Each is in [0, 1] and they sum to 1; a zero weight turns its part off.

    Raises:
        ValueError: ``weights`` does not have five weights in [0, 1] summing to 1.

    Example:
        >>> from simulatte import Environment
        >>> from simulatte.builders import build_focus_system
        >>> from simulatte.dispatching_rules import Focus
        >>> env = Environment(seed=1)
        >>> _, servers, shop_floor, router, _ = build_focus_system(env=env)
        >>> env.run(until=200)
        >>> focus = Focus(weights=(0.2, 0.2, 0.2, 0.2, 0.2))
        >>> ctx = focus.build_context(shop_floor, env.now)
        >>> server = servers[2]
        >>> scores = [focus.score(request.job, server, ctx, env.now) for request in server.queue]
        >>> len(scores), all(0.0 <= score <= 1.0 for score in scores)
        (6, True)
    """

    # FOCUS is a class, unlike the stateless rule factories such as planned_slack_time, because it exposes
    # each part as a method of its own and a per-decision build_context that DRACO shares across candidates;
    # a bare (job, server) -> float closure cannot expose them. FocusPriorityRule adapts it to the priority
    # policy contract. Do not reorder the weight tuple: Draco, the default and every caller depend on it. The
    # tuple follows the DRACO paper's Eq. 9 with beta appended; index to FOCUS Eq. 12 slot:
    #   w1 pi (Eq-12 w1), w2 omega (w3), w3 psi (w4), w4 gamma (w5), w5 beta (w2).
    # The default and the all-equal weights are the same in both orders.

    def __init__(
        self,
        weights: tuple[float, float, float, float, float] = (0.25, 0.25, 0.25, 0.25, 0.0),
    ) -> None:
        if len(weights) != 5:
            raise ValueError(f"focus weights must have exactly 5 elements, got {len(weights)}")
        if not all(0.0 <= w <= 1.0 for w in weights):
            raise ValueError(f"focus weights must each be in [0, 1], got {weights}")
        if not math.isclose(sum(weights), 1.0, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(f"focus weights must sum to 1, got {sum(weights)}")
        self.w1, self.w2, self.w3, self.w4, self.w5 = weights

    @staticmethod
    def build_context(
        shopfloor: ShopFloor,
        now: float,
        *,
        psp: PreShopPool | None = None,
        compute_beta: bool = True,
    ) -> FocusContext:
        """Compute the shop-wide aggregates that :meth:`score` needs at one instant.

        The aggregates range over every order on the floor (queued or in process) and, when ``psp`` is given,
        the jobs of the pool. Compute the context once per instant and pass it to every :meth:`score` of that
        instant; it is stale once the floor changes.

        Args:
            shopfloor: The shop floor to scan.
            now: The current simulation time.
            psp: The pre-shop pool, when pool jobs are candidates too (as in DRACO).
            compute_beta: Compute each job's change of workload entropy, which :meth:`beta` reads. Pass
                False when the ``beta`` weight is 0, to skip the most expensive part; :meth:`beta` then
                returns 0.

        Returns:
            The aggregates, as a :class:`FocusContext`.
        """
        # The order book O is every arrived, not-yet-completed order: queued (server.queue), in process
        # (server.users) and, when given, the pool. This matches the FOCUS paper (Kasper et al. 2023, Omega,
        # section 3), where H_j is part of O and W_j = Q_j with H_j, so every normalizer (max_pij, slack,
        # pacing, beta's max_positive_c) and the workload and entropy baseline range over one population. The
        # operation an in-process order is executing counts as remaining (it is in unfinished_routing), as
        # the workloads already count its full p_ij.
        #
        # Cost: O(|O| * |J|), the |J| factor from one entropy evaluation per job in O; O(|O|) without beta.
        # With compute_beta=False, workloads, server_index and pre_entropy are still filled (they are cheap),
        # so a direct beta call is safe and returns 0 through its max_positive_c guard.
        #
        # In an empty shop the workload vector is all zero, _entropy returns 0 by convention, every c(i) is 0
        # and beta is 0 for every candidate; _entropy has the reasons.
        max_pij = 0.0
        max_positive_slack = 0.0
        max_positive_pacing = 0.0
        empty_queue_servers = frozenset(s for s in shopfloor.servers if len(s.queue) == 0)

        servers: Sequence[Server] = shopfloor.servers
        server_index: dict[Server, int] = {s: i for i, s in enumerate(servers)}
        workloads: list[float] = [
            math.fsum(j.routing[s] for j in s.queueing_jobs) + math.fsum(j.routing[s] for j in s.current_jobs)
            for s in servers
        ]
        pre_entropy = _entropy(workloads)

        # O is the order book: every arrived, not-yet-completed order. Per
        # Kasper et al. (2023, Omega, Section 3) H_j ⊆ O, so in-process orders
        # (server.users) belong to it alongside queued orders (server.queue)
        # and — when scoring release decisions — PSP candidates. All four
        # normalizers (max_pij, slack, pacing, beta's max_positive_c) and the
        # workload/entropy baseline therefore range over one population. An
        # in-process order's currently-executing operation counts as remaining
        # (via unfinished_routing), consistent with the workload vector above
        # which already includes its full p_ij (W_j = Q_j ∪ H_j, Eq 2).
        jobs: list[BaseJob] = [j for s in shopfloor.servers for j in (*s.queueing_jobs, *s.current_jobs)]
        if psp is not None:
            jobs.extend(psp.jobs)

        max_positive_c = 0.0
        c_values: dict[BaseJob, float] = {}
        for job in jobs:
            remaining = job.unfinished_routing
            if not remaining:
                continue
            sum_remaining_pt = 0.0
            for srv in remaining:
                pt = job.routing[srv]
                if pt > max_pij:
                    max_pij = pt
                sum_remaining_pt += pt
            s_i = job.due_date - now - sum_remaining_pt
            if s_i > 0:
                if s_i > max_positive_slack:
                    max_positive_slack = s_i
                v_i = s_i / len(remaining)
                if v_i > max_positive_pacing:
                    max_positive_pacing = v_i

            # Beta: c(i) at the job's first uncompleted server. Skipped when
            # beta is disabled (compute_beta=False) — the dominant per-rebuild
            # cost, pure waste when the beta weight is 0.
            if compute_beta:
                k = remaining[0]
                c_i = _delta_entropy(
                    job=job,
                    server=k,
                    workloads=workloads,
                    server_index=server_index,
                    pre_entropy=pre_entropy,
                )
                if c_i > max_positive_c:
                    max_positive_c = c_i
                c_values[job] = c_i

        return FocusContext(
            max_pij=max_pij,
            empty_queue_servers=empty_queue_servers,
            max_positive_slack=max_positive_slack,
            max_positive_pacing=max_positive_pacing,
            workloads=tuple(workloads),
            server_index=MappingProxyType(server_index),
            pre_entropy=pre_entropy,
            max_positive_c=max_positive_c,
            c_values=MappingProxyType(c_values),
        )

    def pi(self, job: BaseJob, server: Server, ctx: FocusContext) -> float:
        """Shortest-processing-time part (Eq. 1 of the paper): favours short operations at the server.

        Args:
            job: The candidate job.
            server: The server where it would be processed.
            ctx: The aggregates of this instant, from :meth:`build_context`.

        Returns:
            ``1 - p_ik / ctx.max_pij``, or 1 when ``ctx.max_pij`` is 0.
        """
        if ctx.max_pij <= 0:
            return 1.0
        p_ik = job.routing[server]
        return 1.0 - p_ik / ctx.max_pij

    def omega(self, job: BaseJob, server: Server, ctx: FocusContext) -> float:
        """Starvation-response part (Eq. 7 of the paper): favours a job whose next server has an empty queue.

        Args:
            job: The candidate job.
            server: The server where it would be processed.
            ctx: The aggregates of this instant, from :meth:`build_context`.

        Returns:
            :meth:`pi` when the next server of the job's routing had an empty queue at the instant of ``ctx``,
            otherwise 0; 0 when ``server`` is the last of the routing.
        """
        next_srv = _next_server_after(job, server)
        if next_srv is None:
            return 0.0
        if next_srv in ctx.empty_queue_servers:
            return self.pi(job, server, ctx)
        return 0.0

    def psi(self, job: BaseJob, ctx: FocusContext, now: float) -> float:
        """Slack-timing part (Eqs. 8 and 9 of the paper): favours a job with little slack to its due date.

        The slack is ``S_i = d_i - now - (sum of the job's remaining processing times)``.

        Args:
            job: The candidate job.
            ctx: The aggregates of this instant, from :meth:`build_context`.
            now: The current simulation time.

        Returns:
            1 when ``S_i <= 0`` (the job is late or just in time) or no job has positive slack, otherwise
            ``1 - S_i / ctx.max_positive_slack``.
        """
        s_i = self._slack(job, now)
        if s_i <= 0:
            return 1.0
        if ctx.max_positive_slack <= 0:
            return 1.0
        return 1.0 - s_i / ctx.max_positive_slack

    def gamma(self, job: BaseJob, ctx: FocusContext, now: float) -> float:
        """Pacing part (Eqs. 10 and 11 of the paper): favours a job behind its pace per remaining operation.

        The pace is ``V_i = S_i / (number of remaining operations)``, with ``S_i`` the slack of :meth:`psi`.

        Args:
            job: The candidate job.
            ctx: The aggregates of this instant, from :meth:`build_context`.
            now: The current simulation time.

        Returns:
            1 when ``V_i <= 0``, when the job has no remaining operation or when no job has a positive pace,
            otherwise ``1 - V_i / ctx.max_positive_pacing``.
        """
        remaining = job.unfinished_routing
        if not remaining:
            return 1.0
        s_i = job.due_date - now - math.fsum(job.routing[srv] for srv in remaining)
        v_i = s_i / len(remaining)
        if v_i <= 0:
            return 1.0
        if ctx.max_positive_pacing <= 0:
            return 1.0
        return 1.0 - v_i / ctx.max_positive_pacing

    def beta(self, job: BaseJob, server: Server, ctx: FocusContext) -> float:
        """WIP-balancing part (Eqs. 2 to 6 of the paper): favours a dispatch that balances the servers' workload.

        ``c(i)`` is the change of the entropy of the servers' workloads if the job were dispatched at the
        server: its processing time leaves the server and its next operation's time joins its next server.

        Args:
            job: The candidate job.
            server: The job's first unfinished server (``job.unfinished_routing[0]``). Another server can give
                a value above 1.
            ctx: The aggregates of this instant, from :meth:`build_context`.

        Returns:
            ``c(i) / ctx.max_positive_c`` when ``c(i) > 0``, otherwise 0; 0 when no candidate improves the
            balance.
        """
        # The guard on max_positive_c keeps a context built over another candidate set from dividing by 0.
        # The server must be the job's first unfinished server, where build_context normalised
        # max_positive_c and cached c_values; every built-in caller passes it (a queue is scored at its own
        # server, a pool job at its first server), so the cached c_i equals a fresh _delta_entropy.
        c_i = ctx.c_values.get(job)  # server implicit: cache built at job's unfinished_routing[0]
        if c_i is None:
            c_i = _delta_entropy(
                job=job,
                server=server,
                workloads=ctx.workloads,
                server_index=ctx.server_index,
                pre_entropy=ctx.pre_entropy,
            )
        if c_i <= 0.0:
            return 0.0
        if ctx.max_positive_c <= 0:
            return 0.0
        return c_i / ctx.max_positive_c

    def score(self, job: BaseJob, server: Server, ctx: FocusContext, now: float) -> float:
        """Return the weighted average of the five parts, in [0, 1]; higher is more urgent.

        Args:
            job: The candidate job.
            server: The server where it would be processed (the job's first unfinished server).
            ctx: The aggregates of this instant, from :meth:`build_context`.
            now: The current simulation time.

        Returns:
            The score.
        """
        beta_term = self.w5 * self.beta(job, server, ctx) if self.w5 != 0.0 else 0.0
        return (
            self.w1 * self.pi(job, server, ctx)
            + self.w2 * self.omega(job, server, ctx)
            + self.w3 * self.psi(job, ctx, now)
            + self.w4 * self.gamma(job, ctx, now)
            + beta_term
        )

    @staticmethod
    def _slack(job: BaseJob, now: float) -> float:
        """``S_i = d_i - now - sum(p_ij for j in R_i)`` over ``job.unfinished_routing``."""
        return job.due_date - now - math.fsum(job.routing[srv] for srv in job.unfinished_routing)


class FocusPriorityRule:
    """A :class:`Focus` as a router priority policy: a callable ``(job, server) -> float``.

    It returns the negated FOCUS score, since a queue serves the lowest value first. Set it as
    :attr:`Router.priority_policies <simulatte.router.Router.priority_policies>`. The score is computed from the
    shop's state at the moment the queue is sorted.

    Args:
        focus: The rule and its weights.
        shopfloor: The shop floor whose state the scores read.
        psp: The pre-shop pool; when given, its jobs enter the FOCUS aggregates before their release.
    """

    # Server.sort_queue re-evaluates the priority policy for every queued request before each dispatch
    # (_trigger_put calls it). The context is memoised within one sort pass (same now, frozen shop state) and
    # rebuilt whenever the scanned state changes, so the key at dispatch reflects the current shop and no
    # external refresh is needed.

    def __init__(self, focus: Focus, shopfloor: ShopFloor, *, psp: PreShopPool | None = None) -> None:
        self.focus = focus
        self.shopfloor = shopfloor
        self.psp = psp
        self._memo = _StateMemo(
            shopfloor,
            psp=psp,
            build=lambda now: focus.build_context(shopfloor, now, psp=psp, compute_beta=focus.w5 != 0.0),
        )

    def __call__(self, job: BaseJob, server: Server) -> float:
        now = self.shopfloor.env.now
        ctx = self._memo.get(now)
        return -self.focus.score(job, server, ctx, now)
