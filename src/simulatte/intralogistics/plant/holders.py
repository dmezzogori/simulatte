"""The plant's holders: the generic holders with the hooks the plant's fixed rules need.

Each is a private subclass without ``kind=``, so it keeps its parent's entity kind, state schema and layout binding.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from simulatte.intralogistics.stand import Stand

if TYPE_CHECKING:
    from simulatte.intralogistics.pallet import Pallet, Position

__all__ = ["LineStand", "PickUpListener"]


class PickUpListener(Protocol):
    """What a :class:`LineStand` forwards its pick-ups to: the plant's production."""

    def picked_up(self, position: Position, pallet: Pallet) -> None: ...


class LineStand(Stand):
    """The stand of a production line: the generic :class:`~simulatte.intralogistics.stand.Stand`, whose ``picked_up``
    hook (the end of the base pick-up, companion C-02) is forwarded to the plant's production, which starts the line's
    next pallet or completes its batch there (P-05). Until a production listens (``listener``), it does nothing."""

    listener: PickUpListener | None = None

    def picked_up(self, position: Position, pallet: Pallet) -> None:
        if self.listener is not None:
            self.listener.picked_up(position, pallet)
