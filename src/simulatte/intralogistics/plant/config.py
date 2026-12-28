"""The plant configuration: a frozen dataclass tree that reads from and writes to JSON.

The fields are grouped in eight parts: demand, production, docks, warehouse, network, fleets, energy and run. A field
that is ``None`` was not given: ``with_defaults`` fills its default (origin ``default``), the sizer fills a count
(origin ``computed``) and validation lists a required one. Nothing here checks a value: constructors convert and do
not validate; only what a conversion itself cannot do raises ``ValueError``.

Numbers: a count stays an ``int``; a ``bool`` or a non-integral value is kept as given, so that
validation can report it. Any other number is stored as a ``Decimal``, a float through its ``repr``, so ``0.1`` stays
``0.1``. JSON numbers are read as ``Decimal`` and written back as their own text. A derived value (geometry, nominal
estimates, station capacities) is never stored.
"""

from __future__ import annotations

import dataclasses
import difflib
import functools
import itertools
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
"""The length of a staging area and of a truck bed, in metres."""
STAGING_WIDTH = TRUCK_BED_WIDTH = Decimal("2.4")
"""The width of a staging area and of a truck bed, in metres."""
TRUCK_CAPACITY = 33
STAGING_ROWS = 3
STAGING_COLUMNS = 11
BACKBONE_CAPACITY = 2
"""Places of every node on an interface backbone, whatever ``node_capacity``: backbones are two-lane."""

_UNIONS = (typing.Union, types.UnionType)
_FLEETS: tuple[str, ...] = ("A", "B", "C")


# ---------------------------------------------------------------------------------------------------------------------
# Conversion of numbers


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
    """Convert ``value`` to the stored form of the annotation ``tp``; a value that does not fit is kept as given. So is
    what is given for a count: a decimal is never rounded into an ``int``, and validation reports it."""
    if value is None:
        return None
    if tp is Decimal:
        return _to_real(value)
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
# Distributions

_DIST_PARAMS: dict[str, tuple[str, ...]] = {
    "constant": ("value",),
    "exponential": ("mean",),
    "uniform": ("min", "max"),
    "gamma": ("shape", "scale"),
    "triangular": ("min", "mode", "max"),
}


@dataclass(frozen=True)
class Dist(_Node):
    """A distribution by its form and parameters only; its mean is computed.

    Build one with the class methods :meth:`constant`, :meth:`exponential`, :meth:`uniform`, :meth:`gamma` and
    :meth:`triangular`. Nothing is checked here; ``validate`` checks the parameters (``min < max`` for a uniform or a
    triangular, ``min <= mode <= max``, a positive mean, shape and scale) and the forms each demand parameter allows.
    A single value is written ``constant``: a uniform or triangular with equal bounds is refused.

    Attributes:
        form: ``constant``, ``exponential``, ``uniform``, ``gamma`` or ``triangular``.
        params: The parameters by name: constant ``value``; exponential ``mean``; uniform ``min``, ``max``; gamma
            ``shape``, ``scale``; triangular ``min``, ``mode``, ``max``.
    """

    form: DistForm
    params: Mapping[str, Real]

    @classmethod
    def constant(cls, value: Exact) -> Dist:
        """The distribution that is always `value`; it draws nothing."""
        return cls("constant", {"value": value})  # ty: ignore[invalid-argument-type]

    @classmethod
    def exponential(cls, mean: Exact) -> Dist:
        """The exponential distribution of mean `mean`."""
        return cls("exponential", {"mean": mean})  # ty: ignore[invalid-argument-type]

    @classmethod
    def uniform(cls, min: Exact, max: Exact) -> Dist:
        """The uniform distribution between `min` and `max`."""
        return cls("uniform", {"min": min, "max": max})  # ty: ignore[invalid-argument-type]

    @classmethod
    def gamma(cls, shape: Exact, scale: Exact) -> Dist:
        """The gamma distribution of shape `shape` and scale `scale`, of mean ``shape * scale``."""
        return cls("gamma", {"shape": shape, "scale": scale})  # ty: ignore[invalid-argument-type]

    @classmethod
    def triangular(cls, min: Exact, mode: Exact, max: Exact) -> Dist:
        """The triangular distribution between `min` and `max` with its mode at `mode`."""
        return cls("triangular", {"min": min, "mode": mode, "max": max})  # ty: ignore[invalid-argument-type]

    def _p(self, name: str) -> Fraction:
        return exact(self.params[name])

    @property
    def lower(self) -> Fraction | None:
        """The lower bound of the support: the value of a constant, the ``min`` of a uniform or triangular;
        None for exponential and gamma."""
        if self.form == "constant":
            return self._p("value")
        if self.form in ("uniform", "triangular"):
            return self._p("min")
        return None

    @property
    def mean(self) -> Fraction:
        """The mean, exact: ``shape * scale`` for a gamma, ``(min + max) / 2`` for a uniform,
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
# Demand


@dataclass(frozen=True)
class SkuRecord(_Node):
    """One SKU of the master order.

    Attributes:
        id: The SKU's id, unique in the configuration.
        sku_class: Its class, ``"A"``, ``"B"`` or ``"C"``, when given; ``class`` in JSON.
        pallet_production_time: The production time of one pallet of this SKU, in seconds, when it differs from the
            plant's ``production.pallet_production_time``.
    """

    id: str
    sku_class: Literal["A", "B", "C"] | None = field(default=None, metadata={"json": "class"})
    pallet_production_time: Real | None = None


@dataclass(frozen=True)
class ProfileSpec(_Node):
    """A demand profile: a weighted list of SKUs an order's composition is drawn from.

    Attributes:
        id: The profile's id, unique among the profiles.
        skus: Its SKUs, a non-empty ordered list of distinct known ids.
        weights: One positive weight per SKU.
        probability: The probability that an order is drawn from this profile; the probabilities sum to 1.
        alpha: The profile's concentration, above 0: given in advanced mode, computed in simplified mode.
    """

    id: str
    skus: tuple[str, ...]
    weights: tuple[Real, ...]
    probability: Real
    alpha: Real | None = None


@dataclass(frozen=True)
class CalibrationRecord(_Node):
    """The record of the mono-SKU calibration; computed by the generator, only stored here."""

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
    """The record of an automatic construction of profiles; computed by the generator, only stored here. The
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
    """Composition of the orders by weighted SKU profiles; a field that is None is absent.

    The profiles are given (manual mode) or constructed from three SKU classes (automatic mode);
    :meth:`automatic` is the short form of the second.

    Attributes:
        profile_count: The number of profiles, above 0. Required.
        profile_mode: ``manual`` or ``automatic``. Required.
        profiles: The profiles: given in manual mode, saved by ``prepare_demand`` in automatic mode.
        code_shares: The share of the SKU codes in each class A, B and C, summing to 1. Required in automatic mode.
        pallet_shares: The share of the pallets in each class, summing to 1. Required in automatic mode.
        profiles_per_sku_min: The least number of profiles a SKU is in, at least 1. Required in automatic mode.
        profiles_per_sku_max: The greatest, at most ``profile_count``. Required in automatic mode.
        class_share_ratio: Within a class, the ratio of the first SKU's target pallet share to the last one's, the
            shares decreasing linearly between them; at least 1, 2 by default.
        profile_seed: The seed of the automatic construction, drawn outside the run. Required in automatic mode.
        concentration_mode: ``simplified`` (the default: each profile's ``alpha`` is computed from
            ``mono_sku_percentage``) or ``advanced`` (each profile gives its ``alpha``). It must be named when manual
            profiles give ``alpha``.
        mono_sku_percentage: The target share of orders of a single SKU, in percent, 0 to 100; 45 by default in
            simplified mode.
        calibration: The record of the calibration, written by ``prepare_demand``.
        construction: The record of the automatic construction, written by ``prepare_demand``.
        max_profile_attempts: Technical parameter of the construction, above 0; 500 by default.
        share_split_concentration: The parameter of the symmetric Dirichlet draw that splits a SKU's share among its
            profiles, above 0; 2 by default.
        base_alpha_min: Technical parameter of the calibration, above 0; 0.3 by default.
        base_alpha_max: Technical parameter of the calibration, at least ``base_alpha_min``; 15 by default.
        scale_alpha_min: Technical parameter of the calibration, above 0; 1e-6 by default.
        scale_alpha_max: Technical parameter of the calibration, above ``scale_alpha_min``; 1e6 by default.
        max_iterations_alpha: The most iterations of the calibration, above 0; 100 by default.
        mono_tolerance: The tolerance of the calibration on the mono-SKU share, a probability above 0; 1e-8 by
            default.
    """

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
        """Make automatic profiles with a value for every parameter the automatic mode requires.

        The defaults are those of ``examples/plant_reference.py``: with them the first fifth of the SKUs carry half
        of the pallets. The values are written into the record, so their origin is ``given`` and the configuration's
        file holds them. ``concentration_mode`` is left absent and takes its default, ``simplified``, with
        ``mono_sku_percentage`` 45 and the default technical parameters.

        A demand needs SKUs: with ``DemandConfig(composition=Profiles.automatic())`` the default 100 SKUs and the
        other demand defaults apply. ``prepare_demand(config)`` then constructs and calibrates the profiles; nothing
        here draws or validates.

        Args:
            profile_count: The number of profiles.
            code_shares: The share of the SKU codes in each class A, B and C.
            pallet_shares: The share of the pallets in each class.
            profiles_per_sku_min: The least number of profiles a SKU is in.
            profiles_per_sku_max: The greatest number of profiles a SKU is in.
            profile_seed: The seed of the construction.
            **fields: Any other field of :class:`Profiles`, for instance ``mono_sku_percentage=30`` or
                ``class_share_ratio=1``.

        Returns:
            The profiles record, with ``profile_mode`` ``automatic``.

        Raises:
            TypeError: A keyword is no field of :class:`Profiles`, or is ``profile_mode``.
        """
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
    """Composition of the orders by a composer of your own.

    Attributes:
        identity: The composer's identity; the composer given to ``builtin_demand`` must have the same.
        version: The composer's version, likewise.
        parameters: A serialisable record of parameters, passed to the composer at each order.
    """

    TAG: ClassVar[str | None] = "custom"

    identity: str
    version: str
    parameters: Mapping[str, Any]


@dataclass(frozen=True)
class DemandConfig(_Node):
    """The demand parameters.

    Attributes:
        skus: The SKU records in master order, with unique ids; by default the ids ``1`` to ``sku_count``.
        sku_count: The number of SKUs, above 0; 100 by default.
        Q: The pallets of every order of the built-in generator, 1 to 33; 33 by default.
        composition: How the built-in generator composes an order: :class:`Profiles` or :class:`CustomComposer`.
            Required by the built-in generator; not read when a generator of your own or a demand trace gives the
            demand.
        order_interarrival_time: The time between two orders, in seconds: constant, exponential, uniform or gamma,
            with a positive lower bound; exponential of mean 3600 by default.
        order_lead_time: The time from an order's issue to its appointment, in seconds: constant, uniform or
            triangular, never below ``k``; uniform from 172800 to 345600 by default.
        arrival_deviation: The truck's arrival minus its appointment, in seconds, possibly negative: constant,
            uniform or triangular; constant 0 by default.
        loading_time_allowance: The time from the appointment to the order's deadline, in seconds, at least 0; 7200
            by default.
    """

    skus: tuple[SkuRecord, ...] | None = None
    sku_count: int | None = None
    Q: int | None = None
    composition: Profiles | CustomComposer | None = None
    order_interarrival_time: Dist | None = None
    order_lead_time: Dist | None = None
    arrival_deviation: Dist | None = None
    loading_time_allowance: Real | None = None


# ---------------------------------------------------------------------------------------------------------------------
# Production, docks, warehouse, network


@dataclass(frozen=True)
class ProductionConfig(_Node):
    """The production parameters.

    Attributes:
        pallet_production_time: The production time of one pallet, in seconds, above 0, unless its SKU record gives
            its own; 5 by default.
        N_lines: The number of production lines, above 0. Given, or computed by the sizer.
        line_utilization: The target utilisation of the lines for the sizer, in (0, 1]; 1 by default.
        k: The production lead, in seconds, at least 0: an order is released ``k`` before its appointment. Given, or
            estimated by the sizer; an absent ``k`` and a ``k`` of 0 are different cases.
        safety_factor_k: The factor the sizer multiplies its estimate of ``k`` by, at least 1; 1 by default.
        k_initial: The starting value of the sizer's iteration on ``k``, in seconds; 86400 by default.
        max_iterations_k: The most iterations of that iteration, above 0; 100 by default.
    """

    pallet_production_time: Real | None = None
    N_lines: int | None = None
    line_utilization: Real | None = None
    k: Real | None = None
    safety_factor_k: Real | None = None
    k_initial: Real | None = None
    max_iterations_k: int | None = None


@dataclass(frozen=True)
class DockConfig(_Node):
    """The dock and staging parameters.

    Attributes:
        N_docks: The number of docks, above 0. Given, or computed by the sizer.
        staging_areas_by_dock: The staging areas of each dock, 1 or 2; 2 by default.
        g_s: The gap between the two areas of one dock, in metres, at least 0; 0.8 by default.
        g_d: The gap between the groups of two docks, in metres, at least 0; 0.8 by default.
        dock_utilization: The target utilisation of the docks for the sizer, in (0, 1]; 1 by default.
    """

    N_docks: int | None = None
    staging_areas_by_dock: int | None = None
    g_s: Real | None = None
    g_d: Real | None = None
    dock_utilization: Real | None = None


@dataclass(frozen=True)
class WarehouseConfig(_Node):
    """The warehouse and pallet parameters.

    Attributes:
        warehouse_layout: ``longitudinal`` or ``transverse``. Required.
        rack_span_positions: The pallet places of a rack span, 1, 2 or 3; 3 by default.
        n_levels: The rack levels, the ground level included, above 0; 4 by default.
        pallet_side_1: A horizontal side of the pallet, in metres; 0.8 by default.
        pallet_side_2: The other horizontal side, in metres; 1.2 by default.
        pallet_height: The pallet's height, in metres; 1.5 by default.
        pallet_front: The side that faces the rack aisle, equal to one of the two sides; 0.8 by default.
        upright_thickness: The thickness of a rack upright, in metres, above 0; 0.1 by default.
        beam_height: The height of a rack beam, in metres, above 0; 0.1 by default.
        inter_pallet_clearance: The clearance between two pallets of a span, in metres; 0.1 by default.
        side_clearance: The clearance between a pallet and an upright, in metres; 0.1 by default.
        top_clearance: The clearance above a pallet, in metres; 0.1 by default.
        rear_clearance: The clearance behind a pallet, in metres; 0.1 by default.
        aisle_clear_width: The clear width of a rack aisle, in metres, above 0; 3 by default.
        n_cross_aisles: The internal cross aisles, at least 0 and fewer than the modules they cross; 0 by default.
        l_cross_aisles: The width of a cross aisle, in metres, above 0; 6 by default.
        N_x: The rack modules along x, above 0. Given, or computed by the sizer with ``N_y``.
        N_y: The rack modules along y, above 0.
        aspect_ratio: The nominal ratio of the warehouse's y size to its x size, above 0, which the sizer aims at;
            by default 1.5 for a longitudinal warehouse and 1 for a transverse one.
        target_occupancy: The share of the rack slots the sizer plans to fill, in (0, 1]; 0.8 by default.
        search_radius: The number of modules the sizer's search examines on each side of its estimate of ``N_x``
            and of ``N_y``; 0 examines the floor and the ceiling only. It has no default and is required when the
            sizer computes them.
    """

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
    """The interface and network parameters.

    Attributes:
        d_1: The distance from the lines to the warehouse, in metres, above 2; 5 by default.
        d_2: The distance from the warehouse to the staging areas, in metres, above 2; 5 by default.
        d_3: The distance from the staging areas to the docks, in metres, above 2; 5 by default.
        interface_movements: ``orthogonal``, the only value; it changes nothing in a run.
        node_capacity: The vehicles a network node admits, above 0; 1 by default. Backbone nodes admit 2, and parking
            and station nodes their places.
        cross_aisle_capacity: The vehicles a cross-aisle node admits, above 0; 2 by default.
        congestion: Whether vehicles wait for one another; True by default. False selects free flow: capacities and
            lanes are not enforced and no deadlock occurs.
        passing_speed: The speed, in m/s, above 0, to which a vehicle is slowed on an arc where it passes an oncoming
            one, under congestion; absent by default, which turns the rule off. It has no effect while every vehicle is
            a point or with congestion off.
        parking_capacity: The places of the parking area of each interface A, B and C, at least the vehicles parked
            there at the start; by default each fleet's vehicle count. It always holds the three keys.
    """

    d_1: Real | None = None
    d_2: Real | None = None
    d_3: Real | None = None
    interface_movements: Literal["orthogonal"] | None = None
    node_capacity: int | None = None
    cross_aisle_capacity: int | None = None
    congestion: bool | None = None
    passing_speed: Real | None = None
    parking_capacity: Mapping[ABC, int | None] = field(default_factory=dict)

    def __post_init__(self) -> None:
        super().__post_init__()
        object.__setattr__(self, "parking_capacity", _per_key(self.parking_capacity))


# ---------------------------------------------------------------------------------------------------------------------
# Fleets, energy, run


@dataclass(frozen=True)
class VehicleConfig(_Node):
    """The vehicle parameters of one fleet. All are required but the last three.

    Attributes:
        v_loaded: The speed with a pallet on board, in m/s, above 0.
        v_unloaded: The speed without one, in m/s, above 0.
        acceleration: In m/s², above 0.
        deceleration: In m/s², above 0.
        t_pickup_base: The base time of a pick-up, in seconds, at least 0.
        t_dropoff_base: The base time of a drop-off, in seconds, at least 0.
        v_lift_loaded: The lift speed with a pallet, in m/s, above 0. Fleets A and B only, as the next three.
        v_lift_unloaded: The lift speed without a pallet.
        v_descent_loaded: The descent speed with a pallet.
        v_descent_unloaded: The descent speed without a pallet.
        vehicle_length: The vehicle's length, in metres, at least 0; 0 by default (a point vehicle).
        min_gap: The least gap between two vehicles, in metres, at least 0; 0 by default.
        vehicle_width: The vehicle's width, in metres, above 0; absent by default, which leaves half the length. It
            only changes how the vehicle is drawn. Under shared management A and B give the same width or none.
    """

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
    vehicle_width: Real | None = None


@dataclass(frozen=True)
class FleetsConfig(_Node):
    """The fleet parameters.

    Fleet A carries pallets from the lines to the racks, fleet B from the racks to the staging areas and fleet C from
    the staging areas into the trucks.

    Attributes:
        A: The vehicle parameters of fleet A.
        B: The vehicle parameters of fleet B; equal to A's under shared management.
        C: The vehicle parameters of fleet C.
        N_A: The vehicles of fleet A, above 0. Given, or computed by the sizer, as the next two.
        N_B: The vehicles of fleet B.
        N_C: The vehicles of fleet C.
        fleet_utilization: The target utilisation of each fleet for the sizer, in (0, 1]; 1 by default. It always
            holds the keys A, B and C.
        fleet_availability: The nominal availability of each fleet for the sizer, in (0, 1]; 1 by default. It adds no
            stops to a run. It always holds the three keys.
        management_AB: ``separate`` (fleets A and B) or ``shared`` (one fleet AB serves both roles). Required.
        management_C: ``shared`` (any C vehicle serves any truck) or ``dedicated`` (from its first mission for a
            truck a C vehicle serves only that truck, until it leaves or the vehicle is sent to charge). Required.
    """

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
    """The energy parameters. The charging threshold belongs to the charging policy, not to the plant.

    Attributes:
        battery: ``active`` or ``inactive``; ``inactive`` by default: nothing drains and no vehicle charges.
        E_max: The battery's capacity, in kWh, above 0. Required when active, as the next two.
        consumption_by_meter: The energy of a metre travelled, loaded or not, in kWh/m, at least 0.
        charging_rate: In kWh/s, above 0.
        initial_charge: The charge at the start, a fraction of ``E_max`` in [0, 1]; 1 by default.
    """

    battery: Literal["active", "inactive"] | None = None
    E_max: Real | None = None
    consumption_by_meter: Real | None = None
    charging_rate: Real | None = None
    initial_charge: Real | None = None


@dataclass(frozen=True)
class RunConfig(_Node):
    """The run parameters.

    Attributes:
        warm_up: The time before the observation window, in seconds, at least 0; 604800 (7 days) by default.
        observation_duration: The length of the observation window, in seconds, above 0; 2592000 (30 days) by
            default.
        replication_count: A number of replications, above 0; 10 by default. It changes nothing: an experiment states
            its own.
        seed: The seed, required. ``plant_environment`` gives it to the environment; ``build_plant`` reads the
            environment's seed, never this field.
    """

    warm_up: Real | None = None
    observation_duration: Real | None = None
    replication_count: int | None = None
    seed: int | None = None


# ---------------------------------------------------------------------------------------------------------------------
# Defaults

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
"""The default of each field that has one, in the order they are filled. A default that depends on the rest of the
configuration is a function of it answering ``_SKIP`` when it does not apply. Counts that the sizer can compute
(``N_lines``, ``N_docks``, ``N_x``, ``N_y``, ``N_A``, ``N_B``, ``N_C``) and ``k`` have no default; the
parking capacity of a fleet takes its vehicle count when that is known."""

_DEPENDENT: tuple[str, ...] = tuple(path for path, default in _DEFAULTS if callable(default))
"""The paths whose default depends on another value: recomputed while their origin is ``default``."""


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


def _parts(obj: Any) -> list[str]:
    """The path segments of the present values of `obj` that a path can name; a key with a dot has no path."""
    if _is_record(obj):
        return [f.name for f in dataclasses.fields(obj) if getattr(obj, f.name) is not None]
    if isinstance(obj, Mapping):
        return [k for k, v in obj.items() if isinstance(k, str) and "." not in k and v is not None]
    return [str(index) for index in range(len(obj))]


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
        if not isinstance(tag, str) or tag not in tags:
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
    if isinstance(form, list | tuple | Mapping):
        raise ValueError(f"{path}: the form of a distribution is a name, got {form!r}")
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
    """The configuration of one plant, completely.

    The configuration is a value: every method that changes it returns a new one. A value is addressed by a dotted
    path, such as ``fleets.A.v_loaded`` or ``network.parking_capacity.B``, and has an origin: ``given`` by hand,
    filled as a ``default``, or ``computed`` by the sizer or ``prepare_demand``. Nothing is checked at construction;
    ``validate`` lists every problem.

    Attributes:
        demand: The demand parameters.
        production: The production parameters.
        docks: The dock and staging parameters.
        warehouse: The warehouse and pallet parameters.
        network: The interface and network parameters.
        fleets: The fleet parameters.
        energy: The energy parameters.
        run: The run parameters.
        origins: The origin of each path that is not ``given``: ``default`` or ``computed``. An entry holds for
            the value and its parts, but for a part with an entry of its own.
    """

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
        """The origin of the value at a dotted path.

        A value without an entry in ``origins`` has the origin of the nearest value around it that has one.

        Args:
            path: A dotted path.

        Returns:
            ``given`` unless the value was filled by a default (``default``) or computed (``computed``), alone or as a
            part of a value around it.
        """
        while path:
            if path in self.origins:
                return self.origins[path]
            path = path.rpartition(".")[0]
        return "given"

    def get(self, path: str) -> Any:
        """The stored value at a dotted path.

        Args:
            path: A dotted path, such as ``fleets.A.v_loaded`` or ``network.parking_capacity.B``.

        Returns:
            The value: an ``int`` for a count, a ``Decimal`` for any other number, None for an absent field.

        Raises:
            KeyError: The path names nothing.
        """
        value: Any = self
        for segment in path.split("."):
            value = _read(value, segment, path)
        return value

    def replace(self, path: str, value: Any, *, origin: Origin = "given") -> PlantConfig:
        """Make a copy with one value changed.

        A default that depends on another value (``skus`` on ``sku_count``, ``sku_count`` on ``skus``, a parking
        capacity on its fleet's count, ``aspect_ratio`` on ``warehouse_layout``, ``mono_sku_percentage`` on the
        concentration mode) and still has origin ``default`` is recomputed from the copy, or removed when it no longer
        applies: no stale default is left behind. A value given by hand or computed is never touched.

        Args:
            path: A dotted path.
            value: The new value, converted like a constructor argument.
            origin: The origin the path takes. The origins of the paths below it are forgotten. With ``given``, a value
                around it that has an entry in ``origins`` loses it, and its other parts take the entry's origin.

        Returns:
            The new configuration.

        Raises:
            KeyError: The path names nothing.
        """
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
        # ``given`` is the absence of an entry, so no value around the path may keep one: it passes to the other parts.
        around: Any = self
        prefix, inherited = "", None
        for segment, inner in itertools.pairwise(segments):
            around = _read(around, segment, path)
            prefix += segment
            inherited = origins.pop(prefix, inherited)
            prefix += "."
            if inherited is not None:
                for part in _parts(around):
                    if part != inner:
                        origins.setdefault(prefix + part, inherited)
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
        """Recompute every dependent default with origin ``default`` from the rest of the configuration."""
        config, cleared = self._clear_dependent()
        return config._fill(frozenset(cleared)) if cleared else self

    def with_overrides(self, values: Mapping[str, Any]) -> PlantConfig:
        """Make a copy with several values changed, each as ``given``.

        No other value given by hand or computed is touched; a dependent default follows its source, as in
        :meth:`replace`.

        Args:
            values: The new value of each path. A key is a dotted path, or the same with ``__`` for ``.``, the
                form of a model parameter name.

        Returns:
            The new configuration.

        Raises:
            KeyError: A path names nothing.
        """
        config = self
        for key, value in values.items():
            config = config.replace(key.replace("__", "."), value)
        return config

    def with_defaults(self) -> PlantConfig:
        """Make a copy in which every absent field that has a default holds it.

        A field that was given, even equal to its default, stays ``given``. A default that depends on another value
        and has origin ``default`` is treated as absent and computed again, so it follows that value.

        Returns:
            The new configuration; each filled path has origin ``default``.
        """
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
        """The JSON form as a dictionary.

        Returns:
            The dictionary, with ``schema`` and ``version``. Numbers are ``Decimal`` or ``int``; ``origins`` lists
            only paths whose origin is not ``given``; a field that is None is absent.
        """
        out: dict[str, Any] = {"schema": SCHEMA, "version": VERSION}
        for f in dataclasses.fields(self):
            if f.name != "origins":
                out[f.name] = _encode(getattr(self, f.name))
        out["origins"] = dict(self.origins)
        return out

    def to_json(self) -> str:
        """The JSON text.

        Returns:
            The text: keys sorted, two-space indent, a trailing newline; a number is written as its own text.
        """
        return _dump(self.to_dict()) + "\n"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PlantConfig:
        """Build a configuration from its JSON form.

        Nothing is recorded as a default; ``with_defaults`` does that.

        Args:
            data: The dictionary of :meth:`to_dict`.

        Returns:
            The configuration.

        Raises:
            ValueError: ``schema`` or ``version`` is not this schema's, or a key is unknown anywhere.
        """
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
        """Build a configuration from its JSON text.

        Args:
            text: The text of :meth:`to_json`. Numbers are read as their decimal text, never as floats.

        Returns:
            The configuration.

        Raises:
            ValueError: As :meth:`from_dict`, or the text is not JSON.
        """
        data = json.loads(text, parse_float=Decimal, parse_constant=_reject_constant)
        return cls.from_dict(data)

    @classmethod
    def read(cls, path: str | Path) -> PlantConfig:
        """Read a configuration from the JSON file `path` (UTF-8); raises as :meth:`from_json`."""
        return cls.from_json(Path(path).read_text(encoding="utf-8"))

    def write(self, path: str | Path) -> None:
        """Write the configuration's JSON text to the file `path`, replacing it."""
        Path(path).write_text(self.to_json(), encoding="utf-8", newline="\n")
