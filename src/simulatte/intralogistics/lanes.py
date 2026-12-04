"""Lanes: the rows of a staging area, each a zone of capacity 1 with hold-back over its nodes (design §5.6, W16, W37).

A row of a staging area is a chain: its start access node, its position nodes by column, its end access node. Each
access node joins the aisle of its side at a junction, a node outside the area. The network declares, for each row, a
zone of capacity 1 with hold-back whose node members are exactly the row's nodes, the access nodes included (W37):
the zone admits one vehicle, and hold-back puts it in the claim of the leg onto the junction, so a vehicle waiting for
the row stands before the junction and the row's way out stays free. :func:`resolve_lanes` checks that declaration.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING, Literal

from simulatte.layout.errors import LayoutError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from simulatte.intralogistics.graph import LayoutGraph, Node
    from simulatte.intralogistics.network import Zone
    from simulatte.intralogistics.staging import StagingArea

__all__ = ["Lane", "Side", "resolve_lanes"]

Side = Literal["start", "end"]
"""An end of a row: ``"start"`` at column 0, ``"end"`` at the last column."""

SIDES: tuple[Side, ...] = ("start", "end")


@dataclass(frozen=True, eq=False)
class Lane:
    """One row of a staging area as the network holds it: its nodes, its two junctions and its zone."""

    area: StagingArea
    row: int
    nodes: tuple[Node, ...]
    """The start access node, the positions' nodes by column, the end access node."""
    junctions: tuple[Node, Node]
    """The other neighbour of the start access node, and of the end access node; neither is a node of the area."""
    zone: Zone
    """The declared lane zone, as the network resolved it."""

    def access(self, side: Side) -> Node:
        """The access node of `side`."""
        if side == "start":
            return self.nodes[0]
        if side == "end":
            return self.nodes[-1]
        raise ValueError(f"{self!r}: side must be 'start' or 'end', got {side!r}")

    def path(self, node: Node, side: Side) -> tuple[Node, ...]:
        """The nodes from the access node of `side` up to `node`, both included; ``ValueError`` for a node that is
        not a node of the row."""
        if node not in self.nodes:
            raise ValueError(f"{self!r}: node {getattr(node, 'id', node)!r} is not a node of the row")
        index = self.nodes.index(node)
        if side == "start":
            return self.nodes[: index + 1]
        if side == "end":
            return self.nodes[index:][::-1]
        raise ValueError(f"{self!r}: side must be 'start' or 'end', got {side!r}")

    def __repr__(self) -> str:
        return f"Lane(area={self.area.name!r}, row={self.row})"


def _ids(nodes: Sequence[Node]) -> str:
    return ", ".join(node.id for node in nodes)


def _undirected(graph: LayoutGraph, nodes: Sequence[Node]) -> dict[Node, set[Node]]:
    """The neighbours of each of `nodes`, ignoring the direction of the arcs."""
    found: dict[Node, set[Node]] = {node: set() for node in nodes}
    for source in graph.nodes:
        for target, _ in graph.outgoing(source):
            if source in found:
                found[source].add(target)
            if target in found:
                found[target].add(source)
    return found


def resolve_lanes(
    area: StagingArea,
    rows: Sequence[Sequence[Node]],
    access: Sequence[tuple[Node, Node]],
    graph: LayoutGraph,
    zones: Sequence[Zone],
) -> tuple[Lane, ...]:
    """The lanes of `area`, row by row, from the canonical nodes of its rows and access nodes and the network's graph
    and zones; ``LayoutError`` naming the area, the row and the fault when a row is not a lane.

    A row is a lane when consecutive row nodes are joined by arcs in both directions; each access node has exactly two
    neighbours, ignoring direction, its row end and a junction that is not a node of the area; and exactly one zone has
    a member on the row, of capacity 1, with hold-back, whose node members are exactly the row's nodes and whose
    node-pair members join consecutive row nodes.
    """
    area_nodes = {node for row in rows for node in row} | {node for pair in access for node in pair}
    neighbours = _undirected(graph, [node for pair in access for node in pair])
    lanes = []
    for index, (positions, (start, end)) in enumerate(zip(rows, access, strict=True)):
        where = f"StagingArea {area.name!r}, row {index}"
        nodes = (start, *positions, end)
        for a, b in pairwise(nodes):
            missing = [f"{u.id} -> {v.id}" for u, v in ((a, b), (b, a)) if graph.arc_between(u, v) is None]
            if missing:
                raise LayoutError(
                    f"{where}: consecutive row nodes {a.id} and {b.id} must be joined by arcs in both directions; "
                    f"there is no arc {' and no arc '.join(missing)}"
                )
        junctions = []
        for node, row_end in ((start, nodes[1]), (end, nodes[-2])):
            others = sorted(neighbours[node] - {row_end}, key=lambda other: other.id)
            if len(others) != 1 or others[0] in area_nodes:
                found = sorted(neighbours[node], key=lambda other: other.id)
                raise LayoutError(
                    f"{where}: access node {node.id} must have exactly two neighbours, ignoring direction: its row end "
                    f"{row_end.id} and a junction that is not a node of the area; it has {len(found)}: {_ids(found)}"
                )
            junctions.append(others[0])
        lanes.append(Lane(area, index, nodes, (junctions[0], junctions[1]), _zone(where, nodes, zones)))
    return tuple(lanes)


def _zone(where: str, nodes: tuple[Node, ...], zones: Sequence[Zone]) -> Zone:
    """The one zone that covers the row of `nodes`, checked against the lane rule."""
    row = set(nodes)
    consecutive = {frozenset(pair) for pair in pairwise(nodes)}

    def touches(zone: Zone) -> bool:
        return any(
            (member[0] in row or member[1] in row) if isinstance(member, tuple) else member in row
            for member in zone.members
        )

    rule = "a lane zone has capacity 1, hold_back and the row's positions and both access nodes as its nodes (W37)"
    covering = [zone for zone in zones if touches(zone)]
    if not covering:
        raise LayoutError(f"{where}: no zone covers the row's nodes {_ids(nodes)}; {rule}")
    if len(covering) > 1:
        names = ", ".join(repr(zone.id) for zone in covering)
        raise LayoutError(f"{where}: {len(covering)} zones cover the row ({names}); exactly one may; {rule}")
    zone = covering[0]
    if zone.capacity != 1:
        raise LayoutError(f"{where}: zone {zone.id!r} has capacity {zone.capacity}; {rule}")
    if not zone.hold_back:
        raise LayoutError(f"{where}: zone {zone.id!r} has no hold_back; {rule}")
    members = {member for member in zone.members if not isinstance(member, tuple)}
    missing = [node for node in nodes if node not in members]
    if missing:
        raise LayoutError(f"{where}: zone {zone.id!r} leaves out the row's nodes {_ids(missing)}; {rule}")
    extra = [member.id for member in zone.members if not isinstance(member, tuple) and member not in row]
    extra += [
        f"({member[0].id}, {member[1].id})"
        for member in zone.members
        if isinstance(member, tuple) and frozenset(member) not in consecutive
    ]
    if extra:
        raise LayoutError(f"{where}: zone {zone.id!r} has members outside the row: {', '.join(extra)}; {rule}")
    return zone
