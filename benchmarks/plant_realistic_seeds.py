"""The ten-seed table of the realistic plant: ``examples/plant_realistic.py`` as written, on several seeds, as Markdown
(W94; the examples page's "Plant realistic").

Run from the repository root; the table goes to standard output and the progress to standard error:
  uv run --all-extras python benchmarks/plant_realistic_seeds.py
  uv run --all-extras python benchmarks/plant_realistic_seeds.py --seeds 1 2 3 --hours 4 --json runs.jsonl

What runs. The text of ``examples/plant_realistic.py``, with its constants ``HOURS`` and ``SEED`` replaced (``--hours``,
24 by default, a full day after the script's warm-up of 5 hours; ``--seeds``, 1 to 10 by default), executed in a fresh
process for each seed, so that the table is the script's own and not a copy of its configuration. A change of the
script's first lines that removes either constant stops this script before any run.

The table is a pure function of the runs: a row for each seed (the orders due and completed, the late orders and the
late share, the mean and the largest lateness, the yard wait's mean, count and maximum, the rack occupancy's mean and
maximum, the mean dock stay, the utilisation and the charges of each fleet, and the run's outcome), then the totals over
every seed and over the seeds that were not used to tune the plant (``--screening``, 1 to 4 and 6 by default, the
seeds of 1 to 10 that tuned it: the page calls the rest out of sample). The wall time and the load go to standard
error. The orders are drawn, so another platform can give other numbers (W91).

Processes. Each run is one fresh worker process (the ``spawn`` start method, ``benchmarks/bounded_runs.py``), at most
``--jobs`` at once (4 by default, 4 at most), with a wall-clock limit per run (``--limit``, 1,200 s by default) that
the parent enforces by terminating the process, so the script runs on Windows as on POSIX; a run it cuts is listed as
``cut`` with no figures. A run of a full day takes about 4 minutes on a
workstation, 5 when four run at once. The exit status is 1 when a run did not complete (a ``RunFailure``, a cut run or
an exception) and 0 otherwise.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import time
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.bounded_runs import CUT, DONE, load_averages, run_bounded  # noqa: E402
from simulatte.failures import RunFailure  # noqa: E402

SCRIPT = ROOT / "examples" / "plant_realistic.py"
HOURS_LINE = "HOURS = 4  #"
SEED_LINE = "SEED = 1\n"
MAX_JOBS = 4
SCREENING = (1, 2, 3, 4, 6)


def script_text(hours: float, seed: int) -> str:
    """The text of the example with ``HOURS`` and ``SEED`` replaced; ``ValueError`` when either line has changed."""
    text = SCRIPT.read_text(encoding="utf-8")
    for line in (HOURS_LINE, SEED_LINE):
        if text.count(line) != 1:
            raise ValueError(f"{SCRIPT.name}: expected the line {line.strip()!r} once; update this benchmark")
    hours_text = str(int(hours)) if float(hours).is_integer() else str(hours)
    return text.replace(HOURS_LINE, f"HOURS = {hours_text}  #").replace(SEED_LINE, f"SEED = {seed}\n")


def measure(scope: dict[str, Any]) -> dict[str, Any]:
    """The KPIs of a finished run, read from the script's own names (``plant``, ``collectors``, ``config``)."""
    plant, collectors, config = scope["plant"], scope["collectors"], scope["config"]
    t_0 = float(config.run.warm_up)
    t_1 = t_0 + float(config.run.observation_duration)
    kpis = {name.split("/")[1]: value for name, value in collectors.plant.scalars().items()}
    waits = [
        order.entered_at - order.actual_arrival
        for order in plant.orders()
        if order.entered_at is not None and t_0 <= order.entered_at < t_1
    ]
    completed = kpis["orders_due_completed"]
    record: dict[str, Any] = {
        "due": int(kpis["orders_due"]),
        "completed": int(completed),
        "late": round(kpis.get("late_share", 0.0) * completed),
        "lateness_mean": kpis.get("lateness_mean"),
        "lateness_max": kpis.get("lateness_max"),
        "yard_wait_mean": kpis.get("yard_wait_mean"),
        "yard_wait_count": int(kpis["yard_wait_count"]),
        "yard_wait_max": max(waits) if waits else None,
        "rack_occupancy_mean": kpis.get("rack_occupancy_mean"),
        "rack_occupancy_max": kpis.get("rack_occupancy_max"),
        "dock_stay_mean": kpis.get("dock_stay_mean"),
    }
    for key, fleet in collectors.fleets.items():
        own = {name.split("/")[1]: value for name, value in fleet.scalars().items()}
        record[f"utilization_{key}"] = own.get("utilization")
        record[f"charges_{key}"] = own.get("charges")
    return record


def run_one(seed: int, hours: float) -> dict[str, Any]:
    """One seed in this process: the script's text executed with its output discarded. The limit is the parent's
    (``run_bounded``)."""
    record: dict[str, Any] = {"seed": seed, "outcome": "completed"}
    started = time.perf_counter()
    scope: dict[str, Any] = {"__name__": "__main__"}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(script_text(hours, seed), str(SCRIPT), "exec"), scope)
    except RunFailure as failure:
        record["outcome"] = f"failure {failure.kind} at {float(failure.diagnosis.time):.1f} s"
    except Exception:
        record["outcome"] = "exception"
        record["traceback"] = traceback.format_exc()
    record["wall"] = time.perf_counter() - started
    if record["outcome"] == "completed" or record["outcome"].startswith("failure"):
        record.update(measure(scope))
    return record


def _number(value: float | None, digits: int = 0) -> str:
    return "absent" if value is None else f"{value:,.{digits}f}"


def _totals(label: str, records: Sequence[dict[str, Any]]) -> str:
    done = [r for r in records if "due" in r]
    if not done:
        return f"| {label} | no run |"
    due, completed, late = (sum(r[key] for r in done) for key in ("due", "completed", "late"))
    trucks = sum(r["yard_wait_count"] for r in done)
    yard = sum((r["yard_wait_mean"] or 0.0) * r["yard_wait_count"] for r in done) / trucks if trucks else None
    yard_max = max((r["yard_wait_max"] for r in done if r["yard_wait_max"] is not None), default=None)
    rack = sum(r["rack_occupancy_mean"] for r in done) / len(done)
    return (
        f"| {label} | {len(done)} | {due:,} | {completed:,} | {late} | {late / completed if completed else 0:.3f} "
        f"| {_number(yard)} | {trucks:,} | {_number(yard_max)} | {_number(rack)} |"
    )


def table(records: Sequence[dict[str, Any]], hours: float, screening: Sequence[int]) -> str:
    """The Markdown of the runs: a row for each seed, then the totals over every seed and out of the screening seeds."""
    keys = ("A", "B", "C")
    lines = [
        f"examples/plant_realistic.py, HOURS = {hours:g} after a warm-up of 5 h",
        "",
        "| Seed | Outcome | Due | Completed | Late | Late share | Lateness mean (max) s "
        "| Yard wait mean (count, max) s | Rack mean (max) | Dock stay s | Utilisation A, B, C | Charges A, B, C |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(records, key=lambda r: r["seed"]):
        if "due" not in r:
            lines.append(f"| {r['seed']} | {r['outcome']} |" + " |" * 10)
            continue
        share = r["late"] / r["completed"] if r["completed"] else 0.0
        utilization = ", ".join(_number(r[f"utilization_{k}"], 2) for k in keys)
        charges = ", ".join(_number(r[f"charges_{k}"]) for k in keys)
        lines.append(
            f"| {r['seed']} | {r['outcome']} | {r['due']} | {r['completed']} | {r['late']} | {share:.3f} "
            f"| {_number(r['lateness_mean'], 1)} ({_number(r['lateness_max'])}) "
            f"| {_number(r['yard_wait_mean'])} ({r['yard_wait_count']}, {_number(r['yard_wait_max'])}) "
            f"| {_number(r['rack_occupancy_mean'])} ({_number(r['rack_occupancy_max'])}) "
            f"| {_number(r['dock_stay_mean'])} | {utilization} | {charges} |"
        )
    others = [r for r in records if r["seed"] not in screening]
    lines += [
        "",
        "| Seeds | Runs | Due | Completed | Late | Late share | Yard wait mean s | Trucks | Yard wait max s "
        "| Rack mean of the seeds |",
        "|---|---|---|---|---|---|---|---|---|---|",
        _totals("all", records),
        _totals("out of the screening seeds " + ", ".join(str(s) for s in screening), others),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, nargs="+", default=list(range(1, 11)))
    parser.add_argument("--hours", type=float, default=24.0, help="HOURS of the script: observed after the warm-up")
    parser.add_argument("--screening", type=int, nargs="*", default=list(SCREENING), help="the seeds used to tune")
    parser.add_argument("--jobs", type=int, default=MAX_JOBS, help=f"worker processes at once, at most {MAX_JOBS}")
    parser.add_argument("--limit", type=float, default=1200.0, help="wall-clock seconds a run, enforced by the parent")
    parser.add_argument("--json", type=Path, help="write one JSON record a run to this file")
    args = parser.parse_args(argv)
    if not 1 <= args.jobs <= MAX_JOBS:
        parser.error(f"--jobs must be between 1 and {MAX_JOBS}")
    script_text(args.hours, args.seeds[0])  # the script still has its two constants
    started = time.perf_counter()
    print(f"load averages at the start: {load_averages() or 'unavailable'}", file=sys.stderr)
    records = []
    ends = run_bounded(
        run_one, [(seed, args.hours) for seed in args.seeds], [args.limit] * len(args.seeds), jobs=args.jobs
    )
    for seed, end in zip(args.seeds, ends, strict=True):
        if end.status == DONE:
            record = end.value
        elif end.status == CUT:
            record = {"seed": seed, "outcome": "cut", "wall": end.wall}
        else:  # the run raised outside its own handler, or its process ended with no result
            record = {"seed": seed, "outcome": "exception", "traceback": end.value, "wall": end.wall}
        print(f"seed {record['seed']}: {record['outcome']}, {record['wall']:.1f} s", file=sys.stderr)
        if "traceback" in record:
            print(record["traceback"], file=sys.stderr)
        records.append(record)
    print(
        f"{time.perf_counter() - started:.1f} s; load averages at the end: {load_averages() or 'unavailable'}",
        file=sys.stderr,
    )
    if args.json is not None:
        args.json.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    sys.stdout.write(table(records, args.hours, args.screening))
    return 0 if all(r["outcome"] == "completed" for r in records) else 1


if __name__ == "__main__":
    sys.exit(main())
