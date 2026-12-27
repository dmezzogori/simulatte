"""Random lane worlds: ten worlds of the lane stress run under both traffic policies with no monitor violation
and end, at their horizon or with a ``RunFailure``; each lane check of the `LaneMonitor` reports a run built to break
it; rows held by a vehicle with no mission are counted; and a run that does not end within its bound of steps is
reported as such. Four features (a parking area per fleet, a dispatch that pre-empts, a kinematic profile, vehicles
longer than the pitch) are drawn from the seed alone and one small world of each runs clean; the monitor keeps every row
a junction serves and counts the trips to another fleet's parking node apart."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.policies import NearestParking
from simulatte.intralogistics.speed import TrapezoidalProfile
from tests.intralogistics.lane_support import lane_graph, lane_world, lane_zones
from tests.intralogistics.lane_worlds import (
    AISLES,
    FEATURES,
    HORIZON,
    LONG_LENGTH,
    MIN_GAP,
    LaneMonitor,
    bounded,
    build_lane_world,
    lane_monitor,
    lane_world_spec,
    reference_of,
    run_lane_world,
    support_lanes,
    without_features,
)
from tests.intralogistics.pallet_support import SKU_A
from tests.intralogistics.test_lanes import POLICIES, SCENARIO_STEPS, assign, run_row

SEEDS = [9_940_000 + i for i in (0, 1, 3, 7, 10, 11, 12, 14, 16, 17)]
"""Ten of the first twenty worlds: they exercise every lane feature the twenty do, at least twice under each policy.
``benchmarks/lane_safety.py`` runs two thousand."""


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("seed", SEEDS)
def test_the_lane_worlds_run_clean_and_end(seed: int, policy: str) -> None:
    """No violation; the run returns at its horizon, having concluded missions (a dispatch that assigned nothing would
    pass the rest), or fails with ``RunFailure("deadlock")``, the one kind these worlds may end with (a ``stalled`` or
    ``invalid_decision`` would be a defect of the world or its controller)."""
    record = run_lane_world(lane_world_spec(seed), policy=policy)  # type: ignore[arg-type]
    assert record.violations == ()
    assert record.outcome in ("returned", "failed")
    if record.outcome == "failed":
        assert record.failure is not None and record.failure[0] == "deadlock"
    else:
        assert record.failure is None and record.now == HORIZON and record.concluded > 0


def test_a_world_is_drawn_from_its_seed_alone_within_its_ranges() -> None:
    assert lane_world_spec(9_940_002) == lane_world_spec(9_940_002)
    for seed in range(9_940_000, 9_940_200):
        spec = lane_world_spec(seed)
        assert 1 <= len(spec.areas) <= 2 and spec.horizon == HORIZON
        for area in spec.areas:
            assert 1 <= area.rows <= 3 and 2 <= area.columns <= 6 and area.aisles in AISLES
        drop_offs, pick_ups, through = spec.vehicles
        assert 1 <= drop_offs <= 4 and 1 <= pick_ups <= 3 and 0 <= through <= 2
        assert all(length == 0.0 or 0.5 <= length <= 1.0 for length in spec.lengths)
        assert all(0.5 <= speed <= 2.0 for speed in spec.speeds)


def test_the_features_are_drawn_from_the_seed_alone_and_leave_the_other_draws_as_they_were() -> None:
    """Each feature is drawn from its own generator after the other draws: `without_features` is the world of the seed
    with no feature (the pinned runs below and the runs of `benchmarks/lane_safety.py --no-features` are those of this
    spec), and every feature is drawn in a part of the first 200 worlds, alone and with the others."""
    seeds = range(9_940_000, 9_940_200)
    specs = [lane_world_spec(seed) for seed in seeds]
    assert specs == [lane_world_spec(seed) for seed in seeds]
    assert all(without_features(spec).drawn == () for spec in specs)
    assert all(spec.drawn == tuple(f for f in FEATURES if f in spec.drawn) for spec in specs)
    for feature in FEATURES:
        drawn = sum(feature in spec.drawn for spec in specs)
        assert 30 <= drawn <= 100, (feature, drawn)
        assert any(spec.drawn == (feature,) for spec in specs)
    assert any(len(spec.drawn) > 1 for spec in specs) and any(not spec.drawn for spec in specs)


@pytest.mark.parametrize(
    ("seed", "feature"),
    [(9_940_117, "parking"), (9_940_056, "pre-emption"), (9_940_045, "kinematic"), (9_940_058, "long vehicles")],
)
def test_a_small_world_of_each_feature_runs_clean(seed: int, feature: str) -> None:
    """One world of each feature alone, under the standard policy: the monitor reports nothing, the run reaches its
    horizon with missions concluded, and the feature was exercised (a vehicle entered a parking area; a mission was
    given to a vehicle on a rest or make-way move; the types have the profile and the gap; the types are longer than
    the pitch)."""
    spec = lane_world_spec(seed)
    assert spec.drawn == (feature,)
    record = run_lane_world(spec, policy="standard")
    assert record.violations == () and record.outcome == "returned" and record.now == HORIZON and record.concluded > 0
    assert record.held == 0 and record.held_delayed == 0  # a world that keeps working: no row held without a mission
    assert record.drawn == (feature,)
    if feature == "parking":
        assert "a rest move to a parking area" in record.features and record.foreign_parking_trips == 0
    if feature == "pre-emption":
        assert record.preempted > 0 and "a mission that pre-empted a rest or make-way move" in record.features
        assert record.moved_stops > 0  # the start node of a pre-empting mission is moved past a junction of its row
    env = Environment(seed=seed, log_level="CRITICAL")
    with env:
        world = build_lane_world(env, spec, policy="standard")
        types = [fleet.vehicles[0].agv_type for fleet in world.fleets.values()]
        assert isinstance(world.rest, NearestParking) == (feature == "parking")
        assert bool(world.fleets["D"].parking_areas) == (feature == "parking")
        assert world.dispatch.preempt == (feature == "pre-emption")
        assert all(isinstance(kind.speed_profile, TrapezoidalProfile) == (feature == "kinematic") for kind in types)
        assert all(kind.min_gap == (MIN_GAP if feature == "kinematic" else 0.0) for kind in types)
        assert all((kind.length == LONG_LENGTH) == (feature == "long vehicles") for kind in types)


def test_a_run_is_repeated_exactly() -> None:
    spec = lane_world_spec(9_940_010)
    assert run_lane_world(spec, policy="standard") == run_lane_world(spec, policy="standard")


def test_a_run_past_its_bound_of_steps_is_reported_unended() -> None:
    record = run_lane_world(lane_world_spec(9_940_002), policy="standard", step_limit=50)
    assert record.outcome == "unended" and record.failure is None and record.steps == 51


# --- each lane check on a run that breaks it ----------------------------------------------------------------------


def lanes_of(violations: list[tuple[object, ...]]) -> list[tuple[object, ...]]:
    return [violation for violation in violations if str(violation[1]).startswith("LANE")]


def test_the_monitor_reports_two_vehicles_on_a_row() -> None:
    """Under free flow nothing keeps a row to one vehicle: a drop-off at P(0,0) and a pick-up at P(0,3), both at 0,
    are in row 0 at once."""
    env = Environment(debug=True)
    w = lane_world(env, controller="free")
    create_pallet(w.area.position(0, 3), SKU_A)
    monitor = LaneMonitor(
        env,
        w.fleets["B"].traffic_controller,
        list(w.fleets.values()),
        w.vehicles,
        reference=reference_of(
            lane_graph(3, 4, "loop"), lane_zones(3, 4, "lane"), derive_corridors=True, rows=support_lanes(3, 4)
        ),
        lanes=support_lanes(3, 4),
        extents=dict.fromkeys(w.vehicles, 0.0),
        plain=set(w.vehicles),
    )
    env.activate()
    bounded(env, SCENARIO_STEPS)
    assign("source", (0, 0), "B-0")(w)
    assign("P 0 3", None, "C-0")(w)
    env.run()
    found = lanes_of(monitor.violations)
    assert found and all(v[1:] == ("LANE two vehicles on a row's nodes", "lane:0", ["B-0", "C-0"]) for v in found)


def test_the_monitor_reports_a_position_holding_a_pallet_entered_to_pass_it() -> None:
    """In a row of buffers (no staging area forbids it), ``first`` crosses P0, whose buffer holds a pallet, on its way
    to P1."""
    run = run_row("lane", "standard", near_full=True)
    assert run.failure is None
    assert lanes_of(run.monitor.violations) == [
        (2.0, "LANE entered a position holding a pallet, not to pick it up", "first", "near/0"),
        (15.0, "LANE entered a position holding a pallet, not to pick it up", "first", "near/0"),
    ]


def test_the_monitor_reports_a_wait_for_a_row_on_its_junction() -> None:
    """With the zone over the positions only, ``second`` waits on the junction J for the row."""
    run = run_row("positions", "wait_only")
    assert lanes_of(run.monitor.violations) == [
        (7.0, "LANE waited for a row on its access node or junction", "second", "J")
    ]


def test_the_monitor_reports_a_row_left_by_the_other_access_node() -> None:
    """In a row of buffers, ``first`` enters by A and leaves by B for the sink on K, beyond the row's far end."""
    run = run_row("lane", "standard", sink="K")
    assert run.failure is None
    assert lanes_of(run.monitor.violations) == [(17.0, "LANE left a row by the other access node", "first", "B")]


def test_the_monitor_counts_a_row_held_without_a_mission() -> None:
    """B-0 drops off at P(0,1), its mission concludes at 9 and nothing moves it (no rest slot): it holds row 0 with
    no mission to the end of the run, at 100. With a bound of 60 s the episode is counted, not in a retry delay; with a
    bound of 100 s it is not."""
    for bound, held in ((60.0, [("B-0", "lane:0", 9.0, 91.0, False)]), (100.0, [])):
        env = Environment(debug=True)
        w = lane_world(env, fleets={"B": ("SRC",)})
        monitor = LaneMonitor(
            env,
            w.traffic,
            list(w.fleets.values()),
            w.vehicles,
            reference=reference_of(
                lane_graph(3, 4, "loop"), lane_zones(3, 4, "lane"), derive_corridors=True, rows=support_lanes(3, 4)
            ),
            lanes=support_lanes(3, 4),
            extents=dict.fromkeys(w.vehicles, 0.0),
            plain=set(w.vehicles),
            bound=bound,
        )
        env.activate()
        bounded(env, SCENARIO_STEPS)
        assign("source", (0, 1), "B-0")(w)
        env.run(until=100.0)
        monitor.close(100.0)
        assert monitor.held == held and not monitor.violations


def test_with_no_corridor_through_a_row_no_row_is_held_under_wait_only() -> None:
    """R1's deciding case (seed 9940056 without its features, one area of 1 row by 5, ``loop``, ``WaitOnly``). With a
    corridor derived over row 0, D-0 dropped off at P0_0 at 38.48 with nothing left to do and its way out, P0_0 to SA0,
    was blocked by that corridor, which P-1 still held the other way while it waited on the junction EJ0; it held the
    row to the horizon and 4 missions concluded. With no corridor through a row no row is held and 97 missions conclude,
    as the run with the test-only patch that stood for the rule gave."""
    record = run_lane_world(without_features(lane_world_spec(9_940_056)), policy="wait_only")
    assert record.violations == ()
    assert (record.held, record.held_delayed, record.concluded) == (0, 0, 97)
    assert record.outcome == "returned"


def test_the_monitor_finds_a_corridor_through_a_row() -> None:
    """The monitor's reference applies the rule that no corridor crosses a row apart from the controller: given no rows,
    it derives the three corridors through the rows of the 3 by 4 world, which the controller does not, and reports the
    difference."""
    env = Environment(debug=True)
    w = lane_world(env, fleets={"B": ("SRC",)})
    monitor = LaneMonitor(
        env,
        w.traffic,
        list(w.fleets.values()),
        w.vehicles,
        reference=reference_of(lane_graph(3, 4, "loop"), lane_zones(3, 4, "lane"), derive_corridors=True),
        lanes=support_lanes(3, 4),
        extents=dict.fromkeys(w.vehicles, 0.0),
        plain=set(w.vehicles),
    )
    env.activate()
    bounded(env, SCENARIO_STEPS)
    assign("source", (0, 1), "B-0")(w)
    env.run(until=1.0)
    (found,) = [v for v in monitor.violations if v[1] == "corridor derivation differs"]
    assert [sorted(n for n in members if "~" not in n) for members in found[2]] == [
        ["EA0", "P0_0", "P0_1", "P0_2", "P0_3", "SA0"],
        ["EA1", "P1_0", "P1_1", "P1_2", "P1_3", "SA1"],
        ["EA2", "P2_0", "P2_1", "P2_2", "P2_3", "SA2"],
    ]
    assert found[3] == []


# --- a junction shared by two rows ------------------------------------------------------------------------------


def _shared_junction_monitor() -> LaneMonitor:
    """The monitor of the 3 by 4 world told that rows 0 and 1 share the junction ``SJ0`` (accesses ``SA0`` and ``SA1``),
    nothing activated; its events are given to it by hand."""
    env = Environment(debug=True)
    w = lane_world(env, fleets={"B": ("SRC",)})
    rows = support_lanes(3, 4)
    lanes = (rows[0], replace(rows[1], junctions=("SJ0", "EJ1")), rows[2])
    return LaneMonitor(
        env,
        w.traffic,
        list(w.fleets.values()),
        w.vehicles,
        reference=reference_of(lane_graph(3, 4, "loop"), lane_zones(3, 4, "lane"), derive_corridors=True, rows=lanes),
        lanes=lanes,
        extents=dict.fromkeys(w.vehicles, 0.0),
        plain=set(w.vehicles),
    )


def _arrive(monitor: LaneMonitor, agv: str, source: str, target: str) -> None:
    monitor._arcs[agv] = (source, target)
    monitor._arrived(SimpleNamespace(agv=agv, node=target))  # type: ignore[arg-type]


def test_the_monitor_keeps_every_row_a_junction_serves() -> None:
    assert _shared_junction_monitor().access_of["SJ0"] == [(0, "SA0"), (1, "SA1")]


def test_a_row_left_onto_a_shared_junction_is_checked_for_the_right_row() -> None:
    """Leaving row 0 by ``SA0`` onto ``SJ0`` after entering it by ``EA0`` is reported, though ``SJ0`` is also row 1's
    junction (its single entry kept row 1 only); the leave counts as a row left while a vehicle waits for it when a
    vehicle waits for row 0's zone, not when it waits for row 1's, and a pass of ``SJ0`` counts when a vehicle waits for
    either row."""
    monitor = _shared_junction_monitor()
    monitor._entered["B-0"] = (0, "EA0")
    _arrive(monitor, "B-0", "SA0", "SJ0")
    assert [v[1:] for v in monitor.violations] == [("LANE left a row by the other access node", "B-0", "SA0")]
    monitor.violations.clear()

    monitor.row_waits["C-0"] = "lane:1"  # waits for the other row of the junction
    monitor._entered["B-0"] = (0, "SA0")
    _arrive(monitor, "B-0", "SA0", "SJ0")
    assert not monitor.violations and "a row left while a vehicle waits for it" not in monitor.features
    monitor.row_waits["C-0"] = "lane:0"
    monitor._entered["B-0"] = (0, "SA0")
    _arrive(monitor, "B-0", "SA0", "SJ0")
    assert not monitor.violations and "a row left while a vehicle waits for it" in monitor.features

    for zone in ("lane:0", "lane:1"):
        monitor.features.clear()
        monitor.row_waits["C-0"] = zone
        _arrive(monitor, "B-0", "SB", "SJ0")
        assert "a junction passed while a vehicle waits for its row" in monitor.features, zone


# --- a make-way move to another fleet's parking node ----------------------------------------------------------------


@pytest.mark.parametrize("own", [True, False])
def test_a_trip_to_another_fleets_parking_node_is_counted_and_not_a_trip_to_park_without_a_place(own: bool) -> None:
    """The make-way search may send a vehicle to the parking node of another fleet, where it holds no place. In world
    9940117 (a parking area per fleet) ``D-0`` is sent there at 0: the monitor counts the trip and reports nothing.
    Without the monitor's knowledge of each vehicle's own area (`parking_of`), the check of the random worlds reports it
    as a trip to park without a place."""
    spec = lane_world_spec(9_940_117)
    env = Environment(seed=spec.seed, log_level="CRITICAL")
    with env:
        world = build_lane_world(env, spec, policy="standard")
        monitor = lane_monitor(world)
        if not own:
            monitor.parking_of = {}
        env.activate()
        bounded(env, SCENARIO_STEPS)
        world.fleets["D"].send(world.agvs["D-0"], world.fleets["P"].parking_areas[0].node, "make_way")
        env.run(until=60.0)
        found = [violation[1:] for violation in monitor.violations]
        if own:
            assert found == [] and monitor.foreign_parking_trips == 1
            assert "a trip to another fleet's parking node" in monitor.features
        else:
            assert found == [("trip to park without a slot", "PPARK", "D-0")] and monitor.foreign_parking_trips == 0


def test_a_wait_for_a_row_standing_on_a_junction_shared_by_two_rows_is_reported_for_each_of_its_rows_only() -> None:
    """A vehicle on ``SJ0``, the junction of rows 0 and 1, that waits for either row's zone is reported; one that waits
    for row 2's zone is not (``SJ0`` is no gate of row 2); the wait is counted for the zone another vehicle holds."""
    for zone, reported in (("lane:0", True), ("lane:1", True), ("lane:2", False)):
        monitor = _shared_junction_monitor()
        monitor.bodies = {"B-0": SimpleNamespace(at="SJ0")}  # type: ignore[assignment]
        monitor.state[zone] = {"reserved_by": ["C-0"]}
        monitor._wait(SimpleNamespace(agv="B-0", resources=(zone,)))  # type: ignore[arg-type]
        assert [v[1:] for v in monitor.violations] == (
            [("LANE waited for a row on its access node or junction", "B-0", "SJ0")] if reported else []
        ), zone
        assert monitor.lane_waits == 1 and monitor.row_waits == {"B-0": zone}
