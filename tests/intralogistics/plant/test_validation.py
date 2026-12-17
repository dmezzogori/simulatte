"""Validation of the plant configuration: every problem is listed and none is corrected.

Each problem carries a rule name (``missing_value``, ``pallet_format``, ...) in ``Problem.rule`` and at the end of its
printed line, which these tests compare as values."""

from __future__ import annotations

import copy
import dataclasses
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from simulatte.intralogistics.plant import sr01_config, sr02_config, sr03a_config, sr03b_config, sr04_config
from simulatte.intralogistics.plant.config import (
    CustomComposer,
    Dist,
    PlantConfig,
    ProfileSpec,
    Profiles,
    SkuRecord,
)
from simulatte.intralogistics.plant.validation import ConfigError, Problem, validate
from tests.intralogistics.plant.support import POINT_VEHICLES, sr01_sizing_base


def paths(problems: tuple[Problem, ...]) -> list[str]:
    return [p.path for p in problems]


def single(config: PlantConfig, **kwargs: Any) -> Problem:
    problems = validate(config, **kwargs)
    assert len(problems) == 1, "\n".join(str(p) for p in problems)
    return problems[0]


def manual_profiles(**changes: Any) -> Profiles:
    fields: dict[str, Any] = {
        "profile_count": 2,
        "profile_mode": "manual",
        "profiles": (
            ProfileSpec("p1", ("S1", "S2"), (2, 1), "0.5", alpha=3),
            ProfileSpec("p2", ("S2",), (1,), "0.5", alpha=1),
        ),
        "concentration_mode": "advanced",
    }
    fields.update(changes)
    return Profiles(**fields)


def automatic_profiles(**changes: Any) -> Profiles:
    fields: dict[str, Any] = {
        "profile_count": 4,
        "profile_mode": "automatic",
        "code_shares": {"A": "0.2", "B": "0.3", "C": "0.5"},
        "pallet_shares": {"A": "0.5", "B": "0.3", "C": "0.2"},
        "profiles_per_sku_min": 1,
        "profiles_per_sku_max": 3,
        "profile_seed": 7,
        "concentration_mode": "simplified",
    }
    fields.update(changes)
    return Profiles(**fields)


# --- the reference configurations and the two readings of a count ---------------------------------------------------


@pytest.mark.parametrize("make", [sr01_config, sr02_config, sr03a_config, sr03b_config, sr04_config])
def test_the_reference_configurations_validate(make: Any) -> None:
    """Every reference configuration is valid as it stands."""
    assert validate(make()) == ()


def test_the_defaults_alone_do_not_make_a_valid_configuration() -> None:
    """An empty configuration lists what has no default, each once; the parameters of a mode are not checked while no
    mode is selected."""
    base = sr01_config()
    empty = PlantConfig(
        demand=type(base.demand)(),
        production=type(base.production)(),
        docks=type(base.docks)(),
        warehouse=type(base.warehouse)(),
        network=type(base.network)(),
        fleets=type(base.fleets)(*(type(base.fleets.A)() for _ in range(3))),
        energy=type(base.energy)(),
        run=type(base.run)(),
    )
    problems = validate(empty)
    assert {p.rule for p in problems} == {"missing_value"}
    assert set(paths(problems)) == {
        "docks.N_docks",
        "fleets.N_A",
        "fleets.N_B",
        "fleets.N_C",
        "fleets.management_AB",
        "fleets.management_C",
        "production.N_lines",
        "production.k",
        "run.seed",
        "warehouse.N_x",
        "warehouse.N_y",
        "warehouse.warehouse_layout",
        *[f"fleets.{f}.{n}" for f in "ABC" for n in ("v_loaded", "v_unloaded", "acceleration", "deceleration")],
        *[f"fleets.{f}.{n}" for f in "ABC" for n in ("t_pickup_base", "t_dropoff_base")],
        *[f"fleets.{f}.{n}" for f in "AB" for n in ("v_lift_loaded", "v_lift_unloaded")],
        *[f"fleets.{f}.{n}" for f in "AB" for n in ("v_descent_loaded", "v_descent_unloaded")],
    }
    assert all(p.value == "missing" for p in problems)
    assert "vehicle_length" not in "".join(paths(problems))
    assert "fleets.C.v_lift_loaded" not in paths(problems)


def test_complete_false_accepts_absent_counts_and_k_and_complete_true_lists_each() -> None:
    """The sizer's input leaves the counts and k out; a given count is checked either way."""
    base = sr01_sizing_base()
    assert validate(base, complete=False) == ()
    listed = validate(base)
    assert paths(listed) == [
        "docks.N_docks",
        "fleets.N_A",
        "fleets.N_B",
        "fleets.N_C",
        "production.N_lines",
        "warehouse.N_x",
        "warehouse.N_y",
    ]
    assert {p.rule for p in listed} == {"missing_value"}
    no_k = base.replace("production.k", None)
    assert "production.k" in paths(validate(no_k))
    assert "production.k" not in paths(validate(no_k, complete=False))
    bad = base.replace("production.N_lines", 0)
    assert paths(validate(bad, complete=False)) == ["production.N_lines"]


def test_a_count_that_is_not_an_int_is_not_an_integer() -> None:
    """A bool, an integral decimal or float, a fraction or text is never accepted as a count."""
    for bad in (True, Decimal("3.0"), 3.0, Fraction(3), "3"):
        problem = single(sr01_config().replace("production.N_lines", bad))
        assert (problem.path, problem.rule) == ("production.N_lines", "wrong_type")
        assert "integer" in problem.constraint
    problem = single(sr01_config().replace("warehouse.n_levels", True))
    assert (problem.path, problem.value, problem.rule) == ("warehouse.n_levels", "True", "wrong_type")
    problem = single(sr01_config().replace("production.N_lines", Decimal("3.0")))
    assert problem.value == "3.0"


def test_a_real_that_is_not_a_finite_number_is_reported() -> None:
    """Every number is finite and a boolean is not a number."""
    for bad in (True, Decimal("NaN"), Decimal("Infinity"), [1]):
        problem = single(sr01_config().replace("production.pallet_production_time", bad))
        assert (problem.path, problem.rule) == ("production.pallet_production_time", "wrong_type")
    assert single(sr01_config().replace("run.seed", True)).rule == "wrong_type"
    assert single(sr01_config().replace("run.seed", None)).rule == "missing_value"
    assert validate(sr01_config().replace("run.seed", 0)) == ()
    assert validate(sr01_config().replace("run.seed", 2**63 - 1)) == ()


def test_a_seed_the_environment_refuses_is_reported() -> None:
    """``run.seed`` must be in ``[0, 2**63)``, the range ``Environment(seed=)`` accepts: validation lists it, so that
    ``plant_environment`` does not raise the environment's bare ``ValueError`` for it."""
    for bad in (-5, 2**63):
        problem = single(sr01_config().replace("run.seed", bad))
        assert (problem.path, problem.value, problem.rule) == ("run.seed", str(bad), "invalid_value")
        assert "at least 0" in problem.constraint and str(2**63 - 1) in problem.constraint


# --- ranges and choices of each parameter ---------------------------------------------------------------------------

BAD_VALUES: list[tuple[str, Any]] = [
    ("demand.sku_count", 0),
    ("demand.Q", 0),
    ("demand.Q", 34),
    ("demand.loading_time_allowance", -1),
    ("production.pallet_production_time", 0),
    ("production.N_lines", 0),
    ("production.line_utilization", 0),
    ("production.line_utilization", "1.1"),
    ("production.k", -1),
    ("production.safety_factor_k", "0.5"),
    ("production.k_initial", -1),
    ("production.max_iterations_k", 0),
    ("docks.N_docks", 0),
    ("docks.staging_areas_by_dock", 0),
    ("docks.staging_areas_by_dock", 3),
    ("docks.g_s", -1),
    ("docks.g_d", -1),
    ("docks.dock_utilization", 0),
    ("warehouse.rack_span_positions", 4),
    ("warehouse.rack_span_positions", 0),
    ("warehouse.n_levels", 0),
    ("warehouse.pallet_side_1", 0),
    ("warehouse.pallet_side_2", -1),
    ("warehouse.pallet_height", 0),
    ("warehouse.pallet_front", 0),
    ("warehouse.upright_thickness", 0),
    ("warehouse.beam_height", 0),
    ("warehouse.inter_pallet_clearance", -1),
    ("warehouse.side_clearance", -1),
    ("warehouse.top_clearance", -1),
    ("warehouse.rear_clearance", -1),
    ("warehouse.aisle_clear_width", 0),
    ("warehouse.n_cross_aisles", -1),
    ("warehouse.l_cross_aisles", 0),
    ("warehouse.N_x", 0),
    ("warehouse.N_y", 0),
    ("warehouse.aspect_ratio", 0),
    ("warehouse.target_occupancy", 0),
    ("warehouse.target_occupancy", "1.01"),
    ("warehouse.search_radius", -1),
    ("warehouse.warehouse_layout", "diagonal"),
    ("network.d_1", 2),
    ("network.d_2", "1.5"),
    ("network.d_3", 0),
    ("network.interface_movements", "diagonal"),
    ("network.node_capacity", 0),
    ("network.cross_aisle_capacity", 0),
    ("network.parking_capacity.A", 0),
    ("network.parking_capacity.C", "1.5"),
    ("fleets.N_A", 0),
    ("fleets.N_B", True),
    ("fleets.A.v_loaded", 0),
    ("fleets.B.v_unloaded", -1),
    ("fleets.C.acceleration", 0),
    ("fleets.A.deceleration", -1),
    ("fleets.B.t_pickup_base", -1),
    ("fleets.C.t_dropoff_base", -1),
    ("fleets.A.v_lift_loaded", 0),
    ("fleets.A.v_lift_unloaded", 0),
    ("fleets.B.v_descent_loaded", 0),
    ("fleets.B.v_descent_unloaded", -1),
    ("fleets.A.vehicle_length", -1),
    ("fleets.C.min_gap", -1),
    ("fleets.A.vehicle_width", 0),
    ("fleets.C.vehicle_width", -1),
    ("network.passing_speed", 0),
    ("network.passing_speed", -1),
    ("fleets.fleet_utilization.A", 0),
    ("fleets.fleet_utilization.C", "1.5"),
    ("fleets.fleet_availability.B", "1.5"),
    ("fleets.management_AB", "mixed"),
    ("fleets.management_C", "separate"),
    ("energy.battery", "maybe"),
    ("run.warm_up", -1),
    ("run.observation_duration", 0),
    ("run.replication_count", 0),
]


@pytest.mark.parametrize(("path", "value"), BAD_VALUES)
def test_one_fault_is_one_problem_at_its_parameter(path: str, value: Any) -> None:
    """A value out of its range is listed once, with the path, the value and the constraint. The vehicles are points,
    so that a short distance to a junction is not also a warning."""
    problem = single(sr01_config().with_overrides(POINT_VEHICLES).replace(path, value))
    assert problem.path == path
    assert problem.severity == "error"
    assert problem.rule in ("wrong_type", "invalid_value", "backbone_spacing")
    assert path in problem.constraint
    assert problem.value not in ("", "missing")


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("energy.E_max", 0),
        ("energy.consumption_by_meter", -1),
        ("energy.charging_rate", 0),
        ("energy.initial_charge", 2),
    ],
)
def test_an_active_battery_checks_its_parameters(path: str, value: Any) -> None:
    """With the battery active each parameter has its range."""
    assert single(sr02_config().replace(path, value)).path == path


def test_a_parameter_of_a_mode_that_is_not_selected_is_not_checked() -> None:
    """An inactive battery needs and checks none of its parameters."""
    config = sr01_config()
    assert validate(config) == ()
    for path, value in [("energy.E_max", -5), ("energy.charging_rate", 0), ("energy.initial_charge", 7)]:
        assert validate(config.replace(path, value)) == ()
    assert validate(sr02_config().replace("energy.battery", "inactive")) == ()


def test_battery_active_without_its_parameters_lists_each() -> None:
    """E_max, consumption_by_meter and charging_rate are required when active, and only then."""
    base = sr01_config().replace("energy.battery", "active")
    assert paths(validate(base)) == ["energy.E_max", "energy.charging_rate", "energy.consumption_by_meter"]
    one = sr02_config().replace("energy.E_max", None)
    problem = single(one)
    assert (problem.path, problem.rule, problem.value) == ("energy.E_max", "missing_value", "missing")


def test_congestion_is_a_boolean_and_other_fields_follow_defaults() -> None:
    """``congestion`` must be a bool; false selects free flow and is valid."""
    problem = single(sr01_config().replace("network.congestion", 1))
    assert (problem.path, problem.rule) == ("network.congestion", "wrong_type")
    assert validate(sr01_config().replace("network.congestion", False)) == ()


def test_vehicle_length_and_min_gap_default_to_zero_and_are_not_required() -> None:
    """Point vehicles when absent; every other vehicle parameter is required."""
    config = sr01_config().with_overrides({"fleets.A.vehicle_length": None, "fleets.C.min_gap": None})
    assert validate(config) == ()
    problem = single(sr01_config().replace("fleets.B.t_pickup_base", None))
    assert (problem.path, problem.rule) == ("fleets.B.t_pickup_base", "missing_value")
    # Fleet C does not lift: its lift speeds are neither required nor checked.
    assert validate(sr01_config().replace("fleets.C.v_lift_loaded", -1)) == ()


# --- distributions --------------------------------------------------------------------------------------------------


def test_the_lead_time_is_at_least_k_and_no_truck_arrives_before_its_issue() -> None:
    """``L_min >= k >= 0`` and ``L_min + deviation_min >= 0``."""
    base = sr01_config().with_overrides({"demand.order_lead_time": Dist.constant(10), "production.k": 11})
    problem = single(base)
    assert (problem.rule, problem.path, problem.value) == ("lead_time_bounds", "demand.order_lead_time", "constant(10)")
    for part in ("order_lead_time", "k = 11", "L_min = 10", "L_min >= k"):
        assert part in problem.constraint

    base = sr01_config().with_overrides(
        {
            "demand.order_lead_time": Dist.constant(10),
            "production.k": 10,
            "demand.arrival_deviation": Dist.uniform(-11, 0),
        }
    )
    problem = single(base)
    assert problem.rule == "lead_time_bounds"
    for part in (
        "order_lead_time constant(10)",
        "arrival_deviation uniform(-11, 0)",
        "L_min = 10",
        "deviation_min = -11",
        "L_min + deviation_min >= 0",
    ):
        assert part in problem.constraint

    assert validate(base.replace("demand.arrival_deviation", Dist.uniform(-10, 0))) == ()
    # k = 0 is a different case from k omitted; a triangular deviation reads its min.
    assert (
        validate(base.with_overrides({"production.k": 0, "demand.arrival_deviation": Dist.triangular(-9, -5, 1)})) == ()
    )


def test_the_lead_time_bound_without_k_is_zero() -> None:
    """With ``k`` not given (``complete=False``) the lower bound of the lead time must still be at least 0."""
    base = sr01_sizing_base().with_overrides(
        {
            "production.k": None,
            "demand.order_lead_time": Dist.uniform(-5, 10),
            "demand.arrival_deviation": Dist.uniform(5, 6),
        }
    )
    problem = single(base, complete=False)
    assert problem.rule == "lead_time_bounds"
    assert "k is not given" in problem.constraint
    assert validate(base.replace("demand.order_lead_time", Dist.uniform(0, 10)), complete=False) == ()


def test_the_lead_bound_is_not_repeated_over_a_distribution_that_is_already_rejected() -> None:
    """A fault listed once: a malformed lead time is the only problem, not also a violated bound."""
    config = sr01_config().with_overrides({"demand.order_lead_time": Dist.uniform(5, 5), "production.k": 11})
    assert paths(validate(config)) == ["demand.order_lead_time"]
    assert validate(config)[0].rule == "distribution_parameters"


def test_distribution_forms_that_are_refused() -> None:
    """Equal bounds name ``constant``; a form not allowed; a lower bound that is not positive."""
    config = sr01_config()
    for dist, value in [(Dist.uniform(5, 5), "uniform(5, 5)"), (Dist.triangular(5, 5, 5), "triangular(5, 5, 5)")]:
        problem = single(config.replace("demand.order_lead_time", dist).replace("production.k", 0))
        assert (problem.rule, problem.path, problem.value) == (
            "distribution_parameters",
            "demand.order_lead_time",
            value,
        )
        assert "write constant(5)" in problem.constraint
    problem = single(config.replace("demand.order_lead_time", Dist.exponential(100)).replace("production.k", 0))
    assert (problem.rule, problem.value) == ("distribution_not_allowed", "exponential(100)")
    assert "not allowed" in problem.constraint
    problem = single(config.replace("demand.order_interarrival_time", Dist.uniform(0, 10)))
    assert (problem.rule, problem.path) == ("distribution_not_allowed", "demand.order_interarrival_time")
    assert "lower bound" in problem.constraint
    assert "positive" in problem.constraint

    snapshot = copy.deepcopy(config)
    accepted = config.replace("demand.order_lead_time", Dist.constant(5)).replace("production.k", 0)
    assert validate(accepted) == ()
    assert accepted.demand.order_lead_time == Dist.constant(5)
    assert accepted.demand.order_lead_time.form == "constant"  # type: ignore[union-attr]
    assert config == snapshot


def test_distribution_rules_per_form() -> None:
    """The parameters of each form, one problem per violated constraint."""
    key = "demand.order_interarrival_time"
    assert single(sr01_config().replace(key, Dist.exponential(0))).rule == "distribution_parameters"
    assert paths(validate(sr01_config().replace(key, Dist.gamma(0, -1)))) == [key, key]
    problem = single(sr01_config().replace(key, Dist.constant(0)))
    assert (problem.rule, "lower bound" in problem.constraint) == ("distribution_not_allowed", True)
    problem = single(sr01_config().replace(key, Dist.uniform(10, 5)))
    assert problem.rule == "distribution_parameters"
    assert "constant" not in problem.constraint
    problem = single(sr01_config().replace(key, Dist.triangular(0, 5, 10)))
    assert problem.rule == "distribution_not_allowed"  # triangular is not an interarrival form
    lead = "demand.order_lead_time"
    base = sr01_config().replace("production.k", 0)
    faults = validate(base.replace(lead, Dist.triangular(25, 22, 20)))
    assert ["min < max" in f.constraint for f in faults] == [True, False]
    assert all("write constant" not in f.constraint for f in faults)
    problem = single(base.replace(lead, Dist.triangular(20, 10, 25)))
    assert "min <= mode <= max" in problem.constraint
    assert len(validate(base.replace(lead, Dist.triangular(5, 9, 5)))) == 2
    for ok in (Dist.exponential(3), Dist.gamma(2, 3), Dist.uniform(1, 2), Dist.constant("0.5")):
        assert validate(sr01_config().replace(key, ok)) == ()


def test_a_malformed_distribution_is_reported_before_it_is_read() -> None:
    """A form unknown, a parameter missing, extra or not finite; ``Dist.mean`` and ``lower`` are never called."""
    key = "demand.order_lead_time"
    base = sr01_config().replace("production.k", 0)
    for bad in (
        5,
        Dist("weibull", {"shape": 1}),
        Dist("uniform", {"min": 1}),
        Dist("uniform", {"min": 1, "max": 2, "mode": 3}),
        Dist("constant", {"value": Decimal("NaN")}),
        Dist("constant", [1]),  # type: ignore[arg-type]
    ):
        problem = single(base.replace(key, bad))
        assert (problem.path, problem.rule) == (key, "distribution_form")
    assert single(base.replace(key, 5)).value == "5"
    assert single(base.replace(key, Dist("weibull", {"shape": 1}))).value == "weibull()"
    assert single(base.replace(key, Dist("uniform", {"min": 1}))).value == "uniform(1)"


# --- the pallet format, pallet_front, cross aisles -------------------------------------------------------------------


def with_pallet(side_1: Any, side_2: Any, **extra: Any) -> PlantConfig:
    return sr01_config().with_overrides(
        {
            "warehouse.pallet_side_1": side_1,
            "warehouse.pallet_side_2": side_2,
            "warehouse.pallet_front": side_1,
            **extra,
        }
    )


def test_the_pallet_format_must_fit_the_staging_grid() -> None:
    """The whole 3 x 11 grid fits whatever ``Q``; the format is neither rotated nor reduced."""
    for q in (33, 1):
        problem = single(with_pallet("0.9", "1.2", **{"demand.Q": q}))
        assert (problem.rule, problem.path, problem.value) == ("pallet_format", "warehouse.pallet_side_1", "0.9")
        for part in ("3 x pallet_transverse_side", "2.7", "min(staging_width, truck_bed_width) = 2.4"):
            assert part in problem.constraint
        assert validate(with_pallet("0.7", "1.0", **{"demand.Q": q})) == ()
        assert validate(with_pallet("0.8", "1.2", **{"demand.Q": q})) == ()
    problem = single(with_pallet("1.3", "0.8"))
    assert (problem.path, problem.rule) == ("warehouse.pallet_side_1", "pallet_format")
    assert "11 x pallet_longitudinal_side" in problem.constraint
    assert "14.3" in problem.constraint
    both = validate(with_pallet("1.3", "0.9"))
    assert [p.path for p in both] == ["warehouse.pallet_side_1", "warehouse.pallet_side_2"]
    # The longer side may be the second, and equal sides read as side 1.
    assert single(with_pallet("0.9", "1.2").with_overrides({"warehouse.pallet_front": "1.2"})).path == (
        "warehouse.pallet_side_1"
    )
    assert single(with_pallet("1.2", "0.9")).path == "warehouse.pallet_side_2"
    assert single(with_pallet("1.2", "1.2")).path == "warehouse.pallet_side_2"


def test_pallet_front_must_be_one_of_the_two_sides() -> None:
    """``pallet_front`` equals ``pallet_side_1`` or ``pallet_side_2``, compared exactly."""
    problem = single(sr01_config().replace("warehouse.pallet_front", "0.9"))
    assert (problem.path, problem.rule, problem.value) == ("warehouse.pallet_front", "invalid_value", "0.9")
    assert "pallet_side_1" in problem.constraint and "pallet_side_2" in problem.constraint
    assert validate(sr01_config().replace("warehouse.pallet_front", "1.20")) == ()
    assert validate(sr01_config().replace("warehouse.pallet_front", 1.2)) == ()


def test_cross_aisles_need_more_modules_in_the_span_direction() -> None:
    """``N_x > n_cross_aisles`` (longitudinal), ``N_y > n_cross_aisles`` (transverse)."""
    longitudinal = sr01_config().replace("warehouse.n_cross_aisles", 2)
    problem = single(longitudinal)
    assert (problem.path, problem.rule) == ("warehouse.N_x", "invalid_value")
    assert "n_cross_aisles (2)" in problem.constraint
    assert validate(longitudinal.replace("warehouse.N_x", 3)) == ()
    assert paths(validate(longitudinal.replace("warehouse.N_x", 2))) == ["warehouse.N_x"]  # equal is not enough
    transverse = sr03a_config().replace("warehouse.n_cross_aisles", 2)
    assert single(transverse).path == "warehouse.N_y"
    assert validate(transverse.replace("warehouse.N_y", 3)) == ()
    # An absent count with complete=False and an unknown layout leave nothing to compare.
    assert validate(sr01_sizing_base().replace("warehouse.n_cross_aisles", 2), complete=False) == ()
    assert paths(validate(longitudinal.replace("warehouse.warehouse_layout", None))) == ["warehouse.warehouse_layout"]


# --- shared fleets, parking capacity, cross-aisle capacity -----------------------------------------------------------


def test_shared_management_needs_equal_vehicle_parameters() -> None:
    """Under ``shared`` every vehicle parameter of A equals B's; under ``separate`` they may differ."""
    shared = sr01_config().replace("fleets.management_AB", "shared")
    assert validate(shared) == ()
    for value in ("1.5", 1):
        config = shared.replace("fleets.A.v_loaded", value).replace("fleets.B.v_loaded", 1)
        if value == 1:
            assert validate(config) == ()
            continue
        problem = single(config)
        assert (problem.rule, problem.path) == ("shared_fleet_vehicles", "fleets.A.v_loaded")
        assert problem.value == "A=1.5, B=1"
        assert "fleets.B.v_loaded (1)" in problem.constraint
    assert validate(sr01_config().replace("fleets.A.v_loaded", "1.5")) == ()
    two = shared.with_overrides({"fleets.A.v_lift_loaded": 1, "fleets.B.vehicle_length": "0.5"})
    assert paths(validate(two)) == ["fleets.A.v_lift_loaded", "fleets.A.vehicle_length"]
    # The pair is compared whatever the range: A at 0 is out of range and not equal to B.
    broken = shared.with_overrides({"fleets.A.v_loaded": 0})
    assert [p.rule for p in validate(broken)] == ["invalid_value", "shared_fleet_vehicles"]
    assert validate(shared.replace("fleets.A.v_loaded", None), complete=False)[0].rule == "missing_value"


def test_parking_holds_the_vehicles_placed_there() -> None:
    """``parking_capacity[f] >= N_f`` for A, B and C, in both modes of management."""
    config = sr03a_config().replace("network.parking_capacity.A", 1)
    problem = single(config)
    assert (problem.rule, problem.path, problem.value) == ("parking_capacity", "network.parking_capacity.A", "1")
    assert "N_A (2)" in problem.constraint
    assert single(config.replace("fleets.management_AB", "separate")).path == "network.parking_capacity.A"
    assert single(sr03a_config().replace("network.parking_capacity.C", 1)).path == "network.parking_capacity.C"
    assert paths(validate(sr03a_config().replace("network.parking_capacity.B", 1))) == ["network.parking_capacity.B"]
    assert validate(sr03a_config().replace("network.parking_capacity.A", 5)) == ()


def test_parking_capacity_with_a_default_or_an_absent_count() -> None:
    """The capacity defaults to ``N_f`` once the count is known; nothing is compared while a side is absent."""
    config = sr03a_config().replace("network.parking_capacity.A", None)
    assert validate(config) == ()
    assert config.with_defaults().get("network.parking_capacity.A") == 2
    sizing = sr01_sizing_base()
    assert validate(sizing, complete=False) == ()
    assert "network.parking_capacity.A" not in paths(validate(sizing))
    capacity_only = sizing.replace("network.parking_capacity.A", 1)
    assert validate(capacity_only, complete=False) == ()
    assert single(capacity_only.replace("fleets.N_A", 3), complete=False).rule == "parking_capacity"


def test_a_cross_aisle_of_one_place_in_a_transverse_warehouse_under_congestion_is_a_warning() -> None:
    """With ``cross_aisle_capacity`` 1 under congestion the end aisles hold one vehicle, and vehicles held out of a rack
    aisle can deadlock on them under ``WaitOnly``; the configuration is not refused, so the problem is a warning."""
    config = sr03a_config().replace("network.cross_aisle_capacity", 1)
    problem = single(config)
    assert (problem.rule, problem.path, problem.value, problem.severity) == (
        "end_aisle_deadlock",
        "network.cross_aisle_capacity",
        "1",
        "warning",
    )
    assert "WaitOnly" in problem.constraint
    assert validate(config, complete=False) == (problem,)
    assert validate(config.replace("network.cross_aisle_capacity", 2)) == ()
    assert validate(config.replace("network.congestion", False)) == ()
    # A longitudinal warehouse has no end aisles to hold a vehicle out of a rack aisle.
    assert validate(sr01_config().replace("network.cross_aisle_capacity", 1)) == ()


@pytest.mark.parametrize("value", [0, -1])
def test_a_passing_speed_and_a_vehicle_width_must_be_above_zero(value: int) -> None:
    for path in ("network.passing_speed", "fleets.A.vehicle_width"):
        problem = single(sr01_config().replace(path, value))
        assert (problem.path, problem.rule, problem.severity) == (path, "invalid_value", "error")


def test_the_vehicle_width_is_absent_by_default_and_the_shared_fleet_agrees_on_it() -> None:
    """Under shared management A and B take one width: one given and one absent differ, as do two values."""
    shared = sr01_config().replace("fleets.management_AB", "shared")
    assert validate(shared.replace("fleets.A.vehicle_width", "0.8").replace("fleets.B.vehicle_width", "0.8")) == ()
    for a, b in (("0.8", None), (None, "0.8"), ("0.8", "0.9")):
        problem = single(shared.with_overrides({"fleets.A.vehicle_width": a, "fleets.B.vehicle_width": b}))
        assert (problem.rule, problem.path) == ("shared_fleet_vehicles", "fleets.A.vehicle_width")
    # Separate fleets may differ, and C is not a party to the shared fleet.
    separate = sr01_config().with_overrides({"fleets.A.vehicle_width": "0.8", "fleets.C.vehicle_width": "0.9"})
    assert validate(separate) == ()


def test_a_passing_speed_that_no_vehicle_can_use_is_a_warning() -> None:
    """With congestion on, a passing speed does nothing while every vehicle is a point: length plus gap is 0 in all
    three fleets. One vehicle with a body, or no congestion, is enough for no warning."""
    config = sr01_config().with_overrides({**POINT_VEHICLES, "network.passing_speed": "0.5"})
    problem = single(config)
    assert (problem.rule, problem.path, problem.severity) == (
        "passing_speed_unused",
        "network.passing_speed",
        "warning",
    )
    assert problem.value == "0.5"
    assert validate(config, complete=False) == (problem,)
    assert validate(sr01_config()) == ()
    assert validate(sr01_config().with_overrides(POINT_VEHICLES)) == ()
    assert validate(config.replace("network.congestion", False)) == ()
    for path, value in (("fleets.C.vehicle_length", 1), ("fleets.B.min_gap", "0.5")):
        assert validate(config.replace(path, value)) == (), path
    # A fleet whose size cannot be read leaves the question open.
    assert [p.rule for p in validate(config.replace("fleets.A.vehicle_length", -1))] == ["invalid_value"]


JUNCTION_CASES = [
    ("A", "line", "2.5"),
    ("B", "rack slot", "3.1"),
    ("C", "dock", "2.5"),
]
"""A fleet, its nearest service point to a junction in the small reference plant, and that distance in metres."""


@pytest.mark.parametrize(("fleet", "point", "distance"), JUNCTION_CASES)
def test_a_vehicle_longer_than_the_way_to_its_junction_is_a_warning(fleet: str, point: str, distance: str) -> None:
    """A vehicle whose length plus gap exceeds the distance from a service point to its junction holds the junction
    while it serves: one warning per fleet, at its vehicle length, naming the service point and the distance. The
    comparison is strict and exact."""
    path = f"fleets.{fleet}.vehicle_length"
    config = sr01_config().with_overrides(POINT_VEHICLES)
    assert validate(config.replace(path, distance)) == ()
    over = Decimal(distance) + Decimal("0.1")
    problem = single(config.replace(path, over))
    assert (problem.rule, problem.path, problem.severity) == ("vehicle_blocks_junction", path, "warning")
    assert point in problem.constraint and f"{distance} m" in problem.constraint
    assert problem.value == str(over)
    # The gap counts as much as the length.
    gap = config.with_overrides({path: "2", f"fleets.{fleet}.min_gap": str(over - 2)})
    assert [(p.rule, p.path) for p in validate(gap)] == [("vehicle_blocks_junction", path)]
    assert validate(config.with_overrides({path: str(over), "network.congestion": False})) == ()


def test_a_long_vehicle_of_every_fleet_gives_one_warning_for_each() -> None:
    config = sr01_config().with_overrides({f"fleets.{f}.vehicle_length": 4 for f in "ABC"})
    assert [(p.rule, p.path) for p in validate(config)] == [
        ("vehicle_blocks_junction", f"fleets.{f}.vehicle_length") for f in "ABC"
    ]


def test_the_shared_fleet_is_warned_once_at_a_and_judged_on_the_union_of_its_service_points() -> None:
    """A and B are one fleet under shared management: the line (2.5 m) and the slots and rows of both count, and the
    warning is at ``fleets.A.vehicle_length`` only."""
    shared = sr01_config().with_overrides({**POINT_VEHICLES, "fleets.management_AB": "shared"})
    assert validate(shared.with_overrides({"fleets.A.vehicle_length": "2.5", "fleets.B.vehicle_length": "2.5"})) == ()
    problem = single(shared.with_overrides({"fleets.A.vehicle_length": "2.6", "fleets.B.vehicle_length": "2.6"}))
    assert (problem.rule, problem.path) == ("vehicle_blocks_junction", "fleets.A.vehicle_length")
    assert "line" in problem.constraint


def test_a_distance_that_cannot_be_read_gives_no_warning_for_a_long_vehicle() -> None:
    """A wrong geometry value leaves the service points that depend on it unjudged: the value has its own error, no
    distance is made up for it, and nothing raises. A at 3 m is past its line (2.5 m), B at 3.2 m past its first slot
    (3.1 m); with ``d_1`` negative A has neither distance, and with ``pallet_front`` 0 no slot has one and B's rows
    (3.3 m) are not exceeded."""
    long = sr01_config().with_overrides(
        {**POINT_VEHICLES, "fleets.A.vehicle_length": 3, "fleets.B.vehicle_length": "3.2"}
    )
    assert [(p.rule, p.path) for p in validate(long)] == [
        ("vehicle_blocks_junction", "fleets.A.vehicle_length"),
        ("vehicle_blocks_junction", "fleets.B.vehicle_length"),
    ]
    assert [(p.rule, p.path) for p in validate(long.replace("network.d_1", -1))] == [
        ("backbone_spacing", "network.d_1"),
        ("vehicle_blocks_junction", "fleets.B.vehicle_length"),
    ]
    assert [(p.rule, p.path) for p in validate(long.replace("warehouse.pallet_front", 0))] == [
        ("invalid_value", "warehouse.pallet_front"),
        ("vehicle_blocks_junction", "fleets.A.vehicle_length"),
    ]


def test_the_geometry_of_a_transverse_warehouse_and_of_the_rows_sets_the_distances() -> None:
    """In a transverse plant the nearest slot is 3.6 m from its crossing; a row's first position is 3.3 m from its
    junction in the small plant, and a pallet of another size moves it."""
    transverse = sr03a_config().with_overrides({**POINT_VEHICLES, "fleets.management_AB": "separate"})
    # B reaches slots (3.6 m) and rows (3.3 m): the rows are nearer.
    assert validate(transverse.replace("fleets.B.vehicle_length", "3.3")) == ()
    problem = single(transverse.replace("fleets.B.vehicle_length", "3.4"))
    assert "row" in problem.constraint and "3.3 m" in problem.constraint
    # Longer pallets leave a smaller margin: 2.5 + (13.6 - 10 x 1.22) / 2 = 3.2 m.
    wide = transverse.with_overrides({"warehouse.pallet_side_2": "1.22", "fleets.B.vehicle_length": "3.3"})
    assert "3.2 m" in single(wide).constraint


# --- skus and composition -------------------------------------------------------------------------------------------


def test_the_sku_records() -> None:
    """Unique non-empty ids, a class A, B or C, a positive production time."""
    config = sr01_config()
    skus = (SkuRecord("S1"), SkuRecord("S2", sku_class="B", pallet_production_time="7.5"))
    assert validate(config.replace("demand.skus", skus)) == ()
    assert paths(validate(config.replace("demand.skus", (SkuRecord("S1"), SkuRecord("S1"))))) == ["demand.skus.1.id"]
    assert paths(validate(config.replace("demand.skus", (SkuRecord(""), SkuRecord("S2"))))) == ["demand.skus.0.id"]
    alone = config.replace("demand.sku_count", None)
    assert paths(validate(alone.replace("demand.skus", (SkuRecord("S1", sku_class="D"),)))) == [  # type: ignore[arg-type]
        "demand.skus.0.sku_class"
    ]
    bad_time = SkuRecord("S1", pallet_production_time=0)
    assert paths(validate(alone.replace("demand.skus", (bad_time,)))) == ["demand.skus.0.pallet_production_time"]
    assert paths(validate(alone.replace("demand.skus", ("S1",)))) == ["demand.skus.0"]


def test_an_empty_sku_list_is_reported() -> None:
    """``skus = []`` is a problem; with it every order would name an unknown SKU."""
    for config in (sr01_config(), sr01_config().replace("demand.sku_count", None)):
        problems = validate(config.replace("demand.skus", ()))
        assert [(p.path, p.value, p.rule) for p in problems] == [("demand.skus", "[]", "invalid_value")]
    assert single(sr01_config().replace("demand.skus", None).replace("demand.sku_count", 0)).path == "demand.sku_count"


def test_sku_count_must_match_the_sku_list() -> None:
    """When ``skus`` and ``sku_count`` are both given, ``sku_count`` is the number of SKU records."""
    config = sr01_config()
    problem = single(config.replace("demand.sku_count", 3))
    assert (problem.path, problem.value, problem.rule) == ("demand.sku_count", "3", "invalid_value")
    assert "skus (2)" in problem.constraint
    problem = single(config.replace("demand.skus", (SkuRecord("S1"),)))
    assert (problem.path, problem.value) == ("demand.sku_count", "2")
    assert validate(config.replace("demand.sku_count", None)) == ()


def test_the_default_skus_are_numbered_from_one() -> None:
    """With no list the ids are 1 to ``sku_count``; ``sku_count`` is a positive count."""
    config = sr01_config().replace("demand.skus", None).replace("demand.sku_count", 3)
    assert validate(config) == ()
    problem = single(config.replace("demand.sku_count", 0))
    assert problem.path == "demand.sku_count"


def test_a_custom_composer_and_an_unknown_composition() -> None:
    """A custom composer needs its identity, version and a record; other types are rejected."""
    config = sr01_config()
    assert validate(config.replace("demand.composition", None)) == ()  # the composition is optional
    assert validate(config.replace("demand.composition", CustomComposer("c", "1", {}))) == ()
    broken = CustomComposer("", 3, [1])  # type: ignore[arg-type]
    assert paths(validate(config.replace("demand.composition", broken))) == [
        "demand.composition.identity",
        "demand.composition.parameters",
        "demand.composition.version",
    ]
    problem = single(config.replace("demand.composition", "profiles"))
    assert problem.path == "demand.composition"


def test_manual_profiles() -> None:
    """Distinct known SKUs, positive weights, probabilities in [0, 1] that sum to 1, alpha when advanced."""
    config = sr01_config()
    assert validate(config.replace("demand.composition", manual_profiles())) == ()
    # Not selected: simplified does not read alpha, and nothing of automatic is required.
    simplified = manual_profiles(
        concentration_mode="simplified",
        profiles=(ProfileSpec("p1", ("S1",), (1,), "1"),),
        mono_sku_percentage=45,
    )
    assert validate(config.replace("demand.composition", simplified.__class__(**{**vars(simplified)}))) == ()

    def faults(**changes: Any) -> list[str]:
        return paths(validate(config.replace("demand.composition", manual_profiles(**changes))))

    one = ProfileSpec("p1", ("S1",), (1,), "1", alpha=1)
    # With no usable SKU list the SKUs of a profile are not compared to it.
    dup_skus = config.replace("demand.skus", (SkuRecord("S1"), SkuRecord("S1")))
    assert paths(validate(dup_skus.replace("demand.composition", manual_profiles()))) == ["demand.skus.1.id"]
    assert faults(profile_count=0) == ["demand.composition.profile_count"]
    assert faults(profile_mode=None) == ["demand.composition.profile_mode"]
    # The mode defaults to simplified, but not over the alphas these profiles give, which it would calibrate away;
    # without them the default applies, and a value that is neither mode is refused.
    assert faults(concentration_mode=None) == ["demand.composition.concentration_mode"]
    bare = tuple(dataclasses.replace(spec, alpha=None) for spec in manual_profiles().profiles or ())
    assert faults(concentration_mode=None, profiles=bare) == []
    assert faults(concentration_mode="balanced") == ["demand.composition.concentration_mode"]
    assert faults(profiles=None) == ["demand.composition.profiles"]
    assert faults(profiles=(one, ProfileSpec("p2", ("S1",), (1,), "0.5", alpha=1))) == ["demand.composition.profiles"]
    assert faults(profiles=(one, "p2")) == ["demand.composition.profiles.1"]
    assert faults(profiles=(ProfileSpec("", ("S1",), (1,), "1", alpha=1),)) == ["demand.composition.profiles.0.id"]
    dup = (one, ProfileSpec("p1", ("S1",), (1,), "0", alpha=1))
    assert faults(profiles=dup) == ["demand.composition.profiles.1.id"]
    for spec, path in [
        (ProfileSpec("p1", (), (), "1", alpha=1), "skus"),
        (ProfileSpec("p1", ("S1", "S1"), (1, 1), "1", alpha=1), "skus"),
        (ProfileSpec("p1", ("S9",), (1,), "1", alpha=1), "skus"),
        (ProfileSpec("p1", ("S1", "S2"), (1,), "1", alpha=1), "weights"),
        (ProfileSpec("p1", ("S1",), (0,), "1", alpha=1), "weights.0"),
        (ProfileSpec("p1", ("S1",), (1,), "1.5", alpha=1), "probability"),
        (ProfileSpec("p1", ("S1",), (1,), None, alpha=1), "probability"),  # type: ignore[arg-type]
        (ProfileSpec("p1", ("S1",), (1,), "1", alpha=0), "alpha"),
        (ProfileSpec("p1", ("S1",), (1,), "1"), "alpha"),
    ]:
        assert faults(profiles=(spec,)) == [f"demand.composition.profiles.0.{path}"], path
    problem = validate(
        config.replace(
            "demand.composition", manual_profiles(profiles=(one, ProfileSpec("p2", ("S2",), (1,), "0.4", alpha=1)))
        )
    )
    assert (problem[0].rule, problem[0].path, problem[0].value) == (
        "shares_sum",
        "demand.composition.profiles",
        "1, 0.4",
    )
    close = (
        one.__class__("p1", ("S1",), (1,), "0.5000000000001", alpha=1),
        ProfileSpec("p2", ("S2",), (1,), "0.5", alpha=1),
    )
    assert faults(profiles=close) == []
    edge = (
        ProfileSpec("p1", ("S1",), (1,), "0.500000000001", alpha=1),  # the sum is exactly 1 + 10^-12, the tolerance
        ProfileSpec("p2", ("S2",), (1,), "0.5", alpha=1),
    )
    assert faults(profiles=edge) == []
    far = (
        one.__class__("p1", ("S1",), (1,), "0.500000000002", alpha=1),
        ProfileSpec("p2", ("S2",), (1,), "0.5", alpha=1),
    )
    assert faults(profiles=far) == ["demand.composition.profiles"]


def test_automatic_profiles() -> None:
    """Shares of A, B, C, the SKU limits, the seed and the construction parameters; simplified concentration."""
    config = sr01_config()
    assert validate(config.replace("demand.composition", automatic_profiles())) == ()

    def faults(**changes: Any) -> list[str]:
        return paths(validate(config.replace("demand.composition", automatic_profiles(**changes))))

    assert faults(code_shares=None) == ["demand.composition.code_shares"]
    assert faults(pallet_shares={"A": 0.5, "B": 0.5}) == ["demand.composition.pallet_shares"]
    assert faults(code_shares=[1]) == ["demand.composition.code_shares"]
    assert faults(code_shares={"A": "0.2", "B": "0.3", "C": "0.4"}) == ["demand.composition.code_shares"]
    assert faults(pallet_shares={"A": 1.5, "B": 0, "C": -0.5}) == [
        "demand.composition.pallet_shares.A",
        "demand.composition.pallet_shares.C",
    ]
    # Every problem is listed: a missing class does not hide an out-of-range share beside it.
    assert faults(pallet_shares={"A": 1.5, "B": 0.5}) == [
        "demand.composition.pallet_shares",
        "demand.composition.pallet_shares.A",
    ]
    assert faults(code_shares={"B": -0.1}) == [
        "demand.composition.code_shares",
        "demand.composition.code_shares.B",
    ]
    problem = validate(
        config.replace("demand.composition", automatic_profiles(code_shares={"A": "0.2", "B": "0.3", "C": "0.4"}))
    )[0]
    assert (problem.rule, problem.value) == ("shares_sum", "A=0.2, B=0.3, C=0.4")
    assert faults(profile_seed=None) == ["demand.composition.profile_seed"]
    assert faults(profiles_per_sku_min=None, profiles_per_sku_max=None) == [
        "demand.composition.profiles_per_sku_max",
        "demand.composition.profiles_per_sku_min",
    ]
    assert faults(profiles_per_sku_min=3, profiles_per_sku_max=2) == ["demand.composition.profiles_per_sku_min"]
    assert faults(profiles_per_sku_max=5) == ["demand.composition.profiles_per_sku_max"]
    assert faults(profiles_per_sku_min=0) == ["demand.composition.profiles_per_sku_min"]
    assert faults(class_share_ratio="0.5") == ["demand.composition.class_share_ratio"]
    assert faults(max_profile_attempts=0) == ["demand.composition.max_profile_attempts"]
    assert faults(share_split_concentration=0) == ["demand.composition.share_split_concentration"]
    assert faults(profile_mode=None, code_shares=None) == ["demand.composition.profile_mode"]  # no mode, no reads


def test_simplified_concentration_parameters_are_read_only_in_that_mode() -> None:
    """The mono-SKU percentage and the search parameters belong to the simplified mode."""
    config = sr01_config()

    def faults(**changes: Any) -> list[str]:
        return paths(validate(config.replace("demand.composition", automatic_profiles(**changes))))

    assert faults(mono_sku_percentage=101) == ["demand.composition.mono_sku_percentage"]
    assert faults(mono_sku_percentage=0) == []
    assert faults(base_alpha_min=0) == ["demand.composition.base_alpha_min"]
    assert faults(base_alpha_min=20) == ["demand.composition.base_alpha_min"]
    assert faults(base_alpha_max=-1) == ["demand.composition.base_alpha_max"]
    assert faults(scale_alpha_min=2000000) == ["demand.composition.scale_alpha_min"]
    assert faults(scale_alpha_min=1, scale_alpha_max=1) == ["demand.composition.scale_alpha_min"]
    assert faults(scale_alpha_max=0) == ["demand.composition.scale_alpha_max"]
    assert faults(max_iterations_alpha=0) == ["demand.composition.max_iterations_alpha"]
    assert faults(mono_tolerance=0) == ["demand.composition.mono_tolerance"]
    advanced = {"concentration_mode": "advanced", "mono_sku_percentage": 500, "base_alpha_min": 0, "mono_tolerance": 0}
    assert faults(**advanced) == []


# --- the problem record and its ordering ------------------------------------------------------------------------------


def test_every_problem_is_listed() -> None:
    """Ten faults across sections give ten problems, none corrected; the object is unchanged."""
    config = sr02_config().with_overrides(
        {
            **POINT_VEHICLES,
            "demand.Q": 34,
            "demand.order_interarrival_time": Dist.uniform(5, 5),
            "production.line_utilization": 0,
            "docks.staging_areas_by_dock": 3,
            "warehouse.n_levels": True,
            "network.d_1": 2,
            "fleets.A.v_loaded": -1,
            "fleets.management_C": "other",
            "energy.E_max": 0,
            "run.replication_count": 0,
        }
    )
    snapshot = copy.deepcopy(config)
    problems = validate(config)
    assert len(problems) == 10, "\n".join(str(p) for p in problems)
    assert paths(problems) == sorted(paths(problems))
    for problem in problems:
        assert problem.path and problem.value and problem.constraint and problem.rule
        assert problem.path in problem.constraint or problem.rule in ("distribution_parameters",)
        assert problem.severity == "error"
    assert config == snapshot
    assert config.to_json() == snapshot.to_json()
    # A fault in a mode that is not selected is not one of them.
    assert len(validate(config.replace("energy.battery", "inactive"))) == 9


def test_every_problem_path_is_readable_by_get() -> None:
    """A problem's path is a path of the configuration, so ``config.get(problem.path)`` reads it (a SKU's
    class is ``sku_class``, not the JSON name ``class``; a missing table of shares is named by its own path)."""
    skus = (SkuRecord("S1", sku_class="D"), SkuRecord(""), SkuRecord("S3", pallet_production_time=0), "S4")  # type: ignore[arg-type]
    faults = {
        "demand.skus": skus,
        "demand.sku_count": 5,
        "demand.Q": 34,
        "demand.order_interarrival_time": Dist.uniform(5, 5),
        "demand.order_lead_time": Dist("constant", {"value": True}),
        "production.line_utilization": 0,
        "production.N_lines": Decimal("1.5"),
        "docks.staging_areas_by_dock": 3,
        "warehouse.n_levels": True,
        "warehouse.pallet_side_1": 1.5,
        "warehouse.pallet_front": 2,
        "network.d_1": 2,
        "network.congestion": "yes",
        "network.parking_capacity.B": 0,
        "fleets.A.v_loaded": -1,
        "fleets.B.v_lift_loaded": None,
        "fleets.fleet_availability": 1,
        "fleets.management_AB": "shared",
        "fleets.management_C": "other",
        "energy.battery": "active",
        "energy.E_max": 0,
        "run.replication_count": 0,
        "run.seed": -1,
    }
    manual = manual_profiles(
        profile_count=0,
        profiles=(
            ProfileSpec("p1", ("S1", "S9", 3), (2,), "0.5"),  # type: ignore[arg-type]
            ProfileSpec("p1", (), (), "1.5"),
            "p3",
        ),
    )
    automatic = automatic_profiles(
        code_shares=None, pallet_shares={"A": "0.5", "B": "0.5"}, profiles_per_sku_min=5, mono_sku_percentage=101
    )
    configs = [
        sr02_config().with_overrides(faults),
        sr01_config().with_overrides({**faults, "demand.composition": manual}),
        sr01_config().with_overrides({**faults, "demand.composition": automatic, "demand.skus": ()}),
        sr01_config().replace("demand.composition", CustomComposer("", "", 5)),  # type: ignore[arg-type]
        sr01_sizing_base().with_overrides({"network.parking_capacity": [1], "fleets.fleet_utilization": None}),
    ]
    seen = set()
    for config in configs:
        problems = validate(config)
        assert len(problems) >= 3
        for problem in problems:
            config.get(problem.path)  # raises KeyError for a path that names nothing
            seen.add(problem.path)
    assert {"demand.skus.0.sku_class", "demand.composition.code_shares", "demand.composition.pallet_shares"} <= seen
    assert len(seen) > 40


def test_problems_are_sorted_by_severity_then_path() -> None:
    """The order of the result: error, warning, notice, then the dotted path (stable)."""
    config = sr01_config().with_overrides({"run.warm_up": -1, "demand.Q": 0, "docks.g_s": -1})
    assert paths(validate(config)) == ["demand.Q", "docks.g_s", "run.warm_up"]


def test_validate_does_not_modify_the_configuration_or_fill_defaults_in_it() -> None:
    """Nothing is rounded, filled or corrected in the object given; a value given equal to its default stays."""
    config = sr01_config().replace("production.N_lines", Decimal("3.0"))
    before = copy.deepcopy(config)
    validate(config)
    validate(config, complete=False)
    assert config == before
    assert config.get("production.N_lines") == Decimal("3.0")
    assert config.get("demand.Q") == 6
    assert config.origins == {}
    sparse = sr01_sizing_base()
    snapshot = copy.deepcopy(sparse)
    validate(sparse)
    assert sparse == snapshot
    assert sparse.origins == {}


def test_config_error_lists_the_problems_one_per_line() -> None:
    """The exception carries the problems and prints one per line."""
    problems = validate(sr01_config().with_overrides({"demand.Q": 0, "run.seed": None}))
    error = ConfigError(problems)
    assert isinstance(error, ValueError)
    assert error.problems == problems
    lines = str(error).splitlines()
    assert len(lines) == 2
    assert lines[0].startswith("error: demand.Q = 0: ")
    assert lines[0].endswith("[invalid_value]")
    assert lines[1].startswith("error: run.seed = missing: ")
    assert lines[1].endswith("[missing_value]")
    assert str(ConfigError([])) == ""


# --- structurally wrong values are listed, never raised -------------------------------------------------------------


def test_a_profile_sku_that_is_not_text_is_listed() -> None:
    """SKU ids of a profile that are numbers or lists are a problem; the other checks still run."""
    config = sr01_config()

    def faults(spec: ProfileSpec) -> list[Problem]:
        return list(validate(config.replace("demand.composition", manual_profiles(profiles=(spec,)))))

    for skus in ((1, 2), ("S1", 2), (["S1"], "S2")):
        problems = faults(ProfileSpec("p", skus, (1,) * len(skus), "1", alpha=1))  # type: ignore[arg-type]
        assert [p.path for p in problems] == ["demand.composition.profiles.0.skus"]
        assert problems[0].rule == "profile_record"
        assert "text" in problems[0].constraint
    # The text ids are still compared: a duplicate and an unknown one are listed beside the non-text one.
    problems = faults(ProfileSpec("p", ("S1", "S1", "S9", 3), (1, 1, 1, 1), "1", alpha=1))  # type: ignore[arg-type]
    assert len(problems) == 3
    assert any("distinct" in p.constraint for p in problems)
    assert any("unknown: S9" in p.constraint for p in problems)


def test_a_list_valued_field_that_is_not_a_list_is_listed() -> None:
    """``skus`` and ``profiles`` that are not lists are listed, and nothing else is skipped."""
    config = sr01_config().replace("demand.skus", 5)
    problem = single(config)
    assert (problem.path, problem.value, problem.rule) == ("demand.skus", "5", "invalid_value")
    both = validate(config.replace("production.N_lines", 0))
    assert paths(both) == ["demand.skus", "production.N_lines"]
    problem = single(sr01_config().replace("demand.composition", manual_profiles(profiles=5)))
    assert (problem.path, problem.value, problem.rule) == ("demand.composition.profiles", "5", "profile_record")


def test_a_value_kept_per_fleet_that_is_not_a_mapping_is_listed() -> None:
    """``parking_capacity``, ``fleet_utilization`` and ``fleet_availability`` that are not mappings."""
    for path, value in [
        ("network.parking_capacity", [1, 1, 1]),
        ("fleets.fleet_utilization", None),
        ("fleets.fleet_availability", 1),
    ]:
        problem = single(sr01_config().replace(path, value))
        assert (problem.path, problem.rule) == (path, "invalid_value")
        assert "A, B and C" in problem.constraint
    several = sr01_config().with_overrides({"network.parking_capacity": [1], "fleets.N_A": 0})
    assert paths(validate(several)) == ["fleets.N_A", "network.parking_capacity"]


def test_a_distribution_form_that_is_not_text_is_listed() -> None:
    """A form that is a list is an unknown form, not an unhashable type."""
    problem = single(sr01_config().replace("demand.order_lead_time", Dist(["constant"], {"value": 1})))  # type: ignore[arg-type]
    assert (problem.path, problem.rule) == ("demand.order_lead_time", "distribution_form")
    assert "unknown form" in problem.constraint
    assert problem.value == "['constant']()"
