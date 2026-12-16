"""Demand profiles, their composer, their summaries and the mono-SKU calibration.

A :class:`Profile` is a saved :class:`ProfileSpec` read in floats. :class:`ProfileComposer` draws an order's
composition from the stream it is given, with the methods ``random``, ``gammavariate`` and ``binomialvariate`` of
``random.Random`` and no other. :func:`expected_summary` and :func:`observed_summary` give the expected and the
observed summaries of a demand, with a notice for each SKU without demand; :func:`exact_shares` gives the sizer the
expected pallet shares in exact fractions. :func:`calibrate` computes the record of the mono-SKU calibration: the
base concentration of each profile and the common scale ``sigma`` found by bisection on ``log sigma``.
Every sum of floats here is ``math.fsum``.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Any

from simulatte.intralogistics.plant.config import _DEFAULTS, CalibrationRecord, Profiles, ProfileSpec, SkuRecord
from simulatte.intralogistics.plant.demand import Order
from simulatte.intralogistics.plant.exact import decimal_text, exact
from simulatte.intralogistics.plant.validation import ConfigError, Problem

__all__ = [
    "Profile",
    "ProfileComposer",
    "SkuSummary",
    "Summary",
    "bases",
    "calibrate",
    "calibrated_specs",
    "exact_shares",
    "expected_summary",
    "fingerprint",
    "mono_probability",
    "observed_summary",
]

_CLASSES = ("A", "B", "C")
_TARGET_PATH = "demand.composition.mono_sku_percentage"


# ---------------------------------------------------------------------------------------------------------------------
# Profiles


@dataclass(frozen=True)
class Profile:
    """A profile in floats: its index ``z`` from 1, its id, its ordered support, the normalised weights ``p``
    of its SKUs, its probability ``w`` and its concentration ``alpha``."""

    index: int
    id: str
    skus: tuple[str, ...]
    p: tuple[float, ...]
    w: float
    alpha: float

    @classmethod
    def from_spec(cls, spec: ProfileSpec, index: int) -> Profile:
        """Read ``spec`` as profile ``index``: ``p_zi = weight / fsum(weights)`` in floats, ``w`` its
        probability and ``alpha`` its concentration, which must be given (``ValueError`` otherwise)."""
        if spec.alpha is None:
            raise ValueError(f"Profile.from_spec: the profile {spec.id!r} has no concentration alpha")
        return _profile(spec, index, float(spec.alpha))


def _profile(spec: ProfileSpec, index: int, alpha: float) -> Profile:
    weights = tuple(float(w) for w in spec.weights)
    total = math.fsum(weights)
    return Profile(index, spec.id, tuple(spec.skus), tuple(w / total for w in weights), float(spec.probability), alpha)


# ---------------------------------------------------------------------------------------------------------------------
# The composer


class ProfileComposer:
    """Draws the composition of an order from the profiles.

    Per order, in this order: ``u = rng.random()``; z is the first profile with ``u < c_z``, where the prefix sums
    ``c_z = fsum(w_1 ... w_z)`` are computed once here, else the last profile with ``w_z > 0``. A profile of one SKU
    gives ``Q`` pallets of it with no further draw. Otherwise, for each SKU i of the support in order, with
    ``a_i = alpha_z * p_zi``: ``G_i = rng.gammavariate(a_i + 1.0, 1.0)``, ``U_i = 1.0 - rng.random()`` and
    ``g_i = log(G_i) + log(U_i) / a_i``; ``theta_i = exp(g_i - max g) / fsum(exp(g_j - max g))``, a Dirichlet draw
    kept in logarithms so that small concentrations do not underflow. Then, with ``n = Q`` and ``m = 1.0``, each SKU
    but the last, while ``n > 0``, gets ``x_i = rng.binomialvariate(n, min(1, max(0, theta_i / m)))`` (probability 0
    when ``m`` is not positive), ``n -= x_i`` and ``m -= theta_i``; the last SKU gets ``n``. Zero quantities are
    removed without reordering. A SKU whose ``a_i`` is 0.0 (a weight that underflows in floats, so that
    ``p_zi`` is 0 as in :func:`expected_summary`) is drawn as the others and gets ``theta_i = 0``."""

    def __init__(self, profiles: Sequence[Profile], Q: int) -> None:
        self._profiles = tuple(profiles)
        self._Q = Q
        weights = [profile.w for profile in self._profiles]
        self._cumulative = tuple(math.fsum(weights[: k + 1]) for k in range(len(weights)))
        active = [k for k, profile in enumerate(self._profiles) if profile.w > 0]
        if not active:
            raise ValueError("ProfileComposer: no active profile (a profile with w_z > 0)")
        self._last_active = active[-1]
        self._a = tuple(tuple(profile.alpha * p for p in profile.p) for profile in self._profiles)

    def compose(self, rng: random.Random) -> tuple[int, tuple[tuple[str, int], ...]]:
        """The profile index z and the composition ``((SKU, quantity), ...)`` of one order, in support order."""
        u = rng.random()
        k = next((k for k, c in enumerate(self._cumulative) if u < c), self._last_active)
        profile = self._profiles[k]
        Q = self._Q
        if len(profile.skus) == 1:
            return profile.index, ((profile.skus[0], Q),)
        g: list[float] = []
        for a in self._a[k]:
            G = rng.gammavariate(a + 1.0, 1.0)
            U = 1.0 - rng.random()
            g.append(math.log(G) + math.log(U) / a if a > 0.0 else -math.inf)
        top = max(g)
        e = [math.exp(x - top) for x in g]
        total = math.fsum(e)
        n, m = Q, 1.0
        quantities: list[int] = []
        for x in e[:-1]:
            if n == 0:
                quantities.append(0)
                continue
            theta = x / total
            p = min(1.0, max(0.0, theta / m)) if m > 0.0 else 0.0
            drawn = rng.binomialvariate(n, p)
            quantities.append(drawn)
            n -= drawn
            m -= theta
        quantities.append(n)
        return profile.index, tuple((sku, q) for sku, q in zip(profile.skus, quantities, strict=True) if q > 0)


# ---------------------------------------------------------------------------------------------------------------------
# Summaries


@dataclass(frozen=True)
class SkuSummary:
    """One SKU's line of a summary: its pallet share, its presence (the probability, or the observed frequency,
    that an order holds it), its mean quantity when present (None when undefined) and, for an observed summary,
    the number of orders that hold it (None for expected values)."""

    sku: str
    sku_class: str | None
    share: float
    presence: float
    mean_when_present: float | None
    count: int | None


@dataclass(frozen=True)
class Summary:
    """An expected or observed summary: one line per SKU in master order, the share of mono-SKU orders, the
    share of each class present (A, B and C in that order), the number of orders summarised (None for expected
    values) and the notices, one for each SKU without expected or observed demand."""

    skus: tuple[SkuSummary, ...]
    mono_share: float
    class_shares: Mapping[str, float]
    orders: int | None
    notices: tuple[Problem, ...]


def _ratio(x: float, alpha: float, Q: int) -> float:
    """``(x)_[Q] / (alpha)_[Q]``, a ratio of rising factorials: the product of ``(x + j) / (alpha + j)`` for ``j = 0 ...
    Q - 1`` in
    increasing ``j``."""
    r = 1.0
    for j in range(Q):
        r *= (x + j) / (alpha + j)
    return r


def _presence(profile: Profile, p: float, Q: int) -> float:
    """``P(presence s | z) = 1 - (alpha_z (1 - p_zs))_[Q] / (alpha_z)_[Q]``; ``p_zs = 0`` gives 0 and ``p_zs = 1`` gives
    1 exactly, without the product."""
    if p == 0.0:
        return 0.0
    if p == 1.0:
        return 1.0
    return 1.0 - _ratio(profile.alpha * (1.0 - p), profile.alpha, Q)


def _degenerate(profiles: Sequence[Profile], Q: int) -> bool:
    """Whether every order is mono-SKU: ``Q = 1``, or every active profile has one SKU."""
    return Q == 1 or all(len(profile.skus) == 1 for profile in profiles if profile.w > 0)


def mono_probability(profiles: Sequence[Profile], Q: int) -> float:
    """The expected share of mono-SKU orders, ``P(mono)``: ``fsum`` over z of ``w_z * P(mono | z)``, with ``P(mono |
    z)`` the ``fsum`` over its SKUs
    of ``(alpha_z p_zs)_[Q] / (alpha_z)_[Q]``. With ``Q = 1`` or every active profile of one SKU it is 1.0 exactly,
    even when the probabilities sum to 1 only within the tolerance of 1e-12."""
    if _degenerate(profiles, Q):
        return 1.0
    return math.fsum(profile.w * _mono_given(profile, Q) for profile in profiles)


def _mono_given(profile: Profile, Q: int) -> float:
    if len(profile.skus) == 1:
        return 1.0
    return math.fsum(_ratio(profile.alpha * p, profile.alpha, Q) for p in profile.p)


def _class_of(record: SkuRecord, classes: Mapping[str, str] | None) -> str | None:
    if classes is not None and record.id in classes:
        return classes[record.id]
    return record.sku_class


def _class_shares(lines: Sequence[SkuSummary]) -> dict[str, float]:
    """A class's share is the ``fsum`` of its SKUs' shares; A, B and C first, in that order, then any other
    class in the order of first appearance."""
    present: list[str] = []
    for line in lines:
        if line.sku_class is not None and line.sku_class not in present:
            present.append(line.sku_class)
    ordered = [c for c in _CLASSES if c in present] + [c for c in present if c not in _CLASSES]
    return {c: math.fsum(line.share for line in lines if line.sku_class == c) for c in ordered}


def expected_summary(
    profiles: Sequence[Profile], Q: int, skus: Sequence[SkuRecord], classes: Mapping[str, str] | None = None
) -> Summary:
    """The expected summary of the profile composer: per SKU of ``skus``, in master order, its pallet
    share ``fsum(w_z p_zs)``, its presence ``fsum(w_z P(presence s | z))`` and its mean quantity when present
    ``Q x share / presence``; the mono-SKU share of :func:`mono_probability` and the class shares. A SKU's class is
    ``classes[id]`` when given, else the record's. A SKU in no active profile keeps its line, with share and presence
    0, mean None and a notice; a profile SKU outside ``skus`` raises ``ValueError``."""
    known = {record.id for record in skus}
    shares: dict[str, list[float]] = {record.id: [] for record in skus}
    presences: dict[str, list[float]] = {record.id: [] for record in skus}
    active: set[str] = set()
    for profile in profiles:
        for sku, p in zip(profile.skus, profile.p, strict=True):
            if sku not in known:
                raise ValueError(
                    f"expected_summary: the profile {profile.id!r} holds the SKU {sku!r}, which is not in skus"
                )
            shares[sku].append(profile.w * p)
            presences[sku].append(profile.w * _presence(profile, p, Q))
            if profile.w > 0:
                active.add(sku)
    lines: list[SkuSummary] = []
    notices: list[Problem] = []
    for i, record in enumerate(skus):
        share = math.fsum(shares[record.id])
        presence = math.fsum(presences[record.id])
        mean = Q * share / presence if presence > 0 else None
        lines.append(SkuSummary(record.id, _class_of(record, classes), share, presence, mean, None))
        if record.id not in active:
            notices.append(
                Problem(
                    f"demand.skus.{i}",
                    repr(record.id),
                    f"the SKU {record.id!r} is in no active profile: its expected share and presence are 0 and its "
                    "mean quantity when present is undefined; it stays in the master data and its class",
                    "absent_sku",
                    "notice",
                )
            )
    return Summary(tuple(lines), mono_probability(profiles, Q), _class_shares(lines), None, tuple(notices))


def observed_summary(
    orders: Iterable[Order], skus: Sequence[SkuRecord], classes: Mapping[str, str] | None = None
) -> Summary:
    """The observed summary of ``orders``: per SKU of ``skus``, in master order, its share of the
    pallets, the frequency of the orders that hold it, its mean quantity in those orders (None when none does) and
    their count; the share of mono-SKU orders (orders whose pallets are all of one SKU) and the class shares. A SKU
    that no order holds gets a notice. With no orders every share and frequency is 0. An order naming a SKU
    outside ``skus`` raises ``ValueError``."""
    pallets = {record.id: 0 for record in skus}
    counts = {record.id: 0 for record in skus}
    n_orders = mono = total = 0
    for order in orders:
        n_orders += 1
        held: set[str] = set()
        for sku, quantity in order.composition:
            if sku not in pallets:
                raise ValueError(f"observed_summary: {order.id} holds the SKU {sku!r}, which is not in skus")
            if quantity > 0:
                pallets[sku] += quantity
                total += quantity
                held.add(sku)
        for sku in held:
            counts[sku] += 1
        if len(held) == 1:
            mono += 1
    lines: list[SkuSummary] = []
    notices: list[Problem] = []
    for i, record in enumerate(skus):
        quantity, count = pallets[record.id], counts[record.id]
        lines.append(
            SkuSummary(
                record.id,
                _class_of(record, classes),
                quantity / total if total else 0.0,
                count / n_orders if n_orders else 0.0,
                quantity / count if count else None,
                count,
            )
        )
        if count == 0:
            notices.append(
                Problem(
                    f"demand.skus.{i}",
                    repr(record.id),
                    f"the SKU {record.id!r} is in none of the {n_orders} orders summarised: its observed count and "
                    "frequency are 0 and its observed mean quantity when present is undefined",
                    "absent_sku",
                    "notice",
                )
            )
    mono_share = mono / n_orders if n_orders else 0.0
    return Summary(tuple(lines), mono_share, _class_shares(lines), n_orders, tuple(notices))


def _exact_total(values: Iterable[Fraction]) -> Fraction:
    total = Fraction(0)
    for value in values:
        total += value
    return total


def exact_shares(specs: Sequence[ProfileSpec]) -> dict[str, Fraction]:
    """The expected pallet share of each SKU, ``sum over z of w_z x p_zs``, in exact fractions, from the decimal text of
    the saved profiles: each
    profile's weights and the probabilities are normalised as ``Fraction``s and ``w_z x p_zs`` summed exactly, so the
    shares sum to 1 exactly. Keys in the order of first appearance in the profiles."""
    probabilities = [exact(spec.probability) for spec in specs]
    total_probability = _exact_total(probabilities)
    if total_probability <= 0:
        raise ValueError("exact_shares: the probabilities of the profiles must have a positive sum")
    shares: dict[str, Fraction] = {}
    for spec, probability in zip(specs, probabilities, strict=True):
        weights = [exact(w) for w in spec.weights]
        total_weight = _exact_total(weights)
        for sku, weight in zip(spec.skus, weights, strict=True):
            shares[sku] = shares.get(sku, Fraction(0)) + probability / total_probability * weight / total_weight
    return shares


# ---------------------------------------------------------------------------------------------------------------------
# Calibration


def bases(
    profiles: Sequence[Profile] | Sequence[ProfileSpec],
    shares: Mapping[str, float | Fraction],
    *,
    base_alpha_min: float,
    base_alpha_max: float,
) -> tuple[float, ...]:
    """The base concentration of each profile, in profile order: the profiles are ranked by popularity ``sum_i p_zi x
    shares[i]``,
    descending, ties by index; rank r gets ``base_alpha_min x (base_alpha_max / base_alpha_min)^((r - 1) / (Z - 1))``,
    and a single profile ``base_alpha_min``. No random factor.

    Given ``ProfileSpec``s (index = position from 1), the popularity is exact: weights normalised as ``Fraction``s of
    their decimal text and the shares read exactly (the ``Fraction``s of :func:`exact_shares`), so that a tie is a tie
    of the exact values and float rounding never decides it; :func:`calibrate` ranks so. Given ``Profile``s, it is the
    ``fsum`` of the float products."""
    count = len(profiles)
    keys: list[tuple[float | Fraction, int]] = []
    for position, profile in enumerate(profiles, start=1):
        if isinstance(profile, ProfileSpec):
            weights = [exact(w) for w in profile.weights]
            total = _exact_total(weights)
            popularity: float | Fraction = _exact_total(
                w / total * exact(shares[sku]) for sku, w in zip(profile.skus, weights, strict=True)
            )
            keys.append((-popularity, position))
        else:
            popularity = math.fsum(p * float(shares[sku]) for sku, p in zip(profile.skus, profile.p, strict=True))
            keys.append((-popularity, profile.index))
    ranked = sorted(range(count), key=lambda k: keys[k])
    result = [0.0] * count
    for r, k in enumerate(ranked, start=1):
        if count == 1:
            result[k] = base_alpha_min
        else:
            result[k] = base_alpha_min * (base_alpha_max / base_alpha_min) ** ((r - 1) / (count - 1))
    return tuple(result)


_SEARCH = (
    "base_alpha_min",
    "base_alpha_max",
    "scale_alpha_min",
    "scale_alpha_max",
    "max_iterations_alpha",
    "mono_tolerance",
)
"""The parameters a simplified-mode calibration depends on besides the profiles, ``Q`` and its target."""


def fingerprint(specs: Sequence[ProfileSpec], Q: int, settings: Profiles | None = None) -> str:
    """``"sha256:"`` and the hex digest of ``Q`` and each profile's SKUs, weights and probability, the numbers as
    exact decimal text so that equal values give equal fingerprints. Given `settings` in simplified mode, it also
    covers the parameters of the bases and of the search (``base_alpha_min``, ``base_alpha_max``,
    ``scale_alpha_min``, ``scale_alpha_max``, ``max_iterations_alpha``, ``mono_tolerance``), each as the exact
    decimal text of its value or, when absent, of its default; in advanced mode, or without `settings`, none. A
    calibration is stale when the fingerprint of the current profiles and parameters differs from its record's;
    the concentrations and the target are not part of it (the target is checked apart)."""
    payload: dict[str, Any] = {
        "Q": Q,
        "profiles": [
            {
                "skus": list(spec.skus),
                "weights": [decimal_text(exact(w)) for w in spec.weights],
                "probability": decimal_text(exact(spec.probability)),
            }
            for spec in specs
        ],
    }
    if settings is not None and settings.concentration_mode == "simplified":
        payload["parameters"] = {name: decimal_text(exact(_setting(settings, name))) for name in _SEARCH}
    text = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()


def _dec(x: float) -> Decimal:
    """A computed float as the decimal text of its ``repr``."""
    return Decimal(repr(x))


def _show(x: float) -> str:
    return format(x, ".10g")


def _show_decimal(d: Decimal) -> str:
    return format(d, "f")


def _setting(settings: Profiles, name: str) -> Any:
    """A technical parameter of ``settings``, or its default when it is None."""
    value = getattr(settings, name)
    if value is None:
        return dict(_DEFAULTS)[f"demand.composition.{name}"]
    return value


def calibrated_specs(specs: Sequence[ProfileSpec], record: CalibrationRecord) -> tuple[ProfileSpec, ...]:
    """``specs`` with the concentrations of ``record``: in simplified mode ``alpha_z = sigma x b_z`` as the decimal
    text of the float product's ``repr``, or ``alpha_z = b_z`` where no scale was calibrated; in advanced
    mode the given concentrations, unchanged."""
    if record.mode == "advanced":
        return tuple(specs)
    if len(record.bases) != len(specs):
        raise ValueError(f"calibrated_specs: {len(specs)} profiles and {len(record.bases)} bases in the record")
    if record.sigma is None:
        return tuple(dataclasses.replace(spec, alpha=b) for spec, b in zip(specs, record.bases, strict=True))
    sigma = float(record.sigma)
    return tuple(
        dataclasses.replace(spec, alpha=_dec(sigma * float(b))) for spec, b in zip(specs, record.bases, strict=True)
    )


def calibrate(specs: Sequence[ProfileSpec], Q: int, settings: Profiles) -> CalibrationRecord:
    """Calibrate the concentrations of the profiles to a share of mono-SKU orders, and return the record.

    Advanced mode: every profile has its ``alpha``; the record holds the expected mono-SKU share and no search
    (no target, bases, scale or error). Simplified mode: the target is ``mono_sku_percentage / 100``; the bases
    rank the profiles by their exact popularity, from the exact pallet shares of :func:`exact_shares`. With ``Q = 1`` or
    every
    active profile of one SKU, ``P(mono)`` is 1 exactly and only a percentage of 100 is admitted, with
    ``alpha_z = b_z`` and no scale. Otherwise ``P(mono)`` at ``scale_alpha_min`` and
    ``scale_alpha_max`` is computed first, and an end within ``mono_tolerance`` of the target is accepted, the lower
    end first; the target is unreachable when the lower end's value is below it or the upper end's above it; else the
    bisection on ``log sigma`` (midpoint ``exp((log lo + log hi) / 2)``; a value above the target moves the lower
    bound up) runs for at most ``max_iterations_alpha`` steps and accepts the first ``sigma`` within
    ``mono_tolerance``.

    An unreachable target or a search that does not converge raises ``ConfigError`` with one problem naming the target,
    the theoretical interval, the values at the ends of the search interval and the
    reason; nothing is changed. Where no search runs, the record's interval is the configured one, its ends the
    values at the two ends where they were computed, else the expected share twice, and its iterations empty."""
    mode = settings.concentration_mode
    if mode not in ("simplified", "advanced"):
        raise ValueError(f"calibrate: concentration_mode must be 'simplified' or 'advanced', got {mode!r}")
    interval: tuple[Decimal, Decimal] = (_setting(settings, "scale_alpha_min"), _setting(settings, "scale_alpha_max"))
    stamp = fingerprint(specs, Q, settings)
    if mode == "advanced":
        profiles = tuple(Profile.from_spec(spec, z) for z, spec in enumerate(specs, start=1))
        mono = _dec(mono_probability(profiles, Q))
        return CalibrationRecord("advanced", None, (), interval, (mono, mono), (), None, None, mono, stamp)

    percentage = settings.mono_sku_percentage
    if percentage is None:
        raise ValueError("calibrate: simplified mode needs mono_sku_percentage")
    target_exact = exact(percentage) / 100
    target = float(target_exact)
    target_text = decimal_text(target_exact)
    target_dec = Decimal(target_text)
    tolerance = float(_setting(settings, "mono_tolerance"))
    profiles = tuple(_profile(spec, z, 1.0) for z, spec in enumerate(specs, start=1))
    b = bases(
        specs,
        exact_shares(specs),
        base_alpha_min=float(_setting(settings, "base_alpha_min")),
        base_alpha_max=float(_setting(settings, "base_alpha_max")),
    )
    bases_dec = tuple(_dec(x) for x in b)
    shown = _show_decimal(Decimal(percentage))

    def record(
        sigma: float | None, mono: float, ends: tuple[float, float], steps: Sequence[tuple[float, float]]
    ) -> CalibrationRecord:
        return CalibrationRecord(
            "simplified",
            target_dec,
            bases_dec,
            interval,
            (_dec(ends[0]), _dec(ends[1])),
            tuple((_dec(s), _dec(m)) for s, m in steps),
            None if sigma is None else _dec(sigma),
            _dec(abs(mono - target)),
            _dec(mono),
            stamp,
        )

    if _degenerate(profiles, Q):
        if exact(percentage) != 100:
            reason = (
                f"with Q = {Q}" if Q == 1 else "with every active profile of one SKU"
            ) + ", every order is mono-SKU"
            raise ConfigError(
                [
                    Problem(
                        _TARGET_PATH,
                        shown,
                        f"the target {target_text} is not reachable: {reason}, so P(mono) is 1 exactly and its "
                        "theoretical interval is [1, 1]; only a mono_sku_percentage of 100 is admitted",
                        "mono_target_degenerate",
                        "error",
                    )
                ]
            )
        return record(None, 1.0, (1.0, 1.0), ())

    def mono_at(sigma: float) -> float:
        return mono_probability(
            [dataclasses.replace(p, alpha=sigma * bz) for p, bz in zip(profiles, b, strict=True)], Q
        )

    lo, hi = float(interval[0]), float(interval[1])
    end_lo, end_hi = mono_at(lo), mono_at(hi)
    ends = (end_lo, end_hi)
    if abs(end_lo - target) <= tolerance:
        return record(lo, end_lo, ends, ())
    if abs(end_hi - target) <= tolerance:
        return record(hi, end_hi, ends, ())
    limit = math.fsum(profile.w * math.fsum(p**Q for p in profile.p) for profile in profiles)
    context = (
        f"the target is {target_text}; P(mono) lies in the theoretical interval ({_show(limit)}, 1); over the search "
        f"interval [{_show_decimal(interval[0])}, {_show_decimal(interval[1])}] of sigma (scale_alpha_min, "
        f"scale_alpha_max) it is {_show(end_lo)} at the lower end and {_show(end_hi)} at the upper end"
    )
    if end_lo < target or end_hi > target:
        where = (
            "above the value at the lower end" if end_lo < target else "below the value at the upper end"
        ) + f" by more than mono_tolerance {_show(tolerance)}"
        raise ConfigError(
            [
                Problem(
                    _TARGET_PATH,
                    shown,
                    f"the target is not reachable in the search interval: {context}; the target lies {where}",
                    "mono_target_unreachable",
                    "error",
                )
            ]
        )
    steps: list[tuple[float, float]] = []
    for _ in range(int(_setting(settings, "max_iterations_alpha"))):
        mid = math.exp((math.log(lo) + math.log(hi)) / 2)
        mono = mono_at(mid)
        steps.append((mid, mono))
        if abs(mono - target) <= tolerance:
            return record(mid, mono, ends, steps)
        if mono > target:
            lo = mid
        else:
            hi = mid
    listed = "; ".join(f"sigma {_show(s)}: P(mono) {_show(m)}" for s, m in steps)
    raise ConfigError(
        [
            Problem(
                _TARGET_PATH,
                shown,
                f"the search did not converge: {context}; after {len(steps)} steps (max_iterations_alpha) no sigma "
                f"gives P(mono) within mono_tolerance {_show(tolerance)} of the target; the steps: {listed}",
                "mono_search_failed",
                "error",
            )
        ]
    )
