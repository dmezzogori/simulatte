"""The plant's network, generated from its geometry.

``plant_network(geometry, config)`` builds the one network of a plant by one procedure for both orientations, any
number of cross aisles, docks and areas, and both directions of centring: it collects the axis-aligned
connections between named nodes (backbones, lines, aisles, rows, docks, parking and station paths), splits every
connection at every node that lies on it, and adds each
piece once, as two opposite arcs of its Euclidean length (a segment shared by two connections is one connection). Every
coordinate is the float of the geometry's exact fraction, and every length the float of an exact difference, never a sum
of floats.

Node ids are fixed; the parts of an id are separated by ``:``, which the entity registry accepts:

- line ``i``: ``L<i>`` (from 1);
- backbone of interface ``f`` in ``A``, ``B``, ``C``: ``<f>:<j>``, ``j`` from 0 at y = 0 upwards; its base ends
  ``<f>:base-`` and ``<f>:base+``; the parking path node ``<f>:park`` and the parking node ``P<f>``; the station path
  node ``<f>:charge`` and the station node ``S<f>``;
- service aisle ``k``: its verticals ``W<k>:<v>`` (``v`` from 0 along the aisle); longitudinal, its accesses
  ``W<k>:in`` (left edge) and ``W<k>:out`` (right edge);
- an internal cross aisle ``m`` (from the left longitudinal, from the bottom transverse) crossing aisle ``k``:
  ``X<m>:<k>``;
- transverse, horizontal aisle ``h`` (0 the lower end aisle, then the internal cross aisles, then the upper end aisle):
  its crossing with an end aisle ``H<h>:<k>`` (a crossing with an internal cross aisle is ``X<m>:<k>``, ``m = h - 1``),
  its accesses ``H<h>:in`` and ``H<h>:out``;
- staging area ``(g, a)``: position (r, c) ``SA<g>.<a>:<r>.<c>``, row accesses ``SA<g>.<a>:<r>.in`` (left) and
  ``SA<g>.<a>:<r>.out`` (right), ``r`` (rows) and ``c`` (columns) from 1; dock ``g``: ``D<g>``;
- the lane zone of a row: ``lane:SA<g>.<a>:<r>``;
- the zone of service aisle ``k``: ``aisle:W<k>``.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal, cast

from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.plant.config import BACKBONE_CAPACITY, PlantConfig
from simulatte.layout import Explicit

if TYPE_CHECKING:
    from collections.abc import Mapping

    from simulatte.intralogistics.plant.geometry import PlantGeometry, Point2

__all__ = ["AISLE_ZONE_PREFIX", "NodeRole", "PlantNetwork", "plant_network"]

AISLE_ZONE_PREFIX = "aisle:"
"""The prefix of the ids of the aisle zones."""

NodeRole = Literal[
    "line",
    "backbone",
    "base",
    "parking_path",
    "parking",
    "station_path",
    "station",
    "slot",
    "warehouse_access",
    "cross",
    "row_access",
    "position",
    "dock",
]
"""What a node of the plant's network is."""

_SERVICE_ROLES: frozenset[NodeRole] = frozenset({"line", "slot", "position", "row_access", "dock", "station"})
"""The roles whose nodes are service nodes; the junctions of the rows and the nodes of the aisle zones
(in a longitudinal warehouse the accesses ``W<k>:in`` and ``W<k>:out`` with them) are added to them."""

_INTERFACES = ("A", "B", "C")


@dataclass(frozen=True)
class PlantNetwork:
    """The network of a plant.

    ``graph`` holds two opposite arcs per connection, of Euclidean length, passing along the internal cross aisles,
    along the end aisles of a transverse warehouse and, with two-lane backbones, between consecutive backbone
    nodes.
    ``capacities`` maps every node id to its capacity, ``zones`` the lane zones of the rows and then the aisle zones,
    one per service aisle, by id in the form ``Explicit`` takes, ``roles`` every node id to its role, and
    ``service_nodes`` holds the ids of the service nodes, on which no idle vehicle may rest: the lines, the nodes of the
    aisle zones (the rack service
    nodes and, in a longitudinal warehouse, each aisle's two accesses), the staging positions, the row access
    nodes and their junctions, the docks and the stations.
    """

    graph: LayoutGraph
    capacities: Mapping[str, int]
    zones: Mapping[str, Mapping[str, Any]]
    roles: Mapping[str, NodeRole]
    service_nodes: frozenset[str]

    @property
    def aisle_zones(self) -> tuple[str, ...]:
        """The ids of the aisle zones, in declaration order."""
        return tuple(zone_id for zone_id in self.zones if zone_id.startswith(AISLE_ZONE_PREFIX))

    def aisle_nodes(self) -> frozenset[str]:
        """The ids of the member nodes of the aisle zones: the builder derives no corridor over them."""
        return frozenset(
            member
            for zone_id in self.aisle_zones
            for member in self.zones[zone_id]["members"]
            if isinstance(member, str)
        )

    def explicit(self) -> Explicit:
        """The network as a layout declaration: ``Explicit(graph, capacities=capacities, zones=zones)``."""
        zones = {zone_id: dict(zone) for zone_id, zone in self.zones.items()}
        return Explicit(self.graph, capacities=dict(self.capacities), zones=zones)


@dataclass(frozen=True)
class _Connection:
    """A straight connection between two named nodes, before it is split at the nodes on it; ``passing`` for the arcs
    of its pieces."""

    a: str
    b: str
    passing: bool


class _Builder:
    """The nodes and connections of a network being generated: each node once, by id and by point."""

    def __init__(self) -> None:
        self.points: dict[str, Point2] = {}
        self.roles: dict[str, NodeRole] = {}
        self.at: dict[Point2, str] = {}
        self.connections: list[_Connection] = []

    def node(self, node_id: str, point: Point2, role: NodeRole) -> str:
        """Add the node `node_id` at `point` with `role`, or find it when it exists with both; ``AssertionError`` naming
        it when the id or the point is already another node's, or the node has another role."""
        known = self.points.get(node_id)
        if known is not None:
            assert known == point and self.roles[node_id] == role, (
                f"node {node_id}: generated as {role} at {point} and as {self.roles[node_id]} at {known}"
            )
            return node_id
        other = self.at.get(point)
        assert other is None, (
            f"node {node_id} ({role}) and node {other} ({self.roles[other]}) are generated at one point {point}"
        )
        self.points[node_id] = point
        self.roles[node_id] = role
        self.at[point] = node_id
        return node_id

    def connect(self, a: str, b: str, *, passing: bool = False) -> None:
        """A connection from node `a` to node `b`; both are axis-aligned and distinct, since vehicles move
        orthogonally."""
        (ax, ay), (bx, by) = self.points[a], self.points[b]
        assert (ax == bx) != (ay == by), f"connection {a} - {b} is not a straight horizontal or vertical segment"
        self.connections.append(_Connection(a, b, passing))

    def pieces(self) -> dict[tuple[str, str], bool]:
        """Every connection split at every node on it, each piece once as ``(a, b)`` in the order found, with its
        passing; ``AssertionError`` naming the piece when two connections share it with different passing."""
        rows: dict[Fraction, list[tuple[Fraction, str]]] = defaultdict(list)
        columns: dict[Fraction, list[tuple[Fraction, str]]] = defaultdict(list)
        for node_id, (x, y) in self.points.items():
            rows[y].append((x, node_id))
            columns[x].append((y, node_id))
        found: dict[tuple[str, str], bool] = {}
        seen: dict[frozenset[str], tuple[tuple[str, str], bool]] = {}
        for connection in self.connections:
            (ax, ay), (bx, by) = self.points[connection.a], self.points[connection.b]
            first, last, line = (ax, bx, rows[ay]) if ay == by else (ay, by, columns[ax])
            low, high = min(first, last), max(first, last)
            ids = [node_id for _, node_id in sorted(item for item in line if low <= item[0] <= high)]
            if first > last:
                ids.reverse()
            for u, v in zip(ids, ids[1:], strict=False):
                key = frozenset((u, v))
                known = seen.get(key)
                if known is not None:
                    assert known[1] == connection.passing, f"piece {u} - {v}: passing and not passing"
                    continue
                seen[key] = ((u, v), connection.passing)
                found[(u, v)] = connection.passing
        return found


def plant_network(geometry: PlantGeometry, config: PlantConfig, *, backbone_lanes: Literal[1, 2] = 2) -> PlantNetwork:
    """Generate the network of a plant from its geometry.

    The connections:

    - Backbones: each interface ``f`` has a vertical backbone at ``x_f`` from y = 0 to the highest height connected to
      it,
      with a node at y = 0 and at every height where something connects and no other; at y = 0 the base segment from
      ``(x_f - 1, 0)`` through ``(x_f, 0)`` to ``(x_f + 1, 0)``.
    - Interfaces: interface A joins each line and each warehouse access at the left edge, B each access at the right
      edge and
      each row's left access node, C each row's right access node and each dock, each by a horizontal connection at
      its own height.
    - Warehouse: longitudinal, each service aisle is a chain from its left access to its right one through its verticals
      and
      its crossings with the cross aisles, and each cross aisle a vertical chain between its crossings with the service
      aisles; transverse, each service aisle is a vertical chain from the centre of the lower end aisle to that of the
      upper one through its verticals and its crossings, and each end aisle and internal cross aisle a horizontal chain
      from its access at the left edge to its access at the right edge through its crossings. The warehouse's
      orientation is the configuration's ``warehouse_layout``.
    - Staging rows: each staging row is the chain of its left access node, its 11 positions and its right access node;
      its lane
      zone has capacity 1, hold-back and as members those 13 nodes and the 12 pairs of consecutive ones.
    - Aisle zones: each service aisle ``k`` is one zone ``aisle:W<k>`` of capacity 1 with hold-back whose members are
      the nodes of its chain that are not crossings with a cross or end aisle (longitudinal, with its two warehouse
      accesses) and the pairs of consecutive ones inside each block, the stretch between two crossings; the
      crossings, and the connections that join a block to them or to a backbone, are not members, so that a vehicle
      that finds the aisle held waits on the crossing or the backbone. The builder passes their nodes to the
      reservation controller's ``no_corridor``: no corridor is derived over them.
    - Parking and stations: below each backbone, the parking path ``(x_f, -2)``, ``(x_f - 1, -2)``, ``(x_f - 1, 0)`` and
      the station
      path ``(x_f, -5)``, ``(x_f + 1, -5)``, ``(x_f + 1, 0)``, with no arc between the two.

    Capacities: ``node_capacity`` for every node, except the parking node of interface ``f``
    (``parking_capacity[f]``, which ``with_defaults`` fills with ``N_f`` when absent), its station node (``N_f``), the
    nodes on an internal cross aisle and, in a transverse warehouse, on an end aisle (``cross_aisle_capacity``; in a
    transverse warehouse the two accesses of an end or internal cross aisle are the ends of its chain and count), and,
    with ``backbone_lanes`` 2, every backbone node from y = 0 to the top (``BACKBONE_CAPACITY``). The arcs along an
    internal cross aisle or an end aisle pass, and with two lanes those between consecutive backbone nodes.

    Args:
        geometry: The plant's geometry, from ``plant_geometry(config)``.
        config: The plant's configuration.
        backbone_lanes: 2, the plant's network: backbone nodes admit two vehicles and their arcs pass. 1 gives
            single-lane backbones, for comparison; ``build_plant`` never uses it.

    Returns:
        The network: its graph, capacities, zones, node roles and service nodes.

    Raises:
        ValueError: `backbone_lanes` is neither 1 nor 2.
    """
    # An AssertionError names a generated node two of whose roles conflict (one id or one point for two nodes):
    # a defect of this generator, not of the configuration.
    if backbone_lanes not in (1, 2):
        raise ValueError(f"backbone_lanes must be 1 or 2, got {backbone_lanes!r}")
    c = config.with_defaults()
    longitudinal = c.get("warehouse.warehouse_layout") == "longitudinal"
    node_capacity = cast("int", c.get("network.node_capacity"))
    cross_capacity = cast("int", c.get("network.cross_aisle_capacity"))
    vehicles = {f: cast("int", c.get(f"fleets.N_{f}")) for f in _INTERFACES}
    parking = {f: cast("int", c.get(f"network.parking_capacity.{f}")) for f in _INTERFACES}

    build = _Builder()
    on_cross: set[str] = set()  # the nodes on an internal cross aisle, or on an end aisle
    along: dict[int, list[tuple[Fraction, str]]] = defaultdict(list)  # each service aisle's chain, by coordinate
    zero = Fraction(0)

    # The lines; they join backbone A at their height.
    lines = [build.node(f"L{i}", point, "line") for i, point in enumerate(geometry.lines, start=1)]

    # The warehouse. `left` and `right` are its accesses at the two edges, joined to backbones A and B.
    left: list[str] = []
    right: list[str] = []
    w = geometry.warehouse
    if longitudinal:
        for aisle in geometry.aisles:
            k, y = aisle.index, aisle.axis
            left.append(build.node(f"W{k}:in", aisle.ends[0], "warehouse_access"))
            right.append(build.node(f"W{k}:out", aisle.ends[1], "warehouse_access"))
            along[k] += [(aisle.ends[0][0], left[-1]), (aisle.ends[1][0], right[-1])]
            for v, x in enumerate(aisle.verticals):
                along[k].append((x, build.node(f"W{k}:{v}", (x, y), "slot")))
            for m, x in enumerate(geometry.cross_aisles):
                on_cross.add(build.node(f"X{m}:{k}", (x, y), "cross"))
                along[k].append((x, f"X{m}:{k}"))
            build.connect(left[-1], right[-1])
        last = len(geometry.aisles) - 1
        for m in range(len(geometry.cross_aisles)):
            if last > 0:
                build.connect(f"X{m}:0", f"X{m}:{last}", passing=True)
    else:
        horizontals = [geometry.end_aisles[0], *geometry.cross_aisles, geometry.end_aisles[1]]
        top = len(horizontals) - 1
        for h, y in enumerate(horizontals):
            internal = 0 < h < top
            role: NodeRole = "warehouse_access"
            ends = (build.node(f"H{h}:in", (w.x0, y), role), build.node(f"H{h}:out", (w.x1, y), role))
            left.append(ends[0])
            right.append(ends[1])
            for aisle in geometry.aisles:
                name = f"X{h - 1}:{aisle.index}" if internal else f"H{h}:{aisle.index}"
                on_cross.add(build.node(name, (aisle.axis, y), "cross"))
                along[aisle.index].append((y, name))
            # The end aisles are two-lane like the internal cross aisles, accesses included, so that a vehicle held out
            # of
            # a rack aisle can wait on one without blocking it.
            on_cross.update(ends)
            build.connect(*ends, passing=True)
        for aisle in geometry.aisles:
            k, x = aisle.index, aisle.axis
            for v, y in enumerate(aisle.verticals):
                along[k].append((y, build.node(f"W{k}:{v}", (x, y), "slot")))
            build.connect(f"H0:{k}", f"H{top}:{k}")

    # The staging rows and their lane zones; the docks.
    zones: dict[str, Mapping[str, Any]] = {}
    row_ends: list[tuple[str, str]] = []
    for area in geometry.areas:
        name = f"SA{area.dock}.{area.index}"
        for r, y in enumerate(area.rows, start=1):
            start = build.node(f"{name}:{r}.in", (area.access[0], y), "row_access")
            positions = [
                build.node(f"{name}:{r}.{col}", (x, y), "position") for col, x in enumerate(area.columns, start=1)
            ]
            end = build.node(f"{name}:{r}.out", (area.access[1], y), "row_access")
            build.connect(start, end)
            row = (start, *positions, end)
            zones[f"lane:{name}:{r}"] = MappingProxyType(
                {"members": (*row, *zip(row, row[1:], strict=False)), "capacity": 1, "hold_back": True}
            )
            row_ends.append((start, end))
    docks = [build.node(f"D{g}", point, "dock") for g, point in enumerate(geometry.docks)]

    # Each service aisle is one zone of capacity 1 with hold-back over the nodes of its chain that are not
    # crossings with a cross or end aisle (longitudinal, with the accesses at the warehouse's edges) and the connections
    # between consecutive ones inside each block (the stretch between two crossings); no crossing is a member, nor a
    # connection with one. One zone for the whole aisle, not one per block, so that no vehicle holds one block of an
    # aisle while it asks for another across a cross aisle that a vehicle of the other block asks for in reverse.
    for k, chain in sorted(along.items()):
        blocks: list[list[str]] = [[]]
        for _, node_id in sorted(chain):
            if build.roles[node_id] == "cross":
                blocks.append([])
            else:
                blocks[-1].append(node_id)
        members: list[str | tuple[str, str]] = []
        for block in blocks:  # each block's nodes, then its pairs
            members += [*block, *zip(block, block[1:], strict=False)]
        zones[f"{AISLE_ZONE_PREFIX}W{k}"] = MappingProxyType(
            {"members": tuple(members), "capacity": 1, "hold_back": True}
        )

    # The backbones at the heights connected to them, and the horizontal connections.
    x_of = {"A": geometry.x_A, "B": geometry.x_B, "C": geometry.x_C}
    joined: dict[str, list[str]] = {
        "A": [*lines, *left],
        "B": [*right, *(start for start, _ in row_ends)],
        "C": [*(end for _, end in row_ends), *docks],
    }
    junctions: set[str] = set()
    for f in _INTERFACES:
        x = x_of[f]
        heights = sorted({zero, *(build.points[node_id][1] for node_id in joined[f])})
        backbone = {y: build.node(f"{f}:{j}", (x, y), "backbone") for j, y in enumerate(heights)}
        for node_id in joined[f]:
            node_y = build.points[node_id][1]
            build.connect(node_id, backbone[node_y])
            if build.roles[node_id] == "row_access":
                junctions.add(backbone[node_y])
        if len(heights) > 1:
            build.connect(backbone[zero], backbone[heights[-1]], passing=backbone_lanes == 2)
        # The base segment, and the parking and station paths below it.
        minus = build.node(f"{f}:base-", (x - 1, zero), "base")
        plus = build.node(f"{f}:base+", (x + 1, zero), "base")
        build.connect(minus, plus)
        park = build.node(f"{f}:park", (x - 1, Fraction(-2)), "parking_path")
        parking_node = build.node(f"P{f}", (x, Fraction(-2)), "parking")
        charge = build.node(f"{f}:charge", (x + 1, Fraction(-5)), "station_path")
        station = build.node(f"S{f}", (x, Fraction(-5)), "station")
        build.connect(parking_node, park)
        build.connect(park, minus)
        build.connect(station, charge)
        build.connect(charge, plus)

    # Capacities.
    capacities: dict[str, int] = {}
    for node_id, node_role in build.roles.items():
        if node_role == "backbone":
            assert node_id not in on_cross, f"node {node_id} is on a backbone and on a cross aisle"
            capacities[node_id] = BACKBONE_CAPACITY if backbone_lanes == 2 else node_capacity
        elif node_role == "parking":
            capacities[node_id] = parking[node_id[1]]
        elif node_role == "station":
            capacities[node_id] = vehicles[node_id[1]]
        elif node_id in on_cross:
            capacities[node_id] = cross_capacity
        else:
            capacities[node_id] = node_capacity

    nodes = {node_id: Node(node_id, float(x), float(y)) for node_id, (x, y) in build.points.items()}
    arcs: list[Arc] = []
    for (u, v), passing in build.pieces().items():
        (ux, uy), (vx, vy) = build.points[u], build.points[v]
        length = float(abs(vx - ux) + abs(vy - uy))  # axis-aligned: the exact difference of one coordinate
        arcs.append(Arc(nodes[u], nodes[v], bidirectional=False, length=length, passing=passing))
        arcs.append(Arc(nodes[v], nodes[u], bidirectional=False, length=length, passing=passing))

    service = {node_id for node_id, node_role in build.roles.items() if node_role in _SERVICE_ROLES} | junctions
    service |= {  # no vehicle rests on a node of an aisle's zone, where it would hold the aisle
        member
        for zone_id, zone in zones.items()
        if zone_id.startswith(AISLE_ZONE_PREFIX)
        for member in zone["members"]
        if isinstance(member, str)
    }
    return PlantNetwork(
        graph=LayoutGraph(nodes.values(), arcs),
        capacities=MappingProxyType({node_id: capacities[node_id] for node_id in nodes}),
        zones=MappingProxyType(zones),
        roles=MappingProxyType({node_id: build.roles[node_id] for node_id in nodes}),
        service_nodes=frozenset(service),
    )
