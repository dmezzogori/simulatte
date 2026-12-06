"""The events of the plant layer (companion D-72; P3-D8).

Orders are plain objects, not entities (P3-D8, W44): their events record them and touch no entity state.
"""

from __future__ import annotations

from simulatte.events import DomainEvent, event_type

__all__ = ["OrderIssued"]


@event_type("order.issued")
class OrderIssued(DomainEvent):
    """The plant issued the order `order` (``order-<sequence>``) at its issue time (D-03): its composition as
    ``(SKU id, quantity)`` pairs in production order, its appointment and its deadline. It carries no deviation: slots
    see the truck's actual arrival only when the truck arrives (D-72)."""

    order: str
    sequence: int
    issue: float
    composition: tuple[tuple[str, int], ...]
    appointment: float
    deadline: float
