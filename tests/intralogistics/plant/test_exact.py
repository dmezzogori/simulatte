"""Exact reading and rounding of decimals: the sizer and the geometry compute in fractions, so that a value one unit
in the last place from an integer rounds as its text says."""

from __future__ import annotations

import json
from decimal import Decimal
from fractions import Fraction

import pytest

from simulatte.intralogistics.plant.exact import ceil, decimal_text, exact, floor, sqrt_ceil, sqrt_floor


def test_exact_reading_and_rounding_next_to_an_integer() -> None:
    below, at, above = exact("483.99999999999999"), exact("484"), exact("484.00000000000001")
    assert [ceil(x) for x in (below, at, above)] == [484, 484, 485]
    assert [floor(x) for x in (below, at, above)] == [483, 484, 484]

    radicands = [exact("3.99999999999999"), exact("4"), exact("4.00000000000001")]
    assert [sqrt_floor(x) for x in radicands] == [1, 2, 2]
    assert [sqrt_ceil(x) for x in radicands] == [2, 2, 3]

    token = json.loads("0.8", parse_float=Decimal)
    assert exact(token) == Fraction(4, 5)
    assert exact(Decimal("0.80")) == Fraction(4, 5)
    assert exact(0.1 + 0.2) == Fraction("0.30000000000000004")
    assert exact(0.1 + 0.2) != Fraction(3, 10)


def test_exact_keeps_ints_and_fractions_and_reads_text_and_floats_through_repr() -> None:
    assert exact(7) == Fraction(7)
    assert isinstance(exact(7), Fraction)
    assert exact(Fraction(1, 3)) == Fraction(1, 3)
    assert exact("1/3") == Fraction(1, 3)
    assert exact("-2.5e2") == Fraction(-250)
    assert exact(0.1) == Fraction(1, 10)
    assert exact(-0.0) == 0
    assert exact(1e22) == Fraction(10**22)


@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        float("nan"),
        float("inf"),
        float("-inf"),
        Decimal("NaN"),
        Decimal("Infinity"),
        "1e",
        "",
        "abc",
        "nan",
        "1/0",
    ],
)
def test_exact_refuses_booleans_non_finite_numbers_and_malformed_text(value: object) -> None:
    with pytest.raises(ValueError, match="exact"):
        exact(value)  # ty: ignore[invalid-argument-type]


def test_exact_names_the_value_it_refuses() -> None:
    with pytest.raises(ValueError, match=r"'1e'"):
        exact("1e")


def test_exact_refuses_other_types() -> None:
    with pytest.raises(TypeError, match="exact"):
        exact(None)  # ty: ignore[invalid-argument-type]
    with pytest.raises(TypeError, match="exact"):
        exact([1])  # ty: ignore[invalid-argument-type]


def test_ceil_and_floor_are_exact_for_every_sign() -> None:
    assert (ceil(Fraction(-7, 2)), floor(Fraction(-7, 2))) == (-3, -4)
    assert (ceil(Fraction(7, 2)), floor(Fraction(7, 2))) == (4, 3)
    assert (ceil(Fraction(-4)), floor(Fraction(-4))) == (-4, -4)
    assert (ceil(Fraction(0)), floor(Fraction(0))) == (0, 0)
    assert (ceil(Fraction(-1, 3)), floor(Fraction(-1, 3))) == (0, -1)


def test_square_roots_satisfy_their_definitions() -> None:
    for x in (
        Fraction(0),
        Fraction(1, 4),
        Fraction(2),
        Fraction(9, 4),
        Fraction(224, 29),
        Fraction(29, 56),
        Fraction(10**30 + 1),
    ):
        q = sqrt_floor(x)
        assert q * q <= x < (q + 1) * (q + 1)
        c = sqrt_ceil(x)
        assert (c - 1) * (c - 1) < x <= c * c or c == 0
    assert sqrt_floor(Fraction(224, 29)) == 2
    assert sqrt_ceil(Fraction(224, 29)) == 3
    assert sqrt_ceil(Fraction(9, 4)) == 2  # sqrt is 3/2: ceil 2
    assert sqrt_floor(Fraction(9)) == sqrt_ceil(Fraction(9)) == 3
    assert sqrt_ceil(Fraction(0)) == 0


def test_square_roots_of_a_negative_value_raise() -> None:
    with pytest.raises(ValueError, match="negative"):
        sqrt_floor(Fraction(-1, 2))
    with pytest.raises(ValueError, match="negative"):
        sqrt_ceil(Fraction(-1, 2))


def test_decimal_text_is_exact_when_it_terminates_and_a_ratio_otherwise() -> None:
    assert decimal_text(Fraction(1, 3)) == "1/3"
    assert decimal_text(Fraction(1081, 5)) == "216.2"
    assert decimal_text(Fraction(484)) == "484"
    assert decimal_text(Fraction(-1, 8)) == "-0.125"
    assert decimal_text(Fraction(1, 20)) == "0.05"
    assert decimal_text(Fraction(-7, 3)) == "-7/3"
    assert decimal_text(Decimal("0.80")) == "0.8"
    assert decimal_text(Decimal("1E-8")) == "0.00000001"
    assert decimal_text(Decimal("1E+3")) == "1000"
    assert decimal_text(12) == "12"
    assert decimal_text(0) == "0"
    with pytest.raises(ValueError, match="decimal_text"):
        decimal_text(Decimal("NaN"))


def test_decimal_text_reads_back_exactly() -> None:
    for x in (Fraction(1, 3), Fraction(1081, 5), Fraction(-3, 16), Fraction(7), Fraction(2, 7)):
        assert exact(decimal_text(x)) == x
