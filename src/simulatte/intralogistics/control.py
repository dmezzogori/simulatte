"""The control of the fleet layer: the triggers of a decision round, the decisions a slot answers, the slots and the
controller that bundles them, and the error of an invalid decision.

A command of a :class:`~simulatte.intralogistics.fleet.Fleet` validates completely before it changes anything; a failed
check raises :class:`InvalidDecision` with the name of the rule it breaks, one of :data:`RULES`. The decision round of
the :class:`~simulatte.intralogistics.coordinator.Coordinator` asks its :class:`Controller` for decisions and applies
each one through the fleets' commands before it asks for the next.
"""

from __future__ import annotations

import weakref
from dataclasses import dataclass, fields
from enum import StrEnum
from typing import TYPE_CHECKING, Any, ClassVar, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.charging import ChargingStation
    from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
    from simulatte.intralogistics.fleet import SendPurpose
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.mission import Mission
    from simulatte.intralogistics.pallet import Pallet, Position
    from simulatte.intralogistics.parking import ParkingArea
    from simulatte.intralogistics.view import View

__all__ = [
    "RULES",
    "Assign",
    "Charge",
    "Charging",
    "Controller",
    "Decision",
    "Dispatch",
    "InvalidDecision",
    "ReplacePallet",
    "Rest",
    "Revoke",
    "Send",
    "Stay",
    "Trigger",
    "Wait",
    "register_rules",
]


class Trigger(StrEnum):
    """What makes the coordinator run a decision round at an instant.

    ``POSITION_FILLED``: a position becomes occupied, subject the position. ``PLACE_FREED``: a parking or station place
    is freed or released, subject the area or the station. ``WAY_FREED``: another vehicle released what blocks a vehicle
    that a stock rest slot keeps (it must move and found no move; ``Coordinator.released``), subject the kept
    vehicle; only the stock rest slots listen to it. ``TRUCK_ARRIVED``: raised by a truck, subject the truck. A layer
    above defines its own ``StrEnum`` of triggers; the coordinator accepts a member of any.
    """

    REQUEST_OPENED = "request_opened"
    PALLET_CREATED = "pallet_created"
    POSITION_FREED = "position_freed"
    POSITION_FILLED = "position_filled"
    VEHICLE_IDLE = "vehicle_idle"
    VEHICLE_READY = "vehicle_ready"
    MISSION_RETURNED = "mission_returned"
    PLACE_FREED = "place_freed"
    WAY_FREED = "way_freed"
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


# ----------------------------------------------------------------------------------------------------------
# Decisions
# ----------------------------------------------------------------------------------------------------------


def _shown(value: object) -> str:
    """A field of a decision as its ``repr`` shows it: the id of a pallet, position, vehicle, mission, request, node,
    area or station, the ``repr`` of anything else (numbers, strings, None)."""
    ident = getattr(value, "id", None)
    return repr(ident if isinstance(ident, str) else value)


class _Shown:
    """The ``repr`` of a decision: its class and its fields, each object by its id, so that a diagnosis that records it
    is the same in every run."""

    __slots__ = ()

    def __repr__(self) -> str:
        shown = ", ".join(f"{field.name}={_shown(getattr(self, field.name))}" for field in fields(cast("Any", self)))
        return f"{type(self).__name__}({shown})"


@dataclass(frozen=True, repr=False)
class Assign(_Shown):
    """Confirm a mission of `agv` that moves `pallet` to `destination` after `after` (``Fleet.assign``); with
    `request`, the open transport request it serves, which it closes."""

    pallet: Pallet
    destination: Position
    agv: AGV
    after: Mission | None = None
    request: TransportRequest | None = None


@dataclass(frozen=True, repr=False)
class Revoke(_Shown):
    """Revoke the confirmed `mission` (``Fleet.revoke``)."""

    mission: Mission


@dataclass(frozen=True, repr=False)
class ReplacePallet(_Shown):
    """Give the confirmed `mission` the pallet `pallet` (``Fleet.replace_pallet``)."""

    mission: Mission
    pallet: Pallet


@dataclass(frozen=True, repr=False)
class Send(_Shown):
    """Move `agv` without a pallet to `target` for `purpose` (``Fleet.send``)."""

    agv: AGV
    target: Node | ParkingArea | ChargingStation
    purpose: SendPurpose = "rest"


@dataclass(frozen=True, repr=False)
class Charge(_Shown):
    """Charge `agv` at `station` to `until` of its capacity (``Fleet.charge``)."""

    agv: AGV
    station: ChargingStation
    until: float = 1.0


@dataclass(frozen=True, repr=False)
class Stay(_Shown):
    """Leave the idle `agv` where it stands; illegal on a service node from which the standard search finds a way off
    (rule ``stay_on_service_node``), unless the vehicle's last rest move ended at this instant without leaving its node
    (``View.move_returned`` is ``"rest"``): then it is waiting to move, not resting by choice, and staying is legal
    for that instant only. Once applied in a round, the vehicle is left out of ``View.idle_vehicles`` until the
    round's decisions end, so that a slot without memory of its answers stops asking about it; the next round sees it
    idle again."""

    agv: AGV


@dataclass(frozen=True, repr=False)
class Wait(_Shown):
    """Ask the slot again at `until`, later than now (a ``TIMER`` trigger whose subject is the slot's name). A slot has
    one pending retry: a ``Wait`` answered while an earlier retry of the same slot is pending schedules nothing, and
    the slot is asked again at the earlier time."""

    until: float


Decision = Assign | Revoke | ReplacePallet | Send | Charge | Stay
"""What a slot may decide; the round applies it through the fleets' commands."""


# ----------------------------------------------------------------------------------------------------------
# Slots and the controller
# ----------------------------------------------------------------------------------------------------------


class Dispatch(Protocol):
    """Which vehicle carries which open transport request; asked when a trigger of `listens` was raised. A ``Wait``
    answered while an earlier retry of the slot is pending schedules nothing: the slot is asked again at the earlier
    time."""

    listens: frozenset[StrEnum]

    def decide(self, view: View) -> Assign | Wait | None: ...


class Rest(Protocol):
    """What an idle vehicle does: stay, or go where; asked when a trigger of `listens` was raised. A ``Wait`` answered
    while an earlier retry of the slot is pending schedules nothing: the slot is asked again at the earlier time."""

    listens: frozenset[StrEnum]

    def decide(self, view: View) -> Send | Stay | Wait | None: ...


class Charging(Protocol):
    """Whether a vehicle goes to charge now, where and up to which level; asked when a trigger of `listens` was
    raised. A ``Wait`` answered while an earlier retry of the slot is pending schedules nothing: the slot is asked
    again at the earlier time."""

    listens: frozenset[StrEnum]

    def decide(self, view: View) -> Charge | Wait | None: ...


def _listening(slot: Any, name: str, raised: tuple[tuple[StrEnum, object | None], ...]) -> bool:
    """Whether `slot`, named `name`, listens to a raised trigger, or is the subject of a raised ``TIMER``. Triggers are
    compared as enum members, so that members of two enums with equal values stay apart."""
    listens = slot.listens
    for trigger, subject in raised:
        if trigger is Trigger.TIMER and subject == name:
            return True
        if any(trigger is member for member in listens):
            return True
    return False


class Controller:
    """The slots of the decision round: `charging`, `dispatch` and `rest`, any of them None.

    :meth:`decide` asks, in this order, charging, dispatch and rest; a slot is asked when it listens to a raised
    trigger, or when its name is the subject of a raised ``TIMER`` (its own :class:`Wait`), until it answers None or a
    ``Wait``. Each answer is yielded before the next question, so the round applies it first and the next question
    sees its effect through the view. :attr:`asking` names the slot being asked; the round reports it with each
    decision it applies and in the diagnosis of an invalid one.

    A user who decides jointly subclasses it, overrides :meth:`decide` to yield or return decisions, and sets
    :attr:`asking` to the name the round should report.

    A charged vehicle holds its station's place, and takes no new mission, until it leaves the station's node: leaving
    is the rest slot's decision (the stock rest slots move it off), so a model with charging and no rest slot keeps its
    charged vehicles on their stations until a mission queued for them starts, or until something else moves it off
    the station's node. Under free flow, or a traffic policy that asks for no make-way move (``WaitOnly``), nothing
    does: the vehicle is never idle again, the stock dispatch slots never give it a mission, it stands on its station
    to the end and nothing fails the run. Under a traffic controller that asks for make-way moves
    (``ReservationController`` with ``StandardTrafficPolicy``), a vehicle whose wait it blocks has it make way: it
    leaves the station's node and is idle again. A vehicle with idle power that stood there until its battery emptied
    then fails the run with ``battery_depleted`` at that make-way request. The coordinator accepts such a controller
    (a model may move its charged vehicles with fleet commands of its own); give it a rest slot unless that is meant.

    Args:
        charging: The charging slot, or None.
        dispatch: The dispatch slot, or None.
        rest: The rest slot, or None.
    """

    _slot_names: ClassVar[tuple[str, ...]] = ("charging", "dispatch", "rest")
    """The attributes that hold the slots, in the order they are asked; a layer above names its own."""

    def __init__(
        self, *, charging: Charging | None = None, dispatch: Dispatch | None = None, rest: Rest | None = None
    ) -> None:
        self.charging = charging
        self.dispatch = dispatch
        self.rest = rest
        self.asking = "controller"
        """The slot being asked: ``"charging"``, ``"dispatch"`` or ``"rest"``; a joint controller sets its own name."""

    @property
    def decides_rest(self) -> bool:
        """Whether the controller decides where idle vehicles rest: then a vehicle left idle on a service node from
        which the standard search finds a way off fails the round (rule ``stay_on_service_node``; not a vehicle whose
        last rest move ended at this instant without leaving its node, ``View.move_returned``). True when the rest
        slot is set; a joint controller may override it."""
        return self.rest is not None

    def decide(self, view: View) -> Iterator[Decision | Wait]:
        """Ask the slots that listen to a raised trigger, in the order charging, dispatch, rest.

        Each decision is yielded before the slot is asked again, so that the coordinator applies it first.

        Args:
            view: The coordinator's view.

        Yields:
            The decisions and ``Wait`` answers of the slots.
        """
        for name in self._slot_names:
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


# ----------------------------------------------------------------------------------------------------------
# The coordinator of an environment
# ----------------------------------------------------------------------------------------------------------


_COORDINATORS: weakref.WeakKeyDictionary[Environment, weakref.ref[Coordinator]] = weakref.WeakKeyDictionary()
"""The coordinator of each environment that has one, held weakly (the environment's registry holds it)."""


def coordinator_of(env: Environment) -> Coordinator | None:
    """The coordinator built for `env`, or None."""
    held = _COORDINATORS.get(env)
    return None if held is None else held()


def _register_coordinator(env: Environment, coordinator: Coordinator) -> None:
    _COORDINATORS[env] = weakref.ref(coordinator)


def check_caller(env: Environment, caller: str, action: str) -> None:
    """Refuse a change of the model that a subscriber makes, whoever listens. Its events could not be emitted while the
    bus delivers another, so it would stop half applied as soon as anybody listened to them. The commands of a fleet
    and the calls by which a model changes its pallets, trucks and requests start with this check."""
    if env.bus.delivering:
        raise RuntimeError(
            f"{caller}: a subscriber only observes and cannot {action}; do it from a callback of env.at_settle, which "
            "runs at the end of the instant"
        )


def raise_on(env: Environment, trigger: StrEnum, subject: object | None = None) -> None:
    """Raise `trigger` with `subject` on the coordinator of `env`; nothing without one. The positions and the pallets
    raise their triggers this way (``PALLET_CREATED``, ``POSITION_FREED``, ``POSITION_FILLED``)."""
    coordinator = coordinator_of(env)
    if coordinator is not None:
        coordinator.raise_trigger(trigger, subject)
