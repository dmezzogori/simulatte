# Warehouse release, stage 4 (plan 2, Tasks 21 to 32): result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `5020d4fc`, executed on bigboss by subagent-driven
development under a controller session that kept the ledger of every dispatch, review, ruling and gate. One implementer
per task or part of a task (Sonnet for Tasks 22, 23, 28 and 32; Opus for Tasks 24 to 27 and 31, for the fix wave of the
final review, for R1 and for W66), one reviewer per task (Fable for the tasks with code in `src/`, Sonnet for the
others), every fix round followed by a scoped re-review. Plan: `plans/2026-12-02-warehouse-2-components.md`. The
acceptance record of plan 2, `specs/research/2026-12-02-warehouse-2-acceptance.md`, holds the changed expectations, the
lane evidence, the gates and the decisions table; this note does not repeat them. 26 commits from `5020d4fc` to
`7dfd1933`, all signed, plus the commit of this note; no push, merge, tag or version change. Budget note: the 7-day
headroom was negative at the start, so at most two subagents ran at once.

## Tasks and commits

Tasks 21, 29 and 30 were built by plan 1 (Task 21 in plan 1's Tasks 8 and 9, Task 29 in Task 9, Task 30 in Tasks 9 to
11) and are headings of plan 2; nothing was built for them here.

| Task | Commits | What | Review |
|---|---|---|---|
| plan amendment | `d1c6376a` | plan 2 read against the code at `5020d4fc` after the two fix rounds of plan 1: 11 items, all applied (the base figures of the gates, D5 to D7 folded into plan 1, Task 31's Overview requests) | Fable explorer report |
| 22 | `9aaf0248` | layout kinds of 0.19.0: outlined placement, `outline_box`, `KINDS_1_2`, schema 1.2, `layered-v3`, the TypeScript reader | Sonnet: approved, 4 minors |
| 23 | `db9e5231` | `Stand` | Sonnet: approved, 4 minors |
| 24 | `d136fdcf`, fix `f2fa4daa` | `Rack`: levels, lift and descent phases, one service for each vertical, `no_lift` | Fable: needs fixes (2 important: aisle nodes distinct after resolution; AC-21 under reservation control untested); clean after one fix round |
| 25 | `6396d5bc`; post-completion `c1318ca1` | `StagingArea`, `Lane`, `resolve_lanes`, `lane_blocked`, `lane_conflict`; the loop and crossing aisles of the lane worlds made one-way (found by Task 26: they were two-way by the `Arc` default) | Fable: approved; `c1318ca1` reviewed inside Task 26's re-review |
| 26 | `1a2632f2`, `6feb1632` | routes into and out of rows composed by `lane_route` at the five router call sites; the stock dispatch slots ask both reachability checks | Fable: needs fixes (`_one_lane` walked arcs between rows; the in-row reroute guard test was vacuous; promoted minor: view and fleet left a row by different sides); Fable re-review of `1a2632f2..6feb1632` (with `c1318ca1`): 4 addressed |
| 27 | `a8731835`, `8dfcdbe8`, `9efb1526`, `33b8b5e5` | lane evidence (`test_lanes.py`, `test_lane_worlds.py`, `test_lane_benchmarks.py`), the lane stress, the throughput benchmark; the step aside that avoids the junctions of the row its travel enters | Fable on `a8731835`: needs fixes (3 important: count of waits for a row; reproducible comparison without row corridors; throughput table did not isolate a closed row), fixed in `9efb1526` with 6 promoted items; Fable on `8dfcdbe8`: approved as the implementation of R7, important against the ruling itself, so R7' in `33b8b5e5`; re-review approved |
| 28 | `e4c2b19f`, `999a1c01` | `Dock`, `Truck`, `no_pick_up`, `truck.arrived`, `truck.departed` | Fable: needs fixes (an emptied battery at a truck raised `ValueError`); Sonnet re-review of `999a1c01`: clean |
| 31 | `f1bfb5b4`, `83389e75` | `examples/intralogistics_components.py`, its trace fixture and map frame, the components test | Sonnet: approved; the follow-up carries R9, layout hashes across hash seeds and docstring minors |
| 32 | `8788ae72`, `62f68fb0` | guides, API pages, the examples page, `CLAUDE.md`, the skill, the changelog, amendments to five documents, the acceptance record | Sonnet: needs fixes (2 important: the `decisions.md` row for `TRUCK_ARRIVED`; `fixtures.test.ts` not in the changed expectations) and 6 minors, fixed in `62f68fb0` |
| final review | `5f2b28ef`, `bb3ee95f` | fix wave after the whole-plan review: `Fleet.revoke` checks its followers; outlines of a heading near 360 degrees; one staging area per node; `View.first_free` answers None for a retired holder; `row_junctions` private; wording of the lane evidence; follow-ups with owners | Fable whole-plan review of `5020d4fc..62f68fb0`: no critical finding, 4 important; Fable re-review of the wave: all 9 items addressed |
| R1 (W67) | `fd9eed9c`, `0e903d14`, `7dfd1933` | the reservation controller derives no corridor through a staging row; the limit of the rule documented (R11) | Fable on `bb3ee95f..0e903d14`: approved, one important that is a limit of the ruling (R11); Sonnet re-review of `7dfd1933`: all 10 follow-ups addressed |
| W66 in part | `043c92dc`, `4bf57d6b` | the stock rest slots retry while a vehicle whose mission is about to start exists | Sonnet: approved; its doc follow-ups went into `7dfd1933` |

Tests added per task are in the acceptance record (Lane evidence and Decisions) and in each implementer's report in the
ledger directory (`.superpowers/sdd/2026-12-02-warehouse-2-components/`, not in the repository).

## Gates

| Gate | Command | Commit | Outcome | Output |
|---|---|---|---|---|
| After Task 22: every pinned layout hash unchanged | `pytest tests/layout --no-cov`; the whole suite | `9aaf0248` | pass: 1,064 layout tests (all pins, a buffers-only bundle keeps schema 1.0, `layered-v2` and its hashes); suite 7,291 passed, 1 failed (`test_replay.py`, the known load-sensitive test) | `task-22-report.md`; acceptance record, Changed expectations (none for this task) |
| After Task 26: the base's counts, plan 1's gate test | `benchmarks/layout_safety.py --worlds 100 --first 100000`; `test_three_transfers_keep_the_018_times` | `1a2632f2` and `6feb1632` | pass: exit 0, 600 runs, `deadlock` 73, `battery_depleted` 18; 10,631 waits, 3,098 resolved, 479 stuck, no violation, equal to the base `5020d4fc`; the gate test unchanged; suite 7,445 passed, 99.37 % | acceptance record, Gates (Task 26) |
| After Task 27: the lane evidence recorded | `benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6` | `a8731835`: exit 1 (10 monitor violations: a step aside onto a junction). `8dfcdbe8`: exit 0. `62f68fb0`: exit 0 with and without the corridors over rows. `7dfd1933`: exit 0 | met on the fixes: 0 violations, every run ended | acceptance record, Lane evidence; final tree `/tmp/sim-stage4/final/lane_safety_9940000.txt` |
| After Task 28: the overhead gate, 200 worlds | the CI overhead gate on CPython 3.14.3; `layout_safety.py --worlds 200 --first 100000` | `e4c2b19f` | pass: u90 -25.1 % against released 0.12.0 (limit +5 %), +7.8 % against stripped (limit +12.5 %); u95 -23.5 % and +7.9 %; 200 worlds equal to the base (1,200 runs, 161 `deadlock`, 18 `battery_depleted`, 21,232 waits, 5,911 resolved, 932 stuck) | `overhead-gate-e4c2b19f.md` in the ledger directory; `/tmp/sim-stage4/layout_safety_200_e4c2b19f.txt` |
| After Task 32: 1,000 worlds | `layout_safety.py --worlds 1000 --first 100000` | `83389e75` (before the fix wave, R1 and W66) | pass: exit 0, equal to the base: 989 / 18, 107,879 / 32,289 / 4,986 | `/tmp/sim-stage4/layout_safety_1000_83389e75.txt` |
| After Task 32: 1,000 worlds on the final tree | the same | `7dfd1933` | pass: exit 0, 6,000 runs, `deadlock` 989, `battery_depleted` 18, 107,877 waits, 32,286 resolved, 4,989 stuck (W66 moved the three measures, not a failure count), no violation, 486 s | `/tmp/sim-stage4/final/layout_safety_1000.txt` |
| After Task 32: lane stress, second range | `lane_safety.py --worlds 2000 --first 9942000 --jobs 6` | `bb3ee95f`: exit 0, `deadlock` 1,577, returned 2,423. `7dfd1933`: exit 0, `deadlock` 1,587, returned 2,413, no violation | pass | `/tmp/sim-stage4/lane_safety_9942000_bb3ee95f.txt`, `/tmp/sim-stage4/final/lane_safety_9942000.txt` |
| After Task 32: throughput | `lane_throughput.py --hours 8 --jobs 4` | `62f68fb0` and `7dfd1933`: the same table; exit 0 | pass; reading in the acceptance record | `/tmp/sim-stage4/final/lane_throughput.txt` |
| After Task 32: PyPy lane | PyPy 3.12 in an environment of its own, as plan 1, Task 20 ran it | `83389e75` (the lane's tests and sources equal to `62f68fb0`) | pass: 7,455 passed, 24 skipped, exit 0, 1,465.73 s | `/tmp/sim-stage4/pypy_83389e75.txt` |
| After Task 32: PyPy lane on the final tree | the same | `7dfd1933` | pass: 7,482 passed, 24 skipped, 8 warnings in 1,435 s, exit 0 | `/tmp/sim-stage4/final/pypy.txt` |
| After Task 32: Studio | `pnpm typecheck && pnpm test`; the browser specs; the map screenshots against the Linux baselines in the Playwright container | `bb3ee95f` | pass: trace 400, playback 24, scene 271, export 15, viewer 86; 96 browser specs on macOS; 14 container comparisons. After R1 the implementer re-ran `pnpm typecheck && pnpm test` (exit 0) | `studio-gates-bb3ee95f.md` in the ledger directory |
| After Task 32: large fleet, report only | `benchmarks/large_fleet.py --until 600 --slice 600 --digest` | `7dfd1933` | completed, 4.99 s at a load of 17 (base 4.78 s, `bb3ee95f` 4.85 s), fingerprint `2493a01a...302` equal to the base's, 44,518 events, failures none | `/tmp/sim-stage4/final/large_fleet_600.txt` |
| After Task 32: docs and the whole plan reviewed | `zensical build`, `tests/test_docs_run_blocks.py`, `tests/test_docs_links.py`, ruff, `ty check src`, the whole suite | `8788ae72`: 7,588 passed, 99.37 %. Fix wave: 7,596, 99.37 %. R1: 7,603. W66: 7,609. `7dfd1933`: 7,615 passed, 1 skipped, 99.38 % | pass, as reported by each implementer; the final suite on this note's commit is below | acceptance record, Gates; ledger reports |
| Final | `uv run --all-extras pytest -n auto -p no:cacheprovider` | this note's commit | see "Final run" | below |

`tests/execution/test_replay.py` failed intermittently under load at Tasks 22, 24 and 27's follow-up (`Every compatible
slot is busy`), passing alone 6 of 6 and in later runs; it is the known load-sensitive test of stage 3 and does not
touch plan 2. The pre-commit hooks ran at each commit (the implementers report ruff, format and `ty` passing with
`SKIP=pytest`); `ty check --ignore unresolved-import` over the whole repository reports 736 diagnostics, all in tests,
benchmarks and `studio/bench`, the same set as at `62f68fb0`; CI checks `src` only, which passes.

## Changed expectations of existing tests

All are in the acceptance record, section Changed expectations (16 rows), each with old value, new value and cause. In
short:

- Task 23 to 25 and 28: the pinned exports `test_the_exports_of_0_19_0` gain `Stand`, `Rack`, `RackSlot`, `RackSide`,
  `StagingArea`, `Lane`, `Side`, `Dock`, `Truck` (a row that Task 23's review found missing and Task 24 added).
- Task 26: two stubs of plan 1 that raised `NotImplementedError` (a travel through lanes, a position with an approach)
  are replaced by tests of the composed routes; the large-fleet benchmark's caller test keeps its expectation (the
  module that calls the router is now `lanes`).
- Task 32: the page pin of the examples page (four scripts to five) and the number of `{ .run }` blocks of
  `pallets-and-missions.md` (3 to 4), and the first block's class `Truck(Buffer)` renamed `LoadingBay`, so that the
  name `Truck` is the library's.
- Task 31 and Task 22: Studio's `fixtures.test.ts` list of map fixtures gains `components`; `truck` joins `UNPLACEABLE`
  in `pick.ts` with a new test.
- R1 (Davide, 2026-12-05): the components trace fixture and `.expected.json` lose the three corridor entities
  (13,486 events, every cursor 3 lower), the map frame `components.json` the same, and the Step 3 tests, the
  `9940056` pin and the lane benchmark's printed lines are replaced by tests of the rule as built. The layout hashes and
  the printed output of the components example are unchanged.
- Tests of plan 2's own that changed values after their commit: four `test_lane_routes` tests at `c1318ca1` (one-way
  aisles) and the Step 2 records pinned with the corridors over rows, which pass unchanged under R1.
- W66 in part moves no pinned value; it moves three measures of `layout_safety.py` (100 worlds: waits 10,631 to 10,624,
  resolved 3,098 to 3,097; 1,000 worlds: waits 107,879 to 107,877, resolved 32,289 to 32,286, stuck 4,986 to 4,989),
  with every failure count unchanged.

No pinned time, fingerprint, digest or layout hash of plan 1 moved at any commit of the stage.

## Decisions taken that the plans did not fix

Davide's decisions in this stage, both of 2026-12-05:

- **R1 (design W67): option 1.** The reservation controller derives no corridor through a staging row (every node of a
  corridor, ports included); no layout-file field, files keep 1.0 and 1.1 and D8 holds. It was open since Task 27 and was
  put to him twice (the second time with the third option of the final review). Evidence he ruled on: lane stress on
  `62f68fb0`, with and without corridors over rows: `WaitOnly` rows held over 60 s 42 and 21, rest-slot `Wait` answers
  3,649 and 641, missions 47,135 and 50,355, deadlock failures 1,610 and 1,618.
- **W66 in part.** Stage 2's ruling 23 stays (the stock rest slots are asked at every `VEHICLE_IDLE` and `PLACE_FREED`
  and retry a vehicle that must move); its retry gap is fixed now (`_progressing` counts a ready vehicle); whether the
  rest decision is taken once per mission or charge, as in 0.18.0, stays open until plan 3's first profile. The
  coordinator relayed on 2026-12-05 Davide's answer, given in its session, that the retry rule is not to be changed and
  is to be analysed as a whole by the independent reviewer of this stage, who proposes one rule (open under W66); the
  change had already been made on his instruction in this session ("Do it now"), and asked again, he chose to keep it.
  The reviewer's analysis stays open under W66, with the case below as its evidence.

### The retry case (W66), as found

The case: a vehicle that must leave a service node (in a staging row: a position, an access node; it holds the row's
lane zone) and whose way out is blocked at the instant it becomes idle is not asked again by the stock rest slots
(`StayInPlace`, `NearestParking`) when the only other vehicle that could free the way is ready, its mission starting at
the end of the round: before `043c92dc`, `_progressing` (`policies.py`) counted only a vehicle busy outside a traffic or
operational wait, so the slot answered None instead of `Wait(now + retry_after)`, and no later `VEHICLE_IDLE` or
`PLACE_FREED` came. The vehicle then holds its row until the horizon.

Reproduction:

- Built world: `tests/intralogistics/test_stock_slots.py::test_the_rest_slot_retries_while_the_only_other_vehicle_is_ready`
  (both stock slots, `WaitOnly`): `vehicle-0` must leave the sink's node, its only way out is blocked by `vehicle-1`,
  which is ready. With the old rule (`043c92dc^`) the slot answers None and `vehicle-1`'s wait is reported stuck at
  19.23 with no mission concluded; with the new rule the slot answers `Wait` at 0.0, `vehicle-0` moves at 1.0 and the
  mission concludes.
- Lane stress, seed 9940056, `WaitOnly`, with corridors derived over rows (before W67, the tree of `62f68fb0`): one row
  held 861.5 s by a vehicle with no mission, 4 missions concluded; the same tree with the new rule (the patch of
  `043c92dc` to `policies.py` applied to a copy): no row held, 97 missions. Reproduced on `git archive` copies with
  `run_lane_world(lane_world_spec(9940056), policy="wait_only")` from `tests/intralogistics/lane_worlds.py`: `held` 1,
  `concluded` 4 on the first; `held` 0, `concluded` 97 on the second; no violation on either.

Share of the "rows held over 60 s" figures (lane stress, 2,000 worlds, `WaitOnly`; old rule against new rule on the same
tree, the other runs unchanged; outputs in `/tmp/sim-stage4/` on bigboss: `lane_safety_9940000_62f68fb0.txt`,
`fix_prer1_9940000.txt`, `oldrule_final_9940000.txt`, `oldrule_final_9942000.txt`, `final/lane_safety_99400*.txt`):

| Tree | Range | Rows held, old rule | Rows held, new rule | Attributed to the retry case |
|---|---|---|---|---|
| `62f68fb0` (corridors over rows) | 9940000 | 42 in 39 runs | 31 in 28 runs | 11 of 42 (26 %): seeds 9940056, 9940060, 9940162, 9940553, 9940670, 9940795, 9941070, 9941341, 9941437, 9941664, 9941690 |
| `7dfd1933` (W67) | 9940000 | 21 | 21, the same seeds | 0 of 21 |
| `7dfd1933` (W67) | 9942000 | 27 | 27, the same seeds | 0 of 27 |

So with W67 no held row of the final tree's stress is the retry case: its effect in the stress came with the corridors
over rows, which kept the way out of a row blocked at the instant its vehicle became idle. The 21 and 27 rows held on
the final tree have other causes (an idle vehicle that `StayInPlace` leaves on an aisle top, seed 9940143, and causes not
examined one by one); the delayed-vehicle gap shows no episode (0 in a retry delay).

Controller rulings, from the ledger in its order, each with what it costs if wrong. Those taken by the controller alone
awaited Davide's confirmation (acceptance record, Decisions); he confirmed them on 2026-12-05 (blanket confirmation).

1. **R1 (pre-flight, Task 27 Step 3's fallback).** The fallback, a layout-file field that excludes rows from corridor
   derivation, applies only if a pair of records actually differs with corridors derived and not, and then it is an
   explicit exception to D8 that goes to Davide's notice. Cost if wrong: a layout-schema change without his sight,
   mitigated by the notice. Outcome: the stress, not Step 2, showed the interference; Davide decided (above).
2. **R2 (Task 26, `departed`).** The direction of a departure is kept in the executor's own record; no protocol change
   (`MissionRules.departed(agv, node)` as plan 1 has it). Cost if wrong: plan 3b may want the next node and must add it;
   as it stands a `PlantRules.departed` cannot tell a departure into a row from one out of it (interfaces below).
3. **R3 (Task 26, stock dispatch).** `_servable` asks both checks: the origin's `check_reachable(..., "pick_up")` and
   `first_free(destination, agv)`. Cost if wrong: a little extra work per candidate; reversible. For buffers
   `check_reachable` is None and the random worlds are unchanged (gate).
4. **R4 (Task 26, a row held by a vehicle with no mission).** Caught by a count in Task 27's `LaneMonitor`, not by a
   failure of the round. Cost if wrong: it is evidence only; a run can leave a row held to the horizon without failing
   (the count is 21 and 27 `WaitOnly` runs of 2,000 on the final tree).
5. **R5.** Commits carry no attribution or session trailer; the assignment overrides plan 1a's constraint. Cost if wrong:
   none for the code.
6. **R6 (for Task 28, a profile without `limits`).** The bed phases use `travel_time(length / 2, ...)` loaded and
   unloaded; a non-positive or non-finite result raises `ValueError` naming the type; a `KinematicProfile` keeps
   `(length / 2) / v_max`. Cost if wrong: one branch to change.
7. **Task 26, two rulings after its review.** The review's minor 3 (the view and the fleet leave a row by different
   sides, so a stock slot proposed an `Assign` the fleet refuses) was promoted into the fix round because it defeats R3's
   aim; and `test_no_route_crosses_a_row` was accepted using make-way moves (a rest move on one-way aisles never wants to
   cross a row). Cost if wrong: one extra fix; a rest-move case that crosses a row is not shown.
8. **R7 (Task 27 fix).** A step aside never targets a lane node or a node joined to one; no protocol change. Cost if
   wrong: one travel branch. It was superseded by R7'.
9. **R1 pushed to Davide** (the fallback with files 1.2, an exception to D8, asked at the end of Task 27; a second push
   with the refined options). Cost if wrong: Task 31's pinned bundle hash and fixture would have been re-pinned, so
   Task 31 was dispatched with that noted.
10. **Task 27, the promotion of cheap evidence items.** `lane_safety` exits non-zero on failure kinds other than
    `deadlock`; the 20-seed test asserts progress; every run is bounded; a wait check records a violation when its
    position is unknown; simulated time by policy and the runs with no conclusion in their last 300 s are printed; the
    commit of the 2,000-world run is recorded. Cost if wrong: evidence scripts only.
11. **R7' (narrowing of R7).** A step aside excludes the lane nodes and the two junctions of the row its travel's tail
    enters, nothing extra for a travel without a tail. Cost if wrong: a violation reappears in the 2,000-world stress,
    which re-ran on the final tree with none. Davide confirmed it on 2026-12-05 (blanket confirmation).
12. **R8 (Task 28).** An emptied battery at a truck fails the run `battery_depleted`; `ValueError` only for a bad profile
    at a positive level. Cost if wrong: one branch.
13. **R9 (Task 31).** The components fixture uses 2,000 events per chunk, not the brief's 200 (725 KB and 664 KB, about
    seven chunks, still exercising a seek across chunks). Cost if wrong: regenerate.
14. **R10 (final review).** One fix wave for what is not Davide's: `revoke` validates followers and refuses
    `unreachable`; heading near 360; one area per node; `first_free` skips a retired holder; `row_junctions` private;
    `Side` kept; evidence worded as the runs show it; follow-ups with owners. Cost if wrong: small code changes, gated by
    `layout_safety.py`. The review's I2 (the rest slot's retry) and I3 (a third R1 option) were Davide's.
15. **R1 decided by Davide** (above), implemented in `fd9eed9c`, `0e903d14` and `7dfd1933`.
16. **W66 in part decided by Davide** (above), implemented in `043c92dc` and `4bf57d6b`.
17. **R11 (review of R1).** A corridor chain through a row is dropped whole, its stretch outside the row included, and this
    is recorded as a known limit (guide, acceptance record, design) rather than refined now; ports count (a corridor that
    touches a row only at a port is dropped too). Cost if wrong: a model whose row junction has only two neighbours can
    deadlock under `WaitOnly` where a corridor would have prevented it; the review built such a case. Whether to refine
    the rule (derive a corridor over the outside stretch) is for Davide.

Other choices the plans left open are in the acceptance record, Decisions: the departure record's tail rules, a leg on
its goal not travelled, the head and tail in one lane told inside `lane_route`, `lane_route` answering None without a
router call, the dock's heading `facility_direction`, a truck retired by `depart()`, the monitor split, the random lane
world, Step 1's networks, the throughput world's parking areas, and the definition of a wait for a row.

## Interfaces of later plans that this stage made wrong or must be told

Read against `plans/2026-12-02-warehouse-3a` to `-5`; no plan file was edited. The names consumed from plan 2 and found
consistent with the code: `Stand`, `Rack` (`aisle`, `levels`, `sides`, `places_per_span`, `bay_width`, `depth`,
`aisle_width`), `StagingArea` (`rows`, `access`, `drop_off`, `pick_up`, `pitch`, `margin`), `Dock` (`length`, `width`),
`Truck(env=, dock=, capacity=, name=)`, `truck.depart()`, `KINDS_1_2`, the rules `no_lift`, `lane_blocked`,
`lane_conflict` and `no_pick_up`, and the rack constants of plan 5's P1. `outline_box`, `lane_route`, `Lane`,
`row_junctions` and `View.first_free` are named by no plan; `Side` is named by none either, although ruling R10 gave
"plans 3 and 5 consume it" as a reason to keep its name.

| Plan and place | What disagrees or must be told |
|---|---|
| 3b, lines 421 to 425 (`PlantRules.departed`) | The text leaves open whether plan 2's Task 26 adds the next node to `MissionRules.departed` or keeps the direction in the executor's record. R2 decided: the hook is unchanged and the direction is in `MissionExecutor`'s private record, which `PlantRules` cannot read. `ROW_LEFT` is therefore raised for a departure into a row as well as out of it, as the sentence at 3b:462 already allows. |
| 3b, line 612 (E-08, every C mission of the queue revoked at a charge) and the AC-11 test at 3b:634 | `Fleet.revoke` now checks each follower of the revoked mission from its new start and refuses `unreachable` (naming the follower), changing nothing (`5f2b28ef`). With a queue of two, revoking the first can be refused where revoking the last first is not; the plant revokes inside a charging notification, where a refusal is an exception. Also `revoke` reads battery state through `_reachable`: a level of exactly 0 on the station refuses it, and idle power that overdrew the battery fails the run `battery_depleted` at the revoke (open item below). The plan should say in which order the queue is revoked and what a refusal does. |
| 3b, line 527 (`truck.depart()`) | `depart()` raises `ValueError`, changing nothing, for a position reserved or with an exit reservation (naming the mission), a vehicle inside, or a pallet with an open transport request, and for a truck that left already. Called from `PlantRules.concluded` of the last C mission it holds (the vehicle's `inside` is cleared by `_end_service` before `concluded`, and its drop-off's reservation ends when the pallet is placed, as `mission.py` and `pallet.py` order them), so it should not raise; a refusal is not an `InvalidDecision`. |
| 3a, line 59 (seed ranges) | "plan 2 uses 9940000 to 9942999": plan 2 uses 9940000 to 9943999 (two stress ranges of 2,000 worlds). Plan 3's start at 9950000 does not overlap. |
| 3a, lines 619 and 676 to 680 (`PlantNetwork`, `test_generated_networks_are_sound`) | Every connection is two arcs, which is the `two_way` aisle style of the lane stress, where every `WaitOnly` deadlock that involves a row occurs. R11 and W67 add a geometry check that no plan states: a row's junction must have three or more neighbours, or the corridor chain through the row is dropped whole and its outside stretch has neither corridor nor zone. Where a backbone ends at a row (a row at the highest height a backbone reaches), the junction would have two neighbours: the soundness test should assert the check on every generated area. Plan 2 also now refuses two staging areas over one node and a row joined to another row, which the generator must satisfy. |
| 3c, lines 347 and 348 (gates) | "`layout_safety.py --worlds 200 --first 100000` and `lane_safety.py --worlds 500 --first 9942000` with plan 2's counts": the 200-world counts in the acceptance record were measured at `e4c2b19f`, before W66 moved the waits, resolved deadlocks and stuck waits slightly (the 100-world figures after W66 are 10,624, 3,097 and 479); the final-tree figures at 100 and 1,000 worlds are in the acceptance record, and no 500-world run of the second range was made (the 2,000-world run of 9942000 is). Plan 3 should compare against figures of the same commit and range, or measure both. |
| 4, lines 159 to 168 and 677 (P4-D16, the reference mission policies re-asked on `ROW_LEFT`, `VEHICLE_IDLE`, `MISSION_REVOKED`) | A policy that never assigns into a row another vehicle holds relies on a held row being freed. The final-tree stress still ends 21 and 27 `WaitOnly` runs of 2,000 with a row held by a vehicle with no mission to the horizon (an idle vehicle that `StayInPlace` leaves where it blocks, and the delayed-vehicle gap). With `NearestParking`, the plant's rest slot, such a vehicle is sent away; with `StayInPlace`, which plan 4 also lists (4:634), the policies would answer None for ever and the order would not be served, a stall and not a deadlock. The stock rest slots' retry also changed with W66 (a ready vehicle counts), which plan 3's pinned results will include. |
| 3b, lines 520 to 529 and the acceptance record's follow-up on a transport request to a departed truck | The record gives the owner as "plan 3, whose truck admission closes such requests before a truck departs". No plan opens a transport request for a truck: C missions are `Assign`s (3b:527 ff.). `coordinator.request` still accepts a retired holder as a destination and such a request stays open; if no layer uses `request` for trucks, the item is moot for plan 3 and only matters to a user model. |
| 3a, line 148 and 3b, line 176 (`KINDS_1_2`, the `production_line` entry of `PLACEMENTS`) | Consistent: Task 22 put `production_line` in `PLACEMENTS` (beside) and `KINDS_1_2`. A bundle with a `production_line` target is schema 1.2 and `layered-v3`. |
| 5, lines 97 to 100 and 143 to 156 (rack constants, fixtures) | Consistent: the rack's recorded state holds `bay_width`, `depth` and `aisle_width`; plan 5's fixtures are built by hand and name no entity that R1 removed. Plan 5's decision P8 (a truck has no placement) and `UNPLACEABLE` agree with Task 22. |

Things plan 3 must also be told that no plan text contradicts: the idle search from inside a row asked the router 18
times in the 40-node lane world (6 with `avoid`, which the kept searches do not serve) and 45 at 214 nodes; a stand, rack,
staging area or dock built after activation is absent from `Fleet.service_nodes` and the lanes are fixed at activation;
`Fleet.revoke` and `View.first_free` changed as above; a rest slot of the plant's own must retry (`Wait`) while another
vehicle is ready, as the stock slots now do (guide, "A row held by a vehicle with no mission").

## Left open

- **For Davide:**
  - The retry rule of the stock rest slots, analysed as a whole by the independent reviewer of this stage, who proposes
    one rule (Davide's request relayed by the coordinator; the case and its share are in "The retry case (W66), as
    found" above; the change of `043c92dc` stays, by Davide's choice in this session).
  - W66's remaining question: whether the rest decision is asked once per mission or charge as in 0.18.0, or at every
    `VEHICLE_IDLE` and `PLACE_FREED`; with it the delayed-vehicle gap (a vehicle in a retry delay is not counted as
    progressing, and the end of its delay raises only `VEHICLE_READY`, which the stock rest slots do not listen to); the
    options are that the rest slots listen to `VEHICLE_READY` or that a delayed vehicle counts, either of which moves
    pinned results. `WaitOnly` still ends 21 and 27 of 2,000 runs with a row held over 60 s without a mission; the
    stress shows no episode in a retry delay, so the gap is known from the code and the review.
  - The refinement of R11: derive a corridor over the part of a chain outside the row.
  - D3 and D4 (W38): the plan's decision that a `Truck` has `capacity` positions all served from the dock's node was
    unconfirmed; D3 (routers know nothing of rows) too. Davide confirmed both on 2026-12-05 (blanket confirmation).
  - The controller rulings that awaited his confirmation: 2 to 4, 6 to 8, 10 to 14 and 17 above (R2 to R4, R6 to R9, R7',
    R10, R11), and the choices listed in the acceptance record. Confirmed by Davide on 2026-12-05 (blanket
    confirmation); the refinement of R11 above stays his to decide.
  - Confirmation, kept from stage 3, of the D2 rest-slot rule: given on 2026-12-05 (blanket confirmation).
- **For plan 3:** the geometry check of R11 and the two-way cycle (3a Task 37); the departed-truck request at the
  coordinator (only if a layer uses `request` for trucks); the idle-search cost from inside a row, to be measured on the
  plant's layout before its slots are fixed; revoke's battery edge (a vehicle with a charge and a queue of two, level
  exactly 0 on its station, or idle power that overdrew the battery) and whether a revoke should read battery state at
  all.
- **Deferred minor findings of the task reviews**, none important, kept in the ledger and grouped:
  - Layout and outlines (Tasks 22, 24, 25): a non-axis-aligned outline's corners, centre, rotation and hash depend on
    libm `cos`, `sin` and `atan2` and are not pinned across platforms (documented); the outline check looks at two sides
    and does not prove a rectangle; outlined targets give no placement-overlap warning; a stand-hash test swaps the stand
    for a buffer; one fixture comment; a heading of `-1e-20` raised `KeyError: 360` (fixed in the fix wave).
  - Rack and staging (Tasks 24, 25): deltas are built when service events are unwanted (the plan's hook shape);
    `ServiceStarted` and `ServiceEnded` docstrings omit `rack.serving` and `truck.inside`; a `Trace.open` not closed in a
    geometry test; the `aisle_width` test uses the default; misleading messages for a numpy float or an unhashable aisle
    item; `test_staging.py` clauses on events with an ordinal are vacuous without a digest; any second zone touching a row
    is refused as "2 zones cover the row", stricter than the brief and untested; a lane zone without pair members and the
    conflict arm for `drop_off="end"` are untested; `TypeError` rather than `ValueError` for a malformed access item;
    `Side` is a generic export name.
  - Routes (Task 26): the tail composition of `reaches_next` and `replace_pallet` from a later head node are untested; the
    "no route" message blames the router when `lane_route` answered None without asking; a second router call is made even
    when the plain answer was None (the brief's rule); the `standard_target` docstring's "twice when"; `View.route_cost`
    of the vehicle's own lane node given as a `Node` answers `inf`; two test expectations depend on the router's
    tie-break; no test shows a rest move that would cross a row going around.
  - Evidence (Task 27): deadlocks are classed by the world's aisle styles, not by the area involved; `access_of` assumes
    one row per junction; the retry-delay branch of the held-row count and the access-node wait variant are untested; a
    make-way move out of a row is rare in the stress (1 and 0 runs on the final tree); scenario runs never call
    `monitor.final()`; the throughput benchmark classes a wait at its start and charges it to the mission at its end (28 s
    of 5,064 s at four vehicles) and keeps only `held[0]` per wait; the monitor's "standing on no node" violation has no
    synthetic test; the step-aside pin lacks a tail vehicle stepping aside onto another row's junction, and the far
    junction is not exercised; an explicit `StepAside(target=junction)` is still honoured; `benchmarks/layout_safety.py`
    leaves its `SIGALRM` handler installed (pre-existing).
  - Trucks and example (Tasks 28, 31, 32): a dock built after activation is accepted silently; the no-subscriber test of
    the truck does not compare the battery level; the components example's end aisle runs opposite to the lane worlds'
    loop style and its rack is full from about 1,200 s; the reviewer of Task 32 did not run Studio's render of the new
    kinds (the browser specs cover it).
  - Process: the `layout_safety.py` figure is vacuous for `revoke` (its random worlds never queue a follower), as the
    record states.
- The independent reviewer session of the stage reads plan 2 as a whole (`5020d4fc..HEAD`); the controller's own
  whole-plan review was run, as the plan's last gate asks, and led to the fix wave above. The workspace is kept for that
  session.

## Verified and not verified

Verified: each task's tests and the whole suite at each task (implementers' runs, counts above); each task review and
every scoped re-review; the gates above with their outputs; on the final tree the two lane stresses (8,000 runs, no
violation), the 1,000-world safety range, the throughput table, the large-fleet slice, and the whole suite by the
implementer of `7dfd1933` (7,615 passed, 1 skipped, 99.38 %); the PyPy lane on `83389e75`; the Studio unit, browser and
Linux baseline checks on `bb3ee95f` and the unit tests again after R1; the overhead gate on `e4c2b19f`; the documents'
gates for this commit (below).

Not verified: the PyPy lane on `7dfd1933` (running; placeholder above); the overhead gate on the final tree and on PyPy;
the browser specs and the Linux container comparison after R1; the whole suite on CPython 3.12, 3.13 and 3.15; the
large-fleet run beyond 10 simulated minutes; the docs' run blocks in Pyodide; outline hashes of non-axis headings across
platforms; the lane evidence under a kinematic profile, a battery, charging or parking inside the stress (its worlds
have none); and any plant geometry (plan 3's). The causes of 20 of the 21 rows held in the first stress range, and of the
27 of the second, were not examined one by one. The throughput table is one run per configuration with no interval.

## Final run

Documents only in this commit (the acceptance record, the guide, the traffic design, plan 2's status line and this note): `uv
run --all-extras zensical build` reports "No issues found"; `tests/test_docs_run_blocks.py` and `tests/test_docs_links.py`
pass (5 passed); `ruff format --check docs` reports 58 files already formatted. No code or test file changed.

Whole suite on the tree of this note's commit (the amend that writes this paragraph changes nothing else), bigboss,
Apple M4 Pro, CPython 3.14.3, the machine shared with other sessions (load 8 to 18). Two runs with `uv run --all-extras
pytest -n auto -p no:cacheprovider` each failed one timing-sensitive test of `tests/execution` and nothing else
(`test_replay.py::test_kpi_replication_replayed_at_full_is_verified`, which then passed alone, 6 of 6 in its file; then
`test_ssh_transport.py::test_bootstrap_failures_on_uv_slots_are_classified_with_the_remote_stderr[runtime-missing-...]`),
the intermittent failures under load that stage 3 recorded; a run without coverage passed. The run of record, on six
workers (`uv run --all-extras pytest -n 6 -p no:cacheprovider`, load 14.1 at the start, 12.1 at the end):

```
Required test coverage of 99% reached. Total coverage: 99.37%
=========== 7615 passed, 1 skipped, 18 warnings in 266.27s (0:04:26) ===========
```

`ruff check src tests benchmarks examples`: all checks passed; `ruff format --check src tests benchmarks examples docs`:
509 files already formatted; `ty check src`: all checks passed.

The PyPy lane on `7dfd1933` (the code of this commit), in an environment of its own (`uv sync --dev --python pypy-3.12
--frozen`, PyPy 3.12.15), `pytest tests/core tests/execution tests/intralogistics tests/layout`: 7,482 passed, 24 skipped,
8 warnings in 1,435 s, exit 0.

After the section on the retry case was added (a commit that changes this note only, amended to write this
paragraph), the whole suite was run again on its tree, `uv run --all-extras pytest -n 6 -p no:cacheprovider`, load 9.0
at the start and 9.3 at the end:

```
Required test coverage of 99% reached. Total coverage: 99.37%
=========== 7615 passed, 1 skipped, 18 warnings in 361.76s (0:06:01) ===========
```

The branch is pushed to `origin/feature/warehouse` after this commit.
