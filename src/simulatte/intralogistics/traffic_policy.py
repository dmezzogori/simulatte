"""The stock :class:`~simulatte.intralogistics.traffic.TrafficPolicy` implementations (spec §7.9, design §5.4)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simulatte.intralogistics.traffic import GiveUp, KeepWaiting, Reroute, StayIdle, StepAside

if TYPE_CHECKING:
    from collections.abc import Sequence

    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.network import Resource
    from simulatte.intralogistics.traffic import Blocker, Reaction, TrafficView, TrafficWait

__all__ = ["StandardTrafficPolicy", "WaitOnly"]


def _avoid(blockers: Sequence[Blocker]) -> frozenset[Resource]:
    return frozenset(resource for blocker in blockers for resource in blocker.resources)


class StandardTrafficPolicy:
    """Wait, then look for a detour; break deadlocks by moving the least important member.

    ``on_blocked``: on the first call keep waiting; at a review, reroute around every blocked resource when the detour
    costs at most `max_detour` times the remaining route. A reroute is offered only while the wait's resolutions are
    below `max_resolutions`, so a travel between standing blockers is not rerouted back and forth without end. Every
    sequence ends with ``KeepWaiting(reroute_after)``.

    ``on_deadlock``: members by priority (lowest first), unloaded before loaded, latest wait first, then id. First
    ``GiveUp(retry_after)`` for each unloaded member whose resolutions reached `max_resolutions` and whose give-ups
    (``wait.give_ups``: its mission's; for a rest or make-way move the vehicle's give-ups of moves since one of its
    moves arrived or one of its missions concluded, W63; for a charge's travel the charge's) are fewer than
    `max_give_ups`, then ``Reroute`` around what
    blocks it and then ``StepAside`` for each member below the bound on resolutions. A member at that bound that is
    loaded, or whose give-ups reached `max_give_ups`, is left out; when no attempt is left, the deadlock stands and the
    run fails with ``RunFailure(deadlock)``.

    ``make_way_target`` returns None, which selects the standard search.

    Raises `ValueError` for a `retry_after` that is not positive and finite.
    """

    def __init__(
        self,
        *,
        reroute_after: float | None = 30.0,
        max_detour: float = 1.5,
        max_resolutions: int = 8,
        max_give_ups: int = 3,
        retry_after: float = 1.0,
    ) -> None:
        GiveUp(retry_after)  # checks the delay now, not at the first deadlock
        self.reroute_after = reroute_after
        self.max_detour = max_detour
        self.max_resolutions = max_resolutions
        self.max_give_ups = max_give_ups
        self.retry_after = retry_after

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Sequence[Reaction]:
        keep = KeepWaiting(self.reroute_after)
        if wait.resolutions >= self.max_resolutions or wait.reviews == 0:
            return (keep,)
        return (Reroute(_avoid(wait.blockers), self.max_detour), keep)

    def on_deadlock(self, waits: Sequence[TrafficWait], view: TrafficView) -> Sequence[tuple[AGV, Reaction]]:
        ordered = sorted(waits, key=lambda wait: (wait.priority, wait.loaded, -wait.since, wait.agv.id))
        bound = self.max_resolutions
        attempts: list[tuple[AGV, Reaction]] = [
            (wait.agv, GiveUp(self.retry_after))
            for wait in ordered
            if not wait.loaded and wait.resolutions >= bound and wait.give_ups < self.max_give_ups
        ]
        movable = [wait for wait in ordered if wait.resolutions < bound]
        attempts += [(wait.agv, Reroute(_avoid(wait.blockers))) for wait in movable]
        attempts += [(wait.agv, StepAside()) for wait in movable]
        return attempts

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> Node | None:
        return None


class WaitOnly:
    """The reference traffic policy: every blocked vehicle keeps waiting, without a review; no deadlock is broken and
    no idle blocker is asked to make way (design §5.4, §5.7).

    Under it a deadlock fails the run with ``RunFailure(deadlock)``, and a wait behind an idle vehicle that nothing
    moves is reported stuck (``traffic.wait_stuck``) and goes on.
    """

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Sequence[Reaction]:
        return (KeepWaiting(None),)

    def on_deadlock(self, waits: Sequence[TrafficWait], view: TrafficView) -> Sequence[tuple[AGV, Reaction]]:
        return ()

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> StayIdle:
        return StayIdle()
