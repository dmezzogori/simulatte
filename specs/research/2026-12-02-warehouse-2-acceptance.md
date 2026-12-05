# Warehouse release, plan 2: acceptance record

Branch `feature/warehouse`, design `specs/2026-12-02-warehouse-design.md`, plans `plans/2026-12-02-warehouse-2*.md`.
Each task of plan 2 that changes or deletes a test of plan 1, or runs a gate, adds to this record.

## Result

Plan 2 (Tasks 21 to 32) is implemented on `feature/warehouse`. Its code is that of the head of stage 4: `83389e75`
with the fix wave of the final review, ruling R1 (W67) and W66 in part; the commit of Task 32 and those after it add the
documentation, the amendments to five documents and this record. Tasks 21, 29 and 30 were built by plan 1.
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
  standard policy with an independent monitor (Lane evidence). The monitor reports no violation in the 2,000-world
  stress (measured on `8dfcdbe8`; re-run on the final tree). The lane stress, the large benchmarks and the other long gates are re-run on the final tree by the controller:
  their entries in Gates are placeholders until then, and the figures in Lane evidence marked as older are replaced then.
- The decisions D1 to D8 and the rulings of the work are in Decisions. R1 was decided by Davide on 2026-12-05 (design
  W67): the reservation controller derives no corridor through a staging row. It changes only models with a staging
  area (the components example's trace fixture and map frame lose the three corridors over its rows; Changed
  expectations); `layout_safety.py --worlds 100 --first 100000` gives the base's figures exactly and the layout bundle
  hashes of the components example are unchanged (Gates, R1).

Open for Davide:

- **D4 (W38).** A `Truck` has `capacity` positions all served from the dock's node; it awaits his confirmation.
- The rulings R2 to R9 below were taken by the coordinator and await his confirmation.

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
  the stock rest slots do not listen. So a vehicle left on a service node whose way out only that delayed vehicle could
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

**To be re-run on the final tree.** The output below is the run on the tree of `8dfcdbe8`. The fix of the review of
`a8731835` changes no simulated behaviour of these worlds, but it changes what the script prints: "waits for a row"
counts only the waits whose claim needs a row's zone that another vehicle holds (the claim onto a junction always
carries the zone, so the count below includes waits with the row free: on seeds 9940000 to 9940011 under `WaitOnly`
97 counted, of which 44 for a held zone, 8 for a free row whose corridor another vehicle holds and 45 with the row free
and something else blocking); it adds the waits for a free row whose corridor is held, the simulated time by policy,
the runs with no conclusion in their last 300 s and the runs that failed with a kind other than `deadlock` (exit 1);
and the step-aside rule of `8dfcdbe8` has since been narrowed (R7', item 1 below), which changes the standard runs.

`uv run --all-extras python benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6`, on the tree of the
follow-up fix of the step aside (base `a8731835`), 2,048 s of wall clock (11,330 s of CPU), load averages 8 to 12 from
other sessions: **exit 0**. The output follows, without the four lists of seeds by outcome (1,232, 399, 768 and 1,601
seeds) and the exit line, which the command prints:

```
worlds 2000 (seeds 9940000..9941999), runs 4000, events 25718437, SimPy steps 10128121 (most in one run 11987)
runs that raised 0, runs that did not return within the limit 0, runs that did not end within 1000000 steps 0, runs with monitor violations 0
wall-clock limit 600 s per run, 2048 s, jobs 6
outcomes: failed deadlock 1631; returned (horizon) 2369
  wait_only: failed deadlock 1232, returned (horizon) 768
  standard: failed deadlock 399, returned (horizon) 1601
violations 0
waits for a row 34280 (all traffic waits 452421); missions concluded 167565
deadlocks by aisle style: runs; reports resolved with a row / without, unresolved with a row / without; runs failed deadlock with a row / without
  wait_only loop: runs 419; reports 0 / 0, 0 / 97; failed 0 / 97
  wait_only loop+two_way: runs 223; reports 0 / 0, 7 / 208; failed 7 / 208
  wait_only loop+crossing: runs 215; reports 0 / 0, 0 / 173; failed 0 / 173
  wait_only two_way: runs 471; reports 0 / 0, 41 / 381; failed 41 / 381
  wait_only two_way+crossing: runs 231; reports 0 / 0, 3 / 226; failed 3 / 226
  wait_only crossing: runs 441; reports 0 / 0, 0 / 96; failed 0 / 96
  standard loop: runs 419; reports 0 / 1350, 0 / 0; failed 0 / 0
  standard loop+two_way: runs 223; reports 155 / 5377, 0 / 48; failed 0 / 48
  standard loop+crossing: runs 215; reports 0 / 2310, 0 / 0; failed 0 / 0
  standard two_way: runs 471; reports 630 / 6787, 14 / 269; failed 14 / 269
  standard two_way+crossing: runs 231; reports 207 / 5619, 2 / 66; failed 2 / 66
  standard crossing: runs 441; reports 0 / 1251, 0 / 0; failed 0 / 0
  both policies loop: runs 838; reports 0 / 1350, 0 / 97; failed 0 / 97
  both policies loop+two_way: runs 446; reports 155 / 5377, 7 / 256; failed 7 / 256
  both policies loop+crossing: runs 430; reports 0 / 2310, 0 / 173; failed 0 / 173
  both policies two_way: runs 942; reports 630 / 6787, 55 / 650; failed 55 / 650
  both policies two_way+crossing: runs 462; reports 207 / 5619, 5 / 292; failed 5 / 292
  both policies crossing: runs 882; reports 0 / 1251, 0 / 96; failed 0 / 96
wait_only: moves that ended where they started 0 (runs 0), rest slot Wait answers 3649 (runs 95), rows held without a mission over 60 s 42 (in a retry delay 0), longest 868.3 s
standard: moves that ended where they started 37 (runs 9), rest slot Wait answers 3472 (runs 263), rows held without a mission over 60 s 1 (in a retry delay 0), longest 125.1 s
feature: worlds where a run exercised it, runs that exercised it (wait_only, standard)
  a drop-off in a row: 1981, 3722 (1741, 1981)
  a pick-up from a row: 1936, 3199 (1263, 1936)
  a wait for a row: 1931, 3327 (1401, 1926)
  two rows of one area held at once: 1358, 2203 (855, 1348)
  a drop-off side and a pick-up side at once: 1286, 1908 (630, 1278)
  a junction passed while a vehicle waits for its row: 1490, 2197 (726, 1471)
  a row left while a vehicle waits for it: 1235, 1807 (599, 1208)
  a rest move out of a row: 1481, 2341 (864, 1477)
  a make-way move: 1481, 1481 (0, 1481)
  a make-way move out of a row: 1, 1 (0, 1)
  a step aside: 928, 928 (0, 928)
  a give-up: 23, 23 (0, 23)
  a stuck wait: 865, 1023 (697, 326)
  a deadlock resolved: 1270, 1270 (0, 1270)
  a deadlock with a row: 366, 410 (51, 359)
  a deadlock unresolved: 1232, 1631 (1232, 399)
  a move that ended where it started: 9, 9 (0, 9)
  a Wait answer of the rest slot: 295, 358 (95, 263)
  a row held without a mission beyond the bound: 40, 40 (39, 1)
  two areas: 1005, 2010 (1005, 1005)
HELD wait_only: 9940052 (557.3 s), 9940056 (861.5 s), 9940060 (823.9 s), 9940077 (286.6 s), 9940150 (549.8 s), 9940162 (829.3 s), 9940221 (787.5 s), 9940227 (665.8 s), 9940245 (684.7 s), 9940261 (833.4 s), 9940298 (763.6 s), 9940358 (109.1 s), 9940440 (868.3 s), 9940482 (810.6 s), 9940553 (863.2 s), 9940619 (779.4 s), 9940645 (663.0 s), 9940670 (843.7 s), 9940743 (708.1 s), 9940765 (496.5 s), 9940774 (419.6 s), 9940795 (769.2 s), 9940840 (343.6 s), 9941035 (688.2 s), 9941039 (618.4 s), 9941040 (867.1 s), 9941046 (682.5 s), 9941070 (701.7 s), 9941128 (602.8 s), 9941341 (759.8 s), 9941437 (759.5 s), 9941566 (73.2 s), 9941664 (747.7 s), 9941690 (842.5 s), 9941706 (847.3 s), 9941775 (832.6 s), 9941819 (831.6 s), 9941867 (617.2 s), 9941898 (829.2 s)
HELD standard: 9941089 (125.1 s)
RETURNED MOVES standard: 9940448 (2), 9940628 (1), 9940637 (1), 9940856 (1), 9940928 (10), 9941075 (4), 9941108 (4), 9941457 (10), 9941759 (4)
```

Every run ended: none raised, none reached the wall-clock limit (600 s), none reached the bound of 1,000,000 SimPy steps
(the most any run took is 11,987), and the monitor reports no violation. Every failure is `deadlock`: 1,232 of the
2,000 `WaitOnly` runs and 399 of the standard runs. The gate of Step 5 (exit 0) is met after the follow-up fix of item
1; item 2 is a second finding, evidence only (R4):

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
   search. The run above is on its tree: exit 0, but against Task 27's run failed `deadlock` under the standard policy
   rose from 377 to 399 (in `two_way` aisles every aisle node between B and T is a junction, so a vehicle there lost
   every in-aisle target; seed 9941695 failed at 86.4 s with 7 missions instead of 225.2 s with 13, seed 9940078 at
   47.6 s with 5 instead of reaching the horizon with 48), deadlock reports with a row / without, resolved, went from
   1,048 / 23,365 to 992 / 22,694 and unresolved from 17 / 360 to 16 / 383, moves that ended where they started from
   26 in 7 runs to 37 in 9, the rest slot's `Wait` answers from 3,731 in 279 runs to 3,472 in 263, waits for a row
   34,648 to 34,280, traffic waits 456,584 to 452,421, missions concluded 168,310 to 167,565; `WaitOnly` was equal (no
   step aside there). It could also leave out a node joined to a position, which is no junction.

   The rule now (R7'): a travel with a tail does not step aside onto either junction of the row its tail enters
   (`Lane.junctions`, found from the tail's access node, the host's lane nodes and its graph by
   `lanes._row_junctions`); a travel without a tail searches as before `8dfcdbe8` (lane nodes are never candidates of
   the search, `lane_route`). With no lanes nothing changes, so `layout_safety.py` keeps the base's figures. Quick
   checks on the R7' tree (the 2,000-world run waits for the final tree): the ten seeds under the standard policy show
   no violation and 3 runs failed `deadlock`, 9941020 at 292.0, 9941317 at 830.8 and 9941695 at 226.3 (Task 27's tree:
   10 violations, the same 3 failed, at 288.2, 830.8, 225.2; `8dfcdbe8`: no violation, 4 failed); `lane_safety.py
   --worlds 80 --first 9940000 --jobs 6` exits 0 with no violation, standard failed `deadlock` 20 and missions
   concluded 4,930 (Task 27's tree 21 and 4,921, `8dfcdbe8` 23 and 4,891; `WaitOnly` 51 failed and 1,928 missions
   under all three). `test_lane_routes.py::test_a_step_aside_avoids_only_the_junctions_of_the_row_its_travel_enters`
   pins the step aside of a vehicle on EB with a tail (to SNK, the junction EJ0 refused) and without one (to EJ0), and
   `test_lanes.py::test_a_step_aside_does_not_stop_a_vehicle_on_a_junction` runs seeds 9941020 and 9941695.

   The rule removes the step aside that caused these ten waits; it does not by itself establish D2 for every wait. That
   the waits for a row stay off the junctions is what the stress's monitor checks, not what a rule guarantees; apart
   from these ten, no run in evidence shows a vehicle waiting for a row on its junction. What the runs do show is a
   vehicle waiting on a junction for something else. Seed 9940111 on the tree of `8dfcdbe8`, replayed in the final
   review: D-2 steps aside along a0_EB, a0_EJ0, a0_ET, ..., and from 410.43 waits on a0_EJ0 for a0_ET, held by T-1,
   until the deadlock at 414.03. It waits on row 0's end junction for an aisle node, not for a row, and while it waits
   there it blocks that row's way out by the end side. (An earlier version of this record cited this seed as a wait
   for a row on a junction mid-move; the replay does not show that.)
2. **A row held for the rest of the run (R4, `WaitOnly`).** 42 episodes in 39 `WaitOnly` runs, the longest 868.3 s,
   none in a retry delay; one under the standard policy (125.1 s). Seed 9940056 (one area of 1 row by 5, `loop`): D-0
   drops off at P0_0 at 38.48 and is idle there with nothing to do (the area is full). At that instant its way out,
   P0_0->SA0, is blocked by `corridor:a0_EA0`, the corridor over row 0, which P-1 still holds the other way: P-1 left
   the row by EA0 and waits on the junction EJ0, the corridor's port, for ET, held by the idle P-0. `StayInPlace`
   finds no node and answers None rather than `Wait`, because no vehicle counts as progressing (P-0 has just been
   given a mission that starts at the end of the round; P-1 is in a traffic wait). Nothing asks the rest slot again:
   P-0 then waits on EB for row 0, P-1 behind it, and under `WaitOnly` no make-way move frees them, so D-0 holds row 0
   with no mission until the horizon (861.5 s). The same world with the corridors over rows removed from derivation
   (the test stand-in of Step 3) holds no row: see the comparison below. Two things combine: a corridor over a row
   that a vehicle keeps while it stands on the row's junction blocks the way out by the other end; and the stock rest
   slot's retry rule does not count a vehicle whose mission is about to start. Davide ruled on both on 2026-12-05: R1
   (W67) for the first, W66 in part for the second (see Decisions).

Moves that ended where they started: none under `WaitOnly`, 37 in 9 runs under the standard policy. The rest slot's
`Wait` answers: 3,649 in 95 `WaitOnly` runs, 3,472 in 263 standard runs. Deadlocks by aisle style, with a row involved
(its zone held by a vehicle of the set, or held and needed by one) and without: under `WaitOnly` every failure in worlds
with only `loop` or `crossing` aisles has no row involved (97, 173 and 96 runs), and 51 of the 1,232 have one, all in
worlds with `two_way` aisles; under the standard policy 1,008 of the 24,085 deadlock reports have a row involved, and 16
of the 399 failures, all in worlds with `two_way` aisles. The monitor reports no violation in any deadlocked run: under
`WaitOnly` a deadlock is an outcome, not a breach of the lane rule.

### Corridors over the rows in the stress

Before R1 the comparison was committed as `lane_safety.py --no-row-corridors` (with the test-only patch
`lane_worlds.corridors_left_out` and the monitor's reference told), and
`test_lane_worlds.py::test_a_corridor_over_a_row_keeps_a_row_held_under_wait_only` pinned the deciding case: seed
9940056 under `WaitOnly` held row 0 for 861.5 s with 4 missions concluded with the corridors over rows, and held no row
with 97 missions concluded without them, with no monitor violation either way. On `62f68fb0` the two 2,000-world runs
from 9940000 gave, with and without the corridors over rows: `WaitOnly` rows held over 60 s 42 and 21, rest-slot `Wait`
answers 3,649 and 641, missions 47,135 and 50,355, deadlock failures 1,610 and 1,618, no violation either way; Davide
ruled on that evidence (R1). Since R1 the code does what the patch did: the patch, `--no-row-corridors` and
`run_lane_world(row_corridors=)` are removed, and
`test_lane_worlds.py::test_with_no_corridor_through_a_row_no_row_is_held_under_wait_only` pins seed 9940056 as the code
now runs it: no row held, 97 missions concluded, no violation. The monitor's count of waits for a free row whose
corridor another vehicle holds (`corridor_waits`) is removed with its feature: no corridor runs through a row, and the
monitor's derivation check covers the rule. **The lane stress is re-run on the final tree** and recorded here with that
commit. The table below is the earlier comparison, made by an uncommitted
script with a regex that matched these worlds' prefixed ids, the monitor's own corridor check set aside, on Task 27's
tree (`a8731835`, before the follow-up fix of the step aside, so the standard policy's counts with the corridors are
those of that run: 377 failed), 1,743 s; it is superseded by the two committed runs:

| | with the corridors over rows | without them |
|---|---|---|
| `WaitOnly`: failed `deadlock` | 1,232 | 1,236 |
| `WaitOnly`: rows held without a mission over 60 s | 42 in 39 runs, longest 868.3 s | 21 in 21 runs, longest 868.3 s |
| `WaitOnly`: rest slot `Wait` answers | 3,649 | 641 |
| standard: failed `deadlock` | 377 | 382 |
| standard: rows held without a mission over 60 s | 1 (125.1 s) | 0 |
| standard: rest slot `Wait` answers | 3,731 | 2,327 |
| standard: moves that ended where they started | 26 | 43 |
| standard: monitor violations | 10 runs | 10, in 9 runs (the same step aside onto EJ0) |
| waits for a row, both policies | 34,648 | 35,063 |
| missions concluded, both policies | 168,310 | 171,875 |

So the corridors over the rows do interfere with the lanes, though Step 2's cases do not show it: a vehicle that has
left a row and waits on its junction keeps the row's corridor, oriented outwards, and a vehicle still in the row cannot
leave by the other end meanwhile. With them the rest slot answers `Wait` 2.5 times as often and twice as many rows are
held to the horizon under `WaitOnly`; deadlock failures are about the same. Rows are still held without them (seed
9940143, held only without them: the vehicle leaving the row waits on its access node for its junction, where a
through vehicle stands, stuck behind a vehicle that `StayInPlace` left idle on the top of the aisle, which `WaitOnly`
never moves), and the ten violations remain.
This is the case design §5.6 names ("if they do, a row is excluded from corridor derivation"); Davide ruled for the
exclusion on 2026-12-05 (R1, W67), built in the controller without a layout-file field.

### Termination and rows held without a mission

Every run of this task is bounded and checked for ending: a scenario run of `test_lanes.py` and `test_lane_worlds.py` by
100,000 SimPy steps (each takes under 1,000), a run of the stress by `lane_worlds.STEP_LIMIT` = 1,000,000 SimPy steps
(the most any of its 4,000 runs took was 11,987), a run of `lane_throughput.py` by 1,000,000 steps per simulated
hour (the busiest 8-hour run took 225,729). A run that reaches its bound is `"unended"` (`StepLimit`), fails its test,
and makes both scripts exit non-zero; `test_a_run_past_its_bound_of_steps_is_reported_unended` checks the path.

Ruling R4: `LaneMonitor` counts the episodes in which a vehicle with no mission in progress stands on a row's nodes for
longer than `lane_worlds.HELD_BOUND` = 60 s (a vehicle leaves a row of at most 6 positions in at most 16 s at the lowest
speed drawn, its rest move asked for at once; 60 s leaves room for the waits of its way out), and reports apart the
episodes during which the vehicle stood out a retry delay (`Fleet.delayed`: a mission's `TRAFFIC_WAIT` or a charge's
`CHARGING_WAIT`). `test_the_monitor_counts_a_row_held_without_a_mission` checks the count. The stress counted 42
episodes in 39 `WaitOnly` runs (longest 868.3 s) and one under the standard policy (125.1 s), none in a retry delay; its
output above lists their seeds (`HELD`), and two causes are described with it.

### The cost of a closed row (Step 6)

**To be re-run on the final tree.** The fix of the review of `a8731835` changes the benchmark: a vehicle on a rest move
with nothing queued may be given a mission, which pre-empts the move (D5, W47), so a trip to park no longer keeps a
vehicle from work; the table splits each mission's traffic waits into waits for a row (a claim that needs a row's zone
another vehicle holds) and every other wait, and counts each fleet's parking moves. The table below is the earlier run
on Task 27's tree (`a8731835`, without those changes), every configuration for 8 simulated hours, exit 0; it is
superseded, and the reading under it is withdrawn until the new table is recorded: the review found that parking trips
(free flow's pick-up fleet parked 30 times in 2 h against 13 under reservation with one vehicle per fleet) and waits
that are not for a row (on the aisles, on SB) account for much of the difference this table shows.

```
one area of 3 by 11, loop aisles, 8 simulated hours per configuration, 22 s, jobs 4
vehicles per fleet | controller | hours run | pallets per hour | mean drop-off s | mean pick-up s | missions | lane wait mean s | lane wait p95 s | rows closed (share of time) | last conclusion s | waiting at the end | failures | steps | wall s
1 | wait_only | 8.000 | 76.6 | 40.5 | 44.1 | 1230 | 2.5 | 16.0 | 0.236, 0.224, 0.224 | 28785 | 0 | none | 71099 | 3
1 | standard | 8.000 | 76.6 | 40.5 | 44.1 | 1230 | 2.5 | 16.0 | 0.236, 0.224, 0.224 | 28785 | 0 | none | 71099 | 3
1 | free | 8.000 | 73.0 | 40.1 | 39.6 | 1175 | 0.0 | 0.0 | 0.226, 0.210, 0.151 | 28779 | 0 | none | 42170 | 1
2 | wait_only | 8.000 | 152.6 | 40.8 | 44.0 | 2442 | 1.8 | 12.0 | 0.474, 0.471, 0.453 | 28797 | 0 | none | 141948 | 7
2 | standard | 8.000 | 152.6 | 40.8 | 44.0 | 2442 | 1.8 | 12.0 | 0.474, 0.471, 0.453 | 28797 | 0 | none | 141948 | 7
2 | free | 8.000 | 155.2 | 39.2 | 40.1 | 2486 | 0.0 | 0.0 | 0.412, 0.385, 0.385 | 28798 | 0 | none | 89810 | 2
3 | wait_only | 8.000 | 213.0 | 46.9 | 41.1 | 3411 | 1.4 | 9.0 | 0.644, 0.637, 0.632 | 28797 | 2 | none | 217716 | 11
3 | standard | 8.000 | 213.0 | 46.9 | 41.1 | 3411 | 1.4 | 9.0 | 0.644, 0.637, 0.632 | 28797 | 2 | none | 217716 | 11
3 | free | 8.000 | 234.8 | 38.6 | 40.2 | 3756 | 0.0 | 0.0 | 0.579, 0.591, 0.599 | 28772 | 0 | none | 136849 | 3
4 | wait_only | 8.000 | 216.6 | 46.6 | 44.3 | 3465 | 1.2 | 12.0 | 0.652, 0.646, 0.642 | 28776 | 0 | none | 225729 | 12
4 | standard | 8.000 | 216.6 | 46.6 | 44.3 | 3465 | 1.2 | 12.0 | 0.652, 0.646, 0.642 | 28776 | 0 | none | 225729 | 12
4 | free | 8.000 | 247.9 | 38.6 | 40.5 | 3966 | 0.0 | 0.0 | 0.592, 0.623, 0.649 | 28799 | 0 | none | 155841 | 4
failures by kind: none
```

Its earlier reading ("the cost of a closed row" as the whole difference against free flow) is withdrawn; the new table
will say how much of the waiting is for a row.

### What this evidence does not show

- The worlds are those of `lane_support`'s geometry (rows of 1 m pitch between two aisles of junctions 2 m apart) with
  constant speeds: no kinematic profile, battery, charging station or parking area in the stress, one stock rest slot
  (`StayInPlace`) and one dispatch controller; plan 3's plant geometry, slots and two-lane backbones are not tested
  here.
- The lane checks are made after every domain event, on the monitor's body model; a configuration that breaks a rule
  between two events and restores it before the next is not seen (as for plan 1's monitor).
- `WaitOnly` resolves no deadlock, and most runs with two-way aisles end early in a head-on deadlock on an aisle; the
  stress's coverage of rows under `WaitOnly` comes mostly from the worlds with `loop` and `crossing` aisles.
- A deadlock counts as one with a row when a row's zone is held by a vehicle of the deadlocked set, or held and needed
  by one; that says a row is part of the cycle, not that the lane rule caused it. No monitor check failed in any of
  them.
- The throughput benchmark measures one controller (the plant's sequence in miniature), one area and one seed; under
  free flow vehicles overlap physically, so the difference against it bounds what reservation control costs in this
  area, of which the waits for a row are one part; free flow is not a feasible alternative.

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
  `benchmarks/lane_throughput.py --hours 8 --jobs 4`: **not run on this tree, to be re-run on the final tree** (the
  step-aside rule of `8dfcdbe8` is to be narrowed first).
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

- `benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 6` and `benchmarks/lane_throughput.py`: **not run on
  this tree**, to be re-run once on the final tree. Quick checks: the ten seeds of item 1 and `lane_safety.py --worlds
  80 --first 9940000 --jobs 6` (exit 0; Lane evidence, item 1).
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

Gates reserved for the controller, to be run on the final tree (after the maintainer's ruling R1) and recorded here with
the commit and the machine:

- `benchmarks/layout_safety.py --worlds 1000 --first 100000` (exit 0; the base's figures at the start of stage 4: 6,000
  runs, 989 failed `deadlock` and 18 `battery_depleted`, and for the reservation runs 107,879 waits, 32,289 resolved
  deadlocks and 4,986 stuck waits, no violation): run by the controller on the final tree.
- `benchmarks/lane_safety.py --worlds 2000 --first 9942000` (exit 0) and `benchmarks/lane_throughput.py --hours 8 --jobs
  4`: run by the controller on the final tree (`--no-row-corridors` is gone with R1).
- The PyPy lane, run locally as plan 1, Task 20 ran it: run by the controller on the final tree.
- `benchmarks/large_fleet.py` at a span of 10 simulated minutes against plan 1's figures (report only): run by the
  controller on the final tree.
- The browser specs of `studio/` and the overhead gate of CI on CPython 3.14 against both baselines: run by the
  controller on the final tree.

## Decisions

The decisions of the plan (D1 to D8 of `plan-common.md`), the rulings of the coordinator during the work (R1 to R9, and R11 of the review of R1),
Davide's partial ruling on W66, and the decisions that Tasks 26 to 28 and 31 took where the plan left a choice open. The design's section 4 records each D
under a W id; Davide confirmed W36, W37 and W46 to W48 on 2026-12-02, and the others await his confirmation.

Decisions of the plan:

| Plan | Design | Decision | Built by | Davide |
|---|---|---|---|---|
| D1 | W37 | The lane zone covers the access nodes as well as the positions (capacity 1, `hold_back`); `StagingArea` refuses any other declaration. Amends companion G-34, A-22, F-13 | Tasks 25, 27 | confirmed 2026-12-02 |
| D2 | W37 | The junction of each access node is a service node: no vehicle rests there | Tasks 25, 27 | confirmed 2026-12-02 |
| D3 | none of its own (§5.6, W16: a route inside a row is the holder's path) | Routers know nothing of rows; every route of the fleet layer avoids lane nodes except a fixed head and tail, the plain route is kept when it already has that shape | Task 26 | awaiting |
| D4 | W38 | `Truck` has `capacity` positions, all served from the dock's node, with no internal geometry; "no internal positions" is read as "no internal geometry" | Task 28 | awaiting |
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
