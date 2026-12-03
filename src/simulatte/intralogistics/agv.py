from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING, Any, ClassVar, NoReturn, cast

from simulatte._wire import FrozenMap, freeze, wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.failures import Diagnosis, fail
from simulatte.layout.binding import ComponentKind, node_input, pending, register_kind
from simulatte.layout.errors import LayoutNotReady
from simulatte.intralogistics.battery import Battery, Depleted
from simulatte.intralogistics.events import AgvBatteryChanged, AgvPlaced, AgvStateChanged

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from simulatte.environment import Environment
    from simulatte.intralogistics.fleet import Fleet, FleetCoordinator
    from simulatte.intralogistics.mission import Mission
    from simulatte.events import DeltaBuilder
    from simulatte.intralogistics.graph import Node, NodeBinding
    from simulatte.intralogistics.network import ClaimItem
    from simulatte.intralogistics.order import TransferOrder
    from simulatte.intralogistics.pallet import Pallet, Position
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.speed import SpeedProfile
    from simulatte.intralogistics.traffic import Blocker
    from simulatte.rng import SamplerDescription
    from simulatte.layout.refs import NodeRef, PortRef


class AGVState(Enum):
    """The exclusive states of a vehicle (design §5.7); its durations sum to the observed time.

    ``UNLOADED_TRAVEL`` and ``LOADED_TRAVEL`` are travels without and with a load, whatever their purpose (a mission, a
    move to park, to charge or out of the way); ``SERVICE`` is a pick-up or a drop-off; ``TRAFFIC_WAIT`` a wait for a
    traffic claim (the travel executor enters it when a claim leaves the vehicle waiting); ``OPERATIONAL_WAIT`` a
    started mission waiting for something that is not traffic; ``CHARGING_WAIT`` a wait for a place at a charging
    station; ``CHARGING`` the charge itself; ``IDLE`` none of these.
    """

    IDLE = auto()
    UNLOADED_TRAVEL = auto()
    LOADED_TRAVEL = auto()
    SERVICE = auto()
    TRAFFIC_WAIT = auto()
    OPERATIONAL_WAIT = auto()
    CHARGING_WAIT = auto()
    CHARGING = auto()


BUSY_STATES = frozenset(
    {
        AGVState.UNLOADED_TRAVEL,
        AGVState.LOADED_TRAVEL,
        AGVState.SERVICE,
        AGVState.TRAFFIC_WAIT,
        AGVState.OPERATIONAL_WAIT,
    }
)
"""The states that count as utilized (:meth:`AGV.utilization`)."""

_UNPOWERED = frozenset({AGVState.CHARGING})
"""The states in which idle power does not drain: the charge only. A vehicle waiting for a place at a station
(``CHARGING_WAIT``) may stand anywhere for any time, so its idle power drains as in any other state."""


def _always(item: Pallet | Position) -> bool:
    return True


@dataclass(frozen=True)
class LiftSpeeds:
    """The vertical speeds of a vehicle type that lifts, in m/s, each finite and positive (``ValueError``
    otherwise): up and down, with and without a pallet on board."""

    up_loaded: float
    up_unloaded: float
    down_loaded: float
    down_unloaded: float

    def __post_init__(self) -> None:
        for name in ("up_loaded", "up_unloaded", "down_loaded", "down_unloaded"):
            value = getattr(self, name)
            if not (isinstance(value, (int, float)) and math.isfinite(value) and value > 0):
                raise ValueError(f"LiftSpeeds: {name} must be finite and positive, got {value!r}")


@dataclass(frozen=True)
class AGVType:
    """The settings shared by the AGVs of one kind: speed profile, battery, capacities, load and unload times, the
    vehicle's size (``length``, ``width``, ``min_gap``) and its turning and idle-power models.

    ``battery_capacity=None`` switches the battery off (design W41): ``AGV.battery`` is None, nothing drains, the
    ``battery`` and ``battery_capacity`` fields of the vehicle's state are null and a fleet refuses to charge it.
    """

    name: str
    speed_profile: SpeedProfile
    battery_capacity: float | None
    weight_capacity: float
    volume_capacity: float
    compatibility_fn: Callable[[Any], bool] = field(default=lambda sku: True)
    depletion_fn: Callable[[float, float, float], float] | None = None
    """Energy for ``(distance, load_weight, speed)``; None for one unit per unit of distance. The travel executor drains
    it at the end of each arc, at the arc's average speed; an energy that is negative or NaN raises ``ValueError``
    naming the arc. It must be pure (the same arguments give the same energy,
    and nothing else changes): the charger choice of the fleet coordinator calls it for arcs that are not travelled."""
    recharge_fn: Callable[[float, float], float] | None = None
    low_battery_threshold: float = 0.2
    critical_battery_threshold: float = 0.05
    load_time: SamplerDescription[float] | float | Callable[[], float] = 0.0
    """Load duration: a distribution description or a number (managed), or a zero-argument callable (opaque).

    Each AGV binds it to its own stream ``<agv id>/load`` when it attaches.
    """
    unload_time: SamplerDescription[float] | float | Callable[[], float] = 0.0
    """Unload duration, like :attr:`load_time`, bound to the stream ``<agv id>/unload``."""
    length: float | None = None
    """Length of the vehicle; ``ReservationController`` requires it (spec §6.6). It is also the vehicle's size along
    its heading in the layout (:attr:`size`): ``None`` and ``0`` count as not declared there, and the vehicle keeps
    the default 1 x 1 m placement footprint."""
    width: float | None = field(default=None, kw_only=True)
    """Width of the vehicle, finite and >= 0, keyword-only; descriptive, no component reads it. With a positive
    :attr:`length` it is the depth of the vehicle's placement footprint (:attr:`size`); ``None`` and ``0`` count as not
    declared, and the depth is then half the length. Without a length it is not used."""
    min_gap: float = 0.0
    """Distance kept to the vehicle ahead; the extent of the vehicle is ``length + min_gap``."""
    corner_speed: Callable[[float], float] | None = None
    """The speed cap through a node, from the heading change there in radians (``[0, pi]``, spec §9.4). 0 is a stop
    at the node, infinity no cap; negative and NaN values raise ``ValueError``. It acts on profiles with limits. It must
    be pure: the planner and :class:`~simulatte.intralogistics.routing.FastestRouter` call it for turns that are not
    on the route finally travelled."""
    turn_time: Callable[[float], float] | None = None
    """The time the vehicle waits at rest on a node before it leaves, from the heading change there in radians
    (``[0, pi]``, spec §9.4). A positive value stops the vehicle at the node; negative, NaN and infinite values raise
    ``ValueError``. It must be pure: :class:`~simulatte.intralogistics.routing.FastestRouter` calls it for turns that
    are not on the route finally travelled."""
    idle_power: float = 0.0
    """Energy drained per unit time in every state except ``CHARGING`` (spec §9.5), waiting for a place at a station
    included; finite and >= 0, else ``ValueError``. It accrues lazily (:meth:`AGV.accrue_idle_power`): no timer wakes
    an idle AGV. With the default 0, or without a battery, nothing is accounted, emitted or computed."""
    compatible: Callable[[Pallet | Position], bool] = field(default=_always, kw_only=True)
    """Whether a vehicle of the type may carry a pallet, and serve a position (the fleet asks it with the pallet and
    with the destination of a mission); keyword-only, by default always. It must be pure."""
    lift: LiftSpeeds | None = field(default=None, kw_only=True)
    """The vertical speeds of a type that lifts, read by holders whose positions are above the floor; None, the
    default, for a type that cannot lift."""

    def __post_init__(self) -> None:
        if self.length is not None and not (math.isfinite(self.length) and self.length >= 0):
            raise ValueError(f"AGVType {self.name!r}: length must be finite and >= 0, got {self.length}")
        if self.width is not None and not (math.isfinite(self.width) and self.width >= 0):
            raise ValueError(f"AGVType {self.name!r}: width must be finite and >= 0, got {self.width}")
        if not (math.isfinite(self.min_gap) and self.min_gap >= 0):
            raise ValueError(f"AGVType {self.name!r}: min_gap must be finite and >= 0, got {self.min_gap}")
        if not (math.isfinite(self.idle_power) and self.idle_power >= 0):
            raise ValueError(f"AGVType {self.name!r}: idle_power must be finite and >= 0, got {self.idle_power}")

    @property
    def size(self) -> tuple[float, float] | None:
        """``(length, width)`` of the vehicle's placement footprint, or None when the type declares no length.

        A length of ``None`` or ``0`` is not declared (no size: the footprint stays 1 x 1 m); a width of ``None`` or
        ``0`` with a positive length gives half the length (studio map spec §6.1), or the length itself when half of
        it rounds to 0. The layout writes it to the vehicle's target in the bundle."""
        if not self.length:
            return None
        length = float(self.length)
        return (length, float(self.width) if self.width else length / 2 or length)


class AGV(Entity, kind="agv"):
    """An automated guided vehicle.

    Its id is ``agv_id`` when given, otherwise ``agv-<n>`` in attachment order; :attr:`agv_id` is an alias of
    :attr:`id`. Setting :attr:`current_node` keeps the ``agvs`` lists of the node bindings up to date and emits
    ``agv.placed``; movement along the graph goes through the fleet coordinator, which emits the ``agv.move_*``
    events. :meth:`transition_to` is the only writer of the state and emits ``agv.state_changed``.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "node": FieldSpec("str", nullable=True),
            "state": FieldSpec("str"),
            "battery": FieldSpec("float", nullable=True),
            "load": FieldSpec("int", nullable=True, collection="map"),
            "pallet": FieldSpec("str", nullable=True),
            "mission": FieldSpec("map", nullable=True),
            "queue": FieldSpec("str", collection="list"),
            "order": FieldSpec("str", nullable=True),
            "motion": FieldSpec("map", nullable=True),
            "fleet": FieldSpec("str", nullable=True),
            "heading": FieldSpec("float", nullable=True),
            "wait": FieldSpec("map", nullable=True),
            "route": FieldSpec("map", nullable=True),
            "battery_capacity": FieldSpec("float", nullable=True),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        agv_type: AGVType,
        agv_id: str | None = None,
        initial_node: NodeRef | PortRef | None = None,
        label: str | None = None,
    ) -> None:
        self.env = env
        self.agv_type = agv_type
        self._current_node, self._pending_node = node_input(
            env, initial_node, component="AGV", parameter="initial_node", optional=True
        )
        node = self._current_node
        self.current_load: dict[SKU, int] | None = None
        self.pallet: Pallet | None = None
        """The pallet on board, or None. Set and cleared by the library as a pallet moves (``pallet.moved``)."""
        self.mission: Mission | None = None
        """The mission in progress, or None. Set and cleared by the vehicle's fleet (``mission.started``,
        ``mission.concluded``, a give-up)."""
        self.queue: tuple[Mission, ...] = ()
        """The confirmed missions not started, in the order they will start. Set by the vehicle's fleet."""
        self.fleet: FleetCoordinator | Fleet | None = None
        """The fleet that took this AGV (owner field, spec §5.2)."""
        self.order: TransferOrder | None = None
        """The order of the AGV's current mission."""
        self.motion: FrozenMap | None = None
        """The active movement segment ``{from, to, t_start, t_end, description}`` (spec §6.5), or None."""
        self.heading: float | None = None
        """The direction of the last arc traversed, in radians (``atan2`` of its chord, spec §9.4); None after
        placement."""
        # The open traffic wait and the route of the travel under way (studio map spec §6.2), as the objects the
        # controller and the travel executor already hold: :attr:`wait` and :attr:`route` turn them into wire values
        # only when read, so a run that nothing observes keeps them at no cost beyond the assignment.
        self._wait: tuple[float, str, Sequence[ClaimItem], Sequence[Blocker]] | None = None
        self._route: tuple[Sequence[Node], str] | None = None
        self._route_over = False  # the travel ended without an event to clear the route: the next state change does
        self._route_from = 0  # the position in the route of the node the travel has reached (diagnoses only)
        self._waited_from: AGVState | None = None  # the state a traffic wait under way was entered from
        capacity = agv_type.battery_capacity
        self._battery_capacity = None if capacity is None else wire_float(capacity)
        """The type's battery capacity, a constant of the state written once in the initial state (studio map §6.4);
        None without a battery."""

        self.battery: Battery | None = (
            None
            if capacity is None
            else Battery(
                capacity=capacity,
                depletion_fn=agv_type.depletion_fn,
                recharge_fn=agv_type.recharge_fn,
                low_threshold=agv_type.low_battery_threshold,
                critical_threshold=agv_type.critical_battery_threshold,
            )
        )
        """The battery, or None for a type whose battery is switched off (``battery_capacity=None``, W41)."""

        self._state = AGVState.IDLE
        self._state_entered_at: float = env.now
        self._accrued_at: float = env.now
        """The time up to which idle power has been accounted (:meth:`accrue_idle_power`)."""
        self.state_durations: dict[AGVState, float] = {s: 0.0 for s in AGVState}

        env.entities.attach(self, name=agv_id, label=label)
        self._load_time = env.bind(agv_type.load_time, kind="scalar", stream=f"{self.id}/load", owner=self.id)
        self._unload_time = env.bind(agv_type.unload_time, kind="scalar", stream=f"{self.id}/unload", owner=self.id)
        if node is not None:  # resolved at once: the layout is prepared and bound its nodes before this AGV existed
            binding = env.entities.node_binding(node)
            assert binding is not None
            binding.agvs.append(self.id)  # its create delta did not list it
            if env.wants(AgvPlaced):
                env.emit(
                    AgvPlaced(
                        agv=self.id,
                        node=node.id,
                        previous=None,
                        deltas=Deltas.build()
                        .set(self.id, "node", node.id)
                        .insert(binding.id, "agvs", len(binding.agvs) - 1, self.id)
                        .done(),
                    )
                )

    def sample_load_time(self) -> float:
        """Draw the duration of the next load from the AGV's ``<id>/load`` binding."""
        return self._load_time()

    def sample_unload_time(self) -> float:
        """Draw the duration of the next unload from the AGV's ``<id>/unload`` binding."""
        return self._unload_time()

    @property
    def agv_id(self) -> str:
        """Alias of :attr:`id`."""
        return self.id

    @property
    def load_weight(self) -> float:
        """The weight on board: the weight of the SKU of :attr:`pallet`, or the ``math.fsum`` of each SKU's weight
        times its quantity in :attr:`current_load`, 0 with nothing on board. The travel executor and the coordinators
        read the cargo's weight only here."""
        pallet = self.pallet
        if pallet is not None:
            return float(pallet.sku.weight)
        load = self.current_load
        return math.fsum(sku.weight * quantity for sku, quantity in load.items()) if load else 0.0

    @property
    def loaded(self) -> bool:
        """Whether the vehicle carries something (a :attr:`pallet`, or :attr:`current_load` is set). The travel
        executor and the coordinators read whether it is loaded only here."""
        return self.pallet is not None or self.current_load is not None

    @property
    def current_node(self) -> Node | None:
        """The node the AGV is at; during a segment, the node it left."""
        if self._pending_node is not None:
            pending(self, "current_node")
        return self._current_node

    @current_node.setter
    def current_node(self, node: Node | None) -> None:
        previous = self._current_node
        if node == previous:
            self._validate_node(node)  # a copy equal by value is refused too
            self._current_node = node
            return
        left, entered = self._relocate(node)  # validates the node before changing anything
        headed = self.heading is not None
        self.heading = None  # placed, not moved: the direction is unknown
        env = self.env
        if env.wants(AgvPlaced):
            build = self._node_deltas(node, left, entered)
            if headed:
                build.set(self.id, "heading", None)
            env.emit(
                AgvPlaced(
                    agv=self.id,
                    node=None if node is None else node.id,
                    previous=None if previous is None else previous.id,
                    deltas=build.done(),
                )
            )

    def _relocate(self, node: Node | None) -> tuple[NodeBinding | None, NodeBinding | None]:
        """Set the current node and update the ``agvs`` lists of the bound nodes.

        Returns the binding the AGV was removed from and the binding it was appended to (None when unchanged). Both
        nodes are canonical nodes of the layout's network, which binds every one of them at preparation.
        """
        self._validate_node(node)
        previous = self._current_node
        self._current_node = node
        entities = self.env.entities
        left = entered = None
        if previous is not None:
            left = entities.node_binding(previous)
            assert left is not None
            left.agvs.remove(self.id)
        if node is not None:
            entered = entities.node_binding(node)
            assert entered is not None
            entered.agvs.append(self.id)
        return left, entered

    def _validate_node(self, node: Node | None) -> None:
        if self._pending_node is not None:
            pending(self, "current_node", "assigning")
        if node is None:
            return
        layout = self.env._layout
        # The canonical node of the network passes on one identity check, the common case of every move; anything else
        # (a copy equal by value, a disabled node, a node of another network, a handle, which has no id) is the
        # layout's to refuse.
        try:
            if layout is not None and layout._canonical_nodes.get(node.id) is node:
                return
        except LayoutNotReady:
            pass
        self.env.layout._validate_node(node)

    def _node_deltas(self, node: Node | None, left: NodeBinding | None, entered: NodeBinding | None) -> DeltaBuilder:
        """Deltas of a :meth:`_relocate` to `node`: the AGV's ``node`` and the ``agvs`` lists it changed."""
        build = Deltas.build().set(self.id, "node", None if node is None else node.id)
        if left is not None:
            build.remove(left.id, "agvs", self.id)
        if entered is not None:
            build.insert(entered.id, "agvs", len(entered.agvs) - 1, self.id)
        return build

    def snapshot(self) -> dict[str, Any]:
        """Current entity state; nodes, SKUs, the order and the fleet are referenced by id. ``battery_capacity`` is the
        type's, read at construction: a constant, written once in the initial state."""
        node, load, order, fleet = self._current_node, self.current_load, self.order, self.fleet
        battery, mission = self.battery, self.mission
        return {
            "node": None if node is None else node.id,
            "state": self._state.name,
            "battery": None if battery is None else wire_float(battery.level),
            "load": None if load is None else {sku.id: quantity for sku, quantity in load.items()},
            "pallet": None if self.pallet is None else self.pallet.id,
            "mission": None if mission is None else mission.wire(),
            "queue": [queued.id for queued in self.queue],
            "order": None if order is None else order.id,
            "motion": self.motion,
            "fleet": None if fleet is None else fleet.id,
            "heading": None if self.heading is None else wire_float(self.heading),
            "wait": self.wait,
            "route": self.route,
            "battery_capacity": self._battery_capacity,
            "label": self.label,
        }

    @property
    def wait(self) -> dict[str, Any] | None:
        """The open traffic wait, ``{since, node, resources, blockers}`` with the values of the ``traffic.wait_started``
        that announced it (``since`` its time; resource and AGV ids), or None (studio map spec §6.2).

        Set by that event and cleared by ``traffic.wait_ended``; nothing else writes it. The blockers are those known
        when the wait was announced (decision M7)."""
        wait = self._wait
        if wait is None:
            return None
        since, node, items, blockers = wait
        return {
            "since": since,
            "node": node,
            "resources": [item.resource.id for item in items],
            "blockers": [blocker.agv.id for blocker in blockers],
        }

    @property
    def route(self) -> dict[str, Any] | None:
        """The route of the travel under way, ``{nodes, destination, reason}`` with the values of its last
        ``agv.routed`` (node ids), or None (studio map spec §6.2).

        Set by ``agv.routed`` and cleared by the event that ends the travel: ``agv.move_ended`` at the route's last
        node, ``agv.move_interrupted``, or else the AGV's next ``agv.state_changed``."""
        route = self._route
        if route is None:
            return None
        nodes, reason = route
        return {"nodes": [node.id for node in nodes], "destination": nodes[-1].id, "reason": reason}

    def _open_wait(self, since: float, node: str, items: Sequence[ClaimItem], blockers: Sequence[Blocker]) -> None:
        """The traffic controller announces a wait at `since` before `node`, for the claim items `items`, blocked by
        `blockers`; the caller emits ``traffic.wait_started`` with :attr:`wait` in its deltas."""
        self._wait = (since, node, items, blockers)

    def _close_wait(self) -> None:
        """The announced wait ended; the caller emits ``traffic.wait_ended`` with ``wait`` set to null."""
        self._wait = None

    def _enter_traffic_wait(self) -> None:
        """The travel executor: a claim leaves the vehicle waiting at rest. Enter ``TRAFFIC_WAIT`` and remember the
        state it was in, which :meth:`_leave_traffic_wait` gives back (design §5.7)."""
        self._waited_from = self._state
        self.transition_to(AGVState.TRAFFIC_WAIT)

    def _leave_traffic_wait(self) -> None:
        """The traffic wait entered with :meth:`_enter_traffic_wait` is over: go back to the state it was entered from.

        Called by the traffic controller after ``traffic.wait_ended``, so that the vehicle is in its travel state from
        the instant its claim is granted, resolved or withdrawn and not only when its travel resumes, and by the travel
        executor when the request's event arrives or an interrupt ends the wait; only the first call does anything."""
        found = self._waited_from
        if found is not None:
            self._waited_from = None
            self.transition_to(found)

    def _set_route(self, nodes: Sequence[Node], reason: str) -> None:
        """The travel follows `nodes` for `reason`; the caller emits ``agv.routed`` with :attr:`route` in its deltas.

        A sequence that is not a tuple (a router may return a list) is copied, so that the router changing it later
        cannot change the state without a delta."""
        self._route = (nodes if type(nodes) is tuple else tuple(nodes), reason)
        self._route_over = False
        self._route_from = 0

    def _clear_route(self) -> bool:
        """Clear the route now and return whether there was one: the caller's event sets ``route`` to null."""
        had = self._route is not None
        self._route = None
        self._route_over = False
        return had

    def _end_route(self) -> None:
        """The travel ended at an instant that emits no event of its own for the route: the next
        :meth:`transition_to` clears it (studio map spec §6.2)."""
        if self._route is not None:
            self._route_over = True

    @property
    def state(self) -> AGVState:
        return self._state

    def transition_to(self, new_state: AGVState) -> None:
        """Enter `new_state` (the only writer of the state) and emit ``agv.state_changed``.

        The route of a travel that ended without an event of its own to clear it (:meth:`_end_route`) is cleared here,
        in the same event."""
        env = self.env
        old_state = self._state
        if self.agv_type.idle_power:  # time spent charging does not drain: account up to the charge, resume after it
            if new_state in _UNPOWERED:
                if old_state not in _UNPOWERED:
                    self.accrue_idle_power()
            elif old_state in _UNPOWERED:
                self._accrued_at = env.now
        elapsed = env.now - self._state_entered_at
        self.state_durations[old_state] += elapsed
        self._state = new_state
        self._state_entered_at = env.now
        route_over = self._route_over and self._clear_route()  # after accrue_idle_power, which may emit before this
        if env.wants(AgvStateChanged):
            build = Deltas.build().set(self.id, "state", new_state.name)
            if route_over:
                build.set(self.id, "route", None)
            env.emit(AgvStateChanged(agv=self.id, state=new_state.name, previous=old_state.name, deltas=build.done()))

    def accrue_idle_power(self) -> None:
        """Bring the battery level up to date with the idle power drained since it was last accounted (spec §9.5).

        Called at each event of the AGV that reads or changes the level: the start of a run at rest, the start of a
        charge, the check after a mission. It drains ``idle_power * (now - accounted)`` and emits
        ``agv.battery_changed`` when the level changes; the level is updated whether or not anything observes it. A
        drain that would take the level below zero fails the run (:meth:`_consume`), with the level and the accounting
        unchanged. Time spent ``CHARGING`` does not drain: the accounting moves to now; time spent waiting for a place
        at a station (``CHARGING_WAIT``) drains as any other. During a move nothing happens: the move drains it with
        its arc, in ``agv.move_ended`` (:meth:`_drain_move`). Without idle power or without a battery it does
        nothing.
        """
        power = self.agv_type.idle_power
        battery = self.battery
        if not power or self.motion is not None or battery is None:
            return
        env = self.env
        now = env.now
        since = self._accrued_at
        if self._state in _UNPOWERED or now == since:
            self._accrued_at = now
            return
        before = battery.level
        self._consume(power * (now - since), "idle")
        self._accrued_at = now
        if battery.level != before and env.wants(AgvBatteryChanged):
            level = wire_float(battery.level)
            env.emit(
                AgvBatteryChanged(
                    agv=self.id, battery=level, deltas=Deltas.build().set(self.id, "battery", level).done()
                )
            )

    def _fail_if_emptied(self, *, moving: bool = False) -> None:
        """Fail the run with ``battery_depleted`` when the vehicle's battery is empty: when the idle power drained since
        the level was last accounted overdraws it (:meth:`accrue_idle_power` is called then, and fails), or when the
        level now is exactly 0 (W60: a vehicle at rest with a level of 0 cannot move); the cause is ``"idle"`` for a
        level an idle drain took to 0 (accounted first, ``agv.battery_changed``), else ``"empty"``. Otherwise nothing
        is accounted or emitted, so the lazy rule holds for a vehicle that nothing looks at (design W8).

        Called by the decisions that look at a vehicle through its route, so that a router whose costs are times,
        which finds no route for a vehicle that cannot move, does not hide an empty battery (a default router's run
        fails there too, at the first such decision): with `moving`, by a request to move it (a make-way request, a
        travel that finds no route, the standard search for a rest move, ``View.standard_target``); without, by a route
        query (the view's, the fleet's route checks). A route query about a vehicle at exactly 0 that stands on the node
        of a charging station of its fleet does not fail: it can charge there without moving, and the query answers
        that no route leads anywhere else (:meth:`_stranded_on_station`); a request to move it fails."""
        battery = self.battery
        if battery is None or self.motion is not None or self._state in _UNPOWERED:
            return
        power = self.agv_type.idle_power
        drain = power * (self.env.now - self._accrued_at) if power else 0.0
        if not battery._covers(drain):
            self.accrue_idle_power()  # fails
        if battery.level - drain > 0.0:
            return
        if not moving and self._on_own_station():
            return
        if drain:
            self.accrue_idle_power()
        self._depleted(Depleted(battery.level, 0.0), "idle" if drain else "empty", "travel", None, 0.0, ())

    def _on_own_station(self) -> bool:
        """Whether the vehicle stands on the node of a charging station of its fleet."""
        node, fleet = self._current_node, self.fleet
        return node is not None and any(station.node == node for station in getattr(fleet, "charging_stations", ()))

    def _stranded_on_station(self) -> bool:
        """Whether the vehicle is at a level of exactly 0 at rest on the node of a charging station of its fleet: it
        can charge there and cannot move, so a route query about it answers that no route leads elsewhere, whatever
        the router."""
        battery = self.battery
        if battery is None or self.motion is not None:
            return False
        level = self.battery_level_now()
        return level is not None and level <= 0.0 and self._on_own_station()

    def battery_level_now(self) -> float | None:
        """The battery level now: ``battery.level``, the level as last accounted, less the idle power drained since,
        floored at 0, which :meth:`accrue_idle_power` would account now (spec §9.5); below 0 that accrual fails the run.
        None without a battery.

        A pure read: it changes no state and emits nothing, so reports, dispatch strategies and low-battery callbacks
        may use it. While charging or moving it is ``battery.level`` (a move accounts its drain on arrival), and without
        idle power it is ``battery.level`` exactly. Only ``CHARGING`` stops the drain: a vehicle waiting for a place at
        a station loses idle power as in any other state.
        """
        battery = self.battery
        if battery is None:
            return None
        power, level = self.agv_type.idle_power, battery.level
        if not power or self.motion is not None or self._state in _UNPOWERED:
            return level
        return max(0.0, level - power * (self.env.now - self._accrued_at))

    def _drain_move(
        self, energy: float, duration: float, *, purpose: str, arc: tuple[Node, Node], distance: float
    ) -> None:
        """Drain the `energy` of the arc `arc`, of `distance` metres, and the idle power of its move of `duration`,
        which ends now, as one change that ``agv.move_ended`` reports (spec §9.5); the accounting moves to now.

        When either drain would take the level below zero the run fails with ``battery_depleted`` (:meth:`_consume`),
        and neither is kept: the level stays the one before the move's end. A failure of the idle power's drain names
        the cause ``idle``, the arc, its distance, the recorded level and the energy of the whole move. Only for a
        vehicle with a battery (the travel executor drains nothing without one)."""
        battery = self.battery
        assert battery is not None
        before = battery.level
        self._consume(energy, "arc", purpose=purpose, arc=arc, distance=distance)
        power = self.agv_type.idle_power
        if not power:
            return
        idle = power * duration
        try:
            battery.consume(idle)
        except Depleted:
            battery.level = before  # the arc's drain is not kept either: no event reports it
            self._depleted(Depleted(before, energy + idle), "idle", purpose, arc, distance, ())
        self._accrued_at = self.env.now

    def _consume(
        self,
        amount: float,
        cause: str,
        *,
        purpose: str = "travel",
        arc: tuple[Node, Node] | None = None,
        distance: float = 0.0,
        route: Sequence[Node] = (),
    ) -> None:
        """Drain `amount` of energy from the battery (``Battery.consume``), or fail the run with ``battery_depleted``
        when the drain would take the level below zero (design §5.7, companion E-03).

        `cause` is ``"arc"`` (the depletion of the arc `arc`, of `distance` metres), ``"idle"`` (idle power),
        ``"service"`` (the drain of a service phase) or ``"empty"`` (a level of 0 at rest found by a decision that looks
        at the vehicle's route, :meth:`_fail_if_emptied`, with 0 needed); `purpose` is the travel's, or ``"service"``;
        `route` is the travel's remaining planned route, by default (empty) the one of the travel under way, which is
        read only when the drain fails. The level, the vehicle's node, its motion and its holdings are left as they
        are. The diagnosis names the vehicle, its holdings in the traffic controller's ledger (when it has one), and
        in ``detail`` the level before the drain, the energy needed, the cause, the id of the vehicle's mission in
        progress (None without one; also the diagnosis' ``missions``), the purpose, the arc as ``"<u id>-><v id>"``
        (None without one), the distance, the node ids of the route and the vehicle's node. Only for a vehicle with a
        battery: without one nothing drains, and no caller asks.
        """
        battery = self.battery
        assert battery is not None
        try:
            battery.consume(amount)
        except Depleted as depleted:
            self._depleted(depleted, cause, purpose, arc, distance, route)

    def _depleted(
        self,
        depleted: Depleted,
        cause: str,
        purpose: str,
        arc: tuple[Node, Node] | None,
        distance: float,
        route: Sequence[Node],
    ) -> NoReturn:
        """Fail the run for the drain `depleted` refused (:meth:`_consume`)."""
        env, node = self.env, self._current_node
        held: tuple[tuple[str, tuple[str, ...]], ...] = ()
        fleet = self.fleet
        if fleet is not None:
            from simulatte.intralogistics.traffic_holdings import HoldingsLedger

            ledger = getattr(fleet.traffic_controller, "ledger", None)
            if isinstance(ledger, HoldingsLedger):
                held = ((self.id, tuple(resource.id for resource in ledger.held(self))),)
        mission = None if self.mission is None else self.mission.id
        detail = {
            "level": depleted.level,
            "needed": depleted.amount,
            "cause": cause,
            "mission": mission,
            "purpose": purpose,
            "arc": None if arc is None else f"{arc[0].id}->{arc[1].id}",
            "distance": distance,
            "route": tuple(step.id for step in (route or self._remaining_route())),
            "node": None if node is None else node.id,
        }
        where = f"on {detail['arc']}" if arc is not None else f"at {detail['node']}"
        fail(
            env,
            "battery_depleted",
            f"{self.id} needs {depleted.amount} of energy {where} ({cause}) with a level of {depleted.level}",
            Diagnosis(
                time=float(env.now),
                vehicles=(self.id,),
                missions=() if mission is None else (mission,),
                held=held,
                detail=cast(FrozenMap, freeze(detail)),
            ),
        )

    def _remaining_route(self) -> tuple[Node, ...]:
        """The nodes of the route of the travel under way from the node it has reached (``_route_from``, kept by the
        travel executor) on, or empty when no travel is under way."""
        route = self._route
        if route is None or self._route_over:
            return ()
        return tuple(route[0][self._route_from :])

    def skip_idle_power(self) -> None:
        """Declare the level up to date as of now without draining: the time since it was last accounted was spent
        charging (a station's recharge or swap used outside the ``CHARGING`` state)."""
        self._accrued_at = self.env.now

    def can_carry(self, sku: SKU, quantity: int) -> bool:
        if not self.agv_type.compatibility_fn(sku):
            return False
        total_weight = sku.weight * quantity
        total_volume = sku.volume * quantity
        return total_weight <= self.agv_type.weight_capacity and total_volume <= self.agv_type.volume_capacity

    def _durations_now(self) -> dict[AGVState, float]:
        """``state_durations`` plus the open interval of the current state, as a copy.

        Pure: reads ``env.now`` and never writes; only :meth:`transition_to` writes the accounting.
        """
        durations = dict(self.state_durations)
        durations[self._state] += self.env.now - self._state_entered_at
        return durations

    def utilization(self) -> float:
        durations = self._durations_now()
        total = math.fsum(durations.values())
        if total == 0:
            return 0.0
        utilized = math.fsum(durations[s] for s in BUSY_STATES)
        return utilized / total

    def state_percentage(self, state: AGVState) -> float:
        durations = self._durations_now()
        total = math.fsum(durations.values())
        if total == 0:
            return 0.0
        return durations[state] / total

    def time_allocation(self) -> dict[AGVState, float]:
        durations = self._durations_now()
        total = math.fsum(durations.values())
        if total == 0:
            return {s: 0.0 for s in AGVState}
        return {s: durations[s] / total for s in AGVState}

    def __repr__(self) -> str:
        return f"AGV(id={self.agv_id!r}, state={self._state.name})"


register_kind(ComponentKind("agv", nodes=("node",), relocate=True))
