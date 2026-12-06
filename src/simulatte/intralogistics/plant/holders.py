"""The plant's holders: the generic holders with the hooks the plant's fixed rules need.

Each is a private subclass without ``kind=``, so it keeps its parent's entity kind, state schema and layout binding.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from simulatte.intralogistics.rack import Rack
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.stand import Stand

if TYPE_CHECKING:
    from simulatte.intralogistics.pallet import Pallet, Position

__all__ = ["DropOffListener", "LineStand", "PickUpListener", "ShippingArea", "StagingListener", "WarehouseRack"]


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


class DropOffListener(Protocol):
    """What a :class:`WarehouseRack` forwards its drop-offs to: the plant's coordinator."""

    def stored(self, position: Position, pallet: Pallet) -> None: ...


class WarehouseRack(Rack):
    """A rack of the plant's warehouse: the generic :class:`~simulatte.intralogistics.rack.Rack`, whose ``dropped_off``
    hook (the end of the base drop-off, companion K-05) is forwarded to the plant's coordinator, which sets the
    pallet's warehouse entry time there (C-01) and raises ``PALLET_STORED``. Until a coordinator listens
    (``listener``), it does nothing."""

    listener: DropOffListener | None = None

    def dropped_off(self, position: Position, pallet: Pallet) -> None:
        if self.listener is not None:
            self.listener.stored(position, pallet)


class StagingListener(Protocol):
    """What a :class:`ShippingArea` forwards its drop-offs to: the plant's coordinator."""

    def staged(self, position: Position, pallet: Pallet) -> None: ...


class ShippingArea(StagingArea):
    """A staging area of a dock: the generic :class:`~simulatte.intralogistics.staging.StagingArea`, whose
    ``dropped_off`` hook (the end of a B drop-off, companion C-02) is forwarded to the plant's coordinator, which
    records the drop-off in its order's history and opens the order's next column there (A-30, A-31). Until a
    coordinator listens (``listener``), it does nothing."""

    listener: StagingListener | None = None

    def dropped_off(self, position: Position, pallet: Pallet) -> None:
        if self.listener is not None:
            self.listener.staged(position, pallet)
