"""The events of the plant layer (companion D-72, P-01 to P-05, A-11, A-13, A-31, A-33, C-04, C-05, T-01, T-03, T-07,
F-03, E-08; P3-D8, W100).

Orders are plain objects, not entities (P3-D8, W44). Since W100 the plant's coordinator (entity kind
``plant_coordinator``) records the open orders and the yard, and the events that change them touch its state: the
issue, release, area assignment and completion of an order, the freeing of its area, a pallet dropped off for it in
its area (``order.staged``) or loaded on its truck (``order.loaded``), and its truck's yard arrival and admission.
Each puts the order's whole record (``orders``), changes the yard (``yard``) or, at the completion, deletes the record
and counts the order (``completed``, ``completed_late``). The four production events of a line change its
recorded state (``state``, ``batch``, ``since``, ``until``, companion P-02). The opening and completion of an order's
columns, the commitment of pallets and the dedication of a C vehicle to a truck (F-03) touch no entity state. The
truck is a generic entity, whose creation and departure plan 2 records (``truck.arrived``, ``truck.departed``).
"""

from __future__ import annotations

from simulatte.events import DomainEvent, event_type

__all__ = [
    "AreaFreed",
    "BatchAssigned",
    "BatchCompleted",
    "ColumnDone",
    "ColumnOpened",
    "CommitmentMade",
    "CommitmentReleased",
    "DedicationEnded",
    "DedicationStarted",
    "OrderAssigned",
    "OrderCompleted",
    "OrderIssued",
    "OrderLoaded",
    "OrderReleased",
    "OrderStaged",
    "ProductionFinished",
    "ProductionStarted",
    "TruckAdmitted",
    "TruckYardArrived",
]


PLANT_COORDINATOR = "plant_coordinator"
"""The entity kind of the plant's coordinator (W100)."""

_ORDERS = {PLANT_COORDINATOR: ("orders",)}
_YARD = {PLANT_COORDINATOR: ("orders", "yard")}


@event_type("order.issued", touches=_ORDERS)
class OrderIssued(DomainEvent):
    """The plant issued the order `order` (``order-<sequence>``) at its issue time (D-03): its composition as
    ``(SKU id, quantity)`` pairs in production order, its appointment and its deadline. It carries no deviation: slots
    see the truck's actual arrival only when the truck arrives (D-72). The deltas put the order's record, state
    ``issued``, in the coordinator's ``orders`` (W100)."""

    order: str
    sequence: int
    issue: float
    composition: tuple[tuple[str, int], ...]
    appointment: float
    deadline: float


@event_type("order.released", touches=_ORDERS)
class OrderReleased(DomainEvent):
    """The order `order` became releasable at `release`, ``appointment - k`` (P-01): its batches may now be assigned
    to lines. At the issue itself when the release is not later than it. The deltas put the order's record with state
    ``released`` when it is ``issued``, and are empty when the order is further on (assigned before its release)."""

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


@event_type("order.assigned", touches=_ORDERS)
class OrderAssigned(DomainEvent):
    """The order `order` was assigned to the staging area `area` of the dock `dock` (A-10 to A-12), with the
    assignment's sequence number `sequence` over the run, from 1 (A-11). Its column 11 is open from now (A-31). The
    deltas put the order's record with its area and dock, and state ``assigned`` unless its truck has arrived."""

    order: str
    area: str
    dock: str
    sequence: int


@event_type("column.opened")
class ColumnOpened(DomainEvent):
    """The column `column` (the companion's number, 11 to 1) of the area `area` opened for the drop-offs of the order
    `order`: every expected drop-off of the previous column has happened (A-31). Column 11, open from the assignment,
    has no such event."""

    order: str
    area: str
    column: int


@event_type("commitment.made")
class CommitmentMade(DomainEvent):
    """The pallet `pallet` was committed to the order `order` by its B mission `mission`, at its confirmation or by a
    replacement (C-04, C-05)."""

    order: str
    pallet: str
    mission: str


@event_type("commitment.released")
class CommitmentReleased(DomainEvent):
    """The commitment of the pallet `pallet` to the order `order` was released: its B mission `mission` was revoked
    before its start (`reason` ``"revoked"``), or given another pallet (``"replaced"``, followed by the
    ``commitment.made`` of the new pallet) (C-05)."""

    order: str
    pallet: str
    mission: str
    reason: str


@event_type("truck.yard_arrived", touches=_YARD)
class TruckYardArrived(DomainEvent):
    """The truck of the order `order` arrived in the yard at the order's actual arrival (T-01): a queue outside the
    network, with no geometry. `dock` is the dock of the order's area, None while the order has no area. The truck is
    not an entity until it is admitted. The deltas insert ``{"order", "arrival"}`` in the coordinator's ``yard`` at
    its place by arrival, then order sequence, and put the order's record with ``truck_arrival`` and state ``in_yard``
    unless its truck is at its dock."""

    order: str
    dock: str | None


@event_type("truck.admitted", touches=_YARD)
class TruckAdmitted(DomainEvent):
    """The truck of the order `order` entered the dock `dock` from the yard (T-03) as the truck entity `truck`
    (``truck-order-<sequence>``), whose ``entity.created`` and ``truck.arrived`` come just before. The deltas remove
    the truck from the coordinator's ``yard`` and put the order's record with ``truck`` and state ``at_dock``; at the
    truck's ``entity.created`` and ``truck.arrived`` the recorded state still shows the order in ``yard``."""

    order: str
    dock: str
    truck: str


@event_type("column.done")
class ColumnDone(DomainEvent):
    """Every expected pick-up of the column `column` (the companion's number) of the order `order` in the area `area`
    has happened (A-33): the order's pick column moves to the next column of its sequence."""

    order: str
    area: str
    column: int


@event_type("area.freed", touches=_ORDERS)
class AreaFreed(DomainEvent):
    """The last C pick-up of the order `order` happened: the area `area` is free for another order (A-13). The order
    keeps its area id, sequence number and dock link. The deltas put the order's record with ``area_freed`` true."""

    area: str
    order: str


@event_type("order.completed", touches={PLANT_COORDINATOR: ("orders", "completed", "completed_late")})
class OrderCompleted(DomainEvent):
    """The order `order` is complete (T-07): its truck `truck` left the dock with every pallet of the order, at
    `loading_end`, the instant of its departure. The deltas delete the order's record from the coordinator's
    ``orders`` and set ``completed`` and ``completed_late`` (late: `loading_end` after the deadline)."""

    order: str
    loading_end: float
    truck: str


@event_type("order.staged", touches=_ORDERS)
class OrderStaged(DomainEvent):
    """A pallet committed to the order `order` was dropped off for it in its area `area`, at the position `position`
    (A-30): emitted just after the ``pallet.moved`` of the drop-off, before a ``column.opened`` it causes. The deltas
    put the order's record with ``staged`` one higher (W100)."""

    order: str
    area: str
    position: str
    pallet: str


@event_type("order.loaded", touches=_ORDERS)
class OrderLoaded(DomainEvent):
    """The pallet `pallet` was dropped off in the truck `truck` of the order `order`, at the position `position`
    (T-06): emitted just after the ``pallet.moved`` of the drop-off. The deltas put the order's record with ``loaded``
    one higher (W100)."""

    order: str
    truck: str
    position: str
    pallet: str


@event_type("dedication.started")
class DedicationStarted(DomainEvent):
    """Under dedicated management of fleet C (F-03), the C vehicle `agv` serves only the truck `truck` from now: its
    first C mission for that truck was confirmed. No other C vehicle serves the truck until the dedication ends."""

    agv: str
    truck: str


@event_type("dedication.ended")
class DedicationEnded(DomainEvent):
    """The dedication of the C vehicle `agv` to the truck `truck` ended (F-03, E-08): the truck left the dock
    (`reason` ``"departed"``) or the vehicle was sent to charge (``"charging"``). The vehicle does not regain it by
    itself."""

    agv: str
    truck: str
    reason: str
