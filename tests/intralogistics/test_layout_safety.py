"""`benchmarks/layout_safety.py`: the safety runner exits 0 on clean runs and 1 on an exception, a run cut by its
wall-clock limit, a monitor violation and a failure that is a defect of the random worlds (``stalled``,
``invalid_decision``, ``battery_depleted`` outside the undersized worlds), prints what the monitor saw, runs the worlds
that draw ``WaitOnly`` under ``StandardTrafficPolicy`` too and counts those runs apart, and refuses a limit that would
remove the bound."""

from __future__ import annotations

import dataclasses
import functools
import importlib.util
import signal
import time
from pathlib import Path

import pytest

from simulatte.intralogistics import StandardTrafficPolicy, WaitOnly
from tests.intralogistics import random_worlds

pytestmark = pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="the runner bounds a run with SIGALRM")

SCRIPT = Path(__file__).resolve().parents[2] / "benchmarks" / "layout_safety.py"
SPEC = importlib.util.spec_from_file_location("layout_safety", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
layout_safety = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(layout_safety)

ONE_WORLD = ["--worlds", "1", "--first", "5", "--jobs", "1"]


@functools.cache
def record_of(spec, *, router, controller):
    """The record of a run, made once: the tests that change a field of a record do not depend on what the world does
    in its run."""
    return random_worlds.run_world(spec, router=router, controller=controller)


def test_clean_runs_exit_zero_and_are_counted(capsys):
    assert layout_safety.main([*ONE_WORLD, "--worlds", "2"]) == 0
    out = capsys.readouterr().out
    assert "worlds 2 (seeds 5..6), runs 12," in out
    assert "runs that raised 0, runs that did not return within the limit 0" in out
    assert "runs with monitor violations 0\n" in out and "known limit" not in out
    # worlds 5 and 6 have mapped batteries: no run fails; then the counts of the rest slots' retry rule
    assert "runs that failed 0: invalid_decision 0, deadlock 0, battery_depleted 0, stalled 0\n" in out
    assert "runs that failed with a kind that is a defect of these worlds 0\n" in out
    assert "undersized worlds in the range 0: none\n" in out
    assert (
        "  ReservationController runs 6: reached the end 6, arcs 1576, traffic waits 157, resolved deadlocks 17, "
        "stuck waits 2, missions concluded 105, simulated time 4437;"
    ) in out
    assert "  runs of the undersized worlds 0: reached the end 0, arcs 0," in out
    assert "worlds that draw WaitOnly 0, their ReservationController runs also run under StandardTrafficPolicy" in out


def test_the_worlds_that_draw_wait_only_are_also_run_under_the_standard_policy_and_counted_apart(monkeypatch, capsys):
    # worlds 5 and 6 drawing WaitOnly: their forced runs are exactly the standard runs of the test above
    monkeypatch.setattr(random_worlds, "traffic_policy", lambda seed: WaitOnly())
    monkeypatch.setattr(layout_safety, "traffic_policy", lambda seed: WaitOnly())
    assert layout_safety.main([*ONE_WORLD, "--worlds", "2"]) == 0
    out = capsys.readouterr().out
    assert "worlds 2 (seeds 5..6), runs 12," in out and "runs with monitor violations 0\n" in out
    assert (
        "worlds that draw WaitOnly 2, their ReservationController runs also run under StandardTrafficPolicy (forced) 6,"
    ) in out
    assert "ended with the queue not empty 0, with monitor violations 0, failed 0 (" in out
    standard = (
        "6: reached the end 6, arcs 1576, traffic waits 157, resolved deadlocks 17, stuck waits 2, missions concluded "
        "105, simulated time 4437;"
    )
    assert f"  ReservationController runs under StandardTrafficPolicy, forced {standard}" in out
    assert f"  ReservationController runs under StandardTrafficPolicy, every world (drawn and forced) {standard}" in out
    assert "  ReservationController runs under StandardTrafficPolicy, drawn 0:" in out
    assert "  ReservationController runs under WaitOnly, drawn 6:" in out
    assert f"  ReservationController runs {standard}" not in out  # the drawn runs are WaitOnly's


def test_a_forced_run_that_raises_is_named_and_exits_one(monkeypatch, capsys):
    real = random_worlds.run_world

    def raises_when_forced(spec, **options):
        if "policy" in options:
            assert isinstance(options["policy"], StandardTrafficPolicy)
            raise RuntimeError("boom")
        return real(spec, **options)

    monkeypatch.setattr(layout_safety, "traffic_policy", lambda seed: WaitOnly())
    monkeypatch.setattr(layout_safety, "run_world", raises_when_forced)
    assert layout_safety.main(ONE_WORLD) == 1
    out = capsys.readouterr().out
    assert "runs that raised 0," in out and "(forced) 3, events 0: raised 3," in out
    assert "RAISED seed 5 reservation congestion (StandardTrafficPolicy forced): RuntimeError: boom" in out


def test_a_run_that_raises_exits_one(monkeypatch, capsys):
    def raises(spec, **options):
        raise RuntimeError("boom")

    monkeypatch.setattr(layout_safety, "run_world", raises)
    assert layout_safety.main(ONE_WORLD) == 1
    out = capsys.readouterr().out
    assert "runs that raised 6," in out and "RAISED seed 5 reservation shortest: RuntimeError: boom" in out


def test_a_run_cut_by_the_wall_clock_limit_is_a_failure_not_a_pass(monkeypatch, capsys):
    monkeypatch.setattr(layout_safety, "run_world", lambda spec, **options: time.sleep(5))
    started = time.perf_counter()
    assert layout_safety.main([*ONE_WORLD, "--limit", "0.05"]) == 1
    assert time.perf_counter() - started < 4
    out = capsys.readouterr().out
    assert "runs that did not return within the limit 6" in out
    assert "DID NOT RETURN seed 5 reservation shortest: no return within 0.05 s" in out


def test_a_violation_exits_one_and_names_its_run(monkeypatch, capsys):
    def violating(spec, **options):
        return dataclasses.replace(record_of(spec, **options), violations=((1.0, "seeded", "x"),))

    monkeypatch.setattr(layout_safety, "run_world", violating)
    assert layout_safety.main(ONE_WORLD) == 1
    out = capsys.readouterr().out
    assert "runs with monitor violations 6" in out and "VIOLATION 'seeded': 6 runs" in out


def _failing(monkeypatch, kind):
    """Every run of the script fails with `kind` at 1.0."""

    def failing(spec, **options):
        return dataclasses.replace(record_of(spec, **options), failure=(kind, 1.0), quiescent=False)

    monkeypatch.setattr(layout_safety, "run_world", failing)


@pytest.mark.parametrize("kind", ["battery_depleted", "stalled", "invalid_decision"])
def test_a_failure_that_is_a_defect_of_the_worlds_exits_one(monkeypatch, capsys, kind):
    _failing(monkeypatch, kind)
    assert layout_safety.main(ONE_WORLD) == 1
    out = capsys.readouterr().out
    assert "runs that failed with a kind that is a defect of these worlds 6" in out
    assert f"FAILED seed 5 reservation shortest: {kind} at 1.000" in out


def test_a_battery_failure_of_an_undersized_world_and_a_deadlock_are_outcomes(monkeypatch, capsys):
    _failing(monkeypatch, "battery_depleted")
    monkeypatch.setattr(layout_safety, "UNDERSIZED", frozenset({5}))
    assert layout_safety.main(ONE_WORLD) == 0
    out = capsys.readouterr().out
    assert "undersized worlds in the range 1: 5\n" in out and "  runs of the undersized worlds 6:" in out
    _failing(monkeypatch, "deadlock")
    monkeypatch.setattr(layout_safety, "UNDERSIZED", frozenset())
    assert layout_safety.main(ONE_WORLD) == 0
    assert (
        "runs that failed 6: invalid_decision 0, deadlock 6, battery_depleted 0, stalled 0" in capsys.readouterr().out
    )


def test_a_limit_that_would_remove_the_bound_is_refused(capsys):
    for text in ("0", "-1"):
        with pytest.raises(SystemExit):
            layout_safety.main([*ONE_WORLD, "--limit", text])
    assert "must be positive" in capsys.readouterr().err
