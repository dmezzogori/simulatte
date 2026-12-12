# Warehouse release, plan 4: acceptance record

Branch `feature/warehouse`, design `specs/2026-12-02-warehouse-design.md`, plan `plans/2026-12-02-warehouse-4-demand-and-policies.md`.
Each task of plan 4 that changes or deletes a test, or runs a gate, adds to this record.

## Result

Plan 4, the built-in demand generator and the named reference policies (Tasks 51 to 60), is accepted on the code of
`dd9ed5a2`, the head of stage 6 after the fix rounds of its reviews. Task 60 completed this record on 2026-12-08 and
changed no code: it ran the release gates, checked the companion and the design against what was built and amended
them, and filled Evidence and Decisions.

- **What is built.** In `simulatte.intralogistics.plant`: `draws.py` (the draw of each distribution form and P-04's
  index), `profiles.py` (profiles, the composer of D-22, the summaries, the mono-SKU calibration), `construction.py`
  (the automatic construction of profiles from three SKU classes), `generator.py` (`builtin_demand`, custom composers,
  `prepare_demand`, `demand_shares` and the demand report) and `reference.py` (a reference policy for every slot,
  `REFERENCE_POLICIES`, `policy` and `plant_controller`); three benchmarks (`plant_policy_safety.py`,
  `plant_deadlock_survey.py`, `plant_load.py`); two examples, a tutorial, the guide's sections, API pages, skills and
  the changelog (Task 59). Everything is additive (W2): no interface of plans 1 to 3 changed.
- **The gate of design §11, row 4.** The reference scenarios run with named policies only. SR-01's first order matches
  the chronology derived by hand under W88 before any run, 165 events with no difference (AC-55's re-run); SR-02
  charges as AC-48 says and confirms the first A mission at 814.1 s through `PLACE_FREED`; SR-03A-D holds AC-53 for its
  seed; SR-04 runs to `t_1` on its three seeds under `WaitOnly` with no failure and no deadlock (AC-54, measured).
- **Deadlocks under `WaitOnly` with the named policies** (W85's gate). None in P4-D18's 450 runs; none in 201 runs of
  SR-03A-D at constant demand and none in 200 under random demand (the gate allowed 10 of each, of W71's first residual
  only). `StandardTrafficPolicy` failed none of 943 runs over 22 families, resolving every deadlock that `WaitOnly` met
  with more vehicles a fleet (four families, 38 failures under `WaitOnly`); the guide names it for larger fleets and
  fleets that charge. W88 makes SR-01's single line wait about 77 % longer for a pick-up (1529.3 s against 865.9 s
  over 50 runs) while completing slightly more orders, and costs nothing on SR-04.
- **Legality.** No `invalid_decision`, `stalled` or wait for a row in the suite's 40 drawn worlds and the benchmark's
  1,000 (Gates: the benchmark's 1,000 worlds again on `dd9ed5a2`, every count equal to Task 56's).
- **Acceptance cases** (Evidence). The ten cases plan 4 owns have their tests or record and pass, and its three
  regressions too; with plan 3's table every case of §17 has its test.
- **Release gates** (Gates). All pass on `dd9ed5a2`: the whole suite, 9,049 passed with coverage 99.41 %; lint, format
  and types clean; the documentation builds; the no-subscriber overhead on CPython 3.14.3 within both limits (at worst
  +6.9 % against a limit of +12.5 %), at a load below 2; the legality benchmark's 1,000 worlds exit 0 with every count
  equal to Task 56's; the PyPy lane, 8,914 passed on its first run.
- **After the acceptance review.** Its findings were fixed in `442535cb` (code and tests) and in the documents: a
  prepared configuration's calibration is stale after an edit of its parameters (D-48), a construction made under
  other parameters is refused by `check` and `prepare_demand` (D-49), and the report's ranking orders exact shares
  with ties in master order (D-47). The whole suite passes on it (Gates).
- **Demand across interpreters.** One observation, AC-31's plant on seed 20261129: the same profiles and the same
  demand trace hash on CPython 3.12.8, 3.14.3 and 3.15.2 and PyPy 3.12.15. It shows no difference where one could have
  appeared; it is not a guarantee, and W53 stands.
- **Changed expectations.** No expectation about the library changed. Three tests of plans 1 to 3 pin more because
  plan 4 added to what they enumerate (the docs' run blocks and the plant package's exports), listed with the
  refactorings that changed none.
- **Amendments.** Companion, "Amendments from plan 4": X-24 (the draw of each form), §2.2's computed values, D-22 and
  D-43 to D-45 (the draws and the checks as built), D-48 and D-49 (what is saved and when a calibration is stale),
  D-51 to D-54 (exact ties, the search and its record), D-60 (composers), §15 (distances, ties, indices, helpers, W88,
  the registry), F-34 (when rows are released, what a wait for a row is), G-38 (`aisle_crossing`), §16.3, the rates of
  G-36 measured again, and the Appendix A line G-35 lacked (W84). Design, "Amendment at the end of plan 4": every
  decision of plan 4 checked, §6.4 and §6.5 as built, §10 and §11 row 4, and the status line.

Open, and for whom:

- **Davide.** W88 and the rulings of the stage (Decisions) were taken on his delegation or by the stage's controller
  and are his to overturn. P4-D5, which the plan named as deserving his ruling, has none and stands as built.
- **A later release.** An index for the reference policies' storage scan and for `PlantView.orders()` (P4-D17); a rule
  for routes that cross a rack aisle (`aisle_crossing`); the swap of W84; a stuck wait to the horizon as a failure
  (W82).
- **Plan 5.** The plant drawn in Studio.
- **Not verified.** Drawn demand across interpreters beyond the one observation; CPython 3.13 and the browser specs on
  the final tree; plant runs with vehicles of positive length; `aisle_crossing` under `StandardTrafficPolicy` (its two
  worlds were `WaitOnly` worlds and were not rerun); the CI workflows on this branch (nothing was pushed).

## Changed expectations

Checked by Task 60 with `git diff 7cf385da..HEAD -- tests/` (`7cf385da` is the base of stage 6, the code plan 4 started
from): seven test files of plans 1 to 3 changed, and no test of plans 1 to 3 was deleted. No expectation about the
library's behaviour changed. Three tests changed what they pin because plan 4 added to what they enumerate; the other
changes refactor tests (the two refactorings the plan allows among them) or add tests, and change no expectation.

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/test_docs_run_blocks.py::test_intralogistics_run_blocks_match_example_files` | the examples page embeds six scripts, `intralogistics_simple.py` to `plant_warehouse.py` | eight: the two new plant examples, `plant_reference.py` and `plant_user_policy.py`, follow in document order | Task 59 (`01e299d2`), design §8 |
| `tests/test_docs_run_blocks.py::test_the_run_blocks_of_the_fleet_layer_guides_execute` | `plant.md` has 4 `{ .run }` blocks (the count is the escape guard) | 6 | Task 59 (`01e299d2`), design §8: the guide's sections on the generator and the reference policies |
| `tests/core/test_public_api.py::test_the_plant_package_exports_its_configuration_and_its_entry_points` | the expected subset of `plant.__all__` | the same subset and `builtin_demand`, `prepare_demand`, `demand_shares`, `DemandReport`, `Composer`, `REFERENCE_POLICIES`, `policy` and `plant_controller` (every name asserted before is still asserted) | Tasks 54 to 56, added by Task 59 (`01e299d2`), design §6.4 and §6.5 |

The other changes, with no expectation changed:

- `tests/intralogistics/plant/test_sr01.py` and `test_chronology.py` (`43536d63`, Task 57's commit of its own):
  `run_sr01` gained `controller=` and `demand=` with plan 3's defaults, and plan 3's AC-55 comparison became the
  function `compare(fixture, recorded, by_vertical=False)` with `expected_kpis`, `assert_run_kpis` and
  `assert_window_kpis`. The values that `test_ac55_sr01_order_1_matches_its_chronology` pins (171 events, `env.now`
  3600, order 1's deadline 2400, arrival 1800, lateness and yard wait 0, dock stay 252.3, C time 42.05) are pinned as
  before; removed lines are lines moved into the shared functions.
- `tests/intralogistics/plant/test_sizing.py` (`4ade5f14`, Task 54's fix round): `test_sr01_worked_sizing`'s
  dictionary of expected values moved to the module constant `SR01_SIZING`, unchanged, so that AC-42 reuses it.
- `tests/intralogistics/plant/support.py` (`0336f8c3` and `3e437d74`, Tasks 54 and 56): it re-exports `FixedComposer`,
  `SR01_POLICIES`, `named_controller` and `AsFirstWorded` from `named.py`; no helper of plan 3 changed.
- `tests/intralogistics/test_examples.py` (`01e299d2`, Task 59): three tests added for the two new examples; no test
  of the earlier examples changed.

The fix after the acceptance review (finding I1: the calibration's fingerprint covers the calibration's parameters
in simplified mode) moved two expectations of plan 4's own tests, both because the fingerprint's content changed, and
no other: `test_calibration.py::test_a_two_sku_profile_calibrates_to_alpha_one` compares the record's fingerprint with
`fingerprint(TWO, 2, settings(percentage="75"))` instead of `fingerprint(TWO, 2)`, and
`test_generator.py::test_ac31_constructed_shares_replications_and_an_edit` with `fingerprint(profiles, 6, composition)`
(twice, before and after the edit) instead of `fingerprint(profiles, 6)`. The ranking of tied shares (finding M1)
changed no pinned value: no test pinned the order of a tie. The pinned hashes of the examples and the tutorial are
unchanged (both plant examples run again and printed them).

Plan 4's own tests whose expectations moved during the stage (fix rounds after reviews) are in the task reports and
the "Reference policies" and "Scenario runs" sections above: the legality counts split by congestion (Task 56), and
`shape_of`'s lane rule (Task 57, `827c1fd0`, which relabelled 5 rows of `sr04x-drawn` and 1 of `sr04-shared` from
`lane` to `residual`).

## Demand across interpreters

Task 60, 2026-12-08, recorded as documentation and not as a gate (W53, companion D-04). One observation: the plant of
the fourth determinism run, AC-31's plant and that of `examples/plant_reference.py`
(`test_named_scenarios.drawn_config()`: `prepare_demand(test_generator.ac31_config()).config`, SR-01 with 12 SKUs,
code shares 0.2, 0.3, 0.5, pallet shares 0.5, 0.3, 0.2, four profiles, degrees 1 to 2, simplified mode at 45 %, `Q` 6,
interarrival exponential(600), lead 1200 s equal to `k`, `profile_seed` 9960710), one seed (`run.seed` 20261129), the
named policies (`named_controller(config)`), the built-in demand (`builtin_demand()`), run to 3600 s. On bigboss (Apple
M4 Pro, macOS 27.2.1, arm64), code of `dd9ed5a2`, each interpreter in its own environment made outside the worktree
(`UV_PROJECT_ENVIRONMENT=/tmp/t60bench/venv-<python> uv sync --dev --python <python> --frozen`, the project installed
editable from the worktree), by a scratch script run with `uv run --frozen --python <python>` (kept under the stage's
git-ignored `scratch60/interp/`, with its outputs), load averages 2.65 before and 2.60 after.

| Interpreter | Construction (attempts; saved profiles' hash) | `sigma` | Orders issued | Run | `demand_trace.sha256` |
|---|---|---|---|---|---|
| CPython 3.12.8 | 1; `44e9745e6292b08d…` | 0.38494153156599814 | 5 | to 3600, no failure, 4,055 steps | `sha256:99395afec5c2f53c48c7f63e6e84db599c3d78c92a5fa680309a7d16404114ce` |
| CPython 3.14.3 (the project environment) | 1; `44e9745e6292b08d…` | 0.38494153156599814 | 5 | to 3600, no failure, 4,055 steps | the same |
| CPython 3.15.2 | 1; `44e9745e6292b08d…` | 0.38494153156599814 | 5 | to 3600, no failure, 4,055 steps | the same |
| PyPy 3.12.15 (8.0.1) | 1; `44e9745e6292b08d…` | 0.38494153156599814 | 5 | to 3600, no failure, 4,055 steps | the same |

**They agree.** The four interpreters constructed the same profiles (D-44's `randint` and `sample` and D-45's
`gammavariate` from `profile_seed`; the degrees drawn were 1 and 2), calibrated the same `sigma`, and drew the same five
orders: issues 678.03, 910.75, 1176.26, 2822.95 and 3534.81 s, four orders of six pallets of SKU `1` and one of
`[("6", 1), ("11", 5)]`, which exercised D-22's Dirichlet and one `binomialvariate`. Every field the script printed is
equal but the interpreter's name. This is one seed and five orders: it shows no difference where one could have
appeared (`randint` was rewritten in 3.14, `sample` in 3.13, `binomialvariate` changed in 3.15, PyPy's samplers are its
own), and it is not evidence that drawn demand agrees across interpreters for other seeds or plants. Nothing is
changed: D-04 and W53 stand as written, and identical demand across interpreters still comes from a recorded trace.

## Reference policies

Task 56 (`plant/reference.py`; Task 55's area assignment, storage and retrieval policies are in the same module and
the registry). Recorded on 2026-12-07.

### The registry

`REFERENCE_POLICIES`, read-only, by slot in the order of the plant's slots; a name is the class name (P4-D13).
`policy(slot, name, **params)` builds one; `plant_controller(...)` takes a name or an object per slot and fills no
slot it is not given (W7).

| Slot | Names |
|---|---|
| `area_assignment` | `AssignAtRelease` |
| `storage` | `RandomFreeSlot`, `RandomNearestSlot` |
| `retrieval` | `RandomPallet`, `FifoPallet`, `NearestPallet`, `FarthestPallet` |
| `missions_ab` | `ByAppointmentNearestVehicle` |
| `missions_c` | `ByAssignmentNearestVehicle` |
| `rest` | `NearestParking` (not `StayInPlace`, W75) |
| `charging` | `ThresholdThenFull`, `EnergyAware` |
| `traffic` | `WaitOnly`, `StandardTrafficPolicy` |
| `routing` | `ShortestDistanceRouter`, `FastestRouter`, `CongestionAwareRouter` |

`ByAppointmentNearestVehicle` carries W88's reservation in one method, `reserve`; `AsFirstWorded`
(`tests/intralogistics/plant/named.py`, not in the registry) turns it off for the measurements of Tasks 57 and 58.

### The legality argument, with the test that checks each line

| Line | Test |
|---|---|
| An A answer names a free vehicle of the right fleet (F-02, F-15) | `test_with_no_free_a_vehicle_a_b_request_is_served`, `test_a_charged_vehicle_is_free_when_it_leaves_its_station`, `test_reference_policies_never_decide_illegally` |
| ... a pallet on a stand without exit reservation (C-03) | `test_two_a_requests_ready_at_one_instant_go_by_ordinal` (a pallet whose A mission is confirmed is skipped) |
| ... a slot validated by the storage helper (K-06) | `test_the_storage_helpers_second_slot_when_the_first_is_in_a_held_aisle`; `PlantView.storage` validates every answer |
| ... finite routes (the network is strongly connected, plan 3 Task 37) | `test_network.py::test_generated_networks_are_sound`; `test_a_vehicle_at_infinite_distance_is_no_candidate`; the nearest vehicle from `start_node(agv, pick_up=...)` with ties within 1e-9 m: `test_the_distance_is_measured_from_where_a_mission_that_picks_up_there_starts`, `test_two_distances_within_1e_9_are_a_tie` |
| A B answer names an assigned order with residual (C-04), the position A-31 allows, an available pallet validated by the retrieval helper, and a row path the column rules keep free (A-21) | `test_two_b_requests_go_by_sequence_then_position`, `test_a_b_request_without_stock_gives_way_to_the_next_sku`, `test_reference_policies_never_decide_illegally` |
| A C answer names an order whose truck is at the dock, a pallet of its pick column without exit reservation (A-33), its truck's first free position (T-04), a row path A-33 keeps free, and respects dedication (F-03) | `test_the_c_slot_by_decreasing_row`, `test_the_c_slot_serves_the_docked_orders_by_assignment_sequence`, `test_the_c_slot_by_assignment_and_dedication` |
| No B or C answer names a position in a row held for its vehicle (F-34), so no vehicle of these policies waits for a row | `test_a_held_row_is_never_assigned` and its three scripted cases, `test_retrieval_is_not_asked_when_the_row_is_held_for_every_free_b_vehicle`, `test_three_rows_of_a_column_at_once`, `test_the_row_rule_under_shared_management`, `test_the_row_rule_keeps_fleet_c_out_of_the_dock_deadlock`; every answer checked when made |
| No A or B answer names a slot in an aisle held for its vehicle (W77); the oldest request is served (W78, W86, W88) | `test_a_held_aisle_is_never_assigned`, `test_a_request_passed_over_is_confirmed_at_aisle_left`, `test_the_oldest_request_first_across_fleets`, `test_a_passed_over_request_keeps_its_place`, `test_w88_the_reservation`, `test_a_reserved_aisle_refuses_a_younger_b_request`, `test_a_refusal_for_the_row_alone_reserves_nothing`, `test_as_first_worded_reserves_nothing` |
| `AssignAtRelease` names an eligible order and a free area (A-11) and waits only to a later instant | Task 55's `test_reference_helpers.py` |
| `NearestParking` sends a vehicle to an area with an available place counting reservations (F-16), and in a valid plant never falls back: each fleet's parking capacity is at least its number of vehicles (G-35, X-12) | the legality worlds set `parking_capacity` to the fleet's count; `test_reference_policies_never_decide_illegally` |
| The charging guards (E-05; plan 1, Task 11, P4-D9) | the worlds with an active battery draw `ThresholdThenFull` or `EnergyAware`; no `invalid_decision` |
| `WaitOnly` and the routers take no barrier decision | by construction |

`StayInPlace` is plan 1's stock rest slot and is not a named rest policy of the plant (W75 as corrected): it does not
fail by construction; under `congestion` it sends a vehicle that ends a mission on a service node to the standard
search's node, so it behaves as a parking policy whose area can differ from `NearestParking`'s; under free flow it
leaves vehicles on service nodes, which with the aisle rule stops retrieval, and the plant stands still with no failure
and no warning. The registry has no row for it; the legality test and the benchmark draw rest policies from the
registry only.

### A wait for a lane zone

A `traffic.wait_started` whose resources name a lane zone is classified when it starts
(`tests/intralogistics/plant/test_policy_legality.py::lane_wait`): `held` when another vehicle holds one of those
zones (the reservation controller's ledger); `gated` when one of its blockers has an earlier pending claim on one of
them (the controller's gate: the blockers are the holders, then the vehicles whose earlier claims gate the wait); else
`bundled`. `held` and `gated` are waits for a row, which the reference policies never make (F-34); the legality test
and the benchmark fail on either. A `bundled` wait is a wait for the junction: a lane zone is claimed together with
the leg onto its junction (G-34), so a vehicle that waits for the junction's capacity, the zone free and asked for by
no one before, also names it. In `test_rows.py`'s three-vehicle dock case (seed 7144) with the named policies, C-3
twice waits on `C:0` for `C:1`, where C-1 and C-2 pass on their way to rows 3 and 2; the wait's resources name
`lane:SA0.0:1`, which nobody holds. Those two waits are pinned by
`test_the_row_rule_keeps_fleet_c_out_of_the_dock_deadlock[three]`. The coordinator ratified the reading on
2026-12-07 (rulings below) and asked for the `gated` case to be counted too.

### Rulings of the coordinator (2026-12-07, fix round 1 of Task 56)

- W88's scope is the slot's question, one call of `decide`, as the hand derivation under reading R takes it and as
  P4-D18's "the policy keeps no memory" requires; the code is kept, and the coordinator annotates W88's row.
- A request reserves an aisle when one of its candidates was refused for its aisle (held for the candidate's vehicle,
  or already reserved), also when that candidate was refused for its row as well; a candidate refused for its row
  alone reserves nothing (`test_a_refusal_for_the_row_alone_reserves_nothing`).
- `uses_helpers=False` raises only for the reference missions A and B slot, `ByAppointmentNearestVehicle`, which asks
  the helpers; `ByAssignmentNearestVehicle` asks none.
- "A wait for a lane zone" is a wait for the row, `held` or `gated` above, not a `bundled` one.
- The deadlock shape `aisle_crossing` (below) is recorded as a `WaitOnly` limit of aisles that routes cross; no rule is
  added.

### The legality worlds and the benchmark

The suite runs the 40 worlds of seeds 9960000 to 9960039 (`test_reference_policies_never_decide_illegally`, one test
per seed, each within a timeout of 180 s; measured at most 29.5 s a world without coverage, four workers): all 40 pass.
Only a world with `congestion` has a traffic controller that controls occupancy, so only those can wait or deadlock
and only they are evidence of F-34: 20 of the suite's 40 (11 under `StandardTrafficPolicy`, 9 under `WaitOnly`) and
524 of the gate's 1,000.

A world: the network drawn by plan 3's `test_network.random_config(seed)`; then, from `random.Random(f"{seed}/legality")`,
1 to 3 vehicles per fleet with the parking capacity of each fleet equal to its count, the management of A and B
(separate or shared) and of C (shared or dedicated), `congestion`, `Q` from 1 to 33, automatic profiles over 6 SKUs
(code shares 0.2, 0.3, 0.5, pallet shares 0.5, 0.3, 0.2, 1 to 4 profiles, degrees 1 to 1 or 2, `profile_seed` the
seed) with the stage's mono-SKU target (100 % for `Q` 1 or one-SKU profiles, else 45 % inside D-52's theoretical
interval, else its midpoint), a target utilisation `u` uniform in [0.3, 0.7) and the exponential mean interarrival `T`
that makes S-41's largest nominal fleet utilisation `u`, `k` the ceiling of `k_reference` with a constant lead time
of `k`, the battery inactive or active (`E_max` 1.8 kWh, 1.25 times the consumption of 4 hours at 1 m/s, 0.0001 kWh/m,
charging 0.001 kWh/s, initial charge uniform in [0.25, 1]), and one registry name per slot drawn uniformly (charging
only with an active battery). It runs 4 simulated hours (`run.warm_up` 0) with `PlantInvariants` and the plant's KPIs.

**The gate.** `uv run --all-extras python benchmarks/plant_policy_safety.py --worlds 1000 --first 9961000 --jobs 4
--limit 600`, under `timeout 7200`: exit status 0, 2743 s, median 7.9 s a world and at most 106.1 s, with invariants,
4 worker processes (`uptime` before: load averages 1.26 2.30 2.26; after: 3.84 4.40 4.45). Rerun after fix round 1
with the counts split by congestion, the `gated` waits and the shape `aisle_crossing`: the same outcome for every
world, exit status 0, 2745 s (median 7.8 s, at most 104.3 s; `uptime` before 3.96 3.31 2.84, after 4.03 4.61 4.57).
The counts below are the rerun's.

| Outcome | Worlds |
|---|---|
| completed | 811 |
| stood still (W82, `limit` 600 s, a value not measured) | 175 |
| `deadlock` | 5 |
| `battery_depleted` | 9 |
| `invalid_decision`, `stalled` | 0 |
| a wait for a row (`held` 0, `gated` 0), a deadlock in which a vehicle of the cycle holds a lane zone | 0 |
| cut by the wall-clock limit, raised | 0, 0 |

By congestion and traffic policy: with `congestion`, 524 worlds, `StandardTrafficPolicy` 258 (0 deadlocks, 2
depletions) and `WaitOnly` 266 (5 deadlocks, 2 depletions); under free flow, 476 worlds (their traffic slot drawn and
not used; no deadlock can occur), 5 depletions. (The first record of this section counted 506 and 494 worlds by the
drawn traffic policy, free-flow worlds included; corrected after the review.) By charging: `EnergyAware` 278 (0
deadlocks, 9 depletions), `ThresholdThenFull` 268 (4 deadlocks, 0 depletions), none (battery inactive) 454 (1
deadlock); rest `NearestParking` 1000 (5 deadlocks, 9 depletions). The battery is active in 546 worlds. Waits naming a
lane zone: `held` 0, `gated` 0, `bundled` 798.

No deadlock under `StandardTrafficPolicy`. The five under `WaitOnly`, with their diagnoses:

- Three of W71's first residual (four vehicles head-on across two two-place nodes): seed 9961490 at 14295.221
  (AB-1 and AB-2 hold `H0:0`, AB-3 and AB-4 `H0:1`, each pair asking for the other node; a cross aisle), seed 9961527
  at 1594.713 (AB-1 and AB-4 hold `B:5`, AB-3 and AB-5 `B:4`), seed 9961776 at 7762.171 (AB-2 and AB-3 hold `B:5`,
  AB-1 and AB-4 `B:4`); in the two on backbone B, the vehicles on `B:4` ask for `aisle:W0` with `B:5`.
- Two of the shape `aisle_crossing`, seed 9961007 at 2416.168 and seed 9961508 at 5009.212: a vehicle in a line's
  dead-end branch and a vehicle crossing a rack aisle. In 9961007, AB-2, on a rest move after a drop-off in staging, is routed
  from `W2:out` through rack aisle `W2` (by the cross aisles `X1:2` and `X0:2`) towards its parking and holds
  `aisle:W2`; AB-3, whose A mission into `W2` was confirmed before, has picked its pallet on the line node `L1` and
  waits there for `aisle:W2`; AB-2, free on its rest move, is then given the next pallet of `L1` (2396.9) and waits on
  `W2:in` for `A:3`, `L1` (the dead-end claim). Held: AB-2 `aisle:W2`, `W2:in`; AB-3 `L1`. Requested: AB-2
  `A:3~W2:in`, `A:3`, `A:3~L1`, `L1`; AB-3 `aisle:W2`, `A:3~L1`, `A:3`. 9961508 has the same diagnosis with AB-4 in
  place of AB-2 (its events were not traced). The
  aisle rule counts a vehicle crossing an aisle as in it, but cannot keep it out: the crossing begins after the A
  mission into the aisle was confirmed and before that vehicle claims the aisle. Neither names a lane zone. Ruled a
  `WaitOnly` limit of aisles that routes cross, with no rule added: the guide's known limits of traffic say that the
  aisle rule looks only at the aisle of the slot a mission serves, not at the aisles a route crosses (the item "A
  policy that queues vehicles for one rack aisle meets that limit"), and that a waiter for an aisle may stand on the
  capacity-1 line node `L1` (the item "A waiter for an aisle may stand on a capacity-1 node").

The nine depletions are all under `EnergyAware` (the default reserve 0 covers no rest or make-way move; plan 1's
docstring), four with `congestion` and five under free flow, seeds 9961106, 9961367, 9961512, 9961532, 9961546, 9961587, 9961798, 9961885, 9961990.

The 175 runs that stood still: none had a wait open at its end or a stuck wait, so each stood still by the second rule
(no mission concluded for at least the last 600 s). In 154 every pallet made had been delivered (A, B and C missions
equal, no wait): a lull in demand. In the other 21 pallets wait in the racks or in staging: in some the racks are full
of SKUs that the order holding the only area does not need, so the lines cannot store and the plant has nothing to do
(the drawn warehouse is small for the drawn demand), in others a vehicle charges with its next mission queued, or the
staged pallets wait for their truck. At the end of each of the 21, `ByAppointmentNearestVehicle` and
`ByAssignmentNearestVehicle`, asked once more, answer None: no change went unasked.

## Scenario runs

Task 57, first part (2026-12-07), CPython 3.14.3 on macOS (arm64). Every run below uses `plant_controller` with
registry names only (`named_controller(config)`: `SR01_POLICIES`, with `ThresholdThenFull` for SR-02) and
`builtin_demand(composer=FixedComposer())`, with `PlantInvariants` after every event, and so plan 3's lane checks and
W72's aisle check, since every one of these scenarios has `congestion`. The tests are in
`tests/intralogistics/plant/test_named_scenarios.py`. The missions slots of SR-02 and AC-53 are Task 56's recording
subclasses (`Checked`, `CheckedC`), which decide as the registry's classes do and record each question; the
determinism runs use the registry's classes themselves.

Before the tests, a refactoring that changes no expectation (its own commit, `test(plant): make the SR-01 run and the
chronology comparison reusable`): `run_sr01` takes `controller=` and `demand=`, and plan 3's AC-55 comparison is
`test_chronology.compare(fixture, recorded, by_vertical=False)`, with `expected_kpis`, `assert_run_kpis` and
`assert_window_kpis` for the KPIs; plan 3's test calls them and passes unchanged.

### AC-55 with named policies

`test_ac55_sr01_order_1_with_named_policies` compares SR-01's run to 3600 with the chronology derived by hand under
W88's reservation (`fixtures/sr01_order1_named_chronology.json`, the section "SR-01 order 1 chronology with named
policies, reading R (reservation)" below), by the shared comparison with rack positions compared by (rack, vertical,
level) (P4-D15).

**Outcome: the run agrees with the hand chronology on its first run, with no difference.** All 165 events happen once,
at the derived instants within 1e-9 s, in the derived order within each instant; the three `assumed_order` groups come
in the order assumed (so the plant does that work in the holders' hooks, as the derivation assumed); the missions carry
the derived vehicles, pallets, positions and (A, B) ids; the counts agree (no traffic, stuck, operational or lane
wait). The interrupted rest moves of `B-1` (assumptions 19 and 20 and open point 4 of the derivation, which no earlier
chronology covered) come to rest on the derived nodes `SA0.0:3.6`, `SA0.0:2.7`, `SA0.0:1.8`, `SA0.0:3.4` and
`SA0.0:2.5`, at the derived instants. No value of the fixture was changed, and no difference had to be investigated.

P4-D15 was exercised: `RandomNearestSlot` drew the other side of `W0:0` level 0 for A1 (`rack-W0/2`, the fixture's
`rack-W0/0`), and the smaller side for A2 to A6; B1 took `pallet-1` from `rack-W0/2`. The side is drawn from
`policy.storage` and is not pinned (W53).

What the derivation states beyond the fixture, read from its "Orders 2 and 3" before the run, also holds and is
asserted: the C missions' ids are `mission-24`, `-27`, `-30`, `-32`, `-34`, `-35` (from 0; the derivation's 25, 28, 31,
33, 35, 36 from 1); order 2's last B mission is confirmed at 1541.598 (1538.5 + 2 s) and concludes at 1596.549 by
`B-1`; order 3's six A missions are confirmed at 1805, 1831.9, 1855.1, 1879.2, 1904.2 and 1930.1; order 3 is assigned
`area-0.0` at 2023.3, where its first B mission is confirmed for `B-1`.

KPIs. Orders 1 and 2 complete in the run to 3600 (orders 1 to 3 complete, at 2052.3, 2653.9 and 3252.3, as with the
test policies). Order 1's lateness 0, yard wait 0, dock stay 252.3 s and C missions' mean time 42.05 s follow from the
chronology and equal those computed from the run's events. The second run, to 2400.5 s (`KPI_HORIZON`, `O_W` order 1
alone), gives `orders_due` 1, `orders_completed` 1, `lateness_mean` 0, `dock_stay_count` 1, `dock_stay_mean` 252.3,
`c_missions` 6, `c_mission_time_mean` 42.05 and the yard waits of orders 1 and 2 (`yard_wait_count` 2, mean 0).

### SR-02

`test_sr02_runs_to_its_horizon_with_named_policies`: SR-02 runs to 3600 with no failure (4,697 steps, 11,886 events).
AC-48's facts hold again, as plan 3b's test states them: at 0 the charging slot's only decisions send `A-1`, `B-1` and
`C-1` to the stations of their interfaces; each leaves its parking place at 0 as it leaves the parking node, arrives
after 11 m at 13.0 s with 0.1989 kWh, charges 801.1 s to 814.1 and takes no mission before its `charging.left`, which
frees the station's place as it leaves the station's node; no mission is confirmed before 814.1. Review Focus 4
(P4-D8): the A mission of order 1's first pallet (`pallet-0` on `stand-L1/0`, ready at 605) is confirmed at 814.1, the
instant of `A-1`'s `charging.left`, at a question of the missions slot with `PLACE_FREED` raised. Each vehicle charges
once. Orders 1 to 3 complete, at 2052.3, 2653.9 and 3252.3, SR-01's instants; 30 A, 30 B and 18 C missions conclude;
no traffic wait.

### AC-53

`test_ac53_sr03a_d_with_named_policies`: SR-03A, seed 20261129, `WaitOnly`, an order every 300 s (eleven orders,
issued 300 to 3300 s), runs to 3600 with no failure (9,428 steps, 23,700 events). **AC-53 holds.** Each of `AB-1` to
`AB-4` concludes A and B missions (A/B: 19/15, 14/17, 10/10, 23/9); `C-1` and `C-2` conclude 21 C missions each. At
every event at most one vehicle is in each row and in each aisle zone (the invariants' checks); 49 traffic waits start,
none naming a lane zone (F-34) or an aisle zone; no answer of either missions slot names a held aisle or a held row.
Orders 1 to 7 complete, at 1686.1, 1989.3, 2286.1, 2589.3, 2886.1, 3189.3 and 3486.1, the instants of plan 3b's
SR-03A gate with the test policies; orders 8 to 11 are open at 3600. No stuck wait; `traffic_wait_open_max` 0.

### Determinism (R-05)

The three runs of fixed demand have these digests (`env.fingerprint().digest`), pinned in the test:

| Run | Digest |
|---|---|
| SR-01 | `9f0550387999cc8d31978c179835fdf09d71678db6bb3b02f3473003b2e322ed` |
| SR-02 | `3e20ea6245e8395775039a5933d1642441e795f45ace057fce44ea6f6c2cdf8b` |
| SR-03A (an order every 300 s) | `5b4e0fea2e0f2c14892ff7be89a4e988a8ca6511cbf0b536c37b19209a9343ce` |

For each of the four runs, `test_r05_a_subscriber_changes_nothing` runs it with a full trace recorder, every collector
of `Plant.attach_kpis` and `PlantInvariants`, and again with the digest as its only subscriber: the digest, the demand
trace's hash and the state of every named stream are equal, and the trace records that digest.
`test_r05_the_digest_is_equal_across_hash_seeds` runs each in two fresh processes with `PYTHONHASHSEED` 0 and 1: both
give this process's digest, the pinned one for the three of fixed demand.

The fourth run is SR-01 with drawn demand, the plant that `examples/plant_reference.py` is to carry (the stage's
amendment): 12 SKUs, code shares 0.2, 0.3, 0.5, pallet shares 0.5, 0.3, 0.2, four profiles, degrees 1 to 2, simplified
at 45 %, `Q` 6, interarrival exponential(600), lead 1200 s equal to `k`. The example does not exist yet (Task 59
writes it), so the test takes the same plant from `test_generator.ac31_config()`, prepared by `prepare_demand`
(`profile_seed` 9960710). It runs to 3600 with no failure (five orders issued, three completed) and its digest is equal
across the two processes and with and without the recorder; it is not pinned, because its demand is drawn (W53).

Times, CPython 3.14.3, one process, no coverage: each test of the module under 4.3 s, the module 25 s.

### P4-D18's 450 runs under WaitOnly

Task 57, second part (2026-12-07), CPython 3.14.3 on macOS (arm64), commit `d945c01d` (every row of the data records
its commit, clean). The aisle investigation's nine families, as Task 57's table defines them, each run with the named
policies (`named_controller(config)`: `ByAppointmentNearestVehicle` with W86's key and W88's reservation, the aisle
rule W77 and the row rule F-34) under `WaitOnly`. **The 450 runs are the aisle investigation's seeds**
(`specs/research/2026-12-02-warehouse-aisle-deadlock.md`: 20261129 for the eight one-hour families, with the spacing
or the probe's index varying the demand; 9960200 to 9960249 for `sr03a-seed`; 20261129 to 20261178 for `sr04`), not a
sample from which a rate can be claimed: the rate to claim is W85's, measured in the survey below. The spacing
families issue their rows at `s`, `2s`, ... (rows at or after 3600 s are never issued), as `SR01_ROWS` and
`SR03A_ROWS` start at the spacing, the reading the coordinator accepted for the table's "`int(3600 // s) + 1` rows"; at
`s` = 600 the SR-01 family is SR-01's own demand. `PlantInvariants` ran after every event in the eight one-hour
families and not in `sr04` (stage-6 amendment, as the investigation ran SR-04); `sr04` runs with `run.warm_up` 0 and
`run.observation_duration` 432000 and is cut at 432,000 s (stage-6 amendment). One process per run, at most four at
once, the table's wall limits (900 s) and step caps (400,000 and 8,000,000 steps; the most used were 13,474 and
621,884).

```
uv run --all-extras python benchmarks/plant_deadlock_survey.py --family <family> --jobs 4 --out <file>
```

Timing and load (`uptime` before the first and after the last batch of each group): the eight one-hour families,
17:28 to 17:32, 18 to 44 s a family, wall 1.2 to 3.0 s a run (median), load averages from 1.40 to 6.96; `sr04`, 317 s,
median 24.0 s and at most 32.0 s a run, load from 4.90 to 6.22.

**Gate (P4-D18 with W85): holds.** No run fails in the six families of SR-01 and SR-04 (0 of 300). No run fails in the
three SR-03A families (0 of 150: none of W71's first residual, against the 7 the gate allows, and none of another
shape). No run was cut or passed its step cap; no `invalid_decision`, `stalled` or exception.

| Family | Runs | To the horizon | Failed | Stood still (stuck and open / open or idle) | Orders completed (issued; KPI over O_W) | A / B / C mission (s) | Traffic waits | Stuck waits |
|---|---|---|---|---|---|---|---|---|
| `sr01-fixed` | 50 | 50 | 0 | 0 / 0 | 3.72 (6.56; 3.02) | 27.1 / 55.6 / 42.2 | 0.00 | 0.00 |
| `sr01_nb2-fixed` | 50 | 50 | 0 | 0 / 0 | 3.72 (6.56; 3.02) | 26.8 / 51.1 / 42.1 | 0.00 | 0.00 |
| `sr01_nb2-random` | 50 | 50 | 0 | 0 / 4 | 3.52 (6.02; 3.14) | 27.3 / 51.0 / 42.0 | 0.02 | 0.00 |
| `sr01_shared-fixed` | 50 | 50 | 0 | 0 / 0 | 3.72 (6.56; 3.02) | 32.1 / 41.7 / 42.1 | 1.40 | 0.00 |
| `sr01_shared-random` | 50 | 50 | 0 | 0 / 4 | 3.52 (6.02; 3.14) | 34.0 / 39.0 / 42.0 | 0.94 | 0.00 |
| `sr03a-fixed` | 50 | 50 | 0 | 1 / 0 | 5.82 (8.16; 4.76) | 53.3 / 55.5 / 57.8 | 44.54 | 0.02 |
| `sr03a-seed` | 50 | 50 | 0 | 0 / 0 | 7.00 (10.00; 5.00) | 51.7 / 56.8 / 58.1 | 51.04 | 0.00 |
| `sr03a-random` | 50 | 50 | 0 | 0 / 0 | 7.06 (11.84; 6.00) | 54.1 / 53.2 / 54.9 | 44.90 | 0.00 |
| `sr04` | 50 | 50 | 0 | 0 / 11 | 48.06 (121.50; 46.20) | 35.9 / 102.1 / 56.7 | 744.96 | 0.00 |

Means over every run to the horizon (here every run); count KPIs are 0 where absent (W81). "Orders completed" is the
plant's count by the end of the run, with the orders issued and the KPI `coordinator/orders_completed` (the orders of
`O_W`, whose deadline lies in the window, completed). Mission times are the mean over the runs of each run's
`coordinator/<t>_mission_time_mean`; traffic and stuck waits are each run's `fleet-<key>/waits` and
`fleet-<key>/stuck_waits` summed over its fleets. `sr04`'s 48.06 equals the mean the review of W77's build and the
investigation's prototype recorded for that family. Against that review's means with the test policies (W77's
annotation, counts only): SR-01 as specified 3.72 against 3.58 (+0.14); SR-03A by spacings 5.82 against 5.82 (0), by
seeds 7.00 against 7.00 (0), with random demand 7.06 against 6.56 (+0.50). For SR-01 with `N_B = 2` and SR-01 shared
the review gives one mean each (3.68, 3.70) for two families; the named policies' mean over each pair of families is
3.62 (-0.06 and -0.08), and which runs the review's figures pool is not stated.

**The runs that stood still, read (W82).** 20 of the 450 runs are flagged; none is a standstill of the plant, and each
counts as a run to the horizon.
- `open_or_idle` without a wait open (19 runs: `sr01_nb2-random` and `sr01_shared-random` `i` = 4, 12, 21, 24, which
  share their probe-drawn rows; `sr04` seeds 20261130, 20261132, 20261135, 20261137, 20261141, 20261143, 20261144,
  20261150, 20261156, 20261166, 20261171): no mission concluded in the last 689.7 to 11,411.3 s because the demand
  had none to give. In the SR-01 runs every issued order's pallets had been stored, retrieved and loaded, or staged for
  a truck whose appointment lies after 3600 s (`i` = 4: the fifth order, issued at 2545 s, waits for its truck at
  3745 s; `i` = 12 and 24: the last order was issued at 932 and 1273 s; `i` = 21: no order between 826 and 3573 s, the
  fourth order's first A mission started at 3578 s). In the eleven SR-04 runs each run was re-run in one process with
  every domain event recorded: after the last mission conclusion (in eight of them the instant a truck departed) the
  only events are a rest move into parking and, in some, issues of orders due days later; no order is released, no
  pallet made, no truck arrives and no wait starts before 432,000 s. No other mission was open at the end of any of
  these runs.
- `stuck_and_open` (1 run: `sr03a-fixed` `s` = 290): a stuck wait was reported once, at 1595.2 s, and a wait was open
  at the end (8.2 s, an ordinary wait; the last mission concluded 24.2 s before the end). Read from its full trace:
  `C-2`, loaded, waits on `SA0.0:2.out` for `C:2` from 1589.1 s behind `C-1`, which concludes its C mission on the dock
  node `D0` at 1595.2 s and is `IDLE` for that instant before its next mission starts at the same instant; the stuck
  check sees an idle blocker, and `C-2`'s wait ends at 1598.7 s. It is the pattern the investigation recorded ("a C
  vehicle waits for the dock while the other is idle there for the instant between its mission's end and its rest
  move"), here between a mission's end and the next mission, not a standstill; the rule `stuck_and_open` flags it
  because the run has both a stuck report and an open wait, at different times. Under `StandardTrafficPolicy` the
  same run reports no stuck wait.

How the readings were made. The SR-01 rows are the script's `probe_rows(i, 600)`, read with each row's KPIs (missions
by type, open missions, `a_open_partial_mean`). `s` = 290 was read from a full trace of a second run of the family,
`uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr03a-fixed --jobs 4 --log-level WARNING
--trace s=290 --trace-dir <dir> --out <scratch file>` (every run's outcome as in the batch; the warning names `C-2`'s
stuck wait and its idle blocker; the 1.7 MB trace is not kept), with `Trace.open(path).events()` and
`.observer_events()` between 1530 and 1640 s. The SR-04 runs (and the review's, under "The standard traffic policy")
were re-run one at a time by a scratch script, not kept, that builds a run as the survey's `_plant_run` does
(`FAMILIES[name].build(RunSpec(...))`, `plant_environment`, `build_plant` with `named_controller(config, traffic=...)`,
`checked_run` with the family's step cap), without `PlantInvariants`, subscribes to every domain event
(`env.bus.subscribe(handler, "*")`) and prints the events after the last `mission.concluded`; in every run that instant
equals the horizon less the row's `time_since_last_mission`, so the re-run is the batch's run.

### W88 against the order of service as first worded

The `sr01-fixed` family (50 runs, seed 20261129, spacings 300 to 790 s), `WaitOnly`, once with the named policies
(W88's reservation) and once with `AsFirstWorded` in the missions A and B slot (`tests/intralogistics/plant/named.py`,
the reservation turned off; `--policy as-first-worded`). The lines' wait for a pick-up is the survey's measure from the
events: each finished pallet's time on its stand, from its `pallet.created` to the `pallet.moved` that takes it off,
clipped to the window, summed per line (a pallet still on its stand counts to the end); SR-01 has one line, so the sum
is the line's and the share is over the 3600 s window. The W88 side is P4-D18's `sr01-fixed` batch above; the other
ran at 20:33 (19 s, load averages 2.32 to 2.69):

```
uv run --all-extras python benchmarks/plant_deadlock_survey.py --family sr01-fixed --policy as-first-worded --jobs 4 --out <file>
```

| `sr01-fixed`, `WaitOnly` | Runs failed | Orders completed (KPI over O_W) | Line's wait for a pick-up, s (share of the window) | A / B / C mission (s) |
|---|---|---|---|---|
| W88 (named policies) | 0 of 50 | 3.72 (3.02) | 1529.3 (0.425) | 27.1 / 55.6 / 42.2 |
| As first worded (`AsFirstWorded`) | 0 of 50 | 3.58 (3.02) | 865.9 (0.241) | 26.5 / 56.1 / 42.3 |

Run by run, W88 completes more orders in 7 of the 50 runs and fewer in none, and makes the line wait longer in every
run, by 366.7 to 1053.0 s; at SR-01's own spacing (600 s) the line waits 934.2 s under W88 against 567.5 s as first
worded, both completing 3 orders. So in SR-01 W88 trades production's wait at the stand (the A vehicle leaves the
aisle and parks between its missions, the cost W88 states, A6 at 936.8 s against 756.9 s by hand) for earlier
retrieval, which completes trucks sooner. SR-04's comparison is Task 58's.

Data (`specs/research/2026-12-02-warehouse-4-data/`): `t57-a-<family>-wait-only.jsonl` for the nine families (one JSON
line per run, the script's fields), `t57-d-sr01-fixed-wait-only-as-first-worded.jsonl` for W88's comparison, each with
the batch's printed output and summary as `.out.txt`; `uv run --all-extras python benchmarks/plant_deadlock_survey.py
--summary <files>` prints the summaries again.

## SR-03A under WaitOnly

Task 57, second part (2026-12-07). `benchmarks/plant_deadlock_survey.py`, CPython 3.14.3 on macOS (arm64), commit
`d945c01d`, one process per run, at most four at once, 900 s wall limit per run, horizon 3600 s, the named policies
(`named_controller(config)`, so W77, W86, W88 and F-34) under `WaitOnly`, with `PlantInvariants` and plan 3's lane
checks after every event (so W72's check of one vehicle per aisle zone).

```
uv run --all-extras python benchmarks/plant_deadlock_survey.py --seeds 20261129 9960200:9960400 --jobs 4 --out <file>
uv run --all-extras python benchmarks/plant_deadlock_survey.py --random 9960400:9960600 --jobs 4 --out <file>
```

- **Constant part** (`sr03a-d`, AC-53's set-up, the stage-6 amendment): `sr03a_config()` with a constant interarrival
  of 300 s and `builtin_demand(composer=FixedComposer())`, eleven orders issued 300 to 3300 s, `run.seed` the seed; seeds
  20261129 (AC-53's) and 9960200 to 9960399, 201 runs. The demand is the same in every run: a seed varies only the
  plant's draws, the production lines' choices and the storage policy's slot draws.
- **Random part** (`sr03a-drawn`, the review's family): `DrawnDemand` with interarrival exponential(300), each order's
  lead time of the configuration's law and a drawn split of its six pallets between the two SKUs, `run.warm_up` 0,
  `run.observation_duration` 3600; seeds 9960400 to 9960599, 200 runs. The seed also varies the demand, whose draws hold
  on one interpreter and platform only (W53): these runs are CPython 3.14.3 on macOS arm64, and the same seeds on
  another interpreter give other orders.

**Gate (W85, P4-D16): holds.** No failure of any shape in either part.

| Part | Seeds | Runs | To the horizon | Failed (W71's first residual / other) | Rate | Stood still | Cut | Orders completed (issued) | A / B / C mission (s) | Traffic waits | Stuck waits |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Constant | 20261129, 9960200 to 9960399 | 201 | 201 | 0 / 0 | 0 of 201 (gate: at most 10) | 0 | 0 | 7.00 (11.00) | 51.6 / 56.4 / 58.1 | 51.74 | 0.00 |
| Random | 9960400 to 9960599 | 200 | 200 | 0 / 0 | 0 of 200 (gate: at most 10) | 1 | 0 | 6.89 (11.81) | 54.0 / 53.1 / 55.2 | 45.12 | 0.00 |

Means over every run to the horizon (W81). The constant part completes orders 1 to 7 in every run (AC-53's seed
completes them at plan 3b's instants, "AC-53" above). The longest wait open at any run's end was 3.0 s (constant) and
22.7 s (random); no stuck wait was reported in either part. Wall time per run: median 3.1 s and at most 8.9 s
(constant), median 3.2 s and at most 6.7 s (random), with the machine loaded by other work (`uptime` load averages
3.21 before and 9.01 after the constant part, 8.53 before and 12.34 after the random part).

The run that stood still, read (W82): random part, seed 9960534, rule `open_or_idle` with no wait open (no mission
concluded in the last 795.9 s). Re-run in one process with every domain event recorded: after the last mission
conclusion, at 2804.1 s (the fifth order's truck departs), the only events are a rest move into parking. Six orders were
issued, all before 2804.1 s; the sixth's pallets were all stored and retrieved (36 A and 36 B missions) and wait in
staging for its truck, whose appointment lies after 3600 s. A lull of the drawn demand, not a standstill; it counts as a
run to the horizon.

W85's "about 1 run in 50" comes from the review's single failure of W71's first residual in 50 runs (its seed 7112,
plan 3b's test policies, the generator before W79). With the named policies this survey counts none in 401 runs, and
the review's own 50 seeds give none either (`sr03a-drawn` under "The standard traffic policy"). 0 of 200 under random
demand is a count on this interpreter: it would occur with probability about 1.8 % (`0.98 ** 200`) if the named
policies failed 1 run in 50, so their rate is likely below W85's figure, which stays the reading of plan 3b's test
policies; and it does not show the residual absent (a one-sided 95 % upper bound on the rate is about 1.5 %,
`1 - 0.05 ** (1 / 200)`). The constant part varies too little to bear on that rate.

Data (`specs/research/2026-12-02-warehouse-4-data/`): `t57-b-survey-constant-wait-only.jsonl.gz` and
`t57-b-survey-random-wait-only.jsonl.gz` (gzipped, over 1 MB each; `gunzip -k` before `--summary`), with their
printed output as `.out.txt`.

## The standard traffic policy

Task 57, second part (2026-12-07), W85. `benchmarks/plant_deadlock_survey.py --traffic standard --family <name>`,
CPython 3.14.3 on macOS (arm64), commit `d945c01d`: the named policies (W77, W86, W88, F-34) and the aisle zones under
`StandardTrafficPolicy` (`max_give_ups=3`, `retry_after=1.0`), one process per run, at most four at once, each
family's wall limit; `PlantInvariants` on except in the SR-04 families (stage-6 amendment). Each family also ran under
`WaitOnly` with the same named policies (the nine families' runs are P4-D18's 450 above; the review's families,
`sr04-battery` and the swap ran for this comparison), so every family has both counts with the same policies and
seeds.

```
uv run --all-extras python benchmarks/plant_deadlock_survey.py --family <name> --traffic standard --jobs 4 --out <file>
uv run --all-extras python benchmarks/plant_deadlock_survey.py --family <name> --jobs 4 --out <file>   # WaitOnly
```

**Headline: the standard policy fails no run in any family (0 of 943 runs: the nine families' 450, `sr03a-drawn`'s
50, the 410 of the review's ten larger families, `sr04-battery`'s 30 and the swap's 3), and in no family does it fail
more often than `WaitOnly`.** Under
`WaitOnly` with the named policies, 38 runs fail, all in four families: `sr04x-drawn` 30 of 30, `sr04-shared` 4 of 30,
`sr04-battery` 1 of 30 and the swap 3 of 3; the standard policy resolves each of those families' deadlocks (331, 2, 1
and 3 deadlocks met and resolved, each counted once, none left) and runs every one of their runs to the horizon. In
every other family the two policies give the same counts (no failure, the same mean orders completed): the standard
policy meets no deadlock there and gives up no travel, but it reroutes waiting vehicles (4,606 times in the 30 runs of
`sr04c-drawn`, whose routes cross aisles; at most 6 times in any other such family) and once makes way (`sr01y-drawn`),
so some runs differ in waits and mission times. Two runs of a seed count as equal here when their outcome, end,
orders completed, lines' waits and every KPI agree, except the fleets' counts of the traffic policy's own actions
(`reroutes`, `make_way_moves`, `give_ups`, `deadlocks_resolved`); steps were not compared. Run by run they are equal in
the nine families except four SR-03A runs (`sr03a-fixed` `s` = 160 and 220 and `sr03a-seed` 9960241, one reroute
each, same orders; `sr03a-fixed` `s` = 290, where the standard policy reports no stuck wait at the idle-blocker instant
read under "Scenario runs"). In the review's families they are equal in `sr01x-drawn` 50 of 50, `sr01y-drawn` 49,
`sr03a-drawn` 48, `sr01c-drawn` 46, `sr03ac-drawn` 46, `sr03ax-drawn` 46, `sr03az-drawn` 45 and `sr04y-drawn` 19 of 20;
in `sr04c-drawn` every run differs (its reroutes), and the families with `WaitOnly` failures differ as those failures
do (`sr04-battery` 29 of 30 equal). No run of either policy was cut, passed a step cap or raised; no `invalid_decision`
or `stalled`.

So on these numbers the standard policy can be named for larger fleets and for fleets that charge (W85): where
`WaitOnly` deadlocks (four AB vehicles sharing aisles in a longitudinal warehouse, four vehicles a fleet on one
backbone, two vehicles of a fleet with a battery), it ran every run to the horizon; elsewhere it changed no count. Its
cost where it acts: in `sr04x-drawn` 11.03 deadlocks resolved a run (at most 23), 31 reroutes and 3 make-way moves in
all, no give-up; in `sr04-shared` 6,985 reroutes over 30 runs. Wall time is its other cost: `sr04x-drawn` takes
505.7 s a run (median, at most 542.4 s; horizon 172,800 s) under it, at load averages from 4.29 to 2.95 (18:54 to
20:01), against 48.7 s median (at most 292.0 s) under `WaitOnly`, whose runs end at their deadlock, at load averages
from 2.60 to 3.40 (20:37 to 20:45).

Timing and load (`uptime` before and after each batch). The nine families under the standard policy ran 17:51 to
18:03 (21 to 78 s a one-hour family, 385 s for `sr04`); the review's families under the standard policy 18:04 to 18:43
and `sr04x-drawn` 18:54 to 20:01; under `WaitOnly` 20:01 to 20:45. Between 17:53 and 18:27 other work on the machine
(another session's test runs) raised the 1-minute load average at times to about 216 (100.8 to 192.1 around the
standard batches of the nine from `sr01_nb2-random` to `sr03a-random`, 108.5 to 215.9 around those of `sr01x-drawn`,
`sr03ax-drawn`, `sr03az-drawn` and `sr04c-drawn`); it lengthened wall times only (for example `sr03az-drawn` median
28.1 s and at most 61.6 s under the standard policy against 16.0 s and 18.0 s under `WaitOnly` at a load about 4.5;
`sr04y-drawn` 122.6 s against 111.5 s), no run came near its wall limit, and no count depends on wall time. A first
batch of `sr04x-drawn` under the standard policy, given an overall `timeout` of 3300 s too short for its runs of about
500 s, was stopped by hand after 4 of its 30 runs and run again whole with `timeout 5400`; its 4 rows equal the second
batch's and are not kept.

Per family, means over the runs to the horizon (W81; failed runs are listed apart below and never averaged, so a
`WaitOnly` mean over fewer runs is over other runs than the standard one's); deadlocks resolved are the row field
(each `traffic.deadlock` with a victim once, mean and total); stuck waits, give-ups and traffic waits are summed over a
run's fleets; mission times are the mean of the runs' means. "Stood still" gives the two rules apart (stuck and open /
open or idle).

| Family | Policy | Runs | To the horizon | Failed | Cut | Stood still | Orders completed | Deadlocks resolved, mean (total) | Stuck waits | Give-ups | Traffic waits | A / B / C mission (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `sr01-fixed` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 3.72 | 0.00 (0) | 0.00 | 0.00 | 0.0 | 27.1 / 55.6 / 42.2 |
| `sr01-fixed` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 3.72 | 0.00 (0) | 0.00 | 0.00 | 0.0 | 27.1 / 55.6 / 42.2 |
| `sr01_nb2-fixed` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 3.72 | 0.00 (0) | 0.00 | 0.00 | 0.0 | 26.8 / 51.1 / 42.1 |
| `sr01_nb2-fixed` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 3.72 | 0.00 (0) | 0.00 | 0.00 | 0.0 | 26.8 / 51.1 / 42.1 |
| `sr01_nb2-random` | standard | 50 | 50 | 0 | 0 | 0 / 4 | 3.52 | 0.00 (0) | 0.00 | 0.00 | 0.0 | 27.3 / 51.0 / 42.0 |
| `sr01_nb2-random` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 4 | 3.52 | 0.00 (0) | 0.00 | 0.00 | 0.0 | 27.3 / 51.0 / 42.0 |
| `sr01_shared-fixed` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 3.72 | 0.00 (0) | 0.00 | 0.00 | 1.4 | 32.1 / 41.7 / 42.1 |
| `sr01_shared-fixed` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 3.72 | 0.00 (0) | 0.00 | 0.00 | 1.4 | 32.1 / 41.7 / 42.1 |
| `sr01_shared-random` | standard | 50 | 50 | 0 | 0 | 0 / 4 | 3.52 | 0.00 (0) | 0.00 | 0.00 | 0.9 | 34.0 / 39.0 / 42.0 |
| `sr01_shared-random` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 4 | 3.52 | 0.00 (0) | 0.00 | 0.00 | 0.9 | 34.0 / 39.0 / 42.0 |
| `sr03a-fixed` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 5.82 | 0.00 (0) | 0.00 | 0.00 | 44.6 | 53.3 / 55.5 / 57.8 |
| `sr03a-fixed` | WaitOnly | 50 | 50 | 0 | 0 | 1 / 0 | 5.82 | 0.00 (0) | 0.02 | 0.00 | 44.5 | 53.3 / 55.5 / 57.8 |
| `sr03a-seed` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 7.00 | 0.00 (0) | 0.00 | 0.00 | 51.0 | 51.7 / 56.8 / 58.1 |
| `sr03a-seed` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 7.00 | 0.00 (0) | 0.00 | 0.00 | 51.0 | 51.7 / 56.8 / 58.1 |
| `sr03a-random` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 7.06 | 0.00 (0) | 0.00 | 0.00 | 44.9 | 54.1 / 53.2 / 54.9 |
| `sr03a-random` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 7.06 | 0.00 (0) | 0.00 | 0.00 | 44.9 | 54.1 / 53.2 / 54.9 |
| `sr04` | standard | 50 | 50 | 0 | 0 | 0 / 11 | 48.06 | 0.00 (0) | 0.00 | 0.00 | 745.0 | 35.9 / 102.1 / 56.7 |
| `sr04` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 11 | 48.06 | 0.00 (0) | 0.00 | 0.00 | 745.0 | 35.9 / 102.1 / 56.7 |
| `sr03a-drawn` | standard | 50 | 50 | 0 | 0 | 0 / 1 | 6.76 | 0.00 (0) | 0.00 | 0.00 | 43.3 | 53.9 / 52.9 / 55.2 |
| `sr03a-drawn` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 1 | 6.76 | 0.00 (0) | 0.00 | 0.00 | 43.3 | 53.9 / 52.9 / 55.2 |
| `sr01x-drawn` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 16.72 | 0.00 (0) | 0.00 | 0.00 | 62.0 | 29.0 / 51.0 / 50.6 |
| `sr01x-drawn` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 16.72 | 0.00 (0) | 0.00 | 0.00 | 62.0 | 29.0 / 51.0 / 50.6 |
| `sr01y-drawn` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 18.32 | 0.00 (0) | 0.00 | 0.00 | 98.6 | 28.7 / 50.3 / 59.5 |
| `sr01y-drawn` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 18.32 | 0.00 (0) | 0.02 | 0.00 | 98.6 | 28.7 / 50.3 / 59.5 |
| `sr01c-drawn` | standard | 50 | 50 | 0 | 0 | 0 / 1 | 9.14 | 0.00 (0) | 0.00 | 0.00 | 16.6 | 32.1 / 81.7 / 42.3 |
| `sr01c-drawn` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 1 | 9.14 | 0.00 (0) | 0.00 | 0.00 | 16.5 | 32.1 / 81.7 / 42.3 |
| `sr03ac-drawn` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 18.80 | 0.00 (0) | 0.00 | 0.00 | 105.2 | 59.8 / 58.2 / 55.8 |
| `sr03ac-drawn` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 18.80 | 0.00 (0) | 0.02 | 0.00 | 105.7 | 59.8 / 58.2 / 55.9 |
| `sr03ax-drawn` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 26.50 | 0.00 (0) | 0.00 | 0.00 | 145.4 | 53.7 / 54.0 / 62.7 |
| `sr03ax-drawn` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 26.50 | 0.00 (0) | 0.00 | 0.00 | 145.4 | 53.7 / 54.0 / 62.7 |
| `sr03az-drawn` | standard | 50 | 50 | 0 | 0 | 0 / 0 | 30.18 | 0.00 (0) | 0.00 | 0.00 | 171.3 | 51.1 / 53.0 / 61.6 |
| `sr03az-drawn` | WaitOnly | 50 | 50 | 0 | 0 | 0 / 0 | 30.18 | 0.00 (0) | 0.00 | 0.00 | 170.8 | 51.1 / 53.0 / 61.5 |
| `sr04c-drawn` | standard | 30 | 30 | 0 | 0 | 0 / 3 | 44.10 | 0.00 (0) | 0.00 | 0.00 | 1259.9 | 40.4 / 132.7 / 57.0 |
| `sr04c-drawn` | WaitOnly | 30 | 30 | 0 | 0 | 0 / 3 | 44.10 | 0.00 (0) | 0.07 | 0.00 | 1305.5 | 40.6 / 136.7 / 57.0 |
| `sr04y-drawn` | standard | 20 | 20 | 0 | 0 | 0 / 0 | 56.95 | 0.00 (0) | 0.00 | 0.00 | 1819.1 | 48.3 / 100.8 / 71.8 |
| `sr04y-drawn` | WaitOnly | 20 | 20 | 0 | 0 | 0 / 0 | 56.95 | 0.00 (0) | 0.05 | 0.00 | 1819.1 | 48.3 / 100.8 / 71.8 |
| `sr04-shared` | standard | 30 | 30 | 0 | 0 | 0 / 6 | 44.13 | 0.07 (2) | 0.00 | 0.00 | 1406.1 | 73.4 / 68.8 / 56.7 |
| `sr04-shared` | WaitOnly | 30 | 26 | 3 deadlock other, 1 deadlock residual (labelled lane when run; see below) | 0 | 0 / 7 | 44.00 | 0.00 (0) | 0.04 | 0.00 | 1441.5 | 74.6 / 67.9 / 56.7 |
| `sr04x-drawn` | standard | 30 | 30 | 0 | 0 | 0 / 0 | 151.40 | 11.03 (331) | 0.00 | 0.00 | 4278.4 | 46.4 / 111.1 / 70.7 |
| `sr04x-drawn` | WaitOnly | 30 | 0 | 30 deadlock residual (5 labelled lane when run; see below) | 0 | 0 / 0 | - | - | - | - | - | - |
| `sr04-battery` | standard | 30 | 30 | 0 | 0 | 0 / 5 | 44.07 | 0.03 (1) | 0.00 | 0.00 | 636.7 | 37.6 / 102.5 / 57.3 |
| `sr04-battery` | WaitOnly | 30 | 29 | 1 deadlock swap | 0 | 0 / 4 | 44.24 | 0.00 (0) | 0.00 | 0.00 | 640.3 | 37.6 / 102.5 / 57.3 |
| `swap` | standard | 3 | 3 | 0 | 0 | 0 / 0 | - | 1.00 (3) | - | - | - | - |
| `swap` | WaitOnly | 3 | 0 | 3 deadlock swap | 0 | 0 / 0 | - | - | - | - | - | - |

**The runs that stood still, read (W82).** Every flag in this table is `open_or_idle` with no wait open, except
`sr03a-fixed` `s` = 290 under `WaitOnly` (read under "Scenario runs"). In the nine families they are the runs read
under "Scenario runs", the same runs under both policies. `sr03a-drawn` and `sr01c-drawn` seed 7119 (equal under both
policies): every issued order completed (7 of 7), the last mission concluded when the seventh truck departed (2882.4 s
and 4447.8 s) and no order was issued after it. The SR-04 families (`sr04c-drawn` 7101, 7119, 7124; `sr04-shared`
7101, 7104, 7112, 7119, 7120, 7124 and, under `WaitOnly`, 7113; `sr04-battery` 7101, 7119, 7120, 7124 and, under the
standard policy, 7104), each re-run in one process under its policy with every domain event recorded: after the last
mission conclusion (often a truck's departure) the only events are rest moves into parking, in `sr04-battery` 7124 a
charge ending and its vehicle leaving the station, and in some issues of orders not yet released; no order is
released, no pallet made, no truck arrives and no wait starts before the horizon. Lulls of the drawn demand (its lead
time uniform(7200, 14400) and interarrival exponential(3600) leave gaps of over 600 s with no work), not standstills;
they count as runs to the horizon.

**The `WaitOnly` failures with the named policies** (diagnoses in the data; none is a stop condition of this plan, since
these families are not P4-D18's or the survey's; traces can be recorded with `--trace <seed> --trace-dir <dir>`):

- `sr04x-drawn` (four a fleet, six docks), 30 of 30, from 3911.6 to 108,903.5 s: every one is W71's first residual,
  two and two head-on across two consecutive two-place backbone nodes, on backbone C beside a dock (`C:18`/`C:19` by
  `D2`, `C:11`/`C:12` by `D1`, `C:4`/`C:5` by `D0`, `C:3`/`C:4`, `C:25`/`C:26` by `D3`, `C:32`/`C:33` by `D4`; 25 runs)
  or on backbone A (`A:2`/`A:3`, seeds 7103, 7109, 7112, 7122, 7129; three of them before any order completes). When
  run, the classifier labelled 5 of them (seeds 7104, 7105, 7107, 7116, 7126) `lane`, because one waiter's request also
  names the row it is about to enter (`lane:SA2.1:1`, `lane:SA0.1:1`): no vehicle of the cycle holds a lane zone, and
  the zone named in the request is held by nobody (B vehicles outside the cycle hold other rows in 4 of the 5, seen by
  re-running the five to their failure and reading the reservation ledger); the cycle is the same residual. The
  classifier then tested every named resource for a lane zone before the residual; corrected in a commit of its own
  (`test(plant): a deadlock's shape is lane only when a vehicle of the cycle holds a lane zone`, with this diagnosis
  as a test case), it labels the five, and `sr04-shared` seed 7111, `residual` from the rows' stored diagnoses, with no
  re-run of the batches; the raw data keep the shape as labelled when run. The review's 30 of 30 with plan 3b's test
  policies were fleet C head-on at the dock without the row rule (T1); with the row rule the C fleet still closes the
  residual on the backbone by the dock.
- `sr04-shared` (four AB vehicles, shared management), 4 of 30. Seeds 7105 (88,564.9 s), 7110 (145,118.9 s) and 7123
  (54,522.3 s), shape `other`, three vehicles: two stand on `B:1` (both places) and ask for `aisle:W0` and `W0:out`;
  the third, inside the aisle on `W0:out`, holds `aisle:W0` and asks for `B:1` to leave. The waiters fill the backbone
  node the aisle's occupant needs, the mechanism W77 removes for missions into one aisle; here, under shared management
  in a longitudinal warehouse, it forms with vehicles whose routes go through the aisle, which W77 does not look at
  (the review's note on this family; the `aisle_crossing` limit of the acceptance record's "Reference policies" with
  three vehicles instead of two). Seed 7111 (37,088.1 s), labelled `lane` when run and
  `residual` by the corrected classifier: W71's first residual on `B:4`/`B:5`: two on `B:4` ask for `B:5` and
  `aisle:W1`, two on `B:5` ask for `B:4` (one also names `lane:SA0.0:3`, held by nobody). The review had 1 of 30 here
  with the test policies (two and two across `B:4` and `B:5`).
- `sr04-battery`, 1 of 30: seed 7104 at 52,162.6 s, shape `swap` (W84): `B-1` on `B:base+` asks for the parking stub,
  `B-2` on `B:base-` for the charging stub. The review's one failure of this family was seed 7105 (T2).
- The swap's minimal case, 3 of 3 under `WaitOnly` (123.1 s, shape `swap`), as `test_swap.py` pins; resolved under the
  standard policy in each of the three delays (one deadlock, victim `B-2`, `step_aside`; both vehicles charge and park
  by 1200 s).

**Stuck waits counted, not read.** Under `WaitOnly`, runs to the horizon in five of the review's families report a
stuck wait: `sr01y-drawn` seed 7103, `sr03ac-drawn` 7139, `sr04-shared` 7118 and `sr04y-drawn` 7116 one each,
`sr04c-drawn` 7100 and 7127 one each (6 runs, 6 stuck waits; also one in the failed `sr04x-drawn` run 7121). Each ended
before the run did: none of these runs has a wait open at its end or is flagged as standing still. They are counted in
the table and were not read, except `sr04c-drawn` 7100 (`B-2` blocked by an idle `A-1` at 85,566 s, Task 57's first
part). The standard policy reports none.

**Beside the review's counts** (by count only: the review ran plan 3b's test policies, without F-34 for fleet C, and its
`DrawnDemand` runs used the generator before W79, whose appointments differ by one ulp from today's in about a tenth of
the orders, so no run is compared with its run):

| Family | Review, `WaitOnly`, test policies | Here, `WaitOnly`, named policies | Here, standard, named policies |
|---|---|---|---|
| `sr03a-drawn` | 1 of 50 failed (seed 7112, W71's first residual) | 0 of 50 | 0 of 50 |
| `sr01x-drawn`, `sr01y-drawn` | 0 of 100 | 0 of 100 | 0 of 100 |
| `sr01c-drawn` | 0 of 50 (293 waits for an aisle) | 0 of 50 | 0 of 50 |
| `sr03ac-drawn` | 1 of 50 (2469.9 s, two on `H2:out`, two on `B:9`) | 0 of 50 | 0 of 50 |
| `sr03ax-drawn` | 8 of 50 (fleet C at a dock, no row rule, T1); standard 50 of 50 to the horizon, 22.3 orders against 19.9 | 0 of 50, 26.50 orders | 0 of 50, 26.50 orders |
| `sr03az-drawn` | 2 of 50 with the reviewer's own row rule (`H1:out`/`X0:1`) | 0 of 50 | 0 of 50 |
| `sr04c-drawn` | 0 of 30 | 0 of 30 | 0 of 30 |
| `sr04y-drawn` | 0 of 16 (4 cut at its wall limit) | 0 of 20 (none cut) | 0 of 20 (none cut) |
| `sr04-shared` | 1 of 30 (89,055 s) | 4 of 30 | 0 of 30 |
| `sr04x-drawn` | 30 of 30 (fleet C at the dock, T1) | 30 of 30 (W71's first residual on backbones C and A) | 0 of 30 |
| `sr04-battery` | 1 of 30 (171,401 s, T2) | 1 of 30 (swap) | 0 of 30 |
| Swap's minimal case | deadlock at 123.1 s; resolved under standard | 3 of 3 | 0 of 3 |
| Investigation's nine (its standard runs with the zones, no aisle rule) | every family 0 of 50, 21 deadlocks met and resolved | 0 of 450 | 0 of 450, no deadlock met |

`sr04-shared` is the one family where the named policies fail more often than the review's test policies under
`WaitOnly` (4 against 1 of 30, counts on different policies and a different generator); the standard policy fails none
there.

Data (`specs/research/2026-12-02-warehouse-4-data/`): `t57-c-<family>-standard.jsonl` for the 22 families under the
standard policy (the nine's 450 runs included), `t57-c-<family>-wait-only.jsonl` for the review's families,
`sr04-battery` and the swap under `WaitOnly`, each with the batch's printed output as `.out.txt`.

**SR-04 to `t_1`** (Task 58, W85): SR-04 as given (built-in demand with `FixedComposer`, seeds 20261129, 20261130 and
20261131, warm-up 604,800 s, window 2,592,000 s), the named policies and the aisle zones, without `PlantInvariants`,
`benchmarks/plant_load.py --seeds <seed> [--traffic standard]`, one run at a time (details and machine under "SR-04
measurements"). Wall times are the quiet runs (mean 1-minute load during the run, its own process included, in
brackets); the first standard run of 20261129 (468.6 s at a mean load of 110.5) was repeated.

| Seed | Policy | Outcome | Orders completed (O_W) | Deadlocks resolved | Stuck waits | Give-ups | Traffic waits | A / B / C mission (s) | Wall (s) |
|---|---|---|---|---|---|---|---|---|---|
| 20261129 | standard | to `t_1` | 777 (684) | 0 | 0 | 0 | 10,559 | 35.98 / 101.99 / 56.68 | 361.0 (1.91) |
| 20261129 | WaitOnly | to `t_1` | 777 (684) | 0 | 0 | 0 | 10,559 | 35.98 / 101.99 / 56.68 | 357.6 (1.76) |
| 20261130 | standard | to `t_1` | 814 (702) | 0 | 0 | 0 | 10,791 | 35.98 / 101.91 / 56.75 | 378.4 (1.81) |
| 20261130 | WaitOnly | to `t_1` | 814 (702) | 0 | 0 | 0 | 10,791 | 35.98 / 101.91 / 56.75 | 378.6 (1.76) |
| 20261131 | standard | to `t_1` | 762 (672) | 0 | 0 | 0 | 10,253 | 36.31 / 101.99 / 56.71 | 350.0 (1.73) |
| 20261131 | WaitOnly | to `t_1` | 762 (672) | 0 | 0 | 0 | 10,253 | 36.31 / 101.99 / 56.71 | 351.2 (1.87) |

The two policies give the same run on each seed: every KPI, the SimPy steps and the lines' waits are equal, and the
standard policy reroutes no vehicle, makes no way and gives up no travel (each fleet's `reroutes`, `make_way_moves`,
`give_ups` and `deadlocks_resolved` are 0), so on SR-04 as given it costs nothing measurable (wall times within 1 %).
Data: `t58-sr04-standard.jsonl` and `t58-sr04-wait-only.jsonl`.

## SR-04 measurements

Task 58 (2026-12-07 and 08), AC-54, companion §16.4, P4-D17. `benchmarks/plant_load.py`: SR-04 (`sr04_config()`,
`run.seed` the seed) with the built-in demand and `FixedComposer` (every order [(S1, 22), (S2, 11)]), the named
policies (`named_controller(config)`: W77, W86, W88, F-34) and the aisle zones (W72), to `t_1` = 3,196,800 s (warm-up
604,800 s, window 2,592,000 s), one fresh worker process per run, one run at a time for every timing, without
`PlantInvariants` (stage-6 amendment: they cost about eighteen times the run), with `Plant.attach_kpis()`, the lines'
wait counter and the deadlock counter subscribed in every run (they are part of what is timed).

```
uv run --all-extras python benchmarks/plant_load.py --seeds <seed> --out t58-sr04-wait-only.jsonl
uv run --all-extras python benchmarks/plant_load.py --seeds <seed> --trace --out t58-sr04-wait-only-trace.jsonl
uv run --all-extras python benchmarks/plant_load.py --seeds 20261129 --trace --profile --out t58-sr04-wait-only-profile.jsonl
uv run --all-extras python benchmarks/plant_load.py --seeds <seed> --traffic standard --out t58-sr04-standard.jsonl
uv run --all-extras python benchmarks/plant_load.py --seeds 20261129 20261130 20261131 --policy as-first-worded --jobs 3 --out t58-sr04-wait-only-as-first-worded.jsonl
```

**Machine.** Apple M4 Pro (12 cores), macOS 27.2.1 (arm64), CPython 3.14.3; simulatte 0.18.0 (this branch, library
sources at commit `a2a125c7`; the rows say `a2a125c7+dirty` because the script and its tests were not yet committed,
and nothing under `src/` differed), simpy 4.1.2, msgpack 1.2.4. Other work ran on the machine (a virtual machine and
another session's test runs), so every timing row carries the 1-, 5- and 15-minute load averages before and after the
run and the 1-minute load sampled every 10 s during it; that sample includes the run's own process (about 1). A timing
was repeated when the mean load during the run was clearly above 2 (2.58 and up); the rows taken under load are kept in
the data and not used below. Two of the traced timings used are above 2 (20261130 at a mean of 2.10, 20261131 at
2.23, both including the run itself). So these are not runs on a quiet core: they ran on the maintainer's workstation
at a mean load of 1.7 to 2.2 with the run itself, and the repeats agree with the first runs within 0.5 % where both
were taken at loads up to 2.6 (traced 20261130: 652.0 and 651.4 s); a reviewer's rerun of untraced 20261131 from the
committed script took 348.6 s at a load of 1.83, against 351.2 s here.

**Sizing (the static half of AC-54).** `tests/intralogistics/plant/test_sizing.py::test_sr04_nominal_values` pins
§16.4's nominal values exactly: capacity 960 ≥ `required_capacity` 83, `k_reference` = 32013/10 = 3201.3 s,
`k_estimated` = 3202 s, the six nominal utilisations below 0.65.

**Outcome.** Every run of the three seeds reached `t_1` under `WaitOnly`, with and without a trace, under the profiler
and under `StandardTrafficPolicy`: no failure, no deadlock met, no stuck wait, no give-up, no run that stood still
(no wait open at the end; the last mission concluded 16.8, 6.4 and 24.4 s before `t_1`), none cut. W72's stop did not
apply. The trace subscriber, the profiler and the standard policy change no result: for each seed, every KPI, the SimPy
steps, the orders and the lines' waits are equal in all its runs (R-05), and the runs repeated for timing equal their
first runs.

**Time, events, memory and bytes** (the quiet runs; wall seconds from creating the environment to closing it, the
build 0.3 s untraced and 0.6 s traced; steps are SimPy steps; events emitted are the bus's sequence counter, the
domain and observer events that had a subscriber; peak memory is the worker's `ru_maxrss`, 55 MiB of it the
interpreter and the imports before the build):

| Seed | Trace | Wall (s) | Load during (mean / most) | Steps | Events emitted | Steps per s | Simulated / wall | Peak memory (MiB) | Events trace (bytes) | Demand trace (bytes) |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 20261129 | no | 357.6 | 1.76 / 2.28 | 7,237,991 | 8,240,273 | 20,240 | 8,939 | 89 | - | 143,685 |
| 20261130 | no | 378.6 | 1.76 / 2.62 | 7,587,277 | 8,636,199 | 20,042 | 8,445 | 90 | - | 153,009 |
| 20261131 | no | 351.2 | 1.87 / 2.29 | 7,094,230 | 8,076,696 | 20,199 | 9,102 | 89 | - | 142,043 |
| 20261129 | full | 617.7 | 1.91 / 2.92 | 7,237,991 | 18,012,531 | 11,717 | 5,175 | 359 | 527,911,130 | 143,685 |
| 20261130 | full | 651.4 | 2.10 / 3.13 | 7,587,277 | 18,879,075 | 11,647 | 4,907 | 364 | 554,864,634 | 153,009 |
| 20261131 | full | 604.7 | 2.23 / 3.46 | 7,094,230 | 17,653,541 | 11,732 | 5,287 | 361 | 518,343,569 | 142,043 |

A full trace costs about 72 % more wall time (x1.727, x1.721, x1.722 by seed), about 270 MiB more peak memory and
about 0.53 GB on disk, about 29 bytes per event emitted. The timings are steady: the first traced run of 20261130,
under a mean load of 2.58, took 652.0 s against 651.4 s. Runs under load, kept and not used: untraced 20261129 at
495.2 s (1-minute load 1.86 before and 8.78 after, 5-minute 37.34 after; the load during the run was not sampled), 369.2 s (mean 2.92) and 20261130 at 399.4 s (mean 2.72); traced
20261129 at 624.4 s (mean 3.38); the profiled run below at 1782.4 s (mean 19.6, most 239.6). On macOS `ru_maxrss` is
resident memory: the runs under heavy load report less (81 to 82 MiB untraced, 152 MiB profiled with a trace), read as
pages compressed by the system under pressure, not as a smaller run. The bytes of an events trace are not a pure
function of the run: the writer seals a chunk when its wall-clock latency limit passes, so the same run of 20261129
wrote 528,192,054 bytes under the profiler and 527,911,130 bytes without it.

**Pallets, missions and the final state** (the same in every run of a seed; orders completed by `t_1`, and the KPI
over the window's due orders, O_W):

| Seed | Pallets created (in the window) | Missions concluded (A / B / C in the window) | Orders issued / completed (O_W due / completed) | Backlog past / not past its deadline | Trucks in the yard / at docks | Ready pallets waiting | Rack slots occupied (mean, most over the window) | Staging pallets |
|---|---|---|---|---|---|---|---|---|
| 20261129 | 25,674 (22,506) | 77,009 (22,506 / 22,510 / 22,559) | 834 / 777 (684 / 684) | 0 / 57 | 0 / 1 | 0 | 0 of 960 (13.74, 119) | 12 |
| 20261130 | 26,913 (23,057) | 80,690 (23,056 / 23,067 / 23,154) | 888 / 814 (702 / 702) | 0 / 74 | 0 / 1 | 2 | 12 of 960 (14.66, 134) | 13 |
| 20261131 | 25,212 (22,047) | 75,546 (22,048 / 22,070 / 22,112) | 824 / 762 (672 / 672) | 0 / 62 | 0 / 0 | 0 | 24 of 960 (15.24, 166) | 42 |

Every order due in the window completed, none late (`late_share` 0, `lateness_mean` 0), and no order of the backlog
is past its deadline; §16.4 expects 23,760 pallets requested in the window, and 22,047 to 23,057 were created in it.
The shortfall follows the realised arrivals: 684, 702 and 672 orders are due in the window against 720 expected
(2,592,000 s at a mean interarrival of 3600 s), and 834, 888 and 824 were issued by `t_1` against 888 expected. Mean
yard wait 51.5, 59.0 and 89.4 s.

**KPIs of the window** (W81: count KPIs 0 when absent; mission times from `PlantKPIs`, which splits them by phase,
W87; `FleetKPIs` utilisation counts the time on a truck bed as service):

| Seed | Mission time A / B / C (s) | Service time A / B / C (s) | Traffic waits (summed over fleets) | Stuck waits | `traffic_wait_open_max` (s) | `time_since_last_mission` (s) | Utilisation A / B / C (`FleetKPIs`) | Dock utilisation |
|---|---|---|---|---|---|---|---|---|
| 20261129 | 35.98 / 101.99 / 56.68 | 9.26 / 9.26 / 8.00 | 10,559 | 0 | 0.0 | 16.8 | 0.177 / 0.470 / 0.251 | 0.137 |
| 20261130 | 35.98 / 101.91 / 56.75 | 9.29 / 9.29 / 8.00 | 10,791 | 0 | 0.0 | 6.4 | 0.181 / 0.481 / 0.258 | 0.141 |
| 20261131 | 36.31 / 101.99 / 56.71 | 9.40 / 9.40 / 8.00 | 10,253 | 0 | 0.0 | 24.4 | 0.174 / 0.459 / 0.246 | 0.135 |

Beside the nominal values of §16.4 (`t_mission_A` 2167/30 ≈ 72.2 s, `t_mission_B` 515/6 ≈ 85.8 s, `t_mission_C`
170/3 ≈ 56.7 s; utilisations A 0.331, B 0.393, C 0.260): the C missions take their nominal time, the B missions about
16 s longer and the A missions about half the nominal time. The reason is not measured; a reading is that
`RandomNearestSlot` stores each pallet in a free slot of least nominal time, in a rack that holds 14 to 15 of its 960
slots on average, while the nominal time is the sizer's. Fleet B's
utilisation is above its nominal value, fleets A and C below.

**Profile** (seed 20261129 with a full trace, under `cProfile`'s default wall-clock timer, at a mean load of 1.86;
1627.9 s profiled, a wall of 1699.3 s against 617.7 s unprofiled with a trace, x2.75: the profiler slows the many small
calls more than the few long ones, so the shares lean toward call-heavy code). Own time by part of the code (a
partition: the own time of each function summed by its file; the own time of a builtin or of the standard library is
given to its callers' parts in proportion to cProfile's per-caller time): traffic 22.5 % (`network.py`,
`reservation.py`, `traffic_holdings.py`), other intralogistics 14.9 % (missions, fleet, coordinator, pallets, the
graph's node hash), the event bus and entities 13.9 %, recording 13.0 % (the digest 5.0 % own and the trace writer 2.6
% own among them), travel and motion 10.2 %, the plant's view 7.1 %, KPIs 3.9 %, the rest of the plant (coordinator,
rules, production, orders) 3.8 %, the reference policies 3.1 %, standard library and builtins not attributed 4.3 %,
"other simulatte" 1.8 %, stock slots 0.9 %, routing 0.5 %, layout 0.1 % (sum 100 %). "Other simulatte" holds, besides
the modules of `src/simulatte` outside the named parts, SimPy, the script's subscribers and the test support: the
script matched "simulatte/" anywhere in a path, and the checkout's own path contains it, so SimPy (in the checkout's
`.venv`), `benchmarks/` and `tests/` fell there and not in their own parts. The script now classifies a path by where
it lies inside the checkout or after `site-packages/`; the saved rows hold the shares by part and the top functions,
not the whole profile, so this split is not re-derived and the run was not profiled again. Cumulative time of entry
points (overlapping): the reference policies' `decide` 18.8 % of the profiled total (it includes the view's queries
and the distances they ask), their `choose` 8.3 % of the profiled total (inside `decide`), the decision rounds 21.7 %,
the routers' `route` 0.5 %. A profile of the same run under load (mean 19.6) gave own-time shares within 0.53 points
of these; its cumulative shares differ more (decision rounds 23.6 % against 21.7 %, `decide` 20.2 % against 18.8 %).

**P4-D17: the linear scans do not dominate.** Everything the reference policies do, their view queries included, is
about a fifth of the profiled time (`decide` 18.8 % cumulative); the run's time goes mostly to traffic control (22.5
%), the event bus and recording (26.9 % with a trace) and travel (10.2 %). The profile is of a traced run, and tracing
is about 42 % of a traced run's unprofiled wall (617.7 s against 357.6 s untraced). In an untraced run the policies'
share lies between 19 % and about 33 % (the latter if all the time tracing adds came out and the policies' time
stayed), the storage scan below about 17 %; traffic control scales the same way (to about 39 %), so the conclusion
holds. The largest scan is the storage choice:
`RandomNearestSlot.choose`, asked through `PlantView.storage` (10.0 % cumulative with the view's check of the answer,
25,794 calls, about 6.3 ms a call), asks a loaded distance for every free rack slot, about 930 a pallet (24.1 million
`PlantView.distance` calls, 3.8 % cumulative). A second scan is the view's, not a policy's: `PlantView.orders()`
filters every issued order, completed ones included, at each call (`ShippingOrder.completed` is called 319.9 million
times, 1.4 % own, 2.4 % with its generator), so its cost grows with the run's length and its share with the horizon.
An index (of the free slots by distance, of the open orders) is a follow-up (P4-D17); per §16.4 an index in a
reference policy must keep its choices and ties and pass a comparison against the linear version.

**W88 against the order of service as first worded, on SR-04.** The three seeds to `t_1` under `WaitOnly`, the named
policies (W88's reservation) against `AsFirstWorded` in the missions A and B slot (`--policy as-first-worded`, three
workers at once: these rows' timings are not measurements). The lines' wait for a pick-up is the survey's measure (each
finished pallet's time on its stand, from its `pallet.created` to the `pallet.moved` that takes it off, clipped to the
window, summed per line); the share is over the 2,592,000 s window.

| Seed | Reading | Orders completed (O_W) | Line L1 wait, s (share) | Line L2 wait, s (share) | Both lines, s | A / B / C mission (s) |
|---|---|---|---|---|---:|---|
| 20261129 | W88 | 777 (684) | 292,364.0 (0.1128) | 312,800.7 (0.1207) | 605,164.6 | 35.98 / 101.99 / 56.68 |
| 20261129 | As first worded | 777 (684) | 293,944.7 (0.1134) | 312,572.3 (0.1206) | 606,517.0 | 36.08 / 101.95 / 56.68 |
| 20261130 | W88 | 814 (702) | 298,514.0 (0.1152) | 320,153.1 (0.1235) | 618,667.1 | 35.98 / 101.91 / 56.75 |
| 20261130 | As first worded | 814 (702) | 299,613.4 (0.1156) | 320,630.6 (0.1237) | 620,244.0 | 36.05 / 101.78 / 56.74 |
| 20261131 | W88 | 762 (672) | 290,600.7 (0.1121) | 309,968.1 (0.1196) | 600,568.8 | 36.31 / 101.99 / 56.71 |
| 20261131 | As first worded | 762 (672) | 292,281.5 (0.1128) | 310,292.9 (0.1197) | 602,574.4 | 36.38 / 101.89 / 56.70 |

In SR-04 W88 lowers no seed's orders completed and does not block production: the orders are equal seed by seed, and
the lines wait slightly less under W88 (by 1,352.4, 1,576.9 and 2,005.6 s over the window, 0.2 to 0.3 %); the two
readings decide differently (their step counts differ by up to 7,329) but the effect is small. This is unlike SR-01,
where W88 makes the single line wait about 77 % longer ("W88 against the order of service as first worded" under
"Scenario runs"): a likely reason, not measured, is that SR-04 has two A and two B vehicles and four rack aisles,
so a request passed over for its aisle seldom holds back the vehicle that would serve the next one.

**Run identity and the standstill rule.** The rows of these measurements carry no digest (the script adds one now, for
traced runs, where the trace recorder computes it): that the two traffic policies, and the runs with and without a
trace, gave the same run on each seed is shown by equal SimPy steps, equal events emitted (per recording mode) and
146 bit-equal KPIs, not by a digest. The standstill rule `open_or_idle` flags a run with no mission concluded in its
last 600 s; SR-04's mean interarrival is 3600 s, so a lull of the demand could raise it without a standstill (none did
here: the last mission concluded at most 24.4 s before `t_1`).

Data (`specs/research/2026-12-02-warehouse-4-data/`): `t58-sr04-wait-only.jsonl` (the untraced runs, the repeats
appended after the first runs), `t58-sr04-wait-only-trace.jsonl`, `t58-sr04-wait-only-profile.jsonl` (both profiles),
`t58-sr04-standard.jsonl`, `t58-sr04-wait-only-as-first-worded.jsonl` and `t58-sr04-wait-only-loaded.jsonl` (the first
run, under a load of about 40, before the script sampled the load during a run), each with its printed output as
`.out.txt`; `uv run --all-extras python benchmarks/plant_load.py --summary <files>` prints them again, with each
profile's overhead.

## Evidence

The acceptance cases of companion §17 that plan 4 owns, and its regressions of cases plan 3 owns (plan 3, Task 50's
table), each with its test and the commit that added it. A path without a directory is under
`tests/intralogistics/plant/`. Every test listed passes on `dd9ed5a2` (Gates, the whole suite).

| Case | Owner | Test | Added by |
|---|---|---|---|
| AC-15 | plan 4, Task 52 | `test_calibration.py::test_ac15_unreachable_and_degenerate_targets` | `fffca55b` |
| AC-27 | plan 4, Task 53 | `test_construction.py::test_ac27_class_counts_and_their_failures` | `6a7d9a24` |
| AC-28 | plan 4, Task 54 | `test_demand_report.py::test_ac28_zero_and_absent_skus` | `0336f8c3` |
| AC-29 | plan 4, Task 54 | `test_generator.py::test_ac29_custom_composer_outputs`, `test_generator.py::test_ac29_a_valid_output_keeps_its_order_and_the_times_of_another_composer` | `0336f8c3` |
| AC-31 | plan 4, Task 54 | `test_generator.py::test_ac31_constructed_shares_replications_and_an_edit` | `0336f8c3` |
| AC-35 | plan 4, Task 54 | `test_generator.py::test_ac35_arrivals_start_after_the_first_gap` | `0336f8c3` |
| AC-39 | plan 4, Task 54 | `test_generator.py::test_ac39_construction_is_reproducible` | `0336f8c3` |
| AC-42 | plan 4, Task 54 | `test_generator.py::test_ac42_sr01_demand_from_the_builtin_generator` (sizing half: plan 3's `test_sizing.py::test_sr01_worked_sizing`) | `0336f8c3` |
| AC-53 | plan 4, Task 57 | `test_named_scenarios.py::test_ac53_sr03a_d_with_named_policies` | `e24959bc` |
| AC-54 | plan 4, Task 58 | `benchmarks/plant_load.py`, recorded under "SR-04 measurements" (three seeds to `t_1`); its smoke tests `test_plant_benchmarks.py::test_plant_load_runs_sr04_without_a_trace` and `::test_plant_load_runs_sr04_with_a_trace`; sizing half: plan 3's `test_sizing.py::test_sr04_nominal_values` | `c20238cd` |
| AC-55, re-run | plan 3, Task 47 (owner); plan 4, Task 57 (regression) | `test_named_scenarios.py::test_ac55_sr01_order_1_with_named_policies` (plan 3's `test_chronology.py::test_ac55_sr01_order_1_matches_its_chronology` passes unchanged) | `e24959bc` |
| AC-48, re-run | plan 3, Task 44 (owner); plan 4, Task 57 (regression) | `test_named_scenarios.py::test_sr02_runs_to_its_horizon_with_named_policies` | `e24959bc` |
| AC-14, re-run | plan 3, Task 45 (owner); plan 4, Task 56 (regression) | `test_registry.py::test_an_experiment_by_policy_name` (experiments by policy name: equal replication indices draw the same demand under `FifoPallet` and `NearestPallet`) | `3e437d74` |

Counts: plan 4 owns 10 cases, AC-15, AC-27, AC-28, AC-29, AC-31, AC-35, AC-39, AC-42, AC-53 and AC-54, all landed
(AC-54 as a recorded measurement with its smoke tests, as plan 3's table set it); its three regressions, of AC-14,
AC-48 and AC-55, are landed. With plan 3's table, every one of the 55 cases of §17 has its test.

## Gates

### Index of the plan's gates

The gates of the plan's "Sequence and gates", each with where its evidence is:

| After | Gate | Evidence |
|---|---|---|
| Task 54 | The generator issues SR-01's five orders through `build_plant` (AC-42) | Evidence, row AC-42: `test_generator.py::test_ac42_sr01_demand_from_the_builtin_generator` |
| Task 56 | `benchmarks/plant_policy_safety.py --worlds 1000 --first 9961000` exits 0 | "The legality worlds and the benchmark" (Task 56's run), and its rerun on `dd9ed5a2` in the release gates below |
| Task 57 | Design §11 row 4 (SR-01 to SR-03 with named policies only); the survey within W85's gate; `StandardTrafficPolicy` measured on W85's families | "Scenario runs"; "SR-03A under WaitOnly"; "The standard traffic policy" |
| Task 58 | SR-04 measured under both traffic policies | "SR-04 measurements" |
| Task 60 | The release gates | "Release gates on `dd9ed5a2`" below, and the whole suite again after the fix of the acceptance review |

### Release gates on `dd9ed5a2` (Task 60)

Run by Task 60 on 2026-12-08 on bigboss (Apple M4 Pro, 12 cores, 48 GB, macOS 27.2.1, arm64) with CPython 3.14.3 in
the project environment (uv 0.13.13, ruff 0.17.6, ty 0.0.112, zensical 0.1.4). The code is that of `dd9ed5a2`: the
working tree differed from it only by this task's edits to this record, the design and the companion, which no test,
benchmark or build reads. Each gate ran alone, with at most four worker processes and under a `timeout`; before and
after each, no process of the task was left and none of another session's was seen running a test or a benchmark.
The outputs are kept, git-ignored, under `.superpowers/sdd/2026-12-02-warehouse-4-demand-and-policies/scratch60/`.

| Gate | Command | Load average (1 min), start to end; time | Outcome |
|---|---|---|---|
| Overhead with no subscriber, CPython 3.14.3, against both baselines | the steps of CI's `bench` job, "Mode none against released and stripped 0.12.0 (gate)": `run.py --mode none --warmup 1 --repeat 5 --processes 3` on `jobshop10-u90-5k` and `jobshop10-u95-5k` for the released `simulatte==0.12.0`, its copy without `env.debug` calls (`strip_debug.py`) and the head, then `compare.py` with `--budget 0.03 --noise 0.02` and `--budget 0.105 --noise 0.02` (script `scratch60/bench/overhead.sh`; head the project environment, an editable install of `dd9ed5a2`; base and stripped environments those built for plan 3's gate after Task 48, whose dependency versions `uv.lock` has not changed since) | 1.58 to 1.70, 02:45 to 02:46, the first gate run, while the load was low | **Pass**, exit 0. u90: -24.9 % against the released 0.12.0 (limit +5.0 %), +6.9 % against the copy without `env.debug` calls (limit +12.5 %); u95: -23.9 % and +6.5 %. Head medians 0.477 s (u90) and 0.515 s (u95), IQR 0.003 and 0.005 s; released 0.635 and 0.677 s; stripped 0.446 and 0.484 s |
| Whole suite with coverage | `timeout 1800 uv run --all-extras pytest -n 4 -p no:cacheprovider -q` | 1.99 to 2.78, 02:46 to 02:56 | **Pass**, exit 0: `Required test coverage of 99% reached. Total coverage: 99.41%`; `9049 passed, 1 skipped, 12 warnings in 614.59s (0:10:14)`. The 12 warnings are the deprecation warnings of `starlette`, `websockets` and `uvicorn` that the base has |
| Lint, format, types | `uv run --all-extras ruff check`; `uv run --all-extras ruff format --check`; `uv run --all-extras ty check src` (the first two with no path, the whole repository, as CI's lint step) | 2.88 | **Pass**, exit 0 each: `All checks passed!`; `704 files already formatted`; `All checks passed!` |
| Documentation | `uv run --all-extras zensical build` | 2.89 | **Pass**, exit 0: `No issues found` |
| Legality of the reference policies, 1,000 worlds | `timeout 7200 uv run --all-extras python benchmarks/plant_policy_safety.py --worlds 1000 --first 9961000 --jobs 4 --limit 600` | 2.28 to 4.53, 02:57 to 03:42 | **Pass**, exit 0, 2,744 s, median 7.8 s and at most 104.8 s a world, invariants on, 4 worker processes. **Every count equals the record's** (Task 56's rerun, "Reference policies"): completed 811, stood still 175, `deadlock` 5 (three of W71's first residual, seeds 9961490, 9961527, 9961776; two `aisle_crossing`, 9961007 and 9961508, at the same instants with the same diagnoses), `battery_depleted` 9 (the same nine seeds), `invalid_decision` and `stalled` 0, waits for a row 0 (`held` 0, `gated` 0), a deadlock holding a lane zone 0, cut 0, raised 0; with `congestion` 524 (`StandardTrafficPolicy` 258, no deadlock, 2 depletions; `WaitOnly` 266, 5 deadlocks, 2 depletions), free flow 476 (5 depletions); by charging `EnergyAware` 278 (9 depletions), `ThresholdThenFull` 268 (4 deadlocks), none 454 (1 deadlock); `bundled` waits 798; battery active in 546 |
| PyPy lane | `UV_PROJECT_ENVIRONMENT=/tmp/t60bench/venv-pypy-3.12 uv sync --dev --python pypy-3.12 --frozen` (an environment outside the worktree), then with the same environment `MPLBACKEND=Agg timeout 3600 uv run --frozen --python pypy-3.12 pytest tests/core tests/execution tests/intralogistics tests/layout -o addopts="-q -p no:cacheprovider" -rs` (serial, as CI's lane and as plan 1, Task 20 and plan 3, Task 50 ran it; `tests/intralogistics` holds `plant/`, plan 4's tests included) | 4.17 to 1.67, 03:43 to 04:14 | **Pass on its first run**, exit 0 (PyPy 3.12.15, 8.0.1): `8914 passed, 24 skipped, 8 warnings in 1878.10s (0:31:18)`; no failure, so the race of `test_kpi.py::test_writer_failure_propagates_on_samples` that plan 3 recorded did not show. Plan 3's run passed 8,583; the 331 more are plan 4's tests, every one passing on PyPy within its timeout (the smoke tests of the three benchmarks, whose timeouts were sized on CPython, included). The 24 skips and 8 warnings are those of plans 1 and 3's records: tests of extras the lane does not install (`starlette`, `watchfiles`, `gymnasium`, `numpy`), `test_entities.py` (every PyPy object supports weak references) and `test_windows_job.py`; the deprecation warning of PyPy's `itertools` under `copy` and `pickle` |
| Demand across interpreters | the scratch script of "Demand across interpreters", under `uv run --frozen --python 3.12`, `3.15`, `pypy-3.12` and the project's 3.14 | 2.65 to 2.60, 02:56 to 02:57 | Documentation, not a gate: the four agree (above) |

### After the acceptance review (`442535cb`)

The fix of the acceptance review's findings (I1, M1) changed `plant/generator.py` and `plant/profiles.py` and their
tests (`442535cb`); the other findings changed documents only. On 2026-12-08 on bigboss, the whole suite on `442535cb`
with the documents' edits in the working tree, `timeout 1800 uv run --all-extras pytest -n 4 -p no:cacheprovider -q`,
load average 2.34 at the start and 2.06 at the end: **Pass**, exit 0, `Required test coverage of 99% reached. Total
coverage: 99.41%`; `9066 passed, 1 skipped, 12 warnings in 640.45s (0:10:40)` (17 tests more than Task 60's run, the
fix's). Lint, format and types clean; `zensical build` reports no issues. No benchmark was run again: the fix changes
what `check` and `prepare_demand` accept and the order of the report's ranking, not a run of a prepared plant (the
pinned digests of the examples printed the same values).

The two benchmarks of plan 4 that are not gates, `plant_deadlock_survey.py` and `plant_load.py`, were not run again:
their results are Tasks 57 and 58's, on the same library code (`git diff d945c01d..dd9ed5a2 -- src/` is empty: nothing
under `src/` changed after the commit Task 57's campaign ran on), and their smoke tests passed in the whole suite above.
The generic safety benchmarks (`layout_safety.py`, `lane_safety.py`) were not run: plan 4 changed no generic code
(`git diff 7cf385da..dd9ed5a2 -- src/` touches only six files of `src/simulatte/intralogistics/plant/`, five of them
new). The Studio workspace was not run: plan 4 changed nothing under `studio/`.

## Decisions

### P4-D1 to P4-D18, with the rulings given

The decisions the plan took before it was built ("Decisions this plan takes"), each with what was ruled on it and how
it stands. The plan named P4-D5 as deserving the maintainer's ruling; Davide confirmed P4-D8 to P4-D10 (W54, W55),
ruled on P4-D1 (W53) and decided P4-D16 (W59) on 2026-12-02. W ids are the design's (§4).

| Decision | What it decides | Ruling | As built |
|---|---|---|---|
| P4-D1 | Draws with the methods of `random.Random`, sums with `math.fsum`; generated demand reproducible on one interpreter version and platform (companion D-04) | Ruled by Davide on 2026-12-02 (W53), replacing a first version that re-implemented the samplers | Built (Tasks 51 to 54), held by the `ast` check of `test_draws.py`; one observation across four interpreters agreed ("Demand across interpreters") |
| P4-D2 | The draw of each distribution form | No ruling of its own | Built (Task 51, `draws.sampler`); companion X-24 |
| P4-D3 | The composition's configuration: saved profiles and records, `prepare_demand`, nothing constructed at build time | No ruling of its own; the stage's controller ruled at Task 54's review that D-48 and D-50 bind over the brief's fingerprint-only wording, so a stale target or an edited concentration is refused too | Built (Tasks 52 to 54); companion §2.2, D-48, D-49 |
| P4-D4 | Custom composers passed to `builtin_demand`, identity and version equal to the record's, no registry | No ruling of its own | Built (Task 54); companion D-60 |
| P4-D5 | Where the built-in generator's orders are checked (the intake, with the generator's `quantity`) | Deserved the maintainer's ruling; none was given. Built by plan 3, Task 38 | Used as built (Task 54: the generator declares `quantity = Q`); stands, his to overturn |
| P4-D6 | Calibration details | No ruling of its own; the stage-6 amendment ruled the record of a calibration without a search (interval the configured bounds, ends where computed, steps empty, `sigma` None in advanced mode and under D-53) | Built (Task 52); companion D-54 |
| P4-D7 | A class given in `skus` in automatic mode is an error | No ruling of its own | Built (Task 53); companion D-43 |
| P4-D8 | A charged vehicle is free when it leaves its station (`PLACE_FREED`) | Confirmed by Davide on 2026-12-02 (W55); built by plan 3, Task 41 | The reference mission policies listen to it; Review Focus 4 holds in SR-02 (814.1 s) |
| P4-D9 | Stock charging slots never answer an illegal charge | Confirmed by Davide on 2026-12-02 (W54); built by plan 1, Task 11 | Used unchanged; no `invalid_decision` in the legality worlds with a battery |
| P4-D10 | The reference charging policy keeps plan 1's station choice | Confirmed by Davide on 2026-12-02 (W54) | Used unchanged |
| P4-D11 | Distances are lengths; ties within 1e-9 | No ruling of its own; the stage's controller kept, at Task 55's review, `RandomNearestSlot`'s grouping within 1e-9 for every group of its answer | Built (Tasks 55, 56); companion §15 |
| P4-D12 | Tie-break indices, never id text; plan 1's stock slots excepted | No ruling of its own | Built (Tasks 55, 56); companion §15 |
| P4-D13 | Registry names are class names; `plant_controller` fills no slot it is not given | Confirmed by Davide on 2026-12-05 (W57, blanket confirmation) | Built (Task 56): seventeen names in nine slots |
| P4-D14 | One plant per drawing policy; a second `attach` raises | No ruling of its own | Built (Task 55) |
| P4-D15 | AC-55 with named policies compares rack positions by (rack, vertical, level) | Amended 2026-12-06 (W77, W78): compared with a chronology derived by hand for the named policies | Built (Task 57): 165 events, no difference; `RandomNearestSlot` drew the other side for A1, as P4-D15 allows |
| P4-D16 | The row rule of the reference mission policies (F-34) | Decided by Davide on 2026-12-02 (W59); amended by W72, W75, W83 and W85 | Built (Task 56), for fleets B and C; no wait for a row in any run; the gate of W85 holds (SR-03A under `WaitOnly`) |
| P4-D17 | No index in reference policies; SR-04 measures the cost | No ruling of its own | Measured (Task 58): the policies' `decide` 18.8 % of a profiled traced run; the storage scan and `PlantView.orders()` named as the scans an index would serve |
| P4-D18 | One active mission per rack aisle and the order of service (W77, W78, W86) | Decided by the coordinator on Davide's delegation, 2026-12-06; amended by W85 and W86 (2026-12-07) and by W88 (below) | Built (Task 56); P4-D18's 450 runs, none failed (Task 57) |

The cost of each ruling in the table:

- P4-D1 (W53): drawn demand is reproducible on one interpreter version and platform only; a comparison across
  interpreters or machines needs a recorded demand trace, and no test pins a draw across interpreters.
- P4-D3 (D-48 and D-50 bind): hand edits of a prepared configuration are refused more often (below); the fix after
  the acceptance review adds the refusals of a calibration or construction made under other parameters.
- P4-D6 (the record without a search): its interval and ends are filled where no search ran, so a reader must take
  the empty steps, not those fields, as the sign that no search ran.
- P4-D8 (W55): a charged vehicle is free at its station's `PLACE_FREED`; SR-02's first A mission at 814.1 s depends
  on it. No cost observed.
- P4-D9 and P4-D10 (W54): plan 1's charging slots are kept unchanged, so `EnergyAware` at its default reserve 0 keeps
  no energy for rest or make-way moves: it emptied a battery in 9 of the 278 legality worlds that drew it (Gates).
- P4-D11 and P4-D13: see `RandomNearestSlot`'s grouping below; a registry name is its class name, so renaming a
  class renames its registry name.
- P4-D15 (W77, W78): AC-55 is compared with a chronology derived by hand for the named policies, which cost two
  derivations (the readings below), and rack positions are compared by (rack, vertical, level), which no longer
  checks the side `RandomNearestSlot` draws.
- P4-D16 (W59, W72, W75, W83, W85): no mission is given a position in a row that another vehicle holds, even where
  the wait would be short; not measured apart from W88's cost.
- P4-D18 (W77, W78, W86, W88): W88's measured cost, below.

### W88 and the rulings of the work

- **W88** (the coordinator, on Davide's delegation, 2026-12-07, after Task 55): within one round of decisions a request
  passed over because of the aisle rule reserves the aisles that blocked it against every younger request; nothing
  is kept between rounds. Found by the hand derivation of SR-01's first order, which showed that P4-D18 as worded
  changed no decision of that order. Built (Task 56) in one method, `reserve`, of `ByAppointmentNearestVehicle`;
  `AsFirstWorded` (`tests/intralogistics/plant/named.py`) turns it off for the measurements. Its cost, measured: SR-01's
  line waits 1529.3 s against 865.9 s (orders 3.72 against 3.58); SR-04, no cost (Tasks 57 and 58, above).
- **W88's scope is one question** (the coordinator, at Task 56's review): one call of the slot's `decide`, as the
  derivation took it and as "the policy keeps no memory" requires; the coordinator annotated W88's row (`62a4551b`).
  Cost if wrong: an older request that lost its free vehicle within the same round does not hold its aisle at the next
  question of that round.
- **A candidate refused for its aisle reserves the aisle also when it was refused for its row too; one refused for
  its row alone reserves nothing** (the coordinator, Task 56's review). Cost: a request blocked by both holds the aisle
  against younger requests at a question where it could not have used it anyway, so a younger request may wait one
  question longer; not measured apart, it is part of W88's measured cost above.
- **`uses_helpers=False` raises only for `ByAppointmentNearestVehicle`**, which asks the helpers (the coordinator,
  Task 56's review). Cost: for a slot that asks no helper the flag is accepted and has no effect, so it tells a user
  nothing there; no run changes.
- **"A wait for a lane zone" is a wait in which the blocker holds the zone (`held`), or whose blocker's earlier
  pending claim on it gates the wait (`gated`)**; a `bundled` wait, which names a free zone claimed with the leg onto
  its junction, is a wait for the junction (the coordinator ratified the reading at Task 56's review and asked for
  `gated` to be counted). Cost: the 798 `bundled` waits of the 1,000 legality worlds (Gates) are not counted as waits
  for a row. If the reading were wrong, F-34's "no wait for a row" would not hold in those worlds; the reading rests
  on the pinned case (C-3's two waits on `C:0`, "A wait for a lane zone") and on the claim rule of G-34, not on a
  reading of each of the 798.
- **`aisle_crossing` is a `WaitOnly` limit of aisles that routes cross; no rule is added**; it becomes a stop only if
  it appears in the gates of SR-03A or SR-04 (the coordinator, Task 56's review). It did not appear there. Cost: 2 of
  the 266 congested `WaitOnly` legality worlds deadlock in this shape, and its three-vehicle relative fails 3 of the
  30 two-day runs of `sr04-shared` under `WaitOnly` (none under `StandardTrafficPolicy`); those are failed
  replications, reported apart. The two legality worlds were not run again under `StandardTrafficPolicy`.
- **A deadlock's shape is `lane` only when a vehicle of the cycle holds a lane zone** (the review of Task 57: the
  classifier had labelled six of W71's first residuals `lane` because a waiter's request named the row it was about to
  enter; corrected in `827c1fd0`). The gate's line of the legality table is worded so since Task 60. Cost: the counts
  by shape moved (5 rows of `sr04x-drawn` and 1 of `sr04-shared` from `lane` to `residual`); a deadlock in which a
  waiter only asks for a row it is about to enter is not counted against F-34.
- **D-51's ties by exact popularity** (the stage's controller, Task 52's review): the profiles are ranked by
  popularity computed exactly from decimal text, ties by index, as the companion says; the brief's float signature was
  an argument. Cost if wrong: one function.
- **D-48 and D-50 bind** (the stage's controller, Task 54's review): the factory's `check` refuses a calibration made
  for another target and a saved concentration that the calibration does not give, besides a stale fingerprint. Cost
  if wrong: an extra refusal on hand edits.
- **D-45's X-06 check in the construction** (Task 53's review found it missing; fixed in `3e80ea45`): each profile's
  weights and the probabilities must sum to 1 within X-06's tolerance, and code shares that do not sum to 1 are
  refused. Cost: such configurations raise a `ConfigError` instead of saving profiles; no measured run changed.
- **`RandomNearestSlot` groups every group of its answer within 1e-9** (the stage's controller, Task 55's review;
  P4-D11). Cost: slots whose distances differ by at most 1e-9 are drawn among as equals, so the strictly nearest is
  not always chosen when two distances differ only by rounding, which is the purpose.
- **The helpers answer every candidate, one draw per question** (the coordinator's ruling on the review of stage 5,
  point 6, in the plan's amendment of 2026-12-07; built in Task 55). Cost: each question scans every candidate, part
  of the policies' `decide`, 18.8 % of a profiled traced SR-04 run (P4-D17).
- **A C row is released at the `VEHICLE_IDLE` of its mission's conclusion** (the plan's amendment of 2026-12-07,
  W83, P4-D16): the reference policies queue nothing, so the conclusion raises `VEHICLE_IDLE`; no text relies on
  `ROW_LEFT` to free a C row. Cost: a C row is held until its mission's conclusion, never freed earlier at its
  vehicle's leaving; a policy that queues C missions cannot rely on `VEHICLE_IDLE` and must listen to `ROW_LEFT`. Not
  measured.
- **The generic helper names stay exported** (`index`, `sampler`, `bases`, `calibrate`, `fingerprint`,
  `class_counts`, `target_shares`; the stage's controller at Task 59's review: the API is unstable). Cost: seven more
  names in `plant.__all__`; renaming or removing one later breaks code that imported it, which the unstable API
  allows but does not make free. The fix after the acceptance review already changed one: `fingerprint` takes a third
  argument, `settings`.
- **Readings of Task 57 accepted by the coordinator**: the spacing families issue rows at `s`, `2s`, …; no step cap
  where the table gives none (the wall limit bounds those runs); the fourth determinism run takes its plant from
  `test_generator.ac31_config()`, which `examples/plant_reference.py` then reproduces
  (`test_examples.py::test_the_two_plant_examples_share_one_plant_and_one_set_of_policies`). Cost: a spacing run has
  one row fewer by its horizon than with a first row at 0; an uncapped run is bounded only by its family's wall limit;
  the determinism run depends on a helper of a test module.
- **The rulings of the plan's "Amendment at the start of stage 6"** (the implementer session of stage 6, from its
  audit of the plan at `7cf385da`): the `sr04` family with `run.warm_up` 0 and its rows built as `Order`s; Task 58's
  smoke test to 200,000 s; the experiment's labels; stream states in place of draw counts in debug mode; the survey's
  constant part with `FixedComposer` at 300 s; test timeouts; the shared chronology comparison; the calibration record
  without a search (P4-D6 above); `test_three_rows_of_a_column_at_once` under the aisle rule; the parameters of the
  automatic profiles of the fourth determinism run, the observation across interpreters and the legality worlds;
  `PlantInvariants` off on the SR-04 families; the swap's minimal case as `test_swap.py` builds it; the files of the
  benchmarks and the `CLAUDE.md` line; the pinned lines of the examples; Review Focus 3's order; the factory's
  `check`; "the nearest-pallet order"; W88 (above); the full suite after each task with four workers. Cost of the one
  that bears on the evidence: with `PlantInvariants` off, no full-length SR-04 run (Task 58's three seeds to `t_1`,
  the survey's two-day SR-04 families) is checked by the invariants after every event; only Task 58's smoke run of
  SR-04 to 200,000 s is (`test_plant_benchmarks.py`, `--invariants on`). The others cost what their text says: a
  smoke test shorter than `t_1`, stream states read in place of draw counts, the four-worker suite's wall time.

### Deferred minors that bear on the companion or the design

Recorded in the stage's ledger, not fixed; none changes a rule or a result:

- A weight that underflows to 0.0 in floats gets no D-32 notice (Task 52); D-22, as amended, says such a SKU gets
  `theta_i = 0`.
- The construction's tolerance constant duplicates validation's X-06 constant (Task 53).
- `PlantView.orders()` filters every issued order at each call, so its cost grows with the horizon (Task 58; P4-D17).
- `plant_load.py` copies the survey's run set-up and reads `env._seq` for the events emitted (Task 58); the smoke
  tests' timeouts were sized on bigboss only (the PyPy lane, Gates, is their first run on PyPy).
- Re-preparing a prepared configuration adds `origins` entries with equal values (Task 54).
- The suite's tests of Task 55 use seeds 9960040 to 9960100, which the plan's seed ranges did not allot (Task 55).

## SR-01 order 1 chronology with named policies, reading R (reservation)

The coordinator ruled for reading R on 2026-12-07 (design W88). This derivation is the reference that
`test_ac55_sr01_order_1_with_named_policies` compares a run with; its fixture is the file named above.

Plan 4, Task 57 (AC-55's re-run), derived on 2026-12-07 by hand, before any run of the named reference policies and
without reading a run of SR-01 with the aisle rule on. It is the second of two derivations of the same chronology. The
first, "SR-01 order 1 chronology with named policies" (the section after this one; its fixture was
not committed), takes the order of service as P4-D18 and Task 56 word it; this one takes it with
a reservation, reading R below, at the coordinator's request after the first derivation found that the order of
service as worded changes no decision of order 1. Everything else is as in the first derivation: the policies of
SR-01, the aisle rule's holds, the row rule, the triggers, `NearestParking` for an idle vehicle with no mission,
re-asking only at triggers the slot listens to, and `RandomNearestSlot`'s side fixed to the smaller index. The table
as data is `tests/intralogistics/plant/fixtures/sr01_order1_named_chronology.json` (165 events, in the format of the first fixture). No value is
set to a run.

**Reading R.** At each question the missions A and B slot walks the requests in P4-D18's key order. When a request is
passed over for the aisle rule (every candidate it was offered, the storage slots of an A request or the retrieval
pallets of a B request, lies in an aisle held for its chosen vehicle), each aisle whose hold made it pass over is
reserved for the rest of that question, and no younger request of either kind is given a rack slot or a pallet in a
reserved aisle. The policy keeps no memory: the reservation ends with the question.

### Result in short

A and B missions alternate, one pallet at a time. At each A conclusion the B request (open since 600) is passed over
because `A-1` stands in the aisle; under R that reserves `aisle:W0`, so `A-1` is not given the next pallet and is sent
to rest; 1.549 s later it leaves the aisle and the B mission is confirmed. The next A mission is confirmed when `B-1`
leaves the aisle with the pallet. Each pallet waits 1.549 s in the rack for its B mission's confirmation (128.4 to
287.9 s in the first derivation). B1 is confirmed at 633.449 and B6 concludes at 994.949 (760.3 and 1101.0 in the
first derivation); A6 concludes at 936.849 (756.9). B2 to B6 are given to `B-1` on a rest move inside the row it has
just served: the move is interrupted and the mission starts where it comes to rest, 2.35 to 3.15 s after its
confirmation. No mission of order 1 waits for traffic. The C phase, the truck and the completion are unchanged (1800
to 2052.3).

### Method

As in the first derivation, with one mechanism more: a mission given to a vehicle on a rest move (F-14, W47, W69),
which neither Task 39's derivation nor the first one meets. It was read in the generic code: `fleet.py` (`assign`: a
mission given to a moving vehicle interrupts the move at once; `start_node`), `mission.py` (`start`, `_preempt`,
`_move`, `_begin`, `head`, `passing`), `travel.py` (`stop_node`, `_stop`, `_stop_from`, `stop_position`,
`_wants_claim`, `_capped`, `_sleep`, `_move`), `view.py` (`_route`) and `coordinator.py` (`_end_round`). The module of
the named policies was not read, no plant was built and nothing was run. Python served as a calculator.

Times. `s = sqrt(2 × 0.6 / 0.5) = sqrt(2.4) = 1.5491933384829668` s is the time `A-1` takes from rest on `W0:0` to
`W0:in`, 0.6 m at 0.5 m/s². Every instant of order 1 from 633.449 to 994.949 is a sum of tenths plus `s`, except the
confirmations of B2 to B6, which are a sum of tenths plus `2 s`. The text gives three decimals; the fixture gives the
floats (for example 633.4491933384829).

### Assumptions, each with its rule

Assumptions 1 to 16 of the first derivation hold as written there (motion, claims and the aisle's zone, the round,
rest, production, area assignment, services, lanes, the truck, ids, the aisle rule's holds, the queue's keys,
re-asking, vehicles, storage, retrieval). The following are added.

17. Reading R, as stated above. A request reserves an aisle only when it had a candidate and every candidate lies in
    a held aisle. A B request with no stock of its SKU, or with no free vehicle, was offered no candidate: no hold
    made it pass over, and it reserves nothing. Younger means later in the key order. A pass of the round repeated
    after a decision is a new question.
18. A free vehicle on a rest move (§15, F-14; `PlantView.free_vehicles`, `Fleet.moving`): `B-1` on its way to `PB` is
    free and is the nearest free B vehicle, being the only one. Its distance is taken from its `start_node`, the node
    at which an interrupt now would bring it to rest; inside its row the route from there starts with the way out by
    the side it entered (`View._route`, `MissionExecutor.head`), so it is finite.
19. Where an interrupted move comes to rest (design §8.3; `_stop`, `_stop_from`): a vehicle on an arc keeps that arc's
    profile, passes the arc's end at the planned speed, and comes to rest at the first node from that end on whose
    distance from it is at least the braking distance, `v² / 2d` = 1 m at 1 m/s. In a row the nodes are 1.2 m apart
    and the vehicle cruises at 1 m/s from its first metre, so it comes to rest on the second node ahead of it, 1.2 m
    beyond the next one; the claims held reach that node (the horizon lies at least the look-ahead of 1 m beyond the
    end of the next arc, `_wants_claim`). From rest at the position to rest at that node, `x` metres on, the move
    takes `x + 2` s. The origin of a B mission is a rack slot, with no approach, so W69's junctions are none
    (`MissionExecutor.passing`).
20. Confirmation and start (`Fleet.assign`, `MissionExecutor._preempt`, `_move`, `_begin`): the mission is confirmed
    at the decision and the interrupt is sent at that instant; the mission starts (`mission.started`, its unloaded
    travel) at the instant the move comes to rest, on that node. Between the two it is queued and confirmed, so it
    holds its aisle for other vehicles (`held_aisles` counts queued missions) and its vehicle is not free.
21. A vehicle left idle on a service node with no mission is sent to its parking area by `NearestParking` in that
    round and starts at once (assumption 4 of the first derivation): `A-1` at each A conclusion, `B-1` at each B
    conclusion. `A-1` reaches `PA` (9.9 m, 11.9 s) before its next mission each time; `B-1` does not reach `PB` between
    two missions.

### The decisions of the named policies under R

Area assignment, missions C, traffic and routing are as in the first derivation. The questions of the missions A and
B slot up to the first A mission after B1, each with its answer; the queue is B of S1, key (600, 0, 1, 0), B of S2,
key (600, 0, 1, 1), then the A requests by `ready_at`:

| Time | Trigger | The queue, in order, and the answer |
|---|---|---|
| 600 | `AREA_ASSIGNED` | B of S1, B of S2: no stock, no candidate, nothing reserved. No A request. None |
| 605 | `PALLET_READY` | B requests: no stock, nothing reserved. A of `pallet-1`: `A-1` on `PA`, slots of `W0:0` level 0, no aisle held for `A-1`. A1: `pallet-1` to `rack-W0/0` by `A-1` |
| 625.3 | `PALLET_READY` | B: no stock. A of `pallet-2`: no free A vehicle. None |
| 631.9 | `PALLET_STORED`, `VEHICLE_IDLE` | B of S1: `B-1` free on `PB`, destination `area-0.0/32`, row 3 not held, retrieval gives `pallet-1`; its aisle is held for `B-1` (`A-1` stands on `W0:0`): passed over for the aisle rule, **`aisle:W0` reserved**. B of S2: no stock. A of `pallet-2` (ready 625.3, younger): every slot `storage` gives is in `aisle:W0`, reserved: not served. None. Rest: `A-1`, idle on a service node with no mission, is sent to `PA` and starts |
| 633.449 | `AISLE_LEFT` (`A-1` passes `W0:in` towards `A:1`) | B of S1: no vehicle is in the aisle and no mission holds it. B1: `pallet-1` to `area-0.0/32` by `B-1`, which starts from `PB`. Pass repeated: the B requests have no free vehicle (no candidate, nothing reserved); A of `pallet-2`: `A-1` is free on its rest move, but the aisle is held for it by B1, confirmed and not picked up: passed over (the aisle is reserved; no younger request exists). None |
| 643.8 | `VEHICLE_IDLE` (`A-1` on `PA`) | B: no free vehicle. A of `pallet-2`: held by B1, passed over. None; `A-1` stays on `PA` |
| 654.049 | B1's pick-up end (a position freed) | A of `pallet-2`: B1's pallet is on board, but `B-1` is in the aisle: passed over. None |
| 660.349 | `AISLE_LEFT` (`B-1` passes `W0:out` towards `B:4`, 6.3 s after its pick-up end) | B of S1: no free vehicle, nothing reserved. A of `pallet-2`: `A-1` free on `PA`; both slots of `W0:0` level 0 are free (`rack-W0/0` since 654.049); the aisle is not held for `A-1`. A2: `pallet-2` to `rack-W0/0` by `A-1` |
| 680.649 | `PALLET_READY` (`pallet-3`) | B: no free vehicle (B1 loaded). A of `pallet-3`: no free A vehicle. None |
| 683.949 | `VEHICLE_IDLE` (B1 concluded) | B of S1 (residual 3): `B-1` free, destination `area-0.0/21`, but no stock (`pallet-2` is on board `A-1`): no candidate, nothing reserved. A of `pallet-3`: no free A vehicle. None. Rest: `B-1` is sent to `PB` and starts from `SA0.0:3.11` |
| 687.249 | `PALLET_STORED`, `VEHICLE_IDLE` (A2 concluded) | B of S1: `B-1` free (on its rest move, in row 3), destination `area-0.0/21`, row 2 not held, retrieval gives `pallet-2`; aisle held for `B-1` (`A-1` stands on `W0:0`): passed over, **`aisle:W0` reserved**. A of `pallet-3`: not served. None. Rest: `A-1` to `PA` |
| 688.798 | `AISLE_LEFT` (`A-1`) | B2: `pallet-2` to `area-0.0/21` by `B-1`, whose rest move is interrupted; it comes to rest on `SA0.0:3.6` at 691.949 and B2 starts there. A of `pallet-3`: held by B2, passed over. None |
| 722.149 | `AISLE_LEFT` (`B-1`) | A3: `pallet-3` to `rack-W0/0` by `A-1` from `PA` |

From there the cycle repeats for each pallet `k`, with the instants of the table below: A`k` concludes at `P`; the B
request is passed over and reserves the aisle, `A-1` is sent to rest; at `P + s` (`AISLE_LEFT` of `A-1`) B`k` is
confirmed for `B-1` on its rest move; `B-1` picks up and leaves the aisle (`AISLE_LEFT` of `B-1`), where A`k+1` is
confirmed for `A-1` on `PA`; B`k` concludes with no stock for the next B request (the next pallet is on board `A-1`,
1.7 to 4.5 s from its slot), so `B-1` is sent to rest. From B5 on the B request is that of S2 (the request of S1 is
closed when B4 is confirmed, residual 0).

| Pallet | A concluded, aisle reserved (`P`) | `AISLE_LEFT` of `A-1`, B confirmed (`P + s`) | B started | B's pick-up end | `AISLE_LEFT` of `B-1`, next A confirmed | B concluded, `B-1` sent to rest |
|---|---|---|---|---|---|---|
| 1 | 631.9 | 633.449 | 633.449 | 654.049 | 660.349 | 683.949 |
| 2 | 687.249 | 688.798 | 691.949 | 715.849 | 722.149 | 746.549 |
| 3 | 749.049 | 750.598 | 753.349 | 779.249 | 785.549 | 810.749 |
| 4 | 812.449 | 813.998 | 816.349 | 844.249 | 850.549 | 872.949 |
| 5 | 877.449 | 878.998 | 882.149 | 903.649 | 909.949 | 933.149 |
| 6 | 936.849 | 938.398 | 941.149 | 964.649 | 970.949 (no A request) | 994.949 |

Checks of the cycle, each time: the next pallet is on the line before the A confirmation (ready 625.3, 680.649,
742.449, 805.849, 870.849, that is 35.0 to 44.7 s before); `A-1` is on `PA` before it (643.8, 699.149, 760.949,
824.349, 889.349); B`k` concludes before A`k+1` (3.3, 2.5, 1.7, 4.5, 3.7 s before), so `B-1` is on a rest move, in
its row, when B`k+1` is confirmed; the row of B`k+1`'s destination is never the row `B-1` stands in, and no other
vehicle or mission is in `area-0.0`, so the row rule passes over nothing.

**Storage.** Each A mission is decided after the previous pallet has left the rack, so both sides of `W0:0` level 0
are free every time and all six A missions go to `W0:0` level 0: `rack-W0/0` with the smaller side. A run may name
`rack-W0/2` at any of the six. **Retrieval.** `FifoPallet` is offered one pallet each time.

**Rest.** `A-1` is sent to `PA` at 631.9, 687.249, 749.049, 812.449, 877.449 and 936.849 and arrives 11.9 s later each
time; `B-1` is sent to `PB` at 683.949, 746.549, 810.749, 872.949 and 933.149, each move interrupted, and at 994.949,
arriving at 1015.449.

### Where R decides otherwise than the first reading

The first difference is at 631.9. With the definitions as written, the A request of `pallet-2` is served there (the
aisle is not held for `A-1`), and A2 to A6 follow at each A conclusion while the B request waits until 760.3. Under R
the B request's pass-over at 631.9 reserves the aisle, the A request is not served, `A-1` goes to rest and B1 is
confirmed at 633.449. The same decision differs at every later A conclusion with a pallet waiting on the line
(687.249, 749.049, 812.449, 877.449): no A mission is confirmed there. Every other answer follows from the states
these produce: under R an A mission is confirmed only at `B-1`'s `AISLE_LEFT`, and a B mission at `A-1`'s.

### The instants at which the aisle is reserved

Reservations that change an answer, all by a B request passed over because `A-1` stands in the aisle after its
drop-off, against the A request of the next pallet: 631.9 (against `pallet-2`), 687.249 (`pallet-3`), 749.049
(`pallet-4`), 812.449 (`pallet-5`), 877.449 (`pallet-6`). At 936.849 the B request of S2 reserves the aisle in the
same way and no A request is open.

Reservations that change nothing: by the A request of the pallet waiting on the line, passed over because B`k` holds
the aisle or `B-1` is in it, at each question between `P + s` and `B-1`'s `AISLE_LEFT` (the repeated pass at `P + s`,
`A-1`'s arrival on `PA`, B`k`'s start, `B-1`'s `ROW_LEFT`, B`k`'s pick-up end). The only younger requests are later
pallets, of which none is on the line (one line, one pallet at a time), so nothing is refused by them.

The aisle is not reserved at 600, 605, at a `PALLET_READY`, at a B conclusion or at `B-1`'s `AISLE_LEFT`: there the B
request has no stock or no free vehicle, which is not a pass-over for the aisle rule (assumption 17).

### The interrupted rest moves of `B-1`

Each row gives the rest move that B`k` interrupts: its start (the conclusion of B`k−1`), the time elapsed at the
confirmation, where `B-1` is then (1 m after 2 s, then 1 m/s), the node it comes to rest on (assumption 19) and the
instant, which is the start of B`k`.

| Mission | Rest move from, at | Elapsed at confirmation | `B-1` is | Comes to rest on | Move's length, time | B started |
|---|---|---|---|---|---|---|
| B2 | `SA0.0:3.11`, 683.949 | 4.849 s | 3.849 m on, between `SA0.0:3.8` (3.6 m) and `SA0.0:3.7` (4.8 m) | `SA0.0:3.6` | 6.0 m, 8.0 s | 691.949 |
| B3 | `SA0.0:2.11`, 746.549 | 4.049 s | 3.049 m, between `SA0.0:2.9` and `SA0.0:2.8` | `SA0.0:2.7` | 4.8 m, 6.8 s | 753.349 |
| B4 | `SA0.0:1.11`, 810.749 | 3.249 s | 2.249 m, between `SA0.0:1.10` and `SA0.0:1.9` | `SA0.0:1.8` | 3.6 m, 5.6 s | 816.349 |
| B5 | `SA0.0:3.10`, 872.949 | 6.049 s | 5.049 m, between `SA0.0:3.6` and `SA0.0:3.5` | `SA0.0:3.4` | 7.2 m, 9.2 s | 882.149 |
| B6 | `SA0.0:2.10`, 933.149 | 5.249 s | 4.249 m, between `SA0.0:2.7` and `SA0.0:2.6` | `SA0.0:2.5` | 6.0 m, 8.0 s | 941.149 |

The elapsed time is `27.2 − L + s`, with `L` the length of B`k−1`'s loaded travel (23.9, 24.7, 25.5, 22.7, 23.5): the
A mission confirmed at `B-1`'s `AISLE_LEFT` concludes 26.9 s later and `A-1` leaves the aisle `s` after that, while
B`k−1` concludes `L − 0.3` s after that `AISLE_LEFT`. `B-1` passes a node `n × 1.2` m on at `n × 1.2 + 1` s (2.2, 3.4,
4.6, 5.8, 7.0), so the confirmation falls at least 0.151 s from a node passage (B4: 3.249 against 3.4): the node of
rest does not hang on a tie.

### Routes of order 1's missions

Lengths in metres, times in seconds from rest to rest (`L + 2`); segment lengths as in the first derivation.

| Travel | Nodes | Length | Time |
|---|---|---|---|
| A unloaded (A1 to A6) | `PA`, `A:park`, `A:base-`, `A:0`, `A:1`, `L1` | 9.3 | 11.3 |
| A loaded (A1 to A6) | `L1`, `A:1`, `W0:in`, `W0:0` | 5.6 | 7.6 |
| `A-1` to rest after each A mission (not a mission) | `W0:0`, `W0:in`, `A:1`, `A:0`, `A:base-`, `A:park`, `PA` | 9.9 | 11.9 |
| B1 unloaded | `PB`, `B:park`, `B:base-`, `B:0`, `B:1`, `B:2`, `B:3`, `B:4`, `W0:out`, `W0:5`, `W0:4`, `W0:3`, `W0:2`, `W0:1`, `W0:0` | 14.6 | 16.6 |
| B1 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `SA0.0:3.in`, `SA0.0:3.1` ... `SA0.0:3.11` | 23.9 | 25.9 |
| B2 unloaded | `SA0.0:3.6` ... `SA0.0:3.1`, `SA0.0:3.in`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 17.9 | 19.9 |
| B2 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `B:2`, `SA0.0:2.in`, `SA0.0:2.1` ... `SA0.0:2.11` | 24.7 | 26.7 |
| B3 unloaded | `SA0.0:2.7` ... `SA0.0:2.1`, `SA0.0:2.in`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 19.9 | 21.9 |
| B3 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `B:2`, `B:1`, `SA0.0:1.in`, `SA0.0:1.1` ... `SA0.0:1.11` | 25.5 | 27.5 |
| B4 unloaded | `SA0.0:1.8` ... `SA0.0:1.1`, `SA0.0:1.in`, `B:1`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 21.9 | 23.9 |
| B4 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `SA0.0:3.in`, `SA0.0:3.1` ... `SA0.0:3.10` | 22.7 | 24.7 |
| B5 unloaded | `SA0.0:3.4` ... `SA0.0:3.1`, `SA0.0:3.in`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 15.5 | 17.5 |
| B5 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `B:2`, `SA0.0:2.in`, `SA0.0:2.1` ... `SA0.0:2.10` | 23.5 | 25.5 |
| B6 unloaded | `SA0.0:2.5` ... `SA0.0:2.1`, `SA0.0:2.in`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 17.5 | 19.5 |
| B6 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `B:2`, `B:1`, `SA0.0:1.in`, `SA0.0:1.1` ... `SA0.0:1.10` | 24.3 | 26.3 |
| C1 to C6 and the truck service | as in the first derivation | | |
| `B-1` to rest after B6 (not a mission) | `SA0.0:1.10` ... `SA0.0:1.in`, `B:1`, `B:0`, `B:base-`, `B:park`, `PB` | 18.5 | 20.5 |

`B-1` leaves the aisle 6.3 s after each pick-up end on `W0:0` (5.3 m from rest to `W0:out`, as W72's section of plan
3's record derives), and `A-1` leaves it `s` after each drop-off end.

### Derived table

Order, production, area and truck:

| Time | Event |
|---|---|
| 600 | `order-1` issued and released; batch (order-1, S1) of 4 assigned to `stand-L1`, pallet 1 started; `order-1` assigned to `area-0.0` of `dock-D0`, sequence 1 |
| 605, 625.3, 680.649, 742.449, 805.849, 870.849 | the six ends of production: `pallet-1` to `pallet-6` created on `stand-L1` (started at 600, 620.3, 675.649, 737.449, 800.849, 865.849) |
| 800.849 | batch S1 completed at the pick-up of `pallet-4`; batch (order-1, S2) of 2 assigned to `stand-L1`, `pallet-5` started |
| 925.249 | batch S2 completed at the pick-up of `pallet-6` |
| 810.749 | column 10 of `area-0.0` opened (third drop-off of column 11) |
| 1800 to 2052.3 | as in the first derivation: truck at 1800, column 11 done 1896.1, column 10 done and `area-0.0` freed 2023.3, departure and completion 2052.3 |

Missions, in confirmation order (C1 to C6 as in the first derivation, with the same pallets, positions and times):

| Mission | Id | Pallet | Vehicle, start node | From, to | Confirmed | Started | At origin | On board | At destination | Placed, concluded |
|---|---|---|---|---|---|---|---|---|---|---|
| A1 | `mission-1` | `pallet-1` S1 | `A-1`, `PA` | `stand-L1/0`, `rack-W0/0` | 605 | 605 | 616.3 | 620.3 | 627.9 | 631.9 |
| B1 | `mission-2` | `pallet-1` | `B-1`, `PB` | `rack-W0/0`, `area-0.0/32` (`SA0.0:3.11`) | 633.449 | 633.449 | 650.049 | 654.049 | 679.949 | 683.949 |
| A2 | `mission-3` | `pallet-2` S1 | `A-1`, `PA` | `stand-L1/0`, `rack-W0/0` | 660.349 | 660.349 | 671.649 | 675.649 | 683.249 | 687.249 |
| B2 | `mission-4` | `pallet-2` | `B-1`, `SA0.0:3.6` | `rack-W0/0`, `area-0.0/21` (`SA0.0:2.11`) | 688.798 | 691.949 | 711.849 | 715.849 | 742.549 | 746.549 |
| A3 | `mission-5` | `pallet-3` S1 | `A-1`, `PA` | `stand-L1/0`, `rack-W0/0` | 722.149 | 722.149 | 733.449 | 737.449 | 745.049 | 749.049 |
| B3 | `mission-6` | `pallet-3` | `B-1`, `SA0.0:2.7` | `rack-W0/0`, `area-0.0/10` (`SA0.0:1.11`) | 750.598 | 753.349 | 775.249 | 779.249 | 806.749 | 810.749 |
| A4 | `mission-7` | `pallet-4` S1 | `A-1`, `PA` | `stand-L1/0`, `rack-W0/0` | 785.549 | 785.549 | 796.849 | 800.849 | 808.449 | 812.449 |
| B4 | `mission-8` | `pallet-4` | `B-1`, `SA0.0:1.8` | `rack-W0/0`, `area-0.0/31` (`SA0.0:3.10`) | 813.998 | 816.349 | 840.249 | 844.249 | 868.949 | 872.949 |
| A5 | `mission-9` | `pallet-5` S2 | `A-1`, `PA` | `stand-L1/0`, `rack-W0/0` | 850.549 | 850.549 | 861.849 | 865.849 | 873.449 | 877.449 |
| B5 | `mission-10` | `pallet-5` | `B-1`, `SA0.0:3.4` | `rack-W0/0`, `area-0.0/20` (`SA0.0:2.10`) | 878.998 | 882.149 | 899.649 | 903.649 | 929.149 | 933.149 |
| A6 | `mission-11` | `pallet-6` S2 | `A-1`, `PA` | `stand-L1/0`, `rack-W0/0` | 909.949 | 909.949 | 921.249 | 925.249 | 932.849 | 936.849 |
| B6 | `mission-12` | `pallet-6` | `B-1`, `SA0.0:2.5` | `rack-W0/0`, `area-0.0/9` (`SA0.0:1.10`) | 938.398 | 941.149 | 960.649 | 964.649 | 990.949 | 994.949 |

Ids count from 1, as the fixture writes them; A and B confirmations alternate and no mission of another order is
confirmed before 1205. Each pallet goes to the staging position it has in the first derivation, so the C missions find
the same pallets in the same places.

### Waits

No traffic wait. The two vehicles are never in the aisle's zone together and never ask for it while the other holds
it: `A-1` claims it at each pick-up end on `L1`, for A2 to A6 15.3 s after `B-1` left it; `B-1` claims it with the leg `B:3` to
`B:4`, after its start, and `A-1` left the zone at `P + s`, which is B1's own confirmation for B1 (`B-1` asks 5.4 s
later, at `B:1`) and 2.35 to 3.15 s before the start of B2 to B6. They share no other node: `A-1` uses `PA`'s path,
backbone A, `L1` and the aisle from `W0:in`; `B-1` uses `PB`'s path, backbone B, the rows from the left and the aisle
from `W0:out`. No stuck wait, no operational wait, no lane wait (each row is free when it is claimed; `B-1` standing in
a row holds that row's zone itself). The truck waits 0 s in the yard and stays 252.3 s at the dock; the six C missions
last 42.05 s on average.

Waits of pallets for a vehicle (not traffic): on the line from ready to the start of the A pick-up 11.3, 46.349, 52.8,
54.4, 56.0, 50.4 s (the line stands with a finished pallet while the previous one is retrieved); in the rack from
entry to the B mission's confirmation 1.549 s each, to its start 1.549, 4.7, 4.3, 3.9, 4.7, 4.3 s. The last pallet is
staged at 994.949, 805.051 s before the truck arrives.

### Counts and simultaneous events

Counts as in the first derivation: 1 area assignment, 2 batches, 6 pallets, 6 A, 6 B and 6 C missions, 0 traffic,
stuck, operational and lane waits, 1 truck with 6 pallets, 1 departure; 165 events.

Order within an instant: at each A conclusion, pallet placed, then mission concluded, and nothing else of order 1 (the
rest move is not listed); at `P + s`, B`k` confirmed (and, for B1 only, started); at `B-1`'s `AISLE_LEFT`, the next A
mission confirmed and started; at each A pick-up end, the pick-up, then the next production started (at 800.849:
batch S1 completed, batch S2 assigned, `pallet-5` started; at 925.249: batch S2 completed); at 810.749: B3 placed,
column 10 opened, B3 concluded; at each other B conclusion, placed then concluded. For B2 to B6 `mission.confirmed`
and `mission.started` are different instants. From 1800 on as in the rule-off chronology. The three `assumed_order`
groups are those of the first derivation, the first at 810.749. The two chains (`A-1` with the line, `B-1`) meet at no
instant; the nearest two events are 0.1 s apart (`pallet-4` created at 742.449, B2 at its destination at 742.549), so
`unordered` is empty.

### Orders 2 and 3

- Order 2 is issued and assigned `area-0.1` at 1200, 205.051 s after B6 of order 1 concluded and 184.551 s after `B-1`
  reached `PB`; no request of order 2 meets one of order 1. Under R it runs the same alternation from 1205 (the rack
  is empty), towards `area-0.1`: its last B mission is confirmed at 1541.598 and concludes at 1596.549. All twelve
  missions of order 2 are confirmed before 1800.
- Order 3 is issued at 1800 and has no area, so it has no B request: its six A missions are consecutive (confirmed
  1805, 1831.9, 1855.1, 1879.2, 1904.2, 1930.1), as in the first derivation, and R reserves nothing there. At 2023.3
  it gets `area-0.0` and its first B mission goes to `B-1` on `PB`, for row 3, while `C-1` leaves row 1 for the last
  time. The C phase of order 1 is untouched.
- The generic ids of C1 to C6 stay null in the fixture; from these instants they come out as `mission-25`, `-28`,
  `-31`, `-33`, `-35`, `-36` counted from 1, as in the first derivation. Not binding.

### Differences from the first derivation, each with its cause

1. **631.9: no A2.** The B request's pass-over reserves the aisle (R), so `A-1` is sent to rest and B1 is confirmed at
   633.449 instead of 760.3.
2. **A and B alternate** (ids A1 1, B1 2, A2 3, ... B6 12) instead of six A missions and then six B missions. Cause:
   point 1 at every A conclusion.
3. **The A phase is longer**: A2 to A6 are confirmed at 660.349, 722.149, 785.549, 850.549, 909.949 instead of 631.9,
   655.1, 679.2, 704.2, 730.1, and A6 concludes at 936.849 instead of 756.9. Cause: each A mission waits for `B-1` to
   take the previous pallet out of the aisle, and starts from `PA` (11.3 s to `L1`) instead of from the aisle.
4. **The B phase is earlier**: 633.449 to 994.949 instead of 760.3 to 1101.0; column 10 opens at 810.749 instead of
   931.8. Staging ends 106.051 s earlier.
5. **All six pallets are stored on `W0:0` level 0** instead of two each on `W0:0`, `W0:1` and `W0:2`. Cause: the rack
   is empty at every storage decision.
6. **Production follows the A pick-ups**: pallets 3 to 6 created at 680.649, 742.449, 805.849, 870.849 instead of
   648.5, 671.7, 696.7, 721.7; S1 completed and S2 assigned at 800.849 instead of 691.7; S2 completed at 925.249
   instead of 743.5.
7. **Five interrupted rest moves**: B2 to B6 are confirmed while `B-1` is on a rest move and start 3.151, 2.751,
   2.351, 3.151 and 2.751 s later on a node of the row it is leaving. In the first derivation no move is interrupted
   and every mission starts at its confirmation.
8. **Times are not sums of tenths** from 633.449 to 994.949 (they carry `s`, or `2 s` for the confirmations of B2 to
   B6).
9. **Unchanged**: the 15 events up to A1's conclusion at 631.9 and the 61 from 1800 on; the pallet in each staging
   and truck position; the counts; no traffic wait in either.

### Readings and open points

1. No candidate, no reservation (assumption 17). If a B request with no stock, or with no free vehicle, also reserved
   the aisle, no A mission could be confirmed while a B request is open (not even A1 at 605), so this is the only
   reading under which R serves anything.
2. The reservation is kept within one question and a repeated pass is a new question; nothing in order 1 depends on
   the difference, since the state that makes the B request pass over at an A conclusion (`A-1` standing in the aisle)
   lasts through the round.
3. `A-1` not given a mission at an A conclusion is sent to rest in that round, and its departure from `W0:in` is the
   `AISLE_LEFT` at which B is confirmed (assumption 21). Without a rest decision there `A-1` would stay in the aisle
   and nothing would be served; the plant's rest rule (F-13) forbids staying on a service node.
4. The node on which an interrupted move comes to rest and the start of the mission at that instant (assumptions 19
   and 20) were read in the generic code and are not covered by an earlier chronology that a run agreed with: neither
   Task 39's nor the first derivation has an interrupted move. They fix the starts of B2 to B6 and every later
   instant. If a run differs there by a node (1.2 m, 1.2 s), this is the place to look.
5. The side of the rack (assumption 15 of the first derivation): under R every one of the six storage decisions has
   two free sides.
6. As in the first derivation: event names are labels; truck positions assume the first free one; the three
   `assumed_order` groups depend on the plant's hook placement; the generic triggers raised at pick-ups were not traced
   to their emitters, and the slot's answer at each is None.

## SR-01 order 1 chronology with named policies, as first worded (superseded)

Superseded by W88 (2026-12-07): the order of service is reading R, derived in the section before this one, which is
the reference the regression compares. This section is kept as the record of the order of service as first worded
and of the finding that led to W88; its fixture was not committed.

Plan 4, Task 57 (AC-55's re-run, P4-D15, P4-D18), derived on 2026-12-07 by hand, before any run of the named reference
policies and without reading a run of SR-01 with the aisle rule on. It is the reference that
`test_ac55_sr01_order_1_with_named_policies` compares a run with: a difference is investigated and explained here, and
no value is set to a run. The table as data was a fixture in the same format (165 events in the derived order,
the tolerance `1e-9` and the rule for simultaneous events beside them, the area assignment, the batches, the eighteen
missions with vehicle, pallet, origin and destination, and the counts), in the format of plan 3a's fixture
`tests/intralogistics/plant/fixtures/sr01_order1_chronology.json`, called the rule-off fixture below: that one was
derived for plan 3b's test policies with the aisle rule off, and stays their comparison.

The policies are those of SR-01 (§16.1): `AssignAtRelease`, `RandomNearestSlot`, `FifoPallet`,
`ByAppointmentNearestVehicle`, `ByAssignmentNearestVehicle`, `NearestParking`, `WaitOnly`, `ShortestDistanceRouter`,
and no charging slot (the battery is inactive).

### Result in short

The A phase is six consecutive A missions with no wait (605 to 756.9). The B request of order 1, open since 600, is
first in the queue at every question and is passed over at every one of them until 760.3, because `A-1` is in the
aisle or holds it with a confirmed A mission; B1 is confirmed at 760.3, when `A-1` leaves the aisle on its rest move
after A6. The B phase runs from 760.3 to 1101.0 with no wait. The C phase, the truck and the completion are those of
the rule-off chronology (1800 to 2052.3). No mission of order 1 waits for traffic. W78's order of service changes no
decision of order 1 (see "What the order of service changes in order 1").

### Method

The method is Task 39's. The inputs are SR-01's values, geometry and network (companion §16.1, with the aisle's zone
of W72 and G-38), the rules of §3 and §5 to §15, the definitions of the named policies in plan 4 (P4-D11 to P4-D18,
Tasks 55 and 56) and the generic mechanics of plans 1 and 2 as Task 39's derivation states them (its assumptions 1 to
10, which the run of the rule-off chronology agreed with on all 171 events). The run was followed event by event for
`A-1`, `B-1`, `C-1` and the line: every route by node ids with lengths from the coordinates, every travel time from the
trapezoidal profile, every service from K-04 and T-06, every decision from the round's order (F-21) and the policies'
definitions, and at every question of the missions A and B slot the queue of P4-D18 with the view's `held_aisles` and
`held_rows`. Python served only as a calculator (sums in exact fractions, one square root for two instants that are
not events of the table). Every time of the table is a sum of tenths.

Read for this derivation, and for what: Task 39's derivation and its W72 section (method, motion, routes, the
fixture's format); the companion's §3, §5 (D-01, D-10, D-11, D-60), §6 to §11, §15 and §16.1; plan 4's P4-D11 to
P4-D18 and Tasks 55 and 56; the design's W77, W78 and W86; in `plant/`: `view.py` (`vehicle_aisle`, `held_aisles`,
`vehicle_row`, `held_rows`, `free_vehicles`, `drop_position`, `pick_pallets`, `stock`, `ready_pallets`), `control.py`
(the trigger sets) and `rules.py` (`departed`, which raises `ROW_LEFT` and `AISLE_LEFT`); `tests/intralogistics/plant/
support.py` (`sr01_config`, `fixed_composer`) and `test_chronology.py` (how a fixture is compared: its labels count
pallets and missions from 1). The module of the named policies was not read, no plant was built and no test or
example was run.

### Assumptions, each with its rule

Assumptions 1 to 10 are Task 39's, kept, with W72's zone in place of the corridor in 2; 11 to 16 are new.

1. Motion (G-37; `plan_run`): `v = 1`, `a = d = 0.5`. A travel of length `L >= 2` with no stop takes `L + 2` s. From
   rest a vehicle covers its first metre in 2 s and each further metre in 1 s until it brakes, and a vehicle whose
   claims are granted as it asks never brakes before the end of its travel (look-ahead 1 m, margin 0). Nodes are
   released at departure and segments at arrival (vehicle length and gap 0).
2. What a claim holds (`network.py`; G-34, G-38, W72): a leg's segment and end node; the whole rest of the route when
   it enters a dead-end branch (`L1`, `D0`, the parking paths); a row's lane zone with the leg onto its junction; and
   the aisle's zone `aisle:W0` (capacity 1, hold-back, members `W0:in`, `W0:0` to `W0:5`, `W0:out`, no corridor over
   it), claimed with the leg onto the node before its first member (`L1` to `A:1` from the A side, `B:3` to `B:4` from
   the B side for order 1's routes) and released when its holder leaves its last member.
3. The round (F-21): physical updates first; then production assignment (P-03, P-04) and admission (T-03); then the
   slots in the order area assignment, missions A and B, missions C, rest (no charging slot), one decision per
   answer, the pass repeated while a slot decided; then the ready vehicles start, in fleet order A, B, C.
4. Rest (`NearestParking`, F-05, F-13): a vehicle on its fleet's parking node stays (`A-1`, `B-1`, `C-1` on `PA`,
   `PB`, `PC` from 0); a vehicle that ends a mission on a service node with no work is sent to its parking area in
   the round of that conclusion and starts at once. Every node of the aisle and every position of a row is a service
   node.
5. Production (P-01 to P-05): batch (order-1, S1) is assigned to `stand-L1` in the settle pass of 600 (one free line),
   a pallet is created 5 s after its production starts, the next pallet starts at the end of the A base pick-up, and
   after the pick-up of S1's last pallet the line is free and S2 is assigned and started in that instant's settle
   pass.
6. Area assignment (A-10 to A-12): column 11 of the assigned area is open from the assignment; column 10 opens at the
   third drop-off of column 11 (A-31). The expected positions are rows 3, 2, 1 of column 11, then of column 10.
7. Services (K-04, T-06): a pick-up at the line, a rack service at level 0 and a staging service are the base time,
   4 s; an A mission concludes at the end of its base drop-off, a B mission at the end of its drop-off; a C mission's
   truck service is 6.8 s in, 4 s base (the pallet is in the truck at its end), 6.8 s out, after which it concludes.
8. Lanes (A-20, G-34): a vehicle enters a row from its fleet's side and leaves by the side it entered.
9. The truck of order 1 arrives at 1800 (T-01) and enters `dock-D0` at once (T-02, T-03).
10. Ids, as the rule-off fixture writes them: pallets `pallet-1` to `pallet-6` in creation order and missions from
    `mission-1` (the generic ids count from 0, and the comparison maps them); rack slots `rack-W0/<index>` with index
    `((vertical × 2) + side) × 2 + level`; staging positions `area-0.0/<(r − 1) × 11 + c − 1>`; truck positions
    `truck-order-1/<k>`, the first free one.
11. The aisle rule (W77, P4-D18; `PlantView.held_aisles`, `vehicle_aisle`): `aisle:W0` is held for a vehicle while
    another vehicle is in it or another vehicle's confirmed mission has its rack service still to do there (an A
    mission until it is concluded, a B mission until its pallet is picked up). A vehicle is in the aisle by the node
    its motion goes to while it moves, and by its node while it stands: a vehicle that stands idle on `W0:0`, `W0:1`
    or `W0:2` after its drop-off is in the aisle. The asking vehicle never holds an aisle for itself (`held_aisles`
    leaves it out). `AISLE_LEFT` is raised when a vehicle departs from a node of the zone to a node outside it
    (`PlantRules.departed`): from `W0:in` to `A:1`, from `W0:out` to `B:4`, on a mission's travel or on a rest move.
12. The order of service (W78, W86, P4-D18): at each question the missions A and B slot builds one queue. An A request
    is a ready pallet with no exit reservation, key `(ready_at(pallet), 1, ordinal)`; a B request is an assigned order
    and a SKU of its composition with a positive residual, key `(assigned_at, 0, sequence, position)`. The first
    request that can be served is served, one per answer; a request that cannot be served is passed over, and a later
    request is then considered at the same question. The policy keeps no memory.
13. Re-asking (F-24; `MISSIONS_AB_TRIGGERS`, `MISSIONS_C_TRIGGERS`): a request passed over is asked again at the next
    trigger its slot listens to. Those that occur in order 1: `AREA_ASSIGNED`, `PALLET_READY`, `PALLET_STORED`,
    `VEHICLE_IDLE`, `AISLE_LEFT`, `ROW_LEFT`, `COLUMN_OPENED` and a position freed for missions A and B;
    `TRUCK_ADMITTED`, `PALLET_STAGED`, `COLUMN_DONE`, `VEHICLE_IDLE`, `ROW_LEFT` for missions C.
14. Vehicles (P4-D11, P4-D12, W69): the nearest free vehicle by `route_length` from `start_node`, ties within 1e-9 m
    by fleet index. SR-01 has one vehicle per fleet under separate management of A and B, so the ranking chooses
    nothing; every route named below is finite.
15. Storage (`RandomNearestSlot`, P4-D15): the nominal time of a slot from `stand-L1/0` is the distance to its node
    divided by 1 m/s plus the level's height divided by 0.5 m/s: `W0:0` level 0 5.6 s, `W0:1` level 0 6.5 s, `W0:2`
    level 0 7.4 s, `W0:3` level 0 8.5 s, `W0:0` level 1 9.0 s (5.6 + 1.7 / 0.5). Where both sides of a node and level
    are free the policy draws one; the derivation takes the smaller index. The side changes no route, no service and
    no later choice (the count of free slots per node and level is the same either way, and retrieval chooses by
    entry time), and the regression compares rack positions by (rack, vertical, level).
16. Retrieval (`FifoPallet`): the available pallets of the SKU by (entry time, ordinal). The entries of order 1's
    pallets are distinct.

### The demand, checked

The built-in generator with SR-01's laws (D-10, D-11) and the custom composer `fixed` (D-60, `fixed_composer(("S1",
4), ("S2", 2))`): `issue_1` is the first interarrival time, 600; the appointment is 600 + 1200 = 1800; the deviation is
0, so the truck arrives at 1800; the deadline is 1800 + 600 = 2400; the release is 1800 − `k` = 600; the composition is
[(S1, 4), (S2, 2)]. Order 2 is issued at 1200 (appointment 2400) and order 3 at 1800 (appointment 3000). These are the
values of the rule-off fixture (issue and release at 600, truck at 1800) and of §16.1. The constants draw nothing that
a policy changes (D-03).

### The decisions of the named policies

**Area assignment (`AssignAtRelease`).** At 600 order 1 is the only eligible order, its release is 600 and both areas
are free: it gets `area-0.0`, the first of `free_areas()` by (dock, area), of `dock-D0`, sequence 1. Its B requests
open then: `order.assigned_at` = 600.

**Missions A and B (`ByAppointmentNearestVehicle`).** The queue of order 1 holds the B request of S1, key (600, 0, 1,
0), the B request of S2, key (600, 0, 1, 1), and one A request per pallet waiting on the line, keys (605, 1, 1),
(625.3, 1, 2), (648.5, 1, 3), (671.7, 1, 4), (696.7, 1, 5), (721.7, 1, 6). The two B requests come before every A
request at every question; there is no tie of opening times, so W86's tie never decides. The destination of a B
request is `drop_position(order-1)`, the same position for both SKUs. Each question at which something could change,
with its answer:

| Time | Trigger | The queue, in order, and the answer |
|---|---|---|
| 600 | `AREA_ASSIGNED` | B of S1 and B of S2: `B-1` is free and row 3 is not held, but there is no stock (retrieval answers no pallet), both passed over. No A request. None |
| 605 | `PALLET_READY` | B of S1, B of S2: no stock, passed over. A of `pallet-1`: `A-1` on `PA` is the only A vehicle and is free (9.3 m); `storage` gives the slots of `W0:0` level 0 first; no aisle is held for `A-1` (`B-1` stands on `PB` with no mission). A1: `pallet-1` to `rack-W0/0` by `A-1` |
| 625.3 | `PALLET_READY` | B: no stock. A of `pallet-2`: no free A vehicle (A1 in progress). None |
| 631.9 | `PALLET_STORED`, `VEHICLE_IDLE` | B of S1: `B-1` free, destination `area-0.0/32`, row 3 not held, retrieval gives `pallet-1` (in `rack-W0/0` since this instant); its aisle is held for `B-1`, because `A-1` stands idle on `W0:0`: passed over. B of S2: no stock. A of `pallet-2`: `A-1` is free, and `aisle:W0` is not held for it (no other vehicle in it, no other vehicle's mission). A2: `pallet-2` to `rack-W0/2` (the free slot of `W0:0` level 0) by `A-1` |
| 633.449 | `AISLE_LEFT` (`A-1` passes `W0:in` towards `A:1`, 0.6 m from rest) | B of S1: the aisle is held for `B-1` by A2, confirmed and not concluded: passed over. `pallet-2` carries A2's exit reservation and is no request. None |
| 648.5 | `PALLET_READY` | B of S1 passed over (A2). A of `pallet-3`: no free A vehicle. None |
| 655.1 | `PALLET_STORED`, `VEHICLE_IDLE` | B of S1 (stock `pallet-1`, `pallet-2`): `A-1` stands on `W0:0`, passed over. A of `pallet-3`: both slots of `W0:0` level 0 are occupied, the least nominal time is `W0:1` level 0. A3: `pallet-3` to `rack-W0/4` by `A-1` |
| 656.649 | `AISLE_LEFT` | B of S1 passed over (A3). None |
| 671.7 | `PALLET_READY` | As at 648.5. None |
| 679.2 | `PALLET_STORED`, `VEHICLE_IDLE` | B of S1: `A-1` stands on `W0:1`, passed over. A4: `pallet-4` to `rack-W0/6` (the free slot of `W0:1` level 0) by `A-1` |
| 681.7 | `AISLE_LEFT` (1.5 m from rest: 2.5 s) | B of S1 passed over (A4). None |
| 696.7 | `PALLET_READY` | As at 648.5. None |
| 704.2 | `PALLET_STORED`, `VEHICLE_IDLE` | B of S1 (four pallets in stock): `A-1` stands on `W0:1`, passed over. B of S2: no stock. A5: `pallet-5` (S2) to `rack-W0/8` (`W0:2` level 0, 7.4 s, before `W0:3` and level 1) by `A-1` |
| 706.7 | `AISLE_LEFT` | B of S1 passed over (A5). None |
| 721.7 | `PALLET_READY` | As at 648.5. None |
| 730.1 | `PALLET_STORED`, `VEHICLE_IDLE` | B of S1 and B of S2 (`pallet-5` in stock): `A-1` stands on `W0:2`, both passed over. A6: `pallet-6` to `rack-W0/10` by `A-1` |
| 733.5 | `AISLE_LEFT` (2.4 m from rest: 3.4 s) | Both B requests passed over (A6). None |
| 756.9 | `PALLET_STORED`, `VEHICLE_IDLE` | Both B requests passed over: `A-1` stands on `W0:2`. No A request (order 1's production is complete, order 2 is issued at 1200). None; the rest slot sends `A-1` to `PA` |
| 760.3 | `AISLE_LEFT` (`A-1`, on its rest move, passes `W0:in` towards `A:1`: 2.4 m from rest, 3.4 s) | B of S1: `B-1` free on `PB`; destination `area-0.0/32`, row 3 not held; retrieval gives `pallet-1` (entered 631.9, the earliest); no vehicle is in the aisle (the node `A-1`'s motion goes to is `A:1`) and no mission holds it. B1: `pallet-1` to `area-0.0/32` by `B-1` |
| 810.8 | `VEHICLE_IDLE` (B1 concluded) | B of S1 (residual 3): destination `area-0.0/21`, row 2 not held (`B-1` in row 3 is the asking vehicle); `pallet-2` (entered 655.1); aisle not held (`A-1` on `PA` since 770.6). B2 |
| 871.4 | `VEHICLE_IDLE` | B of S1 (residual 2): `area-0.0/10`, `pallet-3` (679.2). B3 |
| 931.8 | `COLUMN_OPENED`, `VEHICLE_IDLE` | B of S1 (residual 1): column 10 is open, `area-0.0/31`, `pallet-4` (704.2). B4 |
| 990.2 | `VEHICLE_IDLE` | The B request of S1 is closed (residual 0). B of S2 (residual 2): `area-0.0/20`, `pallet-5` (730.1). B5 |
| 1044.8 | `VEHICLE_IDLE` | B of S2 (residual 1): `area-0.0/9`, `pallet-6` (756.9). B6 |
| 1101.0 | `VEHICLE_IDLE` | No request of order 1 is open. None; the rest slot sends `B-1` to `PB` |

At every other trigger of the slot in these intervals (a position freed at a pick-up, `B-1`'s own `AISLE_LEFT` and
`ROW_LEFT` during its missions, `A-1`'s arrival on `PA` at 770.6) the answer is None for the reasons of the row before
it: the only vehicle of the fleet is on a mission, or the B request is passed over for the aisle. No draw is spent
beyond one of `policy.storage` per A question with a free vehicle, and `FifoPallet` draws nothing.

**The trigger at which B1 is confirmed.** The B request of S1 is passed over for the aisle from 631.9 on. The aisle is
freed for `B-1` when A6 is concluded (756.9) and `A-1` is out of it. The conclusion raises `VEHICLE_IDLE` and
`PALLET_STORED` at 756.9, when `A-1` still stands on `W0:2`; the release that frees the aisle is `A-1`'s departure
from `W0:in`, and the trigger raised there is `AISLE_LEFT`, at 756.9 + 3.4 = 760.3 (from rest on `W0:2`, 0.9 + 0.9 +
0.6 = 2.4 m to `W0:in`: the first metre in 2 s, the other 1.4 m in 1.4 s; the move goes on to `PA`, so the vehicle does
not brake there). B1 is confirmed and started at 760.3, at that trigger and not later.

**Missions C (`ByAssignmentNearestVehicle`).** At 1800 the truck of order 1 is admitted (`TRUCK_ADMITTED`); it is the
only truck at a dock. `pick_pallets(order-1)` gives column 11 by decreasing row: `pallet-1` (row 3), `pallet-2`,
`pallet-3`; `C-1` on `PC` is the only C vehicle and is free; no row of `area-0.0` is held for it (no other vehicle is
in the area and no other vehicle's mission has a position there). C1 takes `pallet-1` to `truck-order-1/0`. Each next C
mission is confirmed at the conclusion of the previous one at the truck (`VEHICLE_IDLE`: the policy queues nothing),
for the next pallet of the pick column by decreasing row; column 11 is done at C3's pick-up and column 10 is then the
pick column. A C mission holds its row until it concludes, but only for other vehicles, and there is one C vehicle, so
the row rule passes over no pallet of order 1. From 2023.3 a B mission of order 3 has its destination in row 3 of
`area-0.0` (see "Orders 2 and 3"); C6, the last C mission of order 1, was confirmed at 2007.9 and is in row 1.

**Rest (`NearestParking`).** `A-1` is sent to `PA` at 756.9 and arrives at 770.6; `B-1` to `PB` at 1101.0, arriving at
1121.5; `C-1` to `PC` at 2052.3. None of these moves is an event of the table. No vehicle of order 1 is given a mission
while it is on a rest move, so no move is pre-empted (F-14, W69): at 760.3 the vehicle on a rest move is `A-1`, and
the mission goes to `B-1`.

**Traffic (`WaitOnly`) and routing (`ShortestDistanceRouter`).** No claim of order 1 is refused (see "Waits"), so the
traffic policy is never asked. Every route of order 1 is the only shortest one.

### What the order of service changes in order 1

Nothing. W78 puts the B request of order 1 (open since 600) before every A request (open from 605 to 721.7), and the
policy asks it first at every question. At each of the five conclusions of A1 to A5 it cannot be served: `A-1` stands
on a node of `aisle:W0`, which holds the aisle for `B-1` (assumption 11), while for `A-1` itself the aisle is not held,
and the next pallet has been on the line for 6.6, 6.6, 7.5, 7.5 and 8.4 s. The policy serves the first request that
can be served (assumption 12), so `A-1` takes the next A mission, and from that confirmation the A mission holds the
aisle until it is concluded, again with `A-1` in the aisle. At the `AISLE_LEFT` of each of `A-1`'s unloaded travels the
aisle is held by that mission. The first question at which the aisle is not held for `B-1` is the `AISLE_LEFT` of
`A-1`'s rest move, at 760.3, when no A request is open. `pallet-1` waits in the rack from 631.9 to 760.3, 128.4 s: the
interval that W78's reason gives for plan 3b's test policies, which serve A first. With the definitions as written the
order of the queue decides only at a question at which both an A and a B request for the aisle can be served, that is,
when the aisle is empty of other vehicles and other missions for both vehicles; with one A vehicle that ends each
mission inside the one aisle, this does not happen in order 1 while an A request is open.

This is what P4-D18 and Task 56 say ("the first request of that queue that can be served is served"; "a request passed
over for a row or an aisle lets a later request of either kind go to another AB vehicle"; an aisle is held for a
vehicle by other vehicles only). A reading in which a passed-over B request keeps the aisle from a younger A request
(`A-1` not given A2 at 631.9, sent to rest, and B1 confirmed at `A-1`'s `AISLE_LEFT` at 633.449) is not in those texts
and was not derived. If the regression's run confirms B1 before 760.3, the policy as built applies such a reading, and
that is a difference to decide, not a value to change here.

### Routes of order 1's missions

Lengths in metres, times in seconds from rest to rest (`L + 2`). On the A side `L1` to `A:1` is 2.5, `A:1` to `W0:in`
2.5, `W0:in` to `W0:0` 0.6. The aisle from `W0:0` to `W0:out` is 0.9, 0.9, 1.1, 0.9, 0.9, 0.6 (5.3 m; 4.4 m from
`W0:1`, 3.5 m from `W0:2`); `W0:out` to `B:4` is 2.5; backbone steps on B and C are 0.4 (`:0` to `:1`) and 0.8; a row's
access node is 2.5 from its backbone node and 0.8 from the nearest position, and positions are 1.2 apart.

| Travel | Nodes | Length | Time |
|---|---|---|---|
| A1 unloaded | `PA`, `A:park`, `A:base-`, `A:0`, `A:1`, `L1` | 9.3 | 11.3 |
| A loaded to `W0:0` (A1, A2) | `L1`, `A:1`, `W0:in`, `W0:0` | 5.6 | 7.6 |
| A loaded to `W0:1` (A3, A4) | `L1`, `A:1`, `W0:in`, `W0:0`, `W0:1` | 6.5 | 8.5 |
| A loaded to `W0:2` (A5, A6) | `L1`, `A:1`, `W0:in`, `W0:0`, `W0:1`, `W0:2` | 7.4 | 9.4 |
| A unloaded from `W0:0` (A2, A3) | `W0:0`, `W0:in`, `A:1`, `L1` | 5.6 | 7.6 |
| A unloaded from `W0:1` (A4, A5) | `W0:1`, `W0:0`, `W0:in`, `A:1`, `L1` | 6.5 | 8.5 |
| A unloaded from `W0:2` (A6) | `W0:2`, `W0:1`, `W0:0`, `W0:in`, `A:1`, `L1` | 7.4 | 9.4 |
| B1 unloaded | `PB`, `B:park`, `B:base-`, `B:0`, `B:1`, `B:2`, `B:3`, `B:4`, `W0:out`, `W0:5`, `W0:4`, `W0:3`, `W0:2`, `W0:1`, `W0:0` | 14.6 | 16.6 |
| B1 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `SA0.0:3.in`, `SA0.0:3.1` ... `SA0.0:3.11` | 23.9 | 25.9 |
| B2 unloaded | `SA0.0:3.11` ... `SA0.0:3.1`, `SA0.0:3.in`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 23.9 | 25.9 |
| B2 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `B:2`, `SA0.0:2.in`, `SA0.0:2.1` ... `SA0.0:2.11` | 24.7 | 26.7 |
| B3 unloaded | `SA0.0:2.11` ... `SA0.0:2.in`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:1` | 23.8 | 25.8 |
| B3 loaded | `W0:1` ... `W0:out`, `B:4`, `B:3`, `B:2`, `B:1`, `SA0.0:1.in`, `SA0.0:1.1` ... `SA0.0:1.11` | 24.6 | 26.6 |
| B4 unloaded | `SA0.0:1.11` ... `SA0.0:1.in`, `B:1`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:1` | 24.6 | 26.6 |
| B4 loaded | `W0:1` ... `W0:out`, `B:4`, `B:3`, `SA0.0:3.in`, `SA0.0:3.1` ... `SA0.0:3.10` | 21.8 | 23.8 |
| B5 unloaded | `SA0.0:3.10` ... `SA0.0:3.in`, `B:3`, `B:4`, `W0:out` ... `W0:2` | 20.9 | 22.9 |
| B5 loaded | `W0:2` ... `W0:out`, `B:4`, `B:3`, `B:2`, `SA0.0:2.in`, `SA0.0:2.1` ... `SA0.0:2.10` | 21.7 | 23.7 |
| B6 unloaded | `SA0.0:2.10` ... `SA0.0:2.in`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:2` | 21.7 | 23.7 |
| B6 loaded | `W0:2` ... `W0:out`, `B:4`, `B:3`, `B:2`, `B:1`, `SA0.0:1.in`, `SA0.0:1.1` ... `SA0.0:1.10` | 22.5 | 24.5 |
| C1 unloaded | `PC`, `C:park`, `C:base-`, `C:0`, `C:1`, `C:2`, `C:3`, `SA0.0:3.out`, `SA0.0:3.11` | 9.3 | 11.3 |
| C1 loaded | `SA0.0:3.11`, `SA0.0:3.out`, `C:3`, `C:4`, `D0` | 6.6 | 8.6 |
| C2 unloaded and loaded | `D0`, `C:4`, `C:3`, `C:2`, `SA0.0:2.out`, `SA0.0:2.11` and back | 7.4 | 9.4 |
| C3 unloaded and loaded | `D0`, `C:4`, `C:3`, `C:2`, `C:1`, `SA0.0:1.out`, `SA0.0:1.11` and back | 8.2 | 10.2 |
| C4 unloaded and loaded | `D0`, `C:4`, `C:3`, `SA0.0:3.out`, `SA0.0:3.11`, `SA0.0:3.10` and back | 7.8 | 9.8 |
| C5 unloaded and loaded | `D0`, `C:4`, `C:3`, `C:2`, `SA0.0:2.out`, `SA0.0:2.11`, `SA0.0:2.10` and back | 8.6 | 10.6 |
| C6 unloaded and loaded | `D0`, `C:4`, `C:3`, `C:2`, `C:1`, `SA0.0:1.out`, `SA0.0:1.11`, `SA0.0:1.10` and back | 9.4 | 11.4 |
| Each C truck service | inside `truck-order-1`: 6.8 m in, base drop-off, 6.8 m out | 13.6 | 17.6 |
| `A-1` to rest after A6 (not a mission) | `W0:2`, `W0:1`, `W0:0`, `W0:in`, `A:1`, `A:0`, `A:base-`, `A:park`, `PA` | 11.7 | 13.7 |
| `B-1` to rest after B6 (not a mission) | `SA0.0:1.10` ... `SA0.0:1.in`, `B:1`, `B:0`, `B:base-`, `B:park`, `PB` | 18.5 | 20.5 |

The staging positions are those of the rule-off chronology (each pallet goes to the same position), so the C routes
are unchanged. The B routes differ where the pallet's node does: `pallet-3` is on `W0:1` instead of `W0:0`, `pallet-5`
and `pallet-6` on `W0:2` instead of `W0:0` and `W0:1`.

### Derived table

Order, production, area and truck:

| Time | Event |
|---|---|
| 600 | `order-1` issued and released; batch (order-1, S1) of 4 assigned to `stand-L1`, pallet 1 started; `order-1` assigned to `area-0.0` of `dock-D0`, sequence 1 |
| 605, 625.3, 648.5, 671.7, 696.7, 721.7 | the six ends of production: `pallet-1` to `pallet-6` created on `stand-L1` (started at 600, 620.3, 643.5, 666.7, 691.7, 716.7) |
| 691.7 | batch S1 completed at the pick-up of `pallet-4`; batch (order-1, S2) of 2 assigned to `stand-L1`, `pallet-5` started |
| 743.5 | batch S2 completed at the pick-up of `pallet-6` |
| 931.8 | column 10 of `area-0.0` opened (third drop-off of column 11) |
| 1800 | `truck-order-1` arrives and enters `dock-D0` (no yard wait) |
| 1896.1 | column 11 done (pick-up of C3) |
| 2023.3 | last C pick-up (C6): column 10 done, `area-0.0` freed (A-13) |
| 2045.5 | last drop-off into the truck (C6) |
| 2052.3 | `C-1` exits the truck (C6 concluded); the truck departs; `order-1` complete, `loading_end` 2052.3, 347.7 s before its deadline 2400 |

Missions (confirmation and start are the same instant for all eighteen; "at origin" and "at destination" are the
arrivals at the service nodes, where the service starts at once; for C "at destination" is the arrival at `D0` and the
start of the travel in, which ends 6.8 s later):

| Mission | Pallet | Vehicle | From, to | Confirmed, started | At origin | On board | At destination | Placed | Concluded |
|---|---|---|---|---|---|---|---|---|---|
| A1 | `pallet-1` S1 | `A-1` | `stand-L1/0`, `rack-W0/0` (`W0:0`, level 0) | 605 | 616.3 | 620.3 | 627.9 | 631.9 | 631.9 |
| A2 | `pallet-2` S1 | `A-1` | `stand-L1/0`, `rack-W0/2` (`W0:0`, level 0) | 631.9 | 639.5 | 643.5 | 651.1 | 655.1 | 655.1 |
| A3 | `pallet-3` S1 | `A-1` | `stand-L1/0`, `rack-W0/4` (`W0:1`, level 0) | 655.1 | 662.7 | 666.7 | 675.2 | 679.2 | 679.2 |
| A4 | `pallet-4` S1 | `A-1` | `stand-L1/0`, `rack-W0/6` (`W0:1`, level 0) | 679.2 | 687.7 | 691.7 | 700.2 | 704.2 | 704.2 |
| A5 | `pallet-5` S2 | `A-1` | `stand-L1/0`, `rack-W0/8` (`W0:2`, level 0) | 704.2 | 712.7 | 716.7 | 726.1 | 730.1 | 730.1 |
| A6 | `pallet-6` S2 | `A-1` | `stand-L1/0`, `rack-W0/10` (`W0:2`, level 0) | 730.1 | 739.5 | 743.5 | 752.9 | 756.9 | 756.9 |
| B1 | `pallet-1` | `B-1` | `rack-W0/0`, `area-0.0/32` (`SA0.0:3.11`) | 760.3 | 776.9 | 780.9 | 806.8 | 810.8 | 810.8 |
| B2 | `pallet-2` | `B-1` | `rack-W0/2`, `area-0.0/21` (`SA0.0:2.11`) | 810.8 | 836.7 | 840.7 | 867.4 | 871.4 | 871.4 |
| B3 | `pallet-3` | `B-1` | `rack-W0/4`, `area-0.0/10` (`SA0.0:1.11`) | 871.4 | 897.2 | 901.2 | 927.8 | 931.8 | 931.8 |
| B4 | `pallet-4` | `B-1` | `rack-W0/6`, `area-0.0/31` (`SA0.0:3.10`) | 931.8 | 958.4 | 962.4 | 986.2 | 990.2 | 990.2 |
| B5 | `pallet-5` | `B-1` | `rack-W0/8`, `area-0.0/20` (`SA0.0:2.10`) | 990.2 | 1013.1 | 1017.1 | 1040.8 | 1044.8 | 1044.8 |
| B6 | `pallet-6` | `B-1` | `rack-W0/10`, `area-0.0/9` (`SA0.0:1.10`) | 1044.8 | 1068.5 | 1072.5 | 1097.0 | 1101.0 | 1101.0 |
| C1 | `pallet-1` | `C-1` | `area-0.0/32`, `truck-order-1/0` | 1800 | 1811.3 | 1815.3 | 1823.9 | 1834.7 | 1841.5 |
| C2 | `pallet-2` | `C-1` | `area-0.0/21`, `truck-order-1/1` | 1841.5 | 1850.9 | 1854.9 | 1864.3 | 1875.1 | 1881.9 |
| C3 | `pallet-3` | `C-1` | `area-0.0/10`, `truck-order-1/2` | 1881.9 | 1892.1 | 1896.1 | 1906.3 | 1917.1 | 1923.9 |
| C4 | `pallet-4` | `C-1` | `area-0.0/31`, `truck-order-1/3` | 1923.9 | 1933.7 | 1937.7 | 1947.5 | 1958.3 | 1965.1 |
| C5 | `pallet-5` | `C-1` | `area-0.0/20`, `truck-order-1/4` | 1965.1 | 1975.7 | 1979.7 | 1990.3 | 2001.1 | 2007.9 |
| C6 | `pallet-6` | `C-1` | `area-0.0/9`, `truck-order-1/5` | 2007.9 | 2019.3 | 2023.3 | 2034.7 | 2045.5 | 2052.3 |

The A and B missions are the run's first twelve in confirmation order: A1 to A6 are `mission-1` to `mission-6` and B1
to B6 `mission-7` to `mission-12` (counted from 1, as the fixture writes them; no mission of another order is
confirmed before 1205). `A-1` always finds the next pallet on the line (ready 625.3, 648.5, 671.7, 696.7, 721.7 before
the conclusions at 631.9, 655.1, 679.2, 704.2, 730.1), and `B-1` always finds the next pallet in the rack (all six
entered by 756.9).

### Waits

No traffic wait. In the A phase (605 to 756.9) `A-1` is the only vehicle that moves: `B-1` stands on `PB` and `C-1` on
`PC`, and `A-1`'s claims of `aisle:W0` at each pick-up end (620.3, 643.5, 666.7, 691.7, 716.7, 743.5) find the zone
free, `A-1` having released it when it last left `W0:in`. In the B phase (760.3 to 1101.0) `B-1` first claims the zone
at `B:1`, 4.4 m from `PB`, at 765.7, which is 5.4 s after `A-1` left it at 760.3; `A-1` is on its way to `PA` over
nodes `B-1` does not use and stands there from 770.6. In the C phase `C-1` alone uses backbone C, the right side of
`area-0.0` and `D0`. So the three waits of the rule-off chronology (`A-1` on `L1` for the aisle at 643.5, 705.2 and
766.8) do not occur: the aisle rule keeps `B-1` out of the aisle while `A-1` works in it. No stuck wait, no operational
wait (no rack vertical is served by two vehicles, `C-1` is alone at the truck), no lane wait (each row is free when it
is claimed). The truck waits 0 s in the yard and stays 252.3 s at the dock; the six C missions last 42.05 s on average,
as in the rule-off chronology.

Waits of pallets for a vehicle (not traffic): on the line from ready to the start of the A pick-up 11.3, 14.2, 14.2,
16.0, 16.0, 17.8 s; in the rack from entry to the B mission's confirmation 128.4, 155.7, 192.2, 227.6, 260.1, 287.9 s.
The last pallet is staged at 1101.0, 699.0 s before the truck arrives.

### Counts and simultaneous events

Counts: 1 area assignment, 2 batches, 6 pallets (4 S1, 2 S2), 6 A, 6 B and 6 C missions (each confirmed, started and
concluded once), 0 traffic waits, 0 stuck waits, 0 operational waits, 0 lane waits, 1 truck with 6 pallets, 1
departure. 165 events: the rule-off fixture's 171 less its six wait events.

Order within an instant, by the rules (as in Task 39's derivation): the physical update and what its process does
next, then the settle pass's fixed rules, then the round's decisions in slot order, then the starts of ready vehicles.
At each A conclusion from 631.9 to 730.1: pallet placed, mission concluded, the next A mission confirmed and started
(one decision of the missions A and B slot; the B request asked before it is passed over and leaves no event). At
620.3, 643.5, 666.7 and 716.7: the pick-up end, then the production of the next pallet started. At 691.7: A4's pick-up
end, batch S1 completed, batch S2 assigned, `pallet-5` started. At 743.5: A6's pick-up end, batch S2 completed. At
760.3: B1 confirmed and started, alone. At 931.8: B3 placed, column 10 opened, B3 concluded, B4 confirmed and started.
From 1800 on as in the rule-off chronology.

Three groups are ordered only on the assumption that the plant does that work in the holders' `picked_up` and
`dropped_off` hooks rather than at settle, and the fixture lists them under `assumed_order`; the run of the rule-off
chronology came in this order for the same three groups:

| Time | Order assumed from the plant's hook placement |
|---|---|
| 931.8 | `column.opened` (10) between B3's `mission.placed` and `mission.concluded` |
| 1896.1 | `column.done` (11) after C3's `mission.picked_up` |
| 2023.3 | `column.done` (10) and `area.freed` after C6's `mission.picked_up` |

The rule-off fixture's three other groups put an event before a wait's start; there is no wait here. No two events of
independent chains fall on one instant (one vehicle works in each phase, and a pallet is created 5 s after a pick-up
end while `A-1` arrives at its destination 7.6, 8.5 or 9.4 s after it), so `unordered` is empty.

### Orders 2 and 3

They were followed as far as they could touch order 1, and they do not.

- Order 2 is issued, released and assigned `area-0.1` at 1200 (the only free area), 99 s after order 1's last B mission
  ended (1101.0) and 78.5 s after `B-1` reached `PB`. No request of order 2 is in the queue with a request of order 1,
  and no vehicle, aisle or row is shared in time. The rack is empty at 1200 (order 1's last rack pick-up is at
  1072.5), so order 2 repeats order 1's A phase 600 s later (A missions confirmed 1205 to 1330.1, concluded by 1356.9)
  and its B phase starts at `A-1`'s `AISLE_LEFT` at 1360.3; its six B missions go to `area-0.1` and the last ends at
  1702.6, with `B-1` on `PB` at 1726.3. Its truck arrives at 2400.
- From 1800 `C-1` works for order 1 alone on backbone C, the right side of `area-0.0` and `D0`. Order 3 is issued at
  1800 and has no area (both hold an order); its production uses `A-1`, `L1` and the aisle (A missions confirmed at
  1805, 1831.9, 1855.1, 1879.2, 1904.2 and 1930.1, the rack being empty again). At 2023.3 `area-0.0` is freed, order 3
  gets it, and its first B mission is confirmed for `B-1` on `PB` with destination `area-0.0/32` in row 3: the row
  held then is row 1 (`C-1` is in it with C6), and `B-1` reaches `area-0.0` after `C-1` has left it for the last time.
  The C phase of order 1 is therefore the rule-off chronology's.
- The generic ids of C1 to C6 depend on that interleaving and are not part of the derivation; the fixture keeps them
  null. From the instants above, with order 2's twelve missions all confirmed before 1800, they come out as
  `mission-25`, `-28`, `-31`, `-33`, `-35`, `-36` counted from 1 (the nearest confirmations of the two chains are 2.7 s
  apart, C3 at 1881.9 after an A mission at 1879.2): the same numbers the rule-off run has. This is not binding.

### Differences from the rule-off chronology, each with its cause

1. **B1 is confirmed at 760.3, not at 631.9.** Cause: W77. At 631.9 the aisle is held for `B-1` because `A-1` stands
   in it; the rule-off policies have no aisle rule and send `B-1` at once. The request is passed over at every
   question until `A-1`'s `AISLE_LEFT` on its rest move.
2. **No traffic wait, where the rule-off chronology has three (41.9 s of `A-1` on `L1`).** Cause: the aisle rule keeps
   `B-1` out of the aisle during the A phase, so `A-1`'s claims of `aisle:W0` are granted. The six wait events are
   absent and `traffic_waits` is 0.
3. **A2 to A6 are earlier.** A2 is confirmed at 631.9 as before and concludes at 655.1 instead of 670.4 (no wait of
   15.3 s); A3 to A6 are confirmed at 655.1, 679.2, 704.2 and 730.1 instead of 670.4, 693.6, 731.1 and 755.2; A6
   concludes at 756.9 instead of 792.5. Cause: no waits, less the longer legs of point 4.
4. **Rack slots.** A3 goes to `rack-W0/4` (`W0:1`) instead of `rack-W0/0`, A4 to `rack-W0/6` instead of `/4`, A5 to
   `rack-W0/8` (`W0:2`) instead of `/2`, A6 to `rack-W0/10` instead of `/6`. Cause: no pallet leaves the rack during
   the A phase, so the slots of `W0:0` are not freed and the least nominal time moves to `W0:1`, then `W0:2`. A1 and A2
   keep `rack-W0/0` and `/2`.
5. **Production.** `pallet-3` is created at 648.5 as before; `pallet-4`, `-5`, `-6` at 671.7, 696.7, 721.7 instead of
   687.0, 710.2, 748.6; batch S1 completed and S2 assigned at 691.7 instead of 705.2; S2 completed at 743.5 instead of
   766.8. Cause: each follows an A pick-up end (point 3).
6. **The B phase is 760.3 to 1101.0 instead of 631.9 to 979.8**, and lasts 340.7 s instead of 347.9: the pallets are
   the same in the same order and go to the same staging positions, but `pallet-3` is picked up at `W0:1` and
   `pallet-5` and `-6` at `W0:2`, nearer to backbone B (point 4). Column 10 opens at 931.8 instead of 805.2.
7. **Mission ids.** A1 to A6 are `mission-1` to `-6` and B1 to B6 `mission-7` to `-12`; in the rule-off chronology A
   and B confirmations alternate (A1 1, A2 2, B1 3, A3 4, ...). Cause: points 1 and 3.
8. **Order within 631.9.** A1 placed and concluded, A2 confirmed and started; the rule-off chronology also confirms
   and starts B1 there.
9. **Unchanged:** the 21 events up to the creation of `pallet-3` at 648.5 (order, area, batch S1, A1, A2 to its
   pick-up end), and the 61 events from 1800 on (truck, C1 to C6, columns done, area freed, departure, completion at
   2052.3), with the pallets, staging and truck positions of every B destination and every C mission.

### Open points and readings

1. The order of service (see "What the order of service changes in order 1"): derived as written, with the aisle held
   for a vehicle by other vehicles only and a passed-over request not reserving the aisle against a younger one. The
   result is that W78's order removes no part of the retrieval's wait in SR-01's first order. This is a finding about
   the rule, to be decided by whoever owns W78; the chronology is the consequence of the rule as written.
2. "Another vehicle is in the aisle" is read from `PlantView.vehicle_aisle`: a vehicle standing idle on an aisle node
   counts, with no mission and no motion. Every pass-over of the B request at an A conclusion rests on it.
3. `Trigger.POSITION_FREED` and the generic triggers raised at pick-ups were not traced to their emitters; at each of
   them the slot's answer is None for the reasons given in the decisions table, so no instant depends on them.
4. Slot ids are those of the smaller side (assumption 15); a run of `RandomNearestSlot` may name the other side of the
   same node and level at A1, A3 and A5 (two free sides), and then A2, A4 and A6 take the remaining one.
5. The start of a rest move in the round of the conclusion (assumption 4) and the departure instant from `W0:in`
   (assumption 1) fix 760.3, and with it every B event. The same two mechanisms give `A-1`'s rest and `B-1`'s release
   of the zone in the rule-off chronology, which a run agreed with.
6. As in Task 39's open points: the event names are labels (the comparison maps them to the plant's events); truck
   positions assume the first free one; the three `assumed_order` groups depend on the plant's hook placement.
