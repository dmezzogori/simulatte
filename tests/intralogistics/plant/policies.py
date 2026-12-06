"""The test policies of plan 3b: test code, not exported (Global Constraints). For SR-01 they choose what the
companion's reference policies choose (§15, P3-D11), with ties broken by the smaller index, and they draw nothing.

- :class:`NearestSlotFirst` (storage): the free, unreserved slots by the least nominal time from the pallet's line,
  every one of them, in that order (``RandomNearestSlot`` draws among the first).
- :class:`AppointmentNearest` (missions A and B; the A half): the first ready pallet, in the view's order, whose fleet
  has a free vehicle goes to the first slot of the storage slot, with the free vehicle nearest to it.
- :func:`test_controller`: every slot filled, with these policies and the generic stock ones; the slots that later
  tasks fill (area assignment, retrieval, missions C) decide nothing until then.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from simulatte.intralogistics.control import Assign
from simulatte.intralogistics.plant.control import MISSIONS_AB_TRIGGERS, PlantController
from simulatte.intralogistics.plant.exact import exact
from simulatte.intralogistics.policies import NearestParking, ThresholdThenFull
from simulatte.intralogistics.routing import ShortestDistanceRouter
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.plant.support import IdleHelper, IdleSlot

if TYPE_CHECKING:
    from enum import StrEnum

    from simulatte.intralogistics.pallet import Pallet, Position
    from simulatte.intralogistics.plant.config import PlantConfig
    from simulatte.intralogistics.plant.view import PlantView


class NearestSlotFirst:
    """Storage (F-24): the free, unreserved rack slots by the least nominal time from the pallet's line, route distance
    to the slot's node divided by ``v_loaded`` of fleet A plus ``level_height / v_lift_loaded`` of fleet A (§15,
    ``RandomNearestSlot``), ties by rack then index; it returns them all in that order. A slot without a route is left
    out."""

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


class AppointmentNearest:
    """Missions A and B (F-24), the A half: the pallets ready on the lines in ``view.ready_pallets()`` order (the
    appointment of their batch's order, then the instant each was ready), skipping those whose A mission is confirmed;
    for the first whose fleet has a free vehicle and for which the storage slot proposes a slot, the free vehicle of
    least ``(route cost from its start to the pallet, index in its fleet)`` takes it to the storage slot's first slot
    (§15, ``ByAppointmentNearestVehicle``). One decision per answer, no queue; None when no pallet can be served."""

    listens: frozenset[StrEnum] = MISSIONS_AB_TRIGGERS

    def decide(self, view: PlantView) -> Assign | None:
        for pallet in view.ready_pallets():
            origin = pallet.holder
            if origin is None or origin.exit_reserved_by is not None:
                continue
            vehicles = view.free_vehicles(view.fleet_of("A"))
            costs = [
                (view.route_cost(agv, view.start_node(agv, pick_up=origin), origin), index, agv)
                for index, agv in enumerate(vehicles)  # free_vehicles is in fleet order: ties by the smaller index
            ]
            costs = [entry for entry in costs if math.isfinite(entry[0])]
            if not costs:
                continue
            slots = view.storage(pallet)
            if not slots:  # K-06: no free slot, the pallet waits on its line
                continue
            _, _, agv = min(costs, key=lambda entry: entry[:2])
            return Assign(pallet, slots[0], agv)
        return None


def test_controller(config: PlantConfig, **overrides: Any) -> PlantController:
    """A :class:`PlantController` with every slot filled: storage :class:`NearestSlotFirst`, missions A and B
    :class:`AppointmentNearest`, rest ``NearestParking``, traffic ``WaitOnly``, routing ``ShortestDistanceRouter`` and,
    with the battery active, charging ``ThresholdThenFull(0.2)``; area assignment, retrieval and missions C decide
    nothing until the tasks that build them fill them. `overrides` replace slots, None leaving one out."""
    active = config.with_defaults().energy.battery == "active"
    slots: dict[str, Any] = {
        "area_assignment": IdleSlot(),
        "storage": NearestSlotFirst(),
        "retrieval": IdleHelper(),
        "missions_ab": AppointmentNearest(),
        "missions_c": IdleSlot(),
        "rest": NearestParking(),
        "charging": ThresholdThenFull(0.2) if active else None,
        "traffic": WaitOnly(),
        "routing": ShortestDistanceRouter(),
    }
    slots.update(overrides)
    return PlantController(**slots)


test_controller.__test__ = False  # type: ignore[attr-defined]
