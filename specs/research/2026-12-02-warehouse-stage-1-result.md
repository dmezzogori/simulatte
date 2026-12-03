# Warehouse release, stage 1 (plan 1a, Tasks 1 to 7): result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `07fbc29a`, executed on bigboss by subagent-driven
development (one implementer and one reviewer per task, a fix round where the review asked for one, then a review of
the whole part and one fix commit). Plan: `plans/2026-12-02-warehouse-1a-groundwork.md`. The acceptance record of
plan 1, `specs/research/2026-12-02-warehouse-1-acceptance.md`, holds every changed or deleted test with its cause and
the gate output of Tasks 5 and 7; this note does not repeat it.

## Tasks and commits

| Task | Commit | Subject |
|---|---|---|
| 1 | `77ecf03b` | build!: raise the minimum Python to 3.12 |
| 2 | `01b622bc` | feat: a settle hook for decisions at the end of an instant and typed run failures |
| 3 | `a876ec77` | feat(experiments): record the kind, instant and KPIs of a failed replication |
| 4 | `5fcb0fac` | refactor(layout): components register their kinds and node fields |
| 5 | `685e7d99` | feat(intralogistics)!: no energy planning in travels; an empty battery or an unresolved deadlock fails the run |
| 6 | `da2ff749` | feat(intralogistics)!: give-ups carry a retry delay, a wait-only traffic policy, TrafficWait |
| 7 | `59f781f0` | feat(intralogistics)!: eight exclusive vehicle states and an explicit travel host |
| review | `b0abf62f` | fix: close the findings of the review of the warehouse groundwork |

Each task commit was amended in its own fix round before the next task started (Tasks 2, 3, 5, 6, 7); the findings
of the review of the whole part are in one separate commit. All commits are signed and made with `SKIP=pytest`.

## Gates

| Gate | Command | Commit | Outcome | Output |
|---|---|---|---|---|
| After Task 2: overhead | CI `bench` job, "Mode none" step, run locally (CPython 3.14.3, `--warmup 1 --repeat 5 --processes 3`, private temp dir, head an editable install) | `19e6b4a4` (Task 2 before its fix round; the round did not touch `Environment.step`) | pass: released 0.12.0 -27.3 % (u90), -25.3 % (u95), limit +5.0 %; stripped 0.12.0 +6.9 %, +7.1 %, limit +12.5 % | table below; load 3.57 with a backup running |
| After Task 5: safety | `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000` | `685e7d99`, again on `b0abf62f` | exit 0; 600 runs, 0 raised, 0 monitor violations; 236 failed: deadlock 64, battery_depleted 172 | acceptance record, Gates; output identical on `59f781f0` and `b0abf62f` (607,130 events) |
| After Task 7: part gate | whole suite with coverage, `ruff check src tests`, `ruff format --check src tests benchmarks examples docs`, `ty check src`, overhead gate | `59f781f0` (overhead on `346a236c`, the same code before the acceptance record was amended) | pass: 6902 passed, 1 skipped, 99.22 %; lint and types clean; overhead released -24.8 %, -23.6 %; stripped +7.3 %, +7.9 % (load 3.35 to 3.38) | acceptance record, Gates |
| Part review | one review of the whole part against W8, W17, W19, W26 and §5.5 (Fable) | `59f781f0` | with fixes: four Important items (below), fixed in `b0abf62f` or recorded here | this note |
| Fix re-review | scoped re-review of `b0abf62f` with the whole suite, lint, types and the safety gate re-run by the reviewer | `b0abf62f` | every item addressed; 6908 passed, 1 skipped, 99.23 %; safety counts and 607,130 events as on `59f781f0`; "ready for part B" | this note |
| Interpreters | whole suite `--no-cov` from a `git archive` copy | `1de3a3ce` (the fix commit before a constructor-default amendment) and `59f781f0` | CPython 3.12.8: 6902 passed, 1 skipped (on `59f781f0`); 3.13.9 and 3.15.2: 6908 passed, 1 skipped; PyPy 3.12.15 (CI lane: core, execution, intralogistics, layout): 6776 passed, 24 skipped | fixer's report |
| Final | `uv run --all-extras pytest -n auto` | final commit of the stage (this note) | pass: 6908 passed, 1 skipped, 99.22 % | "Final run" below |

Overhead figures of Task 2, for part C, Task 20:

```
| cpython 3.14.3 | jobshop10-u90-5k.json | simulatte 0.12.0 `none` | head `none` | 0.656 s (0.024) | 0.477 s (0.004) | 0.727 | -27.3% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u90-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.446 s (0.004) | 0.477 s (0.004) | 1.069 | +6.9% | +12.5% (10.5% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | simulatte 0.12.0 `none` | head `none` | 0.695 s (0.032) | 0.519 s (0.005) | 0.747 | -25.3% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.484 s (0.009) | 0.519 s (0.005) | 1.071 | +7.1% | +12.5% (10.5% + 2.0%) | pass |
```

The overhead gate was not re-run after `b0abf62f`: that commit changes `Environment.run` (one check per call) and
nothing on the per-step path.

## Changed expectations of existing tests

All are listed in the acceptance record with old value, new value and cause. In summary: Task 5 deleted or changed
the tests of the removed energy planning, stranding and clamping (Step 1 list written before any change), gave larger
batteries to tests that only used a small one, and re-pinned the fingerprints of random-world runs that now fail;
Task 6 renamed `Wait` to `TrafficWait` (W33), moved the give-up bound of two termination tests from the coordinator to
the test's policy (W43) and re-pinned run 100040, whose `run.failed` diagnosis no longer lists a vehicle at the bound
(every other event equal); Task 7 renamed the vehicle states (W19) and re-pinned runs whose only difference from the
base is the new state changes (checked event for event by the implementer and the reviewer). Outside the acceptance
record: `tests/core/test_public_api.py` gained `RunFailure` (Task 2, forced by the export) and
`tests/execution/test_store_slots.py::test_experiment_rows_round_trip` gained three keys (Task 3, additive).

## Decisions the plans did not fix

Rulings of the controller, each with what it costs if wrong:

1. Each task ran its focused tests and the whole suite with coverage before its commit (the plan asks after every
   task, the execution file at gates). Cost: minutes per task.
2. `vehicles` is an attribute of `FleetCoordinator`, not a `TravelHost` member: the executor does not need it. Cost:
   none found.
3. Task 2: three review minors entered a fix round: a `Diagnosis` that serialised only with a subscriber (observer
   invariance), a faulty `describe()` that masked the stalled failure, and `NoReturn`. `Diagnosis` now validates every
   field at construction; describe errors go to `detail["describe_errors"]`.
4. Task 3: the driver hands the failure instant and KPIs to the child through a declared `Control.failure_report`; a
   `RunFailure` the driver did not see (one raised during the build) reads `kpis: None`, not `{}`.
5. Task 5, R1: a failed run stops at the failure. Design §5.7 ("resources are left as they were at the failure"),
   companion R-06 and Review Focus 4 hold over the brief's letter: after `fail()` the environment installs a step that
   processes no further event and raises the reported failure, `run.failed` is emitted once, and
   `Environment.failure` is read-only. This touches Task 2's file.
6. Task 5, R2: `finally` blocks of the mission, travel and recharge do nothing when `env.failure` is set; no code of
   `simulatte.intralogistics` catches `RunFailure` or `Exception`.
7. Task 6: the re-pin of run 100040 is accepted; the changed value is a diagnosis field created on this branch and the
   change is W43's own consequence.
8. Task 7: `TRAFFIC_WAIT` ends in `ReservationController._end_wait`, right after `traffic.wait_ended`, with the
   executor as fallback; ending it when the process resumes left a granted vehicle read as idle and produced a
   spurious stuck report (world 4103675).
9. Task 7: the state-name part of part C, Task 17 was pulled forward (`vehicles.ts`, its tests, the frame generator's
   sprite row, `docs/guides/studio-map.md`) because Task 7 had to regenerate Studio's fixtures and the TypeScript suite
   would otherwise stay red until Task 17. `pnpm typecheck` and `pnpm test` pass (693 tests); the Playwright specs
   were not run (Linux baselines); no canvas is expected to change.
10. Review of the whole part: `TravelHost.departed` is called for every node a vehicle leaves, goal included, as plan
    1b requires; `FleetCoordinator.departed` keeps the slot of its trip in progress. The travel executor reads the load
    only through `AGV.load_weight` and `AGV.loaded`. `TravelExecutor(host, *, component=None)` names the log component
    (default: the host's class name). `Environment.run` raises a reported failure after SimPy returns and reports a
    `RunFailure` raised without `fail()`.
11. Review of the whole part: the deadlock-completing vehicle is left in its travel state (zero duration) at an
    unresolved deadlock; adding a state change would re-pin every deadlock failure, so it is left to part B.

## Interfaces of later plans that this stage made wrong or must be told

- **Plan 1c, Task 12 (for Davide or the coordinator):** with W17 in force, `build_simple_system(env)` with its default
  battery of 100 fails with `RunFailure(battery_depleted)` after four orders (six orders of quantity 1 fail at
  159.53). Plan 1c (`2026-12-02-warehouse-1c-migration.md`, lines 96 and 109-110) keeps battery 100 and
  `ThresholdThenFull()` as the rewritten builder's defaults. It needs a default that covers a mission plus the way to
  a charger (or `EnergyAware`), and a test that the default system completes, say, ten transfers.
- **Plan 1c, Task 17:** the state-name rows of its Studio table are done (ruling 9).
- **Plan 1c, Task 18:** `standard_target` in `travel.py` reads `ParkingArea.available_capacity`; when Task 18 removes
  it, `travel.py` must switch to `available`. The old branch of `AGV.load_weight` and `AGV.loaded` (over
  `current_load`) goes there, without touching `travel.py`.
- **Plan 1b, Task 9:** `MissionExecutor.departed` is called for the travel's goal too (ruling 10) and must keep what
  it holds at the goal for the travel in progress; `MissionExecutor` must follow R2 (cleanup reads `env.failure`); it extends `AGV.load_weight` and
  `AGV.loaded` for a pallet; it should decide whether idle power drains in `CHARGING_WAIT` (today it does not, which
  is right only for a vehicle waiting at the station) and update the `idle_power` docstring; `on_charging_started`
  hooks now see `CHARGING_WAIT`; a give-up flips `TRAFFIC_WAIT` to travel and back within one instant; a host that
  keeps `retry_after` from `may_give_up` must clear it when the travel ends otherwise; keep events unshared between
  processes (other callbacks of the event being processed at a failure still run); `charging.py`'s `swap` has an
  unguarded `finally`; add an end-to-end test of the give-up bound at `max_give_ups`; `class Fleet(Entity,
  kind="fleet")` meets `FleetCoordinator`'s schema for the same kind until Task 18 (`entities.py` refuses two schemas
  of one kind). A vehicle in its retry delay cannot be moved by `send` while its queue is not empty, so a head-on pair
  may deadlock again after each delay (a consequence of W28 to look at in Task 9).
- **Plan 1b, Task 10:** measure the per-event cost of the settling step once the coordinator registers the first real
  callback, rather than at Task 20.
- **Plan 2, Task 22:** `register_kind` compares specs by equality; an outlined spec carries an `outline` callable, so
  reloading its module raises `ValueError`. Compare everything but `outline`, or document it.
- **Plan 3c, Task 48:** `Diagnosis` accepts infinite and NaN values (the wire rules allow them) while the CLI envelopes
  use `allow_nan=False`; `execution/command.py`'s text table does not show the failure kind.

## Left open

- For part C, Task 19: no `CHANGELOG.md` entry yet for this stage's breaking changes; the `skills/` files still name
  `STRANDED` in places (the API reference was corrected for `on_granted`).
- 172 of the 600 safety runs now end early with `battery_depleted`; when part C migrates the random worlds, their
  batteries should be retuned so that the monitor sees as much traffic per run as before.
- `tests/execution/test_replay.py` has two tests that fail under heavy parallel load ("Every compatible slot is busy")
  and pass alone; seen four times during this stage, unrelated to its changes.
- The 36 warnings of the suite are `StarletteDeprecationWarning` from `tests/core/test_studio.py`, unchanged since the
  base.
- Deferred minors, kept in the controller's ledger and judged harmless or for later by the review of the whole part:
  a settle pass at an instant with only a horizon event (documented); `at_settle` under a foreign `step` shadow;
  loose expectations in `test_settle.py`; `fingerprint()` inside the driver's `except`; the store decoding attempt
  details on each call; binding by `entity.kind`; `TrafficWait.give_ups` defaulting to 0; a manual `env.step()` that
  meets a `RunFailure` raised without `fail()` does not report it, and neither does a managed run, since
  `execute_until` (`stopping.py`) advances with `env.step()`: the driver still records the kind and KPIs, and library
  code always uses `fail()` (two lines in `execute_until`'s `except` would close it; for part B to decide).

## Verified and not verified

Verified: every gate above with its output; each task's review and each fix round's scoped re-review; the review of
the whole part with its fix commit re-reviewed; the suite on CPython 3.12, 3.13, 3.14, 3.15 and PyPy 3.12 (the PyPy
lane's subset); the Studio TypeScript unit tests.

Not verified: the Playwright map screenshots (Linux baselines, first CI run); the docs build after Task 7's fix round
(built clean at Task 6); the overhead gate on PyPy and after the fix commit (no per-step change); the interpreters
other than CPython 3.14 after the constructor-default amendment of the fix commit.

## Final run

`uv run --all-extras pytest -n auto -p no:cacheprovider` on bigboss (Apple M4 Pro, CPython 3.14.3, load average 4.64
at the start), on the tree of commit `57d78245` (this note; the amend that writes this section changes nothing else):

```
TOTAL                                               24674    119   8570    137    99%
Coverage XML written to file coverage.xml
Required test coverage of 99% reached. Total coverage: 99.22%
=========== 6908 passed, 1 skipped, 36 warnings in 108.30s (0:01:48) ===========
```

## After the review

An independent review of the stage (`specs/research/2026-12-02-warehouse-stage-1-review.md`, commit `3d59eeff`)
found one blocking finding (B1), five Important ones (I1 to I5) and eight minor ones, and two points open for
Davide. On the coordinator's follow-up assignment they were handled by the same method: each fix written test first
from the review's failing scenario, each commit reviewed, and a scoped re-review of every fix round.

Commits after `3d59eeff`:

| Commit | Subject | Closes |
|---|---|---|
| `1cf4b3ea` | fix(intralogistics): a vehicle at rest with an empty battery fails the run | B1 |
| `56ed4bc7` | fix: report every run failure, whatever raised it, and stop the settle passes after it | I1, I2, I3 |
| `01add8c2` | test(intralogistics): the random-world monitor closes the failure instant | I5 |
| `bf7547e5` | test: tighten the checks the stage 1 review found loose | M1, M2, M3, M5, M7 |
| `de20360f` | fix: close the minor findings of the review of the stage 1 fixes | findings of the review of these fixes |
| `dbc4c4d5`, `c9405208` | docs(plans): plan 1c takes the safety evidence and the builder default from the stage 1 review; close the review's gaps in plan 1c | I4 (in plan 1c), the builder default |
| `6690f8b2`, `dd9a865a` | docs(plans): plan 1b against the code after stage 1 and its review; close the review's gaps in plan 1b | "For stage 2", items 1 to 10 |

Findings closed:

- **B1.** A vehicle at rest whose battery cannot move it (level 0, or the next arc's energy beyond the tolerance)
  fails the run with `battery_depleted` at the instant it comes to rest, before any turn wait, under free flow and
  `ReservationController`, for kinematic and rest-to-rest profiles; the diagnosis has the E-03 fields. A profile that
  cannot move for another reason still stalls (spec §8.3), except at level 0. The failure goes through
  `AGV._depleted`, the function `_consume` raises through: `_consume` would drain a vehicle that does not move.
- **I1.** No settle pass, and no further callback of a pass, runs after a failure.
- **I2, I3.** Every `RunFailure` is reported once by the environment whatever raised it: `Environment.step`, the
  callbacks of the settling step, `Environment.run`, and `execute_until` (before it returns, and at activation).
  `fail` is exported from `simulatte`; `RunFailure`'s docstring says a failure raised without `fail` cannot stop
  cleanup code that runs first. `Environment.step`'s normal path only gained an `except` clause beside the existing
  one, so the overhead gate was not re-run.
- **I5.** After a `RunFailure` the random-world monitor closes the failure instant: deadlock detection, the trips to
  park, and a check that its own reduction confirms the deadlock a deadlock failure names; the slot-holding checks
  are left out at a failure (slots are taken and given back in sequence within an instant). It found nothing on the
  236 failed runs of the safety gate.
- **I4.** Not acted on in code, as assigned: plan 1c's Tasks 13 and 20 carry the review's six points (battery mapping
  of the random worlds, gates that record and bound what the monitor saw against the base figures, the 36 hole runs
  restored, the expected failure kinds, the failure instant kept closed, the liveness claim and the deadlock shares).
- **Builder default.** Plan 1c, Task 12 keeps `agv_battery_capacity=100.0` with
  `Controller(charging=ThresholdThenFull(threshold=0.6), dispatch=NearestIdle(), rest=StayInPlace())`, the derivation
  in the docstring, and a test of twenty transfers under both controllers that charges.
- **For stage 2.** Plan 1b carries the ten items in the tasks that own them, against the code as it now is; a
  reviewer checked the placement and the code references, and a second round closed its gaps (the shared fleet
  schema until Task 18 and its end in plan 1c, Task 18; the trigger set cleared per round; the `CHARGING_WAIT`
  exception to `make_way`'s refusal; a batteryless type refused by `FleetCoordinator`).
- **Minor.** M1 (non-finite KPIs left out of `Missing.kpis`, stated and tested), M2 (`random_run` suppresses only the
  expected kind and its caller asserts it), M3 (the builder test asserts four charges), M5 (the acceptance record
  names the three rows and the edits of `tests/core/test_experiment_results.py`), M7 (the guide says the failure
  instant of idle power is the next accounting).

No pinned value changed. The safety gate is unchanged: 600 runs, 607,130 events, 0 violations, 236 failed (64
deadlock, 172 battery_depleted).

Left:

- **Open 1 and Open 2** stay open for Davide, with a visible note in each task they affect: plan 1b Tasks 9 and 11
  (Open 1) and Tasks 9 and 10 (Open 2); plan 1c Tasks 12 and 13 (Open 1) and Tasks 13 and 20 (Open 2).
- **M4** (rename or delete `test_a_serviceable_pending_order_does_not_keep_the_run_alive`): moved to plan 1c, Task 13.
- **M6** (no wait entered from `LOADED_TRAVEL` in `test_vehicle_states.py`): a new scenario, not a few lines.
- **M8** (the kind registry is global to the process; a test-only kind stays registered): plan 2, Task 22, with the
  `outline` case already noted.
- A `RunFailure` raised directly inside a manual `env.activate()` is not reported: its initializers run outside any
  `try`, and covering them needs one around `activate`'s body. Library code fails only through `fail`.
- Plan 1b, Task 9 has no test bullet for `FleetCoordinator` refusing a type with `battery_capacity=None`; the coverage
  floor will require one.
- Two I2 tests landed in the minors commit `bf7547e5` instead of `56ed4bc7` (history only).

Final run: `uv run --all-extras pytest -n auto -p no:cacheprovider` on bigboss (CPython 3.14.3), on the tree of the
final commit of the stage (`0c215544`, this section; the amend that writes the output changes nothing else),
load average 1.97 at the start:

```
TOTAL                                               24719    119   8592    137    99%
Coverage XML written to file coverage.xml
Required test coverage of 99% reached. Total coverage: 99.23%
=========== 6940 passed, 1 skipped, 36 warnings in 103.10s (0:01:43) ===========
```
