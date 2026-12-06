"""The plant's controller and its slots (companion F-20, F-21, F-24; design §6.4).

The plant's slots are area assignment, storage, retrieval, missions A and B, missions C, rest, charging, traffic and
routing (F-20). Rest and charging are the generic protocols of :mod:`simulatte.intralogistics.control`; traffic is
a :class:`~simulatte.intralogistics.traffic.TrafficPolicy` and routing a
:class:`~simulatte.intralogistics.routing.Router`. The protocols of the plant's own slots are given here with the shape
the plant's round asks them by; the view they receive is the plant's read-only view.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol

from simulatte.intralogistics.control import Controller

if TYPE_CHECKING:
    from simulatte.intralogistics.control import Assign, Charging, ReplacePallet, Rest, Revoke, Wait
    from simulatte.intralogistics.pallet import Pallet, Position
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.routing import Router
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.traffic import TrafficPolicy

__all__ = [
    "AreaAssignment",
    "MissionsAB",
    "MissionsC",
    "PlantController",
    "PlantTrigger",
    "Retrieval",
    "Storage",
]


class PlantTrigger(StrEnum):
    """What makes the plant's round run at an instant, besides the generic triggers (F-24). ``ORDER_ISSUED``: an order
    was issued, and ``ORDER_RELEASED``: it became releasable (P-01), each with the order's
    :class:`~simulatte.intralogistics.plant.orders.ShippingOrder` as subject. ``LINE_FREED``: a production line
    completed its batch and is free (P-05), subject the line. ``PALLET_READY``: a pallet was created on a line's stand
    and awaits its pick-up (P-05), subject the pallet."""

    ORDER_ISSUED = "order_issued"
    ORDER_RELEASED = "order_released"
    LINE_FREED = "line_freed"
    PALLET_READY = "pallet_ready"


class AreaAssignment(Protocol):
    """Which issued order gets which free staging area, or to wait (F-24); asked when a trigger of `listens` was
    raised."""

    listens: frozenset[StrEnum]

    def decide(self, view: Any) -> Any: ...


class Storage(Protocol):
    """A helper slot (F-24): the rack slots proposed for a pallet ready on a line, best first."""

    def choose(self, view: Any, pallet: Pallet) -> Sequence[Position]: ...


class Retrieval(Protocol):
    """A helper slot (F-24): the pallets of `sku` proposed for `order`, best first."""

    def choose(self, view: Any, order: ShippingOrder, sku: SKU) -> Sequence[Pallet]: ...


class MissionsAB(Protocol):
    """The missions of fleets A and B, now or queued, their revocation and reassignment (F-24); asked when a trigger of
    `listens` was raised."""

    listens: frozenset[StrEnum]

    def decide(self, view: Any) -> Assign | Revoke | ReplacePallet | Wait | None: ...


class MissionsC(Protocol):
    """The missions of fleet C, now or queued, and their revocation (F-24); asked when a trigger of `listens` was
    raised."""

    listens: frozenset[StrEnum]

    def decide(self, view: Any) -> Assign | Revoke | Wait | None: ...


class PlantController(Controller):
    """The plant's slots (F-20), every one keyword-only and None when not given.

    `rest` and `charging` are the generic controller's; the other slots are kept as attributes of the same names, with
    `traffic` the policy of the plant's traffic controller and `routing` the router of its fleets. `uses_helpers` false
    declares that the controller does not use the storage and retrieval helpers, which are then not required (F-20).
    The plant has no dispatch slot: it does not use transport requests (design §6.4).

    A joint controller subclasses it and overrides :meth:`decide`: it then decides for the five barrier slots (area
    assignment, charging, missions A and B, missions C, rest) itself and still names `traffic` and `routing`.
    """

    def __init__(
        self,
        *,
        area_assignment: AreaAssignment | None = None,
        storage: Storage | None = None,
        retrieval: Retrieval | None = None,
        missions_ab: MissionsAB | None = None,
        missions_c: MissionsC | None = None,
        rest: Rest | None = None,
        charging: Charging | None = None,
        traffic: TrafficPolicy | None = None,
        routing: Router | None = None,
        uses_helpers: bool = True,
    ) -> None:
        super().__init__(charging=charging, rest=rest)
        self.area_assignment = area_assignment
        self.storage = storage
        self.retrieval = retrieval
        self.missions_ab = missions_ab
        self.missions_c = missions_c
        self.traffic = traffic
        self.routing = routing
        self.uses_helpers = uses_helpers

    @property
    def joint(self) -> bool:
        """Whether the controller decides jointly: its class overrides :meth:`decide`."""
        return type(self).decide is not PlantController.decide
