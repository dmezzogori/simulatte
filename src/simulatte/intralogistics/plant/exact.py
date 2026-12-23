"""Exact numbers of the plant model.

Every decimal the plant's configuration, validation, sizer and geometry read goes through ``exact``: a number is read
as the value it is written as, never as the binary float nearest to it, and every ceiling, floor and square root is
taken on a ``Fraction``. This module is the single conversion point; no other plant module rounds a decimal.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping
from decimal import Decimal
from fractions import Fraction
from math import isqrt
from typing import Any

Exact = int | float | Decimal | str | Fraction
"""What ``exact`` reads: an integer, a ``Fraction``, a ``Decimal``, decimal text, or a float (through its ``repr``)."""

_TIE = Fraction(1, 10**12)


def exact(value: Exact | None) -> Fraction:
    """Read ``value`` as an exact ``Fraction``.

    An ``int`` and a ``Fraction`` are taken as they are. A ``Decimal`` and decimal text (``"0.8"``, ``"-2.5e2"``,
    ``"1/3"``) are read exactly. A ``float`` is read through ``repr(value)``, the shortest text that gives the float
    back, so ``0.1`` is one tenth and ``0.1 + 0.2`` is ``0.30000000000000004``. A ``bool``, a NaN, an infinity and
    malformed text raise ``ValueError`` naming the value; any other type raises ``TypeError``.

    Args:
        value: The number to read. ``None``, a field of the configuration that is not set, raises ``TypeError``.

    Returns:
        The exact fraction.

    Raises:
        ValueError: `value` is a ``bool``, a NaN, an infinity or malformed text.
        TypeError: `value` is ``None`` or of another type.
    """
    if isinstance(value, bool):
        raise ValueError(f"exact: a boolean is not a number: {value!r}")
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"exact: not a finite number: {value!r}")
        return Fraction(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError(f"exact: not a finite number: {value!r}")
        return Fraction(repr(value))
    if isinstance(value, str):
        try:
            return Fraction(value)
        except (ValueError, ZeroDivisionError):
            raise ValueError(f"exact: not a number: {value!r}") from None
    raise TypeError(f"exact: cannot read a {type(value).__name__} as a number: {value!r}")


def ceil(x: Fraction) -> int:
    """The least integer not below ``x``, exact for every sign: ``(a + b - 1) // b`` over the reduced fraction."""
    return -((-x.numerator) // x.denominator)


def floor(x: Fraction) -> int:
    """The greatest integer not above ``x``, exact for every sign."""
    return x.numerator // x.denominator


def sqrt_floor(x: Fraction) -> int:
    """The ``q >= 0`` with ``q * q * b <= a < (q + 1) * (q + 1) * b`` for ``x = a / b``; ``ValueError`` if ``x < 0``."""
    if x < 0:
        raise ValueError(f"sqrt_floor: negative radicand: {x}")
    return isqrt(x.numerator // x.denominator)


def sqrt_ceil(x: Fraction) -> int:
    """``q`` when ``q * q * b == a`` for ``x = a / b`` and ``q = sqrt_floor(x)``, else ``q + 1``."""
    if x < 0:
        raise ValueError(f"sqrt_ceil: negative radicand: {x}")
    q = sqrt_floor(x)
    return q if q * q * x.denominator == x.numerator else q + 1


def decimal_text(x: Fraction | Decimal | int) -> str:
    """The exact decimal text of ``x`` when it terminates (``"216.2"``), else the ratio ``"p/q"`` in lowest terms."""
    if isinstance(x, Decimal) and not x.is_finite():
        raise ValueError(f"decimal_text: not a finite number: {x!r}")
    fraction = Fraction(x)
    numerator, denominator = fraction.numerator, fraction.denominator
    twos = fives = 0
    rest = denominator
    while rest % 2 == 0:
        rest //= 2
        twos += 1
    while rest % 5 == 0:
        rest //= 5
        fives += 1
    if rest != 1:
        return f"{numerator}/{denominator}"
    digits = max(twos, fives)
    if digits == 0:
        return str(numerator)
    scaled = abs(numerator) * 10**digits // denominator
    whole, fractional = divmod(scaled, 10**digits)
    sign = "-" if numerator < 0 else ""
    return f"{sign}{whole}.{str(fractional).rjust(digits, '0')}"


def tied(a: Fraction, b: Fraction | int) -> bool:
    """Whether ``a`` and ``b`` are within an absolute or a relative tolerance of 10^-12 of each other."""
    return abs(a - b) <= _TIE * max(abs(a), abs(b), 1)


def jsonable(value: Any) -> Any:
    """A JSON-ready copy of ``value``: records and mappings as objects, tuples as lists, a ``Decimal`` as it is written,
    a ``Fraction`` as its ``decimal_text`` and a NaN as None."""
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Fraction):
        return decimal_text(value)
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(item) for item in value]
    if dataclasses.is_dataclass(value):
        return {f.name: jsonable(getattr(value, f.name)) for f in dataclasses.fields(value)}
    return value
