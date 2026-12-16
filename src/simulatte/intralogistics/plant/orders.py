"""The shipping order: what the plant's slots see of an issued order."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simulatte.intralogistics.dock import Dock, Truck
    from simulatte.intralogistics.pallet import Pallet, Position
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.staging import StagingArea

__all__ = ["ShippingOrder"]


@dataclass(eq=False)
class ShippingOrder:
    """An issued order as the slots see it from its issue time: its id and sequence, issue, appointment,
    deadline and release (``appointment - k``), its composition as ``(SKU, quantity)`` pairs in production order
    and its quantity. It has no deviation: :attr:`actual_arrival` is None until the order's truck has arrived. A plain
    object, not an entity; equal only to itself.

    From its area assignment it holds its staging area, the area's dock, the assignment's sequence number
    over the run and its instant; it keeps them for the rest of the run. Its commitment counts the distinct
    pallets committed to it per SKU, and its history the drop-offs and pick-ups made for it in its area.
    Its truck arrives in the yard at :attr:`actual_arrival`, enters its dock at :attr:`entered_at`, when
    it becomes :attr:`truck`, and leaves at :attr:`loading_end`, when the order is :attr:`completed`. Only the
    plant's coordinator changes them.
    """

    id: str
    sequence: int
    issue: float
    appointment: float
    deadline: float
    release: float
    composition: tuple[tuple[SKU, int], ...]
    quantity: int
    _actual_arrival: float | None = field(default=None, init=False, repr=False)
    _area: StagingArea | None = field(default=None, init=False, repr=False)
    _dock: Dock | None = field(default=None, init=False, repr=False)
    _assignment: int | None = field(default=None, init=False, repr=False)
    _assigned_at: float | None = field(default=None, init=False, repr=False)
    _committed: dict[str, int] = field(default_factory=dict, init=False, repr=False)
    _dropped: dict[str, str] = field(default_factory=dict, init=False, repr=False)  # position id -> pallet id
    _picked: dict[str, str] = field(default_factory=dict, init=False, repr=False)  # position id -> pallet id
    _truck: Truck | None = field(default=None, init=False, repr=False)
    _entered_at: float | None = field(default=None, init=False, repr=False)
    _loading_end: float | None = field(default=None, init=False, repr=False)

    @property
    def actual_arrival(self) -> float | None:
        """When the order's truck arrived in the yard, None until it has."""
        return self._actual_arrival

    # The truck

    @property
    def truck(self) -> Truck | None:
        """The order's truck at its dock, from its admission to its departure; None before and after."""
        return self._truck

    @property
    def entered_at(self) -> float | None:
        """When the order's truck entered its dock from the yard, None before it; kept after the departure."""
        return self._entered_at

    @property
    def loading_end(self) -> float | None:
        """When the order's truck left with its pallets, None before it."""
        return self._loading_end

    @property
    def completed(self) -> bool:
        """Whether the order is complete: its truck left with every pallet of the order."""
        return self._loading_end is not None

    # The assignment

    @property
    def area(self) -> StagingArea | None:
        """The staging area the order was assigned to, None before its assignment; kept once the area is freed."""
        return self._area

    @property
    def dock(self) -> Dock | None:
        """The dock of the order's area, None before its assignment."""
        return self._dock

    @property
    def assignment(self) -> int | None:
        """The sequence number of the order's area assignment over the run, from 1; None before it."""
        return self._assignment

    @property
    def assigned_at(self) -> float | None:
        """The instant of the order's area assignment, None before it."""
        return self._assigned_at

    def _assign(self, area: StagingArea, dock: Dock, sequence: int, at: float) -> None:
        """The coordinator's: the order gets `area`, its `dock`, the assignment `sequence` and its instant `at`. An
        order is assigned once, so its history of drop-offs is empty here: the area's memory of the positions used
        by drop-offs starts empty for each order it is assigned to."""
        self._area, self._dock, self._assignment, self._assigned_at = area, dock, sequence, at

    # Commitment

    def requested(self, sku: SKU) -> int:
        """The pallets of `sku` the order requests (its composition); 0 for a SKU it does not hold."""
        return sum(quantity for item, quantity in self.composition if item.id == sku.id)

    def committed(self, sku: SKU) -> int:
        """The distinct pallets of `sku` committed to the order: one more at each B mission confirmed for it,
        one fewer at each revoked before its start; a replacement swaps one for one, and a delivery never decrements
        it."""
        return self._committed.get(sku.id, 0)

    def residual(self, sku: SKU) -> int:
        """``requested(sku) - committed(sku)``, never negative."""
        return self.requested(sku) - self.committed(sku)

    def _commit(self, sku: SKU, change: int) -> None:
        self._committed[sku.id] = self._committed.get(sku.id, 0) + change

    # Columns

    @property
    def expected(self) -> tuple[Position, ...]:
        """The expected positions of the order in its area: the first ``quantity`` of columns 11, 10, ..., 1
        and, in each column, rows 3, 2, 1 (the area's last column and last row first, ``StagingArea.position`` being
        0-based); empty before the assignment."""
        area = self._area
        if area is None:
            return ()
        cells = [
            area.position(row, column)
            for column in range(area.columns - 1, -1, -1)
            for row in range(area.rows - 1, -1, -1)
        ]
        return tuple(cells[: self.quantity])

    def column(self, position: Position) -> int:
        """The number of the column of `position` in the order's area, from 1 at the warehouse side to 11 at the dock
        side; ``ValueError`` for a
        position that is not of its area."""
        area = self._area
        if area is None:
            raise ValueError(f"{self.id} has no area")
        return area.address(position)[1] + 1

    @property
    def open_column(self) -> int | None:
        """The open column for drop-offs, numbered as :meth:`column` does: the column of the first expected
        position whose drop-off for the order has not happened, by the order's history; the last expected column once
        every drop-off has happened. Reserved positions and pallets on the way do not count, and pallets already picked
        up do. None before the assignment."""
        expected = self.expected
        if not expected:
            return None
        for position in expected:
            if position.id not in self._dropped:
                return self.column(position)
        return self.column(expected[-1])

    def dropped(self, position: Position) -> bool:
        """Whether the drop-off of a pallet of the order at `position` has happened, whatever happened to the
        pallet since."""
        return position.id in self._dropped

    def used(self, position: Position) -> bool:
        """Whether `position` was used by a drop-off of the order and then emptied: it stays unavailable for the
        order's drop-offs and may be crossed again."""
        dropped = self._dropped.get(position.id)
        held = position.pallet
        return dropped is not None and (held is None or held.id != dropped)

    def _drop(self, position: Position, pallet: Pallet) -> None:
        self._dropped[position.id] = pallet.id

    # Pick-ups

    @property
    def pick_column(self) -> int | None:
        """The current column for pick-ups, numbered as :meth:`column` does: the column of the first expected
        position, in the sequence's order (nearest the truck first), whose pick-up for the order has not happened. None
        before the assignment and once every expected pick-up has happened."""
        for position in self.expected:
            if position.id not in self._picked:
                return self.column(position)
        return None

    def picked(self, position: Position) -> bool:
        """Whether the pick-up of the order's pallet at `position` has happened."""
        return position.id in self._picked

    def _pick(self, position: Position, pallet: Pallet) -> None:
        self._picked[position.id] = pallet.id
