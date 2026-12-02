from __future__ import annotations

import pytest

from simulatte.intralogistics.battery import Battery, Depleted


class TestBattery:
    def test_creation_defaults(self) -> None:
        b = Battery(capacity=100.0)
        assert b.capacity == 100.0
        assert b.level == 100.0
        assert b.level_pct == pytest.approx(1.0)
        assert b.is_low is False
        assert b.is_critical is False

    def test_creation_partial_charge(self) -> None:
        b = Battery(capacity=100.0, initial_level=50.0)
        assert b.level == 50.0
        assert b.level_pct == pytest.approx(0.5)

    def test_is_low_threshold(self) -> None:
        b = Battery(capacity=100.0, initial_level=20.0, low_threshold=0.2)
        assert b.is_low is True
        assert b.is_critical is False

    def test_is_critical_threshold(self) -> None:
        b = Battery(capacity=100.0, initial_level=5.0, critical_threshold=0.05)
        assert b.is_critical is True

    def test_recharge_time_default(self) -> None:
        b = Battery(capacity=100.0, initial_level=50.0)
        t = b.recharge_time(target_pct=1.0)
        assert t > 0

    def test_recharge_time_custom_fn(self) -> None:
        def custom_recharge(current: float, target: float) -> float:
            return (target - current) * 0.5

        b = Battery(capacity=100.0, initial_level=60.0, recharge_fn=custom_recharge)
        t = b.recharge_time(target_pct=1.0)
        assert t == pytest.approx(20.0)

    def test_recharge(self) -> None:
        b = Battery(capacity=100.0, initial_level=50.0)
        b.recharge(amount=30.0)
        assert b.level == pytest.approx(80.0)

    def test_recharge_clamps_at_capacity(self) -> None:
        b = Battery(capacity=100.0, initial_level=90.0)
        b.recharge(amount=50.0)
        assert b.level == pytest.approx(100.0)

    def test_recharge_time_already_at_target(self) -> None:
        b = Battery(capacity=100.0, initial_level=100.0)
        t = b.recharge_time(target_pct=1.0)
        assert t == 0.0

    def test_recharge_time_above_target(self) -> None:
        b = Battery(capacity=100.0, initial_level=80.0)
        t = b.recharge_time(target_pct=0.5)
        assert t == 0.0


class TestEstimateEnergy:
    def test_estimate_energy_default_depletion(self) -> None:
        battery = Battery(capacity=100.0)
        result = battery.estimate_energy(distance=10.0, load_weight=5.0, speed=2.0)
        assert result == 10.0

    def test_estimate_energy_custom_depletion(self) -> None:
        def custom_depletion(distance: float, load_weight: float, speed: float) -> float:
            return distance * 0.5 + load_weight * 0.1 + speed * 0.01

        battery = Battery(capacity=100.0, depletion_fn=custom_depletion)
        result = battery.estimate_energy(distance=10.0, load_weight=5.0, speed=2.0)
        assert result == pytest.approx(5.52)


class TestConsume:
    def test_consume_lowers_the_level(self) -> None:
        b = Battery(capacity=100.0)
        b.consume(12.5)
        assert b.level == 87.5

    def test_consume_below_zero_raises_and_leaves_the_level(self) -> None:
        b = Battery(capacity=100.0, initial_level=10.0)
        with pytest.raises(Depleted) as caught:
            b.consume(25.0)
        assert (caught.value.level, caught.value.amount, caught.value.args) == (10.0, 25.0, (10.0, 25.0))
        assert str(caught.value) == "a drain of 25.0 from a level of 10.0 takes the battery below zero"
        assert b.level == 10.0

    @pytest.mark.parametrize(("amount", "level"), [(10.0, 0.0), (10.0 + 1e-13, 0.0), (10.0 + 1e-7, 0.0)])
    def test_consume_to_zero_or_below_by_the_tolerance_leaves_zero(self, amount: float, level: float) -> None:
        b = Battery(capacity=100.0, initial_level=10.0)
        b.consume(amount)
        assert b.level == level

    def test_consume_beyond_the_tolerance_raises(self) -> None:
        b = Battery(capacity=100.0, initial_level=10.0)
        with pytest.raises(Depleted):
            b.consume(10.0 + 2e-7)  # the tolerance is 1e-9 of the capacity, 1e-7 here
        assert b.level == 10.0

    def test_consume_of_nothing_leaves_the_level(self) -> None:
        b = Battery(capacity=100.0, initial_level=40.0)
        b.consume(0.0)
        assert b.level == 40.0

    @pytest.mark.parametrize("amount", [-1.0, -1e-9, float("nan")])
    def test_consume_rejects_a_negative_or_nan_amount(self, amount: float) -> None:
        b = Battery(capacity=100.0)
        with pytest.raises(ValueError, match="consume"):
            b.consume(amount)
        assert b.level == 100.0
