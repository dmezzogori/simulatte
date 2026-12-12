# Warehouse plan 4: built-in demand generator and named reference policies — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written on 2026-12-02 from the approved design, the companion and plans 1 to 3. Amended again at the start of
stage 6 (see "Amendment at the start of stage 6"). No task is implemented
yet. Amended on 2026-12-06 from the rulings W72 to W76 of the coordinator on Davide's delegation (design §4), noted at the
places they touch: the rack-aisle zones (P4-D16, Tasks 56 to 58), `StayInPlace` out of
the plant's named rest policies (W75, Task 56), and what a slot may read of the configuration (W76, Task 55); amended again
the same evening from W77 and W78: the second half of W72, one active mission per rack aisle, is in force for the reference
mission policies with the oldest open request served first (P4-D18, Tasks 56 to 58). Amended on 2026-12-07 after the
review of stage 5 (`specs/research/2026-12-02-warehouse-stage-5-review.md`, "What plans 4 and 5 must know or change")
and the coordinator's rulings W79 to W87, against the code of the fix round that followed it: see "Amendment of
2026-12-07" below; the task texts are corrected where they stood wrong, and the section says where.

**Goal:** The plant's built-in demand generator (orders composed from weighted SKU profiles with a concentration per
profile, profiles optionally constructed from the shares of three SKU classes, the share of mono-SKU orders
calibrated, expected and observed summaries, custom composers) and a named reference policy for every plant slot,
chosen through a registry; ending with the reference scenarios SR-01 to SR-04 run with named policies only (design
§11 row 4).

**Architecture:** Five modules are added to `simulatte.intralogistics.plant`: `draws.py` (the draw of each
distribution form of X-20 and P-04's index rule, through the methods of `random.Random`), `profiles.py` (profiles, the
composer of D-22, the summaries of D-30 and the calibration of D-50), `construction.py` (the automatic construction of
D-40) and `generator.py` (the generator, its factory, custom composers and the demand report); and `reference.py`
holds the reference policies, their registry and `plant_controller`. Everything is additive (W2): plan 3 runs with
user generators, traces and test policies whether or not this plan lands, and no test of plans 1 to 3 changes its
expectation.

**Tech Stack:** Python 3.12 to 3.15 and PyPy 3.12, SimPy 4.1, pytest with 99 % branch coverage, uv, ruff, ty; zensical
for the documentation.

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md) W2, W7, W9, W20, §5.4,
§6.4 (last paragraph), §6.5, §8, §9, §11 row 4; the normative companion
[`specs/2026-12-02-plant-warehouse-model.md`](../specs/2026-12-02-plant-warehouse-model.md) §2.2, §2.10, §5 (D-01 to
D-72), §13 (R-02 to R-05), §15, §16 and §17. Read both whole before any task. Formulas are the companion's; this plan
cites them by id and does not restate them.

**Follows:** [plan 3, part C](2026-12-02-warehouse-3c-trace-kpis-failures.md), whose interfaces (and those of parts
[A](2026-12-02-warehouse-3a-configuration-and-builder.md) and [B](2026-12-02-warehouse-3b-rules-and-slots.md), of
plan 1 parts [A](2026-12-02-warehouse-1a-groundwork.md), [B](2026-12-02-warehouse-1b-fleet-layer.md) and
[C](2026-12-02-warehouse-1c-migration.md), and of [plan 2](2026-12-02-warehouse-2-components.md)) are consumed as
named there. **Followed by:** nothing; plan 5 (Studio) does not depend on this plan.

## Amendment of 2026-12-07

Written by the fix round after the review of stage 5 (its Task 12), against the code at `9504abf2`. The review read
this plan against the code at `c83a3579` and found four points that would block its execution and eight that would
mislead it (`specs/research/2026-12-02-warehouse-stage-5-review.md`, "What plans 4 and 5 must know or change", "Plan
4"); the coordinator ruled on them (W79 to W87, each decided on 2026-12-07 by the coordinator, on Davide's
delegation; design §4), and the round changed the code. The task texts are corrected in place, each correction marked
"amended 2026-12-07"; this section says what changed and where.

- **No request id (W86; the review's blocking point 1).** The plant opens no transport request and has no request
  object, id or counter, so W78's "ties by request id" cannot be built. A held aisle goes to the oldest open request,
  its opening time `view.ready_at(pallet)` for A and `order.assigned_at` for B, ties to retrieval first, then by
  pallet id for A and by order id and position for B, as numbers (`view.ordinal`, `order.sequence`): a stateless key
  read from the view. Where: P4-D18; Task 56 (the policy's rules and the queue and tie tests); Task 57 (the hand
  derivation).
- **The row rule reads the view (W83; blocking point 2).** The view now answers `row_of(position)`,
  `vehicle_row(agv)` and `held_rows(agv)`, mirroring the aisle queries and reading the node a motion goes to, so a
  vehicle that departs out of a row is out of it at `ROW_LEFT`; this plan's `row_held` is withdrawn. A B row is freed
  at its vehicle's `ROW_LEFT`; a C row only when the C mission concludes at the truck, through the `VEHICLE_IDLE`
  that conclusion raises because these policies queue nothing (with a queued follower it raises `VEHICLE_READY`,
  which neither mission set holds); an aisle held by a B mission is freed at its pick-up. No text relies on `ROW_LEFT`
  to free a C row. Where: P4-D16; Task 56 (interfaces, rules, re-asking, row tests); Task 57 (derivation).
- **D-02 as the generator computes it (W79; blocking point 3).** The intake now tests `appointment >= issue + k` and
  `appointment >= issue - deviation`, so an appointment computed as the float sum `issue + L` passes for every `L >=
  k`, as SR-01's lead of 1200 s equal to `k` needs. The generator computes it in that form, and a new test draws
  issues with `L = k` and with a deviation of `-L`. The runs of Tasks 56, 57 and 60 with interarrival exponential(600)
  on SR-01, which would have ended in `DemandError` in about half of the one-hour runs (about a tenth of the issues), are
  valid. Where: Task 54.
- **SR-03A's gate is a measured rate (W85; blocking point 4).** The survey of SR-03A has two parts, the seeds under
  constant demand (201 runs) and a part under the review's random demand (200 runs of `DrawnDemand`, interarrival
  exponential of mean 300 s and a drawn split, where the review met the residual): no failure of a shape other than
  W71's first residual, and each part within 5 % (at most 10 of 201 and 10 of 200); otherwise the task stops with the
  trace. The 450 runs of P4-D18: in the six families of SR-01 and SR-04 no run fails (W78; W85 expects none); in the
  three SR-03A families no run fails with a shape other than W71's first residual, and the failures of that shape are
  at most 5 % of their 150 runs (7); otherwise the task stops with the trace. AC-53's own outcome, no failure for its
  seed, is unchanged and stops the task if it fails. SR-04 as given keeps its stop on any deadlock (none expected).
  Where: P4-D16, P4-D18, "Sequence and gates", Task 57, Task 58.
- **`StandardTrafficPolicy` measured (W85).** With the zones and both rules, on the investigation's nine families, the
  review's larger fleets and two families that charge (Task 57) and on SR-04's horizon (Task 58); the guide then
  names it with those numbers as the policy for larger fleets and for fleets that charge (Task 59). Not a stop
  condition; a result against it is told to the coordinator before the guide is written. The acceptance file gains
  the heading "The standard traffic policy".
- **`StayInPlace` (W75 as corrected; important point 5).** It does not fail by construction: under congestion it
  behaves as a parking policy and under free flow it stops the plant silently. Where: Task 56, Task 59.
- **Helpers (ruling on important point 6).** Every reference helper answers every candidate in its ranked order (the
  random ones put the drawn candidate first), and a random helper spends one draw per question whatever the number of
  candidates, none included. Where: Task 55; Task 56 (the storage helper's second slot taken when the first is in a
  held aisle).
- **What an experiment's child imports (ruling on important point 7).** `FixedComposer`, `SR01_POLICIES` and
  `named_controller` live in `tests/intralogistics/plant/named.py`, which imports neither pytest nor `tests`, and
  `support.py` re-exports them; the experiment's project bundles `plant_named_model.py` and `named.py` as plan 3's
  `plant_project` does. `demand_trace.sha256` is read from each succeeded replication's artifact
  `demand-trace.jsonl`. Where: "Interfaces", Task 54, Task 56.
- **Task 57's refactoring (important point 8).** `run_sr01` gains `controller=` and `demand=`, and plan 3's chronology
  comparison becomes a function both AC-55 tests call, in a commit of its own with no expectation changed; order 1's
  KPIs come from a second run to 2400.5 s, as plan 3 corrected. Where: Global Constraints (additive only), Task 57.
- **Review Focus 2 (important point 9).** The example is now `[("S1", 2), ("S2", 0), ("S1", 4)]`, which holds a
  duplicate once the zero is removed.
- **`class_counts` (important point 10).** It is given `len(skus)`, never `demand.sku_count`. Where: Task 53.
- **The factory's `check` (important point 11).** It validates the saved profiles of automatic mode itself, with
  `validate`'s checks of manual profiles. Where: Task 54.
- **F-34 for fleet C before any SR-03A run is evidence (important point 12, and the controller's additions).** The
  named C policy keeps the row rule. The evidence that the rule is needed uses `test_rows.py`'s pinned cases, three C
  vehicles in the decreasing-row order or two in the nearest-pallet order; two C vehicles in the decreasing-row order
  deadlocked in 0 of 50 runs without the rule and prove nothing. Where: Task 56.
- **The review's minor points.** The `.rng(` audit names `production.py`, `demand.py` and `builder.py` (Global
  Constraints); the generator makes a composer's output a tuple of 2-tuples, as the intake wants (Task 54);
  `named_controller(config, **slots)` is specified (Task 56); `route_length` stays the policies' ranking, and the
  derivation notes that plan 3b's `route_cost` gives the same length under `ShortestDistanceRouter` (Task 57); plan
  1's stock slots break ties by id text (P4-D12); `entered_at` can be None and `FifoPallet` then uses the creation time
  (Task 55); the pinned block counts of `tests/test_docs_run_blocks.py` and the markers of `test_guide.py` (Task 59);
  SR-03A's runs set an interarrival of 300 s (Task 57).
- **This round's other changes, checked against the plan.** W80: the links of racks, staging areas, stands, fleets and
  the plant's rules to the coordinator are private (`Fleet._coordinator`, the holders' `_listener`, the plant rules'
  `_coordinator`; no public `coordinator` on a fleet or on `PlantRules`); no task of this plan used them, and the
  reference policies now keep to what a policy may read, checked by the `ast` test (Global Constraints, Task 55). W81:
  count KPIs of an observed window are 0, so the records' means of counts are over every completed run (Task 57). W82:
  `traffic_wait_open_max`, `time_since_last_mission` and stuck waits are recorded, and a run that reaches its horizon
  with a stuck wait open is listed apart (Tasks 56 to 58). W84: the parking and station swap is a known limit under
  `WaitOnly`, counted as its own shape in the legality worlds and measured under `StandardTrafficPolicy` (Tasks 56, 57).
  W87: `FleetKPIs` counts the truck bed as service time, so mission times come from `PlantKPIs` (Task 58).
  `Missing.error`: the experiment test prints it for a missing replication (Task 56).
- **Commits and push.** No trailer; a push only as the coordinator's assignment says (Global Constraints).
- **Not added.** The view gives no occupancy of nodes other than rows and aisles; no policy of this plan needs one.

## Amendment at the start of stage 6 (2026-12-07)

Written by the implementer session of stage 6 before Task 51, from a read-only audit of this plan (amendment of
2026-12-07 included) against the code at `7cf385da`. Every interface, name and value the plan consumes was found as the
plan says (the 28 view queries, the trigger sets, `VEHICLE_IDLE` against `VEHICLE_READY`, W79's intake, W80's private
links, the test support's helpers, the pinned block counts 4 and 2, and the values of Tasks 55 and 57 and of AC-15,
AC-27, AC-35 and AC-48, checked by probes). What follows corrects what the audit found wrong or open; where a task text
is corrected in place it is marked "amended at stage 6". These are the session's rulings on what the plan left open,
each kept to the plan's intent; the result note of stage 6 lists them.

- **The investigation's `sr04` family reports no KPI as written (Task 57's table).** `sr04_config()` has `run.warm_up`
  604800 s, so a run cut at 432,000 s has an empty window: no fleet or traffic KPI, and no `traffic_wait_open_max` or
  `time_since_last_mission`. The family runs with `run.warm_up` 0 and `run.observation_duration` 432000 (no event
  changes: its rows are drawn before the run). Its rows have a drawn lead time, which `orders_of` refuses
  (`support.py`, a constant lead): they are built as `Order` objects directly.
- **Task 58's smoke test.** SR-04's lead is uniform(172800, 345600) and `k` 7200, so no order is released in two days
  (first release at 187,356 s for seed 20261129): the smoke test runs seed 20261129 to `--horizon 200000` and asserts
  pallets created and missions concluded above 0. `--horizon H` sets `run.warm_up` 0 and `run.observation_duration`
  H. The test carries a `pytest.mark.timeout` sized to its measured time.
- **The experiment of Task 56.** A configuration's label is `<parameters label>/<layout label>`
  (`experiments/expansion.py`), so the comparison is `paired("FifoPallet/base", 0.95)` with configuration labels
  `FifoPallet` and `NearestPallet`; `plant_named_model.py` calls `plant.attach_kpis()` as `plant_model.py` does; the
  test carries a `pytest.mark.timeout` as plan 3's experiment test does.
- **Draw counts "in debug mode".** Debug mode counts draws per environment, not per stream, and counts
  `plant.line_choice` too. Read instead: the `getstate()` of each of the four `demand.*` streams is equal at the end of
  runs under two controllers (R-02), and the state of `policy.storage` and `policy.retrieval` is unchanged while no
  vehicle is free; a counting `random.Random` subclass given through `attach` may count a policy's own draws.
- **The survey's constant part (Task 57).** It follows AC-53's set-up, which it shares its first seed with:
  `builtin_demand(composer=FixedComposer())` with a constant interarrival of 300 s (eleven orders, 300 to 3300 s), on
  seeds 20261129 and 9960200 to 9960399 (201 runs). The investigation's `sr03a-seed` family stays a separate 50-run
  family of P4-D18's 450 runs, with its rows through `fixed_demand` as the investigation ran it.
- **Test time.** `pyproject.toml` sets a 60 s timeout per test. `test_reference_policies_never_decide_illegally` is
  parametrized by seed (one test per world), and every long test carries a `pytest.mark.timeout` sized to its measured
  time.
- **The chronology comparison (Task 57's refactoring).** The shared function takes the fixture's path, the `Recorded`
  of the run to 3600 s and a switch for P4-D15's comparison of rack positions by (rack, vertical, level); the values
  each AC-55 test pins besides the chronology (plan 3's 171 events, mission ids, dock stay, C time and its second run
  to `KPI_HORIZON`) stay in that test.
- **`CalibrationRecord` without a search.** `interval` and `ends` are pairs that the JSON reader requires. Where no
  search runs (advanced mode, D-53's degenerate cases, and an end accepted within tolerance), `interval` is the
  configured `(scale_alpha_min, scale_alpha_max)` and `ends` the expected mono share at its two ends where they are
  computed, else `(expected_mono, expected_mono)`; `iterations` is empty; advanced mode records `sigma` None.
- **`test_three_rows_of_a_column_at_once` under the aisle rule.** A B mission holds its aisle until its pick-up, so the
  three B missions cannot be confirmed at one instant in SR-03A's two aisles: the test scripts pallets in both aisles,
  asserts three missions to rows 3, 2 and 1 with the third confirmed at an `AISLE_LEFT` (or at the release the run
  shows, named), at most one vehicle per row at every event and no wait for a lane zone; it asserts the three vehicles
  inside the area at one instant only if the scripted timing gives it, and the report says which.
- **Automatic profiles where the plan names no parameters.** The fourth determinism run of Task 57 and Task 60's
  observation across interpreters use the plant of `examples/plant_reference.py` (12 SKUs, code shares 0.2, 0.3, 0.5,
  pallet shares 0.5, 0.3, 0.2, `profile_count` 4, degrees 1 to 2, simplified 45 %, `Q` 6), as AC-31. The legality
  worlds use simplified mode with a target of 100 % when `Q` is 1 or every active profile has one SKU (D-53), else 45 %
  when it lies inside D-52's theoretical interval of the constructed profiles, else that interval's midpoint, computed
  before the run.
- **`PlantInvariants` on the SR-04 families.** They cost about eighteen times the run on SR-04's plant; the
  investigation ran SR-04 without them. The SR-04 families of Task 57 (`sr04` and the review's `sr04*`) and Task 58's
  measurements run without `PlantInvariants`, as the investigation did, and say so; the smoke tests and every other
  family keep them.
- **The swap's minimal case.** It runs as `test_swap.py` builds it, `swap(StandardTrafficPolicy(), delay)` for the
  three delays (its rest and charging slots are already the registry's; it has no orders); `test_swap.py` is not
  changed.
- **Files.** Tasks 52 to 55 extend the `ast` check in `tests/intralogistics/plant/test_draws.py`. Task 56 creates
  `tests/intralogistics/plant/test_plant_benchmarks.py` with its benchmark's smoke test, and Tasks 57 and 58 add theirs
  there. Each benchmark script is added to `CLAUDE.md`'s `benchmarks/` line and to `benchmarks/README.md` by the task
  that creates it (56, 57, 58); Task 59 checks the line.
- **Pinned lines of the examples (Task 59).** `examples/plant_reference.py` draws its demand, and CI runs five
  interpreters: `test_examples.py` pins only lines that do not depend on the draws (W53).
- **Review Focus 3.** With SR-01's `k` and an issue at 600 s, `appointment - k` is not `nextafter(issue)`: the test
  builds its order so that `appointment - k == math.nextafter(issue, math.inf)` in floats (for example `k` 100 with the
  issue and the appointment in one binade), and asserts that equality before the run.
- **The factory's `check` (Task 54).** `_Validator.manual_profiles` is a method of a private class built with
  `(config, complete)`; `check` calls it on the saved profiles of automatic mode (the same package), and if its
  messages name the manual mode the report says so; no expectation of plan 3 changes for it.
- **"The nearest-pallet order" (Task 56).** It means `test_rows.py`'s missions C test policy `NearestPallet`, not the
  registry's retrieval policy of that name.
- **W88 (ruled by the coordinator on 2026-12-07, after Task 55).** The hand derivation of SR-01's first order found
  that P4-D18 as worded changes no decision of that order: `A-1`, idle in the aisle after its A mission, keeps taking A
  requests while the older B request is passed over (B1 waits from 631.9 to 760.3 s). Ruled: within one round of
  decisions, a request passed over because of the aisle rule reserves the aisles that blocked it against every younger
  request of either kind (no slot and no pallet there for them); nothing is kept between rounds. For Task 56: the
  reservation is a step of `ByAppointmentNearestVehicle`'s walk of the queue, isolated in one method of the class so
  that a subclass can turn it off; that subclass, the order of service as first worded, lives in
  `tests/intralogistics/plant/named.py` (`AsFirstWorded`), is never in the registry and serves only the W88
  measurements below; tests show the reservation (an A request younger than a passed-over B request for the same aisle
  is not served in that round; an A request for another aisle is; a request offered no candidate, for lack of stock or
  of a free vehicle, reserves nothing). For Task 57: the AC-55 re-run compares with the hand chronology under W88
  (`tests/intralogistics/plant/fixtures/sr01_order1_named_chronology.json`, committed before Task 56; the derivation as
  first worded is kept in the acceptance file, superseded). For Tasks 57 and 58, because storage clears the production
  lines: record for SR-01 (the `sr01-fixed` family, 50 runs) and SR-04 (Task 58's three seeds to `t_1`) under W88 and
  under `AsFirstWorded` the time the lines spend waiting for a pick-up (from the events: each finished pallet's time on
  its stand until its A pick-up, summed per line, with its share of the window) and the orders completed; if W88 lowers
  SR-04's orders completed or blocks production noticeably, the final message of the stage says so with the numbers,
  and the rule is not changed by the stage. The guide states W88's cost with both figures (A6 at 936.8 s against 756.9 s
  in SR-01).
- **Tests after each task.** The execution file asks for the test files a task names and touches before its commit
  and the whole suite at the gates and at the end of the stage; this plan's "after every task the full suite" stands
  as the stricter rule, run with at most four workers (`pytest -n 4`).

## Global Constraints

- All constraints of plans 1, 2 and 3 hold (plan 1 part A's list and its additions, plan 2's list, plan 3 part A's
  list and parts B and C's additions). Worktree `/Users/davide/Developer/simulatte/.worktrees/warehouse`, branch
  `feature/warehouse`. One conventional commit per task with that task's files only, signed by the host key, with no
  attribution, co-author or session trailer (amended 2026-12-07). Linear history. No merge, tag or version change; a
  push only as the coordinator's assignment of the stage says (`plans/2026-12-02-warehouse-0-execution.md`, which
  holds where this plan differs: commits with `SKIP=pytest`, and its rules on processes and memory). Where plan 1
  part A's list differs (its session trailer, its "no push"), this bullet holds.
- Processes (added 2026-12-07, from the execution plan): every survey, benchmark and measurement of this plan runs one
  process per run with a wall-clock limit per run (and a step or event cap where the script has one), at most four
  worker processes in total and never two batches at once; a run cut by its limit is counted apart, as cut, and never
  as reaching its horizon.
- Tasks are numbered 51 to 60, after plan 3's 33 to 50 (plan 5 starts at 61). After every task the full suite passes
  with branch coverage of at least 99 % (`uv run --all-extras pytest`), and `ruff check`, `ruff format --check` and
  `ty check src` are clean.
- Task 51 creates `specs/research/2026-12-02-warehouse-4-acceptance.md` (headings: Result, Changed expectations, Demand
  across interpreters, Reference policies, Scenario runs, SR-03A under WaitOnly, The standard traffic policy, SR-04
  measurements, Gates, Decisions; "The standard traffic policy" added 2026-12-07, W85). Every test of plans 1 to 3 whose
  expectation changes, and every test deleted, is listed under "Changed expectations" (test id, old, new, cause as a
  task number and a design or companion item). None is expected.
- Additive only (W2): the generator and the policies live in new modules, and every member of an earlier plan they
  need is already there (the list below); no plan 3 test is rewritten to use them. If this plan stopped after any
  task, plans 1 to 3 and 5 would ship unchanged. Amended 2026-12-07: two test-support refactorings that change no
  expectation are allowed, each in the task that needs it: `FixedComposer` and the named set-up of SR-01 in a module
  of their own that imports neither pytest nor `tests` (Task 54), and `run_sr01` and the chronology comparison of
  plan 3's AC-55 test made reusable (Task 57), the latter in a commit of its own before that task's commit, the one
  exception to one commit per task.
- Draws (P4-D1): the modules of this plan draw only with the methods of the `random.Random` streams they are given
  (D-22, D-44, D-45, P4-D2, and P-04's index rule for policies) and re-implement none of them; they call no
  module-level function of `random`, never `env.rng` (streams reach them through `DemandContext.stream` and
  `attach`), and only `construction.py` constructs a `random.Random` (D-44's stream). No float is summed with the
  built-in `sum`: every sum of floats is `math.fsum` (plan 1's Global Constraints, W53). An `ast` test (Task 51)
  checks these modules, and plan 3's check that `.rng(` is called in `production.py`, `demand.py` and `builder.py`
  only (`test_production.py::test_the_streams_are_drawn_in_three_modules_only`, its `RNG_MODULES`) keeps holding
  unchanged: no module of this plan calls it (amended 2026-12-07).
- What a reference policy reads (W80, added 2026-12-07): the policies of `reference.py` read only the plant view's
  listed queries and the documented fields of the objects they return (the guide's "What a policy may read"), and
  draw only from the stream `attach` gave them. They read no attribute whose name starts with `_` except on `self`,
  and no attribute `env` or `coordinator`; the `ast` check of Task 51, extended to `reference.py` in Task 55, checks
  these.
- No scenario is special (plan 3, AC-52): no source file of `plant/` contains `SR-0`, a scenario name or a scenario's
  values; the policy names of SR-01 live in the tests and the examples.
- Fresh random seeds of this plan's tests start at 9960000 (plan 3 uses 9950000 onward): 9960000 to 9960039 the
  legality worlds of the suite, 9960200 to 9960399 the SR-03A survey, 9960400 to 9960599 the SR-03A survey under
  random demand (added 2026-12-07, W85), 9960600 to 9960799 the generator tests, 9961000 onward the legality
  benchmark. The measurements of `StandardTrafficPolicy` on the review's larger fleets reuse the review's seeds 7100
  to 7149, so that they compare with its `WaitOnly` runs (W85).
- Every rule a task implements is cited by its companion id in the docstring that implements it; every acceptance case
  becomes a test named `test_acNN_<what it checks>`. Simulated times are compared with `pytest.approx(abs=1e-9)`;
  probabilities and shares of the summaries with X-06's absolute and relative tolerance of 1e-12; the mono-SKU
  calibration with `mono_tolerance` (D-52, default 1e-8); counts, ids and orders exactly.
- Generated demand is reproducible for a seed on one interpreter version and platform only (W53, companion D-04). A
  test compares draws with draws only within the interpreter that runs it (the same seed twice, or a method against a
  stream of the same seed); no fixture or test pins a value that depends on the generator's draws across
  interpreters. A digest or a trace that is pinned comes from a run whose demand is fixed (`FixedComposer` with
  constant times) or replayed from a trace; the simulation given a trace keeps equal digests on every supported
  interpreter (design §9).
- Plain prose in code comments, docstrings and documents; nothing about papers, venues, deadlines or people.

## Decisions this plan takes

Copied into the acceptance file by Task 60. P4-D5 deserves the maintainer's ruling; Davide confirmed P4-D8 to P4-D10
(W54, W55), ruled on P4-D1 (W53) and decided P4-D16 (W59) on 2026-12-02. The design records the ones that are
architecture as decisions taken during planning (the W id in brackets); P4-D5, P4-D8 and P4-D9 change what earlier
plans build and were folded into them.

- **P4-D1 (draws with the standard library; companion D-04; W53, ruled by Davide on 2026-12-02).** The generator
  and the construction draw with the methods of `random.Random` that the companion names (`random`, `gammavariate`,
  `binomialvariate`, `randint`, `sample`), and the forms of X-20 with those of P4-D2, from their named streams.
  Simulatte does not re-implement them; a first version of this decision did, and Davide ruled against it. Python
  guarantees only `random()` across versions: `binomialvariate` changed in CPython 3.15 (a zero uniform is rejected),
  `randint` (3.14) and `sample` (3.13) were rewritten, and PyPy 3.12 can differ. The demand generated for a seed is
  therefore reproducible on one interpreter version and platform and is not guaranteed equal between interpreter
  versions or platforms' maths libraries. To give two runs identical demand across interpreters or machines, a demand
  trace recorded on one is replayed on the other; a replayed trace calls no generator. A second trap found while
  writing this plan stays ruled: D-22 gave different compositions on PyPy 3.12.15 than on CPython 3.12.8 to 3.15.2
  for one seed, because CPython 3.12 made the built-in `sum` of floats compensated and PyPy did not. Every sum of
  floats is `math.fsum` (W53's first half). Policy draws use P-04's rule, `index = floor(random() × n)`.
- **P4-D2 (draws of the distribution forms, X-20).** `constant` draws nothing; `exponential(mean)` is
  `rng.expovariate(1 / mean)`; `uniform(min, max)` is `rng.uniform(min, max)`; `triangular(min, mode, max)` is
  `rng.triangular(min, max, mode)` (the standard library's order of arguments); `gamma(shape, scale)` is
  `rng.gammavariate(shape, scale)`. Parameters are converted from `Decimal` with `float()` once, when the sampler is
  made.
- **P4-D3 (the composition's configuration).** Plan 3's `Profiles` (Task 33) holds `ProfileSpec` (a manual or saved
  profile, with its `alpha`), `ConstructionRecord` (D-49) and `CalibrationRecord` (D-54) as data; this plan computes
  them. In automatic
  mode the generator uses only saved profiles (D-49); in simplified mode it requires a calibration whose fingerprint
  matches the current profiles (D-48: an edit requires a new calibration). `prepare_demand(config)` constructs,
  calibrates and reports, and returns the configuration with the computed values marked `computed` (X-10). Nothing is
  constructed or calibrated implicitly at build time.
- **P4-D4 (custom composers, D-60).** A composer is an object passed to `builtin_demand(composer=...)`; its `identity`
  and `version` must equal the configuration's `CustomComposer` record, which supplies its `parameters`. There is no
  global registry of composers. A composer may declare `pallet_shares` as decimal text, which `demand_shares` hands to
  the sizer (S-04).
- **P4-D5 (where the built-in generator's orders are checked; built by plan 3, Task 38).** A generator may declare
  `quantity: int`; the intake then passes it to `check_order(..., Q=quantity)`, so that `q = Q` (D-02) is checked at
  the issue with the other checks, and an order at or after the horizon is dropped unchecked (D-70). The generator
  removes zero quantities (D-60) and passes every other output into the `Order` unchanged, so that a duplicate, an
  unknown SKU, a wrong total or a non-integer quantity is reported by the intake at the issue, naming the generator
  `custom:<identity>@<version>` (AC-29). Only an output that is neither a sequence of pairs nor a mapping is raised
  by the generator itself, when it draws the order, one interarrival before the issue.
- **P4-D6 (calibration details, D-52, D-53).** The two ends of the search interval are evaluated first; an end within
  `mono_tolerance` of the target is accepted (the lower end first). Bisection is on `log sigma`: the midpoint is
  `exp((log lo + log hi) / 2)`; `P(mono)` above the target moves the lower bound up. With `Q = 1` or every active
  profile of one SKU, only a `mono_sku_percentage` equal to 100 (as decimal) is admitted.
- **P4-D7 (classes given in `skus`, D-43).** In automatic mode a SKU record that names a class other than D-43's is a
  configuration error naming both; nothing is reassigned.
- **P4-D8 (when a charged vehicle becomes free; amends F-24; W55; built by plan 3, Task 41).** A vehicle that has
  charged is idle at its station but not free until it has left the station (F-15); its departure raises
  `PLACE_FREED` (plan 1, Task 9), which was not among F-24's triggers of the mission slots. Plan 3's trigger sets of
  the mission slots hold `PLACE_FREED`, and the C set `MISSION_REVOKED` (E-08); the reference slots listen to them.
  Without this, in SR-02 the first pallet of order 1, ready at 605 s, would wait for the next trigger the slot listens
  to (the area assignment of order 2 at 1200 s) although A-1 leaves station A at 814.1 s.
- **P4-D9 (stock charging slots never answer an illegal charge; W54; built by plan 1, Task 11).** `ThresholdThenFull`
  and `EnergyAware` answer only for a vehicle that the view lists as idle or ready and whose level is below `until ×
  capacity`. Before, a full battery under `ThresholdThenFull(threshold=1.0)` and a vehicle whose next mission needs
  more than `until` gave `Charge` decisions that `Fleet.charge` refuses (`level_reached`), and a vehicle queued at a
  full station could be asked to charge again (`vehicle_charging`).
- **P4-D10 (the reference charging policy keeps plan 1's station choice; amends §15; W54).** Companion §15 says
  `ThresholdThenFull` charges at the nearest station with a free place, else at the nearest; plan 1 Task 11 chose the
  nearest station whose energy the level covers, else the nearest, and a full station queues (E-07). This plan keeps
  plan 1's class and amends §15's row to it. The alternative, changing plan 1's choice, would change the stock slot of
  every generic model.
- **P4-D11 (distances).** "Route distance" is a length, whatever the router. `PlantView.distance(origin, destination,
  loaded=)` (plan 3, Task 41) is the shortest length over the plant's network, composed with in-row paths as plan 2
  composes a leg, ignoring vehicles and cached (the network never changes, W16); it serves storage and retrieval.
  `route_length(agv, origin, destination, loaded=)` (plan 3, Task 41) is the length of the route the fleet's router
  gives that vehicle from where it starts; it serves the choice of vehicles. Ties are equality within 1e-9 (X-06's
  geometric tolerance), in metres for distances and in seconds for nominal times.
- **P4-D12 (tie-break indices).** The companion's "smaller index" is, for a vehicle, its position in `fleet.vehicles`;
  for a pallet, its creation ordinal (`PlantView.ordinal`); for a slot or a position, its order in the view's queries;
  for an area, (dock, area). Never the text of an id (`AB-10` comes after `AB-9`). Amended 2026-12-07: this binds the
  policies of this plan. Plan 1's stock slots that the registry names (`NearestParking`, `ThresholdThenFull`,
  `EnergyAware`) break their ties by the text of the vehicle's id (`src/simulatte/intralogistics/policies.py`), so from
  ten vehicles in a fleet `AB-10` precedes `AB-2` there; they are generic and this plan does not change them (W2). No
  fleet of this plan's tests and measurements has ten vehicles; the guide's "Reference policies" says it.
- **P4-D13 (names; W57).** A registry name is the class name, one name per class, no alias; the routing reference is
  `ShortestDistanceRouter` (the companion's `ShortestDistance`, amended). `plant_controller` takes a name or an object
  per slot and fills no slot it is not given (W7).
- **P4-D14 (one plant per drawing policy).** A policy that draws keeps the stream `attach` gave it; a second `attach`
  raises `RuntimeError`, so that one instance cannot serve two plants and mix their draws.
- **P4-D15 (AC-55 with named policies).** `RandomNearestSlot` draws the side of a vertical, which the derivation of
  Task 39 fixed to the smaller index; the companion states that the side changes no time (Appendix A). The re-run
  compares rack positions by (rack, vertical, level) and everything else exactly. Amended 2026-12-06 (W77, W78): the
  re-run compares with the chronology of SR-01's first order with the aisle rule on that this plan derives by hand
  for the named reference policy (Task 57), not with Task 39's fixture, which has no aisle rule; the side of a vertical
  is handled the same way in that derivation.
- **P4-D16 (the row rule of the reference mission policies; AC-53 and the residual of P3-D1; companion F-34; W59,
  decided by Davide on 2026-12-02).** `ByAppointmentNearestVehicle` and `ByAssignmentNearestVehicle` never assign a
  mission whose staging-side position (a B destination, a C origin) lies in a row held for the chosen vehicle:
  `view.row_of(position) in view.held_rows(agv)` (W83, amended 2026-12-07). The view holds a row for a vehicle while
  another vehicle is in it (`view.vehicle_row`, by the node its motion goes to, so a vehicle that departs out of the row
  is out of it at the instant of `ROW_LEFT`) or another vehicle's mission, confirmed and not concluded, in progress or
  queued, has its staging-side position there. The two kinds release a row at different instants: a B mission holds its
  row until it concludes at the end of its drop-off, and its vehicle then holds it until it departs (`ROW_LEFT`); a C
  mission holds its row through its loaded travel until it concludes at the truck, after its vehicle's `ROW_LEFT`. A C
  conclusion raises `VEHICLE_IDLE` only when the vehicle has no queued mission (with a queued follower it raises
  `VEHICLE_READY`, which neither mission set holds, `plant/control.py`); the reference policies queue none, so the
  release of a C row is asked about through that `VEHICLE_IDLE`, never through `ROW_LEFT`, and no text of this plan
  relies on `ROW_LEFT` to free a C row. An aisle is released at other instants again: a B mission frees its aisle at its
  pick-up, and its vehicle frees it at its departure (`AISLE_LEFT`). At most one active mission is in a row at a time,
  so no vehicle of these policies waits at a row's junction and the residual cycle of P3-D1 is unreachable from them;
  three vehicles still work in one area at once. With every usable row held the policy answers None and is asked again
  on `MISSION_REVOKED`, `VEHICLE_IDLE` (a mission concluded) and `ROW_LEFT` (a vehicle leaving a row), which both
  mission trigger sets hold; `ROW_LEFT` and the hook it is raised from were folded into plan 3, Task 42 and plan 1,
  Task 9. It is a rule of these policies, not of the plant: a user policy may queue vehicles for a row, and a deadlock
  that follows is a result about that policy (plan 3, Task 37 keeps the test). Without it, with one staging area per
  dock, two C vehicles can deadlock at the dock node (W83, G-34; pinned in `tests/intralogistics/plant/test_rows.py`).
  Amended 2026-12-07 (W85): Task 57's survey of SR-03A under `WaitOnly` is evidence with a stated gate, not a zero: over
  both parts of the survey no failure of a shape other than W71's first residual (four vehicles head-on across two
  two-place nodes, each pair asking for the other node, on a backbone or between a backbone node and a cross-aisle
  access, W73, W85), and each part within 5 % (at most 10 of 201 and 10 of 200); a failure of another shape, or a higher
  rate, stops the task with the trace for the coordinator. Neither the network nor `WaitOnly` is changed, and no other
  traffic policy stands in for AC-53. Amended 2026-12-06 (W72, W75). Each rack aisle of the plant is one zone of
  capacity 1 with hold-back, with no corridor over it, and the end aisles of a transverse warehouse are two-lane
  (companion G-38, G-36), built in plan 3b's closing work, so a vehicle of these policies does not wait on a node of a
  rack aisle and the three mechanisms of the aisle deadlocks of SR-03A, SR-01 and SR-04 are in the network and not in
  the policies. W72's second half, that these policies keep at most one active mission per rack aisle (a mission whose
  pick-up or drop-off is a slot of that aisle), was suspended and is now in force (W77, P4-D18). A deadlock of SR-04
  under `WaitOnly` with the named policies is a defect of F-34's row rule or of W72's zones, not a limit to record, and
  W72's fallback applies: the gate is not weakened, no further rule is stacked, and work stops with the trace. For
  SR-03A-D this sentence is replaced by W85's gate above (amended 2026-12-07): a failure of W71's first residual counts
  toward the 5 % of its part of the survey (or of the three SR-03A families of P4-D18's 450 runs); any other shape stops
  the work as written here.
- **P4-D17 (no index in reference policies).** Policies scan the view's queries linearly; SR-04 measures the cost
  (§16.4). An index, if one is wanted later, must pass the comparison against the linear version that §16.4 requires.
- **P4-D18 (one active mission per rack aisle and the order of service; W77, W78, decided by the coordinator on
  Davide's delegation on 2026-12-06).** `ByAppointmentNearestVehicle` never assigns a mission whose rack slot (an A
  destination, a B origin) lies in an aisle held for the chosen vehicle: another vehicle is in the aisle (by the node
  its motion goes to, `view.vehicle_aisle`) or another vehicle's confirmed mission has its rack service still to do
  there (an A mission until concluded, a B mission until its pallet is picked up); `view.held_aisles(agv)` and
  `view.aisle_of(position)` give it, as plan 3b built them. The policy is asked again at `AISLE_LEFT` (plan 3b, in
  `MISSIONS_AB_TRIGGERS`). A held aisle is given to the oldest open request whatever its fleet (W78, with W86's tie,
  amended 2026-12-07): A storage and B retrieval requests form one queue by the request's opening time. An A request
  is a pallet of `view.ready_pallets()` whose position carries no exit reservation; it opens when its pallet is ready
  on its line, `view.ready_at(pallet)`. A B request is an assigned order of `view.orders()` (`order.assignment` not
  None) and a SKU of its composition with `order.residual(sku) > 0`, one per such pair; it opens when the order is
  assigned its area, `order.assigned_at` (A-10, A-11), and stays open until its residual is 0. Ties of the opening
  time (equal floats) go to retrieval first, since it feeds a truck with an appointment, then by pallet id for A and
  by order id and position for B (W86). The plant has no request object, id or counter (`plant/control.py`: no
  dispatch slot, no transport request), so W78's "ties by request id" is replaced by this stateless key, read from the
  view at each question: `(opening time, 0, order.sequence, i)` for the B request of the `i`-th pair of an order's
  composition, and `(opening time, 1, view.ordinal(pallet))` for an A request. "By pallet id" and "by order id" are
  the numbers in the ids (`view.ordinal`, `order.sequence`), never their text (P4-D12). The policy keeps no memory: a
  request passed over keeps its place because its key does not change. The within-kind order by appointment does not
  survive as a key. It agrees with the appointment order wherever production and area assignment follow the
  appointments (the lines produce batches, and `AssignAtRelease` assigns areas, by appointment), and where they differ
  the opening time decides; the first request of that queue that can be served is served. Reason:
  serving A first, as plan 3b's test policies do, starves retrieval in a single-aisle plant (B1 of SR-01 waits from
  631.9 to 760.3, about 128 s), which no real warehouse control accepts and which would make the benchmark's baseline
  artificially weak on the staging side. It is a rule of these policies, not of the plant: a user's policy that
  queues vehicles for one aisle meets W71's limit under `WaitOnly`. Measurement and stop condition (amended
  2026-12-07, W85, read as W78's annotation in the design says): Task 57 runs the rule with this order of service on
  the 450 runs of the aisle investigation's nine families (`specs/research/2026-12-02-warehouse-aisle-deadlock.md`)
  under `WaitOnly`; the rule is kept when in the six families of SR-01 and SR-04 no run fails (W78; W85 expects
  none), and in the three SR-03A families no run fails with a shape other than W71's first residual and the failures
  of that shape are at most 5 % of their 150 runs (7); otherwise the task stops with the trace of the first such
  failure for the coordinator (no further rule is stacked). The 450 runs are the investigation's seeds, and the record
  says so.

## Interfaces of plans 1 to 3 that this plan consumes

This plan changes no interface of plans 1 to 3. It fills their extension points: the profile records of plan 3's
`Profiles` (Task 33: `ProfileSpec`, `CalibrationRecord`, `ConstructionRecord`); a generator's optional `quantity` and
a factory's optional `check` (plan 3, Task 38); the `attach` of a drawing slot and the trigger sets of the plant's
slots (plan 3, Task 41); and it uses `PlantView.distance`, `route_length`, `start_node` and `ordinal` (plan 3, Task
41) and plan 1's stock slots with their guards (plan 1, Task 11). Test support gains `FixedComposer`, `SR01_POLICIES`
and `named_controller(config, **slots)` (Tasks 54 and 56) in `tests/intralogistics/plant/named.py`, a module that
imports neither pytest nor `tests` so that an experiment's project can bundle it (amended 2026-12-07). The row trigger
`ROW_LEFT` and the hook that raises it, which P4-D16 needs, were folded into plan 3 (Task 42) and plan 1 (Task 9).

Amended 2026-12-07, from the code of the fix round after the review of stage 5. The policies also use, as built:
`PlantView.ready_pallets`, `ready_at(pallet)` (the instant a pallet was ready, its creation), `entered_at(pallet)`
(None for a pallet that never entered a rack slot by a drop-off), `aisle_of(position)`, `vehicle_aisle(agv)`,
`held_aisles(agv)` (W77), `row_of(position)`, `vehicle_row(agv)` and `held_rows(agv)` (W83, mirroring the aisle
queries), `free_vehicles(fleet)`, `drop_position(order)`, `pick_pallets(order)` (by decreasing row),
`truck_position(order)`, `dedication(agv)`, `dedicated_to(truck)`, `storage(pallet)` and `retrieval(order, sku)` (the
helpers through the view, which validates their answers); `ShippingOrder.assigned_at`, `assignment`, `sequence`,
`composition` (pairs of a `SKU` and a quantity), `residual(sku)` and `truck`. The demand intake checks D-02 as
`appointment >= issue + k` and `appointment >= issue - deviation` (W79) and wants a composition that is a tuple of
2-tuples (`plant/demand.py`, `check_order`). Count KPIs of an observed window are 0, never absent (W81), and
`PlantKPIs` reports `traffic_wait_open_max` and `time_since_last_mission` (W82). The links of racks, staging areas,
stands, fleets and the plant's rules to the coordinator are private (W80); no policy of this plan reads them. The
view gives no occupancy of nodes other than rows and aisles (the companion's "Amendments from plan 3", F-22, left it
open for this plan): no policy of this plan needs one, and none is added.

## Acceptance cases

The owner of every case of companion §17 is in plan 3, Task 50's table. This plan owns AC-15 (Task 52), AC-27 (Task
53), AC-28, AC-29, AC-31, AC-35, AC-39 and AC-42 (Task 54), AC-53 (Task 57) and AC-54 (Task 58): every case whose
stated outcome needs the built-in generator or a named reference policy. It re-runs AC-14 (Task 56), AC-48 and AC-55
(Task 57) with its generator and named policies as regressions, not as owners.

## Review Focus

1. Sums of floats: a list of floats on which the built-in `sum` gives different results on CPython and PyPy cannot
   reach a draw or a recorded value, because no module of this plan calls `sum` on floats; and no test pins a draw
   across interpreters (W53). Test in Task 51.
2. A custom composer returning `[("S1", 2), ("S2", 0), ("S1", 4)]` (a zero between two entries of one SKU), and one
   returning a quantity `False`: the zero is removed without reordering, `(("S1", 2), ("S1", 4))` reaches the intake,
   and the duplicate S1 is reported there; `False` is not a zero and is reported as not an integer (X-02). Test in
   Task 54. (Amended 2026-12-07: the first version of this example, `[("S2", 2), ("S1", 0), ("S1", 4)]`, holds no
   duplicate once the zero is removed, so the intake accepted it and the test could not show what this item says.)
3. `AssignAtRelease` with a release one unit in the last place after the issue: it answers `Wait(until=release)`,
   which is later than now and is accepted, not `wait_not_later`, and assigns at the release. Test in Task 55.
4. SR-02: the first pallet of order 1 gets its A mission at the instant A-1 leaves station A (814.1 s), through
   `PLACE_FREED`, not at the next unrelated trigger. Test in Task 57.

## Sequence and gates

Tasks run in order. Tasks 52 and 56 are the difficult ones and should go to the most capable implementer; Tasks 51 and
59 are routine. Gates: after Task 54
the generator issues SR-01's five orders through `build_plant`; after Task 56 `benchmarks/plant_policy_safety.py
--worlds 1000 --first 9961000` exits 0; after Task 57 the gate of design §11 row 4 (SR-01 to SR-03 run with named
policies only), the survey recorded within W85's gate (P4-D16) and `StandardTrafficPolicy` measured on the families
of W85; after Task 58 SR-04 measured under both traffic policies; after Task 60 the release gates.

---

### Task 51 — Distribution draws and the draw rules (X-20, R-02, P4-D1, P4-D2)

**Create:** `src/simulatte/intralogistics/plant/draws.py`, `tests/intralogistics/plant/test_draws.py`,
`specs/research/2026-12-02-warehouse-4-acceptance.md`.
**Modify:** `plant/__init__.py`.

**Interfaces (produces):**

```python
# plant/draws.py
def index(rng: random.Random, n: int) -> int: ...  # floor(rng.random() * n), one draw also when n == 1; n >= 1
def sampler(dist: Dist, rng: random.Random) -> Callable[[], float]: ...  # P4-D2, for every form of X-20
```

Rules fixed here. `sampler` maps each form of X-20 to the method of `random.Random` that P4-D2 names, with the
parameters converted once; nothing here re-implements a method of `random.Random` (P4-D1). Draw counts: `index` one
`random()`; `sampler` of `constant` none, of `exponential`, `uniform` and `triangular` one `random()` per value, of
`gamma` what `rng.gammavariate` draws. The `ast` check of the Global Constraints starts here and each later task
extends it to the module it creates.

- [ ] Tests: Review Focus 1: `test_no_builtin_sum_of_floats` (`ast`: no call of `sum` in `draws.py`, and the same
  check extended to each module of this plan as it is created; no module-level `random.<function>` call; no
  `env.rng`; `random.Random(` only in `construction.py`), with beside it the list `[1.0, 1e100, 1.0, -1e100]`, whose
  `math.fsum` is 2.0, written out as the reason; `test_sampler_forms` (a `random.Random` subclass returning scripted
  uniforms: `uniform(2, 4)` at u = 0.25 gives 2.5; `exponential(3600)` at u = 0.5 gives `-log(0.5) × 3600` within
  1e-12 relative; `triangular(0, 1, 4)` at u = 0.1 gives `4 × sqrt(0.025)` and at u = 0.9 gives
  `4 − 4 × sqrt(0.075)`, the inverse of its distribution function, within 1e-12; `constant(5)` draws nothing;
  `gamma(2, 3)` equals `rng.gammavariate(2.0, 3.0)` from the same seed); `test_same_seed_same_draws` (two streams
  of one seed give equal values for every form, in one process); `test_draw_counts` (the counts above, through a
  counting subclass); `ValueError` for `index` with `n < 1`. No test compares a draw with a value recorded on
  another interpreter (W53).
- [ ] Implement; create the acceptance file with its headings.
- [ ] Focused run `uv run --all-extras pytest tests/intralogistics/plant/test_draws.py -q --no-cov -p
  no:cacheprovider`, full suite.
- [ ] Commit `feat(plant): draws of the distribution forms through the standard library`.

**Acceptance:** every form of X-20 draws through the method P4-D2 names, and the `ast` check is in place for Tasks 52
to 54.

### Task 52 — Profiles, composer, summaries and mono-SKU calibration (D-20 to D-23, D-30 to D-33, D-50 to D-54)

**Create:** `src/simulatte/intralogistics/plant/profiles.py`, `tests/intralogistics/plant/test_profiles.py`,
`tests/intralogistics/plant/test_calibration.py`.
**Modify:** `plant/__init__.py`.

**Interfaces (produces):**

```python
# consumed: ProfileSpec, CalibrationRecord and Profiles.profiles and .calibration (plan 3, Task 33); this task
# computes the calibration record, whose fingerprint is "sha256:" over Q and each profile's skus, weights and
# probability

# plant/profiles.py
@dataclass(frozen=True)
class Profile:  # D-20 in floats
    index: int  # z, from 1
    id: str
    skus: tuple[str, ...]
    p: tuple[float, ...]
    w: float
    alpha: float

    @classmethod
    def from_spec(cls, spec: ProfileSpec, index: int) -> Profile: ...  # p_zi = weight / fsum(weights)


class ProfileComposer:  # D-21, D-22
    def __init__(self, profiles: Sequence[Profile], Q: int) -> None: ...
    def compose(self, rng: random.Random) -> tuple[int, tuple[tuple[str, int], ...]]: ...  # (z, composition)


@dataclass(frozen=True)
class SkuSummary:
    sku: str
    sku_class: str | None
    share: float
    presence: float
    mean_when_present: float | None  # None: undefined (D-32)
    count: int | None  # observed: orders containing the SKU; None for expected values


@dataclass(frozen=True)
class Summary:  # D-31, expected or observed
    skus: tuple[SkuSummary, ...]  # in master order
    mono_share: float
    class_shares: Mapping[str, float]  # "A", "B", "C" for the classes present
    orders: int | None  # observed: the number of orders summarised
    notices: tuple[Problem, ...]  # D-32


def expected_summary(
    profiles: Sequence[Profile], Q: int, skus: Sequence[SkuRecord], classes: Mapping[str, str] | None = None
) -> Summary: ...  # D-30, D-32
def observed_summary(
    orders: Iterable[Order], skus: Sequence[SkuRecord], classes: Mapping[str, str] | None = None
) -> Summary: ...  # D-31, D-32
def exact_shares(specs: Sequence[ProfileSpec]) -> dict[str, Fraction]: ...  # D-33, from decimal text
def mono_probability(profiles: Sequence[Profile], Q: int) -> float: ...  # D-30
def bases(
    profiles: Sequence[Profile], shares: Mapping[str, float], *, base_alpha_min: float, base_alpha_max: float
) -> tuple[float, ...]: ...  # D-51
def calibrate(specs: Sequence[ProfileSpec], Q: int, settings: Profiles) -> CalibrationRecord:
    ...
    # D-50 to D-54; ConfigError with one Problem (rule D-52, D-53 or D-54) when the target is not reachable or the
    # search does not converge; advanced mode records the expected share and no search
```

Rules fixed here. The composer, per order, in this order (D-22): `u = rng.random()`; the prefix sums `c_z =
math.fsum(w_1 … w_z)` are computed once; z is the first index with `u < c_z`, else the last profile with `w_z > 0`.
A profile of one SKU returns `Q` pallets of it with no further draw. Otherwise, for each SKU i of `S_z` in order,
`a_i = alpha_z * p_zi`, `G_i = rng.gammavariate(a_i + 1.0, 1.0)`, then `U_i = 1.0 - rng.random()`, and
`g_i = log(G_i) + log(U_i) / a_i`; with `M = max(g)`, `theta_i = exp(g_i - M) / math.fsum(exp(g_j - M) for j)`.
Then `n = Q`, `m = 1.0`, and for each SKU except the last while `n > 0`: `p = min(1.0, max(0.0, theta_i / m))` when
`m > 0.0`, else `0.0`; `x_i = rng.binomialvariate(n, p)`; `n -= x_i`; `m -= theta_i`; the last SKU gets `n`.
Zero quantities are removed without reordering. The ratio `(x)_[Q] / (alpha)_[Q]` of D-30 is the product over
`j = 0 … Q − 1` of `(x + j) / (alpha + j)` in increasing `j`; `p_zs = 0` gives presence 0 and `p_zs = 1` presence 1
and mono 1 exactly, without the product. Calibration follows D-51, D-52 and P4-D6; `sigma` and
`alpha_z = sigma × b_z` are stored as the decimal text of their float `repr` (S-02); D-53 keeps `alpha_z = b_z`.
`exact_shares` normalises each profile's weights and the probabilities as `Fraction`s of their decimal text and sums
`w_z × p_zs` exactly; a class's share is the sum of its SKUs' (D-30).

- [ ] Tests (`test_profiles.py`), the closed-form checks: `test_uniform_profile_in_closed_form` (one profile of two
  SKUs with weights (1, 1) and `alpha` 2, so that theta is uniform: with `Q` 6, presence 6/7 for each SKU, mono 2/7,
  mean when present 7/2, each within 1e-12 absolute and relative, X-06); `test_one_pallet_and_singletons_are_mono`
  (`Q` 1, and a mixture of singleton profiles: `mono_probability == 1.0` exactly, D-53);
  `test_zero_and_one_weights_exactly` (presence 0.0 and 1.0 by `==`); `test_mono_decreases_between_its_limits` (D-52:
  for sigma = 10^k, k = −6 … 6, `P(mono)` strictly decreases and lies strictly between `Σ_z w_z Σ_i p_zi^Q` and 1);
  `test_d33_shares_are_exact` (profiles `P1` with probability 0.6, SKUs (S1, S2), weights (2, 1) and `P2` with 0.4,
  (S2, S3, S4), (1, 1, 2): shares S1 2/5, S2 3/10, S3 1/10, S4 1/5 as `Fraction`s, and `DemandSummary.from_config`
  with them and production times S1 5 s, the others 7 s gives `t_prod == Fraction(31, 5)`);
  `test_the_composer_matches_its_summaries` (declared before the run: 20,000 orders from seed 9960600 for `Q` 6 and
  33, three profiles with probabilities 0.5, 0.3, 0.2, supports (1, 2, 3, 4), (2, 5), (6, 7, 8), weights (0.4, 0.3,
  0.2, 0.1), (1, 1), (0.6, 0.3, 0.1) and `alpha` 0.05, 3, 40; each SKU's observed pallet share and presence and the
  observed mono share within five standard errors of `expected_summary`, the standard error estimated from the
  sample; the seed is fixed, so the test is deterministic on the interpreter that runs it, and its tolerances hold
  on any); compositions keep support order and hold no zero; a
  profile of one SKU draws once per order; `ProfileComposer` with `u` above the total takes the last active profile.
- [ ] Tests (`test_calibration.py`): `test_a_two_sku_profile_calibrates_to_alpha_one` (one profile (1, 1), `Q` 2,
  target 75 %: `|P(mono) − 0.75| <= 1e-8`, `alpha` within 1e-6 of 1 (`sigma` 10/3 with `b` 0.3), 25 bisection steps
  recorded, `fingerprint` set); AC-15: `test_ac15_unreachable_and_degenerate_targets` ((a) `Q` 1, simplified, target
  45: `ConfigError` with rule D-53 naming the target and the interval [1, 1]; (b) `Q` 1, target 100: accepted, no
  iteration, every `alpha_z == b_z`; (c) one profile (1, 1), `Q` 6, target 3: `ConfigError` with rule D-52 naming the
  target 0.03, the theoretical interval (0.03125, 1), the search interval [1e-6, 1e6] and its end values 0.99999965750
  and 0.03125156251 to ten digits; the configuration unchanged in each case); `max_iterations_alpha` 3 on the
  two-SKU case fails with rule D-54 and the three steps; an end within tolerance is accepted without bisection;
  advanced mode records `expected_mono` and no `sigma`; the bases of D-51 for three profiles ranked by popularity,
  ties by index, and `b = base_alpha_min` for one profile.
- [ ] Implement; extend Task 51's `ast` check to `profiles.py`.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): demand profiles, their composer and summaries, and the mono-SKU calibration`.

### Task 53 — Automatic construction of profiles (D-40 to D-49, P4-D7)

**Create:** `src/simulatte/intralogistics/plant/construction.py`, `tests/intralogistics/plant/test_construction.py`.
**Modify:** `plant/__init__.py`.

**Interfaces (produces):**

```python
# consumed: ConstructionRecord and Profiles.construction (plan 3, Task 33); this task computes the record

# plant/construction.py
def class_counts(sku_count: int, code_shares: Mapping[str, Exact]) -> dict[str, int]: ...  # D-40
# amended 2026-12-07: construct_profiles passes len(config.with_defaults().demand.skus), never demand.sku_count,
# which has no default when skus is given and is then None unless given too (plan 3's _default_sku_count)
def target_shares(
    skus: Sequence[str], counts: Mapping[str, int], pallet_shares: Mapping[str, Exact], class_share_ratio: Exact
) -> dict[str, Fraction]: ...  # D-42, D-43


@dataclass(frozen=True)
class Construction:
    profiles: tuple[ProfileSpec, ...]  # "P1" … "PZ", supports in master order, alpha None
    record: ConstructionRecord
    ranking: tuple[tuple[str, str, Fraction], ...]  # (SKU, class, target share) by decreasing share (D-47)
    notices: tuple[Problem, ...]  # D-47 overlaps and D-32 inactive SKUs; never errors


def construct_profiles(config: PlantConfig) -> Construction:
    ...
    # D-40 to D-46; ConfigError with every problem it can list before any draw (D-41, D-43, D-44's precondition),
    # or with the one failure of a draw (D-44 attempts, D-45 numerical zero)
```

Rules fixed here. Class counts and targets in exact fractions (D-40, D-42); classes and ranks by master order (D-43,
P4-D7). The stream is `random.Random(derive_seed(profile_seed, "demand.profiles"))`, kept across attempts (D-44). Per
attempt, for each active SKU in master order: its degree is `rng.randint(min, max)`, with no draw when `min == max`;
its profiles are `rng.sample(range(1, profile_count + 1), degree)`. An attempt that leaves a profile empty is
discarded; after `max_profile_attempts` discarded attempts the construction fails, naming the attempts. Then (D-45),
for each active SKU in master order, its float target `p_i` is split over its profiles in increasing index by the
draws `rng.gammavariate(share_split_concentration, 1.0)` normalised with `math.fsum` (no draw for one profile);
`J_zi = p_i × a_zi`, `w_z = math.fsum` over the profile's SKUs in master order, `p_zi = J_zi / w_z`; a draw, a
`J_zi` or a `w_z` that is zero or not finite fails the construction naming the SKU and the profile. Weights and
probabilities are saved as the decimal text of the floats (`repr`, S-02). Notices are D-47's and D-32's.

- [ ] Tests: AC-27: `test_ac27_class_counts_and_their_failures` (7 SKUs with code shares 0.2, 0.3, 0.5 give A 1, B 2,
  C 4, with pallet shares 0.5, 0.3, 0.2 and ratio 2 the targets A 1/2; B 1/5, 1/10; C 1/15, 1/18, 2/45, 1/30 and no
  notice; 3 SKUs with code shares 0.1, 0.3, 0.6 and pallet shares 0.2, 0.3, 0.5: `ConfigError` with rule D-41 naming
  class A, its code share 0.1 and pallet share 0.2 and the counts A 0, B 1, C 2, nothing moved; 7 SKUs with pallet
  shares 0.2, 0.5, 0.3: exactly one notice, A–B (A's minimum 1/5 is not greater than B's maximum 1/3), and the
  construction succeeds). Further: D-40's ties in the order A, B, C; D-42 with ratio 1 gives equal shares; a class of
  pallet share 0 keeps its SKUs inactive, in no support, with a D-32 notice; P4-D7's conflict; D-44's precondition
  (no active SKU; `active × max < profile_count`) listed before any draw; a run of attempts exhausted with
  `max_profile_attempts` 1 naming one attempt (the test searches seeds from 9960610 upward, at most 100, for one that
  exhausts the attempt, so that no seed is tied to one interpreter's draws); D-45's numerical zero with
  `share_split_concentration` 0.001 (a seed found likewise, from 9960650); `min == max` draws no `randint`
  (a counting `random.Random` subclass); every support in master order without duplicates; Σ_z `w_z × p_zi` equals
  `p_i` within 1e-12; the ranking and the notices of D-47.
- [ ] Implement; extend the `ast` check to `construction.py`.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): automatic construction of demand profiles from three SKU classes`.

### Task 54 — The built-in generator, custom composers and the demand report (D-01 to D-13, D-31, D-48, D-60)

Rules implemented: D-01 to D-04, D-10 to D-13, D-31 to D-33, D-48, D-49, D-60, D-70; decisions P4-D3 to P4-D5.

**Create:** `src/simulatte/intralogistics/plant/generator.py`, `tests/intralogistics/plant/test_generator.py`,
`tests/intralogistics/plant/test_demand_report.py`, `tests/intralogistics/plant/named.py` (`FixedComposer`, the
composer of the `CustomComposer` records that plan 3's `sr01_config()` and `sr04_config()` carry: identity `"fixed"`,
version `"1"`; it returns its record's `parameters["composition"]`, a list of `[SKU, quantity]` lists, and draws
nothing).
**Modify:** `plant/__init__.py`, `tests/intralogistics/plant/support.py` (imports `FixedComposer` from `named.py` and
re-exports it).

Amended 2026-12-07 (ruling on the review's point 7): `named.py` imports only `simulatte` and the standard library,
never pytest or `tests`, because Task 56's experiment copies it beside its model into a project whose child process
imports the project's snapshot and the runtime only, as plan 3's `plant_model.py` copies `policies.py`
(`tests/intralogistics/plant/test_failures.py`, `plant_project`). `support.py` imports pytest and cannot be bundled.

**Interfaces (produces):**

```python
# plant/generator.py
class Composer(Protocol):  # D-60
    identity: str
    version: str

    def compose(
        self,
        *,
        skus: tuple[str, ...],
        Q: int,
        sequence: int,
        issue: float,
        parameters: Mapping[str, Any],
        rng: random.Random,
    ) -> Sequence[tuple[str, int]] | Mapping[str, int]: ...

    # optional: pallet_shares: Mapping[str, str]   decimal text by SKU, for the sizer (S-04)


@dataclass(frozen=True)
class ShareDeviation:  # D-48
    key: str  # a SKU id or "class:A"
    target: Fraction
    current: Fraction
    deviation: Fraction
    lost: bool  # target > 0 and current == 0: a warning


@dataclass(frozen=True)
class DemandReport:  # D-31, D-47, D-48, D-54
    expected: Summary
    ranking: tuple[tuple[str, str | None, float], ...]  # (SKU, class, expected share), decreasing
    notices: tuple[Problem, ...]
    warnings: tuple[Problem, ...]
    deviations: tuple[ShareDeviation, ...]  # empty without a construction record
    construction: ConstructionRecord | None
    calibration: CalibrationRecord | None

    def versus(self, observed: Summary) -> tuple[dict[str, Any], ...]:
        ...
        # one row per SKU, per class and for the mono share: expected and observed side by side

    def to_dict(self) -> dict[str, Any]: ...


@dataclass(frozen=True)
class PreparedDemand:
    config: PlantConfig
    report: DemandReport


def prepare_demand(config: PlantConfig, *, composer: Composer | None = None) -> PreparedDemand: ...
def demand_shares(config: PlantConfig, *, composer: Composer | None = None) -> dict[str, Fraction] | None: ...


class BuiltinGenerator:  # a DemandGenerator (plan 3 Task 38)
    name: str  # "profiles" or "custom:<identity>@<version>"
    quantity: int  # Q: plan 3's optional member, read by its intake (P4-D5)

    def next_order(self) -> Order: ...  # never None: the intake stops at the horizon


class BuiltinDemand:  # a DemandFactory
    def __init__(self, *, composer: Composer | None = None) -> None: ...
    def check(self, config: PlantConfig) -> None:
        ...  # plan 3's optional member; ConfigError listing
        # every problem

    def __call__(self, context: DemandContext) -> BuiltinGenerator: ...


def builtin_demand(*, composer: Composer | None = None) -> BuiltinDemand: ...
```

Rules fixed here. Three components on three streams of `DemandContext.stream` (D-04, R-02): `interarrival` (`issue_n =
issue_(n−1) + Δ_n`, `issue_0 = 0`, D-10), `composition` (the `ProfileComposer` or the composer), and `lead_time` and
`deviation` (D-11); per order the four are drawn in that order, each from its own stream, so that replacing the composer
changes no other draw. `appointment = issue + L` is the float sum of the issue and the drawn lead time, computed so and
in no other form, and `deadline = appointment + loading_time_allowance` (D-11). The intake checks D-02 in that form
(W79, amended 2026-12-07: `appointment >= issue + k` and `appointment >= issue - deviation`, `plant/demand.py`,
`check_order`), which accepts `fl(issue + L)` for every `L >= k` and every deviation `>= -L`; before W79 the check
refused such orders in about half of the one-hour runs when `L = k`, as SR-01 has. The order's `profile` is z, or None
with a composer. A composer's output: a mapping is read in its order, a sequence as pairs; the generator makes the
composition a tuple, and each entry that is a list or a tuple a tuple, since the intake wants a tuple of 2-tuples
(`check_order`; `FixedComposer` returns lists); entries of two items whose quantity is the integer 0 (`type(q) is int`)
are removed without reordering; everything else goes into the `Order` unchanged (P4-D5), so the intake reports it; any
other output raises `DemandError(name, sequence, repr(output), "a sequence of (SKU, quantity) pairs or a mapping")`.
`check` (called by `build_plant` before anything is built): a composition is present (P3-D6); `Profiles`: every profile
has an `alpha`, automatic mode has a construction record (D-49), simplified mode a calibration whose fingerprint matches
(D-48), and no composer is given; `CustomComposer`: a composer is given and its identity and version equal the record's.
Amended 2026-12-07 (the review's point 11): `validate` reads the saved profiles only in manual mode
(`plant/validation.py`, `_Validator.profiles`: a mode not chosen is not read, X-13), so in automatic mode `check`
validates the saved profiles itself, with the checks of `_Validator.manual_profiles` called on them (supports of known,
distinct SKUs, positive weights, probabilities that sum to 1, an `alpha` above 0 in advanced mode), not a copy of those
checks; a `ConfigError` lists every problem. A new generator per call (D-03). `prepare_demand`: for `Profiles`,
constructs when automatic and unsaved (Task 53), calibrates (Task 52), computes the expected summary, ranking, notices,
and deviations from the construction's targets with a warning for each `lost` share (D-48); nothing is rebalanced; the
returned configuration records profiles, construction and calibration with origin `computed`. For a composer it returns
the configuration unchanged and a report whose expected summary is empty with a notice (D-32: only observed absence is
reported). `demand_shares` is `exact_shares` of the saved profiles (D-33), or the composer's declared shares normalised
exactly, or None. Plan 3's intake passes `getattr(generator, "quantity", None)` as `Q` (plan 3, Task 38).

- [ ] Tests (`test_generator.py`): AC-42: `test_ac42_sr01_demand_from_the_builtin_generator` (SR-01 with
  `builtin_demand(composer=FixedComposer())` and `idle_controller()`: `order.issued` at 600, 1200, 1800, 2400, 3000
  and none at 3600; appointments 1800 to 4200 and deadlines 2400 to 4800 by 600; releases equal to the issues; the
  trace holds 5 orders and 30 pallets, 20 S1 and 10 S2; the orders with their deadline in [0, 3600) are 1 and 2; then
  `size` on `DemandSummary.from_config(config, pallet_shares=demand_shares(config, composer=FixedComposer()))` gives
  Task 35's SR-01 values, `k_reference` 484 and `k` 1200). AC-35: `test_ac35_arrivals_start_after_the_first_gap`
  (SR-01 with interarrival constant 5, warm-up 12, `k` 600: issues at 5, 10, 15, 20, … (none at 0; 15, not 17, after
  the warm-up), order 1's `order.released` and first `batch.assigned` at 605). AC-29:
  `test_ac29_custom_composer_outputs` (interarrival exponential(600) and lead uniform(1200, 1800) so that time draws
  exist; a composer returning duplicates, one an unknown SKU, one a total of 5: each run ends with `DemandError`
  naming `custom:<identity>@1`, order 1, the output and the constraint, with no `run.failed`; one returning [(S2, 2),
  (S1, 4)]: its orders keep S2 before S1 and S2's batch is assigned first; issue, appointment and deviation of every
  order equal those of the same seed with `FixedComposer`). Review Focus 2. AC-39:
  `test_ac39_construction_is_reproducible` (12 SKUs `"1"` to `"12"`, code shares 0.25, 0.25, 0.5, pallet shares
  0.5, 0.3, 0.2, `profile_count` 5, `min = max = 2`, seed 9960701: two constructions give equal records, supports
  and attempts; in every support `"10"` follows `"9"`; no duplicate; 200 orders keep support order with zeros
  removed; three replications on seeds 9960702 to 9960704 use the saved profiles, with `construct_profiles` patched
  to raise during them). AC-31:
  `test_ac31_constructed_shares_replications_and_an_edit` (12 SKUs, code shares 0.2, 0.3, 0.5, pallet shares 0.5,
  0.3, 0.2, `profile_count` 4, degrees 1 to 2, seed 9960710, simplified 45 %, `Q` 6: class shares of the prepared
  profiles equal 0.5, 0.3, 0.2 within 1e-12; three replications use identical profiles; one weight edited by
  `config.replace`: `check` refuses the stale calibration (rule D-48), `prepare_demand` recalibrates, the report
  shows each SKU's and class's deviation, the other weights and every probability are unchanged). `check`'s refusals
  each listed; `quantity` checked by the intake (a composer whose total is 5 under `Q` 6 with plan 3's `check_order`);
  a generator per replication; the draw counts of the four `demand.*` streams in debug mode equal for two different
  controllers (R-02). `test_same_seed_same_orders` (two runs of one configuration and seed in one process issue equal
  orders); `test_components_draw_from_distinct_streams` (a recording `DemandContext` shows that interarrival times
  draw only from `demand.interarrival`, compositions only from `demand.composition`, lead times and deviations only
  from `demand.lead_time` and `demand.deviation`). Added 2026-12-07 (W79):
  `test_w79_a_lead_equal_to_k_never_breaks_d02` (SR-01, lead constant 1200 s equal to `k`, interarrival
  exponential(600), `builtin_demand(composer=FixedComposer())` and `idle_controller()`, seeds 9960720 to 9960769 to
  3600 s: no `DemandError`, and every issued order has `appointment == issue + 1200.0` as the float sum; the same with
  the deviation constant -1200, so that `actual_arrival` is `fl(issue + 1200) - 1200`, D-12's bound: no
  `DemandError`). No test pins the generated orders across interpreters (W53).
- [ ] Tests (`test_demand_report.py`): AC-28: `test_ac28_zero_and_absent_skus` (manual profiles in advanced mode,
  every `alpha` 1: a singleton {S1} with probability 0.5, {S2, S3} with 0.5 and weights (1, 1e-9), a profile {S0}
  with probability 0; S4 in no profile;
  classes given: S0 and S4 have share and presence 0, mean when present None and a D-32 notice; S3 keeps its positive
  expected values; a five-order trace from a pinned seed in which S3 never appears gives S3 an observed count 0 and an
  observed mean None; every class unchanged); `versus` rows for SKUs, classes and the mono share; `to_dict` is
  JSON-serialisable; a report for a composer carries only observed values.
- [ ] Implement; extend the `ast` check to `generator.py`.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): the built-in demand generator, custom composers and the demand report`.

**Acceptance (gate):** SR-01 built with `builtin_demand` issues its five orders.

### Task 55 — Reference policies for area assignment, storage and retrieval (§15, A-10, A-11, F-22, F-24)

Decisions applied: P4-D11, P4-D12, P4-D14.

Amended 2026-12-06 (W76): a slot, `AssignAtRelease` included, may read the demand's laws from the configuration (`view.config`),
the deviation law of truck arrivals among them, and never a realisation before its event: no drawn deviation before the
truck's arrival, no future order, no trace, no random stream of the demand (companion D-72, F-22). No policy of this plan
needs the deviation law; the rule says what a policy of a user may do.

**Create:** `src/simulatte/intralogistics/plant/reference.py`,
`tests/intralogistics/plant/test_reference_helpers.py`.
**Modify:** `plant/__init__.py`.

**Interfaces (produces):**

```python
# consumed: PlantView.distance, route_length, start_node and ordinal (plan 3, Task 41)

# plant/reference.py
class AssignAtRelease:                     # area assignment; listens AREA_ASSIGNMENT_TRIGGERS
    def decide(self, view: PlantView) -> AssignArea | Wait | None: ...
class RandomFreeSlot:                      # storage; draws from policy.storage
    def attach(self, rng: random.Random) -> None: ...
    def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]: ...
class RandomNearestSlot: ...               # storage; same members
class RandomPallet:                        # retrieval; draws from policy.retrieval
    def attach(self, rng: random.Random) -> None: ...
    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]: ...
class FifoPallet: ...; class NearestPallet: ...; class FarthestPallet: ...   # retrieval; draw nothing
```

Rules fixed here, each with its stream and what asks it again. Distances and ties follow P4-D11. A drawing policy
asked before `attach`, or attached twice, raises `RuntimeError` (P4-D14).

- `AssignAtRelease`, no draw: eligible orders (`view.eligible()`) by (appointment, sequence); the first whose
  `release <= now` gets the first of `view.free_areas()`; with no releasable order and a free area,
  `Wait(until=min release)`; otherwise None. Legal: an eligible order and a free area (A-01, A-11); the wait is later
  than now. Asked again on an order issued, an area freed, its timer.

Amended 2026-12-07 (ruling on the review's point 6): every helper answers every candidate, in its ranked order, so
that a missions slot that passes over the first (a slot in an aisle held for its vehicle, W77) takes the next one;
a helper that answered one element made the slot pass over a request while other aisles had free slots. A random
helper spends exactly one draw per question, whatever the number of candidates: one `rng.random()`, which with `n >=
1` candidates picks `floor(u × n)` (`index`, P-04) and with none is made and unused, so that the draws of a run
depend on the questions asked and not on the state the candidates come from. The ranked orders:

- `RandomFreeSlot`, stream `policy.storage`: one draw picks a slot of `free_slots()` (the view's order); the answer is
  that slot, then every other free slot in the view's order. Legal: the view's free, unreserved slots (K-06),
  validated again by `view.storage`.
- `RandomNearestSlot`, stream `policy.storage`: the nominal time of a slot is `distance(stand position, slot,
  loaded=True) / v_loaded_A + level_height / v_lift_loaded_A` (§15), a slot without a route left out; one draw picks a
  slot among those within 1e-9 s of the least, in the view's order; the answer is that slot, then the other slots of
  that group in the view's order, then every other slot by (nominal time, view's order). Legal as above.
- `RandomPallet`, stream `policy.retrieval`: one draw picks a pallet of `stock(sku)` (the view's order); the answer is
  that pallet, then every other pallet of `stock(sku)` in the view's order. Legal: the view's available pallets (C-03,
  F-08), validated again by `view.retrieval`.
- `FifoPallet`, no draw: `stock(sku)` by (`entered_at`, `ordinal`), a pallet whose `entered_at` is None (one that never
  entered a rack slot by a drop-off, such as a pallet created in a rack) by its creation time instead, as plan 3b's
  `OldestPallet` does.
- `NearestPallet` and `FarthestPallet`, no draw: the destination is `view.drop_position(order)` (A-31); `stock(sku)` by
  increasing or decreasing `distance(pallet position, destination, loaded=True)`, ties within 1e-9 m by `ordinal`, a
  pallet without a route left out; () when the destination is None.

The helpers are asked only by a missions slot, and the reference missions slot asks a helper only once it has a free
vehicle for the request (Task 56), so that no draw is spent without a free vehicle.

- [ ] Tests: on SR-01 with plan 3's `test_controller(config, area_assignment=AssignAtRelease())`: `AssignAtRelease`
  assigns order 1 at 600 to `area-0.0` and order 2 at 1200 to `area-0.1`, answers None for order 3 at 1800 with both
  areas held and assigns it at the `AREA_FREED` of `area-0.0`; with `k` 600 it answers `Wait(until=1200)` at 600 and
  assigns at 1200;
  Review Focus 3 (`test_a_release_one_ulp_after_the_issue_is_waited_for`, release `math.nextafter(issue, inf)`).
  `RandomNearestSlot` on SR-01's rack, asked for the first pallet: the answer holds the 24 slots; its first is one of
  the two level-0 slots of `W0:0`, chosen by the first draw of `env.rng("policy.storage")` computed in the test, its
  second the other one, then the two of `W0:1` (0.9 s farther, while level 1 of `W0:0` is 3.4 s), in the view's order;
  a question with one candidate, and one with none, each cost one draw; `RandomFreeSlot`'s first slot uniform over 24
  slots from its stream, the 23 others after it in the view's order. `FifoPallet` by entry time, two pallets entered
  at one instant by ordinal, a pallet created in a rack by its creation time; `NearestPallet` and `FarthestPallet` on
  SR-03A's two racks (distances computed in the test from the network's lengths), every pallet of the SKU in the
  answer, a None destination gives (); `RandomPallet` from `policy.retrieval`, every pallet in the answer; a drawing
  policy not attached or attached twice raises. `PlantInvariants` in every run.
- [ ] Implement; extend the `ast` check to `reference.py`, with W80's checks of the Global Constraints (no
  attribute starting with `_` but on `self`, no `env`, no `coordinator`).
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): reference policies for area assignment, storage and retrieval`.

### Task 56 — Reference mission policies, the registry, `plant_controller` and their legality (§15, F-08 to E-09)

Rules and decisions applied: §15, F-08 to F-11, F-13 to F-16, F-24, F-34, E-04 to E-09, W7, W59, P4-D8 to P4-D10,
P4-D13, P4-D16, P4-D18 (W77, W78; amended 2026-12-07 by W83, W85 and W86).

**Create:** `tests/intralogistics/plant/test_reference_missions.py`, `tests/intralogistics/plant/test_registry.py`,
`tests/intralogistics/plant/test_policy_legality.py`, `tests/intralogistics/plant/plant_named_model.py`,
`benchmarks/plant_policy_safety.py`.
**Modify:** `plant/reference.py`, `plant/__init__.py`, `tests/intralogistics/plant/named.py` (`SR01_POLICIES`,
`named_controller`; amended 2026-12-07: not `support.py`, which imports pytest), `tests/intralogistics/plant/support.py`
(re-exports them), `CLAUDE.md` (the `benchmarks/` line).

`SR01_POLICIES` is the mapping of slot names to the registry names of SR-01 (§16.1): `AssignAtRelease`,
`RandomNearestSlot`, `FifoPallet`, `ByAppointmentNearestVehicle`, `ByAssignmentNearestVehicle`, `NearestParking`,
`WaitOnly`, `ShortestDistanceRouter`, and no charging slot. `named_controller(config, **slots)` returns
`plant_controller(**(SR01_POLICIES | charging | slots))`, where `charging` is `{"charging": "ThresholdThenFull"}` when
`config.with_defaults().energy.battery` is `"active"` and empty otherwise, as plan 3b's `test_controller` fills its
charging slot; a slot given in `slots` replaces SR-01's (amended 2026-12-07: the signature was not specified).

**Interfaces (produces):**

```python
# plant/reference.py
class ByAppointmentNearestVehicle:  # missions A and B; listens MISSIONS_AB_TRIGGERS (with PLACE_FREED,
    #   MISSION_REVOKED, VEHICLE_IDLE, ROW_LEFT and AISLE_LEFT); W77's aisle rule with W78's order (P4-D18)
    def decide(self, view: PlantView) -> Assign | None: ...


class ByAssignmentNearestVehicle:  # missions C; listens MISSIONS_C_TRIGGERS (with PLACE_FREED,
    #   MISSION_REVOKED, VEHICLE_IDLE and ROW_LEFT)
    def decide(self, view: PlantView) -> Assign | None: ...


# amended 2026-12-07 (W83): no row_held of this module. The row rule reads the view's row queries, which the fix round
# after the review of stage 5 built mirroring the aisle queries: view.row_of(position) in view.held_rows(agv)
# (PlantView.row_of, vehicle_row, held_rows; tests/intralogistics/plant/test_rows.py). A row_held computed from
# agv.current_node would still see the row held at the instant of ROW_LEFT, since current_node is the node a vehicle
# left during a segment; vehicle_row reads the node its motion goes to.


REFERENCE_POLICIES: Mapping[str, Mapping[str, type]]  # slot name -> policy name -> class; read-only


def policy(slot: str, name: str, /, **params: Any) -> object:
    ...
    # KeyError listing the slot's names; a name of another slot is named with its slot


def plant_controller(
    *,
    area_assignment: str | object | None = None,
    storage: str | object | None = None,
    retrieval: str | object | None = None,
    missions_ab: str | object | None = None,
    missions_c: str | object | None = None,
    rest: str | object | None = None,
    charging: str | object | None = None,
    traffic: str | object | None = None,
    routing: str | object | None = None,
    uses_helpers: bool = True,
) -> PlantController:
    ...
    # a name is looked up for its slot and instantiated without parameters; an object is used as given (a user
    # policy, or a reference policy built with policy(...) and parameters); a reference class given for another slot
    # raises TypeError naming its slot; a reference missions slot with uses_helpers=False raises ValueError;
    # a slot not given stays empty and build_plant's preflight lists it (W7)
```

The registry, by slot (names are class names, P4-D13): `area_assignment`: `AssignAtRelease`; `storage`:
`RandomFreeSlot`, `RandomNearestSlot`; `retrieval`: `RandomPallet`, `FifoPallet`, `NearestPallet`, `FarthestPallet`;
`missions_ab`: `ByAppointmentNearestVehicle`; `missions_c`: `ByAssignmentNearestVehicle`; `rest`: `NearestParking`
(amended 2026-12-06, W75: `StayInPlace` is not among the plant's named rest policies, below); `charging`: `ThresholdThenFull`, `EnergyAware`; `traffic`: `WaitOnly`,
`StandardTrafficPolicy`;
`routing`: `ShortestDistanceRouter`, `FastestRouter`, `CongestionAwareRouter`.

Rules fixed here. A free vehicle is one of `view.free_vehicles(fleet)` (§15); its distance to a pallet is
`route_length(agv, view.start_node(agv, pick_up=pallet position), pallet position, loaded=False)` (the node where a
vehicle on a rest move would start the mission, W69); the nearest is the least (distance, vehicle
index), ties within 1e-9 m (P4-D11, P4-D12); a vehicle at infinite distance is not a candidate.

- `ByAppointmentNearestVehicle` (rewritten 2026-12-07 with W83 and W86; it replaces the text of 2026-12-02 and its
  amendment of 2026-12-06): the A and B requests of P4-D18, in one queue by P4-D18's key (opening time; at a tie B
  before A; then `view.ordinal(pallet)` for A, `(order.sequence, position in the composition)` for B), built afresh at
  each question. For each request in that order, the first that can be served is served:
  - an A request: the fleet is `view.fleet_of("A")`; with no free vehicle, the next request; otherwise the nearest free
    vehicle to the pallet, then the first slot of `view.storage(pallet)` whose aisle is not in
    `view.held_aisles(agv)` (`view.aisle_of(slot)`, W77); with none, the request is passed over;
  - a B request: the fleet is `view.fleet_of("B")`, the destination `view.drop_position(order)`; with no free vehicle,
    or a destination of None, the next request; when the destination's row (`view.row_of`) is in `view.held_rows(v)`
    for every free vehicle `v`, the request is passed over without asking retrieval (F-34); otherwise, for each pallet
    of `view.retrieval(order, sku)` in its order, the nearest free vehicle to that pallet, and the pallet is taken when
    neither the destination's row is in `view.held_rows(agv)` nor the pallet's aisle in `view.held_aisles(agv)`; with
    no pallet taken, the request is passed over.
  The answer is `Assign(pallet, slot or destination, agv)`, one per call, with no `after` (no queues); else None.
  Under shared management A and B requests draw on the one AB fleet, so a request passed over for a row or an aisle
  lets a later request of either kind go to another AB vehicle. A request passed over keeps its place: its key is read
  again from the view at the next question.
- `ByAssignmentNearestVehicle`: orders whose truck is at its dock, by assignment sequence; for each such order in that
  order with a `truck_position`, each pallet of `view.pick_pallets(order)` (decreasing row) in its order, with the
  nearest free C vehicle, restricted under dedicated management to the truck's dedicated vehicle when it has one and
  otherwise to vehicles dedicated to no truck (F-03); a pallet whose row is held for that vehicle
  (`view.row_of(position) in view.held_rows(agv)`, F-34, W83) is skipped for the next pallet, and an order with no
  pallet that can be given for the next order; the first pallet that can be given is given, `Assign(pallet,
  truck_position, agv)` (amended 2026-12-07, as companion §15's row and `RowRule` of `test_rows.py`); else None. A C
  mission holds its row until it concludes at the truck (P4-D16).
- `ThresholdThenFull` and `EnergyAware` are plan 1's, with its guards (plan 1, Task 11, P4-D9) and station choice
  (P4-D10).

The legality argument, recorded under Reference policies with the test that checks each line: an A answer names a free
vehicle of the right fleet (F-02, F-15), a pallet on a stand without exit reservation (C-03), a slot validated by the
storage helper (K-06) and finite routes (the network is strongly connected, plan 3 Task 37); a B answer names an
assigned order with residual (C-04), the position A-31 allows (also for a queued mission: there is none), an available
pallet validated by the retrieval helper, and a row path that the column rules keep free (A-21: the columns before the
open one are unused); a C answer names an order whose truck is at the dock, a pallet of its pick column without exit
reservation (A-33), its truck's first free position (T-04) and a row path that A-33 keeps free (the columns nearer the
truck are picked), and respects dedication (F-03); no B or C answer names a position in a row held for its vehicle
(F-34), so no vehicle of these policies waits for a row; `AssignAtRelease` names an eligible order and a free area
(A-11) and waits only to a later instant; `NearestParking` sends a vehicle to an area with an available place counting
reservations (F-16), and in a valid plant never falls back, because each fleet's parking capacity is at least its
number of vehicles (G-35, X-12); the charging guards above (E-05); `WaitOnly` and the routers take no barrier
decision. `StayInPlace` is plan 1's stock rest slot. Amended 2026-12-06 (W75): it is not in the plant's registry and is not
among its named rest policies in 0.19.0; the generic slot stays in the library and a user may pass it as an object.
Amended 2026-12-07 (W75's corrected reason, design §4; the guide already has it): it does not fail by construction.
Every plant mission ends on a service node, where a `Stay` is invalid under a traffic controller that controls
occupancy (F-13); under `congestion` the stock slot does not answer `Stay` there but sends the vehicle to the node of
the standard search, so it behaves as a parking policy whose choice of area can differ from `NearestParking`'s; under
free flow, where F-13 is not checked, it leaves vehicles on service nodes, which with the aisle rule stops retrieval,
and the whole plant stands still with no failure and no warning (SR-01 completes no order). In neither mode does it do
what a reference rest policy of its name should. The registry's table has no row for it and the guide's "Reference
policies" says why, in these terms; no example of this plan uses it, the legality test and the benchmark of this task
draw rest policies from the registry only and count failures by rest policy. W68 moves no result here: the stock rest slots decide once, when a vehicle ends a
mission or a charge, and keep a vehicle that must move and has no way out only until another vehicle releases what
blocks it or a place is freed, with no timer; `NearestParking` in a valid plant never keeps one (see above).
Re-asking: every way in which a request becomes servable raises a trigger the slot listens to: a pallet
ready (`PALLET_READY`), a slot freed (`POSITION_FREED`), a pallet stored (`PALLET_STORED`), an area assigned or a
column opened (`AREA_ASSIGNED`, `COLUMN_OPENED`), a vehicle idle, returned or revoked (`VEHICLE_IDLE`,
`MISSION_RETURNED`, `MISSION_REVOKED`), a charged vehicle leaving its station (`PLACE_FREED`, P4-D8), a truck
admitted, a pallet staged, a column done, a dedication ended (the C triggers), and a held row freed: a mission revoked
(`MISSION_REVOKED`), a mission concluded (`VEHICLE_IDLE`), a vehicle leaving the row (`ROW_LEFT`), all in both mission
sets (F-34, P4-D16), and a held aisle freed: a mission revoked or concluded as for a row, and a vehicle leaving the
aisle (`AISLE_LEFT`, in the missions A and B set; W77, P4-D18). Amended 2026-12-07: a row held by a B mission is freed
by its vehicle's `ROW_LEFT` (the mission concluded before, in the row); a row held by a C mission is freed when the C
mission concludes at the truck, after its vehicle's `ROW_LEFT`, and that conclusion raises `VEHICLE_IDLE` because
these policies queue no mission (with a queued follower it would raise `VEHICLE_READY`, which neither mission set
holds). Three changes free a row or an aisle with no trigger of their own (`PlantView.held_aisles` and `held_rows`
state them): a `replace_pallet` that moves a B mission's origin to another aisle, a vehicle whose segment out of an
aisle or a row stalls, and that `VEHICLE_READY`. These policies make no `replace_pallet` and queue nothing; a stall
is asked about at the next trigger the slot listens to, as the view's docstrings say.

- [ ] Tests (`test_reference_missions.py`): on SR-01 and SR-03A states set by scripted commands: the A and B
  requests in one queue by opening time (W78, P4-D18; no longer A before B), the A request's opening time
  `view.ready_at(pallet)` and the B request's `order.assigned_at`; at a tie of opening times the B request first, two
  A requests by `view.ordinal` (two pallets ready at one instant on two lines of SR-03A), two B requests by order
  sequence and then position in the composition (W86, amended 2026-12-07: no request id); a ready
  pallet whose A mission is confirmed is skipped; the nearest vehicle by `route_length` with the tie by index (two
  AB vehicles at equal distance: `AB-1`); with no free A vehicle under separate management a B request is served;
  under shared management one pool; a B request whose SKU has no stock gives way to the next SKU of the same order;
  no storage or retrieval draw without a free vehicle (draw counts in debug mode); the C slot by assignment sequence,
  decreasing row, the dedicated vehicle only, a vehicle dedicated elsewhere never chosen; the C slot asked after a
  `MISSION_REVOKED`; `test_a_charged_vehicle_is_free_when_it_leaves_its_station` (a two-place fixture of P4-D8: the
  mission confirmed at the instant of `charging.left`). Added 2026-12-07 (ruling on the review's point 6): the storage
  helper's first slot in an aisle held for the vehicle and its second in another aisle: the A mission takes the
  second, one storage draw spent; a request with a free vehicle asks its helper once per question.
- [ ] Tests (`test_reference_missions.py`), the row rule (F-34, P4-D16, W83), under `WaitOnly`:
  `test_a_held_row_is_never_assigned` (separate management; one vehicle in a row of the column: the next pallet of that
  column goes to another row or the policy answers None, never to the same row; C: two C vehicles, the first picking in
  row 3 of the current column, the second is given the pallet of row 2; B, amended 2026-12-07: two B vehicles, the one
  standing in the row after its drop-off not free or not the nearest free B vehicle to the pallet, so that the row is
  held for the vehicle the policy would choose (`held_rows` leaves out the vehicle itself): the `drop_position` in that
  row gives None, and the B mission is confirmed at the instant of the standing vehicle's `ROW_LEFT`; the
  `drop_position` in a row whose pallet a C mission has picked up gives None until that C mission concludes at the
  truck: none at its vehicle's `ROW_LEFT`, and the B mission confirmed at the instant of the C mission's
  `mission.concluded`, through its `VEHICLE_IDLE`; a held row freed by a revocation: confirmed at `MISSION_REVOKED`; in
  every case no `traffic.wait_started` whose needed resources include a lane zone);
  `test_three_rows_of_a_column_at_once` (SR-03A, three free AB vehicles and three pallets for column 11: three missions
  to rows 3, 2 and 1, the three vehicles inside the area at one instant, no wait for a lane zone);
  `test_the_row_rule_under_shared_management` (SR-03A, four AB vehicles: an AB vehicle still in its row after a drop-off
  holds it; the B request into that row waits while an A request is served by another AB vehicle; the B mission is
  confirmed at `ROW_LEFT`). Added 2026-12-07 (W83, the controller's additions to the fix round's Task 12):
  `test_the_row_rule_keeps_fleet_c_out_of_the_dock_deadlock` runs the named policies on the two dock cases that
  `tests/intralogistics/plant/test_rows.py` pins as deadlocks without the row rule: SR-03A with three vehicles a fleet
  and the orders of `SEED_7144` (fleet C ordered by decreasing row, as `ByAssignmentNearestVehicle` orders it), and
  SR-03A's own fleets with the orders of `SEED_7125`; the evidence about the row rule is that no run fails with a
  deadlock whose diagnosis names a lane zone or `D1` and that no wait for a lane zone starts; a run that fails with
  W71's first residual is not evidence about the row rule and goes to the coordinator with its trace (a run that fails
  otherwise stops the task, P4-D16). The evidence that the rule is needed for fleet C is `test_rows.py`'s two failures
  without it, of three C vehicles in the decreasing-row order and of two in the nearest-pallet order. A case of two C
  vehicles in the decreasing-row order is not evidence of necessity: without the rule it deadlocked in 0 of 50 runs
  (`test_rows.py`, and the guide's known limits). The named policies have no switch to turn the rule off, so no test of
  this plan runs them without it.
- [ ] Tests (`test_reference_missions.py`), the aisle rule (W77, W78, P4-D18), under `WaitOnly`:
  `test_a_held_aisle_is_never_assigned` (every answer of a run of SR-01 and SR-03A names no rack slot in an aisle held
  for its vehicle, checked at each answer as plan 3b's `test_aisles.py` does); `test_a_request_passed_over_is_confirmed_at_aisle_left`
  (a B request whose pallet is in an aisle held by an A vehicle is confirmed at the instant of that vehicle's
  `AISLE_LEFT`, not later); `test_the_oldest_request_first_across_fleets` (SR-01: an A request and a B request for the
  same aisle open at different instants; when the aisle is freed the older one is served, whatever its fleet, and a
  tie of opening times goes to the B request, W86); `test_a_passed_over_request_keeps_its_place` (a request
  passed over for the aisle rule is served before a younger request for the same aisle once the aisle is freed). A B
  mission frees its aisle at its pick-up and its vehicle at its departure (`AISLE_LEFT`); a test that asserts the
  instant at which a passed-over request is confirmed names the release it waits for.
- [ ] Tests (`test_registry.py`): every name of the registry resolves to its class; `policy("charging",
  "ThresholdThenFull", threshold=0.3)`; an unknown name lists the slot's names; `policy("storage", "FifoPallet")`
  names `retrieval`; `plant_controller()` fills nothing and `build_plant` raises `PreflightError` listing every
  required slot (W7); `plant_controller(**SR01_POLICIES)` builds SR-01; a user retrieval object replaces one slot; a
  reference class given for another slot raises `TypeError`; `uses_helpers=False` with the reference missions slot
  raises; `build_plant` attaches `env.rng("policy.storage")` and `env.rng("policy.retrieval")` to the drawing
  policies. Experiments by name (`plant_named_model.py`: `@simulatte.model` whose `Params` has `retrieval: str =
  "FifoPallet"` and builds SR-01 with interarrival exponential(600), `builtin_demand(composer=FixedComposer())` and
  `plant_controller(**(SR01_POLICIES | {"retrieval": params.retrieval}))`): two configurations, `FifoPallet` and
  `NearestPallet`, two replications each, run locally: the same `demand_trace.sha256` for equal replication indices
  across the two configurations (AC-14's outcome, as a regression), and a `paired` comparison reported. Amended
  2026-12-07 (ruling on the review's point 7): the model imports `FixedComposer` and `SR01_POLICIES` from `named.py`
  beside it and nothing from `tests`; the test makes the project as plan 3's `plant_project` does
  (`test_failures.py`): `plant_named_model.py` and `named.py` copied side by side, a `pyproject.toml` whose
  `[tool.simulatte.bundle] include` names both, and `plant.json`, SR-01 with interarrival exponential(600), declared
  as the model's input; the decorator's `warmup` equals `plant.json`'s `run.warm_up` and its `horizon` the warm-up
  plus `run.observation_duration`, or `build_plant` refuses. `demand_trace.sha256` is not a result of an experiment:
  for each succeeded replication (`RunStore.replications(run_id, status="succeeded")`) it is read from the
  replication's artifact, `DemandTrace.read(store.result(attempt).path / "artifacts" / TRACE_FILE).sha256` (the
  plant writes `demand-trace.jsonl` under `env.artifacts_dir`, which a managed run publishes for a succeeded run
  only). The comparison is `ExperimentReport(store, run_id).paired("FifoPallet/base", 0.95)` (amended at stage 6: a
  configuration's label is `<parameters label>/<layout label>`; the model calls `plant.attach_kpis()`); `report.missing()` is
  empty, and a replication that is missing fails the test with its `error`, `failure_kind` and `diagnosis` printed.
- [ ] Tests (`test_policy_legality.py`): `test_reference_policies_never_decide_illegally`: for seeds 9960000 to
  9960039, a world drawn as plan 3's `test_generated_networks_are_sound` draws its network (counts 1 to 3 per fleet,
  both management modes, `congestion` true or false), a built-in demand (automatic profiles over 6 SKUs, `Q` from 1 to
  33, interarrival exponential with mean drawn so that the nominal fleet utilisations of S-41 stay below 0.7, `k`
  given at least `k_reference`), the battery inactive or active with `E_max` large enough for the horizon, and one
  registry name per slot drawn uniformly; run 4 simulated hours with `PlantInvariants`: no `RunFailure` of kind
  `invalid_decision` or `stalled`, and no `traffic.wait_started` whose needed resources include a lane zone (F-34);
  `deadlock` (a limit of the network outside the rows) and `battery_depleted` (a threshold does not guarantee a
  station is reached, E-09) are allowed and counted by traffic, charging and rest policy; each failure's seed and diagnosis
  printed by the test on failure. Amended 2026-12-07: a world with the battery active and two or more vehicles in a
  fleet can meet the parking and station swap under `WaitOnly` (W84, G-35, pinned in `test_swap.py`), which is
  counted as its own shape beside W71's first residual and the others. A run that reaches its horizon is counted
  apart as standing still, not as a run that completed (W82: a standstill is not a failure, and it is read before it
  counts), by both rules of the guide's "A standstill is not a failure" (`docs/guides/plant.md`, `stood_still`): a
  stuck wait reported (`fleet-<key>/stuck_waits` above 0 in any fleet) and a wait open at the end
  (`coordinator/traffic_wait_open_max` above 0); or a wait open, or no mission concluded, for at least the last
  `limit` seconds (`traffic_wait_open_max` or `coordinator/time_since_last_mission` at least `limit`), with `limit`
  600 s as in the guide's block, a value not measured, which the record states. Every survey and measurement of
  Tasks 57 and 58 lists standing-still runs by these two rules.
- [ ] `benchmarks/plant_policy_safety.py --worlds N --first SEED` runs the same worlds (and exits 1 on an
  `invalid_decision` or `stalled`), printing failures by kind and shape and the runs that stood still; a smoke test
  with two worlds.
- [ ] Implement.
- [ ] Focused run of `tests/intralogistics/plant`, full suite;
  `uv run --all-extras python benchmarks/plant_policy_safety.py --worlds 1000 --first 9961000` exits 0; its counts
  recorded under Reference policies.
- [ ] Commit `feat(plant): reference mission policies, the policy registry and plant_controller`.

**Acceptance (gate):** the benchmark exits 0 over 1,000 worlds; its deadlocks and depletions, by policy, are
recorded and each deadlock under `StandardTrafficPolicy` is listed with its diagnosis for the maintainer.

### Task 57 — SR-01, SR-02 and SR-03A with named policies; SR-03A surveyed under `WaitOnly`; the standard traffic policy measured (AC-53, AC-55, W85)

Also: the AC-48 re-run, R-05, P4-D15, P4-D16, P4-D18; amended 2026-12-07 with W83, W85 and W86.

**Create:** `tests/intralogistics/plant/test_named_scenarios.py`, `benchmarks/plant_deadlock_survey.py`, the fixture
of the chronology with the rule on (`tests/intralogistics/plant/fixtures/sr01_order1_named_chronology.json`).
**Modify:** `tests/intralogistics/plant/test_sr01.py` and `tests/intralogistics/plant/test_chronology.py` (the
refactoring below, no expectation changed), `specs/research/2026-12-02-warehouse-4-acceptance.md` (Scenario runs,
SR-03A under WaitOnly, The standard traffic policy).

Every run here uses `plant_controller` with names only (`SR01_POLICIES`, plus `charging="ThresholdThenFull"` for
SR-02, that is `named_controller(config)`) and `builtin_demand(composer=FixedComposer())`, with `PlantInvariants` and
the lane checks of plan 3 (part A, Task 38) after every event. SR-03A here has a constant interarrival of 300 s
(amended 2026-12-07): `sr03a_config()` inherits SR-01's 600 s, under which only five orders are issued before 3600 s,
while plan 3's SR-03A evidence used orders every 300 s (`SR03A_ROWS`, `support.py`: ten, from 300 to 3000 s); each
SR-03A run whose family does not define its demand (the investigation's and the review's families do) sets
`demand.order_interarrival_time` to constant 300 s, under which the generator issues eleven orders, from 300 to
3300 s.

The families of the measurements (added 2026-12-07; copied from the scripts that defined them, the investigation's
`/tmp/sim-aisle/batch.py` and `probe.py` and the review's `/tmp/sim-s5r/harness.py`, which were not kept in the
repository: this table is now their definition). Every family here runs with the named policies
(`named_controller(config)`, so `ThresholdThenFull` where the battery is active), with `PlantInvariants`, under
`WaitOnly` or, with `--traffic standard`, `StandardTrafficPolicy`. "Rows" demand is `fixed_demand(orders_of(config,
*rows))` (`support.py`): the rows' issues with the configuration's lead time, deviation and allowance (SR-01's 1200 s,
0 s and 600 s), composition `(("S1", 4), ("S2", 2))` unless drawn. "Probe-drawn" rows are drawn before the run as the
investigation's probe drew them: `rng = random.Random(i)`, `t = 0`; for each row, in this order: draw `t =
float(int(t + rng.expovariate(1 / m)) + 1)` (whole seconds); stop if `t >= 3600` (that draw of `t` is the last, and no
`first` follows it); then draw `first = rng.randint(0, 6)`, the composition being `(("S1", first), ("S2", 6 - first))`
with a zero left out. The order of the draws decides the stream. `DrawnDemand` is the test support's factory (`support.py`, `DrawnGenerator`): each
order an interarrival of the configuration's law after the previous one (`demand.interarrival`), its lead time of the
configuration's law (`demand.lead_time`), `randint(0, Q)` pallets of the first SKU and the rest of the second
(`demand.composition`), drawn from the environment's streams, so its seed is the environment's. The draws of both
hold on one interpreter only (W53); the record names it. Not `builtin_demand(composer=FixedComposer())`, whose
composition is fixed. The review's families run with `run.warm_up` 0 and `run.observation_duration` equal to the
horizon, as its harness set them. "Lead near" is `demand.order_lead_time` uniform(7200, 14400). "Parking n" sets
`network.parking_capacity.A`, `.B` and `.C` to n. The wall limit is per run (Global Constraints); a family whose runs
are mostly cut by it is recorded as not measured and reported to the coordinator, and is not run again with a larger
limit.

| Family | Base | Overrides | Demand | Seeds (environment) | Runs | Horizon | Wall limit |
|---|---|---|---|---|---|---|---|
| Investigation, `sr01-fixed` (SR-01 as specified, by spacings) | `sr01_config()` | none | rows every `s` s, `s` = 300, 310, ..., 790, `int(3600 // s) + 1` rows | 20261129 | 50 | 3600 s, 400,000 steps | 900 s |
| Investigation, `sr01_nb2-fixed` | `sr01_config()` | `fleets.N_B` 2, `network.parking_capacity.B` 2 | as `sr01-fixed` | 20261129 | 50 | 3600 s, 400,000 steps | 900 s |
| Investigation, `sr01_nb2-random` | `sr01_config()` | as `sr01_nb2-fixed` | probe-drawn rows, `m` = 600, `random.Random(i)`, `i` = 0 to 49 | 20261129 | 50 | 3600 s, 400,000 steps | 900 s |
| Investigation, `sr01_shared-fixed` | `sr01_config()` | `fleets.management_AB` shared | as `sr01-fixed` | 20261129 | 50 | 3600 s, 400,000 steps | 900 s |
| Investigation, `sr01_shared-random` | `sr01_config()` | as `sr01_shared-fixed` | probe-drawn rows, `m` = 600, `i` = 0 to 49 | 20261129 | 50 | 3600 s, 400,000 steps | 900 s |
| Investigation, `sr03a-fixed` (by spacings) | `sr03a_config()` | none | 10 rows every `s` s, `s` = 150, 160, ..., 640 | 20261129 | 50 | 3600 s, 400,000 steps | 900 s |
| Investigation, `sr03a-seed` (by seeds) | `sr03a_config()` | none | 10 rows every 300 s | 9960200 to 9960249 | 50 | 3600 s, 400,000 steps | 900 s |
| Investigation, `sr03a-random` | `sr03a_config()` | none | probe-drawn rows, `m` = 300, `i` = 0 to 49 | 20261129 | 50 | 3600 s, 400,000 steps | 900 s |
| Investigation, `sr04` (five days) | `sr04_config()` | `run.seed` the run's seed; `run.warm_up` 0 and `run.observation_duration` 432000 (amended at stage 6) | rows drawn before the run: `rng = random.Random(seed)`, `t += rng.expovariate(1 / 3600)` while `t < 3196800`, appointment `t + rng.uniform(172800, 345600)`, composition `(("S1", 22), ("S2", 11))`, deviation 0, deadline appointment + 7200 | 20261129 to 20261178 | 50 | run cut at 432,000 s (`checked_run(..., until=432000)`), 8,000,000 steps | 900 s |
| Review, `sr03a-drawn` (the survey's random part uses its form) | `sr03a_config()` | interarrival exponential(300) | `DrawnDemand` | 7100 to 7149 | 50 | 3600 s | 900 s |
| Review, `sr01x-drawn` (two a fleet) | `sr01_config()` | `fleets.N_A`, `N_B`, `N_C` 2, `production.N_lines` 2, parking 2, interarrival exponential(300) | `DrawnDemand` | 7100 to 7149 | 50 | 7200 s | 900 s |
| Review, `sr01y-drawn` (three a fleet) | `sr01_config()` | `N_A`, `N_B`, `N_C` 3, `N_lines` 2, parking 3, interarrival exponential(240) | `DrawnDemand` | 7100 to 7149 | 50 | 7200 s | 200 s |
| Review, `sr01c-drawn` (4 x 2 modules, one cross aisle) | `sr01_config()` | `warehouse.N_x` 4, `N_y` 2, `n_cross_aisles` 1, `N_A` 2, `N_B` 2, `N_lines` 2, `parking_capacity.A` and `.B` 2, interarrival exponential(600) | `DrawnDemand` | 7100 to 7149 | 50 | 7200 s | 900 s |
| Review, `sr03ac-drawn` (3 x 2 modules, two cross aisles) | `sr03a_config()` | `warehouse.N_y` 3, `n_cross_aisles` 2, interarrival exponential(300) | `DrawnDemand` | 7100 to 7149 | 50 | 7200 s | 900 s |
| Review, `sr03ax-drawn` (three a fleet) | `sr03a_config()` | `N_A`, `N_B`, `N_C` 3, parking 3, interarrival exponential(200) | `DrawnDemand` | 7100 to 7149 | 50 | 7200 s | 900 s |
| Review, `sr03az-drawn` (four a fleet) | `sr03a_config()` | `N_A`, `N_B`, `N_C` 4, `N_lines` 3, parking 4, interarrival exponential(150) | `DrawnDemand` | 7100 to 7149 | 50 | 7200 s | 200 s |
| Review, `sr04c-drawn` (two internal cross aisles) | `sr04_config()` | `warehouse.n_cross_aisles` 2, lead near | `DrawnDemand` (SR-04's interarrival exponential(3600)) | 7100 to 7129 | 30 | 172,800 s | 900 s |
| Review, `sr04y-drawn` (three a fleet) | `sr04_config()` | `N_A`, `N_B`, `N_C` 3, parking 3, lead near, interarrival exponential(1200) | `DrawnDemand` | 7100 to 7119 | 20 | 86,400 s | 600 s |
| Review, `sr04-shared` (shared A and B) | `sr04_config()` | `fleets.management_AB` shared, lead near | `DrawnDemand` | 7100 to 7129 | 30 | 172,800 s | 900 s |
| Review, `sr04x-drawn` (four a fleet, six docks) | `sr04_config()` | `N_A`, `N_B`, `N_C` 4, `N_lines` 3, `docks.N_docks` 6, parking 4, lead near, interarrival exponential(900) | `DrawnDemand` | 7100 to 7129 | 30 | 172,800 s | 900 s |
| Review, `sr04-battery` (a fleet that charges) | `sr04_config()` | `energy.battery` active, `E_max` 0.1, `consumption_by_meter` 0.0001, `charging_rate` 0.001, `initial_charge` 1, lead near | `DrawnDemand` | 7100 to 7129 | 30 | 172,800 s | 900 s |
| The swap's minimal case (W84) | as `test_swap.py` builds it (SR-01, `N_B` 2, battery active) | as the test | as the test | as the test | 3 (the second vehicle sent 0, 1 and 2 s after the first) | as the test | 900 s |

The constant part of this task's survey is AC-53's set-up (amended at stage 6: `builtin_demand(composer=FixedComposer())`
at a constant 300 s, eleven orders) on the seeds 20261129 and 9960200 to 9960399 (201 runs), not `sr03a-seed`'s rows;
its random part is the review's `sr03a-drawn` on the seeds 9960400 to 9960599 (200 runs).

- [ ] Refactoring first (added 2026-12-07, the review's point 8; no expectation of plan 3 changes): `run_sr01`
  (`test_sr01.py`) fixes `test_controller` and SR-01's fixed demand; it gains `controller=` and `demand=` (defaulting
  to what it builds today), so that a run with `named_controller(config)` and `builtin_demand(composer=FixedComposer())`
  records the same `Recorded`. The comparison of plan 3's AC-55 test (`test_chronology.py`: its module-level
  `FIXTURE`, `observed`, `labelled`, `in_fixture_order`, `by_order` and the assertions inline in
  `test_ac55_sr01_order_1_matches_its_chronology`) moves into one function that takes the fixture's path and a
  `Recorded` and that both AC-55 tests call; plan 3's test then calls it with `FIXTURE` and passes unchanged. Commit
  it on its own (`test(plant): make the SR-01 run and the chronology comparison reusable`) before the rest of the
  task.
- [ ] AC-55: `test_ac55_sr01_order_1_with_named_policies`: SR-01 to 3600 compared with the chronology with the rule
  on derived below (amended 2026-12-06; not Task 39's fixture), by the function of the refactoring, with rack
  positions compared by (rack, vertical, level) (P4-D15) and every other field, time and order exactly; orders 1 and
  2 complete in the run to 3600. Order 1's KPIs (amended 2026-12-07, the wording plan 3 corrected): from a second
  run of the same set-up to 2400.5 s (`KPI_HORIZON`, in which `O_W` is order 1 alone), as plan 3's test does them,
  equal those that follow from the chronology with the rule on. A difference is handled as Task 47 says:
  investigated, never absorbed into the fixture. Amended 2026-12-06 (W77, W78): Task 39's fixture has no aisle rule,
  and the named policy carries one; so, once P4-D18's order of service is fixed and before the regression compares,
  one independent chronology of SR-01's first order with the rule on is derived by hand for the named reference
  policy (in the manner of Task 39: from the companion's rules and the configuration, before the run is looked at)
  and committed as its own fixture; the regression compares with it, and a difference is handled as above. Task
  39's fixture stays the comparison for plan 3b's test policies with the rule off. Amended 2026-12-07: the derivation
  orders requests by P4-D18's key (W86), ranks vehicles by `route_length` (P4-D11; plan 3b's test policies rank by
  `route_cost`, which under `ShortestDistanceRouter` is the same length, so the two agree within the 1e-9 m tie),
  keeps a row held by a C mission until that mission concludes at the truck and a row held after a B drop-off until
  the vehicle's `ROW_LEFT` (P4-D16), and takes each instant at which a passed-over request is asked again from the
  trigger actually raised at its release (for a C row, the `VEHICLE_IDLE` of the conclusion, never `ROW_LEFT`), or,
  where no trigger is raised there, from the next trigger the slot listens to.
- [ ] The aisle rule with W86's order of service (P4-D18): the 450 runs of the aisle investigation's nine families
  (SR-01 as specified by spacings; SR-01 with `N_B = 2` and SR-01 shared, each by spacings and with random demand;
  SR-03A by spacings, by seeds and with random demand; SR-04 over five days; the table above, as
  `specs/research/2026-12-02-warehouse-aisle-deadlock.md` ran them) with the named
  policies under `WaitOnly`, recorded per family as runs, runs to the horizon, failures by kind and shape, runs that
  stood still (W82), orders completed, mission times, traffic waits and stuck waits (count KPIs are 0 when absent,
  W81, so their means are over every completed run). Gate (amended 2026-12-07, W85): in the six families of SR-01
  and SR-04 no run fails (W78; W85 expects none); in the three SR-03A families no run fails with a shape other than
  W71's first residual, and the failures of that shape are at most 5 % of their 150 runs (7); otherwise the task stops
  with the trace of the first such failure for the coordinator, and nothing is changed to pass. The record says that
  the 450 runs are the investigation's seeds.
- [ ] `test_sr02_runs_to_its_horizon_with_named_policies`: no failure; AC-48's facts again (each vehicle sent to the
  station of its interface at 0, 11 m, 0.1989 kWh, 801.1 s, no mission before `charging.left`); Review Focus 4: the
  A mission of order 1's first pallet confirmed at A-1's `charging.left` (814.1 s).
- [ ] AC-53 (amended 2026-12-06, W72: SR-03A runs under `WaitOnly` with the aisle zones of G-38 and its two-lane end aisles;
  `PlantInvariants` also checks that no two vehicles are inside one aisle zone): `test_ac53_sr03a_d_with_named_policies`
  (seed 20261129, `WaitOnly`, an order every 300 s): no failure; each of `AB-1` to `AB-4` concludes at least one A
  and one B mission; at most one vehicle in each row at every event; no `traffic.wait_started` whose needed resources
  include a lane zone (F-34). If the run fails, AC-53 has failed: AC-53's stated outcome is no failure, which W85 did
  not amend, so the task stops and reports the trace to the coordinator, naming the failure's shape (W71's first
  residual, or another, which P4-D16 calls a defect of F-34's row rule or of W72's aisle zones); nothing in the
  scenario, the network or a policy is changed to pass it, no further rule is stacked (W72's fallback), and no other
  traffic policy stands in. Seed 20261129 is also the first seed of the survey below, which runs the same set-up: a
  failure there stops the task under AC-53 even when it is of W71's first residual and the survey's rate holds, and
  the coordinator rules on it; the survey's gate does not override AC-53.
- [ ] `benchmarks/plant_deadlock_survey.py --seeds 20261129 9960200:9960400`: SR-03A with the named policies under
  `WaitOnly` for each seed (201 runs, constant demand every 300 s), and `--random 9960400:9960600` (amended 2026-12-07,
  W85): 200 runs of SR-03A under the review's random demand, `DrawnDemand` with interarrival exponential of mean 300 s
  and a drawn split of each order's pallets (the review's `sr03a-drawn` in the table above,
  `specs/research/2026-12-02-warehouse-stage-5-review.md`, section 3). Each run is one process with a wall-clock limit
  of 900 s and a horizon of 3600 s. The script prints, per seed, the outcome and for each `RunFailure("deadlock")` its
  instant, vehicles, nodes and held and requested resources and its shape: W71's first residual when two nodes of
  capacity 2 are each held by two vehicles that request the other node (on a backbone, or a backbone node and a
  cross-aisle access such as `B:5` and `H1:out`, W73, W85), else "other"; and, per run, `fleet-<key>/stuck_waits`,
  `coordinator/traffic_wait_open_max` and `coordinator/time_since_last_mission` (W82), listing apart a run that stood
  still by the two rules of Task 56. A smoke test with two seeds. Record under "SR-03A under WaitOnly": the seeds, the
  runs, the failures by shape and the rate of each part, the runs that stood still, and that the constant part varies
  only line choices and storage draws while the random part also varies the demand (whose draws hold on one interpreter
  only, W53: the record names it). Gate (W85, P4-D16): over both parts no failure of a shape other than W71's first
  residual, and each part within 5 % (at most 10 of 201 and 10 of 200); a failure of another shape, or a higher rate,
  stops the task with its seed, diagnosis and trace for the coordinator. A run that stood still is read before it counts
  as a run to the horizon (W82), and one whose standstill is not explained goes to the coordinator with its trace.
- [ ] `StandardTrafficPolicy` measured (added 2026-12-07, W85): `plant_deadlock_survey.py --traffic standard --family
  <name>` runs, with the named policies (both rules, W77 and F-34) and the aisle zones, under `StandardTrafficPolicy`:
  every family of the table above: the investigation's nine (450 runs, its seeds); the review's larger fleets
  (`sr01x`, `sr01y`, `sr01c`, `sr03ac`, `sr03ax`, `sr03az`, `sr04c`, `sr04y`, `sr04-shared` and `sr04x`) and its
  `sr03a-drawn`; and the fleets that charge, the parking and station swap's minimal case of `test_swap.py` (W84) and
  `sr04-battery`. SR-04's own
  horizon is Task 58's. Record under "The standard traffic policy", per family: runs, runs to the horizon, failures
  by kind and shape, runs that stood still, orders completed, deadlocks resolved, stuck waits, give-ups and mission
  times, beside the `WaitOnly` counts of the same family where this plan or the review has them (the review's ran
  plan 3b's test policies; say so; its `DrawnDemand` runs also used the generator as it was before W79, whose
  appointments differ by one ulp from today's in about a tenth of the orders, so the comparison with them is by counts
  and not run by run). A failure under it is recorded with its diagnosis and trace and is not a stop
  condition of this plan; where the numbers do not support naming it as the policy for larger fleets or for fleets
  that charge (a family where it fails more often than `WaitOnly`), the record says so and the coordinator is told
  before Task 59 writes the guide.
- [ ] Determinism (R-05): the digests of the three runs (whose demand is fixed) pinned, equal with and without a trace
  recorder and every collector, and equal in two fresh processes with different `PYTHONHASHSEED`; a fourth run, SR-01
  with interarrival exponential(600) and automatic profiles, gives equal digests in two fresh processes and with and
  without the recorder, and its digest is not pinned, because its demand is drawn (W53, Global Constraints). (Its
  lead time equals `k`; since W79 the intake accepts every order the generator computes from it.)
- [ ] Focused run, full suite; run the survey and the measurements; record.
- [ ] Commit `test(plant): the reference scenarios with named policies, and SR-03A surveyed under WaitOnly`.

**Acceptance (gate):** design §11 row 4 for SR-01 to SR-03: each runs to its horizon with named policies only; the
survey within W85's gate (no failure but W71's first residual, each part within 5 %: at most 10 of 201 and 10 of 200,
P4-D16); the 450 runs within P4-D18's gate (no failure in the six families of SR-01 and SR-04; in the three SR-03A
families only W71's first residual, at most 7 of 150); `StandardTrafficPolicy` measured on the families of W85 and
recorded.

### Task 58 — SR-04 under load (AC-54, §16.4, P4-D17)

**Create:** `benchmarks/plant_load.py`, `tests/intralogistics/plant/test_plant_benchmarks.py`.
**Modify:** `benchmarks/README.md`, `specs/research/2026-12-02-warehouse-4-acceptance.md` (SR-04 measurements).

- [ ] `benchmarks/plant_load.py --seeds 20261129 20261130 20261131 [--trace] [--profile] [--horizon H] [--traffic
  standard]`: SR-04 (plan 3's `sr04_config()`, `builtin_demand(composer=FixedComposer())` with [(S1, 22), (S2, 11)],
  `SR01_POLICIES`), one process per run, each run to `t_1 = 3196800` unless `--horizon` cuts it. It reports §16.4's
  measurements: wall seconds, events processed, peak memory (`ru_maxrss` of the child), bytes written by kind (events
  trace and demand trace), pallets created and missions concluded per type, events per second, simulated over wall time,
  the final state (backlog past and not past deadline, trucks in the yard, ready pallets waiting, rack occupancy), the
  plant KPIs of the window (count KPIs 0 when absent, W81; with `traffic_wait_open_max`, `time_since_last_mission` and
  each fleet's `stuck_waits`, W82, a run that stood still by the two rules of Task 56 being reported as standing still),
  and the machine, operating system, interpreter and package versions. Mission times come from `PlantKPIs`, which splits
  them by mission phase; `FleetKPIs` counts the time on a truck bed as service time (W87, M-10). With `--profile` a
  separate run under `cProfile` reports the shares of time in the reference policies (`decide` and `choose`), in routing
  and traffic, and in recording, with the method and its overhead stated.
- [ ] Smoke test (`test_plant_benchmarks.py`): `--seeds 20261129 --horizon 200000` (amended at stage 6: no order is
  released in two days; `--horizon H` sets warm-up 0 and observation H) and the same with `--trace` complete with a
  well-formed report, pallets created and missions concluded above 0; `PlantInvariants` hold through the run.
- [ ] AC-54: run the three seeds with and without `--trace`, and once with `--profile`, one run at a time on one quiet
  core (bigboss or `strangelove` from a `git archive` copy); record every measurement under SR-04 measurements with
  the machine and its load; cite `test_sr04_nominal_values` for the sizing half. No budget is set (§16.4); a run that
  fails or does not finish is recorded with its failure, and nothing is enlarged to make it pass. Whether the linear
  scans of the policies dominate is stated from the profile; any index is a follow-up (P4-D17). Amended 2026-12-06 (W72):
  SR-04 runs with the aisle zones and the one-mission-per-aisle rule of the policies (W77, P4-D18); the investigation found SR-04 (seed
  20261129) deadlocked under `WaitOnly` through a rack aisle before the zones. A run that still deadlocks is not recorded as a
  measurement and not worked around: W72's fallback stops the work with the trace for the coordinator. Amended
  2026-12-07 (W85): none is expected in SR-04 as given (0 of 50 runs over five days in the review of stage 5), so this
  stop stands for SR-04 under `WaitOnly`, as it does for the SR-04 family of P4-D18's 450 runs (no run fails).
- [ ] `StandardTrafficPolicy` on SR-04's horizon (added 2026-12-07, W85): the three seeds once more with `--traffic
  standard` (with the named policies, both rules and the aisle zones), recorded under "The standard traffic policy"
  beside the `WaitOnly` runs: outcome, orders completed, deadlocks resolved, stuck waits, give-ups, mission times and
  wall time. A failure here is recorded with its diagnosis and is not a stop condition (Task 57's rule for this
  measurement).
- [ ] Full suite.
- [ ] Commit `test(plant): SR-04 under load with named policies, measured`.

**Acceptance (gate):** three seeds of SR-04 measured with and without a trace subscriber, and under
`StandardTrafficPolicy` (W85).

### Task 59 — Examples, tutorial, guide, API pages, `CLAUDE.md`, skills and changelog (design §8)

**Create:** `examples/plant_reference.py`, `examples/plant_user_policy.py`, `docs/tutorials/plant-warehouse.md`.
**Modify:** `docs/guides/plant.md` (two sections), `docs/guides/decisions.md` (a pointer to the plant's reference
policies), `docs/api/intralogistics.md` (the new modules of the `plant` subpackage), `docs/examples/intralogistics.md`
(two run blocks), `docs/tutorials/index.md`, `zensical.toml` (nav), `CLAUDE.md`,
`skills/simulatte-intralogistics/SKILL.md` and `references/api-reference.md`, `skills/simulatte-dev/` where it lists
intralogistics features, `CHANGELOG.md`, `tests/intralogistics/test_examples.py` (pinned lines),
`tests/test_docs_run_blocks.py` (`INTRALOGISTICS_BLOCKS` gains the two scripts; the tutorial check; and, amended
2026-12-07, `FLEET_LAYER_GUIDES`, which pins the `{ .run }` blocks of `plant.md` at 4 and of `decisions.md` at 2: each
block this task adds or removes there changes its count), `tests/core/test_public_api.py` (the plant's exports, if plan
3 lists them there). `tests/intralogistics/plant/test_guide.py` cuts code out of the guide by markers (`class
AssignWhenReleasable` and the others it names) and runs it: a change to those blocks keeps their markers and passes it
(added 2026-12-07).

- [ ] `examples/plant_reference.py`: SR-01's plant with automatic profiles (12 SKUs, code shares 0.2, 0.3, 0.5, pallet
  shares 0.5, 0.3, 0.2, `profile_count` 4, degrees 1 to 2, simplified 45 %, `Q` 6), `prepare_demand` with its report
  printed, `plant_controller` with SR-01's names, `builtin_demand()`, `attach_kpis()`, run to 3600; it prints the
  expected and observed summaries side by side, orders completed, order 1's lateness, the mean mission times by type,
  the trace hash and failures.
- [ ] `examples/plant_user_policy.py`: the same plant and demand; a retrieval policy written in the example (the
  available pallet on the lowest level, ties by entry time, using only view queries) replaces `FifoPallet` in
  `plant_controller`; the first run, with `FifoPallet`, writes its demand trace; the second replays it (D-71); it
  prints both trace hashes (equal) and the two runs' order and mission KPIs side by side.
- [ ] `docs/tutorials/plant-warehouse.md`: from a configuration to a compared run, through the two examples: the
  configuration and the sizer (plan 3), the demand (profiles, construction, calibration, the report, a custom
  composer), choosing policies by name and the absence of defaults (W7), running with KPIs, replacing one slot with a
  user policy, replaying the trace, running replications with policy names as parameters. Each code excerpt is a
  verbatim slice of one of the two scripts (a test in `test_docs_run_blocks.py` checks it).
- [ ] `docs/guides/plant.md`: "The built-in demand generator" (the three components and their streams, profiles and
  their summaries, the draws and what they reproduce, automatic construction and its diagnostics, the
  mono-SKU calibration and its failures, `prepare_demand`, custom composers, `demand_shares` for the sizer) and
  "Reference policies" (the registry table with, per policy, its rule, ties, stream and triggers; `plant_controller`;
  the legality argument in brief; the row rule of F-34 and why it is the policies' and not the plant's; the aisle zones of
  W72, which are the plant's, and the one-mission-per-aisle rule with its order of service (W77, W78, with W86's tie,
  which the guide's known limits already state), which is the
  policies', and that a user's policy that queues vehicles for one aisle meets W71's limit under `WaitOnly`; why
  `StayInPlace` is not a named rest policy
  (W75, with its corrected reason: under congestion it behaves as a parking policy, under free flow it stops the
  plant silently; it does not fail by construction); what a slot may read of the configuration (W76) and of the view
  (W80); that the stock rest and charging slots break ties by the text of vehicle ids (P4-D12); the SR-03A
  record under `WaitOnly` and the limit of P3-D1, which a user policy that queues vehicles for a row or an aisle can still
  reach, written from the survey as W85's measured rate and shape). Amended 2026-12-07 (W85): the guide then names
  `StandardTrafficPolicy`, with the numbers of Tasks 57 and 58, as the policy to use for larger fleets and for fleets
  that charge (or says where the numbers do not support it, Task 57), keeping `WaitOnly` as the reference of SR-01 to
  SR-04; the known-limits item on aisles replaces "The order of service that the companion describes ... has not been
  measured on them" with Task 57's 450 runs; the item on rows keeps that a C policy without the row rule deadlocks at
  a dock with one area (W83).
  The demand section says, in two or three sentences (W53): the generator draws with the methods of `random.Random`
  from its named streams, so its demand for a seed is reproducible on one interpreter version and platform and not
  guaranteed equal between interpreter versions or platforms; to give two runs identical demand across interpreters
  or machines, record a demand trace on one and replay it on the other, which calls no generator.
- [ ] `CHANGELOG.md`, unreleased 0.19.0, these lines. Added: "The plant's built-in demand generator: orders composed
  from weighted SKU profiles with a concentration per profile, profiles constructed from the shares of three SKU
  classes, the share of mono-SKU orders calibrated, and expected and observed summaries (`builtin_demand`,
  `prepare_demand`, `demand_shares`, `DemandReport`)."; "Custom composers for the built-in generator, with the arrival
  and truck-time draws unchanged when the composer changes."; "The built-in generator draws with the methods of
  `random.Random`: its demand for a seed is reproducible on one interpreter version and platform, not guaranteed
  equal between interpreter versions or platforms. To compare runs across interpreters or machines, record a demand
  trace and replay it."; "Named reference policies for every
  plant slot (`REFERENCE_POLICIES`, `policy`, `plant_controller`); no slot has a default."; "Examples
  `plant_reference.py` and `plant_user_policy.py`, and the plant tutorial."
- [ ] `CLAUDE.md`: the plant subpackage's module list gains `draws.py`, `profiles.py`, `construction.py`,
  `generator.py`, `reference.py`, with the rule that policies are chosen by name or written, never defaulted; the
  `benchmarks/` line gains the three scripts. Skills: the intralogistics skill gains the generator, the registry, the
  named-policy controller and the two examples; its API reference the new names; the dev skill's feature list.
- [ ] `tests/test_docs_run_blocks.py`, `tests/test_docs_links.py`, `uv run --all-extras zensical build`; full suite.
- [ ] Commit `docs: the plant's demand generator and reference policies, with two examples and a tutorial`.

### Task 60 — Amendments and acceptance of plan 4 (design §9, §10, §11 row 4)

**Modify:** `specs/2026-12-02-plant-warehouse-model.md` (an amendment section at the end and Appendix A lines),
`specs/2026-12-02-warehouse-design.md` (an amendment section and the status line),
`specs/research/2026-12-02-warehouse-4-acceptance.md`.

- [ ] Companion amendments, one section "Amendments from plan 4" with a row per change and a line in Appendix A for
  each: D-22, D-44 and D-45 (the draws are the methods of `random.Random` the rules name, sums are `math.fsum`, the
  population of D-44's `sample` is the profile indices 1 to Z; P4-D1); §2.10 (the draw of each form, P4-D2); §2.2 and
  D-49 (the saved profiles, construction and calibration records, P4-D3); D-52 and D-53 (P4-D6); D-43 (P4-D7); D-60
  (P4-D4, P4-D5); §15 (distances and the tie tolerance, P4-D11; indices, P4-D12). F-24 (P4-D8, P4-D16), §15's
  charging row (P4-D10) and routing name (P4-D13), F-34 (P4-D16, W59), and D-04 and R-05's statement of what
  generated demand reproduces (P4-D1, W53) were amended while the plans were written: check them against what was
  built. Amended 2026-12-06: G-38, G-36's end aisles, F-34's statement of the second half of W72 in force (W77, W78),
  the `StayInPlace` note of §15 (W75), and D-72 and F-22 (W76) are already in the companion with their Appendix A lines;
  check them too against what was built. Amended 2026-12-07: D-02 (W79), D-72 and F-22 (W80), M-13 (W82), G-34, G-38
  and F-34 (W83), G-35 (W84), G-36 and G-38's rates (W85), §15, F-34 and SR-03A-D's order of service (W86) and M-10
  (W87) were amended by the fix round after the review of stage 5 with their Appendix A lines: check them against what
  was built, and G-36's rates against this plan's survey and measurements (Task 57).
- [ ] Design amendments: W53 to W55, W57 and W59 (recorded while the plans were written) checked against what was
  built, W72 to W78 (recorded on 2026-12-06), and W79 to W87 (recorded on 2026-12-07; W83, W85 and W86 are this plan's
  to build or measure);
  §6.4 (the registry and `plant_controller`); §6.5 (`builtin_demand`, `prepare_demand`, what generated demand
  reproduces); the status
  line "plan 4 implemented" with the head commit.
- [ ] Gates, recorded in the acceptance file: full suite with coverage, ruff check and format, ty, zensical; the
  overhead gate on CPython 3.14 against both baselines; `benchmarks/plant_policy_safety.py --worlds 1000 --first
  9961000`; the PyPy lane run locally as plan 1 Task 20 ran it (with `tests/intralogistics/plant`).
- [ ] Under "Demand across interpreters", one observation, recorded as documentation and not a gate: SR-01 with
  interarrival exponential(600) and automatic profiles, one seed, run on bigboss under `uv run --python 3.12`, `3.15`
  and `pypy-3.12`; its `demand_trace.sha256` on each and whether they agree. A difference is recorded, not fixed
  (W53).
- [ ] The acceptance file complete: Result; Changed expectations; Demand across interpreters; Reference policies (the
  legality argument, the registry, the benchmark counts); Scenario runs; SR-03A under WaitOnly; The standard traffic
  policy; SR-04 measurements;
  Gates; Decisions (P4-D1 to P4-D18 with the maintainer's rulings where given), and the evidence table: each of AC-15,
  AC-27, AC-28, AC-29, AC-31, AC-35, AC-39, AC-42, AC-53, AC-54 and the AC-55 re-run with its test id.
- [ ] Commit `docs: acceptance of the demand generator and reference policies; amendments to the companion and the
  design`.

**Acceptance (gate):** plan 4 complete; design §11 row 4 met.

## Self-review

- Spec coverage: X-20's forms and the draw rules of P4-D1 (Task 51); D-20 to D-23, D-30 to D-33, D-50 to D-54 (Task
  52); D-40 to D-49 (Task 53); D-01 to D-04, D-10 to D-13, D-31, D-48, D-49, D-60, D-70 for the generator, R-02's
  demand streams (Task 54); §15's area-assignment, storage and retrieval policies (Task 55); §15's mission policies
  with F-34's row rule, the stock policies made legal in the plant, W7's registry without defaults, F-24's re-asking
  (Task 56); §16.1 to §16.3 with named policies, AC-53, AC-55, R-05, W85's survey and the standard traffic policy
  measured (Task 57); §16.4 and AC-54, SR-04 under both traffic policies (Task 58); design §8
  for this part (Task 59); amendments and gates (Task 60). Every case that plan 3, Task 50's table gives this plan has
  its task here.
- Types used later: `sampler` and `index`, `Profile`, `ProfileComposer`, `Summary`, `Composer`, `DemandReport`,
  `prepare_demand`, `demand_shares`, `builtin_demand`, the reference classes, `REFERENCE_POLICIES`, `policy` and
  `plant_controller` are the names users and the examples consume.
- Proportion: signatures, rules by id, test names and the companion's values; no bodies.
