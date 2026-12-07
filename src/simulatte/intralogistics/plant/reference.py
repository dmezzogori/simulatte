"""The plant's reference policies (companion §15; plan 4's P4-D11 to P4-D14): area assignment, storage and retrieval.

Each policy is chosen by name (design §6.4, W7); none is selected by default. What every policy here keeps to:

- It reads only the plant view's listed queries and the documented fields of what they return (F-22, W80): no
  attribute whose name starts with ``_`` except its own, no ``env``, no ``coordinator``. An ``ast`` check of the test
  suite holds the module to it.
- A policy that draws (``RandomFreeSlot``, ``RandomNearestSlot``, ``RandomPallet``) draws only from the stream
  ``attach`` gave it (R-02: ``build_plant`` gives ``policy.storage`` or ``policy.retrieval``), and only with
  ``random()``: one draw per question, whatever the number of candidates, by the index rule ``floor(u * n)`` (P-04,
  :func:`~simulatte.intralogistics.plant.draws.index`), made and left unused when there is no candidate. So the draws
  of a run depend on the questions asked, not on the state the candidates come from. Asked before ``attach``, or
  attached a second time, it raises ``RuntimeError`` (P4-D14): one instance serves one plant.
- A helper answers every candidate, best first (F-24), so that a missions slot that passes over the first (a slot in
  an aisle held for its vehicle, W77) takes the next one.
- Distances are lengths over the plant's network (``PlantView.distance``, P4-D11), in metres; nominal times are in
  seconds. Two values within ``1e-9`` of each other are a tie (X-06's geometric tolerance), broken by an index
  (P4-D12): a slot's order in ``free_slots()``, a pallet's creation ordinal (``PlantView.ordinal``), never the text of
  an id.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from simulatte.intralogistics.control import Wait
from simulatte.intralogistics.pallet import Position
from simulatte.intralogistics.plant.control import AREA_ASSIGNMENT_TRIGGERS, AssignArea
from simulatte.intralogistics.plant.draws import index
from simulatte.intralogistics.plant.exact import exact

if TYPE_CHECKING:
    import random
    from collections.abc import Sequence
    from enum import StrEnum

    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.plant.view import PlantView
    from simulatte.intralogistics.sku import SKU

__all__ = [
    "TIE_TOLERANCE",
    "AssignAtRelease",
    "FarthestPallet",
    "FifoPallet",
    "NearestPallet",
    "RandomFreeSlot",
    "RandomNearestSlot",
    "RandomPallet",
]

TIE_TOLERANCE = 1e-9
"""Two distances (metres) or nominal times (seconds) within this of each other are a tie (P4-D11, X-06)."""


def _ranked[T](entries: Sequence[tuple[float, int, T]]) -> list[list[T]]:
    """`entries`, each ``(value, tie index, item)``, in groups of increasing value: a group holds the least value left
    and every value within :data:`TIE_TOLERANCE` of it, its items by tie index (P4-D11, P4-D12)."""
    ordered = sorted(entries, key=lambda entry: (entry[0], entry[1]))
    groups: list[list[T]] = []
    start = 0
    while start < len(ordered):
        least = ordered[start][0]
        end = start + 1
        while end < len(ordered) and ordered[end][0] - least <= TIE_TOLERANCE:
            end += 1
        groups.append([item for _, _, item in sorted(ordered[start:end], key=lambda entry: entry[1])])
        start = end
    return groups


def _loaded_distance(view: PlantView, origin: object, destination: Node | Position) -> float:
    """``view.distance(origin, destination, loaded=True)`` for an `origin` position, left after a pick-up and with the
    destination reached to drop off; ``inf`` for an origin that is not a position (a pallet on board or removed)."""
    if not isinstance(origin, Position):
        return math.inf
    return view.distance(origin, destination, loaded=True)


class _Drawing:
    """A policy that draws from the stream ``attach`` gives it (R-02, P-04, P4-D14)."""

    _label = "a drawing policy"

    def __init__(self) -> None:
        self._rng: random.Random | None = None

    def attach(self, rng: random.Random) -> None:
        """Keep `rng`, the stream ``build_plant`` gives this slot (``policy.<slot>``, R-02). A second call raises
        ``RuntimeError`` and keeps the first stream (P4-D14): one instance serves one plant."""
        if self._rng is not None:
            raise RuntimeError(
                f"{self._label}: already attached to a stream; one instance serves one plant, so give each plant its "
                "own (P4-D14)"
            )
        self._rng = rng

    def _stream(self) -> random.Random:
        rng = self._rng
        if rng is None:
            raise RuntimeError(
                f"{self._label}: asked before attach(rng); build_plant attaches its stream (P4-D14), or call attach"
            )
        return rng

    def _pick(self, rng: random.Random, count: int) -> int | None:
        """The index of the candidate the question's one draw picks among `count` (P-04), or None when there is none:
        the draw is then made and unused."""
        if count == 0:
            rng.random()
            return None
        return index(rng, count)


# --- Area assignment (A-10, A-11) -----------------------------------------------------------------------------------


class AssignAtRelease:
    """Area assignment (§15, A-10, A-11, F-24), no draw: the eligible orders (``view.eligible()``: issued, not
    completed, never assigned) by (appointment, sequence); the first whose release, ``appointment - k`` (P-01), is not
    later than now gets the first free area by (dock, area) (``view.free_areas()``). With a free area and no releasable
    order it answers ``Wait`` until the least release, which is later than now (F-23); with no free area, or no
    eligible order, None. The use of ``k`` belongs to this policy, not to the model (S-34).

    It is asked again when an order is issued, an area is freed, a pallet is stored, and at its timer
    (:data:`~simulatte.intralogistics.plant.control.AREA_ASSIGNMENT_TRIGGERS`). Its answers are legal by construction:
    an eligible order and a free area (A-01, A-11)."""

    listens: frozenset[StrEnum] = AREA_ASSIGNMENT_TRIGGERS

    def decide(self, view: PlantView) -> AssignArea | Wait | None:
        free = view.free_areas()
        if not free:
            return None
        now = view.now
        later: list[float] = []
        for order in sorted(view.eligible(), key=lambda order: (order.appointment, order.sequence)):
            if order.release <= now:
                return AssignArea(order, free[0])
            later.append(order.release)
        return Wait(until=min(later)) if later else None


# --- Storage (F-24, K-06) -------------------------------------------------------------------------------------------


class RandomFreeSlot(_Drawing):
    """Storage (§15, F-24), stream ``policy.storage``: one draw picks a slot of ``view.free_slots()`` (the free,
    unreserved rack slots, K-06, by rack then index) with the index rule (P-04); the answer is that slot, then every
    other free slot in the view's order. ``view.storage`` validates the answer again."""

    _label = "RandomFreeSlot"

    def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]:
        rng = self._stream()
        slots = view.free_slots()
        drawn = self._pick(rng, len(slots))
        if drawn is None:
            return ()
        return (slots[drawn], *slots[:drawn], *slots[drawn + 1 :])


class RandomNearestSlot(_Drawing):
    """Storage (§15, F-24), stream ``policy.storage``: the nominal time of a free slot is
    ``distance(pallet's position, slot, loaded=True) / v_loaded_A + level_height(slot) / v_lift_loaded_A``, in seconds
    (P4-D11), a slot without a route left out. One draw picks a slot among those within ``1e-9`` s of the least, in the
    view's order (P-04); the answer is that slot, then the other slots of that group in the view's order, then every
    other slot by nominal time, ties within ``1e-9`` s by the view's order (P4-D12). A pallet that is not at a position
    (on board, or removed) has no candidate: the answer is (), after the question's draw."""

    _label = "RandomNearestSlot"

    def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]:
        rng = self._stream()
        vehicle = view.config.fleets.A
        # validation requires both speeds of fleet A, the lift speeds whatever the racks' levels (§2.7, X-04)
        v_loaded = float(exact(vehicle.v_loaded))  # ty: ignore[invalid-argument-type]
        v_lift = float(exact(vehicle.v_lift_loaded))  # ty: ignore[invalid-argument-type]
        origin = pallet.holder
        timed: list[tuple[float, int, Position]] = []
        for order, slot in enumerate(view.free_slots()):
            distance = _loaded_distance(view, origin, slot)
            if math.isfinite(distance):
                timed.append((distance / v_loaded + view.level_height(slot) / v_lift, order, slot))
        groups = _ranked(timed)
        first = groups[0] if groups else []
        drawn = self._pick(rng, len(first))
        if drawn is None:
            return ()
        rest = [slot for group in groups[1:] for slot in group]
        return (first[drawn], *first[:drawn], *first[drawn + 1 :], *rest)


# --- Retrieval (F-24, C-03) -----------------------------------------------------------------------------------------


class RandomPallet(_Drawing):
    """Retrieval (§15, F-24), stream ``policy.retrieval``: one draw picks a pallet of ``view.stock(sku)`` (the pallets
    available in the racks, C-03, by rack then slot index) with the index rule (P-04); the answer is that pallet, then
    every other pallet of the stock in the view's order. ``view.retrieval`` validates the answer again (C-05, F-08)."""

    _label = "RandomPallet"

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]:
        rng = self._stream()
        stock = view.stock(sku)
        drawn = self._pick(rng, len(stock))
        if drawn is None:
            return ()
        return (stock[drawn], *stock[:drawn], *stock[drawn + 1 :])


class FifoPallet:
    """Retrieval (§15, F-24), no draw: ``view.stock(sku)`` by (warehouse entry, ordinal): the entry is
    ``view.entered_at(pallet)``, the end of its drop-off into a rack slot (C-01, K-05), and for a pallet that never
    entered a rack slot by a drop-off (one created in a rack: ``entered_at`` None) its creation time; pallets entered at
    one instant by creation ordinal (P4-D12)."""

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]:
        def entry(pallet: Pallet) -> tuple[float, int]:
            entered = view.entered_at(pallet)
            return (float(pallet.created_at) if entered is None else entered, view.ordinal(pallet))

        return tuple(sorted(view.stock(sku), key=entry))


class _ByDistance:
    """Retrieval by the distance from each pallet of the stock to the order's drop position (§15, A-31, P4-D11), in
    the direction `_sign` gives."""

    _sign = 1.0

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]:
        destination = view.drop_position(order)
        if destination is None:
            return ()
        sign = self._sign
        measured: list[tuple[float, int, Pallet]] = []
        for pallet in view.stock(sku):
            distance = _loaded_distance(view, pallet.holder, destination)
            if math.isfinite(distance):
                measured.append((sign * distance, view.ordinal(pallet), pallet))
        return tuple(pallet for group in _ranked(measured) for pallet in group)


class NearestPallet(_ByDistance):
    """Retrieval (§15, F-24), no draw: the destination is ``view.drop_position(order)`` (A-31); ``view.stock(sku)`` by
    increasing ``distance(pallet's position, destination, loaded=True)``, ties within ``1e-9`` m by ordinal (P4-D11,
    P4-D12), a pallet without a route left out; () when the destination is None (the order holds no area, or every
    position its next drop-off may take is reserved)."""


class FarthestPallet(_ByDistance):
    """Retrieval (§15, F-24), no draw: as :class:`NearestPallet`, by decreasing distance, ties within ``1e-9`` m by
    ordinal."""

    _sign = -1.0
