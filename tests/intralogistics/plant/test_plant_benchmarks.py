"""Smoke tests of the plant's benchmarks: each runs a small part of its measurement and
reports it. The measurements themselves are not tests.

``benchmarks/plant_policy_safety.py``: two worlds of the legality benchmark, run in this process.
``benchmarks/plant_deadlock_survey.py``: one seed of each part of the transverse plant's survey, each in a fresh worker
process, and its summary; the families' rows checked against the test support's.
``benchmarks/plant_load.py``: the load plant (``sr04_config()``) on seed 20261129 to 200,000 s, with and without a
trace, each in a fresh worker process with ``PlantInvariants``, and its report.
``benchmarks/plant_reference_table.py``: the two small plants on one seed in fresh worker processes, and the table's
format from rows made by hand.
``benchmarks/bounded_runs.py``: the parent's bound of a run, with the standard library's functions as targets, and a
run of each of the reference table and the realistic-seeds benchmark that the limit cuts.
``benchmarks/plant_realistic_seeds.py``: one seed of the example in a fresh worker process with both variants, and the
variants' wrappers and the lines' states in this process on the small reference plant.

The scripts name the reference plants ``sr01`` to ``sr04`` in their options and their output, so those names stand
here as values.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import signal
import subprocess
import sys
import time
from collections.abc import Generator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from benchmarks import (
    bounded_runs,
    plant_deadlock_survey,
    plant_load,
    plant_policy_safety,
    plant_realistic_compare,
    plant_realistic_seeds,
    plant_reference_table,
)
from simulatte.intralogistics.events import TrafficDeadlock
from simulatte.intralogistics.plant import Dist, builtin_demand, plant_environment, policy
from simulatte.intralogistics.plant.reference import AssignAtRelease, AssignAtRetrievalStart
from simulatte.statistics import Estimate
from simulatte.trace import Trace
from tests.intralogistics.plant.named import REFERENCE_SET, FixedComposer, area_assignment, area_assignment_text
from tests.intralogistics.plant.support import POINT_VEHICLES, SR01_ROWS, SR03A_ROWS, plant_with, sr01_config

# The lines these tests run are the library's, covered by the rest of the suite: they run without coverage's tracer
# (`pause_coverage`, see `tests/conftest.py`).
pytestmark = pytest.mark.pause_coverage


@pytest.mark.skipif(sys.platform == "win32", reason="the wall-clock limit uses SIGALRM (POSIX only)")
@pytest.mark.timeout(240)
def test_plant_policy_safety_runs_two_worlds(capsys: pytest.CaptureFixture[str]) -> None:
    """Two worlds from 9961000, in this process (one job), exit 0 and report their outcomes, the deadlocks by shape
    and by policy, and the runs that stood still."""
    status = plant_policy_safety.main(
        ["--worlds", "2", "--first", "9961000", "--jobs", "1", "--limit", "200", "--no-invariants"]
    )
    out = capsys.readouterr().out
    assert status == 0, out
    assert "worlds 2 (seeds 9961000..9961001), run 2, cut 0, raised 0" in out
    assert "illegal (invalid_decision, stalled, a wait for a row, a deadlock holding a lane zone): 0" in out
    lines = ("outcomes: ", "deadlocks by shape: ", "congestion on: ", "congestion off ", "by charging: ", "by rest: ")
    lines += ("by area_assignment: worlds [",)
    for line in (*lines, "waits naming a lane zone: held 0, gated 0", "stood still"):
        assert line in out
    assert out.rstrip().endswith("exit status 0")


def test_plant_policy_safety_reports_an_illegal_world(capsys: pytest.CaptureFixture[str]) -> None:
    """The exit status is 1 for a world whose outcome is illegal or that raised, and the report lists it."""
    rows = [
        {
            "seed": 1,
            "kind": "invalid_decision",
            "shape": None,
            "diagnosis": "d",
            "time": 1.0,
            "lane_waits": ["1.0: AB-1, before entering B:4, waits for ['lane:SA0.0:1'] (gated)"],
            "bundled_waits": 2,
            "leaving_waits": 3,
            "kpis": {},
            "policies": {"traffic": "WaitOnly", "rest": "NearestParking"},
            "drawn": {"congestion": True},
            "illegal": True,
            "wall": 1.0,
        },
        {"seed": 2, "raised": "ValueError: x"},
        {"seed": 3, "cut": True, "wall": 9.0},
    ]
    assert plant_policy_safety.report(rows, range(1, 4)) == 1
    out = capsys.readouterr().out
    assert "ILLEGAL seed 1: invalid_decision" in out and "RAISED seed 2: ValueError: x" in out
    assert "seeds cut: 3" in out
    assert (
        "congestion on: 1 worlds" in out
        and "waits naming a lane zone: held 0, gated 1 (waits for a row); bundled 2; leaving 3" in out
    )


@pytest.mark.skipif(sys.platform == "win32", reason="the wall-clock limit uses SIGALRM (POSIX only)")
@pytest.mark.timeout(60)  # measured: 3.8 s with its two fresh worker processes
def test_plant_deadlock_survey_runs_two_seeds(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The survey's constant part on seed 20261129 (the transverse plant with an order every 300 s) and its random part
    on 9960400 (``DrawnDemand``), each in a fresh worker process: both reach 3600 with no failure, and each JSON line
    holds the outcome, the KPIs the record needs, the two standstill rules and the lines' wait for a pick-up; the
    summary reads them back."""
    out, traces = tmp_path / "survey.jsonl", tmp_path / "traces"
    argv = ["--seeds", "20261129", "--random", "9960400", "--jobs", "2", "--limit", "200", "--out", str(out)]
    assert plant_deadlock_survey.main([*argv, "--trace", "20261129", "--trace-dir", str(traces)]) == 0
    printed = capsys.readouterr().out
    assert "a fresh process per run" in printed and printed.rstrip().endswith("exit status 0")
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [(row["family"], row["part"], row["seed"], row["outcome"]) for row in rows] == [
        ("sr03a-d", "constant", 20261129, "completed"),
        ("sr03a-drawn", "random", 9960400, "completed"),
    ]
    for row in rows:
        assert row["end"] == 3600.0 and row["traffic"] == "wait-only" and row["invariants"] is True
        assert row["standstill"] == {"stuck_and_open": False, "open_or_idle": False}
        kpis = row["kpis"]
        for name in (
            "fleet-AB/stuck_waits",
            "fleet-C/stuck_waits",
            "coordinator/traffic_wait_open_max",
            "coordinator/time_since_last_mission",
            "coordinator/orders_due_completed",
            "coordinator/a_mission_time_mean",
            "fleet-AB/waits",
            "fleet-AB/deadlocks_resolved",
            "fleet-AB/give_ups",
        ):
            assert name in kpis, name
        assert sorted(row["line_wait"]) == ["stand-L1", "stand-L2", "stand-L3"] and row["window"] == 3600.0
        assert all(0.0 <= share <= 1.0 for share in row["line_wait_share"].values())
        assert row["orders_completed"] > 0 and row["interpreter"].startswith(("CPython", "PyPy"))
        assert (row["deadlocks_resolved"], row["deadlocks_unresolved"]) == (0, 0)
        assert row["demand_trace"].startswith("sha256:") and row["commit"]
    assert rows[0]["orders_issued"] == 11  # an order every 300 s, from 300 to 3300 s
    # the trace of the seed asked for, and none of the other
    assert "trace" not in rows[1]
    trace = Trace.open(rows[0]["trace"])
    assert Path(rows[0]["trace"]).parent == traces and trace.fingerprint is not None
    assert plant_deadlock_survey.main(["--summary", str(out)]) == 0
    summary = capsys.readouterr().out
    assert (
        "family sr03a-d (part constant, traffic wait-only, policy named, area assignment AssignAtRetrievalStart, "
        "invariants True; commit " in summary
    )
    assert summary.count("failure rate 0/1 (0.0 %); residual deadlocks 0, other 0") == 2
    assert "REPEATED" not in summary and f"traces: {rows[0]['trace']}" in summary
    # --out appends: a second file read with the first repeats every row, which the summary flags
    assert plant_deadlock_survey.main(["--summary", str(out), str(out)]) == 0
    assert capsys.readouterr().out.count("REPEATED 2 rows of ('sr03a-") == 2


def test_plant_deadlock_survey_reports_failures_and_defects(capsys: pytest.CaptureFixture[str]) -> None:
    """The summary lists each failure with its shape and diagnosis, the runs that stood still with their rules, and the
    runs cut or raised; its status is 1 for a ``stalled`` (a defect) or a run that raised."""
    base = {"traffic": "wait-only", "policy": "named", "invariants": True, "interpreter": "CPython", "wall": 1.0}
    failure = {
        "kind": "deadlock",
        "shape": "residual",
        "time": 3512.1,
        "vehicles": ["AB-1"],
        "nodes": {"AB-1": "B:5"},
        "held": {},
        "requested": {},
        "diagnosis": "d",
    }
    rows = [
        {**base, "family": "f", "label": "seed=1", "seed": 1, "outcome": "deadlock", "failure": failure, "kpis": {}},
        {
            **base,
            "family": "f",
            "label": "seed=2",
            "seed": 2,
            "outcome": "stood_still",
            "standstill": {"stuck_and_open": False, "open_or_idle": True},
            "kpis": {"coordinator/time_since_last_mission": 700.0},
            "orders_completed": 3,
            "orders_issued": 5,
        },
        {**base, "family": "f", "label": "seed=3", "seed": 3, "outcome": "cut"},
        {**base, "family": "f", "label": "seed=3", "seed": 3, "outcome": "cut"},
        {
            **base,
            "family": "f",
            "label": "seed=4",
            "seed": 4,
            "outcome": "stalled",
            "failure": {**failure, "kind": "stalled", "shape": None},
        },
    ]
    assert plant_deadlock_survey.summarize(rows) == 1
    out = capsys.readouterr().out
    # a row without an area assignment is read as a run under AssignAtRelease
    assert "REPEATED 2 rows of ('f', None, 'seed=3', 3, 'wait-only', 'named', 'AssignAtRelease')" in out
    assert "failures by kind and shape: deadlock/residual 1, stalled 1" in out
    assert "failure rate 2/5 (40.0 %); residual deadlocks 1, other 1" in out
    assert "seed=1 (seed 1) deadlock residual at 3512.100" in out and "stood still (limit 600 s): 1" in out
    assert "cut, past the step cap or raised: seed=3" in out and "DEFECT seed=4" in out


def test_the_survey_families_rows() -> None:
    """The rows of the survey's families: spacing 600 gives the small reference plant's rows and spacing 300 those of
    the transverse plant with an order every 300 s; the probe draws whole seconds below 3600 with six pallets an order;
    the load plant's rows are drawn
    below 3,196,800 s with a deadline 7200 s after the appointment, at most 345,600 s after the issue; and the table's
    run counts."""
    assert plant_deadlock_survey.spacing_rows(600, 7)[:6] == SR01_ROWS
    assert plant_deadlock_survey.spacing_rows(300, 10) == SR03A_ROWS
    rows = plant_deadlock_survey.probe_rows(0, 600)
    times = [t for t, _ in rows]
    assert times == sorted(times) and all(t == int(t) and 0 < t < 3600 for t in times)
    assert all(sum(q for _, q in composition) == 6 and all(q > 0 for _, q in composition) for _, composition in rows)
    orders = plant_deadlock_survey.sr04_rows(20261129)
    assert orders and all(order.issue < 3196800 for order in orders)
    assert all(order.deadline == order.appointment + 7200 for order in orders)
    assert all(172800 <= order.appointment - order.issue <= 345600 for order in orders)
    counts = {name: len(family.runs) for name, family in plant_deadlock_survey.FAMILIES.items()}
    small = ("sr01-fixed", "sr01_nb2-fixed", "sr01_nb2-random", "sr01_shared-fixed", "sr01_shared-random")
    assert all(counts[name] == 50 for name in (*small, "sr03a-fixed", "sr03a-seed", "sr03a-random", "sr04"))
    assert {name: counts[name] for name in ("sr04c-drawn", "sr04y-drawn", "sr04-shared", "sr04x-drawn", "swap")} == {
        "sr04c-drawn": 30,
        "sr04y-drawn": 20,
        "sr04-shared": 30,
        "sr04x-drawn": 30,
        "swap": 3,
    }
    assert len(plant_deadlock_survey.FAMILIES) == 23  # the survey's constant part and its 22 families


def test_the_survey_runs_with_point_vehicles_on_request(capsys: pytest.CaptureFixture[str]) -> None:
    """``--point-vehicles`` makes every run's specification carry the flag, and the run's configuration then has the
    overrides of ``POINT_VEHICLES`` (no length, gap, width or passing speed) where the reference plant has bodies; the
    summary keeps the two kinds of run apart."""
    bodies = plant_deadlock_survey.specs_of(_survey_args(False))
    points = plant_deadlock_survey.specs_of(_survey_args(True))
    assert [spec.point_vehicles for spec in bodies] == [False] and [spec.point_vehicles for spec in points] == [True]
    family = plant_deadlock_survey.FAMILIES["sr01-fixed"]
    with_bodies = plant_deadlock_survey.configuration(bodies[0], family)[0]
    without = plant_deadlock_survey.configuration(points[0], family)[0]
    assert with_bodies.fleets.A.vehicle_length > 0 and with_bodies.network.passing_speed is not None
    assert without == with_bodies.with_overrides(POINT_VEHICLES)
    assert without.fleets.A.vehicle_length == 0 and without.network.passing_speed is None
    base = {"family": "f", "traffic": "wait-only", "policy": "named", "invariants": True, "interpreter": "CPython"}
    base |= {
        "label": "seed=1",
        "seed": 1,
        "outcome": "completed",
        "wall": 1.0,
        "kpis": {},
        "orders_completed": 1,
        "orders_issued": 1,
    }
    rows = [
        {**base},
        {**base, "point_vehicles": True},
    ]
    assert plant_deadlock_survey.summarize(rows) == 0
    out = capsys.readouterr().out
    assert "REPEATED" not in out and out.count("family f (") == 2 and "point vehicles, invariants True" in out


def test_the_survey_refuses_point_vehicles_for_the_swap_family(capsys: pytest.CaptureFixture[str]) -> None:
    """The ``swap`` family builds its own vehicles, so ``--point-vehicles`` with it is an argument error, also when
    other batches are asked for in the same command, and nothing runs."""
    for extra in ([], ["--seeds", "20261129"]):
        with pytest.raises(SystemExit) as raised:
            plant_deadlock_survey.main(["--family", "swap", "--point-vehicles", *extra])
        assert raised.value.code == 2
        assert "has its own vehicles" in capsys.readouterr().err


def _survey_args(point_vehicles: bool) -> argparse.Namespace:
    """The arguments of the survey's ``main`` for the first run of family ``sr01-fixed``, as ``specs_of`` reads them."""
    return argparse.Namespace(
        traffic="wait-only",
        policy="named",
        area_assignment="AssignAtRetrievalStart",
        log_level="ERROR",
        commit=None,
        point_vehicles=point_vehicles,
        trace=None,
        trace_dir=None,
        seeds=None,
        random=None,
        family="sr01-fixed",
        first=1,
        invariants="default",
        limit=None,
    )


def test_a_deadlock_across_two_fleets_is_counted_once() -> None:
    """``TrafficKPIs`` counts a ``traffic.deadlock`` in every fleet with a vehicle in it, so its per-fleet counts summed
    count a deadlock across fleets A and B twice; the survey's ``DeadlockCount`` counts each event once, resolved when
    it has a victim and unresolved when its action is ``unresolved``, and only from the window's start. The small
    reference plant with no orders, its collectors attached, and three deadlocks emitted by script: one resolved across
    A-1 and B-1 at 10, one unresolved within B at 20, one resolved before the window (which starts at 5) at 2."""
    config = sr01_config().replace("run.warm_up", 5)
    plant = plant_with(config)
    env = plant.env
    collectors = plant.attach_kpis()
    count = plant_deadlock_survey.DeadlockCount(5.0)
    env.bus.subscribe(count, (TrafficDeadlock,))

    def script() -> Generator[Any, Any, None]:
        yield env.timeout(2)
        env.emit(TrafficDeadlock(agvs=("A-1", "B-1"), victim="B-1", action="step_aside"))
        yield env.timeout(8)
        env.emit(TrafficDeadlock(agvs=("A-1", "B-1"), victim="A-1", action="reroute"))
        yield env.timeout(10)
        env.emit(TrafficDeadlock(agvs=("B-1",), victim=None, action="unresolved"))

    env.activate()
    env.process(script())
    env.run(until=30)
    scalars = {name: value for kpis in collectors.traffic.values() for name, value in kpis.scalars().items()}
    per_fleet = {name: value for name, value in scalars.items() if name.endswith("/deadlocks_resolved")}
    assert per_fleet == {
        "fleet-A/deadlocks_resolved": 1.0,
        "fleet-B/deadlocks_resolved": 1.0,
        "fleet-C/deadlocks_resolved": 0.0,
    }
    assert sum(per_fleet.values()) == 2.0  # one event, counted by fleets A and B
    assert (count.resolved, count.unresolved) == (1, 1)


@pytest.mark.skipif(sys.platform == "win32", reason="the caller's timer is ITIMER_REAL, which exists on POSIX only")
def test_the_swap_runs_in_this_process_and_keeps_the_callers_timer(capsys: pytest.CaptureFixture[str]) -> None:
    """``--in-process`` runs the parking and station swap (``test_swap.py``) here under ``StandardTrafficPolicy``: each
    of the three delays reaches its horizon with one deadlock resolved; the swap attaches no collector, so its waits
    print ``-`` and not 0. The caller's ``ITIMER_REAL`` is running again afterwards, less the time the runs took."""
    fired: list[int] = []
    previous = signal.signal(signal.SIGALRM, lambda signum, frame: fired.append(signum))
    signal.setitimer(signal.ITIMER_REAL, 1000.0)
    try:
        status = plant_deadlock_survey.main(["--family", "swap", "--traffic", "standard", "--in-process"])
        remaining = signal.getitimer(signal.ITIMER_REAL)[0]
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    assert status == 0 and fired == [] and 900.0 < remaining < 1000.0
    out = capsys.readouterr().out
    assert out.count("completed at 1200.000") == 3 and "in this process" in out
    assert (
        "family swap (part -, traffic standard, policy test_swap, area assignment test_swap, invariants False; commit "
        in out
    )
    assert "traffic waits -, stuck waits -, give-ups - (summed over fleets); deadlocks resolved 1.000" in out


def _load_row(tmp_path: Path, capsys: pytest.CaptureFixture[str], *flags: str) -> dict[str, Any]:
    """The load plant on seed 20261129 to 200,000 s (its first order is released at 187,356 s), in a
    fresh worker process with ``PlantInvariants`` after every event: the run's one JSON line, after checking what both
    smoke tests check."""
    out = tmp_path / "load.jsonl"
    argv = ["--seeds", "20261129", "--horizon", "200000", "--invariants", "on", "--limit", "200", "--out", str(out)]
    assert plant_load.main([*argv, *flags]) == 0
    printed = capsys.readouterr().out
    assert "a fresh process per run" in printed and printed.rstrip().endswith("exit status 0")
    (row,) = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert (row["seed"], row["outcome"], row["end"], row["invariants"]) == (20261129, "completed", 200000.0, True)
    assert row["horizon"] == 200000.0 and row["window"] == 200000.0 and row["traffic"] == "wait-only"
    assert row["standstill"] == {"stuck_and_open": False, "open_or_idle": False}
    # what the benchmark measures of a run
    assert row["wall"] > 0 and row["steps"] > 0 and row["events_emitted"] > 0 and row["max_rss_bytes"] > 0
    assert row["step_cap"] == plant_load.STEPS and row["steps"] < row["step_cap"]
    assert row["invariants_checked"] > 0  # PlantInvariants looked at every domain event
    assert row["steps_per_second"] > 0 and row["simulated_per_wall"] > 0
    assert row["bytes"]["demand_trace"] > 0
    assert row["pallets_created"] > 0 and row["pallets_created_in_window"] == row["pallets_created"]
    assert row["missions_concluded"] > 0
    assert sum(row["missions_by_type"].values()) == row["missions_concluded"]  # the window is the run
    final = row["final"]
    for name in ("backlog_past_deadline", "backlog_not_past_deadline", "trucks_in_yard", "trucks_at_docks"):
        assert final[name] >= 0, name
    assert final["ready_pallets_waiting"] >= 0 and final["rack_slots"] == 960
    assert 0 <= final["rack_occupied"] <= final["rack_slots"]
    staging = row["staging"]  # the orders' staging against their appointments
    assert staging["orders_staged"] >= 0 and 0 <= staging["staged_after_appointment"] <= staging["orders_staged"]
    assert staging["staged_after_appointment_max"] >= 0.0 and staging["past_appointment_not_staged"] >= 0
    kpis = row["kpis"]
    for name in (
        "coordinator/orders_due_completed",
        "coordinator/a_mission_time_mean",
        "coordinator/traffic_wait_open_max",
        "coordinator/time_since_last_mission",
        "fleet-A/stuck_waits",
        "fleet-C/stuck_waits",
    ):
        assert name in kpis, name
    assert sorted(row["line_wait"]) == ["stand-L1", "stand-L2"]
    assert all(0.0 <= share <= 1.0 for share in row["line_wait_share"].values())
    assert row["orders_issued"] > 0 and row["demand_trace"].startswith("sha256:") and row["commit"]
    machine = row["machine"]
    assert machine["interpreter"].startswith(("CPython", "PyPy")) and machine["packages"]["simulatte"]
    assert len(row["load_before"]) == 3 and len(row["load_after"]) == 3
    return row


@pytest.mark.skipif(sys.platform == "win32", reason="the wall-clock limit uses SIGALRM (POSIX only)")
@pytest.mark.timeout(120)  # measured: 22.5 s with its fresh worker process and PlantInvariants
def test_plant_load_runs_the_load_plant_without_a_trace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``--seeds 20261129 --horizon 200000``: a well-formed report with pallets created and missions concluded, and no
    events trace written."""
    row = _load_row(tmp_path, capsys)
    assert row["trace"] is False and row["bytes"]["events_trace"] is None and "kept" not in row
    assert row["digest"] is None  # no digest is computed without a trace recorder


@pytest.mark.skipif(sys.platform == "win32", reason="the wall-clock limit uses SIGALRM (POSIX only)")
@pytest.mark.timeout(120)  # measured: 24.3 s with its fresh worker process and PlantInvariants
def test_plant_load_runs_the_load_plant_with_a_trace(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The same with ``--trace``: the events trace's bytes are reported, and the trace kept with ``--keep`` opens and
    holds the run's fingerprint; ``--summary`` reads the line back."""
    keep = tmp_path / "kept"
    row = _load_row(tmp_path, capsys, "--trace", "--keep", str(keep))
    assert row["trace"] is True and row["bytes"]["events_trace"] > 0
    trace = Trace.open(row["kept"]["events_trace"])
    assert Path(row["kept"]["events_trace"]).stat().st_size == row["bytes"]["events_trace"]
    assert trace.fingerprint is not None and trace.outcome == "completed"
    assert row["digest"] == trace.fingerprint.digest and len(row["digest"]) > 0  # the run's identity in one field
    assert plant_load.main(["--summary", str(tmp_path / "load.jsonl")]) == 0
    summary = capsys.readouterr().out
    assert (
        "seed 20261129 (wait-only, named, AssignAtRetrievalStart, trace, invariants on): completed at 200000.000"
        in summary
    )


@pytest.mark.skipif(sys.platform == "win32", reason="the wall-clock limit uses SIGALRM (POSIX only)")
@pytest.mark.timeout(60)  # measured: 3.3 s with its fresh worker process
def test_plant_load_records_a_cut_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``--limit 3`` cuts the load plant on its way to the end of its observation: the row says ``cut`` with the steps
    the run took (not the cap) and the instant it reached, and both the batch's report and ``--summary`` print it."""
    out = tmp_path / "cut.jsonl"
    assert plant_load.main(["--seeds", "20261129", "--limit", "3", "--out", str(out)]) == 0
    (row,) = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert row["outcome"] == "cut" and row["step_cap"] == plant_load.STEPS
    assert 0 < row["steps"] < row["step_cap"] and 0.0 < row["end"] < row["horizon"] == plant_load.T_1
    assert row["steps_per_second"] == pytest.approx(row["steps"] / row["wall"], rel=1e-12)
    assert "standstill" not in row and row["kpis"]
    printed = capsys.readouterr().out
    assert (
        f"seed 20261129 (wait-only, named, AssignAtRetrievalStart, no trace, invariants off): cut at {row['end']:.3f}"
        in printed
    )
    assert plant_load.main(["--summary", str(out)]) == 0
    assert f"steps {row['steps']:,}," in capsys.readouterr().out


def test_the_profile_parts_are_read_from_the_checkout_and_site_packages() -> None:
    """A function's part comes from its path inside this checkout (``src/`` left out) or after ``site-packages/``,
    never from a ``simulatte/`` anywhere in the path: the checkout's own path may contain one."""
    root = plant_load.ROOT
    venv = root / ".venv" / "lib" / "python3.14" / "site-packages"
    assert plant_load.part_of(str(root / "src/simulatte/intralogistics/plant/reference.py")) == "reference policies"
    assert plant_load.part_of(str(root / "src/simulatte/intralogistics/plant/kpis.py")) == "KPIs"
    assert plant_load.part_of(str(root / "src/simulatte/runner.py")) == "other simulatte"
    assert plant_load.part_of(str(venv / "simpy" / "core.py")) == "SimPy"
    assert plant_load.part_of(str(venv / "simulatte" / "kpi.py")) == "KPIs"  # an installed simulatte
    assert plant_load.part_of(str(root / "benchmarks" / "plant_load.py")) == "benchmark and tests"
    assert plant_load.part_of(str(root / "tests" / "intralogistics" / "plant" / "support.py")) == "benchmark and tests"
    for outside in ("/opt/simulatte/lib/python3.14/heapq.py", "~", "/srv/simulatte/simpy/core.py"):
        assert plant_load.part_of(outside) == plant_load.OTHER, outside


def test_plant_load_reports_failures_and_profiles(capsys: pytest.CaptureFixture[str]) -> None:
    """The report of rows given by hand: a deadlock with its diagnosis, a run that stood still, a run that raised
    before measuring anything, and a profile's shares with its overhead against the unprofiled run of the same seed;
    the status is 1 for a ``stalled`` and for a raised run."""
    base = {
        "seed": 1,
        "traffic": "wait-only",
        "policy": "named",
        "trace": False,
        "profile": False,
        "invariants": False,
        "wall": 10.0,
        "load_before": [0.5, 0.5, 0.5],
        "load_after": [0.6, 0.5, 0.5],
    }
    failure = {"kind": "deadlock", "shape": "residual", "time": 5.0, "vehicles": ["C-1"], "diagnosis": "d"}
    profile = {
        "total": 30.0,
        "own": {"reference policies": 3.0, "routing": 6.0},
        "cumulative": {"reference decide": 9.0},
        "top": [{"function": "reference.py:choose", "own": 2.0, "cumulative": 2.5, "calls": 7}],
    }
    rows = [
        {**base, "outcome": "deadlock", "failure": failure, "end": 5.0},
        {**base, "seed": 2, "outcome": "stood_still", "standstill": {"stuck_and_open": True, "open_or_idle": False}},
        {**base, "seed": 3, "outcome": "raised", "raised": "Traceback ...\nValueError: bad log level"},
        {**base, "seed": 2, "profile": True, "outcome": "completed", "wall": 25.0, "profiled": profile},
        {**base, "seed": 4, "outcome": "stalled", "failure": {**failure, "kind": "stalled", "shape": None}},
    ]
    assert plant_load.summarize(rows) == 1
    out = capsys.readouterr().out
    assert "seed 1 (wait-only, named, AssignAtRelease, no trace, invariants off): deadlock at 5.000" in out
    assert "FAILURE deadlock residual at 5.000: vehicles ['C-1']; d" in out
    assert "STOOD STILL by stuck_and_open" in out
    assert (
        "seed 3 (wait-only, named, AssignAtRelease, no trace, invariants off): raised" in out
        and "RAISED ValueError: bad log" in out
    )
    assert "DEFECT seed 3: raised" in out
    assert "profile of seed 2: 30.000 s profiled, wall 25.0 s against 10.0 s unprofiled (x2.50)" in out
    assert "routing 20.0 %" in out and "reference decide 30.0 %" in out and "reference.py:choose" in out
    assert "DEFECT seed 4: stalled" in out


@pytest.mark.timeout(60)  # measured: 4 s with its four fresh worker processes
def test_plant_reference_table_runs_two_scenarios(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The two small plants (``sr01`` and ``sr02`` to the script) on seed 20261129 under both area assignment
    policies, each run in a fresh worker process: the table goes to standard output and to ``--out`` equal, in three
    parts, with the area assignment, the demand trace's hash, the platform and the interpreter of the worker, and
    ``--json`` holds one record per run."""
    out, runs = tmp_path / "table.md", tmp_path / "runs.jsonl"
    argv = [
        "--scenarios",
        "sr01",
        "sr02",
        "--seeds",
        "20261129",
        "--jobs",
        "2",
        "--out",
        str(out),
        "--json",
        str(runs),
    ]
    assert plant_reference_table.main(argv) == 0
    captured = capsys.readouterr()
    assert captured.out == out.read_text(encoding="utf-8") and "exit status 0" in captured.err
    for heading in ("**Runs**", "**Orders, missions and the lines' wait**", "**Fleets and traffic**"):
        assert heading in captured.out
    rows = [json.loads(line) for line in runs.read_text(encoding="utf-8").splitlines()]
    assert [(row["scenario"], row["area_assignment"], row["outcome"], row["end"]) for row in rows] == [
        ("sr01", "AssignAtRelease", "completed", 3600.0),
        ("sr01", "AssignAtRetrievalStart", "completed", 3600.0),
        ("sr02", "AssignAtRelease", "completed", 3600.0),
        ("sr02", "AssignAtRetrievalStart", "completed", 3600.0),
    ]
    for row in rows:
        assert row["demand_trace"] in captured.out and row["demand_trace"].startswith("sha256:")
        assert row["interpreter"] in captured.out and row["platform"] in captured.out
        assert "coordinator/pickup_wait_share" in row["kpis"]
        assert row["area_assignment"] in captured.out
    # the first plant has no battery and no energy; the second charges its three vehicles
    sr01, sr02 = (
        line
        for line in captured.out.splitlines()
        if line.startswith(
            ("| sr01 | 20261129 | AssignAtRetrievalStart | A ", "| sr02 | 20261129 | AssignAtRelease | A ")
        )
    )
    assert sr01.endswith("| 0 / 0 | - |") and not sr02.endswith("| - |")
    # The figures of the two KPI tables (no platform column; fixed demand) are those of the reference plants' page, for
    # both area assignment policies. The page shows them in one narrower table, without the seed, with each plant
    # under its plain name, and says in a sentence that no run has a late order, a stuck wait or a deadlock. It names
    # the demand of each plant by the hash the script prints.
    page = (
        Path(plant_reference_table.__file__)
        .resolve()
        .parents[1]
        .joinpath("docs/plant/reference/reference-plants.md")
        .read_text(encoding="utf-8")
    )
    kpi_rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in captured.out.split("**Orders, missions")[1].splitlines()
        if line.startswith("| sr0")
    ]
    orders, fleets = kpi_rows[:4], kpi_rows[4:]
    assert len(kpi_rows) == 8 and all(len(row) == 12 for row in orders) and all(len(row) == 8 for row in fleets)
    names = {"sr01": "small", "sr02": "with batteries"}
    shown = []
    for order_row, fleet_row in zip(orders, fleets, strict=True):
        plant, seed, area, due, completed, late, _, _, missions, _, stock, _ = order_row
        assert fleet_row[:3] == [plant, seed, area] and late == "0.000"
        waits, stuck, deadlocks = fleet_row[4:7]
        assert (stuck, deadlocks) == ("0", "0 / 0")
        shown.append(f"| {names[plant]} | {area} | {due} / {completed} | {missions} | {stock} | {waits} |")
    assert all(row in page for row in shown) and "No run has a late order, a stuck wait or a deadlock" in page
    assert all(f"`{row['demand_trace']}`" in page for row in rows)
    assert [row[2] for row in kpi_rows] == ["AssignAtRelease", "AssignAtRetrievalStart"] * 4


def test_plant_reference_table_formats_rows_and_flags_runs() -> None:
    """The table is a pure function of the rows: it orders them by scenario and seed, writes ``-`` for a KPI that is
    absent, gives the rack stock's mean and maximum, sums the traffic counts over the fleets and lists a run
    that did not complete; the guide's filter of a standstill reads the idle rule only while work is pending."""
    kpis = {
        "coordinator/observed_duration": 3600.0,
        "coordinator/orders_due": 2.0,
        "coordinator/orders_due_completed": 2.0,
        "coordinator/a_mission_time_mean": 26.04,
        "coordinator/pickup_wait_share": 0.2593,
        "coordinator/rack_occupancy_mean": 1.62,
        "coordinator/rack_occupancy_max": 6.0,
        "fleet-A/utilization": 0.25,
        "fleet-B/utilization": 0.5,
        "fleet-A/waits": 3.0,
        "fleet-B/waits": 4.0,
        "fleet-A/stuck_waits": 0.0,
        "fleet-B/stuck_waits": 0.0,
    }
    first, second = "AssignAtRelease", "AssignAtRetrievalStart"
    base = {"outcome": "completed", "platform": "P", "interpreter": "I", "end": 3600.0, "demand_trace": "sha256:ab"}

    def completed(scenario: str, seed: int, area: str, resolved: int) -> dict[str, Any]:
        return {
            **base,
            "scenario": scenario,
            "seed": seed,
            "area_assignment": area,
            "kpis": kpis,
            "deadlocks_resolved": resolved,
            "deadlocks_unresolved": 0,
        }

    rows = [
        completed("sr04", 2, first, 1),
        completed("sr01", 9, second, 0),
        completed("sr01", 9, first, 0),
        {
            "scenario": "sr01",
            "seed": 1,
            "area_assignment": first,
            "outcome": "raised",
            "raised": "x\nValueError: no",
            "platform": "P",
            "interpreter": "I",
        },
    ]
    text = plant_reference_table.table(rows)
    lines = [line for line in text.splitlines() if line.startswith("| sr0")]
    assert [line.split("|")[1:4] for line in lines[:4]] == [
        [" sr01 ", " 1 ", f" {first} "],
        [" sr01 ", " 9 ", f" {first} "],
        [" sr01 ", " 9 ", f" {second} "],
        [" sr04 ", " 2 ", f" {first} "],
    ]
    assert f"| sr01 | 9 | {second} | 3600 | 3600 | completed | `sha256:ab` | P | I |" in text
    assert f"| sr01 | 1 | {first} | - | - | raised | - | P | I |" in text
    assert f"| sr01 | 9 | {first} | 2 | 2 | - | - | - | 26.0 / - / - | - | 1.6 / 6 | 0.259 |" in text
    assert (
        f"| sr01 | 9 | {second} | A 0.250 / B 0.500 | 7 | 0 | 0 / 0 | - |" in text
        and f"| sr04 | 2 | {first} | A 0.250 / B 0.500 | 7 | 0 | 1 / 0 | - |" in text
    )
    assert plant_reference_table.problems(rows) == [f"sr01 seed 1 {first}: raised: ValueError: no"]
    lull = {"coordinator/time_since_last_mission": 700.0}
    assert not plant_reference_table.stood_still(lull)
    assert plant_reference_table.stood_still(lull | {"coordinator/orders_incomplete": 1.0})
    assert plant_reference_table.stood_still({"coordinator/traffic_wait_open_max": 600.0})
    assert plant_reference_table.stood_still({"coordinator/traffic_wait_open_max": 5.0, "fleet-A/stuck_waits": 1.0})


@pytest.mark.timeout(60)
def test_plant_reference_table_lists_a_run_the_limit_cuts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A limit shorter than the run: the parent stops the worker, the run is listed as ``cut`` with no figures, and the
    exit status is 1."""
    runs = tmp_path / "runs.jsonl"
    argv = ["--scenarios", "sr02", "--seeds", "1", "--area-assignments", "AssignAtRelease", "--jobs", "1"]
    assert plant_reference_table.main([*argv, "--limit", "0.01", "--json", str(runs)]) == 1
    captured = capsys.readouterr()
    assert "sr02 seed 1 AssignAtRelease: cut at 0 s" in captured.err
    assert "NOT COMPLETED sr02 seed 1 AssignAtRelease: cut" in captured.err and "exit status 1" in captured.err
    assert "| sr02 | 1 | AssignAtRelease | - | - | cut | - |" in captured.out
    (row,) = (json.loads(line) for line in runs.read_text(encoding="utf-8").splitlines())
    assert row["outcome"] == "cut" and "kpis" not in row and row["limit"] == 0.01


def test_plant_reference_table_runs_with_point_vehicles_on_request() -> None:
    """``--point-vehicles`` puts the flag in every run's specification, and the configuration of such a run has the
    overrides of ``POINT_VEHICLES``; without it the reference plant's vehicles keep their body and passing speed."""
    bodies = plant_reference_table.specs_of(plant_reference_table.parser().parse_args(["--seeds", "1"]))
    points = plant_reference_table.specs_of(
        plant_reference_table.parser().parse_args(["--seeds", "1", "--point-vehicles"])
    )
    assert not any(spec.point_vehicles for spec in bodies) and all(spec.point_vehicles for spec in points)
    with_bodies, without = plant_reference_table.config_of(bodies[-1]), plant_reference_table.config_of(points[-1])
    assert with_bodies.fleets.A.vehicle_length > 0 and with_bodies.network.passing_speed is not None
    assert without == with_bodies.with_overrides(POINT_VEHICLES)
    assert without.fleets.A.vehicle_length == 0 and without.network.passing_speed is None


def test_plant_reference_table_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    """At most three worker processes; the runs come longest first (the load plant's), one per scenario, seed and
    policy."""
    with pytest.raises(SystemExit):
        plant_reference_table.parser().parse_args(["--jobs", "4"])
    capsys.readouterr()
    args = plant_reference_table.parser().parse_args(["--seeds", "1", "2"])
    specs = plant_reference_table.specs_of(args)
    assert [(spec.scenario, spec.seed, spec.area_assignment) for spec in specs][:3] == [
        ("sr04", 1, "AssignAtRelease"),
        ("sr04", 1, "AssignAtRetrievalStart"),
        ("sr04", 2, "AssignAtRelease"),
    ]
    assert len(specs) == 16 and args.jobs == 3 and args.load_observation == plant_reference_table.LOAD_OBSERVATION


@pytest.mark.timeout(300)  # measured: 25.7 s with its fresh worker process
def test_plant_realistic_seeds_runs_the_example_on_one_seed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``examples/plant_realistic.py`` for one hour after its warm-up, on seed 11, in a fresh worker process, with
    both variants: a row of the seed and the two rows of totals, the seed out of the screening seeds, the variant and
    the script's warm-up named, and one JSON record with what was applied (the policy with its factor, the
    interarrival) and each line's idle share and wait for a pick-up."""
    runs = tmp_path / "runs.jsonl"
    variant = ["--area-assignment", "AssignAtRetrievalStart:0.25", "--interarrival", "654.5"]
    argv = ["--seeds", "11", "--hours", "1", "--jobs", "1", "--json", str(runs), *variant]
    assert plant_realistic_seeds.main(argv) == 0
    out = capsys.readouterr().out
    assert out.startswith(
        "examples/plant_realistic.py, HOURS = 1 after a warm-up of 7 h, area assignment AssignAtRetrievalStart:0.25, "
        "interarrival exponential of mean 654.5 s\n"
    )
    assert "| 11 | completed |" in out
    assert "| all | 1 |" in out and "| out of the screening seeds 2001 to 2005, 5101 to 5110, 5211 to 5220 | 1 |" in out
    (row,) = (json.loads(line) for line in runs.read_text(encoding="utf-8").splitlines())
    assert row["seed"] == 11 and row["outcome"] == "completed" and row["due"] >= row["completed"]
    assert row["applied"]["area_assignment"]["policy"] == "AssignAtRetrievalStart"
    assert Decimal(row["applied"]["area_assignment"]["margin_factor"]) == Decimal("0.25")
    assert row["applied"]["interarrival"]["form"] == "exponential"
    assert Decimal(row["applied"]["interarrival"]["mean"]) == Decimal("654.5")
    assert row["line_idle"].keys() == row["pickup_wait"].keys() and len(row["line_idle"]) >= 1
    assert all(0 <= share <= 1 for share in [*row["line_idle"].values(), *row["pickup_wait"].values()])


def test_plant_realistic_seeds_variants_replace_one_argument_each_and_observe_the_lines() -> None:
    """In this process, on the small reference plant with the reference set (``AssignAtRetrievalStart`` with a margin):
    the wrapped ``plant_controller`` puts ``AssignAtRelease`` in the area assignment slot and nothing else, the wrapped
    ``build_plant`` gives the plant the interarrival asked and observes its line, whose idle share and production and
    pick-up wait add up to its time in the window; the undo restores the package's functions."""
    import simulatte.intralogistics.plant as package

    functions = (package.plant_controller, package.build_plant)
    observed: list[plant_realistic_seeds.LineStates] = []
    undo = plant_realistic_seeds._install_variant("AssignAtRelease", 450.0, observed)
    try:
        slots = dict(REFERENCE_SET) | {"area_assignment": policy("area_assignment", "AssignAtRetrievalStart", margin=9)}
        controller = package.plant_controller(**slots)
        assert type(controller.area_assignment) is AssignAtRelease
        assert type(package.plant_controller(**dict(REFERENCE_SET)).area_assignment) is AssignAtRelease
        config = sr01_config()
        env = plant_environment(config)
        plant = package.build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
        assert plant.config.demand.order_interarrival_time == Dist.exponential(450)
        (lines,) = observed
        plant.run()
    finally:
        undo()
    # What was applied is checked against the request: a variant that the script did not take raises.
    record = plant_realistic_seeds.applied(observed, "AssignAtRelease", 450.0)
    assert record["area_assignment"] == {"policy": "AssignAtRelease", "margin_factor": None, "margin": None}
    with pytest.raises(RuntimeError, match="area assignment asked"):
        plant_realistic_seeds.applied(observed, "AssignAtRetrievalStart:0.5", 450.0)
    with pytest.raises(RuntimeError, match="interarrival asked"):
        plant_realistic_seeds.applied(observed, "AssignAtRelease", 451.0)
    with pytest.raises(RuntimeError, match="did not build one plant"):
        plant_realistic_seeds.applied([], None, None)
    assert (package.plant_controller, package.build_plant) == functions
    assert type(plant_controller_default().area_assignment) is AssignAtRetrievalStart
    t_0, t_1 = float(config.run.warm_up), float(config.run.warm_up + config.run.observation_duration)
    idle = lines.idle_shares()
    (line,) = plant.lines
    assert idle.keys() == {line.id}
    assert sum(lines.time[line.id].values()) == pytest.approx(t_1 - t_0)
    assert 0 < idle[line.id] < 1 and set(lines.time[line.id]) <= {"free", "producing", "awaiting_pickup"}


def plant_controller_default() -> Any:
    """The reference set by name, through the package's own ``plant_controller``."""
    from simulatte.intralogistics.plant import plant_controller

    return plant_controller(**dict(REFERENCE_SET))


@pytest.mark.timeout(120)
def test_plant_realistic_seeds_lists_a_run_the_limit_cuts(capsys: pytest.CaptureFixture[str]) -> None:
    """A limit of 0.5 s on a run of a minute: the parent stops the worker and the seed's row says ``cut``."""
    assert plant_realistic_seeds.main(["--seeds", "11", "--hours", "1", "--jobs", "1", "--limit", "0.5"]) == 1
    captured = capsys.readouterr()
    assert "seed 11: cut," in captured.err
    assert "| 11 | cut |" in captured.out and "| all | no run |" in captured.out


def test_plant_realistic_seeds_reads_the_scripts_constants_and_formats_the_totals() -> None:
    text = plant_realistic_seeds.script_text(24, 7)
    assert "HOURS = 24  #" in text and "SEED = 7\n" in text and "SEED = 1\n" not in text
    assert "HOURS = 2.5  #" in plant_realistic_seeds.script_text(2.5, 1)
    record = {
        "seed": 5,
        "outcome": "completed",
        "due": 140,
        "completed": 140,
        "late": 1,
        "lateness_mean": 2.0,
        "lateness_max": 280.0,
        "yard_wait_mean": 150.0,
        "yard_wait_count": 140,
        "yard_wait_max": 2000.0,
        "rack_occupancy_mean": 400.0,
        "rack_occupancy_max": 700.0,
        "dock_stay_mean": 1000.0,
        **{f"utilization_{k}": 0.5 for k in "ABC"},
        **{f"charges_{k}": 20.0 for k in "ABC"},
    }
    cut = {"seed": 1, "outcome": "cut"}
    table = plant_realistic_seeds.table([record, cut], 24, (1, 2, 3, 4, 6))
    assert "| 1 | cut |" in table
    assert "| 5 | completed | 140 | 140 | 1 | 0.007 | 2.0 (280) | 150 (140, 2,000) | 400 (700) | 1,000 |" in table
    assert "| all | 1 | 140 | 140 | 1 | 0.007 | 150 | 140 | 2,000 | 400 |" in table
    assert "| out of the screening seeds 1 to 4, 6 | 1 | 140 |" in table
    assert plant_realistic_seeds.seed_ranges([5, 3, 1, 2, 9, 10]) == "1 to 3, 5, 9 to 10"
    assert plant_realistic_seeds.seed_ranges([-3, -2, -1, 1]) == "-3 to -1, 1"
    assert plant_realistic_seeds.seed_ranges([]) == "none"


def _realistic_record(seed: int, late: int, yard: float, rack: float, idle: float, **extra: Any) -> dict[str, Any]:
    return {
        "seed": seed,
        "outcome": "completed",
        "due": 100,
        "completed": 100,
        "late": late,
        "yard_wait_mean": yard,
        "yard_wait_count": 100,
        "yard_wait_max": 10 * yard,
        "rack_occupancy_mean": rack,
        "rack_occupancy_max": 2 * rack,
        **{f"utilization_{k}": 0.5 for k in "ABC"},
        **{f"charges_{k}": 20.0 for k in "ABC"},
        "line_idle": {"line-L1": idle, "line-L2": idle + 0.1},
        "pickup_wait": {"line-L1": 0.3, "line-L2": 0.3},
        **extra,
    }


def test_plant_realistic_compare_prints_both_sets_and_the_paired_differences(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two files of three seeds each, one seed cut in the second: the two seeds completed in both are compared, each
    KPI's difference is the second minus the first paired by seed with its 95 % t interval, and a difference that is
    the same on every seed says it has no interval."""
    first = [_realistic_record(1, 0, 40.0, 400.0, 0.30), _realistic_record(2, 0, 60.0, 420.0, 0.40)]
    first.append(_realistic_record(3, 0, 50.0, 410.0, 0.35))
    second = [_realistic_record(1, 0, 20.0, 600.0, 0.28), _realistic_record(2, 1, 50.0, 610.0, 0.36)]
    second.append({"seed": 3, "outcome": "cut"})
    files = []
    for name, records in (("release", first), ("reference", second)):
        path = tmp_path / f"{name}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        files.append(str(path))
    assert plant_realistic_compare.main([*files, "--labels", "Release", "Reference"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Seeds 1 to 2 (2 completed in both); difference: Reference minus Release, paired by seed")
    assert "| KPI | Reference | Release | Difference [95 % interval] |" in out
    # Yard wait: second 20, 50 against 40, 60: differences -20 and -10, mean -15, t(0.975, 1) x 5 = 63.5 around it.
    assert (
        "| Yard wait, mean | 35 s over 200 trucks; 20 to 50 s on a seed | 50 s over 200 trucks; 40 to 60 s on a seed "
        in out
    )
    assert "| -15.0 s [-78.5, 48.5] |" in out
    assert "| Rack stock, mean (pallets) | 605; 600 to 610 on a seed | 410; 400 to 420 on a seed | +195 [" in out
    assert "| Late orders (difference: of the late share) | 1 (0 to 1 on a seed) | 0 on every seed |" in out
    assert "| Orders due, completed | 200, 200 (100 to 100 due on a seed) |" in out
    assert "0 (the same on every seed, no interval)" in out
    assert "Line idle (share of the window), lines L1, L2 | 0.32, 0.42 (0.28 to 0.46 on a line and seed) |" in out


def test_plant_realistic_compare_keeps_the_sign_of_a_small_difference_and_refuses_files_with_no_common_seed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A difference that is the same on every seed loses its ``+`` only when it is exactly 0, a run with no due order
    completed has no late count (absent, not 0), and files with no seed in common are an error, not an empty table."""

    def same_on_every_seed(mean: float) -> Estimate:
        return Estimate(2, mean, 0.0, None, None, None, "degenerate", 0.95)

    assert plant_realistic_compare.difference(same_on_every_seed(0.0), 1).startswith("0.0 (the same")
    assert plant_realistic_compare.difference(same_on_every_seed(0.5), 1).startswith("+0.5 (the same")
    assert plant_realistic_compare.difference(same_on_every_seed(-0.5), 1).startswith("-0.5 (the same")
    unjudged = _realistic_record(1, 0, 40.0, 400.0, 0.30) | {
        "due": 0,
        "completed": 0,
        "late": None,
        "lateness_mean": None,
        "lateness_max": None,
        "dock_stay_mean": None,
    }
    assert plant_realistic_compare._late_share(unjudged) is None
    row = plant_realistic_seeds.table([unjudged], 24, (2,)).splitlines()
    assert "| 1 | completed | 0 | 0 | absent | no due order completed |" in row[4]
    assert "| all | 1 | 0 | 0 | absent | no due order completed |" in plant_realistic_seeds.table([unjudged], 24, (2,))
    paths = []
    for name, seed in (("one", 1), ("two", 2)):
        path = tmp_path / f"{name}.jsonl"
        path.write_text(json.dumps(_realistic_record(seed, 0, 40.0, 400.0, 0.30)) + "\n", encoding="utf-8")
        paths.append(str(path))
    capsys.readouterr()
    assert plant_realistic_compare.main(paths) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "no completed seed in common" in captured.err


@pytest.mark.timeout(120)
def test_bounded_runs_yield_in_order_stop_a_run_at_its_limit_and_report_a_worker_that_fails() -> None:
    """The standard library's functions as targets, in spawned processes: results come in the order of the arguments
    whichever ends first, a run past its limit is stopped (the clock starts at the call, so the process's start is not
    in it) with the status ``cut``, a raised exception comes back as its traceback, and a process that ends with no
    result is ``crashed``. The ``sleep`` of a minute is stopped well before it ends."""
    ends = list(
        bounded_runs.run_bounded(
            time.sleep,
            [(60.0,), (0.0,), (0.0,), (60.0,)],
            [0.3, 30.0, 30.0, 0.3],
            jobs=3,
        )
    )
    assert [end.status for end in ends] == [bounded_runs.CUT, bounded_runs.DONE, bounded_runs.DONE, bounded_runs.CUT]
    assert [end.value for end in ends] == [None] * 4
    # `now >= begun + 0.3` does not give `now - begun >= 0.3` in floating point (0.2999999999999545 on Windows)
    assert 0.3 - 1e-9 <= ends[0].wall < 20 and 0.3 - 1e-9 <= ends[3].wall < 20
    ends = list(bounded_runs.run_bounded(int, [("x",), ("12",)], [30.0, 30.0], jobs=2))
    assert [end.status for end in ends] == [bounded_runs.RAISED, bounded_runs.DONE]
    assert "ValueError" in ends[0].value and ends[1].value == 12
    (end,) = bounded_runs.run_bounded(os._exit, [(3,)], [30.0], jobs=1)
    assert end.status == bounded_runs.CRASHED and "exit code 3" in end.value
    with pytest.raises(ValueError, match="same length"):
        list(bounded_runs.run_bounded(abs, [(1,)], [], jobs=1))
    with pytest.raises(ValueError, match="jobs must be at least 1"):
        list(bounded_runs.run_bounded(abs, [(1,)], [30.0], jobs=0))


@pytest.mark.timeout(120)
def test_bounded_runs_stop_the_processes_still_running_when_the_caller_stops() -> None:
    """Closing the generator before the last run ends terminates the processes under way: none outlives the call."""
    runs = bounded_runs.run_bounded(time.sleep, [(0.0,), (60.0,), (60.0,)], [30.0] * 3, jobs=3)
    assert next(runs).status == bounded_runs.DONE
    started = time.perf_counter()
    runs.close()
    assert time.perf_counter() - started < 20
    assert not multiprocessing.active_children()


PARENT_SCRIPT = """
import os, sys, time
from pathlib import Path
from benchmarks import bounded_runs


def beat(path):
    while True:
        Path(path).write_text(str(os.getpid()))  # a write each 0.05 s, so that the file's time shows a process alive
        time.sleep(0.05)


if __name__ == "__main__":
    list(bounded_runs.run_bounded(beat, [(sys.argv[1],)], [600.0], jobs=1))
"""


@pytest.mark.timeout(120)
def test_a_bounded_run_ends_with_its_parent_when_the_parent_is_killed(tmp_path: Path) -> None:
    """A parent that is killed leaves no run behind: its child, which would run for ten minutes, ends within seconds.
    The child writes a file each 0.05 s; the file stops changing once the child is gone."""
    script, beat = tmp_path / "parent.py", tmp_path / "beat"
    script.write_text(PARENT_SCRIPT)
    root = str(Path(bounded_runs.__file__).resolve().parent.parent)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([root, os.environ.get("PYTHONPATH", "")])}
    parent = subprocess.Popen([sys.executable, str(script), str(beat)], cwd=root, env=env)
    try:
        deadline = time.perf_counter() + 60
        while not beat.exists() and time.perf_counter() < deadline:
            time.sleep(0.1)
        assert beat.exists(), "the child never began"
        time.sleep(0.5)
        beat_before = beat.stat().st_mtime_ns
        assert beat_before > 0 and parent.poll() is None
        parent.kill()
        parent.wait(30)
        killed = time.perf_counter()
        while time.perf_counter() - killed < 15:
            last = beat.stat().st_mtime_ns
            time.sleep(1.0)
            if beat.stat().st_mtime_ns == last:
                break
        else:
            pytest.fail("the child was still running 15 s after its parent was killed")
    finally:
        parent.kill()
        parent.wait(30)
        try:  # a child that outlived its parent (the watch regressed) would loop for ten minutes: stop it here too
            os.kill(int(beat.read_text()), getattr(signal, "SIGKILL", signal.SIGTERM))
        except (OSError, ValueError):  # no beat yet, a partial write, or the child is gone, which is the expected case
            pass


def test_load_averages_are_those_of_the_machine_or_empty() -> None:
    found = bounded_runs.load_averages()
    assert found == (tuple(os.getloadavg()) if hasattr(os, "getloadavg") else ())


def test_the_area_assignment_options_take_a_factor(capsys: pytest.CaptureFixture[str]) -> None:
    """The benchmarks' area assignment options take a registry name or ``AssignAtRetrievalStart:F``, the policy
    with ``margin_factor`` F; the text is kept for the worker, which builds the policy. Another text, a factor for
    another policy or a factor the policy refuses is an argument error. The reference table orders a name before the
    same name with a factor, and the factors in increasing order; the realistic plant's variant puts the policy in its
    slot."""
    assert area_assignment("AssignAtRelease") == "AssignAtRelease"
    assert area_assignment("AssignAtRetrievalStart") == "AssignAtRetrievalStart"
    built = area_assignment("AssignAtRetrievalStart:0.25")
    assert isinstance(built, AssignAtRetrievalStart) and built.margin_factor == 0.25 and built.margin == 0.0
    for text in ("AssignAtRelease:1", "Nearest", "AssignAtRetrievalStart:x", "AssignAtRetrievalStart:-1"):
        with pytest.raises(ValueError):
            area_assignment(text)
    assert area_assignment_text("AssignAtRetrievalStart:1") == "AssignAtRetrievalStart:1"
    texts = ["AssignAtRetrievalStart:0.5", "AssignAtRelease", "AssignAtRetrievalStart:0", "AssignAtRetrievalStart"]
    args = plant_reference_table.parser().parse_args(["--area-assignments", *texts])
    assert args.area_assignments == texts
    assert sorted(texts, key=plant_reference_table.policy_key) == [
        "AssignAtRelease",
        "AssignAtRetrievalStart",
        "AssignAtRetrievalStart:0",
        "AssignAtRetrievalStart:0.5",
    ]
    for module in (plant_deadlock_survey, plant_load, plant_realistic_seeds):
        with pytest.raises(SystemExit):
            module.main(["--area-assignment", "AssignAtRelease:1"])
    with pytest.raises(SystemExit):
        plant_reference_table.parser().parse_args(["--area-assignments", "AssignAtRetrievalStart:inf"])
    capsys.readouterr()
    import simulatte.intralogistics.plant as package

    undo = plant_realistic_seeds._install_variant("AssignAtRetrievalStart:1", None, [])
    try:
        slot = package.plant_controller(**dict(REFERENCE_SET)).area_assignment
    finally:
        undo()
    assert isinstance(slot, AssignAtRetrievalStart) and slot.margin_factor == 1.0
