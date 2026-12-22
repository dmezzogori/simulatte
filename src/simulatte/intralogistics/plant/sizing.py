"""The sizer of the plant, in exact fractions, with its report.

``size(base)`` is a pure function: it reads the demand and the targets of ``base``, fills the counts that ``base`` does
not give and ``k`` when it is omitted, and reports every input, every intermediate value, the warehouse candidates, the
iterations of ``k``, the nominal utilisations, the warnings and the errors. Every decimal is read through ``exact``,
looked up at each call in this module and, for the warehouse dimensions, in ``geometry``; every ceiling, floor and
square root is taken on a ``Fraction``. No float decides a count, a comparison or a search bound.

The formulas the sizer shares with the geometry are ``geometry.WarehouseDimensions`` and
``geometry.docks_height``, so that both read one definition.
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
from simulatte.intralogistics.plant.exact import Exact, ceil, decimal_text, exact, jsonable, sqrt_ceil, sqrt_floor
from simulatte.intralogistics.plant.geometry import WarehouseDimensions, docks_height
from simulatte.intralogistics.plant.validation import ConfigError, Problem, _raise_errors, validate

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
"""The counts the sizer computes when they are not given, with their configuration paths."""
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
"""The values that do not depend on ``k``: all that a failed iteration of ``k`` reports."""


def _text(value: Any) -> str:
    """An input as decimal text, a ``Decimal`` as it was written."""
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Fraction):
        return decimal_text(value)
    return str(value)


# ---------------------------------------------------------------------------------------------------------------------
# Inputs


def _share_problem(sku: str, value: Any, constraint: str) -> Problem:
    return Problem(
        f"pallet_shares.{sku}",
        _text(value) if not isinstance(value, str) else repr(value),
        constraint,
        "sizing_input",
    )


def _production_time(config: PlantConfig, shares: Mapping[str, Exact] | None) -> Fraction:
    """The mean production time per pallet: the sum of ``p_s x pallet_production_time[s]`` over the SKUs' pallet shares
    ``p_s``, normalised to sum 1. The SKU list is not empty: validation refuses an empty one before this is called."""
    default = exact(config.production.pallet_production_time)  # ty: ignore[invalid-argument-type]
    skus = config.demand.skus or ()
    times = {s.id: default if s.pallet_production_time is None else exact(s.pallet_production_time) for s in skus}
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
                    "sizing_input",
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
        problems.append(Problem("pallet_shares", "0", "the pallet shares must have a positive sum", "sizing_input"))
    if problems:
        raise ConfigError(problems)
    return sum((share / total * times[sku] for sku, share in read.items()), Fraction(0))


# ---------------------------------------------------------------------------------------------------------------------
# The report


@dataclass(frozen=True)
class Candidate:
    """A pair of module counts ``(N_x, N_y)`` that the sizer's warehouse search examined, with its capacity and
    whether it is admissible."""

    N_x: int
    N_y: int
    capacity: int
    admissible: bool


@dataclass(frozen=True)
class Iteration:
    """One step of the iteration of ``k``: the ``k`` sized with, the counts and geometry, the new estimate."""

    k_current: Fraction
    counts: Mapping[str, int]
    X_warehouse: Fraction
    Y_warehouse: Fraction
    new_k: int


@dataclass(frozen=True)
class SizingReport:
    """What the sizer did.

    Attributes:
        config: The sized configuration, or None when an error leaves none.
        inputs: Every input as decimal text, by dotted path.
        values: Every intermediate value by its name, as exact fractions (an integer result has denominator 1).
        candidates: The warehouse pairs the search examined.
        iterations: The steps of the iteration of ``k``, when it was iterated.
        k_mode: How ``k`` was obtained: ``given``, ``estimated_once`` or ``iterated``.
        utilizations: The nominal utilisations on the final counts, in this order: ``lines``, ``A``, ``B``, ``C``,
            ``docks``, ``staging`` (an area held from its order's release to the end of loading),
            ``staging_from_retrieval`` (an area held from ``min(k, T_B)`` before the appointment) and ``aisles``
            (one active mission per rack aisle). None guarantees stability or the absence of backlogs.
        warnings: The warnings: a count given below its nominal estimate, a nominal utilisation at or above
            ``UTILIZATION_WARNING_THRESHOLD``, and the warnings of validation.
        errors: The errors; empty when the sizing succeeded.
    """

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
        """The report as JSON-ready data.

        Returns:
            A dictionary: fractions and decimals as decimal text, counts as integers, the configuration in its JSON
            form with its numbers as decimal text.
        """
        return {
            "config": None if self.config is None else jsonable(self.config.to_dict()),
            "inputs": dict(self.inputs),
            "values": jsonable(self.values),
            "candidates": jsonable(self.candidates),
            "iterations": jsonable(self.iterations),
            "k_mode": self.k_mode,
            "utilizations": jsonable(self.utilizations),
            "warnings": jsonable(self.warnings),
            "errors": jsonable(self.errors),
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

    def __init__(self, config: PlantConfig, t_prod: Fraction) -> None:
        self.config = config
        demand = config.demand
        interarrival, lead = cast("Dist", demand.order_interarrival_time), cast("Dist", demand.order_lead_time)
        deviation = cast("Dist", demand.arrival_deviation)
        self.Q = cast("int", demand.Q)
        self.T = interarrival.mean
        self.L_min = cast("Fraction", lead.lower)
        self.t_prod = t_prod
        self.inputs: dict[str, str] = {
            "demand.Q": str(self.Q),
            "demand.T": decimal_text(self.T),
            "demand.L_min": decimal_text(self.L_min),
            "demand.deviation_min": decimal_text(cast("Fraction", deviation.lower)),
            "demand.t_prod": decimal_text(t_prod),
        }
        self.line_utilization = self.target("production.line_utilization")
        self.dock_utilization = self.target("docks.dock_utilization")
        self.target_occupancy = self.target("warehouse.target_occupancy")
        self.fleet_utilization = {f: self.target(f"fleets.fleet_utilization.{f}") for f in _FLEETS}
        self.fleet_availability = {f: self.target(f"fleets.fleet_availability.{f}") for f in _FLEETS}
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

    def target(self, path: str) -> Fraction:
        """The target at ``path``, recorded as an input by its value: ``0.80`` as ``0.8``."""
        value = exact(self.config.get(path))
        self.inputs[path] = decimal_text(value)
        return value

    def num(self, path: str) -> Fraction:
        """The exact value at ``path``, recorded as an input."""
        value = self.config.get(path)
        self.inputs[path] = _text(value)
        return exact(value)

    def origin(self, path: str) -> str:
        """The origin of the value at ``path`` in words."""
        return _ORIGIN_TEXT[self.config.origin(path)]

    def count(self, out: _Pass, name: str, auto: int) -> int:
        """A count present in the configuration, else its nominal estimate; a present count below the estimate
        is kept and warned, the warning naming its origin."""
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
                    "below_nominal",
                    "warning",
                )
            )
        return given

    def size_with(self, k: Fraction) -> _Pass:
        """One pass of the sizing, in its fixed order, with ``k`` as the production lead; stops at the first error.
        Demand;
        docks: ``d_transverse``, ``d_C_outbound``, ``t_cycle_C``, ``t_dock_nominal``, ``N_docks_auto`` and
        ``Y_docks``; warehouse: capacity, the given pair or the search and the footprint;
        placement ``Y_layout = max(Y_warehouse, Y_docks)``; heights; ``d_A``,
        ``t_line_occupancy``, ``d_B``, the missions and ``N_lines_auto``, ``N_f_auto``; a count present is
        kept; then ``M``, ``c_Q``, ``T_production_A``, ``T_B_preliminary``, ``T_B``, ``k_reference`` and
        ``k_estimated``."""
        out = _Pass()
        val = out.values
        # demand
        Q, T, t_prod = self.Q, self.T, self.t_prod
        lambda_p = Q / T
        val.update(T=T, lambda_p=lambda_p, t_prod=t_prod)
        # docks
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
        t_dock_nominal = Q * t_cycle_C
        N_docks_auto = ceil(t_dock_nominal / (T * self.dock_utilization))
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
        # warehouse
        w = self.warehouse
        coverage = lambda_p * k
        required = ceil(coverage / self.target_occupancy)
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
        # heights
        for j, height in enumerate(w.level_heights()):
            val[f"level_height_{j}"] = height
        h = w.mean_height
        val["h"] = h
        # lines and fleets
        A = lambda name: self.num(f"fleets.A.{name}")  # noqa: E731
        B = lambda name: self.num(f"fleets.B.{name}")  # noqa: E731
        d_A = self.num("network.d_1") + Y_warehouse / 3 + X_warehouse / 2
        t_line_occupancy = t_prod + d_A / A("v_unloaded") + A("t_pickup_base")
        N_lines_auto = max(1, ceil(lambda_p * t_line_occupancy / self.line_utilization))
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
        # the rack aisles' utilisation: t_mission_B without its loaded travel and drop-off, and one service aisle across
        # the spans of each unit module.
        t_aisle_B = d_B / B("v_unloaded") + B("t_pickup_base") + h / B("v_lift_unloaded") + h / B("v_descent_loaded")
        n_aisles = N_y if w.layout == "longitudinal" else N_x
        auto = {
            f: ceil(lambda_p * t_mission[f] / (self.fleet_utilization[f] * self.fleet_availability[f])) for f in _FLEETS
        }
        val.update(d_A=d_A, t_line_occupancy=t_line_occupancy, N_lines_auto=Fraction(N_lines_auto))
        val.update(t_mission_A=t_mission["A"], d_B=d_B, t_mission_B=t_mission["B"], t_mission_C=t_mission["C"])
        val.update(t_aisle_B=t_aisle_B, n_aisles=Fraction(n_aisles))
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
        # k
        M = min(N_lines, N["A"])
        c_Q = ceil(Fraction(Q, STAGING_ROWS))
        T_production_A = ceil(Fraction(Q, M)) * (t_prod + t_mission["A"])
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
        """The given pair, or the smallest admissible pair of the search; None after an error.
        A given pair whose capacity is below ``required_capacity`` is warned."""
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
                        "below_nominal",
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
                    "zero_capacity",
                )
            )
            return None
        return self.search(out, required, module_count)

    def search(self, out: _Pass, required: int, module_count: int) -> tuple[int, int] | None:
        """The warehouse search: every pair of the two intervals around the estimates, the smallest admissible by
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
                    "no_admissible_warehouse",
                )
            )
            return None
        best = min(admissible, key=lambda c: (c.N_x * c.N_y, c.N_x))
        return best.N_x, best.N_y


_ORIGIN_TEXT = {"given": "given by hand", "computed": "computed by an earlier sizing", "default": "a default"}
"""How a warning names the origin of a value it keeps: a value already in the configuration is kept whatever
its origin, and the text says where it came from."""

UTILIZATION_WARNING_THRESHOLD = Fraction(17, 20)
"""A nominal utilisation at or above this value is warned about: 0.85. The formulas are nominal, so no value of it
separates a plant that queues from one that does not: the warning is a prompt to look at the plant."""

_UTILIZATION_NAMES = {
    "lines": "the production lines",
    "A": "fleet A",
    "B": "fleet B",
    "C": "fleet C",
    "docks": "the docks",
    "staging_from_retrieval": "the staging areas from the retrieval start",
    "aisles": "the rack aisles",
}
"""How a utilisation warning names each utilisation."""

_UTILIZATION_NOT_WARNED = frozenset({"staging"})
"""The utilisations that are reported and never warned about: ``staging``, the staging areas held from the release.
It is above 1 in plants that run without late orders, since an order assigned later holds its area for less, and below
the threshold in plants that collapse, so no threshold on it separates them."""

_UTILIZATION_ASSUMPTIONS = {
    "staging_from_retrieval": (
        "it counts an area from min(k, T_B) before the appointment, with the nominal T_B of the sizing, to the end "
        "of loading, a lower bound of the time an order holds an area under an area-assignment policy that stages it "
        "by its appointment; AssignAtRetrievalStart starts at its own T_B(q) plus its margin, one more T_B(q) by "
        "default, and its T_B(q) is 1.47 to 1.93 times this T_B in the reference scenarios measured and the realistic "
        "example, so it holds an area longer"
    ),
    "aisles": (
        "it counts an aisle as held by each A mission from its confirmation to its end and by each B mission until its "
        "pick-up and the descent after it, one active mission per rack aisle as the named missions policies keep"
    ),
}
"""What a warned utilisation assumes, said in its warning."""


def _utilization_warnings(utilizations: Mapping[str, Fraction]) -> list[Problem]:
    """One warning for each nominal utilisation at or above ``UTILIZATION_WARNING_THRESHOLD``, in the report's order;
    ``staging`` is not warned, and the configuration is not changed."""
    threshold = decimal_text(UTILIZATION_WARNING_THRESHOLD)
    warnings: list[Problem] = []
    for name, value in utilizations.items():
        if name in _UTILIZATION_NOT_WARNED or value < UTILIZATION_WARNING_THRESHOLD:
            continue
        text = decimal_text(value)
        thousandths = (value * 1000 + Fraction(1, 2)) // 1  # the display rounds, the comparison above is exact
        shown = text if "/" not in text else f"{text}, about {thousandths // 1000}.{thousandths % 1000:03d}"
        assumption = f"; {_UTILIZATION_ASSUMPTIONS[name]}" if name in _UTILIZATION_ASSUMPTIONS else ""
        warnings.append(
            Problem(
                f"utilizations.{name}",
                text,
                f"the nominal utilisation of {_UTILIZATION_NAMES[name]} is {shown}, at or above {threshold}, the "
                f"threshold of this warning{assumption}; the formulas are nominal and guarantee neither punctuality "
                "nor the absence of queues; the configuration is not changed",
                "high_utilization",
                "warning",
            )
        )
    return warnings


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


def size(base: PlantConfig, *, pallet_shares: Mapping[str, Exact] | None = None) -> SizingReport:
    """Size a plant for its demand: compute the counts a configuration does not give.

    The counts are ``N_docks``, ``N_x`` and ``N_y`` (together), ``N_lines``, ``N_A``, ``N_B`` and ``N_C``. A count
    present in `base` is kept, whatever its origin, and warned about when it is below its nominal estimate; an
    absent one is computed. The order is fixed: demand, docks, warehouse, nominal times, lines and fleets,
    placement, then ``k``.

    ``k`` is used as given. Omitted with the warehouse given, it is estimated once. Omitted with the warehouse
    computed, it is iterated to a fixed point from ``k_initial``, since each depends on the other; a failure reports
    the iterations and no ``k``. ``L_min >= k`` is checked after.

    The function is pure and computes in exact fractions. Its formulas are nominal: they guarantee neither
    punctuality nor the absence of queues.

    Args:
        base: The configuration to complete, with the demand and the targets to size for. The counts and ``k`` may be
            absent; ``search_radius`` is required when the warehouse is computed.
        pallet_shares: The pallet share of each SKU by id, as numbers or decimal text; :func:`demand_shares` gives
            those of the built-in demand. Normalised to sum 1, they weigh the SKUs' production times, so they are
            needed only when these times differ; equal shares are never assumed.

    Returns:
        The report: every input and intermediate value, the nominal utilisations, the warnings and the errors. Its
        ``config`` has every count and ``k`` filled, the computed ones with origin ``computed``, and its defaults
        filled (a parking capacity takes its computed vehicle count). After any error ``config`` is None and nothing
        is sized.

    Raises:
        ConfigError: A demand field the sizer reads or a target of `base` has a validation error, or the pallet
            shares are needed and absent, name an unknown SKU, are negative, are not numbers or are all zero. Every
            other error is in the report.
    """
    # without k: a k above L_min is an error of the report, not of the demand
    _raise_errors(base.replace("production.k", None), _DEMAND_PATHS, complete=False)
    config = base.with_defaults()
    t_prod = _production_time(config, pallet_shares)
    _raise_errors(base, _TARGET_PATHS, complete=False)
    mode = _k_mode(base)
    problems = validate(base, complete=False)
    errors = [p for p in problems if p.severity == "error"]
    notes = [p for p in problems if p.severity != "error"]
    if (base.warehouse.N_x is None) != (base.warehouse.N_y is None):
        missing = "warehouse.N_x" if base.warehouse.N_x is None else "warehouse.N_y"
        errors.append(
            Problem(missing, "missing", "N_x and N_y are given by hand or computed together", "warehouse_pair")
        )
    elif base.warehouse.N_x is None and base.warehouse.search_radius is None:
        constraint = "warehouse.search_radius is required when the sizer computes N_x and N_y"
        errors.append(Problem("warehouse.search_radius", "missing", constraint, "missing_value"))
    if errors:
        return SizingReport(None, {}, {}, (), (), mode, {}, tuple(notes), tuple(errors))

    sizer = _Sizer(config, t_prod)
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
                "below_nominal",
                "warning",
            )
        )
    if k > sizer.L_min:
        errors.append(
            Problem(
                "production.k",
                decimal_text(k),
                f"L_min >= k: k = {decimal_text(k)} is above L_min = {decimal_text(sizer.L_min)}, the "
                "lower bound of order_lead_time; k is not truncated",
                "k_above_lead_time",
            )
        )
    # the utilisations of the staging areas from the retrieval start and of the rack aisles
    counts, lambda_p, T = final.counts, val["lambda_p"], sizer.T
    areas_time = T * sizer.p * counts["N_docks"]
    utilizations = {
        "lines": lambda_p * val["t_line_occupancy"] / counts["N_lines"],
        **{f: lambda_p * val[f"t_mission_{f}"] / counts[f"N_{f}"] for f in _FLEETS},
        "docks": val["t_dock_nominal"] / (T * counts["N_docks"]),
        "staging": (k + val["t_dock_nominal"]) / areas_time,
        "staging_from_retrieval": (min(k, val["T_B"]) + val["t_dock_nominal"]) / areas_time,
        "aisles": lambda_p * (val["t_mission_A"] + val["t_aisle_B"]) / val["n_aisles"],
    }
    warnings += _utilization_warnings(utilizations)
    return SizingReport(
        None if errors else _configured(base, sizer, counts, k),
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
    "zero_capacity": "the required capacity is 0, so the warehouse cannot be computed",
    "no_admissible_warehouse": "no admissible warehouse",
}
"""The errors that stop a pass of the sizer, as an iteration's failure names them."""


def _iterate(sizer: _Sizer, iterations: list[Iteration]) -> tuple[_Pass, Fraction | None]:
    """The fixed point of ``k`` with the warehouse computed, from ``k_initial``; each step is recorded in
    ``iterations``. Returns the last pass and the accepted ``k``, or None with the failure in the pass's errors."""
    k_current = sizer.num("production.k_initial")
    limit: int = sizer.config.production.max_iterations_k  # ty: ignore[invalid-assignment]
    sizer.inputs["production.max_iterations_k"] = str(limit)
    visited: set[Fraction] = set()
    out = _Pass()
    for _ in range(limit):
        out = sizer.size_with(k_current)
        if out.errors:
            causes = "; ".join(_PASS_FAILURES[p.rule] for p in out.errors)
            failure = (
                f"the iteration of k stopped at k = {decimal_text(k_current)}: {causes}; "
                f"iterations: {_log(iterations) or 'none'}; give k by hand or change the parameters"
            )
            out.errors.append(Problem("production.k", "missing", failure, "k_not_converged"))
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
            out.errors.append(Problem("production.k", "missing", failure, "k_not_converged"))
            return out, None
        k_current = Fraction(new_k)
    failure = (
        f"the iteration of k did not converge in max_iterations_k = {limit} iterations: {_log(iterations)}; give k by "
        "hand or change the parameters"
    )
    out.errors.append(Problem("production.k", "missing", failure, "k_not_converged"))
    return out, None


def _configured(base: PlantConfig, sizer: _Sizer, counts: Mapping[str, int], k: Fraction) -> PlantConfig:
    """The configuration of a successful sizing: the computed counts and ``k`` with origin ``computed``; no other value
    is touched. The defaults are filled last, so a parking capacity takes its computed vehicle count."""
    config = base
    for name, path in _COUNT_PATHS.items():
        if sizer.given[name] is None:
            config = config.replace(path, counts[name], origin="computed")
    if sizer.k_given is None:
        config = config.replace("production.k", k, origin="computed")
    return config.with_defaults()
