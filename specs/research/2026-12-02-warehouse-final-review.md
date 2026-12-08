The probe scripts of this review were under `/tmp/sim-final/` and were not kept.

# Final review of the whole branch, Simulatte 0.19.0 (warehouse release)

Reviewed: `814bde89..02f4e4a3` of `feature/warehouse` (413 commits), on bigboss, 2026-12-08, in a detached worktree.
Probe scripts and outputs are under `/tmp/sim-final/` (not in the repository).

## Verdict

1. **Ready for its pull request: yes, after one change.** Every local gate passes on `02f4e4a3`. First raise the CI
   lane limit: the suite takes 2,208 s serially here, CI is about 1.6 times slower, the lanes stop at 60 minutes (B1).
2. **Fit to be released as a benchmark's first version: yes, once the "Important before the release" items are done.**
   The generator equals an independent recomputation to the byte, 11 of 11 mutations of the policies' rules fail a
   test, the hand chronology precedes the policies, the survey gate holds on 120 seeds of mine (0 failures), and SR-04
   runs to its horizon on a new seed with the guide's figures.
3. **To change before the release** (no redesign): say that a seed's demand differs between macOS and Linux, not
   between interpreters, and show the demand trace's hash in the results (I1, I2); correct the guide's standstill
   filter, which flags 11 of 50 healthy SR-04 runs (I3); make the line's wait for a pick-up a KPI (I4); make failed
   replications readable in the text results (I5); count reserved places on the map (I6); give the tutorial its
   Studio step (I7); check slot objects at preflight (I8); name the plant in the README, the PyPI page (I10).
4. **Rulings:** keep all of W72 to W90; W82 with its guide filter changed, W88 with the line's wait as a KPI.

Counts: 1 blocking before the pull request, 13 important before the release, 19 that can wait.

## Findings

### Blocking before the pull request

**B1. The CI test lanes will run at their 60-minute limit.** `.github/workflows/ci.yml:18` (`test`, four lanes) and
`:86` (`test-pypy`).
- Evidence: the suite serially with coverage on CPython 3.14.3, as the lane runs it: `9066 passed, 1 skipped, 3
  warnings in 2207.91s (0:36:47)`, load 5.1 to 5.4 beside a three-worker batch (`/tmp/sim-final/gates/
  suite-314-serial.log`). On main at `814bde89` the same lane took `6967 passed ... in 1431.52s` in CI (run
  46880822469), against 883 s locally for the serial suite of the weeks before 0.18.0 (6,168 tests,
  `specs/research/2026-11-27-route-search-reuse-acceptance.md:521`): CI is about 1.6 times slower. That gives about 59
  minutes of tests plus about 2 of set-up for the branch. The lanes vary by up to 1.45 times between runs (the
  workflow's own comment).
- PyPy: 1,878 s locally (stage 6's note; my run with three workers: 729 s, 8931 passed). CI took 36 minutes at
  `814bde89` for a lane that took about 23 here, so about 41 to 50 minutes plus set-up: inside the limit, without
  margin for the 1.45.
- Per-test limits are not the problem: the slow new tests carry their own marks (the slowest, 35.5 s, has
  `timeout(600)`; the legality worlds, 30 s, `timeout(180)`).
- Fix: raise `timeout-minutes` of `test` and `test-pypy` to 120 and rewrite the two comments with these figures; or
  run the lanes with `-n 2` (xdist is in the dev group). `publish.yml:20` has 90 minutes for the same suite plus the
  Studio build: about 65, inside, but not "well inside" as `CLAUDE.md` asks; raise it to 120 in the same commit.

### Important before the release

**I1. A seed's demand differs between macOS and Linux, and the documents name the wrong cause.**
`docs/guides/plant.md:457`, `:469`, `:1138`; `docs/tutorials/plant-warehouse.md` (the note on draws);
`examples/plant_reference.py` (docstring); companion D-04; design W53.
- Evidence (`/tmp/sim-final/p4/xinterp.py`, `xdump.py`, `out/*.json`): the same two configurations (the example's,
  and one with gamma interarrival, triangular lead, uniform deviation and Q 33), 21 seeds of 400 orders each.
  On macOS arm64 the orders are byte-equal on CPython 3.12.8, 3.13.9, 3.14.3, 3.15.2 and PyPy 3.12.15. On Linux
  (glibc 2.36, CPython 3.14.2, arm64 natively and x86_64 under emulation, equal to each other) 3 of the 42 streams
  differ from macOS, and once they differ they share nothing: seed 5 of the example's configuration from order 146
  (`[["1", 6]]` against `[["2", 4], ["9", 2]]`), 250 of the 255 orders from there on. Cause: `math.log` differs in the last
  place for 6 of 6,004 probes between the two maths libraries, and one such difference flips an acceptance inside
  `gammavariate`, after which the stream is out of step. About one divergence per 5,000 orders: rare in a one-hour
  run, likely in an SR-04 run of 880 orders (about one run in six).
- Why it matters: the documents say "one interpreter version and platform" and give the interpreter as the reason
  ("some methods of `random` changed between CPython releases"). A researcher on Linux who reruns a seed that a
  macOS user published will usually get the same orders and sometimes entirely different ones, with nothing telling
  them. Every figure of the guide was measured on macOS arm64.
- Fix: word the three passages by what was measured (equal across the five interpreters on one machine; different
  between macOS and Linux for about 1 stream in 14 of 400 orders); say that a published comparison names its demand
  traces' hashes; see I2 for where a user reads them.
- Not a CI risk today: the whole suite passes on Linux (see Gates), since no pinned seed meets a divergence. A test
  that pins drawn orders on a new seed can fail on CI only.

**I2. An experiment's results do not show that two configurations faced the same demand.**
`src/simulatte/execution/command.py` (`_results_text`), `docs/guides/plant.md:455`, `docs/guides/experiments.md`.
- Evidence (first-day walk, `/tmp/sim-final/firstday/work/s5_traces.out`): the demand trace of each replication has
  the same `sha256` in all four configurations at every index, so the property holds. But neither `experiment
  results` (text or `--json`) nor Studio shows a seed or a hash, and no page says that the trace is at
  `.simulatte/results/<attempt>/artifacts/demand-trace.jsonl` (the guide says "under `env.artifacts_dir`").
- Fix for 0.19.0: document the path and a ten-line check of the hashes by replication index in "Experiments with a
  plant"; publish the hash as a recorded scalar or in the replication's details when the plant has an artifacts
  directory. A column in `results` can follow.

**I3. The guide's standstill filter flags healthy runs of the reference scenario.** `docs/guides/plant.md:1010-1023`
(`stood_still`, `read_first`, `kept`).
- Evidence: in the branch's own survey data, `specs/research/2026-12-02-warehouse-4-data/
  t57-a-sr04-wait-only.jsonl`, 11 of the 50 SR-04 runs are `stood_still`, every one by `time_since_last_mission >=
  600` alone, with `traffic_wait_open_max` 0 and `backlog_past_deadline` 0 (seed 20261130: 11,411 s since the last
  mission, 34 of 34 due orders completed, 87 orders waiting for their release). They are lulls of the demand. The
  same in my rerun of `sr04-shared` (2 of 10) and in 4 of 50 of two SR-01 families. The guide's block removes them
  from `kept` before the mean.
- Why it matters: a user who copies the block drops a fifth of the good replications of SR-04, and a different
  fifth for each policy compared.
- Fix: in the block keep the two rules that involve a wait (`had_stuck_waits and open_wait > 0`, `open_wait >=
  limit`); for `time_since_last_mission` require that work was pending (`orders_incomplete`, `backlog_past_deadline`
  or `yard_wait_open_count` positive) and say that alone it marks a lull, with the 11 of 50. The ruling W82 stands.

**I4. The measure on which W88 was decided is not a KPI.** `src/simulatte/intralogistics/plant/kpis.py` (no line
or stand KPI); `docs/guides/plant.md:920`, `docs/tutorials/plant-warehouse.md:550`.
- Evidence: the guide states W88's cost as the time the production line waits for a pick-up (1,529.3 s against
  865.9 s in SR-01). It is computed only in `benchmarks/plant_deadlock_survey.py`. In my runs it is large and
  varies with the scenario: a share of 0.118 and 0.127 of the window for the two lines of SR-04, 0.247 and 0.394 in
  SR-03A, 0.902 in `sr04x-drawn`. `orders_completed`, the first outcome, is at its ceiling in SR-04 (I13), so this
  is the measure on which mission policies differ there.
- Fix: add to `PlantKPIs` the per-line time a finished pallet stands on its stand, clipped to the window
  (`<line>:pickup_wait_share`, and the mean over lines), as the benchmark computes it from `pallet.created` and the
  `pallet.moved` off the stand; move the benchmark to read it.

**I5. A failed replication is hard to read in the text results, and the pointwise rows then mislead.**
`src/simulatte/execution/command.py:364-394`; `docs/guides/experiments.md:120-124`;
`docs/tutorials/plant-warehouse.md:537`.
- Evidence (`/tmp/sim-final/firstday/out_dispatch2_results.txt`): with one failed replication in each of two
  configurations, `coordinator/orders_due`, which depends on the demand alone, reads 13 (n 10), 12.78 (n 9) and
  12.44 (n 9); the paired rows are right (difference 0, n 9). In the list of replications without a result the
  configuration is an index (`3`, `2`) while every table uses labels; the `errors:` line reads `'my bug on order
  order-6'` for a `KeyError`; `removed_by_failure` is in `--json` only, though the guide says every paired row
  reports it; the paired `missing` column holds indices in the CLI and a count in Studio.
- Fix: print the label and the exception's type name; add `removed_by_failure` to the text paired table; one
  sentence in both documents: with a failed replication compare through the paired rows, since each pointwise row
  is over the replications that configuration completed.

**I6. The map counts a parking area's arrived vehicles only.** `studio/packages/scene/src/map/facilities.ts:74-80`,
`studio/packages/scene/src/map/describe.ts:336-343`; `docs/guides/studio-map.md:40` says the count includes
vehicles on their way.
- Evidence: `tests/fixtures/traces/generated/example_plant.simtrace` from 772 s: `parking-A` has `parked []`,
  `reserved ["A-1"]`, capacity 1 (`/tmp/sim-final/studio/scripts/parking_scan.py`); the viewer shows `parking-A ·
  0 / 1` beside `A-1 · empty → parking-A · moving`. 195 such seconds in that trace. Since 0.19.0 the state is
  `parked` and `reserved` (`src/simulatte/intralogistics/parking.py:25,79,92`). A charging station's `reserved`
  and `queue` are shown nowhere.
- Fix: count `parked + reserved` (or show the reserved apart), add reserved and queued to the station's Overview
  line and detail, with a test on that frame.

**I7. The plant documents have no Studio step, and installing the `studio` extra later strands the experiment.**
`docs/tutorials/plant-warehouse.md:21-35` (step 0 installs the base package); `docs/guides/experiments.md:162`,
`:211-218`; `src/simulatte/execution/runtime.py:80,87`.
- Evidence (first-day walk): after `uv pip install "simulatte[studio] @ <wheel>"`, `simulatte replay <request>`
  of a replication made before answers `Installed runtime changed after preparation`, exit 1, a message that is
  not in the guide's table of reasons and names no package; and the same experiment file, unchanged, ran all 40
  replications again (`reused 0`), where the guide says an unchanged file does not start a second run. The check is
  0.18.0's and is right; the path into it is the tutorial's. Neither the tutorial nor the plant guide says how to
  see a plant run (`simulatte replay`, then `simulatte view <dir>/run.simtrace`).
- Fix: install `simulatte[studio]` in step 0 (or say there that adding a package later changes the identity of
  every replication); add a last step "see the run" to the tutorial; add the message to the table and name what
  changed.

**I8. A slot object that is not a slot passes `build_plant` and fails during the run.**
`src/simulatte/intralogistics/plant/builder.py:122` (`preflight`), `reference.py:579-592` (`_slot`).
- Evidence (`/tmp/sim-final/p4/slotcheck.py`): `plant_controller(missions_ab=NoListens())` and
  `missions_ab=NoListens` (a class) are accepted, and the run ends with `AttributeError: 'NoListens' object has no
  attribute 'listens'`, which names no slot. A reference class is refused with a clear `TypeError`.
- Fix: `preflight` refuses, by slot name, an object without `listens` and `decide` (or `choose` for a helper), and a
  class.

**I9. A helper's invalid answer is reported as "answered None".**
`src/simulatte/intralogistics/coordinator.py:659` (`the slot {slot} answered {item!r}`, with no item for a helper's
failure); the rule texts of `src/simulatte/intralogistics/plant/view.py` (`storage`, `retrieval`).
- Evidence (`/tmp/sim-final/firstday/work/s4_legality.out`): `invalid_decision: the slot retrieval answered None:
  wrong_sku: the retrieval slot answered pallet-18 of 6 for 11`.
- Fix: print the answer, and "SKU 6" and "SKU 11".

**I10. The README, which is the PyPI page, does not name the plant.** `README.md:66-73`, `:103-110`.
- Evidence: the intralogistics section lists pallets, the fleet, slots and traffic, says "Four progressive
  examples" (there are eight) and has no word of the plant warehouse, the demand generator, the reference policies
  or the `studio` extra.
- Fix: a "Plant warehouse" paragraph with a link to the tutorial, the number of examples, the extras.

**I11. The Python reader calls a valid 0.18.0 trace malformed.** `src/simulatte/trace/reader.py:379`.
- Evidence (the Studio reviewer's recording with `simulatte==0.18.0` from PyPI, opened with the wheel):
  `TraceCorrupted: malformed header or initial record: LayoutError("node_ids requires a buffer, parking_area or
  charging_station target (or a kind of 0.19.0) and ids, got a target of kind 'warehouse'")`. The changelog
  documents the refusal; the message suggests a damaged file.
- Fix: say that the trace was written by 0.18.0 with a warehouse, that this version does not read it, and that
  Studio or 0.18.0 opens it.

**I12. The wheel ships `@noble/hashes` without its notice.** `studio/THIRD_PARTY_NOTICES.md` (22 entries, none for
it); `studio/packages/trace/package.json:23`, `studio/packages/trace/src/live.ts:2-3`. Already so in 0.18.0; no
dependency was added by the branch.
- Fix: `node studio/scripts/notices.mjs` and commit.

**I13. The load scenario does not separate policies on service.** Companion §16.4; `docs/guides/plant.md:932`.
- Evidence: SR-04 on my seed 7700001 to `t_1` (`/tmp/sim-final/load/`): 709 of 709 due orders completed, lateness
  0, late share 0, rack occupancy 15.5 of 960 on average; the same under both traffic policies. The three seeds of
  the record are alike (684, 702 and 672 due, none late).
- Why it matters: a policy cannot beat the baseline on the benchmark's first outcome in its load scenario.
- Fix for 0.19.0: one paragraph in "The KPIs" saying on which measures policies differ in SR-04 (mission times, the
  line's wait, vehicle time by state, yard wait, energy) and that service is at its ceiling there. A loaded
  variant (the sizer at utilisation targets near 1) is for the release after.

### Can wait for the release after

- **C1. 123 of the 413 commits carry a `Claude-Session:` trailer** (those of 12-02 to 12-04, `07fbc29a` onward). All
  413 are signed, conventional, by one author, with no merge. The squash-merge keeps them out of `main`; the pull
  request's body must carry none. Delete `feature/warehouse-studio`, `-rebased` and `-final` on the remote after
  the merge.
- **C2. W80 by convention.** Any holder the view returns has a public `env` (`view.areas()[0].env`), and
  `env.rng("demand.deviation")` is the deviation's stream (`/tmp/sim-final/p4/w80walk.py`). The guide lists the
  environment as out of bounds; name `.env` there, and offer the suite's `ast` check as a function a user can run
  on a policy module.
- **C3. `ConstructionRecord.targets` holds fractions** (`"1/3"`, `"1/6"`) where D-49 and the guide say "exact
  decimal text".
- **C4. Pinned draws pass on Linux by the seeds chosen** (I1): note it in `tests/intralogistics/plant/support.py`.
- **C5. `tests/execution/test_preview.py:131` is flaky** (it failed `test (3.13)` on main at `814bde89`:
  `ValueError: invalid literal for int() with base 10: ''`); untouched by the branch.
- **C6. Studio: a vehicle at rest looks like a moving one** (`studio/packages/scene/src/map/vehicles.ts:86-97`).
- **C7. Studio: a 0.18.0 trace opens with its warehouses and orders dropped and nothing said**, and Goods reads "No
  missions under way" beside loaded vehicles; three comments say a warehouse "is drawn as any other glyph"
  (`scene/src/index.ts:89`, `map/model.ts:116`, `map/facilities.ts:17`).
- **C8. Studio: no legend** for pallets, reservations, held floor, fleet stripes (`apps/viewer/src/controller.ts:47`).
- **C9. Studio: the plant at true size** (`plant-true.png`): node ids and chevrons cover the staging cells, `L1` is
  printed inside the line's output square, the parking areas' `P` sits on their corner under `A:park PA`. At the
  fitted zoom the plant reads well, except that `0 / 1` of `parking-A` stands beside the rack's `4 / 24`.
- **C10. Studio: three label rules have no test that fails without them** (`draw/map-labels.ts:199`, `:188`,
  `:358`), nor has the scene's label memory (`scene/src/index.ts:735-750`).
- **C11. Studio: the results panel shows neither `failures_by_kind` nor `removed_by_failure`**
  (`apps/viewer/src/studio-client.ts:46-54`); "Missing pairs (n)" counts replications (`results-table.tsx:92`).
- **C12. Studio: the Overview shows no order** (which order an area holds, its truck, the yard);
  `docs/development/studio.md:51` says it lists "the open orders". The truck reads `4 / 33`, the bed, not the order.
- **C13. `docs/guides/studio-map.md:172`** gives the frame time without "at the fitted zoom"; the plant frame is
  seed 19 of the example, which no document says.
- **C14. First-day minors:** `uv init --bare` writes `requires-python = ">=3.15"` with current uv, so every `uv
  run` of the tutorial warns; the tutorial's experiment command does not say it starts up to four processes
  (`plant-warehouse.md:487-490`); `time_idle` and the other state KPIs are shares and the page has no unit column
  (`intralogistics.md:646`); `lateness_mean` is over completed orders and its interval goes below 0; an edit of an
  included file reruns the baseline; `simulatte view` prints its link block-buffered when piped; every `simulatte
  studio` start runs the model again; the Events panel does not follow the cursor.
- **C15. Known, confirmed:** `docs/guides/intralogistics.md:707` "Six runnable examples"; the design's decision-id
  line stops at W87 and lists the plant drawing under "Left open"; vehicle labels in crowds at true size.
- **C16. A reference table.** The guide gives SR-01 and SR-04 figures in prose. A table of the named policies'
  KPIs per reference scenario, with seeds, platform and trace hashes, is what a user checks an installation against.
- **C17. W82's `stalled` criterion and M6's triggers**, deferred by ruling.
- **C18. `benchmarks/layout_safety.py`:** 163 of 600 reservation runs of the generic random worlds end in an
  unresolved deadlock under `StandardTrafficPolicy`; equal to plan 2's values, and a reminder that "resolved in
  every run" is the plant's result.
- **C19. Publish job margin:** see B1.

## The baseline as a baseline

- The named policies are plain and standard: random and closest-open storage, FIFO, nearest, farthest and random
  retrieval, oldest request with the nearest vehicle, threshold charging, nearest parking, shortest route. None is
  tuned to a reference scenario by a parameter. Two rules come from the plant's traffic and not from the
  literature: one active mission per rack aisle and per staging row. They are what keeps `WaitOnly` alive, they are
  stated, and a user's policy without them must run under `StandardTrafficPolicy`; the guide says so. A comparison
  is fair when both sides run under the same traffic policy: say it in one sentence beside the registry.
- Not artificially weak, with one stated cost: W88 makes the storage vehicle of a one-aisle plant park between
  missions (line wait 0.425 of the hour in SR-01). In SR-04 it costs nothing.
- The KPIs are those a study of fleet control reports: orders and lateness, truck yard wait and dock stay,
  throughput, mission times and distances with the empty part, vehicle time by eight states, traffic waits and
  deadlocks, energy. Missing for a first version: the line's wait (I4), the demand's identity in the results (I2).
  Can wait: percentiles of lateness and of mission time, a count of orders issued, a loaded scenario (I13), a
  reference table (C16).

## The delegated rulings

| Id | Keep? | Evidence |
|---|---|---|
| W72 (aisle zones; `WaitOnly` the reference) | keep | 0 of 120 SR-03A runs on my seeds; `lane_safety` and `layout_safety` equal the earlier values |
| W72 second half, suspended then lifted (W77) | keep | removing the aisle rule from storage or from retrieval fails a test (mutations M1, M2) |
| W73 | keep | the two pinned residuals still deadlock; `sr04x-drawn` fails 4 of 4 with that shape |
| W74 | keep | AC-55's re-run pins the five interrupted rest moves |
| W75 | keep | `StayInPlace` is not in the registry; the guide's reason is the corrected one |
| W76 | keep | `ShippingOrder` has no deviation; `actual_arrival` is None until the truck arrives |
| Studio P1, P2, P5, P11 | keep for 0.19.0 | the fitted plant reads well; the parking count (I6) is a defect, not a drawing decision |
| W71's third residual pinned at its new outcome | keep | suite passes; the text says so |
| SR-01 chronology moved 6.3 s under W72 | keep | order times did not move; fixture cites the rule |
| aisle rule on by default in the test policies | keep | the hand chronology stays an oracle with it off |
| W78 (oldest open request whatever its fleet) | keep | making storage always first fails a test (M7) |
| W75's corrected reason | keep | as built |
| P3-D10, P3-D11 | keep | follow the companion |
| `Missing.diagnosis` | keep | additive; the first-day walk read a failure's rule and slot from it |
| PyPy race fixed, not accepted | keep | PyPy lane: 8931 passed; it failed on main's CI before (run 46842051981) |
| rebased branch under a new name | keep | delete the three leftovers after the merge (C1) |
| label overlaps fixed in the last pass | keep | fixed at the fitted zoom; true size still overprints (known) |
| W79 | keep | `check_order` tests the forms the generator computes; my recomputed trace is accepted |
| W80 | keep | no public path from the view to an order's deviation; `.env` remains one hop away (C2) |
| W81 | keep | the diff is small and right: every count of `TrafficKPIs` comes from one dictionary built from the declarations |
| W82 | keep the ruling, change the filter | 11 of 50 healthy SR-04 runs flagged (I3) |
| W83 | keep | removing the row rule for fleet C fails the dock-deadlock test (M4) |
| W84 | keep | swap: 3 of 3 deadlock under `WaitOnly` at 123.1 s, 0 of 3 under the standard policy |
| W85 | keep | 0 of 60 and 0 of 60 on my seeds, against a gate of 5 % |
| W86 | keep | swapping the tie fails a test (M6); the key is read from the view |
| W87 | keep | one definition, stated in the guide |
| M6's triggers not added | keep | the guide lists them; no named policy depends on them |
| W88 | keep, with I4 | all three reservation mutations fail tests (M5, M8, M9); its cost is not a KPI |
| W88 kept after measurement | keep | SR-04 equal under both readings; my SR-04 seed completes every due order |
| W89 (P4-D5) | keep | follows the companion |
| W90 (rename) | keep | the old name is left only in dated records |

## Plan 4, checked

- **Generator.** `/tmp/sim-final/p4/recompute.py` rebuilds, from the companion's rules and nothing of the
  library's code, the classes, targets, supports, weights, bases, the bisection (sigma 0.38494153156599814 in 27
  steps), the concentrations and the orders of one hour of `examples/plant_reference.py`: profiles equal, 5 orders
  equal, the trace's bytes equal, `sha256:99395afe...4114ce` equal. The example's whole output is equal under
  `PYTHONHASHSEED` 0, 1 and 12345.
- **Policies.** 11 mutations of `reference.py`, each removing one rule, each fails at least one test
  (`/tmp/sim-final/mut/result.txt`): the aisle rule for storage and for retrieval, the row rule for B and for C,
  the reservation and its two refusals, the tie, the order of the queue, the nearest vehicle, the early return.
- **Legality.** A walk of everything the view reaches through public names at an order's issue finds no order with
  its deviation, no demand trace and no stream; it finds the environment (C2).
- **Chronology.** The fixture was committed in `33127a60` (12-07 13:32), before the mission policies (`3e437d74`,
  15:21; `reference.py` at `33127a60` has no mission class), and has not changed since. Its 64 long decimals are
  all tenths plus one or two times the square root of 2.4, as its source says; a run's output would not be.
- **Survey and gate of W85.** Above; also the committed data recounted: 943 runs under the standard policy with no
  failure, 38 failures under `WaitOnly` (30, 4, 1 and 3), as the guide says.
- **The standard policy.** `sr04x-drawn` first 4: 4 of 4 fail under `WaitOnly`, 0 of 4 under the standard policy
  (12.75 deadlocks resolved a run, 503 s a run). `sr04-shared` first 10: 1 of 10 and 0 of 10. The guide's advice
  reproduces.
- **SR-04 under load.** Seed 7700001: completed at 3,196,800 s in 414.9 s (load about 5), 7,525,645 steps, 90 MiB;
  881 orders issued, 809 completed; missions 36.2, 101.9 and 56.7 s; the standard policy gives the same run.

## The fix round of plan 3 and the generic changes

`git diff 80165f90..02f4e4a3 -- src ':!src/simulatte/intralogistics/plant'`: 8 files, 154 lines added, read whole.
W81's counts (`metrics.py`), `no_corridor` (`reservation.py`), `Fleet._coordinator`, `Missing.diagnosis` and
`error`, the replay message for an unknown request: no defect found. The generic evidence is unchanged (Gates).

## The upgrade from 0.18.0

Every name removed from an `__all__` (17 of `simulatte.intralogistics`, 9 events, `OrderEMACollector`) and every
removed public class or function is in the changelog's "Removed" or "Migration"
(`/tmp/sim-final/api/names.py`, `deep.py`); the members of removed classes are not listed one by one, which is
enough. No other package lost a public name. Python 3.11 and `simpy>=4.1.2` are in the table. The API-stability
note is in the README, the tutorial and the guide. Not said: I11's message.

## Hygiene

No word of a paper, a venue, a deadline or a person other than the maintainer in the 127,162 added lines. No
scratch file, probe or generated output outside `specs/research/…-4-data` (13 MB of survey records, not in the
sdist). `CITATION.cff` untouched; `pyproject.toml` at 0.18.0 (only `requires-python`, `simpy` and the lint target
changed); `uv.lock` changed by `requires-python` alone. The sdist has 253 files (no `specs`, `tests`, `docs`), the
wheel 211 files and 1,703,858 bytes with 14 Studio assets, no source map, fixture or screenshot. C1 and I12 are the
exceptions.

## Gates on `02f4e4a3`

Machine: bigboss (Apple M4 Pro, 12 cores), other sessions running; load 3 to 6 throughout, written beside each
timing in `/tmp/sim-final/gates/summary*.txt`.

| Gate | Command | Result |
|---|---|---|
| Lock | `uv lock --check` | exit 0 |
| Lint, format, types | `ruff check src tests`, `ruff check`, `ruff format --check`, `ty check src` | `All checks passed!` each |
| Docs | `zensical build` | `No issues found` |
| Studio | `pnpm typecheck`, `pnpm test`, `pnpm build`, `pnpm test:browser` | exit 0; browser `120 passed (1.9m)` on macOS, where the screenshot comparison does not run |
| Wheel | `package_assets.py`, `uv build`, `installed-smoke.mjs`, `studio-smoke.mjs chromium` | exit 0; `errors: 0` in both |
| Suite, 3.14.3, coverage, `-n 3` | `uv run --all-extras pytest -n 3` | `9066 passed, 1 skipped`, 99.41 %, 770 s |
| Suite, 3.14.3, coverage, serial | CI's command | `9066 passed, 1 skipped, 3 warnings in 2207.91s` |
| Suite, 3.12.8 and 3.13.9, `--no-cov`, `-n 3` | CI's command | `9066 passed, 1 skipped` in 836 s and 807 s |
| Suite, 3.15.2, coverage, `-n 3` | CI's command | `9066 passed, 1 skipped`, 99.41 %, 825 s |
| PyPy 3.12.15 lane, `-n 3` | CI's command | `8931 passed, 24 skipped, 8 warnings in 728.90s` |
| Linux lane (container, arm64, glibc 2.36, 3.14.2, clean clone, no Studio assets) | CI's `test (3.14)` command, `-n 3` | `10 failed, 9052 passed, 5 skipped`, 99.39 %; the 10 are the container's (no `ps`, root) and pass with `procps` and a user: `41 passed` |
| Traffic safety | `layout_safety.py --worlds 200 --first 100000 --jobs 4` | exit 0, 167 s: 1,200 runs, 1,577,876 events, failed 181 (163 and 18), 21,251 waits, 6,016 resolved, 925 stuck, 20,846 missions: equal to the earlier values |
| Lane stress | `lane_safety.py --worlds 500 --first 9942000 --jobs 4` | exit 0, 560 s: 1,000 runs, 5,758,542 events, no violation, 415 deadlocks (335 and 80), 10,553 and 28,237 missions: equal |
| Overhead | CI's `bench` steps, CPython 3.14, mode none | pass, load 3.3 to 4.7: u90 -27.7 % against 0.12.0 and +5.1 % against the stripped copy (limit +12.5 %); u95 -23.9 % and +7.7 % |
| Large fleet, 8 hours | `large_fleet.py --until 28800` | exit 0, load about 3.2: 28,800 s reached in 230.5 s, 2,649,495 events, 8,715 of 8,765 requests completed, pending 0, 64 deadlocks all resolved, 7 stuck waits, utilization 0.751, 173 MB, no failure |

## Likely CI failures on the pull request, most likely first

1. `test (3.14)` and `test (3.15)`, then `test (3.12)` and `(3.13)`: the 60-minute limit (B1).
2. `test (3.13)` or another lane: `tests/execution/test_preview.py::test_blocked_preview_fences_changes_and_cleans_
   worker`, which failed on main's last run (C5); and the replay tests that fail under load.
3. `test (pypy-3.12)`: the 60-minute limit on a slow runner (B1).
4. `trace-ts`: the screenshot comparison on x86_64 for the five new and five regenerated images (300 pixels
   allowed). The seven images of 0.18.0 were also made on arm64 and did compare in CI (`93 passed`, none skipped,
   run 46880822469), so this is less likely than the documents fear.
5. `local execution (windows-latest)`: 463 lines of new tests in `tests/execution` have never run on Windows.
6. `bench`: passes here; CI's runners are noisier. The worst here is +7.7 % against a limit of +12.5 %.
7. `docs.yml` and `publish.yml` (by hand before the merge): pass here; the publish job is near two thirds of its
   limit (B1).

## What I did not check

- CI itself, Windows, the screenshot images on x86_64, `publish.yml`.
- Studio's experiments panels in a live session beyond the first-day screenshots; a full-level SR-04 trace opened
  in Studio; the frame-time bench.
- The demand on Linux beyond 42 streams, and on Windows.
- Plans 1 to 3 as such (reviewed before); SR-02 beyond the suite; the 1,000-world legality benchmark (its 40 worlds
  run in the suite).
- The survey's larger families beyond the samples named above.
