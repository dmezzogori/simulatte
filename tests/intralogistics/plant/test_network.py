"""The plant's network, generated from its geometry, and the geometry of the staging rows against the vehicle's length
(a limit of the standard search for idle targets)."""

from __future__ import annotations

import dataclasses
import random
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from fractions import Fraction
from pathlib import Path

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics import plant
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.lanes import resolve_lanes
from simulatte.intralogistics.plant import network as network_module
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.geometry import PlantGeometry, plant_geometry
from simulatte.intralogistics.plant.network import PlantNetwork, plant_network
from simulatte.intralogistics.plant.validation import junction_distances
from simulatte.intralogistics.staging import StagingArea
from tests.intralogistics.plant.support import sr01_config, sr02_config, sr03a_config, sr04_config

F = Fraction
D = Fraction  # a decimal literal written as text, read exactly: D("2.8") == 14/5


def build(config: PlantConfig, *, backbone_lanes: int = 2) -> tuple[PlantGeometry, PlantNetwork]:
    g = plant_geometry(config)
    return g, plant_network(g, config, backbone_lanes=backbone_lanes)  # type: ignore[arg-type]


def nodes_by_id(net: PlantNetwork) -> dict[str, Node]:
    return {node.id: node for node in net.graph.nodes}


def connections(graph: LayoutGraph) -> dict[frozenset[str], tuple[float, bool]]:
    """Every connection (unordered pair of node ids) with its length and passing; both arcs of a connection must exist
    and agree."""
    found: dict[frozenset[str], tuple[float, bool]] = {}
    arcs = 0
    for source in graph.nodes:
        for target, arc in graph.outgoing(source):
            arcs += 1
            back = graph.arc_between(target, source)
            assert back is not None, f"{source.id} -> {target.id} has no reverse arc"
            assert (back.length, back.passing) == (arc.length, arc.passing)
            assert arc.length is not None
            found[frozenset((source.id, target.id))] = (arc.length, arc.passing)
    assert arcs == 2 * len(found)
    return found


def strongly_connected(graph: LayoutGraph) -> bool:
    nodes = graph.nodes
    forward: dict[Node, list[Node]] = defaultdict(list)
    backward: dict[Node, list[Node]] = defaultdict(list)
    for source in nodes:
        for target, _ in graph.outgoing(source):
            forward[source].append(target)
            backward[target].append(source)

    def reached(adjacency: Mapping[Node, list[Node]]) -> int:
        seen = {nodes[0]}
        todo = [nodes[0]]
        while todo:
            for other in adjacency[todo.pop()]:
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
        return len(seen)

    return reached(forward) == reached(backward) == len(nodes)


def crossings(graph: LayoutGraph) -> list[tuple[str, str]]:
    """The pairs of connections that meet outside a common end node: a crossing, a touch of an end on the inside of
    another, or a collinear overlap. Every connection is axis-aligned (checked)."""
    segments = []
    for source in graph.nodes:
        for target, _ in graph.outgoing(source):
            if source.id < target.id:
                assert source.x == target.x or source.y == target.y, (source.id, target.id)
                segments.append((source, target))
    found = []
    for i, (a, b) in enumerate(segments):
        ax0, ax1 = sorted((a.x, b.x))
        ay0, ay1 = sorted((a.y, b.y))
        for c, d in segments[i + 1 :]:
            cx0, cx1 = sorted((c.x, d.x))
            cy0, cy1 = sorted((c.y, d.y))
            if ax1 < cx0 or cx1 < ax0 or ay1 < cy0 or cy1 < ay0:
                continue  # their boxes do not meet
            common = {a.id, b.id} & {c.id, d.id}
            # Two axis-aligned segments whose boxes meet share a point; they are sound only when that point is one
            # common end and nothing else (two collinear pieces meeting end to end, or a corner, or a T at a node).
            box_x = (max(ax0, cx0), min(ax1, cx1))
            box_y = (max(ay0, cy0), min(ay1, cy1))
            if box_x[0] == box_x[1] and box_y[0] == box_y[1] and len(common) == 1:
                (shared,) = common
                node = a if a.id == shared else b
                if (node.x, node.y) == (box_x[0], box_y[0]):
                    continue
            found.append((f"{a.id}-{b.id}", f"{c.id}-{d.id}"))
    return found


def row_ids(area: str, row: int) -> list[str]:
    """The ids of a staging row from its left access node to its right one."""
    return [f"{area}:{row}.in", *(f"{area}:{row}.{c}" for c in range(1, 12)), f"{area}:{row}.out"]


def chain(*ids: str) -> list[tuple[str, str]]:
    return list(zip(ids, ids[1:], strict=False))


def test_the_checks_find_what_they_look_for() -> None:
    """The helpers of this module find faults: ``crossings`` a crossing, an end touching the inside of another arc and
    a collinear overlap, and none on a chain; ``strongly_connected`` a one-way pair and a graph in two parts."""
    a, b, c, d = Node("a", 0, 0), Node("b", 2, 0), Node("c", 1, -1), Node("d", 1, 1)
    mid, far = Node("m", 1, 0), Node("f", 3, 0)
    assert crossings(LayoutGraph([a, b, c, d], [Arc(a, b), Arc(c, d)])) == [("a-b", "c-d")]
    assert crossings(LayoutGraph([a, b, c, mid], [Arc(a, b), Arc(c, mid)])) == [("a-b", "c-m")]
    assert crossings(LayoutGraph([a, b, mid, far], [Arc(a, b), Arc(mid, far)])) == [("a-b", "f-m")]
    assert crossings(LayoutGraph([a, mid, b], [Arc(a, mid), Arc(mid, b)])) == []
    assert strongly_connected(LayoutGraph([a, b], [Arc(a, b)]))
    assert not strongly_connected(LayoutGraph([a, b], [Arc(a, b, bidirectional=False)]))
    assert not strongly_connected(LayoutGraph([a, b, c, d], [Arc(a, b), Arc(c, d)]))


# ---------------------------------------------------------------------------------------------------------------------
# The small reference plant's network, node by node


INTERFACES = {"A": D("2.5"), "B": D("13.4"), "C": D(32)}
HEIGHTS = {
    "A": [D(0), D("2.8")],
    "B": [D(0), D("0.4"), D("1.2"), D("2.0"), D("2.8"), D("3.6"), D("4.4"), D("5.2")],
}
HEIGHTS["C"] = HEIGHTS["B"]
ROWS = {("SA0.0", 1): D("0.4"), ("SA0.0", 2): D("1.2"), ("SA0.0", 3): D("2.0")}
ROWS |= {("SA0.1", 1): D("3.6"), ("SA0.1", 2): D("4.4"), ("SA0.1", 3): D("5.2")}
VERTICALS = [D("5.6"), D("6.5"), D("7.4"), D("8.5"), D("9.4"), D("10.3")]


def sr01_points() -> dict[str, tuple[Fraction, Fraction]]:
    """The point of every node of the small reference plant, written out from its dimensions and not read from the
    generator, by node id."""
    points: dict[str, tuple[Fraction, Fraction]] = {"L1": (D(0), D("2.8")), "D0": (D("34.5"), D("2.8"))}
    for f, x in INTERFACES.items():
        points |= {
            f"{f}:base-": (x - 1, D(0)),
            f"{f}:base+": (x + 1, D(0)),
            f"{f}:park": (x - 1, D(-2)),
            f"P{f}": (x, D(-2)),
            f"{f}:charge": (x + 1, D(-5)),
            f"S{f}": (x, D(-5)),
        }
        points |= {f"{f}:{j}": (x, y) for j, y in enumerate(HEIGHTS[f])}
    points |= {"W0:in": (D(5), D("2.8")), "W0:out": (D("10.9"), D("2.8"))}
    points |= {f"W0:{v}": (x, D("2.8")) for v, x in enumerate(VERTICALS)}
    for (area, row), y in ROWS.items():
        points[f"{area}:{row}.in"] = (D("15.9"), y)
        points[f"{area}:{row}.out"] = (D("29.5"), y)
        points |= {f"{area}:{row}.{c}": (D("16.7") + D("1.2") * (c - 1), y) for c in range(1, 12)}
    return points


def sr01_connections() -> list[tuple[str, str]]:
    """Every connection of the small reference plant, written out by hand, by node ids."""
    pairs: list[tuple[str, str]] = []
    for f in INTERFACES:
        pairs += [(f"{f}:base-", f"{f}:0"), (f"{f}:0", f"{f}:base+")]
        pairs += [(f"P{f}", f"{f}:park"), (f"{f}:park", f"{f}:base-")]
        pairs += [(f"S{f}", f"{f}:charge"), (f"{f}:charge", f"{f}:base+")]
        pairs += chain(*(f"{f}:{j}" for j in range(len(HEIGHTS[f]))))
    pairs += chain("L1", "A:1", "W0:in", *(f"W0:{v}" for v in range(6)), "W0:out", "B:4")
    for (area, row), _ in ROWS.items():
        j = row if area == "SA0.0" else row + 4
        pairs += chain(f"B:{j}", *row_ids(area, row), f"C:{j}")
    pairs.append(("C:4", "D0"))
    return pairs


def test_the_small_plant_has_its_hand_written_network() -> None:
    """The small reference plant's network has the nodes, connections and lengths written out by hand; the parking and
    station accesses are distinct; there is a node at every crossing, no duplicated arc and no access on the long side
    of an area; every service node is reachable both ways in an empty plant."""
    config = sr01_config()
    g, net = build(config)
    nodes = nodes_by_id(net)
    points = sr01_points()

    # 124 nodes at the hand-written coordinates, each the float of its exact value.
    assert len(nodes) == len(points) == 124
    assert {node_id: (node.x, node.y) for node_id, node in nodes.items()} == {
        node_id: (float(x), float(y)) for node_id, (x, y) in points.items()
    }

    # 128 connections (256 arcs), each of its Euclidean length, computed from the exact coordinates.
    found = connections(net.graph)
    expected = sr01_connections()
    assert len(found) == len(expected) == 128
    assert set(found) == {frozenset(pair) for pair in expected}
    for a, b in expected:
        (ax, ay), (bx, by) = points[a], points[b]
        assert found[frozenset((a, b))][0] == float(abs(bx - ax) + abs(by - ay)), (a, b)
    lengths = {pair: found[frozenset(pair)][0] for pair in expected}
    assert lengths[("L1", "A:1")] == lengths[("A:1", "W0:in")] == 2.5
    assert lengths[("W0:in", "W0:0")] == 0.6 and lengths[("W0:0", "W0:1")] == 0.9
    assert lengths[("W0:2", "W0:3")] == 1.1 and lengths[("W0:out", "B:4")] == 2.5
    assert lengths[("B:3", "SA0.0:3.in")] == 2.5 and lengths[("SA0.0:3.in", "SA0.0:3.1")] == 0.8
    assert {lengths[pair] for pair in chain(*row_ids("SA0.0", 2)[1:-1])} == {1.2}
    assert lengths[("SA0.0:3.out", "C:3")] == lengths[("C:4", "D0")] == 2.5
    assert lengths[("B:0", "B:1")] == 0.4
    assert (
        {lengths[(f"{f}:base-", f"{f}:0")] for f in "ABC"} == {lengths[(f"{f}:0", f"{f}:base+")] for f in "ABC"} == {1}
    )
    assert {(lengths[(f"P{f}", f"{f}:park")], lengths[(f"{f}:park", f"{f}:base-")]) for f in "ABC"} == {(1, 2)}
    assert {(lengths[(f"{f}:charge", f"{f}:base+")], lengths[(f"S{f}", f"{f}:charge")]) for f in "ABC"} == {(5, 1)}

    # The parking and station accesses are distinct: nothing joins a parking node or its path to a station's.
    for f in "ABC":
        for a in (f"P{f}", f"{f}:park"):
            for b in (f"S{f}", f"{f}:charge"):
                assert net.graph.arc_between(nodes[a], nodes[b]) is None

    # A node at every crossing, no duplicated arc, no arc along a long side of an area.
    assert crossings(net.graph) == []
    assert all(
        len(net.graph.outgoing(node)) == len({t for t, _ in net.graph.outgoing(node)}) for node in nodes.values()
    )
    for area in g.areas:
        for source in net.graph.nodes:
            for target, _ in net.graph.outgoing(source):
                along = source.y == target.y and source.y in (float(area.box.y0), float(area.box.y1))
                inside = float(area.box.x0) <= min(source.x, target.x) < float(area.box.x1)
                assert not (along and inside), (source.id, target.id)

    # Capacities: 2 on the 18 backbone nodes (two-lane backbones), 1 on the parking and station nodes (one place each),
    # 1 elsewhere.
    backbone = {f"{f}:{j}" for f in "ABC" for j in range(len(HEIGHTS[f]))}
    assert len(backbone) == 18
    assert dict(net.capacities) == {node_id: 2 if node_id in backbone else 1 for node_id in points}
    # Passing on the 15 backbone connections only.
    passing = {pair for pair, (_, passes) in found.items() if passes}
    assert passing == {frozenset(pair) for f in "ABC" for pair in chain(*(f"{f}:{j}" for j in range(len(HEIGHTS[f]))))}
    assert len(passing) == 15

    # Roles.
    roles = dict(net.roles)
    assert roles["L1"] == "line" and roles["D0"] == "dock"
    assert {roles[n] for n in backbone} == {"backbone"}
    assert {roles[f"{f}:base{s}"] for f in "ABC" for s in "-+"} == {"base"}
    assert {(roles[f"{f}:park"], roles[f"P{f}"], roles[f"{f}:charge"], roles[f"S{f}"]) for f in "ABC"} == {
        ("parking_path", "parking", "station_path", "station")
    }
    assert (roles["W0:in"], roles["W0:out"]) == ("warehouse_access", "warehouse_access")
    assert {roles[f"W0:{v}"] for v in range(6)} == {"slot"}
    assert {roles[n] for area, row in ROWS for n in row_ids(area, row)[1:-1]} == {"position"}
    assert {roles[n] for area, row in ROWS for n in (row_ids(area, row)[0], row_ids(area, row)[-1])} == {"row_access"}
    assert set(roles) == set(points)

    # Six lane zones: capacity 1, hold-back, the row's 13 nodes and its 12 consecutive pairs; then the aisle's zone:
    # capacity 1, hold-back, its 8 nodes from W0:in to W0:out and their 7 consecutive pairs.
    aisle = ["W0:in", *(f"W0:{v}" for v in range(6)), "W0:out"]
    assert dict(net.zones) == {
        **{
            f"lane:{area}:{row}": {
                "members": (*row_ids(area, row), *chain(*row_ids(area, row))),
                "capacity": 1,
                "hold_back": True,
            }
            for area, row in ROWS
        },
        "aisle:W0": {"members": (*aisle, *chain(*aisle)), "capacity": 1, "hold_back": True},
    }
    assert list(net.zones)[-1] == "aisle:W0" and net.aisle_zones == ("aisle:W0",)

    # 103 service nodes: the line, the aisle zone's 8 nodes (the 6 rack service nodes and the accesses W0:in and
    # W0:out, where a resting vehicle would close the aisle), 66 positions, 12 row access nodes, their 12 junctions,
    # the dock and the 3 stations.
    junctions = {f"B:{j}" for j in (1, 2, 3, 5, 6, 7)} | {f"C:{j}" for j in (1, 2, 3, 5, 6, 7)}
    rows = {n for area, row in ROWS for n in row_ids(area, row)}
    assert net.service_nodes == frozenset({"L1", "D0", "SA", "SB", "SC", *aisle, *rows, *junctions})
    assert len(net.service_nodes) == 103

    # Every service node is reachable both ways from every parking node in an empty plant.
    graph = net.graph
    for parking in ("PA", "PB", "PC"):
        for service in sorted(net.service_nodes):
            assert graph.shortest_path(nodes[parking], nodes[service]) is not None
            assert graph.shortest_path(nodes[service], nodes[parking]) is not None


def test_explicit_declares_the_network() -> None:
    """``explicit()`` is ``Explicit(graph, capacities=, zones=)``: the layout prepares it, every id is accepted as an
    entity name, and the resolved network holds the capacities, the passing arcs and the zones."""
    _, net = build(sr01_config())
    env = Environment()
    env.layout.set_network(net.explicit())
    resolved = env.layout.prepare().network
    assert len(resolved.graph.nodes) == 124
    capacities = {node.id: capacity for node, capacity in resolved.capacities.items()}
    assert capacities == dict(net.capacities)
    assert sorted(zone.id for zone in resolved.zones) == sorted(net.zones)
    by_id = {node.id: node for node in resolved.graph.nodes}
    arc = resolved.graph.arc_between(by_id["B:2"], by_id["B:3"])
    assert arc is not None and arc.passing and arc.length == pytest.approx(0.8, abs=1e-12)
    assert net.explicit() == net.explicit()


def test_one_lane_backbones() -> None:
    """``backbone_lanes=1``, which the builder never uses and the tests of one-lane deadlocks do: the backbone nodes
    keep ``node_capacity`` and no arc passes; nothing else changes."""
    _, two = build(sr01_config())
    _, one = build(sr01_config(), backbone_lanes=1)
    assert set(one.capacities.values()) == {1}
    assert not any(passes for _, passes in connections(one.graph).values())
    assert {node.id: (node.x, node.y) for node in one.graph.nodes} == {
        node.id: (node.x, node.y) for node in two.graph.nodes
    }
    assert set(connections(one.graph)) == set(connections(two.graph))
    assert (one.roles, one.zones, one.service_nodes) == (two.roles, two.zones, two.service_nodes)
    with pytest.raises(ValueError, match="backbone_lanes"):
        plant_network(plant_geometry(sr01_config()), sr01_config(), backbone_lanes=3)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------------------------------
# The transverse plant: a transverse warehouse with a cross aisle


def backbone_heights(net: PlantNetwork, f: str) -> list[float]:
    found = sorted(
        (node for node in net.graph.nodes if net.roles[node.id] == "backbone" and node.id.startswith(f"{f}:")),
        key=lambda n: int(n.id.split(":")[1]),
    )
    return [node.y for node in found]


def test_the_transverse_plant_has_its_backbones_cross_aisle_and_aisle_zones() -> None:
    config = sr03a_config()
    g, net = build(config)
    nodes = nodes_by_id(net)
    # The backbones connect exactly the heights of the lines, aisles and rows: A the lines and the three horizontal
    # aisles; B the aisles and the six rows; C the six rows and the two docks, which share the heights of the middle
    # rows.
    rows = [9.6, 10.4, 11.2, 12.8, 13.6, 14.4]
    assert backbone_heights(net, "A") == [0, 3, 6, 12, 18, 21]
    assert backbone_heights(net, "B") == sorted([0, 3, 12, 21, *rows])
    assert backbone_heights(net, "C") == [0, *rows]
    assert (nodes["D0"].y, nodes["D1"].y) == (10.4, 13.6)
    # L2 and the access of the cross aisle share the backbone node at y 12.
    a12 = nodes["A:3"]
    assert (a12.x, a12.y) == (2.5, 12)
    graph = net.graph
    assert graph.arc_between(nodes["L2"], a12) is not None and graph.arc_between(a12, nodes["H1:in"]) is not None
    assert (nodes["H1:in"].x, nodes["H1:in"].y) == (5, 12) and (nodes["H1:out"].x, nodes["H1:out"].y) == (16.2, 12)
    # The cross aisle (h 1): its crossings X0:0 and X0:1 and its two accesses admit cross_aisle_capacity, and its arcs
    # pass; the horizontal connectors at its height do not.
    cross = ["H1:in", "X0:0", "X0:1", "H1:out"]
    assert [net.capacities[n] for n in cross] == [2, 2, 2, 2]
    assert [(nodes[n].x, nodes[n].y) for n in ("X0:0", "X0:1")] == [(7.8, 12), (13.4, 12)]
    found = connections(graph)
    assert all(found[frozenset(pair)][1] for pair in chain(*cross))
    assert not any(found[frozenset(pair)][1] for pair in (("L2", "A:3"), ("A:3", "H1:in"), ("H1:out", "B:5")))
    # The end aisles (h 0 and 2) are two-lane like the cross aisle, so that a vehicle held out of a rack aisle can wait
    # on one: capacity 2 and passing arcs; their connectors to the backbones are not.
    for h in (0, 2):
        end = [f"H{h}:in", f"H{h}:0", f"H{h}:1", f"H{h}:out"]
        assert [net.capacities[n] for n in end] == [2, 2, 2, 2]
        assert all(found[frozenset(pair)][1] for pair in chain(*end))
        connectors = [
            frozenset((access, n.id))
            for access in (end[0], end[-1])
            for n, _ in graph.outgoing(nodes[access])
            if net.roles[n.id] == "backbone"
        ]
        assert len(connectors) == 2 and not any(found[pair][1] for pair in connectors)
        assert {nodes[n].y for n in end} == {3 if h == 0 else 21}
    # Each service aisle runs from the lower end aisle to the upper one through its six verticals and the cross aisle;
    # its zone holds the six verticals and the pairs inside each block, no crossing and no pair with one.
    for k, x in enumerate((7.8, 13.4)):
        aisle = [f"H0:{k}", f"W{k}:0", f"W{k}:1", f"W{k}:2", f"X0:{k}", f"W{k}:3", f"W{k}:4", f"W{k}:5", f"H2:{k}"]
        assert all(frozenset(pair) in found and not found[frozenset(pair)][1] for pair in chain(*aisle))
        assert [nodes[n].y for n in aisle] == [3, 6.6, 7.5, 8.4, 12, 15.6, 16.5, 17.4, 21]
        assert {nodes[n].x for n in aisle} == {x}
        low, high = aisle[1:4], aisle[5:8]
        zone = {"members": (*low, *chain(*low), *high, *chain(*high)), "capacity": 1, "hold_back": True}
        assert net.zones[f"aisle:W{k}"] == zone
    assert net.aisle_zones == ("aisle:W0", "aisle:W1")
    assert {net.roles[n] for n in ("X0:0", "X0:1", "H0:0", "H2:1")} == {"cross"}
    assert {net.roles[f"H{h}:{s}"] for h in range(3) for s in ("in", "out")} == {"warehouse_access"}
    assert net.capacities["PA"] == net.capacities["SC"] == 2
    assert crossings(graph) == [] and strongly_connected(graph)


def test_a_longitudinal_cross_aisle() -> None:
    """A longitudinal warehouse of 3 x 2 modules with one cross aisle (blocks 2 and 1): the cross aisle is a vertical
    chain at its centre between its crossings with the two service aisles, its nodes admit ``cross_aisle_capacity``
    and its arc passes; each service aisle passes through its crossing."""
    config = sr01_config().with_overrides(
        {"warehouse.N_x": 3, "warehouse.N_y": 2, "warehouse.n_cross_aisles": 1, "network.cross_aisle_capacity": 3}
    )
    g, net = build(config)
    nodes = nodes_by_id(net)
    (centre,) = g.cross_aisles
    assert [(nodes[f"X0:{k}"].x, nodes[f"X0:{k}"].y) for k in (0, 1)] == [
        (float(centre), float(aisle.axis)) for aisle in g.aisles
    ]
    assert (net.capacities["X0:0"], net.capacities["X0:1"]) == (3, 3)
    found = connections(net.graph)
    assert found[frozenset(("X0:0", "X0:1"))] == (float(g.aisles[1].axis - g.aisles[0].axis), True)
    # Aisle 0 holds verticals 0 to 5 (block 0, two spans), the crossing, then verticals 6 to 8.
    aisle = ["W0:in", *(f"W0:{v}" for v in range(6)), "X0:0", *(f"W0:{v}" for v in range(6, 9)), "W0:out"]
    assert all(frozenset(pair) in found and not found[frozenset(pair)][1] for pair in chain(*aisle))
    assert net.roles["X0:0"] == "cross" and "X0:0" not in net.service_nodes
    assert crossings(net.graph) == [] and strongly_connected(net.graph)


# ---------------------------------------------------------------------------------------------------------------------
# Docks taller than the warehouse: the warehouse is centred, not resized


def test_docks_taller_than_the_warehouse_centre_it_and_keep_its_size() -> None:
    one, net_one = build(sr01_config().replace("docks.N_docks", 1))
    three, net_three = build(sr01_config().replace("docks.N_docks", 3))
    assert (one.Y_layout, three.Y_layout) == (F(28, 5), F(92, 5))
    assert (one.y_offset_warehouse, three.y_offset_warehouse) == (0, F(32, 5))
    assert three.warehouse.y1 - three.y_offset_warehouse == one.Y_warehouse  # centred, not resized
    # N_x and N_y unchanged: the same footprint, one aisle of 2 spans of 3 verticals.
    assert (three.X_warehouse, three.Y_warehouse) == (one.X_warehouse, one.Y_warehouse)
    assert [len(aisle.verticals) for aisle in three.aisles] == [len(aisle.verticals) for aisle in one.aisles] == [6]
    assert one.capacity == three.capacity == 24
    assert len([n for n in net_three.graph.nodes if net_three.roles[n.id] == "dock"]) == 3
    assert strongly_connected(net_one.graph) and strongly_connected(net_three.graph)
    assert crossings(net_three.graph) == []


# ---------------------------------------------------------------------------------------------------------------------
# Exact coordinates: a pallet whose staging margins are not dyadic


def exact_points(g: PlantGeometry, net: PlantNetwork, config: PlantConfig) -> dict[str, tuple[Fraction, Fraction]]:
    """The exact point of every node id, read from the geometry by the id scheme (and, for the backbones, the
    heights of the lines, aisles, rows and docks they connect), independently of the generator."""
    longitudinal = config.get("warehouse.warehouse_layout") == "longitudinal"
    x = {"A": g.x_A, "B": g.x_B, "C": g.x_C}
    points: dict[str, tuple[Fraction, Fraction]] = {}
    left: list[Fraction] = []
    if longitudinal:
        for aisle in g.aisles:
            k = aisle.index
            points[f"W{k}:in"], points[f"W{k}:out"] = aisle.ends
            points |= {f"W{k}:{v}": (along, aisle.axis) for v, along in enumerate(aisle.verticals)}
            points |= {f"X{m}:{k}": (centre, aisle.axis) for m, centre in enumerate(g.cross_aisles)}
            left.append(aisle.axis)
    else:
        horizontals = [g.end_aisles[0], *g.cross_aisles, g.end_aisles[1]]
        for h, y in enumerate(horizontals):
            points[f"H{h}:in"], points[f"H{h}:out"] = (g.warehouse.x0, y), (g.warehouse.x1, y)
            left.append(y)
            for aisle in g.aisles:
                name = f"H{h}:{aisle.index}" if h in (0, len(horizontals) - 1) else f"X{h - 1}:{aisle.index}"
                points[name] = (aisle.axis, y)
        for aisle in g.aisles:
            points |= {f"W{aisle.index}:{v}": (aisle.axis, along) for v, along in enumerate(aisle.verticals)}
    points |= {f"L{i}": point for i, point in enumerate(g.lines, start=1)}
    points |= {f"D{d}": point for d, point in enumerate(g.docks)}
    rows: list[Fraction] = []
    for area in g.areas:
        name = f"SA{area.dock}.{area.index}"
        for r, y in enumerate(area.rows, start=1):
            rows.append(y)
            points[f"{name}:{r}.in"], points[f"{name}:{r}.out"] = (area.access[0], y), (area.access[1], y)
            points |= {f"{name}:{r}.{c}": (cx, y) for c, cx in enumerate(area.columns, start=1)}
    heights = {
        "A": {F(0), *(y for _, y in g.lines), *left},
        "B": {F(0), *left, *rows},
        "C": {F(0), *rows, *(y for _, y in g.docks)},
    }
    for f, xf in x.items():
        points |= {f"{f}:{j}": (xf, y) for j, y in enumerate(sorted(heights[f]))}
        points |= {f"{f}:base-": (xf - 1, F(0)), f"{f}:base+": (xf + 1, F(0)), f"{f}:park": (xf - 1, F(-2))}
        points |= {f"P{f}": (xf, F(-2)), f"{f}:charge": (xf + 1, F(-5)), f"S{f}": (xf, F(-5))}
    return points


def assert_exact_coordinates(g: PlantGeometry, net: PlantNetwork, config: PlantConfig) -> None:
    points = exact_points(g, net, config)
    nodes = nodes_by_id(net)
    assert set(nodes) == set(points)
    for node_id, (px, py) in points.items():
        assert (nodes[node_id].x, nodes[node_id].y) == (float(px), float(py)), node_id
    for pair, (length, _) in connections(net.graph).items():
        a, b = sorted(pair)
        (ax, ay), (bx, by) = points[a], points[b]
        assert length == float(abs(bx - ax) + abs(by - ay)), pair


def test_node_coordinates_are_the_floats_of_exact_values() -> None:
    config = sr01_config().with_overrides(
        {"warehouse.pallet_side_1": 0.7, "warehouse.pallet_side_2": 1.0, "warehouse.pallet_front": 0.7}
    )
    g, net = build(config)
    assert_exact_coordinates(g, net, config)
    nodes = nodes_by_id(net)
    # Row 2 of the first area is at 6/5, whose float is 1.2; the same formula summed in floats gives
    # 1.1999999999999997. The first vertical is at 111/20 (5.55, not 5.549999999999999).
    assert nodes["SA0.0:2.1"].y == 1.2 != 0.15 + (2 - 0.5) * 0.7
    assert nodes["W0:0"].x == 5.55 != 5 + 0.1 + 0.1 + 0.7 / 2
    # The connector from an access node to the nearest position is 9/5 m, from the exact difference.
    found = connections(net.graph)
    assert found[frozenset(("SA0.0:2.in", "SA0.0:2.1"))][0] == 1.8
    for config in (sr01_config(), sr03a_config(), sr04_config()):
        assert_exact_coordinates(*build(config)[:2], config)


# ---------------------------------------------------------------------------------------------------------------------
# One procedure: random plants


PALLETS = ((0.8, 1.2), (0.7, 1.0), (0.8, 1.0))
SEEDS = range(9950000, 9950200)


def random_config(seed: int) -> PlantConfig:
    """A plant drawn by `seed`: orientation; ``N_x`` and ``N_y`` in 1 to 5; ``n`` in 0 to 2 with ``N > n``;
    ``N_docks`` 1 to 4; ``p`` 1 or 2; ``N_lines`` 1 to 4; a pallet among 0.8 x 1.2, 0.7 x 1.0 and 0.8 x 1.0, its
    shorter side to the front (eleven pallets of 1.0 x 1.2 along a row are longer than the staging area, so that
    format is not drawn); ``d_1``, ``d_2`` and ``d_3`` each in {2.5, 5, 7.5}. Everything else is the small reference
    plant's."""
    rng = random.Random(seed)
    layout = rng.choice(("longitudinal", "transverse"))
    N_x, N_y = rng.randint(1, 5), rng.randint(1, 5)
    N = N_x if layout == "longitudinal" else N_y
    n = rng.randint(0, min(2, N - 1))
    side_1, side_2 = rng.choice(PALLETS)
    values = {
        "warehouse.warehouse_layout": layout,
        "warehouse.N_x": N_x,
        "warehouse.N_y": N_y,
        "warehouse.n_cross_aisles": n,
        "docks.N_docks": rng.randint(1, 4),
        "docks.staging_areas_by_dock": rng.randint(1, 2),
        "production.N_lines": rng.randint(1, 4),
        "warehouse.pallet_side_1": side_1,
        "warehouse.pallet_side_2": side_2,
        "warehouse.pallet_front": side_1,
        **{f"network.d_{i}": rng.choice((2.5, 5, 7.5)) for i in (1, 2, 3)},
    }
    return sr01_config().with_overrides(values)


def lane_checks(net: PlantNetwork, g: PlantGeometry) -> None:
    """``StagingArea``'s lane checks on every area, on a fresh environment with the network declared through
    ``explicit()`` and each area bound by node id (drop-offs from the left, pick-ups from the right)."""
    env = Environment()
    env.layout.set_network(net.explicit())
    ref = env.layout.node
    areas = []
    for area in g.areas:
        name = f"SA{area.dock}.{area.index}"
        areas.append(
            StagingArea(
                env=env,
                name=f"area-{area.dock}.{area.index}",
                rows=[[ref(f"{name}:{r}.{c}") for c in range(1, 12)] for r in (1, 2, 3)],
                access=[(ref(f"{name}:{r}.in"), ref(f"{name}:{r}.out")) for r in (1, 2, 3)],
            )
        )
    env.activate()  # each area resolves and checks its lanes at activation
    for area in areas:
        for lane in area.lanes():
            assert lane.zone.id == f"lane:{lane.nodes[1].id.split(':')[0]}:{lane.row + 1}"


def aisle_checks(net: PlantNetwork, g: PlantGeometry) -> None:
    """One zone ``aisle:W<k>`` per service aisle, capacity 1 with hold-back, after the lane zones; its member
    nodes are every node on the aisle's axis between its ends that is not a crossing (a slot, or longitudinal a
    warehouse access), its pairs the consecutive member nodes on the axis with no crossing between them. Every member
    node is a service node, and no crossing is."""
    longitudinal = g.end_aisles == ()
    nodes = nodes_by_id(net)
    assert net.aisle_zones == tuple(f"aisle:W{aisle.index}" for aisle in g.aisles)
    assert list(net.zones)[-len(g.aisles) :] == list(net.aisle_zones)
    for aisle in g.aisles:
        on_axis = []
        for node_id, node in nodes.items():
            along, across = (node.x, node.y) if longitudinal else (node.y, node.x)
            low, high = sorted(float(end[0] if longitudinal else end[1]) for end in aisle.ends)
            if across == float(aisle.axis) and low <= along <= high:
                on_axis.append((along, node_id))
        line = [node_id for _, node_id in sorted(on_axis)]
        members = [node_id for node_id in line if net.roles[node_id] != "cross"]
        assert {net.roles[n] for n in members} <= {"slot", "warehouse_access"}
        pairs = [(u, v) for u, v in zip(line, line[1:], strict=False) if "cross" not in (net.roles[u], net.roles[v])]
        zone = net.zones[f"aisle:W{aisle.index}"]
        assert (zone["capacity"], zone["hold_back"]) == (1, True)
        assert {m for m in zone["members"] if isinstance(m, str)} == set(members)
        assert {frozenset(m) for m in zone["members"] if not isinstance(m, str)} == {frozenset(p) for p in pairs}
        assert len(zone["members"]) == len(members) + len(pairs)
        assert set(members) <= net.service_nodes and not any(net.roles[n] == "cross" for n in net.service_nodes)


def junction_ports(net: PlantNetwork) -> list[str]:
    """The junctions of the rows that have capacity 1 and fewer than three neighbours: a junction that is not a port
    drops the stretch of its chain outside the row, which then gets neither corridor nor zone."""
    nodes = nodes_by_id(net)
    graph = net.graph
    found = []
    for node_id, role in net.roles.items():
        if role != "row_access":
            continue
        (junction,) = [n for n, _ in graph.outgoing(nodes[node_id]) if net.roles[n.id] != "position"]
        neighbours = {n.id for n, _ in graph.outgoing(junction)}
        if net.capacities[junction.id] < 2 and len(neighbours) < 3:
            found.append(junction.id)
    return sorted(found)


def expected_capacities(net: PlantNetwork, g: PlantGeometry, config: PlantConfig) -> tuple[dict[str, int], set[str]]:
    """The capacity of every node, from the roles and the geometry: the backbone nodes 2, the parking nodes
    ``parking_capacity``, the station nodes ``N_f``, the nodes on an internal cross aisle or, transverse, an end aisle
    ``cross_aisle_capacity`` (in a transverse warehouse its two accesses too, the ends of its chain), every other node
    ``node_capacity``; and the nodes on a cross or end aisle."""
    c = config.with_defaults()
    longitudinal = c.get("warehouse.warehouse_layout") == "longitudinal"
    nodes = nodes_by_id(net)
    on_cross = set()
    centres = {float(centre) for centre in (*g.cross_aisles, *g.end_aisles)}
    for node_id, node in nodes.items():
        inside = float(g.warehouse.x0) <= node.x <= float(g.warehouse.x1)
        coordinate = node.x if longitudinal else node.y
        if inside and coordinate in centres:
            on_cross.add(node_id)
    expected = {}
    for node_id, role in net.roles.items():
        if role == "backbone":
            expected[node_id] = 2
        elif role == "parking":
            expected[node_id] = c.get(f"network.parking_capacity.{node_id[1]}")
        elif role == "station":
            expected[node_id] = c.get(f"fleets.N_{node_id[1]}")
        elif node_id in on_cross:
            expected[node_id] = c.get("network.cross_aisle_capacity")
        else:
            expected[node_id] = c.get("network.node_capacity")
    return expected, on_cross


@pytest.mark.parametrize("seed", SEEDS)
def test_generated_networks_are_sound(seed: int) -> None:
    config = random_config(seed)
    g, net = build(config)
    graph = net.graph
    assert strongly_connected(graph)
    assert crossings(graph) == []
    assert all(len(graph.outgoing(node)) == len({t for t, _ in graph.outgoing(node)}) for node in graph.nodes)
    capacities, on_cross = expected_capacities(net, g, config)
    assert dict(net.capacities) == capacities
    nodes = nodes_by_id(net)
    longitudinal = config.get("warehouse.warehouse_layout") == "longitudinal"
    for pair, (_, passes) in connections(graph).items():
        a, b = sorted(pair)
        along_backbone = net.roles[a] == net.roles[b] == "backbone" and a[0] == b[0]
        across = nodes[a].x == nodes[b].x if longitudinal else nodes[a].y == nodes[b].y
        along_cross = a in on_cross and b in on_cross and across
        assert passes == (along_backbone or along_cross), pair
    assert len(net.zones) == 3 * len(g.areas) + len(g.aisles)
    aisle_checks(net, g)
    assert junction_ports(net) == []
    assert_exact_coordinates(g, net, config)


@pytest.mark.parametrize("seed", SEEDS[::10])
def test_generated_networks_pass_the_lane_checks(seed: int) -> None:
    g, net = build(random_config(seed))
    lane_checks(net, g)


def test_one_lane_junctions_that_are_not_ports() -> None:
    """With single-lane backbones the top junction of a backbone has two neighbours and capacity 1, so the stretch of
    its chain outside the row gets neither corridor nor zone; the two-lane backbones make every junction a port.
    """
    assert junction_ports(build(sr01_config(), backbone_lanes=1)[1]) == ["B:7", "C:7"]
    assert junction_ports(build(sr01_config())[1]) == []


# ---------------------------------------------------------------------------------------------------------------------
# The geometry of the rows against the vehicle's length (a limit of the standard search for idle targets)


def junction_to_first_position(net: PlantNetwork) -> dict[str, float]:
    """(a): for each row and side, the distance from the row's junction through its access node to the nearest
    position, by ``<row>.<side>``."""
    nodes = nodes_by_id(net)
    graph = net.graph
    found = {}
    for node_id, role in net.roles.items():
        if role != "row_access":
            continue
        access = nodes[node_id]
        (position,) = [n for n, _ in graph.outgoing(access) if net.roles[n.id] == "position"]
        (junction,) = [n for n, _ in graph.outgoing(access) if net.roles[n.id] != "position"]
        found[node_id] = graph.length(junction, access) + graph.length(access, position)
    return found


def short_last_legs(net: PlantNetwork, extent: float) -> list[tuple[str, str, float]]:
    """(b): every leg ``u -> t`` into a node ``t`` that is not a service node (a possible rest or make-way target of
    the standard search) from a node ``u`` of capacity 1, shorter than ``extent`` (a vehicle's ``length + min_gap``):
    a vehicle resting on ``t`` after that leg keeps its tail on ``u``'s segment or on ``u``."""
    graph = net.graph
    found = []
    for source in graph.nodes:
        if net.capacities[source.id] != 1:
            continue
        for target, arc in graph.outgoing(source):
            assert arc.length is not None
            if target.id not in net.service_nodes and arc.length < extent:
                found.append((source.id, target.id, arc.length))
    return sorted(found, key=lambda leg: (leg[2], leg[0], leg[1]))


BASE_LEGS = [
    leg
    for f in "ABC"
    for leg in ((f"{f}:base+", f"{f}:0", 1.0), (f"{f}:base-", f"{f}:0", 1.0), (f"{f}:park", f"P{f}", 1.0))
]
"""Legs of 1 m into a node that is not a service node from a node of capacity 1 in every reference plant: the base
pieces and the parking paths' last metre. In the small reference plant and the small plant with batteries, whose
parking areas and stations have one place, the legs out of them are six more. The aisles' accesses (``W<k>:in``,
``W<k>:out``) are service nodes, so the legs of 0.6 m into them from the aisles' end verticals do not count."""


@pytest.mark.parametrize(
    ("name", "config", "first"),
    [
        ("sr01", sr01_config(), 3.3),
        ("sr02", sr02_config(), 3.3),
        ("sr03a", sr03a_config(), 3.3),
        ("sr04", sr04_config(), 3.3),
    ],
)
def test_row_geometry_against_the_vehicle_length(name: str, config: PlantConfig, first: float) -> None:
    """(a) The distance from a row's junction to the first position of its row, on either side (2.5 + 0.8 m in the
    reference plants): a vehicle longer than it (``length + min_gap``) holds the junction, and the backbone segment
    behind it, through the whole service at the first column. (b) The rest and make-way targets whose last leg from a
    node of capacity 1 is shorter than the vehicle: the standard search checks the target node and only the last leg's
    segment, so such a vehicle rests with its tail where a waiter may need it. The reference vehicles, 2 m long with a
    gap of 0.5 m, stay below (a) and reach (b) at the legs of 1 m and at the legs of 2 m between a base piece and its
    parking path: 21 in the two small plants, 15 in the others. A 1.6 m vehicle reaches (b) at legs of 1 m, those of
    ``BASE_LEGS`` and, in the two small plants, six more."""
    g, net = build(config)
    distances = junction_to_first_position(net)
    assert len(distances) == 6 * len(g.areas)
    assert all(distance == pytest.approx(first, abs=1e-12) for distance in distances.values())
    reference = float(config.get("fleets.B.vehicle_length") + config.get("fleets.B.min_gap"))
    assert reference == 2.5 < first
    reached = short_last_legs(net, reference)
    assert len(reached) == {"sr01": 21, "sr02": 21, "sr03a": 15, "sr04": 15}[name]
    assert {leg[2] for leg in reached} == {1.0, 2.0} and set(BASE_LEGS) <= set(reached)
    legs = short_last_legs(net, 1.6)
    assert len(legs) == {"sr01": 15, "sr02": 15, "sr03a": 9, "sr04": 9}[name]
    assert {leg[2] for leg in legs} == {1.0} and set(BASE_LEGS) <= set(legs)


@pytest.mark.parametrize("seed", SEEDS)
def test_row_geometry_of_generated_plants(seed: int) -> None:
    """(a) and (b) for the plants of ``test_generated_networks_are_sound``: the junction-to-first-position distance is
    ``d_2 / 2`` (left) or ``d_3 / 2`` (right) plus ``margin_x + pallet_longitudinal_side / 2``, at least 1.25 + 0.8 m
    for the formats drawn; no leg is shorter than a vehicle of length 0."""
    config = random_config(seed)
    g, net = build(config)
    connector = g.margin_x + g.pallet_longitudinal_side / 2
    sides = {"in": config.get("network.d_2") / 2, "out": config.get("network.d_3") / 2}
    for node_id, distance in junction_to_first_position(net).items():
        expected = float(F(sides[node_id.rsplit(".", 1)[1]]) + connector)
        assert distance == pytest.approx(expected, abs=1e-12), node_id
    assert short_last_legs(net, 0.0) == []


def measured_junction_distances(net: PlantNetwork) -> dict[str, dict[str, float]]:
    """The distance from each kind of service point to its junction on the generated network, by fleet: a line or a
    dock to the backbone node of its path; the first position of a row through its access node; the first slot of an
    aisle through the aisle's access to the backbone (longitudinal warehouse) or to the crossing with an end or cross
    aisle (transverse)."""
    graph, roles = net.graph, net.roles
    nodes = nodes_by_id(net)

    def leg(node_id: str) -> float:
        ((_, arc),) = graph.outgoing(nodes[node_id])
        assert arc.length is not None
        return arc.length

    def first_slots() -> dict[str, list[float]]:
        found: dict[str, list[float]] = {"A": [], "B": []}
        for node_id, role in roles.items():
            if role != "slot":
                continue
            for target, arc in graph.outgoing(nodes[node_id]):
                assert arc.length is not None
                if roles[target.id] == "cross":
                    found["A"].append(arc.length)
                    found["B"].append(arc.length)
                elif roles[target.id] == "warehouse_access":
                    (backbone,) = [t for t, _ in graph.outgoing(target) if roles[t.id] == "backbone"]
                    total = arc.length + graph.length(target, backbone)
                    found["A" if target.id.endswith(":in") else "B"].append(total)
        return found

    rows = junction_to_first_position(net)
    slots = first_slots()
    lines = [leg(i) for i, role in roles.items() if role == "line"]
    docks = [leg(i) for i, role in roles.items() if role == "dock"]
    return {
        "A": {"line": min(lines), "rack slot": min(slots["A"])},
        "B": {"rack slot": min(slots["B"]), "row": min(d for i, d in rows.items() if i.endswith(".in"))},
        "C": {"row": min(d for i, d in rows.items() if i.endswith(".out")), "dock": min(docks)},
    }


@pytest.mark.parametrize(
    "config", [sr01_config(), sr03a_config(), sr04_config(), *(random_config(seed) for seed in SEEDS)]
)
def test_the_validator_measures_the_distances_to_a_junction_as_the_network_has_them(config: PlantConfig) -> None:
    """The distances behind the warning for a vehicle that blocks a junction are those of the generated network: 2.5 m
    from a line or a dock, 3.1 m from the first slot (3.6 m to the crossing in a transverse warehouse) and 3.3 m from
    a row's first position in the small plant."""
    _, net = build(config)
    expected = junction_distances(config)
    measured = measured_junction_distances(net)
    assert {f: set(points) for f, points in expected.items()} == {f: set(points) for f, points in measured.items()}
    for fleet, points in expected.items():
        for point, distance in points.items():
            assert float(distance) == pytest.approx(measured[fleet][point], abs=1e-12), (fleet, point)


def test_the_distances_to_a_junction_of_the_reference_plants() -> None:
    small = junction_distances(sr01_config())
    assert small == {
        "A": {"line": F(5, 2), "rack slot": F(31, 10)},
        "B": {"rack slot": F(31, 10), "row": F(33, 10)},
        "C": {"row": F(33, 10), "dock": F(5, 2)},
    }
    assert junction_distances(sr03a_config())["B"]["rack slot"] == F(18, 5)


def test_a_cross_aisle_nearer_than_the_backbone_is_the_junction_of_a_rack_slot() -> None:
    """In a longitudinal warehouse with a cross aisle and ``d_1`` 7.5 m, fleet A's first slot is 0.6 + 3.75 = 4.35 m
    from the backbone but 0.6 + 3 = 3.6 m from the crossing, which counts: the validator and the network agree.
    Fleet B, with ``d_2`` 5 m, keeps its backbone (3.1 m)."""
    config = sr01_config().with_overrides({"warehouse.n_cross_aisles": 1, "network.d_1": "7.5"})
    distances = junction_distances(config)
    assert (distances["A"]["rack slot"], distances["B"]["rack slot"]) == (F(18, 5), F(31, 10))
    measured = measured_junction_distances(build(config)[1])
    assert (measured["A"]["rack slot"], measured["B"]["rack slot"]) == (pytest.approx(3.6), pytest.approx(3.1))


# ---------------------------------------------------------------------------------------------------------------------
# The package


def test_the_package_exports_the_network() -> None:
    assert plant.PlantNetwork is PlantNetwork and plant.plant_network is plant_network
    assert "NodeRole" in plant.__all__


def test_no_scenario_literal_in_the_network_module() -> None:
    source = Path(network_module.__file__).read_text(encoding="utf-8")
    assert re.search(r"\bSR-\d", source) is None  # no reference plant by its old code


def test_conflicting_roles_raise_naming_the_node() -> None:
    """A generated node two of whose roles conflict raises ``AssertionError`` naming it: here a line moved onto the
    height and the x of backbone A's base (its role ``line`` against ``backbone``)."""
    config = sr01_config()
    g = plant_geometry(config)
    moved = dataclasses.replace(g, lines=((g.x_A, F(0)),))
    with pytest.raises(AssertionError, match="L1"):
        plant_network(moved, config)


def ids(values: Iterable[Node]) -> list[str]:
    return [node.id for node in values]


def test_resolve_lanes_sees_each_junction_on_its_backbone() -> None:
    """The lanes of the small reference plant resolve with a junction on each backbone: the B node at the row's height
    on the left, the C node on the right."""
    g, net = build(sr01_config())
    env = Environment()
    env.layout.set_network(net.explicit())
    resolved = env.layout.prepare().network
    by_id = {node.id: node for node in resolved.graph.nodes}
    area = StagingArea(
        env=env,
        name="area-0.0",
        rows=[[env.layout.node(f"SA0.0:{r}.{c}") for c in range(1, 12)] for r in (1, 2, 3)],
        access=[(env.layout.node(f"SA0.0:{r}.in"), env.layout.node(f"SA0.0:{r}.out")) for r in (1, 2, 3)],
    )
    lanes = resolve_lanes(
        area,
        [[by_id[f"SA0.0:{r}.{c}"] for c in range(1, 12)] for r in (1, 2, 3)],
        [(by_id[f"SA0.0:{r}.in"], by_id[f"SA0.0:{r}.out"]) for r in (1, 2, 3)],
        resolved.graph,
        resolved.zones,
    )
    assert [ids(lane.junctions) for lane in lanes] == [["B:1", "C:1"], ["B:2", "C:2"], ["B:3", "C:3"]]
