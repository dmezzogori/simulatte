# Warehouse release, fix round after the review of stage 5 (plan 3): result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `c83a3579`, executed on bigboss (Apple M4 Pro, CPython
3.14.3) on 2026-12-07 by subagent-driven development under a controller session. Assignment: carry out the findings of
the independent review of stage 5, the plant (`2026-12-02-warehouse-stage-5-review.md`), and the coordinator's rulings
W79 to W87 on them. Implementers: Opus for the generic and view changes (Tasks 3 to 6) and for plan 4 (Task 12), Sonnet
for the documents, tests and routine fixes (Tasks 1, 2, 7 to 11 and the final fix wave); reviewers: Fable for Tasks 2
to 6, Task 12 and the whole round, Sonnet for Tasks 1, 7 to 11 and the scoped re-reviews of Tasks 4, 5, 6, 11, 12 and
the final fix wave. The first-hour walk of the guide was done by a fresh Sonnet subagent. At most two subagents ran at
once, and in total at most four worker processes (`pytest -n 3` for implementers, no test batches for reviewers,
`-n 4` or `--jobs 4` only for the controller's gates with no subagent running). The acceptance record of plan 3,
`2026-12-02-warehouse-3-acceptance.md`, holds the full list of changed expectations in its section "The fix round after
the review of stage 5"; this note summarises it and does not repeat it. 50 commits from `c83a3579` to `913ef9ce`, plus
the commit of this note; all signed by the host key, none with a trailer; no merge, tag or version change. The branch is
pushed once, after this note's commit (`git push origin feature/warehouse`), as the assignment says.

## Items and commits

The item numbers are those of the assignment. W79 to W87 are the coordinator's rulings of 2026-12-07 on Davide's
delegation: W79 the intake's check of D-02 (finding B1), W80 what a policy may read (I2), W81 counts of the fleet
collectors (I3), W82 a standstill made visible (I6), W83 the row queries (T1), W84 the parking and station swap (T2),
W85 the measured deadlock rates (I8), W86 the tie of the oldest open request, W87 M-10 as built.

| Item | Commits | What | Review |
|---|---|---|---|
| 1. The review | `735ed413` | the review committed unchanged as `2026-12-02-warehouse-stage-5-review.md`, with a first line saying that its probe scripts were in `/tmp/sim-s5r/` and were not kept | none needed |
| 2. W79 to W87 in the design | `867e269c`; carried further by the tasks below | rows W79 to W87 in the design's §4 with the ruling file's wording; annotations on W73, W77 and W78; the companion's preface, M-10, G-36, G-38; the guide, skill and `CLAUDE.md` where each applies | Sonnet: clean, 3 minors carried into Task 6 |
| 3. B1 (W79) | `b9d37cea`, `24dba274`, fix `77ebc102` | `check_order` tests `appointment >= issue + k` and `appointment >= issue - deviation`, the forms the generator computes, so a lead equal to `k` no longer fails a float sum; the messages print both sides; boundary tests; the guide's `check_order` demonstration shows the boundary | Fable: approved, 4 minors fixed (the shortfall is at most half a unit in the last place of the appointment, not one ulp; a test that isolates the second constraint) |
| 4. I1 (AC-23) | `70105886`, `2cabed91` | the case runs with `aisle_rule=False`, since F-02 is the rule under test and W77's is a policy's; the earlier record's claim that AC-23 held was wrong and is corrected | Sonnet: approved |
| 5. I2 (W80) | `aa2e2d49`, `252a0c4d`, `2f54fde5`; fix round `8dc775cd`, `e0d43bbc` | the public paths from the view to unreleased demand are closed: `Fleet.coordinator` becomes `Fleet._coordinator` (generic, never shipped), the `listener` of the rack, shipping area and line stand becomes `_listener`, `PlantRules.coordinator` is removed; a test walks every public field of every answer of every query for 77 asks; the guide, D-72 and the skill list what a policy may read and what is out of bounds, among it the environment and rebuilding a stream from `view.config.run.seed` | Fable: 1 important (the seed path), 4 minors, fixed; Sonnet re-review: approved |
| 6. I3 (W81) | `8362f91f`, follow-up `2b6eb8f3` | a count of `FleetKPIs` (`missions`, `charges`) and every KPI of `TrafficKPIs` is 0, never absent, for a window that was observed; `TrafficKPIs` keeps its counts in a dictionary built from its declarations; the guide, API page, skill, `CLAUDE.md`, design §6.6 and the changelog say so | Fable: approved, 4 minors carried into Task 4 and fixed there |
| 7. I4 | `70105886`, `2cabed91` | the chronology's tolerance is fixed in the test at 1e-9 (the fixture's `tolerance` key is removed), the fixture's `source` says that 45 of its 171 events were observed in a run first and derived after; the record's statements that the fixture was never set to a run are corrected. The fixture's `assignment` and `batches` sections and the missions' `sku`, `start_node` and `level` are still not read (Left open) | Sonnet: approved |
| 8. I6 (W82) | `6c7742d5`, fix `01df6a30` | `PlantKPIs` gains `traffic_wait_open_max` and `time_since_last_mission` (companion M-13); the guide's "Failures" says that a standstill is not a failure, with a block that selects the replications to read before averaging; a stuck wait to the horizon is not made a `stalled` failure (listed for the release after) | Fable: approved, 5 minors; Sonnet re-review: approved |
| 9. T1 (W83) | `130795f7`, fix `df996a08` | `PlantView.row_of`, `vehicle_row`, `held_rows` and `PlantCoordinator.row_at`; the example's and the guide's policies keep the row rule for fleets B and C beside the aisle rule; the dock-node deadlock without the row rule is a known limit with two pinned cases (`test_rows.py`); G-34, G-38, F-34 | Fable: 1 important (the guide and the record said that neither rule changes the first run; the aisle rule does), 3 minors, fixed; Sonnet re-review: approved |
| 10. T2 (W84) | `d5eec65b`, `c9a22f65`, `69a454be` | the parking and station swap is pinned under `WaitOnly` (deadlock at 123.1 s for delays of 0, 1 and 2 s, none at 3 s, resolved by the standard policy) and stated as a known limit in the guide, G-35, `CLAUDE.md` and the changelog | Sonnet: approved, 2 minors fixed |
| 11. I7 (the guide's first hour) | `582ce969`, `1385a18c`, `421aa511`, `8360745f`, `9a5ebbd6`, `ae4e29ad`; fix round `15fc61e0`, `2a8eb15d`, `ad3a0939` | D2 to D16 of the review, the names a first policy needs, the two behaviours no document prepared (`ThresholdThenFull(0.2)`, a standstill). Code: `simulatte replay` and `run --reproduce` answer an unknown request id with a message that names the request of an attempt id; the text table of `experiment results` shows each failure's kind and instant and the count by kind; `Missing.error` carries the message of a replication in error; the warm-up mismatch message says what to set in an experiment. Docs: a complete experiment project in the guide (executed by `tests/intralogistics/plant/test_guide.py` from an untracked Git project), the capture rule, the rest slot for charged vehicles, the order of the checks of an `Assign`, signatures, the 0-based and 1-based addresses, `CONTRIBUTING.md`'s section on trying a checkout from another project (`uv run --no-sync`) | Sonnet: approved, 3 minors and 1 follow-up; one fresh first-hour walk (below) gave 15 defects, all fixed in the fix round; Sonnet re-review: approved with 2 wording minors, fixed in the final fix wave |
| 12. I8 (W85) | `867e269c`, `5b6e5ae5` | the claims "0 of 450" are the investigation's seeds and not a property; the measured rates (about 1 in 50 for SR-03A one-hour random demand, 2 of 50 with four vehicles a fleet, 0 of 350 for SR-01, SR-02 and SR-04 as given) are in the design, the companion, the guide, the skill and `CLAUDE.md`; `WaitOnly` stays the reference policy | with items 2 and 14 |
| 13. M1 to M5, M7, M6 | M1 to M3: `70105886`, `2cabed91`; M4 `41a0bf46`; M5 `c9c9e614`, `4c1d635d`; M6 `61288607`, `40aecda9`, `34690d8d`, `e1b7085a`, `82c2d869`; M7 `7ee0c49c`; records `86265d3c`, `d04638cd`, `b3aba1cf` | M1 the lane counts' re-pin is in the record; M2 the loose tolerances are exact or 1e-9; M3 the assertions of AC-18, AC-37 and the third residual are shown able to fail; M4 the guide says how to size again after a change of a sizing input; M5 `validate` returns a G-36 warning for a transverse warehouse under congestion with `cross_aisle_capacity` 1; M7 the design's list of private generic names the plant reads is complete (seven groups). M6: share tables check the shares present beside a missing one (X-11), the T-06 test sees the truck bed's two phases swapped, the example's failure path is tested, the guide lists the three changes that raise no trigger and says nothing checks a managed model's horizon. M6's two other items are not done (Left open) | Sonnet: 1 important (the companion's "errors only" statements for `validate`), 3 minors, fixed; the AC-52 failure below was found at the gate |
| 14. W87 (M-10) | `867e269c`, `6c7742d5` | M-10 as built: one definition of vehicle time, `FleetKPIs` counts the truck bed as service time, `PlantKPIs` splits by mission phase; the design, the companion, the guide and the docstrings of `kpis.py` say so | with item 2 |
| 15. The PyPy race | `1b9f6bf7` | `tests/core/test_kpi.py::test_writer_failure_propagates_on_samples` fails only the samples record (`rtype == RecordType.KPI and b"samples" in payload[:16]`), so the declarations record that a second thread writes no longer fails it | Sonnet: approved |
| 16. Plan 4 | `9504abf2` (W86 in the guide and the companion), `b3c20cc5`, fix `5381e6fb` | plan 4 amended against the code and the review in a section "Amendment of 2026-12-07": W86's stateless key (`view.ready_at(pallet)` for A, `order.assigned_at` for B; at a tie B first, then A by `view.ordinal` and B by `(order.sequence, position)`), W83's row rule from the view's queries, W79's appointment, W85's gates, `StayInPlace`'s corrected reason, one draw per question, a bundleable module for the named policies, the refactoring step and the 2400.5 s run, and the other points of the review's section "Plan 4"; the families of the measurements are defined in a table inside the plan | Fable: 2 important (the gate per family; families defined only in `/tmp`), 9 minors, fixed; Sonnet re-review: approved |
| Final review and fix wave | `0a89ee2b`, `5b6e5ae5`, `a0fe898d`, `913ef9ce` | Fable on `c83a3579..5381e6fb`: ready with fixes, no critical finding; 3 important (the record omitted three tasks' moved expectations; the companion said every count is 0 after a failure before `t_0`; this note) and the minors of its list, fixed (W79's share is measured, the skill and the guide carry W84 and the trigger-less row cases, the aisle rule's reach is in the guide, the changelog and the record's count of changed tests no longer contradict each other) | Sonnet re-review: approved |
| Result note | this commit | | |

## Gates

Run by the controller on bigboss, each bounded by `timeout`, one batch at a time, no subagent running during a gate.
Outputs are in `/tmp/sim-s5fix-gates/` (not kept in the repository).

| Gate | Command | Outcome |
|---|---|---|
| Whole suite with coverage, final code commit `913ef9ce` | `timeout 1800 uv run --all-extras pytest -n 4 -p no:cacheprovider` | `Required test coverage of 99% reached. Total coverage: 99.39%`; `8750 passed, 1 skipped, 12 warnings in 439.13s (0:07:19)`, exit 0; load 4.41 at the start and 5.54 at the end (other sessions, among them an unrelated repository's pytest), so the time is not a timing measure. Output `suite-final.txt` |
| Lint, format, types on `913ef9ce` | `ruff check`, `ruff format --check`, `ty check src` | `All checks passed!`; `677 files already formatted`; `All checks passed!` |
| Whole suite in the middle of the round, `b3c20cc5` | `pytest -n 3` | 1 failed, 8749 passed, 99.39 %, load 3.3 to 5.0: `tests/intralogistics/plant/test_geometry.py::test_no_plant_source_names_a_scenario` (AC-52), because Task 9's G-36 warning in `validation.py` named "the SR-03A deadlock". The task had run only the tests of its own files. Fixed by `4c1d635d` (the warning no longer names a scenario); that test passes in the final run. Output `suite-mid.txt` |
| Traffic safety, 200 worlds (generic evidence after W80 and W81) | `benchmarks/layout_safety.py --worlds 200 --first 100000 --jobs 4` on `b3aba1cf` | exit 0, 167.7 s, load 2.90 to 6.75; 1,200 runs, 1,577,876 events; none raised, none not returned, no violation; failed 181 (`deadlock` 163, `battery_depleted` 18); reservation runs 21,251 waits, 6,016 resolved deadlocks, 925 stuck waits; missions 20,846. Equal count for count to the values of `2026-12-02-warehouse-plan-2-fixes-result.md` (181, 163, 18, 21,251, 6,016, 925, 20,846). Output `layout_safety.txt` |
| Lane stress, 500 worlds | `benchmarks/lane_safety.py --worlds 500 --first 9942000 --jobs 4` on `b3aba1cf` | exit 0, 559.0 s, load 6.75 to 4.50; 1,000 runs, 5,758,542 events, violations 0, every run ended; failed `deadlock` 415 (`WaitOnly` 335, standard 80); missions 10,553 and 28,237; waits for a row 2,170 and 4,046; rows held over 60 s 10 and 2. Equal to plan 2's fix result. Output `lane_safety.txt` |
| The PyPy race, `tests/core/test_kpi.py::test_writer_failure_propagates_on_samples` | 50 serial runs, each under `timeout 120`, in an environment made by `uv sync --dev --python pypy-3.12 --frozen` (PyPy 3.12.15), before and after the change | before: 8 of 50 failed (runs 11, 13, 15, 19, 20, 33, 39, 50), each at `test_kpi.py:735` with `OSError: disk full`; after: 50 of 50 passed. Load 2.8 to 3.4 in both loops (3.20, 3.35, 3.38 at the start of the first). The controller read the logs (50 green passed, 8 red failed). On CPython 3.14 the file passes (25 passed) |
| First-hour walk | a fresh subagent follows `docs/guides/plant.md` literally from an empty directory (checkout installed with `uv pip install --editable`, uv 0.13.13, CPython 3.15.2, simulatte 0.18.0 as the checkout reports it) | about 9 minutes; every simulation command under 45 s; steps 1 to 7 reproduced the guide's numbers (27.7, 61.5 and 42.1 s, trace hash `sha256:8f699a66...`, 0.02 kWh fails at 1036.5 s and 0.03 kWh does not, the free-flow standstill with `time_since_last_mission` 983.5 s); 15 defects (1 blocking: a plain `uv run` replaces the checkout with the release; 8 important; 6 minor), each fixed in the fix round of Task 11 or answered in the report. Report `/tmp/sim-s5fix-firsthour-report.md` |

The overhead gate was not run: the round changed `metrics.py` only in the two collectors, which subscribe to the bus
only when attached (nothing in `src` attaches them by default; Task 3's review checked this), and `Fleet._coordinator`
is a rename; the job-shop workload of the gate runs no intralogistics code (plan 2's fix result). The generic evidence
ran on `b3aba1cf`; after it `src` changed only in `execution/command.py`, `execution/store.py`,
`experiments/results.py`, the docstring of `intralogistics/metrics.py` and the messages of `plant/builder.py` and
`plant/validation.py`, none on the path of those benchmarks, so it was not re-run. SR-01 to SR-04 run under the test
policies in the whole suite; none of their pinned values moved except those under "Changed expectations".

## Changed expectations

Every test whose expectation changed is in the acceptance record's section "The fix round after the review of stage 5",
with its cause and where to find it; in short:

- **W79:** the violation case and the message of `test_check_order` in `test_intake.py` take the new constraint text
  (`appointment >= issue + k`); `support.py` drops the `math.nextafter` loop of `DrawnGenerator.next_order`, so each
  `DrawnDemand` appointment it raised moves by at most half a unit in the last place; one value depends on it and is
  not pinned (`test_trace.py:441`, seed 9950506). The Task 2 report said the loop was dead; that was wrong and the
  report was corrected. No pinned value moved.
- **W80:** the plan 1 tests that read or assign `Fleet.coordinator` use `_coordinator` (twelve lines in seven files and
  `plant/test_round.py:737`, one changed line each); no expectation changed.
- **W81:** in `test_collectors.py`, three plan 1 tests changed
  (`test_a_run_that_fails_reports_its_kpis_up_to_the_failure`, `test_fleet_kpis_without_observations`,
  `test_two_fleets_one_env_scoped`: zeros are now present) and `test_traffic_kpis_absent_with_free_flow` was deleted and
  replaced by a test of the same run with the KPIs at 0.0. The generated fixtures `example_plant.simtrace` (24 traffic
  KPIs gained) and `example_traffic.simtrace` (5 gained) were regenerated; their `.expected.json` files are unchanged
  and Studio's suites pass on both.
- **W82:** three tests in `test_kpis.py` (the clash count 152 to 154, `test_r08_a_failure_inside_the_window`,
  `test_sr01_kpis_equal_the_values_of_the_events`); `example_plant.simtrace` gains the two KPIs.
- **W83:** `test_slot_contract.py::_answers` asks the three new queries; the example's output, the guide's four run
  blocks and the fixtures did not move.
- **`Missing.error`:** `test_store_slots.py` (one pinned replication) and `test_experiment_results.py` (two pinned
  documents) gain `"error": None`.
- **I1, I4, M1, M2:** AC-23 (the vehicles of the A missions and one confirmation instant, 631.9 to 625.3, with the
  rule off); the chronology's tolerance moves from the fixture to the test with no time changed; the lane counts'
earlier re-pin is listed; loose or approximate comparisons in four tests became exact or 1e-9 (`test_k06`, `test_ac45`,
`test_r07` and `test_swap`). Assertions made able to fail (AC-18, AC-37, the third residual) moved nothing. - **Not in
the record:** `tests/intralogistics/plant/test_builder.py::test_a_warm_up_mismatch_raises` now matches the longer
message that says what to set in an experiment (`421aa511`). - **M5:** `validate` returns a warning where it returned
none; no existing test counted problems for that configuration. `ConfirmThenRevoke` moved from `test_failures.py` to
`tests/intralogistics/plant/policies.py`. - No plan 2 test changed; no generic benchmark value moved (above).

## Decisions taken that the assignment did not fix

The controller's rulings, each with its cost if wrong:

- The generic evidence runs once, after the last generic change (W80's rename and W81), in a quiet gap. Cost: a later
  generic change would need a re-run; none followed.
- W79: `actual_arrival` is not clamped. D-01 defines it as `appointment + deviation` and the trace replays it; an
  accepted order may have an `actual_arrival` below its issue by at most half a unit in the last place of the
  appointment, and the truck then arrives at the issue instant. Cost: a one-line change at `coordinator.py:828`.
- W79's design row keeps the review's "about half" wording, annotated with the measurement (637 of 5,951 issues, about a
  tenth; 464 of 1,000 one-hour runs hold at least one, about half), recomputed by a script in `/tmp` with the same
  numbers.
- A run that fails before the warm-up reports `PlantKPIs` counts at 0 and no fleet or traffic counts, since W81 says "of
  a window that was observed"; such a replication is a failure and is out of every mean. Cost: making the counts
  unconditional moves `test_ac34_no_order_due`.
- `blocked_time` is absent over an unobserved window like the counts.
- `time_since_last_mission` is clipped to the window (a mission concluded before the warm-up gives the window's
  length), as every open-activity KPI is. Cost: one line and the pins.
- A C mission holds its row until it concludes (F-34 as written, W83 "as for fleet B"). Cost: B drop-offs into that row
  wait through the C vehicle's loaded travel; plan 4 measures it.
- Plan 4's gates use the reviewer's text: W85's rate applies to the SR-03A families, SR-01 and SR-04 families expect no
  failure, and the survey's parts are each within 5 %. Cost: gate wording only.
- `build_plant` does not surface the G-36 warning (M5 asked for `validate` only); the warning is in `validate`'s result
  and in the sizing report.

Choices of the implementers, small and recorded in their reports:

- M5's warning has a narrower condition than the brief: `cross_aisle_capacity == 1`, congestion on, and a transverse
  warehouse, since nothing measures the reopened deadlock for a longitudinal one. Dropping the third condition widens
  it.
- W80: `Fleet.coordinator` is renamed rather than hidden behind a property (never shipped, reach 11 references in src
  and 11 in tests); `PlantRules.coordinator`, found by the new test's walk, is removed; the environment and the seed are
  documented as out of bounds, since a rename would move every interface of the generic layer. The test covers only the
  links that were closed.
- W82: `traffic_wait_open_max` is 0 when no wait is open; `time_since_last_mission` pools the three mission types. A
  scripted SR-01 plant stands in for the third residual of W71 as the run with a stuck wait to the horizon, since that
  world is not a `Plant`.
- W83: the guide states that two C vehicles can close the cycle and that the numbers depend on the order of service
  (test policies: 0 of 50 with two C vehicles, 8 of 50 with three; nearest pallet: 11 of 50 two-hour runs with six AB
  and 1 of 50 one-hour SR-03A runs).
- Task 11: the experiment project of the guide is checked by a docs test that cuts the guide's text, not by a
  `{ .run }` block (run blocks share no names); the run-block counts are unchanged. A message in `builder.py` changed to
  match the guide. A replication in error shows its message through `Missing.error`.
- Task 12: W86's "by pallet id" and "by order id" are read as the numbers in the ids (`view.ordinal`, `order.sequence`),
  as P4-D12 requires; "one draw per question" is read literally, so a question with no candidate also draws once; the C
  row is released at the `VEHICLE_IDLE` of the conclusion, with the no-queue condition stated; the B request choice is
  defined (retrieval is skipped only when the destination's row is held for every free B vehicle); a random-demand part
  of 200 one-hour SR-03A runs is added to the survey, so that W85's rate is measured where it occurs.

## Left open, and for whom

- **The coordinator:** M6's two items not done. (1) A trigger for a pallet freed by a replacement and for the two aisle
  frees that raise no `AISLE_LEFT`: it needs a ruling on which trigger (a new `PlantTrigger` member or an existing one),
  changes the round's content and the pinned digests, and plan 4's policies would have to listen to it; the guide lists
  the three changes that raise no trigger. (2) A check of a managed model's horizon against `warm_up +
  observation_duration`: the build cannot read the decorator's horizon, so it needs a generic hook (a declared-horizon
  read on the environment); the guide says nothing checks it and that a disagreement shows as `observed_duration` not
  equal to `planned_duration`.
- **The coordinator:** I4's fixture sections that no test reads: `assignment`, `batches`, and the missions' `sku`,
  `start_node` and `level`; the chronology test's mission counts compare the fixture with itself. The ruling did not
  require them. The AC-23 case no longer shows W77's behaviour (rule on); `test_aisles` covers the rule, but no test
  was verified to pin that exact case.
- **The release after 0.19.0:** W82's `stalled` criterion for a stuck wait to the horizon. The measurement it needs
  (the time a stuck wait that clears lasts, against the age of the waits that stay open in runs that stood still) is in
  the design's "Left open"; the first sample is the review's batches (26 of 1,578 runs reported a stuck wait, 9 of them
  with no wait open at the end, none with a wait open over 600 s), counted from records that are not kept.
- **Optional:** `build_plant` does not surface the G-36 warning.
- **Plan 4 (executed by another session, not by this round):** the C mission's row held to its conclusion (above) and
  its cost; the swap's SR-04 battery family under the standard policy (the guide says only that the minimal case is
  resolved); the readings of Task 12 (one draw per question, the C-row release, the B request choice, the survey's
  random part); the review's DrawnDemand runs predate W79, so a comparison with them is by counts. Plan 4's gates, the
  families and the rulings are in its "Amendment of 2026-12-07".
- **The guide:** the first-hour walk did not reproduce two-C deadlocks on SR-01 or on a one-area dock (0 in 25 two-hour
  runs at 200 s, 40 runs at 200 s, 30 runs at 120 s with two C vehicles; 29 of 30 with three), so the guide claims only
  what was measured on SR-03A with the orders of service it names; there is no recipe for an SR-01-like plant with a
  pinned seed. The fixes of the walk were checked by a scoped re-review, not by a second walk.
- **Follow-ups noted by the tasks, not done:** the guide's block that excludes the replications that stood still is run
  by hand once, not by the docs tests; `from_store` and `Coordinator.replay` still raise `KeyError` (handled in the CLI
  only); D2's explanation of the `src` root depends on the importing environment; `examples/intralogistics_traffic.py`
  reads the traffic KPIs with a default of 0.0 that W81 made unnecessary; the skill's API reference lists neither
  `ShippingOrder.requested` nor `expected` (the guide does); `TrafficKPIs` reports every declared count from its own
  counters, so a subclass that feeds a count through `observe` reports 0 (stated in its docstring); plant runs with
  vehicles of positive length remain unverified.
- **Parked cosmetic minors:** the acceptance record's line 232 is 121 columns and its lines 89 to 91 are short; plan 4's
  lines about 71 and 1158 are long; one heading in the guide near line 243 is loose.
- **Davide:** W79 to W87 are the coordinator's rulings on his delegation and his to overturn, as W72 to W78 are.
- **The Studio session (`feature/warehouse-studio`):** the review's section "Plan 5", copied here word for word
  (including its own paragraph numbers and its one long line):

> 1. **The copy of plan 5 in `feature/warehouse` is stale.** `feature/warehouse-studio` is already rebased onto
>    `c83a3579` and moved during this review (`f1205531` to `e618adca` at 03:48: another session works on it). Tasks 62
>    to 68 and 70 are built there; Task 69 is not (no `studio/fixtures/map/plant.json`, no `plant.test.ts`). Review the
>    plan at that branch's tip, not this copy; while this review ran, the Studio session recorded Task 69 as done
>    (Cortex: `f579352a`, then `4cbd0f71`, pushed), which I did not read: check point 2 against those commits (lines 6-8 say "No task is implemented yet"; P11, line 133, names
>    `stand-<i>`, the code has `stand-L<i>`).
> 2. **Task 69, the rack's cells (important; from code and data, not rendered).** The scene centres a cell of width
>    `bay_width` on each aisle node (`studio/packages/scene/src/draw/holders.ts:89-99, 177-192` at `e618adca`). Every
>    Studio fixture has `bay_width` equal to the node pitch. The plant records `bay_width` as
>    `pallet_front + 2 x (side_clearance + upright_thickness)` = 1.2 m, an outline constant (`P/builder.py:689-697`),
>    while SR-01's aisle nodes are 0.9 m apart inside a span (5.6, 6.5, 7.4 and 8.5, 9.4, 10.3): the six cells overlap by
>    0.3 m. Bound a cell by the gaps to its neighbouring nodes in the scene, with a test on the plant frame; changing the
>    recorded constant would move the rack's outline.
> 3. Minor: `line-L1` is 1.0 x 1.0 m at (-1.5, 2.8) and `stand-L1` at (-2.5, 2.8), both beside node `L1`: Task 69's
>    "within its footprint's reach of its bound node" must allow the offset. `CLAUDE.md`'s list of layout kinds omits
>    `production_line` (`P/production.py:252`). `CHANGELOG.md`, `CLAUDE.md`, `skills/simulatte-intralogistics/SKILL.md`
>    and the design are changed on both branches and by plan 4's Tasks 59 and 60: expect the same conflicts again.
> 4. Matching: bundle schema 1.2 and `layered-v3`; the TypeScript reader's kinds include `production_line`; the state
>    fields of rack, staging area, dock, truck and line against the scene's readers; trucks have no placement.
> 5. The viewer's type of a missing replication does not declare the failure fields (`diagnosis` among them), as the 5c
>    note says.

  This round adds to that list for the Studio session: `Missing` now also carries `error`, and the two generated
  fixtures `example_plant.simtrace` and `example_traffic.simtrace` gained KPIs (W81, W82); the viewer's type of a
  missing replication declares neither `error` nor the failure fields.

## Processes

Before and after each batch the controller checked for its own leftover processes; none was left. Other sessions'
processes on bigboss (an unrelated mobile-application repository's tests among them) were not touched; their load is
given beside each timing. Scratch and logs of this round remain outside the repository because the permission system
denied their removal: the PyPy environment and the logs of the 100 loops under `/tmp/sim-s5fix/`, and also
`/tmp/sim-s5fix-gates/`, `/tmp/sim-s5fix-firsthour/` (the walk's project), `/tmp/sim-s5fix-t11/`,
`/tmp/sim-s5fix-firsthour-report.md`, `/tmp/w81-fixtures`, `/tmp/w81-compare.py`, `/tmp/w81-diff.py`, `/tmp/t4_*`,
`/tmp/t6/`, `/tmp/t7/`, `/tmp/m4.py` and `/tmp/steady_probe_w79.py`; `rm -rf /tmp/sim-s5fix` removes the largest. The
reviewer's probes are under `/tmp/sim-s5r/` and were not kept in the repository. A scratch test file that an
implementer could not delete was moved out of the repository by the controller. The per-task reports and the ledger are
in the git-ignored `.superpowers/sdd/plan-3-fix-round/`, left in place.

## Verified and not verified

Verified on `913ef9ce`: the whole suite with its coverage floor, lint, format and types. Verified on `b3aba1cf`: the
two generic benchmarks, equal to plan 2's fix result. Verified on the commits of the tasks, not on the final tree: the
Studio TypeScript suites (after Task 3: trace 405, playback 24, scene 271, export 15, viewer 86; after Task 4: 251 tests
of the trace package's conformance, metadata, viewer and layout-components files), the docs build (`zensical build` and
the link check at `ad3a0939`, Task 11), and the guide's blocks (executed by the docs tests, and by hand for the block
that excludes the replications that stood still); the final fix wave ran `test_docs_run_blocks.py`,
`test_docs_links.py` and `test_collectors.py` (32 passed). The PyPy race was shown on one test, 8 of 50 before and 50 of
50 after, on PyPy 3.12.15 under load 2.8 to 3.4.

Not run: CPython 3.12, 3.13 and 3.15 (the walk used 3.15.2 for the guide only); the whole PyPy lane (only the one
test, 50 times); the browser specs and the packaged-wheel job; the docs build on `913ef9ce`; the native Windows and
macOS execution lanes (this round changed the CLI's text and the store's replication record); `publish.yml`'s
`build-and-test` job by hand (the release procedure asks for it before the merge); the overhead gate (reason above);
the large-fleet run (`benchmarks/large_fleet.py`; W80's rename and W81 are not on its path, but its fingerprint was not
compared). Timings were taken under load from other sessions (suite load 4.4 to 5.5; layout safety 2.9 to 6.8; lane
stress 6.8 to 4.5; the PyPy loops 2.8 to 3.4), so none is a timing measure; the benchmarks' counts do not depend on it.
Not re-measured: the reviewer's rates behind W85 and the SR-04 and SR-03A figures the guide quotes; this round
re-measured only W79's share (the same numbers), the two-C and three-C deadlock rates on SR-03A (seeds 7100 to 7149),
and the dock-node cases it pinned.
