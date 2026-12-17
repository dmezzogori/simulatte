"""The buffer: positions served from one node, the plain end of a mission."""

from __future__ import annotations

import math
import numbers
from typing import TYPE_CHECKING, Any, ClassVar

from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.intralogistics.pallet import (
    Holder,
    Operation,
    Pallet,
    Position,
    Service,
    create_pallet,
    remove_pallet,
)
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV, AGVType
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.sku import SKU
    from simulatte.layout.refs import NodeRef, PortRef
    from simulatte.rng import SamplerDescription


class Buffer(Holder, Entity, kind="buffer"):
    """Positions served from one node, with a capacity; optionally an endless source or an endless sink of pallets.

    A buffer has no internal geometry and its node is a service node.

    A source keeps every position filled: at the end of each pick-up it creates a new pallet of the same SKU at the
    position (``pallet.created`` after the ``pallet.moved`` of the pick-up). A sink removes each pallet at the end of
    its drop-off (``pallet.removed`` after the ``pallet.moved``), so its position is free again at that instant.

    Its recorded state maps each position id to the pallet, the SKU, the mission reserving it and the mission taking its
    pallet (``pallets``, ``skus``, ``reserved``, ``exits``).

    Args:
        env: The environment.
        name: The id of the buffer.
        node: The handle of the node the positions are served from: ``layout.node(id)`` or a port.
        capacity: The number of positions.
        source: The SKUs of an endless source: every position holds a pallet at the start, position ``k`` one of SKU
            ``source[k % len(source)]``. Empty for a buffer that is not a source.
        sink: Whether the buffer removes each pallet dropped into it.
        initial: Pallets to create at the start, as a mapping from SKU to count, filled from position 0 in mapping
            order.
        pick_time: The buffer's time of a pick-up: a distribution description or a number, or a callable ``(pallet) ->
            float``, which the run manifest cannot describe. Drawn from the stream ``<id>/pick``.
        put_time: The buffer's time of a drop-off, in the same forms. Drawn from the stream ``<id>/put``.
        label: Optional display label; defaults to the id.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "pallets": FieldSpec("str", collection="map"),
            "skus": FieldSpec("str", collection="map"),
            "reserved": FieldSpec("str", collection="map"),
            "exits": FieldSpec("str", collection="map"),
            "capacity": FieldSpec("int"),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        node: NodeRef | PortRef,
        capacity: int,
        source: Sequence[SKU] = (),
        sink: bool = False,
        initial: Mapping[SKU, int] | None = None,
        pick_time: SamplerDescription[float] | float | Callable[[Pallet], float] = 0.0,
        put_time: SamplerDescription[float] | float | Callable[[Pallet], float] = 0.0,
        label: str | None = None,
    ) -> None:
        if type(capacity) is not int or capacity < 1:
            raise ValueError(f"Buffer {name!r}: capacity must be an int of at least 1, got {capacity!r}")
        source = tuple(source)
        if source and (sink or initial):
            raise ValueError(f"Buffer {name!r}: a source cannot also be a sink or have initial pallets")
        initial = dict(initial or {})
        for sku, count in initial.items():
            if type(count) is not int or count < 0:
                raise ValueError(f"Buffer {name!r}: the initial count of {sku.id!r} must be a non-negative int")
        if sum(initial.values()) > capacity:
            raise ValueError(f"Buffer {name!r}: {sum(initial.values())} initial pallets exceed its capacity {capacity}")
        for field, value in (("pick_time", pick_time), ("put_time", put_time)):
            if isinstance(value, bool):
                raise ValueError(f"Buffer {name!r}: {field} must be a number, a distribution or a callable: {value!r}")
            if isinstance(value, numbers.Real) and not (math.isfinite(float(value)) and float(value) >= 0):
                raise ValueError(f"Buffer {name!r}: {field} must be finite and not negative, got {value!r}")
        self.env = env
        self.name = name
        self._node, self._pending_node = node_input(env, node, component="Buffer", parameter="node")
        self.capacity = capacity
        self.source = source
        self.sink = sink
        self._pick_value, self._put_value = pick_time, put_time
        env.entities.attach(self, name=name, label=label)
        self._pick_time = env.bind(pick_time, kind="contextual", stream=f"{self.id}/pick", owner=self.id)
        self._put_time = env.bind(put_time, kind="contextual", stream=f"{self.id}/put", owner=self.id)
        self.positions = tuple(Position(self, index, lambda: self.node) for index in range(capacity))
        if source:
            for index, position in enumerate(self.positions):
                create_pallet(position, source[index % len(source)])
        else:
            made = (sku for sku, count in initial.items() for _ in range(count))
            for position, sku in zip(self.positions, made, strict=False):
                create_pallet(position, sku)

    @property
    def node(self) -> Node:
        """The service node of every position, a canonical node of the layout's network; read-only."""
        if self._pending_node is not None:
            pending(self, "node")
        assert self._node is not None
        return self._node

    @node.setter
    def node(self, value: Node) -> None:
        readonly("node")

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: for each occupied or reserved position its pallet, SKU and reserving missions.

        Returns:
            The state, a mapping from field name to value, as events and traces record it.
        """
        pallets: dict[str, str] = {}
        skus: dict[str, str] = {}
        reserved: dict[str, str] = {}
        exits: dict[str, str] = {}
        for position in self.positions:
            if (pallet := position.pallet) is not None:
                pallets[position.id], skus[position.id] = pallet.id, pallet.sku.id
            if (mission := position.reserved_by) is not None:
                reserved[position.id] = mission.id
            if (mission := position.exit_reserved_by) is not None:
                exits[position.id] = mission.id
        return {
            "pallets": pallets,
            "skus": skus,
            "reserved": reserved,
            "exits": exits,
            "capacity": self.capacity,
            "label": self.label,
        }

    def available(self, sku: SKU) -> Pallet | None:
        """The first pallet of `sku` that can be requested.

        Args:
            sku: The SKU wanted.

        Returns:
            The first pallet of that SKU in index order with no exit reservation and no open request, or None.
        """
        for position in self.positions:
            pallet = position.pallet
            if (
                pallet is not None
                and pallet.sku == sku
                and position.exit_reserved_by is None
                and pallet.request is None
            ):
                return pallet
        return None

    def service(self, position: Position, pallet: Pallet, agv: AGV, operation: Operation) -> Service:
        """The buffer's time of the service: a draw of ``pick_time`` for a pick-up, of ``put_time`` for a drop-off.

        Args:
            position: A position of the holder.
            pallet: The pallet picked up or dropped off.
            agv: The vehicle that serves it.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            The service, with that time and no phase.
        """
        draw = self._pick_time if operation == "pick_up" else self._put_time
        return Service(extra=draw(pallet))

    def service_time(
        self, agv_type: AGVType, position: Position, operation: Operation, *, load_weight: float = 0.0
    ) -> float:
        """The time of the service when ``pick_time`` or ``put_time`` is a number.

        Args:
            agv_type: The type of the vehicle.
            position: A position of the holder.
            operation: ``"pick_up"`` or ``"drop_off"``.
            load_weight: The weight the vehicle carries.

        Returns:
            The time.

        Raises:
            TypeError: The time is a distribution or a callable, which has no single time.
        """
        value = self._pick_value if operation == "pick_up" else self._put_value
        if not isinstance(value, numbers.Real):
            raise TypeError(f"Buffer {self.id!r}: its {operation} time is not a constant, so it has no service time")
        return float(value)

    def picked_up(self, position: Position, pallet: Pallet) -> None:
        """A source refills the position with a new pallet of the same SKU.

        Args:
            position: The position that changed.
            pallet: The pallet moved.
        """
        if self.source:
            create_pallet(position, pallet.sku)

    def dropped_off(self, position: Position, pallet: Pallet) -> None:
        """A sink removes the pallet.

        Args:
            position: The position that changed.
            pallet: The pallet moved.
        """
        if self.sink:
            remove_pallet(pallet)

    def __repr__(self) -> str:
        node = "unbound" if self._node is None else repr(self._node.id)  # unbound until the layout is prepared
        return f"Buffer(name={self.name!r}, node={node}, capacity={self.capacity})"


register_kind(ComponentKind("buffer", nodes=("node",), placement="beside"))
