"""Validation of the plant configuration: every problem is listed and none is corrected (companion X-02 to X-13,
X-20 to X-23, D-12, G-10, G-35, F-02, S-33)."""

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
from tests.intralogistics.plant.support import sr01_sizing_base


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


# --- the reference scenarios and the two readings of a count --------------------------------------------------------


@pytest.mark.parametrize("make", [sr01_config, sr02_config, sr03a_config, sr03b_config, sr04_config])
def test_the_reference_scenarios_validate(make: Any) -> None:
    """§16: every reference configuration is valid as it stands."""
    assert validate(make()) == ()


def test_the_defaults_alone_do_not_make_a_valid_configuration() -> None:
    """X-04: an empty configuration lists what has no default, each once; X-13: no mode is checked."""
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
    assert {p.rule for p in problems} == {"X-04"}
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
    """X-04, S-30: the sizer's input leaves the counts and k out; a given count is checked either way."""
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
    assert {p.rule for p in listed} == {"X-04"}
    no_k = base.replace("production.k", None)
    assert "production.k" in paths(validate(no_k))
    assert "production.k" not in paths(validate(no_k, complete=False))
    bad = base.replace("production.N_lines", 0)
    assert paths(validate(bad, complete=False)) == ["production.N_lines"]


def test_a_count_that_is_not_an_int_is_not_an_integer() -> None:
    """X-02: a bool, an integral decimal or float, a fraction or text is never accepted as a count."""
    for bad in (True, Decimal("3.0"), 3.0, Fraction(3), "3"):
        problem = single(sr01_config().replace("production.N_lines", bad))
        assert (problem.path, problem.rule) == ("production.N_lines", "X-02")
        assert "integer" in problem.constraint
    problem = single(sr01_config().replace("warehouse.n_levels", True))
    assert (problem.path, problem.value, problem.rule) == ("warehouse.n_levels", "True", "X-02")
    problem = single(sr01_config().replace("production.N_lines", Decimal("3.0")))
    assert problem.value == "3.0"


def test_a_real_that_is_not_a_finite_number_is_reported() -> None:
    """X-02: every number is finite and a boolean is not a number."""
    for bad in (True, Decimal("NaN"), Decimal("Infinity"), [1]):
        problem = single(sr01_config().replace("production.pallet_production_time", bad))
        assert (problem.path, problem.rule) == ("production.pallet_production_time", "X-02")
    assert single(sr01_config().replace("run.seed", True)).rule == "X-02"
    assert single(sr01_config().replace("run.seed", None)).rule == "X-04"
    assert validate(sr01_config().replace("run.seed", 0)) == ()
    assert validate(sr01_config().replace("run.seed", 2**63 - 1)) == ()


def test_a_seed_the_environment_refuses_is_reported() -> None:
    """X-12 (final review): ``run.seed`` must be in ``[0, 2**63)``, the range ``Environment(seed=)`` accepts; before,
    ``plant_environment`` raised the environment's bare ``ValueError`` for it."""
    for bad in (-5, 2**63):
        problem = single(sr01_config().replace("run.seed", bad))
        assert (problem.path, problem.value, problem.rule) == ("run.seed", str(bad), "X-12")
        assert "at least 0" in problem.constraint and str(2**63 - 1) in problem.constraint


# --- ranges and choices of §2.2 to §2.9 -----------------------------------------------------------------------------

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
    """X-11, X-12: a value out of its range is listed once, with the path, the value and the constraint."""
    problem = single(sr01_config().replace(path, value))
    assert problem.path == path
    assert problem.severity == "error"
    assert problem.rule in ("X-02", "X-12", "G-31")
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
    """§2.8: with the battery active each parameter has its range."""
    assert single(sr02_config().replace(path, value)).path == path


def test_a_parameter_of_a_mode_that_is_not_selected_is_not_checked() -> None:
    """X-13, Review Focus 2: an inactive battery needs and checks none of its parameters."""
    config = sr01_config()
    assert validate(config) == ()
    for path, value in [("energy.E_max", -5), ("energy.charging_rate", 0), ("energy.initial_charge", 7)]:
        assert validate(config.replace(path, value)) == ()
    assert validate(sr02_config().replace("energy.battery", "inactive")) == ()


def test_battery_active_without_its_parameters_lists_each() -> None:
    """§2.8, X-04: E_max, consumption_by_meter and charging_rate are required when active, and only then."""
    base = sr01_config().replace("energy.battery", "active")
    assert paths(validate(base)) == ["energy.E_max", "energy.charging_rate", "energy.consumption_by_meter"]
    one = sr02_config().replace("energy.E_max", None)
    problem = single(one)
    assert (problem.path, problem.rule, problem.value) == ("energy.E_max", "X-04", "missing")


def test_congestion_is_a_boolean_and_other_fields_follow_defaults() -> None:
    """X-02: ``congestion`` must be a bool; false selects free flow and is valid."""
    problem = single(sr01_config().replace("network.congestion", 1))
    assert (problem.path, problem.rule) == ("network.congestion", "X-02")
    assert validate(sr01_config().replace("network.congestion", False)) == ()


def test_vehicle_length_and_min_gap_default_to_zero_and_are_not_required() -> None:
    """§2.7 (amended 2026-12-06): point vehicles when absent; every other vehicle parameter is required."""
    config = sr01_config().with_overrides({"fleets.A.vehicle_length": None, "fleets.C.min_gap": None})
    assert validate(config) == ()
    problem = single(sr01_config().replace("fleets.B.t_pickup_base", None))
    assert (problem.path, problem.rule) == ("fleets.B.t_pickup_base", "X-04")
    # Fleet C does not lift: its lift speeds are neither required nor checked.
    assert validate(sr01_config().replace("fleets.C.v_lift_loaded", -1)) == ()


# --- distributions --------------------------------------------------------------------------------------------------


def test_ac25_lead_and_deviation_bounds() -> None:
    """AC-25, D-12, S-33, X-23: ``L_min >= k >= 0`` and ``L_min + deviation_min >= 0``."""
    base = sr01_config().with_overrides({"demand.order_lead_time": Dist.constant(10), "production.k": 11})
    problem = single(base)
    assert (problem.rule, problem.path, problem.value) == ("D-12", "demand.order_lead_time", "constant(10)")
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
    assert problem.rule == "D-12"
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
    """D-12: with ``k`` not given (``complete=False``) the lower bound of the lead time must still be at least 0."""
    base = sr01_sizing_base().with_overrides(
        {
            "production.k": None,
            "demand.order_lead_time": Dist.uniform(-5, 10),
            "demand.arrival_deviation": Dist.uniform(5, 6),
        }
    )
    problem = single(base, complete=False)
    assert problem.rule == "D-12"
    assert "k is not given" in problem.constraint
    assert validate(base.replace("demand.order_lead_time", Dist.uniform(0, 10)), complete=False) == ()


def test_d12_is_not_repeated_over_a_distribution_that_is_already_rejected() -> None:
    """A fault listed once: a malformed lead time is the only problem, not also a violated bound."""
    config = sr01_config().with_overrides({"demand.order_lead_time": Dist.uniform(5, 5), "production.k": 11})
    assert paths(validate(config)) == ["demand.order_lead_time"]
    assert validate(config)[0].rule == "X-21"


def test_ac46_distribution_forms() -> None:
    """AC-46, X-21, X-22: equal bounds name ``constant``; a form not allowed; a lower bound that is not positive."""
    config = sr01_config()
    for dist, value in [(Dist.uniform(5, 5), "uniform(5, 5)"), (Dist.triangular(5, 5, 5), "triangular(5, 5, 5)")]:
        problem = single(config.replace("demand.order_lead_time", dist).replace("production.k", 0))
        assert (problem.rule, problem.path, problem.value) == ("X-21", "demand.order_lead_time", value)
        assert "write constant(5)" in problem.constraint
    problem = single(config.replace("demand.order_lead_time", Dist.exponential(100)).replace("production.k", 0))
    assert (problem.rule, problem.value) == ("X-22", "exponential(100)")
    assert "not allowed" in problem.constraint
    problem = single(config.replace("demand.order_interarrival_time", Dist.uniform(0, 10)))
    assert (problem.rule, problem.path) == ("X-22", "demand.order_interarrival_time")
    assert "lower bound" in problem.constraint
    assert "positive" in problem.constraint

    snapshot = copy.deepcopy(config)
    accepted = config.replace("demand.order_lead_time", Dist.constant(5)).replace("production.k", 0)
    assert validate(accepted) == ()
    assert accepted.demand.order_lead_time == Dist.constant(5)
    assert accepted.demand.order_lead_time.form == "constant"  # type: ignore[union-attr]
    assert config == snapshot


def test_distribution_rules_per_form() -> None:
    """X-21: the parameters of each form, one problem per violated constraint."""
    key = "demand.order_interarrival_time"
    assert single(sr01_config().replace(key, Dist.exponential(0))).rule == "X-21"
    assert paths(validate(sr01_config().replace(key, Dist.gamma(0, -1)))) == [key, key]
    problem = single(sr01_config().replace(key, Dist.constant(0)))
    assert (problem.rule, "lower bound" in problem.constraint) == ("X-22", True)
    problem = single(sr01_config().replace(key, Dist.uniform(10, 5)))
    assert problem.rule == "X-21"
    assert "constant" not in problem.constraint
    problem = single(sr01_config().replace(key, Dist.triangular(0, 5, 10)))
    assert problem.rule == "X-22"  # triangular is not an interarrival form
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
    """X-20: a form unknown, a parameter missing, extra or not finite; ``Dist.mean`` and ``lower`` are never called."""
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
        assert (problem.path, problem.rule) == (key, "X-20")
    assert single(base.replace(key, 5)).value == "5"
    assert single(base.replace(key, Dist("weibull", {"shape": 1}))).value == "weibull()"
    assert single(base.replace(key, Dist("uniform", {"min": 1}))).value == "uniform(1)"


# --- G-10, pallet_front, cross aisles -------------------------------------------------------------------------------


def with_pallet(side_1: Any, side_2: Any, **extra: Any) -> PlantConfig:
    return sr01_config().with_overrides(
        {
            "warehouse.pallet_side_1": side_1,
            "warehouse.pallet_side_2": side_2,
            "warehouse.pallet_front": side_1,
            **extra,
        }
    )


def test_g10_pallet_format_against_the_staging_grid() -> None:
    """G-10, AC-44: the whole 3 x 11 grid fits whatever ``Q``; the format is neither rotated nor reduced."""
    for q in (33, 1):
        problem = single(with_pallet("0.9", "1.2", **{"demand.Q": q}))
        assert (problem.rule, problem.path, problem.value) == ("G-10", "warehouse.pallet_side_1", "0.9")
        for part in ("3 x pallet_transverse_side", "2.7", "min(staging_width, truck_bed_width) = 2.4"):
            assert part in problem.constraint
        assert validate(with_pallet("0.7", "1.0", **{"demand.Q": q})) == ()
        assert validate(with_pallet("0.8", "1.2", **{"demand.Q": q})) == ()
    problem = single(with_pallet("1.3", "0.8"))
    assert (problem.path, problem.rule) == ("warehouse.pallet_side_1", "G-10")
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
    """§2.5: ``pallet_front`` equals ``pallet_side_1`` or ``pallet_side_2``, compared exactly."""
    problem = single(sr01_config().replace("warehouse.pallet_front", "0.9"))
    assert (problem.path, problem.rule, problem.value) == ("warehouse.pallet_front", "X-12", "0.9")
    assert "pallet_side_1" in problem.constraint and "pallet_side_2" in problem.constraint
    assert validate(sr01_config().replace("warehouse.pallet_front", "1.20")) == ()
    assert validate(sr01_config().replace("warehouse.pallet_front", 1.2)) == ()


def test_cross_aisles_need_more_modules_in_the_span_direction() -> None:
    """X-12: ``N_x > n_cross_aisles`` (longitudinal), ``N_y > n_cross_aisles`` (transverse)."""
    longitudinal = sr01_config().replace("warehouse.n_cross_aisles", 2)
    problem = single(longitudinal)
    assert (problem.path, problem.rule) == ("warehouse.N_x", "X-12")
    assert "n_cross_aisles (2)" in problem.constraint
    assert validate(longitudinal.replace("warehouse.N_x", 3)) == ()
    assert paths(validate(longitudinal.replace("warehouse.N_x", 2))) == ["warehouse.N_x"]  # equal is not enough
    transverse = sr03a_config().replace("warehouse.n_cross_aisles", 2)
    assert single(transverse).path == "warehouse.N_y"
    assert validate(transverse.replace("warehouse.N_y", 3)) == ()
    # An absent count with complete=False and an unknown layout leave nothing to compare.
    assert validate(sr01_sizing_base().replace("warehouse.n_cross_aisles", 2), complete=False) == ()
    assert paths(validate(longitudinal.replace("warehouse.warehouse_layout", None))) == ["warehouse.warehouse_layout"]


# --- F-02 and G-35 --------------------------------------------------------------------------------------------------


def test_f02_shared_management_needs_equal_vehicle_parameters() -> None:
    """F-02: under ``shared`` every vehicle parameter of A equals B's; under ``separate`` they may differ."""
    shared = sr01_config().replace("fleets.management_AB", "shared")
    assert validate(shared) == ()
    for value in ("1.5", 1):
        config = shared.replace("fleets.A.v_loaded", value).replace("fleets.B.v_loaded", 1)
        if value == 1:
            assert validate(config) == ()
            continue
        problem = single(config)
        assert (problem.rule, problem.path) == ("F-02", "fleets.A.v_loaded")
        assert problem.value == "A=1.5, B=1"
        assert "fleets.B.v_loaded (1)" in problem.constraint
    assert validate(sr01_config().replace("fleets.A.v_loaded", "1.5")) == ()
    two = shared.with_overrides({"fleets.A.v_lift_loaded": 1, "fleets.B.vehicle_length": "0.5"})
    assert paths(validate(two)) == ["fleets.A.v_lift_loaded", "fleets.A.vehicle_length"]
    # The pair is compared whatever the range: A at 0 is out of range and not equal to B.
    broken = shared.with_overrides({"fleets.A.v_loaded": 0})
    assert [p.rule for p in validate(broken)] == ["X-12", "F-02"]
    assert validate(shared.replace("fleets.A.v_loaded", None), complete=False)[0].rule == "X-04"


def test_g35_parking_holds_the_vehicles_placed_there() -> None:
    """G-35, F-05: ``parking_capacity[f] >= N_f`` for A, B and C, in both modes of management."""
    config = sr03a_config().replace("network.parking_capacity.A", 1)
    problem = single(config)
    assert (problem.rule, problem.path, problem.value) == ("G-35", "network.parking_capacity.A", "1")
    assert "N_A (2)" in problem.constraint
    assert single(config.replace("fleets.management_AB", "separate")).path == "network.parking_capacity.A"
    assert single(sr03a_config().replace("network.parking_capacity.C", 1)).path == "network.parking_capacity.C"
    assert paths(validate(sr03a_config().replace("network.parking_capacity.B", 1))) == ["network.parking_capacity.B"]
    assert validate(sr03a_config().replace("network.parking_capacity.A", 5)) == ()


def test_g35_with_a_default_or_an_absent_count() -> None:
    """G-35: the capacity defaults to ``N_f`` once the count is known; nothing is compared while a side is absent."""
    config = sr03a_config().replace("network.parking_capacity.A", None)
    assert validate(config) == ()
    assert config.with_defaults().get("network.parking_capacity.A") == 2
    sizing = sr01_sizing_base()
    assert validate(sizing, complete=False) == ()
    assert "network.parking_capacity.A" not in paths(validate(sizing))
    capacity_only = sizing.replace("network.parking_capacity.A", 1)
    assert validate(capacity_only, complete=False) == ()
    assert single(capacity_only.replace("fleets.N_A", 3), complete=False).rule == "G-35"


def test_g36_a_cross_aisle_of_one_place_in_a_transverse_warehouse_under_congestion_is_a_warning() -> None:
    """G-36, W72: with ``cross_aisle_capacity`` 1 under congestion the end aisles hold one vehicle and the SR-03A
    deadlock reopens under ``WaitOnly``; the configuration is not refused, so the problem is a warning."""
    config = sr03a_config().replace("network.cross_aisle_capacity", 1)
    problem = single(config)
    assert (problem.rule, problem.path, problem.value, problem.severity) == (
        "G-36",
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


# --- skus and composition -------------------------------------------------------------------------------------------


def test_the_sku_records() -> None:
    """§2.2: unique non-empty ids, a class A, B or C, a positive production time."""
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
    """X-12 (final review): ``skus = []`` is a problem; with it every order would name an unknown SKU."""
    for config in (sr01_config(), sr01_config().replace("demand.sku_count", None)):
        problems = validate(config.replace("demand.skus", ()))
        assert [(p.path, p.value, p.rule) for p in problems] == [("demand.skus", "[]", "X-12")]
    assert single(sr01_config().replace("demand.skus", None).replace("demand.sku_count", 0)).path == "demand.sku_count"


def test_sku_count_must_match_the_sku_list() -> None:
    """X-12 with §2.2's rows of ``skus`` and ``sku_count`` (final review): when both are given, ``sku_count`` is the
    number of SKU records."""
    config = sr01_config()
    problem = single(config.replace("demand.sku_count", 3))
    assert (problem.path, problem.value, problem.rule) == ("demand.sku_count", "3", "X-12")
    assert "skus (2)" in problem.constraint
    problem = single(config.replace("demand.skus", (SkuRecord("S1"),)))
    assert (problem.path, problem.value) == ("demand.sku_count", "2")
    assert validate(config.replace("demand.sku_count", None)) == ()


def test_the_default_skus_are_numbered_from_one() -> None:
    """§2.2: with no list the ids are 1 to ``sku_count``; ``sku_count`` is a positive count."""
    config = sr01_config().replace("demand.skus", None).replace("demand.sku_count", 3)
    assert validate(config) == ()
    problem = single(config.replace("demand.sku_count", 0))
    assert problem.path == "demand.sku_count"


def test_a_custom_composer_and_an_unknown_composition() -> None:
    """§2.2, D-50, P3-D6: a custom composer needs its identity, version and a record; other types are rejected."""
    config = sr01_config()
    assert validate(config.replace("demand.composition", None)) == ()  # P3-D6: optional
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
    """D-20, X-06: distinct known SKUs, positive weights, probabilities in [0, 1] that sum to 1, alpha when advanced."""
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
    # G1, W98: the mode defaults to simplified, but not over the alphas these profiles give (X-04 as amended by W98);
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
    assert (problem[0].rule, problem[0].path, problem[0].value) == ("X-06", "demand.composition.profiles", "1, 0.4")
    close = (
        one.__class__("p1", ("S1",), (1,), "0.5000000000001", alpha=1),
        ProfileSpec("p2", ("S2",), (1,), "0.5", alpha=1),
    )
    assert faults(profiles=close) == []
    edge = (
        ProfileSpec("p1", ("S1",), (1,), "0.500000000001", alpha=1),  # the sum is exactly 1 + 10^-12 (X-06)
        ProfileSpec("p2", ("S2",), (1,), "0.5", alpha=1),
    )
    assert faults(profiles=edge) == []
    far = (
        one.__class__("p1", ("S1",), (1,), "0.500000000002", alpha=1),
        ProfileSpec("p2", ("S2",), (1,), "0.5", alpha=1),
    )
    assert faults(profiles=far) == ["demand.composition.profiles"]


def test_automatic_profiles() -> None:
    """§2.2: shares of A, B, C, the SKU limits, the seed and the construction parameters; simplified concentration."""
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
    # X-11: a missing class does not hide an out-of-range share beside it.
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
    assert (problem.rule, problem.value) == ("X-06", "A=0.2, B=0.3, C=0.4")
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
    assert faults(profile_mode=None, code_shares=None) == ["demand.composition.profile_mode"]  # X-13: no mode, no reads


def test_simplified_concentration_parameters_are_read_only_in_that_mode() -> None:
    """D-50, X-13: the mono-SKU percentage and the search parameters belong to the simplified mode."""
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


# --- the problem record, ordering and Review Focus 2 ----------------------------------------------------------------


def test_every_problem_is_listed() -> None:
    """X-11, Review Focus 2: ten faults across sections give ten problems, none corrected; the object is unchanged."""
    config = sr02_config().with_overrides(
        {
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
        assert problem.path in problem.constraint or problem.rule in ("X-21",)
        assert problem.severity == "error"
    assert config == snapshot
    assert config.to_json() == snapshot.to_json()
    # A fault in a mode that is not selected is not one of them.
    assert len(validate(config.replace("energy.battery", "inactive"))) == 9


def test_every_problem_path_is_readable_by_get() -> None:
    """Final review: a problem's path is a path of the configuration, so ``config.get(problem.path)`` reads it (a SKU's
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
    """X-11: nothing is rounded, filled or corrected in the object given; a value given equal to its default stays."""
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
    assert lines[0].endswith("[X-12]")
    assert lines[1].startswith("error: run.seed = missing: ")
    assert lines[1].endswith("[X-04]")
    assert str(ConfigError([])) == ""


# --- structurally wrong values are listed, never raised -------------------------------------------------------------


def test_a_profile_sku_that_is_not_text_is_listed() -> None:
    """X-11, D-20: SKU ids of a profile that are numbers or lists are a problem; the other checks still run."""
    config = sr01_config()

    def faults(spec: ProfileSpec) -> list[Problem]:
        return list(validate(config.replace("demand.composition", manual_profiles(profiles=(spec,)))))

    for skus in ((1, 2), ("S1", 2), (["S1"], "S2")):
        problems = faults(ProfileSpec("p", skus, (1,) * len(skus), "1", alpha=1))  # type: ignore[arg-type]
        assert [p.path for p in problems] == ["demand.composition.profiles.0.skus"]
        assert problems[0].rule == "D-20"
        assert "text" in problems[0].constraint
    # The text ids are still compared: a duplicate and an unknown one are listed beside the non-text one.
    problems = faults(ProfileSpec("p", ("S1", "S1", "S9", 3), (1, 1, 1, 1), "1", alpha=1))  # type: ignore[arg-type]
    assert len(problems) == 3
    assert any("distinct" in p.constraint for p in problems)
    assert any("unknown: S9" in p.constraint for p in problems)


def test_a_list_valued_field_that_is_not_a_list_is_listed() -> None:
    """X-11: ``skus`` and ``profiles`` that are not lists are listed, and nothing else is skipped."""
    config = sr01_config().replace("demand.skus", 5)
    problem = single(config)
    assert (problem.path, problem.value, problem.rule) == ("demand.skus", "5", "X-12")
    both = validate(config.replace("production.N_lines", 0))
    assert paths(both) == ["demand.skus", "production.N_lines"]
    problem = single(sr01_config().replace("demand.composition", manual_profiles(profiles=5)))
    assert (problem.path, problem.value, problem.rule) == ("demand.composition.profiles", "5", "D-20")


def test_a_value_kept_per_fleet_that_is_not_a_mapping_is_listed() -> None:
    """X-11: ``parking_capacity``, ``fleet_utilization`` and ``fleet_availability`` that are not mappings."""
    for path, value in [
        ("network.parking_capacity", [1, 1, 1]),
        ("fleets.fleet_utilization", None),
        ("fleets.fleet_availability", 1),
    ]:
        problem = single(sr01_config().replace(path, value))
        assert (problem.path, problem.rule) == (path, "X-12")
        assert "A, B and C" in problem.constraint
    several = sr01_config().with_overrides({"network.parking_capacity": [1], "fleets.N_A": 0})
    assert paths(validate(several)) == ["fleets.N_A", "network.parking_capacity"]


def test_a_distribution_form_that_is_not_text_is_listed() -> None:
    """X-20: a form that is a list is an unknown form, not an unhashable type."""
    problem = single(sr01_config().replace("demand.order_lead_time", Dist(["constant"], {"value": 1})))  # type: ignore[arg-type]
    assert (problem.path, problem.rule) == ("demand.order_lead_time", "X-20")
    assert "unknown form" in problem.constraint
    assert problem.value == "['constant']()"
