"""The plant's controller and its slots (companion F-20, F-21, F-24; design §6.4).

The plant's slots are area assignment, storage, retrieval, missions A and B, missions C, rest, charging, traffic and
routing (F-20). Rest and charging are the generic protocols of :mod:`simulatte.intralogistics.control`; traffic is
a :class:`~simulatte.intralogistics.traffic.TrafficPolicy` and routing a
:class:`~simulatte.intralogistics.routing.Router`. The protocols of the plant's own slots are given here with the shape
the plant's round asks them by; the view they receive is the plant's read-only view
(:class:`~simulatte.intralogistics.plant.view.PlantView`).

The round (F-21) asks area assignment, charging, missions A and B, missions C and rest, in this order, each by its own
``listens``; a slot may answer only the decisions :data:`PERMITTED` gives it (F-24). Every refusal of a plant decision
names a rule of :data:`PLANT_RULES` or of the generic layer's, and :data:`PLANT_RULE_IDS` gives the companion id of each
name the plant can meet.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol

from simulatte.intralogistics.control import (
    Assign,
    Charge,
    Controller,
    ReplacePallet,
    Revoke,
    Send,
    Stay,
    Trigger,
    Wait,
    _listening,
    register_rules,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from simulatte.intralogistics.control import Charging, Rest
    from simulatte.intralogistics.pallet import Pallet, Position
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.plant.view import PlantView
    from simulatte.intralogistics.routing import Router
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.staging import StagingArea
    from simulatte.intralogistics.traffic import TrafficPolicy

__all__ = [
    "AREA_ASSIGNMENT_TRIGGERS",
    "BARRIER_SLOTS",
    "CHARGING_TRIGGERS",
    "MISSIONS_AB_TRIGGERS",
    "MISSIONS_C_TRIGGERS",
    "PERMITTED",
    "PLANT_RULES",
    "PLANT_RULE_IDS",
    "REST_TRIGGERS",
    "AreaAssignment",
    "AssignArea",
    "MissionsAB",
    "MissionsC",
    "PlantController",
    "PlantDecision",
    "PlantTrigger",
    "Retrieval",
    "Storage",
]


class PlantTrigger(StrEnum):
    """What makes the plant's round run at an instant, besides the generic triggers (F-24). ``ORDER_ISSUED``: an order
    was issued, and ``ORDER_RELEASED``: it became releasable (P-01), each with the order's
    :class:`~simulatte.intralogistics.plant.orders.ShippingOrder` as subject. ``LINE_FREED``: a production line
    completed its batch and is free (P-05), subject the line. ``PALLET_READY``: a pallet was created on a line's stand
    and awaits its pick-up (P-05), subject the pallet. ``PALLET_STORED``: a pallet reached a rack slot at the end of
    its base drop-off, its warehouse entry (K-05, C-01), subject the pallet. ``MISSION_REVOKED``: a confirmed mission
    was revoked (F-10, E-08), subject the mission.

    The other members name the changes of staging, docks and dedication that the companion's slots listen to (F-24):
    ``AREA_ASSIGNED`` (A-10, subject the order), ``COLUMN_OPENED`` (A-31, subject the order, also for its column 11 at
    the assignment), ``PALLET_STAGED`` (the end of a drop-off in staging, subject the pallet), ``ROW_LEFT`` (a vehicle
    leaves a staging row's access node, in either direction, W59, F-34; subject the area), ``AISLE_LEFT`` (a vehicle
    leaves a service aisle: it departs from a node of the aisle's zone to a node outside it, W72, W77, G-38; subject the
    zone's id, ``aisle:W<k>``), ``COLUMN_DONE`` (A-33,
    subject the order), ``AREA_FREED`` (A-13, subject the area), ``TRUCK_IN_YARD`` (T-01, subject the order whose truck
    arrived), ``TRUCK_ADMITTED`` (T-03, subject the order whose truck entered), ``DOCK_FREED`` (T-07, subject the
    dock), ``ORDER_COMPLETED`` (T-07, subject the order) and ``DEDICATION_ENDED`` (F-03, E-08, subject the
    truck); each is raised by the rule that makes its change. ``ROW_LEFT`` and ``AISLE_LEFT`` come from
    ``PlantRules.departed``: a fleet whose rules are replaced, or a subclass of ``PlantRules`` that overrides
    ``departed`` without calling ``super()``, raises neither."""

    ORDER_ISSUED = "order_issued"
    ORDER_RELEASED = "order_released"
    LINE_FREED = "line_freed"
    PALLET_READY = "pallet_ready"
    PALLET_STORED = "pallet_stored"
    MISSION_REVOKED = "mission_revoked"
    AREA_ASSIGNED = "area_assigned"
    COLUMN_OPENED = "column_opened"
    PALLET_STAGED = "pallet_staged"
    ROW_LEFT = "row_left"
    AISLE_LEFT = "aisle_left"
    COLUMN_DONE = "column_done"
    AREA_FREED = "area_freed"
    TRUCK_IN_YARD = "truck_in_yard"
    TRUCK_ADMITTED = "truck_admitted"
    DOCK_FREED = "dock_freed"
    ORDER_COMPLETED = "order_completed"
    DEDICATION_ENDED = "dedication_ended"


AREA_ASSIGNMENT_TRIGGERS: frozenset[StrEnum] = frozenset(
    {PlantTrigger.ORDER_ISSUED, PlantTrigger.AREA_FREED, PlantTrigger.PALLET_STORED, Trigger.TIMER}
)
"""The triggers of the area assignment slot (F-24): an order issued, an area freed, a pallet stored, its timer."""

MISSIONS_AB_TRIGGERS: frozenset[StrEnum] = frozenset(
    {
        PlantTrigger.PALLET_READY,
        Trigger.POSITION_FREED,
        PlantTrigger.PALLET_STORED,
        PlantTrigger.AREA_ASSIGNED,
        PlantTrigger.COLUMN_OPENED,
        Trigger.VEHICLE_IDLE,
        Trigger.MISSION_RETURNED,
        PlantTrigger.MISSION_REVOKED,
        Trigger.PLACE_FREED,
        PlantTrigger.ROW_LEFT,
        PlantTrigger.AISLE_LEFT,
        Trigger.TIMER,
    }
)
"""The triggers of the missions A and B slot (F-24): a pallet ready on a line, a rack slot freed, a pallet stored, an
area assigned, a column opened, a vehicle free (idle; a charged vehicle leaving its station's place, ``PLACE_FREED``,
F-15, W55; a mission returned after a give-up), a mission revoked, a vehicle leaving a staging row (W59), a vehicle
leaving a service aisle (W77: a policy that keeps one active mission per aisle asks again when it is freed), its
timer. Missions C do not listen to ``AISLE_LEFT``: they neither start nor end in a rack."""

MISSIONS_C_TRIGGERS: frozenset[StrEnum] = frozenset(
    {
        PlantTrigger.TRUCK_ADMITTED,
        PlantTrigger.PALLET_STAGED,
        PlantTrigger.COLUMN_DONE,
        Trigger.VEHICLE_IDLE,
        Trigger.MISSION_RETURNED,
        PlantTrigger.MISSION_REVOKED,
        PlantTrigger.DEDICATION_ENDED,
        Trigger.PLACE_FREED,
        PlantTrigger.ROW_LEFT,
        Trigger.TIMER,
    }
)
"""The triggers of the missions C slot (F-24): a truck admitted, a pallet dropped off in staging, a column done, a
vehicle free (as for A and B), a mission revoked (the C missions of a vehicle sent to charge, E-08), a dedication
ended, a vehicle leaving a staging row (W59), its timer."""

REST_TRIGGERS: frozenset[StrEnum] = frozenset({Trigger.VEHICLE_IDLE, Trigger.PLACE_FREED, Trigger.WAY_FREED})
"""The triggers of the stock rest slots (``NearestParking``, ``StayInPlace``): no ``TIMER``, since they answer no
``Wait`` (W68); a rest slot that answers ``Wait`` adds ``TIMER`` to its own ``listens``."""

CHARGING_TRIGGERS: frozenset[StrEnum] = frozenset({Trigger.VEHICLE_IDLE, Trigger.VEHICLE_READY, Trigger.TIMER})
"""The triggers of a charging slot of the plant (E-04): a vehicle idle, a queued mission about to start, its timer.
The stock ``ThresholdThenFull`` listens to the first two only."""


@dataclass(frozen=True, eq=False)
class AssignArea:
    """Assign the issued `order` to the free staging `area` (A-10, A-11); the area assignment slot's decision."""

    order: ShippingOrder
    area: StagingArea

    def __repr__(self) -> str:
        return f"AssignArea(order={_shown(self.order)}, area={_shown(self.area)})"


PlantDecision = Assign | Revoke | ReplacePallet | Send | Charge | Stay | AssignArea
"""What a slot of the plant may decide; the round applies it through the fleets' commands or the plant's rules."""

BARRIER_SLOTS = ("area_assignment", "charging", "missions_ab", "missions_c", "rest")
"""The slots the plant's round asks, in the order it asks them (F-21)."""

PERMITTED: Mapping[str, tuple[type, ...]] = MappingProxyType(
    {
        "area_assignment": (AssignArea,),
        "charging": (Charge,),
        "missions_ab": (Assign, Revoke, ReplacePallet),
        "missions_c": (Assign, Revoke),
        "rest": (Send, Stay),
        "controller": (Assign, Revoke, ReplacePallet, Send, Charge, Stay, AssignArea),
    }
)
"""The decisions each slot may answer (F-24), by the name the round reports (``controller.asking``); a joint
controller (``"controller"``) may answer all of them. An answer outside its slot's is refused ``not_permitted``, and so
is a mission decision of the other missions slot's type: ``missions_ab`` decides A and B missions only and
``missions_c`` C missions only (an ``Assign`` by its pallet's holder, a ``Revoke`` or ``ReplacePallet`` by its
mission's origin). The coordinator checks this table only in its round: outside it a decision is any code's command
(W25), validated by its own rules."""

PLANT_RULES: frozenset[str] = frozenset(
    {
        "wrong_fleet",
        "not_a_rack_slot",
        "not_permitted",
        "not_a_free_slot",
        "unknown_order",
        "unknown_area",
        "order_completed",
        "order_assigned_once",
        "area_not_free",
        "not_a_staging_position",
        "no_order",
        "no_residual",
        "wrong_position",
        "not_b_mission",
        "wrong_sku",
        "pallet_committed",
        "pallet_not_available",
        "truck_absent",
        "wrong_truck",
        "column_not_current",
        "dedicated_elsewhere",
        "truck_dedicated",
    }
)
"""The rules of the plant's own refusals: ``wrong_fleet``, a mission given to a vehicle whose fleet does not serve its
type (F-02, F-04); ``not_a_rack_slot``, an A mission whose destination is not a rack slot (F-08, K-06);
``not_permitted``, a decision outside its slot's, or a mission of the other missions slot's type (F-24);
``not_a_free_slot``, an answer of the storage slot that is not
a free, unreserved rack slot, or repeats one (F-24).

An area assignment (A-10 to A-13): ``unknown_order`` and ``unknown_area``, an order or an area that is not the plant's;
``order_completed``, a completed order; ``order_assigned_once``, an order assigned before (A-11); ``area_not_free``, an
area that holds an order (A-01, A-13). A B mission (F-08, A-31, C-04): ``not_a_staging_position``, a destination that is
not a position of the plant's staging areas; ``no_order``, an area that holds no order; ``no_residual``, an order whose
residual of the pallet's SKU is 0; ``wrong_position``, a destination that is not the position A-31 allows. Another
pallet for a mission (C-05, F-10): ``not_b_mission``, a mission that is not B; ``wrong_sku``, a pallet of another SKU;
``pallet_committed``, a pallet committed to an order; ``pallet_not_available``, a pallet that is not available in a
rack. A C mission (F-08, T-04, A-33): ``no_order``, a pallet committed to no order; ``truck_absent``, the truck of the
pallet's order is not at its dock; ``wrong_truck``, a destination that is not a position of that truck;
``column_not_current``, a pallet that is not in its order's pick column; under dedicated management of fleet C (F-03),
``dedicated_elsewhere``, a vehicle dedicated to another truck, and ``truck_dedicated``, a truck with another dedicated
vehicle. The retrieval slot's answers (F-24):
``pallet_not_available`` and ``wrong_sku``. Registered with ``register_rules`` at import."""

register_rules(sorted(PLANT_RULES))

PLANT_RULE_IDS: Mapping[str, str] = MappingProxyType(
    {
        # the plant's own rules
        "wrong_fleet": "F-02",
        "not_a_rack_slot": "F-08",
        "not_permitted": "F-24",
        "not_a_free_slot": "F-24",
        "unknown_order": "A-11",
        "unknown_area": "A-01",
        "order_completed": "A-11",
        "order_assigned_once": "A-11",
        "area_not_free": "A-01",
        "not_a_staging_position": "F-08",
        "no_order": "F-08",
        "no_residual": "C-04",
        "wrong_position": "A-31",
        "not_b_mission": "F-10",
        "wrong_sku": "C-05",
        "pallet_committed": "C-03",
        "pallet_not_available": "C-05",
        "truck_absent": "F-08",
        "wrong_truck": "T-04",
        "column_not_current": "A-33",
        "dedicated_elsewhere": "F-03",
        "truck_dedicated": "F-03",
        # the fleet's commands (plan 1)
        "unknown_vehicle": "F-02",
        "pallet_not_at_position": "F-08",
        "pallet_taken": "C-03",
        "same_position": "F-06",
        "holder_retired": "T-07",
        "destination_not_free": "F-08",
        "incompatible": "F-04",
        "vehicle_charging": "F-15",
        "vehicle_busy": "F-09",
        "queue_order": "F-09",
        "unreachable": "F-08",
        "unknown_mission": "F-10",
        "mission_started": "F-11",
        "same_node": "F-13",
        "parking_full": "F-16",
        "target_is_service_node": "F-13",
        "no_battery": "E-01",
        "unknown_station": "E-09",
        "invalid_level": "E-05",
        "level_reached": "E-05",
        # the decision round (plan 1); the plant opens no transport request (design §6.4)
        "stay_on_service_node": "F-13",
        "wait_not_later": "F-23",
        "request_closed": "F-24",
        "request_mismatch": "F-24",
        "not_idle": "F-13",
        # the holders (plan 2)
        "no_lift": "F-04",
        "no_pick_up": "C-03",
        "lane_blocked": "A-21",
        "lane_conflict": "A-21",
    }
)
"""The companion id of every rule name the plant can meet: its own (:data:`PLANT_RULES`) and the generic layer's, of the
fleet's commands, the decision round and the holders. The diagnosis of an invalid plant decision carries it as
``inputs["rule_id"]``.

The plant's rules: the area assignment's A-11 (an order, its eligibility) and A-01 (an area, one order at a time); a B
mission's ``not_a_staging_position`` and ``no_order`` F-08, ``no_residual`` C-04 and ``wrong_position`` A-31; another
pallet's ``not_b_mission`` F-10, ``wrong_sku`` and ``pallet_not_available`` C-05 (an available pallet of the same SKU,
in a rack; the retrieval slot's answers are held to the same) and ``pallet_committed`` C-03 (a pallet is committed
once); a C mission's ``truck_absent`` F-08 (its order's truck at the dock), ``wrong_truck`` T-04 (a truck accepts only
pallets of its order) and ``column_not_current`` A-33 (the pick column); the dedication's ``dedicated_elsewhere`` and
``truck_dedicated`` F-03.

The generic rules: ``pallet_taken`` and ``no_pick_up`` C-03 (a pallet feeds one fleet, once); ``unreachable`` and the
destination's and pallet's checks F-08 (confirmation); ``incompatible`` and ``no_lift`` F-04; the queue F-09; the rest
slot's refusals F-13 and F-16; the charging slot's E-01, E-05 and E-09; ``holder_retired`` T-07 (a departed truck); the
rows' A-21."""


class AreaAssignment(Protocol):
    """Which issued order gets which free staging area, or to wait (F-24); asked when a trigger of `listens` was
    raised."""

    listens: frozenset[StrEnum]

    def decide(self, view: PlantView) -> AssignArea | Wait | None: ...


class Storage(Protocol):
    """A helper slot (F-24): the rack slots proposed for a pallet ready on a line, best first."""

    def choose(self, view: PlantView, pallet: Pallet) -> Sequence[Position]: ...


class Retrieval(Protocol):
    """A helper slot (F-24): the pallets of `sku` proposed for `order`, best first."""

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> Sequence[Pallet]: ...


class MissionsAB(Protocol):
    """The missions of fleets A and B, now or queued, their revocation and reassignment (F-24); asked when a trigger of
    `listens` was raised."""

    listens: frozenset[StrEnum]

    def decide(self, view: PlantView) -> Assign | Revoke | ReplacePallet | Wait | None: ...


class MissionsC(Protocol):
    """The missions of fleet C, now or queued, and their revocation (F-24); asked when a trigger of `listens` was
    raised."""

    listens: frozenset[StrEnum]

    def decide(self, view: PlantView) -> Assign | Revoke | Wait | None: ...


class PlantController(Controller):
    """The plant's slots (F-20), every one keyword-only and None when not given.

    `rest` and `charging` are the generic controller's; the other slots are kept as attributes of the same names, with
    `traffic` the policy of the plant's traffic controller and `routing` the router of its fleets. `uses_helpers` false
    declares that the controller does not use the storage and retrieval helpers, which are then not required (F-20).
    The plant has no dispatch slot: it does not use transport requests (design §6.4).

    :meth:`decide` asks the five barrier slots in the order of F-21 (:data:`BARRIER_SLOTS`): area assignment, charging,
    missions A and B, missions C, rest. A slot is asked when it listens to a raised trigger, by its own ``listens``, or
    when its name is the subject of a raised ``TIMER`` (its own ``Wait``), until it answers None or a ``Wait``; each
    answer is yielded before the next question, and :attr:`asking` names the slot asked. A slot that lists ``TIMER`` is
    also asked at another slot's timer: the generic round matches a listed trigger whatever its subject. The helpers,
    storage and retrieval, are asked by the missions slots through the view. A slot that draws defines
    ``attach(rng)``, which ``build_plant`` calls once with the stream ``policy.<slot name>`` (R-02).

    A joint controller subclasses it and overrides :meth:`decide`: it then decides for the five barrier slots (area
    assignment, charging, missions A and B, missions C, rest) itself and still names `traffic` and `routing`; its
    :attr:`asking` stays ``"controller"`` unless it sets another name. It decides rest (:attr:`decides_rest`), so the
    round's end holds it to F-13 as it holds a rest slot.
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

    @property
    def decides_rest(self) -> bool:
        """Whether the controller decides where idle vehicles rest, so that the round's end checks F-13 (rule
        ``stay_on_service_node``; design §5.4, W56): when the rest slot is set, and always for a joint controller,
        which decides for the rest slot itself (F-20), whether or not it fills `rest`. A joint controller that leaves a
        vehicle idle on a service node it can leave fails the round, the diagnosis naming the slot ``controller``."""
        return self.joint or self.rest is not None

    def listens(self) -> frozenset[StrEnum]:
        """The triggers some barrier slot listens to."""
        found: set[StrEnum] = set()
        for name in BARRIER_SLOTS:
            slot = getattr(self, name)
            if slot is not None:
                found.update(slot.listens)
        return frozenset(found)

    # The plant's coordinator passes its PlantView, and its round applies the plant's decisions: a narrower view and a
    # wider answer than the generic controller's, which no other coordinator gives this controller.
    def decide(self, view: PlantView) -> Iterator[PlantDecision | Wait]:  # ty: ignore[incompatible-method-override]
        """The decisions of the barrier slots that listen to a raised trigger, in the order of F-21; each is yielded
        before the slot is asked again."""
        for name in BARRIER_SLOTS:
            slot = getattr(self, name)
            if slot is None or not _listening(slot, name, view.raised()):
                continue
            self.asking = name
            while True:
                answer = slot.decide(view)
                if answer is None:
                    break
                yield answer
                if isinstance(answer, Wait):
                    break


def _shown(value: object) -> str:
    """A field of a decision by its id, or its ``repr`` when it has none (an ill-typed answer)."""
    ident = getattr(value, "id", None)
    return repr(ident if isinstance(ident, str) else value)
