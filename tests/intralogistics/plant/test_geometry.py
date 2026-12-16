"""The plant's geometry, computed exactly from the configuration: the staging grid, the warehouse's blocks, aisles and
slots, the placement of lines, areas and docks, for the reference plants and for one procedure over every plant."""

from __future__ import annotations

import ast
import dataclasses
import itertools
import re
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from simulatte.intralogistics import plant
from simulatte.intralogistics.plant import geometry
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.geometry import (
    AisleGeometry,
    AreaGeometry,
    Box,
    PlantGeometry,
    WarehouseDimensions,
    block_sizes,
    plant_geometry,
)
from simulatte.intralogistics.plant.sizing import DemandSummary, Targets, size
from simulatte.intralogistics.plant.validation import ConfigError, validate
from tests.intralogistics.plant.support import (
    sr01_config,
    sr01_sizing_base,
    sr03a_config,
    sr03b_config,
    sr04_config,
)

F = Fraction
INT_FIELDS = {"index", "dock", "capacity", "blocks", "spans"}
"""The fields of the geometry that hold counts or indices; every other number is a ``Fraction``."""


def leaves(value: Any, name: str = "") -> list[tuple[str, Any]]:
    """Every number of a geometry with the name of the field that holds it."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return [leaf for f in dataclasses.fields(value) for leaf in leaves(getattr(value, f.name), f.name)]
    if isinstance(value, tuple):
        return [leaf for item in value for leaf in leaves(item, name)]
    return [(name, value)]


def assert_exact(g: PlantGeometry) -> None:
    """Every coordinate and length is a ``Fraction`` (not an ``int``, not a float); counts and indices are ``int``."""
    for name, value in leaves(g):
        expected = int if name in INT_FIELDS else Fraction
        assert type(value) is expected, (name, value)


def columns(start: Fraction, margin: Fraction, pitch: Fraction) -> tuple[Fraction, ...]:
    """The column centres of a staging area, from the formula written out here."""
    return tuple(start + margin + (c - F(1, 2)) * pitch for c in range(1, 12))


# ---------------------------------------------------------------------------------------------------------------------
# The reference plants


def test_sr01_geometry() -> None:
    g = plant_geometry(sr01_config())
    assert_exact(g)
    assert (g.X_warehouse, g.Y_warehouse, g.Y_docks, g.Y_layout) == (F(59, 10), F(28, 5), F(28, 5), F(28, 5))
    assert (g.y_offset_warehouse, g.y_offset_docks) == (0, 0)
    assert g.lines == ((0, F(14, 5)),)
    assert g.warehouse == Box(F(5), F(0), F(109, 10), F(28, 5))
    assert g.aisles == (
        AisleGeometry(
            index=0,
            axis=F(14, 5),
            verticals=(F(28, 5), F(13, 2), F(37, 5), F(17, 2), F(47, 5), F(103, 10)),
            spans=((0, 0), (1, 0)),
            ends=((F(5), F(14, 5)), (F(109, 10), F(14, 5))),
        ),
    )
    assert g.level_heights == (0, F(17, 10))
    assert g.capacity == 24
    assert (g.l_x, g.l_y, g.blocks, g.cross_aisles, g.end_aisles) == (F(29, 10), F(28, 5), (2,), (), ())
    assert (g.pallet_longitudinal_side, g.pallet_transverse_side, g.pallet_depth) == (F(6, 5), F(4, 5), F(6, 5))
    assert (g.margin_x, g.margin_y) == (F(1, 5), 0)
    assert g.area_start == F(159, 10)
    expected_columns = tuple(F(167, 10) + F(6, 5) * (c - 1) for c in range(1, 12))
    assert expected_columns[-1] == F(287, 10)
    assert g.areas == (
        AreaGeometry(
            dock=0,
            index=0,
            box=Box(F(159, 10), F(0), F(59, 2), F(12, 5)),
            rows=(F(2, 5), F(6, 5), F(2)),
            columns=expected_columns,
            access=(F(159, 10), F(59, 2)),
        ),
        AreaGeometry(
            dock=0,
            index=1,
            box=Box(F(159, 10), F(16, 5), F(59, 2), F(28, 5)),
            rows=(F(18, 5), F(22, 5), F(26, 5)),
            columns=expected_columns,
            access=(F(159, 10), F(59, 2)),
        ),
    )
    assert g.docks == ((F(69, 2), F(14, 5)),)
    assert (g.x_A, g.x_B, g.x_C) == (F(5, 2), F(67, 5), F(32))


def shifted(value: Any, dy: Fraction) -> Any:
    """A point, a box or a y coordinate moved up by ``dy``."""
    if isinstance(value, Box):
        return Box(value.x0, value.y0 + dy, value.x1, value.y1 + dy)
    if isinstance(value, tuple):
        return (value[0], value[1] + dy)
    return value + dy


def test_sr03_geometry_in_both_directions_of_centring() -> None:
    a = plant_geometry(sr03a_config())
    assert_exact(a)
    assert (a.l_x, a.l_y, a.X_warehouse, a.Y_warehouse) == (F(28, 5), F(29, 10), F(56, 5), F(24))
    assert (a.capacity, a.blocks) == (48, (1, 1))
    assert (a.Y_docks, a.Y_layout, a.y_offset_warehouse, a.y_offset_docks) == (F(28, 5), F(24), 0, F(46, 5))
    assert a.warehouse == Box(F(5), F(0), F(81, 5), F(24))
    assert a.lines == ((0, F(6)), (0, F(12)), (0, F(18)))
    assert [(area.dock, area.index) for area in a.areas] == [(0, 0), (1, 0)]
    assert [area.box for area in a.areas] == [
        Box(F(106, 5), F(46, 5), F(174, 5), F(58, 5)),
        Box(F(106, 5), F(62, 5), F(174, 5), F(74, 5)),
    ]
    assert a.docks == ((F(199, 5), F(52, 5)), (F(199, 5), F(68, 5)))
    assert all((area.columns[0], area.columns[-1]) == (22, 34) for area in a.areas)
    assert [area.rows for area in a.areas] == [(F(48, 5), F(52, 5), F(56, 5)), (F(64, 5), F(68, 5), F(72, 5))]
    assert all(area.access == (F(106, 5), F(174, 5)) for area in a.areas)
    assert [aisle.axis for aisle in a.aisles] == [F(39, 5), F(67, 5)]
    assert [aisle.index for aisle in a.aisles] == [0, 1]
    verticals = (F(33, 5), F(15, 2), F(42, 5), F(78, 5), F(33, 2), F(87, 5))
    assert all(aisle.verticals == verticals for aisle in a.aisles)
    # Blocks are counted from the top: the lower span is in block 1, the upper in block 0.
    assert all(aisle.spans == ((0, 1), (1, 0)) for aisle in a.aisles)
    assert [aisle.ends for aisle in a.aisles] == [
        ((F(39, 5), F(3)), (F(39, 5), F(21))),
        ((F(67, 5), F(3)), (F(67, 5), F(21))),
    ]
    assert (a.cross_aisles, a.end_aisles) == ((F(12),), (F(3), F(21)))
    assert (a.x_A, a.x_B, a.x_C) == (F(5, 2), F(187, 10), F(373, 10))

    # sr03b_config(): nine docks, the other direction of centring.
    b = plant_geometry(sr03b_config())
    assert_exact(b)
    assert (b.Y_docks, b.Y_layout, b.y_offset_warehouse, b.y_offset_docks) == (F(28), F(28), F(2), 0)
    assert b.lines == ((0, F(8)), (0, F(14)), (0, F(20)))
    # Every warehouse y of sr03a_config() moves up by 2; its x values do not move.
    two = F(2)
    assert b.warehouse == shifted(a.warehouse, two)
    assert b.cross_aisles == tuple(shifted(y, two) for y in a.cross_aisles)
    assert b.end_aisles == tuple(shifted(y, two) for y in a.end_aisles)
    for aisle_a, aisle_b in zip(a.aisles, b.aisles, strict=True):
        assert aisle_b == dataclasses.replace(
            aisle_a,
            verticals=tuple(shifted(y, two) for y in aisle_a.verticals),
            ends=(shifted(aisle_a.ends[0], two), shifted(aisle_a.ends[1], two)),
        )
    assert len(b.areas) == len(b.docks) == 9
    for j, (area, dock) in enumerate(zip(b.areas, b.docks, strict=True)):
        assert (area.dock, area.index) == (j, 0)
        assert area.box.y0 == F(16 * j, 5)
        assert dock == (a.docks[0][0], F(6, 5) + F(16 * j, 5))
        assert area.rows == (F(2, 5) + F(16 * j, 5), F(6, 5) + F(16 * j, 5), 2 + F(16 * j, 5))
        assert (area.box.x0, area.box.x1, area.columns, area.access) == (
            a.areas[0].box.x0,
            a.areas[0].box.x1,
            a.areas[0].columns,
            a.areas[0].access,
        )
    assert (b.areas[-1].box.y0, b.areas[-1].rows[-1]) == (F(128, 5), F(138, 5))
    assert b.capacity == 48
    unchanged = ("X_warehouse", "Y_warehouse", "l_x", "l_y", "blocks", "level_heights", "x_A", "x_B", "x_C")
    assert all(getattr(b, name) == getattr(a, name) for name in unchanged + ("area_start",))


def test_sr04_geometry() -> None:
    g = plant_geometry(sr04_config())
    assert_exact(g)
    assert (g.X_warehouse, g.Y_warehouse, g.Y_docks, g.Y_layout) == (F(291, 10), F(112, 5), F(12), F(112, 5))
    assert (g.y_offset_warehouse, g.y_offset_docks) == (0, F(26, 5))
    assert g.lines == ((0, F(112, 15)), (0, F(224, 15)))
    assert (g.warehouse.x0, g.warehouse.x1) == (F(5), F(341, 10))
    assert {(area.box.x0, area.box.x1) for area in g.areas} == {(F(391, 10), F(527, 10))}
    assert [area.box.y0 for area in g.areas] == [F(26, 5), F(42, 5), F(58, 5), F(74, 5)]
    assert [(area.dock, area.index) for area in g.areas] == [(0, 0), (0, 1), (1, 0), (1, 1)]
    assert g.docks == ((F(577, 10), F(8)), (F(577, 10), F(72, 5)))
    assert (g.x_A, g.x_B, g.x_C) == (F(5, 2), F(183, 5), F(276, 5))
    # Four aisles of ten spans of three verticals each, from the bottom.
    assert [aisle.axis for aisle in g.aisles] == [F(14, 5), F(42, 5), F(14), F(98, 5)]
    assert all(len(aisle.verticals) == 30 for aisle in g.aisles)
    assert g.aisles[0].verticals[-1] == F(67, 2)
    assert g.capacity == 960


# ---------------------------------------------------------------------------------------------------------------------
# Blocks, footprints and the sizer's search


def with_blocks(layout: str, N: int, n: int) -> PlantConfig:
    """``sr01_config()`` (longitudinal) or ``sr03a_config()`` (transverse) with ``N`` modules along the span direction
    and ``n`` cross aisles."""
    if layout == "longitudinal":
        return sr01_config().with_overrides({"warehouse.N_x": N, "warehouse.n_cross_aisles": n})
    return sr03a_config().with_overrides({"warehouse.N_y": N, "warehouse.n_cross_aisles": n})


def test_blocks_between_cross_aisles_and_the_search_of_the_footprint() -> None:
    assert block_sizes(10, 2) == (4, 3, 3)
    assert block_sizes(5, 1) == (3, 2)
    assert block_sizes(9, 2) == (3, 3, 3)
    assert block_sizes(3, 0) == (3,)

    s, l_cross = F(1, 10), F(6)
    # Longitudinal, N_x 10, n 2: blocks from the left, no end aisle.
    g = plant_geometry(with_blocks("longitudinal", 10, 2))
    assert g.blocks == (4, 3, 3)
    assert g.end_aisles == ()
    assert g.X_warehouse == 10 * g.l_x + 2 * l_cross + 3 * s
    assert [b for _, b in g.aisles[0].spans] == [0] * 4 + [1] * 3 + [2] * 3
    assert [m for m, _ in g.aisles[0].spans] == list(range(10))
    # Block 0 holds four spans and its end upright, then the first cross aisle.
    assert g.cross_aisles == (5 + 4 * g.l_x + s + l_cross / 2, 5 + 7 * g.l_x + 2 * s + 3 * l_cross / 2)
    assert g.capacity == 10 * 1 * 2 * 3 * 2

    # Transverse, N_y 10, n 2: blocks from the top, two end aisles.
    g = plant_geometry(with_blocks("transverse", 10, 2))
    assert g.blocks == (4, 3, 3)
    assert g.Y_warehouse == 10 * g.l_y + 4 * l_cross + 3 * s
    assert g.end_aisles == (l_cross / 2, g.Y_warehouse - l_cross / 2)
    spans = g.aisles[0].spans
    assert [b for _, b in spans] == [2] * 3 + [1] * 3 + [0] * 4
    assert [m for m, _ in spans] == list(range(10))
    # The top block, block 0, holds four modules; its last span ends with the block's upright below the upper end
    # aisle, and its first slot lies s + side_clearance + pallet_front / 2 above the span's start.
    last_span_start = g.Y_warehouse - l_cross - s - g.l_y
    assert spans[-1] == (9, 0)
    assert g.aisles[0].verticals[-3] == last_span_start + s + F(1, 10) + F(4, 10)
    assert g.capacity == 2 * 10 * 2 * 3 * 2

    for layout in ("longitudinal", "transverse"):
        g = plant_geometry(with_blocks(layout, 5, 1))
        assert g.blocks == (3, 2)
        config = with_blocks(layout, 5, 1)
        w = config.warehouse
        assert g.capacity == w.N_x * w.N_y * 2 * w.rack_span_positions * w.n_levels  # two sides per module

    # The sizer's search of the footprint with radius 0 examines the floor and the ceiling of each estimate only.
    base = sr01_sizing_base()
    report = size(DemandSummary.from_config(base), Targets.from_config(base), base)
    values = report.values
    pairs = {
        (x, y)
        for x in {max(1, int(values["estimate_N_x_floor"])), int(values["estimate_N_x_ceil"])}
        for y in {max(1, int(values["estimate_N_y_floor"])), int(values["estimate_N_y_ceil"])}
    }
    assert {(c.N_x, c.N_y) for c in report.candidates} == pairs == {(2, 1), (3, 1)}
    assert len(report.candidates) == len(pairs)


# ---------------------------------------------------------------------------------------------------------------------
# Pallet formats


def pallet(config: PlantConfig, side_1: float, side_2: float, front: float) -> PlantConfig:
    return config.with_overrides(
        {"warehouse.pallet_side_1": side_1, "warehouse.pallet_side_2": side_2, "warehouse.pallet_front": front}
    )


def staging_grid(g: PlantGeometry) -> list[tuple[Any, ...]]:
    """Every staging coordinate relative to its area's footprint: the grid the pallet format sets."""
    return [
        (
            tuple(x - area.box.x0 for x in area.columns),
            tuple(y - area.box.y0 for y in area.rows),
            tuple(x - area.box.x0 for x in area.access),
            area.box.x1 - area.box.x0,
            area.box.y1 - area.box.y0,
        )
        for area in g.areas
    ]


def test_pallet_formats_set_the_staging_grid_and_the_rack() -> None:
    default = plant_geometry(sr01_config())
    assert (default.margin_x, default.margin_y) == (F(1, 5), 0)

    for Q in (6, 1):
        g = plant_geometry(pallet(sr01_config(), 0.7, 1.0, 0.7).replace("demand.Q", Q))
        assert_exact(g)
        assert (g.pallet_longitudinal_side, g.pallet_transverse_side) == (F(1), F(7, 10))
        assert (g.margin_x, g.margin_y) == (F(13, 10), F(3, 20))
        assert type(g.margin_x) is Fraction and g.margin_x == Fraction(13, 10)
        for area in g.areas:
            assert area.columns == columns(g.area_start, F(13, 10), F(1))
            assert area.rows == tuple(area.box.y0 + F(3, 20) + (r - F(1, 2)) * F(7, 10) for r in (1, 2, 3))
            # the connector from each access node to the nearest position
            assert area.columns[0] - area.access[0] == area.access[1] - area.columns[-1] == F(9, 5)
        # each coordinate is the exact fraction, whose float is the nearest to it; the same formula
        # summed in floats lands elsewhere.
        assert g.areas[0].rows[1] == F(6, 5)
        assert float(g.areas[0].rows[1]) == 1.2 != 0.15 + (2 - 0.5) * 0.7
        assert g.aisles[0].verticals[0] == F(111, 20)
        assert float(g.aisles[0].verticals[0]) == 5.55 != 5 + 0.1 + 0.1 + 0.7 / 2

    with pytest.raises(ConfigError) as caught:
        plant_geometry(pallet(sr01_config(), 0.9, 1.2, 0.9))
    assert [p.rule for p in caught.value.problems] == ["pallet_format"]

    # pallet_front turns the pallet in the rack (l_x, the verticals) but not on the staging grid.
    turned = plant_geometry(pallet(sr01_config(), 0.8, 1.2, 1.2))
    assert (turned.l_x, turned.pallet_depth) == (F(41, 10), F(4, 5)) != (default.l_x, default.pallet_depth)
    assert turned.aisles[0].verticals != default.aisles[0].verticals
    assert staging_grid(turned) == staging_grid(default)
    assert (turned.margin_x, turned.margin_y) == (default.margin_x, default.margin_y)
    assert [area.rows for area in turned.areas] == [area.rows for area in default.areas]
    # The areas start after the warehouse, so they move with its length and nothing else.
    assert turned.area_start - default.area_start == turned.X_warehouse - default.X_warehouse

    # pallet_height changes the level heights only.
    taller = plant_geometry(sr01_config().replace("warehouse.pallet_height", 2))
    assert taller.level_heights == (0, F(22, 10))
    assert dataclasses.replace(default, level_heights=taller.level_heights) == taller


# ---------------------------------------------------------------------------------------------------------------------
# One procedure: both orientations, any n, any number of docks and areas, both directions of centring


GRID = list(
    itertools.product(
        ("longitudinal", "transverse"),
        ((1, 0), (2, 1), (5, 1), (10, 2), (4, 3)),
        (1, 3),
        (1, 2),
    )
)


@pytest.mark.parametrize(("layout", "blocks", "N_docks", "p"), GRID)
def test_one_procedure_for_every_plant(layout: str, blocks: tuple[int, int], N_docks: int, p: int) -> None:
    N, n = blocks
    across = "warehouse.N_y" if layout == "longitudinal" else "warehouse.N_x"
    config = with_blocks(layout, N, n).with_overrides(
        {"docks.N_docks": N_docks, "docks.staging_areas_by_dock": p, across: 2, "production.N_lines": 2}
    )
    g = plant_geometry(config)
    assert_exact(g)
    w = WarehouseDimensions.from_config(config)
    longitudinal = layout == "longitudinal"
    # the blocks, the cross aisles and the footprint
    assert g.blocks == block_sizes(N, n) and sum(g.blocks) == N and len(g.cross_aisles) == n
    assert (g.X_warehouse, g.Y_warehouse) == w.footprint(config.warehouse.N_x, config.warehouse.N_y)
    assert len(g.end_aisles) == (0 if longitudinal else 2)
    # centring in both directions, and the origin at the bottom-left of everything
    assert g.Y_layout == max(g.Y_warehouse, g.Y_docks)
    assert min(g.y_offset_warehouse, g.y_offset_docks) == 0
    bottoms = [g.warehouse.y0, *(area.box.y0 for area in g.areas), *(y for _, y in g.lines + g.docks)]
    tops = [g.warehouse.y1, *(area.box.y1 for area in g.areas)]
    assert (min(bottoms), max(tops)) == (0, g.Y_layout)
    assert min(x for x, _ in g.lines) == 0
    assert g.docks[-1][1] - g.docks[0][1] == (N_docks - 1) * (p * F(12, 5) + (p - 1) * F(4, 5) + F(4, 5))
    # Areas by dock then area, stacked without overlap; each dock at the centre of its group.
    assert [(a.dock, a.index) for a in g.areas] == [(d, i) for d in range(N_docks) for i in range(p)]
    assert all(lower.box.y1 <= upper.box.y0 for lower, upper in itertools.pairwise(g.areas))
    for d, (x, y) in enumerate(g.docks):
        group = [a for a in g.areas if a.dock == d]
        assert y == (group[0].box.y0 + group[-1].box.y1) / 2
        assert x == g.area_start + F(68, 5) + 5
    # Aisles: one per module across the span direction, every vertical inside the warehouse, never in a cross aisle.
    assert len(g.aisles) == (config.warehouse.N_y if longitudinal else config.warehouse.N_x)
    lo, hi = (g.warehouse.x0, g.warehouse.x1) if longitudinal else (g.warehouse.y0, g.warehouse.y1)
    for aisle in g.aisles:
        assert len(aisle.verticals) == N * 3
        assert list(aisle.verticals) == sorted(set(aisle.verticals))
        assert lo < aisle.verticals[0] and aisle.verticals[-1] < hi
        for centre in g.cross_aisles + g.end_aisles:
            assert all(abs(v - centre) > 3 for v in aisle.verticals)
        assert [m for m, _ in aisle.spans] == list(range(N))
        assert [sum(1 for _, b in aisle.spans if b == k) for k in range(n + 1)] == list(g.blocks)
        along = 0 if longitudinal else 1
        assert (aisle.ends[0][along], aisle.ends[1][along]) == (
            (lo, hi) if longitudinal else (g.end_aisles[0], g.end_aisles[1])
        )
    assert sorted(g.cross_aisles) == list(g.cross_aisles)


# ---------------------------------------------------------------------------------------------------------------------
# Errors, and what the package's source may not contain


def test_an_invalid_or_incomplete_configuration_raises_with_every_problem() -> None:
    config = sr01_config().with_overrides({"warehouse.N_x": None, "docks.g_s": -1})
    with pytest.raises(ConfigError) as caught:
        plant_geometry(config)
    expected = tuple(p for p in validate(config) if p.severity == "error")
    assert caught.value.problems == expected
    assert {p.path for p in expected} == {"warehouse.N_x", "docks.g_s"}


def test_defaults_are_read_not_required() -> None:
    config = sr01_config().with_overrides({"warehouse.upright_thickness": None, "network.d_1": None})
    assert plant_geometry(config) == plant_geometry(sr01_config())


def test_the_package_exports_the_geometry() -> None:
    for name in ("Box", "AisleGeometry", "AreaGeometry", "PlantGeometry", "plant_geometry"):
        assert getattr(plant, name) is getattr(geometry, name)


def test_geometry_calls_no_float_ceil_or_floor() -> None:
    """No ``float(``, ``math.ceil`` or ``math.floor`` in the geometry: every length is an exact fraction."""
    tree = ast.parse(Path(geometry.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id != "float"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "math":
            assert node.attr not in ("ceil", "floor")
        if isinstance(node, ast.ImportFrom) and node.module == "math":
            assert not {a.name for a in node.names} & {"ceil", "floor"}
        if isinstance(node, ast.Import):
            assert "math" not in {a.name for a in node.names}


def _names(tree: ast.AST) -> set[str]:
    """Every name a module mentions: imported modules and names, plain names and attributes."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            found.update(part for part in (node.module or "").split(".") if part)
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            found.update(part for alias in node.names for part in alias.name.split("."))
        elif isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
    return found


def test_no_plant_source_names_a_reference_plant() -> None:
    """One procedure builds every plant: no source file of the plant package names a reference plant, except
    ``scenarios.py``, which holds the public reference configurations. No other module but ``__init__.py``, which
    exports them, names that module, ``FixedComposer`` or an ``sr0...`` function, in any form of import or use (read
    with ``ast``): no procedure reads a reference plant."""
    sources = sorted(Path(plant.__file__).parent.rglob("*.py"))
    assert Path(geometry.__file__) in sources
    data = Path(plant.__file__).with_name("scenarios.py")
    init = Path(plant.__file__).with_name("__init__.py")
    assert data in sources
    old_code = re.compile(r"\bSR-\d")  # the code a reference plant had before it had a name
    assert [str(path) for path in sources if path != data and old_code.search(path.read_text(encoding="utf-8"))] == []

    def scenario_names(path: Path) -> set[str]:
        names = _names(ast.parse(path.read_text(encoding="utf-8")))
        return {n for n in names if n in ("scenarios", "FixedComposer") or re.fullmatch(r"sr0\d\w*", n)}

    others = [path for path in sources if path not in (data, init)]
    assert {path.name: scenario_names(path) for path in others} == {path.name: set() for path in others}
    assert "scenarios" in scenario_names(init)
