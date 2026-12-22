"""The plant's mission rules: its checks inside the fleets' commands and its notifications after them.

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
"""The type of a mission: A from a line stand, B from a rack slot, C from a staging position."""


def mission_type(origin: Pallet | Position) -> MissionType | None:
    """The type of a mission from `origin`: from a pallet's position now, or from a mission's origin position;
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
    """The mission rules of one plant, which every fleet that ``build_plant`` makes shares.

    They check what the plant asks of a mission and of a replaced pallet, keep the commitments and the dedications up to
    date once a command is applied, and raise the triggers of a revocation and of a row or an aisle left. The
    [order of the checks](https://simulatte.dev/plant/reference/slots/#the-order-of-the-checks) names the rule of each
    refusal, and the [fixed rules](https://simulatte.dev/plant/reference/fixed-rules/) say what a commitment and a
    dedication are.

    Args:
        coordinator: The plant's coordinator, which holds the orders, the commitments and the dedications.
    """

    def __init__(self, coordinator: PlantCoordinator) -> None:
        self._coordinator = coordinator  # private: no policy may reach the coordinator through a fleet

    def check_assign(
        self, fleet: Fleet, pallet: Pallet, destination: Position, agv: AGV, after: Mission | None
    ) -> str | None:
        coordinator = self._coordinator
        kind = mission_type(pallet)
        if kind is None:  # a pallet in a truck was refused before, no_pick_up
            return None
        if coordinator.fleet_of(kind) is not fleet:
            return "wrong_fleet"
        if kind == "A" and not any(destination.holder is rack for rack in coordinator.racks):
            return "not_a_rack_slot"
        if kind == "B":
            area = destination.holder
            if not any(area is known for known in coordinator.areas):
                return "not_a_staging_position"
            # A pallet of a rack that is committed already never gets here: it carries the exit reservation of its B
            # mission, which the fleet refuses first (pallet_taken).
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
        if mission_type(mission.origin) == "B":  # a revoked C mission's pallet stays committed
            coordinator._release_commitment(mission.pallet, mission, "revoked")
        coordinator.raise_trigger(PlantTrigger.MISSION_REVOKED, mission)

    def replaced(self, mission: Mission, previous: Pallet) -> None:
        """The B mission `mission` took another pallet; the commitment moves from `previous` to it in one step
        (``commitment.released``, ``replaced``, then ``commitment.made``; the order's count does not change).

        `previous` is available again in its rack (no exit reservation, no commitment), and no trigger is raised for
        it. Inside the round, a pass that applied a decision is repeated, so the slots asked for the instant's
        triggers see the pallet at the same instant. A ``fleet.replace_pallet`` called outside the round asks no slot:
        a slot sees the pallet the next time it is asked, for a trigger of its own."""
        coordinator = self._coordinator
        order = coordinator._release_commitment(previous, mission, "replaced")
        if order is not None:
            coordinator._commit(mission.pallet, order, mission)

    def charging(self, agv: AGV) -> None:
        coordinator = self._coordinator
        fleet = coordinator.fleet_of("C")
        if agv.fleet is not fleet:
            return  # an A or B vehicle sent to charge keeps its queued missions; only a C vehicle's are revoked
        for mission in reversed(agv.queue):  # the last first: no follower's legs to check again
            if mission_type(mission.origin) == "C":
                fleet.revoke(mission)
        coordinator._end_dedication(agv, "charging")

    def concluded(self, mission: Mission) -> None:
        truck = mission.destination.holder
        if isinstance(truck, Truck):
            self._coordinator.loaded(truck)

    def departed(self, agv: AGV, node: Node) -> None:
        coordinator = self._coordinator
        area = coordinator.access_area(node)
        if area is not None:
            coordinator.raise_trigger(PlantTrigger.ROW_LEFT, area)
        aisle = coordinator.aisle_at(node)
        if aisle is not None:
            motion = agv.motion  # set before the departure is told
            target = None if motion is None else motion.get("to")
            if not isinstance(target, str) or coordinator.aisle_at(target) != aisle:
                coordinator.raise_trigger(PlantTrigger.AISLE_LEFT, aisle)
