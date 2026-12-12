"""The plant configuration: a frozen dataclass tree that reads from and writes to JSON (design W20, companion §2).

Field names are the companion's parameter names, grouped by its §2.2 to §2.9 (X-10). A field that is ``None`` was not
given: ``with_defaults`` fills the companion's default (origin ``default``, X-10), the sizer fills a count (origin
``computed``) and validation lists a required one (X-04). Nothing here checks a value: constructors convert and do
not validate (X-11); only what a conversion itself cannot do raises ``ValueError``.

Numbers (X-02, S-02): a count stays an ``int``; a ``bool`` or a non-integral value is kept as given, so that
validation can report it. Any other number is stored as a ``Decimal``, a float through its ``repr``, so ``0.1`` stays
``0.1``. JSON numbers are read as ``Decimal`` and written back as their own text. A derived value (geometry, nominal
estimates, station capacities) is never stored (X-14).
"""

from __future__ import annotations

import dataclasses
import difflib
import functools
import json
import types
import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any, ClassVar, Literal, cast, get_args, get_origin

from simulatte.intralogistics.plant.exact import Exact, decimal_text, exact

Origin = Literal["given", "default", "computed"]
Real = Decimal
"""The stored form of every number that is not a count."""
DistForm = Literal["constant", "exponential", "uniform", "gamma", "triangular"]
ABC = Literal["A", "B", "C"]
"""The key of anything kept per fleet or per class."""

SCHEMA = "simulatte.plant-config"
VERSION = 1

L_STAGING = TRUCK_BED_LENGTH = Decimal("13.6")
"""The length of a staging area and of a truck bed, in metres (§2.4)."""
STAGING_WIDTH = TRUCK_BED_WIDTH = Decimal("2.4")
"""The width of a staging area and of a truck bed, in metres (§2.4)."""
TRUCK_CAPACITY = 33
STAGING_ROWS = 3
STAGING_COLUMNS = 11
BACKBONE_CAPACITY = 2
"""Places of every node on an interface backbone (P3-D1, amending G-36)."""

_UNIONS = (typing.Union, types.UnionType)
_FLEETS: tuple[str, ...] = ("A", "B", "C")


# ---------------------------------------------------------------------------------------------------------------------
# Conversion of numbers (X-02)


def _to_count(value: Any) -> Any:
    """A count is an ``int`` and nothing else: a ``bool``, a ``Decimal``, a ``Fraction``, a float or text, even an
    integral one, is kept as given so that validation reports it (X-02: a decimal is never rounded into a count).
    A kept ``Decimal`` or float is written and read back as its decimal text; a kept ``Fraction`` cannot be written
    as JSON."""
    return value


def _to_real(value: Any) -> Any:
    """A real is a ``Decimal``: from an ``int``, from a float through ``repr``, from decimal text, from a ``Fraction``
    whose decimal form terminates. A ``bool`` and an object of another type are kept as given."""
    if isinstance(value, bool):
        return value
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    if isinstance(value, Fraction):
        text = decimal_text(value)
        if "/" in text:
            raise ValueError(f"{value} has no exact decimal form")
        return Decimal(text)
    if isinstance(value, str):
        try:
            return Decimal(value.strip())
        except InvalidOperation:
            raise ValueError(f"not a decimal number: {value!r}") from None
    return value


def _json_value(value: Any) -> Any:
    """Normalise a free-form JSON value: tuples become lists, floats become ``Decimal`` through ``repr``."""
    if isinstance(value, float):
        return Decimal(repr(value))
    if isinstance(value, Mapping):
        return {k: _json_value(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_json_value(v) for v in value]
    return value


@functools.cache
def _hints(cls: type) -> dict[str, Any]:
    return typing.get_type_hints(cls)


def _coerce(tp: Any, value: Any) -> Any:
    """Convert ``value`` to the stored form of the annotation ``tp``; a value that does not fit is kept as given."""
    if value is None:
        return None
    if tp is Decimal:
        return _to_real(value)
    if tp is int:
        return _to_count(value)
    if tp is Any:
        return _json_value(value)
    origin = get_origin(tp)
    if origin in _UNIONS:
        args = [a for a in get_args(tp) if a is not type(None)]
        return _coerce(args[0], value) if len(args) == 1 else value
    if origin is tuple and isinstance(value, list | tuple):
        args = get_args(tp)
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_coerce(args[0], v) for v in value)
        if len(args) == len(value):
            return tuple(_coerce(a, v) for a, v in zip(args, value, strict=True))
        return tuple(value)
    if origin is Mapping and isinstance(value, Mapping):
        return {k: _coerce(get_args(tp)[1], v) for k, v in value.items()}
    return value


class _Node:
    """Base of every record: converts each field to its stored form after construction."""

    TAG: ClassVar[str | None] = None

    def __post_init__(self) -> None:
        hints = _hints(type(self))
        for f in dataclasses.fields(cast("Any", self)):
            value = getattr(self, f.name)
            converted = _coerce(hints[f.name], value)
            if converted is not value:
                object.__setattr__(self, f.name, converted)


def _per_key(mapping: Any, keys: tuple[str, ...] = _FLEETS) -> Any:
    """A mapping kept per fleet always holds the keys A, B and C (None when absent)."""
    if not isinstance(mapping, Mapping):
        return mapping
    return {**dict.fromkeys(keys), **mapping}


# ---------------------------------------------------------------------------------------------------------------------
# Distributions (§2.10)

_DIST_PARAMS: dict[str, tuple[str, ...]] = {
    "constant": ("value",),
    "exponential": ("mean",),
    "uniform": ("min", "max"),
    "gamma": ("shape", "scale"),
    "triangular": ("min", "mode", "max"),
}


@dataclass(frozen=True)
class Dist(_Node):
    """A distribution by its form and parameters only; its mean is computed (X-20). Nothing is checked here (X-21 and
    X-22 are validation's). ``params``: constant ``value``; exponential ``mean``; uniform ``min``, ``max``; gamma
    ``shape``, ``scale``; triangular ``min``, ``mode``, ``max``."""

    form: DistForm
    params: Mapping[str, Real]

    @classmethod
    def constant(cls, value: Exact) -> Dist:
        return cls("constant", {"value": value})  # ty: ignore[invalid-argument-type]

    @classmethod
    def exponential(cls, mean: Exact) -> Dist:
        return cls("exponential", {"mean": mean})  # ty: ignore[invalid-argument-type]

    @classmethod
    def uniform(cls, min: Exact, max: Exact) -> Dist:
        return cls("uniform", {"min": min, "max": max})  # ty: ignore[invalid-argument-type]

    @classmethod
    def gamma(cls, shape: Exact, scale: Exact) -> Dist:
        return cls("gamma", {"shape": shape, "scale": scale})  # ty: ignore[invalid-argument-type]

    @classmethod
    def triangular(cls, min: Exact, mode: Exact, max: Exact) -> Dist:
        return cls("triangular", {"min": min, "mode": mode, "max": max})  # ty: ignore[invalid-argument-type]

    def _p(self, name: str) -> Fraction:
        return exact(self.params[name])

    @property
    def lower(self) -> Fraction | None:
        """The lower bound of the support (X-23): the value of a constant, the ``min`` of a uniform or triangular;
        None for exponential and gamma."""
        if self.form == "constant":
            return self._p("value")
        if self.form in ("uniform", "triangular"):
            return self._p("min")
        return None

    @property
    def mean(self) -> Fraction:
        """The mean (X-20, D-13), exact: ``shape * scale`` for a gamma, ``(min + max) / 2`` for a uniform,
        ``(min + mode + max) / 3`` for a triangular."""
        if self.form == "constant":
            return self._p("value")
        if self.form == "exponential":
            return self._p("mean")
        if self.form == "uniform":
            return (self._p("min") + self._p("max")) / 2
        if self.form == "gamma":
            return self._p("shape") * self._p("scale")
        if self.form == "triangular":
            return (self._p("min") + self._p("mode") + self._p("max")) / 3
        raise ValueError(f"Dist: no mean for the form {self.form!r}")


# ---------------------------------------------------------------------------------------------------------------------
# Demand (§2.2)


@dataclass(frozen=True)
class SkuRecord(_Node):
    """One SKU of the master order (§2.2)."""

    id: str
    sku_class: Literal["A", "B", "C"] | None = field(default=None, metadata={"json": "class"})
    pallet_production_time: Real | None = None


@dataclass(frozen=True)
class ProfileSpec(_Node):
    """A manual or saved profile (D-20, D-49)."""

    id: str
    skus: tuple[str, ...]
    weights: tuple[Real, ...]
    probability: Real
    alpha: Real | None = None


@dataclass(frozen=True)
class CalibrationRecord(_Node):
    """The record of the mono-SKU calibration (D-54); computed by the generator, only stored here."""

    mode: Literal["simplified", "advanced"]
    target: Real | None
    bases: tuple[Real, ...]
    interval: tuple[Real, Real]
    ends: tuple[Real, Real]
    iterations: tuple[tuple[Real, Real], ...]
    sigma: Real | None
    error: Real | None
    expected_mono: Real
    fingerprint: str


@dataclass(frozen=True)
class ConstructionRecord(_Node):
    """The record of an automatic construction of profiles (D-49); computed by the generator, only stored here. The
    targets and the code shares are exact text: the decimal when it terminates (``"0.25"``), else the ratio in lowest
    terms (``"1/3"``)."""

    classes: Mapping[str, str]
    ranks: Mapping[str, int]
    targets: Mapping[str, str]
    requested_code_shares: Mapping[str, str]
    effective_code_shares: Mapping[str, str]
    degrees: Mapping[str, int]
    attempts: int
    seed: int


_AUTOMATIC_CODE_SHARES: Mapping[ABC, Real] = types.MappingProxyType(
    {"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")}
)
"""The code shares of :meth:`Profiles.automatic`: the shares of the classes A, B and C in the SKU codes."""
_AUTOMATIC_PALLET_SHARES: Mapping[ABC, Real] = types.MappingProxyType(
    {"A": Decimal("0.5"), "B": Decimal("0.3"), "C": Decimal("0.2")}
)
"""The pallet shares of :meth:`Profiles.automatic`: the shares of the classes A, B and C in the pallets."""


@dataclass(frozen=True)
class Profiles(_Node):
    """Composition by profiles: every field of §2.2 for ``profiles`` and of its technical table; None is absent."""

    TAG: ClassVar[str | None] = "profiles"

    profile_count: int | None = None
    profile_mode: Literal["manual", "automatic"] | None = None
    profiles: tuple[ProfileSpec, ...] | None = None
    code_shares: Mapping[ABC, Real] | None = None
    pallet_shares: Mapping[ABC, Real] | None = None
    profiles_per_sku_min: int | None = None
    profiles_per_sku_max: int | None = None
    class_share_ratio: Real | None = None
    profile_seed: int | None = None
    concentration_mode: Literal["simplified", "advanced"] | None = None
    mono_sku_percentage: Real | None = None
    calibration: CalibrationRecord | None = None
    construction: ConstructionRecord | None = None
    max_profile_attempts: int | None = None
    share_split_concentration: Real | None = None
    base_alpha_min: Real | None = None
    base_alpha_max: Real | None = None
    scale_alpha_min: Real | None = None
    scale_alpha_max: Real | None = None
    max_iterations_alpha: int | None = None
    mono_tolerance: Real | None = None

    @classmethod
    def automatic(
        cls,
        *,
        profile_count: int = 4,
        code_shares: Mapping[ABC, Real] = _AUTOMATIC_CODE_SHARES,
        pallet_shares: Mapping[ABC, Real] = _AUTOMATIC_PALLET_SHARES,
        profiles_per_sku_min: int = 1,
        profiles_per_sku_max: int = 2,
        profile_seed: int = 9960710,
        **fields: Any,
    ) -> Profiles:
        """The short form of the built-in demand's composition (W98): automatic profiles (D-40 to D-49) with every
        parameter that §2.2 requires in automatic mode given a value here.

        The values are those of ``examples/plant_reference.py``: four profiles; code shares A 0.2, B 0.3, C 0.5 (also
        D-40's example) and pallet shares A 0.5, B 0.3, C 0.2, so that the first fifth of the SKUs carry half of the
        pallets; each SKU in one or two profiles; ``profile_seed`` 9960710. They are written into the record, so their
        origin is ``given`` and the configuration's file holds them; §2.2 keeps them required, and
        ``Profiles(profile_mode="automatic")`` without them is refused as before (X-04). ``concentration_mode`` is
        left absent and takes its default, ``simplified``, with ``mono_sku_percentage`` 45 and the other technical
        parameters of §2.2 (origin ``default``). `fields` sets any other field of :class:`Profiles`, for instance
        ``mono_sku_percentage=30`` or ``class_share_ratio=1``.

        A demand needs SKUs: with ``DemandConfig(composition=Profiles.automatic())`` its 100 SKUs and the other demand
        defaults of §2.2 apply. ``prepare_demand(config)`` then constructs and calibrates the profiles; nothing here
        draws or validates. A keyword that is no field of :class:`Profiles`, or ``profile_mode``, raises ``TypeError``
        naming this method."""
        for name in fields:
            if name == "profile_mode":
                raise TypeError(
                    "Profiles.automatic() sets profile_mode to 'automatic'; for manual profiles, build "
                    "Profiles(profile_mode='manual', ...)"
                )
            if name not in _PROFILES_FIELDS:
                close = difflib.get_close_matches(name, sorted(_PROFILES_FIELDS), n=1)
                hint = f"; did you mean {close[0]!r}?" if close else ""
                raise TypeError(f"Profiles.automatic() got an unexpected keyword argument {name!r}{hint}")
        return cls(
            profile_count=profile_count,
            profile_mode="automatic",
            code_shares=code_shares,
            pallet_shares=pallet_shares,
            profiles_per_sku_min=profiles_per_sku_min,
            profiles_per_sku_max=profiles_per_sku_max,
            profile_seed=profile_seed,
            **fields,
        )


_PROFILES_FIELDS = frozenset(f.name for f in dataclasses.fields(Profiles))


@dataclass(frozen=True)
class CustomComposer(_Node):
    """A user composer: identity, version and a serialisable record of parameters (§2.2, D-50)."""

    TAG: ClassVar[str | None] = "custom"

    identity: str
    version: str
    parameters: Mapping[str, Any]


@dataclass(frozen=True)
class DemandConfig(_Node):
    """§2.2. ``composition`` is optional here (P3-D6)."""

    skus: tuple[SkuRecord, ...] | None = None
    sku_count: int | None = None
    Q: int | None = None
    composition: Profiles | CustomComposer | None = None
    order_interarrival_time: Dist | None = None
    order_lead_time: Dist | None = None
    arrival_deviation: Dist | None = None
    loading_time_allowance: Real | None = None


# ---------------------------------------------------------------------------------------------------------------------
# Production, docks, warehouse, network (§2.3 to §2.6)


@dataclass(frozen=True)
class ProductionConfig(_Node):
    """§2.3."""

    pallet_production_time: Real | None = None
    N_lines: int | None = None
    line_utilization: Real | None = None
    k: Real | None = None
    safety_factor_k: Real | None = None
    k_initial: Real | None = None
    max_iterations_k: int | None = None


@dataclass(frozen=True)
class DockConfig(_Node):
    """§2.4."""

    N_docks: int | None = None
    staging_areas_by_dock: int | None = None
    g_s: Real | None = None
    g_d: Real | None = None
    dock_utilization: Real | None = None


@dataclass(frozen=True)
class WarehouseConfig(_Node):
    """§2.5. ``search_radius`` has no default: it is required when the sizer computes ``N_x`` and ``N_y`` (X-04) and
    is the number of modules the sizer's search examines on each side of its estimate of each (S-21); 0 examines the
    floor and the ceiling only."""

    warehouse_layout: Literal["longitudinal", "transverse"] | None = None
    rack_span_positions: int | None = None
    n_levels: int | None = None
    pallet_side_1: Real | None = None
    pallet_side_2: Real | None = None
    pallet_height: Real | None = None
    pallet_front: Real | None = None
    upright_thickness: Real | None = None
    beam_height: Real | None = None
    inter_pallet_clearance: Real | None = None
    side_clearance: Real | None = None
    top_clearance: Real | None = None
    rear_clearance: Real | None = None
    aisle_clear_width: Real | None = None
    n_cross_aisles: int | None = None
    l_cross_aisles: Real | None = None
    N_x: int | None = None
    N_y: int | None = None
    aspect_ratio: Real | None = None
    target_occupancy: Real | None = None
    search_radius: int | None = None


@dataclass(frozen=True)
class NetworkConfig(_Node):
    """§2.6. ``parking_capacity`` always holds the keys A, B and C."""

    d_1: Real | None = None
    d_2: Real | None = None
    d_3: Real | None = None
    interface_movements: Literal["orthogonal"] | None = None
    node_capacity: int | None = None
    cross_aisle_capacity: int | None = None
    congestion: bool | None = None
    parking_capacity: Mapping[ABC, int | None] = field(default_factory=dict)

    def __post_init__(self) -> None:
        super().__post_init__()
        object.__setattr__(self, "parking_capacity", _per_key(self.parking_capacity))


# ---------------------------------------------------------------------------------------------------------------------
# Fleets, energy, run (§2.7 to §2.9)


@dataclass(frozen=True)
class VehicleConfig(_Node):
    """The vehicle parameters of one fleet (§2.7). The four lift and descent speeds are for fleets A and B."""

    v_loaded: Real | None = None
    v_unloaded: Real | None = None
    acceleration: Real | None = None
    deceleration: Real | None = None
    t_pickup_base: Real | None = None
    t_dropoff_base: Real | None = None
    v_lift_loaded: Real | None = None
    v_lift_unloaded: Real | None = None
    v_descent_loaded: Real | None = None
    v_descent_unloaded: Real | None = None
    vehicle_length: Real | None = None
    min_gap: Real | None = None


@dataclass(frozen=True)
class FleetsConfig(_Node):
    """§2.7. ``fleet_utilization`` and ``fleet_availability`` always hold the keys A, B and C."""

    A: VehicleConfig
    B: VehicleConfig
    C: VehicleConfig
    N_A: int | None = None
    N_B: int | None = None
    N_C: int | None = None
    fleet_utilization: Mapping[ABC, Real | None] = field(default_factory=dict)
    fleet_availability: Mapping[ABC, Real | None] = field(default_factory=dict)
    management_AB: Literal["separate", "shared"] | None = None
    management_C: Literal["shared", "dedicated"] | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        object.__setattr__(self, "fleet_utilization", _per_key(self.fleet_utilization))
        object.__setattr__(self, "fleet_availability", _per_key(self.fleet_availability))


@dataclass(frozen=True)
class EnergyConfig(_Node):
    """§2.8."""

    battery: Literal["active", "inactive"] | None = None
    E_max: Real | None = None
    consumption_by_meter: Real | None = None
    charging_rate: Real | None = None
    initial_charge: Real | None = None


@dataclass(frozen=True)
class RunConfig(_Node):
    """§2.9."""

    warm_up: Real | None = None
    observation_duration: Real | None = None
    replication_count: int | None = None
    seed: int | None = None


# ---------------------------------------------------------------------------------------------------------------------
# Defaults (§2.2 to §2.9, X-10)

_SKIP: Any = object()
"""What a computed default answers when it does not apply."""


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _default_sku_count(c: PlantConfig) -> Any:
    return 100 if c.demand.skus is None else _SKIP


def _default_skus(c: PlantConfig) -> Any:
    n = c.demand.sku_count
    if n is None or not _is_count(n) or n < 1:
        return _SKIP
    return tuple(SkuRecord(str(i)) for i in range(1, n + 1))


def _default_mono_percentage(c: PlantConfig) -> Any:
    composition = c.demand.composition
    simplified = isinstance(composition, Profiles) and composition.concentration_mode == "simplified"
    return Decimal(45) if simplified else _SKIP


def _default_aspect_ratio(c: PlantConfig) -> Any:
    layout = c.warehouse.warehouse_layout
    if layout == "longitudinal":
        return Decimal("1.5")
    return Decimal(1) if layout == "transverse" else _SKIP


def _default_parking(fleet: str) -> Any:
    def parking(c: PlantConfig) -> Any:
        n = getattr(c.fleets, f"N_{fleet}")
        return n if _is_count(n) else _SKIP

    return parking


def _vehicle_defaults() -> list[tuple[str, Any]]:
    return [(f"fleets.{f}.{name}", Decimal(0)) for f in _FLEETS for name in ("vehicle_length", "min_gap")]


_DEFAULTS: list[tuple[str, Any]] = [
    ("demand.sku_count", _default_sku_count),
    ("demand.skus", _default_skus),
    ("demand.Q", 33),
    ("demand.order_interarrival_time", Dist.exponential(3600)),
    ("demand.order_lead_time", Dist.uniform(172800, 345600)),
    ("demand.arrival_deviation", Dist.constant(0)),
    ("demand.loading_time_allowance", Decimal(7200)),
    ("demand.composition.class_share_ratio", Decimal(2)),
    ("demand.composition.concentration_mode", "simplified"),
    ("demand.composition.mono_sku_percentage", _default_mono_percentage),
    ("demand.composition.max_profile_attempts", 500),
    ("demand.composition.share_split_concentration", Decimal(2)),
    ("demand.composition.base_alpha_min", Decimal("0.3")),
    ("demand.composition.base_alpha_max", Decimal(15)),
    ("demand.composition.scale_alpha_min", Decimal("0.000001")),
    ("demand.composition.scale_alpha_max", Decimal(1000000)),
    ("demand.composition.max_iterations_alpha", 100),
    ("demand.composition.mono_tolerance", Decimal("1E-8")),
    ("production.pallet_production_time", Decimal(5)),
    ("production.line_utilization", Decimal(1)),
    ("production.safety_factor_k", Decimal(1)),
    ("production.k_initial", Decimal(86400)),
    ("production.max_iterations_k", 100),
    ("docks.staging_areas_by_dock", 2),
    ("docks.g_s", Decimal("0.8")),
    ("docks.g_d", Decimal("0.8")),
    ("docks.dock_utilization", Decimal(1)),
    ("warehouse.rack_span_positions", 3),
    ("warehouse.n_levels", 4),
    ("warehouse.pallet_side_1", Decimal("0.8")),
    ("warehouse.pallet_side_2", Decimal("1.2")),
    ("warehouse.pallet_height", Decimal("1.5")),
    ("warehouse.pallet_front", Decimal("0.8")),
    ("warehouse.upright_thickness", Decimal("0.1")),
    ("warehouse.beam_height", Decimal("0.1")),
    ("warehouse.inter_pallet_clearance", Decimal("0.1")),
    ("warehouse.side_clearance", Decimal("0.1")),
    ("warehouse.top_clearance", Decimal("0.1")),
    ("warehouse.rear_clearance", Decimal("0.1")),
    ("warehouse.aisle_clear_width", Decimal(3)),
    ("warehouse.n_cross_aisles", 0),
    ("warehouse.l_cross_aisles", Decimal(6)),
    ("warehouse.aspect_ratio", _default_aspect_ratio),
    ("warehouse.target_occupancy", Decimal("0.8")),
    ("network.d_1", Decimal(5)),
    ("network.d_2", Decimal(5)),
    ("network.d_3", Decimal(5)),
    ("network.interface_movements", "orthogonal"),
    ("network.node_capacity", 1),
    ("network.cross_aisle_capacity", 2),
    ("network.congestion", True),
    *[(f"network.parking_capacity.{f}", _default_parking(f)) for f in _FLEETS],
    *_vehicle_defaults(),
    *[(f"fleets.fleet_utilization.{f}", Decimal(1)) for f in _FLEETS],
    *[(f"fleets.fleet_availability.{f}", Decimal(1)) for f in _FLEETS],
    ("energy.battery", "inactive"),
    ("energy.initial_charge", Decimal(1)),
    ("run.warm_up", Decimal(604800)),
    ("run.observation_duration", Decimal(2592000)),
    ("run.replication_count", 10),
]
"""The default of each field of §2.2 to §2.9, in the order they are filled. A default that depends on the rest of the
configuration is a function of it answering ``_SKIP`` when it does not apply. Counts that the sizer can compute
(``N_lines``, ``N_docks``, ``N_x``, ``N_y``, ``N_A``, ``N_B``, ``N_C``) and ``k`` have no default (X-04, S-30); the
parking capacity of a fleet takes its vehicle count when that is known."""

_DEPENDENT: tuple[str, ...] = tuple(path for path, default in _DEFAULTS if callable(default))
"""The paths whose default depends on another value: recomputed while their origin is ``default`` (X-14)."""


# ---------------------------------------------------------------------------------------------------------------------
# Paths


def _field_names(obj: Any) -> set[str]:
    return {f.name for f in dataclasses.fields(obj)}


def _is_record(obj: Any) -> bool:
    return dataclasses.is_dataclass(obj) and not isinstance(obj, type)


def _index(seq: tuple[Any, ...], segment: str, path: str) -> int:
    try:
        index = int(segment)
    except ValueError:
        raise KeyError(path) from None
    if not 0 <= index < len(seq):
        raise KeyError(path)
    return index


def _read(obj: Any, segment: str, path: str) -> Any:
    if _is_record(obj) and segment in _field_names(obj):
        return getattr(obj, segment)
    if isinstance(obj, Mapping) and segment in obj:
        return obj[segment]
    if isinstance(obj, tuple):
        return obj[_index(obj, segment, path)]
    raise KeyError(path)


def _write(obj: Any, segments: list[str], value: Any, path: str) -> Any:
    head, rest = segments[0], segments[1:]
    child = _read(obj, head, path)
    new = _write(child, rest, value, path) if rest else value
    if _is_record(obj):
        return dataclasses.replace(obj, **{head: new})
    if isinstance(obj, Mapping):
        return {**obj, head: new}
    items = list(obj)
    items[_index(obj, head, path)] = new
    return tuple(items)


# ---------------------------------------------------------------------------------------------------------------------
# JSON form


def _json_name(f: dataclasses.Field[Any]) -> str:
    return cast("str", f.metadata.get("json", f.name))


def _encode(value: Any, raw: bool = False) -> Any:
    """The JSON-ready form of a stored value: records and distributions as objects, None entries left out (``raw``
    keeps them, for a free-form record), numbers as they are."""
    if isinstance(value, Dist):
        return {"form": value.form, **{k: v for k, v in value.params.items() if v is not None}}
    if _is_record(value):
        hints = _hints(type(value))
        out: dict[str, Any] = {} if value.TAG is None else {"type": value.TAG}
        for f in dataclasses.fields(value):
            item = getattr(value, f.name)
            if item is not None:
                out[_json_name(f)] = _encode(
                    item, raw=get_origin(hints[f.name]) is Mapping and Any in get_args(hints[f.name])
                )
        return out
    if isinstance(value, Mapping):
        return {str(k): _encode(v, raw) for k, v in value.items() if raw or v is not None}
    if isinstance(value, list | tuple):
        return [_encode(v, raw) for v in value]
    return value


def _decimal_token(value: Decimal) -> str:
    if not value.is_finite():
        raise ValueError(f"cannot write {value} as a JSON number")
    return str(value)


def _dump(value: Any, depth: int = 0) -> str:
    """JSON text with sorted keys and two-space indent; a ``Decimal`` is written as its own text."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, Decimal):
        return _decimal_token(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float | str):
        return json.dumps(value, allow_nan=False)
    inner = "  " * (depth + 1)
    if isinstance(value, Mapping):
        if not value:
            return "{}"
        rows = [f"{inner}{json.dumps(k)}: {_dump(value[k], depth + 1)}" for k in sorted(value)]
        return "{\n" + ",\n".join(rows) + "\n" + "  " * depth + "}"
    if isinstance(value, list | tuple):
        if not value:
            return "[]"
        rows = [f"{inner}{_dump(v, depth + 1)}" for v in value]
        return "[\n" + ",\n".join(rows) + "\n" + "  " * depth + "]"
    raise TypeError(f"cannot write {type(value).__name__} as JSON: {value!r}")


def _decode(tp: Any, data: Any, path: str) -> Any:
    """Build the stored value of the annotation ``tp`` from parsed JSON; unknown keys raise ``ValueError``."""
    origin = get_origin(tp)
    if origin in _UNIONS:
        args = [a for a in get_args(tp) if a is not type(None)]
        if len(args) == 1:
            return _decode(args[0], data, path)
        tags = {cast("str", a.TAG): a for a in args}
        tag = data.get("type") if isinstance(data, Mapping) else None
        if tag not in tags:
            raise ValueError(f"{path}: expected an object with type one of {sorted(tags)}, got {tag!r}")
        return _decode(tags[tag], data, path)
    if tp is Dist:
        return _decode_dist(data, path)
    if isinstance(tp, type) and dataclasses.is_dataclass(tp):
        return _decode_record(tp, data, path)
    if origin is tuple:
        if not isinstance(data, list | tuple):
            raise ValueError(f"{path}: expected a list")
        args = get_args(tp)
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_decode(args[0], v, f"{path}[{i}]") for i, v in enumerate(data))
        if len(args) != len(data):
            raise ValueError(f"{path}: expected a list of {len(args)} items")
        return tuple(_decode(a, v, f"{path}[{i}]") for i, (a, v) in enumerate(zip(args, data, strict=True)))
    if origin is Mapping:
        if not isinstance(data, Mapping):
            raise ValueError(f"{path}: expected an object")
        key_type, value_type = get_args(tp)
        if get_origin(key_type) is Literal:
            for key in data:
                if key not in get_args(key_type):
                    raise ValueError(f"{path}: unknown key {key!r}")
        return {k: _decode(value_type, v, f"{path}.{k}") for k, v in data.items()}
    return data


def _decode_dist(data: Any, path: str) -> Dist:
    if not isinstance(data, Mapping):
        raise ValueError(f"{path}: expected an object")
    if "form" not in data:
        raise ValueError(f"{path}: a distribution needs a form")
    form = data["form"]
    params = {k: v for k, v in data.items() if k != "form"}
    if form in _DIST_PARAMS:
        for key in params:
            if key not in _DIST_PARAMS[form]:
                raise ValueError(f"{path}: unknown key {key!r} for the form {form!r}")
    return Dist(form, params)


def _decode_record(cls: type, data: Any, path: str) -> Any:
    if not isinstance(data, Mapping):
        raise ValueError(f"{path}: expected an object")
    hints = _hints(cls)
    by_name = {_json_name(f): f for f in dataclasses.fields(cast("Any", cls))}
    tag = getattr(cls, "TAG", None)
    for key in data:
        if key not in by_name and not (tag is not None and key == "type"):
            raise ValueError(f"{path}: unknown key {key!r}")
    kwargs: dict[str, Any] = {}
    for name, f in by_name.items():
        tp = hints[f.name]
        if name in data:
            kwargs[f.name] = _decode(tp, data[name], f"{path}.{name}" if path else name)
        elif f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING:
            continue
        elif type(None) in get_args(tp):
            kwargs[f.name] = None
        elif isinstance(tp, type) and dataclasses.is_dataclass(tp):
            kwargs[f.name] = _decode_record(tp, {}, f"{path}.{name}" if path else name)
        else:
            raise ValueError(f"{path}: missing {name!r}")
    return cls(**kwargs)


def _reject_constant(token: str) -> Any:
    raise ValueError(f"{token} is not a JSON number")


# ---------------------------------------------------------------------------------------------------------------------
# The configuration


@dataclass(frozen=True)
class PlantConfig(_Node):
    """One plant, completely (X-10, W20). ``origins`` maps a dotted path to ``default`` or ``computed``; a path that
    is absent is ``given``. The configuration is a value: every method that changes it returns a new one."""

    demand: DemandConfig
    production: ProductionConfig
    docks: DockConfig
    warehouse: WarehouseConfig
    network: NetworkConfig
    fleets: FleetsConfig
    energy: EnergyConfig
    run: RunConfig
    origins: Mapping[str, Origin] = field(default_factory=dict)

    def __post_init__(self) -> None:
        super().__post_init__()
        origins = {p: o for p, o in self.origins.items() if o != "given"}
        object.__setattr__(self, "origins", origins)

    def origin(self, path: str) -> Origin:
        """The origin of the value at ``path``: ``given`` unless it was filled by a default or by the sizer."""
        return self.origins.get(path, "given")

    def get(self, path: str) -> Any:
        """The stored value at a dotted path, e.g. ``fleets.A.v_loaded`` or ``network.parking_capacity.B``;
        ``KeyError`` for a path that names nothing."""
        value: Any = self
        for segment in path.split("."):
            value = _read(value, segment, path)
        return value

    def replace(self, path: str, value: Any, *, origin: Origin = "given") -> PlantConfig:
        """A copy with ``value`` at ``path``, converted like a constructor argument. The origin of the path becomes
        ``origin`` and those of the paths below it are forgotten. ``KeyError`` for a path that names nothing.

        A default that depends on another value (``skus`` on ``sku_count``, ``sku_count`` on ``skus``, a parking
        capacity on its fleet's count, ``aspect_ratio`` on ``warehouse_layout``, ``mono_sku_percentage`` on the
        concentration mode) and still has origin ``default`` is recomputed from the copy, or removed when it no longer
        applies (X-14): no stale default is left behind. A value given by hand or computed is never touched."""
        return self._set(path, value, origin)._refresh()

    def _set(self, path: str, value: Any, origin: Origin) -> PlantConfig:
        """``replace`` without recomputing the dependent defaults."""
        segments = path.split(".")
        if segments[0] == "origins":
            raise KeyError(path)
        changed = _write(self, segments, value, path)
        below = path + "."
        origins = {p: o for p, o in self.origins.items() if p != path and not p.startswith(below)}
        if origin != "given":
            origins[path] = origin
        return dataclasses.replace(changed, origins=origins)

    def _clear_dependent(self) -> tuple[PlantConfig, list[str]]:
        """A copy in which every dependent default with origin ``default`` is absent, and the paths cleared."""
        config: PlantConfig = self
        cleared = []
        for path in _DEPENDENT:
            if self.origins.get(path) == "default":
                config = config._set(path, None, "given")
                cleared.append(path)
        return config, cleared

    def _refresh(self) -> PlantConfig:
        """Recompute every dependent default with origin ``default`` from the rest of the configuration (X-14)."""
        config, cleared = self._clear_dependent()
        return config._fill(frozenset(cleared)) if cleared else self

    def with_overrides(self, values: Mapping[str, Any]) -> PlantConfig:
        """Set several paths as ``given`` (W20). A key is a dotted path or the same with ``__`` for ``.``, the form
        of a model parameter name; an unknown path raises ``KeyError``. No other value given by hand or computed is
        touched; a dependent default follows its source, as in ``replace`` (X-14)."""
        config = self
        for key, value in values.items():
            config = config.replace(key.replace("__", "."), value)
        return config

    def with_defaults(self) -> PlantConfig:
        """A copy in which every absent field that has a default holds it, with origin ``default`` (X-10). A field
        that was given, even equal to its default, stays ``given``. A default that depends on another value and has
        origin ``default`` is treated as absent and computed again, so it follows that value (X-14)."""
        return self._clear_dependent()[0]._fill(None)

    def _fill(self, only: frozenset[str] | None) -> PlantConfig:
        """Fill the absent fields that have a default, in the order of ``_DEFAULTS``; only those of ``only`` when it
        is given."""
        config = self
        for path, default in _DEFAULTS:
            if only is not None and path not in only:
                continue
            try:
                current = config.get(path)
            except KeyError:
                continue
            if current is not None:
                continue
            value = default(config) if callable(default) else default
            if value is not _SKIP:
                config = config._set(path, value, "default")
        return config

    def to_dict(self) -> dict[str, Any]:
        """The JSON form as a dictionary; numbers are ``Decimal`` or ``int``. ``origins`` lists only paths whose
        origin is not ``given``; a field that is None is absent."""
        out: dict[str, Any] = {"schema": SCHEMA, "version": VERSION}
        for f in dataclasses.fields(self):
            if f.name != "origins":
                out[f.name] = _encode(getattr(self, f.name))
        out["origins"] = dict(self.origins)
        return out

    def to_json(self) -> str:
        """The JSON text: keys sorted, two-space indent, a trailing newline; a number is written as its own text."""
        return _dump(self.to_dict()) + "\n"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PlantConfig:
        """Build a configuration from its JSON form. ``schema`` and ``version`` must be those of this release and
        an unknown key anywhere raises ``ValueError``. Nothing is recorded as a default (``with_defaults`` does)."""
        if not isinstance(data, Mapping):
            raise ValueError("plant configuration: expected an object")
        if data.get("schema") != SCHEMA:
            raise ValueError(f"plant configuration: schema must be {SCHEMA!r}, got {data.get('schema')!r}")
        version = data.get("version")
        if type(version) is not int or version != VERSION:
            raise ValueError(f"plant configuration: version must be {VERSION}, got {version!r}")
        body = {k: v for k, v in data.items() if k not in ("schema", "version")}
        origins = body.get("origins", {})
        if not isinstance(origins, Mapping):
            raise ValueError("origins: expected an object")
        for path, origin in origins.items():
            if origin not in ("default", "computed"):
                raise ValueError(f"origins.{path}: expected 'default' or 'computed', got {origin!r}")
        config = _decode_record(cls, body, "")
        for path in origins:
            try:
                config.get(path)
            except KeyError:
                raise ValueError(f"origins: unknown path {path!r}") from None
        return cast("PlantConfig", config)

    @classmethod
    def from_json(cls, text: str) -> PlantConfig:
        """Read the JSON text; numbers are read as their decimal text (S-02)."""
        data = json.loads(text, parse_float=Decimal, parse_constant=_reject_constant)
        return cls.from_dict(data)

    @classmethod
    def read(cls, path: str | Path) -> PlantConfig:
        return cls.from_json(Path(path).read_text(encoding="utf-8"))

    def write(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json(), encoding="utf-8", newline="\n")
