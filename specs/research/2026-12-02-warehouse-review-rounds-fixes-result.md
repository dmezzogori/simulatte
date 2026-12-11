# The warehouse release: result of the fix round after the scoped review of rounds A and B

This round carried out the findings of the scoped review of review rounds A and B (`specs/research/2026-12-02-warehouse-review-rounds-review.md`, committed unchanged) and the coordinator's rulings of 2026-12-11 on them (W102 to W111 in the design's table), on `feature/warehouse` from `47b397a2`, on bigboss (Apple M4 Pro, macOS, arm64, CPython 3.14.3 unless a row says otherwise), on 2026-12-11. The assignment is `/Users/davide/.local/state/simulatte-warehouse/review-rounds-fix.md`; the plan is `plans/2026-12-11-warehouse-review-rounds-fix.md`; the ledger of the controller (every task, review outcome, ruling, deferred minor and gate) and every task report are under `.superpowers/sdd/2026-12-11-warehouse-review-rounds-fix/` (not tracked by the repository, like the evidence of the review).

## How it was done

Subagent-driven development: ten tasks, a fresh implementer and a reviewer for each, and one review of the whole round, with a controller session that wrote no code. At most two subagents ran at once; after the incident below, never two implementers at once. Models, as the ledger records them:

- Opus implemented Studio's fit (Task 1), W96's margin (Task 7) and the realistic plant (Tasks 6 and 8), and also Tasks 3 and 5 (the event layer and W97's refusal and warning; the sizer's warning).
- Sonnet implemented the document, CI, benchmark and rename tasks (2, 4 and 10) and Studio's remaining items (9).
- Fable reviewed Tasks 1, 3, 5, 6, 7 and 8, and the whole round; Sonnet reviewed Tasks 2, 4, 9 and 10.
- Seven tasks needed a fix round after their review (1, 3, 5, 6, 7, 8 and 10; one round each, 1 to 13 findings each); Tasks 2, 4 and 9 were clean at their first review. The whole-round review found four important findings and thirteen minor ones in the text and the tests, and one fix wave answered them.

## The rulings and the tasks

| Ruling (assignment) | State | Task and commits |
|---|---|---|
| 1. B1 and I1: Studio's fit takes no host font, a fitted view is refitted with the legend, the yard's text is never cut after a seek, `plant-fit` regenerated, `ci.yml` uploads Playwright's `test-results` | done; pushed first, and `trace-ts` and `bench` were green on #110 before Task 9 began (run 48703773256, below) | Task 1: `6e83a2f9`, `e12dd42d` (W102) |
| 2. W96's margin as a rule that scales with the plant, chosen by measurement | done, in the form the coordinator's ruling W111 gave it after the measurement stopped: the reference set's `margin_factor` is 1 and its area choice takes the dock with the least committed work | Task 7: `7290a857`, `55b459d3`, `1b37c81c`, `25957d86`, `7dc6f8c8`, `76a2cc4b`, `965e1019`, `7ef6a76a` (W103, W111) |
| 3. B2 and I5: the realistic example by a stated method, measured on ten fresh seeds | done | Tasks 6 and 8: `5a23ccb8`, `974a7d0a`, `acfcff11`, `542d8150`, `6ac72d1c`, `ef83d2bf` (W104, W94) |
| 4. I2, I3, I4, I7 | done | I4 in Task 3: `08e0dd87`, `dfa2b450`; I2, I3 and I7 in Task 10: `0d4d2e37`, `8c4d8691` (W105) |
| 5. I6: the reference table and the realistic-seeds benchmark run on Windows | done, with the limit that three other benchmarks keep `SIGALRM` (below) | Task 4: `76daa4e4`; Task 10: `e4560b86`; final wave: `6422b462`, `935154a2` (W106) |
| 6. I8: the staging utilisation's warning | done, by a measure the review did not name (below) | Task 5: `8534f710`, `b2491f1e`, `3ccd35f3`; Task 8 prints each warning in full (W107) |
| 7. KPI names | done: `orders_completed` is the plain count in the window, `orders_due_completed` the count of the due orders that were completed; no alias | Task 2: `dd351fbe` (W108) |
| 8. From "Can wait", done now | done: the `Coordinator` subclass in debug mode (`84bf541f`); the truck's count and "past appointment" shown only for a late order (`b6eca00b`); W97's refusal (`08e0dd87`, `dfa2b450`, `8b9a9d49`); the CI comments, `CLAUDE.md`'s CI paragraph and the Windows lanes' limit (`affd3722`, `0d4d2e37`, `8c4d8691`); W98's typo (`08e0dd87`); "(G8)" was already gone from the page, so nothing changed | Tasks 3, 9 and 10 (W109) |
| 9. Confirmed as built | done: recorded as W110; the mini example's paragraph after its output is one sentence on the two counts | W110 in `220fa157`; Task 10: `0d4d2e37` |
| 10. The review committed unchanged, with a first line saying its evidence was not kept | done; no version, date, `CITATION.cff` or lock change; nowhere a reason for the Windows requirement | `df163cb2` |

The commits `df163cb2` (the review) and `220fa157` (the plan and the rows W102 to W110) are the controller's. The rest of the 40 commits between `47b397a2` and `fcb89552`:

| Task | What | Commits |
|---|---|---|
| 1 | Studio's fit and refit, the yard's text whole, CI uploads the Playwright results | `6e83a2f9`, `e12dd42d` |
| 2 | the KPI names | `dd351fbe` |
| 3 | `Coordinator` subclass kinds in debug mode; W97's refusal and `BatteryWarning`; `Profiles.automatic`'s text | `84bf541f`, `08e0dd87`, `dfa2b450` |
| 4 | the two benchmarks bounded from the parent, `benchmarks/bounded_runs.py` | `76daa4e4` |
| 5 | S-42 on staging, two new utilisations | `8534f710`, `b2491f1e`, `3ccd35f3` |
| 9 | Studio: the dock's count, the yard's "late", the fit's smaller reserve, two follow-ups of Task 1 | `b6eca00b` |
| 6 | the realistic plant by targets, a rack of nine aisles, then a demand that gives about 20 vehicles, 7 h warm-up | `5a23ccb8`, `974a7d0a`, `acfcff11`, `542d8150` |
| 10 | the watchdog in `bounded_runs.py`, the `any` field, W97's `until` clause, the Studio comment, the Windows lanes, the documents | `e4560b86`, `374c494b`, `8b9a9d49`, `906c0a6c`, `affd3722`, `0d4d2e37`, `8c4d8691` |
| 7 | W103 and W111: the margin factor, the dock rule, the reference table, the documents | `7290a857`, `55b459d3`, `1b37c81c`, `25957d86`, `7dc6f8c8`, `76a2cc4b`, `965e1019`, `7ef6a76a` |
| 8 | the realistic example's page and measurement, the compare script | `6ac72d1c`, `ef83d2bf` |
| final wave | the whole-round review's findings 1 to 14 | `6422b462`, `47a06078`, `935154a2`, `2a9b9abe` |
| controller | the revert of `2a9b9abe` and the changelog line that records the limit | `01301205`, `fcb89552` |

Task 9 ran before Task 6 (it needed only `trace-ts` and `bench` green on Task 1, which they were); the order of the commits above follows the order of the work.

## W103 and W111: the margin

The rule (companion §15, `7290a857`): `start(o) = max(o.release, o.appointment - ((T_B(q) + margin_factor x T_B(q)) + margin))`, `q = o.quantity`, evaluated left to right so that factor 0 and margin 0 give W96's start to the last bit; `margin_factor` is dimensionless and keyword-only, `margin` stays an absolute term in seconds. The choice procedure was the assignment's: the paired difference by seed of the late share and of the mean yard wait, reference policy minus `AssignAtRelease` (`simulatte.statistics.paired`, 95 % t), "within noise" meaning a lower bound at or below 0 for both, the smallest factor of the list within noise in every scenario, then a confirmation on seeds not used for the choice; if no factor of the list did it, stop with the table.

The path, in order:

1. Factors 0, 0.25, 0.5 and 1 on five seeds (5101 to 5105) in SR-01, SR-03A and SR-04. SR-01 and SR-03A are degenerate: no order is late and no truck waits in the yard under any policy on any seed, so every interval is [0, 0]. In SR-04 the yard wait difference was +50.6 s [-0.1, 101.3] (factor 0, within only barely, with one late order), +28.2 s [-2.9, 59.3] (0.25, within), +22.2 s [11.7, 32.6] (0.5, not within) and +2.5 s [-10.2, 15.2] (1, within). The order was not monotone, so five seeds did not separate the factors. The controller ruled that SR-04 and the realistic plant use ten seeds (5101 to 5110) and SR-01 and SR-03A stay at five.
2. Ten seeds. The task stopped, as the rule says: no factor of the list was within noise in every scenario.

| Scenario (seeds) | Factor | Late share | Yard wait difference [95 % CI] | Within | Rack mean / max | Line wait |
|---|---|---|---|---|---|---|
| SR-04 (10) | `AssignAtRelease` | 0 | (mean 70.7 s) | | 14.4 / 219 | 0.119 |
| SR-04 | 0 | 0.0005 [-0.0007, 0.0018] | +34.5 s [11.1, 57.9] | no | 46.5 / 266 | 0.129 |
| SR-04 | 0.25 | 0 | +19.5 s [4.5, 34.5] | no | 39.4 / 250 | 0.127 |
| SR-04 | 0.5 | 0 | +15.2 s [8.2, 22.2] | no | 32.3 / 237 | 0.125 |
| SR-04 | 1 | 0 | +2.9 s [-2.8, 8.6] | yes | 18.8 / 219 | 0.120 |
| SR-04 | 1.5, 2, 3 | 0 | 0 [0, 0] | yes | 14.4 / 219 | 0.119 |
| Realistic (10) | `AssignAtRelease` | 0 | (mean 54.7 s) | | 486.6 / 821 | 0.358 |
| Realistic | 0 | 0.0017 [-0.0008, 0.0042] | +118.4 s [99.7, 137.1] | no | 737.5 / 1001 | 0.401 |
| Realistic | 0.25 | 0 | +91.7 s [65.9, 117.5] | no | 715.4 / 982 | 0.401 |
| Realistic | 0.5 | 0 | +85.0 s [66.2, 103.8] | no | 691.6 / 949 | 0.394 |
| Realistic | 1 | 0 | +69.1 s [48.9, 89.3] | no | 648.3 / 898 | 0.387 |
| Realistic | 1.5 | 0 | +72.6 s [57.6, 87.6] | no | 606.9 / 843 | 0.377 |
| Realistic | 2 | 0 | +51.8 s [30.7, 72.9] | no | 570.6 / 808 | 0.374 |
| Realistic | 3 | 0 | +32.6 s [11.2, 54.0] | no | 520.7 / 805 | 0.362 |

Factor 0 had one late order in SR-04 (one seed) and 2 of 1,241 due in the realistic plant; every other policy and factor had none. In SR-04 a factor of 1.5 or more is `AssignAtRelease` run for run: `T_B(33)` is 3,278 s and `(1 + f) x 3,278` is 8,195 s or more, beyond `k` of 7,200 s, so every start is the release and the rack gain is gone. Commands (macOS arm64, load 1.9 to 8.3 over the batches, the ledger and the Task 7 report give each): `benchmarks/plant_reference_table.py --scenarios SR-04 --seeds 5101 ... 5110 --area-assignments AssignAtRelease AssignAtRetrievalStart:F ... --jobs 3 --limit 900`, and `benchmarks/plant_realistic_seeds.py --seeds 5101 ... 5110 --jobs 4 --limit 1200 --area-assignment NAME`; all runs completed.

3. The cause, by diagnostic runs of seed 5101 (not benchmarks; scripts in `/tmp/w103/`, not kept in the repository). The first hypothesis, that `T_B(q)` underestimates fleet B's retrieval because B serves several orders at once, was refuted: the realised window from assignment to staged was 0.83 to 0.87 of `T_B(q)` in the realistic plant, about 2.3 orders were in retrieval at once under every policy, and no order was staged after its appointment even at factor 1. In SR-04 the margin did what it is for: orders staged after their appointment fell from 19.2 % at factor 0 to 0.7 % at factor 1, the same as `AssignAtRelease`. What the probe found instead: every yard wait in the window was a wait for the dock, and the orders crowded onto the low-index docks, because both policies gave an order the first free area by (dock, area) and the late assignment finds many areas free.

| Realistic, seed 5101 | Trucks waiting (total wait) | Trucks by dock D0 to D5 |
|---|---|---|
| factor 1 | 33 (16,634 s) | 31 / 27 / 23 / 21 / 12 / 6 |
| factor 3 | 24 (12,678 s) | 22 / 21 / 21 / 19 / 19 / 18 |
| `AssignAtRelease` | 14 (4,330 s) | 20 / 20 / 19 / 19 / 21 / 20 |

4. The ruling (W111, decided on 2026-12-11 by the coordinator, on Davide's delegation): the dock imbalance is a defect of the policy, not a cost of holding stock. `AssignAtRetrievalStart` chooses, among the free areas, one of the dock with the least committed work (the orders assigned to its areas and not yet departed, counting the trucks waiting for it; ties by dock order), worded in §15 first and built with a test that fails under first-free; `AssignAtRelease` is not changed; the reference set's factor is 1; the corrected policy is measured at factor 1 on the same ten seeds of SR-04 and the realistic plant and confirmed on ten more, and accepted when its late share is not worse than `AssignAtRelease`'s in both and the realistic yard wait is within noise or its remaining cost is small and stated with its interval; otherwise the work stops with the table and no further rule; W85's gate is checked again under the final policy. It was built as `AssignAtRetrievalStart.area(view, free)` through a new query `PlantView.dock_of(area)` (W80's walk asks it) and `margin_factor` 1.0 by default.
5. Factor 1 with the dock rule, against `AssignAtRelease` on the same seeds (reference set minus `AssignAtRelease`, 95 % t; seeds 5101 to 5110 for the choice and 5211 to 5220 for the confirmation; SR-01 and SR-03A on 5101 to 5105 and 5211 to 5215):

| Scenario, seeds | Late, `AssignAtRelease` / reference set | Yard wait (s), same order | Yard wait difference [95 % CI] | Rack mean / max, same order | Line wait, same order |
|---|---|---|---|---|---|
| SR-04, 5101 to 5110 | 0 / 0 of 1,615 due | 70.7 / 42.0 | -28.7 [-43.2, -14.3] | 14.4 / 219 ; 18.8 / 219 | 0.119 / 0.120 |
| SR-04, 5211 to 5220 | 1 / 1 of 1,701 (seed 5211, under both) | 105.8 / 71.4 | -34.3 [-47.0, -21.7] | 17.3 / 252 ; 21.7 / 250 | 0.127 / 0.128 |
| Realistic, 5101 to 5110 | 0 / 0 of 1,241 | 54.7 / 41.7 | -12.9 [-32.9, 7.1] | 486.6 / 821 ; 647.0 / 904 | 0.358 / 0.388 |
| Realistic, 5211 to 5220 | 0 / 0 of 1,195 | 57.3 / 24.8 | -32.5 [-43.9, -21.1] | 435.5 / 820 ; 610.3 / 891 | 0.329 / 0.359 |
| SR-01, SR-03A | 0 / 0 | 0 / 0 | degenerate | SR-01 1.6 / 6 ; 3.6 / 6, SR-03A 9.7 / 18 ; 11.2 / 18 | 0.259 / 0.248, 0.247 / 0.251 |

Accepted under the ruling: the late share is the same in every scenario, and the yard wait is shorter (within noise on the realistic choice seeds, below 0 on its confirmation seeds and in SR-04). The realistic plant's lines wait for a pick-up about 0.03 of the window longer under the reference set (+0.031 [0.023, 0.038] on the choice seeds and +0.030 [0.024, 0.036] on the confirmation seeds); this is stated in the pages, not explained. Factor 1 was chosen under W103 with the first free area; **factors below 1 were not measured with the dock rule**. `AssignAtRelease` is uneven in SR-04 (the areas of dock 0 are assigned 0.72 and 0.61 of the window against 0.48 and 0.30 for dock 1's, over ten seeds), and pays for it in yard wait; in the realistic plant it spread its trucks evenly on the seed measured.

6. W85's gate under the final policy holds. `benchmarks/plant_deadlock_survey.py --seeds 20261129 9960200:9960400 --jobs 4` (201 runs, 176 s): 0 failed, 0 stood still; `--random 9960400:9960600` (200 runs, 162 s): 0 failed, and one run (seed 9960483) labelled as stood still by the survey's rule, a stuck wait with another wait open for 12.6 s at the end and a mission concluded 0.8 s before it, so not a standstill. `benchmarks/plant_load.py --seeds 20261129 20261130 20261131 --jobs 3` (SR-04 to `t_1`, 376 to 399 s a run): all completed, no failure, no deadlock, no stuck wait; 777, 814 and 762 orders completed, none late; orders staged after their appointment 8, 42 and 22 (`AssignAtRelease` 8, 41, 21; no margin 201, 229, 203); yard wait 37.0, 32.5 and 48.9 s (`AssignAtRelease` 51.5, 59.0, 89.4); rack mean 18.2, 19.2, 19.3 and maximum 123, 138, 173 (`AssignAtRelease` 13.7, 14.7, 15.2 and 119, 134, 166). Load during these runs was 3.4 to 8.2 (other sessions' work); the checks are counts, not timings. The `AssignAtRelease` reruns at that commit gave the means of the earlier commit (SR-04 70.7 s, realistic 54.7 s).
7. The reference table (`benchmarks/plant_reference_table.py --out ...`, 24 runs) was regenerated twice, 272 s and 267 s, and the two outputs are byte-identical. SR-04's yard wait on its three seeds is 44.4, 52.0 and 40.5 s under the reference set against 46.8, 89.0 and 85.4 s under `AssignAtRelease`; the rack holds 19.0 to 22.5 pallets on average against 14.8 to 18.3; no run failed, stood still or had a stuck wait.

## The realistic example

Method (`examples/plant_realistic.py`, the page `docs/examples/intralogistics.md`): the sizer's target utilisations one step of 0.05 below the targets that reproduce the earlier hand counts (those, 0.7, 0.6, 0.45 and docks 0.5, are the nominal values 0.663, 0.591, 0.428 and 0.451 rounded up to the next 0.05): fleet A 0.65, fleet B 0.55, fleet C 0.40, docks 0.45 and lines 0.85 (S-42's threshold; the default of 1 gives three lines at 0.942, warned); `k` of 5 hours given, so that the rack keeps about 1,000 slots (left to the sizer, `k` is 1,663 s, the rack 2 x 2 modules of 120 slots and the plant collapses); a rack of `aspect_ratio` 4 and `search_radius` 0, which gives 4 x 9 modules, 1,080 slots and nine aisles; demand one order every 720 s (exponential), lead time uniform 5 to 6 hours, 33 pallets an order, `arrival_deviation` 0, a warm-up of 7 hours, and the reference set's area assignment by name. The sizer gives 4 lines, 6 docks of 2 staging areas, and fleets A 6, B 8, C 8 (22 vehicles); utilisations lines 0.7064, A 0.5874, B 0.5185, C 0.3781, docks 0.3758, staging 2.2713 (not warned, S-42 never warns on staging from the release), staging from the retrieval start 0.3031 and aisles 0.6567; no warning.

How it was reached (Task 6, tuning seeds 2001 to 2005, under `AssignAtRelease`, a day each, never used again): the targets one step below with the sizer's own rack (5 x 7 modules, seven aisles) gave 25 vehicles and 7 docks; at 10 % more demand seeds 2003 and 2004 were late (79 late of 646 completed of 658 due over 2001 to 2004, 12 orders not completed) with the lines idle 0 to 0.04 of the day and waiting for pick-ups 0.54 to 0.64, so the aisle rule (one active mission per rack aisle) was binding and not the fleets; a fifth line did not help (rejected); nine aisles gave no late order in 733 and 658 due but 27 vehicles, above the band of about 20. The controller ruled that demand is a free input: lowering it to an order every 720 s with `k` of 5 hours gives 22 vehicles on the same targets (0 late of 624 due at base demand and 689 at 10 % more over seeds 2001 to 2005 with the 7-hour warm-up, nine aisles or seven).

Measured on seeds 3001 to 3010, never used before, a day each after the warm-up, both policies, and with 10 % more orders (interarrival 654.5 s), by `benchmarks/plant_realistic_seeds.py --jobs 4 --limit 1200 [--area-assignment AssignAtRelease] [--interarrival 654.5454545454545] --json ...`; the page's tables are the verbatim output of `benchmarks/plant_realistic_compare.py` on those records (the second minus the first, paired by seed, 95 % t). 40 runs, all completed; 109 to 172 s a run with four at once; load 2.6 to 9.9 at the batches' ends (another session's work); the example itself runs in 27 s for 4 hours and its recording block in 36.5 s with a 28.2 MB trace.

| Measure | Reference set | `AssignAtRelease` | Difference [95 % CI] |
|---|---|---|---|
| Late orders, base demand | 0 of 1,169 due | 0 of 1,169 | the same on every seed |
| Late orders, +10 % | 0 of 1,275 due | 0 of 1,275 | the same on every seed |
| Yard wait mean, base (s) | 41.6 over 1,156 trucks, largest 1,481 | 65.3 | -23.7 [-44.5, -3.0] |
| Yard wait mean, +10 % (s) | 46.2 | 59.3 | -13.1 [-28.0, 1.9] (not established) |
| Rack stock mean (pallets, of 1,080 slots), base | 600.7 (553.8 to 661.2), largest 912 | 421.4 | +179.4 [169.7, 189.1] |
| Rack stock mean, +10 % | 648.3, largest 913 | 491.8 | +156.5 [145.4, 167.5] |
| Line pick-up wait (mean of the lines), base | 0.3475 | 0.3194 | +0.0281 [0.0191, 0.0370] |
| Line pick-up wait, +10 % | 0.3931 | 0.3626 | +0.0305 [0.0219, 0.0392] |
| Line idle share (mean of the lines), base | 0.3255 | 0.3523 | -0.0268 [-0.0356, -0.0180] |
| Line idle share, +10 % | 0.2504 | 0.2798 | -0.0294 [-0.0386, -0.0203] |
| Charges in a day, base (A, B, C, mean) | 20.0, 29.4, 15.8 | 18.0, 31.4, 16.4 | +2.0 [1.0, 3.0], -2.0 [-3.1, -0.9], -0.6 [-1.1, -0.1] |

The page's claim is the table's: no late order on these seeds, a shorter yard wait that at 10 % more demand is not established, more stock in the rack, lines that wait about 0.03 of the day longer for a pick-up. It is one plant on one platform; the page says so and that the draws are equal across CPython 3.12 to 3.15 and PyPy on one platform, not across platforms (W91). It shows the three lines that record a run for Studio (`TraceRecorder` before `build_plant`, `env.close()` after the run, `simulatte view`), the example prints each sizer warning in full, and a test runs the page's block with its three lines added.

## Expectations of existing tests, pins, digests, fixtures and stored images that moved

Each with its cause. Where a task moved a value twice, the first and last values are given.

| What | Before, after | Cause |
|---|---|---|
| `tests/fixtures/traces/generated/example_plant.simtrace` | sha256 `98f53701...` to `7a4430fc...` (20 bytes shorter); `example_plant.expected.json` unchanged | the recorded KPI set has the new key names (Task 2); the sha256 of all 36 files of `generated/` and `frozen/` was compared, and `generate.py`'s rewrites of four unrelated fixtures were restored |
| `studio/browser/map.spec.ts-snapshots/plant-fit-chromium-linux.png` | `db705575...` to `00fd8e0a...` (Task 1) to `1ccb518a...` (Task 9), arm64 container, the other twelve images byte-identical both times | the fit keeps room for the widest yard text by an estimate, then for the shorter `99 late` text, so the plant is fitted at 15.4 and then 17.03 px/m at 1200 x 500 (it was 164 px of right margin, then about 330, then 243) |
| `map-labels.test.ts` sweep bounds, and parking-A's count at the fit | changes 26 / 15 to 33 / 21 to 30 / 20 (without and with memory), short stays 7 / 1 to 8 / 2 to 7 / 1; parking-A's count shown, then hidden, then shown | the fitted scale moved with the reserve |
| `shipping.test.ts`, `legend.test.ts`, the viewer's `overview-panel-dom.test.ts`, `map.spec.ts`'s Overview test | the yard's wording `past appointment` to `late`, the field `pastAppointment` to `late`, `overdue` to `lateTrucks`; the widest-text canvas filter 660 to 487 px | W109 (Task 9) |
| The tutorial's two experiment tables and the KPI rows everywhere | `orders_completed` to `orders_due_completed`; the KPI column one character wider | W108 (Task 2); no pin changed value, the test reads were renamed (`test_kpis`, `test_chronology`, `test_determinism`, `test_guide`, `test_failures`, `test_registry`, `test_plant_benchmarks`, `test_examples`, `test_docs_run_blocks`) |
| `test_sizing.py`: `test_sr01_worked_sizing`, `test_sizing_carries_the_non_errors_of_validate_into_its_warnings`, `test_sr04_nominal_values`, `test_distinct_parameters_per_fleet_with_mixed_counts`, the W99 tests, the S-42 warning tests | SR-01's `utilizations` gains `staging_from_retrieval` 563/1200 and `aisles` 1101/2000, its warnings `[("S-42", "utilizations.staging", "1.246")]` become none; SR-04 gains 52679/216000 and 5291/19200; `SR01_SIZING` gains `t_aisle_B` 1441/60 and `n_aisles` 1 (`test_generator.py` reuses it); the boundary test uses aisles 1101/2000 instead of staging 623/500; four new tests for the reference configurations, the staging value, the collapsing variant and the lower bound | W107 (Task 5): staging from the release is reported and never warned, the two new utilisations are warned at 0.85 |
| `tests/test_docs_run_blocks.py`, the realistic block | first output line `sizer, S-42: utilizations.staging = 2.2255`, then `utilizations.aisles = 13431/14000`, then `sizer: no warning`; `1050 rack slots ... {'A': 6, 'B': 8, 'C': 8}` to `1080 rack slots, 4 lines, 6 docks, vehicles {'A': 6, 'B': 8, 'C': 8}`; the end time `t = 32400 s` to `39600 s`; the area assignment's `margin == 900` to `(margin_factor, margin) == (1, 0)` | W107, then the new method (Task 6: 7 h warm-up) and the reference set by name (Task 8) |
| `tests/intralogistics/test_examples.py` and the examples page's `plant_warehouse` output | `Nominal utilisation: ... staging 1.25` gains `staging_from_retrieval 0.47, aisles 0.55` | W107 |
| `test_plant_realistic_seeds_runs_the_example_on_one_seed` and the screening labels | runs both variant flags; its hours 1 to 2 (`acfcff11`) and back to 1 (`542d8150`); `out of the screening seeds 1, 2, 3, 4, 6` to `2001 to 2005, 5101 to 5110, 5211 to 5220` (default) and `1 to 4, 6` (explicit) | the benchmark's variants, defaults and range labels (Tasks 6 and 8) |
| `test_plant_benchmarks.py`: the two `win32` skips, the cut-run tests, `test_the_area_assignment_options_take_a_factor`, the reference table's format test (a rack column) | skips removed; cut tests added; the table gains the column "Rack stock mean / max (pallets)" | W106 and W103 (Tasks 4 and 7) |
| `test_retrieval_start.py::test_the_rack_holds_stock_in_g7s_truckload_plant` | named policy (factor 0, first free): maximum 17, mean 5.25 against 6 and 1.39, none late; named policy at factor 1: maximum 6, mean 1.24, 0 late (it decides as `AssignAtRelease` there, because `2 x T_B(33)` reaches back past `k` of 1,660 s); the test now asserts W96's stock with an explicit `margin_factor=0`, that the named window reaches back past `k`, and that the named late share is at most `AssignAtRelease`'s plus 0.2 (W96's old bound at factor 0 no longer held, 0.25; the slack was put back for one run of drawn demand) | W103 and W111 (Task 7) |
| W96's hand-view tests | name `margin_factor=0` explicitly; the type and value tests run over both parameters; a hand-view test of the factor (q 6, `N_B` 2, factor 0.5: start 715 s, 705 s with margin 10; q 3: 857.5 s) is new; `AssignAtRetrievalStart(900)` raises `TypeError` (keyword-only) | W103 (Task 7 and its fix round) |
| `test_registry.py`: the registry name's parameters | assert (1.0, 0.0); new tests of the refusal, the warning and `Profiles.automatic` | W103; W97, W105 and W98 (Task 3) |
| `test_slot_contract.py`'s W80 walk | asks `PlantView.dock_of` and asserts every public view name is asked | the new query (W111) |
| `plant_mini.py`'s output in the guide and the examples page (`test_the_plant_guides_first_plant_runs_and_records_its_trace`) | fleet A utilisation 0.23 to 0.17, fleet B 0.35 to 0.37 | the reference set's area assignment (Task 7) |
| `plant_reference.py`'s output on the page and in the tutorial | A missions 26 concluded (28.5 s) to 25 (27.1 s); B missions 18 (57.2 s) to 24 (56.1 s); C and the trace hash `sha256:99395afe...` unchanged | the reference set's area assignment (Task 7 fix round) |
| `plant_user_policy.py`'s table, the tutorial's step 7 and the examples page | mean lateness 29.4 / 13.0 s to 11.3 / 10.9 s; A missions 126 / 126 to 126 / 127; B 108 / 110 to 110 / 111; A time 29.7 / 29.2 to 29.0 / 28.7 s; B time 53.7 / 53.2 to 53.6 / 53.6 s; C time 42.8 / 42.5 to 42.4 / 42.3 s; B distance 22.4 / 22.3 to 22.6 / 22.6; rack mean 10.9 / 10.3 to 8.4 / 8.4; "differ by 16.4 s" to 0.4 s; the label "due orders completed" | the reference set (Task 7) and W108 (final wave) |
| The tutorial's step 8 experiment | run id `8a9a64d8...` to `095b2a27...`; both tables replaced; the bullet now says that with the margin step 8 establishes no rise (FifoPallet +0.08 s [-0.34, 0.51], NearestPallet +1.02 s [-1.19, 3.24], LowestLevelPallet +0.53 s [-1.14, 2.20], 3 of 10 replications differing, reference set minus `AssignAtRelease`), and keeps the no-margin rise as measured with `margin_factor` 0 | Task 8 and its fix round; the final wave's heading |
| The guide's reference table | the `AssignAtRetrievalStart` rows of every scenario; the `AssignAtRelease` rows unchanged | W103 and W111 (Task 7) |
| The benchmark tests of the two Windows benchmarks | a run cut at its limit now has no figures (what it had computed is lost with its process); a run past the step cap keeps them | W106 (Task 4); behaviour change stated in the docstrings and the guide |
| `test_no_plant_source_names_a_scenario` | failed at the interim suite because `sizing.py` and `reference.py` wrote `SR-0`; the texts were reworded ("in the first reference scenario", "in the reference scenarios and the realistic plant") and the guard is unchanged | Task 10 fix round (`8c4d8691`) |

**What did not move.** The hand-derived chronologies and the pinned runs name `AssignAtRelease` and were not touched: SR-01's chronology of its first order, `test_determinism.py`'s and `test_named_scenarios.py`'s digests, and the regressions that pin a run. No report of the round lists a digest, a trace catalog or a layout hash that moved: the catalog's sha256 (`1cd806b9f338a1fb30528d032ead9ca700dd4d853bba9950fab33d6d3a88ba37`) is the same before and after the debug-mode change, no layout hash, bundle or fixture moved with the final wave's layout change, and the other twelve stored images and the map frames are byte-identical. Only plant runs under the reference set's area assignment changed, and only through W103 and W111.

## Decisions the plan did not fix

Each line of the controller's ledger that records a ruling, with what it costs if wrong, then the coordinator's ruling W111.

1. Task 1's cost, accepted for W102. The fit's reserve for the widest yard text grew the plant's right margin from about 164 to about 330 px, so the plant is fitted at 15.4 px/m, one count is hidden at the fit and the label sweep's pins moved; the ruling is that independence from fonts is the point, and Task 9's shorter wording should shrink it (it did: 243 px and 17.03 px/m). Cost if wrong: a smaller plant at the fit than a measured reserve would give.
2. Task 2: the design rows W100, W101 and W108 keep the old name `orders_completed_in_window` (they are historical decisions, and W108 names it on purpose). Cost if wrong: none; a grep of the old name outside `specs/research/` and `plans/` finds only those rows.
3. Task 3: Minors 2 to 7 of its review (the warning's non-strict "least `E_max`" wording, the guide's order of seed and time, the warning raised after the build against an error filter, a base kind's touch accepted when the subclass schema lacks the field, a kind overwritten, the refusal clause that a size that only passes is not a size to run at) were fixed in the round because they were wrong statements or gaps of code the task added; Minor 8 (the layout's non-placeable kinds by name) was deferred. The ledger states no cost; if wrong, a few unrequested lines.
4. Task 4: the plan's line numbers (40, 87, 253, 326) were the controller's error: they are the tests of `plant_policy_safety.py`, `plant_deadlock_survey.py` and `plant_load.py`, which keep `SIGALRM`; I6 and W106 cover the two named benchmarks only. Cost: three other benchmarks stay POSIX only (see "Left open").
5. Task 5: the aisle measure (the nominal utilisation of the rack aisles) is within W107, "a threshold or a measure ... decided with the companion", because it is what predicts the collapsing variant. Cost if wrong: one more warning name to drop.
6. Task 6: the example's demand is a free input and is lowered, with `k` raised to keep about 1,000 slots and the aisles' headroom at or below about 0.8, so that the same one-step-below targets give 20 to 23 vehicles, since W104's fixed points are the method and about 1,000 slots and about 20 vehicles (the plan's "+10 % must survive" over-read the ruling, which asks only to report it). Cost if wrong: one more measurement round; a plant less loaded than the old 22-vehicle one.
7. Task 7: the margin is chosen on ten seeds (5101 to 5110) in SR-04 and the realistic plant, SR-01 and SR-03A staying at five because they are degenerate, since five seeds do not separate the factors; if factor 0 had still been within noise everywhere the task would have stopped and asked. Cost: about an hour more of SR-04 runs.
8. The whole-round review: one fix wave with Important 1 to 4 and Minors 5 to 14 except the result-note line, which is the controller's; Minors 15 to 17 are known or watch items (one already disclosed, one the controller's, one a watch of CI). Cost if wrong: one more small wave.
9. The final re-review found that item 14 (`2a9b9abe`, a layout rule by the kind's bases) broke an invariant of the layout: placement would depend on the classes a process had imported, and the execution coordinator resolves a layout without the model. The controller reverted it (`01301205`, a mechanical revert) and listed the limit in the changelog's known limits (`fcb89552`): a rule independent of the process needs the bases in the bundle, a schema change. Cost if wrong: a `Coordinator` subclass with a kind of its own stays placeable in 0.19.0, with a 1 x 1 m footprint where a file or code layer places it.
10. Parked, no second wave: the compare script prints "0 on every seed" when every late count is absent (cosmetic, no page row affected); the guide's "its 14 due orders" at line 289 belongs to the mini run and a reader may conflate the two runs (minor wording left; cost: that confusion).
11. W111, the coordinator's ruling of 2026-12-11, recorded in the design's table: the dock rule, the reference factor 1, the measurement and the acceptance rule, W85's gate (above). Cost if wrong: the reference set's area choice is a rule `AssignAtRelease` does not use, which is why the hand chronologies do not pin it; and factor 1 was chosen with the first free area, so a smaller factor with the dock rule could keep more stock and is not measured.

Choices the plan left to the tasks, each recorded in its design row: `BatteryWarning` as a `UserWarning` subclass raised before the build when the derived reserve exceeds half of `until` (the sizer's mechanism returns a report and `build_plant` returns a plant; half is the point above which the working band is smaller than the reserve and below the smallest measured deadlocking reserve, 0.79; it also warns at 0.06 kWh in the realistic plant, whose runs completed, which the guide says); debug mode inherits the touches of a base kind (`simulatte.entities.base_kinds`) so that the catalog bytes do not move; `Profiles.automatic` refuses a keyword that is no field and `profile_mode`, naming itself (an interpretation: the string `Profiles.__init__` is what Python printed for a bad keyword); the two new utilisations `staging_from_retrieval` (a lower bound) and `aisles`; `margin_factor` and `margin` keyword-only; `PlantView.dock_of`; `benchmarks/bounded_runs.py` as the parent's bound (a `spawn` process per run, a child that ends with its parent through a watchdog thread); the Windows lanes' limit stays 90 minutes: the longest measured part, `plant-layout-docs` on 3.12 at 58 min 43 s (run 48638571956), times 1.45 is 85.1, rounded up to 5 minutes.

## The incident

Task 5's fix round and Task 9 ran in parallel and shared the git index. Task 9's staged Studio files went into Task 5's commit `f93ade1c` (after a first commit `6db0edfb` had swept in Task 9's rewrite of the W109 row, and an amend had committed everything staged), and Task 9's own commit of the W109 row (`ac7582b3`) was dropped from the branch. Repair: Task 5's fixer reset softly to `8534f710`, which kept the index and the tree, and committed only its five paths with `git commit -- <paths>` (`b2491f1e`), with the design file briefly set to its own change and then restored to Task 9's copy, checked byte-identical with `cmp`; Task 9's twenty files were staged again as they were. The controller then committed Task 9's work as `b6eca00b` and Task 5's round-1 changelog hunk as `3ccd35f3`. `6db0edfb` and `f93ade1c` are unreferenced and nothing had been pushed. The rule kept afterwards: never two implementers at once, a reviewer overlapping the next implementer only when their files are disjoint, and every commit staged by explicit path.

Two untracked files are on disk and no session may delete them, since the permission system refuses it:

- `tests/execution/test_tmp_race_before.py`, a scratch file of an earlier round (committed by mistake and untracked in a commit of its own). Every full pytest run passes `--ignore` for it.
- `studio/packages/scene/test/tmp-probe.test.ts`, a probe of the yard's reach that Task 9 made and could not remove. It prints the reach and passes, is not committed, and vitest counts it: scene's 496 tests include it.

## Gates

All on bigboss, CPython 3.14.3, with the whole-suite command of the assignment, `uv run --all-extras pytest -n 4 --ignore tests/execution/test_tmp_race_before.py` (logs under `/tmp/sim-fix/`, not kept in the repository). Load is `uptime`'s 1-minute figure.

| Gate | Commit | Outcome | Load |
|---|---|---|---|
| Suite after Task 3 | `08e0dd87` | `9168 passed, 1 skipped, 12 warnings in 660.29s`, coverage 99.41 % | 2.09 to 2.44 |
| Interim suite | `0d4d2e37` | 1 failed, 9202 passed, 1 skipped, 99.41 %, 664.20 s: `test_geometry.py::test_no_plant_source_names_a_scenario` (`SR-0` written in `sizing.py` and `reference.py`); fixed in `8c4d8691` by rewording | about 4 |
| Suite after Task 8 | `7ef6a76a` | `9208 passed, 1 skipped, 12 warnings in 690.48s`, 99.41 % | 3.6 to 4.6 |
| Final suite | `fcb89552` (the code of `01301205`; `fcb89552` adds a changelog line) | `9211 passed, 1 skipped, 12 warnings in 683.25s`, `Total coverage: 99.41%` | 2.2 to 3.8 |
| PyPy lane (`uv run --python pypy-3.12 pytest tests/core tests/execution tests/intralogistics tests/layout -n 4`, a separate environment) | `fcb89552` | `9067 passed, 24 skipped, 8 warnings in 564.55s` | 2.0 to 3.9 |
| Lock | `fcb89552` | `uv lock --check`: 79 packages | |
| Lint, format, types (`ruff check`, `ruff format --check` on `src tests benchmarks examples docs`, `ty check src`) | `fcb89552`, run for this note (every task and fix round ran them before each commit) | `All checks passed!`, `600 files already formatted`, `All checks passed!` | 1.53 |
| Docs (`zensical build`) | `fcb89552` | `No issues found` | |
| Studio, from `studio/`: `pnpm typecheck`, `pnpm build`, `pnpm test`, `pnpm test:browser` | `2a9b9abe` (the revert and the changelog line after it touched Python and the changelog only) | typecheck and build clean; trace 405, playback 24, scene 496 (22 files, including the untracked probe), export 15, viewer 98; `test:browser` 141 passed in 2.2 min on macOS | 2.2 to 2.7 |
| Map shots, arm64 Playwright container by the recipe (`--platform linux/arm64`), comparison only | `2a9b9abe` | 24 passed, the 13 `map shot` tests compared and none skipped | |
| Wheel (`package_assets.py`, `uv build --wheel`, a fresh Python 3.14 environment with the wheel's `[studio]`, `installed-smoke.mjs`, `studio-smoke.mjs`) | `fcb89552` | 212 files, 15 Studio assets, `plant/scenarios.py` present, no test or benchmark file; `"errors":0` in the installed smoke (every checked field true) and in the studio smoke for chromium, firefox and webkit (`automaticRun` false by design) | |
| Overhead gate, as CI's `bench` job (`run.py --mode none --warmup 1 --repeat 5 --processes 3`, workloads `jobshop10-u90-5k` and `jobshop10-u95-5k`, against 0.12.0 and a stripped copy) | `fcb89552` | u90: released -24.8 % (limit +5.0 %), stripped +8.6 % (limit +12.5 %); u95: -23.2 % and +8.0 %; all pass | 1.5 to 2.1 |

CI evidence so far, on pull request #110:

- Run 48703773256 on `e12dd42d` (Task 1's last commit, pushed first as ruling 1 asks): `trace-ts` succeeded, and `bench` on 3.14 and PyPy succeeded; `trace-ts` runs the browser acceptance, so the arm64-made `plant-fit` image of Task 1 compared within tolerance on CI's x86_64 Chromium. Its `release-windows` jobs also completed.
- Run 48780211650 on `ef83d2bf` (pushed for interim evidence): every lane passed that had ended when this was amended (`trace-ts`, both `bench` jobs, the four `execution-native` lanes, the six Windows lanes, `test (3.12)`, `test (3.15)` and PyPy); `test (3.13)` and `test (3.14)` were still running.
- Run 48789752750 on `b523ad13` (this note as first committed): `local execution (windows-latest, Python 3.15)` failed `tests/execution/test_preview.py::test_blocked_preview_fences_changes_and_cleans_worker[timeout]` (`assert marker.exists()`, 1 failed, 1008 passed): the case's preview timed out after 2 s before the worker, slow to start on the runner, wrote its marker, so the wait loop ended early. The test is not this round's and passed on the two runs before. `7f577369` gives that case 8 s and the waits 20 s (10 passed locally; the whole suite with coverage on `7f577369`: `9211 passed, 1 skipped, 12 warnings in 700.72s`, 99.41 %, load 2.6 at the start, 3.1 at the end); the run on this note's amended commit is read after the push and reported in the handoff.
- The run on this note's commit is read after the push and reported in the handoff; a note cannot state the CI of its own commit. The stored image `plant-fit` moved once more in Task 9 (`1ccb518a...`, after the run above); its CI comparison is the run on `ef83d2bf` or a later one.

## Left open, and for whom

**The review's "Can wait" items not done in this round** (the coordinator decides whether any belongs to 0.19.0; none is in the changelog unless said):

- W96: `reference.py`'s unreachable `N_B` refusal and the test docstring that says otherwise (not in the changelog).
- W97: the tests do not guard the factor 4 (only the pinned 0.0258 does), and no `WaitOnly` run asserts the named `EnergyAware` (not in the changelog).
- W98: "SR-03A-D" reads as a range; the scenario guard is name-based and bypassable and the design row overstates it (not in the changelog).
- W100: the committed TypeScript fixture never has a non-empty yard at a check cursor; `test_determinism.py` asserts four event types and not every domain event; four unrelated trace fixtures have stale catalog headers (not in the changelog).
- CI and documents: `execution-native` has no Windows 3.12 lane (the comment in `ci.yml` says it runs 3.14 and 3.15 on Windows); the sentences on a checkout reporting 0.18.0 go at the version bump; the "untested in 0.17" strings, which the review marks as not the rounds'.
- In the changelog's known limits (so a user meets them): the aisle rule's count of a vehicle on a cross-aisle node, the first question's 2.5 s and the instance that cannot be pickled, `initial_charge=0.01`, two X-04 messages, six limits of Studio's map (a label over the trailer's fill, late staging areas at the fitted zoom, the yard not clickable, the Orders list sorted by id, the legend's omissions, the offline player's empty-KPIs box), the Ctrl-C traceback of `simulatte view`, 10 and 22 exports with no API directive (counted by a script over `__all__` against the `:::` directives; the same script also finds names missing in `simulatte` (11), `simulatte.experiments` (12), `simulatte.statistics` (7), `simulatte.events` (11), `simulatte.trace` (4), `simulatte.entities` (5) and `simulatte.policies` (1), which the review did not list and the changelog does not), and, from the final wave, the `Coordinator` subclass of a kind of its own being placeable.

**Deferred minors of the tasks** (known limits or follow-ups; the ledger lists them, and the final review triaged three further minors, 15 to 17, as known or watch items):

- Studio: `ci.yml`'s `if: failure()` skips the Playwright upload on a cancelled run; `viewer.spec.ts` assumes a device pixel ratio of 1; the dock's detail still says `Truck T1: 4 of 6 loaded` (the bed) beside `Order at it: ... loaded 4 / 5`; the guide's frame-time figures "at the fitted zoom" predate the new fit and are qualified as the first plant's, not measured again; the stale-mark drop (b) is untested because the viewer offers no toggle that does not resize the host; a yard of 100 or more trucks or a canvas under about 487 px can still cut the yard's text (both in the changelog and `CLAUDE.md`).
- Benchmarks: a reference-table run cut mid-run loses its partial figures and `STARTUP` defaults to 300 s; the old survey records under `specs/research/` keep the old KPI key (historical); `plant_policy_safety.py:170` still prints "orders completed" for the due count.
- The sizer: SR-03A sized for one dock and one area is warned on `staging_from_retrieval` at 1.042, which is nominal arithmetic and was not run; `aisles` leaves out the B vehicle's way out of the aisle, the A vehicle's stay in it and the moves that cross an aisle (in the companion and the changelog).
- The page's claims that are one sample: step 7 of the tutorial (one run of each policy), the realistic plant's first truck at 6.8 h (seed 1), the realistic plant's lines waiting 0.03 longer (stated, not explained).

**Benchmarks that still need `SIGALRM`, so run on POSIX only:** `plant_policy_safety.py`, `plant_deadlock_survey.py` and `plant_load.py` (the three that the plan's line numbers pointed at), and `layout_safety.py` and `lane_safety.py`, which the changelog also lists. The tutorial's step 10 commands use the survey and are POSIX only. Moving them is a separate task.

**Not measured.** Factors below 1 with the dock rule. The 1,000 legality worlds of `plant_policy_safety.py` under the final policy: the legality figures are labelled "no margin, the first free area (W96 as first built), not run again under W103 and W111" in the guide, `CLAUDE.md`, the changelog and the companion. The review's figures over 300 fresh worlds (2 of 66 and 3 of 66 `WaitOnly` deadlocks under `AssignAtRelease` and `AssignAtRetrievalStart`, 0 of 82 under the standard policy) come from the review's driver script and are given with `plant_policy_safety.py --area-assignment NAME` as the equivalent command, which this round did not run.

## What was verified and what was not

Verified: the gates above on the final code; each task's diff by its reviewer; the whole round by one review and the fix wave by a re-review (13 of 14 items addressed, the fourteenth reverted); every figure of the realistic example's page from records of runs this round made (the page's tables are the compare script's output, byte-identical when re-run); the fit on CI's x86_64 Chromium at `e12dd42d`; the map shots and the browser specs on Chromium, Firefox and WebKit on macOS; a built wheel.

Not verified: any command on a real Windows machine (the `release-windows` and `execution-native` lanes are the only check, and the Windows behaviour of `bounded_runs.py`, which uses `spawn`, `Connection.poll`, `connection.wait` on process sentinels and `Process.terminate`, was read from the documentation and not run); the realistic example and its tables on another platform (W91); Studio's legend in Safari and Firefox by hand; the `plant-fit` image of Task 9 on CI; the pre-commit hooks (not installed in the worktrees; ruff and the type checker were run by hand before every commit); the guide's frame times with the new fit; the 1,000 legality worlds under the final policy.
