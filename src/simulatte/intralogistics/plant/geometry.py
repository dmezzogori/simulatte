"""The plant's geometry, computed exactly from its configuration.

``plant_geometry(config)`` places the production lines, the warehouse with its aisles, slots and cross aisles, the
staging areas with their rows, columns and access nodes, the docks and the three interface backbones. Every value is
read through ``exact`` and computed on ``Fraction``s: no float takes part, so a coordinate is the exact value of
the companion's formula and its float, where one is needed, is ``float`` of that fraction.

One procedure serves both orientations: the warehouse is described along the span direction (x in a
longitudinal warehouse, y in a transverse one), where spans, blocks and cross aisles follow each other, and across it,
where the service aisles stand one per module; the orientation only says which of the two is x. The same procedure
serves any number of cross aisles, docks and areas per dock, and centres the shorter of the warehouse and the dock
groups in the layout's height, whichever it is.

``WarehouseDimensions`` and ``docks_height`` hold the formulas the sizer shares with the geometry;
the sizer imports them from here.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, cast

from simulatte.intralogistics.plant.config import (
    L_STAGING,
    STAGING_COLUMNS,
    STAGING_ROWS,
    STAGING_WIDTH,
    PlantConfig,
)
from simulatte.intralogistics.plant.exact import exact
from simulatte.intralogistics.plant.validation import ConfigError, validate

Point2 = tuple[Fraction, Fraction]
"""A point ``(x, y)`` of the layout, in metres."""


# ---------------------------------------------------------------------------------------------------------------------
# Formulas shared with the sizer


@dataclass(frozen=True)
class WarehouseDimensions:
    """The rack and aisle dimensions of a validated configuration, read exactly."""

    layout: Literal["longitudinal", "transverse"]
    R: int
    n_levels: int
    pallet_front: Fraction
    pallet_depth: Fraction
    pallet_height: Fraction
    upright_thickness: Fraction
    beam_height: Fraction
    inter_pallet_clearance: Fraction
    side_clearance: Fraction
    top_clearance: Fraction
    rear_clearance: Fraction
    aisle_clear_width: Fraction
    n_cross_aisles: int
    l_cross_aisles: Fraction

    PATHS = (
        "warehouse.warehouse_layout",
        "warehouse.rack_span_positions",
        "warehouse.n_levels",
        "warehouse.pallet_side_1",
        "warehouse.pallet_side_2",
        "warehouse.pallet_height",
        "warehouse.pallet_front",
        "warehouse.upright_thickness",
        "warehouse.beam_height",
        "warehouse.inter_pallet_clearance",
        "warehouse.side_clearance",
        "warehouse.top_clearance",
        "warehouse.rear_clearance",
        "warehouse.aisle_clear_width",
        "warehouse.n_cross_aisles",
        "warehouse.l_cross_aisles",
    )
    """The configuration paths read by ``from_config``."""

    @classmethod
    def from_config(cls, config: PlantConfig) -> WarehouseDimensions:
        """Read the warehouse of ``config`` with its defaults filled; the configuration must validate.
        ``pallet_depth`` is the horizontal side that is not ``pallet_front``."""
        w = config.with_defaults().warehouse
        side_1, side_2, front = exact(w.pallet_side_1), exact(w.pallet_side_2), exact(w.pallet_front)  # ty: ignore[invalid-argument-type]
        return cls(
            layout=w.warehouse_layout,  # ty: ignore[invalid-argument-type]
            R=w.rack_span_positions,  # ty: ignore[invalid-argument-type]
            n_levels=w.n_levels,  # ty: ignore[invalid-argument-type]
            pallet_front=front,
            pallet_depth=side_2 if front == side_1 else side_1,
            pallet_height=exact(w.pallet_height),  # ty: ignore[invalid-argument-type]
            upright_thickness=exact(w.upright_thickness),  # ty: ignore[invalid-argument-type]
            beam_height=exact(w.beam_height),  # ty: ignore[invalid-argument-type]
            inter_pallet_clearance=exact(w.inter_pallet_clearance),  # ty: ignore[invalid-argument-type]
            side_clearance=exact(w.side_clearance),  # ty: ignore[invalid-argument-type]
            top_clearance=exact(w.top_clearance),  # ty: ignore[invalid-argument-type]
            rear_clearance=exact(w.rear_clearance),  # ty: ignore[invalid-argument-type]
            aisle_clear_width=exact(w.aisle_clear_width),  # ty: ignore[invalid-argument-type]
            n_cross_aisles=w.n_cross_aisles,  # ty: ignore[invalid-argument-type]
            l_cross_aisles=exact(w.l_cross_aisles),  # ty: ignore[invalid-argument-type]
        )

    @property
    def span_width(self) -> Fraction:
        """The width of a rack span: ``b = R x pallet_front + (R - 1) x inter_pallet_clearance + 2 x side_clearance +
        s``."""
        return (
            self.R * self.pallet_front
            + (self.R - 1) * self.inter_pallet_clearance
            + 2 * self.side_clearance
            + self.upright_thickness
        )

    @property
    def module_depth(self) -> Fraction:
        """The depth of a module, two racks and their aisle: ``c = 2 x (pallet_depth + rear_clearance) +
        aisle_clear_width``."""
        return 2 * (self.pallet_depth + self.rear_clearance) + self.aisle_clear_width

    @property
    def l_x(self) -> Fraction:
        """The module step along x, ``b`` longitudinal and ``c`` transverse."""
        return self.span_width if self.layout == "longitudinal" else self.module_depth

    @property
    def l_y(self) -> Fraction:
        """The module step along y, ``c`` longitudinal and ``b`` transverse."""
        return self.module_depth if self.layout == "longitudinal" else self.span_width

    @property
    def unit_module_capacity(self) -> int:
        """The rack slots of one module: ``2 x R x n_levels``."""
        return 2 * self.R * self.n_levels

    def span_count(self, N_x: int, N_y: int) -> int:
        """The number of modules along the span direction, ``N_x`` longitudinal and ``N_y`` transverse."""
        return N_x if self.layout == "longitudinal" else N_y

    def footprint(self, N_x: int, N_y: int) -> tuple[Fraction, Fraction]:
        """The warehouse's footprint ``(X_warehouse, Y_warehouse)``; a transverse warehouse adds its two end aisles."""
        n, s, l_cross = self.n_cross_aisles, self.upright_thickness, self.l_cross_aisles
        if self.layout == "longitudinal":
            return N_x * self.l_x + n * l_cross + (n + 1) * s, N_y * self.l_y
        return N_x * self.l_x, N_y * self.l_y + (n + 2) * l_cross + (n + 1) * s

    @property
    def level_step(self) -> Fraction:
        """The height of one rack level: ``pallet_height + top_clearance + beam_height``."""
        return self.pallet_height + self.top_clearance + self.beam_height

    def level_heights(self) -> tuple[Fraction, ...]:
        """The height of each level: ``level_height(j) = j x level_step`` for ``j = 0 ... n_levels - 1``."""
        return tuple(j * self.level_step for j in range(self.n_levels))

    @property
    def mean_height(self) -> Fraction:
        """The mean height of a slot: ``h = level_step x (n_levels - 1) / 2``."""
        return self.level_step * (self.n_levels - 1) / 2


def docks_height(N_docks: int, p: int, g_s: Fraction, g_d: Fraction) -> Fraction:
    """The height of the docks with their staging areas: ``Y_docks = N_docks x (p x staging_width + (p - 1) x g_s) +
    (N_docks - 1) x g_d``."""
    return N_docks * (p * exact(STAGING_WIDTH) + (p - 1) * g_s) + (N_docks - 1) * g_d


def block_sizes(N: int, n: int) -> tuple[int, ...]:
    """The modules of each of the ``n + 1`` blocks that ``n`` cross aisles cut ``N`` modules into, counted from the left
    in a
    longitudinal warehouse, from the top in a transverse one): ``N // (n + 1)`` each and one more for the first
    ``N mod (n + 1)``. ``(10, 2)`` gives ``(4, 3, 3)`` and ``(5, 1)`` gives ``(3, 2)``."""
    each, extra = divmod(N, n + 1)
    return tuple(each + (1 if b < extra else 0) for b in range(n + 1))


# ---------------------------------------------------------------------------------------------------------------------
# The geometry


@dataclass(frozen=True)
class Box:
    """An axis-aligned rectangle from ``(x0, y0)`` (bottom left) to ``(x1, y1)`` (top right)."""

    x0: Fraction
    y0: Fraction
    x1: Fraction
    y1: Fraction


@dataclass(frozen=True)
class AisleGeometry:
    """A service aisle. ``index`` counts the aisles from 0, from the bottom in a longitudinal warehouse
    and from the left in a transverse one. ``axis`` is the aisle's y (longitudinal) or x (transverse).

    ``verticals`` holds, in increasing order, the coordinate along the aisle (x longitudinal, y transverse) of each
    vertical: one per slot place ``q`` of each span, serving both sides and every level. ``spans`` holds one
    ``(module, block)`` per span in the same order: ``module`` counts the modules along the aisle from 0, and
    ``block`` is the index of the span's block in ``PlantGeometry.blocks`` (so that in a transverse
    warehouse, whose blocks are counted from the top, the spans of increasing y run from block ``n`` down to block 0).
    The verticals of span ``i`` are ``verticals[i * R:(i + 1) * R]``.

    ``ends`` are the aisle's two ends in increasing order: the warehouse accesses at its left and right edges for a
    longitudinal aisle, its crossings with the centres of the lower and upper end aisles for a transverse one.
    """

    index: int
    axis: Fraction
    verticals: tuple[Fraction, ...]
    spans: tuple[tuple[int, int], ...]
    ends: tuple[Point2, Point2]


@dataclass(frozen=True)
class AreaGeometry:
    """A staging area: area ``index`` (0 to ``p - 1``, from the bottom) of the dock group ``dock``
    (from 0, from the bottom). ``box`` is its footprint; ``rows`` the y of rows 1, 2, 3 (from the bottom);
    ``columns`` the x of columns 1 to 11 (from the warehouse side); ``access`` the x of its left and right access
    nodes, the two ends of every row."""

    dock: int
    index: int
    box: Box
    rows: tuple[Fraction, Fraction, Fraction]
    columns: tuple[Fraction, ...]
    access: tuple[Fraction, Fraction]


@dataclass(frozen=True)
class PlantGeometry:
    """The plant's geometry in exact fractions.

    Pallets and staging: ``pallet_longitudinal_side`` (the longer horizontal side, along x in a staging
    area), ``pallet_transverse_side`` (the shorter), ``pallet_depth`` (the side that is not ``pallet_front``)
    and the grid margins ``margin_x`` and ``margin_y``. Warehouse: the module steps ``l_x`` and
    ``l_y``, the modules of each block ``blocks`` (from the left in a longitudinal warehouse, from the top in a
    transverse one), the footprint ``X_warehouse`` x ``Y_warehouse`` and
    its ``warehouse`` box, the ``capacity``, the ``level_heights``, the service ``aisles`` (by index),
    the centres of the internal ``cross_aisles`` along the span direction in increasing order, and the centres of
    the lower and upper ``end_aisles`` (a transverse warehouse only; empty otherwise). Placement:
    ``Y_docks``, ``Y_layout`` and the offsets of the warehouse and of the dock groups. ``lines`` are the production
    lines' nodes, line ``i`` at index ``i - 1``; ``areas`` the staging areas by dock, then by area; ``docks``
    the dock nodes by dock; ``x_A``, ``x_B`` and ``x_C`` the interface backbones; ``area_start`` the x
    at which every staging area starts.
    """

    pallet_longitudinal_side: Fraction
    pallet_transverse_side: Fraction
    pallet_depth: Fraction
    margin_x: Fraction
    margin_y: Fraction
    l_x: Fraction
    l_y: Fraction
    blocks: tuple[int, ...]
    X_warehouse: Fraction
    Y_warehouse: Fraction
    Y_docks: Fraction
    Y_layout: Fraction
    y_offset_warehouse: Fraction
    y_offset_docks: Fraction
    warehouse: Box
    capacity: int
    level_heights: tuple[Fraction, ...]
    aisles: tuple[AisleGeometry, ...]
    cross_aisles: tuple[Fraction, ...]
    end_aisles: tuple[Fraction, ...]
    lines: tuple[Point2, ...]
    areas: tuple[AreaGeometry, ...]
    docks: tuple[Point2, ...]
    x_A: Fraction
    x_B: Fraction
    x_C: Fraction
    area_start: Fraction


def _num(config: PlantConfig, path: str) -> Fraction:
    """The exact value at ``path`` of a validated configuration with its defaults filled."""
    return exact(config.get(path))


def _count(config: PlantConfig, path: str) -> int:
    """The count at ``path`` of a validated configuration."""
    return cast("int", config.get(path))


@dataclass(frozen=True)
class _Racks:
    """The warehouse along its span direction: the verticals, the spans and the centres of the
    cross and end aisles, as coordinates along that direction."""

    verticals: tuple[Fraction, ...]
    spans: tuple[tuple[int, int], ...]
    cross_aisles: tuple[Fraction, ...]
    ends: tuple[Fraction, Fraction]


def _racks(w: WarehouseDimensions, blocks: tuple[int, ...], start: Fraction, end: Fraction) -> _Racks:
    """Walk the warehouse from ``start`` to ``end`` along the span direction.

    A transverse warehouse opens and closes with an end aisle of width ``l_cross_aisles``; a longitudinal one
    has none. The blocks follow each other with an internal cross aisle between two consecutive ones, in the order of
    ``blocks`` (from the left) in a longitudinal warehouse and in the reverse order (``blocks`` counts from the top)
    in a transverse one. Every span is ``span_width`` long and starts with its own upright, and every block ends with
    one more upright of thickness ``s``. A span starting at ``x_s`` has slot ``q = 1 ... R`` at
    ``x_s + s + side_clearance + (q - 1) x (pallet_front + inter_pallet_clearance) + pallet_front / 2``. A
    longitudinal aisle ends at the warehouse's edges and a transverse one at the centres of its end aisles.
    """
    longitudinal = w.layout == "longitudinal"
    end_aisle = Fraction(0) if longitudinal else w.l_cross_aisles
    order = range(len(blocks)) if longitudinal else range(len(blocks) - 1, -1, -1)
    slot = w.upright_thickness + w.side_clearance + w.pallet_front / 2
    pitch = w.pallet_front + w.inter_pallet_clearance
    verticals: list[Fraction] = []
    spans: list[tuple[int, int]] = []
    cross_aisles: list[Fraction] = []
    cursor = start + end_aisle
    for position, block in enumerate(order):
        if position:
            cross_aisles.append(cursor + w.l_cross_aisles / 2)
            cursor += w.l_cross_aisles
        for _ in range(blocks[block]):
            verticals.extend(cursor + slot + q * pitch for q in range(w.R))
            spans.append((len(spans), block))
            cursor += w.span_width
        cursor += w.upright_thickness
    return _Racks(tuple(verticals), tuple(spans), tuple(cross_aisles), (start + end_aisle / 2, end - end_aisle / 2))


def plant_geometry(config: PlantConfig) -> PlantGeometry:
    """Compute the geometry of a complete configuration, every value exact.

    Defaults are read where a value is absent. The rules, in the order they are applied:

    - Pallets on the staging grid: the longer horizontal pallet side is longitudinal in a staging area, the shorter
      transverse;
      ``margin_x = (L_staging - 11 x pallet_longitudinal_side) / 2`` and
      ``margin_y = (staging_width - 3 x pallet_transverse_side) / 2``.
    - Warehouse: ``l_x``, ``l_y`` and the footprint, through ``WarehouseDimensions``; the capacity
      ``N_x x N_y x 2 x R x n_levels``; the level heights.
    - Placement: ``Y_docks``, ``Y_layout = max(Y_warehouse, Y_docks)``,
      ``y_offset_warehouse = (Y_layout - Y_warehouse) / 2`` and ``y_offset_docks = (Y_layout - Y_docks) / 2``; the
      warehouse spans x from ``d_1`` to ``d_1 + X_warehouse`` (the origin is the bottom-left corner of what
      the lines, the warehouse, the areas and the docks enclose).
    - Racks: the blocks, the spans and their verticals, the cross and end aisles (``_racks``); the
      aisle of module ``j`` across the span direction has its axis at
      ``offset + j x module_depth + pallet_depth + rear_clearance + aisle_clear_width / 2``, ``offset`` being
      ``y_offset_warehouse`` (longitudinal) or ``d_1`` (transverse).
    - Lines: line ``i`` at ``(0, y_offset_warehouse + i x Y_warehouse / (N_lines + 1))``.
    - Docks and staging areas: dock group ``g`` starts at ``y_offset_docks + g x (p x staging_width + (p - 1) x g_s +
      g_d)``; its
      area ``a`` has its base ``a x (staging_width + g_s)`` above; every area spans x from
      ``area_start = d_1 + X_warehouse + d_2`` to ``area_start + L_staging``, with row ``r`` at
      ``base + margin_y + (r - 1/2) x pallet_transverse_side`` and column ``c`` at
      ``area_start + margin_x + (c - 1/2) x pallet_longitudinal_side``; the dock of group ``g`` is at
      ``(area_start + L_staging + d_3, the centre of its group)``.
    - Backbones: ``x_A = d_1 / 2``, ``x_B = d_1 + X_warehouse + d_2 / 2``,
      ``x_C = d_1 + X_warehouse + d_2 + L_staging + d_3 / 2``.

    Args:
        config: A configuration with every count given.

    Returns:
        The geometry: the pallet and staging grid, the warehouse with its aisles, the lines, the staging areas, the
        docks and the backbones, in metres from the bottom-left corner.

    Raises:
        ConfigError: ``validate(config)`` finds an error. It lists every one.
    """
    errors = [p for p in validate(config) if p.severity == "error"]
    if errors:
        raise ConfigError(errors)
    c = config.with_defaults()
    w = WarehouseDimensions.from_config(c)
    longitudinal = w.layout == "longitudinal"
    N_x, N_y = _count(c, "warehouse.N_x"), _count(c, "warehouse.N_y")
    N_lines, N_docks = _count(c, "production.N_lines"), _count(c, "docks.N_docks")
    p = _count(c, "docks.staging_areas_by_dock")
    g_s, g_d = _num(c, "docks.g_s"), _num(c, "docks.g_d")
    d_1, d_2, d_3 = _num(c, "network.d_1"), _num(c, "network.d_2"), _num(c, "network.d_3")
    L, width = exact(L_STAGING), exact(STAGING_WIDTH)

    # The pallet on the staging grid.
    side_1, side_2 = _num(c, "warehouse.pallet_side_1"), _num(c, "warehouse.pallet_side_2")
    long_side, short_side = max(side_1, side_2), min(side_1, side_2)
    margin_x = (L - STAGING_COLUMNS * long_side) / 2
    margin_y = (width - STAGING_ROWS * short_side) / 2

    # Footprints and placement.
    X_warehouse, Y_warehouse = w.footprint(N_x, N_y)
    Y_docks = docks_height(N_docks, p, g_s, g_d)
    Y_layout = max(Y_warehouse, Y_docks)
    y_offset_warehouse = (Y_layout - Y_warehouse) / 2
    y_offset_docks = (Y_layout - Y_docks) / 2
    warehouse = Box(d_1, y_offset_warehouse, d_1 + X_warehouse, y_offset_warehouse + Y_warehouse)

    # Along the span direction, then one aisle per module across it.
    blocks = block_sizes(w.span_count(N_x, N_y), w.n_cross_aisles)
    along, across = (
        ((warehouse.x0, warehouse.x1), warehouse.y0) if longitudinal else ((warehouse.y0, warehouse.y1), warehouse.x0)
    )
    racks = _racks(w, blocks, *along)

    def point(along_value: Fraction, across_value: Fraction) -> Point2:
        return (along_value, across_value) if longitudinal else (across_value, along_value)

    aisle_offset = w.pallet_depth + w.rear_clearance + w.aisle_clear_width / 2
    aisles = []
    for j in range(N_y if longitudinal else N_x):
        axis = across + j * w.module_depth + aisle_offset
        ends = (point(racks.ends[0], axis), point(racks.ends[1], axis))
        aisles.append(AisleGeometry(j, axis, racks.verticals, racks.spans, ends))

    # The production lines.
    lines = tuple((Fraction(0), y_offset_warehouse + i * Y_warehouse / (N_lines + 1)) for i in range(1, N_lines + 1))

    # Dock groups, their areas and docks.
    area_start = d_1 + X_warehouse + d_2
    group_height = p * width + (p - 1) * g_s
    columns = tuple(
        area_start + margin_x + Fraction(2 * col - 1, 2) * long_side for col in range(1, STAGING_COLUMNS + 1)
    )
    areas: list[AreaGeometry] = []
    docks: list[Point2] = []
    for g in range(N_docks):
        group = y_offset_docks + g * (group_height + g_d)
        for a in range(p):
            base = group + a * (width + g_s)
            rows = cast(
                "tuple[Fraction, Fraction, Fraction]",
                tuple(base + margin_y + Fraction(2 * r - 1, 2) * short_side for r in range(1, STAGING_ROWS + 1)),
            )
            box = Box(area_start, base, area_start + L, base + width)
            areas.append(AreaGeometry(g, a, box, rows, columns, (area_start, area_start + L)))
        docks.append((area_start + L + d_3, group + group_height / 2))

    return PlantGeometry(
        pallet_longitudinal_side=long_side,
        pallet_transverse_side=short_side,
        pallet_depth=w.pallet_depth,
        margin_x=margin_x,
        margin_y=margin_y,
        l_x=w.l_x,
        l_y=w.l_y,
        blocks=blocks,
        X_warehouse=X_warehouse,
        Y_warehouse=Y_warehouse,
        Y_docks=Y_docks,
        Y_layout=Y_layout,
        y_offset_warehouse=y_offset_warehouse,
        y_offset_docks=y_offset_docks,
        warehouse=warehouse,
        capacity=N_x * N_y * w.unit_module_capacity,
        level_heights=w.level_heights(),
        aisles=tuple(aisles),
        cross_aisles=racks.cross_aisles,
        end_aisles=() if longitudinal else racks.ends,
        lines=lines,
        areas=tuple(areas),
        docks=tuple(docks),
        x_A=d_1 / 2,
        x_B=d_1 + X_warehouse + d_2 / 2,
        x_C=area_start + L + d_3 / 2,
        area_start=area_start,
    )
