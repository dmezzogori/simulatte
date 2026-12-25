from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, ClassVar, Literal, cast

from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.intralogistics import control
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import InvalidDecision, Trigger
from simulatte.intralogistics.events import FleetAgvAdded, MissionConfirmed, MissionRevoked
from simulatte.intralogistics.lanes import lane_route
from simulatte.intralogistics.mission import Mission, MissionExecutor, MissionState
from simulatte.intralogistics.pallet import Position, PositionState, _book
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.routing import RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.traffic import FreeFlowController
from simulatte.layout.binding import ComponentKind, graph_input, pending, readonly, register_kind

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.coordinator import Coordinator
    from simulatte.intralogistics.graph import LayoutGraph, Node
    from simulatte.intralogistics.lanes import Lane
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.intralogistics.routing import Router
    from simulatte.intralogistics.traffic import TrafficController, TrafficCounter
    from simulatte.layout.refs import GraphRef


SendPurpose = Literal["rest", "make_way", "charging"]
"""The purpose of a move without a pallet (:meth:`Fleet.send`); it is the reason of the move's ``agv.routed``."""

_SEND_PURPOSES = frozenset({"rest", "make_way", "charging"})

FLEET_STATE = StateSchema(
    {
        "waits": FieldSpec("int"),
        "stuck_waits": FieldSpec("int"),
        "deadlocks": FieldSpec("int"),
    }
)
"""The recorded state of a :class:`Fleet`: the traffic counters of its vehicles, counted from the start of the run by
the traffic controller (:func:`~simulatte.intralogistics.traffic.count_traffic`)."""


class MissionRules:
    """Checks and notifications that a layer above adds to the commands of a :class:`Fleet`.

    Subclass it, override the methods you need and pass an instance as ``Fleet(rules=...)``; every method here does
    nothing. The ``check_*`` methods are called inside the command's validation, after the fleet's own checks and
    before its route checks, and return the name of the rule a decision breaks, or None. A name must be registered in
    :data:`~simulatte.intralogistics.control.RULES` (``register_rules``). The notifications are called once the command
    is applied.
    """

    def check_assign(
        self, fleet: Fleet, pallet: Pallet, destination: Position, agv: AGV, after: Mission | None
    ) -> str | None:
        """Check a mission that :meth:`Fleet.assign` is about to confirm.

        Args:
            fleet: The fleet.
            pallet: The pallet to move.
            destination: The position to drop it at.
            agv: The vehicle.
            after: The mission it follows, or None.

        Returns:
            The name of the rule it breaks, or None to accept it.
        """
        return None

    def check_revoke(self, mission: Mission) -> str | None:
        """Check a revocation that :meth:`Fleet.revoke` is about to apply.

        Args:
            mission: The mission to revoke.

        Returns:
            The name of the rule it breaks, or None to accept it.
        """
        return None

    def check_replace(self, mission: Mission, pallet: Pallet) -> str | None:
        """Check a replacement that :meth:`Fleet.replace_pallet` is about to apply.

        Args:
            mission: The mission.
            pallet: The pallet it would move instead.

        Returns:
            The name of the rule it breaks, or None to accept it.
        """
        return None

    def check_charge(self, agv: AGV, station: ChargingStation) -> str | None:
        """Check a charge that :meth:`Fleet.charge` is about to apply.

        Args:
            agv: The vehicle.
            station: The charging station.

        Returns:
            The name of the rule it breaks, or None to accept it.
        """
        return None

    def confirmed(self, mission: Mission) -> None:
        """Called at the end of :meth:`Fleet.assign`, after ``mission.confirmed``.

        Args:
            mission: The confirmed mission.
        """

    def revoked(self, mission: Mission) -> None:
        """Called at the end of :meth:`Fleet.revoke`, after ``mission.revoked``.

        Args:
            mission: The revoked mission.
        """

    def replaced(self, mission: Mission, previous: Pallet) -> None:
        """Called at the end of :meth:`Fleet.replace_pallet`.

        Args:
            mission: The mission, which now moves its new pallet.
            previous: The pallet it moved before.
        """

    def charging(self, agv: AGV) -> None:
        """Called at the start of applying :meth:`Fleet.charge`, before the place is reserved or the request queued.

        Args:
            agv: The vehicle that goes to charge.
        """

    def concluded(self, mission: Mission) -> None:
        """Called when a mission concludes, after ``mission.concluded``.

        Args:
            mission: The concluded mission.
        """

    def departed(self, agv: AGV, node: Node) -> None:
        """Called for every node a vehicle of the fleet leaves, after the fleet freed a parking or station place there.

        Args:
            agv: The vehicle.
            node: The node it leaves.
        """


class Fleet(Entity, kind="fleet"):
    """Vehicles of one type, their missions, and the commands that give them work.

    The fleet takes no decision: it never chooses a vehicle, a charger, a parking area, a position or a moment. Its
    commands, :meth:`assign`, :meth:`revoke`, :meth:`replace_pallet`, :meth:`send` and :meth:`charge`, may be called by
    any code at any time, except by a subscriber of the event bus, which only observes: they raise ``RuntimeError``
    there. Each one either applies completely or raises
    :class:`~simulatte.intralogistics.control.InvalidDecision` with the rule it breaks, having changed nothing.

    The fleet sets ``agv.fleet`` of each vehicle (``fleet.agv_added``) and places it with the traffic controller at
    activation. Without a coordinator, a mission given to an idle vehicle starts at once and a vehicle that becomes
    idle is passed to the traffic controller's ``idle``. Its recorded state (:data:`FLEET_STATE`) is the traffic
    counters of its vehicles.

    Args:
        env: The environment.
        graph: The handle of the network the vehicles travel on, ``env.layout.graph()``.
        vehicles: The vehicles, all of one :class:`~simulatte.intralogistics.agv.AGVType`.
        parking_areas: The parking areas the fleet's vehicles may be sent to.
        charging_stations: The charging stations the fleet's vehicles may charge at.
        traffic_controller: The controller that grants the claims of the travels. Defaults to
            :class:`~simulatte.intralogistics.traffic.FreeFlowController`.
        router: The router of the travels and of the commands' route checks. Defaults to
            :class:`~simulatte.intralogistics.routing.ShortestDistanceRouter`.
        lookahead_margin: Distance added to the braking distance of a kinematic vehicle when its travels claim ahead.
        rules: Checks and notifications of a layer above, called inside the commands.
        name: The id of the fleet; ``fleet-<n>`` when not given.
        label: Optional display label; defaults to the id.

    Raises:
        ValueError: The vehicles are not all of one type, or `lookahead_margin` is negative or not finite.
        LayoutError: A vehicle already belongs to a fleet, or is given twice.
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
            raise ValueError(f"Fleet: the vehicles of a fleet share one AGVType, got the types {names}")
        self.env = env
        self._graph, self._pending_graph = graph_input(env, graph, component="Fleet")
        self.vehicles = vehicles
        """The vehicles of the fleet, in the order given."""
        self.parking_areas = tuple(parking_areas)
        self.charging_stations = tuple(charging_stations)
        self.traffic_controller: TrafficController = (
            FreeFlowController() if traffic_controller is None else traffic_controller
        )
        """The traffic controller that grants the claims of the fleet's travels."""
        self.router: Router = ShortestDistanceRouter() if router is None else router
        """The router of the fleet's travels and of the route checks of its commands."""
        self.lookahead_margin = lookahead_margin
        """Distance added to the braking distance of a kinematic vehicle when its travels claim ahead."""
        self.rules: MissionRules = MissionRules() if rules is None else rules
        """The checks and notifications of a layer above."""
        # The coordinator that took the fleet, set by it. Private: no policy may reach the coordinator through a fleet.
        self._coordinator: Coordinator | None = None
        env.layout.validate_fleet((*vehicles, *self.parking_areas, *self.charging_stations), self.traffic_controller)
        if any(agv.fleet is not None for agv in vehicles) or len(set(vehicles)) != len(vehicles):
            from simulatte.layout.errors import LayoutError

            raise LayoutError("AGV already belongs to a fleet or occurs twice")
        self.traffic_controller.register_fleet(self)
        self.executor = MissionExecutor(self)
        """Carries out the fleet's missions, moves and charges; the fleet, the coordinator and the view use it."""
        self._traffic_counts: dict[TrafficCounter, int] = {"waits": 0, "stuck_waits": 0, "deadlocks": 0}
        self._service_nodes: frozenset[Node] = frozenset()
        self._book = _book(env)
        self._positions_seen = -1  # the environment's count of positions when the service nodes were last collected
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
        if self._graph is None:
            pending(self, "graph")
        return self._graph

    @graph.setter
    def graph(self, value: LayoutGraph) -> None:
        readonly("graph")

    @property
    def service_nodes(self) -> frozenset[Node]:
        """The nodes on which no vehicle may rest: its stations' nodes and the ``service_nodes()`` of every entity
        of the environment that defines it (the holders and the docks). They are known once the environment is
        activated; a holder built later adds its nodes."""
        positions = self._book.positions
        if positions != self._positions_seen:  # a holder was built, or this is the first read since the activation
            nodes = self._service_nodes | self._find_service_nodes()
            if not self.env.activated:
                return nodes  # another initializer may still build a dock, which makes no position
            self._service_nodes, self._positions_seen = nodes, positions
        return self._service_nodes

    @property
    def lanes(self) -> Mapping[Node, Lane]:
        """The row of each node of the environment's staging rows, access nodes included: the `lanes` of
        :func:`~simulatte.intralogistics.lanes.lane_route`. They are fixed at activation; before, they are those of the
        staging areas built so far."""
        return self.executor.lanes

    def _find_service_nodes(self) -> frozenset[Node]:
        found = {station.node for station in self.charging_stations}
        for entity in self.env.entities.live():
            if callable(getattr(type(entity), "service_nodes", None)):  # a method, not a fleet's property
                found.update(cast("Any", entity).service_nodes())
        return frozenset(found)

    def _activated(self) -> None:
        """Activation initializer: place every vehicle that has a node with the traffic controller, and collect the
        service nodes of the holders built so far."""
        controller = self.traffic_controller
        for agv in self.vehicles:
            if agv.current_node is not None:
                controller.place(agv, agv.current_node)
        # Not left to the first read: the node of a holder retired before that read is a service node all the same.
        self._service_nodes = self._find_service_nodes()

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the traffic counters.

        Returns:
            The state, a mapping from field name to value, as events and traces record it.
        """
        counts = self._traffic_counts
        return {
            "waits": counts["waits"],
            "stuck_waits": counts["stuck_waits"],
            "deadlocks": counts["deadlocks"],
            "label": self.label,
        }

    def _count_traffic(self, counter: TrafficCounter) -> int:
        """Add one to the traffic counter `counter` and return its new value, the value the counted event's delta sets;
        see :func:`~simulatte.intralogistics.traffic.count_traffic`."""
        value = self._traffic_counts[counter] = self._traffic_counts[counter] + 1
        return value

    # Queries

    def current(self, agv: AGV) -> Mission | None:
        """The mission in progress of `agv`.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            The mission, or None.
        """
        return agv.mission

    def queue(self, agv: AGV) -> tuple[Mission, ...]:
        """The confirmed missions of `agv` that have not started.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            The missions, in the order they will start.
        """
        return agv.queue

    def busy(self, agv: AGV) -> bool:
        """Whether `agv` has work in progress.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True for a mission in progress, a move (:meth:`send`), or a charge travelling or charging.
        """
        return self.executor.busy(agv)

    def moving(self, agv: AGV) -> bool:
        """Whether `agv` is on a rest or make-way move, which :meth:`assign` and :meth:`charge` interrupt.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True while such a move is under way.
        """
        return self.executor.moving(agv)

    def start_node(self, agv: AGV, *, pick_up: Position | None = None) -> Node:
        """Where the next travel of `agv` starts.

        On a rest or make-way move it is the node at which an interrupt now would bring the vehicle to rest; otherwise
        it is the vehicle's node.

        Args:
            agv: A vehicle of the fleet.
            pick_up: The position a mission would pick up from. With it, the answer is where that mission would start,
                which :meth:`assign` validates from: a move does not come to rest on a junction of the row that the
                mission's first travel enters while its route has a later node, but on the first later node that is not
                one.

        Returns:
            The node.

        Raises:
            RuntimeError: The vehicle has no node.
        """
        if self.moving(agv):
            passing = frozenset() if pick_up is None else self.executor.passing(pick_up)
            return self.executor.travels.stop_node(agv, passing)
        node = agv.current_node
        if node is None:
            raise RuntimeError(f"{agv.id} has no current node")
        return node

    def charging(self, agv: AGV) -> bool:
        """Whether `agv` has a charge.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True from :meth:`charge` until the vehicle departs the station's node.
        """
        return self.executor.charging(agv)

    def delayed(self, agv: AGV) -> bool:
        """Whether `agv` stands out the retry delay of a give-up.

        The give-up is of a mission, which is back at the head of its queue, the delay running on during a make-way move
        made meanwhile; or of a charge's travel, its place reserved, in ``CHARGING_WAIT``, until the delay ends or a
        move made meanwhile ends.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True while the delay runs.
        """
        return self.executor.delayed(agv)

    def move_returned(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move of `agv` when it ended at the current time without leaving its node.

        That is, for example, a travel given up at its first claim, where the vehicle still stands.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            The purpose of the move (:meth:`send`). None otherwise: for a move cut short by a mission or a charge, and
            once another move is sent.
        """
        return self.executor.move_returned(agv)

    def move_ended(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move of `agv` when it ended at the current time, arrived or given up.

        It is given while the vehicle still stands where the move ended.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            The purpose of the move (:meth:`send`). None otherwise: for a move cut short by a mission or a charge, and
            once another move is sent.
        """
        return self.executor.move_ended(agv)

    # Commands

    def assign(self, pallet: Pallet, destination: Position, agv: AGV, after: Mission | None = None) -> Mission:
        """Confirm a mission of `agv` that moves `pallet` from its position to `destination`.

        The pallet's exit and the destination are reserved and the mission joins the vehicle's queue
        (``mission.confirmed``). For an idle vehicle it starts at once without a coordinator; with one the vehicle is
        ready (``VEHICLE_READY``) and the coordinator starts it. For a vehicle on a rest or make-way move it interrupts
        the move and starts where the vehicle comes to rest.

        The fleet does not look at transport requests: it assigns a pallet with an open request all the same, and a
        sink that removes the pallet at the drop-off then raises ``ValueError``. Cancel the request first, or assign
        through the coordinator's round, which refuses the pallet unless the ``Assign`` names that request.

        Args:
            pallet: The pallet to move, at a position.
            destination: The free position to drop it at.
            agv: The vehicle of the fleet that carries it.
            after: The mission of the vehicle's queue that this one follows; None to start at once.

        Returns:
            The confirmed mission.

        Raises:
            RuntimeError: With nothing changed: a subscriber of the event bus gave the command.
            InvalidDecision: With nothing changed, for the first rule broken, checked in this order:
                ``unknown_vehicle``; ``pallet_not_at_position``; ``pallet_taken`` (the pallet has an exit reservation);
                ``same_position``; ``holder_retired``; ``destination_not_free``; ``incompatible`` (the type's
                ``compatible`` refuses the pallet or the destination); ``vehicle_charging``; ``vehicle_busy`` (without
                `after`, the vehicle has a queue or is busy and not moving); ``queue_order`` (`after` is not the last
                mission of the queue, or is concluded or revoked); a rule of the holders' ``check_reachable``; a rule of
                ``rules.check_assign``; ``unreachable`` (no route from the start node to the pallet's node, or from
                there to the destination's).
            ValueError: A holder's ``check_reachable`` or ``rules`` answered a rule name that is not registered.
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
            if after is not expected or not after.live:
                raise InvalidDecision(
                    "queue_order", f"{after.id} is not the last mission of {agv.id}, in progress or queued"
                )
        self._check_rule(origin.holder.check_reachable(origin, agv, "pick_up"), f"{agv.id} cannot reach {origin.id}")
        self._check_rule(
            destination.holder.check_reachable(destination, agv, "drop_off"), f"{agv.id} cannot reach {destination.id}"
        )
        self._check_rule(self.rules.check_assign(self, pallet, destination, agv, after), "the fleet's rules refuse it")
        start, head = self._start_head(agv, after, origin)
        self._check_routes(agv, start, head, origin, destination, pallet)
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
            coordinator = self._coordinator
            if coordinator is None or self.moving(agv):
                self.executor.start(mission)
            else:
                coordinator.raise_trigger(Trigger.VEHICLE_READY, agv)
        return mission

    def revoke(self, mission: Mission) -> None:
        """Revoke the confirmed `mission`, which has not started.

        Both reservations are released, a mission that followed it follows its predecessor, it leaves the queue
        (``mission.revoked``) and ``rules.revoked`` is called. A vehicle standing out the retry delay of the mission is
        ``IDLE`` at once. A vehicle whose next mission it was and that has nothing in progress is raised
        ``VEHICLE_IDLE`` when its queue is now empty and ``VEHICLE_READY`` when a follower is now next.

        A transport request the mission served stays closed: a model that still wants the transport opens a new one.

        Args:
            mission: A confirmed mission of the fleet.

        Raises:
            RuntimeError: With nothing changed: a subscriber of the event bus gave the command.
            InvalidDecision: With nothing changed, for the first rule broken, checked in this order:
                ``unknown_mission``; ``mission_started``; a rule of ``rules.check_revoke``; ``unreachable`` (a mission
                that follows it would have no route from the start it would get; the rule names the follower).
            ValueError: ``rules.check_revoke`` answered a rule name that is not registered.
        """
        self._check_mission(mission)
        self._check_rule(self.rules.check_revoke(mission), f"the fleet's rules refuse to revoke {mission.id}")
        agv = mission.agv
        for follower in agv.queue:
            if follower.after is mission:
                start, head = self._start_head(agv, mission.after)
                try:
                    self._check_routes(agv, start, head, follower.origin, follower.destination, follower.pallet)
                except InvalidDecision as refused:
                    raise InvalidDecision(
                        "unreachable", f"{follower.id}, which follows {mission.id}: {refused.args[1]}"
                    ) from None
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
        """Give the confirmed `mission`, which has not started, another pallet.

        The exit reservation moves from the previous pallet to `pallet` and ``rules.replaced`` is called.

        Args:
            mission: A confirmed mission of the fleet.
            pallet: The pallet it moves instead, at a position.

        Raises:
            RuntimeError: With nothing changed: a subscriber of the event bus gave the command.
            InvalidDecision: With nothing changed, for the first rule broken, checked in this order:
                ``unknown_mission``; ``mission_started``; the pallet's rules of :meth:`assign` (its position, its exit,
                the destination, ``incompatible``, its holder's ``check_reachable``); a rule of ``rules.check_replace``;
                ``unreachable`` (no route from the mission's start node).
            ValueError: A holder's ``check_reachable`` or ``rules`` answered a rule name that is not registered.
        """
        self._check_mission(mission)
        agv, destination = mission.agv, mission.destination
        origin = self._check_pallet(pallet, destination)
        if not agv.agv_type.compatible(pallet):
            raise InvalidDecision("incompatible", f"{agv.id} cannot carry {pallet.id}")
        self._check_rule(origin.holder.check_reachable(origin, agv, "pick_up"), f"{agv.id} cannot reach {origin.id}")
        self._check_rule(self.rules.check_replace(mission, pallet), f"the fleet's rules refuse {pallet.id}")
        start, head = self._start_head(agv, mission.after)
        self._check_routes(agv, start, head, origin, destination, pallet)
        previous = mission.pallet
        mission.origin.release_exit(mission, "replaced")
        origin.reserve_exit(mission)
        mission.pallet, mission.origin = pallet, origin
        self.rules.replaced(mission, previous)

    def send(self, agv: AGV, target: Node | ParkingArea | ChargingStation, purpose: SendPurpose) -> None:
        """Move `agv` without a pallet to `target`; the move starts at once.

        For a parking area a place is reserved (``parking.reserved``); the vehicle takes it on arrival and frees it when
        it leaves, and a move that ends elsewhere gives the reservation back. A node of a parking area of the fleet
        stands for that area: the first of the fleet's areas there with a place available, else the first there.

        Args:
            agv: An idle vehicle of the fleet.
            target: A node, a parking area or a charging station of the fleet.
            purpose: ``"rest"``, ``"make_way"`` or ``"charging"``.

        Raises:
            RuntimeError: With nothing changed: a subscriber of the event bus gave the command.
            InvalidDecision: With nothing changed, for the first rule broken, checked in this order:
                ``unknown_vehicle``; ``vehicle_busy`` (the vehicle is busy, moving or has a queue; a vehicle standing
                still in ``CHARGING_WAIT`` with a charge may be sent to rest or out of the way, and one standing out the
                retry delay of a mission's give-up may be sent out of the way); ``unknown_station``; ``same_node``;
                ``parking_full``; ``unreachable``; ``target_is_service_node`` (for purpose ``rest``, a service node that
                is not a parking area's node).
            ValueError: `purpose` is not one of the three.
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
            if areas:  # the node of a parking area is that area: the first with a place, else the first
                area = next((candidate for candidate in areas if candidate.available > 0), areas[0])
        here = agv.current_node
        if node == here:
            raise InvalidDecision("same_node", f"{agv.id} stands on {node.id}")
        if area is not None and area.available < 1:
            raise InvalidDecision("parking_full", f"{area.id} has no place available")
        if here is None or not self._reachable(agv, here, node, 0.0, purpose, head=self.executor.head(agv)):
            raise InvalidDecision("unreachable", f"{self._router_name} finds no route for {agv.id} to {node.id}")
        if purpose == "rest" and node in self.service_nodes and not any(a.node == node for a in self.parking_areas):
            raise InvalidDecision("target_is_service_node", f"{node.id} is a service node: no vehicle rests there")
        if area is not None:
            area.reserve(agv)
        self.executor.move(agv, node, purpose)

    def _unavailable(self, agv: AGV, purpose: SendPurpose) -> bool:
        """Whether `agv` cannot be sent for `purpose` now: busy or with a queued mission. Two exceptions: a vehicle
        standing still in ``CHARGING_WAIT`` with a charge (its request queued, or its travel given up with its place
        reserved) may be sent to rest or out of the way, whatever its queue; a vehicle standing out the retry delay of
        a mission's give-up, whose mission is back at the head of its queue, may be sent out of the way, not to
        rest."""
        if self.executor.waiting_to_charge(agv):
            return purpose == "charging"
        if agv.queue:
            return not (purpose == "make_way" and self.delayed(agv) and not self.busy(agv))
        return self.busy(agv)

    def charge(self, agv: AGV, station: ChargingStation, until: float = 1.0) -> None:
        """Charge `agv` at `station`.

        ``rules.charging`` is called, then a place is reserved and the vehicle travels to it, or its request is queued
        at a full station. A moving vehicle stops first.

        Args:
            agv: A vehicle of the fleet with a battery.
            station: A charging station of the fleet.
            until: The level to charge to, as a share of the capacity, ``0 < until <= 1``.

        Raises:
            RuntimeError: With nothing changed: a subscriber of the event bus gave the command.
            InvalidDecision: With nothing changed, for the first rule broken, checked in this order:
                ``unknown_vehicle``; ``no_battery``; ``vehicle_busy`` (busy and not moving); ``vehicle_charging``;
                ``unknown_station``; ``invalid_level``; ``level_reached`` (the level is not below ``until * capacity``);
                a rule of ``rules.check_charge``; ``unreachable``.
            ValueError: ``rules.check_charge`` answered a rule name that is not registered.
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
        start, head = self._start_head(agv)
        if start is None or not self._reachable(agv, start, station.node, 0.0, "charging", head=head):
            raise InvalidDecision("unreachable", f"{self._router_name} finds no route for {agv.id} to {station.id}")
        self.rules.charging(agv)
        self.executor.charge(agv, station, until)

    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Sequence[AGV] = ()) -> bool:
        """Ask the idle `agv` to make way for waiting vehicles.

        The traffic controller calls it. The coordinator's ``make_way`` decides; without a coordinator the fleet
        refuses.

        Args:
            agv: The idle vehicle that blocks.
            target: The node to move to; None for the node of the standard search.
            concerned: The waiting vehicles it blocks.

        Returns:
            Whether a move was started.
        """
        coordinator = self._coordinator
        if coordinator is None:
            return False
        return coordinator.make_way(agv, target, concerned=concerned)

    # Validation

    # Every command starts with _check_vehicle or _check_mission, and each of these starts with _check_caller.
    def _check_caller(self) -> None:
        """Refuse a command that a subscriber gives. Its events could not be emitted while the bus delivers another, so
        it would stop half applied as soon as anybody listened to them."""
        if self.env.bus.delivering:
            raise RuntimeError(
                f"{self.id}: a subscriber only observes and cannot give a fleet command; give it from a callback of "
                "env.at_settle, which runs at the end of the instant"
            )

    def _check_vehicle(self, agv: AGV) -> None:
        self._check_caller()
        if agv.fleet is not self or agv not in self.vehicles:
            raise InvalidDecision("unknown_vehicle", f"{agv.id} is not a vehicle of {self.id}")

    def _check_mission(self, mission: Mission) -> None:
        self._check_caller()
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

    def _start_head(
        self, agv: AGV, after: Mission | None = None, pick_up: Position | None = None
    ) -> tuple[Node | None, tuple[Node, ...]]:
        """Where the next travel of `agv` starts and the way out of its row that it starts with.

        After `after`, while that is neither concluded nor revoked, its drop-off node and the reversal of its approach.
        Otherwise :meth:`start_node` with `pick_up` (None for a vehicle without a node) and the part of
        ``executor.head`` from that node on (a moving vehicle stops on a node of its head or beyond its row)."""
        if after is not None and after.live:
            left = after.destination
            return left.node, left.holder.approach(left, "drop_off")[::-1]
        if agv.current_node is None:
            return None, ()
        start = self.start_node(agv, pick_up=pick_up)
        head = self.executor.head(agv)
        return start, (head[head.index(start) :] if start in head else ())

    @property
    def _router_name(self) -> str:
        return type(self.router).__name__

    def _reachable(
        self,
        agv: AGV,
        origin: Node,
        destination: Node,
        load_weight: float,
        purpose: str,
        *,
        head: tuple[Node, ...] = (),
        tail: tuple[Node, ...] = (),
    ) -> bool:
        """Whether the fleet's router finds a route from `origin` to `destination` for `agv`, composed with `head` and
        `tail` (:func:`~simulatte.intralogistics.lanes.lane_route`); a vehicle on its goal needs no route, whatever the
        tail (the leg is not travelled)."""
        if origin == destination:
            return True
        agv._fail_if_emptied()  # a router by time finds no route for a vehicle whose battery is empty
        if agv._stranded_on_station():  # at 0 on its station: it can charge there, and move nowhere
            return False
        request = RouteRequest(agv, origin, destination, load_weight, purpose=purpose)
        view, lanes = self.traffic_controller.view, self.executor.lanes
        return lane_route(self.router, view, request, lanes=lanes, head=head, tail=tail) is not None

    def _check_routes(
        self,
        agv: AGV,
        start: Node | None,
        head: tuple[Node, ...],
        origin: Position,
        destination: Position,
        pallet: Pallet,
    ) -> None:
        """A route from `start`, starting with `head`, to the pallet's node, unloaded, and from there to the
        destination's node with the pallet's weight (``unreachable``), each composed as the executor travels it."""
        pick_up = origin.holder.approach(origin, "pick_up")
        if start is None or not self._reachable(agv, start, origin.node, 0.0, "travel", head=head, tail=pick_up):
            raise InvalidDecision("unreachable", f"{self._router_name} finds no route for {agv.id} to {origin.id}")
        weight = float(pallet.sku.weight)
        out = head if start == origin.node else pick_up[::-1]  # a leg on its goal is not travelled
        drop_off = destination.holder.approach(destination, "drop_off")
        if not self._reachable(agv, origin.node, destination.node, weight, "travel", head=out, tail=drop_off):
            raise InvalidDecision(
                "unreachable", f"{self._router_name} finds no route for {agv.id} from {origin.id} to {destination.id}"
            )


register_kind(ComponentKind("fleet", graph=True))
