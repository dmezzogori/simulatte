"""DRACO non-hierarchical work-in-progress control policy.

Implements DRACO (*Dispatching, Release, and Authorization for Controlled
Order flow*) from Kasper, Land, Teunter (2023), *Non-hierarchical
work-in-progress control in manufacturing*, IJPE 257, 108768. DRACO
merges release, authorization, and dispatching into a single per-server
decision triggered on every job completion: at each completion at server
``k``, the policy scores every candidate in ``Q_k ∪ P_k`` (queued jobs
at ``k`` plus PSP jobs whose first server is ``k``) by a weighted total
impact ``w^R·R + w^A·A + w^D·D`` and selects the maximum.

DRACO uses FOCUS (Kasper et al. 2023, Omega 114, 102726) as its
dispatching component — see ``simulatte.dispatching_rules.Focus``.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, cast

from simulatte.dispatching_rules.focus import Focus, FocusContext, _StateMemo, _next_server_after
from simulatte.policies.events import PolicyDecision
from simulatte.policies.starvation_avoidance import starvation_avoidance

if TYPE_CHECKING:  # pragma: no cover
    from simulatte.job import BaseJob, ProductionJob
    from simulatte.psp import PreShopPool
    from simulatte.router import Router
    from simulatte.server import Server
    from simulatte.shopfloor import ShopFloor


class Draco:
    """DRACO: release and dispatching taken as one decision, each time a machine finishes an operation.

    When a job finishes processing at server ``k``, DRACO scores every job queued at ``k`` and every job of the
    pre-shop pool whose first server is ``k``, and the job with the highest score is processed next at ``k``; a
    winner from the pool is released onto the shop floor.

    The score is ``w^R * R + w^A * A + w^D * D``. ``R`` depends on the number of jobs on the floor against
    ``wip_target``: it favours the pool when the floor holds few jobs, the queue when it holds many. ``A``
    depends on the jobs in process at ``k`` and queued or in process at the job's next server, against
    ``loop_target``; it is 1 when ``k`` is the job's last server. ``D`` is the
    :class:`~simulatte.dispatching_rules.Focus` score.

    Constructing it wires it in: it sets ``router.priority_policies`` to :meth:`priority_policy`, registers
    :meth:`decide_next_job` on ``shopfloor.on_processing_end`` and, when ``psp`` is given, registers
    :func:`~simulatte.policies.starvation_avoidance.starvation_avoidance` on ``psp.on_arrival``, so that a job
    arriving at an idle first server is released without a score and an empty shop starts.
    :func:`~simulatte.builders.build_draco_system` builds a whole shop with it.

    Servers must have capacity 1. A job routed into an idle server downstream takes it without a decision,
    even when a pool job waits for it.

    Kasper, Land and Teunter (2023), *International Journal of Production Economics* 257, 108768,
    https://doi.org/10.1016/j.ijpe.2022.108768.

    Args:
        shopfloor: The shop floor whose jobs and servers DRACO counts and scores.
        router: The router of the jobs; its ``priority_policies`` is set to :meth:`priority_policy`. Jobs the
            router creates afterwards are ordered by it.
        focus_weights: ``(w1, w2, w3, w4, w5)``, the weights of the five parts of the
            :class:`~simulatte.dispatching_rules.Focus` score.
        total_impact_weights: ``(w^R, w^A, w^D)``, each in [0, 1], summing to 1. The default ``(0.25, 0.25,
            0.5)`` is the paper's full configuration.
        wip_target: Target number of jobs on the shop floor (queued or in process), greater than 0.
        loop_target: Target number of jobs between a server and the next server of a job's routing, greater
            than 0: one number for every pair, or a dictionary by ``(server, next_server)`` that holds every
            pair a job can take.
        psp: The pre-shop pool. Its jobs are candidates of the decision and enter the FOCUS aggregates. Without
            it, only queued jobs are candidates.

    Raises:
        ValueError: ``total_impact_weights`` does not have three weights in [0, 1] summing to 1, ``wip_target``
            or a loop target is not greater than 0, or ``loop_target`` is an empty dictionary.
    """

    # DRACO is a class, not a dispatching-rule factory, because it holds state coupled to the shop (the WIP
    # target, the loop targets, the embedded Focus and the one-shot force flags) and exposes two callbacks:
    # priority_policy for the queues and decide_next_job for processing ends.
    #
    # The winner of a decision must be the next job processed at k. priority_policy re-derives queue scores on
    # every sort_queue, and for multi-operation jobs the context can shift between the decision and the
    # dispatch, so the order sort_queue produces could differ from the decision. DRACO therefore sets a force
    # flag for the winner, from the queue or the pool, and priority_policy returns -inf for that job at that
    # server while the flag is set, which keeps it at queue[0] across every re-sort. The flag is cleared at the
    # start of the next decide_next_job for the same server, not on first read, so repeated _trigger_put sorts
    # cannot wipe it out. This assumes one freed slot per completion, that is capacity 1.
    #
    # Timing. decide_next_job runs synchronously inside ShopFloor.main as soon as the server.request() block
    # exits: server.release has removed the request from users and scheduled a Release event (NORMAL), which
    # has not been dequeued, and no process has resumed. A pool winner is added with shopfloor.add; the new
    # process's Initialize event is URGENT, so it runs before the pending Release, its server.request finds
    # users empty and is granted the slot, and the Release then finds nothing to dispatch. A queue winner needs
    # no new process: the Release event's sort_queue sees the -inf and grants the winner. Correctness rests on
    # event priority (URGENT before NORMAL) and on the live -inf, never on the order of same-priority events.
    #
    # Decision instant. The callback fires before the job that just finished re-enters its next server's
    # queue, so a multi-operation triggering job is not in the scan. Since the winner is pinned, dispatch
    # follows the decision and R, A and D are consistent at that one instant. Whether the job in transit should
    # be counted is a question of faithfulness to the paper, like the O set of Focus.build_context.
    #
    # Cold start. Decisions are triggered only by completions, so in an idle shop an arriving job would wait in
    # the pool for ever; starvation_avoidance on psp.on_arrival releases it when its first server is idle. That
    # release bypasses the scoring. Its faithfulness to Kasper et al. (2023) has not been checked against the
    # paper.
    #
    # No decision on routing in. When a released job routes into an idle downstream server B while a pool job
    # for B waits, SimPy grants B to the arriving job at once and DRACO never weighs the pool job. This is rare
    # at the paper's utilisation of about 90 % and is not corrected.

    def __init__(
        self,
        *,
        shopfloor: ShopFloor,
        router: Router,
        focus_weights: tuple[float, float, float, float, float] = (0.25, 0.25, 0.25, 0.25, 0.0),
        total_impact_weights: tuple[float, float, float] = (0.25, 0.25, 0.5),
        wip_target: int,
        loop_target: int | dict[tuple[Server, Server], int],
        psp: PreShopPool | None = None,
    ) -> None:
        if len(total_impact_weights) != 3:
            raise ValueError(f"total_impact_weights must have exactly 3 elements, got {len(total_impact_weights)}")
        if not all(0.0 <= w <= 1.0 for w in total_impact_weights):
            raise ValueError(f"total_impact_weights must each be in [0, 1], got {total_impact_weights}")
        if not math.isclose(sum(total_impact_weights), 1.0, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(f"total_impact_weights must sum to 1, got {sum(total_impact_weights)}")
        if wip_target <= 0:
            raise ValueError(f"wip_target must be > 0, got {wip_target}")
        if isinstance(loop_target, dict):
            if not loop_target:
                raise ValueError("loop_target dict must not be empty")
            if not all(v > 0 for v in loop_target.values()):
                raise ValueError(f"loop_target values must all be > 0, got {loop_target}")
        elif loop_target <= 0:
            raise ValueError(f"loop_target must be > 0, got {loop_target}")

        self.focus = Focus(weights=focus_weights)
        self.wR, self.wA, self.wD = total_impact_weights
        self.tau = wip_target
        self.loop_target = loop_target
        self._shopfloor = shopfloor
        self._psp = psp
        self._forced_at_server: dict[Server, ProductionJob] = {}
        self._ctx_memo = _StateMemo(
            self._shopfloor,
            psp=self._psp,
            build=lambda now: self.focus.build_context(
                self._shopfloor, now, psp=self._psp, compute_beta=self.focus.w5 != 0.0
            ),
        )
        self._last_ctx: FocusContext | None = None
        self._last_wip: int = 0

        # Self-wire every hook DRACO depends on (mirrors Slar.__init__), so the
        # builder stays a single line and a user constructing Draco directly
        # cannot forget any of them. router.priority_policies is read at
        # job-creation time, so post-construction assignment is sufficient.
        router.priority_policies = self.priority_policy
        shopfloor.on_processing_end(self.decide_next_job)
        if psp is not None:
            psp.on_arrival(starvation_avoidance)

    # ----- Public API -----

    def priority_policy(self, job: BaseJob, server: Server) -> float:
        """Return the priority of a queued job at a server (lower is served first); the router's priority policy.

        The job DRACO has chosen at the server is pinned with ``-inf`` until the server's next decision. Any
        other job gets the negated DRACO score computed with the queue-side ``R``.

        Args:
            job: The queued job.
            server: The server whose queue is sorted.

        Returns:
            ``-inf`` for the chosen job, otherwise the negated score.
        """
        # The force flag is per (server, job): other jobs at the server, and the same job at another server, are
        # scored normally. R is the same for every job of a queue at one instant; it is kept for the sign.
        forced = self._forced_at_server.get(server)
        if forced is job:
            return float("-inf")
        return -self._queue_side_score(job, server)

    def decide_next_job(self, _triggering_job: ProductionJob, server_k: Server) -> None:
        """Choose the next job at a server that has just finished an operation; registered on
        ``shopfloor.on_processing_end``.

        Scores the jobs queued at ``server_k`` and the pool's jobs whose first server is ``server_k``, pins the
        winner at the head of the server's queue and, when it comes from the pool, releases it onto the shop
        floor. Emits :class:`~simulatte.policies.events.PolicyDecision` with action ``force_pin``, and
        ``release`` for a pool winner. Does nothing when there is no candidate.

        Args:
            _triggering_job: The job that finished the operation (unused).
            server_k: The server that finished it.
        """
        # The pool candidates and the FOCUS context both come from self._psp, the pool _queue_side_score uses,
        # so the decision and the queue ordering never disagree on the source of the O aggregate.
        psp = self._psp

        # Clear any force flag from the previous decide_next_job for this
        # server.  The previous winner has either been dispatched (and is
        # no longer in the queue) or moved on; the flag has done its job.
        self._forced_at_server.pop(server_k, None)

        now = self._shopfloor.env.now
        # ctx and wip come from the shared memo. The callback fires before the
        # just-finished job re-enters its next server's queue, so a multi-op
        # triggering job is (deliberately) not counted — see the "Decision instant"
        # comment at the top of the class; the force-pin makes dispatch follow this
        # decision verbatim, so R/A/D are consistent at this single instant.
        ctx, wip = self._ctx_and_wip(now)

        queue_jobs = [req.job for req in server_k.queue]
        queue_scores: dict[BaseJob, float] = {
            j: self._full_score(j, server_k, ctx, now, wip, in_psp=False) for j in queue_jobs
        }

        psp_candidates = [j for j in psp.jobs if j.starts_at(server_k)] if psp is not None else []
        psp_scores: dict[BaseJob, float] = {
            j: self._full_score(j, server_k, ctx, now, wip, in_psp=True) for j in psp_candidates
        }

        all_scores: dict[BaseJob, float] = {**queue_scores, **psp_scores}
        if not all_scores:
            return

        winner = max(all_scores, key=lambda j: all_scores[j])

        # The decision is authoritative: force-pin the winner at server_k so
        # the imminent Release event's sort_queue cannot put a different job at
        # queue[0]. winner is a ProductionJob (queue requests and psp.jobs both
        # carry ProductionJob), so the cast is safe.
        winner_job: ProductionJob = cast("ProductionJob", winner)
        self._forced_at_server[server_k] = winner_job
        env = self._shopfloor.env
        if env.wants(PolicyDecision):
            env.emit(PolicyDecision(policy=type(self).__name__, job=winner_job.id, action="force_pin"))

        if winner in psp_scores and psp is not None:
            # PSP winner: release it onto the shop floor (psp_scores is non-empty
            # only when self._psp is not None). The new process's URGENT Initialize
            # precedes the NORMAL Release, so it grabs the freed slot immediately.
            if env.wants(PolicyDecision):
                env.emit(PolicyDecision(policy=type(self).__name__, job=winner_job.id, action="release"))
            psp.remove(job=winner_job, reason="released")
            psp.shopfloor.add(winner_job)
        # else: queue winner — already in server_k.queue; the force flag alone
        # pins it at queue[0] for the imminent Release event's sort_queue.

    # ----- Internal helpers (R, A, scoring) -----

    def _count_wip(self) -> int:
        """``W = Σ(|Q_j| + |H_j|)`` over all servers.

        Count-based (jobs), independent of the shopfloor's ``WIPStrategy``
        (Standard/Corrected), which measures *workload*. The two metrics
        will not match numerically — DRACO's ``τ`` is a job count.
        """
        return sum(len(s.queue) + s.count for s in self._shopfloor.servers)

    def _ro_P(self, wip: int) -> float:
        """``ro^P = max(0, 1 - W/(2τ))`` (PSP-side R term)."""
        return max(0.0, 1.0 - wip / (2.0 * self.tau))

    def _ro_Q(self, wip: int) -> float:
        """``ro^Q = min(1, W/(2τ))`` (queue-side R term)."""
        return min(1.0, wip / (2.0 * self.tau))

    def _overlapping_loop_count(self, server_k: Server, server_u: Server) -> int:
        """``a_{k,u} = |H_k| + |Q_u| + |H_u|``.

        Note: at DRACO decision time the triggered server has just freed
        its slot, so ``|H_k| = 0``. This formula is
        general and also correct in other call sites (e.g. priority
        evaluation at queue entry on a still-busy server).
        """
        return server_k.count + len(server_u.queue) + server_u.count

    def _overlapping_loop_target(self, server_k: Server, server_u: Server) -> int:
        """Resolve ``ε_{k,u}`` from the scalar or per-pair dict parameter."""
        if isinstance(self.loop_target, dict):
            return self.loop_target[(server_k, server_u)]
        return self.loop_target

    def _authorization_impact(self, job: BaseJob, server_k: Server) -> float:
        """The authorization impact ``A(i, k)``.

        Returns 1 when *server_k* is the last operation in *job*'s
        routing. Otherwise:
        ``A = max(0, 1 - a_{k,u} / ε_{k,u})``.
        """
        u = _next_server_after(job, server_k)
        if u is None:
            return 1.0
        a = self._overlapping_loop_count(server_k, u)
        eps = self._overlapping_loop_target(server_k, u)
        if a >= eps:
            return 0.0
        return 1.0 - a / eps

    def _full_score(
        self,
        job: BaseJob,
        server: Server,
        ctx: FocusContext,
        now: float,
        wip: int,
        *,
        in_psp: bool,
    ) -> float:
        """Full DRACO total impact for *job* at *server*.

        Uses ``ro^P`` when ``in_psp`` else ``ro^Q`` for the R term.
        """
        ro_r = self._ro_P(wip) if in_psp else self._ro_Q(wip)
        a_impact = self._authorization_impact(job, server)
        d_impact = self.focus.score(job, server, ctx, now)
        return self.wR * ro_r + self.wA * a_impact + self.wD * d_impact

    def _ctx_and_wip(self, now: float) -> tuple[FocusContext, int]:
        """Shared, memoized (ctx, wip) for the decision and queue-ordering paths.

        The memo returns a new FocusContext object at least whenever the scanned
        shop state changes, so count-WIP (over that same state) is recomputed
        only when the context is rebuilt — collapsing both the per-request
        build_context and _count_wip in a sort_queue pass to one evaluation.
        """
        ctx = self._ctx_memo.get(now)
        if ctx is not self._last_ctx:
            self._last_ctx = ctx
            self._last_wip = self._count_wip()
        return ctx, self._last_wip

    def _queue_side_score(self, job: BaseJob, server: Server) -> float:
        """Queue-side DRACO total impact (``R = ro^Q``).

        Pulls a memoized ``ctx``/``wip`` from ``_ctx_and_wip`` (shared with
        ``decide_next_job``) rather than rebuilding per call. Within a single
        synchronous sort pass the shop state is frozen, so all requests share
        the same context and WIP count at O(1) after the first call.
        """
        now = self._shopfloor.env.now
        ctx, wip = self._ctx_and_wip(now)
        return self._full_score(job, server, ctx, now, wip, in_psp=False)
