"""The stand: one position at one node, the generic place where a pallet is handed over."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.intralogistics.pallet import Holder, Position
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind

if TYPE_CHECKING:
    from simulatte.environment import Environment
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.layout.refs import NodeRef, PortRef


class Stand(Holder, Entity, kind="stand"):
    """One position served from one node.

    A stand has no source and no sink: its owner creates a pallet on it with ``create_pallet(stand.position, sku)``,
    which raises while the position is occupied or reserved. Its services take the base time of the vehicle only, its
    node is a service node, and every vehicle can reach it.

    Its recorded state maps the position id to the pallet, the SKU, the mission reserving it and the mission taking
    its pallet (``pallets``, ``skus``, ``reserved``, ``exits``) and holds ``capacity`` (1).

    Args:
        env: The environment, not yet activated.
        name: The id of the stand.
        node: The handle of the node the position is served from.
        label: Optional display label; defaults to the id.

    Raises:
        RuntimeError: The environment is already activated.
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

    def __init__(self, *, env: Environment, name: str, node: NodeRef | PortRef, label: str | None = None) -> None:
        if env.activated:
            raise RuntimeError("Stand: a stand is built before activation")
        self.env = env
        self.name = name
        self._node, self._pending_node = node_input(env, node, component="Stand", parameter="node")
        env.entities.attach(self, name=name, label=label)
        self.positions = (Position(self, 0, lambda: self.node),)

    @property
    def node(self) -> Node:
        """The service node of the position, a canonical node of the layout's network; read-only."""
        if self._pending_node is not None:
            pending(self, "node")
        assert self._node is not None
        return self._node

    @node.setter
    def node(self, value: Node) -> None:
        readonly("node")

    @property
    def position(self) -> Position:
        """The one position, ``<id>/0``."""
        return self.positions[0]

    @property
    def pallet(self) -> Pallet | None:
        """The pallet at the position, or None."""
        return self.positions[0].pallet

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the pallet, SKU and reserving missions of the position when it has them.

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
        return {
            "pallets": pallets,
            "skus": skus,
            "reserved": reserved,
            "exits": exits,
            "capacity": 1,
            "label": self.label,
        }

    def __repr__(self) -> str:
        node = "unbound" if self._node is None else repr(self._node.id)  # unbound until the layout is prepared
        return f"Stand(name={self.name!r}, node={node})"


register_kind(ComponentKind("stand", nodes=("node",), placement="beside"))
