"""The events of the plant layer (companion D-72, P-01 to P-05; P3-D8).

Orders are plain objects, not entities (P3-D8, W44): their events record them and touch no entity state. The four
production events of a line change its recorded state (``state``, ``batch``, ``since``, ``until``, companion P-02).
"""

from __future__ import annotations

from simulatte.events import DomainEvent, event_type

__all__ = [
    "BatchAssigned",
    "BatchCompleted",
    "OrderIssued",
    "OrderReleased",
    "ProductionFinished",
    "ProductionStarted",
]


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


@event_type("order.released")
class OrderReleased(DomainEvent):
    """The order `order` became releasable at `release`, ``appointment - k`` (P-01): its batches may now be assigned
    to lines. At the issue itself when the release is not later than it."""

    order: str
    release: float


@event_type("batch.assigned", touches={"production_line": ("state", "batch", "since", "until")})
class BatchAssigned(DomainEvent):
    """The batch `batch` (``<order id>/<SKU id>``, `quantity` pallets of `sku` for `order`) was assigned to the free
    line `line` (P-03, P-04). The line leaves ``free`` for ``producing``, with no end yet; the ``production.started``
    of its first pallet follows at once."""

    line: str
    batch: str
    order: str
    sku: str
    quantity: int


@event_type("production.started", touches={"production_line": ("state", "since", "until")})
class ProductionStarted(DomainEvent):
    """The line `line` started the pallet `index` (from 0 in the batch) of `batch`; it will be created at `until`
    (P-05)."""

    line: str
    batch: str
    index: int
    until: float


@event_type("production.finished", touches={"production_line": ("state", "batch", "since", "until")})
class ProductionFinished(DomainEvent):
    """The line `line` finished a pallet of `batch`: `pallet` was created on its stand and the line awaits its
    pick-up (P-05)."""

    line: str
    batch: str
    pallet: str


@event_type("batch.completed", touches={"production_line": ("state", "batch", "since", "until")})
class BatchCompleted(DomainEvent):
    """The last pallet of `batch` was picked up from the stand of `line`: the batch is completed and the line is free
    (P-05)."""

    line: str
    batch: str
