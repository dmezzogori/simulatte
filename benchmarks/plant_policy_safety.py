"""Whether the plant's named policies take only legal decisions, over randomly drawn plants.

Run from the repository root:
  uv run --all-extras python benchmarks/plant_policy_safety.py --worlds 1000 --first 9961000
  uv run --all-extras python benchmarks/plant_policy_safety.py --worlds 1000 --first 9961000 \
      --area-assignment AssignAtRelease

Each world is drawn from its seed alone (seeds ``--first`` to ``--first + --worlds - 1``) by
``tests/intralogistics/plant/test_policy_legality.py``: a plant with a drawn network, 1 to 3 vehicles per fleet, either
management mode, ``congestion`` on or off, a built-in demand with automatic profiles over 6 SKUs, order quantities from
1 to 33, nominal fleet utilisations below 0.7, the battery inactive or active, and one name of the policy registry per
slot, drawn uniformly. A world runs 4 simulated hours with ``PlantInvariants`` checked after every event
(``--no-invariants`` leaves them out), within ``--limit`` wall-clock seconds; a world cut by the limit is counted apart
as cut, never as reaching its horizon. The worlds run in at most ``--jobs`` (4) worker processes of a
``ProcessPoolExecutor``, which reuses each worker from one world to the next; every world builds its own environment
and plant, so it shares nothing with the worlds before it but the interpreter's imports.

``--area-assignment NAME`` puts that registry name in every world's area assignment slot and leaves every other draw
as it is, so the same worlds can be compared under ``AssignAtRelease`` and ``AssignAtRetrievalStart``.

The script prints:

- the counts by outcome: ``completed``; ``stood_still`` (a stuck wait reported and a traffic wait open at the end, or
  a traffic wait open or no mission concluded for the last 600 s; the rule does not ask whether work was pending, so a
  lull of the demand is counted too); and the ``RunFailure`` kinds;
- the deadlocks by shape (``test_policy_legality.shape_of``): ``swap``, two vehicles of one fleet exchanging a
  charging station and a parking area; ``residual``, two nodes each held by two vehicles that ask for the other;
  ``aisle_crossing``, a vehicle whose route crosses a rack aisle against one waiting for that aisle; ``other``; and
  ``lane``, a vehicle of the cycle holding a staging row, which is a defect;
- the worlds with ``congestion`` on, by traffic policy, with their deadlocks and depletions: only these have a traffic
  controller that enforces occupancy, so only these show whether the policies keep one vehicle per staging row. The
  worlds under free flow are given apart (their traffic slot is drawn but not used);
- the deadlocks and depletions by area assignment, charging and rest policy;
- the waits for a row (``held``, ``gated``), the waits for a junction whose claim names a free lane zone
  (``bundled``) and the waits for a row whose last vehicle has its front out of it and only its body in the zone
  (``leaving``), which are not waits for a row;
- each deadlock with its diagnosis, the runs that stood still, and the seeds of the worlds cut and of those that
  raised.

The exit status is 1 exactly when a world ended ``invalid_decision`` or ``stalled``, met a wait for a row or a deadlock
in which a vehicle holds a lane zone (the named mission policies never send a vehicle to a row that another holds), or
raised; 0 otherwise. The wall-clock limit uses ``SIGALRM``, so the script runs on POSIX only."""

from __future__ import annotations

import argparse
import os
import signal
import sys
import time
import traceback
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.intralogistics.plant.test_policy_legality import run_world  # noqa: E402

MAX_JOBS = 4
"""At most four worker processes, so that the worlds leave the machine usable."""


class _Cut(BaseException):
    """The wall-clock limit of a world ran out; a ``BaseException``, so that no ``except Exception`` of the code it
    interrupts catches it."""


def _alarm(signum: int, frame: Any) -> None:
    raise _Cut


def world(seed: int, limit: float, invariants: bool, area_assignment: str | None = None) -> dict[str, Any]:
    """Run the world of `seed` in this process within `limit` wall-clock seconds, with `area_assignment` in place of
    the drawn name when given: its outcome as a dictionary, or ``{"seed", "cut"}`` or ``{"seed", "raised"}``."""
    previous = signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, limit)
    started = time.perf_counter()
    try:
        outcome = run_world(seed, invariants=invariants, area_assignment=area_assignment)
    except _Cut:
        return {"seed": seed, "cut": True, "wall": time.perf_counter() - started}
    except Exception as exc:
        return {"seed": seed, "raised": "".join(traceback.format_exception_only(exc)).strip()}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    found = asdict(outcome)
    found["illegal"] = outcome.illegal
    found["wall"] = time.perf_counter() - started
    return found


def _positive(text: str) -> float:
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError(f"a positive number of seconds, got {text}")
    return value


def _jobs(text: str) -> int:
    value = int(text)
    if not 1 <= value <= MAX_JOBS:
        raise argparse.ArgumentTypeError(f"1 to {MAX_JOBS} worker processes, got {text}")
    return value


def _seeds(rows: list[dict[str, Any]]) -> str:
    return " ".join(str(row["seed"]) for row in rows) or "-"


def _by(rows: list[dict[str, Any]], slot: str) -> str:
    counted = Counter(row["policies"].get(slot, "-") for row in rows)
    return ", ".join(f"{name} {count}" for name, count in sorted(counted.items())) or "-"


def report(rows: list[dict[str, Any]], seeds: range) -> int:
    """Print the counts of `rows` and return the exit status."""
    runs = [row for row in rows if "kind" in row]
    cut = [row for row in rows if row.get("cut")]
    raised = [row for row in rows if "raised" in row]
    kinds = Counter(row["kind"] for row in runs)
    print(
        f"worlds {len(seeds)} (seeds {seeds.start}..{seeds.stop - 1}), run {len(runs)}, cut {len(cut)}, "
        f"raised {len(raised)}"
    )
    print("outcomes: " + ", ".join(f"{kind} {count}" for kind, count in sorted(kinds.items())))
    illegal = [row for row in runs if row["illegal"]]
    print(f"illegal (invalid_decision, stalled, a wait for a row, a deadlock holding a lane zone): {len(illegal)}")
    deadlocks = [row for row in runs if row["kind"] == "deadlock"]
    depleted = [row for row in runs if row["kind"] == "battery_depleted"]
    shapes = Counter(row["shape"] for row in deadlocks)
    print("deadlocks by shape: " + (", ".join(f"{shape} {count}" for shape, count in sorted(shapes.items())) or "-"))
    congested = [row for row in runs if row["drawn"]["congestion"]]
    free = [row for row in runs if not row["drawn"]["congestion"]]
    on = [row for row in congested if row in deadlocks or row in depleted]
    print(
        f"congestion on: {len(congested)} worlds; by traffic: worlds [{_by(congested, 'traffic')}]; "
        f"deadlocks [{_by([r for r in on if r in deadlocks], 'traffic')}]; "
        f"depletions [{_by([r for r in on if r in depleted], 'traffic')}]"
    )
    print(
        f"congestion off (free flow, the traffic slot unused): {len(free)} worlds; "
        f"deadlocks {sum(row in deadlocks for row in free)}; depletions {sum(row in depleted for row in free)}"
    )
    for slot in ("area_assignment", "charging", "rest"):
        print(
            f"by {slot}: worlds [{_by(runs, slot)}]; deadlocks [{_by(deadlocks, slot)}]; "
            f"depletions [{_by(depleted, slot)}]"
        )
    held = sum(wait.endswith("(held)") for row in runs for wait in row["lane_waits"])
    gated = sum(wait.endswith("(gated)") for row in runs for wait in row["lane_waits"])
    bundled = sum(row["bundled_waits"] for row in runs)
    leaving = sum(row["leaving_waits"] for row in runs)
    print(
        f"waits naming a lane zone: held {held}, gated {gated} (waits for a row); bundled {bundled}; leaving {leaving}"
    )
    active = [row for row in runs if "charging" in row["policies"]]
    print(f"battery active in {len(active)} worlds, depleted in {len(depleted)}")
    standard = [row for row in deadlocks if row["policies"]["traffic"] == "StandardTrafficPolicy"]
    print(f"deadlocks under StandardTrafficPolicy: {len(standard)}")
    for row in standard:
        print(f"  seed {row['seed']} at {row['time']:.3f} ({row['shape']}): {row['diagnosis']}")
        print(f"    drawn {row['drawn']}; policies {row['policies']}")
    for row in deadlocks:
        if row not in standard:
            print(f"  WaitOnly seed {row['seed']} at {row['time']:.3f} ({row['shape']}): {row['diagnosis']}")
            print(f"    drawn {row['drawn']}; policies {row['policies']}")
    still = [row for row in runs if row["kind"] == "stood_still"]
    print(f"stood still: {len(still)}")
    for row in still:
        kpis = row["kpis"]
        missions = "/".join(f"{kpis.get(f'coordinator/{kind}_missions', 0.0):.0f}" for kind in "abc")
        print(
            f"  seed {row['seed']}: traffic_wait_open_max {kpis.get('coordinator/traffic_wait_open_max', 0.0):.1f}, "
            f"time_since_last_mission {kpis.get('coordinator/time_since_last_mission', 0.0):.1f}, "
            f"stuck waits {sum(v for k, v in kpis.items() if k.endswith('/stuck_waits')):.0f}, "
            f"missions A/B/C {missions}, orders completed {kpis.get('coordinator/orders_due_completed', 0.0):.0f}, "
            f"mean interarrival {row['drawn']['T']} s; traffic {row['policies']['traffic']}, "
            f"congestion {row['drawn']['congestion']}"
        )
    for name, chosen in (("illegal", illegal), ("depleted", depleted), ("cut", cut)):
        print(f"seeds {name}: {_seeds(chosen)}")
    for row in illegal:
        print(f"ILLEGAL seed {row['seed']}: {row['kind']} {row['shape']} {row['diagnosis']} {row['lane_waits'][:3]}")
    for row in raised:
        print(f"RAISED seed {row['seed']}: {row['raised']}")
    walls = sorted(row["wall"] for row in rows if "wall" in row)
    if walls:
        print(f"wall seconds per world: median {walls[len(walls) // 2]:.1f}, most {walls[-1]:.1f}")
    return 1 if illegal or raised else 0


def main(argv: list[str] | None = None) -> int:
    """Run the worlds and print the counts; the exit status is 1 on an illegal outcome or a world that raised."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--worlds", type=int, default=100, help="the number of worlds, one seed each")
    parser.add_argument("--first", type=int, default=9_961_000, help="the first seed")
    parser.add_argument(
        "--jobs", type=_jobs, default=min(MAX_JOBS, os.cpu_count() or 1), help="worker processes, 1 to 4"
    )
    parser.add_argument("--limit", type=_positive, default=600.0, help="wall-clock seconds allowed to each world")
    parser.add_argument("--no-invariants", action="store_true", help="run without PlantInvariants")
    parser.add_argument(
        "--area-assignment",
        choices=("AssignAtRelease", "AssignAtRetrievalStart"),
        help="this name in every world's area assignment slot instead of the drawn one",
    )
    args = parser.parse_args(argv)
    seeds = range(args.first, args.first + args.worlds)
    started = time.perf_counter()
    invariants = not args.no_invariants
    rows: list[dict[str, Any]] = []
    if args.jobs == 1:
        rows = [world(seed, args.limit, invariants, args.area_assignment) for seed in seeds]
    else:
        n = len(seeds)
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            rows = list(pool.map(world, seeds, [args.limit] * n, [invariants] * n, [args.area_assignment] * n))
    status = report(rows, seeds)
    print(
        f"wall-clock limit {args.limit:g} s per world, invariants {'on' if invariants else 'off'}, jobs {args.jobs}, "
        f"{time.perf_counter() - started:.0f} s; exit status {status}"
    )
    return status


if __name__ == "__main__":
    sys.exit(main())
