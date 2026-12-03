from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


_TOLERANCE = 1e-9
"""Relative slack, of the capacity, below zero that a drain may reach by rounding: the level is then 0."""


def _default_depletion(distance: float, load_weight: float, speed: float) -> float:
    return distance * 1.0


def _default_recharge(current_level: float, target_level: float) -> float:
    return (target_level - current_level) * 1.0


class Depleted(Exception):
    """A drain of `amount` from `level` would take the battery below zero by more than the tolerance.

    Internal to the package: :meth:`AGV._consume <simulatte.intralogistics.agv.AGV._consume>` turns it into a
    ``RunFailure`` of kind ``battery_depleted`` (design §5.7).
    """

    def __init__(self, level: float, amount: float) -> None:
        super().__init__(level, amount)
        self.level = level
        self.amount = amount

    def __str__(self) -> str:
        return f"a drain of {self.amount} from a level of {self.level} takes the battery below zero"


class Battery:
    """The energy of a vehicle: ``level`` between 0 and ``capacity``; :meth:`consume` never takes it below 0."""

    def __init__(
        self,
        capacity: float,
        initial_level: float | None = None,
        depletion_fn: Callable[[float, float, float], float] | None = None,
        recharge_fn: Callable[[float, float], float] | None = None,
        low_threshold: float = 0.2,
        critical_threshold: float = 0.05,
    ) -> None:
        self.capacity = capacity
        self.level = initial_level if initial_level is not None else capacity
        self._depletion_fn = depletion_fn or _default_depletion
        self._recharge_fn = recharge_fn or _default_recharge
        self.low_threshold = low_threshold
        self.critical_threshold = critical_threshold

    @property
    def level_pct(self) -> float:
        return self.level / self.capacity if self.capacity > 0 else 0.0

    @property
    def is_low(self) -> bool:
        return self.level_pct <= self.low_threshold

    @property
    def is_critical(self) -> bool:
        return self.level_pct <= self.critical_threshold

    def estimate_energy(self, distance: float, load_weight: float, speed: float) -> float:
        return self._depletion_fn(distance, load_weight, speed)

    def consume(self, amount: float) -> None:
        """Lower the level by `amount` of energy (an arc, idle power, design §5.7).

        Raises `Depleted`, with the level unchanged, when the level would fall below zero by more than ``1e-9`` of the
        capacity; a level that rounding takes below zero by less is 0. Raises `ValueError` for an amount that is
        negative or NaN.
        """
        if not amount >= 0:
            raise ValueError(f"consume: amount must be >= 0, got {amount}")
        level = self.level
        if not self._covers(amount):
            raise Depleted(level, amount)
        self.level = max(0.0, level - amount)

    def _covers(self, amount: float) -> bool:
        """Whether the level covers a drain of `amount` of energy within the tolerance: :meth:`consume` would accept
        it."""
        return self.level - amount >= -_TOLERANCE * self.capacity

    def recharge_time(self, target_pct: float = 1.0) -> float:
        target_level = target_pct * self.capacity
        if target_level <= self.level:
            return 0.0
        return self._recharge_fn(self.level, target_level)

    def recharge(self, amount: float) -> None:
        self.level = min(self.capacity, self.level + amount)
