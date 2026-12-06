"""The plant's mission rules: its checks inside the fleets' commands and its notifications after them (companion F-02,
F-03, F-04, F-06, F-08, F-10, C-03 to C-05, K-06, A-31, A-33, T-04, T-07, E-08, W59; design §6.3, W25, W49).

The checks sit inside the fleet's command transaction, so they hold whoever calls a command: a slot through the round,
or user code calling ``fleet.assign`` directly. A refusal raises ``InvalidDecision`` with the rule's name and nothing
changes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, cast

from simulatte.intralogistics.dock import Truck
from simulatte.intralogistics.fleet import MissionRules
from simulatte.intralogistics.pallet import Position
from simulatte.intralogistics.plant.control import PlantTrigger
from simulatte.intralogistics.rack import Rack
from simulatte.intralogistics.stand import Stand
from simulatte.intralogistics.staging import StagingArea

if TYPE_CHECKING:
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.mission import Mission
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.intralogistics.plant.coordinator import PlantCoordinator

__all__ = ["MissionType", "PlantRules", "mission_type"]

MissionType = Literal["A", "B", "C"]
"""The type of a mission (F-06): A from a line stand, B from a rack slot, C from a staging position."""


def mission_type(origin: Pallet | Position) -> MissionType | None:
    """The type of a mission from `origin` (C-03): from a pallet's position now, or from a mission's origin position;
    ``"A"`` from a stand, ``"B"`` from a rack, ``"C"`` from a staging area; None from anywhere else (a pallet on a
    vehicle, in a truck, or removed)."""
    position = origin if isinstance(origin, Position) else origin.holder
    holder = position.holder if isinstance(position, Position) else None
    if isinstance(holder, Stand):
        return "A"
    if isinstance(holder, Rack):
        return "B"
    if isinstance(holder, StagingArea):
        return "C"
    return None


class PlantRules(MissionRules):
    """The mission rules of one plant, given to every fleet that ``build_plant`` makes and bound to its coordinator
    (:meth:`bind`); until it is bound it checks nothing.

    ``check_assign``, called by ``Fleet.assign`` after the fleet's own checks, the type's ``compatible`` and both
    holders' ``check_reachable`` (so a vehicle whose type refuses the pallet or the destination gets ``incompatible``,
    and a holder's rule comes before the plant's), refuses, in this order:

    - ``wrong_fleet`` (F-02, F-04): the vehicle's fleet is not the one that serves the mission's type
      (``coordinator.fleet_of``; the AB fleet for A and B under shared management). Under separate management an A
      vehicle given a B mission, or a B vehicle given an A mission, is refused here;
    - ``not_a_rack_slot`` (F-08, K-06): an A mission whose destination is not a slot of the plant's racks;
    - for a B mission (F-08): ``not_a_staging_position``, a destination that is not a position of the plant's staging
      areas; ``no_order``, its area holds no order; ``no_residual``, the order's residual of the pallet's SKU is 0
      (C-04); ``wrong_position``, the destination is not the order's ``drop_position``, the first position of its
      sequence in its open column that is neither used nor reserved (A-31), also for a mission queued after another;
    - for a C mission (F-08, T-04, A-33): ``no_order``, a pallet committed to no order (one that no B mission brought);
      ``truck_absent``, the truck of the pallet's order is not at its dock; ``wrong_truck``, the destination is not a
      position of that truck (a truck accepts only pallets of its order); ``column_not_current``, the pallet is not in
      an expected position of its order's pick column (``order.pick_column``); under dedicated management of fleet C
      (F-03), ``dedicated_elsewhere``, the vehicle is dedicated to another truck, and ``truck_dedicated``, the truck has
      another dedicated vehicle.

    Under shared management of A and B (F-02, W29) one fleet serves both types, so ``wrong_fleet`` is never raised
    between an A and a B mission.

    A committed pallet in a rack always carries the exit reservation of its B mission, so ``Fleet.assign`` refuses it
    ``pallet_taken`` (C-03) before these rules. A pallet whose holder gives no type (C-03; a pallet in a truck is
    refused ``no_pick_up`` before) is not checked.

    ``check_replace``, called by ``Fleet.replace_pallet`` after its checks of the pallet and before its routes (the
    routes from the node where the mission's turn begins: the vehicle's start node, the node it left during a charge
    travel, or the previous mission's destination when the mission is queued behind one), refuses, in this order:
    ``not_b_mission`` (F-10), a mission that is not B; ``wrong_sku`` (C-05), a pallet of another SKU;
    ``pallet_committed`` (C-03), a pallet committed to an order (in staging: one in a rack is refused ``pallet_taken``
    before); ``pallet_not_available`` (C-05), a pallet that is not in a rack.

    The notifications: ``confirmed`` of a B mission commits its pallet to the order of its destination's area
    (``commitment.made``, C-04); ``revoked`` of a B mission releases it (``commitment.released``, ``revoked``, C-05),
    and of any mission raises ``MISSION_REVOKED`` with the mission as subject (F-10, E-08); ``replaced`` swaps the
    commitment in one step (``commitment.released``, ``replaced``, then ``commitment.made``; the order's count does not
    change, C-05); ``concluded`` of a mission into a truck lets the coordinator check the truck's departure
    (``coordinator.loaded``, T-07), the vehicle being out of the truck then; ``departed`` raises ``ROW_LEFT`` with the
    area as subject when the node left is an access node of a staging row, in either direction (W59, F-34: the
    executor keeps the direction, ``fleet.executor.head(agv)``), and ``AISLE_LEFT`` with the aisle zone's id as subject
    when the node left is a node of an aisle zone and the vehicle's motion goes to a node outside that zone (W72, W77,
    G-38; the motion is set before the departure is told).

    Dedication (F-03): under dedicated management, ``confirmed`` of a vehicle's first C mission for a truck dedicates
    the vehicle to it (``dedication.started``). ``charging`` (E-08), called by ``Fleet.charge`` after its validation
    and before the reservation, for a C vehicle under either management: every C mission of its queue is revoked
    through the fleet, the last first (each ``mission.revoked`` and ``MISSION_REVOKED``; the pallets stay committed in
    staging, C-05), then its dedication ends (``dedication.ended``, ``charging``). An A or B vehicle keeps its queue.
    """

    def __init__(self) -> None:
        self._coordinator: PlantCoordinator | None = None

    @property
    def coordinator(self) -> PlantCoordinator | None:
        """The coordinator the rules are bound to, or None."""
        return self._coordinator

    def bind(self, coordinator: PlantCoordinator) -> None:
        """Bind the rules to the plant's `coordinator`, once (``ValueError`` for a second binding)."""
        if self._coordinator is not None:
            raise ValueError(f"PlantRules.bind: the rules are bound to {self._coordinator.id} already")
        self._coordinator = coordinator

    def check_assign(
        self, fleet: Fleet, pallet: Pallet, destination: Position, agv: AGV, after: Mission | None
    ) -> str | None:
        coordinator = self._coordinator
        if coordinator is None:
            return None
        kind = mission_type(pallet)
        if kind is None:
            return None
        if coordinator.fleet_of(kind) is not fleet:
            return "wrong_fleet"
        if kind == "A" and not any(destination.holder is rack for rack in coordinator.racks):
            return "not_a_rack_slot"
        if kind == "B":
            area = destination.holder
            if not any(area is known for known in coordinator.areas):
                return "not_a_staging_position"
            order = coordinator.order_of(cast("StagingArea", area))
            if order is None:
                return "no_order"
            if order.residual(pallet.sku) <= 0:
                return "no_residual"
            if destination is not coordinator.view.drop_position(order):
                return "wrong_position"
        if kind == "C":
            order = coordinator.commitment(pallet)
            if order is None:
                return "no_order"
            truck = order.truck
            if truck is None or truck.dock.truck is not truck:
                return "truck_absent"
            if destination.holder is not truck:
                return "wrong_truck"
            origin = pallet.holder
            column = order.pick_column
            if column is None or not any(
                origin is position and order.column(position) == column for position in order.expected
            ):
                return "column_not_current"
            if coordinator.dedicated_c:
                held = coordinator.dedication(agv)
                if held is not None and held is not truck:
                    return "dedicated_elsewhere"
                other = coordinator.dedicated_to(truck)
                if other is not None and other is not agv:
                    return "truck_dedicated"
        return None

    def check_replace(self, mission: Mission, pallet: Pallet) -> str | None:
        coordinator = self._coordinator
        if coordinator is None:
            return None
        if mission_type(mission.origin) != "B":
            return "not_b_mission"
        if pallet.sku != mission.pallet.sku:
            return "wrong_sku"
        if coordinator.commitment(pallet) is not None:
            return "pallet_committed"
        if mission_type(pallet) != "B":
            return "pallet_not_available"
        return None

    def confirmed(self, mission: Mission) -> None:
        coordinator = self._coordinator
        if coordinator is None:
            return
        kind = mission_type(mission.origin)
        if kind == "B":
            order = coordinator.order_of(cast("StagingArea", mission.destination.holder))
            assert order is not None  # check_assign refuses a B mission to an area that holds no order
            coordinator._commit(mission.pallet, order, mission)
        elif kind == "C" and coordinator.dedicated_c and coordinator.dedication(mission.agv) is None:
            # check_assign refuses a C mission whose destination is not its order's truck (wrong_truck)
            coordinator._dedicate(mission.agv, cast("Truck", mission.destination.holder))

    def revoked(self, mission: Mission) -> None:
        coordinator = self._coordinator
        if coordinator is not None:
            if mission_type(mission.origin) == "B":  # a revoked C mission's pallet stays committed (C-05)
                coordinator._release_commitment(mission.pallet, mission, "revoked")
            coordinator.raise_trigger(PlantTrigger.MISSION_REVOKED, mission)

    def replaced(self, mission: Mission, previous: Pallet) -> None:
        """C-05: the B mission `mission` took another pallet; the commitment moves from `previous` to it in one step
        (``commitment.released``, ``replaced``, then ``commitment.made``; the order's count does not change).

        `previous` is available again in its rack (no exit reservation, no commitment), and no trigger is raised for
        it. Inside the round, a pass that applied a decision is repeated (F-21), so the slots asked for the instant's
        triggers see the pallet at the same instant. A ``fleet.replace_pallet`` called outside the round asks no slot:
        a slot sees the pallet the next time it is asked, for a trigger of its own."""
        coordinator = self._coordinator
        if coordinator is None:
            return
        order = coordinator._release_commitment(previous, mission, "replaced")
        if order is not None:
            coordinator._commit(mission.pallet, order, mission)

    def charging(self, agv: AGV) -> None:
        coordinator = self._coordinator
        if coordinator is None:
            return
        fleet = coordinator.fleet_of("C")
        if agv.fleet is not fleet:
            return  # E-08: an A or B vehicle keeps its queue
        for mission in reversed(agv.queue):  # the last first: no follower's legs to check again
            if mission_type(mission.origin) == "C":
                fleet.revoke(mission)
        coordinator._end_dedication(agv, "charging")

    def concluded(self, mission: Mission) -> None:
        coordinator = self._coordinator
        truck = mission.destination.holder
        if coordinator is not None and isinstance(truck, Truck):
            coordinator.loaded(truck)

    def departed(self, agv: AGV, node: Node) -> None:
        coordinator = self._coordinator
        if coordinator is None:
            return
        area = coordinator.access_area(node)
        if area is not None:
            coordinator.raise_trigger(PlantTrigger.ROW_LEFT, area)
        aisle = coordinator.aisle_at(node)
        if aisle is not None:
            motion = agv.motion
            target = None if motion is None else motion.get("to")
            if not isinstance(target, str) or coordinator.aisle_at(target) != aisle:
                coordinator.raise_trigger(PlantTrigger.AISLE_LEFT, aisle)
