"""Automatic construction of demand profiles from three SKU classes: the count of each class from the code shares,
each SKU's class, rank and target share of the pallets, then the drawn supports and weights of the profiles.

Class counts, classes, ranks and targets are exact and pinned. The drawn supports and weights are never pinned (a
seed's draws are not guaranteed equal across platforms): the tests check their properties, compare a construction with
another of the same seed in this interpreter, and find the seeds of the two failures of a draw by a search at run time.
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Callable, Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from simulatte.intralogistics.plant import construction
from simulatte.intralogistics.plant.config import PlantConfig, Profiles, SkuRecord
from simulatte.intralogistics.plant.construction import (
    Construction,
    class_counts,
    construct_profiles,
    target_shares,
)
from simulatte.intralogistics.plant.generator import prepare_demand
from simulatte.intralogistics.plant.profiles import exact_shares
from simulatte.intralogistics.plant.validation import ConfigError, Problem, validate
from simulatte.rng import derive_seed
from tests.intralogistics.plant.support import sr01_config

SEED = 9960700


def automatic(
    sku_count: int = 7,
    code: Sequence[str] = ("0.2", "0.3", "0.5"),
    pallet: Sequence[str] = ("0.5", "0.3", "0.2"),
    *,
    profile_count: int = 3,
    lo: int = 1,
    hi: int = 2,
    ratio: str | None = None,
    seed: int = SEED,
    skus: tuple[SkuRecord, ...] | None = None,
    attempts: int | None = None,
    split: str | None = None,
) -> PlantConfig:
    """The small reference plant with automatic profiles over ``sku_count`` SKUs ``1`` ... ``n`` (or the given
    records)."""
    composition = Profiles(
        profile_count=profile_count,
        profile_mode="automatic",
        code_shares=dict(zip("ABC", (Decimal(x) for x in code), strict=True)),
        pallet_shares=dict(zip("ABC", (Decimal(x) for x in pallet), strict=True)),
        profiles_per_sku_min=lo,
        profiles_per_sku_max=hi,
        class_share_ratio=None if ratio is None else Decimal(ratio),
        profile_seed=seed,
        concentration_mode="simplified",
        max_profile_attempts=attempts,
        share_split_concentration=None if split is None else Decimal(split),
    )
    config = sr01_config().replace("demand.composition", composition).replace("demand.skus", skus)
    return config.replace("demand.sku_count", None if skus is not None else sku_count)


def ids(n: int) -> list[str]:
    return [str(i) for i in range(1, n + 1)]


def F(text: str) -> Fraction:
    return Fraction(text)


def rules(error: ConfigError) -> list[str]:
    return [problem.rule for problem in error.problems]


def failure(config: PlantConfig) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        construct_profiles(config)
    return caught.value


def search(config_of: Callable[[int], PlantConfig], first: int, rule: str) -> tuple[int, ConfigError]:
    """The first seed from ``first`` (at most 100) whose construction fails with ``rule``: found at run time, so that
    no seed is tied to one platform's draws."""
    for seed in range(first, first + 100):
        try:
            construct_profiles(config_of(seed))
        except ConfigError as error:
            assert rules(error) == [rule]
            return seed, error
    raise AssertionError(f"no seed from {first} to {first + 99} fails with {rule}")


class Counting(random.Random):
    """A stream that counts its calls of ``randint``, ``sample`` and ``gammavariate``."""

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self.calls: dict[str, int] = {"randint": 0, "sample": 0, "gammavariate": 0}

    def randint(self, a: int, b: int) -> int:
        self.calls["randint"] += 1
        return super().randint(a, b)

    def sample(self, population: Any, k: int, *, counts: Any = None) -> list[Any]:
        self.calls["sample"] += 1
        return super().sample(population, k, counts=counts)

    def gammavariate(self, alpha: float, beta: float) -> float:
        self.calls["gammavariate"] += 1
        return super().gammavariate(alpha, beta)


def counting(monkeypatch: pytest.MonkeyPatch) -> list[Counting]:
    """Replace the construction's stream by a ``Counting`` stream of the same seed; the streams made are appended to the
    list."""
    made: list[Counting] = []

    def stream(seed: int) -> random.Random:
        rng = Counting(derive_seed(seed, "demand.profiles"))
        made.append(rng)
        return rng

    monkeypatch.setattr(construction, "_stream", stream)
    return made


def no_draw(monkeypatch: pytest.MonkeyPatch) -> None:
    def stream(seed: int) -> random.Random:
        raise AssertionError("the construction's stream was made")

    monkeypatch.setattr(construction, "_stream", stream)


# --- class counts, targets and their failures ------------------------------------------------------------------------


def test_class_counts_and_their_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    """Seven SKUs with code shares 0.2, 0.3, 0.5 are 1, 2 and 4 of classes A, B and C, with exact target shares; a
    class with a pallet share and no SKU is an error found before any draw; a class whose smallest target is not above
    the next class's largest gets a notice."""
    shares = {"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")}
    assert class_counts(7, shares) == {"A": 1, "B": 2, "C": 4}
    built = construct_profiles(automatic())
    expected = {
        "1": F("1/2"),
        "2": F("1/5"),
        "3": F("1/10"),
        "4": F("1/15"),
        "5": F("1/18"),
        "6": F("2/45"),
        "7": F("1/30"),
    }
    assert target_shares(ids(7), {"A": 1, "B": 2, "C": 4}, {"A": "0.5", "B": "0.3", "C": "0.2"}, 2) == expected
    assert prepare_demand(automatic()).report.notices == ()
    assert [(sku, cls, F(built.record.targets[sku])) for sku, cls in built.record.classes.items()] == [
        (sku, "A" if sku == "1" else "B" if sku in ("2", "3") else "C", expected[sku]) for sku in ids(7)
    ]

    no_draw(monkeypatch)
    error = failure(automatic(3, ("0.1", "0.3", "0.6"), ("0.2", "0.3", "0.5"), profile_count=2))
    assert rules(error) == ["empty_class"]
    (problem,) = error.problems
    assert isinstance(problem, Problem)
    assert problem.severity == "error"
    assert problem.path == "demand.composition.code_shares.A"
    assert problem.value == "0.1"
    assert "class A" in problem.constraint
    assert "code share 0.1" in problem.constraint
    assert "pallet share 0.2" in problem.constraint
    assert "counts A 0, B 1, C 2" in problem.constraint
    assert "no SKU is moved" in problem.constraint
    monkeypatch.undo()

    overlap = automatic(pallet=("0.2", "0.5", "0.3"))
    (notice,) = prepare_demand(overlap).report.notices
    assert notice.rule == "class_share_order"
    assert notice.severity == "notice"
    assert "class A" in notice.constraint and "class B" in notice.constraint
    assert "minimum expected share 0.2" in notice.constraint
    assert "maximum expected share 0.3333333333" in notice.constraint
    assert len(construct_profiles(overlap).profiles) == 3


# --- class counts, target shares and classes -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("n", "shares", "left"),
    [
        (7, ("0.5", "0.5", "0.5"), -2),  # 3.5 each: floors 9 of 7 SKUs
        (10, ("0.1", "0.1", "0.1"), 7),  # 1 each: 7 left for 3 classes
    ],
)
def test_class_counts_refuse_code_shares_that_do_not_sum_to_one(n: int, shares: Sequence[str], left: int) -> None:
    with pytest.raises(ValueError, match=f"leave {left} SKUs after rounding down"):
        class_counts(n, dict(zip("ABC", shares, strict=True)))


@pytest.mark.parametrize(
    ("n", "shares", "counts"),
    [
        (4, ("0.375", "0.375", "0.25"), (2, 1, 1)),  # A and B drop 0.5: A first
        (4, ("0.25", "0.375", "0.375"), (1, 2, 1)),  # B and C drop 0.5: B first
        (3, ("0.5", "0.25", "0.25"), (1, 1, 1)),  # two left: B and C drop 0.75, A 0.5
        (1, (Fraction(1, 3),) * 3, (1, 0, 0)),  # three-way tie, one left
        (2, (Fraction(1, 3),) * 3, (1, 1, 0)),  # three-way tie, two left
        (10, ("0", "0", "1"), (0, 0, 10)),
    ],
)
def test_class_counts_round_down_and_break_ties_in_class_order(
    n: int, shares: Sequence[str | Fraction], counts: tuple[int, int, int]
) -> None:
    """The count of a class is its share of the SKUs rounded down, the rest one each in decreasing dropped fraction,
    ties in the order A, B, C, exactly."""
    assert class_counts(n, dict(zip("ABC", shares, strict=True))) == dict(zip("ABC", counts, strict=True))


def test_ratio_one_gives_equal_shares_and_a_single_sku_its_class_share() -> None:
    targets = target_shares(ids(7), {"A": 1, "B": 2, "C": 4}, {"A": "0.5", "B": "0.3", "C": "0.2"}, 1)
    assert targets == {"1": F("1/2"), "2": F("3/20"), "3": F("3/20"), **{s: F("1/20") for s in ("4", "5", "6", "7")}}
    report = prepare_demand(automatic(ratio="1")).report
    ranked = [sku for sku, _, _ in report.ranking]
    assert ranked == ids(7)  # equal shares keep the master order


def test_target_shares_needs_one_class_per_sku() -> None:
    with pytest.raises(ValueError, match="add up to 6, but 7 SKUs are given"):
        target_shares(ids(7), {"A": 1, "B": 2, "C": 3}, {"A": 1, "B": 0, "C": 0}, 2)


def test_a_class_of_pallet_share_zero_stays_inactive() -> None:
    """The four C SKUs have target 0, enter no support and get one notice of an inactive SKU each; no notice of
    overlapping classes."""
    config = automatic(pallet=("0.6", "0.4", "0"))
    built, report = construct_profiles(config), prepare_demand(config).report
    inactive = ["4", "5", "6", "7"]
    assert all(sku not in spec.skus for spec in built.profiles for sku in inactive)
    assert [(n.rule, n.path, n.severity) for n in report.notices] == [
        ("absent_sku", f"demand.skus.{int(sku) - 1}", "notice") for sku in inactive
    ]
    assert {sku: built.record.targets[sku] for sku in inactive} == dict.fromkeys(inactive, "0")
    assert set(built.record.degrees) == {"1", "2", "3"}
    assert [cls for _, cls, _ in report.ranking[-4:]] == ["C"] * 4


def test_classes_given_in_the_master_data(monkeypatch: pytest.MonkeyPatch) -> None:
    """A class given in the master data and equal to the computed one is accepted; another is an error naming both, and
    nothing is reassigned."""
    agreeing = tuple(SkuRecord(s, sku_class=c) for s, c in zip(ids(7), "ABBCCCC", strict=True))
    built = construct_profiles(automatic(skus=agreeing))
    assert dict(built.record.classes) == dict(zip(ids(7), "ABBCCCC", strict=True))

    no_draw(monkeypatch)
    records = tuple(SkuRecord(s, sku_class="C" if s == "2" else None) for s in ids(7))
    error = failure(automatic(skus=records))
    (problem,) = error.problems
    assert (problem.rule, problem.path, problem.value) == ("class_mismatch", "demand.skus.1.sku_class", "'C'")
    assert "given class C" in problem.constraint
    assert "makes it class B" in problem.constraint
    assert "nothing is reassigned" in problem.constraint


def test_classes_and_ranks_by_master_order_never_by_id_text() -> None:
    """Ids are compared by the master order, never as text."""
    records = tuple(SkuRecord(s) for s in ("10", "9", "x", "2", "1", "b", "a"))
    built = construct_profiles(automatic(skus=records))
    assert dict(built.record.classes) == dict(zip(("10", "9", "x", "2", "1", "b", "a"), "ABBCCCC", strict=True))
    assert dict(built.record.ranks) == {"10": 1, "9": 1, "x": 2, "2": 1, "1": 2, "b": 3, "a": 4}
    for spec in built.profiles:
        positions = [[r.id for r in records].index(s) for s in spec.skus]
        assert positions == sorted(positions)


# --- the draw of the supports ----------------------------------------------------------------------------------------


def test_the_preconditions_of_the_draw_are_listed_before_any_draw(monkeypatch: pytest.MonkeyPatch) -> None:
    no_draw(monkeypatch)
    # No active SKU: A has a pallet share and no SKU, and C, which has every SKU, has pallet share 0.
    error = failure(automatic(3, ("0", "0", "1"), ("1", "0", "0"), profile_count=2))
    assert rules(error) == ["empty_class", "profile_supports"]
    assert error.problems[1].path == "demand.composition.pallet_shares"
    assert "no SKU is active" in error.problems[1].constraint
    # Two active SKUs (A's) with at most 2 profiles each cannot fill 5 profiles.
    error = failure(automatic(4, ("0.5", "0.5", "0"), ("1", "0", "0"), profile_count=5, lo=1, hi=2))
    (problem,) = error.problems
    assert (problem.rule, problem.path, problem.value) == (
        "profile_supports",
        "demand.composition.profiles_per_sku_max",
        "2",
    )
    assert "2 active SKUs x profiles_per_sku_max 2 = 4 is less than profile_count 5" in problem.constraint
    # Every problem found before a draw is listed at once.
    records = tuple(SkuRecord(s, sku_class="A") for s in ids(3))
    error = failure(automatic(skus=records, code=("0", "0", "1"), pallet=("1", "0", "0"), profile_count=2))
    assert rules(error) == ["empty_class", "class_mismatch", "class_mismatch", "class_mismatch", "profile_supports"]


def test_the_attempts_of_the_draw_exhausted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Three SKUs of one profile each over three profiles leave one empty with probability 7/9; with
    ``max_profile_attempts`` 1 the first seed that does fails naming one attempt, after one attempt's draws (three
    ``sample`` calls on its stream: no attempt beyond the limit)."""
    made = counting(monkeypatch)

    def config_of(seed: int) -> PlantConfig:
        return automatic(3, ("1", "0", "0"), ("1", "0", "0"), profile_count=3, lo=1, hi=1, seed=seed, attempts=1)

    seed, error = search(config_of, 9960610, "profile_supports")
    assert made[-1].calls == {"randint": 0, "sample": 3, "gammavariate": 0}
    (problem,) = error.problems
    assert (problem.path, problem.value) == ("demand.composition.max_profile_attempts", "1")
    assert "1 attempt made (max_profile_attempts), and each left a profile without SKUs" in problem.constraint
    assert f"profile_seed {seed}" in problem.constraint
    assert "not a proof that no construction exists" in problem.constraint


def test_the_stream_is_kept_across_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    """One stream for every attempt, ``sample`` once per active SKU and attempt; ``min == max`` draws no
    ``randint``. The seed is the first from 9960710 whose construction needs two attempts or more (each attempt fails
    with probability 7/9), found at run time."""
    made = counting(monkeypatch)
    for seed in range(9960710, 9960800):
        made.clear()
        built = construct_profiles(
            automatic(3, ("1", "0", "0"), ("1", "0", "0"), profile_count=3, lo=1, hi=1, seed=seed)
        )
        if built.record.attempts >= 2:
            break
    else:
        raise AssertionError("no seed from 9960710 to 9960799 needs two attempts")
    (rng,) = made
    assert rng.calls["randint"] == 0
    assert rng.calls["sample"] == 3 * built.record.attempts
    assert dict(built.record.degrees) == {"1": 1, "2": 1, "3": 1}
    assert rng.calls["gammavariate"] == 0  # one profile each: no split

    made.clear()
    built = construct_profiles(automatic())
    (rng,) = made
    assert rng.calls["randint"] == rng.calls["sample"] == 7 * built.record.attempts
    two = [sku for sku, degree in built.record.degrees.items() if degree == 2]
    assert rng.calls["gammavariate"] == 2 * len(two)


def test_the_stream_is_derived_from_profile_seed() -> None:
    """The stream's seed is ``derive_seed(profile_seed, "demand.profiles")``."""
    rng = construction._stream(SEED)
    assert rng.random() == random.Random(derive_seed(SEED, "demand.profiles")).random()


# --- the split of a SKU's share among its profiles -------------------------------------------------------------------


def test_a_split_that_underflows_to_zero_fails() -> None:
    """With ``share_split_concentration`` 0.001 a gamma draw underflows to 0; the construction fails naming the
    SKU and the profile rather than deactivate the SKU."""

    def config_of(seed: int) -> PlantConfig:
        return automatic(
            2, ("0.5", "0.5", "0"), ("0.5", "0.5", "0"), profile_count=2, lo=2, hi=2, seed=seed, split="0.001"
        )

    seed, error = search(config_of, 9960650, "profile_weights")
    (problem,) = error.problems
    assert (problem.path, problem.value) == ("demand.composition.share_split_concentration", "0.001")
    assert "the SKU '1'" in problem.constraint or "the SKU '2'" in problem.constraint
    assert "the profile P1" in problem.constraint or "the profile P2" in problem.constraint
    assert "is 0.0, not a positive finite number" in problem.constraint
    assert f"profile_seed {seed}" in problem.constraint


def test_supports_weights_and_probabilities() -> None:
    """Ids P1 ... PZ, supports in master order without duplicates, no concentration, weights normalised
    in each profile, and ``sum_z w_z x p_zi`` equal to the target ``p_i`` within 1e-12 for every SKU."""
    config = automatic(12, profile_count=4, lo=1, hi=3)
    built = construct_profiles(config)
    assert [spec.id for spec in built.profiles] == ["P1", "P2", "P3", "P4"]
    for spec in built.profiles:
        positions = [int(s) for s in spec.skus]
        assert positions == sorted(set(positions))
        assert spec.alpha is None
        assert math.isclose(math.fsum(float(w) for w in spec.weights), 1.0, abs_tol=1e-12)
        assert all(isinstance(w, Decimal) and float(w) > 0 for w in spec.weights)
        assert float(spec.probability) > 0
    assert math.isclose(math.fsum(float(spec.probability) for spec in built.profiles), 1.0, abs_tol=1e-12)
    targets = {sku: F(text) for sku, text in built.record.targets.items()}
    for sku, target in targets.items():
        held = [(spec, spec.skus.index(sku)) for spec in built.profiles if sku in spec.skus]
        assert len(held) == built.record.degrees[sku]
        total = math.fsum(float(spec.probability) * float(spec.weights[k]) for spec, k in held)
        assert math.isclose(total, float(target), abs_tol=1e-12, rel_tol=1e-12)
    shares = exact_shares(built.profiles)
    assert all(math.isclose(float(shares[s]), float(t), abs_tol=1e-12) for s, t in targets.items())
    assert (
        validate(
            config.replace("demand.composition.profile_mode", "manual").replace(
                "demand.composition.profiles", built.profiles
            )
        )
        == ()
    )


def test_the_probabilities_of_the_profiles_must_sum_to_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """On a configuration that does not validate, pallet shares 0.5, 0.3, 0.1 give targets and so probabilities that
    sum to 0.9; the construction fails with one problem after its draws."""
    config = automatic(pallet=("0.5", "0.3", "0.1"))
    assert [p.rule for p in validate(config)] == ["shares_sum"]
    made = counting(monkeypatch)
    error = failure(config)
    assert len(made) == 1
    (problem,) = error.problems
    assert (problem.rule, problem.path, problem.value) == (
        "profile_weights",
        "demand.composition.pallet_shares",
        "A 0.5, B 0.3, C 0.1",
    )
    assert "the probabilities w_z of the profiles" in problem.constraint
    (total,) = re.findall(r"sum to (\S+), not to 1", problem.constraint)
    assert float(total) == pytest.approx(0.9, abs=1e-12)  # the float sum depends on the draws
    assert "not to 1 within the tolerance 1e-12; nothing is rebalanced" in problem.constraint


def test_weights_are_the_decimal_text_of_the_floats() -> None:
    """A saved weight or probability is ``Decimal(repr(x))`` of a float, so it reads back to that float."""
    built = construct_profiles(automatic())
    for spec in built.profiles:
        for number in (*spec.weights, spec.probability):
            assert Decimal(repr(float(number))) == number


# --- the record, the ranking, determinism ----------------------------------------------------------------------------


def test_the_record() -> None:
    """The construction record: master order, classes and ranks, the initial targets, the requested and effective code
    shares, the degrees, the attempts and the seed."""
    built = construct_profiles(automatic())
    record = built.record
    assert dict(record.classes) == dict(zip(ids(7), "ABBCCCC", strict=True))
    assert list(record.classes) == ids(7)
    assert dict(record.ranks) == dict(zip(ids(7), (1, 1, 2, 1, 2, 3, 4), strict=True))
    assert dict(record.targets) == {
        "1": "0.5",
        "2": "0.2",
        "3": "0.1",
        "4": "1/15",
        "5": "1/18",
        "6": "2/45",
        "7": "1/30",
    }
    assert dict(record.requested_code_shares) == {"A": "0.2", "B": "0.3", "C": "0.5"}
    assert dict(record.effective_code_shares) == {"A": "1/7", "B": "2/7", "C": "4/7"}
    assert set(record.degrees) == set(ids(7))
    assert all(1 <= d <= 2 for d in record.degrees.values())
    assert record.attempts >= 1
    assert record.seed == SEED


def test_ranking_by_decreasing_share() -> None:
    """The report ranks the SKUs by decreasing expected share, which is the target share up to the rounding of the
    saved weights."""
    report = prepare_demand(automatic(pallet=("0.2", "0.5", "0.3"))).report
    assert [(s, c) for s, c, _ in report.ranking] == [
        ("2", "B"),
        ("1", "A"),
        ("3", "B"),
        ("4", "C"),
        ("5", "C"),
        ("6", "C"),
        ("7", "C"),
    ]
    assert [share for _, _, share in report.ranking] == pytest.approx(
        [1 / 3, 1 / 5, 1 / 6, 1 / 10, 1 / 12, 1 / 15, 1 / 20], abs=1e-12
    )


def test_overlapping_classes_get_a_notice_for_each_pair_ties_included() -> None:
    """A notice for each of A-B, B-C and A-C, in that order, where the preceding class's minimum is not greater
    than the following class's maximum, ties included; an empty class is in no pair."""

    def notices(config: PlantConfig) -> tuple[Problem, ...]:
        return prepare_demand(config).report.notices

    # A: three SKUs of 1/15; C: three of 4/15. B is empty: only A-C.
    (notice,) = notices(automatic(6, ("0.5", "0", "0.5"), ("0.2", "0", "0.8"), ratio="1"))
    assert "class A" in notice.constraint and "class C" in notice.constraint
    # A 0.4 > B 0.3; B 0.3 == C 0.3 (a tie gives a notice); A 0.4 > C 0.3.
    (notice,) = notices(automatic(3, ("0.4", "0.3", "0.3"), ("0.4", "0.3", "0.3"), profile_count=2))
    assert "class B" in notice.constraint and "class C" in notice.constraint
    reversed_ = notices(automatic(3, ("0.4", "0.3", "0.3"), ("0.1", "0.3", "0.6"), profile_count=2))
    assert [re.findall(r"of class (\w)", n.constraint) for n in reversed_] == [
        ["A", "B"],
        ["B", "C"],
        ["A", "C"],
    ]
    assert [n.constraint.split(" of class")[0] for n in reversed_] == [
        "the minimum expected share 0.1",
        "the minimum expected share 0.3",
        "the minimum expected share 0.1",
    ]


def test_same_seed_same_construction_and_another_seed_draws_again() -> None:
    """Within one interpreter a seed gives one construction (nothing is compared across platforms)."""
    first = construct_profiles(automatic(12, profile_count=4, lo=1, hi=3))
    assert construct_profiles(automatic(12, profile_count=4, lo=1, hi=3)) == first
    others = {
        construct_profiles(automatic(12, profile_count=4, lo=1, hi=3, seed=s)).profiles for s in range(9960701, 9960706)
    }
    assert len(others | {first.profiles}) > 1


def test_profile_count_may_exceed_the_skus() -> None:
    """``profile_count <= sku_count`` is not required."""
    built = construct_profiles(automatic(2, ("0.5", "0.5", "0"), ("0.5", "0.5", "0"), profile_count=3, lo=2, hi=3))
    assert len(built.profiles) == 3
    assert isinstance(built, Construction)


def test_construct_profiles_needs_automatic_mode() -> None:
    config = automatic().replace("demand.composition.profile_mode", "manual")
    with pytest.raises(ValueError, match="needs composition by profiles in automatic mode"):
        construct_profiles(config)
    with pytest.raises(ValueError, match="needs composition by profiles in automatic mode"):
        construct_profiles(sr01_config())
    with pytest.raises(ValueError, match=r"demand\.skus must be given"):
        construct_profiles(automatic(0))
    missing = automatic().replace("demand.composition.profile_seed", None)
    with pytest.raises(ValueError, match="profile_seed"):
        construct_profiles(missing)
