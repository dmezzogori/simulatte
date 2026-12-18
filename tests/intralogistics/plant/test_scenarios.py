"""The reference configurations (``sr01_config()`` to ``sr04_config()``) are part of the package and keep their
values, and ``FixedComposer`` serves their fixed composition."""

from __future__ import annotations

import hashlib
import random
from decimal import Decimal

import pytest

import simulatte.intralogistics.plant as plant
from simulatte.intralogistics.plant import builtin_demand, validate
from tests.intralogistics.plant import support

PINNED = {
    "sr01_config": "f2b1b1cad4b2bcf87f860ab084c9492c09e6f5b79fa624c809b8eae88e204b29",
    "sr02_config": "b5e07ad831f542c23c41fb965675427a1928945a82be277923797ecfbf8e9edb",
    "sr03a_config": "1347c5205ed6be718ab5a18df24500794d3502b74f3fa203d6d0b229bf7b2882",
    "sr03b_config": "0f757f493db071aaa5c7dce70e4c96e8f5424b2bf44fd0938d95dbf6ca938d02",
    "sr04_config": "fd703f10569a1eb140bae4418f83ad6bcaf21708768e8e882c190b236605a277",
}
"""The ``sha256`` of each reference configuration's file form. The plant's tests take their expected numbers from
these configurations, so a change of one value must show here."""

POINT_PINNED = {
    "sr01_config": "05ecfc5ea7c7c1e422bd03c94bb7a53aba290a8059c63f558de8b1a727ae9e64",
    "sr02_config": "7fe29eefed3c3fcfc69fd03890e6581515d58428e15476fa55ea6af0b9159f89",
    "sr03a_config": "4d27048e17824c3ebe07c47926e42033df87c783eeefb4479c6580257eba270f",
    "sr03b_config": "faaddf839f85309cda9b4123529f889878ce903ccbb54ca482dbbcc053ed9028",
    "sr04_config": "d57f77e66b50a5be6b0696ff2be7c1c78944ca91261e1bf30481fd39ec2159a6",
}
"""The ``sha256`` of each reference configuration's file form with point vehicles (``support.POINT_VEHICLES``): the
configurations whose vehicles have no length, gap or width and pass at no cost."""


@pytest.mark.parametrize("name", sorted(PINNED))
def test_the_public_reference_configurations_are_the_tests(name: str) -> None:
    """Each reference configuration of the package has its pinned file form, byte for byte, validates, and is the
    function the tests' helpers use."""
    make = getattr(plant, name)
    assert getattr(support, name) is make
    assert hashlib.sha256(make().to_json().encode("utf-8")).hexdigest() == PINNED[name]
    assert validate(make()) == ()


@pytest.mark.parametrize("name", sorted(PINNED))
def test_the_reference_vehicles_have_a_body_and_pass_slowly(name: str) -> None:
    """Every reference configuration has the same vehicle in its three fleets, 2 m long, 0.8 m wide with a gap of 0.5 m,
    passes at 0.5 m/s, and validates with no warning: 2.5 m of length and gap is exactly the distance from a line or
    a dock to its junction."""
    config = getattr(plant, name)()
    for fleet in "ABC":
        v = getattr(config.fleets, fleet)
        assert (v.vehicle_length, v.vehicle_width, v.min_gap) == (2, Decimal("0.8"), Decimal("0.5")), fleet
    assert config.network.passing_speed == Decimal("0.5")
    assert validate(config) == ()


@pytest.mark.parametrize("name", sorted(POINT_PINNED))
def test_point_vehicles_restore_the_configurations_of_point_vehicles(name: str) -> None:
    """With ``POINT_VEHICLES`` each reference configuration has the file form of the same plant with point vehicles,
    byte for byte."""
    point = getattr(plant, name)().with_overrides(support.POINT_VEHICLES)
    assert hashlib.sha256(point.to_json().encode("utf-8")).hexdigest() == POINT_PINNED[name]
    assert validate(point) == ()


def test_the_fixed_composer_writes_and_serves_its_record() -> None:
    """``FixedComposer.record`` writes the small reference plant's composition, and the composer returns it for every
    order."""
    record = plant.FixedComposer.record(("S1", 4), ("S2", 2))
    assert record == plant.sr01_config().demand.composition
    assert (record.identity, record.version) == (plant.FixedComposer.identity, plant.FixedComposer.version)
    builtin_demand(composer=plant.FixedComposer()).check(plant.sr01_config())
    for sequence in (1, 2):
        composition = plant.FixedComposer().compose(
            skus=("S1", "S2"),
            Q=6,
            sequence=sequence,
            issue=600.0 * sequence,
            parameters=record.parameters,
            rng=random.Random(0),
        )
        assert composition == [["S1", 4], ["S2", 2]]
