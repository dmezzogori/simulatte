"""Owner-scoped logical handles; none are runtime graph objects."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .errors import LayoutNotReady


class _PhysicalAttributeError(LayoutNotReady, AttributeError):
    """Reading what a `Node` or a `LayoutGraph` has from a handle.

    It is a `LayoutNotReady` for a caller that reads the attribute and an `AttributeError` for one that probes it:
    ``hasattr(handle, "id")`` is False and ``getattr(handle, "id", default)`` is the default, as for any name a handle
    has not, while a direct read raises with the message below.
    """


@dataclass(frozen=True, init=False)
class Address:
    """The logical address of an element of a layout: a node, an edge, a port or a value.

    An address is a mapping with a ``kind`` and the fields of that kind, for example
    ``Address({"kind": "explicit", "id": "A"})``, ``Address({"kind": "lattice", "i": 2, "j": 0})`` or
    ``Address({"kind": "lane_vertex", "lane": "aisle", "vertex": "west"})``. Two addresses with the same data are
    equal. Pass one to :meth:`Layout.node_at` or to a :class:`NetworkOverride`.

    Args:
        data: The address's data.

    Raises:
        LayoutError: The data is not a valid address.
    """

    _json: str

    def __init__(self, data: Mapping[str, Any]) -> None:
        from .schema import validate_definition

        copied = validate_definition(dict(data), "address")

        def canonicalize(value: Any) -> None:
            if isinstance(value, dict):
                for child in value.values():
                    canonicalize(child)
                if value.get("kind") == "lattice":
                    value["i"], value["j"] = int(value["i"]), int(value["j"])
                if value.get("kind") in ("block_node", "block_edge"):
                    value["index"] = int(value["index"])
                if value.get("kind") == "intersection":
                    value["incidents"].sort(
                        key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                    )
            elif isinstance(value, list):
                for child in value:
                    canonicalize(child)

        canonicalize(copied)
        object.__setattr__(self, "_json", json.dumps(copied, sort_keys=True, separators=(",", ":"), ensure_ascii=False))

    def to_dict(self) -> dict[str, Any]:
        """Return the address's data.

        Returns:
            A new dict, with the fields in canonical form.
        """
        return json.loads(self._json)

    @property
    def encoded_id(self) -> str:
        """A string id made from the address and unique to it."""
        return "layout:" + self._json.encode("utf-8").hex()


@dataclass(frozen=True, eq=False)
class _Ref:
    owner: object
    address: Address

    def __eq__(self, other: object) -> bool:
        return (
            type(self) is type(other)
            and isinstance(other, _Ref)
            and self.owner is other.owner
            and self.address == other.address
        )

    def __hash__(self) -> int:
        return hash((type(self), id(self.owner), self.address))

    def to_dict(self) -> dict[str, Any]:
        """Wire address only: owner identity is process-local."""
        return self.address.to_dict()

    def __getattr__(self, name: str) -> Any:
        if name in _PHYSICAL:
            raise _PhysicalAttributeError(
                f"{type(self).__name__} is a layout handle for constructing components, not the resolved graph or "
                f"node, and has no {name}: read the resolved objects from fleet.graph, or from "
                "env.layout.prepare().network (its graph, and network.node(env.layout.node(id).address) for a node)",
                code="lifecycle-error",
            )
        raise AttributeError(name)


_PHYSICAL = frozenset(
    (
        "id",
        "x",
        "y",
        "z",
        "nodes",
        "neighbors",
        "arc_between",
        "distance",
        "length",
        "path_length",
        "path_distance",
        "shortest_path",
        "subdivide",
    )
)
"""What a `Node` or a `LayoutGraph` has and a handle does not: reading it from a handle raises `LayoutNotReady` (also an
`AttributeError`, so that a probe with `hasattr` or `getattr` and a default finds nothing)."""


@dataclass(frozen=True, eq=False, init=False)
class NodeRef(_Ref):
    """A handle of a node of a layout's network, which a component's node argument takes.

    Get one from :meth:`Layout.node` or :meth:`Layout.node_at`; it resolves to the node at preparation. It has no
    coordinates: read the resolved node from the component after preparation.

    Attributes:
        owner: The layout the handle belongs to.
        address: The node's address.
    """

    def __init__(self, owner: object, address: Address) -> None:
        from .schema import validate_definition

        validate_definition(address.to_dict(), "nodeAddress")
        super().__init__(owner, address)


@dataclass(frozen=True, eq=False, init=False)
class ValueRef(_Ref):
    """A handle that names a layout value, which a stage or a hook reads. Get one from :meth:`Layout.ref`.

    Attributes:
        owner: The layout the handle belongs to.
        address: The value's address.
    """

    def __init__(self, owner: object, path: tuple[str, ...]) -> None:
        super().__init__(owner, Address({"kind": "value", "path": list(path)}))

    @property
    def path(self) -> tuple[str, ...]:
        """The keys of the value, as in a layout file."""
        return tuple(self.address.to_dict()["path"])


@dataclass(frozen=True, eq=False, init=False)
class PortRef(_Ref):
    """A handle of a named port of a placed entity, which resolves to the port's node at preparation.

    Get one from :meth:`Layout.port`; a component's node argument takes it.

    Attributes:
        owner: The layout the handle belongs to.
        address: The port's address.
    """

    def __init__(self, owner: object, entity: str, port: str) -> None:
        super().__init__(owner, Address({"kind": "port", "entity": entity, "port": port}))


@dataclass(frozen=True, eq=False, init=False)
class GraphRef(_Ref):
    """A handle of a layout's network graph, which ``Fleet(graph=)`` and ``ReservationController(graph=)`` take.

    Get one from :meth:`Layout.graph`; it resolves to the graph at preparation.

    Attributes:
        owner: The layout the handle belongs to.
        address: The graph's address.
    """

    def __init__(self, owner: object) -> None:
        super().__init__(owner, Address({"kind": "graph"}))
