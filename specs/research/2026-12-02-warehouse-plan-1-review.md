# Warehouse release, plan 1 (stages 1 to 3): independent review

Reviewed: commits `07fbc29a..737970b2` on `feature/warehouse` (248 files), on bigboss, 2026-12-04, by a session that
did not write the work. Read whole: the execution file, the design, the result notes of stages 2 and 3, the review of
stage 1, plan 2, and the code of the new layer (`pallet.py`, `buffer.py`, `mission.py`, `fleet.py`, `coordinator.py`,
`control.py`, `view.py`, `policies.py`, `charging.py`, `parking.py`, `traffic_policy.py`, the idle search and the
hooks of `travel.py`, the settling step of `environment.py`). Read in part: plans 1b and 1c, the acceptance record
(its evidence, gates, benchmark and decisions sections whole; its changed expectations through the sample of section
3), `reservation.py`, `agv.py`, plans 3a to 3c. Three read-only subagents compared migrated tests with their 0.18.0
originals (two) and plans 2 and 3a to 3c with the code (one); every item of theirs that this report states as a
finding was checked again by me in the files or by a probe, and the items I did not check again are marked so. The
probes are scripts outside the repository, run against this commit and, for comparison, against a `git archive` copy
of `07fbc29a`. Nothing in the repository was changed but this file.

## Verdict

**Nothing is blocking. Plan 2 may start after fixes**: the important findings I1 to I5 below, of which I1 belongs
before plan 2 because Task 26 rewrites the function it changes, and an amendment of plan 2 for the points of section
7 (as stage 3 began with an amendment of plan 1c). One point is open for Davide (I5).

The new layer does what §5.1 to §5.9 ask. I found no state of a mission, a position, a place or a vehicle that the
layer's own code reaches and cannot leave, no reservation without an owner, no command that changes something before
a check that can still fail, and no result that depends on the order of a set or of a dict keyed by identity. The
gates reproduce the stage 3 note's figures exactly. The three 1,000-world ranges reproduce the record's figures
exactly, with no violation; beside 0.18.0 on the same worlds, a third more runs meet an unresolved deadlock. The
slower benchmark has one precise cause, which is not the cost of W56, and a change that leaves every decision as it
is brings the run below 0.18.0's time.

## Findings

### Blocking (before plan 2 starts)

None.

### Important (before the release)

**I1. A vehicle that cannot leave a service node now is searched for again at every round and every second, and each
of those searches examines every node of the network.** `src/simulatte/intralogistics/policies.py:35-61`
(`_RestSlot.decide`), `:179-191` (`_off_service_node`); `coordinator.py:532-539` and `:554-559`
(`_stays_on_service_node`); `travel.py:341-395` (`standard_target`, the candidates and `passes`). This is the whole of
the large-fleet slowdown; section 5 has the measurements. Failing scenario: `benchmarks/large_fleet.py --until 3600`:
1,698 of the 3,005 idle searches of the hour find nothing, each after examining about 2,300 candidates; the hour
takes 115.7 s against about 38 s for 0.18.0.

Fix, in three parts. (a) In `standard_target`, before any router call: when the traffic controller controls
occupancy and every arc leaving the vehicle's node has a blocked item now (`view.blockers(agv, origin, target)` is
not empty for each), return None. The first claim of every candidate contains the items of its first leg
(`network.py:320-381`), so none can be admissible, and the answer of the search is unchanged. The step relies on a
claim with a blocked item never being admissible, which holds for `ReservationController`; either restrict it to the
built-in controller, as the route check is restricted to the built-in routers, or state the property in the
`TrafficView` protocol. (b) In `passes`, test the first claim first and once per distinct claim of a search. (c) Do
not repeat in `_stays_on_service_node` a search the rest slot made in the same round with nothing applied since.
Parts (a) and (b) are checked by `tests/intralogistics/idle_search_oracle.py` as it stands. They change what user
code can observe of the search (the router is not asked when (a) answers), which the docstring of `standard_target`
must then say. Do (a) and (b) now. The retry cadence of the stock rest slots (every vehicle that must move, at every
`VEHICLE_IDLE` and `PLACE_FREED` of any vehicle and at each `retry_after`) need not change for the time's sake: with
(a) a retry costs one look at the legs leaving the node. Its effect on deadlocks is another matter (I5).

**I2. A rest slot that answers `Stay` is asked again at once and answers `Stay` again, until the round fails as
`stalled`.** `coordinator.py:411-419` (`apply` of a `Stay`: "nothing changes"), `:498-515` (an applied item makes
the round call `decide` again), `control.py:324-338` (a slot is asked until it answers None or a `Wait`). `Stay` is
the decision §5.4 names for the rest slot, and it leaves no mark the view shows, so a slot without memory of its own
cannot stop. Probe: a rest slot `for agv in view.idle_vehicles(): if not view.on_service_node(agv): return Stay(agv)`
on a four-node line under free flow, one transport request: `RunFailure(stalled)`, "10001 decisions in one round at
time 6.535", at the first round in which a vehicle is idle. The stock slots never answer `Stay`, and the tests that
do answer it once or bound the round (`test_decision_round.py:530-576`, `:644`). The guide's table gives `Stay` as a
plain decision (`docs/guides/decisions.md:151`). Fix: the round keeps the vehicles a `Stay` was applied for in this
round and the view shows them (for example `View.stayed()`, or `idle_vehicles(undecided=True)`), or a `Stay` ends the
asking of the slot for that vehicle; and a test with a stateless slot.

**I3. A vehicle without a node makes every stock slot raise `RuntimeError` out of `env.run()`.** `view.py:89-96`
(`idle_vehicles` lists it), `:125-128` and `fleet.py:251-260` (`start_node` raises for it), `policies.py:221`
(`_servable` asks `view.node` of every idle vehicle). `Fleet` accepts such a vehicle (it places "every vehicle that
has a node", `fleet.py:208-215`, and its commands answer `unreachable` for it, `:548-552`). 0.18.0 skipped it
(`07fbc29a:tests/intralogistics/test_policies.py:221` and `:565`); the acceptance record maps those tests to
`test_fleet.py`, which only checks the placement (`:347`). Probe: the model of `tests/intralogistics/test_fleet.py`
with vehicles `{"ghost": None, "real": "WH_B_IN"}` and one request: `RuntimeError: ghost has no current node` under
`NearestIdle` and under `RoundRobin`, `env.failure` None. Fix: `View.idle_vehicles`, `ready_vehicles` and the rest
slots' vehicle list leave out a vehicle without a node (or `Fleet` refuses one at activation, if no model needs it);
a test per slot.

**I4. The energy of an arc no longer has a test that depends on the speed it is computed at.** The depletion function
takes the speed; `travel.py:169-176` (`estimate_arc_energy`, the estimate at the arc cap, used by `View.energy`) and
`travel.py:1252` (the drain of an arc at its average speed) pass it. The tests that pinned both went with the energy
horizon (`07fbc29a:tests/intralogistics/test_stop_requests.py:526`, `:543`, `:566`, `:398`; record line 296, W17),
which is right for the horizon and leaves the two rules the design keeps without one. Every `depletion_fn` left in
`tests/` is a constant or a function of the distance only, but one threshold on `speed > 0`
(`test_run_failures.py:295`); `test_view.py:221-245` computes its expectation by calling `estimate_arc_energy`.
Mutation, made in memory by a pytest plugin outside the repository: with the drain of an arc computed at twice
its average speed, and the estimate without the arc's speed limit and without the floor at 0, the 3,084 tests of
`tests/intralogistics` other than the random worlds, the route oracle and the safety script's test all pass. Fix:
one test of `View.energy` and one of the drain of a travelled arc with a depletion function proportional to the
speed, with a speed limit on one arc, values computed by hand. A user's depletion function that reads the speed is
what these two rules serve; nothing would notice if they changed.

**I5. On the same worlds more runs meet an unresolved deadlock than on 0.18.0, and the record does not show it.**
Section 4, "Beside 0.18.0": 24.9 % of the reservation runs of seeds 100000 to 100999 on 0.18.0, 33.1 % on the head.
The acceptance record sets the share of the thousand worlds beside no 0.18.0 figure and compares the first hundred
only (its lines 2422-2448), where the two counts are close by chance (67 and 69) and the runs are not the same
ones. Under W8 each of these is a failed replication, so for a user of `ReservationController` with
`StandardTrafficPolicy` on a dense network the share is the share of lost replications. Failing scenario: world
100001, congestion router (section 4). Measured causes: no vehicle strands any more, so more vehicles stay in
traffic, and the rest slots' retries (`policies.py:35-61`; 52 failed runs in 3,000). Not explained: among the 1,968
runs in which 0.18.0 stranded no vehicle, 70 more have an unresolved deadlock now, and the retries account for 25 of
them. Fix: record the comparison of the
three ranges with 0.18.0 in the acceptance record (per run, `traffic.deadlock` with action `unresolved` on
`07fbc29a`); separate the unexplained part with the same in-memory switches (candidates: the retry delay of W28 in
place of the re-queue at the end of the queue, the bound on give-ups counted on the mission, dispatch at the
barrier); then the share is accepted or not (Open, for Davide).

### Minor

- **M1. A model with a charging slot and no rest slot loses each vehicle at its first charge, without a failure.**
  `fleet.py:311-312` (`vehicle_charging` until the vehicle leaves the station's node), `view.py:322-323` (not idle
  meanwhile), `mission.py:338-347`. It follows from W55 and is documented (`control.py:293-296`,
  `docs/guides/decisions.md:254`). Probe: one vehicle, `Controller(charging=ThresholdThenFull(0.5),
  dispatch=NearestIdle())`, idle power 0.05: after its charge the vehicle stands on the station to the end of the
  run, a request opened later stays open, the level reads 0.0 at 5,000 and `env.failure` is None. Recommend that
  `Coordinator` refuse, at construction, a `Controller` with a charging slot and no rest slot (a joint controller
  that overrides `decides_rest` excepted), since the stock dispatch slots can never use such a vehicle again.
- **M2. A `TIMER` wakes every slot that lists `TIMER`, not only the slot that asked for it.** `control.py:269-278`;
  `policies.py:197-199` (the dispatch slots list `TIMER` and never answer a `Wait`). Each retry of the rest slot
  therefore also asks dispatch. Either deliver a `TIMER` to its subject only, or drop `TIMER` from the dispatch
  slots' triggers. Plan 3b lists `TIMER` in the plant slots' triggers (3b:181-192).
- **M3. The rule of the round on resting on a service node is narrower than W56 and §5.4 say.** `coordinator.py:
  532-539`: it is checked only for a vehicle raised `VEHICLE_IDLE` in that round, only under a controller of
  occupancy, not when the search finds no node at that instant, not when the vehicle's rest move came back at that
  instant, and not for a charged or queued vehicle (`view.idle_vehicles` leaves them out). A custom rest slot that
  never moves a vehicle whose way out was not free at the instant it became idle is not failed then or later. The
  exceptions are each reasonable and recorded as rulings; the design's sentence ("the rest slot must name a target,
  and `stay` there is an illegal decision") should be rewritten to the rule the code has, because plan 2 relies on
  the sentence (section 7, point 4).
- **M4. A give-up of a rest or make-way move that has not left its node resolves nothing, and is still offered.**
  `mission.py:350-358`, `traffic_policy.py:69-74`. The vehicle keeps its node; the same deadlock forms again at the
  next move. W63 bounds the loop at three and then fails the run, which is the right end; not offering `GiveUp` to a
  move that stands on its origin would fail the same run at the first deadlock. No action needed under W63.
- **M5. The resolutions of a travel are kept per vehicle and goal until a travel to that goal arrives.** `travel.py:
  442`, `:671`, `:1314-1321`. A mission revoked after a give-up, or a move pre-empted or given up, leaves its count;
  a later, unrelated travel of that vehicle to the same node starts from that count and, at the bound, is offered
  no reroute. As in 0.18.0; the stage 3 note lists it as deferred.
- **M6. The instant at which an idle vehicle's empty battery fails the run depends on which slot reads its route.**
  `agv.py:538-565`, called from `view.py:158`, `:286` and `fleet.py:562`. It is the lazy accounting of idle power
  (stage 1 review, M7) joined to stage 3's ruling 4. Two controllers that differ only in what they read stop at
  different instants, or one does not stop. The plant has no idle power (companion E-02, as the stage 1 review
  reads it), so plans 3 and 4 do not meet it. The cause
  would be removed by scheduling the emptying: when a vehicle with idle power comes to rest, one timeout at
  `level / idle_power`, void if the state changed. Not for this release unless a model with idle power is to be
  compared across methods.
- **M7. A direct `Fleet.assign` of a pallet with an open request raises `ValueError` when a sink removes the pallet.**
  `fleet.py:298-300` (documented), `pallet.py:499-501`. A refusal at the command (`InvalidDecision`) would keep the
  rule that a command either applies or changes nothing; today the mission runs to its drop-off and the run ends
  with an exception that is not a `RunFailure`.
- **M8. `replace_pallet` emits no event that names the mission's new pallet.** `fleet.py:405-409`. A reader of a
  trace learns a queued mission's pallet from `mission.confirmed` only; after a replacement it must pair
  `position.released` (`replaced`) with `position.reserved`. For plans 3c and 5.
- **M9. The acceptance record, where it does not say what the diff or the runs do.** Checked by running both trees:
  `test_traffic_scenarios.py::test_head_on_in_a_corridor_the_second_agv_waits_before_its_port` and
  `::test_a_vehicle_does_not_wait_on_a_roomy_port_where_a_resting_agv_holds_the_other_slot` run differently from
  0.18.0 across instants and are listed as "assertions kept" under "every scenario keeps its graph, vehicles, starts
  and times" (record lines 1050, 1056). In the first, 0.18.0 cleared B from `y1` at 73.097 and the last arrival was
  91.067; now A is moved from `y2` at 48.731, B stays on the bay and the last arrival is 72.097. In the second, W is
  now moved off `x1` at 78.097 (last arrival 88.212, now 96.067). No assertion sees it; the cause is the one the
  record gives for line 1072. Line 1750 calls `(65.0, 17.5), (147.5, 100.0)` "those of 0.18.0"; 0.18.0 had
  `(10.0, 45.0), (120.0, 100.0)` (`07fbc29a:tests/intralogistics/test_idle_power.py:312`), and the change is
  recorded at line 457.
- **M10. Tests of kept behaviours that are weaker than their 0.18.0 originals.** What a move pre-empted by a mission
  holds under `ReservationController` is no longer asserted at mission level (0.18.0:
  `07fbc29a:tests/intralogistics/test_coordinator.py:1578`, `:1883`; the tests the record names for it,
  `test_places.py:192` and `test_missions.py:715`, run under free flow; `test_idle_traffic.py:714-780` runs it under
  reservation and asserts the parking release and the next origin). The behaviour is right: my probe of that test's
  world reads `ledger.held == [F2]` and no pending claim at the interrupt in the first arc, `[END]` in the second.
  `test_idle_traffic.py:775-776` takes the first reservation and the first interrupt with `[:1]` where 0.18.0
  required exactly one. `test_two_fleets_share_a_controller` has no rest slot, so the moves off the bays with two
  fleets on one controller no longer run (recorded, line 1075). `FleetTimeSeries.fleet_utilization_ts` is pinned by
  its times and length on one scripted run (`test_collectors.py:597-599`); the seeded whole-run series of
  `test_collectors_parity.py` are gone with their fixtures.
- **M11. `ty` in the form of the pre-commit hook does not pass.** `uv run --all-extras ty check --ignore
  unresolved-import` (the hook's command, the whole project): 655 diagnostics, all under `tests/`; the same command
  on `07fbc29a` gives 443. `ty check src`, the form of CI and of the stage notes, passes. The hook cannot be
  installed as it is configured; either the hook checks `src`, or the tests are brought to pass. Older than this
  work, and larger after it.
- **M12. Three tests of `tests/execution` fail now and then under `-n auto` on CPython 3.12 and 3.13.** Section 6.
  Their files are not in this diff, and the directory passes without xdist on both.

## 1. The new layer against the design

Read as one thing, against §5.1 to §5.9 and the decisions the assignment names.

- **Pallets, positions, conservation (§5.1, W14).** A position is `free`, `reserved` or `occupied` by construction
  of its three fields; an exit reservation needs an occupied position, an entry reservation a free one. `_take` and
  `_place` change the position and the vehicle in one step and emit `position.released` before `pallet.moved`, so
  conservation holds after each event. A reservation is made only by `Fleet.assign` and `replace_pallet`, after
  every check, and ended only by its mission (`revoke`, `replace_pallet`) or by the physical event. The book of live
  pallets is a weak dictionary in insertion order. A sink's removal at the drop-off and a source's refill at the
  pick-up come after the `pallet.moved`. The one way to an exception here is M7.
- **Mission states and the confirmation (§5.3).** `assign` validates in the order its docstring gives; the first
  statement that changes anything is `origin.reserve_exit` (`fleet.py:330`), after the route checks; `Mission(...)`
  takes its id after them too. `revoke` and `replace_pallet` likewise. A check that reads the battery
  (`_reachable`, `fleet.py:562`) can fail the run instead of refusing (stage 3, ruling 4); nothing is changed
  before it. A mission given up returns to `confirmed` with both reservations, and its delay is told apart from a
  later one by identity (`mission.py:172-178`, `:790-800`). Every state has a way out: `confirmed` by start, revoke
  or (queued behind a charge that never gets a place) a slot's `Revoke`; the retry delay by its timer; `leaving` by
  its phase.
- **Fleet commands (W25, W47, W48, W61).** Each of the five validates completely. `send` is never applied to a
  moving vehicle; `assign` and `charge` are, and the work starts at the node `stop_node` predicted. I followed
  pre-emption before the move's process ran, during a claim wait and on an arc, a revoke of the pending mission, a
  charge after a pending mission, a grant from a station's queue during a move, and a make-way move inside a retry
  delay ending before and after the delay: each ends in a state the round or a timer leaves. An event subscriber
  cannot call a command (the bus refuses an emit inside a subscriber), so the only calls from inside a vehicle's
  own process are the `MissionRules` hooks.
- **The decision round (§5.5, W27, W35).** Triggers are kept in a dict in raising order; a trigger raised while the
  round runs joins it, and one raised after it wakes another pass. The view is live and each answer is applied
  before the next question, so a decision is validated on the state the previous one left; a slot that computes
  several answers at once gets `invalid_decision` for a stale one. Vehicles are taken in id order everywhere
  (`view.py:83-87`, `coordinator.py:534`, `:540`). `Wait(until=)` lands on its instant exactly (the two-step timeout
  of `coordinator.py:584-590`), one pending per slot, the earliest. Both caps are hard. Findings: I2, M2, M3.
- **Services in phases (W46).** Lock, state, `holder.service`, base time, `before`, the timeout, the physical event,
  `after`, `leave`, lock released, in that order (`mission.py:804-850`); a phase of duration 0 schedules nothing.
- **Places and the station queue (§5.2, W48).** Parking: reserved at the decision, taken on arrival, freed at the
  departure, given back when the move ends elsewhere or is pre-empted. Station: reserved or queued at the decision,
  the place held until the vehicle leaves the node, the oldest request granted at that instant. Finding: M1.
- **W63.** The count is per vehicle, raised by a move that gives up, reset by a move that arrives and by a mission
  that concludes (`mission.py:609-610`, `:751`), and read through the travel host's `give_ups`. Remark: M4.
- **The view (§5.4).** No query changes a model object. Three of them fail the run for an emptied battery (M6). It
  sorts the vehicles at every call.
- **The stock slots.** They answer only decisions the fleet accepts, with two exceptions: I3, and a destination
  whose holder was retired while its request is open (`holder_retired`, not checked by `_servable`). They do not ask
  a holder's `check_reachable` (section 7).

**Order of sets and dicts.** Every set in the new modules is used for membership or is sorted before it is iterated
(`coordinator.py:680`, `policies.py:104-109`). Dicts keyed by vehicles are iterated in insertion order or sorted by
id.

## 2. The defects stage 3 fixed, and the rulings

The fixes of stage 3 in `src/` (17 commits) fall in five groups.

| Group | Commits | Fix of the cause? |
|---|---|---|
| Rest moves against make-way moves and give-ups | `dde21dcb` (a rest move that gives up is not sent again at the same instant), `7de6fc5c`, `11ae8dc2` (no rest where the vehicle made way from), `08cfe5b2` (no move to where decided work cannot be reached), `0418a6a4` (W63) | Each closes one loop with one guard. The cause is common and stands: see below |
| An emptied battery under a router by time | `7446ed5f`, `41fa134f`, `b44fb3ba` | Three rounds for one rule; the rule holds, at the price of M6 |
| Router output and its checks | `d55932b1`, `bc689cb4`, `530b055d`, `39d79852` | Yes |
| Places and pallets | `0481366a`, `ffe85025`, `37b0fe7d` | Yes |
| KPIs and idle accounting | `be826127`, `ccccf18e`, `cb197d94` | Not reviewed (`metrics.py` is outside what I read) |

**The deeper fault.** In 0.18.0 one object moved an idle vehicle: the coordinator cleared a service node once, at the
end of a mission, and made way when the controller asked, with one memory of the chain. Now two parts move it and
neither knows the other: the rest slot at the barrier, which W56 and stage 2's ruling 23 make try again while the
vehicle stands on a service node, and the traffic controller's make-way during a travel. What they share was added
one defect at a time: the same-instant guards (`View.move_returned`, `Coordinator._returned`), the chain
(`View.made_way_from`), `reaches_next`, the bound of W63. The state of "the moves of an idle vehicle" is in three
objects (`Coordinator._chains`, `_making_way`, `_returned`; the executor's `ended` and `give_ups`; the travel
executor's `_resolutions`). Five fixes of stage 3 and three rulings of stage 2 (23, 26, 28) are in this one place,
and I1 is its cost in time.

Plans 2 and 3 will meet it again: every position of a staging area, every access node and junction, every rack
aisle node and every dock node is a service node, so most vehicles end a mission where they must move, behind a
lane zone that admits one vehicle. Expect new loops between rest moves, make-way moves and the hold-back wait at a
row. Recommendations: plan 2's lane stress (Task 27, Step 4) draws a rest slot and `StandardTrafficPolicy` in
every world and counts, per run, the rest and make-way moves that end where they started and the `Wait` answers of
the rest slot, so that a loop shows as a number before it shows as `stalled`; and the amendment of plan 2 says that
a vehicle left in a row is not failed by the round when its way out is not admissible at that instant (M3). I do not
recommend a redesign now: the guards hold on 18,000 random runs.

**Rulings that amend a design rule.** Stage 2: 23 (the rest slots move a charged vehicle and retry) is sound in
itself; its retries are what I1 measures in time, and they cost 52 failed runs in 3,000 (section 4). 26 (W62)
follows from the absence of an energy budget. Stage 3: 1 (the Python reader refuses a 0.18.0 trace with a
warehouse) is a compatibility choice with a stated cost; 2 (`move_returned`) and 3 (the chain) are the guards above;
4 (the emptied battery) is M6; 6 (`pallet.moved` at the end of a service) agrees with §5.1 and W46 and changes the
instant of the pallet's change of hands, not a mission's times. None is wrong. Rulings 2, 3 and 23 together change
what W56 means (M3).

## 3. The migration

**Sample.** The six traffic modules (`test_idle_traffic.py`, `test_traffic_termination.py`, `test_deadlock.py`,
`test_stop_requests.py`, `test_traffic_scenarios.py`, `test_wait_route_state.py`), because they hold the behaviours
the fleet rework could change without meaning to and lost the most functions (96 to 66, 23 to 15, 94 to 80, 38 to
15, 28 to 28, 23 to 18); the five travel and motion modules (`test_travel.py`, `test_motion.py`,
`test_travel_motion.py`, `test_turning.py`, `test_routing.py`), because W30 allows them no changed time; and the
rewritten `test_coordinator.py` with the deleted `test_policies.py`, `test_integration.py`, `test_order.py`,
`test_warehouse.py` and `test_collectors_parity.py`, group by group, because a rewrite can drop a behaviour without
a deleted name to show it. Method, of the two reading agents: every test function compared by its literals,
assertions and decorators, the diff of each changed function read, and three traffic modules run on both trees with
a recorder of arrivals, routes, waits and deadlocks (129 same-named cases: 114 with identical arrivals; of the 15
others, 7 recorded, 6 the examples rewritten on buffers, 2 not recorded, M9). What this section states I checked in
the files, and M9 by running the two tests on both trees myself.

**Result.** The record's claim holds for what it claims: in the sample every deleted test is named with a cause,
and every changed literal of a kept test is listed. No expected time of a travel, motion or routing test changed.
No skip, xfail, tolerance or narrowed parametrization was added. Where a mission-level time is now pinned and was an
inequality before, the new test is stronger (`test_fleet.py:229`, `:307`, `test_coordinator.py:131`).

It does not hold beyond that in three ways. Two scenario runs changed across instants with no assertion to show it
(M9). Two rules the design keeps lost their only tests (I4), and one behaviour of 0.18.0 that its tests pinned now
raises (I3). And some kept expectations are kept by the test rather than by the library, which the record says in
each case: raw travels of `traffic_support.world()` give up by a test-side `may_give_up` (record lines 647-649,
869-879), so `test_travel.py:524` and two tests of `test_wait_route_state.py` assert the helper; the "loaded" stop
tests of `test_motion.py` and `test_stop_requests.py` carry no pallet and start from the test's own timeout (lines
713, 733); `test_a_gate_that_would_complete_a_cycle_is_waived` keeps its times because two vehicles swapped names
(line 1071), which is a change across instants for the model as it was; and
`test_a_charge_beyond_the_battery_fails_the_run` keeps its failure by a threshold of 0.15 instead of 0.2 (line
1637). Weaker tests: M10.

Reported by the reading agents and not checked again by me: the record's counts "18 tests" (lines 217, 342; 17 are
named) and "20 tests" (line 330; 19 functions); in `test_a_travel_between_standing_blockers_is_rerouted_at_most_
max_resolutions_times` every time moved by one review period per reroute and the stuck report at the bound is no
longer checked (line 315 records the changed assertion); `test_a_deadlock_give_up_frees_the_way_before_the_order_is_
offered_again` lost a zero-length wait within one instant.

## 4. The traffic evidence

**Re-run.** The three ranges on `737970b2`, bigboss, 10 worker processes, each exit 0:

| | `--first 100000` | `--first 2000000` | `--first 9930000` |
|---|---|---|---|
| runs, events | 6,000, 7,689,344 | 6,000, 7,679,078 | 6,000, 6,572,315 |
| raised, not returned in 120 s, queue not empty, violations | 0, 0, 0, 0 | 0, 0, 0, 0 | 0, 0, 0, 0 |
| failed `deadlock`, `battery_depleted`, `stalled`, `invalid_decision` | 993, 18 (undersized), 0, 0 | 975, 0, 0, 0 | 1,404, 0, 0, 0 |
| reservation runs: reached the end, waits, resolved deadlocks, stuck waits | 1,998; 109,030; 32,776; 4,958 | 2,025; 111,144; 32,768; 5,025 | 1,596; 84,308; 24,136; 5,225 |

Every figure equals the record's "After W63" tables. The hundred worlds from 100000: exit 0, 69 `deadlock`, 18
`battery_depleted`, and the record's 10,797 waits and 3,168 resolved deadlocks.

**What the monitor checks.** All 62 kinds of violation of 0.18.0's monitor are still in `random_worlds.py`
(compared by their messages), and four are new: the pallet invariants, state durations that do not sum to the time
observed, an event after `run.failed`, and a deadlock of a failure that the monitor's own reduction does not find.
The failure instant is closed by `Monitor.at_failure` (stage 1 review, I5).

**Beside 0.18.0.** The same 3,000 reservation runs (seeds 100000 to 100999, the three routers) were made on a
`git archive` copy of `07fbc29a` and on the head, with a script outside the repository that counts the traffic
events of each run's record. Neither side shows a violation; the head's totals are those of `layout_safety.py`
above.

| Per reservation run, over 3,000 runs | 0.18.0 | head |
|---|---|---|
| traffic waits | 33.0 (99,048) | 36.3 (109,030) |
| stuck waits | 2.15 | 1.65 |
| deadlocks resolved | 11.2 (33,610) | 10.9 (32,776) |
| of which by step aside, by reroute, by give-up | 7.19, 2.68, 1.33 | 6.70, 3.45, 0.78 |
| reroutes at a review | 0.52 | 0.40 |
| make-way moves | 5.38 | 5.27 |
| moves off a service node (0.18.0, `clear_node`); rest moves (head, trips to park included) | 3.93 | 8.92 |
| arcs travelled | 188 | 225 |
| runs in which a vehicle strands | 1,032 | none (W17); 9 `battery_depleted`, the undersized worlds |
| **runs with an unresolved deadlock** | **748 (24.9 %)**, and the run goes on | **993 (33.1 %)**, and the run ends as failed |

Of the head's 993 failed runs, 530 are runs in which 0.18.0 also reported an unresolved deadlock and 463 are not; 218
runs that had one on 0.18.0 complete now. A failed run stops at a median of 42 % of the simulated time of its 0.18.0
run. In the first hundred worlds the counts are 67 and 69, with 43 runs in both, which is why the gate on the hundred
shows no change (at stage 1, under the old coordinator, 63 of 64 were in both). Two causes can be measured. 0.18.0
stranded a vehicle in a third of these runs, which takes it out of traffic; among the 1,968 runs in which it stranded
none, 580 (29.5 %) had an unresolved deadlock on 0.18.0 and 650 (33.0 %) fail now, 418 in both. And with the stock rest
slots changed in memory to move a vehicle off a service node once, when it is raised idle, as 0.18.0 cleared a node once
(a charged vehicle on its station still retried), 941 runs fail (31.4 %), 625 of them among the 1,968: the retries of
stage 2's ruling 23 cost 52 failed runs in 3,000. Example: world 100001 under the congestion router runs 607 s on 0.18.0
with seven deadlocks, all resolved by a step aside, and no stranding; on the head it fails with `deadlock` at 211.56
after three rest moves, and completes with the rest moves made once. The rest of the difference I did not separate (I5).

**The claims.** Safety stands: no body, holding, ledger or replay violation in 18,000 runs under a monitor that
lost no check. The liveness claim, as the record restates it, stands on this evidence: every run returned, with
every open wait reported or with a typed failure whose deadlock the monitor confirmed, and none stalled. What does
not stand is the property the traffic design's acceptance had and W8 replaced: "congestion never fails an order".
A third of the reservation runs end as failed runs, all of them `deadlock`: 993 and 975 of 3,000 in the first two
ranges (33.1 % and 32.5 %, all under `StandardTrafficPolicy`) and 1,404 of 3,000 in the third, where the record's
split before W63 was 31.8 % under `StandardTrafficPolicy` and 87.4 % under `WaitOnly` (I did not split my run). On
the same thousand worlds 0.18.0 reported an unresolved deadlock in a quarter of the runs and went on. So the new
layer does not only end the runs that 0.18.0 let go on: it meets an unresolved deadlock in 8 points more of them,
and nearly half of its failures are in runs where 0.18.0 had none (I5). The evidence is also thinner where it
matters most: a run stops at its first unresolved deadlock, so the traffic after one, which 0.18.0's runs still
exercised, is not observed. A user of the generic layer on a dense network should expect `RunFailure(deadlock)` as
an ordinary outcome of `ReservationController`, and the guide should give the share.

## 5. The large-fleet benchmark

**Cause.** A failed idle search costs about four times a successful one, and the new layer repeats the failed ones.
Measured on the benchmark's world (seed 1, the first 1,800 simulated seconds), with a wrapper that records each
call of `travel.standard_target`, on both trees:

| Searches for a rest move off a service node | 0.18.0 (`_clear_service_node`) | head (`_off_service_node`, `_stays_on_service_node`) |
|---|---|---|
| vehicle and node pairs searched for | 433 | 443 |
| of which the first search finds nothing | 62 | 65 |
| searches repeated for the same vehicle on the same node | 35 | 850 |
| searches that find nothing, candidates each examines | 69, about 2,300 | 833, about 2,300 |
| time in searches that find a node (median 1 candidate examined) | 8.7 s | 8.5 s |
| time in searches that find nothing | 6.0 s | 64.0 s |
| wall time of the 1,800 s (with the wrapper, machine not quiet) | 32.4 s | 87.4 s |

The first searches are the same on both layers. A search finds nothing when the vehicle stands on a bay, a spur of
one node, and the leg onto its root is not admissible now: every candidate's route starts with that leg, and the
search routes about 2,300 candidates and then runs `_check_route` and three checks of the view on each before the
admissibility of the first claim, the last check of `passes`, refuses it. 0.18.0 searched once, at the end of the
mission, and left the vehicle where it was. The new layer searches again for every vehicle that must move each time
the rest slot is asked, which is at every `VEHICLE_IDLE` and `PLACE_FREED` of any vehicle and one `retry_after` (1 s)
after each failure while any vehicle makes progress (one vehicle on one bay was searched for 63 times in 28 s), and
the coordinator's stay check repeats the search at the end of the round (68 of the 833). Over the first simulated
hour: 3,005 searches, 1,698 of them finding nothing, 3,896,781 route checks, the record's profile.

**Defect or cost of W56.** A defect of the new layer's implementation, not the cost of the rule. W56 changes which
nodes are service nodes; in this world they are the 48 bays and the 6 stations, as in 0.18.0. The retries come from
stage 2's ruling 23, and they are affordable in themselves; what makes them expensive is a failure path of the
search that 0.18.0 already had and paid 69 times in half an hour.

**Fix, measured.** Two changes to `standard_target` were tried by replacing the function in memory (a probe, no
file of the repository changed), on the first simulated hour, alone on the machine:

| | wall time of the hour | route checks | fingerprint at 3,600 s |
|---|---|---|---|
| head as it is | 115.7 s (119.2 s in an earlier run) | 3,896,781 | `5dc26b2974ef5d8d` |
| the first claim tested first, once per distinct claim (I1 b) | 62.7 s (63.5 s) | 4,957 | the same |
| None at once when every first leg has a blocked item (I1 a) | 30.8 s | 5,004 | the same |
| 0.18.0 (acceptance record, same machine) | 38.3 s | | |

The searches (3,005), their answers (1,698 None) and the missions concluded (1,003) are equal in all three. With (a)
the eight-hour run would take about 250 s (eight times the hour; the record shows no trend over the hours) against
304.9 s for 0.18.0 and the 600 s target; I did not run the eight hours.

**Where it belongs.** Now, in the fix session before plan 2: it is local to `travel.standard_target`, it changes no
result (the oracle of the idle search checks every call of the suite; the fingerprint above is equal), and plan 2's Task
26 rewrites the router calls of the same function. Racks and staging areas make the retries more frequent, not the
search dearer: with almost every node a service node the candidates are the few nodes left, but nearly every mission
ends on a node the vehicle must leave, often behind a lane zone, so the stock rest slots will be asked for more vehicles
more often. With (a) a retry costs one look at the legs leaving the node. Changing the retry cadence changes results, so
it is not a matter of speed: it is the question of I5. Part (c) of I1 and M2 can wait for a profile of plan 3's SR-01.

## 6. Gates

All on `737970b2`, bigboss (Apple M4 Pro, 12 cores). Logs in `/tmp/simwh-review/` on bigboss (not kept).

| Gate | Command | Outcome |
|---|---|---|
| Suite with coverage, CPython 3.14.3 | `uv run --all-extras pytest -n auto -p no:cacheprovider` | pass: `7205 passed, 1 skipped, 36 warnings in 153.95s`, `Required test coverage of 99% reached. Total coverage: 99.34%` |
| Suite with coverage, CPython 3.15.2 | the same with `--python 3.15`, its own environment | pass: `7205 passed, 1 skipped, 36 warnings in 166.08s`, `Total coverage: 99.34%` |
| Suite, CPython 3.12.8 | the same with `--python 3.12 --no-cov` | first run `1 failed, 7204 passed, 1 skipped`; second run `7205 passed, 1 skipped, 44 warnings in 173.41s` |
| Suite, CPython 3.13.9 | the same with `--python 3.13 --no-cov` | first run `1 failed, 7204 passed, 1 skipped`; second run `2 failed, 7203 passed, 1 skipped`; `tests/execution` without xdist passes |
| Lint | `ruff check src tests benchmarks examples`; `ruff format --check src tests benchmarks examples docs` | `All checks passed!`; `490 files already formatted` |
| Types, CI's form | `ty check src` | `All checks passed!` |
| Types, the hook's form | `ty check --ignore unresolved-import` | fails: `Found 655 diagnostics` (M11; 443 on `07fbc29a`) |
| Overhead | the "Mode none" step of the CI `bench` job, `--warmup 1 --repeat 5 --processes 3`, head the worktree's environment | pass: against released 0.12.0 -27.4 % (u90), -23.8 % (u95), limit +5.0 %; against the stripped copy +7.1 %, +7.8 %, limit +12.5 % |
| Safety, 100 worlds | `benchmarks/layout_safety.py --worlds 100 --first 100000` | exit 0; section 4 |
| Safety, three ranges | `--worlds 1000 --first 100000`, `2000000`, `9930000` | exit 0 each; section 4 |

The failures on 3.12 and 3.13 are three tests of `tests/execution`, in files this diff does not touch:
`test_ssh_transport.py::test_bootstrap_failures_on_uv_slots_are_classified_with_the_remote_stderr`, its case
`runtime-missing-failed-runtime_missing-not staged` (`KeyError: 'stderr'`; 3.12 first run, 3.13 second run),
`test_replay.py::test_kpi_replication_replayed_at_full_is_verified` (3.13 first run) and
`test_replay.py::test_no_compatible_worker_and_uncommitted_requests_fail_before_scheduling` (`RuntimeError: Every
compatible slot is busy`; 3.13 second run). Alone, the first passes three times out of three on 3.12 and
`test_replay.py` three times out of three on 3.13. `pytest tests/execution --no-cov` without xdist passes on both: `858
passed, 1 skipped in 245.73s` on 3.13 and `in 249.73s` on 3.12. They fail under the load of twelve workers, as the stage
2 note says of `test_replay.py`; CI runs these lanes serially. No test of the new layer failed on any interpreter.

The overhead gate ran right after the safety runs (load average 10.1 at its start, falling; 4.5 at its end); its
figures agree with the stage 3 note's within a point.

## 7. For plan 2, and for plans 3a to 3c

### Plan 2 (`plans/2026-12-02-warehouse-2-components.md`), before it starts

Signatures it consumes that the code has as written: the `Holder` interface, `Service`, `Phase`, `LiftSpeeds`,
`AGVType.lift`, the `Position` interface, `create_pallet`, `remove_pallet`, `register_rules`,
`Trigger.TRUCK_ARRIVED`, `ComponentKind` with `outline`, `TravelHost.lane_nodes`, `head` and `travel(tail=)` (stubs
that raise `NotImplementedError`), `PalletInvariants`, `FullReplay`. Tasks 21, 29 and 30 were built by plan 1.
What is wrong or missing:

1. **Task 22: the bundle's version comes from the layers, not from the targets.** `layout/bundle.py:24` (`_VERSIONS =
   ("1.0", "1.1")`), `:568-571` (`_version`), `:269` and `:607` (the network records chosen by `"1.1"`), and `:791` (a
   saved bundle whose `schema_version` differs from `_version` of its layers reads as changed, so a bundle made 1.2 by a
   target always would). `layout/auto.py:149` indexes `AUTO_ALGORITHMS` by a bool, so a third name needs the function
   rewritten. The task's file list names `bundle.py` without these, and `identity.py` normalizes a target's `size` by
   path, which the saved `outline` points need too.
2. **Task 24: a rack "at node `R`" with position ids `R/0` cannot be named `R`.** Entity ids and node ids share one
   namespace: `LayoutError: network node id collision with existing entity: 'R'` (probe with a buffer). Name the
   rack apart from its node and change the ids of the tests.
3. **Task 26: `departed(agv, node)` does not say where the vehicle goes.** `travel.py:1206` passes the node left.
   "`departed` from an access node to its junction clears the record" cannot be told from a departure into the
   row. Add the next node to the protocol (`TravelHost.departed`, `MissionRules.departed`, which plan 3b also
   reads) or keep the direction in the executor's record.
4. **Task 26 and Review Focus 1: the stay rule no longer fails the run in every case.** Plan 2 expects "the
   standard search must find a node outside by the side it entered, so that the stay rule of plan 1 fails the
   run". The rule fails a run only when the search finds a node at the instant the vehicle becomes idle (M3). A
   vehicle in a row whose way out is not admissible then stays, legally; the stock slots retry, a custom slot may
   never. Decide whether a row held by a vehicle with no mission is to be caught some other way (a count in the
   lane monitor), and restate the test.
5. **Task 26: the router calls it must route through `lane_route` are more than it lists.** `fleet.py:566`
   (`_reachable`, shared by `assign`, `replace_pallet`, `send` and `charge`), `travel.py:361` (the idle search),
   `travel.py:932-948` (the travel, a reroute, a step aside), `view.py:293`, and `mission.py:423`
   (`MissionExecutor.reaches_next`, new in stage 3, used by make-way and by the rest search). Also:
   `MissionExecutor._travel` returns `ARRIVED` before the travel executor sees a tail when the vehicle is on the
   goal (`mission.py:585`); and `View.standard_target` now takes `parking=` and leaves out the nodes of
   `View.made_way_from`.
6. **Task 26: "the stock slots use the composed legs unchanged" does not hold for dispatch.** `policies.py:212`
   calls `view.first_free(request.destination)` without the vehicle, and no slot asks the origin's
   `check_reachable`; `Fleet.assign` then refuses (`lane_blocked`, `lane_conflict`, `no_lift`) and the round fails
   the run as `invalid_decision`. Either `_servable` asks both checks, or the plan says that the stock dispatch
   slots are not for holders with these rules (Task 31's example writes its own).
7. **Task 27: `LaneMonitor(Monitor)` cannot extend plan 1's monitor as it is.** `Monitor.__init__` takes a
   `BuiltWorld` and reads its `WorldSpec` throughout, with `reference_graph(spec)` for the geometry
   (`tests/intralogistics/random_worlds.py:1388` on). A lane world has neither. Give lane worlds a spec the monitor
   can read, or split the monitor's part that needs none.
8. **Task 28: the truck's speeds.** "`v_max` of the type's `speed_profile.limits`" exists only for a
   `KinematicProfile` (`speed.py:116-125`); say what a profile without limits does. The level `limits` takes is a
   share of the capacity, 1.0 without a battery (W41). `depart()` "changing nothing" needs a check of open
   transport requests first: `remove_pallet` refuses such a pallet (`pallet.py:499-501`) after earlier pallets
   were removed. A recorded `inside` is set through `Holder._begin_service` and `_end_service` with `deltas=`
   (`pallet.py:384-424`), which the plan does not name; the same for a rack's `serving`.
9. **Names.** Once a kind is registered, a name of the form `<kind>-<n>` is refused (`entities.py:337-346`:
   `buffer-1` is refused today, `stand-1` and `truck-1` pass only until plan 2 defines the kinds). Plan 3a names
   its components `stand-<i>`, `rack-<k>`, `dock-<g>` (3a:810-813) and plan 3b its trucks `truck-<sequence>`
   (3b:473).
10. **Gates.** "With the failure counts of plan 1's record" means, for the hundred worlds from 100000 after W63: 69
    `deadlock`, 18 `battery_depleted`, 10,797 waits, 3,168 resolved deadlocks. The floors of Task 13 are met at 103
    worlds, not 100.
11. **New since the plan was written, for its authors:** `View.move_returned` and `View.made_way_from`; a route
    query about a vehicle with an emptied battery fails the run; `Fleet.service_nodes` is computed once at
    activation from the live entities that define `service_nodes()` (a `Dock` covers its trucks, as the plan
    says); `register_rules` rebinds `control.RULES`, so read it as `control.RULES`; a per-fleet dispatch needs a
    joint controller, since `Controller` has three slots; `ChargingStation.request` takes no `until`.
12. **I1 first.** Task 26 changes the search I1 changes.

### Plans 3a to 3c

- **3a, Task 37: node and zone ids with `/` are refused.** `<f>/<j>`, `W<k>/<v>`, `SA<g>.<a>/<r>.<c>`,
  `lane:SA<g>.<a>/<r>` (3a:628-638): a node id is checked as an entity name (`layout/layout.py:513`,
  `entities.py:340`) and a zone becomes an entity named by its id (`traffic_entities.py:82`). Probe:
  `Node("A/0")` gives `LayoutError: invalid entity name 'A/0': must be non-empty without '/' or NUL` at
  `prepare()`. The scheme needs another separator, in 3a, in AC-49 and wherever plan 5 reads the ids.
- **3a, Task 38:** the reserved names of point 9; no constructor takes a vehicle's starting level (the builder sets
  `agv.battery.level` before activation, as `benchmarks/large_fleet.py:305` does); `ReservationController` is
  keyword-only.
- **3b:** `Coordinator` builds its `View` itself (`coordinator.py:187`) and has no way to be given a `PlantView`: a
  hook is needed in plan 1's class, or the plant assigns the private field. `before_round` runs only at an instant
  with a raised trigger. A slot that lists `TIMER` is asked at every slot's timer (M2). `check_assign` runs after
  `compatible` (`fleet.py:308-326`), so a vehicle the type's `compatible` refuses gets `incompatible`, never
  `wrong_fleet`. `replace_pallet` checks its routes from the vehicle's start node (stage 2 note). I2 and I3 apply
  to the plant's slots as to any.
- **3c:** the traffic counters are `deadlocks_resolved` and `deadlocks_unresolved`, not `deadlocks`;
  `observed_duration` after a failure is `stopped_at` less the warm-up; `mission.started_at` is overwritten at a
  restart and a revocation emits no `mission.state_changed` (stage 2 note); M8.

## Open, for Davide

1. **The share of runs that end in an unresolved deadlock (I5).** On the same thousand random worlds it rose from
   24.9 % of the reservation runs (0.18.0, where the run went on) to 33.1 % (now a failed run). Either the share is
   accepted as the behaviour of the new layer and recorded, or its unexplained part is investigated before the
   release; and, separately, whether the rest slots keep retrying a move off a service node (stage 2's ruling 23),
   which costs 52 of those runs in 3,000. A push notification was sent on 2026-12-04.

Two fixes above choose between alternatives he may want to see, without needing a ruling: how a slot learns that a
`Stay` was applied (I2), and whether a controller with charging and no rest slot is refused (M1). The acceptance
record's 55 decisions awaiting his confirmation and its 2 open ones are unchanged by this review.

## Not checked

- The Studio workspace: no TypeScript test, browser spec or baseline was run or read. The docs build, the docs' run
  blocks, the PyPy lane and the overhead gate on PyPy were not run.
- The eight-hour benchmark was not re-run; the first simulated hour was, and it gives the record's counts.
- `metrics.py` (`FleetKPIs`, `TrafficKPIs`, `FleetTimeSeries`) was not reviewed beyond its names; `layout/` and
  `experiments/` were read only where plans 2 and 3c touch them. `reservation.py`, `network.py`, the motion and
  the routing code were read where the new layer calls them, not as a whole: they are 0.18.0's but for the changes
  of stage 1, which its review covered.
- Plan 1a, the stage 1 result note, plans 4 and 5, the companion document and the guides were not read. Plans 3a
  to 3c were read only for what they take from plans 1 and 2.
- The comparison with 0.18.0 of section 4 covers the range from 100000 only, and the reservation runs only.
- The acceptance record's "Changed expectations" outside the sample: the tests of vehicles, stations, layout,
  collectors, events, entities, builders and examples (Tasks 12, 15, 16), the fingerprints and the fixtures.
- The two changes of I1 were measured on the benchmark's world for one simulated hour under the default router.
  Their equivalence is argued from the claim's construction and shown there by the equal fingerprint; they were not
  run through the suite or its oracle.
- Mutation of the code was done in memory by a pytest plugin outside the repository, for I4 only.
