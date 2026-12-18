"""How often the reference plants deadlock or stand still with the named policies, by family of runs.

The script runs one of the plant's reference configurations many times, on different seeds or demands, under
``WaitOnly`` or ``StandardTrafficPolicy``, and writes one JSON line per run; ``--summary`` prints the rates. It is how
the deadlock rates of the plant's known limits are reproduced.

Run from the repository root, one batch at a time:
  uv run --all-extras python benchmarks/plant_deadlock_survey.py --seeds 20261129 9960200:9960400 --out const.jsonl
  uv run --all-extras python benchmarks/plant_deadlock_survey.py --random 9960400:9960600 --out random.jsonl
  uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr01-fixed --out sr01-fixed.jsonl
  uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr04-battery --traffic standard --out b.jsonl
  uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr01-fixed --policy no-aisle-reservation \
      --out f.jsonl
  uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr01-fixed --point-vehicles --out p.jsonl
  uv run --all-extras python benchmarks/plant_deadlock_survey.py --summary const.jsonl random.jsonl

What runs. Three options choose the runs:

- ``--seeds`` (seeds or half-open ranges ``a:b``) runs family ``sr03a-d``: the transverse plant, ``sr03a_config()``,
  for one hour with an order every 300 s by ``builtin_demand(composer=FixedComposer())`` (eleven orders, 300 to
  3300 s), ``run.seed`` the run's seed.
- ``--random`` runs family ``sr03a-drawn`` on the seeds given: the same plant with an exponential interarrival of mean
  300 s and ``DrawnDemand`` (``tests/intralogistics/plant/support.py``). Its draws are not guaranteed to be equal
  across platforms, and each line names the interpreter.
- ``--family NAME`` runs a family of :data:`FAMILIES` with its own runs; ``--first N`` keeps its first N runs. A
  family is a reference configuration with some fields changed and a rule for the demand: orders at a fixed spacing
  (``-fixed``), drawn before the run (``-random``, ``sr04``), on a list of seeds (``-seed``) or drawn by
  ``DrawnDemand`` during the run (``-drawn``, ``sr04-shared``, ``sr04-battery``). ``swap`` is the two-vehicle case of
  ``tests/intralogistics/plant/test_swap.py``, ``swap(traffic, delay)`` for the delays 0, 1 and 2 s, run as that test
  builds it (its controller, no orders); ``--policy`` does not apply to it.

Every run uses the named policies (``named_controller(config)``, the reference set, ``ThresholdThenFull`` where the
battery is active) with the area assignment policy of ``--area-assignment``: the reference set's
``AssignAtRetrievalStart`` by default, ``AssignAtRetrievalStart:F`` for that ``margin_factor``, or
``AssignAtRelease``. ``PlantInvariants`` run after every event (``--invariants off`` leaves them out; the families of
the load plant, ``sr04_config()``, run without them by default, since their runs are long). The traffic policy is
``WaitOnly`` or, with ``--traffic standard``, ``StandardTrafficPolicy``. ``--policy no-aisle-reservation`` replaces the
missions A and B slot by ``AsFirstWorded`` of ``tests/intralogistics/plant/named.py``: the named policy without its
reservation of a rack aisle for the oldest request that was passed over, to measure what that reservation costs.

The reference configurations carry vehicles with a body (length, width and gap) and a passing speed. With
``--point-vehicles`` every run applies ``POINT_VEHICLES`` of ``tests/intralogistics/plant/support.py`` to its
configuration: vehicles of no length, gap or width that pass at no cost.
The line of a run records it (``point_vehicles``), and the summary keeps the runs with and without apart. The option
is refused with ``--family swap``, which builds its own vehicles.

Processes. Each run is one fresh worker process (a ``ProcessPoolExecutor`` with the ``spawn`` start method and
``max_tasks_per_child=1``), at most ``--jobs`` (4) at once, with a wall-clock limit per run (``--limit``, by default
the family's) by ``SIGALRM``, so the script runs on POSIX only; ``--in-process`` runs them one after another in this
process instead, for a quick look, and restores the caller's own ``ITIMER_REAL`` after each run. A run cut by its
limit is counted apart as ``cut``, and one past its family's step cap (400,000 for the one-hour families, 8,000,000
for ``sr04``) as ``step_cap``; neither is a run to the horizon.

What each run records, one JSON line in ``--out`` (and a line on standard output); ``--out`` appends:

- the family, part, label, seed, traffic, policy, area assignment, invariants and ``point_vehicles``;
- the outcome: ``completed``; ``stood_still``; a ``RunFailure`` kind; ``cut``; ``step_cap``; ``raised``. A run stood
  still when a stuck wait was reported and a traffic wait is open at the end (``stuck_and_open``), or when a traffic
  wait has been open, or no mission concluded, for at least the last 600 s (``open_or_idle``). The second rule does
  not ask whether work was pending, so a lull of the demand is labelled ``stood_still`` too; the two rules are also
  recorded apart;
- for a ``RunFailure`` its instant, vehicles, the node of each, held and requested resources, message and, for a
  deadlock, its shape (``test_policy_legality.shape_of``: ``residual``, two nodes each held by two vehicles that ask
  for the other; ``swap``; ``aisle_crossing``; ``lane``; ``other``);
- the orders issued and completed by the end of the run, and every KPI of ``Plant.attach_kpis`` (``PlantKPIs``,
  ``FleetKPIs``, ``TrafficKPIs``: among them ``fleet-<key>/stuck_waits``, ``coordinator/traffic_wait_open_max``,
  ``coordinator/time_since_last_mission``, ``coordinator/orders_due_completed``,
  ``coordinator/<a|b|c>_mission_time_mean``, ``fleet-<key>/waits``, ``give_ups``), over the window up to a failure
  after one;
- ``deadlocks_resolved`` and ``deadlocks_unresolved``, each ``traffic.deadlock`` in the window counted once
  (``TrafficKPIs`` counts one in every fleet with a vehicle in it, so its per-fleet counts are not summed);
- the commit (``git rev-parse HEAD`` at the start of the batch, ``+dirty`` when the tree has changes), the interpreter
  and the demand trace's ``sha256``;
- with ``--trace LABEL|SEED ... --trace-dir DIR``, the path of the full trace recorded for those runs
  (``<family>_<label>_<traffic>_<policy>_<area assignment>.simtrace``; not for ``swap``);
- the time the production lines wait for a pick-up, read from ``PlantKPIs``: for each line's stand, the share of the
  window in which a finished pallet stood on it waiting for its pick-up
  (``coordinator/<line id>:pickup_wait_share``), and that share times the window.

``--summary FILE ...`` reads such lines and prints, per family, part, traffic, policy, area assignment and vehicles (a
line without an area assignment ran ``AssignAtRelease``): the commit; the runs, the runs to the horizon, cut, past
the step cap and raised; the failures by kind and shape with their seeds and the rate; the runs that stood still with
their KPIs; the means over the runs to the horizon of the orders completed, mission times (the mean of the per-run
means, over the runs that have the KPI), traffic waits, stuck waits and give-ups (summed over fleets, over the runs
that have them; ``-`` for none), deadlocks resolved and the lines' wait for a pick-up; the traces; and the wall times.
Rows repeated with the same family, part, label, seed, traffic, policy, area assignment and vehicles are flagged
``REPEATED``.

The exit status is 1 when a run ended ``invalid_decision`` or ``stalled`` (a defect of a policy or of the library) or
raised, 0 otherwise. A deadlock or a standstill does not change it: read those from the summary.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing
import os
import platform
import random
import signal
import statistics
import subprocess
import sys
import time
import traceback
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulatte.failures import RunFailure  # noqa: E402
from simulatte.intralogistics.events import TrafficDeadlock  # noqa: E402
from simulatte.intralogistics.plant import (  # noqa: E402
    FixedComposer,
    Plant,
    build_plant,
    builtin_demand,
    plant_environment,
    sr01_config,
    sr03a_config,
    sr04_config,
)
from simulatte.intralogistics.plant.config import Dist, PlantConfig  # noqa: E402
from simulatte.intralogistics.plant.demand import Order  # noqa: E402
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly  # noqa: E402
from simulatte.trace import TraceRecorder  # noqa: E402
from tests.intralogistics.lane_worlds import StepLimit  # noqa: E402
from tests.intralogistics.plant.named import (  # noqa: E402
    AsFirstWorded,
    area_assignment,
    area_assignment_text,
    named_controller,
)
from tests.intralogistics.plant.support import (  # noqa: E402
    POINT_VEHICLES,
    SR03A_ROWS,
    DrawnDemand,
    PlantInvariants,
    checked_run,
    fixed_demand,
    orders_of,
)
from tests.intralogistics.plant.test_policy_legality import LIMIT, shape_of  # noqa: E402

MAX_JOBS = 4
"""At most four worker processes, so that a batch leaves the machine usable."""

NO_CAP = 10**12
"""The step bound of a family with no step cap of its own: the wall-clock limit bounds the run."""

COMPOSITION = (("S1", 4), ("S2", 2))
"""The composition of an order of the small reference plant, the rows' unless drawn."""


# ---------------------------------------------------------------------------------------------------------------------
# The families


@dataclass(frozen=True)
class RunSpec:
    """One run, as sent to a worker: the family, a label and the environment's seed; the parameter that varies within
    the family (a spacing, the probe's index, a delay); the traffic policy, the missions A and B policy, the area
    assignment policy, whether ``PlantInvariants`` run, and the wall-clock limit."""

    family: str
    label: str
    seed: int
    param: float = 0.0
    traffic: str = "wait-only"
    policy: str = "named"
    area_assignment: str = "AssignAtRetrievalStart"
    invariants: bool = True
    limit: float = 900.0
    part: str | None = None
    log_level: str = "ERROR"
    commit: str | None = None
    trace_dir: str | None = None
    point_vehicles: bool = False


@dataclass(frozen=True)
class Family:
    """A family of runs: its configuration and demand for a run (`build`), its runs as ``(label, seed,
    param)``, its horizon, step cap, wall-clock limit and whether ``PlantInvariants`` run by default."""

    name: str
    build: Callable[[RunSpec], tuple[PlantConfig, Any]]
    runs: tuple[tuple[str, int, float], ...]
    horizon: float
    steps: int = NO_CAP
    limit: float = 900.0
    invariants: bool = True


def _each(n: int) -> dict[str, int]:
    return {f"fleets.N_{role}": n for role in "ABC"}


def _parking(n: int, roles: str = "ABC") -> dict[str, int]:
    return {f"network.parking_capacity.{role}": n for role in roles}


LEAD_NEAR = {"demand.order_lead_time": Dist.uniform(7200, 14400)}
"""A short lead time, 2 to 4 hours, so that orders come due within a run of a day or two."""


def spacing_rows(s: float, count: int) -> tuple[tuple[float, Any], ...]:
    """`count` rows every `s` seconds from `s` (as ``SR01_ROWS`` and ``SR03A_ROWS`` are), each of
    :data:`COMPOSITION`; rows at or after the horizon are never issued."""
    return tuple((s * n, COMPOSITION) for n in range(1, count + 1))


def probe_rows(i: int, mean: float) -> tuple[tuple[float, Any], ...]:
    """Rows drawn before the run from the index `i`: ``random.Random(i)``, ``t = 0``; for each row ``t = float(int(t +
    expovariate(1 / mean)) + 1)``, stop when ``t >= 3600``; then ``first = randint(0, 6)``, the composition ``(("S1",
    first), ("S2", 6 - first))`` with a zero left out. The order of the draws decides the stream."""
    rng = random.Random(i)
    t = 0.0
    rows = []
    while True:
        t = float(int(t + rng.expovariate(1 / mean)) + 1)
        if t >= 3600:
            return tuple(rows)
        first = rng.randint(0, 6)
        rows.append((t, tuple(pair for pair in (("S1", first), ("S2", 6 - first)) if pair[1] > 0)))


def sr04_rows(seed: int) -> list[Order]:
    """The load plant's rows, drawn before the run: ``random.Random(seed)``, ``t += expovariate(1 / 3600)``
    while ``t < 3196800``, each row's appointment ``t + uniform(172800, 345600)`` drawn after its ``t``, composition
    ``(("S1", 22), ("S2", 11))``, deviation 0, deadline the appointment + 7200; built as ``Order`` objects (their lead
    time is drawn, which ``orders_of`` refuses)."""
    rng = random.Random(seed)
    t = 0.0
    orders = []
    while True:
        t += rng.expovariate(1 / 3600)
        if t >= 3196800:
            return orders
        appointment = t + rng.uniform(172800, 345600)
        orders.append(
            Order(
                sequence=len(orders) + 1,
                issue=t,
                composition=(("S1", 22), ("S2", 11)),
                appointment=appointment,
                deviation=0.0,
                deadline=appointment + 7200,
            )
        )


def _rows(base: Callable[[], PlantConfig], overrides: Mapping[str, Any], rows: Callable[[RunSpec], Any]) -> Any:
    def build(spec: RunSpec) -> tuple[PlantConfig, Any]:
        config = base().with_overrides({**overrides, "run.seed": spec.seed})
        return config, fixed_demand(orders_of(config, *rows(spec)))

    return build


def _drawn(base: Callable[[], PlantConfig], overrides: Mapping[str, Any], horizon: float) -> Any:
    def build(spec: RunSpec) -> tuple[PlantConfig, Any]:
        values = {**overrides, "run.seed": spec.seed, "run.warm_up": 0, "run.observation_duration": horizon}
        return base().with_overrides(values), DrawnDemand()

    return build


def _survey(spec: RunSpec) -> tuple[PlantConfig, Any]:
    config = sr03a_config().with_overrides(
        {"demand.order_interarrival_time": Dist.constant(300), "run.seed": spec.seed}
    )
    return config, builtin_demand(composer=FixedComposer())


def _sr04(spec: RunSpec) -> tuple[PlantConfig, Any]:
    config = sr04_config().with_overrides({"run.seed": spec.seed, "run.warm_up": 0, "run.observation_duration": 432000})
    return config, fixed_demand(sr04_rows(spec.seed))


def _spacings(first: int, last: int) -> tuple[tuple[str, int, float], ...]:
    return tuple((f"s={s}", 20261129, float(s)) for s in range(first, last + 1, 10))


def _probes() -> tuple[tuple[str, int, float], ...]:
    return tuple((f"i={i}", 20261129, float(i)) for i in range(50))


def _seeds(first: int, count: int) -> tuple[tuple[str, int, float], ...]:
    return tuple((f"seed={seed}", seed, 0.0) for seed in range(first, first + count))


NB2 = {"fleets.N_B": 2, "network.parking_capacity.B": 2}
SHARED = {"fleets.management_AB": "shared"}
ONE_HOUR = 400_000
"""The step cap of the one-hour families."""


def _sr01_spacing(spec: RunSpec) -> Any:
    return spacing_rows(spec.param, int(3600 // spec.param) + 1)


FAMILIES: dict[str, Family] = {
    family.name: family
    for family in (
        # the transverse plant with an order every 300 s; its seeds come from --seeds
        Family("sr03a-d", _survey, (), 3600.0),
        # one-hour runs of the small and the transverse plant with orders at a fixed spacing or drawn before the run,
        # and the load plant for five days: the families that show deadlocks on a backbone and at a rack aisle
        Family("sr01-fixed", _rows(sr01_config, {}, _sr01_spacing), _spacings(300, 790), 3600.0, ONE_HOUR),
        Family("sr01_nb2-fixed", _rows(sr01_config, NB2, _sr01_spacing), _spacings(300, 790), 3600.0, ONE_HOUR),
        Family(
            "sr01_nb2-random",
            _rows(sr01_config, NB2, lambda spec: probe_rows(int(spec.param), 600)),
            _probes(),
            3600.0,
            ONE_HOUR,
        ),
        Family("sr01_shared-fixed", _rows(sr01_config, SHARED, _sr01_spacing), _spacings(300, 790), 3600.0, ONE_HOUR),
        Family(
            "sr01_shared-random",
            _rows(sr01_config, SHARED, lambda spec: probe_rows(int(spec.param), 600)),
            _probes(),
            3600.0,
            ONE_HOUR,
        ),
        Family(
            "sr03a-fixed",
            _rows(sr03a_config, {}, lambda spec: spacing_rows(spec.param, 10)),
            _spacings(150, 640),
            3600.0,
            ONE_HOUR,
        ),
        Family("sr03a-seed", _rows(sr03a_config, {}, lambda spec: SR03A_ROWS), _seeds(9960200, 50), 3600.0, ONE_HOUR),
        Family(
            "sr03a-random",
            _rows(sr03a_config, {}, lambda spec: probe_rows(int(spec.param), 300)),
            _probes(),
            3600.0,
            ONE_HOUR,
        ),
        Family("sr04", _sr04, _seeds(20261129, 50), 432000.0, 8_000_000, invariants=False),
        # demand drawn during the run on larger fleets, more lines, docks and cross aisles, shared fleets and a small
        # battery: the families that load the traffic policies
        Family(
            "sr03a-drawn",
            _drawn(sr03a_config, {"demand.order_interarrival_time": Dist.exponential(300)}, 3600.0),
            _seeds(7100, 50),
            3600.0,
        ),
        Family(
            "sr01x-drawn",
            _drawn(
                sr01_config,
                {
                    **_each(2),
                    "production.N_lines": 2,
                    **_parking(2),
                    "demand.order_interarrival_time": Dist.exponential(300),
                },
                7200.0,
            ),
            _seeds(7100, 50),
            7200.0,
        ),
        Family(
            "sr01y-drawn",
            _drawn(
                sr01_config,
                {
                    **_each(3),
                    "production.N_lines": 2,
                    **_parking(3),
                    "demand.order_interarrival_time": Dist.exponential(240),
                },
                7200.0,
            ),
            _seeds(7100, 50),
            7200.0,
            limit=200.0,
        ),
        Family(
            "sr01c-drawn",
            _drawn(
                sr01_config,
                {
                    "warehouse.N_x": 4,
                    "warehouse.N_y": 2,
                    "warehouse.n_cross_aisles": 1,
                    "fleets.N_A": 2,
                    "fleets.N_B": 2,
                    "production.N_lines": 2,
                    **_parking(2, "AB"),
                    "demand.order_interarrival_time": Dist.exponential(600),
                },
                7200.0,
            ),
            _seeds(7100, 50),
            7200.0,
        ),
        Family(
            "sr03ac-drawn",
            _drawn(
                sr03a_config,
                {
                    "warehouse.N_y": 3,
                    "warehouse.n_cross_aisles": 2,
                    "demand.order_interarrival_time": Dist.exponential(300),
                },
                7200.0,
            ),
            _seeds(7100, 50),
            7200.0,
        ),
        Family(
            "sr03ax-drawn",
            _drawn(
                sr03a_config,
                {**_each(3), **_parking(3), "demand.order_interarrival_time": Dist.exponential(200)},
                7200.0,
            ),
            _seeds(7100, 50),
            7200.0,
        ),
        Family(
            "sr03az-drawn",
            _drawn(
                sr03a_config,
                {
                    **_each(4),
                    "production.N_lines": 3,
                    **_parking(4),
                    "demand.order_interarrival_time": Dist.exponential(150),
                },
                7200.0,
            ),
            _seeds(7100, 50),
            7200.0,
            limit=200.0,
        ),
        Family(
            "sr04c-drawn",
            _drawn(sr04_config, {"warehouse.n_cross_aisles": 2, **LEAD_NEAR}, 172800.0),
            _seeds(7100, 30),
            172800.0,
            invariants=False,
        ),
        Family(
            "sr04y-drawn",
            _drawn(
                sr04_config,
                {**_each(3), **_parking(3), **LEAD_NEAR, "demand.order_interarrival_time": Dist.exponential(1200)},
                86400.0,
            ),
            _seeds(7100, 20),
            86400.0,
            limit=600.0,
            invariants=False,
        ),
        Family(
            "sr04-shared",
            _drawn(sr04_config, {**SHARED, **LEAD_NEAR}, 172800.0),
            _seeds(7100, 30),
            172800.0,
            invariants=False,
        ),
        Family(
            "sr04x-drawn",
            _drawn(
                sr04_config,
                {
                    **_each(4),
                    "production.N_lines": 3,
                    "docks.N_docks": 6,
                    **_parking(4),
                    **LEAD_NEAR,
                    "demand.order_interarrival_time": Dist.exponential(900),
                },
                172800.0,
            ),
            _seeds(7100, 30),
            172800.0,
            invariants=False,
        ),
        Family(
            "sr04-battery",
            _drawn(
                sr04_config,
                {
                    "energy.battery": "active",
                    "energy.E_max": 0.1,
                    "energy.consumption_by_meter": 0.0001,
                    "energy.charging_rate": 0.001,
                    "energy.initial_charge": 1,
                    **LEAD_NEAR,
                },
                172800.0,
            ),
            _seeds(7100, 30),
            172800.0,
            invariants=False,
        ),
        # two vehicles that exchange a charging station and a parking area, as test_swap.py builds it
        Family(
            "swap",
            lambda spec: (sr01_config(), None),
            tuple((f"delay={d}", 20261129, float(d)) for d in (0, 1, 2)),
            1200.0,
        ),
    )
}
"""The families by name, with ``sr03a-d``, whose seeds come from ``--seeds``."""


# ---------------------------------------------------------------------------------------------------------------------
# One run


class _Cut(BaseException):
    """The wall-clock limit of a run ran out; a ``BaseException``, so that no ``except Exception`` of the code it
    interrupts catches it."""


def _alarm(signum: int, frame: Any) -> None:
    raise _Cut


def line_waits(plant: Plant, kpis: Mapping[str, float], window: float) -> tuple[dict[str, float], dict[str, float]]:
    """The time the production lines wait for a pick-up, read from ``PlantKPIs``: by the id of each line's
    stand, the time a finished pallet stood on it waiting for its A pick-up within the observation window (the share
    times `window`) and the share ``coordinator/<line id>:pickup_wait_share``; both 0 for an empty window, where the
    KPI is absent."""
    shares = {
        line.stand.id: kpis.get(f"coordinator/{line.id}:pickup_wait_share", 0.0)
        for line in sorted(plant.lines, key=lambda line: line.stand.id)
    }
    return {stand: share * window for stand, share in shares.items()}, shares


class DeadlockCount:
    """The ``traffic.deadlock`` events of a run at or after `start` (the observation window), each counted once:
    ``resolved`` those with a victim, ``unresolved`` those with the action ``unresolved``. ``TrafficKPIs`` counts one
    event in every fleet that has a vehicle in it, so a sum of ``fleet-<key>/deadlocks_resolved`` over fleets counts a
    deadlock across two fleets twice; this count does not."""

    def __init__(self, start: float) -> None:
        self.start = start
        self.resolved = 0
        self.unresolved = 0

    def __call__(self, event: TrafficDeadlock) -> None:
        if float(event.t) < self.start:
            return
        if event.victim is not None:
            self.resolved += 1
        if event.action == "unresolved":
            self.unresolved += 1


def _swap_run(spec: RunSpec) -> dict[str, Any]:
    from tests.intralogistics.plant.test_swap import swap

    traffic = StandardTrafficPolicy() if spec.traffic == "standard" else WaitOnly()
    result = swap(traffic, spec.param)
    row: dict[str, Any] = {"end": float(result.end), "steps": None}
    row["kpis"] = {}  # test_swap.py attaches no collector
    row["deadlocks_resolved"] = sum(1 for d in result.deadlocks if d[2] is not None)
    row["deadlocks_unresolved"] = sum(1 for d in result.deadlocks if d[3] == "unresolved")
    row["detail"] = {
        "charges_started": result.charges_started,
        "parked": result.parked,
        "deadlocks": [list(d) for d in result.deadlocks],
    }
    if result.failure is not None:
        row["outcome"] = result.failure.kind
        row["failure"] = _failure(result.failure, {})
    else:
        row["outcome"] = "completed"
    return row


def _failure(failure: RunFailure, nodes: Mapping[str, str | None]) -> dict[str, Any]:
    diagnosis = failure.diagnosis
    found: dict[str, Any] = {
        "kind": failure.kind,
        "time": float(diagnosis.time),
        "vehicles": list(diagnosis.vehicles),
        "nodes": {agv: nodes.get(agv) for agv in diagnosis.vehicles},
        "held": {agv: list(resources) for agv, resources in diagnosis.held},
        "requested": {agv: list(resources) for agv, resources in diagnosis.requested},
        "message": failure.message,
        "diagnosis": repr(diagnosis),
    }
    if failure.kind == "deadlock":
        found["shape"] = shape_of(diagnosis)
    return found


def standstill(kpis: Mapping[str, float], limit: float = LIMIT) -> dict[str, bool]:
    """The survey's two rules of a standstill, apart: ``stuck_and_open``, a stuck wait reported and a wait open at the
    end; ``open_or_idle``, a wait open, or no mission concluded, for at least the last `limit` seconds. The idle rule
    does not ask whether work was pending, so it also marks a lull of the demand."""
    open_wait = kpis.get("coordinator/traffic_wait_open_max", 0.0)
    stuck = any(value > 0 for name, value in kpis.items() if name.endswith("/stuck_waits"))
    return {
        "stuck_and_open": stuck and open_wait > 0,
        "open_or_idle": open_wait >= limit or kpis.get("coordinator/time_since_last_mission", 0.0) >= limit,
    }


def configuration(spec: RunSpec, family: Family) -> tuple[PlantConfig, Any]:
    """The configuration and the demand of `spec`: the family's, with point vehicles when the run asks for them."""
    config, demand = family.build(spec)
    return (config.with_overrides(POINT_VEHICLES) if spec.point_vehicles else config), demand


def _plant_run(spec: RunSpec, family: Family) -> dict[str, Any]:
    config, demand = configuration(spec, family)
    slots: dict[str, Any] = {
        "traffic": "StandardTrafficPolicy" if spec.traffic == "standard" else "WaitOnly",
        "area_assignment": area_assignment(spec.area_assignment),
    }
    if spec.policy == "no-aisle-reservation":
        slots["missions_ab"] = AsFirstWorded()
    env = plant_environment(config, log_level=spec.log_level)
    plant = build_plant(env, config, controller=named_controller(config, **slots), demand=demand)
    collectors = plant.attach_kpis()
    if spec.invariants:
        PlantInvariants(plant)
    start = float(config.with_defaults().run.warm_up)
    deadlocks = DeadlockCount(start)
    env.bus.subscribe(deadlocks, (TrafficDeadlock,))
    row: dict[str, Any] = {}
    if spec.trace_dir is not None:
        name = f"{spec.family}_{spec.label}_{spec.traffic}_{spec.policy}_{spec.area_assignment}.simtrace"
        trace = Path(spec.trace_dir) / name
        TraceRecorder(env, trace)  # level "full"
        row["trace"] = str(trace)
    run = checked_run(plant, steps=family.steps)
    try:
        row["steps"] = run()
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
    finally:
        if spec.trace_dir is not None:
            env.close()
    end = float(env.now)
    row["end"] = end
    row["deadlocks_resolved"] = deadlocks.resolved
    row["deadlocks_unresolved"] = deadlocks.unresolved
    try:
        row["demand_trace"] = plant.demand_trace.sha256
    except Exception:  # a plant that recorded no demand trace
        row["demand_trace"] = None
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
    window = max(0.0, end - start)
    row["window"] = window
    row["line_wait"], row["line_wait_share"] = line_waits(plant, kpis, window)
    return row


def run_one(spec: RunSpec) -> dict[str, Any]:
    """Run `spec` in this process within its wall-clock limit: its record (see the module's docstring)."""
    family = FAMILIES[spec.family]
    row: dict[str, Any] = asdict(spec)
    if spec.family == "swap":
        row["policy"] = "test_swap"  # test_swap.py's controller, its rest and charging slots the registry's
        row["area_assignment"] = "test_swap"
        row["invariants"] = False  # test_swap.py's plant, without PlantInvariants
    row["horizon"] = family.horizon
    row["step_cap"] = None if family.steps == NO_CAP else family.steps
    row["interpreter"] = f"{platform.python_implementation()} {platform.python_version()} {sys.platform}"
    previous = signal.signal(signal.SIGALRM, _alarm)
    timer = signal.setitimer(signal.ITIMER_REAL, spec.limit)
    started = time.perf_counter()
    try:
        row |= _swap_run(spec) if spec.family == "swap" else _plant_run(spec, family)
    except _Cut:
        row["outcome"] = "cut"
    except Exception as exc:
        row["outcome"] = "raised"
        row["raised"] = "".join(traceback.format_exception(exc)).strip()[-4000:]
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if timer[0] > 0:  # the caller's timer, less the time this run took (at once if it ran out meanwhile)
            signal.setitimer(signal.ITIMER_REAL, max(timer[0] - (time.perf_counter() - started), 1e-6), timer[1])
    row["wall"] = time.perf_counter() - started
    return row


# ---------------------------------------------------------------------------------------------------------------------
# The summary


TO_HORIZON = ("completed", "stood_still")
DEFECTS = ("invalid_decision", "stalled")


def _mean(values: Sequence[float]) -> str:
    return f"{math.fsum(values) / len(values):.3f}" if values else "-"


def _sum_kpis(row: Mapping[str, Any], suffix: str) -> float | None:
    """The sum over fleets of the KPIs named ``*<suffix>``; None when the row has none (a run without collectors)."""
    values = [value for name, value in row.get("kpis", {}).items() if name.endswith(suffix)]
    return math.fsum(values) if values else None


def _means(rows: Iterable[Mapping[str, Any]], suffix: str) -> str:
    """The mean over `rows` of :func:`_sum_kpis`, over the rows that have the KPI; ``-`` when none has it."""
    return _mean([value for row in rows if (value := _sum_kpis(row, suffix)) is not None])


def _field(rows: Iterable[Mapping[str, Any]], name: str) -> str:
    return _mean([row[name] for row in rows if row.get(name) is not None])


def _seed_list(rows: Iterable[Mapping[str, Any]]) -> str:
    return " ".join(f"{row['label']}" for row in rows) or "-"


def _area_assignment(row: Mapping[str, Any]) -> str:
    """The area assignment policy of `row`; a line that names none ran ``AssignAtRelease``."""
    return str(row.get("area_assignment", "AssignAtRelease"))


def summarize(rows: Sequence[Mapping[str, Any]]) -> int:
    """Print the summary of `rows` per family, traffic, policy and area assignment, and return the exit status (1 when
    a run ended ``invalid_decision`` or ``stalled`` or raised)."""
    groups: dict[tuple[str, str, str, str, str, bool], list[Mapping[str, Any]]] = {}
    for row in rows:
        key = (
            row["family"],
            row.get("part") or "-",
            row["traffic"],
            row["policy"],
            _area_assignment(row),
            bool(row.get("point_vehicles")),
        )
        groups.setdefault(key, []).append(row)
    keys = Counter(
        (
            row["family"],
            row.get("part"),
            row["label"],
            row["seed"],
            row["traffic"],
            row["policy"],
            _area_assignment(row),
            *(("point vehicles",) if row.get("point_vehicles") else ()),
        )
        for row in rows
    )
    repeated = sorted((key for key, n in keys.items() if n > 1), key=str)
    for key in repeated:
        print(f"REPEATED {keys[key]} rows of {key} (--out appends: a file read twice, or a batch run twice)")
    status = 0
    for (name, part, traffic, policy, area, points), found in sorted(groups.items()):
        outcomes = Counter(row["outcome"] for row in found)
        horizon = [row for row in found if row["outcome"] in TO_HORIZON]
        failed = [row for row in found if "failure" in row]
        invariants = sorted({str(row["invariants"]) for row in found})
        interpreters = sorted({row["interpreter"] for row in found})
        commits = sorted({str(row.get("commit")) for row in found})
        print(
            f"family {name} (part {part}, traffic {traffic}, policy {policy}, area assignment {area}, "
            f"{'point vehicles, ' if points else ''}invariants {'/'.join(invariants)}; "
            f"commit {', '.join(commits)}):"
        )
        print(
            f"  runs {len(found)}, to the horizon {len(horizon)} (completed {outcomes['completed']}, stood still "
            f"{outcomes['stood_still']}), failed {len(failed)}, cut {outcomes['cut']}, step cap "
            f"{outcomes['step_cap']}, raised {outcomes['raised']}; interpreter {', '.join(interpreters)}"
        )
        kinds = Counter((row["failure"]["kind"], row["failure"].get("shape")) for row in failed)
        listed = ", ".join(f"{kind}{'/' + shape if shape else ''} {n}" for (kind, shape), n in sorted(kinds.items()))
        print(f"  failures by kind and shape: {listed or '-'}")
        residual = sum(1 for row in failed if row["failure"].get("shape") == "residual")
        print(
            f"  failure rate {len(failed)}/{len(found)} ({100 * len(failed) / len(found):.1f} %); residual deadlocks "
            f"{residual}, other {len(failed) - residual}"
        )
        for row in failed:
            failure = row["failure"]
            print(
                f"    {row['label']} (seed {row['seed']}) {failure['kind']} {failure.get('shape') or ''} at "
                f"{failure['time']:.3f}: vehicles {failure['vehicles']} on {failure['nodes']}; held "
                f"{failure['held']}; requested {failure['requested']}"
            )
        still = [row for row in found if row["outcome"] == "stood_still"]
        print(f"  stood still (limit {LIMIT:g} s): {len(still)}")
        for row in still:
            kpis = row["kpis"]
            print(
                f"    {row['label']}: rules {row['standstill']}, traffic_wait_open_max "
                f"{kpis.get('coordinator/traffic_wait_open_max', 0.0):.1f}, time_since_last_mission "
                f"{kpis.get('coordinator/time_since_last_mission', 0.0):.1f}, stuck waits "
                f"{_means([row], '/stuck_waits')}, orders completed {row.get('orders_completed')}"
            )
        cut = [row for row in found if row["outcome"] in ("cut", "step_cap", "raised")]
        print(f"  cut, past the step cap or raised: {_seed_list(cut)}")
        for row in found:
            if row["outcome"] == "raised":
                print(f"  RAISED {row['label']}: {row['raised'].splitlines()[-1]}")
            if row["outcome"] in DEFECTS or (row.get("failure") or {}).get("kind") in DEFECTS:
                print(f"  DEFECT {row['label']}: {row['outcome']} {row.get('failure', {}).get('diagnosis')}")
        if any(row["outcome"] in (*DEFECTS, "raised") for row in found):
            status = 1
        traced = [row["trace"] for row in found if row.get("trace")]
        if traced:
            print(f"  traces: {' '.join(traced)}")
        print(f"  means over the {len(horizon)} runs to the horizon (count KPIs 0 when absent):")
        with_orders = [row for row in horizon if "orders_completed" in row]
        print(
            f"    orders completed {_mean([row['orders_completed'] for row in with_orders])} (of "
            f"{_mean([row['orders_issued'] for row in with_orders])} issued; coordinator/orders_due_completed "
            f"{_mean([row['kpis'].get('coordinator/orders_due_completed', 0.0) for row in with_orders])})"
        )
        times = " / ".join(
            _mean(
                [
                    row["kpis"][f"coordinator/{kind}_mission_time_mean"]
                    for row in horizon
                    if f"coordinator/{kind}_mission_time_mean" in row["kpis"]
                ]
            )
            for kind in "abc"
        )
        print(f"    mission time A / B / C (s, the mean of per-run means over the runs that have it) {times}")
        print(
            f"    traffic waits {_means(horizon, '/waits')}, stuck waits {_means(horizon, '/stuck_waits')}, give-ups "
            f"{_means(horizon, '/give_ups')} (summed over fleets); deadlocks resolved "
            f"{_field(horizon, 'deadlocks_resolved')} (each traffic.deadlock once)"
        )
        waits = [math.fsum(row["line_wait"].values()) for row in horizon if row.get("line_wait")]
        shares = [
            math.fsum(row["line_wait_share"].values()) / len(row["line_wait_share"])
            for row in horizon
            if row.get("line_wait_share")
        ]
        print(
            f"    lines' wait for a pick-up: {_mean(waits)} s summed over the lines, a share {_mean(shares)} of the "
            "window per line"
        )
        walls = sorted(row["wall"] for row in found)
        print(f"  wall seconds per run: median {statistics.median(walls):.1f}, most {walls[-1]:.1f}")
    return status


# ---------------------------------------------------------------------------------------------------------------------
# The command line


def _range(text: str) -> list[int]:
    """A seed, or a half-open range ``a:b``."""
    if ":" in text:
        first, _, stop = text.partition(":")
        return list(range(int(first), int(stop)))
    return [int(text)]


def _jobs(text: str) -> int:
    value = int(text)
    if not 1 <= value <= MAX_JOBS:
        raise argparse.ArgumentTypeError(f"1 to {MAX_JOBS} worker processes, got {text}")
    return value


def _positive(text: str) -> float:
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError(f"a positive number of seconds, got {text}")
    return value


def specs_of(args: argparse.Namespace) -> list[RunSpec]:
    """The runs the arguments ask for, in order."""
    common = {
        "traffic": args.traffic,
        "policy": args.policy,
        "area_assignment": args.area_assignment,
        "log_level": args.log_level,
        "commit": args.commit,
        "point_vehicles": args.point_vehicles,
    }
    wanted = set(args.trace or ())

    def trace_dir(label: str, seed: int) -> str | None:
        if args.trace_dir is None or not (label in wanted or str(seed) in wanted):
            return None
        return str(args.trace_dir)

    def invariants(family: Family) -> bool:
        return family.invariants if args.invariants == "default" else args.invariants == "on"

    found: list[RunSpec] = []
    survey, drawn = FAMILIES["sr03a-d"], FAMILIES["sr03a-drawn"]
    for part, family, texts in (("constant", survey, args.seeds), ("random", drawn, args.random)):
        for seed in (seed for text in texts or () for seed in _range(text)):
            limit = args.limit or family.limit
            found.append(
                RunSpec(
                    family.name,
                    f"seed={seed}",
                    seed,
                    0.0,
                    invariants=invariants(family),
                    limit=limit,
                    part=part,
                    trace_dir=trace_dir(f"seed={seed}", seed),
                    **common,
                )
            )
    if args.family is not None:
        family = FAMILIES[args.family]
        runs = family.runs if args.first is None else family.runs[: args.first]
        for label, seed, param in runs:
            found.append(
                RunSpec(
                    family.name,
                    label,
                    seed,
                    param,
                    invariants=invariants(family),
                    limit=args.limit or family.limit,
                    trace_dir=trace_dir(label, seed),
                    **common,
                )
            )
    return found


def _commit() -> str | None:
    """The repository's ``HEAD`` at the start of the batch, with ``+dirty`` when the working tree has changes; None
    outside a git checkout."""
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True, timeout=10
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True, timeout=10
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return head + ("+dirty" if dirty else "")


def main(argv: list[str] | None = None) -> int:
    """Run the runs asked for, or print the summary of ``--summary``; see the module's docstring."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--seeds",
        nargs="+",
        help="family sr03a-d, the transverse plant with an order every 300 s, on these seeds or ranges a:b",
    )
    parser.add_argument(
        "--random",
        nargs="+",
        help="family sr03a-drawn, the transverse plant with drawn demand, on these seeds or ranges a:b",
    )
    parser.add_argument(
        "--family", choices=sorted(name for name in FAMILIES if name != "sr03a-d"), help="one family, with its own runs"
    )
    parser.add_argument("--first", type=int, help="only the first N runs of --family")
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
        "--point-vehicles",
        action="store_true",
        help="run with point vehicles that pass at no cost (the overrides POINT_VEHICLES) instead of the reference "
        "plants' vehicles with a body and a passing speed",
    )
    parser.add_argument(
        "--invariants",
        choices=("default", "on", "off"),
        default="default",
        help="PlantInvariants after every event: the family's default, on or off",
    )
    parser.add_argument("--jobs", type=_jobs, default=min(MAX_JOBS, os.cpu_count() or 1), help="1 to 4 processes")
    parser.add_argument("--limit", type=_positive, help="wall-clock seconds per run (default: the family's)")
    parser.add_argument("--log-level", default="ERROR", help="the environments' log level (default ERROR)")
    parser.add_argument("--in-process", action="store_true", help="run one after another in this process")
    parser.add_argument("--out", type=Path, help="APPEND one JSON line per run to this file (it is never truncated)")
    parser.add_argument("--trace", nargs="+", help="record a full trace of the runs with these labels or seeds")
    parser.add_argument("--trace-dir", type=Path, help="the directory of the traces of --trace (created if needed)")
    parser.add_argument("--summary", nargs="+", type=Path, help="print the summary of these JSON-lines files")
    args = parser.parse_args(argv)
    if args.summary:
        rows = [json.loads(line) for path in args.summary for line in path.read_text().splitlines() if line.strip()]
        return summarize(rows)
    if args.point_vehicles and args.family == "swap":
        parser.error("--point-vehicles does not apply to --family swap: that family has its own vehicles")
    if args.trace and args.trace_dir is None:
        parser.error("--trace needs --trace-dir")
    if args.trace_dir is not None:
        args.trace_dir.mkdir(parents=True, exist_ok=True)
    args.commit = _commit()
    specs = specs_of(args)
    if not specs:
        parser.error("nothing to run: give --seeds, --random or --family")
    if args.trace and not any(spec.trace_dir for spec in specs):
        parser.error(f"--trace {args.trace} names no run of this batch")
    started = time.perf_counter()
    rows: list[dict[str, Any]] = []
    out = None if args.out is None else args.out.open("a")
    pool = None
    try:
        if args.in_process:
            results: Iterable[dict[str, Any]] = (run_one(spec) for spec in specs)
        else:
            context = multiprocessing.get_context("spawn")
            pool = ProcessPoolExecutor(max_workers=args.jobs, mp_context=context, max_tasks_per_child=1)
            results = pool.map(run_one, specs)
        for row in results:
            rows.append(row)
            if out is not None:
                out.write(json.dumps(row, sort_keys=True) + "\n")
                out.flush()
            failure = row.get("failure") or {}
            kpis = row.get("kpis", {})
            print(
                f"{row['family']} {row['label']}: {row['outcome']}"
                f"{' ' + str(failure.get('shape')) if failure.get('shape') else ''} at {row.get('end', 0.0):.3f}, "
                f"orders {row.get('orders_completed', '-')}, stuck waits {_means([row], '/stuck_waits')}, "
                f"traffic_wait_open_max {kpis.get('coordinator/traffic_wait_open_max', '-')}, "
                f"time_since_last_mission {kpis.get('coordinator/time_since_last_mission', '-')}, "
                f"wall {row['wall']:.1f} s",
                flush=True,
            )
    finally:
        if pool is not None:  # on an error too: cancel the runs not started, wait for those under way (bounded)
            pool.shutdown(wait=True, cancel_futures=True)
        if out is not None:
            out.close()
    status = summarize(rows)
    print(
        f"{len(rows)} runs, jobs {1 if args.in_process else args.jobs} "
        f"({'in this process' if args.in_process else 'a fresh process per run'}), "
        f"{time.perf_counter() - started:.0f} s; exit status {status}"
    )
    return status


if __name__ == "__main__":
    sys.exit(main())
