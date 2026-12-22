"""Validation of the plant configuration: every problem is listed, none is corrected.

``validate`` reads the configuration with its defaults filled and returns one ``Problem`` for each violated
constraint: its parameter path, the value as given, the constraint in words naming every parameter involved, and the
identifier of the rule. Nothing is rounded, truncated or replaced, and the configuration given is never changed.
Parameters of a mode that is not selected are neither required nor checked: the composition modes, the
battery when inactive, and the shared management of A and B. A check that needs a value that is itself invalid or
absent waits for it, so one fault is listed once and not again in every rule that reads it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Any, Literal

from simulatte.environment import SEED_LIMIT
from simulatte.intralogistics.plant.config import (
    _DIST_PARAMS,
    STAGING_COLUMNS,
    STAGING_ROWS,
    STAGING_WIDTH,
    TRUCK_BED_LENGTH,
    TRUCK_BED_WIDTH,
    L_STAGING,
    CustomComposer,
    Dist,
    PlantConfig,
    ProfileSpec,
    Profiles,
    SkuRecord,
    VehicleConfig,
    _is_count,
)
from simulatte.intralogistics.plant.exact import decimal_text, exact, tied

Severity = Literal["error", "warning", "notice"]

_SEVERITY_ORDER: dict[str, int] = {"error": 0, "warning": 1, "notice": 2}
_FLEETS = ("A", "B", "C")
_LIFTED_FLEETS = ("A", "B")
_VEHICLE_FIELDS = (
    "v_loaded",
    "v_unloaded",
    "acceleration",
    "deceleration",
    "t_pickup_base",
    "t_dropoff_base",
    "v_lift_loaded",
    "v_lift_unloaded",
    "v_descent_loaded",
    "v_descent_unloaded",
    "vehicle_length",
    "min_gap",
    "vehicle_width",
)
_LIFT_FIELDS = frozenset(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"))


@dataclass(frozen=True)
class Problem:
    """One violated constraint of a configuration.

    Attributes:
        path: The dotted path of the parameter, or of the first of several.
        value: The value as given: decimal text, a distribution as ``uniform(5, 5)``, ``missing`` for an absent one.
        constraint: The violated constraint in words, naming every parameter involved.
        rule: The name of the violated rule, such as ``invalid_value`` or ``parking_capacity``, shown in brackets by
            ``str()``. Problems of one rule share it; it is a label to group and filter by.
        severity: ``error`` (the default: the plant cannot be built), ``warning`` or ``notice``.
    """

    path: str
    value: str
    constraint: str
    rule: str
    severity: Severity = "error"

    def __str__(self) -> str:
        return f"{self.severity}: {self.path} = {self.value}: {self.constraint} [{self.rule}]"


class ConfigError(ValueError):
    """A configuration that does not validate; ``str()`` lists the problems, one per line, and `problems` holds them."""

    problems: tuple[Problem, ...]

    def __init__(self, problems: Sequence[Problem]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(str(p) for p in self.problems))


def _show(value: Any) -> str:
    """A value as text: decimal text for numbers (a ``Decimal`` as it was written, never an exponent), a distribution
    as ``form(parameters)``, ``missing`` for None."""
    if value is None:
        return "missing"
    if isinstance(value, Dist):
        return _show_dist(value)
    if isinstance(value, Decimal):
        return format(value, "f") if value.is_finite() else str(value)
    if isinstance(value, Fraction):
        return decimal_text(value)
    return repr(value) if isinstance(value, str) else str(value)


def _show_dist(dist: Dist) -> str:
    params = dist.params if isinstance(dist.params, Mapping) else {}
    names = _DIST_PARAMS.get(dist.form, ()) if isinstance(dist.form, str) else ()
    return f"{dist.form}({', '.join(_show(params[n]) for n in names if n in params)})"


def _bounds_text(gt: Any, ge: Any, le: Any) -> str:
    parts = []
    if gt is not None:
        parts.append(f"greater than {gt}")
    if ge is not None:
        parts.append(f"at least {ge}")
    if le is not None:
        parts.append(f"at most {le}")
    return " and ".join(parts)


def _is_real(value: Any) -> bool:
    return isinstance(value, Decimal) and value.is_finite()


def _read(value: Any, *, zero: bool = False) -> Fraction | None:
    """The exact value of a real above 0 (at least 0 with ``zero``); None for a value that is absent or wrong, which
    another rule reports."""
    if not _is_real(value):
        return None
    x = exact(value)
    return x if x > 0 or (zero and x == 0) else None


_SERVICE_POINTS = {
    "line": "production line",
    "rack slot": "first rack slot of an aisle",
    "row": "first position of a staging row",
    "dock": "dock",
}
"""How a service point of ``junction_distances`` is named in a problem."""


def junction_distances(config: PlantConfig) -> dict[str, dict[str, Fraction]]:
    """The distance, in metres, from each kind of service point to the junction it is reached through, by fleet.

    The junction is where the path to the service point meets the rest of the network: for a line or a dock, the
    backbone node its path ends at; for the first position of a staging row, the backbone node of the row's access;
    for the first rack slot of an aisle, the crossing of the aisle with an end or cross aisle, and in a longitudinal
    warehouse also the backbone node of the aisle's access. Fleet A serves lines and rack slots, B rack slots and rows,
    C rows and docks. A kind whose parameters are absent or wrong is left out.

    Args:
        config: The configuration; its defaults are filled in first.

    Returns:
        For each of ``A``, ``B`` and ``C``, the distance of each kind of service point (``line``, ``rack slot``,
        ``row``, ``dock``) it serves, as an exact fraction.
    """
    c = config.with_defaults()
    n, w = c.network, c.warehouse
    d_1, d_2, d_3 = (_read(getattr(n, name)) for name in ("d_1", "d_2", "d_3"))

    # From the first vertical of an aisle to the end of its rack: half a bay.
    front, upright = _read(w.pallet_front), _read(w.upright_thickness)
    clearance = _read(w.side_clearance, zero=True)
    slot: dict[str, Fraction | None] = {"A": None, "B": None}
    if front is not None and upright is not None and clearance is not None:
        offset = upright + clearance + front / 2
        cross = _read(w.l_cross_aisles)
        longitudinal = w.warehouse_layout == "longitudinal"
        crossings = longitudinal and _is_count(w.n_cross_aisles) and (w.n_cross_aisles or 0) > 0
        for fleet, d in (("A", d_1), ("B", d_2)):
            ways = []
            if cross is not None and (crossings or w.warehouse_layout == "transverse"):
                ways.append(offset + cross / 2)
            if longitudinal and d is not None:
                ways.append(offset + d / 2)
            slot[fleet] = min(ways, default=None)

    # From the first column to the edge of the staging area: the margin of the grid and half a pallet.
    side_1, side_2 = _read(w.pallet_side_1), _read(w.pallet_side_2)
    margin: Fraction | None = None
    if side_1 is not None and side_2 is not None and STAGING_COLUMNS * max(side_1, side_2) <= exact(L_STAGING):
        margin = (exact(L_STAGING) - (STAGING_COLUMNS - 1) * max(side_1, side_2)) / 2

    def row(d: Fraction | None) -> Fraction | None:
        return None if margin is None or d is None else d / 2 + margin

    found: dict[str, dict[str, Fraction | None]] = {
        "A": {"line": None if d_1 is None else d_1 / 2, "rack slot": slot["A"]},
        "B": {"rack slot": slot["B"], "row": row(d_2)},
        "C": {"row": row(d_3), "dock": None if d_3 is None else d_3 / 2},
    }
    return {f: {point: x for point, x in points.items() if x is not None} for f, points in found.items()}


class _Checker:
    def __init__(self, config: PlantConfig, complete: bool) -> None:
        self.config = config
        self.complete = complete
        self.problems: list[Problem] = []

    # -- building blocks ------------------------------------------------------------------------------------------

    def add(
        self,
        path: str,
        value: Any,
        constraint: str,
        rule: str,
        severity: Severity = "error",
        *,
        text: str | None = None,
    ) -> None:
        """Record a problem; ``text`` is the value already rendered, for one that stands for several."""
        self.problems.append(Problem(path, _show(value) if text is None else text, constraint, rule, severity))

    def num(
        self,
        path: str,
        value: Any,
        kind: Literal["count", "real"],
        *,
        gt: Any = None,
        ge: Any = None,
        le: Any = None,
        required: bool = False,
        rule: str = "invalid_value",
    ) -> Fraction | None:
        """Check a number; returns its exact value when it is of the kind and in range."""
        if value is None:
            if required:
                self.add(path, None, f"{path} is required and has no default", "missing_value")
            return None
        if kind == "count":
            if not _is_count(value):
                self.add(
                    path, value, f"{path} must be an integer; a boolean, a decimal or text is not one", "wrong_type"
                )
                return None
        elif not _is_real(value):
            self.add(path, value, f"{path} must be a finite number; a boolean or text is not one", "wrong_type")
            return None
        x = exact(value)
        outside = (gt is not None and x <= gt) or (ge is not None and x < ge) or (le is not None and x > le)
        if outside:
            self.add(path, value, f"{path} must be {_bounds_text(gt, ge, le)}", rule)
            return None
        return x

    def one_of(self, path: str, value: Any, options: tuple[Any, ...]) -> Any:
        """Check a choice; returns the value when it is one of ``options``."""
        if value is None:
            self.add(path, None, f"{path} is required and has no default", "missing_value")
            return None
        if value not in options:
            self.add(path, value, f"{path} must be one of {', '.join(repr(o) for o in options)}", "invalid_value")
            return None
        return value

    def shares(self, path: str, value: Any) -> None:
        """Three shares or probabilities, each in [0, 1], that sum to 1."""
        if value is None:
            self.add(path, None, f"{path} is required and has no default", "missing_value")
            return
        if not isinstance(value, Mapping):
            self.add(path, value, f"{path} must give the shares of A, B and C", "invalid_value")
            return
        missing = [f for f in _FLEETS if value.get(f) is None]
        if missing:
            shown = ", ".join(f"{f}={_show(value.get(f))}" for f in _FLEETS)
            self.add(path, None, f"{path} is missing the share of {', '.join(missing)}", "missing_value", text=shown)
        items = value
        # The shares that are present are checked whether or not another is missing; no sum without all three.
        parts = [self.num(f"{path}.{f}", items[f], "real", ge=0, le=1) for f in _FLEETS if f not in missing]
        valid = [x for x in parts if x is not None]
        if not missing and len(valid) == len(_FLEETS):
            shown = ", ".join(f"{f}={_show(items[f])}" for f in _FLEETS)
            self.check_sum(path, valid, shown, f"the shares of {path}")

    def table(self, path: str, value: Any) -> Mapping[str, Any]:
        """A value kept per fleet must be a mapping; anything else is listed and read as empty."""
        if isinstance(value, Mapping):
            return value
        self.add(path, value, f"{path} must give a value for each of A, B and C", "invalid_value")
        return {}

    def check_sum(self, path: str, parts: Sequence[Fraction], shown: str, what: str) -> None:
        """A set of probabilities or shares sums to 1 within 10^-12."""
        total = sum(parts, Fraction(0))
        if not tied(total, 1):
            self.add(
                path,
                None,
                f"{what} must sum to 1 within 10^-12 (the sum is {decimal_text(total)})",
                "shares_sum",
                text=shown,
            )

    # -- distributions -----------------------------------------------------------------------------

    def dist(self, path: str, value: Any, forms: tuple[str, ...]) -> Dist | None:
        """Check one distribution: its form, its parameters and the forms `allowed` for this parameter; returns it when
        valid."""
        if not isinstance(value, Dist):
            self.add(
                path, value, f"{path} must be a distribution given by its form and parameters", "distribution_form"
            )
            return None
        form = value.form
        if not isinstance(form, str) or form not in _DIST_PARAMS:
            self.add(
                path,
                value,
                f"{path} has the unknown form {form!r}; the forms are {', '.join(_DIST_PARAMS)}",
                "distribution_form",
            )
            return None
        if form not in forms:
            self.add(
                path,
                value,
                f"{form} is not allowed for {path}; allowed: {', '.join(forms)}",
                "distribution_not_allowed",
            )
            return None
        names = _DIST_PARAMS[form]
        params = value.params if isinstance(value.params, Mapping) else {}
        if set(params) != set(names) or not all(_is_real(params[n]) for n in names):
            self.add(
                path,
                value,
                f"{form} takes exactly the parameters {', '.join(names)}, each a finite number",
                "distribution_form",
            )
            return None
        p = {n: exact(params[n]) for n in names}
        faults = _form_faults(form, p)
        for fault in faults:
            self.add(path, value, f"{path}: {fault}", "distribution_parameters")
        return None if faults else value


def _form_faults(form: str, p: Mapping[str, Fraction]) -> list[str]:
    """The violated constraints on the parameters of a distribution of known form and finite parameters: ``min < max``,
    ``min <= mode <= max``, a positive mean, shape and scale."""
    faults: list[str] = []
    if form == "exponential" and p["mean"] <= 0:
        faults.append("an exponential requires mean > 0")
    if form == "gamma":
        faults.extend(f"a gamma requires {n} > 0" for n in ("shape", "scale") if p[n] <= 0)
    if form in ("uniform", "triangular") and p["min"] >= p["max"]:
        if p["min"] == p["max"]:
            faults.append(f"a {form} requires min < max; for a single value write constant({decimal_text(p['min'])})")
        else:
            faults.append(f"a {form} requires min < max")
    if form == "triangular" and not p["min"] <= p["mode"] <= p["max"]:
        faults.append("a triangular requires min <= mode <= max")
    return faults


def _lower(dist: Dist | None) -> Fraction | None:
    """The lower bound of a valid constant, uniform or triangular."""
    return None if dist is None else dist.lower


class _Validator(_Checker):
    def run(self) -> None:
        """Every part of the configuration in order, the fleets before the network (the parking capacities are checked
        against their counts)."""
        self.demand()
        k = self.production()
        self.lead_times(k)
        self.docks()
        self.warehouse()
        counts = self.fleets()
        self.network(counts)
        self.bodies()
        self.energy()
        self.run_parameters()

    # -- demand ---------------------------------------------------------------------------------------------------

    def demand(self) -> None:
        """The demand: ``sku_count``, ``Q``, the loading allowance, the SKU records and the composition."""
        d = self.config.demand
        count = self.num("demand.sku_count", d.sku_count, "count", gt=0)
        self.num("demand.Q", d.Q, "count", ge=1, le=33)
        self.num("demand.loading_time_allowance", d.loading_time_allowance, "real", ge=0)
        known = self.sku_records(d.skus)
        if count is not None and isinstance(d.skus, tuple) and d.skus and len(d.skus) != count:
            self.add(
                "demand.sku_count",
                d.sku_count,
                f"sku_count ({count}) must equal the number of SKU records in skus ({len(d.skus)})",
                "invalid_value",
            )
        composition = d.composition
        if composition is None:
            return
        if isinstance(composition, Profiles):
            self.profiles(composition, known)
        elif isinstance(composition, CustomComposer):
            self.custom(composition)
        else:
            self.add("demand.composition", composition, "composition must be profiles or custom", "invalid_value")

    def sku_records(self, skus: Any) -> set[str] | None:
        """Check the SKU records (at least one, unique ids, optional class and production time); the ids when all are
        usable. An empty list is a problem: every order would name an unknown SKU (``sku_count > 0``)."""
        if skus is None:
            return None
        if not isinstance(skus, tuple):
            self.add("demand.skus", skus, "skus must be an ordered list of SKU records", "invalid_value")
            return None
        if not skus:
            self.add("demand.skus", None, "skus must hold at least one SKU record", "invalid_value", text="[]")
            return None
        ids: list[str] = []
        usable = True
        for i, sku in enumerate(skus):
            path = f"demand.skus.{i}"
            if not isinstance(sku, SkuRecord):
                self.add(path, sku, "an entry of skus must be an SKU record", "invalid_value")
                usable = False
                continue
            if not isinstance(sku.id, str) or not sku.id:
                self.add(f"{path}.id", sku.id, "a SKU id must be non-empty text", "invalid_value")
                usable = False
            elif sku.id in ids:
                self.add(f"{path}.id", sku.id, f"SKU ids must be unique; {sku.id!r} appears twice", "invalid_value")
                usable = False
            else:
                ids.append(sku.id)
            if sku.sku_class is not None and sku.sku_class not in _FLEETS:
                self.add(f"{path}.sku_class", sku.sku_class, "a SKU class must be 'A', 'B' or 'C'", "invalid_value")
            self.num(f"{path}.pallet_production_time", sku.pallet_production_time, "real", gt=0)
        return set(ids) if usable else None

    def custom(self, composer: CustomComposer) -> None:
        """A custom composer has an identity, a version and a record of parameters."""
        base = "demand.composition"
        for name in ("identity", "version"):
            value = getattr(composer, name)
            if not isinstance(value, str) or not value:
                self.add(f"{base}.{name}", value, f"the composer's {name} must be non-empty text", "invalid_value")
        if not isinstance(composer.parameters, Mapping):
            self.add(
                f"{base}.parameters", composer.parameters, "the composer's parameters must be a record", "invalid_value"
            )

    def profiles(self, p: Profiles, known: set[str] | None) -> None:
        """Composition by profiles: what each mode requires; a mode not chosen is not read."""
        base = "demand.composition"
        count = self.num(f"{base}.profile_count", p.profile_count, "count", gt=0, required=True)
        mode = self.one_of(f"{base}.profile_mode", p.profile_mode, ("manual", "automatic"))
        concentration = self.one_of(f"{base}.concentration_mode", p.concentration_mode, ("simplified", "advanced"))
        if mode == "manual":
            self.manual_profiles(p.profiles, known, advanced=concentration == "advanced")
            if concentration == "simplified" and self.config.origin(f"{base}.concentration_mode") == "default":
                self.unnamed_mode(p.profiles)
        if mode == "automatic":
            self.shares(f"{base}.code_shares", p.code_shares)
            self.shares(f"{base}.pallet_shares", p.pallet_shares)
            self.per_sku_limits(p, count)
            self.num(f"{base}.profile_seed", p.profile_seed, "count", required=True)
            self.num(f"{base}.class_share_ratio", p.class_share_ratio, "real", ge=1)
            self.num(f"{base}.max_profile_attempts", p.max_profile_attempts, "count", gt=0)
            self.num(f"{base}.share_split_concentration", p.share_split_concentration, "real", gt=0)
        if concentration == "simplified":
            self.num(f"{base}.mono_sku_percentage", p.mono_sku_percentage, "real", ge=0, le=100)
            self.alpha_search(p)

    def unnamed_mode(self, profiles: Any) -> None:
        """The default of ``concentration_mode`` (simplified) never discards a concentration
        the user gave. Manual profiles with an ``alpha`` of origin ``given`` and no mode named are refused, so that the
        mode is named; an ``alpha`` written by ``prepare_demand`` (origin ``computed``) is not the user's."""
        if not isinstance(profiles, tuple):
            return
        base = "demand.composition"
        given = [
            spec.id
            for i, spec in enumerate(profiles)
            if isinstance(spec, ProfileSpec)
            and spec.alpha is not None
            and self.config.origin(f"{base}.profiles.{i}.alpha") != "computed"
        ]
        if given:
            self.add(
                f"{base}.concentration_mode",
                None,
                f"the profiles {', '.join(repr(g) for g in given)} give alpha and no concentration mode is named: "
                "name concentration_mode 'advanced' to use these alphas, or 'simplified' to have them calibrated "
                "(the default, simplified, would replace them)",
                "missing_value",
                text="absent (default 'simplified')",
            )

    def manual_profiles(self, profiles: Any, known: set[str] | None, *, advanced: bool) -> None:
        """The profiles of the manual mode, their support, probabilities and alpha."""
        base = "demand.composition.profiles"
        if profiles is None:
            self.add(base, None, f"{base} is required with manual profiles and has no default", "missing_value")
            return
        if not isinstance(profiles, tuple):
            self.add(base, profiles, "profiles must be an ordered list of profile records", "profile_record")
            return
        ids: list[str] = []
        probabilities: list[Fraction | None] = []
        for i, spec in enumerate(profiles):
            path = f"{base}.{i}"
            if not isinstance(spec, ProfileSpec):
                self.add(path, spec, "an entry of profiles must be a profile record", "profile_record")
                probabilities.append(None)
                continue
            if not isinstance(spec.id, str) or not spec.id or spec.id in ids:
                self.add(f"{path}.id", spec.id, "a profile id must be non-empty text and unique", "profile_record")
            else:
                ids.append(spec.id)
            self.profile_support(path, spec, known)
            probabilities.append(self.num(f"{path}.probability", spec.probability, "real", ge=0, le=1, required=True))
            if advanced:
                self.num(f"{path}.alpha", spec.alpha, "real", gt=0, required=True)
        valid = [x for x in probabilities if x is not None]
        if valid and len(valid) == len(probabilities):
            shown = ", ".join(_show(spec.probability) for spec in profiles)
            self.check_sum(base, valid, shown, "the profile probabilities")

    def profile_support(self, path: str, spec: ProfileSpec, known: set[str] | None) -> None:
        """A profile's support: a non-empty ordered list of distinct known SKUs with one positive weight each."""
        skus, weights = spec.skus, spec.weights
        if not isinstance(skus, tuple) or not skus:
            self.add(f"{path}.skus", skus, "a profile needs a non-empty list of SKUs", "profile_record")
            return
        ids = [s for s in skus if isinstance(s, str)]
        if len(ids) != len(skus):
            self.add(
                f"{path}.skus",
                skus,
                "the SKUs of a profile must be given by their ids, which are text",
                "profile_record",
            )
        if len(set(ids)) != len(ids):
            self.add(f"{path}.skus", skus, "the SKUs of a profile must be distinct", "profile_record")
        if known is not None:
            unknown = [s for s in ids if s not in known]
            if unknown:
                self.add(
                    f"{path}.skus",
                    skus,
                    f"the SKUs of a profile must be known; unknown: {', '.join(unknown)}",
                    "profile_record",
                )
        if not isinstance(weights, tuple) or len(weights) != len(skus):
            self.add(
                f"{path}.weights",
                weights,
                f"a profile needs one weight for each of its {len(skus)} SKUs",
                "profile_record",
            )
            return
        for j, weight in enumerate(weights):
            self.num(f"{path}.weights.{j}", weight, "real", gt=0, rule="profile_record")

    def per_sku_limits(self, p: Profiles, count: Fraction | None) -> None:
        """``1 <= profiles_per_sku_min <= profiles_per_sku_max <= profile_count`` (automatic mode)."""
        base = "demand.composition"
        lo = self.num(f"{base}.profiles_per_sku_min", p.profiles_per_sku_min, "count", ge=1, required=True)
        hi = self.num(f"{base}.profiles_per_sku_max", p.profiles_per_sku_max, "count", ge=1, required=True)
        if lo is not None and hi is not None and lo > hi:
            self.add(
                f"{base}.profiles_per_sku_min",
                p.profiles_per_sku_min,
                f"profiles_per_sku_min ({lo}) must be at most profiles_per_sku_max ({hi})",
                "invalid_value",
            )
        if hi is not None and count is not None and hi > count:
            self.add(
                f"{base}.profiles_per_sku_max",
                p.profiles_per_sku_max,
                f"profiles_per_sku_max ({hi}) must be at most profile_count ({count})",
                "invalid_value",
            )

    def alpha_search(self, p: Profiles) -> None:
        """The technical parameters of the simplified concentration search."""
        base = "demand.composition"
        b_lo = self.num(f"{base}.base_alpha_min", p.base_alpha_min, "real", gt=0)
        b_hi = self.num(f"{base}.base_alpha_max", p.base_alpha_max, "real", gt=0)
        s_lo = self.num(f"{base}.scale_alpha_min", p.scale_alpha_min, "real", gt=0)
        s_hi = self.num(f"{base}.scale_alpha_max", p.scale_alpha_max, "real", gt=0)
        if b_lo is not None and b_hi is not None and b_lo > b_hi:
            self.add(
                f"{base}.base_alpha_min",
                p.base_alpha_min,
                "base_alpha_min must be at most base_alpha_max",
                "invalid_value",
            )
        if s_lo is not None and s_hi is not None and s_lo >= s_hi:
            self.add(
                f"{base}.scale_alpha_min",
                p.scale_alpha_min,
                "scale_alpha_min must be less than scale_alpha_max",
                "invalid_value",
            )
        self.num(f"{base}.max_iterations_alpha", p.max_iterations_alpha, "count", gt=0)
        self.num(f"{base}.mono_tolerance", p.mono_tolerance, "real", gt=0)

    # -- production and the lead times ----------------------------------------------------------------------------

    def production(self) -> Fraction | None:
        """The production parameters; returns ``k`` when it is given and valid."""
        p = self.config.production
        self.num("production.pallet_production_time", p.pallet_production_time, "real", gt=0)
        self.num("production.N_lines", p.N_lines, "count", gt=0, required=self.complete)
        self.num("production.line_utilization", p.line_utilization, "real", gt=0, le=1)
        k = self.num("production.k", p.k, "real", ge=0, required=self.complete)
        self.num("production.safety_factor_k", p.safety_factor_k, "real", ge=1)
        self.num("production.k_initial", p.k_initial, "real", ge=0)
        self.num("production.max_iterations_k", p.max_iterations_k, "count", gt=0)
        return k

    def lead_times(self, k: Fraction | None) -> None:
        """The three distributions, then ``L_min >= k >= 0`` and ``L_min + deviation_min >= 0``."""
        d = self.config.demand
        interarrival = self.dist(
            "demand.order_interarrival_time", d.order_interarrival_time, ("constant", "exponential", "uniform", "gamma")
        )
        lower = _lower(interarrival)
        if lower is not None and lower <= 0:
            self.add(
                "demand.order_interarrival_time",
                d.order_interarrival_time,
                f"the support of order_interarrival_time needs a positive lower bound, not {decimal_text(lower)}",
                "distribution_not_allowed",
            )
        forms = ("constant", "uniform", "triangular")
        lead = self.dist("demand.order_lead_time", d.order_lead_time, forms)
        deviation = self.dist("demand.arrival_deviation", d.arrival_deviation, forms)
        lead_min = _lower(lead)
        if lead_min is None:
            return
        floor = Fraction(0) if k is None else k
        if lead_min < floor:
            given = "k is not given" if k is None else f"k = {decimal_text(k)}"
            self.add(
                "demand.order_lead_time",
                d.order_lead_time,
                f"L_min >= k >= 0: the lower bound of order_lead_time {_show(d.order_lead_time)} is "
                f"L_min = {decimal_text(lead_min)}, which is below {decimal_text(floor)} ({given})",
                "lead_time_bounds",
            )
        dev_min = _lower(deviation)
        if dev_min is not None and lead_min + dev_min < 0:
            self.add(
                "demand.order_lead_time",
                d.order_lead_time,
                f"L_min + deviation_min >= 0: order_lead_time {_show(d.order_lead_time)} has L_min = "
                f"{decimal_text(lead_min)} and arrival_deviation {_show(d.arrival_deviation)} has deviation_min = "
                f"{decimal_text(dev_min)}; the sum is {decimal_text(lead_min + dev_min)}",
                "lead_time_bounds",
            )

    # -- docks, warehouse -----------------------------------------------------------------------------------------

    def docks(self) -> None:
        """The dock and staging parameters."""
        k = self.config.docks
        self.num("docks.N_docks", k.N_docks, "count", gt=0, required=self.complete)
        self.num("docks.staging_areas_by_dock", k.staging_areas_by_dock, "count", ge=1, le=2)
        self.num("docks.g_s", k.g_s, "real", ge=0)
        self.num("docks.g_d", k.g_d, "real", ge=0)
        self.num("docks.dock_utilization", k.dock_utilization, "real", gt=0, le=1)

    def warehouse(self) -> None:
        """The warehouse and pallet parameters, the pallet format and the cross aisles."""
        w = self.config.warehouse
        layout = self.one_of("warehouse.warehouse_layout", w.warehouse_layout, ("longitudinal", "transverse"))
        self.num("warehouse.rack_span_positions", w.rack_span_positions, "count", ge=1, le=3)
        self.num("warehouse.n_levels", w.n_levels, "count", gt=0)
        side_1 = self.num("warehouse.pallet_side_1", w.pallet_side_1, "real", gt=0)
        side_2 = self.num("warehouse.pallet_side_2", w.pallet_side_2, "real", gt=0)
        self.num("warehouse.pallet_height", w.pallet_height, "real", gt=0)
        front = self.num("warehouse.pallet_front", w.pallet_front, "real", gt=0)
        self.num("warehouse.upright_thickness", w.upright_thickness, "real", gt=0)
        self.num("warehouse.beam_height", w.beam_height, "real", gt=0)
        for name in ("inter_pallet_clearance", "side_clearance", "top_clearance", "rear_clearance"):
            self.num(f"warehouse.{name}", getattr(w, name), "real", ge=0)
        self.num("warehouse.aisle_clear_width", w.aisle_clear_width, "real", gt=0)
        crosses = self.num("warehouse.n_cross_aisles", w.n_cross_aisles, "count", ge=0)
        self.num("warehouse.l_cross_aisles", w.l_cross_aisles, "real", gt=0)
        n_x = self.num("warehouse.N_x", w.N_x, "count", gt=0, required=self.complete)
        n_y = self.num("warehouse.N_y", w.N_y, "count", gt=0, required=self.complete)
        self.num("warehouse.aspect_ratio", w.aspect_ratio, "real", gt=0)
        self.num("warehouse.target_occupancy", w.target_occupancy, "real", gt=0, le=1)
        self.num("warehouse.search_radius", w.search_radius, "count", ge=0)
        if side_1 is not None and side_2 is not None:
            self.pallet_format(side_1, side_2, front)
        if crosses is not None:
            self.cross_aisles(layout, crosses, n_x, n_y)

    def pallet_format(self, side_1: Fraction, side_2: Fraction, front: Fraction | None) -> None:
        """The whole 3 x 11 grid must fit the staging area and the truck bed, whatever ``Q``; no rotation."""
        w = self.config.warehouse
        long_path, short_path = (
            ("pallet_side_1", "pallet_side_2") if side_1 >= side_2 else ("pallet_side_2", "pallet_side_1")
        )
        long_side, short_side = max(side_1, side_2), min(side_1, side_2)
        length = min(exact(L_STAGING), exact(TRUCK_BED_LENGTH))
        width = min(exact(STAGING_WIDTH), exact(TRUCK_BED_WIDTH))
        along = STAGING_COLUMNS * long_side
        across = STAGING_ROWS * short_side
        if along > length:
            self.add(
                f"warehouse.{long_path}",
                getattr(w, long_path),
                f"{STAGING_COLUMNS} x pallet_longitudinal_side (the longer of pallet_side_1 and pallet_side_2) = "
                f"{decimal_text(along)} must be at most min(L_staging, truck_bed_length) = {decimal_text(length)}",
                "pallet_format",
            )
        if across > width:
            self.add(
                f"warehouse.{short_path}",
                getattr(w, short_path),
                f"{STAGING_ROWS} x pallet_transverse_side (the shorter of pallet_side_1 and pallet_side_2) = "
                f"{decimal_text(across)} must be at most min(staging_width, truck_bed_width) = {decimal_text(width)}",
                "pallet_format",
            )
        if front is not None and front not in (side_1, side_2):
            self.add(
                "warehouse.pallet_front",
                w.pallet_front,
                f"pallet_front must equal pallet_side_1 ({decimal_text(side_1)}) "
                f"or pallet_side_2 ({decimal_text(side_2)})",
                "invalid_value",
            )

    def cross_aisles(self, layout: Any, crosses: Fraction, n_x: Fraction | None, n_y: Fraction | None) -> None:
        """``N_x > n_cross_aisles`` (longitudinal warehouse) or ``N_y > n_cross_aisles`` (transverse)."""
        w = self.config.warehouse
        name, count = ("N_x", n_x) if layout == "longitudinal" else ("N_y", n_y)
        if layout in ("longitudinal", "transverse") and count is not None and count <= crosses:
            self.add(
                f"warehouse.{name}",
                getattr(w, name),
                f"{name} must be greater than n_cross_aisles ({crosses}) for a {layout} warehouse",
                "invalid_value",
            )

    # -- fleets, network, energy, run
    # ---------------------------------------------------------------------------------------------

    def fleets(self) -> dict[str, Fraction | None]:
        """The vehicle parameters, counts, utilisations and management; equal parameters of A and B under shared
        management."""
        f = self.config.fleets
        for name in _FLEETS:
            self.vehicle(name, getattr(f, name))
        counts = {
            name: self.num(f"fleets.N_{name}", getattr(f, f"N_{name}"), "count", gt=0, required=self.complete)
            for name in _FLEETS
        }
        for table in ("fleet_utilization", "fleet_availability"):
            entries = self.table(f"fleets.{table}", getattr(f, table))
            for name in _FLEETS:
                self.num(f"fleets.{table}.{name}", entries.get(name), "real", gt=0, le=1)
        management = self.one_of("fleets.management_AB", f.management_AB, ("separate", "shared"))
        self.one_of("fleets.management_C", f.management_C, ("shared", "dedicated"))
        if management == "shared":
            self.same_vehicles(f.A, f.B)
        return counts

    def vehicle(self, fleet: str, v: VehicleConfig) -> None:
        """The vehicle parameters of one fleet; the four lift and descent speeds only for A and B;
        ``vehicle_length`` and ``min_gap`` are not required and default to 0, and ``vehicle_width`` is not required and
        has no default."""
        for name in _VEHICLE_FIELDS:
            if name in _LIFT_FIELDS and fleet not in _LIFTED_FLEETS:
                continue
            path, value = f"fleets.{fleet}.{name}", getattr(v, name)
            if name in ("vehicle_length", "min_gap"):
                self.num(path, value, "real", ge=0)
            elif name == "vehicle_width":
                self.num(path, value, "real", gt=0)
            elif name in ("t_pickup_base", "t_dropoff_base"):
                self.num(path, value, "real", ge=0, required=True)
            else:
                self.num(path, value, "real", gt=0, required=True)

    def same_vehicles(self, a: VehicleConfig, b: VehicleConfig) -> None:
        """Under shared management fleets A and B are one fleet of one vehicle type, so their parameters must be
        equal."""
        for name in _VEHICLE_FIELDS:
            x, y = getattr(a, name), getattr(b, name)
            # A width has no default: one given and one absent differ, since the shared fleet takes A's.
            absent_one = name == "vehicle_width" and (x is None and _is_real(y) or y is None and _is_real(x))
            if absent_one or (_is_real(x) and _is_real(y) and exact(x) != exact(y)):
                self.add(
                    f"fleets.A.{name}",
                    None,
                    f"fleets.A.{name} ({_show(x)}) and fleets.B.{name} ({_show(y)}) must be equal under "
                    "management_AB = shared",
                    "shared_fleet_vehicles",
                    text=f"A={_show(x)}, B={_show(y)}",
                )

    def network(self, counts: Mapping[str, Fraction | None]) -> None:
        """The network parameters (``d_1`` to ``d_3`` above 2 m, since the accesses lie 1 m on each side of a backbone)
        and ``parking_capacity[f] >=
        N_f`` for the vehicles placed in each parking area at the start."""
        n = self.config.network
        for name in ("d_1", "d_2", "d_3"):
            self.num(f"network.{name}", getattr(n, name), "real", gt=2, rule="backbone_spacing")
        self.one_of("network.interface_movements", n.interface_movements, ("orthogonal",))
        self.num("network.node_capacity", n.node_capacity, "count", gt=0)
        cross = self.num("network.cross_aisle_capacity", n.cross_aisle_capacity, "count", gt=0)
        self.num("network.passing_speed", n.passing_speed, "real", gt=0)
        if n.congestion is not None and not isinstance(n.congestion, bool):
            self.add("network.congestion", n.congestion, "congestion must be a boolean", "wrong_type")
        if cross == 1 and n.congestion is True and self.config.warehouse.warehouse_layout == "transverse":
            self.add(
                "network.cross_aisle_capacity",
                n.cross_aisle_capacity,
                "a transverse warehouse under congestion needs cross_aisle_capacity 2: with 1 the end aisles hold one "
                "vehicle, a vehicle held out of a rack aisle waits on a node of capacity 1, and a deadlock "
                "at the end aisles is possible again under WaitOnly; the configuration is accepted",
                "end_aisle_deadlock",
                "warning",
            )
        parking = self.table("network.parking_capacity", n.parking_capacity)
        for name in _FLEETS:
            capacity = self.num(f"network.parking_capacity.{name}", parking.get(name), "count", gt=0)
            placed = counts[name]
            if capacity is not None and placed is not None and capacity < placed:
                self.add(
                    f"network.parking_capacity.{name}",
                    parking[name],
                    f"parking_capacity.{name} must be at least N_{name} ({placed}), the vehicles placed there at "
                    "the start",
                    "parking_capacity",
                )

    def bodies(self) -> None:
        """Under congestion, the two consequences of a vehicle's extent (``vehicle_length + min_gap``): a warning for a
        fleet whose extent exceeds the distance from a service point to its junction, which then holds the junction
        while it serves, and one for a passing speed that no vehicle can use. Under shared management A and B are one
        fleet, with A's extent, warned once at A. A fleet whose values are wrong is not judged."""
        c = self.config
        if c.network.congestion is not True:
            return
        extents: dict[str, Fraction | None] = {}
        for name in _FLEETS:
            v = getattr(c.fleets, name)
            length, gap = _read(v.vehicle_length, zero=True), _read(v.min_gap, zero=True)
            extents[name] = None if length is None or gap is None else length + gap
        shared = c.fleets.management_AB == "shared"
        if shared:
            extents["B"] = extents["A"]
        distances = junction_distances(c)
        for group in (("A", "B"), ("C",)) if shared else (("A",), ("B",), ("C",)):
            extent = extents[group[0]]
            near = min(((x, point) for f in group for point, x in distances[f].items()), default=None)
            if extent is None or near is None or extent <= near[0]:
                continue
            first, path = group[0], f"fleets.{group[0]}.vehicle_length"
            self.add(
                path,
                getattr(c.fleets, first).vehicle_length,
                f"{path} + fleets.{first}.min_gap ({decimal_text(extent)} m) is more than {decimal_text(near[0])} m, "
                f"the distance from the {_SERVICE_POINTS[near[1]]} to its junction: a vehicle that long holds the "
                "junction while it serves; the configuration is accepted",
                "vehicle_blocks_junction",
                "warning",
            )
        speed = c.network.passing_speed
        if _read(speed) is not None and all(x == 0 for x in extents.values()):
            self.add(
                "network.passing_speed",
                speed,
                "passing_speed has no effect while the vehicle_length and the min_gap of every fleet are 0: a vehicle "
                "that is a point has no body to pass with",
                "passing_speed_unused",
                "warning",
            )

    def energy(self) -> None:
        """The battery's parameters are read only when it is active."""
        e = self.config.energy
        if self.one_of("energy.battery", e.battery, ("active", "inactive")) != "active":
            return
        self.num("energy.E_max", e.E_max, "real", gt=0, required=True)
        self.num("energy.consumption_by_meter", e.consumption_by_meter, "real", ge=0, required=True)
        self.num("energy.charging_rate", e.charging_rate, "real", gt=0, required=True)
        self.num("energy.initial_charge", e.initial_charge, "real", ge=0, le=1)

    def run_parameters(self) -> None:
        """The run: warm-up, observation duration, replications and the required seed, which the environment
        accepts in ``[0, 2**63)``."""
        r = self.config.run
        self.num("run.warm_up", r.warm_up, "real", ge=0)
        self.num("run.observation_duration", r.observation_duration, "real", gt=0)
        self.num("run.replication_count", r.replication_count, "count", gt=0)
        self.num("run.seed", r.seed, "count", ge=0, le=SEED_LIMIT - 1, required=True)


def validate(config: PlantConfig, *, complete: bool = True) -> tuple[Problem, ...]:
    """List every problem of a configuration.

    The configuration is read with its defaults filled and is never changed or corrected: nothing is rounded,
    truncated or replaced. Parameters of a mode that is not selected are not checked.

    Args:
        config: The configuration to check.
        complete: Whether the counts the sizer computes (``N_lines``, ``N_docks``, ``N_x``, ``N_y``, ``N_A``,
            ``N_B``, ``N_C``) and ``k`` are required. False is the sizer's input, in which they may be absent; a
            count that is given is checked either way.

    Returns:
        Every problem, sorted by severity (error, warning, notice) and path; empty for a valid configuration.
        ``build_plant`` refuses a configuration with a problem of severity ``error``.
    """
    checker = _Validator(config.with_defaults(), complete)
    checker.run()
    return tuple(sorted(checker.problems, key=lambda p: (_SEVERITY_ORDER[p.severity], p.path)))


def _raise_errors(config: PlantConfig, paths: tuple[str, ...] = (), *, complete: bool = True) -> None:
    """Raise ``ConfigError`` with the problems of severity ``error`` that ``validate`` finds, or with those at or below
    one of `paths` when some are given."""
    errors = [
        problem
        for problem in validate(config, complete=complete)
        if problem.severity == "error"
        and (not paths or any(problem.path == path or problem.path.startswith(f"{path}.") for path in paths))
    ]
    if errors:
        raise ConfigError(errors)
