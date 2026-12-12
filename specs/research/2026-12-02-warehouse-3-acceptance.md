# Warehouse release, plan 3: acceptance record

## Result

Plan 3, the plant layer (Tasks 33 to 50 in three parts), is accepted on the code of `f592cf7d`, the head of stage 5c
after the fix wave of its final review. Task 50 completed this record on 2026-12-07 and changed no code: it ran the
release gates, corrected the companion and the design where the building had contradicted them, and filled Evidence
and Decisions. The one check it found failing beside the gates, the format of three Markdown files that CI checks,
was fixed after it by `c63a0d1a`, which changes those three files only (the first item of the list at the end of this
section).

- **What is built.** `simulatte.intralogistics.plant`: the configuration with its validation, the sizer in exact
  fractions, the geometry and the generated network with two-lane backbones, lane zones and aisle zones, `build_plant`
  with its preflight, production, the plant's round with its view, slots and rules, staging columns, commitment, the
  yard and admission, the management modes, charging in the plant, the canonical demand trace with its replay, the KPI
  collectors with `attach_kpis`, the failures with their diagnoses and their reporting in experiments, and the guide,
  example, API pages, skills and changelog. The built-in demand generator and the named reference policies are plan
  4's.
- **The gate of design §11, row 3.** SR-01 runs to its horizon with the test policies and `PlantInvariants` after
  every event, and its first order matches the chronology derived by hand before any plant code existed: 171 events at
  their instants (largest difference 3.6e-12 s against a tolerance of 1e-9), their order within each instant, the
  missions, the counts and order 1's KPIs, with no difference to explain ("After Task 47"). SR-02 charges as §16.2
  says, and SR-03A runs to 3600 under `WaitOnly` and completes seven of its ten orders, after the rulings W72 (rack
  aisles as zones) and W77 (one active mission per aisle in the policies).
- **Determinism and demand.** The digests of SR-01 and SR-03A are pinned and equal across hash seeds, and were found
  equal by hand on CPython 3.15.2 and PyPy 3.12; a recorder or the collectors change no digest, trace hash, KPI or
  stream state (AC-47). Runs that differ in their retrieval policy face identical demand, and a run given a recorded
  trace calls no generator and ends with the same trace hash (AC-14).
- **Failures.** An invalid decision, a deadlock under `WaitOnly`, an empty battery and a stalled round each end with
  their `RunFailure` and diagnosis (AC-03, AC-16, AC-17, AC-26, AC-45); an experiment counts failed replications by
  kind, apart from every mean, with their instant, their KPIs up to the failure and their diagnosis.
- **Acceptance cases** (Evidence). Of the 55, 45 have their test and pass on `f592cf7d`: the 43 that plan 3 owns and
  the one each of plans 1 and 2. The 10 that plan 4 owns have no test yet.
- **Release gates** (Gates, "Release gates on `f592cf7d`"). All the gates the plan lists pass, the PyPy lane on its
  second run; one check beside them failed and is fixed since (first item of the list below): the whole suite, 8,716
  passed with coverage 99.39 %; lint, format and types clean; the documentation builds; Studio's typecheck and 801
  tests; the no-subscriber overhead on CPython 3.14.3 within both limits (at worst +10.0 % against a limit of +12.5 %
  over three runs); the two generic safety benchmarks equal, count for count, to plan 2's fix result; the PyPy lane,
  8,583 passed (its first run failed one test of the trace writer by a race that plan 3 does not touch, reported under
  Gates). Measured, report only: SR-01 to 3600 s in about 0.13 s of wall time, and SR-03A with 100 orders to 32,400 s
  in about 4.1 s, all 100 orders complete, at a peak memory of 61 MB.
- **Changed expectations.** Three plan 1 tests, all for the diagnosis kept with a failed replication; no plan 2
  test; none deleted. The plant's own moved expectations are listed with their causes (W72, W77 and the reviews).
- **Amendments.** Companion, "Amendments from plan 3": the trace format (D-70 to D-72), F-14 and E-07 as rules of the
  generic layer, the vehicles on each backbone (G-36), and five corrections with their reasons (the `StayInPlace` note
  of §15, F-33 with F-13 under free flow, what validation checks in X-12, the rest slot's triggers in F-24, the window
  of a failed replication in R-08). Design, "Amendment at the end of plan 3": the wording of W75 corrected, its
  decision unchanged; W58 extended by the diagnosis; §6.5 and §6.6; the status line.

Open, and for whom:

- **Closed: the format of three Markdown files.** CI's lint step runs `ruff format --check` over the whole
  repository, which failed on `f592cf7d` for the Python blocks of three Markdown files of Task 49
  (`docs/guides/plant.md` and two files of the intralogistics skill). The plan's gate, on `src`, `tests` and
  `benchmarks`, passed and did not see it. Found by Task 50; fixed by `c63a0d1a` (`ruff format` of those blocks, no
  other file). On `c63a0d1a`: `ruff format --check` with no path, `672 files already formatted`; `ruff check` with no
  path clean; `tests/test_docs_run_blocks.py` and `tests/test_docs_links.py`, 5 passed. The other gates were not run
  again on it (Gates).
- **The coordinator, before the pull request: the PyPy lane's flaky test.**
  `tests/core/test_kpi.py::test_writer_failure_propagates_on_samples` is a race that fails about one run in eight
  alone on PyPy (6 of 50), and PyPy is a required lane of CI. Whether it is fixed before the pull request or accepted
  as known is the coordinator's decision. The evidence that plan 3 does not cause it: the test and the code on its
  path are unchanged since plan 2's final commit `7dfd1933` (Gates).
- **Davide.** W72 to W78 are rulings of the coordinator on his delegation, and `Missing.diagnosis` is a decision of
  the controller of stage 5c; all are his to overturn. The reason of W75 was reworded by this task, the decision kept.
  P3-D10 (the retry delay of a give-up is `traffic_wait`) and P3-D11 (AC-55 is owned by plan 3, with test policies),
  which the plan named as deserving his ruling, have none of their own and stand as built (Decisions).
- **The generic layer, a later fix round.** Two open deviations from the companion, recorded and not fixed: the
  diagnosis of a `deadlock` carries no missions, positions or loads (R-06), and plan 1's `FleetKPIs` counts the travel
  inside a truck in `time_service` (M-10). The plant reads private names of the generic layer for want of hooks; the
  one list of them is in the design's amendment at the end of plan 3, "Left open, and for whom". The race of the
  trace writer's test above is in a test of the generic layer.
- **Plan 4.** Its ten acceptance cases and three regressions; the named policies with W77 and W78 and their own
  chronology of SR-01's first order; the view's occupancy of rows and nodes (F-22); `StayInPlace` out of the named
  registry. One measurement of this task for it: under free flow a rest slot that leaves a vehicle in an aisle starves
  retrieval under the aisle rule (SR-01 with the stock `StayInPlace` completes no order; Gates).
- **Plan 5.** The plant drawn in Studio; the viewer's type of a missing replication lacks the failure fields.
- **Not verified.** A plant run to its horizon with vehicles of positive length; the pinned residual deadlocks under
  `StandardTrafficPolicy`; CPython 3.12, 3.13 and 3.15 and the browser specs on the final tree; the gates named "not
  run" under Gates.

## Changed expectations

Every plan 1 or plan 2 test whose expectation changed in plan 3, and every plant test whose expectation moved after it
was first pinned, is listed below, newest first, with its cause. In plan 3 as built, up to the final review of part C,
three plan 1 tests changed an expectation, all three by that review (the paragraph "The final review of part C" below);
no plan 2 test did, and no plan 1 or plan 2 test was deleted. The fix round after the review of stage 5 changed more:
plan 1 tests (W80, W81, which also deleted one, and `Missing.error`) and a plant test (W79), each listed in its section
below, "The fix round after the review of stage 5"; no plan 2 test changed. Plan 1 and plan 2 tests that were added, or
that list a new example, guide or fixture, are named as additions. Two sets of additions to generic test modules belong
to earlier parts: Task 33 (`34078a2a`) added 72 lines
to `tests/intralogistics/test_import_audit.py`, the two checks that the generic layer does not import the plant
(`test_plant_is_not_imported_by_the_generic_layer`, `test_no_module_outside_the_plant_package_names_it`) and a test
of the audit itself (`test_the_plant_audit_sees_every_form_of_naming_the_package`); W72 (`fbea3ec7`, `69b8ee4d`)
added `tests/intralogistics/test_lanes.py::test_no_corridor_leaves_out_the_nodes_it_names` with the keyword
`no_corridor` of `lane_support.lane_world`, listed under W72 below.

### The fix round after the review of stage 5

W81 (finding I3): a count of the fleet collectors is 0, never absent, for a window that was observed. `TrafficKPIs`
reports its eight KPIs (`blocked_time` and the seven counts) and `FleetKPIs` its counts `missions` and `charges`
whenever the window was observed: it has a length, or it is closed at the warm-up (a failure, or the end of the events,
at exactly that instant), the test by which `PlantKPIs` reads the state at the window's end. Before, `TrafficKPIs`
reported each count only after its first event in the window and `blocked_time` once any wait had started, and
`FleetKPIs` reported `missions` and `charges` only over a window with a length. Means and rates without a denominator
are unchanged. Cause of every item: W81. Plan 1 tests, all in `tests/intralogistics/test_collectors.py`:

- `::test_a_run_that_fails_reports_its_kpis_up_to_the_failure`: `traffic.scalars() == {}` is now the eight traffic
  KPIs at 0.0 (the window `[6, 30]` was observed and nothing waited), and `fingerprint.kpis == kpis.scalars()` is now
  `kpis.scalars() | traffic.scalars()`, since the fingerprint merges the traffic zeros.
- `::test_fleet_kpis_without_observations`: before any run the scalars were `{}`; they are now `missions` and
  `charges` at 0.0. With a warm-up of 0 and no run yet, `observation_window` gives the closed window `[0, 0]`, which is
  observed by the rule above. The expectation after `run(until=4)` is unchanged.
- `::test_two_fleets_one_env_scoped`: `env.fingerprint().kpis` was the `FleetKPIs` scalars of the two systems alone;
  it now also holds each system's eight `TrafficKPIs` at 0.0 (free flow). `_results` keeps the traffic scalars, which
  must equal those of the system alone, and the test asserts their keys.
- `::test_traffic_kpis_absent_with_free_flow` asserted `{}` for a free-flow run to 100; deleted, and replaced by
  `::test_traffic_kpis_are_0_over_an_observed_window_without_events`, the same run with the eight KPIs at 0.0.
- Added: `::test_count_kpis_are_absent_when_the_window_was_not_observed` (a run stopped at 5 and at 10 with a warm-up
  of 10, a wait started at 1: both collectors report `{}`; before W81 `TrafficKPIs` reported `blocked_time` 0.0 there)
  and `::test_count_kpis_of_a_run_that_fails_at_the_warm_up_are_0` (the `battery_depleted` failure at 30 with a
  warm-up of 30: `missions` and `charges` at 0.0, every other `FleetKPIs` scalar absent, the eight traffic KPIs at 0.0).

Two generated trace fixtures moved (`tests/core/test_trace_fixtures.py::test_generated_fixtures_canonically_up_to_date`
compares them by canonical content), regenerated with `tests/fixtures/traces/generate.py`: the run's KPIs in
`example_plant.simtrace` gain the eight traffic KPIs of `fleet-A`, `fleet-B` and `fleet-C`, each 0.0 (24 keys), and
those in `example_traffic.simtrace` gain `tuggers/deadlocks_unresolved`, `give_ups`, `make_way_moves`, `reroutes` and
`stuck_waits`, each 0.0. Nothing else in either trace changed, and their `.expected.json` files are unchanged; Studio's
TypeScript suites, which read both, pass. No plant test, docs run block or experiment test moved (no test under
`tests/execution` uses the fleet collectors). The guide (`docs/guides/plant.md`, "The KPIs" and
"Failures"), the intralogistics guide's Fleet and Traffic KPIs, the API page, the skill, `CLAUDE.md` and the design
(§6.6 and the amendment at the end of plan 3) say 0 for an observed window. W81's follow-ups (commit `2b6eb8f3`): the
warm-up gate of the traffic counts is pinned (`::test_traffic_kpis_clip_waits_to_the_window` asserts that a wait
started before the warm-up is not in `waits` and one started at exactly the warm-up is), and `TrafficKPIs` takes its
counts from its declarations of aggregation `count`; no expectation moved.

W82 (finding I6): a standstill is made visible, not yet a failure. `TrafficKPIs` reports `stuck_waits` whenever the
window was observed, 0 when none (W81, confirmed and unchanged). `PlantKPIs` gains two KPIs, companion M-13:
`traffic_wait_open_max`, the age clipped to the window of the oldest traffic wait of the plant's vehicles still open at
the window's end, 0 when none is open; and `time_since_last_mission`, the window's end less the conclusion of the last
mission of type `a`, `b` or `c` concluded in the window, or the window's length when none concluded in it. Both are
measured at `t_stop` after a failure and absent when `observed_duration` is (a window of length 0). Cause of every
item: W82. Expectations that moved or gained a value, all in `tests/intralogistics/plant/test_kpis.py`:

- `::test_kpis_attached_after_activation_are_refused`: the clash message "already produce 152 of these KPIs" is now
  154, the plant's two new KPIs.
- `::test_r08_a_failure_inside_the_window` (SR-02 failing at 13 with a warm-up of 5): the expected values gain
  `traffic_wait_open_max` 0.0 and `time_since_last_mission` 8.0 (no mission concluded, so from `t_0` to `t_stop`).
- `::test_sr01_kpis_equal_the_values_of_the_events`: `expected_values` computes both from the events (no wait open at
  2400, the last mission concluded 36.0 s before it), and the test asserts 0.0 and a time between 0 and 900 s.
- Unchanged and still holding: `::test_ac34_no_order_due` (a run failing before the warm-up reports exactly the counts:
  both new KPIs are absent there) and `tests/intralogistics/plant/test_failures.py::test_r08_failed_replications_in_an_experiment`
  (likewise for the replications failing before the warm-up).
- Added: `::test_w82_the_oldest_open_wait_and_the_time_since_the_last_mission` (a scripted window `[10, 20)`: a wait
  open since 4 counts 10, not 16; a mission concluded before `t_0` gives the window's length; a wait of a vehicle
  outside the plant is ignored), `::test_w82_a_stuck_wait_open_to_the_horizon` (SR-01 to 600 with A-1 resting on
  `B:base-`: B-1's wait from 202.8 is reported stuck and stays open to the horizon, the run does not fail,
  `fleet-B/stuck_waits` 1, `traffic_wait_open_max` 397.2, `time_since_last_mission` 600) and
  `::test_w82_free_flow_with_stay_in_place_stops_the_plant` (the review's first hour, D10: under free flow with
  `StayInPlace` 24 A missions fill the rack, none of B or C, no order completes, the last mission concludes at 2627.7
  and `time_since_last_mission` is 972.3; no wait is open). After the task's review the first of these gained a run
  that fails at 17 (W = `[10, 17]`, both measured at the failure: 5 and 3), and
  `tests/intralogistics/plant/test_failures.py::test_r08_failed_replications_in_an_experiment` asserts that
  `RunStore.replication_kpis` holds both KPIs for each completed replication, as the guide's block reads them.

One generated trace fixture moved, regenerated with `tests/fixtures/traces/generate.py`: the run's KPIs in
`example_plant.simtrace` gain `coordinator/time_since_last_mission` 8.400000000003274 and
`coordinator/traffic_wait_open_max` 0.0; nothing else changed and its `.expected.json` is unchanged. No docs run block
moved: the guide's new block (excluding the replications that stood still, with the experiments API) is not a `{ .run }`
block; it was run once by hand against a two-replication experiment of `plant_model.py`. The guide ("The KPIs",
"Failures"), the companion (M-13 and its amendment row), the design (§6.6 and "Left open, and for whom", which lists a
stuck wait to the horizon as a `stalled` failure for the release after, with the measurement it needs), the skill's API
reference, `CLAUDE.md` and the changelog say so.

W83 (finding T1): the view's row queries and the row rule in the example's and the guide's policies. `PlantView`
gains `row_of(position)` (the lane zone of a staging position's row, `lane:SA<g>.<a>:<r>`), `vehicle_row(agv)` and
`held_rows(agv)`, mirroring the aisle queries; `PlantCoordinator.row_at(node)` gives a node's row. A vehicle counts as
in a row by the node its motion goes to, so at the instant of `ROW_LEFT` the vehicle leaving a row is out of it; a row
is held for a vehicle while another vehicle is in it or another vehicle's mission, confirmed and not concluded, has its
staging-side position there (a C mission holds its row through its loaded travel to the truck, as F-34 says). The
missions slots of `examples/plant_warehouse.py` and of the guide keep the row rule for fleets B and C beside the aisle
rule; the guide's slots share a helper `unheld(view, agv, *positions)`, and its C slot, like the example's, now walks
every pallet of the pick column instead of the first only. The test policies of `tests/intralogistics/plant/policies.py`
are unchanged. Cause of every item: W83.

- No expectation moved. The example prints what it printed (three orders completed, order 1 loaded at 2052.3 s, 30, 30
  and 18 missions, demand trace `sha256:8f699a66...`): the row rule changes no decision of this run (the aisle rule,
  kept as before, does bind: with `PlantView.held_aisles` forced empty the example's A and B means are 30.4 and 62.1 s
  instead of 27.7 and 61.5, and the guide's block prints `[30.4, 62.1, 42.1]` and its invalid decision at 812.098
  instead of 771.0). `example_plant.simtrace` regenerates canonically equal
  (`tests/core/test_trace_fixtures.py::test_generated_fixtures_canonically_up_to_date` passes unchanged), and the
  guide's four run blocks print, byte for byte, what they printed before the change (compared by hand).
- Changed: `tests/intralogistics/plant/test_slot_contract.py::_answers` asks the three new queries, since
  `::test_w80_what_a_policy_may_read_reaches_no_realisation_of_the_demand` asserts that every query of the view is
  asked; it passes with them.
- Added, `tests/intralogistics/plant/test_rows.py`: `::test_row_of_names_the_lane_zone_of_a_staging_position`;
  `::test_a_row_is_held_by_a_vehicle_in_it_and_by_a_mission_until_concluded` (SR-01 to 2100 with the test policies:
  `held_rows` of C-1, B-1 and A-1 against the missions' times and the vehicles' rows at every mission change and
  departure, a C mission holding its row on its loaded travel, and the row a vehicle leaves free at its `ROW_LEFT`);
  `::test_the_row_queries_at_a_row_left_of_order_1` (B-1's first departure out of `lane:SA0.0:3` at its `ROW_LEFT`: out
  of the row, the row not held for C-1, its next mission's row held); and
  `::test_without_the_row_rule_c_vehicles_deadlock_in_pairs_at_a_dock_with_one_area`, two cases on SR-03A as fixed demands:
  the review's (seed 7144, three vehicles a fleet, the test policies' missions C: `deadlock` of C-2 and C-3 at
  3025.96, C-3 on `D1` asking for `lane:SA1.0:2`, C-2 in that row asking for `C:5` and `D1`) and a two-vehicle case
  (SR-03A's own fleets, a C policy that gives each free vehicle the nearest pick pallet, seed 7125: `deadlock` of C-1
  and C-2 at 3432.42 of the same shape); with the row rule added to each C policy the same orders run to 3600 with
  eight orders completed. Before the queries existed the first three failed (`AttributeError: 'PlantView' object has
  no attribute 'row_of'`); with `vehicle_row` reading the vehicle's node instead of its motion's target the second and
  the third fail (the row still read as held by B-1 at its `ROW_LEFT`).
- Runs of this fix, not of the review, without the row rule under `WaitOnly` (seeds 7100 to 7149, drawn demand,
  exponential interarrival): SR-03A with six AB and two C vehicles, mean 200 s, 7200 s, the test policies: 0 of 50
  failed; the same family with a C policy that gives each free vehicle the nearest pick pallet: 11 of 50 failed, every
  one a deadlock of C-1 and C-2 on a dock node (`D0` ten times, `D1` once); SR-03A as given, mean 300 s, 3600 s, that
  nearest-pallet policy: 1 of 50 at a dock (seed 7125) and 1 of W71's first residual (seed 7112, `B:5` and `H1:out`).
  With the test policies' order the dock deadlock needed three C vehicles in the review's runs, and a policy with
  another order meets it with two, which is what the guide and the companion now say.

W79 (finding I1 of the second wave; commit `b9d37cea`): the intake checks D-02 in the form the generator computes it.
Cause: W79.

- `tests/intralogistics/plant/test_intake.py`: the pinned violation of the lead time (the case of the `VIOLATIONS`
  table, now named "appointment < issue + k", line 199) and the message of `::test_check_order` (line 364) change the
  constraint text from `appointment - issue >= k` to `appointment >= issue + k`; the boundary test added with it
  (line 340) expects the new text.
- `tests/intralogistics/plant/support.py` (`DrawnGenerator.next_order`, line 384): the loop that raised the appointment
  with `math.nextafter` until `appointment - issue >= lead` is dropped, so the appointment is the float sum
  `issue + lead` and every `DrawnDemand` appointment that the loop raised moves down by one ulp. One value that depends
  on it is not pinned: the replay test at `tests/intralogistics/plant/test_trace.py` line 441 (`SEED + 6`, seed
  9950506) draws its demand with this generator and compares the run with its own replay, not with a literal. No
  pinned value moved.

W80 (commits `aa2e2d49`, `252a0c4d`): a fleet's coordinator is private (`Fleet._coordinator`, `PlantRules._coordinator`).
The plan 1 tests that read or assign the attribute use the private name; no expectation changed (`git diff
c83a3579..HEAD` shows one changed line in each place, the attribute's name):

- `tests/intralogistics/test_builders.py` line 227 (reads `system.fleet._coordinator`);
- `tests/intralogistics/test_decision_round.py` lines 681 and 693 (reads);
- `tests/intralogistics/test_fleet_commands.py` lines 413 and 431 (assigns a stub);
- `tests/intralogistics/test_idle_traffic.py` lines 339 and 354 (reads);
- `tests/intralogistics/test_missions.py` lines 576 and 868 (assigns a stub and a `Coordinator`);
- `tests/intralogistics/test_places.py` line 67 (assigns the recorder);
- `tests/layout/test_builders.py` line 85 (reads);
- the plant's `tests/intralogistics/plant/test_round.py` line 737 (reads `rules._coordinator`).

`Missing.error` (task 11, commit `15fc61e0`: a replication in error shows its message in the results). Cause: the new
field `Missing.error` and the store's replication key `error`. The pinned dictionary of a replication in
`tests/execution/test_store_slots.py::test_experiment_rows_round_trip` (line 375) gains `"error": None`, and so do the
two pinned documents of a missing replication in
`tests/core/test_experiment_results.py::test_to_dict_is_bounded_json_with_runtime_flags` (lines 177 and 188), the same
tests that gained `diagnosis` (below, "The final review of part C"). No other expectation moved.

Tests and the record (findings I1, I4, M1, M2 and M3 of the review; the coordinator's ruling on them). No source
file changed. Each expectation that moved, with its cause:

- `tests/intralogistics/plant/test_management.py::test_ac23_a_shared_pool_has_no_partition` (I1): the case now runs with
  `aisle_rule=False`; the pinned vehicles of the A missions were `[("A", "AB-1"), ("A", "AB-1")]` since `be63b77f`
  (W77, rule on) and are `[("A", "AB-1"), ("A", "AB-2")]`, as COMP AC-23 says; the A missions' confirmations were
  `[605.0, 631.9]` and are `[605.0, 625.3]` (with the rule on the aisle is held for `AB-2` while `AB-1` is in it and `AB-1`
  takes the second pallet at 631.9; with it off the second pallet, ready at 625.3, goes at once to `AB-2`, idle in
  `parking-B`, while `AB-1` still carries the first); the B missions are unchanged (one for
  each vehicle). The test also asserts that each vehicle serves both types. Cause: the record's earlier statement
  that the re-pin left AC-23 holding ("both vehicles still serve B, so AB-1 serves both types and AC-23 holds") was not
  right: with one aisle and the rule on, `AB-2` never serves an A mission, so a builder that never let the vehicle
  starting in `parking-B` serve A would have passed. F-02 (no partition of the pool) is the rule under test and W77's
  rule is a policy's; with the rule off the case shows F-02. Checked able to fail: with `aisle_rule=True` the test fails
  at `kinds[:2]`, with `[("A", "AB-1"), ("A", "AB-1")]` found.
- `tests/intralogistics/plant/test_chronology.py::test_ac55_sr01_order_1_matches_its_chronology` (I4): no time moved.
  The absolute tolerance of 1e-9 s is fixed in the test (`approx`); the fixture's `tolerance` key, which the test read,
  is removed, and the fixture's `source` says that 126 of the 171 events were derived before any plant run and that
  the other 45 (A-1's events from A2's wait end on, each 6.3 s later) were observed in a run first, when W72's code was
  written (`cdb6e743`, which moved them), and derived after (the next paragraph and "W72: the aisle's zone in order
  1"). Cause: the review's finding I4. The statements that the fixture "is never set to a run" (above, in "W72's
  second half (W77)") and that the 45 times are "checked against the run within 1e-9" ("W72: the aisle's zone in order
  1") are corrected by this paragraph: for those 45 the investigation reports the value from the failing test
  (`specs/research/2026-12-02-warehouse-aisle-deadlock.md`, "What W72 costs"), and the rule of G-38 was found to
  account for it afterwards: `W0:0` (x = 5.6) to `W0:out` (x = 10.9) is 5.3 m, the first metre from rest at 0.5 m/s^2
  takes 2 s and the remaining 4.3 m at 1 m/s take 4.3 s. The derivation and the run agree, but the 6.3 s was not
  predicted. Checked able to fail: moving one fixture time by 5e-9 fails the test (`mission.dropping_off` of B5 found at
  917.8000000000031).
- `tests/intralogistics/plant/test_determinism.py::LANE_COUNTS` (M1): `held`, the rows held without a mission, was
  re-pinned by `07f21c5a` 21 minutes after the first pin (`a02e34f7`): SR-01 30 to 5, SR-02 30 to 5, SR-03A 53 to 52.
  Cause: the helper `LaneCounts` (now in `tests/intralogistics/plant/support.py`) counted an episode that opens and
  closes at one instant, a vehicle that concludes a mission in a row and starts the next at the same instant; it no
  longer counts it (25 of SR-01's 30 episodes were of 0 s; the record's account of the counter, in "Task 47" under
  Decisions, says so). The change was not listed here, and the statement above that the lane counts "are new" at Task
  47 holds only for their first pin. The same commit also added the keys `open` and `open_at_start` to the pinned
  counts (SR-03A's `{"rest": 2}` for both; `{}` for SR-01 and SR-02): they are new counters, not values that moved.
- `tests/intralogistics/plant/test_missions_a.py::test_k06_a_pallet_waits_on_its_line_for_a_free_slot[rule-on]` (M2):
  `723.449` with `abs=1e-3`, the only tolerance of the package looser than 1e-9, is now the derived
  `b_mission.picked_up_at + sqrt(2 * 0.6 / 0.5)` (B-1 leaves `W0:0` for `W0:out`, 0.6 m from rest at 0.5 m/s^2 with
  its claims ahead granted, so it does not brake; the arc length is asserted) within 1e-9: 723.4491933384828.
- `tests/intralogistics/plant/test_failures.py::test_ac45_instants_and_settling` and
  `::test_r07_an_exception_in_a_slot_is_not_a_run_failure` (M2): the instant of the stalled case, 605.0, which had
  moved from the exact value to `approx` (1e-9), is compared exactly again (600 + 5, exact in floating point; the
  stalled failure's `diagnosis.time`, the round's instants, the two events and the environment's `now`).
- `tests/intralogistics/plant/test_swap.py` (the commit of the swap, after the review): the deadlock instant 123.1 and
  the horizon were compared with `abs=1e-6`; they are within 1e-9 (the helper `approx`).

Assertions made able to fail (M3), nothing moved:

- `tests/intralogistics/plant/test_kpis.py::test_ac18_open_activities_at_the_horizon`: "events at `t_1` are not
  processed" asserted `max(e.t for e in events) < instant`, which holds for any run, since nothing is scheduled at that
  horizon. A process that sleeps until the horizon is now scheduled in each run (`ac18_run` returns the instants at
  which it ran): in a control run to 900 with the process at the case's instant it runs there, and in the run that ends
  at that instant it does not. Checked: `Plant.run` made to run to the horizon plus 1e-6 fails the new assertion
  (`fired` is `[622.8]`).
- `tests/intralogistics/plant/test_slot_contract.py::test_ac37_free_flow_keeps_every_rule_but_circulation`: `waits ==
  []` is true of free flow by construction. The case's configuration is shared (`ac37_config`), and the new
  `::test_ac37_the_same_case_waits_under_congestion` runs the same case with `congestion` true: the second C vehicle
  waits for the first at 1800 and at 1824.43, so the absence of a wait in the free-flow run is the mode's and not the
  case's (the free-flow run with `congestion` true and nothing else changed records two waits, checked). The test also
  asserts that no vehicle enters `TRAFFIC_WAIT`.
- `tests/intralogistics/plant/test_backbones.py::test_the_third_residual_does_not_form_on_the_plant_networks`: the
  structural check is kept, and it is now shown able to fail: the same helper finds the shape (`A:1`-`W0:in` and
  `B:4`-`W0:out`) on SR-01's network without its aisle zones, and the new
  `::test_the_third_residual_forms_without_the_aisle_zone` runs W71's third scenario there (one and two lanes, bounded
  by the module's step cap and horizon): `deadlock` at 20.0 naming P, Q and V. A run of the plant itself is not
  possible: the shape needs a vehicle to stand idle on or rest to a node of the aisle, which the plant refuses
  (`target_is_service_node`), and no node of a plant's network has the shape. The run with the zones is the existing
  `::test_the_third_residuals_example_is_a_standstill_with_two_lanes`, which does not fail. `world` and
  `three_on_one_node` gain `aisle_zone`, true by default.

Follow-ups noticed, not done: the chronology test still does not read the fixture's `assignment` and `batches`
sections or the missions' `sku`, `start_node` and `level`, and its mission counts compare the fixture with itself (the
review's I4).

The final review of part C (fix wave, finding I2: a failed replication's diagnosis is kept; Decisions, "Part C: the
controller's rulings"). Cause: the new field `Missing.diagnosis` and the store's replication key `failure_diagnosis`
(commit `e30422ee`). These are the plan 1 tests that changed:

- `tests/execution/test_store_slots.py::test_experiment_rows_round_trip`: the pinned dictionary of a replication gains
  the key `failure_diagnosis`, None for a replication that did not fail.
- `tests/core/test_experiment_results.py::test_to_dict_is_bounded_json_with_runtime_flags`: the two pinned documents of
  a missing replication gain `"diagnosis": None`.
- `tests/core/test_experiment_results.py::test_a_run_failure_is_listed_with_kind_instant_and_kpis_and_counted_by_kind`:
  the expected `Missing` of the failed replication gains its diagnosis, `{"time": 12.5}` (was a `Missing` of seven
  fields).
- Added, not changed: `test_experiment_results.py::test_a_run_failure_keeps_its_diagnosis_and_other_errors_have_none`;
  one assertion in `::test_an_old_store_without_failure_details_reads_none` (the diagnosis is None for a store written
  before the field).

Tasks 45, 46, 48 and 49 (the demand trace, the KPIs, the failures, the documentation). No plan 1 or plan 2 expectation
changed, and no pinned value of a plant test moved.

- Task 48 added assertions to two earlier plant tests for the inputs it adds to a diagnosis, and moved none
  (`0df243fe`): `test_missions_b.py::test_ac05_a_started_b_mission_keeps_its_pallet` also asserts `order`, `residual`
  and `area`, and `test_round.py::test_revoking_a_started_mission_names_its_type` also asserts that a decision about
  an A mission carries no `order` and no `residual`, since the order's keys are given only for a committed pallet.
- Task 49, additions to plan 1 tests, none an expectation moved: `tests/test_docs_run_blocks.py` lists the sixth
  example of the examples page (`plant_warehouse.py`; "five scripts" becomes six) and executes the four run blocks of
  the plant guide; `tests/core/test_public_api.py` gains the plant's exported names;
  `tests/intralogistics/test_examples.py` gains the plant example; `tests/fixtures/traces/generate.py` gains the fixture
  `example_plant` (seed 19, 2,000 events per chunk) with its trace and expected document.

Task 47 (SR-01 against its chronology; determinism). No plan 1 or plan 2 test changed, and no expectation moved.

- `tests/intralogistics/plant/test_sr01.py::test_sr01_order_1_matches_the_chronology` is moved, not changed: it is
  now `tests/intralogistics/plant/test_chronology.py::test_ac55_sr01_order_1_matches_its_chronology`, with the same
  fixture, mapping and assertions, plus the order within an instant and the KPIs ("After Task 47" under Gates).
  `run_sr01` stays in `test_sr01.py` and gains `kpis`, `digest` and `config`; `SR03A_ROWS` moves from `test_aisles.py`
  to `support.py`, unchanged.
- The digests of SR-01 and SR-03A are pinned for the first time, after W72's aisle zones and with W77's rule on, so no
  pinned expectation of this task was moved by the zones. The lane counts of SR-01, SR-02 and SR-03A are new as well
  (re-pinned the same night, see the fix round, "Tests and the record").

W72's second half, W77 (the test policies keep at most one active mission per rack aisle; "W72's second half (W77)"
under Decisions). Every expectation below moved with that rule alone; no plan 1 or plan 2 expectation moved, and the
trigger `AISLE_LEFT` with the rule switched off moves nothing (SR-01's AB decisions and its 171 events are those of the
commit before).

- `tests/intralogistics/plant/test_sr01.py::test_sr01_order_1_matches_the_chronology`: not re-pinned. It runs with
  `test_controller(config, aisle_rule=False)`, since the hand derivation has no aisle rule; the fixture is unchanged
  and is never set to a run (corrected after the review of stage 5: 45 of its 171 times were observed in a run first
  and derived after, see the fix round, "Tests and the record"). `test_sr01_runs_to_its_horizon_with_test_policies` runs with the rule on and pins, as
  before, `PlantInvariants` (with the lane and aisle checks) and the orders' completion times: order 1 at 2052.3, three
  orders by 3600 (2052.3, 2653.9, 3252.3), which the rule does not move.
- `tests/intralogistics/plant/test_missions_b.py::test_order_1_of_sr01_goes_to_staging`: not re-pinned. It compares
  with B1 to B6 of the hand chronology, so it runs with the rule off, like the chronology test.
- `tests/intralogistics/plant/test_aisles.py::test_sr03a_runs_to_its_horizon_under_wait_only`: the gate asserted a
  traffic wait for `aisle:W0`; with the rule there is none, and the waits for any aisle zone are pinned at 3 (52
  without the rule; traffic waits 50 for 114). Failure, orders (7 of 10 complete at 1686.1 ... 3486.1) and the
  vehicles' mission types unchanged.
- `tests/intralogistics/plant/test_aisles.py::test_sr01_variants_run_to_their_horizons_under_wait_only[N_B=2]`: waits
  for an aisle zone 0 (18 without the rule; no traffic wait at all); orders, instants and missions per vehicle
  unchanged.
- `tests/intralogistics/plant/test_aisles.py::test_sr01_variants_run_to_their_horizons_under_wait_only[shared]`:
  missions per vehicle AB-1 33 and AB-2 27 (were 30 and 30), waits for an aisle zone 5 (15); orders and instants
  unchanged.
- `tests/intralogistics/plant/test_management.py::test_ac23_a_shared_pool_has_no_partition`: both A missions go to
  AB-1 (were AB-1 then AB-2), confirmed at 605.0 and 631.9: while AB-1 carries the first pallet into the one aisle, the
  aisle is held for AB-2, and at 631.9 AB-1, free in the aisle, is the nearest. Both vehicles still serve B, so AB-1
  serves both types and AC-23 holds. (Corrected after the review of stage 5: with the rule on `AB-2` never serves an
  A mission, so the case no longer showed AC-23; it runs with the rule off, see the fix round, "Tests and the record".)
- `tests/intralogistics/plant/test_missions_a.py::test_k06_a_pallet_waits_on_its_line_for_a_free_slot`: now run
  twice. With the rule off, the original assertion stands: the third A mission is confirmed at the scripted B pick-up
  (721.9, `POSITION_FREED`). With the rule on, the aisle is held for A-1 while B-1 is in it, and the mission is
  confirmed at B-1's `AISLE_LEFT` (723.449). The B mission is still confirmed under the generic `MissionRules` (its
  area holds no order), but fleet B gets the plant's rules back right after, so B-1's departures are told to the
  plant. (Before the review's fix the rules stayed generic, no `AISLE_LEFT` was raised, and the mission waited until
  747.1.)
- `tests/intralogistics/plant/test_round.py::test_a_joint_controller_that_leaves_a_vehicle_on_a_service_node_fails`:
  the failure's time 792.5 to 756.9 (A6's conclusion, earlier with no traffic wait), on `W0:2` instead of `W0:1`.
- `tests/intralogistics/plant/test_round.py::test_the_trigger_sets`: `PlantTrigger` gains `AISLE_LEFT`, which is in
  `MISSIONS_AB_TRIGGERS` and not in `MISSIONS_C_TRIGGERS`.
- Added, not changed: `test_aisles.py::test_an_aisle_is_held_by_a_vehicle_in_it_an_a_mission_until_concluded_and_a_b_mission_until_picked_up`
  and `test_aisles.py::test_the_test_policies_give_no_second_mission_into_a_held_aisle_until_it_is_left` (every answer
  checked against the held aisles), and, after the review, `test_aisles.py::test_the_aisle_rule_switch_applies_to_the_default_slot_only`.

W72 (a rack aisle admits one vehicle at a time; companion G-38 and G-36 as amended). Every expectation below moved
with W72 alone: the aisle zones, the two-lane end aisles and no corridor over an aisle zone. No plan 1 or plan 2
expectation moved (one generic test was added, below); no geometry or sizer expectation moved.

- `tests/intralogistics/plant/test_sr01.py::test_sr01_order_1_matches_the_chronology`: 45 of the fixture's 171 times,
  `A-1`'s chain from A2's wait end on, each 6.3 s later (A2's `traffic.wait_ended` 652.5 to 658.8 ... A6's
  `mission.concluded` 786.2 to 792.5); `batches` (S1 completed 698.9 to 705.2, S2 assigned 698.9 to 705.2 and
  completed 760.5 to 766.8) and `assumed_order` (698.9 to 705.2, 760.5 to 766.8). The rule is shown in "W72: the
  aisle's zone in order 1". Every B and C time, the counts and the SR-01 gate's values are unchanged.
- `tests/intralogistics/plant/test_round.py::test_a_joint_controller_that_leaves_a_vehicle_on_a_service_node_fails`:
  the failure's time 786.2 to 792.5, A6's conclusion, which moves with the chronology.
- `tests/intralogistics/plant/test_missions_b.py::test_ac32_a_held_node_is_waited_for_on_the_same_route`: B-1 waits
  for `aisle:W0` instead of `corridor:W0:0`; the wait ends, and B-1 resumes its unchanged route, at 646.1 instead of
  641.6: when A-1 leaves the zone by `W0:in`, 3.5 m from `W0:3` (2 s for the first metre, 2.5 s for the rest), instead
  of when it leaves `W0:3`. AC-32 still holds: a held resource on the route is waited for and the route is kept.
- `tests/intralogistics/plant/test_network.py::test_ac49_sr01_network`: the zones gain `aisle:W0` (8 nodes, 7 pairs),
  after the six lane zones. Nodes, arcs, lengths, capacities and passing are unchanged (SR-01 has no end aisle).
- `tests/intralogistics/plant/test_network.py::test_sr03a_network`: the end aisles' nodes `H0:in`, `H0:0`, `H0:1`,
  `H0:out`, `H2:in`, `H2:0`, `H2:1`, `H2:out` had capacity 1 and non-passing arcs; they have capacity 2
  (`cross_aisle_capacity`) and passing arcs; their connectors to the backbones stay non-passing. The zones gain
  `aisle:W0` and `aisle:W1` (six verticals and four pairs each).
- `tests/intralogistics/plant/test_network.py::test_generated_networks_are_sound` (200 seeds): the zones are `3 x
  areas + aisles` (were `3 x areas`); the expected capacities and passing arcs count the end aisles with the cross
  aisles; each plant's aisle zones are checked (`aisle_checks`).
- `tests/intralogistics/plant/test_builder.py::test_a_name_clash_builds_nothing`: the case `corridor:W0:0` ("a
  corridor it derives") is replaced by `aisle:W0` (an aisle zone): the plant's controller derives no corridor.
- `tests/intralogistics/plant/test_builder.py::test_the_names_refused_cover_every_entity_the_plant_makes`: the names
  refused no longer hold the candidates `corridor:<node id>`; they now equal the live entities, and no live entity is
  a corridor (before: some live corridor, `corridor:W0:0`).
- `tests/intralogistics/plant/test_backbones.py` (P3-D1's evidence; its controller now takes
  `no_corridor=net.aisle_nodes()`, as the builder's). Four scenarios started two vehicles inside aisle `W0`, which the
  zone refuses at placement (`RuntimeError: cannot place ... aisle:W0 is fully reserved`); they start outside it:
  - `test_two_lane_backbones_break_the_waiter_cycle`: W on `A:1` (was `W0:in`), T on `A:0` (was `A:1`). W's wait for
    the row on `B:3` from 37.7 (was 35.2). One lane: `deadlock` at 46.5 naming R and W (was R, T and W): T waits on
    `A:0` for the aisle, 26.0 to 34.4, and is not in the cycle (was: on `B:4` for `B:3`). Two lanes: no failure as
    before; T concluded 62.9 (was 51.7), T reaches `B:3` at 52.9 after W has left it (was 41.7, passing W there), and
    R waits for the aisle, which T holds, on `B:3` and then for `W0:out` on `B:4` (was never blocked). W70 holds as
    before (on `B:2` from 44.8 to 46.5).
  - `test_a_leaver_and_a_waiter_pass_head_on`: W on `A:1`; its first wait from 37.7 (was 35.2); the one-lane deadlock
    at 46.5 (R, W) and W's conclusion at 53.8 are unchanged.
  - `test_two_waiters_on_one_backbone_node_do_not_close_a_cycle` (W71's example that does not deadlock): O2 on `A:1`
    (was `W0:in`), W1 on `A:0` (was `A:1`), W2 on `PA` (was `A:0`); the occupants rest on `A:1` and `A:0` (were
    `W0:in` and `W0:out`: a vehicle resting in the zone would hold the other out to the horizon), still leaving through
    `B:4`. Occupants concluded 21.1 and 33.5 (were 21.1 and 25.7: O2 waits on `A:1` until O1 has left the aisle). One
    lane: `deadlock` at 84.5 naming O1, W1 and W2, unchanged; two lanes: W1 and W2 concluded at 91.8, unchanged, each
    waiting as W70 says.
  - `test_a_waiter_whose_junction_is_full_closes_a_cycle_through_a_row` (W71's second residual): W1 on `A:1` (was
    `W0:in`); its wait for the row on `B:4` from 36.0 (was 33.5). Both deadlocks unchanged: two lanes at 64.5 naming
    O1, W1, X and Y with the same holdings; one lane at 62.7 with O1 holding `lane:SA0.0:3` and `SA0.0:3.in`.
  - `test_three_vehicles_close_a_cycle_on_a_two_lane_backbone_node` (W71's third residual) is now
    `test_three_vehicles_no_longer_close_a_cycle_beside_the_aisle`: the scenario is unchanged, its outcome is not (see
    Decisions, W72). Two lanes: no failure (was `deadlock` at 20.0 naming P, Q and V); P and Q wait for `aisle:W0` on
    `B:3` (from 12.0) and `B:5` (from 11.6), off `B:4`; V passes `B:4` at 22.5 and reaches `B:0` at 25.3; Q rests on
    `W0:in` at 30.9; P's wait stays open to the horizon behind Q (a stuck wait; both rest moves target one node), so
    the run is not required to end quiescent. One lane: `deadlock` at 22.5 naming P, Q and V (was 20.0), held `B:3`,
    `B:5`, `B:4`.
  - `test_four_vehicles_head_on_across_two_backbone_nodes_deadlock` (W71's first residual) and the dock and W69 cases
    are unchanged.
- Added, not changed: `test_network.py::aisle_checks`; `test_builder.py::test_no_corridor_is_derived_over_the_rows_or_the_aisles`
  (40 seeds); `test_aisles.py` (the gate and the invariants' aisle check); `PlantInvariants`' aisle check; the generic
  `tests/intralogistics/test_lanes.py::test_no_corridor_leaves_out_the_nodes_it_names` with `lane_world(no_corridor=)`.

The review of W72 (fix wave; Decisions, "W72: the review's fixes"). Causes: W72 with W56 (every node of an aisle zone
is a service node) and the review's restoration of a lost case. No plan 1 or plan 2 expectation moved, and no
expectation of SR-01, SR-02 or the W72 gate moved.

- `tests/intralogistics/plant/test_network.py::test_ac49_sr01_network`: 103 service nodes (were 101): `W0:in` and
  `W0:out`, the aisle zone's accesses, are service nodes. Cause: W72 with W56.
- `tests/intralogistics/plant/test_network.py::test_row_geometry_against_the_vehicle_length`: the legs shorter than a
  1.6 m vehicle into a node that is not a service node are 15 in SR-01 and SR-02 (were 17) and 9 in SR-04 (were 17),
  all of 1 m; the legs of 0.6 m into `W<k>:in` and `W<k>:out` from the aisles' end verticals, the shortest before, are
  gone, since those nodes are service nodes. SR-03A (9) is unchanged. Cause: W72 with W56.
- `tests/intralogistics/plant/test_missions_c.py::test_ac07_a_b_vehicle_leaves_its_row_while_others_pass`: B-3 is sent
  to rest on `B:4` (was `W0:out`, now refused `target_is_service_node`); B-2 and B-3 both rest on `B:4`, which has two
  places. What AC-07 (c) asserts is unchanged. Cause: W72 with W56.
- `tests/intralogistics/plant/test_backbones.py::test_two_lane_backbones_break_the_waiter_cycle`: R is sent to rest at
  56.0 (was 42.0) in the case with through traffic, which W72's first change had lost (T, held on `A:0` by the aisle's
  zone until 34.4, reached `B:3` after W had left it, so the one-lane deadlock named R and W only). One lane:
  `deadlock` at 60.5 naming R, T and W (was 46.5 naming R and W; before W72 46.5 naming R, T and W), T waiting on `B:4`
  for `B:3`, blocker W, from 52.1. Two lanes: no failure; T's only wait is the aisle's (26.0 to 34.4) and none is on
  the backbone (restored); T on `B:3` at 52.9 while W waits there (37.7 to 58.0; restored); R never waits (was: for
  the aisle on `B:3` and `B:4`); T concluded 62.9, W 67.8; W70 on `B:2` from 58.8 to 60.5 (was 44.8 to 46.5). The
  head-on case without T keeps R at 42.0 and is unchanged. Cause: the review (finding I1).
- `tests/intralogistics/plant/test_backbones.py::test_three_vehicles_no_longer_close_a_cycle_beside_the_aisle` (W71's
  third residual) is split in three: `test_the_third_residual_does_not_form_on_the_plant_networks` (no two-place
  backbone node has a single-place neighbour outside a hold-back zone or a dead-end branch, on SR-01, SR-03A, SR-04 and
  the 200 random plants of `test_network`; without the aisle zones SR-01 has two, `A:1`-`W0:in` and `B:4`-`W0:out`),
  `test_the_third_residuals_example_is_a_standstill_with_two_lanes` (the two-lane run's values unchanged: no failure,
  P's wait for the aisle open to the horizon behind Q resting on `W0:in`, a standstill of a hand-built case; added:
  with the plant's rack in the harness's world the rest move to `W0:in` is refused `target_is_service_node`) and
  `test_three_vehicles_beside_the_aisle_meet_head_on_on_a_single_lane_backbone` (the one-lane `deadlock` at 22.5
  naming P, Q and V, unchanged, now named a head-on: V on `B:4` waits for `B:3`, P on `B:3` for `B:4`, Q behind V on
  `B:5`). Cause: W72 with W56 (the coordinator's rulings on item 2).
- Added, not changed: `test_aisles.py::test_no_vehicle_rests_on_a_node_of_an_aisle` (SR-01's built plant: the rack's
  service nodes are its zone's nodes, the fleets' service nodes are the network's, a rest to `W0:out` is refused);
  `aisle_checks` asserts that every aisle zone node is a service node and no crossing is; `world(rack=True)` in
  `test_backbones.py`; the generic `test_lanes.py::test_no_corridor_leaves_out_the_nodes_it_names` also checks an
  unknown id with `derive_corridors` false and a single string (`TypeError`).

The gate review of parts A and B (fix wave). No plan 1 or plan 2 test changed, and no expectation of SR-01 moved.

- `tests/intralogistics/plant/test_round.py::test_revoking_a_started_mission_names_its_type` had the missions C slot
  revoke A-1's A mission in progress. That revocation now fails `not_permitted` before `mission_started`. The revoking
  slot is now the missions A and B slot, which decides as the test policy (`AppointmentNearest`) and revokes at the
  next pallet ready: same instant (625.3), rule, `rule_id` and type, with slot `missions_ab`. Cause: F-24, a missions
  slot decides only its own missions' types (M1).
- `tests/intralogistics/plant/test_round.py::test_the_round_asks_the_five_slots_in_the_order_of_f21` had the missions C
  slot revoke the B mission that the missions A and B slot had just given, which is now `not_permitted`. The test now
  runs at 900, the issue of a second order. Before that instant the slots are the test policies', with no C mission
  and no charge, so order 1 (one S1 pallet) has its area, its stocked pallet staged at (2, 10) and its truck docked
  since 640. At 900 the five slots each answer once: order 2 to `area-0.1`, a charge of B-2 (SR-02 with two B
  vehicles), a B mission of order 2, the C mission of order 1's staged pallet into its truck, a stay of A-1. The
  `decision.applied` sequence and the order of the questions are asserted as before. Cause: F-24 (M1).

Task 44 (management, dedication and charging in the plant). No plan 1 or plan 2 test changed, and no expectation of
SR-01 moved: the 171-event chronology, the SR-01 gate and the A, B and C phase tests pass unchanged with the trigger of
E-04 at activation.

- `tests/intralogistics/plant/test_round.py::test_the_rule_ids_cover_every_rule_the_plant_can_meet`: `PLANT_RULES`
  grows from 20 to 22 rules with the dedication's `dedicated_elsewhere` and `truck_dedicated` (F-03).
- `tests/intralogistics/plant/test_round.py::test_a_slot_is_asked_only_for_the_triggers_it_listens_to` asserted that
  the rest slot was never asked. It is now asked once, at 0, and the charging slot is asked at 0 too. Cause: E-04. The
  plant raises `VEHICLE_IDLE` for every vehicle at activation, and the rest and charging slots listen to it.

Task 43 (the yard, admission, C missions and departure). No plan 1 or plan 2 test changed.

- `tests/intralogistics/plant/test_intake.py::test_gate_sr01_runs_to_its_horizon_with_idle_slots` asserted
  `actual_arrival is None` for every order. It now asserts 1800, 2400 and 3000 s for orders 1 to 3 and None for orders
  4 and 5. Cause: T-01. A truck arrives at its order's actual arrival when that is before the horizon. The trucks of
  orders 4 and 5 are due at 3600 and 4200 s, at or after the horizon, and never arrive.
- `tests/intralogistics/plant/test_round.py::test_the_rule_ids_cover_every_rule_the_plant_can_meet`: `PLANT_RULES`
  grows from 17 to 20 rules with the C mission rules `truck_absent`, `wrong_truck` and `column_not_current`.
- `tests/intralogistics/plant/test_round.py::test_releasable_orders_and_the_controllers_triggers`: the controllers'
  triggers gain `MISSIONS_C_TRIGGERS`, because `test_controller` now fills missions C with `AssignmentNearest` instead
  of a slot that listens to nothing.

## Two-lane backbones

Task 37 (P3-D1, W39; companion G-36). The network is `plant_network(geometry, config)`
(`src/simulatte/intralogistics/plant/network.py`): every backbone node of interfaces A, B and C, from y = 0 to the top,
has capacity `BACKBONE_CAPACITY` (2), and every arc between consecutive backbone nodes passes. `backbone_lanes=1` gives
G-36 without P3-D1 and exists only for this evidence. The evidence is `tests/intralogistics/plant/test_backbones.py`.

### The traffic code P3-D1 relies on

- **Admission.** `HoldingsLedger.blockers` (`traffic_holdings.py`) decides it.
  - A node blocks a claim only when its other holders reach its capacity.
  - On a passing segment only the holders in the claim's direction count. They also count by length: the sum of their
    extents and the claimant's (`extent` = `length + min_gap`) against the segment's length. With length and gap 0, as
    in the reference scenarios, that test never trips.
  - On a segment that does not pass, a holder in the other direction blocks.
  - So a vehicle waiting on a backbone node holds one of the node's two places and no part of the segments next to it.
    Through traffic and a vehicle leaving a row can share the node and pass it on the arcs.
- **What a claim holds.** `TrafficNetwork.claim`, `_ahead` and `_reaches_dead_end` (`network.py`) decide it.
  - A leg holds its segment and its end node.
  - The leg onto a row's junction also holds the row's lane zone (hold-back), when the next leg enters the row.
  - The leg onto a dead end's root holds the rest of the route into the dead end (`D<g>`, `L<i>`, the parking and
    station paths).
  - A leg onto a corridor's port also holds the corridor when the next leg enters it.
- **When a zone is released.** `HoldingsLedger.releasing` frees a zone when its holder holds none of its members. The
  members are the row's 13 nodes and the 12 pairs between them, not the connector from the junction to the access node
  (W37). So the zone is freed when the vehicle leaving the row departs the access node, while it still holds the
  connector and its claim on the junction.
- **Deadlock.** `ReservationController._reduce` and `_detect` find the waiters that could not proceed even if every
  other vehicle released everything. `WaitOnly` resolves nothing, so `_unresolved` fails the run with
  `RunFailure("deadlock")`. Its `diagnosis.vehicles` names the reduced set, which includes a vehicle that waits only
  behind a deadlocked one.

### Results

Every scenario uses SR-01's generated network declared through `PlantNetwork.explicit()` under `ReservationController`
with `WaitOnly`. The components are bound by node id:

- the staging areas `area-0.0` and `area-0.1` on `SA0.0` and `SA0.1` (drop-offs from the left, pick-ups from the right);
- a source of four pallets on `W0:0` and a sink on `PB`;
- for the dock cases, a `Dock` on `D0` with a truck;
- the vehicles of one fleet, at a constant 1 m/s with load and unload times of 4 s and length 0;
- a coordinator without slots: the test's process calls the fleet's commands.

Every run is bounded by 100,000 SimPy steps and a horizon of 400 s. A run that does not fail ends quiescent.

| Test | One lane | Two lanes |
|---|---|---|
| `test_two_lane_backbones_break_the_waiter_cycle`: R in row 2 of `SA0.0`; W waits for it on `B:3` from 35.2; T comes off the aisle at `B:4` (40.9) down to `PB`; R leaves towards `W0:out` at 42 | `deadlock` at 46.5 naming R, T, W: T waits on `B:4` for `B:3` (W), R on `B:2` for `B:3` (W), W for `B:2` and the row | Every mission concludes; T has no wait at all and passes W on `B:3` at 41.7; W waits for the row on `B:3` (blocker R), then on `B:2` for the connector from 44.8 to 46.5, when R reaches `B:2` (W70) |
| `test_a_leaver_and_a_waiter_pass_head_on`: the same without T | `deadlock` at 46.5 naming R, W | W's mission concludes at 53.8; W waits as in the waiter cycle (W70) |
| `test_a_vehicle_leaving_a_dock_passes_a_vehicle_waiting_for_it`: L in the truck at `D0`; W waits on `C:3` (the neighbour of `C:4`) from 26.6; L sent to `PC` at 40 | `deadlock` at 42.5 naming L, W | L and W cross on the passing arc `C:3`–`C:4` at 43.3; both missions conclude (33.5, 63.4) |
| `test_two_waiters_on_one_backbone_node_do_not_close_a_cycle` (W71): occupants O1 (`SA0.0` row 3) and O2 (`SA0.1` row 1); waiters W1 and W2 on `B:4`; occupants leave towards `W0:out` at 80 | `deadlock` at 84.5 naming O1, W1, W2 (W2 waits on `W0:out`: `B:4` has one place) | No deadlock: W1 and W2 wait on `B:4` for `B:3` and `B:5`, move onto their junctions before their occupants reach them and need `B:4`, wait there for the connectors (W70); every mission concludes (W1, W2 at 91.8) |
| `test_a_pre_empted_rest_move_does_not_stop_on_the_junction_of_its_row`: M on a rest move down backbone C is given, on its way from `C:3` to `C:2`, a pick-up in row 2, which H holds and leaves by `C:2`; H at column 11 (M given column 10 at 9.0) or, `deep`, at column 2 (M given column 1 at 20.0) | `start_node` gives `C:2` without and `C:1` with `pick_up`; the move goes on to `C:1` and M's mission starts there; M waits for the row on `C:1` only; both conclude (33.7, 34.0; deep 55.1, 77.0) | Same prediction and stop node; M waits for the row on `C:1` (deep only: otherwise H has left the row before M gets there), then on `C:2` for the connector until H reaches `C:2` (W70); both conclude (33.5, 33.0; deep 55.1, 76.2) |

W69 leaves two cases open, which this test does not cover and the guide states:

- a make-way move whose goal is the junction;
- a vehicle that a make-way move leaves idle on a junction and that is then given a mission into that row.

The other limits of W69 stand as W69 states them:

- the move refuses every reaction while it waits on the junction;
- the first mission's announcement holds through revoke-and-reassign and `replace_pallet`;
- a stalled run, or a wait the traffic policy has already decided, keeps the junction.

**F1, ruled W70 (Davide, option (a)).** The brief stated that with two lanes "W waited on `B:3` and never on `B:2` or
`SA0.0:2.in`", and in the W69 case that "the waiter stands on the node before the junction". That does not hold:

- The lane zone does not cover the connector from the junction to the access node (W37). A vehicle leaving a row frees
  the zone when it departs the access node, while it still holds the connector and one of the junction's two places.
- So the waiter is admitted onto the junction and waits there for the connector until the leaver reaches the junction,
  whose two places hold both. In test 1 that is `B:2`, from 44.8 to 46.5.
- With SR-01's kinematics no wait starts on `B:2` in test 1, only because W arrives 0.03 s after R. The residual case
  shows the same waits on its junctions with those kinematics. Nothing rests on that coincidence.

The expectation is restated as W70. A vehicle waiting for an occupied row waits for the row (its zone) on the node before
the junction, never on the junction or the access node with the zone among what it still needs. Once the leaver has
left the row's access node, the waiter may stand on the junction and wait there for the connector only, held by the
leaver, until the leaver reaches the junction. `assert_w70` in `test_backbones.py` checks each of these in tests 1 and 2,
the two-lane W69 cases and the residual case. No deadlock follows from the wait on the junction in any of them.

**F2, ruled W71 (Davide, option (a)).** The brief stated that with two lanes the residual case (two waiters on `B:4` whose
occupants both leave through it) fails with `RunFailure("deadlock")` naming the four vehicles. It does not:

- Each waiter is admitted onto its junction (`B:3`, `B:5`) as soon as its occupant departs the access node (W70).
  `test_two_waiters_on_one_backbone_node_do_not_close_a_cycle` checks that each waiter reaches its junction before its
  occupant does, that is before the occupant needs `B:4`.
- `B:4` empties and every mission concludes (W1 and W2 at 91.8).
- In scratch runs the same happened with the occupants leaving at 80 and 95, and with SR-01's kinematics.

With one lane the case deadlocks among O1, W1 and W2 at 84.5. The test is renamed and asserts both outcomes (W71).

**The residual of P3-D1 stands in general** (the stage's review, fix round 1). The plan's example does not close a cycle,
but two adjacent backbone nodes filled to capacity by vehicles that wait for one another do, with or without a row.
Two tests in `test_backbones.py` pin it with two lanes:

- `test_four_vehicles_head_on_across_two_backbone_nodes_deadlock`, with no row. X1 and X2 go up backbone B to `B:4`, Y1
  and Y2 come down to `B:0`, all on rest moves. X1 and X2 fill `B:3` and wait for `B:4`; Y1 and Y2 fill `B:4` and wait
  for `B:3`. The run fails with `deadlock` at 12.4 naming X1, X2, Y1 and Y2. With one lane it deadlocks at the same
  instant among X1, X2 and Y2; Y1, still moving behind Y2, is not yet a waiter. The reviewer found the deadlock for
  shifts of the Y pair from -1.2 s to +0.3 s.
- `test_a_waiter_whose_junction_is_full_closes_a_cycle_through_a_row`, through a row. W1 waits on `B:4` for row 3 of
  `SA0.0`, which O1 holds. When O1 frees the zone, X already holds the second place of the junction `B:3`, so W1 is
  not admitted onto it: W70's mechanism needs a free place. Y fills `B:4` beside W1 and waits for `B:3`, X waits for
  `B:4`, and O1 comes out onto `B:3` and waits for `B:4`. The run fails with `deadlock` at 64.5 naming O1, W1, X and Y.
  With one lane the same four deadlock earlier, at 62.7, with O1 still on the access node.

The two examples above need four vehicles on one backbone. A backbone node filled by two vehicles waiting for a
single-place neighbour that a third vehicle holds while waiting for that node needs three. The re-review of this task
found one, pinned by `test_three_vehicles_close_a_cycle_on_a_two_lane_backbone_node` (the final review's fix wave), with
no row:

- V stands idle on `W0:out`. At 10, P (on `B:0`) and Q (on `B:7`) are sent to rest on `W0:in`, through `B:4` and
  `W0:out`. They fill the two places of `B:4` and wait for `W0:out`, held by V (stuck waits from 12.4 and 12.8).
- At 20, V is sent to rest on `B:0`, through `B:4`, and waits for `B:4`: a third that waits for that node.
- Two lanes: the run fails with `deadlock` at 20.0 naming P, Q and V. With one lane the same three deadlock at the
  same instant, P waiting on `B:3` for `B:4`, which Q holds.

Three vehicles of the fleets that use one backbone are possible in SR-03A (four AB vehicles on backbones A and B), not
in SR-01, SR-02 or SR-04 (table below). The four-vehicle head-on reproduction and the three-vehicle one involve no row,
so the reference mission policies' row rule (W59, F-34) does not exclude them: rest moves under `WaitOnly` suffice.
None of the three reproductions was run under `StandardTrafficPolicy`.

### Vehicles per backbone

| Scenario | A | B | C | Three or more vehicles on one backbone |
|---|---|---|---|---|
| SR-01, SR-02 | 1 (fleet A) | 1 (fleet B) | 1 (fleet C) | no: the residual cannot form |
| SR-03A | 4 AB vehicles, shared over A and B | the same 4 | 2 (fleet C) | possible on A or B: the residual can form |
| SR-04 | 2 (fleet A) | 2 (fleet B) | 2 (fleet C) | no: the residual cannot form |

Under separate management fleets A and B keep to their own interfaces (lines and the left accesses for A; the right
accesses and the rows' left side for B). Fleet C keeps to backbone C, the rows' right side and the docks.

## SR-01 order 1 chronology

Task 39 (AC-55, P3-D11), derived on 2026-12-06 before any plant code was read, written or run. It is the reference
that Task 47 compares the run of SR-01 with: Task 47 may add an explanation of a difference here, never change a
value. The table as data is `tests/intralogistics/plant/fixtures/sr01_order1_chronology.json` (171 events in the
derived order, the tolerance `1e-9` and the rule for simultaneous events beside them, the area assignment, the
batches, the eighteen missions with vehicle, pallet, origin and destination, and the counts).

### Method

The inputs are SR-01's values, geometry and network (companion §16.1) with Task 37's node ids; the rules of §3 and §5
to §15; and the generic mechanics of plans 1 and 2, read in the generic code (not in `plant/`) where the companion
leaves the mechanism to them. The run was followed event by event for the three vehicles `A-1`, `B-1` and `C-1` and the
line: every route by node ids with lengths from the coordinates, every travel time from the trapezoidal profile, every
service from K-04 and T-06, every decision from the order of F-21 and the policies, and every claim of the
reservation controller where two vehicles meet, to find the waits. Python served only as a calculator (exact
fractions). Every time is a sum of tenths and terminates; no route of order 1 is shorter than 2 m, so the case
`2 sqrt(L / a)` never occurs, and no service of order 1 is above level 0, so K-04's vertical times are all zero.

Generic code read, and for what: `kinematics.py` (`plan_run`, `arc_profile`, `backward_pass`: the trapezoid);
`travel.py` (`_Trip.run`, `_start_run`, `_wants_claim`, `_capped`, `_claim_ahead`, `_wait`, `_move`: when claims are
asked for, where a refused claim stops the vehicle, when nodes and segments are released); `network.py`
(`_derive_branches`, `_derive_corridors`, `claim`, `_ahead`, `_reaches_dead_end`: what a claim holds);
`reservation.py` and `traffic_holdings.py` (`request`, `_scan`, `_gating`, `blockers`, `needed`, the release of a
corridor through its exit port, the stuck rule); `mission.py` (`_mission`, `_service`, `_conclude`, `head`, `_travel`);
`rack.py` (`service`, the slot index), `dock.py` (`Truck.service`, `_bed_time`), `staging.py` (the position index);
`coordinator.py` (`_settle`, `_decide`, `_end_round`), `view.py` (vehicle order), `policies.py` (`NearestParking`) and
`fleet.py` (the default `lookahead_margin`).

### Assumptions, each with its rule

1. Motion (G-37, design §5.7; `plan_run`): `v = 1`, `a = d = 0.5`; a travel of length `L >= v² / a = 2` with no stop
   takes `L / v + v / a = L + 2` s. A run is planned to the claim horizon and a vehicle asks for claims at every node
   event until the horizon lies at least the look-ahead `v² / 2d + lookahead_margin = 1` m beyond the end of the next
   arc (`_start_run`, `_wants_claim`); the builder of Task 38 passes no margin and `Fleet`'s default is 0. So a vehicle
   whose claims are all granted at once never brakes before the end of its travel, and a vehicle whose first claim
   is refused at rest waits where it stands. Nodes are released at departure and segments at arrival (vehicle length
   and gap 0, `_move`).
2. What a claim holds (`network.py`): a leg's segment and end node; the whole rest of the route when it enters a
   dead-end branch (`L1`, `D0`, the parking and station paths); the row's lane zone with the leg onto its junction
   (hold-back, G-34); and a corridor with the leg that enters it. SR-01's network has exactly one corridor,
   `corridor:W0:0`, the aisle chain `A:1`, `W0:in`, `W0:0` ... `W0:5`, `W0:out`, `B:4` (interior nodes of capacity 1
   and degree 2, non-passing two-way arcs, no node of a row: `_derive_corridors`, ruling R1 and W67). A vehicle holds
   it in its direction from the leg that enters it until it passes the port it leaves by; a claim in the other
   direction is refused while another vehicle holds it (`HoldingsLedger.blockers`); vehicles in one direction share
   it. G-36 does not mention corridors: they are the generic traffic controller's, which the plant uses with its
   defaults (`ReservationController(env, graph, node_capacity, policy)`, plan 3a Task 38).
3. The round (F-21, `Coordinator._settle`): physical updates first; then production assignment (P-03, P-04) and
   admission (T-03); then the slots in the order area assignment, missions A and B, missions C, rest, one decision
   per answer, the pass repeated while a slot decided; then the ready vehicles start, in the coordinator's fleet order
   (A, B, C: the builder adds the fleets in that order; `View._vehicles`).
4. A vehicle on its own parking node is not moved by `NearestParking` ("A vehicle that stands on the node of a parking
   area of its fleet and need not move stays", `policies.py`): `A-1`, `B-1` and `C-1` wait on `PA`, `PB` and `PC` from
   0 (F-05, R-01). A vehicle that ends a mission on a service node with no work is sent to its parking area (F-13).
5. Production (P-01 to P-05, plan 3b Task 40): order 1 is released at its issue, 600 = 1800 − 1200; its batch S1 is
   assigned to `stand-L1` in the settle pass of 600 (one draw of `plant.line_choice`, one free line, so `L1`); a pallet
   is created 5 s after its production starts; the next pallet starts at the end of the A base pick-up; after the
   last pick-up of S1 (698.9) the line is free and S2 is assigned and started in the same instant's settle pass.
6. Area assignment (A-10 to A-12): at 600 order 1 is the only eligible order and both areas are free; `AssignAtRelease`
   and the test policy give it `area-0.0` (the first by (dock, area)) of `dock-D0`, sequence 1. Column 11 is open from
   the assignment; column 10 opens at the third drop-off of column 11 (A-31).
7. Services: a pick-up at the line, a rack service at level 0 and a staging service are the base time, 4 s (K-04;
   `Rack.service` gives no phase at height 0); an A mission concludes at the end of its base drop-off (no descent at
   level 0), a B mission at the end of its drop-off. The truck service of a C mission (T-06; `Truck.service`): travel
   in `(13.6 / 2) / v_max = 6.8` s, base drop-off 4 s (the pallet is in the truck at its end), travel out 6.8 s, after
   which the mission concludes.
8. Lanes (A-20, G-34): a vehicle enters a row from its fleet's side and leaves by the side it entered (`head`); a B
   drop-off route ends `SA0.0:r.in`, `SA0.0:r.1` ... `SA0.0:r.c`, a C pick-up route `SA0.0:r.out`, `SA0.0:r.11` ...
   `SA0.0:r.c`. A row is only ever claimed while its zone is free (below), so no lane wait arises.
9. The truck of order 1 arrives at `actual_arrival = appointment + deviation = 1800` (T-01) and enters `dock-D0` at
   once: the dock is free and order 1 is first in its queue (T-02, T-03).
10. Ids: pallets `pallet-1` to `pallet-6` in creation order; rack slots `rack-W0/<index>` with index
    `((vertical × 2) + side) × 2 + level` (`Rack`, sides left then right); staging positions `area-0.0/<(r − 1) × 11 +
    c − 1>`; truck positions `truck-order-1/<k>`, the first free position (plan 3b's `truck_position`). The A and B
    missions are the run's first twelve, `mission-1` to `mission-12` in confirmation order (A1 1, A2 2, B1 3, A3 4, B2
    5, A4 6, A5 7, B3 8, A6 9, B4 10, B5 11, B6 12).
11. Nothing after order 1's B phase touches its C phase. Order 2 (issued 1200) is assigned `area-0.1` and served by
    `A-1` and `B-1` on the aisle, backbone B and `area-0.1`'s rows; order 3 (issued 1800) waits for an area and its
    production uses `A-1`, `L1` and the aisle only; order 2's truck arrives at 2400, after order 1's has left. From
    1800 `C-1` alone uses backbone C, `area-0.0`'s rows from the right and `D0`. Order 3 gets `area-0.0` at 2023.3 and
    its first B mission goes to row 3 by backbone B, while `C-1` leaves row 1 to the right.

### The brief's first lines, checked

Every line holds: issue 600; release 600; `area-0.0` of `dock-D0` at 600 with sequence 1; batch (order-1, S1) of 4 on
`stand-L1` at 600, then (order-1, S2) of 2 after it, at 698.9 (added here); pallet 1 created at 605; A mission 1
confirmed and started at 605 by `A-1` from `PA` along `PA`, `A:park`, `A:base-`, `A:0`, `A:1`, `L1` (1 + 2 + 1 + 2.8 +
2.5 = 9.3 m, 11.3 s), at `L1` at 616.3, pallet on board at 620.3 (pallet 2 started then, ready at 625.3); loaded along
`L1`, `A:1`, `W0:in`, `W0:0` (2.5 + 2.5 + 0.6 = 5.6 m, 7.6 s) at 627.9; level 0 drop-off into `rack-W0/0`, pallet in
the slot and mission concluded at 631.9. No correction was needed.

### The test policies choose as the reference policies

For every decision that touches order 1, the test policies of plan 3b choose what the reference policies of §15 did
when this chronology was derived: A requests before B requests, and no aisle rule. The test policies keep that order and
choose so with W77's aisle rule off (`test_controller(config, aisle_rule=False)`, as the chronology test runs).
Amended 2026-12-06 (W77, W78): the named reference policies of plan 4 now carry the aisle rule and serve one queue by
opening time, so they no longer match this derivation in the order of decisions within an instant or in the mission
numbering (at 631.9 B1, opened at 600, comes before A2); plan 4 derives its own chronology with the rule on. The
bullets below describe the derivation's policies.

- Area assignment, `AssignAtRelease` and `ReleaseFirstFree`: one decision, at 600 (assumption 6); both take the
  eligible orders by (appointment, sequence) and the first free area by (dock, area).
- Storage, `RandomNearestSlot` and `NearestSlotFirst`: the nominal time from `L1` is the route distance divided by
  `v_loaded_A` plus the level's lift time: `W0:0` level 0 5.6 s, `W0:1` level 0 6.5 s, `W0:2` level 0 7.4 s, `W0:3`
  level 0 8.5 s, `W0:0` level 1 9.0 s, ... At each of the six decisions the free slots of least nominal time are the
  free sides of one node and level (`W0:0` level 0 at 605, 631.9, 664.1 and 724.8; `W0:1` level 0 at 687.3 and
  748.9): the reference draws a side, the test policy takes the smaller index. The side changes no route, no service
  and no later choice, since the count of free slots per node and level is the same either way and retrieval chooses
  by entry time, not by slot. Node, level and every time agree; only the slot index may differ (open point 3).
- Retrieval, `FifoPallet` and `OldestPallet`: the available pallet of the SKU with the earliest warehouse entry; the
  entries of order 1's pallets are distinct, so there is no tie.
- Missions A and B, `ByAppointmentNearestVehicle` and `AppointmentNearest`: one vehicle per fleet, so "nearest" chooses
  nothing; both served A requests before B requests when this was derived (W78 has since changed the named policy's
  order, see above), one mission per answer and no queue; at 631.9 both answer A2 and then B1. At most one pallet of order 1 waits on the line at a time, and the B requests are taken by appointment and
  composition order with positive residual; every decision listed below is the only one available at its instant.
- Missions C, `ByAssignmentNearestVehicle` and `AssignmentNearest`: one truck at the dock, the pallets of the current
  column by decreasing row, one C vehicle (management `shared`: no dedication).
- The row rule of the reference mission policies (F-34, W59), which the test policies do not apply, never binds for
  order 1. A row is held for `v` while another live mission has its staging-side position in it or another vehicle
  stands in it. During the B phase (631.9 to 979.8) the six B missions are confirmed one after another, each at the
  conclusion of the previous, and no other vehicle enters `area-0.0` (`C-1` stays on `PC` until 1800, order 2 uses
  `area-0.1`); `B-1` standing in the row it has just served does not hold it for itself. During the C phase (1800 to
  2052.3) the six C missions are again consecutive, `B-1` has left `area-0.0` at 979.8, and order 3 is assigned
  `area-0.0` only at 2023.3, after C6 was confirmed (2007.9). So every row a reference policy names for order 1 is free
  of other missions and vehicles.
- Rest (`NearestParking`), traffic (`WaitOnly`) and routing (`ShortestDistanceRouter`) are the same objects in both
  controllers. Every route of order 1 is the only shortest one.

### Routes of order 1's missions

Lengths in metres, times in seconds from rest to rest (`L + 2`). Backbone steps on B and C are 0.4 (`:0` to `:1`) and
0.8; the aisle from `W0:0` to `W0:out` is 0.9, 0.9, 1.1, 0.9, 0.9, 0.6 (5.3 m; 4.4 m from `W0:1`); positions are
1.2 m apart and 0.8 m from their access nodes.

| Travel | Nodes | Length | Time |
|---|---|---|---|
| A1 unloaded | `PA`, `A:park`, `A:base-`, `A:0`, `A:1`, `L1` | 9.3 | 11.3 |
| A loaded to `W0:0` (A1, A2, A3, A5) | `L1`, `A:1`, `W0:in`, `W0:0` | 5.6 | 7.6 |
| A loaded to `W0:1` (A4, A6) | `L1`, `A:1`, `W0:in`, `W0:0`, `W0:1` | 6.5 | 8.5 |
| A unloaded from `W0:0` (A2, A3, A4, A6) | `W0:0`, `W0:in`, `A:1`, `L1` | 5.6 | 7.6 |
| A unloaded from `W0:1` (A5) | `W0:1`, `W0:0`, `W0:in`, `A:1`, `L1` | 6.5 | 8.5 |
| B1 unloaded | `PB`, `B:park`, `B:base-`, `B:0`, `B:1`, `B:2`, `B:3`, `B:4`, `W0:out`, `W0:5`, `W0:4`, `W0:3`, `W0:2`, `W0:1`, `W0:0` | 14.6 | 16.6 |
| B1 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `SA0.0:3.in`, `SA0.0:3.1` ... `SA0.0:3.11` | 23.9 | 25.9 |
| B2 unloaded | `SA0.0:3.11` ... `SA0.0:3.1`, `SA0.0:3.in`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 23.9 | 25.9 |
| B2 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `B:2`, `SA0.0:2.in`, `SA0.0:2.1` ... `SA0.0:2.11` | 24.7 | 26.7 |
| B3 unloaded | `SA0.0:2.11` ... `SA0.0:2.in`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 24.7 | 26.7 |
| B3 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `B:2`, `B:1`, `SA0.0:1.in`, `SA0.0:1.1` ... `SA0.0:1.11` | 25.5 | 27.5 |
| B4 unloaded | `SA0.0:1.11` ... `SA0.0:1.in`, `B:1`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:1` | 24.6 | 26.6 |
| B4 loaded | `W0:1` ... `W0:out`, `B:4`, `B:3`, `SA0.0:3.in`, `SA0.0:3.1` ... `SA0.0:3.10` | 21.8 | 23.8 |
| B5 unloaded | `SA0.0:3.10` ... `SA0.0:3.in`, `B:3`, `B:4`, `W0:out` ... `W0:0` | 22.7 | 24.7 |
| B5 loaded | `W0:0` ... `W0:out`, `B:4`, `B:3`, `B:2`, `SA0.0:2.in`, `SA0.0:2.1` ... `SA0.0:2.10` | 23.5 | 25.5 |
| B6 unloaded | `SA0.0:2.10` ... `SA0.0:2.in`, `B:2`, `B:3`, `B:4`, `W0:out` ... `W0:1` | 22.6 | 24.6 |
| B6 loaded | `W0:1` ... `W0:out`, `B:4`, `B:3`, `B:2`, `B:1`, `SA0.0:1.in`, `SA0.0:1.1` ... `SA0.0:1.10` | 23.4 | 25.4 |
| C1 unloaded | `PC`, `C:park`, `C:base-`, `C:0`, `C:1`, `C:2`, `C:3`, `SA0.0:3.out`, `SA0.0:3.11` | 9.3 | 11.3 |
| C1 loaded | `SA0.0:3.11`, `SA0.0:3.out`, `C:3`, `C:4`, `D0` | 6.6 | 8.6 |
| C2 unloaded and loaded | `D0`, `C:4`, `C:3`, `C:2`, `SA0.0:2.out`, `SA0.0:2.11` and back | 7.4 | 9.4 |
| C3 unloaded and loaded | `D0`, `C:4`, `C:3`, `C:2`, `C:1`, `SA0.0:1.out`, `SA0.0:1.11` and back | 8.2 | 10.2 |
| C4 unloaded and loaded | `D0`, `C:4`, `C:3`, `SA0.0:3.out`, `SA0.0:3.11`, `SA0.0:3.10` and back | 7.8 | 9.8 |
| C5 unloaded and loaded | `D0`, `C:4`, `C:3`, `C:2`, `SA0.0:2.out`, `SA0.0:2.11`, `SA0.0:2.10` and back | 8.6 | 10.6 |
| C6 unloaded and loaded | `D0`, `C:4`, `C:3`, `C:2`, `C:1`, `SA0.0:1.out`, `SA0.0:1.11`, `SA0.0:1.10` and back | 9.4 | 11.4 |
| Each C truck service | inside `truck-order-1`: 6.8 m in, base drop-off, 6.8 m out (13.6 m of bed, E-02) | 13.6 | 17.6 |
| `A-1` to rest after A6 (not a mission) | `W0:1`, `W0:0`, `W0:in`, `A:1`, `A:0`, `A:base-`, `A:park`, `PA` | 10.8 | 12.8 |
| `B-1` to rest after B6 (not a mission) | `SA0.0:1.10` ... `SA0.0:1.in`, `B:1`, `B:0`, `B:base-`, `B:park`, `PB` | 18.5 | 20.5 |

### Derived table

Order, production, area and truck:

| Time | Event |
|---|---|
| 600 | `order-1` issued and released; batch (order-1, S1) of 4 assigned to `stand-L1`, pallet 1 started; `order-1` assigned to `area-0.0` of `dock-D0`, sequence 1 |
| 605, 625.3, 648.5, 687.0, 710.2, 748.6 | the six ends of production: `pallet-1` to `pallet-6` created on `stand-L1` (started at 600, 620.3, 643.5, 682.0, 705.2, 743.6) |
| 705.2 | batch S1 completed at the pick-up of `pallet-4`; batch (order-1, S2) of 2 assigned to `stand-L1`, `pallet-5` started |
| 766.8 | batch S2 completed at the pick-up of `pallet-6` |
| 805.2 | column 10 of `area-0.0` opened (third drop-off of column 11) |
| 1800 | `truck-order-1` arrives and enters `dock-D0` (no yard wait) |
| 1896.1 | column 11 done (pick-up of C3) |
| 2023.3 | last C pick-up (C6): column 10 done, `area-0.0` freed (A-13) |
| 2045.5 | last drop-off into the truck (C6) |
| 2052.3 | `C-1` exits the truck (C6 concluded); the truck departs; `order-1` complete, `loading_end` 2052.3, 347.7 s before its deadline 2400 |

Missions (confirmation and start are the same instant for all eighteen; "at origin" and "at destination" are the
arrivals at the service nodes, where the service starts at once: no lock is ever taken; for C "at destination" is the
arrival at `D0` and the start of the travel in, which ends 6.8 s later):

| Mission | Pallet | Vehicle | From, to | Confirmed, started | At origin | On board | At destination | Placed | Concluded |
|---|---|---|---|---|---|---|---|---|---|
| A1 | `pallet-1` S1 | `A-1` | `stand-L1/0`, `rack-W0/0` (`W0:0`, level 0) | 605 | 616.3 | 620.3 | 627.9 | 631.9 | 631.9 |
| A2 | `pallet-2` S1 | `A-1` | `stand-L1/0`, `rack-W0/2` (`W0:0`, level 0) | 631.9 | 639.5 | 643.5 | 666.4 | 670.4 | 670.4 |
| A3 | `pallet-3` S1 | `A-1` | `stand-L1/0`, `rack-W0/0` (`W0:0`, level 0) | 670.4 | 678.0 | 682.0 | 689.6 | 693.6 | 693.6 |
| A4 | `pallet-4` S1 | `A-1` | `stand-L1/0`, `rack-W0/4` (`W0:1`, level 0) | 693.6 | 701.2 | 705.2 | 727.1 | 731.1 | 731.1 |
| A5 | `pallet-5` S2 | `A-1` | `stand-L1/0`, `rack-W0/2` (`W0:0`, level 0) | 731.1 | 739.6 | 743.6 | 751.2 | 755.2 | 755.2 |
| A6 | `pallet-6` S2 | `A-1` | `stand-L1/0`, `rack-W0/6` (`W0:1`, level 0) | 755.2 | 762.8 | 766.8 | 788.5 | 792.5 | 792.5 |
| B1 | `pallet-1` | `B-1` | `rack-W0/0`, `area-0.0/32` (`SA0.0:3.11`) | 631.9 | 648.5 | 652.5 | 678.4 | 682.4 | 682.4 |
| B2 | `pallet-2` | `B-1` | `rack-W0/2`, `area-0.0/21` (`SA0.0:2.11`) | 682.4 | 708.3 | 712.3 | 739.0 | 743.0 | 743.0 |
| B3 | `pallet-3` | `B-1` | `rack-W0/0`, `area-0.0/10` (`SA0.0:1.11`) | 743.0 | 769.7 | 773.7 | 801.2 | 805.2 | 805.2 |
| B4 | `pallet-4` | `B-1` | `rack-W0/4`, `area-0.0/31` (`SA0.0:3.10`) | 805.2 | 831.8 | 835.8 | 859.6 | 863.6 | 863.6 |
| B5 | `pallet-5` | `B-1` | `rack-W0/2`, `area-0.0/20` (`SA0.0:2.10`) | 863.6 | 888.3 | 892.3 | 917.8 | 921.8 | 921.8 |
| B6 | `pallet-6` | `B-1` | `rack-W0/6`, `area-0.0/9` (`SA0.0:1.10`) | 921.8 | 946.4 | 950.4 | 975.8 | 979.8 | 979.8 |
| C1 | `pallet-1` | `C-1` | `area-0.0/32`, `truck-order-1/0` | 1800 | 1811.3 | 1815.3 | 1823.9 | 1834.7 | 1841.5 |
| C2 | `pallet-2` | `C-1` | `area-0.0/21`, `truck-order-1/1` | 1841.5 | 1850.9 | 1854.9 | 1864.3 | 1875.1 | 1881.9 |
| C3 | `pallet-3` | `C-1` | `area-0.0/10`, `truck-order-1/2` | 1881.9 | 1892.1 | 1896.1 | 1906.3 | 1917.1 | 1923.9 |
| C4 | `pallet-4` | `C-1` | `area-0.0/31`, `truck-order-1/3` | 1923.9 | 1933.7 | 1937.7 | 1947.5 | 1958.3 | 1965.1 |
| C5 | `pallet-5` | `C-1` | `area-0.0/20`, `truck-order-1/4` | 1965.1 | 1975.7 | 1979.7 | 1990.3 | 2001.1 | 2007.9 |
| C6 | `pallet-6` | `C-1` | `area-0.0/9`, `truck-order-1/5` | 2007.9 | 2019.3 | 2023.3 | 2034.7 | 2045.5 | 2052.3 |

Each mission is confirmed at the instant its vehicle becomes free with a request it can serve: `A-1` always finds the
next pallet already on the line (ready 625.3, 648.5, 687.0, 710.2, 748.6 before the conclusions at 631.9, 670.4,
693.6, 731.1, 755.2), and `B-1` always finds the next pallet of the order already in the rack (entered 670.4, 693.6,
731.1, 755.2, 792.5 before the conclusions at 682.4, 743.0, 805.2, 863.6, 921.8). No vehicle of order 1 is on a rest
move when it is given a mission, so no move is pre-empted (F-14, W47, W69). `A-1` goes to rest after A6 (792.5 to
`PA` at 805.3) and `B-1` after B6 (979.8 to `PB` at 1000.3); neither is part of order 1's table. (The A rows, the
production ends from `pallet-4` on and the batch rows above are those of W72; see "W72: the aisle's zone in order 1"
below.)

### Waits

As derived on Task 37's network (superseded by W72 below): three traffic waits, all of `A-1` at rest on `L1` after a
pick-up, each for `corridor:W0:0`: its first loaded claim
(`L1` to `A:1`, with the corridor eastbound that the next leg enters) is refused while `B-1` holds the corridor
westbound, from the claim of its unloaded travel's leg `B:3` to `B:4` until it claims the corridor eastbound at the end
of its pick-up in the aisle; that claim is granted, and in the same scan `A-1`'s (same direction).

Since W72 each wait is for `aisle:W0` and ends when `B-1` leaves the aisle's zone by `W0:out`, 6.3 s after the end of
its pick-up; the table below gives the W72 values, and the paragraph after it the original near cases with the W72
ones beside them.

The node column is where `A-1` stands; the generic `traffic.wait_started` records `node = A:1`, the next node of the
route (`reservation.py`, `_stop`), and names the vehicle, where the fixture's subject is the mission.

| Wait | Vehicle, node | From | To | Length | Blocker and cause |
|---|---|---|---|---|---|
| A2 | `A-1`, `L1` | 643.5 | 658.8 | 15.3 | `B-1` (B1) holds `aisle:W0` from 637.3 (claimed at `B:1`) through its pick-up at `W0:0`, 648.5 to 652.5, until it leaves `W0:out` at 658.8 |
| A4 | `A-1`, `L1` | 705.2 | 718.6 | 13.4 | `B-1` (B2) from 696.2 (claimed at `SA0.0:3.in`) through its pick-up at `W0:0`, 708.3 to 712.3, until 718.6 |
| A6 | `A-1`, `L1` | 766.8 | 780.0 | 13.2 | `B-1` (B3) from 756.8 (claimed at `SA0.0:2.in`) through its pick-up at `W0:0`, 769.7 to 773.7, until 780.0 |

No other claim is refused. The near cases, with their margins: `B-1`'s westbound corridor claims (637.3, 696.2,
756.8) come after `A-1`, westbound too, has passed `A:1` and released the corridor (636.0, 691.4, 753.0), and would be
compatible earlier (same direction); `A-1`'s westbound claims at its conclusions (664.1, 724.8, 786.2) come after
`B-1`, eastbound, has passed `B:4` (661.3, 721.1, 782.5). When `A-1` follows `B-1` eastbound after a grant it claims
`W0:0` and `W0:1` from `A:1` (656.0, 715.8, 777.2), after `B-1` has left them (652.5; `W0:1` at 714.197 and
775.597), so no node or segment is ever held by both. None of the three waits is stuck (`B-1` moves or serves
throughout), so no `traffic.wait_stuck`. No operational wait: no rack vertical is served by two vehicles at once and
`C-1` is alone at the truck. No lane wait: each row's zone is free when it is claimed, and `B-1` and `C-1` are never
in `area-0.0` at the same time (B phase ends 979.8, C phase starts 1800). The truck waits 0 s in the yard and stays
252.3 s at the dock. Waits of pallets for a vehicle (not traffic): on the line from ready to the start of the A
pick-up 11.3, 14.2, 23.2, 14.2, 29.4, 14.2 s; in the rack from entry to the B mission's confirmation 0, 18.3, 55.7,
80.4, 114.7, 135.6 s. Since W72: `B-1`'s claims of `aisle:W0` (637.3, 696.2, 756.8) come after `A-1` has left the zone
by `W0:in` (633.449, 695.149, 756.749: 3.85, 1.05 and 0.05 s before); `A-1`'s loaded claims at 620.3, 682.0 and 743.6
are granted, `B-1` having left the zone at 658.8 and 718.6 (and never entered it before 637.3); no node or segment is
held by both; the line waits are 11.3, 14.2, 29.5, 14.2, 29.4, 14.2 s and the rack waits 0, 12.0, 49.4, 74.1, 108.4,
129.3 s.

### Counts and simultaneous events

Counts: 1 area assignment, 2 batches, 6 pallets (4 S1, 2 S2), 6 A, 6 B and 6 C missions (each confirmed, started and
concluded once), 3 traffic waits (35.6 s as derived, 41.9 s since W72, all `A-1`), 0 stuck waits, 0 operational waits, 0 lane waits, 1 truck with 6
pallets, 1 departure.

Order within an instant, by the rules: the physical update and what its process does next (a pick-up end, then the
travel that starts from it, with a wait that opens or ends in it), then the settle pass's fixed rules (production
assignment, then admission), then the round's decisions in slot order, then the starts of ready vehicles. So at 631.9:
`pallet-1` placed, A1 concluded, A2 confirmed, B1 confirmed, A2 started, B1 started (the starts in fleet order, by
the code); at 643.5, 705.2 and 766.8 (698.9 and 760.5 as derived): the pick-up end, batch completed (705.2, 766.8), the
wait started, then (705.2) batch S2 assigned and `pallet-5` started; at 652.5, 712.3 and 773.7: `B-1`'s pick-up end;
since W72 `A-1`'s wait ends alone at 658.8, 718.6 and 780.0, when `B-1` leaves `W0:out` and releases the zone (as
derived, it ended at the pick-up end, granted by `B-1`'s claim); at 805.2: B3 placed, column 10 opened, B3 concluded, B4 confirmed and started; at
1800: truck arrived, admitted, C1 confirmed and started; at 1896.1: C3 on board, column 11 done; at 2023.3: C6 on
board, column 10 done, `area-0.0` freed; at each C drop-off: pallet placed, then leaving; at 2052.3: C6 concluded, the
truck departed, the order completed.

Two kinds of order are in that list. The orders fixed by F-21 and W50 (physical updates before the settle pass,
production assignment before admission, decisions in slot order, starts after the decisions) and by causality (a grant
after the claim that frees it, a conclusion after its drop-off) are compared exactly. Six groups are ordered only on
the assumption that the plant does that work in the holders' `picked_up` and `dropped_off` hooks, at the end of the
base pick-up and drop-off (`mission.py`, `_service`), rather than at settle; no rule fixes them, and the fixture lists
them under `assumed_order`:

| Time | Order assumed from the plant's hook placement |
|---|---|
| 643.5 | `production.started` (`pallet-3`) before `traffic.wait_started` (A2) |
| 705.2 (698.9 as derived) | `batch.completed` (S1) before `traffic.wait_started` (A4) |
| 766.8 (760.5 as derived) | `batch.completed` (S2) before `traffic.wait_started` (A6) |
| 805.2 | `column.opened` (10) between B3's `mission.placed` and `mission.concluded` |
| 1896.1 | `column.done` (11) after C3's `mission.picked_up` |
| 2023.3 | `column.done` (10) and `area.freed` after C6's `mission.picked_up` |

One coincidence is not ordered by the rules: at 648.5 `pallet-3` is created
(production started at 643.5) and `B-1` arrives at `W0:0` (B1), two chains with no causal link; the fixture lists them
as an unordered pair.

### Open points

1. The look-ahead margin (closed). The derivation takes `lookahead_margin = 0` (`Fleet`'s default; Task 38's builder
   passes none). A larger look-ahead only makes claims earlier, and an earlier claim never slows a vehicle, so no time
   of the table changes, with one bound: above a margin of 4 m, `B-1`'s first claims from `PB` at 631.9 reach the leg
   `B:3` to `B:4`, which names the corridor westbound, at the instant `A-1` turns west at `W0:0`, and the outcome then
   depends on the order in which the two start in that round. Up to 4 m it does not.
2. The corridor is the generic controller's mechanism, not a companion rule (G-36 names nodes and connections only).
   Without it `A-1` would advance to `W0:in` and wait there for `W0:0`. What depends on the derived corridor: A2, A4
   and A6 from their wait's end on; the confirmations (and starts) of A3, A5 and A6; the production of pallets 3 to 6;
   batch S1 completed and S2 assigned at 698.9, S2 completed at 760.5; the rack entries of pallets 2 to 6; and the
   choice of `W0:1` for A4 and A6. All B and C times and everything from 805.2 on do not depend on it. If Task 47
   finds the plant built without corridor derivation, that is a difference to explain, not a value to change.
3. Slot ids. The fixture's rack slots are the test policy's (smaller index among equal nominal times). A run with the
   reference `RandomNearestSlot` (plan 4's regression) may name the other side of the same node and level in each of
   the six decisions; nodes, levels and times are unchanged.
4. Truck positions. The companion gives a truck no internal positions (W38); the fixture's `truck-order-1/0` to `/5`
   assume plan 3b's `truck_position`, the first free position. No time depends on it.
5. The start order of two vehicles in one round (A-1 before B-1 at 631.9) and the ids `mission-1` to `mission-12` come
   from the code (fleet order, the environment's mission counter), not from a rule; the generic ids of C1 to C6 depend
   on how order 3's A missions interleave with them and are not derived. The independent review derives them as
   `mission-25`, `-28`, `-31`, `-33`, `-35`, `-36`, assuming order 2 makes exactly 12 missions before 1800; this is not
   binding, and the fixture keeps their ids null.
6. The pair at 648.5 (see "Counts and simultaneous events") is unordered; float sums may also separate its two times
   by less than the tolerance.
7. The fixture's event names are labels for the derived facts (for example `mission.picked_up` for "pallet on board",
   `mission.placed` for the end of the base drop-off, `truck.travel_in_ended`); Task 47 maps them to the events the
   plant records. The subject of `traffic.wait_started` and `traffic.wait_ended` in the fixture is the mission whose
   travel waits; the generic events name the vehicle (and `wait_started` the node `A:1`). `mission.picking_up` and
   `mission.dropping_off` mean the arrival at the service node; they equal the start of the service only because no
   lock is contended in order 1.

### W72: the aisle's zone in order 1

W72 (2026-12-06, after this derivation) makes the aisle `W0` one zone, `aisle:W0`, of capacity 1 with hold-back over
`W0:in`, `W0:0` ... `W0:5`, `W0:out` and their 7 consecutive pairs, and derives no corridor over it (companion G-38).
The derivation above was made on Task 37's network, which had no aisle zone: assumption 2 names `corridor:W0:0` as
the only resource over the aisle, shared by vehicles going one way. The zone moves A-1's chain from A2's wait on, by
this rule.

- **Which claim is refused, by whom.** `A-1`'s first loaded claim at `L1` (the leg `L1` to `A:1`, which carries the
  zone: with hold-back a zone is claimed with the leg onto the node before its first member, here `A:1` before
  `W0:in`) is refused at 643.5, 705.2 and 766.8 because `B-1` holds `aisle:W0`. `B-1` claimed it with the leg `B:3` to
  `B:4` (the node before `W0:out`) at the instants it claimed the corridor before: 637.3 at `B:1`, 696.2 at
  `SA0.0:3.in`, 756.8 at `SA0.0:2.in`.
- **Why it ends later.** A corridor is shared by vehicles going one way, so `A-1` was admitted as soon as `B-1` claimed
  the corridor eastbound at the end of its pick-up (652.5, 712.3, 773.7). A zone of capacity 1 is held until its
  holder has left its last member: `B-1` releases `aisle:W0` when it leaves `W0:out` for `B:4`. From rest on `W0:0` to
  `W0:out` is 5.3 m (0.9, 0.9, 1.1, 0.9, 0.9, 0.6); with `v = 1` and `a = 0.5` the first 2 s cover 1 m and the other
  4.3 m take 4.3 s, and `B-1`'s claims ahead are granted, so it does not brake: 6.3 s. The waits end at 658.8, 718.6
  and 780.0.
- **What moves.** Every event of `A-1`'s chain from A2's wait end on, by exactly 6.3 s, and with it the line: A2's
  wait end, arrival, placement and conclusion; A3 to A6 entire (each confirmation follows the previous conclusion); the
  production of pallets 4 to 6 (started at each A pick-up end, created 5 s later); batch S1 completed and S2 assigned
  at A4's pick-up end (705.2), S2 completed at A6's (766.8); the waits of A4 and A6. 45 of the 171 events. A4's and
  A6's waits also start 6.3 s later, and last as long as before (13.4 and 13.2 s), since `B-1`'s release moves with
  its own pick-up end, which does not move.
- **What does not move.** Every B and C time, the truck, the columns, the area and the order's completion (2052.3):
  `B-1` is never refused (its zone claims at 637.3, 696.2 and 756.8 come after `A-1` has left the zone by `W0:in` at
  633.449, 695.149 and 756.749: 3.85, 1.05 and 0.05 s before), and every B mission is confirmed at its previous
  conclusion with the pallet already in the rack (entered by 792.5). The counts are unchanged: 3 traffic waits, all of
  `A-1`, none for a lane zone; no stuck and no operational wait.
- **What was changed.** The derived table, the waits and the counts above (each changed value with its derived one
  beside it where the text keeps both), and the fixture `tests/intralogistics/plant/fixtures/sr01_order1_chronology.json`:
  the 45 events' times (each the derived time plus 6.3, which was observed in a run first and derived after, as the
  fix round's "Tests and the record" corrects; the run agrees within 1e-9), the events kept in time
  order with ties in their derived order, `batches` (S1 completed 705.2, S2 assigned 705.2 and completed 766.8),
  `assumed_order` (698.9 to 705.2, 760.5 to 766.8), and a note in `source`. No other value of the fixture changed.
  The test compares all 171 events again and finds no difference.
- **Open point 2** read "if Task 47 finds the plant built without corridor derivation, that is a difference to
  explain": W72 is that case for the aisle, with a zone in its place, and this section is the explanation.

### The comparison (Task 47)

AC-55's test compares the run with this chronology: the 171 events at their instants, their order within each
instant, the missions, the counts and order 1's KPIs. There is no difference, so nothing is explained here and the
fixture is unchanged. The `unordered` pair at 648.5 comes in the other order (B1's arrival first, at
648.4999999999999), which the fixture allows; the six `assumed_order` groups are as assumed. The results are under
Gates, "After Task 47".

## Evidence

Every acceptance case of companion §17 with its one owning task, its test and the commit that added the test. A path
without a directory is under `tests/intralogistics/plant/`. Every landed test passes on `f592cf7d` (Gates, the whole
suite). Where a later commit moved an expectation of a test, "Changed expectations" lists it. A regression is a later
test of the same outcome that does not own the case.

| Case | Owner | Test | Added by | Regression, other tests of the case |
|---|---|---|---|---|
| AC-01 | plan 3, Task 43 | `test_trucks.py::test_ac01_a_later_truck_never_overtakes` | `e03fc8dd` |  |
| AC-02 | plan 3, Task 43 | `test_trucks.py::test_ac02_a_truck_enters_with_its_area_empty` | `e03fc8dd` |  |
| AC-03 | plan 3, Task 42 | `test_missions_b.py::test_ac03_a_pallet_is_committed_once` | `8ed9eb2d` |  |
| AC-04 | plan 3, Task 42 | `test_missions_b.py::test_ac04_revoking_a_queued_b_mission` | `8ed9eb2d` |  |
| AC-05 | plan 3, Task 42 | `test_missions_b.py::test_ac05_a_started_b_mission_keeps_its_pallet` | `8ed9eb2d` |  |
| AC-06 | plan 3, Task 43 | `test_missions_c.py::test_ac06_a_new_order_behind_a_vehicle_still_in_the_row` | `e03fc8dd` |  |
| AC-07 | plan 3, Task 43 | `test_missions_c.py::test_ac07_a_b_and_a_c_vehicle_for_one_row`, `::test_ac07_a_b_vehicle_leaves_its_row_while_others_pass`, `::test_ac07_a_path_through_an_occupied_position_is_refused`, `::test_ac07_three_vehicles_in_one_area` | `e03fc8dd` |  |
| AC-08 | plan 3, Task 43 | `test_missions_c.py::test_ac08_columns_open_by_history` | `e03fc8dd` |  |
| AC-09 | plan 3, Task 43 | `test_missions_c.py::test_ac09_the_third_pallet_still_on_board` | `e03fc8dd` |  |
| AC-10 | plan 3, Task 44 | `test_management.py::test_ac10_a_vehicle_leaving_an_area_is_pre_empted` | `5b280838` |  |
| AC-11 | plan 3, Task 44 | `test_charging.py::test_ac11_a_dedicated_vehicle_sent_to_charge_loses_its_truck` | `5b280838` |  |
| AC-12 | plan 3, Task 40 | `test_production.py::test_ac12_batches_and_lines` | `60b7f187` |  |
| AC-13 | plan 3, Task 37 | `test_network.py::test_ac13_docks_taller_than_the_warehouse` | `1206a790` |  |
| AC-14 | plan 3, Task 45 | `test_trace.py::test_ac14_compared_runs_face_identical_demand` | `b130d744` | plan 4, Task 56 (experiments by name) |
| AC-15 | plan 4, Task 52 | `test_ac15_unreachable_and_degenerate_targets` | not landed |  |
| AC-16 | plan 3, Task 48 | `test_failures.py::test_ac16_an_empty_battery_fails_at_the_drain` | `8eea3bb5` |  |
| AC-17 | plan 3, Task 48 | `test_failures.py::test_ac17_deadlock_and_a_long_yard_wait` | `8eea3bb5` |  |
| AC-18 | plan 3, Task 46 | `test_kpis.py::test_ac18_open_activities_at_the_horizon` | `ecb76142` |  |
| AC-19 | plan 3, Task 46 | `test_kpis.py::test_ac19_clipping_and_separate_denominators` | `ecb76142` |  |
| AC-20 | plan 3, Task 43 | `test_missions_c.py::test_ac20_one_vehicle_inside_a_truck` | `e03fc8dd` |  |
| AC-21 | plan 2, Task 24 | `tests/intralogistics/test_rack.py::test_ac21_one_service_per_vertical` | `d136fdcf` | also `::test_ac21_under_reservation_control_the_node_is_held_until_the_vehicle_leaves` (`f2fa4daa`) |
| AC-22 | plan 1, Task 9 | `tests/intralogistics/test_places.py::test_ac22_full_station_and_parking` | `baef8b83` |  |
| AC-23 | plan 3, Task 44 | `test_management.py::test_ac23_a_shared_pool_has_no_partition` | `5b280838` |  |
| AC-24 | plan 3, Task 35 | `test_sizing.py::test_ac24_sizing_modes` | `e41088e1` |  |
| AC-25 | plan 3, Task 34 | `test_validation.py::test_ac25_lead_and_deviation_bounds` | `188a666b` |  |
| AC-26 | plan 3, Task 41 | `test_round.py::test_ac26_preflight_and_an_incompatible_destination` | `b986dc86` |  |
| AC-27 | plan 4, Task 53 | `test_ac27_class_counts_and_their_failures` | not landed |  |
| AC-28 | plan 4, Task 54 | `test_ac28_zero_and_absent_skus` | not landed |  |
| AC-29 | plan 4, Task 54 | `test_ac29_custom_composer_outputs` | not landed |  |
| AC-30 | plan 3, Task 44 | `test_charging.py::test_ac30_physical_updates_then_the_round` | `5b280838` | also `::test_ac30_the_confirmation_instants_are_found_again` (`df0ed8a6`) |
| AC-31 | plan 4, Task 54 | `test_ac31_constructed_shares_replications_and_an_edit` | not landed |  |
| AC-32 | plan 3, Task 42 | `test_missions_b.py::test_ac32_a_held_node_is_waited_for_on_the_same_route` | `8ed9eb2d` |  |
| AC-33 | plan 3, Task 36 | `test_geometry.py::test_ac33_blocks_and_search` | `57c34f3a` |  |
| AC-34 | plan 3, Task 46 | `test_kpis.py::test_ac34_no_order_due` | `ecb76142` |  |
| AC-35 | plan 4, Task 54 | `test_ac35_arrivals_start_after_the_first_gap` | not landed |  |
| AC-36 | plan 3, Task 43 | `test_missions_c.py::test_ac36_replacing_and_revoking_without_losing_commitments` | `e03fc8dd` |  |
| AC-37 | plan 3, Task 44 | `test_slot_contract.py::test_ac37_free_flow_keeps_every_rule_but_circulation` | `5b280838` |  |
| AC-38 | plan 3, Task 43 | `test_trucks.py::test_ac38_an_order_is_assigned_once` | `e03fc8dd` |  |
| AC-39 | plan 4, Task 54 | `test_ac39_construction_is_reproducible` | not landed |  |
| AC-40 | plan 3, Task 42 | `test_missions_b.py::test_ac40_retrieval_answers_reserve_nothing` | `8ed9eb2d` |  |
| AC-41 | plan 3, Task 44 | `test_slot_contract.py::test_ac41_each_slot_decides_only_what_f24_lists` | `5b280838` | also `::test_ac41_a_decision_naming_what_is_not_the_plants_fails` (`5b280838`), `::test_ac41_a_wait_asks_again_at_its_instant_and_a_wait_at_now_fails` (`5b280838`), `::test_ac41_the_view_shows_no_future_and_no_stream` (`5b280838`) |
| AC-42 | plan 4, Task 54 | `test_ac42_sr01_demand_from_the_builtin_generator` (sizing half: Task 35's `test_sr01_worked_sizing`) | not landed |  |
| AC-43 | plan 3, Task 43 | `test_trucks.py::test_ac43_a_hundred_trucks_wait_in_the_yard` | `e03fc8dd` |  |
| AC-44 | plan 3, Task 36 | `test_geometry.py::test_ac44_pallet_formats` | `57c34f3a` |  |
| AC-45 | plan 3, Task 48 | `test_failures.py::test_ac45_instants_and_settling` | `8eea3bb5` |  |
| AC-46 | plan 3, Task 34 | `test_validation.py::test_ac46_distribution_forms` | `188a666b` |  |
| AC-47 | plan 3, Task 47 | `test_determinism.py::test_ac47_a_subscriber_changes_nothing` | `a02e34f7` |  |
| AC-48 | plan 3, Task 44 | `test_charging.py::test_ac48_sr02_charges_before_any_mission` | `5b280838` | plan 4, Task 57 (`test_sr02_runs_to_its_horizon_with_named_policies`) |
| AC-49 | plan 3, Task 37 | `test_network.py::test_ac49_sr01_network` | `1206a790` |  |
| AC-50 | plan 3, Task 35 | `test_sizing.py::test_ac50_sr01_from_decimal_text_and_the_float_control` | `e41088e1` |  |
| AC-51 | plan 3, Task 33 | `test_exact.py::test_ac51_exact_reading_and_rounding` | `34078a2a` |  |
| AC-52 | plan 3, Task 36 | `test_geometry.py::test_ac52_sr03_static_values` | `57c34f3a` |  |
| AC-53 | plan 4, Task 57 | `test_ac53_sr03a_d_with_named_policies` | not landed |  |
| AC-54 | plan 4, Task 58 | `benchmarks/plant_load.py`, recorded (sizing half: Task 35's `test_sr04_nominal_values`) | not landed |  |
| AC-55 | plan 3, Task 47 | `test_chronology.py::test_ac55_sr01_order_1_matches_its_chronology` | `a02e34f7` | plan 4, Task 57 (`test_ac55_sr01_order_1_with_named_policies`) |

Counts: plan 1 owns 1 case and plan 2 owns 1, both landed; plan 3 owns 43, all landed; plan 4 owns 10, none landed:
plan 4 is not implemented, so AC-15, AC-27, AC-28, AC-29, AC-31, AC-35, AC-39, AC-42, AC-53 and AC-54 have no test
yet, and the plan 4 regressions of AC-14, AC-48 and AC-55 do not exist either. The sizing halves of AC-42 and AC-54
are landed: `test_sizing.py::test_sr01_worked_sizing` and `::test_sr04_nominal_values` (`e41088e1`, Task 35).

Notes on single cases:

- AC-55's comparison was first committed as `test_sr01.py::test_sr01_order_1_matches_the_chronology` (`e03fc8dd`, Task
  43) and moved, with the order within an instant and the KPIs added, to its present test by Task 47 (`a02e34f7`). It
  runs with the aisle rule of W77 off, as the derivation has none.
- AC-17 (a) runs on the generic layer's line world of four nodes, not on a plant: a chain of capacity-1 arcs with no
  way round cannot be a plant network. Its yard half (b) is a plant run.
- AC-21's test is plan 2's generic rack test. In the plant under congestion two vehicles no longer meet at a rack node
  (W72); the case as worded arises under free flow.
- AC-37 asserts the rules that companion F-33 lists. The service-node rule F-13 is not among them: it is not checked
  under free flow (the amendments).
- Cases whose mechanism is generic but whose stated outcome only a plant test asserts stay with plan 3: AC-05, AC-07,
  AC-10, AC-16, AC-17 (the yard half), AC-20, AC-32, AC-37 and AC-45.

## Gates

### After Task 38: SR-01 runs to its horizon with slots that decide nothing

`test_gate_sr01_runs_to_its_horizon_with_idle_slots` (`tests/intralogistics/plant/test_intake.py`) builds SR-01 with
`idle_controller()` and a fixed demand of its six orders (issues 600 to 3600 s, composition [(S1, 4), (S2, 2)]). It
attaches `PlantInvariants` with their lane checks, and runs within a cap of 10,000 SimPy steps. Observed:

- The run reaches 3600.0 in 16 steps, with no failure and no `run.failed`.
- `order.issued` is emitted at 600, 1200, 1800, 2400 and 3000 s for `order-1` to `order-5`, with appointments 1800 to
  4200 s, deadlines 2400 to 4800 s and no deviation field. The releases equal the issues.
- The generator is asked six times. The sixth order, issued at 3600 s, is dropped unchecked (D-70).
- `ORDER_ISSUED` reaches a listening slot once per order, at its issue, with the shipping order as subject.
- The invariants are checked after each of 270 domain events, with the lanes of the six rows resolved.

The vehicles stay parked in that run, so the lane checks are also exercised by
`test_the_plant_invariants_hold_through_lane_traffic`, which gives missions through the fleets. C-1 waits on `C:0`
for `lane:SA0.0:1`, which B-1 holds while it leaves the row. A truck departs with its pallet. The invariants hold
after each of more than 500 events. `test_the_lane_checks_find_what_they_look_for`,
`test_conservation_finds_a_pallet_that_left_the_plant` and `test_the_state_durations_find_a_change_from_another_state`
feed a violation to a fresh set of invariants and see each check raise; a wait on a junction for the connector alone
(W70) passes.

### After Task 43: SR-01 with test policies

The gate of design §11 row 3. Command:
`uv run --all-extras pytest tests/intralogistics/plant/test_sr01.py -p no:cacheprovider --no-cov`.
`test_sr01_runs_to_its_horizon_with_test_policies` builds SR-01 with `test_controller` (`ReleaseFirstFree`,
`NearestSlotFirst`, `OldestPallet`, `AppointmentNearest`, `AssignmentNearest`, `NearestParking`, `WaitOnly`,
`ShortestDistanceRouter`) and the fixed demand of §16.1, with SR-01's own seed 20261129. It attaches `PlantInvariants`
with their lane checks and a full trace, and runs within a cap of 100,000 SimPy steps. Observed:

- The run reaches 3600.0 in 4,326 steps, with no failure and no `run.failed`. The invariants are checked after each
  of 11,200 domain events.
- Order 1 has `area-0.0` at 600. Its truck arrives and enters at 1800 and leaves at 2052.3 (`loading_end`). Order 2
  has `area-0.1` at 1200. Its truck arrives and enters at 2400 and leaves at 2653.9.
- Orders 3 to 5 wait for an area, as §16.1 says. Order 3 is released at 1800 and gets `area-0.0` at 2023.3, when order
  1's last C pick-up frees it. Order 4 is released at 2400 and gets `area-0.1` at 2626.5. Order 5 is released at 3000
  and gets `area-0.0` at 3223.3. Order 3's truck arrives and enters at 3000, and order 3 also completes, at 3252.3,
  before its deadline of 3600. The trucks of orders 4 and 5 are due at 3600 and 4200 and never arrive.
- 30 pallets are requested and 30 are created, 20 of S1 and 10 of S2. 18 leave with the three trucks, and every
  other pallet is on a stand, in a rack, on a vehicle or in staging (C-07).
- The trace holds five `order.issued` records, `order-1` to `order-5`.

`test_sr01_order_1_matches_the_chronology` runs the same configuration and compares order 1 with
`fixtures/sr01_order1_chronology.json`. The fixture's ids are mapped and the fixture is unchanged. Pallets map as
`pallet-<n - 1>` to the fixture's `pallet-<n>`, and A and B missions as `mission-<n - 1>` to the fixture's
`generic_id`. The 171 events map to these run events:

- the order, batch, production and area events of the plant;
- for each mission: its confirmation, start, pick-up end, drop-off end and conclusion; its arrivals at its service
  nodes (`mission.state_changed` to `picking_up` and `dropping_off`); and the start of a C mission's `leaving`;
- the start of the `base` phase in the truck for `truck.travel_in_ended`;
- the traffic waits, by the mission of the waiting vehicle;
- `truck.yard_arrived` for the fixture's `truck.arrived`, and `truck.admitted`;
- `column.opened`, `column.done` and `area.freed` of order 1;
- `truck.departed` and `order.completed`.

Outcome: there is no difference.

- Every one of the 171 events happens once, at the derived instant, within the tolerance of 1e-9 s. This includes
  C1 to C6 from 1800 to 2052.3, `column.done` of column 11 at 1896.1, `column.done` of column 10 and `area.freed` at
  2023.3, the last drop-off into the truck at 2045.5, and the exit, departure and completion at 2052.3.
- The eighteen missions have the derived vehicle, pallet, origin and destination positions and nodes. The truck
  positions are `truck-order-1/0` to `/5`. The rack slots are those of the test policy (open point 3).
- The A and B mission ids are the derived ones. The C mission ids, which the fixture leaves null (open point 5), are
  `mission-24`, `-27`, `-30`, `-32`, `-34` and `-35`. Counted from 1, these are the independent review's `mission-25`,
  `-28`, `-31`, `-33`, `-35` and `-36`.
- The counts agree: 6 A, 6 B and 6 C missions; 3 traffic waits, all of `A-1`, none for a lane zone; no operational and
  no stuck wait during order 1's missions; a yard wait of 0 s; 6 pallets in the truck.

The order of events within an instant is not part of the test, which is left to plan 3c's Task 47. As observed, it
matches the fixture:

- At 1896.1 and at 2023.3, `column.done` (and `area.freed`) follows the pick-up's `pallet.moved` and precedes the
  vehicle's loaded travel. This is the fixture's `assumed_order`: the plant does that work in the area's `picked_up`
  hook.
- At 1800 the yard arrival comes first. The truck is then created (`entity.created`, plan 2's `truck.arrived`), then
  `truck.admitted`, then C1 is confirmed and started. Order 3 is issued at that instant too, by the intake process,
  between the yard arrival and the round.
- At 2052.3 the order is: C6 concluded; six `pallet.removed`; `truck.departed`; the truck retired; `order.completed`;
  then C-1's rest move.

### After Task 44: SR-02 and SR-03A

**SR-02 passes.** Command:
`uv run --all-extras pytest tests/intralogistics/plant/test_charging.py -p no:cacheprovider --no-cov`.
`test_sr02_runs_to_its_horizon_with_test_policies` builds SR-02 with `test_controller`, so charging is
`ThresholdThenFull(0.2)`. It uses the fixed demand of §16.1 and SR-02's own seed 20261129. It attaches
`PlantInvariants` and runs within a cap of 100,000 SimPy steps. Observed:

- The run reaches 3600.0 in 4,397 steps, with no failure and no `run.failed`. The invariants are checked after each of
  11,420 domain events.
- At 0 the three vehicles are sent to charge at the stations of their interfaces (`charging.reserved`, not from the
  queue). Each leaves its parking place at 0, arrives after 11 m at 13.0 with 0.1989 kWh, and charges to
  814.0999999999999 (814.1, 801.1 s). Each leaves its station at that instant. No vehicle charges again before 3600.
- The first mission is confirmed after the charges. A-1 concludes 30 A missions, B-1 30 B missions and C-1 18 C
  missions.
- Orders 1 to 3 complete at 2052.3, 2653.9 and 3252.3, the instants of SR-01: the trucks arrive at their
  appointments, and order 1's lead of 1200 s absorbs the 814.1 s of charging. Orders 4 and 5 get their areas at
  2626.5 and 3223.3.

`test_ac48_sr02_charges_before_any_mission` asserts AC-48 on the same run.

**SR-03A fails with `deadlock`. The gate test is not committed**, as the controller's instructions require. The run
was `test_sr03a_runs_with_test_policies` as the plan writes it: SR-03A (`sr03a_config()`, seed 20261129) with
`test_controller` and `PlantInvariants`, bounded by 300,000 steps and `timeout 300`. The demand is fixed: ten orders
issued every 300 s from 300 to 3000 s, each SR-01's [(S1, 4), (S2, 2)], with SR-01's lead of 1200 s, allowance of
600 s and deviation of 0. With SR-01's spacing of 600 s only five orders would be issued before the horizon of 3600.

- `RunFailure(deadlock)` at 443.42842712474635 s, after 1,397 domain events. `PlantInvariants` held at every one of
  them. The failure comes during order 1's A missions. `WaitOnly` tried no victim (`victims_tried: ()`).
- Vehicles: AB-3 and AB-4, the two AB vehicles that start in `parking-B`.
- AB-3 carried `pallet-4` from `stand-L1/0` to `rack-W0/0`, on mission-6. It entered aisle W0 from `H0:0`, holding
  `corridor:W0:0` from 424.7 in the direction into the aisle. Its drop-off on `W0:0` ended at 437.1. `NearestParking`
  then sent it to `parking-A`, on the route `W0:0`, `H0:0`, `H0:in`, `A:1`, `A:0`, `A:base-`, `A:park`, `PA`, back
  the way it came. At 437.1 it began to wait on `W0:0`, blocked by AB-4.
- AB-4 carried `pallet-5` from `stand-L1/0` to `rack-W0/4`, slot node `W0:1`, on mission-8. It was loaded on the route
  `L1`, `A:2`, `A:1`, `H0:in`, `H0:0`, `W0:0`, `W0:1`. At 437.128 it was granted `corridor:W0:0` in the direction AB-3
  holds it, with `H0:0~H0:in` and `H0:0`, and so followed AB-3 into the aisle's corridor. It reached `H0:0` at 443.43.
- Held: AB-3 `corridor:W0:0` and `W0:0`. AB-4 `corridor:H0:in`, `corridor:W0:0` and `H0:0`.
- Requested: AB-3 `corridor:H0:in`, `corridor:W0:0`, `H0:0~W0:0` and `H0:0`. AB-4 `H0:0~W0:0` and `W0:0`. Each wants
  the node the other stands on, head-on on the arc `H0:0~W0:0`.
- The case: **the aisle-corridor follower case** of Task 43. Two vehicles enter one single-lane rack aisle from the same
  side and share its derived corridor, and the first must turn back toward the node its follower stands on.
  - W0 is a through aisle: `H0:0`, then `W0:0` to `W0:2`, the cross aisle's `X0:0`, `W0:3` to `W0:5`, then `H2:0`.
    AB-3 turns back because `NearestParking`'s shortest route to `parking-A` goes back the way it came, through
    `H0:0`, not on through the aisle.
  - `corridor:H0:in` is the single-lane, capacity-1 entry link `A:1`, `H0:in`, `H0:0`. AB-4 took it at 430.63, on
    its loaded travel from the line.
  - AB-3's wait, from 437.1, already names AB-4 as its blocker (through `corridor:H0:in`). That is 28 ms before AB-4
    is granted the aisle's corridor `corridor:W0:0`, at 437.128. So keeping a follower out of the aisle corridor alone
    would not remove the case: AB-3 would still wait for the entry link AB-4 holds, with AB-4 waiting on `H0:0` for
    the node AB-3 holds.
  - The shape is close to W71's third residual: vehicles waiting for a single-place resource held by one that waits
    for them, here with one waiter on a capacity-1 node instead of two on a backbone node.
- Missions concluded when it failed: AB-1 one A and one B; AB-2 one A and one B; AB-3 two A; AB-4 one A.
- The failure depends neither on the demand's spacing nor on E-04's trigger. With issues every 600 s the same deadlock
  comes at 743.43, 300 s later. With the activation trigger switched off it comes at the same instant, with the same
  vehicles and resources.
- A follow-up for the generic layer: the deadlock diagnosis lists `missions=()`, although AB-4 is in mission-8's
  loaded travel.

The ruling is Davide's. Nothing in the plant prevents this case: the test policies send the nearest free AB vehicle,
and plan 1's `ReservationController` grants the follower the aisle's corridor.

### W72: aisles as zones

The gate of the ruling W72, as committed tests in `tests/intralogistics/plant/test_aisles.py`, each under `WaitOnly`
with `test_controller`, `PlantInvariants` after every event (their aisle check included) and a cap of 100,000 SimPy
steps; each run is checked to reach its horizon without failure or `run.failed`, within the cap, with the invariants
checked after every event, and with at least one wait for an aisle zone. The values below are those of the W72 build,
before W77's aisle rule; with the rule on by default the gates pin 3, 0 and 5 waits for an aisle zone (SR-03A,
`N_B = 2`, shared) and the shared run's missions AB-1 33 and AB-2 27, the orders and their instants unchanged (Changed
expectations, W77). Command:
`uv run --all-extras pytest tests/intralogistics/plant/test_aisles.py -p no:cacheprovider --no-cov`.

- **SR-03A runs to 3600** (`test_sr03a_runs_to_its_horizon_under_wait_only`; before W72 `deadlock` at 443.43, above).
  SR-03A with seed 20261129 and Task 44's demand: ten orders every 300 s from 300 to 3000 s, each SR-01's
  composition, lead 1200 s, allowance 600 s, deviation 0. 9,792 steps, 24,984 events, 3.0 s. **Seven orders complete
  by 3600**, orders 1 to 7, with `loading_end` 1686.1, 1989.3, 2286.1, 2589.3, 2886.1, 3189.3 and 3486.1 (their trucks
  arrive at 1500 to 3300); orders 8 to 10 are issued and not complete. Missions concluded: AB-1 32, AB-2 29, AB-3 24,
  AB-4 26 (each A and B), C-1 21 and C-2 21. 114 traffic waits, 52 of them for an aisle zone; 2 stuck waits.
- **SR-01 with `N_B = 2`** (and `parking_capacity.B` 2, as the investigation ran it; before W72 `deadlock` at
  1374.4) **runs to 3600**: 4,675 steps, 12,058 events. Orders 1 to 3 complete at SR-01's instants, 2052.3, 2653.9 and
  3252.3. Missions: A-1 30, B-1 15, B-2 15, C-1 18. 21 traffic waits, 18 for the aisle.
- **SR-01 with `management_AB = shared`** (before W72 `deadlock` at 2158.4) **runs to 3600**: 4,909 steps, 12,556
  events. Orders 1 to 3 complete at 2052.3, 2653.9 and 3252.3. Missions: AB-1 30, AB-2 30, C-1 18. 15 traffic waits,
  all for the aisle.
- **SR-01 as specified matches the chronology** after the amendment of "W72: the aisle's zone in order 1": 45 of the
  171 times moved, each by 6.3 s, by the rule shown there; every other value, every B and C time, the counts and
  the SR-01 gate (`test_sr01_runs_to_its_horizon_with_test_policies`: orders 1 to 3 at 2052.3, 2653.9, 3252.3, areas
  at 2023.3, 2626.5, 3223.3) are unchanged.
- **The W71 residuals**: the first (four head-on) and the second (a waiter whose junction is full) still deadlock as
  pinned, at 12.4 and 64.5 with the same vehicles (the second's scenario starts W1 outside the aisle; its waiter's wait
  starts at 36.0 instead of 33.5); the third no longer can on the plant's network (Decisions, W72) and its test pins
  the new outcome; its single-lane form deadlocks at 22.5. After the review's fixes, see "W72: the review's fixes"
  (Decisions): the waiter cycle has its through traffic again, and the third's two-lane run is pinned as a standstill.
- **SR-02** still runs to 3600 with its charging values (`test_sr02_runs_to_its_horizon_with_test_policies` and
  `test_ac48_sr02_charges_before_any_mission` unchanged).
- **Generic evidence** for the keyword `ReservationController(no_corridor=)`, with 4 jobs, against the plan 2 fix
  note's values (`specs/research/2026-12-02-warehouse-plan-2-fixes-result.md`):
  - `benchmarks/layout_safety.py --worlds 200 --first 100000 --jobs 4`: exit 0, 169 s; 1,200 runs, 1,577,876 events;
    none raised, none past the limit, no violation; failed 181 (`deadlock` 163, `battery_depleted` 18); reservation
    runs 21,251 waits, 6,016 resolved deadlocks, 925 stuck waits; missions 20,846. Equal to the note's values.
  - `benchmarks/lane_safety.py --worlds 500 --first 9942000 --jobs 4`: exit 0, 563 s; 1,000 runs, 5,758,542 events;
    none raised, none past the limit or the step bound, violations 0, every run ended; failed `deadlock` 415
    (`WaitOnly` 335, standard 80); missions 10,553 and 28,237; waits for a row 2,170 and 4,046; rows held over 60 s
    without a mission 10 and 2. Equal to the note's values.

### After Task 47

The gate after Task 47 (AC-55, AC-47, R-05; design §9, §10). Command:
`uv run --all-extras pytest tests/intralogistics/plant/test_chronology.py tests/intralogistics/plant/test_determinism.py -p no:cacheprovider --no-cov`.
Every run reaches 3600 (2400.5 for the KPI run) within a cap of 100,000 SimPy steps, with no failure and no
`run.failed`, and every run but the digest-only ones has `PlantInvariants` checked after every event.

**The comparison with the chronology: no difference.**
`test_ac55_sr01_order_1_matches_its_chronology` runs SR-01 with `test_controller(config, aisle_rule=False)` (W77: the
derivation has no aisle rule), the fixed demand of §16.1 and `attach_kpis`, to 3600: 4,387 steps, 11,200 events. The
fixture is the one of Task 39 as amended by "W72: the aisle's zone in order 1"; nothing in it was changed by this task.

- Events. Each of the 171 events happens once, at its derived instant; the largest difference is 3.6e-12 s, against
  the tolerance of 1e-9. No other event of order 1 under the fixture's labels happens. The missions have the derived
  vehicles, pallets, positions, nodes and (A, B) ids; the C ids are `mission-24`, `-27`, `-30`, `-32`, `-34`, `-35`.
  The counts agree (6, 6 and 6 missions; 3 traffic waits, none for a row; no operational and no stuck wait; yard wait
  0; 6 pallets in the truck). The comparison reads the pallet on board and the pallet placed from the
  `pallet.moved` events (origin to vehicle, vehicle to destination) instead of the missions' attributes; the test
  checks that the two agree for all eighteen missions.
- Instant order. The run's sequence of the 171 events equals the fixture's. The six `assumed_order` groups (643.5,
  705.2, 766.8, 805.2, 1896.1, 2023.3), checked each apart first, are in the assumed order: the plant does that work in
  the holders' `picked_up` and `dropped_off` hooks, as the derivation assumed. The `unordered` pair at 648.5 comes in
  the other order from the fixture's: B1's arrival at `W0:0` at 648.4999999999999, then `pallet-3` created at 648.5.
  The fixture allows either order for this pair (two independent chains; float sums separate them by less than the
  tolerance), so it is no difference.
- KPIs from the events of the run to 3600, against the chronology's values: order 1's lateness `max(0, 2052.3 − 2400)
  = 0`, yard wait `1800 − 1800 = 0`, dock stay `2052.3 − 1800 = 252.3`, the six C missions' mean confirmation to
  conclusion `252.3 / 6 = 42.05` (each C mission is confirmed at the previous one's conclusion). `O_W` of that run is
  orders 1 and 2 (`orders_due` 2), both complete (`orders_completed` 2).
- KPIs of the second run, the same set-up to 2400.5 s (2,453 steps), in which `O_W` is order 1 alone: `orders_due` 1,
  `orders_completed` 1, `lateness_mean` 0.0, `dock_stay_count` 1, `dock_stay_mean` 252.29999999999836, `c_missions` 6,
  `c_mission_time_mean` 42.04999999999973, `yard_wait_count` 2 (orders 1 and 2, admitted at 1800 and 2400) and
  `yard_wait_mean` 0.0, each equal within 1e-9 to the value from the chronology or, for order 2's wait, from the run's
  events.
- What these KPIs can tell apart. Order 1's lateness and yard wait are 0 by construction of SR-01 (order 1 completes
  347.7 s before its deadline; its truck arrives at its appointment at a free dock), so they would also be 0 for a run
  that differed from the chronology by less than that; the plan asks for them as they are. The dock stay and the C
  missions' mean time do discriminate, and the 171 events already fix every instant they are made of.

**Determinism (AC-47, R-05).** `test_ac47_a_subscriber_changes_nothing` runs SR-01 with `test_controller` (W77's
rule on) three times: with a full trace recorder and `attach_kpis`; with `attach_kpis` and the digest; and with the
digest as its only subscriber (no collector, no `PlantInvariants`). The three give the same digest, the same demand
trace hash (`sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c`) and the same state of every
named stream (`plant.line_choice` is the only one: the fixed demand and the test policies draw nothing). The first two
apply the same 96 decisions and give the same KPIs, which the trace records with the digest.
`test_the_digest_is_pinned_and_equal_across_hash_seeds` runs SR-01 and SR-03A (with `SR03A_ROWS`), each with the
digest only, in two fresh processes with `PYTHONHASHSEED` 0 and 1. The pinned digests, taken on CPython 3.14.3:

| Scenario | Digest |
|---|---|
| SR-01 | `c91b7eb3f01b64755605cb2c05824eaf66ec94e751d26ce7c85686b681577e68` |
| SR-03A | `7c85d7a6eb1c3fce52f2e19d8bb0543e0a65af409a52f7d88793a5d779011168` |

Both are also found by CPython 3.15.2 and by PyPy 3.12 (8.0.1) on the same machine, run by hand in scratch
environments. They are new pins, taken after W72's aisle zones and with W77's rule: no expectation of this task was
moved by the zones.

**Lane checks on the reference scenarios.** `test_the_lane_checks_hold_on_the_reference_scenarios` runs SR-01, SR-02
and SR-03A with `test_controller` (`WaitOnly`, W77's rule on) and their fixed demands under `PlantInvariants` with the
lane checks of plan 2's `LaneMonitor` and W72's aisle check: no violation in any. The counts are taken from events
(`PlantInvariants` keeps no counters). A wait for a row is a `traffic.wait_started` whose resources hold a row's zone
held by another vehicle. A row held without a mission is an episode of a vehicle with no mission in progress on a
row's nodes while time advances (an episode that begins and ends at one instant, a mission concluded in a row and the
next started at once, is none), counted all and over 60 s (plan 2's bound, ruling R4). A move that ended where it
started is a rest or make-way move that ended, the vehicle idle, without leaving its first node, as
`View.move_returned` names it; the moves that a mission or another move cut short before the vehicle left that node,
and the moves still under way at the horizon, are counted apart. A wait for an aisle zone is counted as the aisle gates
count it: its resources hold an aisle zone.

| Scenario | Steps | Events | Traffic waits | Waits for a row | Rows held without a mission (all; over 60 s; longest) | Rest and make-way moves ended where they started | Waits for an aisle zone | Orders completed by 3600 |
|---|---|---|---|---|---|---|---|---|
| SR-01 | 4,387 | 11,176 | 0 | 0 | 5; 0; 12.6 s | 0 | 0 | 3 (2052.3, 2653.9, 3252.3) |
| SR-02 | 4,461 | 11,406 | 0 | 0 | 5; 0; 12.6 s | 0 | 0 | 3 (2052.3, 2653.9, 3252.3) |
| SR-03A | 9,301 | 23,391 | 50 | 0 | 52; 0; 13.8 s | 0 (2 rest moves under way at the horizon) | 3 (all with the zone held by another) | 7 (1686.1 to 3486.1) |

Every row held without a mission is a B vehicle (an AB vehicle in SR-03A) after a drop-off in the row. In SR-01 and
SR-02, 25 of the 30 B drop-offs are followed at the same instant by the vehicle's next mission and hold no row without
a mission; the other 5 are followed by a rest move out of the row, 12.6 s each. In SR-03A the 52 episodes are 43 moves
out of the row with no mission (17 of 12.6 s, 1 of 12.8 s, 25 of 13.8 s), 7 rest moves ended by a mission given to the vehicle
while still on the row's nodes (4.4 to 10.4 s: 4.4 twice, 5.6, 8.0 twice, 9.2, 10.4), and AB-1's and AB-2's rest moves,
sent at 3599.7 from rows 3 and 2 of `area-0.0` and on their first arc at the horizon (0.3 s each; these are the 2 moves
under way). No rest or make-way move was cut short at its start. SR-03A's other 47 waits are on the backbones' nodes (42 on backbone C, 4 on A, 1 on B), none of them stuck. With the
invariants and the counts subscribed, SR-01's and SR-03A's digests are the pinned ones. The zeros are not those of
an unexercised counter: `test_the_plant_invariants_hold_through_lane_traffic` (`test_intake.py`) attaches it and
asserts its one wait for a row (C-1 on `C:0` for `lane:SA0.0:1`, B-1 holding the zone), and
`test_the_lane_counts_find_moves_that_ended_where_they_started` (`test_determinism.py`) asserts a rest move given up
at once as returned, a rest move waiting on its first node then given a mission as cut short, the same move closed
while waiting as under way at its start, and moves cut short before their route as not counted. By hand, not
committed, the counter also finds the 5 and 52 aisle waits that the aisle gates pin for SR-01 shared and SR-03A
without the rule.

### Release gates on `f592cf7d` (Task 50)

The gates of design §9 for the plant layer, run by Task 50 on 2026-12-07 between 01:52 and 03:17 on bigboss (Apple M4
Pro, 12 cores, 48 GB, macOS 27.2.1) with CPython 3.14.3 in the project environment (uv 0.13.13, ruff 0.17.6, ty
0.0.112, zensical 0.1.4, Node 24.13.0, pnpm 10.27.0). The code is that of `f592cf7d`: the working tree differed from
it only by this task's edits to this record, the design and the companion, which no test, benchmark or build reads.
Each gate ran alone, with at most four worker processes and under a `timeout`; no process of the task was left after
any of them. Other sessions and the system were at work on the machine (an Android emulator, an iOS simulator started
at about 02:05, test runs of another project, a backup), and they set the load averages given beside each gate; none
of their processes was touched. The outputs are kept, git-ignored, under
`.superpowers/sdd/2026-12-02-warehouse-3c-trace-kpis-failures/scratch/task50/` and `scratch/bench/`.

| Gate | Command | Load average (1 min), start to end | Outcome |
|---|---|---|---|
| Whole suite with coverage | `uv run --all-extras pytest -n 4 -p no:cacheprovider` | 4.56 to 5.96 | Pass, exit 0. `Required test coverage of 99% reached. Total coverage: 99.39%`; `8716 passed, 1 skipped, 12 warnings in 416.78s (0:06:56)`. The 12 warnings are the deprecation warnings of `starlette`, `websockets` and `uvicorn` that the base has |
| Lint, format, types | `uv run --all-extras ruff check src tests benchmarks`; `uv run --all-extras ruff format --check src tests benchmarks`; `uv run --all-extras ty check src` | 4.71 | Pass, exit 0 each: `All checks passed!`; `477 files already formatted`; `All checks passed!` |
| Documentation | `uv run --all-extras zensical build` | 4.71 | Pass, exit 0: `No issues found` |
| Studio | in `studio/`: `pnpm typecheck && pnpm test` | 4.65 to 4.62 | Pass, exit 0 both. Tests passed: trace 405, playback 24, scene 271, export 15, viewer 86 |
| Overhead with no subscriber, CPython 3.14.3, against both baselines | `scratch/bench/overhead.sh`, the steps of CI's `bench` job (`--mode none --warmup 1 --repeat 5 --processes 3`; head is the project environment, the released `simulatte==0.12.0` and its copy without `env.debug` calls are the environments built for the gate after Task 48) | 2.81 to 4.07; again 3.93 to 3.76; again 3.13 to 2.72 | Pass, exit 0, in each of three runs (below) |
| Traffic safety, 200 worlds | `uv run --all-extras python benchmarks/layout_safety.py --worlds 200 --first 100000 --jobs 4` | 4.70 to 148 (the simulator of another session starting) | Pass, exit 0, 226 s. 1,200 runs, 1,577,876 events; none raised, none past the limit, none with a violation; failed 181 (`deadlock` 163, `battery_depleted` 18); reservation runs 21,251 waits, 6,016 resolved deadlocks, 925 stuck waits; missions 20,846. **Equal** to every count of `2026-12-02-warehouse-plan-2-fixes-result.md` (there in 167 s) |
| Lane stress, 500 worlds | `uv run --all-extras python benchmarks/lane_safety.py --worlds 500 --first 9942000 --jobs 4` | 68 to 5.09 | Pass, exit 0, 573 s. 1,000 runs, 5,758,542 events; none raised, none past the limit or the step bound, violations 0, no failure other than `deadlock`; failed `deadlock` 415 (`WaitOnly` 335, standard 80); missions 10,553 and 28,237; waits for a row 2,170 and 4,046; rows held over 60 s without a mission 10 and 2. **Equal** to every count of the same note (there in 559 s) |
| Lane checks on SR-01, SR-02 and SR-03A | `test_determinism.py::test_the_lane_checks_hold_on_the_reference_scenarios`, in the whole suite above | | Pass. Recorded under "After Task 47": no violation; waits for a row 0, 0, 0; rows held without a mission over 60 s 0, 0, 0; waits for an aisle zone 0, 0, 3; orders completed 3, 3, 7. The test pins these counts and passed in the whole suite above |
| PyPy lane | `UV_PROJECT_ENVIRONMENT=<scratch>/venv-pypy uv sync --dev --python pypy-3.12 --frozen`, then with the same environment `uv run --python pypy-3.12 pytest tests/core tests/execution tests/intralogistics tests/layout -o addopts="-q -p no:cacheprovider" -rs` (serial, `MPLBACKEND=Agg`, as CI's lane and as plan 1, Task 20 ran it; `tests/intralogistics` holds `plant/`) | 5.79 to 3.65; again 4.82 to 2.71 | **Pass on the second run**, exit 0 (PyPy 3.12.15, 8.0.1): `8583 passed, 24 skipped, 8 warnings in 1524.06s (0:25:24)`. The first run failed one test, exit 1: `1 failed, 8582 passed, 24 skipped, 8 warnings in 1632.31s (0:27:12)`; it is a race in a test of the trace writer, on code that plan 3 does not touch (below). The 24 skips and 8 warnings are those of plan 1's record: 22 tests of extras the lane does not install, `test_entities.py` and `test_windows_job.py`; one deprecation warning of PyPy's `itertools`. The project environment stayed CPython 3.14.3 |
| SR-01 and SR-03A with 100 orders: wall time, events, peak memory | `scratch/task50/measure.sh` | 7.56 to 6.67; again 3.78 to 4.38; again 2.72 to 2.33 | Report only, below |

**A check outside the plan's list fails: the format of three Markdown files.** The gate above checks `src`, `tests`
and `benchmarks`, as the stage's rules word it. CI's lint step (`ci.yml`, "Run formatting check") and `publish.yml`
run `ruff format --check` with no path, over the whole repository, and since ruff 0.17 that also formats the Python
blocks of Markdown files. On `f592cf7d` it exits 1: `3 files would be reformatted, 669 files already formatted`. The
three are `docs/guides/plant.md`, `skills/simulatte-intralogistics/SKILL.md` and
`skills/simulatte-intralogistics/references/api-reference.md`, in blocks written by Task 49 and its fix rounds (import
lists with aligned comments, and signatures longer than 120 characters; the output is kept as
`scratch/task50/ruff-format-whole-repo.txt`). Task 50 edits none of the three and does not fix them: the documentation
is final for this task, and the guide's blocks are executed by tests, which a reformat must run again. **It must be
fixed before the pull request's lint lane can pass** (`ruff format` on the three files, then the documentation tests
and the build). `ruff check` with no path, as `publish.yml` runs it, passes. **Fixed since by `c63a0d1a`**, which
formats those blocks and changes nothing else: on it `ruff format --check` with no path gives `672 files already
formatted`, `ruff check` with no path is clean, and `tests/test_docs_run_blocks.py` and `tests/test_docs_links.py`
pass (5 passed, without coverage). The gates of the table above were run on `f592cf7d` and not again on `c63a0d1a`,
which differs from it in those three Markdown files only.

The two generic benchmarks ran because of W72's keyword `ReservationController(no_corridor=)`, empty by default, and
of the experiments' field `Missing.diagnosis`; neither is on their path, and the counts say so.

**The overhead gate.** Run three times, since the load was above 3 during the first two runs (the simulators of other
sessions and a backup held it between 3 and 5 until about 03:00); the third ran at the lowest load the night gave. All
three pass with the same verdicts. Each figure is the overhead of the head against a baseline, from the medians of
five runs of the job-shop workload; the limit is the budget plus the noise band.

| Run | Load, start to end | u90, released 0.12.0 (limit +5.0 %) | u90, 0.12.0 without `env.debug` calls (limit +12.5 %) | u95, released (limit +5.0 %) | u95, without `env.debug` calls (limit +12.5 %) |
|---|---|---|---|---|---|
| 01:52 (`scratch/bench/out-task50-run1/`) | 2.81 to 4.07 | -23.3 % | +10.0 % | -21.5 % | +7.4 % |
| 02:47 (`scratch/bench/out-task50-run2/`) | 3.93 to 3.76 | -25.5 % | +9.0 % | -24.6 % | +6.2 % |
| 03:15 (`scratch/bench/out-task50-run3/`) | 3.13 to 2.72 | -25.1 % | +7.4 % | -23.3 % | +6.2 % |
| After Task 48, on `8eea3bb5` (`out-task48-8eea3bb5/`) | 1.61 to 2.55 | -24.5 % | +8.6 % | -23.2 % | +7.3 % |

In the third run the head's medians are 0.490 s (u90) and 0.527 s (u95), against 0.654 and 0.686 s for the released
0.12.0 and 0.456 and 0.496 s for its copy without `env.debug` calls, with interquartile ranges of 0.003 to 0.008 s
(0.007 to 0.017 s in the first two runs). The job-shop workload runs no intralogistics code, so the plant adds nothing
to it; the gate guards the event bus and the environment.

**The PyPy lane's first run: a race in a test, reported.**
`tests/core/test_kpi.py::test_writer_failure_propagates_on_samples` failed with `OSError: disk full` raised by its
first `collector.sample(...)`. The test makes the trace writer fail on every KPI record, publishes two samples, waits
for the writer thread's error and expects the third sample to raise it. The writer thread also writes a KPI record at
activation, the declarations, so it can fail before the main thread has made its first two samples, and the error is
then raised by one of them. Run alone on PyPy the test failed in 6 of 50 runs (1 of 10 through `uv run`, 5 of 40 with
the environment's interpreter, those five at the second sample); on CPython 3.14.3 in none of 40. The test, of 2026-10
and unchanged since, and the code on its path (`kpi.py`, `trace/`, `events.py`, `environment.py`) are identical to
those of plan 2's final commit `7dfd1933`, whose PyPy lane passed, so plan 3 does not cause it. The product does what
it should in both orders: the writer's error is raised by the next sample. It is a defect of the test; CI's PyPy lane,
a required lane, can fail on it, at a rate not measured on Linux. Whether the test is fixed before the pull request or
left for a fix round of the generic layer is the coordinator's decision.

**SR-01 and SR-03A with 100 orders (report only).** `scratch/task50/measure.py` builds the plant with
`test_controller` (W77's rule on, `WaitOnly`), activates it and runs it to its horizon under a cap of SimPy steps, one
run in each process. SR-01 has its fixed demand of §16.1 and runs to 3600 s. SR-03A has `SR03A_ROWS`' rule extended to
100 orders (one every 300 s from 300 to 30,000 s, each [(S1, 4), (S2, 2)], lead 1200 s, allowance 600 s, deviation 0)
and runs to 32,400 s, 600 s after the last order's deadline of 31,800 s. Wall time is `time.perf_counter` around the
run alone, without the build; peak memory is `resource.getrusage(RUSAGE_SELF).ru_maxrss` of the process at the end of
the run, which includes the interpreter and the imported packages (50 MB before the build). The timed runs have no
subscriber, as a plain run has; the events are counted in a run apart, with a subscriber to every event and
`attach_kpis`. The script ran three times, at the loads of the table above; the values are those of the third pass,
the quietest, with the range over the other two in brackets.

| Run | Wall time, no subscriber | SimPy steps | Events | Wall time with the event count and the KPIs | Peak memory | Outcome |
|---|---|---|---|---|---|---|
| SR-01 to 3600 s | 0.134 to 0.135 s over five runs (0.136 to 0.255 s) | 4,387 | 11,176 | 0.18 s (0.19 and 0.25 s) | 58 MB | no failure; 3 orders complete; build and activation 0.09 s |
| SR-03A, 100 orders, to 32,400 s | 4.08 to 4.17 s over three runs (4.17 to 4.42 s) | 106,318 (cap 2,000,000) | 264,311 | 5.08 s (5.24 and 5.48 s), about 52,000 events per second | 61 MB | no failure; 100 orders issued and 100 complete; 600 A, 600 B and 600 C missions; `orders_due` 100; build and activation 0.11 s |

SR-01 simulates about 27,000 seconds for each second of wall time and SR-03A about 7,900. The steps and the events
are equal in both passes and in every run, as they must be. SR-04's measurement is plan 4's (AC-54).

**The stock `StayInPlace` in the plant (a probe for the correction of W75's wording; `scratch/task50/probe_stay.py`).**
Each run uses `test_controller` (W77's rule on, `WaitOnly`) with its rest slot replaced, the scenario's fixed demand
and a cap of 300,000 SimPy steps, with the digest on.

| Run | Outcome | Rest decisions | Against `NearestParking` |
|---|---|---|---|
| SR-01, `StayInPlace` | to 3600, no failure; orders complete at 2052.3, 2653.9, 3252.3 | no `Stay`; 13 moves, all to the fleets' parking areas (5, 5, 3) | the same digest, `c91b7eb3...7e68`, the pinned one: the two runs are one |
| SR-03A, `StayInPlace` | to 3600, no failure; the same seven orders at the same instants (1686.1 to 3486.1) | no `Stay`; 82 moves, all to parking areas (`parking-A` 40, `parking-B` 28, `parking-C` 14) | another digest: `NearestParking` sends 37, 32 and 14. The AB fleet has two parking areas, and the standard search and `NearestParking` do not always choose the same one |
| SR-01 under free flow, `NearestParking` | to 3600, no failure; orders complete at 2052.3, 2653.9, 3252.3 | 13 moves to parking areas | |
| SR-01 under free flow, `StayInPlace` | to 3600, no failure, **no order complete**; 638 steps | none: no vehicle is moved and none is failed | `A-1` ends idle on `W0:5`, a service node, and `B-1` and `C-1` never leave their parking nodes |

So under `congestion` the stock slot never stays in place on a service node and fails nothing: it behaves as a
parking policy, which in SR-01 gives `NearestParking`'s run and in SR-03A another run, since its choice of parking
area can differ. Under free flow it leaves the vehicle where its mission ended. The corrected texts say both halves,
each with its mode. The last row is what the guide states for
free flow: `A-1` rests in the aisle between its missions, so by the aisle rule of the test policies (W77) the aisle is
held for `B-1` throughout and no B mission is given (the reading of the counts above, not traced event by event). It
is a property of that rule with a rest slot that leaves vehicles in aisles, recorded for plan 4.

**Not run by this task:** CPython 3.12, 3.13 and 3.15 (the digests of SR-01 and SR-03A were found equal on 3.15.2 by
Task 47, by hand); the browser specs and the map screenshots (no Studio source changed in plan 3; plan 5 draws the
plant); `publish.yml`'s job; `benchmarks/large_fleet.py` (last measured by plan 2's fix round; plan 3 changes nothing
on its path but the default-empty keyword above); the native Windows and macOS execution lanes of CI.

## Decisions

### P3-D1 to P3-D15, with the rulings given

The decisions the plan took before it was built (plan 3a, "Decisions this plan takes"), each with what was ruled on it
and how it stands after the building. W ids are the design's (§4).

| Decision | What it decides | Ruling | As built |
|---|---|---|---|
| P3-D1 | Two-lane interface backbones (W39; companion G-36) | Confirmed by Davide on 2026-12-02, who decided W59 with it. Amended by his rulings W70 and W71 at Task 37's gate (2026-12-06), and by W72 and W73 of the coordinator on his delegation (the same evening) | Built. The residual cycle stands with two pinned examples; the third no longer forms in the plant ("Two-lane backbones"; "W72") |
| P3-D2 | The fixed rules run once per settle pass, production then admission (W50) | Confirmed by Davide on 2026-12-02 | Built (Tasks 40 and 43) |
| P3-D3 | Plant rules inside the fleet's transaction (W49) | Confirmed by Davide on 2026-12-02; built by plan 1, Task 9 | `PlantRules` is one `MissionRules` |
| P3-D4 | Extension points of the coordinator (W49) | Confirmed by Davide on 2026-12-02; built by plan 1, Task 10 | Used as written; what they do not cover is met through private names of the generic layer (Task 41, below), listed once in the design's amendment at the end of plan 3, "Left open, and for whom" |
| P3-D5 | The configuration's form: the companion's parameter names, `None` for a value not given, `Decimal` numbers | No ruling of its own | Built (Task 33). The fix wave of part A added that a default depending on another value follows it (X-14) |
| P3-D6 | `composition` optional in plan 3 (W45) | Confirmed by Davide on 2026-12-05 (blanket confirmation) | Built (Task 34) |
| P3-D7 | Slots see `ShippingOrder`, never the demand's `Order` with its deviation | W76 (the coordinator on Davide's delegation, 2026-12-06) answers the point the gate review raised for Davide: a slot may read the demand's laws from the configuration, never a realisation before its event | Built (Tasks 38, 43 and 45; AC-14 and AC-41 check it) |
| P3-D8 | Orders are not entities (W44) | Confirmed by Davide on 2026-12-05 (blanket confirmation) | Built |
| P3-D9 | Commitment is recorded by events | No ruling of its own | Built (Task 42): `commitment.made` and `commitment.released` |
| P3-D10 | The retry delay of a give-up is `traffic_wait` | No ruling of its own: companion M-10 settles it and plan 1 builds it (Task 9). W61 (Davide, 2026-12-03) rules that a vehicle in that state may be moved out of the way | Built by plan 1; `PlantKPIs` counts the delay in a mission's active time and in operational occupancy (Task 46) |
| P3-D11 | AC-55 is owned by plan 3, with test policies that choose as the reference policies for SR-01 | No ruling of Davide. W77 and W78 (the coordinator, 2026-12-06) changed the reference policies after the derivation: the comparison runs with the aisle rule off, and plan 4 derives its own chronology for the named policies | Built (Tasks 39, 43 and 47): no difference in 171 events |
| P3-D12 | A line is drawn for every batch, also when one line is free | No ruling of its own | Built (Task 40) |
| P3-D13 | The storage and retrieval helpers are asked through the view, which validates each answer | No ruling of its own | Built (Task 41) |
| P3-D14 | Seed and warm-up (W51) | Confirmed by Davide on 2026-12-05 (blanket confirmation) | Built (Task 38) as amended on 2026-12-06: the warm-up is `env.warmup`, and `build_plant` raises `ValueError` when it differs from `run.warm_up` |
| P3-D15 | No slowing with the battery (W52) | Confirmed by Davide on 2026-12-05 (blanket confirmation) | Built (Task 38) |

The plan named P3-D6, P3-D8, P3-D10, P3-D11 and P3-D14 as deserving the maintainer's ruling. P3-D6, P3-D8 and P3-D14
have his confirmation. P3-D10 and P3-D11 have none of their own and stand as built; they are his to overturn, as are
W72 to W78.

### Part C: the controller's rulings (Tasks 45 to 50)

The rulings of the controller session of stage 5c, each with its cost if wrong. None changes generic code except the
one on `Missing.diagnosis`.

- **The plan read against the code** (`22f53ba3`, 23 disagreements of an explorer's check, all resolved in the plan's
  "Amendment of 2026-12-06"). AC-55's KPIs come from a second run to 2400.5 s, in which `O_W` is order 1 alone, since in
  the run to 3600 the KPIs are window means over three trucks. The existing chronology test moves to
  `test_chronology.py` and gains the order within an instant and the KPIs; no second comparison is written.
  `SR03A_ROWS` moves to `support.py`. The experiment's model is `plant_model.py`, copied with `policies.py` into a
  project of its own, with the warm-up on the model's declaration. "Draw counts of every stream" reads the state of
  every named stream. The pinned trace bytes are those of SR-01's fixed demand, not of a drawn one. The example's
  fixture has seed 19 and 2,000 events per chunk, and the example builds `Environment()`. `plant/__init__.py` exports
  the configuration names in Task 49. Cost if wrong: small reshapes of tests.
- **Task 45.** Accepted as built: `.gitattributes` keeps the fixture's bytes (`-text`); `check_order` refuses a profile
  that is not None or an index, so a bad one is a demand error at the issue; `-0.0` is written `0.0`; AC-14 draws its
  lead time from uniform(1200, 1500) and its deviation from uniform(-300, 300), so that all four demand streams are
  drawn. The helpers `canonical_order`, `trace_header` and `trace_line` stay public in `plant/demand.py` and are not
  exported from the package (the final review's minor 8): no effect on a user.
- **Task 46, the review's finding I1.** Companion M-10 binds over the plan amendment's "service times from
  `agv.state_changed`": `PlantKPIs` leaves the phases with a positive distance out of a mission's service time. Plan 1's
  `FleetKPIs` still counts the truck bed in `time_service`: an open deviation, see the amendments. Cost if wrong: a C
  mission's service time differs from the fleet's share of `service` by the time on the bed.
- **Task 47.** The lane counts are taken from events; a row held without a mission needs time to count; the detectors
  are exercised by tests of their own (the review's findings I1 and I2). Order 1's lateness and yard wait are 0 by
  construction of SR-01 and are compared as the plan asks ("After Task 47").
- **Task 48.** One experiment on one local slot, with a fourth configuration that fails before the warm-up, so
  `failures()` is `{"battery_depleted": 4}` and not the plan's 2 (two from the undersized battery after the warm-up, two
  before it). A model parameter cannot default to None, so the rule is in the `Params` docstring: a field whose name
  holds `__` is applied in every run, its default included. AC-17 (a) runs on the generic line world. `stalled` is
  reported at the first answer past the bound (decision 10,001). The test reads the attempt's details through private
  names of the store, as plan 1's scheduler test does (accepted). Cost if wrong: test shapes only.
- **Task 49.** The example's policies are its own and follow the test policies; the guide builds SR-01 from its file
  form in each run block. The review's findings were fixed in `0b741433`; its concerns about W75's reason, the deadlock
  diagnosis and what `validate` checks are corrected in the amendments by Task 50. Deferred, minor: the example prints
  its failure line last and its failure path has no test.
- **The final review of part C, finding I2: `Missing.diagnosis`.** A failed replication's diagnosis was stored with its
  attempt and not reachable from the experiments API. Ruling: an additive field `Missing.diagnosis`, read from a new
  key `failure_diagnosis` of the store's replication record, None for every other replication and for an older store
  (`e30422ee`). Reason: the release's goal asks for the instant, the kind and the diagnosis of a failed run; W58's
  letter (kind, instant, KPIs) was met and the goal was not. Cost if wrong: one field on plan 1's `Missing`, removable;
  the coordinator may overturn it. Recorded in the design (W58's row, §5.7 and its amendment). Accepted with it:
  `Missing.to_dict()` carries the whole diagnosis of each listed failure, bounded by the report's limit of listed
  items; Studio's type of a missing replication lacks the failure fields (as before; plan 5).
- **The final review, other findings.** The guide's replay now compares digests that exist, with a test
  (`test_a_replay_of_a_generator_run_has_its_digest_and_kpis`); the experiment test has a timeout of 240 s (8 s on
  CPython, 20 s on PyPy against the default 60 s). A follow-up, not built: nothing checks that the horizon of a managed
  model's declaration equals `run.warm_up + run.observation_duration` (the guide states it).
- **Task 50.** The corrections to the companion and the design are in their amendment sections, each with its reason.
  The correction of W75's wording does not change the decision. No code changed.

### Task 47

- **The comparison reads events.** The order within an instant needs the events in their order of emission, so the
  pallet on board and the pallet placed are the `pallet.moved` from the mission's origin onto its vehicle and from the
  vehicle to its destination, and confirmation, start and conclusion are `mission.confirmed`, `mission.started` and
  `mission.concluded`. The missions' recorded instants are checked against them.
- **`unordered` and `assumed_order`.** The unordered pair must be adjacent among order 1's events and may come in
  either order. Each assumed group is checked apart before the whole sequence, so that a difference there is named as
  an assumed order, which the fixture says is to be explained rather than counted.
- **The KPI run.** The run to 2400.5 s is SR-01 with `run.observation_duration` 2400.5 (the plant's horizon), so
  the window is `[0, 2400.5)` and order 2's deadline (3000) is outside it. Its yard waits are compared with the
  run's own events for order 2, which the chronology does not derive.
- **Where the lane test lives.** `test_the_lane_checks_hold_on_the_reference_scenarios` is in `test_determinism.py`,
  one case per scenario; it also checks the pinned digests with subscribers attached. The counter, `LaneCounts`, is
  in `support.py`, so that the scripted lane test of `test_intake.py` uses it; its counts are pinned in the test.
- **A row held without a mission needs time.** The counter is updated after every event, so a vehicle that concludes
  a mission in a row and starts the next at the same instant opens and closes an episode at one instant; such an
  episode is not counted (first fix round: it was, and SR-01 showed 30 episodes, 25 of them of 0 s).
- **The digest-only runs** subscribe nothing but the semantic digest, and are what the fresh processes run.

### Task 46

- **The start of a restarted mission is its first start.** A mission that gives up returns to its vehicle's queue and
  emits `mission.started` again when it restarts. `<t>_active_time_mean` runs from its first `mission.started` to its
  conclusion; `<t>_open_missions` counts it from its first start; `<t>_open_partial_mean` clips the time since its
  first start. The retry delay is a wait of the started mission (`TRAFFIC_WAIT`, P3-D10), so it belongs to the
  mission's active time, as its other waits do. Plan 1's `FleetKPIs` measures `empty_leg_time` from the first start
  too. The confirmation-to-conclusion time is the same under either reading.
- **M-11 follows the same reading.** A vehicle counts in `operational_occupancy` from a mission's first start to its
  conclusion or revocation, through its give-ups and retry delays. It counts in `productive_activity` only while it
  travels or is in service with a mission in progress: from each start to the give-up or conclusion that follows. A
  make-way move during a retry delay is occupancy and not productive activity. `test_kpis` checks this on a real
  give-up in the plant (`GiveUpOnce`, B-1 blocked by A-1 in the aisle's zone): concluded, open at a horizon inside
  the delay, and revoked during the delay.
- **A mission's distances and service time cover all its attempts.** Arcs completed and service time spent while the
  mission was in progress count, including those of the attempt that gave up. An arc counts at its `agv.move_ended`
  on the arc's end node, with the length of the plant's network graph, read when the collector is built. A service
  phase's distance is loaded while the pallet is on the vehicle (from the `pallet.moved` events), so the dock's
  `travel_in` is loaded and `travel_out` unloaded, without naming the phases. Service time is the vehicle's time in
  `SERVICE` while the mission is in progress, closed at `mission.concluded`, less the duration of every
  `service.phase` of the mission with a positive distance. M-10 counts the travel inside a truck once, apart from the
  drop-off, and the distances already count it as travel. A lift and a descent have no distance and stay service. In
  SR-01 a C mission's service time is 8 s (pick-up and drop-off), not 21.6 s.
- **Plan 1's `FleetKPIs` counts the truck bed in `time_service`.** It reads the vehicle's state, which stays
  `SERVICE` through a service's phases. This is a deviation of the generic layer from M-10. It is an open deviation,
  see the amendments (companion M-10 and "Amendments from plan 3"; design, "Amendment at the end of plan 3");
  `PlantKPIs` follows M-10. `attach_kpis`' docstring states it, and the SR-01 test pins both readings.
- **The window and its empty case.** The window is `observation_window(env)`. Rates, time-weighted means,
  `observed_duration` and the clipped means of open activities are absent when its length is not positive. Counts are
  present; the counts of the state at the window's end (backlog, open waits, stays and missions) are 0 when the run
  stopped before the warm-up ended (the state there was not observed). After a failure `O_W` and the minimum delays
  use the effective window `[t_0, t_stop]`: an order incomplete at `t_stop` is censored there (R-08). An order is past
  its deadline when the deadline is before the window's end. A failure at exactly `t_0` gives the window
  `[t_0, t_0]` of length 0: the events at `t_0` are in it and the counts at its end are reported, while every
  duration-based KPI is absent.
- **Populations read from events.** A rack pallet is present until the `pallet.moved` that takes it onto the vehicle,
  whatever its exit reservation (M-07); that move is the physical take, after the base time and before a descent.
  Rack slots reserved for drop-offs come from `position.reserved` and `position.released` with `exit` false. Pallet
  throughput counts `pallet.moved` into a truck that a `truck.admitted` named. `staging_pallets_mean` is the pallets
  of all areas together; `staging_assigned_share` and `staging_assigned_empty_share` are means of the areas' shares.
  A mission's type comes from its origin holder: the plant's stands, racks and staging areas, read at build.
- **Per-plant names.** `PlantKPIs` writes its KPIs, the fixed ones then those of each area and fleet, to the
  instance's dictionary before `attach`. `Collector.kpis` is a class variable, and assigning it through the instance
  is a `ty` error. Names hold `:` (`area-0.0:pallets_mean`, `A:operational_occupancy`).
- **Attachment.** `Plant.attach_kpis()` attaches `PlantKPIs`, then `FleetKPIs` and `TrafficKPIs` of each fleet, and
  returns them as `PlantCollectors`. After activation it raises `RuntimeError` naming `attach_kpis` and attaches
  nothing; `PlantKPIs.attach` refuses alike. Before attaching anything it checks every key of the collectors it makes
  against those of the environment's collectors. A clash raises `ValueError` with nothing attached: a second call, or
  a `FleetKPIs` of one fleet attached by hand.
- **Test set-ups.** AC-19 emits the plant's events from a script in a plant with an empty demand trace and slots that
  decide nothing. AC-18 runs SR-02 with a charging slot that sends B-1 and C-1 to charge at 0. Its horizon, 622.8, is
  the middle of the first overlap of an A mission (605.0 to 631.9) and a production (620.3 to 625.3), found by a first
  run to 900. The SR-01 values use the window [1500, 2400), in which order 1's truck is loaded (six C missions with
  the truck bed's phases) and no order is due: order 1's deadline is 2400, at `t_1`. AC-34's failing run is SR-02 with
  `E_max` 0.005 and a warm-up of 100, which fails `battery_depleted` at 13. R-08 inside the window uses the same
  set-up with a warm-up of 5 (window [5, 13], `D_eff` 8) and scripted orders due at 10, 13 and 20. The boundary test
  scripts events at `t_0` and `t_1` and a deadline at `t_0`. Seeds 9950460 to 9950467.

### W72

The ruling (2026-12-06, the coordinator on Davide's delegation, with its addendum of 18:35 and the coordinator's
corrections of the evening): a rack aisle admits one vehicle at a time. Built as the investigation's remedy A with A2;
the second half of W72 (at most one active mission per aisle in the reference and test policies) was suspended here
and built later as W77 ("W72's second half (W77)", below); the report's mechanism 2 (a holder waiting to reverse still counts in its old direction in a derived
corridor) is not changed in the generic controller.

- **One zone per service aisle, not one per block.** `plant_network` declares for each service aisle `k` one zone
  `aisle:W<k>`, capacity 1, hold-back, after the rows' lane zones. Its members are the aisle chain's nodes that are not
  crossings (longitudinal: `W<k>:in`, every vertical, `W<k>:out`; transverse: every vertical) and the pairs of
  consecutive members inside each block (the stretch between two crossings); no crossing node (`X<m>:<k>`, `H<h>:<k>`)
  and no pair with one is a member, as G-34 leaves a row's connector to its junction out. SR-01: `W0:in`, `W0:0` ...
  `W0:5`, `W0:out` and 7 pairs. SR-03A: `aisle:W0` is `W0:0` ... `W0:5` with `W0:0~W0:1`, `W0:1~W0:2`, `W0:3~W0:4`,
  `W0:4~W0:5`, and `aisle:W1` likewise; its junctions are `H0:<k>`, `X0:<k>` and `H2:<k>`. The addendum's "each block
  of a service aisle is a zone" was first built so (`aisle:W<k>:<b>`) and changed on the coordinator's correction:
  per aisle, not per block, because with a zone per block a vehicle in one block of an aisle holds that block's zone
  while it asks for the other block's across the cross aisle, and a vehicle in the other block does the reverse: the
  investigator's counts with a zone per block left SR-03A deadlocks in 4 of 50 spacings, 10 of 50 random demands and 9
  of 50 environment seeds (for example random seed 32 at 253.5, AB-2 on `W0:2` and AB-4 on `W0:3`); with one zone per
  aisle that shape cannot occur. The zone's nodes are the prototype's (`azone`): the generated networks of SR-01,
  SR-01 with a cross aisle, SR-03A, SR-03A with two cross aisles and SR-04 were compared with the prototype's, node,
  arc, length, passing, capacity and zone member by member, in declaration order, and are identical. Not `H0:in` and
  `H0:0`, the ruling's first wording: they lead to the other aisles too, and with two-lane end aisles a waiter there
  blocks nobody's way out.
- **Two-lane end aisles** (G-36 as amended). In a transverse warehouse every node of both end aisles (`H<h>:in`,
  `H<h>:<k>`, `H<h>:out`) has `cross_aisle_capacity` and the arcs between consecutive ones pass, exactly as an
  internal cross aisle's; the connectors to the backbones stay single and not passing. In SR-03A eight capacities go
  from 1 to 2. Without it the investigator's prototype failed SR-03A in 94 to 100 % of runs (the waiter for the aisle
  stood on `H0:in`, the leaver's way out). The end aisles' width was already `l_cross_aisles` (G-23), the same as an
  internal cross aisle's: two-lane is a capacity and a passing rule, not a width, so the geometry, the sizer's
  footprint (`Y_warehouse` of a transverse warehouse) and every geometry and sizer test are unchanged.
- **No corridor over an aisle zone: a generic keyword.** `ReservationController(no_corridor=...)`, node ids, empty by
  default; at activation the controller leaves those nodes out of corridor derivation together with the live lanes'
  nodes (R1, W67), and an id that is not a node of the graph raises `ValueError`. The plant's builder passes
  `PlantNetwork.aisle_nodes()`. The change is the smallest that does it and changes nothing for a model that does not
  pass the keyword: the controller's only other input to `TrafficNetwork(no_corridor=)` is unchanged, and no generic
  world passes it, so the generic benchmarks give the plan 2 fix note's values (Gates, "W72: aisles as zones"). It is
  a fix-wave choice between two equivalent forms. A first build used `derive_corridors=False` in the plant's builder,
  with no generic change, after checking that on every plant network every corridor derived with only the rows left
  out lies over an aisle zone; the full suite passed with it (8,602 passed, 99.38 %). The coordinator then asked for
  the keyword, which states the rule (W67 extended to aisle zones) rather than relying on that property of the
  generator; the property stays tested (`test_no_corridor_is_derived_over_the_rows_or_the_aisles`: on SR-01, SR-03A,
  SR-04 and 40 random plants, the rows alone leave corridors, all over aisle zones; rows and aisle zones leave none;
  the built SR-01 and SR-03A have no corridor). A generic rule over every zone of capacity 1 with hold-back was not
  used: the investigator measured that it moves 19 generic tests. Why the corridor must go: a vehicle that left the
  aisle onto a junction keeps the derived corridor while it holds the junction, and two waiters on the node before
  then need it the other way; SR-03A as specified, with zones and two-lane end aisles but the corridor kept, deadlocks
  at 2588.1 (the investigator's run).
- **`PlantInvariants`** checks, under `congestion`, that at most one vehicle is on the nodes of each aisle zone,
  standing on one or moving onto one, located from the `agv.move_*` events as its row check. The reference scenarios'
  vehicles have length 0, so a node is a vehicle's whole extent. `test_the_aisle_check_finds_two_vehicles_in_one_aisle`
  feeds it a violation and a legitimate sequence (a vehicle waiting on the junction until the other has left).
- **`test_backbones.py` mirrors the plant**: its controller takes `no_corridor=net.aisle_nodes()`; the four scenarios
  that started two vehicles in the aisle start them outside it (Changed expectations). Not every backbone case they
  pin held as first rebuilt: the waiter cycle still deadlocked with one lane and not with two, but it had lost its
  through traffic (T, held back by the aisle's zone, reached `B:3` after W had left it, and the one-lane cycle named
  R and W only); the review restored it by sending R to rest later ("W72: the review's fixes"). W71's example still
  does not deadlock and its single-lane form still does; W71's second residual (a waiter whose junction is full)
  deadlocks at the same instant with the same four vehicles and holdings; the first (four head-on) is unchanged.
- **W71's third residual no longer arises in the plant.** It needs a two-place backbone node filled by two vehicles
  waiting for a single-place neighbour held by a third that leaves through that node. With W72 the neighbour `W0:out`
  is in a hold-back zone, so the two waiters wait for it on the nodes before `B:4` (`B:3` and `B:5`) and `B:4` stays
  free for V: no cycle. The plant's networks now give a backbone node no single-place neighbour outside a hold-back
  zone or a dead-end branch (a row's access node, an aisle's node, a line, a dock, a parking or station path; the end
  aisles' accesses have two places), and a dead-end branch keeps its waiters off the root the same way (checked: with
  V on `PC` and P and Q sent to `PC`, they wait on `C:1` for `C:0` and the branch, and V passes). The shape is still
  possible in a generic model; the test keeps the scenario and pins its new outcome, and its single-lane form still
  deadlocks (at 22.5). For the companion's G-36 text: its third example no longer occurs on the plant's network. The
  review's fixes made this exact (next section): the two-lane run is a standstill of a hand-built case, the plant
  refuses its rest moves, and the single-lane deadlock is a head-on.
- **Known remainder** (the investigator's counts, 50 runs per family, `WaitOnly`, test policies, with this build's
  zones): SR-01 with `N_B = 2` 0/50 fixed spacings and 0/50 random demands; SR-04 0/50 seeds over its first five days;
  SR-01 shared 0/50 fixed and 3/50 random demands, one shape (AB-1 on `L1` with its pallet waits for `aisle:W0`, held
  back off `A:1`, while AB-2 in the zone is bound for `L1` and may not stand on `A:1` either, since the dead-end rule
  claims `A:1` and `L1` together; it needs a line whose backbone node is the aisle's junction and two vehicles serving
  that line); SR-03A 0/50 environment seeds, 3/50 spacings from 150 to 640 s and 5/50 random demands, every one W71's
  first residual on the internal cross aisle (two vehicles on `X0:1` waiting for `aisle:W0` and `X0:0`, two on `X0:0`
  waiting for `X0:1`). No rule was added for them (the ruling: record, do not stack rules). The gates as specified
  pass.
- **Does the sizer or the companion assume two vehicles working in one aisle at once?** The sizer does not, but it
  does not check the converse either. S-23 sizes each fleet from nominal mission times with no traffic and no waiting,
  `N_f = ceil(lambda_p x t_mission_f / (utilisation x availability))`, and nothing in §4 bounds the work of one aisle:
  under W72 an aisle serves one vehicle at a time, so its occupation per pallet (the A drop-off's and the B pick-up's
  time in the zone, from the claim on the junction's leg to leaving the last member; in SR-01's order 1 about 13 s for
  A and 21 s for B against one pallet every 100 s) is an unmodelled bound on throughput that a sizing with many
  vehicles per aisle can exceed. The footprint does not change. The companion assumes it in two places: K-03's
  exclusive service of an aisle node ("a vehicle that arrives while another is served waits in `operational_wait`",
  F-33) and AC-21 ("an A drop-off and a B pick-up at that node at once") presuppose two vehicles in one aisle. Under
  `congestion` with W72 the second vehicle now waits outside the aisle in `traffic_wait`, so that `operational_wait`
  at a rack vertical no longer occurs in the plant; it still occurs under free flow (F-33 enforces no zone). AC-21's
  test is plan 2's generic rack test, which has no aisle zone and is unchanged. Nothing else in §3, §4, §8 or §11
  relies on concurrent use of an aisle.

### W72: the review's fixes

The review of the W72 build and the coordinator's rulings on it (2026-12-06). Every change is listed in Changed
expectations ("The review of W72").

- **Every node of an aisle zone is a service node** (W56 lists a rack's aisle nodes; the rows' access nodes and
  junctions are service nodes, W37, F-13). In a longitudinal warehouse this adds `W<k>:in` and `W<k>:out`, which were
  members of the zone and not service nodes: a vehicle could rest there and hold the aisle to the horizon with no
  failure. Now `PlantNetwork.service_nodes` holds every node of an aisle zone, and `WarehouseRack.service_nodes()`
  returns the nodes of the aisle zone that covers its verticals, so that a rest move there is refused
  `target_is_service_node` and `stay_on_service_node` applies. In a transverse warehouse the zone's nodes are the
  verticals, already service nodes. No plant run moved: no vehicle of the reference or gate scenarios rested on an
  aisle access.
- **W71's third residual, as it is now** (the coordinator's ruling of 19:50). W72 removed its example as a deadlock.
  With two-lane backbones its shape does not exist in the plant's networks: no two-place backbone node has a
  single-place neighbour outside a hold-back zone or a dead-end branch (checked over SR-01, SR-03A, SR-04 and 200 random
  plants, as a committed test; the review checked the same). The example's two-lane run in `test_backbones.py`, whose
  world has no rack, runs to its horizon: P's wait for the aisle stays open behind Q, idle on `W0:in`, a stuck wait. It
  is a standstill of a hand-built case, not a deadlock and not a failure of a reference scenario, and in the plant it
  cannot be scripted, since the rest moves to `W0:in` are refused (pinned with the plant's rack in the world). With
  one lane the run deadlocks at 22.5 as a head-on: V on `B:4` waits for `B:3`, P on `B:3` waits for `B:4`, Q behind V
  on `B:5`; single-lane backbones admit head-ons whatever the aisle. The first two residuals stay pinned as deadlocks.
- **The waiter cycle's through traffic** is restored by sending R to rest at 56.0 instead of 42.0 (the review's
  probe): T, held on `A:0` by the aisle's zone until 34.4, reaches `B:4` at 52.1, while W still waits on `B:3`.
- **Where a held-back waiter stands** (companion G-38 corrected). A vehicle that finds the aisle held waits on the node
  before the aisle's junction, the node joined to the end of the aisle it enters by, not on the junction: the zone is
  claimed with the leg onto the junction, as a row's is. Known limits, recorded and not changed: in SR-01 the aisle
  waits of the A vehicle stand on the line node `L1`, of capacity 1 and a service node (the known remainder of SR-01
  with shared management under random demand, 3 of 50 in the investigator's counts, is this shape); where a row's
  junction is also an aisle's junction, a vehicle leaving the row may wait for the aisle on the row's access node and
  so hold the row (reasoned from the claim rules, not run; the same shape existed under the corridor; SR-03A and SR-04
  have no such node).
- **`cross_aisle_capacity` 1** under `congestion` reopens the SR-03A deadlock under `WaitOnly` (the review's probe:
  `deadlock` at 445.5 naming AB-3 and AB-4, the waiters on `H0:in` of capacity 1). Recorded in companion G-36; no
  validation is added.
- **`no_corridor` is validated whatever the corridors**: an unknown id raises `ValueError` at activation also with
  `derive_corridors=False`, as the docstring said, and a single string raises `TypeError` at construction. Valid input
  behaves as before (the live lanes are read only when corridors are derived), so the generic benchmarks were not
  re-run. The keyword is documented in the intralogistics guide and the changelog.

### W72's second half (W77)

The ruling (2026-12-06, the coordinator on Davide's delegation: lifted from suspension at 19:50, carried out under the
addendum of 20:15): the test policies keep at most one active mission per rack aisle, as the investigator's prototype
does, with the trigger it needs in plant code. A rule of the reference policies, as W59 is for rows, not a check of the
plant: nothing in the plant enforces it beyond the zone of W72, and no rule name is registered for it.

- **The definition** (`PlantView.held_aisles(agv)`): an aisle is held for a vehicle while another vehicle is in it, or
  while another vehicle's confirmed mission, in progress or queued, has its rack service still to do there: an A
  mission until it is concluded, a B mission until its pallet is picked up. `PlantView.aisle_of(position)` gives the
  aisle zone of a rack slot. The coordinator receives each aisle zone's member nodes from the builder
  (`PlantCoordinator(aisles=)`, `aisle_at(node)`).
- **A vehicle counts as in an aisle by where its motion goes, not by `current_node`** (`PlantView.vehicle_aisle`).
  During an arc `current_node` is the node the vehicle left, so a vehicle departing out of the aisle would still count
  as in it until it arrives; the prototype polled every second and did not see this. With a trigger at the departure,
  the slot asked then would find the aisle still held and not be asked again. While a vehicle moves, its aisle is the
  aisle of its motion's target (`agv.motion["to"]`); at rest, the aisle of its node.
- **The trigger `AISLE_LEFT`** (`PlantTrigger`, subject the zone's id `aisle:W<k>`): raised by `PlantRules.departed`
  when the node left is a node of an aisle zone and the vehicle's motion goes to a node outside that zone (the motion
  is set before the departure is told). It is in `MISSIONS_AB_TRIGGERS` and not in `MISSIONS_C_TRIGGERS`: C missions
  neither start nor end in a rack. It is raised only for a fleet that carries the plant's rules, as every fleet of
  `build_plant` does. With it, no polling `Wait` is needed.
- **The policy** (`AppointmentNearest`): an A request takes the storage slot's first slot outside the aisles held for
  the vehicle chosen as before, a B request the retrieval slot's first pallet outside the aisles held for its chosen
  vehicle; a request the rule alone leaves unserved is passed over for the next. Ties and orders are as before.
  `test_controller(config, aisle_rule=False)` switches the rule off; it is on by default.
- **The test policies serve A requests first and so starve B in a single-aisle plant**: in SR-01, B1 waits from 631.9
  to 760.3 while A-1 chains its six A missions into the one aisle (each conclusion is followed at the same instant by
  A-1's next A mission, A-1 still standing in the aisle); B-1 gets B1 at the `AISLE_LEFT` of A-1 leaving after A6.
  Plan 4's named policies give a held aisle to the oldest open request whatever its fleet (W78).
- **SR-01's first order with the rule** (measured, the fixture untouched): 89 of the 171 events differ, 83 shifted by
  -35.6 to +128.4 s and 6 gone (the traffic waits of A2, A4 and A6: 0 waits for the fixture's 3). The first is B1's
  confirmation, 631.9 to 760.3. A2 to A6 come 13.5 to 35.6 s earlier, B1 to B6 121.2 to 128.4 s later (column 10 opens
  at 931.8 for 805.2), and A3 to A6 and B3 to B6 use other slots (A3 into `rack-W0/4` for `rack-W0/0`, which B1 has not
  yet emptied). The C missions, the truck, the area and the orders do not move: order 1 completes at 2052.3, and SR-01
  completes three orders by 3600 with and without the rule. So the chronology test runs with the rule off (addendum of
  20:15), and one independent chronology with the rule on is derived in plan 4 for the named reference policy.
- **The gates with the rule**: SR-03A, SR-01 with `N_B = 2` and SR-01 shared run to 3600 under `WaitOnly` with
  `PlantInvariants` and no failure, completing the same orders at the same instants; SR-02 and AC-48 pass unchanged.
  What moved is listed in Changed expectations.
- **The review of the build (Fable, approved with fixes).** Its probes ran the committed rule on the investigation's
  nine families: 0 failures in 450 runs, every run to its horizon (SR-04 to 432,000 s); mean orders SR-01 3.58, with
  `N_B = 2` 3.68, shared 3.70, SR-03A 5.82, 7.00 and 6.56, SR-04 48.06; with `aisle_rule=False` every run equals the
  commit before, on 400 runs; no lost wake-up. Its fixes: K-06 runs with the rule off and on and gives fleet B the
  plant's rules back (above); the policy test checks every answer against the held aisles; `test_controller` refuses
  `aisle_rule=False` together with a `missions_ab` override (`TypeError`); `held_aisles` names the two changes that free
  an aisle with no trigger (a `replace_pallet` that moves a B mission's origin to another aisle, a segment out of an
  aisle that stalls); `PlantTrigger` says that `ROW_LEFT` and `AISLE_LEFT` come from `PlantRules.departed`, so a fleet
  whose rules are replaced, or a subclass that overrides `departed` without `super()`, raises neither.
- **Correction of 2026-12-07 (the fix round after the review of stage 5; W85).** "0 failures in 450 runs" is a count on
  the aisle investigation's seeds and not a property of the plant. The independent review of stage 5
  (`specs/research/2026-12-02-warehouse-stage-5-review.md`, I8 and its section 3) ran the same policies on other seeds:
  SR-01, SR-02 and SR-04 as given 0 of 350, and SR-03A under random demand 1 of 50 one-hour runs, a deadlock of W71's
  first residual between a backbone node and a cross-aisle access (`B:5` and `H1:out`). The rate to claim is W85's, in
  the design and the companion. This record is not otherwise rewritten.

### The gate review of parts A and B (fix wave)

- **A joint controller decides rest (I1).** F-20 gives a joint `PlantController` the rest slot's decisions, but the
  generic `Controller.decides_rest` is `rest is not None`, so a joint controller with no `rest` turned F-13's check at
  the end of the round off. A probe left A-1 idle on the rack service node `W0:1` to the horizon, with B-1 stuck behind
  it, and no failure. `PlantController.decides_rest` is now `joint or rest is not None`. The generic check names the
  slot `rest`. Under a joint controller, `PlantCoordinator._invalid` reports `controller` instead, since a joint
  controller has no separate rest slot. The rule stays `stay_on_service_node`, F-13. Test:
  `test_a_joint_controller_that_leaves_a_vehicle_on_a_service_node_fails` (`test_round`): the same joint controller
  fails at 786.2 on A-1 at `W0:1`. No existing test relied on the old value: AC-03's joint controller leaves no vehicle
  idle on a service node before its expected failure at 601, and `test_builder`'s joint controller is built, not
  run.
- **A missions slot decides only its own types (M1).** F-24 gives A and B missions to `missions_ab` and C missions to
  `missions_c`. Until now `apply` checked only the decision's class. In the round, an `Assign` answered by one of the
  two slots is now refused `not_permitted` when its pallet's holder gives the other slot's type. The same holds for a
  `Revoke` or `ReplacePallet`, whose type comes from its mission's origin (C-03). A joint controller (`controller`) is
  not checked. A decision whose type is none, or whose vehicle (the mission's, for a revocation or a replacement) is
  not of the plant's fleets, is left to the commands' rules. AC-41's revocation of another plant's mission thus still
  fails `unknown_mission`. Tests: `test_a_missions_slot_may_not_decide_the_other_slots_missions`, in both directions
  (`missions_ab` assigning a staged pallet, `missions_c` a racked one).
- **Slot checks only in the round (M2).** `apply` read `controller.asking` also outside a round. A script's
  `coordinator.apply(AssignArea(...))` was then refused or applied depending on the last slot asked. `apply` now makes
  the `PERMITTED` and type checks only while the coordinator's round runs (the generic `_in_round`, read only).
  Outside the round a decision is any code's command (W25) and is validated by its own rules. Test:
  `test_apply_outside_the_round_checks_no_slot`. It applies an `AssignArea` at 610 with `asking` left at
  `missions_c`, and the second call is refused `order_assigned_once`. The refusal in the round stays covered by
  `test_an_answer_outside_its_slot_is_not_permitted`.
- **The view's batches and commitment states (M3, F-22).** `PlantView.batches()` lists every batch made so far, which
  means one per (order, SKU) pair of each released order, completed ones included. They are sorted by the order's
  sequence, then by composition order, and each carries its state, line, `produced` and `picked`. The coordinator's
  own `batches()` stays in release order. `PlantView.commitment_states(order, sku=None)` counts the order's committed
  pallets in C-04's five states, `COMMITMENT_STATES`: `in_rack`, `to_staging`, `in_staging`, `to_truck`, `delivered`.
  A pallet on board is `to_truck` when its mission is C and `to_staging` otherwise. `delivered` is the committed count
  minus the other four. That count covers the pallets in the truck and those removed with it at the departure, whose
  entries the coordinator's weak table may have lost. The counts sum to `order.committed`. Tests:
  `test_the_view_shows_every_batch_by_order_sequence`, where order 2 is released before order 1, and
  `test_the_view_counts_each_orders_committed_pallets_by_state`, which follows SR-01's first order pallet by pallet to
  six delivered after the departure at 2052.3. The occupancy of rows and nodes (F-22's "network with ... occupancies")
  is left to plan 4's own query.
- **A replaced pallet raises no trigger (M4).** `PlantRules.replaced` makes the previous pallet available again
  without a trigger. Inside the round the pass that applied the replacement is repeated, so the slots asked for the
  instant's triggers see it. A direct `fleet.replace_pallet` outside the round asks no slot, and a slot sees the pallet
  at its next trigger. Ruling: no trigger is added. This is stated in the `replaced` docstring.
- **The configuration, demand included, is known to policies (M7).** `PlantView.config` shows the demand's parameters,
  including the deviation law `demand.arrival_deviation`. Under a constant deviation a policy can therefore infer an
  order's arrival before it happens. D-72 hides each order's own deviation until its truck arrives, not the law it is
  drawn from. Ruling: no change, stated in the `PlantView.config` docstring. **A point for Davide:** whether D-72's
  letter ("no deviation before the arrival") should also hide the law, or the policies may know it as a real control
  system knows its own planning parameters.
- **Seeds.** The new tests of `test_round` use 9950034 to 9950038, inside the module's range (9950015 to 9950039).

### Task 44

- **E-04's first decision point is the plant's.** `PlantCoordinator._start_vehicles`, a `@deferrable` method called
  after `_start_intake`, raises `Trigger.VEHICLE_IDLE` for every vehicle at activation, in fleet order, whatever the
  battery mode. In SR-02 the charging slot sends every vehicle to charge at 0. In SR-01 the rest slot is asked at 0
  and keeps every vehicle where it stands, on its parking node, so no result of SR-01 moved.
- **Dedication** (F-03). The coordinator keeps the dedication in two tables, by vehicle and by truck, and offers
  `dedicated_c` (`fleets.management_C == "dedicated"`), `dedication(agv)` and `dedicated_to(truck)`. `PlantView`
  forwards the last two. Under shared management the tables stay empty.
  - `PlantRules.confirmed` dedicates the vehicle of a C mission that has none, to the mission's truck
    (`dedication.started`).
  - `check_assign` refuses, after `column_not_current`, `dedicated_elsewhere`, then `truck_dedicated`. F-08 names the
    dedication last among a C mission's checks. Both rules are F-03. A refusal changes nothing.
  - The dedication ends at the truck's departure (`departed`), in `coordinator.loaded` after `order.completed` and its
    two triggers. It also ends when the vehicle is sent to charge (`charging`). The end emits `dedication.ended` and
    raises `DEDICATION_ENDED` with the truck as subject.
  - `dedication.started` and `dedication.ended` touch no entity state, like the order events: the dedication is the
    plant's.
- **E-08 in `PlantRules.charging`.** A vehicle of `fleet_of("C")` sent to charge, under either management, has every
  C mission of its queue revoked through `Fleet.revoke`, the last first, so that no follower's legs are checked
  again. Each revocation emits `mission.revoked` and raises `MISSION_REVOKED`. The pallets stay committed to their
  orders in staging (C-05). Then its dedication ends. A vehicle of the A, B or AB fleet keeps its queue. The hook runs
  inside `Fleet.charge` after its validation, so the order at the instant is the revocations, `dedication.ended`, then
  `charging.reserved`. AC-11 keeps the level above 0.
- **The test policy of missions C is restricted by dedication**, as §15's `ByAssignmentNearestVehicle` is: of the free
  C vehicles, those dedicated to no other truck, and only the truck's dedicated vehicle when it has one. Without the
  restriction, under dedicated management, it would answer missions the plant refuses.
- **Test setups.**
  - AC-11 sets V1's level to 0.2005 before activation, as the builder does, and the other vehicles to 0.9 through
    `initial_charge`. To show that V1's mission for X is accepted only once C-2's dedication has ended, C-2 is sent to
    charge by a direct `fleet.charge`.
  - E-08 has two more tests in `test_charging`. Under shared C, a C vehicle sent to charge before its first mission
    starts loses both its queued C missions, with no dedication event. An A vehicle sent to charge in the round that
    gave it a mission keeps the mission, which starts after the charge with its travel routed from the station's node.
  - AC-30 needs four changes at one engine instant, 100.0. The truck's arrival and the pallet ready on the line are
    the plant's own instants and land exactly. The B drop-off and the A conclusion are sums of phases rounded at each
    step. The B and A missions are given at 58.89999999999999 and 73.10000000000001, and the test asserts that both
    end at exactly 100.0. `find_confirmations` in `test_charging` finds the two instants again. It measures the two
    durations once, then tries the floats around 100 minus each, nearest first, within 60 units in the last place. A
    test asserts that it returns the two constants, so a change in how motion times are summed shows there, with the
    new values.
  - AC-41 runs one scenario in which each slot reaches its instant by its own `Wait`, and compares the registry's
    snapshot before each answer with the one at its `decision.applied`. An `AssignArea` changes no entity. A `Send`
    changes only the vehicle at the decision, since the parking place is freed when the vehicle leaves. The refusals
    of another plant's objects are one run each, failing at 605. The snapshot is the entity registry's. Orders,
    commitments and dedications are not entities, so they are checked separately.
  - AC-10 gives order 1's own pallet to AB-2, so that the line is free for order 2's pallet, ready at 61 while AB-1 is
    on the backbone after leaving the area.
  - No test of this task had to be shaped around the aisle-corridor deadlock: AC-23's two A missions and two B
    missions, AC-10's and AC-37's (free flow) missions do not meet it.
- **Seeds.** The new tests use seeds from 9950300: `test_charging` 9950300 to 9950309, `test_management` 9950310 to
  9950319, `test_slot_contract` 9950320 to 9950339. SR-02 runs with its own seed.

### Task 43

- **The yard.** At an issue the coordinator keeps the demand's `Order` privately, keyed by its `ShippingOrder` and never
  shown through the view. It schedules the truck's arrival with `_until` when the actual arrival is before the horizon.
  An arrival at the issue instant happens at once. At the arrival the `ShippingOrder` gets `actual_arrival`, the order
  joins the yard, `truck.yard_arrived` is emitted (with dock None for an order that has no area yet) and
  `TRUCK_IN_YARD` is raised. A truck in the yard is not an entity.
- **Admission.** `admit` runs in `before_round` after production, and at once after an `AssignArea`. For each dock,
  in index order, that holds no truck, it looks only at the first order of the dock's queue whose truck has not
  entered. That truck enters if it is in the yard; otherwise nothing enters. The docks are those of the staging areas,
  in the order of the areas, (dock, area). The order leaves the yard before its `Truck` is built, so that no event sees
  it both in the yard and as an entity. AC-43 checks that at every event.
- **Two dock queues, two meanings.** `PlantCoordinator.dock_queue(dock)` is T-02's queue: every order assigned to the
  dock's areas, once, from its assignment until its truck leaves (AC-06, AC-38). `PlantView.dock_queue(dock)` is the
  plan's interface: the orders of that queue whose truck has not entered yet, the ones admission still considers. An
  order whose truck is at the dock is in the first and not in the second. The names follow the plan; a later plan may
  rename one.
- **Departure.** `PlantRules.concluded`, for a mission whose destination is a `Truck`, calls `coordinator.loaded`. The
  vehicle is out of the truck by then (T-06). When the truck holds as many pallets as the order's quantity, the
  coordinator calls `truck.depart()` (plan 2's `pallet.removed` and `truck.departed`), sets `loading_end`, takes the
  order off its dock's queue and emits `order.completed`. It then raises `DOCK_FREED` (subject the dock) and
  `ORDER_COMPLETED` (subject the order). The order's `truck` is None after the departure; `entered_at` stays.
- **Completed orders.** `PlantView.orders()` leaves completed orders out, as its docstring already said, so
  `eligible()` does too. `PlantCoordinator.orders()` and `Plant.orders()` keep every order. `AssignArea` checks
  `order_completed` before `order_assigned_once`. So in AC-38, an order assigned again after its completion is refused
  `order_completed`, not `order_assigned_once` as the brief's text has it. Both rules are A-11.
- **Pick-ups.** The `ShippingArea` forwards its `picked_up` hook to `PlantCoordinator.unstaged`, which records the
  pick-up in the order's history. Under A-33, `pick_column` is the column of the first expected position not yet picked,
  and None once all are. When a pick-up completes the pick column, `column.done` and `COLUMN_DONE` (subject the order)
  follow. When it is the order's last pick-up, the area is freed: `area.freed`, and `AREA_FREED` with the area as
  subject. `pick_pallets` lists the pallets committed to the order in the expected positions of its pick column, not
  picked and without an exit reservation, by decreasing row.
- **The rules of a C mission.** `check_assign` refuses, in this order:
  - `no_order` (F-08, the rule B missions already use), for a staged pallet committed to no order, which only a
    mission under other rules can bring;
  - `truck_absent` (F-08);
  - `wrong_truck` (T-04), for a destination that is not a position of the order's truck, a staging position included;
  - `column_not_current` (A-33).

  The holders' checks come first. A pallet behind another in its row from the truck side is refused `lane_blocked`,
  so `column_not_current` is met only once the row's way is free. The tests take that into account.
- **The truck's name.** `TRUCK_PREFIX = "truck-order-"` is in `plant/coordinator.py`. `build_plant` refuses an
  environment holding a name with that prefix, live or retired, by reading the registry's private `_names`. Follow-up
  for the generic layer: a public way to list the names given.
- **`AssignmentNearest`.** It takes the orders whose truck is at its dock, by assignment sequence. It gives the first
  pallet of `pick_pallets` to the order's `truck_position`, with the free C vehicle of least route cost from its start
  node, ties broken by the index in the fleet (`_nearest`, as `AppointmentNearest` does). It answers one decision per
  call and never queues.
- **`PlantInvariants`.** The A-11 check pops an area at its `area.freed`, so a freed area may hold a later order. T-04
  now also requires every pallet in a truck the plant admitted to be committed to that truck's order. The truck's
  order is learned from `truck.admitted`.
- **Test setups.**
  - AC-02 uses two docks. Because `truck_absent` comes first, a pallet of an order whose truck is absent is refused
    `truck_absent`, so `wrong_truck` needs the other order's truck at a dock.
  - AC-06 slows fleet C's loaded speed to 0.02 m/s, so that C-1 is still in row 3 when B-1 arrives. B-1 waits on `B:4`,
    the node before the junction `B:3`.
  - AC-07 is split into four tests, one per case: `test_ac07_a_b_and_a_c_vehicle_for_one_row` (a),
    `test_ac07_three_vehicles_in_one_area` (b), `test_ac07_a_b_vehicle_leaves_its_row_while_others_pass` (c) and
    `test_ac07_a_path_through_an_occupied_position_is_refused` (d). Cases (a) to (c) give their missions under plan
    1's `MissionRules`, since they test the lanes and not the plant's rules. Case (d) answers through the missions
    slot under the plant's rules, and the holder's `lane_blocked` comes first.
  - AC-20's second vehicle waits on `C:3`, not on `C:4`. The dock's dead-end branch (`C:4`, `D0`) is claimed whole
    (chronology, assumption 2), and `C:3` is outside the dock node as AC-20 asks.
  - Review Focus 5 interrupts B-1's rest move on its last arc in row 2. `stop_node` stops at the first node beyond the
    arc's end whose distance covers the braking distance, so an interrupt on the connector would stop at `B:0`, while
    one on the last arc stops at `B:2`.
  - AC-43 runs 101 orders through the plant, with `PlantInvariants`, lane checks included, and its own yard check
    after every event: about 7 s, also under coverage. Two changes to the test support made that fit. The C-04 check
    counts commitments once per event instead of once per order and SKU. The state-duration check compares the
    absolute difference instead of building a `pytest.approx` at each comparison; `approx(abs=1e-9)` with no `rel`
    checks the same thing. The cost was 12 s before. `lanes=False` made no difference: the lane checks were not
    the cost.
- **Seeds.** The new tests use seeds from 9950200 (`test_trucks`) and from 9950220 (`test_missions_c`). The SR-01 gate
  runs SR-01 as written, with its own seed.
- **The aisle-corridor deadlock (generic, not fixed).** Two B-side vehicles under `WaitOnly` can deadlock in the aisle
  corridor `corridor:W0:0`. Vehicles moving in one direction share the corridor, so the second follows the first in
  westbound. The first then serves its slot and turns back east toward the node the second stands on. In an early
  AC-07 (b) probe, with scripted missions and no orders, the run failed with `deadlock` at 19.2 s: B-1 held `W0:5` and
  requested `W0:out`, and B-2 held `W0:out` and requested `W0:5`. The review reproduced it on SR-01 with `N_B = 2`
  and the test policies, at 1374.4. This is the generic traffic controller's behaviour, and no plant rule prevents
  it. The test avoids it by starting B-2 only after B-1 has left the aisle. SR-01, with one B vehicle, cannot
  reach it. SR-03A (four AB vehicles) and SR-04 (`N_B = 2`) can. Not fixed here, since no generic code changes; sent to
  Davide for a ruling.
- **Review fixes.**
  - `_sources` keeps a demand order only until its truck arrives, and none whose truck arrives at or after the
    horizon.
  - The name-clash error of `build_plant` names the trucks' prefix.
  - The helpers that both truck test modules use (`timed_order`, `plant_with`, `recorded`, `order_by_id`, `Assigning`)
    are in `support.py`.
  - New tests cover:
    - a truck in the yard entering at the instant of its order's `AssignArea`, with missions C asked in that round
      and the truck at its dock;
    - the two new invariant checks finding what they look for;
    - `wrong_truck` before `column_not_current`.

### Task 42

- **`pallet_not_available` is a refusal of `check_replace` too.** After `not_b_mission`, `wrong_sku` and
  `pallet_committed`, a replacement pallet that is not in a rack is refused `pallet_not_available`. C-05 asks for "an
  available pallet of the same SKU", and C-03 forbids a transport from a line to staging. Without the rule, a B
  mission could be given a pallet waiting on a line stand, since the B type's `compatible` accepts it. The rule has
  one companion id, C-05, also for the retrieval slot's answers. `pallet_committed` (C-03) stays reachable: a
  committed pallet already in staging has no exit reservation. A committed pallet in a rack is refused `pallet_taken`
  first, as the amendment says.
- **`order_completed` is registered (A-11) but checked from Task 43.** `ShippingOrder` has no completion until Task 43
  gives it `completed` and `loading_end`. An order can complete only after it was assigned, so until then such an
  order would be refused `order_assigned_once`. The check goes before `order_assigned_once`, as `_assign_area`'s
  docstring says, and AC-38 tests it.
- **Rule ids.** `unknown_order`, `order_completed` and `order_assigned_once` are A-11. `unknown_area` and
  `area_not_free` are A-01 (one dock, one order at a time). `not_a_staging_position` and `no_order` are F-08,
  `no_residual` C-04 and `wrong_position` A-31. `not_b_mission` is F-10. `wrong_sku` and `pallet_not_available` are
  C-05, and `pallet_committed` C-03.
- **Subjects and events.** `AREA_ASSIGNED` and `COLUMN_OPENED` have the order as subject, `PALLET_STAGED` the pallet
  and `ROW_LEFT` the area. `column.opened` is emitted when a column opens after drop-offs; column 11, open from the
  assignment, has the trigger but no event, as in the chronology fixture. `open_column` stays on the last expected
  column once every drop-off has happened.
- **The order's history.** The drop-offs made for an order are kept on the order, by position and pallet ids, and
  start empty at its single assignment: this is the reset of the area's position memory (A-32). A drop-off of a pallet
  that is committed to no order, or to an order its area does not hold (a mission under other rules), raises
  `PALLET_STAGED` and records nothing.
- **The C-04 invariant reads the exit reservation at `commitment.made`, not after every event.** The generic commands
  release a reservation a few events before the plant's notification: in `revoke`, `replace_pallet` and at a
  pick-up's end (`_take`). A per-event check would fire inside those transactions.
- **AC-32's wait is for the aisle's corridor.** B-1 waits on `B:3` for `corridor:W0:0` (with `B:3~B:4` and `B:4`),
  blocked by A-1. A-1 holds the corridor eastbound while it serves at `W0:3`, and the wait ends when A-1 leaves
  `W0:3`. B-1's route passes `W0:3` and is not routed again. The corridor is the generic controller's, as in the waits
  of the chronology (open point 2).
- **Changed expectations in plan 3 tests** (no plan 1 or plan 2 test changed):
  - `test_round.py::test_the_rule_ids_cover_every_rule_the_plant_can_meet`: `PLANT_RULES` grows from Task 41's four
    rules to 17.
  - `test_round.py::test_releasable_orders_and_the_controllers_triggers`: the controllers' triggers gain
    `AREA_ASSIGNMENT_TRIGGERS`, because `test_controller` fills area assignment with `ReleaseFirstFree`.
  - `test_round.py::test_an_answer_outside_its_slot_is_not_permitted` and
    `test_missions_a.py::test_k06_a_pallet_waits_on_its_line_for_a_free_slot` now leave the missions slot or the area
    slot empty, so that no B mission runs before what they test. Only their setup changed; their expectations did not.

### Task 41

- **The plant's view replaces the generic one by its private field.** Plan 1's `Coordinator` builds its `View` in its
  constructor and takes no other. The plan left two ways open: a hook in plan 1's class, or assigning the private
  field. `PlantCoordinator.__init__` assigns `self._view = PlantView(self, self._raised_pairs)` after
  `super().__init__`, before anything reads it; every read of the generic coordinator is `self._view` at call time.
  No generic code changed. Follow-up for the generic layer: a view factory that a subclass overrides.
- **`rule_id` through `_invalid`.** Plan 1's `Coordinator.inputs(item)` never receives the error. Every invalid
  decision goes through `Coordinator._invalid(item, error)`: a slot's answer, a helper's refusal (item None) and the end
  of round's `stay_on_service_node`. `PlantCoordinator` overrides `_invalid` to keep the error while the parent's
  method runs, and its `inputs(item)` adds `rule_id = PLANT_RULE_IDS[error.rule]`. Follow-up: an
  `inputs(item, error)` hook.
- **`PlantController` imports `control._listening`.** It asks each barrier slot by the slot's own `listens`, exactly
  as the generic controller does (a listed trigger matched by member whatever its subject; the slot's own `TIMER`).
  The private helper is imported rather than copied, so that both controllers keep one rule. Follow-up: make it
  public.
- **The companion ids of the generic rules.** `PLANT_RULE_IDS` maps the plant's four rules and every generic rule of
  plans 1 and 2: `wrong_fleet` F-02; `not_a_rack_slot` F-08; `not_permitted` and `not_a_free_slot` F-24;
  `pallet_taken` and `no_pick_up` C-03 (a pallet feeds one fleet, once); `pallet_not_at_position`,
  `destination_not_free` and `unreachable` F-08 (the checks of confirmation); `same_position` F-06; `incompatible`
  and `no_lift` F-04; `vehicle_busy` and `queue_order` F-09; `unknown_vehicle` F-02; `unknown_mission` F-10;
  `mission_started` F-11; `vehicle_charging` F-15; `same_node`, `target_is_service_node`, `stay_on_service_node` and
  `not_idle` F-13; `parking_full` F-16; `no_battery` E-01; `invalid_level` and `level_reached` E-05; `unknown_station`
  E-09; `holder_retired` T-07 (a departed truck); `wait_not_later` F-23; `request_closed` and `request_mismatch`
  F-24 (the plant opens no transport request); `lane_blocked` and `lane_conflict` A-21.
- **`not_permitted` comes first.** `PlantCoordinator.apply` checks `PERMITTED` for `controller.asking` before
  anything else, so an item that is not a decision at all is also `not_permitted`. A joint controller that sets its
  own name in `asking` (not `"controller"`) is not checked.
- **`AssignArea` is applied without effect in this task.** It names the order and the area in `decision.applied`
  and changes nothing; Task 42 gives it its rules (A-10 to A-13). It exists now so that the round's order (F-21) and
  `not_permitted` can be tested with the area slot.
- **The type in the diagnosis.** For an `Assign` it is read from the pallet's holder; for a `Revoke` or a
  `ReplacePallet` from the mission's origin position, which still says it once the pallet is on board.
- **The warehouse entry.** `PlantCoordinator.stored`, called by the `WarehouseRack`'s `dropped_off` hook, sets the
  pallet's entry at every drop-off end into a rack slot (only A missions drop into racks under the plant's rules), in a
  table held weakly by pallet, and raises `PALLET_STORED` with the pallet as subject. No event records it.
- **The view's choices.** `ready_pallets()` lists every pallet awaiting its pick-up on a line, also one whose A
  mission is confirmed (its position carries the exit reservation); `AppointmentNearest` skips those. `ordinal` is read
  from the pallet's id, `pallet-<n>` with `n` counted from 0 per environment. `distance` asks a `ShortestDistanceRouter`
  of its own through `lane_route`, with the fleets' lane nodes and the traffic controller's view, and gives the
  route's `path_length`; like `View.route_cost` it has no route from or to a row's node given as a plain node, and it
  keeps its answers by start node, goal node and in-row paths, so no position (of a departed truck) is held;
  `free_vehicles` lists in the fleet's order, the vehicles' indices, as §15 breaks ties; `route_length` is the length of the fleet router's route asked with no load weight.
  `storage(pallet)` answers `()` for a controller without a storage slot. The helpers asked in a round are kept, with
  their answers, for that round's diagnosis (`inputs["helpers"]`).
- **The test policies.** `NearestSlotFirst` gives every free slot with a route, by nominal time and then by the order
  of `free_slots()` (rack, then index). `AppointmentNearest` skips a vehicle without a route to the pallet and a pallet
  for which storage proposes nothing (K-06: the pallet waits). In SR-01 they choose `rack-W0/0`, `/2`, `/4`, `/6`,
  `/8`, `/10` for order 1's pallets when nothing takes them out, and A1 keeps the chronology's times (605, 620.3,
  631.9).

### The final review of plan 3a (fix wave)

- **A default that depends on another value follows it (X-14).** `with_defaults()` stored `skus` (from `sku_count`),
  `sku_count` (when `skus` is absent), `parking_capacity[f]` (from `N_f`), `aspect_ratio` (from `warehouse_layout`) and
  `mono_sku_percentage` (from the concentration mode) with origin `default`, and `replace` never revisited them: after
  an override of the source they were stale (`skus` of 4 for a `sku_count` of 2; a G-35 error for a parking capacity
  the user never gave; `aspect_ratio` 1.5 for a transverse warehouse). Now `replace`, and so `with_overrides` and the
  sizer's output, recomputes every such default whose origin is still `default` from the new configuration, or removes
  it when it no longer applies, and `with_defaults()` treats such a default as absent and computes it again (a file
  edited by hand). A value given by hand or computed is never touched. `replace` fills nothing that was absent.
  Tests: `test_a_dependent_default_follows_a_changed_sku_count`, `..._vehicle_count` (on the sizer's output, after a
  JSON round trip), `..._layout` and `test_with_defaults_recomputes_a_stale_dependent_default_read_from_json`
  (`tests/intralogistics/plant/test_config.py`).
- **`sku_count` equals the number of SKU records when both are given.** Rule X-12, reading §2.2's rows of `skus` and
  `sku_count` (the default list is ids `1` to `sku_count`); the problem is at `demand.sku_count`. Reason: with both
  given and different, one of them is wrong and nothing says which.
- **An empty SKU list is a problem (X-12).** Reason: every order would then be refused as naming an unknown SKU. The
  sizer's own S-04 error for it is gone: validation reports it first (`demand.skus`, value `[]`).
- **`run.seed` must be in `[0, 2**63)` (X-12).** That is the range `Environment(seed=)` accepts (`SEED_LIMIT`,
  `environment.py`); before, `plant_environment` raised the environment's bare `ValueError` for a seed outside it.
- **The sizer's `Q` is the configuration's (S-04).** A `DemandSummary` whose `Q` differs from `base.demand.Q` (or its
  default) is an error at `demand.Q`, and no configuration is returned. Reason: the configuration would be sized for a
  demand it never runs. S-04 is the rule that lists `Q` among the demand inputs.
- **Every problem path of `validate` is readable by `PlantConfig.get`.** A SKU's class is reported at
  `demand.skus.<i>.sku_class` (the field's name, not the JSON name `class`); an absent table of shares, or one missing
  a class, is one problem at the table's path (rule X-04) instead of one per class at a path that names nothing. The
  sizer's paths for its own inputs (`demand.T`, `demand.t_prod`, `pallet_shares.<sku>`) name the `DemandSummary` or
  the shares given to it, not the configuration, and are unchanged.
- **The three-vehicle residual of the two-lane backbones is pinned** (see "Two-lane backbones").

### Task 38

- **The racks' outline constants and boxes.** Interpretation of "`bay_width`, `depth` and `aisle_width` from the
  geometry" and of "their G-23 boxes". `bay_width` is `pallet_front + 2 x (side_clearance + upright_thickness)`
  (1.2 m in SR-01), twice the distance from a vertical at either end of an aisle to the rack's edge (G-22, G-25).
  `depth` is `pallet_depth + rear_clearance` (1.3 m) and `aisle_width` is `aisle_clear_width` (3 m). The outline the
  layout computes from them is the rack's module along its aisle, which is also the explicit placement:
  - across: `aisle axis -/+ module_depth / 2`;
  - along: the warehouse's edges in a longitudinal warehouse (SR-01: x in [5, 10.9], y in [0, 5.6]), and the inner
    edges of the end aisles in a transverse one.

  The G-23 footprint adds the end aisles, which hold no rack, so the box stops at them.
- **Where the intake calls the factory.** The factory is called once, when the intake process starts at activation,
  not by `build_plant`. A factory that raises therefore raises out of the run. Configuration problems belong in the
  factory's `check(config)`, which `build_plant` calls before building. `check` receives the configuration as given.
- **The sequence numbers.** `check_order` also checks D-01's numbering, 1 for the first order and one more for each
  next one, after the issue checks and before the composition. A repeated sequence would give two orders one id.
  The checks also reject non-finite times and a composition that is not a tuple of pairs.
- **A demand trace given as demand** raises `TypeError` until part C accepts one.

### Task 37

- **The geometry of the rows against the vehicle's length: a sentence of the guide, not a validation.** Ruled by the
  stage's controller session; the sentence is written in part C, Task 49. `validate` runs before the geometry and the network exist, so a check of the network
  there would invert the order of the modules, and the reference scenarios' vehicles have length 0. The test
  `test_row_geometry_against_the_vehicle_length` (`tests/intralogistics/plant/test_network.py`) computes both
  distances:
  - (a) From a row's junction through its access node to the first position: `d_2 / 2` (left) or `d_3 / 2` (right)
    plus `margin_x + pallet_longitudinal_side / 2`. That is 3.3 m (2.5 + 0.8) on every row and side of SR-01, SR-02,
    SR-03A and SR-04. A vehicle whose `length + min_gap` exceeds it holds the junction, and the backbone segment behind
    it, through the whole service at the first column.
  - (b) The rest and make-way targets (nodes that are not service nodes) whose last leg comes from a node of capacity
    1 and is shorter than the vehicle.

  For a vehicle of 1.6 m, (b) gives:

  | Scenario | Legs | Length | Which |
  |---|---|---|---|
  | SR-01, SR-02 | 15 | 1.0 m, all | the base pieces into `<f>:0`, `<f>:park -> P<f>`, `P<f> -> <f>:park`, `S<f> -> <f>:charge` |
  | SR-03A | 9 | 1.0 m, all | the base pieces and `<f>:park -> P<f>`; its stations and parking areas have 2 places |
  | SR-04 | 9 | 1.0 m, all | the 9 of SR-03A; its stations and parking areas have 2 places |

  Before W72's fix made every node of an aisle zone a service node, SR-01, SR-02 and SR-04 had 17 legs each, the
  shortest of 0.6 m into the rack accesses (`W<k>:0 -> W<k>:in` and the last vertical's `-> W<k>:out`); those
  accesses are no longer rest or make-way targets (the pin of `test_row_geometry_against_the_vehicle_length`, "W72:
  the review's fixes").

  What the check covers: plan 1's standard search checks the target node against the waiter's route, and only the
  last leg's segment, zone or corridor against pending claims. A vehicle whose body is longer than that leg therefore
  rests with its tail on a node or segment a waiter needs. A chain that ends in that idle vehicle is a stuck wait that
  stands to the horizon (lane stress, world 9940095: vehicles of 1.6 m on legs of 1.0 m).

  What it does not cover: any other way a long vehicle's body overlaps what another vehicle needs, and the
  passing-segment length test of `HoldingsLedger.blockers`, which counts holders only by their extents.

  The reference scenarios (length and gap 0) reach neither (a) nor (b). The guide states both distances. If this is
  wrong, no automatic warning flags a long vehicle until a later task adds one.
- **The pallets drawn by `test_generated_networks_are_sound`.** Ruled by the stage's controller session. The plan draws among
  0.8 x 1.2, 0.7 x 1.0 and 1.0 x 1.2. The last one puts 3 x 1.0 m across a staging area 2.4 m wide, so G-10 refuses it
  and no network exists for it (76 of the 200 seeds drew it). It is replaced by 0.8 x 1.0 (transverse side 0.8,
  longitudinal side 1.0), which fits G-10 and gives the margins 1.3 m and 0. Every other draw is the plan's.
- **The accesses of a transverse internal cross aisle.** Interpretation of G-33 and G-36. `H<h>:in` and `H<h>:out`
  are the ends of the cross aisle's horizontal chain (G-33), so they are nodes on an internal cross aisle: they admit
  `cross_aisle_capacity`, and the arcs from them to the first and last crossings pass. The crossings of an internal
  cross aisle `m = h - 1` with service aisle `k` are `X<m>:<k>`; those of an end aisle are `H<h>:<k>`.
- **"The arcs along y 12 pass" (SR-03A).** Interpretation. This is read as the arcs of the cross aisle,
  `H1:in`–`X0:0`–`X0:1`–`H1:out`. The horizontal connectors at that height (`L2`–`A:3`, `A:3`–`H1:in`,
  `H1:out`–`B:5`) keep G-36's rule and do not pass.

### Task 36

- **AC-44, "changing `pallet_front` changes no staging coordinate".** It cannot hold in absolute x: `area_start`
  contains `X_warehouse`, which depends on the rack's bay width and so on `pallet_front`. It is tested as the companion
  words it: the grid relative to each area does not turn.
- **The geometry helpers moved from `sizing.py` to `geometry.py`.** `WarehouseDimensions` and `docks_height` are
  shared by the sizer and the geometry, so that both read one definition (G-20 to G-23, S-11, S-22).
- **`spans`' block index follows G-21's order.** `spans[i] = (module, block)`, `block` indexing `PlantGeometry.blocks`
  in G-21's order: from the left in a longitudinal warehouse, from the top in a transverse one, so that the spans of
  increasing y in a transverse warehouse run from the last block down to block 0.

### Task 35

- **"No admissible pair by capacity with radius 0" cannot occur.** The two estimates multiply to exactly
  `module_count`, so the ceiling pair always reaches `required_capacity`. The test of an empty search uses the rule
  `N > n_cross_aisles` instead (three cross aisles on a longitudinal warehouse, radius 0).
- **`k_initial = 0` with the warehouse computed fails with S-20** (an automatic warehouse with `k = 0`): the required
  capacity is 0, and the iteration's failure (S-32) names S-20 as the cause.
- **Re-sizing a sized configuration keeps every count and `k` that is not None, whatever its origin** (P3-D5), and its
  S-40 warnings name that origin ("given by hand", "computed by an earlier sizing", "a default"). Reason: the sizer
  fills what is absent and never overwrites a value in the configuration.
- **Default targets keep origin `default` (X-10).** A target equal to the value the base holds or defaults to keeps
  its text and origin; one that differs is written back as given.
- **Errors beyond the four of S-40:** `N_x` and `N_y` half given (S-01: they are given or computed together); a missing
  `search_radius` when the warehouse is computed (X-04); demand or targets out of range. **An extra warning:** a given
  warehouse whose capacity is below `required_capacity`, the reading of "a count given by hand below its nominal
  estimate" for the warehouse.

### Task 34

- **Rule ids where the companion names none.** X-12 for ranges, choices and `pallet_front` equal to a side; G-31 for
  `d_1` to `d_3` above 2 m; D-20 for the support of a profile (distinct known SKUs, positive weights); X-12 for a value
  of the wrong structure (a list that is not a list, a table per fleet that is not a mapping). Reason: each is the rule
  that states the constraint, or X-12, which lists the checks of §2.2 to §2.9.

### Task 33

- **A count given as anything but an `int` is kept as given for validation to report (X-02).** A `bool`, and an
  integral `Decimal`, float or `Fraction`, are not converted to `int`. Reason: X-02 says a boolean is not an integer
  and a decimal is never rounded implicitly into one, and validation corrects nothing (X-11). A kept `Fraction` count
  cannot be written to JSON (`to_json` raises `TypeError`); validation reports it before any write.
