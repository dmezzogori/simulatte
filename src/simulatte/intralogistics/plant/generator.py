"""The plant's built-in demand generator, its custom composers and the demand report.

:func:`builtin_demand` gives a :data:`~simulatte.intralogistics.plant.demand.DemandFactory` whose generators draw
each order from three components, each on its own stream of the :class:`DemandContext`: the arrival
process (``demand.interarrival``), the composition (``demand.composition``: the profile composer or a :class:`Composer`
of
your own) and the truck times (``demand.lead_time`` and ``demand.deviation``). The
factory's ``check`` refuses, before the plant is built, a configuration it cannot serve: profiles that were not
prepared or a composer that is not the configuration's. :func:`prepare_demand` constructs,
calibrates and reports: nothing is constructed or calibrated at build time, and replications use the saved
profiles. Every sum of floats here is ``math.fsum``; nothing here draws but through the streams it is
given.
"""

from __future__ import annotations

import dataclasses
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Any, Protocol

from simulatte.intralogistics.plant.config import (
    CalibrationRecord,
    ConstructionRecord,
    CustomComposer,
    PlantConfig,
    Profiles,
    ProfileSpec,
)
from simulatte.intralogistics.plant.construction import _classes, class_counts, construct_profiles, target_shares
from simulatte.intralogistics.plant.demand import DemandContext, DemandError, Order
from simulatte.intralogistics.plant.draws import sampler
from simulatte.intralogistics.plant.exact import decimal_text, exact
from simulatte.intralogistics.plant.profiles import (
    Profile,
    ProfileComposer,
    SkuSummary,
    Summary,
    calibrate,
    calibrated_specs,
    exact_shares,
    expected_summary,
    fingerprint,
)
from simulatte.intralogistics.plant.validation import ConfigError, Problem, _Validator, validate

__all__ = [
    "BuiltinDemand",
    "BuiltinGenerator",
    "Composer",
    "DemandReport",
    "PreparedDemand",
    "ShareDeviation",
    "builtin_demand",
    "demand_shares",
    "prepare_demand",
]

_BASE = "demand.composition"
_CLASSES = ("A", "B", "C")
_PAIRS = (("A", "B"), ("B", "C"), ("A", "C"))
_SUM_TOLERANCE = Fraction(1, 10**12)
"""The absolute and the relative tolerance within which two shares are tied."""
_OUTPUT_FORM = "a sequence of (SKU, quantity) pairs or a mapping"
_PREPARED_PATHS = ("demand.composition", "demand.skus", "demand.sku_count", "demand.Q")
"""The paths whose validation errors stop :func:`prepare_demand`: the composition and what it reads."""


class Composer(Protocol):
    """A user composer: passed to :func:`builtin_demand`, its `identity` and `version` must equal those of
    the configuration's ``CustomComposer`` record, which supplies its `parameters`.

    :meth:`compose` receives the SKU ids in master order, ``Q``, the order's sequence number and issue time, the
    record's parameters and the stream ``demand.composition``, and returns the order's composition: an ordered sequence
    of ``(SKU, quantity)`` pairs or an ordered mapping of SKU to quantity, with distinct SKUs and non-negative integer
    quantities summing to ``Q``. A composer may also declare ``pallet_shares``, a mapping of SKU id to its pallet share
    as decimal text, which :func:`demand_shares` hands to the sizer."""

    identity: str
    version: str

    def compose(
        self,
        *,
        skus: tuple[str, ...],
        Q: int,
        sequence: int,
        issue: float,
        parameters: Mapping[str, Any],
        rng: random.Random,
    ) -> Sequence[tuple[str, int]] | Mapping[str, int]: ...


def _name(composition: CustomComposer) -> str:
    return f"custom:{composition.identity}@{composition.version}"


def _total(values: Sequence[Fraction]) -> Fraction:
    total = Fraction(0)
    for value in values:
        total += value
    return total


# ---------------------------------------------------------------------------------------------------------------------
# The generator


class BuiltinGenerator:
    """The generator of :class:`BuiltinDemand` for one run: its state depends only on the context it is made
    with.

    Each call of :meth:`next_order` draws, in this order and each from its own stream: the interarrival
    time ``delta`` (``demand.interarrival``), so that ``issue_n = issue_(n-1) + delta_n`` from ``issue_0 = 0``;
    the composition (``demand.composition``), by the profile composer (the order's ``profile`` its index
    z) or by the composer (``profile`` None); the lead time ``L`` (``demand.lead_time``) and the deviation
    (``demand.deviation``). ``appointment = issue + L`` as the float sum, computed so and in no other form, which
    the intake's check ``appointment >= issue + k`` accepts for every ``L >= k``, and ``deadline = appointment +
    loading_time_allowance``.
    A constant law draws nothing. Replacing the composer changes no draw of the other components.

    A composer's output: a mapping is read in its order, a sequence as pairs; each entry that is a list or
    a tuple becomes a tuple, entries of two items whose quantity is the integer 0 (``type(q) is int``) are removed
    without reordering, and everything else goes into the order unchanged, for the intake to report at the issue.
    An output that is neither a sequence (other than text) nor a mapping raises :class:`DemandError` here,
    when the order is drawn.

    `name` is ``"profiles"`` or ``"custom:<identity>@<version>"``; `quantity` is ``Q``, which the intake checks every
    order against; `profiles` are the saved profiles read in floats, None with a composer."""

    name: str
    quantity: int
    profiles: tuple[Profile, ...] | None

    def __init__(self, context: DemandContext, composer: Composer | None) -> None:
        demand = context.config
        composition = demand.composition
        interarrival, lead, deviation = demand.order_interarrival_time, demand.order_lead_time, demand.arrival_deviation
        allowance = demand.loading_time_allowance
        # the builder's context holds the demand with its defaults filled
        assert interarrival is not None and lead is not None and deviation is not None and allowance is not None
        self._context = context
        self.quantity = context.Q
        self._issue = 0.0
        self._sequence = 0
        self._composer: Composer | None = None
        self._parameters: Mapping[str, Any] = {}
        self._profile_composer: ProfileComposer | None = None
        self.profiles = None
        if isinstance(composition, Profiles):
            if composer is not None:
                raise ValueError("BuiltinGenerator: a composer is given, but the composition is by profiles")
            if composition.profiles is None:
                raise ValueError("BuiltinGenerator: the profiles are not saved; prepare_demand constructs them")
            self.name = "profiles"
            self.profiles = tuple(Profile.from_spec(spec, z) for z, spec in enumerate(composition.profiles, start=1))
            self._profile_composer = ProfileComposer(self.profiles, context.Q)
        elif isinstance(composition, CustomComposer):
            if composer is None:
                raise ValueError(f"BuiltinGenerator: the composition {_name(composition)} needs its composer")
            self.name = _name(composition)
            self._composer = composer
            self._parameters = composition.parameters
        else:
            raise ValueError(f"BuiltinGenerator: no composition to draw from (got {composition!r})")
        self._interarrival = sampler(interarrival, context.stream("interarrival"))
        self._composition = context.stream("composition")
        self._lead = sampler(lead, context.stream("lead_time"))
        self._deviation = sampler(deviation, context.stream("deviation"))
        self._allowance = float(allowance)

    def next_order(self) -> Order:
        """The next order; never None: the intake stops asking at the horizon.

        Returns:
            The order, not yet checked: the plant checks it at its issue.
        """
        self._issue = issue = self._issue + self._interarrival()
        self._sequence = sequence = self._sequence + 1
        if self._profile_composer is not None:
            profile, composition = self._profile_composer.compose(self._composition)
        else:
            profile, composition = None, self._composed(sequence, issue)
        lead = self._lead()
        deviation = self._deviation()
        appointment = issue + lead
        return Order(
            sequence=sequence,
            issue=issue,
            composition=composition,
            appointment=appointment,
            deviation=deviation,
            deadline=appointment + self._allowance,
            profile=profile,
        )

    def _composed(self, sequence: int, issue: float) -> tuple[Any, ...]:
        """The composer's output as an order's composition."""
        composer = self._composer
        assert composer is not None
        context = self._context
        output: Any = composer.compose(
            skus=context.skus,
            Q=context.Q,
            sequence=sequence,
            issue=issue,
            parameters=self._parameters,
            rng=self._composition,
        )
        if isinstance(output, Mapping):
            entries: list[Any] = list(output.items())
        elif isinstance(output, Sequence) and not isinstance(output, (str, bytes, bytearray)):
            entries = list(output)
        else:
            raise DemandError(self.name, sequence, repr(output), _OUTPUT_FORM)
        kept: list[Any] = []
        for entry in entries:
            if isinstance(entry, (list, tuple)):
                entry = tuple(entry)
                if len(entry) == 2 and type(entry[1]) is int and entry[1] == 0:
                    continue
            kept.append(entry)
        return tuple(kept)


# ---------------------------------------------------------------------------------------------------------------------
# The factory and its check


def _problem(path: str, value: str, constraint: str, rule: str) -> Problem:
    return Problem(path, value, constraint, rule, "error")


def _composer_problems(composition: CustomComposer, composer: Composer | None) -> list[Problem]:
    """A custom composition needs its composer, whose identity and version are the record's."""
    if composer is None:
        return [
            _problem(
                _BASE,
                repr(_name(composition)),
                f"the composition is the custom composer {_name(composition)}: pass the composer to "
                "builtin_demand(composer=...); there is no registry of composers",
                "custom_composer",
            )
        ]
    problems = []
    for name in ("identity", "version"):
        given, recorded = getattr(composer, name, None), getattr(composition, name)
        if given != recorded:
            problems.append(
                _problem(
                    f"{_BASE}.{name}",
                    repr(recorded),
                    f"the composer's {name} {given!r} must equal the configuration's {recorded!r}",
                    "custom_composer",
                )
            )
    return problems


def _calibration_problems(composition: Profiles, specs: tuple[ProfileSpec, ...], Q: Any) -> list[Problem]:
    """Simplified mode needs the calibration of the configuration as it is: a simplified calibration whose
    fingerprint is that of the current profiles, ``Q`` and calibration parameters (the bases' and the search's, defaults
    filled), whose target is ``mono_sku_percentage / 100`` (as the record stores it, its exact decimal text), and whose
    concentrations are the saved ones (``calibrated_specs``)."""
    calibration = composition.calibration
    path = f"{_BASE}.calibration"
    if calibration is None:
        return [
            _problem(
                path,
                "missing",
                "simplified mode needs the calibration of the current profiles; prepare_demand calibrates",
                "stale_calibration",
            )
        ]
    try:
        current = fingerprint(specs, Q, composition)
    except (TypeError, ValueError):  # profiles that do not validate are reported with their own problems
        current = None
    if calibration.mode != "simplified" or calibration.fingerprint != current:
        return [
            _problem(
                path,
                calibration.fingerprint,
                f"the calibration is stale: it was made for the profiles, Q and calibration parameters of fingerprint "
                f"{calibration.fingerprint} (mode {calibration.mode}), and the current ones have {current}; an edit of "
                "the supports, weights, probabilities, Q, base_alpha_min, base_alpha_max, scale_alpha_min, "
                "scale_alpha_max, max_iterations_alpha or mono_tolerance requires a new calibration (prepare_demand)",
                "stale_calibration",
            )
        ]
    problems: list[Problem] = []
    percentage = composition.mono_sku_percentage
    try:
        target = exact(percentage) / 100  # ty: ignore[invalid-argument-type]
    except (TypeError, ValueError):  # validate reports a percentage that is not a number
        target = None
    if calibration.target is None or target is None or exact(calibration.target) != target:
        shown = "none" if calibration.target is None else format(calibration.target, "f")
        problems.append(
            _problem(
                path,
                shown,
                f"the calibration is stale: it was made for the target {shown}, and mono_sku_percentage "
                f"{percentage} gives {'no target' if target is None else decimal_text(target)}; a new target requires "
                "a new calibration (prepare_demand)",
                "stale_calibration",
            )
        )
        return problems
    try:
        expected = calibrated_specs(specs, calibration)
    except ValueError:  # bases that are not one per profile: a record that is not this configuration's
        expected = None
    for i, spec in enumerate(specs):
        alpha = None if expected is None else expected[i].alpha
        if spec.alpha is not None and (alpha is None or not _same(spec.alpha, alpha)):  # absence is listed apart
            problems.append(
                _problem(
                    f"{_BASE}.profiles.{i}.alpha",
                    format(spec.alpha, "f") if isinstance(spec.alpha, Decimal) else repr(spec.alpha),
                    f"the concentration of the profile {spec.id!r} is not the one its calibration gives "
                    f"({'none' if alpha is None else format(alpha, 'f')}): in simplified mode the concentrations are "
                    "computed by the calibration (prepare_demand), never given",
                    "stale_calibration",
                )
            )
    return problems


_REMOVE = (
    "the saved profiles were constructed under other parameters, and nothing is constructed again implicitly: remove "
    "the profiles, the construction and the calibration (replace demand.composition.profiles, "
    "demand.composition.construction and demand.composition.calibration with None) and call prepare_demand, which "
    "constructs and calibrates anew"
)


def _exact_map(values: Mapping[str, Any]) -> dict[str, Fraction]:
    return {key: exact(value) for key, value in values.items()}


def _construction_problems(
    composition: Profiles, specs: tuple[ProfileSpec, ...], record: ConstructionRecord, skus: Sequence[str]
) -> list[Problem]:
    """The saved profiles of automatic mode belong to the parameters their construction was made under. The
    record is compared with the current configuration (`composition` with its defaults filled, `skus` the master
    order): ``seed`` with ``profile_seed``; ``requested_code_shares`` with ``code_shares``; the classes with those
    derived for the current master order; the initial targets with those of the current ``pallet_shares`` and
    ``class_share_ratio`` (each class's total with its pallet share first); the number of saved profiles with
    ``profile_count``; each degree with ``profiles_per_sku_min`` and ``profiles_per_sku_max``; ``attempts`` with
    ``max_profile_attempts``. ``share_split_concentration`` is not recorded and not checked, and a change of the
    per-SKU bounds that keeps every recorded degree within them is not seen. A value that does not validate is
    ``validate``'s to report and is skipped here."""
    problems: list[Problem] = []

    def stale(path: str, value: str, what: str) -> None:
        problems.append(_problem(path, value, f"the construction is stale: {what}; {_REMOVE}", "stale_construction"))

    seed, count = composition.profile_seed, composition.profile_count
    if isinstance(seed, int) and record.seed != seed:
        stale(
            f"{_BASE}.profile_seed",
            repr(seed),
            f"it was made with profile_seed {record.seed}, and the current is {seed}",
        )
    if isinstance(count, int) and count != len(specs):
        stale(f"{_BASE}.profile_count", repr(count), f"it made {len(specs)} profiles, and profile_count is {count}")
    lo, hi, limit = composition.profiles_per_sku_min, composition.profiles_per_sku_max, composition.max_profile_attempts
    if isinstance(lo, int) and any(degree < lo for degree in record.degrees.values()):
        stale(f"{_BASE}.profiles_per_sku_min", repr(lo), f"a recorded degree is below profiles_per_sku_min {lo}")
    if isinstance(hi, int) and any(degree > hi for degree in record.degrees.values()):
        stale(f"{_BASE}.profiles_per_sku_max", repr(hi), f"a recorded degree is above profiles_per_sku_max {hi}")
    if isinstance(limit, int) and record.attempts > limit:
        stale(
            f"{_BASE}.max_profile_attempts",
            repr(limit),
            f"it took {record.attempts} attempts, more than max_profile_attempts {limit} admits",
        )
    ratio = composition.class_share_ratio
    if composition.code_shares is None or composition.pallet_shares is None or ratio is None:
        return problems
    try:
        code: dict[str, Any] = dict(composition.code_shares)
        pallet: dict[str, Any] = dict(composition.pallet_shares)
        requested, current = _exact_map(record.requested_code_shares), _exact_map(code)
        counts = class_counts(len(skus), code)
    except (TypeError, ValueError):  # code shares that do not validate
        return problems
    if requested != current:
        shown = ", ".join(f"{c} {text}" for c, text in record.requested_code_shares.items())
        stale(
            f"{_BASE}.code_shares", "edited", f"it was made with the code shares {shown}, and the current ones differ"
        )
        return problems
    classes = _classes(skus, counts)
    if classes != dict(record.classes):
        stale(
            "demand.skus",
            f"{len(skus)} SKUs",
            f"its classes are not those that the code shares give the current master order of {len(skus)} SKUs: the "
            "SKUs or their number changed",
        )
        return problems
    try:
        targets = target_shares(skus, counts, pallet, ratio)
        totals = {c: _total([exact(t) for sku, t in record.targets.items() if classes[sku] == c]) for c in pallet}
        same_pallet = all(totals[c] == exact(pallet[c]) for c in pallet)
        same_targets = _exact_map(record.targets) == targets
    except (KeyError, TypeError, ValueError, ZeroDivisionError):  # shares or a ratio that do not validate
        return problems
    if not same_pallet:
        stale(
            f"{_BASE}.pallet_shares",
            "edited",
            "its initial targets add up, by class, to other pallet shares than the current ones",
        )
    elif not same_targets:
        stale(
            f"{_BASE}.class_share_ratio",
            repr(ratio),
            "its initial targets are not those that the current pallet shares and class_share_ratio give",
        )
    return problems


def _same(given: Any, computed: Decimal) -> bool:
    """Whether a saved concentration is the computed one, as exact values."""
    try:
        return exact(given) == exact(computed)
    except (TypeError, ValueError):
        return False


def _profiles_problems(config: PlantConfig, composition: Profiles) -> list[Problem]:
    """What the generator needs of profiles. In automatic mode, the saved profiles and their
    construction record, the saved profiles checked as ``validate`` checks manual ones (it reads them only in
    manual mode); every profile with its ``alpha``; in simplified mode, a calibration that is not stale."""
    demand = config.demand
    specs = composition.profiles
    automatic = composition.profile_mode == "automatic"
    advanced = composition.concentration_mode == "advanced"
    problems: list[Problem] = []
    if automatic and (composition.construction is None or specs is None):
        missing = [name for name in ("construction", "profiles") if getattr(composition, name) is None]
        problems.append(
            _problem(
                f"{_BASE}.{missing[0]}",
                "missing",
                f"automatic mode needs the saved profiles and their construction record ({' and '.join(missing)} "
                "missing): prepare_demand constructs them, and replications use the saved profiles and do not "
                "rebuild them",
                "stale_construction",
            )
        )
    if not isinstance(specs, tuple):
        return problems
    if automatic:
        known = {record.id for record in demand.skus} if isinstance(demand.skus, tuple) else None
        checker = _Validator(config, True)
        checker.manual_profiles(specs, known, advanced=advanced)
        problems.extend(checker.problems)
    if not (automatic and advanced):  # there manual_profiles has reported an absent alpha already
        for i, spec in enumerate(specs):
            if isinstance(spec, ProfileSpec) and spec.alpha is None:
                problems.append(
                    _problem(
                        f"{_BASE}.profiles.{i}.alpha",
                        "missing",
                        f"the profile {spec.id!r} has no concentration alpha: it is given in advanced mode and "
                        "computed by prepare_demand's calibration in simplified mode",
                        "missing_alpha",
                    )
                )
        if composition.construction is not None and isinstance(demand.skus, tuple):
            skus = [record.id for record in demand.skus]
            problems.extend(_construction_problems(composition, specs, composition.construction, skus))
    if composition.concentration_mode == "simplified" and all(isinstance(spec, ProfileSpec) for spec in specs):
        problems.extend(_calibration_problems(composition, specs, demand.Q))
    return problems


def _problems(config: PlantConfig, composer: Composer | None) -> list[Problem]:
    """Every problem that stops the built-in generator serving ``config`` with ``composer``, sorted by path."""
    c = config.with_defaults()
    composition = c.demand.composition
    problems: list[Problem] = []
    if composition is None:
        problems.append(
            _problem(
                _BASE,
                "missing",
                "the built-in generator needs a composition, by profiles or by a custom composer",
                "missing_composition",
            )
        )
    elif isinstance(composition, CustomComposer):
        problems.extend(_composer_problems(composition, composer))
    else:
        if composer is not None:
            problems.append(
                _problem(
                    _BASE,
                    "profiles",
                    f"a composer ({getattr(composer, 'identity', None)!r}) is given, but the composition is by "
                    "profiles; a composer serves a custom composition only",
                    "custom_composer",
                )
            )
        problems.extend(_profiles_problems(c, composition))
    return sorted(problems, key=lambda problem: problem.path)


class BuiltinDemand:
    """The built-in demand factory: each call makes a new :class:`BuiltinGenerator` from its context, with the
    composer given here or the saved profiles. Its :meth:`check` is called by ``build_plant`` before anything is
    built."""

    def __init__(self, *, composer: Composer | None = None) -> None:
        self.composer = composer

    def check(self, config: PlantConfig) -> None:
        """Check that this factory can serve a configuration; ``build_plant`` calls it before it builds anything.

        The rest of the configuration is ``validate``'s.

        Args:
            config: The plant's configuration.

        Raises:
            ConfigError: Listing every problem. There is no composition. For profiles: a composer is given;
                automatic mode lacks its saved profiles or construction record; the saved profiles of automatic mode
                break the checks of manual profiles (supports of known, distinct SKUs, positive weights,
                probabilities that sum to 1, an ``alpha`` above 0 in advanced mode), or their construction record is
                not that of the current parameters; a profile has no ``alpha``; in simplified mode the calibration
                is missing or stale. For a custom composition: no composer, or one whose identity or version is not
                the record's. ``prepare_demand(config)`` repairs what it can.
        """
        problems = _problems(config, self.composer)
        if problems:
            raise ConfigError(problems)

    def __call__(self, context: DemandContext) -> BuiltinGenerator:
        """A new generator for one run."""
        return BuiltinGenerator(context, self.composer)


def builtin_demand(*, composer: Composer | None = None) -> BuiltinDemand:
    """Make the built-in demand factory, to give to ``build_plant`` as ``demand``.

    Its generators draw each order from three components, each on its own random stream: the arrival process
    (``order_interarrival_time``), the composition (the profiles of the configuration, or `composer`) and the truck
    times (``order_lead_time`` and ``arrival_deviation``). With profiles, the configuration must be prepared first
    with :func:`prepare_demand`.

    Args:
        composer: The composer of a custom composition (``demand.composition`` a ``CustomComposer`` record); its
            ``identity`` and ``version`` must be the record's. None for a composition by profiles.

    Returns:
        The factory. ``build_plant`` calls its ``check(config)`` before it builds anything.
    """
    return BuiltinDemand(composer=composer)


# ---------------------------------------------------------------------------------------------------------------------
# The report


@dataclass(frozen=True)
class ShareDeviation:
    """The deviation of a SKU's (``key`` its id) or a class's (``key`` ``"class:<c>"``) expected share from its
    initial target, in exact fractions; `lost` when the target is positive and the current share 0 (a warning)."""

    key: str
    target: Fraction
    current: Fraction
    deviation: Fraction
    lost: bool


def _plain(value: Any) -> Any:
    """A JSON-ready copy of `value` (records already made dictionaries by ``dataclasses.asdict``): mappings as
    objects, tuples as lists, a ``Decimal`` or a ``Fraction``
    as its exact decimal text, a float NaN as None."""
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Fraction):
        return decimal_text(value)
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _number(value: float) -> float | None:
    return None if math.isnan(value) else value


@dataclass(frozen=True)
class DemandReport:
    """The demand of a configuration before the run.

    Attributes:
        expected: The expected summary of the prepared profiles: per SKU its pallet share, presence and mean
            quantity when present, the share of mono-SKU orders and the class shares. Empty for a custom composer.
        ranking: The SKUs by decreasing exact expected share, each with its class and float share; shares within
            1e-12 of each other are tied, and ties keep master order.
        notices: Information, never errors: a class whose least share does not exceed the greatest share of the
            class after it, a SKU without expected demand, or the absence of expected values for a composer.
        warnings: One for every SKU whose initial target was positive and whose expected share is now 0.
        deviations: The deviation of each SKU's and class's share from the construction's targets; empty without a
            construction record.
        construction: The record of the automatic construction, when there is one.
        calibration: The record of the calibration, when there is one.
    """

    expected: Summary
    ranking: tuple[tuple[str, str | None, float], ...]
    notices: tuple[Problem, ...]
    warnings: tuple[Problem, ...]
    deviations: tuple[ShareDeviation, ...]
    construction: ConstructionRecord | None
    calibration: CalibrationRecord | None

    def versus(self, observed: Summary) -> tuple[dict[str, Any], ...]:
        """The expected values beside the observed ones: one row per SKU of `observed` (``kind`` ``"sku"``:
        share, presence and mean when present, expected and observed, and the observed count), one per class
        (``"class"``: the share) and one for the share of mono-SKU orders (``"mono"``). An expected value that the
        report does not have (a custom composer's) is None.

        Args:
            observed: The observed summary of a run's orders, from ``observed_summary``.

        Returns:
            The rows, each a dictionary.
        """
        expected = {line.sku: line for line in self.expected.skus}
        rows: list[dict[str, Any]] = []
        for line in observed.skus:
            known: SkuSummary | None = expected.get(line.sku)
            rows.append(
                {
                    "kind": "sku",
                    "key": line.sku,
                    "class": line.sku_class,
                    "expected_share": None if known is None else known.share,
                    "observed_share": line.share,
                    "expected_presence": None if known is None else known.presence,
                    "observed_presence": line.presence,
                    "expected_mean_when_present": None if known is None else known.mean_when_present,
                    "observed_mean_when_present": line.mean_when_present,
                    "observed_count": line.count,
                }
            )
        classes = list(self.expected.class_shares)
        classes += [c for c in observed.class_shares if c not in classes]
        for c in classes:
            rows.append(
                {
                    "kind": "class",
                    "key": c,
                    "expected_share": self.expected.class_shares.get(c),
                    "observed_share": observed.class_shares.get(c),
                }
            )
        rows.append(
            {
                "kind": "mono",
                "key": "mono",
                "expected_share": _number(self.expected.mono_share),
                "observed_share": observed.mono_share,
            }
        )
        return tuple(rows)

    def to_dict(self) -> dict[str, Any]:
        """The report as JSON-ready data: exact values as decimal text (or ``p/q``), floats as they are, an undefined
        value as None.

        Returns:
            A dictionary.
        """
        return _plain(dataclasses.asdict(self))


@dataclass(frozen=True)
class PreparedDemand:
    """What :func:`prepare_demand` gives: the configuration with its computed profiles, construction and calibration,
    and the demand report."""

    config: PlantConfig
    report: DemandReport


def _overlaps(lines: Sequence[SkuSummary], shares: Mapping[str, Fraction]) -> list[Problem]:
    """The class-overlap notices, recomputed from the current profiles: for each pair A-B, B-C and A-C of non-empty
    classes, a notice when the
    minimum expected share of the preceding class is not greater than the maximum of the following one, ties
    included."""
    members: dict[str, list[tuple[str, Fraction]]] = {}
    for line in lines:
        if line.sku_class is not None:
            members.setdefault(line.sku_class, []).append((line.sku, shares.get(line.sku, Fraction(0))))
    notices: list[Problem] = []
    for first, second in _PAIRS:
        if first not in members or second not in members:
            continue
        low = min(members[first], key=lambda item: item[1])
        high = max(members[second], key=lambda item: item[1])
        if _not_greater(low[1], high[1]):
            notices.append(
                Problem(
                    "demand.composition.profiles",
                    f"{first} {format(float(low[1]), '.10g')}, {second} {format(float(high[1]), '.10g')}",
                    f"the minimum expected share {format(float(low[1]), '.10g')} of class {first} (SKU {low[0]!r}) is "
                    f"not greater than the maximum expected share {format(float(high[1]), '.10g')} of class {second} "
                    f"(SKU {high[0]!r}); classes are not reassigned from shares and nothing is corrected",
                    "class_share_order",
                    "notice",
                )
            )
    return notices


def _not_greater(low: Fraction, high: Fraction) -> bool:
    """``low <= high``, with values within the tolerance (1e-12, absolute and relative) taken as tied: the saved
    weights are the decimal text of floats, so a tie of the construction's exact targets may be broken by a rounding
    in either direction, and a tie counts as an overlap."""
    return low <= high or _tied(low, high)


def _tied(a: Fraction, b: Fraction) -> bool:
    """Whether `a` and `b` are within the tolerance (1e-12, absolute and relative) of each other."""
    return abs(a - b) <= max(_SUM_TOLERANCE * max(abs(a), abs(b)), _SUM_TOLERANCE)


def _ranking(lines: Sequence[SkuSummary], shares: Mapping[str, Fraction]) -> tuple[tuple[str, str | None, float], ...]:
    """The ranking: the SKUs (`lines` in master order) by decreasing exact expected share, ties in master order. A
    share within the tolerance of the one ranked before it is tied with it, so that a tie of the construction's
    targets, which the saved decimal text of floats may break by a rounding, is not ordered by that rounding: each run
    of tied shares keeps master order."""
    order = {line.sku: i for i, line in enumerate(lines)}
    exact_of = {line.sku: shares.get(line.sku, Fraction(0)) for line in lines}
    ranked = sorted(lines, key=lambda line: (-exact_of[line.sku], order[line.sku]))
    groups: list[list[SkuSummary]] = []
    for line in ranked:
        if groups and _tied(exact_of[groups[-1][-1].sku], exact_of[line.sku]):
            groups[-1].append(line)
        else:
            groups.append([line])
    return tuple(
        (line.sku, line.sku_class, line.share)
        for group in groups
        for line in sorted(group, key=lambda line: order[line.sku])
    )


def _deviations(
    record: ConstructionRecord, skus: Sequence[str], shares: Mapping[str, Fraction]
) -> tuple[tuple[ShareDeviation, ...], tuple[Problem, ...]]:
    """Each SKU's and class's deviation from its initial target, and a warning for every SKU whose target was
    positive and whose expected share is now 0. Nothing is rebalanced."""
    deviations: list[ShareDeviation] = []
    warnings: list[Problem] = []
    for i, sku in enumerate(skus):
        target = exact(record.targets[sku]) if sku in record.targets else Fraction(0)
        current = shares.get(sku, Fraction(0))
        lost = target > 0 and current == 0
        deviations.append(ShareDeviation(sku, target, current, current - target, lost))
        if lost:
            warnings.append(
                Problem(
                    f"demand.skus.{i}",
                    repr(sku),
                    f"the SKU {sku!r} had the initial target share {decimal_text(target)} and the edited profiles give "
                    "it an expected share of 0; nothing is rebalanced",
                    "lost_share",
                    "warning",
                )
            )
    present = set(record.classes.values())
    for c in [c for c in _CLASSES if c in present] + sorted(present - set(_CLASSES)):
        members = [sku for sku, of in record.classes.items() if of == c]
        target = _total([exact(record.targets[sku]) for sku in members])
        current = _total([shares.get(sku, Fraction(0)) for sku in members])
        deviations.append(ShareDeviation(f"class:{c}", target, current, current - target, target > 0 and current == 0))
    return tuple(deviations), tuple(warnings)


def _custom_report(composition: CustomComposer) -> DemandReport:
    """A composer declares no theoretical probabilities, so the report holds no expected values."""
    notice = Problem(
        _BASE,
        repr(_name(composition)),
        f"the custom composer {_name(composition)} declares no theoretical probabilities: the report gives no expected "
        "values, and only the observed absence of a SKU is reported; nothing is inferred about its probability",
        "absent_sku",
        "notice",
    )
    empty = Summary((), math.nan, {}, None, (notice,))
    return DemandReport(empty, (), (notice,), (), (), None, None)


def prepare_demand(config: PlantConfig, *, composer: Composer | None = None) -> PreparedDemand:
    """Prepare the demand of a configuration for the built-in generator, and report it.

    Call it once, before the runs: nothing is constructed or calibrated when a plant is built, and replications use
    the saved profiles.

    For a composition by profiles it works in three steps. In automatic mode without saved profiles, the profiles
    are constructed (:func:`~simulatte.intralogistics.plant.construction.construct_profiles`); saved ones are used as
    they are, after the checks of manual profiles and a comparison with their construction record. Then the
    calibration: in simplified mode each profile's ``alpha`` is computed so that the expected share of mono-SKU
    orders is ``mono_sku_percentage``; in advanced mode every profile must give one. Then the report. Nothing is
    rebalanced.

    For a custom composition the configuration is returned unchanged, with a report that has no expected values and
    a notice.

    Args:
        config: The configuration; its counts and ``k`` may be absent.
        composer: The composer of a custom composition; None for a composition by profiles.

    Returns:
        The configuration to build and run, and the demand report. The configuration holds the computed values with
        origin ``computed``: the profiles and the construction record when they were constructed here, else only the
        computed ``alpha`` of each profile, and the calibration record.

    Raises:
        ConfigError: The composition, the SKUs or ``Q`` have validation errors; saved profiles lack their
            construction record, or were constructed under other parameters than the current ones (remove
            ``profiles``, ``construction`` and ``calibration`` and prepare again); a profile lacks its ``alpha`` in
            advanced mode; the calibration's target is unreachable or its search does not converge; or the composer
            is not the record's.
    """
    errors = [
        problem
        for problem in validate(config, complete=False)
        if problem.severity == "error" and problem.path.startswith(_PREPARED_PATHS)
    ]
    if errors:
        raise ConfigError(errors)
    c = config.with_defaults()
    composition = c.demand.composition
    if not isinstance(composition, Profiles):
        problems = _problems(config, composer)
        if problems:
            raise ConfigError(problems)
        assert isinstance(composition, CustomComposer)
        return PreparedDemand(config, _custom_report(composition))
    if composer is not None:
        raise ConfigError([problem for problem in _problems(config, composer) if problem.rule == "custom_composer"])
    records = c.demand.skus
    Q = c.demand.Q
    assert records is not None and Q is not None
    record: ConstructionRecord | None = None
    constructed = False
    if composition.profile_mode == "automatic":
        if composition.profiles is not None and composition.construction is None:
            raise ConfigError(
                [
                    _problem(
                        f"{_BASE}.construction",
                        "missing",
                        "automatic mode needs the saved profiles with their construction record; the profiles "
                        "are saved and the record is not, so nothing is constructed again and nothing is discarded",
                        "stale_construction",
                    )
                ]
            )
        if composition.profiles is None:
            construction = construct_profiles(config)
            specs, record, constructed = construction.profiles, construction.record, True
        else:
            specs, record = composition.profiles, composition.construction
            assert record is not None
            checker = _Validator(c, True)
            checker.manual_profiles(
                specs, {r.id for r in records}, advanced=composition.concentration_mode == "advanced"
            )
            stale = _construction_problems(composition, specs, record, [r.id for r in records])
            if checker.problems or stale:
                raise ConfigError([*checker.problems, *stale])
    else:
        assert composition.profiles is not None
        specs = composition.profiles
    if composition.concentration_mode == "advanced":
        absent = [
            _problem(
                f"{_BASE}.profiles.{i}.alpha",
                "missing",
                f"advanced mode needs the concentration alpha of every profile, and {spec.id!r} has none; the "
                "constructed profiles are construct_profiles(config).profiles, to be saved with their alpha and the "
                "record as construction",
                "missing_alpha",
            )
            for i, spec in enumerate(specs)
            if spec.alpha is None
        ]
        if absent:
            raise ConfigError(absent)
    calibration = calibrate(specs, Q, composition)
    prepared = calibrated_specs(specs, calibration)
    classes = None if record is None else dict(record.classes)
    profiles = tuple(Profile.from_spec(spec, z) for z, spec in enumerate(prepared, start=1))
    expected = expected_summary(profiles, Q, records, classes)
    shares = exact_shares(prepared)
    ranking = _ranking(expected.skus, shares)
    deviations: tuple[ShareDeviation, ...] = ()
    warnings: tuple[Problem, ...] = ()
    if record is not None:
        deviations, warnings = _deviations(record, [r.id for r in records], shares)
    report = DemandReport(
        expected=expected,
        ranking=ranking,
        notices=(*_overlaps(expected.skus, shares), *expected.notices),
        warnings=warnings,
        deviations=deviations,
        construction=record,
        calibration=calibration,
    )
    result = config
    if constructed:
        result = result.replace(f"{_BASE}.profiles", prepared, origin="computed")
        result = result.replace(f"{_BASE}.construction", record, origin="computed")
    elif composition.concentration_mode == "simplified":
        for i, spec in enumerate(prepared):
            result = result.replace(f"{_BASE}.profiles.{i}.alpha", spec.alpha, origin="computed")
    result = result.replace(f"{_BASE}.calibration", calibration, origin="computed")
    return PreparedDemand(result, report)


def demand_shares(config: PlantConfig, *, composer: Composer | None = None) -> dict[str, Fraction] | None:
    """The pallet share of each SKU, as the sizer needs them.

    Args:
        config: The configuration, prepared when its composition is by profiles.
        composer: The composer of a custom composition.

    Returns:
        The exact shares of the saved profiles
        (:func:`~simulatte.intralogistics.plant.profiles.exact_shares`), or for a custom composition the composer's
        declared ``pallet_shares`` normalised exactly; None when there are none (profiles not saved, no composer,
        or a composer that declares none). Pass it to ``DemandSummary.from_config(config, pallet_shares=...)``.

    Raises:
        ValueError: The composer's declared shares do not have a positive sum.
    """
    composition = config.demand.composition
    if isinstance(composition, Profiles):
        return None if composition.profiles is None else exact_shares(composition.profiles)
    if not isinstance(composition, CustomComposer) or composer is None:
        return None
    declared = getattr(composer, "pallet_shares", None)
    if declared is None:
        return None
    values = {sku: exact(text) for sku, text in declared.items()}
    total = _total(list(values.values()))
    if total <= 0:
        raise ValueError(
            f"demand_shares: the composer's pallet shares must have a positive sum, got {dict(declared)!r}"
        )
    return {sku: value / total for sku, value in values.items()}
