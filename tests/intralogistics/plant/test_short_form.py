"""The short form of the built-in demand (``Profiles.automatic``) and the default of ``concentration_mode``."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

import simulatte.intralogistics.plant as plant
from simulatte.intralogistics.plant import (
    ConfigError,
    DemandConfig,
    Dist,
    PlantConfig,
    Profiles,
    ProfileSpec,
    builtin_demand,
    prepare_demand,
    validate,
)

SIX = (
    "code_shares",
    "pallet_shares",
    "profiles_per_sku_min",
    "profiles_per_sku_max",
    "profile_seed",
    "profile_count",
)
"""The fields ``Profiles.automatic`` writes besides ``profile_mode``."""


def short_plant(**fields: Any) -> PlantConfig:
    """The small reference plant with twelve SKUs drawn from ``Profiles.automatic(**fields)``, orders about every 600
    s."""
    return plant.sr01_config().replace(
        "demand",
        DemandConfig(
            sku_count=12,
            Q=6,
            composition=Profiles.automatic(**fields),
            order_interarrival_time=Dist.exponential(600),
            order_lead_time=Dist.constant(1200),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=600,
        ),
    )


def test_the_short_form_writes_the_documented_values() -> None:
    """The six values of ``examples/plant_reference.py``, the automatic mode, and nothing else."""
    composition = Profiles.automatic()
    assert composition == Profiles(
        profile_count=4,
        profile_mode="automatic",
        code_shares={"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")},
        pallet_shares={"A": Decimal("0.5"), "B": Decimal("0.3"), "C": Decimal("0.2")},
        profiles_per_sku_min=1,
        profiles_per_sku_max=2,
        profile_seed=9960710,
    )
    assert composition.concentration_mode is None and composition.mono_sku_percentage is None
    changed = Profiles.automatic(profile_count=3, profile_seed=7, mono_sku_percentage=30, class_share_ratio=1)
    assert (changed.profile_count, changed.profile_seed) == (3, 7)
    assert (changed.mono_sku_percentage, changed.class_share_ratio) == (30, 1)
    with pytest.raises(TypeError, match=r"^Profiles\.automatic\(\) sets profile_mode to 'automatic'"):
        Profiles.automatic(profile_mode="manual")


def test_the_short_form_names_itself_in_its_errors() -> None:
    """A keyword that is no field of :class:`Profiles` is refused by ``Profiles.automatic``, which names
    itself and not the constructor it calls (``Profiles.__init__``)."""
    unexpected = r"^Profiles\.automatic\(\) got an unexpected keyword argument 'profile_cuont'"
    with pytest.raises(TypeError, match=unexpected + r"; did you mean 'profile_count'\?$"):
        Profiles.automatic(profile_cuont=3)
    with pytest.raises(TypeError, match=r"^Profiles\.automatic\(\) got an unexpected keyword argument 'colour'$"):
        Profiles.automatic(colour="red")


def test_the_short_form_is_given_and_the_rest_default() -> None:
    """The values the constructor writes have origin ``given``; ``concentration_mode``, ``mono_sku_percentage`` and the
    technical parameters are filled by ``with_defaults`` with origin ``default``; the file form keeps both."""
    config = short_plant()
    assert validate(config) == ()
    filled = config.with_defaults()
    base = "demand.composition"
    assert all(filled.origin(f"{base}.{name}") == "given" for name in SIX)
    assert filled.get(f"{base}.concentration_mode") == "simplified"
    assert filled.get(f"{base}.mono_sku_percentage") == 45
    for name in ("concentration_mode", "mono_sku_percentage", "class_share_ratio", "mono_tolerance"):
        assert filled.origin(f"{base}.{name}") == "default"
    assert PlantConfig.from_json(filled.to_json()) == filled


def test_the_short_form_prepares_as_its_long_form() -> None:
    """``prepare_demand`` constructs and calibrates the short form to 45 % in simplified mode, with the profiles
    and the calibration of the same values written out in full."""
    prepared = prepare_demand(short_plant())
    calibration = prepared.report.calibration
    assert calibration is not None
    assert (calibration.mode, calibration.target) == ("simplified", Decimal("0.45"))
    long_form = Profiles(
        profile_count=4,
        profile_mode="automatic",
        code_shares={"A": "0.2", "B": "0.3", "C": "0.5"},
        pallet_shares={"A": "0.5", "B": "0.3", "C": "0.2"},
        profiles_per_sku_min=1,
        profiles_per_sku_max=2,
        profile_seed=9960710,
        concentration_mode="simplified",
        mono_sku_percentage=45,
    )
    written = prepare_demand(short_plant().replace("demand.composition", long_form))
    base = "demand.composition"
    for name in ("profiles", "construction", "calibration"):
        assert prepared.config.get(f"{base}.{name}") == written.config.get(f"{base}.{name}")
    builtin_demand().check(prepared.config)


def test_concentration_mode_defaults_to_simplified() -> None:
    """``concentration_mode`` defaults to ``simplified``: it is a mode of the demand's construction and not a policy,
    so it may have a default. The other five values that automatic mode requires have none and are listed as missing."""
    bare = plant.sr01_config().replace("demand.composition", Profiles(profile_mode="automatic", profile_count=4))
    assert [p.path for p in validate(bare)] == [
        "demand.composition.code_shares",
        "demand.composition.pallet_shares",
        "demand.composition.profile_seed",
        "demand.composition.profiles_per_sku_max",
        "demand.composition.profiles_per_sku_min",
    ]
    assert all(p.rule == "missing_value" for p in validate(bare))
    advanced = short_plant(concentration_mode="advanced").with_defaults()
    assert advanced.origin("demand.composition.concentration_mode") == "given"
    assert advanced.get("demand.composition.mono_sku_percentage") is None


def manual(*alphas: Any, **fields: Any) -> PlantConfig:
    """The small reference plant with two manual profiles over S1 and S2, the first with `alphas[0]`, the second with
    `alphas[1]`."""
    specs = (
        ProfileSpec("p1", ("S1", "S2"), (2, 1), "0.5", alpha=alphas[0]),
        ProfileSpec("p2", ("S2",), (1,), "0.5", alpha=alphas[1]),
    )
    composition = Profiles(profile_count=2, profile_mode="manual", profiles=specs, **fields)
    return plant.sr01_config().replace("demand.composition", composition)


def test_a_given_alpha_needs_the_mode_named() -> None:
    """Manual profiles that give ``alpha`` with no ``concentration_mode`` are refused, since
    the default (simplified) would calibrate them away; the message says how to name the mode."""
    config = manual(3, None)
    problems = validate(config)
    assert [(p.path, p.rule) for p in problems] == [("demand.composition.concentration_mode", "missing_value")]
    assert "'p1'" in problems[0].constraint and "'advanced'" in problems[0].constraint
    with pytest.raises(ConfigError) as refused:
        prepare_demand(config)
    assert [p.rule for p in refused.value.problems] == ["missing_value"]


def test_a_named_mode_or_a_computed_alpha_is_accepted() -> None:
    """With the mode named the given alphas are accepted (simplified calibrates them, advanced uses
    them); the alphas ``prepare_demand`` computes under the default mode are not the user's, so the prepared
    configuration validates, also from its file form; the short form is not concerned."""
    assert validate(manual(3, 1, concentration_mode="simplified")) == ()
    assert validate(manual(3, 1, concentration_mode="advanced")) == ()
    prepared = prepare_demand(manual(None, None, mono_sku_percentage=60)).config
    assert prepared.origin("demand.composition.profiles.0.alpha") == "computed"
    assert validate(prepared) == ()
    assert validate(PlantConfig.from_json(prepared.to_json())) == ()
    builtin_demand().check(prepared)
    automatic = prepare_demand(short_plant()).config
    assert validate(automatic) == ()
    saved = automatic.replace("demand.composition.profile_mode", "manual").with_defaults()
    assert validate(saved) == ()  # the constructed profiles keep their computed alphas in manual mode
    named = validate(saved.replace("demand.composition.profiles.0.alpha", 3))
    assert [p.rule for p in named] == ["missing_value"] and "'P1' give" in named[0].constraint
