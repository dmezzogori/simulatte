"""The sizer of the plant, in exact fractions, with its report (companion §4, S-01 to S-41; design W9).

``size(demand, targets, base)`` is a pure function: it fills the counts that ``base`` does not give and ``k`` when it is
omitted, and reports every input, every intermediate value, the warehouse candidates, the iterations of ``k``, the
nominal utilisations, the warnings and the errors (S-40, S-41). Every decimal is read through ``exact`` (S-02), looked
up in this module at each call; every ceiling, floor and square root is taken on a ``Fraction``. No float decides a
count, a comparison or a search bound.

``WarehouseDimensions`` and ``docks_height`` hold the companion's formulas that the geometry shares with the sizer
(G-20 to G-23, S-11, S-22), so that both read one definition.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Any, Literal, cast

from simulatte.intralogistics.plant.config import (
    L_STAGING,
    STAGING_ROWS,
    STAGING_WIDTH,
    TRUCK_BED_LENGTH,
    Dist,
    PlantConfig,
)
from simulatte.intralogistics.plant.exact import Exact, ceil, decimal_text, exact, sqrt_ceil, sqrt_floor
from simulatte.intralogistics.plant.validation import ConfigError, Problem, validate

KMode = Literal["given", "estimated_once", "iterated"]

_FLEETS = ("A", "B", "C")
_COUNT_PATHS: dict[str, str] = {
    "N_docks": "docks.N_docks",
    "N_x": "warehouse.N_x",
    "N_y": "warehouse.N_y",
    "N_lines": "production.N_lines",
    "N_A": "fleets.N_A",
    "N_B": "fleets.N_B",
    "N_C": "fleets.N_C",
}
"""The counts the sizer computes when they are not given (S-01), with their configuration paths."""
_DEMAND_PATHS = (
    "demand.Q",
    "demand.sku_count",
    "demand.skus",
    "demand.order_interarrival_time",
    "demand.order_lead_time",
    "demand.arrival_deviation",
    "production.pallet_production_time",
)
_TARGET_PATHS = (
    "production.line_utilization",
    "docks.dock_utilization",
    "warehouse.target_occupancy",
    "fleets.fleet_utilization",
    "fleets.fleet_availability",
)
_K_FREE = frozenset(
    (
        "T",
        "lambda_p",
        "t_prod",
        "d_transverse",
        "d_C_outbound",
        "d_C_return",
        "t_cycle_C",
        "t_dock_nominal",
        "N_docks_auto",
        "Y_docks",
        "unit_module_capacity",
        "l_x",
        "l_y",
        "h",
    )
)
"""The values that do not depend on ``k``: all that a failed iteration of ``k`` reports (S-32)."""


def _within(path: str, prefixes: tuple[str, ...]) -> bool:
    return any(path == p or path.startswith(p + ".") for p in prefixes)


def _errors_at(config: PlantConfig, prefixes: tuple[str, ...]) -> list[Problem]:
    """The validation errors of ``config`` on the given paths, the counts and ``k`` allowed absent."""
    return [p for p in validate(config, complete=False) if p.severity == "error" and _within(p.path, prefixes)]


def _text(value: Any) -> str:
    """An input as decimal text, a ``Decimal`` as it was written."""
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Fraction):
        return decimal_text(value)
    return str(value)


# ---------------------------------------------------------------------------------------------------------------------
# Formulas shared with the geometry (G-20 to G-23, S-11, S-22)


@dataclass(frozen=True)
class WarehouseDimensions:
    """The rack and aisle dimensions of a validated configuration, read exactly (G-20 to G-23, S-20, S-22)."""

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
        """Read the warehouse of ``config`` with its defaults filled; the configuration must validate (§2.5).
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
        """G-20: ``b = R x pallet_front + (R - 1) x inter_pallet_clearance + 2 x side_clearance + s``."""
        return (
            self.R * self.pallet_front
            + (self.R - 1) * self.inter_pallet_clearance
            + 2 * self.side_clearance
            + self.upright_thickness
        )

    @property
    def module_depth(self) -> Fraction:
        """G-20: ``c = 2 x (pallet_depth + rear_clearance) + aisle_clear_width``."""
        return 2 * (self.pallet_depth + self.rear_clearance) + self.aisle_clear_width

    @property
    def l_x(self) -> Fraction:
        """G-20: the module step along x, ``b`` longitudinal and ``c`` transverse."""
        return self.span_width if self.layout == "longitudinal" else self.module_depth

    @property
    def l_y(self) -> Fraction:
        """G-20: the module step along y, ``c`` longitudinal and ``b`` transverse."""
        return self.module_depth if self.layout == "longitudinal" else self.span_width

    @property
    def unit_module_capacity(self) -> int:
        """S-20: ``2 x R x n_levels``."""
        return 2 * self.R * self.n_levels

    def span_count(self, N_x: int, N_y: int) -> int:
        """G-21: the number of modules along the span direction, ``N_x`` longitudinal and ``N_y`` transverse."""
        return N_x if self.layout == "longitudinal" else N_y

    def footprint(self, N_x: int, N_y: int) -> tuple[Fraction, Fraction]:
        """G-23: ``(X_warehouse, Y_warehouse)``; a transverse warehouse adds its two end aisles."""
        n, s, l_cross = self.n_cross_aisles, self.upright_thickness, self.l_cross_aisles
        if self.layout == "longitudinal":
            return N_x * self.l_x + n * l_cross + (n + 1) * s, N_y * self.l_y
        return N_x * self.l_x, N_y * self.l_y + (n + 2) * l_cross + (n + 1) * s

    @property
    def level_step(self) -> Fraction:
        """S-22: ``pallet_height + top_clearance + beam_height``."""
        return self.pallet_height + self.top_clearance + self.beam_height

    def level_heights(self) -> tuple[Fraction, ...]:
        """S-22: ``level_height(j) = j x level_step`` for ``j = 0 ... n_levels - 1``."""
        return tuple(j * self.level_step for j in range(self.n_levels))

    @property
    def mean_height(self) -> Fraction:
        """S-22: ``h = level_step x (n_levels - 1) / 2``."""
        return self.level_step * (self.n_levels - 1) / 2


def docks_height(N_docks: int, p: int, g_s: Fraction, g_d: Fraction) -> Fraction:
    """S-11: ``Y_docks = N_docks x (p x staging_width + (p - 1) x g_s) + (N_docks - 1) x g_d``."""
    return N_docks * (p * exact(STAGING_WIDTH) + (p - 1) * g_s) + (N_docks - 1) * g_d


# ---------------------------------------------------------------------------------------------------------------------
# Inputs (S-04, §2.3 to §2.7)


@dataclass(frozen=True)
class DemandSummary:
    """The demand inputs of the sizer (S-04, D-13, X-23): ``Q``, the mean interarrival time ``T``, the lower bounds
    of the lead time and of the deviation, and the mean production time ``t_prod``. Every time is read through
    ``exact`` at construction (S-02), so a float is its ``repr``; ``Q`` is kept as given and checked by ``size``."""

    Q: int
    T: Fraction
    L_min: Fraction
    deviation_min: Fraction
    t_prod: Fraction

    def __post_init__(self) -> None:
        for name in ("T", "L_min", "deviation_min", "t_prod"):
            object.__setattr__(self, name, exact(getattr(self, name)))

    @classmethod
    def from_config(cls, config: PlantConfig, *, pallet_shares: Mapping[str, Exact] | None = None) -> DemandSummary:
        """Summarise the demand of ``config`` (S-04). ``t_prod = sum of p_s x pallet_production_time[s]`` over the
        SKUs' pallet shares ``p_s``, normalised exactly to sum 1; when every SKU has the same production time no
        share is needed. ``ConfigError`` with the validation errors of the demand, or (rule S-04) when shares are
        needed and absent, name an unknown SKU, are negative, not numbers or all zero. Equal shares are never
        assumed."""
        problems = _errors_at(config.replace("production.k", None), _DEMAND_PATHS)
        if problems:
            raise ConfigError(problems)
        c = config.with_defaults()
        d = c.demand
        interarrival, lead, deviation = (
            cast("Dist", d.order_interarrival_time),
            cast("Dist", d.order_lead_time),
            cast("Dist", d.arrival_deviation),
        )
        return cls(
            Q=d.Q,  # ty: ignore[invalid-argument-type]
            T=interarrival.mean,
            L_min=cast("Fraction", lead.lower),
            deviation_min=cast("Fraction", deviation.lower),
            t_prod=_production_time(c, pallet_shares),
        )


def _share_problem(sku: str, value: Any, constraint: str) -> Problem:
    return Problem(
        f"pallet_shares.{sku}", _text(value) if not isinstance(value, str) else repr(value), constraint, "S-04", "error"
    )


def _production_time(config: PlantConfig, shares: Mapping[str, Exact] | None) -> Fraction:
    """S-04: the mean production time per pallet."""
    default = exact(config.production.pallet_production_time)  # ty: ignore[invalid-argument-type]
    skus = config.demand.skus or ()
    times = {s.id: default if s.pallet_production_time is None else exact(s.pallet_production_time) for s in skus}
    if not times:
        raise ConfigError(
            [Problem("demand.skus", "[]", "the demand needs at least one SKU to compute t_prod", "S-04", "error")]
        )
    if shares is None:
        distinct = set(times.values())
        if len(distinct) == 1:
            return distinct.pop()
        shown = ", ".join(f"{sku}={decimal_text(t)}" for sku, t in times.items())
        raise ConfigError(
            [
                Problem(
                    "demand.skus",
                    shown,
                    "the SKUs' production times differ, so t_prod = sum of p_s x pallet_production_time[s] needs the "
                    "pallet share p_s of each SKU as decimal text; equal shares are never assumed",
                    "S-04",
                    "error",
                )
            ]
        )
    problems: list[Problem] = []
    read: dict[str, Fraction] = {}
    for sku, value in shares.items():
        if sku not in times:
            problems.append(
                _share_problem(sku, value, f"pallet_shares names the SKU {sku!r}, which is not a SKU of the demand")
            )
            continue
        try:
            share = exact(value)
        except (TypeError, ValueError):
            problems.append(_share_problem(sku, value, f"the pallet share of {sku!r} must be a number"))
            continue
        if share < 0:
            problems.append(_share_problem(sku, value, f"the pallet share of {sku!r} is negative"))
        read[sku] = share
    total = sum(read.values(), Fraction(0))
    if not problems and total <= 0:
        problems.append(Problem("pallet_shares", "0", "the pallet shares must have a positive sum", "S-04", "error"))
    if problems:
        raise ConfigError(problems)
    return sum((share / total * times[sku] for sku, share in read.items()), Fraction(0))


@dataclass(frozen=True)
class Targets:
    """The target utilisations and availabilities of §2.3 to §2.7 that the sizer sizes against. Every value is read
    through ``exact`` at construction (S-02), so a float is its ``repr``; ``size`` checks the ranges."""

    line_utilization: Fraction
    dock_utilization: Fraction
    target_occupancy: Fraction
    fleet_utilization: Mapping[str, Fraction]
    fleet_availability: Mapping[str, Fraction]

    def __post_init__(self) -> None:
        for name in ("line_utilization", "dock_utilization", "target_occupancy"):
            object.__setattr__(self, name, exact(getattr(self, name)))
        for name in ("fleet_utilization", "fleet_availability"):
            object.__setattr__(self, name, {f: exact(v) for f, v in getattr(self, name).items()})

    @classmethod
    def from_config(cls, config: PlantConfig) -> Targets:
        """Read the targets of ``config`` with its defaults filled; ``ConfigError`` with their validation errors."""
        problems = _errors_at(config, _TARGET_PATHS)
        if problems:
            raise ConfigError(problems)
        c = config.with_defaults()
        return cls(
            line_utilization=exact(c.production.line_utilization),  # ty: ignore[invalid-argument-type]
            dock_utilization=exact(c.docks.dock_utilization),  # ty: ignore[invalid-argument-type]
            target_occupancy=exact(c.warehouse.target_occupancy),  # ty: ignore[invalid-argument-type]
            fleet_utilization={f: exact(c.fleets.fleet_utilization[f]) for f in _FLEETS},  # ty: ignore[invalid-argument-type]
            fleet_availability={f: exact(c.fleets.fleet_availability[f]) for f in _FLEETS},  # ty: ignore[invalid-argument-type]
        )

    def by_path(self) -> dict[str, Fraction | None]:
        """Each target under the configuration path it is written back to; None for a fleet that has none."""
        out: dict[str, Fraction | None] = {
            "production.line_utilization": self.line_utilization,
            "docks.dock_utilization": self.dock_utilization,
            "warehouse.target_occupancy": self.target_occupancy,
        }
        for table in ("fleet_utilization", "fleet_availability"):
            values = getattr(self, table)
            for f in _FLEETS:
                out[f"fleets.{table}.{f}"] = values.get(f)
        return out


# ---------------------------------------------------------------------------------------------------------------------
# The report (S-40, S-41)


@dataclass(frozen=True)
class Candidate:
    """A warehouse pair examined by the search of S-21."""

    N_x: int
    N_y: int
    capacity: int
    admissible: bool


@dataclass(frozen=True)
class Iteration:
    """One step of the iteration of ``k`` (S-32): the ``k`` sized with, the counts and geometry, the new estimate."""

    k_current: Fraction
    counts: Mapping[str, int]
    X_warehouse: Fraction
    Y_warehouse: Fraction
    new_k: int


def _jsonable(value: Any) -> Any:
    """Numbers that are not counts as decimal text, records and mappings as objects."""
    if isinstance(value, Decimal | Fraction):
        return _text(value)
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _jsonable(getattr(value, f.name)) for f in dataclasses.fields(value)}
    return value


@dataclass(frozen=True)
class SizingReport:
    """What the sizer did (S-40, S-41). ``config`` is None when an error leaves no configuration; ``inputs`` holds
    every input as decimal text by dotted path; ``values`` every intermediate value by the companion's name (integer
    results as ``Fraction``s of denominator 1)."""

    config: PlantConfig | None
    inputs: Mapping[str, str]
    values: Mapping[str, Fraction]
    candidates: tuple[Candidate, ...]
    iterations: tuple[Iteration, ...]
    k_mode: KMode
    utilizations: Mapping[str, Fraction]
    warnings: tuple[Problem, ...]
    errors: tuple[Problem, ...]

    @property
    def ok(self) -> bool:
        """True when the sizing produced a configuration without error."""
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        """The report as JSON-ready data: fractions and decimals through ``decimal_text``, counts as integers, the
        configuration in its JSON form with its numbers as decimal text."""
        return {
            "config": None if self.config is None else _jsonable(self.config.to_dict()),
            "inputs": dict(self.inputs),
            "values": _jsonable(self.values),
            "candidates": _jsonable(self.candidates),
            "iterations": _jsonable(self.iterations),
            "k_mode": self.k_mode,
            "utilizations": _jsonable(self.utilizations),
            "warnings": _jsonable(self.warnings),
            "errors": _jsonable(self.errors),
        }


# ---------------------------------------------------------------------------------------------------------------------
# The sizer


@dataclass
class _Pass:
    """One sizing of every count with a given ``k``: the values, candidates, counts and problems it produced."""

    values: dict[str, Fraction] = dataclasses.field(default_factory=dict)
    candidates: tuple[Candidate, ...] = ()
    counts: dict[str, int] = dataclasses.field(default_factory=dict)
    warnings: list[Problem] = dataclasses.field(default_factory=list)
    errors: list[Problem] = dataclasses.field(default_factory=list)

    def k_estimated(self) -> int:
        return self.values["k_estimated"].numerator


class _Sizer:
    """Reads a validated configuration (defaults filled) and sizes it; every read records the input's text."""

    def __init__(self, demand: DemandSummary, targets: Targets, config: PlantConfig) -> None:
        self.demand, self.targets, self.config = demand, targets, config
        self.inputs: dict[str, str] = {
            "demand.Q": str(demand.Q),
            "demand.T": decimal_text(demand.T),
            "demand.L_min": decimal_text(demand.L_min),
            "demand.deviation_min": decimal_text(demand.deviation_min),
            "demand.t_prod": decimal_text(demand.t_prod),
        }
        for path, value in targets.by_path().items():
            self.inputs[path] = decimal_text(value)  # ty: ignore[invalid-argument-type]
        for path in WarehouseDimensions.PATHS:
            self.inputs[path] = _text(config.get(path))
        self.warehouse = WarehouseDimensions.from_config(config)
        self.given: dict[str, int | None] = {}
        for name, path in _COUNT_PATHS.items():
            self.given[name] = config.get(path)
            if self.given[name] is not None:
                self.inputs[path] = str(self.given[name])
        k = config.production.k
        self.k_given = None if k is None else self.num("production.k")
        self.p: int = config.docks.staging_areas_by_dock  # ty: ignore[invalid-assignment]
        self.inputs["docks.staging_areas_by_dock"] = str(self.p)
        self.radius: int | None = config.warehouse.search_radius
        if self.radius is not None:
            self.inputs["warehouse.search_radius"] = str(self.radius)

    def num(self, path: str) -> Fraction:
        """The exact value at ``path``, recorded as an input."""
        value = self.config.get(path)
        self.inputs[path] = _text(value)
        return exact(value)

    def origin(self, path: str) -> str:
        """The origin of the value at ``path`` in words (X-10)."""
        return _ORIGIN_TEXT[self.config.origin(path)]

    def count(self, out: _Pass, name: str, auto: int) -> int:
        """A count present in the configuration, else its nominal estimate (S-01); a present count below the estimate
        is kept and warned, the warning naming its origin (S-40, X-10)."""
        given = self.given[name]
        if given is None:
            return auto
        if given < auto:
            path = _COUNT_PATHS[name]
            out.warnings.append(
                Problem(
                    path,
                    str(given),
                    f"{name} = {given} ({self.origin(path)}) is below its nominal estimate {name}_auto = {auto}; "
                    "it is kept",
                    "S-40",
                    "warning",
                )
            )
        return given

    def size_with(self, k: Fraction) -> _Pass:
        """One pass of S-01's order with ``k`` as the production lead; stops at the first error. Demand (S-04);
        docks: ``d_transverse``, ``d_C_outbound``, ``t_cycle_C``, ``t_dock_nominal``, ``N_docks_auto`` (S-10) and
        ``Y_docks`` (S-11); warehouse: capacity (S-20), the given pair or the search (S-21) and the footprint (G-23);
        placement ``Y_layout = max(Y_warehouse, Y_docks)`` (S-11, G-24); heights (S-22); ``d_A``,
        ``t_line_occupancy``, ``d_B``, the missions and ``N_lines_auto``, ``N_f_auto`` (S-23); a count present is
        kept (S-01, S-40); then ``M``, ``c_Q``, ``T_production_A``, ``T_B_preliminary``, ``T_B``, ``k_reference`` and
        ``k_estimated`` (S-30)."""
        out = _Pass()
        val = out.values
        d, t = self.demand, self.targets
        # S-04: demand
        lambda_p = Fraction(d.Q) / d.T
        val.update(T=d.T, lambda_p=lambda_p, t_prod=d.t_prod)
        # S-10, S-11: docks
        p = self.p
        g_s, g_d, d_3 = self.num("docks.g_s"), self.num("docks.g_d"), self.num("network.d_3")
        d_transverse = exact(STAGING_WIDTH) / 2 + (g_s if p == 2 else 0)
        d_C_outbound = exact(L_STAGING) / 2 + d_3 + d_transverse + exact(TRUCK_BED_LENGTH) / 2
        d_C_return = d_C_outbound
        t_cycle_C = (
            self.num("fleets.C.t_pickup_base")
            + d_C_outbound / self.num("fleets.C.v_loaded")
            + self.num("fleets.C.t_dropoff_base")
            + d_C_return / self.num("fleets.C.v_unloaded")
        )
        t_dock_nominal = d.Q * t_cycle_C
        N_docks_auto = ceil(t_dock_nominal / (d.T * t.dock_utilization))
        N_docks = self.count(out, "N_docks", N_docks_auto)
        Y_docks = docks_height(N_docks, p, g_s, g_d)
        val.update(
            d_transverse=d_transverse,
            d_C_outbound=d_C_outbound,
            d_C_return=d_C_return,
            t_cycle_C=t_cycle_C,
            t_dock_nominal=t_dock_nominal,
            N_docks_auto=Fraction(N_docks_auto),
            Y_docks=Y_docks,
        )
        # S-20, S-21: warehouse
        w = self.warehouse
        coverage = lambda_p * k
        required = ceil(coverage / t.target_occupancy)
        umc = w.unit_module_capacity
        module_count = ceil(Fraction(required, umc))
        val.update(
            warehouse_coverage=coverage,
            required_capacity=Fraction(required),
            unit_module_capacity=Fraction(umc),
            module_count=Fraction(module_count),
            l_x=w.l_x,
            l_y=w.l_y,
        )
        pair = self.warehouse_pair(out, required, module_count)
        if pair is None:
            return out
        N_x, N_y = pair
        X_warehouse, Y_warehouse = w.footprint(N_x, N_y)
        Y_layout = max(Y_warehouse, Y_docks)
        val.update(
            capacity=Fraction(N_x * N_y * umc), X_warehouse=X_warehouse, Y_warehouse=Y_warehouse, Y_layout=Y_layout
        )
        # S-22: heights
        for j, height in enumerate(w.level_heights()):
            val[f"level_height_{j}"] = height
        h = w.mean_height
        val["h"] = h
        # S-23: lines and fleets
        A = lambda name: self.num(f"fleets.A.{name}")  # noqa: E731
        B = lambda name: self.num(f"fleets.B.{name}")  # noqa: E731
        d_A = self.num("network.d_1") + Y_warehouse / 3 + X_warehouse / 2
        t_line_occupancy = d.t_prod + d_A / A("v_unloaded") + A("t_pickup_base")
        N_lines_auto = max(1, ceil(lambda_p * t_line_occupancy / t.line_utilization))
        t_mission = {
            "A": d_A / A("v_loaded")
            + d_A / A("v_unloaded")
            + A("t_pickup_base")
            + h / A("v_lift_loaded")
            + h / A("v_descent_unloaded")
            + A("t_dropoff_base"),
        }
        d_B = exact(L_STAGING) / 2 + self.num("network.d_2") + Y_layout / 3 + X_warehouse / 2
        t_mission["B"] = (
            d_B / B("v_unloaded")
            + d_B / B("v_loaded")
            + B("t_pickup_base")
            + h / B("v_lift_unloaded")
            + h / B("v_descent_loaded")
            + B("t_dropoff_base")
        )
        t_mission["C"] = t_cycle_C + (Y_layout / 3) / self.num("fleets.C.v_unloaded")
        auto = {f: ceil(lambda_p * t_mission[f] / (t.fleet_utilization[f] * t.fleet_availability[f])) for f in _FLEETS}
        val.update(d_A=d_A, t_line_occupancy=t_line_occupancy, N_lines_auto=Fraction(N_lines_auto))
        val.update(t_mission_A=t_mission["A"], d_B=d_B, t_mission_B=t_mission["B"], t_mission_C=t_mission["C"])
        val.update({f"N_{f}_auto": Fraction(auto[f]) for f in _FLEETS})
        N_lines = self.count(out, "N_lines", N_lines_auto)
        N = {f: self.count(out, f"N_{f}", auto[f]) for f in _FLEETS}
        out.counts = {
            "N_docks": N_docks,
            "N_x": N_x,
            "N_y": N_y,
            "N_lines": N_lines,
            **{f"N_{f}": N[f] for f in _FLEETS},
        }
        # S-30: k
        Q = d.Q
        M = min(N_lines, N["A"])
        c_Q = ceil(Fraction(Q, STAGING_ROWS))
        T_production_A = ceil(Fraction(Q, M)) * (d.t_prod + t_mission["A"])
        T_B_preliminary = ceil(Fraction(Q, N["B"])) * t_mission["B"]
        columns = sum(ceil(Fraction(min(STAGING_ROWS, Q - STAGING_ROWS * (j - 1)), N["B"])) for j in range(1, c_Q + 1))
        T_B = columns * t_mission["B"]
        k_reference = T_production_A + T_B
        safety = self.num("production.safety_factor_k")
        val.update(
            M=Fraction(M),
            c_Q=Fraction(c_Q),
            T_production_A=T_production_A,
            T_B_preliminary=T_B_preliminary,
            T_B=T_B,
            k_reference=k_reference,
            k_estimated=Fraction(ceil(safety * k_reference)),
        )
        return out

    def warehouse_pair(self, out: _Pass, required: int, module_count: int) -> tuple[int, int] | None:
        """The given pair, or the smallest admissible pair of S-21's search; None after an error (S-01, S-20, S-21).
        A given pair whose capacity is below ``required_capacity`` is warned (S-40)."""
        umc = self.warehouse.unit_module_capacity
        N_x, N_y = self.given["N_x"], self.given["N_y"]
        if N_x is not None and N_y is not None:
            if N_x * N_y * umc < required:
                out.warnings.append(
                    Problem(
                        "warehouse.N_x",
                        f"N_x={N_x}, N_y={N_y}",
                        f"the capacity N_x x N_y x unit_module_capacity = {N_x * N_y * umc} (N_x and N_y "
                        f"{self.origin('warehouse.N_x')}) is below required_capacity {required}; it is kept",
                        "S-40",
                        "warning",
                    )
                )
            return N_x, N_y
        if required == 0:
            out.errors.append(
                Problem(
                    "warehouse.N_x",
                    "missing",
                    "k = 0 gives a required capacity of 0, but the warehouse is mandatory: give N_x and N_y by hand",
                    "S-20",
                    "error",
                )
            )
            return None
        return self.search(out, required, module_count)

    def search(self, out: _Pass, required: int, module_count: int) -> tuple[int, int] | None:
        """S-21: every pair of the two intervals around the estimates, the smallest admissible by
        ``(N_x x N_y, N_x)``; an empty search is an error naming both intervals, never widened."""
        w, umc, r, val = self.warehouse, self.warehouse.unit_module_capacity, cast("int", self.radius), out.values
        ratio = w.l_y / w.l_x
        aspect = self.num("warehouse.aspect_ratio")
        squares = {"N_x": module_count * ratio / aspect, "N_y": module_count * aspect / ratio}
        bounds: dict[str, tuple[int, int]] = {}
        for name, square in squares.items():
            low, high = sqrt_floor(square), sqrt_ceil(square)
            val[f"estimate_{name}_squared"] = square
            val[f"estimate_{name}_floor"] = Fraction(low)
            val[f"estimate_{name}_ceil"] = Fraction(high)
            bounds[name] = (max(1, low - r), high + r)
        span = "N_x" if w.layout == "longitudinal" else "N_y"
        candidates = []
        for N_x in range(bounds["N_x"][0], bounds["N_x"][1] + 1):
            for N_y in range(bounds["N_y"][0], bounds["N_y"][1] + 1):
                capacity = N_x * N_y * umc
                admissible = capacity >= required and w.span_count(N_x, N_y) > w.n_cross_aisles
                candidates.append(Candidate(N_x, N_y, capacity, admissible))
        out.candidates = tuple(candidates)
        admissible = [c for c in candidates if c.admissible]
        if not admissible:
            (x0, x1), (y0, y1) = bounds["N_x"], bounds["N_y"]
            out.errors.append(
                Problem(
                    "warehouse.N_x",
                    "missing",
                    f"no admissible warehouse pair in N_x in [{x0}, {x1}] x N_y in [{y0}, {y1}] "
                    f"(search_radius {r}): a pair needs N_x x N_y x unit_module_capacity ({umc}) >= "
                    f"required_capacity ({required}) and {span} > n_cross_aisles ({w.n_cross_aisles}); the search "
                    "is not widened",
                    "S-21",
                    "error",
                )
            )
            return None
        best = min(admissible, key=lambda c: (c.N_x * c.N_y, c.N_x))
        return best.N_x, best.N_y


_ORIGIN_TEXT = {"given": "given by hand", "computed": "computed by an earlier sizing", "default": "a default"}
"""How a warning names the origin of a value it keeps (X-10): a value already in the configuration is kept whatever
its origin (P3-D5), and the text says where it came from."""


def _problem(path: str, value: Any, constraint: str, rule: str) -> Problem:
    return Problem(path, "missing" if value is None else _text(value), constraint, rule, "error")


def _input_errors(demand: DemandSummary, targets: Targets) -> list[Problem]:
    """The demand and targets ``size`` can work with: ``Q`` a positive count, ``T`` and ``t_prod`` positive, each
    target in (0, 1] and writable as decimal text (§2.2 to §2.7)."""
    problems: list[Problem] = []
    if not isinstance(demand.Q, int) or isinstance(demand.Q, bool) or demand.Q < 1:
        problems.append(_problem("demand.Q", demand.Q, "Q must be a positive count", "S-04"))
    for name in ("T", "t_prod"):
        if getattr(demand, name) <= 0:
            problems.append(_problem(f"demand.{name}", getattr(demand, name), f"{name} must be positive", "S-04"))
    for path, value in targets.by_path().items():
        if value is None or not 0 < value <= 1 or "/" in decimal_text(value):
            constraint = f"the target {path} must be a decimal number in (0, 1]"
            problems.append(_problem(path, "missing" if value is None else value, constraint, "X-12"))
    return problems


def _log(iterations: list[Iteration]) -> str:
    return "; ".join(
        f"{decimal_text(it.k_current)} -> {it.new_k} (N_x {it.counts['N_x']}, N_y {it.counts['N_y']})"
        for it in iterations
    )


def _k_mode(base: PlantConfig) -> KMode:
    if base.production.k is not None:
        return "given"
    if base.warehouse.N_x is not None and base.warehouse.N_y is not None:
        return "estimated_once"
    return "iterated"


def size(demand: DemandSummary, targets: Targets, base: PlantConfig) -> SizingReport:
    """Size ``base`` for ``demand`` against ``targets`` (S-01 to S-41).

    ``base`` is validated with the counts and ``k`` allowed absent; its errors are returned without sizing, and so
    is a missing ``search_radius`` when the warehouse is computed (X-04, S-21). Each count of S-01 present in ``base``
    is kept, whatever its origin (P3-D5), and warned when below its nominal estimate (S-40); an absent one is
    computed (``N_x`` and ``N_y`` together). ``k`` (S-30, S-31, S-32) is used as present; omitted with the warehouse
    given, it is estimated once; omitted with the warehouse computed, it is iterated to a fixed point from
    ``k_initial`` and a failure reports the iterations and no ``k``. ``L_min >= k`` is checked after (S-33). The
    returned configuration has every count and ``k`` filled, the computed ones with origin ``computed``, the targets
    that differ from the configuration written back as given, and its defaults filled (X-10, X-14; a parking capacity
    takes its computed vehicle count, §2.6); it is None after any error.
    """
    mode = _k_mode(base)
    problems = validate(base, complete=False)
    errors = [p for p in problems if p.severity == "error"]
    notes = [p for p in problems if p.severity != "error"]
    errors += _input_errors(demand, targets)
    if (base.warehouse.N_x is None) != (base.warehouse.N_y is None):
        missing = "warehouse.N_x" if base.warehouse.N_x is None else "warehouse.N_y"
        errors.append(_problem(missing, None, "N_x and N_y are given by hand or computed together", "S-01"))
    elif base.warehouse.N_x is None and base.warehouse.search_radius is None:
        constraint = "warehouse.search_radius is required when the sizer computes N_x and N_y (S-21)"
        errors.append(_problem("warehouse.search_radius", None, constraint, "X-04"))
    if errors:
        return SizingReport(None, {}, {}, (), (), mode, {}, tuple(notes), tuple(errors))

    sizer = _Sizer(demand, targets, base.with_defaults())
    iterations: list[Iteration] = []
    if mode == "given":
        k = sizer.k_given
        final = sizer.size_with(k)  # ty: ignore[invalid-argument-type]
    elif mode == "estimated_once":
        first = sizer.size_with(Fraction(0))
        k = first.values["k_estimated"]
        final = sizer.size_with(k)
    else:
        final, k = _iterate(sizer, iterations)
    if k is None or final.errors:
        values = (
            final.values
            if k is not None
            else {n: v for n, v in final.values.items() if n in _K_FREE or n.startswith("level_height_")}
        )
        return SizingReport(
            None,
            sizer.inputs,
            values,
            final.candidates if k is not None else (),
            tuple(iterations),
            mode,
            {},
            tuple(notes + final.warnings),
            tuple(final.errors),
        )

    val = final.values
    k_reference = val["k_reference"]
    val["k"] = k
    val["margin_k"] = k - k_reference
    warnings = notes + final.warnings
    errors = []
    if mode == "given" and k < k_reference:
        warnings.append(
            Problem(
                "production.k",
                decimal_text(k),
                f"k below k_reference {decimal_text(k_reference)}: k = {decimal_text(k)} "
                f"({sizer.origin('production.k')}) is kept",
                "S-40",
                "warning",
            )
        )
    if k > demand.L_min:
        errors.append(
            _problem(
                "production.k",
                k,
                f"L_min >= k (S-33, D-12): k = {decimal_text(k)} is above L_min = {decimal_text(demand.L_min)}, the "
                "lower bound of order_lead_time; k is not truncated",
                "S-33",
            )
        )
    counts, lambda_p = final.counts, val["lambda_p"]
    utilizations = {
        "lines": lambda_p * val["t_line_occupancy"] / counts["N_lines"],
        **{f: lambda_p * val[f"t_mission_{f}"] / counts[f"N_{f}"] for f in _FLEETS},
        "docks": val["t_dock_nominal"] / (demand.T * counts["N_docks"]),
        "staging": (k + demand.Q * val["t_cycle_C"]) / (demand.T * sizer.p * counts["N_docks"]),
    }
    config = None if errors else _configured(base, sizer, counts, k, targets)
    return SizingReport(
        config,
        sizer.inputs,
        val,
        final.candidates,
        tuple(iterations),
        mode,
        utilizations,
        tuple(warnings),
        tuple(errors),
    )


_PASS_FAILURES = {
    "S-20": "the required capacity is 0, so the warehouse cannot be computed",
    "S-21": "no admissible warehouse",
}
"""The errors that stop a pass of the sizer, as an iteration's failure names them (S-32)."""


def _iterate(sizer: _Sizer, iterations: list[Iteration]) -> tuple[_Pass, Fraction | None]:
    """S-32: the fixed point of ``k`` with the warehouse computed, from ``k_initial``; each step is recorded in
    ``iterations``. Returns the last pass and the accepted ``k``, or None with the failure in the pass's errors."""
    k_current = sizer.num("production.k_initial")
    limit: int = sizer.config.production.max_iterations_k  # ty: ignore[invalid-assignment]
    sizer.inputs["production.max_iterations_k"] = str(limit)
    visited: set[Fraction] = set()
    out = _Pass()
    for _ in range(limit):
        out = sizer.size_with(k_current)
        if out.errors:
            causes = "; ".join(f"{_PASS_FAILURES[p.rule]} ({p.rule})" for p in out.errors)
            failure = (
                f"the iteration of k stopped at k = {decimal_text(k_current)}: {causes}; "
                f"iterations: {_log(iterations) or 'none'}; give k by hand or change the parameters"
            )
            out.errors.append(_problem("production.k", None, failure, "S-32"))
            return out, None
        new_k = out.k_estimated()
        X_warehouse, Y_warehouse = out.values["X_warehouse"], out.values["Y_warehouse"]
        iterations.append(Iteration(k_current, dict(out.counts), X_warehouse, Y_warehouse, new_k))
        if new_k == k_current:
            return out, k_current
        visited.add(k_current)
        if new_k in visited:
            failure = (
                f"the iteration of k revisits {new_k}: {_log(iterations)}; it does not converge, give k by hand or "
                "change the parameters"
            )
            out.errors.append(_problem("production.k", None, failure, "S-32"))
            return out, None
        k_current = Fraction(new_k)
    failure = (
        f"the iteration of k did not converge in max_iterations_k = {limit} iterations: {_log(iterations)}; give k by "
        "hand or change the parameters"
    )
    out.errors.append(_problem("production.k", None, failure, "S-32"))
    return out, None


def _configured(
    base: PlantConfig, sizer: _Sizer, counts: Mapping[str, int], k: Fraction, targets: Targets
) -> PlantConfig:
    """The configuration of a successful sizing (X-10, X-14, S-31): the computed counts and ``k`` with origin
    ``computed``; no other value given by hand is touched. A target equal to the value ``base`` holds or defaults to
    keeps its text and its origin (``given`` or ``default``); a target that differs is written back as given. The
    defaults are filled last, so a parking capacity takes its computed vehicle count (§2.6)."""
    config = base
    for name, path in _COUNT_PATHS.items():
        if sizer.given[name] is None:
            config = config.replace(path, counts[name], origin="computed")
    if sizer.k_given is None:
        config = config.replace("production.k", k, origin="computed")
    defaults = base.with_defaults()
    for path, value in targets.by_path().items():
        if exact(defaults.get(path)) != value:
            config = config.replace(path, value)
    return config.with_defaults()
