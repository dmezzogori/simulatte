"""The sizer of the plant, in exact fractions, and its report (companion S-01 to S-41, AC-24, AC-50)."""

from __future__ import annotations

import ast
import json
import math
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from simulatte.intralogistics.plant import sizing
from simulatte.intralogistics.plant.config import Dist, PlantConfig, SkuRecord
from simulatte.intralogistics.plant.sizing import (
    Candidate,
    DemandSummary,
    Iteration,
    SizingReport,
    Targets,
    WarehouseDimensions,
    docks_height,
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


def test_sr01_worked_sizing() -> None:
    report = run(sr01_sizing_base())
    expected = {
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
    assert report.warnings == ()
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

    # The same sizer reading every decimal as its binary float: the test would catch a float sizer.
    monkeypatch.setattr(sizing, "exact", lambda v: Fraction(float(v)))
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
    warned = {p.path: p for p in report.warnings}
    assert set(warned) == {
        "docks.N_docks",
        "production.N_lines",
        "fleets.N_A",
        "fleets.N_B",
        "fleets.N_C",
        "warehouse.N_x",
    }
    assert all(p.rule == "S-40" and p.severity == "warning" for p in report.warnings)
    assert report.values["N_A_auto"] == 4
    assert "N_A_auto = 4" in warned["fleets.N_A"].constraint
    assert "required_capacity 150" in warned["warehouse.N_x"].constraint
    assert report.config is not None
    assert report.config.fleets.N_A == 1
    assert report.config.origin("fleets.N_A") == "given"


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
    base = sr01_sizing_base().with_overrides({"warehouse.warehouse_layout": "transverse", "warehouse.aspect_ratio": 1})
    report = run(base)
    assert report.ok, report.errors
    w = WarehouseDimensions.from_config(base)
    assert (w.l_x, w.l_y) == (F(28, 5), F(29, 10))
    assert report.values["Y_warehouse"] == report.config.warehouse.N_y * w.l_y + 2 * 6 + F(1, 10)  # type: ignore[union-attr]


def test_the_warehouse_search_needs_a_radius() -> None:
    report = run(sr01_sizing_base().replace("warehouse.search_radius", None))
    [error] = report.errors
    assert (error.path, error.rule) == ("warehouse.search_radius", "X-04")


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
    assert report.config.origin("fleets.fleet_utilization.B") == "given"
    assert report.inputs["production.line_utilization"] == "0.5"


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
    assert [p.rule for p in caught.value.problems] == ["S-04"]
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
    assert cycling["iterations"][0] == {
        "k_current": "86400",
        "counts": cycling["iterations"][0]["counts"],
        "X_warehouse": cycling["iterations"][0]["X_warehouse"],
        "Y_warehouse": cycling["iterations"][0]["Y_warehouse"],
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
