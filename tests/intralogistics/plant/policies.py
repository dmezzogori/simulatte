"""Test policies for the plant's slots: test code, not exported. In the small reference plant (``sr01_config()``) they
choose what the registry's reference policies choose, with ties broken by the smaller index, and they draw nothing, so
a run under them can be derived by hand.

- :class:`ReleaseFirstFree` (area assignment): the first eligible order by (appointment, sequence) that is releasable
  gets the first free area by (dock, area); otherwise a ``Wait`` until the next release (``AssignAtRelease``).
- :class:`NearestSlotFirst` (storage): the free, unreserved slots by the least nominal time from the pallet's line,
  every one of them, in that order (``RandomNearestSlot`` draws among the first).
- :class:`OldestPallet` (retrieval): the available pallets of the SKU by warehouse entry (``FifoPallet``).
- :class:`AppointmentNearest` (missions A and B): the first ready pallet, in the view's order, whose fleet has a free
  vehicle goes to the first slot of the storage slot outside the aisles held for the free vehicle nearest to it; then
  the B requests of the assigned orders, each to its ``drop_position``, with the retrieval slot's first pallet outside
  the aisles held for the free B vehicle nearest to it (at most one active mission per rack aisle; ``aisle_rule=False``
  switches it off).
- :class:`AssignmentNearest` (missions C): the orders whose truck is at its dock, by assignment sequence; the first
  pallet of ``pick_pallets`` into the first free position of the truck, with the free C vehicle nearest to it that the
  dedication allows (``ByAssignmentNearestVehicle``, without its row rule).
- :func:`test_controller`: every slot filled, with these policies and the generic stock ones.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from simulatte.intralogistics.control import Assign, Revoke, Wait
from simulatte.intralogistics.plant.control import (
    AREA_ASSIGNMENT_TRIGGERS,
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    AssignArea,
    PlantController,
    PlantTrigger,
)
from simulatte.intralogistics.plant.exact import exact
from simulatte.intralogistics.policies import NearestParking, ThresholdThenFull
from simulatte.intralogistics.routing import ShortestDistanceRouter
from simulatte.intralogistics.traffic_policy import WaitOnly

if TYPE_CHECKING:
    from enum import StrEnum

    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.pallet import Pallet, Position
    from simulatte.intralogistics.plant.config import PlantConfig
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.plant.view import PlantView
    from simulatte.intralogistics.sku import SKU


class ReleaseFirstFree:
    """Area assignment: the eligible orders by (appointment, sequence); the first whose release,
    ``appointment - k``, is not later than now gets the first free area by (dock, area), as ``AssignAtRelease`` does.
    With no free area it answers None (it is asked again when an area is freed); with none releasable, ``Wait`` until
    the next release."""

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


class NearestSlotFirst:
    """Storage: the free, unreserved rack slots by the least nominal time from the pallet's line, route distance
    to the slot's node divided by ``v_loaded`` of fleet A plus ``level_height / v_lift_loaded`` of fleet A (the time
    ``RandomNearestSlot`` ranks by), ties by rack then index; it returns them all in that order. A slot without a route
    is left out."""

    def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]:
        vehicle = view.config.fleets.A
        v_loaded = float(exact(vehicle.v_loaded))
        v_lift = float(exact(vehicle.v_lift_loaded))
        origin = pallet.holder
        assert origin is not None
        ranked: list[tuple[float, int, Position]] = []
        for order, slot in enumerate(view.free_slots()):  # by rack, then index
            distance = view.distance(origin, slot, loaded=True)
            if math.isfinite(distance):
                ranked.append((distance / v_loaded + view.level_height(slot) / v_lift, order, slot))
        ranked.sort(key=lambda entry: entry[:2])
        return tuple(slot for _, _, slot in ranked)


class OldestPallet:
    """Retrieval: the available pallets of the SKU (``view.stock``) by warehouse entry, a pallet that never
    entered (created in a rack) by its creation, then by creation order (as ``FifoPallet``)."""

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]:
        def entry(pallet: Pallet) -> tuple[float, int]:
            entered = view.entered_at(pallet)
            return (float(pallet.created_at) if entered is None else entered, view.ordinal(pallet))

        return tuple(sorted(view.stock(sku), key=entry))


def _nearest(view: PlantView, vehicles: tuple[AGV, ...], origin: Position) -> AGV | None:
    """The vehicle of `vehicles` of least ``(route cost from its start to origin, index in its fleet)``; None when none
    has a route. ``free_vehicles`` is in fleet order, so ties go to the smaller index."""
    costs = [
        (view.route_cost(agv, view.start_node(agv, pick_up=origin), origin), index, agv)
        for index, agv in enumerate(vehicles)
    ]
    costs = [entry for entry in costs if math.isfinite(entry[0])]
    if not costs:
        return None
    return min(costs, key=lambda entry: entry[:2])[2]


class AppointmentNearest:
    """Missions A and B (``OldestRequestNearestVehicle`` without its rule of one active mission per staging row),
    keeping at most one active mission per rack aisle (a rule that the plant leaves to the policies, read from
    ``view.held_aisles``; `aisle_rule` false switches it off, for the comparison with the hand-derived chronology of
    the small reference plant's first order).

    A requests first: the pallets ready on the lines in ``view.ready_pallets()`` order (the appointment of their batch's
    order, then the instant each was ready), skipping those whose A mission is confirmed; for the first whose fleet has
    a free vehicle and for which the storage slot proposes a slot outside the aisles held for the free vehicle of least
    ``(route cost from its start to the pallet, index in its fleet)``, that vehicle takes it to the first such slot.

    Then B requests: the assigned orders by (appointment, sequence); for each, its ``drop_position`` and its SKUs
    in composition order with a positive residual; for the first SKU for which the retrieval slot proposes a pallet
    outside the aisles held for the free B vehicle of least ``(route cost from its start to the pallet, index in its
    fleet)``, that vehicle takes the first such pallet to that position. A request that the rule alone leaves unserved
    is passed over for the next; the slot is asked again when a vehicle leaves an aisle (``AISLE_LEFT``). One decision
    per answer, no queue; None when no request can be served.

    Because A requests are served first, the rule starves B in a single-aisle plant: in the small reference plant, B1
    waits from 631.9 to 760.3 while A-1 chains its A missions into the one aisle (the registry's reference policies
    serve a held aisle by the oldest open request instead)."""

    listens: frozenset[StrEnum] = MISSIONS_AB_TRIGGERS

    def __init__(self, *, aisle_rule: bool = True) -> None:
        self.aisle_rule = aisle_rule

    def _held(self, view: PlantView, agv: AGV) -> frozenset[str]:
        """The aisles held for `agv`, none with the rule off."""
        return view.held_aisles(agv) if self.aisle_rule else frozenset()

    def decide(self, view: PlantView) -> Assign | None:
        for pallet in view.ready_pallets():
            origin = pallet.holder
            if origin is None or origin.exit_reserved_by is not None:
                continue
            agv = _nearest(view, view.free_vehicles(view.fleet_of("A")), origin)
            if agv is None:
                continue
            slots = view.storage(pallet)
            if not slots:  # no free slot: the pallet waits on its line
                continue
            held = self._held(view, agv)
            slot = next((slot for slot in slots if view.aisle_of(slot) not in held), None)
            if slot is None:  # every proposed slot is in an aisle held for the vehicle
                continue
            return Assign(pallet, slot, agv)
        vehicles = view.free_vehicles(view.fleet_of("B"))
        if not vehicles:
            return None
        assigned = [order for order in view.orders() if order.area is not None]
        for order in sorted(assigned, key=lambda order: (order.appointment, order.sequence)):
            destination = view.drop_position(order)
            if destination is None:
                continue
            for sku, _ in order.composition:
                if order.residual(sku) <= 0:
                    continue
                for pallet in view.retrieval(order, sku):
                    origin = pallet.holder
                    assert origin is not None
                    agv = _nearest(view, vehicles, origin)
                    if agv is None:
                        break
                    if view.aisle_of(origin) in self._held(view, agv):  # the next pallet of the slot's answer
                        continue
                    return Assign(pallet, destination, agv)
        return None


class AssignmentNearest:
    """Missions C (``ByAssignmentNearestVehicle`` without its rule of one active mission per staging row): the orders
    whose truck is at its dock, by assignment sequence; for the first with a pallet in ``view.pick_pallets`` (by
    decreasing row) and a ``truck_position``, its first pallet goes to that position with the free C vehicle of least
    ``(route cost from its start to the pallet, index in its fleet)`` among those the dedication allows (a vehicle
    dedicated to no other truck, and, when the truck has a dedicated vehicle, that vehicle only; under shared
    management every free vehicle). One decision per answer, no queue; None when no pallet can be served. A C vehicle
    with no pallet to pick is left to the rest slot."""

    listens: frozenset[StrEnum] = MISSIONS_C_TRIGGERS

    def decide(self, view: PlantView) -> Assign | None:
        vehicles = view.free_vehicles(view.fleet_of("C"))
        if not vehicles:
            return None
        docked = [order for order in view.orders() if order.truck is not None]
        for order in sorted(docked, key=lambda order: order.assignment or 0):
            destination = view.truck_position(order)
            if destination is None:
                continue
            truck = order.truck
            assert truck is not None
            holder = view.dedicated_to(truck)
            allowed = tuple(
                agv for agv in vehicles if (holder is None or agv is holder) and view.dedication(agv) in (None, truck)
            )
            for pallet in view.pick_pallets(order)[:1]:
                origin = pallet.holder
                assert origin is not None
                agv = _nearest(view, allowed, origin)
                if agv is not None:
                    return Assign(pallet, destination, agv)
        return None


class ConfirmThenRevoke:
    """A missions slot that, at the first pallet ready on a line, confirms an A mission of it by A-1 to the storage
    slot's first slot, then, asked again in the round, revokes it; then None, or, with `forever`, again and again. It
    records each answer with its instant in `answers`."""

    listens = frozenset({PlantTrigger.PALLET_READY})

    def __init__(self, *, forever: bool) -> None:
        self.forever = forever
        self.answers: list[tuple[float, str]] = []

    def decide(self, view: PlantView) -> Assign | Revoke | None:
        agv = view.fleet_of("A").vehicles[0]
        if agv.queue:
            self.answers.append((view.now, "revoke"))
            return Revoke(agv.queue[0])
        if self.answers and not self.forever:
            self.answers.append((view.now, "none"))
            return None
        (pallet,) = view.ready_pallets()
        self.answers.append((view.now, "assign"))
        return Assign(pallet, view.storage(pallet)[0], agv)


def test_controller(config: PlantConfig, *, aisle_rule: bool = True, **overrides: Any) -> PlantController:
    """A :class:`PlantController` with every slot filled: area assignment :class:`ReleaseFirstFree`, storage
    :class:`NearestSlotFirst`, retrieval :class:`OldestPallet`, missions A and B :class:`AppointmentNearest`, missions
    C :class:`AssignmentNearest`, rest ``NearestParking``, traffic ``WaitOnly``, routing ``ShortestDistanceRouter``
    and, with the battery active, charging ``ThresholdThenFull(0.2)``. `aisle_rule` false switches off the rule of
    :class:`AppointmentNearest` (one active mission per rack aisle, on by default); it is a ``TypeError`` to pass it
    false together with a `missions_ab` override, which it would not reach. `overrides` replace slots, None leaving
    one out."""
    if not aisle_rule and "missions_ab" in overrides:
        raise TypeError("test_controller: aisle_rule=False applies to the default missions_ab only, not to an override")
    active = config.with_defaults().energy.battery == "active"
    slots: dict[str, Any] = {
        "area_assignment": ReleaseFirstFree(),
        "storage": NearestSlotFirst(),
        "retrieval": OldestPallet(),
        "missions_ab": AppointmentNearest(aisle_rule=aisle_rule),
        "missions_c": AssignmentNearest(),
        "rest": NearestParking(),
        "charging": ThresholdThenFull(0.2) if active else None,
        "traffic": WaitOnly(),
        "routing": ShortestDistanceRouter(),
    }
    slots.update(overrides)
    return PlantController(**slots)


test_controller.__test__ = False  # type: ignore[attr-defined]
