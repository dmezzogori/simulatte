"""The plant configuration: conversion of numbers, defaults, paths and the JSON form."""

from __future__ import annotations

import dataclasses
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from simulatte.intralogistics.plant import config as cfg
from simulatte.intralogistics.plant import sr01_config, sr02_config, sr03a_config, sr03b_config, sr04_config
from simulatte.intralogistics.plant.config import (
    CalibrationRecord,
    ConstructionRecord,
    CustomComposer,
    DemandConfig,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    ProductionConfig,
    Profiles,
    ProfileSpec,
    RunConfig,
    SkuRecord,
    VehicleConfig,
    WarehouseConfig,
)
from simulatte.intralogistics.plant.sizing import size
from simulatte.intralogistics.plant.validation import validate
from tests.intralogistics.plant.support import POINT_VEHICLES, fixed_composer, sr01_sizing_base


def empty() -> PlantConfig:
    return PlantConfig(
        DemandConfig(),
        ProductionConfig(),
        DockConfig(),
        WarehouseConfig(),
        NetworkConfig(),
        FleetsConfig(VehicleConfig(), VehicleConfig(), VehicleConfig()),
        EnergyConfig(),
        RunConfig(),
    )


def profiles_config() -> PlantConfig:
    calibration = CalibrationRecord(
        mode="simplified",
        target=Decimal("0.45"),
        bases=(Decimal("1.5"), Decimal("0.3")),
        interval=(Decimal("0.000001"), Decimal("1000000")),
        ends=(Decimal("0.9"), Decimal("0.1")),
        iterations=((Decimal("1"), Decimal("0.5")), (Decimal("0.5"), Decimal("0.44"))),
        sigma=Decimal("0.7"),
        error=None,
        expected_mono=Decimal("0.4500001"),
        fingerprint="sha256:00ff",
    )
    construction = ConstructionRecord(
        classes={"1": "A", "2": "B"},
        ranks={"1": 1, "2": 1},
        targets={"1": "1/3", "2": "0.25"},
        requested_code_shares={"A": "0.5", "B": "0.5"},
        effective_code_shares={"A": "1/2", "B": "1/2"},
        degrees={"1": 2, "2": 1},
        attempts=3,
        seed=11,
    )
    composition = Profiles(
        profile_count=2,
        profile_mode="manual",
        profiles=(
            ProfileSpec("p1", ("1", "2"), (Decimal("2"), Decimal("1")), Decimal("0.5"), alpha=Decimal("3")),
            ProfileSpec("p2", ("2",), (Decimal("1"),), Decimal("0.5")),
        ),
        code_shares={"A": "0.2", "B": 0.3, "C": 0.5},
        concentration_mode="simplified",
        mono_sku_percentage=45,
        calibration=calibration,
        construction=construction,
    )
    return sr01_config().replace("demand.composition", composition)


# --- decimal numbers keep their text ----------------------------------------------------------------------------


def test_decimal_tokens_round_trip() -> None:
    config = sr01_config()
    text = config.to_json()
    assert PlantConfig.from_json(text) == config
    assert PlantConfig.from_json(text).to_json() == text
    assert text.endswith("}\n")
    assert '"pallet_side_1": 0.8,' in text
    assert '"pallet_side_2": 1.2,' in text
    assert '"g_s": 0.8,' in text
    assert "0.8000000000000000444" not in text

    config = config.replace("network.d_1", 13.6).replace("network.d_2", Decimal("0.80")).replace("network.d_3", 0.1)
    config = config.replace("warehouse.l_cross_aisles", 0.1 + 0.2)
    text = config.to_json()
    assert '"d_1": 13.6,' in text
    assert '"d_2": 0.80,' in text
    assert '"d_3": 0.1,' in text
    assert '"l_cross_aisles": 0.30000000000000004,' in text
    back = PlantConfig.from_json(text)
    assert back.get("network.d_2").as_tuple() == Decimal("0.80").as_tuple()
    assert back.to_json() == text
    assert exact_of(back.get("warehouse.l_cross_aisles")) != Fraction(3, 10)


def exact_of(value: Decimal) -> Fraction:
    return Fraction(value)


def test_json_layout_is_sorted_two_space_indented_and_numbers_stay_numbers() -> None:
    text = sr01_config().to_json()
    assert text.startswith('{\n  "demand": {\n')
    data = json.loads(text)
    assert list(data) == sorted(data)
    assert data["schema"] == "simulatte.plant-config"
    assert data["version"] == 1
    assert data["run"]["seed"] == 20261129
    assert data["demand"]["composition"] == {
        "type": "custom",
        "identity": "fixed",
        "version": "1",
        "parameters": {"composition": [["S1", 4], ["S2", 2]]},
    }
    assert data["demand"]["skus"] == [{"id": "S1"}, {"id": "S2"}]
    assert data["origins"] == {}
    assert data["network"]["congestion"] is True
    assert "null" not in text


def test_a_decimal_written_in_exponent_form_keeps_its_text() -> None:
    config = empty().with_defaults()
    text = config.to_json()
    assert '"mono_tolerance"' not in text  # composition is absent
    config = config.replace("run.warm_up", Decimal("1E+3")).replace("energy.E_max", Decimal("1E-8"))
    text = config.to_json()
    assert '"warm_up": 1E+3' in text
    assert '"E_max": 1E-8' in text
    assert PlantConfig.from_json(text) == config


# --- reference plants ---------------------------------------------------------------------------------------------


def test_every_reference_plant_builds_and_round_trips() -> None:
    for build in (sr01_config, sr02_config, sr03a_config, sr03b_config, sr04_config, sr01_sizing_base):
        config = build()
        assert PlantConfig.from_json(config.to_json()) == config


def test_the_reference_plants_hold_their_documented_values() -> None:
    sr01 = sr01_config()
    assert sr01.get("run.seed") == 20261129
    assert sr01.get("demand.Q") == 6
    assert sr01.get("production.k") == Decimal(1200)
    assert sr01.get("fleets.A.v_lift_loaded") == Decimal("0.5")
    assert sr01.get("fleets.C.v_lift_loaded") is None
    assert sr01.get("warehouse.pallet_side_2") == Decimal("1.2")
    assert sr01.get("network.parking_capacity.C") == 1
    assert sr01.origins == {}

    assert sr02_config().get("energy.charging_rate") == Decimal("0.001")
    assert sr02_config().get("energy.battery") == "active"

    sr03a = sr03a_config()
    assert (sr03a.get("warehouse.warehouse_layout"), sr03a.get("warehouse.n_cross_aisles")) == ("transverse", 1)
    assert (sr03a.get("production.N_lines"), sr03a.get("docks.N_docks"), sr03a.get("docks.staging_areas_by_dock")) == (
        3,
        2,
        1,
    )
    assert sr03a.get("fleets.management_AB") == "shared"
    assert sr03b_config().get("docks.N_docks") == 9
    assert sr03b_config().replace("docks.N_docks", 2) == sr03a

    sr04 = sr04_config()
    assert sr04.get("demand.composition").parameters == {"composition": [["S1", 22], ["S2", 11]]}
    assert sr04.get("demand.order_lead_time").mean == 259200
    assert (sr04.get("run.replication_count"), sr04.get("run.seed")) == (3, 20261129)
    assert (sr04.get("warehouse.N_x"), sr04.get("warehouse.N_y"), sr04.get("warehouse.n_levels")) == (10, 4, 4)


def test_the_sizing_base_has_no_count_and_keeps_k() -> None:
    base = sr01_sizing_base()
    counts = (
        "production.N_lines",
        "docks.N_docks",
        "warehouse.N_x",
        "warehouse.N_y",
        "fleets.N_A",
        "fleets.N_B",
        "fleets.N_C",
        "network.parking_capacity.A",
    )
    assert [base.get(p) for p in counts] == [None] * len(counts)
    assert base.get("production.k") == 1200
    assert base.get("warehouse.search_radius") == 0
    assert base.get("warehouse.aspect_ratio") == Decimal("0.5")
    assert base.get("warehouse.target_occupancy") == Decimal("0.8")


# --- conversion ---------------------------------------------------------------------------------------------------


def test_numbers_are_converted_at_construction() -> None:
    config = WarehouseConfig(n_levels=4, pallet_side_1=0.1)
    assert config.pallet_side_1 == Decimal("0.1")
    assert str(config.pallet_side_1) == "0.1"
    assert type(config.n_levels) is int

    reals = WarehouseConfig(
        pallet_side_1=3,
        pallet_side_2="1.20",
        pallet_height=Fraction(3, 2),
        beam_height=Decimal("0.10"),
        upright_thickness=1e-8,
    )
    assert reals.pallet_side_1 == Decimal(3) and str(reals.pallet_side_1) == "3"
    assert str(reals.pallet_side_2) == "1.20"
    assert str(reals.pallet_height) == "1.5"
    assert str(reals.beam_height) == "0.10"
    assert str(reals.upright_thickness) == "1E-8"


def test_values_that_conversion_cannot_correct_are_kept_for_validation() -> None:
    config = WarehouseConfig(
        N_x=True, N_y=2.5, n_levels="4", search_radius=Fraction(1, 2), rack_span_positions=Decimal("2.5")
    )
    assert config.N_x is True
    assert config.N_y == 2.5
    assert config.n_levels == "4"
    assert config.search_radius == Fraction(1, 2)
    assert config.rack_span_positions == Decimal("2.5")
    real = WarehouseConfig(
        pallet_side_1=True, pallet_side_2=[1], l_cross_aisles=Decimal("NaN"), pallet_height=float("inf")
    )
    assert real.pallet_side_1 is True
    assert real.pallet_side_2 == [1]
    assert real.l_cross_aisles.is_nan()
    assert real.pallet_height == Decimal("Infinity")
    assert WarehouseConfig(N_x=Decimal("NaN")).N_x.is_nan()  # ty: ignore[unresolved-attribute]
    assert WarehouseConfig(N_x=float("nan")).N_x != WarehouseConfig(N_x=float("nan")).N_x


def test_a_count_that_is_not_an_int_is_kept_even_when_integral() -> None:
    config = WarehouseConfig(rack_span_positions=Decimal("3.0"), N_x=3.0, N_y=Fraction(4, 2), n_levels=Decimal(3))
    assert type(config.rack_span_positions) is Decimal and str(config.rack_span_positions) == "3.0"
    assert type(config.N_x) is float
    assert type(config.N_y) is Fraction
    assert type(config.n_levels) is Decimal

    kept = sr01_config().replace("production.N_lines", Decimal("3.0")).replace("warehouse.N_x", 3.0)
    back = PlantConfig.from_json(kept.to_json())
    assert back == kept
    assert type(back.get("production.N_lines")) is Decimal and str(back.get("production.N_lines")) == "3.0"
    assert '"N_lines": 3.0' in kept.to_json()
    with pytest.raises(TypeError, match="Fraction"):
        sr01_config().replace("production.N_lines", Fraction(4, 2)).to_json()
    from_json = PlantConfig.from_json(sr01_config().to_json().replace('"N_lines": 1', '"N_lines": 3.0'))
    assert type(from_json.get("production.N_lines")) is Decimal
    assert type(PlantConfig.from_json(sr01_config().to_json()).get("production.N_lines")) is int


def test_conversion_refuses_what_it_cannot_represent() -> None:
    with pytest.raises(ValueError, match="1/3"):
        WarehouseConfig(pallet_side_1=Fraction(1, 3))
    with pytest.raises(ValueError, match="'1e'"):
        WarehouseConfig(pallet_side_1="1e")


def test_free_form_parameters_are_normalised_to_json_values() -> None:
    composer = CustomComposer("x", "1", {"a": (1, 2.5), "b": {"c": 0.1}, "d": None})
    assert composer.parameters == {"a": [1, Decimal("2.5")], "b": {"c": Decimal("0.1")}, "d": None}
    config = sr01_config().replace("demand.composition", composer)
    text = config.to_json()
    assert '"d": null' in text
    assert PlantConfig.from_json(text) == config


def test_records_are_frozen_values() -> None:
    config = sr01_config()
    with pytest.raises(dataclasses.FrozenInstanceError):
        config.demand = DemandConfig()  # ty: ignore[invalid-assignment]
    maps = config.network.parking_capacity
    assert dict(maps) == {"A": 1, "B": 1, "C": 1}
    assert sr01_config() == config


def test_maps_per_fleet_always_hold_the_three_keys() -> None:
    assert dict(NetworkConfig().parking_capacity) == {"A": None, "B": None, "C": None}
    fleets = FleetsConfig(VehicleConfig(), VehicleConfig(), VehicleConfig(), fleet_utilization={"C": 0.5})
    assert dict(fleets.fleet_utilization) == {"A": None, "B": None, "C": Decimal("0.5")}
    assert list(fleets.fleet_availability) == ["A", "B", "C"]
    assert NetworkConfig(parking_capacity=3).parking_capacity == 3  # ty: ignore[invalid-argument-type]


# --- distributions ------------------------------------------------------------------------------------------------


def test_distributions_hold_form_and_parameters_and_compute_their_mean() -> None:
    assert Dist.uniform(5, 10).mean == Fraction(15, 2)
    assert Dist.gamma(2, 3).mean == 6
    assert Dist.exponential(3600).mean == 3600
    assert Dist.constant("0.5").mean == Fraction(1, 2)
    assert Dist.triangular(0, 3, 6).mean == 3
    assert Dist.exponential(3600).lower is None
    assert Dist.gamma(2, 3).lower is None
    assert Dist.constant(-4).lower == -4
    assert Dist.uniform("0.1", 2).lower == Fraction(1, 10)
    assert Dist.triangular(1, 2, 3).lower == 1
    assert Dist.uniform(5, 10).params == {"min": Decimal(5), "max": Decimal(10)}
    assert Dist.uniform(5, 10) == Dist("uniform", {"min": 5.0, "max": Decimal("10")})
    assert Dist.uniform(5, 5).form == "uniform"  # no check here: validation rejects it


def test_a_distribution_of_an_unknown_form_has_no_mean() -> None:
    other = Dist("weibull", {"shape": 1})  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="weibull"):
        other.mean
    assert other.lower is None


# --- defaults and origins -----------------------------------------------------------------------------------------


def test_with_defaults_fills_the_defaults_and_lists_them() -> None:
    config = sr01_config().with_defaults()
    assert config.get("demand.loading_time_allowance") == Decimal(600)  # given, stays
    assert config.get("production.k_initial") == Decimal(86400)
    assert config.get("production.max_iterations_k") == 100
    assert config.get("run.warm_up") == 0  # given, stays
    assert config.get("run.observation_duration") == 3600  # given, stays
    assert config.get("run.replication_count") == 1  # given, stays
    assert config.get("network.cross_aisle_capacity") == 2
    assert config.get("energy.initial_charge") == 1
    assert config.get("energy.battery") == "inactive"
    assert config.origin("production.k_initial") == "default"
    assert config.origin("network.cross_aisle_capacity") == "default"
    assert config.origin("energy.initial_charge") == "default"
    assert config.origin("run.warm_up") == "given"
    assert config.origins == {
        "production.k_initial": "default",
        "production.max_iterations_k": "default",
        "network.cross_aisle_capacity": "default",
        "energy.initial_charge": "default",
    }
    assert config.to_dict()["origins"] == dict(config.origins)
    assert PlantConfig.from_json(config.to_json()) == config
    assert config.with_defaults() == config


def test_the_passing_speed_and_the_vehicle_width_are_optional_and_have_no_default() -> None:
    """Neither is written while absent, neither is filled by the defaults, and a given value survives a round trip."""
    config = sr01_config().with_overrides(POINT_VEHICLES)
    data = json.loads(config.to_json())
    assert "passing_speed" not in data["network"]
    assert all("vehicle_width" not in data["fleets"][f] for f in "ABC")
    filled = config.with_defaults()
    assert filled.network.passing_speed is None and filled.fleets.A.vehicle_width is None
    given = config.with_overrides({"network.passing_speed": "0.5", "fleets.A.vehicle_width": "0.8"})
    assert given.with_defaults().get("network.passing_speed") == Decimal("0.5")
    data = json.loads(given.to_json())
    assert data["network"]["passing_speed"] == 0.5 and data["fleets"]["A"]["vehicle_width"] == 0.8
    assert "vehicle_width" not in data["fleets"]["B"]
    back = PlantConfig.from_json(given.to_json())
    assert back == given and back.to_json() == given.to_json()
    assert (back.get("network.passing_speed"), back.get("fleets.A.vehicle_width")) == (Decimal("0.5"), Decimal("0.8"))


def test_a_field_given_equal_to_its_default_stays_given() -> None:
    config = sr01_config().replace("production.k_initial", 86400).with_defaults()
    assert config.origin("production.k_initial") == "given"
    assert "production.k_initial" not in config.origins


def test_with_defaults_of_an_empty_configuration() -> None:
    config = empty().with_defaults()
    assert config.demand.sku_count == 100
    assert [s.id for s in config.demand.skus or ()] == [str(i) for i in range(1, 101)]
    assert config.origin("demand.skus") == "default"
    assert config.demand.order_interarrival_time == Dist.exponential(3600)
    assert config.demand.order_lead_time == Dist.uniform(172800, 345600)
    assert config.demand.arrival_deviation == Dist.constant(0)
    assert config.demand.Q == 33
    assert config.demand.loading_time_allowance == 7200
    assert config.demand.composition is None
    assert config.production.N_lines is None and config.production.k is None  # sized or required, never defaulted
    assert config.fleets.N_A is None and config.docks.N_docks is None
    assert config.production.pallet_production_time == 5
    assert config.docks.g_s == Decimal("0.8")
    assert config.warehouse.n_levels == 4
    assert config.warehouse.pallet_front == Decimal("0.8")
    assert config.warehouse.warehouse_layout is None and config.warehouse.aspect_ratio is None
    assert (config.network.d_1, config.network.d_2, config.network.d_3) == (5, 5, 5)
    assert config.network.interface_movements == "orthogonal"
    assert (config.network.node_capacity, config.network.cross_aisle_capacity, config.network.congestion) == (
        1,
        2,
        True,
    )
    assert dict(config.network.parking_capacity) == {"A": None, "B": None, "C": None}
    assert config.fleets.A.vehicle_length == 0 and config.fleets.C.min_gap == 0
    assert config.fleets.A.v_loaded is None
    assert dict(config.fleets.fleet_utilization) == {"A": 1, "B": 1, "C": 1}
    assert dict(config.fleets.fleet_availability) == {"A": 1, "B": 1, "C": 1}
    assert config.fleets.management_AB is None
    assert config.energy.battery == "inactive" and config.energy.E_max is None
    assert (config.run.warm_up, config.run.observation_duration, config.run.replication_count) == (604800, 2592000, 10)
    assert config.run.seed is None
    assert all(config.origin(p) == "default" for p in config.origins)
    assert config.origin("demand.Q") == "default"


def test_defaults_that_depend_on_other_fields() -> None:
    longitudinal = sr01_config().replace("warehouse.aspect_ratio", None).with_defaults()
    assert longitudinal.get("warehouse.aspect_ratio") == Decimal("1.5")
    transverse = sr03a_config().replace("warehouse.aspect_ratio", None).with_defaults()
    assert transverse.get("warehouse.aspect_ratio") == 1

    counts = sr03a_config().replace("network.parking_capacity.B", None).replace("fleets.N_B", 5).with_defaults()
    assert counts.get("network.parking_capacity.B") == 5
    assert counts.origin("network.parking_capacity.B") == "default"
    assert counts.origin("network.parking_capacity.A") == "given"
    unsized = sr01_sizing_base().with_defaults()
    assert unsized.get("network.parking_capacity.A") is None

    explicit = sr01_config().replace("demand.sku_count", None).with_defaults()
    assert explicit.get("demand.sku_count") is None  # the SKUs are given: their count is not defaulted
    assert len(explicit.get("demand.skus")) == 2
    assert sr01_config().replace("demand.skus", None).replace("demand.sku_count", 3).with_defaults().get(
        "demand.skus"
    ) == (
        SkuRecord("1"),
        SkuRecord("2"),
        SkuRecord("3"),
    )
    assert (
        sr01_config().replace("demand.skus", None).replace("demand.sku_count", 0).with_defaults().get("demand.skus")
        is None
    )
    assert (
        sr01_config().replace("demand.skus", None).replace("demand.sku_count", True).with_defaults().get("demand.skus")
        is None
    )


def round_trip(config: PlantConfig) -> PlantConfig:
    read = PlantConfig.from_json(config.to_json())
    assert read == config
    return read


def test_a_dependent_default_follows_a_changed_sku_count() -> None:
    """``skus`` defaulted from ``sku_count`` follows a new count, after a JSON round trip; a list
    given by hand is never touched, and a count defaulted beside a given list is dropped."""
    defaulted = round_trip(sr01_config().replace("demand.skus", None).replace("demand.sku_count", 4).with_defaults())
    assert [s.id for s in defaulted.get("demand.skus")] == ["1", "2", "3", "4"]
    changed = defaulted.with_overrides({"demand__sku_count": 2})
    assert changed.get("demand.skus") == (SkuRecord("1"), SkuRecord("2"))
    assert (changed.origin("demand.skus"), changed.origin("demand.sku_count")) == ("default", "given")
    assert changed.with_defaults() == changed
    assert validate(changed) == ()

    both = round_trip(sr01_config().replace("demand.skus", None).replace("demand.sku_count", None).with_defaults())
    assert (both.get("demand.sku_count"), len(both.get("demand.skus"))) == (100, 100)
    listed = both.with_overrides({"demand__skus": (SkuRecord("S1"), SkuRecord("S2"), SkuRecord("S3"))})
    assert listed.get("demand.sku_count") is None and "demand.sku_count" not in listed.origins
    assert listed.with_defaults().get("demand.sku_count") is None
    assert validate(listed) == ()

    given = sr01_config().with_defaults().with_overrides({"demand__sku_count": 3})
    assert [s.id for s in given.get("demand.skus")] == ["S1", "S2"]  # given by hand: kept, and validation says so
    assert [p.path for p in validate(given)] == ["demand.sku_count"]


def test_a_dependent_default_follows_a_changed_vehicle_count() -> None:
    """A parking capacity defaulted from ``N_f`` follows a new count, also on the sizer's output read back from JSON; a
    capacity given by hand is kept, and validation then names it (a parking area holds the vehicles placed there)."""
    base = sr01_sizing_base()
    sized = size(base)
    assert sized.config is not None
    read = round_trip(sized.config)
    assert (read.get("network.parking_capacity.A"), read.origin("network.parking_capacity.A")) == (1, "default")
    changed = read.with_overrides({"fleets__N_A": 2})
    assert (changed.get("network.parking_capacity.A"), changed.origin("network.parking_capacity.A")) == (2, "default")
    assert changed.get("network.parking_capacity.B") == 1
    assert validate(changed) == ()
    cleared = read.replace("fleets.N_A", None)
    assert cleared.get("network.parking_capacity.A") is None
    assert "network.parking_capacity.A" not in cleared.origins

    by_hand = read.with_overrides({"network__parking_capacity__A": 1, "fleets__N_A": 2})
    assert by_hand.get("network.parking_capacity.A") == 1
    assert [(p.path, p.rule) for p in validate(by_hand)] == [("network.parking_capacity.A", "parking_capacity")]


def test_a_dependent_default_follows_a_changed_layout() -> None:
    """``aspect_ratio`` defaulted from ``warehouse_layout`` follows a new layout, after a JSON
    round trip; ``mono_sku_percentage`` follows the concentration mode; a value given by hand is kept."""
    defaulted = round_trip(sr01_config().replace("warehouse.aspect_ratio", None).with_defaults())
    assert defaulted.get("warehouse.aspect_ratio") == Decimal("1.5")
    turned = defaulted.with_overrides({"warehouse__warehouse_layout": "transverse"})
    assert (turned.get("warehouse.aspect_ratio"), turned.origin("warehouse.aspect_ratio")) == (1, "default")
    unset = defaulted.replace("warehouse.warehouse_layout", None)
    assert unset.get("warehouse.aspect_ratio") is None and "warehouse.aspect_ratio" not in unset.origins
    kept = sr01_config().with_overrides({"warehouse__warehouse_layout": "transverse"})
    assert kept.get("warehouse.aspect_ratio") == sr01_config().get("warehouse.aspect_ratio")

    simplified = sr01_config().replace("demand.composition", Profiles(concentration_mode="simplified")).with_defaults()
    advanced = simplified.replace("demand.composition.concentration_mode", "advanced")
    assert advanced.get("demand.composition.mono_sku_percentage") is None
    back = advanced.replace("demand.composition.concentration_mode", "simplified")
    assert back.get("demand.composition.mono_sku_percentage") is None  # replace fills nothing that was absent
    assert back.with_defaults().get("demand.composition.mono_sku_percentage") == Decimal(45)


def test_with_defaults_recomputes_a_stale_dependent_default_read_from_json() -> None:
    """A file edited by hand may hold a dependent default that no longer follows its source; ``with_defaults``
    treats it as absent and computes it again, and leaves a given value alone."""
    data = json.loads(
        sr01_config().replace("demand.skus", None).replace("demand.sku_count", 4).with_defaults().to_json()
    )
    data["demand"]["sku_count"] = 2
    stale = PlantConfig.from_dict(data)
    assert len(stale.get("demand.skus")) == 4
    fresh = stale.with_defaults()
    assert [s.id for s in fresh.get("demand.skus")] == ["1", "2"]
    assert fresh.origin("demand.skus") == "default"


def test_defaults_of_the_composition_by_profiles() -> None:
    simplified = sr01_config().replace("demand.composition", Profiles(concentration_mode="simplified")).with_defaults()
    got = simplified.get("demand.composition")
    assert got.mono_sku_percentage == 45
    assert (got.class_share_ratio, got.max_profile_attempts, got.share_split_concentration) == (2, 500, 2)
    assert (got.base_alpha_min, got.base_alpha_max) == (Decimal("0.3"), 15)
    assert (got.scale_alpha_min, got.scale_alpha_max) == (Decimal("1E-6"), 1000000)
    assert (got.max_iterations_alpha, got.mono_tolerance) == (100, Decimal("1E-8"))
    assert simplified.origin("demand.composition.mono_tolerance") == "default"
    assert PlantConfig.from_json(simplified.to_json()) == simplified

    advanced = sr01_config().replace("demand.composition", Profiles(concentration_mode="advanced")).with_defaults()
    assert advanced.get("demand.composition.mono_sku_percentage") is None
    assert advanced.get("demand.composition.class_share_ratio") == 2
    other = sr01_config().replace("demand.composition", Profiles()).with_defaults()  # simplified by default
    assert other.get("demand.composition.concentration_mode") == "simplified"
    assert other.origin("demand.composition.concentration_mode") == "default"
    assert other.get("demand.composition.mono_sku_percentage") == 45
    custom = sr01_config().with_defaults()
    assert not any(p.startswith("demand.composition") for p in custom.origins)


# --- paths --------------------------------------------------------------------------------------------------------


def test_get_and_replace_by_dotted_path() -> None:
    config = sr01_config()
    assert config.get("fleets.A.v_loaded") == 1
    assert config.get("network.parking_capacity.B") == 1
    assert config.get("demand.skus.1.id") == "S2"
    assert config.get("demand.order_lead_time.params.value") == 1200
    assert config.get("demand.composition.parameters.composition") == [["S1", 4], ["S2", 2]]

    changed = config.replace("fleets.A.v_loaded", 2).replace("network.parking_capacity.B", 3)
    changed = changed.replace("demand.skus.0.id", "X")
    assert changed.get("fleets.A.v_loaded") == Decimal(2)
    assert changed.get("network.parking_capacity.B") == 3
    assert changed.get("demand.skus.0") == SkuRecord("X")
    assert config.get("fleets.A.v_loaded") == 1  # the original is unchanged
    assert (
        changed.replace("fleets.A.v_loaded", 1)
        .replace("network.parking_capacity.B", 1)
        .replace("demand.skus.0.id", "S1")
        == config
    )

    for bad in (
        "fleets.D",
        "fleets.A.speed",
        "demand.skus.2",
        "demand.skus.x",
        "demand.skus.-1",
        "network.parking_capacity.D",
        "demand.composition.profile_count",
        "demand.sku_count.x",
        "demand.arrival_deviation.params.min",
        "",
    ):
        with pytest.raises(KeyError):
            config.get(bad)
        with pytest.raises(KeyError):
            config.replace(bad, 1)
    with pytest.raises(KeyError):
        sr01_config().replace("demand.composition", None).replace("demand.composition.profile_count", 3)
    with pytest.raises(KeyError):
        config.replace("origins.x", "default")


def test_replace_records_the_origin_and_forgets_those_below_it() -> None:
    config = sr01_config().with_defaults()
    assert config.origin("production.k_initial") == "default"
    computed = config.replace("production.N_lines", 4, origin="computed")
    assert computed.origin("production.N_lines") == "computed"
    assert computed.get("production.N_lines") == 4
    assert computed.replace("production.N_lines", 5).origin("production.N_lines") == "given"
    assert "production.N_lines" not in computed.replace("production.N_lines", 5).origins

    below = sr01_config().replace("network.parking_capacity.A", 4, origin="default")
    assert below.origin("network.parking_capacity.A") == "default"
    assert below.replace("network.parking_capacity", {"A": 1, "B": 1, "C": 1}).origins == {}
    assert below.replace("network.parking_capacity.B", 2).origin("network.parking_capacity.A") == "default"


def test_a_part_has_the_origin_of_the_value_around_it_until_it_is_given() -> None:
    config = sr01_config().replace("demand.skus", (SkuRecord("a", "A"), SkuRecord("b")), origin="computed")
    assert config.origin("demand.skus.0.id") == config.origin("demand.skus.1") == "computed"
    assert config.origin("demand") == "given"

    edited = config.replace("demand.skus.0.id", "mine")
    assert edited.origins == {"demand.skus.0.sku_class": "computed", "demand.skus.1": "computed"}
    assert (
        edited.origin("demand.skus.0.id") == edited.origin("demand.skus.0") == edited.origin("demand.skus") == "given"
    )
    assert edited.origin("demand.skus.1.id") == "computed"
    assert PlantConfig.from_json(edited.to_json()) == edited

    # A part keeps an entry of its own when a value around it loses its entry.
    nested = config.replace("demand.skus.1.id", "c", origin="default")
    assert nested.origin("demand.skus.1.id") == "default" and nested.origin("demand.skus.1") == "computed"
    assert nested.replace("demand.skus.0", SkuRecord("d")).origins == {
        "demand.skus.1.id": "default",
        "demand.skus.1": "computed",
    }


def test_a_value_given_inside_a_default_is_kept_when_the_defaults_are_filled_again() -> None:
    config = sr01_config().with_overrides({"demand.skus": None, "demand.sku_count": 3}).with_defaults()
    edited = config.replace("demand.skus.0.id", "mine")
    assert [sku.id for sku in edited.with_defaults().get("demand.skus")] == ["mine", "2", "3"]
    assert edited.origin("demand.skus.0.id") == "given" and edited.origin("demand.skus.1") == "default"


def test_a_part_whose_key_has_a_dot_gets_no_entry() -> None:
    """No path names it, so a file with such an entry could not be read."""
    composition = CustomComposer("mine", "1", {"x": 1, "y": 2, "sku.7": 3})
    config = sr01_config().replace("demand.composition", composition, origin="computed")
    edited = config.replace("demand.composition.parameters.x", 5)
    assert edited.origin("demand.composition.parameters.y") == "computed"
    assert PlantConfig.from_json(edited.to_json()) == edited


def test_with_overrides_accepts_dotted_and_double_underscore_names() -> None:
    config = sr01_config()
    underscore = config.with_overrides({"fleets__N_A": 2})
    dotted = config.with_overrides({"fleets.N_A": 2})
    assert underscore == dotted
    assert underscore.get("fleets.N_A") == 2
    assert underscore.get("fleets.N_B") == 1  # nothing else changes
    deep = config.with_overrides({"fleets__A__v_loaded": 3, "demand__order_lead_time": Dist.constant(5), "run.seed": 1})
    assert deep.get("fleets.A.v_loaded") == 3
    assert deep.get("demand.order_lead_time") == Dist.constant(5)
    assert deep.get("run.seed") == 1
    assert deep.origins == {}
    assert config.with_overrides({}) == config
    with pytest.raises(KeyError):
        config.with_overrides({"fleets__N_D": 2})
    with pytest.raises(KeyError):
        config.with_overrides({"fleets.N_A": 2, "nowhere": 1})


def test_a_changed_count_leaves_every_other_count_alone() -> None:
    config = sr01_config().with_defaults()
    changed = config.with_overrides({"warehouse__N_x": 5})
    differing = [
        f"{section.name}.{f.name}"
        for section in dataclasses.fields(config)
        if section.name != "origins"
        for f in dataclasses.fields(getattr(config, section.name))
        if getattr(getattr(config, section.name), f.name) != getattr(getattr(changed, section.name), f.name)
    ]
    assert differing == ["warehouse.N_x"]


# --- JSON ---------------------------------------------------------------------------------------------------------


def test_profiles_with_their_records_round_trip_unchanged() -> None:
    config = profiles_config()
    text = config.to_json()
    back = PlantConfig.from_json(text)
    assert back == config
    assert back.to_json() == text
    composition = back.get("demand.composition")
    assert isinstance(composition, Profiles)
    assert composition.profiles[0] == ProfileSpec(
        "p1", ("1", "2"), (Decimal(2), Decimal(1)), Decimal("0.5"), Decimal(3)
    )
    assert composition.calibration == config.get("demand.composition.calibration")
    assert composition.calibration.error is None
    assert composition.calibration.iterations[1] == (Decimal("0.5"), Decimal("0.44"))
    assert composition.construction.targets == {"1": "1/3", "2": "0.25"}
    assert composition.construction.ranks == {"1": 1, "2": 1}
    assert composition.code_shares == {"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")}
    data = json.loads(text)
    assert data["demand"]["composition"]["type"] == "profiles"
    assert "error" not in data["demand"]["composition"]["calibration"]


def test_a_sku_class_is_written_as_class() -> None:
    config = sr01_config().replace("demand.skus", (SkuRecord("S1", "A", 7), SkuRecord("S2")))
    data = json.loads(config.to_json())
    assert data["demand"]["skus"] == [{"id": "S1", "class": "A", "pallet_production_time": 7}, {"id": "S2"}]
    assert PlantConfig.from_dict(config.to_dict()) == config
    assert PlantConfig.from_json(config.to_json()).get("demand.skus.0.sku_class") == "A"


def test_origins_are_written_and_read() -> None:
    config = sr01_config().with_defaults().replace("production.N_lines", 2, origin="computed")
    data = json.loads(config.to_json())
    assert data["origins"]["production.N_lines"] == "computed"
    assert data["origins"]["production.k_initial"] == "default"
    back = PlantConfig.from_json(config.to_json())
    assert back.origins == config.origins
    plain = PlantConfig.from_dict(sr01_config().to_dict())
    assert plain.origins == {}  # nothing is recorded as a default on reading


def mutate(path: tuple[Any, ...], value: Any, *, delete: bool = False) -> dict[str, Any]:
    data = json.loads(sr01_config().to_json())
    node = data
    for key in path[:-1]:
        node = node[key]
    if delete:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return data


def test_from_json_refuses_unknown_keys_and_wrong_schema_or_version() -> None:
    cases = [
        (("extra",), 1, "extra"),
        (("demand", "extra"), 1, "extra"),
        (("fleets", "A", "speed"), 1, "speed"),
        (("demand", "order_lead_time", "mean"), 1, "mean"),
        (("demand", "skus", 0, "colour"), "red", "colour"),
        (("demand", "composition", "extra"), 1, "extra"),
        (("network", "parking_capacity", "D"), 1, "D"),
        (("fleets", "fleet_utilization", "D"), 1, "D"),
    ]
    for path, value, name in cases:
        data = mutate(path, value)
        with pytest.raises(ValueError, match=name):
            PlantConfig.from_json(json.dumps(data))
    for path, value in ((("schema",), "other"), (("version",), 2), (("version",), True), (("version",), "1")):
        with pytest.raises(ValueError, match=r"schema|version"):
            PlantConfig.from_json(json.dumps(mutate(path, value)))
    with pytest.raises(ValueError, match="schema"):
        PlantConfig.from_json(json.dumps(mutate(("schema",), None, delete=True)))


def test_from_json_refuses_malformed_documents() -> None:
    bad: list[tuple[Any, str]] = [
        ([], "expected an object"),
        ({"schema": "simulatte.plant-config", "version": 1, "demand": []}, "demand"),
        (mutate(("origins",), []), "origins"),
        (mutate(("origins",), {"production.k": "given"}), "default"),
        (mutate(("origins",), {"nowhere.x": "default"}), "nowhere"),
        (mutate(("demand", "order_lead_time", "form"), None, delete=True), "form"),
        (mutate(("demand", "order_lead_time", "form"), ["constant"]), "form"),
        (mutate(("demand", "order_lead_time", "form"), {}), "form"),
        (mutate(("demand", "order_lead_time"), []), "expected an object"),
        (mutate(("demand", "skus"), {}), "expected a list"),
        (mutate(("demand", "skus", 0), 3), "expected an object"),
        (mutate(("demand", "composition", "type"), "other"), "type"),
        (mutate(("demand", "composition", "type"), ["custom"]), "type"),
        (mutate(("demand", "composition", "type"), {}), "type"),
        (mutate(("demand", "composition", "type"), None, delete=True), "type"),
        (mutate(("demand", "composition"), 3), "type"),
        (mutate(("network", "parking_capacity"), []), "expected an object"),
        (mutate(("fleets", "A"), 3), "expected an object"),
        (mutate(("demand", "composition", "parameters"), None, delete=True), "parameters"),
    ]
    for data, message in bad:
        with pytest.raises(ValueError, match=message):
            PlantConfig.from_dict(data) if isinstance(data, dict) else PlantConfig.from_dict(data)  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="NaN"):
        PlantConfig.from_json(sr01_config().to_json().replace('"seed": 20261129', '"seed": NaN'))
    with pytest.raises(ValueError):
        PlantConfig.from_json("not json")


def test_from_dict_reads_absent_sections_and_records_as_empty() -> None:
    config = PlantConfig.from_dict({"schema": "simulatte.plant-config", "version": 1})
    assert config == empty()
    assert PlantConfig.from_dict(
        {"schema": "simulatte.plant-config", "version": 1, "fleets": {"A": {"v_loaded": 2}}}
    ).get("fleets.A.v_loaded") == Decimal(2)


def test_a_distribution_of_an_unknown_form_survives_reading_for_validation_to_reject() -> None:
    data = mutate(("demand", "order_lead_time"), {"form": "weibull", "shape": 2, "scale": 3})
    config = PlantConfig.from_dict(data)
    assert config.get("demand.order_lead_time") == Dist("weibull", {"shape": 2, "scale": 3})  # ty: ignore[invalid-argument-type]
    assert PlantConfig.from_json(config.to_json()) == config
    assert CalibrationRecord(
        "simplified", None, (), (Decimal(1),), (Decimal(1), Decimal(2)), (), None, None, Decimal(0), "x"
    ).interval == (Decimal(1),)


def test_records_with_required_fields_say_which_is_missing() -> None:
    config = profiles_config()
    data = json.loads(config.to_json())
    del data["demand"]["composition"]["calibration"]["bases"]
    with pytest.raises(ValueError, match="bases"):
        PlantConfig.from_dict(data)
    data = json.loads(config.to_json())
    del data["demand"]["composition"]["profiles"][0]["id"]
    with pytest.raises(ValueError, match="id"):
        PlantConfig.from_dict(data)
    data = json.loads(config.to_json())
    data["demand"]["composition"]["calibration"]["interval"] = [1]
    with pytest.raises(ValueError, match="2 items"):
        PlantConfig.from_dict(data)


def test_numbers_in_a_dictionary_may_be_given_in_python_form() -> None:
    data = sr01_config().to_dict()
    data["run"]["seed"] = 5
    data["warehouse"]["pallet_side_1"] = 0.1
    config = PlantConfig.from_dict(data)
    assert str(config.get("warehouse.pallet_side_1")) == "0.1"
    assert config.to_dict()["warehouse"]["pallet_side_1"] == Decimal("0.1")
    assert PlantConfig.from_dict(config.to_dict()) == config


def test_to_json_refuses_numbers_that_json_cannot_write() -> None:
    config = sr01_config().replace("warehouse.pallet_side_1", Decimal("NaN"))
    with pytest.raises(ValueError, match="NaN"):
        config.to_json()
    with pytest.raises(TypeError, match="object"):
        cfg._dump(object())
    assert cfg._dump(1.5) == "1.5"
    assert cfg._dump([]) == "[]"
    assert (
        cfg._dump({"b": [1, None, True, False], "a": "x"})
        == '{\n  "a": "x",\n  "b": [\n    1,\n    null,\n    true,\n    false\n  ]\n}'
    )


def test_read_and_write_files(tmp_path: Path) -> None:
    config = sr01_config().with_defaults()
    target = tmp_path / "plant.json"
    config.write(target)
    assert target.read_text(encoding="utf-8") == config.to_json()
    assert PlantConfig.read(target) == config
    assert PlantConfig.read(str(target)) == config
    config.write(str(tmp_path / "again.json"))
    assert (tmp_path / "again.json").read_bytes() == target.read_bytes()


def test_constants_of_the_dock_and_staging_tables() -> None:
    assert cfg.L_STAGING == cfg.TRUCK_BED_LENGTH == Decimal("13.6")
    assert cfg.STAGING_WIDTH == cfg.TRUCK_BED_WIDTH == Decimal("2.4")
    assert (cfg.TRUCK_CAPACITY, cfg.STAGING_ROWS, cfg.STAGING_COLUMNS, cfg.BACKBONE_CAPACITY) == (33, 3, 11, 2)
    assert cfg.STAGING_ROWS * cfg.STAGING_COLUMNS == cfg.TRUCK_CAPACITY
    assert fixed_composer(("S1", 1)).parameters == {"composition": [["S1", 1]]}
