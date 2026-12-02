from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

import simpy

from simulatte._wire import wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind
from simulatte.intralogistics._resources import NotifyingContainer, NotifyingResource
from simulatte.intralogistics.events import WarehouseInventoryChanged, WarehouseSlotChanged

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from simulatte.layout.refs import NodeRef, PortRef

    from simpy.events import ProcessGenerator
    from simpy.resources.container import ContainerAmount
    from simpy.resources.resource import Request

    from simulatte.environment import Environment
    from simulatte.intralogistics.graph import LayoutGraph, Node
    from simulatte.intralogistics.sku import SKU
    from simulatte.rng import SamplerDescription


class Warehouse(Entity, kind="warehouse"):
    """A storage facility with per-SKU inventory and finite pick/put slots; its id is ``name``.

    Events (spec §6.4): ``warehouse.inventory_changed`` whenever an inventory container completes a put or a get,
    and ``warehouse.slot_changed`` whenever a pick or put slot is acquired or released.

    ``pick_time`` and ``put_time`` are a distribution description or a number (managed) or a callable
    ``(sku, quantity) -> float`` (opaque); they are bound to the streams ``<name>/pick`` and ``<name>/put``.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {"inventory": FieldSpec("float", collection="map"), "slots_in_use": FieldSpec("int")}
    )

    _input_bays: tuple[Node, ...]
    _output_bays: tuple[Node, ...]
    _pending_input_bays: tuple[NodeRef | PortRef, ...] | None
    _pending_output_bays: tuple[NodeRef | PortRef, ...] | None

    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        input_bays: Sequence[NodeRef | PortRef],
        output_bays: Sequence[NodeRef | PortRef],
        n_slots: int,
        products: list[SKU],
        initial_inventory: dict[SKU, int] | None = None,
        pick_time: SamplerDescription[float] | float | Callable[[SKU, int], float],
        put_time: SamplerDescription[float] | float | Callable[[SKU, int], float],
        label: str | None = None,
    ) -> None:
        self.env = env
        self.name = name
        for field, supplied in (("input_bays", input_bays), ("output_bays", output_bays)):
            checked = [node_input(env, node, component="Warehouse", parameter=field) for node in supplied]
            refs = tuple(ref for _, ref in checked if ref is not None)
            setattr(self, "_" + field, tuple(node for node, _ in checked))
            setattr(self, "_pending_" + field, refs or None)
        self._slots = NotifyingResource(env, capacity=n_slots, on_change=self._slot_changed)

        initial = initial_inventory or {}
        self.inventory: dict[SKU, simpy.Container] = {
            product: NotifyingContainer(
                env,
                capacity=float("inf"),
                init=initial.get(product, 0),
                on_change=self._inventory_reporter(product),
            )
            for product in products
        }

        self.total_picks: int = 0
        self.total_puts: int = 0
        self._total_pick_time: float = 0.0
        self._total_put_time: float = 0.0
        env.entities.attach(self, name=name, label=label)
        self._pick_time = env.bind(pick_time, kind="contextual", stream=f"{self.id}/pick", owner=self.id)
        self._put_time = env.bind(put_time, kind="contextual", stream=f"{self.id}/put", owner=self.id)

    @property
    def input_bays(self) -> tuple[Node, ...]:
        """The input bays, canonical nodes of the layout's network, in the order given; read-only."""
        if self._pending_input_bays is not None:
            pending(self, "input_bays")
        return self._input_bays

    @input_bays.setter
    def input_bays(self, value: tuple[Node, ...]) -> None:
        readonly("input_bays")

    @property
    def output_bays(self) -> tuple[Node, ...]:
        """The output bays, canonical nodes of the layout's network, in the order given; read-only."""
        if self._pending_output_bays is not None:
            pending(self, "output_bays")
        return self._output_bays

    @output_bays.setter
    def output_bays(self, value: tuple[Node, ...]) -> None:
        readonly("output_bays")

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: inventory level per SKU id and the number of slots in use."""
        return {
            "inventory": {sku.id: wire_float(container.level) for sku, container in self.inventory.items()},
            "slots_in_use": self._slots.count,
            "label": self.label,
        }

    def _inventory_reporter(self, sku: SKU) -> Callable[[NotifyingContainer, ContainerAmount], None]:
        """The change callback of the container of `sku`: emits ``warehouse.inventory_changed``."""

        def changed(container: NotifyingContainer, amount: ContainerAmount) -> None:
            env = self.env
            if env.wants(WarehouseInventoryChanged):
                level = wire_float(container.level)
                env.emit(
                    WarehouseInventoryChanged(
                        warehouse=self.id,
                        sku=sku.id,
                        level=level,
                        delta=wire_float(amount),
                        deltas=Deltas.build().put(self.id, "inventory", sku.id, level).done(),
                    )
                )

        return changed

    def _slot_changed(self, request: Request, granted: bool) -> None:
        """Emit ``warehouse.slot_changed`` after a slot was acquired or released."""
        env = self.env
        if env.wants(WarehouseSlotChanged):
            in_use = self._slots.count
            env.emit(
                WarehouseSlotChanged(
                    warehouse=self.id,
                    in_use=in_use,
                    deltas=Deltas.build().set(self.id, "slots_in_use", in_use).done(),
                )
            )

    def get_inventory_level(self, sku: SKU) -> float:
        if sku not in self.inventory:
            raise KeyError(f"Unknown product: {sku.id}")
        return self.inventory[sku].level

    def pick(self, sku: SKU, quantity: int, *, on_committed: Callable[[], None] | None = None) -> ProcessGenerator:
        if sku not in self.inventory:
            raise KeyError(f"Unknown product: {sku.id}")
        # Wait for inventory FIRST (no slot held — prevents deadlock with put)
        get_event = self.inventory[sku].get(quantity)
        try:
            yield get_event
        except simpy.Interrupt:
            if not get_event.triggered:
                get_event.cancel()
            raise
        if on_committed is not None:
            on_committed()
        # Then acquire a slot for the physical pick operation
        with self._slots.request() as req:
            yield req
            pick_time = self._pick_time(sku, quantity)
            yield self.env.timeout(pick_time)
            self.total_picks += 1
            self._total_pick_time += pick_time

    def put(self, sku: SKU, quantity: int) -> ProcessGenerator:
        if sku not in self.inventory:
            raise KeyError(f"Unknown product: {sku.id}")
        with self._slots.request() as req:
            yield req
            put_time = self._put_time(sku, quantity)
            yield self.env.timeout(put_time)
            yield self.inventory[sku].put(quantity)
            self.total_puts += 1
            self._total_put_time += put_time

    def nearest_input_bay(self, from_node: Node, graph: LayoutGraph) -> Node:
        """The input bay nearest `from_node` by the chord length of the shortest path, the first among equals.

        A chord-distance helper: the fleet coordinator chooses bays by its router's cost instead
        (:meth:`~simulatte.intralogistics.FleetCoordinator.best_bay`), which differs on an arc longer than its chord.
        """
        return self._nearest_bay(from_node, self.input_bays, graph)

    def nearest_output_bay(self, from_node: Node, graph: LayoutGraph) -> Node:
        """The output bay nearest `from_node`, as :meth:`nearest_input_bay` ranks the input bays."""
        return self._nearest_bay(from_node, self.output_bays, graph)

    @staticmethod
    def _nearest_bay(from_node: Node, bays: Sequence[Node], graph: LayoutGraph) -> Node:
        def _graph_distance(bay: Node) -> float:
            path = graph.shortest_path(from_node, bay)
            if path is None:
                return float("inf")
            return graph.path_distance(path)

        return min(bays, key=_graph_distance)

    @property
    def average_pick_time(self) -> float:
        return self._total_pick_time / self.total_picks if self.total_picks > 0 else 0.0

    @property
    def average_put_time(self) -> float:
        return self._total_put_time / self.total_puts if self.total_puts > 0 else 0.0

    def __repr__(self) -> str:
        return f"Warehouse(name={self.name!r})"


register_kind(ComponentKind("warehouse", nodes=("input_bays", "output_bays"), placement="beside"))
