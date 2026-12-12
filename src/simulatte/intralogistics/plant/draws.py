"""Draws of the plant's distribution forms and of a policy's index (companion X-20, D-04, P-04; plan 4's P4-D1 and
P4-D2).

Nothing here re-implements a method of ``random.Random``: each form is drawn with the method the decision names, from
the stream the caller gives. Python guarantees only ``random()`` across interpreter versions, so the values drawn are
measured equal for a seed across CPython 3.12 to 3.15 and PyPy 3.12 on one platform and not guaranteed across
platforms (W53, W91).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable

from simulatte.intralogistics.plant.config import Dist

__all__ = ["index", "sampler"]


def index(rng: random.Random, n: int) -> int:
    """``floor(rng.random() * n)``, the index rule of a policy's choice among ``n`` candidates (P-04): one ``random()``
    also when ``n`` is 1, so that the stream advances by the same amount whatever the number of candidates. ``n`` is at
    least 1."""
    if n < 1:
        raise ValueError(f"index: n >= 1 required, got {n}")
    return math.floor(rng.random() * n)


def sampler(dist: Dist, rng: random.Random) -> Callable[[], float]:
    """A function that draws one value of ``dist`` from ``rng`` at each call (X-20, P4-D2).

    ``constant`` draws nothing; ``exponential(mean)`` is ``rng.expovariate(1 / mean)``; ``uniform(min, max)`` is
    ``rng.uniform(min, max)``; ``triangular(min, mode, max)`` is ``rng.triangular(min, max, mode)``, the standard
    library's order of arguments; ``gamma(shape, scale)`` is ``rng.gammavariate(shape, scale)``. The ``Decimal``
    parameters are converted with ``float()`` once, here."""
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
