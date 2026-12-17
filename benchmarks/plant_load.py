"""What a month of the load plant costs to run with the named policies: wall time, steps, memory and trace size.

The script runs the load plant, ``sr04_config()``, to the end of its observation window, one seed a run, and writes one
JSON line per run with the cost of the run and what the plant did; ``--summary`` prints the lines again as a report.

Run from the repository root, one run at a time for the timings:
  uv run --all-extras python benchmarks/plant_load.py --seeds 20261129 20261130 20261131 --out load.jsonl
  uv run --all-extras python benchmarks/plant_load.py --seeds 20261129 20261130 20261131 --trace --out load.jsonl
  uv run --all-extras python benchmarks/plant_load.py --seeds 20261129 --trace --profile --out load.jsonl
  uv run --all-extras python benchmarks/plant_load.py --seeds 20261129 20261130 20261131 --traffic standard \
      --out load.jsonl
  uv run --all-extras python benchmarks/plant_load.py --seeds 20261129 20261130 20261131 --policy no-aisle-reservation \
      --jobs 3 --out load.jsonl
  uv run --all-extras python benchmarks/plant_load.py --summary load.jsonl

What runs. The load plant (``sr04_config()`` of ``simulatte.intralogistics.plant``, its ``run.seed`` the seed) with the
built-in demand and ``FixedComposer`` (every order [(S1, 22), (S2, 11)]) and the named policies
(``named_controller(config)``, the reference set). ``--area-assignment`` names the area assignment policy: the reference
set's ``AssignAtRetrievalStart`` by default, ``AssignAtRetrievalStart:F`` for that ``margin_factor``, or
``AssignAtRelease``. The traffic policy is ``WaitOnly`` or, with ``--traffic standard``, ``StandardTrafficPolicy``.
``--policy no-aisle-reservation`` puts ``AsFirstWorded`` in the missions A and B slot: the named policy without its
reservation of a rack aisle for the oldest request that was passed over. Each run goes to ``t_1 = warm_up +
observation_duration = 3,196,800 s``; ``--horizon H`` sets ``run.warm_up`` 0 and ``run.observation_duration`` H instead.
``PlantInvariants`` are off, since they cost about eighteen times the run; ``--invariants on`` checks them after every
event. ``--trace`` attaches a ``TraceRecorder`` at level ``full`` (kept in ``--keep DIR``, else removed once measured).
``--profile`` runs under ``cProfile`` instead (a separate run: its wall time is not a measurement of the run).
Processes. Each run is one fresh worker process (a ``ProcessPoolExecutor`` with the ``spawn`` start method and
``max_tasks_per_child=1``), at most ``--jobs`` at once (1 by default, so that timings are taken one run at a time; at
most 4), with a wall-clock limit per run (``--limit``, by ``SIGALRM``: POSIX only) and a cap of ``--steps`` SimPy
steps (``step_cap`` in the row; ``steps`` is the count taken); a run cut by either is counted apart (``cut``,
``step_cap``), with the steps it took and the instant it reached, and never as reaching its horizon.

What each run records, one JSON line appended to ``--out`` (and printed):

- the spec; the commit (``+dirty`` when the tree has changes), the machine (architecture, processor, cores, memory,
  operating system), the interpreter and the package versions;
- the 1-, 5- and 15-minute load averages before and after the run, and the 1-minute load average sampled by the parent
  every 10 s while the run is under way (count, mean, most);
- the outcome: ``completed``; ``stood_still``, by the two rules of ``plant_deadlock_survey.py`` (which do not ask
  whether work was pending, so a lull of the demand is labelled so too); a ``RunFailure`` kind with its diagnosis
  and, for a deadlock, its shape; ``cut``; ``step_cap``; ``raised``;
- the wall seconds from creating the environment to closing it (the trace flushed), of which the build; the SimPy
  steps processed and the events emitted on the bus (domain and observer events with a subscriber, ``env``'s sequence
  counter); steps per wall second and simulated over wall seconds;
- peak memory (``ru_maxrss`` of the worker, in bytes, and its value before the build: the interpreter and the
  imports); bytes written by kind (the events trace, the demand trace under ``env.artifacts_dir``);
- the pallets created (in the run and in the window), the missions concluded in the run and by type in the window
  (``PlantKPIs``); the semantic digest where the run computes one (a traced run: the trace recorder enables it); the
  count of ``PlantInvariants`` checks with ``--invariants on``;
- the final state: orders issued and completed, backlog past and not past its deadline, trucks in the yard and at the
  docks, ready pallets waiting on the lines' stands, rack slots occupied, pallets in staging;
- the orders' staging: the orders whose every expected position in their staging area received its drop-off, the
  instant of the last of those drop-offs, how many were staged after their appointment and by how much at most, and
  how many orders past their appointment at the run's end were not staged;
- every KPI of ``Plant.attach_kpis`` (read the mission times from ``PlantKPIs``, which splits them by mission phase:
  ``FleetKPIs`` counts the time on a truck bed as service time); the deadlocks resolved and unresolved, each counted
  once; and the time the production lines wait for a pick-up, as ``plant_deadlock_survey.py`` reads it.

With ``--profile``, the profile: the own time of the functions of each part of the code (a partition: reference
policies, the plant's view, the rest of the plant, stock slots, routing, traffic, travel and motion, recording, KPIs,
the event bus, the layout, SimPy, the standard library; a builtin's or the standard library's own time goes to its
callers' parts) and the cumulative time of entry points (the reference policies' ``decide`` and ``choose``, the
routers' ``route``, the decision round), which overlap one another, with the functions of most own time.

``--summary FILE ...`` prints the rows again, with each profile's overhead against the unprofiled run of the same
seed and mode. The exit status is 1 when a run ended ``invalid_decision`` or ``stalled`` (a defect) or raised, else 0.
"""

from __future__ import annotations

import argparse
import cProfile
import importlib.metadata
import json
import math
import multiprocessing
import os
import platform
import pstats
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.plant_deadlock_survey import (  # noqa: E402
    DEFECTS,
    MAX_JOBS,
    DeadlockCount,
    _alarm,
    _commit,
    _Cut,
    _failure,
    _jobs,
    _positive,
    line_waits,
    standstill,
)
from simulatte.failures import RunFailure  # noqa: E402
from simulatte.intralogistics.events import (  # noqa: E402
    MissionConcluded,
    PalletCreated,
    PalletMoved,
    TrafficDeadlock,
)
from simulatte.intralogistics.plant import (  # noqa: E402
    TRACE_FILE,
    FixedComposer,
    OrderAssigned,
    Plant,
    ShippingOrder,
    build_plant,
    builtin_demand,
    plant_environment,
    sr04_config,
)
from simulatte.intralogistics.plant.config import PlantConfig  # noqa: E402
from simulatte.trace import TraceRecorder  # noqa: E402
from tests.intralogistics.lane_worlds import StepLimit, bounded  # noqa: E402
from tests.intralogistics.plant.named import (  # noqa: E402
    AsFirstWorded,
    area_assignment,
    area_assignment_text,
    named_controller,
)
from tests.intralogistics.plant.support import PlantInvariants  # noqa: E402

SEEDS = (20261129, 20261130, 20261131)
"""The three seeds of the examples above and of the plant's reference table."""

T_1 = 3196800.0
"""The load plant's ``t_1 = warm_up + observation_duration`` (604,800 s + 2,592,000 s)."""

STEPS = 80_000_000
"""The default step cap: about ten times the steps a run to ``t_1`` takes (seed 20261129 to ``t_1`` under
``WaitOnly`` takes 7.2 million SimPy steps)."""

SAMPLE = 10.0
"""Seconds between two samples of the load average taken by the parent process while runs are under way."""

LIMIT = 3600.0
"""The default wall-clock limit of a run, in seconds."""

PACKAGES = ("simulatte", "simpy", "msgpack", "tabulate", "tqdm")


@dataclass(frozen=True)
class LoadSpec:
    """One run, as sent to a worker: the seed, the horizon (None for ``t_1``), the traffic policy, the missions A and B
    policy, the area assignment policy, whether ``PlantInvariants`` run, whether a trace is recorded, whether the run
    is profiled, where to keep the trace and the profile (None: removed once measured), the limits and the log level."""

    seed: int
    horizon: float | None = None
    traffic: str = "wait-only"
    policy: str = "named"
    area_assignment: str = "AssignAtRetrievalStart"
    invariants: bool = False
    trace: bool = False
    profile: bool = False
    keep: str | None = None
    limit: float = LIMIT
    step_cap: int = STEPS
    log_level: str = "ERROR"
    commit: str | None = None


def config_of(spec: LoadSpec) -> PlantConfig:
    """The load plant with the run's seed; with a horizon, warm-up 0 and observation the horizon."""
    values: dict[str, Any] = {"run.seed": spec.seed}
    if spec.horizon is not None:
        values |= {"run.warm_up": 0, "run.observation_duration": spec.horizon}
    return sr04_config().with_overrides(values)


# ---------------------------------------------------------------------------------------------------------------------
# The machine


def _sysctl(name: str) -> str | None:
    try:
        return subprocess.run(
            ["sysctl", "-n", name], capture_output=True, text=True, check=True, timeout=10
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def machine() -> dict[str, Any]:
    """The hardware, operating system, interpreter and package versions (no host name)."""
    processor: str | None = None
    memory: int | None = None
    if sys.platform == "darwin":
        processor = _sysctl("machdep.cpu.brand_string")
        found = _sysctl("hw.memsize")
        memory = int(found) if found and found.isdigit() else None
    elif sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    processor = line.partition(":")[2].strip()
                    break
            memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        except (OSError, ValueError):
            pass
    packages: dict[str, str | None] = {}
    for name in PACKAGES:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    return {
        "architecture": platform.machine(),
        "processor": processor or platform.processor() or None,
        "cores": os.cpu_count(),
        "memory_bytes": memory,
        "system": platform.platform(),
        "interpreter": f"{platform.python_implementation()} {platform.python_version()} {sys.platform}",
        "build": " ".join(platform.python_build()),
        "packages": packages,
    }


def _max_rss() -> int:
    """``ru_maxrss`` of this process in bytes (macOS reports bytes, Linux kibibytes). The module ``resource`` exists on
    POSIX only, and is imported here so that the rest of the script can be imported anywhere."""
    import resource

    found = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return found if sys.platform == "darwin" else found * 1024


# ---------------------------------------------------------------------------------------------------------------------
# The profile

PARTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("reference policies", ("simulatte/intralogistics/plant/reference.py",)),
    ("plant view", ("simulatte/intralogistics/plant/view.py",)),
    (
        "plant control, rules and model",
        ("simulatte/intralogistics/plant/",),
    ),
    ("stock slots and view", ("simulatte/intralogistics/policies.py", "simulatte/intralogistics/view.py")),
    ("routing", ("simulatte/intralogistics/routing.py", "simulatte/intralogistics/route_search.py")),
    (
        "traffic",
        (
            "simulatte/intralogistics/traffic.py",
            "simulatte/intralogistics/network.py",
            "simulatte/intralogistics/reservation.py",
            "simulatte/intralogistics/traffic_holdings.py",
            "simulatte/intralogistics/traffic_view.py",
            "simulatte/intralogistics/traffic_entities.py",
            "simulatte/intralogistics/traffic_policy.py",
        ),
    ),
    (
        "travel and motion",
        (
            "simulatte/intralogistics/travel.py",
            "simulatte/intralogistics/kinematics.py",
            "simulatte/intralogistics/speed.py",
            "simulatte/intralogistics/lanes.py",
        ),
    ),
    ("recording", ("simulatte/trace/", "simulatte/digest.py", "simulatte/logsinks.py")),
    (
        "KPIs",
        (
            "simulatte/kpi.py",
            "simulatte/collectors.py",
            "simulatte/intralogistics/metrics.py",
        ),
    ),
    (
        "event bus and entities",
        ("simulatte/events.py", "simulatte/environment.py", "simulatte/entities.py", "simulatte/_wire.py"),
    ),
    ("layout", ("simulatte/layout/",)),
    ("other intralogistics", ("simulatte/intralogistics/",)),
    ("other simulatte", ("simulatte/",)),
    ("SimPy", ("simpy/",)),
    ("benchmark and tests", ("benchmarks/", "tests/")),
)
"""The parts of the code by the prefix of a function's :func:`module_path`, first match wins (the plant's KPIs,
``plant/kpis.py``, fall in "plant control, rules and model" unless matched first: they are moved to "KPIs" by
:func:`part_of`)."""

ENTRIES: tuple[tuple[str, str, str], ...] = (
    ("reference decide", "simulatte/intralogistics/plant/reference.py", "decide"),
    ("reference choose", "simulatte/intralogistics/plant/reference.py", "choose"),
    ("routers' route", "simulatte/intralogistics/routing.py", "route"),
    ("decision rounds", "simulatte/intralogistics/coordinator.py", "_decide"),
)
"""The entry points whose cumulative time the profile reports: the label, the :func:`module_path` and the function
name; every
function of that name in that file is summed (``choose`` runs inside ``decide``, and both inside the rounds)."""


OTHER = "standard library and builtins"
"""The part of the functions outside the parts of :data:`PARTS`, for the own time not attributed to a caller."""


def module_path(filename: str) -> str | None:
    """`filename` as a path inside a package root: after ``site-packages/`` for an installed package
    (``simpy/core.py``), else relative to this checkout with ``src/`` left out (``simulatte/kpi.py``,
    ``benchmarks/plant_load.py``, ``tests/...``); None for any other file (the standard library) and for builtins. The
    checkout's own path may contain ``simulatte/``, so nothing is matched before this."""
    name = filename.replace(os.sep, "/")
    if "site-packages/" in name:  # first: the project's virtual environment lies inside the checkout
        return name.rsplit("site-packages/", 1)[1]
    root = ROOT.as_posix() + "/"
    if name.startswith(root):
        return name[len(root) :].removeprefix("src/")
    return None


def part_of(filename: str) -> str:
    """The part of the code `filename` belongs to (:data:`PARTS`, by the prefix of its :func:`module_path`);
    :data:`OTHER` for the standard library and builtins."""
    path = module_path(filename)
    if path is None:
        return OTHER
    if path == "simulatte/intralogistics/plant/kpis.py":
        return "KPIs"
    for label, prefixes in PARTS:
        if any(path.startswith(prefix) for prefix in prefixes):
            return label
    return OTHER


def profile_of(stats: pstats.Stats, top: int = 25) -> dict[str, Any]:
    """The profile's total (the sum of own times), the own time by part, the cumulative time of :data:`ENTRIES` and the
    `top` functions by own time.

    The own time of a function of the standard library or a builtin (a ``dict.get``, ``hash``, ``heapq.heappush``) is
    given to the parts of its callers, in proportion to the own time cProfile recorded for it under each caller, one
    level up: what such a caller of the standard library or a builtin calls stays in :data:`OTHER`."""
    table: Mapping[tuple[str, int, str], tuple[int, int, float, float, Any]] = stats.stats  # ty: ignore[missing-attribute]
    own: dict[str, list[float]] = {}
    cumulative: dict[str, list[float]] = {label: [] for label, _, _ in ENTRIES}
    for (filename, _, function), (_, _, tottime, cumtime, callers) in table.items():
        part = part_of(filename)
        shares = [(part_of(caller[0]), timing[2]) for caller, timing in (callers or {}).items()]
        called = math.fsum(share for _, share in shares)
        if part == OTHER and called > 0:
            for caller_part, share in shares:
                own.setdefault(caller_part, []).append(tottime * share / called)
        else:
            own.setdefault(part, []).append(tottime)
        path = module_path(filename)
        for label, wanted_path, wanted in ENTRIES:
            if function == wanted and path == wanted_path:
                cumulative[label].append(cumtime)
    ranked = sorted(table.items(), key=lambda item: -item[1][2])[:top]

    def short(filename: str) -> str:
        return module_path(filename) or filename.replace(os.sep, "/")

    return {
        "total": math.fsum(math.fsum(values) for values in own.values()),
        "own": {
            label: math.fsum(values) for label, values in sorted(own.items(), key=lambda item: -math.fsum(item[1]))
        },
        "cumulative": {label: math.fsum(values) for label, values in cumulative.items()},
        "top": [
            {"function": f"{short(filename)}:{line}:{function}", "own": tottime, "cumulative": cumtime, "calls": calls}
            for (filename, line, function), (_, calls, tottime, cumtime, _) in ranked
        ],
    }


# ---------------------------------------------------------------------------------------------------------------------
# One run


class Counts:
    """The pallets created (in the run and from `start`) and the missions concluded in the run."""

    def __init__(self, plant: Plant, start: float) -> None:
        self.start = start
        self.pallets = 0
        self.pallets_in_window = 0
        self.missions = 0
        plant.env.bus.subscribe(self, (PalletCreated, MissionConcluded))

    def __call__(self, event: PalletCreated | MissionConcluded) -> None:
        if isinstance(event, PalletCreated):
            self.pallets += 1
            self.pallets_in_window += float(event.t) >= self.start
        else:
            self.missions += 1


class Staging:
    """When each assigned order was staged: the first instant at which a drop-off has happened at every one of the
    positions of its staging area that it is expected to fill, checked at each ``pallet.moved`` and
    ``mission.concluded`` (a B mission concludes at the end of its drop-off) while the order is assigned and not yet
    staged."""

    def __init__(self, plant: Plant) -> None:
        self.plant = plant
        self.pending: list[ShippingOrder] = []
        self.at: dict[str, tuple[float, float]] = {}  # order id -> (staged at, appointment)
        plant.env.bus.subscribe(self, (OrderAssigned, PalletMoved, MissionConcluded))

    def __call__(self, event: OrderAssigned | PalletMoved | MissionConcluded) -> None:
        if isinstance(event, OrderAssigned):
            self.pending.append(next(order for order in reversed(self.plant.orders()) if order.id == event.order))
        for order in list(self.pending):
            if all(order.dropped(position) for position in order.expected):
                self.at[order.id] = (float(event.t), order.appointment)
                self.pending.remove(order)

    def summary(self, end: float) -> dict[str, Any]:
        late = [staged - appointment for staged, appointment in self.at.values() if staged > appointment]
        unstaged = [order for order in self.plant.orders() if order.id not in self.at and order.appointment < end]
        return {
            "orders_staged": len(self.at),
            "staged_after_appointment": len(late),
            "staged_after_appointment_max": max(late, default=0.0),
            "past_appointment_not_staged": len(unstaged),
        }


def _final(plant: Plant, kpis: Mapping[str, float]) -> dict[str, Any]:
    """The state at the run's end: the backlog and the trucks from the KPIs of the window (0 when absent), the
    pallets from the holders."""
    slots = sum(len(rack.positions) for rack in plant.racks)
    occupied = sum(len(rack.pallets()) for rack in plant.racks)
    return {
        "backlog_past_deadline": kpis.get("coordinator/backlog_past_deadline", 0.0),
        "backlog_not_past_deadline": kpis.get("coordinator/backlog_not_past_deadline", 0.0),
        "trucks_in_yard": kpis.get("coordinator/yard_wait_open_count", 0.0),
        "trucks_at_docks": kpis.get("coordinator/dock_stay_open_count", 0.0),
        "ready_pallets_waiting": sum(len(stand.pallets()) for stand in plant.stands),
        "rack_slots": slots,
        "rack_occupied": occupied,
        "rack_occupancy": occupied / slots if slots else 0.0,
        "staging_pallets": sum(len(area.pallets()) for area in plant.areas),
    }


def _plant_run(spec: LoadSpec, directory: Path, row: dict[str, Any]) -> None:
    """Build and run `spec` in this process, filling `row`; the environment's artifacts and the trace go to
    `directory`."""
    started = time.perf_counter()
    config = config_of(spec)
    slots: dict[str, Any] = {
        "traffic": "StandardTrafficPolicy" if spec.traffic == "standard" else "WaitOnly",
        "area_assignment": area_assignment(spec.area_assignment),
    }
    if spec.policy == "no-aisle-reservation":
        slots["missions_ab"] = AsFirstWorded()
    env = plant_environment(config, log_level=spec.log_level, artifacts_dir=directory)
    plant = build_plant(
        env, config, controller=named_controller(config, **slots), demand=builtin_demand(composer=FixedComposer())
    )
    collectors = plant.attach_kpis()
    monitor = PlantInvariants(plant) if spec.invariants else None
    warm_up = config.with_defaults().run.warm_up
    start = 0.0 if warm_up is None else float(warm_up)
    deadlocks = DeadlockCount(start)
    env.bus.subscribe(deadlocks, (TrafficDeadlock,))
    counts = Counts(plant, start)
    staging = Staging(plant)
    trace = directory / f"sr04-{spec.seed}.simtrace"
    if spec.trace:
        TraceRecorder(env, trace)  # level "full"
    row["horizon"] = plant.horizon
    env.activate()
    counted = bounded(env, spec.step_cap)  # the SimPy steps, StepLimit past the cap (as checked_run counts them)
    row["build_wall"] = time.perf_counter() - started
    try:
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
        except _Cut:  # the wall-clock limit ran out during the run: what the run did up to there is recorded
            row["outcome"] = "cut"
    finally:
        env.close()  # the trace flushed, the demand trace's file closed
    row["wall"] = time.perf_counter() - started
    end = float(env.now)
    row["end"] = end
    row["steps"] = min(counted[0], spec.step_cap)  # the step past the cap raised before it ran
    row["invariants_checked"] = None if monitor is None else monitor.checked
    # the run's identity in one field where the run computes it: the semantic digest a trace recorder enables
    row["digest"] = env.fingerprint().digest
    row["events_emitted"] = env._seq  # the bus's sequence counter: every event emitted, domain and observer
    demand_file = directory / TRACE_FILE
    row["bytes"] = {
        "events_trace": trace.stat().st_size if spec.trace else None,
        "demand_trace": demand_file.stat().st_size if demand_file.exists() else None,
    }
    run_wall = row["wall"]
    row["steps_per_second"] = row["steps"] / run_wall if run_wall > 0 else 0.0
    row["simulated_per_wall"] = end / run_wall if run_wall > 0 else 0.0
    row["deadlocks_resolved"] = deadlocks.resolved
    row["deadlocks_unresolved"] = deadlocks.unresolved
    row["demand_trace"] = plant.demand_trace.sha256
    kpis: dict[str, float] = dict(collectors.plant.scalars())
    for group in (collectors.fleets, collectors.traffic):
        for collector in group.values():
            kpis |= collector.scalars()
    row["kpis"] = kpis
    if row["outcome"] == "completed":
        row["standstill"] = standstill(kpis)
        if any(row["standstill"].values()):
            row["outcome"] = "stood_still"
    orders = plant.orders()
    row["orders_issued"] = len(orders)
    row["orders_completed"] = sum(order.completed for order in orders)
    row["pallets_created"] = counts.pallets
    row["pallets_created_in_window"] = counts.pallets_in_window
    row["missions_concluded"] = counts.missions
    row["missions_by_type"] = {kind: kpis.get(f"coordinator/{kind}_missions", 0.0) for kind in "abc"}
    row["final"] = _final(plant, kpis)
    row["staging"] = staging.summary(end)
    window = max(0.0, end - start)
    row["window"] = window
    row["line_wait"], row["line_wait_share"] = line_waits(plant, kpis, window)


def run_one(spec: LoadSpec) -> dict[str, Any]:
    """Run `spec` in this process within its wall-clock limit: its record (see the module's docstring)."""
    row: dict[str, Any] = asdict(spec)
    row["horizon"] = T_1 if spec.horizon is None else spec.horizon  # the plant's, once built
    row["machine"] = machine()
    row["load_before"] = list(os.getloadavg())
    row["started_at"] = time.time()
    row["max_rss_before_build_bytes"] = _max_rss()
    directory = Path(tempfile.mkdtemp(prefix="plant-load-"))
    profiler = cProfile.Profile() if spec.profile else None
    previous = signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, spec.limit)
    started = time.perf_counter()
    try:
        if profiler is not None:
            profiler.enable()
        try:
            _plant_run(spec, directory, row)
        finally:
            if profiler is not None:
                profiler.disable()
    except _Cut:
        row["outcome"] = "cut"
    except Exception as exc:
        row["outcome"] = "raised"
        row["raised"] = "".join(traceback.format_exception(exc)).strip()[-4000:]
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    row.setdefault("wall", time.perf_counter() - started)
    row["max_rss_bytes"] = _max_rss()
    row["load_after"] = list(os.getloadavg())
    row["ended_at"] = time.time()
    try:
        if profiler is not None:
            row["profiled"] = profile_of(pstats.Stats(profiler))
        if spec.keep is not None:
            keep = Path(spec.keep)
            keep.mkdir(parents=True, exist_ok=True)
            kept: dict[str, str] = {}
            name = f"sr04-{spec.seed}-{spec.traffic}-{spec.policy}-{spec.area_assignment}"
            trace = directory / f"sr04-{spec.seed}.simtrace"
            if trace.exists():
                kept["events_trace"] = str(shutil.copy2(trace, keep / f"{name}.simtrace"))
            if profiler is not None:
                profiler.dump_stats(keep / f"{name}.prof")
                kept["profile"] = str(keep / f"{name}.prof")
            if kept:
                row["kept"] = kept
    finally:
        shutil.rmtree(directory, ignore_errors=True)
    return row


# ---------------------------------------------------------------------------------------------------------------------
# The report

TO_HORIZON = ("completed", "stood_still")


def _mode(row: Mapping[str, Any]) -> str:
    return (
        f"{row['traffic']}, {row['policy']}, {row.get('area_assignment', 'AssignAtRelease')}, "
        f"{'trace' if row['trace'] else 'no trace'}"
        f"{', profiled' if row['profile'] else ''}, invariants {'on' if row['invariants'] else 'off'}"
    )


def _load(values: Sequence[float] | None) -> str:
    return "-" if not values else " ".join(f"{value:.2f}" for value in values)


def _kpi(kpis: Mapping[str, float], name: str, form: str = ".1f") -> str:
    return "-" if name not in kpis else format(kpis[name], form)


def _sum_suffix(kpis: Mapping[str, float], suffix: str) -> float:
    """The sum over fleets of the KPIs named ``*<suffix>``, 0 when none."""
    return math.fsum(value for name, value in kpis.items() if name.endswith(suffix))


def _print_row(row: Mapping[str, Any]) -> None:
    print(f"seed {row['seed']} ({_mode(row)}): {row['outcome']} at {row.get('end', 0.0):.3f}")
    during = row.get("load_during") or {}
    mean, most = during.get("mean"), during.get("max")
    sampled = (
        f"{during['samples']} samples, mean {mean:.2f}, most {most:.2f}"
        if mean is not None and most is not None
        else "not sampled"
    )
    print(
        f"  load averages before {_load(row.get('load_before'))}, after {_load(row.get('load_after'))}; 1-minute "
        f"load during the run: {sampled}"
    )
    failure = row.get("failure")
    if failure:
        print(
            f"  FAILURE {failure['kind']}{' ' + failure['shape'] if failure.get('shape') else ''} at "
            f"{failure['time']:.3f}: vehicles {failure['vehicles']}; {failure['diagnosis']}"
        )
    if row["outcome"] == "stood_still":
        rules = [name for name, value in row["standstill"].items() if value]
        print(f"  STOOD STILL by {', '.join(rules)}")
    if row["outcome"] == "raised":
        print(f"  RAISED {row['raised'].splitlines()[-1]}")
    if "bytes" not in row:  # cut before the run started, or raised: no measurement
        return
    sizes = row["bytes"]
    events_trace = "-" if sizes["events_trace"] is None else f"{sizes['events_trace']:,}"
    print(
        f"  wall {row['wall']:.1f} s (build {row['build_wall']:.1f} s); steps {row['steps']:,}, events emitted "
        f"{row['events_emitted']:,}; {row['steps_per_second']:,.0f} steps/s; simulated/wall "
        f"{row['simulated_per_wall']:,.0f}; peak memory {row['max_rss_bytes'] / 2**20:.0f} MiB (before the build "
        f"{row['max_rss_before_build_bytes'] / 2**20:.0f} MiB); bytes: events trace {events_trace}, demand trace "
        f"{sizes['demand_trace']:,}"
    )
    kpis = row["kpis"]
    missions = row["missions_by_type"]
    print(
        f"  pallets created {row['pallets_created']:,} ({row['pallets_created_in_window']:,} in the window); missions "
        f"concluded {row['missions_concluded']:,}, in the window A {missions['a']:.0f}, B {missions['b']:.0f}, C "
        f"{missions['c']:.0f}"
    )
    final = row["final"]
    print(
        f"  orders issued {row['orders_issued']}, completed {row['orders_completed']} (window: due "
        f"{kpis.get('coordinator/orders_due', 0.0):.0f}, completed "
        f"{kpis.get('coordinator/orders_due_completed', 0.0):.0f}); final state: backlog past deadline "
        f"{final['backlog_past_deadline']:.0f}, not past "
        f"{final['backlog_not_past_deadline']:.0f}; trucks in the yard {final['trucks_in_yard']:.0f}, at docks "
        f"{final['trucks_at_docks']:.0f}; ready pallets waiting {final['ready_pallets_waiting']}; rack "
        f"{final['rack_occupied']} of {final['rack_slots']} ({final['rack_occupancy']:.3f}); staging "
        f"{final['staging_pallets']}"
    )
    times = " / ".join(_kpi(kpis, f"coordinator/{kind}_mission_time_mean") for kind in "abc")
    print(
        f"  mission time A / B / C {times} s (PlantKPIs); lateness mean {_kpi(kpis, 'coordinator/lateness_mean')} s, "
        f"late share {_kpi(kpis, 'coordinator/late_share', '.3f')}; yard wait mean "
        f"{_kpi(kpis, 'coordinator/yard_wait_mean')} s; rack occupancy mean "
        f"{_kpi(kpis, 'coordinator/rack_occupancy_mean')}"
    )
    print(
        f"  traffic waits {_sum_suffix(kpis, '/waits'):.0f}, stuck waits {_sum_suffix(kpis, '/stuck_waits'):.0f}, "
        f"give-ups {_sum_suffix(kpis, '/give_ups'):.0f} (summed over fleets); deadlocks resolved "
        f"{row['deadlocks_resolved']}, unresolved {row['deadlocks_unresolved']} (each once); traffic_wait_open_max "
        f"{kpis.get('coordinator/traffic_wait_open_max', 0.0):.1f} s, time_since_last_mission "
        f"{kpis.get('coordinator/time_since_last_mission', 0.0):.1f} s"
    )
    waits = ", ".join(
        f"{line} {total:.1f} s ({row['line_wait_share'][line]:.4f})" for line, total in row["line_wait"].items()
    )
    print(f"  lines' wait for a pick-up: {waits}")
    staging = row.get("staging")
    if staging is not None:
        print(
            f"  staging: orders staged {staging['orders_staged']}, after their appointment "
            f"{staging['staged_after_appointment']} (at most {staging['staged_after_appointment_max']:.1f} s after), "
            f"past their appointment and not staged {staging['past_appointment_not_staged']}; rack occupancy max "
            f"{_kpi(kpis, 'coordinator/rack_occupancy_max', '.0f')}"
        )


def _print_profile(row: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> None:
    profile = row["profiled"]
    total = profile["total"]
    plain = [
        other
        for other in rows
        if not other["profile"]
        and other["seed"] == row["seed"]
        and all(other[key] == row[key] for key in ("traffic", "policy", "trace"))
        and other.get("area_assignment") == row.get("area_assignment")
        and other.get("wall")
    ]
    ratio = row["wall"] / plain[-1]["wall"] if plain else 0.0
    against = (
        f"wall {row['wall']:.1f} s against {plain[-1]['wall']:.1f} s unprofiled (x{ratio:.2f})"
        if plain
        else f"wall {row['wall']:.1f} s (no unprofiled run of this seed and mode in these rows)"
    )
    print(f"profile of seed {row['seed']}: {total:.3f} s profiled, {against}")
    print(
        "  own time by part (cProfile's tottime summed by the file of each function, a builtin's given to its callers; "
        "a partition): "
        + ", ".join(
            f"{label} {100 * value / total:.1f} %"
            for label, value in sorted(profile["own"].items(), key=lambda item: -item[1])
        )
    )
    print(
        "  cumulative time of entry points (overlapping): "
        + ", ".join(
            f"{label} {100 * value / total:.1f} %"
            for label, value in sorted(profile["cumulative"].items(), key=lambda item: -item[1])
        )
    )
    print("  functions of most own time:")
    for entry in profile["top"]:
        print(
            f"    {entry['function']}: own {100 * entry['own'] / total:.1f} %, cumulative "
            f"{100 * entry['cumulative'] / total:.1f} %, {entry['calls']:,} calls"
        )


def summarize(rows: Sequence[Mapping[str, Any]]) -> int:
    """Print `rows` and each profile; return the exit status (1 when a run ended ``invalid_decision`` or ``stalled``
    or raised)."""
    status = 0
    for row in rows:
        _print_row(row)
        if row["outcome"] in (*DEFECTS, "raised") or (row.get("failure") or {}).get("kind") in DEFECTS:
            print(f"  DEFECT seed {row['seed']}: {row['outcome']}")
            status = 1
    for row in rows:
        if row.get("profiled"):
            _print_profile(row, rows)
    return status


# ---------------------------------------------------------------------------------------------------------------------
# The command line


def main(argv: list[str] | None = None) -> int:
    """Run the runs asked for, or print the report of ``--summary``; see the module's docstring."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--seeds", nargs="+", type=int, help=f"the seeds, one run each (for example {' '.join(map(str, SEEDS))})"
    )
    parser.add_argument("--horizon", type=_positive, help="run to H with warm-up 0 and observation H (default t_1)")
    parser.add_argument(
        "--traffic",
        choices=("wait-only", "standard"),
        default="wait-only",
        help="the traffic policy: WaitOnly (default) or StandardTrafficPolicy",
    )
    parser.add_argument(
        "--policy",
        choices=("named", "no-aisle-reservation"),
        default="named",
        help="the missions A and B policy: the named one (default), or it without its reservation of a rack aisle",
    )
    parser.add_argument(
        "--area-assignment",
        type=area_assignment_text,
        default="AssignAtRetrievalStart",
        help="the area assignment policy (default the reference set's): a name, or AssignAtRetrievalStart:F for "
        "its margin_factor F",
    )
    parser.add_argument(
        "--invariants", choices=("on", "off"), default="off", help="PlantInvariants after every event (default off)"
    )
    parser.add_argument("--trace", action="store_true", help="record a full events trace")
    parser.add_argument("--profile", action="store_true", help="run under cProfile")
    parser.add_argument("--keep", type=Path, help="keep the events trace and the profile of each run here")
    parser.add_argument("--jobs", type=_jobs, default=1, help=f"1 to {MAX_JOBS} processes (default 1)")
    parser.add_argument("--limit", type=_positive, default=LIMIT, help=f"wall-clock seconds per run ({LIMIT:g})")
    parser.add_argument("--steps", type=int, default=STEPS, help=f"SimPy steps per run ({STEPS:,})")
    parser.add_argument("--log-level", default="ERROR", help="the environments' log level (default ERROR)")
    parser.add_argument("--out", type=Path, help="APPEND one JSON line per run to this file (it is never truncated)")
    parser.add_argument("--summary", nargs="+", type=Path, help="print the report of these JSON-lines files")
    args = parser.parse_args(argv)
    if args.summary:
        rows = [json.loads(line) for path in args.summary for line in path.read_text().splitlines() if line.strip()]
        return summarize(rows)
    if not args.seeds:
        parser.error("nothing to run: give --seeds")
    commit = _commit()
    specs = [
        LoadSpec(
            seed,
            horizon=args.horizon,
            traffic=args.traffic,
            policy=args.policy,
            area_assignment=args.area_assignment,
            invariants=args.invariants == "on",
            trace=args.trace,
            profile=args.profile,
            keep=None if args.keep is None else str(args.keep),
            limit=args.limit,
            step_cap=args.steps,
            log_level=args.log_level,
            commit=commit,
        )
        for seed in args.seeds
    ]
    started = time.perf_counter()
    rows: list[dict[str, Any]] = []
    out = None if args.out is None else args.out.open("a")
    context = multiprocessing.get_context("spawn")
    pool = ProcessPoolExecutor(max_workers=args.jobs, mp_context=context, max_tasks_per_child=1)
    samples: list[tuple[float, float]] = []  # (time, 1-minute load average)
    stop = threading.Event()

    def sample() -> None:
        while not stop.is_set():
            samples.append((time.time(), os.getloadavg()[0]))
            stop.wait(SAMPLE)

    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()
    try:
        results: Iterable[dict[str, Any]] = pool.map(run_one, specs)
        for row in results:
            within = [load for at, load in samples if row["started_at"] <= at <= row["ended_at"]]
            row["load_during"] = {
                "samples": len(within),
                "every": SAMPLE,
                "mean": math.fsum(within) / len(within) if within else None,
                "max": max(within, default=None),
            }
            rows.append(row)
            if out is not None:
                out.write(json.dumps(row, sort_keys=True) + "\n")
                out.flush()
            print(
                f"seed {row['seed']}: {row['outcome']} at {row.get('end', 0.0):.3f}, orders "
                f"{row.get('orders_completed', '-')}, wall {row['wall']:.1f} s, load {_load(row.get('load_before'))}"
                f" -> {_load(row.get('load_after'))}",
                flush=True,
            )
    finally:  # on an error too: cancel the runs not started, wait for those under way (each bounded by its limit)
        pool.shutdown(wait=True, cancel_futures=True)
        stop.set()
        sampler.join()
        if out is not None:
            out.close()
    status = summarize(rows)
    print(
        f"{len(rows)} runs, jobs {args.jobs} (a fresh process per run), {time.perf_counter() - started:.0f} s; "
        f"commit {commit}; exit status {status}"
    )
    return status


if __name__ == "__main__":
    sys.exit(main())
