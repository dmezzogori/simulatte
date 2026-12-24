"""The staging area: a grid of positions, one node per position, each row a lane covered by a zone of capacity 1 with
hold-back over its positions and its two access nodes."""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics import control
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.events import MissionConcluded
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.lanes import Lane
from simulatte.intralogistics.pallet import PositionState, Service, create_pallet
from simulatte.intralogistics.staging import StagingArea
from simulatte.layout import Address, Explicit, Lanes, LayoutBundle, LayoutError, LayoutNotReady
from simulatte.trace import Trace, TraceRecorder
from tests.intralogistics.lane_support import LANE_TYPE, lane_graph, lane_world, lane_zones
from tests.intralogistics.pallet_support import SKU_A, FakeMission, PalletInvariants
from tests.intralogistics.traffic_support import FullReplay


def ids(nodes: Any) -> list[str]:
    return [node.id for node in nodes]


def prepared(**options: Any) -> Any:
    """A lane world of 3 rows and 4 columns (or `options`) with its layout prepared, not activated."""
    env = Environment()
    world = lane_world(env, **options)
    env.layout.prepare()
    return world


# --- addresses and paths ---------------------------------------------------------------------------------------------


def test_addresses_round_trip() -> None:
    area = prepared().area
    assert (area.rows, area.columns, area.capacity) == (3, 4, 12)
    assert (area.drop_off, area.pick_up) == ("start", "end")
    for row in range(3):
        for column in range(4):
            position = area.position(row, column)
            assert position.index == row * 4 + column and position.id == f"AREA/{row * 4 + column}"
            assert area.address(position) == (row, column)
            assert position.node.id == f"P{row}_{column}"
    assert area.side("drop_off") == "start" and area.side("pick_up") == "end"
    for row, column in ((3, 0), (0, 4), (-1, 0), (0, True), (0.0, 0)):
        with pytest.raises(ValueError, match="AREA"):
            area.position(row, column)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="not one of its positions"):
        area.address(prepared().area.position(0, 0))
    with pytest.raises(ValueError, match="operation"):
        area.side("load")  # type: ignore[arg-type]
    assert repr(area) == "StagingArea(name='AREA', rows=3, columns=4)"


def test_paths_and_approaches_from_both_sides_of_a_3_by_4_area() -> None:
    area = prepared().area
    lanes = area.lanes()
    assert [lane.row for lane in lanes] == [0, 1, 2] and all(
        isinstance(lane, Lane) and lane.area is area for lane in lanes
    )
    lane = area.lane(1)
    assert lane is lanes[1] and repr(lane) == "Lane(area='AREA', row=1)"
    assert ids(lane.nodes) == ["SA1", "P1_0", "P1_1", "P1_2", "P1_3", "EA1"]
    assert ids(lane.junctions) == ["SJ1", "EJ1"] and lane.zone.id == "lane:1"
    assert lane.access("start").id == "SA1" and lane.access("end").id == "EA1"
    position = area.position(1, 2)
    assert ids(area.path(position, "start")) == ["SA1", "P1_0", "P1_1", "P1_2"]
    assert ids(area.path(position, "end")) == ["EA1", "P1_3", "P1_2"]
    assert area.approach(position, "drop_off") == area.path(position, "start")
    assert area.approach(position, "pick_up") == area.path(position, "end")
    first, last = area.position(0, 0), area.position(2, 3)
    assert ids(area.approach(first, "drop_off")) == ["SA0", "P0_0"]
    assert ids(area.approach(first, "pick_up")) == ["EA0", "P0_3", "P0_2", "P0_1", "P0_0"]
    assert ids(area.approach(last, "pick_up")) == ["EA2", "P2_3"]
    assert ids(lane.path(lane.access("start"), "start")) == ["SA1"]
    assert ids(lane.path(lane.access("start"), "end")) == ["EA1", "P1_3", "P1_2", "P1_1", "P1_0", "SA1"]
    with pytest.raises(ValueError, match="not a node of the row"):
        lane.path(area.position(0, 0).node, "start")
    for call in (lambda: lane.path(position.node, "middle"), lambda: lane.access("middle")):  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="side must be"):
            call()
    with pytest.raises(ValueError, match="row must be"):
        area.lane(3)


def swapped_area(env: Environment, name: str = "SWAPPED") -> StagingArea:
    """An area over the row of a 1 by 2 lane world that drops off from the end side and picks up from the start."""
    ref = env.layout.node
    return StagingArea(
        env=env,
        name=name,
        rows=[[ref("P0_0"), ref("P0_1")]],
        access=[(ref("SA0"), ref("EA0"))],
        drop_off="end",
        pick_up="start",
        heading=0.0,
    )


def test_the_sides_can_be_swapped() -> None:
    env = Environment()
    env.layout.set_network(Explicit(lane_graph(1, 2, "loop"), zones=lane_zones(1, 2, "lane")))
    swapped = swapped_area(env)
    env.activate()
    assert swapped.lanes()[0].zone.id == "lane:0"
    assert ids(swapped.approach(swapped.position(0, 0), "drop_off")) == ["EA0", "P0_1", "P0_0"]
    assert ids(swapped.approach(swapped.position(0, 0), "pick_up")) == ["SA0", "P0_0"]


def test_two_areas_over_the_same_nodes_are_refused_at_activation() -> None:
    env = Environment()
    lane_world(env, rows=1, columns=2)
    swapped_area(env)
    with pytest.raises(LayoutError, match=r"'AREA', row 0: node SA0 is a node of StagingArea 'SWAPPED', row 0 too"):
        env.activate()


def test_an_area_over_another_areas_node_made_once_the_layout_is_prepared_is_refused() -> None:
    env = Environment()
    lane_world(env, rows=1, columns=2)
    env.layout.prepare()
    with pytest.raises(LayoutError, match=r"'LATE', row 0: node SA0 is a node of StagingArea 'AREA', row 0 too"):
        swapped_area(env, "LATE")


def test_reachable_with_a_position_between_occupied_reserved_or_only_the_target() -> None:
    area = prepared().area
    target = area.position(0, 2)
    assert area.reachable(target, "start") and area.reachable(target, "end")
    create_pallet(area.position(0, 1), SKU_A)  # between the start and the target
    assert not area.reachable(target, "start") and area.reachable(target, "end")
    area.position(0, 3).reserve(FakeMission("mission-7"))  # between the end and the target
    assert area.position(0, 3).state is PositionState.RESERVED
    assert not area.reachable(target, "end")
    create_pallet(target, SKU_A)  # only the target occupied: reachable
    alone = area.position(1, 2)
    create_pallet(alone, SKU_A)
    assert area.reachable(alone, "start") and area.reachable(alone, "end")
    assert area.reachable(area.position(1, 0), "start") and area.reachable(area.position(1, 3), "end")
    assert not area.reachable(area.position(1, 3), "start")
    with pytest.raises(ValueError, match="side must be"):
        area.reachable(alone, "middle")  # type: ignore[arg-type]


def test_lane_conflict_for_a_staging_area_that_drops_off_at_the_end() -> None:
    """With ``drop_off="end"`` a drop-off enters the row from its end: a drop-off to a position nearer the end than a
    reserved one lies on that mission's path (``lane_conflict``), and one beyond it is blocked (``lane_blocked``)."""
    env = Environment()
    ref = env.layout.node
    chain = ["A", "P0", "P1", "P2", "B"]
    nodes = {name: Node(name, float(x), 0.0) for x, name in enumerate(chain)}
    arcs = [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in zip(chain, chain[1:])]
    members = [*chain, *zip(chain, chain[1:])]
    env.layout.set_network(
        Explicit(
            LayoutGraph(list(nodes.values()), arcs),
            zones={"lane": {"members": members, "capacity": 1, "hold_back": True}},
        )
    )
    area = StagingArea(
        env=env,
        name="ROW",
        rows=[[ref("P0"), ref("P1"), ref("P2")]],
        access=[(ref("A"), ref("B"))],
        drop_off="end",
        pick_up="start",
    )
    env.layout.prepare()
    agv = AGV(env=env, agv_type=LANE_TYPE, agv_id="v0", initial_node=ref("A"))
    area.position(0, 1).reserve(FakeMission("mission-0"))  # a drop-off confirmed at column 1, entered from the end
    assert area.check_reachable(area.position(0, 2), agv, "drop_off") == "lane_conflict"
    assert area.check_reachable(area.position(0, 0), agv, "drop_off") == "lane_blocked"


def test_check_reachable_names_lane_blocked_and_lane_conflict() -> None:
    world = prepared()
    area, agv = world.area, world.vehicles["B-0"]
    assert "lane_blocked" in control.RULES and "lane_conflict" in control.RULES
    # row 0: a drop-off confirmed at column 2 from the start side
    area.position(0, 2).reserve(FakeMission("mission-0"))
    assert area.check_reachable(area.position(0, 3), agv, "drop_off") == "lane_blocked"
    assert area.check_reachable(area.position(0, 1), agv, "drop_off") == "lane_conflict"
    assert area.check_reachable(area.position(0, 0), agv, "drop_off") == "lane_conflict"
    # row 1: a pick-up confirmed at column 1 from the end side, whose path crosses columns 3 and 2
    taken = area.position(1, 1)
    create_pallet(taken, SKU_A)
    taken.reserve_exit(FakeMission("mission-1"))
    state = world.env.entities.snapshot()["AREA"]
    assert (state["reserved"], state["exits"]) == ({"AREA/2": "mission-0"}, {"AREA/5": "mission-1"})
    assert area.check_reachable(area.position(1, 0), agv, "drop_off") is None
    assert area.check_reachable(area.position(1, 2), agv, "drop_off") == "lane_blocked"
    create_pallet(area.position(1, 3), SKU_A)
    assert area.check_reachable(area.position(1, 3), agv, "pick_up") is None  # its own pallet, from the end side
    assert area.check_reachable(area.position(1, 1), agv, "pick_up") == "lane_blocked"  # (1, 3) is in the way
    # row 2: a drop-off confirmed at column 0 blocks the row from the start side; its own position stays reachable
    area.position(2, 0).reserve(FakeMission("mission-2"))
    assert area.check_reachable(area.position(2, 0), agv, "pick_up") is None
    assert area.check_reachable(area.position(2, 3), agv, "drop_off") == "lane_blocked"
    # a pallet without an exit reservation conflicts with nothing; a drop-off confirmed beyond a position does
    world2 = prepared()
    area2 = world2.area
    create_pallet(area2.position(2, 2), SKU_A)
    assert area2.check_reachable(area2.position(2, 1), agv, "drop_off") is None
    area2.position(2, 3).reserve(FakeMission("mission-3"))
    assert area2.check_reachable(area2.position(2, 1), agv, "drop_off") == "lane_conflict"
    # an exit reservation from the end side: a drop-off before it from the start side does not cross its path
    other = prepared(rows=1).area
    held = other.position(0, 2)
    create_pallet(held, SKU_A)
    held.reserve_exit(FakeMission("mission-4"))
    assert other.check_reachable(other.position(0, 1), agv, "drop_off") is None


def test_the_services_take_the_base_time_and_are_not_exclusive() -> None:
    world = prepared()
    area, agv = world.area, world.vehicles["B-0"]
    position = area.position(0, 0)
    pallet = create_pallet(position, SKU_A)
    assert area.service(position, pallet, agv, "pick_up") == Service()
    assert area.service_time(LANE_TYPE, position, "drop_off") == 0.0
    assert area.service_lock(position) is None


def test_the_service_nodes_contain_the_access_nodes_and_the_junctions() -> None:
    world = prepared(rows=2, columns=2)
    expected = {"SA0", "P0_0", "P0_1", "EA0", "SJ0", "EJ0", "SA1", "P1_0", "P1_1", "EA1", "SJ1", "EJ1"}
    assert set(ids(world.area.service_nodes())) == expected
    world.env.activate()
    fleet = world.fleets["B"]
    assert expected <= set(ids(fleet.service_nodes)) and {"SRC", "SNK"} <= set(ids(fleet.service_nodes))


# --- the lane declaration --------------------------------------------------------------------------------------------


def one_row(
    env: Environment,
    *,
    zone: dict[str, Any] | None = None,
    zones: dict[str, Any] | None = None,
    branch: bool = False,
    one_way: bool = False,
    fleet_first: bool = False,
) -> StagingArea:
    """One row ``A, P0, P1, B`` of two positions between the junctions ``J`` and ``K``, with a vehicle on ``X`` beyond
    ``J``; `zone` changes the lane zone ``lane`` (members ``A, P0, P1, B`` and the three segments, capacity 1,
    hold-back), `zones` adds zones; `branch` joins a node ``Y`` to ``A``, `one_way` makes ``P0 -> P1`` one-way; the
    fleet is built before the area when `fleet_first`."""
    names = {"X": -1.0, "J": 0.0, "A": 1.0, "P0": 2.0, "P1": 3.0, "B": 4.0, "K": 5.0}
    nodes = {name: Node(name, x, 0.0) for name, x in names.items()}
    pairs = [("X", "J"), ("J", "A"), ("A", "P0"), ("P0", "P1"), ("P1", "B"), ("B", "K")]
    arcs = [Arc(nodes[a], nodes[b], bidirectional=not (one_way and a == "P0")) for a, b in pairs]
    if branch:
        nodes["Y"] = Node("Y", 1.0, 1.0)
        arcs.append(Arc(nodes["A"], nodes["Y"], bidirectional=True))
    declared = {
        "lane": {
            "members": ["A", "P0", "P1", "B", ("A", "P0"), ("P0", "P1"), ("P1", "B")],
            "capacity": 1,
            "hold_back": True,
            **(zone or {}),
        },
        **(zones or {}),
    }
    env.layout.set_network(Explicit(LayoutGraph(list(nodes.values()), arcs), zones=declared))
    ref = env.layout.node

    def fleet() -> None:
        agv = AGV(env=env, agv_type=LANE_TYPE, agv_id="v0", initial_node=ref("X"))
        Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])

    if fleet_first:
        fleet()
    area = StagingArea(env=env, name="ROW", rows=[[ref("P0"), ref("P1")]], access=[(ref("A"), ref("B"))])
    if not fleet_first:
        fleet()
    return area


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"zone": {"members": ["P0", "P1", ("P0", "P1")]}}, "leaves out the row's nodes A, B"),
        ({"zone": {"capacity": 2}}, "zone 'lane' has capacity 2"),
        ({"zone": {"hold_back": False}}, "zone 'lane' has no hold_back"),
        ({"zone": {"members": ["J", "A", "P0", "P1", "B"]}}, r"members outside the row: J;"),
        ({"zone": {"members": ["A", "P0", "P1", "B", ("J", "A")]}}, r"members outside the row: \(A, J\)"),
        ({"zone": {"members": ["X"]}}, "no zone covers the row's nodes A, P0, P1, B"),
        ({"zones": {"other": {"members": ["P1"], "capacity": 1}}}, r"2 zones cover the row \('lane', 'other'\)"),
        ({"zones": {"other": {"members": [("J", "A")], "capacity": 1}}}, r"2 zones cover the row \('lane', 'other'\)"),
        ({"branch": True}, "access node A must have exactly two neighbours.*it has 3: J, P0, Y"),
        ({"one_way": True}, "P0 and P1 must be joined by arcs in both directions; there is no arc P1 -> P0"),
    ],
)
@pytest.mark.parametrize("fleet_first", [False, True])
def test_activation_refuses_a_row_that_is_not_a_lane(options: dict[str, Any], message: str, fleet_first: bool) -> None:
    env = Environment()
    seen: list[Any] = []
    env.bus.subscribe(seen.append, "*")
    one_row(env, fleet_first=fleet_first, **options)
    env.layout.prepare()  # the layout itself accepts it
    with pytest.raises(LayoutError, match=f"StagingArea 'ROW', row 0: .*{message}"):
        env.activate()
    assert not env.activated and all(event.ordinal is None for event in seen)  # the run has no first event
    with pytest.raises(RuntimeError):
        _ = env.initial_state


@pytest.mark.parametrize(
    ("zone", "message"), [("none", "no zone covers"), ("positions", "leaves out the row's nodes SA0, EA0")]
)
def test_activation_refuses_the_lane_worlds_without_a_zone_over_the_access_nodes(zone: str, message: str) -> None:
    env = Environment()
    seen: list[Any] = []
    env.bus.subscribe(seen.append, "*")
    lane_world(env, zone=zone)  # type: ignore[arg-type]
    with pytest.raises(LayoutError, match=f"StagingArea 'AREA', row 0: .*{message}"):
        env.activate()
    assert not env.activated and all(event.ordinal is None for event in seen)  # the run has no first event


def test_an_end_access_node_without_a_junction_is_refused() -> None:
    env = Environment()
    nodes = {name: Node(name, x, 0.0) for name, x in (("J", 0.0), ("A", 1.0), ("P0", 2.0), ("B", 3.0))}
    arcs = [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in (("J", "A"), ("A", "P0"), ("P0", "B"))]
    zones = {"lane": {"members": ["A", "P0", "B"], "capacity": 1, "hold_back": True}}
    env.layout.set_network(Explicit(LayoutGraph(list(nodes.values()), arcs), zones=zones))
    ref = env.layout.node
    StagingArea(env=env, name="ROW", rows=[[ref("P0")]], access=[(ref("A"), ref("B"))], heading=0.0)
    with pytest.raises(LayoutError, match="access node B must have exactly two neighbours.*it has 1: P0"):
        env.activate()


def test_a_junction_inside_the_area_is_refused() -> None:
    """Two rows whose access nodes are joined: the neighbour of ``A0`` beside its row end is ``A1``, a node of the
    area."""
    env = Environment()
    world_nodes = {}
    arcs = []
    for row in range(2):
        chain = [(f"J{row}", 0.0), (f"A{row}", 1.0), (f"P{row}", 2.0), (f"B{row}", 3.0), (f"K{row}", 4.0)]
        for name, x in chain:
            world_nodes[name] = Node(name, x, 2.0 * row)
        arcs += [Arc(world_nodes[a], world_nodes[b], bidirectional=True) for (a, _), (b, _) in zip(chain, chain[1:])]
    arcs.append(Arc(world_nodes["A0"], world_nodes["A1"], bidirectional=True))
    graph = LayoutGraph(list(world_nodes.values()), arcs)
    zones = {
        f"lane{row}": {"members": [f"A{row}", f"P{row}", f"B{row}"], "capacity": 1, "hold_back": True} for row in (0, 1)
    }
    env.layout.set_network(Explicit(graph, zones=zones))
    ref = env.layout.node
    StagingArea(
        env=env,
        name="AREA",
        rows=[[ref("P0")], [ref("P1")]],
        access=[(ref("A0"), ref("B0")), (ref("A1"), ref("B1"))],
        heading=0.0,
    )
    with pytest.raises(
        LayoutError, match="row 0: access node A0 must have exactly two neighbours.*it has 3: A1, J0, P0"
    ):
        env.activate()


def test_a_position_joined_to_another_row_is_refused() -> None:
    """The lane world with a two-way arc between ``P0_1`` and ``P1_1``: a vehicle could go from one row into the other
    beside their access nodes, so the row is refused at activation."""
    env = Environment()
    lane_world(env)
    graph = lane_graph(3, 4, "loop")
    nodes = {node.id: node for node in graph.nodes}
    arcs = {id(arc): arc for node in graph.nodes for _, arc in graph.outgoing(node)}
    joined = [*arcs.values(), Arc(nodes["P0_1"], nodes["P1_1"], bidirectional=True)]
    env.layout.set_network(Explicit(LayoutGraph(graph.nodes, joined), zones=lane_zones(3, 4, "lane")))
    with pytest.raises(
        LayoutError, match="'AREA', row 0: position node P0_1 is joined to P1_1, a node of row 1 of the area"
    ):
        env.activate()


def two_areas(env: Environment, *, joined: str) -> None:
    """Two areas of one row of one position, ``WEST`` (``A0, P, B0``) and ``EAST`` (``A1, Q, B1``). `joined` is
    ``"access"``: one chain ``J, A0, P, B0, A1, Q, B1, K``, where each area's junction is an access node of the other;
    or ``"positions"``: two rows between their own junctions, one above the other, with an arc between ``P`` and
    ``Q``."""
    if joined == "access":
        chain = ["J", "A0", "P", "B0", "A1", "Q", "B1", "K"]
        nodes = {name: Node(name, float(x), 0.0) for x, name in enumerate(chain)}
        arcs = [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in zip(chain, chain[1:])]
    else:
        nodes, arcs = {}, []
        for row, names in enumerate((["J0", "A0", "P", "B0", "K0"], ["J1", "A1", "Q", "B1", "K1"])):
            nodes.update({name: Node(name, float(x), 2.0 * row) for x, name in enumerate(names)})
            arcs += [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in zip(names, names[1:])]
        arcs.append(Arc(nodes["P"], nodes["Q"], bidirectional=True))
    zones = {
        f"lane-{name}": {"members": [*row, *zip(row, row[1:])], "capacity": 1, "hold_back": True}
        for name, row in (("west", ["A0", "P", "B0"]), ("east", ["A1", "Q", "B1"]))
    }
    env.layout.set_network(Explicit(LayoutGraph(list(nodes.values()), arcs), zones=zones))
    ref = env.layout.node
    StagingArea(env=env, name="WEST", rows=[[ref("P")]], access=[(ref("A0"), ref("B0"))], heading=0.0)
    StagingArea(env=env, name="EAST", rows=[[ref("Q")]], access=[(ref("A1"), ref("B1"))], heading=0.0)


@pytest.mark.parametrize(
    ("joined", "west", "east"),
    [
        (
            "access",
            "'WEST', row 0: the junction A1 of access node B0 is a node of StagingArea 'EAST', row 0",
            "'EAST', row 0: the junction B0 of access node A1 is a node of StagingArea 'WEST', row 0",
        ),
        (
            "positions",
            "'WEST', row 0: position node P is joined to Q, a node of StagingArea 'EAST', row 0",
            "'EAST', row 0: position node Q is joined to P, a node of StagingArea 'WEST', row 0",
        ),
    ],
)
def test_rows_of_two_areas_joined_are_refused(joined: str, west: str, east: str) -> None:
    """Each area checks its rows against the rows of the areas resolved before it: at activation the first to resolve
    its lanes refuses, and so does either area asked first once the layout is prepared."""
    env = Environment()
    two_areas(env, joined=joined)
    with pytest.raises(LayoutError, match=west):
        env.activate()
    later = Environment()
    two_areas(later, joined=joined)
    later.layout.prepare()
    area = later.entities.get("EAST")
    assert isinstance(area, StagingArea)
    with pytest.raises(LayoutError, match=east):
        area.lanes()


def test_the_lanes_are_pending_until_the_layout_is_prepared() -> None:
    env = Environment()
    world = lane_world(env, rows=1, columns=2)
    area = world.area
    for read in (area.lanes, area.service_nodes, lambda: area.position(0, 0).node, lambda: area.lane(0)):
        with pytest.raises(LayoutNotReady):
            read()
    env.layout.prepare()
    assert ids(area.lanes()[0].nodes) == ["SA0", "P0_0", "P0_1", "EA0"]
    assert area.lanes() is area.lanes()  # resolved once


def test_an_area_built_after_preparation_is_checked_at_once() -> None:
    env = Environment()  # no other area over the row: a node belongs to one staging area
    zones = lane_zones(1, 2, "lane")
    zones["lane:0"]["capacity"] = 2
    env.layout.set_network(Explicit(lane_graph(1, 2, "loop"), zones=zones))
    env.layout.prepare()
    ref = env.layout.node
    with pytest.raises(LayoutError, match="StagingArea 'LATE', row 0: zone 'lane:0' has capacity 2"):
        StagingArea(env=env, name="LATE", rows=[[ref("P0_0"), ref("P0_1")]], access=[(ref("SA0"), ref("EA0"))])
    assert [entity.id for entity in env.entities.live() if entity.kind == "staging_area"] == []
    good = Environment()
    good.layout.set_network(Explicit(lane_graph(1, 2, "loop"), zones=lane_zones(1, 2, "lane")))
    good.layout.prepare()
    ref = good.layout.node
    late = StagingArea(env=good, name="LATE", rows=[[ref("P0_0"), ref("P0_1")]], access=[(ref("SA0"), ref("EA0"))])
    assert ids(late.lanes()[0].nodes) == ["SA0", "P0_0", "P0_1", "EA0"] and late.position(0, 1).node.id == "P0_1"
    with pytest.raises(LayoutError, match="node objects|handles"):
        StagingArea(env=good, name="BAD", rows=[[Node("P0_0", 2.0, 0.0)]], access=[(ref("SA0"), ref("EA0"))])  # type: ignore[list-item]
    good.activate()


def test_two_handles_of_one_node_are_refused() -> None:
    """Two lanes that meet: the last vertex of ``L`` and the first of ``M`` are distinct handles of one intersection
    node. An area whose positions name both is refused by preparation, and when it is built once the layout is
    prepared."""

    def network() -> tuple[Environment, list[Any]]:
        env = Environment()
        vertex = lambda name, x, y: {"id": name, "position": [x, y, 0]}  # noqa: E731
        env.layout.set_network(
            Lanes(
                {
                    "L": {"vertices": [vertex("a", 0, 0), vertex("b", 10, 0)]},
                    "M": {"vertices": [vertex("a", 10, 0), vertex("b", 10, 10), vertex("c", 20, 10)]},
                }
            )
        )
        refs = [
            env.layout.node_at(Address({"kind": "lane_vertex", "lane": lane, "vertex": name}))
            for lane, name in (("L", "a"), ("L", "b"), ("M", "a"), ("M", "b"), ("M", "c"))
        ]
        assert refs[1] != refs[2]
        return env, refs

    def build(env: Environment, refs: list[Any], *, alias: str) -> StagingArea:
        a, b, m, c, d = refs
        if alias == "positions":  # two positions on one node
            return StagingArea(env=env, name="AREA", rows=[[b, m]], access=[(a, c)], heading=0.0)
        return StagingArea(env=env, name="AREA", rows=[[b, c]], access=[(m, d)], heading=0.0)  # a position, an access

    for alias in ("positions", "across"):
        env, refs = network()
        build(env, refs, alias=alias)
        with pytest.raises(LayoutError, match="'AREA'.*resolve to one node"):
            env.layout.prepare()
        env, refs = network()
        env.layout.prepare()
        with pytest.raises(LayoutError, match="'AREA'.*resolve to one node"):
            build(env, refs, alias=alias)
        assert all(entity.kind != "staging_area" for entity in env.entities.live())


# --- arguments -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"rows": []}, "at least one row"),
        ({"rows": [[]]}, "same number of columns, at least one"),
        ({"rows": [["P0", "P1"], ["Q0"]]}, "same number of columns"),
        ({"access": []}, "one \\(start, end\\) pair of nodes per row"),
        ({"access": [("A", "B", "J")]}, "one \\(start, end\\) pair"),
        ({"rows": [["P0", "P0"]]}, "distinct"),
        ({"access": [("A", "P0")]}, "distinct"),
        ({"drop_off": "middle"}, "drop_off must be 'start' or 'end'"),
        ({"pick_up": "middle"}, "pick_up must be 'start' or 'end'"),
        ({"drop_off": "end"}, "different sides"),
        ({"pitch": (0.0, 1.0)}, "pitch must be two numbers finite and positive"),
        ({"pitch": (1.0, math.nan)}, "pitch"),
        ({"pitch": (1.0,)}, "pitch"),
        ({"pitch": 1.0}, "pitch"),
        ({"pitch": (True, 1.0)}, "pitch"),
        ({"margin": (-0.25, 0.0)}, "margin must be two numbers finite and at least 0"),
        ({"margin": (0.0, math.inf)}, "margin"),
        ({"heading": math.nan}, "heading"),
        ({"heading": "north"}, "heading"),
    ],
)
def test_invalid_arguments_raise(changes: dict[str, Any], message: str) -> None:
    env = Environment()
    names = ("J", "A", "P0", "P1", "Q0", "B")
    env.layout.set_network(Explicit(LayoutGraph([Node(name, float(i), 0.0) for i, name in enumerate(names)], [])))
    options: dict[str, Any] = {"rows": [["P0", "P1"]], "access": [("A", "B")], **changes}
    options["rows"] = [[env.layout.node(name) for name in row] for row in options["rows"]]
    options["access"] = [tuple(env.layout.node(name) for name in pair) for pair in options["access"]]
    with pytest.raises(ValueError, match=message):
        StagingArea(env=env, name="AREA", **options)
    assert env.entities.live() == ()


# --- layout ----------------------------------------------------------------------------------------------------------


def grid_layout(grid: list[list[tuple[float, float]]], **options: Any) -> Environment:
    """An area whose position at row ``r`` and column ``c`` is the node ``P{r}_{c}`` at ``grid[r][c]``, with access
    nodes far from it and no arc (the outline reads the positions only)."""
    env = Environment()
    nodes = [Node(f"P{row}_{column}", x, y) for row, points in enumerate(grid) for column, (x, y) in enumerate(points)]
    for row in range(len(grid)):
        nodes += [Node(f"A{row}", -100.0 - row, 50.0), Node(f"B{row}", 100.0 + row, 50.0)]
    env.layout.set_network(Explicit(LayoutGraph(nodes, [])))
    ref = env.layout.node
    StagingArea(
        env=env,
        name="AREA",
        rows=[[ref(f"P{row}_{column}") for column in range(len(points))] for row, points in enumerate(grid)],
        access=[(ref(f"A{row}"), ref(f"B{row}")) for row in range(len(grid))],
        **options,
    )
    return env


def placement(env: Environment) -> Any:
    return env.layout.prepare().bundle["resolved"]["placements"]["AREA"]


def test_the_outline_of_a_2_by_3_area() -> None:
    grid = [[(x, y) for x in (1.0, 2.25, 3.5)] for y in (0.0, 0.75)]
    env = grid_layout(grid, pitch=(1.25, 0.75), margin=(0.25, 0.125))
    bundle = env.layout.prepare().bundle
    assert bundle.schema_version == "1.2" and bundle["algorithms"]["auto"] == "layered-v3"
    target = bundle["targets"]["AREA"]
    assert dict(target)["kind"] == "staging_area"
    assert target["node_ids"] == ("P0_0", "P0_1", "P0_2", "P1_0", "P1_1", "P1_2", "A0", "B0", "A1", "B1")
    corners = [(corner[0], corner[1]) for corner in target["outline"]]
    assert corners == [(0.125, -0.5), (4.375, -0.5), (4.375, 1.25), (0.125, 1.25)]  # along 0.125 to 4.375, across
    found = bundle["resolved"]["placements"]["AREA"]
    assert tuple(found["position"]) == (2.25, 0.375, 0.0) and found["rotation"] == 0.0
    assert dict(found["footprint"]) == {"width": 4.25, "depth": 1.75, "height": 0.0}
    bundle.check()
    assert LayoutBundle.from_dict(bundle.to_dict()).full_hash == bundle.full_hash


def test_the_heading_runs_from_position_0_0_to_the_last_column_of_row_0() -> None:
    unit = {"pitch": (1.0, 1.0), "margin": (0.0, 0.0)}
    assert placement(grid_layout([[(0.0, 0.0), (-1.0, 0.0)]], **unit))["rotation"] == 180.0  # westwards
    assert placement(grid_layout([[(0.0, 0.0), (0.0, 1.0)]], **unit))["rotation"] == 90.0  # northwards
    assert placement(grid_layout([[(0.0, 0.0), (0.0, -1.0)]], **unit))["rotation"] == 270.0  # southwards
    assert placement(grid_layout([[(0.0, 0.0), (1.0, 1.0)]], **unit))["rotation"] == pytest.approx(45.0)
    # rows of one column side by side along x, running southwards: the rows lie to the left of the heading
    found = placement(grid_layout([[(0.0, 0.0)], [(1.0, 0.0)], [(2.0, 0.0)]], heading=270.0, **unit))
    assert found["rotation"] == 270.0 and tuple(found["position"]) == (1.0, 0.0, 0.0)
    assert dict(found["footprint"]) == {"width": 1.0, "depth": 3.0, "height": 0.0}


def test_an_area_of_one_column_needs_a_heading() -> None:
    with pytest.raises(LayoutError, match="'AREA'.*one column.*heading"):
        grid_layout([[(0.0, 0.0)], [(0.0, 1.0)]]).layout.prepare()
    assert placement(grid_layout([[(0.0, 0.0)], [(0.0, 1.0)]], heading=0.0))["rotation"] == 0.0


def test_a_tiny_negative_heading_gives_the_outline_of_heading_0() -> None:
    heading = math.degrees(math.atan2(-1.1e-16, 1.0))  # % 360 rounds to 360.0
    grid = [[(0.0, 0.0)], [(0.0, 1.0)]]
    tiny = grid_layout(grid, heading=heading).layout.prepare().bundle
    zero = grid_layout(grid, heading=0.0).layout.prepare().bundle
    assert tiny["targets"]["AREA"]["outline"] == zero["targets"]["AREA"]["outline"]
    assert tiny["resolved"]["placements"]["AREA"]["rotation"] == 0.0


def test_an_area_whose_row_0_ends_coincide_needs_a_heading() -> None:
    env = grid_layout([[(0.0, 0.0), (1.0, 0.0), (0.0, 0.0)]])
    with pytest.raises(LayoutError, match=r"positions \(0, 0\) and \(0, last\) are at one point"):
        env.layout.prepare()


# --- recorded state --------------------------------------------------------------------------------------------------


def test_pallets_created_before_activation_replay_with_the_recorded_state(tmp_path: Path) -> None:
    env = Environment(debug=True)
    path = tmp_path / "staging.simtrace"
    TraceRecorder(env, path)
    replay = FullReplay(env)
    invariants = PalletInvariants(env)
    world = lane_world(env, fleets={"B": ("SRC",)})
    area = world.area
    first = create_pallet(area.position(0, 1), SKU_A)
    second = create_pallet(area.position(2, 3), SKU_A, tags={"order": 7})
    env.activate()
    fleet, agv = world.fleets["B"], world.vehicles["B-0"]
    pallet = world.source.positions[0].pallet
    assert pallet is not None
    mission = fleet.assign(pallet, world.sink.positions[0], agv)
    with env:
        env.run()
    assert mission.concluded_at == 2.0 + 7.0 + 2.0 + 1.0 + 1.0  # around the area by the road below it
    assert replay.of(MissionConcluded) and invariants.checked > 0
    expected = {"capacity": 12, "rows": 3, "columns": 4, "drop_off": "start", "pick_up": "end"}
    live = env.entities.snapshot()["AREA"]
    assert live["$kind"] == "staging_area" and {key: live[key] for key in expected} == expected
    assert live["pallets"] == {"AREA/1": first.id, "AREA/11": second.id} and live["skus"] == {
        "AREA/1": "A",
        "AREA/11": "A",
    }
    assert live["reserved"] == live["exits"] == {}
    initial = Trace.open(path).state_at((0.0, -1))["AREA"]
    assert {key: initial[key] for key in expected} == expected
    assert dict(initial["pallets"]) == {"AREA/1": first.id, "AREA/11": second.id}
    for event in replay.events:  # constants: no delta writes them
        assert all(op[2] not in expected for op in event.deltas.ops if op[1] == "AREA")


@pytest.mark.parametrize("aisles", ["loop", "two_way", "crossing"])
@pytest.mark.parametrize("controller", ["reservation", "free"])
def test_the_lane_worlds_run_a_transfer_around_the_area(aisles: str, controller: str) -> None:
    env = Environment(debug=True)
    replay = FullReplay(env)
    world = lane_world(env, aisles=aisles, controller=controller, fleets={"B": ("SRC",)})  # type: ignore[arg-type]
    env.activate()
    assert len(world.area.lanes()) == 3 and all(len(lane.junctions) == 2 for lane in world.area.lanes())
    graph = env.layout.prepare().network.graph
    junction = world.node("SJ1")
    around = {node.id for node in graph.nodes if junction in graph.neighbors(node)} | set(
        ids(graph.neighbors(junction))
    )
    assert around == {"SJ0", "SJ2", "SA1"} | ({"SF1"} if aisles == "crossing" else set())
    pallet = world.source.positions[0].pallet
    assert pallet is not None
    mission = world.fleets["B"].assign(pallet, world.sink.positions[0], world.vehicles["B-0"])
    env.run()
    assert mission.concluded_at == 13.0 and replay.of(MissionConcluded)


@pytest.mark.parametrize("aisles", ["loop", "two_way", "crossing"])
def test_the_aisles_of_the_lane_worlds_run_as_their_style_says(aisles: str) -> None:
    graph = lane_graph(3, 4, aisles)  # type: ignore[arg-type]
    by_id = {node.id: node for node in graph.nodes}

    def ways(a: str, b: str) -> tuple[bool, bool]:
        return graph.arc_between(by_id[a], by_id[b]) is not None, graph.arc_between(by_id[b], by_id[a]) is not None

    both, up = (True, True), (True, False)
    for side in ("S", "E"):
        aisle = [f"{side}B", f"{side}J0", f"{side}J1", f"{side}J2", f"{side}T"]
        for a, b in zip(aisle, aisle[1:]):
            assert ways(a, b) == (both if aisles == "two_way" else up), (a, b)
        for row in range(3):
            assert ways(f"{side}J{row}", f"{side}A{row}") == both
        back = [f"{side}T", f"{side}RT", f"{side}R2", f"{side}R1", f"{side}R0", f"{side}RB", f"{side}B"]
        if aisles == "two_way":
            assert not any(name in by_id for name in back[1:-1])
        else:
            for a, b in zip(back, back[1:]):
                assert ways(a, b) == up, (a, b)
        for row in range(3):
            feeder = f"{side}F{row}"
            if aisles == "crossing":
                assert ways(f"{side}R{row}", feeder) == ways(feeder, f"{side}J{row}") == up
            else:
                assert feeder not in by_id
    for a, b in (("SB", "EB"), ("ST", "ET"), ("SRC", "SB"), ("SNK", "EB"), ("SA0", "P0_0"), ("P0_3", "EA0")):
        assert ways(a, b) == both, (a, b)


def test_a_staging_area_is_built_before_activation() -> None:
    env = Environment()
    world = lane_world(env)
    env.activate()
    ref = env.layout.node
    with pytest.raises(RuntimeError, match="StagingArea: a staging area is built before activation"):
        StagingArea(env=env, name="late", rows=[[ref("P0_0")]], access=[(ref("SA0"), ref("EA0"))])
    assert world.area.rows == 3


@pytest.mark.parametrize("controller", ["reservation", "free"])
@pytest.mark.parametrize("late", [False, True])
def test_a_staging_area_built_in_an_activation_callback_is_known_to_the_fleets_or_refused(
    late: bool, controller: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The callback runs before the traffic controller and the fleets read the rows, or, `late`, after it."""
    env = Environment()
    builders: list[Callable[[], StagingArea]] = []

    def postponed(**options: Any) -> None:
        builders.append(partial(StagingArea, **options))
        if not late:
            env.on_activate(builders[0])

    monkeypatch.setattr("tests.intralogistics.lane_support.StagingArea", postponed)
    world = lane_world(env, controller=controller)
    if late:
        env.on_activate(builders[0])
        with pytest.raises(RuntimeError, match="'AREA': the traffic controller or a fleet has read the rows"):
            env.activate()
    else:
        env.activate()
        assert [len(fleet.executor.lanes) for fleet in world.fleets.values()] == [18, 18]
