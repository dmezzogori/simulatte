"""The stock :class:`~simulatte.intralogistics.traffic.TrafficPolicy` implementations."""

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
    """The default traffic policy: wait, then look for a detour; break a deadlock by moving the least important member.

    Pass it, or a subclass, as ``ReservationController(policy=...)``.

    - ``on_blocked`` keeps waiting when a wait starts, and at each review first tries a reroute around what blocks
      the vehicle.
    - ``on_deadlock`` orders the members by priority (lowest first), without a pallet before with one, latest to
      wait first, then id. It proposes ``GiveUp(retry_after)`` for each member without a pallet whose resolutions
      reached `max_resolutions` and whose ``give_ups`` are below `max_give_ups`; then a reroute, and then a step
      aside, for each member whose resolutions are below `max_resolutions`. A member that gets no proposal is left
      in place; when no proposal succeeds, the run fails with ``RunFailure("deadlock")``.
    - ``make_way_target`` answers None: the standard search chooses.

    Args:
        reroute_after: The time between reviews of a wait; None for no review.
        max_detour: A reroute at a review may cost at most this many times the remaining route.
        max_resolutions: How many times a travel may be rerouted or stepped aside.
        max_give_ups: A give-up is proposed only while the wait's ``give_ups`` is below it; 0 proposes none.
        retry_after: The delay of a give-up.

    Raises:
        ValueError: `retry_after` is not positive and finite.
    """

    # The bound on resolutions keeps a travel between standing blockers from being rerouted back and forth without
    # end.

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
        """Keep waiting; at a review, first try a reroute around the blockers.

        Args:
            wait: The open wait.
            view: The traffic view.

        Returns:
            ``(KeepWaiting(reroute_after),)`` when the wait has just started or the travel's resolutions reached
            `max_resolutions`; otherwise a :class:`Reroute` bounded by `max_detour`, then that ``KeepWaiting``.
        """
        keep = KeepWaiting(self.reroute_after)
        if wait.resolutions >= self.max_resolutions or wait.reviews == 0:
            return (keep,)
        return (Reroute(_avoid(wait.blockers), self.max_detour), keep)

    def on_deadlock(self, waits: Sequence[TrafficWait], view: TrafficView) -> Sequence[tuple[AGV, Reaction]]:
        """Propose give-ups, then reroutes, then steps aside, least important member first.

        Args:
            waits: The waits of the deadlocked vehicles.
            view: The traffic view.

        Returns:
            The proposals in the order the class description gives; empty when no member may move.
        """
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
        """Let the standard search choose where an idle blocker moves.

        Args:
            blocker: The idle vehicle that blocks the wait.
            wait: The wait it blocks.
            view: The traffic view.

        Returns:
            None, which selects the node of the standard search.
        """
        return None


class WaitOnly:
    """The reference traffic policy: every blocked vehicle keeps waiting, without a review; no deadlock is broken and
    no idle blocker is asked to make way.

    Pass it as ``ReservationController(policy=WaitOnly())``. Under it a deadlock fails the run with
    ``RunFailure("deadlock")``, and a wait behind an idle vehicle that nothing moves is reported stuck
    (``traffic.wait_stuck``) and goes on.
    """

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Sequence[Reaction]:
        """Keep waiting, without a review.

        Args:
            wait: The open wait.
            view: The traffic view.

        Returns:
            ``(KeepWaiting(None),)``.
        """
        return (KeepWaiting(None),)

    def on_deadlock(self, waits: Sequence[TrafficWait], view: TrafficView) -> Sequence[tuple[AGV, Reaction]]:
        """Propose nothing, so that the deadlock fails the run.

        Args:
            waits: The waits of the deadlocked vehicles.
            view: The traffic view.

        Returns:
            An empty tuple.
        """
        return ()

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> StayIdle:
        """Leave the idle blocker where it is.

        Args:
            blocker: The idle vehicle that blocks the wait.
            wait: The wait it blocks.
            view: The traffic view.

        Returns:
            ``StayIdle()``.
        """
        return StayIdle()
