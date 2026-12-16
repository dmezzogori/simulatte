"""Randomized safety check of staging areas whose rows are lanes: random worlds run under an independent monitor.

Run from the repository root:
  uv run --all-extras python benchmarks/lane_safety.py --worlds 2000 --first 9940000

Each world of ``tests/intralogistics/lane_worlds.py`` (seeds ``--first`` to ``--first + --worlds - 1``) is run under
``ReservationController`` twice, with ``WaitOnly`` and with ``StandardTrafficPolicy``, to its horizon of 900 s, under
the ``LaneMonitor``: the traffic monitor of the random worlds (the replay of the deltas, the pallet invariants, the body
model and the admission, holding, ledger and wait checks) and the lane checks (at most one vehicle on a row's nodes; a
position holding a pallet entered only to pick it up; no wait for a row on its access nodes or junctions; a row left by
the access node it was entered by). A run that fails with a ``RunFailure`` is an outcome of the model, not an error: the
monitor checked it up to the failure. ``WaitOnly`` resolves no deadlock, so a ``deadlock`` failure is a lane-rule
violation only when the monitor reports one. The controller derives no corridor through a row, and the monitor checks
that from its own reference.

A part of the worlds draws, each from the seed alone, a parking area per drop-off and pick-up fleet with
``NearestParking`` as the rest slot, a dispatch that pre-empts (a mission given to a vehicle on a rest or make-way
move), a trapezoidal profile with a minimum gap, and vehicles longer than the pitch (``lane_worlds.FEATURES``). A
make-way move may end on the parking node of another fleet (a known limit of the make-way search, labelled ``M5`` in
the output); the monitor counts those trips apart and does not check them as trips to park.

The script prints the counts of worlds, runs, domain events and SimPy steps; the worlds that drew each feature; the runs
that raised, did not return within the wall-clock limit, or did not end within the bound of SimPy steps
(``lane_worlds.STEP_LIMIT``); the outcomes by kind and by policy; the simulated time by policy and the runs with no
mission concluded in their last 300 s (the time run less the time of the last conclusion, 0 without one), with their
seeds; the monitor's violations by kind with their runs; the waits for a row (whose zone another vehicle holds,
`LaneMonitor`); the deadlock reports and the runs failed ``deadlock``, by aisle style, with a row involved and without;
the rest and make-way moves that ended where they started; the rest slot's ``Wait`` answers; the rows held by a vehicle
with no mission in progress for longer than ``lane_worlds.HELD_BOUND`` seconds, apart and in a retry delay (counted
only: a row held so does not fail a run); and, per feature of ``lane_worlds.LANE_FEATURES``, the worlds and runs that
exercised it. The seeds of each outcome come last, then the seeds of the runs with a row held over the bound (with the
longest episode) and of the runs with moves that ended where they started (with their number). After the outcomes it
prints, per policy, the missions given to a vehicle on a move and the trips to another fleet's parking node (M5), with
the runs and the seeds of the latter.

The exit status is 1 exactly when a run raised, did not return within the limit, did not end within the bound of
steps, shows a violation, or failed with a kind other than ``deadlock`` (these worlds have no battery, so a
``battery_depleted``, like a ``stalled`` or an ``invalid_decision``, is a defect of the world or its controller).
``--no-features`` runs every world with the four features off. The wall-clock
limit uses ``SIGALRM``, so the script runs on POSIX only.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import re
import signal
import sys
import time
import traceback
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.intralogistics.lane_worlds import (  # noqa: E402
    AISLES,
    FEATURES,
    HELD_BOUND,
    LANE_FEATURES,
    STEP_LIMIT,
    LaneRunRecord,
    lane_world_spec,
    run_lane_world,
    without_features,
)

POLICIES = ("wait_only", "standard")


class _Timeout(Exception):
    pass


def _alarm(signum: int, frame: Any) -> None:
    raise _Timeout


EXPECTED = frozenset({"deadlock"})
"""The failure kinds that are outcomes of these worlds."""
IDLE = 300.0
"""A run with no mission concluded in its last this many seconds is listed."""


def _run(spec: Any, policy: str, limit: float) -> LaneRunRecord | tuple[str, str]:
    """The record of one run, or ``(kind, text)`` when it raised or did not return within `limit` seconds; the
    previous ``SIGALRM`` handler is put back."""
    previous = signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, limit)
    try:
        return run_lane_world(spec, policy=policy)  # type: ignore[arg-type]
    except _Timeout:
        return "did not return", f"no return within {limit:g} s"
    except Exception as exc:
        return "raised", "".join(traceback.format_exception_only(exc)).strip()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def world(seed: int, limit: float, features: bool = True) -> list[dict[str, Any]]:
    """The two runs of world `seed`, one per policy; with `features` off, the world with its features off."""
    spec = lane_world_spec(seed) if features else without_features(lane_world_spec(seed))
    rows = []
    for policy in POLICIES:
        found = _run(spec, policy, limit)
        row: dict[str, Any] = {"seed": seed, "policy": policy, "aisles": spec.aisles, "drawn": spec.drawn}
        if isinstance(found, tuple):
            row["failed"] = found
        else:
            row["record"] = found
        rows.append(row)
    return rows


def _limit(text: str) -> float:
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError("the wall-clock limit must be positive: 0 would remove the bound")
    return value


def _seeds(rows: list[dict[str, Any]]) -> str:
    return ", ".join(str(row["seed"]) for row in rows) or "none"


def main(argv: list[str] | None = None) -> int:
    """Run the check; the exit status is 1 on an exception, a run that did not return or end, a violation or a failure
    of a kind other than ``deadlock``."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--worlds", type=int, default=200)
    parser.add_argument("--first", type=int, default=9_940_000, help="the first seed")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2), help="worker processes")
    parser.add_argument("--no-features", action="store_true", help="draw none of the four features of the worlds")
    parser.add_argument("--limit", type=_limit, default=600.0, help="wall-clock seconds allowed to each run (positive)")
    args = parser.parse_args(argv)
    seeds = range(args.first, args.first + args.worlds)
    started = time.perf_counter()
    rows: list[dict[str, Any]] = []
    if args.jobs == 1:
        for seed in seeds:
            rows.extend(world(seed, args.limit, not args.no_features))
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            n = len(seeds)
            for found in pool.map(world, seeds, [args.limit] * n, [not args.no_features] * n, chunksize=2):
                rows.extend(found)
    elapsed = time.perf_counter() - started
    done = [row for row in rows if "record" in row]
    raised = [row for row in rows if row.get("failed", ("",))[0] == "raised"]
    late = [row for row in rows if row.get("failed", ("",))[0] == "did not return"]
    unended = [row for row in done if row["record"].outcome == "unended"]
    violating = [row for row in done if row["record"].violations]
    records: list[LaneRunRecord] = [row["record"] for row in done]
    wrong = [row for row in done if row["record"].failure is not None and row["record"].failure[0] not in EXPECTED]
    print(
        f"worlds {len(seeds)} (seeds {seeds.start}..{seeds.stop - 1}), runs {len(rows)}, "
        f"events {sum(r.events for r in records)}, SimPy steps {sum(r.steps for r in records)} "
        f"(most in one run {max((r.steps for r in records), default=0)})"
    )
    print(
        f"runs that raised {len(raised)}, runs that did not return within the limit {len(late)}, "
        f"runs that did not end within {STEP_LIMIT} steps {len(unended)}, "
        f"runs with monitor violations {len(violating)}, runs that failed with a kind other than deadlock {len(wrong)}"
    )
    print(f"wall-clock limit {args.limit:g} s per run, {elapsed:.0f} s, jobs {args.jobs}")
    drawn = {seed: next(row["drawn"] for row in rows if row["seed"] == seed) for seed in seeds}
    print(
        "worlds that drew each feature: "
        + ", ".join(f"{feature} {sum(feature in found for found in drawn.values())}" for feature in FEATURES)
        + f"; none {sum(not found for found in drawn.values())}, "
        + f"all {sum(len(found) == len(FEATURES) for found in drawn.values())} (of {len(seeds)})"
    )
    by_outcome: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in done:
        record = row["record"]
        kind = record.outcome if record.failure is None else f"failed {record.failure[0]}"
        if record.outcome == "returned":
            kind = (
                "returned (horizon)" if record.now >= lane_world_spec(row["seed"]).horizon else "returned (quiescent)"
            )
        by_outcome[kind, row["policy"]].append(row)
    kinds = sorted({kind for kind, _ in by_outcome})
    print("outcomes: " + "; ".join(f"{kind} {sum(len(by_outcome[kind, p]) for p in POLICIES)}" for kind in kinds))
    for policy in POLICIES:
        print(f"  {policy}: " + ", ".join(f"{kind} {len(by_outcome[kind, policy])}" for kind in kinds))
    idle_runs: dict[str, list[dict[str, Any]]] = {}
    for policy in POLICIES:
        chosen = [row for row in done if row["policy"] == policy]
        idle_runs[policy] = [row for row in chosen if row["record"].now - row["record"].last_concluded >= IDLE]
        print(
            f"  {policy}: simulated time {sum(row['record'].now for row in chosen):.0f} s, runs with no conclusion in "
            f"their last {IDLE:g} s {len(idle_runs[policy])}"
        )
    violations: dict[str, list[tuple[dict[str, Any], str]]] = defaultdict(list)
    for row in violating:
        for text in row["record"].violations:
            what = re.split(r" [\[('\"]", text.split(" ", 1)[1], maxsplit=1)[0]  # the kind, before its details
            violations[what].append((row, text))
    print(f"violations {sum(len(cases) for cases in violations.values())}")
    for what in sorted(violations):
        cases = violations[what]
        print(f"VIOLATION {what!r}: {len({(row['seed'], row['policy']) for row, _ in cases})} runs")
        for row, text in cases[:20]:
            print(f"  seed {row['seed']} {row['policy']}: {text}")
    for row in raised + late:
        print(f"{row['failed'][0].upper()} seed {row['seed']} {row['policy']}: {row['failed'][1]}")
    for row in wrong:
        kind, at = row["record"].failure
        print(f"FAILED seed {row['seed']} {row['policy']}: {kind} at {at:.3f}")
    for policy in POLICIES:
        chosen = [row["record"] for row in done if row["policy"] == policy]
        print(
            f"{policy}: waits for a row {sum(r.lane_waits for r in chosen)} (all traffic waits "
            f"{sum(r.waits for r in chosen)}); "
            f"missions concluded {sum(r.concluded for r in chosen)}"
        )
    print(
        "deadlocks by aisle style: runs; reports resolved with a row / without, unresolved with a row / without; "
        "runs failed deadlock with a row / without"
    )
    styles = sorted({row["aisles"] for row in done}, key=lambda s: ([AISLES.index(p) for p in s.split("+")], s))
    for policy in (*POLICIES, None):
        for style in styles:
            chosen = [row for row in done if row["aisles"] == style and (policy is None or row["policy"] == policy)]
            counts: Counter[str] = Counter()
            for row in chosen:
                record = row["record"]
                for action, involved in record.deadlocks:
                    side = "with" if involved else "without"
                    counts[f"{'unresolved' if action == 'unresolved' else 'resolved'} {side}"] += 1
                if record.failure is not None and record.failure[0] == "deadlock":
                    unresolved = [involved for action, involved in record.deadlocks if action == "unresolved"]
                    counts["failed with" if unresolved and unresolved[-1] else "failed without"] += 1
            print(
                f"  {policy or 'both policies'} {style}: runs {len(chosen)}; reports {counts['resolved with']} / "
                f"{counts['resolved without']}, {counts['unresolved with']} / {counts['unresolved without']}; "
                f"failed {counts['failed with']} / {counts['failed without']}"
            )
    for policy in POLICIES:
        chosen = [row["record"] for row in done if row["policy"] == policy]
        print(
            f"{policy}: moves that ended where they started {sum(r.returned_moves for r in chosen)} "
            f"(runs {sum(bool(r.returned_moves) for r in chosen)}), rest slot Wait answers "
            f"{sum(r.rest_waits for r in chosen)} (runs {sum(bool(r.rest_waits) for r in chosen)}), "
            f"rows held without a mission over {HELD_BOUND:g} s {sum(r.held for r in chosen)} "
            f"(in a retry delay {sum(r.held_delayed for r in chosen)}), longest "
            f"{max((r.longest_hold for r in chosen), default=0.0):.1f} s"
        )
    for policy in POLICIES:
        chosen = [row["record"] for row in done if row["policy"] == policy]
        print(
            f"{policy}: missions given to a vehicle on a rest or make-way move {sum(r.preempted for r in chosen)} "
            f"(runs {sum(bool(r.preempted) for r in chosen)}; "
            f"missions whose start node was moved past a junction of the row they enter "
            f"{sum(r.moved_stops for r in chosen)}, runs {sum(bool(r.moved_stops) for r in chosen)}), "
            f"trips to another fleet's parking node (M5, counted, not checked) "
            f"{sum(r.foreign_parking_trips for r in chosen)} "
            f"(runs {sum(bool(r.foreign_parking_trips) for r in chosen)})"
        )
    print("feature: worlds where a run exercised it, runs that exercised it (wait_only, standard)")
    for feature in LANE_FEATURES:
        runs = [row for row in done if feature in row["record"].features]
        per = ", ".join(str(sum(row["policy"] == p for row in runs)) for p in POLICIES)
        print(f"  {feature}: {len({row['seed'] for row in runs})}, {len(runs)} ({per})")
    for kind in kinds:
        for policy in POLICIES:
            if by_outcome[kind, policy]:
                print(f"SEEDS {kind} {policy}: {_seeds(by_outcome[kind, policy])}")
    for policy in POLICIES:
        held = [row for row in done if row["policy"] == policy and (row["record"].held or row["record"].held_delayed)]
        returned_moves = [row for row in done if row["policy"] == policy and row["record"].returned_moves]
        foreign = [row for row in done if row["policy"] == policy and row["record"].foreign_parking_trips]
        if held:
            print(f"HELD {policy}: " + ", ".join(f"{row['seed']} ({row['record'].longest_hold:.1f} s)" for row in held))
        if foreign:
            print(
                f"FOREIGN PARKING TRIPS {policy}: "
                + ", ".join(f"{r['seed']} ({r['record'].foreign_parking_trips})" for r in foreign)
            )
        if returned_moves:
            print(
                f"RETURNED MOVES {policy}: "
                + ", ".join(f"{r['seed']} ({r['record'].returned_moves})" for r in returned_moves)
            )
    for policy in POLICIES:
        if idle_runs[policy]:
            print(f"NO CONCLUSION IN THE LAST {IDLE:g} S {policy}: {_seeds(idle_runs[policy])}")
    for row in unended:
        print(f"UNENDED seed {row['seed']} {row['policy']}: {row['record'].steps} steps, at {row['record'].now:.3f}")
    bad = raised or late or unended or violating or wrong
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
