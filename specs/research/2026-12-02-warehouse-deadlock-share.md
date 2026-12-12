Probe scripts of this report were in `/tmp/simwh-dl/` on bigboss and were not kept.

# Warehouse release, plan 1: the share of runs with an unresolved deadlock, beside 0.18.0

## Recommendation to Davide

1. Accept the share and record the comparison: the rise is not a regression of the fleet layer. 0.18.0 has an unresolved
   deadlock in 2,013 of 8,199 reservation runs (24.6 %), the head in 2,672 (32.6 %), and 0.18.0 run on the worlds as
   the migration built them in 2,740 (33.4 %). The worlds changed: batteries that no longer strand, one bay per order.
2. Fix one defect before plan 2 (section 4, D1): world 9930742 under the standard policy never returns, because
   `NearestParking` sends back to a parking area each vehicle that made way out of it. A small change ends it and
   moves 6 pinned tests. The evidence missed it: that world drew `WaitOnly`.
3. Your ruling, not urgent: whether the rest decision is taken once per mission, as in 0.18.0. Stage 2's ruling 23
   costs 98 deadlocked runs in 8,199 and is behind the review's I1 and behind D1. I would keep it with the fix of D1
   and decide on plan 3's first profile. A charge's travel that cannot give up (D2) is small and can wait for the
   release.

## Method

Investigation of finding I5 of `specs/research/2026-12-02-warehouse-plan-1-review.md`, on bigboss, 2026-12-04, by the
session that wrote that review. Head: `90242def` in a detached worktree (the code of `737970b2`); 0.18.0: a
`git archive` copy of `07fbc29a`. Nothing in the repository was changed. Every switch below was made in memory, in the
worker processes, by scripts outside the repository (`/tmp/simwh-dl/` on bigboss, not kept: `runs.py`, the switches
`b_*.py` and `h_*.py`, `trace.py`). No subagent was used: the batches ran as processes of this session.

Correction to the review: it said the rest slots' retries cost 52 failed runs in 3,000. That was one range. Over the
three ranges the same switch gives 52, 6 and 2 (60 in 8,199).

## 1. The paired table

A run has an unresolved deadlock when it emits `traffic.deadlock` with action `unresolved`: on 0.18.0 the run goes on,
on the head it ends there as `RunFailure(deadlock)`. Runs are paired by world, router and controller. 1,000 worlds per
range, six runs each; no run raised and none showed a monitor violation on either side.

**Free flow**, every range, every router: 0 of 3,000 on 0.18.0 and 0 of 3,000 on the head (the controller reports no
deadlock). 0.18.0 strands a vehicle in 803, 747 and 735 of those runs; the head has 9 `battery_depleted`, the
undersized worlds.

**`ReservationController`:**

| Range, policy on the head | Router | Runs | 0.18.0 | Head | Both | Only 0.18.0 | Only head | Neither |
|---|---|---|---|---|---|---|---|---|
| 100000, standard | all | 3,000 | 748 (24.9 %) | 993 (33.1 %) | 530 | 218 | 463 | 1,789 |
| | shortest | 1,000 | 269 | 348 | 194 | 75 | 154 | 577 |
| | fastest | 1,000 | 270 | 363 | 195 | 75 | 168 | 562 |
| | congestion | 1,000 | 209 | 282 | 141 | 68 | 141 | 650 |
| 2000000, standard | all | 3,000 | 735 (24.5 %) | 975 (32.5 %) | 523 | 212 | 452 | 1,813 |
| | shortest | 1,000 | 272 | 333 | 191 | 81 | 142 | 586 |
| | fastest | 1,000 | 266 | 363 | 193 | 73 | 170 | 564 |
| | congestion | 1,000 | 197 | 279 | 139 | 58 | 140 | 663 |
| 9930000, standard | all | 2,199 | 530 (24.1 %) | 704 (32.0 %) | 366 | 164 | 338 | 1,331 |
| | shortest | 733 | 200 | 246 | 136 | 64 | 110 | 423 |
| | fastest | 733 | 206 | 260 | 141 | 65 | 119 | 408 |
| | congestion | 733 | 124 | 198 | 89 | 35 | 109 | 500 |
| 9930000, `WaitOnly` | all | 801 | 231 (28.8 %) | 700 (87.4 %) | 212 | 19 | 488 | 82 |
| | shortest | 267 | 83 | 240 | 77 | 6 | 163 | 21 |
| | fastest | 267 | 85 | 239 | 79 | 6 | 160 | 22 |
| | congestion | 267 | 63 | 221 | 56 | 7 | 165 | 39 |
| **all three, standard** | all | **8,199** | **2,013 (24.6 %)** | **2,672 (32.6 %)** | 1,419 | 594 | 1,253 | 4,933 |

0.18.0 has one traffic policy, so the `WaitOnly` rows compare two policies: under `WaitOnly` every deadlock is
unresolved by design. With `StandardTrafficPolicy` forced on those 801 runs the head has 291 (36.3 %) and one run that
does not return (section 4, D1). The 46.8 % of the third range is `WaitOnly` drawn in a quarter of its worlds.

Worlds with at least one such reservation run: 354, 354 and 371 on 0.18.0; 449, 446 and 561 on the head.

The runs are not the same runs: 1,253 of the head's 2,672 are in runs where 0.18.0 had none, and 594 runs that had one
on 0.18.0 have none now. Every digest changed in this release, and a change of one decision moves a run to another
trajectory. So a cause cannot be read off a pair of runs. It is measured below by switching one thing and counting
over all runs; the flips each switch causes in both directions are given, because a switch that should not matter
still moves tens of runs.

## 2. Where the rise comes from

The rise to explain is 659 runs: 2,013 to 2,672 of the 8,199 reservation runs under the standard policy.

### 2.1 Four differences of the worlds, switched on 0.18.0

The migration (plan 1c, Task 13) kept the draws of `world_spec` and changed how a world is built from them. Each
difference was given to 0.18.0, alone and together:

| Switch on 0.18.0 | 100000 | 2000000 | 9930000 standard | Sum | Flips (new, gone) |
|---|---|---|---|---|---|
| none (0.18.0 as it was) | 748 | 735 | 530 | 2,013 | |
| the head's batteries (`battery_mapping`: capacity and threshold 0.7) | 908 (+160) | 900 (+165) | 639 (+109) | 2,447 (**+434**) | 529, 95 |
| the first bay only for every order | 777 (+29) | 799 (+64) | not run | +93 in 6,000 | 549, 456 |
| the head's disturbances (a cancellation of a pending order only; no interruption) | 761 (+13) | 748 (+13) | not run | +26 in 6,000 | 138, 112 |
| service nodes cleared in every world | 743 (-5) | 747 (+12) | not run | +7 in 6,000 | 32, 25 |
| batteries, disturbances and clearing | 908 | 911 | 636 | 2,455 (+442) | 664, 222 |
| **all four** | 987 (+239) | 1,018 (+283) | 735 (+205) | **2,740 (+727)** | 1,170, 443 |
| the head | 993 | 975 | 704 | 2,672 (+659) | |

**Batteries: 434 of the 659.** Half the worlds draw a battery of 1 to 5 grid spans. On 0.18.0 a vehicle of such a
world strands, in 1,032, 987 and 985 of the 3,000 reservation runs of each range, and a stranded vehicle is out of
traffic for the rest of the run. With W17 an empty battery fails the run, so Task 13 mapped those batteries to a
capacity under which no vehicle depletes. In the worlds with a low battery 0.18.0 has an unresolved deadlock in 19.5 %
of the runs (821 of 4,200) and, with the head's batteries, in 29.9 % (1,255); in the worlds with an ample battery, where
the switch changes nothing, in 29.8 % (1,192 of 3,999). The head has 32.2 % and 33.0 %.

Traced: world 100134, shortest router, three vehicles, drawn capacity 37.6. On 0.18.0 vehicles `agv-a`, `agv-d` and
`agv-g` deadlock at 93.2, 104.8, 118.1 and 134.7, each time resolved by a step aside; at 168.2 `agv-a` strands on `s03`
(`no_reachable_charger`), its order fails `battery_stranded` at 170.7, and the run ends at 486.2 with no unresolved
deadlock. With the head's capacity (805.0) `agv-a` does not strand; the same three deadlock again at 154.8 and 163.9
(step aside of `agv-a` from `s03` to `s04` and back) and at 172.96, where `agv-a` has used its eight resolutions for
that goal and no attempt is left: unresolved. The stranding at 168.2 took the vehicle out of the cycle 4.8 s before
its resolutions ran out.

**One bay per order: 93 in 6,000 alone, and most of what is left after the batteries together with them.** Every
warehouse of these worlds has one or two input bays and one to four output bays. 0.18.0 took, for each vehicle, the
bay of least route cost (`best_bay`). A buffer has one node, and the migrated worlds serve every order from the first
output bay of its origin to the first input bay of its destination (`random_worlds._buffers`), with a buffer left on
each other bay as a service node. Traffic that 0.18.0 spread over a warehouse's bays now meets at one.

Traced: world 100452, shortest router, three vehicles, ample battery, no disturbance. Warehouse `W0` has the input
bay `c06` and the output bays `c06`, `g2_3`, `s14`. On 0.18.0 the vehicles pick up from `W0` at `s14` (routes of
`agv-f` at 316.96 and `agv-c` at 324.26); two deadlocks at 318.96 and 346.99 are resolved by a reroute; the run ends at
912.6. With the first bay only, pick-ups and drop-offs of `W0` are both at `c06`: at 353.74 `agv-c`, loaded and leaving
`c06`, and `agv-f`, loaded and bound for `c06`, face each other on `c05`-`c06` with `agv-b` behind; `agv-b` is
rerouted, and the pair has no reroute and no step aside: unresolved.

**Disturbances and clearing: within what any change moves.** 0.18.0 cancelled or interrupted a started mission; the
new layer has no command for either (§5.3), so the worlds apply only a cancellation of a request or of a mission not
started. Traced: world 100202, congestion router. On 0.18.0 the interruption drawn at 217.9 stops `agv-b` at 224.27
(`breakdown`), its order goes back to pending and is dispatched again, and the run ends at 619.4 with no unresolved
deadlock; without the interruption the run takes another course and reports one at 438.7. The net over 6,000 runs is
+26 with 138 runs gaining one and 112 losing one. 0.18.0 left 15 % of the worlds without clearing of service nodes;
the head always clears (W56): +7 with 57 flips.

### 2.2 Six rules of the layer, switched on the head

| Switch on the head (towards 0.18.0) | 100000 | 2000000 | 9930000 standard | Sum | Flips (new, gone) |
|---|---|---|---|---|---|
| none (the head) | 993 | 975 | 704 | 2,672 | |
| a move off a service node tried once, when the vehicle is raised idle (no retry) | 941 (-52) | 969 (-6) | 702 (-2) | 2,612 (-60) | 217, 277 |
| the rest decision once, at the end of a mission or a charge (not after a move, no retry) | 941 (-52) | 941 (-34) | 692 (-12) | 2,574 (**-98**) | 290, 388 |
| a mission given up is revoked and asked again as a new request (0.18.0's re-queue, for W28) | 974 (-19) | 968 (-7) | not run | -26 in 6,000 | 68, 94 |
| a charge's travel may give up | 990 (-3) | 974 (-1) | not run | -4 in 6,000 | 1, 5 |
| the give-ups of moves not counted (no W63) | 994 (+1) | 971 (-4) | not run | -3 in 6,000 | 6, 9 |
| the round run inside the event that raises a request or a vehicle trigger (no barrier) | 994 (+1) | 974 (-1) | not run | 0 in 6,000 | 14, 14 |
| retry, re-queue, charge and W63 together | 924 (-69) | 961 (-14) | 691 (-13) | 2,576 (-96) | 270, 366 |
| **all six** (the rest decision once, re-queue, charge, W63, no barrier) | 903 (-90) | 932 (-43) | 673 (-31) | **2,508 (-164)** | 308, 472 |

**The rest decision (stage 2's ruling 23): 98 runs.** 0.18.0 decided where a vehicle rests once, at the end of a
mission. The stock rest slots are asked at every `VEHICLE_IDLE`, which includes the end of a make-way move and of a
rest move, and they retry a vehicle that must move. Each rest move is a travel, and a travel can wait and be a member
of a deadlock. The head routes 26,766 rest moves in the 3,000 runs of the first range and 22,724 with the switch.

Traced: world 100462, shortest router, four vehicles, `NearestParking`. `agv-b` concludes its mission at 348.2 and is
sent to rest; at 348.8 it is asked to make way and moves to `g2_0`; when it arrives at 367.38, idle and not on a parking
node, it is sent to rest again at once, towards `g0_0`. That move waits on `c03` behind `agv-g` from 377.3 (reported
stuck at 403.2). At 421.76 `agv-c`, starting a mission, needs what `agv-b` holds and `agv-b` waits on the corridor
`agv-c` is in: after a step aside of `agv-d`, the pair `agv-b`, `agv-c` has no reroute and no step aside, and the run
fails. 0.18.0 ends this world at 646.4 with no unresolved deadlock; there a vehicle that made way stays where it went.

**W28: 26 runs in 6,000.** On the head a mission given up stays with its vehicle and starts again after the delay.
The travel's resolutions are counted per vehicle and goal and are not reset by a give-up, so after the first give-up
every later deadlock of that mission spends a give-up at once, and the fourth finds the vehicle at both bounds. On
0.18.0 the order went back to the end of the pending queue and any idle vehicle could take it, with its own count of
resolutions. Among the first unresolved deadlocks of the runs, an unloaded mission at both bounds is a member in 120
of 0.18.0's 2,013 and in 470 of the head's 2,672.

Traced: world 100385, fastest router, three vehicles. `mission-16` of `agv-a` (to `s09`) steps aside eight times, then
gives up at 601.77, 622.52 and 632.64, starting again on `agv-a` at 613.77, 623.52 and 644.64. At 653.51 it deadlocks
with `agv-b`: `agv-a` is at eight resolutions and three give-ups and is offered nothing; `agv-b`'s reroute and step
aside fail; the run fails. With the re-queue the run ends at 730.6.

**A charge's travel: 4 runs in 6,000.** Section 4, D2. Traced: world 100019, congestion router. `agv-f`, on its way to
station `C0` on `s14`, steps aside for `agv-a` eight times, the last at 505.85; at 513.60 the policy offers it
`GiveUp`, the host refuses, and the run fails. With the switch it gives up at 513.60, is moved out of the way to
`c05`, goes on to the station at 519.2 and charges from 525.3; the run ends at 834.9.

**W63: none.** Three runs lose their deadlock without it and others gain one; and without it world 100381 under the
congestion router is `battery_depleted` at 2,729 again, the livelock W63 was ruled for. A move at both bounds is a
member of 38 of the head's 2,672 first unresolved deadlocks.

**The barrier: none.** 14 runs each way.

### 2.3 The accounting

| | Runs with an unresolved deadlock, of 8,199 |
|---|---|
| 0.18.0 | 2,013 |
| 0.18.0 on the head's worlds (the four switches of 2.1) | 2,740 (+727) |
| the head | 2,672 (-68 from the line above) |
| the head with the six rules of 2.2 set as in 0.18.0 | 2,508 (-164 from the head) |

By battery draw, runs with one over runs: low battery 821 / 4,200 on 0.18.0, 1,355 on 0.18.0 with the head's worlds,
1,353 on the head, 1,252 with the six switches; ample battery 1,192 / 3,999, then 1,385, 1,319 and 1,256.

So the 659 are the worlds (+727) less what the layer does better than 0.18.0 on equal worlds (-68). Inside the layer,
its rules that differ from 0.18.0 add 164 runs, nearly all of them the rest decision and W28.

## 3. What remains unexplained

**Of the rise: nothing.** The four differences of the worlds give 0.18.0 more runs with an unresolved deadlock (2,740)
than the head has (2,672).

**In the other direction: 232 runs.** With its six rules set as in 0.18.0 the head has 2,508, which is 232 fewer than
0.18.0 on the same worlds (103 runs in the low-battery worlds, 129 in the ample ones). I did not isolate what the new
layer does better. Candidates I can name and did not switch: the step aside that leaves out a
node with no route back to its goal (`d55932b1`), make-way of a vehicle in its retry delay or queued for a station
(W61, W48), the stricter end of a make-way chain, and the switches themselves, which are emulations of 0.18.0's
behaviour and not its code (the re-queue and the single rest decision most of all). A count of 232 between two code
bases cannot be told from the sum of such differences; what the numbers support is that the layer is not worse than
0.18.0 on equal worlds.

**How much a number here is worth.** A switch that should change nothing on average (the barrier, W63, clearing)
moves 15 to 57 runs with a net of 0 to 7; the disturbances move 250 with a net of 26. I read a net as an effect when
it is well above the square root of the flips: the batteries (434 against 25), the bays (93 against 32), the rest
decision (98 against 26), all four world switches. The re-queue (26 against 13) is at the edge; the charge, W63 and the
barrier are not effects in the count.

## 4. Defects and rules

### Defects

**D1. A livelock of `NearestParking` with make-way moves: the run never returns.** New, found here; important, before
plan 2. World 9930742, fastest router, `ReservationController` with `StandardTrafficPolicy`, the stock slots
(`src/simulatte/intralogistics/policies.py:300-322`, `NearestParking._move`; `coordinator.py:540-552`, the end of the
round). Three vehicles, `agv-a`, `agv-b`, `agv-d`, of length 6.0 on blocks of 4.5, and the parking area `P1`
(capacity 2) on `g0_2`; the last order is opened at 557. From then on, with a period of 13.5 s and for ever:

```
2941.499 decision.applied  rest: Send(agv-a, P1)          agv-a is idle beside the area after a make-way move
2946.033 parking.entered   P1 agv-d                       the vehicle sent before it arrives
2947.735 wait_started      agv-a at g0_2, blockers agv-b, agv-d
2947.735 routed make_way   agv-b ; routed make_way agv-d  the two idle blockers move; agv-d leaves P1 (parking.left)
2953.058 wait_ended        agv-a granted
2953.971 decision.applied  rest: Send(agv-b, P1)          agv-b, idle where it made way to, is sent back
2959.294 parking.entered   P1 agv-a
2960.207 wait_started      agv-b at g0_2, blockers agv-d, agv-a ... and so on
```

Each vehicle that makes way ends its chain at once (idle where it blocks no wait, off a service node), is raised
`VEHICLE_IDLE`, and the rest slot sends it to the nearest area with a place, the one it just left; arriving, it
displaces the next. No deadlock, no give-up, no failure: W63 does not see it, `settle_limit` does not (time advances),
and with an ample battery nothing ends it. 0.18.0 ends this world at quiescence (1,828 events): it took no rest
decision after a make-way move. The evidence of plan 1 did not meet it because this world drew `WaitOnly`, under
which no vehicle makes way; in the 8,199 runs under the standard policy no run failed to return.

Fix (measured in memory): in `NearestParking._move`, a vehicle that became idle at this instant at the end of a
make-way move and may stay where it stands is not sent to a parking area (the executor's record has the purpose and
the time of the last move; the view would need a query for it, as `move_returned` is one). With it world 9930742 ends
at quiescence (1,952 events); over the three ranges the runs with an unresolved deadlock go from 993, 975 and 704 to
991, 973 and 701 (about 50 runs change outcome per range, in both directions); and the 3,000 reservation runs of the
third range under the standard policy all return (995 deadlocks, as before). Pinned results that move: 6 of the
4,782 tests of `tests/intralogistics`, `tests/layout` and `tests/core/test_trace_fixtures.py`
(`test_invariance.py::test_digest_is_stable_across_hash_seeds_in_fresh_processes[reservation]`,
`test_random_worlds.py::test_a_world_reproduces_its_pinned_run[182]`,
`::test_a_move_to_park_given_up_back_into_its_retry_delay_ends_the_travel[2000040-...]`,
`::test_a_victim_staged_in_the_round_before_an_unresolved_one_does_not_move[100059-...]`,
`test_layout_safety.py::test_clean_runs_exit_zero_and_are_counted`,
`test_stock_slots.py::test_a_rest_move_given_up_in_a_head_on_wait_is_not_sent_again_at_that_instant`), and the figures
of the three evidence ranges. A test of world 9930742 under the standard policy belongs with the fix. The same loop is
open to any rest slot that parks a vehicle at every `VEHICLE_IDLE`; the guide should say so.

**D2. A charge's travel cannot give up.** `mission.py:350-358` (`may_give_up` answers False for the activity
`charge`). The design lets an unloaded vehicle give up a travel when the policy says so (§5.3, §5.7); the exclusion of
a charge's travel is plan 1b's (Task 9), and 0.18.0 let a charging travel after a mission give up
(`07fbc29a:src/simulatte/intralogistics/fleet.py:913-926`: "a travel with no order ... always may"). A charge travel
is a member of 37 of the head's 2,672 first unresolved deadlocks, at the bound on resolutions with `GiveUp` attempted
and refused. Scenario: world 100019, congestion router (2.2). Fix, as switched: the travel gives up, the vehicle keeps
its reserved place and stands in `CHARGING_WAIT` where it stopped, where it may be made way as a vehicle queued at a
full station is, and it goes on with its charge after the policy's delay or at the end of a move made meanwhile; the
give-ups of a charge count against `max_give_ups`. Net effect 4 runs in 6,000. Pinned results that move: 4 tests
(`test_traffic_termination.py::test_a_charging_travel_after_the_mission_does_not_give_up` and
`test_missions.py::test_a_travel_with_a_pallet_on_board_may_not_give_up`, which pin the refusal; two pinned worlds of
`test_random_worlds.py`, 100059 and 100381). Small; before the release, not before plan 2.

**D3. The evidence, not the code.** The acceptance record sets the head's share beside no 0.18.0 figure, and the
`WaitOnly` worlds of the third range are run under `WaitOnly` only. Add the table of section 1, the accounting of 2.3
and a run of the third range under the standard policy in every world.

### Rules Davide chose, with what the alternatives would cost

- **W8 and W17 (an empty battery fails the run; no stranding), with Task 13's battery mapping: 434 runs.** Nothing to
  change. The alternative, worlds whose vehicles deplete, was removed on purpose after the stage 1 review. The record
  should say that 0.18.0's lower share in these worlds was traffic thinned by stranded vehicles.
- **One node per buffer, and the migrated worlds' first bay (W12, W23): the rest of the 727.** The layer has no
  aggregate warehouse that picks a bay. A model that wants 0.18.0's spread opens its requests towards the holder a
  slot chooses, or writes a dispatch slot that ranks the bays; the random worlds could do the first by drawing the bay
  per order. That would lower the evidence's share and change every pinned world; I see no reason to.
- **Ruling 23 of stage 2 (rest slots asked at every `VEHICLE_IDLE`, retrying a vehicle that must move): 98 runs in
  8,199.** The alternative is 0.18.0's single rest decision at the end of a mission or a charge. It would remove those
  98 runs (1.2 points), the retries behind the review's I1 and the loop of D1, and leave a vehicle on a service node
  whenever its one search finds nothing, which is what W56 was meant to end; under the standard policy such a vehicle
  is still asked to make way when it blocks a wait. It moves every pinned run in which a vehicle is moved after a
  move. I recommend the narrow fix of D1 now and this decision later, on plan 3's first profile.
- **W28 (a mission given up restarts on its vehicle): 26 runs in 6,000.** The design already lets a slot revoke and
  reassign a returned mission (`MISSION_RETURNED`); the stock dispatch slots do not. A stock slot that revokes a
  returned mission and opens its request again would recover those runs and change every pinned run with a give-up.
  Two smaller alternatives: reset the travel's resolutions at a give-up, or count them per mission and not per vehicle
  and goal (review M5). Not worth doing for 26 runs; worth a line in the guide for whoever writes a dispatch slot.
- **W63: no cost in deadlocks**, and it ends the livelock it was ruled for.
- **The barrier: no cost.**

## 5. Not done

- The single switches for the bays, the disturbances, clearing, the re-queue, the charge, W63 and the barrier ran on
  the first two ranges only (6,000 runs); the batteries, the two rest switches and the combinations on all three.
- The 232 runs of section 3 were not attributed.
- The switches are in-memory emulations. The re-queue opens a new request one second after the give-up, withheld from
  the vehicle that gave up at that instant, and carries the give-ups on the pallet; it is not 0.18.0's pending queue.
  The charge switch keeps the reserved place, which 0.18.0 did not have. The first-bay switch keeps the other bays as
  service nodes of 0.18.0's coordinator.
- The fixes of D1 and D2 were measured as in-memory changes over the three ranges and the test directories named;
  they were not written as code, and the whole suite with coverage was not run with them.
- Free-flow runs were made for the table only. The traces of section 2 were read from the recorded events of single
  runs; the positions of vehicles between events were not reconstructed.
