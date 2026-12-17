"""Draws of the plant's distribution forms and of a policy's index.

Nothing here re-implements a method of ``random.Random``: each form is drawn with one method of the stream the caller
gives. Python guarantees only ``random()`` across interpreter versions: the values drawn for a seed are equal across
CPython 3.12 to 3.15 and PyPy 3.12 on one platform, and not guaranteed across platforms, where the maths library can
differ in the last place. Compare demands across platforms by their demand trace.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable

from simulatte.intralogistics.plant.config import Dist

__all__ = ["index", "sampler"]


def index(rng: random.Random, n: int) -> int:
    """Draw an index among ``n`` candidates, as a policy that draws must.

    One ``random()`` is drawn also when ``n`` is 1, so that the stream advances by the same amount whatever the
    number of candidates.

    Args:
        rng: The policy's stream.
        n: The number of candidates, at least 1.

    Returns:
        ``floor(rng.random() * n)``.

    Raises:
        ValueError: `n` is below 1.
    """
    if n < 1:
        raise ValueError(f"index: n >= 1 required, got {n}")
    return math.floor(rng.random() * n)


def sampler(dist: Dist, rng: random.Random) -> Callable[[], float]:
    """Make a function that draws one value of a distribution from a stream at each call.

    ``constant`` draws nothing; ``exponential(mean)`` is ``rng.expovariate(1 / mean)``; ``uniform(min, max)`` is
    ``rng.uniform(min, max)``; ``triangular(min, mode, max)`` is ``rng.triangular(min, max, mode)``, the standard
    library's order of arguments; ``gamma(shape, scale)`` is ``rng.gammavariate(shape, scale)``. The ``Decimal``
    parameters are converted with ``float()`` once, here.

    Args:
        dist: The distribution.
        rng: The stream to draw from.

    Returns:
        A function of no argument that draws one value.

    Raises:
        ValueError: The distribution's form has no draw.
    """
    p = {name: float(value) for name, value in dist.params.items()}
    form = dist.form
    if form == "constant":
        value = p["value"]
        return lambda: value
    if form == "exponential":
        rate = 1 / p["mean"]
        return lambda: rng.expovariate(rate)
    if form == "uniform":
        low, high = p["min"], p["max"]
        return lambda: rng.uniform(low, high)
    if form == "triangular":
        low, mode, high = p["min"], p["mode"], p["max"]
        return lambda: rng.triangular(low, high, mode)
    if form == "gamma":
        shape, scale = p["shape"], p["scale"]
        return lambda: rng.gammavariate(shape, scale)
    raise ValueError(f"sampler: no draw for the form {form!r}")
