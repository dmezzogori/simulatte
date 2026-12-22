"""Constructor preflight, the base of the components on one node and the ordered installation of graph consumers."""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, NoReturn

from .errors import LayoutError, LayoutNotReady
from .kinds import PLACEMENTS
from .lifecycle import PreparationState
from .refs import GraphRef, NodeRef, PortRef
from .types import Point

if TYPE_CHECKING:
    from simulatte.environment import Environment
    from simulatte.intralogistics.graph import LayoutGraph, Node
    from .auto import NetworkGeometry
    from .layout import Layout


def reject_node(value: Any, *, component: str, parameter: str) -> None:
    """Raise `LayoutError` naming the fix when `value` is a concrete `Node` given for `parameter`."""
    from simulatte.intralogistics.graph import Node

    if isinstance(value, Node):
        raise LayoutError(
            f"{component}({parameter}=...) takes layout.node(id) or layout.port(...) handles, not Node objects",
            code="foreign-handle",
        )


def node_input(
    env: Environment, value: Any, *, component: str, parameter: str, optional: bool = False
) -> tuple[Node | None, NodeRef | PortRef | None]:
    """The node of a component's `parameter`: a handle of the environment's layout, resolved at once when the layout
    is finalized, else kept as pending. A concrete `Node` raises `LayoutError` naming the fix; a handle of
    another layout raises too. ``None`` is accepted when `optional`."""
    if value is None and optional:
        return None, None
    reject_node(value, component=component, parameter=parameter)
    layout = env.layout
    layout._accept_reference(value, (NodeRef, PortRef))
    if layout._coordinator.state is PreparationState.FINALIZED:
        return layout._resolve_late_node(value), None
    return None, value


def graph_input(env: Environment, value: Any, *, component: str) -> tuple[LayoutGraph | None, GraphRef | None]:
    """The graph of a component: ``layout.graph()`` of the environment's layout, resolved at once when the layout is
    finalized, else kept as pending. A concrete `LayoutGraph` raises `LayoutError` naming the fix."""
    from simulatte.intralogistics.graph import LayoutGraph

    if isinstance(value, LayoutGraph):
        raise LayoutError(
            f"{component}(graph=...) takes layout.graph(); declare the graph with "
            "env.layout.set_network(Explicit(graph))",
            code="foreign-handle",
        )
    layout = env.layout
    layout._accept_reference(value, (GraphRef,))
    if layout._coordinator.state is PreparationState.FINALIZED:
        return layout._graph_of(layout._coordinator.network), None
    return None, value


def pending(component: Any, field: str, use: str = "reading") -> NoReturn:
    """Raise `LayoutNotReady`: `field` of `component` holds handles that preparation has not bound yet."""
    env = getattr(component, "env", None) or component._env
    raise LayoutNotReady(
        f"{type(component).__name__}.{field} is unresolved while {env._layout._coordinator.state.value}: it is bound "
        f"when the layout is prepared; call env.layout.prepare() or env.activate() before {use} it",
        code="lifecycle-error",
        target=getattr(component, "id", None),
        path=("bindings", field),
    )


def readonly(field: str) -> NoReturn:
    raise LayoutError(
        f"{field} is read-only: it is bound from the layout's handles", code="lifecycle-error", path=("bindings", field)
    )


class OnNode:
    """The base of the components bound to one node: the `node` they read. Their constructor sets ``_node`` and
    ``_pending_node`` from :func:`node_input`, and their :class:`ComponentKind` names the field ``node``."""

    _node: Node | None
    _pending_node: NodeRef | PortRef | None

    @property
    def node(self) -> Node:
        """The component's node, a canonical node of the layout's network; read-only. Reading it raises
        ``LayoutNotReady`` until the layout is prepared."""
        if self._node is None:
            pending(self, "node")
        return self._node

    @node.setter
    def node(self, value: Node) -> None:
        readonly("node")


Placement = Literal["beside", "centred", "outlined"]
Outline = tuple[Point, Point, Point, Point]


@dataclass(frozen=True)
class ComponentKind:
    """How the layout binds the components of one entity kind, registered by the module that defines the kind.

    `nodes` names the fields bound from node handles, in order: the handles of a field are held in ``_pending_<f>``
    and the node (or the tuple of nodes, when the field holds a tuple of handles) is set on ``_<f>``. `graph` names a
    component holding ``_pending_graph``, bound to the network's graph after the traffic controllers. `placement` is
    the automatic placement of a facility at its first node and must agree with `simulatte.layout.kinds.PLACEMENTS`;
    `relocate` binds the single field ``node`` through the ``current_node`` setter, which emits ``agv.placed``.
    `outline` computes the four corners of an outlined facility from the entity, the ids of the nodes bound to each
    node field and the network; it is required exactly when `placement` is ``"outlined"``.
    """

    kind: str
    nodes: tuple[str, ...] = ()
    graph: bool = False
    placement: Placement | None = None
    relocate: bool = False
    outline: Callable[[Any, Mapping[str, tuple[str, ...]], NetworkGeometry], Outline] | None = None


_KINDS: dict[str, ComponentKind] = {}


def register_kind(spec: ComponentKind) -> None:
    """Register how `spec.kind` is bound. An equal spec again is a no-op; a different one raises `ValueError`."""
    kind = spec.kind
    if (spec.placement == "outlined") != (spec.outline is not None):
        raise ValueError(f"component kind {kind!r}: an outline is required exactly when the placement is 'outlined'")
    if spec.relocate and spec.nodes != ("node",):
        raise ValueError(f"component kind {kind!r}: a relocated component binds the single field 'node'")
    if PLACEMENTS.get(kind) != spec.placement:
        raise ValueError(
            f"component kind {kind!r}: placement {spec.placement!r} disagrees with layout.kinds.PLACEMENTS "
            f"({PLACEMENTS.get(kind)!r})"
        )
    existing = _KINDS.get(kind)
    if existing is not None and existing != spec:
        raise ValueError(f"component kind {kind!r} is already registered with different fields")
    _KINDS[kind] = spec


def registered(kind: str) -> ComponentKind | None:
    """The registration of `kind`, or None while no module has registered it."""
    return _KINDS.get(kind)


def _bind_fields(layout: Layout, entity: Any, spec: ComponentKind) -> None:
    for field in spec.nodes:
        refs = getattr(entity, "_pending_" + field)
        if refs is None:
            continue
        if isinstance(refs, tuple):
            value: Any = tuple(layout._bind_node(ref, entity.id, f"{field}/{i}") for i, ref in enumerate(refs))
        else:
            value = layout._bind_node(refs, entity.id, field)
        setattr(entity, "_pending_" + field, None)
        if spec.relocate:
            entity.current_node = value
        else:
            setattr(entity, "_" + field, value)


def _loaded(module: str, name: str) -> tuple[Any, ...]:
    """The class `name` of `module` if that module is imported, else no class.

    An instance exists only once the module of its class was imported, so a model without such components needs
    neither the module nor the check: a layout without a network imports no fleet, traffic or AGV module.
    """
    cls = getattr(sys.modules.get(module), name, None)
    return () if cls is None else (cls,)


def bind_components(layout: Layout) -> None:
    """Nodes, endpoints in attachment order, the traffic controller's resources, then fleet graphs."""
    network = layout._coordinator.network
    env = layout.env
    for node in sorted(network.graph.nodes, key=lambda node: node.id):
        layout._binding_node = node
        try:
            env.entities.bind_node(node)
        finally:
            layout._binding_node = None
    for entity in env.entities.live():
        spec = _KINDS.get(entity.kind)
        if spec is not None:
            _bind_fields(layout, entity, spec)
    for controller in layout._resource_managers:
        controller._install_layout_graph(network)
        layout._coordinator.closure.bind(
            "traffic:resources", {"graph": "network", "fallback_capacity": controller._node_capacity}
        )
    for entity in env.entities.live():
        spec = _KINDS.get(entity.kind)
        if spec is not None and spec.graph:
            setattr(entity, "_graph", network.graph)
            setattr(entity, "_pending_graph", None)
            layout._coordinator.closure.bind(f"{entity.id}:graph", {"graph": "network"})
