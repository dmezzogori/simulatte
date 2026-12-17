"""The layout kinds of schema 1.2 (stand, rack, staging area, dock, production line): outlined placement, the
bundle's schema version and ``layered-v3``.

The tests use no component class of these kinds: the targets and bundles here are built by hand, and the entities
of the two layout tests are fixtures whose kind is set to one of these kinds after they are attached.
"""

from __future__ import annotations

import json
import math
from typing import ClassVar

import pytest

from simulatte import Environment, Layout
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.layout import Explicit, Lanes, LayoutBundle, LayoutError, binding
from simulatte.layout.auto import NetworkGeometry, TargetMetadata, auto_algorithm, auto_layout, outline_box
from simulatte.layout.binding import ComponentKind, node_input, register_kind
from simulatte.layout.bundle import reresolve_presentation
from simulatte.layout.identity import AUTO_ALGORITHMS, hashes, layout_hash
from simulatte.layout.kinds import KINDS_1_2, PLACEMENTS
from simulatte.layout.layers import FileLayer, resolve_layers
from simulatte.layout.topology import StaticTopology
from simulatte.layout.types import Point, placement_defaults
from simulatte.server import Server


def values(placements=None):
    return resolve_layers(
        (),
        FileLayer({"schema_version": "1.0", "placements": placements or {}}),
        targets={key: value["kind"] for key, value in (placements or {}).items()},
    )


LANE = ({"A": (0.0, 0.0), "B": (10.0, 0.0)}, [("A", "B")])
"""A lane from A to B, one way: B is its end."""


def place(facilities, placements=None, *, nodes=LANE[0], arcs=LANE[1]):
    targets = {key: TargetMetadata("node", graph_position=Point(*xy)) for key, xy in nodes.items()}
    geometry = NetworkGeometry.from_arcs({key: Point(*xy) for key, xy in nodes.items()}, arcs)
    return auto_layout({**targets, **facilities}, StaticTopology(), values(placements), network=geometry)


def position(result, key):
    return result.data["placements"][key].get("position")


def rack(centre_x, centre_y, side=5.0, node="B"):
    """A rack bound to `node`, outlined as a square of the given side centred at the given point."""
    outline = outline_box(Point(centre_x, centre_y), 0.0, (-side / 2, side / 2), (-side / 2, side / 2))
    return TargetMetadata("rack", node_ids=(node,), outline=outline)


# --- the tables ------------------------------------------------------------------------------------------------------


def test_the_tables_know_the_kinds_of_0_19_0():
    assert KINDS_1_2 == {"stand", "rack", "staging_area", "dock", "production_line"}
    assert {kind: PLACEMENTS[kind] for kind in KINDS_1_2} == {
        "stand": "beside",
        "production_line": "beside",
        "rack": "outlined",
        "staging_area": "outlined",
        "dock": "outlined",
    }
    assert AUTO_ALGORITHMS == ("layered-v1", "layered-v2", "layered-v3")


def test_a_truck_is_not_placeable_and_a_stand_has_the_default_footprint():
    assert "truck" not in PLACEMENTS and not placement_defaults("truck").placeable
    assert not placement_defaults("truck", explicitly_placed=True).placeable
    for kind in ("stand", "production_line"):
        defaults = placement_defaults(kind)
        assert defaults.placeable and defaults.auto_position
        assert (defaults.footprint.width, defaults.footprint.depth) == (1, 1)


# --- outline_box -----------------------------------------------------------------------------------------------------


def test_outline_box_at_heading_0_and_90_has_exact_corners():
    origin = Point(1.0, 2.0)
    assert outline_box(origin, 0, (0.0, 4.0), (-1.0, 1.0)) == (
        Point(1.0, 1.0),
        Point(5.0, 1.0),
        Point(5.0, 3.0),
        Point(1.0, 3.0),
    )
    # turned a quarter: along runs to +y, across (to the left) to -x
    assert outline_box(origin, 90, (0.0, 4.0), (-1.0, 1.0)) == (
        Point(2.0, 2.0),
        Point(2.0, 6.0),
        Point(0.0, 6.0),
        Point(0.0, 2.0),
    )
    assert outline_box(origin, 180, (0.0, 4.0), (-1.0, 1.0)) == (
        Point(1.0, 3.0),
        Point(-3.0, 3.0),
        Point(-3.0, 1.0),
        Point(1.0, 1.0),
    )
    assert outline_box(origin, -90, (0.0, 4.0), (-1.0, 1.0))[1] == Point(0.0, -2.0)


def test_outline_box_at_a_tiny_negative_heading_is_the_box_at_heading_0():
    heading = math.degrees(math.atan2(-1.1e-16, 1.0))  # % 360 rounds to 360.0
    assert heading < 0 and heading % 360 == 360
    origin = Point(1.0, 2.0)
    assert outline_box(origin, heading, (0.0, 4.0), (-1.0, 1.0)) == outline_box(origin, 0, (0.0, 4.0), (-1.0, 1.0))


def test_outline_box_at_another_heading_keeps_the_side_lengths():
    corners = outline_box(Point(0.0, 0.0), 30, (0.0, 4.0), (0.0, 2.0))
    sides = [math.dist((a.x, a.y), (b.x, b.y)) for a, b in zip(corners, corners[1:] + corners[:1])]
    assert sides == pytest.approx([4.0, 2.0, 4.0, 2.0])
    assert corners[1].y > corners[0].y  # counter-clockwise from the heading


@pytest.mark.parametrize(
    "along, across", [((1.0, 1.0), (0.0, 1.0)), ((2.0, 1.0), (0.0, 1.0)), ((0.0, 1.0), (1.0, 0.0))]
)
def test_outline_box_needs_ranges_of_positive_length(along, across):
    with pytest.raises(LayoutError, match="positive length"):
        outline_box(Point(0.0, 0.0), 0, along, across)


def test_outline_box_beyond_float_range_is_refused():
    with pytest.raises(LayoutError, match="float64"):
        outline_box(Point(1.7e308, 0.0), 0, (0.0, 1.7e308), (0.0, 1.0))


# --- the placement ---------------------------------------------------------------------------------------------------


def test_a_rack_is_placed_at_the_centre_of_its_outline():
    result = place({"r": rack(1.875, 0.0)})
    placement = result.data["placements"]["r"]
    assert placement["position"] == (1.875, 0.0, 0.0)
    assert placement["rotation"] == 0.0
    assert dict(placement["footprint"]) == {"width": 5.0, "depth": 5.0, "height": 0.0}
    assert result.algorithm == "layered-v3"


def test_a_turned_outline_gives_the_heading_the_footprint_and_the_mean_of_its_corners():
    outline = outline_box(Point(2.0, 1.0), 90, (0.0, 6.0), (-1.0, 3.0))  # 6 m along +y, 4 m across
    result = place({"d": TargetMetadata("dock", node_ids=("B",), outline=outline)})
    placement = result.data["placements"]["d"]
    assert placement["position"] == (1.0, 4.0, 0.0)  # corners (3, 1), (3, 7), (-1, 7), (-1, 1)
    assert placement["rotation"] == 90.0
    assert dict(placement["footprint"]) == {"width": 6.0, "depth": 4.0, "height": 0.0}
    slanted = TargetMetadata(
        "staging_area",
        node_ids=("B",),
        outline=(Point(0.0, 0.0), Point(3.0, 3.0), Point(2.0, 4.0), Point(-1.0, 1.0)),
    )
    placement = place({"s": slanted}).data["placements"]["s"]
    assert placement["rotation"] == pytest.approx(45.0)
    assert placement["footprint"]["width"] == pytest.approx(math.sqrt(18)) and placement["position"][:2] == (1.0, 2.0)
    clockwise = TargetMetadata(
        "staging_area", node_ids=("B",), outline=(Point(0.0, 0.0), Point(0.0, -2.0), Point(2.0, -2.0), Point(2.0, 0.0))
    )
    assert place({"s": clockwise}).data["placements"]["s"]["rotation"] == 270.0
    west = TargetMetadata(
        "staging_area",
        node_ids=("B",),
        outline=(Point(0.0, 0.0), Point(-2.0, 0.0), Point(-2.0, -1.0), Point(0.0, -1.0)),
    )
    assert place({"s": west}).data["placements"]["s"]["rotation"] == 180.0
    below = TargetMetadata(  # a heading just below a full turn does not round up to 360
        "staging_area",
        node_ids=("B",),
        outline=(Point(0.0, 0.0), Point(1e20, -1.0), Point(1e20, -2.0), Point(0.0, -1.0)),
    )
    assert place({"s": below}).data["placements"]["s"]["rotation"] == 0.0


def test_explicit_fields_win_field_by_field():
    explicit = {"r": {"kind": "rack", "position": [50, 50, 0], "rotation": 90, "footprint": {"width": 8}}}
    result = place({"r": rack(1.875, 0.0)}, explicit)
    placement = result.data["placements"]["r"]
    assert "position" not in placement  # the explicit position is the layer above
    assert placement["rotation"] == 0.0 and dict(placement["footprint"])["depth"] == 5.0
    assert not [item for item in result.diagnostics if item.code == "placement-overlap"]
    unset = {"r": {"kind": "rack", "position": {"$unset": True}}}
    assert "position" not in place({"r": rack(1.875, 0.0)}, unset).data["placements"]["r"]


def test_a_buffer_whose_beside_position_overlaps_an_outline_is_moved_past_it():
    buffer = TargetMetadata("buffer", node_ids=("B",))
    assert position(place({"w": buffer}), "w") == (11.5, 0.0, 0.0)
    result = place({"w": buffer, "r": rack(11.5, 0.0)})
    # the rack spans x 9..14, so the buffer's 1 m box starts at 14
    assert position(result, "w") == (14.5, 0.0, 0.0)
    assert position(result, "r") == (11.5, 0.0, 0.0)
    # an explicit placement, with the same size, does the same
    explicit = {"r": {"kind": "server", "position": [11.5, 0, 0], "footprint": {"width": 5, "depth": 5}}}
    pinned = place({"w": buffer, "r": TargetMetadata("server")}, explicit)
    assert position(pinned, "w") == (14.5, 0.0, 0.0)


def test_the_grid_avoids_an_outline():
    server = TargetMetadata("server")
    free = position(place({"s": server}), "s")  # the node at A pushes the server off the origin
    result = place({"s": server, "r": rack(free[0], free[1], node="A")})
    x, y, _ = position(result, "s")
    assert (x, y) != free
    # the padded boxes (half 3.5 and half 1.5) must not overlap
    assert not (abs(x - free[0]) < 5 and abs(y - free[1]) < 5)
    assert position(result, "r") == free


def test_a_stand_and_a_production_line_are_placed_beside_their_node():
    for kind in ("stand", "production_line"):
        result = place({"p": TargetMetadata(kind, node_ids=("B",))})
        assert position(result, "p") == (11.5, 0.0, 0.0)
        assert dict(result.data["placements"]["p"]["footprint"]) == {"width": 1, "depth": 1, "height": 0}
        assert result.algorithm == "layered-v3"


def test_a_truck_gets_no_placement():
    result = place({"t": TargetMetadata("truck")})
    assert "t" not in result.data["placements"]
    assert result.algorithm == "layered-v1"


# --- the algorithm name ----------------------------------------------------------------------------------------------


def test_the_algorithm_is_v3_exactly_for_the_kinds_of_0_19_0():
    assert auto_algorithm([TargetMetadata("stand", node_ids=("A",))]) == "layered-v3"
    assert auto_algorithm([TargetMetadata("production_line", node_ids=("A",))]) == "layered-v3"
    assert auto_algorithm([rack(0, 0, node="A")]) == "layered-v3"
    mixed = [TargetMetadata("agv", size=(1, 1)), TargetMetadata("stand", node_ids=("A",)), TargetMetadata("server")]
    assert auto_algorithm(mixed) == "layered-v3"
    assert auto_algorithm([TargetMetadata("buffer", node_ids=("A",)), TargetMetadata("truck")]) == "layered-v2"
    assert auto_algorithm([TargetMetadata("agv", size=(1, 1))]) == "layered-v2"
    assert auto_algorithm([TargetMetadata("server"), TargetMetadata("truck")]) == "layered-v1"
    assert auto_algorithm([]) == "layered-v1"


def test_a_bundle_with_buffers_only_keeps_its_schema_its_algorithm_and_its_hash():
    from tests.layout.test_vehicle_size import PINNED_BOUND, hash_triple, simple

    bundle = simple()
    assert bundle["algorithms"]["auto"] == bundle["auto"]["algorithm"] == "layered-v2"
    assert bundle.schema_version == "1.0"
    assert hash_triple(bundle) == PINNED_BOUND


# --- the target ------------------------------------------------------------------------------------------------------

SQUARE = ((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 2.0, 0.0), (0.0, 2.0, 0.0))


def test_the_target_round_trips_its_outline_as_four_points():
    target = TargetMetadata("rack", node_ids=("A",), outline=tuple(Point(x, y) for x, y, _ in SQUARE))
    assert target.to_dict() == {
        "kind": "rack",
        "explicitly_placed": False,
        "node_ids": ["A"],
        "outline": [list(corner) for corner in SQUARE],
    }
    assert TargetMetadata.from_dict(json.loads(json.dumps(target.to_dict()))) == target
    assert TargetMetadata.from_dict({"kind": "stand", "explicitly_placed": False, "node_ids": ["A"]}).kind == "stand"


@pytest.mark.parametrize(
    "metadata",
    [
        {"kind": "buffer", "node_ids": ("A",), "outline": SQUARE},  # an outline on a kind that is not outlined
        {"kind": "stand", "node_ids": ("A",), "outline": SQUARE},
        {"kind": "rack", "node_ids": ("A",)},  # missing on one that is
        {"kind": "dock", "node_ids": ("A",), "outline": SQUARE[:3]},
        {"kind": "dock", "node_ids": ("A",), "outline": SQUARE + SQUARE[:1]},
        {"kind": "dock", "node_ids": ("A",), "outline": "ABCD"},
        {"kind": "dock", "node_ids": ("A",), "outline": (1, 2, 3, 4)},
        {"kind": "dock", "node_ids": ("A",), "outline": SQUARE[:1] * 4},  # no side
        {"kind": "dock", "node_ids": ("A",), "outline": (SQUARE[0], SQUARE[0], SQUARE[2], SQUARE[3])},  # first side
        {"kind": "dock", "node_ids": ("A",), "outline": (SQUARE[0], SQUARE[1], SQUARE[1], SQUARE[3])},  # second side
        {"kind": "dock", "node_ids": ("A",), "outline": ((0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0))},
        {"kind": "dock", "node_ids": ("A",), "outline": ((0.0, 0.0, 1.0),) + SQUARE[1:]},
        {"kind": "dock", "node_ids": ("A",), "outline": ((math.inf, 0.0, 0.0),) + SQUARE[1:]},
        {"kind": "dock", "node_ids": ("A",), "outline": ((math.nan, 0.0, 0.0),) + SQUARE[1:]},
        {"kind": "dock", "node_ids": ("A",), "outline": ((True, 0.0, 0.0),) + SQUARE[1:]},
        {"kind": "dock", "node_ids": ("A",), "outline": None},
        {"kind": "stand"},  # a target of a 1.2 kind without node_ids
        {"kind": "production_line"},
        {"kind": "rack", "outline": SQUARE},
        {"kind": "agv", "outline": SQUARE},
    ],
)
def test_a_malformed_target_is_refused_by_from_dict(metadata):
    data = {"explicitly_placed": False, **metadata}
    for name in ("node_ids", "outline"):
        if isinstance(data.get(name), tuple):
            data[name] = [list(item) if isinstance(item, tuple) else item for item in data[name]]
    with pytest.raises(LayoutError):
        TargetMetadata.from_dict(data)


def test_a_malformed_outline_is_refused_by_the_constructor():
    corners = tuple(Point(x, y) for x, y, _ in SQUARE)
    for outline in (corners[:3], list(corners), SQUARE, (None,) * 4):
        with pytest.raises(LayoutError):
            TargetMetadata("dock", node_ids=("A",), outline=outline)
    with pytest.raises(LayoutError, match="outline requires"):
        TargetMetadata("buffer", node_ids=("A",), outline=corners)
    with pytest.raises(LayoutError, match="requires an outline"):
        TargetMetadata("rack", node_ids=("A",))
    with pytest.raises(LayoutError, match="requires node_ids"):
        TargetMetadata("stand")


def test_an_outline_whose_side_exceeds_float_range_is_refused():
    huge = (Point(-1.7e308, 0.0), Point(1.7e308, 0.0), Point(1.7e308, 1.0), Point(-1.7e308, 1.0))
    with pytest.raises(LayoutError, match="float64"):
        TargetMetadata("dock", node_ids=("A",), outline=huge)


def test_an_outline_written_as_2_and_as_2_point_0_hashes_alike():
    integral = {"auto": {"targets": {"r": {"outline": [[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]]}}}}
    real = json.loads(json.dumps(integral))
    real["auto"]["targets"]["r"]["outline"] = [
        [float(v) for v in corner] for corner in integral["auto"]["targets"]["r"]["outline"]
    ]
    assert layout_hash("full", integral) == layout_hash("full", real)
    top = {"targets": {"r": {"outline": [[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]]}}}
    assert layout_hash("full", top) == layout_hash(
        "full", {"targets": {"r": {"outline": [[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [2.0, 2.0, 0.0], [0.0, 2.0, 0.0]]}}}
    )


# --- the saved bundle ------------------------------------------------------------------------------------------------


def vertex(name, x, y=0):
    return {"id": name, "position": [x, y, 0]}


def model_1_1():
    """A 1.1 bundle of a small model: a lane with passing and a server."""
    env = Environment()
    layout = Layout(env)
    layout.set_network(Lanes({"L": {"vertices": [vertex("a", 0), vertex("b", 10)], "passing": True}}))
    layout.place(Server(env=env, capacity=1, name="machine"), position=Point(1, 0), rotation=0, footprint={"width": 2})
    bundle = layout.prepare().bundle
    assert bundle.schema_version == "1.1" and bundle["algorithms"]["auto"] == "layered-v1"
    return bundle


def extended(kind="stand", *, outline=None):
    """The 1.1 bundle extended by hand with a target of one of these kinds: schema 1.2 and ``layered-v3``."""
    data = model_1_1().to_dict()
    node = data["network"]["nodes"][0]["id"]
    target = {"kind": kind, "explicitly_placed": False, "node_ids": [node]}
    if outline is not None:
        target["outline"] = outline
    data["targets"]["bay"] = {**target, "explicitly_named": True}
    data["auto"]["targets"]["bay"] = target
    data["schema_version"] = "1.2"
    data["algorithms"]["auto"] = data["auto"]["algorithm"] = "layered-v3"
    return rehashed(data)


def rehashed(data):
    data.update(hashes(data))
    return data


def _set(data, path, value):
    parent = data
    for key in path[:-1]:
        parent = parent[key]
    if value is KeyError:
        del parent[path[-1]]
    else:
        parent[path[-1]] = value


@pytest.mark.parametrize(
    "kind, outline", [("stand", None), ("production_line", None), ("rack", [list(corner) for corner in SQUARE])]
)
def test_the_reader_accepts_a_1_1_bundle_extended_with_a_target_of_a_kind_of_0_19_0(kind, outline):
    bundle = LayoutBundle.from_dict(extended(kind, outline=outline))
    bundle.check()
    assert bundle.schema_version == "1.2" and bundle.reusable
    assert bundle["algorithms"]["auto"] == bundle["auto"]["algorithm"] == "layered-v3"
    assert bundle["network"]["edges"][0]["passing"] is True  # the network records are those of 1.1


@pytest.mark.parametrize(
    "mutation",
    [
        (("schema_version",), "1.1"),  # a target of the new kinds in a 1.1 bundle
        (("schema_version",), "1.0"),
        (("algorithms", "auto"), "layered-v2"),
        (("auto", "algorithm"), "layered-v2"),
        (("algorithms", "auto"), "layered-v1"),
        (("algorithms", "auto"), "layered-v4"),
        (("targets", "bay", "node_ids"), KeyError),  # a target of a 1.2 kind without node_ids
        (("auto", "targets", "bay", "node_ids"), KeyError),
        (("targets", "bay", "outline"), [list(corner) for corner in SQUARE]),  # an outline on a stand
        (("auto", "targets", "bay", "outline"), [list(corner) for corner in SQUARE]),
    ],
)
def test_the_reader_refuses_each_inconsistent_variant(mutation):
    path, value = mutation
    data = extended()
    _set(data, path, value)
    with pytest.raises(LayoutError):
        LayoutBundle.from_dict(rehashed(data))


@pytest.mark.parametrize(
    "mutation",
    [
        (("targets", "bay", "outline"), KeyError),  # missing on an outlined kind
        (("auto", "targets", "bay", "outline"), KeyError),
        (("targets", "bay", "outline"), [[0.0, 0.0, 0.0]] * 3),
        (("targets", "bay", "outline"), [[0.0, 0.0, 0.0]] * 4),
        (("auto", "targets", "bay", "outline"), [[0.0, 0.0, 0.0]] * 4),
        (("targets", "bay", "outline"), None),
        (("targets", "bay", "kind"), "buffer"),  # an outline on a kind that is not outlined
        (("targets", "bay", "kind"), "stand"),
    ],
)
def test_the_reader_refuses_a_malformed_outline(mutation):
    path, value = mutation
    data = extended("rack", outline=[list(corner) for corner in SQUARE])
    _set(data, path, value)
    with pytest.raises(LayoutError):
        LayoutBundle.from_dict(rehashed(data))


def test_a_version_after_1_2_stays_opaque():
    data = extended()
    data["schema_version"] = "1.3"
    bundle = LayoutBundle.from_dict(data)
    assert not bundle.reusable
    with pytest.raises(LayoutError, match="unsupported layout schema 1.3"):
        bundle.check()


def test_the_reader_refuses_1_2_without_a_target_of_the_new_kinds():
    data = model_1_1().to_dict()
    data["schema_version"] = "1.2"
    with pytest.raises(LayoutError, match="1.2"):
        LayoutBundle.from_dict(rehashed(data))
    data = extended()
    data["targets"]["bay"]["kind"] = data["auto"]["targets"]["bay"]["kind"] = "buffer"
    data["algorithms"]["auto"] = data["auto"]["algorithm"] = "layered-v2"
    with pytest.raises(LayoutError, match="1.2"):
        LayoutBundle.from_dict(rehashed(data))
    data["schema_version"] = "1.1"  # the same bundle as 1.1 is consistent
    LayoutBundle.from_dict(rehashed(data)).check()


def test_a_saved_1_2_bundle_read_back_with_its_layers_unchanged_is_not_reported_as_changed():
    bundle = LayoutBundle.from_dict(extended())
    result = reresolve_presentation(bundle, bundle.to_dict()["layers"]["file"])
    assert not result.requires_rerun and result.changed_paths == ()
    assert result.bundle is not None and result.bundle.schema_version == "1.2"
    assert result.bundle["algorithms"]["auto"] == "layered-v3"
    result.bundle.check()
    # the layers of the saved 1.2 bundle that name the stand give the same version
    patch = {"schema_version": "1.0", "placements": {"bay": {"kind": "stand", "visual": {"label": "Bay"}}}}
    again = reresolve_presentation(bundle, patch)
    assert again.bundle is not None and again.bundle.schema_version == "1.2"


# --- the layout of an environment ------------------------------------------------------------------------------------


class Fixture(Entity, kind="layout_fixture_1_2"):
    """A component kind known only to this test: one node field. Its kind is set after it is attached to one of the
    kinds of schema 1.2, so that the test needs none of their classes."""

    state_schema: ClassVar[StateSchema] = StateSchema({"node": FieldSpec("str")})

    def __init__(self, env, node, *, name, kind):
        self.env = env
        self._node, self._pending_node = node_input(env, node, component="Fixture", parameter="node")
        env.entities.attach(self, name=name)
        self.kind = kind  # an instance attribute: the class stays a fixture kind

    @property
    def node(self):
        return self._node

    def snapshot(self):
        return {"node": None if self._node is None else self._node.id}


def _fixture_outline(entity, nodes, geometry):
    centre = geometry.positions[nodes["node"][0]]
    return outline_box(centre, 90, (-1.0, 3.0), (-2.0, 2.0))


@pytest.fixture
def kinds(monkeypatch):
    # the real stand (simulatte.intralogistics.stand) may be registered by now: the fixture's stands replace it here
    monkeypatch.setattr(binding, "_KINDS", {k: v for k, v in binding._KINDS.items() if k not in ("stand", "rack")})
    register_kind(ComponentKind("stand", nodes=("node",), placement="beside"))
    register_kind(ComponentKind("rack", nodes=("node",), placement="outlined", outline=_fixture_outline))


def small_layout(env):
    layout = Layout(env)
    a, b = Node("A", 0, 0), Node("B", 10, 0)
    layout.set_network(Explicit(LayoutGraph([a, b], [Arc(a, b)])))
    return layout


def test_a_layout_with_a_stand_is_schema_1_2_and_layered_v3(kinds):
    env = Environment()
    layout = small_layout(env)
    Fixture(env, layout.node("B"), name="bay", kind="stand")
    bundle = layout.prepare().bundle
    assert bundle.schema_version == "1.2" and bundle["algorithms"]["auto"] == "layered-v3"
    assert dict(bundle["targets"]["bay"]) == {
        "kind": "stand",
        "explicitly_placed": False,
        "explicitly_named": True,
        "node_ids": ("B",),
    }
    assert tuple(bundle["resolved"]["placements"]["bay"]["position"]) == (11.5, 0.0, 0.0)
    bundle.check()
    saved = LayoutBundle.from_dict(json.loads(json.dumps(bundle.to_dict())))
    assert saved.full_hash == bundle.full_hash
    again = reresolve_presentation(saved, saved.to_dict()["layers"]["file"])
    assert not again.requires_rerun


def test_a_layout_with_a_rack_saves_its_outline_and_places_it_there(kinds):
    env = Environment()
    layout = small_layout(env)
    Fixture(env, layout.node("B"), name="shelf", kind="rack")
    bundle = layout.prepare().bundle
    corners = [list(corner) for corner in bundle["targets"]["shelf"]["outline"]]
    assert corners == [[12.0, -1.0, 0.0], [12.0, 3.0, 0.0], [8.0, 3.0, 0.0], [8.0, -1.0, 0.0]]
    assert corners == [list(corner) for corner in bundle["auto"]["targets"]["shelf"]["outline"]]
    placement = bundle["resolved"]["placements"]["shelf"]
    assert tuple(placement["position"]) == (10.0, 1.0, 0.0) and placement["rotation"] == 90.0
    assert dict(placement["footprint"]) == {"width": 4.0, "depth": 4.0, "height": 0.0}
    LayoutBundle.from_dict(bundle.to_dict()).check()


def test_an_outlined_component_without_a_node_is_refused_when_the_layout_is_prepared(kinds):
    env = Environment()
    layout = small_layout(env)
    probe = Fixture(env, layout.node("B"), name="bare", kind="rack")
    probe._pending_node = None  # a component whose node field holds no handle
    with pytest.raises(LayoutError, match="requires node_ids"):
        layout.prepare()
