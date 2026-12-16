"""Automatic construction of demand profiles from three SKU classes.

:func:`class_counts` splits the SKUs into the classes A, B and C and :func:`target_shares` gives each SKU its
initial target share, both in exact fractions. :func:`construct_profiles` checks what it can before any
draw, then draws the supports and the weights from one
stream, ``random.Random(derive_seed(profile_seed, "demand.profiles"))``, kept across attempts. It returns the profiles
with their record, the ranking of the SKUs by target share and its notices. This is the only module of the plant package
that constructs a ``random.Random``; every sum of floats here is ``math.fsum``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Any

from simulatte.intralogistics.plant.config import ConstructionRecord, PlantConfig, Profiles, ProfileSpec, SkuRecord
from simulatte.intralogistics.plant.exact import Exact, decimal_text, exact, floor
from simulatte.intralogistics.plant.profiles import Profile, _exact_total, expected_summary
from simulatte.intralogistics.plant.validation import ConfigError, Problem
from simulatte.rng import derive_seed

__all__ = ["Construction", "class_counts", "construct_profiles", "target_shares"]

_CLASSES = ("A", "B", "C")
_PAIRS = (("A", "B"), ("B", "C"), ("A", "C"))
_BASE = "demand.composition"
_STREAM = "demand.profiles"
_SUM_TOLERANCE = 1e-12
"""The absolute and the relative tolerance of a sum that must be 1."""
_REQUIRED = (
    "profile_count",
    "code_shares",
    "pallet_shares",
    "profiles_per_sku_min",
    "profiles_per_sku_max",
    "class_share_ratio",
    "profile_seed",
    "max_profile_attempts",
    "share_split_concentration",
)


def _ordered(keys: Mapping[str, Any]) -> list[str]:
    """The classes of ``keys`` in the order A, B, C."""
    return [c for c in _CLASSES if c in keys]


def class_counts(sku_count: int, code_shares: Mapping[str, Exact]) -> dict[str, int]:
    """Split a number of SKUs into the classes A, B and C by their code shares.

    ``sku_count x code_share`` per class is rounded down; the SKUs left go one each to the classes in decreasing
    order of the dropped fraction, ties in the order A, B, C. Exact fractions throughout: 7 SKUs with code shares
    0.2, 0.3 and 0.5 give A 1, B 2 and C 4.

    Args:
        sku_count: The number of SKUs.
        code_shares: The share of the SKU codes in each class, by ``"A"``, ``"B"`` and ``"C"``.

    Returns:
        The number of SKUs in each class.

    Raises:
        ValueError: The SKUs left are fewer than 0 or more than the classes (code shares that do not sum to 1).
    """
    classes = _ordered(code_shares)
    products = {c: sku_count * exact(code_shares[c]) for c in classes}
    counts = {c: floor(products[c]) for c in classes}
    placed = 0
    for c in classes:
        placed += counts[c]
    left = sku_count - placed
    if not 0 <= left <= len(classes):
        raise ValueError(
            f"class_counts: {sku_count} SKUs with the code shares {_shares_text(code_shares)} leave {left} SKUs after "
            f"rounding down, which cannot go one each to {len(classes)} classes; the code shares must sum to 1"
        )
    by_fraction = sorted(classes, key=lambda c: (-(products[c] - counts[c]), classes.index(c)))
    for c in by_fraction[:left]:
        counts[c] += 1
    return counts


def _classes(skus: Sequence[str], counts: Mapping[str, int]) -> dict[str, str]:
    """The class of each SKU: in master order, the first ``n_A`` SKUs are class A, the next ``n_B`` class B, the rest
    class C."""
    result: dict[str, str] = {}
    position = 0
    for c in _ordered(counts):
        for sku in skus[position : position + counts[c]]:
            result[sku] = c
        position += counts[c]
    return result


def target_shares(
    skus: Sequence[str], counts: Mapping[str, int], pallet_shares: Mapping[str, Exact], class_share_ratio: Exact
) -> dict[str, Fraction]:
    """Compute the initial target pallet share of every SKU, exactly.

    The SKUs are split into classes by master order; in a class of share ``S`` and ``n > 1`` SKUs ranked
    ``j = 1 ... n``, ``a_j = r - (r - 1) (j - 1) / (n - 1)`` with ``r = class_share_ratio`` and
    ``p_j = S a_j / sum(a)``; a single SKU gets ``S``. With a ratio of 1 the SKUs of a class share equally; with 2
    the first has twice the share of the last. The SKUs of a class of share 0 get 0 and are inactive.

    Args:
        skus: The SKU ids in master order.
        counts: The number of SKUs in each class, as :func:`class_counts` gives them.
        pallet_shares: The share of the pallets in each class.
        class_share_ratio: The ratio ``r``, at least 1.

    Returns:
        The target share of each SKU, in master order.

    Raises:
        ValueError: The counts do not add up to the number of SKUs.
    """
    held = 0
    for c in counts:
        held += counts[c]
    if held != len(skus):
        raise ValueError(f"target_shares: the class counts add up to {held}, but {len(skus)} SKUs are given")
    ratio = exact(class_share_ratio)
    classes = _classes(skus, counts)
    targets: dict[str, Fraction] = {}
    for c in _ordered(counts):
        members = [sku for sku in skus if classes[sku] == c]
        share = exact(pallet_shares[c])
        n = len(members)
        if n == 1:
            targets[members[0]] = share
            continue
        a = [ratio - (ratio - 1) * j / (n - 1) for j in range(n)]
        total = _exact_total(a)
        for sku, a_j in zip(members, a, strict=True):
            targets[sku] = share * a_j / total
    return {sku: targets[sku] for sku in skus}


@dataclass(frozen=True)
class Construction:
    """An automatic construction: the profiles ``P1`` ... ``PZ`` with their supports in master order,
    weights and probabilities as the decimal text of their floats and no concentration; the record of the
    construction, which the configuration saves; the ranking (every SKU with its class and target share, by decreasing
    share, ties in master order); and the notices, never errors: a class whose least share does not exceed the
    greatest share of the class after it, and a SKU without expected demand."""

    profiles: tuple[ProfileSpec, ...]
    record: ConstructionRecord
    ranking: tuple[tuple[str, str, Fraction], ...]
    notices: tuple[Problem, ...]


def _stream(seed: int) -> random.Random:
    """The stream of the construction: ``random.Random(derive_seed(profile_seed, "demand.profiles"))``."""
    return random.Random(derive_seed(seed, _STREAM))


def _text(value: Exact) -> str:
    return decimal_text(exact(value))


def _shares_text(shares: Mapping[str, Exact]) -> str:
    return ", ".join(f"{c} {_text(shares[c])}" for c in _ordered(shares))


def _counts_text(counts: Mapping[str, int]) -> str:
    return ", ".join(f"{c} {counts[c]}" for c in _ordered(counts))


def _settings(config: PlantConfig) -> tuple[list[SkuRecord], Profiles]:
    """The master data and the automatic settings of ``config`` with its defaults filled; ``ValueError`` when the
    composition is not by profiles in automatic mode or a parameter it needs is absent."""
    demand = config.with_defaults().demand
    composition = demand.composition
    if not isinstance(composition, Profiles) or composition.profile_mode != "automatic":
        raise ValueError("construct_profiles: needs composition by profiles in automatic mode")
    missing = [f"{_BASE}.{name}" for name in _REQUIRED if getattr(composition, name) is None]
    if demand.skus is None:
        missing.insert(0, "demand.skus")
    if missing:
        raise ValueError(f"construct_profiles: {', '.join(missing)} must be given")
    assert demand.skus is not None
    return list(demand.skus), composition


def _checks(
    records: Sequence[SkuRecord],
    settings: Profiles,
    shares: tuple[Mapping[str, Exact], Mapping[str, Exact]],
    counts: Mapping[str, int],
    classes: Mapping[str, str],
    active: Sequence[str],
) -> list[Problem]:
    """Every problem found before a draw: a class with a positive pallet share and no SKU, then a class given in
    the master data that differs from the one derived, then too few active SKUs for the profiles. ``shares`` are the
    code and the pallet shares."""
    code, pallet = shares
    problems: list[Problem] = []
    for c in _ordered(counts):
        if exact(pallet[c]) > 0 and counts[c] == 0:
            problems.append(
                Problem(
                    f"{_BASE}.code_shares.{c}",
                    _text(code[c]),
                    f"class {c} has code share {_text(code[c])} and pallet share {_text(pallet[c])} but no SKU: "
                    f"{len(records)} SKUs split by the code shares ({_shares_text(code)}) give the counts "
                    f"{_counts_text(counts)}, and a class with a positive pallet share needs at least one SKU; no SKU "
                    "is moved between classes and no share changed",
                    "empty_class",
                    "error",
                )
            )
    for i, record in enumerate(records):
        given, derived = record.sku_class, classes[record.id]
        if given is not None and given != derived:
            problems.append(
                Problem(
                    f"demand.skus.{i}.sku_class",
                    repr(given),
                    f"the SKU {record.id!r} is given class {given}, but the automatic construction makes it class "
                    f"{derived}: in master order the first SKUs are class A, the next class B and the rest class C, "
                    f"with the counts {_counts_text(counts)}; nothing is reassigned",
                    "class_mismatch",
                    "error",
                )
            )
    profile_count, most = settings.profile_count, settings.profiles_per_sku_max
    assert profile_count is not None and most is not None
    if not active:
        problems.append(
            Problem(
                f"{_BASE}.pallet_shares",
                _shares_text(pallet),
                f"no SKU is active: with the pallet shares {_shares_text(pallet)} and the counts "
                f"{_counts_text(counts)} every SKU has target share 0, and the construction needs at least one "
                "active SKU",
                "profile_supports",
                "error",
            )
        )
    elif len(active) * most < profile_count:
        problems.append(
            Problem(
                f"{_BASE}.profiles_per_sku_max",
                str(most),
                f"{len(active)} active SKUs x profiles_per_sku_max {most} = {len(active) * most} is less than "
                f"profile_count {profile_count}: some profile would hold no SKU in every attempt",
                "profile_supports",
                "error",
            )
        )
    return problems


def _supports(rng: random.Random, active: Sequence[str], settings: Profiles) -> tuple[dict[str, list[int]], int]:
    """Draw the supports: per attempt, for each active SKU in master order, its degree ``rng.randint(min, max)`` (no
    draw when
    ``min == max``) and its profiles ``rng.sample(range(1, Z + 1), degree)``; an attempt that leaves a profile empty
    is discarded. Returns each SKU's profiles in increasing index and the number of attempts made, the last one kept;
    ``ConfigError`` after ``max_profile_attempts`` discarded attempts."""
    count, lo, hi = settings.profile_count, settings.profiles_per_sku_min, settings.profiles_per_sku_max
    limit = settings.max_profile_attempts
    assert count is not None and lo is not None and hi is not None and limit is not None
    empty: list[int] = []
    for attempt in range(1, limit + 1):
        chosen: dict[str, list[int]] = {}
        for sku in active:
            degree = lo if lo == hi else rng.randint(lo, hi)
            chosen[sku] = sorted(rng.sample(range(1, count + 1), degree))
        held = {z for profiles in chosen.values() for z in profiles}
        empty = [z for z in range(1, count + 1) if z not in held]
        if not empty:
            return chosen, attempt
    raise ConfigError(
        [
            Problem(
                f"{_BASE}.max_profile_attempts",
                str(limit),
                f"{limit} attempt{'' if limit == 1 else 's'} made (max_profile_attempts), and each left a profile "
                f"without SKUs (the last: {', '.join(f'P{z}' for z in empty)}), with profile_seed "
                f"{settings.profile_seed}; this is not a proof that no construction exists",
                "profile_supports",
                "error",
            )
        ]
    )


def _fail(path: str, value: str, constraint: str) -> ConfigError:
    """The one problem of a failed check of the weights."""
    return ConfigError([Problem(path, value, constraint, "profile_weights", "error")])


def _positive(value: float, what: str, skus: str, z: int, settings: Profiles) -> float:
    """``value`` if it is positive and finite; else the construction fails naming the SKU and the profile."""
    if value > 0.0 and math.isfinite(value):
        return value
    concentration = settings.share_split_concentration
    assert concentration is not None
    raise _fail(
        f"{_BASE}.share_split_concentration",
        _text(concentration),
        f"a numerical zero: {what} for {skus} and the profile P{z} is {value!r}, not a positive finite "
        f"number (share_split_concentration {_text(concentration)}, profile_seed {settings.profile_seed}); "
        "the construction fails rather than deactivate a SKU",
    )


def _sums_to_one(values: Sequence[float], what: str, path: str, shown: str) -> None:
    """Check that the ``fsum`` of ``values`` is 1 within an absolute and a relative tolerance of 1e-12 each; else
    the construction fails naming what does not sum to 1 and its sum."""
    total = math.fsum(values)
    if math.isclose(total, 1.0, rel_tol=_SUM_TOLERANCE, abs_tol=_SUM_TOLERANCE):
        return
    raise _fail(path, shown, f"{what} sum to {total!r}, not to 1 within the tolerance 1e-12; nothing is rebalanced")


def _weights(
    rng: random.Random,
    active: Sequence[str],
    supports: Mapping[str, list[int]],
    targets: Mapping[str, Fraction],
    settings: Profiles,
    pallet: Mapping[str, Exact],
) -> tuple[ProfileSpec, ...]:
    """Draw the weights: each active SKU's float target ``p_i`` split over its profiles in increasing index by
    ``rng.gammavariate(share_split_concentration, 1.0)`` draws normalised with ``math.fsum`` (no draw for one
    profile); ``J_zi = p_i x a_zi``, ``w_z = fsum`` of the profile's ``J_zi`` in master order and
    ``p_zi = J_zi / w_z``. Each profile's weights and the probabilities must sum to 1 within a tolerance of 1e-12 (with
    pallet shares that sum to 1 they do). Saved as the decimal text of the floats, supports in master order, no
    alpha."""
    count, concentration = settings.profile_count, settings.share_split_concentration
    assert count is not None and concentration is not None
    J: dict[int, list[tuple[str, float]]] = {z: [] for z in range(1, count + 1)}
    for sku in active:
        profiles = supports[sku]
        p = float(targets[sku])
        if len(profiles) == 1:
            split = [1.0]
        else:
            draws = [
                _positive(
                    rng.gammavariate(float(concentration), 1.0), "the share split draw", f"the SKU {sku!r}", z, settings
                )
                for z in profiles
            ]
            total = math.fsum(draws)
            split = [x / total for x in draws]
        for z, a in zip(profiles, split, strict=True):
            J[z].append((sku, _positive(p * a, "J_zi", f"the SKU {sku!r}", z, settings)))
    specs: list[ProfileSpec] = []
    for z in range(1, count + 1):
        members = J[z]
        named = "the SKUs " + ", ".join(repr(sku) for sku, _ in members)
        w = _positive(math.fsum(j for _, j in members), "the probability w_z", named, z, settings)
        weights = [j / w for _, j in members]
        _sums_to_one(
            weights,
            f"the weights of the profile P{z} ({named})",
            f"{_BASE}.share_split_concentration",
            _text(concentration),
        )
        specs.append(
            ProfileSpec(
                f"P{z}",
                tuple(sku for sku, _ in members),
                tuple(Decimal(repr(x)) for x in weights),
                Decimal(repr(w)),
            )
        )
    _sums_to_one(
        [float(spec.probability) for spec in specs],
        "the probabilities w_z of the profiles, which are the active SKUs' target shares,",
        f"{_BASE}.pallet_shares",
        _shares_text(pallet),
    )
    return tuple(specs)


def _overlaps(ranking: Sequence[tuple[str, str, Fraction]], pallet: Mapping[str, Exact]) -> list[Problem]:
    """The class-overlap notices: for each pair A-B, B-C and A-C of non-empty classes, a notice when the minimum target
    share of the
    preceding class is not greater than the maximum of the following one, ties included."""
    members: dict[str, list[tuple[str, Fraction]]] = {}
    for sku, c, share in ranking:
        members.setdefault(c, []).append((sku, share))
    notices: list[Problem] = []
    for first, second in _PAIRS:
        if first not in members or second not in members:
            continue
        low = min(members[first], key=lambda item: item[1])
        high = max(members[second], key=lambda item: item[1])
        if low[1] <= high[1]:
            notices.append(
                Problem(
                    f"{_BASE}.pallet_shares",
                    _shares_text(pallet),
                    f"the minimum target share {decimal_text(low[1])} of class {first} (SKU {low[0]!r}) is not "
                    f"greater than the maximum target share {decimal_text(high[1])} of class {second} (SKU "
                    f"{high[0]!r}); classes are not reassigned from shares and nothing is corrected",
                    "class_share_order",
                    "notice",
                )
            )
    return notices


def construct_profiles(config: PlantConfig) -> Construction:
    """Construct the demand profiles of a configuration with automatic profiles.

    The SKUs are ``config.with_defaults().demand.skus`` in master order. They are split into the classes A, B and C
    (:func:`class_counts`), ranked within their class and given exact target shares (:func:`target_shares`). Then,
    from a stream seeded by ``profile_seed``, each active SKU draws the profiles it is in (between
    ``profiles_per_sku_min`` and ``profiles_per_sku_max`` of them; an attempt that leaves a profile empty is
    discarded) and its target share is split over them. Replications use the saved profiles; nothing is constructed
    when a plant is built.

    In the record, ``ranks`` count from 1 within each class, ``degrees`` hold the active SKUs, ``attempts`` counts the
    attempts made with the one kept, and ``seed`` is ``profile_seed``.

    Args:
        config: A configuration that validates, with automatic profiles.

    Returns:
        The profiles, their record, the ranking and the notices.

    Raises:
        ConfigError: Before any draw, listing every problem: a class with a positive pallet share and no SKU, a
            class given in the master data that differs from the one its position gives it, no active SKU, or
            ``active x profiles_per_sku_max < profile_count``. After the draws, with one problem: no attempt of
            ``max_profile_attempts`` filled every profile, or a weight is not positive and finite.
        ValueError: The composition is not automatic profiles, or a parameter it needs is absent. A configuration
            that does not validate may also raise it.
    """
    records, settings = _settings(config)
    ratio, seed = settings.class_share_ratio, settings.profile_seed
    assert settings.code_shares is not None and settings.pallet_shares is not None
    assert ratio is not None and seed is not None
    code: dict[str, Exact] = dict(settings.code_shares)
    pallet: dict[str, Exact] = dict(settings.pallet_shares)
    skus = [record.id for record in records]
    counts = class_counts(len(skus), code)
    classes = _classes(skus, counts)
    targets = target_shares(skus, counts, pallet, ratio)
    active = [sku for sku in skus if targets[sku] > 0]
    problems = _checks(records, settings, (code, pallet), counts, classes, active)
    if problems:
        raise ConfigError(problems)

    rng = _stream(seed)
    supports, attempts = _supports(rng, active, settings)
    profiles = _weights(rng, active, supports, targets, settings, pallet)

    ranks: dict[str, int] = {}
    seen: dict[str, int] = {}
    for sku in skus:
        seen[classes[sku]] = seen.get(classes[sku], 0) + 1
        ranks[sku] = seen[classes[sku]]
    record = ConstructionRecord(
        classes=classes,
        ranks=ranks,
        targets={sku: decimal_text(targets[sku]) for sku in skus},
        requested_code_shares={c: _text(code[c]) for c in _ordered(code)},
        effective_code_shares={c: decimal_text(Fraction(counts[c], len(skus))) for c in _ordered(counts)},
        degrees={sku: len(supports[sku]) for sku in active},
        attempts=attempts,
        seed=seed,
    )
    order = {sku: i for i, sku in enumerate(skus)}
    ranking = tuple(
        (sku, classes[sku], targets[sku]) for sku in sorted(skus, key=lambda sku: (-targets[sku], order[sku]))
    )
    # The notices of SKUs without expected demand depend only on which SKUs are in an active profile, not on Q or the
    # concentrations.
    floats = [
        Profile(z, spec.id, spec.skus, tuple(float(w) for w in spec.weights), float(spec.probability), 1.0)
        for z, spec in enumerate(profiles, start=1)
    ]
    inactive = expected_summary(floats, 1, records, classes).notices
    return Construction(profiles, record, ranking, (*_overlaps(ranking, pallet), *inactive))
