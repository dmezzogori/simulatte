"""The shipping order: what the plant's slots see of an issued order (companion D-01, D-72; P3-D7, P3-D8)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simulatte.intralogistics.sku import SKU

__all__ = ["ShippingOrder"]


@dataclass(eq=False)
class ShippingOrder:
    """An issued order as the slots see it from its issue time (D-72, P3-D7): its id and sequence, issue, appointment,
    deadline and release (``appointment - k``, D-01), its composition as ``(SKU, quantity)`` pairs in production order
    and its quantity. It has no deviation: :attr:`actual_arrival` is None until the order's truck has arrived. A plain
    object, not an entity (P3-D8); equal only to itself."""

    id: str
    sequence: int
    issue: float
    appointment: float
    deadline: float
    release: float
    composition: tuple[tuple[SKU, int], ...]
    quantity: int
    _actual_arrival: float | None = field(default=None, init=False, repr=False)

    @property
    def actual_arrival(self) -> float | None:
        """When the order's truck arrived, None until it has (D-72)."""
        return self._actual_arrival
