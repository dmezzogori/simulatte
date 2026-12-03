# Warehouse release, stage 1 (plan 1a, Tasks 1 to 7): independent review

Reviewed: commits `07fbc29a..de23f46e` on `feature/warehouse` (128 files), on bigboss, 2026-12-03, by a session
that did not write the work. Read whole: the execution file, the design, plan 1a, the stage's result note, the
acceptance record of plan 1, plan 1b, and the diff of `src/`, `benchmarks/`, the build and CI files and
`tests/intralogistics/random_worlds.py`. The diff of the other test files was read by two read-only subagents
against the acceptance record; every item of theirs that this report states was checked again in the files. Every
finding below was reproduced, by a probe script outside the repository or by reading the lines named. Nothing in
the repository was changed but this file.

**Verdict: stage 2 may start after fixes.** One finding is blocking (B1); it is small and local to `travel.py`.
Two points need Davide's ruling (Open, at the end). The shared mechanisms are otherwise sound, the gates
reproduce the note's figures exactly, and no deleted test was found whose behaviour the design keeps.

## Findings

### Blocking (before stage 2)

**B1. A vehicle that comes to rest with a battery of exactly 0 stalls for ever, and the run ends as completed.**
`src/simulatte/intralogistics/travel.py:767-784` (`_start_run`), `:800-803` (`_run_plan`, the stalled plan),
`:1071-1091` (`_stall`); `src/simulatte/intralogistics/speed.py:150` (the default
`battery_degradation_fn` is `lambda level: level`).

A drain to exactly zero is legal (`Battery.consume`, and a level within the tolerance below zero is set to 0.0).
With the default speed profile the speed limit is proportional to the level, so the next run samples `v_max = 0`,
`cannot_move` is true, the plan has an infinite duration and `_stall` waits on an event that never fires. No arc
ends, so no drain is ever attempted and `RunFailure(battery_depleted)` is never raised. `env.run()` returns.

Reproduced (probe, 8 lines): `build_simple_system(env, n_agvs=1, agv_battery_capacity=25.0)`, two orders. On
`de23f46e`, free flow and `ReservationController` alike: `run()` returns at 22.8, statuses `COMPLETED`, `PENDING`,
the vehicle `UNLOADED_TRAVEL` on `WH_B_IN` with level 0.0 and a stalled motion, `env.failure` None. On the base
`07fbc29a` the same model logs the stranding and ends with the second order `FAILED` and the vehicle `STRANDED`.
So stage 1 turned a reported outcome into a silent one. In an experiment that replication is `succeeded` and its
KPIs enter the means. W8 ("an empty battery ends the replication as failed, with a diagnosis") does not hold in
the default configuration, on models with integer geometry such as the builder's line (levels are multiples of 5).

Fix: where a run starts at rest and the sampled limits cannot move the vehicle (`_start_run` with `self.stalled`,
and the infinite `travel_time` of `_rest_plan`), if the battery level is 0 (or the energy of the next arc at speed 0,
`estimate_arc_energy`, exceeds the level beyond the tolerance), fail through `AGV._consume(energy, "arc", arc=...,
distance=...)` at that instant instead of entering `_stall`. A profile that cannot move for a reason other than the
battery keeps the stalled segment of spec §8.3. Tests: the probe above under both controllers; a level set to 0.0 by
the tolerance; a kinematic and a rest-to-rest profile.

The second half of the same defect is a ruling, not a fix (Open 1): just above zero the vehicle does not stall, it
crawls.

### Important (before the end of plan 1)

**I1. A settle pass can run after the run has failed.** `src/simulatte/environment.py:733-752` (`_settling_step`).
After `type(self).step(self)` returns, the pass runs when no event is left at `now`; `self._failure` is not read.
`fail()` inside a process normally leaves the failed process scheduled at `now`, which prevents the pass, but not
when the failure is swallowed on its way out of the generator. Probe: a process whose outer generator wraps a
library generator in `try/except Exception` and goes on: the events are `run.failed` at 1, then a settle pass at 1,
then `run()` raises. The docstring of `_report_failure` (`:787-800`) says nothing happens after the failure. In part
B the pass is the decision round: slots would be asked and commands applied, with their events after `run.failed`,
which the random-world monitor reports as a violation. Fix: in `_settling_step`, after the inner step,
`if self._failure is not None: raise self._failure`. One line and a test.

**I2. A `RunFailure` that was not raised through `fail()` is reported only by `Environment.run`.**
`src/simulatte/environment.py:813-837` (`Environment.step`), `src/simulatte/stopping.py:214-236` (`execute_until`).
This is the point the note left "for part B to decide". Probes: with a manual `env.step()`, the step that processes
the failed process raises the copy, `env.failure` stays None, no `run.failed` is emitted, and the next steps go on
(a process due at 3 runs after a failure at 1); through `execute_until`, which every managed run and so every
experiment uses, the failure propagates but `env.failure` is None and the trace has no `run.failed`. In both, the
`finally` blocks of the model ran their cleanup, because `env.failure` was None when they ran.

Ruling: it need not be closed before stage 2, because no library code raises `RunFailure` directly (checked: the
only construction in `src/` is in `fail`) and plan 1b turns `InvalidDecision` into a failure with `fail`. It must
be closed in plan 1, and in the environment rather than with the two lines in `execute_until` that the note
proposes, which would leave manual stepping open:

- `Environment.step`: `except RunFailure as error: if self._failure is None: self._report_failure(error); raise`
  beside the existing `except KeyboardInterrupt` (no cost on the step path), and the same around the callbacks of
  `_settling_step`.
- `execute_until`: after the loop's checks and before each return, `if env.failure is not None: raise env.failure`
  (see I3).
- Export `fail` beside `RunFailure` from `simulatte`, and say in `RunFailure`'s docstring that a failure raised
  without `fail` cannot stop cleanup code from running first.

**I3. `execute_until` can return a completed run that has failed.** `src/simulatte/stopping.py:218-219`. With a
`FinitePopulation`, when the step that drains the population also reports a failure, the loop returns
`StopResult("drained")` before the next step would raise. Probe: a process that completes the last job and calls
`fail` in the same step: `returned drained 2.0`, `env.failure` set. Narrow (one step), but the driver then records a
succeeded replication. `Environment.run` has this guard (`:558-560`); `execute_until` does not. Fix with I2.

**I4. The safety gate no longer says how much traffic it saw, and a third of its runs are cut short.** Detail under
Gates. For plan 1c: the gate of Task 13 and the evidence step of Task 20 pass on "exit 0" with any number of failed
runs. They need the measures and the retuning listed there.

**I5. The check of the failure instant is skipped by the monitor.** `tests/intralogistics/random_worlds.py:1310`
(`on`), `:779` (`run_world`). The checks made when an instant closes (`_close_instant`: detection of every deadlock,
trips to park without a slot) run at the first event of the next instant or in `final()`. A failed run has neither,
so the last instant of each of the 236 failed runs is checked event by event but not closed. Fix in plan 1c, Task
13: after a `RunFailure`, `run_world` calls a closing check that runs what makes sense at a failure.

### Minor

- **M1.** `src/simulatte/experiments/results.py:105-110` (`_finite`): non-finite KPIs of a failed replication are
  dropped from `Missing.kpis` without a trace; not in the plan, not tested.
- **M2.** `tests/intralogistics/test_capacities_and_counters.py:326`: `random_run` suppresses any `RunFailure`,
  of any kind, and its one caller does not assert that the expected deadlock failure occurred.
- **M3.** `tests/intralogistics/test_traffic_scenarios.py:846-862`: the acceptance record says the builder test
  still charges four times with a battery of 200 (true, re-run); the test asserts nothing about charging, so a later
  change that stops all charging keeps it green.
- **M4.** `tests/intralogistics/test_traffic_termination.py:307`
  (`test_a_serviceable_pending_order_does_not_keep_the_run_alive`): true by construction now that the deadlock ends
  the run; rename or delete at Task 13.
- **M5.** Acceptance record, three rows that do not say all the diff does:
  `test_idle_traffic.py::test_a_step_aside_through_the_goal_keeps_the_parking_slot_of_the_goal` also changed its
  driver to `_idle_travel` and gained assertions on `departed` (ruling 10 of the note, not "standing blocker");
  `test_traffic_scenarios.py::test_a_swap_past_a_resting_agv_on_a_roomy_root_is_a_reported_deadlock` lost
  `env.peek() == inf`; `route_oracle.py` lost the stranded-holder exclusion and is not named. The edits to existing
  tests of `tests/core/test_experiment_results.py` (new keyword fields) are in neither document. All follow from the
  design; the record should name them.
- **M6.** `tests/intralogistics/test_vehicle_states.py`: no wait entered from `LOADED_TRAVEL`; the restore of that
  state is exercised only by the random worlds.
- **M7.** `AGV.accrue_idle_power` is lazy: a vehicle whose idle power empties its battery while idle fails at its
  next accrual, or never if nothing touches it again. This is the plan's rule ("at the idle-power accrual that would
  overdraw") and the plant has no idle power (companion E-02); the guide should say that the failure instant of idle
  power is the next accounting, not the moment of emptying.
- **M8.** `src/simulatte/layout/binding.py:125-130`: the registry is global to the process and compares specs by
  equality; a test-only kind stays registered for the rest of the session (the note already names the `outline`
  case for plan 2, Task 22).

## The shared mechanisms (item 1 of the assignment)

- **`env.at_settle`, the settle loop and its caps.** Correct as specified in plan 1a and §5.5: one pass after the
  last event of an instant, another after events a pass scheduled, registration order, the count per instant, the
  hard cap raised through `fail` with `passes` and the `describe` results, `step` unshadowed without a callback, the
  build's block of `step` respected, the failed step ahead of the settling step. Defect: I1. Two properties that are
  correct and that part B must know are under "For stage 2" (no pass at an instant with no processed event; no pass at
  the instant where `run(until=...)` stops).
- **`RunFailure`, `fail`, `env.failure`, how a failed run stops.** `args` rebuild the failure, so SimPy's copy is
  equal; `fail` reports before raising; the first failure wins and `run.failed` is emitted once; after it `step`
  raises without popping the queue, so `env.now` stays the failure instant and the driver's reading of the instant
  and of the KPIs is right. Defects: I1, I2, I3.
- **No energy planning, battery-depleted failure.** The executor has no energy logic left; an arc's drain and the
  idle power of its move are one change that is kept or dropped whole; the tolerance is as planned; the diagnosis
  carries what E-03 asks. Defect: B1.
- **Traffic changes.** `TrafficWait`, `GiveUp(retry_after)` with its validation, `StayIdle` in both places that ask
  for a make-way move (`_make_way`, `_idle`) with the stuck check as when the fleet refuses, `WaitOnly`, and the bound
  on give-ups in `StandardTrafficPolicy.on_deadlock` are as planned. Deadlock detection runs only inside `stopped()`,
  so the failure is always raised in the process of the vehicle that closes the deadlock. The diagnosis is built from
  the ledger and the deadlocked set only.
- **Eight states.** `TRAFFIC_WAIT` is entered by the executor after `stopped()` returns with the request pending,
  and left in `ReservationController._end_wait` after `traffic.wait_ended`, with the executor as fallback. Under
  `ReservationController` the state and the open wait agree at every event except inside `stopped()` itself, where
  the wait is open and the state is still the travel state (same instant, zero duration). Every way a wait ends was
  followed (grant by `_scan`, staged reaction, withdrawal at an interrupt, grant taken by the callback while another
  event is processed): none leaves `_waited_from` set. The deviation (ruling 8) is sound and necessary: restoring
  only when the process resumes leaves a granted vehicle read as idle. `CHARGING_WAIT` then `CHARGING` at the grant;
  utilisation over the five busy states gives the 0.18.0 values.
- **Travel host.** `travel.py` reads only the twelve members; `departed` is called for every departure, the goal
  included. `standard_target` reads `ParkingArea.available_capacity` and `.node` (to change at Task 18, as the note
  says).
- **Binding by registration.** Order of binding unchanged, kinds become targets when registered, the static
  placement table is checked against registrations. No pinned layout hash changed.

## Deviations from the plan (item 2)

The eleven rulings of the note are sound, with these remarks: ruling 5 (a failed run stops at the failure) is right
and has the holes I1 to I3; ruling 8 is discussed above; ruling 11 (the vehicle that completes a deadlock keeps its
travel state) costs nothing measurable.

Deviations the note does not list, none of them a defect: `TravelExecutor.travel` raises `NotImplementedError` for a
tail, a lane node or a head (the plan only says the extension point is unused); `register_kind` also refuses a
relocated kind whose fields are not `("node",)`; the depletion diagnosis has a `node` key; `Missing.kpis` drops
non-finite values (M1); a callback registered during a settle pass runs in that pass; the monitor does not close the
failure instant (I5); `random_run` suppresses failures (M2).

## Gates (item 3)

**Whole suite with coverage**, `uv run --all-extras pytest -n auto` on `de23f46e`, bigboss, CPython 3.14.3, load
average about 7 to 8 (another session was running):

```
TOTAL                                               24674    119   8570    138    99%
Required test coverage of 99% reached. Total coverage: 99.22%
=========== 6908 passed, 1 skipped, 36 warnings in 112.64s (0:01:52) ===========
```

Equal to the note (6908 passed, 1 skipped, 99.22 %). The replay tests the note calls load-sensitive passed.

**Safety gate**, `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000`, exit 0:

```
worlds 100 (seeds 100000..100099), runs 600, events 607130
runs that raised 0, runs that did not return within the limit 0, runs that ended with the queue not empty 0, runs with monitor violations 0
runs that failed 236: invalid_decision 0, deadlock 64, battery_depleted 172, stalled 0
```

Equal to the note. Lint, types and the overhead gate were not re-run (Not checked).

**What the 236 failed runs mean.** The same 600 runs were made on the base `07fbc29a` (a `git archive` copy, same
interpreter) and compared run by run:

| Measure over the 600 runs | base | head | change |
|---|---|---|---|
| runs that reach their end | 600 | 364 | |
| arcs travelled (`agv.move_ended`) | 118,276 | 104,202 | −12 % |
| traffic waits | 9,939 | 7,085 | −29 % |
| deadlocks resolved | 3,263 | 1,899 | −42 % |
| stuck waits | 610 | 299 | −51 % |
| orders delivered | 9,053 | 8,161 | −10 % |
| simulated time | 421,298 | 361,393 | −14 % |

Under `ReservationController` alone: 140 of 300 runs reach their end (96 `battery_depleted`, 64 `deadlock`); in 45
of the 100 worlds all three reservation runs fail.

- The 64 deadlock failures are not new deadlocks: 63 are runs in which the base also reported an unresolved
  deadlock (the base had 67 such runs) and went on. The monitor checks each report against its own reduction of the
  open waits (`_check_deadlock`), so each failure is a deadlock by an independent model. Those runs now stop at a
  median of 39 % of their base time; the base delivered 817 orders in them, the head 370.
- Of the 172 battery failures, 135 are runs in which the base stranded a vehicle; 37 are runs that the base's
  mid-travel diversion rescued, which W17 removes. They stop at a median of 69 % of their base time.
- Of the 364 runs that reach their end, 349 have the base's counts of arcs and waits.

Judgement. The safety evidence (the body model, the ledger and the replay at every event, no violation in 607,130
events) is still evidence for what it covers, and it is thinner: a third fewer waits and two fifths fewer resolved
deadlocks on the same seeds, and the cut is not random, since a run stops exactly when it becomes congested or runs
low. The part lost to deadlock failures is the traffic after an unresolved deadlock, which the design no longer
has, so that loss is the design's. The part lost to battery failures is ordinary traffic that any model with
working charging would still produce, and it is lost only because the random worlds draw batteries of 1 to 5 grid
spans that needed the removed diversion. The liveness evidence is hollowed more: the end-of-run checks
(`Monitor.final`: every open wait reported, no review timer left) run for 364 runs instead of 600, and the pinned
regression runs kept for those checks mostly no longer reach them (acceptance record: 22 of the 36 hole runs fail
before the end, 19 of them on the battery; all five pinned safety runs fail).

What plan 1c must do:

1. Task 13: keep the draws of `world_spec` but map the low-battery draw to a capacity and a charging threshold under
   which no vehicle depletes (capacity at least the threshold's share of the longest mission plus the way to a
   charger), so that `battery_depleted` leaves the random worlds; keep a few worlds with an undersized battery for
   the failure path only. `random_worlds.ample` changes speeds (the default profile slows with the level), so it
   gives a different run and is not a substitute for the pinned seeds.
2. Tasks 13 and 20: the gate records, and bounds, what the monitor saw: arcs, waits, resolved deadlocks, stuck
   waits, runs that reached their end, against the figures above for seeds 100000 to 100099 (base column), not only
   the exit status. Proposed floor: after the retuning, at least the base's waits and resolved deadlocks under
   `ReservationController`, by adding worlds if the count per world stays lower.
3. Task 13: restore the hole runs. For each of the 22 that now fail, either the migrated run reaches its end again
   after point 1, or a fresh seed from 9930000 on replaces it; the count of runs that get the end-of-run check goes
   back to 36.
4. Task 20: its rule "a failure kind that was a stranding or an unresolved deadlock before is expected" misses the
   37 runs that the diversion rescued; after point 1 the expected count of `battery_depleted` is zero outside the
   dedicated worlds, and the rule should say that.
5. Task 13: close the failure instant in the monitor (I5).
6. State the liveness claim of the new layer in the acceptance record: a run returns with every open wait reported
   or fails with a typed failure whose deadlock the monitor confirmed; and record the share of reservation runs
   that end in `deadlock` under `StandardTrafficPolicy` and under `WaitOnly` separately (64 of 300 today, under the
   policies the worlds draw).

## Tests deleted or weakened (item 4)

- All 125 test functions whose names disappeared are named in the acceptance record (checked by script over the
  two commits). Their groups were read against the design: energy horizon, diversion, stranding and clamping
  (W17, W8, §5.7, §5.8 remove them); runs that continue after an unresolved deadlock, remembered sets and the waits
  that opened into one (W8 removes them); stranded blockers in traffic and in the congestion router (the state is
  gone). No deleted test was found whose behaviour the design keeps.
- No expected time of a travel, motion or routing test changed. No `skip`, `xfail`, tolerance or `pragma` was
  added. Parametrised cases dropped are the `STRANDED` ones only.
- Loosened or changed inside surviving tests, each caused by the design: stuck reports that became "no stuck
  report" where the standing blocker is now a serving vehicle (a serving blocker is not at rest; three tests);
  assertions after `env.run()` dropped where the run now raises. Remarks: M2 to M6.
- The new tests cover every clause of the plan's Tests bullets for Tasks 2, 3, 4 and 7 with the plan's exact
  values. Missing: the cases of B1, I1, I2 and I3.

## For stage 2 (plan 1b, Tasks 8 to 11), read against the code (item 5)

Signatures of plan 1b that the code already has as written: `TravelHost` and its twelve members,
`TravelExecutor.travel(..., tail=)`, `standard_target(host, ...)`, `AGV._consume(amount, "service", purpose=,
distance=)`, `TrafficWait.give_ups`, `GiveUp.retry_after`, `StayIdle`, the eight states, `Diagnosis`, `fail`,
`register_kind`. What is wrong or missing:

1. **`class Fleet(Entity, kind="fleet")` cannot be defined beside `FleetCoordinator`.**
   `src/simulatte/entities.py:186-188` refuses a second schema for a kind, at class creation. The traffic events
   touch the kind `fleet` (`waits`, `stuck_waits`, `deadlocks`) and `count_traffic` needs `id` and `_count_traffic`
   on `agv.fleet`, so a temporary kind for either class breaks the deltas of the traffic events. Plan 1b gives no
   recorded state for `Fleet`. Do this: until Task 18 `Fleet` uses the same `StateSchema` object as
   `FleetCoordinator` (`pending`, always empty, and the three counters) and has `_count_traffic`; Task 18 removes
   `pending`. `ComponentKind("fleet", graph=True)` is registered already and fits both.
2. **A vehicle in the retry delay of a give-up cannot make way** (Open 2). `_DISPOSITIONS` (`traffic.py:269-281`)
   maps `TRAFFIC_WAIT` to idle so that it "may be asked to make way meanwhile"; plan 1b, Task 9 refuses `send` to a
   vehicle with a queue (`vehicle_busy`), its returned mission is in the queue, and Task 10's `make_way` keeps the
   0.18.0 refusal of a vehicle that is not `IDLE` (`fleet.py:951`). In 0.18.0 a give-up made the vehicle `IDLE` and
   the idle call moved it out of the way; that is what resolved a head-on pair. As planned, the pair deadlocks again
   after each delay until `max_give_ups`, then fails the run. Decide before Task 9.
3. **Task 9's Modify list for `travel.py` is too short.** Beside `stop_node` (which needs a record of the trip in
   progress per vehicle; the executor keeps none), the executor reads `agv.battery` without a guard in `_rest_plan`,
   `_limits`, `_run_plan`, `_move` and `_end_segment`, so `battery_capacity=None` (W41) needs changes there and a
   level of 1.0 for the speed profile; `agv.move_ended` and `agv.battery_changed` declare `battery: float`
   (`events.py:193`, `:228`); `_OWN_REASONS` (`travel.py:149`) reports only `make_way` and `clear_node` as the reason
   of `agv.routed`, and the plan wants `rest`, `make_way` and `charging`.
4. **`_UNPOWERED` includes `CHARGING_WAIT`** (`agv.py:64`). Under part B that state is a vehicle with a queued
   request standing anywhere, for any time: it would stop draining idle power. Task 9 must take `CHARGING_WAIT` out
   (and update the `idle_power` docstring and `battery_level_now`).
5. **Settle passes.** A pass follows a processed event only. Probes: `at_settle` then `run()` on an empty queue
   gives no pass; with one event at 5 the only pass is at 5. So `raise_trigger` must schedule its wake-up whenever it
   is not called from inside a step, and the environment gives no way to tell (`active_process` is None in a timer
   callback of the reservation controller and in a pass). Simplest: one wake-up per instant, scheduled unless the
   round itself is running; or stage 2 adds a private flag set by `_settling_step`. Also: `run(until=event)` and
   `run(until=t)` return without a pass at the stop instant, so a test that inspects state right after them sees the
   instant's physical updates and not its decisions; and every wake-up adds a pass that counts towards
   `settle_limit`.
6. **Give-ups.** After `GAVE_UP` the vehicle is back in its travel state (the controller restored it); the
   executor's `_enter_traffic_wait` is not for the retry delay, use `transition_to(TRAFFIC_WAIT)`. Under the
   `StandardTrafficPolicy` a member whose `give_ups` reached the bound is offered nothing if its resolutions are
   also at the bound, so the end-to-end test the note asks for should expect `RunFailure(deadlock)` there.
7. **`ReservationController`** reads of a fleet: `fleet.fleet` in `register_fleet` (the plan changes it to
   `vehicles`), `parking_areas` with `.node` and `.capacity`, `charging_stations` with `.node` and `.n_slots`,
   `make_way`. `AGV._depleted` reads `fleet.traffic_controller.ledger`. `Fleet` must offer all of these.
8. **Failure handling in new processes.** Cleanup in `MissionExecutor` reads `env.failure` (ruling 6); with I1
   fixed the round cannot run after a failure. If stage 2 starts before I2 is fixed, its tests must fail runs only
   through `fail`.
9. **B1 applies to service drains too.** A phase that drains the battery to exactly 0 is legal and the next travel
   stalls; fix B1 first so that Task 9's `test_a_drain_in_a_phase_fails_the_run` and the gate test are written
   against the final rule.
10. **`EnergyAware` (Task 11)** as written charges an idle vehicle only when its level is below the energy to the
    nearest station plus the reserve; with the default `reserve=0.0` that vehicle can no longer reach the station.
    And the rest move that follows in the same round (charging, dispatch, rest) is not covered by either rule: after
    a mission that leaves just the way to the station, a rest move away from it depletes the battery. Not made by
    stage 1; it bears on the builder's default below and should be settled in Task 11's tests.

**The builder's default battery (plan 1c, Task 12).** Verified: with the default 100 the run fails with
`battery_depleted` at 159.53 after four deliveries under free flow, and at 217.36 under `ReservationController`. A
larger default is not available: the default speed profile slows with the battery level, so the capacity changes
every time the builder's tests pin (with 250 the first three deliveries are at 20.684, 20.684 and 51.710 instead of
20.976, 20.976 and 59.791), and W30 keeps those times. `battery_capacity=None` changes them too. So: keep
`agv_battery_capacity=100.0` and make the builder's default charging slot safe for its own line. The worst case
between two charging decisions is a mission from `WH_B_IN` (20 m unloaded, 20 m loaded) and then 10 m to the charger
at `N2`: 50 units. `ThresholdThenFull(threshold=0.5)` is exactly enough and `0.6` leaves 10 units for a step aside;
with either, the three pinned transfers are unchanged (the levels at the decisions are 100 and 75). Recommended:
`Controller(charging=ThresholdThenFull(threshold=0.6), dispatch=NearestIdle(), rest=StayInPlace())` as the builder's
default, the derivation in its docstring, and a test that the default system completes twenty transfers under both
controllers and charges. `EnergyAware` is not the answer until point 10 is settled.

## Open, for Davide

1. **The default speed profile slows a vehicle in proportion to its battery level** (`speed.py:150`). With no
   energy planning this means a nearly empty vehicle does not fail, it crawls: in the probe of B1 with a battery of
   25.0000001 the run fails at simulated time 625,000,019, and under a horizon it would not fail at all. B1 closes
   the exact-zero case; the crawl just above it is the model's rule. Either the default degradation stays and the
   guide says that an undersized battery shows as a slow vehicle before it shows as a failure, or the default becomes
   no degradation from 0.19.0 (the plant already sets it to 1, W52), which re-pins every time of a test that uses the
   default profile with a battery, against W30.
2. **Whether a vehicle in the retry delay of a give-up may be moved out of the way** (point 2 of the list for stage
   2). If not, `GiveUp` no longer resolves a head-on pair, and the traffic scenarios of the 0.18.0 acceptance that
   relied on it will fail the run after `max_give_ups` delays.

A push notification with both was sent on 2026-12-03.

## Not checked

- `ruff`, `ty`, the docs build, the overhead gate, the interpreters other than CPython 3.14.3, PyPy, the Studio
  unit tests and the Playwright specs were not re-run. The Studio changes were read (every new state has a shown
  state; the 0.18.0 names keep their rows).
- Whether a diagnosis or a KPI with an infinite value survives the child's channel and the store (the note lists it
  for plan 3c, Task 48).
- The documentation and skill changes were not read against the code line by line.
- The old coordinator's code paths that Task 18 deletes were read in the diff only, not exercised beyond the suite.
- Each "small battery" test was not re-run to confirm that it still reaches every event type the acceptance record
  names, except the builder test of M3.
- The probes are not in the repository; they ran from a temporary directory against `de23f46e` and, for the
  comparison, against a `git archive` copy of `07fbc29a`.
