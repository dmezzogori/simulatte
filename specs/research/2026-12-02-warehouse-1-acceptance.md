# Warehouse release, plan 1: acceptance record

Branch `feature/warehouse`, design `specs/2026-12-02-warehouse-design.md`, plans `plans/2026-12-02-warehouse-1*.md`.
Each task of plan 1 that changes or deletes a test, or runs a gate, adds to this record.

## Result

**Plan 1 is complete at Task 20**, on `2621453c`, whose `src/`, `tests/` and `benchmarks/` are those of W63's
`0418a6a4` (the commits after it are documentation and the prose of the traffic example). The release gates pass
there; the large-fleet run completes valid but is 3.18 times slower than 0.18.0 on the same machine, which is
reported, not changed (Benchmark).

Plan 1 (Tasks 1 to 20) replaces 0.18.0's aggregate model and `FleetCoordinator` with pallets in positions, `Buffer`,
missions, a `Fleet` with its `MissionExecutor`, one `Coordinator` per environment with its decision round, and the stock
dispatch, rest and charging slots. Travels do no energy planning; an unresolved deadlock, an emptied battery, an
illegal decision or a stalled instant fails the run with a typed `RunFailure`. Tests, examples, benchmarks, Studio and
documentation run on the new layer, and the removal grep finds nothing (Task 18). Task 20, item by item:

- Traffic evidence (Evidence, Task 20): 18,000 runs over three ranges of 1,000 worlds, none raised, timed out or
  broke the monitor. On `40a7bcce` the 100000 range exited 1 for finding 1 alone (100381 `reservation` congestion,
  `battery_depleted` after a livelock of rest moves given up in a deadlock). Davide ruled it (W63: the give-ups of rest
  and make-way moves count against the policy's bound), built in `0418a6a4`; on that tree (Task 20c) the three ranges
  exit 0 with no violation, `battery_depleted` only in the undersized worlds 100017, 100041 and 100087, and 100381
  congestion reaches its end. W63 changes 69 runs, all `ReservationController` runs under `StandardTrafficPolicy`.
  Task 13's floors are met over the first 103 worlds from 100000 (11,071 waits, 3,263 resolved deadlocks), no longer
  over the first 100 (10,797 and 3,168: W63 ends the repeated give-ups of moves that were counted as resolved
  deadlocks). Share of `ReservationController` runs that end in `deadlock`, after W63: under `StandardTrafficPolicy`
  993 of 3,000 (33.1 %), 975 of 3,000 (32.5 %) and 704 of 2,199 (32.0 %) per range, 69 of 300 (23.0 %) over seeds
  100000 to 100099 beside stage 1's 64 of 300; under `WaitOnly` (drawn from 9930000 on) 700 of 801 (87.4 %).
- After the investigation of the deadlock share (`specs/research/2026-12-02-warehouse-deadlock-share.md`; D1, D2 and
  the W65 leftovers, then D3 on `806d1c85`): the three ranges exit 0, no violation, every run returned or failed typed,
  `battery_depleted` only in the undersized worlds; `deadlock` 989, 972 and 1,400 runs; the `WaitOnly` worlds also run
  under `StandardTrafficPolicy` (801 runs, all returned, 293 `deadlock`). Task 13's floors are met at `N = 105` (11,189
  waits, 3,269 resolved deadlocks). Paired with 0.18.0 by world and router, runs with an unresolved deadlock: under the
  standard policy in every world 2,244 (24.9 %) on 0.18.0 and 2,954 (32.8 %) on the head, of 9,000; under `WaitOnly`
  231 (28.8 %) and 700 (87.4 %) of 801. The rise is in the worlds as the migration built them, not in the layer (the
  report's accounting). Stage 2's ruling 23 is unchanged (W66 open; superseded by W68 on 2026-12-05).
- **Liveness claim of the new layer** (stage 1 review, point 6): a run returns with every open wait reported, or fails
  with a typed `RunFailure` whose deadlock the monitor confirmed. It holds for every one of the 18,000 runs on
  `0418a6a4`: 14,610 returned at their end with every open wait reported, 3,372 failed with `RunFailure(deadlock)` whose
  deadlock the monitor found by its own reduction at the failure instant, and 18 failed with `battery_depleted`, all in
  the undersized worlds. Before W63 it failed for one run (100381 congestion, finding 1).
- §17 items, Appendix A, lone-vehicle parity, digests across observers and `PYTHONHASHSEED`, the PyPy lane and
  `benchmarks/intralogistics.py` every mode against `none`: recorded, passing, and run again after W63 on `2621453c`
  (1,414, 36 and 27 passed; PyPy 3.12.15 7,072 passed, 24 skipped; the intralogistics workload gives the same run,
  report only).
- Gates of Task 20 (Gates, Task 20), on `2621453c`: whole suite with coverage 7,205 passed, 1 skipped, 99.34 %; ruff
  check and format, ty and the zensical build clean; `pnpm typecheck`, `pnpm test`, the browser specs on macOS (96) and
  the seven map shots against their Linux baselines in the Playwright container (14 passed); the overhead gate of the
  CI `bench` job passes (released 0.12.0 -24.7 % and -22.9 %, limit +5.0 %; stripped +8.1 % and +8.7 %, limit
  +12.5 %), within 2.6 points of Task 2's and the stage 2 result's figures against released 0.12.0 and within 1.6
  against the stripped copy.
- Large-fleet benchmark (Benchmark): the 8-hour target run completes with exit 0 and no failure, every request served,
  no unresolved deadlock, 68 deadlocks and at most 21 open waits (the record: 154 and 22), peak memory 170 MB; wall
  time 968.8 s on bigboss against 304.9 s for 0.18.0 run there with the same command (the record's run, fingerprint
  `cf6f8d6e...`), so above the design's target of 600 s on the workstation. The profile puts 92.7 % of the first hour
  in the standard idle search (80 % for `StayInPlace`'s moves off service nodes, which examine 9.7 times the
  candidates of 0.18.0's hour); the stock dispatch slots' route queries are 0.4 %. No change in this plan.
- Amendments: the traffic, layout-only and Studio map designs each end with a "Warehouse amendment (2026-12-03)"
  section. The traffic amendment states W63 where it held a placeholder for finding 1.
- Changed expectations: checked against the reports and reviews of Tasks 5 to 18; the five entries the reviews found
  missing (two of Task 13's traffic scenarios, the interrupted idle moves, the starts of `test_stop_requests.py` and
  `test_motion.py` at the test's own timeout) and the export names of Tasks 6 and 7 were added, and two inexact rows
  (the congested replay's instants, the end of the recharge run in `test_vehicle_states.py`) were corrected, each
  against the diff of the commit that made the change.
- Design questions: 67 in the last section; 22 confirmed or ruled by Davide, 45 awaiting his confirmation, none
  flagged and none open (updated 2026-12-04); on 2026-12-05 he confirmed the 45 as a whole (blanket confirmation), so
  none awaits him.

The lines below were written task by task.

Task 5 (energy and failure rules): travels do no energy planning, an empty battery or an unresolved deadlock fails the
run with a typed `RunFailure`; the whole suite passes with coverage 99.22 %, and the safety gate exits 0 with 236
failed runs of 600, counted by kind (Gates).

Task 7 (eight vehicle states and the travel host), the gate of part A: the whole suite passes with coverage 99.22 %,
lint and types are clean, and the overhead gate passes on both workloads against both baselines (Gates).

Fixes after the review of stage 1: a vehicle at rest with an empty battery fails the run, every run failure is
reported whatever raised it and no settle pass follows it, and the random-world monitor closes the failure instant; the
whole suite passes with coverage 99.23 %, and the safety gate gives the counts of Task 7 with no violation (Gates).

Task 13 (travel, routing and traffic tests on the new layer): the random worlds run on fleets, buffers and transport
requests with a battery mapping under which no vehicle runs out outside three undersized worlds; the safety gate over
200 worlds exits 0 with no defect failure, and over the base's 100 worlds sees 10,970 traffic waits and 3,331 resolved
deadlocks under `ReservationController` (floors 9,939 and 3,263, `N = 100`); the 36 hole runs reach their end; three
livelocks and dead ends the worlds found are fixed in `src/` (Gates, Changed expectations).

Task 14 (coordinator and fleet tests on missions and requests): `test_coordinator.py` is rewritten for the
`Coordinator` and `test_fleet.py` created, with every kept 0.18.0 scenario at its times; `test_fleet_events.py`,
`test_entities.py`, `test_activation.py`, `test_integration.py` and `test_logging.py` run on the new layer; one defect
of the view is fixed in `src/`; 38 old tests stay in `test_legacy_coordinator.py` until Task 18 for the coverage
floor; the whole suite passes with coverage 99.06 % (Gates, Changed expectations). After fix round 1 (the view's route
check moved to the energy estimate, the record's missing row and corrections), on top of Task 13's later fixes: 99.04 %.

Task 15 (vehicle, station, policy and layout tests on the new fleet layer): the tests of the vehicle, the stations, the
bindings and the layout run on buffers, fleets and transport requests, with every kept scenario at its times; the
0.18.0 choices of the dispatch and rest strategies are restated on the stock slots; the stock slots refuse a route of
negative or NaN cost as 0.18.0's ranking did; the five minor findings deferred by the stage 2 result each have a test
(two with a fix in `src/`); ten hash literals are re-pinned, each for the kind and
its single node or for the entities of the new layer; no legacy module was needed, and the whole suite passes with
coverage 99.01 % (Evidence).

Task 18 (removal of the aggregate model): `Warehouse`, `TransferOrder`, `FleetCoordinator`, the 0.18.0 strategies and
policies, `OrderEMACollector`, their events and state fields are gone with the legacy test modules; the removal grep
finds nothing; a 0.18.0 bundle or trace with a warehouse is refused naming the kind (Studio still opens it); the whole suite passes with coverage 99.34 %
(99.3378 %) and the overhead gate passes (Gates).

## Changed expectations

Every test whose expected value changes, and every test deleted, with the old expectation, the new one and the cause
(a decision of the design's §4 table or a design section). W30 is the standard: tests of travel, motion and routing
keep every expected time; mission-level tests keep their times and may change the order of events within one instant.

Checked at Task 20 against the reports and the reviews of Tasks 5 to 18: the entries the reviews found missing or
inexact were added or corrected then, each checked against the diff of the commit that made the change (old test
against new) and, where it gives a time or a count, against a run of both.

### Task 5: energy and failure rules (W8, W17, §5.7)

#### Step 1 list (written before any test was changed)

The tests that exercise the removed behaviour, found with the grep of the plan and by a run of the whole suite on the
source of Task 5 (the run imported the test modules through a throwaway shim outside the repository that defined the
removed names, so that each test ran to its own failure). Reasons:

- **E-horizon**: the energy horizon, the energy check at rest, the stop at a node where the level is critical or
  below the next arc's estimate, and `RETRY_FROM_CURRENT_POSITION` (removed, W17, §5.7).
- **E-divert**: a charging diversion during a travel, and the coordinator's decision of where to rest after a charge
  on the way (removed, W17).
- **E-strand**: stranding: `AGVState.STRANDED`, `agv.stranded`, `BATTERY_STRANDED`, the order reason
  `battery_stranded` (removed, W8, §5.7, §5.8).
- **E-clamp**: a drain clamped at 0, `Battery.deplete` and `Battery.drain` (replaced by `Battery.consume`, which fails
  the run beyond the tolerance, §5.7, E-03).
- **T-strand**: stranded blockers in traffic: `Disposition.STRANDED`, the review at once of the waits a stranded AGV
  blocks, the reroute at once around it, the congestion router's exclusion of legs it holds (removed with the state,
  §5.8).
- **T-unresolved**: a run that goes on after an unresolved deadlock: remembered sets, the waits that opened into one,
  the sets forgotten at a withdrawal or a staged reaction (an unresolved deadlock fails the run, W8, §5.7).
- **Small battery**: a test whose subject is not energy and that only happens to use a battery too small for its
  missions without mid-travel charging: it gets a larger battery.
- **Standing blocker**: a test that uses `STRANDED` only to make a blocker stand still: the blocker stands in another
  way.
- **World failure**: a test of a random world (or of the scripts that run them) whose run now ends with a
  `RunFailure`, or whose output now counts failures by kind.

| Test | Reason |
|---|---|
| `test_agv.py::TestAGVState::test_all_states_exist` | E-strand |
| `test_agv.py::TestIdlePower::test_idle_power_accrues_in_every_state_but_charging` | E-strand |
| `test_agv.py::TestIdlePower::test_the_level_never_goes_below_zero_and_an_empty_battery_emits_nothing` | E-clamp |
| `test_agv.py::TestIdlePower::test_without_idle_power_nothing_is_computed_or_emitted` | E-clamp (spies on `drain`) |
| `test_battery.py::TestBattery::test_deplete_default_fn` | E-clamp |
| `test_battery.py::TestBattery::test_deplete_custom_fn` | E-clamp |
| `test_battery.py::TestBattery::test_deplete_clamps_at_zero` | E-clamp |
| `test_battery.py::TestDrain::test_drain_lowers_the_level` | E-clamp |
| `test_battery.py::TestDrain::test_drain_floors_the_level_at_zero` | E-clamp |
| `test_battery.py::TestDrain::test_drain_of_nothing_leaves_the_level` | E-clamp |
| `test_battery.py::TestDrain::test_drain_rejects_a_negative_or_nan_amount` | E-clamp |
| `test_capacities_and_counters.py::test_a_deadlock_of_two_vehicles_of_one_fleet_counts_once[unresolved]` | T-unresolved |
| `test_capacities_and_counters.py::test_a_deadlock_of_vehicles_of_two_fleets_counts_once_in_each[unresolved]` | T-unresolved |
| `test_capacities_and_counters.py::test_three_vehicles_of_two_fleets_in_a_deadlock_count_once_in_each` | T-unresolved |
| `test_capacities_and_counters.py::test_a_vehicle_without_a_fleet_counts_nowhere` | T-unresolved |
| `test_capacities_and_counters.py::test_the_counters_are_kept_without_subscribers` | World failure |
| `test_capacities_and_counters.py::test_a_random_world_writes_no_constant_in_a_delta_and_counts_every_traffic_event` | World failure |
| `test_coordinator.py::TestBattery::test_pre_arc_divert_to_charger` | E-divert |
| `test_coordinator.py::TestBattery::test_pre_arc_insufficient_energy_stranded` | E-strand |
| `test_coordinator.py::TestChargeTravelFailure::test_charge_travel_fails` | E-strand |
| `test_coordinator.py::TestChargingDiversionDuringEmptyTravel::test_charging_diversion_during_empty_travel` | E-divert |
| `test_coordinator.py::TestCriticalBatteryAtTheGoal::test_a_charging_diversion_arriving_critical_charges_and_completes` | E-divert |
| `test_coordinator.py::TestCriticalBatteryAtTheGoal::test_critical_at_the_origin_bay_picks_first_and_charges_on_the_way` | E-horizon |
| `test_coordinator.py::TestCriticalBatteryDuringLoadedTravel::test_critical_battery_during_loaded_travel_charges_and_retries` | E-horizon |
| `test_coordinator.py::TestCriticalBatteryInterruption::test_critical_battery_on_the_way_to_the_origin_charges_first` | E-horizon |
| `test_coordinator.py::TestCriticalBatteryInterruption::test_critical_battery_triggers_charge_during_travel` | E-horizon |
| `test_coordinator.py::TestRepositioningStranded::test_stranded_during_repositioning_stays_stranded` | E-strand |
| `test_coordinator.py::TestResumeDeliveryChargingRetry::test_resume_delivery_charges_during_retry` | E-horizon |
| `test_coordinator.py::TestResumeDeliveryChargingRetry::test_resume_delivery_charges_during_retry_for_a_kinematic_vehicle` | E-horizon |
| `test_coordinator.py::TestStrandedAfterCharging::test_stranded_after_charging_capacity_too_low` | E-strand |
| `test_coordinator.py::TestTravelCorrectness::test_mid_travel_charging_diversion_completes_from_charger` | E-divert |
| `test_deadlock.py::TestReviews::test_stranded_and_stalled_blockers_make_a_stuck_wait` | T-strand |
| `test_deadlock.py::TestReviews::test_a_wait_behind_a_member_of_an_unresolved_deadlock_is_reported_stuck_once` | T-unresolved |
| `test_deadlock.py::TestReviews::test_a_former_member_of_a_dissolved_deadlock_behind_a_reported_wait_is_reported` | T-unresolved |
| `test_deadlock.py::TestWaitsWithNoReviewLeft::test_behind_a_reported_wait_when_its_blocker_strands` | T-strand |
| `test_deadlock.py::TestWaitsWithNoReviewLeft::test_behind_a_member_of_an_unresolved_deadlock_through_its_gate` | T-unresolved |
| `test_deadlock.py::TestWaitsWithNoReviewLeft::test_when_detection_waives_a_gate` | Standing blocker |
| `test_deadlock.py::TestWaitsWithNoReviewLeft::test_when_a_gating_claim_is_withdrawn` | Standing blocker |
| `test_deadlock.py::TestWaitsWithNoReviewLeft::test_when_a_gating_claim_ends_with_a_staged_reaction` | Standing blocker |
| `test_deadlock.py::TestWaitsWithNoReviewLeft::test_a_former_member_asleep_when_its_set_is_forgotten` | T-unresolved |
| `test_deadlock.py::TestWaitsWithNoReviewLeft::test_behind_a_member_that_keeps_its_review_timer` | T-unresolved |
| `test_deadlock.py::TestDetection::test_two_agvs_swapping_are_deadlocked_when_the_second_stops` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_three_agv_cycle` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_waiter_behind_a_cycle_belongs_to_it` | T-unresolved |
| `test_deadlock.py::TestDetection::test_agvs_that_are_not_stopped_are_ignored` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_set_that_broke_and_formed_again_is_reported_again` | T-unresolved |
| `test_deadlock.py::TestDetection::test_an_unresolved_deadlock_is_reported_once_per_set` | T-unresolved |
| `test_deadlock.py::TestDetection::test_what_is_left_of_a_set_when_a_members_wait_is_withdrawn_is_examined_again` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_members_withdrawal_that_leaves_no_deadlock_asks_the_policy_nothing` | T-unresolved |
| `test_deadlock.py::TestDetection::test_the_withdrawal_of_a_waiter_outside_every_unresolved_set_does_not_detect` | T-unresolved |
| `test_deadlock.py::TestDetection::test_what_is_left_of_a_set_when_a_review_stages_a_members_reaction_is_examined_again` | T-unresolved |
| `test_deadlock.py::TestDetection::test_the_withdrawal_scans_before_it_detects_again` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_staged_reaction_of_a_waiter_outside_every_unresolved_set_does_not_detect` | T-unresolved |
| `test_deadlock.py::TestDetection::test_former_members_left_outside_a_deadlock_get_on_blocked_and_a_review_in_the_order_their_waits_opened` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_former_member_left_by_a_resolution_at_a_later_stop_gets_on_blocked_before_the_stopping_wait` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_former_member_with_a_review_or_still_in_a_remembered_set_gets_no_new_one` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_former_member_reviewed_since_its_wait_opened_gets_no_new_on_blocked_call` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_former_member_whose_on_blocked_call_stages_a_reaction_gets_no_review` | T-unresolved |
| `test_deadlock.py::TestDetection::test_a_former_member_whose_blocker_comes_to_rest_elsewhere_is_reported_stuck` | T-unresolved, T-strand |
| `test_deadlock.py::TestResolution::test_victims_are_tried_in_the_standard_order` | T-unresolved |
| `test_deadlock.py::TestResolution::test_a_victim_that_does_not_break_the_set_is_followed_by_another_round` | T-unresolved |
| `test_deadlock.py::TestResolution::test_a_second_round_can_resolve_what_is_left` | T-unresolved (reads `_unresolved`) |
| `test_deadlock.py::TestResolution::test_an_unresolved_deadlock_stands_and_schedules_nothing` | T-unresolved |
| `test_deadlock.py::TestResolution::test_without_observers_the_outcomes_are_the_same` | T-unresolved |
| `test_deadlock.py::TestStandardTrafficPolicy::test_a_stranded_blocker_is_avoided_at_once` | T-strand |
| `test_deadlock.py::TestStandardTrafficPolicy::test_reroutes_are_offered_only_below_the_resolution_bound` | T-strand |
| `test_fleet_events.py::test_agv_unassigned_on_cleanup` | E-strand |
| `test_fleet_events.py::test_every_order_status_assignment_emits` | E-strand |
| `test_fleet_events.py::test_status_sites_cover_every_reason` | E-strand |
| `test_fleet_events.py::test_replay_equals_live_at_every_event_fleet` | Small battery |
| `test_idle_power.py::test_without_idle_power_nothing_is_emitted_and_no_level_is_computed` | E-clamp (spies on `drain`) |
| `test_idle_power.py::test_with_idle_power_the_levels_at_node_events_are_the_expected_ones` | E-horizon |
| `test_idle_power.py::test_a_battery_that_idle_power_empties_during_a_run_floors_at_zero_and_is_met_at_the_next_check` | E-clamp, E-horizon |
| `test_idle_power.py::test_a_critical_level_at_a_node_passed_at_speed_is_a_stop_request_whatever_the_plan_expected` | E-horizon |
| `test_idle_power.py::test_with_idle_power_the_two_controllers_stop_at_the_same_node` | E-horizon |
| `test_idle_power.py::test_without_idle_power_the_critical_check_at_a_node_passed_at_speed_changes_nothing` | E-horizon |
| `test_idle_power.py::test_the_affordable_end_does_not_include_the_idle_power_of_the_run_ahead` | E-horizon |
| `test_idle_traffic.py`: the 18 tests of a charge on the way and the decision after it (`test_a_trip_to_park_that_charges_on_the_way_*`, `test_a_trip_to_park_interrupted_during_its_charge_*`, `test_a_trip_to_park_that_turns_to_a_charger_on_the_parking_node_keeps_its_slot`, `test_a_parked_agv_that_leaves_to_charge_gives_the_slot_back_as_it_departs`, `test_an_agv_that_charged_on_its_way_to_park_*`, `test_a_clearance_that_charged_on_the_way_*`, `test_a_make_way_move_that_charged_*` (two), `test_a_make_way_move_to_a_node_out_of_reach_is_followed_by_one_decision`, `test_after_a_charge_on_the_way_*` (four), `test_after_two_moves_that_charge_on_their_way_*`, `test_a_charge_by_the_low_battery_callback_on_the_way_*`, `test_a_charge_during_an_order_resumes_the_order_*`, `test_a_retry_without_a_charge_is_not_followed_by_the_decision`) | E-divert |
| `test_idle_traffic.py`: `test_a_stranded_make_way_stays_stranded`, `test_a_make_way_move_that_must_retry_ends_idle`, `test_a_clearing_move_that_is_stranded_ends_the_mission_stranded`, `test_an_agv_stranded_on_its_way_to_the_charger_after_a_mission_is_not_cleared`, `test_a_trip_to_park_that_strands_gives_the_slot_back_as_it_strands`, `test_a_trip_after_a_charge_on_the_way_that_strands_leaves_the_agv_stranded`, `test_a_stranding_after_a_charge_on_the_way_is_not_followed_by_the_decision` | E-strand, E-horizon |
| `test_idle_traffic.py`: `test_a_wait_behind_a_blocker_that_strands_is_reviewed_at_once`, `test_a_stranding_before_the_first_review_takes_its_timer` | T-strand |
| `test_idle_traffic.py`: `test_a_step_aside_through_the_goal_keeps_the_parking_slot_of_the_goal`, `test_an_idle_agv_is_not_shuttled_between_two_waits`, `test_an_idle_agv_is_not_shuttled_between_two_zones`, `test_an_agv_does_not_make_way_back_within_a_chain_of_moves_until_its_next_mission`, `test_a_node_named_by_a_pending_claim_is_taken_when_a_slot_remains_for_each`, `test_the_step_aside_search_and_its_move_ask_the_router_alike`, `test_the_end_of_a_make_way_move_that_blocks_another_wait_makes_way_at_once`, `test_idle_does_not_review_or_schedule_and_reports_a_stuck_wait_once` | Standing blocker |
| `test_integration.py::TestBatteryManagement::test_mid_mission_charge` | E-horizon |
| `test_large_fleet_benchmark.py::test_the_printed_summary_equals_the_counts_of_an_independent_observer` | E-strand, T-unresolved (printed columns) |
| `test_layout_safety.py::test_clean_runs_exit_zero_and_are_counted` | World failure |
| `test_random_worlds.py`: `test_waits_left_after_a_member_of_an_unresolved_deadlock_was_withdrawn_are_resolved_or_reported`, `test_a_member_left_outside_a_deadlock_when_its_set_is_forgotten_gets_its_review` | T-unresolved |
| `test_random_worlds.py`: `test_a_trip_to_park_that_turns_to_charge_gives_its_parking_slot_back_as_it_turns`, `test_a_slot_kept_while_its_agv_travels_to_a_charger_elsewhere_is_a_violation_as_the_travel_starts` | E-divert |
| `test_random_worlds.py`: `test_a_controller_that_reports_waits_stuck_too_eagerly_does_not_clear_the_hole_runs`, `test_a_wrong_or_missing_traffic_report_is_a_violation` | T-strand, World failure |
| `test_random_worlds.py`: `test_a_run_of_the_safety_check_returns_with_no_violation`, `test_a_world_reproduces_the_run_both_modes_agreed_on`, `test_a_run_where_a_vehicle_reverses_on_a_segment_admits_no_vehicle_against_its_body`, `test_a_run_with_a_gate_waiver_ends_with_every_open_wait_reported`, `test_a_run_with_a_wait_behind_a_reported_wait_ends_with_every_open_wait_reported`, `test_a_both_directions_state_that_is_wrong_is_a_violation`, `test_a_slot_given_back_while_its_agv_rests_parked_is_a_violation`, `test_a_trip_to_park_without_a_slot_after_a_slot_given_back_in_the_same_instant_is_a_violation`, `test_an_open_wait_with_no_report_is_a_violation` | World failure |
| `test_reservation.py::TestBothDirections::test_a_waiting_holder_in_the_state_closes_a_deadlock` | T-unresolved |
| `test_reservation.py::TestBothDirections::test_a_wait_blocked_only_by_a_holder_at_rest_in_the_state_is_reported_stuck[STRANDED]` | T-strand |
| `test_resource_events.py::test_replay_equals_live_full_registry_fleet_example` | Small battery |
| `test_routing.py::TestCongestionAwareRouter::test_a_leg_held_to_capacity_by_stranded_agvs_is_excluded` | T-strand |
| `test_routing.py::TestCongestionAwareRouter::test_a_stranded_leg_is_excluded_by_the_turning_search_too` | T-strand |
| `test_routing.py::TestCongestionAwareRouter::test_a_node_filled_by_a_stranded_agv_is_avoided_and_may_be_the_only_way` | T-strand |
| `test_stop_requests.py`: the 22 tests of the energy horizon, the energy check at rest, battery stop requests and diversions (`test_a_level_critical_on_arrival_*`, `test_a_battery_stop_and_an_interrupt_*`, `test_energy_for_two_and_a_half_arcs_*` (two), `test_the_energy_horizon_*` (two), `test_the_energy_check_*` (two), `test_a_vehicle_that_cannot_move_estimates_its_energy_at_speed_zero`, `test_the_charger_is_reachable_by_the_same_estimate_*`, `test_a_diversion_whose_first_arc_*`, `test_a_charger_on_the_node_where_the_estimate_turns_critical_*`, `test_a_lone_agv_*falling_depletion` / `*falls_with_speed` (two), `test_an_interrupt_after_an_energy_stop_request_*`, `test_an_affordable_end_that_comes_nearer_*`, `test_a_nested_diversion_*`, `test_the_charger_estimate_is_made_on_the_routers_route`, `test_after_a_deficit_that_does_not_grow_*`, `test_float_ties_in_the_energy_horizon_*`, `test_a_stranding_after_a_*` (two)) | E-horizon, E-divert, E-strand |
| `test_traffic.py::TestFreeFlowController::test_view_disposition[STRANDED]` | E-strand |
| `test_traffic_scenarios.py::test_a_swap_past_a_resting_agv_on_a_roomy_root_is_a_reported_deadlock` | T-unresolved |
| `test_traffic_scenarios.py::test_the_default_builder_completes_twenty_transfer_orders_with_no_deadlock_and_no_stuck_wait` | Small battery |
| `test_traffic_termination.py`: `test_a_charging_diversion_before_pickup_is_part_of_the_order_mission`, `test_a_charging_diversion_after_a_critical_arrival_gives_up_too`, `test_an_agv_with_cargo_does_not_give_up_a_charging_diversion`, `test_a_charging_diversion_with_cargo_after_a_critical_arrival_is_a_controller_error` | E-divert |
| `test_traffic_termination.py`: `test_two_agvs_swapping_on_a_line_leave_one_unresolved_deadlock_and_the_run_returns`, `test_a_serviceable_pending_order_does_not_keep_the_run_alive` | T-unresolved |
| `test_traffic_termination.py::test_a_travel_between_standing_blockers_is_rerouted_at_most_max_resolutions_times` | Standing blocker |
| `test_travel.py::test_an_interrupt_during_a_multi_leg_claim_drops_the_legs_ahead` | Small battery |
| `test_travel_motion.py::test_the_plan_ends_where_the_estimated_battery_turns_critical` | E-horizon |
| `test_travel_motion.py::test_the_plan_ends_at_the_last_affordable_node` | E-horizon |
| `test_turning.py::test_the_energy_check_comes_before_the_turn_wait_and_strands_at_once` | E-horizon, E-strand |
| `test_turning.py::test_a_charging_diversion_does_not_serve_the_turn_towards_the_abandoned_arc` | E-divert |
| `test_wait_route_state.py`: `test_a_retry_from_the_current_position_clears_the_route_at_the_next_state_change`, `test_a_stranding_clears_the_route_at_the_turn`, `test_the_turn_to_a_charger_clears_the_route_of_a_trip_that_is_not_resumed`, `test_a_diversion_to_a_charger_elsewhere_has_its_own_route`, `test_a_charge_that_a_callback_replaces_keeps_the_route_until_the_next_state_change` | E-horizon, E-divert, E-strand |

Added to the list when its file was read, before it was changed: `test_stop_requests.py::test_an_energy_request_after_an_interrupt_never_moves_the_stop_farther`
(E-horizon: it still passed, because no energy request exists any more).

Grep matches that are not on the list: `unresolved` of the layout status (`test_provenance.py`, `layout/test_trace.py`,
`layout/test_handles_only.py`), "stranded" in a docstring of `test_lumscor.py` and `test_travel.py`, the action name
`unresolved` read by `test_collectors.py` (scripted events) and `test_examples.py` (a count of 0), and the assertions
of no unresolved deadlock in `test_traffic_scenarios.py`; they pass unchanged.

#### Changes

Every test on the list was deleted or changed as below; every test not on the list passes with its expectation
unchanged. A "small battery" test keeps its expectations with a larger battery; a "standing blocker" test keeps them
with a blocker that stands in another way. Where a random world now ends with a `RunFailure`, the monitor checks it up
to the failure (`RunRecord.failure`); worlds given "ample batteries" are built with `random_worlds.ample`, which sets
every fleet's battery to 1e9. Fresh seeds come from 9930000 on (the ranges searched are named where they are used).

| Test | Old | New | Cause |
|---|---|---|---|
| `test_battery.py::TestBattery::test_deplete_default_fn` | `deplete` lowers the level | deleted: `deplete` is gone; the depletion function is covered by `test_estimate_energy_default_depletion` | §5.7 (`Battery.consume`) |
| `test_battery.py::TestBattery::test_deplete_custom_fn` | `deplete` with a custom function | deleted: covered by `test_estimate_energy_custom_depletion` | §5.7 |
| `test_battery.py::TestBattery::test_deplete_clamps_at_zero` | a drain beyond the level leaves 0 | replaced by `TestConsume::test_consume_below_zero_raises_and_leaves_the_level` and `test_consume_beyond_the_tolerance_raises`: `Depleted`, level unchanged | §5.7, E-03 |
| `test_battery.py::TestDrain::test_drain_lowers_the_level` | `drain(12.5)` gives 87.5 | `TestConsume::test_consume_lowers_the_level`, `consume(12.5)` gives 87.5 | §5.7 |
| `test_battery.py::TestDrain::test_drain_floors_the_level_at_zero` | `drain(25)` from 10 gives 0 | `test_consume_below_zero_raises_and_leaves_the_level`: `Depleted(10, 25)`, level 10; `test_consume_to_zero_or_below_by_the_tolerance_leaves_zero` for the legal cases | §5.7, E-03 |
| `test_battery.py::TestDrain::test_drain_of_nothing_leaves_the_level` | `drain(0)` | `consume(0)`, same expectation | §5.7 |
| `test_battery.py::TestDrain::test_drain_rejects_a_negative_or_nan_amount` | `ValueError` naming `drain` | `ValueError` naming `consume` | §5.7 |
| `test_agv.py::TestAGVState::test_all_states_exist` | seven states with `STRANDED` | six states | W8, §5.8 |
| `test_agv.py::TestIdlePower::test_idle_power_accrues_in_every_state_but_charging` | iterates `STRANDED` too | without `STRANDED` | §5.8 |
| `test_agv.py::TestIdlePower::test_the_level_never_goes_below_zero_and_an_empty_battery_emits_nothing` | an accrual of 140 from 100 leaves 0 and emits 0 once | renamed `test_an_accrual_that_would_overdraw_fails_the_run_and_changes_nothing`: an accrual to exactly 0 is legal and emitted; the next one raises `RunFailure(battery_depleted)` with the level and the accounting unchanged and nothing emitted | §5.7, E-03 |
| `test_agv.py::TestIdlePower::test_without_idle_power_nothing_is_computed_or_emitted` | `Battery.drain` is never called | `Battery.consume` is never called | §5.7 |
| `test_coordinator.py::TestBattery::test_pre_arc_insufficient_energy_stranded` | the AGV strands (`STRANDED`), the order `FAILED` | renamed `test_pre_arc_insufficient_energy_fails_the_run`: `RunFailure(battery_depleted)`, the AGV `TRAVELING_LOADED` with its level of 1, the order `IN_TRANSIT` | W8, §5.7 |
| `test_coordinator.py::TestBattery::test_pre_arc_divert_to_charger` | the travel diverts to a charger before an arc it cannot cover | deleted | W17 |
| `test_coordinator.py::TestTravelCorrectness::test_mid_travel_charging_diversion_completes_from_charger` | a diversion mid-travel, then the mission completes | deleted | W17 |
| `test_coordinator.py::TestCriticalBatteryInterruption` (both tests) | a critical level at a node interrupts the travel and the mission charges | deleted | W17 |
| `test_coordinator.py::TestCriticalBatteryAtTheGoal::test_critical_at_the_origin_bay_picks_first_and_charges_on_the_way` | the energy check at rest diverts the loaded travel | deleted | W17 |
| `test_coordinator.py::TestCriticalBatteryAtTheGoal::test_a_charging_diversion_arriving_critical_charges_and_completes` | a diversion that arrives critical charges | deleted | W17 |
| `test_coordinator.py::TestResumeDeliveryChargingRetry` (both tests) | a resumed delivery charges in its retry loop | deleted | W17 |
| `test_coordinator.py::TestStrandedAfterCharging::test_stranded_after_charging_capacity_too_low` | strands after a charge that cannot cover the arc | deleted | W8, W17 |
| `test_coordinator.py::TestChargeTravelFailure::test_charge_travel_fails` | the order completes; the travel to the charger strands | the order completes; the travel to the charger fails the run with `battery_depleted` on `B->CS` | W8, §5.7 |
| `test_coordinator.py::TestCriticalBatteryDuringLoadedTravel` | a critical level during a loaded travel charges and retries | deleted | W17 |
| `test_coordinator.py::TestChargingDiversionDuringEmptyTravel` | a diversion during an empty travel retries | deleted | W17 |
| `test_coordinator.py::TestRepositioningStranded::test_stranded_during_repositioning_stays_stranded` | the AGV strands on B and stays `STRANDED` | renamed `TestRepositioningBeyondTheBattery::test_a_repositioning_beyond_the_battery_fails_the_run`: the order completes, then `RunFailure(battery_depleted)` on `B->PARK`, the AGV on B, `TRAVELING_EMPTY` | W8, §5.7 |
| `test_idle_power.py::test_without_idle_power_nothing_is_emitted_and_no_level_is_computed` | `Battery.drain` is never called | every `AGV._consume` has the cause `arc` (three arcs): no idle power is drained | §5.7 |
| `test_idle_power.py::test_with_idle_power_the_levels_at_node_events_are_the_expected_ones` | the plan's expected levels and the scans of the affordable end | deleted | W17 |
| `test_idle_power.py::test_a_battery_that_idle_power_empties_during_a_run_floors_at_zero_and_is_met_at_the_next_check` | the level floors at 0 at N7, the AGV stops at N8 with a retry, then strands | renamed `test_a_battery_that_idle_power_empties_during_a_run_fails_it_at_that_arrival`: the run fails at the arrival at N7 (cause `idle`), the AGV on N6 with the level it had there, no level below 0; the detail gives that recorded level, the arc `N6->N7`, its 10 m, the remaining route and the energy of the whole move (fix round 1) | W8, W17, §5.7 |
| `test_idle_power.py::test_a_critical_level_at_a_node_passed_at_speed_is_a_stop_request_whatever_the_plan_expected` | a critical level at a node passed at speed stops the AGV | deleted | W17 |
| `test_idle_power.py::test_with_idle_power_the_two_controllers_stop_at_the_same_node` | both controllers rest at N19 with a retry and the same arrivals | renamed `test_with_idle_power_the_two_controllers_fail_at_the_same_arrival`: the same arrivals, and both fail at the same instant with the same detail, on N18 | W17, §5.7 |
| `test_idle_power.py::test_without_idle_power_the_critical_check_at_a_node_passed_at_speed_changes_nothing` | battery 420 arrives with 20 (unchanged); battery 250 rests at N24 with 10 and a retry | renamed `test_without_idle_power_a_critical_level_does_not_stop_the_vehicle`: 420 unchanged; 250 reaches N25 with 0 and fails on `N25->N26` | W17, §5.7 |
| `test_idle_power.py::test_the_affordable_end_does_not_include_the_idle_power_of_the_run_ahead` | the plan ends at the affordable node N2 | deleted | W17 |
| `test_stop_requests.py`: `test_a_level_critical_on_arrival_stops_the_agv_at_the_first_feasible_node`, `test_a_battery_stop_and_an_interrupt_share_the_first_stop_node`, `test_energy_for_two_and_a_half_arcs_ends_the_plan_at_the_second_node_and_the_charger_takes_over`, `test_energy_for_two_and_a_half_arcs_strands_the_agv_when_no_charger_is_reachable`, `test_the_energy_horizon_uses_the_arc_cap`, `test_the_energy_check_at_rest_uses_the_arc_cap`, `test_a_vehicle_that_cannot_move_estimates_its_energy_at_speed_zero`, `test_the_charger_is_reachable_by_the_same_estimate_as_the_check_at_rest`, `test_a_diversion_whose_first_arc_is_not_affordable_strands_without_recursing`, `test_the_energy_horizon_shortens_the_plan_at_a_node_event_under_both_controllers`, `test_a_charger_on_the_node_where_the_estimate_turns_critical_is_not_passed_at_speed`, `test_a_lone_agv_has_the_same_arrivals_under_both_controllers_with_a_falling_depletion`, `test_an_interrupt_after_an_energy_stop_request_takes_effect_at_its_own_first_feasible_node`, `test_an_affordable_end_that_comes_nearer_at_a_later_node_event_is_honoured`, `test_a_lone_agv_ends_alike_under_both_controllers_for_a_depletion_that_falls_with_speed`, `test_a_nested_diversion_from_a_second_node_strands_without_raising`, `test_the_charger_estimate_is_made_on_the_routers_route`, `test_the_energy_check_at_node_events_ignores_a_level_as_expected`, `test_after_a_deficit_that_does_not_grow_the_energy_horizon_is_not_scanned_again`, `test_float_ties_in_the_energy_horizon_change_nothing_for_the_default_depletion`, `test_a_stranding_after_a_diversion_names_where_the_agv_stands_and_why`, `test_a_stranding_after_a_nested_diversion_names_the_charger_it_charged_on` | the energy horizon, the energy check at rest, battery stop requests, diversions and strandings | deleted (22 tests, with the helpers only they used) | W17, W8 |
| `test_stop_requests.py::test_an_energy_request_after_an_interrupt_never_moves_the_stop_farther` | an energy stop request after an interrupt does not move the stop farther | deleted: it still passed, but only because no energy request exists any more (added to the list when the file was read) | W17 |
| `test_turning.py::test_the_energy_check_comes_before_the_turn_wait_and_strands_at_once` | the energy check precedes the turn wait; `agv.stranded` at 20 | deleted | W17, W8 |
| `test_turning.py::test_a_charging_diversion_does_not_serve_the_turn_towards_the_abandoned_arc` | a diversion does not serve the turn | deleted | W17 |
| `test_wait_route_state.py`: `test_a_retry_from_the_current_position_clears_the_route_at_the_next_state_change`, `test_a_stranding_clears_the_route_at_the_turn`, `test_the_turn_to_a_charger_clears_the_route_of_a_trip_that_is_not_resumed`, `test_a_diversion_to_a_charger_elsewhere_has_its_own_route`, `test_a_charge_that_a_callback_replaces_keeps_the_route_until_the_next_state_change` | the route of a travel that retries, strands or diverts | deleted (the route's other ends keep their tests: arrival, interrupt, give-up, no route) | W17, W8 |
| `test_travel_motion.py::test_the_plan_ends_where_the_estimated_battery_turns_critical` | the run ends at rest at N1, where the estimate turns critical, with a retry | deleted | W17 |
| `test_travel_motion.py::test_the_plan_ends_at_the_last_affordable_node` | the plan ends at the last affordable node, then strands | deleted (with `critical_type`, used by it alone) | W17, W8 |
| `test_travel.py::test_an_interrupt_during_a_multi_leg_claim_drops_the_legs_ahead` | a battery of 15 ended the run at rest at C1, where the interrupt took effect | the same expectations (the dead-end claim, the release of the legs ahead, C1 held), with a vehicle without kinematic limits, which rests at C1 by itself | W17 (the battery no longer shortens a run) |
| `test_traffic.py::TestFreeFlowController::test_view_disposition` | a case `STRANDED` -> `Disposition.STRANDED` | the case removed | §5.8 |
| `test_routing.py::TestCongestionAwareRouter::test_a_leg_held_to_capacity_by_stranded_agvs_is_excluded` | a leg whose blocking holders are all stranded is excluded | deleted | §5.8 |
| `test_routing.py::TestCongestionAwareRouter::test_a_stranded_leg_is_excluded_by_the_turning_search_too` | the same, under the turning search | deleted | §5.8 |
| `test_routing.py::TestCongestionAwareRouter::test_a_node_filled_by_a_stranded_agv_is_avoided_and_may_be_the_only_way` | a node filled by a stranded AGV is avoided | deleted | §5.8 |
| `test_routing.py::TestCongestionAwareRouter::test_a_resource_with_a_blocking_holder_that_is_not_stranded_is_penalised_only` | penalised only (one holder stranded in the scripted view) | renamed `test_a_resource_with_blocking_holders_is_penalised_only`; the scripted view has no stranded holder; same expectation | §5.8 |
| `test_routing.py::TestCongestionAwareRouter::test_no_penalty_without_an_agv_or_with_a_zero_weight` | scripted view with a stranded holder | the view without it; same expectations | §5.8 |
| `test_reservation.py::TestBothDirections::test_a_waiting_holder_in_the_state_closes_a_deadlock` | B's stop reports the unresolved deadlock {A, B} and returns | the same report, then B's stop raises `RunFailure(deadlock)` naming A and B | W8, §5.7 |
| `test_reservation.py::TestBothDirections::test_a_wait_blocked_only_by_a_holder_at_rest_in_the_state_is_reported_stuck` | cases `IDLE`, `STRANDED`, `STALLED` | cases `IDLE`, `STALLED` | §5.8 |
| `test_traffic_termination.py`: `test_a_charging_diversion_before_pickup_is_part_of_the_order_mission`, `test_a_charging_diversion_after_a_critical_arrival_gives_up_too`, `test_an_agv_with_cargo_does_not_give_up_a_charging_diversion`, `test_a_charging_diversion_with_cargo_after_a_critical_arrival_is_a_controller_error` | give-ups and refusals of a charging diversion | deleted | W17 |
| `test_traffic_termination.py::test_two_agvs_swapping_on_a_line_leave_one_unresolved_deadlock_and_the_run_returns` | one unresolved `traffic.deadlock`, the run returns, both orders `IN_TRANSIT` | renamed `test_two_agvs_swapping_on_a_line_fail_the_run_with_one_unresolved_deadlock`: the same report and orders, and `env.run()` raises `RunFailure(deadlock)` naming A and B | W8, §5.7 |
| `test_traffic_termination.py::test_a_serviceable_pending_order_does_not_keep_the_run_alive` | the run returns with the third order pending and no retry loop | the run raises `RunFailure(deadlock)`; the third order pending, no retry loop, one deadlock report | W8, §5.7 |
| `test_traffic_termination.py::test_a_travel_between_standing_blockers_is_rerouted_at_most_max_resolutions_times` | stranded blockers on b1 and b2: rerouted at once, 8 reroutes, a stuck report `{S1: STRANDED}` | blockers serving for ever and `StandardTrafficPolicy(max_detour=10)`: 8 reroutes at the reviews, X on a1, the order `IN_TRANSIT`, nothing left to process, and no stuck report (a serving blocker is not at rest) | §5.8 |
| `test_capacities_and_counters.py::test_a_random_world_writes_no_constant_in_a_delta_and_counts_every_traffic_event` | seeds 182 and 272 | seeds 9930309 (two fleets, two chargers, two parking areas) and 9930019 (one fleet, one charger), which run to their end with waits, stuck waits and deadlocks; 182 now ends in an unresolved deadlock and 272 with an empty battery; same assertions | W8, §5.7 |
| `test_capacities_and_counters.py::test_a_deadlock_of_two_vehicles_of_one_fleet_counts_once[unresolved]` | the run to 500 returns | the run raises `RunFailure` at the report; the same counter assertions | W8, §5.7 |
| `test_capacities_and_counters.py::test_a_deadlock_of_vehicles_of_two_fleets_counts_once_in_each[unresolved]` | as above | as above | W8, §5.7 |
| `test_capacities_and_counters.py::test_three_vehicles_of_two_fleets_in_a_deadlock_count_once_in_each` | C's stop reports the unresolved cycle | the same report, and C's stop raises `RunFailure`; the same counters | W8, §5.7 |
| `test_capacities_and_counters.py::test_a_vehicle_without_a_fleet_counts_nowhere` | A's stop reports the deadlock of A and B | the same report, and A's stop raises `RunFailure`; the same counters | W8, §5.7 |
| `test_capacities_and_counters.py::test_the_counters_are_kept_without_subscribers` | world 272 runs to its end; counters (22, 4, 5) | world 9930406, which ends in an unresolved deadlock that fails it after resolved ones and stuck waits; the snapshots with and without a subscriber are equal at both instants; counters (58, 13, 38) | W8, §5.7 |
| `test_fleet_events.py::test_every_order_status_assignment_emits[resume_stranded, stranded_empty, stranded_loaded]` | the reason `battery_stranded` at three sites | the three cases deleted, with their scenarios | W8, §5.8 |
| `test_fleet_events.py::test_status_sites_cover_every_reason` | the reasons include `battery_stranded` | without it | W8, §5.8 |
| `test_fleet_events.py::test_agv_unassigned_on_cleanup[_stranded_empty]` | the cleanup of a stranded mission | the case deleted | W8 |
| `test_fleet_events.py::test_replay_equals_live_at_every_event_fleet` | `build_simple_system` with batteries of 100, which charged in the middle of missions | batteries of 120, which charge at rest only (twice); same assertions | W17 (small battery) |
| `test_resource_events.py::test_replay_equals_live_full_registry_fleet_example[congested]` | vehicles with a battery of 60, which charged and swapped in the middle of missions | a battery of 200, which charges and swaps at rest only (every expected event type still occurs); same assertions | W17 (small battery) |
| `test_integration.py::TestBatteryManagement::test_mid_mission_charge` | a battery of 15 runs out at C and the travel diverts to the charger there, then the order completes | deleted | W17 |
| `test_traffic_scenarios.py::test_a_swap_past_a_resting_agv_on_a_roomy_root_is_a_reported_deadlock` | one unresolved report, the run returns with nothing left to process (`env.peek() == inf`) | the same report, and the run raises `RunFailure(deadlock)` naming A and B; both orders `IN_TRANSIT`; the assertion `env.peek() == inf` removed, since a failed run stops with its events still queued (recorded by the review of stage 1, M5) | W8, §5.7 |
| `test_traffic_scenarios.py::test_the_default_builder_completes_twenty_transfer_orders_with_no_deadlock_and_no_stuck_wait` | `build_simple_system` with its default battery of 100 | a battery of 200 (`BUILDER_BATTERY`): the AGVs still charge at rest (four charges); same assertions | W17 (small battery) |
| `test_deadlock.py`: the 20 tests of a run that goes on after an unresolved deadlock (`TestReviews::test_a_wait_behind_a_member_of_an_unresolved_deadlock_is_reported_stuck_once`, `TestReviews::test_a_former_member_of_a_dissolved_deadlock_behind_a_reported_wait_is_reported`, `TestWaitsWithNoReviewLeft::test_behind_a_member_of_an_unresolved_deadlock_through_its_gate`, `::test_a_former_member_asleep_when_its_set_is_forgotten`, `::test_behind_a_member_that_keeps_its_review_timer`, `TestDetection::test_a_set_that_broke_and_formed_again_is_reported_again`, `::test_what_is_left_of_a_set_when_a_members_wait_is_withdrawn_is_examined_again`, `::test_a_members_withdrawal_that_leaves_no_deadlock_asks_the_policy_nothing`, `::test_the_withdrawal_of_a_waiter_outside_every_unresolved_set_does_not_detect`, `::test_what_is_left_of_a_set_when_a_review_stages_a_members_reaction_is_examined_again`, `::test_the_withdrawal_scans_before_it_detects_again`, `::test_a_staged_reaction_of_a_waiter_outside_every_unresolved_set_does_not_detect`, `::test_former_members_left_outside_a_deadlock_get_on_blocked_and_a_review_in_the_order_their_waits_opened`, `::test_a_former_member_left_by_a_resolution_at_a_later_stop_gets_on_blocked_before_the_stopping_wait`, `::test_a_former_member_with_a_review_or_still_in_a_remembered_set_gets_no_new_one`, `::test_a_former_member_reviewed_since_its_wait_opened_gets_no_new_on_blocked_call`, `::test_a_former_member_whose_on_blocked_call_stages_a_reaction_gets_no_review`, `::test_a_former_member_whose_blocker_comes_to_rest_elsewhere_is_reported_stuck` (both cases), `TestResolution::test_an_unresolved_deadlock_stands_and_schedules_nothing`) | remembered unresolved sets, the waits that opened into one, sets forgotten at a withdrawal or a staged reaction, reviews after them | deleted, with the helper `two_opened_into_sets` | W8, §5.7 |
| `test_deadlock.py::TestReviews::test_stranded_and_stalled_blockers_make_a_stuck_wait` | blockers `{A: STRANDED, C: STALLED}` | renamed `test_idle_and_stalled_blockers_make_a_stuck_wait`: A idle with no fleet, `{A: IDLE, C: STALLED}` | §5.8 |
| `test_deadlock.py::TestWaitsWithNoReviewLeft::test_behind_a_reported_wait_when_its_blocker_strands` | a stranding reviews the waits at once | deleted (the idle form, `test_behind_a_reported_wait_when_its_blocker_comes_to_rest`, stays) | §5.8 |
| `test_deadlock.py::TestWaitsWithNoReviewLeft`: `test_when_detection_waives_a_gate`, `test_when_a_gating_claim_is_withdrawn`, `test_when_a_gating_claim_ends_with_a_staged_reaction` | S stranded on N0; reports name `{S: STRANDED}` | S idle on N0 with no fleet (`gate_world`); the same reports at the same times, naming `{S: IDLE}` | §5.8 |
| `test_deadlock.py::TestDetection`: `test_two_agvs_swapping_are_deadlocked_when_the_second_stops`, `test_a_three_agv_cycle`, `test_a_waiter_behind_a_cycle_belongs_to_it`, `test_agvs_that_are_not_stopped_are_ignored` | the closing stop reports the unresolved set and returns | the same reports and policy calls; the closing stop raises `RunFailure(deadlock)` | W8, §5.7 |
| `test_deadlock.py::TestDetection::test_an_unresolved_deadlock_is_reported_once_per_set` | the set {A, B} is reported once, logged, and a growing set {A, B, D} again | renamed `test_an_unresolved_deadlock_is_reported_and_logged_then_fails_the_run`: {A, B} reported and logged, then `RunFailure` with the holdings, the claims and `victims_tried` of A and B only (C waits outside the set) | W8, §5.7 |
| `test_deadlock.py::TestResolution::test_victims_are_tried_in_the_standard_order` | the attempts in the standard order, then the unresolved report | the same, then `RunFailure` with `victims_tried == ("D", "C", "B", "A")` | W8, §5.7 |
| `test_deadlock.py::TestResolution::test_a_victim_that_does_not_break_the_set_is_followed_by_another_round` | two rounds, the second unresolved; the run then goes on with nothing scheduled | the same two rounds and reports, then `run.failed` as the last event; no continuation | W8, §5.7 |
| `test_deadlock.py::TestResolution::test_a_second_round_can_resolve_what_is_left` | also asserted the controller's `_unresolved` empty | that assertion removed (the list is gone); the rest unchanged | W8 |
| `test_deadlock.py::TestResolution::test_without_observers_the_outcomes_are_the_same` | without subscribers: a remembered unresolved set, forgotten at a withdrawal, then a resolution | without subscribers: the resolution and the stuck wait as before, then an unresolved deadlock that raises `RunFailure` naming A and B | W8, §5.7 |
| `test_deadlock.py::TestStandardTrafficPolicy::test_a_stranded_blocker_is_avoided_at_once` | `on_blocked` reroutes around a stranded blocker at once | deleted | §5.8 |
| `test_deadlock.py::TestStandardTrafficPolicy::test_reroutes_are_offered_only_below_the_resolution_bound` | also the reroute at once around a stranded blocker | that case removed; the moving-blocker cases unchanged | §5.8 |
| `test_idle_traffic.py`: the 18 tests of a charge on the way and the decision after it (`test_a_trip_to_park_that_charges_on_the_way_gives_the_slot_back_as_it_turns_to_charge`, `test_a_trip_to_park_interrupted_during_its_charge_gave_the_slot_back_as_it_turned`, `test_a_trip_to_park_that_turns_to_a_charger_on_the_parking_node_keeps_its_slot`, `test_a_parked_agv_that_leaves_to_charge_gives_the_slot_back_as_it_departs`, `test_an_agv_that_charged_on_its_way_to_park_is_asked_again_and_parks`, `test_a_clearance_that_charged_on_the_way_is_followed_by_the_idle_decision`, `test_a_make_way_move_that_charged_on_the_way_is_followed_by_the_idle_decision`, `test_a_make_way_move_that_charged_where_it_stood_leaves_the_waits_it_was_for_to_the_idle_rules`, `test_a_make_way_move_to_a_node_out_of_reach_is_followed_by_one_decision`, `test_after_a_charge_on_the_way_the_decision_is_made_once`, `test_after_a_charge_on_the_way_the_decision_is_made_once_also_through_two_chargers`, `test_after_a_charge_on_the_way_with_an_order_pending_the_agv_takes_the_order`, `test_after_a_charge_on_the_way_an_agv_with_nowhere_to_go_stays_on_the_charger`, `test_after_two_moves_that_charge_on_their_way_the_decision_is_made_after_each`, `test_a_charge_by_the_low_battery_callback_on_the_way_is_followed_by_the_decision`, `test_a_charge_during_an_order_resumes_the_order_and_the_policy_is_asked_after_the_delivery`, `test_a_retry_without_a_charge_is_not_followed_by_the_decision`) | charges on the way, slots given back as the travel turns to charge, the decision of where to rest after a charge | deleted, with the helpers only they used | W17 |
| `test_idle_traffic.py`: `test_a_stranded_make_way_stays_stranded`, `test_a_make_way_move_that_must_retry_ends_idle`, `test_a_clearing_move_that_is_stranded_ends_the_mission_stranded`, `test_an_agv_stranded_on_its_way_to_the_charger_after_a_mission_is_not_cleared`, `test_a_trip_to_park_that_strands_gives_the_slot_back_as_it_strands`, `test_a_trip_after_a_charge_on_the_way_that_strands_leaves_the_agv_stranded`, `test_a_stranding_after_a_charge_on_the_way_is_not_followed_by_the_decision` | moves that strand or retry | deleted | W8, W17 |
| `test_idle_traffic.py`: `test_a_wait_behind_a_blocker_that_strands_is_reviewed_at_once`, `test_a_stranding_before_the_first_review_takes_its_timer` | a stranding reviews the waits it blocks at once | deleted, with `stranding_world` | §5.8 |
| `test_idle_traffic.py`: `test_an_agv_does_not_make_way_back_within_a_chain_of_moves_until_its_next_mission`, `test_a_node_named_by_a_pending_claim_is_taken_when_a_slot_remains_for_each`, `test_the_step_aside_search_and_its_move_ask_the_router_alike`, `test_the_end_of_a_make_way_move_that_blocks_another_wait_makes_way_at_once`, `test_idle_does_not_review_or_schedule_and_reports_a_stuck_wait_once` | a blocker made to stand by `STRANDED` | the blocker serves for ever (`WAITING_LOAD`), which is not asked to make way either; same expectations | §5.8 |
| `test_idle_traffic.py::test_a_step_aside_through_the_goal_keeps_the_parking_slot_of_the_goal` | X made to stand by `STRANDED`; A's travel driven by the test's plain `_travel` | X serves for ever (`WAITING_LOAD`, later `SERVICE`); A's travel driven by the coordinator's `_idle_travel`, as the coordinator's idle travels are (travelling unloaded, then idle); assertions added: the host's `departed` is called at every node A leaves, the goal included (`S`, `Y`, `G`, `T`), and no trip is left in the coordinator's `_trips`; the routes and the slot as before (recorded by the review of stage 1, M5) | §5.8; ruling 10 of the stage 1 result note (`departed` for every node left, goal included, §5.3) |
| `test_idle_traffic.py`: `test_an_idle_agv_is_not_shuttled_between_two_waits`, `test_an_idle_agv_is_not_shuttled_between_two_zones` | stranded leaf holders; at most one make-way move, and W1, W2 reported stuck | the leaf holders serve for ever; at most one move as before, the run returns, and no stuck report (a serving blocker is not at rest) | §5.8 |
| `test_layout_safety.py::test_clean_runs_exit_zero_and_are_counted` | the counts of runs, raised runs and violations | the same, and the new line of failures by kind (world 5 runs out of battery under all six runs); the exit status stays 0 | W8, §5.7 (assertion added) |
| `test_large_fleet_benchmark.py::test_the_printed_summary_equals_the_counts_of_an_independent_observer` | one AGV drained to strand it; seeds 8 and 5 with stuck waits; the columns and lines `strand`, `AGVs stranded`, `standing at the end` | no drained AGV (it would fail the run at once); seed 8 ends at 236 in an unresolved deadlock (exit 1, summary up to the failure, two slices), seed 5 runs to its end with make-way moves; no stranding column or line; the deadlocks per minute over the time reached; the pending queue above 50 instead of 100 | W8, §5.7, §5.8 |
| `test_integration.py::TestReplenishmentPolicy::test_replenishment_triggered` | batteries of 100: four drain orders delivered, WH_B at 40, the replenishments pending because the AGVs strand at 166.12 | batteries of 1000 (no vehicle charges within the horizon): the six drain orders delivered, replenishments of 30 from WH_A submitted at 70, 75 and 80 and delivered, WH_B at 130 (with batteries of 100 the run now fails at 216.07, after the horizon of 200, so the old expectations held only by the stranding) | W8, W17 (small battery; fix round 1) |
| `test_agv.py::TestIdlePower::test_the_fold_of_a_move_drains_for_its_duration_silently` | `fold_idle_power` drains a move's idle power without an event | deleted with `fold_idle_power`, which no code calls: the travel executor drains a move with `AGV._drain_move` (fix round 1) | §5.7 |
| `test_agv.py::TestIdlePower::test_without_idle_power_nothing_is_computed_or_emitted` | also called `fold_idle_power(5.0)` | that call removed with the method (fix round 1); the rest unchanged | §5.7 |
| `test_random_worlds.py::test_a_world_reproduces_the_run_both_modes_agreed_on` | runs 26, 88, 182, 236, 272 quiescent, with their fingerprints and exercised features (`stranding` among them) | 88 unchanged (pin and features); 26 and 272 end with `battery_depleted` at 288.874 and 291.151, 182 and 236 with `deadlock` at 381.973 and 739.746 (`FAILED`), with no violation up to the failure; their fingerprints pinned again, and again in fix round 1 when a failed run stopped at its failure; the features they no longer reach dropped (`stranding` everywhere, 26 `a zone held by two`, 272 `a deadlock`) | W8, W17, §5.7 |
| `test_random_worlds.py::test_a_run_of_the_safety_check_returns_with_no_violation` | five quiescent runs, features with `stranding`, fingerprints | each run ends with a `RunFailure` (four `battery_depleted`, 100040 `deadlock`), now part of `SAFETY`; no violation up to it; fingerprints pinned again, twice (as above); features they no longer reach dropped (`stranding`; 100017 `charging`; 100040 `a zone held by two`, `charging`; 100083 `a deadlock`) | W8, W17, §5.7 |
| `test_random_worlds.py::test_a_trip_to_park_that_turns_to_charge_gives_its_parking_slot_back_as_it_turns` | the slot of seed 619 goes back as the travel turns to charge; pin of 619 | deleted, with the pin of 619 | W17 |
| `test_random_worlds.py::test_a_slot_kept_while_its_agv_travels_to_a_charger_elsewhere_is_a_violation_as_the_travel_starts` | the fix of the slots of a travel that turns to charge, undone | deleted (`_release_slots_elsewhere` is gone) | W17 |
| `test_random_worlds.py::test_waits_left_after_a_member_of_an_unresolved_deadlock_was_withdrawn_are_resolved_or_reported` (both cases), `test_a_member_left_outside_a_deadlock_when_its_set_is_forgotten_gets_its_review` | waits left by a forgotten unresolved set | deleted | W8, §5.7 |
| `test_random_worlds.py::test_an_open_wait_with_no_report_is_a_violation` | cases `_suppress_stuck_reports` on 26, 2000228 (shortest, congestion), `_no_scan_after_a_release` on 2000255, `_blind_after_a_members_withdrawal` on 2000173, 2000245, 2000254 | `_suppress_stuck_reports` on 26 with ample batteries, `_no_scan_after_a_release` on the fresh seed 9931677; each run reaches its end; the 2000228 and 2000255 runs now end in an unresolved deadlock before the end-of-run check, and the blind mutant needs remembered sets | W8, §5.7 |
| `test_random_worlds.py::test_a_wrong_or_missing_traffic_report_is_a_violation` | world 26 for every traffic mutant; a case `_forget_unresolved_deadlocks` on 2000228 | the mutants whose fault 26 shows only after its battery runs out (`AMPLE`: an unresolved report instead of a stuck one, no blocker, dispositions swapped, a report repeated, an unknown blocker) run 26 with ample batteries; the others keep world 26 as it is; the `_forget_unresolved_deadlocks` case deleted (no set is remembered); the mutants that named `STRANDED` (`_stuck_reported_with_dispositions_swapped`, `_stuck_on_direct_blockers_only`, `_stuck_with_a_moving_blocker_left_out`) and `_report_unresolved_instead_of_stuck` rewritten without it; `_deadlocks_resolved_in_name_only` stops detection itself (the controller's loop no longer returns on an unresolved set); same violations expected | W8, §5.7, §5.8 |
| `test_random_worlds.py::test_a_slot_given_back_while_its_agv_rests_parked_is_a_violation` | seed 619: agv-b on P1, reported at 163.078 and 168.078 | seed 619 with ample batteries (its battery now ends the run at 141.668): agv-a on P0, reported at 115.340 and 120.340 | W8, §5.7 |
| `test_random_worlds.py::test_a_trip_to_park_without_a_slot_after_a_slot_given_back_in_the_same_instant_is_a_violation` | seed 4316044 shows the case | deleted: 4316044 no longer reaches it (as it is or with ample batteries), and 600 fresh seeds (9931700 to 9932299) show none | W8, §5.7 |
| `test_random_worlds.py::test_a_both_directions_state_that_is_wrong_is_a_violation[_no_end_at_a_rest_with_room]` | run 4411251 (fastest) shows the end at a rest with room | case deleted, with its mutant: the run now ends with an empty battery at 175.956 (with ample batteries, a deadlock at 452.069) before that end, and 600 fresh seeds (9932300 to 9932899) show none | W8, §5.7 |
| `test_random_worlds.py::test_a_run_where_a_vehicle_reverses_on_a_segment_admits_no_vehicle_against_its_body` | both runs quiescent with no violation | both end with an unresolved deadlock (8101904 at 611.381, after the reversal at 471.171; 4412263 at 1012.024), with no violation up to it | W8, §5.7 |
| `test_random_worlds.py`: `test_a_run_with_a_gate_waiver_ends_with_every_open_wait_reported`, `test_a_run_with_a_wait_behind_a_reported_wait_ends_with_every_open_wait_reported` | every hole run quiescent with no violation | each of the 36 runs ends as `HOLE_OUTCOMES` pins, with no violation: 14 reach their end, are quiescent and get the end-of-run check of the open waits; 22 fail (19 `battery_depleted`, 3 `deadlock`, kind and instant pinned) and are checked up to the failure | W8, §5.7 |
| `test_random_worlds.py::test_a_controller_that_reports_waits_stuck_too_eagerly_does_not_clear_the_hole_runs` | all 36 hole runs show the eager rule's fault | 28 runs; the 8 of `ENDED_EARLIER` (7702388 s, 8103231 s, 7701490 f, 4300647 f, 4301217 s, 500198 f, 4312795 s, 4411943 c) no longer show it before their end or failure | W8, W17, §5.7 |
| `route_oracle.py` (`_Congestion.weight`, the oracle of the congestion-aware router that `checked_worlds` and the route-search tests compare every request with) | a leg whose every blocking holder is stranded weighs infinity (the stranded-holder exclusion), with `Disposition` imported for it | that case and the import removed: no holder is stranded (the state is gone), so the weight is always the largest `(blocking holders + pending claims) * mean_hold`, as the router's own (recorded by the review of stage 1, M5) | §5.8 |
| `tests/core/test_experiment_results.py`: `test_missing_lists_unsuccessful_replications_with_status_and_attempt`, `test_to_dict_is_bounded_json_with_runtime_flags` (and the helper `build`, which takes the `details` of a failed attempt) | `Missing` with four fields; the document's missing entries with four keys; the paired row's keys without `removed_by_failure` | `Missing` with the keyword fields `failure_kind`, `stopped_at` and `kpis` (None for these replications); each missing entry with those three keys (null); `failures_by_kind == {}` asserted; the paired row's keys include `removed_by_failure`; same values otherwise (recorded by the review of stage 1, M5) | W8, §5.7 (failed replications in reports) |

### Task 6: traffic slot changes (W26, W28, W33, W34, W43, §5.4, §5.7)

Apart from the rename and the parameters that moved with `max_traffic_requeues`, one expectation changes: the pinned
fingerprint of the safety run 100040, whose `run.failed` diagnosis no longer names a member that is no longer offered a
give-up (Evidence, Task 6).

| Test | Old | New | Cause |
|---|---|---|---|
| Every test that names the traffic module's `Wait`: `test_deadlock.py` (`Scripted`, `a_wait`, `test_the_wait_carries_the_hooks_and_the_priority_read_at_the_request`, `test_keep_waiting_attempts_are_skipped_and_give_up_is_staged` and the other annotated helpers), `test_idle_traffic.py`, `test_travel.py`, `test_traffic_termination.py`, `test_run_failures.py`, `traffic_support.py` (`AsideOnce`), and `test_builders.py::TestImportSurface::test_controller_protocol_exports` (the exported name) | `Wait` | `TrafficWait`; same expectations | W33 |
| `test_traffic_termination.py::test_an_order_is_requeued_for_traffic_at_most_max_traffic_requeues_times` (cases `None`, `0`, `1`) | bound by `FleetCoordinator(max_traffic_requeues=)`, refused by the `give_up` hook | renamed `test_an_order_is_requeued_for_traffic_at_most_max_give_ups_times`: the bound moved to the test's `Quitter(max_give_ups=)` (default 3), which offers a give-up while the hook's `give_ups` is below it, as `StandardTrafficPolicy` does; an answer is false when not offered or refused; same expectations | W43 |
| `test_traffic_termination.py::test_a_give_up_through_the_standard_machinery_requeues_and_the_run_returns` | its policy offers `GiveUp()` at every wait; the hook refuses after three requeues | the policy offers it while `wait.give_ups < max_give_ups` (3); same expectations | W43 |
| `test_traffic_termination.py`: `Quitter` in the other tests of the file | asks `give_up()` | asks `give_ups()` and then `give_up(1.0)`; same expectations | W43 |
| `test_builders.py::TestImportSurface::test_traffic_exports`, `::test_controller_protocol_exports` (added at Task 20) | the traffic names of 0.18.0, each exported and the object of its module | also `StayIdle` (of `traffic`) and `WaitOnly` (of `traffic_policy`); every other name as before (`da2ff749`) | W34 |
| `test_travel.py::test_hooks_of_a_waiting_travel` | `give_up()` is true | `give_up(2.5)` is true, and `give_ups()` is 0 for a travel without an order (assertion added) | W43, §5.7 |
| `test_traffic.py::TestFreeFlowController::test_request_is_granted_at_once` | `WaitHooks` without `give_ups`, `give_up()` | with `give_ups` and `give_up(delay)`; same expectations | W43 |
| `test_deadlock.py::TestWaits::test_the_wait_carries_the_hooks_and_the_priority_read_at_the_request` | the wait's fields from the hooks | also `give_ups=2` from the hooks (assertion extended) | §5.7 |
| `test_random_worlds.py::test_a_run_of_the_safety_check_returns_with_no_violation[100040-reservation-fastest]` | fingerprint `459eda72...b636c4` | `5f7d7562...4bc32`; every event of the run is the same but `run.failed`, whose `victims_tried` is `(agv-g, agv-c, agv-b, bot-x)` instead of `(agv-d, agv-g, agv-c, agv-b, bot-x)`: agv-d's order had reached three give-ups, so the policy no longer offers it one (before, the hook refused it, which counted it as tried) | W43 |

### Task 7: eight vehicle states and the travel host (W19, §5.3, §5.7)

Every travel, motion and routing test keeps its expected times. Apart from the renames, the changes are those of the
new state changes: a traffic wait and a recharge's wait for its slot are states of their own, so a run has more
`agv.state_changed` events (into and out of `TRAFFIC_WAIT`, `CHARGING_WAIT` to `CHARGING`), and every pinned
fingerprint changes with the names. Each re-pinned run was compared, event by event, with its run on the base
da2ff749 (Evidence, Task 7).

| Test | Old | New | Cause |
|---|---|---|---|
| Every test that names a 0.18.0 state: `random_worlds.py`, `traffic_support.py`, `test_activation.py`, `test_agv.py`, `test_agv_purity.py`, `test_capacities_and_counters.py`, `test_collectors.py`, `test_coordinator.py`, `test_deadlock.py`, `test_fleet_events.py`, `test_idle_traffic.py`, `test_policies.py`, `test_reservation.py`, `test_routing.py`, `test_run_failures.py`, `test_traffic.py`, `test_traffic_termination.py`, `test_travel_motion.py`, `test_wait_route_state.py` (under `tests/intralogistics`) and `tests/layout/test_traffic_fields.py` | `TRAVELING_EMPTY`, `TRAVELING_LOADED`, `WAITING_LOAD`, `WAITING_UNLOAD` | `UNLOADED_TRAVEL`, `LOADED_TRAVEL`, `SERVICE`, `SERVICE`; same expectations | W19 |
| `test_agv.py::TestAGVState::test_all_states_exist` | the six states left by Task 5 | the eight states | W19 |
| `test_builders.py::TestImportSurface::test_agv_exports` (added at Task 20) | `AGV`, `AGVState`, `AGVType` | also `BUSY_STATES`, the object of `simulatte.intralogistics.agv` (`59f781f0`) | W19 |
| `test_traffic_termination.py::test_a_give_up_through_the_standard_machinery_requeues_and_the_run_returns` | at 50, A stands on N0 in `TRAVELING_EMPTY` | in `TRAFFIC_WAIT` (its fourth travel waits behind B); the same requeues, status and node | W19 |
| `test_collectors_parity.py::test_recovery_regression_simple_system[1, 2, 3]`, `::test_parity_examples[advanced]` | `fleet_utilization_ts` with one point per state change | two more points in each simple system and three in `advanced`, at the slot grants of the charges (`CHARGING_WAIT` to `CHARGING`); without them the previous series, value for value; `fleet_recovery_regression.json` and the `advanced` entry of `fleet_collector_parity.json` re-recorded | W19 |
| `test_random_worlds.py::test_a_world_reproduces_the_run_both_modes_agreed_on` (26, 88, 182, 236, 272), `::test_a_run_of_the_safety_check_returns_with_no_violation` (the five runs) | their fingerprints | pinned again; failures (kind and instant), features and violations unchanged | W19 |
| `tests/layout/test_binding.py::test_speed_limited_transport_reproduces_the_fingerprint_both_modes_agreed_on` (three modes), `tests/layout/test_builders.py::test_prefixed_trajectories_and_kpis_reproduce_the_run_both_modes_agreed_on`, `tests/intralogistics/test_builders.py::test_builder_digest` | their fingerprints | pinned again: the same events, only the state names differ (no traffic wait and no queued charge in these runs); the KPIs unchanged | W19 |
| `tests/core/test_map_frame_fixtures.py::test_map_frame_fixtures_up_to_date` | the recorded frames of `studio/fixtures/map` with the old names; the generator's checks of recorded runs name them | the eight recorded frames regenerated (names, and the cursor of six of them); the generator's checks of the recorded runs renamed, the corridor's waiting AGV-1 now `TRAFFIC_WAIT`; the hand-built sprite row keeps the names Studio draws until part C, Task 17 | W19 |
| `tests/core/test_trace_fixtures.py::test_generated_fixtures_canonically_up_to_date` | `example_traffic` with 1349 events | regenerated: 1389 events, the 40 new ones the state changes of its traffic waits; its expected checks, sampled by cursor, move with the events | W19 |
| `test_travel.py::test_a_route_of_one_node_is_the_agvs_node_itself` (and the same text in `idle_search_oracle.py`) | the message names `fleet.graph` | names "the host's graph" (the executor serves any `TravelHost`) | §5.3 (fix round 1) |
| `test_traffic.py::TestFreeFlowController::test_view_disposition` | a `SERVICE` row twice (the rename of `WAITING_LOAD` and `WAITING_UNLOAD`) | one `SERVICE` row, and rows for `TRAFFIC_WAIT` (idle), `OPERATIONAL_WAIT` and `CHARGING_WAIT` (serving) | W19 (fix round 1) |
| Studio, pulled forward from part C, Task 17 (the state names only, with Task 17's table): `studio/packages/scene/test/describe.test.ts` (three cases), `map-items.test.ts` (`corridor-wait > shows AGV-3 working at a bay`, the `sprites` rows of A4 and H3), `overview.test.ts` (the corridor-wait cases and the filter), `studio/browser/map.spec.ts` (three detail lines) | `TRAVELING_LOADED`, `WAITING_LOAD`, `TRAVELING_EMPTY` in detail lines; `doing` `loading` and `unloading` | `TRAFFIC_WAIT`, `SERVICE`, `UNLOADED_TRAVEL`; `doing` `in service` (no mission is recorded yet); the shown states unchanged, so no canvas baseline changes; a new case covers each of the eight states and the 0.18.0 names, which keep their rows | W19 (fix round 1) |
| `test_random_worlds.py::test_a_run_of_the_safety_check_returns_with_no_violation[100039-reservation-congestion]` | fingerprint `3179fdbc...9d110` | `bce48d95...f069b`: when an interrupt ends a wait the state now comes back after `traffic.wait_ended`, as when a grant ends it, which moves one `agv.state_changed` of this run; with the new state changes left out, every event is the one of the base run | W19 (fix round 1) |
| `tests/core/test_map_frame_fixtures.py::test_map_frame_fixtures_up_to_date` (`sprites.json`) | the hand-built row with A2, A7 `TRAVELING_EMPTY`, A3 `TRAVELING_LOADED`, A4 `WAITING_LOAD`, H3 `WAITING_UNLOAD` | `TRAFFIC_WAIT`, `UNLOADED_TRAVEL`, `LOADED_TRAVEL`, `SERVICE`, `SERVICE`; A1 keeps `STRANDED`, the row the map keeps for older recordings; each vehicle is shown as before | W19 (fix round 1) |


### Task 8: pallets, positions, holders and `Buffer` (W4, W14, W23, §5.1, §5.2)

The `agv` state gains the field `pallet` (null until a pallet is on board), which is part of every vehicle's initial
state, so every pinned fingerprint of a run with a vehicle changes and nothing else does: each of these tests keeps
every other assertion (events, failures, features, violations, KPIs, times). No test is deleted.

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/intralogistics/test_entities.py::test_kinds_ids_and_initial_state` | the initial state of `agv-0` has 13 fields | one more, `"pallet": None` after `"load"` | §5.9 (the `agv` state gains `pallet`) |
| `tests/intralogistics/test_builders.py::test_builder_digest` | `6797cc7b...aa799` | `e2dc42ad...19176` | §5.9 |
| `tests/layout/test_binding.py::test_speed_limited_transport_reproduces_the_fingerprint_both_modes_agreed_on` (three modes) | `40e0857c...bd1fe` | `b676524c...05d` | §5.9 |
| `tests/layout/test_builders.py::test_prefixed_trajectories_and_kpis_reproduce_the_run_both_modes_agreed_on` | `4a41bdea...cca7` | `1ec57f79...470a` | §5.9 |
| `tests/intralogistics/test_random_worlds.py::test_a_world_reproduces_the_run_both_modes_agreed_on` (26, 88, 182, 236, 272) | `FINGERPRINTS`: `095b15a3...`, `42e18b7e...`, `a0b558b8...`, `2e9edbf8...`, `07523649...` | `329677ff...`, `8ae4e55c...`, `25c008cd...`, `fb39e67a...`, `dc20b83e...`; failures (kind and instant), features and violations unchanged | §5.9 |
| `tests/intralogistics/test_random_worlds.py::test_a_run_of_the_safety_check_returns_with_no_violation` (100017, 100039, 100040, 100083, 100045) | `SAFETY`: `51a98252...`, `bce48d95...`, `7624f371...`, `b9a14f06...`, `d4e9596c...` | `0fc41bdd...`, `b0328e4d...`, `17e1fbad...`, `892c1c04...`, `5e1fcadc...`; failures (kind and instant), features and violations unchanged | §5.9 |
| `tests/core/test_map_frame_fixtures.py::test_map_frame_fixtures_up_to_date` | the recorded frames of `studio/fixtures/map` without `pallet` in an `agv` state | the eight recorded frames regenerated (`generate_map_frames.py`); only the new field differs | §5.9 |
| `tests/core/test_trace_fixtures.py::test_generated_fixtures_canonically_up_to_date` | the generated traces in `tests/fixtures/traces/generated` | `example_traffic` regenerated (`generate.py`): its vehicles carry the new field, and its expected checks move with it; the other generated traces keep their files, whose canonical content is unchanged | §5.9 |


### Fixes after the review of stage 1 (`specs/research/2026-12-02-warehouse-stage-1-review.md`)

No pinned value changes: no fingerprint, time, count or digest of an existing test moves, and the safety gate gives the
counts of Task 7 (Gates). The fixes add tests (B1, I1, I2, I3, I5, M1) and tighten two existing ones:

| Test | Old | New | Cause |
|---|---|---|---|
| `test_capacities_and_counters.py::test_the_counters_are_kept_without_subscribers` (and its helper `random_run`) | `random_run` suppressed a `RunFailure` of any kind, and the test did not assert that the run failed | `random_run(..., fails=)` expects a `RunFailure` of that kind (and none without it); the test expects `deadlock` for the runs to the end, none for the runs stopped at `at`, and asserts that the last `traffic.deadlock` is the unresolved one at the failure instant; same counts | review M2 |
| `test_traffic_scenarios.py::test_the_default_builder_completes_twenty_transfer_orders_with_no_deadlock_and_no_stuck_wait` | nothing asserted about charging | four `charging.started` and four `charging.ended` asserted (the four charges this record names) | review M3 |

### Task 9: missions, the fleet's commands, services in phases and places (W25, W28, W41, W46 to W49, §5.3)

The `agv` state gains `mission` and `queue`, and its `battery` and `battery_capacity` become nullable (W41); the
`parking_area` state gains `reserved`, the `charging_station` state `reserved` and `queue` (§5.2, W48). These are part of
every initial state that has a vehicle or a facility, so every pinned fingerprint of such a run changes. Two behaviours
of the old coordinator change with the task: a vehicle in `CHARGING_WAIT` drains idle power (W48, stage 1 review point
4) and is idle as traffic sees it (its disposition, so that a queued vehicle can be asked to make way). For each pinned
run below the events were recorded on the base `e7348673` and on this task's source and compared payload by payload:
they are identical except where the cause column says otherwise. No test is deleted.

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/intralogistics/test_entities.py::test_kinds_ids_and_initial_state` | the initial state of `agv-0` has 14 fields; `CS` has `slots_in_use`, `swap_pool`, `slots`; `PARK` has `parked`, `capacity` | `agv-0` gains `"mission": None` and `"queue": ()`; `CS` gains `"reserved": ()` and `"queue": ()`; `PARK` gains `"reserved": ()` | §5.2, §5.3 (the new recorded state) |
| `tests/intralogistics/test_entities.py::test_facility_snapshots_follow_their_resources` | the station's snapshot has `slots_in_use`, `swap_pool`, `slots`, `label` | it also has `"reserved": []` and `"queue": []` | W48 |
| `tests/intralogistics/test_capacities_and_counters.py::test_the_constants_and_the_counters_are_in_the_schemas_the_snapshots_and_the_initial_state` | `agv.battery_capacity` is a float, not nullable | a nullable float (the constants of the facilities stay ints, not nullable) | W41 |
| `tests/intralogistics/test_traffic.py::TestFreeFlowController::test_view_disposition[...CHARGING_WAIT...]` | `CHARGING_WAIT` is `SERVING` | `IDLE` (the case's id changes with it) | W48 (a queued vehicle may be asked to make way) |
| `tests/intralogistics/test_idle_power.py::test_time_spent_charging_does_not_drain_not_even_while_queued_for_a_slot`, renamed `test_time_spent_charging_does_not_drain_but_time_queued_for_a_slot_does` | B, queued 55 for the slot, does not drain: battery events `(10.0, 45.0), (120.0, 100.0)` | B drains 0.5 per unit of time while queued: `(65.0, 17.5), (147.5, 100.0)` (its charge starts from 50 - 0.5 x 65 and takes 82.5); A's events and the levels after the charge are unchanged | W48, stage 1 review point 4 (idle power drains in `CHARGING_WAIT`) |
| `tests/intralogistics/test_builders.py::test_builder_digest` | `e2dc42ad...19176` | `0b6089a4...4b966a` | §5.2, §5.3 (events identical) |
| `tests/layout/test_binding.py::test_speed_limited_transport_reproduces_the_fingerprint_both_modes_agreed_on` (three modes) | `b676524c...bf9d605` | `53b2b384...f4deb7` | §5.2, §5.3 (events identical) |
| `tests/layout/test_builders.py::test_prefixed_trajectories_and_kpis_reproduce_the_run_both_modes_agreed_on` | `1ec57f79...e75470a` | `bc6b7d05...e40bd69e` | §5.2, §5.3 (events identical) |
| `tests/intralogistics/test_random_worlds.py::test_a_world_reproduces_the_run_both_modes_agreed_on` (26, 88, 182, 236, 272) | `FINGERPRINTS`: `329677ff...`, `8ae4e55c...`, `25c008cd...`, `fb39e67a...`, `dc20b83e...` | `f5211b02...`, `5441f430...`, `cadae6a2...`, `68b839d8...`, `589f4df5...` | §5.2, §5.3 (events identical, failures and features unchanged) |
| `tests/intralogistics/test_random_worlds.py::test_a_run_of_the_safety_check_returns_with_no_violation` (100017, 100039, 100040, 100083) | `SAFETY`: `0fc41bdd...`, `b0328e4d...`, `17e1fbad...`, `892c1c04...` | `1462ea01...`, `458bf45f...`, `522014bf...`, `fcfb0ab7...` | §5.2, §5.3 (events identical, failures and features unchanged) |
| `tests/intralogistics/test_random_worlds.py::test_a_run_of_the_safety_check_returns_with_no_violation[100045-free-fastest]` | `5e1fcadc...b67667f` | `84443a3b...5bed4f4f0a` | §5.2, §5.3, and W48: `agv-g` waits in `CHARGING_WAIT` from 264.154 to 294.604 under `FleetCoordinator` and drains idle power meanwhile, so it charges from a lower level and the events after 294.604 differ (685 events before, 687 now); the failure (`battery_depleted` at 487.968), the features and the absence of violations are unchanged |
| `tests/core/test_map_frame_fixtures.py::test_map_frame_fixtures_up_to_date` | the recorded frames of `studio/fixtures/map` without the new fields | `advanced-charging`, `bare-layout`, `corridor-idle`, `corridor-wait`, `intermediate-moving`, `no-layout`, `simple-moving` and `two-fleets` regenerated (`generate_map_frames.py`); compared with the test's own `differences`, only the new fields differ; `production` and `sprites` are unchanged and kept | §5.2, §5.3 |
| `tests/core/test_trace_fixtures.py::test_generated_fixtures_canonically_up_to_date` | the generated traces in `tests/fixtures/traces/generated` | `example_traffic` regenerated (`generate.py`): its vehicles, its parking area and its station carry the new fields, and its expected document differs only by them; the other seven keep their files, whose canonical content is unchanged | §5.2, §5.3 |

Test code changed without a changed expectation: the stand-in fleets of `test_reservation.py` and `test_routing.py`
(`SimpleNamespace(fleet=...)`) name their vehicles `vehicles`, and `test_deadlock.py`'s `StubFleet` gains `vehicles`
(`FleetCoordinator.vehicles`), because `ReservationController.register_fleet` reads `fleet.vehicles` (plan 1b,
Task 9); `pallet_support.PalletInvariants` requires every reservation owner other than the stand-in `FakeMission` to be
a live `Mission` of a live fleet, and counts the pallets on vehicles through `agv.pallet` (ruling P1).

No test of the old coordinator's waits changed its count of stuck waits: the `CHARGING_WAIT` disposition moves no
pinned count of the suite.

### Task 10: the coordinator, its decision round and hooks, the controller and the view (W6, W25, W27, W35, W40, W49)

No expected value of an existing test changes and no test is deleted: the coordinator, its entity kind and its events
exist only in models that build one, and the triggers that positions and pallets now raise reach a coordinator only
(none is raised in a model without one). `test_idle_search_oracle.py`'s list of the modules that bind
`standard_target` is unchanged: the coordinator and the view call it as `travel.standard_target`.

The six make-way tests of `test_idle_traffic.py` are restated in `test_decision_round.py` against
`Coordinator.make_way` with their nodes, times and refusals, with one difference, which Task 13 will meet when it
migrates the file:

| Test | Old (`test_idle_traffic.py`, `FleetCoordinator`) | New (`test_decision_round.py`, `Coordinator`) | Cause |
|---|---|---|---|
| `test_a_make_way_move_that_ends_at_once_is_not_repeated_at_the_same_instant` | the move fails at once because the router's second answer is "no route" (`Scripted(True, False, True, True)`); the make-way routes are `[2.0]` | the move fails at once because its first claim gives up (a `FreeFlowController` that ends the first travel with `GaveUp`); the make-way routes are `[0.0, 2.0]`, since the failed move was routed before it gave up | W42 (a travel without a route that validation accepted raises `ValueError` in the new executor) |

### Task 11: stock dispatch, rest and charging slots (W8, W34, W54, W56, §5.4)

One expected value of an existing test changes; no test is deleted. The old strategies, `StayInPlace.reposition` and
every test of `FleetCoordinator` are unchanged.

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/intralogistics/test_view.py::test_the_view_exposes_queries_only` | the view's public attributes are the 22 queries of Task 10 | the same and `busy` and `charging` (24) | §5.4: the rest slots read "nothing in progress and no queued mission" (not `busy`, empty `queue`), which `idle_vehicles` does not tell for a vehicle queued at a full station or charged and not yet gone from it; the charging slots skip a vehicle with a charge (`charging`), which a ready vehicle may have (W54) |

The gate of part B, `test_stock_slots.py::test_three_transfers_keep_the_018_times`, reproduces the 0.18.0 delivery
times of the builder's three transfers on the new layer: 20.976315789473684, 20.976315789473684 and 59.7914673046252
on `vehicle-0`, `vehicle-1` and `vehicle-0`, final levels 35.0 and 75.0.

### Fixes after the review of the fleet layer (plan 1b, Tasks 8 to 11)

The fixes of the whole-part review of stage 2 (its findings I1 to I5, M2, M3, M6 and M7). No fingerprint, time, count or
digest of an existing test moves; two expected values change, each a consequence the review's rulings name, and no test
is deleted:

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/intralogistics/test_stock_slots.py::test_the_slots_listen_to_their_triggers` | `StayInPlace` and `NearestParking` listen to `VEHICLE_IDLE` | to `VEHICLE_IDLE` and `PLACE_FREED` | review I1: the stock rest slots examine every vehicle that must move, and a freed place can give one a way off |
| `tests/intralogistics/test_decision_round.py::test_pallets_positions_and_vehicles_raise_their_triggers` | the last trigger raised by the revocation of the ready vehicle's only mission is `(POSITION_FREED, WH-B/1)` | the last two are `(POSITION_FREED, WH-B/1)` and `(VEHICLE_IDLE, vehicle-0)` | review I2: a vehicle whose next mission is revoked and that has nothing in progress is raised idle (or ready with a follower) |

Test code changed without a changed expectation: `test_services.Services` takes the class of its phased holder
(`holder`, default `PhasedBuffer`) and runs in debug mode for that default only, so that the test holder of review I3,
whose `serving` deltas ride on the service events that declare no touches for its kind, runs without debug mode.

### W61: a vehicle in its retry delay may be moved out of the way

Davide's ruling W61 (design §4; plan 1b, Tasks 9 and 10): `Fleet.send` with purpose `make_way` and the coordinator's
make-way accept a vehicle standing out the retry delay of a give-up, whose delay keeps running during the move; a
vehicle whose charge request is queued and that stands still is available for `rest` and `make_way` moves whatever its
mission queue. No expected value of an existing test changes and no test is deleted:
`test_missions.py::test_the_give_up_bound_ends_in_a_deadlock_failure` holds unchanged (its world has no coordinator and
no node to move to), and no pinned fingerprint, time or count moves.

Test code changed without a changed expectation: `test_missions.GiveUpOnce` and `give_up_world` take the retry delay
(`retry_after`, default 2.5, the value they had).

### Task 12: `build_simple_system` on buffers (§5.8)

The public builder moves to the new layer and returns a `SimpleSystem`; the old builder survives, unchanged, as
`simulatte.intralogistics.builders._legacy_simple_system` (Task 18 deletes it).

#### Classification of `tests/intralogistics/test_builders.py` (written before the file was edited)

| Test | Class |
|---|---|
| `TestImportSurface` (all but `test_builder_export`) | kept as is |
| `TestImportSurface::test_builder_export` | kept, and asserts `SimpleSystem` too |
| `TestBuildSimpleSystem::test_creates_working_coordinator`, `test_return_types_and_defaults`, `test_graph_has_five_nodes` | restated on `SimpleSystem` (a transfer concludes where an order completed); the five-node line is as it was |
| `TestCustomConfiguration::test_custom_agv_count`, `test_custom_products`, `test_custom_products_order_completes` | restated on `SimpleSystem` (`fleet.vehicles`, `source.source`, `transfer`) |
| `TestCustomConfiguration::test_custom_initial_inventory` | deleted: §5.8 removes `initial_inventory_a` and `initial_inventory_b` with the warehouses; `source_capacity` and `sink_capacity` replace them and are tested in `test_custom_products_and_capacities` |
| `TestBuildSimpleSystemParkingArea::test_coordinator_has_parking_areas` | restated (`fleet.parking_areas`, and the vehicles parked at time 0) |
| `TestBuildSimpleSystemNames` (both) | restated: ids of the fleet, buffers, station and area; the coordinator is now one shared `coordinator` and the fleets are `<prefix>fleet` |
| `test_builder_passes_traffic_controller_router_and_length_through`, `test_builder_passes_width_through_to_the_type_and_the_footprint` | restated on `system.fleet` and `system.agvs` |
| `test_builder_digest` | re-pinned (below) |

New tests: the removed parameters are refused, the sink's default capacity, the named SKU of `transfer`, `transfer`
raising once the source has no available pallet (source capacity 2, one product, third raises; `ValueError` naming the
SKU and the source, no request opened), `agv_battery_capacity=None`, a custom `controller`, a `controller` with an
existing coordinator (`ValueError`, nothing built), the placement and the handles before preparation, the errors of the
network declaration, `test_three_transfers_keep_the_018_times` on the builder, the twenty transfers under free flow and
`ReservationController`, the threshold of 0.2 failing with `battery_depleted`, and the digest in three fresh processes.

#### Changed expectations

| Test | Old | New | Cause |
|---|---|---|---|
| `test_builder_digest` | `0b6089a45091860a1df76f7512b39ea17e387555caf1147f67892688cf4b966a` (four orders of 5, 8, 12 and 6 units, `run(until=120)`) | `bde079836a8bcf6128abdd51c8d070967dab6b7a06269ca66347e282ab4e3962` (four `system.transfer()`, `run(until=120)`, seed 17); identical in three fresh processes with `PYTHONHASHSEED` 0, 1 and 123 | §5.8: the model is built on the new layer (buffers, pallets, requests, missions, the coordinator and its decisions replace warehouses, orders and the fleet coordinator), so the projection of the run changes with its entities and events |
| `test_custom_initial_inventory` | the warehouses hold the given initial inventories | deleted | §5.8 (removed parameters) |

The three pinned transfers keep their times: 20.976315789473684, 20.976315789473684 and 59.7914673046252 on `vehicle-0`,
`vehicle-1` and `vehicle-0`, final levels 95.0 and 75.0 (threshold 0.6; the gate of part B, with 0.2, keeps 35.0 and 75.0).

#### Users switched to `_legacy_simple_system` (the name only, nothing else changed)

`tests/layout/test_builders.py`, `test_environment_layout.py`, `test_facility_placement.py`, `test_handles_only.py` (the
import and the call; the expected message `build_simple_system(nodes=...)` is the shared helper's and is unchanged),
`test_vehicle_size.py`; `tests/intralogistics/test_collectors.py`, `test_collectors_parity.py`, `test_entities.py`,
`test_fleet_events.py`, `test_integration.py`, `test_logging.py`, `test_route_search.py`, `test_run_failures.py`,
`test_traffic.py`, `test_traffic_scenarios.py`, `test_travel_motion.py`; the examples `intralogistics_simple.py`,
`layout_intralogistics.py` and `studio_recording.py`; `benchmarks/layout_acceptance.py`. (`test_coordinator.py` has a
helper of its own named `_build_simple_system` and does not use the builder.) No number, time or pinned value in these
files changed: the diff of each is the import and the name (and the name in comments and docstrings), checked by
`git diff` of the files.

#### Docs blocks changed

- `docs/examples/intralogistics.md`: the `{ .run }` block that embeds `examples/intralogistics_simple.py` follows the
  script (import and call of `_legacy_simple_system`); `tests/test_docs_run_blocks.py` passes.
- `docs/guides/layout.md`: the lattice block restated on `SimpleSystem` (`system.source`, `system.fleet`,
  `system.transfer()`, `source_capacity=10`), run and checked; the paragraph "Builders, fleets and traffic" says it
  returns a `SimpleSystem`.
- `docs/api/intralogistics.md`: `SimpleSystem` is listed beside `build_simple_system`.
- Left for Tasks 16 and 18 (they describe the old API and are not run as blocks): `docs/guides/events-and-traces.md`,
  `docs/api/layout.md`, `docs/tutorials/building-an-agv-system.md`, `skills/simulatte-intralogistics/`, `CHANGELOG.md`.

### Task 13: travel, routing and traffic tests on the new layer (W30, §9)

#### A rest move that gives up at once is not sent again at the same instant

Before the migration, a fix in a commit of its own (stage 2 result, ruling 30 and "Plan 1c, Task 13"): a rest move
whose first claim was given up ended where it started, the vehicle was idle again, and the stock rest slots sent the
same move again at the same instant until `settle_limit` failed the run as `stalled`. The executor now keeps how a
vehicle's last move ended, read through a new query, `MissionExecutor.move_returned`, `Fleet.move_returned` and
`View.move_returned`: the purpose of the last move when it ended at the current time without leaving its node, where the
vehicle still stands; None otherwise, for a move cut short by a mission or a charge, and once another move is sent.
`StayInPlace` and `NearestParking` skip a vehicle whose rest move returned so at this instant. When it must move it
counts as one without a target, so their `Wait(now + retry_after)` brings it back while some vehicle is busy outside a
wait, and they answer None otherwise (it then stays until a later `VEHICLE_IDLE` or `PLACE_FREED`, as a vehicle without
a target does under stage 2 ruling 23); when it need not move it stays where it is.

**Controller ruling (Task 13, fix round 1), for Davide's confirmation:** the round's rule `stay_on_service_node` (at the
end of the round and for `Stay`) does not fail a vehicle whose last rest move ended at this instant without leaving its
node (`view.move_returned(agv) == "rest"`). This amends design §5.4 / W56 (no vehicle rests on a service node) for that
one instant, as the same class as ruling 23's "no target" exception: the vehicle is waiting to move, not resting by
choice. Without it the skip turns the stall into `invalid_decision` on a real path (the review restored the rule and got
`invalid_decision` at 2.0 in the head-on world below). A later instant applies the rule again; a vehicle left on a
service node for good is one that the stock `StayInPlace` already left there under ruling 23 (nothing busy).

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/intralogistics/test_view.py::test_the_view_exposes_queries_only` | `QUERIES` holds 24 names | 25: `move_returned` added | the view's new query of this fix |

New tests in `tests/intralogistics/test_stock_slots.py`:

- `test_a_rest_move_that_gives_up_at_once_is_not_sent_again_at_the_same_instant` (`NearestParking`, one `agv.routed`
  of reason `rest` at 0, no failure, the vehicle idle where it started; `move_returned` is `"rest"` at 0, None at 1.0);
- `test_a_vehicle_on_a_service_node_whose_rest_move_gives_up_at_once_is_moved_later` (`StayInPlace` and
  `NearestParking`: routes of reason `rest` at 0.0 and 1.0, one `Wait` until 1.0, the vehicle parked off the service
  node);
- `test_a_vehicle_whose_rest_move_gives_up_at_once_with_nothing_busy_stays_on_the_service_node` (both slots: no `Wait`,
  last answer None, the run returns at 0 with the vehicle on `WH_B_IN`; `Stay` legal at 0, refused with
  `stay_on_service_node` at 1.0);
- `test_move_returned_answers_none_for_a_move_cut_short_and_after_another_move` (a move cut short by a mission; a second
  move sent at the same instant, then cut short);
- `test_a_rest_move_given_up_in_a_head_on_wait_is_not_sent_again_at_that_instant` (the review's real-path world:
  `ReservationController` with `StandardTrafficPolicy(max_resolutions=0)`; without the fix `stalled` at 2.0 with 1001
  rest routes; with it routes `rest` 0.0, `make_way` 2.0, `rest` 6.5 and the run returns at 28.36).

No other expected value changes and no test is deleted. Left as follow-ups (review Minors 6 and 8):
`Coordinator.make_way` keeps its own `_returned` map rather than reading `fleet.move_returned(agv) == "make_way"`; each
retry is a full send, a move's give-ups are not counted against `max_give_ups`, and `_resolutions[(agv, goal)]`
persists (`travel.py`).

#### Part 2: `traffic_support.py` and the travel, motion and routing modules

Base `dde21dcb`. Each module was classified here before it was edited, then run alone; the number literals of each
were diffed against the base after the edit (`git diff dde21dcb -- <file> | grep -E '^[-+].*[0-9]'`), with the result
written under the module.

**`tests/intralogistics/traffic_support.py`.** `world()` builds one `Fleet` of the given vehicles, of one `AGVType`
(it always was one type object, `kind`); `make_way=True` adds a `Coordinator` with an empty `Controller()`, and without
it the fleet has no coordinator, so `Fleet.make_way` refuses every request as `StillFleet` did; `StillFleet` goes.
`TravelWorld.go` calls `fleet.executor.travels.travel`. `world()` sets `fleet.executor.may_give_up` to 0.18.0's rule
(`traffic_support.may_give_up`, `not agv.loaded`), said in its docstring: `MissionExecutor.may_give_up` lets only a
mission or a move give up, and these modules drive travels directly. `claimed_again_twice` takes the builder of its
world (`make=`). Legacy helpers kept for modules outside this part, each removed when its module migrates and with the
old layer in Task 18: `LegacyStillFleet` (imported as `StillFleet` by `test_capacities_and_counters.py` and
`test_coordinator.py`, `test_idle_power.py`, `tests/layout/test_traffic_fields.py`), `legacy_world` with
`LegacyTravelWorld` (imported as `world` by `test_idle_traffic.py`, which used `test_travel`'s re-export) and
`legacy_claimed_again_twice` (imported as `claimed_again_twice` by `test_random_worlds.py`, whose monitor patches
`FleetCoordinator._executor`). Those five modules changed in their imports only.

**`tests/intralogistics/test_travel.py`** (66 tests; classification written before the file was edited):

| Tests | Class |
|---|---|
| every test on `world()` (`TravelWorld`), `standard_target`, `claimed_again_twice` and the helpers of this file, 59 tests | kept as is: they run on the migrated `world()` (one `Fleet`, travels driven through `fleet.executor.travels`) with their times unchanged; the four that read `fleet._executor` (`test_goal_equal_to_current_node_arrives_without_events`, `test_resolutions_count_until_arrival_at_the_goal`, `test_a_trip_stopped_before_departing_keeps_what_the_body_still_overlaps`, `test_a_reroute_asked_of_an_agv_on_its_goal_ends_the_travel_as_arrived`) read `fleet.executor.travels`, the same `TravelExecutor` |
| `test_an_idle_holder_in_the_state_is_asked_to_make_way` | kept as is: `make_way=True` is a `Coordinator` with `Controller()`, whose `make_way` keeps 0.18.0's rules; times unchanged |
| `test_no_route` (two cases) | kept, on a `Fleet` (and a subclass of it): the log component becomes `MissionExecutor`, the travel host's type (it was the host `FleetCoordinator`, also for a subclass) |
| `test_coordinator_defaults`, `test_coordinator_registers_with_a_reservation_controller` | kept, on `Fleet`: the defaults and the refusal of a vehicle without a length; `fleet.clear_service_nodes` is no longer asserted (removed with `clear_service_nodes`, design §5.8) |
| `test_no_route_fails_the_order_after_returning_the_cargo` | mission-level, restated: an order whose travel finds no route no longer fails after returning its cargo (load recovery removed, design §5.3 and W42: a fleet validates the routes of a mission, and a router that then finds none raises `ValueError`); the scenario (two buffers on unconnected nodes, pick and put 1.0, the vehicle at the origin) now asserts that `fleet.assign` refuses with `unreachable`, changing nothing |

Changes in `test_travel.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| `test_no_route` (both cases) | log component `FleetCoordinator`, for the coordinator and a subclass of it | `MissionExecutor`, for a `Fleet` and a subclass of it | the travel host is the fleet's `MissionExecutor` (design §5.3); its type names the component |
| `test_coordinator_defaults` | asserts `fleet.clear_service_nodes is True` and `fleet._executor` | the assertion on `clear_service_nodes` dropped; `fleet.executor.travels` | `clear_service_nodes` removed (design §5.8); the travel executor is the executor's `travels` |
| `test_no_route_fails_the_order_after_returning_the_cargo`, renamed `test_no_route_is_refused_when_the_mission_is_assigned` | the order is `FAILED` (`travel_failed`) after the cargo went back; the origin holds 5 | `fleet.assign` raises `InvalidDecision("unreachable")`; no mission, the pallet stays at the source, no event | load recovery removed and routes validated by the fleet (design §5.3, W42) |

The standard-search tests pass the fleet's `executor` (the `TravelHost`) to `standard_target`; `star` takes the builder
of its world (`make=`). Number literals: the diff against the base changes no expected time; the only numbers removed
are the restated test's warehouse inventory (5), slots (1) and order quantity (2), and its pick and put times (1.0)
are kept on the buffers.

Temporary imports, removed by the migration of each module below in this part: `test_stop_requests.py`,
`test_idle_search_oracle.py` (with `star(..., make=world)`), `test_routing.py` and `test_vehicle_states.py` import
`legacy_world` (and `LegacyTravelWorld`) as `world` (and `World`) in the commit of `test_travel.py`, and
`traffic_support.StillFleet` stays a temporary alias of `LegacyStillFleet` until the modules of this part that build
it are migrated.

**`tests/intralogistics/test_travel_motion.py`** (classification written before the file was edited):

| Tests | Class |
|---|---|
| every test on `world()` and the helpers of this file and `test_travel.py`, including `test_a_moving_agv_blocked_by_an_idle_one_stops_at_its_horizon_and_the_idle_one_makes_way` (`make_way=True`: the coordinator's `make_way`) | kept as is, times unchanged |
| `test_lone_agv_matches_free_flow[builder_line]` (`builder_line_arrivals`) | moved to buffers with times unchanged: the new `build_simple_system` (the same five-node line, one vehicle of length 1.0) and travels through `system.fleet.executor.travels`; the arrivals under both controllers are compared as before |
| `test_the_lookahead_margin_is_a_coordinator_option` | kept, on `Fleet` (the option, its default and the refusal of a negative, infinite or NaN margin); each fleet has one vehicle, so W29 needs no change |

Result: 42 passed. Number literals: no expected time changed (the diff touches the builder's call and the fleet's
constructor only). The arrivals of `builder_line_arrivals` were also compared with the old builder's, run once from a
script with `_legacy_simple_system`: equal under both controllers (10 arrivals each). No expectation changed.

**`tests/intralogistics/test_motion.py`** (classification written before the file was edited):

| Tests | Class |
|---|---|
| `test_trapezoidal_motion_integrates_to_travel_time` (4 cases), `test_motion_reuses_the_factors_of_travel_time`, `test_motion_edge_cases` | kept as is (profiles only) |
| `test_move_started_after_the_claim_is_granted`, `test_a_shared_profile_describes_each_run_with_the_limits_sampled_at_its_start` | kept as is: a `Fleet` without a coordinator in place of `StillFleet`, travels through `fleet.executor.travels`; the two vehicles already share one type object (W29) |
| `test_move_events_carry_the_segment`, `test_stalled_segment_ends_at_infinity` | moved to buffers with times unchanged: a source buffer on `OUT` and a sink buffer on `IN` (pick and put 1.0, as the warehouses), the order a transport request at time 0 served by a coordinator with `NearestIdle` dispatch |
| `test_interrupted_move_ends_at_the_next_node` (3 causes) | restated at travel level, times unchanged: the unloaded travel `C1 -> OUT` of the vehicle (the first leg of the old order's mission) interrupted at 2.0 with the cause; the event at 4.5 on `OUT` with the reason is asserted as before. Deleted: the end of the order (`CANCELLED` for `cancelled`, `COMPLETED` after a requeue otherwise), since no command interrupts a started mission (design §5.4) |
| `test_a_cancelled_loaded_order_stops_at_the_first_feasible_node_and_the_energy_is_that_of_the_arcs_covered` (2 controllers) | restated at travel level, times and energies unchanged: the loaded travel `N0 -> N6` from 2.0 (when the order's loaded travel started) interrupted at 14.0 rests at `N3` with 995, 990 and 985 on `N1` to `N3`. Deleted: the cargo carried back (980, 975, 970 on the way to `N0`), the order `CANCELLED` and the origin's stock of 100, since no command interrupts a started mission (design §5.4) and load recovery is removed (§5.8) |

Changes in `test_motion.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| `test_interrupted_move_ends_at_the_next_node` (3 causes) | after the stop: the order `CANCELLED` and the vehicle idle (`cancelled`), or the order `COMPLETED` after a requeue (`breakdown`, None) | the travel's process caught the cause and the vehicle is idle on `OUT`; the event at 4.5 on `OUT` with its reason unchanged | no command interrupts a started mission (design §5.4) |
| `test_a_cancelled_loaded_order_stops_at_the_first_feasible_node_and_the_energy_is_that_of_the_arcs_covered`, renamed `test_a_loaded_travel_stopped_rests_at_the_first_feasible_node_and_the_energy_is_that_of_the_arcs_covered` (2 controllers) | after the stop on `N3` (995, 990, 985): the cargo carried back (980, 975, 970 on `N2`, `N1`, `N0`), the vehicle idle on `N0` with 970, the order `CANCELLED`, the origin's stock 100 | the stop on `N3` with 995, 990, 985 unchanged; the vehicle idle on `N3` with 985 | no command interrupts a started mission (design §5.4) and load recovery is removed (§5.8). The loaded travel's start at 2.0 is now given (the travel starts at the time the order's loaded travel started) rather than produced by the pick-up and load, so `started[0].t == 2.0` checks the test's own timeout (`c6b7aaaa`) |

Result: 15 passed. Number literals: no expected time changed; the numbers removed are those of the deleted assertions
above and of the warehouses (slots 2, stock 100 and 0, quantity 10), and the buffers keep the pick and put times 1.0.
`test_move_events_carry_the_segment` keeps every value, the deltas of the `agv.move_ended` at 4.5 included.

**`tests/intralogistics/test_motion_piecewise.py`**: every test kept as is; the module reads the kinematics, the
motion fraction and the committed fixture only, and builds no fleet. Not edited (no diff); it passes alone.

**`tests/intralogistics/test_stop_requests.py`** (classification written before the file was edited):

| Tests | Class |
|---|---|
| every test on `world()` (41 of the 45 collected cases, the battery and limits tests included) | kept as is, times unchanged: back on the migrated `world()` from the temporary `legacy_world`; the two that read `fleet._executor` read `fleet.executor.travels` |
| `test_a_cancelled_mission_recovers_after_a_stop_at_the_first_feasible_node` (2 controllers x loaded or not) | restated at travel level, times unchanged, as `test_a_stopped_travel_of_a_mission_rests_at_the_first_feasible_node`: the travel of the old mission that the cancel stopped (loaded `N0 -> N6` from 2.0, after the pick-up and the load; unloaded `N6 -> N0` from 0.0), stopped at `t0 + 12.0`, rests at `N3` at `t0 + 7.604166666666667 + 6.666666666666667 + 7.604166666666667` with the reason `cancelled`, idle and with a battery below 1000. Deleted: the order `CANCELLED`, the cargo back at the origin (stock 100), since no command interrupts a started mission (design §5.4) and load recovery is removed (§5.8) |

Changes in `test_stop_requests.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| `test_a_cancelled_mission_recovers_after_a_stop_at_the_first_feasible_node`, renamed `test_a_stopped_travel_of_a_mission_rests_at_the_first_feasible_node` (4 cases) | after the stop: the order `CANCELLED`, the vehicle idle without cargo, the origin's stock 100 | the travel's process caught `cancelled`; the vehicle idle on `N3`; the start time, the stop node, the reason, the stop time and the drained battery unchanged. The travel's process waits `t0` itself before it starts, so `moves[0].t == t0` checks the test's own timeout, where 0.18.0's start at 2.0 came from the pick-up and the load (`d59b721a`; added at Task 20) | no command interrupts a started mission (design §5.4); load recovery removed (§5.8) |

Result: 45 passed. Number literals: no expected time changed; the numbers removed are the warehouses' (slots 2, stock
100 and 0), the SKU's weight 5.0 and the order's quantity 10 (the speed profile reads no load, so the times do not
depend on them); `t0 + 12.0` is still the instant of the stop request.

**`tests/intralogistics/test_turning.py`**: every test kept as is. The module builds its worlds with `world()` (through
`test_travel`'s import) and drives travels with `TravelWorld.go`, so it runs on one `Fleet` per world since the
commit of `traffic_support.py`; each world gives all its vehicles one type object (W29). Not edited (no diff); it
passes alone (47 cases), with every expected time as it was.

**`tests/intralogistics/test_routing.py`** (classification written before the file was edited):

| Tests | Class |
|---|---|
| every test on `world()` (back from the temporary `legacy_world`), on routers and views alone, and the `CongestionAwareRouter` tests | kept as is, times and costs unchanged |
| `congested_run` and its three tests (the digest across hash seeds, the reads of the view, the replay and the invariants) | kept: a `Fleet` without a coordinator in place of `StillFleet`, one `AGVType` object shared by the three vehicles (W29: each was built apart by `vehicle()`, with equal values); the digest is compared between runs of the same code and pinned nowhere |

Result: 136 passed. Number literals: the diff against the base has none (it changes imports and the fleet of
`congested_run`). No expectation changed.

**`tests/intralogistics/test_route_search.py`** (classification written before the file was edited): every test kept as
is (routers, views and stores; `random_worlds.world_spec` and `graph_of` only draw graphs). The one builder user,
`test_a_parallel_runner_takes_a_builder_that_carries_a_used_router` (`build_with_router`), moves from
`_legacy_simple_system` to the new `build_simple_system` with the same `router` argument; its expectation (`[1, 1]`
from two runs to 50.0) is unchanged.

Result: 869 passed. Number literals: the diff has none. No expectation changed.

**`tests/intralogistics/route_oracle.py` and `test_route_oracle.py`**: every test kept as is, not edited (no diff). The
oracle is a frozen copy of the route searches and reads no fleet; `CheckingRouter` wraps a router; the world runs
(`checked_worlds`, `TestWorlds`) go through `random_worlds.run_world` with `random_worlds.make_router` replaced, so
they move to the new layer with `random_worlds.py` in part 4 of this task, which must keep `make_router` as the hook
`checked_worlds` replaces. Both pass alone.

**`tests/intralogistics/idle_search_oracle.py` and `test_idle_search_oracle.py`** (classification written before the
files were edited):

| Part | Class |
|---|---|
| `idle_search_oracle.oracle_standard_target` and `oracle_check_route` | kept, every rule as frozen; one change of the host's interface, not of `travel.py`: the read of the vehicle's node, `fleet._require_current_node(agv)`, becomes a copy of that method in the module (`_require_current_node`, the same `RuntimeError` and message), since the new host, `MissionExecutor`, has no such method; the annotations name a `TravelHost`. Both hosts (`MissionExecutor` and the 0.18.0 `FleetCoordinator` of the random worlds) are answered alike |
| `CheckedSearches`, `controller_state`, `checked_idle_worlds` | kept as is; they read the host's `env`, `router`, `traffic_controller` and `graph`, which both hosts have |
| the scenes on `world()` (`fan_world`, `row_world`, `star`, `world`): `TestCheckedSearches`, most of `TestScenes`, `TestRouters` and `TestUserCallables` | kept as is, the expected node of each unchanged: back on the migrated `world()` from the temporary `legacy_world`, and the host passed to the searches is the fleet's `executor` (the `TravelHost`; it was the coordinator) |
| the scenes on `test_idle_traffic.mission_world` (`test_a_parking_node_dearer_than_a_plain_node_wins`, `test_roomy_looks_at_service_nodes_with_room`, `test_roomy_may_arrive_over_a_segment_a_pending_claim_names` and the parking test of `TestUserCallables`) | not edited: `mission_world` is migrated with `test_idle_traffic.py` in part 3, which passes its host then |
| the random-world runs (`checked_idle_worlds`, `run_world`) and `test_it_reaches_every_binding_of_the_library_and_restores_them` | not edited: the worlds move with `random_worlds.py` in part 4; the bindings stay those of `fleet.py` and `travel.py` until Task 18 removes the old layer (the coordinator calls the search through `travel`'s module attribute, which the wrapper replaces) |

Result: 142 passed. Number literals: no changed line of either file holds one; no expected node, count or time
changed.

**`tests/intralogistics/test_wait_route_state.py`** (classification written before the file was edited):

| Tests | Class |
|---|---|
| every test on `world()` and the helpers of `test_travel.py` | kept as is, times and values unchanged |
| `test_a_seek_inside_a_wait_reads_it_from_the_trace`, and `corridor_run` with `test_the_wait_and_the_route_are_kept_without_subscribers` | kept as is: a `Fleet` without a coordinator in place of `StillFleet`, travels through `fleet.executor.travels`, and one `AGVType` object shared by L and F (W29: each was built apart by `vehicle(length=2.0)`, with equal values) |

Result: 22 passed. Number literals: the only ones in the diff are the length 2.0 of the shared type, moved from the two
constructors to `kind`; no expected time or value changed.

**`tests/intralogistics/test_resource_events.py`** (classification written before the file was edited):

| Tests | Class |
|---|---|
| `test_node_capacity_two_reservations` | kept as is, times unchanged: a `Fleet` without a coordinator in place of `StillFleet`, travels through `fleet.executor.travels`; one `AGVType` object for A, B and C (W29: each was built apart by `_sized(0.0)`, with equal values) |
| `test_free_traffic_multiple_agvs_on_node` | moved to buffers, mission-level (it pins no time): a source buffer on `OUT` and a plain buffer `WH-B` on `IN` (pick and put 1.0), three requests at time 0 served by a coordinator with `NearestIdle`; the three vehicles share one type (W29, built apart by `_agv_type()`); the count delivered is read from `WH-B`'s pallets (3) where it was its inventory (3.0) |
| `test_a_blocked_travel_waits_and_reports_the_idle_blocker` | moved to buffers with times unchanged: a source on `START` and a sink on `END` (pick and put 1.0), the order a request at time 0 served by `NearestIdle` (the traveler, as before); the run still ends at 32.0 with the wait at 2.0 and the stuck report at 32.0 against the idle blocker; the order's `IN_TRANSIT` becomes the traveler's mission in `loaded_travel`; one type for both vehicles (W29) |
| the warehouse tests (`test_inventory_levels_replay`, `test_slot_request_withdrawn_while_waiting_emits_nothing`, `test_container_built_like_simpy_reports_nothing`) | kept as is: they test the `Warehouse` class and its events, which exist until Task 18 removes them with the class (design §5.8); Task 18 deletes these three tests with it |
| the charging and parking tests, `test_charging_interruption_replays_resource_cleanup` | kept as is (stations and areas alone, no fleet) |
| `test_replay_equals_live_full_registry_fleet_example[advanced_example]` | kept as is: it runs `examples/intralogistics_advanced.py`, which Task 16 rewrites |
| `test_replay_equals_live_full_registry_fleet_example[congested]` (`_run_congested`) | mission-level, restated on the new layer (it pins no time; its point is the full replay of every entity after every event of a busy run): the same grid, node capacity 2, vehicle type, four vehicles and starting nodes, requests drawn from the same distributions with the same stream (seed 7), not at the same instants: 0.18.0's order process shared the stream with the disruption and parking processes, which are removed, so the instants differ from the second order on (0.18.0: 4.943, 12.871, 16.386; now: 4.943, 8.233, 14.729; corrected at Task 20); `SRC` a source (capacity 12), `SNK` a sink (capacity 1), `BUF` a plain buffer with 4 pallets (capacity 8), pick 4.0 and put 3.0; `PLUG` and `SWAP` the fleet's stations and `LOT` its parking area, decided by a coordinator with `NearestIdle`, `ThresholdThenFull(0.4)` and `NearestParking`. Deleted, with the design item: the replenishment policy (§5.8), the cancel of an order after it was dispatched (a cancel applies to an open request only; no command interrupts a started mission, §5.4) and the random breakdowns of missions (§5.4), the swaps through `on_low_battery` (a hook, §5.8; battery swap is a non-goal of the fleet layer, §1.3) and the vehicles parked from outside the fleet (`area.enter` and `leave` by the test; the fleet's rest slot parks them now). The expected event types lose `warehouse.*`, `order.status_changed` and `charging.pool_changed` (removed with those behaviours) and `agv.move_interrupted` if no rest move is cut short, and gain `pallet.moved`, `mission.concluded` and `request.closed` |

Changes in `test_resource_events.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| `test_free_traffic_multiple_agvs_on_node` | `WH-B`'s inventory of `SKU-A` is 3.0 | `WH-B` holds 3 pallets | the warehouse and its inventory are removed (design §5.8); a plain buffer holds the pallets delivered |
| `test_a_blocked_travel_waits_and_reports_the_idle_blocker` | the order is `IN_TRANSIT` at the end | the traveler's mission is in `loaded_travel` | orders removed (§5.8); 32.0, 2.0 and the stuck report unchanged |
| `test_replay_equals_live_full_registry_fleet_example[congested]` | the expected event types include `warehouse.inventory_changed`, `warehouse.slot_changed`, `order.status_changed` and `charging.pool_changed` | they include `pallet.moved`, `mission.concluded` and `request.closed` instead (with the traffic, parking, charging and `agv.move_interrupted` types as before) | the scenario restated on the new layer as classified above. One change of placement: `LOT` stands on `N02`, not on `PLUG`'s node `N12`, since a parking node that is a service node is no rest target (W56, the fix `e9fad9e0`) and the run would otherwise park nothing. The run (until 1000, seed 11, `random.Random(7)`) has 1,716 events, 48 requests opened, 22 missions concluded, 4 charges, 10 parkings, 23 traffic waits and one rest move cut short |

Result: 18 passed. Number literals: the diff changes no expected time; the numbers changed are the warehouses'
(slots, stocks) replaced by the buffers' capacities, the shared types' lengths moved to `kind`, the parking area's
node, and the draws of the removed processes (breakdowns every 15 to 30, parking visits of 5 and 1 to 4).

**`tests/intralogistics/test_vehicle_states.py`** (classification written before the file was edited):

| Tests | Class |
|---|---|
| `test_the_vehicle_states_are_the_eight_of_the_design`, `test_utilization_counts_the_five_busy_states`, `test_the_executor_reads_its_host_only`, the minimal-host tests (`test_a_minimal_host_drives_a_travel_with_todays_arrival_times`, `test_a_travel_through_lanes_is_not_supported_yet`, `test_a_travel_of_a_vehicle_without_a_node_raises`) | kept as is |
| `test_a_traffic_wait_is_spent_in_traffic_wait_and_the_travel_state_comes_back_after_it`, `test_an_interrupt_during_a_wait_restores_the_travel_state_before_move_interrupted` | kept as is, times unchanged: back on the migrated `world()` from the temporary `legacy_world` |
| `test_a_travel_that_gives_up_asks_the_host_with_the_policys_delay` | kept as is: the host whose `may_give_up` and `give_ups` are replaced is the fleet's `executor` |
| `test_a_travel_reads_the_cargo_only_through_load_weight_and_loaded` | kept as is: `current_load` is not needed (the old layer is not involved), so the vehicle's empty cargo is read as `agv.pallet is None`, and the check that `travel.py` never reads `current_load` also covers `pallet` |
| `test_a_recharge_under_the_old_coordinator_waits_in_charging_wait_and_charges_in_charging` | mission-level, restated as `test_a_recharge_waits_in_charging_wait_and_charges_in_charging`: the two charges are `fleet.charge` commands at time 0 (the test drove the coordinator's `_charge_agv` directly), under a coordinator whose only slot is `StayInPlace`. A charged vehicle holds the station's place until it leaves its node (W48, W55), so the rest slot moves A off at 50, which frees the place for B at 50, as the slot freed at A's charge end before; every duration and B's first three state changes keep their times. B is moved off at 100 too, so the run ends after its move |
| `test_the_coordinator_is_the_host_of_its_travels` | kept, restated as `test_the_mission_executor_is_the_host_of_its_fleets_travels` on a `Fleet` built directly (the real host, not `world()`'s rule): its `executor` is the `TravelHost`, the travel executor's `host` and component (`MissionExecutor`) |

Changes in `test_vehicle_states.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| `test_a_recharge_under_the_old_coordinator_waits_in_charging_wait_and_charges_in_charging`, renamed `test_a_recharge_waits_in_charging_wait_and_charges_in_charging` | B's state changes are exactly `(0, IDLE, CHARGING_WAIT)`, `(50, CHARGING_WAIT, CHARGING)`, `(100, CHARGING, IDLE)`; the run ends at 100.0 | those three come first, unchanged; then each vehicle's rest move off the station's node (`agv.routed` of reason `rest` at 50 for A and 100 for B), so the run ends at 108.54166666666667 (one 10 m arc), which the test pins only as `env.now > 100.0`, with B's first three state changes and not the later ones (`af46d3f2`; corrected at Task 20); every duration (A 0 and 50, B 50 and 50) unchanged | a charged vehicle holds the station's place until it leaves its node (W48, W55), so the place is freed by A's rest move at 50 instead of at A's charge end at 50 |
| `test_the_coordinator_is_the_host_of_its_travels`, renamed `test_the_mission_executor_is_the_host_of_its_fleets_travels` | the coordinator is the host; `may_give_up(agv, 1.0)` is True | the fleet's `MissionExecutor` is the host (`travels.host`, component `MissionExecutor`); `may_give_up(agv, 1.0)` is False | design §5.3 (the executor is the travel host); `MissionExecutor.may_give_up` lets only a mission or a move give up (W28), and the vehicle has neither |
| `test_a_travel_reads_the_cargo_only_through_load_weight_and_loaded` | `agv.current_load is None`; `travel.py` reads no `current_load` | `agv.pallet is None`; `travel.py` reads neither `current_load` nor `pallet` | the cargo of the new layer is a pallet (design §5.1); `current_load` was not needed for this test |

Result: 14 passed. Number literals: the diff changes no expected time; the end of run 100.0 becomes `> 100.0` with the
cause above, and the values 50.0 and 100.0 of the durations and of B's state changes are as they were.

**`tests/intralogistics/test_run_failures.py`** (classification written before the file was edited):

| Tests | Class |
|---|---|
| every test on `world()` (battery, idle power, turns, stalls, deadlocks, the failure instant) | kept as is, each failure's kind and instant unchanged; they run on the migrated `world()` since the commit of `traffic_support.py` |
| `test_the_builders_vehicle_at_rest_with_an_empty_battery_fails_the_run` (2 controllers) | moved to buffers with times unchanged: the new `build_simple_system` (one vehicle, battery 25, length 1.0) and two `system.transfer()` at time 0. The failure keeps its kind, instant (22.8) and detail (level 0, needed 5, arc `WH_B_IN->N3`, route `WH_B_IN, N3, N2`): the vehicle that the first delivery leaves empty on `WH_B_IN` is sent to charge at `CS-CENTER` by the builder's `ThresholdThenFull`, as the old coordinator sent it; the first order's `COMPLETED` becomes the first request's mission concluded, and the second request is still open |
| `test_a_failed_mission_leaves_everything_as_it_was_and_run_failed_is_the_last_event` | moved to buffers with times unchanged, on `world()`: `lane` with a source buffer on `D` and a sink buffer on `S` (pick and put 1.0, as `mission_world`'s warehouses), the order a `fleet.assign` command at time 0 (the old order was dispatched at once). The failure keeps its kind and its instant, 50.479166666666664 (measured on the old test, now pinned), with the arc `D->M`; the order's `IN_TRANSIT`, `assigned_agv` and `agv.order` become the mission in `loaded_travel`, the fleet's current mission of A, and the pallet on A |

Changes in `test_run_failures.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| `test_the_builders_vehicle_at_rest_with_an_empty_battery_fails_the_run` | the first order is `COMPLETED` | the first request's mission is concluded and the second request open | orders removed (§5.8); the failure's kind, instant 22.8 and detail unchanged (the diagnosis's `purpose`, not asserted, is now `charging` where it was `travel`: the charge is the charging slot's, design §5.4) |
| `test_a_failed_mission_leaves_everything_as_it_was_and_run_failed_is_the_last_event` | the order `IN_TRANSIT`, assigned to A, A's order | the mission `loaded_travel`, A's current mission, its pallet on A; the instant 50.479166666666664 and the arc `D->M` now asserted | orders removed (§5.8); no instant moved |

No failure instant moved. Result: 28 passed. Number literals: the diff changes none of the existing ones; it adds the
buffers' capacities (4, the warehouses' slots) and times (1.0, unchanged) and the pinned instant 50.479166666666664.
`test_run_failures.py` no longer imports `mission_world`.

Closing part 2: every temporary import named under `test_travel.py` was removed by its module's migration, and the
temporary alias `traffic_support.StillFleet` is removed; the legacy helpers named under `traffic_support.py` stay for
the modules of parts 3 and 4 and of Tasks 14 and 15. `test_capacities_and_counters.py` (part 3) builds three worlds
with `world()` and runs them unchanged on one `Fleet` since the commit of `traffic_support.py` (no edit there beyond
the import of `LegacyStillFleet`); part 3 classifies them.

#### Part 3: the traffic modules

Base `99e3cfa8`. Each module was classified here before it was edited, then run alone; the number literals of each
were diffed against the base after the edit (`git diff 99e3cfa8 -- <file> | grep -E '^[-+].*[0-9]'`), with the result
written under the module.

**`traffic_support.world()` asks the library whether a mission or a move may give up** (from the review of part 2,
in a commit of its own). Part 2 replaced `fleet.executor.may_give_up` by 0.18.0's rule for every travel of the fleet,
missions included, so a mission on `world()` whose unloaded travel gave up raised `RuntimeError` (the executor's retry
delay, kept by `MissionExecutor.may_give_up`, was never stored). `traffic_support.may_give_up(fleet)` now answers with
the library's own rule for a vehicle with a mission or a move in progress (`fleet.executor.busy`) and with 0.18.0's
rule (`not agv.loaded`) otherwise, for the travels driven directly by `TravelWorld.go`. Three tests need that raw-travel
answer: `test_travel.py::test_hooks_of_a_waiting_travel`, `test_wait_route_state.py::test_every_end_of_a_wait_clears_it[gave_up]`
and `test_wait_route_state.py::test_giving_up_clears_the_route_at_the_next_state_change`. New test:
`test_traffic_termination.py::test_a_mission_on_world_whose_unloaded_travel_gives_up_restarts_after_its_delay` (A gives
up at 0.0 behind the idle B with a delay of 5.0, starts again at 5.0 and concludes; before the fix, `RuntimeError`). No
expectation of an existing test changes; the part-2 modules and every other user of `world()` pass.

**`tests/intralogistics/test_reservation.py`** (79 tests, 87 cases; classification written before the module was
looked at for edits): every test kept as is. The module builds no fleet: its stand-ins (`SimpleNamespace` with
`vehicles`, `parking_areas`, `charging_stations` and `graph`) carry what `ReservationController.register_fleet` and the
network's build read of a fleet, which `Fleet` has under the same names. Not edited (no diff); it passes alone.

**`tests/intralogistics/test_deadlock.py`** (80 tests, 91 cases; classification written before the file was edited):

| Tests | Class |
|---|---|
| every test | kept as is: `StubFleet`, the stand-in fleet whose `make_way` records and accepts or refuses, takes the state schema, `snapshot` and `_count_traffic` of `Fleet` in place of `FleetCoordinator`'s (the same `FLEET_STATE`; the same snapshot for a fleet with no pending order, `pending: []`, which a `Fleet` always has) and holds its vehicles as `vehicles`, `Fleet`'s attribute, in place of `fleet` and the coordinator's `vehicles` property. Nothing a test asserts changes |

Result: 91 passed (with `test_capacities_and_counters.py`, which uses its `world`, 104). Number literals: the only
changed lines with a digit are the docstring's "§6.6"; no expectation changed.

**`tests/intralogistics/test_traffic.py`** (16 tests, 28 cases; classification written before the file was edited):

| Tests | Class |
|---|---|
| `TestGiveUp`, and every test of `TestFreeFlowController` on the controller alone or on stand-in fleets | kept as is |
| `test_built_systems_of_two_environments_cannot_share_one_controller` | kept: the new `build_simple_system` in place of `_legacy_simple_system`, the same refusal (`another environment's layout`) |
| `test_two_fleets_on_one_graph_share_one_controller` | kept: two `Fleet`s of one vehicle each (W29 needs no change), travels through `fleet.executor.travels`; both arrive, as before |
| `test_a_layout_fleet_registers_with_its_pending_graph` | kept: two empty `Fleet`s on the layout's graph reference; the view's graph is the canonical one, as before |

Result: 28 passed. Number literals: the only changed line with a digit is the travel call's index `vehicles[0]`
(was `fleet[0]`); no expectation changed.

**`tests/intralogistics/test_idle_traffic.py`** (70 tests, 84 cases; classification written before the file was
edited). The module moves from `legacy_world` to the migrated `world()` (one `Fleet`; `make_way=True` adds a
`Coordinator` with `Controller()`), and `mission_world` is rebuilt on the new layer: one `Fleet` under one
`Coordinator`, a source `Buffer` (capacity 4, pick 1.0) for each origin and a sink `Buffer` (capacity 4, put 1.0) for
each destination of the old warehouses (`WH-*`, `n_slots=4`, pick and put 1.0), an order a transport request at the
same time, dispatch `NearestIdle`. Clearing becomes the rest slot: `StayInPlace` for the worlds with the default
`clear_service_nodes=True` and orders, no rest slot for the worlds built with `clear_service_nodes=False` (a vehicle
may then stay on a service node) and for the worlds without orders (0.18.0 cleared only after a mission, while the
stock slots examine every vehicle that must move, stage 2 ruling 23); the repositioning policies become rest slots
(`NearestParkingPolicy` -> `NearestParking`, the test's `Always` -> a rest slot answering `Send(agv, node, "rest")`).
The reason `clear_node` of a rest move becomes `rest`, and the reason `travel` of a repositioning travel becomes `rest`.
Private reads: `fleet._executor` -> `fleet.executor.travels`, `fleet._transition_agv` -> `agv.transition_to`, the
search's host `fleet` -> `fleet.executor`; `fleet._made_way_from` -> `coordinator._chains` (no public query exists; the
copies in `test_decision_round.py` read it too).

| Tests | Class |
|---|---|
| `test_make_way_refuses_what_cannot_move`, `test_make_way_without_a_target_leaves_the_agv_idle`, `test_make_way_takes_the_given_target`, `test_an_agv_idle_on_a_roomy_exit_port_of_a_corridor_does_not_block_the_opposite_traffic` (2), `test_a_review_stops_when_its_wait_ended`, `test_a_review_stops_when_making_way_ended_the_wait`, `test_an_idle_agv_is_not_shuttled_between_two_waits`, `test_an_idle_agv_is_not_shuttled_between_two_zones`, `test_a_chain_of_make_way_moves_cut_short_by_giving_up_ends`, `test_a_node_named_by_a_pending_claim_is_taken_when_a_slot_remains_for_each` (2), `test_a_purpose_sensitive_router_is_asked_with_the_purpose_of_the_move`, `test_make_way_refuses_a_target_the_router_cannot_reach` | kept as is, times unchanged: on the migrated `world()`; the coordinator's `make_way` keeps 0.18.0's rules |
| `test_an_idle_blocker_makes_way_and_goes_idle_again` | kept, times unchanged; the hooks `on_agv_idle` and `_check_pending_queue` are removed (design §5.8), so what they observed is read from the round: a dispatch slot asked at `VEHICLE_IDLE` records the instant and A's state (once, at A's arrival on PARK, A idle) |
| `test_a_make_way_move_that_fails_ends_idle_where_it_stands`, `test_make_way_takes_a_parking_slot_and_gives_it_back_when_it_does_not_arrive`, `test_a_make_way_move_that_ends_at_once_is_not_repeated_at_the_same_instant` | restated: the move failed because the router's second answer was "no route", which raises `ValueError` on the new layer (W42); the move that fails is one whose first claim gives up (a free-flow controller that ends the first travel with `GaveUp`). The last keeps the restated form of Task 10 (routes `[0.0, 2.0]`, W42) |
| the parking, service-node and standard-search tests on `mission_world` without orders (`test_service_nodes_are_the_bays_and_the_charger_nodes`, `test_a_parking_node_gets_its_capacity_from_its_area`, `test_agvs_placed_on_a_parking_node_take_no_slot`, `test_a_parked_agv_that_makes_way_departs_from_its_slot`, the four `test_standard_target_for_an_idle_agv_*` (6 cases), the three fallback tests (6 cases), `test_the_fallback_may_arrive_over_a_segment_a_pending_claim_names` (2), `test_the_strict_search_still_refuses_a_last_segment_a_pending_claim_names`, `test_a_chain_of_make_way_moves_ends_where_the_agv_blocks_no_wait`, `test_the_idle_search_does_not_take_a_node_inside_a_full_zone` (3), `test_free_flow_idle_does_nothing`, `test_idle_on_an_agv_that_blocks_nobody_emits_nothing_and_asks_nothing`, `test_idle_does_not_review_or_schedule_and_reports_a_stuck_wait_once`, `test_idle_for_an_agv_without_a_fleet_reports_the_stuck_wait`, `test_a_stalled_first_arc_keeps_the_parking_slot`, `test_the_end_of_a_make_way_move_that_blocks_another_wait_makes_way_at_once`) | moved to buffers with nodes and times unchanged: a bay becomes a buffer on its node; a place held with the old `area.enter` is a reservation (`area.reserve`) |
| `test_make_way_falls_back_to_a_root_with_room`, `test_an_agv_does_not_make_way_back_within_a_chain_of_moves_until_its_next_mission` | moved to buffers as above; the next order that ends the chain is a request served by `NearestIdle` through the round. Their copies in `test_decision_round.py` (Task 10) are removed with the four others named there |
| mission-level tests with orders (`test_agv_making_way_is_not_dispatched`, `test_an_agv_that_becomes_idle_on_a_blocking_node_makes_way`, `test_an_agv_leaves_the_delivery_bay_under_reservation`, `test_an_agv_stays_on_the_bay_under_free_flow`, `test_an_agv_stays_when_the_search_finds_no_node`, `test_a_charged_agv_leaves_the_charger` (with `ThresholdThenFull`), `test_a_full_area_is_not_a_target`, `test_an_area_of_two_never_lists_three_agvs`, `test_clearing_takes_a_parking_slot`, `test_clearing_a_service_node_has_no_fallback`, `test_transit_through_full_charging_node` (3, the charge a `fleet.charge` command at 0), `test_a_mission_that_ends_idle_on_a_blocking_node_makes_way_at_once`, `test_the_policys_make_way_target_is_used_on_the_idle_path`, `test_the_search_and_the_move_use_the_same_purpose`, `test_no_clearing_while_an_order_is_pending`, `test_a_policy_target_that_the_router_cannot_reach_does_not_loop`, `test_a_step_aside_through_the_goal_keeps_the_parking_slot_of_the_goal`, `test_a_spare_agv_keeps_making_way_on_a_ring`, `test_make_way_moves_into_a_full_zone_do_not_go_on_for_ever`) | mission-level: times kept, event order within an instant may change; a rest move's reason is `rest`; an order's status is its request and mission. The ring's two fleets are two `Fleet`s under one coordinator, the spare's type incompatible with every pallet (the spare took no orders, which went to the working fleet); world 206's warehouses with several bays become a buffer on each bay its orders used in 0.18.0, each order a request from the bay it picked at to the bay it delivered to, and a sink on each of the two bays no order used (`c04`, `s10`), so that the service nodes are 0.18.0's (fix round 1) |
| `test_clearing_is_the_last_step_before_the_idle_hooks` | restated: the idle hooks are removed (design §5.8); the rest move off the bay is decided in the round of the delivery's instant (design §5.4, §5.5) |
| `test_a_repositioning_target_prevents_clearing`, `test_a_repositioning_policy_that_names_the_current_node_keeps_the_agv_there` | restated with a rest slot naming the node: the first goes to FAR as before (reason `rest`); the second, a rest slot that leaves the vehicle on the delivery bay, fails the run with `invalid_decision` (`stay_on_service_node`): no vehicle rests on a service node (design §5.4, W56) |
| `test_repositioning_takes_the_slot_at_the_decision_and_releases_it_at_departure`, `test_a_repositioning_travel_that_does_not_arrive_gives_the_slot_back` | mission-level, restated for the parking reservation (design §5.2, companion F-16): at the decision a place is reserved (`parking.reserved`), taken on arrival (`parking.entered`); a rest move that does not arrive (its first claim given up, W42 excluding a no-route travel) releases it (`parking.released`, `stopped`) |
| `test_an_interrupted_idle_move_gives_the_slot_back_unless_it_ended_on_the_target` (2), `test_an_interrupted_idle_move_of_a_kinematic_vehicle_gives_the_slot_back_unless_it_ended_on_the_target` (2) | restated: the interrupt of the order's process ("breakdown") is removed (a started mission cannot be revoked or reassigned, design §5.3, §5.7); the idle move is a rest move and the interrupt a mission assigned to the vehicle on it (W47), which stops at the same node (FAR or END; F2 or END) and releases the reservation at once, also when it comes to rest on the target |
| `test_the_step_aside_search_and_its_move_ask_the_router_alike` | restated without cargo: a travel that carries cargo and is not loaded in name was the charging diversion's, removed (design §5.3: the travel executor loses its energy logic); the search and the staged move still ask with the same purpose and load weight |
| `test_an_agv_stays_on_the_bay_without_clear_service_nodes` | deleted: `clear_service_nodes` is removed (design §5.4, W56: no vehicle rests on a service node, a rest slot names a target) |
| `test_an_agv_that_a_low_battery_callback_moved_off_the_bays_is_not_cleared` | deleted: the `on_low_battery` hook is removed (design §5.8, the coordinator's hooks; charging is a slot, §5.4) |
| `test_a_failed_travel_that_ends_idle_on_a_blocking_node_makes_way_at_once` | deleted: a travel that validation accepted cannot fail for want of a route (W42, design §5.3), and the return of the cargo after it is removed with load recovery (§5.8) |
| `test_a_cancelled_mission_that_ends_idle_on_a_blocking_node_makes_way_at_once` | deleted: the cancellation of a started order is removed (a started mission cannot be revoked or reassigned, design §5.3, §5.7) |
| `test_a_travel_that_ends_on_the_target_node_keeps_the_slot_whatever_its_outcome` | kept: a rest move to a parking area whose travel (replaced by a stub) ends on the target with `GAVE_UP` |

Changes in `test_idle_traffic.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| every test on `mission_world` | warehouses `WH-*` (4 slots, stock 100, pick and put 1.0), `FleetCoordinator(clear_service_nodes=, repositioning_policy=)`, orders | source and sink buffers on the same nodes (capacity 4, pick and put 1.0), one `Fleet` under a `Coordinator` with `NearestIdle` and the rest slot named in the classification; an order is a request, `COMPLETED` is its mission concluded | design §5.8 (warehouse, order, coordinator removed), W23, W30 |
| every route of a move off a service node (`test_an_agv_leaves_the_delivery_bay_under_reservation`, `test_a_charged_agv_leaves_the_charger`, `test_a_full_area_is_not_a_target`, `test_clearing_takes_a_parking_slot`, `test_no_clearing_while_an_order_is_pending`, `test_the_search_and_the_move_use_the_same_purpose`) and of a repositioning travel (`test_a_repositioning_target_prevents_clearing`, `test_a_step_aside_through_the_goal_keeps_the_parking_slot_of_the_goal`) | reason `clear_node`, or `travel` | reason `rest` (the router's purpose too); the nodes are unchanged | design §5.4 (clearing is the rest slot's move, W56) |
| `test_an_idle_blocker_makes_way_and_goes_idle_again` | `on_agv_idle` fired once at A's arrival with A idle; the pending-queue check ran after the move with A idle | a dispatch slot asked at `VEHICLE_IDLE` sees A raised once, at A's arrival (the same time), idle | hooks removed (design §5.8) |
| `test_a_make_way_move_that_fails_ends_idle_where_it_stands` | the router's second answer "no route" fails the move under `ReservationController`; `on_agv_idle` fired for A | the move's first claim is given up (`GivesUpFirst`, a `FreeFlowController`); A is raised idle once, on C1 | W42 (a travel without a route that validation accepted raises `ValueError`); hooks removed (§5.8) |
| `test_make_way_takes_a_parking_slot_and_gives_it_back_when_it_does_not_arrive` | `parking.entered` at the decision, `parking.left` when the move failed (router "no route") | `parking.reserved` at the decision, `parking.released` when the move's first claim is given up; available places 0 then 1, as before | the place is reserved at the decision and taken on arrival (design §5.2, companion F-16); W42 |
| `test_a_make_way_move_that_ends_at_once_is_not_repeated_at_the_same_instant` | `Scripted(True, False, True, True)`; make-way routes `[2.0]` | the first claim given up; routes `[0.0, 2.0]` | W42; the restated form of Task 10 (the failed move was routed before it gave up) |
| `test_agv_making_way_is_not_dispatched` | at 1.0 the order `PENDING` without an AGV; at the end `COMPLETED`, `dispatched_at > 1.0` | at 1.0 the request open without a mission; at the end its mission concluded, started after 1.0; A's first three states unchanged | orders removed (§5.8); the dispatch slot takes idle vehicles only |
| `test_clearing_is_the_last_step_before_the_idle_hooks`, renamed `test_the_rest_move_off_the_bay_is_decided_at_the_instant_of_the_delivery` | `on_agv_idle` fired once, with A on FAR at its last state change | the rest move (to FAR) is routed at the instant the mission concludes, and A is idle on FAR at the end | hooks removed (§5.8); the rest move is the round's decision at the delivery's instant (§5.4, §5.5) |
| `test_a_repositioning_target_prevents_clearing` | routes `["travel", "travel"]` | `["travel", "rest"]`; A ends on FAR, as before | the repositioning policy is a rest slot (§5.4) |
| `test_a_repositioning_policy_that_names_the_current_node_keeps_the_agv_there`, renamed `test_a_rest_slot_that_leaves_the_agv_on_the_delivery_bay_fails_the_run` | A stays on the bay D | the run fails with `invalid_decision`, slot `rest`, rule `stay_on_service_node`; A on D | no vehicle rests on a service node (design §5.4, W56) |
| `test_a_charged_agv_leaves_the_charger` | the coordinator's low-battery rule charges A (threshold of the type) | the charging slot `ThresholdThenFull()` (threshold 0.2) charges A; one charge, then the move off the charger to END, as before | thresholds belong to charging policies (design §5.4, §5.7) |
| `test_repositioning_takes_the_slot_at_the_decision_and_releases_it_at_departure`, renamed `test_repositioning_reserves_the_place_at_the_decision_and_releases_it_at_departure` | `parking.entered` at the decision, with the route | `parking.reserved` at the decision, with the route (one place left at the move's first event, as before), and `parking.entered` on arrival; `parking.left` at the next departure, as before | design §5.2, companion F-16 |
| `test_a_repositioning_travel_that_does_not_arrive_gives_the_slot_back` | the router finds no route to FAR: `parking.entered` and `parking.left` at one instant | the rest move gives up at its first claim (free flow): `parking.reserved` and `parking.released` (`stopped`) at one instant; A on D, one place available, as before | W42; design §5.2 |
| `test_an_interrupted_idle_move_gives_the_slot_back_unless_it_ended_on_the_target` (2), renamed `..._gives_the_slot_back_even_if_it_ends_on_the_target`; `test_an_interrupted_idle_move_of_a_kinematic_vehicle_...` (2), renamed likewise | the order's process interrupted (`breakdown`) on the idle move; the slot kept when the AGV came to rest on END | a mission assigned to A on its rest move, at the same delays after the decision: A comes to rest on the same node (FAR or END; F2 or END) and the reservation is released at once (`preempted`) in every case. The tests assert the release and, from the route of A's second mission, where the move came to rest; they no longer assert A's state and node at the end, the area's `available_capacity` (0 exactly when the slot was kept) or the `parking.left` events (none when kept, A's otherwise) (`e418c0d6`; added at Task 20) | a started mission cannot be revoked or reassigned (design §5.3, §5.7); W47 (a move interrupted by a mission releases its reservation at once) |
| `test_a_full_area_is_not_a_target` | B holds the place through `area.enter`; a repositioning policy names FAR and the coordinator clears to END | B reserves the place; `StayInPlace` moves A to END (as before); a `send` to FAR is refused (`parking_full`) | the policy that ignored the places is an invalid decision on the new layer (design §5.2, F-16); `enter` is the old coordinator's |
| `test_a_step_aside_through_the_goal_keeps_the_parking_slot_of_the_goal` | the coordinator's `_take_slot` and `_idle_travel`; routes `travel`, `step_aside`, `travel` | `fleet.send(A, P, "rest")`; routes `rest`, `step_aside`, `travel`; departures, the place and the absence of `parking.left` unchanged | private members of the old coordinator replaced by the command (§5.3) |
| `test_an_agv_does_not_make_way_back_within_a_chain_of_moves_until_its_next_mission` | the next order dispatched to X ends the chain | a request assigned to X through the round (a slot answering `Assign`); X starts and its chain ends, as before | the brief's rule for a chain ended by the next order; the view counts the vehicles driven by raw travels (W1, S1, S2) as idle, so `NearestIdle` would give the request to W1 |
| `test_the_step_aside_search_and_its_move_ask_the_router_alike` | A carries cargo (`_set_load`) on a travel not loaded in name | A carries nothing; every request from S asks `("step_aside", 0.0)`, as before | the charging diversion, the only travel with cargo not loaded in name, is removed (design §5.3: the travel executor loses its energy logic) |
| `test_no_clearing_while_an_order_is_pending` | the second order `dispatched_at` equals the first's `delivered_at` | the second mission's `started_at` equals the first's `concluded_at`; the routes unchanged but the last reason `rest` | orders removed (§5.8) |
| `test_a_spare_agv_keeps_making_way_on_a_ring` | two `FleetCoordinator`s on one controller; 60 orders `COMPLETED` | two `Fleet`s under one coordinator, the spare's type compatible with no pallet; 60 requests whose missions conclude (all by A), none open; more than 5 make-way moves of I and every stuck wait ended, as before | one coordinator per environment (W25); W29 (the spare's type differs by its compatibility) |
| `test_make_way_moves_into_a_full_zone_do_not_go_on_for_ever` | every order `COMPLETED`; last event before 600.0; 23 make-way moves | every request's mission concluded, none open, no wait open; last event before 600.0 (at 588.525, as in 0.18.0); 22 make-way moves | the same move, `agv-c`'s from the charger node c01 to s07 at 252.989, is the rest slot's (reason `rest`) where 0.18.0 made it as a make-way move: the stock rest slot moves a vehicle at rest on a service node in the round, before the round's end passes it to the traffic controller, while 0.18.0 cleared a service node only after a mission (W56, stage 2 ruling 23); every other make-way and rest move, the deadlocks by action (13 step aside, 13 reroute, 2 give up) and the last event are 0.18.0's. Fix round 1: the first migration left out the bays no order used (`c04`, `s10`), which changed the run (last event 645.92, 16 make-way moves, a stuck wait); the cause first written here (the dispatch, the warehouse slots, `NearestParking`'s fallback) was wrong |
| `test_an_agv_stays_on_the_bay_without_clear_service_nodes` | A stays on D without clearing | deleted | design §5.4, W56 (`clear_service_nodes` removed) |
| `test_an_agv_that_a_low_battery_callback_moved_off_the_bays_is_not_cleared` | the callback moves A to M | deleted | design §5.8 (hooks removed) |
| `test_a_failed_travel_that_ends_idle_on_a_blocking_node_makes_way_at_once` | the order `FAILED` after a travel without a route; A makes way at its idle transition | deleted | W42, design §5.3 (no such travel), §5.8 (load recovery) |
| `test_a_cancelled_mission_that_ends_idle_on_a_blocking_node_makes_way_at_once` | the order `CANCELLED` while A loads; A makes way at its idle transition | deleted | design §5.3, §5.7 (a started mission cannot be revoked or reassigned) |

Not changed by the migration but needing a fix in `src/` (commit `0481366a`,
`fix(intralogistics): a move that ends on its parking target takes the place whatever its outcome`):
`test_a_travel_that_ends_on_the_target_node_keeps_the_slot_whatever_its_outcome` failed on the new layer: a move whose
travel ends on the area's node with an outcome other than `ARRIVED` released the reservation, against
`MissionExecutor.move`'s docstring ("a move that ends elsewhere releases it") and 0.18.0's rule. `_move` now takes the
place when the move ends on its target, whatever the outcome; test
`test_places.py::test_a_move_that_ends_on_its_parking_target_takes_the_place_whatever_its_outcome`. Both tests use a stand-in
travel that gives up on its goal; the real travel executor reaches the case too (fix round 1, from the review: a rest
move to a parking node, stepped aside through that node and given up while it stands on it, released its place before
the fix and takes it after).

Removed from `test_decision_round.py` with the migration (Task 10's copies, now held by `test_idle_traffic.py`):
`test_make_way_refuses_what_cannot_move`, `test_make_way_takes_the_given_target`,
`test_make_way_falls_back_to_a_root_with_room` (2), `test_an_agv_does_not_make_way_back_within_a_chain_of_moves_until_its_next_mission`,
`test_make_way_refuses_a_target_the_router_cannot_reach`,
`test_a_make_way_move_that_ends_at_once_is_not_repeated_at_the_same_instant`, with its `GivesUpFirst` (now in
`test_idle_traffic.py`). The rest of that section (the chain's `rest` move, the parking reservation, `StayIdle`, the
queued charge, W61) is new behaviour and stays. `test_idle_search_oracle.py`'s four `mission_world` scenes pass the
fleet's `executor` as host and buffers for bays; their purpose `clear_node` becomes `rest` (the router ignores it); the
expected nodes are unchanged.

Result: 80 passed; `test_idle_search_oracle.py` 142 and `test_decision_round.py` 71 pass. Number literals: the diff
changes no expected time of a kept test; the changed ones are listed above (make-way routes `[2.0]` -> `[0.0, 2.0]`;
world 206's count of make-way moves 23 -> 22, its bound 600.0 kept). The other numbers removed are the warehouses' (slots 4 and 2,
stocks 100, 500, 1000), the orders' quantities, the restated or deleted tests' (`_set_load` 2, the cancel at 1.0 and the
travel of B at 0.5 of the deleted tests); the numbers added are the buffers' capacities (4, 2, 60), world 206's bays
and the pick and put times kept on the buffers.

**`tests/intralogistics/test_traffic_termination.py`** (20 tests, 23 cases; classification written before the file was
edited). Its `world()` tests have run on the migrated `world()` (one `Fleet`) since commit `622b19df`, unchanged and
passing; this part classifies them. `mission_world` is `test_idle_traffic`'s on the new layer (part 3, above): a
warehouse becomes a source buffer and a sink buffer on its node when it was both an origin and a destination, the
default rest slot of 0.18.0's worlds with orders (`clear_service_nodes=True`) is `StayInPlace`, and `Quitter` keeps its
rule (it offers the give-up to the travel's `give_up` hook, which on the new layer is `MissionExecutor.may_give_up`).

| Tests | Class |
|---|---|
| `test_a_make_way_move_that_gives_up_at_once_is_not_repeated_at_the_same_instant`, `test_a_mission_on_world_whose_unloaded_travel_gives_up_restarts_after_its_delay` (added in this part) | kept as is (on `world()`) |
| `test_an_order_is_requeued_for_traffic_at_most_max_give_ups_times` (3) | mission-level, restated for W28: a give-up returns the mission to `confirmed` at the head of A's queue and it restarts after the delay the hook receives (1.0, the old retry tick); the questions to the hook and their answers, the count of give-ups and the instants (0, 1, 2, ...) are kept; the `on_agv_idle` hook and the pending queue it observed are removed (design §5.8) |
| `test_a_give_up_through_the_standard_machinery_requeues_and_the_run_returns` | mission-level: the custom dispatch strategy `_OnlyA` becomes a dispatch slot that assigns the request to A; three give-ups, then A waits on N0 at 50 in `TRAFFIC_WAIT` with its mission in `unloaded_travel` (was `DISPATCHED`) |
| `test_an_agv_with_cargo_does_not_give_up_a_delivery`, `test_a_repositioning_travel_that_gives_up_ends_idle_in_place`, `test_a_clearing_travel_that_gives_up_ends_idle_in_place` | mission-level: the repositioning travel is a rest slot's move (`Always`, which skips a vehicle whose rest move returned at this instant, as the stock slots do), the clearing travel `StayInPlace`'s; reason `rest` for `travel` and `clear_node`; nodes and answers kept |
| `test_a_charging_travel_after_the_mission_that_gives_up_ends_idle_in_place` | restated as `test_a_charging_travel_after_the_mission_does_not_give_up`: a charge's travel never gives up on the new layer (the executor's rule, W28: only a mission's unloaded travel or a move gives up), so the hook refuses, A charges at FAR and the rest slot moves it off the charger |
| `test_two_agvs_swapping_on_a_line_fail_the_run_with_one_unresolved_deadlock`, `test_a_loaded_agv_stuck_behind_an_idle_one_that_cannot_move_leaves_one_stuck_wait_and_the_run_returns`, `test_a_travel_between_standing_blockers_is_rerouted_at_most_max_resolutions_times` (2) | moved to buffers, mission-level: orders become requests; `IN_TRANSIT` becomes the mission in `loaded_travel`; the failure, the deadlock, the stuck wait, the reroutes and the nodes kept |
| `test_a_serviceable_pending_order_does_not_keep_the_run_alive` | renamed for what it now checks (review M4): `test_a_deadlock_failure_leaves_a_waiting_request_open`. That the pending order does not keep the run alive is true by construction now that an unresolved deadlock fails the run; what remains is that the failure leaves the third request open, without a mission (design §5.7: resources left as they were at the failure) |
| `test_no_retry_timer_while_a_serviceable_order_waits_and_dispatch_resumes_when_an_agv_is_idle` | restated: the pending retry loop is removed (design §5.8); the round runs only at an instant with a raised trigger (§5.5): no `TIMER` is raised, and the second request is served when the first mission concludes |
| `test_an_unserviceable_order_still_exhausts_its_retries_while_a_serviceable_one_waits`, `test_an_order_an_idle_agv_cannot_reach_still_exhausts_its_retries`, `test_a_custom_dispatch_strategy_keeps_the_polling_loop` | deleted: `max_dispatch_retries` and the pending retry loop are removed (design §5.8), with `DispatchStrategy.select` in its present shape |
| `test_a_deadlock_give_up_frees_the_way_before_the_order_is_offered_again` | the W61 scenario of the 0.18.0 acceptance: migrated with its 0.18.0 outcome (B, unloaded, gives up once at the deadlock, is made way to SIDE at that instant while it stands out its retry delay, A delivers, the second request is served later) |
| `test_the_requeued_order_goes_to_another_idle_agv_at_once`, `test_the_requeued_order_waits_behind_another_pending_one_which_the_agv_may_take_at_once` | deleted: a given-up order is no longer re-queued to the fleet's pending queue and offered to another vehicle; the mission returns to the head of its vehicle's queue and restarts there after its delay (W28), and the pending queue is removed (design §5.8) |
| `test_a_loaded_travel_ended_with_gave_up_is_a_controller_error` | kept, mission-level: the error is the executor's (`RuntimeError` naming the controller and the vehicle, "may not give up"), whose message no longer says "cargo" |

Changes in `test_traffic_termination.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| `test_an_order_is_requeued_for_traffic_at_most_max_traffic_requeues_times` (3), renamed `test_a_mission_gives_up_at_most_max_give_ups_times` | `traffic_requeued` reasons `bound` times; `on_agv_idle` saw at ticks 0, 1, ... the order `PENDING`, unassigned, queued, A idle on M; order statuses `DISPATCHED, PENDING, DISPATCHED` | the mission's `give_ups` is `bound`; `gave_up` at 0, 1, ...; `mission.started` at 0, 1, ..., bound; mission states `unloaded_travel, confirmed, unloaded_travel` (or `unloaded_travel, picking_up, loaded_travel` without a give-up); the hook's questions and answers unchanged | W28 (the mission returns to its vehicle's queue and restarts after the delay; no pending queue, design §5.8); hooks removed (§5.8) |
| `test_a_give_up_through_the_standard_machinery_requeues_and_the_run_returns`, renamed `..._returns_the_mission_and_the_run_goes_on` | `_OnlyA` dispatch strategy; 3 `traffic_requeued`; the order `DISPATCHED` at 50 | a dispatch slot assigning to A; `give_ups == 3`; the mission in `unloaded_travel` at 50; A in `TRAFFIC_WAIT` on N0, as before | W28; `DispatchStrategy.select` removed (§5.8) |
| `test_an_agv_with_cargo_does_not_give_up_a_delivery` | no `traffic_requeued` | `give_ups == 0` | W28 |
| `test_a_repositioning_travel_that_gives_up_ends_idle_in_place` | last route `("travel", "D", "END")` | `("rest", "D", "END")`; A idle on D, no warning, as before | the repositioning policy is a rest slot (§5.4) |
| `test_a_clearing_travel_that_gives_up_ends_idle_in_place` | last route `("clear_node", "D", "FAR")` | `("rest", "D", "FAR")` | clearing is the rest slot (§5.4, W56) |
| `test_a_charging_travel_after_the_mission_that_gives_up_ends_idle_in_place`, renamed `test_a_charging_travel_after_the_mission_does_not_give_up` | the hook accepts: A idle on D, no charge, no clearing | the hook refuses (`("A", "FAR", False)`): A charges at FAR (one `charging.started`) and the rest slot moves it to END; routes `travel, charging, rest` | a charge's travel never gives up (W28; `MissionExecutor.may_give_up`, plan 1b, Task 9); the charge is the charging slot's (`ThresholdThenFull`, §5.4) |
| `test_two_agvs_swapping_on_a_line_fail_the_run_with_one_unresolved_deadlock` | orders `IN_TRANSIT` | missions `loaded_travel`; the failure and the deadlock unchanged | orders removed (§5.8) |
| `test_a_serviceable_pending_order_does_not_keep_the_run_alive`, renamed `test_a_deadlock_failure_leaves_a_waiting_request_open` | the third order `PENDING`, `pending_count == 1`, no retry scheduled | the third request open, without a mission, the coordinator's only open request; the failure is `deadlock`; one deadlock | review M4: true by construction; renamed for what it checks (design §5.7) |
| `test_a_loaded_agv_stuck_behind_an_idle_one_...`, `test_a_travel_between_standing_blockers_is_rerouted_...` (2) | the order `IN_TRANSIT` | the mission `loaded_travel`; the stuck wait, the reroutes and the nodes unchanged | orders removed (§5.8) |
| `test_no_retry_timer_while_a_serviceable_order_waits_and_dispatch_resumes_when_an_agv_is_idle`, renamed `..._serviceable_request_waits_...` | the pending queue checked only at A's idle instants; no retry scheduled | the dispatch slot never sees a `TIMER`; the second mission starts when the first concludes, an instant A became idle | the pending retry loop removed (§5.8); the round (§5.5) |
| `test_an_unserviceable_order_still_exhausts_its_retries_while_a_serviceable_one_waits`, `test_an_order_an_idle_agv_cannot_reach_still_exhausts_its_retries`, `test_a_custom_dispatch_strategy_keeps_the_polling_loop` | `FAILED` with `retries_exhausted` at 3.0 | deleted | design §5.8 (`max_dispatch_retries` and the pending retry loop) |
| `test_a_deadlock_give_up_frees_the_way_before_the_order_is_offered_again` | one `traffic_requeued` at the deadlock; B makes way from N0 at that instant; both orders `COMPLETED` | one `gave_up` at the deadlock; B makes way from N0 at that instant (W61, in its retry delay); both missions concluded: the 0.18.0 outcome | W28, W61 |
| `test_the_requeued_order_goes_to_another_idle_agv_at_once`, `test_the_requeued_order_waits_behind_another_pending_one_which_the_agv_may_take_at_once` | the re-queued order dispatched to C at once, or queued behind another pending order | deleted | W28 (the mission stays at the head of its vehicle's queue), design §5.8 (the pending queue) |
| `test_a_loaded_travel_ended_with_gave_up_is_a_controller_error` | `RuntimeError` matching `Bypass.*A.*cargo`; the order not `FAILED` | `RuntimeError` "Bypass ended a travel of A that may not give up ..."; the mission in `loaded_travel` | the executor's message (plan 1b, Task 9) |

Result: 18 passed. Number literals: no expected time changed; the numbers removed are those of the deleted tests
(retries 3, the failure at 3.0, ticks 1.0 to 3.0, quantity 1000, node Z's coordinates) and of the hooks' snapshots; the
ticks 0, 1, ... of the give-ups and 50 of the standard machinery are kept.

**`tests/intralogistics/test_traffic_scenarios.py`** (28 tests, 47 cases; classification written before the file was
edited). Its `world()` tests have run on the migrated `world()` since commit `622b19df`, unchanged and passing; this part
classifies them. The other worlds move to `test_idle_traffic`'s `mission_world` on the new layer (a warehouse that was
an origin becomes a source on its node, one that was a destination a sink, both when it was both; the bays no order
used stay as sinks, so that the service nodes are the same; `StayInPlace` for 0.18.0's default clearing, no rest slot
for `clear_service_nodes=False`), and "every order completed" becomes every request's mission concluded and no open
request at the end (`assert_ran`). Every scenario keeps its graph, vehicles, starts and times. Two §17 scenarios kept
"as is" run differently from 0.18.0 across instants, which no assertion sees (rows `test_head_on_in_a_corridor_...` and
`test_a_vehicle_does_not_wait_on_a_roomy_port_...` of the table below, added after the review of plan 1, M9).

| Tests | Class |
|---|---|
| `test_a_straight_line_split_into_arcs_takes_the_single_arc_time_under_both_controllers` (6) | kept as is (on `world()`) |
| `test_appendix_a_scenario_1_completes_every_order`, `test_appendix_a_scenario_2_completes_every_order_and_the_idle_agv_makes_way_to_park`, `test_appendix_a_with_corner_caps_turn_waits_and_idle_power_completes_every_order` (2), `test_the_motion_scenario_is_the_same_with_and_without_observers`, `test_the_motion_scenario_digest_is_the_same_across_hash_seeds` | mission-level, Appendix A on buffers: `Storage` a source on STORE_OUT (capacity 3, pick 5.0), `Line` a sink on LINE_IN (capacity 3, put 2.0), the same vehicle type, starts and order times; the three orders three requests (scenario 1 opened before activation, scenario 2 at 0, 9 and 1509); a coordinator with `NearestIdle` and `StayInPlace`. The appendix's assertions are kept, with `delivered_at` read as the mission's `concluded_at` |
| the §17 control scenarios on `mission_world` (`test_following_on_a_subdivided_one_way_line`, `test_head_on_in_a_corridor_the_second_agv_waits_before_its_port`, the two swap tests, the stream tests (3 + 1), `test_two_agvs_head_on_at_a_node_of_capacity_two_complete_through_one_resolved_deadlock` (2), the three roomy-port tests, `test_a_swap_past_a_resting_agv_on_a_roomy_root_is_a_reported_deadlock`, `test_a_gate_that_would_complete_a_cycle_is_waived`, `test_a_reroute_asked_of_an_agv_on_its_goal_during_a_step_aside_does_not_raise`) | mission-level, on buffers; their assertions kept, an order's `IN_TRANSIT` read as its mission in `loaded_travel` and `DISPATCHED` as `unloaded_travel`; the reason `clear_node` becomes `rest` |
| `test_the_default_builder_completes_twenty_transfer_orders_with_no_deadlock_and_no_stuck_wait` | mission-level: the new `build_simple_system` (the same line, two vehicles of length 1.0, battery 200) and 20 `transfer()` requests; the builder's charging slot (`ThresholdThenFull(0.6)`) decides the charges, so their count is the new builder's (each started and ended) |
| `test_the_default_builder_with_orders_in_both_directions` | mission-level: the new builder with a sink added on `WH_A_OUT` and a source on `WH_B_IN` (a warehouse that was both an origin and a destination), 20 requests alternating directions |
| `test_two_fleets_share_a_controller` | two `Fleet`s under one coordinator (one coordinator per environment, W25), each with its own type (W29) compatible only with its own pallets (`SKU`) and its own buffers, so that each request is served by the fleet whose order it was |
| `test_a_lone_agv_arrives_at_the_same_times_under_both_controllers_on_the_appendix_layout` (2), `..._on_a_line_split_into_arcs` (3), `..._on_the_builder_line`, `test_free_flow_creates_no_segment_or_zone_entity_and_emits_no_traffic_event` | mission-level on buffers (the builder line: the new builder with one vehicle, a sink on `WH_A_OUT` and a source on `WH_B_IN` for the order from B to A, no rest slot for `clear_service_nodes=False` and `ThresholdThenFull()` for the old default low-battery charge); the timelines compare arrivals and mission state changes (were order status changes) between the two controllers, equal as before |
| `test_the_examples_hold_the_traffic_invariants_under_a_reservation_controller` (3), and the example cases of `test_with_the_default_router_dispatch_bays_chargers_and_parking_decide_as_path_length_did` (4) | kept as is: the examples are still on the 0.18.0 layer; Task 16 rewrites them, with `under_reservation` and the old rankings of `path_length_rankings` |
| the Appendix A cases of `test_with_the_default_router_dispatch_bays_chargers_and_parking_decide_as_path_length_did` (2) | mission-level, restated for the new layer: the decisions recorded are `mission.confirmed` (was `order.assigned`) and `agv.routed`, and the reference run ranks the dispatch slot's candidates by the chord path length (``View.route_cost`` patched) where 0.18.0's reference patched the old strategies |

Changes in `test_traffic_scenarios.py`:

| Test | Old | New | Cause |
|---|---|---|---|
| every test on `mission_world` and Appendix A | warehouses, orders `COMPLETED` (or `IN_TRANSIT`, `DISPATCHED`) | buffers, requests; every request's mission concluded and no open request (`assert_ran`, `concluded`); `IN_TRANSIT` and `DISPATCHED` read as the missions in `loaded_travel` and `unloaded_travel` | design §5.8 (warehouse, order removed), W23, W30 |
| `test_appendix_a_scenario_1_completes_every_order`, the part B variant and the motion scenarios | `order-0` delivered at 47.61 | the first mission concluded at 47.61 (the same tolerance); the deadlock, the step aside, the waits, the make-way moves, the node passes, the turn waits and the idle power as before | — (no time moved) |
| `test_known_lapse_a_vehicle_outside_the_corridor_on_the_waiters_port_lets_the_stream_pass_first` | `("clear_node", "y2", "p2")` in A1's routes | `("rest", "y2", "p2")`; A3 granted at 42.731, as before | clearing is the rest slot (§5.4, W56) |
| `test_a_gate_that_would_complete_a_cycle_is_waived` | vehicles A0 on y2 and A1 on b; the waived cycle at 16.208 (the docstring said 18.08); A0 granted then; the deadlock's victim A0 | the two vehicles swap names (A1 on y2, A0 on b); the waived cycle at 16.208, A1 (the vehicle on y2) granted then, the deadlock's victim A1 (the vehicle on y2); the members and every time as before | the round starts the ready vehicles in id order (the `Coordinator`'s round, plan 1b, Task 10; not stated in design §5.5), where 0.18.0 started each mission when it dispatched it: with the old names the vehicle on y2 picks up first at 1.0, queues first for the corridor and is granted at 7.604, so that the run has no gated cycle; the names restore the order of 0.18.0's dispatch, an order of events within the instant 1.0 |
| `test_head_on_in_a_corridor_the_second_agv_waits_before_its_port` (added after the review of plan 1, M9) | 0.18.0 cleared B from `y1` at 73.097; the last arrival at 91.067 | A is moved off `y2` at 48.731, B stays on its bay; the last arrival at 72.097; no assertion sees the difference, and the assertions are unchanged | as for `test_a_reroute_asked_of_an_agv_on_its_goal_...` below: the stock rest slots move a vehicle left on a service node once the search finds it a node (stage 2 ruling 23, W56); 0.18.0 cleared a bay only at the end of a mission. Measured by the review on both trees |
| `test_a_vehicle_does_not_wait_on_a_roomy_port_where_a_resting_agv_holds_the_other_slot` (added after the review of plan 1, M9) | W stays on `x1`; the last arrival at 88.212 | W is moved off `x1` at 78.097; the last arrival at 96.067; no assertion sees the difference, and the assertions are unchanged | the same |
| `test_a_reroute_asked_of_an_agv_on_its_goal_during_a_step_aside_does_not_raise` | A2 ends idle on the bay x1 | A2 ends idle on p1, moved off x1 at 75.877 (it concluded at 69.877, as before); the reroute on its goal and the other vehicles' ends unchanged | the stock rest slots move a vehicle left on a service node once the search finds it a node, retrying while some vehicle makes progress (stage 2 ruling 23, W56); 0.18.0 cleared a bay only at the end of a mission |
| `test_the_default_builder_completes_twenty_transfer_orders_with_no_deadlock_and_no_stuck_wait` | `_legacy_simple_system`; four charges | `build_simple_system` and 20 `transfer()`; seven charges, each started and ended; no deadlock, no stuck wait, waits, as before | the builder's charging slot `ThresholdThenFull(threshold=0.6)` (plan 1c, Task 12) where 0.18.0 charged at the type's low threshold, 0.2 |
| `test_the_default_builder_with_orders_in_both_directions`, `test_a_lone_agv_arrives_at_the_same_times_under_both_controllers_on_the_builder_line` | `_legacy_simple_system` with inventories at both ends | `build_simple_system` with a source on `WH_B_IN` and a sink on `WH_A_OUT` for the transfers from B to A; the lone AGV's controller has `ThresholdThenFull()` and `NearestIdle` and no rest slot | the builder has one source and one sink (§5.8) |
| `test_two_fleets_share_a_controller` | two `FleetCoordinator`s on one controller | two `Fleet`s under one coordinator, each type compatible only with its own pallets and sink; A's and B's missions concluded; B's wait on J2 behind A, as before. The coordinator has no rest slot (`Controller(dispatch=NearestIdle())`), so the two moves off the bays that 0.18.0's clearing made after the deliveries (A at 42.731, B at 73.097, reason `clear_node`) do not run: 14 arcs and the last event at 91.067 before, 10 arcs and the last event at 73.097 now; the one wait asserted is the head-on meeting's (`a4d26bc9`; added at Task 20) | W25, W29; §5.4 (clearing is the rest slot's move, and the test has none) |
| `test_an_agv_parked_on_a_roomy_port_is_dispatched_through_the_empty_corridor_at_once` (added at Task 20) | the test's `make_way(I2, J2)` at 60.0 moves I2 from `y1` to `J2` (routed `make_way` at 60.0) | the same call answers False and moves nothing: the stock rest slot has already moved I2 from `y1` to `J2` (routed `rest` at 32.303); the test does not assert the call's answer, and its assertions are unchanged (`a4d26bc9`) | the rest slot moves a vehicle off a service node in the round (W56, stage 2 ruling 23) |
| the timelines of the three lone-AGV tests | arrivals and order status changes | arrivals and mission state changes; equal under both controllers, as before | orders removed (§5.8) |
| `test_with_the_default_router_dispatch_bays_chargers_and_parking_decide_as_path_length_did[appendix_a_1, appendix_a_2]` | `order.assigned` and `agv.routed`; the reference patched the old strategies | `mission.confirmed` and `agv.routed`; the reference also patches `View.route_cost` to the chord path length; equal, as before | the dispatch slot ranks by the view's route cost (§5.4) |

The four tests that asserted no order `FAILED` (`test_appendix_a_scenario_1_completes_every_order`, `..._scenario_2_...`,
the part B variant and `test_a_reroute_asked_of_an_agv_on_its_goal_during_a_step_aside_does_not_raise`) lose that
assertion with nothing in its place: a mission has no failed state (design §5.3), and every request's mission
concluded with none open (`concluded`) is asserted instead (fix round 1, review Minor 4).

Result: 47 passed. Number literals: the diff changes no expected time; the changed numbers are the charges (4 -> 7)
and the stale 18.08 of the waiver's docstring (16.21, the instant 0.18.0's run had too); the warehouses' slots and
stocks became buffer capacities (3, 2, 100).

`traffic_support.py`: the temporary `legacy_mission_world` (with `LegacyMission`, `LegacyAlways` and `LEGACY_SKU_A`),
added by the commit of `test_idle_traffic.py` for these two modules, is removed with their migration.

**`tests/intralogistics/test_capacities_and_counters.py`** (10 tests, 13 cases; classification written before the file
was edited). Its three tests on `world()` have run on the migrated `world()` (one `Fleet`) since commit `622b19df`,
unchanged and passing; this part classifies them.

| Tests | Class |
|---|---|
| `test_a_wait_counts_for_the_fleet_of_its_vehicle`, `test_a_stuck_wait_counts_for_the_fleet_of_its_vehicle`, `test_a_deadlock_of_two_vehicles_of_one_fleet_counts_once` (2) | kept as is (on `world()`) |
| `test_three_vehicles_of_two_fleets_in_a_deadlock_count_once_in_each`, `test_a_vehicle_without_a_fleet_counts_nowhere` | kept as is (on `test_deadlock`'s stub fleets, which take `Fleet`'s schema, snapshot and counting since this part) |
| `test_the_constants_and_the_counters_are_in_the_schemas_the_snapshots_and_the_initial_state`, `test_the_facility_constants_keep_their_constructed_values` | kept: `facilities_world` builds a `Fleet` without a coordinator in place of `StillFleet` (the same facilities, vehicle and names); the counters' schema is `Fleet.state_schema` (the same `FLEET_STATE`) |
| `test_a_deadlock_of_vehicles_of_two_fleets_counts_once_in_each` (2) | kept: `two_fleets` builds two `Fleet`s without a coordinator on one controller in place of two `StillFleet`s (one vehicle each, W29 needs no change), the travels through `fleet.executor.travels`, and each fleet's `executor.may_give_up` is `traffic_support.may_give_up` (0.18.0's rule for these raw travels, as `world()` has it) |
| `test_a_random_world_writes_no_constant_in_a_delta_and_counts_every_traffic_event` (2), `test_the_counters_are_kept_without_subscribers` (with `random_run`) | not edited: they run `random_worlds.build_world`, which part 4 of this task moves to the new layer; their seeds and the pinned counts `(58, 13, 38)` are re-derived there. `random_run` already asserts the failure kind it expects (`fails=`, stage 1 review M2) |

Result: 13 passed. Number literals: the diff has no changed number but in two docstrings (the battery capacity 500
kept); no expectation changed. `traffic_support.LegacyStillFleet` stays for `test_coordinator.py`, `test_idle_power.py`
and `tests/layout/test_traffic_fields.py` (Tasks 14 to 16), and `legacy_world`, `LegacyTravelWorld` and
`legacy_claimed_again_twice` for `test_random_worlds.py` (part 4); their docstrings and comments say so.

#### Part 4: the random worlds, the safety check and the gate

Base `f6de291c`. The modules of this part were classified here before their tests were changed (below); the random-world
modules are not travel, motion or routing modules, and the one such module touched, `test_travel.py`, only gains a
test (`git diff f6de291c -- tests/intralogistics/test_travel.py`: 34 lines added, none removed).

**Three fixes in `src/`, each a commit of its own with its test**, all found by random worlds on the new layer:

| Commit | Defect | Fix | Test |
|---|---|---|---|
| `d55932b1` | On a one-way network the standard search could send a waiting vehicle aside to a node from which the router finds no route to its goal; the travel ended `NO_ROUTE` there, which a mission's or a move's travel turns into a `ValueError` (world 100031, `reservation`, shortest, found with its batteries made ample) | `_Trip._try_step_aside`: a node of the standard search with no route back to the goal is left out and the search made again; a target given to `StepAside` keeps its behaviour (`test_no_route_back_after_a_step_aside` unchanged) | `test_travel.py::test_a_step_aside_of_the_standard_search_leaves_out_a_node_with_no_route_back` (fails before: A's travel `NO_ROUTE` at `D`) |
| `7de6fc5c` | A livelock of rest and make-way moves: on a line whose only rest nodes lie between service nodes, a vehicle made way onto a service node, the rest slot sent it back to the node it left, and the other vehicle made way in turn, for ever (world 100280, `reservation`, shortest: the run never returned) | the make-way chain (`Coordinator._chains`) lasts while the vehicle stands on a service node, and `View.standard_target` leaves out the nodes of the vehicle's current chain | `test_stock_slots.py::test_a_vehicle_that_made_way_onto_a_service_node_is_not_sent_back_to_rest_where_it_made_way_from` (fails before: 84 routes by 1000) |
| `11ae8dc2` | The same livelock through `NearestParking`: a vehicle that made way from its parking area onto a service node was sent back to park there (world 9933007, `reservation`, congestion) | `NearestParking` leaves out an area on a node of the vehicle's current chain, read through a new view query, `View.made_way_from`, which `View.standard_target` also uses | `test_stock_slots.py::test_nearest_parking_does_not_send_a_vehicle_back_to_park_where_it_made_way_from` (fails before: the rest move goes back to `A0`) |

Changed expectations of existing tests from the fixes:

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/intralogistics/test_view.py::test_the_view_exposes_queries_only` | `QUERIES` holds 25 names | 26: `made_way_from` added | the view query of fix `11ae8dc2` |
| `tests/intralogistics/test_resource_events.py::test_replay_equals_live_full_registry_fleet_example[congested]` | the event kinds include `agv.move_interrupted` | without it: the run (1,573 events, 20 missions concluded by 1000; 1,711 and 22 before) pre-empts no rest move | fix `11ae8dc2`: the one rest move pre-empted before (V2 at 743.92) was a move back to an area V2 had made way from |

**`tests/intralogistics/random_worlds.py`.** `world_spec` and the spec dataclasses are not edited: the SHA-256 of
`repr(world_spec(seed))` for seeds 0 to 199, taken before any change (`d315166e...cf68`), is pinned and checked
(`SPEC_DRAWS`). `build_world` builds each world on the new layer by the rules of the plan: a warehouse becomes a source
`Buffer` at each output bay (`len(skus) * max(1, n)` positions, `n` the orders leaving from its first output bay, else
`len(skus)`) and a sink `Buffer` at each input bay (2 positions), with the warehouse's pick and put times, named
`<warehouse>-out-<bay>` and `<warehouse>-in-<bay>`; an order becomes at its time a request of `source.available(sku)` at
the origin's first output bay to the sink at the destination's first input bay; one `Coordinator` with
`ThresholdThenFull(threshold=THRESHOLD)`, `NearestIdle` or `RoundRobin` by the first fleet's `strategy`, and the rest slot
`Rest` (a `NearestParking` that answers as `NearestParking` for the fleets whose spec draws `parking_policy` and as
`StayInPlace` for the others); each fleet's type is compatible only with the pallets at and positions of its own buffers.
`recovery`, `clear_service_nodes`, `quantity` and the two battery thresholds are not applied (§5.8). A disturbance that
cancels takes one of the fleet's live requests (open, or with a mission neither concluded nor revoked) by its draw and
cancels it if open, else revokes its mission if confirmed, else nothing; one that interrupts keeps its delay and does
nothing (§5.4). Every reservation run uses `StandardTrafficPolicy()`; for seeds from 9930000 on, a draw of
`random.Random(seed * 7919 + 2)` gives `WaitOnly()` in one world of four (`traffic_policy`). `FEATURES` loses "a
breakdown", and "an order cancelled" becomes "a request cancelled or a mission revoked" (`request.closed` with reason
`cancelled`, or `mission.revoked`). `measures` counts what a recorded run saw (below). `ample` is removed: no test uses it.

The battery mapping (`battery_mapping`, its docstring gives the derivation): a world whose first fleet draws a low battery
gets the capacity `C` that its draw gives or, when larger, the least for which `THRESHOLD * C` covers, from above the
threshold, the worst interval between two charging decisions and leaves `FLOOR * C`:
`THRESHOLD * C >= T * (1 + OFF_SERVICE + MAKE_WAY) + max(M, p * IDLE) + p * (n - 1) * (C + LEAVE) + FLOOR * C`, with
`T` a travel (`DETOUR` times the network's diameter by shortest distance, at an energy per metre of
`1 + p * (1 / v + o / s)`: the arc's length, the depletion at the arc cap under the default depletion, plus idle power `p`
over the time of a metre at the slowest speed `v`, `v_max * FLOOR` under the default profile that slows with the level
(W60) or the lowest speed limit, and over the overhead `o` of a stop at each node, accelerating and braking at the scaled
limits plus 2.0 for a turn, spread over the shortest arc `s`), `M` a mission (two travels, idle power over its two
services, the longest pick or put time plus the vehicle's load or unload time, and over `WAITS` of traffic waits), an
idle stretch `p * IDLE`, the way to a station one travel, and, before a place at a full station (W62), idle power over
every other vehicle of the fleet charging from zero to full ahead of it one place at a time (`C` each at the default
recharge rate, plus `LEAVE` to leave the place), `OFF_SERVICE` move off a service node and `MAKE_WAY` make-way moves or
step-asides. Values: `THRESHOLD = 0.7`, `DETOUR = 2.0`, `FLOOR = 0.1`, `WAITS = 200.0`, `OFF_SERVICE = 1`,
`MAKE_WAY = 2`, `LEAVE = 50.0`, `IDLE = 2000.0`. Make-way moves, step-asides, waits and idle stretches have no a-priori
bound: those are stated allowances. Over seeds 100000 to 100199, 114 worlds draw a low battery; 111 are mapped (median
7.2 times the drawn capacity, from 3.0 to 30.6) and 3 are undersized; in the mapped worlds no vehicle falls below 0.459 of
its capacity in any of the 1,200 runs, 453 charges start in 55 worlds and a vehicle queues at a full station 116 times.
`THRESHOLD = 0.7` is chosen so that charging stays common. Like for like (the mapping above, its 111 mapped worlds of
100000 to 100199, `ReservationController`, shortest; fix round 1): at 0.5 vehicles charge in 2 worlds (3 charges, no
queueing), at 0.7 in 37 (81 charges, 15 entries into `CHARGING_WAIT`); neither depletes a battery.

Undersized worlds (`UNDERSIZED`, kept with their drawn batteries, for the failure path): **100017, 100041, 100087**,
each failing `battery_depleted` under all six runs with drawn batteries; 100017 is also a pinned safety run.

The monitor on the new layer: the travel wrapper of each fleet is `fleet.executor.travels.travel`; parking places follow
`parking.reserved` (taken at the decision), `parking.entered` (the arrival), `parking.left` and `parking.released` (given
back), and a release with reason `preempted` (a move cut short by a mission or a charge, W47) counts as the end of the
travel there; a trip to park is checked for a vehicle without a mission in progress (the replayed `mission`); a vehicle
in `TRAFFIC_WAIT` without an open wait stands out a retry delay and travels nowhere (W28); a blocker's disposition in a
stuck report is `IDLE` for a replayed `IDLE`, `TRAFFIC_WAIT` without an open wait (W61) or `CHARGING_WAIT` (W48), as
`traffic.disposition_of` has it (W19). After every event it also checks `PalletInvariants` and that each vehicle's state
durations sum to the time observed. The closing check of the failure instant (`Monitor.at_failure`) is unchanged and
its tests pass on the migrated worlds.

**`tests/intralogistics/test_random_worlds.py`** (classification written before the tests were changed):

| Tests | Class |
|---|---|
| `test_world_spec_is_deterministic_per_seed`, `test_no_world_has_two_nodes_at_one_position`, `test_every_world_has_vehicles_in_every_fleet`, `test_the_features_are_named_once` | kept as is |
| the monitor's tests of the layout (`..._ignores_node_capacity`, `..._built_network_that_differs_...`, `..._move_on_an_arc_the_spec_lacks_...`, `..._node_capacity_the_layout_resolves_wrongly`, `..._zone_the_layout_resolves_wrongly` (4)), the traffic-report mutants of `test_a_wrong_or_missing_traffic_report_is_a_violation` on world 26 | kept: the same worlds and mutants on the new layer; the mutants that ran world 26 with ample batteries run it mapped |
| `test_a_world_reproduces_the_run_both_modes_agreed_on` (5; renamed `test_a_world_reproduces_its_pinned_run` in fix round 1), `test_a_run_of_the_safety_check_returns_with_no_violation` (5) | re-pinned on the new layer (fingerprints, failures, features) |
| the parking mutants (`_slot_given_back_at_the_decision`, `_every_slot_given_back_twice`, `_slot_given_back_after_arrival`, `_no_slot_ever_taken`, `_fail_at_the_first_trip_to_park`) and their tests | restated on the new layer's places (`ParkingArea.reserve`, `arrive`, `leave`, `Fleet.send`), re-pinned |
| `test_a_segment_granted_against_a_body_is_a_violation`, `test_an_open_wait_with_no_report_is_a_violation[_no_scan...]`, `test_a_victim_staged_in_the_round_before_an_unresolved_one_does_not_move` (2) | the same assertion on another seed that shows the case on the new layer |
| the reversal tests (`REVERSAL`, `REFUSED`) and the both-directions mutants | restated: no random run of the new layer shows the case (below) |
| the hole runs (36), the eager-rule test | re-derived: 16 kept, 20 replaced (below) |
| `test_the_monitor_takes_the_body_as_it_arrived_from_its_entry_at_the_re_claim`, `test_a_state_that_ends_when_the_segment_is_granted_again_is_a_violation`, the failure-instant tests | kept: the world of a segment claimed again twice is the migrated `traffic_support.claimed_again_twice` (one `Fleet`) |
| new: `test_world_spec_draws_are_those_taken_before_the_new_layer`, `test_the_battery_mapping_keeps_the_draws_and_only_ever_raises_a_low_capacity`, `test_an_undersized_world_runs_out_of_battery_and_the_same_world_mapped_does_not`, `test_the_measures_of_a_run_count_its_events`, `test_a_replacement_hole_run_needs_the_fix_of_its_hole` (20; was `..._shows_the_case_of_the_run_it_replaces` before fix round 1), `test_a_both_directions_state_that_admission_does_not_read_lets_a_second_holder_in`; fix round 1: `test_a_battery_emptied_while_queued_fails_the_run_whatever_the_router` (3), `test_the_battery_mapping_refuses_a_share_that_is_not_positive`, `test_a_mapped_world_charges_queues_at_a_full_station_and_reaches_its_end` (100005 reservation shortest: 3 charges, 2 entries into `CHARGING_WAIT`), `test_the_monitor_reports_a_pallet_reservation_owned_by_a_mission_that_is_over`, `test_the_monitor_reports_state_durations_that_do_not_sum_to_the_time` | — |

Changes in `test_random_worlds.py` (every run is now a run of fleets, buffers and requests with the battery mapping, plan
1c Task 13; the cause column names what else moved):

| Test | Old | New | Cause |
|---|---|---|---|
| `test_a_world_reproduces_the_run_both_modes_agreed_on` | `FINGERPRINTS` 26 `f5211b02...`, 88 `5441f430...`, 182 `cadae6a2...`, 236 `68b839d8...`, 272 `589f4df5...`; `FAILED` 26 `battery_depleted` 288.874, 182 `deadlock` 381.973, 236 `deadlock` 739.746, 272 `battery_depleted` 291.151; features with `charging` (26, 182, 236), "an order cancelled" (88), "a make-way move" (236), "a passing segment held by two" (272) | `b9fabbd3...`, `168e211e...`, `817db6e3...`, `94b743c5...`, `3aec37c3...`; `FAILED` 182 `deadlock` 435.654, 272 `deadlock` 180.452; 26, 88 and 236 reach their end; features: 26 hold-back zone, second fleet, a zone held by two; 88 as before with "a request cancelled or a mission revoked"; 182 without `charging`; 236 block piece, one-way arc, a node of capacity 2 held by two; 272 recorded length, a make-way move | the new layer; no battery runs out under the mapping, and none of these runs charges. "Explicit and layout-built" (the plan) cannot hold: the explicit mode was removed with layout-only models, so each runs as built through the layout's `Explicit` (Deviations) |
| `test_a_run_of_the_safety_check_returns_with_no_violation` | 100017 `battery_depleted` 1179.271 `1462ea01...`; 100039 `battery_depleted` 396.785 `458bf45f...`; 100083 `battery_depleted` 321.627 `fcfb0ab7...`; 100040 `deadlock` 242.798 `522014bf...`; 100045 `battery_depleted` 487.968 `84443a3b...`; each run fails | 100017 `battery_depleted` 658.069 `aa3ff559...` (undersized); 100039 `deadlock` 501.632 `7c95593d...`; 100083 reaches its end `d8388949...`; 100040 `deadlock` 156.432 `ffe16478...`; 100045 reaches its end `8e30cd8c...`; `charging` now only in 100017's features (100039, 100083 and 100045 no longer charge), 100083 adds "a deadlock" | the new layer and the mapping |
| `test_an_open_wait_with_no_report_is_a_violation` | world 26 with ample batteries; `NO_SCAN_SEED` 9931677 | world 26 as mapped; `NO_SCAN_SEED` 9936206 (the first of 9936200 to 9936499 that shows the open wait a release unblocked) | 9931677 no longer shows it |
| `test_a_wrong_or_missing_traffic_report_is_a_violation` | the mutants of `AMPLE` on world 26 with ample batteries; the two parking mutants on world 88 | world 26 as mapped for all; the parking mutants on world 26 (88's run no longer parks) | `ample` removed; 88 no longer parks |
| `test_a_slot_given_back_while_its_agv_rests_parked_is_a_violation` | 619 `free` with ample batteries: P0, agv-a, 115.340 and 120.340 | 619 as mapped: P1, agv-a, 53.001 and 58.001 | the new layer |
| `test_a_trip_to_park_without_a_slot_is_a_violation_as_it_starts`, `test_a_trip_to_park_without_a_slot_at_the_failure_instant_is_a_violation` (4) | 619 `free` 86.385 `g0_0` agv-e; 88 `reservation` 137.397 `c03` agv-e | 619 `free` 47.521 `g0_0` agv-a; 26 `reservation` 158.079 `g0_0` agv-e | the new layer; 88 no longer parks |
| `test_a_segment_granted_against_a_body_is_a_violation` | seed 58; "ADMITTED against a body on a segment" | seed 54 (agv-a's holdings ignored); fix round 1 adds "PHYSICAL opposite directions on a segment" to the assertion, the kind's only test since the reversal tests were restated | 58 no longer shows the admission |
| `test_with_the_rule_undone_the_monitor_reports_the_admission_before_the_physical_conflict`, `test_with_the_rule_undone_an_admission_against_a_body_is_reported_without_a_physical_conflict` | REVERSAL: admission against agv-c's body on `g0_2~g1_0` at 471.171, then the physical conflict; REFUSED: one admission at 314.707 on `g1_1~g2_2` | one test, `test_with_the_rule_undone_the_monitor_reports_a_body_against_its_recorded_direction` (2 cases): with the rule undone each run reports only bodies against their recorded direction, from the first re-claim (REVERSAL 30.619 `c03~g1_0` agv-g; REFUSED 61.807 `c03~c04` agv-a) | on the new layer no vehicle asks for a segment against a body that reverses on it: none of 4,500 reservation runs searched with the rule undone (seeds 9934000 to 9934699 and 9935000 to 9935799, three routers) has an admission against a body; the vehicles still reverse on segments |
| `test_a_run_where_a_vehicle_reverses_on_a_segment_admits_no_vehicle_against_its_body` | both runs fail `deadlock` with no violation | both reach their end with no violation | the new layer |
| `test_a_both_directions_state_that_is_wrong_is_a_violation` | `_state_unread` on REVERSAL (first kind the admission, then a second holder); `_state_on_passing_segments` on 4400003 shortest | `_state_unread` moved to `test_a_both_directions_state_that_admission_does_not_read_lets_a_second_holder_in`, on the world of a segment claimed again twice with the whole monitor (B a second holder of `U~V` at 20.5, the first violation; the traffic invariants of that world switched off); the passing mutant on 9936000 shortest; the three other mutants on REVERSAL as before | REVERSAL has no second claimant of a segment in the state; 4400003 shows no state on a passing segment |
| `test_a_run_with_a_gate_waiver_...`, `test_a_run_with_a_wait_behind_a_reported_wait_...` (36) | `HOLE_OUTCOMES`: 14 reach their end, 22 fail (19 `battery_depleted`, 3 `deadlock`) | every hole run reaches its end, quiescent, with no violation (`assert_hole_run`); 16 kept, 20 replaced (`REPLACED`, below); `HOLE_OUTCOMES` removed | the mapping leaves no `battery_depleted`; the 20 that fail all fail `deadlock`, which the mapping does not touch, and are replaced (plan) |
| `test_a_controller_that_reports_waits_stuck_too_eagerly_does_not_clear_the_hole_runs` | 28 runs (`ENDED_EARLIER` 8 left out) | 7 runs (fix round 1; 24 with the first choice of replacements): 4 kept runs and the 3 replacements under `StandardTrafficPolicy`; `EAGER_UNSEEN` lists the 12 kept runs and the 17 replacements in worlds of `WaitOnly` that do not show the eager rule's fault | the new layer; the replacements chosen by mutation (below) |
| `test_a_victim_staged_in_the_round_before_an_unresolved_one_does_not_move` | 100021 shortest agv-b 465.021; 100029 shortest agv-g 859.984 | 100059 shortest agv-a 516.902; 100076 shortest agv-d 606.453 | the two runs no longer stage a step aside before an unresolved round |
| `test_the_monitor_finds_the_deadlock_a_failure_reports`, `test_a_deadlock_failure_with_no_report_is_a_violation_at_the_failure` | 100040 fastest, failure at 242.798 | 100040 fastest, failure at 156.432; assertions unchanged | the new layer |

The hole runs. Kept (they reach their end): 8102359 c, 100281 s and f, 7700058 s, f and c, 4109344 s, 4300647 f, 4301217
s, 500198 f, 4320963 c, 4317874 s, f and c, 4411303 s, 4412497 f. Replaced, as re-chosen in fix round 1 (each failed
`deadlock` at the instant given; the replacement from 9933000 on, under the same router, reaches its end and needs the
fix of its hole, `test_a_replacement_hole_run_needs_the_fix_of_its_hole`):

| Replaced | Failure | Replacement (fix round 1) | First choice (part 4) | Policy of the replacement's world |
|---|---|---|---|---|
| 7702388 shortest (hole A) | 158.595 | 9933246 shortest | 9933164 fastest | `WaitOnly` |
| 8103231 shortest | 348.157 | 9933008 shortest | 9933153 shortest | `WaitOnly` |
| 7701490 fastest | 522.306 | 9933024 fastest | 9933064 fastest | `WaitOnly` |
| 4100399 congestion | 248.873 | 9933162 congestion | 9933042 congestion | `StandardTrafficPolicy` |
| 4102230 shortest | 326.836 | 9933017 shortest | 9933162 shortest | `WaitOnly` |
| 4103675 fastest | 385.097 | 9933172 fastest | 9933094 fastest | `WaitOnly` |
| 4106591 shortest | 423.637 | 9933023 shortest | 9933180 shortest | `WaitOnly` |
| 4106711 congestion | 659.947 | 9933263 congestion | 9933149 congestion | `StandardTrafficPolicy` |
| 4109857 fastest | 341.861 | 9933174 fastest | 9933107 fastest | `WaitOnly` |
| 4109857 congestion | 342.869 | 9933276 congestion | 9933192 congestion | `StandardTrafficPolicy` |
| 500064 congestion | 363.394 | 9933187 congestion | 9933263 congestion | `WaitOnly` |
| 4310551 congestion | 424.256 | 9933031 congestion | 9933276 congestion | `WaitOnly` |
| 4312795 shortest | 287.989 | 9933041 shortest | 9933182 shortest | `WaitOnly` |
| 4315085 fastest | 183.151 | 9933293 fastest | 9933123 fastest | `WaitOnly` |
| 4316274 shortest | 259.863 | 9933087 shortest | 9933186 shortest | `WaitOnly` |
| 4410006 shortest | 403.725 | 9933142 shortest | 9933211 shortest | `WaitOnly` |
| 4410659 fastest | 875.223 | 9933041 fastest | 9933283 fastest | `WaitOnly` |
| 4410659 shortest | 652.574 | 9933222 shortest | 9933289 shortest | `WaitOnly` |
| 4411325 congestion | 103.151 | 9933295 congestion | 9933280 congestion | `WaitOnly` |
| 4411943 congestion | 86.303 | 9933336 congestion | 9933294 congestion | `WaitOnly` |

The first choice of part 4 showed the case by an end state (a waiver with waits open at the end; a wait open at the end
behind a reported wait). The review of part 4 (Important 4) found that only 3 of those 20 needed a fix: with the check
of the sleeping waits undone (`ReservationController._check_asleep` a no-op, hole A's fix), with the cascade of a
stuck report undone (`_report_stuck` reporting the wait alone, hole R's fix), or both, the other 17 and the 16 kept runs
stay clean. Fix round 1 chooses by mutation. Mutation evidence, seeds 9933000 to 9933359, `ReservationController`, the
three routers (1,080 runs; `/tmp` scripts, not in the repository): 39 runs reach their end and report "open wait with
no report" with a fix undone; 35 are in worlds of `WaitOnly` (34 with the check alone undone, 9933187 congestion only with
both); 4 are under `StandardTrafficPolicy` (9933162 shortest and congestion, 9933263 and 9933276 congestion), only with
both undone. No run reports with the cascade alone undone: the check of the sleeping waits also reports the waits behind
a stuck one, so the two fixes cover each other, and a hole R replacement is one that reports with both undone. No run
that needs the check has a gate waiver (9933164 fastest, the only run with a waiver and waits open at the end, needs
neither), so hole A's replacement shows the check, not the waiver. The replacements are taken from the 39 under the
router of the run they replace, distinct seeds but 9933041 (shortest and fastest). The test undoes the check for hole A,
the check and the cascade for hole R, and asserts the open wait with no report; the 36 hole runs still reach their end
with both fixes. The eager-rule test now runs 7 runs (4 kept, the 3 `StandardTrafficPolicy` replacements):
`EAGER_UNSEEN` adds the 17 replacements in worlds of `WaitOnly`, which show no fault of that rule.

**`tests/intralogistics/test_capacities_and_counters.py`** (the random-world tests part 3 left to this part):

| Test | Old | New | Cause |
|---|---|---|---|
| `test_a_random_world_writes_no_constant_in_a_delta_and_counts_every_traffic_event` | seeds 9930309 and 9930019 | 9930319 and 9930019 | 9930309 now fails `deadlock`; 9930319 is the only world of 9930000 to 9930399 with two fleets, two chargers and two parking areas that reaches its end with waits, stuck waits and deadlocks |
| `test_the_counters_are_kept_without_subscribers` | 9930406, counters (58, 13, 38) | 9930406, counters (32, 7, 25) | the new layer; the run still ends with an unresolved deadlock after a resolved one, with stuck waits |

**`tests/intralogistics/test_layout_safety.py`**: `test_clean_runs_exit_zero_and_are_counted` (worlds 5 and 6) no longer
has six `battery_depleted` failures (world 5 is mapped): no run fails, and the measures lines are asserted
(`ReservationController` runs 6: 6 reach their end, 1,600 arcs, 156 waits, 19 resolved deadlocks, 2 stuck waits, 105
missions, simulated time 4,431). New: `test_a_failure_that_is_a_defect_of_the_worlds_exits_one` (3 kinds) and
`test_a_battery_failure_of_an_undersized_world_and_a_deadlock_are_outcomes`. The other tests are kept as they are.

**`benchmarks/layout_safety.py`** prints, beside runs, events and failures by kind, the runs that failed with a kind
that is a defect of these worlds (`stalled` or `invalid_decision` in any world, `battery_depleted` outside
`UNDERSIZED`; each such run makes the exit status 1 and is listed), the undersized worlds of the range, and the measures
for all runs, for the `ReservationController` runs, for the runs of the undersized worlds and for the
`ReservationController` runs of the other worlds. `benchmarks/README.md` says so.

**`tests/intralogistics/traffic_support.py`**: `legacy_world`, `LegacyTravelWorld` and `legacy_claimed_again_twice`
are removed (no user left); `LegacyStillFleet` stays for `test_coordinator.py`, `test_idle_power.py` and
`tests/layout/test_traffic_fields.py` (Tasks 14 to 16).

**Fix round 1 (review of part 4, `task-13-4-review.md`).** The two defects that part 4 had found with drawn batteries
and left open are fixed, each in a commit of its own with tests that fail before the fix:

| Commit | Defect | Fix | Tests |
|---|---|---|---|
| `08cfe5b2` | On a one-way network a vehicle queued at a full station (W62), or standing out a mission's retry delay (W61), could be moved off a service node or out of the way to a node from which its station or its mission's origin has no route; its next travel raised `ValueError` "... a travel its fleet validated" (the reviewer's probes `probe_a1.py`, `probe_a2.py`; seen in part 4 on 100019 `reservation` fastest with drawn batteries) | `MissionExecutor.reaches_next(agv, node)`: whether the router finds a route from `node` to where the vehicle must go next (the station of a queued or reserved charge, purpose `charging`; the origin of the mission whose delay it stands out, purpose `travel`); `View.standard_target` and `Coordinator.make_way` leave out a node it is false for and search again, and `make_way` refuses such a given target: the rule of `d55932b1` | `test_stock_slots.py`: `test_a_vehicle_queued_at_a_full_station_is_not_moved_off_a_service_node_where_it_cannot_reach_the_station` (rest slot, the queued `v1` waits on `S`, charges at 80.0, then rests on `D`), `test_a_vehicle_queued_at_a_full_station_makes_no_way_to_a_node_where_it_cannot_reach_the_station`, `test_a_vehicle_in_its_retry_delay_makes_no_way_to_a_node_where_it_cannot_reach_its_mission` (W61) |
| `7446ed5f` | With a router that costs by time, a vehicle whose idle power had emptied its battery at rest got no route: its travel raised `ValueError` (100039 `free` fastest and congestion, drawn batteries), or the round left it idle and the run returned as completed with a request open (`probe_b2.py`), where `ShortestDistanceRouter` failed it `battery_depleted` (W8, W60) | controller ruling: an empty battery ends the run as `RunFailure(battery_depleted)` whichever router is used. `AGV._fail_if_emptied`: when the idle power drained since the level was last accounted overdraws the battery, `accrue_idle_power` is called and fails the run; otherwise nothing is accounted or emitted. A travel that finds no route (before it returns `NO_ROUTE`), the view's route queries (`route_cost`, `energy`, `standard_target`) and the fleet's route checks call it. A vehicle nothing looks at keeps the lazy rule (stage 1 review M7). A level exactly at 0 within the tolerance, not overdrawn, still gives `NO_ROUTE` under a router by time (not met in any run) | `test_stock_slots.py`: `test_an_idle_vehicle_emptied_by_idle_power_fails_the_run_when_a_request_looks_at_it` (3 routers; `battery_depleted` at 20.0, cause `idle`), `test_a_vehicle_emptied_while_queued_at_a_full_station_fails_the_run_when_its_charge_travel_starts` (3 routers); `test_random_worlds.py::test_a_battery_emptied_while_queued_fails_the_run_whatever_the_router` (100039 `free`, drawn batteries, 3 routers: `battery_depleted` at 567.619) |

Neither fix changes a run of the gate (its output is the same, event for event) or a pin of the random-world tests.

**Fix round 2 (re-review, `task-13-4-rereview.md`).** Commit `41fa134f` closes two gaps of `7446ed5f`:
`Coordinator.make_way` asked the router with no check, so an overdrawn idle blocker asked to make way failed
`battery_depleted` (at 3.0 by a direct call, at 6.531 by a mission through its node) under the shortest-distance router
and let the run return under a router by time; and a level of exactly 0, not overdrawn, still gave no route under a
router by time (a 5 m leg from a level of 5: `ValueError` at 53.05; an idle drain of exactly the level, or an idle
vehicle set at 0: the run returned with the request open). Controller ruling: a vehicle at level 0 that is asked to
travel, or that a route query is about, is emptied (W60: a run that starts at rest with a level of 0 fails), in the
same places as the overdraw check and before the make-way search, except a vehicle that stands on the node of a
charging station of its fleet, which can charge without moving. `AGV._fail_if_emptied` fails it with cause `idle` when
an idle drain took the level to 0 (accounted first) and the new cause `empty` otherwise (0 needed, no arc). Tests,
`test_stock_slots.py`: `test_an_idle_blocker_emptied_by_idle_power_fails_the_run_when_asked_to_make_way` (2 forms x 3
routers), `test_a_battery_at_exactly_zero_fails_the_run_whatever_the_router` (3 forms x 3 routers: 53.05, 10.0, 20.0),
`test_a_vehicle_at_zero_on_its_station_is_charged_not_failed` (3 routers); the time-based cases fail before the fix.

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/intralogistics/test_run_failures.py::test_the_builders_vehicle_at_rest_with_an_empty_battery_fails_the_run` (2) | `battery_depleted` at 22.8 at the start of the charge travel: detail `needed` 5.0, cause `arc`, arc `WH_B_IN->N3`, distance 5.0, route `(WH_B_IN, N3, N2)` | `battery_depleted` at 22.8, the same instant, at the charging slot's route query: `needed` 0.0, cause `empty`, arc None, distance 0.0, route `()`; level, node, vehicle, holdings and the absence of a stalled segment as before | the ruling above (fix round 2) |

The `battery_depleted` rule of fix rounds 1 and 2 changes runs under the default router too: a view route query, a
make-way request or a fleet command that checks routes fails a vehicle that is already overdrawn, or at 0 off a
station, under every router, where before only an event that read or changed its level did. Re-review probe, under
`ShortestDistanceRouter` and `NearestIdle`: `vehicle-0` full on `N1`, `vehicle-1` on `N3` at 10 with an idle power of
1.0, a request at 20.0; before, the run returned at 45.295 (vehicle-0 served the request, vehicle-1 was never
accounted); now it fails `battery_depleted` at 20.0 (vehicle-1, cause `idle`), because dispatch asks its route cost.
`docs/guides/intralogistics.md` (the paragraph on `AGVType.idle_power`, line 295) still states the old rule, "a vehicle
whose idle power empties its battery while it stands idle fails at its next event that reads or changes the level
... and not at all if no such event comes"; Task 19 updates it. No run of the gate changes:
`benchmarks/layout_safety.py --worlds 100 --first 100000` on `41fa134f` prints the output recorded in the gate section,
line for line but the wall-clock time (50 s), exit status 0. Whole suite with coverage after the round: 7335 passed,
1 skipped, coverage 99.13 %, 147.52 s; `ruff check`, `ruff format --check` (493 files) and `ty check src` clean.

**Fix round 3 (second re-review, `task-13-4-rereview2.md`).** Commit `b44fb3ba`. The second no-route path of a trip,
after a step aside (`travel.py`, the route back to the goal), had no check: a step aside that left the level at exactly
0 failed `battery_depleted` under the shortest-distance router (at the stall check of the next arc) and ended the
travel `NO_ROUTE` under the routers by time. And the exception of fix round 2 for a vehicle at 0 on the node of a
charging station of its fleet covered every caller, so the outcome there still depended on the router (the
re-review's probe: queued at 0 on a full station's node under `ReservationController`, the shortest-distance router
failed at 0.0 and the routers by time returned at 30.0 with both vehicles waiting; a direct `make_way`, failure at 1.0
or `False`; dispatch, failure at 20.0 or a run that returned). Controller ruling: the exception covers route queries
only, which answer that no route leads from there to another node, under every router (no failure; the vehicle can
still charge where it stands); a request to move such a vehicle (`Coordinator.make_way`, the two no-route paths of a
trip, `View.standard_target` and so the W62 move off a service node) fails `battery_depleted` under every router.
`AGV._fail_if_emptied(moving=True)` is the check of a request to move, `AGV._stranded_on_station` the answer of a
route query (`View` route queries, `Fleet._reachable`). Tests, each under the three routers: `test_travel.py::
test_a_step_aside_that_empties_the_battery_fails_the_run_when_the_travel_routes_again` (`battery_depleted` at 67.698);
`test_stock_slots.py`: `test_a_vehicle_at_zero_queued_on_a_full_stations_node_fails_the_run_when_it_must_move` (with
and without a rest slot, at 0.0), `test_a_vehicle_at_zero_on_its_stations_node_asked_to_make_way_fails_the_run` (both
controllers, at 1.0), `test_a_route_query_about_a_vehicle_at_zero_on_its_stations_node_finds_no_route` (both
controllers: the run returns at 20.0 with the request open). 14 of their cases fail before the fix; the cases that pass
before are the ones where the shortest-distance router already did what every router now does. No expectation of an
existing test changes. The cause of one failure may still depend on the router: where the shortest-distance router
finds a route the travel fails at its first arc (cause `arc`, the arc and its energy), where a router by time finds
none it fails at the no-route path (cause `empty`, no arc), at the same instant and of the same kind.
`benchmarks/layout_safety.py --worlds 100 --first 100000` on `b44fb3ba`: the output recorded in the gate section, line
for line but the wall-clock time (49 s), exit status 0. Whole suite with coverage after the round (on `b44fb3ba`, with
Task 14's two commits under it): 7300 passed, 1 skipped, coverage 99.06 %, 162.28 s; `ruff check`, `ruff format
--check` (495 files) and `ty check src` clean. The coverage was 99.13 % after fix round 2, before Task 14's commits;
which change took it to 99.06 % was not measured (Minor 8 of the review of this part expected the old layer's lines
to lose coverage as tests leave it). The headroom over the floor is 0.06 points.

Controller rulings recorded for Davide's confirmation (the review's Important 3), in the form of the exemption of
13.1. The fixes `7de6fc5c` and `11ae8dc2` amend design rules; they were made as the smallest fix of two livelocks the
random worlds found (100280 and 9933007 never returned):

1. **The make-way chain rule of 0.18.0** (spec §7.9, §7.10; `Coordinator.make_way`). Before: a vehicle's chain of
   make-way moves ended when it started a mission or became idle where it blocked no wait. Now: it ends when the vehicle
   starts a mission or is idle where it blocks no wait *and may stay there*, off a service node; while it lasts, the
   nodes it made way from are no rest target either (`View.standard_target`, and `NearestParking`'s areas).
2. **The "no target" exception of ruling 23 and W56.** A vehicle that must move off a service node and has no target
   stays there (ruling 23). Since the chain rule, the nodes of the vehicle's chain are not offered, so a vehicle may
   stay on a service node while a free rest node exists: when that node is one it made way from in its current chain
   (the new test of `7de6fc5c` ends with `a` idle on the sink's node `S2` and `P` free). It keeps the chain, and so the
   exception, until it starts a mission or rests elsewhere.
3. **A new public query, `View.made_way_from(agv)`** (26 queries): the nodes of the vehicle's current chain.
4. **An empty battery fails the run when a decision looks at the vehicle's route** (fix rounds 1 and 2): a vehicle
   whose idle power has overdrawn its battery, or whose level is exactly 0 off the node of a charging station of its
   fleet, fails `battery_depleted` at the first travel that finds no route, view route query (`route_cost`, `energy`,
   `standard_target`), fleet route check or make-way request about it, under every router; a vehicle that nothing
   looks at keeps the lazy rule. This changes default-router runs (above) and the rule the guide states (Task 19).
   Fix round 3: a vehicle at exactly 0 that stands on the node of a charging station of its fleet is not failed by a
   route query, which answers that no route leads from there to another node under every router (it can charge in
   place); a request to move it (a make-way request, a trip that finds no route, the standard search for a rest move,
   the W62 move off a service node) fails `battery_depleted` under every router. The level-0 rule does not read
   whether the profile can move the vehicle: a type not slowed by its level (W52) at 0 also fails at the first such
   decision. The rule also reaches the 0.18.0 layer's travels until Task 18 removes it (`travel.py` is shared).

Risks the review names, open: a vehicle left on a service node with a chain keeps it until it starts a mission or rests
elsewhere, so a later make-way request cannot use the node it came from (a wait reported stuck where before there was a
livelock); and the fixes remove the exchange of period one only: an exchange over two rest nodes is not excluded by an
argument, and none was met (no run that did not return among the gate's 1,200 runs after this fix round, nor among the
900 of the hole search of part 4, run after its own fixes). Task 19 should name the three rules in the docs. `d55932b1` narrows spec §7.9's standard search for a step
aside without a target; that is a plain correction.

The undersized worlds after the fixes: with every battery drawn, seeds 100000 to 100099 (60 low worlds, 360 runs) give
250 runs that reach their end, 21 `deadlock`, 84 `battery_depleted`, no raise and no violation, and 5 runs that do not
return within 40 s: 100008 `reservation` shortest and fastest and 100059 `free` with the three routers, where the
vehicles charge and rest in turn for ever (a rest move takes them back under 0.7 of a drawn capacity, the case
`ThresholdThenFull`'s docstring warns of, which the mapping's bound excludes; not a defect). The worlds whose six runs
all fail `battery_depleted` are 100017, 100023, 100039, 100041, 100058 and 100087. The undersized worlds stay 100017,
100041 and 100087: chosen in part 4 by that rule, before the fixes, from the worlds then failing six of six; they run
the same now, and the rule no longer leaves out a world for a defect (none raises). 100039, which raised before the
fixes, is now pinned as a failure run (above).

Minor findings of the review addressed: the mapping's docstring states what the bound leaves to the slack (the time a
vehicle ahead takes to reach the station while its place waits, the unloaded travels of a mission given up and
retried) and the condition that keeps a run finite (`(1 - THRESHOLD) * C` above a rest move), and the mapping raises
`ValueError` for a share that is not positive; the monitor's two new checks have tests (a mission read as over, a state
duration short by 0.5); "PHYSICAL opposite directions on a segment" is asserted again; a mapped run that charges,
queues and reaches its end is pinned (100005); the threshold figures are like for like; the parity test is renamed;
`NearestParking`'s docstring is rewrapped. Not addressed (follow-ups): one search per excluded node in the step aside
and the rest searches (Minor 6), floors as options of the safety script (7), the coverage headroom (8, 99.13 % now; the
missed lines are in `FleetCoordinator`), a replacement for `agv.move_interrupted` in the congested replay (9), and
`Rest` holding two slot objects (10).

### Task 14: coordinator and fleet tests on missions and requests (W30, §5.3 to §5.5, §5.8)

Base `308434f5`. Each module was classified here before it was edited (`test_fleet.py` is new). The classes: **kept**
(restated on the new layer with its times; the module named holds it), **covered** (a module of part B, or of Task 13,
already tests the behaviour on the new layer, named), **deleted** (the design removes the behaviour; the item is
named), **old layer** (attaches `FleetKPIs`, `TrafficKPIs` or `FleetTimeSeries`: stays on `FleetCoordinator`, Task 16
migrates it). The translation of a scenario follows the migration rule of the plan's Global Constraints: a warehouse
that was the origin of the order is a source `Buffer` on its bay with the warehouse's pick time, the destination a sink
with its put time (two plain buffers with `initial=` where the test counts stock); an order of `n` units is a transport
request of one pallet opened at the same time, through a `Coordinator` whose controller is 0.18.0's default
(`NearestIdle`, `StayInPlace`, and `ThresholdThenFull(threshold=0.2)` when the model has a station, the type's
`low_battery_threshold`); a test that drove `StillFleet` (no make-way) uses a `Fleet` without a coordinator and
`Fleet.assign` at the same time. The vehicle's load and unload times are its base time of the services, so a pick-up
lasts the warehouse's pick time plus the load time, as in 0.18.0. Every vehicle of a test shares one `AGVType` object
(W29); no test of this task has vehicles of different types.

#### Classification of `tests/intralogistics/test_coordinator.py` (95 functions, 110 collected)

Counts by function: 37 kept, 2 covered, 55 deleted, 1 old layer (95). The row of
`TestCancelWithCargoReturn::test_cancel_with_cargo_navigates_and_puts` was missing from the first version of this
table (review of Task 14, Important 2).

| Test (class) | Class | Where, or the design item |
|---|---|---|
| `TestBasicLifecycle::test_full_order_lifecycle` | kept | `test_coordinator.py::test_a_request_is_served_and_its_mission_runs_through_its_times` (the timestamps are the request's and the mission's) |
| `TestBasicLifecycle::test_agv_returns_to_idle`, `test_agv_state_transitions`, `test_agv_current_node_updated` | kept | the same test (states from `agv.state_changed`, not a patched `transition_to`) |
| `TestBasicLifecycle::test_inventory_changes` | kept | `test_coordinator.py::test_a_pallet_moves_from_one_buffer_to_the_other` (two plain buffers, `initial=`) |
| `TestBasicLifecycle::test_create_order_sets_created_at` | kept | `test_coordinator.py::test_a_request_records_the_time_it_was_opened` |
| `TestBasicLifecycle::test_no_agv_available_queues_order` | kept | `test_coordinator.py::test_a_second_request_stays_open_while_the_only_vehicle_is_busy` (`coordinator.requests`, not `_pending_queue`) |
| `TestCancellation::test_cancel_pending_order` | kept | `test_coordinator.py::test_an_open_request_is_cancelled` |
| `TestCancellation::test_cancel_mid_travel_before_pickup`, `test_an_order_cancelled_at_the_instant_of_its_dispatch_stays_cancelled` | deleted | cancellation of a started order (§5.3: a started mission cannot be revoked); revoking a confirmed mission in the instant of its confirmation is `test_fleet_commands.py::test_assign_then_revoke_in_one_instant_gives_both_reservations_back` |
| `TestCancellation::test_cancel_completed_order_is_noop` | kept | `test_coordinator.py::test_a_closed_request_cannot_be_cancelled` (changed: a `ValueError`, below) |
| `TestBattery::test_low_battery_after_mission_triggers_charge` | kept | `test_fleet.py::test_a_low_battery_after_a_mission_is_charged_at_rest` |
| `TestBattery::test_pre_arc_insufficient_energy_fails_the_run` | kept | `test_fleet.py::test_a_battery_that_cannot_cover_the_first_arc_fails_the_run` |
| `TestLifecycleHooks` (5 tests) | deleted | the coordinator's hooks (§5.8; `request.opened`, `decision.applied`, `mission.*` and `agv.state_changed` replace them) |
| `TestPendingQueue::test_second_order_completes_after_first` | kept | `test_coordinator.py::test_the_second_request_is_delivered_after_the_first` |
| `TestFleetMetrics` (3 tests) | kept | `test_fleet.py::test_a_vehicle_reports_its_utilization_and_time_allocation_after_a_mission`: `fleet_utilization`, `fleet_time_allocation` and `agv_report` go with `FleetCoordinator` (§5.8, a removed name), each vehicle reports its own; the fleet-level figures are `FleetKPIs` (Task 16) |
| `TestReplenishment::test_periodic_replenishment` | deleted | replenishment (§5.8, `ReplenishmentPolicy`) |
| `TestTravelCorrectness::test_no_path_mission_order_failed` | kept | `test_coordinator.py::test_a_request_without_a_route_stays_open` (changed, below) |
| `TestTravelCorrectness::test_loaded_travel_no_path_returns_cargo_to_origin` | deleted | load recovery (§5.3, §5.8; W42: the fleet validates both routes of a mission); its scenario is refused with `unreachable` in `test_travel.py::test_no_route_is_refused_when_the_mission_is_assigned` (Task 13) |
| `TestTravelCorrectness::test_two_agvs_on_a_line_both_complete` | kept | `test_coordinator.py::test_two_vehicles_on_a_line_both_deliver` |
| `TestTravelCorrectness::test_a_held_claim_delays_the_mission_until_released` | kept | `test_fleet.py` (same name); the blocker leaves through `Fleet.send(..., "rest")` |
| `TestTravelCorrectness::test_a_router_without_route_fails_the_order_cleanly` | kept | `test_coordinator.py::test_a_router_without_routes_leaves_the_request_open` (changed, below) |
| `TestTravelCorrectness::test_arc_speed_limit_passed_to_speed_profile` | kept | `test_fleet.py::test_an_arc_speed_limit_slows_the_mission` |
| `TestTravelCorrectness::test_initial_placement_acquires_traffic_resource` | kept | `test_fleet.py::test_the_starting_node_is_held_from_activation` |
| `TestTravelCorrectness::test_two_agvs_share_the_bays_of_a_diamond` | kept | `test_coordinator.py::test_two_vehicles_share_the_bays_of_a_diamond` |
| `TestTravelCorrectness::test_blocked_by_an_idle_agv_the_order_waits_and_the_run_ends` | kept | `test_coordinator.py::test_blocked_by_an_idle_vehicle_the_mission_waits_and_the_run_ends` |
| `TestTravelCorrectness::test_a_review_reroutes_when_an_alternative_exists`, `test_the_traveler_waits_and_then_proceeds` | kept | `test_fleet.py` (same names); the blocker of the second leaves through `Fleet.send(..., "rest")`; `clear_service_nodes=False` is dropped (removed, §5.8; no blocker stands on a service node) |
| `TestInterruptSafety::test_cancel_during_travel_comes_to_rest_at_the_first_node_it_can`, `test_cancel_keeps_only_what_the_body_overlaps` | deleted | cancellation of a started order (§5.3); where an interrupted move comes to rest and what it then holds are `test_places.py::test_a_rest_move_is_pre_empted`, `test_missions.py::test_a_mission_given_from_inside_the_move_it_interrupts_stops_it_at_the_next_node` and the stop tests of `test_travel.py` (Task 13) |
| `TestInterruptSafety::test_cancel_after_pickup_returns_inventory_to_origin`, `test_interrupt_during_pick_rolls_back_inventory`, `test_cancel_pick_wait_does_not_consume_later_restock` | deleted | cancellation of a started order and load recovery (§5.3, §5.8); a mission needs its pallet at a position, so no pick waits for stock (`Warehouse` removed, §5.8) |
| `TestInterruptSafety::test_completed_travel_keeps_destination_node_occupied` | kept | `test_fleet.py::test_a_concluded_mission_keeps_the_destination_node_held` |
| `TestCriticalBatteryAtTheGoal::test_critical_at_the_destination_delivers_then_charges` | kept | `test_fleet.py::test_a_vehicle_critical_at_its_destination_delivers_then_charges` (the type's `critical_battery_threshold` 0.05 is the slot's `threshold`, §5.7) |
| `TestChargingHookSignature::test_charging_hooks_receive_agv_and_station` | deleted | the coordinator's hooks (§5.8; `charging.started` names the vehicle and the station) |
| `TestOnLowBatteryOverride`, `TestOnLowBatteryReturnsNone` | deleted | `on_low_battery` (§5.8; the charging slot decides, §5.4) |
| `TestUnfulfillableOrderRetries` (2), `TestUnfulfillableOrderAllBusy` (2), `TestConfigurableRetryDelay` (2) | deleted | `max_dispatch_retries` and the pending retry loop (§5.8); a request no vehicle can serve stays open (the dispatch slots skip it, stage 2 ruling 21) |
| `TestResumeDeliveryRecovery`, `TestResumeDeliveryStranded`, `TestResumeDeliveryFallbackToReturn` (2), `TestResumeDeliveryFallbackChain` (2), `TestReturnToOriginRecoveryPath`, `TestReturnToOriginPhysicalReturn`, `TestDropCargo` (2), `TestReturnCargoToOrigin` (3) | deleted | load recovery (§5.3, §5.8: `LoadRecoveryStrategy`, `ReturnToOrigin`, `ResumeDelivery`, the dropped cargo and `on_cargo_dropped`) |
| `TestResumeDeliveryWithHooksAndCollector::test_resume_delivery_fires_hooks_and_collector` | old layer | attaches `FleetTimeSeries`; stays on `FleetCoordinator` for Task 16 (where it is, below) |
| `TestEventDrivenReplenishment`, `TestEventDrivenReplenishmentUnrelatedWarehouse` | deleted | replenishment (§5.8) |
| `TestFleetEdgeCases::test_fleet_utilization_empty_fleet`, `test_fleet_time_allocation_empty_fleet` | deleted | the fleet aggregates go with `FleetCoordinator` (§5.8, removed names) |
| `TestFleetEdgeCases::test_on_battery_low_hook_registration` | deleted | the coordinator's hooks (§5.8) |
| `TestInitialPlacementSkipsNodelessAGV::test_agv_without_node_skipped` | kept | `test_fleet.py::test_a_vehicle_without_a_node_is_not_placed` |
| `TestRepositioningAfterDelivery::test_agv_repositions_to_parking_after_delivery` | kept | `test_fleet.py::test_a_vehicle_goes_to_park_after_its_delivery` (`NearestParking` as the rest slot) |
| `TestRepositioningFailure::test_repositioning_fails_gracefully` | kept | `test_fleet.py::test_a_parking_area_without_a_route_leaves_the_vehicle_where_it_delivered` |
| `TestInterruptBeforePickup::test_interrupt_before_pickup_requeues` | deleted | the interrupt of a started mission and its re-queue (§5.3, load recovery); a give-up that returns a mission to its queue is `test_missions.py::test_a_given_up_travel_returns_its_mission_and_restarts_after_the_delay` |
| `TestOnIdleHookAfterInterrupt::test_idle_hook_fires_after_cancellation` | deleted | hooks and cancellation of a started order (§5.3, §5.8) |
| `TestChargeAgvNoStation::test_charge_no_station_available` | kept | `test_fleet.py::test_a_station_without_a_route_is_not_chosen` (and `test_stock_slots.py::test_threshold_then_full_answers_nothing_when_no_station_has_a_route`) |
| `TestChargeTravelFailure::test_charge_travel_fails` | kept | `test_fleet.py::test_a_charge_beyond_the_battery_fails_the_run` (changed threshold, below) |
| `TestFindReachableChargerEdgeCases::test_no_reachable_charger_all_unreachable`, `test_find_nearest_charger_unreachable` | covered | `test_stock_slots.py::test_threshold_then_full_answers_nothing_when_no_station_has_a_route` |
| `TestFindReachableChargerEdgeCases::test_charger_reachable_but_not_enough_energy` | deleted | energy diversion (§5.4, §5.7): the reference slot charges at the station of least route cost when the level covers none, `test_stock_slots.py::test_threshold_then_full_prefers_a_station_the_level_reaches` |
| `TestFindReachableChargerEdgeCases::test_find_reachable_charger_no_current_node`, `test_find_nearest_charger_no_current_node` | deleted | the private charger searches of `FleetCoordinator`'s default charging and `on_low_battery` (§5.4, §5.8) |
| `TestCancelWithCargoReturn::test_cancel_with_cargo_navigates_and_puts` | deleted | cancellation of a started order and load recovery (§5.3, §5.8): the cargo of a cancelled order driven back to its origin |
| `TestRepositioningBeyondTheBattery::test_a_repositioning_beyond_the_battery_fails_the_run` | kept | `test_fleet.py::test_a_rest_move_beyond_the_battery_fails_the_run` |
| `TestSubmitBeforeRun::test_submit_before_run_with_reservation_controller` | kept | `test_coordinator.py::test_a_request_opened_before_the_run_is_served_under_reservation` |
| `TestReleaseLifecycleRegressions::test_repeated_interrupts_finish_inventory_recovery` (12) | deleted | load recovery and cancellation of a started order (§5.3, §5.8) |
| `TestReleaseLifecycleRegressions::test_cancel_completed_order_during_repositioning`, `test_idle_hook_new_mission_keeps_tracking` | deleted | the coordinator's hooks (§5.8) |
| `TestReleaseLifecycleRegressions::test_builtin_saturated_retries_do_not_scan_compatible_backlog`, `test_custom_strategy_still_sees_busy_full_fleet_each_tick` | deleted | the pending retry loop and `DispatchStrategy.select(order, fleet, context)` (§5.8) |
| `TestReleaseLifecycleRegressions::test_ema_alpha_option` (2) | deleted | `OrderEMACollector` and the coordinator's `ema_alpha` and `default_metrics` (§5.8); a `Fleet` attaches no collector |
| `TestRouteCostRankings::test_dispatch_context_exposes_graph` | deleted | `DispatchStrategy.select(order, fleet, context)` and `DispatchContext` (§5.8); the dispatch slots read the view, `test_stock_slots.py::test_nearest_idle_takes_the_vehicle_of_least_cost_ties_by_id` |
| `TestRouteCostRankings::test_best_bay_ranks_by_router_cost`, `test_best_bay_asks_with_the_load_and_keeps_the_first_of_equal_or_unreachable_bays`, `test_a_mission_travels_to_the_bays_best_bay_picks` (2) | deleted | the best bay among several bays (§5.8 with `Warehouse`: a position has one node, so a mission has no bay to choose) |
| `TestRouteCostRankings::test_chargers_rank_by_router_cost` | kept | `test_fleet.py::test_stations_rank_by_the_routers_cost` |
| `TestRouteCostRankings::test_chargers_at_equal_cost_keep_the_order_of_the_stations` | kept | `test_fleet.py::test_stations_at_equal_cost_keep_the_fleets_order` |
| `TestRouteCostRankings::test_the_reachable_charger_estimate_rejects_an_invalid_route` | kept | `test_fleet.py::test_an_invalid_route_fails_the_charging_decision_naming_the_router`, after the fix below |

#### Classification of the other modules

`tests/intralogistics/test_fleet_events.py` (13 functions, 31 collected):

| Test | Class |
|---|---|
| `FleetReplay` (helper, imported by `test_motion.py`, `test_activation.py`, `tests/layout/test_binding.py`) | kept: compares the kinds `agv`, `fleet`, `coordinator`, `buffer`, and `order` while the old layer's tests use it (Task 18) |
| `test_every_order_status_assignment_emits` (13 cases), `test_status_sites_cover_every_reason` | restated as the sites of the request and mission events: `test_every_request_and_mission_site_emits` (opened, assigned, cancelled; confirmed, started, the five state changes, concluded, revoked) and `test_the_sites_cover_every_reason`; the order statuses and reasons go with `TransferOrder` (§5.8). The cases of load recovery, cancellation of a started order, retries and travels without a route are deleted with those items |
| `test_return_to_origin_status_event_carries_the_cleared_agv`, `test_load_recovery_changing_only_the_agv` (2) | deleted: load recovery (§5.8) |
| `test_agv_unassigned_on_cleanup` (3 cases) | `_delivered` kept as `test_the_vehicle_holds_its_mission_from_start_to_conclusion` (`agv.queue`, `agv.mission`); `_cancel_active` and `_travel_failed_loaded` deleted (cancellation of a started order; load recovery, W42) |
| `test_requeue_unassigns_the_order_then_the_agv` | deleted: the interrupt and re-queue of a started order (§5.3); a give-up's return to the queue is `test_missions.py` |
| `test_pending_redispatch_replay_at_intermediate_cursors` | kept as `test_open_requests_replay_at_intermediate_cursors`: `request.opened` and `request.closed` on the coordinator's `requests` replace `fleet.pending_changed` |
| `test_agv_fleet_owner_set_on_coordinator_construction` (2) | kept, on `Fleet`, as `test_agv_fleet_owner_set_on_fleet_construction` |
| `test_direct_transition_to_emits` | kept as is |
| `test_agv_placed_at_bound_node_and_on_direct_assignment` (2) | kept, on `Fleet` |
| `test_replay_equals_live_at_every_event_fleet` | kept, on `build_simple_system` with transfers, a cancelled request and a rest move cut short (the replenishment and the interrupt of a started order go, §5.8, §5.3) |
| `test_repeated_recovery_interruptions_keep_replay_consistent` (2) | deleted: load recovery (§5.8) |
| `test_pending_classification_callbacks_see_published_state` | deleted: the fleet's pending queue and its classification (§5.8, the pending retry loop); a `Fleet`'s `pending` is always empty |
| new | `test_the_events_of_one_transfer`: the sequence of one transfer, every event replayed against the snapshot |

`tests/intralogistics/test_entities.py` (16 functions, 17 collected): the helpers `SKU_A`, `_agv_type`, `_line_graph`
are kept as is (imported by `test_motion.py`, `test_resource_events.py`); `_system` returns the new layer (a
`Coordinator`, one `Fleet`, a source `WH-A` on `OUT` and a sink `WH-B` on `IN`); `_warehouses` goes.

| Test | Class |
|---|---|
| `test_kinds_ids_and_initial_state` | kept: kinds `buffer`, `agv`, `fleet`, `coordinator`, `charging_station`, `parking_area`, `node`; a request and pallets made before activation; the state fields of part B |
| `test_facility_snapshots_follow_their_resources`, `test_same_id_different_node_raises` | kept as is |
| `test_reserved_agv_names_rejected_and_custom_names_kept`, `test_shared_graph_two_fleets_one_binding_per_node`, `test_agv_moves_update_node_agvs`, `test_placement_bookkeeping_changes_no_entity_state`, `test_graph_nodes_order_stable_across_hash_seeds` | kept, on `Fleet` |
| `test_node_state_tracks_positions_and_reservations_during_a_run` | kept, on requests |
| `test_order_retired_on_terminal_status_only`, `test_cancelled_and_failed_orders_retire`, `test_discarded_mission_does_not_retire_its_order` (2), `test_direct_order_attached_at_submit`, `test_replenishment_orders_are_attached_and_retired` | deleted: the `order` entity kind (§5.8, §5.9: requests and missions are recorded by events and by the `coordinator` and `agv` state, not as entities), with replenishment and cancellation of a started order |
| `test_agv_order_kept_when_an_idle_hook_dispatches_the_next_mission` | deleted: the coordinator's hooks (§5.8) |
| `test_replay_equals_live_for_creation_and_retirement` | kept, on `build_simple_system`: no entity is retired in a run of transfers |

`tests/intralogistics/test_activation.py` (5 functions):

| Test | Class |
|---|---|
| `test_pending_activation_status` | kept as `test_requests_and_pallets_made_before_activation`: `PENDING_ACTIVATION` goes with `TransferOrder`; a request opened before activation is in the initial state and served at 0 |
| `test_submit_then_cancel_before_run_cancels` | kept as `test_a_request_cancelled_before_the_run_is_closed_at_once`: a cancellation before activation is applied at once, not deferred (changed, below) |
| `test_placement_conflict_raises_at_activation`, `test_a_fleet_built_after_activation_cannot_register_with_a_reservation_controller`, `test_placement_after_activation_runs_at_construction` | kept, on `Fleet` |

`tests/intralogistics/test_integration.py` (10 functions): on `build_simple_system` (the same five-node line, sources,
sinks, station at the centre, vehicles at `N1`).

| Test | Class |
|---|---|
| `TestFullMissionLifecycle` (4) | kept, on `system.transfer()` |
| `TestConcurrentOrders::test_all_orders_complete` | kept as `test_all_transfers_are_delivered`: three vehicles, five transfers |
| `TestReplenishmentPolicy::test_replenishment_triggered` | deleted: replenishment (§5.8) |
| `TestOrderCancellation::test_cancel_mid_mission` | deleted: cancellation of a started order (§5.3) |
| `TestTrafficManagement::test_no_deadlock` | kept, on the builder with `ReservationController(node_capacity=2)` and `agv_length=1.0` |
| `TestWarehouseStockout::test_pick_waits_for_put` | deleted: a pick that waits for stock goes with `Warehouse` (§5.8); a mission needs its pallet at a position |
| `TestBuildSimpleSystemE2E::test_build_simple_system_order_completes` | kept |

`tests/intralogistics/test_logging.py` (2 functions):

| Test | Class |
|---|---|
| `test_intralogistics_transitions_are_events` | kept, on `build_simple_system`: no log of `Fleet`, `MissionExecutor`, `Coordinator`, `AGV`, `Buffer`, the traffic controller or the facilities in a clean run, and none from the round |
| `test_disable_component_suppresses_its_logs` | kept on the new layer's warning: a wait reported stuck under `ReservationController` (the 0.18.0 messages of an unreachable repositioning go with `RepositioningPolicy`, §5.8) |

#### A defect of the new layer found by a migrated scenario

`test_the_reachable_charger_estimate_rejects_an_invalid_route` (a router whose answer visits a node twice) found that
`View.route_cost` and `View.energy` passed a router's answer on unchecked: the charging slot's energy estimate failed
on a bare `AssertionError` (`view.py`, the arc lookup of `energy`), where 0.18.0's charger estimate raised the
`ValueError` a travel's route raises. Fixed in a commit of its own (`fix(intralogistics): the view's route queries
refuse an invalid route, naming the router`). No design rule changes. The restated test then raises from `env.run()`
(the round's question to the slot) with 0.18.0's message, `Detour returned an invalid route from S to P: it visits a
node twice`.

Fix round 1 (review of Task 14, Important 1): the first fix checked every route in `View._route` with
`travel._check_route`, so `route_cost`, which the dispatch slots ask twice per open request and idle vehicle, paid an
O(route) check that 0.18.0's rankings did not (the review measured 15.0 µs against 4.1 µs per warm query on a 40 x 40
lattice), and a caller's node equal to the graph's but another object was refused with an error that blamed the router
(`route_cost` returned 15.0 for it on the base). The commit `fix(intralogistics): the route check runs in the view's
energy estimate, not in its route cost` moves the check to `View.energy`, which walks the route's arcs and is where
0.18.0 checked it (its charger estimate), and compares nodes by equality; `route_cost` passes the router's answer on as
before, and a travel still checks the route it follows. Tests:
`test_view.py::test_an_invalid_route_raises_naming_the_router_in_the_energy_estimate` (the route cost of the invalid
answer is its cost, 1.0; the estimate raises) and `test_view.py::test_a_node_equal_to_the_graphs_answers_as_the_graphs_own`
(15.0 from a copy of `N1`, as origin and as destination; the same energy).

#### Times and events moved within their instant

Every kept scenario of `test_coordinator.py` was run on the base and on the new layer with a recording plugin (every
`agv.*` event: time, type, vehicle, state, node, origin, destination, reason) and the two sequences compared event by
event. Every time is equal (delivery, arrival, charge and failure times, up to the nine decimals the plugin keeps; the
tests pin them exactly). Removed events aside (0.18.0's `agv.load_changed`, at 1.0 and 4.01 in the simple system's
scenarios, has no counterpart on the vehicle: the pallet's `pallet.moved` replaces it, below), the differences, all
within one instant, and the scenarios that show them:

1. A mission whose vehicle stands on the pallet's node: 0.18.0 entered `UNLOADED_TRAVEL` and left it for `SERVICE` at
   the same instant; the vehicle now goes from `IDLE` to `SERVICE` (one `agv.state_changed` fewer). Every scenario that
   starts on the source's node: the request and stock tests, the speed limit, the held claim, the reroute, the waiting
   traveler, the battery failures, the low and critical batteries, parking, the diamond's first vehicle, the blocked
   traveler, the request opened before the run.
2. A rest or charging move decided after a mission: the vehicle becomes `IDLE` when the mission concludes and the round
   of that instant sends it, so `agv.state_changed` to `IDLE` precedes the one to `UNLOADED_TRAVEL` at the same instant;
   0.18.0 went from `SERVICE` to `UNLOADED_TRAVEL` (parking after delivery, the rest move beyond the battery, the low
   battery charged at rest, the charge beyond the battery, the diamond's two moves off the sink). Where the parking area
   has no route, 0.18.0 went `SERVICE`, `UNLOADED_TRAVEL`, `IDLE` at 5.01; the vehicle now goes `SERVICE`, `IDLE`.
3. Arriving at a station: 0.18.0 entered `CHARGING_WAIT` and left it for `CHARGING` at the same instant; the vehicle now
   goes to `CHARGING` from `UNLOADED_TRAVEL` (low battery) or from `IDLE` (the critical battery, charged on the node it
   delivered to).
4. The `reason` of `agv.routed` is the purpose of the move (W47): `rest` for a rest move (0.18.0: `travel`, and
   `clear_node` for the diamond's moves off the sink, now made by `StayInPlace` under `ReservationController`), and
   `charging` for a charge (0.18.0: `travel`). A changed field, not a moved event.
5. A blocker moved away by the test (the held claim, the waiting traveler): `Fleet.send(..., "rest")` changes its state
   (`UNLOADED_TRAVEL` at the start, `IDLE` at the end, both at the instants of its move) where 0.18.0's direct
   `_executor.travel` left it `IDLE`; the traveler's events and times are unchanged.
6. `agv.placed` at activation follows the fleet's order of its vehicles (0.18.0: id order). The tests whose orders
   differed (the reroute, the waiting traveler, the blocked traveler) list their vehicles in id order, so their
   placement events are unchanged.

In `test_fleet_events.py::test_the_events_of_one_transfer` the `agv.*` events of the transfer keep their order and
times against 0.18.0's `_delivered`; the order events give way to the request, mission, position and pallet events
(`ONE_TRANSFER`). The pallet comes on board with `pallet.moved` at 6.5, the end of the pick-up (pick 1.0 and load 1.0),
where 0.18.0's `agv.load_changed` came at 5.5, between the pick and the load; it leaves with `pallet.moved` at 18.03,
the end of the drop-off, where `warehouse.inventory_changed` and `agv.load_changed` came at 17.03. These replace removed
events (§5.8); the vehicle's own events do not move.

**For Davide's confirmation:** the change of hands of the pallet thus moves across instants, by the vehicle's load or
unload time (here 1.0): the pallet is on the vehicle from the end of the pick-up service (6.5) and at the destination
from the end of the drop-off service (18.03), where 0.18.0 counted the stock as moved between the warehouse's time and
the vehicle's (5.5 and 17.03). W30 allows a change of order within one instant only; this one comes from part B's
services in phases (W46: the base time and the holder's time are one service, and the pallet moves at its end), not
from this task, and the stock-over-time figures of Task 16 inherit it. In the simple system's scenarios of
`test_coordinator.py` the same holds (0.18.0's load events at 1.0 and 4.01, the pallet's moves now at 2.0 and 5.01).

Number literals: the diff of `test_coordinator.py` and `test_fleet.py` against the base's `test_coordinator.py`
(`grep` of the numeric literals of both) adds only the times read from the recorded 0.18.0 runs (3.01, 4.001, 5.01,
5.424213562373096, 6.143401944375588, 7.011, 8.00625, 8.01, 9.002, 9.006, 11.060359173366317, 11.345333333333333),
which the old tests left unasserted or asserted as bounds, and the threshold 0.15 (below); no time of a kept test
changes.

#### Changed expectations

| Test | Old | New | Cause |
|---|---|---|---|
| `test_coordinator.py::test_a_closed_request_cannot_be_cancelled` (was `test_cancel_completed_order_is_noop`) | cancelling a completed order is a no-op; the status stays `COMPLETED` | `cancel` of the closed request raises `ValueError` ("not an open request"); the mission stays concluded | W40, stage 2 ruling 18: a request closed by an `Assign` stays closed and `cancel` takes open requests only |
| `test_coordinator.py::test_a_request_without_a_route_stays_open` (was `test_no_path_mission_order_failed`) | the order is `FAILED` after the vehicle picked and found no route (`SERVICE` 0, `LOADED_TRAVEL` 2, `IDLE` 3.0); the vehicle idle | the request stays open, no mission, no vehicle event; the run ends at 0 | load recovery and the retry loop removed (§5.8); W42; the dispatch slot skips a request without the routes the fleet requires (stage 2 ruling 21) |
| `test_coordinator.py::test_a_router_without_routes_leaves_the_request_open` (was `test_a_router_without_route_fails_the_order_cleanly`) | the order is `FAILED`; the vehicle idle | the request stays open; the vehicle idle at `B` | the same |
| `test_coordinator.py::test_blocked_by_an_idle_vehicle_the_mission_waits_and_the_run_ends` | `order.status == IN_TRANSIT` | `mission.state is LOADED_TRAVEL` (`env.now == 32.0`, the stuck wait at 32.0 unchanged) | removed name (`TransferOrder`, §5.8) |
| `test_fleet.py::test_a_charge_beyond_the_battery_fails_the_run` (was `test_charge_travel_fails`) | the type's `low_battery_threshold` 0.2; the run fails on `B->CS` after the delivery | `ThresholdThenFull(threshold=0.15)`; the same failure, the delivery at 9.006 as in 0.18.0 | §5.4: the charging slot also decides before a mission starts; at 0.2 the ready vehicle, at 20 of 100, charges before its delivery and fails on the same arc without delivering |
| `test_fleet.py::test_a_vehicle_critical_at_its_destination_delivers_then_charges` | the log ends `["delivered", "charging.started"]` (the order's reason) | `["mission.concluded", "charging.started"]`; one recharge | removed name (`order.status_changed`); the type's `critical_battery_threshold` 0.05 is the slot's threshold (§5.7) |
| `test_fleet.py::test_a_vehicle_reports_its_utilization_and_time_allocation_after_a_mission` (was `TestFleetMetrics`, three tests) | `coordinator.fleet_utilization`, `fleet_time_allocation()`, `agv_report()` | the vehicle's `utilization()` and `time_allocation()`; the run ends at 5.01 | removed names (the aggregates of `FleetCoordinator`, §5.8; `FleetKPIs` in Task 16) |
| `test_fleet.py` (the restated tests) | `order.status`, `order.delivered_at`, `coordinator._executor.travel(...)`, `coordinator._find_*_charger(agv)` | `mission.state`, `mission.concluded_at`, `Fleet.send(..., "rest")`, the charging slot's decision (`decision.applied`) | removed names; the private reads go (Global Constraints) |
| `test_entities.py::test_kinds_ids_and_initial_state` | kinds `warehouse`, `agv`, `fleet`, `charging_station`, `parking_area`, `order`, `node`; the `order-0` state | kinds `buffer`, `agv`, `fleet`, `coordinator`, `charging_station`, `parking_area`, `node`; the buffers' and the coordinator's state with `request-0`, made before activation | §5.8, §5.9 |
| `test_entities.py::test_placement_bookkeeping_changes_no_entity_state` | the system with its coordinator | built without a coordinator | a coordinator's round at 0 follows the pallets made before activation (`env.peek()` would be 0) |
| `test_entities.py::test_replay_equals_live_for_creation_and_retirement` | `entity.retired` once per order; `entity.created` equals the live entities plus the orders | no `entity.retired`; `entity.created` equals the live entities | requests and missions are not entities (§5.9) |
| `test_fleet_events.py::test_replay_equals_live_at_every_event_fleet` | the types include `fleet.pending_changed`, `order.*`, `agv.load_changed`; an order interrupted before pickup, replenishment | the types include `request.*`, `decision.applied`, `mission.*`, `pallet.*`, `position.*`, `charging.started`, `parking.reserved` and `agv.move_interrupted`; the interrupt is a mission assigned to `vehicle-0` on its rest move off the station at 145 (W47) | §5.3, §5.8 |
| `test_fleet_events.py::FLEET_KINDS` | `agv`, `order`, `fleet` | `agv`, `fleet`, `coordinator`, `buffer`, and `order` while the old layer's tests use it | §5.9 |
| `test_activation.py::test_requests_and_pallets_made_before_activation` (was `test_pending_activation_status`) | the first order is `DISPATCHED` as soon as `env.activate()` returns; the second `PENDING` | the first request is still open when `env.activate()` returns and is assigned in the round of time 0 (by 0.5 its mission started at 0.0); the second stays open | §5.5: the round runs at the settle pass of the instant; `PENDING_ACTIVATION` goes with `TransferOrder` |
| `test_activation.py::test_a_request_cancelled_before_the_run_is_closed_at_once` (was `test_submit_then_cancel_before_run_cancels`) | the submissions and cancellations are deferred to activation; the order is dispatched at 0 (`UNLOADED_TRAVEL`) and then cancelled (`IDLE`) at 0 | `request.opened` and `request.closed` (`cancelled`) at once, before activation; no mission and no vehicle event | requests are not deferred to activation (W40); the deferral goes with `TransferOrder` |
| `test_integration.py::TestFullMissionLifecycle::test_inventory_changes`, renamed `test_the_pallet_leaves_the_source_and_the_sink_removes_it` | WH-A at 90 and WH-B at 10 after an order of 10 | one `pallet.removed` of the transferred pallet at `WH-B`; every position of the source holds a pallet (it refills) and every position of the sink is free | `Warehouse` removed (§5.8); the builder's source and sink (§5.8) |
| `test_integration.py` (the other kept tests, `test_order_status_transitions` and `test_all_orders_complete` renamed `test_transfer_is_delivered` and `test_all_transfers_are_delivered`) | order statuses and timestamps | the mission's state and timestamps. The builder's default controller charges at 0.6 and moves charged vehicles off the station, so the runs go on after the deliveries (the concurrent run ends at 154.93 instead of 59.79); no assertion depends on the end time, and the delivery times of the first transfers equal the old helper's (20.976, 59.791, 20.545) | §5.8 (the builder's controller, Task 12) |
| `test_logging.py::test_intralogistics_transitions_are_events` | the events seen are `order.status_changed`, `agv.state_changed`, `agv.move_started`, `warehouse.inventory_changed`, `warehouse.slot_changed`; no log of `FleetCoordinator`, `AGV`, `Warehouse`, `ReservationController`, `ChargingStation`, `ParkingArea` | `request.opened`, `decision.applied`, `mission.state_changed`, `agv.state_changed`, `agv.move_started`, `pallet.moved`; no log of `Coordinator`, `Fleet`, `MissionExecutor`, `AGV`, `Buffer`, the two traffic controllers and the facilities, and no log at all | removed names (§5.8) |
| `test_logging.py::test_disable_component_suppresses_its_logs` | `FleetCoordinator`'s ERROR ("No path from") and WARNING ("Repositioning failed") of an unreachable repositioning | `ReservationController`'s WARNING "wait of traveler is stuck: blockers blocker (IDLE)" in the blocked scenario | `RepositioningPolicy` removed (§5.8); the new layer's warning |

Vehicles that share one `AGVType` object where the 0.18.0 test built equal types apart (W29): the two vehicles of
`test_fleet_events.py::test_agv_fleet_owner_set_on_fleet_construction`. No test of this task needs vehicles of
different types.

#### `tests/intralogistics/test_legacy_coordinator.py`

Without it the whole suite falls to 98.58 % (base 99.13 %, floor 99 %), and every line it loses is in
`FleetCoordinator` (`fleet.py`, 160 statements missed against 43 at the base) and `Warehouse` (`warehouse.py` l.
163-166), which Task 18 deletes. The module keeps, verbatim (classes, helpers and bodies; unused imports and the helpers
no kept test uses removed), the 38 tests of the base's `test_coordinator.py` (49 collected) chosen greedily as those
that cover the lines of the old layer the migrated suite misses: `test_full_order_lifecycle`,
`test_cancel_mid_travel_before_pickup`, `test_cancel_completed_order_is_noop`,
`test_low_battery_after_mission_triggers_charge`, four of `TestLifecycleHooks`, `test_second_order_completes_after_first`,
`test_fleet_time_allocation_sums_to_one`, `test_periodic_replenishment`, `test_no_path_mission_order_failed`,
`test_two_agvs_on_a_line_both_complete`, `test_a_router_without_route_fails_the_order_cleanly`,
`test_blocked_by_an_idle_agv_the_order_waits_and_the_run_ends`, `test_interrupt_during_pick_rolls_back_inventory`,
`test_cancel_pick_wait_does_not_consume_later_restock`, `test_charging_hooks_receive_agv_and_station`,
`test_on_low_battery_callback_overrides_default_charging`, `test_unfulfillable_order_fails_after_max_retries`,
`test_resume_delivery_completes_after_interrupt`, three of `TestFleetEdgeCases`,
`test_agv_repositions_to_parking_after_delivery`, `test_repositioning_fails_gracefully`,
`test_resume_delivery_stranded_clears_cargo`, `test_resume_delivery_fires_hooks_and_collector`,
`test_interrupt_before_pickup_requeues`, `test_charge_no_station_available`, `test_return_to_origin_clears_load`, two of
`TestFindReachableChargerEdgeCases`, `test_on_cargo_dropped_hook_fires`, `test_no_cargo_early_return`,
`test_repeated_interrupts_finish_inventory_recovery` (12 cases), `test_cancel_completed_order_during_repositioning` and
`test_custom_strategy_still_sees_busy_full_fleet_each_tick`. Its docstring says Task 18 deletes it with the old layer.
`test_resume_delivery_fires_hooks_and_collector`, which attaches `FleetTimeSeries`, is there for Task 16 (the rewritten
`test_coordinator.py` keeps no test of the old layer). The rest of the whole suite's shortfall against the base (99.13 %
to the figure in Gates) is the old layer's lines that the migrated `test_fleet_events.py`, `test_entities.py`,
`test_activation.py` and `test_integration.py` covered (the ruling keeps only `test_coordinator.py`'s tests).

### Task 15: vehicle, station, policy and layout tests on the new fleet layer (W30, §5.1 to §5.4, §5.7, §5.9)

Base `94401ad3`. The tests of each module were classified here before it was edited. The classes: **kept** (as is, or
on the renamed constructors with the same scenario), **restated** (the 0.18.0 scenario on the new layer, the new name or
module given), **deleted** (the design removes the behaviour; the item is named), **new**. The translation of a scenario
follows the migration rule of the plan: a warehouse that was an origin or a destination is a `Buffer` on its bay node
(source, sink, or plain with `initial=`) with the warehouse's pick and put times, an order a transport request, a
`FleetCoordinator` a `Fleet` with a `Coordinator` where the test needs decisions. A test that attaches `FleetKPIs`,
`TrafficKPIs` or `FleetTimeSeries` stays on the old layer (Task 16): here `tests/layout/test_builders.py::transport`,
on `_legacy_simple_system`. No test needed a legacy module: the whole suite stays above the floor (Evidence).

#### Classification of the modules

| Module (functions at the base) | Kept | Restated | Deleted | New |
|---|---|---|---|---|
| `test_agv.py` (31) | 31 | | | 2: the snapshot with `pallet`, `mission` and `queue` over a mission and its follower; `time_allocation` over the eight states |
| `test_agv_purity.py` (1) | 1 | | | |
| `test_battery.py` (18) | 18: `consume` and its tolerance are Task 5's tests; the threshold tests stay until Task 18 removes `is_low` and `is_critical` | | | |
| `test_charging.py` (15) | 12: the station's own `recharge`, `swap`, metrics and interrupted operations | 3: the charger estimate tests, below | | 1: two charges through `fleet.charge`: the place held until the vehicle leaves, `CHARGING_WAIT` while queued, the counters |
| `test_parking.py` (13) | 11: `ParkingArea.enter` and `leave` and their resource, until Task 18 removes `enter`; the places reserved by `send`, taken on arrival, freed on departure and released when a move ends elsewhere are `test_places.py` (Task 9) | 1: `test_nearest_parking_ranks_areas_by_the_fleets_router` | 1: `test_the_repositioning_context_carries_the_fleets_router_and_view` (`RepositioningContext` goes, §5.8) | |
| `test_policies.py` (46) | 46: the old strategies stay until Task 18 deletes them with their classes | | | |
| `test_stock_slots.py` (63) | 63 | | | 8: the 0.18.0 choices, below |
| `test_idle_power.py` (16) | 9: the waits and the moves | 7: the charging tests (the station alone or a fleet with `StayInPlace`) and the four mission tests on a `Coordinator` | | |
| `test_bindings.py` (4) | | 4: the pick and put times of a `Buffer` | | |
| `tests/layout/test_builders.py` (11) | 1: `transport`, on the old builder (attaches `FleetKPIs`) | 10: on `build_simple_system` | | |
| `tests/layout/test_binding.py` (37) | 35: on `Fleet` and `Buffer` | 1: `test_an_unplaced_agv_remains_supported` (the AGV half of `test_preexisting_empty_bays_seal_and_unplaced_agv_remains_supported`) | 1: `test_preexisting_bay_alias_cannot_introduce_concrete_nodes_during_preparation`; the cases `input_bays` and `output_bays` of `test_public_mutation_to_concrete_nodes_is_rejected`; the bays half of `test_preexisting_empty_bays_seal...`: a `Warehouse`'s bay tuples (§5.8); a `Buffer` has one node | |
| `tests/layout/test_handles_only.py` (20) | 19 | 1: `test_an_agv_without_a_node_is_accepted` (a warehouse without bays cannot be a buffer) | | |
| `tests/layout/test_traffic_fields.py` (81) | 80: those that drove a `LegacyStillFleet` are on a `Fleet` without a coordinator (it refuses every make-way request, as that class did), `LegacyStillFleet` is removed from `traffic_support.py`; the ring twin test (same name) is on buffers and transfers | 1: `test_a_buffer_on_a_split_edge_keeps_its_node` | | |
| `tests/layout/test_facility_placement.py` (31) | 20 | 10: the `warehouse` kind is `buffer` in eight of the placement rules, the model test and the simple system | 1: `test_a_warehouse_with_several_bays_is_beside_its_first_input_bay` (a `Buffer` has one node, §5.2) | |
| `tests/layout/test_activation.py` (36) | 35 | 1: `test_layout_request_cancel_and_initial_placement` | | |
| `test_environment_layout.py` (12), `test_vehicle_size.py` (20), `test_acceptance.py` (4), `test_hashes.py` (10) | all | | | |
| `tests/core/test_public_api.py` (7) | 7 | | | 1: the names of parts A and B, each with its defining module |

Where the 0.18.0 tests of the old strategies are restated (`test_policies.py` stays; the choices are those of the vehicle
chosen, the parking area chosen and ties):

| 0.18.0 (`test_policies.py`) | On the stock slots (`test_stock_slots.py` unless named) |
|---|---|
| `NearestIdleStrategy`: closest idle compatible vehicle, tie by id, none idle, none compatible, unreachable | `test_nearest_idle_takes_the_vehicle_of_least_cost_ties_by_id`, `test_nearest_idle_answers_nothing_when_no_vehicle_can_serve`, `test_dispatch_candidates_come_in_fleet_then_id_order` (Task 11) |
| `test_picks_the_lowest_router_cost_to_the_best_output_bay` | `test_nearest_idle_takes_the_vehicle_of_least_router_cost_and_none_without_a_route` (the bay is the pallet's position) |
| `test_the_fastest_router_picks_another_agv_than_the_default_one_past_a_slow_arm` | `test_nearest_idle_ranks_by_the_fleets_router_past_a_slow_arm` (two cases) |
| `test_the_fastest_router_ranks_an_agv_by_its_battery_level_now` | `test_the_fastest_router_ranks_a_vehicle_by_its_battery_level_now` (50.0 and 15.0 as costs; two fleets, one type each, W29) |
| `test_uses_per_agv_nearest_output_bay` | deleted: the best bay among several bays (§5.8 with `Warehouse`; a position has one node) |
| `RoundRobinStrategy`: cycles; skips non-idle and incompatible; none left | `test_round_robin_cycles_over_the_idle_vehicles`, `test_round_robin_skips_a_busy_and_an_incompatible_vehicle` (the incompatible one in a fleet of its own, W29), `test_round_robin_answers_nothing_without_a_vehicle` |
| `StayInPlace.reposition` returns none | `test_stay_in_place_*` (Task 11) |
| `NearestParkingPolicy`: nearest with a place, all full, ties by the area order, router cost | `test_nearest_parking_takes_the_nearest_area_with_a_place`, `test_nearest_parking_ties_by_the_area_order_and_leaves_a_parked_vehicle`, `test_nearest_parking_ranks_the_areas_by_the_fleets_router` (three routers) |
| none, no areas, no node | `test_nearest_parking_with_no_place_and_off_a_service_node_answers_nothing`; a vehicle without a node is a `Fleet` that does not place it (`test_fleet.py`) |
| `test_parking_unreachable_gets_inf_distance` | changed, below |
| `TestContexts::test_dispatch_cost_asks_the_router_for_the_travel_from_the_agvs_node`, `test_repositioning_cost_asks_the_router_for_an_unloaded_travel`, `test_cost_is_infinite_without_a_route_or_a_node` | `test_view.py::test_the_route_cost_asks_the_router_for_the_travel_of_the_vehicle`, `test_route_costs_and_energies` |
| `TestContexts::test_invalid_route_cost_raises` (six cases) | `test_a_route_of_negative_or_nan_cost_is_refused_naming_the_router` (six cases), `test_a_route_of_infinite_cost_is_no_route_to_the_stock_slots` (three cases); changed, below |
| `TestContexts::test_contexts_are_frozen` | deleted: `DispatchContext` and `RepositioningContext` go (§5.8) |

The three charger estimates of `test_charging.py`: `test_the_reachable_charger_estimate_sums_the_route_arc_lengths`
(two cases) is `test_the_energy_estimate_sums_the_route_arc_lengths` on `View.energy` (22.0); `..._reads_the_level_now`
is `test_the_station_a_level_reaches_is_chosen_by_the_level_now`; `..._an_arc_longer_than_its_chord_changes_the_charger_and_the_bay`
is `test_an_arc_longer_than_its_chord_changes_the_station` (the bay half is deleted with the best bay, §5.8).

#### Changed expectations

| Test | Old | New | Cause |
|---|---|---|---|
| `test_stock_slots.py::test_a_route_of_negative_or_nan_cost_is_refused_naming_the_router` (was `TestContexts::test_invalid_route_cost_raises`) | a route whose cost is negative, NaN or infinite raises `ValueError` ("`Costing` returned a route of cost ... from N0 to N2") from the context's cost | negative and NaN raise the same message from the stock slots' ranking (`policies._route_cost`, commit `39d79852`); a route of infinite cost is read as no route and nothing is decided | `View.route_cost` passes a router's cost on as given (the controller's ruling of Task 14); the stock slots keep the 0.18.0 refusal where it matters to a ranking. Infinite cannot be told from "no route" through `route_cost` (both are `inf`) and the slots already skip any cost that is not finite |
| `test_stock_slots.py::test_nearest_parking_ranks_the_areas_by_the_fleets_router` and `test_parking.py::test_nearest_parking_ranks_areas_by_the_fleets_router` | `NearestParkingPolicy` returns a node and the mission's coordinator repositions there | `NearestParking` sends the vehicle to the area (`decision.applied`, `rest`, `send`); the vehicle parks on arrival | §5.4 |
| (`test_policies.py::TestNearestParkingPolicy::test_parking_unreachable_gets_inf_distance`) | an area on an island, the only one, is chosen with an infinite distance | an area with no route is not chosen (`test_nearest_parking_with_no_place_and_off_a_service_node_answers_nothing`) | §5.4: the slot skips a cost that is not finite |
| `test_charging.py::test_the_station_a_level_reaches_is_chosen_by_the_level_now` (was `..._reads_the_level_now`) | a private estimate answers `None` for one charger at level 20 now and the charger at level 30 accounted | two stations, `ThresholdThenFull` at 100.0: a vehicle accounted at 30 with idle power 0.1 is at 20 now and takes the station it reaches (`CS-NEAR`); with no idle power it takes the cheaper one (`CS-FAR`) | removed names (`_find_reachable_charger`, §5.8) |
| `test_charging.py::test_the_energy_estimate_sums_the_route_arc_lengths` (was `..._reachable_charger_estimate_...`) | level 21.9 is out of reach and 22.0 in reach | `View.energy == 22.0` (`approx`, 1e-9) for both profiles | the same |
| `test_idle_power.py::test_the_vehicle_shows_the_level_now_without_accounting_it` (was `test_the_agv_report_shows_the_level_now_without_accounting_it`) | `agv_report()` shows `battery_pct` 0.38 | `agv.battery_level_now() == 38.0` and `view.level(agv) == 38.0` | `agv_report` goes with `FleetCoordinator` (§5.8) |
| `test_idle_power.py::test_time_spent_charging_does_not_drain_but_time_queued_for_a_slot_does` | both charge through `FleetCoordinator._charge_agv`, the second when the slot of the first is released; ends with 10 more units of idle time | both through `fleet.charge` at 10.0, the second takes the place when the first, moved off the node by the rest slot, has left it; A's events are those of 0.18.0 (`(10.0, 45.0)`, `(65.0, 100.0)`); B's, `(65.0, 17.5)`, `(147.5, 100.0)`, are not: 0.18.0 had `(10.0, 45.0)`, `(120.0, 100.0)` (`07fbc29a:tests/intralogistics/test_idle_power.py:312`), and the change is the row of stage 1 for this test (B drains while queued; corrected after the review of plan 1, M9) | W48; the tail of 10 units of idle time after the charge is dropped (the first vehicle has moved) |
| `test_idle_power.py::mission_world` | one warehouse of 100 units at each end, an order of 10; the type's low threshold 0.2 and critical 0.05 | a source of one pallet and a sink, a transport request, `ThresholdThenFull(threshold=0.2)` | §5.7 (thresholds are slot parameters); the battery events are those of 0.18.0 (`(14.0, 36.0)`, level 40.0 without idle power) |
| `test_bindings.py::test_contextual_callable_keeps_signature_and_is_opaque` | the callable times of a warehouse take `(sku, quantity)` | a buffer's take the pallet | §5.2 |
| `test_binding.py::test_speed_limited_transport_reproduces_the_fingerprint_both_modes_agreed_on` (three modes) | `53b2b384...f4deb7`, two warehouses and an order | `f30eb843ee90dd3f6c0ab1b9bc47c480dc372cf028c27993647aa2a017fdf9d4`, two buffers and a transport request; identical in `PYTHONHASHSEED` 0, 1 and 123 | the entities and events of the new layer (`buffer`, `coordinator`, `request.*`, `mission.*`, `pallet.*`) |
| `test_hashes.py::PINNED_BUNDLES["code:system"]` | `11a22e3a0a49b0c11bbec47dc49062aa1a06a988fac6aa294bb6fbd52531948a` | `c1981627174333d58e9edb9ffd66e4e7a14ee0775be8255c8325493aa3fded04`, identical in three hash seeds | the kind (`buffer`) and its single node in the targets |
| `test_vehicle_size.py`: `PINNED_UNSIZED` (3 hashes), `PINNED_UNSIZED_BUNDLE`, `PINNED_UNSIZED_RERESOLVED`, `PINNED_BOUND` (3 hashes) | `d501def0...`, `f20569ce...`, `dbee1fc6...`; `8c7638d7...`; `7f7516f7...`; `caa6cfd9...`, `957110e4...`, `3d9e1df3...` | `e8ab593a...`, `49d404e9...`, `c030f0f1...`; `6dd17dd2...`; `65b07e11...`; `8ecc26d1...`, `55f59063...`, `9cca77ea...` (full values in the file; identical in three hash seeds) | the kind and its single node; `build_simple_system` in place of the old builder (a coordinator, no vehicle or placement change) |
| `test_handles_only.py::test_a_component_repr_reads_no_physical_field_before_preparation` | only `ParkingArea` shows its node after preparation | `Buffer` does too (`node=unbound`, then `node='A'`) | `Buffer`'s repr names its node (stage 1, §5.2) |
| `test_handles_only.py::test_reading_before_preparation_names_the_fix` | seven physical getters (a warehouse's two bay fields) | six (a buffer's `node`) | §5.2 |
| `test_handles_only.py::test_a_concrete_graph_or_node_raises_with_the_fix` | cases `FleetCoordinator(graph=...)`, `Warehouse(input_bays=...)`, `Warehouse(output_bays=...)` | `Fleet(graph=...)`, `Buffer(node=...)` | removed names |
| `test_handles_only.py::test_late_components_resolve_at_once` | the late fleet delivers two units by an order | two missions assigned by `Fleet.assign` (`after=`), the late fleet having no coordinator (one cannot be built after activation) | §5.3 |
| `test_binding.py::test_every_component_kind_is_registered_with_its_fields` and the three registration tests | the kind `warehouse` with `("input_bays", "output_bays")` | the kind `buffer` with `("node",)` | §5.2 |
| `test_activation.py::test_layout_request_cancel_and_initial_placement` (was `test_layout_submit_cancel_fifo_and_initial_placement`), `test_failed_preparation_leaves_initial_and_command_queue_untouched` (four cases) | the order is `PENDING_ACTIVATION` before the run, `CANCELLED` at 0 with `dispatched_at == 0` | the request is closed at once, with no mission (already recorded for `test_activation.py` of Task 14) | W40; the deferral goes with `TransferOrder` |
| `test_builders.py::test_layout_builder_defers_binding_and_preserves_five_tuple` | a five-tuple | `SimpleSystem` with named fields | §5.8, Task 12 |
| `test_builders.py::test_two_prefixed_systems_compose_on_caller_network` | two fleets, two orders of 2 each | one coordinator for both, two transfers of one pallet each per system | §5.8 |
| `test_facility_placement.py::test_a_model_records_the_bound_nodes_and_reresolves_them` (was `..._in_binding_order_...`) | a warehouse with four bays in three nodes: `node_ids == ("Z", "Y", "X")`, positioned beside its first input bay | a buffer on `Z`: `node_ids == ("Z",)`, positioned beside it (`(21.5, 0.0)`, as before) | §5.2 |
| `test_traffic_fields.py::test_a_mission_runs_the_same_on_the_subdivided_graph_and_on_its_layout_twin` | six orders between two warehouses of 50, `OrderStatus.COMPLETED` | six transfers between two buffers of capacity 6 holding 3 pallets each, a coordinator with `NearestIdle` and `StayInPlace`; six concluded missions; the twins give the same events | §5.3, §5.8 |

Vehicles that share one `AGVType` object where the 0.18.0 test built equal types apart (W29): the two carts of
`test_traffic_fields.py::test_a_row_zone_holds_the_second_cart_with_and_without_block_length` and of `run_twin` (the
explicit and the layout twin of `test_an_explicit_graph_and_its_layout_twin_produce_the_same_event_stream`). The two vehicles of different types in `test_stock_slots.py::test_the_fastest_router_ranks_a_vehicle_by_its_battery_level_now`
and `test_round_robin_skips_a_busy_and_an_incompatible_vehicle` are one fleet each, under one coordinator.

Hash literals changed by this task, listed from `git diff 94401ad3 -- tests` by the 32-hex-digit pattern: the fingerprint
of `test_binding.py` (1), `code:system` in `test_hashes.py` (1), and the eight of `test_vehicle_size.py` above. Every
other hash literal of `tests/layout` and `tests/core` is unchanged and passes: the 14 other whole-bundle pins of
`test_hashes.py` (including `code:line`, `code:chord_only_square` and `code:shop10`), `PINNED_PRODUCTION` and its
re-resolution, `test_builders.py`'s fingerprint (the old builder), `test_environment_layout.py`'s `ids`,
`PINNED_1_0` and `PINNED_ALL_CHORD` of `test_traffic_fields.py`.

The number literals of the time-sensitive modules (`test_idle_power.py`, `test_charging.py`, `test_parking.py`,
`test_bindings.py`) were diffed against the base files by walking both syntax trees (the multiset of numeric constants):
what is only in the base file is the removed thresholds (0.05), the removed report percentage (0.38), the ten units of
idle time after the charge (10.0, 95.0), a warehouse's slots and stock (2, 100.0, 1), the estimate boundary (21.9, 20.0,
25.0) and a warehouse's time sums (3, 7.5, 14.5); every time and level of a kept scenario is present in the new file.

#### Minor findings deferred by the stage 2 result

Each has a test, in a commit of its own, and the two fixes in `src/` are the smallest change.

| Finding | Commit | Test |
|---|---|---|
| a buffer's pick and put times accept `True` (it raised a `TypeError` from the binding after the buffer was attached) | `ffe85025` (fix; two ruff line lengths in `a09765b6`) | `test_buffer.py`: `pick_time=True` and `put_time=False` raise `ValueError` naming the buffer and attach nothing |
| `Position._place` does not check that the vehicle carries the pallet | `37b0fe7d` (fix) | `test_pallets.py::test_a_place_refuses_a_pallet_its_vehicle_does_not_carry` (fails without the check) |
| nothing pins the absence of the self-transition of a charge started where a move came to rest | `bc21fd2b` (test) | `test_places.py::test_a_charge_that_starts_where_a_move_came_to_rest_enters_no_state_the_vehicle_is_in` (decided during the move, and a queued request granted during a make-way move; fails without the guard in `_charge_from_rest`) |
| the `event` variant of the run-until settle test does not reach its case | `6904741f` (test) | `test_decision_round.py::test_after_a_run_until_an_event_processed_after_the_wake_up_the_decisions_come_at_its_instant[event]`: the stop succeeds from the callback of a timeout made after the request, so that it is the last event of the instant; before, the end of the process, processed after it on the way on, gave the pass whether or not SimPy processed the stop again (a probe that removes the re-scheduled stop from the queue shows the old variant passing and the new one failing) |
| the charge decided during a make-way move in a retry delay has no test | `c0757203` (test) | `test_missions.py::test_a_charge_decided_during_a_make_way_move_in_the_delay_ends_the_delay` (fails if the charge does not end the delay) |

The ruling on `View.route_cost` (a negative, NaN or infinite cost returned as given where 0.18.0's `ranking_route` refused
it): `TestContexts::test_invalid_route_cost_raises` pinned the refusal, so it is kept in the stock slots by a commit of its
own, `39d79852` (`policies._route_cost`, five call sites). The infinite cost cannot be kept: `route_cost` answers `inf` for
no route and for a route of infinite cost, and the slots skip both; this is the row of the table above.

#### Fix round 1 (review of Task 15)

| Test | Old | New | Cause |
|---|---|---|---|
| `test_facility_placement.py::test_a_gridded_item_beside_facilities_placed_at_inexact_coordinates_reresolves_to_the_live_placements` and `::test_a_model_records_the_bound_nodes_and_reresolves_them` | the first version of this task dropped `Loose`, the warehouse without bays that the layout put on the grid, with its assertion `"node_ids" not in bundle["targets"]["Loose"] and placed(bundle, "Loose") is not None` (unrecorded) | `Loose` is a `Server` (a buffer cannot be unbound: `Buffer(node=None)` raises `LayoutError`), placed on the grid, with no `node_ids`; the assertion is back in both tests and the replay equality covers it | §5.2: the unbound item of the 0.18.0 test is any entity with no node |
| `test_vehicle_size.py::test_target_fields_round_trip_and_name_the_algorithm` | `TargetMetadata("warehouse", node_ids=("A", "B"))` round-trips | the buffer target has one node; a `parking_area` target with `("A", "B")` is added, so that metadata with several nodes still round-trips (the first version dropped it, unrecorded) | §5.2 |
| `test_bindings.py::test_numbers_are_managed` | the pick and the put run in simulated time: `env.now` 3.0, 7.5, then 14.5 after the recharge of 7 | the draws are read from `Service.extra` (3.0 and 4.5); only the recharge runs: `env.now == 7.0` | a buffer's time is a draw of its service, which the mission's executor spends (§5.3) |
| `test_charging.py::test_the_energy_estimate_sums_the_route_arc_lengths` | 21.9 is out of reach and 22.0 in reach | the estimate is in `[22.0 - 1e-9, 22.0]`, so that a level of 22.0 covers it (the first version accepted a value just above 22.0) | the boundary of 0.18.0 kept |
| `test_stock_slots.py` header and `test_vehicle_size.py::test_a_bundle_saved_before_the_size_reresolves_as_it_did` | "the same worlds, with the same distances and costs"; "the bundle the code before the size saved" | the comment names the two worlds that differ without changing a choice (the slow arm for the least-router-cost test; areas at 10 m and 20 m, capacities 1 and 2, where 0.18.0 had 10 m and 30 m, 2 and 2); the bundle is a pin of the layered-v1 path of the model with buffers | wording |
| `policies._route_cost` message | "a route cost must be finite and >= 0" | "a route cost must not be negative or NaN" (an infinite cost is read as no route) | wording |

`test_public_api.py::FLEET_LAYER` now lists every name `simulatte.intralogistics` exports that the base of plan 1
(`07fbc29a`) did not (46, plus `StayInPlace`, rebuilt), derived from `__all__` against that base, so that dropping one
fails. Left as they are, from the review's minors: the choice of two helpers for `station_world` (Minor 8) and the
length of `test_stock_slots.py` (Minor 10, a split when Task 18 removes `test_policies.py`).

### Task 16: collectors of the fleet layer; examples and benchmarks on buffers (§6.6 generic part, §8, W18, W53, W58)

Base `13aec861`. The modules were classified here before they were edited. The classes: **kept** (as is), **restated**
(the scenario on the new layer, with the name or module given), **deleted** (the design removes the behaviour; the item
is named), **new**. The translation of a scenario follows the migration rule: a warehouse that was an origin is a
source `Buffer` on the bay its missions used, a destination a sink, a warehouse whose stock the example prints one or
two plain buffers with `initial=` (two when its missions used two bays, as bulk storage of the advanced example does);
the pick and put times of a buffer are the warehouse's for one unit; an order of `q` units is `q` transport requests of
one pallet where the horizon holds them (the intermediate and advanced examples; the corridor's orders are of one
unit), and one request where it does not (the three examples on `build_simple_system` at 120 s and
`building_an_agv_system.py` at 300 s hold about 8 and 10 missions, not 31 and 17 pallets); a `FleetCoordinator` is a
`Fleet` under a `Coordinator` whose controller is 0.18.0's strategies restated (`NearestIdle`, `RoundRobin`,
`NearestParking`, `StayInPlace`, `ThresholdThenFull` at the type's low threshold). Every example keeps its network,
fleet and horizon.

The collectors as built (`src/simulatte/intralogistics/metrics.py`), each scoped to a `Fleet`, keys `"<fleet id>/<name>"`:
`FleetKPIs` (`time_<state>` for the eight states and `utilization`, time-weighted from the states at activation;
`missions`, `throughput`; `mission_time`, `empty_leg_time`, `loaded_leg_time`, `mission_distance` over the missions
concluded in the window; `request_wait`; `energy_consumed`, `energy_charged`; `charges`), `TrafficKPIs` (as 0.18.0 with
`give_ups` in place of `requeued_orders`) and `FleetTimeSeries` (`fleet_utilization_ts`, `open_requests_ts`,
`throughput_ts`, `buffer_fill_ts`; `plot_fleet_utilization`, `plot_open_requests`, `plot_throughput`,
`plot_buffer_fill`). Every sum of floats is exactly rounded (`math.fsum` or the collectors' `_ExactSum`). Two readings of
the brief: the energies are the falls and rises of the levels the events report (`agv.move_ended`,
`agv.battery_changed`), so idle power not yet accounted at the window's end is not counted (the lazy rule, spec §9.5);
`buffer_fill_ts` starts with a point per buffer at activation, and a buffer made after it starts at its first pallet
event. `OrderEMACollector` stays, unchanged, on `FleetCoordinator` (Task 18).

#### Classification of the modules

| Module (functions at the base) | Kept | Restated | Deleted | New |
|---|---|---|---|---|
| `test_collectors.py` (17) | 3: the `OrderEMACollector` tests, on the old builder (Task 18 deletes them with the class) | 14: `test_fleet_time_series_two_orders` as `test_fleet_time_series_of_the_scripted_run`, `test_fleet_kpis_in_the_window` as `test_fleet_kpis_of_a_scripted_run` (each KPI by hand: two vehicles, a mission each, a charge from 50 to 100, a truck's phase of 6.0 m), `test_fleet_kpis_window_excludes_warmup_orders` as `test_a_mission_concluded_before_the_warm_up_is_not_counted`, `test_fleet_kpis_need_agvs` as `test_fleet_kpis_of_a_fleet_without_vehicles_or_batteries`; the utilization from events, the direct transitions, the scoped pair of systems, the KPIs without observations, the prelude events, purity (with the digest) and the four traffic tests (`give_ups` for `requeued_orders`) under their names | none; the expectations about orders, the pending queue and inventories (`pending_orders_ts`, `inventory_ts`, `pending_orders`, `late_fraction`, `dispatch_delay`) go with them (§5.8) | 6: the window that starts during a mission, the run that fails at 30 (Review Focus 2), the revoked mission, the mission confirmed before the collector, the give-up, a fleet without a coordinator (with a buffer of another kind) |
| `test_collectors_parity.py` (2 functions) and the fixtures `fleet_collector_parity.json`, `fleet_recovery_regression.json` | | | all: they hold the outputs of collectors removed earlier and of load recovery, `OrderEMACollector` and the order series (§5.8), and cannot be regenerated | |
| `test_examples.py` (7, 11 collected) | 2 (`layout_stages`, the trace of each example) | 5: the four intralogistics examples and `layout_intralogistics`, their pinned lines below | | |
| `test_invariance.py` (4, 8 collected) | | 4: the migrated advanced example; `final_state` reads the transport requests and their missions in place of the orders, the stand-ins replace `FleetKPIs` and `FleetTimeSeries`, `reserve_every_fleet` patches `Fleet`, the instrumented runs add `TrafficKPIs` | | |
| `test_large_fleet_benchmark.py` (19, 33 collected) | 14 (three read `world.requests` in place of `world.orders`) | 5: a small world concludes missions; the budget cut exits 2; the summary against an observer (seed 35 in place of 8, missions in place of orders); the callers of kept searches; the world's sites of buffers | | 1: a world with batteries of 1.0 exits 1 with `battery_depleted` and its diagnosis (Review Focus 5) |
| `tests/layout/test_builders.py::transport` | | 1: on `build_simple_system`, four transfers, the fleet's `FleetKPIs`; fingerprint and KPIs re-pinned | | |
| `tests/core/test_optional_dependencies.py` (the plot case) | | 1: the four plot methods' new names | | |
| `test_legacy_coordinator.py::TestResumeDeliveryWithHooksAndCollector` (1) | | | 1: load recovery and the hooks (§5.8) | |
| `test_traffic_scenarios.py::under_reservation` | | 1: patches `Fleet` (the examples build fleets) | | |
| `test_resource_events.py::test_replay_equals_live_full_registry_fleet_example[advanced_example]` | | 1: the event types of the example on buffers | | |
| `tests/layout/test_facility_placement.py` (2 cases) | | 2: the buffers of the migrated examples, below | | |
| `test_routing.py` | all | | | 1: the free-flow view's speed limit off the graph (a line the deleted tests reached) |

#### Changed expectations

Pinned lines of `test_examples.py`, old and new, with the cause:

| Example | Old line | New line | Cause |
|---|---|---|---|
| simple | `Completed orders: 4/4` | `Completed transfers: 4/4` | an order is a transfer of one pallet (§5.8; the horizon of 120 s, above) |
| simple | `WH-A inventory: 100 -> 69` | `WH-A pallets of A: 50 (a source refills each position)` | the source buffer refills each position (§5.2); stock is counted in pallets |
| simple | `WH-B inventory: 0 -> 31` | `WH-B pallets received: 4 (a sink removes each pallet)` | the sink removes each pallet (§5.2) |
| intermediate | `0 failed` | `0 open` | an order neither fails nor is retried (§5.8, the pending retry loop) |
| intermediate | (none) | `Steel Sheets           RM:  20 ->  17  FG:   0 ->   3` (added) | the stock in pallets equals 0.18.0's units: three orders of steel of one each |
| advanced | `EMA metrics:`, `Fulfillment time:` | `Fleet KPIs:`, `Mission time:` | `OrderEMACollector` is `FleetCoordinator`'s (§5.8); the example attaches `FleetKPIs` |
| traffic | `Completed orders: 12/12 at t = 1079.5 s` | `... at t = 907.1 s` | below |
| traffic | `Blocked time:   408.7 s over 22 waits` | `Blocked time:   260.9 s over 20 waits` | below |
| traffic | `Deadlocks:      2 resolved, 0 unresolved` | `Deadlocks:      4 resolved, 0 unresolved` | below |
| traffic | `Reroutes:       1` | `Reroutes:       0` | below |
| `layout_intralogistics` | `Completed orders: 4/4`, `WH-A inventory: 69`, `WH-B inventory: 31`, `Fulfillment time:` | `Completed transfers: 4/4`, `WH-A pallets: 100`, `WH-B pallets: 0`, `Mission time:` | as the simple example; the fulfillment time was `OrderEMACollector`'s |

The traffic example's numbers: its assignments, routes, waits and deadlocks are 0.18.0's up to 199.4 s, when `AGV-1` delivers at
`E` while the order `E -> W` waits. 0.18.0 sent the idle vehicle to park first and dispatched it from the siding at 243.2
s; the decision round asks the dispatch slot before the rest slot (design §5.4, §5.5), so `AGV-1` takes the request at
once and picks at `E` from 199.4 s, holding the bay that `AGV-3` reaches at 202.2 s (its wait at `E`). Every later
assignment and wait follows from that instant: the twelve transfers end at 863.3 s and the fleet is parked at 907.1 s
(1079.5 s in 0.18.0); 20 waits of 260.9 s in total (22, 408.7 s); four deadlocks, each resolved by a step aside into
the siding (two); no reroute (one, `AGV-2` at 546.9 s in 0.18.0). The other lines (`13 nodes`, `3 AGVs`, no stuck wait,
no make-way move, every vehicle idle on `S`) are kept.

Other changed expectations:

| Test | Old | New | Cause |
|---|---|---|---|
| `tests/layout/test_builders.py::test_prefixed_trajectories_and_kpis_reproduce_the_run_both_modes_agreed_on` | digest `bc6b7d05...`; the eight order KPIs | digest `16be44799091f1c3d0f25419d5d8416f0be5103bcffdc8a0f80433ea86b4c141`, identical in `PYTHONHASHSEED` 0, 1 and 123; the nineteen KPIs of `FleetKPIs` (`request_wait` 10.488157894736842 equals the old `dispatch_delay`) | `build_simple_system` on buffers, four transfers of one pallet, the fleet layer's KPIs (§5.8, §6.6) |
| `tests/layout/test_facility_placement.py::test_the_corridor_and_the_advanced_example_give_the_positions_of_the_map_fixtures` | `Receiving` (-1.5, 30.0), `Bulk Storage` (111.5, 30.0) | `Receiving` (20.0, 31.5) beside `RCV_OUT`, `Bulk Storage` (18.5, 0.0) beside `BULK_OUT`, `Bulk Storage In` (111.5, 30.0) | a buffer on each bay its missions use (the migration rule); a warehouse was placed beside its first input bay |
| `tests/layout/test_facility_placement.py::test_each_warehouse_of_the_examples_is_beside_its_first_input_bay[intralogistics_traffic]` | no buffer moved by the overlap rule | `West-In` and `East-In` moved one metre further along (`MOVED`) | the corridor's warehouses are a source and a sink on one bay each (the migration rule); the second is placed beyond the first |
| `test_large_fleet_benchmark.py::test_a_run_cut_by_its_budget_exits_two` (was `..._exits_one`, l. 128) | exit status 1 | 2, and `failures: none` | Review Focus 5: a budget cut is told apart from a failure (exit 1) |
| `test_large_fleet_benchmark.py::test_the_printed_summary_equals_the_counts_of_an_independent_observer` | seed 8 fails with an unresolved deadlock at 236; completed orders from `order.status_changed` | seed 35 fails so at 241 (seeds 10, 12, 31, 34 and 36 also fail, later; 8 runs to its end); completed requests from `mission.concluded`, pending from `coordinator.requests`, utilization the mean of `AGV.utilization` | the world on buffers and requests (§5.8) |
| `test_large_fleet_benchmark.py::test_the_librarys_own_callers_are_answered_from_kept_searches` | callers `policies`, `travel`; purposes `travel`, `clear_node`, `make_way` under reservation | callers `fleet`, `travel`, `view`; purposes `travel`, `rest`, `make_way` | the slots rank through `View.route_cost`, the fleet checks the routes of its commands, the rest slot moves vehicles off service nodes (§5.4; `clear_node` goes with Task 18) |
| `test_large_fleet_benchmark.py::test_the_world_has_the_bays_parking_areas_chargers_and_vehicles_it_documents` | 12 warehouses, two input and two output bays each | 12 sites, two source and two sink buffers each, 48 distinct bay nodes | §5.8 |
| `test_resource_events.py::test_replay_equals_live_full_registry_fleet_example[advanced_example]` | `warehouse.inventory_changed`, `warehouse.slot_changed`, `order.status_changed` among the event types | `pallet.moved`, `mission.concluded`, `request.closed`, `parking.entered`, `parking.left` | the example on buffers |
| `tests/core/test_optional_dependencies.py::test_plot_methods_name_missing_extra` | `plot_pending_orders`, `plot_inventory` | `plot_open_requests`, `plot_buffer_fill` | removed names (§5.8) |
| `test_collectors.py::test_fleet_kpis_without_observations` | `throughput`, `utilization`, `pending_orders` at 0 | the eight `time_*` (`time_idle` 1.0), `utilization`, `missions`, `throughput`, the energies and `charges` at 0 | the KPIs of §6.6 |
| `test_collectors.py::test_collectors_are_pure_observers` | the order trajectory | the concluded missions and the digest | §5.8 |

The number literals of the edited time-sensitive modules were diffed against the base by their syntax trees:
`test_examples.py`, `test_traffic_scenarios.py`, `test_resource_events.py`, `test_invariance.py` and
`test_optional_dependencies.py` have the same multiset; `test_large_fleet_benchmark.py` loses the seed 8 and gains 35 and
the exit statuses; `tests/layout/test_builders.py` loses the order quantities and the old KPIs and gains the new pins;
`test_facility_placement.py` the positions above; `test_routing.py` the coordinates of the new test.

Deviations from the brief: the brief names `test_coordinator.py` as attaching `FleetTimeSeries`; that test is in
`test_legacy_coordinator.py` (Task 14 moved it there) and is deleted with load recovery and the hooks. Changing the
examples changes two Python tests the plan gives to Task 17: `tests/core/test_trace_fixtures.py` (the generated
fixture `example_traffic` records the traffic example: regenerated here with `generate.py`; the TypeScript tests of
`studio/packages/trace` and `scene` pass on it) and `tests/core/test_map_frame_fixtures.py` (the frames are checked
against facts of the 0.18.0 runs, warehouse inventories, orders, loads): `generate_map_frames.py` records the 0.18.0
examples from `tests/fixtures/traces/legacy_examples/` (their copies, the collectors that now take a `Fleet` removed),
so the frames, the TypeScript fixtures and the browser baselines are unchanged until Task 17 records the migrated
examples. `test_traffic_scenarios.py` (Task 13's) patches `Fleet` in place of `FleetCoordinator` to run the examples
under reservation.

#### Legacy modules (Task 18 deletes them)

Without them the whole suite is at 98.78 % (floor 99 %). Every line it misses beyond the base's is in
`FleetCoordinator` (`fleet.py`), `Warehouse` (`warehouse.py` 93, 104, 109), the legacy builder (`builders.py`
282-284), the slot path of `ChargingStation.recharge` (`charging.py` 336) and `ParkingArea.enter` (`parking.py` 253),
which the deleted parity tests and the 0.18.0 examples reached; the new collectors are at 100 % and the one line of the
new layer the deleted tests reached (`traffic.py` 346) has its own test. The modules, each with a docstring saying Task
18 deletes it:

- `tests/intralogistics/test_legacy_examples.py`: the three example tests of the base's `test_examples.py` (simple,
  intermediate, advanced), the base's `test_traffic_scenarios.py` test of the examples under reservation with
  `under_reservation`, `run_example` and `COMPLETED`, and the advanced variant of the base's
  `test_resource_events.py::test_replay_equals_live_full_registry_fleet_example` with `_run_advanced_example`; verbatim
  but for the directory of the examples, `tests/fixtures/traces/legacy_examples/` (the copies above).
- `tests/intralogistics/test_legacy_coordinator.py` (Task 14's) gains five tests of the base's `test_coordinator.py` at
  `308434f5`, verbatim: `test_cancel_pending_order`, `test_an_order_cancelled_at_the_instant_of_its_dispatch_stays_cancelled`,
  `test_cancel_during_travel_comes_to_rest_at_the_first_node_it_can`, `test_cancel_after_pickup_returns_inventory_to_origin`
  and the classes `TestOnIdleHookAfterInterrupt` and `TestCancelWithCargoReturn` (one test each).
- `tests/intralogistics/test_legacy_charging.py`: the three charger tests of `test_charging.py` at `94401ad3` (four
  cases) that Task 15 restated on `View.energy`, verbatim with their fixture and helpers.

With them: 99.02 % (Gates).

#### Fix round 1 (review of Task 16)

`energy_consumed` and `energy_charged` count, at the window's end, each vehicle's change from its last reported level
to `AGV.battery_level_now()` (a pure read), so the idle power that no event has accounted is counted. Before, two
vehicles idle for 100 s at 0.1 read 0.0, and a mission then idle to 1000 read 44.7 against a fall of 240.0. A change
is counted whole at the event that reports it, so one straddling the warm-up is counted in full. A charge still running
at the window's end adds nothing to `energy_charged`. Tests in `test_collectors.py`: the two idle-power cases and the
digest with the read; the eight time shares of the scripted run by hand; `TrafficKPIs` on the stressed large-fleet
world failing with waits open at about 241. The settled request waits are an exact sum, and `open_requests_ts` counts
from the events. Commit `be826127`. Evidence: whole suite 7349 passed, 1 skipped, 99.02 %.

Corrections to the Task 16 section: `test_legacy_coordinator.py` gains six tests (`test_cancel_pending_order`,
`test_an_order_cancelled_at_the_instant_of_its_dispatch_stays_cancelled`,
`test_cancel_during_travel_comes_to_rest_at_the_first_node_it_can`, `test_cancel_after_pickup_returns_inventory_to_origin`,
and one test in each of `TestOnIdleHookAfterInterrupt` and `TestCancelWithCargoReturn`), not five. The copies in
`tests/fixtures/traces/legacy_examples/` are the base's examples (`13aec861`) less their collectors, not 0.18.0's as
released. The classification's sentence "the energies are the falls and rises of the levels the events report ... is
not counted" is replaced by the reading of this round.

#### Fix round 2 (re-review of Task 16)

The fall read at the window's end, for a vehicle whose last report precedes the warm-up, is clipped to the idle power of
the window: at most `idle_power * (window end - window start)`, the drain since the window opened (a pure computation
from the type's idle power; the vehicle's level at the window's start is not read, since that would take an accrual).
Before, two vehicles idle until 100 at 0.1 with a warm-up of 50 read 20.0 against an in-window fall of 10.0; now 10.0
(`test_collectors.py::test_the_idle_drain_read_at_the_end_is_clipped_to_the_window`). A vehicle reported in the window
keeps the reading of fix round 1. The docstring says so.

### Task 17: Studio after `warehouse` and `order`: buffers, vehicles and the bench (§7, W19, W24)

Base `dab8fa6d`. The TypeScript modules were classified before they were edited, with the classes of Task 16
(**kept**, **restated**, **deleted** with the design item, **new**). Every test that read a fixture value changed because
the fixtures are recorded from the migrated examples (`examples/*.py`, Task 16) in place of the 0.18.0 copies: the
corridor at 128 s keeps every traffic fact (AGV-1 waiting at C for AGV-2 since 121.5426 s, AGV-2 on M2 -> D at
x = 57.53, AGV-3 in `SERVICE` at W, the held floor, the fleet counters 2 / 0 / 0); what changes is the goods.

#### Classification of the modules (`studio/packages/scene/test`, `studio/packages/trace/test`, `studio/browser`)

| Module | Kept | Restated | Deleted | New |
|---|---|---|---|---|
| `map-items.test.ts` | the traffic, route, motion, fan-out and hostile-label tests | the vehicles of `corridor-wait` (pallet, mission, goal by the mission's holder, AGV-3 `picking up`), its facilities as buffers, the eight-state table (with `mission: null`, so `SERVICE` stays `in service`), the sprites' buffers, the goal by label (mission, then route), `focusPoint` with a scale on AGV-2 (AGV-1 is not parked in the new frame), SKU keys of `__proto__` on a buffer's `skus`, the stock of a buffer | the orders of `corridor-wait`, the completed order of `advanced-charging`, the selected order's overlay and focus (orders are removed, §5.8; replaced by the tests of missions over) | holders and positions, the fill of a buffer (keys `/x`, beyond the capacity, `/07`, `/-1`, `/1.0`, another holder's), the frozen 0.18.0 frame (Review Focus 3), the flow fallback to the holder, a missing holder |
| `overview.test.ts` | the traffic, groups, order and caps of vehicle groups | the vehicle lines (`loaded pallet-0 → East-In`), the facility lines (`East · 50 / 50 · crate 50`), the filter (`PICKING UP`), the label test | the order lines and their cap (orders removed, §5.8; Goods counts missions by state) | the frozen frame's lines, a buffer without capacity, the SKUs in natural order |
| `describe.test.ts` | segments, zones, sizes, headings, waits, hostile labels | the vehicle's second line, the buffer's detail (was the warehouse's), the parking of `advanced-charging`, node E bound to two buffers, the malformed state (buffer fields, a broken mission), the label test, the vehicle leaving W (corridor-idle has none: AGV-3 is moved off W by hand) | the order detail (orders removed, §5.8) | a holder not in the frame, the 0.18.0 vehicle and its warehouses |
| `pick.test.ts` | vehicles, nodes, renderers, parking growth | the buffer pick (was the warehouse), the fan-out on PARK (AGV-2 for AGV-1) | | the coordinator glyph, the 20 px buffer box 4 px clear of its bay, its footprint, its bar at 3 / 5, the texts of a node's buffers |
| `map-floor.test.ts`, `labels.test.ts`, `fixtures.test.ts` | the rest | `SYMBOL_PX` with `buffer: 20`; the static model's facilities; the long goal through the mission's destination | | the frozen frame's facts |
| `vehicle-states.test.ts` | | | | the W19 table on a hand-built frame: 17 vehicles, `shown`, `doing`, `loaded`, `goal`, the Overview line, the detail's second line, the counts |
| `trace/test/metadata.test.ts` | the rest | the node_ids target as `buffer` and as `warehouse` (it.each) | | the corridor's buffers carry their node |
| `browser/map.spec.ts` | the shots, the hostile-label tests | the Overview in place (`AGV-1 · loaded pallet-0 → East-In · stopped`), the rebuild (the panel against `two-fleets`, the detail of AGV-3 against `corridor-idle`) | | a 0.18.0 frame draws without an error |
| `browser/viewer.spec.ts` | the rest | the offline player clicks a sink buffer (its fill colour) and reads `<West|East>-In · buffer` | | |

#### Changed expectations

| Where | Old | New | Cause |
|---|---|---|---|
| `generate_map_frames.py` | 0.18.0 copies under `legacy_examples/` | `examples/*.py` | Task 17 records the migrated examples |
| `check_corridor` | loads, orders `order-0`/`order-1`, inventories 49 / 48, pending `order-3`/`order-4`, "arrived at 103.757" | pallets `pallet-0`/`pallet-50`, missions `mission-0` to `mission-2`, sources 50 / 50, `East-In` reserving two drop-offs, requests `request-3`/`request-4` | §5.8 |
| `corridor-idle` | first whole second in 1000..1015 (1006) | in 700..715 (709) | the migrated run ends at 907 s |
| `advanced-charging` | t = 22960, parked AGV-1, AGV-2, AGV-5 | t = 11600 (AGV-3 charges 11565.6 to 11647.9 s), parked AGV-5, AGV-2, AGV-4 | the migrated run charges at other times |
| `intermediate-moving` | AGV-3 on RM_OUT -> C1 | AGV-3 on C1 -> C2 | the migrated run |
| `sprites` | warehouses Store (n9, n10) and Dock, orders 1 to 3, A3 with `load` and `order-3`, fleet `pending` | buffers Store (n9, 3 of 5 held) and Dock (n11, 1 of 4), no order, A3 with `pallet-9` and `mission-3` (`Store/2` to `Dock/1`), a coordinator, `pending` empty | §5.8, §7 |
| shown / doing of AGV-3 in `corridor-wait` | `in service`, goal null | `picking up`, goal West | W19: `doing` of `SERVICE` from the mission's state; the goal from its origin |
| AGV-1 of `bare-layout` | `stopped`, goal null | `to East-In` | the goal from the mission |
| Overview Goods | lines of open orders, counts by status, cap 200 | counts of missions by state only; "No missions under way" | orders removed (§5.8); a mission is a field of its vehicle (W14), whose line names it |

The number literals of the edited Python module (`generate_map_frames.py`) were compared with the base by hand: the
times 128, 1000..1015 -> 700..715 and 22960 -> 11600 above; the positions, the corridor's 57.53 and 121.5426 and the
seeds are unchanged.

#### Fix round 1 (review of Task 17)

- Ruling of the controller on Review Focus 3, which holds as written ("shows neither"): on a map a 0.18.0 `warehouse`
  or `order` entity is neither drawn nor picked (`draw/pick.ts`, `UNPLACEABLE` = `order`, `warehouse`, `fleet`,
  `coordinator`); any other kind the map does not know keeps the plain glyph of the map design (the conveyor of
  `sprites`). The test "projects with warehouse and order entities in its state, and shows neither"
  (`map-items.test.ts`) now asserts that none of the seven glyphs is on the map or picked at its position. On a trace
  without a network every glyph is drawn as before. No baseline changes with it (no compared shot holds a warehouse;
  `no-layout` is recorded from the migrated corridor).
- The arrow of a mission's flow ends on the drawn box of the buffer that holds the destination's position
  (`draw/overlay.ts`, `flowPath`): both ends are found by bisection on the curve, `FLOW_GAP_PX` outside the box, on the
  box itself when the gap would put the tip on another facility (the buffers of one node are 2 px apart). Before, the
  tip was the last of 65 samples outside the box and lay on the source buffer beside the sink. New test: the tip at 4,
  8 and 16 px per metre is within the gap of the destination's box and inside no other box, for the three missions of
  `corridor-wait`. `corridor-select-agv` regenerated.
- `bufferCentre`: a symbol closer than `apart` by a rounding error no longer counts as met, so a symbol just moved is
  not met again by its own rounding and the later neighbours are tested; the passes are bounded at four per placed
  symbol. New test: rows of three to five buffers at every degree and four scales, and random groups around the node,
  draw no two symbols on each other (it fails on the loop before the round).
- Minors done: the pallet colour rule has a test; the fallback glyph of a vehicle carrying a pallet says "loaded" and a
  0.18.0 warehouse's fallback glyph keeps its text; "five buffers" corrected below; the bench README says where the
  0.19.0 figures are; the review shot `corridor-select-buffer` selects the sink `East-In`; long comment lines wrapped.
  Left: Minor 2 (pending requests in Goods, for the maintainer), Minor 3 (a selected buffer relates the vehicles bound
  for its node; plan 5, Task 66 relates by missions), Minor 5 (a minimum height of a low bar), Minor 9 (text overlaps
  at symbol level), and a row of three buffers reaching beyond the fit margin.

#### Frozen fixture and legacy copies

`studio/fixtures/frozen/corridor-wait-0.18.0.json` is the byte copy of `git show
v0.18.0:studio/fixtures/map/corridor-wait.json`, the frame the 0.18.0 release recorded (warehouses, orders, the states
`TRAVELING_LOADED` and `WAITING_LOAD`, `load`); it is never regenerated. The copies of `tests/fixtures/traces/legacy_examples/`
are no longer read by the map generator; `tests/intralogistics/test_legacy_examples.py` still runs them (the coverage
floor, Task 16), so they stay until Task 18.

### Task 18: removal of the aggregate model (W12, W13, W42, §5.8, §5.9)

Base `16262a6e`. Deleted: `warehouse.py`, `order.py`, `FleetCoordinator` and its helpers (`fleet.py`), the old
strategies and policies (`DispatchStrategy`, `DispatchContext`, `NearestIdleStrategy`, `RoundRobinStrategy`,
`RepositioningPolicy`, `RepositioningContext`, `NearestParkingPolicy`, `ReplenishmentPolicy`, `ReorderPointPolicy`,
`LoadRecoveryStrategy`, `ReturnToOrigin`, `ResumeDelivery`, `StayInPlace.reposition`, `ranking_route`, `_cost`),
`OrderEMACollector`, the events `order.*`, `fleet.pending_changed`, `warehouse.*` and `agv.load_changed`, the vehicle's
`current_load`, `order` and `can_carry` with the state fields `load` and `order`, `AGVType.weight_capacity`,
`volume_capacity`, `low_battery_threshold`, `critical_battery_threshold` and `compatibility_fn`, the battery's
thresholds, `is_low` and `is_critical`, `TravelOutcome.NO_ROUTE` (the trip raises W42's `ValueError` naming the router
at its two no-route places; the mission executor lost its branch), `ParkingArea.enter` and `available_capacity`,
`ChargingStation.recharge(on_granted=)` with the slot wait it served, the purpose `clear_node`, `_legacy_simple_system`,
the layout's `warehouse` placement and the production kind `order`. Changed: `Fleet` has its own `FLEET_STATE`
(`waits`, `stuck_waits`, `deadlocks`; no `pending`); `charging.ended` declares no touch (stage 2 ruling 11); a swap
reports the slot it frees with `charging.left` after its `charging.ended`, and its `finally` releases the slot only
while the run has not failed (as `recharge`); `ChargingStation.request(agv)` no longer takes or stores `until` (the
executor keeps it); `recharge` charges only a vehicle on its place (`ValueError` otherwise); `Layout.validate_fleet` is
public; the `node_ids` error names the target's kind and lists `buffer`, `parking_area` and `charging_station`, so a
0.18.0 bundle with a `warehouse` target raises `LayoutError` naming it and `Trace.open` of a 0.18.0 trace raises
`TraceCorrupted` wrapping it (controller ruling B2; Studio's reader still opens both).

#### Classification of the modules

Written while each module was edited (not before every edit: see the report's deviations). Classes as in Task 16.

| Module (tests at the base) | Kept | Restated | Deleted | New |
|---|---|---|---|---|
| `test_warehouse.py` (12), `test_order.py` (9), `test_policies.py` (52 collected) | | | all: `Warehouse`, `TransferOrder` and the 0.18.0 strategies and policies (§5.8, W12); the choices of the policies were restated on the stock slots in Task 15 | |
| `test_legacy_coordinator.py` (54 collected), `test_legacy_examples.py` (7), `test_legacy_charging.py` (4), and `tests/fixtures/traces/legacy_examples/` (four 0.18.0 example copies, read by nothing else) | | | all: kept only for the coverage floor until the old layer went (Tasks 14 to 16) | |
| `test_parking.py` | the route-cost test, `TestRepr` | `TestAvailableCapacity` (3) on `available` with `reserve`, `arrive`, `leave` | 15 collected: `TestEnterLeaveLifecycle`, `TestBlockingWhenFull`, `TestPerAGVRequestTracking`, `test_enter_already_parked_is_noop` (2), `test_simultaneous_entries_share_one_admission` (2), `test_interrupted_entry_releases_its_reservation` (3), `test_duplicate_waiters_cancel_independently` (4): `ParkingArea.enter`, a waiting admission, is removed (§5.8; places are reserved at the decision, W48, F-16; `test_places.py` covers reserve, arrive, leave) | |
| `test_resource_events.py` | the traffic tests, the replay of full systems | the swap test (`charging.left` added), the recharge test on places with the request queue, the interruption cleanup (swap 3 phases, recharge on its place); `test_slot_request_withdrawn_while_waiting_emits_nothing` and `test_container_built_like_simpy_reports_nothing`, the resources' own cases, as one test on a station's slots and swap pool | `test_inventory_levels_replay` (`Warehouse`, §5.8); the two parking tests of `enter`; the recharge cases `queued` and `granted` (the slot wait of `recharge`) | |
| `test_charging.py` | the swap tests, the fleet tests | 6 tests on places (`_on_place`: reserve and arrive), `test_slot_blocking` as a queued request served at the first vehicle's departure, `test_metrics_tracking` with the recharged vehicles leaving | `test_interrupted_operation_releases_slot[queued-recharge]`, `[granted-recharge]` (the slot wait of `recharge`) | the swap's guarded `finally` |
| `test_idle_power.py` | all but one | `test_a_recharge_outside_the_charging_state_does_not_drain_while_it_charges_but_does_while_it_waits` on places (fix round 1, below; deleted in the task's commit) | | |
| `test_agv.py` | all but five | `test_load_weight_and_loaded_read_the_cargo` on a pallet | the four `can_carry` tests: capacities and `compatibility_fn` (§5.8; `compatible` replaces the latter) | |
| `test_battery.py` | all but two | | `test_is_low_threshold`, `test_is_critical_threshold` (thresholds removed, §5.8; charging is the charging slot's decision) | |
| `test_missions.py` | all but two | `test_a_fleet_and_a_fleet_coordinator_share_the_kind_fleet_and_its_counters` as `test_a_fleet_has_its_own_state_the_three_traffic_counters` (the same world without the old coordinator's vehicle) | `test_the_old_coordinator_refuses_a_vehicle_without_a_battery` (`FleetCoordinator`) | |
| `test_collectors.py` | the fleet collectors' tests | | the three `OrderEMACollector` tests (§5.8) | |
| `test_builders.py` (intralogistics) | all | five export tests on the names of 0.19.0 | | |
| `test_import_audit.py`, `tests/core/test_public_api.py` | all | the component check and the subprocess import on `Fleet` | | `test_removed_modules_are_gone`, `test_removed_names_are_not_exported`, `test_the_exports_of_0_19_0` |
| `tests/layout/test_facility_placement.py`, `tests/core/test_trace_fixtures.py`, `studio/packages/trace/test/metadata.test.ts` | all | | | the 0.18.0 bundle and trace refused naming `warehouse` (Review Focus 4); Studio opens that trace |
| `test_travel.py`, `test_wait_route_state.py`, `test_stop_requests.py`, `test_run_failures.py`, `test_entities.py`, `test_places.py`, `test_bindings.py`, `test_idle_traffic.py`, `test_traffic_scenarios.py`, `test_vehicle_states.py`, `test_buffer.py`, `test_stock_slots.py`, `test_idle_search_oracle.py`, `test_random_worlds.py`, `tests/layout/*` | all, with the changes below | | | |

The other test files that named the capacities (36 files with `AGVType(weight_capacity=, volume_capacity=)`, among
them `pallet_support.py`, `traffic_support.py`, `test_buffer.py`, `test_pallets.py`, and the examples, benchmarks,
`studio/bench/glyphs.py` and the docs blocks that run) only lose the two arguments; the positional calls of
`tests/layout` (`test_handles_only.py`, `test_vehicle_size.py`, `test_binding.py`, `test_traffic_fields.py`) lose the
two positional capacities (and, in the positional-order test, the compatibility function and the thresholds).

#### Changed expectations

| Test | Old | New | Cause |
|---|---|---|---|
| `test_travel.py::test_no_route` (2) | outcome `TravelOutcome.NO_ROUTE` | `ValueError` "ShortestDistanceRouter returned no route from A to B for V, a travel its fleet validated"; the log line unchanged | W42: the trip raises at its two no-route places (removed name `NO_ROUTE`) |
| `test_travel.py::test_no_route_back_after_a_step_aside`, `test_wait_route_state.py` l. 331 | outcomes `{B: ARRIVED, A: NO_ROUTE}` | `ValueError` "... no route from D to S for A"; the run then continues and `B` arrives (`{B: ARRIVED}`); A on `D`, its route cleared | as above |
| `test_wait_route_state.py::test_no_route_leaves_the_route_null` | `{V: NO_ROUTE}` | `ValueError`; `outcomes == {}`; every recorded route null | as above |
| `test_travel.py::test_purpose_make_way_and_clear_node_are_the_routed_reason` | renamed `..._make_way_and_rest_...`; purposes `make_way`, `clear_node`, `charge`, reasons `make_way`, `clear_node`, `travel` | purposes `make_way`, `rest`, `charge`, reasons `make_way`, `rest`, `travel` | the purpose `clear_node` went with `FleetCoordinator._clear_service_node` |
| `test_stop_requests.py::test_a_critical_level_found_at_the_goal_arrives` | `battery.is_critical` with a threshold of 0.5 | `battery.level_pct <= 0.5` | thresholds removed (§5.8) |
| `test_run_failures.py::test_a_run_plans_through_a_low_battery` | `critical_battery_threshold=0.5` on the type | no threshold; times and level unchanged | as above |
| `test_run_failures.py::test_idle_power_that_overdraws_at_a_charge_keeps_the_slot` | the recharge waits for a slot | the vehicle reserves and arrives at 10, then recharges; failure at 10, `slots_in_use` 1, no `charging.ended` (unchanged) | the slot wait of `recharge` removed |
| `test_charging.py` (5 recharge tests), `test_bindings.py` (4) | `recharge` of a vehicle with no place | the vehicle reserves and arrives first; every time unchanged (50, 50 and 100, 25, 0, 50, 92; 7, 50, 8, the drawn sum) | as above |
| `test_charging.py::test_slot_blocking` | the second recharge waits for the slot | the second vehicle's request is queued; it is reserved when the first leaves at 50; finish times 50 and 100 unchanged | as above (W48) |
| `test_charging.py::test_metrics_tracking` | the swap waits for a slot until the second recharge ends | the recharged vehicles leave at once; the swap gets the slot at 40; totals 2, 1 and 92 unchanged | as above |
| `test_resource_events.py::test_swap_updates_pool_and_battery` | `charging.ended` sets `slots_in_use` | `charging.ended` carries no delta; a `charging.left` after it sets `slots_in_use` (1, 2, 1, 0 unchanged) | stage 2 ruling 11; brief |
| `test_resource_events.py::test_recharge_slots_and_interruption` | ended A 5, started B 5, ended B 6 (interrupted), started C 6, ended C 11 | ended A 5, left A 5, started B 5, left B 6 (no `charging.ended`: its charge did not end), started C 6, ended C 11, left C 11 | places held until the vehicle leaves (W48); the slot wait removed |
| `test_resource_events.py::test_charging_interruption_replays_resource_cleanup[recharge-active]` | started == ended == `["W"]` | started == left == `["W"]`, ended `[]` | as above |
| `test_entities.py::test_kinds_ids_and_initial_state` | the `agv` state with `load` and `order`, the `fleet` state with `pending` | without them | removed state fields (§5.8) |
| `test_entities.py::test_facility_snapshots_follow_their_resources` | parked by `enter` | parked by `arrive` before activation; `["B", "A"]` unchanged | `enter` removed |
| `test_agv.py::test_creation`; `test_load_weight_and_loaded_read_the_cargo` | `current_load is None`; a load of 0.3 and 5.0 kg summed | `pallet is None`; a pallet of 2.0 kg | `current_load` removed |
| `test_agv.py::test_defaults`; `test_battery.py::test_creation_defaults` | `compatibility_fn(sku)`; `is_low`, `is_critical` false | lines removed | removed names |
| `test_vehicle_states.py::test_a_travel_reads_the_cargo_only_through_load_weight_and_loaded` | the travel module reads neither `current_load` nor `pallet` | it does not read `pallet` | `current_load` removed |
| `test_places.py::test_the_places_refuse_what_they_cannot_hold` | `request(agv, 1.0)` | `request(agv)`; a recharge of a reserved vehicle not arrived raises `ValueError` | `request` no longer stores `until`; recharge on a place only |
| `test_idle_traffic.py` (11 reads) | `area.available_capacity` | `area.available`, the same values (every place holds a request of the area's resource) | `available_capacity` removed |
| `test_buffer.py::test_a_buffer_is_placed_beside_its_node_like_a_facility` | `placement_defaults("buffer") == placement_defaults("warehouse")` | `== placement_defaults("parking_area")` | `warehouse` is no placement kind (B2) |
| `tests/layout/test_auto.py` (4 tests), `tests/layout/test_types.py` | kind `warehouse` placed automatically; `order` not placeable | `buffer`; `coordinator` in the list of kinds not placed | as above; `order` is no production kind |
| `test_idle_search_oracle.py` (2) | bindings of `standard_target` in `fleet` and `travel` | `travel` only | `fleet.py` no longer imports it |
| `test_stock_slots.py::test_the_slots_listen_to_their_triggers` | `StayInPlace().reposition(...) is None` | line removed | `StayInPlace.reposition` removed |
| `test_traffic_scenarios.py::test_with_the_default_router_...` | the reference patches `View.route_cost`, `NearestIdleStrategy.select`, `NearestParkingPolicy.reposition` and three `FleetCoordinator` methods; it records `order.assigned` too | `View.route_cost` only; `mission.confirmed` and `agv.routed` (the same decisions: no run reached the others) | the classes removed |
| `test_random_worlds.py::test_world_spec_draws_are_those_taken_before_the_new_layer` | `repr(world_spec)` with `low_battery_threshold`, `critical_battery_threshold`, `clear_service_nodes` | the fields renamed `low_battery`, `critical_battery`, `clear_service` (drawn, not applied); the test maps the names back and `SPEC_DRAWS` is unchanged | the grep of the task |
| `test_random_worlds.py` `FINGERPRINTS` (26, 88, 182, 236, 272) and `SAFETY` (100017, 100039, 100040, 100045, 100083); `tests/layout/test_binding.py::test_speed_limited_transport_...` (3 modes); `tests/layout/test_builders.py::test_prefixed_trajectories_...`; `test_builders.py::test_builder_digest` | the digests of the base | re-pinned (values in the tests); the events, payload and deltas, recorded at the base and here with a bus subscriber, are identical once the `load`, `order` and `pending` keys are dropped from the `create` operations | the state fields removed (§5.8) |
| `tests/layout/test_final_regressions.py::test_diagnostics_follow_execution_order_then_file_and_unstaged` | the name | `test_diagnostics_follow_the_order_of_execution_then_file_and_unstaged` | the grep's `on_order_` matched `execution_order_` |
| `test_examples.py` (3 lines) | `Warehouse inventory`, `Multi-Warehouse Distribution Hub` | `Buffer stock`, `Multi-Buffer Distribution Hub` (the examples' printed headings, and the docs page's copy) | the grep |
| `test_fleet_events.py::FLEET_KINDS` | with `order` | without | the kind is gone |

Fixtures regenerated: the frames of `studio/fixtures/map` (nine of ten; `production.json` unchanged) each equal the
previous one with the vehicles' `load` and `order` and the fleet's `pending` removed (checked by comparing the parsed
JSON); `sprites.json` is built by hand in `generate_map_frames.py`, whose vehicles and fleet lose those keys.
`tests/fixtures/traces/generated/example_traffic.simtrace` and its expected JSON are regenerated (the expected document
equals the previous one without the three keys); the other generated traces were regenerated and restored, their
canonical content unchanged. The frozen fixtures are unchanged. New: `tests/fixtures/traces/legacy/example_traffic-0.18.0.simtrace.gz`,
the byte copy of `git show v0.18.0:tests/fixtures/traces/generated/example_traffic.simtrace` gzip-compressed (its
header names a KPI of 0.18.0's `TrafficKPIs` that the removal grep, reading binary files, would find), read by the
two B2 tests and the TypeScript test.

The number literals of every edited test module were diffed against the base by their syntax trees: the modules whose
multiset changed lose only the capacities and thresholds of the vehicle types, the literals of the deleted tests and
of `path_length_rankings`' removed patches, and gain the literals of the new tests (`test_charging.py`, `test_import_audit.py`,
`test_facility_placement.py`, `test_resource_events.py` 11 and 12 for the times of the restated events); no time of a
kept scenario changed.

#### Fix round 1 (review of Task 18)

- Important 1. `ChargingStation.recharge` lost, with the slot path, the rule that the time of a charge does not drain
  idle power for a vehicle outside `CHARGING` (the review's probe: idle power 0.5, level 50, `IDLE`, a recharge to 100
  ended with `battery_level_now()` 75.0 and 70.0 ten later). `recharge` now declares the level up to date when the
  charge ends or is interrupted (`agv.skip_idle_power()` in a `finally` guarded by `env.failure is None`, as the removed
  path did); for a vehicle in `CHARGING` this changes nothing (accrual there already moves the accounting to now), and
  every digest of the suite holds. `test_idle_power.py::test_a_recharge_outside_the_charging_state_does_not_drain_while_it_charges_but_does_while_it_waits`,
  deleted in the task's commit, is restated on places: A recharges on its reserved place from 0 to 50; B's request is
  queued and B, `IDLE`, waits for the place until A leaves at 50 (the request queue of W48, where 0.18.0 waited for a
  slot: the wait is kept, through the queue), then charges from 25 for 75. Every value of the base test is kept:
  `agv.battery_changed` A (50, 100), B (50, 25) and (125, 100); levels (57.5, 95.0) ten after. Without the fix the test
  gives (32.5, 57.5). The docstrings `charging.py:81-83` and `agv.py:709-712` are true again; `recharge`'s docstring
  says it.
- Minor 1. The inner `except BaseException` of `swap` puts the pool's battery back or cancels the get only while the
  run has not failed; `test_charging.py::test_a_swap_closed_after_a_failed_run_keeps_the_pool_as_at_the_failure` closes
  the suspended swap after a failure at 5 of its 10: no `charging.pool_changed`, pool 0, slot taken.
- Minor 9. `test_fleet.py::test_a_vehicle_at_zero_on_its_station_has_no_route_elsewhere_and_does_not_fail` (router by
  length and by time): `send` and `assign` for a vehicle at exactly 0 on its fleet's station node are refused
  `unreachable` and the run does not fail; it covers `fleet.py:564`.
- Minor 6 (the stale docstrings of `src/`): `agv.py:587` names reports, views and decision slots in place of dispatch
  strategies and low-battery callbacks; the broken line of `charging.py:81-82` is rewrapped. The test docstring of
  `test_charging.py:421` ("as `recharge`") is true again with `recharge`'s guarded `finally`.
- Left, as the coordinator ruled: Minors 2 and 3 (`swap` on the old slot protocol and its two meanings of
  `charging.ended`: for Davide), 4 (the area's `simpy.Resource` and `_agv_requests`), 5 (`SKU.volume`), 7 (the spec
  fields of the random worlds), 8 (the cause's class in the trace test), 10 (process, disclosed), 11 (the three
  `isinstance(fleet, Fleet)` of `coordinator.py`).

Whole suite with coverage after the round: 7188 passed, 1 skipped, coverage 99.34 % (99.3351 %), 142 s, with the
uncommitted documentation work of Task 19 in the worktree (no docs test failed). `ruff check`, `ruff format --check
src tests benchmarks examples studio/bench` (435 files; `docs` left out, being edited by Task 19) and `ty check src`:
clean. The removal grep, on a `git archive` of the round's commit: no output.

### Task 20: fixes of the safety evidence (findings 2 to 4 of "Evidence", Task 20)

Classification of `tests/intralogistics/test_random_worlds.py` before it was edited: every test kept as is but
`test_a_replacement_hole_run_needs_the_fix_of_its_hole[(4100399, congestion)]` (its replacement run changes) and the
eager-rule test's set of runs (follows `REPLACED`); four new tests. `random_worlds.py` changes the battery mapping of
the worlds `charge_unreachable` names and two checks of the monitor; no number literal of a travel, motion or routing
module changed.

| Test | Old | New | Cause |
|---|---|---|---|
| `test_random_worlds.py::REPLACED` (`test_a_replacement_hole_run_needs_the_fix_of_its_hole`, the hole runs) | 4100399 congestion replaced by 9933162 congestion (`StandardTrafficPolicy`) | 9936628 congestion (`WaitOnly`; reports the open wait only with both fixes undone, like 9933187) | the whole-run battery rule maps world 9933162 for the whole run, and its congestion run no longer shows the case with the fixes undone. No other run under the congestion router and `StandardTrafficPolicy` shows it among seeds 9933000 to 9933999 and 9936500 to 9937299 but 9933263 and 9933276, already taken |
| `test_random_worlds.py::test_a_controller_that_reports_waits_stuck_too_eagerly_does_not_clear_the_hole_runs` | 7 runs (4 kept, 3 replacements under `StandardTrafficPolicy`) | 6 runs (4 kept, 9933263 and 9933276 congestion); `EAGER_UNSEEN` adds 9936628 congestion, which does not show the eager rule's fault | as above |

New tests: `test_a_world_whose_fleet_cannot_reach_a_charger_everywhere_gets_a_capacity_for_the_whole_run`,
`test_the_world_that_could_not_charge_reaches_its_end_with_the_whole_run_capacity` (6),
`test_a_move_to_park_given_up_back_into_its_retry_delay_ends_the_travel` (2),
`test_a_trip_to_park_pre_empted_in_its_instant_needs_no_slot`; each fails before its fix. Fix round 1 (review of
Task 20a): `test_a_wrong_or_missing_traffic_report_is_a_violation` gains two cases of a new mutant,
`_slot_given_back_as_a_wait_opens` (worlds 182 and 619, shortest: a slot given back as a real traffic wait opens is
reported; both fail with the guard of `514f1a02` replaced by `if True:`), and
`test_a_trip_to_park_routed_again_after_its_pre_emption_without_a_slot_is_a_violation` (2000575 fastest, 991.355; fails
without the reset of the exemption at a new route). The exemption of `7a6afda8` is now per slot (the area whose node
is the trip's goal) rather than per vehicle. The monitor changes no run; it can only report more, and the safety ranges
were not run again after this round (`test_random_worlds.py` and `test_layout_safety.py` pass).

### Task 20c: the give-ups of rest and make-way moves (W63, finding 1 of "Evidence", Task 20)

Classification before the edit. `tests/intralogistics/test_random_worlds.py`: every test kept as is but
`test_a_move_to_park_given_up_back_into_its_retry_delay_ends_the_travel[2000422-fastest]` (one instant fewer) and the
hole run 500198 fastest of `test_a_run_with_a_wait_behind_a_reported_wait_ends_with_every_open_wait_reported` (replaced
through `REPLACED`, which also adds a case to `test_a_replacement_hole_run_needs_the_fix_of_its_hole` and moves the run
from the eager-rule test to `EAGER_UNSEEN`); one new test. `tests/intralogistics/test_missions.py` and
`tests/intralogistics/test_decision_round.py`: kept as is; one new test each (three cases in the second, one per
router). No other test changed: the whole suite passes with the change in `MissionExecutor`. The number literals of the
three files were diffed against the old files after the edit: the only literal removed from an assertion is 76.713;
the others are added by the new tests and docstrings.

| Test | Old | New | Cause |
|---|---|---|---|
| `test_random_worlds.py::test_a_move_to_park_given_up_back_into_its_retry_delay_ends_the_travel[2000422-fastest]` | `agv-d`'s make-way moves to park given up back into the retry delay at 72.963, 74.838 and 76.713 | 72.963 and 74.838; at 76.713 `agv-c` reroutes and the run takes another course (it still reaches its end, no violation) | W63: `agv-d`'s make-way moves have given up at 64.215, 72.963 and 74.838 with no move arriving and no mission concluded since the move of 29.969, so its move of 75.838 is offered no give-up. The W61 case (a vehicle in its retry delay moved out of the way, the move given up back into the delay) still shows twice |
| `test_random_worlds.py::REPLACED` (the hole runs; `test_a_replacement_hole_run_needs_the_fix_of_its_hole`) | 500198 fastest, kept from Assignment 3 (hole R, `FOUND_SINCE`), reaches its end | replaced by 9933368 fastest (`WaitOnly`; reports an open wait with no report with the check alone undone, and with both fixes undone as the test does) | W63: 500198 fastest now fails with `deadlock` at 292.333 (monitor clean): `agv-c`'s make-way moves give up at 79.747, 99.935 and 178.307 with no move arriving and no mission concluded between, so its make-way move of 180.558 is offered no give-up (182.809: `agv-a` reroutes) and the run takes another course. 9933368 is the first run under the fastest router from 9933000 on that needs the fixes and whose seed no replacement uses (9933008, 9933017, 9933023, 9933024, 9933041, 9933087, 9933142, 9933172, 9933174, 9933246 and 9933293 need them and are taken); no run under `StandardTrafficPolicy` and the fastest router of seeds 9933000 to 9933699 needs them. The hole runs stay 36, all reaching their end |
| `test_random_worlds.py::test_a_controller_that_reports_waits_stuck_too_eagerly_does_not_clear_the_hole_runs` | 6 runs (4 kept, 9933263 and 9933276 congestion) | 5 runs (3 kept: 4300647 fastest, 4320963 congestion, 4411303 shortest; 9933263 and 9933276 congestion); `EAGER_UNSEEN` adds 9933368 fastest, which does not show the eager rule's fault | as above |

New tests: `test_missions.py::test_the_give_ups_of_moves_count_per_vehicle_until_a_move_or_a_mission_completes` (the
hook's count through rest and make-way moves, its reset by a move that arrives and by a mission that concludes, and a
mission's travel reading its mission's count, W28), `test_decision_round.py::test_the_rest_moves_of_a_vehicle_give_up_to_the_bound_then_the_deadlock_fails_the_run`
(the 100381 shape in seven nodes, under the three routers) and
`test_random_worlds.py::test_the_rest_moves_of_100381_give_up_to_the_bound_and_the_run_reaches_its_end`; each fails
before the change (the first reads 0 for every move, the second runs to its horizon of 100.0, the third fails with
`battery_depleted` at 2729.129). The W61 tests (`test_missions.py`, `test_decision_round.py`, `test_places.py`,
`test_stock_slots.py`) pass unchanged.

### After the review of plan 1

I1 (a) and (b) of `specs/research/2026-12-02-warehouse-plan-1-review.md`, in `travel.standard_target`: none changed.
No expectation of an existing test changed and `tests/intralogistics/idle_search_oracle.py` passes unedited; the new
tests are `TestNoWayOut` in `tests/intralogistics/test_idle_search_oracle.py`. The choice for (a): restricted to the
built-in controller and its own view (types exactly `ReservationController` and `ReservationView`, the view's graph
the host's), as the deferred route check is restricted to the built-in routers; the `TrafficView` protocol is
unchanged, since a property stated there binds every user controller, and one that broke it would get None where a
node passes, with nothing to detect it. (a) is also restricted to idle searches (rest and make-way moves, those of
I1): applied to every search it leaves the router unasked in `TestScenes::test_no_candidate_has_a_route`, whose
pinned router log (search and oracle each ask for `Z`) would change. (b) tests the first claim for a blocked item
under that controller and view only, after the check of the route (which `TestRouters` pins first), once per distinct
claim of a search.

Ruling of the controller on the review of this fix (`.superpowers/sdd/2026-12-02-warehouse-1c-migration/fix-i1-review.md`,
Importants 1 and 2): both restrictions stand. The pinned router logs of `TestRouters` and `TestScenes` document the
order "routes checked only when examined" and "asked once per candidate" that routers of the user's own may rely on,
and widening gains nothing on the benchmark (no search of its first hour is not idle, and at most 47 of its 5,004 route
checks are of a candidate whose first claim is blocked). What they leave as before, counted by the review on 100
random worlds (seeds 100000 to 100099): 7,283 of the 9,807 route checks are of candidates whose first claim is
blocked, and 146 searches that are not idle have every way out blocked (2,047 router calls, 2,020 route checks, all
for an answer of None). Where the whole search would raise (a router that raises, or an invalid route of a router of
the user's own), the idle search cut short answers None: documented in the docstring and the guide rather than made
equal, which would mean asking the router; a new scene in `TestNoWayOut` shows it.

I2, I3 and I4 of the review: no expectation of an existing test changed. I2: the round keeps the vehicles a `Stay`
was applied for until its decisions end and `View.idle_vehicles` leaves them out (the alternative not chosen: a query
`View.stayed()`, which every slot would have to read); the `not_idle` check of a `Stay` reads the fleet's own idle
state, so a slot that answers `Stay` for the same vehicle without reading the view still stalls
(`test_more_decisions_in_a_round_than_its_bound_stall_the_run`, unchanged). New test
`test_decision_round.py::test_a_rest_slot_without_memory_that_answers_stay_stops_asking` (the review's probe; failed
`stalled` at 6.0275 before). I3: `View.idle_vehicles`, `ready_vehicles` and the stock rest slots' vehicle list leave
out a vehicle without a node; new test `test_fleet.py::test_the_stock_slots_leave_out_a_vehicle_without_a_node`, one
case per stock slot, on the review's model: before the fix `NearestIdle`, `RoundRobin`, `NearestParking`,
`ThresholdThenFull` and `EnergyAware` raised `RuntimeError: ghost has no current node`; `StayInPlace` never asks for
the node of a vehicle that need not move (none without a node must), and its case failed only on the view's list. I4:
new tests `test_view.py::test_the_energy_of_a_route_is_drawn_at_each_arc_cap` and
`test_travel.py::test_an_arc_drains_its_energy_at_its_average_speed`, values by hand; each fails under one of the
review's mutations (drain at twice the average speed; estimate without the arc's limit; estimate without the floor at
0), checked by editing `travel.py` and restoring it. The safety script on the hundred worlds from 100000 gave output
identical to the run before the fixes (but for the wall-clock line) after I2, after I3 and at the end.

M1 of the review, left to documentation (the alternative the review names): a refusal at construction would refuse the
`Controller(charging=...)` without a rest slot that 21 call sites of the existing tests build on purpose
(`test_stock_slots` 14, `test_fleet` 2, `test_charging` 2, `test_idle_power`, `test_traffic_scenarios`,
`test_decision_round`; and two cases of the new I3 test); none in the examples, benchmarks or random worlds; the
docstring of `Controller` and the guide now say that such a vehicle is lost to the stock dispatch slots and that nothing
fails the run (corrected in the fix round of this session: that holds under free flow and `WaitOnly`; under
`ReservationController` with `StandardTrafficPolicy` a make-way request moves the vehicle off the station and it is idle
again, and with idle power and a battery emptied meanwhile that request fails the run with `battery_depleted`, as the
review of this session measured; the docstring, the guide and the changelog now state both cases). M3: the design's §5.4 sentence, W56's row and the guide give the rule the round has. M7, left: a refusal
in `Fleet.assign` needs the request the mission serves passed to the fleet (the coordinator calls `assign` while the
request is still open), the same refusal in `Fleet.replace_pallet`, and it makes illegal the scenario of
`test_stock_slots.py::test_nearest_idle_skips_a_request_whose_pallet_was_taken`, which takes a requested pallet by a
direct `assign`; no random world calls `fleet.assign`.

M9 of the review (corrections of this record, no test changed): the two §17 scenarios of `test_traffic_scenarios.py`
that run differently from 0.18.0 across instants are now rows of its table, with the review's measurements on both
trees, and the sentence that said every scenario keeps its graph, vehicles, starts and times names them; the row of
`test_time_spent_charging_does_not_drain_but_time_queued_for_a_slot_does` no longer calls B's events those of 0.18.0.

M10 of the review, the parts that are a small test edit moving no pinned value:
`test_idle_traffic.py::test_an_interrupted_idle_move_of_a_kinematic_vehicle_gives_the_slot_back_even_if_it_ends_on_the_target`
(kept as is but for these assertions) again requires exactly one interrupt after the first parking reservation, as
0.18.0 did (`07fbc29a:tests/intralogistics/test_idle_traffic.py:713`; the first reservation is read as `[0]`, since
the rest slot reserves the place again after the second mission), and asserts at mission level, under
`ReservationController`, what the pre-empted move holds where it comes to rest: that node only (`ledger.held`, `F2`
or `END`) and no pending claim (`view.pending` over every resource), the property 0.18.0's
`TestInterruptSafety` (`07fbc29a:tests/intralogistics/test_coordinator.py:1578`, `:1883`) asserted. No value moved.
Left, with the cause: `test_two_fleets_share_a_controller` keeps no rest slot (a rest slot would add the moves off the
bays and change the times it pins; recorded above); the seeded whole-run series of `FleetTimeSeries` need new
fixtures, a task of its own.

The fix round of session B (review `.superpowers/sdd/2026-12-02-warehouse-1c-migration/fix-b-review.md`): no
expectation of an existing test changed. Important 1 corrected M1's text (above). Important 2: since I3,
`View.idle_vehicles()` raised `LayoutNotReady` before preparation, where it answered before; a vehicle declared with a
node now counts as having one (`AGV._has_node`, which reads the pending node), in both lists and the rest slots' list,
so the lists answer before preparation as they did, and only a vehicle declared without a node is left out. Chosen
over "the lists are read after preparation" because the two lists read no other physical field and answered there in
the base; `node()` and the route queries still raise. New tests: `test_view.py::test_the_vehicle_lists_answer_before_the_layout_is_prepared`
(failed with `LayoutNotReady` before the change),
`test_decision_round.py::test_a_second_round_at_the_same_instant_sees_the_stayed_vehicles_idle_again`, and the I3 test
parametrized over free flow and `ReservationController`. Minors 1, 2, 5, 6, 7, 9 and 10 are documentation and
formatting. Left: Minor 3's second half (that the mark is cleared before the end of the round is not observable through
the public API: a `Stay` and the end-of-round check test the same condition on the state of the same instant); Minor 8
(moving `speed_world` and `test_fleet.model` to a support module is a refactor of test helpers). Decision 34 is marked
settled by W65.

W65 (Davide, 2026-12-04; design §4): `ChargingStation.swap` is dropped with the last use of the 0.18.0 slot protocol,
and `charging.ended` means only the end of a charge at a place (no delta, no place freed). Removed: `swap`,
`_replenish_pool`, the station's SimPy slot resource (`_SlotRequest`, `_slot_changed`) and its battery pool
(`_pool_changed`), the arguments `supports_swap`, `swap_pool_size`, `swap_time`, `swap_recharge_time`, the counter
`total_swaps`, the event `charging.pool_changed` (`ChargingPoolChanged`, emitted only by the pool) and the module
`intralogistics/_resources.py` (`NotifyingResource`, `NotifyingContainer`, used only by the station). `n_slots` below 1
now raises `ValueError` naming the station, where `simpy.Resource` refused it. Kept, by the controller's ruling (option
1 of `.superpowers/sdd/2026-12-02-warehouse-1c-migration/w65-report.md`): the station's state field `swap_pool`, always
null, and the field `mode` of `charging.started` and `charging.ended`, always `recharge`. Removing `swap_pool` changes
the projected initial state of every run with a charging station: measured on the random worlds 100000 to 100019, the
fingerprint changed in all 20 with events and outcomes equal, and every random world has a charger; removing `mode`
changes the projection of every charge event. Both stay while the comparison of the random worlds with 0.18.0 is open
(I5); their removal is a later, digest-changing step for the coordinator to schedule. Removing the slot resource alone
was measured to change nothing: on the random worlds 100000 to 100099 every recorded run (events, initial and final
states, end, quiescence, violations, fingerprint, failure) was equal with the station's places reserved without it.
The safety script on the hundred worlds from 100000 gave output identical to the run before the change (but for the
wall-clock line).

Classification (written before the test modules were edited): `test_charging.py`: the swap tests deleted with W65
(`TestChargingStationSwap`, four; `test_a_run_that_fails_during_a_swap_leaves_its_slot_taken`;
`test_a_swap_closed_after_a_failed_run_keeps_the_pool_as_at_the_failure`; `test_interrupted_swap_preserves_pool`,
two; the three `swap` cases of `test_interrupted_operation_releases_slot`); `test_metrics_tracking` and the recharge
case of `test_interrupted_operation_releases_slot` restated without the swap; the rest kept as is.
`test_resource_events.py`: `test_swap_updates_pool_and_battery` and the three `swap` cases of
`test_charging_interruption_replays_resource_cleanup` deleted with W65;
`test_a_slot_request_withdrawn_while_waiting_and_a_loose_container_report_nothing`, the cases of the removed
`_resources.py`, deleted with W65; the recharge case and `test_recharge_slots_and_interruption` restated; the congested
replay kept, its second station built without the pool it never used; the traffic tests kept as is.
`test_idle_power.py`: `test_a_swap_restores_the_level_and_time_counts_again_from_its_end` deleted with W65, the rest
kept as is (`station_world` loses its `swap` parameter). `test_entities.py`, `test_capacities_and_counters.py`: one
test each restated. `test_fleet_events.py`: its docstring's table only. The number literals of these five modules were
diffed against `a0677b52`: every literal that left belongs to a deleted test, a removed swap argument or a row below.

| Test | Old | New | Cause |
|---|---|---|---|
| `test_charging.py::test_metrics_tracking` | two recharges and a swap; totals 2 recharges, 1 swap, occupied 92 | two recharges; totals 2 recharges, occupied 90 (50 + 40); `total_swaps` gone | W65 |
| `test_charging.py::test_interrupted_operation_releases_slot` (4 cases) | `[recharge-active]` on a station with a swap pool; asserts the private `_slots.count == 0`, `not _slots.queue`, `_swap_pool.level == 1` | one test, not parametrized, the same recharge case on a plain station; asserts the public `occupants`, `reserved`, `queue` empty and `available == 1`; renamed `test_an_interrupted_charge_changes_no_level_and_frees_the_place_on_leaving` after the review of W64 and W65 | W65 (the slot resource and the pool removed); the three `swap` cases deleted |
| `test_resource_events.py::test_charging_interruption_replays_resource_cleanup` (4 cases) | `[recharge-active]`, with a holder `H` used only by `queued`; `swap_pool` 1.0 at the end | one test, not parametrized, the same recharge case; `swap_pool` null; `started == left == ["W"]`, no `charging.ended`, as before | W65 |
| `test_resource_events.py::test_recharge_slots_and_interruption` | no `charging.pool_changed` | the assertion removed (the event is gone) | W65 |
| `test_resource_events.py::test_replay_equals_live_full_registry_fleet_example[congested]` | `SWAP` built with a pool of 1 (`swap_time` 2.0, `swap_recharge_time` 40.0), never used by the fleet | `SWAP` a plain station of one place; its `entity.created` records `swap_pool` null where it recorded 1.0, and the other 1,572 events of the run are equal, compared by their projection against `a0677b52`; same assertions. After the review of W64 and W65 the station is named `PLUG2` (variable `second`), which changes its id in the events and nothing the test asserts | W65 |
| `test_entities.py::test_kinds_ids_and_initial_state` | `CS` built with a pool of 2: `"swap_pool": 2.0` | `CS` a plain station: `"swap_pool": None` | W65 |
| `test_capacities_and_counters.py::test_the_facility_constants_keep_their_constructed_values` | the station's `_slots._capacity` set to 7 | that line removed: the station has no SimPy resource; `slots == 3` still asserted | W65 |

New test: `test_charging.py::test_a_station_without_a_place_is_refused` (`n_slots=0`).

### After the investigation of the deadlock share

The defects D1 and D2 of `specs/research/2026-12-02-warehouse-deadlock-share.md` (section 4), and the two leftovers of
W65 that Davide agreed on 2026-12-04 to remove now that fingerprints move anyway. One commit each. W66 is open: stage
2's ruling 23 (the stock rest slots asked at every `VEHICLE_IDLE`, retrying a vehicle that must move) is unchanged.

#### D1: `NearestParking` does not park again a vehicle that has just made way

The change: in `NearestParking._move`, a vehicle that need not move and became idle at this instant at the end of a
make-way move stays where it stands. The view gains the query `View.move_ended(agv)` (with `Fleet.move_ended` and
`MissionExecutor.move_ended`): the purpose of the last move when it ended at this instant, arrived or given up, where the
vehicle stands. `move_returned` is now that query restricted to a move that did not leave its node; its answers are
unchanged. `StayInPlace` is unchanged: it sends no vehicle that may stay.

Classification before the edit. `tests/intralogistics/test_stock_slots.py`: kept as is but
`test_a_rest_move_given_up_in_a_head_on_wait_is_not_sent_again_at_that_instant` (mission-level; the rest move after
the make-way move is gone); two new tests. `tests/intralogistics/test_random_worlds.py`: kept as is but the pinned run
of world 182 and two parametrized cases whose world no longer shows the case, replaced by another world (below); one
new test. `tests/intralogistics/test_layout_safety.py`: kept as is but the counts of
`test_clean_runs_exit_zero_and_are_counted`. `tests/intralogistics/test_view.py`: the set of the view's queries gains
`move_ended`. No other test changed: the whole suite passes. The number literals of the four modules were diffed against
`a2fd90f5` after the edit: every literal that left an assertion is in a row below (the old values stay quoted in the
docstrings that tell the change); the others are added by the new tests.

| Test | Old | New | Cause |
|---|---|---|---|
| `test_stock_slots.py::test_a_rest_move_given_up_in_a_head_on_wait_is_not_sent_again_at_that_instant` | routes of `vehicle-0`: rest at 0.0, make-way at 2.0, rest at 6.5; the run ends at 28.36 | rest at 0.0, make-way at 2.0; `vehicle-0` stays on `S2`; the run ends at 19.76 (one mission concluded, as before) | D1: `vehicle-0` is idle at 6.5 at the end of its make-way move, off a service node, so it is not sent to park |
| `test_random_worlds.py::FAILED[182]`, `FINGERPRINTS[182]` (`test_a_world_reproduces_its_pinned_run[182]`) | `("deadlock", 435.654)`, `82d283e1…` | `("deadlock", 316.938)`, `c2e68ad2…`; the features of `EXERCISED[182]` still exercised, no violation | D1: world 182's first fleet parks (`parking_policy`); a vehicle that made way is left where it went, and the run takes another course |
| `test_random_worlds.py::test_a_move_to_park_given_up_back_into_its_retry_delay_ends_the_travel` (cases `[2000040-shortest-agv-f-instants0]` and `[2000422-fastest-agv-d-instants1]`) | 2000040 shortest, `agv-f` at 396.493 and 398.195; 2000422 fastest, `agv-d` at 72.963 and 74.838 | one case, 2000422 fastest, unchanged; the 2000040 case dropped; the assertion tightened (fix round of the review of fix 2, I1): after `parking.released` with reason `stopped`, the vehicle's next state change, at that instant and with no mission event of the vehicle between, is `TRAFFIC_WAIT` from `UNLOADED_TRAVEL` | D1: 2000040 shortest runs another course and shows the W61 case no more. The commit of D1 first replaced it by 100250 shortest (`agv-e` at 322.53) and wrote that 100020 congestion showed it too; both were false: the old assertion intersected the instants of a `stopped` release and of any `TRAFFIC_WAIT` from `UNLOADED_TRAVEL`, and in 100250 the retry delay had ended 35 s before the move gave up (286.204 + 1.0), so the vehicle went to `IDLE` and the `TRAFFIC_WAIT` found at 322.53 was its mission's next give-up in the same instant. With the tightened assertion no world of 100000 to 100299 under any router, nor of 2000000 to 2000299 under the shortest router, shows the case (the review's scan); 2000422 fastest shows it at 72.963 and 74.838 |
| `test_random_worlds.py::test_a_victim_staged_in_the_round_before_an_unresolved_one_does_not_move[100059-shortest-agv-a-516.902]` | 100059 shortest, `agv-a` staged at 516.902 | replaced by 100014 shortest, `agv-g` staged at 486.861 | D1: 100059 shortest reaches its end. 100014 is the first world from 100000 under the shortest router whose run fails with a deadlock whose first round stages a step aside that never runs (others: 100023, 100029, 100033, 100036, 100039, 100064, 100066, 100069, and 100076, the other case) |
| `test_layout_safety.py::test_clean_runs_exit_zero_and_are_counted` | `ReservationController` runs of worlds 5 and 6: arcs 1600, traffic waits 156 | arcs 1574, traffic waits 152 (resolved deadlocks 19, stuck waits 2, missions 105, simulated time 4431, as before) | D1 |
| `test_view.py::test_the_view_exposes_queries_only` | `QUERIES` without `move_ended` | with `move_ended` | the new query |

Not moved, though the investigation listed it: `tests/intralogistics/test_invariance.py::test_digest_is_stable_across_hash_seeds_in_fresh_processes[reservation]`.
It compares the digests of fresh processes with the digest of the same run in the test's process, and pins no value;
the investigation's switch was made in memory, in its worker processes, and did not reach the fresh processes.

New tests: `test_random_worlds.py::test_world_9930742_under_the_standard_policy_parks_no_vehicle_that_has_just_made_way_and_returns`
(the world of D1 with `StandardTrafficPolicy` forced, under the fastest router and a horizon of 1500: before the change
the run was still going at the horizon, 10,925 events by 4000; now it ends at 663.093 with 1,952 events, the count the
investigation measured), `test_stock_slots.py::test_nearest_parking_does_not_park_again_a_vehicle_that_has_just_made_way`
(the loop in three arms of two blocks around a parking area of two places, vehicles longer than a block: before the
change 106 routes by 300, a vehicle sent back to park every 8.5 s; now four routes and the run returns) and
`test_stock_slots.py::test_move_ended_answers_the_purpose_of_a_move_that_ended_now_only`. The first two fail before the
change. The guide (`docs/guides/decisions.md`, rest slots) says that the same loop is open to any rest slot that parks
a vehicle at every `VEHICLE_IDLE`.

The safety script on the hundred worlds from 100000 (600 runs), before and after the change: deadlock failures 69 and
74, `battery_depleted` 18 and 18, no run raised, none without return, no violation; under `ReservationController`
traffic waits 10,797 and 10,567, resolved deadlocks 3,168 and 3,059, stuck waits 499 and 470, runs reaching their end
222 and 217. The investigation measured 993 and 991 runs with an unresolved deadlock over the thousand worlds of this
range, with about 50 runs changing outcome in each direction; 5 more in these 300 runs is within that.

#### D2: a charge's travel may give up, keeping its place

The change, in `MissionExecutor`: `may_give_up` accepts a charge's travel (unloaded; never with a pallet on board) and
keeps its delay as for a mission. A travel that gives up leaves the charge's place reserved and counts the give-up on the
charge (`give_ups` answers that count for a charge's travel, so `max_give_ups` bounds it, as W63 bounds moves); the
vehicle stands out the delay in `CHARGING_WAIT` where it stopped (activity `queued`, `VEHICLE_IDLE`, so the round hands
it to its traffic controller), may be moved out of the way as a vehicle queued at a full station may, and its travel
starts again when the delay ends or at the end of a move made meanwhile (then the end of the delay starts nothing).
`Fleet.delayed` covers that delay too, and the view gains `View.delayed(agv)`.

One choice beyond the investigation's switch: the stock rest slots leave a vehicle in a retry delay where it is
(`_at_rest` is false under `view.delayed`). Without it `StayInPlace` moved such a vehicle off a service node as it moves
one queued at a full station (W62), and in `test_traffic_termination.py`'s lane world that move (20 m with 18 left)
failed the run `battery_depleted` where the vehicle would have reached its station: the vehicle goes on by itself when the
delay ends, and the move spends energy no charging rule budgets. A vehicle in a mission's retry delay was already left
alone (it has a queue). `Fleet.send` still accepts a rest or make-way move of such a vehicle, as of a queued one. The
investigation's switch moved such a vehicle (it treated it as queued); in world 100019 it is moved by a make-way request,
and the run is the one the investigation measured (end 834.9). This rule is a controller ruling awaiting Davide's
confirmation: no design item states it (§5.7 defines `charging_wait` as a wait for a place, and §5.4 does not list the
vehicle among its exceptions), and the design is not edited here. Removing the clause fails only the lane world, with
`battery_depleted` (the review measured it: one test of `test_traffic_termination`, `test_stock_slots`,
`test_random_worlds`, `test_missions` and `test_decision_round` fails, every pinned random world passes), and the test
added in the fix round below.

Classification before the edit. `tests/intralogistics/test_traffic_termination.py`: kept as is but
`test_a_charging_travel_after_the_mission_does_not_give_up`, which pins the refusal (restated).
`tests/intralogistics/test_missions.py`: kept as is but the last assertion of
`test_a_travel_with_a_pallet_on_board_may_not_give_up` (restated); one new test. `tests/intralogistics/test_random_worlds.py`:
kept as is but the W63 world test, whose world no longer shows W63 (replaced); one new test.
`tests/intralogistics/test_stock_slots.py`: kept as is; one new test (three cases). `tests/intralogistics/test_view.py`:
the set of the view's queries gains `delayed`. No other test changed; the whole suite passes. The number literals of the
five modules were diffed against `055f9374` after the edit: every literal that left an assertion is in a row below; the
old values of 100381 stay quoted in the docstring of its replacement.

| Test | Old | New | Cause |
|---|---|---|---|
| `test_traffic_termination.py::test_a_charging_travel_after_the_mission_does_not_give_up` | the hook refuses (`asked` is `[("A", "FAR", False)]`); routes `travel`, `charging`, `rest` | renamed `test_a_charging_travel_after_the_mission_gives_up_to_the_bound_keeping_its_place`: `A` gives up three times (`[("A", "FAR", True)] * 3`, then `False`: the give-ups count on the charge against `max_give_ups` 3), in `CHARGING_WAIT` on `D` at 17.208, 18.208 and 19.208, with one `charging.reserved` and one `charging.started`; routes `travel`, four `charging`, `rest`; `A` ends idle on `END` as before | D2 |
| `test_missions.py::test_a_travel_with_a_pallet_on_board_may_not_give_up` | the charge's travel, unloaded, may not give up: `(False, False)` | `(False, True)` | D2 (the loaded case is unchanged) |
| `test_random_worlds.py::test_the_rest_moves_of_100381_give_up_to_the_bound_and_the_run_reaches_its_end` | 100381 congestion: `agv-f` gives up at 969.106, 997.239, 1029.389, 1032.997; `bot-y` steps aside at 1065.834; the run reaches its end | renamed `test_the_moves_of_a_vehicle_give_up_to_the_bound_and_the_run_reaches_its_end`, on 100540 congestion: `agv-a` gives up at 210.404, 246.910, 613.320, 617.376 and 621.432 (its make-way moves at the first two and the fourth, its mission at the others); `bot-y` steps aside at 625.488, where `agv-a`'s make-way move, at the bound, is offered no give-up; the run reaches its end | D2: in 100381 `agv-b`'s charge travel gives up at 393.248, where `agv-d` stepped aside before, and the run takes another course; it reaches its end (1369.762) also with the give-ups of moves not counted, so it no longer shows W63. 100540 is the one world of 100000 to 100599 (congestion) that reaches its end with W63 and fails without it (`deadlock` at 637.7); in five others the count changes the run without that contrast. No world of that range runs out of battery or fails to return without W63 any more |
| `test_view.py::test_the_view_exposes_queries_only` | `QUERIES` without `delayed` | with `delayed` | the new query |

Not moved, though the investigation listed it: `test_random_worlds.py::test_a_victim_staged_in_the_round_before_an_unresolved_one_does_not_move[100059-...]`;
its world was replaced by 100014 in the commit of D1 (above), and 100014 is unchanged by D2.

New tests: `test_random_worlds.py::test_a_charge_travel_of_100019_gives_up_keeping_its_place_and_the_run_reaches_its_end`
(fails before the change with `deadlock` at 513.599; now `agv-f` gives up at 513.599, is made way to `c05`, is routed to
the station at 519.161 without a new reservation or request, charges from 525.254, and the run ends at 834.898, as the
investigation measured), `test_stock_slots.py::test_a_charge_travel_that_gives_up_keeps_its_place_and_goes_on_after_the_delay_or_a_move`
(three cases: the travel goes on when the delay ends; made way during the delay, it goes on at the end of that move
whether the delay ends after it or during it; one reservation, one charge; all three fail before the change) and
`test_missions.py::test_a_charge_travel_gives_up_keeping_its_place_and_an_unasked_give_up_raises` (without a coordinator;
a controller that ends a charge's travel with `GaveUp` without asking the hook raises).

Docs: `docs/guides/pallets-and-missions.md` (give-ups) and `docs/guides/intralogistics.md` (the policy's `give_ups`,
give-ups) said that a charge's travel never gives up; both now say what it does, as do the skill, `CLAUDE.md`, the
changelog and the docstrings of `MissionExecutor`, `TrafficWait` and `View`. The decisions guide lists `View.delayed`.

The safety script on the hundred worlds from 100000, after D1 and after D2: deadlock failures 74 and 73 (100019
congestion now reaches its end), `battery_depleted` 18 and 18, no run raised, none without return, no violation; under
`ReservationController` traffic waits 10,567 and 10,631, resolved deadlocks 3,059 and 3,098, stuck waits 470 and 479,
runs reaching their end 217 and 218.

Fix round of the review of fix 2 (`.superpowers/sdd/2026-12-02-warehouse-1c-migration/fix2-review.md`): I1 is the
corrected W61 row of D1 above (the only changed expectation). Minors: the docstrings of `TravelHost.give_ups`,
`WaitHooks.give_ups`, `StandardTrafficPolicy`, `_queued`, `Coordinator._cannot_make_way`, `Fleet.send`,
`Fleet._unavailable` and `MissionExecutor.move` name the charge's retry delay; the guide says that a `rest` move is
refused only in a mission's retry delay; the `RuntimeError` of a give-up without the hook is one helper
(`MissionExecutor._retry_of`). New test `test_stock_slots.py::test_the_rest_slot_leaves_a_vehicle_in_a_charge_retry_delay_on_a_service_node`
(`StayInPlace`, the vehicle on a buffer's node: no rest move during the delay of 10; without the clause it is sent to
rest at 5.5). Minors 5 and 6 (the token with a second give-up before the first timer; `move_ended` after a move cut
short, and `NearestParking` after a make-way move given up on its own node) have no test.

#### W65 leftovers: the station's `swap_pool` and the `mode` of the charging events

Davide agreed on 2026-12-04 to remove the two fields kept by the ruling on W65 (above, "After the review of plan 1"),
now that the fingerprints move anyway. Removed: the state field `swap_pool` of `charging_station` (always null; from
the schema and the snapshot) and the field `mode` of `charging.started` and `charging.ended` (always `recharge`). Nothing
read either: no Python module but the station and the two event classes, and no Studio module (the map, the Overview
panel and the trace reader read neither name).

Classification before the edit. `tests/intralogistics/test_entities.py`, `tests/intralogistics/test_resource_events.py`:
kept as is but the assertions on the two fields (restated). `tests/intralogistics/test_random_worlds.py`,
`tests/intralogistics/test_builders.py`, `tests/layout/test_builders.py`: kept as is but the pinned fingerprints and
digests. `tests/fixtures/traces/generate_map_frames.py`: the hand-built `sprites` state loses the field. No other test
changed; the whole suite passes. The number literals of these modules were diffed against `547d68df`: none changed.

The ten pinned random-world runs were compared with the same runs at `547d68df` (events without `deltas` and `mode`,
initial and final states without `swap_pool`, failure and end time): equal in every run. The safety script on the
hundred worlds from 100000 gave the same output as after D2.

| Test | Old | New | Cause |
|---|---|---|---|
| `test_entities.py::test_kinds_ids_and_initial_state`, `::test_facility_snapshots_follow_their_resources` | the station's state has `"swap_pool": None` | no `swap_pool` key | W65 leftover |
| `test_resource_events.py::test_recharge_slots_and_interruption` | `{e.mode for e in ...} == {"recharge"}` | `mode` is a payload field of neither `ChargingStarted` nor `ChargingEnded` | W65 leftover |
| `test_resource_events.py::test_charging_interruption_replays_resource_cleanup` | `replay.state["CS"]["swap_pool"] is None` | `swap_pool` not in the station's replayed state | W65 leftover |
| `test_resource_events.py` (module docstring) | the table of `charging_station` fields lists `swap_pool` | the row removed | W65 leftover |
| `test_random_worlds.py::FINGERPRINTS` (26, 88, 182, 236, 272) | `8829dee5…`, `df5d62d7…`, `c2e68ad2…` (182, set by D1 above), `2d4cd8d9…`, `539296f4…` | `c65e54da…`, `f8b43522…`, `573a3895…`, `96b865df…`, `2b4352e6…` | W65 leftover: every random world has a charging station; the same runs |
| `test_random_worlds.py::SAFETY` (100017 shortest, 100039 congestion, 100083 fastest, 100040 fastest, 100045 free fastest) | `24f77258…`, `71afe93e…`, `70c1be43…`, `bb66af98…`, `1de9650f…` | `e3d04954…`, `94b606ea…`, `cb06a199…`, `5d4a68a4…`, `facdfc22…` | W65 leftover; the same runs, outcomes and features |
| `test_builders.py::test_builder_digest` (`DIGEST`) | `73d3b31c…` | `63f5f00f…` | W65 leftover: the builder's system has a station |
| `layout/test_builders.py::test_prefixed_trajectories_and_kpis_reproduce_the_run_both_modes_agreed_on` | `26cc1eaf…` | `9d4246ed…`; the KPIs unchanged | W65 leftover |

Fixtures. Python: `tests/fixtures/traces/generated/` regenerated with `generate.py`; the four traces whose bytes
carried either field (`example_traffic`, `execution_full`, `layout_kpi`, `layout_traffic`) are replaced and the others
kept (their canonical content and every `.expected.json` are unchanged, and their bytes differ between machines).
Studio: `studio/fixtures/map/` regenerated with `generate_map_frames.py`; three frames change, by the field only
(`advanced-charging`, `simple-moving`, `sprites`). `pnpm test` in `studio/` passes (trace 354, playback 24, scene 264,
export 15, viewer 86). The render harness gave byte-identical PNGs for all 19 shots with the old and the new frames, so
no compared screenshot changes and the Linux baselines were not regenerated.

Docs: the changelog loses the lines that kept the fields "so that the digests made before W65 stay equal" and lists them
under "Removed"; `CLAUDE.md`, the class docstrings of `ChargingStation`, `ChargingStarted` and `ChargingEnded` and the
logging tutorial's table of events no longer name them.

#### The safety evidence under both policies (D3)

D3 of the investigation: the evidence ran the worlds that draw `WaitOnly` (one in four from seed 9930000 on) under
`WaitOnly` only. `benchmarks/layout_safety.py` now runs the `ReservationController` runs of such a world a second time
under `StandardTrafficPolicy` (three more runs per world, "forced") and reports them apart; `run_world` and
`build_world` of `tests/intralogistics/random_worlds.py` take an optional `policy` in place of the drawn one. No draw
of `world_spec` and no existing run changes: the counts, the four groups of measures and the feature table count the
six drawn runs of each world as before, and new lines give the forced runs and the reservation runs by policy. A forced
run that raised, did not return, shows a violation or fails with a kind that is a defect is listed, marked
`(StandardTrafficPolicy forced)`, and sets the exit status to 1. Chosen over a flag: the forced runs exist only in
ranges where a world draws `WaitOnly`, so the default output of the first two ranges gains only lines of zeros, and the
evidence of the third covers the standard policy in every world without an option to remember.

Classification before the edit: `tests/intralogistics/test_layout_safety.py` kept as is;
`test_clean_runs_exit_zero_and_are_counted` gains one assertion (the line of forced runs, 0 for worlds 5 and 6); two
new tests, `test_the_worlds_that_draw_wait_only_are_also_run_under_the_standard_policy_and_counted_apart` (worlds 5 and
6 made to draw `WaitOnly`: their forced runs give exactly the standard measures the first test pins, and the drawn
lines count the `WaitOnly` runs) and `test_a_forced_run_that_raises_is_named_and_exits_one`. No expectation of an
existing test changed; the whole suite passes (99.34 %; `tests/execution/test_replay.py::test_digest_mismatch_is_unverified_not_hidden`
failed under parallel load and passed alone, the known case). Evidence: "After D1 and D2" under "Evidence", Task 20.

## Evidence

### Task 5

- The new tests, `tests/intralogistics/test_run_failures.py`, run against the source of the base 5fcb0fac (`git
  archive`, on `PYTHONPATH`): 7 of 8 fail (no `RunFailure` raised; the rounding case strands; the low battery ends the
  plan with a retry); the drain to exactly zero was already legal. All 8 pass on the task's source.
- `FullReplay` found one fault during the work: when an arc's drain succeeded and the idle power of its move then
  overdrew, the level had changed without an event. A move's two drains are now one change (`AGV._drain_move`): when
  either fails, neither is kept.
- The pinned random-world runs were probed as they are and with ample batteries (`random_worlds.ample`) before their
  tests were changed; the table above names, for each, the failure that now ends it. Of the worlds of
  `test_a_world_reproduces_the_run_both_modes_agreed_on`, 88, whose batteries never run low, keeps its fingerprint:
  travels with enough energy keep every time (W30).
- Fix round 1 (review of Task 5): a failed run stops at its failure (`Environment._report_failure` shadows `step` with
  one that raises the run's failure and processes nothing; `Environment.failure`), and cleanup code that runs while the
  failure propagates (the mission's `finally`, the travel's, a recharge's) leaves the model as it was. The tests of
  `test_run_failures.py` for a failed mission, an unrelated arrival at the failure instant and two batteries emptied at
  one instant fail on the source before the round (`run.failed` is not the last event, the arrival is processed, two
  `run.failed`). The random-world monitor now reports any event after `run.failed`; the gate shows none, and the
  failed runs of the gate have 510 events fewer than before the round (595359 instead of 595869).
- Fresh seeds: 9930000 to 9930399 searched for the counter worlds (9930019, 9930309), 9930400 to 9931399 for a one-fleet
  world that ends in an unresolved deadlock after resolved ones (9930406), 9931400 to 9931699 for the no-scan mutant
  (9931677), 9931700 to 9932299 and 9932300 to 9932899 for two monitor paths that no seed showed.

### Task 6

- RED: with the tests written and before the source changed, `uv run --all-extras pytest tests/intralogistics/test_traffic.py tests/intralogistics/test_traffic_termination.py tests/intralogistics/test_travel.py -q --no-cov -p no:cacheprovider` gave 21 failed, 92 passed (no `give_ups` hook, `give_up` takes no delay, `GiveUp` has no `retry_after`); `test_deadlock.py` failed to import (`StayIdle`, `WaitOnly`, `TrafficWait` missing).
- Equality with 0.18.0's `max_traffic_requeues=3`: the run 100040 of the safety check, run with the task's source and
  with the old rule patched back in (the policy offering `GiveUp` to every unloaded member at the bound on resolutions,
  the coordinator's hook refusing an order requeued three times), gives the same 587 events but the last: only
  `victims_tried` of `run.failed` differs. The other pinned random-world runs keep their fingerprints.

### Task 7

- RED: `tests/intralogistics/test_vehicle_states.py` written before the source changed failed at collection
  (`BUSY_STATES` missing from `simulatte.intralogistics.agv`).
- The random-world monitor found one fault during the work: with the state given back only when the travel process
  resumed, a vehicle whose claim had just been granted stood, for the rest of that instant, in `TRAFFIC_WAIT` without
  an open wait, which the dispositions read as idle; the controller then reported a wait behind it stuck (world
  4103675, fastest, at 597.810: "stuck report of a wait that reaches a blocker not at rest"). The controller now gives
  the vehicle its travel state back as it ends the wait (`AGV._leave_traffic_wait`, after `traffic.wait_ended`); the
  travel process does the same when the event arrives, for a controller that announces no wait.
- Equality with the base da2ff749 (`git archive` of the base, run with the same environment): for the 12 pinned
  random-world runs (the five of `FINGERPRINTS`, the five of `SAFETY`, and 100021 and 100029 of the staged victims),
  the three pinned runs of `tests/layout` and `tests/intralogistics/test_builders.py`, and the `example_traffic`
  trace, the events of the base with the old names mapped to the new ones equal the events of the task with every
  `agv.state_changed` into or out of `TRAFFIC_WAIT` and every `CHARGING_WAIT` to `CHARGING` left out (and
  `CHARGING_WAIT` read as the old `CHARGING`), field for field, times included; the failures are the same, kind and
  instant. The random worlds dropped between 3 and 66 events each.
- `fleet_utilization_ts`: the simple systems 1 to 3 and the `advanced` example, with the points of the new state
  changes left out, give their recorded series exactly (2, 2, 2 and 3 points left out; none in `intermediate`).
- Idle power keeps the 0.18.0 rule: it does not drain while the vehicle waits for its slot (`CHARGING_WAIT`) or
  charges (`test_idle_power.py::test_time_spent_charging_does_not_drain_not_even_while_queued_for_a_slot` unchanged).

### Task 20

Measured first on the tree of `b62c51e8` (its `src/`, `tests/` but `tests/test_docs_run_blocks.py`, `benchmarks/` and
`examples/` equal those of `cb197d94`; the commits after it are documentation), then, after the fixes of findings 2 to
4 below (`514f1a02`, `7a6afda8`, `40a7bcce`, all in `tests/intralogistics/random_worlds.py` and its tests; `src/` is
unchanged), on `40a7bcce`. Bigboss (Apple M4 Pro, 12 cores, CPython 3.14.3), 10 worker processes. Finding 1 (100381
congestion) was ruled by Davide (W63) and built in `0418a6a4`; the three ranges were run again on that tree and all
exit 0 ("After W63" below). The tables that follow, up to it, are those of `40a7bcce`.

#### Traffic evidence (`benchmarks/layout_safety.py`, six runs per world), on `40a7bcce`

| | `--first 100000` | `--first 2000000` | `--first 9930000` |
|---|---|---|---|
| exit status | 1 (finding 1 only) | 0 | 0 |
| wall-clock | 388 s | 399 s | 318 s |
| worlds, runs | 1,000, 6,000 | 1,000, 6,000 | 1,000, 6,000 |
| events | 7,684,812 | 7,678,631 | 6,576,608 |
| raised, not returned within 120 s, queue not empty | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| runs with monitor violations | 0 | 0 | 0 |
| failed `deadlock` (runs, worlds) | 994, 449 | 971, 445 | 1,399, 559 |
| failed `battery_depleted` | 19: the 18 runs of 100017, 100041, 100087 (undersized) and **100381 `reservation` congestion** (finding 1) | 0 | 0 |
| failed `stalled`, `invalid_decision` | 0, 0 | 0, 0 | 0, 0 |
| runs that failed with a kind that is a defect of these worlds | 1 (100381 congestion) | 0 | 0 |
| worlds mapped for the whole run (finding 2) | 109 | 95 | 101 |

Measures (reached the end, arcs, traffic waits, resolved deadlocks, stuck waits, missions concluded, simulated time):

| Group | `--first 100000` | `--first 2000000` | `--first 9930000` |
|---|---|---|---|
| all runs (6,000) | 4,987; 1,344,349; 109,063; 32,960; 4,952; 100,084; 4,070,154 | 5,029; 1,358,755; 111,176; 32,867; 5,048; 98,769; 4,142,779 | 4,601; 1,163,215; 84,613; 24,334; 5,268; 90,950; 3,767,089 |
| `ReservationController` runs (3,000) | 1,996; 673,827; 109,063; 32,960; 4,952; 39,494; 2,012,119 | 2,029; 689,532; 111,176; 32,867; 5,048; 39,789; 2,068,054 | 1,601; 512,795; 84,613; 24,334; 5,268; 31,281; 1,687,677 |
| runs of the undersized worlds | 18: 0; 2,486; 216; 48; 0; 178; 7,719 (all 18 `battery_depleted`) | none in the range | none in the range |
| `ReservationController` runs of the other worlds | 2,991: 1,996; 672,601; 108,847; 32,912; 4,952; 39,420; 2,007,682 | as all reservation runs | as all reservation runs |
| reservation runs under `StandardTrafficPolicy` | 3,000 (all) | 3,000 (all) | 2,199 (733 worlds): 1,500; 479,803; 80,893; 24,334; 3,757; 28,939; 1,496,638 |
| reservation runs under `WaitOnly` | none (drawn from 9930000 on) | none | 801 (267 worlds): 101; 32,992; 3,720; 0; 1,511; 2,342; 191,039 |

Features (worlds that contain it, worlds where a run exercised it, runs that exercised it):

| Feature | `--first 100000` | `--first 2000000` | `--first 9930000` |
|---|---|---|---|
| an AGV moves | 1000, 995, 5960 | 1000, 992, 5952 | 1000, 995, 5967 |
| the second fleet moves | 294, 282, 1631 | 277, 268, 1560 | 309, 294, 1666 |
| a recorded length traversed | 556, 514, 2586 | 553, 506, 2555 | 551, 506, 2508 |
| a block piece traversed | 416, 415, 2481 | 427, 424, 2529 | 394, 388, 2293 |
| a one-way arc traversed | 353, 293, 1340 | 322, 271, 1273 | 349, 276, 1280 |
| a passing segment traversed | 620, 586, 3193 | 605, 573, 3021 | 609, 554, 2901 |
| a passing segment held by two | 620, 76, 151 | 605, 61, 116 | 609, 57, 117 |
| a node of capacity 2 held by two | 737, 528, 1382 | 764, 531, 1387 | 760, 435, 1098 |
| a zone reserved | 679, 611, 1794 | 669, 596, 1747 | 681, 589, 1700 |
| a zone waited for | 679, 527, 1465 | 669, 519, 1416 | 681, 512, 1345 |
| a zone held by two | 679, 195, 515 | 669, 144, 359 | 681, 143, 353 |
| a hold-back zone reserved | 427, 375, 1094 | 423, 367, 1065 | 419, 343, 977 |
| a corridor reserved | 892, 801, 2397 | 905, 835, 2500 | 912, 821, 2446 |
| parking entered | 751, 707, 3440 | 770, 723, 3519 | 743, 671, 3134 |
| a request cancelled or a mission revoked | 349, 118, 473 | 324, 111, 452 | 361, 109, 490 |
| charging | 530, 231, 868 | 504, 203, 771 | 509, 190, 735 |
| a traffic wait | 0, 974, 2913 | 0, 964, 2878 | 0, 965, 2889 |
| a stuck wait | 0, 609, 1360 | 0, 579, 1315 | 0, 654, 1591 |
| a deadlock | 0, 918, 2598 | 0, 908, 2574 | 0, 912, 2599 |
| a make-way move | 0, 849, 2375 | 0, 828, 2304 | 0, 615, 1712 |

**Before the fixes** (on `b62c51e8`): 100000 range exit 1, 7,700,334 events, 986 `deadlock`, 19 `battery_depleted`
(the undersized 18 and 100381 congestion), no violation; 2000000 range exit 1, 7,681,144 events, 978 `deadlock`, 6
`battery_depleted` (2000877, all six runs), 3 runs with violations (2000040 shortest, 2000422 fastest, 2000575
fastest); 9930000 range exit 0, 6,581,754 events, 1,401 `deadlock`. The 2000000 range ran while the project
environment was briefly replaced (a `uv run --python pypy-3.12` without a separate environment, stopped at once) and
was run again on the restored environment: the same output but the wall-clock time. The PyPy lane below ran with
`UV_PROJECT_ENVIRONMENT` set apart.

Seeds of the `deadlock` failures on `40a7bcce` (offset from the range's first seed; the letters are the routers whose
reservation run failed: `s` shortest, `f` fastest, `c` congestion; no free-flow run fails `deadlock`):

<details><summary>994 + 971 + 1,399 runs</summary>

```
100000: 449 worlds, 994 runs
1c 3s 6sfc 7sf 10sf 13sfc 14sfc 19c 20sf 21c 23sfc 24fc 28s 29sc 31sfc 33sfc 35s 36sfc 39sfc 40sfc 44sf 45sfc 50sfc 59s 64sc 66sfc 69sfc 73sf 76sf 80f 92sfc 101c 102sfc 106sf 108sc 115f 117c 118sf 119sfc 120fc 121sfc 126s 127f 129sfc 131sf 133c 134sfc 135sc 136sfc 138sf 141sfc 142sfc 144f 148sfc 149sfc 154sfc 156sf 157s 159sf 169sc 172sfc 174sf 179sf 182f 185sfc 187sfc 189s 190sfc 191f 193sfc 194sfc 197sfc 198sfc 200sf 202sfc 204fc 210sfc 211sfc 212c 214c 215f 218sf 219sfc 221sc 222sfc 224sfc 227fc 230sfc 232fc 233sfc 234f 235sfc 238s 239c 241sfc 242f 246s 247sfc 248c 249s 250sfc 258sfc 259s 264sfc 268sfc 270sf 271f 274sfc 276sf 280f 281c 282sfc 285f 286c 289sfc 291f 292sf 293sfc 298sfc 299s 300f 301sfc 306sfc 308sf 311f 314sfc 321sfc 326fc 327sfc 328sfc 329s 330sfc 331sfc 332s 338sfc 341s 342sfc 344sfc 346sfc 348s 352f 354sfc 355sf 357sc 358s 362sfc 363f 365f 369f 370s 371sfc 372sc 374sf 377sfc 384sfc 385fc 386s 387sf 390sf 393sfc 394fc 402sfc 403c 404sfc 405sfc 406sf 407c 408sfc 413sf 414sfc 415sfc 418sfc 423sc 428sfc 429sf 432sf 433sfc 437sfc 439sfc 440f 441sfc 443sfc 444f 450f 451sfc 452sf 453fc 454s 456sfc 457sfc 458sfc 460sfc 461sfc 462sf 466sfc 469sf 470sf 471fc 476sfc 477fc 478s 479sf 480sfc 482c 486sfc 496sf 499s 502sfc 503sf 510sfc 513f 516sfc 518sfc 519sfc 521sfc 522sfc 523sfc 524f 525sfc 526f 527f 528s 531fc 533sfc 536sfc 537sfc 540sfc 541sf 542sfc 543f 545sfc 546s 549sfc 554s 555sf 556sf 557sfc 560sfc 561sfc 565sfc 566sf 571sf 572c 573sfc 574sfc 575sfc 576s 578sfc 580fc 583sfc 586sfc 588sfc 589c 591sf 592sc 593f 594sfc 596sfc 599sfc 601sfc 604f 605sf 606sf 607f 608f 610sfc 618fc 620sfc 621sfc 624fc 625sf 627sfc 631s 632sfc 635c 636sfc 638sfc 643sfc 645f 646sfc 648f 650sfc 652sf 653f 656s 658s 660sf 664sfc 665fc 667sc 670f 673sfc 675sf 681sfc 682sc 684sfc 686sfc 688sfc 689c 692sc 693f 695f 696sfc 697sf 698sf 700sfc 703sf 704f 705sfc 707sfc 709sfc 710sc 713s 714sc 716sf 718sfc 719sf 722sf 723f 724f 725sfc 727sfc 728sfc 729sfc 732fc 733sfc 734sfc 736f 737sfc 739sfc 741sfc 742sfc 744c 746sf 750sfc 751c 753f 755sc 756sfc 760sc 763sfc 764sfc 765sf 769sf 770sfc 777sfc 778sf 781sfc 782sf 784sfc 785fc 788sf 789fc 791fc 794c 801sfc 802f 803sc 804sfc 806fc 809sf 810sfc 812sf 813sfc 814sfc 816sfc 817sfc 818sf 819sf 821f 823sf 829sfc 831c 832f 834sfc 835sfc 836sc 838sfc 840sfc 844sfc 848sf 850sfc 851c 853sfc 854sfc 856fc 861sfc 862sfc 863s 866sf 868sf 869sf 875s 876sc 877sfc 879sfc 880sf 881sfc 882sf 884sc 885sfc 886f 887sfc 888sfc 889s 890f 891sfc 892f 894s 898sfc 899sfc 902c 905s 908sf 913f 916s 917sfc 920s 922sfc 925sfc 926sf 927s 928sf 930sfc 933sfc 935sfc 944sfc 947sf 948sfc 950sfc 951f 952sfc 953f 954sfc 955s 956sfc 957f 960sfc 961sfc 962sf 964sfc 965sf 979sfc 980sfc 982sfc 983sfc 986sfc 988fc 994sc

2000000: 445 worlds, 971 runs
0sfc 1sf 2sfc 4sf 5sfc 6c 8sfc 9f 12sfc 13fc 14f 16sc 17sf 21sfc 22sf 24sf 28sfc 32sfc 35f 38sfc 40s 41sf 44f 47f 50sf 51sc 52sf 53sfc 56sfc 57sf 59sfc 60sfc 61sf 63sfc 64sf 70sfc 71sfc 75sf 77sfc 81sf 82sf 83sf 84sfc 86sfc 87sfc 90fc 91sfc 92c 94f 95f 96sf 102sfc 103sfc 105sfc 106sfc 109sf 110sfc 112c 113sfc 117f 118fc 120sfc 121s 122sfc 123sfc 125f 126sf 127sfc 129sfc 131sfc 136sfc 137sc 142sf 143sfc 149sfc 152sf 153c 154sfc 155sf 158f 159sfc 163f 164sfc 165sfc 166s 167sfc 168f 170sfc 171s 173s 174c 176sc 179sfc 180sfc 184sf 192sfc 204s 205sfc 208f 210sfc 211sfc 212sfc 213sf 214s 217fc 218c 219sf 224sc 226f 228sfc 229s 230sfc 232sfc 233sfc 238sfc 240sfc 243sf 244sfc 247sfc 250sfc 252s 254sfc 256c 258sfc 259f 260f 264f 274sfc 278sfc 280sfc 286f 288sfc 289s 292sfc 295c 296sf 298sf 299sfc 301sfc 306sf 308sfc 313sf 317sfc 318sfc 319sf 320sfc 321s 324sfc 326s 328fc 330sfc 332sfc 335f 337sfc 338sf 340sfc 344sfc 347f 350c 352sc 353sfc 355f 357sfc 364fc 365f 366c 367sfc 369c 375fc 376f 379sfc 380s 381sfc 383f 386sc 389f 390sfc 395fc 397sf 400sfc 402c 403c 404sfc 406c 409sfc 413sfc 415sfc 417sfc 420s 423c 427s 428sfc 430f 431sfc 434sfc 435sfc 436s 437fc 438sfc 439sf 445s 447sfc 448sc 452sfc 453sf 457sfc 458f 460c 465f 466f 469sfc 471sfc 473sf 476sfc 477sf 478sf 480sfc 481sfc 484sf 487sfc 492sc 495f 496f 501sfc 502sf 506sfc 507sfc 510sfc 511sfc 512sfc 514c 515f 516sfc 518sf 528f 534sfc 537c 538sfc 542sfc 545sfc 546c 549f 550c 551sfc 553c 557sfc 559f 560s 565sfc 566sf 573c 574sfc 577sfc 578f 581sf 582f 583f 590s 592sfc 593sfc 596f 597sf 603sfc 604sc 606sfc 607s 608f 609sfc 611f 612s 616sfc 623sfc 624sc 625s 627sfc 629sfc 630sfc 631s 633f 637sf 638sfc 639sc 642f 643sfc 645sfc 649f 654fc 658sfc 660sfc 661f 664sfc 665f 666sfc 667sfc 668sc 671sfc 672sfc 673s 674sfc 675sfc 676sf 681sf 682sfc 684c 685f 686sfc 688sfc 692sfc 693sfc 694sfc 700sfc 701sfc 702sfc 704sfc 707sfc 708sfc 712sf 713sfc 715f 718sfc 723sf 726sfc 727sfc 729sfc 731sfc 732s 734fc 740fc 741sfc 743fc 746sc 748c 750sfc 752sfc 753sf 754s 755sfc 757sfc 759sfc 763sfc 767sfc 769sfc 771fc 772f 775s 776sfc 777sfc 778sf 780c 781sfc 791f 792f 793f 794sfc 795f 796sc 797f 798c 808s 812sfc 813sfc 816sfc 818sfc 819sfc 821sfc 822sfc 824sfc 826s 829sfc 830sfc 832sfc 833f 835sfc 838sf 839sf 842sfc 847sfc 848c 849f 856f 858fc 862sf 863s 867s 868sf 873f 875sc 879f 880c 882s 884s 886sf 891sfc 892fc 893s 899sfc 901sf 906fc 908sfc 910sfc 913sfc 915sf 916c 917sfc 918sf 919sfc 920sfc 923sf 924sfc 925fc 933sfc 935f 936sfc 939sf 942sf 943c 944sfc 945s 948sfc 951sfc 952sfc 953sfc 955sfc 956sf 957sfc 959sf 964sfc 965sfc 966sfc 967f 968sf 971sfc 973f 974s 976sfc 980s 983sf 984f 986s 988sf 989sfc 993sfc 994sfc 998f 999sfc

9930000: 559 worlds, 1399 runs
1sfc 2sfc 4sfc 5sfc 6sfc 8sf 9sfc 10f 12sfc 13sfc 15sf 16sf 19f 20sfc 22s 25sfc 27sf 32sfc 35sf 37sfc 39sfc 42sfc 43sfc 44sfc 46sfc 49sfc 50sfc 51f 55sfc 56sfc 57sfc 60sfc 61sfc 62sfc 63sfc 65sfc 70sfc 71sfc 72sfc 75sc 76sfc 77sf 78sfc 79sf 81sf 82sf 84sfc 85sfc 86sfc 89sfc 91sfc 92sfc 95sfc 98sf 100sfc 101f 102sfc 103f 106sf 108sfc 109f 112sfc 115sf 117sfc 119sfc 120sfc 122sfc 123sc 124s 125sfc 127sfc 129sfc 132sfc 133sfc 134sc 136sfc 137sc 139sfc 140sfc 144sfc 145sfc 146sfc 147sfc 148sfc 149s 152sfc 153sf 154f 155sfc 156c 157sfc 159sfc 162sf 164sfc 167sfc 169sfc 173sfc 177sf 178sfc 180sfc 182sfc 184sfc 186sfc 187sfc 188sfc 189sfc 194sfc 195sfc 196sfc 197sfc 198c 199s 201f 202sfc 203sfc 204sfc 205c 206sfc 207f 208sfc 212sfc 221sfc 223sf 225s 226sfc 227fc 229sfc 231sfc 233sfc 236sfc 237sf 239sfc 242sfc 245c 246sfc 248sfc 249sf 250sfc 253sf 254s 255f 257s 259sfc 260sfc 267sfc 268sfc 270sfc 271f 275c 276sfc 278sfc 279sfc 280f 284sfc 285f 288sfc 291sfc 295f 297sfc 298fc 301sfc 302f 303sf 304s 306sfc 307sfc 309sc 310sfc 311sfc 312sfc 315sf 317sfc 318sfc 324sfc 326c 327sf 328sf 329f 330sf 332sfc 333sfc 335sfc 337sf 339sfc 341sfc 343sfc 344sfc 345sfc 346sfc 347fc 349s 350sfc 352sfc 353sc 354sfc 355sfc 356sf 357sfc 358sf 360sf 362sf 365sfc 367sfc 368sf 369sfc 371f 372sfc 375sfc 376sfc 377sfc 381sf 384sfc 386sfc 390sc 391sfc 392sfc 395sf 396sfc 398fc 401sfc 402sfc 405sfc 406sfc 407sfc 408sfc 409sfc 410sfc 411sfc 412sfc 413sf 414sfc 415sfc 418sfc 419sfc 420f 421sf 422sfc 423sfc 424sfc 425c 427sfc 429sfc 431f 433sfc 434sfc 436sfc 437sfc 442sfc 444sf 446sfc 447sfc 448sfc 450sf 451sfc 452sfc 453sfc 454sfc 455sfc 459sfc 460sfc 461sf 462sfc 463c 464s 465sfc 466sf 467c 470f 472fc 473sfc 476f 477sfc 478sfc 480sfc 481fc 483sfc 486sfc 487sf 491sfc 493sfc 495f 498f 499sf 500sfc 501s 502sfc 506sfc 507sfc 508sfc 509sfc 511sc 512f 515sf 516sfc 517sfc 518sfc 526sf 528sfc 529fc 530sfc 531s 532sfc 535sf 537c 539sfc 540f 541sf 542sfc 543sfc 545sfc 546sfc 548sfc 553sfc 554sfc 555sfc 556f 557f 559sfc 560sfc 563sfc 564sfc 568sf 572sfc 573sfc 578sfc 581sfc 584s 586s 587fc 588f 591sfc 592f 594f 597sfc 598fc 600fc 601sfc 607sf 608f 609sfc 612s 614sfc 615sfc 618sfc 619sfc 621sfc 623sfc 625sfc 626sfc 627sfc 628c 629sfc 632sfc 633sfc 635sfc 639sfc 641sfc 642sfc 643f 646sf 647sfc 648sfc 649sfc 650sf 652sfc 653f 654s 655sf 657sfc 658sfc 660sf 661s 662sfc 665sfc 666sfc 667sfc 668sfc 671sfc 672sfc 673fc 674sfc 676sf 677sf 682sfc 683sfc 685sf 686sfc 688sfc 690s 691sfc 692sfc 693c 694sf 695sfc 701sfc 706sfc 709sfc 711sf 714sfc 716sc 717f 718fc 721sfc 722sfc 723sfc 725sfc 726sfc 727sf 728sfc 730sfc 734sfc 735sfc 738sc 742sfc 744sfc 746sfc 747sfc 748sf 749c 750sfc 752sfc 753sfc 754sfc 755sfc 757sfc 758sfc 759sf 760sfc 763sfc 764sfc 766c 767sfc 770sf 771sfc 772sfc 774s 775sfc 779sfc 781sfc 782sfc 783sfc 784sfc 786sfc 788sfc 789sfc 791sfc 792sf 793sfc 794c 795sf 796sc 797c 802sfc 803sfc 807s 809s 810sf 811sf 812sc 816sfc 818f 820sfc 823sfc 825sfc 829sfc 830sfc 831sfc 834sfc 836sf 838sfc 840sfc 841sfc 844sfc 845sfc 846sf 847sf 850sfc 854sfc 855sfc 856sfc 857sfc 858sfc 859sfc 866sfc 868sfc 872sf 873sfc 874sfc 875sfc 876f 877sc 879sfc 880sfc 881sfc 884sfc 885sfc 886c 888s 889sfc 890s 892sfc 897sfc 898sfc 900sf 901sfc 902sfc 905sfc 906s 907sfc 909f 910sfc 912sfc 914sfc 918sf 919sfc 920sfc 922sfc 924sfc 925f 926f 927sfc 928s 930sfc 932sfc 935c 936sfc 938sfc 939sfc 945sfc 946sfc 949sfc 950sfc 951sfc 955sfc 956sf 959sf 961f 962sc 963sf 964sf 966sfc 967sfc 968sfc 969c 971sfc 974sfc 978f 979sfc 980sfc 981s 982sfc 987c 991f 992sfc 993sc 996sfc 997sfc 998sfc 999f
```

</details>

**Comparison with the layout-only acceptance** (`2026-11-23-layout-only-models-acceptance.md`, gate 10 at its final
head `229ea61`, the 0.18.0 layer, no exemption): seeds 100000 to 100999, 6,000 runs and 6,570,200 events; seeds 2000000
to 2000999, 6,000 runs and 6,720,030 events; no run raised, timed out or showed a violation, and no failure kind existed
then. Here 7,684,812 and 7,678,631 events (+17 % and +14 %: runs that are no longer cut short, buffers and requests),
the same zero counts of raises, timeouts and violations, and the failures above. The range 9930000 was not part of that
acceptance. The feature counts that acceptance lists (runs of 6,000, 100000 range / 2000000 range):

| Feature | layout-only, `229ea61` | Task 20, `40a7bcce` |
|---|---|---|
| an AGV moves | 5,991 / 5,988 | 5,960 / 5,952 |
| a deadlock | 2,269 / 2,362 | 2,598 / 2,574 |
| charging | 1,794 / 1,745 | 868 / 771 |
| stranding | 1,835 / 1,734 | – (removed, W17) |
| parking entered | 3,658 / 3,778 | 3,440 / 3,519 |
| a zone held by two | 507 / 340 | 515 / 359 |
| a passing segment held by two | 120 / 103 | 151 / 116 |

**Charging falls to under half** of 0.18.0's (1,794 / 1,745 runs to 868 / 771). Three causes: 0.18.0 diverted a vehicle
to charge in the middle of a travel (W17 removes the diversion); the worlds draw low batteries of 1 to 5 grid spans,
which Task 13 maps to a capacity under which no vehicle depletes, so a vehicle reaches the threshold less often; and
Task 20's whole-run rule gives about a fifth of the low-battery worlds (109 of 527, 95 of 504 and 101 of 509 per range,
the undersized worlds left out) a capacity under which they never charge, since its horizon is loose (between 22 and
about 700 times the actual end of the run in the 12 worlds of 100000 to 100099 and in 2000877, by the review's probe).
Before the whole-run rule
(on `b62c51e8`) the runs that charged were 988, 911 and 813 (features of the first runs, not kept in this record
otherwise). Queueing at a full station (W62) is still exercised: runs with an entry into `CHARGING_WAIT` (a
vehicle waiting for a place) on `40a7bcce`, counted by a script over `run_world` (not in the repository): 345 runs in
114 worlds (931 entries) in the 100000 range, 289 in 99 (655) in the 2000000 range, 287 in 81 (610) in the 9930000
range, 37 in 9 (85) in seeds 100000 to 100099; the same count gives the runs that charge as the feature table does
(868, 771, 735; 2,041, 1,783 and 1,667 charges).

**Seeds 100000 to 100099.** The whole-run rule maps 12 of these worlds differently (100002, 100003, 100015, 100018,
100037, 100046, 100051, 100052, 100055, 100071, 100089, 100097), so the gate of Task 13 moves.
`uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000` on `40a7bcce`, exit 0, 45 s:

```
worlds 100 (seeds 100000..100099), runs 600, events 807615
runs that raised 0, runs that did not return within the limit 0, runs that ended with the queue not empty 0, runs with monitor violations 0
runs that failed 86: invalid_decision 0, deadlock 68, battery_depleted 18, stalled 0
runs that failed with a kind that is a defect of these worlds 0
  all runs 600: reached the end 514, arcs 147808, traffic waits 10963, resolved deadlocks 3339, stuck waits 514, missions concluded 10009, simulated time 411441; failed: invalid_decision 0, deadlock 68, battery_depleted 18, stalled 0
  ReservationController runs 300: reached the end 223, arcs 75889, traffic waits 10963, resolved deadlocks 3339, stuck waits 514, missions concluded 4160, simulated time 208743; failed: invalid_decision 0, deadlock 68, battery_depleted 9, stalled 0
  runs of the undersized worlds 18: reached the end 0, arcs 2486, traffic waits 216, resolved deadlocks 48, stuck waits 0, missions concluded 178, simulated time 7719; failed: invalid_decision 0, deadlock 0, battery_depleted 18, stalled 0
  ReservationController runs of the other worlds 291: reached the end 223, arcs 74663, traffic waits 10747, resolved deadlocks 3291, stuck waits 514, missions concluded 4086, simulated time 204307; failed: invalid_decision 0, deadlock 68, battery_depleted 0, stalled 0
```

(the lines of the measures header, the undersized worlds and the feature table left out.) Beside the stage 1 review's
base column:

| Measure, seeds 100000 to 100099 | base `07fbc29a` | Task 13 | Task 20 (`40a7bcce`) | floor |
|---|---|---|---|---|
| runs that reach their end (of 600) | 600 | 514 | 514 | |
| arcs travelled | 118,276 | 147,815 | 147,808 | |
| traffic waits (`ReservationController`) | 9,939 | 10,970 | 10,963 | >= 9,939: met |
| deadlocks resolved (`ReservationController`) | 3,263 | 3,331 | 3,339 | >= 3,263: met |
| stuck waits (`ReservationController`) | 610 | 516 | 514 | |
| orders delivered / missions concluded | 9,053 | 10,010 | 10,009 | |
| simulated time | 421,298 | 413,248 | 411,441 | |
| runs that fail `battery_depleted` | 0 | 18 (undersized) | 18 (undersized) | 0 outside them: met |
| runs that fail `deadlock` | 0 | 68 | 68 | |

Without the 9 reservation runs of the undersized worlds: 10,747 waits and 3,291 resolved deadlocks over 291 runs. On
`b62c51e8` the hundred gave the Task 13 output exactly. After W63 the hundred give 10,797 waits and 3,168 resolved
deadlocks, below the second floor, and the floors are met at `N = 103` (11,071 and 3,263; "After W63" below); after D1
and D2 at `N = 105` (11,189 and 3,269; "After D1 and D2" below). Per world over the whole ranges, under
`ReservationController`: 109.1, 111.2 and 84.6 waits; 33.0, 32.9 and 24.3 resolved deadlocks (the base hundred: 99.4
and 32.6).

**Share of `ReservationController` runs that end in `deadlock`** (on `40a7bcce`), beside stage 1's 64 of 300 (seeds
100000 to 100099, all under `StandardTrafficPolicy()`):

| Run set | `StandardTrafficPolicy` | `WaitOnly` |
|---|---|---|
| 100000 to 100099 | 68 of 300 (22.7 %) | none drawn |
| 100000 to 100999 | 994 of 3,000 (33.1 %; 994 of the 2,991 outside the undersized worlds) | none drawn |
| 2000000 to 2000999 | 971 of 3,000 (32.4 %) | none drawn |
| 9930000 to 9930999 | 699 of 2,199 (31.8 %) | 700 of 801 (87.4 %) |

**Paired with 0.18.0** (review I5, which found the share above set beside no 0.18.0 figure but stage 1's hundred; D3
of `specs/research/2026-12-02-warehouse-deadlock-share.md`). The head's per-run rows ran on `c28c8a2c`, which has the
behaviour of `806d1c85` (it changes `src/` by docstrings and one extracted helper, `MissionExecutor._retry_of`, with
the same checks); the columns headed `806d1c85` below are those rows. Both have the `src/` of `8fbbe2bc` in behaviour
(after D1, D2 and the W65 leftovers: "After the investigation of the deadlock share" under "Changed expectations"; the
evidence after them is "After D1 and D2" below). They are set against per-run rows of 0.18.0 (`07fbc29a`) made by
the investigation's method: the same 1,000 worlds per range, the `ReservationController` runs paired by world and
router. A run counts when it emits `traffic.deadlock` with action `unresolved`: on 0.18.0 the run goes on, on the head
it ends there with `RunFailure(deadlock)` (in every head run the two coincide). The head's rows run the worlds that
draw `WaitOnly` under `StandardTrafficPolicy` too, as `benchmarks/layout_safety.py` now does, so the standard policy
covers all 3,000 runs of each range and `WaitOnly` its drawn quarter of the third. 0.18.0 has one traffic policy, so
the `WaitOnly` rows compare two policies: under `WaitOnly` every deadlock is unresolved by design. No run raised, failed
to return or showed a monitor violation on either side; under free flow neither side has an unresolved deadlock (the
controller reports none). The rows were made by scripts outside the repository (`/tmp/simwh-018-driver/runs.py` on a
`git archive` copy of `07fbc29a` in its own environment, and a copy of it run with this worktree's environment, on
bigboss; not kept).

| Range, policy on the head | Router | Runs | 0.18.0 | Head | Both | Only 0.18.0 | Only head | Neither |
|---|---|---|---|---|---|---|---|---|
| 100000, standard | all | 3,000 | 748 (24.9 %) | 989 (33.0 %) | 536 | 212 | 453 | 1,799 |
| | shortest | 1,000 | 269 | 351 | 197 | 72 | 154 | 577 |
| | fastest | 1,000 | 270 | 360 | 197 | 73 | 163 | 567 |
| | congestion | 1,000 | 209 | 278 | 142 | 67 | 136 | 655 |
| 2000000, standard | all | 3,000 | 735 (24.5 %) | 972 (32.4 %) | 518 | 217 | 454 | 1,811 |
| | shortest | 1,000 | 272 | 331 | 188 | 84 | 143 | 585 |
| | fastest | 1,000 | 266 | 360 | 192 | 74 | 168 | 566 |
| | congestion | 1,000 | 197 | 281 | 138 | 59 | 143 | 660 |
| 9930000, standard, every world | all | 3,000 | 761 (25.4 %) | 993 (33.1 %) | 528 | 233 | 465 | 1,774 |
| | shortest | 1,000 | 283 | 350 | 190 | 93 | 160 | 557 |
| | fastest | 1,000 | 291 | 368 | 205 | 86 | 163 | 546 |
| | congestion | 1,000 | 187 | 275 | 133 | 54 | 142 | 671 |
| of which drawn standard | all | 2,199 | 530 (24.1 %) | 700 (31.8 %) | 368 | 162 | 332 | 1,337 |
| of which forced (the `WaitOnly` worlds) | all | 801 | 231 (28.8 %) | 293 (36.6 %) | 160 | 71 | 133 | 437 |
| | shortest | 267 | 83 | 105 | 55 | 28 | 50 | 134 |
| | fastest | 267 | 85 | 107 | 60 | 25 | 47 | 135 |
| | congestion | 267 | 63 | 81 | 45 | 18 | 36 | 168 |
| 9930000, `WaitOnly` | all | 801 | 231 (28.8 %) | 700 (87.4 %) | 212 | 19 | 488 | 82 |
| | shortest | 267 | 83 | 240 | 77 | 6 | 163 | 21 |
| | fastest | 267 | 85 | 239 | 79 | 6 | 160 | 22 |
| | congestion | 267 | 63 | 221 | 56 | 7 | 165 | 39 |
| **all three, standard, every world** | all | **9,000** | **2,244 (24.9 %)** | **2,954 (32.8 %)** | 1,582 | 662 | 1,372 | 5,384 |
| all three, standard as drawn (the report's set) | all | 8,199 | 2,013 (24.6 %) | 2,661 (32.5 %) | 1,422 | 591 | 1,239 | 4,947 |

Worlds with at least one such run under the standard policy: 354, 354 and 371 on 0.18.0; 443, 444 and 440 on the head
(the report: 449, 446 and, with the `WaitOnly` runs, 561; on `806d1c85` with the drawn policies, 556).

Beside the report's figures on `90242def` (its §1; that head had W63 and neither D1 nor D2, and its counts are those
of "After W63" below), the head's count, then the pairs as "then -> now":

| Run set | Runs | 0.18.0 | Head, `90242def` | Head, `806d1c85` | Both | Only 0.18.0 | Only head | Neither |
|---|---|---|---|---|---|---|---|---|
| 100000, standard | 3,000 | 748 | 993 (33.1 %) | 989 (33.0 %) | 530 -> 536 | 218 -> 212 | 463 -> 453 | 1,789 -> 1,799 |
| 2000000, standard | 3,000 | 735 | 975 (32.5 %) | 972 (32.4 %) | 523 -> 518 | 212 -> 217 | 452 -> 454 | 1,813 -> 1,811 |
| 9930000, drawn standard | 2,199 | 530 | 704 (32.0 %) | 700 (31.8 %) | 366 -> 368 | 164 -> 162 | 338 -> 332 | 1,331 -> 1,337 |
| 9930000, forced standard | 801 | 231 | 291 (36.3 %), one run that does not return (D1) | 293 (36.6 %), every run returns | not given -> 160 | not given -> 71 | not given -> 133 | not given -> 437 |
| 9930000, `WaitOnly` | 801 | 231 | 700 (87.4 %) | 700 (87.4 %) | 212 -> 212 | 19 -> 19 | 488 -> 488 | 82 -> 82 |
| all three, standard as drawn | 8,199 | 2,013 | 2,672 (32.6 %) | 2,661 (32.5 %) | 1,419 -> 1,422 | 594 -> 591 | 1,253 -> 1,239 | 4,933 -> 4,947 |

The shares, 0.18.0 against the head: under the standard policy in every world 24.9 % and 32.8 % (2,244 and 2,954 of
9,000); under `WaitOnly`, in the quarter of the third range that draws it, 28.8 % and 87.4 % (231 and 700 of 801).
The runs are not the same runs: 1,372 of the head's 2,954 are in runs where 0.18.0 had none, and 662 that had one on
0.18.0 have none now; every digest changed in this release, and one changed decision moves a run to another trajectory,
so a cause cannot be read off a pair (the report, §1).

The accounting of the report (§2.3), measured on `90242def` by in-memory switches over the 8,199 runs under the
standard policy as drawn, and not measured again here:

| | Runs with an unresolved deadlock, of 8,199 |
|---|---|
| 0.18.0 | 2,013 |
| 0.18.0 on the head's worlds (the four switches of the report's §2.1) | 2,740 (+727) |
| the head, `90242def` | 2,672 (-68 from the line above) |
| the head with the six rules of the report's §2.2 set as in 0.18.0 | 2,508 (-164 from the head) |
| the head, `806d1c85` (D1, D2) | 2,661 (-11 from `90242def`) |

In short: the rise is in the worlds, not in the layer. Given the worlds as the migration built them (Task 13's battery
mapping, under which no vehicle strands, +434 alone: 0.18.0's lower share was traffic thinned by stranded vehicles; one
bay per order, W12 and W23; the disturbances and the clearing of service nodes, within what any change moves), 0.18.0
has 2,740 runs with an unresolved deadlock, more than the head. Inside the layer, its rules that differ from 0.18.0 add
164, nearly all of them stage 2's ruling 23 (the rest decision at every `VEHICLE_IDLE`, 98) and W28 (a mission given up
restarts on its vehicle, 26 in 6,000); 232 runs the other way (the layer better than 0.18.0 on equal worlds) were not
attributed. D1 and D2 take 11 more off: against the runs of "After W63", 69 runs now fail with `deadlock` and 80 no
longer do, none of them under `WaitOnly`; the report measured about 50 runs per range changing outcome in each
direction for D1 alone, so the net is within what the change moves. Stage 2's ruling 23 is unchanged (W66 open): its
98 runs stay in the head's figures.

**Liveness claim of the new layer (stage 1 review, point 6).** In the 18,000 runs on `40a7bcce` every run returned:
14,617 at their end with every open wait reported (`Monitor.final`: no wait open without a stuck report or a standing
unresolved report, no review timer, no pending claim of a moving vehicle), 3,364 with `RunFailure(deadlock)` whose
deadlock the monitor found by its own reduction at the failure instant (`Monitor.at_failure`; no "deadlock of the
failure not found by the monitor"), 18 with `battery_depleted` in an undersized world, and one, 100381 `reservation`
congestion, with `battery_depleted` outside them. The claim does not hold for that one: it returns only because its
battery runs out, a livelock of deadlock resolutions (finding 1); with an ample battery nothing would end it. W63 ends
it, and after W63 the claim holds for every run ("After W63" below).

#### After W63 (Task 20c), on `0418a6a4`

W63 (design §4, Davide's ruling of 2026-12-03 on finding 1): the give-ups of a vehicle's rest and make-way moves count
against `StandardTrafficPolicy(max_give_ups=3)`, per vehicle, reset when a move of that vehicle arrives or a mission of
it concludes. `MissionExecutor` keeps the count on its record of the vehicle and answers it through the `give_ups` hook
of a move; a mission's travel still answers its mission's count (W28). Measured on `0418a6a4` (`src/`, `tests/` and
`benchmarks/` equal to the head's; the commit after it is documentation), the same machine and 10 worker processes.

| | `--first 100000` | `--first 2000000` | `--first 9930000` |
|---|---|---|---|
| exit status | 0 (was 1) | 0 | 0 |
| wall-clock | 416 s | 385 s | 320 s |
| worlds, runs | 1,000, 6,000 | 1,000, 6,000 | 1,000, 6,000 |
| events | 7,689,344 (was 7,684,812) | 7,679,078 (was 7,678,631) | 6,572,315 (was 6,576,608) |
| raised, not returned within 120 s, queue not empty | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| runs with monitor violations | 0 | 0 | 0 |
| failed `deadlock` (runs, worlds) | 993, 449 (was 994, 449) | 975, 446 (was 971, 445) | 1,404, 561 (was 1,399, 559) |
| failed `battery_depleted` | 18: 100017, 100041, 100087, all six runs each (undersized; was 19 with 100381 congestion) | 0 | 0 |
| failed `stalled`, `invalid_decision` | 0, 0 | 0, 0 | 0, 0 |
| runs that failed with a kind that is a defect of these worlds | 0 (was 1) | 0 | 0 |

Measures of the `ReservationController` runs (3,000 per range; reached the end, arcs, traffic waits, resolved
deadlocks, stuck waits, missions concluded, simulated time), before (`40a7bcce`) and after:

| Range | `40a7bcce` | `0418a6a4` |
|---|---|---|
| 100000 | 1,996; 673,827; 109,063; 32,960; 4,952; 39,494; 2,012,119 | 1,998; 674,598; 109,030; 32,776; 4,958; 39,568; 2,013,694 |
| 2000000 | 2,029; 689,532; 111,176; 32,867; 5,048; 39,789; 2,068,054 | 2,025; 689,758; 111,144; 32,768; 5,025; 39,777; 2,069,708 |
| 9930000 | 1,601; 512,795; 84,613; 24,334; 5,268; 31,281; 1,687,677 | 1,596; 512,243; 84,308; 24,136; 5,225; 31,260; 1,685,404 |

The free-flow runs and the runs under `WaitOnly` are unchanged (neither gives up a move); the undersized worlds give the
same measures. The feature counts change by at most 4 runs per feature (the largest: "a node of capacity 2 held by
two" 1,387 to 1,391 in the 2000000 range, "the second fleet moves" 1,631 to 1,628 in the 100000 range); "a deadlock",
"a make-way move", "an AGV moves" and "a traffic wait" are unchanged in all three ranges. Share of `ReservationController` runs that end in
`deadlock` under `StandardTrafficPolicy`: 993 of 3,000 (33.1 %), 975 of 3,000 (32.5 %), 704 of 2,199 (32.0 %); under
`WaitOnly` 700 of 801, unchanged.

**The runs W63 changes** (69: 26, 28 and 15 per range, every one a `ReservationController` run under
`StandardTrafficPolicy`; offset from the range's first seed, router letter, outcome before -> after). Where a run
changed, a vehicle's moves had given up `max_give_ups` times with no move arriving and no mission concluded since, and
the next deadlock offered its move no give-up: another member was moved, or the deadlock stood and the run failed. The
monitor confirmed every `deadlock` (no violation).

- 100000: 60c end -> `deadlock` 1059.306; 66s, 66f, 66c `deadlock` 290.446 -> 179.106; 185f 671.010 -> 609.477;
  205f end -> end; 221c 565.354 -> 468.496; 327f 464.509 -> 633.896; **381c `battery_depleted` 2729.129 -> end**; 519c
  473.170 -> 475.265; 522s, 522f, 522c 164.837 -> 202.447; 536c 373.372 -> 441.617; 540s, 540f `deadlock` 654.434 and
  540c 637.657 -> end; 561c 194.514 -> 558.119; 572f end -> `deadlock` 615.284; 577f end -> 836.926; 707c 393.506 ->
  306.443; 707s, 707f 257.808 -> 306.086; 727f 247.265 -> 415.201; 821f `deadlock` 248.261 -> end; 876s 416.190 ->
  353.403.
- 2000000: 29c end -> `deadlock` 259.547; 41s `deadlock` 332.634 -> end; 51f end -> 668.730; 51s 690.525 -> 526.289;
  60s, 60f 620.360 -> 1020.955; 117c end -> 1340.258; 175s end -> end; 258s, 258f, 258c 472.161 -> 438.828; 422f end ->
  end; 453f 383.241 -> 383.241; 453s 311.958 -> 309.972; 593s 665.032 -> 459.693; 608f `deadlock` 442.477 -> end; 726c
  329.023 -> 264.399; 726s, 726f 329.023 -> 405.257; 755s 459.268 -> 456.789; 792c end -> end; 794c 323.704 ->
  308.274; 856c end -> end; 856f 588.843 -> 242.921; 856s end -> 419.682; 899f 565.732 -> 561.859; 926f end ->
  513.543; 986f end -> 1542.160.
- 9930000: 108s 211.883 -> 129.036; 169s 674.823 -> 435.975; 254c end -> `deadlock` 720.156; 279c 1450.305 ->
  1328.240; 327f 499.477 -> 389.293; 472f 443.361 -> 378.073; 504s end -> end; 601c 367.253 -> 262.253; 707s end ->
  512.110; 760c 561.546 -> 549.101; 827s, 827f end -> 83.825; 909c end -> 434.421; 909s end -> end; 956c end -> end.

Two runs traced: in 100381 congestion `agv-f`'s moves give up at 969.106, 1029.389 and 1032.997 (997.239 is its
mission's), and at 1065.834 the deadlock is resolved by `bot-y` stepping aside; the run reaches its end with 124
resolved deadlocks (was 176 before the battery ran out). In 100066 (all three routers) `agv-f`'s rest moves, sent again
by the stock rest slot every 1.0, give up at 177.106, 177.106 and 178.106 after its make-way move of 174.172 arrived;
at 179.106 the deadlock stands (`agv-e` and `bot-x` step aside, then {`agv-a`, `agv-f`, `agv-g`} is unresolved), where
before `agv-f`'s rest moves gave up 16 more times and the run failed with `deadlock` at 290.446, with 61 more resolved
deadlocks.

**Seeds 100000 to 100099 and Task 13's floors.** `--worlds 100 --first 100000` on `0418a6a4`, exit 0, 45 s: 600 runs,
806,038 events (was 807,615), 69 `deadlock` (was 68), 18 `battery_depleted` (undersized); measures of all runs: 513
reached the end, 147,696 arcs, 10,797 traffic waits, 3,168 resolved deadlocks, 499 stuck waits, 10,011 missions
concluded, 411,558 simulated time (was 514; 147,808; 10,963; 3,339; 514; 10,009; 411,441). Four runs changed: 100060
congestion (end -> `deadlock` 1059.306, 45 -> 57 resolved deadlocks) and 100066 under the three routers (`deadlock`
290.446 -> 179.106, 78 -> 17 each). The resolved deadlocks fall below the floor of 3,263, so by the gate's rule `N`
grows from 100: the least `N` at which both totals reach the floors is **`N = 103`**, `--worlds 103 --first 100000`,
exit 0, 46 s: 618 runs, 832,398 events, 73 `deadlock`, 18 `battery_depleted` (undersized), no violation;
`ReservationController` runs 309: 227 reached the end, 78,260 arcs, **11,071 traffic waits (>= 9,939: met), 3,263
resolved deadlocks (>= 3,263: met)**, 503 stuck waits, 4,292 missions concluded, 212,984 simulated time. Per world
under `ReservationController` over the whole ranges: 109.0, 111.1 and 84.3 waits; 32.8, 32.8 and 24.1 resolved
deadlocks (the base hundred: 99.4 and 32.6). The 36 hole runs reach their end (500198 fastest replaced by 9933368
fastest, see "Task 20c" under "Changed expectations").

**Liveness claim after W63.** In the 18,000 runs on `0418a6a4` every run returned: 14,610 at their end with every open
wait reported, 3,372 with `RunFailure(deadlock)` that the monitor found by its own reduction at the failure instant, and
18 with `battery_depleted`, all in the undersized worlds. The claim holds for every run.

Seeds of the `deadlock` failures on `0418a6a4` (as above):

<details><summary>993 + 975 + 1,404 runs</summary>

```
100000: 449 worlds, 993 runs
1c 3s 6sfc 7sf 10sf 13sfc 14sfc 19c 20sf 21c 23sfc 24fc 28s 29sc 31sfc 33sfc 35s 36sfc 39sfc 40sfc 44sf 45sfc 50sfc 59s 60c 64sc 66sfc 69sfc 73sf 76sf 80f 92sfc 101c 102sfc 106sf 108sc 115f 117c 118sf 119sfc 120fc 121sfc 126s 127f 129sfc 131sf 133c 134sfc 135sc 136sfc 138sf 141sfc 142sfc 144f 148sfc 149sfc 154sfc 156sf 157s 159sf 169sc 172sfc 174sf 179sf 182f 185sfc 187sfc 189s 190sfc 191f 193sfc 194sfc 197sfc 198sfc 200sf 202sfc 204fc 210sfc 211sfc 212c 214c 215f 218sf 219sfc 221sc 222sfc 224sfc 227fc 230sfc 232fc 233sfc 234f 235sfc 238s 239c 241sfc 242f 246s 247sfc 248c 249s 250sfc 258sfc 259s 264sfc 268sfc 270sf 271f 274sfc 276sf 280f 281c 282sfc 285f 286c 289sfc 291f 292sf 293sfc 298sfc 299s 300f 301sfc 306sfc 308sf 311f 314sfc 321sfc 326fc 327sfc 328sfc 329s 330sfc 331sfc 332s 338sfc 341s 342sfc 344sfc 346sfc 348s 352f 354sfc 355sf 357sc 358s 362sfc 363f 365f 369f 370s 371sfc 372sc 374sf 377sfc 384sfc 385fc 386s 387sf 390sf 393sfc 394fc 402sfc 403c 404sfc 405sfc 406sf 407c 408sfc 413sf 414sfc 415sfc 418sfc 423sc 428sfc 429sf 432sf 433sfc 437sfc 439sfc 440f 441sfc 443sfc 444f 450f 451sfc 452sf 453fc 454s 456sfc 457sfc 458sfc 460sfc 461sfc 462sf 466sfc 469sf 470sf 471fc 476sfc 477fc 478s 479sf 480sfc 482c 486sfc 496sf 499s 502sfc 503sf 510sfc 513f 516sfc 518sfc 519sfc 521sfc 522sfc 523sfc 524f 525sfc 526f 527f 528s 531fc 533sfc 536sfc 537sfc 541sf 542sfc 543f 545sfc 546s 549sfc 554s 555sf 556sf 557sfc 560sfc 561sfc 565sfc 566sf 571sf 572fc 573sfc 574sfc 575sfc 576s 577f 578sfc 580fc 583sfc 586sfc 588sfc 589c 591sf 592sc 593f 594sfc 596sfc 599sfc 601sfc 604f 605sf 606sf 607f 608f 610sfc 618fc 620sfc 621sfc 624fc 625sf 627sfc 631s 632sfc 635c 636sfc 638sfc 643sfc 645f 646sfc 648f 650sfc 652sf 653f 656s 658s 660sf 664sfc 665fc 667sc 670f 673sfc 675sf 681sfc 682sc 684sfc 686sfc 688sfc 689c 692sc 693f 695f 696sfc 697sf 698sf 700sfc 703sf 704f 705sfc 707sfc 709sfc 710sc 713s 714sc 716sf 718sfc 719sf 722sf 723f 724f 725sfc 727sfc 728sfc 729sfc 732fc 733sfc 734sfc 736f 737sfc 739sfc 741sfc 742sfc 744c 746sf 750sfc 751c 753f 755sc 756sfc 760sc 763sfc 764sfc 765sf 769sf 770sfc 777sfc 778sf 781sfc 782sf 784sfc 785fc 788sf 789fc 791fc 794c 801sfc 802f 803sc 804sfc 806fc 809sf 810sfc 812sf 813sfc 814sfc 816sfc 817sfc 818sf 819sf 823sf 829sfc 831c 832f 834sfc 835sfc 836sc 838sfc 840sfc 844sfc 848sf 850sfc 851c 853sfc 854sfc 856fc 861sfc 862sfc 863s 866sf 868sf 869sf 875s 876sc 877sfc 879sfc 880sf 881sfc 882sf 884sc 885sfc 886f 887sfc 888sfc 889s 890f 891sfc 892f 894s 898sfc 899sfc 902c 905s 908sf 913f 916s 917sfc 920s 922sfc 925sfc 926sf 927s 928sf 930sfc 933sfc 935sfc 944sfc 947sf 948sfc 950sfc 951f 952sfc 953f 954sfc 955s 956sfc 957f 960sfc 961sfc 962sf 964sfc 965sf 979sfc 980sfc 982sfc 983sfc 986sfc 988fc 994sc

2000000: 446 worlds, 975 runs
0sfc 1sf 2sfc 4sf 5sfc 6c 8sfc 9f 12sfc 13fc 14f 16sc 17sf 21sfc 22sf 24sf 28sfc 29c 32sfc 35f 38sfc 40s 41f 44f 47f 50sf 51sfc 52sf 53sfc 56sfc 57sf 59sfc 60sfc 61sf 63sfc 64sf 70sfc 71sfc 75sf 77sfc 81sf 82sf 83sf 84sfc 86sfc 87sfc 90fc 91sfc 92c 94f 95f 96sf 102sfc 103sfc 105sfc 106sfc 109sf 110sfc 112c 113sfc 117fc 118fc 120sfc 121s 122sfc 123sfc 125f 126sf 127sfc 129sfc 131sfc 136sfc 137sc 142sf 143sfc 149sfc 152sf 153c 154sfc 155sf 158f 159sfc 163f 164sfc 165sfc 166s 167sfc 168f 170sfc 171s 173s 174c 176sc 179sfc 180sfc 184sf 192sfc 204s 205sfc 208f 210sfc 211sfc 212sfc 213sf 214s 217fc 218c 219sf 224sc 226f 228sfc 229s 230sfc 232sfc 233sfc 238sfc 240sfc 243sf 244sfc 247sfc 250sfc 252s 254sfc 256c 258sfc 259f 260f 264f 274sfc 278sfc 280sfc 286f 288sfc 289s 292sfc 295c 296sf 298sf 299sfc 301sfc 306sf 308sfc 313sf 317sfc 318sfc 319sf 320sfc 321s 324sfc 326s 328fc 330sfc 332sfc 335f 337sfc 338sf 340sfc 344sfc 347f 350c 352sc 353sfc 355f 357sfc 364fc 365f 366c 367sfc 369c 375fc 376f 379sfc 380s 381sfc 383f 386sc 389f 390sfc 395fc 397sf 400sfc 402c 403c 404sfc 406c 409sfc 413sfc 415sfc 417sfc 420s 423c 427s 428sfc 430f 431sfc 434sfc 435sfc 436s 437fc 438sfc 439sf 445s 447sfc 448sc 452sfc 453sf 457sfc 458f 460c 465f 466f 469sfc 471sfc 473sf 476sfc 477sf 478sf 480sfc 481sfc 484sf 487sfc 492sc 495f 496f 501sfc 502sf 506sfc 507sfc 510sfc 511sfc 512sfc 514c 515f 516sfc 518sf 528f 534sfc 537c 538sfc 542sfc 545sfc 546c 549f 550c 551sfc 553c 557sfc 559f 560s 565sfc 566sf 573c 574sfc 577sfc 578f 581sf 582f 583f 590s 592sfc 593sfc 596f 597sf 603sfc 604sc 606sfc 607s 609sfc 611f 612s 616sfc 623sfc 624sc 625s 627sfc 629sfc 630sfc 631s 633f 637sf 638sfc 639sc 642f 643sfc 645sfc 649f 654fc 658sfc 660sfc 661f 664sfc 665f 666sfc 667sfc 668sc 671sfc 672sfc 673s 674sfc 675sfc 676sf 681sf 682sfc 684c 685f 686sfc 688sfc 692sfc 693sfc 694sfc 700sfc 701sfc 702sfc 704sfc 707sfc 708sfc 712sf 713sfc 715f 718sfc 723sf 726sfc 727sfc 729sfc 731sfc 732s 734fc 740fc 741sfc 743fc 746sc 748c 750sfc 752sfc 753sf 754s 755sfc 757sfc 759sfc 763sfc 767sfc 769sfc 771fc 772f 775s 776sfc 777sfc 778sf 780c 781sfc 791f 792f 793f 794sfc 795f 796sc 797f 798c 808s 812sfc 813sfc 816sfc 818sfc 819sfc 821sfc 822sfc 824sfc 826s 829sfc 830sfc 832sfc 833f 835sfc 838sf 839sf 842sfc 847sfc 848c 849f 856sf 858fc 862sf 863s 867s 868sf 873f 875sc 879f 880c 882s 884s 886sf 891sfc 892fc 893s 899sfc 901sf 906fc 908sfc 910sfc 913sfc 915sf 916c 917sfc 918sf 919sfc 920sfc 923sf 924sfc 925fc 926f 933sfc 935f 936sfc 939sf 942sf 943c 944sfc 945s 948sfc 951sfc 952sfc 953sfc 955sfc 956sf 957sfc 959sf 964sfc 965sfc 966sfc 967f 968sf 971sfc 973f 974s 976sfc 980s 983sf 984f 986sf 988sf 989sfc 993sfc 994sfc 998f 999sfc

9930000: 561 worlds, 1404 runs
1sfc 2sfc 4sfc 5sfc 6sfc 8sf 9sfc 10f 12sfc 13sfc 15sf 16sf 19f 20sfc 22s 25sfc 27sf 32sfc 35sf 37sfc 39sfc 42sfc 43sfc 44sfc 46sfc 49sfc 50sfc 51f 55sfc 56sfc 57sfc 60sfc 61sfc 62sfc 63sfc 65sfc 70sfc 71sfc 72sfc 75sc 76sfc 77sf 78sfc 79sf 81sf 82sf 84sfc 85sfc 86sfc 89sfc 91sfc 92sfc 95sfc 98sf 100sfc 101f 102sfc 103f 106sf 108sfc 109f 112sfc 115sf 117sfc 119sfc 120sfc 122sfc 123sc 124s 125sfc 127sfc 129sfc 132sfc 133sfc 134sc 136sfc 137sc 139sfc 140sfc 144sfc 145sfc 146sfc 147sfc 148sfc 149s 152sfc 153sf 154f 155sfc 156c 157sfc 159sfc 162sf 164sfc 167sfc 169sfc 173sfc 177sf 178sfc 180sfc 182sfc 184sfc 186sfc 187sfc 188sfc 189sfc 194sfc 195sfc 196sfc 197sfc 198c 199s 201f 202sfc 203sfc 204sfc 205c 206sfc 207f 208sfc 212sfc 221sfc 223sf 225s 226sfc 227fc 229sfc 231sfc 233sfc 236sfc 237sf 239sfc 242sfc 245c 246sfc 248sfc 249sf 250sfc 253sf 254sc 255f 257s 259sfc 260sfc 267sfc 268sfc 270sfc 271f 275c 276sfc 278sfc 279sfc 280f 284sfc 285f 288sfc 291sfc 295f 297sfc 298fc 301sfc 302f 303sf 304s 306sfc 307sfc 309sc 310sfc 311sfc 312sfc 315sf 317sfc 318sfc 324sfc 326c 327sf 328sf 329f 330sf 332sfc 333sfc 335sfc 337sf 339sfc 341sfc 343sfc 344sfc 345sfc 346sfc 347fc 349s 350sfc 352sfc 353sc 354sfc 355sfc 356sf 357sfc 358sf 360sf 362sf 365sfc 367sfc 368sf 369sfc 371f 372sfc 375sfc 376sfc 377sfc 381sf 384sfc 386sfc 390sc 391sfc 392sfc 395sf 396sfc 398fc 401sfc 402sfc 405sfc 406sfc 407sfc 408sfc 409sfc 410sfc 411sfc 412sfc 413sf 414sfc 415sfc 418sfc 419sfc 420f 421sf 422sfc 423sfc 424sfc 425c 427sfc 429sfc 431f 433sfc 434sfc 436sfc 437sfc 442sfc 444sf 446sfc 447sfc 448sfc 450sf 451sfc 452sfc 453sfc 454sfc 455sfc 459sfc 460sfc 461sf 462sfc 463c 464s 465sfc 466sf 467c 470f 472fc 473sfc 476f 477sfc 478sfc 480sfc 481fc 483sfc 486sfc 487sf 491sfc 493sfc 495f 498f 499sf 500sfc 501s 502sfc 506sfc 507sfc 508sfc 509sfc 511sc 512f 515sf 516sfc 517sfc 518sfc 526sf 528sfc 529fc 530sfc 531s 532sfc 535sf 537c 539sfc 540f 541sf 542sfc 543sfc 545sfc 546sfc 548sfc 553sfc 554sfc 555sfc 556f 557f 559sfc 560sfc 563sfc 564sfc 568sf 572sfc 573sfc 578sfc 581sfc 584s 586s 587fc 588f 591sfc 592f 594f 597sfc 598fc 600fc 601sfc 607sf 608f 609sfc 612s 614sfc 615sfc 618sfc 619sfc 621sfc 623sfc 625sfc 626sfc 627sfc 628c 629sfc 632sfc 633sfc 635sfc 639sfc 641sfc 642sfc 643f 646sf 647sfc 648sfc 649sfc 650sf 652sfc 653f 654s 655sf 657sfc 658sfc 660sf 661s 662sfc 665sfc 666sfc 667sfc 668sfc 671sfc 672sfc 673fc 674sfc 676sf 677sf 682sfc 683sfc 685sf 686sfc 688sfc 690s 691sfc 692sfc 693c 694sf 695sfc 701sfc 706sfc 707s 709sfc 711sf 714sfc 716sc 717f 718fc 721sfc 722sfc 723sfc 725sfc 726sfc 727sf 728sfc 730sfc 734sfc 735sfc 738sc 742sfc 744sfc 746sfc 747sfc 748sf 749c 750sfc 752sfc 753sfc 754sfc 755sfc 757sfc 758sfc 759sf 760sfc 763sfc 764sfc 766c 767sfc 770sf 771sfc 772sfc 774s 775sfc 779sfc 781sfc 782sfc 783sfc 784sfc 786sfc 788sfc 789sfc 791sfc 792sf 793sfc 794c 795sf 796sc 797c 802sfc 803sfc 807s 809s 810sf 811sf 812sc 816sfc 818f 820sfc 823sfc 825sfc 827sf 829sfc 830sfc 831sfc 834sfc 836sf 838sfc 840sfc 841sfc 844sfc 845sfc 846sf 847sf 850sfc 854sfc 855sfc 856sfc 857sfc 858sfc 859sfc 866sfc 868sfc 872sf 873sfc 874sfc 875sfc 876f 877sc 879sfc 880sfc 881sfc 884sfc 885sfc 886c 888s 889sfc 890s 892sfc 897sfc 898sfc 900sf 901sfc 902sfc 905sfc 906s 907sfc 909fc 910sfc 912sfc 914sfc 918sf 919sfc 920sfc 922sfc 924sfc 925f 926f 927sfc 928s 930sfc 932sfc 935c 936sfc 938sfc 939sfc 945sfc 946sfc 949sfc 950sfc 951sfc 955sfc 956sf 959sf 961f 962sc 963sf 964sf 966sfc 967sfc 968sfc 969c 971sfc 974sfc 978f 979sfc 980sfc 981s 982sfc 987c 991f 992sfc 993sc 996sfc 997sfc 998sfc 999f
```

</details>

#### After D1 and D2, on `806d1c85`

Measured on `806d1c85`: its `src/` is that of `8fbbe2bc` (D1, D2 and the W65 leftovers, "After the investigation of the
deadlock share" under "Changed expectations"), and its `benchmarks/layout_safety.py` also runs the `ReservationController`
runs of each world that draws `WaitOnly` under `StandardTrafficPolicy` ("forced" runs, reported apart; the lines of the
drawn runs keep their meaning). The same machine and 10 worker processes,
`uv run --all-extras python benchmarks/layout_safety.py --worlds 1000 --first <range>`. `c28c8a2c`, committed while
the ranges ran, changes `src/` by docstrings and one extracted helper (`MissionExecutor._retry_of`, the same checks),
with no change of behaviour; the third range, the run of 105 worlds and the per-run rows of the paired comparison ran
on it, and those rows give the script's counts in all three ranges. Beside "After W63" (`0418a6a4`; old -> new,
difference):

| | `--first 100000` | `--first 2000000` | `--first 9930000` |
|---|---|---|---|
| exit status | 0 -> 0 | 0 -> 0 | 0 -> 0 |
| wall-clock (see the note below the table) | 416 s -> 525 s | 385 s -> 475 s | 320 s -> 442 s (801 forced runs more) |
| worlds, drawn runs | 1,000, 6,000 | 1,000, 6,000 | 1,000, 6,000 |
| events of the drawn runs | 7,689,344 -> 7,672,890 (-16,454) | 7,679,078 -> 7,660,104 (-18,974) | 6,572,315 -> 6,556,519 (-15,796) |
| raised, not returned within 120 s, queue not empty | 0, 0, 0 -> 0, 0, 0 | 0, 0, 0 -> 0, 0, 0 | 0, 0, 0 -> 0, 0, 0 |
| runs with monitor violations | 0 -> 0 | 0 -> 0 | 0 -> 0 |
| failed `deadlock` (runs, worlds) | 993, 449 -> 989, 443 (-4, -6) | 975, 446 -> 972, 444 (-3, -2) | 1,404, 561 -> 1,400, 556 (-4, -5) |
| of which under `WaitOnly` | none drawn | none drawn | 700 -> 700 (0) |
| runs that changed outcome (now `deadlock`, no longer) | 25, 29 | 27, 30 | 17, 21 (none under `WaitOnly`) |
| failed `battery_depleted` | 18 -> 18: 100017, 100041, 100087, all six runs each (undersized) | 0 -> 0 | 0 -> 0 |
| failed `stalled`, `invalid_decision` | 0, 0 -> 0, 0 | 0, 0 -> 0, 0 | 0, 0 -> 0, 0 |
| runs that failed with a kind that is a defect of these worlds | 0 -> 0 | 0 -> 0 | 0 -> 0 |
| forced runs (the `WaitOnly` worlds under `StandardTrafficPolicy`) | none (no world draws `WaitOnly`) | none | new: 801 runs of 267 worlds, 1,186,028 events; none raised, none without return, no violation; 293 `deadlock` (36.6 %), 508 reached their end |

The wall-clock figures are not a measure of the change. The machine was shared while the three ranges ran (other work
of this branch ran beside them, and their load was not recorded), so the rise is not attributed: the first two ranges,
which have no forced runs, took 26 % and 23 % longer while running slightly fewer events, and the change to
`benchmarks/layout_safety.py` adds no run to their worlds.

Measures of the `ReservationController` runs (reached the end, arcs, traffic waits, resolved deadlocks, stuck waits,
missions concluded, simulated time):

| Run set | `0418a6a4` | `806d1c85` | Difference |
|---|---|---|---|
| 100000 (3,000) | 1,998; 674,598; 109,030; 32,776; 4,958; 39,568; 2,013,694 | 2,002; 672,195; 107,879; 32,289; 4,986; 39,635; 2,019,578 | +4; -2,403; -1,151; -487; +28; +67; +5,884 |
| 2000000 (3,000) | 2,025; 689,758; 111,144; 32,768; 5,025; 39,777; 2,069,708 | 2,028; 686,945; 109,725; 32,294; 5,021; 39,808; 2,068,414 | +3; -2,813; -1,419; -474; -4; +31; -1,294 |
| 9930000, drawn (3,000) | 1,596; 512,243; 84,308; 24,136; 5,225; 31,260; 1,685,404 | 1,600; 509,398; 83,448; 23,805; 5,248; 31,298; 1,685,224 | +4; -2,845; -860; -331; +23; +38; -180 |
| 9930000, drawn standard (2,199) | not split | 1,499; 476,406; 79,728; 23,805; 3,737; 28,956; 1,494,185 | |
| 9930000, drawn `WaitOnly` (801) | 101; 32,992; 3,720; 0; 1,511; 2,342; 191,039 (as on `40a7bcce`) | the same | 0 |
| 9930000, forced standard (801) | not run | 508; 169,686; 29,525; 9,596; 1,350; 10,048; 535,377 | |
| 9930000, standard in every world (3,000) | not run | 2,007; 646,092; 109,253; 33,401; 5,087; 39,004; 2,029,562 | |

The free-flow runs all reach their end but the 9 of the undersized worlds, as before, and no run under `WaitOnly`
changed outcome (their measures are equal). D1 removes the rest moves sent at the end of a make-way move, which were
travels that could wait and deadlock: fewer arcs, waits and resolved deadlocks in every range. The feature counts differ from those of `40a7bcce` by at most 15
runs per feature (the largest: "a stuck wait" 1,360 -> 1,345 and "a node of capacity 2 held by two" 1,382 -> 1,392 in
the 100000 range); "a deadlock" 2,598 -> 2,597, 2,574 -> 2,570, 2,599 -> 2,600. Per world under
`ReservationController`: 107.9, 109.7 and 83.4 waits, 32.3, 32.3 and 23.8 resolved deadlocks (109.3 and 33.4 under the
standard policy in every world of the third range; the base hundred: 99.4 and 32.6).

**Task 13's floors** (>= 9,939 traffic waits and >= 3,263 resolved deadlocks under `ReservationController` over the
first `N` worlds from 100000; `N` the least that reaches both). D1 and D2 lower the resolved deadlocks of the hundred
further (D1 3,168 -> 3,059, D2 3,098; "After the investigation of the deadlock share"), so `N` grows from 103 to
**`N = 105`**:

| First worlds from 100000 | traffic waits, `0418a6a4` -> `806d1c85` | resolved deadlocks, `0418a6a4` -> `806d1c85` | both floors |
|---|---|---|---|
| 100 | 10,797 -> 10,631 | 3,168 -> 3,098 | not met -> not met |
| 103 | 11,071 -> 10,905 | 3,263 -> 3,193 | met -> not met |
| 104 | -> 11,125 | -> 3,254 | -> not met |
| 105 | -> 11,189 | -> 3,269 | -> met |

The sums for 103 and 104 are from the per-run rows of the paired comparison (above), which give the script's totals for
every range; `--worlds 105 --first 100000` on `806d1c85`, exit 0, 52 s: 630 runs, 851,346 events, 77 `deadlock`, 18
`battery_depleted` (undersized), no violation; `ReservationController` runs 315: 229 reached the end, 79,938 arcs,
**11,189 traffic waits (>= 9,939: met), 3,269 resolved deadlocks (>= 3,263: met)**, 483 stuck waits, 4,418 missions
concluded, 221,889 simulated time.

**Liveness claim after D1 and D2.** In the 18,000 drawn runs every run returned: 14,621 at their end with every open
wait reported, 3,361 with `RunFailure(deadlock)` that the monitor found by its own reduction at the failure instant,
and 18 with `battery_depleted`, all in the undersized worlds. The 801 forced runs all returned too: 508 at their end,
293 with `RunFailure(deadlock)` confirmed by the monitor. World 9930742 under the fastest router, which did not return
under the standard policy before D1, ends at 663.093 with 1,952 events (the shortest and congestion routers at 745.442
and 628.724). The claim holds for every run, and the standard policy now covers every world of the three ranges.

**The paired share against 0.18.0** is under "Share of `ReservationController` runs that end in `deadlock`" in
"Task 20" above ("Paired with 0.18.0"). Stage 2's ruling 23 (the stock rest slots asked at every `VEHICLE_IDLE`,
retrying a vehicle that must move) is unchanged; W66, Davide's ruling on it, is open.

Runs that changed outcome against "After W63" (offset from the range's first seed, router letters as above; all under
`StandardTrafficPolicy` as drawn):

- 100000, now `deadlock` (25): 21sf 28f 59f 60sf 200c 218c 220s 221f 238f 246f 270c 285s 360f 400s 453s 479c 572s 653s
  669f 738s 875f 908c 953s; no longer (29): 19c 59s 106sf 169s 185f 215f 268sfc 298sfc 299s 377c 451c 503f 526f 557c
  577f 746f 769f 781c 880sf 884c 902c 908f 957f.
- 2000000, now `deadlock` (27): 50c 52c 55f 78f 90s 156sf 186s 295sf 296c 311sc 380f 581c 607f 631fc 736sf 738s 747f
  791s 858s 873s 942c 956c; no longer (30): 6c 40s 51sf 52sf 118f 224s 240s 357f 403c 420s 437c 473f 581s 582f 627c
  630s 633f 649f 856sf 886sf 936c 956sf 989sfc.
- 9930000, now `deadlock` (17): 75f 257f 273s 304fc 309f 428s 602f 640sc 707f 906f 913sc 931sf 969s; no longer (21):
  75c 109f 149s 225s 255f 309c 329f 467c 608f 614c 643f 646sf 812sc 855c 858sc 906s 928s 968f.

#### Failures and violations investigated

All reproduce alone (`run_world(world_spec(seed), router=..., controller=...)`).

1. **Ruled by Davide on 2026-12-03 (W63), fixed in `0418a6a4`; the run now reaches its end ("After W63" below).
   100381 `reservation` congestion, `battery_depleted` at 2729.129 (a library defect; touches design rules).** Mapped world (capacity 220.14, drawn 47.98; `StandardTrafficPolicy`). From
   1029.389 to the failure only `agv-f` moves: it is queued at the full station `C0` (`CHARGING_WAIT`) and the rest slot
   sends it on 94 rest moves, alternately to `s10` and `s14`, the two ends of the corridor `c06`-`c07`-`c08`. Each move
   stops at the far end (`g2_1`, where `agv-b` and `agv-d` hold the dead end `s09`-`s10`, or `c08`, where `bot-x` holds
   `g3_1`), closes the same deadlock `{agv-b, agv-d, agv-f, bot-x, bot-y}`, and the policy picks `agv-f` as victim every
   time (93 `give_up`, 4 `reroute`, 4 `step_aside`); the moves never leave the corridor that `bot-y` waits for, so
   nothing else moves. The last mission concluded at 953.4; the battery goes from 150 to 0.09 and the run fails on
   `c08->c07` (cause `arc`, purpose `rest`). Cause: `StandardTrafficPolicy` offers `GiveUp` to an unloaded member at
   the bound on resolutions while its *mission's* give-ups are below `max_give_ups`; a rest move has no mission
   (`give_ups` 0), and `_resolutions[(agv, goal)]` persists, so a rest move at the bound gives up at once, and the rest
   slot sends the next one at the same instant. This is the follow-up the Task 13 record left open ("a move's give-ups
   are not counted against `max_give_ups`, and `_resolutions[(agv, goal)]` persists") and the risk the Task 13 fix
   round named ("an exchange over two rest nodes is not excluded by an argument, and none was met"). A fix bounds the
   give-ups of moves, or keeps the rest slot from sending a move the deadlock gave up, or lets the deadlock stand (it
   would then fail `deadlock`, an expected outcome); each changes a rule of the policy or of the rest slot (W28, W43,
   W56, W61, W62). The world is not affected by the whole-run rule of finding 2: the run is the same on `40a7bcce`.
2. **Fixed (`40a7bcce`). 2000877, all six runs, `battery_depleted` (1716.0 to 1912.6) (a defect of the random worlds'
   battery mapping, not of the library).** The only charger, `C0` on `c03`, lies in a part of the network that 15 of
   the 20 nodes, among them `agv-f`'s start `g2_1` and all its buffers, cannot reach; `agv-a` starts in the other part
   and never moves. `agv-f` serves the 30 requests alone, never charges (no station has a route, so
   `ThresholdThenFull` skips it), and the mapped capacity, 472.84 (drawn 85.85), was not enough for the whole run.
   `battery_mapping` took the network's diameter over the pairs that have a route and assumed a reachable station.
   Controller ruling: a world in which the first fleet uses no station, or the start of one of its vehicles or the node
   of one of its buffers has no route to any station (`random_worlds.charge_unreachable`), gets a capacity for the
   whole run, `H * (v + p) / (1 - FLOOR)`, with `v` the top speed of the type's profile (an arc's energy is at most its
   length), `p` its idle power and `H` the time of the fleet's last request plus `1 + GIVE_UPS` (4) missions per
   request at their longest plus `IDLE` (the docstring of `battery_mapping` derives it; `H` is an allowance, since a
   run has no horizon); never less than the threshold rule's. 2000877 now gets 296,224.98. Worlds mapped so: 109 in
   100000 to 100999 (12 in 100000 to 100099, listed above), 95 in 2000000 to 2000999, 101 in 9930000 to 9930999; in 0
   to 999, 83. Of the pinned runs of the tests only the hole run 9933162 congestion lost its case (see "Task 20" under
   "Changed expectations"); six other replacement worlds of the hole runs (9933008, 9933041, 9933172, 9933222,
   9933293, 9933336) are mapped for the whole run, their runs changed and still show their case. Tests: `test_random_worlds.py::
   test_a_world_whose_fleet_cannot_reach_a_charger_everywhere_gets_a_capacity_for_the_whole_run`,
   `::test_the_world_that_could_not_charge_reaches_its_end_with_the_whole_run_capacity` (six runs; they fail before).
3. **Fixed (`514f1a02`). 2000040 `reservation` shortest (396.493, 398.195) and 2000422 `reservation` fastest (72.963,
   74.838, 76.713): "parking slot given back during a travel to the area's node" (a gap of the monitor).** A vehicle
   standing out the retry delay of a mission's give-up is sent on a make-way move to a parking area (W61; slot
   reserved), the move gives up in a deadlock, the slot is released with reason `stopped`, and the vehicle goes back to
   `TRAFFIC_WAIT` (the retry delay) rather than `IDLE`. The monitor marked a travel as ended only on a state outside
   `TRAVELING`, and its `TRAFFIC_WAIT` branch ran first. Fix in `Monitor.on`: a change to `TRAFFIC_WAIT` with no
   open wait ends the travel (as `_travel_state` already read it). Test: `test_random_worlds.py::
   test_a_move_to_park_given_up_back_into_its_retry_delay_ends_the_travel[2000040, 2000422]` (fails before).
4. **Fixed (`7a6afda8`). 2000575 `reservation` fastest, 991.355: "trip to park without a slot" (a gap of the
   monitor).** `agv-a`, queued at the full station `C0`, is sent on a make-way move to `P0` on `g3_1` (slot reserved);
   in the same instant a place frees and the charging slot reserves it from the queue (`charging.reserved`,
   `from_queue`), which pre-empts the move (`parking.released`, reason `preempted`, W47); the vehicle stops at `c04` at
   998.792 (`agv.move_interrupted`) and is routed to charge. `_check_slots` already treated a pre-empted release as the
   end of the trip; `_check_trips` did not. Fix: `_check_trips` skips a trip whose slot was released `preempted` after
   it was routed in the instant (a new route in the instant is checked again). Test: `test_random_worlds.py::
   test_a_trip_to_park_pre_empted_in_its_instant_needs_no_slot` (fails before).

After the fixes, whole suite with coverage (`uv run --all-extras pytest -n auto -p no:cacheprovider`, load average 9.3
at the start, after the safety runs): 7197 passed, 1 skipped, coverage 99.34 %, 144.82 s. `ruff check src tests
benchmarks examples`, `ruff format --check src tests benchmarks examples docs` (490 files) and `ty check src`: clean.

#### §17 items and Appendix A on the new layer

| §17 item | Tests on the new layer |
|---|---|
| Invariants over every scenario and the three examples | `TrafficInvariants` and `FullReplay` (`traffic_support.py`) in the worlds of `test_traffic_scenarios.py` (with `assert_ran`), `test_travel.py`, `test_idle_traffic.py`, `test_travel_motion.py`, `test_stop_requests.py`, `test_idle_power.py`, `test_motion.py`, `test_deadlock.py`, `test_reservation.py`, `test_routing.py`, `test_traffic_termination.py`; `test_traffic_scenarios.py::test_the_examples_hold_the_traffic_invariants_under_a_reservation_controller[intralogistics_simple, intralogistics_intermediate, intralogistics_advanced]` |
| Baseline scenarios (Appendix A) | `test_traffic_scenarios.py::test_appendix_a_scenario_1_completes_every_order`, `::test_appendix_a_scenario_2_completes_every_order_and_the_idle_agv_makes_way_to_park`, `::test_appendix_a_with_corner_caps_turn_waits_and_idle_power_completes_every_order[1, 2]` (warehouses as buffers, orders as requests, W30) |
| Following | `test_traffic_scenarios.py::test_following_on_a_subdivided_one_way_line`; `test_travel.py::test_a_follower_waits_and_proceeds_when_the_leader_tail_clears` |
| Head-on | `test_traffic_scenarios.py::test_head_on_in_a_corridor_the_second_agv_waits_before_its_port`, `::test_two_agvs_head_on_at_a_node_of_capacity_two_complete_through_one_resolved_deadlock[corridors, dead_ends]`; `test_travel.py::test_a_head_on_meeting_at_a_passing_place_completes_with_a_length`; the swap on a two-node line, now `RunFailure(deadlock)` (W8): `test_traffic_termination.py::test_two_agvs_swapping_on_a_line_fail_the_run_with_one_unresolved_deadlock`, `::test_a_deadlock_failure_leaves_a_waiting_request_open` |
| Stuck wait | `test_traffic_termination.py::test_a_loaded_agv_stuck_behind_an_idle_one_that_cannot_move_leaves_one_stuck_wait_and_the_run_returns`; `test_traffic_scenarios.py::test_a_standstill_behind_waiting_blockers_on_a_roomy_port_is_reported_stuck`; `test_deadlock.py::TestReviews`; under `WaitOnly` `test_deadlock.py::TestWaitOnly::test_a_wait_behind_an_idle_blocker_is_reported_stuck_once_and_the_run_goes_on`, `test_stock_slots.py::test_wait_only_with_stay_in_place_leaves_an_idle_blocker_and_the_wait_is_stuck` |
| Default builder | `test_traffic_scenarios.py::test_the_default_builder_completes_twenty_transfer_orders_with_no_deadlock_and_no_stuck_wait`, `::test_the_default_builder_with_orders_in_both_directions`; `tests/layout/test_builders.py::test_layout_builder_with_a_reservation_controller` |
| Two fleets on one controller | `test_traffic_scenarios.py::test_two_fleets_share_a_controller`; `test_traffic.py::TestFreeFlowController::test_two_fleets_on_one_graph_share_one_controller` |
| Lone AGV | below |
| Giving up (restated: no charging diversion, W17; give-ups with retry delays bounded by the policy, W28, W43) | `test_traffic_termination.py::test_a_mission_gives_up_at_most_max_give_ups_times`, `::test_an_agv_with_cargo_does_not_give_up_a_delivery`, `::test_a_give_up_through_the_standard_machinery_returns_the_mission_and_the_run_goes_on`, `::test_a_mission_on_world_whose_unloaded_travel_gives_up_restarts_after_its_delay`; `test_deadlock.py::TestStandardTrafficPolicy::test_the_bound_on_give_ups_and_the_retry_delay`, `::test_the_retry_delay_reaches_the_hook`; `test_traffic.py::TestGiveUp` |
| Resolution | `test_traffic_scenarios.py::test_a_swap_with_a_second_route_is_resolved_by_reroute`, `::test_a_swap_without_another_route_is_resolved_by_step_aside`; `test_deadlock.py::TestResolution` |
| Fairness; gate waiver | `test_traffic_scenarios.py::test_a_stream_does_not_delay_an_opposite_waiter_beyond_the_vehicles_already_inside[port-1, port-2, port-3]`, `::test_known_lapse_a_vehicle_outside_the_corridor_on_the_waiters_port_lets_the_stream_pass_first`, `::test_a_gate_that_would_complete_a_cycle_is_waived`; `test_reservation.py::TestGate`, `::TestRelease::test_the_exit_record_on_a_port_of_capacity_two`; `test_deadlock.py::TestDetection::test_a_cycle_only_through_a_gate_is_waived` |
| Idle and parking | `test_idle_traffic.py::test_an_idle_blocker_makes_way_and_goes_idle_again`, `::test_an_agv_idle_on_a_roomy_exit_port_of_a_corridor_does_not_block_the_opposite_traffic`, `::test_an_agv_leaves_the_delivery_bay_under_reservation`, `::test_an_area_of_two_never_lists_three_agvs`, `::test_a_full_area_is_not_a_target` |
| Capacity above one, extent longer than a block, `passing` segments, authored zones with and without `hold_back` | `test_travel.py::test_two_vehicles_at_a_multi_slot_leaf_one_sent_away`, `::test_extent_longer_than_arc_holds_two_segments`; `test_reservation.py::TestAdmission::test_passing_admits_both_directions`, `::TestAdmission::test_zone_capacity`, `::TestRelease::test_hold_back_zone_is_claimed_a_leg_early`; `test_network.py` (`TestCorridors::test_passing_segment_removes_the_corridor`, `TestClaims::test_plain_zone_only_with_the_leg_that_takes_a_member`, `::test_a_root_of_capacity_two_is_held_back_like_any_root`, `::test_a_port_of_capacity_two_carries_the_corridor_like_any_port`); `test_traffic_scenarios.py::test_an_agv_parked_on_a_roomy_port_is_dispatched_through_the_empty_corridor_at_once`, `::test_a_vehicle_does_not_wait_on_a_roomy_port_where_a_resting_agv_holds_the_other_slot`, `::test_a_swap_past_a_resting_agv_on_a_roomy_root_is_a_reported_deadlock` |
| Vehicle length | `test_reservation.py::TestLifecycle::test_a_vehicle_type_without_length_cannot_register`; `test_travel.py::test_coordinator_registers_with_a_reservation_controller` |
| Motion | `test_traffic_scenarios.py::test_a_straight_line_split_into_arcs_takes_the_single_arc_time_under_both_controllers[1, 2, 10 x both]`; `test_travel_motion.py::test_split_line_arrival_times`, `::test_a_profile_without_limits_keeps_the_rest_to_rest_timings`; `test_kinematics.py::test_split_line_has_the_same_duration`, `::test_speed_limit_change`, `::test_node_cap_limits_the_pass_speed`, `::test_rest_to_rest_matches_travel_time`; `test_turning.py::test_a_corner_speed_caps_the_speed_through_the_corner`, `::test_a_turn_time_stops_at_the_corner_waits_and_leaves_from_rest`, `::test_the_first_arc_after_placement_turns_for_free_and_reversing_is_a_turn_of_pi`, `::test_a_turn_at_the_start_of_a_travel_from_rest_waits_before_departure`; `test_motion_piecewise.py` and `studio/packages/scene/test/motion.test.ts` |
| Stop requests (restated: no command interrupts a started mission, §5.4; no load recovery, §5.8; no energy horizon, W17) | `test_stop_requests.py::test_a_stopped_travel_of_a_mission_rests_at_the_first_feasible_node`, `::test_an_interrupt_on_a_cruising_arc_passes_its_end_at_speed_and_stops_at_the_end_of_the_next`, `::test_an_interrupt_releases_every_claim_ahead_at_the_stop`; `test_motion.py::test_a_loaded_travel_stopped_rests_at_the_first_feasible_node_and_the_energy_is_that_of_the_arcs_covered[both controllers]`. "Critical battery during a run" is replaced by `RunFailure(battery_depleted)`: `test_run_failures.py` (`test_a_drain_below_zero_fails_the_run_at_the_arrival`, `test_a_run_plans_through_a_low_battery`, `test_a_failed_mission_leaves_everything_as_it_was_and_run_failed_is_the_last_event`, and the rest of the module) |
| Routing | `test_routing.py` (`TestFastestRouter`, `TestCongestionAwareRouter`, `test_a_travel_follows_the_fastest_route`); `test_traffic_scenarios.py::test_with_the_default_router_dispatch_bays_chargers_and_parking_decide_as_path_length_did[...]` (6 cases) |
| Replay and purity | below |
| Layout | `tests/layout/test_traffic_fields.py::test_1_0_file_loads_unchanged_and_keeps_its_hashes`, `::test_1_1_file_round_trips_through_save_and_load`, `::test_passing_changes_the_physical_hash`, `::test_presentation_only_edits_keep_the_physical_hash`, `::test_zones_enter_the_physical_hash_and_the_bundle`, `::test_an_explicit_graph_and_its_layout_twin_produce_the_same_event_stream`, `::test_subdivide_and_block_length_build_the_same_network_on_a_3_3_pitch`, `::test_a_mission_runs_the_same_on_the_subdivided_graph_and_on_its_layout_twin` |
| Free flow | `test_traffic_scenarios.py::test_free_flow_creates_no_segment_or_zone_entity_and_emits_no_traffic_event`; `test_travel.py::test_free_flow_arrivals_and_events` |
| Pinned digest | `test_builders.py::test_builder_digest` (0.18.0's `test_no_layout_builder_digest` left with the explicit mode) |

The modules named here (`test_traffic_scenarios.py`, `test_traffic_termination.py`, `test_deadlock.py`,
`test_idle_traffic.py`, `test_reservation.py`, `test_network.py`, `test_travel.py`, `test_travel_motion.py`,
`test_turning.py`, `test_kinematics.py`, `test_motion.py`, `test_motion_piecewise.py`, `test_stop_requests.py`,
`test_run_failures.py`, `test_routing.py`, `test_traffic.py`, `test_builders.py`, `tests/layout/test_traffic_fields.py`,
`tests/layout/test_builders.py`): 1,414 passed (`-n 4`, 56.6 s).

**Lone-vehicle parity under both controllers**, 36 passed (29.4 s): `test_traffic_scenarios.py::
test_a_lone_agv_arrives_at_the_same_times_under_both_controllers_on_a_line_split_into_arcs[1, 2, 10]`,
`..._on_the_appendix_layout[0.0, 1.0]`, `..._on_the_builder_line`,
`::test_a_straight_line_split_into_arcs_takes_the_single_arc_time_under_both_controllers` (6);
`test_travel_motion.py::test_lone_agv_matches_free_flow[t_layout, builder_line, thirty_arcs]`,
`::test_lone_agv_matches_free_flow_over_blocks_at_fractions_of_the_braking_distance`,
`::test_a_horizon_at_the_braking_distance_keeps_the_free_flow_times_exactly` (7); `test_turning.py::
test_a_lone_vehicle_has_the_same_times_under_both_controllers` (12), `::test_seeded_lone_vehicles_with_turning_match_free_flow_exactly`.

**Digests across observers and `PYTHONHASHSEED`**, 27 passed (24.7 s): `tests/intralogistics/test_invariance.py`
(the advanced example on buffers under free flow and under `ReservationController`: `test_final_state_is_independent_of_observers`,
`test_digest_report_and_shared_kpis_are_identical_across_instrumented_configurations`, `test_recorded_traces_verify`,
`test_digest_is_stable_across_hash_seeds_in_fresh_processes` with seeds 0, 1 and 123; 8);
`tests/core/test_invariance.py` (12); `test_traffic_scenarios.py::test_the_motion_scenario_is_the_same_with_and_without_observers`,
`::test_the_motion_scenario_digest_is_the_same_across_hash_seeds`; `test_routing.py::test_a_run_with_the_congestion_router_has_the_same_digest_across_hash_seeds`,
`::test_the_fastest_router_does_not_depend_on_the_hash_seed`, `::test_a_run_with_a_routing_router_replays_and_keeps_the_invariants[fastest, congestion]`;
`test_builders.py::test_builder_digest`.

The §17 runs above, the first PyPy run and the benchmark below were made on `b62c51e8`, before the fixes of findings 2
to 4, which change test support only; the PyPy lane was run again on the final test code.

**PyPy lane**, run locally in an environment of its own (`UV_PROJECT_ENVIRONMENT=/tmp/...`, `uv sync --dev --python
pypy-3.12 --frozen`, PyPy 3.12.15), `uv run --python pypy-3.12 pytest tests/core tests/execution tests/intralogistics
tests/layout -o addopts="-q -p no:cacheprovider"`, exit 0:

```
7055 passed, 24 skipped, 8 warnings in 1151.59s (0:19:11)
```

Run again on `1628e32f` (the test code of this section's fixes and of the review round), with `-rs`, exit 0:

```
7067 passed, 24 skipped, 8 warnings in 1429.92s (0:23:49)
```

The 24 skips: 22 for optional extras the lane does not install (`uv sync --dev` without extras: `watchfiles` 11,
`starlette` 6, `numpy` 4, `gymnasium` 1), `test_entities.py` (every PyPy object supports weak references) and
`test_windows_job.py` (native Windows Job API). The 8 warnings are one `DeprecationWarning` of PyPy's `itertools`
("Pickle, copy, and deepcopy support will be removed from itertools in Python 3.14"), four times from `copy.py` and four
from `pickle.dumps` in `tests/layout/test_handles_only.py::test_other_attributes_and_the_protocols_of_a_handle_are_unchanged`.

#### `benchmarks/intralogistics.py`, every mode against `none` (report only)

Defaults (workload `intralogistics-buffers-v1`: 20 AGVs, an order every 30 to 60, 20 shifts; `--warmup 1 --repeat 5`,
one process), CPython 3.14.3, load average 1.6 at the start and 1.9 at the end; 21,999 orders (21,990 completed, 3
open, 6 short of stock) in every mode, trajectory `5433abba...`, `compare.py` accepted every pair as the same work:

| Mode | Median (IQR) | Ratio to `none` | Peak RSS | Trace |
|---|---|---|---|---|
| `none` | 11.965 s (0.008) | 1.000 | 71 MB | – |
| `bare` | 11.974 s (0.017) | 1.001 | 71 MB | – |
| `kpi` | 21.833 s (0.016) | 1.825 | 74 MB | 0.16 MB |
| `digest` | 19.804 s (0.042) | 1.655 | 71 MB | – |
| `full` | 26.638 s (0.040) | 2.226 | 86 MB | 47.46 MB |

#### Re-run after W63, on `2621453c`

The runs of this section above were made before W63 (`0418a6a4`), which changes `src/`; they were run again on
`2621453c` (`src/`, `tests/` and `benchmarks/` equal to `0418a6a4`'s; the commits after it are documentation and the
prose of `examples/intralogistics_traffic.py`). Bigboss (Apple M4 Pro, 12 cores, CPython 3.14.3).

- The modules of the §17 table (the 19 named above): 1,414 passed (`-n 4`, 20.4 s), as before.
- Lone-vehicle parity under both controllers, the same 36 tests: 36 passed (8.5 s).
- Digests across observers and `PYTHONHASHSEED`, the same 27 tests: 27 passed (11.6 s).
- PyPy lane, in an environment of its own (`UV_PROJECT_ENVIRONMENT=/tmp/...`, `uv sync --dev --python pypy-3.12
  --frozen`, PyPy 3.12.15; the project `.venv` untouched), `uv run --python pypy-3.12 pytest tests/core tests/execution
  tests/intralogistics tests/layout -o addopts="-q -p no:cacheprovider" -rs`, exit 0; the 24 skips and 8 warnings are
  those listed above (load average 2.4 at the start; the whole suite ran beside it for three minutes):

```
7072 passed, 24 skipped, 8 warnings in 1130.70s (0:18:50)
```

- `benchmarks/intralogistics.py`, every mode against `none` (report only), the same defaults, one process, alone (load
  average 1.8 at the start, 2.0 at the end): 21,999 orders (21,990 completed, 3 open, 6 short of stock) in every mode
  and the trajectory `5433abba...` of the run before W63 (the same run: W63 changes nothing in this workload);
  `compare.py --report-only` accepted every pair as the same work:

| Mode | Median (IQR) | Ratio to `none` | Peak RSS | Trace |
|---|---|---|---|---|
| `none` | 12.195 s (0.037) | 1.000 | 71 MB | – |
| `bare` | 12.197 s (0.053) | 1.000 | 71 MB | – |
| `kpi` | 22.327 s (0.097) | 1.831 | 74 MB | 0.16 MB |
| `digest` | 19.861 s (0.090) | 1.629 | 71 MB | – |
| `full` | 26.612 s (0.042) | 2.182 | 86 MB | 47.46 MB |

`none` is 1.9 % slower than the run before W63 (12.195 against 11.965 s); the ratios to it are within 0.05 of the
earlier ones.

## Gates

### Task 5

`uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000`, on the tree of the Task 5 commit
(parent 5fcb0fac), after fix round 1, on bigboss (Apple M4 Pro, CPython 3.14.3, load average 4.16 at the start, 12
worker processes): exit status 0, 20 s.

```
worlds 100 (seeds 100000..100099), runs 600, events 595359
runs that raised 0, runs that did not return within the limit 0, runs that ended with the queue not empty 0, runs with monitor violations 0
runs that failed 236: invalid_decision 0, deadlock 64, battery_depleted 172, stalled 0
```

Whole suite with coverage (`uv run --all-extras pytest -n auto`) after fix round 1: 6874 passed, 1 skipped, coverage
99.22 %. `tests/execution/test_replay.py::test_kpi_replication_replayed_at_full_is_verified` failed in two earlier runs
under the load of a parallel run ("Every compatible slot is busy") and passes alone and in the final run, as noted at
Task 3.

### Task 7 (part gate of plan 1a)

On the tree of the Task 7 commit, on bigboss (Apple M4 Pro, 12 cores, CPython 3.14.3):

- `uv run --all-extras pytest tests/intralogistics -n auto --no-cov`: 3488 passed. Whole suite with coverage
  (`uv run --all-extras pytest -n auto`): 6900 passed, 1 skipped, coverage 99.22 %.
- `ruff check src tests`, `ruff format --check src tests benchmarks examples docs`, `ty check src`: clean.
- The CI overhead gate (the `bench` job's environment step and its "Mode none against released and stripped 0.12.0
  (gate)" step), replicated in a private `mktemp -d` directory from a `git archive` of the commit, `RUN = --warmup 1
  --repeat 5 --processes 3`, `BUDGET_RELEASED=0.03 NOISE_RELEASED=0.02 BUDGET_STRIPPED=0.105 NOISE_STRIPPED=0.02`;
  the head an editable install (the Studio assets are not built here), the constraints without the editable line.
  The run started when the 1-minute load had fallen below 4 (3.35 at the start, 3.38 at the end); nothing else ran.
  One run; exit status 0.

```
| Interpreter | Workload | Base | Head | Base median (IQR) | Head median (IQR) | Ratio | Overhead | Limit | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| cpython 3.14.3 | jobshop10-u90-5k.json | simulatte 0.12.0 `none` | head `none` | 0.644 s (0.010) | 0.485 s (0.010) | 0.752 | -24.8% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u90-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.452 s (0.018) | 0.485 s (0.010) | 1.073 | +7.3% | +12.5% (10.5% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | simulatte 0.12.0 `none` | head `none` | 0.680 s (0.009) | 0.520 s (0.008) | 0.764 | -23.6% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.482 s (0.004) | 0.520 s (0.008) | 1.079 | +7.9% | +12.5% (10.5% + 2.0%) | pass |
```

### Fixes after the review of stage 1

On the tree of the fourth fix commit (B1, I1 to I3, I5 and the minor findings), on bigboss (Apple M4 Pro, 12 cores,
CPython 3.14.3):

- Whole suite with coverage (`uv run --all-extras pytest -n auto`, load average about 4.5 at the start): 6933 passed,
  1 skipped, coverage 99.23 %.
- `ruff check src tests benchmarks examples docs`, `ruff format --check src tests benchmarks examples docs`,
  `ty check src`: clean.
- `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000`, from a copy of that tree, load
  average about 9 (another session's suite was running), exit status 0, 21 s:

```
worlds 100 (seeds 100000..100099), runs 600, events 607130
runs that raised 0, runs that did not return within the limit 0, runs that ended with the queue not empty 0, runs with monitor violations 0
runs that failed 236: invalid_decision 0, deadlock 64, battery_depleted 172, stalled 0
```

  The counts are those of Task 7 and of the review, event for event (607130). B1 changes no run of these worlds: none
  leaves a vehicle at rest with a level of 0 under a profile that slows with the level, so none stalled for want of
  energy (the same output on the commit of B1 alone). The monitor now closes the instant of each of the 236 failed
  runs (`Monitor.at_failure`: every deadlock reported, every trip to park routed in the instant holding a slot, the
  deadlock of a deadlock failure confirmed by the monitor's own reduction) and finds no violation there.
- The overhead gate was not re-run: `Environment.step` gained an `except RunFailure` clause beside the existing
  `except KeyboardInterrupt`, which executes nothing on the normal path; the settling step's new checks run only for an
  environment with a settle callback, which the benchmark's models do not register; `execute_until` checks only before
  it returns or raises.

### Task 13

On the tree of commit `f4e2920c` (the random worlds' commit, on the source of `11ae8dc2`), on bigboss (Apple M4 Pro, 12
cores, CPython 3.14.3), 10 worker processes; a run on the same source before that commit printed the same, line for
line but the wall-clock time.

`uv run --all-extras python benchmarks/layout_safety.py --worlds 200 --first 100000`, load average 13 at the start
(another session was running), exit status 0, 93 s:

```
worlds 200 (seeds 100000..100199), runs 1200, events 1586471
runs that raised 0, runs that did not return within the limit 0, runs that ended with the queue not empty 0, runs with monitor violations 0
runs that failed 177: invalid_decision 0, deadlock 159, battery_depleted 18, stalled 0
runs that failed with a kind that is a defect of these worlds 0
wall-clock limit 120 s per run, 93 s
undersized worlds in the range 3: 100017, 100041, 100087
measures: reached the end, arcs, traffic waits, resolved deadlocks, stuck waits, missions concluded, simulated time
  all runs 1200: reached the end 1023, arcs 276619, traffic waits 21642, resolved deadlocks 6192, stuck waits 956, missions concluded 20880, simulated time 833248; failed: invalid_decision 0, deadlock 159, battery_depleted 18, stalled 0
  ReservationController runs 600: reached the end 432, arcs 141449, traffic waits 21642, resolved deadlocks 6192, stuck waits 956, missions concluded 8632, simulated time 418282; failed: invalid_decision 0, deadlock 159, battery_depleted 9, stalled 0
  runs of the undersized worlds 18: reached the end 0, arcs 2486, traffic waits 216, resolved deadlocks 48, stuck waits 0, missions concluded 178, simulated time 7719; failed: invalid_decision 0, deadlock 0, battery_depleted 18, stalled 0
  ReservationController runs of the other worlds 591: reached the end 432, arcs 140223, traffic waits 21426, resolved deadlocks 6144, stuck waits 956, missions concluded 8558, simulated time 413845; failed: invalid_decision 0, deadlock 159, battery_depleted 0, stalled 0
feature: worlds that contain it, worlds where a run exercised it, runs that exercised it
  an AGV moves: 200, 198, 1188
  the second fleet moves: 63, 60, 345
  a recorded length traversed: 114, 108, 528
  a block piece traversed: 83, 83, 498
  a one-way arc traversed: 60, 47, 217
  a passing segment traversed: 125, 114, 621
  a passing segment held by two: 125, 19, 41
  a node of capacity 2 held by two: 154, 105, 272
  a zone reserved: 132, 117, 340
  a zone waited for: 132, 101, 275
  a zone held by two: 132, 34, 93
  a hold-back zone reserved: 83, 72, 209
  a corridor reserved: 177, 158, 474
  parking entered: 135, 127, 632
  a request cancelled or a mission revoked: 66, 23, 97
  charging: 114, 56, 211
  a traffic wait: 0, 197, 587
  a stuck wait: 0, 124, 278
  a deadlock: 0, 188, 531
  a make-way move: 0, 172, 488
```

No run raised, timed out, ended with the queue not empty or shows a violation; no run fails with `stalled`,
`invalid_decision`, or `battery_depleted` outside the undersized worlds (100017, 100041, 100087, whose 18 runs all fail
`battery_depleted` and are counted apart).

The traffic floors are met over the base's own worlds, so `N = 100`. `uv run --all-extras python
benchmarks/layout_safety.py --worlds 100 --first 100000`, exit status 0, 50 s:

```
worlds 100 (seeds 100000..100099), runs 600, events 807732
runs that raised 0, runs that did not return within the limit 0, runs that ended with the queue not empty 0, runs with monitor violations 0
runs that failed 86: invalid_decision 0, deadlock 68, battery_depleted 18, stalled 0
runs that failed with a kind that is a defect of these worlds 0
wall-clock limit 120 s per run, 50 s
undersized worlds in the range 3: 100017, 100041, 100087
measures: reached the end, arcs, traffic waits, resolved deadlocks, stuck waits, missions concluded, simulated time
  all runs 600: reached the end 514, arcs 147815, traffic waits 10970, resolved deadlocks 3331, stuck waits 516, missions concluded 10010, simulated time 413248; failed: invalid_decision 0, deadlock 68, battery_depleted 18, stalled 0
  ReservationController runs 300: reached the end 223, arcs 75912, traffic waits 10970, resolved deadlocks 3331, stuck waits 516, missions concluded 4161, simulated time 209951; failed: invalid_decision 0, deadlock 68, battery_depleted 9, stalled 0
  runs of the undersized worlds 18: reached the end 0, arcs 2486, traffic waits 216, resolved deadlocks 48, stuck waits 0, missions concluded 178, simulated time 7719; failed: invalid_decision 0, deadlock 0, battery_depleted 18, stalled 0
  ReservationController runs of the other worlds 291: reached the end 223, arcs 74686, traffic waits 10754, resolved deadlocks 3283, stuck waits 516, missions concluded 4087, simulated time 205514; failed: invalid_decision 0, deadlock 68, battery_depleted 0, stalled 0
feature: worlds that contain it, worlds where a run exercised it, runs that exercised it
  an AGV moves: 100, 99, 594
  the second fleet moves: 31, 30, 171
  a recorded length traversed: 52, 49, 234
  a block piece traversed: 44, 44, 264
  a one-way arc traversed: 31, 26, 128
  a passing segment traversed: 60, 52, 282
  a passing segment held by two: 60, 6, 9
  a node of capacity 2 held by two: 76, 56, 146
  a zone reserved: 64, 57, 165
  a zone waited for: 64, 52, 141
  a zone held by two: 64, 15, 42
  a hold-back zone reserved: 39, 32, 92
  a corridor reserved: 88, 81, 243
  parking entered: 70, 67, 336
  a request cancelled or a mission revoked: 34, 17, 77
  charging: 60, 27, 97
  a traffic wait: 0, 99, 295
  a stuck wait: 0, 58, 134
  a deadlock: 0, 94, 265
  a make-way move: 0, 85, 240
```

Seeds 100000 to 100099 beside the base column of the stage 1 review (600 runs on `07fbc29a`; waits, deadlocks and stuck
waits come from the 300 `ReservationController` runs; "orders delivered" there, missions concluded here), and the head
of Task 5 (the stage 1 review's head column):

| Measure, seeds 100000 to 100099 | base `07fbc29a` | Task 5 head | Task 13 | floor |
|---|---|---|---|---|
| runs that reach their end (of 600) | 600 | 364 | 514 | |
| arcs travelled (`agv.move_ended`) | 118,276 | 104,202 | 147,815 | |
| traffic waits (`ReservationController`) | 9,939 | 7,085 | 10,970 | >= 9,939: met |
| deadlocks resolved (`ReservationController`) | 3,263 | 1,899 | 3,331 | >= 3,263: met |
| stuck waits (`ReservationController`) | 610 | 299 | 516 | |
| orders delivered / missions concluded | 9,053 | 8,161 | 10,010 | |
| simulated time | 421,298 | 361,393 | 413,248 | |
| runs that fail `battery_depleted` | 0 | 172 | 18 (the undersized worlds only) | 0 outside them: met |
| runs that fail `deadlock` | 0 | 64 | 68 | |

Without the 9 `ReservationController` runs of the undersized worlds the floors still hold: 10,754 waits and 3,283
resolved deadlocks over the other 291. Over all 200 worlds, 21,642 waits and 6,192 resolved deadlocks under
`ReservationController`. The worlds are not the base's worlds: buffers, requests, one coordinator and the mapped
batteries change every run; more arcs and missions come from runs that are no longer cut short.

Liveness claim of the new layer (stage 1 review, point 6): every run of the gate returns, either at its end with every
open wait reported (`Monitor.final`: each open wait carries a stuck report or stands in an unresolved report; no review
timer and no pending claim of a moving vehicle left), or with a typed `RunFailure` whose deadlock the monitor confirmed
by its own reduction at the failure instant (`Monitor.at_failure`), or, in an undersized world, with `battery_depleted`.
Share of `ReservationController` runs that end in `deadlock`: under `StandardTrafficPolicy`, 68 of 300 in seeds 100000
to 100099 (159 of 600 in 100000 to 100199; every seed below 9930000 runs `StandardTrafficPolicy`); among seeds 9933000
to 9933299, which draw `WaitOnly` in one world of four, 209 of 618 runs under `StandardTrafficPolicy` and 240 of 282
under `WaitOnly`.

After fix round 1 (commits `08cfe5b2`, `7446ed5f`, `125e5af7`), both runs again on the tree of `125e5af7`: their outputs
are the ones above, line for line but the wall-clock times (88 s and 50 s; load average 3.9 at the start), exit status 0.
The fixes change no run of these worlds, so `N = 100` stands; no run fails `battery_depleted` outside the undersized
worlds, which are unchanged. Whole suite with coverage after the round: 7317 passed, 1 skipped, coverage 99.13 %,
147.91 s; `ruff check`, `ruff format --check` (493 files) and `ty check src` clean.

Later changes: Task 20's whole-run battery rule moved the hundred to 10,963 waits and 3,339 resolved deadlocks (`N = 100`
still); W63 (Task 20c) to 10,797 and 3,168, below the second floor, so `N = 103`: 11,071 waits and 3,263 resolved
deadlocks over seeds 100000 to 100102 (Evidence, Task 20, "After W63"); D1 and D2 to 10,631 and 3,098, so `N = 105`:
11,189 waits and 3,269 resolved deadlocks over seeds 100000 to 100104 (Evidence, Task 20, "After D1 and D2").

Before the round, whole suite with coverage (`uv run --all-extras pytest -n auto -p no:cacheprovider`, load average
2.5 at the start): 7317 passed, 1 skipped, 1 failed, coverage 99.13 %, 174.76 s; the failure,
`tests/execution/test_replay.py::test_digest_mismatch_is_unverified_not_hidden`, is one of the two replay tests known to
fail under parallel load, and the module passes alone (6 passed). `ruff check src tests benchmarks examples docs`,
`ruff format --check src tests benchmarks examples docs` (493 files) and `ty check src`: clean.

### Task 14

On the tree of the task's last commit (source of `bc689cb4`), on bigboss (Apple M4 Pro, 12 cores, CPython 3.14.3),
whole suite with coverage (`uv run --all-extras pytest -n auto -p no:cacheprovider`): 7279 passed, 1 skipped, coverage
99.06 %, 157.62 s. Without `test_legacy_coordinator.py` the same run gave 98.58 % (7230 passed); with the base's whole
`test_coordinator.py` kept as the legacy module, 99.07 % (one failure, `tests/execution/test_replay.py::
test_kpi_replication_replayed_at_full_is_verified`, one of the two replay tests known to fail under parallel load; the
module passes alone, 6 passed). `ruff check src tests`, `ruff format --check src tests benchmarks examples docs` (495
files) and `ty check src`: clean.

Fix round 1, on the tree of its commits (head `dd78f6da` with the fix `530b055d` and the record): whole suite with
coverage, 7301 passed, 1 skipped, coverage 99.04 %, 141.66 s; `ruff check src tests`, `ruff format --check src tests
benchmarks examples docs` (495 files) and `ty check src`: clean. The covering modules (`test_view.py`,
`test_stock_slots.py`, `test_coordinator.py`, `test_fleet.py`): 173 passed.

### Task 15

On the tree of the task's code commits (the last commit adds this record only), on bigboss (Apple M4 Pro, 12 cores,
CPython 3.14.3), whole suite with coverage (`uv run --all-extras pytest -n auto -p no:cacheprovider`): 7326 passed, 1
skipped, coverage 99.01 %, 142.32 s, no failure (the two replay tests known to fail under parallel load passed). A run
before `test_view.py::test_an_invalid_route_is_refused_by_the_energy_estimate_whatever_the_shape` was added (the
route-shape branches of `View._check_estimated`, which no test reached) gave 98.98 %, 7323 passed: the missed lines are
those of `FleetCoordinator` (`fleet.py`, 63 statements and branches missed, base 43 of the Task 14 run), `Warehouse`
(`warehouse.py` 93, 104, 109, 164) and the legacy builder (`builders.py` 282-284), all deleted by Task 18. `ruff check
src tests`, `ruff format --check src tests benchmarks examples docs` (495 files) and `ty check src`: clean. The
modules the task touched, run alone (`tests/layout`, `tests/intralogistics` without the execution tests, `tests/core/
test_public_api.py`): passed. The new `code:system`, fingerprint and vehicle-size pins were read in three processes
with `PYTHONHASHSEED` 0, 1 and 123 (and 77 for the vehicle-size pins): equal.

### Task 16

On the tree of the task's last commit, on bigboss (Apple M4 Pro, 12 cores, CPython 3.14.3), whole suite with coverage
(`uv run --all-extras pytest -n auto -p no:cacheprovider`): 7345 passed, 1 skipped, coverage 99.02 % (99.0179 %),
158.22 s. A run before it failed the two replay tests known to fail under parallel load
(`tests/execution/test_replay.py::test_kpi_replication_replayed_at_full_is_verified` and
`::test_no_compatible_worker_and_uncommitted_requests_fail_before_scheduling`), which then passed alone (6 passed), and
reached 98.9989 % without their lines. Without the three legacy modules the suite was at 98.78 %. `ruff check src tests
benchmarks examples`, `ruff format --check src tests benchmarks examples docs` (502 files) and `ty check src`: clean.
The TypeScript tests of `studio/packages/trace` (351) and `studio/packages/scene` (217) pass on the regenerated
`example_traffic` fixture. The new pins of `tests/layout/test_builders.py` were read in three processes with
`PYTHONHASHSEED` 0, 1 and 123: equal.

Every example runs (the plan's gate after Task 16): `intralogistics_simple.py`, `intralogistics_intermediate.py`,
`intralogistics_advanced.py`, `intralogistics_traffic.py`, `layout_intralogistics.py`, `building_an_agv_system.py` and
both models of `studio_recording.py` (the fleet trace checks and verifies); their pinned output is unchanged or listed
in "Task 16" above. `uv run python benchmarks/intralogistics.py --mode none --shifts 1 --repeat 1` (workload
`intralogistics-buffers-v1`, 20 AGVs, one warm-up): 1,017 orders (1,012 completed, 4 open, 1 short of stock), input
hash `5182d183816dbc8833ec7db03f7fad4d9b80396779abe2046df84cdb4d4ef26d`, trajectory hash
`4200de38fb5a807f155fec451517a91ffdea0794af018b9dada998332abe88f3`, 0.585 s, peak 45.0 MB; modes `bare`, `kpi`,
`digest` and `full` at 0.2 shifts give one trajectory hash and, where recorded, one digest. `benchmarks/large_fleet.py
--grid 12 --agvs 10 --until 300 --slice 60 --digest` exits 0 (11 requests, 10 concluded, `failures: none`); with
`--battery 1.0` it exits 1 at 12.3 s with `failures: battery_depleted 1` and the diagnosis (vehicle `V007`, the arc
`n009_005->n009_006`, cause `arc`).

### Task 17

On bigboss, the tree of the task's commit: `pnpm typecheck` clean; `pnpm test`: trace 353, playback 24, scene 255,
export 15, viewer 86, all passed; `pnpm test:browser` (macOS, Chromium, Firefox, WebKit): 96 passed. The map
baselines were regenerated in `mcr.microsoft.com/playwright:v1.64.0-noble` with `--platform linux/arm64` by the
script of `studio/browser/README-baselines.md`; the check run there passed 14 of 14 (the seven shots compared). Changed:
`corridor-symbol`, `corridor-select-agv` (buffers in place of warehouses, the selected vehicle's flow from `West/0` to
`East-In/0`), `advanced-symbol` (four buffers and the frame at 11600 s), `sprites-symbol` (Store and Dock as buffers),
`no-layout` (the corridor's entities in the fallback grid: four buffers and a coordinator in place of two
warehouses; orders were never placed there). Unchanged within the tolerance: `corridor-true` (its view, 26 to 66 m, holds no
facility and the same vehicles) and `production`. `tests/core/test_map_frame_fixtures.py` and
`tests/core/test_trace_fixtures.py` pass; `generate.py` regenerated into a temporary directory gives the committed
`generated/` fixtures (the expected documents byte-equal); `tests/fixtures/traces/frozen` unchanged. Whole suite with
coverage: 7349 passed, 1 skipped, 99.02 %, 157 s. `ruff check src tests benchmarks examples studio/bench`, `ruff format
--check src tests benchmarks examples docs studio/bench` and `ty check src`: clean.

Fix round 1: `pnpm typecheck` clean; `pnpm test`: trace 353, playback 24, scene 260, export 15, viewer 86, all
passed; `pnpm test:browser` (macOS): 96 passed. Baselines regenerated in the same container: 14 of 14 passed in the
check run; changed `corridor-select-agv` only (the arrow on `East-In`), the six others unchanged.
No Python file changed; `test_map_frame_fixtures.py` and `test_trace_fixtures.py`: 6 passed; whole suite with
coverage: 7350 passed, 1 skipped, 99.02 %, 165 s.

Bench (`studio/bench/glyphs.py` on `Buffer`, `Fleet`, `Coordinator`): `fleet100` records 300 s (100 vehicles, 24
buffers, 142 requests, 72 missions concluded, 35 vehicles waiting at the end), `lanes1000` 120 s (1,000 vehicles, 200
buffers, 6,000 requests, 5,100 concluded); both check and verify. The bench page, built with the scene's `vite`, served
by `serve.py` and opened by `run.mjs chromium '...?mode=performance'` (ANGLE Metal, not software), three runs each:
`fleet100` open about 2.0 s, scene p95 4.3 to 4.4 ms (projection 2.6), no error; `lanes1000` open about 0.64 s, scene
p95 19.9 to 23.9 ms (projection 8.1 to 8.7), no error. The 0.18.0 figures were 4.2 and 22.1 ms.

### Task 18

On bigboss (Apple M4 Pro, 12 cores, CPython 3.14.3), the tree of the task's commit: whole suite with coverage (`uv run
--all-extras pytest -n auto -p no:cacheprovider`): 7183 passed, 1 skipped, coverage 99.34 % (99.3378 %), 163 s. The two replay tests known to fail under load passed in
the run. `ruff check src tests benchmarks examples studio/bench`, `ruff format --check src tests benchmarks examples
docs studio/bench` (491 files) and `ty check src`: clean. `pnpm typecheck` clean; `pnpm test`: trace 354, playback 24,
scene 260, export 15, viewer 86, all passed; `pnpm test:browser` (macOS, Chromium, Firefox, WebKit): 96 passed (the
Linux map screenshots were not run: the frames changed only by keys the map does not read).
`tests/core/test_map_frame_fixtures.py` and `tests/core/test_trace_fixtures.py` pass on the regenerated fixtures.

The removal grep of the brief, run exactly as written in a directory extracted from `git archive` of the commit (the
worktree's untracked `__pycache__` files hold compiled copies of the deleted modules), prints nothing and exits 1. In
the worktree it prints only `Binary file ... __pycache__ ... matches` lines.

Overhead gate: the CI `bench` job's "Mode none" step, replicated in a private temp dir from a `git archive` of
`7b99ad1c` (whose `src/` and `benchmarks/` equal the final commit's: later amends touched tests and this record only),
CPython 3.14.3, `--warmup 1 --repeat 5 --processes 3`, head an editable install with `[all]`, released 0.12.0 with
the head's dependency versions, the stripped copy from `benchmarks/strip_debug.py`. Pass. Load 6.71 at the start (the
whole suite had just ended), 2.95 at the end.

```
| Interpreter | Workload | Base | Head | Base median (IQR) | Head median (IQR) | Ratio | Overhead | Limit | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| cpython 3.14.3 | jobshop10-u90-5k.json | simulatte 0.12.0 `none` | head `none` | 0.651 s (0.005) | 0.486 s (0.003) | 0.746 | -25.4% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u90-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.452 s (0.007) | 0.486 s (0.003) | 1.075 | +7.5% | +12.5% (10.5% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | simulatte 0.12.0 `none` | head `none` | 0.683 s (0.007) | 0.527 s (0.004) | 0.772 | -22.8% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.487 s (0.005) | 0.527 s (0.004) | 1.081 | +8.1% | +12.5% (10.5% + 2.0%) | pass |
```

Against the stage 2 result's final code (`e9fad9e0`: -27.1 %, -25.1 %; +6.9 %, +7.9 %) the figures are within a point
or two, at a higher load.

### Task 19

Documentation, both skills, `CLAUDE.md`, `README.md` and the changelog; no source change. On bigboss (CPython 3.14.3),
the tree of the task's commits: whole suite with coverage (`uv run --all-extras pytest -n auto -p no:cacheprovider`):
7188 passed, 1 skipped, coverage 99.34 %, 247 s (this task adds one test, below; Task 18's own figure was 7183 before its
fix round). `ruff check src tests
benchmarks examples`, `ruff format --check src tests benchmarks examples docs` (490 files; ruff formats the Python
blocks of the Markdown pages, so the two new guides, the tutorial and the other pages were formatted with `ruff format
docs`) and `ty check src`: clean. `uv run --all-extras zensical build --clean`: "No issues found"; `scripts/
check_docs_links.py`: all internal links resolve (59 pages). Every object of `docs/api/intralogistics.md` (86 `:::`
directives) renders.

`tests/test_docs_run_blocks.py` gains `test_the_run_blocks_of_the_fleet_layer_guides_execute`: the `{ .run }` blocks of
`docs/guides/pallets-and-missions.md` (3) and `docs/guides/decisions.md` (2) execute, with the number of blocks as an
escape guard, as `tests/layout/test_acceptance.py` does for the layout guide (8). The examples page still equals the four
examples (4 blocks).

The removal grep of Task 18, extended to `docs skills CLAUDE.md README.md` (run in the worktree, which has no compiled
copies there), prints nothing and exits 1. The changelog's migration table is the only page that names the removed
names; `CHANGELOG.md` is not among the grep's paths.

Places where the pages had to choose between the plan and the code: the plan's `docs/intralogistics/` pages are
redirects and needed no change; the plan's "event tables" of `docs/guides/events-and-traces.md` are one catalog table
there and the payload tables of `docs/tutorials/logging.md`, both rewritten; `docs/guides/experiments.md` already had the
failure kinds, instants and KPIs (stage 1), and gained the four kind names and the pointer to the decisions guide; the
Studio sprite picture of `docs/assets/studio-map-sprites.png` was regenerated with `node studio/harness/render.mjs`
(shot `sprites-symbol`) so that it shows buffers; the figures of the examples page (sample outputs of the intermediate,
advanced and traffic examples, the traffic example's four deadlocks) come from running the four examples on this tree;
the paragraph of the advanced example "under traffic control" (94 waits, 38 deadlocks, ...) described a 0.18.0 run that
no tree can reproduce now and was removed. The benchmark text of the intralogistics guide (kept searches, the 946-node and
2,562-node figures) describes 0.18.0's work and is kept as measured, with the name of the old dispatch strategy replaced
by a description.

### Task 20

The release gates of plan 1, on bigboss (Apple M4 Pro, 12 cores, CPython 3.14.3), on `2621453c` (the code of the
branch's end: `src/`, `tests/`, `benchmarks/` and `examples/` but the prose of `examples/intralogistics_traffic.py` equal
to W63's `0418a6a4`; the commits after it are documentation and this record). All pass.

- Whole suite with coverage, `uv run --all-extras pytest -n auto -p no:cacheprovider`, exit 0, load average 6.1 at the
  start (the PyPy lane was running beside it) and 9.1 at the end. The two load-sensitive tests of `test_replay.py`
  passed in the run.

```
TOTAL                                               26245    113   9108    119    99%
Coverage XML written to file coverage.xml
Required test coverage of 99% reached. Total coverage: 99.34%
=========== 7205 passed, 1 skipped, 36 warnings in 189.15s (0:03:09) ===========
```

- `ruff check src tests benchmarks examples`: "All checks passed!". `ruff format --check src tests benchmarks examples
  docs`: "490 files already formatted". `ty check src`: "All checks passed!".
- `uv run --all-extras zensical build --clean`: "No issues found", "Build finished in 2.06s".
- In `studio/`: `pnpm typecheck` clean; `pnpm test`: trace 354, playback 24, scene 260, export 15, viewer 86, all
  passed. `pnpm test:browser` (macOS; Chromium, Firefox, WebKit): 96 passed (1.7 min). The Linux baseline comparison in
  the Playwright container, as Task 17 ran it (`mcr.microsoft.com/playwright:v1.64.0-noble`, `--platform linux/arm64`,
  the script of `studio/browser/README-baselines.md` without `--update-snapshots` and with the committed snapshots
  copied in, the repository mounted read-only): `pnpm exec playwright test map.spec.ts --project chromium`, 14 passed;
  the seven map shots compared against their baselines (none skipped).
- Overhead gate: the CI `bench` job's "Mode none" step, replicated in a private temp dir from a `git archive` of
  `2621453c`, CPython 3.14.3, `--warmup 1 --repeat 5 --processes 3`, head an editable install with `[all]`, released
  0.12.0 with the head's dependency versions, the stripped copy from `benchmarks/strip_debug.py`, the CI budgets and
  noise bands. Pass, exit 0. Run alone, load average 1.9 at the start and 2.0 at the end.

```
| Interpreter | Workload | Base | Head | Base median (IQR) | Head median (IQR) | Ratio | Overhead | Limit | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| cpython 3.14.3 | jobshop10-u90-5k.json | simulatte 0.12.0 `none` | head `none` | 0.650 s (0.007) | 0.490 s (0.005) | 0.753 | -24.7% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u90-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.453 s (0.004) | 0.490 s (0.005) | 1.081 | +8.1% | +12.5% (10.5% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | simulatte 0.12.0 `none` | head `none` | 0.685 s (0.008) | 0.529 s (0.007) | 0.771 | -22.9% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.486 s (0.004) | 0.529 s (0.007) | 1.087 | +8.7% | +12.5% (10.5% + 2.0%) | pass |
```

Beside the earlier figures (overhead against released 0.12.0, u90 and u95; against the stripped copy, u90 and u95):

| Measured | Commit | Released | Stripped | Load at the start |
|---|---|---|---|---|
| After Task 2 (stage 1 result) | `19e6b4a4` | -27.3 %, -25.3 % | +6.9 %, +7.1 % | 3.57 |
| Stage 2 result, final code | `e9fad9e0` | -27.1 %, -25.1 % | +6.9 %, +7.9 % | 2.84 |
| Task 18 | `7b99ad1c` | -25.4 %, -22.8 % | +7.5 %, +8.1 % | 6.71 |
| Task 20 | `2621453c` | -24.7 %, -22.9 % | +8.1 %, +8.7 % | 1.9 |

Against the stripped copy the head is 1.2 and 1.6 points above Task 2's figure and 4.4 and 3.8 points inside the
limit of 12.5 %; against the released 0.12.0 it is 22.9 % or more faster. The head's medians (0.490 and 0.529 s) are
0.013 and 0.010 s above Task 2's (0.477 and 0.519 s) and within 0.004 s of Task 18's.

### After the investigation of the deadlock share

The overhead gate again after D1, D2 and the W65 leftovers, on `6327f1f6` (its `src/` is that of `c28c8a2c`), by the
method of Task 20: the CI `bench` job's "Mode none" step in a private temp dir from a `git archive` of `6327f1f6`,
CPython 3.14.3, `--warmup 1 --repeat 5 --processes 3`, head an editable install with `[all]`, released 0.12.0 with the
head's dependency versions, the stripped copy from `benchmarks/strip_debug.py`, the CI budgets and noise bands. Pass,
exit 0. Started when the one-minute load fell to 3 or below: 2.79 at the start, 3.72 at the end. The machine was not
idle: two processes of another checkout (an investigation of world 9930742, running for hours) held one core each
throughout, and a Time Machine backup ran beside them; nothing else of this work ran.

```
| Interpreter | Workload | Base | Head | Base median (IQR) | Head median (IQR) | Ratio | Overhead | Limit | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| cpython 3.14.3 | jobshop10-u90-5k.json | simulatte 0.12.0 `none` | head `none` | 0.671 s (0.007) | 0.506 s (0.007) | 0.754 | -24.6% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u90-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.465 s (0.004) | 0.506 s (0.007) | 1.088 | +8.8% | +12.5% (10.5% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | simulatte 0.12.0 `none` | head `none` | 0.717 s (0.012) | 0.556 s (0.005) | 0.776 | -22.4% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.512 s (0.005) | 0.556 s (0.005) | 1.087 | +8.7% | +12.5% (10.5% + 2.0%) | pass |
```

Beside the earlier figures (overhead against released 0.12.0, u90 and u95; against the stripped copy, u90 and u95):

| Measured | Commit | Released | Stripped | Load at the start |
|---|---|---|---|---|
| After Task 2 (stage 1 result) | `19e6b4a4` | -27.3 %, -25.3 % | +6.9 %, +7.1 % | 3.57 |
| Stage 2 result, final code | `e9fad9e0` | -27.1 %, -25.1 % | +6.9 %, +7.9 % | 2.84 |
| Task 18 | `7b99ad1c` | -25.4 %, -22.8 % | +7.5 %, +8.1 % | 6.71 |
| Task 20 | `2621453c` | -24.7 %, -22.9 % | +8.1 %, +8.7 % | 1.9 |
| After D1 and D2 | `6327f1f6` | -24.6 %, -22.4 % | +8.8 %, +8.7 % | 2.79 |

Against the stripped copy the head is 0.7 and 0.0 points above Task 20's figure and 3.7 and 3.8 points inside the limit
of 12.5 %. All six medians, of the bases and of the head alike, are 0.012 to 0.032 s above Task 20's, which fits the
busier machine; the ratios moved by at most 0.007. The commits since Task 20 change `src/` only under
`src/simulatte/intralogistics/`, which this job-shop workload does not run.

## Benchmark

### Task 20: `benchmarks/large_fleet.py`, the 8-hour target run

The target run of the route-search acceptance (`specs/research/2026-11-27-route-search-reuse-acceptance.md`, "The
target": defaults 50 x 50, 100 AGVs, rate 11, `cross_every` 1, seed 1; reservation control, the default router), with
the same arguments, from the tree root of `2621453c` (the code of the branch's end, see Gates, Task 20), alone on
bigboss (Apple M4 Pro, 12 cores, CPython 3.14.3; nothing else of this work running; one user process, a terminal hook,
used most of one other core throughout):

```
.venv/bin/python -u benchmarks/large_fleet.py --until 28800 --slice 3600 --digest
```

The record was made on strangelove and has no figure for bigboss, so 0.18.0 (`v0.18.0`, a `git archive` of the tag in a
private temp dir, `uv sync --frozen`, CPython 3.14.3) was run with the same command on bigboss right after, alone: it
gives the record's run exactly (2,515,080 events, fingerprint `cf6f8d6e...`, the record's counts at every slice).

| | Record (strangelove, `dfd4bfd`) | 0.18.0 on bigboss | Head on bigboss (`2621453c`) |
|---|---|---|---|
| wall time | 543.6 s (and 541.8 s) | **304.9 s** | **968.8 s** (3.18 times 0.18.0's) |
| wall s per simulated hour, by hour | 67.8, 65.2, 69.7, 63.7, 72.1, 69.0, 66.6, 69.5 | 38.3, 36.3, 39.6, 35.6, 40.4, 38.7, 37.1, 38.9 | 116.7, 119.4, 111.0, 122.5, 131.3, 131.5, 111.7, 124.7 |
| load before / after | 0.89 / 1.17 | 1.37 / 1.47 | 1.80 / 1.56 |
| completed | yes, exit 0 | yes, exit 0 | yes, exit 0, `failures: none` |
| events | 2,515,080 | 2,515,080 | 2,651,590 |
| submitted, completed | 8,765, 8,718 | 8,765, 8,718 | 8,765, 8,715 (missions concluded) |
| pending queue at the end of every slice | 0 | 0 | 0 |
| traffic waits, stuck waits | 27,184, 18 | 27,184, 18 | 25,258, 12 |
| deadlocks (per simulated minute), make-way moves | 154 (0.321), 1,585 | 154 (0.321), 1,585 | 68 (0.142), 1,620 |
| unresolved deadlocks | 0 | 0 | 0 (a run failure would end the run) |
| AGVs stranded | 0 | 0 | none possible (an empty battery fails the run, W8; none did) |
| largest number of waits open at once | 22 | 22 | 21 |
| fleet utilization | 0.730 | 0.730 | 0.748 |
| peak resident memory (the runner's) | 141 MB (138) | 159 MB | 170 MB (`/usr/bin/time -l`: 178 MB, 167 MB for 0.18.0) |
| fingerprint | `cf6f8d6e...` | `cf6f8d6e...` | `de6d0fc8406756b0ef81eeefda60bcd5b4a64e559c14b04bb3f0248695c64b3e` |

The world stays valid over the whole run on the new layer: every request opened is served (8,715 concluded, 50 in the
system at the end, the pending queue empty at every slice), no run failure, no unresolved deadlock, fewer deadlocks
and waits than 0.18.0, and the largest number of open waits is the record's within one. The fingerprint differs from
0.18.0's, as expected of the new layer (buffers, missions, the stock slots). **The run is slower: 968.8 s against
304.9 s for 0.18.0 on the same machine (3.18 times), and above the 600 s of the design's target on the workstation,
which 0.18.0 meets there.** The wall time per simulated hour shows no trend (111.0 to 131.5 s).

**Profile** (the record's method: the first simulated hour, `--until 3600 --slice 3600 --profile FILE`, without
`--digest`, alone, load 1.58 before): 439.8 s profiled for the hour (116.7 s unprofiled, the same 3.8 ratio as the
record's), the same 301,612 events and counts as the unprofiled hour; total own time 429.8 s. Cumulative shares of it:

| part | calls | cumulative s | share | the record's hour (0.18.0, strangelove) |
|---|---|---|---|---|
| the standard idle search, `travel.standard_target` | 3,005 | 398.6 | 92.7 % | 1,297 calls, 69.7 % |
|    from `View.standard_target` (rest slot and the coordinator's stay check) | 2,654 | 371.7 | 86.5 % | |
|       the stock rest slot `StayInPlace`, moving vehicles off service nodes (`_off_service_node`) | 2,508 | 343.7 | 80.0 % | |
|       the coordinator's `_stays_on_service_node` | 146 | 28.6 | 6.7 % | |
|    from the coordinator's `make_way` | 351 | 26.9 | 6.3 % | |
|    pass 2's closure `passes` (candidates examined) | 3,893,322 | 259.1 | 60.3 % | 401,248, 21.2 % |
|    travel executor `_check_route` (all callers) | 3,896,781 | 137.7 | 32.0 % | 404,727, 11.2 % |
| `router.route`, all callers | 6,973,445 | 91.5 | 21.3 % | 2,991,440, 36.0 % |
| **the stock dispatch slot `NearestIdle.decide`** | 8,215 | **2.0** | **0.5 %** | `NearestIdleStrategy.select`, 1,061 calls, 1.1 % |
|    of which its route queries, `View.route_cost` | 65,608 | 1.8 | 0.4 % | |
| the stock charging slot `ThresholdThenFull.decide` | 4,315 | 0.6 | 0.1 % | |

The stock dispatch slots' route queries per open request and idle vehicle at every question (stage 2 result, "Left
open") are 65,608 queries and 1.8 s, 0.4 % of the profiled hour: they do not explain the slower run. The idle search
does: it runs 3,005 times in the hour against 1,297 (2.3 times), and examines 1,296 candidates per search on average
against 309 (3,893,322 examined against 401,248, 9.7 times), most of it for the rest moves of `StayInPlace` that take a
vehicle off a service node (2,508 searches, 80 % of the profile). Why a search examines more candidates on the new
layer was not investigated further; no change is made in this plan (brief of Task 20). Logs and the profile:
`/tmp/t20d/lf/` on bigboss (not kept).

**After the fix of I1 (review of plan 1, parts (a) and (b), `d7f8cf74`).** The same 8-hour run, `.venv/bin/python -u
benchmarks/large_fleet.py --until 28800 --slice 3600 --digest`, on bigboss, alone (load 1.66 before, 2.47 after), on
the code of `bebfcb89`: **252.4 s** (252.37 s by the runner, 253.60 s by `/usr/bin/time`), against 968.8 s before the
fix and 304.9 s for 0.18.0 on the same machine, and below the design's 600 s target. Wall seconds per simulated hour:
32.1, 30.5, 31.7, 30.5, 32.4, 32.2, 30.5, 32.5. The other figures are those above: 8,765 submitted and 8,715
concluded, pending queue 0 at every slice, 25,258 waits, 12 stuck waits, 68 deadlocks, 1,620 make-way moves, at most
21 open waits, `failures: none`, peak resident memory 174 MB (`/usr/bin/time -l`: 183 MB), and the fingerprint is
unchanged: `de6d0fc8406756b0ef81eeefda60bcd5b4a64e559c14b04bb3f0248695c64b3e` (`5dc26b2974ef5d8d...` at 3,600 s, as
before). One figure differs: 2,650,988 events against 2,651,590 (602 fewer; 301,558 against 301,612 in the first
hour). The fingerprint and every count of the run are equal, so the events missing are outside the digest; which
events they are, and which commit between `2621453c` and `bebfcb89` removed them, was not traced.

### After the investigation of the deadlock share

The same 8-hour run on `6327f1f6` (its `src/` is that of `c28c8a2c`: D1, D2 and the W65 leftovers; the working tree
differed only by this record), `.venv/bin/python -u benchmarks/large_fleet.py --until 28800 --slice 3600 --digest`
under `/usr/bin/time -l`, on bigboss, CPython 3.14.3. Started when the one-minute load fell to 3 or below: 2.79 before,
3.58 after (the runner's own reading at its start: 2.97). As for the overhead gate above, two processes of another
checkout held one core each throughout and a Time Machine backup ran; nothing else of this work ran.

| | 0.18.0 on bigboss | Head, `2621453c` | Head after I1, `bebfcb89` | Head after D1 and D2, `6327f1f6` |
|---|---|---|---|---|
| wall time | 304.9 s | 968.8 s | 252.4 s | **268.0 s** (267.99 s by the runner, 269.28 s by `/usr/bin/time`) |
| wall s per simulated hour, by hour | 38.3 to 40.4 | 111.0 to 131.5 | 30.5 to 32.5 | 34.0, 32.6, 34.8, 32.2, 34.3, 33.5, 32.3, 34.3 |
| load before / after | 1.37 / 1.47 | 1.80 / 1.56 | 1.66 / 2.47 | 2.79 / 3.58 |
| completed | yes, exit 0 | yes, exit 0, `failures: none` | yes, exit 0, `failures: none` | yes, exit 0, `failures: none` |
| events | 2,515,080 | 2,651,590 | 2,650,988 | 2,650,988 |
| submitted, completed | 8,765, 8,718 | 8,765, 8,715 | 8,765, 8,715 | 8,765, 8,715 |
| pending queue at the end of every slice | 0 | 0 | 0 | 0 |
| traffic waits, stuck waits | 27,184, 18 | 25,258, 12 | 25,258, 12 | 25,258, 12 |
| deadlocks (per simulated minute), make-way moves | 154 (0.321), 1,585 | 68 (0.142), 1,620 | 68 (0.142), 1,620 | 68 (0.142), 1,620 |
| unresolved deadlocks | 0 | 0 | 0 | 0 |
| largest number of waits open at once | 22 | 21 | 21 | 21 |
| fleet utilization | 0.730 | 0.748 | 0.748 | 0.748 |
| peak resident memory (the runner's; `/usr/bin/time -l`) | 159 MB; 167 MB | 170 MB; 178 MB | 174 MB; 183 MB | 168 MB; 176 MB |
| fingerprint | `cf6f8d6e...` | `de6d0fc8...` | `de6d0fc8...` | `9273089ee9f28aac31542ff4bba670e7102f89137a5ea43333f16494d4447e7d` |

The fingerprint changed, as expected: D1, D2 and the W65 fields (the station's `swap_pool`, the `mode` of the charging
events) changed what the digest covers, as they moved the fingerprints of the tests ("After the investigation of the
deadlock share" under "Changed expectations"). At 3,600 s it is `57a290ff04954098...` (`5dc26b2974ef5d8d...` before).
Every count of the run is equal to the run after I1, events included (301,558 in the first hour, as there); that no decision changed by D1 or
D2 occurs in this world is read from the equal counts and was not traced. The wall time is 15.6 s (6 %) above the run after I1, with a busier machine (load 2.79 against 1.66 at the
start, and two other processes running), and stays below 0.18.0's 304.9 s and the design's 600 s target. Log:
`/tmp/gates2.FslU/bench.log` on bigboss (not kept).

## Design questions decided by plan 1

The report of the plan's author is not in the repository; the questions are collected from the decisions of the
design's §4 that name plan 1 (taken while the plans were written, or built by plan 1), from the rulings of the stage 1
and stage 2 result notes (`specs/research/2026-12-02-warehouse-stage-1-result.md` and `-stage-2-result.md`, "Decisions
the plans did not fix", numbered as there; P1 to P5 are the stage 2 note's), and from the controller rulings of stage 3
recorded above and in the stage's ledger. Rulings about method only are left out: stage 1 rulings 1, 7 and 9, stage 2
P1, P3 to P5, 22 and 30, and the stage 3 rulings on the order of work and the coverage floor. Status: **Davide** where
he confirmed or ruled it (with the date); **awaiting** where it awaited his confirmation (every such row was confirmed as a whole on 2026-12-05, and says so; the inline notes "for Davide's confirmation" above are confirmed by the same blanket confirmation) (**flagged** where the record
asked for it in so many words); **open** where it waits for his ruling and nothing was decided.

| # | Source | Question | Decision | Status |
|---|---|---|---|---|
| 1 | W33 (Task 6) | Two meanings of `Wait` | The traffic module's `Wait` is `TrafficWait`; `Wait` is the decision of a slot | confirmed 2026-12-05 (blanket confirmation) |
| 2 | W34 (Task 6) | How a policy leaves an idle blocker alone | `make_way_target` may answer `StayIdle()`; `WaitOnly` does | confirmed 2026-12-05 (blanket confirmation) |
| 3 | W35 (Tasks 2, 10) | The stalled bound | Hard caps: `Environment.settle_limit` 1,000 passes per instant, `Coordinator(max_round_decisions=10_000)` items per round; beyond either, `RunFailure(stalled)` | confirmed 2026-12-05 (blanket confirmation) |
| 4 | W40 (Task 10) | Whether transport requests are recorded | `request.opened`, `request.closed` and the coordinator's `requests` field | confirmed 2026-12-05 (blanket confirmation) |
| 5 | W41 (Task 9) | A vehicle type without a battery | `AGVType(battery_capacity=None)`: nothing drains, `charge` refused `no_battery` | confirmed 2026-12-05 (blanket confirmation) |
| 6 | W42 (Task 9) | A validated travel that finds no route | `ValueError` naming the router, not a `RunFailure` | confirmed 2026-12-05 (blanket confirmation) |
| 7 | W43 (Task 6) | Where the bound on give-ups lives | `StandardTrafficPolicy(max_give_ups=3, retry_after=1.0)` replaces `max_traffic_requeues` | confirmed 2026-12-05 (blanket confirmation) |
| 8 | W46 (built by Tasks 8, 9) | Services in phases | `Holder.service()` returns a `Service` in phases, with an optional exclusive lock | Davide, 2026-12-02 |
| 9 | W47 (Task 9) | Work given to a vehicle on a rest or make-way move | The move is interrupted at `stop_node`, its parking reservation released | Davide, 2026-12-02 |
| 10 | W48 (Task 9) | A charge at a full station; when a place is free | A first-in-first-out request queue; a place held until the vehicle leaves the node | Davide, 2026-12-02 |
| 11 | W49 (Tasks 9, 10) | Extension points for a layer above | `Fleet(rules=)`, the coordinator's `before_round`, `apply`, `inputs`; triggers of any `StrEnum` | Davide, 2026-12-02 |
| 12 | W53 (Global Constraints) | Sums equal on every interpreter | `math.fsum`, never the built-in `sum` of floats | Davide, 2026-12-02 (ruled) |
| 13 | W54 (Task 11) | Charges the stock slots may answer | Only for an idle or ready vehicle below `until`; the station of least cost whose energy the level covers | Davide, 2026-12-02 |
| 14 | W56 (Task 9) | Which nodes are service nodes | Every holder's service nodes and the fleet's stations' nodes | confirmed 2026-12-05 (blanket confirmation) |
| 15 | W58 (built by Task 3) | What experiments keep of a failed replication | Kind, failure instant and KPIs up to it; out of every mean | confirmed 2026-12-05 (blanket confirmation) |
| 16 | W60 (stage 1 review, Open 1) | The default speed profile and an undersized battery | It keeps slowing a vehicle with its level; a drain beyond the level, or a start at rest at 0 or short of the next arc, fails the run | Davide, 2026-12-03 (ruled) |
| 17 | W61 (stage 1 review, Open 2) | A vehicle in a give-up's retry delay | It may be made way; its delay keeps running | Davide, 2026-12-03 (ruled) |
| 18 | W62 (stage 2, ruling 26) | A vehicle queued at a full station | Only moved off a service node by the rest slot, never sent to park | Davide, 2026-12-03 |
| 19 | Stage 1, ruling 2 | Whether the travel host lists the vehicles | No: the executor does not need them | confirmed 2026-12-05 (blanket confirmation) |
| 20 | Stage 1, ruling 3 | A `Diagnosis` that serialises only with a subscriber | Every field validated at construction; describe errors go to `detail["describe_errors"]` | confirmed 2026-12-05 (blanket confirmation) |
| 21 | Stage 1, ruling 4 | How the driver hands a failure to the child | `Control.failure_report`; a failure raised during the build reads `kpis: None` | confirmed 2026-12-05 (blanket confirmation) |
| 22 | Stage 1, ruling 5 (R1) | What a failed run does after its failure | It stops: no further event, `run.failed` once, `Environment.failure` read-only | confirmed 2026-12-05 (blanket confirmation) |
| 23 | Stage 1, ruling 6 (R2) | Cleanup code after a failure | `finally` blocks do nothing when `env.failure` is set; no library code catches `RunFailure` | confirmed 2026-12-05 (blanket confirmation) |
| 24 | Stage 1, ruling 8 | When `TRAFFIC_WAIT` ends | In the controller, right after `traffic.wait_ended`; the executor as fallback | confirmed 2026-12-05 (blanket confirmation) |
| 25 | Stage 1, ruling 10 | `departed`, the log component, a failure after `run` | `departed` for every node left, the goal included; `TravelExecutor(host, *, component=None)`; `Environment.run` raises a reported failure | confirmed 2026-12-05 (blanket confirmation) |
| 26 | Stage 1, ruling 11 | The state of the vehicle that completes an unresolved deadlock | Left in its travel state (zero duration) | confirmed 2026-12-05 (blanket confirmation) |
| 27 | Stage 1 review, follow-up | The default of `build_simple_system` | Battery 100 with `ThresholdThenFull(threshold=0.6)`, `NearestIdle`, `StayInPlace` | confirmed 2026-12-05 (blanket confirmation) |
| 28 | Stage 2, P2 | Who may write a pallet's request | `Pallet._request`, private, written by the coordinator | confirmed 2026-12-05 (blanket confirmation) |
| 29 | Stage 2, ruling 6 | A pick-up's physical event | `Position._take(agv)` moves the pallet onto the vehicle in one step; `position.released` before `pallet.moved` | confirmed 2026-12-05 (blanket confirmation) |
| 30 | Stage 2, ruling 7 | The pallet book | Pallets held by weak reference | confirmed 2026-12-05 (blanket confirmation) |
| 31 | Stage 2, ruling 8 | `InvalidDecision` through SimPy's re-raise | `slot` carried in `args` | confirmed 2026-12-05 (blanket confirmation) |
| 32 | Stage 2, ruling 9 | The fleet's layout check | Private at first; public `Layout.validate_fleet` since Task 18 | confirmed 2026-12-05 (blanket confirmation) |
| 33 | Stage 2, ruling 10 | Which rule a replacement asks | `rules.check_replace`, not `check_revoke` | confirmed 2026-12-05 (blanket confirmation) |
| 34 | Stage 2, ruling 11 | The touch of `charging.ended` | None (kept until Task 18 for the old coordinator); settled by W65: `charging.ended` is only the end of a charge at a place, with no delta and no place freed | Davide, 2026-12-04 (W65) |
| 35 | Stage 2, ruling 12 | Events of a revocation | `mission.revoked` and no `mission.state_changed` | confirmed 2026-12-05 (blanket confirmation) |
| 36 | Stage 2, ruling 13 | `send` to another fleet's area or station; a station as a target | Refused `unknown_station`; a station named by `send` stands for its node; a purpose outside the three raises `ValueError` | confirmed 2026-12-05 (blanket confirmation) |
| 37 | Stage 2, ruling 14 | What the fleet reads of its executor | Public queries (`busy`, `moving`, `charging`, `waiting_to_charge`, `delayed`) and notifications; a move pre-empted before its process ran does not travel | confirmed 2026-12-05 (blanket confirmation) |
| 38 | Stage 2, ruling 15 | A mission revoked before the interrupted move comes to rest; a move's give-up | The mission never starts; a move's give-up keeps no retry delay | confirmed 2026-12-05 (blanket confirmation) |
| 39 | Stage 2, ruling 16 | The SimPy floor | `simpy>=4.1.2` | confirmed 2026-12-05 (blanket confirmation) |
| 40 | Stage 2, ruling 17 | A round after an exception from `apply` | `_in_round` reset in a `finally` | confirmed 2026-12-05 (blanket confirmation) |
| 41 | Stage 2, ruling 18 | The life of a transport request | Closed by an `Assign` for good; `remove_pallet` refuses a pallet with an open request; `request_mismatch` in the round | confirmed 2026-12-05 (blanket confirmation) |
| 42 | Stage 2, ruling 19 | Private crossings of the coordinator | It writes `pallet._request` and imports `control._register_coordinator` | confirmed 2026-12-05 (blanket confirmation) |
| 43 | Stage 2, ruling 20 | Coordinator details | Built before activation; `max_round_decisions` counts `Wait`; a make-way target on a parking node is sent as that area | confirmed 2026-12-05 (blanket confirmation) |
| 44 | Stage 2, ruling 21 | The view's queries and the dispatch slots | The view gains `busy`, `charging`, `standard_target`, `on_service_node`; dispatch skips a request without a loaded route; `EnergyAware`'s nearest station by route cost | confirmed 2026-12-05 (blanket confirmation) |
| 45 | Stage 2, ruling 23 | Who moves a charged vehicle off its station; rest slots without a target | The rest slots, under any controller; they examine every vehicle that must move, listen to `VEHICLE_IDLE` and `PLACE_FREED`, and answer `Wait(now + retry_after)` while a vehicle makes progress; a vehicle with no target stays (the "no target" exception) | confirmed 2026-12-05 (blanket confirmation) (superseded by W68 on 2026-12-05) |
| 46 | Stage 2, ruling 24 | A revoke of a ready vehicle's head mission | Raises `VEHICLE_IDLE` or `VEHICLE_READY` | confirmed 2026-12-05 (blanket confirmation) |
| 47 | Stage 2, ruling 25 | Where service events are emitted | `Holder._begin_service` and `_end_service`, with `deltas=` | confirmed 2026-12-05 (blanket confirmation) |
| 48 | Stage 2, ruling 27 | `send` to a bare node that is a parking node | A send to that area (reservation, `parking_full`) | confirmed 2026-12-05 (blanket confirmation) |
| 49 | Stage 2, ruling 28 | Retries and rest targets | One pending timer per slot, the earliest; `NearestParking` names no area on a node its vehicle may not rest on; `View.standard_target` excludes parking nodes that are service nodes | confirmed 2026-12-05 (blanket confirmation) |
| 50 | Stage 2, ruling 29 | What W61 leaves open | `send(..., "rest")` still refuses a vehicle in its delay; the delay runs during the move; a charge clears it; the `CHARGING_WAIT` exception whatever the queue | confirmed 2026-12-05 (blanket confirmation) |
| 51 | Plan 1c, B1 | `battery_depleted` in the random worlds | Zero outside the undersized worlds, with a stated margin; Davide notified with the figures if it cannot be reached | Davide, 2026-12-04 (stage 3 ruling 1) |
| 52 | Plan 1c, B2 | 0.18.0 bundles and traces with a warehouse | The Python reader of 0.19.0 refuses them naming the kind (`TraceCorrupted` for a trace); Studio's reader opens them | Davide, 2026-12-04 (stage 3 ruling 1) |
| 53 | Plan 1c, item 27 | The slot a swap frees | Reported by `charging.left` after `charging.ended`; superseded by W65, which removes the swap | Davide, 2026-12-04 (W65) |
| 54 | Task 13, fix round 1 of part 1 | A vehicle whose rest move came back at this instant, on a service node | `stay_on_service_node` does not fail it at that instant; `View.move_returned` tells it | Davide, 2026-12-04 (stage 3 ruling 2) |
| 55 | Task 13, part 4 (`7de6fc5c`, `11ae8dc2`) | When a make-way chain ends | When the vehicle starts a mission or is idle where it blocks no wait and may stay, off a service node; meanwhile its nodes are no rest target | Davide, 2026-12-04 (stage 3 ruling 3) |
| 56 | Task 13, part 4 | The "no target" exception under the chain rule | A vehicle may stay on a service node while a free rest node exists, when that node is one it made way from | Davide, 2026-12-04 (stage 3 ruling 3) |
| 57 | Task 13, part 4 | Whether the chain is public | `View.made_way_from(agv)` (26 queries) | Davide, 2026-12-04 (stage 3 ruling 3) |
| 58 | Task 13, part 4, fix rounds 1 to 3 | An emptied battery under a router by time | Fails `battery_depleted` when a decision looks at the vehicle's route, whatever the router; a vehicle at 0 on its fleet's station node fails a request to move it, and a route query about it answers no route | Davide, 2026-12-04 (stage 3 ruling 4) |
| 59 | Task 13, part 4 (`d55932b1`) | The standard search for a step aside without a target | Leaves out a node from which the router finds no route to the goal (recorded as a plain correction of spec §7.9) | confirmed 2026-12-05 (blanket confirmation) |
| 60 | Task 13, part 4 (`08cfe5b2`) | A move of a vehicle whose next travel is decided | No make-way or rest target from which its next goal has no route (`MissionExecutor.reaches_next`) | Davide, 2026-12-04 (stage 3 ruling 3) |
| 61 | Task 14 | When a pallet changes hands | At the end of the pick-up and of the drop-off services (W46), so it moves across instants against 0.18.0 | Davide, 2026-12-04 (stage 3 ruling 6) |
| 62 | Tasks 14, 15 | A route cost that is negative, NaN or infinite | `View.route_cost` passes it on; the stock slots refuse negative and NaN, and read infinite as no route | confirmed 2026-12-05 (blanket confirmation) |
| 63 | Task 17 | 0.18.0 `warehouse` and `order` entities on a map | Neither drawn nor picked; other unknown kinds keep their glyph | confirmed 2026-12-05 (blanket confirmation) |
| 64 | Task 20 (finding 2) | A random world whose fleet cannot reach a charger everywhere | A battery capacity for the whole run (`charge_unreachable`) | confirmed 2026-12-05 (blanket confirmation) |
| 65 | Task 17, review Minor 2 | Transport requests no vehicle has taken, in the Overview | W64: one line per open request of the coordinator's recorded `requests` in the Goods section, in natural order of id; none for a trace without a coordinator (built in `8dc454bf`) | Davide, 2026-12-04 (W64) |
| 66 | Task 18, review Minors 2 and 3 | `swap` on the old slot protocol, and the two meanings of `charging.ended` | W65: `swap` dropped with the slot protocol; `charging.ended` is only the end of a charge at a place, no place freed; `swap_pool` (always null) and `mode` kept for digest stability while I5 is open (Changed expectations, After the review of plan 1) | Davide, 2026-12-04 (W65) |
| 67 | Task 20 (finding 1) | The 100381 livelock of rest moves given up in a deadlock | W63: the give-ups of a vehicle's rest and make-way moves count against the traffic policy's `max_give_ups`, reset when a move or a mission of that vehicle completes; past the bound the deadlock stands and the run fails with `RunFailure(deadlock)`; the bound stays in the policy (W43). Built at Task 20c (Changed expectations, Task 20c) | Davide, 2026-12-03 (W63) |

Counts: 67 questions; 23 confirmed or ruled by Davide (W46 to W49, W53, W54 on 2026-12-02; W60 to W63 on 2026-12-03;
on 2026-12-04, his "All ok for me" on the stage 3 result, the controller rulings 1, 2, 3, 4 and 6 of its "Decisions
taken that the plans did not fix" (rows 51, 52, 54 to 58, 60 and 61), and W64 and W65 (rows 65, 66, and 53, which W65
supersedes), and row 34, which W65 settles); 44 were awaiting his confirmation, none flagged; none open. On 2026-12-05 he confirmed those 44 as a whole (blanket confirmation): none awaits him.
