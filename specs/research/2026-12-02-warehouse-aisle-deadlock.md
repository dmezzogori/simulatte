Its probe scripts were under `/tmp/sim-aisle/` and were not kept.

# The rack-aisle deadlock of the plant under `WaitOnly`: investigation

Investigator session, 2026-12-06, on `feature/warehouse` at `c99ada07` in the detached copy `.worktrees/warehouse-probe`
(bigboss, CPython 3.14.3; the copy was removed at the end, clean, at `69b8ee4d`). First version 18:00; rewritten after the counts (19:00) and after the coordinator's ruling
W72 (`ruling-2026-12-06-aisles.md`). The parts on options C, D and E are what was measured before they were dropped.

## Recommendation and what is left to decide

1. **W72 is built as the prototype that passes**: one zone per service aisle (not per block: that leaves 4, 9 and 10
   deadlocks in 50 SR-03A runs), two-lane end aisles, no corridor over the zones. Stage 5b's `cdb6e743` and `69b8ee4d`
   behave exactly as the prototype: 450 runs and SR-04's three whole horizons identical run by run.
2. **Under W72 with `WaitOnly`**: SR-03A as specified reaches 3600 with 7 orders, SR-04 its whole horizon (3 seeds).
   Left: W71's first residual on SR-03A's internal cross aisle (3, 0 and 5 of 50 runs) and one shape of SR-01 shared
   with random demand (3 of 50). So waiters for an aisle do close cycles (four vehicles in SR-03A).
3. **Recommended: lift the suspension of W72's second half** (one active mission per rack aisle in the reference
   policies): with it 0 of 450 runs fail. Cost in my prototype: 0 to 7 % fewer orders in the one-hour scenarios, none
   in SR-04; one new trigger in plant code.
4. **To rule: W71's third residual cannot "stay pinned"**: its example waits for `W0:out`, an aisle access, and
   ends as a stuck wait under W72. The no-corridor change must stay narrow (the generic form moves 19 generic tests).
5. SR-01's order times do not move under W72; A-1's chain of the chronology moves by 6.3 s (rule shown in section 3).

## For the build of W72

**The prototype that passes** is the variant `azone,end2,nocorr` of `/tmp/sim-aisle/prototype-all-variants.diff` (a
diff against `c99ada07`; the variants are chosen by the environment variable `SIM_AISLE_VARIANT`, read in
`plant/network.py`, `reservation.py` and `traffic_holdings.py`; `zone` is the per-block form, `half` is A1, `revlast` is
option D, `nocorrall` the generic no-corridor form: none of these four is part of W72). It is three changes.

1. **Zones** (`plant/network.py`, flag `azone`). For each service aisle `k`, one zone `aisle:W<k>`, capacity 1,
   hold-back. Members: the aisle's nodes that are not crossings, and the pairs of consecutive ones inside each block;
   no crossing node and no pair with a crossing node (as G-34 leaves the connector to the junction out).
   - Longitudinal: `W<k>:in`, every vertical `W<k>:<v>`, `W<k>:out`; with internal cross aisles the chain is cut at
     each `X<m>:<k>`, which is not a member, and neither are the two pairs beside it. SR-01: `W0:in`, `W0:0` … `W0:5`,
     `W0:out` and the 7 pairs. SR-04: for `k` = 0 … 3, `W<k>:in`, `W<k>:0` … `W<k>:29`, `W<k>:out` and the 31 pairs.
     The junctions are backbone nodes (`A:1` and `B:4` in SR-01).
   - Transverse: every vertical `W<k>:<v>` only; `H<h>:<k>` and `X<m>:<k>` are not members. SR-03A: `aisle:W0` =
     `W0:0`, `W0:1`, `W0:2`, `W0:3`, `W0:4`, `W0:5` with the pairs `W0:0~W0:1`, `W0:1~W0:2`, `W0:3~W0:4`,
     `W0:4~W0:5`; `aisle:W1` likewise. The junctions are `H0:<k>`, `X0:<k>` and `H2:<k>`.
   - Not `H0:in` and `H0:0` (the ruling's first wording): they also lead to the other aisle, and with two-lane end
     aisles a waiter there blocks nobody.
   - Why per aisle: a route may cross from one block to the other of the same aisle (in SR-03A, mission-121 at
     2850.98 goes `W0:4`, `W0:3`, `X0:0`, `W0:2`, `W0:1`, `W0:0`). With a zone per block the vehicle holds one zone
     and asks for the other from the last node of its block, and a vehicle in the other block does the reverse:
     random seed 32 at 253.5, AB-2 on `W0:2` holds `aisle:W0:0` and asks for `aisle:W0:1`, AB-4 on `W0:3` the reverse.
2. **Two-lane end aisles in a transverse warehouse** (`plant/network.py`, flag `end2`): the nodes of both end aisles
   (`H<h>:in`, `H<h>:<k>`, `H<h>:out`, lower and upper) get `cross_aisle_capacity`, and the arcs between consecutive
   ones pass, exactly as the internal cross aisles. In SR-03A eight capacities go from 1 to 2: `H0:in`, `H0:0`,
   `H0:1`, `H0:out`, `H2:in`, `H2:0`, `H2:1`, `H2:out`. The connectors to the backbones (`A:1`–`H0:in` and the like)
   stay single and not passing. Without it the zone alone fails 50, 48 and 47 of 50 runs of the three SR-03A families
   (spacings, seeds, random demand): the waiter for the aisle stands on `H0:in`, a single-place node on the leaver's
   way out.
3. **No corridor over an aisle zone** (`reservation.py`, `_finalize`, flag `nocorr`): the node members of the aisle
   zones are added to `no_corridor`, beside the lane nodes. The prototype recognises the zones by the id prefix
   `aisle:`. Why it is needed: a vehicle that left the aisle onto a junction keeps the derived corridor (its exit
   record) while it holds the junction, and waiters on the node before then need the corridor in the other
   direction. With the corridor kept (`azone,end2`) SR-03A fails 16, 47 and 35 of 50 runs.
   **Do not build it as "every zone with `hold_back` and capacity 1"** (my 18:45 text proposed that): under that
   form 19 tests of `tests/intralogistics` fail and 5,046 pass (`/tmp/sim-aisle/pytest-intralogistics-nocorrall.txt`):
   pinned runs of `test_random_worlds.py` (worlds 26 and 236 among them) and
   `test_lanes.py::test_a_zone_over_the_positions_only_deadlocks_a_wait_for_the_row` and
   `::test_a_travel_that_starts_on_the_junction_waits_on_it`. A form that changes no generic world: a keyword of
   `ReservationController`, empty by default, that the plant's builder fills with the aisle zones' nodes.

## 1. The class

One cause: the derived corridor of a rack aisle lets a second vehicle follow the first in the same direction, on the
premise that vehicles cross a corridor, while every node of a rack aisle is a destination at which a vehicle stops and
turns back. Four shapes follow. None involves the rack's service lock (each deadlock is a closed cycle of traffic
claims alone) or plant code.

**Shape 1, follower at or beyond the leader (physical).** SR-01 with `N_B = 2`, `RunFailure(deadlock)` at 1374.4
(`/tmp/sim-aisle/trace-sr01_nb2.txt`):

| t | event |
|---|---|
| 1347.4 | B-2 starts mission-20 (a pallet of vertical `W0:0`), route `PB` … `B:4`, `W0:out`, `W0:5` … `W0:0` |
| 1352.3 | B-1 is given mission-22, a pallet of the same vertical `W0:0` (rack-W0/0): the decision that leads there |
| 1352.8 | B-2 takes `corridor:W0:0` (westward) with `B:4` |
| 1363.2 | B-1 takes `corridor:W0:0` in the same direction with `B:4`, then `W0:out`: unavoidable from here |
| 1364.0 to 1368.0 | B-2 picks up at `W0:0`; it must leave east and waits for `W0:1` and the corridor eastward |
| 1374.4 | B-1 reaches `W0:1` and waits for `W0:0`. A-1, on `L1`, waits for the corridor behind both |

SR-04, seed 20261129, at 191,118.9, after four missions: A-1 on `W1:0` must leave west, A-2 on `W1:in` asks for
`W1:0`. A real single-lane aisle blocks the same way: two trucks nose to tail and the inner one must come out. Real
installations prevent it by making the aisle a blocking zone, which is W72.

**Shape 2, follower nearer the entry than the leader (by the corridor's direction alone).** SR-01 shared, 2158.4
(`trace-sr01_shared.txt`):

| t | event |
|---|---|
| 2128.7 | AB-2 is given mission-39 (pick-up at `W0:1`), AB-1 mission-40 (pick-up at `W0:2`), both from the B side |
| 2134.1 | AB-2 takes the corridor westward; 2145.0, AB-1 takes it in the same direction behind it |
| 2148.4 | AB-2 has its pallet and waits for `W0:2` and the corridor eastward; AB-1 is still arriving at `W0:2` |
| 2158.4 | AB-1 has its pallet. Its way out east (`W0:3` … `W0:out`) is free, but its claim of the corridor eastward is refused because AB-2 still holds it westward, and AB-2's because AB-1 does |

No vehicle is in the other's way. A real plant would not deadlock: the follower backs out, then the leader. This
shape belongs to the generic controller (a holder that waits to reverse still counts in its old direction).

**Shape 3, the entry link (SR-03A, 443.43;** `trace-sr03a.txt`**).**

| t | event |
|---|---|
| 406.0 | AB-3, loaded at `L1`, is routed `L1`, `A:2`, `A:1`, `H0:in`, `H0:0`, `W0:0` (mission-6) |
| 411.0 | AB-4 is given mission-8, `stand-L1/0` to rack-W0/4 (vertical `W0:1`): the decision that leads there |
| 424.7 | AB-3 takes `corridor:W0:0` and `H0:0`, then `W0:0`; it arrives at 433.1 and drops off until 437.1 |
| 430.628 | AB-4, loaded, takes `corridor:H0:in` with `A:1`, routed `L1` … `H0:in`, `H0:0`, `W0:0`, `W0:1`: unavoidable from here, since AB-3's way out is `H0:0`, `H0:in`, `A:1` and AB-4 is routed past AB-3 |
| 437.100 | AB-3 is routed `W0:0`, `H0:0`, `H0:in`, `A:1` … `PA` (rest) and waits for `H0:0` and both corridors |
| 437.128 | AB-4 takes `corridor:W0:0` and `H0:0` (the corridor is admissible: AB-3 still holds it in the same direction) |
| 443.428 | AB-4 on `H0:0` waits for `W0:0`; deadlock |

The link `A:1`–`H0:in`–`H0:0` is single-lane and its end `H0:0` has one place, so a second vehicle on the link closes
the way out of the block. AB-3 had another way out, up through `X0:0`, 10.8 m longer; `WaitOnly` does not reroute.

**Shape 4, the junction of capacity 2 with the corridor held ahead.** SR-03A with random demand, seed 3, at 328.8:
AB-4 on `W0:2` must leave to `X0:0`, which has a free place; AB-2 stands on `X0:0` and holds `corridor:W0:0` ahead of
its entry, so AB-4's claim of the corridor in the other direction is refused, and AB-2 waits for `W0:2`.

**Whose decision.** The test policies send consecutive missions into one aisle (`NearestSlotFirst` takes the nearest
free slot, `OldestPallet` the oldest pallet, which lies where the first were stored). The reference policies do the
same (`RandomNearestSlot` draws among the nearest slots, `FifoPallet`). A rest move does it too: in SR-01 the aisle is
the only link between interfaces A and B, and `NearestParking` sends a vehicle through it.

## 2. How often

Families of 50 runs. Spacings: the fixed demand with its order spacing varied in steps of 10 s (SR-03A 150 to 640 s,
ten orders; SR-01 variants 300 to 790 s). Seeds: SR-03A's fixed demand with `run.seed` 9960200 to 9960249 (the line
draws). Random demand: exponential spacing (mean 300 s for SR-03A, 600 s for SR-01), a drawn split of the six pallets,
50 seeds. SR-04: its own laws, seeds 20261129 to 20261178, the first 432,000 s (five days: the first trucks are due
after two). Every run has a step cap and a timeout. Files: `/tmp/sim-aisle/results/*.jsonl`, one JSON line per run.

Under `WaitOnly`, at `c99ada07`, the SR-03A deadlock is the same for every spacing (143.43 s after the first order):
the spacing does not vary it, the seeds and the random demand do.

| Family | `WaitOnly`: failed | Shapes | `StandardTrafficPolicy`: failed | Deadlocks it met / left | Give-ups |
|---|---|---|---|---|---|
| SR-03A, spacings | 50/50 | shape 3: 50 | 27/50 | 577 / 27 | 0 |
| SR-03A, seeds | 50/50 | shape 3: 41; shape 1: 4; three vehicles on aisle and end aisle: 5 | 18/50 | 920 / 18 | 0 |
| SR-03A, random demand | 50/50 | shape 3: 15; shape 1: 14; shape 4: 8; shape 2: 8; others: 5 | 18/50 | 900 / 18 | 0 |
| SR-01 `N_B = 2`, spacings | 50/50 | shape 1: 50 | 0/50 | 729 / 0 | 0 |
| SR-01 `N_B = 2`, random demand | 47/50 | shape 1: 47 | 0/50 | 604 / 0 | 0 |
| SR-01 shared, spacings | 31/50 | shape 2: 22; shape 1: 9 | 0/50 | 327 / 0 | 0 |
| SR-01 shared, random demand | 33/50 | shape 2: 22; shape 1: 11 | 0/50 | 287 / 0 | 0 |
| SR-04, five days | 50/50 (173,566 to 245,160 s) | shape 1: 50 | 48/50 (209,574 to 426,697 s) | 45,639 / 48 | 2,573 |

The deadlocks the standard policy leaves are mostly of shape 1 (57 of 63 in SR-03A, 47 of 48 in SR-04). In the one
traced (SR-04, seed 20261129, 318,775 s) B-1 has picked up at `W2:2` and must turn back, and B-2 behind it asks for
`W2:2`. Mission times in its runs that complete, against the same families under `WaitOnly` with the aisle zones (the
only `WaitOnly` runs that complete in number):

| Family | Standard, no zone: A / B (s) | `WaitOnly`, zones: A / B (s) |
|---|---|---|
| SR-01 `N_B = 2`, spacings | 29.6 / 60.4 | 33.5 / 58.3 |
| SR-01 shared, spacings | 38.2 / 48.1 | 38.4 / 47.4 |
| SR-03A, seeds | 56.5 / 71.5 (32 runs) | 59.3 / 78.0 |
| SR-04, five days | 50.6 / 114.4 (2 runs) | 66.5 / 128.6 |

## 3. Remedies, on the same runs (`WaitOnly`, failed runs of 50)

| Family | none | W72: per aisle, two-lane ends, no corridor | per block instead | corridor kept | A1 (half zones) | zone, single-lane ends | B alone (rule) | D alone | W72 + rule |
|---|---|---|---|---|---|---|---|---|---|
| SR-03A, spacings | 50 | **3** | 4 | 16 | 6 | 50 | 14 (per block), 5 (per half) | 50 | **0** |
| SR-03A, seeds | 50 | **0** | 9 | 47 | 17 | 48 | 33, 10 | 50 | **0** |
| SR-03A, random demand | 50 | **5** | 10 | 35 | 17 | 47 | 18, 14 | 50 | **0** |
| SR-01 as specified, spacings | – | **0** | = | – | = | = | – | – | **0** |
| SR-01 `N_B = 2`, spacings | 50 | **0** | = | 0 | = | = | 0 | 50 | **0** |
| SR-01 `N_B = 2`, random demand | 47 | **0** | = | 0 | = | = | 0 | 47 | **0** |
| SR-01 shared, spacings | 31 | **0** | = | 0 | = | = | 50 | 16 | **0** |
| SR-01 shared, random demand | 33 | **3** | = | 3 | = | = | 49 | 15 | **0** |
| SR-04, five days | 50 | **0** | = | – | = | = | 0 | 50 | **0** |

"=": the variant is the W72 column's for a longitudinal warehouse without cross aisles. "–": not run.

**W72 (remedy A with A2), what remains.**
- SR-03A, 8 of 150: four vehicles on two consecutive two-place nodes of the internal cross aisle. Two stand on
  `X0:1` and wait for `aisle:W0` with `X0:0`; two stand on `X0:0` and wait for `X0:1` (spacing 150 at 2061.9: AB-3 and
  AB-4 on `X0:1`, AB-1 and AB-2 on `X0:0`; once on `H1:in` and `X0:0`). The zone is free at that instant. It is
  W71's first residual, on a cross aisle instead of a backbone, and the waiters for an aisle are what fills the node.
  So the answer to the coordinator's question is yes: with four vehicles, waiters for an aisle close a cycle.
- SR-01 shared with random demand, 3 of 50 (seeds 7, 8, 32): AB-1 on `L1`, loaded, waits for `aisle:W0` (hold-back
  keeps it off `A:1`); AB-2, on `W0:in` inside the zone, is bound for `L1` and may not stand on `A:1` either (the
  dead-end rule claims `A:1` and `L1` together). It needs a line whose backbone node is the aisle's junction (SR-01:
  both at y = 2.8) and two vehicles serving that line. SR-01 as specified has one A vehicle; SR-04's lines are not at
  an aisle's height.
- Under the standard policy with the zones every family is 0/50 (it meets 21 deadlocks in all and resolves them).
- Stuck waits reported (62, 129 and 37 in the SR-03A families): in the run read, a C vehicle waits for the dock while
  the other is idle there for the instant between its mission's end and its rest move. Not an aisle matter.

**The rule (W72's second half), prototyped** in `/tmp/sim-aisle/rules_b.py` (`AisleRule`, grouping `waisle`): an
aisle is held for a vehicle while another vehicle stands on one of its zone's nodes, or while another vehicle's
confirmed mission has its rack service still to do there (an A mission until concluded, a B mission until picked up).
An A request takes the storage slot's first slot outside the held aisles, a B request the retrieval slot's first pallet
outside them; when only the rule leaves a request unserved the slot answers `Wait(now + 1)`, the prototype's stand-in
for a trigger "a vehicle left an aisle".
- Alone (no zone) it is not enough: a rest move crosses the aisle behind a mission (SR-01 shared 50/50 and 49/50), and
  in a transverse warehouse the entry link serves two aisles.
- With W72 it removes every remaining deadlock (0 of 450) and most traffic waits:

| Family | Orders completed, W72 / W72 + rule | A mission (s) | B mission (s) | Traffic waits per run |
|---|---|---|---|---|
| SR-01 as specified, spacings | 3.70 / 3.52 | 30.5 / 27.0 | 58.9 / 55.9 | 19 / 3 |
| SR-01 `N_B = 2`, spacings | 3.72 / 3.66 | 33.5 / 26.6 | 58.3 / 49.5 | 33 / 1 |
| SR-01 shared, spacings | 3.72 / 3.68 | 38.4 / 27.2 | 47.4 / 46.5 | 24 / 5 |
| SR-03A, spacings | 5.55 (47 runs) / 5.82 | 58.0 / 49.5 | 75.4 / 57.7 | 90 / 44 |
| SR-03A, seeds | 7.00 / 7.00 | 59.3 / 49.1 | 78.0 / 57.5 | 116 / 53 |
| SR-03A, random demand | 6.76 (45 runs) / 6.44 | 63.0 / 50.8 | 72.9 / 55.9 | 110 / 40 |
| SR-04, five days | 48.06 / 48.06 | 66.5 / 35.2 | 128.6 / 101.7 | 2,860 / 753 |

  Mission times fall because the waiting moves from the network to before the assignment. The loss of orders in the
  one-hour scenarios (5 % in SR-01 as specified, 7 % in SR-03A with random demand against the standard policy's 6.94)
  is partly the prototype's: it holds an aisle from the confirmation of an A mission, before its pick-up at the line,
  and it polls every second.
- Recommendation: add it to the reference policies, as W72's second half says. Plan 4's survey expects no deadlock
  of SR-03A over 201 seeds under `WaitOnly`; with the zone alone my three families give 8 of 150.

**What W72 costs.**
- SR-01 as specified: orders 1 to 3 still complete at 2052.3, 2653.9 and 3252.3 and are assigned at the same
  instants. A missions take 27.8 s for 26.5 s, B 57.4 s for 57.7 s. The first event of the 171 that moves is
  `traffic.wait_ended` of mission A2 at 658.8, was 652.5 (the test stops there; stage 5b's fixture in `cdb6e743`
  moves 45 events, A-1's chain from that wait on, by 6.3 s). The rule that moves it: the corridor admitted the A
  vehicle on `L1` as soon as the B vehicle inside turned east (same direction, 652.5); the zone admits it when the B
  vehicle has left `W0:out` (658.8).
- SR-04: with the zone alone A missions take 66.5 s and B 128.6 s (the nominal values are 72.2 s and 85.8 s); the
  same orders complete in five days as with the rule.
- Plant tests that fail under the prototype (`/tmp/sim-aisle/pytest-plant-a2.txt`, 212 failed, 687 passed):
  - `test_network.py`: `test_generated_networks_are_sound` (200 cases: the count of zones), `test_ac49_sr01_network`
    (the zone `aisle:W0`), `test_sr03a_network` (the end aisles' capacities, 2 for 1);
  - `test_builder.py::test_the_names_refused_cover_every_entity_the_plant_makes` (2: the zones' names);
  - `test_sr01.py::test_sr01_order_1_matches_the_chronology` (the chain above); the horizon test passes;
  - `test_missions_b.py::test_ac32_a_held_node_is_waited_for_on_the_same_route` (646.1 for 641.6) and
    `test_round.py::test_a_joint_controller_that_leaves_a_vehicle_on_a_service_node_fails` (792.5 for 786.2);
  - `test_backbones.py`, five tests, below.
- The W71 residuals (`test_backbones.py`):
  - first (`test_four_vehicles_head_on_across_two_backbone_nodes_deadlock`): passes unchanged;
  - second (`test_a_waiter_whose_junction_is_full_closes_a_cycle_through_a_row`) and three more
    (`test_two_lane_backbones_break_the_waiter_cycle`, `test_a_leaver_and_a_waiter_pass_head_on`,
    `test_two_waiters_on_one_backbone_node_do_not_close_a_cycle`): the world cannot be placed, "cannot place W at node
    W0:in: aisle:W0 is fully reserved": their scripts start two vehicles inside aisle `W0` (`W0:0` and `W0:in`) and
    rest vehicles on `W0:out`. They are about rows and backbones; their starts have to move out of the aisle;
  - third (`test_three_vehicles_close_a_cycle_on_a_two_lane_backbone_node`): no deadlock any more. Its single-place
    neighbour is `W0:out`; with the zone Q waits on `B:5` and P on `B:3` for `aisle:W0` (from 11.6 and 12.0), V
    leaves at 20, Q enters and rests on `W0:in` inside the zone, and P waits on `B:3` for the aisle to the horizon
    (traced: no failure, P in `traffic_wait` at 400, which the test's check of a quiescent end refuses). With W72 every single-place neighbour of a backbone node is entered under a hold-back (an aisle zone, a
    row zone or a dead end), so I expect no other example of the third residual as worded; I did not search for one.
- Gate scenarios under the prototype with `PlantInvariants` after every event: SR-03A 3600, 7 orders (loading ends
  1686.1 … 3486.1), 24,984 events checked; SR-01 3600, 3 orders; SR-01 `N_B = 2` 3600, 3 orders; SR-01 shared 3600,
  3 orders.

**Options B alone, C, D, E** (measured before they were dropped).
- B alone: the table above. It holds where no rest move crosses an aisle and each aisle has its own entries (SR-01
  `N_B = 2`, SR-04).
- C, the standard policy as reference: fails 27, 18 and 18 of 50 in SR-03A and 48 of 50 in SR-04's first five days.
- D, a generic change (`revlast`: a holder that claims its corridor again in the other direction is blocked only by
  the holders that took it after it): removes shape 2 only (SR-01 shared 31 to 16 and 33 to 15 of 50), nothing else.
- E, accept the limit: SR-03A and SR-04 fail in every run under `WaitOnly`.

## 4. What remains unknown

- The reference policies of plan 4 (random storage draws, the row rule) were not run: they do not exist yet.
- A longitudinal warehouse with internal cross aisles, and a transverse one with two or more: the zone rule above
  covers them, no scenario has them and none was run.
- Vehicles of positive length were not run.
- Whether another example of W71's third residual exists under W72 (none searched).
- Stage 5b's later, uncommitted changes (`plant/holders.py`, `plant/network.py` at 19:45) were not looked at.

## 5. SR-04 over its whole horizon, and stage 5b's commits

SR-04 under the prototype (`azone,end2,nocorr`), `WaitOnly`, test policies, my drawn demand (exponential spacing of
mean 3600 s, lead uniform on [172800, 345600] s), to 3,196,800 s, bounded by 100 million steps and 55 minutes:

| Seed | Outcome | Orders completed / issued | Missions A / B / C | A (s) | B (s) | C (s) | Traffic waits | Steps | Wall (s) |
|---|---|---|---|---|---|---|---|---|---|
| 20261129 | reaches the horizon | 815 / 884 | 26,961 / 26,946 / 26,895 | 66.5 | 127.8 | 56.8 | 46,550 | 7,347,179 | 371 |
| 20261130 | reaches the horizon | 820 / 881 | 27,126 / 27,126 / 27,063 | 66.2 | 127.5 | 56.9 | 46,656 | 7,391,172 | 370 |
| 20261131 | reaches the horizon | 804 / 876 | 26,565 / 26,565 / 26,532 | 66.2 | 127.8 | 56.9 | 46,005 | 7,254,614 | 366 |

No deadlock and no other failure. `PlantInvariants` was not on in these three runs (it was in the one-hour gates).

**Stage 5b's commits**, read in `.worktrees/warehouse` and run in my detached copy (prototype removed, the commit
checked out):
- `fbea3ec7` (`ReservationController(no_corridor=)`, node ids, empty by default) and `cdb6e743` (the zones, the
  two-lane end aisles, the builder passing `PlantNetwork.aisle_nodes()`): the same three changes as the prototype.
  Zone ids `aisle:W<k>`, members built the same way (each block's nodes, then its pairs), the same eight capacities
  in SR-03A. Difference in form only: the narrow no-corridor keyword instead of the prototype's id prefix.
- On `cdb6e743`, the nine families (450 runs) and SR-04's three whole horizons give, run by run, the same outcome,
  end time, steps, orders, event counts, mission times and wait time as the prototype (`compare.py`; 200 runs against
  `azone,end2,nocorr`, 250 against `azone,nocorr`, which is the same variant for a longitudinal warehouse). So the
  counts of section 3 are its counts: SR-03A 3, 0 and 5 of 50, SR-01 shared with random demand 3 of 50, all others 0.
  The four gate scenarios pass with its `PlantInvariants` (which now checks one vehicle per aisle zone).
- `f8cec899` (gate tests), `aa7db7e8` (documents), `69b8ee4d` (validation of `no_corridor` only): on `69b8ee4d` the
  eight one-hour families (400 runs) are identical to `cdb6e743`'s, and `tests/intralogistics/plant` with
  `tests/intralogistics/test_lanes.py` pass in my copy: 983 passed (`/tmp/sim-aisle/pytest-plant-69b8ee4d.txt`).
- Not checked: the generic benchmarks the ruling names (`layout_safety.py`, `lane_safety.py`), the whole suite, the
  wording of the documents.

## Files

`/tmp/sim-aisle/`: `probe.py` (one run, one JSON line), `batch.py` (families, four workers), `summary.py`,
`rules_b.py` (the rule), `prototype-all-variants.diff`, `results/*.jsonl` (baseline, remedy-a, remedy-b, remedy-d,
remedy-ac, a2, a2-rule, w72-cdb6e743, w72-69b8ee4d, gate-w72-cdb6e743, sr04-full-*), `compare.py`, `trace-*.txt` (event trails), `pytest-plant-a2.txt`, `pytest-intralogistics-nocorrall.txt`.
