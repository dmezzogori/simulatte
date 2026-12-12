# Warehouse release, plan 2: acceptance record

Branch `feature/warehouse`, design `specs/2026-12-02-warehouse-design.md`, plans `plans/2026-12-02-warehouse-2*.md`.
Each task of plan 2 that changes or deletes a test of plan 1, or runs a gate, adds to this record.

## Result

Plan 2 (Tasks 21 to 32) is implemented on `feature/warehouse`. Its code is that of `7dfd1933`, the head of stage 4:
`83389e75` with the fix wave of the final review (`5f2b28ef`), ruling R1 (W67; `fd9eed9c`, `7dfd1933`) and W66 in part
(`043c92dc`); the commit of Task 32 and those after it add the documentation, the amendments to five documents and this
record. The stage's result note is `specs/research/2026-12-02-warehouse-stage-4-result.md`. Tasks 21, 29 and 30 were built by plan 1.
The work is to be read against §5.2, §5.6, §5.9, W5, W16, W24, W31 and W36 to W38 of the design.

| Task | Commits | Built |
|---|---|---|
| 22 | `9aaf0248` | layout kinds of 0.19.0: outlined placement, `outline_box`, schema 1.2, `layered-v3`, the TypeScript reader |
| 23 | `db9e5231` | `Stand` |
| 24 | `d136fdcf`, `f2fa4daa` | `Rack` (levels, lift and descent phases, one service for each vertical, `no_lift`) |
| 25 | `6396d5bc`, `c1318ca1` | `StagingArea`, `Lane`, `resolve_lanes` (the lane declaration of D1), `lane_blocked`, `lane_conflict` |
| 26 | `1a2632f2`, `6feb1632` | routes into and out of rows composed by `lane_route` at the five router call sites; stock dispatch asks both reachability checks |
| 27 | `a8731835`, `8dfcdbe8`, `9efb1526`, `33b8b5e5` | lane evidence, the lane stress and the throughput benchmark; the step aside that avoids a row's junctions |
| 28 | `e4c2b19f`, `999a1c01` | `Dock`, `Truck`, `no_pick_up`, `truck.arrived`, `truck.departed` |
| 31 | `f1bfb5b4`, `83389e75` | `examples/intralogistics_components.py`, its trace fixture and map frame |
| 32 | the commit of this record | documentation, amendments, this record |

What the evidence shows:

- No pinned time, fingerprint, digest, layout hash or fixture of plan 1 moved. The tests whose expectation changed are
  listed under "Changed expectations": two stubs of plan 1 that raised `NotImplementedError`, the pinned exports, and the
  two pins of the documentation tests.
- `layout_safety.py` gives the base's figures exactly at 100 and 200 worlds (Gates), so no world without a row changed.
- Each rule of the lane design has a test in a small hand-built network and the cases of §9 run under `WaitOnly` and the
  standard policy with an independent monitor (Lane evidence). On the final tree (`7dfd1933`) the monitor reports no
  violation in two stresses of 2,000 random worlds each (seeds 9940000 and 9942000, 8,000 runs), every run ends, and no
  run fails with a kind other than `deadlock`. `WaitOnly` still ends 21 and 27 of its 2,000 runs with a row held for more
  than 60 s by a vehicle with no mission (Lane evidence, item 2). The long gates are recorded in Gates with their
  commit and output; the PyPy lane of the final tree is the one entry still to be filled.
- The decisions D1 to D8 and the rulings of the work are in Decisions. R1 was decided by Davide on 2026-12-05 (design
  W67): the reservation controller derives no corridor through a staging row. It changes only models with a staging
  area (the components example's trace fixture and map frame lose the three corridors over its rows; Changed
  expectations); `layout_safety.py --worlds 100 --first 100000` gives the base's figures exactly and the layout bundle
  hashes of the components example are unchanged (Gates, R1).

Open for Davide:

- **D4 (W38).** A `Truck` has `capacity` positions all served from the dock's node; confirmed by Davide on 2026-12-05 (blanket confirmation).
- The rulings R2 to R9 below were taken by the coordinator; Davide confirmed them on 2026-12-05 (blanket confirmation). W69, taken after that confirmation, awaits it.

Limits and follow-ups, none of them a failure of a gate (the first two are the limits plan 3 must check its geometry
against):

- Through traffic toward a vehicle waiting for a row on a two-way aisle closes a cycle (Task 27, Step 2): a deadlock
  under `WaitOnly`.
- A vehicle waiting for row `r` stands on row `r - 1`'s junction when junctions are consecutive.
- A corridor chain through a row is dropped whole (R1, W67; controller ruling R11). When a row's junction has only two
  neighbours, the chain runs on past it to the next port, and the stretch outside the row (in the review's case QS, XS,
  JS before SA, P0_0 to P0_2, EA, then JE, XE, QE) gets neither a corridor nor a zone. The review's case completed with
  the corridor and deadlocks under `WaitOnly` without it (B-0 on JS, B-1 waiting on XS at 16.0); the standard policy
  completes it (`test_lanes.py::test_a_chain_through_a_row_is_dropped_whole` pins both). The plant's geometry
  (junctions on backbones, three or more neighbours) and every evidence world do not have it. Owner: plan 3 (geometry
  check: a row's junction has three or more neighbours); refinement for Davide.
- A transport request destined to a truck that departs: `Fleet.assign` refuses its positions (`holder_retired`), and
  since the final review's fix wave `View.first_free` answers None for a retired holder, so the stock dispatch slots
  leave the request open instead of proposing it. At the coordinator level `coordinator.request` still accepts a
  retired holder as a destination (and a request opened before the truck departs stays open), so such a request is
  never served. Owner: plan 3, whose truck admission closes such requests before a truck departs and decides whether
  `request` refuses a retired holder.
- A follower re-pointed by `Fleet.revoke` was not checked from its new start, and with lanes the run ended in an uncaught
  `ValueError` blaming the router. Fixed in the final review's fix wave: `revoke` checks each follower's legs as
  `assign` composes them and refuses with `unreachable`, changing nothing. `layout_safety.py --worlds 100 --first
  100000` is unchanged, but its random worlds never queue a follower, so the figure shows that the gate holds, not how
  the check behaves without lanes.
- `revoke` now reads battery state through `_reachable` (the follower check above): for a vehicle with a charge and a
  queue of two, a battery level of exactly 0 on its station refuses the revoke `unreachable`, and idle power that
  overdrew the battery fails the run `battery_depleted` at the revoke. Owner: plan 3, which decides whether a revoke
  should read battery state at all.
- W66's retry does not count a vehicle in a retry delay, and the end of its delay raises only `VEHICLE_READY`, to which
  the stock rest slots do not listen (the final-tree stress counts no row held by a vehicle in a retry delay, so the gap
  is known from the code and the review, not from an episode). So a vehicle left on a service node whose way out only that delayed vehicle could
  clear stays there until a later `VEHICLE_IDLE` or `PLACE_FREED`. Options for the later ruling: the rest slots listen
  to `VEHICLE_READY`, or a delayed vehicle counts as progressing (bounded by the delay and `max_give_ups`); either moves
  pinned results. Owner: Davide, with W66's open question.
- The idle-search cost from inside a row: one idle search asked the router 18 times in the 40-node lane world, 6 of them
  with `avoid`, which the kept searches do not serve, and 45 times at 214 nodes (final review). Owner: plan 3, which
  measures it on the plant's layout before its slots are fixed.
- A stand, rack, staging area or dock built after activation is not in `Fleet.service_nodes`, and the lanes are fixed at
  activation.
- An outline whose heading is not a multiple of 90 degrees is not pinned across platforms (M22-1): its corners come from
  libm `cos` and `sin` of the heading (`layout/auto.py`, `unit_vector`), a heading derived from the nodes and the
  placement's rotation from `atan2`, so its corners, centre, footprint, rotation and hash may differ in the last bit; the
  outline check looks at two sides only and does not prove a rectangle (M22-3), and outlined targets give no
  placement-overlap warning (M22-4). A heading that rounds to 360 modulo 360 (`-1e-20`, or `atan2` of a tiny negative
  angle) raised `KeyError` in the exact unit vector; the final review's fix wave takes it as 0 in one shared helper.
- `benchmarks/layout_safety.py` leaves its `SIGALRM` handler installed in the worker (`lane_safety.py` puts it back).
- `tests/execution/test_replay.py` fails intermittently when the machine is loaded (it passes alone, 6 of 6); it does not
  touch plan 2.

## Changed expectations

Every test of plan 1 whose expectation changes, and every test deleted, with its old and new value and its cause (a task
number and a design or companion item).

| Test id | Old | New | Cause |
|---|---|---|---|
| `tests/core/test_public_api.py::test_the_exports_of_0_19_0` | the pinned `EXPORTS` of plan 1 | plus `Stand` (Task 23), `Rack`, `RackSlot`, `RackSide` (Task 24), `StagingArea`, `Lane`, `Side` (Task 25) and `Dock`, `Truck` (Task 28) | Tasks 23 to 25 and 28; design §5.2, §5.6 |
| `tests/intralogistics/test_vehicle_states.py::test_a_travel_through_lanes_is_not_supported_yet` (replaced by `test_a_minimal_hosts_lanes_compose_its_travel`) | a travel with a tail, a head or a lane node raises `NotImplementedError` | without lane nodes a tail or a head leaves the travel and its times as they were (arrival at `LINE_IN` at 21.875); a lane node that the router's only route crosses leaves the travel without a route (`ValueError`, W42); a tail along that lane node arrives | Task 26 fills plan 1's stub (Task 7); design §5.6, D3 |
| `tests/intralogistics/test_view.py::test_a_position_with_an_approach_is_not_composed_yet` (replaced by `test_a_position_with_an_approach_and_no_lanes_costs_the_routers_route`) | `View.route_cost` of a position whose holder has an approach raises `NotImplementedError` | without lane nodes it is the router's cost to the position's node, as for any position | Task 26 fills plan 1's stub (Task 10); design §5.6, D3 |
| `tests/intralogistics/test_large_fleet_benchmark.py::test_the_librarys_own_callers_are_answered_from_kept_searches` | expected callers `{"fleet", "travel", "view"}` | unchanged; the test's `Asking` router names the module that called `lane_route` (every router call of the fleet layer now goes through it, so the frame above the router is `lanes`) | Task 26; D3 |
| `tests/test_docs_run_blocks.py::test_intralogistics_run_blocks_match_example_files` | the page `docs/examples/intralogistics.md` embeds four scripts (`INTRALOGISTICS_BLOCKS`) | five: `intralogistics_components.py` is added after `intralogistics_traffic.py` | Task 32: Task 31's example goes on the examples page |
| `tests/test_docs_run_blocks.py::test_the_run_blocks_of_the_fleet_layer_guides_execute` | `pallets-and-missions.md` has 3 `{ .run }` blocks (`FLEET_LAYER_GUIDES`) | 4: the new holders' example (a rack and a truck) | Task 32; design §8 |
| `docs/guides/pallets-and-missions.md`, the first `{ .run }` block (not a test id) | the hand-written holder is a class `Truck(Buffer)` named `Truck` | the class is `LoadingBay` and the entity `Bay`, so that the name `Truck` is the library's; the printed output is the same | Task 32; D4 |
| `studio/packages/scene/test/fixtures.test.ts` (`NAMES`) | lists the map fixtures of plan 1 | plus `components`, the frame of the components example | Task 31 |
| `studio/packages/scene/src/draw/pick.ts` (`UNPLACEABLE`) and `studio/packages/scene/test/pick.test.ts` | the kinds never picked or drawn on the map: those of plan 1 | plus `truck`; a new test pins that a truck is neither drawn nor picked, and that a stand and a rack are | Task 22; D8 |
| `tests/fixtures/traces/generated/example_components.simtrace` and `.expected.json` (checked by `tests/core/test_trace_fixtures.py`) | the zone entities `corridor:EA0`, `corridor:EA1` and `corridor:EA2` (the corridors through the staging area's three rows); 13,489 events, the chunk and check cursors after the setup at 163, 2,162, 2,163, ... | the three entities absent, every other entity state equal; 13,486 events, every cursor 3 lower (160, 2,159, 2,160, ...; three fewer entity records at activation) | R1 (Davide, 2026-12-05) |
| `studio/fixtures/map/components.json` (checked by `tests/core/test_map_frame_fixtures.py`) | `state` and `initialState` hold `corridor:EA0` to `corridor:EA2`; `cursor` (…, 6184) | the three absent; `cursor` (…, 6181); everything else equal | R1 (Davide, 2026-12-05) |
| `tests/intralogistics/test_lanes.py::test_corridors_over_rows_change_nothing_in_the_cases_of_step_2` (replaced by `test_no_corridor_is_derived_through_a_row` and `test_the_cases_of_step_2_with_no_corridor_through_a_row`) | every case equal with every corridor and with the corridors over rows left out by the test-only patch; three corridors over rows | no corridor has a row node (the three are not derived, `corridor:ET` still is in two-way aisles); every record equal to the run with no corridor except the `two_way` standard pair, whose pins (B-0 on P1_0 at 28.0 against 27.0) are unchanged | R1 (Davide, 2026-12-05) |
| `tests/intralogistics/test_lane_worlds.py::test_a_corridor_over_a_row_keeps_a_row_held_under_wait_only` (replaced by `test_with_no_corridor_through_a_row_no_row_is_held_under_wait_only`) | seed 9940056 under `WaitOnly`: held 1, concluded 4, longest hold 861.5245098, last conclusion 38.4754902 (and 0 held, 97 concluded with the patch) | held 0 (0 in a retry delay), concluded 97, no violation, outcome `returned` | R1 (Davide, 2026-12-05) |
| `tests/intralogistics/test_lane_worlds.py::test_a_wait_for_a_free_row_whose_corridor_is_held_is_counted_apart` (deleted; `test_the_monitor_finds_a_corridor_through_a_row` added) | seed 9940009 under `WaitOnly`: `lane_waits`, `corridor_waits` = 1, 2 | the count `corridor_waits` and the feature "a wait for a free row whose corridor is held" are removed (no corridor runs through a row); the new test shows the monitor's derivation check finds the corridors through rows when its reference is given no rows | R1 (Davide, 2026-12-05) |
| `tests/intralogistics/test_lanes.py::test_one_vehicle_per_lane` and `::test_through_traffic_toward_a_waiter_on_a_two_way_aisle_closes_a_cycle` | `lane_waits == 1 and corridor_waits == 0` | `lane_waits == 1` (the count is removed) | R1 (Davide, 2026-12-05) |
| `tests/intralogistics/test_lane_benchmarks.py::test_lane_safety_runs_briefly_and_prints_every_field` | the lines `corridors over the rows: derived` and `..., waits for a free row whose corridor is held ...` | neither; `... waits for a row N (all traffic waits M); ...` (`--no-row-corridors` removed from `lane_safety.py`) | R1 (Davide, 2026-12-05) |
| `tests/intralogistics/test_lane_benchmarks.py::test_lane_safety_runs_briefly_and_prints_every_field` (fix round, Task C) | runs worlds 9940001 and 9940010 as `lane_world_spec` draws them (two-way: both runs `deadlock`; crossing: both reach the horizon) | the same two worlds with `--no-features` (they now draw long vehicles, and parking with pre-emption); the output adds the line of the worlds that drew each feature, the missions given to a vehicle on a move and the trips to another fleet's parking node, and three features | I2: the stress draws four features; the pinned worlds keep what they test |
| `tests/intralogistics/test_lane_worlds.py::test_with_no_corridor_through_a_row_no_row_is_held_under_wait_only` (fix round, Task C) | seed 9940056 as drawn: held 0, concluded 97 | `without_features(lane_world_spec(9940056))` (the seed now draws pre-emption): the same values | I2: the world of the seed before the features is kept by `without_features` |
| `tests/intralogistics/test_staging.py::test_an_area_built_after_preparation_is_checked_at_once` (fix round, Task D) | the bad area (node objects instead of handles) is built after `good.activate()` and raises `LayoutError` | the bad area is built before `good.activate()` and still raises `LayoutError`; built after activation any area raises `RuntimeError` first | M2: a stand, rack, staging area or dock is built before activation |
| `tests/intralogistics/test_rack.py::test_slot_addresses` (fix round, Task D) | the second rack (`rack-Q`, one side) is built on the activated environment of `RackWorld` | it is built on a separate environment whose layout is prepared and not activated; the assertions are as they were | M2 |

The fix round's Task D adds five tests and changes no other expectation: `test_stand.py::test_a_stand_is_built_before_activation`,
`test_rack.py::test_a_rack_is_built_before_activation`, `test_staging.py::test_a_staging_area_is_built_before_activation` and
`test_dock.py::test_a_dock_is_built_before_activation_but_a_truck_may_arrive_later` (M2: `RuntimeError` after activation, a
truck excepted), and `test_staging.py::test_lane_conflict_for_a_staging_area_that_drops_off_at_the_end` (M6), with one more
case (a second zone touching the row by a segment member) in `test_activation_refuses_a_row_that_is_not_a_lane`.

No other test of plan 1 changed an expected value: the digests, pinned fingerprints, layout hashes, fixtures and times of
plan 1 are as they were (R1 moves none of them, and leaves the components example's printed output and its pinned layout
hashes, `test_components_model.py::PINNED_LAYOUT`, as they were), and `test_random_worlds.py` passes unchanged after the monitor split of Task 27 (a refactor of
`tests/intralogistics/random_worlds.py`, with the base's figures exactly). W66 in part (Davide, 2026-12-05) moves no
pinned value either: the random-world fingerprints, the pinned runs (seed 9940056 under `WaitOnly` still holds no row,
97 missions), the digests, the examples' printed lines, the trace fixtures and the map frames are as they were, and
`benchmarks/large_fleet.py --until 600 --slice 600 --digest` keeps its fingerprint (`2493a01a...`). It changes the
measures of `layout_safety.py` slightly and none of its failure counts: with `--worlds 100 --first 100000`, events
802,221 to 802,174, traffic waits 10,631 to 10,624, resolved deadlocks 3,098 to 3,097, stuck waits 479 (unchanged);
with `--worlds 1000`, events 7,672,890 to 7,672,853, traffic waits 107,879 to 107,877, resolved deadlocks 32,289 to
32,286, stuck waits 4,986 to 4,989, missions concluded 100,225 to 100,223; failures 73 and 18, and 989 and 18, as
before, no violation, every run returned. The new tests are listed under Decisions.


### W68: the retry rule of the stock rest slots (fix round of plan 2, Task A)

Davide ruled on 2026-12-05 (W68; R3 of `2026-12-02-warehouse-retry-rule.md`): the stock rest slots decide rest
once per mission or charge and ask again for a vehicle that must move only at a release of what blocks it or at a freed
place. Every test whose expectation changed, with its cause. The report forecast 19 tests; 27 test ids moved: its 19
less one (the hash-seed digest of `tests/intralogistics/test_invariance.py` does not move: the report's switch was made
in the test process only, so a fresh subprocess ran the old rule; with the rule in the code both sides agree), plus the
eight ids of the `retry_after` parameter check (the report's switch kept `retry_after`; the ruling removes it) and the
count of `Trigger` members (the report's switch used a trigger of its own).

| Test id | Old | New | Cause |
|---|---|---|---|
| `test_stock_slots.py::test_the_slots_listen_to_their_triggers` | rest slots listen to `VEHICLE_IDLE`, `PLACE_FREED` | plus `WAY_FREED` | W68: the release asks again |
| `test_stock_slots.py::test_the_rest_slots_refuse_a_retry_delay_that_is_not_finite_and_positive` (8 ids; replaced by `test_the_rest_slots_take_no_retry_delay`, 2) | `retry_after` checked, default 1.0 | `retry_after` refused (`TypeError`), no attribute | W68: no timer |
| `test_stock_slots.py::test_the_rest_slot_asks_again_while_a_vehicle_that_must_move_has_no_way_off` | `Wait` one `retry_after` after 106.91, at least 10 retries before the move to `S4` | no `Wait`; kept at 106.91, moved to `S4` at 117.07 in a round with `WAY_FREED` for it | W68 |
| `test_stock_slots.py::test_a_vehicle_on_a_service_node_whose_rest_move_gives_up_at_once_is_moved_later` (2 ids) | `Wait` at 0.0, sent again at 1.0 | no `Wait`; kept with no resource named, sent again at 2.0 when `vehicle-1` leaves `WH_A_OUT` | W68: the "any release" fallback |
| `test_stock_slots.py::test_the_rest_slot_retries_while_the_only_other_vehicle_is_ready` (2 ids; renamed `..._asks_again_when_the_only_other_vehicle_starts_its_mission`) | `Wait` at 0.0, `vehicle-0` sent at 1.0 | `None` at 0.0, sent at 0.0 when `vehicle-1` leaves `N3` (`WAY_FREED`) | W68 closes W66: resolved by the release |
| `test_stock_slots.py::test_a_vehicle_in_its_retry_delay_does_not_count_for_the_retry` (2 ids; renamed `test_a_vehicle_kept_behind_a_vehicle_that_never_leaves_is_not_asked_again`) | answers `Wait` at 0.0, `None` at 1.0 | `None` at 0.0 only; nothing released, `vehicle-0` stays | W68: no timer |
| `test_stock_slots.py::test_a_vehicle_queued_at_a_full_station_does_not_count_for_the_retry` (2 ids; renamed `..._releases_nothing_for_the_kept_vehicle`) | `Wait`, `None`, `None` at 0.0, 0.5, 1.0; run ends at 1.0 | `None` at 0.0 and 0.5; run ends at 0.5 | W68: no timer |
| `test_stock_slots.py::test_off_grid_questions_add_no_retry_chain` (renamed `test_a_kept_vehicle_is_asked_again_at_each_freed_place_and_at_no_other_time`) | one `Wait` per `retry_after` to 90.0, 28 between 10 and 18 | asked at 0.0, at each of the 20 `PLACE_FREED` and at 90.0, all `None` | W68: asked again at a freed place, no timer |
| `test_lane_routes.py::test_a_row_held_by_a_vehicle_with_no_mission_is_not_failed_by_the_round` | ten `Wait` answers from 13.0, `B-0` out at 23.0 | one `None` at 13.0, `B-0` out at 23.0 in a round with `WAY_FREED` for it (`C-0` leaves the junction) | W68 |
| `test_fleet_commands.py::test_the_error_keeps_its_rule_and_slot_through_a_copy` | `len(Trigger) == 10` | 11 | W68: `Trigger.WAY_FREED` |
| `test_random_worlds.py::test_a_world_reproduces_its_pinned_run[88]` | fingerprint `f8b43522...` | `16fd64e2...` | W68 |
| `test_random_worlds.py::test_a_world_reproduces_its_pinned_run[182]` | `deadlock` at 316.938, fingerprint `573a3895...` | `deadlock` at 340.981, fingerprint `48b487f1...` | W68 |
| `test_random_worlds.py::test_a_replacement_hole_run_needs_the_fix_of_its_hole[replaced11-run11]` | 4315085 fastest replaced by 9933293 fastest | 9933293 fastest reaches its end but reports no open wait with the fixes undone; replaced by 9933475 fastest (`WaitOnly`), the first run under the fastest router from 9933000 on that needs the fixes and whose seed no other replacement uses | W68 |
| `test_random_worlds.py::test_world_9930742_under_the_standard_policy_parks_no_vehicle_that_has_just_made_way_and_returns` | returns at 663.093 with 1,952 events | returns at 733.755 with 2,035 events, no failure, no violation (the report forecast 2,035) | W68: the single decision replaces `NearestParking`'s guard |
| `test_layout_safety.py::test_clean_runs_exit_zero_and_are_counted` | `ReservationController` runs: arcs 1574, traffic waits 152, resolved deadlocks 19, simulated time 4431 | arcs 1576, traffic waits 157, resolved deadlocks 17, simulated time 4437 (stuck waits 2 and missions 105 unchanged) | W68 |
| `test_layout_safety.py::test_the_worlds_that_draw_wait_only_are_also_run_under_the_standard_policy_and_counted_apart` | the same line, forced runs | the same new line | W68 |

The examples' printed lines, the trace fixtures and the map frames do not move, as the report forecast.
`benchmarks/large_fleet.py --until 600 --slice 600 --digest` moves: fingerprint `2493a01a...302` (44,518 events, 316
traffic waits, 31 make-way moves) to `6afd2649...4e6` (44,527 events, 323 traffic waits, 29 make-way moves); 125
orders completed and no failure either way. The new tests are in `tests/intralogistics/test_rest_retry.py`.
The fix round of the review of Task A (M2: the coordinator forgets a kept vehicle when it takes work) adds
`test_rest_retry.py::test_a_kept_vehicle_that_takes_work_is_forgotten_and_not_asked_again` (3 ids) and changes no
expected value: the pinned random worlds, the layout-safety counts and the large-fleet fingerprint (`6afd2649...4e6`,
now 44,526 SimPy events, one wake-up of a stale `WAY_FREED` fewer) are as above.

### W69: a mission that pre-empts a rest move does not start on the junction of its row (fix round of plan 2, Task B)

I1 of the review of stage 4, fixed by its option (a) (W69). No expectation of an existing test moved: the whole suite
passes unchanged on the fix's commit, and `test_lane_routes.py::test_a_command_given_during_a_move_out_of_a_row_starts_with_the_rest_of_the_head`
still stops a move on `SJ0` (its mission picks up at the source and its charge enters no row, so the rule does not
apply). The new tests are in `tests/intralogistics/test_lane_routes.py`:
`test_a_mission_that_preempts_a_rest_move_does_not_start_on_the_junction_of_its_row` (the review's scenario under
`WaitOnly` with `loop` and with `crossing` aisles, under the standard policy, and with two-lane aisles whose nodes have
capacity 2; before the fix a deadlock at 10.0, a deadlock at 10.0, a mission started on `EJ1` at 9.5, and one started on
`EJ1` at 9.6; the view's prediction with and without `pick_up`),
`test_a_mission_given_at_rest_on_a_junction_of_its_row_starts_past_it` (waiting and turning on the junction),
`test_a_move_that_goes_on_past_a_junction_is_not_rerouted_or_stepped_aside` (two-way aisles, where a way round
exists) and `test_a_move_whose_run_stalls_on_the_junction_ends_there` (assigned while moving, and while stalled).
The review of the task added two: `test_a_move_announced_to_go_on_past_a_junction_refuses_a_reaction_before_the_interrupt_arrives`
(`test_lane_routes.py`: a deadlock closed in the instant of the assignment, before the interrupt arrives, offers the
moving vehicle a give-up, a reroute or a step aside; it refuses from the announcement) and
`test_missions.py::test_the_start_node_read_at_each_arrival_of_a_move_is_the_node_arrived_at` (`start_node` read in
a subscriber of `agv.move_ended`). Its second re-review added
`test_a_reaction_accepted_before_the_announcement_stops_the_move_where_it_stands` (the reverse order: the reaction is
accepted, then the mission is assigned in the same instant; the prediction and the stop are the node the vehicle stands
on).

## Lane evidence

Task 27, on bigboss (macOS, arm64, 12 cores), on the tree of its commit (base `6feb1632`), with other sessions running
on the machine (load averages between 3 and 10 during the runs). Tests: `tests/intralogistics/test_lanes.py` (Steps 1
to 3), `tests/intralogistics/test_lane_worlds.py` (Step 4) and `tests/intralogistics/test_lane_benchmarks.py`; the
random lane worlds and their monitor are in `tests/intralogistics/lane_worlds.py`. Times are simulated seconds; every
vehicle of the scenario tests runs at a constant 1 m/s with load and unload times of 1 s (`LANE_TYPE`).

### What the code does: the hold-back claim

`TrafficNetwork._ahead` adds a held-back zone to the claim of leg `k` exactly when leg `k + 1` exists in the same route
and enters the zone (its segment or its end node is a member) and no leg `0..k` of that route lies in the zone;
`ReservationController` grants the claim all or nothing; `FreeFlowController` enforces nothing. So the zone is in the
claim of the leg onto the node just before the zone's first member, only when the legs into the row belong to the same
travel (Task 26 composes them into one), and a travel that starts on that node claims the zone with its first leg
instead (D2). The traffic code is unchanged by this task.

### D1, with Step 1 as evidence

A row of buffers (`test_lanes.py`, no staging area, which refuses a zone over the positions only): the row A, P0, P1, B
joins the bottom road X, J, Y at the junction J and the top road W, K, V at K; X-W and Y-V close the loop, so no node is
a dead end. `first` starts on Y and takes the pallet on P1 (picked up in 10 s) back to Y; `second`, loaded on X at 5
while `first` is in the row, takes a pallet to the empty buffer on P0.

- `test_the_claim_onto_the_junction_includes_the_lane_zone`: with the zone over A, P0, P1, B the claims of legs X->J and
  J->A of the route X, J, A, P0, P1 contain it; the route X, J alone (and X, J, Y) does not.
- `test_a_zone_over_the_positions_only_is_claimed_one_leg_later`: with the zone over P0, P1 the claim of X->J does not
  contain it, the claim of J->A does.
- `test_a_zone_over_the_positions_only_deadlocks_a_wait_for_the_row`: zone over P0, P1 under `WaitOnly`: `second` is
  granted X->J and waits on J from 7; `first`, leaving the row, waits on P1 for P0 at 15: `RunFailure("deadlock")` at 15
  naming `first` and `second`, `second` holding J; the lane monitor reports the wait on the junction. With A and B in
  the zone the same scenario completes under both policies: `second` waits on X from 6 (its claim onto J holds the
  zone back), `first` concludes at 20 and `second` at 22, no monitor violation. Under the standard policy the
  positions-only deadlock is resolved, but by `first` stepping aside into the row's far end (P1 to B), after which the
  two vehicles meet on the row's nodes (the monitor reports it): only D1's zone keeps a row to one vehicle.
- D2, `test_a_travel_that_starts_on_the_junction_waits_on_it`: `second` picks its pallet up from a buffer on J, so its
  travel into the row starts on J; its first leg J->A carries the zone and it waits on J from 7, the row's way out;
  `first` waits on A for J at 17: `RunFailure("deadlock")` at 17 under `WaitOnly`.

### The cases of §9 (Step 2)

`lane_world` of 3 rows by 4 columns; each case under `WaitOnly` and `StandardTrafficPolicy`, the `LaneMonitor` watching
(no violation in any of the twelve runs). Where a policy matters it is because the standard policy asks an idle vehicle
in a row to make way as soon as a wait for its row opens; under `WaitOnly` the test sends it out.

| Case (aisles) | `WaitOnly` | `StandardTrafficPolicy` |
|---|---|---|
| `test_one_vehicle_per_lane` (loop): drop-off at P(0,0) from the start side, pick-up at P(0,3) from the end side, both at 0 | C-0 holds row 0 first; B-0 waits on SB, the node before SJ0, from 3 to 8 and enters at 11, after C-0 has left by EJ0 at 9 | the same run |
| `test_the_way_out_is_held` (loop): B-0 idle in row 1, B-1 arrives for it | B-1 waits on SJ0 (before the junction SJ1) from 21 to 43; B-0, sent out at 40, leaves by SJ1 with no wait; B-1 enters by SJ1 at 45 | B-0 makes way at 21; B-1 waits from 21 to 24 and enters at 26 |
| `test_two_vehicles_enter_one_area_in_different_rows` (loop) | rows 0 and 2 held at once from 17; no wait | the same run |
| `test_a_drop_off_side_and_a_pick_up_side_at_once` (loop) | rows 0 and 1 at once (B-0 by SA0 at 6, C-0 by EA1 at 7); for row 2, C-1 waits on EJ1 from 11 until B-1 has left by the start side (sent at 30, wait ends at 31) | the same, B-1 making way at 15 (wait ends at 16) |
| `test_through_traffic_passes_a_junction_while_a_vehicle_waits_for_its_row` (crossing) | W-0 waits on the feeder EF1 from 7 to 21; T-0 passes EJ1 at 9; T-0's arrivals (EB 5, EJ0 7, EJ1 9, EJ2 11, ET 13, ST 20, SRT 22) equal those of the world without B-0 and W-0 | W-0 waits from 7 to 11; T-0's arrivals equal, the same as without the two |
| `test_through_traffic_toward_a_waiter_on_a_two_way_aisle_closes_a_cycle` (two_way) | `RunFailure("deadlock")` at 30 with B-0 (on SA1, for SJ1), T-0 (on SJ1, for SJ0) and W-0 (on SJ0, for the row) | the deadlock is resolved by T-0's reroute round the end aisle; B-0 concludes at 11, W-0 at 37 |

A finding of the geometry, not of the rule (`test_a_drop_off_side_and_a_pick_up_side_at_once`): in the lane worlds the
node before row r's junction is row r-1's junction, so a vehicle waiting for row r stands on row r-1's way out. C-0,
leaving row 1 with its pallet, waits on EA1 for EJ1 for as long as C-1 waits there for row 2 (10 to 31 under
`WaitOnly`). D1 keeps the junction of the row waited for free; it does not keep free a junction that is the node before
another row's junction. A layout that puts a node between consecutive junctions avoids this (plan 3's geometry).

### Corridors over the rows (Step 3)

Before R1, `test_corridors_over_rows_change_nothing_in_the_cases_of_step_2` ran every case of Step 2 (the cases of §9
only) under both policies three ways: every corridor derived; every corridor but the three over the rows (each runs
from junction to junction through its row; a test-only patch, `lane_worlds.corridors_left_out`, removed them from
`TrafficNetwork`'s derivation); and no corridor derived (`derive_corridors=False`). Records compared: arrivals by vehicle
and node, wait intervals, conclusion times and outcomes.

- Every corridor against every corridor but those over the rows: equal records in all twelve pairs. With D1's zone the
  corridor's claim from its port and the zone's held-back claim fall on the same leg, onto the junction.
- Every corridor against none: equal in eleven pairs. The pair that differs is `two_way` under the standard policy, and
  its difference comes from a corridor that is over no row: in two-way aisles ST and ET have two neighbours, so the road
  SJ2, ST, ET, EJ2 is a corridor. At 26 T-0 holds it towards SJ2, so the make-way search for B-0 refuses ST and ET (a
  corridor held the other way is no free rest), finds no other node (SB and EB are roots of dead ends, the rest service
  nodes), and B-0 leaves row 1 at 27, when the test sends it, instead of making way at 26 as it does with no corridor
  (its first arrival on P1_0 at 28 instead of 27; the deadlock and its resolution follow in both).

The stress showed what the cases do not: the corridors over rows do interfere with the lanes ("Corridors over the rows
in the stress", below). Davide ruled on 2026-12-05 (R1, design W67) that no corridor is derived through a staging row.
The rule as built: `ReservationController._finalize` collects the nodes of every lane of the environment's live
holders (`Holder.lanes()`, as `MissionExecutor` finds its lane nodes) and passes them to `TrafficNetwork` as
`no_corridor`; `TrafficNetwork._derive_corridors` leaves out every corridor with one of them among its nodes, interior
or port. No layout-file field and no public signature changes (`TrafficNetwork` is not exported), files keep 1.0 and
1.1 (D8). The tests now:

- `test_lanes.py::test_no_corridor_is_derived_through_a_row` (each aisle style): the three corridors through the rows
  that a derivation without the rule finds are absent, and the corridors elsewhere are derived as before
  (`corridor:ET` in two-way aisles, none in the other styles, whose aisles are one-way).
- `test_lanes.py::test_the_cases_of_step_2_with_no_corridor_through_a_row`: no corridor of the network has a row node,
  and the twelve records equal those with no corridor at all except the `two_way` standard pair, which keeps the pins
  above. The Step 2 tests, whose pinned records were made with the corridors over the rows, pass unchanged.
- `test_network.py::TestCorridors::test_no_corridor_with_a_left_out_node_among_its_nodes`: an interior node or a port
  in `no_corridor` removes its corridor, a node of no corridor or of no graph changes nothing, and the ring warnings
  are unchanged.
- The monitor applies the rule apart from the controller's code: `lane_worlds.reference_of(rows=)` puts the rows' node
  ids in its `Reference.no_corridor`, and `TrafficMonitor` leaves out a corridor with one of them among its nodes,
  then checks that the controller derives exactly its corridors ("corridor derivation differs").
  `test_lane_worlds.py::test_the_monitor_finds_a_corridor_through_a_row` shows the check finds a difference when the
  reference is given no rows.

### The lane stress (Step 5)

On the final tree. `uv run --all-extras python benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6`, and the
same command with `--first 9942000`, each on a `git archive` copy of `7dfd1933` (`/tmp/sim-stage4/g7dfd1933`), on
bigboss (macOS, arm64, Apple M4 Pro) with other sessions running on the machine (load averages 11 to 14 at the start and
the end), 1,828 s and 1,728 s of wall clock. Both **exit 0**: 4,000 runs each, none raised, none past the wall-clock
limit (600 s per run) or the bound of 1,000,000 SimPy steps (the most any run took is 11,987 and 13,821), none failed
with a kind other than `deadlock`, and the monitor reports no violation. The outputs are
`/tmp/sim-stage4/final/lane_safety_9940000.txt` and `lane_safety_9942000.txt`; they are not in the repository. The first
range's output follows, without the lists of seeds by outcome and of the runs with no conclusion in their last 300 s
and without the exit line:

```
worlds 2000 (seeds 9940000..9941999), runs 4000, events 26217969, SimPy steps 10315161 (most in one run 11987)
runs that raised 0, runs that did not return within the limit 0, runs that did not end within 1000000 steps 0, runs with monitor violations 0, runs that failed with a kind other than deadlock 0
wall-clock limit 600 s per run, 1828 s, jobs 6
outcomes: failed deadlock 1618; returned (horizon) 2382
  wait_only: failed deadlock 1236, returned (horizon) 764
  standard: failed deadlock 382, returned (horizon) 1618
  wait_only: simulated time 759377 s, runs with no conclusion in their last 300 s 200
  standard: simulated time 1531272 s, runs with no conclusion in their last 300 s 35
violations 0
wait_only: waits for a row 7251 (all traffic waits 115609); missions concluded 50355
standard: waits for a row 15221 (all traffic waits 345685); missions concluded 121458
deadlocks by aisle style: runs; reports resolved with a row / without, unresolved with a row / without; runs failed deadlock with a row / without
  wait_only loop: runs 419; reports 0 / 0, 0 / 98; failed 0 / 98
  wait_only loop+two_way: runs 223; reports 0 / 0, 6 / 210; failed 6 / 210
  wait_only loop+crossing: runs 215; reports 0 / 0, 0 / 175; failed 0 / 175
  wait_only two_way: runs 471; reports 0 / 0, 39 / 383; failed 39 / 383
  wait_only two_way+crossing: runs 231; reports 0 / 0, 2 / 227; failed 2 / 227
  wait_only crossing: runs 441; reports 0 / 0, 0 / 96; failed 0 / 96
  standard loop: runs 419; reports 0 / 1325, 0 / 0; failed 0 / 0
  standard loop+two_way: runs 223; reports 164 / 5214, 0 / 50; failed 0 / 50
  standard loop+crossing: runs 215; reports 0 / 2316, 0 / 0; failed 0 / 0
  standard two_way: runs 471; reports 556 / 7687, 9 / 264; failed 9 / 264
  standard two_way+crossing: runs 231; reports 177 / 5848, 0 / 59; failed 0 / 59
  standard crossing: runs 441; reports 0 / 1250, 0 / 0; failed 0 / 0
  both policies loop: runs 838; reports 0 / 1325, 0 / 98; failed 0 / 98
  both policies loop+two_way: runs 446; reports 164 / 5214, 6 / 260; failed 6 / 260
  both policies loop+crossing: runs 430; reports 0 / 2316, 0 / 175; failed 0 / 175
  both policies two_way: runs 942; reports 556 / 7687, 48 / 647; failed 48 / 647
  both policies two_way+crossing: runs 462; reports 177 / 5848, 2 / 286; failed 2 / 286
  both policies crossing: runs 882; reports 0 / 1250, 0 / 96; failed 0 / 96
wait_only: moves that ended where they started 0 (runs 0), rest slot Wait answers 641 (runs 34), rows held without a mission over 60 s 21 (in a retry delay 0), longest 868.3 s
standard: moves that ended where they started 43 (runs 10), rest slot Wait answers 2326 (runs 154), rows held without a mission over 60 s 0 (in a retry delay 0), longest 0.0 s
feature: worlds where a run exercised it, runs that exercised it (wait_only, standard)
  a drop-off in a row: 1981, 3722 (1741, 1981)
  a pick-up from a row: 1941, 3204 (1263, 1941)
  a wait for a row: 1761, 2710 (958, 1752)
  two rows of one area held at once: 1368, 2214 (856, 1358)
  a drop-off side and a pick-up side at once: 1295, 1922 (635, 1287)
  a junction passed while a vehicle waits for its row: 1154, 1578 (447, 1131)
  a row left while a vehicle waits for it: 1197, 1764 (590, 1174)
  a rest move out of a row: 1494, 2356 (865, 1491)
  a make-way move: 1495, 1495 (0, 1495)
  a make-way move out of a row: 0, 0 (0, 0)
  a step aside: 929, 929 (0, 929)
  a give-up: 28, 28 (0, 28)
  a stuck wait: 877, 1038 (697, 341)
  a deadlock resolved: 1270, 1270 (0, 1270)
  a deadlock with a row: 360, 401 (47, 354)
  a deadlock unresolved: 1236, 1618 (1236, 382)
  a move that ended where it started: 10, 10 (0, 10)
  a Wait answer of the rest slot: 158, 188 (34, 154)
  a row held without a mission beyond the bound: 21, 21 (21, 0)
  two areas: 1005, 2010 (1005, 1005)
HELD wait_only: 9940143 (580.0 s), 9940193 (753.5 s), 9940261 (833.4 s), 9940279 (70.8 s), 9940298 (763.6 s), 9940337 (706.6 s), 9940358 (109.1 s), 9940440 (868.3 s), 9940482 (810.6 s), 9940619 (779.4 s), 9940645 (663.0 s), 9940765 (490.6 s), 9940840 (343.6 s), 9941035 (688.2 s), 9941040 (867.1 s), 9941047 (481.5 s), 9941128 (602.8 s), 9941566 (73.2 s), 9941706 (847.3 s), 9941819 (831.6 s), 9941898 (829.2 s)
RETURNED MOVES standard: 9940423 (4), 9940443 (1), 9940448 (2), 9940628 (4), 9940928 (7), 9941075 (4), 9941384 (7), 9941386 (4), 9941407 (3), 9941626 (7)
```

The second range (seeds 9942000 to 9943999), the same lines without the two tables:

```
worlds 2000 (seeds 9942000..9943999), runs 4000, events 26166175, SimPy steps 10317405 (most in one run 13821)
runs that raised 0, runs that did not return within the limit 0, runs that did not end within 1000000 steps 0, runs with monitor violations 0, runs that failed with a kind other than deadlock 0
wall-clock limit 600 s per run, 1728 s, jobs 6
outcomes: failed deadlock 1587; returned (horizon) 2413
  wait_only: failed deadlock 1222, returned (horizon) 778
  standard: failed deadlock 365, returned (horizon) 1635
  wait_only: simulated time 773510 s, runs with no conclusion in their last 300 s 198
  standard: simulated time 1543578 s, runs with no conclusion in their last 300 s 40
violations 0
wait_only: waits for a row 7374 (all traffic waits 119027); missions concluded 49600
standard: waits for a row 15306 (all traffic waits 347860); missions concluded 119489
wait_only: moves that ended where they started 0 (runs 0), rest slot Wait answers 511 (runs 46), rows held without a mission over 60 s 27 (in a retry delay 0), longest 862.8 s
standard: moves that ended where they started 16 (runs 4), rest slot Wait answers 2633 (runs 146), rows held without a mission over 60 s 1 (in a retry delay 0), longest 863.4 s
HELD wait_only: 9942032 (247.8 s), 9942127 (159.1 s), 9942152 (316.3 s), 9942166 (561.4 s), 9942225 (287.2 s), 9942307 (262.2 s), 9942348 (194.7 s), 9942356 (331.4 s), 9942362 (433.0 s), 9942528 (444.1 s), 9942565 (451.0 s), 9942649 (682.5 s), 9942983 (712.3 s), 9943003 (448.0 s), 9943118 (847.9 s), 9943121 (286.8 s), 9943157 (576.6 s), 9943176 (602.6 s), 9943253 (862.8 s), 9943258 (739.6 s), 9943270 (536.4 s), 9943365 (836.5 s), 9943466 (748.7 s), 9943490 (834.7 s), 9943617 (321.4 s), 9943698 (758.6 s), 9943793 (263.3 s)
HELD standard: 9942132 (863.4 s)
RETURNED MOVES standard: 9943078 (4), 9943356 (7), 9943733 (1), 9943761 (4)
```

Every run ended. Every failure is `deadlock`: 1,618 of 4,000 runs in the first range (1,236 of the 2,000 `WaitOnly`
runs, 382 of the standard runs) and 1,587 in the second (1,222 and 365). A deadlock is an outcome here, not a violation:
`WaitOnly` resolves none, and the monitor reports none in any deadlocked run. The first range's output is equal, line
by line, to the run on `62f68fb0` with the corridors over the rows left out by the test-only patch (`--no-row-corridors`,
removed by R1), apart from the wall clock and the two counters that R1 removed with the patch: R1's rule does what the
patch did, and W66's change to the stock rest slots moves nothing in these worlds. Deadlocks with a row involved (its
zone held by a vehicle of the set, or held and needed by one): under `WaitOnly` 47 of the 1,236 failures in the first
range and 53 of the 1,222 in the second, all in worlds with `two_way` aisles; under the standard policy 9 and 14 failures,
also all in worlds with `two_way` aisles; in the first range 906 of the 24,919 deadlock reports of the standard
policy involve a row (897 resolved, 9 not).

What the stress found, and what it still shows:

1. **A step aside onto a junction (fixed, rule R7').** Task 27's run of this stress, on the tree of its commit
   (`a8731835`), exited 1 with ten monitor violations of one check, "LANE waited for a row on its access node or
   junction", in ten runs under the standard policy (seeds 9940111, 9940329, 9940423, 9940466, 9940810, 9941020,
   9941021, 9941317, 9941594 and 9941695), all in areas with `two_way` aisles and all at the end junction EJ0 of row 0.
   A pick-up vehicle waiting on EB, the node before the junction (as D1 means), is chosen as a deadlock's victim and
   steps aside onto EJ0 (in seed 9941695 from EJ1); its travel then resumes from EJ0, whose first leg EJ0->EA0 carries
   the row's zone (D2), and it waits on the junction for the row, held by a drop-off vehicle that waits on SA0 to leave
   by the other side. Seed 9941020 at 143.271: `traffic.deadlock` (D-0, P-0, P-2, T-1) with victim P-0 and action
   `step_aside`, routed (a1_EB, a1_EJ0); at 144.417 P-0 is routed (a1_EJ0, a1_EA0, a1_P0_2) and waits on a1_EJ0 for
   `a1_lane:0`. The cause was in the step aside (`travel._Trip._try_step_aside`): it asks `standard_target` with
   `idle` false, and only an idle search leaves the service nodes out, so a junction, a service node by D2, could be a
   step-aside target.

   The first fix, `8dfcdbe8`, left every lane node and every node joined to one by an arc out of every step aside's
   search. A 2,000-world run on its tree exited 0, but against Task 27's run the standard policy's failed `deadlock`
   rose from 377 to 399 (in `two_way` aisles every aisle node between B and T is a junction, so a vehicle there lost
   every in-aisle target; seed 9941695 failed at 86.4 s with 7 missions instead of 225.2 s with 13, seed 9940078 at
   47.6 s with 5 instead of reaching the horizon with 48). It could also leave out a node joined to a position, which is
   no junction. The rule now (R7'): a travel with a tail does not step aside onto either junction of the row its tail
   enters (`Lane.junctions`, found from the tail's access node, the host's lane nodes and its graph by
   `lanes._row_junctions`); a travel without a tail searches as before `8dfcdbe8` (lane nodes are never candidates of
   the search, `lane_route`). With no lanes nothing changes, so `layout_safety.py` keeps the base's figures. On the
   R7' tree the ten seeds showed no violation and 3 runs failed `deadlock` (9941020 at 292.0, 9941317 at 830.8 and
   9941695 at 226.3; Task 27's tree: 10 violations, the same 3 failed, at 288.2, 830.8, 225.2). On the final tree the
   standard policy fails 382 and 365 runs of 2,000, and no violation remains.
   `test_lane_routes.py::test_a_step_aside_avoids_only_the_junctions_of_the_row_its_travel_enters` pins the step aside
   of a vehicle on EB with a tail (to SNK, the junction EJ0 refused) and without one (to EJ0), and
   `test_lanes.py::test_a_step_aside_does_not_stop_a_vehicle_on_a_junction` runs seeds 9941020 and 9941695.

   The rule removes the step aside that caused these ten waits; it does not by itself establish D2 for every wait. That
   the waits for a row stay off the junctions is what the stress's monitor checks, not what a rule guarantees; apart
   from these ten, no run in evidence shows a vehicle waiting for a row on its junction. The review of stage 4 then
   constructed one (its I1, outside the stress, whose dispatch never pre-empts a move): a mission given to a vehicle
   whose rest move was about to stop on the junction of the mission's row started there and waited for the row on it,
   a deadlock under `WaitOnly`. The rule now (W69): a mission that pre-empts a rest or make-way move does not start on a
   junction of its own row while the move's route has a later node. What the runs do show is a
   vehicle waiting on a junction for something else. Seed 9940111 on the tree of `8dfcdbe8`, replayed in the final
   review: D-2 steps aside along a0_EB, a0_EJ0, a0_ET, ..., and from 410.43 waits on a0_EJ0 for a0_ET, held by T-1,
   until the deadlock at 414.03. It waits on row 0's end junction for an aisle node, not for a row, and while it waits
   there it blocks that row's way out by the end side. (An earlier version of this record cited this seed as a wait
   for a row on a junction mid-move; the replay does not show that.)
2. **Rows held for the rest of a run (R4): `WaitOnly` still has them.** On the final tree a vehicle with no mission
   stood on a row's nodes for more than 60 s in 21 `WaitOnly` runs of the first range (21 episodes, the longest 868.3 s)
   and in 27 of the second (27 episodes, the longest 862.8 s), none in a retry delay; under the standard policy in none
   of the first range and in one of the second (seed 9942132, 863.4 s). The two rulings of 2026-12-05 lowered the count
   but did not remove it: on `62f68fb0`, with the corridors over the rows kept, the first range had 42 episodes in 39
   `WaitOnly` runs and one standard run. The causes the record knows:

   - An idle vehicle that `StayInPlace` leaves on the top of an aisle, which `WaitOnly` never moves. In seed 9940143
     (580.0 s; held in the run without the corridors over rows on `62f68fb0`, not in the run with them) the vehicle
     leaving the row waits on its access node for its junction, where a through vehicle stands, stuck behind a vehicle
     that `StayInPlace` left idle on the top of the aisle. This is a cause found by reading that one seed.
   - The delayed-vehicle gap that W66's review left open: a vehicle in a retry delay is not counted as progressing by the
     stock rest slots' retry, and the end of its delay raises only `VEHICLE_READY`, which they do not listen to, so a
     vehicle left on a service node whose way out only the delayed vehicle can clear stays there (Result, limits). The
     stress counts no episode in a retry delay (none of the 48 `WaitOnly` episodes of the two ranges), so this gap is
     known from the code and the review, and no episode of the stress is shown to come from it.

   The cause of each of the other 20 episodes of the first range and of the 27 of the second was not examined, so they
   are not attributed. The seeds are the `HELD` lines of the outputs. Whether the rest decision should be asked once per
   mission or charge, as in 0.18.0, or the rest slots should hear `VEHICLE_READY`, is Davide's with W66's open question.

Moves that ended where they started: none under `WaitOnly`, 43 in 10 runs of the first range under the standard policy
(16 in 4 runs of the second). The rest slot's `Wait` answers: 641 in 34 `WaitOnly` runs and 2,326 in 154 standard runs
(511 in 46 and 2,633 in 146 in the second). The standard policy fails the first range 382 times, of which 9 with a row
involved; `WaitOnly` 1,236, of which 47.

### The lane stress with parking, pre-emption, a kinematic profile and long vehicles (fix round of plan 2, Task C)

I2 of the review of stage 4. `tests/intralogistics/lane_worlds.py` now draws four features, each from its own generator
(`random.Random(f"lane-features/{seed}")`, after the old draws, which are therefore those of the world before them):

| Feature | Share drawn | What it does |
|---|---|---|
| parking | 0.35 | a parking area per drop-off and per pick-up fleet (`dpark` on `DPARK`, 2 m beside the source node, `ppark` on `PPARK`, 2 m beside the sink node, each of one place per vehicle), and `NearestParking` as the rest slot (the through fleet has no area and gets `StayInPlace`'s rule) |
| pre-emption | 0.35 | the dispatch also gives a mission to a drop-off or pick-up vehicle on a rest or make-way move with nothing queued, in id order with the idle ones, from where an interrupt would stop it (`view.node(agv, pick_up=...)`), as plan 3b's `free_vehicles` allows |
| kinematic | 0.25 | every type has a `TrapezoidalProfile` of its fleet's top speed with 0.5 m/s² both ways and a minimum gap of 0.2 m |
| long | 0.25 | every type is 1.6 m long, on the 1 m pitch of the rows |

Worlds 9940000 to 9940199 draw parking 62, pre-emption 76, kinematic 52, long vehicles 50 times; 46 draw none and one draws
all four. The reviewer's variants had every vehicle of a variant on one feature; here they combine, as the plant's would.

Existing worlds are the same: `without_features(spec)` is the world a seed drew before, and the 40 first worlds under both
policies, run on the tree of `df36de12` and with the features off, give the same outcome, failure time, events, SimPy
steps, end time, missions, traffic waits and waits for a row, run for run. Because most seeds now draw a feature, the
pinned runs that must stay what they were use `without_features`: the R1 test (seed 9940056 under `WaitOnly`: no row held,
97 missions) and the two worlds of `test_lane_safety_runs_briefly_and_prints_every_field`, which runs
`benchmarks/lane_safety.py --no-features` (new: every world with its four features off, the stress as it was). A new test
pins one small world of each feature alone, clean (9940117 parking, 9940056 pre-emption with 7 missions given to a vehicle
on a move and W69 moving the start node of 4 of them, 9940045 kinematic, 9940058 long: 41 missions, the last at 877.8 s,
no row held; the first choice, 9940095, is a standstill, below).

The monitor: it keeps every row a junction serves (M6, `access_of` is a list per junction; the test calls it for a junction
shared by two rows). A make-way move that ends on the parking node of another fleet (M5) holds no place there, which
plan 1's check reports as "trip to park without a slot"; `LaneMonitor` counts such a trip apart (`foreign_parking_trips`,
the feature "a trip to another fleet's parking node") and leaves it out of that check, and still checks a trip to the
vehicle's own area's node. A test sends `D-0` to the other fleet's node and shows both the count and the report that the
exclusion removes. No world of the 400 below drew one, so the exclusion is shown by that test and not by a run.

`uv run --all-extras python benchmarks/lane_safety.py --worlds 200 --first 9940000 --jobs 4` on the tree of the commit
`acb529c6`, bigboss (macOS, arm64), 254 s, **exit 0**: 400 runs, none raised, none past the wall-clock limit or the bound
of steps (the most any run took is 10,909), none failed with a kind other than `deadlock`, no monitor violation.

```
worlds 200 (seeds 9940000..9940199), runs 400, events 2503093, SimPy steps 1109463 (most in one run 10909)
runs that raised 0, runs that did not return within the limit 0, runs that did not end within 1000000 steps 0, runs with monitor violations 0, runs that failed with a kind other than deadlock 0
worlds that drew each feature: parking 62, pre-emption 76, kinematic 52, long vehicles 50; none 46, all 1 (of 200)
outcomes: failed deadlock 171; returned (horizon) 229
  wait_only: failed deadlock 137, returned (horizon) 63
  standard: failed deadlock 34, returned (horizon) 166
  wait_only: simulated time 67830 s, runs with no conclusion in their last 300 s 13
  standard: simulated time 158040 s, runs with no conclusion in their last 300 s 4
violations 0
wait_only: waits for a row 923 (all traffic waits 10225); missions concluded 4689
standard: waits for a row 1589 (all traffic waits 35809); missions concluded 11857
wait_only: moves that ended where they started 0 (runs 0), rest slot Wait answers 0 (runs 0), rows held without a mission over 60 s 1 (in a retry delay 0), longest 711.9 s
standard: moves that ended where they started 13 (runs 3), rest slot Wait answers 0 (runs 0), rows held without a mission over 60 s 4 (in a retry delay 0), longest 784.6 s
wait_only: missions given to a vehicle on a rest or make-way move 141 (runs 23), trips to another fleet's parking node (M5, counted, not checked) 0 (runs 0)
standard: missions given to a vehicle on a rest or make-way move 480 (runs 55), trips to another fleet's parking node (M5, counted, not checked) 0 (runs 0)
  a rest move to a parking area: 61, 79 (18, 61)
  a mission that pre-empted a rest or make-way move: 56, 78 (23, 55)
  a trip to another fleet's parking node: 0, 0 (0, 0)
HELD wait_only: 9940082 (711.9 s)
HELD standard: 9940021 (105.2 s), 9940039 (196.2 s), 9940082 (318.3 s), 9940095 (784.6 s)
```

The other lines are the features and deadlock counts of the earlier ranges' format. The same command from 9944000, a second
range with other draws, also exits 0: 400 runs, no violation, none unended, 175 failed `deadlock`, 520 missions given to a
vehicle on a move, no trip to another fleet's parking node. Time: 40 worlds take 55 s with the features and 59 s without
(four workers), so the features cost no wall clock.

What the runs show for plan 3. No monitor report of "waited for a row on its access node or junction" in any run that
gave a mission to a vehicle on a move (621 missions in the first range, 520 in the second), so W69 holds in the stress as
far as these worlds reach. W69 is counted now (`LaneDispatch.moved_stops`: a mission given to a vehicle on a move whose
start node, `view.node(agv, pick_up=origin)`, is not the node `view.node(agv)` where the move would have stopped): 3 times
in 3 runs under `WaitOnly` and 8 times in 4 runs under the standard policy in the first range, none of them reported. No trip to another fleet's parking node, so M5 is shown by its test
and not by a run. Rows held without a mission over 60 s: the first range has one episode under `WaitOnly` (9940082) and
four under the standard policy (9940021, 9940039, 9940082, 9940095; 105 to 785 s), the second two under `WaitOnly`
(9944148, 9944164); the earlier ranges (before the features) had none under the standard policy, and **all of these seeds
draw long vehicles**. The review traced 9940095 under the standard policy (one 1 x 5 area, `crossing`, 3 + 1 + 2 vehicles,
all 1.6 m, legs near a junction 1.0 m): at 88.2 s `D-1`, idle on `ST`, makes way for `T-0` and is sent `SRT`, `SR0`, `SF0`;
it comes to rest on `SF0` with its body (1.6 m plus the gap on a 1.0 m leg) still over `SR0` and 0.6 m of the segment to
`SRT`, the node `T-0` needs next. `T-0` waits for it, the make-way request finds no target for an idle vehicle that already
stands on a one-way feeder, `D-2` waits for `T-0`, and at 116.6 s `D-0` on its rest move stands on `SJ0` waiting for `ST`
with its tail over `SA0`, keeping lane:0. A chain that ends in an idle vehicle is a stuck wait, not a deadlock the
controller breaks, so the five wait to the horizon (W8). The cause is a limit of plan 1's standard search
(`standard_target` checks the target node against the waiter's route, and against pending claims only the segment, zone or
corridor of the last leg, `travel.py:291-302`): a body longer than its last leg rests with its tail on a node or segment
the waiter needs. It is
not a lane defect, and no lane check failed. It is now stated as a known limit in the guide (Idle vehicles) and in
`CLAUDE.md`; the plant's reference scenarios have vehicle length and gap 0, and with a configured length it needs a target
whose last leg is shorter than length plus gap behind a capacity-1 node (the short single-lane connectors of the plant's
geometry), which plan 3a's Task 37 geometry check covers. No library code changed. The rest slot's `Wait` answers are 0 in every run (W68 removed them), so the earlier ranges' counts of them
do not compare.

Limits of the monitor that the review found and that stay: the through fleet's trips to `DPARK` and `PPARK` are neither
checked nor counted (`parking_of` and `parkers` hold the drop-off and pick-up vehicles only); and the exclusion of a trip to
another fleet's parking node looks at the goal, not at the reason of the route, so it would also drop a rest trip to a
foreign node, which no slot of these worlds makes.

### Corridors over the rows in the stress

Before R1 the comparison was committed as `lane_safety.py --no-row-corridors` (with the test-only patch
`lane_worlds.corridors_left_out` and the monitor's reference told), and
`test_lane_worlds.py::test_a_corridor_over_a_row_keeps_a_row_held_under_wait_only` pinned the deciding case: seed
9940056 under `WaitOnly` held row 0 for 861.5 s with 4 missions concluded with the corridors over rows, and held no row
with 97 missions concluded without them, with no monitor violation either way. On `62f68fb0` the two 2,000-world runs
from 9940000 gave, with and without the corridors over rows: `WaitOnly` rows held over 60 s 42 and 21, rest-slot `Wait`
answers 3,649 and 641, missions 47,135 and 50,355, deadlock failures 1,610 and 1,618, no violation either way; Davide
ruled on that evidence (R1). So the corridors over the rows did interfere with the lanes, though Step 2's cases do not
show it: a vehicle that has left a row and waits on its junction keeps the row's corridor, oriented outwards, and a
vehicle still in the row cannot leave by the other end meanwhile. Since R1 the code does what the patch did: the patch,
`--no-row-corridors` and `run_lane_world(row_corridors=)` are removed, and
`test_lane_worlds.py::test_with_no_corridor_through_a_row_no_row_is_held_under_wait_only` pins seed 9940056 as the code
now runs it: no row held, 97 missions concluded, no violation. The monitor's count of waits for a free row whose
corridor another vehicle holds (`corridor_waits`) is removed with its feature: no corridor runs through a row, and the
monitor's derivation check covers the rule. The final-tree run of the first range is the evidence that the rule does
what the patch did (above). The comparison table that this record held before R1, made by an uncommitted script on Task
27's tree, is removed: the two committed runs on `62f68fb0` and the run on `7dfd1933` replace it. Rows are still held
without the corridors (the causes in item 2 above). This is the case design §5.6 names ("if they do, a row is excluded
from corridor derivation"); Davide ruled for the exclusion on 2026-12-05 (R1, design W67), built in the controller
without a layout-file field.
### Termination and rows held without a mission

Every run of this task is bounded and checked for ending: a scenario run of `test_lanes.py` and `test_lane_worlds.py` by
100,000 SimPy steps (each takes under 1,000), a run of the stress by `lane_worlds.STEP_LIMIT` = 1,000,000 SimPy steps
(the most any run of the two final-tree ranges took was 13,821), a run of `lane_throughput.py` by 1,000,000 steps per
simulated hour (the busiest 8-hour run took 232,959). A run that reaches its bound is `"unended"` (`StepLimit`), fails its test,
and makes both scripts exit non-zero; `test_a_run_past_its_bound_of_steps_is_reported_unended` checks the path.

Ruling R4: `LaneMonitor` counts the episodes in which a vehicle with no mission in progress stands on a row's nodes for
longer than `lane_worlds.HELD_BOUND` = 60 s (a vehicle leaves a row of at most 6 positions in at most 16 s at the lowest
speed drawn, its rest move asked for at once; 60 s leaves room for the waits of its way out), and reports apart the
episodes during which the vehicle stood out a retry delay (`Fleet.delayed`: a mission's `TRAFFIC_WAIT` or a charge's
`CHARGING_WAIT`). `test_the_monitor_counts_a_row_held_without_a_mission` checks the count. On the final tree
the stress counted 21 episodes in 21 `WaitOnly` runs (longest 868.3 s) and none under the standard policy in the first
range, and 27 in 27 `WaitOnly` runs (longest 862.8 s) and one under the standard policy (863.4 s) in the second, none in
a retry delay; the outputs list their seeds (`HELD`), and the causes the record knows are described with them (item 2).

### The cost of a closed row (Step 6)

On the final tree: `uv run --all-extras python benchmarks/lane_throughput.py --hours 8 --jobs 4` on the `git archive` copy
of `7dfd1933`, bigboss (load averages 10 to 14), 17 s of wall clock, **exit 0**, output in
`/tmp/sim-stage4/final/lane_throughput.txt`. Every configuration ran for 8 simulated hours and ended without a failure.
A vehicle on a rest move with nothing queued may be given a mission, which pre-empts the move (D5, W47), so a trip to
park does not by itself keep a vehicle from work; each mission's traffic waits are split into waits for a row (a claim
that needs a row's zone another vehicle holds) and every other wait, and each fleet's parking moves are counted (B is
the drop-off fleet, C the pick-up fleet). The table is the same, in every column but the wall clock, as the run on
`62f68fb0` (`lane_throughput_62f68fb0.txt`).

```
one area of 3 by 11, loop aisles, 8 simulated hours per configuration, 17 s, jobs 4
vehicles per fleet | controller | hours run | pallets per hour | mean drop-off s | mean pick-up s | missions | row wait mean s | row wait p95 s | other wait mean s | other wait p95 s | parking moves B, C | rows closed (share of time) | last conclusion s | waiting at the end | failures | steps | wall s
1 | wait_only | 8.000 | 76.6 | 40.5 | 44.1 | 1230 | 2.5 | 16.0 | 0.0 | 0.0 | 19, 28 | 0.236, 0.224, 0.224 | 28785 | 0 | none | 71099 | 2
1 | standard | 8.000 | 76.6 | 40.5 | 44.1 | 1230 | 2.5 | 16.0 | 0.0 | 0.0 | 19, 28 | 0.236, 0.224, 0.224 | 28785 | 0 | none | 71099 | 2
1 | free | 8.000 | 72.9 | 39.8 | 40.1 | 1178 | 0.0 | 0.0 | 0.0 | 0.0 | 21, 109 | 0.231, 0.214, 0.142 | 28796 | 0 | none | 42232 | 1
2 | wait_only | 8.000 | 152.6 | 40.9 | 44.0 | 2443 | 1.8 | 12.0 | 1.0 | 9.0 | 74, 77 | 0.474, 0.471, 0.453 | 28782 | 0 | none | 141983 | 5
2 | standard | 8.000 | 152.6 | 40.9 | 44.0 | 2443 | 1.8 | 12.0 | 1.0 | 9.0 | 74, 77 | 0.474, 0.471, 0.453 | 28782 | 0 | none | 141983 | 5
2 | free | 8.000 | 154.8 | 39.2 | 40.6 | 2478 | 0.0 | 0.0 | 0.0 | 0.0 | 74, 304 | 0.385, 0.395, 0.370 | 28795 | 0 | none | 88937 | 2
3 | wait_only | 8.000 | 213.4 | 45.3 | 46.1 | 3413 | 2.3 | 15.0 | 2.7 | 15.0 | 179, 764 | 0.635, 0.633, 0.633 | 28793 | 0 | none | 211543 | 8
3 | standard | 8.000 | 213.4 | 45.3 | 46.1 | 3413 | 2.3 | 15.0 | 2.7 | 15.0 | 179, 764 | 0.635, 0.633, 0.633 | 28793 | 0 | none | 211543 | 8
3 | free | 8.000 | 237.4 | 38.7 | 41.6 | 3801 | 0.0 | 0.0 | 0.0 | 0.0 | 171, 695 | 0.614, 0.622, 0.614 | 28798 | 0 | none | 138492 | 2
4 | wait_only | 8.000 | 222.0 | 45.7 | 46.7 | 3552 | 1.6 | 12.0 | 4.0 | 15.0 | 160, 1411 | 0.670, 0.658, 0.656 | 28794 | 1 | none | 232959 | 9
4 | standard | 8.000 | 222.0 | 45.7 | 46.7 | 3552 | 1.6 | 12.0 | 4.0 | 15.0 | 160, 1411 | 0.670, 0.658, 0.656 | 28794 | 1 | none | 232959 | 9
4 | free | 8.000 | 241.1 | 38.7 | 42.2 | 3858 | 0.0 | 0.0 | 0.0 | 0.0 | 174, 1404 | 0.572, 0.620, 0.631 | 28785 | 0 | none | 152541 | 3
failures by kind: none
```

Reading of the table, with its limits:

- **One run per configuration.** There are no replications and no intervals: a difference between two rows is a
  difference between two runs, not an estimate with an error. The area is one (3 rows by 11 columns, loop aisles), the
  controller is the benchmark's, and the vehicles are the benchmark's (1 m/s, no battery).
- **The `wait_only` and `standard` rows are identical in every column**, including the number of SimPy steps. No
  deadlock and no stuck wait occurred in these runs, so the standard policy's extra decisions (make way, reroute, step
  aside) were never taken, and the table says nothing about what the standard policy costs or saves against `WaitOnly`:
  the two rows are one measurement printed twice. With four vehicles per fleet one vehicle is still in a traffic wait at
  the end of the 8 hours under both.
- **Parking trips confound the comparison with free flow.** The parking moves differ between reservation and free flow
  and they are many: with four vehicles per fleet the pick-up fleet makes 1,411 parking moves under reservation and
  1,404 under free flow, with three 764 and 695, with two 77 and 304, with one 28 and 109. Where a vehicle is when it is
  given its next mission therefore differs between the rows for reasons that are not rows. At one vehicle per fleet
  free flow is slower (72.9 against 76.6 pallets per hour) while it waits for nothing, which a closed row cannot
  explain, and the 109 parking moves can. The table cannot separate these effects.
- **What the gap against free flow is made of.** Pallets per hour under reservation against free flow: +5.1 % (one
  vehicle per fleet, free flow lower), -1.4 % (two), -10.1 % (three), -7.9 % (four). The mean mission time (drop-off
  and pick-up) exceeds free flow's by 0.7 and 4.0 s (one), 1.7 and 3.4 s (two), 6.6 and 4.5 s (three) and 7.0 and 4.5 s
  (four), a mean of 2.4, 2.6, 5.6 and 5.8 s. The mean time a mission spent in a traffic wait is, for a row and for
  anything else, 2.5 and 0.0 s (one), 1.8 and 1.0 s (two), 2.3 and 2.7 s (three), 1.6 and 4.0 s (four). By mean mission
  time, then, waits for a row account for about 41 % of the excess at three vehicles per fleet and 28 % at four, and the
  other waits (on the aisles and at the nodes that feed the rows) for 49 % and 70 %, the rest (a tenth at three, a
  few percent at four) is not waiting; at one and two vehicles the excess is within what the parking trips can explain,
  and the shares are not meaningful (the row waits exceed the excess at one). Waiting is nearly all of the excess in
  mission time at three and four vehicles, but the loss in throughput
  (7.9 % at four) is smaller than the excess in mission time (about 14 % of free flow's mean mission time of 40.5 s),
  so a wait does not turn one for one into lost throughput: the area's fill and empty sequence bounds it too.
- **Rows closed.** The share of time that a row's zone is held under reservation (0.67 at four vehicles per fleet)
  and the share of time a vehicle stands on a row's nodes under free flow (0.57 to 0.63) are not the same quantity and
  are not to be subtracted.

So the earlier reading, that "the cost of a closed row" is the whole difference against free flow, stays withdrawn. In
this area and at this one run per configuration, waits for a row are a minor part of the loss at four vehicles per fleet
and a larger part at three, and the comparison with free flow, which is not a feasible alternative (vehicles overlap),
only bounds what reservation control costs in the area.
### What this evidence does not show

- The worlds are those of `lane_support`'s geometry (rows of 1 m pitch between two aisles of junctions 2 m apart). Since
  the fix round of plan 2 (Task C) a part of them has a parking area per fleet with `NearestParking`, a trapezoidal
  profile with a minimum gap, and vehicles of 1.6 m. Still absent: a battery and a charging station, node capacities
  above 1 (but the parking nodes'), a router other than the shortest-distance one, a second dispatch controller;
  plan 3's plant geometry, slots and two-lane backbones are not tested here. The parking areas are two nodes beside the
  source and the sink, one place per vehicle, away from the rows and the aisles, not the plant's arrangement of parking
  along the backbones; the through fleet never parks.
- The lane checks are made after every domain event, on the monitor's body model; a configuration that breaks a rule
  between two events and restores it before the next is not seen (as for plan 1's monitor).
- In the worlds that draw pre-emption the dispatch gives missions to vehicles of the drop-off and pick-up fleets on a rest
  or make-way move (not to the through fleet's); the missions of the drop-off fleet start at the source and enter no row
  first, so a rest move that passes the junctions of a row and is pre-empted by a mission that enters that row is a case of
  the pick-up fleet only, and of its worlds without a parking area (with one, its rest moves end beside the sink); the
  stress does not count it apart. The case of W69 (a mission that pre-empts a rest move on the junction of its own row) is
  shown by the tests of W69; the stress shows only that no pre-empting world broke the lane checks. The case W69 leaves open (a vehicle that a make-way move leaves idle on a junction, given a mission into
  that row before a rest slot moves it) is shown by none.
- `WaitOnly` resolves no deadlock, and most runs with two-way aisles end early in a head-on deadlock on an aisle; the
  stress's coverage of rows under `WaitOnly` comes mostly from the worlds with `loop` and `crossing` aisles.
- A deadlock counts as one with a row when a row's zone is held by a vehicle of the deadlocked set, or held and needed
  by one; that says a row is part of the cycle, not that the lane rule caused it. No monitor check failed in any of
  them.
- The throughput benchmark measures one controller (the plant's sequence in miniature), one area and one run per
  configuration, with no replications; under free flow vehicles overlap physically, so the difference against it bounds
  what reservation control costs in this area, of which the waits for a row are one part, and its parking moves differ
  from the other rows' (the cost of a closed row); free flow is not a feasible alternative.

## Gates

Task 26, on bigboss (macOS, arm64), on the tree of its commit (base `6396d5bc`), other sessions running on the machine:

- `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000` exits 0 with the base's figures
  (`5020d4fc`) exactly: 600 runs, 0 raised, 0 monitor violations; failed 91 (`deadlock` 73, `battery_depleted` 18);
  `ReservationController` runs 300: traffic waits 10,631, resolved deadlocks 3,098, stuck waits 479. No world of the
  run has a row, so every router call asks once, as before.
- `uv run --all-extras pytest -n auto -p no:cacheprovider`: 7,428 passed, 1 skipped; total coverage 99.37 %
  (`lanes.py`, `travel.py`, `mission.py`, `fleet.py`, `view.py` and `policies.py` at 100 %). Plan 1's gate tests
  `test_three_transfers_keep_the_018_times` (`test_builders.py`, `test_stock_slots.py`), the route oracle and the
  idle-search oracle pass unchanged; no pinned time, fingerprint, digest or fixture changed.
- `uv run --all-extras ty check src` and `ruff check` / `ruff format --check` clean.

Task 27, on bigboss (macOS, arm64, 12 cores), on the tree of its commit (base `6feb1632`), other sessions running on
the machine (load averages 7 to 13):

- `uv run --all-extras python benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6`: **exit 1**, ten
  monitor violations of one lane check (Lane evidence: a step aside onto a junction); no exception, no timeout, every
  run ended. The gate of Step 5 is not met.
- `uv run --all-extras python benchmarks/lane_throughput.py --hours 8 --jobs 4`: exit 0, every configuration run for 8
  simulated hours (Lane evidence).
- `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000 --jobs 6`: exit 0 with the base's
  figures exactly after the monitor split: 600 runs, 0 raised, 0 violations; failed 91 (`deadlock` 73,
  `battery_depleted` 18); `ReservationController` runs 300: traffic waits 10,631, resolved deadlocks 3,098, stuck waits
  479.
- `uv run --all-extras pytest -n auto -p no:cacheprovider`: 7,524 passed, 1 skipped; total coverage 99.37 %; 253.67 s
  at a load near 10 (Task 26: 7,445 in 206 s on a quieter machine; the new tests add about 160 s of CPU, the 40 runs of
  the lane stress most of it). A first run on an earlier tree failed `tests/execution/test_replay.py` (the known
  load-sensitive test; 6 of 6 pass alone) and `test_large_fleet_benchmark.py::test_a_run_cut_by_its_budget_exits_two`,
  because `lane_safety.py` left its `SIGALRM` handler installed in the worker; it now puts the previous one back, and
  `test_lane_benchmarks.py` checks it.
- `uv run --all-extras ty check src`, `ruff check src tests benchmarks` and `ruff format --check src tests benchmarks`:
  clean. `test_random_worlds.py` passes unchanged (151).

Task 27's follow-up (a step aside chooses no lane node and no junction of a lane), on bigboss (macOS, arm64, 12 cores),
on the tree of its commit (base `a8731835`), other sessions running on the machine (load averages 8 to 12):

- `uv run --all-extras python benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6`: **exit 0**, no
  monitor violation, no exception, no timeout, every run ended (Lane evidence, the lane stress). The gate of Step 5 is
  met.
- `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000 --jobs 4`: exit 0 with the base's
  figures exactly: 600 runs, 0 raised, 0 violations; failed 91 (`deadlock` 73, `battery_depleted` 18);
  `ReservationController` runs 300: traffic waits 10,631, resolved deadlocks 3,098, stuck waits 479.
- `uv run --all-extras pytest -n auto -p no:cacheprovider`: 7,525 passed, 1 skipped, 1 failed
  (`tests/execution/test_replay.py::test_kpi_replication_replayed_at_full_is_verified`, the known load-sensitive test,
  with the lane stress running beside it; 6 of 6 pass alone); total coverage 99.37 %, `travel.py` at 100 %; 276 s. The
  idle-search and route oracles, `test_random_worlds.py`, `test_lanes.py`, `test_lane_worlds.py` and
  `test_lane_routes.py` pass.
- `uv run --all-extras ty check src`, `ruff check src tests benchmarks` and `ruff format --check src tests benchmarks`:
  clean.

Fix of the review of `a8731835`, on bigboss (macOS, arm64, 12 cores), on the tree of the commit that records it (base
`8dfcdbe8`), other sessions running on the machine:

- `benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6`, with and without `--no-row-corridors`, and
  `benchmarks/lane_throughput.py --hours 8 --jobs 4`: not run on this tree; the step-aside rule of `8dfcdbe8` was
  narrowed next (R7'), and the runs were made on `62f68fb0` and on the final tree (Lane evidence).
- `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000 --jobs 6`: exit 0 with the base's
  figures exactly: 600 runs, 0 raised, 0 violations; failed 91 (`deadlock` 73, `battery_depleted` 18);
  `ReservationController` runs 300: traffic waits 10,631, resolved deadlocks 3,098, stuck waits 479.
- `uv run --all-extras pytest -n auto -p no:cacheprovider`: 7,536 passed, 1 skipped; total coverage 99.37 %; 199.27 s
  at a load near 7.
- `uv run --all-extras ty check src`, `ruff check src tests benchmarks` and `ruff format --check src tests benchmarks`:
  clean. `test_lanes.py` (30), `test_lane_worlds.py` (50), `test_lane_benchmarks.py` (11), `test_random_worlds.py`,
  `test_large_fleet_benchmark.py` and `test_layout_safety.py` pass (287 together).

Ruling R7' (a step aside avoids only the junctions of the row its travel's tail enters), on bigboss (macOS, arm64, 12
cores), on the tree of its commit (base `9efb1526`), other sessions running on the machine:

- `benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6` and `benchmarks/lane_throughput.py`: not run on
  this tree; run once on the final tree (Lane evidence, the lane stress and the cost of a closed row). Quick checks: the
  ten seeds of item 1 and `lane_safety.py --worlds 80 --first 9940000 --jobs 6` (exit 0; Lane evidence, item 1).
- `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000 --jobs 4`: exit 0 with the base's
  figures exactly: 600 runs, 0 raised, 0 violations; failed 91 (`deadlock` 73, `battery_depleted` 18);
  `ReservationController` runs 300: traffic waits 10,631, resolved deadlocks 3,098, stuck waits 479.
- `uv run --all-extras pytest -n auto -p no:cacheprovider`: 7,539 passed, 1 skipped; total coverage
  99.36 % (`travel.py` and `lanes.py` at 100 %); 253 s.
- `uv run --all-extras ty check src`, `ruff check src tests benchmarks` and `ruff format --check src tests benchmarks`:
  clean. The idle-search and route oracles, `test_random_worlds.py`, `test_lanes.py`, `test_lane_worlds.py`,
  `test_lane_routes.py`, `test_staging.py`, `test_lane_benchmarks.py` and the step-aside tests of `test_travel.py`,
  `test_traffic_scenarios.py`, `test_deadlock.py`, `test_idle_traffic.py` and `test_wait_route_state.py` pass
  (1,347 tests together).

Task 28 (part), on bigboss (macOS, arm64), on `e4c2b19f`:

- `benchmarks/layout_safety.py --worlds 200 --first 100000`: exit 0, output identical to the base's (`5020d4fc`): 1,200
  runs, 161 `deadlock`, 18 `battery_depleted`; 21,232 waits, 5,911 resolved deadlocks, 932 stuck waits; no violation.
- The overhead gate on CPython 3.14.3: u90 -25.1 % against the released 0.12.0 (limit +5 %) and +7.8 % against the
  stripped build (limit +12.5 %); u95 -23.5 % and +7.9 %: pass.

Task 31, on `f1bfb5b4`: the whole suite 7,588 passed, 1 skipped, total coverage 99.38 %; `cd studio &&
pnpm typecheck && pnpm test` exit 0; `ruff check`, `ruff format --check` and `ty check src` clean.

Task 32, on bigboss (macOS, arm64, 12 cores), on the tree of the commit that records it (code of `83389e75`, other
sessions running on the machine, load averages 18 to 21):

- `uv run --all-extras zensical build`: "No issues found". `scripts/check_docs_links.py`: all internal links resolve (59
  pages). `tests/test_docs_run_blocks.py` and `tests/test_docs_links.py` pass: every `{ .run }` block runs (the
  intralogistics page's five blocks equal the five examples; the new block of the fleet-layer guide executes).
- `uv run --all-extras ruff check src tests benchmarks examples docs` and `ruff format --check` on the same paths: clean
  (509 files formatted); `uv run --all-extras ty check src`: all checks passed.
- `cd studio && pnpm typecheck && pnpm test`: exit 0 (nothing in `studio/` was changed by this task).
- `uv run --all-extras pytest -n auto -p no:cacheprovider`: 7,588 passed, 1 skipped, 36 warnings in 215.74 s; total
  coverage 99.37 % (floor 99 %). `tests/execution/test_replay.py` did not fail in this run.

Gates on the final tree, on bigboss (macOS, arm64, Apple M4 Pro, CPython 3.14.3), with other sessions running on the
machine (load averages 10 to 19), on a `git archive` copy of `7dfd1933` (`/tmp/sim-stage4/g7dfd1933`) unless stated; the
outputs are in `/tmp/sim-stage4/final/` and are not in the repository:

- `benchmarks/layout_safety.py --worlds 1000 --first 100000` (`layout_safety_1000.txt`): **exit 0**, 6,000 runs, none
  raised, none not returned, none with the queue not empty, no monitor violation; failed 1,007 (`deadlock` 989,
  `battery_depleted` 18, none of the other kinds; the 18 are the runs of the undersized worlds 100017, 100041 and
  100087); events 7,672,853; `ReservationController` runs 3,000: traffic waits 107,877, resolved deadlocks 32,286, stuck
  waits 4,989; missions concluded 100,223; 486 s. Against the base (`5020d4fc`: 107,879, 32,289, 4,986, events
  7,672,890, missions 100,225) the failure counts are equal and the three measures moved by W66 in part, as Changed
  expectations says. On `83389e75` (before the fix wave, R1 and W66) the output equals the base's exactly
  (`layout_safety_1000_83389e75.txt`). With `--worlds 100 --first 100000` the final tree gives 600 runs, `deadlock` 73,
  `battery_depleted` 18, traffic waits 10,624, resolved deadlocks 3,097, stuck waits 479 (the base: 10,631, 3,098, 479),
  and `--worlds 200` was last measured on `e4c2b19f`, equal to the base.
- `benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6` and `--first 9942000`: exit 0 both, no violation
  (Lane evidence, the lane stress).
- `benchmarks/lane_throughput.py --hours 8 --jobs 4`: exit 0 (Lane evidence, the cost of a closed row).
- `benchmarks/large_fleet.py --until 600 --slice 600 --digest` (`large_fleet_600.txt`): completed, 4.99 s of wall clock
  at a load of 17 (base `5020d4fc`: 4.78 s, `bb3ee95f`: 4.85 s; report only), 44,518 events, orders submitted 179 and
  completed 125, 316 waits, no deadlock, failures none, fingerprint
  `2493a01a68db71f0eb1c80e58621a0a9fc5d5dcebb6cd80017359fedc379e302`, equal to the base's.
- The PyPy lane (PyPy 3.12, an environment of its own, as plan 1, Task 20 ran it) on `83389e75` (its tests and sources of
  the lane equal to those of `62f68fb0`): exit 0, 7,455 passed, 24 skipped, 8 warnings in 1,465.73 s, at a load of 19
  at the start and 10.7 at the end (`pypy_83389e75.txt`). On `7dfd1933`: 7,482 passed, 24 skipped, 8 warnings in 1,435 s, exit 0.
- Studio, on `bb3ee95f` (`studio-gates-bb3ee95f.md`): `pnpm typecheck` and `pnpm test` pass (trace 400, playback 24,
  scene 271, export 15, viewer 86); the browser specs pass on macOS (96); the map screenshots equal the Linux baselines in
  the Playwright container (14 passed), run without updating them. After R1 (`fd9eed9c`) the implementer ran `pnpm
  typecheck && pnpm test` again (exit 0); the browser specs and the container comparison were not run again on
  `7dfd1933`.
- The overhead gate on CPython 3.14.3 was run on `e4c2b19f` (Task 28 above) and not on `7dfd1933`.
- The whole suite on `7dfd1933`, by the implementer of the last commit: 7,615 passed, 1 skipped, total coverage 99.38 %.

## Decisions

The decisions of the plan (D1 to D8 of `plan-common.md`), the rulings of the coordinator during the work (R1 to R11),
Davide's partial ruling on W66, and the decisions that Tasks 26 to 28 and 31 took where the plan left a choice open. The design's section 4 records each D
under a W id; Davide confirmed W36, W37 and W46 to W48 on 2026-12-02, and on 2026-12-05 he confirmed the others as a whole (blanket confirmation).

Decisions of the plan:

| Plan | Design | Decision | Built by | Davide |
|---|---|---|---|---|
| D1 | W37 | The lane zone covers the access nodes as well as the positions (capacity 1, `hold_back`); `StagingArea` refuses any other declaration. Amends companion G-34, A-22, F-13 | Tasks 25, 27 | confirmed 2026-12-02 |
| D2 | W37 | The junction of each access node is a service node: no vehicle rests there | Tasks 25, 27 | confirmed 2026-12-02 |
| D3 | none of its own (§5.6, W16: a route inside a row is the holder's path) | Routers know nothing of rows; every route of the fleet layer avoids lane nodes except a fixed head and tail, the plain route is kept when it already has that shape | Task 26 | confirmed 2026-12-05 (blanket confirmation) |
| D4 | W38 | `Truck` has `capacity` positions, all served from the dock's node, with no internal geometry; "no internal positions" is read as "no internal geometry" | Task 28 | confirmed 2026-12-05 (blanket confirmation) |
| D5 | W47 | `assign` and `charge` may name a vehicle on a rest or make-way move (the move is interrupted) | plan 1, Task 9 | confirmed 2026-12-02 |
| D6 | W48 | A charge to a station with no available place joins its first-in first-out queue | plan 1, Task 9 | confirmed 2026-12-02 |
| D7 | W46 | A holder's service is `Holder.service(...)`, which returns phases; `LEAVING` is a timed phase at the holder; `service_time` draws nothing | plan 1, Tasks 8, 9 | confirmed 2026-12-02 |
| D8 | W36 | Schema 1.2 and `layered-v3` apply exactly to bundles with a target of kind `stand`, `rack`, `staging_area`, `dock` or `production_line`; layout files keep 1.0 and 1.1; a `truck` is never placed | Task 22 | confirmed 2026-12-02 |

Rulings of the coordinator, by id (the text of each is below, under the task it concerns, except where given here):

- **R1** (Task 27, Step 3): **decided by Davide on 2026-12-05, option 1** (design W67). The coordinator had left it
  open: the fallback of excluding rows from corridor derivation applied only if a pair of records differed with
  corridors derived and not, and as planned it was a layout-file field (files 1.2, an exception to D8). Davide chose
  the option the controller recommended: the reservation controller derives no corridor through a staging row's nodes
  when it starts the run, with no layout-file field; files keep 1.0 and 1.1, bundles do not change, and only models with
  a staging area change. The evidence (lane stress, 2,000 worlds from 9940000, on `62f68fb0`): with row corridors,
  `WaitOnly` rows held over 60 s 42, rest-slot `Wait` answers 3,649, missions 47,135; without them, 21, 641 and
  50,355; no violation either way; deadlock failures 1,610 against 1,618. The rule counts every node of a corridor,
  its ports included, so a corridor that touches a row only at a port (a position joined to a node outside the rows,
  an access node of capacity 2) is not derived either, unlike the test-only patch that preceded it, which looked at
  the interior nodes only (`test_lanes.py::test_a_corridor_that_touches_a_row_at_a_port_is_not_derived`); and a chain
  through a row is dropped whole (Result, limits; R11).
- **W66 in part** (decided by Davide on 2026-12-05; it was a follow-up of the final review, I2, and of Task 27's
  finding c): stage 2's ruling 23 stays (the stock rest slots are asked at every `VEHICLE_IDLE` and `PLACE_FREED` and
  retry a vehicle that must move), and its retry gap is fixed in stage 4. `_progressing` (`policies.py`) counted only a
  vehicle busy outside a traffic or operational wait, so a ready vehicle whose mission starts at the end of the round
  did not count, and when it was the only other vehicle the slot answered None instead of `Wait` and nothing asked
  again: a vehicle left on a service node (in a row, holding it) stayed to the horizon (seed 9940056 before R1). Now a
  vehicle in `View.ready_vehicles()` counts too; a vehicle in a retry delay (`View.delayed`) or whose charge request is
  queued at a full station is not ready and still does not count, and no query is added. Tested by
  `test_stock_slots.py::test_the_rest_slot_retries_while_the_only_other_vehicle_is_ready` (a built world: before, the
  sink's node held and the other vehicle's wait stuck, no mission concluded; now `Wait` at 0.0, the move at 1.0, the
  mission concluded), `::test_a_vehicle_in_its_retry_delay_does_not_count_for_the_retry` and
  `::test_a_vehicle_queued_at_a_full_station_does_not_count_for_the_retry`. The three extra stuck waits over 1,000
  worlds of `layout_safety.py` come with no new failure kind: the failure counts are unchanged. A vehicle in a retry
  delay is still not counted (Result, limits). Whether the rest decision is taken once per
  mission or charge, as in 0.18.0, stays open until plan 3's first profile (design W66).
- **R2** (Task 26): the direction of a departure is kept in the executor's own record; the protocol
  `departed(agv, node)` is unchanged. The reason: plan 2 changes no signature of plan 1, and plan 3b reads it as it is.
- **R3** (Task 26): the stock dispatch slots ask both reachability checks, so they are usable with every holder. The
  reason: a slot that proposed what a holder refuses would fail the run `invalid_decision`; for buffers `check_reachable`
  answers `None`, and the figures of `layout_safety.py` did not move.
- **R4** (Tasks 26, 27): a row held by a vehicle with no mission is not failed by the round; the lane monitor counts it.
  The reason: a vehicle with no way out at that instant may stay, and a failure would end runs that a later instant
  resolves.
- **R5**: commits carry no attribution or session trailer. The reason: the assignment overrides the trailer that plan 1's
  constraints name.
- **R6** (Task 28): a profile without `limits` uses `travel_time` for the truck's bed times. The reason: the only
  built-in profile with kinematic limits is the trapezoidal one, and the plain `travel_time` profiles of the tests would
  otherwise be refused a truck.
- **R7** (Task 27 fix): a step aside never chooses a lane node or a node joined to one. The reason: the first run of the
  stress showed ten waits for a row on a junction, caused by a step aside onto it. **R7'** narrowed it, and it is the rule
  in force: a step aside leaves out the lane nodes and the two junctions of the row its travel's tail enters. The reason:
  R7 removed every in-aisle target from two-way aisles and turned resolvable deadlocks into failures (377 to 399 under the
  standard policy), and D2 concerns only a travel that will claim a lane zone, which is a travel with a tail.
- **R8** (Task 28): an emptied battery at a truck fails the run `battery_depleted`. The reason: W8 and plan 1's battery
  rule win over the brief's letter, which had a `ValueError`.
- **R9** (Task 31): the components trace fixture uses chunks of 2,000 events. The reason: the brief's 200 was written for
  the short traffic example; about seven chunks still exercise a seek across chunks, and the expected values are ten
  times smaller (725 KB and 664 KB).
- **R10** (final whole-plan review): one fix wave for the review's findings that are not Davide's: `revoke` checks the
  followers it re-points and refuses `unreachable`; a heading near 360 degrees is taken as 0 in one helper; two staging
  areas over one node are refused; `View.first_free` answers None for a retired holder; the row-junction helper is
  private; the evidence is worded as the runs show it; follow-ups carry owners. `Side` keeps its name. The reason: small
  code changes, gated by `layout_safety.py`; the rest decision (I2) and the third option for R1 (I3) went to Davide.
- **R11** (review of R1, 2026-12-05): a corridor chain through a row is dropped whole, its stretch outside the row
  included, and this is recorded as a known limit (Result, limits) rather than refined now. The reason: the plant's
  geometry and every evidence world give each junction three or more neighbours, where the chain ends at the junction;
  refining the rule (deriving the outside stretch as a corridor of its own) is for Davide to decide.


Rulings of the coordinator on the open choices of Task 26 (2026-12-04):

- **R2, the departure record.** The direction of a departure is kept in the executor's own record; the protocol
  `departed(agv, node)` of `TravelHost` and `MissionRules` is unchanged (plan 3b, Task 42, reads
  `MissionRules.departed(agv, node)` as it is). `MissionExecutor` keeps, per vehicle, the tail of the travel in progress
  (set by `_travel` while the travel runs) and the entry (the lane and the tail the vehicle entered its row by). A
  departure from the junction of the travel's tail records that tail as the entry (a simple route that ends with the
  tail reaches its access node only from that junction); a departure from the entry's access node clears the entry
  unless the travel in progress goes along that tail (any other route leaves the access node for the junction).
  `test_a_departure_into_the_row_keeps_the_record_and_one_out_to_the_junction_clears_it` departs from `SA0` into the
  row and later out of it to `SJ0`: only the second clears the record.
- **R3, the stock dispatch slots.** `_servable` (`policies.py`) asks both checks: the origin holder's
  `check_reachable(origin, agv, "pick_up")`, and the destination's through `view.first_free(destination, agv)`, so a
  candidate carries its own position. A request whose destination has no free position at all is still skipped at
  once. For buffers `check_reachable` answers None and every value is as before (the gate below). Tested by
  `test_a_stock_dispatch_slot_never_proposes_what_the_holders_refuse` for `NearestIdle` and `RoundRobin`.
- **R4, a row held by a vehicle with no mission.** The round does not fail it: a vehicle for which the standard search
  finds no node at the instant it becomes idle may stay, and the stock rest slots retry (`Wait`) while another vehicle
  is busy outside a wait or ready (W66 in part, below). Tested by `test_a_row_held_by_a_vehicle_with_no_mission_is_not_failed_by_the_round`. The
  count of rows held without a mission (vehicles in a retry delay reported apart) belongs to Task 27's lane monitor.

Rulings of the coordinator for Task 28 (2026-12-04):

- **R6, a speed profile without `limits`.** `limits` exists only for a `KinematicProfile` (`speed.py:116-125`). For a
  profile that is not one, the truck's phases take `speed_profile.travel_time(length / 2, load_weight, level)` for the
  loaded travel in and `speed_profile.travel_time(length / 2, 0.0, level)` for the unloaded travel out; a time that is
  not positive and finite raises `ValueError` naming the type. A `KinematicProfile` keeps `(length / 2) / v_max` from
  `limits(load_weight, level).v_max`, and a `v_max` that is not positive and finite raises `ValueError` naming the type.
  The level passed in both cases is a share of the battery capacity (the level now over the type's capacity at the
  service's start, 1.0 for a type without a battery, W41). `service_time` asks both at a level of 1.0. Tested for both
  kinds of profile by `test_a_drop_off_into_a_truck` (parametrized),
  `test_a_profile_without_limits_is_asked_for_the_travel_time_of_half_the_bed` and the two tests of a bad speed or time.

Decisions of Task 28 that the plan left open:
- **An emptied battery at a truck (R8, ruling of the coordinator after the review of `e4c2b19f`; design W8 and plan 1's
  battery rule win over the brief's letter).** `Truck.service` reads the level as the travel executor does: it calls
  `agv._fail_if_emptied(moving=True)` (a battery that the idle power drained since the last accounting overdraws, or a
  level of exactly 0, fails the run `RunFailure(battery_depleted)`), then `agv.accrue_idle_power()`, then reads
  `battery.level_pct` (the share of `battery.capacity`, as `routing.py`, `view.py` and `travel.py` do). The `ValueError`
  naming the type remains only for a profile that answers a bad speed or time at a positive level. Tested by
  `test_an_emptied_battery_at_a_truck_fails_the_run_as_battery_depleted` (two vehicles, idle power, the second waits for
  the lock) and `test_a_battery_at_exactly_zero_fails_the_run_at_a_truck`.

- **The dock's heading** is the facility direction of studio map §6.3, which `layout/auto.py` held as the private
  `_direction`; it is renamed `facility_direction` so that the dock's `outline` can read it without importing a private
  name. Its behaviour and the placement of every other kind are unchanged (no pinned hash moves).
- **A truck is retired by `depart()`**: the pallets are removed first (`pallet.removed` in index order, each raising
  `POSITION_FREED`), then `truck.departed`, then `entity.retired`; `depart()` also refuses a position with an exit
  reservation (naming the mission), since `remove_pallet` would refuse it after earlier pallets were removed.
- **A transport request whose destination is a retired truck** is not handled here: `Fleet.assign` refuses its
  positions (`holder_retired`) and a round that applies it fails as `invalid_decision`. Plan 3's truck admission owns
  closing such requests before a truck departs.

Decisions of Task 26 that the plan left open:

- **A leg whose vehicle stands on its goal is not travelled, tail or not**, in all four places that shortcut it
  (`TravelExecutor.travel`, `MissionExecutor._travel`, `Fleet._reachable`, `MissionExecutor.reaches_next`; the view
  answers the router's cost of the one-node route). The vehicle stays in its row and leaves it later by the side it
  entered; `Fleet.assign` composes the loaded leg of such a mission with the start node's head, as the executor travels
  it. Tested by `test_a_leg_on_its_goal_is_not_travelled_and_the_vehicle_leaves_by_the_side_it_entered`.
- **"A head and a tail in one lane"** is told inside `lane_route` from the view's graph: the lane nodes joined by arcs
  to the head's access node reach the tail's access node. `lane_route` keeps the brief's signature (the travel reads
  only `TravelHost`, which has no map of nodes to lanes). The walk is exact because the lane resolution (Task 25's
  `resolve_lanes`, fix of the review of `1a2632f2`) refuses at activation, with a `LayoutError` naming the area, the
  row and the nodes, a position joined in either direction to a node of another row of the area or of another
  staging area, and a junction that is a node of another area's row (one area's own rows were already kept apart by
  the access-node check). Each area checks the areas resolved before it, so the first to resolve its lanes refuses.
- **A pallet on the vehicle's own row node** (fix of the review of `1a2632f2`): `View.route_cost` and `energy` compose
  a leg from a position whose node is the vehicle's start node inside a row with the vehicle's head, as
  `Fleet.assign` does (the leg to the pallet is not travelled), not with the reversed pick-up approach; so the stock
  dispatch slots no longer propose such a transfer when the fleet would refuse it `unreachable`.
- **`lane_route` answers None without a router call** also for an origin that is a lane node and starts neither the
  head nor the tail, and for a destination that is a lane node without a tail: no route has the shape then. So the idle
  search never asks the router for a lane node, and the view's "a lane node that is not the vehicle's gives `inf`"
  follows from the same rule.
- **No route resumes along a tail.** A vehicle that stopped inside the tail of its own travel would find no route for
  the retry (head and tail in one lane). This cannot occur under the built-in controllers: the claim of the leg onto
  the junction includes the lane zone (hold-back), so no in-row leg waits after it.

Rulings of the coordinator for Task 27 (2026-12-04):

- **R1, Step 3's fallback.** It applies only if a pair of records actually differs with corridors derived and not; if
  triggered, it is not implemented and the differing pair goes to the maintainer (it is an exception to D8). Outcome:
  of Step 2's twelve pairs one differs (`two_way` under the standard policy), through a corridor over no row, which the
  fallback would not change; but the stress shows the corridors over rows interfering with the lanes (a row held to
  the horizon under `WaitOnly`; Lane evidence, the comparison without them). The fallback was not implemented; layout
  files keep 1.0 and 1.1. Decided by Davide on 2026-12-05 (R1 above, W67): rows are left out of corridor derivation
  by the controller, with no layout-file field.
- **R4, rows held by a vehicle with no mission.** Counted by `LaneMonitor` over `HELD_BOUND` = 60 s, the episodes in a
  retry delay (`Fleet.delayed`) reported apart; printed by `LaneRunRecord` (`held`, `held_delayed`, `longest_hold`)
  and `lane_safety.py`. Evidence only, no failure.
- **R7', the junctions a step aside avoids.** `8dfcdbe8` left every lane node and every node joined to one out of
  every step aside's search, which removed every in-aisle target in `two_way` aisles and turned resolvable deadlocks
  into failures. The search of a step aside leaves out the lane nodes and the two junctions (`Lane.junctions`) of the
  row that the travel's tail enters; a travel without a tail leaves out nothing beyond what it did before `8dfcdbe8`.
  The row is found from the tail, the host's lane nodes and its graph; no protocol changes (Lane evidence, item 1).
- **Termination.** Every scenario run of the new tests is bounded by 100,000 SimPy steps, every stress run by
  1,000,000, every throughput run by 1,000,000 per simulated hour (`lane_worlds.bounded`, `StepLimit`); a run that
  reaches its bound fails its test and makes the scripts exit non-zero. The rest slot's `Wait` answers and the moves
  that end where they started are counted.
- **`WaitOnly`.** The lane cases under `WaitOnly` are the ones that prove the lane rule; each Step 2 case states the
  outcome under each policy. A `RunFailure(deadlock)` of the stress is not a lane-rule violation unless the monitor
  reports one; deadlocks are counted by aisle style, with and without a row involved.

Decisions of Task 27 that the plan left open:

- **The monitor split.** `tests/intralogistics/random_worlds.py` gains `TrafficMonitor`, plan 1's monitor without a
  `WorldSpec`: its geometry is a `Reference` (graph, capacities, zones, corridors derived or not, parking areas and
  their users, nodes no corridor is derived over) that a subclass gives, and `extents` and `plain` describe the
  vehicles. `Monitor(TrafficMonitor)` builds the reference from the spec exactly as before; `LaneMonitor` extends
  `TrafficMonitor`. No result of the random worlds changes: `test_random_worlds.py` passes unchanged and
  `layout_safety.py --worlds 100 --first 100000` gives the base's figures (Gates). The brief's `FullReplay` and
  `PalletInvariants` are the base's two replays (from the first event and from the initial state) and its pallet
  check, recorded as violations rather than raised.
- **A row involved in a deadlock**: a vehicle of the deadlocked set holds the row's zone, or needs it while another
  holds it. A claim onto a junction needs the zone whether or not the row is free, so a zone that is needed and held by
  nobody does not count.
- **The random lane world** (`lane_worlds.py`): each area is `lane_graph`'s geometry with prefixed node ids, the areas
  side by side joined by two two-way roads; the source and the sink hang below the first and last area, each with a
  two-way yard chain where the drop-off and pick-up vehicles start; through vehicle `i` shuttles along one aisle (area
  `i % areas`, start aisle or end aisle in turn); every type has a minimum gap of 0; the dispatch slot answers
  `Wait(now + 1)` for a vehicle whose move ended at this instant where it started, as the stock rest slots skip it.
- **Step 1's networks** are a two-ended row of buffers whose roads close a loop, so that neither the dead-end rule nor a
  staging area (which refuses a zone over the positions only) decides the claims.
- **The throughput world** adds a parking area on a spur off each return aisle, where the fleet's vehicles start
  (`ParkingArea.arrive` before activation), with `NearestParking` as the rest slot: with `StayInPlace` and no node to
  make way to, a vehicle idle on the top of an aisle closed the other fleet's way round and the 4-vehicle runs jammed
  within minutes, which measures the miniature world, not a closed row.

Decisions of the fix of the review of `a8731835`:

- **A wait for a row** is a traffic wait whose claim needs a row's zone that another vehicle holds (the replayed zone's
  `reserved_by`): a wait's resources are every item of its claim not yet held, blocked or not, and the claim onto a
  junction always carries the zone. A wait whose claim needed a free row's zone and the row's corridor, held by another
  vehicle, was counted apart (`corridor_waits`, R1's phenomenon) until R1 removed the corridors through rows and the
  count with them; both features that speak of a vehicle waiting for its row use the first definition. `lane_throughput.py` splits each mission's waits the same way.
- **A lane wait off a node** (the waiting body on no node) is a monitor violation, not skipped.
- **The stress exits 1 on any failure kind but `deadlock`**: these worlds have no battery, so `battery_depleted`, like
  `stalled` and `invalid_decision`, is a defect of the world or its controller. It also lists the runs with no mission
  concluded in their last 300 s.
- **The throughput benchmark's dispatch** gives a mission to an idle vehicle or to one on a rest move with nothing
  queued (D5, W47: the mission pre-empts the move), so that parking trips do not take vehicles from work.
