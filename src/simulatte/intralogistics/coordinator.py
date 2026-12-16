"""The coordinator of an environment: its fleets, its transport requests and the decision round.

One :class:`Coordinator` per environment owns the :class:`~simulatte.intralogistics.control.Controller`, the fleets
and the open transport requests, and runs the decision round on ``env.at_settle``: once the physical updates of an
instant at which a trigger was raised are done, it asks the controller for decisions and applies each through the
fleets' commands before it asks for the next. It is also the object the traffic controller calls back, through
``Fleet.make_way``, to move an idle vehicle out of the way.
"""

from __future__ import annotations

import math
import re
import weakref
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, ClassVar, NoReturn, cast

from simulatte._wire import FrozenMap, freeze
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.environment import deferrable
from simulatte.events import Deltas
from simulatte.failures import Diagnosis, fail
from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.control import (
    Assign,
    Charge,
    Controller,
    InvalidDecision,
    ReplacePallet,
    Revoke,
    Send,
    Stay,
    Trigger,
    Wait,
    _register_coordinator,
    coordinator_of,
)
from simulatte.intralogistics.events import DecisionApplied, RequestClosed, RequestOpened
from simulatte.intralogistics import travel
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Holder, Pallet, Position, live_pallets
from simulatte.intralogistics.view import View, _idle

if TYPE_CHECKING:
    from collections.abc import Collection, Hashable, Sequence

    import simpy

    from simulatte.environment import Environment
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.parking import ParkingArea

__all__ = ["Coordinator", "TransportRequest"]


_COUNTS: weakref.WeakKeyDictionary[Environment, list[int]] = weakref.WeakKeyDictionary()
"""The next request number of each environment."""


def _next_id(env: Environment) -> str:
    count = _COUNTS.get(env)
    if count is None:
        count = _COUNTS[env] = [0]
    number = count[0]
    count[0] = number + 1
    return f"request-{number}"


@dataclass(eq=False)
class TransportRequest:
    """A pallet and a destination (a position, or a holder whose first suitable position will do) waiting for a
    vehicle. Opened by :meth:`Coordinator.request`; closed by the :class:`Assign` that serves it
    (`mission` is then its mission) or by :meth:`Coordinator.cancel`. A closed request stays closed: when its mission
    is revoked, a model that still wants the transport opens a new request. Its id is ``request-<n>``, counted from 0
    per environment. Its pallet cannot be removed while it is open (``remove_pallet`` raises ``ValueError``)."""

    id: str
    pallet: Pallet
    destination: Position | Holder
    opened_at: float
    mission: Mission | None = None
    _closed: bool = field(default=False, init=False, repr=False)

    @property
    def open(self) -> bool:
        """Whether the request waits for a vehicle."""
        return not self._closed


def _subject_id(subject: object) -> str | None:
    """A subject as the diagnosis names it: its id, the string itself, or its ``repr``."""
    if subject is None or isinstance(subject, str):
        return subject
    ident = getattr(subject, "id", None)
    return ident if isinstance(ident, str) else repr(subject)


def _key(trigger: StrEnum, subject: object) -> tuple[Hashable, ...]:
    """The key of a raised pair: the trigger as an enum member (two enums with equal values stay apart), the subject
    itself, or its identity when it cannot be hashed."""
    try:
        hash(subject)
    except TypeError:
        return (type(trigger), trigger.value, id(subject))
    return (type(trigger), trigger.value, subject)


def _kind(item: object) -> str:
    """The name of a decision's kind in ``decision.applied``: its class name in snake case."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", type(item).__name__).lower()


class Coordinator(Entity, kind="coordinator"):
    """The coordinator of an environment: fleets, transport requests and the decision round.

    Build it before activation, at most one per environment. Each fleet of `fleets` joins it (:meth:`add`). Its recorded
    state is ``requests``, the ids of the open transport requests in opening order. A request closed by an ``Assign``
    stays closed if the mission is later revoked.

    **Triggers.** :meth:`raise_trigger` records a pair ``(trigger, subject)`` once per round and makes a round follow at
    the current instant. At activation no vehicle trigger is raised; the requests opened and the pallets created before
    activation are raised at time 0.

    **The round** runs once the events of an instant are processed, at an instant at which a trigger was raised, and
    never after a failure of the run:

    1. :meth:`before_round` is called once. 2. ``controller.decide(view)`` is called and each item it yields is applied
    in turn, through :meth:`apply`, with ``decision.applied`` emitted. A ``Wait`` later than now schedules a ``TIMER``
    trigger at its time for the asking slot, one pending per slot, the earliest. ``decide`` is called again while a call
    applied a decision. A vehicle a ``Stay`` was applied for is left out of ``view.idle_vehicles`` until the decisions
    end. 3. In vehicle id order, every ready vehicle starts its next mission. 4. With a controller that decides rest, a
    vehicle raised ``VEHICLE_IDLE`` that is still idle on a service node from which the standard search finds a node
    fails the run (slot ``rest``, rule ``stay_on_service_node``). A vehicle whose last rest move ended at this instant
    without leaving its node is excepted: it is waiting to move. 5. Every vehicle raised ``VEHICLE_IDLE`` or
    ``MISSION_RETURNED`` that has nothing in progress is passed to its traffic controller's ``idle``.

    **Failures.** An :class:`~simulatte.intralogistics.control.InvalidDecision` fails the run with
    ``RunFailure("invalid_decision")``; its diagnosis names the slot, the decision, the rule and :meth:`inputs`. A
    ``Wait`` not later than now is invalid, rule ``wait_not_later``. More than `max_round_decisions` items in one round
    fail the run as ``stalled``, whether or not they changed anything.

    A layer above extends the round through :meth:`before_round`, :meth:`apply` and :meth:`inputs`. A traffic controller
    that controls occupancy calls :meth:`released`.

    Args:
        env: The environment, not yet activated.
        fleets: The fleets the coordinator takes, each given once.
        controller: The slots the round asks. Defaults to a :class:`~simulatte.intralogistics.control.Controller`
            without slots.
        max_round_decisions: The items one round may apply, an int of at least 1.
        name: The id of the coordinator; ``coordinator-<n>`` when not given.
        label: Optional display label; defaults to the id.

    Raises:
        RuntimeError: The environment is already activated.
        ValueError: The environment has a coordinator already, a fleet is given twice, or `max_round_decisions` is not
            an int of at least 1.
    """

    state_schema: ClassVar[StateSchema] = StateSchema({"requests": FieldSpec("str", collection="list")})

    def __init__(
        self,
        *,
        env: Environment,
        fleets: Sequence[Fleet],
        controller: Controller | None = None,
        max_round_decisions: int = 10_000,
        name: str | None = None,
        label: str | None = None,
    ) -> None:
        if env.activated:
            raise RuntimeError("Coordinator: a coordinator is built before activation")
        existing = coordinator_of(env)
        if existing is not None:
            raise ValueError(f"Coordinator: one coordinator per environment, and {existing.id} exists")
        if isinstance(max_round_decisions, bool) or not isinstance(max_round_decisions, int) or max_round_decisions < 1:
            raise ValueError(f"max_round_decisions must be an int of at least 1, got {max_round_decisions!r}")
        self.env = env
        self.controller: Controller = Controller() if controller is None else controller
        """The slots asked by the round."""
        self.max_round_decisions = max_round_decisions
        """The items one round may apply; one more fails the run as ``stalled``."""
        self._fleets: list[Fleet] = []
        self._requests: list[TransportRequest] = []
        self._raised: dict[tuple[Hashable, ...], tuple[StrEnum, object | None]] = {}
        self._in_round = False
        self._ending: tuple[tuple[StrEnum, object | None], ...] | None = None  # the round's pairs, while it ends
        self._wakeup: simpy.Event | None = None
        self._chains: dict[AGV, set[Node]] = {}  # the nodes each vehicle made way from in its current chain of moves
        self._making_way: dict[AGV, Node] = {}  # the origin of each make-way move in progress
        self._returned: dict[AGV, tuple[float, Node]] = {}  # make-way moves that ended where they started: time, node
        self._retries: dict[str, float] = {}  # the pending retry of each slot that answered a Wait: its time
        self._stayed: dict[AGV, None] = {}  # the vehicles a Stay was applied for in this round, until its decisions end
        self._kept: dict[AGV, frozenset[object] | None] = {}  # kept by a stock rest slot: what blocks it, None for any
        self._view = View(self, self._raised_pairs)
        fleets = tuple(fleets)
        for index, fleet in enumerate(fleets):  # checked before anything changes
            self._check_joining(fleet)
            if any(fleet is other for other in fleets[:index]):
                raise ValueError(f"Coordinator: {fleet.id} is given twice")
        env.entities.attach(self, name=name, label=label)
        _register_coordinator(env, self)
        for fleet in fleets:
            self.add(fleet)
        env.at_settle(self._settle, describe=self._describe)
        self._activated()

    @staticmethod
    def of(env: Environment) -> Coordinator | None:
        """The coordinator of `env`.

        Args:
            env: An environment.

        Returns:
            Its coordinator, or None if none was built.
        """
        return coordinator_of(env)

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the ids of the open requests, in opening order.

        Returns:
            The state, a mapping from field name to value, as events and traces record it.
        """
        return {"requests": [request.id for request in self._requests], "label": self.label}

    @property
    def fleets(self) -> tuple[Fleet, ...]:
        """The fleets of the coordinator, in the order they joined."""
        return tuple(self._fleets)

    @property
    def requests(self) -> tuple[TransportRequest, ...]:
        """The open transport requests, in opening order."""
        return tuple(self._requests)

    @property
    def view(self) -> View:
        """The read-only view the slots receive."""
        return self._view

    def add(self, fleet: Fleet) -> None:
        """Take `fleet`: its vehicles' triggers and make-way calls come here.

        Args:
            fleet: A fleet that has joined no coordinator.

        Raises:
            RuntimeError: The environment is already activated.
            TypeError: `fleet` is not a ``Fleet``.
            ValueError: The fleet has joined a coordinator already.
        """
        if self.env.activated:
            raise RuntimeError("Coordinator.add: a fleet joins before activation")
        self._check_joining(fleet)
        fleet._coordinator = self
        self._fleets.append(fleet)

    @staticmethod
    def _check_joining(fleet: Fleet) -> None:
        if not isinstance(fleet, Fleet):
            raise TypeError(f"Coordinator.add: a Fleet joins a coordinator, got {type(fleet).__name__}")
        if fleet._coordinator is not None:
            raise ValueError(f"Coordinator.add: {fleet.id} has joined a coordinator already")

    # Requests

    def request(self, pallet: Pallet, destination: Position | Holder) -> TransportRequest:
        """Open a transport request of `pallet` to `destination` (``request.opened``, ``REQUEST_OPENED``).

        Args:
            pallet: A pallet at a position, with no open request.
            destination: A position, or a holder: the slot that serves the request then chooses the position.

        Returns:
            The open request.

        Raises:
            ValueError: The pallet is not at a position or has an open request.
            TypeError: The destination is neither a position nor a holder.
        """
        if not isinstance(pallet.holder, Position):
            raise ValueError(f"request: {pallet.id} is not at a position")
        if pallet.request is not None:
            raise ValueError(f"request: {pallet.id} has the open request {pallet.request.id}")
        if not isinstance(destination, (Position, Holder)):
            raise TypeError(f"request: the destination is a position or a holder, got {type(destination).__name__}")
        env = self.env
        request = TransportRequest(_next_id(env), pallet, destination, float(env.now))
        pallet._request = request  # the pallet's mark of its open request, which the coordinator owns
        requests = self._requests
        requests.append(request)
        if env.wants(RequestOpened):
            env.emit(
                RequestOpened(
                    request=request.id,
                    pallet=pallet.id,
                    destination=destination.id,
                    deltas=Deltas.build().insert(self.id, "requests", len(requests) - 1, request.id).done(),
                )
            )
        self.raise_trigger(Trigger.REQUEST_OPENED, request)
        return request

    def cancel(self, request: TransportRequest) -> None:
        """Close the open `request` without a mission (``request.closed``, reason ``cancelled``).

        Args:
            request: A request that is open here.

        Raises:
            ValueError: The request is not open here.
        """
        if not any(request is open_ for open_ in self._requests):
            raise ValueError(f"cancel: {request.id} is not an open request of {self.id}")
        self._close(request, None, "cancelled")

    def _close(self, request: TransportRequest, mission: Mission | None, reason: str) -> None:
        request._closed = True
        request.mission = mission
        request.pallet._request = None  # a pallet has one open request at most: this one
        self._requests.remove(request)
        env = self.env
        if env.wants(RequestClosed):
            env.emit(
                RequestClosed(
                    request=request.id,
                    mission=None if mission is None else mission.id,
                    reason=reason,
                    deltas=Deltas.build().remove(self.id, "requests", request.id).done(),
                )
            )

    # Triggers

    def raise_trigger(self, trigger: StrEnum, subject: object | None = None) -> None:
        """Record `trigger` for the round at this instant and make the round follow.

        A pair of trigger and subject is recorded once per round. Raised from user code or from another settle callback,
        the trigger schedules one wake-up event at the current instant, so that a round follows; every such pass counts
        towards ``env.settle_limit``.

        Args:
            trigger: A member of any ``StrEnum``: a :class:`~simulatte.intralogistics.control.Trigger` or one of your
                own.
            subject: What the trigger is about (a vehicle, a request, a position), or None.
        """
        if not isinstance(trigger, StrEnum):
            raise TypeError(f"raise_trigger: a trigger is a StrEnum member, got {trigger!r}")
        key = _key(trigger, subject)
        if key not in self._raised:
            self._raised[key] = (trigger, subject)
        if (trigger is Trigger.VEHICLE_IDLE or trigger is Trigger.VEHICLE_READY) and isinstance(subject, AGV):
            origin = self._making_way.pop(subject, None)
            if origin is not None and subject.current_node == origin:
                self._returned[subject] = (float(self.env.now), origin)
        self._wake()

    def _raised_pairs(self) -> tuple[tuple[StrEnum, object | None], ...]:
        return tuple(self._raised.values())

    def released(self, agv: AGV, resources: Collection[object]) -> None:
        """Notice from a traffic controller that controls occupancy: it freed `resources` that `agv` held.

        A stock rest slot keeps a vehicle that must move and found no move, with the resources that block every way out
        of its node when they are known, else with none. For each kept vehicle other than `agv` whose resources meet
        `resources`, or that was kept with none, ``WAY_FREED`` is raised with that vehicle as subject, and the rest slot
        asks again for it in that instant's round. A kept vehicle is forgotten when it takes work through the
        coordinator; one commanded directly through its fleet stays kept until the slot decides it again.

        ``ReservationController`` calls it when it frees resources and when it ends a both-directions state. A traffic
        controller of your own that controls occupancy owes the same notice: without it, a kept vehicle is asked again
        only at a ``PLACE_FREED`` or its own ``VEHICLE_IDLE``.

        Args:
            agv: The vehicle that held the resources.
            resources: The nodes, segments and zones freed.
        """
        kept = self._kept
        if not kept:
            return
        gone: frozenset[object] | None = None
        for other, wanted in tuple(kept.items()):
            if other is agv:
                continue
            if wanted is not None:
                if gone is None:
                    gone = frozenset(resources)
                if wanted.isdisjoint(gone):
                    continue
            self.raise_trigger(Trigger.WAY_FREED, other)

    def _keep(self, agv: AGV) -> None:
        """Keep `agv`, which must move and got no move from the rest slot, until a release concerns it."""
        fleet = self._fleet_of(agv)
        self._kept[agv] = travel.blocked_ways(fleet.executor, agv)

    def _forget(self, agv: AGV) -> None:
        """`agv` takes work (an applied ``Assign``, ``Send`` or ``Charge``, a make-way move): it is no longer kept."""
        self._kept.pop(agv, None)

    def _wake(self) -> None:
        if self._wakeup is not None or self._in_round or not self.env.activated:
            return
        event = self._wakeup = self.env.timeout(0)
        event.callbacks.append(self._woken)

    def _woken(self, event: simpy.Event) -> None:
        self._wakeup = None

    @deferrable
    def _activated(self) -> None:
        """At activation, after the initializers: raise the pallets created before it, and wake the round for them and
        for the requests opened before it."""
        for pallet in live_pallets(self.env):
            self.raise_trigger(Trigger.PALLET_CREATED, pallet)
        if self._raised:
            self._wake()

    def _describe(self) -> dict[str, Any]:
        """What a ``stalled`` settle failure reports of the coordinator: its id and the raised triggers."""
        return {"coordinator": self.id, "triggers": self._triggers()}

    def _triggers(self) -> list[list[str | None]]:
        """The raised pairs as the diagnosis names them: those of the round, until its end has run."""
        ending = self._ending
        pairs = tuple(self._raised.values()) if ending is None else ending
        return [[trigger.value, _subject_id(subject)] for trigger, subject in pairs]

    # Hooks of a layer above (W49)

    def before_round(self) -> None:
        """Called once per round, before the first call of ``controller.decide``; here it does nothing. A layer above
        applies there the fixed rules that react to the instant."""

    def apply(self, item: object) -> tuple[str, ...]:
        """Validate and apply the decision `item` through the fleets' commands.

        - ``Assign``: a pallet with an open request is assigned only with that request, which must be open and name the
          same pallet and a destination equal to or holding the assigned position; then ``Fleet.assign``, and the
              request
          closes with the mission.
        - ``ReplacePallet``: a pallet with an open request is refused, since the mission serves no request of it; then
          ``Fleet.replace_pallet``.
        - ``Stay``: an idle vehicle, not on a service node from which the standard search finds a node, unless its last
          rest move ended at this instant without leaving its node. Nothing changes.
        - ``Revoke``, ``Send`` and ``Charge``: their fleet's command.

        Args:
            item: A decision.

        Returns:
            The ids that the ``decision.applied`` event names.

        Raises:
            InvalidDecision: With nothing changed, for a decision that breaks a rule: a rule of the fleet's command,
                ``request_mismatch``, ``request_closed``, ``not_idle`` or ``stay_on_service_node``.
            TypeError: `item` is not a decision.
        """
        if isinstance(item, Assign):
            agv = item.agv
            fleet = self._fleet_of(agv)
            request = item.request
            held = item.pallet.request
            if held is not None and held is not request:
                named = "no request" if request is None else request.id
                raise InvalidDecision(
                    "request_mismatch", f"{item.pallet.id} has the open request {held.id}; the Assign names {named}"
                )
            if request is not None:
                if not request.open or not any(request is open_ for open_ in self._requests):
                    raise InvalidDecision("request_closed", f"{request.id} is not an open request of {self.id}")
                destination = request.destination
                if request.pallet is not item.pallet or not (
                    destination is item.destination or destination is item.destination.holder
                ):
                    raise InvalidDecision(
                        "request_mismatch",
                        f"{request.id} moves {request.pallet.id} to {destination.id}, not {item.pallet.id} to "
                        f"{item.destination.id}",
                    )
            mission = fleet.assign(item.pallet, item.destination, agv, item.after)
            self._forget(agv)
            if fleet.moving(agv):  # the mission starts where the move comes to rest: the chain of moves ends
                self._end_chain(agv)
            subjects = (mission.id, agv.id, item.pallet.id, item.destination.id)
            if request is not None:
                mission.request = request
                self._close(request, mission, "assigned")
                subjects = (*subjects, request.id)
            return subjects
        if isinstance(item, Revoke):
            mission = item.mission
            self._fleet_of_mission(mission).revoke(mission)
            return (mission.id, mission.agv.id)
        if isinstance(item, ReplacePallet):
            mission = item.mission
            fleet = self._fleet_of_mission(mission)
            held = item.pallet.request
            if held is not None:
                raise InvalidDecision(
                    "request_mismatch", f"{item.pallet.id} has the open request {held.id}; a ReplacePallet names none"
                )
            fleet.replace_pallet(mission, item.pallet)
            return (mission.id, item.pallet.id)
        if isinstance(item, Send):
            self._fleet_of(item.agv).send(item.agv, item.target, item.purpose)
            self._forget(item.agv)
            return (item.agv.id, item.target.id)
        if isinstance(item, Charge):
            self._fleet_of(item.agv).charge(item.agv, item.station, item.until)
            self._forget(item.agv)
            return (item.agv.id, item.station.id)
        if isinstance(item, Stay):
            agv = item.agv
            if not _idle(self._fleet_of(agv), agv):  # idle, whether or not a Stay was applied for it in this round
                raise InvalidDecision("not_idle", f"{agv.id} is not idle")
            if self._stays_on_service_node(agv):
                raise InvalidDecision("stay_on_service_node", f"{agv.id} may not rest on {_node_id(agv)}")
            if self._in_round:  # left out of ``View.idle_vehicles`` until the round's decisions end
                self._stayed[agv] = None
            return (agv.id,)
        raise TypeError(f"apply: {item!r} is not a decision")

    def inputs(self, item: object) -> dict[str, Any]:
        """The inputs of the view that bear on `item`, for the diagnosis of an invalid decision.

        A layer above adds keys.

        Args:
            item: The decision that was refused.

        Returns:
            A mapping with the raised triggers (``triggers``, pairs of the trigger's value and the subject's id); for a
            decision about a vehicle ``vehicle``, ``node``, ``state``, ``level`` and ``queue``; for one about a pallet
            ``pallet`` and ``position``; for one with a destination ``destination`` and ``destination_state``; and the
            mission, target or station named.
        """
        found: dict[str, Any] = {"triggers": self._triggers()}
        mission = getattr(item, "mission", None)
        agv = getattr(item, "agv", None)
        pallet = getattr(item, "pallet", None)
        destination = getattr(item, "destination", None)
        if isinstance(mission, Mission):
            found["mission"] = mission.id
            agv = mission.agv if agv is None else agv
            pallet = mission.pallet if pallet is None else pallet
            destination = mission.destination if destination is None else destination
        if isinstance(agv, AGV):
            found["vehicle"] = agv.id
            found["node"] = _node_id(agv)
            found["state"] = agv.state.name
            found["level"] = agv.battery_level_now()
            found["queue"] = [queued.id for queued in agv.queue]
        if isinstance(pallet, Pallet):
            found["pallet"] = pallet.id
            holder = pallet.holder
            found["position"] = None if holder is None else holder.id
        if isinstance(destination, Position):
            found["destination"] = destination.id
            found["destination_state"] = destination.state.value
        for name in ("target", "station"):
            value = getattr(item, name, None)
            if value is not None:
                found[name] = _subject_id(value)
        return found

    # The round (design §5.5)

    def _settle(self) -> None:
        """The settle callback: the round, when a trigger was raised at this instant."""
        raised = self._raised
        if not raised:
            return
        self._in_round = True
        try:
            self.before_round()
            self._decide()
        finally:  # an exception that is not the run's failure leaves the coordinator able to wake again
            self._in_round = False
            self._stayed.clear()
        pairs = self._ending = tuple(raised.values())
        self._raised = {}
        try:
            self._end_round(pairs)
        finally:
            self._ending = None

    def _decide(self) -> None:
        """Ask the controller and apply its answers until a call applies nothing."""
        controller = self.controller
        view = self._view
        count = 0
        while True:
            applied = False
            answers = iter(controller.decide(view))
            while True:
                try:
                    item = next(answers)
                except StopIteration:
                    break
                except InvalidDecision as error:  # a helper slot asked through the view refused
                    self._invalid(None, error)
                count += 1
                if count > self.max_round_decisions:
                    self._stalled(count)
                if isinstance(item, Wait):
                    self._wait(item)
                    continue
                try:
                    subjects = self.apply(item)
                except InvalidDecision as error:
                    self._invalid(item, error)
                env = self.env
                if env.wants(DecisionApplied):
                    env.emit(
                        DecisionApplied(
                            coordinator=self.id,
                            slot=controller.asking,
                            decision=_kind(item),
                            subjects=tuple(subjects),
                            deltas=Deltas.EMPTY,
                        )
                    )
                applied = True
            if not applied:
                break

    def _end_round(self, pairs: tuple[tuple[StrEnum, object | None], ...]) -> None:
        """What follows the decisions: the ready vehicles start, the rest rule is checked and the idle vehicles are
        passed to their traffic controller (triggers raised from here on wake another round)."""
        view = self._view
        for agv in view.ready_vehicles():
            self._end_chain(agv)
            fleet = self._fleet_of(agv)
            fleet.executor.start(agv.queue[0])
        idle: dict[AGV, None] = {}
        returned: dict[AGV, None] = {}
        for trigger, subject in pairs:
            if trigger is Trigger.VEHICLE_IDLE and isinstance(subject, AGV):
                idle[subject] = None
            elif trigger is Trigger.MISSION_RETURNED and isinstance(subject, Mission):
                returned[subject.agv] = None
        if self.controller.decides_rest:
            still = set(view.idle_vehicles())
            for agv in sorted(idle, key=lambda vehicle: vehicle.id):
                if agv in still and self._stays_on_service_node(agv):
                    error = InvalidDecision(
                        "stay_on_service_node", f"{agv.id} was left idle on {_node_id(agv)}", slot="rest"
                    )
                    self._invalid(Stay(agv), error)
        for agv in sorted({**idle, **returned}, key=lambda vehicle: vehicle.id):
            fleet = agv.fleet
            if not isinstance(fleet, Fleet) or not any(fleet is owner for owner in self._fleets) or fleet.busy(agv):
                continue
            controller = fleet.traffic_controller
            controller.idle(agv)
            if (
                agv.state is AGVState.IDLE
                and not fleet.busy(agv)
                and not controller.view.waiting_on(agv)
                and not view.on_service_node(agv)
            ):
                self._chains.pop(agv, None)  # idle where it blocks no wait and may stay: its chain of moves ends

    def _stays_on_service_node(self, agv: AGV) -> bool:
        """Whether `agv` would stay on a service node it can leave: one from which the standard search finds a node,
        unless its last rest move ended at this instant without leaving its node (one sent now would end the same way):
        it is waiting to move, not resting by choice."""
        view = self._view
        return view.on_service_node(agv) and view.move_returned(agv) != "rest" and view.standard_target(agv) is not None

    def _wait(self, item: Wait) -> None:
        """A slot's ``Wait``: a ``TIMER`` trigger at `item.until` whose subject is the slot's name. A slot has one
        pending retry: when one is pending at or before `item.until` nothing is scheduled; an earlier one replaces it,
        and the later timer, which cannot be withdrawn, raises nothing when it fires."""
        env = self.env
        now = float(env.now)
        until = item.until
        if not until > now:
            self._invalid(item, InvalidDecision("wait_not_later", f"until {until!r} is not later than now, {now!r}"))
        if math.isinf(until):
            return
        slot = self.controller.asking
        pending = self._retries.get(slot)
        if pending is not None and pending <= until:
            return
        self._retries[slot] = until

        def timer(_: object) -> None:
            if self._retries.get(slot) != until:  # replaced by an earlier retry, which has fired or will
                return
            del self._retries[slot]
            self.raise_trigger(Trigger.TIMER, slot)

        delay = until - now
        while now + delay > until:
            delay = math.nextafter(delay, -math.inf)
        if now + delay == until:
            env.timeout(delay).callbacks.append(timer)
        else:  # `now + delay` cannot be `until`: a second step from just before it, by an exact difference, lands on it
            env.timeout(delay).callbacks.append(lambda _: env.timeout(until - env.now).callbacks.append(timer))

    def _invalid(self, item: object, error: InvalidDecision) -> NoReturn:
        """Fail the run with ``invalid_decision`` for `item` (None for an error raised while a slot was asked)."""
        slot = self.controller.asking if error.slot is None else error.slot
        agv = getattr(item, "agv", None)
        mission = getattr(item, "mission", None)
        if isinstance(mission, Mission) and agv is None:
            agv = mission.agv
        positions = [
            value.id
            for value in (getattr(item, "destination", None), getattr(getattr(item, "pallet", None), "holder", None))
            if isinstance(value, Position)
        ]
        diagnosis = Diagnosis(
            time=float(self.env.now),
            vehicles=(agv.id,) if isinstance(agv, AGV) else (),
            missions=(mission.id,) if isinstance(mission, Mission) else (),
            positions=tuple(positions),
            slot=slot,
            inputs=cast("FrozenMap", freeze(self.inputs(item))),
            decision=None if item is None else repr(item),
            rule=error.rule,
        )
        fail(self.env, "invalid_decision", f"the slot {slot} answered {self._answer(item, error)}: {error}", diagnosis)

    def _answer(self, item: object, error: InvalidDecision) -> str:
        """The answer the failure's message shows: the decision's ``repr``. A layer above whose helper slots are asked
        through the view shows a helper's answer when `error` was raised while a slot was asked (`item` None)."""
        return repr(item)

    def _stalled(self, count: int) -> NoReturn:
        diagnosis = Diagnosis(
            time=float(self.env.now),
            slot=self.controller.asking,
            detail=cast(
                "FrozenMap",
                freeze({"coordinator": self.id, "decisions": count, "max_round_decisions": self.max_round_decisions}),
            ),
        )
        fail(
            self.env,
            "stalled",
            f"{self.id}: {count} decisions in one round at time {self.env.now} (max_round_decisions is "
            f"{self.max_round_decisions})",
            diagnosis,
        )

    def _fleet_of(self, agv: AGV) -> Fleet:
        fleet = agv.fleet
        if not isinstance(fleet, Fleet) or not any(fleet is owner for owner in self._fleets):
            raise InvalidDecision("unknown_vehicle", f"{agv.id} is not a vehicle of a fleet of {self.id}")
        return fleet

    def _fleet_of_mission(self, mission: Mission) -> Fleet:
        fleet = mission.fleet
        if not any(fleet is owner for owner in self._fleets):
            raise InvalidDecision("unknown_mission", f"{mission.id} is not a mission of a fleet of {self.id}")
        return fleet

    # Make way (spec §7.9, §7.10 of 0.18.0)

    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Sequence[AGV] = ()) -> bool:
        """Move the idle `agv` out of the way of the waiting vehicles `concerned`.

        Without a target, the vehicle goes to the node of the standard search for an idle vehicle; when the search finds
        no node, a service node or a root of capacity above 1 is taken under the same rules. The move is ``Fleet.send``
        with purpose ``make_way``. A target that is the node of a parking area of the fleet reserves a place of the
        first area there with one available.

        No move is started:

        - for a vehicle that is not idle, has something in progress or a queued mission. Two exceptions may be moved: a
          vehicle standing still in ``CHARGING_WAIT`` with a charge, and one standing out the retry delay of a mission's
          give-up;
        - without a target, or for a target that is the vehicle's node, that the fleet's router cannot reach, or that is
            a
          parking node whose areas are all full;
        - when the vehicle's previous make-way move ended at the current time on the node it started from;
        - for a target from which no route leads to where a vehicle with decided work must go next (its queued charge,
            or
          a mission in its retry delay);
        - for a node the vehicle made way from in its current chain of moves, which bounds a chain by the number of
            nodes.

        The chain ends when the vehicle starts a mission or becomes idle where it blocks no wait and may stay.

        Args:
            agv: The idle vehicle that blocks.
            target: The node to move to; None for the node of the standard search.
            concerned: The waiting vehicles it blocks.

        Returns:
            Whether a move was started.
        """
        fleet = agv.fleet
        if not isinstance(fleet, Fleet) or not any(fleet is owner for owner in self._fleets):
            return False
        origin = agv.current_node
        if origin is None or self._cannot_make_way(fleet, agv):
            return False
        agv._fail_if_emptied(moving=True)  # an empty battery fails the run before a router by time finds no target
        if self._returned.get(agv) == (float(self.env.now), origin):
            return False
        left = self._chains.get(agv, set())
        if origin in left:  # the chain came back to a node it left: a move cut short would start again for ever
            return False
        host = fleet.executor
        if target is None:
            exclude = sorted(left, key=lambda node: node.id)
            for roomy in (False, True):  # the fallback: a service node or a root with room to spare
                while True:
                    target = travel.standard_target(
                        host, agv, concerned=concerned, idle=True, purpose="make_way", exclude=exclude, roomy=roomy
                    )
                    if target is None or host.reaches_next(agv, target):
                        break
                    exclude.append(target)  # no route from there to where the vehicle must go next
                if target is not None:
                    break
            if target is None:
                return False
        elif target in left or not host.reaches_next(agv, target):
            return False
        if target == origin:
            return False
        goal: Node | ParkingArea | None = target
        areas = [area for area in fleet.parking_areas if area.node == target]
        if areas:
            goal = next((area for area in areas if area.available > 0), None)
            if goal is None:
                return False
        try:
            fleet.send(agv, goal, "make_way")
        except InvalidDecision:  # the checks above leave one refusal: a target the router cannot reach
            return False
        self._forget(agv)
        self._chains.setdefault(agv, set()).add(origin)
        self._making_way[agv] = origin
        return True

    @staticmethod
    def _cannot_make_way(fleet: Fleet, agv: AGV) -> bool:
        """Whether `agv` is refused a make-way move: a vehicle that is not ``IDLE`` or has
        something in progress or a queued mission (a ready vehicle). Two exceptions may be moved: a vehicle standing
        still in ``CHARGING_WAIT`` with a charge (its request queued, or its travel given up with its place reserved),
        whatever its queue, and a vehicle standing out the retry delay of a mission's give-up, whose mission is
        back at the head of its queue."""
        if agv.state is AGVState.CHARGING_WAIT and fleet.executor.waiting_to_charge(agv):
            return False
        if fleet.delayed(agv):
            return fleet.busy(agv)
        if agv.queue:
            return True
        if agv.state is AGVState.IDLE:
            return fleet.busy(agv)
        return True

    def _end_chain(self, agv: AGV) -> None:
        """`agv` starts a mission: its chain of make-way moves ends."""
        self._chains.pop(agv, None)
        self._making_way.pop(agv, None)


def _node_id(agv: AGV) -> str | None:
    node = agv.current_node
    return None if node is None else node.id
