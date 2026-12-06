# Warehouse release, fix round of plan 2: result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `a8015033`, executed on bigboss (Apple M4 Pro, CPython 3.14.3)
on 2026-12-05 and 2026-12-06 by subagent-driven development under a controller session. Assignment: the fix round after
the independent review of stage 4 (`2026-12-02-warehouse-stage-4-review.md`) and the retry-rule report
(`2026-12-02-warehouse-retry-rule.md`), with Davide's ruling of 2026-12-05 on the retry rule and, relayed the same day,
his blanket confirmation of the decisions that awaited him. Implementers: Opus for the retry rule (Task A) and the
junction case (Task B), Sonnet for the lane stress (C), the minor findings (D), the plans (E), the confirmation (F) and
the final fix wave; reviewers: Fable for A, B, C and the whole round, Sonnet for the scoped re-reviews of A, C and the
fix wave. At most two subagents at once (the 7-day headroom was negative). The acceptance record of plan 2,
`2026-12-02-warehouse-2-acceptance.md`, holds the changed expectations and the lane evidence; this note does not repeat
them. 27 commits from `a8015033` to `61a906a5`, plus the commit of this note; all signed, none with a trailer; no merge,
tag or version change; pushed at the end.

## Items and commits

| Item | Commits | What | Review |
|---|---|---|---|
| 1. The two reports | `043fc65c` | the review of stage 4 and the retry-rule report, unchanged, each with a first line saying that its probe scripts were in `/tmp/sim-s4r/probe/` and were not kept | none needed |
| 2. The retry rule (W68, closes W66) | `d6ce60a3` tests, `1d0c8855` rule and re-pins, `fb7f2416` docs, `4a6fe6d4`; fix round `6fdd7ebf`, `df36de12` | R3 of the report: the stock rest slots decide once, when a vehicle ends a mission or a charge; a vehicle that must move and has no target is kept with the resources that block every way out of its node (with none when the search failed for another reason: any release asks again) and asked again only at a release by another vehicle (`Coordinator.released(agv, resources)`, called by the `ReservationController` at every release and at the end of a both-directions state, raises `Trigger.WAY_FREED` for each kept vehicle the release concerns) or at a `PLACE_FREED`. `retry_after`, the rest slots' `Wait`, `_progressing`, the ready-vehicle case of W66 in part and `NearestParking`'s D1 guard are removed; the coordinator forgets a kept vehicle when it takes work (`apply` of `Assign`, `Send`, `Charge`; `make_way`). A custom traffic controller of occupancy must call `released`, else its kept vehicles are asked again only at a `PLACE_FREED`. The open point of a vehicle in a retry delay is covered by the rule: its moving off is a release. Design W68, §5.4, the amendment, three guides, the API page, the skill, the changelog, `CLAUDE.md` | Fable: spec met, 1 important (a format defect in `4a6fe6d4`), 8 minors; Sonnet re-review: all addressed |
| 3. I1, the junction case (W69) | `6ce0e06d` failing test, `75be98d0` fix, `1674809a` docs; round 1 `f537c3ce`, `34a2c68e`; round 2 `2bda38ea`, `54105185`, `fe6f18d2` | the reviewer's option (a): a rest or make-way move interrupted for a mission does not come to rest on a junction of the row that the mission's first travel enters, when the move's route has a later node; it goes on to the next node that is not such a junction, and `View.node(agv, pick_up=)`, `Fleet.start_node` and the executor agree on that node, including a reaction accepted in the same instant before the announcement. Cost: once round the loop on one-way aisles, one node back on two-way aisles; while the announced stop waits on the junction the move refuses reroute, step aside and give-up. Recorded as W69, awaiting Davide's confirmation | Fable: 2 important (the stop read at `agv.move_ended`; refusals tested at delivery, not at the announcement); Fable re-review: one residual (a reaction accepted before the announcement), fixed in round 2; Fable re-review: addressed |
| 4. I2, the lane stress | `acb529c6`, `6d6232fe`; round 1 `fdf1a8ea` | the stress draws, from a generator of its own after the old draws, a parking area per fleet with `NearestParking` (35 %), a dispatch that pre-empts rest and make-way moves (35 %), a kinematic profile with a gap of 0.2 m (25 %) and vehicles of 1.6 m on the 1 m pitch (25 %); a world without features is the world its seed drew before. It counts the stops W69 moved, trips to another fleet's parking node (M5, counted apart, not a lane violation), and the features drawn. M6's monitor: every row of a shared junction. Plans 3a to 3c run the lane monitor's checks on SR-01 to SR-03A (item 6's commit) | Fable: spec met, 2 important (the pinned long-vehicle world was a standstill; its cause misattributed), traced world 9940095 to a limit of plan 1's standard search (below); Sonnet re-review: addressed |
| 5. M1 to M6 | `3b685029`, `26da6774` (M1, M2, M5, M6's two untested arms); M3 in item 2, M6's monitor in item 4 | a `Stand`, `Rack`, `StagingArea` or `Dock` built after activation raises `RuntimeError` (a `Truck` does not); the guide says that pallets are not created on a staging area's positions during a run (M1) and that a make-way move may rest a vehicle on another fleet's parking node (M5); tests of `lane_conflict` for `drop_off="end"` and of `resolve_lanes` refusing a second zone that touches a row by a segment | in the final review |
| 6. Plans 3a, 3b, 3c and 4 | `65263e69` | every point of the review's §7 for 3a (1 to 6), 3b (7 to 11) and 3c (12) in the tasks that own them, with W68, W69, I2 and M4; 3c's gate counts point to this note; plan 4 Task 55's ids `W0/0`, `W0/1` corrected to `W0:0`, `W0:1`; plan 4 keeps `StayInPlace` in the plant's registry with the review's warning (leaving it out is Davide's call) | in the final review |
| 7. Processes and memory | `2482731e` | the section in `plans/2026-12-02-warehouse-0-execution.md` | none needed |
| 8. The format check | `c216b696` | `ruff format` of the Python blocks of the 10 Markdown files under `plans/` and `skills/` (`ruff format --check` in `ci.yml` and `publish.yml` formats Markdown code blocks since ruff 0.17); two more blocks of the skill's API reference became parseable in item 2 and were formatted there | the final reviewer confirmed it is formatting only |
| The blanket confirmation | `651a00b2` | the design's §4 introduction, its rows W33 to W35, W38, W40 to W45, W51, W52, W56 to W58, §14 and the amendment (D4); the decisions tables of acceptance records 1 and 2 and the notes of stages 2 to 4: marked confirmed by Davide on 2026-12-05 | in the final review |
| Final review | fix wave `8e64375b`, `88ec8995`, `61a906a5` | Fable on `a8015033..26da6774`: no critical finding, no code defect; 2 important (the acceptance record lacked item 5's changed tests; the plans carried only part of W69's open cases) and 7 minors, all fixed (one more W69 test case on single-lane two-way aisles; documents) | Sonnet re-review: 9 of 9 addressed |

## Gates on `61a906a5`

Run one after another by `/tmp/sim-fixround/gates.sh` and `overhead.sh` (outputs in `/tmp/sim-fixround/out/`, not
kept), each bounded by `timeout`, at most four workers, nothing else of this session running; load 2 to 4.5.

| Gate | Command | Outcome |
|---|---|---|
| Whole suite with coverage | `uv run --all-extras pytest -n 4 -p no:cacheprovider` | `Required test coverage of 99% reached. Total coverage: 99.37%`; `7656 passed, 1 skipped, 12 warnings in 352.31s (0:05:52)`, exit 0 |
| Lint and types | `ruff check src tests`, `ruff format --check`, `ty check src` | all exit 0 (`ruff format --check` passes on every Markdown file, item 8) |
| Traffic safety, 100000 | `benchmarks/layout_safety.py --worlds 1000 --first 100000 --jobs 4` | exit 0, 796 s; 6,000 runs, 7,673,218 events; none raised, none not returned, no violation; failed 999 (`deadlock` 981, `battery_depleted` 18 in the three undersized worlds); reservation runs 107,789 waits, 32,243 resolved deadlocks, 5,018 stuck waits; missions 100,258. At `a8015033`: 989, 18, 107,877, 32,286, 4,989, 100,223 |
| Traffic safety, 2000000 | the same with `--first 2000000` | exit 0, 793 s; 6,000 runs, 7,657,349 events; none raised, none not returned, no violation; failed `deadlock` 974; 109,586 waits, 32,281 resolved, 5,008 stuck; missions 98,750. At the end of stage 3 (`0418a6a4`): `deadlock` 975 |
| Traffic safety, 9930000 | the same with `--first 9930000` | exit 0, 805 s; 6,000 runs, 6,562,649 events; none raised, none not returned, no violation; failed `deadlock` 1,397 (`a8015033`: 1,400); the 801 forced standard runs: 295 failed `deadlock` (293), all returned |
| Traffic safety, 200 worlds (plan 3c's gate) | `layout_safety.py --worlds 200 --first 100000 --jobs 4` | exit 0, 167 s; 1,200 runs, 1,577,876 events; failed 181 (`deadlock` 163, `battery_depleted` 18); reservation runs 21,251 waits, 6,016 resolved deadlocks, 925 stuck waits; missions 20,846. At `a8015033`: 161, 18, 21,225, 5,910, 932, 20,871 |
| Lane stress, first range | `benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 4` | exit 0, 2,195 s; 4,000 runs, 22,674,525 events, most SimPy steps in a run 11,649; none raised, none past the limit or the step bound, **violations 0**, no failure other than `deadlock`; features drawn: parking 686, pre-emption 722, kinematic 497, long 498, none 489; failed `deadlock` 1,740 (`WaitOnly` 1,399, standard 341); missions 37,690 and 115,150; rows held over 60 s without a mission 29 and 12; rest-slot `Wait` answers 0; trips to another fleet's parking node 1 (standard, 9941153). Not comparable with `a8015033`'s 1,618 failures: three quarters of the worlds now draw a feature |
| Lane stress, 500 worlds (plan 3c's gate) | `lane_safety.py --worlds 500 --first 9942000 --jobs 4` | exit 0, 559 s; 1,000 runs, 5,758,542 events, violations 0, every run ended; failed `deadlock` 415 (`WaitOnly` 335, standard 80); missions 10,553 and 28,237; waits for a row 2,170 and 4,046; rows held over 60 s 10 and 2 |
| Overhead gate | the CI `bench` steps, `--warmup 1 --repeat 5 --processes 3`, head installed from a `git archive` of `61a906a5` with the Studio assets of `a8015033` (Studio unchanged in this round), base and stripped environments of the stage 4 review reused | exit 0, pass: u90 -23.4 % against released 0.12.0 (limit +5 %), +10.3 % against the stripped copy (limit +12.5 %); u95 -19.4 % and +9.6 %. At `a8015033` +7.7 % and +8.4 % against stripped: the job-shop workload runs no intralogistics code; recorded, within the limit |
| Large fleet, 8 hours, alone | `timeout 1800 uv run --all-extras python benchmarks/large_fleet.py --until 28800 --slice 3600 --digest`, no other process of any session running (load 2.40) | completed, exit 0, **256.79 s** (258.0 s at `a8015033`), 2,649,415 events, orders 8,765 submitted and 8,715 completed, 25,417 waits, 7 stuck, 64 deadlocks all resolved, 1,597 make-way moves, failures none, peak memory 178 MB; fingerprint `4c190243bea9faddfbcc1e2b9d1d1f04bd31e48db67fc2ff620df5ca1136233e` (was `9273089e...7e7d`): W68 moves it, as the report forecast |

The PyPy lane, CPython 3.12, 3.13 and 3.15, the browser specs, the docs build (`zensical build`) and `publish.yml`'s
job were not run in this round.

## Changed expectations

Every test whose expectation changed is in the acceptance record's "Changed expectations", with its cause; in short:

- **W68: 27 ids moved against the report's forecast of 19.** The pinned results that moved are exactly the forecast
  ones (worlds 88 and 182, one replacement-hole run, world 9930742's event count at the forecast 2,035; two counts of
  `test_layout_safety.py`), plus the 11 tests of the retry in `test_stock_slots.py` and the held-row test of
  `test_lane_routes.py`, rewritten to the rule. The differences: `test_invariance.py`'s digest across hash seeds did not
  move (the prototype was switched in the test process only, so its subprocess ran the old rule); 8 ids test
  `retry_after`, which the prototype kept and the ruling removes; 1 counts the members of `Trigger` (10 to 11). The
  large-fleet fingerprint moved at 600 s (`2493a01a...` to `6afd2649...`) and at 8 hours (above). Examples, trace
  fixtures and map frames did not move.
- **W69: none moved.** New tests only.
- **Lane stress:** the pinned seeds keep their values through `without_features` and `lane_safety.py --no-features`.
- **M2:** `test_staging.py`'s area built after preparation keeps its `LayoutError` check before activation (after
  activation it is now `RuntimeError`, a new test); `test_rack.py::test_slot_addresses` builds its second rack on a
  prepared, non-activated environment.

## Decisions taken that the assignment did not fix

- W69 is an implementer's ruling (the reviewer's option (a), with the refusals from the announcement and the same-
  instant case), recorded in the design as awaiting Davide's confirmation: it post-dates the blanket confirmation.
- The "any release" fallback of W68 is kept (a vehicle whose search failed though some leg was free is asked at any
  release by another vehicle); measured by the final reviewer at 4 extra rounds in 9,861 over 34 lane worlds.
- `Trigger.WAY_FREED` is public; the stock slots keep through private methods of the view (`View._keep`); the
  coordinator forgets.
- Implementers ran serially, reviewers beside them; the plans' own task reviews were folded into the final review for
  items 5 and 6 and the confirmation.
- The pre-commit hooks are not installed in this checkout (no hook in the shared `.git/hooks`); every commit of the
  round since `043fc65c` ran ruff, the format check and `ty check src` by hand instead. They were not installed, since
  the hooks directory is shared with the main checkout and other sessions.
- Plan 5 is not edited here (it lives on `feature/warehouse-studio`, which changed it); the points for it are below.

## Left open, and for whom

- **Davide:** W69's confirmation, including its cost (a full loop on one-way aisles; the move refuses reactions while
  its announced stop waits, which can fail a run `deadlock` under the standard policy); whether `StayInPlace` stays in
  the plant's registry (plan 4, now with a warning); the R11 refinement (W67) and §14's items 1 to 3, as before.
- **Studio branch (`feature/warehouse-studio`, at its rebase):** plan 5's decision P11 writes `stand-<i>` and ids with
  `/` where the registry refuses `<kind>-<n>` and the code uses `:` (plan 3a names stands `stand-L<i>`); the review's
  §7 points 13 to 17 (the commit trailer line of 5:44; P11; Task 62's regeneration of `components.json` replacing the
  frame of stage 4 and re-pinning `test_map_frame_fixtures.py` and `components.test.ts`; P8, a truck selectable only
  through its dock's item; `StagingShape.cell`'s fallback for an area of one row or one column). The drawing decisions
  P1, P2, P5 and P11 stay open: Davide judges them on the finished product after all stages.
- **Plan 3 (3a Task 37):** the geometry check against the vehicle's length plus its gap, which now also covers a limit
  of plan 1's standard search found in this round (a vehicle whose body is longer than the last leg of its rest or
  make-way move rests with its tail on a node or segment the waiter needs; a chain ending in that idle vehicle stands as
  a stuck wait to the horizon; world 9940095 of the stress, vehicles of 1.6 m on legs of 1.0 m). Not reached by the
  reference scenarios, whose vehicle length is 0.
- **Known limits, recorded in the design or the record:** W68's late ask after a direction renewal or a withdrawn
  pending claim, a stale kept entry costing an empty round, a zero-duration mission at the node where a move ended
  (free flow); W69's make-way move whose goal is the junction, a vehicle left idle on a junction then given a mission
  into that row, revoke-and-reassign and `replace_pallet` keeping the first mission's junctions, a stuck wait on the
  junction keeping the mission confirmed (remedy: revoke); `_resolutions` left incremented after a dropped reaction
  (plan 1, before W69); the lane monitor neither checks nor counts through-fleet trips to parking nodes.
- **M4** is carried into plan 3b (E-08); M1 and M5 are guide sentences, not checks.

## Processes

Before and after each batch this session checked for its processes; none was left. A subagent of Task D saw three
pytest processes it had not started at its start (gone at its end; not stopped by it). Reviewers' scratch files remain
outside the repository, since deleting them was refused by the permission system: `/tmp/taskB-review`,
`/tmp/taskC-review`, `/tmp/simprobe-taskB`, `/tmp/travel_34a2c68e.py`, and this session's `/tmp/sim-fixround`.

## Verified and not verified

Verified on `61a906a5`: the gates above. Not verified: the platforms and lanes named under Gates; the re-pinned
fingerprints against the report's prototype over whole ranges (the forecast 28 %); a model with both W68's keeping and
W69's moves at scale (the stress moved a stop by W69 11 times in its first 200 worlds).
