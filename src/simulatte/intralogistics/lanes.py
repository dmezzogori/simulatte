"""Lanes: the rows of a staging area, each a zone of capacity 1 with hold-back over its nodes (design §5.6, W16, W37).

A row of a staging area is a chain: its start access node, its position nodes by column, its end access node. Each
access node joins the aisle of its side at a junction, a node outside the area. The network declares, for each row, a
zone of capacity 1 with hold-back whose node members are exactly the row's nodes, the access nodes included (W37):
the zone admits one vehicle, and hold-back puts it in the claim of the leg onto the junction, so a vehicle waiting for
the row stands before the junction and the row's way out stays free. :func:`resolve_lanes` checks that declaration.

Routers know nothing of rows (D3). A route of the fleet layer that starts or ends inside a row is composed by
:func:`lane_route` from the router's route outside the rows and the row's own path: a fixed head out of the row the
vehicle stands in, a fixed tail into the row of the position it goes to; no route crosses a row otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import pairwise
from typing import TYPE_CHECKING, Literal, cast

from simulatte.intralogistics.pallet import Holder
from simulatte.layout.errors import LayoutError

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from simulatte.environment import Environment
    from simulatte.intralogistics.graph import LayoutGraph, Node
    from simulatte.intralogistics.network import Zone
    from simulatte.intralogistics.routing import Route, Router, RouteRequest
    from simulatte.intralogistics.staging import StagingArea
    from simulatte.intralogistics.traffic import TrafficView

__all__ = ["Lane", "Side", "lane_route", "resolve_lanes"]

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


def live_lanes(env: Environment) -> dict[Node, Lane]:
    """The lane of each node of a lane (access nodes and positions) of a live holder of `env` (``Holder.lanes``); the
    fleet's executor reads it for its lane nodes and the reservation controller for the nodes it derives no corridor
    over (ruling R1)."""
    found: dict[Node, Lane] = {}
    for entity in env.entities.live():
        if isinstance(entity, Holder):
            for lane in cast("tuple[Lane, ...]", entity.lanes()):
                for node in lane.nodes:
                    found[node] = lane
    return found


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
    *,
    others: Mapping[Node, str] | None = None,
) -> tuple[Lane, ...]:
    """The lanes of `area`, row by row, from the canonical nodes of its rows and access nodes and the network's graph
    and zones; ``LayoutError`` naming the area, the row and the fault when a row is not a lane.

    A row is a lane when consecutive row nodes are joined by arcs in both directions; each access node has exactly two
    neighbours, ignoring direction, its row end and a junction that is not a node of the area; no row node (position or
    access node) is a node of `others` (a node belongs to one staging area); no position node is
    joined, in either direction, to a node of another row of the area or to a node of `others`; no junction is a node
    of `others`; and exactly one zone has a member on the row, of capacity 1, with hold-back, whose node members are
    exactly the row's nodes and whose node-pair members join consecutive row nodes. `others` maps the nodes of the
    rows of the environment's other staging areas to the rows they belong to (``"StagingArea 'B', row 0"``). So the
    lane nodes joined by arcs to a row's node are exactly that row's nodes, which ``lane_route`` relies on.
    """
    other_rows = {} if others is None else others
    area_nodes = {node for row in rows for node in row} | {node for pair in access for node in pair}
    row_of = {node: index for index, row in enumerate(rows) for node in row}
    row_of.update((node, index) for index, pair in enumerate(access) for node in pair)
    neighbours = _undirected(
        graph, [*(node for pair in access for node in pair), *(node for row in rows for node in row)]
    )
    lanes = []
    for index, (positions, (start, end)) in enumerate(zip(rows, access, strict=True)):
        where = f"StagingArea {area.name!r}, row {index}"
        nodes = (start, *positions, end)
        for node in nodes:
            if node in other_rows:
                raise LayoutError(
                    f"{where}: node {node.id} is a node of {other_rows[node]} too; a node belongs to one staging area"
                )
        for a, b in pairwise(nodes):
            missing = [f"{u.id} -> {v.id}" for u, v in ((a, b), (b, a)) if graph.arc_between(u, v) is None]
            if missing:
                raise LayoutError(
                    f"{where}: consecutive row nodes {a.id} and {b.id} must be joined by arcs in both directions; "
                    f"there is no arc {' and no arc '.join(missing)}"
                )
        junctions = []
        for node, row_end in ((start, nodes[1]), (end, nodes[-2])):
            beside = sorted(neighbours[node] - {row_end}, key=lambda other: other.id)
            if len(beside) != 1 or beside[0] in area_nodes:
                found = sorted(neighbours[node], key=lambda other: other.id)
                raise LayoutError(
                    f"{where}: access node {node.id} must have exactly two neighbours, ignoring direction: its row end "
                    f"{row_end.id} and a junction that is not a node of the area; it has {len(found)}: {_ids(found)}"
                )
            junction = beside[0]
            if junction in other_rows:
                raise LayoutError(
                    f"{where}: the junction {junction.id} of access node {node.id} is a node of "
                    f"{other_rows[junction]}; a junction is no node of a row"
                )
            junctions.append(junction)
        for position in positions:
            for neighbour in sorted(neighbours[position], key=lambda other: other.id):
                row = row_of.get(neighbour)
                # a node of its own row, or of no row
                if row == index or (row is None and neighbour not in other_rows):
                    continue
                owner = f"row {row} of the area" if row is not None else other_rows[neighbour]
                raise LayoutError(
                    f"{where}: position node {position.id} is joined to {neighbour.id}, a node of {owner}; the "
                    "nodes of a row are joined to no node of another row"
                )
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


# Routes into and out of rows (design §5.6, D3)


def lane_route(
    router: Router,
    view: TrafficView,
    request: RouteRequest,
    *,
    lane_nodes: frozenset[Node],
    head: tuple[Node, ...] = (),
    tail: tuple[Node, ...] = (),
) -> Route | None:
    """The route of `request` composed with the rows' paths, or None: every router call of the fleet layer goes
    through this function (D3).

    `lane_nodes` are the nodes of every lane. `head`, when given, is the in-row path from ``request.origin`` to an
    access node, which the route must start with (the vehicle leaves its row by the side it entered); `tail`, when
    given, the in-row path from an access node to ``request.destination``, which the route must end with. A route has
    the shape when it starts with `head`, ends with `tail` and has no other lane node.

    With no lane nodes the router is asked `request` once and its answer returned, whatever `head` and `tail`. Otherwise
    the answer is None, without a router call, for a head and a tail in one lane (the lane nodes joined by arcs to the
    head's access node reach the tail's access node: a row is left and entered again by its two ends, or by one end),
    for an origin that is a lane node and starts neither `head` nor `tail`, and for a destination that is a lane node
    without `tail` (a route goes into a row only to a position, by its approach). Else the router is asked `request`
    as it is and its answer kept when it has the shape (so a router's kept searches still serve it); else it is asked
    once more with ``avoid = request.avoid | (lane_nodes - head - tail)`` and that answer kept when it has the shape;
    else None.
    The route and its cost are the router's. ``ValueError`` for a head that does not start at the origin or a tail
    that does not end at the destination.
    """
    origin, destination = request.origin, request.destination
    if head and head[0] != origin:
        raise ValueError(f"lane_route: the head {_ids(head)} does not start at the origin {origin.id}")
    if tail and tail[-1] != destination:
        raise ValueError(f"lane_route: the tail {_ids(tail)} does not end at the destination {destination.id}")
    if not lane_nodes:
        return router.route(request, view)
    if head and tail and _one_lane(view.graph, lane_nodes, head[-1], tail[0]):
        return None
    if origin in lane_nodes and not head and not (tail and tail[0] == origin):
        return None
    if destination in lane_nodes and not tail:
        return None
    route = router.route(request, view)
    if route is not None and _shaped(route.nodes, lane_nodes, head, tail):
        return route
    avoid = request.avoid | (lane_nodes - set(head) - set(tail))
    route = router.route(replace(request, avoid=avoid), view)
    if route is not None and _shaped(route.nodes, lane_nodes, head, tail):
        return route
    return None


def _shaped(
    nodes: tuple[Node, ...], lane_nodes: frozenset[Node], head: tuple[Node, ...], tail: tuple[Node, ...]
) -> bool:
    """Whether `nodes` starts with `head`, ends with `tail` and has no other lane node."""
    first, last = len(head), len(nodes) - len(tail)
    if last < first or nodes[:first] != head or nodes[last:] != tail:
        return False
    return not any(node in lane_nodes for node in nodes[first:last])


def _row_junctions(graph: LayoutGraph, lane_nodes: frozenset[Node], access: Node) -> frozenset[Node]:
    """The two junctions of the row whose access node is `access` (:attr:`Lane.junctions`), from the graph and the
    lane nodes alone; empty when `access` is not a lane node.

    The row is the set of lane nodes joined by arcs to `access` (as in ``lane_route``, the walk stays in the row);
    its access nodes are its nodes with exactly one neighbour, ignoring direction, among the lane nodes (a position has
    its two row neighbours), and the junction of each is its one neighbour that is not a lane node. Exact because
    :func:`resolve_lanes` joins consecutive row nodes both ways, gives each access node exactly two neighbours, its
    row end and a junction that is no node of a row, and joins no position to a node of another row; a node that is
    not a lane node and is joined to a position is no junction."""
    if access not in lane_nodes:
        return frozenset()
    row = {access}
    stack = [access]
    while stack:
        node = stack.pop()
        for target, _ in graph.outgoing(node):
            if target in lane_nodes and target not in row:
                row.add(target)
                stack.append(target)
    neighbours = _undirected(graph, [node for node in graph.nodes if node in row])
    return frozenset(
        other
        for node, around in neighbours.items()
        if len(around & lane_nodes) == 1
        for other in around
        if other not in lane_nodes
    )


def _one_lane(graph: LayoutGraph, lane_nodes: frozenset[Node], start: Node, goal: Node) -> bool:
    """Whether the lane nodes joined by arcs to `start`, itself a lane node, reach `goal`: the two access nodes, or the
    one, of a row. The walk stays in the row of `start`: :func:`resolve_lanes` refuses a junction that is a node of a
    row and a position joined to a node of another row."""
    seen = {start}
    stack = [start]
    while stack:
        node = stack.pop()
        if node == goal:
            return True
        for target, _ in graph.outgoing(node):
            if target in lane_nodes and target not in seen:
                seen.add(target)
                stack.append(target)
    return False
