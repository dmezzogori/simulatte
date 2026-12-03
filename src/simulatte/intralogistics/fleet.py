from __future__ import annotations

import math
import sys
from collections import deque
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Protocol, TypedDict, cast

import simpy

from simulatte._wire import FrozenMap, freeze, wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.environment import deferrable
from simulatte.events import Deltas
from simulatte.layout.binding import ComponentKind, graph_input, pending, readonly, register_kind
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics import control
from simulatte.intralogistics.control import InvalidDecision, Trigger
from simulatte.intralogistics.events import (
    AgvLoadChanged,
    FleetAgvAdded,
    FleetPendingChanged,
    MissionConfirmed,
    MissionRevoked,
    OrderAssigned,
    OrderStatusChanged,
    OrderUnassigned,
)
from simulatte.intralogistics.metrics import OrderEMACollector
from simulatte.intralogistics.mission import Mission, MissionExecutor, MissionState
from simulatte.intralogistics.order import TERMINAL_STATUSES, OrderStatus, TransferOrder
from simulatte.intralogistics.pallet import Position, PositionState
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import (
    DispatchContext,
    NearestIdleStrategy,
    RepositioningContext,
    ReturnToOrigin,
    RoundRobinStrategy,
    StayInPlace,
    ranking_route,
)
from simulatte.intralogistics.routing import RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.traffic import FreeFlowController
from simulatte.intralogistics.speed import KinematicProfile
from simulatte.intralogistics.travel import (
    TravelExecutor,
    TravelOutcome,
    _check_route,
    estimate_arc_energy,
    standard_target,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from enum import StrEnum
    from typing import Unpack

    from simpy.events import ProcessGenerator

    from simulatte.environment import Environment
    from simulatte.layout.refs import GraphRef
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.battery import Battery
    from simulatte.intralogistics.graph import LayoutGraph, Node
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.intralogistics.policies import (
        DispatchStrategy,
        LoadRecoveryStrategy,
        ReplenishmentPolicy,
        RepositioningPolicy,
    )
    from simulatte.intralogistics.routing import Router
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.traffic import TrafficController, TrafficCounter
    from simulatte.intralogistics.warehouse import Warehouse


class _TransferOrderOptions(TypedDict, total=False):
    """Optional ``TransferOrder`` fields accepted by ``FleetCoordinator.create_order``."""

    due_date: float | None
    priority: float
    status: OrderStatus
    dispatched_at: float | None
    picked_at: float | None
    delivered_at: float | None
    assigned_agv: AGV | None


_STATUS_TIMESTAMPS = {OrderStatus.DISPATCHED: "dispatched_at", OrderStatus.COMPLETED: "delivered_at"}
"""The order timestamp set together with each status (spec §6.4, ``order.status_changed``)."""

FLEET_STATE = StateSchema(
    {
        "pending": FieldSpec("str", collection="list"),
        "waits": FieldSpec("int"),
        "stuck_waits": FieldSpec("int"),
        "deadlocks": FieldSpec("int"),
    }
)
"""The recorded state of the kind ``fleet``, which :class:`FleetCoordinator` and :class:`Fleet` share (an entity kind
has one schema): the pending orders, always empty for a ``Fleet``, and the traffic counters of its vehicles, counted
from the start of the run by the traffic controller (:func:`~simulatte.intralogistics.traffic.count_traffic`)."""


class FleetCoordinator(Entity, kind="fleet"):
    """Central orchestrator for AGV fleet operations and mission lifecycle.

    Manages transfer orders from submission through dispatch, travel, pick,
    transit, deliver, and completion.  Analogous to ``ShopFloor`` for
    production simulations but focused on warehouse-to-warehouse AGV transport.

    It is the :class:`~simulatte.intralogistics.travel.TravelHost` of its travels (design §5.3): it has no lanes
    (``lane_nodes`` is empty and ``head`` is ``()``), and ``departed`` gives back the parking slots a vehicle holds at
    the node it leaves, except the slot of the target of its idle travel in progress.

    An AGV whose traffic controller tells it to give up a travel (spec §8.2) stops where it stands and becomes ``IDLE``,
    unless it carries cargo, which it never gives up; an order that was not picked up yet goes back to ``PENDING``
    (reason ``traffic_requeued``). The traffic policy bounds the give-ups of an order: it reads the order's requeues as
    the wait's ``give_ups`` (``StandardTrafficPolicy(max_give_ups=3)``).

    A vehicle whose speed profile reports kinematic limits moves in runs (spec §9.2, §9.3): its travels keep claims one
    arc plus its braking distance and ``lookahead_margin`` (default 0) ahead and pass nodes at speed.

    Idle AGVs are kept out of the way (spec §7.10): :meth:`make_way` moves an idle AGV that blocks a claim, and with
    ``clear_service_nodes`` (default true) an AGV that would become idle on a service node (a bay of a warehouse or the
    node of a charging station) first moves off it, when the traffic controller controls occupancy. A move to the node
    of a parking area takes a slot of the area (``area.enter``) at the decision and gives it back (``area.leave``) when
    the AGV next departs from that node or when the move ends without arriving.

    An AGV charges at rest only: at the end of a mission, with a low battery, it travels to a charger and charges
    (:meth:`_rest`). Travels do no energy planning: a battery that an arc or idle power would drain below zero fails
    the run with ``RunFailure(battery_depleted)`` (design §5.7).

    Its id is ``name`` when given, otherwise ``fleet-<n>``. ``graph`` is ``layout.graph()`` of the environment's
    layout, whose preparation binds the network's nodes (sorted by id). Construction registers the fleet with its
    traffic controller (``traffic_controller``, default
    :class:`~simulatte.intralogistics.traffic.FreeFlowController`) and registers an activation initializer that places
    the AGVs on their starting nodes with it (``place``). Travels run through a
    :class:`~simulatte.intralogistics.travel.TravelExecutor`, on routes of ``router`` (default
    :class:`~simulatte.intralogistics.routing.ShortestDistanceRouter`), whose cost also ranks the AGVs of a dispatch
    (through the strategy's :class:`~simulatte.intralogistics.policies.DispatchContext`), the bays (:meth:`best_bay`),
    the chargers and the parking areas (spec §10.4). Orders are attached by :meth:`create_order`
    (or by :meth:`submit` for orders constructed directly) and retire at a terminal status, once the hooks of that
    transition ran and the mission bookkeeping was cleaned up. :meth:`submit` and :meth:`cancel` are deferrable: before
    activation they are queued and run at activation (spec §10).

    ``on_low_battery``, when given, is called with an AGV sent to charge, after the :meth:`on_battery_low` hooks; a
    generator it returns runs instead of the default travel to the charger and charge. In these callbacks, as in a
    custom ``dispatch_strategy``, ``agv.battery.level`` is the level as last accounted; with idle power,
    :meth:`AGV.battery_level_now` is the level now (spec §9.5).

    Unless built with ``default_metrics=False``, it attaches an :class:`~simulatte.intralogistics.OrderEMACollector`
    as ``metrics`` (with smoothing factor ``ema_alpha``, default 0.01); other collectors
    (:class:`~simulatte.intralogistics.FleetTimeSeries`,
    :class:`~simulatte.intralogistics.FleetKPIs`) are attached with ``collector.attach(env)``.

    Events (spec §6.4): ``fleet.agv_added`` per AGV at construction, ``fleet.pending_changed`` at every change of
    the pending queue, ``order.status_changed`` at every assignment of an order status, ``order.assigned`` /
    ``order.unassigned`` for the order-AGV link, and the AGV events of movement (``agv.move_started``,
    ``agv.move_ended``, ``agv.move_interrupted``, ``agv.routed``, emitted by the travel executor) and cargo
    (``agv.load_changed``).

    Its state also counts, from the start of the run, the traffic waits, stuck waits and deadlocks of its AGVs
    (``waits``, ``stuck_waits``, ``deadlocks``, studio map spec §6.6): the traffic controller sets them with the
    deltas of ``traffic.wait_started``, ``traffic.wait_stuck`` and ``traffic.deadlock``
    (:func:`~simulatte.intralogistics.traffic.count_traffic`).
    """

    state_schema: ClassVar[StateSchema] = FLEET_STATE

    def __init__(
        self,
        *,
        env: Environment,
        graph: GraphRef,
        fleet: list[AGV],
        warehouses: list[Warehouse],
        charging_stations: list[ChargingStation],
        parking_areas: list[ParkingArea] | None = None,
        traffic_controller: TrafficController | None = None,
        router: Router | None = None,
        dispatch_strategy: DispatchStrategy | None = None,
        repositioning_policy: RepositioningPolicy | None = None,
        load_recovery_strategy: LoadRecoveryStrategy | None = None,
        clear_service_nodes: bool = True,
        lookahead_margin: float = 0.0,
        default_metrics: bool = True,
        ema_alpha: float = 0.01,
        on_low_battery: Callable[[AGV], ProcessGenerator | None] | None = None,
        max_dispatch_retries: int = 10,
        pending_retry_delay: float = 1.0,
        name: str | None = None,
        label: str | None = None,
    ) -> None:
        if not (math.isfinite(lookahead_margin) and lookahead_margin >= 0):
            raise ValueError(f"lookahead_margin must be finite and >= 0, got {lookahead_margin}")
        for agv in fleet:
            if agv.agv_type.battery_capacity is None:
                raise ValueError(
                    f"FleetCoordinator: {agv.id} is of type {agv.agv_type.name!r}, whose battery is switched off; its "
                    "dispatch, low-battery check and charging read the battery (use a Fleet)"
                )
        self.env = env
        self._graph, self._pending_graph = graph_input(env, graph, component="FleetCoordinator")
        self.fleet = tuple(fleet)
        self.warehouses = tuple(warehouses)
        self.charging_stations = tuple(charging_stations)
        self.parking_areas = tuple(parking_areas or [])

        self.traffic_controller: TrafficController = (
            FreeFlowController() if traffic_controller is None else traffic_controller
        )
        """The traffic controller that grants the claims of this fleet's travels (spec §7)."""
        self.router: Router = ShortestDistanceRouter() if router is None else router
        """The router of this fleet's travels (spec §10)."""
        env.layout._validate_fleet(
            (*self.fleet, *self.warehouses, *self.charging_stations, *self.parking_areas), self.traffic_controller
        )
        if any(agv.fleet is not None for agv in self.fleet) or len(set(self.fleet)) != len(self.fleet):
            from simulatte.layout.errors import LayoutError

            raise LayoutError("AGV already belongs to a fleet or occurs twice")
        self.traffic_controller.register_fleet(self)
        self._executor = TravelExecutor(self, component="FleetCoordinator")
        self.clear_service_nodes = clear_service_nodes
        """Whether an AGV that would become idle on a service node first moves off it (spec §7.10)."""
        self.lookahead_margin = lookahead_margin
        """Distance added to the braking distance of a kinematic vehicle when its travels claim ahead (spec §9.3)."""
        self._requeues: dict[str, int] = {}  # by order id: how many times the order was requeued for traffic
        self._withheld: tuple[TransferOrder, AGV] | None = None  # the order the pending-queue check does not offer
        self._returned: dict[AGV, tuple[float, Node]] = {}  # make-way moves that ended where they started: time, node
        self._made_way_from: dict[AGV, set[Node]] = {}  # nodes each AGV made way from in its current chain of moves
        self._slots: dict[AGV, list[ParkingArea]] = {}  # the parking slots taken at a decision or held at rest
        self._trips: dict[AGV, Node] = {}  # the target of each idle travel in progress, whose slot a departure keeps
        self._dispatch_strategy: DispatchStrategy = dispatch_strategy or NearestIdleStrategy()
        self._repositioning_policy: RepositioningPolicy = repositioning_policy or StayInPlace()
        self._load_recovery_strategy: LoadRecoveryStrategy = load_recovery_strategy or ReturnToOrigin()
        self._on_low_battery = on_low_battery
        self._max_dispatch_retries = max_dispatch_retries
        self._dispatch_retries: dict[str, int] = {}
        self._pending_retry_scheduled = False
        self._pending_retry_delay = pending_retry_delay

        # Event-driven replenishment policies (checked after each pick)
        self._event_driven_policies: list[tuple[ReplenishmentPolicy, Warehouse]] = []

        # Internal state (keyed by order.id because TransferOrder is unhashable)
        self._active_missions: dict[str, simpy.Process] = {}
        self._cancelled_missions: set[str] = set()
        self._agv_mission: dict[AGV, TransferOrder] = {}
        self._pending_queue: deque[TransferOrder] = deque()
        self._pending_unserviceable: dict[str, TransferOrder] = {}
        self._low_battery_flags: set[AGV] = set()
        self._dropped_cargo: list[tuple[float, Node, SKU, int]] = []
        self._hooks_on_cargo_dropped: list[Callable[[AGV, Node, SKU, int], None]] = []

        # H5: Track inventory deducted but not yet loaded onto AGV.
        # Maps order.id -> (warehouse, sku, quantity) for rollback on interrupt.
        self._committed_picks: dict[str, tuple[Warehouse, SKU, int]] = {}

        # Lifecycle hook registries
        self._hooks_on_order_submitted: list[Callable[[TransferOrder], None]] = []
        self._hooks_on_order_dispatched: list[Callable[[TransferOrder, AGV], None]] = []
        self._hooks_on_pickup_complete: list[Callable[[TransferOrder, AGV], None]] = []
        self._hooks_on_delivery_complete: list[Callable[[TransferOrder, AGV], None]] = []
        self._hooks_on_battery_low: list[Callable[[AGV], None]] = []
        self._hooks_on_charging_started: list[Callable[[AGV, ChargingStation], None]] = []
        self._hooks_on_charging_complete: list[Callable[[AGV, ChargingStation], None]] = []
        self._hooks_on_agv_idle: list[Callable[[AGV], None]] = []

        # The traffic counters of the state (studio map spec §6.6), changed by the controller through _count_traffic.
        self._traffic_counts: dict[TrafficCounter, int] = {"waits": 0, "stuck_waits": 0, "deadlocks": 0}

        env.entities.attach(self, name=name, label=label)
        self.metrics: OrderEMACollector | None = (
            OrderEMACollector(self, alpha=ema_alpha).attach(env) if default_metrics else None
        )
        """The default :class:`OrderEMACollector` (``ema_*`` averages of delivered orders), or None when built with
        ``default_metrics=False``."""
        for agv in self.fleet:
            agv.fleet = self
            if env.wants(FleetAgvAdded):
                env.emit(
                    FleetAgvAdded(fleet=self.id, agv=agv.id, deltas=Deltas.build().set(agv.id, "fleet", self.id).done())
                )

        # S1: Initial AGV placement — register starting positions with the traffic controller at activation
        env.on_activate(self._initial_placement)

    @property
    def graph(self) -> LayoutGraph:
        if self._pending_graph is not None:
            pending(self, "graph")
        assert self._graph is not None
        return self._graph

    @graph.setter
    def graph(self, value: LayoutGraph) -> None:
        readonly("graph")

    @property
    def vehicles(self) -> tuple[AGV, ...]:
        """The AGVs of the fleet, in the order given (the same tuple as ``fleet``)."""
        return self.fleet

    @property
    def lane_nodes(self) -> frozenset[Node]:
        """The nodes of every lane: none, the coordinator has no lanes (``TravelHost``)."""
        return frozenset()

    def head(self, agv: AGV) -> tuple[Node, ...]:
        """The in-row path out from `agv`'s node: always ``()``, the coordinator has no lanes (``TravelHost``)."""
        return ()

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the ids of the pending orders, in queue order, and the traffic counters."""
        counts = self._traffic_counts
        return {
            "pending": [order.id for order in self._pending_queue],
            "waits": counts["waits"],
            "stuck_waits": counts["stuck_waits"],
            "deadlocks": counts["deadlocks"],
            "label": self.label,
        }

    def _count_traffic(self, counter: TrafficCounter) -> int:
        """Add one to the traffic counter `counter` and return its new value, the value the counted event's delta sets
        (studio map spec §6.6); see :func:`~simulatte.intralogistics.traffic.count_traffic`."""
        value = self._traffic_counts[counter] = self._traffic_counts[counter] + 1
        return value

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def create_order(
        self,
        *,
        sku: SKU,
        quantity: int,
        origin: Warehouse,
        destination: Warehouse,
        **kwargs: Unpack[_TransferOrderOptions],
    ) -> TransferOrder:
        """Factory method that creates a ``TransferOrder`` with ``created_at`` set to now and attaches it.

        The order is attached immediately, before activation too (ruling R18), so it has its id at once.
        """
        order = TransferOrder(
            sku=sku,
            quantity=quantity,
            origin=origin,
            destination=destination,
            created_at=self.env.now,
            **kwargs,
        )
        self._attach_order(order)
        return order

    def _attach_order(self, order: TransferOrder) -> None:
        """Attach `order` with this fleet as its owner, unless it already has an id."""
        if order.id is None:
            order.fleet_id = self.id
            self.env.entities.attach(order)

    def submit(self, order: TransferOrder) -> None:
        """Submit an order for dispatch.

        If an idle AGV is available, the mission is spawned immediately.
        Otherwise the order enters ``_pending_queue``. An order constructed directly is attached first.

        Deferrable: before activation the submission is queued and the order reports
        ``OrderStatus.PENDING_ACTIVATION`` until it runs at activation.
        """
        self._attach_order(order)
        if not self.env.activated:
            self._set_status(order, OrderStatus.PENDING_ACTIVATION, "awaiting_activation")
        self._submit(order)

    @deferrable
    def _submit(self, order: TransferOrder) -> None:
        # Fire hooks
        for cb in self._hooks_on_order_submitted:
            cb(order)

        agv = self._dispatch_strategy.select(order, self.fleet, self._dispatch_context())
        if agv is not None:
            self._dispatch(order, agv)
        else:
            self._set_status(order, OrderStatus.PENDING, "no_idle_agv")
            self._pending_add(order)
            self._ensure_pending_retry_loop()

    @deferrable
    def cancel(self, order: TransferOrder) -> None:
        """Cancel an active or pending order; terminal orders are unchanged.

        Deferrable: before activation the cancellation is queued and runs at activation, after the commands
        queued before it.
        """
        if order.status in TERMINAL_STATUSES:
            return

        # If pending, just remove from queue
        if order in self._pending_queue:
            self._pending_remove(order)
            self._set_status(order, OrderStatus.CANCELLED, "cancelled")
            self._retire_if_terminal(order)
            return

        # If active, interrupt the mission process
        process = self._active_missions.get(order.id)
        if process is not None and process.is_alive:
            self._cancelled_missions.add(order.id)
            process.interrupt("cancelled")
        self._set_status(order, OrderStatus.CANCELLED, "cancelled")
        if process is None:
            self._retire_if_terminal(order)  # otherwise the mission retires it after its cleanup

    # ------------------------------------------------------------------
    # Lifecycle hooks
    # ------------------------------------------------------------------

    def on_order_submitted(self, callback: Callable[[TransferOrder], None]) -> None:
        self._hooks_on_order_submitted.append(callback)

    def on_order_dispatched(self, callback: Callable[[TransferOrder, AGV], None]) -> None:
        self._hooks_on_order_dispatched.append(callback)

    def on_pickup_complete(self, callback: Callable[[TransferOrder, AGV], None]) -> None:
        self._hooks_on_pickup_complete.append(callback)

    def on_delivery_complete(self, callback: Callable[[TransferOrder, AGV], None]) -> None:
        self._hooks_on_delivery_complete.append(callback)

    def on_battery_low(self, callback: Callable[[AGV], None]) -> None:
        """Call `callback` with the AGV when it is sent to charge. ``agv.battery.level`` is the level as last accounted;
        with idle power, :meth:`AGV.battery_level_now` is the level now (spec §9.5)."""
        self._hooks_on_battery_low.append(callback)

    def on_charging_started(self, callback: Callable[[AGV, ChargingStation], None]) -> None:
        self._hooks_on_charging_started.append(callback)

    def on_charging_complete(self, callback: Callable[[AGV, ChargingStation], None]) -> None:
        self._hooks_on_charging_complete.append(callback)

    def on_agv_idle(self, callback: Callable[[AGV], None]) -> None:
        self._hooks_on_agv_idle.append(callback)

    def on_cargo_dropped(self, callback: Callable[[AGV, Node, SKU, int], None]) -> None:
        self._hooks_on_cargo_dropped.append(callback)

    # ------------------------------------------------------------------
    # Fleet convenience
    # ------------------------------------------------------------------

    @property
    def pending_count(self) -> int:
        """Number of orders waiting in the pending queue."""
        return len(self._pending_queue)

    @property
    def fleet_utilization(self) -> float:
        """Average utilization across the fleet."""
        if not self.fleet:
            return 0.0
        return math.fsum(agv.utilization() for agv in self.fleet) / len(self.fleet)

    def fleet_time_allocation(self) -> dict[AGVState, float]:
        """Average time-allocation percentages across the fleet."""
        if not self.fleet:
            return {s: 0.0 for s in AGVState}
        combined: dict[AGVState, float] = {s: 0.0 for s in AGVState}
        for agv in self.fleet:
            alloc = agv.time_allocation()
            for s, pct in alloc.items():
                combined[s] += pct
        n = len(self.fleet)
        return {s: v / n for s, v in combined.items()}

    def agv_report(self) -> list[dict[str, object]]:
        """Per-AGV summary. ``battery_pct`` is the level now (:meth:`AGV.battery_level_now`), with the idle power not
        yet accounted taken off; the report accounts nothing."""
        report: list[dict[str, object]] = []
        for agv in self.fleet:
            capacity, level = _battery(agv).capacity, _level_now(agv)
            report.append(
                {
                    "agv_id": agv.agv_id,
                    "state": agv.state.name,
                    "battery_pct": level / capacity if capacity > 0 else 0.0,
                    "current_node": agv.current_node.id if agv.current_node else None,
                    "utilization": agv.utilization(),
                }
            )
        return report

    # ------------------------------------------------------------------
    # Replenishment
    # ------------------------------------------------------------------

    def add_replenishment_policy(
        self,
        policy: ReplenishmentPolicy,
        warehouse: Warehouse,
        check_interval: float | None = None,
    ) -> None:
        """Wire a replenishment policy.

        If ``check_interval`` is set, spawn a periodic SimPy process.
        Otherwise, the policy is checked after every delivery that involves
        the monitored warehouse (event-driven).
        """
        if check_interval is not None:
            self.env.process(self._replenishment_loop(policy, warehouse, check_interval))
        else:
            self._event_driven_policies.append((policy, warehouse))

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _transition_agv(self, agv: AGV, new_state: AGVState) -> None:
        """Transition an AGV to *new_state* (``AGV.transition_to`` emits ``agv.state_changed``)."""
        agv.transition_to(new_state)

    def _set_status(self, order: TransferOrder, status: OrderStatus, reason: str) -> None:
        """Assign `status` to `order` and emit ``order.status_changed``."""
        previous = order.status
        order.status = status
        self._status_changed(order, previous, reason)

    def _status_changed(
        self, order: TransferOrder, previous: OrderStatus, reason: str, *, with_agv: bool = False
    ) -> None:
        """Emit ``order.status_changed`` for the status `order` already holds, if the order is live.

        The deltas set the status and the timestamp that goes with it (``dispatched_at``, ``delivered_at``), and the
        order's ``agv`` when `with_agv` (a load-recovery strategy changed both). A status assigned to a retired
        order (cancelling it again) changes no live entity and emits nothing.
        """
        env = self.env
        if env.wants(OrderStatusChanged) and env.entities.is_live(order):
            status = order.status
            build = Deltas.build().set(order.id, "status", status.name)
            field = _STATUS_TIMESTAMPS.get(status)
            if field is not None:
                value = getattr(order, field)
                build.set(order.id, field, None if value is None else wire_float(value))
            if with_agv:
                agv = order.assigned_agv
                build.set(order.id, "agv", None if agv is None else agv.id)
            env.emit(
                OrderStatusChanged(
                    order=order.id, status=status.name, previous=previous.name, reason=reason, deltas=build.done()
                )
            )

    def _pending_add(self, order: TransferOrder) -> None:
        """Append `order` to the pending queue and emit ``fleet.pending_changed``."""
        queue = self._pending_queue
        # Compatibility predicates are user code: call them before changing the
        # queue so any events they emit still see the last published state.
        if type(self._dispatch_strategy) in (NearestIdleStrategy, RoundRobinStrategy):
            if not any(agv.can_carry(order.sku, order.quantity) for agv in self.fleet):
                self._pending_unserviceable[order.id] = order
        queue.append(order)
        env = self.env
        if env.wants(FleetPendingChanged):
            index = len(queue) - 1
            env.emit(
                FleetPendingChanged(
                    fleet=self.id,
                    order=order.id,
                    op="added",
                    index=index,
                    deltas=Deltas.build().insert(self.id, "pending", index, order.id).done(),
                )
            )

    def _pending_remove(self, order: TransferOrder) -> None:
        """Remove `order` from the pending queue (as ``list.remove`` does) and emit ``fleet.pending_changed``."""
        queue = self._pending_queue
        index = queue.index(order)
        del queue[index]
        self._pending_unserviceable.pop(order.id, None)
        self._dispatch_retries.pop(order.id, None)
        env = self.env
        if env.wants(FleetPendingChanged):
            env.emit(
                FleetPendingChanged(
                    fleet=self.id,
                    order=order.id,
                    op="removed",
                    index=index,
                    deltas=Deltas.build().remove(self.id, "pending", order.id).done(),
                )
            )

    def _set_load(self, agv: AGV, load: dict[SKU, int] | None, *, picked: TransferOrder | None = None) -> None:
        """Assign the AGV's cargo and emit ``agv.load_changed``.

        At pickup (`picked`) the order's ``picked_at`` is stamped too, and the event carries it.
        """
        agv.current_load = load
        env = self.env
        if picked is not None:
            picked.picked_at = env.now
        if env.wants(AgvLoadChanged):
            wire = None if load is None else cast("FrozenMap", freeze({sku.id: qty for sku, qty in load.items()}))
            build = Deltas.build().set(agv.id, "load", wire)
            if picked is not None:
                build.set(picked.id, "picked_at", wire_float(env.now))
            env.emit(AgvLoadChanged(agv=agv.id, load=wire, deltas=build.done()))

    def _unassign_order(self, order: TransferOrder, agv: AGV) -> None:
        """Clear the order's ``agv`` (re-queue after an interruption) and emit ``order.unassigned``."""
        order.assigned_agv = None
        env = self.env
        if env.wants(OrderUnassigned):
            env.emit(
                OrderUnassigned(order=order.id, agv=agv.id, deltas=Deltas.build().set(order.id, "agv", None).done())
            )

    def _after_load_recovery(self, order: TransferOrder, agv: AGV, status: OrderStatus, assigned: AGV | None) -> None:
        """Emit the order changes the load-recovery strategy made: its status, its ``agv``.

        Strategies are user code that assigns the order's fields directly; `status` and `assigned` are the values
        before the strategy ran, and only changes are seen. Both changes happened before any event, so a status
        change carries the ``agv`` change in its deltas (``ReturnToOrigin`` sets ``PENDING`` and clears the AGV);
        an ``agv`` change alone emits ``order.unassigned`` or ``order.assigned``.
        """
        current = order.assigned_agv
        if order.status is not status:
            self._status_changed(order, status, "load_recovery", with_agv=current is not assigned)
            return
        if current is assigned:
            return
        env = self.env
        if current is None:
            if env.wants(OrderUnassigned):
                env.emit(
                    OrderUnassigned(order=order.id, agv=agv.id, deltas=Deltas.build().set(order.id, "agv", None).done())
                )
        elif env.wants(OrderAssigned):
            env.emit(
                OrderAssigned(
                    order=order.id, agv=current.id, deltas=Deltas.build().set(order.id, "agv", current.id).done()
                )
            )

    def _retire_if_terminal(self, order: TransferOrder) -> None:
        """Retire `order` if its status is terminal and it is still live (spec §5.1)."""
        if order.status in TERMINAL_STATUSES and self.env.entities.is_live(order):
            self._requeues.pop(order.id, None)
            self.env.entities.retire(order)

    def _dispatch(self, order: TransferOrder, agv: AGV) -> None:
        """Spawn a mission process for the given order/AGV pair.

        Eagerly sets the order status and AGV state so that subsequent
        ``submit()`` calls in the same simulation step see the AGV as busy.
        """
        env = self.env
        order.dispatched_at = env.now
        self._set_status(order, OrderStatus.DISPATCHED, "dispatched")
        order.assigned_agv = agv
        agv.order = order
        if env.wants(OrderAssigned):
            env.emit(
                OrderAssigned(
                    order=order.id,
                    agv=agv.id,
                    deltas=Deltas.build().set(order.id, "agv", agv.id).set(agv.id, "order", order.id).done(),
                )
            )
        self._transition_agv(agv, AGVState.UNLOADED_TRAVEL)
        self._made_way_from.pop(agv, None)  # a mission starts: make-way moves may go anywhere again (spec §7.10)

        process = self.env.process(self._run_mission(order, agv))
        self._active_missions[order.id] = process
        self._agv_mission[agv] = order

        # Fire hooks
        for cb in self._hooks_on_order_dispatched:
            cb(order, agv)

    def _require_current_node(self, agv: AGV) -> Node:
        """Return the AGV's current node, or fail on a broken mission invariant."""
        if agv.current_node is None:
            raise RuntimeError(f"{agv.agv_id} has no current node")
        return agv.current_node

    def _run_mission(self, order: TransferOrder, agv: AGV) -> ProcessGenerator:
        """Full mission lifecycle as a SimPy process."""
        mission = self.env.active_process
        notify_idle = False
        gave_up_before_pickup = False
        try:
            if order.id in self._cancelled_missions:
                # Cancelled before the mission ran (its interrupt is still pending and is dropped when the process
                # ends): nothing was done, so nothing is undone, and the order is not touched again.
                self._transition_agv(agv, AGVState.IDLE)
                notify_idle = True
                return

            # 1. Travel empty to origin output bay
            # (order.status, dispatched_at, and AGV state are set eagerly in _dispatch)
            origin_output_bay = self.best_bay(agv, order.origin.output_bays)
            outcome = yield from self._executor.travel(agv, origin_output_bay, loaded=False)
            if outcome is TravelOutcome.NO_ROUTE:
                self._set_status(order, OrderStatus.FAILED, "travel_failed")
                self._transition_agv(agv, AGVState.IDLE)
                return
            if outcome is TravelOutcome.GAVE_UP:  # before pickup, so the order goes back to the pending queue (§8.2)
                self._requeue_for_traffic(order, agv)
                self._transition_agv(agv, AGVState.IDLE)
                notify_idle = gave_up_before_pickup = True
                return

            # 2. Pick
            self._set_status(order, OrderStatus.PICKING, "arrived_at_origin")
            self._transition_agv(agv, AGVState.SERVICE)

            def _mark_pick_committed() -> None:
                self._committed_picks[order.id] = (order.origin, order.sku, order.quantity)

            yield from order.origin.pick(order.sku, order.quantity, on_committed=_mark_pick_committed)
            del self._committed_picks[order.id]
            self._set_load(agv, {order.sku: order.quantity}, picked=order)
            yield self.env.timeout(agv.sample_load_time())

            # Fire pickup hooks
            for cb in self._hooks_on_pickup_complete:
                cb(order, agv)

            # 3. Travel loaded to destination input bay
            self._set_status(order, OrderStatus.IN_TRANSIT, "picked")
            self._trigger_event_driven_replenishment(order.origin)
            self._transition_agv(agv, AGVState.LOADED_TRAVEL)

            dest_input_bay = self.best_bay(agv, order.destination.input_bays, load_weight=agv.load_weight)
            outcome = yield from self._executor.travel(agv, dest_input_bay, loaded=True)
            self._refuse_give_up_with_cargo(agv, outcome)
            if outcome is TravelOutcome.NO_ROUTE:
                if agv.loaded:
                    yield from self._return_cargo_to_origin(order, agv)
                self._set_status(order, OrderStatus.FAILED, "travel_failed")
                self._transition_agv(agv, AGVState.IDLE)
                return

            # 4. Deliver
            self._set_status(order, OrderStatus.DELIVERING, "arrived_at_destination")
            self._transition_agv(agv, AGVState.SERVICE)
            yield from order.destination.put(order.sku, order.quantity)
            self._set_load(agv, None)
            yield self.env.timeout(agv.sample_unload_time())
            order.delivered_at = self.env.now
            self._set_status(order, OrderStatus.COMPLETED, "delivered")

            # 5. Post-mission
            for cb in self._hooks_on_delivery_complete:
                cb(order, agv)
            yield from self._rest(agv)

            # Go IDLE
            self._transition_agv(agv, AGVState.IDLE)
            notify_idle = True

        except simpy.Interrupt:
            # Recovery owns cargo/inventory until it finishes. Further interrupts
            # are merged here rather than injected into a half-finished rollback.
            recovery = self.env.process(self._recover_mission(order, agv))
            while True:
                try:
                    yield recovery
                    break
                except simpy.Interrupt:
                    if recovery.triggered and not recovery.ok:
                        raise  # a failure inside recovery is not a new interrupt of this mission
                    continue
            if order.id in self._cancelled_missions and order.status != OrderStatus.CANCELLED:
                self._set_status(order, OrderStatus.CANCELLED, "cancelled")
            self._transition_agv(agv, AGVState.IDLE)
            notify_idle = True

        finally:
            # A failed run is left as it was at the failure (design §5.7): its failure is propagating through this
            # mission, which cleans up nothing and emits nothing.
            if self.env.failure is None:
                # Cleanup mission tracking
                self._cancelled_missions.discard(order.id)
                if self._active_missions.get(order.id) is mission:
                    self._active_missions.pop(order.id)
                if self._agv_mission.get(agv) is order:
                    self._agv_mission.pop(agv)
                if agv.order is order:
                    agv.order = None
                    env = self.env
                    if env.wants(OrderUnassigned):
                        env.emit(
                            OrderUnassigned(
                                order=order.id, agv=agv.id, deltas=Deltas.build().set(agv.id, "order", None).done()
                            )
                        )
                # A generator closed unfinished (the process is discarded, e.g. garbage-collected) retires nothing.
                closed = isinstance(sys.exc_info()[1], GeneratorExit)
                if not closed:
                    self._retire_if_terminal(order)

                # Hooks may dispatch immediately, so all old mission ownership must
                # be gone before the AGV is offered to user code.
                if notify_idle:
                    for cb in self._hooks_on_agv_idle:
                        cb(agv)
                if gave_up_before_pickup:
                    # The controller is told first, so that the AGV can make way, and the pending-queue check of this
                    # instant does not hand the order back to the AGV that gave it up (spec §8.2).
                    self._notify_idle(agv)
                    self._withheld = (order, agv)
                    try:
                        self._check_pending_queue()
                    finally:
                        self._withheld = None
                else:
                    self._check_pending_queue()
                    if not closed:
                        self._notify_idle(agv)

    def _recover_mission(self, order: TransferOrder, agv: AGV) -> ProcessGenerator:
        """Finish an interrupted mission without exposing rollback to more interrupts."""
        # H5: Roll back committed but unloaded pick (inventory deducted
        # inside warehouse.pick() but not yet assigned to agv.current_load).
        committed = self._committed_picks.pop(order.id, None)
        if committed is not None:
            wh, sku, qty = committed
            yield from wh.put(sku, qty)

        if order.status in TERMINAL_STATUSES and order.status != OrderStatus.CANCELLED:
            return

        if order.status != OrderStatus.CANCELLED:
            # Not an explicit cancellation — handle gracefully
            if agv.loaded:
                # Has cargo — delegate to load recovery strategy for intent
                status_before, assigned_before = order.status, order.assigned_agv
                yield from self._load_recovery_strategy.recover(order, agv, self)
                self._after_load_recovery(order, agv, status_before, assigned_before)
                if order.id in self._cancelled_missions and order.status != OrderStatus.CANCELLED:
                    self._set_status(order, OrderStatus.CANCELLED, "cancelled")

                if order.status == OrderStatus.IN_TRANSIT and agv.loaded:
                    # S6: ResumeDelivery — re-travel to destination from current position
                    dest_input_bay = self.best_bay(agv, order.destination.input_bays, load_weight=agv.load_weight)
                    self._transition_agv(agv, AGVState.LOADED_TRAVEL)
                    outcome = yield from self._executor.travel(agv, dest_input_bay, loaded=True)
                    self._refuse_give_up_with_cargo(agv, outcome)
                    if outcome is TravelOutcome.NO_ROUTE:
                        # H1 fix: fall back to return-to-origin, then drop
                        yield from self._return_cargo_to_origin(order, agv)
                        self._set_status(order, OrderStatus.FAILED, "travel_failed")

                    if order.status == OrderStatus.CANCELLED:
                        yield from self._return_cargo_to_origin(order, agv)
                    elif order.status == OrderStatus.IN_TRANSIT:
                        # Successfully re-traveled — complete delivery
                        self._set_status(order, OrderStatus.DELIVERING, "arrived_at_destination")
                        self._transition_agv(agv, AGVState.SERVICE)
                        yield from order.destination.put(order.sku, order.quantity)
                        self._set_load(agv, None)
                        yield self.env.timeout(agv.sample_unload_time())
                        if order.id in self._cancelled_missions:
                            return
                        order.delivered_at = self.env.now
                        self._set_status(order, OrderStatus.COMPLETED, "delivered")

                        for cb in self._hooks_on_delivery_complete:
                            cb(order, agv)
                elif agv.loaded:
                    # ReturnToOrigin (or similar) — physically return cargo
                    yield from self._return_cargo_to_origin(order, agv)
                    if order.status == OrderStatus.PENDING:
                        self._pending_add(order)
                        self._ensure_pending_retry_loop()
            else:
                # Before pickup — re-queue
                self._set_status(order, OrderStatus.PENDING, "interrupted")
                self._unassign_order(order, agv)
                self._pending_add(order)
                self._ensure_pending_retry_loop()
        else:
            # Explicit cancellation — physically return cargo to origin
            if agv.loaded:
                yield from self._return_cargo_to_origin(order, agv)
            # Ensure status stays CANCELLED (may have been changed by _return_cargo_to_origin)
            self._set_status(order, OrderStatus.CANCELLED, "cancelled")

    def give_ups(self, agv: AGV) -> int:
        """The give-ups of the mission of `agv`'s travel so far: the ``give_ups`` hook of the executor (design §5.7,
        ``TravelHost``).

        For an order mission before pickup (its order is ``DISPATCHED``), the times the order was requeued for
        traffic; 0 for a travel with no such order (repositioning, make way, clearing a service node, charging after a
        mission).
        """
        order = self._agv_mission.get(agv)
        if order is None or order.status is not OrderStatus.DISPATCHED:
            return 0
        return self._requeues.get(order.id, 0)

    def may_give_up(self, agv: AGV, retry_after: float) -> bool:
        """Whether the travel of `agv` may give up now: the ``give_up`` hook of the executor (spec §8.2,
        ``TravelHost``).

        Never with cargo on board; otherwise always. The bound on an order's give-ups is the traffic policy's, which
        reads them through :meth:`give_ups`. The delay `retry_after` is ignored: an order given up goes back to the
        pending queue, whose loop retries it.
        """
        return not agv.loaded

    def _refuse_give_up_with_cargo(self, agv: AGV, outcome: TravelOutcome) -> None:
        """Fail loudly when a travel with cargo on board ended with ``GAVE_UP``. The ``give_up`` hook refuses such a
        travel, so only a controller that ends a travel with ``GaveUp`` without asking the hook can cause this."""
        if outcome is TravelOutcome.GAVE_UP:
            raise RuntimeError(
                f"{type(self.traffic_controller).__name__} ended a travel of {agv.agv_id} with cargo on board with "
                "GaveUp; a travel with cargo refuses to give up"
            )

    def _requeue_for_traffic(self, order: TransferOrder, agv: AGV) -> None:
        """Put the order of a mission that gave up before pickup back to ``PENDING``, unassigned, at the end of the
        pending queue (spec §8.2); the mission counts one more requeue of the order."""
        self._requeues[order.id] = self._requeues.get(order.id, 0) + 1
        self._set_status(order, OrderStatus.PENDING, "traffic_requeued")
        self._unassign_order(order, agv)
        self._pending_add(order)
        self._ensure_pending_retry_loop()

    @property
    def service_nodes(self) -> frozenset[Node]:
        """The nodes AGVs should not idle on: the bays of the fleet's warehouses and the nodes of its charging
        stations (spec §7.10)."""
        nodes = {station.node for station in self.charging_stations}
        for warehouse in self.warehouses:
            nodes.update(warehouse.input_bays)
            nodes.update(warehouse.output_bays)
        return frozenset(nodes)

    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Sequence[AGV] = ()) -> bool:
        """Move the idle `agv` out of the way of the waiting AGVs `concerned`, to `target` or, without one, to the node
        of the standard search for an idle AGV (spec §7.9, §7.10); whether a move was started. When that search finds
        no node, a service node or a root of capacity above 1 is taken under the same rules (the fallback of §7.9).

        Nothing happens, and false is returned, for an AGV that is not idle (one already making way is not), when there
        is no target, when the target is the AGV's own node, a node the router cannot reach from the AGV's node
        (asked with purpose ``make_way``, for a target that was given) or a parking area without a free slot, and when
        the AGV's previous make-way move ended at the current time on the node it started from (so that a move that
        fails at once is not repeated without time passing). A node the AGV has made way from in the current chain of
        moves is not a target: a given one is refused and the search skips it. Nor does a move start from such a node:
        a move cut short before its target (a deadlock it gives up, which a travel without an order always does) can
        leave the AGV on a node it left, and every move started from it would add nothing to the chain. Each move of a
        chain therefore starts from a new node, which bounds a chain by the number of nodes. The chain ends when the
        AGV starts an order mission or becomes idle where it blocks no wait. Otherwise
        the AGV leaves ``IDLE`` at once (``UNLOADED_TRAVEL``), a travel with purpose ``make_way`` runs as a process, and
        when it ends, whatever the outcome, the AGV is ``IDLE`` again and the ``on_agv_idle`` hooks and the
        pending-queue check run as after any mission.
        """
        origin = agv.current_node
        if agv.state is not AGVState.IDLE or origin is None:
            return False
        if self._returned.get(agv) == (float(self.env.now), origin):
            return False
        left = self._made_way_from.get(agv, set())
        if origin in left:  # the chain came back to a node it left: a move cut short would start again for ever
            return False
        if target is None:
            exclude = sorted(left, key=lambda n: n.id)
            target = standard_target(self, agv, concerned=concerned, idle=True, purpose="make_way", exclude=exclude)
            if target is None:  # the fallback: a service node or a root with room to spare (spec §7.9)
                target = standard_target(
                    self, agv, concerned=concerned, idle=True, purpose="make_way", exclude=exclude, roomy=True
                )
        elif target in left or (target != origin and not self._reachable(agv, origin, target)):
            return False
        if target is None or target == origin or not self._take_slot(agv, target):
            return False
        self._made_way_from.setdefault(agv, set()).add(origin)
        self._transition_agv(agv, AGVState.UNLOADED_TRAVEL)
        self.env.process(self._make_way_move(agv, target))
        return True

    def _reachable(self, agv: AGV, origin: Node, target: Node) -> bool:
        """Whether the router finds a route for a make-way move of `agv` from `origin` to `target`."""
        request = RouteRequest(agv, origin, target, 0.0, purpose="make_way")
        return self.router.route(request, self.traffic_controller.view) is not None

    def _make_way_move(self, agv: AGV, target: Node) -> ProcessGenerator:
        """The process of one make-way move: the travel, then the idle bookkeeping of a finished mission."""
        origin = self._require_current_node(agv)
        yield from self._idle_travel(agv, target, "make_way")
        if agv.current_node == origin:
            self._returned[agv] = (float(self.env.now), origin)
        self._transition_agv(agv, AGVState.IDLE)
        for cb in self._hooks_on_agv_idle:
            cb(agv)
        self._check_pending_queue()
        self._notify_idle(agv)

    def _notify_idle(self, agv: AGV) -> None:
        """Tell the traffic controller that `agv` became idle where it stands, unless the hooks or the dispatch of a
        pending order already took it out of ``IDLE`` (spec §7.1, §7.10).

        An AGV still idle afterwards that blocks no wait ends its chain of make-way moves: the nodes it made way from
        are forgotten."""
        if agv.state is AGVState.IDLE:
            controller = self.traffic_controller
            controller.idle(agv)
            if agv.state is AGVState.IDLE and not controller.view.waiting_on(agv):
                self._made_way_from.pop(agv, None)

    def _rest(self, agv: AGV) -> ProcessGenerator:
        """Decide where `agv` rests at the end of a mission, where it stands (spec §7.10): with a low battery it charges
        (and then only clears a service node); otherwise the repositioning policy is asked and the AGV travels to the
        node it names, taking a parking slot there; where the policy names none, a service node is cleared. The caller
        makes the AGV ``IDLE``."""
        # Battery check after mission
        target = None
        gave_up = False
        agv.accrue_idle_power()  # the level the check reads includes the idle power of the waits of the mission
        if _battery(agv).is_low and self.charging_stations:
            gave_up = (yield from self._charge_agv(agv)) is TravelOutcome.GAVE_UP
        else:
            # Repositioning
            repo_ctx = RepositioningContext(
                graph=self.graph,
                parking_areas=self.parking_areas,
                charging_stations=self.charging_stations,
                fleet=self.fleet,
                router=self.router,
                view=self.traffic_controller.view,
            )
            target = self._repositioning_policy.reposition(agv, repo_ctx)
            if target is not None and target != agv.current_node:
                if self._take_slot(agv, target):
                    self._transition_agv(agv, AGVState.UNLOADED_TRAVEL)
                    outcome = yield from self._idle_travel(agv, target)
                    if outcome is TravelOutcome.NO_ROUTE:
                        self.env.warning(
                            f"Repositioning failed for {agv.agv_id} — no path to {target.id}",
                            component="FleetCoordinator",
                        )
                else:  # a full parking area is not a valid target (spec §7.10)
                    target = None

        # Clear a service node the AGV would otherwise idle on (not after a travel that gave up: it idles in place)
        if not gave_up and target is None:
            yield from self._clear_service_node(agv)

    def _clear_service_node(self, agv: AGV) -> ProcessGenerator:
        """Move `agv` off the service node it would idle on, to the standard-search node (spec §7.10).

        Only with ``clear_service_nodes``, a traffic controller that controls occupancy and an empty pending queue (the
        AGV is about to be dispatched where it stands). Returns the outcome of the travel, or None when the AGV stays
        (not on a service node, or no target).
        """
        if not self.clear_service_nodes or not self.traffic_controller.controls_occupancy or self._pending_queue:
            return None
        if agv.current_node not in self.service_nodes:
            return None
        target = standard_target(self, agv, idle=True, purpose="clear_node")
        if target is None or not self._take_slot(agv, target):
            return None
        self._transition_agv(agv, AGVState.UNLOADED_TRAVEL)
        return (yield from self._idle_travel(agv, target, "clear_node"))

    def _idle_travel(self, agv: AGV, target: Node, purpose: str = "travel") -> ProcessGenerator:
        """Travel `agv` unloaded to `target` and return the outcome. The parking slot that :meth:`_take_slot` took for
        `target` stays taken when the travel departs from `target` (a step aside through it) and is given back,
        whatever the outcome and for an interrupt, unless the AGV stands on `target` (an interrupt takes effect at the
        first node where the AGV can be at rest, which may be `target`)."""
        self._trips[agv] = target
        try:
            outcome = yield from self._executor.travel(agv, target, loaded=False, purpose=purpose)
        except simpy.Interrupt:
            self._release_slots_unless_there(agv, target)
            raise
        finally:
            del self._trips[agv]
        if outcome is not TravelOutcome.ARRIVED:
            self._release_slots_unless_there(agv, target)
        return outcome

    # Parking slots (spec §7.10)

    def _take_slot(self, agv: AGV, target: Node) -> bool:
        """Take a slot for `agv` in the first parking area at `target` that has one, at once, and return true.

        True without a slot when `target` is not the node of a parking area; false when it is and every area there is
        full (nothing is taken).
        """
        areas = [area for area in self.parking_areas if area.node == target]
        if not areas:
            return True
        for area in areas:
            if area.available_capacity > 0:
                for _ in area.enter(agv):  # the request is granted already: the process yields it once and ends
                    pass
                self._slots.setdefault(agv, []).append(area)
                return True
        return False

    def departed(self, agv: AGV, node: Node) -> None:
        """`agv` leaves `node` for another node (``TravelHost``): the slots it holds in the parking areas at `node` go
        back, unless `node` is the target of its idle travel in progress, which comes back to it (:meth:`_idle_travel`
        gives that slot back if the travel ends elsewhere)."""
        if self._trips.get(agv) != node:
            self._release_slots(agv, node)

    def _release_slots_unless_there(self, agv: AGV, node: Node) -> None:
        """Give back the slots `agv` holds at `node` unless it stands on `node`."""
        if agv.current_node != node:
            self._release_slots(agv, node)

    def _release_slots(self, agv: AGV, node: Node) -> None:
        """Give back the slots `agv` holds in the parking areas at `node`."""
        areas = self._slots.get(agv)
        if areas is None:
            return
        for area in [area for area in areas if area.node == node]:
            areas.remove(area)
            area.leave(agv)
        if not areas:
            del self._slots[agv]

    def _initial_placement(self) -> None:
        """Activation initializer: place every AGV that has a node with the traffic controller (S1).

        The controller raises `RuntimeError` when a starting node cannot be held.
        """
        for agv in self.fleet:
            if agv.current_node is not None:
                self.traffic_controller.place(agv, agv.current_node)

    def _charge_agv(self, agv: AGV, station: ChargingStation | None = None) -> ProcessGenerator:
        """Navigate to a charging station and recharge.

        Returns ``TravelOutcome.GAVE_UP`` when the travel to the station gave up (the AGV stands where it stopped,
        nothing was charged), and None otherwise.
        """
        if station is None:
            station = self._find_reachable_charger(agv) or self._find_nearest_charger(agv)
        if station is None:
            self.env.warning(
                f"No charging station available for {agv.agv_id}",
                component="FleetCoordinator",
            )
            return

        self._low_battery_flags.add(agv)

        for cb in self._hooks_on_battery_low:
            cb(agv)

        # Fire the constructor-supplied low-battery callback (may be a generator).
        # If the callback returns a generator, yield from it and return — the
        # callback overrides the default charging behaviour.
        if self._on_low_battery is not None:
            result = self._on_low_battery(agv)
            if result is not None:
                yield from result
                self._low_battery_flags.discard(agv)
                return

        # Travel to charging station
        if agv.current_node is None:
            self._low_battery_flags.discard(agv)
            return
        current_node = agv.current_node
        if current_node != station.node:
            self._transition_agv(agv, AGVState.UNLOADED_TRAVEL)
            outcome = yield from self._executor.travel(agv, station.node, loaded=False)
            if outcome is not TravelOutcome.ARRIVED:
                self._low_battery_flags.discard(agv)
                return outcome if outcome is TravelOutcome.GAVE_UP else None

        # Charge: the wait for a slot, then the charge (design W19)
        self._transition_agv(agv, AGVState.CHARGING_WAIT)
        for cb in self._hooks_on_charging_started:
            cb(agv, station)

        yield from station.recharge(agv, on_granted=lambda: self._transition_agv(agv, AGVState.CHARGING))

        for cb in self._hooks_on_charging_complete:
            cb(agv, station)

        self._low_battery_flags.discard(agv)

    def _drop_cargo(self, agv: AGV) -> None:
        """Record dropped cargo at AGV's current location and clear the load."""
        if agv.current_load and agv.current_node is not None:
            for sku, qty in agv.current_load.items():
                self._dropped_cargo.append((self.env.now, agv.current_node, sku, qty))
                for cb in self._hooks_on_cargo_dropped:
                    cb(agv, agv.current_node, sku, qty)
        self._set_load(agv, None)

    def _return_cargo_to_origin(self, order: TransferOrder, agv: AGV) -> ProcessGenerator:
        """Navigate AGV to origin and put cargo back. Falls back to drop if travel fails."""
        if not agv.current_load:
            return

        current_node = self._require_current_node(agv)
        origin_bay = self.best_bay(agv, order.origin.input_bays, load_weight=agv.load_weight)
        if current_node != origin_bay:
            self._transition_agv(agv, AGVState.LOADED_TRAVEL)
            outcome = yield from self._executor.travel(agv, origin_bay, loaded=True)
            self._refuse_give_up_with_cargo(agv, outcome)
            if outcome is not TravelOutcome.ARRIVED:
                self._drop_cargo(agv)
                self._set_status(order, OrderStatus.FAILED, "cargo_dropped")
                return

        for sku, qty in agv.current_load.items():
            yield from order.origin.put(sku, qty)
        self._set_load(agv, None)

    def best_bay(self, agv: AGV, bays: Sequence[Node], *, load_weight: float = 0.0) -> Node:
        """The bay of `bays` that `agv` reaches from its current node at the least router cost (spec §10.4).

        The router is asked as for the travel to the bay, with `load_weight` and the purpose ``"travel"``
        (:func:`~simulatte.intralogistics.policies.ranking_route`). Among bays of equal cost the first in `bays` wins;
        when none is reachable, the first bay is returned. An AGV without a node raises `RuntimeError`.
        :meth:`Warehouse.nearest_input_bay` and :meth:`Warehouse.nearest_output_bay` rank by chord distance instead
        and are not used here.
        """
        self._require_current_node(agv)
        router, view = self.router, self.traffic_controller.view

        def cost(bay: Node) -> float:
            route = ranking_route(router, view, agv, bay, load_weight)
            return math.inf if route is None else route.cost

        return min(bays, key=cost)

    def _dispatch_context(self) -> DispatchContext:
        """The context of the dispatch strategy's decisions: the fleet's graph, router and traffic view."""
        return DispatchContext(self.graph, self.router, self.traffic_controller.view)

    def _find_nearest_charger(self, agv: AGV) -> ChargingStation | None:
        """The charging station `agv` reaches at the least router cost of the unloaded travel to it, the first of
        ``charging_stations`` among equal costs; None when none is reachable."""
        if not self.charging_stations or agv.current_node is None:
            return None
        router, view = self.router, self.traffic_controller.view
        best: tuple[float, ChargingStation] | None = None
        for cs in self.charging_stations:
            route = ranking_route(router, view, agv, cs.node)
            if route is not None and (best is None or route.cost < best[0]):
                best = (route.cost, cs)
        return None if best is None else best[1]

    def _find_reachable_charger(self, agv: AGV) -> ChargingStation | None:
        """The charging station `agv` can reach with its battery level now at the least router cost, the first of
        ``charging_stations`` among equal costs; None when none is reachable.

        The energy is estimated on the route the router gives for the unloaded travel to the station, the route the
        executor will travel, from the arc lengths: arc by arc at the arc cap for a profile with limits
        (:func:`~simulatte.intralogistics.travel.estimate_arc_energy`, spec §9.5), else from the route's length at the
        profile's average speed.
        """
        if not self.charging_stations or agv.current_node is None:
            return None

        router, view, graph = self.router, self.traffic_controller.view, self.graph
        battery, level = _battery(agv), _level_now(agv)
        capacity = battery.capacity
        level_pct = level / capacity if capacity > 0 else 0.0
        reachable: list[tuple[float, ChargingStation]] = []
        for cs in self.charging_stations:
            route = ranking_route(router, view, agv, cs.node)
            if route is None:
                continue
            _check_route(self, route, agv.current_node, cs.node)
            path = route.nodes
            # Estimate energy cost to get there
            profile = agv.agv_type.speed_profile
            if isinstance(profile, KinematicProfile):
                # arc by arc at the arc cap (spec §9.5)
                kin = profile.limits(0.0, level_pct)
                parts: list[float] = []
                for u, v in zip(path, path[1:]):
                    arc = graph.arc_between(u, v)
                    assert arc is not None
                    parts.append(estimate_arc_energy(battery, kin, graph.length(u, v), 0.0, arc.speed_limit))
                energy_needed = math.fsum(parts)
            else:
                total_length = graph.path_length(path)
                est_travel_time = profile.travel_time(total_length, 0.0, level_pct)
                est_avg_speed = total_length / est_travel_time if est_travel_time > 0 else 0.0
                energy_needed = battery.estimate_energy(total_length, 0.0, est_avg_speed)
            if level >= energy_needed:
                reachable.append((route.cost, cs))

        if not reachable:
            return None
        return min(reachable, key=lambda x: x[0])[1]

    def _check_pending_queue(self) -> None:
        """Try pending orders; a saturated fleet need not rescan its compatible backlog.

        Built-in strategies only select idle AGVs. Custom strategies (including
        subclasses) keep receiving the full fleet on every retry tick.
        """
        if not self._pending_queue:
            return

        builtin = type(self._dispatch_strategy) in (NearestIdleStrategy, RoundRobinStrategy)
        idle = [agv for agv in self.fleet if agv.state == AGVState.IDLE] if builtin else []
        if builtin and not idle:
            # Impossible orders must still exhaust their retries while all AGVs
            # are busy. Compatible orders wait for availability without spending
            # the retry budget or walking the backlog on every timer tick.
            orders: list[TransferOrder] | deque[TransferOrder] = list(self._pending_unserviceable.values())
        elif not builtin or self._hooks_on_order_dispatched:
            # User dispatch hooks may submit/cancel orders while this scan runs.
            orders = list(self._pending_queue)
        else:
            # No user dispatch hooks can mutate the deque during iteration.
            # Remove dispatched/failed orders only after the scan.
            orders = self._pending_queue

        dispatched: list[TransferOrder] = []
        failed: list[TransferOrder] = []
        context = self._dispatch_context()
        for order in orders:
            if builtin and not idle and order.id not in self._pending_unserviceable:
                break
            candidates = idle if builtin else self.fleet
            withheld = self._withheld
            if withheld is not None and withheld[0] is order:  # not offered to the AGV that just gave it up
                candidates = [a for a in candidates if a is not withheld[1]]
            agv = self._dispatch_strategy.select(order, candidates, context)
            if agv is not None:
                dispatched.append(order)
                self._dispatch_retries.pop(order.id, None)
                self._dispatch(order, agv)
                if builtin:
                    idle = [a for a in idle if a.state == AGVState.IDLE]
            elif withheld is not None and withheld[0] is order:
                continue  # waits for a later check; no retry is spent on an order that was not offered
            else:
                capable_agvs = [a for a in self.fleet if a.can_carry(order.sku, order.quantity)]
                if capable_agvs:
                    self._pending_unserviceable.pop(order.id, None)
                    if not any(a.state == AGVState.IDLE for a in capable_agvs):
                        continue
                elif builtin:
                    self._pending_unserviceable[order.id] = order
                self._dispatch_retries[order.id] = self._dispatch_retries.get(order.id, 0) + 1
                if self._dispatch_retries[order.id] >= self._max_dispatch_retries:
                    failed.append(order)

        for order in dispatched:
            self._pending_remove(order)

        for order in failed:
            self._pending_remove(order)
            self._set_status(order, OrderStatus.FAILED, "retries_exhausted")
            self._retire_if_terminal(order)

        if self._pending_queue:
            self._ensure_pending_retry_loop()

    def _needs_retry_ticks(self) -> bool:
        """Whether the pending queue needs the periodic retry (spec §8.4).

        A custom dispatch strategy is polled for as long as an order is pending. With a built-in strategy dispatch is
        restarted by every transition to ``IDLE``, so ticks are needed only to count retries: for an order no AGV can
        carry, and for an order an idle AGV that can carry it was not selected for (a route it cannot take).
        """
        if not self._pending_queue:
            return False
        if type(self._dispatch_strategy) not in (NearestIdleStrategy, RoundRobinStrategy):
            return True
        if self._pending_unserviceable:
            return True
        idle = [agv for agv in self.fleet if agv.state == AGVState.IDLE]
        return bool(idle) and any(
            agv.can_carry(order.sku, order.quantity) for order in self._pending_queue for agv in idle
        )

    def _ensure_pending_retry_loop(self) -> None:
        if not self._pending_retry_scheduled and self._needs_retry_ticks():
            self._pending_retry_scheduled = True
            self.env.process(self._pending_retry_loop())

    def _pending_retry_loop(self) -> ProcessGenerator:
        while self._needs_retry_ticks():
            yield self.env.timeout(self._pending_retry_delay)
            self._check_pending_queue()
        self._pending_retry_scheduled = False

    def _in_transit_orders(self) -> list[TransferOrder]:
        return [
            order
            for order in self._agv_mission.values()
            if order.status not in {OrderStatus.COMPLETED, OrderStatus.CANCELLED, OrderStatus.FAILED}
        ]

    def _trigger_event_driven_replenishment(self, warehouse: Warehouse) -> None:
        for policy, monitored_wh in self._event_driven_policies:
            if monitored_wh is warehouse:
                new_orders = policy.check(warehouse, self.warehouses, self._in_transit_orders())
                for order in new_orders:
                    self.submit(order)

    def _replenishment_loop(
        self,
        policy: ReplenishmentPolicy,
        warehouse: Warehouse,
        interval: float,
    ) -> ProcessGenerator:
        """Periodic process that checks a replenishment policy and submits orders."""
        while True:
            yield self.env.timeout(interval)
            new_orders = policy.check(warehouse, self.warehouses, self._in_transit_orders())
            for order in new_orders:
                self.submit(order)


def _battery(agv: AGV) -> Battery:
    """The battery of a vehicle of ``FleetCoordinator``, which refuses a type whose battery is switched off."""
    battery = agv.battery
    assert battery is not None
    return battery


def _level_now(agv: AGV) -> float:
    """``battery_level_now()`` of a vehicle of ``FleetCoordinator``, which has a battery."""
    level = agv.battery_level_now()
    assert level is not None
    return level


# ----------------------------------------------------------------------------------------------------------
# The fleet of missions (design §5.3)
# ----------------------------------------------------------------------------------------------------------

SendPurpose = Literal["rest", "make_way", "charging"]
"""The purpose of a move without a pallet (:meth:`Fleet.send`); it is the reason of the move's ``agv.routed``."""

_SEND_PURPOSES = frozenset({"rest", "make_way", "charging"})

_OVER = frozenset({MissionState.CONCLUDED, MissionState.REVOKED})


class _Coordinator(Protocol):
    """What a fleet asks of the coordinator that took it: to raise a trigger and to make way."""

    def raise_trigger(self, trigger: StrEnum, subject: object | None = None) -> None: ...

    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Sequence[AGV] = ()) -> bool: ...


class MissionRules:
    """The hook of a layer above in the commands of a :class:`Fleet` (design W49); every method does nothing here.

    The ``check_*`` methods are called inside the command's validation, after the fleet's own checks and before its
    route checks, and return the name of the rule a decision breaks (a name of
    :data:`~simulatte.intralogistics.control.RULES`, see ``register_rules``) or None. The notifications are called once
    the command is applied: ``confirmed``, ``revoked`` and ``replaced`` at the end of ``assign``, ``revoke`` and
    ``replace_pallet``; ``charging`` at the start of applying ``charge``, before the charge's reservation or request;
    ``concluded`` after ``mission.concluded``; ``departed`` for every node a vehicle of the fleet leaves, after the
    fleet's own handling of it (a parking or station place).
    """

    def check_assign(
        self, fleet: Fleet, pallet: Pallet, destination: Position, agv: AGV, after: Mission | None
    ) -> str | None:
        return None

    def check_revoke(self, mission: Mission) -> str | None:
        return None

    def check_replace(self, mission: Mission, pallet: Pallet) -> str | None:
        return None

    def check_charge(self, agv: AGV, station: ChargingStation) -> str | None:
        return None

    def confirmed(self, mission: Mission) -> None:
        pass

    def revoked(self, mission: Mission) -> None:
        pass

    def replaced(self, mission: Mission, previous: Pallet) -> None:
        pass

    def charging(self, agv: AGV) -> None:
        pass

    def concluded(self, mission: Mission) -> None:
        pass

    def departed(self, agv: AGV, node: Node) -> None:
        pass


class Fleet(Entity, kind="fleet"):
    """Vehicles of one type, their missions and the commands that change them (design §5.3, W25, W29).

    The fleet takes no decision: it never chooses a vehicle, a charger, a parking area, a position or a moment. Its
    commands, :meth:`assign`, :meth:`revoke`, :meth:`replace_pallet`, :meth:`send` and :meth:`charge`, may be called by
    any code at any time; each validates completely before it changes anything and either applies completely or raises
    :class:`~simulatte.intralogistics.control.InvalidDecision` with the rule it breaks, changing nothing. A layer above
    adds its checks and notifications through `rules` (W49). Its :attr:`executor` carries out the missions, moves and
    charges and is the :class:`~simulatte.intralogistics.travel.TravelHost` of the fleet's travels.

    The vehicles share one ``AGVType`` (``ValueError`` otherwise); the fleet takes each (``agv.fleet``,
    ``fleet.agv_added``) and places it with the traffic controller at activation. ``traffic_controller`` defaults to
    :class:`~simulatte.intralogistics.traffic.FreeFlowController`, ``router`` to
    :class:`~simulatte.intralogistics.routing.ShortestDistanceRouter`. ``coordinator`` is set by the coordinator that
    takes the fleet; without one, a mission given to an idle vehicle starts at once, a vehicle that becomes idle is
    passed to the traffic controller's ``idle``, and :meth:`make_way` refuses. Its id is ``name`` when given,
    otherwise ``fleet-<n>``. Its state is the kind's (:data:`FLEET_STATE`): ``pending``, always empty, and the traffic
    counters of its vehicles.
    """

    state_schema: ClassVar[StateSchema] = FLEET_STATE

    def __init__(
        self,
        *,
        env: Environment,
        graph: GraphRef,
        vehicles: Sequence[AGV],
        parking_areas: Sequence[ParkingArea] = (),
        charging_stations: Sequence[ChargingStation] = (),
        traffic_controller: TrafficController | None = None,
        router: Router | None = None,
        lookahead_margin: float = 0.0,
        rules: MissionRules | None = None,
        name: str | None = None,
        label: str | None = None,
    ) -> None:
        if not (math.isfinite(lookahead_margin) and lookahead_margin >= 0):
            raise ValueError(f"lookahead_margin must be finite and >= 0, got {lookahead_margin}")
        vehicles = tuple(vehicles)
        if vehicles and any(agv.agv_type != vehicles[0].agv_type for agv in vehicles):
            names = sorted({agv.agv_type.name for agv in vehicles})
            raise ValueError(f"Fleet: the vehicles of a fleet share one AGVType (W29), got the types {names}")
        self.env = env
        self._graph, self._pending_graph = graph_input(env, graph, component="Fleet")
        self.vehicles = vehicles
        """The vehicles of the fleet, in the order given."""
        self.parking_areas = tuple(parking_areas)
        self.charging_stations = tuple(charging_stations)
        self.traffic_controller: TrafficController = (
            FreeFlowController() if traffic_controller is None else traffic_controller
        )
        """The traffic controller that grants the claims of the fleet's travels (spec §7)."""
        self.router: Router = ShortestDistanceRouter() if router is None else router
        """The router of the fleet's travels and of the route checks of its commands."""
        self.lookahead_margin = lookahead_margin
        """Distance added to the braking distance of a kinematic vehicle when its travels claim ahead (spec §9.3)."""
        self.rules: MissionRules = MissionRules() if rules is None else rules
        """The checks and notifications of a layer above (W49)."""
        self.coordinator: _Coordinator | None = None
        """The coordinator that took the fleet, set by it; None without one."""
        env.layout._validate_fleet((*vehicles, *self.parking_areas, *self.charging_stations), self.traffic_controller)
        if any(agv.fleet is not None for agv in vehicles) or len(set(vehicles)) != len(vehicles):
            from simulatte.layout.errors import LayoutError

            raise LayoutError("AGV already belongs to a fleet or occurs twice")
        self.traffic_controller.register_fleet(self)
        self.executor = MissionExecutor(self)
        """Carries out the fleet's missions, moves and charges."""
        self._traffic_counts: dict[TrafficCounter, int] = {"waits": 0, "stuck_waits": 0, "deadlocks": 0}
        self._service_nodes: frozenset[Node] | None = None
        env.entities.attach(self, name=name, label=label)
        for agv in vehicles:
            agv.fleet = self
            if env.wants(FleetAgvAdded):
                env.emit(
                    FleetAgvAdded(fleet=self.id, agv=agv.id, deltas=Deltas.build().set(agv.id, "fleet", self.id).done())
                )
        env.on_activate(self._activated)

    @property
    def graph(self) -> LayoutGraph:
        """The graph the fleet's travels run on: the layout's resolved graph."""
        if self._pending_graph is not None:
            pending(self, "graph")
        assert self._graph is not None
        return self._graph

    @graph.setter
    def graph(self, value: LayoutGraph) -> None:
        readonly("graph")

    @property
    def service_nodes(self) -> frozenset[Node]:
        """The nodes on which no vehicle may rest (W56): its stations' nodes and the ``service_nodes()`` of every entity
        of the environment that defines it (the holders), computed at activation."""
        nodes = self._service_nodes
        return self._find_service_nodes() if nodes is None else nodes

    def _find_service_nodes(self) -> frozenset[Node]:
        found = {station.node for station in self.charging_stations}
        for entity in self.env.entities.live():
            if callable(getattr(type(entity), "service_nodes", None)):  # a method, not a fleet's property
                found.update(cast("Any", entity).service_nodes())
        return frozenset(found)

    def _activated(self) -> None:
        """Activation initializer: place every vehicle that has a node with the traffic controller, and compute the
        service nodes."""
        controller = self.traffic_controller
        for agv in self.vehicles:
            if agv.current_node is not None:
                controller.place(agv, agv.current_node)
        self._service_nodes = self._find_service_nodes()

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: no pending order, and the traffic counters."""
        counts = self._traffic_counts
        return {
            "pending": [],
            "waits": counts["waits"],
            "stuck_waits": counts["stuck_waits"],
            "deadlocks": counts["deadlocks"],
            "label": self.label,
        }

    def _count_traffic(self, counter: TrafficCounter) -> int:
        """Add one to the traffic counter `counter` and return its new value, the value the counted event's delta sets
        (studio map spec §6.6); see :func:`~simulatte.intralogistics.traffic.count_traffic`."""
        value = self._traffic_counts[counter] = self._traffic_counts[counter] + 1
        return value

    # Queries

    def current(self, agv: AGV) -> Mission | None:
        """The mission in progress of `agv`, or None."""
        return agv.mission

    def queue(self, agv: AGV) -> tuple[Mission, ...]:
        """The confirmed missions of `agv` not started, in the order they will start."""
        return agv.queue

    def busy(self, agv: AGV) -> bool:
        """Whether `agv` has a mission in progress, a move (:meth:`send`), or a charge travelling or charging."""
        return self.executor.busy(agv)

    def moving(self, agv: AGV) -> bool:
        """Whether `agv` is on a rest or make-way move, which :meth:`assign` and :meth:`charge` interrupt (W47)."""
        return self.executor.moving(agv)

    def start_node(self, agv: AGV) -> Node:
        """Where the next travel of `agv` starts: on a rest or make-way move, the node at which an interrupt now would
        bring it to rest (``executor.travels.stop_node``); otherwise its node. ``RuntimeError`` for a vehicle without a
        node."""
        if self.moving(agv):
            return self.executor.travels.stop_node(agv)
        node = agv.current_node
        if node is None:
            raise RuntimeError(f"{agv.id} has no current node")
        return node

    def charging(self, agv: AGV) -> bool:
        """Whether `agv` has a charge: from :meth:`charge` until it departs the station's node (companion F-15)."""
        return self.executor.charging(agv)

    def delayed(self, agv: AGV) -> bool:
        """Whether `agv` stands out the retry delay of a mission given up, which is back at the head of its queue; the
        delay keeps running during a make-way move made meanwhile (W61)."""
        return self.executor.delayed(agv)

    def move_returned(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move (:meth:`send`) of `agv` when it ended at the current time without leaving its
        node (for example a travel given up at its first claim), where the vehicle still stands. None otherwise: for a
        move cut short by a mission or a charge, and once another move is sent."""
        return self.executor.move_returned(agv)

    # Commands

    def assign(self, pallet: Pallet, destination: Position, agv: AGV, after: Mission | None = None) -> Mission:
        """Confirm a mission of `agv` that moves `pallet` from its position to `destination`, after the mission
        `after` in the vehicle's queue (None: at once). Returns the mission.

        Validation, in this order: a vehicle of the fleet (``unknown_vehicle``); the pallet at a position
        (``pallet_not_at_position``) with no exit reservation (``pallet_taken``); a destination that is not the pallet's
        position (``same_position``), whose holder is live (``holder_retired``) and that is free
        (``destination_not_free``); the type's ``compatible`` for the pallet and the destination (``incompatible``); a
        vehicle without a charge (``vehicle_charging``); without `after`, an empty queue and a vehicle that is not busy
        unless it is moving (``vehicle_busy``), else `after` the last mission of the queue, or the mission in progress
        with an empty queue, neither concluded nor revoked (``queue_order``); the holders' ``check_reachable``;
        ``rules.check_assign``; a route from :meth:`start_node` (or from `after`'s destination) to the pallet's node and
        from there to the destination's node (``unreachable``).

        Applying: the pallet's exit and the destination are reserved, the mission joins the queue
        (``mission.confirmed``) and ``rules.confirmed`` is called. A mission given to an idle vehicle starts at once
        without a coordinator; with one the vehicle is ready (``VEHICLE_READY``) and the coordinator starts it. One
        given to a moving vehicle interrupts the move and starts where the vehicle comes to rest (W47).

        The fleet does not look at transport requests: a pallet with an open request is assigned here all the same (the
        coordinator's round refuses it unless the ``Assign`` names that request), and a sink that removes it at the
        drop-off then raises ``ValueError`` (``remove_pallet``); cancel the request first.
        """
        self._check_vehicle(agv)
        origin = self._check_pallet(pallet, destination)
        if not self.env.entities.is_live(cast("Any", destination.holder)):
            raise InvalidDecision("holder_retired", f"the holder of {destination.id} is retired")
        if destination.state is not PositionState.FREE:
            raise InvalidDecision("destination_not_free", f"{destination.id} is {destination.state.value}")
        compatible = agv.agv_type.compatible
        if not compatible(pallet) or not compatible(destination):
            raise InvalidDecision("incompatible", f"{agv.id} cannot carry {pallet.id} to {destination.id}")
        if self.charging(agv):
            raise InvalidDecision("vehicle_charging", f"{agv.id} is charging or waits to charge")
        if after is None:
            if agv.queue or (self.busy(agv) and not self.moving(agv)):
                raise InvalidDecision("vehicle_busy", f"{agv.id} has a mission, a move, a charge or a queue")
        else:
            expected = agv.queue[-1] if agv.queue else agv.mission
            if after is not expected or after.state in _OVER:
                raise InvalidDecision(
                    "queue_order", f"{after.id} is not the last mission of {agv.id}, in progress or queued"
                )
        self._check_rule(origin.holder.check_reachable(origin, agv, "pick_up"), f"{agv.id} cannot reach {origin.id}")
        self._check_rule(
            destination.holder.check_reachable(destination, agv, "drop_off"), f"{agv.id} cannot reach {destination.id}"
        )
        self._check_rule(self.rules.check_assign(self, pallet, destination, agv, after), "the fleet's rules refuse it")
        start = self._start(agv) if after is None else after.destination.node
        self._check_routes(agv, start, origin, destination, pallet)
        mission = Mission(fleet=self, agv=agv, pallet=pallet, origin=origin, destination=destination, after=after)
        origin.reserve_exit(mission)
        destination.reserve(mission)
        agv.queue = (*agv.queue, mission)
        env = self.env
        if env.wants(MissionConfirmed):
            env.emit(
                MissionConfirmed(
                    mission=mission.id,
                    agv=agv.id,
                    pallet=pallet.id,
                    origin=origin.id,
                    destination=destination.id,
                    after=None if after is None else after.id,
                    deltas=Deltas.build().insert(agv.id, "queue", len(agv.queue) - 1, mission.id).done(),
                )
            )
        self.rules.confirmed(mission)
        if after is None:
            coordinator = self.coordinator
            if coordinator is None or self.moving(agv):
                self.executor.start(mission)
            else:
                coordinator.raise_trigger(Trigger.VEHICLE_READY, agv)
        return mission

    def revoke(self, mission: Mission) -> None:
        """Revoke the confirmed `mission`: a mission of the fleet (``unknown_mission``) not started
        (``mission_started``), then ``rules.check_revoke``.

        Applying: both reservations are released (``revoked``), a mission that followed it follows its predecessor, it
        leaves the queue (``mission.revoked``) and ``rules.revoked`` is called. A vehicle standing out the retry delay
        of the mission is ``IDLE`` at once. A vehicle whose next mission it was and that has nothing in progress is
        raised ``VEHICLE_IDLE`` when its queue is now empty, ``VEHICLE_READY`` when a follower is now next (without a
        coordinator, it is passed to its traffic controller's ``idle``, or starts the follower). A transport request the
        mission served stays closed: a model that still wants the transport opens a new one.
        """
        self._check_mission(mission)
        self._check_rule(self.rules.check_revoke(mission), f"the fleet's rules refuse to revoke {mission.id}")
        agv = mission.agv
        head = bool(agv.queue) and agv.queue[0] is mission
        mission.origin.release_exit(mission, "revoked")
        mission.destination.release(mission, "revoked")
        for follower in agv.queue:
            if follower.after is mission:
                follower.after = mission.after
        agv.queue = tuple(queued for queued in agv.queue if queued is not mission)
        mission.state = MissionState.REVOKED
        env = self.env
        if env.wants(MissionRevoked):
            env.emit(
                MissionRevoked(
                    mission=mission.id, agv=agv.id, deltas=Deltas.build().remove(agv.id, "queue", mission.id).done()
                )
            )
        self.rules.revoked(mission)
        self.executor.revoked(mission, head=head)

    def replace_pallet(self, mission: Mission, pallet: Pallet) -> None:
        """Give the confirmed `mission` another pallet: the checks of :meth:`revoke`, then those of the pallet in
        :meth:`assign` (its position, its exit, the destination, ``compatible``, the ``check_reachable`` of its
        holder), ``rules.check_replace`` and the routes from the mission's start node (``unreachable``).

        Applying: the exit reservation moves from the previous pallet to `pallet` (``replaced``) and
        ``rules.replaced`` is called.
        """
        self._check_mission(mission)
        agv, destination = mission.agv, mission.destination
        origin = self._check_pallet(pallet, destination)
        if not agv.agv_type.compatible(pallet):
            raise InvalidDecision("incompatible", f"{agv.id} cannot carry {pallet.id}")
        self._check_rule(origin.holder.check_reachable(origin, agv, "pick_up"), f"{agv.id} cannot reach {origin.id}")
        self._check_rule(self.rules.check_replace(mission, pallet), f"the fleet's rules refuse {pallet.id}")
        after = mission.after
        start = after.destination.node if after is not None and after.state not in _OVER else self._start(agv)
        self._check_routes(agv, start, origin, destination, pallet)
        previous = mission.pallet
        mission.origin.release_exit(mission, "replaced")
        origin.reserve_exit(mission)
        mission.pallet, mission.origin = pallet, origin
        self.rules.replaced(mission, previous)

    def send(self, agv: AGV, target: Node | ParkingArea | ChargingStation, purpose: SendPurpose) -> None:
        """Move `agv` without a pallet to `target` for `purpose` (``rest``, ``make_way`` or ``charging``).

        Validation, in this order: a vehicle of the fleet (``unknown_vehicle``); not busy and with an empty queue
        (``vehicle_busy``; a vehicle whose charge request is queued and that stands still may be sent to rest or out
        of the way whatever its queue, a vehicle standing out the retry delay of a give-up may be sent out of the way
        (W61), and a moving vehicle is busy); an area or a station of the fleet (``unknown_station``); a target
        that is not the vehicle's node (``same_node``); a parking area with a place available, counting reservations
        (``parking_full``); a route (``unreachable``); for purpose ``rest``, a target that is not a service node, unless
        it is a parking area's node (``target_is_service_node``). A node that is the node of a parking area of the fleet
        is that area (companion F-16): the first of the fleet's areas there with a place available, else the first
        there, which is refused with ``parking_full``.

        Applying: a place of the parking area is reserved (``parking.reserved``) and the move starts at once
        (:meth:`MissionExecutor.move`); the vehicle takes the place on arrival and frees it when it leaves, and a move
        that ends elsewhere gives the reservation back.
        """
        self._check_vehicle(agv)
        if purpose not in _SEND_PURPOSES:
            raise ValueError(f"send: purpose must be one of {sorted(_SEND_PURPOSES)}, got {purpose!r}")
        if self._unavailable(agv, purpose):
            raise InvalidDecision("vehicle_busy", f"{agv.id} has a mission, a move, a charge or a queue")
        area: ParkingArea | None = None
        if isinstance(target, ParkingArea):
            if target not in self.parking_areas:
                raise InvalidDecision("unknown_station", f"{target.id} is not a parking area of {self.id}")
            area, node = target, target.node
        elif isinstance(target, ChargingStation):
            if target not in self.charging_stations:
                raise InvalidDecision("unknown_station", f"{target.id} is not a charging station of {self.id}")
            node = target.node
        else:
            node = target
            areas = [candidate for candidate in self.parking_areas if candidate.node == node]
            if areas:  # the node of a parking area is that area (F-16): the first with a place, else the first
                area = next((candidate for candidate in areas if candidate.available > 0), areas[0])
        here = agv.current_node
        if node == here:
            raise InvalidDecision("same_node", f"{agv.id} stands on {node.id}")
        if area is not None and area.available < 1:
            raise InvalidDecision("parking_full", f"{area.id} has no place available")
        if here is None or not self._reachable(agv, here, node, 0.0, purpose):
            raise InvalidDecision("unreachable", f"{self._router_name} finds no route for {agv.id} to {node.id}")
        if purpose == "rest" and node in self.service_nodes and not any(a.node == node for a in self.parking_areas):
            raise InvalidDecision("target_is_service_node", f"{node.id} is a service node: no vehicle rests there")
        if area is not None:
            area.reserve(agv)
        self.executor.move(agv, node, purpose)

    def _unavailable(self, agv: AGV, purpose: SendPurpose) -> bool:
        """Whether `agv` cannot be sent for `purpose` now: busy or with a queued mission. Two exceptions: a vehicle
        whose charge request is queued and that stands still may be sent to rest or out of the way, whatever its queue;
        a vehicle standing out the retry delay of a give-up, whose mission is back at the head of its queue, may be
        sent out of the way (W61), not to rest."""
        if self.executor.waiting_to_charge(agv):
            return purpose == "charging"
        if agv.queue:
            return not (purpose == "make_way" and self.delayed(agv) and not self.busy(agv))
        return self.busy(agv)

    def charge(self, agv: AGV, station: ChargingStation, until: float = 1.0) -> None:
        """Charge `agv` at `station` to `until` of its capacity (W48).

        Validation, in this order: a vehicle of the fleet (``unknown_vehicle``) with a battery (``no_battery``), not
        busy unless it is moving (``vehicle_busy``), without a charge (``vehicle_charging``); a station of the fleet
        (``unknown_station``); ``0 < until <= 1`` (``invalid_level``); a level now below ``until * capacity``
        (``level_reached``); ``rules.check_charge``; a route from :meth:`start_node` (``unreachable``).

        Applying: ``rules.charging``, then :meth:`MissionExecutor.charge`: a place reserved and the travel to it, or the
        request queued; a moving vehicle stops first (W47).
        """
        self._check_vehicle(agv)
        battery = agv.battery
        if battery is None:
            raise InvalidDecision("no_battery", f"the battery of {agv.id} is switched off")
        if self.busy(agv) and not self.moving(agv):
            raise InvalidDecision("vehicle_busy", f"{agv.id} has a mission, a move or a charge in progress")
        if self.charging(agv):
            raise InvalidDecision("vehicle_charging", f"{agv.id} is charging or waits to charge")
        if station not in self.charging_stations:
            raise InvalidDecision("unknown_station", f"{station.id} is not a charging station of {self.id}")
        if not (0 < until <= 1):
            raise InvalidDecision("invalid_level", f"until must lie in (0, 1], got {until!r}")
        level = agv.battery_level_now()
        if level is None or not level < until * battery.capacity:
            raise InvalidDecision("level_reached", f"{agv.id} is at {level}, not below {until} of its capacity")
        self._check_rule(self.rules.check_charge(agv, station), f"the fleet's rules refuse to charge {agv.id}")
        start = self._start(agv)
        if start is None or not self._reachable(agv, start, station.node, 0.0, "charging"):
            raise InvalidDecision("unreachable", f"{self._router_name} finds no route for {agv.id} to {station.id}")
        self.rules.charging(agv)
        self.executor.charge(agv, station, until)

    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Sequence[AGV] = ()) -> bool:
        """The traffic controller asks the idle `agv` to make way for the waiting vehicles `concerned`: the
        coordinator's ``make_way`` decides; without a coordinator the fleet refuses (False)."""
        coordinator = self.coordinator
        if coordinator is None:
            return False
        return coordinator.make_way(agv, target, concerned=concerned)

    # Validation

    def _check_vehicle(self, agv: AGV) -> None:
        if agv.fleet is not self or agv not in self.vehicles:
            raise InvalidDecision("unknown_vehicle", f"{agv.id} is not a vehicle of {self.id}")

    def _check_mission(self, mission: Mission) -> None:
        if mission.fleet is not self:
            raise InvalidDecision("unknown_mission", f"{mission.id} is not a mission of {self.id}")
        if mission.state is not MissionState.CONFIRMED:
            raise InvalidDecision("mission_started", f"{mission.id} is {mission.state.value}, not confirmed")

    @staticmethod
    def _check_pallet(pallet: Pallet, destination: Position) -> Position:
        """The position of `pallet`, which a mission to `destination` may take: ``pallet_not_at_position``,
        ``pallet_taken``, ``same_position``."""
        origin = pallet.holder
        if not isinstance(origin, Position):
            where = "removed" if origin is None else f"on {origin.id}"
            raise InvalidDecision("pallet_not_at_position", f"{pallet.id} is {where}")
        taker = origin.exit_reserved_by
        if taker is not None:
            raise InvalidDecision("pallet_taken", f"{pallet.id} is taken by {taker.id}")
        if origin is destination:
            raise InvalidDecision("same_position", f"{pallet.id} is at {destination.id} already")
        return origin

    @staticmethod
    def _check_rule(rule: str | None, message: str) -> None:
        """Refuse with `rule`, the answer of a holder's ``check_reachable`` or of the fleet's rules, unless it is None;
        a name that is not registered (:data:`~simulatte.intralogistics.control.RULES`) raises `ValueError`."""
        if rule is not None:
            if rule not in control.RULES:
                raise ValueError(f"the rule {rule!r} is not registered: register it with register_rules")
            raise InvalidDecision(rule, message)

    def _start(self, agv: AGV) -> Node | None:
        """:meth:`start_node`, or None for a vehicle without a node."""
        if agv.current_node is None:
            return None
        return self.start_node(agv)

    @property
    def _router_name(self) -> str:
        return type(self.router).__name__

    def _reachable(self, agv: AGV, origin: Node, destination: Node, load_weight: float, purpose: str) -> bool:
        """Whether the fleet's router finds a route from `origin` to `destination` for `agv`; a route of one node is."""
        if origin == destination:
            return True
        agv._fail_if_emptied()  # a router by time finds no route for a vehicle whose battery is empty
        if agv._stranded_on_station():  # at 0 on its station: it can charge there, and move nowhere
            return False
        request = RouteRequest(agv, origin, destination, load_weight, purpose=purpose)
        return self.router.route(request, self.traffic_controller.view) is not None

    def _check_routes(
        self, agv: AGV, start: Node | None, origin: Position, destination: Position, pallet: Pallet
    ) -> None:
        """A route from `start` to the pallet's node, unloaded, and from there to the destination's node with the
        pallet's weight (``unreachable``)."""
        if start is None or not self._reachable(agv, start, origin.node, 0.0, "travel"):
            raise InvalidDecision("unreachable", f"{self._router_name} finds no route for {agv.id} to {origin.id}")
        weight = float(pallet.sku.weight)
        if not self._reachable(agv, origin.node, destination.node, weight, "travel"):
            raise InvalidDecision(
                "unreachable", f"{self._router_name} finds no route for {agv.id} from {origin.id} to {destination.id}"
            )


register_kind(ComponentKind("fleet", graph=True))
