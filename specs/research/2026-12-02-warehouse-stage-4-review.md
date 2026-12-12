Probe scripts of this review were in `/tmp/sim-s4r/probe/` on bigboss and were not kept; the report below is unchanged.

# Warehouse release, stage 4 (plan 2, components): independent review

Reviewed: commits `5020d4fc..a8015033` of `feature/warehouse`, on bigboss, 2026-12-05, in a detached worktree at
`a8015033` (`.worktrees/warehouse-probe`). Nothing in the repository was changed. Probe scripts are in
`/tmp/sim-s4r/probe/` and their outputs in `/tmp/sim-s4r/` and `/tmp/sim-s4r/out/` (not kept in the repository). The
retry rule of the stock rest slots (W66) is analysed in the companion report `retry-rule-report.md`.

Read whole before the diff: plan 0, the design (decision table, §5.2, §5.6, §5.9 and its amendment), plan 2, the stage 4
result note, the acceptance record of plan 2, and from plan 1 the review (I1, section 5), the deadlock-share report and
the two "After ..." sections of the stage 3 note. Plans 3a, 3b and 5 were read in the parts that consume this stage
(named in section 7); plans 3c and 4 by search.

## Verdict

- **Nothing is blocking. Plan 3 may start**, with the corrections of section 7 made to its text first.
- Findings: 0 blocking, 3 important, 6 minor.
- **Lanes are sound for the plant.** Under `ReservationController` no run of mine put two vehicles in one row or drove
  a vehicle through a pallet it was not picking, in the stage's stress and in four variants of my own (a parking area
  with `NearestParking`, missions that pre-empt rest moves, a kinematic profile, vehicles longer than the pitch). The
  1,610 failures of the stress are not about lanes: they are head-on meetings on the two-way single-lane roads of the
  test worlds, which `WaitOnly` cannot resolve (section 2.4). One case of the lane rule is not covered and is
  constructible: a mission that pre-empts a rest move can start on the junction of its own row (I1).
- The four important findings of the implementer's own review are fixed as recorded (section 5).
- The retry rule: see the companion report.

## 1. Findings

### Blocking (before plan 3)

None.

### Important (before the release)

**I1. A mission that pre-empts a rest move can start on the junction of its own row, and then waits there for the
row.** `fleet.py:252-261` (`start_node`: the node at which an interrupt stops the move), `fleet.py:583-589`
(`_start_head`), `mission.py:529-542` and `:646-666` (`start`, `_preempt`), `travel.py:535-543` (`stop_node`),
`network.py:357-373` (`_ahead`: a travel that starts on the junction claims the zone with its first leg). The design
and the guide say that a vehicle waiting for a row stands on the node before the junction; the acceptance record says
that no rule establishes it and that no case is known apart from the step aside that R7' removed. This is a case,
with stock commands only.

Failing scenario (`/tmp/sim-s4r/probe/adversarial.py a1`; `lane_world` of 3 rows by 4 columns, `loop` aisles, fleet C
with `C-0` on `SNK` and `C-1` on `ERB`, pallets on P(1,3) and P(1,2)): `C-0` is assigned the pallet of P(1,3) at 0 and
picks it up from 8 to 9; `C-1` is sent to rest on `ET` at 3.5 and passes `EB` 5.5, `EJ0` 7.5; at 9.2, between `EJ0`
and `EJ1`, `C-1` is assigned the pallet of P(1,2) (`Fleet.assign`, valid: P(1,3) is free again). Its move stops on
`EJ1` at 9.5, the junction of row 1, and its mission starts there:

```
 9.5  C-1 waits on EJ1 for EA1   needs lane:1, EA1~EJ1, EA1   blocker C-0
10.0  C-0 waits on EA1 for EJ1   needs EA1~EJ1, EJ1           blocker C-1
```

Under `WaitOnly`: `RunFailure(deadlock)` at 10.0 with `C-0` and `C-1`, on one-way aisles, where the lane rule is meant
to hold; the `LaneMonitor` reports "LANE waited for a row on its access node or junction" at 9.5. With `crossing`
aisles the same. Under `StandardTrafficPolicy` the deadlock is resolved by a step aside of `C-1` and both missions
conclude (the monitor still reports the wait). With the junctions of capacity 2 and passing arcs along the aisle (the
plant's backbones, W39; `adversarial.py a1b`) `C-0` leaves past `C-1` under both policies and nothing fails.

Why the stress did not meet it: its dispatch slot gives missions to idle vehicles only. In my pre-empting variants
(section 2.5) 3,452 missions pre-empted a rest move and none stopped on the junction of its row, because of where
those worlds put their rest targets; the case needs a rest move that passes the junctions of the rows its fleet
serves, which is the plant's geometry (vehicles of fleets B and C travel along the backbones to and from parking).

What it costs the plant: plan 3b's `free_vehicles` includes vehicles on a rest move, so its mission slots pre-empt
(F-14). The reference policies never assign into a held row (W59), and the backbones are two-lane, so the reference
runs are safe twice over. Plan 3's test policies may queue for a held row (3b:46-52), and then only the two lanes
protect them.

Fix, one of: (a) a move interrupted for a mission does not come to rest on a junction of the row that mission's first
travel with a tail enters, when its route has a later node (it stops one node further); (b) no change of behaviour:
the guide, the design's amendment and the acceptance record state the case in place of "no case is known", and a test
pins it under both policies and with a junction of capacity 2. I would take (b) for 0.19.0 and tell plan 3 (section
7); (a) changes `stop_node`, which `View.node` and `Fleet.assign` validate against.

**I2. The lane stress does not exercise the configuration the plant runs, and under `WaitOnly` most of its runs end
before the rows are used much.** `tests/intralogistics/lane_worlds.py` (`build_lane_world`, `LaneDispatch`). Plan 2
(Task 27, Step 4) asked for "a rest slot (plan 1's stock slots)"; the worlds have `StayInPlace` only and no parking
area, every node of capacity 1, constant speeds, vehicle lengths of at most 1.0 m on a 1 m pitch, and a dispatch that
never pre-empts. The acceptance record says so under "What this evidence does not show", so this is a limit of the
evidence that is recorded, not hidden. Its weight: of 600 `WaitOnly` runs of mine on the first 600 seeds, 367 fail
`deadlock`, at a median of 24 s of 900 and 288 of them before 60 s (section 2.4). The record's own figures are 1,236 of
2,000 `WaitOnly` runs failed and 200 more with no conclusion in their last 300 s.

What I ran to fill it (section 2.5): 200 worlds with a parking area per fleet and `NearestParking`, 200 with missions
that pre-empt rest moves, 150 with a kinematic profile and a minimum gap, 150 with vehicles of 1.6 m, each under both
policies with the stage's `LaneMonitor`. No lane violation in any of them.

Fix: before the release, the stress draws a parking area with `NearestParking` and a dispatch that pre-empts in a part
of its worlds, and plan 3 runs the `LaneMonitor` (or its checks in `PlantInvariants`) on SR-01 to SR-03A, where the
profile is kinematic, the junctions have capacity 2 and the vehicles park.

**I3. The retry rule of the stock rest slots (W66).** `policies.py:35-61`, `:171-183`. One more constructible case in
which a vehicle that must move is never asked again though its way out is free, and the comparison of the
alternatives, are in the companion report. It is listed here because Davide's ruling is needed before the release,
not because the code of this stage is wrong: the change of `043c92dc` and `4bf57d6b` is in the tree at `a8015033` and
was not reverted (the three commits after it change documents, and `7dfd1933` moves the lane lookup into
`lanes.live_lanes` without changing what it computes).

### Minor

**M1. A pallet can be created on the in-row path of a confirmed mission.** `pallet.py:450` (`create_pallet`),
`staging.py:267-291` (`check_reachable` is asked when a mission is confirmed, not when a pallet is created). Probe
(`minor.py`): a drop-off into P(0,3) is confirmed, `create_pallet(area.position(0, 1), sku)` is accepted while the
vehicle is on its way, and the vehicle passes `P0_1` holding a pallet, in and out. The plant creates pallets on
stands only, so it does not meet it. Fix: `create_pallet` asks the holder (a hook that `StagingArea` answers for a
position on the path of a mission that reserves a position of its row), or the guide says that pallets are not
created on staging positions during a run.

**M2. A stand, rack, staging area or dock built after activation is accepted silently.** `stand.py:37-41`,
`rack.py:108-170`, `staging.py:96-160`, `dock.py:66-84`. Probe: a `Stand` on `ST` and a `Dock` on `ET` built after
`env.activate()` are accepted and their nodes are not in `Fleet.service_nodes`. For a staging area it is worse than
the record's note says: its rows are unknown to the fleets' executors (no head, no tail, routes may cross them) and to
the reservation controller (corridors derived through them). `Coordinator` refuses to be built after activation
(`coordinator.py:166-167`); these four should do the same (`RuntimeError`), a `Truck` excepted.

**M3. The rows held without a mission are not the retry's, and the guide puts them under it.**
`docs/guides/intralogistics.md`, "A row held by a vehicle with no mission", describes the retry of the stock rest slots
and then says that "the rule does not remove every such row". In my runs nine rows are held for more than 60 s in 600
`WaitOnly` runs under each of the four retry rules I switched in, and under none is a vehicle left idle in a row with
a way out free. Under the code as it is, in eight of the nine the holder stands on its access node in `TRAFFIC_WAIT`,
on its rest move, waiting for its junction, on which a through vehicle waits on its own move for the aisle ahead
(`/tmp/sim-s4r/probe/held.py`); the ninth left after 71 s. The record traced one of these seeds (9940143) to an idle
vehicle that `StayInPlace` left on the top of the aisle; I did not trace what holds the through vehicle in the others.
So these rows are held by rest moves that wait in traffic, which no retry changes. The paragraph should say so, so
that a reader does not look for the cause in the retry.

**M4. `revoke` reads battery state.** `fleet.py:371-411` through `_reachable` (`:602-621`). Recorded by the stage for
plan 3; I confirm it by reading: `_fail_if_emptied` can fail the run `battery_depleted` inside a revoke, and a level
of exactly 0 on a station refuses it `unreachable`. Plan 3b's E-08 revokes inside a charging notification. Section 7.

**M5. A make-way move may rest a vehicle on the parking node of another fleet.** Seen in two runs of my 1.6 m variant
under the standard policy (seeds 9944023 and 9944110: `D-0` goes to `PPARK`, the pick-up fleet's parking node, and
the monitor reports a trip to park without a place). The node's capacity is the area's places, so the visitor takes
room that a reservation of the other fleet counts on. This is plan 1's make-way search (`coordinator.py:650-712`),
not this stage; the plant does not meet it under `WaitOnly`. Worth a line in the guide or a filter in the search.

**M6. Deferred minors of the stage that I confirm and would do before the release:** the `lane_conflict` arm for
`drop_off="end"` has no test (`staging.py:283-289`); `resolve_lanes` refuses any second zone that touches a row,
stricter than the plan and untested (`lanes.py:194-199`); a wait for a row on its junction is counted by a monitor
whose `access_of` keeps one row per junction (`lane_worlds.py`, `LaneMonitor.__init__`), which is wrong for a junction
shared by two rows.

## 2. Lanes

### 2.1 What a claim contains (read and traced)

`TrafficNetwork._ahead` (`network.py:357-373`) adds the held-back zone to the claim of leg `k` when leg `k + 1` of the
same route enters the zone and no earlier leg of the route lies in it. Traced on a 1 by 4 row (`adversarial.py a5`,
vehicle of length 0, route `SRC, SB, SJ0, SA0, P0_0`):

```
3.0  reserved  lane:0, SB~SJ0, SJ0      the zone comes with the leg onto the junction
5.0  reserved  SA0~SJ0, SA0             released SJ0
6.0  reserved  P0_0~SA0, P0_0           released SA0
7.0  while it serves it holds P0_0 and lane:0, nothing else
```

The zone is held from the grant of the leg onto the junction until the vehicle's last held member of the zone is
released on the way out (`traffic_holdings.py:228-272`: a zone stays while the vehicle keeps one of its members or its
pending claim names it), so nothing can be granted a row node while a vehicle is inside or has the zone ahead of it. A
travel that ends on the junction with the zone held ahead gives it back (`retaining`).

A vehicle longer than its distance to the junction keeps the junction: with a length of 2.5 m, serving P(0,0) 2 m from
`SJ0`, it holds `P0_0, P0_0~SA0, SA0, SA0~SJ0, SJ0, SB~SJ0` and the zone for the whole service. That is plan 1's body
model doing what it should; it is a fact for the plant's geometry (section 7).

### 2.2 The three questions

**Can two vehicles be in one row?** Under `ReservationController`, no: every leg onto a row node carries the zone
(`_containers`, `network.py:316-327`), the zone has capacity 1, a vehicle may not start in a row
(`mission.py:_parked_at_start`), and no route of the fleet layer enters a row except by a tail (`lanes.py:251-271`;
the idle search, the step aside and make-way never take a lane node, since `lane_route` answers None for one without
a tail). Checked by the stage's monitor after every event in 5,000 runs of the stage's stress rerun here, 4,800 runs
of its first 600 worlds under the four retry rules of the companion report, and 1,400 runs of my variants: no
violation. Under `FreeFlowController` nothing is enforced, as documented.

**Can a vehicle inside a row always leave?** No rule gives it; it needs its junction. It is blocked for good when the
vehicle on the junction waits, directly or through others, for the vehicle inside. The ways I found or confirmed:
I1 (a pre-empted move stops on the junction); the D2 case (a travel that starts on the junction); a waiter for row
`r + 1` standing on row `r`'s junction when junctions are consecutive (recorded); through traffic toward a waiter on a
two-way aisle (recorded); and any wait on the junction for something that never comes (under `WaitOnly`, a vehicle
that `StayInPlace` rests further up the aisle). With junctions of capacity 2 each of these needs two such vehicles on
the junction at once. A vehicle inside a row is never refused a route out: its head is kept from the junction it
entered by until it leaves (`mission.py:373-404`); I looked for a way to lose or falsify that record (a step aside
through the junction of the travel's own row sets it early, a give-up leaves it set) and found none that leaves a
vehicle inside a row without a head, because the record is read only while the vehicle stands on its tail.

**Can a vehicle wait on a junction for an occupied row?** Yes: I1 under both policies; and under the standard policy
whenever a vehicle comes to rest on a junction by a make-way move (the `roomy` fallback takes service nodes,
`coordinator.py:684-693`) or a rest move given up there, and is then given a mission into that row before the rest
slot moves it (the second by reading; I ran I1 only). One-lane or two-lane aisles do not change whether it waits
there, only whether the vehicle inside can pass it.

### 2.3 Validation of pallets in the way

`StagingArea.check_reachable` (`staging.py:267-291`) refuses `lane_blocked` for a position whose path from the side of
the operation crosses an occupied or reserved position, and `lane_conflict` for a drop-off on the path of a mission
that holds a reservation in the row. I went through the orders in which two missions can be confirmed into one row
(drop-off then drop-off nearer or farther, pick-up then drop-off behind it, a follower of the same vehicle, a
replacement of a pallet, a revoke with a follower) and found no pair that leaves a vehicle with a pallet between it
and its position or its way out: the positions a vehicle crosses can become occupied only by a vehicle in the row,
and the zone admits one. The one hole is M1, outside the missions.

### 2.4 The stress: what it varies, what its monitor checks, what its failures are

It varies: 1 or 2 areas, 1 to 3 rows, 2 to 6 columns, three aisle styles, 1 to 4 drop-off, 1 to 3 pick-up and 0 to 2
through vehicles, lengths 0 or 0.5 to 1.0 m, speeds 0.5 to 2.0 m/s, and the two policies. It does not vary: the rest
slot, parking, node capacities, the profile, the router, batteries, pre-emption.

Its monitor is plan 1's (deltas replayed, pallet invariants, a body model, admissions and the ledger) plus four lane
checks after every event, and the corridor derivation against a reference of its own. I read the checks and they test
what they say. A run that never ends is caught three ways: a bound of 1,000,000 SimPy steps (`STEP_LIMIT`, outcome
`unended`), a wall-clock limit per run, and the count of runs with no conclusion in their last 300 s. What it does not
catch by itself is a run that reaches its horizon with everything standing still, which is not a failure under W8;
the last count shows those (200 `WaitOnly` runs in the record's first range).

The failures. I classified every unresolved deadlock of the first 600 seeds (1,200 runs, `lanebatch.py` and
`summarize.py kinds`) by where its members stand and what they wait for; "a row in the cycle" is the monitor's own
definition:

| | `WaitOnly`, 600 runs | standard, 600 runs |
|---|---|---|
| failed `deadlock` | 367 | 115 |
| two vehicles head-on on a two-way single-lane segment | 266 | 93 |
| a longer cycle with a two-way single-lane segment in it | 93 | 19 |
| a row in the cycle | 8 | 3 |
| a cycle on one-way arcs only | 0 | 0 |
| failure before 60 s / median | 288 / 24 s | 30 / 121 s |

By aisle style under `WaitOnly`, failed of runs: `loop` 32 of 120, `crossing` 26 of 142, `loop+crossing` 55 of 67,
`loop+two_way` 66 of 70, `two_way` 125 of 137, `two_way+crossing` 63 of 64. The worlds whose aisles are all one-way
still fail one run in four or five because every world has two-way single-lane roads between the start and the end
aisle (`SB`-`EB`, `ST`-`ET`), to the source and the sink, and between two areas (130 of the 367 have a member on a
road between areas). Under the standard policy every failure is in a world with a `two_way` aisle.

So the 1,610 (1,618 on `a8015033`, where no corridor runs through a row: 1,236 under `WaitOnly` and 382 under the
standard policy) are what `WaitOnly` does on a network with two-way single-lane
stretches and no passing place: it resolves nothing, and two vehicles that meet stay. Rows are in the cycle in about
2 % of the failures, always with a two-way aisle, which is the recorded limit. The plant has no such stretch on its
backbones (two lanes, W39); its connectors to the rack accesses, the rows and the docks are two-way and single-lane,
each a few metres between a backbone node of capacity 2 and one entry, which is the geometry plan 3a's Task 37 tests.
The failure count says nothing against lanes; it says the stress worlds are a poor test bed for `WaitOnly`, which is
I2.

### 2.5 My variants

All with the stage's `LaneMonitor` and a reference built apart from the controller; bounded by `STEP_LIMIT` and 600 s
of wall clock per run; none unended, none timed out, none raised.

| Variant (seeds) | Runs | Failed `deadlock`, `WaitOnly` / standard | Lane violations | Missions, `WaitOnly` / standard |
|---|---|---|---|---|
| parking area per fleet, `NearestParking` (9940000, 200 worlds) | 400 | 128 / 24 | 0 | 7,245 / 14,774 |
| the same, missions pre-empt rest moves (9940000, 200) | 400 | 131 / 20 | 0 | 7,163 / 15,083 |
| pre-empting, kinematic profile (trapezoidal, 0.5 m/s², gap 0.2 m) (9944000, 150) | 300 | 82 / 21 | 0 | 4,271 / 7,680 |
| the same with vehicles of 1.6 m on the 1 m pitch (9944000, 150) | 300 | 85 / 28 | 0 | 3,997 / 7,063 |

The two violations of the last row are M5 (a trip to another fleet's parking node), not lane checks.

## 3. The other holders

By reading `stand.py`, `rack.py`, `dock.py`, the service code of `mission.py:940-986`, and the stage's tests; I ran no
scenario of my own beyond those of sections 1 and 2 on these three.

- **Rack.** Slot index, address and vertical agree with the plan's formula (`rack.py:179-203`). One lock per vertical
  (`:271-273`), requested before the service and released after `_end_service` (`mission.py:945-986`); under a
  controller of occupancy the aisle node's capacity of 1 already keeps a second vehicle off the node, so the lock
  acts under free flow and on nodes of capacity above 1. Lift before and descent after the base time, none at height
  0, `no_lift` at validation. No state that is reached and not left: a vehicle in `OPERATIONAL_WAIT` waits for a
  service that always ends. The lock's queue is first in first out.
- **Stand.** One position, base time only. Nothing to add.
- **Dock and truck.** `capacity` positions on the dock's node, one lock per truck, `travel_in` loaded before the base
  time and `travel_out` as the `leave` phase, both drained at their end (`dock.py:195-206`, `mission.py:988-995`,
  `:1014-1030`). `depart()` checks everything before it removes anything (`:276-309`): a reserved position, a vehicle
  inside, an open request on a pallet of the truck. A mission on its way to the truck keeps its position reserved, so
  a truck cannot leave under a vehicle; the plant calls `depart()` from `rules.concluded`, after `inside` is cleared
  and the position is occupied, which the order of `_service` and `_conclude` guarantees. Reached and not left: a
  transport request whose destination is a truck that departs stays open (recorded; no plan opens such a request).
- **Parking and charging places.** Built by plan 1 and not changed by this stage (`parking.py`, `charging.py` are not
  in the diff). I followed the reservation of a parking place through `Fleet.send`, `_preempt`, `_move` and `departed`
  (`mission.py:646-735`, `:389-420`) and found every path giving the place back. Not left by itself: a charged vehicle
  on its station until the rest slot moves it, and the queue behind it; that is the retry rule's ground.
- **Conservation.** `position._take` and `_place` are the only changes of hands, at the end of the base time
  (`mission.py:971-978`); the stage's `PalletInvariants` ran after every event of every run above.
- **Determinism.** The new code iterates the registry, the graph's nodes and tuples, and uses sets for membership only
  (`lanes.py`, `staging.py:216-231`, `travel.py:_tail_junctions`); `resolve_lanes` sorts the neighbours it reports.
  The components example's digest and layout hashes are tested across hash seeds
  (`test_components_model.py`). I found nothing that depends on set or dict order.

## 4. Layout schema 1.2 and `layered-v3`

- **Python.** A bundle is 1.2 exactly when a target's kind is in `KINDS_1_2` (`bundle.py:579-585`, checked at
  `:85-90` when read); its network records are those of 1.1 (`_TRAFFIC_VERSIONS`); the algorithm is `layered-v3`
  exactly then (`auto.py:182-190`); a buffer keeps `layered-v2`; a truck is not placeable (`types.py:455`) and is no
  target (in the components frame `truck-1` has no target and no placement).
- **Studio.** `studio/packages/trace/src/layout.ts` mirrors the three rules (`VERSIONS`, `KINDS_1_2`,
  `OUTLINED_KINDS`, the check at `:61`), keeps file layers and code patches to 1.0 and 1.1, and refuses the same
  malformed outlines. Its unit tests pass on a copy of `a8015033` (section 6).
- **Hashes without the new kinds.** No test or fixture under `tests/layout`, `tests/core` or `tests/fixtures` that
  existed at `5020d4fc` was edited (`git diff --numstat`: additions only, and the new `test_kinds_1_2.py`). I also
  computed the bundle of `build_simple_system` on a `git archive` copy of `5020d4fc` and on `a8015033`: schema 1.0,
  `layered-v2`, full hash `55f59063d2ddc93b...`, physical hash `8ecc26d16dc6bc13...`, layers hash
  `9cca77ea7764b402...` on both.

## 5. The implementer's four important findings, deviations, tests

| Finding of the whole-plan review | Fix | My reading |
|---|---|---|
| I1: `Fleet.revoke` re-pointed a follower without checking its legs (an uncaught `ValueError` with lanes) | `5f2b28ef`: each follower's legs are checked from the start it would get, refusal `unreachable` naming it, nothing changed | Correct and complete for `revoke` (`fleet.py:386-394`). The other ways a queued mission's start can move (a charge decided before it starts, a move of a vehicle queued at a station) are plan 1's and unchanged. Side effect: M4 |
| I2: `_progressing` did not count a ready vehicle | `043c92dc` (W66 in part) | In the tree. It closes the case it names; one more case of the same family remains (companion report) |
| I3: a third option for R1 | `fd9eed9c` (W67): no corridor with a lane node among its nodes | Correct (`network.py:228-248`, `reservation.py:195`), independent of construction order. The limit R11 (a chain dropped whole) does not arise on the plant's backbones: a backbone node has capacity 2, so it is a port and never an interior node (`network.py:195-196`), and the chain through a row ends at its two junctions |
| I4: the lane evidence said more than the runs showed | `bb3ee95f`, documents | The record now says what its runs show. It still gives no case of a wait for a row on its junction; I1 is one |

**Deviations from the plan.** Listed by the stage and confirmed: Step 3's fallback replaced by W67; the direction of a
departure kept in the executor (R2); the stock dispatch slots ask both checks (R3); R6 to R9; R7'. Not listed as a
deviation, though the record states the fact: the stress's single rest slot (I2). I found no other.

**Tests deleted or weakened.** Against `5020d4fc` two tests are gone, both stubs of plan 1 that expected
`NotImplementedError`, each replaced (the record lists them). Inside the stage, eight tests of its own were removed by
later commits (`git show` of each commit of the range): three in `6feb1632` and one each in `83389e75` and `5f2b28ef`
were rewritten in the same commit under the same or a wider name; four in `9efb1526` and `fd9eed9c` tested the
corridors over rows that W67 removed and were replaced as the record says. No pinned value of an existing test was
changed.

## 6. Gates on `a8015033`

All on bigboss (Apple M4 Pro, CPython 3.14.3), shared with other sessions; from 15:22 at most four worker processes,
on the coordinator's instruction.

| Gate | Command | Outcome |
|---|---|---|
| Whole suite with coverage, first run | `uv run --all-extras pytest -n 8 -p no:cacheprovider` (load 8 to 15) | `1 failed, 7614 passed, 1 skipped, 24 warnings in 270.04s`; coverage 99.35 %. The failure is `tests/execution/test_replay.py::test_no_compatible_worker_and_uncommitted_requests_fail_before_scheduling`, in the file the stage names as load-sensitive (another test of it than the one it met); the file alone: `6 passed in 14.09s` |
| Whole suite with coverage, second run | `uv run --all-extras pytest -n 6 -p no:cacheprovider -q` (load 9 to 10) | `Required test coverage of 99% reached. Total coverage: 99.37%`; `7615 passed, 1 skipped, 18 warnings in 361.71s (0:06:01)` |
| Overhead gate | the CI steps of `bench` on a `git archive` copy with its Studio assets built, `--warmup 1 --repeat 5 --processes 3` (load 9) | pass: u90 -25.4 % against released 0.12.0 (limit +5 %), +7.7 % against the stripped copy (limit +12.5 %); u95 -23.9 % and +8.4 % |
| Large fleet, 8 hours | `benchmarks/large_fleet.py --until 28800 --slice 3600 --digest` (load 8.6) | completed, **258.0 s** (268.0 s at the end of stage 3, 304.9 s for 0.18.0), 2,650,988 events, orders 8,765 submitted and 8,715 completed, 25,258 waits, 68 deadlocks all resolved, failures none, fingerprint `9273089ee9f28aac31542ff4bba670e7102f89137a5ea43333f16494d4447e7d`, equal to the one recorded at the end of stage 3: this stage, W66 included, moves nothing in that run |
| Lane stress, first range | `benchmarks/lane_safety.py --worlds 2000 --first 9940000 --jobs 4` | **exit 0**, 2,525 s. 4,000 runs, 26,217,969 events, none raised, none past the limit or the bound of steps (most steps in a run 11,987), no monitor violation, no failure of a kind other than `deadlock`; failed `deadlock` 1,618 (`WaitOnly` 1,236, standard 382); missions 50,355 and 121,458; rows held over 60 s without a mission 21 under `WaitOnly` (none in a retry delay), 0 under the standard policy; rest slot `Wait` answers 641 and 2,326. Every line equals the record's first-range output on `7dfd1933` |
| Traffic safety, 100000 | `benchmarks/layout_safety.py --worlds 1000 --first 100000 --jobs 4` | **exit 0**, 802 s. 6,000 runs, none raised, none not returned, no violation; failed 1,007 (`deadlock` 989, `battery_depleted` 18, in the three undersized worlds); reservation runs: 107,877 waits, 32,286 resolved deadlocks, 4,989 stuck waits; missions 100,223. Equal to the record's final-tree figures |
| Traffic safety, 9930000 | the same with `--first 9930000` | **exit 0**, 804 s. 6,000 runs, 6,556,472 events, none raised, none not returned, no violation; failed `deadlock` 1,400 (700 of the 2,199 runs that draw the standard policy, 700 of the 801 that draw `WaitOnly`), no other kind; the 801 forced standard runs: 293 failed `deadlock`, all returned. The counts of the end of stage 3 |
| Lane stress, second range, 500 worlds | `lane_safety.py --worlds 500 --first 9942000 --jobs 4` (plan 3c's gate) | **exit 0**, 629 s. 1,000 runs, 6,689,921 events, no violation, every run ended; failed `deadlock` 390 (`WaitOnly` 304, standard 86); missions 12,863 and 30,493; waits for a row 2,030 and 3,995; rows held over 60 s 9 under `WaitOnly` and 1 under the standard policy (seed 9942132, 863.4 s); rest slot `Wait` answers 243 and 645 |
| Traffic safety, 200 worlds | `layout_safety.py --worlds 200 --first 100000 --jobs 4` (plan 3c's gate) | **exit 0**, 167 s. 1,200 runs, 1,579,458 events; failed `deadlock` 161, `battery_depleted` 18; reservation runs: 21,225 waits, 5,910 resolved deadlocks, 932 stuck waits; missions 20,871 (the record's 200-world figures, 21,232 and 5,911, are of `e4c2b19f`, before W66 in part) |
| Cost of a closed row | `benchmarks/lane_throughput.py --hours 8 --jobs 4` | **exit 0**; the twelve rows equal the record's table in every column but the wall clock (76.6, 152.6, 213.4 and 222.0 pallets per hour under reservation for 1 to 4 vehicles per fleet; failures none) |
| Studio | `pnpm typecheck && pnpm test` on the copy (pnpm 11.5.1, `CI=true`) | typecheck exit 0; tests exit 0: trace 400, playback 24, scene 271, export 15, viewer 86 passed |

## 7. For plans 3a to 3c and plan 5

What the stage's note already lists and I confirm against the code: `MissionRules.departed(agv, node)` is unchanged
and `ROW_LEFT` is raised in both directions (3b:421-427); `Fleet.revoke` checks followers and reads battery state
(3b:612, 3b:634); `truck.depart()` raises `ValueError` for the three cases and for a truck that left (3b:527); the
seed range (3a:59; my probes used 9944000 to 9944149 and are not committed); the retired-truck request is moot.

What I add:

**Plan 3a**

1. Task 38 (3a:823-828): a `Rack` of one vertical and a `StagingArea` of one column need `heading=`, else the layout
   raises `LayoutError` at preparation (`rack.py:344-356`, `staging.py:329-342`); an explicit placement does not avoid
   it, since the outline is computed for every outlined target (`layout.py:542-548`). Plan 3b's K-06 test builds a
   rack with `N_x` = `N_y` = 1 and `R` 1 (3b:333-335), which is one vertical. The builder should always pass the
   heading it knows from the geometry.
2. Task 38: every component is built before activation; one built after it is accepted and is wrong (M2).
3. Task 37, the soundness test: R11's check ("a row's junction has three or more neighbours") is not what the plant
   needs. A junction on a backbone has capacity 2, is therefore a port, and the chain through its row ends there
   whatever its number of neighbours (section 5). The check that matters is: every row's junction has capacity 2 or
   three neighbours.
4. Task 37: the distance from a junction to the first position of its row (2.5 + 0.8 m in SR-01) against the
   vehicle's length plus its minimum gap. A vehicle longer than that holds the junction, and the backbone segment
   behind it, for the whole service at the first column (section 2.1). Either a validation of the configuration or a
   sentence in the guide.
5. Task 37, `test_backbones.py`: add I1's case on the generated network (a vehicle on a rest move along backbone C,
   given a pick-up in the row whose junction it stops on, the row held by a vehicle that leaves by that junction):
   with two lanes both conclude, with `backbone_lanes=1` the run fails `deadlock`.
6. Task 38, `congestion` false: under `FreeFlowController` a staging area's rows are not enforced; the plan's
   `PlantInvariants` already checks the rows "under `congestion`" only, which is right.

**Plan 3b**

7. "Plan 1 and plan 2 as they now are" (3b:70-74) and Review Focus 5's test (3b:566-570): findings I2 and I3 of the
   review of plan 1 are fixed (`0a82d927`, `183352da`). A slot that answers `Stay` needs no memory: the vehicle is
   left out of `view.idle_vehicles()` until the round's decisions end. The test should use a slot without memory.
8. `free_vehicles` (3b:276-277) includes vehicles on a rest move, so the mission slots pre-empt: I1 applies. AC-07 (a)
   (3b:551-553, "the other waits on the node before the junction") holds for a vehicle that arrives by a composed
   route, not for one whose pre-empted move stopped on the junction.
9. `REST_TRIGGERS` lists `TIMER` (3b:221) while the stock rest slots listen to `VEHICLE_IDLE` and `PLACE_FREED` only
   (`policies.py:28`). If `PlantController` asks a slot by the plant's set and not by the slot's own `listens`, the
   stock rest slot is asked at every slot's timer. Say which.
10. The stock rest slot in a valid plant never reaches its retry: `NearestParking` sends a vehicle to an area with a
    place whether or not the way is free now, and each fleet has as many places as vehicles (plan 4, the legality
    argument, 4:668-670). So W66's outcome moves no result of SR-01 to SR-04 run with the reference policies, and
    plan 3's first profile will show nothing about it (companion report).
11. Run the lane checks on the plant's runs (I2).

**Plan 3c**

12. Task 50's gates (3c:347-348) ask for plan 2's counts of `layout_safety.py --worlds 200 --first 100000` and
    `lane_safety.py --worlds 500 --first 9942000`. On `a8015033` (section 6): 1,200 runs, `deadlock` 161,
    `battery_depleted` 18, 21,225 waits, 5,910 resolved deadlocks, 932 stuck waits; and 1,000 runs, `deadlock` 390 (304
    and 86), 12,863 and 30,493 missions, 9 and 1 rows held, no violation.

**Plan 4** (not in the assignment's list, one line): `StayInPlace` is offered as a rest policy of the plant (4:633).
In a plant almost every node near the work is a service node, so `StayInPlace` rests vehicles on the nearest backbone
or access node, which `WaitOnly` never clears; the lane stress shows what follows (M3). It should carry a warning or
be left out of the plant's registry.

**Plan 5** (stage 7 reported it complete at `7e370ef7` on its own branch while this review ran; I did not read that
branch, so the points below are to be checked against it at the rebase)

13. Global constraints (5:44): commits end "with the session trailer"; since stage 3 they carry none.
14. P11 (5:133): `stand-<i>` is refused by the registry; plan 3a names the stands `stand-L<i>`.
15. Task 62 (5:205-220) regenerates `components.json` by its own rule (the first second in 600..1800 at which four
    facts hold). The frame exists: stage 4 took it at 1340 s with `check_components` (the second truck with 4 pallets
    and `C-1` inside, the rack with 23 of its 24 slots full, one pallet in staging). A rack that full is a poor frame
    for a fill; the task should say that it replaces the frame and its check, and re-pin what reads it
    (`tests/core/test_map_frame_fixtures.py`, `studio/packages/scene/test/components.test.ts`).
16. P8 (5:124-126): a truck is in `UNPLACEABLE`, so it is neither drawn nor picked (`pick.ts`); "selectable" has to
    mean through its dock's item.
17. `StagingShape.cell` (5:254-256) is 0.8 of the smallest spacing along and across the rows: an area of one row or
    of one column has no spacing on one axis, and the area's `pitch` is not recorded. Give the fallback.
18. Confirmed as the plan assumes: the recorded fields of `rack` (with `serving`, `bay_width`, `depth`,
    `aisle_width`), `staging_area` (`rows`, `columns`, `drop_off`, `pick_up`), `dock` (`truck`, `length`, `width`),
    `truck` (`capacity`, `dock`, `inside`) and `stand`; the bindings `<id>:aisle/<i>`, `<id>:positions/<i>`,
    `<id>:access/<i>` and `<id>:node`; targets with `node_ids` and, for the outlined kinds, `outline` as four
    `[x, y, 0.0]` points.

## 8. Not checked

- The traffic safety range from 2000000 (the two other ranges were run; the three took too long under the limit of
  four workers).
- The second lane-stress range at 2,000 worlds (500 worlds were run, the count plan 3c asks for; the implementer's
  2,000-world run is on `7dfd1933`, whose code is this commit's).
- The PyPy lane, CPython 3.12, 3.13 and 3.15, the browser specs and the screenshot comparison, the docs build.
- Lanes under a battery and charging, under `FastestRouter` and `CongestionAwareRouter`, and with nodes of capacity 2
  in a stress (one scenario only, section 1).
- The rack, the stand and the truck by scenarios of my own (section 3 is by reading).
- `metrics.py` and the documentation pages beyond the lane sections of the two guides.
- Plans 3c and 4 were searched for the names this stage produces, not read whole.

## 9. Processes on bigboss

During the review the coordinator reported memory pressure on the machine. Until 15:22 my own batches ran with more
than four workers (a gate chain with five, a probe batch with four and one with two at once), which added to it. From
then on one chain at a time, four workers, a bound on every run, attached to the session. One batch (the release-driven
rule on the lane worlds) lost its parent in the clean-up at 984 of 1,200 runs; its last 108 worlds were run again and
the two parts joined. Each time I stopped a batch I listed and stopped its workers. At 18:23 no process of this
session is running, and `ps` shows no orphaned worker of any session.

Not mine, seen earlier and left alone: `/tmp/simwh-dl/trace.py ... 9930742 fastest 0 0` (pid 89437, a full core for
about 25 hours: the world of defect D1 that never returns, started by the session of the deadlock-share report), and
about 46 sleeping `multiprocessing` workers without a parent, 15 to 27 hours old, from `.worktrees/warehouse/.venv` and
from an earlier `warehouse-probe`. They are gone now; the coordinator's notice says Davide stopped them.

The detached worktree `.worktrees/warehouse-probe` is removed. The probe scripts in `/tmp/sim-s4r/probe/` name its
path, so they run again only after it is created again at `a8015033` with `uv sync --dev --all-extras`.
