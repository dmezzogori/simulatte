"""The demand report of the built-in generator: expected values, their ranking, notices and warnings, and the comparison
with an observed summary."""

from __future__ import annotations

import json
import math
from decimal import Decimal

import pytest

from simulatte.intralogistics.plant import (
    PlantConfig,
    Profiles,
    ProfileSpec,
    SkuRecord,
    build_plant,
    builtin_demand,
    observed_summary,
    plant_environment,
    prepare_demand,
)
from tests.intralogistics.plant.support import FixedComposer, checked_run, idle_controller, sr01_config

SKUS = (
    SkuRecord("S0", sku_class="A"),
    SkuRecord("S1", sku_class="A"),
    SkuRecord("S2", sku_class="B"),
    SkuRecord("S3", sku_class="B"),
    SkuRecord("S4", sku_class="C"),
)
CLASSES = {record.id: record.sku_class for record in SKUS}


def zero_and_absent_config() -> PlantConfig:
    """Manual profiles in advanced mode, every ``alpha`` 1: the singleton {S1} with probability 0.5, {S2, S3}
    with 0.5 and weights (1, 1e-9), {S0} with probability 0; S4 in no profile; classes given."""
    one = Decimal(1)
    profiles = (
        ProfileSpec("P1", ("S1",), (one,), Decimal("0.5"), one),
        ProfileSpec("P2", ("S2", "S3"), (one, Decimal("1e-9")), Decimal("0.5"), one),
        ProfileSpec("P3", ("S0",), (one,), Decimal(0), one),
    )
    composition = Profiles(profile_count=3, profile_mode="manual", profiles=profiles, concentration_mode="advanced")
    return sr01_config().with_overrides({"demand.skus": SKUS, "demand.sku_count": 5, "demand.composition": composition})


def test_zero_and_absent_skus() -> None:
    """S0 (only in a profile of probability 0) and S4 (in none) have share and presence 0, mean when
    present None and a notice; S3 keeps its positive expected values, and in a five-order trace in which it never
    appears its observed count is 0 and its observed mean None; every class is unchanged."""
    prepared = prepare_demand(zero_and_absent_config())
    report = prepared.report
    lines = {line.sku: line for line in report.expected.skus}
    assert list(lines) == ["S0", "S1", "S2", "S3", "S4"]
    for sku in ("S0", "S4"):
        assert (lines[sku].share, lines[sku].presence, lines[sku].mean_when_present) == (0.0, 0.0, None)
    assert lines["S3"].share > 0 and lines["S3"].presence > 0 and lines["S3"].mean_when_present is not None
    assert lines["S1"].share == 0.5 and lines["S1"].presence == 0.5 and lines["S1"].mean_when_present == 6.0
    inactive = [problem for problem in report.notices if problem.rule == "absent_sku"]
    assert [(problem.path, problem.severity) for problem in inactive] == [
        ("demand.skus.0", "notice"),
        ("demand.skus.4", "notice"),
    ]
    assert {line.sku: line.sku_class for line in report.expected.skus} == CLASSES
    assert [sku for sku, _, _ in report.ranking] == ["S1", "S2", "S3", "S0", "S4"]
    assert [(sku, c) for sku, c, _ in report.ranking] == [(sku, CLASSES[sku]) for sku in ("S1", "S2", "S3", "S0", "S4")]
    overlaps = [problem for problem in report.notices if problem.rule == "class_share_order"]
    assert len(overlaps) == 2 and "class A" in overlaps[0].constraint and "class B" in overlaps[0].constraint
    assert "class C" in overlaps[1].constraint
    assert report.deviations == () and report.warnings == () and report.construction is None
    assert report.calibration is not None and report.calibration.mode == "advanced"
    assert prepared.config.origin("demand.composition.calibration") == "computed"
    assert prepared.config.demand.composition.profiles == zero_and_absent_config().demand.composition.profiles  # type: ignore[union-attr]

    config = prepared.config.replace("run.seed", 9960660)
    plant = build_plant(plant_environment(config), config, controller=idle_controller(), demand=builtin_demand())
    checked_run(plant, steps=10_000)()
    orders = plant.demand_trace.orders
    assert len(orders) == 5
    observed = observed_summary(orders, SKUS)
    seen = {line.sku: line for line in observed.skus}
    assert (seen["S3"].count, seen["S3"].presence, seen["S3"].mean_when_present) == (0, 0.0, None)
    assert {line.sku: line.sku_class for line in observed.skus} == CLASSES

    rows = report.versus(observed)
    by_key = {(row["kind"], row["key"]): row for row in rows}
    assert [key for key in by_key if key[0] == "sku"] == [("sku", sku) for sku in lines]
    assert [key for key in by_key if key[0] == "class"] == [("class", "A"), ("class", "B"), ("class", "C")]
    assert [key for key in by_key if key[0] == "mono"] == [("mono", "mono")]
    s3 = by_key[("sku", "S3")]
    assert s3["expected_share"] == lines["S3"].share and s3["observed_share"] == 0.0
    assert s3["expected_mean_when_present"] == lines["S3"].mean_when_present
    assert s3["observed_mean_when_present"] is None and s3["observed_count"] == 0
    assert by_key[("sku", "S0")]["expected_mean_when_present"] is None
    assert by_key[("mono", "mono")]["expected_share"] == report.expected.mono_share
    assert by_key[("mono", "mono")]["observed_share"] == observed.mono_share
    assert by_key[("class", "A")]["expected_share"] == report.expected.class_shares["A"]

    data = report.to_dict()
    assert json.loads(json.dumps(data, allow_nan=False)) == data
    assert [line["sku"] for line in data["expected"]["skus"]] == list(lines)
    assert data["calibration"]["mode"] == "advanced" and data["construction"] is None


def test_a_report_for_a_composer_carries_only_observed_values() -> None:
    """A custom composer that declares no probabilities: the configuration is returned unchanged and the report
    has no expected values, only a notice; against an observed summary its rows hold the observed values alone."""
    config = sr01_config()
    prepared = prepare_demand(config, composer=FixedComposer())
    assert prepared.config == config
    report = prepared.report
    assert report.expected.skus == () and report.ranking == () and report.deviations == ()
    assert [(problem.rule, problem.severity) for problem in report.notices] == [("absent_sku", "notice")]
    assert math.isnan(report.expected.mono_share)
    skus = config.demand.skus
    assert skus is not None
    observed = observed_summary([], skus)
    rows = report.versus(observed)
    assert [row["key"] for row in rows] == ["S1", "S2", "mono"]
    for row in rows:
        assert all(row[name] is None for name in row if name.startswith("expected_"))
        assert all(name in row for name in ("observed_share",))
    data = report.to_dict()
    assert json.loads(json.dumps(data, allow_nan=False)) == data
    assert data["expected"]["mono_share"] is None and data["calibration"] is None


def test_the_notice_of_overlapping_classes_needs_two_classes() -> None:
    """The notices of overlapping classes compare classes: with SKUs that have no class, or a single class, there are
    none."""
    one = Decimal(1)
    composition = Profiles(
        profile_count=1,
        profile_mode="manual",
        profiles=(ProfileSpec("P1", ("S1", "S2"), (one, one), one, one),),
        concentration_mode="advanced",
    )
    for skus in ((SkuRecord("S1"), SkuRecord("S2")), (SkuRecord("S1", sku_class="A"), SkuRecord("S2"))):
        config = sr01_config().with_overrides({"demand.skus": skus, "demand.composition": composition})
        report = prepare_demand(config).report
        assert report.notices == () and report.ranking == (("S1", skus[0].sku_class, 0.5), ("S2", None, 0.5))


def test_shares_within_the_tolerance_are_tied_for_the_notice() -> None:
    """The notice of overlapping classes counts ties, and two shares within the tolerance of the shares' sums (1e-12,
    absolute and relative) are tied: a class A
    share above a class B share by about 5e-14 still gives the notice; by 1e-6 it does not. No draw is made."""
    for weight, notices in (("1.0000000000001", 1), ("1.000001", 0)):
        composition = Profiles(
            profile_count=1,
            profile_mode="manual",
            profiles=(ProfileSpec("P1", ("S1", "S2"), (Decimal(weight), Decimal(1)), Decimal(1), Decimal(1)),),
            concentration_mode="advanced",
        )
        skus = (SkuRecord("S1", sku_class="A"), SkuRecord("S2", sku_class="B"))
        config = sr01_config().with_overrides({"demand.skus": skus, "demand.composition": composition})
        report = prepare_demand(config).report
        assert report.expected.skus[0].share > report.expected.skus[1].share
        assert [p.rule for p in report.notices] == ["class_share_order"] * notices


def test_the_ranking_orders_a_tie_by_master_order() -> None:
    """The ranking is by exact expected share, and two shares within the tolerance of 1e-12 are tied and keep master
    order: S2 above S1 by about 5e-14 ranks after it; by 1e-6, before it. No draw is made."""
    for weight, ranked in (("1.0000000000001", ["S1", "S2"]), ("1.000001", ["S2", "S1"])):
        composition = Profiles(
            profile_count=1,
            profile_mode="manual",
            profiles=(ProfileSpec("P1", ("S1", "S2"), (Decimal(1), Decimal(weight)), Decimal(1), Decimal(1)),),
            concentration_mode="advanced",
        )
        skus = (SkuRecord("S1", sku_class="A"), SkuRecord("S2", sku_class="A"))
        config = sr01_config().with_overrides({"demand.skus": skus, "demand.composition": composition})
        report = prepare_demand(config).report
        assert report.expected.skus[1].share > report.expected.skus[0].share
        assert [sku for sku, _, _ in report.ranking] == ranked


def test_prepare_demand_refuses_what_it_cannot_prepare() -> None:
    from simulatte.intralogistics.plant import ConfigError

    config = sr01_config()
    with pytest.raises(ConfigError, match="custom_composer"):
        prepare_demand(config)  # a custom record and no composer
    with pytest.raises(ConfigError, match="custom_composer"):
        prepare_demand(zero_and_absent_config(), composer=FixedComposer())
    with pytest.raises(ConfigError, match="missing_composition"):
        prepare_demand(config.replace("demand.composition", None))
    no_alpha = zero_and_absent_config().replace("demand.composition.profiles.0.alpha", None)
    with pytest.raises(
        ConfigError, match="missing_value"
    ):  # validate's own error for an advanced profile without alpha
        prepare_demand(no_alpha)
