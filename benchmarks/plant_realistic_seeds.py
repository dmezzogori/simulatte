"""The realistic plant on several seeds: ``examples/plant_realistic.py`` as written, a Markdown row a seed and totals.

The script measures the example's plant over a day on each seed, as it stands or with one thing changed, and is how
the figures of the example's page are reproduced: its tables compare two sets of these runs, written with ``--json``,
through ``benchmarks/plant_realistic_compare.py``.

Run from the repository root; the table goes to standard output and the progress to standard error:
  uv run --all-extras python benchmarks/plant_realistic_seeds.py
  uv run --all-extras python benchmarks/plant_realistic_seeds.py --seeds 1 2 3 --hours 4 --json runs.jsonl
  uv run --all-extras python benchmarks/plant_realistic_seeds.py --area-assignment AssignAtRelease --interarrival 654.5

What runs. The text of ``examples/plant_realistic.py``, with its constants ``HOURS`` and ``SEED`` replaced (``--hours``,
24 by default, a full day after the script's warm-up; ``--seeds``, 3001 to 3010 by default, the seeds of the example's
page, on which nothing was tuned), executed in a fresh process for each seed, so that the table is the script's own and
not a copy of its configuration. A change of the script's first lines that removes either constant stops this script
before any run.

The table is a pure function of the runs: a row for each seed (the orders due and completed, the late orders and the
late share, the mean and the largest lateness, the yard wait's mean, count and maximum, the rack occupancy's mean and
maximum, the mean dock stay, the utilisation and the charges of each fleet, and the run's outcome), then the totals over
every seed and over the seeds that were not used to tune the plant (``--screening``; by default the seeds on which
the example's counts and the reference set's margin factor were chosen: 2001 to 2005, 5101 to 5110 and 5211 to 5220),
so that a figure can be read on seeds that chose nothing. The wall time and the load go to standard error. The orders
are drawn, so another platform can give other numbers.

Variants. ``--area-assignment NAME`` replaces the script's area assignment policy by the registry name
``NAME`` with no parameters (``AssignAtRelease`` or ``AssignAtRetrievalStart``), or by ``AssignAtRetrievalStart:F``,
with ``margin_factor`` F, and ``--interarrival MEAN`` runs the plant as the script sized it with its orders
arriving at an exponential interarrival of mean ``MEAN`` seconds (the script's mean over 1.1 for 10 % more orders):
the sizer is not run again, so the counts, the rack and ``k`` are the script's. Both are made in the worker process
before the script's text runs, by replacing ``plant_controller`` and ``build_plant`` of
``simulatte.intralogistics.plant`` with wrappers that change that one argument; the script's text is not edited. After
the run the plant that was built is checked against the request (the area assignment policy's class, ``margin_factor``
and ``margin``, and the interarrival), so a script that no longer builds through those two functions stops the run with
an exception instead of running unchanged; each JSON record gives what was applied (``applied``). The table's first
line names a variant and the warm-up read from the script's configuration.

Lines. Every run also observes its production lines' states (``free``, ``producing``, ``awaiting_pickup``) from
the four bus events that change them, as an observer that changes nothing (``LineStates``): each line's idle share is
its time ``free`` in the window over the window, beside its ``pickup_wait_share``. The table gives their least
and largest over the lines; the JSON records give each line's.

Processes. Each run is one fresh worker process (the ``spawn`` start method, ``benchmarks/bounded_runs.py``), at most
``--jobs`` at once (4 by default, 4 at most), with a wall-clock limit per run (``--limit``, 1,200 s by default) that
the parent enforces by terminating the process, so the script runs on Windows as on POSIX; a run it cuts is listed as
``cut`` with no figures. A run of a full day of the example as it stands takes two to three minutes on a workstation
with four at once. The exit status is 1 when a run did not complete (a ``RunFailure``, a cut run or an
exception) and 0 otherwise.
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
from tests.intralogistics.plant.named import area_assignment, area_assignment_text  # noqa: E402

SCRIPT = ROOT / "examples" / "plant_realistic.py"
HOURS_LINE = "HOURS = 4  #"
SEED_LINE = "SEED = 1\n"
MAX_JOBS = 4
SCREENING = (*range(2001, 2006), *range(5101, 5111), *range(5211, 5221))


def script_text(hours: float, seed: int) -> str:
    """The text of the example with ``HOURS`` and ``SEED`` replaced; ``ValueError`` when either line has changed."""
    text = SCRIPT.read_text(encoding="utf-8")
    for line in (HOURS_LINE, SEED_LINE):
        if text.count(line) != 1:
            raise ValueError(f"{SCRIPT.name}: expected the line {line.strip()!r} once; update this benchmark")
    hours_text = str(int(hours)) if float(hours).is_integer() else str(hours)
    return text.replace(HOURS_LINE, f"HOURS = {hours_text}  #").replace(SEED_LINE, f"SEED = {seed}\n")


class LineStates:
    """The time each production line of `plant` spends in each of its states within ``[t_0, t_1]``, from the events
    that change them (``batch.assigned``, ``production.started``, ``production.finished``, ``batch.completed``).
    A subscriber of the bus that reads the lines and changes nothing (observers never change results)."""

    def __init__(self, plant: Any, t_0: float, t_1: float) -> None:
        from simulatte.intralogistics.plant.events import (
            BatchAssigned,
            BatchCompleted,
            ProductionFinished,
            ProductionStarted,
        )

        self.env, self.lines, self.t_0, self.t_1 = plant.env, plant.lines, t_0, t_1
        self.plant = plant
        self.controller: Any = None  # the controller given to build_plant, set by the wrapper
        now = float(self.env.now)
        self._last = {line.id: (now, line.state) for line in self.lines}
        self.time: dict[str, dict[str, float]] = {line.id: {} for line in self.lines}
        types = (BatchAssigned, ProductionStarted, ProductionFinished, BatchCompleted)
        self.env.bus.subscribe(self._changed, types)

    def _add(self, name: str, until: float) -> None:
        since, state = self._last[name]
        span = min(until, self.t_1) - max(since, self.t_0)
        if span > 0:
            self.time[name][state] = self.time[name].get(state, 0.0) + span

    def _changed(self, event: Any) -> None:
        now = float(self.env.now)
        for line in self.lines:
            self._add(line.id, now)
            self._last[line.id] = (now, line.state)

    def idle_shares(self) -> dict[str, float]:
        """Each line's time ``free`` in the window up to now over the window up to now (up to ``t_1``)."""
        end = min(float(self.env.now), self.t_1)
        for line in self.lines:
            self._add(line.id, end)
            self._last[line.id] = (end, line.state)
        window = end - self.t_0
        return {name: (times.get("free", 0.0) / window if window > 0 else 0.0) for name, times in self.time.items()}


def _install_variant(area_assignment_name: str | None, interarrival: float | None, observed: list[LineStates]) -> Any:
    """Replace ``plant_controller`` and ``build_plant`` of ``simulatte.intralogistics.plant`` by wrappers: the first
    puts the policy `area_assignment_name` names (:func:`area_assignment`) in its slot (when given), the second gives
    the configuration the exponential interarrival of mean `interarrival` (when given) and observes the built plant's
    lines into `observed`. Returns the undo."""
    import simulatte.intralogistics.plant as package
    from simulatte.intralogistics.plant import Dist

    plant_controller, build_plant = package.plant_controller, package.build_plant

    def controller(**slots: Any) -> Any:
        if area_assignment_name is not None:
            slots["area_assignment"] = area_assignment(area_assignment_name)
        return plant_controller(**slots)

    def build(env: Any, config: Any, **kwargs: Any) -> Any:
        if interarrival is not None:
            config = config.replace("demand.order_interarrival_time", Dist.exponential(interarrival))
        plant = build_plant(env, config, **kwargs)
        t_0 = float(config.run.warm_up)
        lines = LineStates(plant, t_0, t_0 + float(config.run.observation_duration))
        lines.controller = kwargs.get("controller")
        observed.append(lines)
        return plant

    package.plant_controller, package.build_plant = controller, build  # ty: ignore[invalid-assignment]

    def undo() -> None:
        package.plant_controller, package.build_plant = plant_controller, build_plant

    return undo


def _policy_name(policy: object) -> str:
    """The public class name of a slot's policy (the registry may build a private subclass, as for ``EnergyAware``)."""
    return next(c.__name__ for c in type(policy).__mro__ if not c.__name__.startswith("_"))


def describe_area_assignment(policy: object) -> dict[str, str | None]:
    """The area assignment policy's class and, for ``AssignAtRetrievalStart``, its ``margin_factor`` and ``margin``."""
    factor, margin = getattr(policy, "margin_factor", None), getattr(policy, "margin", None)
    return {
        "policy": _policy_name(policy),
        "margin_factor": None if factor is None else str(factor),
        "margin": None if margin is None else str(margin),
    }


def applied(observed: list[LineStates], area_assignment_name: str | None, interarrival: float | None) -> dict[str, Any]:
    """What the run applied: the area assignment of the controller given to ``build_plant`` and the plant's
    interarrival. ``RuntimeError`` when the script built no plant through the wrapped ``build_plant``, or when either
    differs from the request: a variant is never ignored in silence."""
    from simulatte.intralogistics.plant import Dist, policy

    if len(observed) != 1 or observed[0].controller is None:
        raise RuntimeError("the script did not build one plant with a controller through build_plant: no variant")
    plant_config = observed[0].plant.config
    area = describe_area_assignment(observed[0].controller.area_assignment)
    arrivals = plant_config.demand.order_interarrival_time
    record = {
        "area_assignment": area,
        "interarrival": {"form": arrivals.form, **{k: str(v) for k, v in arrivals.params.items()}},
    }
    if area_assignment_name is not None:
        wanted = area_assignment(area_assignment_name)
        wanted = policy("area_assignment", wanted) if isinstance(wanted, str) else wanted
        if describe_area_assignment(wanted) != area:
            raise RuntimeError(f"area assignment asked {describe_area_assignment(wanted)}, applied {area}")
    if interarrival is not None and arrivals != Dist.exponential(interarrival):
        raise RuntimeError(f"interarrival asked exponential({interarrival}), applied {record['interarrival']}")
    return record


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
        "warm_up": t_0,
        "due": int(kpis["orders_due"]),
        "completed": int(completed),
        # absent, not 0, when no due order was completed (``late_share`` is then absent): no order was late or on time
        "late": round(kpis["late_share"] * completed) if kpis.get("late_share") is not None else None,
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
    record["pickup_wait"] = {line.id: kpis.get(f"{line.id}:pickup_wait_share") for line in plant.lines}
    return record


def run_one(
    seed: int, hours: float, area_assignment: str | None = None, interarrival: float | None = None
) -> dict[str, Any]:
    """One seed in this process: the script's text executed with its output discarded, in the variant that
    `area_assignment` and `interarrival` give (None: the script's own). The limit is the parent's (``run_bounded``)."""
    record: dict[str, Any] = {"seed": seed, "outcome": "completed"}
    observed: list[LineStates] = []
    undo = _install_variant(area_assignment, interarrival, observed)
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
    finally:
        undo()
    record["wall"] = time.perf_counter() - started
    if record["outcome"] == "completed" or record["outcome"].startswith("failure"):
        record["applied"] = applied(observed, area_assignment, interarrival)
        record.update(measure(scope))
        record["line_idle"] = observed[0].idle_shares()
    return record


def _number(value: float | None, digits: int = 0) -> str:
    return "absent" if value is None else f"{value:,.{digits}f}"


def _spread(values: dict[str, float | None] | None) -> str:
    """The least and the largest of a line's shares, ``0.02 to 0.08``; ``absent`` when there is none."""
    known = [v for v in (values or {}).values() if v is not None]
    return "absent" if not known else f"{min(known):.2f} to {max(known):.2f}"


def seed_ranges(seeds: Sequence[int]) -> str:
    """The seeds in increasing order, each run of consecutive seeds as ``first to last``: ``1 to 4, 6``; ``none`` for
    no seed."""
    runs: list[list[int]] = []
    for seed in sorted(set(seeds)):
        if runs and seed == runs[-1][1] + 1:
            runs[-1][1] = seed
        else:
            runs.append([seed, seed])
    return ", ".join(str(a) if a == b else f"{a} to {b}" for a, b in runs) or "none"


def _totals(label: str, records: Sequence[dict[str, Any]]) -> str:
    done = [r for r in records if "due" in r]
    if not done:
        return f"| {label} | no run |"
    due, completed = (sum(r[key] for r in done) for key in ("due", "completed"))
    judged = [r for r in done if r["late"] is not None]  # a run with no due order completed has no late count
    late = sum(r["late"] for r in judged)
    judged_completed = sum(r["completed"] for r in judged)
    trucks = sum(r["yard_wait_count"] for r in done)
    yard = sum((r["yard_wait_mean"] or 0.0) * r["yard_wait_count"] for r in done) / trucks if trucks else None
    yard_max = max((r["yard_wait_max"] for r in done if r["yard_wait_max"] is not None), default=None)
    rack = sum(r["rack_occupancy_mean"] for r in done) / len(done)
    return (
        f"| {label} | {len(done)} | {due:,} | {completed:,} | {late if judged else 'absent'} "
        f"| {f'{late / judged_completed:.3f}' if judged_completed else 'no due order completed'} "
        f"| {_number(yard)} | {trucks:,} | {_number(yard_max)} | {_number(rack)} |"
    )


def table(
    records: Sequence[dict[str, Any]],
    hours: float,
    screening: Sequence[int],
    area_assignment: str | None = None,
    interarrival: float | None = None,
) -> str:
    """The Markdown of the runs: a row for each seed, then the totals over every seed and out of the screening seeds.
    The first line names the variant, if any."""
    keys = ("A", "B", "C")
    variant = "".join(
        [
            f", area assignment {area_assignment}" if area_assignment is not None else "",
            f", interarrival exponential of mean {interarrival:g} s" if interarrival is not None else "",
        ]
    )
    warm_up = next((r["warm_up"] for r in records if "warm_up" in r), None)
    after = "the script's warm-up" if warm_up is None else f"a warm-up of {warm_up / 3600:g} h"
    lines = [
        f"examples/plant_realistic.py, HOURS = {hours:g} after {after}{variant}",
        "",
        "| Seed | Outcome | Due | Completed | Late | Late share | Lateness mean (max) s "
        "| Yard wait mean (count, max) s | Rack mean (max) | Dock stay s | Utilisation A, B, C | Charges A, B, C "
        "| Line idle | Line pick-up wait |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(records, key=lambda r: r["seed"]):
        if "due" not in r:
            lines.append(f"| {r['seed']} | {r['outcome']} |" + " |" * 12)
            continue
        late = "absent" if r["late"] is None else r["late"]
        judged = r["late"] is not None and r["completed"]
        share = f"{r['late'] / r['completed']:.3f}" if judged else "no due order completed"
        utilization = ", ".join(_number(r[f"utilization_{k}"], 2) for k in keys)
        charges = ", ".join(_number(r[f"charges_{k}"]) for k in keys)
        lines.append(
            f"| {r['seed']} | {r['outcome']} | {r['due']} | {r['completed']} | {late} | {share} "
            f"| {_number(r['lateness_mean'], 1)} ({_number(r['lateness_max'])}) "
            f"| {_number(r['yard_wait_mean'])} ({r['yard_wait_count']}, {_number(r['yard_wait_max'])}) "
            f"| {_number(r['rack_occupancy_mean'])} ({_number(r['rack_occupancy_max'])}) "
            f"| {_number(r['dock_stay_mean'])} | {utilization} | {charges} "
            f"| {_spread(r.get('line_idle'))} | {_spread(r.get('pickup_wait'))} |"
        )
    others = [r for r in records if r["seed"] not in screening]
    lines += [
        "",
        "| Seeds | Runs | Due | Completed | Late | Late share | Yard wait mean s | Trucks | Yard wait max s "
        "| Rack mean of the seeds |",
        "|---|---|---|---|---|---|---|---|---|---|",
        _totals("all", records),
        _totals("out of the screening seeds " + seed_ranges(screening), others),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--seeds", type=int, nargs="+", default=list(range(3001, 3011)), help="SEED of the script, one run each"
    )
    parser.add_argument("--hours", type=float, default=24.0, help="HOURS of the script: observed after the warm-up")
    parser.add_argument(
        "--screening",
        type=int,
        nargs="*",
        default=list(SCREENING),
        help="the seeds the plant was tuned on, left out of the second totals row",
    )
    parser.add_argument("--jobs", type=int, default=MAX_JOBS, help=f"worker processes at once, at most {MAX_JOBS}")
    parser.add_argument("--limit", type=float, default=1200.0, help="wall-clock seconds a run, enforced by the parent")
    parser.add_argument("--json", type=Path, help="write one JSON record a run to this file")
    parser.add_argument(
        "--area-assignment",
        type=area_assignment_text,
        help="replace the script's area assignment policy by this registry name, with no parameters, or by "
        "AssignAtRetrievalStart:F, with margin_factor F",
    )
    parser.add_argument(
        "--interarrival",
        type=float,
        help="run the plant as the script sized it with an exponential interarrival of this mean, in seconds",
    )
    args = parser.parse_args(argv)
    if args.interarrival is not None and not args.interarrival > 0:
        parser.error("--interarrival must be positive")
    if not 1 <= args.jobs <= MAX_JOBS:
        parser.error(f"--jobs must be between 1 and {MAX_JOBS}")
    script_text(args.hours, args.seeds[0])  # the script still has its two constants
    started = time.perf_counter()
    print(f"load averages at the start: {load_averages() or 'unavailable'}", file=sys.stderr)
    records = []
    ends = run_bounded(
        run_one,
        [(seed, args.hours, args.area_assignment, args.interarrival) for seed in args.seeds],
        [args.limit] * len(args.seeds),
        jobs=args.jobs,
    )
    with contextlib.closing(ends):  # on an error or an interrupt the runs under way are stopped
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
    sys.stdout.write(table(records, args.hours, args.screening, args.area_assignment, args.interarrival))
    return 0 if all(r["outcome"] == "completed" for r in records) else 1


if __name__ == "__main__":
    sys.exit(main())
