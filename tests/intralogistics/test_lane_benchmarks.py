"""`benchmarks/lane_safety.py` and `benchmarks/lane_throughput.py` (plan 2, Task 27): each runs briefly, exits 0 and
prints every field it reports."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import signal
import time
from collections.abc import Callable
from types import ModuleType

import pytest

from tests.intralogistics.lane_worlds import LANE_FEATURES, LaneRunRecord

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
    the horizon), with their features off (`--no-features`: the worlds of the stress before the fix round)."""
    lane_safety = load("lane_safety")
    before = signal.getsignal(signal.SIGALRM)
    assert lane_safety.main(["--worlds", "1", "--first", "9940001", "--jobs", "1", "--no-features"]) == 0
    assert lane_safety.main(["--worlds", "1", "--first", "9940010", "--jobs", "1", "--no-features"]) == 0
    assert signal.getsignal(signal.SIGALRM) is before  # the runner puts the handler back
    out = capsys.readouterr().out
    for field in (
        "worlds 1 (seeds 9940001..9940001), runs 2, events ",
        "runs that raised 0, runs that did not return within the limit 0, "
        "runs that did not end within 1000000 steps 0, runs with monitor violations 0, "
        "runs that failed with a kind other than deadlock 0\n",
        "outcomes: failed deadlock 2\n",
        "  wait_only: failed deadlock 1\n",
        "outcomes: returned (horizon) 2\n",
        "  wait_only: simulated time ",
        ", runs with no conclusion in their last 300 s 0\n",
        "violations 0\n",
        "wait_only: waits for a row ",
        " (all traffic waits ",
        "deadlocks by aisle style: ",
        "  wait_only two_way: runs 1; reports 0 / 0, 0 / 1; failed 0 / 1\n",
        "  both policies crossing: runs 2; reports 0 / 0, 0 / 0; failed 0 / 0\n",
        "worlds that drew each feature: parking 0, pre-emption 0, kinematic 0, long vehicles 0; none 1, all 0 (of 1)\n",
        "wait_only: missions given to a vehicle on a rest or make-way move ",
        "trips to another fleet's parking node (M5, counted, not checked) ",
        "wait_only: moves that ended where they started ",
        "rest slot Wait answers ",
        "rows held without a mission over 60 s ",
        "SEEDS failed deadlock wait_only: 9940001\n",
        "SEEDS returned (horizon) standard: 9940010\n",
    ):
        assert field in out, field
    for feature in LANE_FEATURES:
        assert f"  {feature}: " in out, feature


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="the runner bounds a run with SIGALRM")
def test_lane_safety_reports_the_features_its_worlds_drew(capsys: pytest.CaptureFixture[str]) -> None:
    """World 9940117 draws a parking area per fleet alone."""
    lane_safety = load("lane_safety")
    assert lane_safety.main(["--worlds", "1", "--first", "9940117", "--jobs", "1"]) == 0
    out = capsys.readouterr().out
    assert (
        "worlds that drew each feature: parking 1, pre-emption 0, kinematic 0, long vehicles 0; none 0, all 0 (of 1)\n"
        in out
    )
    assert "  a rest move to a parking area: 1, 2 (1, 1)\n" in out


def test_lane_throughput_runs_briefly_and_prints_every_field(capsys: pytest.CaptureFixture[str]) -> None:
    lane_throughput = load("lane_throughput")
    assert lane_throughput.main(["--hours", "0.05", "--vehicles", "1", "2", "--jobs", "1"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0].startswith("one area of 3 by 11, loop aisles, 0.05 simulated hours per configuration")
    assert lines[1] == (
        "vehicles per fleet | controller | hours run | pallets per hour | mean drop-off s | mean pick-up s | "
        "missions | row wait mean s | row wait p95 s | other wait mean s | other wait p95 s | "
        "parking moves B, C | rows closed (share of time) | last conclusion s | waiting at the end | failures | "
        "steps | wall s"
    )
    rows = [line.split(" | ") for line in lines[2:8]]
    assert [(row[0], row[1]) for row in rows] == [
        (n, controller) for n in ("1", "2") for controller in ("wait_only", "standard", "free")
    ]
    assert all(len(row) == 18 and row[2] == "0.050" and row[15] == "none" for row in rows)
    assert lines[8] == "failures by kind: none"


def test_lane_throughput_refuses_a_count_of_vehicles_it_has_no_place_for() -> None:
    lane_throughput = load("lane_throughput")
    with pytest.raises(SystemExit):
        lane_throughput.main(["--vehicles", "5"])
    with pytest.raises(SystemExit):
        lane_throughput.main(["--hours", "0"])


def _record(**fields: object) -> LaneRunRecord:
    base: dict[str, object] = {
        "outcome": "returned",
        "failure": None,
        "events": 1,
        "violations": (),
        "lane_waits": 0,
        "lane_deadlocks": 0,
        "features": frozenset(),
        "returned_moves": 0,
        "rest_waits": 0,
        "now": 900.0,
        "concluded": 1,
        "last_concluded": 899.0,
    }
    return LaneRunRecord(**{**base, **fields})  # type: ignore[arg-type]


def _late(*args: object, **kwargs: object) -> LaneRunRecord:
    time.sleep(5.0)  # the alarm of the wall-clock limit interrupts it
    raise AssertionError("not reached")


def _raises(*args: object, **kwargs: object) -> LaneRunRecord:
    raise RuntimeError("boom")


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="the runner bounds a run with SIGALRM")
@pytest.mark.parametrize(
    ("run", "status", "line"),
    [
        (lambda *a, **k: _record(outcome="failed", failure=("deadlock", 3.0), now=3.0), 0, "failed deadlock 2"),
        (lambda *a, **k: _record(outcome="unended", now=10.0), 1, "UNENDED seed 9940001 wait_only: 0 steps"),
        (_raises, 1, "RAISED seed 9940001 wait_only: RuntimeError: boom"),
        (_late, 1, "DID NOT RETURN seed 9940001 wait_only: no return within 0.05 s"),
        (
            lambda *a, **k: _record(outcome="failed", failure=("stalled", 3.0), now=3.0),
            1,
            "FAILED seed 9940001 wait_only: stalled at 3.000",
        ),
        (
            lambda *a, **k: _record(outcome="failed", failure=("battery_depleted", 3.0), now=3.0),
            1,
            "FAILED seed 9940001 standard: battery_depleted at 3.000",
        ),
        (lambda *a, **k: _record(violations=("1.000 LANE two vehicles on a row's nodes 'x'",)), 1, "VIOLATION"),
        (lambda *a, **k: _record(last_concluded=500.0), 0, "NO CONCLUSION IN THE LAST 300 S wait_only: 9940001"),
    ],
)
def test_lane_safety_exits_one_on_every_defect(
    run: Callable[..., LaneRunRecord],
    status: int,
    line: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """With `run_lane_world` replaced: a run stopped at its bound of steps, one that raised, one cut by the wall-clock
    limit, a failure of a kind other than ``deadlock`` (these worlds have no battery) and a violation each make the
    script exit 1; a ``deadlock`` failure and a run idle for its last 300 s do not (the latter is listed)."""
    lane_safety = load("lane_safety")
    monkeypatch.setattr(lane_safety, "run_lane_world", run)
    found = lane_safety.main(["--worlds", "1", "--first", "9940001", "--jobs", "1", "--limit", "0.05"])
    out = capsys.readouterr().out
    assert found == status and line in out, out
