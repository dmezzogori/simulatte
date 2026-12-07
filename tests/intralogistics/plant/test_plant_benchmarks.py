"""Smoke tests of the plant's benchmarks (plan 4, Tasks 56 to 58): each runs a small part of its measurement and
reports it. The measurements themselves are not tests.

``benchmarks/plant_policy_safety.py`` (Task 56): two worlds of the legality benchmark, run in this process.
"""

from __future__ import annotations

import sys

import pytest

from benchmarks import plant_policy_safety

# The lines these tests run are the library's, covered by the rest of the suite: they run without coverage's tracer
# (`pause_coverage`, see `tests/conftest.py`).
pytestmark = pytest.mark.pause_coverage


@pytest.mark.skipif(sys.platform == "win32", reason="the wall-clock limit uses SIGALRM (POSIX only)")
@pytest.mark.timeout(240)
def test_plant_policy_safety_runs_two_worlds(capsys: pytest.CaptureFixture[str]) -> None:
    """Two worlds from 9961000, in this process (one job), exit 0 and report their outcomes, the deadlocks by shape
    and by policy, and the runs that stood still."""
    status = plant_policy_safety.main(["--worlds", "2", "--first", "9961000", "--jobs", "1", "--limit", "200"])
    out = capsys.readouterr().out
    assert status == 0, out
    assert "worlds 2 (seeds 9961000..9961001), run 2, cut 0, raised 0" in out
    assert "illegal (invalid_decision, stalled, a wait for a row, a deadlock naming a lane zone): 0" in out
    lines = ("outcomes: ", "deadlocks by shape: ", "congestion on: ", "congestion off ", "by charging: ", "by rest: ")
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
        and "waits naming a lane zone: held 0, gated 1 (waits for a row); bundled 2" in out
    )
