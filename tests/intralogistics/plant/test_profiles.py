"""Demand profiles, their composer and their summaries.

Probabilities and shares are compared with the plant's absolute and relative tolerance of 1e-12. The composer's test
compares draws with expected values only through tolerances, so it holds on any interpreter.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction

import pytest

from simulatte.intralogistics.plant.config import ProfileSpec, SkuRecord
from simulatte.intralogistics.plant.demand import Order
from simulatte.intralogistics.plant.profiles import (
    Profile,
    ProfileComposer,
    Summary,
    bases,
    exact_shares,
    expected_summary,
    mono_probability,
    observed_summary,
)
from simulatte.intralogistics.plant.sizing import DemandSummary
from tests.intralogistics.plant.support import sr01_config

X06 = {"abs": 1e-12, "rel": 1e-12}


def close(value: float, expected: float) -> bool:
    """Within 1e-12 absolute or relative."""
    return math.isclose(value, expected, abs_tol=1e-12, rel_tol=1e-12)


def spec(
    id: str, skus: Sequence[str], weights: Sequence[float | str], probability: float | str, alpha: float | str = 1
) -> ProfileSpec:
    return ProfileSpec(
        id,
        tuple(skus),
        tuple(Decimal(str(w)) for w in weights),
        Decimal(str(probability)),
        alpha=Decimal(str(alpha)),
    )


def profiles_of(*specs: ProfileSpec) -> tuple[Profile, ...]:
    return tuple(Profile.from_spec(s, z) for z, s in enumerate(specs, start=1))


def master(*ids: str) -> tuple[SkuRecord, ...]:
    return tuple(SkuRecord(i) for i in ids)


def order(sequence: int, composition: tuple[tuple[str, int], ...], profile: int | None = None) -> Order:
    return Order(sequence, 0.0, composition, 0.0, 0.0, 0.0, profile)


class Counting(random.Random):
    """A stream that counts its calls of ``random()`` (the gamma and binomial draws call it too)."""

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self.count = 0

    def random(self) -> float:
        self.count += 1
        return super().random()


class Scripted(random.Random):
    """A stream whose ``random()`` returns the scripted values in turn."""

    def __init__(self, *values: float) -> None:
        super().__init__(0)
        self.values = list(values)

    def random(self) -> float:
        return self.values.pop(0)


# --- profiles ---------------------------------------------------------------------------------------------------------


def test_a_profile_normalises_its_weights_in_floats() -> None:
    profile = Profile.from_spec(spec("P1", ("S1", "S2", "S3"), (2, 1, 1), "0.25", "3"), 4)
    assert profile == Profile(4, "P1", ("S1", "S2", "S3"), (0.5, 0.25, 0.25), 0.25, 3.0)
    assert type(profile.alpha) is float and type(profile.w) is float


def test_a_profile_needs_its_concentration() -> None:
    with pytest.raises(ValueError, match="alpha"):
        Profile.from_spec(ProfileSpec("P1", ("S1",), (Decimal(1),), Decimal(1)), 1)


# --- the expected summaries in closed form ----------------------------------------------------------------------------


def test_uniform_profile_in_closed_form() -> None:
    """One profile of two SKUs with weights (1, 1) and alpha 2: theta is uniform on the simplex, so with Q = 6 each
    SKU is present with probability 1 - 1/7, the order is mono-SKU with probability 2/7 and a present SKU has 7/2
    pallets on average."""
    profiles = profiles_of(spec("P1", ("S1", "S2"), (1, 1), 1, 2))
    summary = expected_summary(profiles, 6, master("S1", "S2"))
    assert isinstance(summary, Summary)
    assert [s.sku for s in summary.skus] == ["S1", "S2"]
    for sku in summary.skus:
        assert sku.share == pytest.approx(0.5, **X06)
        assert sku.presence == pytest.approx(6 / 7, **X06)
        assert sku.mean_when_present == pytest.approx(7 / 2, **X06)
        assert sku.count is None
    assert summary.mono_share == pytest.approx(2 / 7, **X06)
    assert mono_probability(profiles, 6) == pytest.approx(2 / 7, **X06)
    assert summary.orders is None
    assert summary.notices == ()
    assert summary.class_shares == {}


def test_one_pallet_and_singletons_are_mono() -> None:
    """With Q = 1, or with every active profile of one SKU, P(mono) is 1 exactly, even when the probabilities sum to 1
    only within the tolerance."""
    mixed = profiles_of(
        spec("P1", ("S1", "S2"), (1, 3), "0.5", "0.7"),
        spec("P2", ("S2", "S3", "S4"), (1, 1, 1), "0.5000000000001", "5"),
    )
    assert mono_probability(mixed, 1) == 1.0
    singletons = profiles_of(
        spec("P1", ("S1",), (1,), "0.5"),
        spec("P2", ("S2",), (3,), "0.5000000000001"),
        spec("P3", ("S1", "S2"), (1, 1), "0"),
    )
    assert mono_probability(singletons, 6) == 1.0
    assert mono_probability(singletons, 33) == 1.0
    assert expected_summary(singletons, 6, master("S1", "S2")).mono_share == 1.0


def test_zero_and_one_weights_exactly() -> None:
    """``p_zs = 0`` gives presence 0 and ``p_zs = 1`` presence 1, both exactly; a SKU in no active profile
    (here only in a profile of probability 0, and one in none) keeps its place and class with share and presence 0,
    an undefined mean and a notice."""
    profiles = profiles_of(
        spec("P1", ("S1",), (2,), 1, "0.5"),
        spec("P2", ("S0", "S1"), (1, 1), 0, "4"),
    )
    skus = (SkuRecord("S0", "B"), SkuRecord("S1", "A"), SkuRecord("S4", "C"))
    summary = expected_summary(profiles, 6, skus)
    s0, s1, s4 = summary.skus
    assert (s1.share, s1.presence, s1.mean_when_present) == (1.0, 1.0, 6.0)
    for absent in (s0, s4):
        assert absent.share == 0.0 and absent.presence == 0.0
        assert absent.mean_when_present is None
    assert [s.sku_class for s in summary.skus] == ["B", "A", "C"]
    assert summary.mono_share == 1.0
    assert summary.class_shares == {"A": 1.0, "B": 0.0, "C": 0.0}
    assert [(n.path, n.rule, n.severity) for n in summary.notices] == [
        ("demand.skus.0", "absent_sku", "notice"),
        ("demand.skus.2", "absent_sku", "notice"),
    ]
    assert "S0" in summary.notices[0].constraint and "S4" in summary.notices[1].constraint


def test_a_weight_that_underflows_is_a_zero_weight() -> None:
    """A weight of 1e-400 is 0.0 in floats: its SKU has p_zs = 0, so presence 0 exactly, and the composer never gives
    it pallets."""
    [profile] = profiles_of(spec("P1", ("S1", "S2", "S3"), ("1", "1e-400", "1"), 1, "2"))
    assert profile.p == (0.5, 0.0, 0.5)
    summary = expected_summary([profile], 6, master("S1", "S2", "S3"))
    assert summary.skus[1].presence == 0.0 and summary.skus[1].share == 0.0
    composer = ProfileComposer([profile], 6)
    rng = random.Random(COMPOSER_SEED + 3)
    for _ in range(200):
        _, composition = composer.compose(rng)
        assert "S2" not in dict(composition)


def test_classes_may_be_given_apart_from_the_records() -> None:
    profiles = profiles_of(spec("P1", ("S1", "S2"), (3, 1), 1, 2))
    summary = expected_summary(profiles, 4, master("S1", "S2"), classes={"S1": "A", "S2": "B"})
    assert [s.sku_class for s in summary.skus] == ["A", "B"]
    assert summary.class_shares["A"] == pytest.approx(0.75, **X06)
    assert summary.class_shares["B"] == pytest.approx(0.25, **X06)
    assert list(summary.class_shares) == ["A", "B"]


def test_a_profile_sku_outside_the_master_data_is_refused() -> None:
    profiles = profiles_of(spec("P1", ("S1", "S9"), (1, 1), 1))
    with pytest.raises(ValueError, match="S9"):
        expected_summary(profiles, 2, master("S1"))


def test_mono_decreases_between_its_limits() -> None:
    """With alpha_z = sigma x b_z, P(mono) strictly decreases in sigma = 10^k for k = -6 ... 6 and stays
    strictly between its limit sum_z w_z sum_i p_zi^Q and 1."""
    specs = (
        spec("P1", ("1", "2", "3", "4"), (0.4, 0.3, 0.2, 0.1), "0.5"),
        spec("P2", ("2", "5"), (1, 1), "0.3"),
        spec("P3", ("6",), (1,), "0.2"),
    )
    profiles = profiles_of(*specs)
    shares = {sku: float(share) for sku, share in exact_shares(specs).items()}
    b = bases(profiles, shares, base_alpha_min=0.3, base_alpha_max=15.0)
    for Q in (2, 6, 33):
        limit = math.fsum(p.w * math.fsum(q**Q for q in p.p) for p in profiles)
        values = []
        for k in range(-6, 7):
            sigma = 10.0**k
            scaled = [Profile(p.index, p.id, p.skus, p.p, p.w, sigma * bz) for p, bz in zip(profiles, b, strict=True)]
            values.append(mono_probability(scaled, Q))
        assert all(a > c for a, c in zip(values, values[1:], strict=False)), (Q, values)
        assert all(limit < v < 1.0 for v in values), (Q, limit, values)


# --- the exact shares for the sizer -----------------------------------------------------------------------------------


def test_the_sizers_shares_are_exact() -> None:
    specs = (
        spec("P1", ("S1", "S2"), (2, 1), "0.6"),
        spec("P2", ("S2", "S3", "S4"), (1, 1, 2), "0.4"),
    )
    shares = exact_shares(specs)
    assert shares == {"S1": Fraction(2, 5), "S2": Fraction(3, 10), "S3": Fraction(1, 10), "S4": Fraction(1, 5)}
    assert all(type(v) is Fraction for v in shares.values())
    config = (
        sr01_config()
        .replace("demand.sku_count", 4)
        .replace(
            "demand.skus",
            (
                SkuRecord("S1", pallet_production_time=Decimal(5)),
                SkuRecord("S2", pallet_production_time=Decimal(7)),
                SkuRecord("S3", pallet_production_time=Decimal(7)),
                SkuRecord("S4", pallet_production_time=Decimal(7)),
            ),
        )
    )
    assert DemandSummary.from_config(config, pallet_shares=shares).t_prod == Fraction(31, 5)


def test_the_sizers_shares_normalise_probabilities_within_tolerance_exactly() -> None:
    """Probabilities that sum to 1 within the tolerance are normalised exactly, so the shares sum to 1 exactly; a
    profile of probability 0 gives its SKUs share 0."""
    shares = exact_shares(
        (
            spec("P1", ("S1",), (1,), "0.5"),
            spec("P2", ("S2",), (1,), "0.5000000000001"),
            spec("P3", ("S3",), (1,), "0"),
        )
    )
    assert sum(shares.values(), Fraction(0)) == 1
    assert shares["S3"] == 0
    assert shares["S1"] == Fraction(5, 10) / Fraction("1.0000000000001")


# --- the composer -----------------------------------------------------------------------------------------------------

COMPOSER_SPECS = (
    spec("P1", ("1", "2", "3", "4"), (0.4, 0.3, 0.2, 0.1), "0.5", "0.05"),
    spec("P2", ("2", "5"), (1, 1), "0.3", "3"),
    spec("P3", ("6", "7", "8"), (0.6, 0.3, 0.1), "0.2", "40"),
)
COMPOSER_SKUS = master(*(str(i) for i in range(1, 9)))
COMPOSER_SEED = 9960600
COMPOSER_ORDERS = 20_000


def standard_error_of_mean(values: Sequence[float]) -> float:
    n = len(values)
    mean = math.fsum(values) / n
    variance = math.fsum((v - mean) ** 2 for v in values) / (n - 1)
    return math.sqrt(variance / n)


@pytest.mark.parametrize("Q", [6, 33])
def test_the_composer_matches_its_summaries(Q: int) -> None:
    """Declared before the run: 20,000 orders from seed 9960600; each SKU's observed pallet share and presence and the
    observed mono share lie within five standard errors of the expected summary, each standard error estimated from
    the sample. The seed is fixed, so the test is deterministic on the interpreter that runs it; its tolerances hold
    on any. Compositions keep support order and hold no zero."""
    profiles = profiles_of(*COMPOSER_SPECS)
    composer = ProfileComposer(profiles, Q)
    rng = random.Random(COMPOSER_SEED)
    orders = []
    for n in range(1, COMPOSER_ORDERS + 1):
        z, composition = composer.compose(rng)
        support = profiles[z - 1].skus
        skus = [sku for sku, _ in composition]
        assert skus == [s for s in support if s in skus]
        assert all(type(q) is int and q > 0 for _, q in composition)
        total = 0
        for _, q in composition:
            total += q
        assert total == Q
        orders.append(order(n, composition, z))
    expected = expected_summary(profiles, Q, COMPOSER_SKUS)
    observed = observed_summary(orders, COMPOSER_SKUS)
    assert observed.orders == COMPOSER_ORDERS
    for exp, obs in zip(expected.skus, observed.skus, strict=True):
        assert exp.sku == obs.sku
        quantities = [dict(o.composition).get(obs.sku, 0) for o in orders]
        fractions = [q / Q for q in quantities]
        assert obs.share == pytest.approx(math.fsum(fractions) / COMPOSER_ORDERS, **X06)
        se_share = standard_error_of_mean(fractions)
        assert abs(obs.share - exp.share) <= 5 * se_share, (obs.sku, obs.share, exp.share, se_share)
        presence = [1.0 if q > 0 else 0.0 for q in quantities]
        se_presence = standard_error_of_mean(presence)
        assert abs(obs.presence - exp.presence) <= 5 * se_presence, (obs.sku, obs.presence, exp.presence)
        assert obs.count == sum(1 for q in quantities if q > 0)
    mono = [1.0 if len(o.composition) == 1 else 0.0 for o in orders]
    se_mono = standard_error_of_mean(mono)
    assert abs(observed.mono_share - expected.mono_share) <= 5 * se_mono, (observed.mono_share, expected.mono_share)


def test_a_profile_of_one_sku_draws_once_per_order() -> None:
    profiles = profiles_of(spec("P1", ("S1",), (1,), "0.5"), spec("P2", ("S2", "S3"), (1, 1), "0.5", 2))
    composer = ProfileComposer(profiles, 6)
    rng = Counting(COMPOSER_SEED + 1)
    singles = 0
    for _ in range(200):
        before = rng.count
        z, composition = composer.compose(rng)
        if z == 1:
            singles += 1
            assert rng.count - before == 1
            assert composition == (("S1", 6),)
        else:
            assert rng.count - before > 1
    assert 0 < singles < 200


def test_the_composer_takes_the_last_active_profile_above_the_total() -> None:
    """The profile drawn, z, is the first profile with u < c_z; when rounding leaves u above the total, the last profile
    with w_z > 0."""
    profiles = profiles_of(
        spec("P1", ("S1",), (1,), "0.5"),
        spec("P2", ("S2",), (1,), "0.4999999999999"),
        spec("P3", ("S3",), (1,), "0"),
    )
    composer = ProfileComposer(profiles, 3)
    assert composer.compose(Scripted(0.99999999999995)) == (2, (("S2", 3),))
    assert composer.compose(Scripted(0.0)) == (1, (("S1", 3),))
    assert composer.compose(Scripted(0.5)) == (2, (("S2", 3),))


def test_the_composer_draws_profile_then_shares_then_quantities() -> None:
    """The composer's draws step by step (the profile, the gamma variates of the shares in log space, the sequential
    binomials of the quantities), against the same draws made by hand from a stream of the same seed."""
    profiles = profiles_of(spec("P1", ("S1", "S2", "S3"), (2, 1, 1), 1, "1.5"))
    rng = random.Random(COMPOSER_SEED + 2)
    mirror = random.Random(COMPOSER_SEED + 2)
    composer = ProfileComposer(profiles, 9)
    for _ in range(50):
        z, composition = composer.compose(rng)
        mirror.random()
        g = []
        for p in profiles[0].p:
            a = 1.5 * p
            G = mirror.gammavariate(a + 1.0, 1.0)
            U = 1.0 - mirror.random()
            g.append(math.log(G) + math.log(U) / a)
        M = max(g)
        e = [math.exp(x - M) for x in g]
        theta = [x / math.fsum(e) for x in e]
        n, m, xs = 9, 1.0, []
        for t in theta[:-1]:
            if n == 0:
                xs.append(0)
                continue
            x = mirror.binomialvariate(n, min(1.0, max(0.0, t / m)) if m > 0.0 else 0.0)
            xs.append(x)
            n -= x
            m -= t
        xs.append(n)
        assert z == 1
        assert composition == tuple((s, x) for s, x in zip(("S1", "S2", "S3"), xs, strict=True) if x > 0)
    assert rng.getstate() == mirror.getstate()


def test_the_composer_needs_an_active_profile() -> None:
    with pytest.raises(ValueError, match="active"):
        ProfileComposer(profiles_of(spec("P1", ("S1",), (1,), 0)), 2)


# --- observed summaries -----------------------------------------------------------------------------------------------


def test_observed_summary_counts_the_orders() -> None:
    orders = [
        order(1, (("S1", 4), ("S2", 2))),
        order(2, (("S2", 6),)),
        order(3, (("S1", 1), ("S2", 5))),
    ]
    skus = (SkuRecord("S1", "A"), SkuRecord("S2", "B"), SkuRecord("S3", "B"))
    summary = observed_summary(orders, skus)
    s1, s2, s3 = summary.skus
    assert summary.orders == 3
    assert (s1.count, s2.count, s3.count) == (2, 3, 0)
    assert s1.share == pytest.approx(5 / 18, **X06)
    assert s2.share == pytest.approx(13 / 18, **X06)
    assert s1.presence == pytest.approx(2 / 3, **X06)
    assert s2.presence == 1.0
    assert s1.mean_when_present == pytest.approx(2.5, **X06)
    assert s2.mean_when_present == pytest.approx(13 / 3, **X06)
    assert (s3.share, s3.presence, s3.mean_when_present) == (0.0, 0.0, None)
    assert summary.mono_share == pytest.approx(1 / 3, **X06)
    assert summary.class_shares == pytest.approx({"A": 5 / 18, "B": 13 / 18}, **X06)
    [notice] = summary.notices
    assert (notice.path, notice.rule, notice.severity) == ("demand.skus.2", "absent_sku", "notice")
    assert "S3" in notice.constraint


def test_observed_summary_skips_zero_quantities() -> None:
    summary = observed_summary([order(1, (("S1", 3), ("S2", 0)))], master("S1", "S2"))
    assert summary.mono_share == 1.0
    assert summary.skus[1].count == 0


def test_the_sizers_shares_need_a_positive_probability() -> None:
    with pytest.raises(ValueError, match="positive sum"):
        exact_shares((spec("P1", ("S1",), (1,), 0),))


def test_observed_summary_of_no_orders() -> None:
    summary = observed_summary([], master("S1"))
    assert summary.orders == 0
    assert summary.mono_share == 0.0
    [sku] = summary.skus
    assert (sku.share, sku.presence, sku.mean_when_present, sku.count) == (0.0, 0.0, None, 0)
    assert len(summary.notices) == 1


def test_observed_summary_refuses_an_unknown_sku() -> None:
    with pytest.raises(ValueError, match="S9"):
        observed_summary([order(1, (("S9", 2),))], master("S1"))
