"""W98: the reference configurations SR-01 to SR-04 of companion §16 are the package's, with the values the tests
used, and ``FixedComposer`` serves their fixed composition."""

from __future__ import annotations

import hashlib
import random

import pytest

import simulatte.intralogistics.plant as plant
from simulatte.intralogistics.plant import builtin_demand, validate
from tests.intralogistics.plant import support

PINNED = {
    "sr01_config": "05ecfc5ea7c7c1e422bd03c94bb7a53aba290a8059c63f558de8b1a727ae9e64",
    "sr02_config": "7fe29eefed3c3fcfc69fd03890e6581515d58428e15476fa55ea6af0b9159f89",
    "sr03a_config": "4d27048e17824c3ebe07c47926e42033df87c783eeefb4479c6580257eba270f",
    "sr03b_config": "faaddf839f85309cda9b4123529f889878ce903ccbb54ca482dbbcc053ed9028",
    "sr04_config": "d57f77e66b50a5be6b0696ff2be7c1c78944ca91261e1bf30481fd39ec2159a6",
}
"""The ``sha256`` of each reference configuration's file form as the tests defined it before W98 moved it into the
package (``tests/intralogistics/plant/support.py`` at commit da95c5d1)."""


@pytest.mark.parametrize("name", sorted(PINNED))
def test_the_public_reference_configurations_are_the_tests(name: str) -> None:
    """W98: the package's SR-01 to SR-04 are the configurations the tests used, byte for byte, and the tests use
    them."""
    make = getattr(plant, name)
    assert getattr(support, name) is make
    assert hashlib.sha256(make().to_json().encode("utf-8")).hexdigest() == PINNED[name]
    assert validate(make()) == ()


def test_the_fixed_composer_writes_and_serves_its_record() -> None:
    """W98: ``FixedComposer.record`` is SR-01's composition, and the composer returns it for every order."""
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
