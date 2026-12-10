"""The sizer of the plant, in exact fractions, and its report (companion S-01 to S-42, AC-24, AC-50)."""

from __future__ import annotations

import ast
import json
import math
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from simulatte.intralogistics.plant import geometry, sizing
from simulatte.intralogistics.plant.config import Dist, PlantConfig, SkuRecord
from simulatte.intralogistics.plant.geometry import WarehouseDimensions, docks_height
from simulatte.intralogistics.plant.sizing import (
    Candidate,
    DemandSummary,
    Iteration,
    SizingReport,
    Targets,
    size,
)
from simulatte.intralogistics.plant.validation import ConfigError
from tests.intralogistics.plant.support import sr01_config, sr01_cycling_base, sr01_sizing_base, sr04_config

F = Fraction
COUNT_PATHS = {
    "N_docks": "docks.N_docks",
    "N_x": "warehouse.N_x",
    "N_y": "warehouse.N_y",
    "N_lines": "production.N_lines",
    "N_A": "fleets.N_A",
    "N_B": "fleets.N_B",
    "N_C": "fleets.N_C",
}


def run(config: PlantConfig, **shares: Any) -> SizingReport:
    demand = DemandSummary.from_config(config, pallet_shares=shares or None)
    return size(demand, Targets.from_config(config), config)


def k_names(report: SizingReport) -> set[str]:
    return {name for name in report.values if name in ("k", "k_estimated", "k_reference", "margin_k")}


# ---------------------------------------------------------------------------------------------------------------------
# The reference scenarios


SR01_SIZING = {
    "T": 600,
    "lambda_p": F(1, 100),
    "t_prod": 5,
    "d_transverse": 2,
    "d_C_outbound": F(103, 5),
    "d_C_return": F(103, 5),
    "t_cycle_C": F(246, 5),
    "t_dock_nominal": F(1476, 5),
    "N_docks_auto": 1,
    "Y_docks": F(28, 5),
    "warehouse_coverage": 12,
    "required_capacity": 15,
    "unit_module_capacity": 12,
    "module_count": 2,
    "capacity": 24,
    "l_x": F(29, 10),
    "l_y": F(28, 5),
    "estimate_N_x_squared": F(224, 29),
    "estimate_N_x_floor": 2,
    "estimate_N_x_ceil": 3,
    "estimate_N_y_squared": F(29, 56),
    "estimate_N_y_floor": 0,
    "estimate_N_y_ceil": 1,
    "X_warehouse": F(59, 10),
    "Y_warehouse": F(28, 5),
    "Y_layout": F(28, 5),
    "level_height_0": 0,
    "level_height_1": F(17, 10),
    "h": F(17, 20),
    "d_A": F(589, 60),
    "t_line_occupancy": F(1129, 60),
    "N_lines_auto": 1,
    "t_mission_A": F(931, 30),
    "d_B": F(997, 60),
    "t_mission_B": F(1339, 30),
    "t_mission_C": F(766, 15),
    "N_A_auto": 1,
    "N_B_auto": 1,
    "N_C_auto": 1,
    "M": 1,
    "c_Q": 2,
    "T_production_A": F(1081, 5),
    "T_B_preliminary": F(1339, 5),
    "T_B": F(1339, 5),
    "k_reference": 484,
    "k_estimated": 484,
    "k": 1200,
    "margin_k": 716,
}
"""§16.1 "Worked sizing": every value the sizer reports for ``sr01_sizing_base()``, exactly (AC-42 reuses them)."""


def test_sr01_worked_sizing() -> None:
    report = run(sr01_sizing_base())
    expected = SR01_SIZING
    assert report.ok, report.errors
    assert dict(report.values) == {name: F(value) for name, value in expected.items()}
    assert all(type(v) is Fraction for v in report.values.values())
    assert report.candidates == (Candidate(2, 1, 24, True), Candidate(3, 1, 36, True))
    assert report.k_mode == "given"
    assert report.iterations == ()
    assert dict(report.utilizations) == {
        "lines": F(1129, 6000),
        "A": F(931, 3000),
        "B": F(1339, 3000),
        "C": F(383, 750),
        "docks": F(123, 250),
        "staging": F(623, 500),
    }
    # SR-01 keeps its staging areas saturated (1.246, §16.1), which S-42 warns about; nothing else is warned.
    assert [(p.rule, p.path, p.value) for p in report.warnings] == [("S-42", "utilizations.staging", "1.246")]
    config = report.config
    assert config is not None
    for name, path in COUNT_PATHS.items():
        assert config.get(path) == {"N_x": 2, "N_y": 1}.get(name, 1)
        assert type(config.get(path)) is int
        assert config.origin(path) == "computed"
    assert config.origin("production.k") == "given"
    # The parking areas take the computed vehicle counts (§2.6), so that the builder never reads None.
    for fleet in "ABC":
        assert config.get(f"network.parking_capacity.{fleet}") == 1
        assert config.origin(f"network.parking_capacity.{fleet}") == "default"
    # The targets are written back as given, keeping their decimal text.
    assert str(config.warehouse.target_occupancy) == "0.8"
    assert config.origin("warehouse.target_occupancy") == "given"
    assert report.inputs["warehouse.pallet_side_2"] == "1.2"
    assert report.inputs["demand.T"] == "600"
    assert report.inputs["production.k"] == "1200"


def test_sizing_carries_the_non_errors_of_validate_into_its_warnings() -> None:
    """G-36: a transverse base under congestion with ``cross_aisle_capacity`` 1 sizes, and the warning of ``validate``
    is in the report beside the sizer's own."""
    base = sr01_sizing_base().with_overrides(
        {"warehouse.warehouse_layout": "transverse", "network.cross_aisle_capacity": 1}
    )
    report = run(base)
    assert report.ok
    (warning,) = [p for p in report.warnings if p.rule == "G-36"]
    assert (warning.path, warning.severity) == ("network.cross_aisle_capacity", "warning")
    assert {p.rule for p in run(sr01_sizing_base()).warnings} == {"S-42"}


def test_ac50_sr01_from_decimal_text_and_the_float_control(monkeypatch: pytest.MonkeyPatch) -> None:
    from_floats = sr01_sizing_base()
    from_text = PlantConfig.from_json(from_floats.to_json())
    assert from_text == from_floats
    for base in (from_text, from_floats):
        report = run(base)
        assert report.values["k_reference"] == Fraction(484)
        assert report.values["k_estimated"] == 484

    # The float sequence of §16.1 and its ceiling.
    h = (1.5 + 0.1 + 0.1) / 2
    a = 2 * (5 + 5.6 / 3 + 5.9 / 2) + 4 + h / 0.5 + h / 0.5 + 4
    b = 2 * (6.8 + 5 + 5.6 / 3 + 5.9 / 2) + 4 + h / 0.5 + h / 0.5 + 4
    k_float = 6 * (5 + a) + 2 * 3 * b
    assert repr(k_float) == "484.00000000000006"
    assert math.ceil(k_float) == 485

    # The same sizer reading every decimal as its binary float, the warehouse dimensions it reads from the geometry
    # included: the test would catch a float sizer.
    monkeypatch.setattr(sizing, "exact", lambda v: Fraction(float(v)))
    monkeypatch.setattr(geometry, "exact", lambda v: Fraction(float(v)))
    report = run(from_text)
    assert report.values["k_estimated"] == 485


def test_sr04_nominal_values() -> None:
    config = sr04_config()
    report = run(config)
    assert report.ok, report.errors
    expected = {
        "lambda_p": F(11, 1200),
        "h": F(51, 20),
        "d_A": F(1621, 60),
        "d_B": F(2029, 60),
        "t_line_occupancy": F(2161, 60),
        "t_mission_A": F(2167, 30),
        "t_mission_B": F(515, 6),
        "t_mission_C": F(170, 3),
        "t_cycle_C": F(246, 5),
        "warehouse_coverage": 66,
        "required_capacity": 83,
        "capacity": 960,
        "M": 2,
        "T_production_A": F(39389, 30),
        "T_B": F(5665, 3),
        "T_B_preliminary": F(8755, 6),
        "k_reference": F(32013, 10),
        "k_estimated": 3202,
        "k": 7200,
    }
    assert {name: report.values[name] for name in expected} == {n: F(v) for n, v in expected.items()}
    assert dict(report.utilizations) == {
        "lines": F(23771, 144000),
        "A": F(23837, 72000),
        "B": F(1133, 2880),
        "C": F(187, 720),
        "docks": F(451, 2000),
        "staging": F(2451, 4000),
    }
    assert all(u < F("0.65") for u in report.utilizations.values())
    assert report.k_mode == "given"
    assert report.candidates == ()
    assert report.warnings == ()
    assert report.config is not None
    assert all(report.config.origin(path) == "given" for path in COUNT_PATHS.values())

    estimated = run(config.replace("production.k", None))
    assert estimated.ok, estimated.errors
    assert estimated.k_mode == "estimated_once"
    assert estimated.values["k"] == 3202
    assert estimated.values["margin_k"] == F(3202) - F(32013, 10)
    assert estimated.values["warehouse_coverage"] == F(11, 1200) * 3202
    assert estimated.config is not None
    assert estimated.config.production.k == 3202
    assert estimated.config.origin("production.k") == "computed"


# ---------------------------------------------------------------------------------------------------------------------
# AC-24: the modes of k


def test_ac24_sizing_modes() -> None:
    # (a) k = 0 with the warehouse computed: the warehouse must be given by hand.
    zero = run(sr01_sizing_base().replace("production.k", 0))
    assert zero.config is None
    assert not zero.ok
    [error] = zero.errors
    assert error.rule == "S-20"
    assert "N_x" in error.constraint and "N_y" in error.constraint

    # (b) k given below k_reference: a warning only, the configuration produced with k as given.
    low = run(sr01_config().replace("production.k", 400))
    assert low.ok
    assert low.k_mode == "given"
    [warning] = low.warnings
    assert warning.rule == "S-40"
    assert warning.severity == "warning"
    assert "k below k_reference 484" in warning.constraint
    assert low.config is not None
    assert low.config.production.k == 400
    assert low.values["k"] == 400

    # (c) the iteration cycles: every iteration and the failure, no configuration, no fallback k.
    cycling = run(sr01_cycling_base())
    assert cycling.k_mode == "iterated"
    assert [(it.k_current, it.new_k, it.counts["N_x"], it.counts["N_y"]) for it in cycling.iterations] == [
        (86400, 1702, 18, 5),
        (1702, 926, 2, 1),
        (926, 1062, 1, 1),
        (1062, 926, 2, 1),
    ]
    assert all(type(it.k_current) is Fraction for it in cycling.iterations)
    [error] = cycling.errors
    assert error.rule == "S-32"
    assert "revisits 926" in error.constraint
    assert cycling.config is None
    assert k_names(cycling) == set()
    assert cycling.utilizations == {}
    assert cycling.candidates == ()
    assert "T" in cycling.values and "h" in cycling.values


def test_an_iteration_that_converges_is_reported_with_its_log() -> None:
    report = run(sr01_sizing_base().replace("production.k", None))
    assert report.ok, report.errors
    assert report.k_mode == "iterated"
    last = report.iterations[-1]
    assert last.new_k == last.k_current == report.values["k"]
    assert report.iterations[0].k_current == 86400
    assert isinstance(report.iterations[0], Iteration)
    assert report.config is not None
    assert report.config.production.k == last.new_k
    assert report.config.origin("production.k") == "computed"
    assert report.config.warehouse.N_x == last.counts["N_x"]


def test_an_iteration_stops_at_its_limit() -> None:
    report = run(sr01_cycling_base().replace("production.max_iterations_k", 2))
    assert [it.k_current for it in report.iterations] == [86400, 1702]
    [error] = report.errors
    assert error.rule == "S-32"
    assert "max_iterations_k = 2" in error.constraint
    assert report.config is None


def test_an_iteration_that_finds_no_warehouse_fails() -> None:
    # Three cross aisles need N_x > 3; the second step (k = 1260) searches N_x in {2, 3} only: the geometry is invalid.
    report = run(sr01_cycling_base().replace("warehouse.n_cross_aisles", 3))
    assert report.config is None
    assert [(it.k_current, it.new_k, it.counts["N_x"]) for it in report.iterations] == [(86400, 1260, 18)]
    assert [p.rule for p in report.errors] == ["S-21", "S-32"]
    assert "stopped at k = 1260: no admissible warehouse" in report.errors[1].constraint
    assert "86400 -> 1260" in report.errors[1].constraint
    assert k_names(report) == set()
    assert report.candidates == ()


# ---------------------------------------------------------------------------------------------------------------------
# Warnings and errors (S-40)


def test_a_count_given_by_hand_below_its_estimate_is_kept_and_warned() -> None:
    # An order every 60 s: ten times SR-01's rate, with every count still given by hand.
    config = sr01_config().replace("demand.order_interarrival_time", Dist.constant(60))
    report = run(config)
    assert report.ok
    # The nominal utilisations of this demand are above the threshold too (S-42, below); these are the S-40 ones.
    warned = {p.path: p for p in report.warnings if p.rule == "S-40"}
    assert set(warned) == {
        "docks.N_docks",
        "production.N_lines",
        "fleets.N_A",
        "fleets.N_B",
        "fleets.N_C",
        "warehouse.N_x",
    }
    assert all(p.severity == "warning" for p in report.warnings)
    assert report.values["N_A_auto"] == 4
    assert "N_A_auto = 4" in warned["fleets.N_A"].constraint
    assert "required_capacity 150" in warned["warehouse.N_x"].constraint
    assert report.config is not None
    assert report.config.fleets.N_A == 1
    assert report.config.origin("fleets.N_A") == "given"


def test_w99_a_utilisation_at_or_above_the_threshold_is_warned_with_its_value_and_the_threshold() -> None:
    """S-42: SR-01's staging areas are at 623/500 (§16.1); the warning names the resource, the value, the threshold and
    what the formulas do not guarantee, and changes neither the configuration nor the success of the sizing."""
    report = run(sr01_sizing_base())
    assert report.ok and report.config is not None
    assert sizing.UTILIZATION_WARNING_THRESHOLD == F(17, 20)
    [warning] = report.warnings
    assert (warning.rule, warning.severity, warning.path, warning.value) == (
        "S-42",
        "warning",
        "utilizations.staging",
        "1.246",
    )
    assert "staging areas is 1.246" in warning.constraint
    assert "at or above 0.85" in warning.constraint
    assert "guarantee neither punctuality nor the absence of queues" in warning.constraint
    assert report.config == run(sr01_sizing_base()).config  # a pure function of its inputs
    assert report.config.origin("production.k") == "given"


def test_w99_one_warning_for_each_utilisation_at_or_above_the_threshold_in_the_order_of_s41() -> None:
    """The values of the sized plant that was measured late: C 0.98, docks 0.90, staging 0.91; the others are below."""
    utilizations = {
        "lines": F(1, 5),
        "A": F(66, 100),
        "B": F(61, 100),
        "C": F(49, 50),
        "docks": F(9, 10),
        "staging": F(91, 100),
    }
    warnings = sizing._utilization_warnings(utilizations)
    assert [(p.path, p.value) for p in warnings] == [
        ("utilizations.C", "0.98"),
        ("utilizations.docks", "0.9"),
        ("utilizations.staging", "0.91"),
    ]
    assert all(p.rule == "S-42" and p.severity == "warning" for p in warnings)
    assert "fleet C is 0.98" in warnings[0].constraint and "the docks is 0.9," in warnings[1].constraint
    # A value with no finite decimal text is shown as the ratio and as three digits.
    [third] = sizing._utilization_warnings({"A": F(8, 9)})
    assert third.value == "8/9" and "is 8/9, about 0.889, at or above" in third.constraint


def test_w99_a_utilisation_below_the_threshold_is_not_warned() -> None:
    report = run(sr04_config())
    assert report.ok
    assert max(report.utilizations.values()) < sizing.UTILIZATION_WARNING_THRESHOLD
    assert report.warnings == ()
    assert sizing._utilization_warnings({"A": F(17, 20) - F(1, 1000), "docks": F(0)}) == []


def test_w99_the_boundary_is_at_or_above(monkeypatch: pytest.MonkeyPatch) -> None:
    """A utilisation exactly at the threshold is warned, one a hair below is not (exact fractions, no rounding)."""
    assert [p.value for p in sizing._utilization_warnings({"A": F(17, 20)})] == ["0.85"]
    base = sr01_sizing_base()
    staging = run(base).utilizations["staging"]
    assert staging == F(623, 500)
    monkeypatch.setattr(sizing, "UTILIZATION_WARNING_THRESHOLD", staging)
    assert [p.path for p in run(base).warnings] == ["utilizations.staging"]
    monkeypatch.setattr(sizing, "UTILIZATION_WARNING_THRESHOLD", staging + F(1, 10**9))
    assert run(base).warnings == ()


def test_k_above_l_min_after_sizing_is_an_error() -> None:
    config = sr01_config().with_overrides({"production.k": None, "demand.order_lead_time": Dist.constant(300)})
    report = run(config)
    assert report.values["k"] == 484
    [error] = report.errors
    assert error.rule == "S-33"
    assert "L_min" in error.constraint and "300" in error.constraint
    assert report.config is None


def test_no_admissible_pair_lists_both_intervals() -> None:
    # Radius 0 keeps N_x in {2, 3}, and three cross aisles need N_x > 3: no pair is admissible.
    report = run(sr01_sizing_base().replace("warehouse.n_cross_aisles", 3))
    [error] = report.errors
    assert error.rule == "S-21"
    assert "N_x in [2, 3]" in error.constraint
    assert "N_y in [1, 1]" in error.constraint
    assert report.candidates == (Candidate(2, 1, 24, False), Candidate(3, 1, 36, False))
    assert report.config is None
    assert "X_warehouse" not in report.values


def test_a_wider_search_examines_every_pair_and_takes_the_smallest() -> None:
    report = run(sr01_sizing_base().replace("warehouse.search_radius", 1))
    assert [(c.N_x, c.N_y) for c in report.candidates] == [
        (1, 1),
        (1, 2),
        (2, 1),
        (2, 2),
        (3, 1),
        (3, 2),
        (4, 1),
        (4, 2),
    ]
    assert [c.admissible for c in report.candidates] == [False, True, True, True, True, True, True, True]
    assert report.config is not None
    assert (report.config.warehouse.N_x, report.config.warehouse.N_y) == (1, 2)


def test_a_transverse_warehouse_checks_n_y_against_the_cross_aisles() -> None:
    base = sr01_sizing_base().with_overrides(
        {"warehouse.warehouse_layout": "transverse", "warehouse.aspect_ratio": 1, "warehouse.n_cross_aisles": 1}
    )
    report = run(base)
    assert report.ok, report.errors
    w = WarehouseDimensions.from_config(base)
    assert (w.l_x, w.l_y) == (F(28, 5), F(29, 10))
    # module_count 2: estimate_N_x^2 = 2 x (29/10) / (28/5) = 29/28 and estimate_N_y^2 = 112/29, so both in {1, 2}.
    # (2, 1) has the capacity but N_y = 1 is not above one cross aisle: the span direction of a transverse warehouse.
    assert report.candidates == (
        Candidate(1, 1, 12, False),
        Candidate(1, 2, 24, True),
        Candidate(2, 1, 24, False),
        Candidate(2, 2, 48, True),
    )
    assert report.config is not None
    assert (report.config.warehouse.N_x, report.config.warehouse.N_y) == (1, 2)
    # G-23 transverse: X = N_x x l_x; Y = N_y x l_y + (n + 2) x l_cross_aisles + (n + 1) x s.
    assert report.values["X_warehouse"] == F(28, 5)
    assert report.values["Y_warehouse"] == 2 * F(29, 10) + 3 * 6 + 2 * F(1, 10) == 24


def test_the_warehouse_search_needs_a_radius() -> None:
    for base in (sr01_sizing_base(), sr01_cycling_base()):
        report = run(base.replace("warehouse.search_radius", None))
        [error] = report.errors
        assert (error.path, error.rule) == ("warehouse.search_radius", "X-04")
        assert report.iterations == ()
        assert report.values == {}
    # A given warehouse needs no radius.
    assert run(sr01_config().replace("warehouse.search_radius", None)).ok


def test_an_iteration_from_k_initial_zero_names_s20() -> None:
    report = run(sr01_cycling_base().replace("production.k_initial", 0))
    assert report.iterations == ()
    assert [p.rule for p in report.errors] == ["S-20", "S-32"]
    assert "stopped at k = 0: the required capacity is 0" in report.errors[1].constraint
    assert "(S-20)" in report.errors[1].constraint
    assert "no admissible warehouse" not in report.errors[1].constraint


def test_n_x_and_n_y_are_given_or_computed_together() -> None:
    report = run(sr01_sizing_base().replace("warehouse.N_x", 2))
    [error] = report.errors
    assert (error.path, error.rule) == ("warehouse.N_y", "S-01")
    assert report.config is None
    assert report.values == {}


def test_size_returns_the_validation_errors_without_sizing() -> None:
    base = sr01_sizing_base().with_overrides({"fleets.A.v_loaded": 0, "warehouse.n_levels": True})
    demand = DemandSummary.from_config(sr01_sizing_base())
    report = size(demand, Targets.from_config(sr01_sizing_base()), base)
    assert sorted(p.path for p in report.errors) == ["fleets.A.v_loaded", "warehouse.n_levels"]
    assert report.values == {}
    assert report.config is None
    assert not report.ok


def test_targets_and_demand_out_of_range_are_errors() -> None:
    base = sr01_sizing_base()
    targets = Targets.from_config(base)
    bad = Targets(
        line_utilization=F(0),
        dock_utilization=F(1, 3),
        target_occupancy=F(4, 5),
        fleet_utilization={"A": F(1), "B": F(1), "C": F(1)},
        fleet_availability={"A": F(1), "B": F(1)},
    )
    report = size(DemandSummary.from_config(base), bad, base)
    assert sorted(p.path for p in report.errors) == [
        "docks.dock_utilization",
        "fleets.fleet_availability.C",
        "production.line_utilization",
    ]
    demand = DemandSummary(Q=0, T=F(0), L_min=F(1200), deviation_min=F(0), t_prod=F(5))
    report = size(demand, targets, base)
    assert sorted(p.path for p in report.errors) == ["demand.Q", "demand.T"]


def test_a_demand_whose_q_differs_from_the_configuration_is_an_error() -> None:
    """S-04 (final review): the sizer's ``Q`` is the configuration's; SR-01's base has ``Q`` 6, so a demand of 12
    returns no configuration, and a base that leaves ``Q`` to its default (33) is compared with that."""
    base = sr01_sizing_base()
    targets = Targets.from_config(base)
    demand = DemandSummary.from_config(base)
    twelve = DemandSummary(
        Q=12, T=demand.T, L_min=demand.L_min, deviation_min=demand.deviation_min, t_prod=demand.t_prod
    )
    report = size(twelve, targets, base)
    assert report.config is None
    assert [(p.path, p.value, p.rule) for p in report.errors] == [("demand.Q", "12", "S-04")]
    assert "Q (12)" in report.errors[0].constraint and "demand.Q (6, given by hand)" in report.errors[0].constraint
    defaulted = base.replace("demand.Q", None)
    report = size(twelve, targets, defaulted)
    assert [(p.path, p.rule) for p in report.errors] == [("demand.Q", "S-04")]
    assert "demand.Q (33, a default)" in report.errors[0].constraint
    assert size(demand, targets, base).config is not None


def test_targets_keep_their_origin_unless_they_differ() -> None:
    """X-10: a target the base omitted and that equals its default stays a default; one given stays given."""
    base = sr01_sizing_base().with_overrides(
        {
            "warehouse.target_occupancy": None,
            "docks.dock_utilization": None,
            "fleets.fleet_availability": {"A": 1},
        }
    )
    report = run(base)
    assert report.config is not None
    for path in (
        "warehouse.target_occupancy",
        "docks.dock_utilization",
        "fleets.fleet_availability.B",
        "fleets.fleet_availability.C",
    ):
        assert report.config.origin(path) == "default", path
    assert report.config.warehouse.target_occupancy == F(4, 5)
    assert report.config.origin("fleets.fleet_availability.A") == "given"
    assert report.config.origin("production.line_utilization") == "given"


def test_targets_differing_from_the_configuration_are_written_back_as_given() -> None:
    base = sr01_sizing_base().replace("fleets.fleet_utilization.B", None)
    targets = Targets.from_config(base)
    changed = Targets(
        line_utilization=F(1, 2),
        dock_utilization=targets.dock_utilization,
        target_occupancy=targets.target_occupancy,
        fleet_utilization=targets.fleet_utilization,
        fleet_availability=targets.fleet_availability,
    )
    report = size(DemandSummary.from_config(base), changed, base)
    assert report.config is not None
    assert str(report.config.production.line_utilization) == "0.5"
    assert report.config.origin("production.line_utilization") == "given"
    assert report.config.fleets.fleet_utilization["B"] == 1
    assert report.config.origin("fleets.fleet_utilization.B") == "default"
    assert report.inputs["production.line_utilization"] == "0.5"


def test_a_sized_configuration_sized_again_names_the_origin_of_what_it_keeps() -> None:
    """P3-D5: a count or ``k`` present in the configuration is kept whatever its origin; the S-40 warnings say it was
    computed, not given by hand."""
    first = run(sr01_sizing_base().replace("production.k", None))
    assert first.config is not None
    again = first.config.with_overrides(
        {"demand.order_interarrival_time": Dist.constant(60), "fleets.A.v_loaded": "0.5"}
    )
    report = run(again)
    assert report.k_mode == "given"
    warned = {p.path: p.constraint for p in report.warnings if p.rule == "S-40"}
    assert {"production.k", "warehouse.N_x", "docks.N_docks", "fleets.N_A"} <= set(warned)
    for path, text in warned.items():
        assert "computed by an earlier sizing" in text, path
        assert "given by hand" not in text, path
    assert report.config is not None
    assert report.config.production.k == first.config.production.k
    assert report.config.origin("production.k") == "computed"
    assert report.config.origin("fleets.N_A") == "computed"


def test_distinct_parameters_per_fleet_with_mixed_counts() -> None:
    """S-10 to S-30 by hand with every fleet parameter distinct, one area per dock (p = 1), ``safety_factor_k`` 1.5,
    and ``N_docks``, ``N_A``, ``N_C`` computed beside ``N_x``, ``N_y``, ``N_lines``, ``N_B`` given."""
    config = sr01_config().with_overrides(
        {
            "fleets.A.v_loaded": 2,
            "fleets.A.v_unloaded": 1,
            "fleets.A.t_pickup_base": 3,
            "fleets.A.t_dropoff_base": 5,
            "fleets.A.v_lift_loaded": "0.5",
            "fleets.A.v_lift_unloaded": "0.25",
            "fleets.A.v_descent_loaded": "0.2",
            "fleets.A.v_descent_unloaded": "0.4",
            "fleets.B.v_loaded": "1.6",
            "fleets.B.v_unloaded": "0.8",
            "fleets.B.t_pickup_base": 6,
            "fleets.B.t_dropoff_base": 2,
            "fleets.B.v_lift_loaded": "0.1",
            "fleets.B.v_lift_unloaded": "0.85",
            "fleets.B.v_descent_loaded": "0.34",
            "fleets.B.v_descent_unloaded": "0.17",
            "fleets.C.v_loaded": "0.5",
            "fleets.C.v_unloaded": "2.5",
            "fleets.C.t_pickup_base": 7,
            "fleets.C.t_dropoff_base": 1,
            "docks.staging_areas_by_dock": 1,
            "production.safety_factor_k": "1.5",
            "demand.order_interarrival_time": Dist.constant(120),
            "docks.N_docks": None,
            "fleets.N_A": None,
            "fleets.N_C": None,
        }
    )
    report = run(config)
    assert report.ok, report.errors

    # The companion's formulas, by hand.
    Q, T, t_prod, k = 6, F(120), F(5), F(1200)
    lambda_p = Q / T
    h = (F("1.5") + F("0.1") + F("0.1")) * (2 - 1) / 2  # S-22, n_levels 2
    d_transverse = F("2.4") / 2  # S-10, p = 1: no g_s
    d_C = F("13.6") / 2 + 5 + d_transverse + F("13.6") / 2
    t_cycle_C = 7 + d_C / F("0.5") + 1 + d_C / F("2.5")  # pick-up C, loaded C, drop-off C, unloaded C
    t_dock_nominal = Q * t_cycle_C
    N_docks = math.ceil(t_dock_nominal / T)
    Y_docks = N_docks * F("2.4") + (N_docks - 1) * F("0.8")  # S-11, p = 1
    X_warehouse, Y_warehouse = 2 * F("2.9") + F("0.1"), 1 * F("5.6")  # G-23, given pair (2, 1)
    Y_layout = max(Y_warehouse, Y_docks)  # G-24
    d_A = 5 + Y_warehouse / 3 + X_warehouse / 2
    t_line_occupancy = t_prod + d_A / 1 + 3  # unloaded A, pick-up A
    # loaded A, unloaded A, pick-up A, lift loaded A, descent unloaded A, drop-off A
    t_mission_A = d_A / 2 + d_A / 1 + 3 + h / F("0.5") + h / F("0.4") + 5
    d_B = F("13.6") / 2 + 5 + Y_layout / 3 + X_warehouse / 2
    # unloaded B, loaded B, pick-up B, lift unloaded B, descent loaded B, drop-off B
    t_mission_B = d_B / F("0.8") + d_B / F("1.6") + 6 + h / F("0.85") + h / F("0.34") + 2
    t_mission_C = t_cycle_C + (Y_layout / 3) / F("2.5")
    N_A, N_B_auto, N_C = (math.ceil(lambda_p * t) for t in (t_mission_A, t_mission_B, t_mission_C))
    N_lines, N_B = 1, 1
    M = min(N_lines, N_A)
    T_production_A = math.ceil(F(Q, M)) * (t_prod + t_mission_A)
    T_B_preliminary = math.ceil(F(Q, N_B)) * t_mission_B
    T_B = (math.ceil(F(3, N_B)) + math.ceil(F(3, N_B))) * t_mission_B
    k_reference = T_production_A + T_B
    expected = {
        "d_transverse": d_transverse,
        "t_cycle_C": t_cycle_C,
        "N_docks_auto": N_docks,
        "Y_docks": Y_docks,
        "Y_layout": Y_layout,
        "d_A": d_A,
        "t_line_occupancy": t_line_occupancy,
        "t_mission_A": t_mission_A,
        "d_B": d_B,
        "t_mission_B": t_mission_B,
        "t_mission_C": t_mission_C,
        "N_A_auto": N_A,
        "N_B_auto": N_B_auto,
        "N_C_auto": N_C,
        "M": M,
        "T_production_A": T_production_A,
        "T_B_preliminary": T_B_preliminary,
        "T_B": T_B,
        "k_reference": k_reference,
        "k_estimated": math.ceil(F(3, 2) * k_reference),
    }
    assert {name: report.values[name] for name in expected} == {n: F(v) for n, v in expected.items()}
    # Anchors, so that the hand computation cannot drift with the code: the docks set Y_layout here.
    assert (N_docks, N_A, N_B_auto, N_C, Y_layout) == (3, 2, 3, 3, F(44, 5))
    assert (t_mission_B, report.values["k_estimated"]) == (F(1429, 32), 686)
    assert dict(report.utilizations) == {
        "lines": lambda_p * t_line_occupancy / N_lines,
        "A": lambda_p * t_mission_A / N_A,
        "B": lambda_p * t_mission_B / N_B,
        "C": lambda_p * t_mission_C / N_C,
        "docks": t_dock_nominal / (T * N_docks),
        "staging": (k + Q * t_cycle_C) / (T * 1 * N_docks),
    }
    assert report.config is not None
    counts = {name: report.config.get(path) for name, path in COUNT_PATHS.items()}
    assert counts == {"N_docks": 3, "N_x": 2, "N_y": 1, "N_lines": 1, "N_A": 2, "N_B": 1, "N_C": 3}
    origins = {name: report.config.origin(path) for name, path in COUNT_PATHS.items()}
    assert {n for n, o in origins.items() if o == "computed"} == {"N_docks", "N_A", "N_C"}
    assert {p.path for p in report.warnings if p.rule == "S-40"} == {"fleets.N_B", "warehouse.N_x"}


def test_targets_and_demand_read_floats_through_exact() -> None:
    base = sr01_sizing_base()
    targets = Targets(
        line_utilization=1.0,  # type: ignore[arg-type]
        dock_utilization=1,  # type: ignore[arg-type]
        target_occupancy=0.8,  # type: ignore[arg-type]
        fleet_utilization={"A": 1.0, "B": "1", "C": 1},  # type: ignore[dict-item]
        fleet_availability={"A": 1, "B": 1, "C": 1.0},  # type: ignore[dict-item]
    )
    assert targets == Targets.from_config(base)
    assert type(targets.target_occupancy) is Fraction
    demand = DemandSummary(Q=6, T=600.0, L_min=1200, deviation_min=0.0, t_prod="5")  # type: ignore[arg-type]
    assert demand == DemandSummary.from_config(base)
    assert size(demand, targets, base).values["k_reference"] == 484
    with pytest.raises(TypeError):
        Targets(F(1), F(1), F(1), {"A": None}, {})  # type: ignore[dict-item]


# ---------------------------------------------------------------------------------------------------------------------
# Demand and targets (S-04)


def two_times() -> PlantConfig:
    return sr01_config().replace("demand.skus", (SkuRecord("S1"), SkuRecord("S2", pallet_production_time=7)))


def test_t_prod_needs_shares_when_the_times_differ() -> None:
    with pytest.raises(ConfigError) as caught:
        DemandSummary.from_config(two_times())
    [problem] = caught.value.problems
    assert problem.rule == "S-04"
    assert DemandSummary.from_config(two_times(), pallet_shares={"S1": "0.6", "S2": "0.4"}).t_prod == F(29, 5)
    assert DemandSummary.from_config(two_times(), pallet_shares={"S1": "1", "S2": "1"}).t_prod == 6
    # A SKU with share 0 is not active.
    assert DemandSummary.from_config(two_times(), pallet_shares={"S1": 1, "S2": 0}).t_prod == 5


@pytest.mark.parametrize(
    ("shares", "text"),
    [
        ({"S1": "1", "S3": "1"}, "S3"),
        ({"S1": "-1", "S2": "2"}, "negative"),
        ({"S1": 0, "S2": 0}, "positive"),
        ({"S1": "x", "S2": "1"}, "'x'"),
    ],
)
def test_shares_that_cannot_be_used_are_errors(shares: dict[str, Any], text: str) -> None:
    with pytest.raises(ConfigError) as caught:
        DemandSummary.from_config(two_times(), pallet_shares=shares)
    assert all(p.rule == "S-04" for p in caught.value.problems)
    assert text in str(caught.value)


def test_demand_summary_reads_the_demand_exactly() -> None:
    config = sr04_config().replace("demand.arrival_deviation", Dist.uniform(-600, 600))
    demand = DemandSummary.from_config(config)
    assert demand == DemandSummary(Q=33, T=F(3600), L_min=F(172800), deviation_min=F(-600), t_prod=F(5))


def test_demand_summary_and_targets_refuse_an_unusable_configuration() -> None:
    with pytest.raises(ConfigError) as caught:
        DemandSummary.from_config(sr01_config().replace("demand.order_lead_time", Dist.uniform(5, 5)))
    assert [p.path for p in caught.value.problems] == ["demand.order_lead_time"]
    with pytest.raises(ConfigError) as caught:
        DemandSummary.from_config(sr01_config().replace("demand.skus", ()))
    assert [(p.path, p.value, p.rule) for p in caught.value.problems] == [("demand.skus", "[]", "X-12")]
    with pytest.raises(ConfigError) as caught:
        Targets.from_config(sr01_config().replace("fleets.fleet_availability.C", 2))
    assert [p.path for p in caught.value.problems] == ["fleets.fleet_availability.C"]
    # A k beyond L_min is not the demand's fault: it is reported by the sizer, not here.
    assert DemandSummary.from_config(sr01_config().replace("production.k", 5000)).L_min == 1200


def test_targets_read_the_configuration_with_its_defaults() -> None:
    targets = Targets.from_config(sr01_config().replace("warehouse.target_occupancy", None))
    assert targets.target_occupancy == F(4, 5)
    assert targets.fleet_utilization == {"A": 1, "B": 1, "C": 1}


# ---------------------------------------------------------------------------------------------------------------------
# Shared formulas, the report's JSON form, the Global Constraints


def test_shared_formulas() -> None:
    w = WarehouseDimensions.from_config(sr04_config())
    assert (w.l_x, w.l_y, w.unit_module_capacity) == (F(29, 10), F(28, 5), 24)
    assert w.footprint(10, 4) == (F(291, 10), F(112, 5))
    assert w.level_heights() == (0, F(17, 10), F(17, 5), F(51, 10))
    assert w.mean_height == F(51, 20)
    assert w.pallet_depth == F(6, 5)
    rotated = WarehouseDimensions.from_config(sr04_config().replace("warehouse.pallet_front", 1.2))
    assert (rotated.pallet_front, rotated.pallet_depth) == (F(6, 5), F(4, 5))
    assert docks_height(2, 2, F(4, 5), F(4, 5)) == 12
    assert docks_height(9, 1, F(4, 5), F(4, 5)) == 28


def test_report_to_dict_is_json() -> None:
    report = run(sr01_sizing_base())
    data = report.to_dict()
    text = json.dumps(data)
    assert json.loads(text) == data
    assert data["values"]["T_production_A"] == "216.2"
    assert data["values"]["t_mission_A"] == "931/30"
    assert data["candidates"][0] == {"N_x": 2, "N_y": 1, "capacity": 24, "admissible": True}
    assert data["k_mode"] == "given"
    assert data["config"]["warehouse"]["pallet_side_2"] == "1.2"
    assert data["config"]["warehouse"]["N_x"] == 2
    cycling = run(sr01_cycling_base()).to_dict()
    assert cycling["config"] is None
    # The first step: X = 18 x 2.9 + 0.1 and Y = 5 x 5.6 (G-23); the vehicle counts of S-23 at lambda_p = 1/50.
    assert cycling["iterations"][0] == {
        "k_current": "86400",
        "counts": {"N_docks": 1, "N_x": 18, "N_y": 5, "N_lines": 1, "N_A": 2, "N_B": 3, "N_C": 2},
        "X_warehouse": "52.3",
        "Y_warehouse": "28",
        "new_k": 1702,
    }
    assert cycling["errors"][0]["rule"] == "S-32"
    json.dumps(cycling)


def test_sizing_calls_no_float_ceil_or_floor() -> None:
    """Global Constraint: no ``float(``, ``math.ceil`` or ``math.floor`` in the sizer (S-02)."""
    tree = ast.parse(Path(sizing.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id != "float"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "math":
            assert node.attr not in ("ceil", "floor")
        if isinstance(node, ast.ImportFrom) and node.module == "math":
            assert not {a.name for a in node.names} & {"ceil", "floor"}
