"""Randomized safety check of layout-built traffic models (spec §8.4).

Run from the repository root:
  uv run --all-extras python benchmarks/layout_safety.py --worlds 1000 --first 100000

Each world of ``tests/intralogistics/random_worlds.py`` (seeds ``--first`` to ``--first + --worlds - 1``) is built
through the layout and run under both traffic controllers and the three routers: six runs per world. A run is one
world under one controller and one router, with ``env.run()`` and no ``until``, under the monitor of that module: an
independent body model of every vehicle, the holdings ledger, a replay of the deltas at every event, and the checks
at the end of a run that ended on its own. The wall-clock limit of each run is a failure when it is reached: a run
that is cut is never a pass. A run that fails with a ``RunFailure`` (an empty battery, an unresolved deadlock, design
§5.7) is an outcome of the model, not an error of the run: the monitor has checked it up to the failure.

The worlds are built on fleets, buffers and transport requests, with the battery mapping of that module, under which
no vehicle runs out of energy; the worlds of ``UNDERSIZED`` keep their drawn, undersized batteries for the failure
path. The script prints the counts of worlds, runs and events, the runs that raised, the runs that did not return
within the limit, the runs that failed by failure kind, and what the monitor saw (``measures``: runs that reached their
end, arcs travelled, traffic waits, resolved deadlocks, stuck waits, missions concluded, simulated time), for all runs,
for the ``ReservationController`` runs apart and for the runs of the undersized worlds apart; then the monitor's
violations by kind with their seeds, and, per feature of the worlds, how many worlds contain it, in how many a run
exercised it, and how many runs exercised it.

The exit status is 1 when a run raised, did not return, shows a violation, or fails with a kind that is a defect of
these worlds: ``stalled`` or ``invalid_decision`` in any world, ``battery_depleted`` outside the undersized worlds (each
is listed). A run that fails with ``deadlock``, and one of an undersized world that fails with ``battery_depleted``,
does not change it. The wall-clock limit uses ``SIGALRM``, so the script runs on POSIX only.

A world draws its traffic policy (``random_worlds.traffic_policy``): ``WaitOnly`` in one world of four from seed 9930000
on, ``StandardTrafficPolicy`` otherwise. The ``ReservationController`` runs of a world that draws ``WaitOnly`` are run a
second time under ``StandardTrafficPolicy`` (three more runs, "forced"), so that the standard policy covers every world
and ``WaitOnly`` the worlds that draw it. The forced runs change no draw and no other run, and are reported apart: the
counts, the four groups of measures and the feature table count the six drawn runs of each world only, as they did
before the forced runs were added; the lines after the four groups give the forced runs and the
``ReservationController`` runs by policy (drawn standard, drawn ``WaitOnly``, forced standard, and standard in every
world). A forced run that raised, did not return, shows a violation or fails with a kind that is a defect is listed
with the others, marked ``(StandardTrafficPolicy forced)``, and sets the exit status to 1 as any run does.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import signal
import sys
import time
import traceback
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulatte.failures import FAILURE_KINDS  # noqa: E402
from tests.intralogistics.random_worlds import (  # noqa: E402
    CONTROLLERS,
    FEATURES,
    MEASURES,
    ROUTERS,
    UNDERSIZED,
    RunRecord,
    StandardTrafficPolicy,
    WaitOnly,
    exercised,
    measures,
    present,
    run_world,
    traffic_policy,
    world_spec,
)

EXPECTED = frozenset({"deadlock"})
"""The failure kinds that are outcomes of these worlds; ``battery_depleted`` is one only in the undersized worlds."""


class _Timeout(Exception):
    pass


def _alarm(signum: int, frame: Any) -> None:
    raise _Timeout


def _run(spec: Any, router: str, controller: str, limit: float, policy: Any = None) -> RunRecord | tuple[str, str]:
    """The record of one run, or ``(kind, text)`` when it raised or did not return within `limit` seconds; `policy`
    replaces the world's drawn traffic policy when given."""
    signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, limit)
    try:
        if policy is None:
            return run_world(spec, router=router, controller=controller)  # type: ignore[arg-type]
        return run_world(spec, router=router, controller=controller, policy=policy)  # type: ignore[arg-type]
    except _Timeout:
        return "did not return", f"no return within {limit:g} s"
    except Exception as exc:
        return "raised", "".join(traceback.format_exception_only(exc)).strip()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def world(seed: int, limit: float) -> list[dict[str, Any]]:
    """The six runs of world `seed`, then, when it draws ``WaitOnly``, its three ``ReservationController`` runs under
    ``StandardTrafficPolicy`` (``forced``); the first row also lists the features the spec contains."""
    spec = world_spec(seed)
    drawn = "wait_only" if isinstance(traffic_policy(seed), WaitOnly) else "standard"
    runs = [(controller, router, False) for controller in CONTROLLERS for router in ROUTERS]
    if drawn == "wait_only":
        runs += [("reservation", router, True) for router in ROUTERS]
    rows: list[dict[str, Any]] = []
    for controller, router, forced in runs:
        found = _run(spec, router, controller, limit, StandardTrafficPolicy() if forced else None)
        row: dict[str, Any] = {
            "seed": seed,
            "controller": controller,
            "router": router,
            "undersized": seed in UNDERSIZED,
            "policy": None if controller != "reservation" else "standard" if forced else drawn,
            "forced": forced,
        }
        if isinstance(found, tuple):
            row["failed"] = found
        else:
            row["events"] = len(found.events)
            row["returned"] = found.quiescent or found.failure is not None
            row["failure"] = found.failure
            row["violations"] = [(round(at, 3), kind, *rest) for at, kind, *rest in found.violations]
            row["exercised"] = exercised(spec, found.events)
            row["measures"] = measures(found)
        rows.append(row)
    rows[0]["present"] = present(spec)
    return rows


def _name(row: dict[str, Any]) -> str:
    """How a run is named in the lists of the output."""
    forced = " (StandardTrafficPolicy forced)" if row["forced"] else ""
    return f"{row['controller']} {row['router']}{forced}"


def _tally(rows: list[dict[str, Any]]) -> tuple[dict, dict, Counter[str], list[dict[str, Any]], Counter[str]]:
    """The runs of `rows` that raised or did not return, the violations by kind, the failures by kind, the failures
    that are defects of these worlds and the counts of runs, events, runs not returned and runs with violations."""
    failed: dict[str, list[dict[str, Any]]] = {"raised": [], "did not return": []}
    violations: dict[str, list[dict[str, Any]]] = defaultdict(list)
    failures: Counter[str] = Counter()
    defects: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for row in rows:
        counts["runs"] += 1
        counts["events"] += row.get("events", 0)
        if "failed" in row:
            failed[row["failed"][0]].append(row)
            continue
        counts["not returned on their own"] += not row["returned"]
        counts["with violations"] += bool(row["violations"])
        if row["failure"] is not None:
            kind = row["failure"][0]
            failures[kind] += 1
            if kind not in EXPECTED and not (kind == "battery_depleted" and row["undersized"]):
                defects.append(row)
        for violation in row["violations"]:
            violations[violation[1]].append({**row, "violation": violation})
    return failed, violations, failures, defects, counts


def _group(label: str, rows: list[dict[str, Any]]) -> str:
    """The measures and failure kinds of the runs of `rows` that returned a record."""
    chosen = [row for row in rows if "measures" in row]
    kinds = Counter(row["failure"][0] for row in chosen if row["failure"] is not None)
    totals = {name: sum(row["measures"][name] for row in chosen) for name in MEASURES}
    shown = ", ".join(f"{name} {totals[name]:.0f}" for name in MEASURES)
    failed_kinds = ", ".join(f"{kind} {kinds[kind]}" for kind in FAILURE_KINDS)
    return f"  {label} {len(chosen)}: {shown}; failed: {failed_kinds}"


def _limit(text: str) -> float:
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError("the wall-clock limit must be positive: 0 would remove the bound")
    return value


def main(argv: list[str] | None = None) -> int:
    """Run the check; the exit status is 1 on an exception, a run that did not return or a violation."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--worlds", type=int, default=1000)
    parser.add_argument("--first", type=int, default=100_000, help="the first seed")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2), help="worker processes")
    parser.add_argument("--limit", type=_limit, default=120.0, help="wall-clock seconds allowed to each run (positive)")
    args = parser.parse_args(argv)
    seeds = range(args.first, args.first + args.worlds)
    started = time.perf_counter()
    rows: list[dict[str, Any]] = []
    if args.jobs == 1:  # in this process: no workers to start
        for seed in seeds:
            rows.extend(world(seed, args.limit))
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            for found in pool.map(world, seeds, [args.limit] * len(seeds), chunksize=4):
                rows.extend(found)
    forced = [row for row in rows if row["forced"]]
    rows = [row for row in rows if not row["forced"]]
    failed, violations, failures, defects, counts = _tally(rows)
    print(
        f"worlds {len(seeds)} (seeds {seeds.start}..{seeds.stop - 1}), runs {counts['runs']}, events {counts['events']}"
    )
    print(
        f"runs that raised {len(failed['raised'])}, "
        f"runs that did not return within the limit {len(failed['did not return'])}, "
        f"runs that ended with the queue not empty {counts['not returned on their own']}, "
        f"runs with monitor violations {counts['with violations']}"
    )
    by_kind = ", ".join(f"{kind} {failures[kind]}" for kind in FAILURE_KINDS)
    print(f"runs that failed {sum(failures.values())}: {by_kind}")
    print(f"runs that failed with a kind that is a defect of these worlds {len(defects)}")
    print(f"wall-clock limit {args.limit:g} s per run, {time.perf_counter() - started:.0f} s")
    undersized = sorted(seed for seed in UNDERSIZED if seed in seeds)
    print(f"undersized worlds in the range {len(undersized)}: {', '.join(map(str, undersized)) or 'none'}")
    print("measures: " + ", ".join(MEASURES))
    groups = (
        ("all runs", lambda row: True),
        ("ReservationController runs", lambda row: row["controller"] == "reservation"),
        ("runs of the undersized worlds", lambda row: row["undersized"]),
        (
            "ReservationController runs of the other worlds",
            lambda row: row["controller"] == "reservation" and not row["undersized"],
        ),
    )
    for label, keep in groups:
        print(_group(label, [row for row in rows if keep(row)]))
    f_failed, f_violations, f_failures, f_defects, f_counts = _tally(forced)
    print(
        f"worlds that draw WaitOnly {len({row['seed'] for row in forced})}, their ReservationController runs also run "
        f"under StandardTrafficPolicy (forced) {f_counts['runs']}, events {f_counts['events']}: "
        f"raised {len(f_failed['raised'])}, did not return within the limit {len(f_failed['did not return'])}, "
        f"ended with the queue not empty {f_counts['not returned on their own']}, "
        f"with monitor violations {f_counts['with violations']}, "
        f"failed {sum(f_failures.values())} ({', '.join(f'{kind} {f_failures[kind]}' for kind in FAILURE_KINDS)}), "
        f"failed with a kind that is a defect of these worlds {len(f_defects)}"
    )
    standard = [row for row in rows if row["policy"] == "standard"]
    for label, chosen in (
        ("ReservationController runs under StandardTrafficPolicy, drawn", standard),
        ("ReservationController runs under WaitOnly, drawn", [row for row in rows if row["policy"] == "wait_only"]),
        ("ReservationController runs under StandardTrafficPolicy, forced", forced),
        ("ReservationController runs under StandardTrafficPolicy, every world (drawn and forced)", standard + forced),
    ):
        print(_group(label, chosen))
    print("feature: worlds that contain it, worlds where a run exercised it, runs that exercised it")
    for feature in FEATURES:
        contain = sum(feature in row.get("present", ()) for row in rows)
        runs = [row for row in rows if feature in row.get("exercised", ())]
        print(f"  {feature}: {contain}, {len({row['seed'] for row in runs})}, {len(runs)}")
    for kind in sorted(failed):
        for case in failed[kind] + f_failed[kind]:
            print(f"{kind.upper()} seed {case['seed']} {_name(case)}: {case['failed'][1]}")
    for kind in sorted(violations.keys() | f_violations.keys()):
        cases = violations[kind] + f_violations[kind]
        print(f"VIOLATION {kind!r}: {len({(c['seed'], _name(c)) for c in cases})} runs")
        for case in cases:
            print(f"  seed {case['seed']} {_name(case)}: {case['violation']!r}")
    for row in rows + forced:
        if "returned" in row and not row["returned"]:
            print(f"NOT RETURNED seed {row['seed']} {_name(row)}")
    for row in defects + f_defects:
        kind, at = row["failure"]
        print(f"FAILED seed {row['seed']} {_name(row)}: {kind} at {at:.3f}")
    bad = (
        any(failed.values())
        or any(f_failed.values())
        or bool(violations)
        or bool(f_violations)
        or bool(defects)
        or bool(f_defects)
        or any("returned" in row and not row["returned"] for row in rows + forced)
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
