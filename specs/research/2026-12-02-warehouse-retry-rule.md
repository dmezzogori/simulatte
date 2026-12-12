Probe scripts of this analysis were in `/tmp/sim-s4r/probe/` on bigboss and were not kept; the report below is unchanged.

# The retry rule of the stock rest slots (W66): analysis and recommendation

## Recommendation to Davide

1. For 0.19.0: take the rest decision once, when a vehicle ends a mission or a charge, as in 0.18.0; ask a vehicle that
   must move and has no way out again when another vehicle releases what blocks it, and at no other time (R3 below).
2. It has no timer and no test of progress, and removes what was behind I1, D1, the W66 case and a new case (section 3).
3. Outcomes do not choose: failed runs and missions are within 1 % across four rules in 3,919 runs; nine rows held under each.
4. Do not wait for plan 3's profile: with `NearestParking` and a place per vehicle the retry never runs (400 runs, all equal).
5. It moves 19 of 5,206 tests (12 test the retry itself), 28 % of the random worlds' fingerprints and the large-fleet
   fingerprint; no plant result, example or trace fixture.
6. If you want no new code before the release: keep today's rule, record section 3 as a limit, drop W66's two options.
7. Not 0.18.0's single decision alone: under `WaitOnly` it leaves a vehicle on a service node for good (section 3).

## Method

On bigboss, 2026-12-05, in a detached worktree at `a8015033`. Every rule was switched in memory, in the worker
processes (`/tmp/sim-s4r/probe/rules.py`); nothing in the repository was changed. Batches: `lanebatch.py` (the random
lane worlds of `tests/intralogistics/lane_worlds.py` with the stage's `LaneMonitor`, both policies, bounded by
1,000,000 SimPy steps and 600 s per run), `rwbatch.py` (the reservation runs of `tests/intralogistics/random_worlds.py`
under its monitor, three routers, 120 s per run; a world that draws `WaitOnly` is also run under the standard
policy), `lfrule.py` (`benchmarks/large_fleet.py`, the first simulated hour). No run raised, timed out or went past
its bound under any rule, and no monitor reported a violation.

## 1. The rule as the code has it

`policies.py:24-61` (`_RestSlot`, shared by `StayInPlace` and `NearestParking`), `:135-210`, `:305-355`;
`coordinator.py:520-593`; `mission.py:626-644`.

**When the slot is asked.** In every round in which a `VEHICLE_IDLE` or a `PLACE_FREED` was raised, whoever its
subject is, and in the round of its own timer. `VEHICLE_IDLE` is raised when a mission concludes with an empty queue,
when a rest or make-way move ends, when a charge ends, when a charge request is queued at a full station, when a
charge's travel gives up, and when a revoke leaves a vehicle with nothing. `PLACE_FREED` is raised when a parking
place is left or its reservation given back, and when a charged vehicle leaves its station. The slot is asked again in
the same round after each `Send` it gets applied.

**Which vehicles it looks at, each time it is asked.** In fleet order then id order, every vehicle at rest (nothing in
progress, not in a retry delay, no queued mission unless its charge request is queued) that either was raised
`VEHICLE_IDLE` in this round, or must move, raised or not. A vehicle must move when it has charged and still stands
on its station's node (under any controller), or stands on a service node under a controller of occupancy; that
includes a vehicle queued at a full station.

**What it answers.** The first of those vehicles for which a move exists gets `Send(..., "rest")`. `StayInPlace` moves
only a vehicle that must move, to the node of the standard search (`view.standard_target`, which needs the first
claim of the way to be admissible now). `NearestParking` sends any of them to the nearest parking area with a place
and a route, whether or not the way is free now, and falls back to the standard search only when no area has a place
and a route.

**The retry.** When a vehicle that must move got no move, the slot answers `Wait(now + retry_after)` (1 s by default,
one pending retry per slot) if `_progressing` holds, else None. `_progressing`: some vehicle is busy and in neither
`TRAFFIC_WAIT` nor `OPERATIONAL_WAIT`, or is ready (W66 in part). After None nothing asks again until the next
`VEHICLE_IDLE` or `PLACE_FREED` of any vehicle.

**The special cases added to it, in the order they came.**

| Case | Where | Why it was added |
|---|---|---|
| A vehicle whose rest move ended at this instant on the node it started from is skipped at this instant, and counts as stuck | `policies.py:52-54`, `View.move_returned` | stage 3: sent again at once, a move given up at its first claim ended the same way without end |
| No rest target on a node the vehicle made way from in its current chain | `view.py:189-191`, `policies.py:341-348` | stage 3: sent back, it was asked to make way again |
| No target from which a vehicle with decided work cannot reach that work | `view.py:193-197` | stage 3 |
| The give-ups of rest and make-way moves count against `max_give_ups` | W63 | stage 3: 94 rest moves given up in one deadlock until the battery ran out |
| A vehicle queued at a full station is only moved off a service node, never to park | W62 | stage 2 |
| The idle search answers None at once when every leg leaving the node is blocked | `travel.py:359-360` | review of plan 1, I1: each retry examined about 2,300 candidates |
| `NearestParking` does not park again a vehicle that may stay and has just made way | `policies.py:334-335`, `View.move_ended` | D1: a livelock that never returned |
| A vehicle in a retry delay, of a mission or of a charge, is not at rest and is left alone | `policies.py:135-140` | D2's follow-up: a move then spent energy no rule budgets |
| A ready vehicle counts as progressing | `policies.py:182-183` | W66 in part: seed 9940056 |
| The round fails a vehicle raised idle and left on a service node it could leave, unless its rest move returned at this instant | `coordinator.py:535-562` | W56 as the round checks it (M3) |

Ten cases around a rule of three sentences. Seven of them guard the two things ruling 23 added to 0.18.0: a rest
decision after every move, and a retry by polling.

## 2. The failure modes it has shown

- **Cost (I1).** Fixed in the search, not in the rule: the retries are still made. In the first hour of the
  large-fleet benchmark the slot is asked 5,471 times, answers `Wait` 1,317 times and makes 3,005 idle searches, of
  which 1,698 find nothing. In the random worlds it answers `Wait` 31 times per run on average (72,856 in 2,319 runs).
- **A livelock with make-way moves (D1).** Guarded.
- **More runs with an unresolved deadlock under the standard policy.** 98 of 8,199 in the deadlock-share report. On
  the present head my switch gives 15 of 2,100 (the same direction and size: 0.7 points against 1.2).
- **The W66 case.** Guarded: with no corridor through a row, the stress no longer shows it.
- **The delayed-vehicle gap** (W66's open half). I do not think it can be reached with the built-in parts. A retry
  delay exists only under a policy that offers give-ups, which is `StandardTrafficPolicy`, and that policy also asks an
  idle vehicle to make way as soon as it blocks a wait, which moves the vehicle the slot forgot. Under `WaitOnly`
  there is no give-up and no delay. The stress agrees: no episode in a retry delay in 8,000 runs of the stage and
  1,200 of mine. It is reachable by a user's traffic policy that gives up and answers `StayIdle()`.

## 3. A failure mode I constructed

`/tmp/sim-s4r/probe/retrycase.py`. The W66 fix covers a vehicle that is ready in the round in which the stuck vehicle
is asked. The same thing one round later is not covered: a vehicle that frees the way because it is given work in a
round that no `VEHICLE_IDLE` or `PLACE_FREED` raised.

Lane world of one row, `loop` aisles, `WaitOnly`, `StayInPlace`, `NearestIdle`. `C-0` stands on `SNK`, the sink's
node, and `C-1` on `EB`, the only way out of `SNK`. `B-0` drops a pallet in the row at about 8 and goes to rest; the
rounds of its `VEHICLE_IDLE` ask the rest slot, which finds no way out for `C-0` and answers `Wait` five times while
`B-0` moves, then None. At 30 a request asks for a pallet of the source at the sink. `C-1`, the nearest idle vehicle,
takes it and leaves `EB`. From then on `C-0`'s way is free, and nobody asks: the round at 30 was raised by
`REQUEST_OPENED`, and `C-1`'s mission cannot conclude, because its last leg needs `SNK`.

| Rule | `WaitOnly` | `StandardTrafficPolicy` |
|---|---|---|
| the code as it is | `C-0` on `SNK` to the end, `C-1` waiting on `SB` to the end, 0 pallets delivered | delivered (a make-way request moves `C-0`) |
| 0.18.0's single decision | the same, 0 delivered | delivered |
| asked again at the release (R2, R3) | `C-0` asked at 30 as `C-1` leaves `EB`, moves off; 1 delivered | delivered |

The run does not fail: it stands to its horizon with one stuck wait. It needs a quiet system, a service node whose
only way out another vehicle rests on, `WaitOnly` and `StayInPlace`. With `NearestParking` and a place to go to it
does not occur, because the vehicle is sent whether or not the way is free and waits in traffic like any travel.

Others I can name and did not build: a long service (a truck being loaded) keeps `_progressing` true, so a vehicle
whose search fails for a reason other than a blocked first leg is searched for in full once a second for the whole
service, which is I1's cost again without I1's shortcut; and any custom rest slot that does not copy the retry holds
its row or its sink, which the guide already says.

## 4. The alternatives

| | Rule | In one sentence |
|---|---|---|
| R0 | the code at `a8015033` | asked at every `VEHICLE_IDLE` and `PLACE_FREED`, looks at every vehicle that must move each time, polls once a second while something progresses |
| R1 | 0.18.0 | one decision per vehicle at the `VEHICLE_IDLE` that ends a mission or a charge; none after a move; no retry |
| R2 | release-driven retry | R0's decisions at a vehicle's own `VEHICLE_IDLE`; a vehicle that must move and has no target is asked again only when another vehicle releases a traffic resource, or a place is freed |
| R3 | R1 with R2's retry | R1 for a vehicle that may stay; a vehicle that must move is decided when it comes to rest and asked again as in R2 |

How the release is told, in R2 and R3: when the slot finds no move for a vehicle that must move, it keeps the vehicle
with the resources that block it. If every leg leaving its node has a blocked item (the case in which the idle search
answers at once), those are the resources; otherwise any release counts. When the reservation controller frees
resources of another vehicle (`HoldingsLedger.drop`, and the end of a both-directions state), the coordinator raises
a trigger for each kept vehicle that the release concerns, and only the rest slot listens to it. With no vehicle kept
the hook costs one test. The round's end-of-round check on a service node is unchanged for R2 and R3; for R1 it is
not applied to a vehicle whose `VEHICLE_IDLE` ends a move, which 0.18.0 left where it stopped.

I also prepared R0 with a delayed vehicle counted as progressing (one of W66's two options) and did not run it: by
section 2 its case is not reachable in these worlds.

### 4.1 The lane stress (600 worlds from 9940000, both policies, `StayInPlace`, no parking area)

| | R0 | R1 | R2 | R3 |
|---|---|---|---|---|
| `WaitOnly`: failed `deadlock`, of 600 | 367 | 367 | 367 | 367 |
| `WaitOnly`: missions concluded | 15,891 | 15,814 | 15,942 | 15,942 |
| `WaitOnly`: rows held over 60 s without a mission (to the end of the run) | 9 (8) | 9 (8) | 9 (8) | 9 (8) |
| `WaitOnly`: vehicles idle on a service node at the end with a way out free | 0 | 3 | 0 | 0 |
| `WaitOnly`: stuck waits | 2,951 | 2,885 | 2,959 | 2,959 |
| standard: failed `deadlock`, of 600 | 115 | 114 | 114 | 114 |
| standard: missions concluded | 37,649 | 37,693 | 37,710 | 37,710 |
| standard: rows held over 60 s | 0 | 0 | 0 | 0 |
| standard: vehicles idle on a service node at the end with a way out free | 0 | 1 | 0 | 0 |
| rest slot `Wait` answers / vehicles asked again at a release | 955 / 0 | 0 / 0 | 0 / 210 | 0 / 210 |
| runs that differ from R0's, of 1,200 | | 63 | 36 | 36 |
| runs that did not end, raised or showed a violation | 0 | 0 | 0 | 0 |

R2 and R3 are the same runs here: `StayInPlace` takes no decision for a vehicle that may stay. The nine rows held are
the same nine seeds under R0, R2 and R3, and eight of them with one other under R1. Under R0, in eight of the nine
the holder is a drop-off vehicle on its rest move, in `TRAFFIC_WAIT` on its access node for its junction, where a
through vehicle waits on its own move for the aisle ahead; the ninth left after 71 s. None is a vehicle the slot
did not move.

### 4.2 The lane worlds with a parking area per fleet and `NearestParking` (200 worlds, both policies)

The plant's rest configuration: a place for every vehicle. All four rules: 128 `WaitOnly` and 24 standard runs failed
`deadlock`, 7,245 and 14,774 missions, no row held over 60 s, no vehicle left on a service node, no `Wait`, no
vehicle asked again. **No run of the 400 differs between any two rules.** The slot always has an area to send the
vehicle to, so the search that can fail is never made. Plan 4's legality argument says the same of a valid plant
("never falls back", 4:668-670).

### 4.3 The random worlds (reservation runs; 400 worlds from 100000 and 300 from 9930000)

| | R0 | R1 | R2 | R3 |
|---|---|---|---|---|
| standard policy, 2,100 runs: failed `deadlock` | 634 | 619 | 641 | 637 |
| the same, runs that gained / lost a deadlock against R0 | | 65 / 80 | 14 / 7 | 20 / 17 |
| standard policy: missions concluded | 28,981 | 29,174 | 28,886 | 28,909 |
| standard policy: stuck waits | 3,497 | 3,282 | 3,544 | 3,574 |
| `WaitOnly`, 219 runs: failed `deadlock` | 194 | 192 | 193 | 193 |
| `WaitOnly`: missions concluded | 661 | 706 | 663 | 665 |
| `battery_depleted` (the undersized worlds) | 9 | 9 | 9 | 9 |
| rest slot `Wait` answers / vehicles asked again at a release | 72,856 / 0 | 0 / 0 | 0 / 25,568 | 0 / 25,597 |
| runs whose fingerprint differs from R0's, of 2,319 | | 1,068 | 574 | 641 |
| runs that did not return, raised or showed a violation | 0 | 0 | 0 | 0 |

Read as the deadlock-share report reads such counts (a net is an effect when it is well above the square root of the
flips): R1's 15 fewer against 145 flips is weak and in the direction that report measured (98 in 8,199); R2's and
R3's differences from R0 (7 and 3 more, against 21 and 37 flips) are not effects by that measure. Missions differ by less than 1 %
under the standard policy. Under `WaitOnly` R1 concludes 7 % more missions in 219 runs of which nine in ten deadlock;
I would not build on that.

### 4.4 The large fleet (first simulated hour, 100 vehicles)

| | R0 | R1 | R2 and R3 (the same run) |
|---|---|---|---|
| idle searches / of which find nothing | 3,005 / 1,698 | 1,444 / 320 | 1,685 / 448 |
| rest slot asked / `Wait` answers / asked again at a release | 5,471 / 1,317 / 0 | 4,435 / 0 / 0 | 4,929 / 0 / 156 |
| orders completed | 1,003 | 1,003 | 1,006 |
| traffic waits / stuck waits / make-way moves | 2,625 / 1 / 323 | 2,470 / 8 / 246 | 2,634 / 2 / 253 |
| wall time, one run each, nothing else of mine running | 32.3 s | 28.7 s | 31.4 s |
| of which in the idle searches | 17.8 s | 14.9 s | 16.8 s |
| fingerprint at 3,600 s | `57a290ff...` | `fddc8ac9...` | `42659935...` |

The fingerprint moves under every alternative. The time is dominated by the searches that find a node (about half
the run under R0), which each rule makes; the rules differ in the ones that find nothing.

## 5. Judgement

**The outcomes do not choose.** Where the rule acts at all, the four rules are within noise of one another on failed
runs and missions, and the rows held are not the rule's doing. Where it matters most for what comes next, the plant,
the rule does not act. So the question is which rule is right to carry, and which will stop producing a defect per
stage.

**R0** is a correct idea reached by approximation. The condition under which the answer for a stuck vehicle can change
is that something blocking it is released. R0 does not observe that; it polls while it believes something is moving
and listens to two triggers that often coincide with a release. Every defect in section 2 is one of the two errors
of an approximation: asking when nothing changed (I1, the `Wait` counts), or not asking when something did (W66, the
delayed vehicle, section 3). And the rest decision after every move, the other half of ruling 23, is what D1 and the
extra deadlocks came from. It holds today on everything I ran, and it is in the tree and pinned.

**R1** is the simplest and the one with the fewest deadlocked runs under the standard policy, where make-way moves a
vehicle when it is in the way, which is how 0.18.0 was meant to work. Under `WaitOnly` nothing moves a vehicle that
was blocked at its one decision: it gives up what W56 and ruling 23 were for. Measured small (3 vehicles in 600 lane
runs), certain in section 3.

**R3** keeps R1's single decision, so a vehicle that made way stays where it went and D1's loop cannot form, and
replaces the polling with the condition itself, so the three cases of "not asked when something changed" cannot
occur for a blocked way and the `Wait` answers disappear. Of the ten special cases of section 1 it makes two
unnecessary (the ready vehicle, D1's guard), removes the timer and the test of progress they hang on, and leaves
the others as they are. Its
cost is a hook from the reservation controller to the coordinator and a set of kept vehicles; a custom traffic
controller that controls occupancy would have to give the same notice, or its stuck vehicles are asked again only at
a freed place (to be said in the guide). It is new code in the part of the layer that has needed the most fixes, and
my evidence for it is an in-memory prototype over 3,919 runs and one large-fleet hour, not an implementation with
tests.

**R2** differs from R3 only by re-deciding rest after a move for a vehicle that may stay. That is the half of ruling
23 that cost the deadlocks, and nothing measured speaks for it.

**Recommendation: R3 for 0.19.0**, written and tested in a fix session of its own before the release, any time: plan 3
does not depend on it. If Davide prefers to add nothing now, R0 as it stands is acceptable for the release with
section 3 recorded as a limit; I would then still close W66 without its two options.

## 6. What R3 would move among pinned results

- The random worlds: 641 of 2,319 reservation runs change their fingerprint (28 %), so the pinned worlds of
  `test_random_worlds.py` and the three evidence ranges' figures move; failure counts within a few runs.
- The lane stress: 36 of 1,200 runs (3 %); the pinned seed 9940056 does not move (`test_lane_worlds.py` passes).
- The large-fleet fingerprint, from the first hour.
- The tests of the retry itself (`test_stock_slots.py`: the `Wait` answers, `retry_after`, the three W66 tests), by
  design.
- The suite under the switch (`tests/intralogistics`, `tests/layout`, the trace fixtures, the map frames and
  `test_invariance.py`, 5,206 tests, a pytest plugin outside the repository): 19 fail. Twelve test the retry itself
  (11 in `test_stock_slots.py`, and `test_lane_routes.py::test_a_row_held_by_a_vehicle_with_no_mission_is_not_failed_by_the_round`,
  which expects the `Wait`). Seven are pinned results: `test_random_worlds.py` (the pinned runs of worlds 88 and 182,
  one replacement-hole run, and the event count of world 9930742, which still returns at quiescence without a
  failure or a violation, with 2,035 events for 1,952), `test_invariance.py` (the reservation digest across hash
  seeds) and two counts of `test_layout_safety.py`. The examples' printed lines, the trace fixtures and the map
  frames do not move. For comparison R1 fails 50 (32 in `test_random_worlds.py`).
- Nothing in a model whose rest slot always has a parking place: the parking variant's 400 runs are unchanged, and so
  are the plant's reference runs when they exist.

## 7. Not done

- R3 is a prototype by replacement of functions, with "any release" as its fallback when no single blocked leg explains
  the search's answer. A real implementation should say what a custom controller owes the coordinator, and decide
  whether the fallback is worth keeping.
- The random-world range from 2000000, and the worlds beyond the first 400 and 300 of the two ranges run.
- R0 with a delayed vehicle counted, and the variant that listens to `VEHICLE_READY`.
- A rule in which a vehicle that must move is always sent and waits in traffic for its way, as `NearestParking`
  already does when it has a place. It would need no retry at all. I did not prototype it: it changes where
  `StayInPlace` rests a vehicle, not only when it is asked.
- No run with batteries and charging under the alternatives beyond what the random worlds draw.
