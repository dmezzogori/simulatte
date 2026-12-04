"""`benchmarks/lane_safety.py` and `benchmarks/lane_throughput.py` (plan 2, Task 27): each runs briefly, exits 0 and
prints every field it reports."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import signal
from types import ModuleType

import pytest

from tests.intralogistics.lane_worlds import LANE_FEATURES

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, BENCHMARKS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="the runner bounds a run with SIGALRM")
def test_lane_safety_runs_briefly_and_prints_every_field(capsys: pytest.CaptureFixture[str]) -> None:
    """World 9940001 (two-way aisles: both runs end early with ``deadlock``) and 9940010 (crossing aisles: both reach
    the horizon)."""
    lane_safety = load("lane_safety")
    before = signal.getsignal(signal.SIGALRM)
    assert lane_safety.main(["--worlds", "1", "--first", "9940001", "--jobs", "1"]) == 0
    assert lane_safety.main(["--worlds", "1", "--first", "9940010", "--jobs", "1"]) == 0
    assert signal.getsignal(signal.SIGALRM) is before  # the runner puts the handler back
    out = capsys.readouterr().out
    for field in (
        "worlds 1 (seeds 9940001..9940001), runs 2, events ",
        "runs that raised 0, runs that did not return within the limit 0, "
        "runs that did not end within 1000000 steps 0, runs with monitor violations 0",
        "outcomes: failed deadlock 2\n",
        "  wait_only: failed deadlock 1\n",
        "outcomes: returned (horizon) 2\n",
        "violations 0\n",
        "waits for a row ",
        "deadlocks by aisle style: ",
        "  wait_only two_way: runs 1; reports 0 / 0, 0 / 1; failed 0 / 1\n",
        "  both policies crossing: runs 2; reports 0 / 0, 0 / 0; failed 0 / 0\n",
        "wait_only: moves that ended where they started ",
        "rest slot Wait answers ",
        "rows held without a mission over 60 s ",
        "SEEDS failed deadlock wait_only: 9940001\n",
        "SEEDS returned (horizon) standard: 9940010\n",
    ):
        assert field in out, field
    for feature in LANE_FEATURES:
        assert f"  {feature}: " in out, feature


def test_lane_throughput_runs_briefly_and_prints_every_field(capsys: pytest.CaptureFixture[str]) -> None:
    lane_throughput = load("lane_throughput")
    assert lane_throughput.main(["--hours", "0.05", "--vehicles", "1", "2", "--jobs", "1"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0].startswith("one area of 3 by 11, loop aisles, 0.05 simulated hours per configuration")
    assert lines[1] == (
        "vehicles per fleet | controller | hours run | pallets per hour | mean drop-off s | mean pick-up s | "
        "missions | lane wait mean s | lane wait p95 s | rows closed (share of time) | last conclusion s | "
        "waiting at the end | failures | steps | wall s"
    )
    rows = [line.split(" | ") for line in lines[2:8]]
    assert [(row[0], row[1]) for row in rows] == [
        (n, controller) for n in ("1", "2") for controller in ("wait_only", "standard", "free")
    ]
    assert all(len(row) == 15 and row[2] == "0.050" and row[12] == "none" for row in rows)
    assert lines[8] == "failures by kind: none"


def test_lane_throughput_refuses_a_count_of_vehicles_it_has_no_place_for() -> None:
    lane_throughput = load("lane_throughput")
    with pytest.raises(SystemExit):
        lane_throughput.main(["--vehicles", "5"])
    with pytest.raises(SystemExit):
        lane_throughput.main(["--hours", "0"])
