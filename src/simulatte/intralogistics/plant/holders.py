"""The plant's holders: the generic holders with the hooks the plant's fixed rules need.

Each is a private subclass without ``kind=``, so it keeps its parent's entity kind, state schema and layout binding.
Its listener, set by the plant, is private (W80): a slot that reads a rack, an area or a stand does not reach the
plant's coordinator or production through it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from simulatte.intralogistics.dock import Truck
from simulatte.intralogistics.plant.network import AISLE_ZONE_PREFIX
from simulatte.intralogistics.rack import Rack
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.stand import Stand

if TYPE_CHECKING:
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.pallet import Pallet, Position

__all__ = [
    "DropOffListener",
    "LineStand",
    "LoadingListener",
    "OrderTruck",
    "PickUpListener",
    "ShippingArea",
    "StagingListener",
    "WarehouseRack",
]


class PickUpListener(Protocol):
    """What a :class:`LineStand` forwards its pick-ups to: the plant's production."""

    def picked_up(self, position: Position, pallet: Pallet) -> None: ...


class LineStand(Stand):
    """The stand of a production line: the generic :class:`~simulatte.intralogistics.stand.Stand`, whose ``picked_up``
    hook (the end of the base pick-up, companion C-02) is forwarded to the plant's production, which starts the line's
    next pallet or completes its batch there (P-05). Until a production listens (private, W80), it does nothing."""

    _listener: PickUpListener | None = None

    def picked_up(self, position: Position, pallet: Pallet) -> None:
        if self._listener is not None:
            self._listener.picked_up(position, pallet)


class DropOffListener(Protocol):
    """What a :class:`WarehouseRack` forwards its drop-offs to: the plant's coordinator."""

    def stored(self, position: Position, pallet: Pallet) -> None: ...


class WarehouseRack(Rack):
    """A rack of the plant's warehouse: the generic :class:`~simulatte.intralogistics.rack.Rack`, whose ``dropped_off``
    hook (the end of the base drop-off, companion K-05) is forwarded to the plant's coordinator, which sets the
    pallet's warehouse entry time there (C-01) and raises ``PALLET_STORED``. Until a coordinator listens
    (private, W80), it does nothing. Its service nodes are every node of its aisle's zone (W72 with W56, companion
    G-36): the verticals and, in a longitudinal warehouse, the aisle's accesses ``W<k>:in`` and ``W<k>:out``, so that
    no vehicle rests in the aisle and holds it."""

    _listener: DropOffListener | None = None

    def dropped_off(self, position: Position, pallet: Pallet) -> None:
        if self._listener is not None:
            self._listener.stored(position, pallet)

    def service_nodes(self) -> frozenset[Node]:
        """The aisle nodes and the nodes of every aisle zone (``aisle:W<k>``) of the prepared network that has one of
        them among its members."""
        aisle = super().service_nodes()
        nodes = set(aisle)
        for zone in self.env.layout.prepare().network.zones:
            members = [member for member in zone.members if not isinstance(member, tuple)]
            if zone.id.startswith(AISLE_ZONE_PREFIX) and not aisle.isdisjoint(members):
                nodes.update(members)
        return frozenset(nodes)


class StagingListener(Protocol):
    """What a :class:`ShippingArea` forwards its drop-offs and pick-ups to: the plant's coordinator."""

    def staged(self, position: Position, pallet: Pallet) -> None: ...

    def unstaged(self, position: Position, pallet: Pallet) -> None: ...


class ShippingArea(StagingArea):
    """A staging area of a dock: the generic :class:`~simulatte.intralogistics.staging.StagingArea`, whose
    ``dropped_off`` hook (the end of a B drop-off, companion C-02) and ``picked_up`` hook (the end of a C pick-up) are
    forwarded to the plant's coordinator. At a drop-off it records the drop-off in its order's history and opens the
    order's next column (A-30, A-31); at a pick-up it records the pick-up, completes the order's pick column and frees
    the area after the order's last pick-up (A-33, A-13). Until a coordinator listens (private, W80), it does
    nothing."""

    _listener: StagingListener | None = None

    def dropped_off(self, position: Position, pallet: Pallet) -> None:
        if self._listener is not None:
            self._listener.staged(position, pallet)

    def picked_up(self, position: Position, pallet: Pallet) -> None:
        if self._listener is not None:
            self._listener.unstaged(position, pallet)


class LoadingListener(Protocol):
    """What an :class:`OrderTruck` forwards its drop-offs to: the plant's coordinator."""

    def truck_loaded(self, truck: Truck, position: Position, pallet: Pallet) -> None: ...


class OrderTruck(Truck):
    """The truck of an order at its dock: the generic :class:`~simulatte.intralogistics.dock.Truck`, made by the
    plant's coordinator at the order's admission with the coordinator as its `listener` (private, W80). Its
    ``dropped_off`` hook (the end of the base drop-off, just after its ``pallet.moved``, T-06) is forwarded to the
    coordinator, which counts the pallet among the order's pallets loaded (``order.loaded``, W100)."""

    def __init__(self, *, listener: LoadingListener, **kwargs: Any) -> None:
        self._listener = listener
        super().__init__(**kwargs)

    def dropped_off(self, position: Position, pallet: Pallet) -> None:
        self._listener.truck_loaded(self, position, pallet)
