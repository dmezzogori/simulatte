"""The plant's mission rules: its checks inside the fleets' commands and its notifications after them (companion F-02,
F-04, F-06, F-08, F-10, C-03, K-06; design §6.3, W25, W49).

The checks sit inside the fleet's command transaction, so they hold whoever calls a command: a slot through the round,
or user code calling ``fleet.assign`` directly. A refusal raises ``InvalidDecision`` with the rule's name and nothing
changes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from simulatte.intralogistics.fleet import MissionRules
from simulatte.intralogistics.pallet import Position
from simulatte.intralogistics.plant.control import PlantTrigger
from simulatte.intralogistics.rack import Rack
from simulatte.intralogistics.stand import Stand
from simulatte.intralogistics.staging import StagingArea

if TYPE_CHECKING:
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.fleet import Fleet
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
    - ``not_a_rack_slot`` (F-08, K-06): an A mission whose destination is not a slot of the plant's racks.

    A pallet whose holder gives no type (C-03; a pallet in a truck is refused ``no_pick_up`` before) is not checked.

    ``revoked`` raises ``MISSION_REVOKED`` with the mission as subject (F-10, E-08).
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
        return None

    def revoked(self, mission: Mission) -> None:
        coordinator = self._coordinator
        if coordinator is not None:
            coordinator.raise_trigger(PlantTrigger.MISSION_REVOKED, mission)
