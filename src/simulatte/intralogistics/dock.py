"""The dock and the truck: a place for one truck, and a holder of positions loaded from its node.

A truck has ``capacity`` positions, all served from its dock's node and without geometry of their own. A drop-off into
it is a service in phases: the vehicle travels in along half the bed with the pallet, drops it (the vehicle's base
time), and travels out along half the bed as the ``LEAVING`` phase. One vehicle is inside at a time, from the start of
the service to the end of the last phase. The truck keeps the pallets dropped into it until it departs with them.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, ClassVar

import simpy

from simulatte._wire import wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.intralogistics.control import Trigger, raise_on, register_rules
from simulatte.intralogistics.events import TruckArrived, TruckDeparted
from simulatte.intralogistics.pallet import Holder, Operation, Phase, Position, Service, remove_pallet
from simulatte.intralogistics.speed import KinematicProfile
from simulatte.layout.auto import facility_direction, outline_box
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind

if TYPE_CHECKING:
    from collections.abc import Mapping

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV, AGVType
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.mission import Mission
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.layout.auto import NetworkGeometry
    from simulatte.layout.binding import Outline
    from simulatte.layout.refs import NodeRef, PortRef

__all__ = ["Dock", "Truck"]

register_rules(("no_pick_up",))


def _real(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class Dock(Entity, kind="dock"):
    """A place for one truck, with the node at which a vehicle enters the truck.

    The dock's node is a service node, though the trucks arrive after activation. Its recorded state holds the truck
    now at the dock (``truck``, a truck id or null) and the constants ``length`` and ``width``.

    Args:
        env: The environment, not yet activated.
        name: The id of the dock.
        node: The handle of the node at which a vehicle enters the truck.
        length: The length of the truck bed in metres. A vehicle travels half of it in and half of it out. With `width`
            it draws the dock's outline in the layout, from the node away from the network.
        width: The width of the truck bed in metres.
        label: Optional display label; defaults to the id.

    Raises:
        RuntimeError: The environment is already activated.
        ValueError: `length` or `width` is not finite and positive.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "truck": FieldSpec("str", nullable=True),
            "length": FieldSpec("float"),
            "width": FieldSpec("float"),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        node: NodeRef | PortRef,
        length: float = 13.6,
        width: float = 2.4,
        label: str | None = None,
    ) -> None:
        if env.activated:
            raise RuntimeError("Dock: a dock is built before activation")
        for field, value in (("length", length), ("width", width)):
            if not (_real(value) and value > 0):
                raise ValueError(f"Dock {name!r}: {field} must be finite and positive, got {value!r}")
        self.env = env
        self.name = name
        self._node, self._pending_node = node_input(env, node, component="Dock", parameter="node")
        self.length, self.width = float(length), float(width)
        self._truck: Truck | None = None
        env.entities.attach(self, name=name, label=label)

    @property
    def node(self) -> Node:
        """The node at which a vehicle enters the truck, a canonical node of the layout's network; read-only."""
        if self._pending_node is not None:
            pending(self, "node")
        assert self._node is not None
        return self._node

    @node.setter
    def node(self, value: Node) -> None:
        readonly("node")

    @property
    def truck(self) -> Truck | None:
        """The truck at the dock now, or None."""
        return self._truck

    def service_nodes(self) -> frozenset[Node]:
        """The dock's node, whether or not a truck is there: the fleet reads it once, at activation.

        Returns:
            The dock's node.
        """
        return frozenset((self.node,))

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the truck at the dock and the constants of the bed.

        Returns:
            The state, a mapping from field name to value, as events and traces record it.
        """
        truck = self._truck
        return {
            "truck": None if truck is None else truck.id,
            "length": wire_float(self.length),
            "width": wire_float(self.width),
            "label": self.label,
        }

    def __repr__(self) -> str:
        node = "unbound" if self._node is None else repr(self._node.id)  # unbound until the layout is prepared
        return f"Dock(name={self.name!r}, node={node})"


class Truck(Holder, Entity, kind="truck"):
    """A holder of positions that are all served from the node of its dock.

    Created, the truck arrives at the dock (``truck.arrived``, trigger ``TRUCK_ARRIVED``). A truck may be created
    after activation.

    A drop-off into it is exclusive, one vehicle inside at a time (:attr:`inside`). The vehicle travels in along half
    the bed with its pallet (phase ``travel_in``), drops it off, and travels out unloaded (phase ``travel_out``, the
    mission state ``LEAVING``). Each phase takes the time to cover half the dock's ``length`` at the vehicle's speed
    with that load, at its battery level when the service starts: the ``v_max`` of the type's speed profile when it
    has ``limits``, else the profile's ``travel_time``. An emptied battery fails the run as ``battery_depleted``.

    Nothing is picked up from a truck (rule ``no_pick_up``). :meth:`depart` removes its pallets and retires it.

    Its recorded state maps position ids to the pallet, the SKU, the mission reserving the position and the mission
    taking its pallet (``pallets``, ``skus``, ``reserved``, ``exits``) and holds ``inside`` (the vehicle inside, or
    null) and the constants ``capacity`` and ``dock``.

    Args:
        env: The environment.
        dock: The dock the truck arrives at, which holds no truck.
        capacity: The number of positions, at least 1.
        name: The id of the truck; generated when not given.
        label: Optional display label; defaults to the id.

    Raises:
        ValueError: `capacity` is not an int of at least 1, `dock` is not a dock of this environment, or the dock holds
            a truck already.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "pallets": FieldSpec("str", collection="map"),
            "skus": FieldSpec("str", collection="map"),
            "reserved": FieldSpec("str", collection="map"),
            "exits": FieldSpec("str", collection="map"),
            "capacity": FieldSpec("int"),
            "dock": FieldSpec("str"),
            "inside": FieldSpec("str", nullable=True),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        dock: Dock,
        capacity: int,
        name: str | None = None,
        label: str | None = None,
    ) -> None:
        if type(capacity) is not int or capacity < 1:
            raise ValueError(f"Truck: capacity must be an int of at least 1, got {capacity!r}")
        if not isinstance(dock, Dock):
            raise ValueError(f"Truck: dock must be a Dock, got {type(dock).__name__}")
        if not env.entities.is_live(dock):
            raise ValueError(f"Truck: {dock!r} is not a dock of this environment")
        if dock.truck is not None:
            raise ValueError(f"Truck: {dock.id} holds {dock.truck.id}; a dock holds one truck")
        self.env = env
        self.name = name
        self.dock = dock
        self.capacity = capacity
        self._inside: AGV | None = None
        self._lock = simpy.Resource(env, capacity=1)
        env.entities.attach(self, name=name, label=label)
        self.positions = tuple(Position(self, index, lambda: self.dock.node) for index in range(capacity))
        dock._truck = self
        if env.wants(TruckArrived):
            env.emit(
                TruckArrived(truck=self.id, dock=dock.id, deltas=Deltas.build().set(dock.id, "truck", self.id).done())
            )
        raise_on(env, Trigger.TRUCK_ARRIVED, self)

    @property
    def inside(self) -> AGV | None:
        """The vehicle inside the truck now, from the start to the end of its service; None otherwise."""
        return self._inside

    # Services

    def check_reachable(self, position: Position, agv: AGV, operation: Operation) -> str | None:
        """Whether `agv` can serve `position`.

        Args:
            position: A position of the truck.
            agv: The vehicle that serves it.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            ``"no_pick_up"`` for a pick-up, since a truck is only loaded; else None.
        """
        return "no_pick_up" if operation == "pick_up" else None

    def service(self, position: Position, pallet: Pallet, agv: AGV, operation: Operation) -> Service:
        """The phases of a drop-off: the travel in, loaded, before the vehicle's base time, and the travel out,
        unloaded, after it.

        Args:
            position: A position of the truck.
            pallet: The pallet dropped off.
            agv: The vehicle that serves it.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            The service; each phase covers half the bed at the vehicle's battery level now.

        Raises:
            ValueError: The operation is a pick-up, or the type's speed or travel time is not positive and finite.
        """
        self._drop_off_only(operation)
        agv_type = agv.agv_type
        level = self._level(agv)
        half = self.dock.length / 2
        return Service(
            before=Phase("travel_in", self._bed_time(agv_type, float(pallet.sku.weight), level), half, loaded=True),
            leave=Phase("travel_out", self._bed_time(agv_type, 0.0, level), half),
        )

    def service_time(
        self, agv_type: AGVType, position: Position, operation: Operation, *, load_weight: float = 0.0
    ) -> float:
        """The travel in with `load_weight` plus the travel out, at a full battery, without the vehicle's base time.

        Args:
            agv_type: The type of the vehicle.
            position: A position of the truck.
            operation: ``"pick_up"`` or ``"drop_off"``.
            load_weight: The weight the vehicle carries in.

        Returns:
            The time.
        """
        self._drop_off_only(operation)
        return self._bed_time(agv_type, load_weight, 1.0) + self._bed_time(agv_type, 0.0, 1.0)

    def service_lock(self, position: Position) -> simpy.Resource:
        """The truck's lock: one vehicle inside at a time.

        Args:
            position: A position of the truck.

        Returns:
            The resource, shared by every position.
        """
        return self._lock

    def _drop_off_only(self, operation: Operation) -> None:
        if operation != "drop_off":
            raise ValueError(f"Truck {self.id!r}: nothing is picked up from a truck (rule 'no_pick_up')")

    @staticmethod
    def _level(agv: AGV) -> float:
        """The share of the battery's capacity that is left when the service starts, 1.0 for a type without a battery.

        As the travel executor reads the level before a run: a battery that is empty fails the run with
        ``battery_depleted`` (the idle power drained since the level was last accounted overdraws it, or the level is
        exactly 0), and otherwise the idle power is accounted first, so that the profile reads the level
        the vehicle has."""
        agv._fail_if_emptied(moving=True)
        agv.accrue_idle_power()
        battery = agv.battery
        return 1.0 if battery is None else battery.level_pct

    def _bed_time(self, agv_type: AGVType, load_weight: float, level: float) -> float:
        """The time to travel half the bed with `load_weight` at battery share `level`: ``(length / 2) / v_max`` for a
        profile with ``limits``, else the profile's ``travel_time`` of that distance."""
        half = self.dock.length / 2
        profile = agv_type.speed_profile
        if isinstance(profile, KinematicProfile):
            speed = profile.limits(load_weight, level).v_max
            if not (math.isfinite(speed) and speed > 0):
                raise ValueError(
                    f"Truck {self.id!r}: AGVType {agv_type.name!r} has v_max {speed!r} with a load of {load_weight!r}; "
                    "it must be finite and positive to travel into a truck"
                )
            return half / speed
        duration = profile.travel_time(half, load_weight, level)
        if not (math.isfinite(duration) and duration > 0):
            raise ValueError(
                f"Truck {self.id!r}: AGVType {agv_type.name!r} takes {duration!r} to travel {half!r} m with a load of "
                f"{load_weight!r}; it must be finite and positive to travel into a truck"
            )
        return duration

    def _begin_service(
        self, position: Position, agv: AGV, mission: Mission, operation: Operation, *, deltas: Deltas = Deltas.EMPTY
    ) -> None:
        """Record `agv` as inside (``inside``), then emit ``service.started`` with that change."""
        self._inside = agv
        super()._begin_service(
            position, agv, mission, operation, deltas=Deltas.build().set(self.id, "inside", agv.id).done()
        )

    def _end_service(
        self, position: Position, agv: AGV, mission: Mission, operation: Operation, *, deltas: Deltas = Deltas.EMPTY
    ) -> None:
        """Clear ``inside``, then emit ``service.ended`` with that change."""
        self._inside = None
        super()._end_service(
            position, agv, mission, operation, deltas=Deltas.build().set(self.id, "inside", None).done()
        )

    # Departure

    def depart(self) -> tuple[Pallet, ...]:
        """The truck leaves the dock with its pallets.

        Emits ``pallet.removed`` for each pallet in index order, then ``truck.departed``, frees the dock and retires
        the truck (``entity.retired``). The fleet then refuses its positions (``holder_retired``).

        Returns:
            The pallets it leaves with, in index order.

        Raises:
            ValueError: With nothing changed: a mission has a reservation on a position (the error names the mission), a
                vehicle is inside, a pallet of the truck has an open transport request, or the truck left already.
        """
        env = self.env
        if not env.entities.is_live(self):
            raise ValueError(f"Truck {self.id!r} left the dock already")
        for position in self.positions:
            for mission in (position.reserved_by, position.exit_reserved_by):
                if mission is not None:
                    raise ValueError(f"Truck {self.id!r} cannot depart: {mission.id} has reserved {position.id}")
        if (agv := self._inside) is not None:
            raise ValueError(f"Truck {self.id!r} cannot depart: {agv.id} is inside")
        pallets = self.pallets()
        for pallet in pallets:
            if (request := pallet.request) is not None:
                raise ValueError(f"Truck {self.id!r} cannot depart: {pallet.id} has the open request {request.id}")
        for pallet in pallets:
            remove_pallet(pallet)
        dock = self.dock
        dock._truck = None
        if env.wants(TruckDeparted):
            env.emit(
                TruckDeparted(
                    truck=self.id,
                    dock=dock.id,
                    pallets=tuple(pallet.id for pallet in pallets),
                    deltas=Deltas.build().set(dock.id, "truck", None).done(),
                )
            )
        env.entities.retire(self)
        return pallets

    # State

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: for each occupied or reserved position its pallet, SKU and missions, the vehicle
        inside, and the constants of the truck.

        Returns:
            The state, a mapping from field name to value, as events and traces record it.
        """
        pallets: dict[str, str] = {}
        skus: dict[str, str] = {}
        reserved: dict[str, str] = {}
        exits: dict[str, str] = {}
        for position in self.positions:  # none yet while the entity is being attached
            if (pallet := position.pallet) is not None:
                pallets[position.id], skus[position.id] = pallet.id, pallet.sku.id
            if (mission := position.reserved_by) is not None:
                reserved[position.id] = mission.id
            if (mission := position.exit_reserved_by) is not None:
                exits[position.id] = mission.id
        inside = self._inside
        return {
            "pallets": pallets,
            "skus": skus,
            "reserved": reserved,
            "exits": exits,
            "capacity": self.capacity,
            "dock": self.dock.id,
            "inside": None if inside is None else inside.id,
            "label": self.label,
        }

    def __repr__(self) -> str:
        return f"Truck(id={self.id!r}, dock={self.dock.id!r}, capacity={self.capacity})"


# The outline


def _outline(dock: Dock, nodes: Mapping[str, tuple[str, ...]], geometry: NetworkGeometry) -> Outline:
    """The dock's box from its node away from the network: along the direction of the facility rule from 0 to the
    bed's length, across from half the bed's width to the right of it to half to the left."""
    (node_id,) = nodes["node"]
    origin = geometry.positions[node_id]
    ux, uy = facility_direction(node_id, geometry)
    if uy == 0:
        heading = 0.0 if ux > 0 else 180.0
    elif ux == 0:
        heading = 90.0 if uy > 0 else 270.0
    else:
        heading = math.degrees(math.atan2(uy, ux)) % 360
    return outline_box(origin, heading, (0.0, dock.length), (-dock.width / 2, dock.width / 2))


register_kind(ComponentKind("dock", nodes=("node",), placement="outlined", outline=_outline))
