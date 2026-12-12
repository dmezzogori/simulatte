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

The mission policies (``OldestRequestNearestVehicle``, ``ByAssignmentNearestVehicle``) keep no memory between
questions: what they decide is read from the view at each question. :data:`REFERENCE_POLICIES` names every reference
policy of every slot, :func:`policy` builds one by name and :func:`plant_controller` a controller from names and
objects.
"""

from __future__ import annotations

import math
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from simulatte.intralogistics.control import Assign, Charge, Wait
from simulatte.intralogistics.pallet import Position
from simulatte.intralogistics.plant.control import (
    AREA_ASSIGNMENT_TRIGGERS,
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    AssignArea,
    PlantController,
)
from simulatte.intralogistics.plant.draws import index
from simulatte.intralogistics.plant.exact import exact
from simulatte.intralogistics.policies import EnergyAware, NearestParking, ThresholdThenFull
from simulatte.intralogistics.routing import CongestionAwareRouter, FastestRouter, ShortestDistanceRouter
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly

if TYPE_CHECKING:
    import random
    from collections.abc import Mapping, Sequence
    from enum import StrEnum

    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.plant.view import PlantView
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.staging import StagingArea
    from simulatte.intralogistics.view import View

__all__ = [
    "REFERENCE_POLICIES",
    "TIE_TOLERANCE",
    "AssignAtRelease",
    "AssignAtRetrievalStart",
    "ByAssignmentNearestVehicle",
    "FarthestPallet",
    "FifoPallet",
    "NearestPallet",
    "OldestRequestNearestVehicle",
    "RandomFreeSlot",
    "RandomNearestSlot",
    "RandomPallet",
    "plant_controller",
    "policy",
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


def _non_negative(name: str, kind: str, value: object) -> float:
    """`value` as a float: an ``int``, ``float``, ``Decimal`` or ``Fraction`` (``TypeError`` otherwise, and for a
    ``bool``), finite as a float and at least 0 (``ValueError`` otherwise)."""
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal | Fraction):
        raise TypeError(
            f"AssignAtRetrievalStart: {name} must be {kind} (int, float, Decimal or Fraction), not {value!r}"
        )
    try:
        found = float(value)
    except OverflowError:  # an int or Fraction beyond the floats: not finite as a float
        found = math.inf
    if not math.isfinite(found) or found < 0:
        raise ValueError(f"AssignAtRetrievalStart: {name} must be finite and at least 0, not {value!r}")
    return found


class AssignAtRetrievalStart:
    """Area assignment (§15, W96, W103, A-10, A-11, F-24), no draw: as :class:`AssignAtRelease`, with each order's
    release replaced by the instant at which its retrieval must start, with a margin, so that its pallets wait in the
    rack until then.

    For an eligible order ``o`` (``view.eligible()``) of ``q = o.quantity`` pallets::

        start(o)  = max(o.release, o.appointment - (T_B(q) + margin_factor * T_B(q) + margin))
        T_B(q)    = rounds(q) * t_B
        rounds(q) = sum over the columns j = 1 .. ceil(q / 3) of ceil(min(3, q - 3 * (j - 1)) / N_B)
        t_B       = d_empty / v_unloaded_B + d_load / v_loaded_B + t_pickup_base_B
                    + h_max / v_lift_unloaded_B + h_max / v_descent_loaded_B + t_dropoff_base_B

    ``d_load`` is the largest ``view.distance(s, p, loaded=True)`` over every rack slot ``s`` (the ``positions`` of
    ``view.racks()``) and every staging position ``p`` (those of ``view.areas()``), ``d_empty`` the largest
    ``view.distance(p, s, loaded=False)`` over the same pairs, a pair without a route left out, and ``h_max`` the
    largest ``view.level_height(s)``; ``N_B`` and fleet B's parameters are read from ``view.config.fleets`` with
    ``float(exact(...))``. ``rounds(q)`` is S-30's count of B missions made one after another and ``t_B`` S-23's B
    mission time with each term at its largest. Each line is evaluated as written, in binary floats; every comparison
    is exact.

    At a question: with no free area, None; otherwise the first eligible order by (appointment, sequence) whose start
    is not later than now gets a free area of the dock with the least committed work (W111): of ``view.free_areas()``,
    by (dock, area), the first whose dock (``view.dock_of(area)``) has the fewest orders of ``view.orders()`` (issued,
    not departed) assigned to it, the orders whose truck waits in the yard for it among them; otherwise, with eligible
    orders, ``Wait`` until the least start, which is later than now (F-23); with none, None. The start is never before
    the release, so no order is assigned before ``AssignAtRelease`` could assign it. The estimate aims at having the
    order staged by its appointment and does not guarantee it, nor punctuality (companion §15).

    `margin_factor` is dimensionless, 1.0 by default, the reference set's (W103, W111, companion §15): the order's
    margin is ``margin_factor * T_B(q)``, a multiple of its own nominal retrieval time. `margin` is an absolute term in
    seconds added to it, 0 by default. Both are keyword-only. Each is an ``int``, ``float``, ``Decimal`` or
    ``Fraction``, finite and at least 0: a ``bool`` or a value of another type raises ``TypeError``; a negative one, or
    one that is not finite as a float (an infinity, a NaN, an ``int`` or ``Fraction`` beyond the largest float),
    ``ValueError``.

    The network and the racks do not change during a run (W16), so ``N_B``, ``t_B`` and the distances behind it are
    computed at the first question a plant asks and kept, in a dict keyed by that plant's view (its coordinator's one
    ``PlantView``, compared by identity): one instance may serve several plants, and keeps a reference to each plant's
    view for its own life. Each maximum leaves out the pairs without a route; a maximum that leaves out every pair has
    no value and raises ``ValueError`` at the question (not in a plant built by ``build_plant``, whose networks join
    every slot to every staging position). It is asked again when an order is issued, an area is freed, a pallet is
    stored, and at its timer (:data:`~simulatte.intralogistics.plant.control.AREA_ASSIGNMENT_TRIGGERS`); its answers
    are legal by construction, as :class:`AssignAtRelease`'s are."""

    listens: frozenset[StrEnum] = AREA_ASSIGNMENT_TRIGGERS

    def __init__(
        self, *, margin_factor: float | Decimal | Fraction = 1.0, margin: float | Decimal | Fraction = 0
    ) -> None:
        self.margin_factor = _non_negative("margin_factor", "a real number", margin_factor)
        self.margin = _non_negative("margin", "a real number of seconds", margin)
        self._kept: dict[PlantView, tuple[int, float]] = {}

    def decide(self, view: PlantView) -> AssignArea | Wait | None:
        free = view.free_areas()
        if not free:
            return None
        now = view.now
        later: list[float] = []
        for order in sorted(view.eligible(), key=lambda order: (order.appointment, order.sequence)):
            start = self.start(view, order)
            if start <= now:
                return AssignArea(order, self.area(view, free))
            later.append(start)
        return Wait(until=min(later)) if later else None

    @staticmethod
    def area(view: PlantView, free: tuple[StagingArea, ...]) -> StagingArea:
        """Of the free areas `free` (by dock, then area), the first whose dock has the least committed work: the fewest
        orders of ``view.orders()`` (issued, not departed) assigned to it (W111)."""
        committed = Counter(order.dock for order in view.orders() if order.dock is not None)
        return min(free, key=lambda area: committed[view.dock_of(area)])

    def start(self, view: PlantView, order: ShippingOrder) -> float:
        """``start(o)`` of `order` in the plant of `view`:
        ``max(release, appointment - (T_B(q) + margin_factor * T_B(q) + margin))``."""
        n_b, t_b = self._terms(view)
        rounds = 0
        for column in range(-(-order.quantity // 3)):
            rows = min(3, order.quantity - 3 * column)
            rounds += -(-rows // n_b)
        t_b_q = rounds * t_b
        return max(order.release, order.appointment - (t_b_q + self.margin_factor * t_b_q + self.margin))

    def _terms(self, view: PlantView) -> tuple[int, float]:
        """``N_B`` and ``t_B`` of the plant of `view`, computed at its first question and kept."""
        kept = self._kept.get(view)
        if kept is None:
            kept = self._kept[view] = self._measure(view)
        return kept

    @staticmethod
    def _measure(view: PlantView) -> tuple[int, float]:
        fleets = view.config.fleets
        n_b = fleets.N_B
        if n_b is None:
            raise ValueError("AssignAtRetrievalStart: the configuration has no N_B")
        b = fleets.B
        # validation requires these speeds and base times of fleet B (§2.7, X-04)
        v_unloaded = float(exact(b.v_unloaded))  # ty: ignore[invalid-argument-type]
        v_loaded = float(exact(b.v_loaded))  # ty: ignore[invalid-argument-type]
        t_pickup = float(exact(b.t_pickup_base))  # ty: ignore[invalid-argument-type]
        v_lift = float(exact(b.v_lift_unloaded))  # ty: ignore[invalid-argument-type]
        v_descent = float(exact(b.v_descent_loaded))  # ty: ignore[invalid-argument-type]
        t_dropoff = float(exact(b.t_dropoff_base))  # ty: ignore[invalid-argument-type]
        slots = [slot for rack in view.racks() for slot in rack.positions]
        places = [position for area in view.areas() for position in area.positions]
        loaded = [view.distance(slot, place, loaded=True) for slot in slots for place in places]
        empty = [view.distance(place, slot, loaded=False) for slot in slots for place in places]
        d_load = max((d for d in loaded if math.isfinite(d)), default=None)
        d_empty = max((d for d in empty if math.isfinite(d)), default=None)
        if d_load is None or d_empty is None:
            raise ValueError(
                "AssignAtRetrievalStart: no route between a rack slot and a staging position, so the B mission's "
                "longest routes have no value"
            )
        h_max = max(view.level_height(slot) for slot in slots)
        t_b = d_empty / v_unloaded + d_load / v_loaded + t_pickup + h_max / v_lift + h_max / v_descent + t_dropoff
        return int(n_b), t_b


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


# --- Missions (§15, F-08 to F-16, F-34, W77, W78, W83, W86, W88) ----------------------------------------------------


def _nearest(view: PlantView, vehicles: Sequence[AGV], origin: Position) -> AGV | None:
    """The vehicle of `vehicles` nearest to `origin` (§15, P4-D11, P4-D12): the least ``route_length`` from where a
    mission that picks up at `origin` would start (``start_node(agv, pick_up=origin)``, W69), ties within ``1e-9`` m
    by the order of `vehicles` (the fleet's order). A vehicle at infinite distance is not a candidate; None when none
    is."""
    measured: list[tuple[float, int, AGV]] = []
    for order, agv in enumerate(vehicles):
        distance = view.route_length(agv, view.start_node(agv, pick_up=origin), origin, loaded=False)
        if math.isfinite(distance):
            measured.append((distance, order, agv))
    groups = _ranked(measured)
    return groups[0][0] if groups else None


class _Holds:
    """The aisles (W77) and rows (F-34, W83) held for each vehicle, read from the view once per question."""

    def __init__(self, view: PlantView) -> None:
        self._view = view
        self._aisles: dict[int, frozenset[str]] = {}
        self._rows: dict[int, frozenset[str]] = {}

    def aisles(self, agv: AGV) -> frozenset[str]:
        found = self._aisles.get(id(agv))
        if found is None:
            found = self._aisles[id(agv)] = self._view.held_aisles(agv)
        return found

    def rows(self, agv: AGV) -> frozenset[str]:
        found = self._rows.get(id(agv))
        if found is None:
            found = self._rows[id(agv)] = self._view.held_rows(agv)
        return found


_Request = tuple[
    tuple[float, int, int] | tuple[float, int, int, int], "Pallet | None", "ShippingOrder | None", "SKU | None"
]


def _requests(view: PlantView) -> list[_Request]:
    """The open A and B requests of P4-D18 in one queue, by key (W78, W86): an A request is a pallet of
    ``ready_pallets()`` whose position carries no exit reservation, key ``(ready_at(pallet), 1, ordinal(pallet))``; a B
    request is an assigned order of ``orders()`` and a SKU of its composition with a positive residual, key
    ``(assigned_at, 0, sequence, position in the composition)`` (the SKUs of a composition are distinct, D-02). At
    equal opening times B comes first."""
    found: list[_Request] = []
    for pallet in view.ready_pallets():
        origin = pallet.holder
        if isinstance(origin, Position) and origin.exit_reserved_by is None:
            found.append(((view.ready_at(pallet), 1, view.ordinal(pallet)), pallet, None, None))
    for order in view.orders():
        opened = order.assigned_at
        if order.assignment is None or opened is None:
            continue
        for position, (sku, _) in enumerate(order.composition):
            if order.residual(sku) > 0:
                found.append(((opened, 0, order.sequence, position), None, order, sku))
    found.sort(key=lambda request: request[0])
    return found


class OldestRequestNearestVehicle:
    """Missions A and B (§15, F-08 to F-11, F-14, F-15, F-24), no draw, one ``Assign`` per answer with no ``after``
    (it queues nothing), else None.

    The open requests form one queue, built afresh at each question by the key of P4-D18 (W78, W86): opening time
    (``view.ready_at(pallet)`` for A, ``order.assigned_at`` for B); at a tie B before A; then ``view.ordinal(pallet)``
    for A and ``(order.sequence, position in the composition)`` for B. The first request that can be served is served:

    - an A request (a ready pallet whose position carries no exit reservation): the fleet ``view.fleet_of("A")``; with
      no free vehicle (``view.free_vehicles``, §15) the next request; otherwise the nearest free vehicle to the pallet
      (least ``route_length`` from ``start_node(agv, pick_up=position)``, W69; ties within ``1e-9`` m by fleet index,
      P4-D11, P4-D12; a vehicle at infinite distance is no candidate), then the first slot of ``view.storage(pallet)``
      whose aisle (``view.aisle_of``) is neither in ``view.held_aisles(agv)`` (W77) nor reserved (W88); with none, the
      request is passed over;
    - a B request (an assigned order and a SKU of its composition with a positive residual): the fleet
      ``view.fleet_of("B")`` and the destination ``view.drop_position(order)`` (A-31); with no free vehicle, or no
      destination, the next request; when the destination's row (``view.row_of``) is in ``view.held_rows(v)`` for every
      free vehicle ``v``, the request is passed over without asking retrieval (F-34, W83); otherwise, for each pallet of
      ``view.retrieval(order, sku)`` in its order, the nearest free vehicle to it, and the pallet is taken when its
      aisle is neither held for that vehicle nor reserved and the destination's row is not held for it; with no pallet
      taken, the request is passed over.

    W88: within one question, a request passed over because of the aisle rule reserves the aisles that blocked it (the
    aisle of each candidate, a storage slot or a retrieval pallet, held for its vehicle or already reserved) against
    every younger request of either kind: no slot and no pallet there is given to them. A request offered no candidate
    (no free vehicle, no stock, no free slot, no destination, its row held for every free vehicle) reserves nothing.
    Nothing is kept from one question to the next: a request passed over keeps its place because its key does not
    change. :meth:`reserve` is the one step of the reservation, so that a subclass may turn it off.

    Under shared management A and B requests draw on the one AB fleet, so a request passed over for a row or an aisle
    lets a later request of either kind go to another AB vehicle. A storage or retrieval helper is asked only for a
    request with a free vehicle, once per request and question.

    It listens to :data:`~simulatte.intralogistics.plant.control.MISSIONS_AB_TRIGGERS`: every change that can make a
    request servable raises one of them (a pallet ready, a slot freed, a pallet stored, an area assigned or a column
    opened, a vehicle idle, returned or revoked, a charged vehicle leaving its station, ``PLACE_FREED``, P4-D8; a held
    row freed: ``MISSION_REVOKED``, ``VEHICLE_IDLE`` or ``ROW_LEFT``; a held aisle freed: the same or ``AISLE_LEFT``).
    Its answers are legal by construction (F-08, C-03 to C-05, A-31, K-06, F-15)."""

    listens: frozenset[StrEnum] = MISSIONS_AB_TRIGGERS

    def decide(self, view: PlantView) -> Assign | None:
        holds = _Holds(view)
        reserved: set[str] = set()
        for _, pallet, order, sku in _requests(view):
            if pallet is not None:
                answer, blocking = self._store(view, holds, pallet, reserved)
            else:
                assert order is not None and sku is not None
                answer, blocking = self._retrieve(view, holds, order, sku, reserved)
            if answer is not None:
                return answer
            reserved.update(self.reserve(blocking))
        return None

    def reserve(self, aisles: frozenset[str]) -> frozenset[str]:
        """The aisles that a request passed over for the aisle rule reserves against every younger request of the
        question (W88): `aisles`, those that blocked it. A subclass that answers an empty set serves the queue as
        P4-D18 first worded it, the first request that can be served."""
        return aisles

    def _store(
        self, view: PlantView, holds: _Holds, pallet: Pallet, reserved: set[str]
    ) -> tuple[Assign | None, frozenset[str]]:
        origin = cast("Position", pallet.holder)  # a ready pallet stands on its line's stand (P-05)
        agv = _nearest(view, view.free_vehicles(view.fleet_of("A")), origin)
        if agv is None:
            return None, frozenset()
        held = holds.aisles(agv)
        blocking: set[str] = set()
        for slot in view.storage(pallet):
            aisle = view.aisle_of(slot)
            if aisle is not None and (aisle in held or aisle in reserved):
                blocking.add(aisle)
                continue
            return Assign(pallet, slot, agv), frozenset()
        return None, frozenset(blocking)

    def _retrieve(
        self, view: PlantView, holds: _Holds, order: ShippingOrder, sku: SKU, reserved: set[str]
    ) -> tuple[Assign | None, frozenset[str]]:
        vehicles = view.free_vehicles(view.fleet_of("B"))
        if not vehicles:
            return None, frozenset()
        destination = view.drop_position(order)
        if destination is None:
            return None, frozenset()
        row = view.row_of(destination)
        if all(row in holds.rows(agv) for agv in vehicles):  # F-34: retrieval is not asked
            return None, frozenset()
        blocking: set[str] = set()
        for pallet in view.retrieval(order, sku):
            origin = cast("Position", pallet.holder)  # the view validates a pallet available in a rack slot (C-03)
            aisle = view.aisle_of(origin)
            if aisle is not None and aisle in reserved:  # blocked whatever the vehicle (W88)
                continue
            agv = _nearest(view, vehicles, origin)
            if agv is None:
                continue
            if aisle is not None and aisle in holds.aisles(agv):
                blocking.add(aisle)
                continue
            if row in holds.rows(agv):
                continue
            return Assign(pallet, destination, agv), frozenset()
        return None, frozenset(blocking)


class ByAssignmentNearestVehicle:
    """Missions C (§15, F-03, F-08, F-24, A-33, T-04, F-34), no draw, one ``Assign`` per answer with no ``after``, else
    None.

    The orders whose truck is at its dock, by assignment sequence (``order.assignment``); for each with a
    ``view.truck_position(order)`` (T-04), each pallet of ``view.pick_pallets(order)`` (its pick column, by decreasing
    row, A-33) in its order, with the nearest free C vehicle (as for A and B: ``route_length`` from ``start_node``,
    ties by fleet index) among those the dedication allows (F-03: under dedicated management the truck's dedicated
    vehicle when it has one, otherwise a vehicle dedicated to no truck). A pallet whose row is held for that vehicle
    (``view.row_of(position) in view.held_rows(agv)``, F-34, W83) is skipped for the next pallet, and an order with no
    pallet that can be given for the next order; the first pallet that can be given is given, ``Assign(pallet,
    truck_position, agv)``. A C mission holds its row until it concludes at the truck (P4-D16).

    It listens to :data:`~simulatte.intralogistics.plant.control.MISSIONS_C_TRIGGERS`: a truck admitted, a pallet
    staged, a column done, a dedication ended, a vehicle idle, returned or revoked, a charged vehicle leaving its
    station (``PLACE_FREED``, P4-D8), and a held row freed (``MISSION_REVOKED``, ``VEHICLE_IDLE`` at the conclusion of
    a C mission, ``ROW_LEFT`` for a B vehicle leaving the row)."""

    listens: frozenset[StrEnum] = MISSIONS_C_TRIGGERS

    def decide(self, view: PlantView) -> Assign | None:
        vehicles = view.free_vehicles(view.fleet_of("C"))
        if not vehicles:
            return None
        holds = _Holds(view)
        docked = sorted((order for order in view.orders() if order.truck is not None), key=_assignment)
        for order in docked:
            destination, truck = view.truck_position(order), order.truck
            if destination is None or truck is None:
                continue
            holder = view.dedicated_to(truck)
            allowed = tuple(
                agv for agv in vehicles if agv is holder or (holder is None and view.dedication(agv) is None)
            )
            if not allowed:
                continue
            for pallet in view.pick_pallets(order):
                origin = cast("Position", pallet.holder)  # a pick pallet stands in its staging position (A-33)
                agv = _nearest(view, allowed, origin)
                if agv is None or view.row_of(origin) in holds.rows(agv):
                    continue
                return Assign(pallet, destination, agv)
        return None


def _assignment(order: ShippingOrder) -> int:
    assignment = order.assignment
    return 0 if assignment is None else assignment


class _NamedEnergyAware(EnergyAware):
    """``EnergyAware`` as :func:`policy` builds it by its name with no `reserve` (W97): ``build_plant`` sets its
    :attr:`reserve` from the plant before the run, and it then decides as ``EnergyAware(reserve=...)`` with that value.

    A mission that a missions slot gives to a vehicle on a rest or make-way move starts where the move ends with no
    ``VEHICLE_READY`` (F-14), so the ready rule does not see it: the reserve covers it. ``build_plant`` derives it as
    the energy of ``4 * (D + 2 * W) + truck_bed_length`` metres over ``E_max``: four travels between two decision
    points (the rest of a rest or make-way move, a mission's unloaded and loaded travels, the way from its destination
    to a station), each at most a way out of a row, a route outside the rows and a way into a row (W the longest way
    between a row's junction and its farthest position, D the longest of the shortest routes outside the rows, over the
    network without the rows' nodes), and the travel inside a truck. Asked before ``build_plant`` set the reserve, or
    given to a second plant, it raises ``RuntimeError``: one instance serves one plant."""

    def __init__(self, until: float = 1.0) -> None:
        super().__init__(reserve=0.0, until=until)
        self._derived = False

    def _check_unset(self) -> None:
        """Raise ``RuntimeError`` when a plant has set the reserve already (W97): one instance serves one plant."""
        if self._derived:
            raise RuntimeError(
                "EnergyAware: a plant has set its reserve already; one instance serves one plant, so give each plant "
                "its own (W97)"
            )

    def _derive(self, reserve: float) -> None:
        """Take `reserve`, the share of ``E_max`` that ``build_plant`` derived from the plant (W97)."""
        self._check_unset()
        self.reserve = reserve
        self._derived = True

    def decide(self, view: View) -> Charge | None:
        if not self._derived:
            raise RuntimeError(
                "EnergyAware: asked before build_plant set its reserve from the plant (W97); build the plant with this "
                "controller, or give EnergyAware a reserve of your own"
            )
        return super().decide(view)


# --- The registry (P4-D13, W7, W57, W75) ----------------------------------------------------------------------------

_BY_SLOT: tuple[tuple[str, tuple[tuple[str, type], ...]], ...] = (
    ("area_assignment", (("AssignAtRelease", AssignAtRelease), ("AssignAtRetrievalStart", AssignAtRetrievalStart))),
    ("storage", (("RandomFreeSlot", RandomFreeSlot), ("RandomNearestSlot", RandomNearestSlot))),
    (
        "retrieval",
        (
            ("RandomPallet", RandomPallet),
            ("FifoPallet", FifoPallet),
            ("NearestPallet", NearestPallet),
            ("FarthestPallet", FarthestPallet),
        ),
    ),
    ("missions_ab", (("OldestRequestNearestVehicle", OldestRequestNearestVehicle),)),
    ("missions_c", (("ByAssignmentNearestVehicle", ByAssignmentNearestVehicle),)),
    ("rest", (("NearestParking", NearestParking),)),
    ("charging", (("ThresholdThenFull", ThresholdThenFull), ("EnergyAware", EnergyAware))),
    ("traffic", (("WaitOnly", WaitOnly), ("StandardTrafficPolicy", StandardTrafficPolicy))),
    (
        "routing",
        (
            ("ShortestDistanceRouter", ShortestDistanceRouter),
            ("FastestRouter", FastestRouter),
            ("CongestionAwareRouter", CongestionAwareRouter),
        ),
    ),
)

REFERENCE_POLICIES: Mapping[str, Mapping[str, type]] = MappingProxyType(
    {slot: MappingProxyType(dict(entries)) for slot, entries in _BY_SLOT}
)
"""The reference policies by slot, in the order of the plant's slots, each under its class name (P4-D13: one name per
class, no alias), read-only: area assignment ``AssignAtRelease``, ``AssignAtRetrievalStart``; storage
``RandomFreeSlot``, ``RandomNearestSlot``; retrieval ``RandomPallet``, ``FifoPallet``, ``NearestPallet``,
``FarthestPallet``; missions A and B ``OldestRequestNearestVehicle``; missions C ``ByAssignmentNearestVehicle``; rest
``NearestParking``; charging ``ThresholdThenFull``, ``EnergyAware``; traffic ``WaitOnly``, ``StandardTrafficPolicy``;
routing ``ShortestDistanceRouter``, ``FastestRouter``, ``CongestionAwareRouter``. ``StayInPlace`` is plan 1's stock rest
slot and not a named rest policy of the plant (W75): under a traffic controller that controls occupancy it sends a
vehicle that ends a mission on a service node to the standard search's node, and under free flow it leaves vehicles on
service nodes, where with the aisle rule retrieval stops; a user may still pass it as an object."""

_HOME: tuple[tuple[type, str, str], ...] = tuple(
    (cls, slot, name) for slot, entries in _BY_SLOT for name, cls in entries
)
"""Each reference class with its slot and name."""


def _home(cls: type) -> tuple[str, str] | None:
    """The slot and name of the reference class `cls` or of the reference class it derives from; None for another."""
    for known, slot, name in _HOME:
        if issubclass(cls, known):
            return slot, name
    return None


def policy(slot: str, name: str, /, **params: Any) -> object:
    """The reference policy `name` of `slot`, built with `params` (P4-D13): ``policy("charging", "ThresholdThenFull",
    threshold=0.3)``. ``KeyError`` for an unknown slot (listing the slots) and for a name the slot does not have
    (listing the slot's names, or naming the slot of a name of another slot). ``EnergyAware`` without a `reserve` is
    an ``EnergyAware`` whose reserve ``build_plant`` derives from the plant (W97); with one, it is the class itself."""
    names = REFERENCE_POLICIES.get(slot)
    if names is None:
        raise KeyError(f"policy: no slot {slot!r}; the slots are {', '.join(REFERENCE_POLICIES)}")
    cls = names.get(name)
    if cls is None:
        for other, entries in REFERENCE_POLICIES.items():
            if name in entries:
                raise KeyError(f"policy: {name!r} is a policy of the slot {other!r}, not of {slot!r}")
        raise KeyError(f"policy: the slot {slot!r} has no policy {name!r}; its policies are {', '.join(names)}")
    if cls is EnergyAware and "reserve" not in params:  # W97: the reserve is the plant's, set by build_plant
        return _NamedEnergyAware(**params)
    return cls(**params)


def _slot(slot: str, value: object) -> Any:
    """The policy of `slot` from a name (built without parameters), an object (used as given) or None."""
    if value is None:
        return None
    if isinstance(value, str):
        return policy(slot, value)
    home = _home(value if isinstance(value, type) else type(value))
    if home is not None:
        where, name = home
        if where != slot:
            raise TypeError(f"plant_controller: {name} is a reference policy of the slot {where!r}, given for {slot!r}")
        if isinstance(value, type):
            raise TypeError(f"plant_controller: {slot}={name} is a class; give an instance or the name {name!r}")
    return value


def plant_controller(
    *,
    area_assignment: str | object | None = None,
    storage: str | object | None = None,
    retrieval: str | object | None = None,
    missions_ab: str | object | None = None,
    missions_c: str | object | None = None,
    rest: str | object | None = None,
    charging: str | object | None = None,
    traffic: str | object | None = None,
    routing: str | object | None = None,
    uses_helpers: bool = True,
) -> PlantController:
    """A :class:`~simulatte.intralogistics.plant.control.PlantController` from names and objects (P4-D13, W7).

    A name is looked up in :data:`REFERENCE_POLICIES` for its slot and built without parameters (``KeyError`` as
    :func:`policy`); an object is used as given (a user policy, or a reference policy built with :func:`policy` and
    parameters), except that a reference policy, or its class, given for another slot raises ``TypeError`` naming its
    slot, and a reference class given for its own slot raises ``TypeError`` (give an instance or the name). A slot not
    given stays empty: nothing is filled by default, and ``build_plant``'s preflight lists the required slots left
    empty (W7, F-20). ``OldestRequestNearestVehicle`` asks the storage and retrieval helpers, so with
    `uses_helpers` false it raises ``ValueError``."""
    ab = _slot("missions_ab", missions_ab)
    if not uses_helpers and isinstance(ab, OldestRequestNearestVehicle):
        raise ValueError(
            "plant_controller: OldestRequestNearestVehicle asks the storage and retrieval helpers; it cannot run with "
            "uses_helpers=False"
        )
    return PlantController(
        area_assignment=_slot("area_assignment", area_assignment),
        storage=_slot("storage", storage),
        retrieval=_slot("retrieval", retrieval),
        missions_ab=ab,
        missions_c=_slot("missions_c", missions_c),
        rest=_slot("rest", rest),
        charging=_slot("charging", charging),
        traffic=_slot("traffic", traffic),
        routing=_slot("routing", routing),
        uses_helpers=uses_helpers,
    )
