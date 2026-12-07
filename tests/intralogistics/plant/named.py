"""Named set-ups of the plant's tests that an experiment's project can bundle beside its model: this module imports only
``simulatte`` and the standard library, never pytest or ``tests`` (plan 4, Task 54).

:class:`FixedComposer` is the composer of the ``CustomComposer`` records ``fixed`` version ``1`` that SR-01 and SR-04
carry (``sr01_config()``, ``sr04_config()``).
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from typing import Any

__all__ = ["FixedComposer"]


class FixedComposer:
    """A custom composer (companion D-60) that returns its record's ``parameters["composition"]``, a list of
    ``[SKU, quantity]`` lists, for every order, and draws nothing."""

    identity = "fixed"
    version = "1"

    def compose(
        self,
        *,
        skus: tuple[str, ...],
        Q: int,
        sequence: int,
        issue: float,
        parameters: Mapping[str, Any],
        rng: random.Random,
    ) -> Sequence[Any]:
        return parameters["composition"]
