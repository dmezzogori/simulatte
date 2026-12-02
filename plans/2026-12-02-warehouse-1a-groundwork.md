# Warehouse plan 1, part A: groundwork — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written on 2026-12-02 from the approved design. No task is implemented yet.

**Goal:** Everything the reworked fleet layer stands on, built while `FleetCoordinator` still runs every existing
model: Python 3.12, the settle hook and typed run failures, failure kinds in experiments, binding by registration,
the energy and failure rules of W8/W17, the traffic slot changes and the eight vehicle states behind an explicit
interface between the travel executor and whatever runs missions.

**Architecture:** Core first (`simulatte/failures.py`, `Environment.at_settle`), then the layout's component
registry, then the intralogistics changes that the design forces on the old layer as well: the travel executor loses
its energy logic and talks to its host through a `TravelHost` protocol that `FleetCoordinator` implements for now and
`MissionExecutor` implements in part B. Tests of behaviour the design removes are deleted with the behaviour; every
other test keeps its expectation.

**Tech Stack:** Python 3.12 to 3.15 and PyPy 3.12, SimPy 4.1, pytest with 99 % branch coverage, uv, ruff, ty.

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md), W8, W13, W15, W17 to
W19, W26, W28, W30, W32, W33 to W35, W43, W53, W58, §5.4, §5.5, §5.7, §5.9. Read it whole before any task.

**Follows:** nothing. **Followed by:** [part B, the fleet layer](2026-12-02-warehouse-1b-fleet-layer.md), then
[part C, migration and removal](2026-12-02-warehouse-1c-migration.md).

## Global Constraints

These hold for all three parts; parts B and C repeat only what they add.

- Worktree `/Users/davide/Developer/simulatte/.worktrees/warehouse`, branch `feature/warehouse` from `main` at
  `814bde89`. One conventional commit per task with that task's files only, signed by the host key
  (`~/.ssh/git_signing`), ending with the session trailer of the session that makes it. Linear history. No merge,
  tag, version change or push.
- After Task 1: `requires-python = ">=3.12"`; CPython 3.12 to 3.15 and PyPy 3.12 must pass; no new runtime dependency.
- After every task the full suite passes with branch coverage of at least 99 %: `uv run --all-extras pytest`.
  `uv run --all-extras ruff check src tests`, `uv run --all-extras ruff format --check` and
  `uv run --all-extras ty check src` stay clean. Focused runs use
  `uv run --all-extras pytest <files> -q --no-cov -p no:cacheprovider`.
- Every change of recorded state has an event type whose deltas match it, emitted as
  `if env.wants(Cls): env.emit(Cls(...))`; event construction calls no user code; replaying the deltas equals the
  live state at every event (`FullReplay` of `tests/intralogistics/traffic_support.py`).
- Every ordering that decides something is explicit (vehicles by id, positions by index, requests by opening order,
  candidates by cost then id). Results must not depend on `PYTHONHASHSEED` or on observers.
- A value that must be equal on every supported interpreter (a recorded value, a decision, a KPI, anything a digest
  reads) is never the built-in `sum` of floats: CPython 3.12 and later compensate that sum and PyPy does not (design
  W53). Such a sum is `math.fsum`; a sum of two floats is the same everywhere and needs nothing. This holds for every
  plan of this work.
- Each interface is defined in its final form by the task that first builds it. Where its behaviour needs something
  a later plan builds, the task names the extension point and the later task that fills it; the later task fills it
  without changing a signature.
- `import simulatte` imports neither the layout nor the intralogistics package; `simulatte/failures.py` imports only
  the standard library and `simulatte._wire`. The import audit of `tests/intralogistics/test_import_audit.py` holds.
- A `RunFailure` must survive SimPy's re-raise of a failed process, which builds `type(exc)(*exc.args)`: every
  attribute of a failure is rebuilt from `args`. No code of `simulatte.intralogistics` catches `RunFailure`, or
  catches `Exception` around a process or a travel; only `simpy.Interrupt` is caught.
- Old names are removed without aliases (W13). Until part C, Task 18, the old layer (`Warehouse`, `TransferOrder`,
  `FleetCoordinator` and what depends on them) keeps working; it changes only where this part says so.
- Every test whose expected value changes, and every test deleted, is listed in
  `specs/research/2026-12-02-warehouse-1-acceptance.md` under "Changed expectations" (test id, old, new, cause as a
  decision id or design section). Task 5 creates the file; later tasks append. W30 is the standard: tests of travel,
  motion and routing keep every expected time; mission-level tests keep their times and may change the order of
  events within one instant.
- Plain prose in code comments, docstrings and documents; nothing about papers, venues, deadlines or people.
- Timings are taken one run at a time on a quiet machine and state the machine and its load; they may run on
  `strangelove` from a `git archive` copy of a commit; commits are made only on bigboss. Fresh random-world seeds
  start at 9930000 (ranges already used are listed in `specs/research/2026-11-23-layout-only-models-acceptance.md`
  and `specs/research/2026-11-27-route-search-reuse-acceptance.md`).

## Review Focus

1. A failure raised inside a process that another process waits on (a travel inside a mission, a recharge inside a
   charge): it must reach `env.run()` as the same `RunFailure` with the same kind and diagnosis. Test in Task 2.
2. A settle callback that schedules an event at the current instant on every pass: the run must fail with
   `RunFailure(stalled)` after the bound, not loop for ever, and a run with no callback must keep `Environment.step`
   unshadowed. Test in Task 2.
3. A battery drained to exactly zero by an arc, and one drained to `-1e-13` by rounding: the first is legal, the
   second within the tolerance, and only a drain beyond the tolerance fails. Test in Task 5.
4. An unresolved deadlock in a world where a second, unrelated vehicle is still moving: the failure is raised at the
   detection instant with the resources of the deadlocked set only, and the other vehicle's holdings stay as they
   were. Test in Task 5.
5. A component module imported twice, or a kind registered twice with different fields: the second registration of an
   equal spec is a no-op, a different one raises `ValueError` naming the kind. Test in Task 4.

## Sequence and gates

Tasks run in order. Per task: read the current code, write the failing tests, implement, run the stated checks,
commit. Tasks 2, 5 and 7 are the difficult ones and should go to the most capable implementer; Tasks 1, 3 and 4 are
routine. Gates: after Task 2 the overhead gate of CI (the `bench` job's "Mode none" step, run locally as Task 20 of
part C describes) must pass, because `Environment.step` changed; after Task 5, `benchmarks/layout_safety.py --worlds
100 --first 100000` must exit 0 with failures counted by kind (the monitor change is part of Task 5); after Task 7 the
part gate: full suite, lint, types, the bench gate again, and one review of the whole part against W8, W17, W19,
W26 and §5.5 before part B starts.

---

### Task 1 — Python 3.12 floor (W32)

**Modify:** `pyproject.toml` (`requires-python`, classifiers, `[tool.ruff] target-version` and its comment, any ty
`python-version`), `uv.lock` (`uv lock`), `.github/workflows/ci.yml` (test matrix, the `--no-cov` list, the PyPy lane
comment, the `execution-native` macOS lane), `CLAUDE.md` (CI line), `CONTRIBUTING.md`,
`docs/development/contributing.md`, `docs/introduction/installation.md`, `docs/running-on-pypy.md`,
`examples/uv_project/` if it pins a floor.

- [ ] `requires-python = ">=3.12"`; drop the 3.11 classifier; `target-version = "py312"`. The comment says: the floor
  is 3.12 from 0.19.0; PyPy 3.12 implements it; Python 3.12 syntax is allowed in new code; UP040, UP046 and UP047 are
  ignored so that existing aliases and generics keep their runtime form (a PEP 695 alias is a `TypeAliasType`, not
  the class an `isinstance` call or a dataclass field reads). Add the three codes to `ignore`.
- [ ] CI: matrix `["3.12", "3.13", "3.14", "3.15"]`; `--no-cov` for 3.12 and 3.13; the PyPy comment names the CPython
  3.12 lane as the floor guard; `execution-native` macOS runs 3.12.
- [ ] `grep -rn "3\.11" --include=*.md --include=*.toml --include=*.yml . | grep -v CHANGELOG | grep -v specs/ | grep
  -v plans/` finds nothing that states a floor or a tested version.
- [ ] `uv lock`, then the full suite on 3.12 (`uv run --python 3.12 --all-extras pytest --no-cov -q`), ruff and ty.
- [ ] Commit `build!: raise the minimum Python to 3.12`.

**Acceptance:** no source change outside the files listed; every test passes unchanged.

### Task 2 — The settle hook and typed run failures (W15, W18, §5.5)

**Create:** `src/simulatte/failures.py`, `tests/core/test_settle.py`, `tests/core/test_failures.py`.
**Modify:** `src/simulatte/environment.py`, `src/simulatte/events.py` (or the module where core event types live:
`RunFailed`), `src/simulatte/__init__.py` (export `RunFailure`), `docs/api/core.md`.

**Interfaces (produces):**

```python
# simulatte/failures.py
FailureKind = Literal["invalid_decision", "deadlock", "battery_depleted", "stalled"]

@dataclass(frozen=True)
class Diagnosis:
    time: float
    vehicles: tuple[str, ...] = ()
    missions: tuple[str, ...] = ()
    positions: tuple[str, ...] = ()
    held: tuple[tuple[str, tuple[str, ...]], ...] = ()       # (vehicle id, resource ids), vehicles in id order
    requested: tuple[tuple[str, tuple[str, ...]], ...] = ()
    slot: str | None = None                                   # invalid_decision only
    inputs: FrozenMap | None = None                           # the view's inputs relevant to the decision
    decision: str | None = None
    rule: str | None = None
    detail: FrozenMap | None = None                           # anything else the detector knows (levels, passes)
    def to_dict(self) -> dict[str, Any]: ...                  # plain JSON-safe data, keys sorted

class RunFailure(Exception):
    def __init__(self, kind: FailureKind, message: str, diagnosis: Diagnosis) -> None: ...
    kind: FailureKind
    message: str
    diagnosis: Diagnosis                                      # args == (kind, message, diagnosis)

def fail(env: Environment, kind: FailureKind, message: str, diagnosis: Diagnosis) -> NoReturn: ...
    # emits run.failed when wanted, then raises RunFailure

# simulatte/events.py
@event_type("run.failed")
class RunFailed(DomainEvent):
    kind: str
    message: str
    diagnosis: FrozenMap

# simulatte/environment.py
class Environment:
    settle_limit: int   # default 1000; settable until activation, else RuntimeError
    def at_settle(self, callback: Callable[[], object], *,
                  describe: Callable[[], Mapping[str, Any]] | None = None) -> None: ...
```

Semantics of `at_settle`, fixed here: callbacks run in registration order, once per pass. A pass runs after
`step()` has processed an event when the queue is empty or its next event is later than `now`. If a pass schedules an
event at `now`, it is processed and another pass follows. Passes are counted per instant; the count resets when time
advances. A pass beyond `settle_limit` at one instant raises `RunFailure("stalled")` through `fail`, with
`detail = {"passes": n}` merged with every `describe()` result. The first call to `at_settle` installs the settling
step as an instance attribute (`self.step`), as `_run_initializer` shadows `schedule`; without a callback
`Environment.step` is the class method and costs nothing. A stop event of `run(until=t)` ends the run before a pass at
`t`. Registering after activation is allowed.

- [ ] Tests, failures: `test_failure_survives_simpy_reraise` (a process raises a `RunFailure`; `env.run()` raises a
  `RunFailure` equal in `kind`, `message` and `diagnosis`, with `__cause__` the original); the same through a parent
  process that waits on the failing one; `test_fail_emits_run_failed` (a subscriber on `run.failed` sees the kind and
  `diagnosis.to_dict()`; without a subscriber nothing is built); `Diagnosis.to_dict()` of a full diagnosis is JSON
  serialisable and round-trips its values; a trace recorder reports the run as `failed`.
- [ ] Tests, settle: one pass after the last event of an instant, none between events of the same instant (three
  timeouts at t=1 and one at t=2: passes at 1 and 2 only); a callback that schedules `env.timeout(0)` once gets two
  passes at that instant; registration order; `test_no_callback_leaves_step_unshadowed`
  (`"step" not in env.__dict__` after a run); `test_endless_settle_fails_as_stalled` (a callback that always schedules
  at `now`: `RunFailure` with `kind == "stalled"`, `diagnosis.time == 0.0`, `detail["passes"] == 1001`, the
  `describe()` keys present); `settle_limit = 3` set before activation is honoured and setting it after raises
  `RuntimeError`; a pass runs when the queue empties and `env.run()` returns after it if nothing was scheduled;
  `run(until=5)` with an event at 5 runs no pass at 5; manual `env.step()` runs passes too.
- [ ] Implement. `fail` builds the event only under `env.wants(RunFailed)`.
- [ ] Focused run, full suite. Run the CI overhead gate locally (the commands of the `bench` job's "Mode none" step,
  CPython 3.14, `--warmup 1 --repeat 5 --processes 3`); both budgets must hold. Record the figures for Task 20.
- [ ] Commit `feat: a settle hook for decisions at the end of an instant and typed run failures`.

**Acceptance (gate):** no existing test changes; the overhead gate passes.

### Task 3 — Failure kinds, instants and KPIs in experiments (W18, W58)

**Modify:** `src/simulatte/execution/driver.py`, `src/simulatte/execution/child.py` (the error envelope),
`src/simulatte/execution/store.py` (`replications`), `src/simulatte/experiments/results.py`, the Studio experiment
view only if it lists the fields (`src/simulatte/studio/` and its test), `tests/core/test_experiment_results.py`,
`tests/execution/` (the test of the child's error envelope).

**Interfaces (produces):**

```python
# child.py: an error envelope for a RunFailure carries
#   "code": "run_failure",
#   "failure": {"kind": <kind>, "diagnosis": <Diagnosis.to_dict()>, "time": <the failure instant>,
#               "kpis": {<key>: <value>, ...}}
# driver.py: when the model's run raises RunFailure, the driver reads env.fingerprint().kpis and env.now before
#   re-raising and hands both to the child; it catches nothing else, and other exceptions keep today's envelope
# store.replications(run_id) items gain "failure_kind": str | None, "failure_kpis": dict | None and
#   "stopped_at": float | None (from the details of the replication's attempt)

@dataclass(frozen=True)
class Missing:
    configuration: int
    index: int
    status: str
    attempt: str | None
    failure_kind: str | None            # None unless the replication failed with a RunFailure
    stopped_at: float | None            # the failure instant of a RunFailure
    kpis: Mapping[str, float] | None    # the replication's KPIs over [t_0, stopped_at] (companion R-08)

@dataclass(frozen=True)
class PairedRow:
    configuration: int
    label: str
    kpi: str
    paired: Paired
    removed_by_failure: int             # indices where either side failed with a RunFailure

class ExperimentReport:
    def failures(self) -> dict[str, int]: ...   # kind -> count over failed replications, kinds sorted
    # to_dict adds "failures_by_kind", each missing replication's "stopped_at" and "kpis", and each paired row's
    # "removed_by_failure"
```

A failed replication stays out of every mean and interval and is listed by `missing()` with its kind, its instant and
its KPIs (companion R-08, R-09).

- [ ] Tests: a model whose replication 1 of 3 attaches a collector and raises `RunFailure("deadlock", ...)` at t = 30
  run through the local runner: `report.missing()[0].failure_kind == "deadlock"`, its `stopped_at == 30.0` and its
  `kpis` the collector's values up to 30, `report.failures() == {"deadlock": 1}`, the table's `n_succeeded` is 2 and
  its means use the two completed replications only; a replication failing with a plain `ValueError` has
  `failure_kind`, `stopped_at` and `kpis` None and is not counted in `failures()`; `paired` against a baseline with
  one failed index gives `removed_by_failure == 1` on the configuration that failed and on the baseline's
  comparisons when the baseline failed; `to_dict()` carries the new keys; an old store whose attempt details have no
  `failure` reads `None` for all three.
- [ ] Implement. No schema change of the store: kind, instant and KPIs are read from the attempt's details.
- [ ] Focused run of `tests/core/test_experiment_results.py tests/execution`, full suite.
- [ ] Commit `feat(experiments): record the kind, instant and KPIs of a failed replication`.

### Task 4 — Binding by registration (§5.9)

**Modify:** `src/simulatte/layout/binding.py`, `src/simulatte/layout/layout.py` (`_BUILTINS`, `_register_manager`),
`src/simulatte/layout/auto.py` (`_BOUND_KINDS`, `_CENTRED`), `src/simulatte/layout/types.py`
(`placement_defaults`), `src/simulatte/intralogistics/agv.py`, `warehouse.py`, `charging.py`, `parking.py`,
`fleet.py` (each registers its kind), `tests/layout/test_binding.py`.

**Interfaces (produces):**

```python
# layout/binding.py
Placement = Literal["beside", "centred", "outlined"]
Outline = tuple[Point, Point, Point, Point]

@dataclass(frozen=True)
class ComponentKind:
    kind: str
    nodes: tuple[str, ...] = ()        # fields bound from node handles, in order: "_pending_<f>" -> "_<f>",
                                       # one handle or a tuple of them
    graph: bool = False                # "_pending_graph" -> "_graph", after the traffic controllers
    placement: Placement | None = None # a facility placed at its first node (layered-v2); None: no facility
    relocate: bool = False             # the AGV rule: bind through the "current_node" setter, which emits agv.placed
    outline: Callable[[Any, Mapping[str, tuple[str, ...]], NetworkGeometry], Outline] | None = None
        # required exactly when placement == "outlined": (entity, the node ids bound to each node field, the
        # network) -> the four corners

def register_kind(spec: ComponentKind) -> None: ...   # equal spec again: no-op; a different one: ValueError
def registered(kind: str) -> ComponentKind | None: ...

# layout/kinds.py (new): the placement table of the automatic placement, the data of layered-v2
PLACEMENTS: Mapping[str, Placement]   # warehouse: beside; parking_area, charging_station: centred
```

The registry replaces the `isinstance` chain of `bind_components` and the hard-coded field names of
`_register_manager`; `_BUILTINS` keeps the production kinds and adds every registered kind; `_BOUND_KINDS` and
`_CENTRED` are read from `PLACEMENTS`. `PLACEMENTS` stays a static table because a bundle reader must know the rules
without importing component modules; `register_kind` raises `ValueError` when a spec's `placement` disagrees with
`PLACEMENTS`, and for an outlined spec without an `outline` or a spec with an `outline` that is not outlined. Binding
order is unchanged: nodes in id order, then live entities in attachment order, then traffic controllers, then graphs.
`"outlined"` and `outline` are an extension point: no kind of plan 1 is outlined, and plan 2, Task 22 implements the
outlined placement, schema 1.2 and `layered-v3`.

- [ ] Tests: every kind of today is registered once its module is imported, with the fields it had
  (`agv`: relocate; `warehouse`: `("input_bays", "output_bays")`, beside; `charging_station` and `parking_area`:
  `("node",)`, centred; `fleet`: graph); `test_register_kind_twice` (equal: no-op; different: `ValueError` naming the
  kind); an outlined spec without `outline`, and a beside spec with one, raise `ValueError`; a test-only kind
  `"probe"` registered in the test with `nodes=("node",)` is bound from its handle and listed
  as a target, with no edit of the layout package; `bind_components` contains no `isinstance` (an `ast` check);
  every hash pinned in `tests/layout` is unchanged.
- [ ] Implement. Each component module calls `register_kind` at import.
- [ ] `uv run --all-extras pytest tests/layout --no-cov -q`, full suite.
- [ ] Commit `refactor(layout): components register their kinds and node fields`.

**Acceptance:** no pinned hash, digest or fixture changes.

### Task 5 — Energy and failure rules (W8, W17, §5.7)

**Create:** `specs/research/2026-12-02-warehouse-1-acceptance.md` (headings: Result, Changed expectations,
Evidence, Gates, Benchmark), `tests/intralogistics/test_run_failures.py`.
**Modify:** `src/simulatte/intralogistics/battery.py`, `agv.py`, `travel.py`, `reservation.py`, `traffic.py`,
`traffic_policy.py`, `fleet.py`, `events.py` (remove `AgvStranded`), `charging.py`, the tests of removed behaviour
(found in Step 1), `tests/intralogistics/random_worlds.py` and `benchmarks/layout_safety.py` (a `RunFailure` is an
outcome, counted by kind).

**Interfaces (produces):**

```python
class Battery:
    def __init__(self, capacity: float, initial_level: float | None = None,
                 depletion_fn: ... = None, recharge_fn: ... = None,
                 low_threshold: float = 0.2, critical_threshold: float = 0.05) -> None: ...
        # the thresholds stay for the old coordinator; Task 18 of part C removes them
    def consume(self, amount: float) -> None: ...
        # raises Depleted(level, amount) when level - amount < -1e-9 * capacity, level unchanged;
        # else level = max(0.0, level - amount)
class Depleted(Exception): ...          # internal to the package; AGV turns it into RunFailure("battery_depleted")

class AGV:
    def _consume(self, amount: float, cause: str, *, purpose: str = "travel",
                 arc: tuple[Node, Node] | None = None, distance: float = 0.0, route: Sequence[Node] = ()) -> None: ...
        # Battery.consume or fail(...); cause "arc" | "idle" | "service" ("service": the drain of a holder's
        # service phase, from part B, Task 9)

class TravelOutcome(Enum):
    ARRIVED = auto(); NO_ROUTE = auto(); GAVE_UP = auto()       # NO_ROUTE goes in Task 18
```

Rules fixed here: the energy check at rest (`travel.py` line 562), `_affordable_end`, `_energy_stop`,
`_lacking_energy`, the critical-battery stop at nodes, the diversion map and the levels a plan expects are removed; a
run plans to its claim horizon whatever the battery. `Battery.deplete` and `drain` become `consume`. A drain beyond
the tolerance fails the run at that event through `fail(..., "battery_depleted", ...)`, before `agv.move_ended` (the
vehicle stays on the arc's departure node, its motion set, its holdings and its level unchanged) or at the idle-power
accrual that would overdraw; the diagnosis names the vehicle, its node, `held` from the controller's ledger, and the
`detail` of companion E-03: `level` (before the drain), `needed`, `cause`, `mission` (the vehicle's current mission
id: None under the old coordinator; part B, Task 9 fills it from the vehicle's recorded mission), `purpose` (the
travel's purpose, or `"service"`), `arc` (`"<u id>-><v id>"`, None for idle power and service phases), `distance`
(the metres of the drain) and `route` (the node ids of the travel's remaining planned route). `AGVState.STRANDED`,
`Disposition.STRANDED`, `agv.stranded`, the coordinator's `_stranded` and every stranding branch go.
`ReservationController`, after emitting `traffic.deadlock` with action `unresolved`, raises `RunFailure("deadlock")`
with the set's vehicles, their held and requested resources and `detail = {"victims_tried": (...)}` (vehicle ids in
the order tried). `StandardTrafficPolicy` loses its stranded-blocker
branch. `FleetCoordinator` keeps its charge at rest (`battery.is_low` in `_rest`) and loses everything mid-mission
that read `is_critical` or `BATTERY_STRANDED`.

- [ ] Step 1: before changing anything, list the tests that exercise the removed behaviour (energy horizon, charging
  diversion, stranding, `agv.stranded`, clamping at 0, the stranded-blocker reviews, `env.run()` returning after an
  unresolved deadlock), with
  `grep -rnE 'RETRY_FROM_CURRENT_POSITION|BATTERY_STRANDED|STRANDED|is_critical|_lacking_energy|_energy_stop|'\
  '_affordable_end|stranded|unresolved' tests`. Write the list with the reason for each into the acceptance file
  before deleting or changing them. A test that only happens to use a small battery is given a larger one, not
  deleted.
- [ ] Tests (`test_run_failures.py`): `test_a_drain_below_zero_fails_the_run_at_the_arrival` (a 10 m arc, a battery of
  9: `RunFailure` kind `battery_depleted` at the arrival time 8.541666666666666 for `TrapezoidalProfile(1.5, 0.8,
  0.8)`, vehicle on its departure node, level 9, no `agv.move_ended` for the arc, `detail` with the arc's ids,
  `distance == 10.0`, `needed`, the remaining route and `mission` None); `test_a_drain_to_exactly_zero_is_
  legal` (battery 10: arrives, level 0.0); `test_rounding_below_zero_is_tolerated` (a depletion returning
  `level + 1e-13`: level 0.0, no failure); `test_idle_power_that_overdraws_fails_at_the_accrual`;
  `test_an_unresolved_deadlock_fails_the_run` (two vehicles swapping on `line(2)` with a policy that refuses
  everything: kind `deadlock` at the detection time, `vehicles == ("a", "b")`, `held` and `requested` equal to the
  ledger's, a third vehicle moving elsewhere keeps its holdings); `test_a_run_plans_through_a_low_battery` (a profile
  with limits and a battery that covers the route: the arrival times equal those with a full battery, which the old
  energy horizon cut).
- [ ] Implement. Remove dead code with the behaviour; `estimate_arc_energy` stays (part B uses it).
- [ ] `random_worlds.py`: a run that raises `RunFailure` ends with `RunRecord.failure = (kind, time)`; the monitor
  checks every event up to it; `layout_safety.py` prints failures by kind and does not count them as raised runs.
- [ ] Focused runs of every changed module; full suite; `benchmarks/layout_safety.py --worlds 100 --first 100000`
  exits 0; record the failure counts by kind in the acceptance file.
- [ ] Commit `feat(intralogistics)!: no energy planning in travels; an empty battery or an unresolved deadlock fails
  the run`.

**Acceptance (gate):** every test not on the Step 1 list passes with its expectation unchanged.

### Task 6 — Traffic slot changes (W26, W28, W33, W34, W43, §5.4, §5.7)

**Modify:** `src/simulatte/intralogistics/traffic.py`, `reservation.py`, `traffic_policy.py`, `travel.py` (the hooks),
`fleet.py` (its hooks), `__init__.py`, `tests/intralogistics/test_deadlock.py`, `test_reservation.py`,
`test_traffic.py`, `traffic_support.py` (`fake_hooks`), every test that names `Wait` from `traffic`.

**Interfaces (produces):**

```python
# traffic.py
@dataclass(frozen=True)
class TrafficWait:            # renamed from Wait: `Wait` is the decision of §5.5 (part B)
    agv: AGV; claim: Claim; since: float; blockers: tuple[Blocker, ...]; reviews: int
    route: tuple[Node, ...]; loaded: bool; resolutions: int; priority: float
    give_ups: int             # give-ups of the travel's mission so far; 0 for a travel without a mission

@dataclass(frozen=True)
class GiveUp:
    retry_after: float = 1.0  # > 0 and finite, else ValueError

@dataclass(frozen=True)
class StayIdle: ...            # make_way_target: the idle blocker is not asked to move

@dataclass
class WaitHooks:
    route: Callable[[], tuple[Node, ...]]
    loaded: Callable[[], bool]
    resolutions: Callable[[], int]
    give_ups: Callable[[], int]
    try_reroute: Callable[[frozenset[Resource], float | None], bool]
    try_step_aside: Callable[[Node | None], bool]
    give_up: Callable[[float], bool]          # the retry delay of the GiveUp

class TrafficPolicy(Protocol):
    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Sequence[Reaction]: ...
    def on_deadlock(self, waits: Sequence[TrafficWait], view: TrafficView) -> Sequence[tuple[AGV, Reaction]]: ...
    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> Node | StayIdle | None: ...

# traffic_policy.py
class StandardTrafficPolicy:
    def __init__(self, *, reroute_after: float | None = 30.0, max_detour: float = 1.5, max_resolutions: int = 8,
                 max_give_ups: int = 3, retry_after: float = 1.0) -> None: ...
class WaitOnly:               # on_blocked -> (KeepWaiting(None),); on_deadlock -> (); make_way_target -> StayIdle()
```

`StandardTrafficPolicy` offers `GiveUp(retry_after)` only to an unloaded member with `give_ups < max_give_ups`; with
the defaults it behaves as 0.18.0 did with `max_traffic_requeues=3`. `ReservationController` skips the make-way call
for `StayIdle` and reports the waits behind that blocker for the stuck check as when the fleet refuses. The old
coordinator's hooks return its requeue count for `give_ups` and ignore the delay (its pending queue retries).

- [ ] Tests: `WaitOnly` on the swap of `line(2)` fails the run with `RunFailure("deadlock")`; a wait behind an idle
  blocker under `WaitOnly` makes no make-way call, is reported stuck once, and the run continues; `GiveUp(0)` and
  `GiveUp(inf)` raise `ValueError`; `StandardTrafficPolicy.on_deadlock` leaves out `GiveUp` for a member with
  `give_ups == 3` and offers it at 2; the delay reaches the hook (`fake_hooks` records `give_up(2.5)`); the policy's
  other sequences are unchanged (the existing tests, with the rename).
- [ ] Implement; rename `Wait` to `TrafficWait` everywhere, including `__all__`.
- [ ] Focused runs of the traffic tests, full suite.
- [ ] Commit `feat(intralogistics)!: give-ups carry a retry delay, a wait-only traffic policy, TrafficWait`.

**Acceptance:** apart from the rename, no expectation of an existing test changes.

### Task 7 — Eight vehicle states and the travel host (W19, §5.3, §5.7)

**Create:** `tests/intralogistics/test_vehicle_states.py`.
**Modify:** `src/simulatte/intralogistics/agv.py`, `travel.py`, `traffic.py` (`_DISPOSITIONS`), `fleet.py`,
`metrics.py` (`_UTILIZED`), the tests that name the old states (121 references; mechanical by the mapping below).

**Interfaces (produces):**

```python
class AGVState(Enum):
    IDLE = auto(); UNLOADED_TRAVEL = auto(); LOADED_TRAVEL = auto(); SERVICE = auto()
    TRAFFIC_WAIT = auto(); OPERATIONAL_WAIT = auto(); CHARGING_WAIT = auto(); CHARGING = auto()

BUSY_STATES = frozenset({UNLOADED_TRAVEL, LOADED_TRAVEL, SERVICE, TRAFFIC_WAIT, OPERATIONAL_WAIT})  # utilization

# travel.py
class TravelHost(Protocol):
    @property
    def env(self) -> Environment: ...
    @property
    def graph(self) -> LayoutGraph: ...
    @property
    def router(self) -> Router: ...
    @property
    def traffic_controller(self) -> TrafficController: ...
    @property
    def lookahead_margin(self) -> float: ...
    @property
    def parking_areas(self) -> Sequence[ParkingArea]: ...
    @property
    def service_nodes(self) -> frozenset[Node]: ...
    @property
    def lane_nodes(self) -> frozenset[Node]: ...                    # the nodes of every lane; empty in plan 1
    def head(self, agv: AGV) -> tuple[Node, ...]: ...              # the in-row path out from agv's node, or ()
    def departed(self, agv: AGV, node: Node) -> None: ...          # the vehicle leaves `node` for another
    def may_give_up(self, agv: AGV, retry_after: float) -> bool: ...
    def give_ups(self, agv: AGV) -> int: ...

class TravelExecutor:
    def __init__(self, host: TravelHost) -> None: ...
    def travel(self, agv: AGV, goal: Node, *, loaded: bool, purpose: str = "travel",
               tail: tuple[Node, ...] = ()) -> ProcessGenerator: ...   # tail: the fixed in-row end of the route

def standard_target(host: TravelHost, agv: AGV, *, concerned: Sequence[AGV] = (), idle: bool = False,
                    purpose: str = "step_aside", load_weight: float = 0.0, exclude: Collection[Node] = (),
                    roomy: bool = False) -> Node | None: ...
```

Mapping from the seven old states: `IDLE` → `IDLE`; `TRAVELING_EMPTY` → `UNLOADED_TRAVEL`; `TRAVELING_LOADED` →
`LOADED_TRAVEL`; `WAITING_LOAD` and `WAITING_UNLOAD` → `SERVICE`; `CHARGING` → `CHARGING_WAIT` until the slot is
granted, then `CHARGING` (`ChargingStation.recharge` gains `on_granted: Callable[[], None] | None = None`, called when
the slot is granted); `STRANDED` was removed by Task 5. New: the travel executor enters `TRAFFIC_WAIT` right after
`controller.stopped(request)` returns with the request still pending, and restores the state it found when the wait's
event arrives or an interrupt ends the wait; `OPERATIONAL_WAIT` is unused by the old coordinator. Dispositions:
`IDLE` → idle; the two travels → moving (serving without motion); `TRAFFIC_WAIT` → idle (a controller reports waiting
for an open wait itself, so the table speaks only for a `TRAFFIC_WAIT` without one: the retry delay of a give-up,
part B, Task 9, in which the vehicle stands and may be asked to make way); the rest → serving (part B, Task 9 moves
`CHARGING_WAIT` to idle with the station queue).
`FleetCoordinator` implements `TravelHost` (it gains `vehicles`, `departed`, `give_ups`, the two-argument
`may_give_up`, an empty `lane_nodes` and a `head` that is always `()`); the travel executor reads nothing else of it.
`lane_nodes`, `head` and `tail` are an extension point: with no lane node, an empty head and an empty tail a travel
asks its router as today; plan 2, Task 26 composes routes into and out of staging rows through them.

- [ ] Tests: `{s.name for s in AGVState}` is the eight names; a wait of 12.5 under `ReservationController` puts
  `TRAFFIC_WAIT` into `state_durations` with 12.5 and the travel state back after it, with `agv.state_changed` at the
  instants of `traffic.wait_started` and `traffic.wait_ended`; an interrupt during a wait restores the travel state
  before `agv.move_interrupted`; durations sum to the observed time; a recharge under the old coordinator spends the
  slot wait in `CHARGING_WAIT` and the charge in `CHARGING`; `utilization` counts the five busy states;
  `test_the_executor_reads_its_host_only` (an `ast` check: `travel.py` names no attribute of the host outside the
  `TravelHost` members, and no `fleet` identifier remains); a host built in the test from a minimal class drives a
  travel on `t_layout()` with today's arrival times.
- [ ] Implement; rename the states in the tests by the mapping (no expectation changes apart from names).
- [ ] Focused run of `tests/intralogistics`, full suite, the overhead gate.
- [ ] Commit `feat(intralogistics)!: eight exclusive vehicle states and an explicit travel host`.

**Acceptance (gate):** part A complete. Every travel, motion and routing test keeps its expected times; the changes
listed in the acceptance file are those of Task 5 and the renames.

## Self-review

- Spec coverage: W32 (Task 1); W15 and §5.5 (Task 2); W18 (Tasks 2, 3); §5.9 binding registration (Task 4); W8 and
  W17 failure rules, battery without clamping, `RunFailure(deadlock)` (Task 5); W26 traffic protocols kept, W28
  retry delay, `WaitOnly` and the make-way switch (Task 6); W19 states, the explicit executor interface of §5.3
  (Task 7). Battery switched off for a type, pallets, missions, slots and everything else are parts B and C. W58's
  failed replications with their instant and KPIs (Task 3); E-03's diagnosis fields (Task 5).
- Types used later: `TravelHost` (with `lane_nodes` and `head`), `TravelExecutor.travel(tail=)`,
  `standard_target(host, ...)`, `TrafficWait.give_ups`, `GiveUp.retry_after`, `StayIdle`, `AGVState` members,
  `Diagnosis`, `fail`, `Missing.stopped_at` and `.kpis`, `ComponentKind` (with `outline`), `Placement`,
  `register_kind` are the names parts B and C and plans 2 and 3 consume.
- Extension points filled later: `"outlined"` placement and `ComponentKind.outline` (plan 2, Task 22); `lane_nodes`,
  `head` and `tail` (plan 2, Task 26); the `"service"` cause and the `mission` field of the depletion diagnosis
  (part B, Task 9).
- Proportion: signatures, rules and test assertions; no bodies.
