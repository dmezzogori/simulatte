"""The control of the fleet layer: the triggers of a decision round and the error of an invalid decision (design §5.3
to §5.5).

A command of a :class:`~simulatte.intralogistics.fleet.Fleet` validates completely before it changes anything; a failed
check raises :class:`InvalidDecision` with the name of the rule it breaks, one of :data:`RULES`. The coordinator's
decision round, its decisions, slots and controller are added to this module by the coordinator layer.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = ["RULES", "InvalidDecision", "Trigger", "register_rules"]


class Trigger(StrEnum):
    """What makes the coordinator run a decision round at an instant (W27).

    ``POSITION_FILLED``: a position becomes occupied, subject the position. ``PLACE_FREED``: a parking or station place
    is freed or released, subject the area or the station. ``TRUCK_ARRIVED``: raised by a truck, subject the truck. A
    layer above defines its own ``StrEnum`` of triggers; the coordinator accepts a member of any.
    """

    REQUEST_OPENED = "request_opened"
    PALLET_CREATED = "pallet_created"
    POSITION_FREED = "position_freed"
    POSITION_FILLED = "position_filled"
    VEHICLE_IDLE = "vehicle_idle"
    VEHICLE_READY = "vehicle_ready"
    MISSION_RETURNED = "mission_returned"
    PLACE_FREED = "place_freed"
    TRUCK_ARRIVED = "truck_arrived"
    TIMER = "timer"


class InvalidDecision(Exception):
    """A command refused: `rule` names the rule the decision breaks (one of :data:`RULES`), `message` says how.

    `slot` names the decision slot that took the decision, when a helper slot asked through the view raised it; the
    round prefers it to the slot it asked. Nothing changed when it is raised.

    ``args`` is ``(rule, message, slot)``, and a third positional argument is taken as the slot, so that the copy SimPy
    makes when it re-raises a failed process, ``type(exc)(*exc.args)``, keeps all three (and so does a pickle).
    """

    def __init__(self, rule: str, message: str, *rebuilt: str | None, slot: str | None = None) -> None:
        if len(rebuilt) > 1 or (rebuilt and slot is not None):
            raise TypeError("InvalidDecision(rule, message, *, slot=None): the slot is given once")
        if rebuilt:
            slot = rebuilt[0]
        super().__init__(rule, message, slot)
        self.rule = rule
        self.message = message
        self.slot = slot

    def __str__(self) -> str:
        return f"{self.rule}: {self.message}"


_FLEET_RULES = (
    "unknown_vehicle",
    "pallet_not_at_position",
    "pallet_taken",
    "same_position",
    "holder_retired",
    "destination_not_free",
    "incompatible",
    "vehicle_charging",
    "vehicle_busy",
    "queue_order",
    "unreachable",
    "unknown_mission",
    "mission_started",
    "same_node",
    "parking_full",
    "target_is_service_node",
    "no_battery",
    "unknown_station",
    "invalid_level",
    "level_reached",
)
"""The rules of the fleet's commands."""

_ROUND_RULES = ("stay_on_service_node", "wait_not_later", "request_closed", "request_mismatch", "not_idle")
"""The rules of the coordinator's decision round."""

RULES: frozenset[str] = frozenset((*_FLEET_RULES, *_ROUND_RULES))
"""Every rule name a command or the decision round may raise; :func:`register_rules` adds a layer's own. Read it as
``control.RULES``: a registration replaces the set."""


def register_rules(names: Iterable[str]) -> None:
    """Add `names` to :data:`RULES`, for the holders and rules of a layer above; a name registered twice is a no-op.

    Raises `ValueError`, adding nothing, for a name that is not a non-empty string.
    """
    global RULES
    added = tuple(names)
    for name in added:
        if not isinstance(name, str) or not name:
            raise ValueError(f"register_rules: a rule name is a non-empty string, got {name!r}")
    RULES = RULES | frozenset(added)
