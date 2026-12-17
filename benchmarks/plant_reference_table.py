"""The measured results of the reference plants with the named policies on fixed seeds, as Markdown tables.

The script reproduces the table of measured results of the plant's reference page: run it to check an installation
against that table, or to see what a change of a policy does to every reference plant at once.

Run from the repository root; the table goes to standard output and the progress to standard error:
  uv run --all-extras python benchmarks/plant_reference_table.py
  uv run --all-extras python benchmarks/plant_reference_table.py --out table.md --json runs.jsonl
  uv run --all-extras python benchmarks/plant_reference_table.py --load-observation 2592000 --jobs 3
  uv run --all-extras python benchmarks/plant_reference_table.py --scenarios sr01 sr02 --seeds 20261129
  uv run --all-extras python benchmarks/plant_reference_table.py --area-assignments AssignAtRelease
  uv run --all-extras python benchmarks/plant_reference_table.py --point-vehicles

What runs. Each scenario (``--scenarios``) on each seed (``--seeds``, by default 20261129 to 20261131) under each area
assignment policy (``--area-assignments``, both by default: ``AssignAtRelease`` and the reference set's
``AssignAtRetrievalStart``; ``AssignAtRetrievalStart:F`` runs that ``margin_factor``), with the named policies
(``named_controller(config, area_assignment=...)`` of ``tests/intralogistics/plant/named.py``: the reference set, and
``ThresholdThenFull`` where the battery is active), under ``WaitOnly`` and
``builtin_demand(composer=FixedComposer())``. ``PlantInvariants`` are off. The two policies run on the same
configuration and seed, so a pair of rows differs by the area assignment alone.

- ``sr01``, the small reference plant (``sr01_config()``), and ``sr02``, the small plant with batteries
  (``sr02_config()``): 3,600 s from a warm-up of 0, with their interarrival time of 600 s. Five orders are issued,
  the same on every seed.
- ``sr03a-constant``, the transverse plant (``sr03a_config()``) with a constant interarrival of 300 s, so that
  eleven orders are issued: 3,600 s. The transverse plant with nine docks, ``sr03b_config()``, is not run.
- ``sr04``, the load plant (``sr04_config()``): its warm-up of 604,800 s and an observation window of
  ``--load-observation`` seconds, 604,800 s (seven days) by default, so that the script takes a few minutes. The
  configuration's own window is 2,592,000 s (``--load-observation 2592000``, about six minutes a run on a
  workstation). The demand is drawn (exponential interarrival with a mean of 3,600 s, uniform lead time), so its
  orders depend on the seed and, across platforms, on the maths library.

The reference configurations carry vehicles with a body (length, width and gap) and a passing speed, and the runs use
them. With ``--point-vehicles`` every run applies ``POINT_VEHICLES`` of ``tests/intralogistics/plant/support.py`` to its
configuration: vehicles of no length, gap or width that pass at no cost, as the table was first published. The table
does not say which it is; the runs' records (``--json``) do (``point_vehicles``).

The table is a pure function of the runs: no wall time, load or commit is in it (those go to standard error), so that
two runs of the script on one machine print the same bytes, which ``--out`` writes to a file. It has three parts: the
runs (the horizon, the window, the outcome, the demand trace's ``sha256``, the platform and the interpreter of the
worker); the orders, the missions, the rack stock and the production lines' wait for a pick-up; and the fleets and
the traffic. Each part has a column for the area assignment policy, and its rows are in the order scenario, seed, area
assignment. ``--json`` writes one record per run.

Processes. Each run is one fresh worker process (the ``spawn`` start method, ``benchmarks/bounded_runs.py``), at most
``--jobs`` at once (3 by default, 3 at most), with a wall-clock limit per run (``--limit``) that the parent enforces by
terminating the process, so the script runs on Windows as on POSIX, and a cap of SimPy steps (``--steps``) a run. A run
stopped by the limit is listed as ``cut`` with no figures (what it had computed is lost with its process); one past the
cap is listed as ``step_cap`` with its figures to there. Either is counted as no result. The exit status is 1 when a
run did not complete (a failure, a standstill, a cut run, a raised exception) and 0 otherwise. A run stood still when
:func:`stood_still` says so of its KPIs, with a limit of 600 s.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import platform
import sys
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.bounded_runs import CUT, DONE, load_averages, run_bounded  # noqa: E402
from benchmarks.plant_deadlock_survey import DeadlockCount, _commit, _failure  # noqa: E402
from simulatte.failures import RunFailure  # noqa: E402
from simulatte.intralogistics.events import TrafficDeadlock  # noqa: E402
from simulatte.intralogistics.plant import (  # noqa: E402
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_environment,
    sr01_config,
    sr02_config,
    sr03a_config,
    sr04_config,
)
from simulatte.intralogistics.plant.config import Dist, PlantConfig  # noqa: E402
from tests.intralogistics.lane_worlds import StepLimit, bounded  # noqa: E402
from tests.intralogistics.plant.named import area_assignment, area_assignment_text, named_controller  # noqa: E402
from tests.intralogistics.plant.support import POINT_VEHICLES  # noqa: E402

MAX_JOBS = 3
"""At most three worker processes."""

SEEDS = (20261129, 20261130, 20261131)
"""The default seeds."""

AREA_ASSIGNMENTS = ("AssignAtRelease", "AssignAtRetrievalStart")
"""The area assignment policies of the table, in its order; the second is the reference set's."""

LOAD_OBSERVATION = 604800.0
"""The default observation window of the load plant, seven days (the configuration's own is 2,592,000 s)."""

LIMIT = 900.0
"""The default wall-clock limit of a run, in seconds."""

STEPS = 30_000_000
"""The step cap of a run: about four times the steps the load plant takes to its ``t_1`` (7.2 million, under
``WaitOnly``)."""

COMMAND = "uv run --all-extras python benchmarks/plant_reference_table.py"
"""The command that regenerates the table, with the defaults."""


def stood_still(kpis: Mapping[str, float], limit: float = 600.0) -> bool:
    """Whether a run stood still: a stuck wait reported and a wait open at the end, or a wait
    open for `limit` s, or no mission concluded for `limit` s while work was pending (an order of the window not
    completed, an issued order past its deadline or a truck in the yard; alone, a long time since the last mission marks
    a lull of the demand)."""
    open_wait = kpis.get("coordinator/traffic_wait_open_max", 0.0)
    stuck = any(value > 0 for name, value in kpis.items() if name.endswith("/stuck_waits"))
    if (stuck and open_wait > 0) or open_wait >= limit:
        return True
    pending = any(
        kpis.get(f"coordinator/{name}", 0.0) > 0
        for name in ("orders_incomplete", "backlog_past_deadline", "yard_wait_open_count")
    )
    return pending and kpis.get("coordinator/time_since_last_mission", 0.0) >= limit


def _sr01(observation: float) -> PlantConfig:
    return sr01_config()


def _sr03a(observation: float) -> PlantConfig:
    return sr03a_config().with_overrides({"demand.order_interarrival_time": Dist.constant(300)})


def _sr04(observation: float) -> PlantConfig:
    return sr04_config().with_overrides({"run.observation_duration": observation})


@dataclass(frozen=True)
class Scenario:
    """A reference scenario: its name in the table and its configuration (a function of the load plant's observation
    window, which only the load plant reads)."""

    name: str
    build: Callable[[float], PlantConfig]


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("sr01", _sr01),
    Scenario("sr02", lambda observation: sr02_config()),
    Scenario("sr03a-constant", _sr03a),
    Scenario("sr04", _sr04),
)
"""The scenarios of the table, in its order."""

NAMES = tuple(scenario.name for scenario in SCENARIOS)


@dataclass(frozen=True)
class RunSpec:
    """One run, as sent to a worker: the scenario's name, the seed, the area assignment policy, the load plant's
    observation window, the limits and the log level; ``point_vehicles`` applies ``POINT_VEHICLES`` to the
    configuration."""

    scenario: str
    seed: int
    area_assignment: str = AREA_ASSIGNMENTS[0]
    observation: float = LOAD_OBSERVATION
    limit: float = LIMIT
    step_cap: int = STEPS
    log_level: str = "ERROR"
    point_vehicles: bool = False


def config_of(spec: RunSpec) -> PlantConfig:
    """The scenario's configuration with the run's seed, and with point vehicles when the run asks for them."""
    scenario = next(found for found in SCENARIOS if found.name == spec.scenario)
    config = scenario.build(spec.observation).with_overrides({"run.seed": spec.seed})
    return config.with_overrides(POINT_VEHICLES) if spec.point_vehicles else config


def platform_name() -> str:
    """The operating system and the architecture, with the C library on Linux (the maths library is what can make a
    drawn demand differ between platforms)."""
    name = f"{platform.system()} {platform.machine()}"
    if sys.platform.startswith("linux"):
        library, version = platform.libc_ver()
        if library:
            name += f" {library} {version}"
    return name


def interpreter_name() -> str:
    """The interpreter's implementation and version."""
    return f"{platform.python_implementation()} {platform.python_version()}"


# ---------------------------------------------------------------------------------------------------------------------
# One run


def _plant_run(spec: RunSpec, row: dict[str, Any]) -> None:
    """Build and run `spec` in this process, filling `row`."""
    config = config_of(spec)
    env = plant_environment(config, log_level=spec.log_level)
    plant = build_plant(
        env,
        config,
        controller=named_controller(config, area_assignment=area_assignment(spec.area_assignment), traffic="WaitOnly"),
        demand=builtin_demand(composer=FixedComposer()),
    )
    collectors = plant.attach_kpis()
    start = float(config.with_defaults().run.warm_up or 0)
    deadlocks = DeadlockCount(start)
    env.bus.subscribe(deadlocks, (TrafficDeadlock,))
    row["horizon"] = plant.horizon
    env.activate()
    counted = bounded(env, spec.step_cap)
    try:
        plant.run()
        row["outcome"] = "completed"
    except RunFailure as failure:
        nodes = {
            agv.id: (None if agv.current_node is None else agv.current_node.id)
            for fleet in plant.fleets.values()
            for agv in fleet.vehicles
        }
        row["outcome"] = failure.kind
        row["failure"] = _failure(failure, nodes)
    except StepLimit:
        row["outcome"] = "step_cap"
    row["end"] = float(env.now)
    row["steps"] = min(counted[0], spec.step_cap)
    row["deadlocks_resolved"] = deadlocks.resolved
    row["deadlocks_unresolved"] = deadlocks.unresolved
    row["demand_trace"] = plant.demand_trace.sha256
    kpis: dict[str, float] = dict(collectors.plant.scalars())
    for group in (collectors.fleets, collectors.traffic):
        for collector in group.values():
            kpis |= collector.scalars()
    row["kpis"] = kpis
    if row["outcome"] == "completed":
        if stood_still(kpis):
            row["outcome"] = "stood_still"
    orders = plant.orders()
    row["orders_issued"] = len(orders)
    row["orders_completed_total"] = sum(order.completed for order in orders)
    row["lines"] = sorted(line.id for line in plant.lines)


def run_one(spec: RunSpec) -> dict[str, Any]:
    """Run `spec` in this process: its record (the spec, the platform and interpreter, the outcome, the KPIs, the
    deadlocks counted once each, the demand trace's hash and the wall seconds). Its wall-clock limit is the parent's."""
    row: dict[str, Any] = asdict(spec)
    row["platform"] = platform_name()
    row["interpreter"] = interpreter_name()
    row["load_before"] = list(load_averages())
    started = time.perf_counter()
    try:
        _plant_run(spec, row)
    except Exception as exc:
        row["outcome"] = "raised"
        row["raised"] = "".join(traceback.format_exception(exc)).strip()[-4000:]
    row["wall"] = time.perf_counter() - started
    row["load_after"] = list(load_averages())
    return row


def ended_row(spec: RunSpec, status: str, value: Any, wall: float) -> dict[str, Any]:
    """The record of a run that did not return one: the limit ran out (``cut``, with no figures), or the worker raised
    outside `run_one`'s handler or ended without a result (``raised``)."""
    row: dict[str, Any] = asdict(spec)
    row["platform"] = platform_name()
    row["interpreter"] = interpreter_name()
    row["wall"] = wall
    if status == CUT:
        row["outcome"] = "cut"
    else:
        row["outcome"] = "raised"
        row["raised"] = str(value).strip()[-4000:]
    return row


# ---------------------------------------------------------------------------------------------------------------------
# The table


def _cell(value: float | None, digits: int) -> str:
    """`value` with `digits` decimals; ``-`` when the KPI is absent."""
    return "-" if value is None else f"{value:.{digits}f}"


def _count(value: float | None) -> str:
    return "-" if value is None else f"{value:.0f}"


def _fleets(kpis: Mapping[str, float], suffix: str) -> dict[str, float]:
    """The fleets' KPIs named ``fleet-<key>/<suffix>``, by key."""
    prefix, tail = "fleet-", "/" + suffix
    return {
        name[len(prefix) : -len(tail)]: value
        for name, value in sorted(kpis.items())
        if name.startswith(prefix) and name.endswith(tail)
    }


def _by_fleet(kpis: Mapping[str, float], suffix: str, digits: int) -> str:
    found = _fleets(kpis, suffix)
    return " / ".join(f"{key} {value:.{digits}f}" for key, value in found.items()) or "-"


def _sum(kpis: Mapping[str, float], suffix: str) -> float | None:
    found = _fleets(kpis, suffix)
    return sum(found.values()) if found else None


def _line_wait(row: Mapping[str, Any]) -> str:
    """The mean over the lines of their share of the window waiting for a pick-up (``pickup_wait_share``)."""
    return _cell(row["kpis"].get("coordinator/pickup_wait_share"), 3)


def _rack(kpis: Mapping[str, float]) -> str:
    """The pallets in the racks over the window, time-weighted mean and maximum."""
    mean, peak = kpis.get("coordinator/rack_occupancy_mean"), kpis.get("coordinator/rack_occupancy_max")
    return f"{_cell(mean, 1)} / {_count(peak)}"


def _energy(kpis: Mapping[str, float]) -> str:
    consumed, charged = _sum(kpis, "energy_consumed"), _sum(kpis, "energy_charged")
    if consumed is None and charged is None:
        return "-"
    return f"{_cell(consumed, 4)} / {_cell(charged, 4)}"


def policy_key(text: str) -> tuple[int, bool, Decimal]:
    """The order of an area assignment in the table: by :data:`AREA_ASSIGNMENTS`, a name before the same name with a
    factor (``AssignAtRetrievalStart:F``), the factors in increasing order."""
    name, colon, factor = text.partition(":")
    return AREA_ASSIGNMENTS.index(name), bool(colon), Decimal(factor) if colon else Decimal(0)


def ordered(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """`rows` in the table's order: scenario, seed, then area assignment policy."""
    return sorted(
        rows,
        key=lambda row: (NAMES.index(row["scenario"]), row["seed"], policy_key(row["area_assignment"])),
    )


def _markdown(headers: Sequence[str], body: Sequence[Sequence[str]], right: Sequence[int] = ()) -> list[str]:
    """A Markdown table; the columns of the indices `right` are aligned right."""
    rule = ["---:" if index in right else "---" for index in range(len(headers))]
    lines = [headers, rule, *body]
    return ["| " + " | ".join(line) + " |" for line in lines]


def table(rows: Sequence[Mapping[str, Any]]) -> str:
    """The Markdown tables of `rows` (see the module's docstring): a pure function of them."""
    found = ordered(rows)
    runs = [
        [
            row["scenario"],
            str(row["seed"]),
            row["area_assignment"],
            f"{row['end']:.0f}" if "end" in row else "-",
            _cell(row["kpis"].get("coordinator/observed_duration"), 0) if "kpis" in row else "-",
            row["outcome"],
            f"`{row['demand_trace']}`" if row.get("demand_trace") else "-",
            row["platform"],
            row["interpreter"],
        ]
        for row in found
    ]
    orders = []
    fleets = []
    for row in found:
        kpis: Mapping[str, float] = row.get("kpis", {})
        orders.append(
            [
                row["scenario"],
                str(row["seed"]),
                row["area_assignment"],
                _count(kpis.get("coordinator/orders_due")),
                _count(kpis.get("coordinator/orders_due_completed")),
                _cell(kpis.get("coordinator/late_share"), 3),
                _cell(kpis.get("coordinator/lateness_mean"), 1),
                _cell(kpis.get("coordinator/lateness_max"), 1),
                " / ".join(_cell(kpis.get(f"coordinator/{kind}_mission_time_mean"), 1) for kind in "abc"),
                _cell(kpis.get("coordinator/yard_wait_mean"), 1),
                _rack(kpis),
                _line_wait(row) if kpis else "-",
            ]
        )
        fleets.append(
            [
                row["scenario"],
                str(row["seed"]),
                row["area_assignment"],
                _by_fleet(kpis, "utilization", 3),
                _count(_sum(kpis, "waits")),
                _count(_sum(kpis, "stuck_waits")),
                f"{row['deadlocks_resolved']} / {row['deadlocks_unresolved']}" if "deadlocks_resolved" in row else "-",
                _energy(kpis),
            ]
        )
    parts = [
        "**Runs**",
        "",
        *_markdown(
            [
                "Scenario",
                "Seed",
                "Area assignment",
                "Run to (s)",
                "Window (s)",
                "Outcome",
                "Demand trace",
                "Platform",
                "Interpreter",
            ],
            runs,
            right=(1, 3, 4),
        ),
        "",
        "**Orders, missions and the lines' wait**",
        "",
        *_markdown(
            [
                "Scenario",
                "Seed",
                "Area assignment",
                "Orders due",
                "Completed",
                "Late share",
                "Lateness mean (s)",
                "Lateness max (s)",
                "Mission time A / B / C (s)",
                "Yard wait mean (s)",
                "Rack stock mean / max (pallets)",
                "Line's wait for a pick-up (share)",
            ],
            orders,
            right=(1, 3, 4, 5, 6, 7, 9, 10, 11),
        ),
        "",
        "**Fleets and traffic**",
        "",
        *_markdown(
            [
                "Scenario",
                "Seed",
                "Area assignment",
                "Utilization by fleet",
                "Traffic waits",
                "Stuck waits",
                "Deadlocks resolved / unresolved",
                "Energy consumed / charged (kWh)",
            ],
            fleets,
            right=(1, 4, 5),
        ),
    ]
    return "\n".join(parts) + "\n"


def problems(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """One line for each run that did not complete."""
    return [
        f"{row['scenario']} seed {row['seed']} {row['area_assignment']}: {row['outcome']}"
        + (f" ({row['failure']['kind']})" if "failure" in row else "")
        + (f": {row['raised'].splitlines()[-1]}" if row["outcome"] == "raised" else "")
        for row in ordered(rows)
        if row["outcome"] != "completed"
    ]


# ---------------------------------------------------------------------------------------------------------------------
# The command line


def _jobs(text: str) -> int:
    value = int(text)
    if not 1 <= value <= MAX_JOBS:
        raise argparse.ArgumentTypeError(f"1 to {MAX_JOBS} worker processes, got {text}")
    return value


def _positive(text: str) -> float:
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError(f"a positive number, got {text}")
    return value


def parser() -> argparse.ArgumentParser:
    found = argparse.ArgumentParser(
        description="The measured results of the reference plants with the named policies on fixed seeds, as Markdown.",
        epilog="See the module's docstring for what runs and what the table holds.",
    )
    found.add_argument(
        "--scenarios",
        nargs="+",
        choices=NAMES,
        default=list(NAMES),
        help="the scenarios to run: the small reference plant (sr01), the small plant with batteries (sr02), the "
        "transverse plant with an order every 300 s (sr03a-constant), the load plant (sr04); default all",
    )
    found.add_argument("--seeds", nargs="+", type=int, default=list(SEEDS), help="the seeds of every scenario")
    found.add_argument(
        "--area-assignments",
        nargs="+",
        type=area_assignment_text,
        default=list(AREA_ASSIGNMENTS),
        help="the area assignment policies to run, each on every scenario and seed (default both): a name, or "
        "AssignAtRetrievalStart:F for its margin_factor F",
    )
    found.add_argument(
        "--load-observation",
        type=_positive,
        default=LOAD_OBSERVATION,
        help=f"the load plant's observation window in seconds (default {LOAD_OBSERVATION:.0f}; the configuration's own "
        "is 2592000)",
    )
    found.add_argument(
        "--point-vehicles",
        action="store_true",
        help="run with point vehicles that pass at no cost (the overrides POINT_VEHICLES) instead of the reference "
        "plants' vehicles with a body and a passing speed",
    )
    found.add_argument("--jobs", type=_jobs, default=MAX_JOBS, help=f"worker processes, 1 to {MAX_JOBS} (default 3)")
    found.add_argument("--limit", type=_positive, default=LIMIT, help="wall-clock seconds a run may take (default 900)")
    found.add_argument("--steps", type=int, default=STEPS, help="SimPy steps a run may take")
    found.add_argument("--log-level", default="ERROR", help="the environments' log level (default ERROR)")
    found.add_argument("--out", type=Path, help="write the table to this file (replaced) as well as to standard output")
    found.add_argument("--json", type=Path, help="write the runs' records, one JSON line each (replaced)")
    return found


def specs_of(args: argparse.Namespace) -> list[RunSpec]:
    """The runs the arguments ask for, the longest first (the load plant), so that the pool ends together."""
    names = [name for name in reversed(NAMES) if name in args.scenarios]
    return [
        RunSpec(name, seed, policy, args.load_observation, args.limit, args.steps, args.log_level, args.point_vehicles)
        for name in names
        for seed in args.seeds
        for policy in args.area_assignments
    ]


def _say(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _uptime() -> str:
    load = load_averages()
    return "load averages " + (" ".join(f"{value:.2f}" for value in load) if load else "unavailable")


def _load_text(row: Mapping[str, Any]) -> str:
    """The first load average before and after a run, or ``unavailable`` (a cut run, or a platform with none)."""
    before, after = row.get("load_before"), row.get("load_after")
    return f"{before[0]:.2f} -> {after[0]:.2f}" if before and after else "unavailable"


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    specs = specs_of(args)
    started = time.perf_counter()
    commit = _commit()
    _say(
        f"{len(specs)} runs, jobs {args.jobs}, a fresh process per run; commit {commit}; "
        f"{'point vehicles' if args.point_vehicles else 'vehicles with a body'}; {_uptime()}"
    )
    rows: list[dict[str, Any]] = []
    ends = run_bounded(run_one, [(spec,) for spec in specs], [spec.limit for spec in specs], jobs=args.jobs)
    with contextlib.closing(ends):  # on an error or an interrupt the runs under way are stopped
        for spec, end in zip(specs, ends, strict=True):
            row = end.value if end.status == DONE else ended_row(spec, end.status, end.value, end.wall)
            rows.append(row)
            _say(
                f"{row['scenario']} seed {row['seed']} {row['area_assignment']}: {row['outcome']} "
                f"at {row.get('end', 0.0):.0f} s, wall {row['wall']:.1f} s, load {_load_text(row)}"
            )
    text = table(rows)
    print(text, end="")
    if args.out is not None:
        args.out.write_text(text)
    if args.json is not None:
        args.json.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in ordered(rows)))
    failed = problems(rows)
    for line in failed:
        _say(f"NOT COMPLETED {line}")
    status = 1 if failed else 0
    _say(f"{len(rows)} runs, {time.perf_counter() - started:.0f} s, {_uptime()}; exit status {status}")
    return status


if __name__ == "__main__":
    sys.exit(main())
