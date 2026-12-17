"""Environment-owned layout declarations and preparation facade."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields, is_dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .bundle import ResolvedLayout, finalize_layout, validate_file_eligibility
from .auto import _BOUND_KINDS, AutoLayer, NetworkGeometry, TargetMetadata, auto_layout
from .binding import _loaded, bind_components, registered
from .dependencies import MISSING, DependencyClosure
from .errors import LayoutDiagnostic, LayoutError, LayoutNotReady, sort_diagnostics
from .io import load_layout, save_layout
from .kinds import KINDS_1_2
from .layers import FileLayer, ResolvedValues, _thaw, resolve_layers
from .lifecycle import PreparationCoordinator, PreparationState
from .network import ResolvedNetwork, resolve_network
from .refs import Address, GraphRef, NodeRef, PortRef, ValueRef, _Ref
from .topology import snapshot_topology
from .types import Explicit, Grid, Lanes, Lattice, LayoutLimits, NetworkOverride, Point, _freeze

if TYPE_CHECKING:
    from simulatte.entities import Entity
    from simulatte.environment import Environment
    from simulatte.intralogistics.graph import Node

_FINALIZED_NETWORK = (
    "the layout is finalized when it is prepared, at env.activate() or the first env.run(): declare the network on "
    "env.layout before activating; components with handles may still be added later"
)
"""Why a network cannot be declared, or first used, once the layout is finalized, and what to do."""

_CANONICAL_NODE = (
    "take the node of the same id from fleet.graph, or env.layout.prepare().network.node(env.layout.node(id).address)"
)
"""Where the canonical node an AGV moves to comes from."""

_PRODUCTION_KINDS = frozenset({"server", "psp", "node", "shopfloor", "router", "job"})
"""The kinds of the production layer that are targets; the kinds of components are targets once registered."""


def _is_builtin(kind: str) -> bool:
    return kind in _PRODUCTION_KINDS or registered(kind) is not None


def _data(value: Any, owner: object) -> Any:
    if isinstance(value, (NodeRef, PortRef, GraphRef, ValueRef)):
        if value.owner is not owner:
            raise LayoutError("foreign layout reference", code="foreign-handle")
        return value.to_dict()
    if isinstance(value, Point):
        return [value.x, value.y, value.z]
    if isinstance(value, Mapping):
        return {key: _data(item, owner) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_data(item, owner) for item in value]
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _data(getattr(value, field.name), owner)
            for field in fields(value)
            if getattr(value, field.name) is not None
        }
    return value


def _binds(obj: Entity, node: Node) -> bool:
    """Whether `obj` is the binding of `node` (imported here: only a model with a network binds nodes)."""
    from simulatte.intralogistics.graph import NodeBinding

    return type(obj) is NodeBinding and obj.node is node


@dataclass(frozen=True)
class _PreparedLayout:
    """Internal input of the finalizer; no provisional hashes or bundle format."""

    values: ResolvedValues
    auto: AutoLayer
    network: ResolvedNetwork
    closure: DependencyClosure
    stage_records: Mapping[str, Any]
    required_paths: tuple[Any, ...]
    diagnostics: tuple[LayoutDiagnostic, ...]
    explicitly_named: frozenset[str]


class Layout:
    """The layout of an environment: where its entities stand, and its transport network.

    Every environment has one layout, ``env.layout``, created on first read. Create it yourself with
    ``Layout(env, file=..., limits=...)`` only to give it a layout file or limits, before the first read of
    ``env.layout`` and before activation.

    Use it in this order:

    1. Before preparation, place entities (:meth:`place`, :meth:`flow`), set the grid and declare the network
       (:meth:`set_grid`, :meth:`set_network`, :meth:`override`).
    2. Build components with handles of the layout, not with nodes or graphs: :meth:`graph`, :meth:`node`,
       :meth:`node_at` and :meth:`port` return them.
    3. :meth:`prepare` generates the network, resolves the handles and places the entities; ``env.activate()`` or
       the first ``env.run()`` does it when you have not. After it, the declarations cannot change, and the physical
       fields of components (``agv.current_node``, ``fleet.graph``) hold the resolved nodes and graph.

    Args:
        env: The environment.
        file: A layout file whose values win over the code's.
        limits: The size limits of the file and the network.

    Raises:
        LayoutError: The environment already has a layout, or the file is invalid.
    """

    def __init__(
        self, env: Environment, *, file: str | Path | None = None, limits: LayoutLimits = LayoutLimits()
    ) -> None:
        if env._layout is not None:
            raise LayoutError(
                "the environment already has a layout: Layout(env, ...) must come before the first use of env.layout "
                "and before activation",
                code="lifecycle-error",
            )
        self.env, self.limits = env, limits
        layer = FileLayer({"schema_version": "1.0"}) if file is None else load_layout(file, limits=limits)
        self._placed: set[str] = set()
        self._flows: list[tuple[str, ...]] = []
        self._requirements: list[tuple[NodeRef | PortRef, NodeRef | PortRef]] = []
        self._resource_managers: list[Any] = []
        self._resource_owner: object | None = None
        self._custom_managers: list[tuple[Any, object, str]] = []
        self._binding_node: Node | None = None
        self._attaching_target: tuple[str, str] | None = None
        self._canonical_nodes: dict[str, Node] = {}
        self._auto: AutoLayer | None = None
        self._required_paths: tuple[Any, ...] = ()
        self._coordinator = PreparationCoordinator(
            env,
            owner=self,
            host=self,
            file_layer=layer,
            network_builder=self._build_network,
            graph_of=self._graph_of,
            node_resolver=self._resolve_node,
            node_identity=lambda node: node.id,
            target_provider=self._targets,
            validate=self._validate,
            bind=lambda _: bind_components(self),
            finalize=self._finalize,
            binding_guard=env._scheduling_blocked,
        )
        for entity in env.entities.live():
            if _is_builtin(entity.kind):
                self._coordinator.attach_target(entity.id, entity.kind)
        env._layout = self

    @classmethod
    def from_dict(
        cls, env: Environment, file_layer: Mapping[str, Any], *, limits: LayoutLimits = LayoutLimits()
    ) -> Layout:
        """Create the layout of ``env`` with a file layer given as a dict.

        Call it where you would call ``Layout(env, file=...)``: before the first read of ``env.layout`` and before
        activation.

        Args:
            env: The environment.
            file_layer: The file layer, in the format of a layout file.
            limits: The size limits of the file and the network.

        Returns:
            The environment's layout.

        Raises:
            LayoutError: The environment already has a layout, or the data is invalid or over the limits.
        """
        layer = FileLayer(file_layer, max_nesting=limits.max_nesting)
        if len(layer.data.get("placements", {})) > limits.max_placements:
            raise LayoutError("max_placements exceeded")
        result = cls(env, limits=limits)
        result._coordinator.file_layer = layer
        result._coordinator.values = result._coordinator._resolve()
        return result

    def _targets(self) -> dict[str, str]:
        result = {
            entity.id: entity.kind
            for entity in self.env.entities.live()
            if _is_builtin(entity.kind) or entity.id in self._placed
        }
        coordinator = getattr(self, "_coordinator", None)
        if coordinator is not None:
            if self._attaching_target is not None:
                entity_id, kind = self._attaching_target
                result[entity_id] = kind
            if coordinator.network is not None:
                result.update({definition.id: "node" for definition in coordinator.network.definitions.nodes.values()})
            else:
                raw = resolve_layers(coordinator._code, coordinator.file_layer, code_checked=True).explicit_data.get(
                    "network", {}
                )
                if raw.get("type") == "explicit":
                    result.update({node["id"]: "node" for node in raw.get("nodes", ())})
        return result

    def _entity_id(self, entity: Entity | str, call: str, takes: str) -> str:
        if isinstance(entity, str):
            return entity
        if isinstance(entity, _Ref):
            address = entity.address.to_dict()
            advice = (
                f": to place the node {address['id']!r}, write layout.place({address['id']!r}, kind='node', ...)"
                if call == "layout.place" and isinstance(entity, NodeRef) and address["kind"] == "explicit"
                else ""
            )
            raise LayoutError(
                f"{call} takes {takes}; {type(entity).__name__} is a layout handle, which stands for a part of "
                f"the layout when constructing a component, and is not an entity{advice}",
                code="foreign-handle",
            )
        if not self.env.entities.is_live(entity):
            raise LayoutError("placement/flow entity belongs to another environment or is not live")
        return entity.id

    def place(self, entity: Entity | str, *, kind: str | None = None, **placement_patch: Any) -> None:
        """Set the placement of an entity in code.

        A placement set this way wins over the automatic one, and a layout file wins over it. Call it before
        preparation or inside a stage.

        Args:
            entity: An entity of this environment, or the id of one, with ``kind``.
            kind: The kind of the entity; required with an id, and equal to the entity's kind otherwise.
            **placement_patch: Any of ``position`` (a :class:`Point`), ``rotation`` (degrees, counter-clockwise),
                ``footprint`` (a :class:`Footprint`), ``ports`` (name to :class:`Port`), ``obstacle`` (true to
                make the network go around it) and ``visual`` (presentation values such as ``color`` and
                ``label``).

        Raises:
            LayoutError: The layout is prepared, the entity is a layout handle or not live in this environment,
                ``kind`` is missing or differs, or a property is unknown or invalid.
        """
        self._coordinator._mutable()
        entity_id = self._entity_id(
            entity, "layout.place", "an entity of this environment, or the id of one with kind=..."
        )
        if isinstance(entity, str):
            if kind is None:
                raise LayoutError("string placement target requires kind")
        else:
            if kind is not None and kind != entity.kind:
                raise LayoutError("placement kind differs from entity kind")
            kind = entity.kind
        if set(placement_patch) - {"position", "rotation", "footprint", "ports", "obstacle", "visual"}:
            raise LayoutError("unknown placement property")
        data = {"kind": kind, **_data(placement_patch, self)}
        self._coordinator.declare({"placements": {entity_id: data}})
        self._placed.add(entity_id)
        if self.env.entities.kind_of(entity_id) is not None and entity_id not in self._coordinator._targets:
            self._coordinator.attach_target(entity_id, kind)

    def flow(self, entities: Sequence[Entity | str]) -> None:
        """Tell the automatic placement that ``entities`` follow each other in this order.

        It changes where they are drawn and nothing else. Call it before preparation or inside a stage.

        Args:
            entities: The entities of the flow, or their ids.

        Raises:
            LayoutError: The layout is prepared, or an entity is a layout handle or not live in this environment.
        """
        self._coordinator._mutable()
        self._flows.append(
            tuple(
                self._entity_id(entity, "layout.flow", "the entities of the flow, or their ids") for entity in entities
            )
        )

    def set_grid(self, grid: Grid) -> None:
        """Set the grid on which a :class:`Lattice` generates its nodes.

        Args:
            grid: The grid.

        Raises:
            LayoutError: ``grid`` is not a :class:`Grid`, or the layout is prepared.
        """
        if not isinstance(grid, Grid):
            raise LayoutError("grid must be a Grid")
        self._coordinator.declare({"grid": _data(grid, self)})

    def set_network(self, spec: Lattice | Lanes | Explicit) -> None:
        """Declare the transport network.

        An environment has one network; a second declaration before preparation replaces the first.

        Args:
            spec: The declaration: :class:`Explicit`, :class:`Lattice` or :class:`Lanes`.

        Raises:
            LayoutError: ``spec`` is not one of those declarations (a ``LayoutGraph`` must be wrapped in
                :class:`Explicit`), or the layout is prepared.
        """
        if not isinstance(spec, (Lattice, Lanes, Explicit)):
            from simulatte.intralogistics.graph import LayoutGraph

            if isinstance(spec, LayoutGraph):
                raise LayoutError(
                    "network must be Lattice, Lanes or Explicit: declare a LayoutGraph with "
                    "layout.set_network(Explicit(graph))"
                )
            raise LayoutError("network must be Lattice, Lanes or Explicit")
        if self._coordinator.state is PreparationState.FINALIZED:
            raise LayoutError(f"cannot declare the network: {_FINALIZED_NETWORK}", code="lifecycle-error")
        self._coordinator.declare({"network": {"type": type(spec).__name__.lower(), **_data(spec, self)}})

    def override(self, override: NetworkOverride) -> None:
        """Change the properties of one element of the generated network.

        Args:
            override: The override.

        Raises:
            LayoutError: ``override`` is not a :class:`NetworkOverride`, or the layout is prepared.
        """
        if not isinstance(override, NetworkOverride):
            raise LayoutError("override must be a NetworkOverride")
        # Lists replace across layers; aggregate only the code declarations here.
        records = []
        for _, patch in self._coordinator._code:
            if "overrides" in patch:
                records = _thaw(patch["overrides"])
        self._coordinator.declare({"overrides": [*records, _data(override, self)]})

    def ref(self, *path: str) -> ValueRef:
        """Return a handle that names a layout value, for a stage or a hook to read.

        Args:
            *path: The keys of the value, as in a layout file: ``ref("placements", "hall", "footprint", "width")``.

        Returns:
            The handle; read it with ``ctx.physical(ref)`` in a stage or with :meth:`physical` after preparation.
        """
        return self._coordinator.ref(*path)

    def node(self, node_id: str) -> NodeRef:
        """Return a handle of the node of an :class:`Explicit` network with this id.

        Args:
            node_id: The id of the node.

        Returns:
            The handle, which a component's node argument takes.

        Raises:
            LayoutError: ``node_id`` is a node rather than its id.
        """
        if not isinstance(node_id, str):
            from simulatte.intralogistics.graph import Node

            if isinstance(node_id, Node):
                raise LayoutError(f"layout.node() takes a node id: write layout.node(node.id), here {node_id.id!r}")
        return self.node_at(Address({"kind": "explicit", "id": node_id}))

    def node_at(self, address: Address) -> NodeRef:
        """Return a handle of a generated node, such as a lattice cell or a lane vertex.

        Args:
            address: The node's address, for example ``Address({"kind": "lattice", "i": 2, "j": 0})``.

        Returns:
            The handle, which a component's node argument takes.

        Raises:
            LayoutError: The address is not the address of a node.
        """
        return NodeRef(self, address)

    def port(self, entity: Entity | str, port_name: str) -> PortRef:
        """Return a handle of a named port of a placed entity.

        Args:
            entity: The entity, or its id.
            port_name: The name of the port, as declared in the entity's placement.

        Returns:
            The handle, which resolves to the port's node and which a component's node argument takes.

        Raises:
            LayoutError: The entity is a layout handle or not live in this environment.
        """
        return PortRef(
            self, self._entity_id(entity, "layout.port", "an entity of this environment, or its id"), port_name
        )

    def graph(self) -> GraphRef:
        """Return a handle of the network's graph, for ``Fleet(graph=)`` and ``ReservationController(graph=)``.

        Returns:
            The handle.
        """
        return self._coordinator.graph()

    def require_path(self, a: NodeRef | PortRef, b: NodeRef | PortRef) -> None:
        """Make preparation fail unless the network has a directed route from ``a`` to ``b``.

        Args:
            a: The start, a node or port handle of this layout.
            b: The end, a node or port handle of this layout.

        Raises:
            LayoutError: The layout is prepared, or a handle is not of this layout. Preparation raises
                ``LayoutError`` with the code ``unreachable-required-path`` when no route exists.
        """
        self._coordinator._mutable()
        for ref in (a, b):
            self._accept_reference(ref, (NodeRef, PortRef))
        self._requirements.append((a, b))

    def stage(self, name: str, *, reads: Sequence[ValueRef | GraphRef], after: Sequence[str] = ()) -> Callable:
        """Return a decorator that registers a stage: a function that builds part of the model from layout values.

        The decorated function takes a context ``ctx`` and reads values with ``ctx.physical(ref)`` and the graph
        with ``ctx.graph(ref)``, only those named in ``reads``. Stages run at preparation, in declaration order,
        each after the stages named in ``after``.

        Args:
            name: The stage's name; unique and not ``declare``.
            reads: The handles of the values and the graph that the stage reads.
            after: The names of the stages that must run first.

        Returns:
            The decorator, which returns the function unchanged.

        Raises:
            LayoutError: Preparation has started, or a stage of this name exists.
        """
        return self._coordinator.stage(name, reads=reads, after=after)

    def on_bind(self, name: str, callback: Callable, *, reads: Sequence[ValueRef | GraphRef] = ()) -> None:
        """Register a hook that runs at preparation, after validation, when components are bound to the network.

        The hook takes a context ``ctx`` with ``ctx.physical``, ``ctx.graph`` and ``ctx.node``, which read only what
        ``reads`` names. A custom traffic controller registers its resources this way; see
        :meth:`register_resource_owner`.

        Args:
            name: The hook's name; unique.
            callback: The hook.
            reads: The handles of the values and the graph that the hook reads.

        Raises:
            LayoutError: Preparation has started, or a hook of this name exists.
        """
        self._coordinator.on_bind(name, callback, reads=reads)

    def load(self, path: str | Path) -> None:
        """Replace the file layer with the layout file at ``path``.

        Args:
            path: The layout file.

        Raises:
            LayoutError: Preparation has started, or the file is invalid or over the limits.
        """
        self._coordinator._mutable(registration=True)
        layer = load_layout(path, limits=self.limits)
        self._coordinator.file_layer = layer
        self._coordinator.values = self._coordinator._resolve()

    def save(self, path: str | Path) -> None:
        """Write the file layer to ``path`` as its author wrote it, entries without a target included.

        Args:
            path: The file to write.
        """
        save_layout(path, self._coordinator.file_layer)

    def to_dict(self) -> dict[str, Any]:
        """Return the file layer as a dict in the format of a layout file.

        Returns:
            The file layer.
        """
        return self._coordinator.file_layer.to_dict()

    def physical(self, ref: ValueRef, *, default: Any = MISSING) -> Any:
        """Read a physical layout value.

        Inside a stage or a hook it reads as ``ctx.physical`` does. After preparation it reads only values that a
        stage or a hook declared. The value is canonical: lengths are floats, rotations are modulo 360, and
        mappings are read-only.

        Args:
            ref: The handle of the value, from :meth:`ref`.
            default: The value to return when the value is not set; without it, a missing value raises.

        Returns:
            The value.

        Raises:
            LayoutNotReady: Called before preparation, outside a stage or a hook.
            LayoutError: The handle is of another layout, or the value is missing or was not declared.
        """
        return self._coordinator.physical(ref, default=default)

    def prepare(self) -> Any:
        """Prepare the layout: run the stages, generate the network, resolve the handles and place the entities.

        ``env.activate()`` and the first ``env.run()`` call it. Call it yourself to inspect the result before the
        run; a second call returns the same result. It never advances simulated time.

        Returns:
            The :class:`ResolvedLayout`.

        Raises:
            LayoutError: The layout is invalid. A failed preparation is final: build a new environment.
        """
        return self._coordinator.prepare()

    def _accept_reference(self, value: Any, classes: tuple[type, ...]) -> None:
        state = self._coordinator.state
        if state not in (PreparationState.DECLARING, PreparationState.RESOLVING, PreparationState.FINALIZED):
            raise LayoutError(f"cannot construct layout consumer while {state.value}", code="lifecycle-error")
        if not isinstance(value, classes) or value.owner is not self:
            raise LayoutError(
                "layout consumers require a reference from the same layout; direct nodes/graphs are invalid",
                code="foreign-handle",
            )

    def _resolve_node(self, ref: NodeRef | PortRef) -> Node:
        self._coordinator._owner(ref)
        return self._coordinator.network.node(ref.address)

    def _bound_nodes(self, refs: Sequence[NodeRef | PortRef]) -> tuple[str, ...] | None:
        """The ids of the nodes a facility is bound to, in binding order, each once: the ``node_ids`` of its target,
        the input of its placement."""
        return tuple(dict.fromkeys(self._resolve_node(ref).id for ref in refs))

    def _resolve_late_node(self, ref: NodeRef | PortRef) -> Node:
        """`ref` resolved for a component constructed after preparation; without a network that names the cause."""
        if self._coordinator.values.at(("network",), explicit=True).state != "present":
            raise LayoutError(
                f"node reference requires a declared network: {_FINALIZED_NETWORK}",
                code="missing-handle",
                path=("network",),
            )
        return self._resolve_node(ref)

    def _bind_node(self, ref: NodeRef | PortRef, entity_id: str, field: str) -> Node:
        node = self._resolve_node(ref)
        self._coordinator.closure.bind(f"{entity_id}:{field}", {"address": ref.to_dict(), "endpoint": node.id})
        return node

    def _build_network(self, values: ResolvedValues, closure: DependencyClosure) -> ResolvedNetwork:
        network = resolve_network(values, closure, limits=self.limits)
        self._canonical_nodes = {node.id: node for node in network.graph.nodes}
        return network

    def _graph_of(self, network: ResolvedNetwork):
        if self._coordinator.values.at(("network",), explicit=True).state != "present":
            if self._coordinator.state is PreparationState.FINALIZED:
                raise LayoutError(
                    f"graph reference requires a declared network: {_FINALIZED_NETWORK}",
                    code="missing-handle",
                    path=("network",),
                )
            raise LayoutError("graph reference requires a declared network", code="missing-handle", path=("network",))
        return network.graph

    def _validate_node(self, node: Node | None) -> None:
        if node is None:
            return
        try:
            if self._canonical_nodes.get(node.id) is node:
                return
        except LayoutNotReady:
            if not isinstance(node, (NodeRef, PortRef, GraphRef, ValueRef)):
                raise
            raise LayoutError(
                f"AGV movement takes a node of the resolved network, not a layout handle ({type(node).__name__}): "
                f"handles are for constructing components; {_CANONICAL_NODE}"
            ) from None
        raise LayoutError(self._refused_node(node))

    def _refused_node(self, node: Node) -> str:
        """Why `node`, which is not the canonical node of its id, is refused, in words that are true for it.

        Only an error path asks: the accepted path is the identity check of :meth:`_validate_node`.
        """
        head = "AGV movement requires an exact canonical enabled graph node, the object of the resolved network"
        network = self._coordinator.network
        if network is None:
            declared = self._coordinator.values.at(("network",), explicit=True).state == "present"
            return f"{head}: " + (
                "the network is declared but not prepared yet: call env.layout.prepare() or env.activate()"
                if declared
                else "this layout has no network: declare one with env.layout.set_network(...)"
            )
        canonical = self._canonical_nodes.get(node.id)
        if canonical is None:
            disabled = any(not d.enabled and d.id == node.id for d in network.definitions.nodes.values())
            if disabled:
                return (
                    f"{head}: node {node.id!r} is disabled in the network, so no AGV can be at it or move to it; "
                    "enable it with a NetworkOverride or choose an enabled node"
                )
            return (
                f"{head}: {node.id!r} is not the id of a node of this environment's network, so it is another "
                "network's node or one the script built; choose a node of fleet.graph or "
                "env.layout.prepare().network.graph"
            )
        if not isinstance(node, type(canonical)):
            return f"{head}: {_CANONICAL_NODE}; this is a {type(node).__name__}, not a Node"
        if canonical == node:
            return (
                f"{head}: {_CANONICAL_NODE}; this Node is equal to the network's node of that id but is another "
                "object (one the script built, or one of another environment's network)"
            )
        return (
            f"{head}: {_CANONICAL_NODE}; this Node has the id of a node of the network but lies elsewhere "
            f"({node.x}, {node.y} against {canonical.x}, {canonical.y}), so it was built by the script or belongs to "
            "another environment's network"
        )

    def _before_attach(self, obj: Entity, entity_id: str) -> None:
        coordinator = self._coordinator
        if coordinator.state is PreparationState.FINALIZED:
            return  # constructor preflight already resolved frozen graph refs; run-time entities are not targets
        if self._binding_node is not None and _binds(obj, self._binding_node):
            return
        coordinator._mutable()
        if _is_builtin(obj.kind) or entity_id in self._placed:
            self._attaching_target = (entity_id, obj.kind)
            try:
                coordinator.attach_target(entity_id, obj.kind)
            finally:
                self._attaching_target = None

    def _register_manager(self, manager: Any) -> None:
        """Register a built-in traffic controller (``ReservationController``) as the owner of the graph's resources;
        it gets the resolved graph and capacities at binding (``_install_layout_graph``)."""
        if self._coordinator.state is PreparationState.FINALIZED:
            raise LayoutError(
                f"{type(manager).__name__} must be constructed before the layout is prepared: it takes the network's "
                "resources at binding, which env.layout.prepare() and env.activate() finish",
                code="lifecycle-error",
            )
        self._coordinator._mutable()
        if self._resource_owner is not None and self._resource_owner is not manager:
            raise LayoutError("one shared resource owner is allowed per layout graph")
        self._resource_owner = manager
        self._resource_managers.append(manager)

    def register_resource_owner(self, manager: Any, *, owner: object, graph: GraphRef, binder: str) -> None:
        """Register a custom traffic controller as the owner of the network's resources.

        Called before preparation by a traffic controller that is not built in, which a
        :class:`~simulatte.intralogistics.fleet.Fleet` then accepts. The controller sets up its resources in the
        :meth:`on_bind` hook named ``binder``, which must be registered before preparation.

        Args:
            manager: The controller.
            owner: The identity of the resources; controllers that share resources pass the same object. It is
                never saved.
            graph: The handle from :meth:`graph`.
            binder: The name of the controller's :meth:`on_bind` hook.

        Raises:
            LayoutError: Preparation has started, ``graph`` is not of this layout, another owner is registered,
                or ``manager`` is registered already.
        """
        self._coordinator._mutable(registration=True)
        self._accept_reference(graph, (GraphRef,))
        if owner is None or (self._resource_owner is not None and self._resource_owner is not owner):
            raise LayoutError("one shared resource owner is allowed per layout graph")
        if any(item[0] is manager for item in self._custom_managers):
            raise LayoutError("custom resource manager already registered")
        self._resource_owner = owner
        self._custom_managers.append((manager, owner, binder))

    def validate_fleet(self, members: Sequence[Any], controller: Any) -> None:
        """Check that a fleet's vehicles and traffic controller can run on this layout.

        Called by every :class:`~simulatte.intralogistics.fleet.Fleet` when it is built. A controller that controls
        occupancy must be registered with this layout: a built-in one by its constructor, any other with
        :meth:`register_resource_owner`.

        Args:
            members: The fleet's vehicles.
            controller: The fleet's traffic controller.

        Raises:
            LayoutError: A vehicle is not live in this environment, or the controller is of another environment or
                not registered.
        """
        # The layout's own record of registered owners decides. The class of the controller only tells a built-in
        # ReservationController whose constructor set another environment (and registered with that layout) from a
        # controller that was never registered, which is told to register.
        for member in members:
            if getattr(member, "env", None) is not self.env or not self.env.entities.is_live(member):
                raise LayoutError("fleet member must be live in the same environment")
        if not controller.controls_occupancy:
            return
        if any(manager is controller for manager in self._resource_managers):
            if controller is not self._resource_owner:
                raise LayoutError("fleet must reuse the registered traffic controller in its environment")
        elif not any(item[0] is controller for item in self._custom_managers):
            reservation = _loaded("simulatte.intralogistics.reservation", "ReservationController")
            built_for = getattr(controller, "_env", None) if isinstance(controller, reservation) else None
            if built_for is not None and built_for is not self.env:
                # The constructor of a built-in controller sets the environment and registers it with that layout.
                raise LayoutError(
                    f"the traffic controller ({type(controller).__name__}) belongs to another environment: a fleet "
                    "takes a controller built with env= the fleet's own environment"
                )
            raise LayoutError(
                "custom traffic controller requires explicit resource owner and binder registration: before the "
                "layout is prepared, call layout.register_resource_owner(controller, owner=..., graph=layout.graph(), "
                "binder=name) and layout.on_bind(name, callback, reads=...)"
            )

    def _validate(self, coordinator: PreparationCoordinator) -> ResolvedValues:
        if (
            self._resource_managers
            or self._custom_managers
            or any(getattr(entity, "_pending_graph", None) is not None for entity in self.env.entities.live())
        ):
            self._graph_of(coordinator.network)
        names = {spec.name for spec in coordinator._binders}
        if any(binder not in names for _, _, binder in self._custom_managers):
            raise LayoutError("custom resource owner requires its registered on_bind hook")
        required = []
        metadata = {}
        facilities: dict[str, list[NodeRef | PortRef]] = {}
        components: dict[str, tuple[Any, Any, dict[str, list[NodeRef | PortRef]]]] = {}  # of the warehouse kinds
        for entity in self.env.entities.live():
            if entity.id not in coordinator.values.targets:
                continue
            node_id = None
            spec = registered(entity.kind)
            by_field: dict[str, list[NodeRef | PortRef]] = {}
            for field in () if spec is None else spec.nodes:
                refs = getattr(entity, "_pending_" + field, None)
                for ref in refs if isinstance(refs, tuple) else (() if refs is None else (refs,)):
                    coordinator._owner(ref)
                    required.append(ref.address)
                    by_field.setdefault(field, []).append(ref)
                    if entity.kind == "agv":
                        node_id = self._resolve_node(ref).id
                    elif entity.kind in _BOUND_KINDS:
                        facilities.setdefault(entity.id, []).append(ref)
            if entity.kind in KINDS_1_2:
                # a target of these kinds needs its node_ids (and an outline) at its creation: built below, once the
                # network has checked the nodes
                components[entity.id] = (entity, spec, by_field)
                continue
            # A vehicle's size comes from its type; the layout reads it without importing
            # the intralogistics package.
            size = getattr(getattr(entity, "agv_type", None), "size", None) if entity.kind == "agv" else None
            metadata[entity.id] = TargetMetadata(entity.kind, entity.id in self._placed, node_id=node_id, size=size)
        for definition in coordinator.network.definitions.nodes.values():
            metadata[definition.id] = TargetMetadata("node", definition.id in self._placed, definition.position)
        self._required_paths = coordinator.network.validate(
            required_nodes=required,
            required_paths=((a.address, b.address) for a, b in self._requirements),
            existing_entity_ids=(entity.id for entity in self.env.entities.live()),
        )
        # Registry names remain reserved after retirement. Preflight all names before
        # the first built-in NodeBinding publishes a creation event.
        for node in coordinator.network.graph.nodes:
            try:
                self.env.entities._check_name(node.id)
            except ValueError as error:
                raise LayoutError(str(error)) from error
        for index, result in enumerate(self._required_paths):
            coordinator.closure.bind(
                f"required-path:{index}",
                {
                    "source": result.source.to_dict(),
                    "target": result.target.to_dict(),
                    "path": [address.to_dict() for address in result.path],
                },
            )
        for key, refs in facilities.items():
            if key not in components:
                metadata[key] = replace(metadata[key], node_ids=self._bound_nodes(refs))
        graph = coordinator.network.graph
        geometry = NetworkGeometry.from_arcs(
            {node.id: Point(node.x, node.y) for node in graph.nodes},
            ((a.id, b.id) for a in graph.nodes for b in graph.neighbors(a)),
        )
        for key, (entity, spec, by_field) in components.items():
            node_ids = self._bound_nodes(facilities.get(key, ())) or None
            outline = None
            if node_ids is not None and spec is not None and spec.placement == "outlined":
                outline = spec.outline(
                    entity, {field: self._bound_nodes(refs) for field, refs in by_field.items()}, geometry
                )
            metadata[key] = TargetMetadata(entity.kind, key in self._placed, node_ids=node_ids, outline=outline)
        self._auto = auto_layout(
            metadata,
            snapshot_topology(self.env, tuple(self._flows)),
            coordinator.values,
            limits=self.limits,
            network=geometry,
        )
        return resolve_layers(
            coordinator.values.bundle.code_stages,
            coordinator.file_layer,
            self._auto.data,
            targets=self._targets(),
            final=True,
            auto_checked=True,
            code_checked=True,
        )

    def _finalize(self, coordinator: PreparationCoordinator) -> ResolvedLayout:
        assert self._auto is not None
        layer_codes = {"orphan-placement", "kind-mismatch", "non-placeable-target"}
        diagnostics = [
            *coordinator.values.diagnostics,
            *(item for item in coordinator.network.diagnostics if item.code not in layer_codes),
            *self._auto.diagnostics,
        ]
        diagnostics.extend(
            validate_file_eligibility(
                coordinator.values,
                coordinator.closure,
                explicitly_named=frozenset(
                    entity.id for entity in self.env.entities.live() if self.env.entities.is_named(entity.id)
                ),
                definitions={definition.id for definition in coordinator.network.definitions.nodes.values()},
                resolver=resolve_layers,
            )
        )
        assert self._auto is not None
        return finalize_layout(
            _PreparedLayout(
                coordinator.values,
                self._auto,
                coordinator.network,
                coordinator.closure,
                _freeze(coordinator.stage_records()),
                self._required_paths,
                sort_diagnostics(diagnostics, [stage for stage, _ in coordinator.values.bundle.code_stages]),
                frozenset(entity.id for entity in self.env.entities.live() if self.env.entities.is_named(entity.id)),
            )
        )
