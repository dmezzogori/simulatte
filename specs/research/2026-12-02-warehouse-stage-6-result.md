# Warehouse release, stage 6 (plan 4, Tasks 51 to 60): result

Plan 4 built the plant's built-in demand generator and the named reference policies, the two halves of the benchmark's
reference. The stage ran on bigboss, in `.worktrees/warehouse` on `feature/warehouse`, from `7cf385da` to
`907e33a9`, and the commit that adds this note, by subagent-driven development. Every task had a fresh implementer and a
task review, Fable for every
diff that carried risk, and every review finding was fixed or ruled on. The acceptance record is
`specs/research/2026-12-02-warehouse-4-acceptance.md`, with its raw data in
`specs/research/2026-12-02-warehouse-4-data/`.

## Items and commits

| Item | Commits | Notes |
|---|---|---|
| Plan 4 amended against the code | `04d5f2a0` | A read-only audit found 2 blocking, 9 misleading and 7 minor points. All are ruled in the plan's "Amendment at the start of stage 6" |
| Task 51: draws | `b5fd3269`, `768819f8` | `draws.py`; the `ast` check of the draw rules |
| Task 52: profiles, composer, summaries, calibration | `fffca55b`, `2beb852f` | D-51 ties by exact popularity (a ruling) |
| Task 53: construction | `6a7d9a24`, `3e80ea45` | D-45's X-06 check added |
| Task 54: generator, composers, report | `0336f8c3`, `4ade5f14`, `b7f2d6f8`, `a83c8150` | Gate: SR-01 issues its five orders through `builtin_demand` (AC-42). D-48 refuses a stale target or edited alphas (a ruling) |
| Task 55: area assignment, storage and retrieval policies | `6e67683c`, `fc283839` | The W80 check binds `reference.py` |
| W88 and the hand chronology | `318cfa3e`, `33127a60`, `62a4551b` | The coordinator ruled W88. The chronology under W88 was derived by hand by a subagent that had seen no run, and was committed before the policies existed |
| Task 56: mission policies, registry, `plant_controller` | `3e437d74`, `91323bf5` | Gate: `plant_policy_safety.py --worlds 1000 --first 9961000` exits 0 |
| Task 57: scenarios, survey, standard policy | `43536d63` (refactoring, no expectation changed), `e24959bc`, `d945c01d`, `cecb8cf8`, `827c1fd0`, `a2a125c7` | AC-55 matched the hand chronology on the first run (165 events) |
| Task 58: SR-04 under load | `c20238cd`, `1d91dd64` | |
| Task 59: examples, tutorial, guide, docs | `01e299d2`, `8e357368`, `dd9ed5a2` | A fresh subagent followed the tutorial literally in a clean directory: 0 blocking findings, 2 misleading (fixed), 6 minor (fixed) |
| Task 60: amendments, gates, acceptance | `f4668e68` | |
| Acceptance review fix wave | `442535cb`, `907e33a9` | |

## Gates

| Gate | Command | Outcome | Where |
|---|---|---|---|
| After Task 54 | AC-42's test | SR-01 issues its five orders, at 600 to 3000 s | record, Evidence |
| After Task 56 | `plant_policy_safety.py --worlds 1000 --first 9961000 --jobs 4 --limit 600` | exit 0 | record, Reference policies |
| After Task 57, design §11 row 4 | named-policy tests of SR-01, SR-02 and SR-03A (AC-55, AC-48's re-run, AC-53) | pass | record, Scenario runs |
| After Task 57, P4-D18's 450 runs, `WaitOnly` | `plant_deadlock_survey.py`, nine families | SR-01 and SR-04 families: 0 of 300 failed. SR-03A families: 0 of 150 (7 allowed) | record, Scenario runs |
| After Task 57, W85's survey of SR-03A | `--seeds 20261129 9960200:9960400`; `--random 9960400:9960600` | 0 of 201 and 0 of 200 failed (10 allowed in each part) | record, SR-03A under WaitOnly |
| After Task 57, the standard policy measured | `--traffic standard` on every family | 0 of 943 runs failed | record, The standard traffic policy |
| After Task 58 | `plant_load.py`, three seeds to `t_1`, with and without a trace, under both policies | no failure. 777, 814 and 762 orders completed; 351 to 379 s a run at a load of about 1.8 | record, SR-04 measurements |
| After Task 60: overhead, CPython 3.14.3 | CI's bench steps, mode none | pass. u90 -24.9 % against the release, +6.9 % against the stripped copy (limit +12.5 %), at a load of 1.58 to 1.70 | record, Gates |
| After Task 60: PyPy lane, run locally | `pytest tests/core tests/execution tests/intralogistics tests/layout` on PyPy 3.12.15 | `8914 passed, 24 skipped` | record, Gates |
| After Task 60: legality benchmark again | as after Task 56 | exit 0; every count equal to the first run's | record, Gates |
| Final commit: whole suite | `timeout 1800 uv run --all-extras pytest -n 4 -p no:cacheprovider -q` | `Total coverage: 99.41%`; `9066 passed, 1 skipped, 12 warnings in 641.71s`; on `907e33a9` (the commit before this note, which adds only this file), bigboss, CPython 3.14.3, load 1.73 at the start and 1.96 at the end | this note |
| Final commit: lint, format, types | `ruff check`, `ruff format --check`, `ty check src` | `All checks passed!`; `704 files already formatted`; `All checks passed!` | this note |

## Changed expectations

These come from Task 59 and the fix wave, and are listed in the record:
- `tests/test_docs_run_blocks.py`: the examples page now has 8 scripts, not 6, and `plant.md` has 6 run blocks, not 4.
- `tests/core/test_public_api.py`: the plant exports 8 more names.
- The fix wave: `test_calibration.py::test_a_two_sku_profile_calibrates_to_alpha_one` and two assertions of
  `test_generator.py::test_ac31_constructed_shares_replications_and_an_edit` give `fingerprint` its new third argument
  (the calibration's parameters). Only the fingerprint's content moved.

The refactoring of Task 57 moved plan 3's chronology comparison into a function and changed no expectation. A
reviewer compared the removed and added assertions.

## Decisions taken that the plan did not fix

Each ruling with its cost if wrong. The record's Decisions section lists them all.
- **W88, ruled by the coordinator.** Within one question of the missions A and B slot, a request passed over for the
  aisle rule reserves the aisles that blocked it against younger requests. I took "one round" as one question, because
  the policy keeps no memory. Cost: an older request that has lost its free vehicle by a later question of the same
  round reserves nothing.
- **D-51.** Ties of popularity are exact ties, compared in fractions, and the smaller index wins. Cost: one function.
- **D-48 and D-49.** A prepared configuration whose target, concentrations, calibration parameters or construction
  parameters were edited is refused. The calibration's fingerprint now covers its parameters, and the construction
  record is checked against the configuration. Two edits are still not detected, since the record holds no value for
  them: `share_split_concentration`, and per-SKU bounds that keep every recorded degree; D-49 and the guide say so.
  Cost: a user who edits a prepared configuration must prepare it again.
- **D-45.** The construction checks its shares within X-06's tolerance.
- **`CalibrationRecord` without a search.** `interval` holds the configured bounds and `ends` the expected share.
  `iterations` is empty. `sigma` is None in advanced mode and under D-53.
- **RandomNearestSlot.** Every group of nominal times is grouped within 1e-9 s, not only the first (P4-D11).
- **A request refused for both its aisle and its row** reserves the aisle. Only the missions A and B slot raises on
  `uses_helpers=False`.
- **A wait for a lane zone** is a wait whose blocker holds the zone. In the 1,000 worlds, 798 waits named a zone that
  nobody held: they were waits for the junction leg that the claim bundles with the zone, and are not counted.
- **`aisle_crossing`**, a deadlock shape new in the random worlds (2 of 266 `WaitOnly` worlds; a three-vehicle relative
  in 3 of 30 runs of `sr04-shared`), is recorded as a `WaitOnly` limit of aisles that routes cross. No rule was added.
- **The classifier's lane rule.** A deadlock is a lane deadlock only when a vehicle of the cycle holds a lane zone. Six
  W71 residuals were relabelled with no re-run.
- **The survey's constant part** uses AC-53's set-up (the built-in generator, an order every 300 s). The investigation's
  `sr03a-seed` rows stay a separate family.
- **The SR-04 families run without `PlantInvariants`**, as the investigation's did. Only the smoke runs to 200,000 s are
  checked by them.
- **Spacing rows** are issued at s, 2s, …
- **The generic helper names** (`index`, `sampler`, `bases`, `calibrate`, `fingerprint`, `class_counts`,
  `target_shares`) stay exported, since the API is unstable. A rename is cheapest before 0.19.0.

## For the coordinator

- **W88 blocks production noticeably in SR-01.** Over the `sr01-fixed` family, the line waits for a pick-up for 1,529.3
  s (0.425 of the hour) against 865.9 s (0.241) as first worded. It waits longer in all 50 runs, by 366.7 to 1,053.0 s.
  Orders completed are 3.72 against 3.58: more in 7 runs, fewer in none. On SR-04, W88 lowers neither orders (777, 814
  and 762 under both) nor production: the line wait is 1,352 to 2,006 s lower over 30 days.
- **W85's "about 1 in 50" for SR-03A is not reproduced** with the named policies: 0 of 451 runs, the review's own seeds
  included. That rate was measured with plan 3b's test policies.
- **`WaitOnly` fails where `StandardTrafficPolicy` does not.** `sr04x` failed 30 of 30, `sr04-shared` 4 of 30,
  `sr04-battery` 1 of 30 (the swap), and the swap's minimal case 3 of 3. The standard policy failed none of the 943
  runs. The guide names it, with these numbers, for larger fleets and for fleets that charge.
- **P4-D5 has no ruling.** The name `ByAppointmentNearestVehicle` no longer describes its order of service (W78 and
  W88).

## Left open, and for whom

- **The coordinator, before the pull request:** CI has not run on this branch since plan 4. The suite grew from 416.8 to
  614.6 s at `-n 4`, and the local PyPy lane from 1,524 to 1,878 s. The lanes' limits (`ci.yml`: 60 minutes, sized at
  0.18.0) and the per-test timeouts of the new tests were sized on bigboss. The draw-dependent tests have not run on
  CPython 3.12, 3.13 or 3.15. Watch every lane after the push and run `publish.yml` by hand (release step 1).
- **Later releases:** the deferred minors in the record:
  - three copies of the X-06 constant;
  - `plant_load.py` copies the survey's run set-up and reads `env._seq`;
  - `PlantView.orders()` rescans every issued order (2.4 % of SR-04's time);
  - the two example scripts repeat about 130 lines of configuration, which a test keeps equal;
  - the hand-built examples of `test_backbones.py` have no run under the standard policy, apart from the first shape.
- **Davide:** W88, and the coordinator's other rulings of this stage, are his to overturn.

## Processes

At most two subagents ran at once, and every batch had at most four workers and a wall limit; none ran detached.
Before and after every batch, the sessions checked for their own leftover processes and stopped any they found. None
was left at the end. Another session on this machine drove the load to between 40 and 216 at times. The timings under
that load were repeated when it was low, or recorded apart. The permission system refused `rm` in `/tmp`, so scratch
files of the subagents are left there: `/tmp/t57-*`, `/tmp/rev57.C5LRTQ`, `/tmp/rr57-*`, `/tmp/t56probe`, `/tmp/t58`,
`/tmp/t58probe.*`, `/tmp/t58-review.*`, `/tmp/t59-literal`, `/tmp/tn`, `/tmp/*59*`, `/tmp/t60bench`,
`/tmp/rev57b-scratch`.

## Verified and not verified

What was verified:
- every gate above;
- the hand chronology against the run;
- every number of the record against its data, by independent reviewers;
- the tutorial, by a literal walk;
- the demand trace for one seed of AC-31's plant, equal on CPython 3.12.8, 3.14.3 and 3.15.2 and on PyPy 3.12.15.

What was not verified:
- CI's lanes (above);
- Windows and macOS native lanes;
- the browser specs;
- `publish.yml`;
- the overhead gate's 8-hour large-fleet run;
- the demand across interpreters beyond one seed (W53 stands).

## After the coordinator's rulings of 2026-12-08

- W88 stands as built: in SR-01 it completes more orders (3.72 against 3.58), in SR-04 the same number, and the guide
  states the longer wait of the line in SR-01 with both figures.
- W89: P4-D5 is confirmed as built.
- W90: `ByAppointmentNearestVehicle` is renamed `OldestRequestNearestVehicle` (class, registry key, documents, tutorial,
  examples, tests, skill, the companion's current text; no alias), `978bab32`. Dated amendments, plans and research
  records, this note's earlier sections included, keep the old name.
- Whole suite on `978bab32`, with only the design's two new rows uncommitted: `Total coverage: 99.41%`; `9066 passed,
  1 skipped, 12 warnings in 641.43s`; load 2.16 at the end. `ruff check`, `ruff format --check` and `ty check src`:
  `All checks passed!`, `705 files already formatted`, `All checks passed!`; `zensical build`: `No issues found`.
