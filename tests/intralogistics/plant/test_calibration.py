"""The mono-SKU calibration of the profiles: in simplified mode one scale ``sigma`` multiplies every profile's base
concentration, and a bisection on ``log sigma`` finds the scale at which the expected share of one-SKU orders is the
configured ``mono_sku_percentage``.

The calibration is compared with ``mono_tolerance`` (default 1e-8). Where no search runs, the record's interval is the
configured ``(scale_alpha_min, scale_alpha_max)``, its ends the expected mono share at those two ends where they are
computed, else twice the expected share, and its iterations empty.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Sequence
from decimal import Decimal

import pytest

from simulatte.intralogistics.plant.config import CalibrationRecord, ProfileSpec, Profiles
from simulatte.intralogistics.plant.profiles import (
    Profile,
    bases,
    calibrate,
    calibrated_specs,
    exact_shares,
    fingerprint,
    mono_probability,
)
from simulatte.intralogistics.plant.validation import ConfigError

CONFIGURED_INTERVAL = (Decimal("0.000001"), Decimal(1000000))


def spec(
    id: str, skus: Sequence[str], weights: Sequence[float | str], probability: float | str, alpha: str | None = None
) -> ProfileSpec:
    return ProfileSpec(
        id,
        tuple(skus),
        tuple(Decimal(str(w)) for w in weights),
        Decimal(str(probability)),
        alpha=None if alpha is None else Decimal(alpha),
    )


def settings(mode: str = "simplified", percentage: str | None = "45", **technical: object) -> Profiles:
    """A ``Profiles`` with the technical defaults of the configuration unless ``technical`` overrides them."""
    values: dict[str, object] = {
        "base_alpha_min": Decimal("0.3"),
        "base_alpha_max": Decimal(15),
        "scale_alpha_min": Decimal("0.000001"),
        "scale_alpha_max": Decimal(1000000),
        "max_iterations_alpha": 100,
        "mono_tolerance": Decimal("1E-8"),
    }
    values.update(technical)
    return Profiles(
        profile_mode="manual",
        concentration_mode=mode,  # ty: ignore[invalid-argument-type]
        mono_sku_percentage=None if percentage is None else Decimal(percentage),
        **values,  # ty: ignore[invalid-argument-type]
    )


TWO = (spec("P1", ("S1", "S2"), (1, 1), 1),)


def profiles_at(specs: Sequence[ProfileSpec]) -> tuple[Profile, ...]:
    return tuple(Profile.from_spec(s, z) for z, s in enumerate(specs, start=1))


def test_a_two_sku_profile_calibrates_to_alpha_one() -> None:
    """One profile of weights (1, 1) with Q = 2: P(mono) = (alpha + 2) / (2 alpha + 2), which is 3/4 at alpha = 1, so
    sigma is 10/3 with the single profile's base 0.3 (a single profile's base is ``base_alpha_min``)."""
    record = calibrate(TWO, 2, settings(percentage="75"))
    assert isinstance(record, CalibrationRecord)
    assert record.mode == "simplified"
    assert record.target == Decimal("0.75")
    assert record.bases == (Decimal("0.3"),)
    assert record.interval == CONFIGURED_INTERVAL
    assert len(record.iterations) == 25
    assert record.sigma is not None and record.error is not None
    sigma = float(record.sigma)
    assert record.sigma == Decimal(repr(sigma))
    assert sigma == pytest.approx(10 / 3, abs=1e-5)
    [calibrated] = calibrated_specs(TWO, record)
    assert calibrated.alpha == Decimal(repr(sigma * 0.3))
    assert abs(float(calibrated.alpha) - 1.0) <= 1e-6
    mono = mono_probability(profiles_at((calibrated,)), 2)
    assert abs(mono - 0.75) <= 1e-8
    assert record.expected_mono == Decimal(repr(mono))
    assert record.error == Decimal(repr(abs(mono - 0.75)))
    assert record.iterations[-1] == (record.sigma, record.expected_mono)
    lo, hi = (float(e) for e in record.ends)
    assert lo > 0.75 > hi
    assert record.fingerprint == fingerprint(TWO, 2, settings(percentage="75"))
    assert record.fingerprint.startswith("sha256:") and len(record.fingerprint) == len("sha256:") + 64


def test_each_step_of_the_bisection_is_on_log_sigma() -> None:
    """The midpoint is exp((log lo + log hi) / 2), and P(mono) above the target moves the lower bound up."""
    record = calibrate(TWO, 2, settings(percentage="75"))
    lo, hi = 1e-6, 1e6
    for sigma, mono in record.iterations:
        mid = math.exp((math.log(lo) + math.log(hi)) / 2)
        assert float(sigma) == mid
        if float(mono) > 0.75:
            lo = mid
        else:
            hi = mid


def test_unreachable_and_degenerate_targets() -> None:
    """A target the scale cannot reach is a ``ConfigError`` naming the reachable interval, and leaves its inputs
    unchanged; with orders of one pallet only 100 % is admitted, and accepted without a search."""
    # (a) Q = 1, simplified, target 45 %: P(mono) is 1 exactly, only 100 % is admitted.
    a_specs, a_settings = copy.deepcopy(TWO), settings(percentage="45")
    with pytest.raises(ConfigError) as caught:
        calibrate(a_specs, 1, a_settings)
    [problem] = caught.value.problems
    assert problem.rule == "mono_target_degenerate"
    assert problem.path == "demand.composition.mono_sku_percentage"
    assert problem.value == "45"
    assert "0.45" in problem.constraint and "[1, 1]" in problem.constraint
    assert (a_specs, a_settings) == (TWO, settings(percentage="45"))

    # (b) Q = 1, target 100 %: accepted, no iteration, every alpha_z equal to its base b_z.
    b_specs = (spec("P1", ("S1", "S2"), (1, 3), "0.6"), spec("P2", ("S3",), (1,), "0.4"))
    record = calibrate(b_specs, 1, settings(percentage="100"))
    assert record.iterations == ()
    assert record.sigma is None and record.error == 0
    assert record.expected_mono == Decimal("1.0")
    assert record.target == Decimal(1)
    assert record.interval == CONFIGURED_INTERVAL
    assert record.ends == (Decimal("1.0"), Decimal("1.0"))
    calibrated = calibrated_specs(b_specs, record)
    assert [s.alpha for s in calibrated] == list(record.bases)
    assert len(record.bases) == 2 and all(b > 0 for b in record.bases)

    # (c) one profile (1, 1), Q = 6, target 3 %: below the theoretical interval (0.03125, 1).
    c_specs, c_settings = copy.deepcopy(TWO), settings(percentage="3")
    with pytest.raises(ConfigError) as caught:
        calibrate(c_specs, 6, c_settings)
    [problem] = caught.value.problems
    assert problem.rule == "mono_target_unreachable"
    assert problem.value == "3"
    text = problem.constraint
    assert "the target is 0.03;" in text
    assert "(0.03125, 1)" in text
    assert "[0.000001, 1000000]" in text
    assert "0.9999996575" in text and "0.03125156251" in text
    assert (c_specs, c_settings) == (TWO, settings(percentage="3"))


def test_the_end_values_of_the_unreachable_target_in_closed_form() -> None:
    """The values at the ends of the interval in case (c) of ``test_unreachable_and_degenerate_targets``, from the
    closed form: with alpha = sigma x 0.3 and p = 1/2,
    P(mono) = 2 x prod_j (alpha / 2 + j) / (alpha + j); to ten digits 0.99999965750 and 0.03125156251."""
    for sigma, expected in ((1e-6, 0.99999965750), (1e6, 0.03125156251)):
        alpha = sigma * 0.3
        product = 1.0
        for j in range(6):
            product *= (alpha / 2 + j) / (alpha + j)
        assert 2 * product == pytest.approx(expected, abs=5e-12)
        scaled = Profile(1, "P1", ("S1", "S2"), (0.5, 0.5), 1.0, alpha)
        assert mono_probability([scaled], 6) == pytest.approx(expected, abs=5e-12)


def test_a_target_above_the_lower_end_is_unreachable() -> None:
    """A target of 100 % with a profile of two SKUs lies above the value at sigma = scale_alpha_min."""
    with pytest.raises(ConfigError) as caught:
        calibrate(TWO, 6, settings(percentage="100"))
    [problem] = caught.value.problems
    assert problem.rule == "mono_target_unreachable"
    assert "0.9999996575" in problem.constraint


def test_a_search_that_does_not_converge_names_its_steps() -> None:
    """With max_iterations_alpha 3 the two-SKU case stops after three steps, each named in the message."""
    with pytest.raises(ConfigError) as caught:
        calibrate(TWO, 2, settings(percentage="75", max_iterations_alpha=3))
    [problem] = caught.value.problems
    assert problem.rule == "mono_search_failed"
    text = problem.constraint
    assert "3 steps" in text
    lo, hi = 1e-6, 1e6
    for _ in range(3):
        mid = math.exp((math.log(lo) + math.log(hi)) / 2)
        assert format(mid, ".10g") in text
        mono = (mid * 0.3 + 2) / (2 * mid * 0.3 + 2)
        if mono > 0.75:
            lo = mid
        else:
            hi = mid
    assert "0.75" in text


def test_an_end_within_tolerance_is_accepted_without_bisection() -> None:
    """An end within mono_tolerance of the target is accepted, the lower end first."""
    upper = (1e6 * 0.3 + 2) / (2 * 1e6 * 0.3 + 2)
    percentage = format(upper * 100, ".10f")
    record = calibrate(TWO, 2, settings(percentage=percentage))
    assert record.iterations == ()
    assert record.sigma == Decimal(repr(1e6))
    assert float(record.expected_mono) == pytest.approx(upper, abs=1e-8)
    assert record.ends[1] == record.expected_mono
    # Both ends within a wide tolerance: the lower end wins.
    record = calibrate(TWO, 2, settings(percentage="75", mono_tolerance=Decimal("0.3")))
    assert record.iterations == ()
    assert record.sigma == Decimal(repr(1e-6))
    assert record.expected_mono == record.ends[0]


def test_advanced_mode_records_the_expected_share_and_no_search() -> None:
    specs = (spec("P1", ("S1", "S2"), (1, 1), "0.5", "2"), spec("P2", ("S3",), (1,), "0.5", "7"))
    record = calibrate(specs, 6, settings(mode="advanced", percentage=None))
    assert record.mode == "advanced"
    assert record.sigma is None and record.target is None and record.error is None
    assert record.iterations == ()
    assert record.interval == CONFIGURED_INTERVAL
    expected = 0.5 * (2 / 7) + 0.5
    assert float(record.expected_mono) == pytest.approx(expected, abs=1e-12, rel=1e-12)
    assert record.ends == (record.expected_mono, record.expected_mono)
    assert calibrated_specs(specs, record) == specs


def test_the_bases_rank_the_profiles_by_popularity() -> None:
    """The base concentrations: profiles ranked by popularity sum_i p_zi x share_i, descending, ties by index; rank r
    gets base_alpha_min x (base_alpha_max / base_alpha_min)^((r - 1) / (Z - 1)); a single profile gets
    base_alpha_min."""
    profiles = profiles_at(
        (
            spec("P1", ("S2",), (1,), "0.25", "1"),
            spec("P2", ("S1",), (1,), "0.5", "1"),
            spec("P3", ("S3",), (1,), "0.25", "1"),
        )
    )
    shares = {"S1": 0.5, "S2": 0.25, "S3": 0.25}
    b = bases(profiles, shares, base_alpha_min=0.3, base_alpha_max=15.0)
    ratio = 15.0 / 0.3
    assert b == (0.3 * ratio**0.5, 0.3, 0.3 * ratio**1.0)
    assert b[2] == pytest.approx(15.0, abs=1e-12, rel=1e-12)
    [single] = profiles_at((spec("P1", ("S1", "S2"), (1, 1), 1, "1"),))
    assert bases([single], {"S1": 0.5, "S2": 0.5}, base_alpha_min=0.3, base_alpha_max=15.0) == (0.3,)


def test_ties_of_the_bases_are_ties_of_the_exact_popularity() -> None:
    """P1 of S2 and S3 with weights (1, 3) and probability 0.08 and P2 of S1 alone with 0.05 both have popularity 1/20
    exactly (0.049999999999999996 and 0.05 in floats), so the tie goes to the lower index: P3 (0.87) rank 1, P1 rank
    2, P2 rank 3. Given the specs and exact shares, ``bases`` ranks by exact popularity, and so does ``calibrate``."""
    specs = (
        spec("P1", ("S2", "S3"), (1, 3), "0.08"),
        spec("P2", ("S1",), (1,), "0.05"),
        spec("P3", ("S4",), (1,), "0.87"),
    )
    ratio = 15.0 / 0.3
    expected = (0.3 * ratio**0.5, 0.3 * ratio**1.0, 0.3)
    assert bases(specs, exact_shares(specs), base_alpha_min=0.3, base_alpha_max=15.0) == expected
    record = calibrate(specs, 6, settings(percentage="95"))
    assert record.bases == tuple(Decimal(repr(b)) for b in expected)


def test_the_fingerprint_follows_the_profiles() -> None:
    """The fingerprint covers Q and each profile's SKUs, weights and probability, by value; not the concentration."""
    base = fingerprint(TWO, 2)
    assert fingerprint(TWO, 3) != base
    assert fingerprint((spec("P1", ("S1", "S2"), ("1.0", "1.00"), "1.0"),), 2) == base
    assert fingerprint((spec("P1", ("S1", "S2"), (1, 1), 1, "5"),), 2) == base
    assert fingerprint((spec("P1", ("S2", "S1"), (1, 1), 1),), 2) != base
    assert fingerprint((spec("P1", ("S1", "S2"), (1, 2), 1),), 2) != base


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("base_alpha_min", Decimal(3)),
        ("base_alpha_max", Decimal(20)),
        ("scale_alpha_min", Decimal("0.00001")),
        ("scale_alpha_max", Decimal(1000)),
        ("max_iterations_alpha", 50),
        ("mono_tolerance", Decimal("1E-9")),
    ],
)
def test_the_fingerprint_follows_the_calibration_parameters(name: str, value: object) -> None:
    """In simplified mode the fingerprint also covers the parameters
    of the bases and of the search, by value with the defaults filled (an absent parameter is its default); in advanced
    mode, as without settings, it covers none of them. The target is checked apart and is not part of it."""
    simplified = fingerprint(TWO, 2, settings())
    assert simplified != fingerprint(TWO, 2)
    assert fingerprint(TWO, 2, settings(**{name: value})) != simplified
    absent = Profiles(profile_mode="manual", concentration_mode="simplified", mono_sku_percentage=Decimal(45))
    assert fingerprint(TWO, 2, absent) == simplified
    assert fingerprint(TWO, 2, settings(percentage="80")) == simplified
    advanced = fingerprint(TWO, 2, settings("advanced"))
    assert advanced == fingerprint(TWO, 2) == fingerprint(TWO, 2, settings("advanced", **{name: value}))


def test_simplified_mode_needs_its_target() -> None:
    with pytest.raises(ValueError, match="mono_sku_percentage"):
        calibrate(TWO, 2, settings(percentage=None))
    with pytest.raises(ValueError, match="concentration_mode"):
        calibrate(TWO, 2, Profiles(profile_mode="manual"))


def test_technical_parameters_left_out_take_their_defaults() -> None:
    """A technical parameter left None takes its default."""
    given = Profiles(profile_mode="manual", concentration_mode="simplified", mono_sku_percentage=Decimal(75))
    assert calibrate(TWO, 2, given) == calibrate(TWO, 2, settings(percentage="75"))


def test_calibrated_specs_need_one_base_per_profile() -> None:
    record = calibrate(TWO, 2, settings(percentage="75"))
    with pytest.raises(ValueError, match="bases"):
        calibrated_specs(TWO + TWO, record)
