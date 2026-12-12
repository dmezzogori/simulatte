# Warehouse release, stage 5 third part (plan 3c, Tasks 45 to 50): result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `ead486f9`, executed on bigboss (Apple M4 Pro, CPython 3.14.3)
on 2026-12-06 and 2026-12-07 by subagent-driven development under a controller session. Assignment: stage 5c, plan
`plans/2026-12-02-warehouse-3c-trace-kpis-failures.md`. Implementers: Opus for Tasks 45 to 48 and the fix wave of the
final review, Sonnet for Task 49, Fable for Task 50, Haiku for one formatting commit; reviewers: Fable for the plan
check, every task, the final review of the part and Task 50, Sonnet for the scoped re-reviews. At most two subagents
ran at once. All commits are signed and carry no trailer; no merge, tag or version change; the branch is pushed once at
the end. The acceptance record of plan 3, `2026-12-02-warehouse-3-acceptance.md`, holds the evidence of every gate,
the changed expectations, the decisions of each task and the open items; this note does not repeat them in full.

## Items and commits

| Item | Commits | What | Review |
|---|---|---|---|
| Plan amendment | `22f53ba3` | Plan 3c read against the code at `ead486f9` (a Fable explorer's check, 23 disagreements, 5 blocking), corrected in a section "Amendment of 2026-12-06": the managed run's warm-up comes from the decorator; the experiment's child cannot import `tests`; AC-55's KPIs from a second run to 2400.5 s; the run-block test and the fixture generator in Task 49's list; the existing chronology test moves; stream states for draw counts; the pinned trace is SR-01's fixed demand; the events the collector reads; the plant's exports | none needed |
| Task 45 | `b130d744`, fix `a07cc61b` | `DemandTrace` (canonical JSON Lines, SHA-256), `TRACE_FILE`, `Plant.demand_trace`, written under `env.artifacts_dir` as orders issue, replay through `build_plant(..., demand=trace)`; AC-14; Review Focus 1 and 2 | Fable: approved; seven minors fixed |
| Task 46 | `ecb76142`, fix `62eae14f` | `PlantKPIs`, `PlantCollectors`, `Plant.attach_kpis()`; AC-18, AC-19, AC-34; Review Focus 3 and 5 | Fable: 2 important (service time counted the truck bed, against M-10; R-08 inside the window untested), fixed; Sonnet re-review clean |
| Task 47 | `a02e34f7`, fix `07f21c5a` | AC-55 moved to `test_chronology.py` with the order within each instant and the KPIs; AC-47 and digests pinned across hash seeds; lane counts on SR-01, SR-02, SR-03A | Fable: 2 important (held-row episodes of zero length; detectors not exercised), fixed; Sonnet re-review clean |
| Task 48 | `8eea3bb5`, fix `0df243fe` | the plant's `inputs` in diagnoses; AC-16, AC-17, AC-45; Review Focus 4; failed replications in an experiment (`plant_model.py`) | Fable: approved; six minors fixed |
| Task 49 | `6851d021`, fix `0b741433` | `examples/plant_warehouse.py`, `docs/guides/plant.md`, API pages, guides, skills, `CLAUDE.md`, `CHANGELOG.md`, exports, the `example_plant` fixture | Fable: 5 important (F-13 stated for free flow; the example crashed on a failure; validation checks named that do not exist; the changelog's round order; fleet counts called present), fixed; Sonnet re-review clean |
| Final review of the part and its fix wave | `e30422ee`, `f592cf7d` | Fable on `ead486f9..0b741433`: ready with fixes; the guide's replay compared `None` digests; a failed replication's diagnosis was not reachable from experiments (`Missing.diagnosis`, store key `failure_diagnosis`); the experiment test's timeout | Sonnet re-review: all addressed |
| Task 50 | `2763f6ae`, `c63a0d1a`, fix `7a9f9f97` | the release gates; the companion's "Amendments from plan 3" and corrections; the design's amendment and status line; the acceptance record complete; `c63a0d1a` formats the Python blocks of three Markdown files that CI's whole-repository format check refused | Fable: 2 important (§6.6's "every measure"; W75's corrected reason without its traffic mode), fixed; Sonnet re-review clean |
| Result note | this commit | | |

## Gates

| Gate | Command | Outcome |
|---|---|---|
| After Task 47: the comparison with the chronology | `tests/intralogistics/plant/test_chronology.py::test_ac55_sr01_order_1_matches_its_chronology` (aisle rule off, W77) | no difference: 171 events at their instants (largest gap 3.6e-12 s), the order within each instant as the fixture gives it, counts exact; order 1's KPIs from a run to 2400.5 s equal the chronology's (dock stay 252.3 s, six C missions of mean 42.05 s, lateness and yard wait 0). The fixture was not touched. Recorded under "After Task 47" |
| After Task 48: the overhead gate | the steps of CI's `bench` job, script `scratch/bench/overhead.sh` of the plan's workspace, on `8eea3bb5` | pass, load 1.61 to 2.55: u90 -24.5 % against the released 0.12.0 (limit +5 %), +8.6 % against its copy without `env.debug` calls (limit +12.5 %); u95 -23.2 % and +7.3 % |
| After Task 50: the release gates | as listed in the acceptance record, "Release gates on `f592cf7d`" | all pass: suite 8,716 passed, 99.39 %; lint, format and types; documentation; Studio 801 tests; overhead three times (worst +10.0 % against +12.5 %, quietest u90 -25.1 % / +7.4 %, load 3.13 to 2.72); `layout_safety` 200 worlds and `lane_safety` 500 worlds equal count for count to plan 2's fix result; the lane checks of Task 47; the PyPy lane passed on its second run (its first failed one generic test by a race, below); SR-01 and SR-03A with 100 orders measured (0.13 s and 4.1 s, 61 MB at most, report only) |
| Whole suite with coverage, final commit `7a9f9f97` | `uv run --all-extras pytest -n 4 -p no:cacheprovider` | `Required test coverage of 99% reached. Total coverage: 99.39%`; `8716 passed, 1 skipped, 12 warnings in 405.06s (0:06:45)`, exit 0; load averages 1.93 at the start and 4.49 at the end (other sessions), so the time is not a timing measure. The commits after it change only this note |
| Lint, format, types on `7a9f9f97` | `ruff check`, `ruff format --check` (both with no path, as CI runs them), `ty check src` | `All checks passed!`; `672 files already formatted`; `All checks passed!` |

The whole suite also ran with coverage after each task and each fix (99.38 % to 99.39 %). CPython 3.12, 3.13 and 3.15,
the browser specs and the native Windows and macOS execution lanes were not run; Task 47 found the pinned digests equal
on CPython 3.15.2 and PyPy 3.12 by hand.

## Changed expectations

Three plan 1 tests changed with the final review's ruling on `Missing.diagnosis`: the test that pins the keys of the
store's replication record (`tests/execution/test_store_slots.py`) and two that pin a `Missing` or its document
(`tests/core/test_experiment_results.py`), each gaining the new field. No plan 2 test changed and none was deleted. In
plan 3's own tests the AC-55 comparison moved from `test_sr01.py` to `test_chronology.py` with every assertion kept and
`SR03A_ROWS` moved to `support.py`; the acceptance record lists them.

## Decisions taken that the plan did not fix

The controller's rulings, each with its cost if wrong:

- The plan amendment's 23 corrections (above). Cost: low; each follows the code.
- `PlantKPIs`' service time leaves out the truck bed's travel, as M-10 says, against the amendment's "service times from
  `agv.state_changed`". Cost: `<t>_service_time_mean` and `FleetKPIs`' `time_service` differ by the bed's time.
- AC-55's KPIs come from a second run to 2400.5 s in which order 1 is the only order due. Cost: none on the comparison.
- One experiment on one local slot in `test_failures.py`, with a configuration that fails before the warm-up, so the
  suite spawns one experiment child at a time; `failures()` is therefore `{"battery_depleted": 4}` (the undersized
  configuration still gives 2). Cost: none.
- `Missing.diagnosis` and the store key `failure_diagnosis`, an additive change of the experiments package (plan 1's
  code): the release goal asks that a failed run be reported with its diagnosis, which W58's letter (kind, instant,
  KPIs) did not give from an experiment. Recorded in the design's amendment as the controller's decision. Cost: one
  field and one key; a report document carries each listed failure's diagnosis (bounded by the 1,000 failures it
  lists).
- W75's wording corrected, its decision kept: the stock `StayInPlace` does not fail the plant; under congestion it
  sends a vehicle off a service node and behaves as a parking policy whose area can differ from `NearestParking`'s;
  under free flow F-13 is not checked and it leaves vehicles where their missions ended. Cost: none; the coordinator may
  read the corrected wording in the design's W75 row.
- The companion corrected where the building contradicted it (F-33 under free flow, X-12's connectivity and
  severities, F-24's rest triggers, R-08's window) and two open deviations recorded (R-06, M-10). Cost: none.
- Left as they are: the module-public helpers of `demand.py` (`canonical_order`, `trace_header`, `trace_line`) are not
  exported; the decorator's horizon against `run.observation_duration` is not checked (the guide states the rule);
  `check_order` now refuses a profile that is not None or a non-negative integer.

## Left open, and for whom

- **The coordinator, before the pull request:** `tests/core/test_kpi.py::test_writer_failure_propagates_on_samples`
  fails by a race in about one run in eight on PyPy alone (6 of 50), a required CI lane; the test and its code path are
  unchanged since plan 2's `7dfd1933`. Fix it first or accept it as known.
- **Davide:** W72 to W78 and `Missing.diagnosis` are his to overturn; W75's reason was reworded; P3-D10 and P3-D11 have
  no ruling of their own and stand as built.
- **The generic layer, a later fix round:** the deadlock diagnosis carries no missions, positions or loads (R-06);
  `FleetKPIs` counts the truck bed in `time_service` (M-10); the private generic names the plant reads (one list, in
  the design's amendment at the end of plan 3); the generic follow-ups of the 5a and 5b notes.
- **Plan 4:** its ten acceptance cases; Task 57 repeats the wording "order 1's KPIs" that this plan corrected (a run to
  3600 gives means over three trucks; AC-55 here uses a second run to 2400.5 s); Task 56 reads `demand_trace.sha256`
  inside an experiment only through each succeeded replication's artifact `demand-trace.jsonl`; under free flow a rest
  slot that leaves a vehicle in an aisle starves retrieval under the aisle rule (SR-01 with the stock `StayInPlace`
  completes no order).
- **Plan 5:** the plant drawn in Studio (`example_plant` fixture recorded); the viewer's type of a missing replication
  does not declare the failure fields.
- **Next fix round on the plant package (minors left):** the T-06 test cannot detect a swap of the bed's two phases in
  a symmetric truck; the example's failure path has no test; COMP §15 states the free-flow starvation generally where
  only SR-01 was measured; the items of the 5a note.

## Processes

Before and after each batch the controller checked for its own leftover processes; none was left. Other sessions'
processes on bigboss (simulators, a backup, another project's tests) were not touched; their load is given beside each
timing. Every subagent was given the worktree's absolute path, the four-worker limit and bounded runs, and kept its
probes and environments in the git-ignored workspace of the plan (`.superpowers/sdd/2026-12-02-warehouse-3c-trace-kpis-failures/scratch/`,
including the benchmark environments and the gate outputs); that workspace is left in place for the coordinator's check.

## Verified and not verified

Verified on `7a9f9f97` and `f592cf7d` (the code is the same): the gates above; SR-01's order 1 against the hand-derived
chronology with no difference; the observer rule with recorders and collectors on SR-01, SR-02 and SR-03A, and on a
failed run (the final review's probes); replay digests equal to the recording run's, also for a drawn demand; the
collector's signals against the live state after every event of three scenarios (the final review); the two generic
benchmarks; the overhead gate. Not verified: plant runs with vehicles of positive length; the residual deadlocks
under `StandardTrafficPolicy`; CPython 3.12, 3.13 and 3.15 on the final tree; the PyPy race's rate on Linux; the plant
example's blocks in the browser runtime; the platforms and lanes named under Gates.
