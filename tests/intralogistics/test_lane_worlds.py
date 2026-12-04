"""Random lane worlds (plan 2, Task 27, Step 4): the first 20 worlds of the lane stress run under both traffic policies
with no monitor violation and end, at their horizon or with a ``RunFailure``; each lane check of the `LaneMonitor`
reports a run built to break it; rows held by a vehicle with no mission are counted (ruling R4); and a run that does
not end within its bound of steps is reported as such."""

from __future__ import annotations

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.pallet import create_pallet
from tests.intralogistics.lane_support import lane_graph, lane_world, lane_zones
from tests.intralogistics.lane_worlds import (
    AISLES,
    HORIZON,
    LaneMonitor,
    lane_world_spec,
    reference_of,
    run_lane_world,
    support_lanes,
)
from tests.intralogistics.pallet_support import SKU_A
from tests.intralogistics.test_lanes import POLICIES, assign, run_row

SEEDS = range(9_940_000, 9_940_020)


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("seed", SEEDS)
def test_the_first_lane_worlds_run_clean_and_end(seed: int, policy: str) -> None:
    """No violation; the run returns at its horizon or fails with ``RunFailure("deadlock")``, the one kind these
    worlds may end with (a ``stalled`` or ``invalid_decision`` would be a defect of the world or its controller)."""
    record = run_lane_world(lane_world_spec(seed), policy=policy)  # type: ignore[arg-type]
    assert record.violations == ()
    assert record.outcome in ("returned", "failed")
    if record.outcome == "failed":
        assert record.failure is not None and record.failure[0] == "deadlock"
    else:
        assert record.failure is None and record.now == HORIZON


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
        reference=reference_of(lane_graph(3, 4, "loop"), lane_zones(3, 4, "lane"), derive_corridors=True),
        lanes=support_lanes(3, 4),
        extents=dict.fromkeys(w.vehicles, 0.0),
        plain=set(w.vehicles),
    )
    env.activate()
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
    """R4: B-0 drops off at P(0,1), its mission concludes at 9 and nothing moves it (no rest slot): it holds row 0 with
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
            reference=reference_of(lane_graph(3, 4, "loop"), lane_zones(3, 4, "lane"), derive_corridors=True),
            lanes=support_lanes(3, 4),
            extents=dict.fromkeys(w.vehicles, 0.0),
            plain=set(w.vehicles),
            bound=bound,
        )
        env.activate()
        assign("source", (0, 1), "B-0")(w)
        env.run(until=100.0)
        monitor.close(100.0)
        assert monitor.held == held and not monitor.violations
