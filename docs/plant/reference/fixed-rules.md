# Fixed rules

The plant applies a set of physical rules itself, whatever your policies decide: how pallets are produced, stored,
staged and loaded, what a vehicle and a mission may do, and how traffic is constrained. This page is the reference
for those rules. Every decision they leave open is taken by a [slot](slots.md) that you fill.

Read the [plant warehouse overview](../index.md) first. [Geometry and node ids](geometry.md) names the
places these rules refer to.

## Terms

| Term | Meaning |
|---|---|
| Order | a request for 1 to 33 pallets, loaded onto one truck; never split or merged |
| Batch | an order and one of its SKUs: the production of that quantity, on one line |
| Pallet | an identified object of one SKU, not a stock counter |
| Available pallet | at its position, with no commitment and no exit reservation |
| Commitment | membership of a pallet in an order, from the confirmation of its B mission; it holds through the delivery |
| Reservation | an exclusive claim, by a confirmed mission, on a pallet's exit or on a destination position |
| Mission | one pallet from its position to a destination with one vehicle: type A (line to rack), B (rack to staging) or C (staging to truck) |
| Mission start | the start of the unloaded travel to the pallet, or of the pick-up when the vehicle is already there; a confirmation is not a start |
| Operational wait | a started mission that waits for something other than traffic; not an error |

## When the rules apply

At each instant the physical updates come first: services and travels that end, pallets created, positions and
places freed. Then, once per settle pass and before any slot is asked, the plant assigns production batches to
lines and then admits trucks to docks. The [decision round](slots.md#the-decision-round) follows.

## The run

- A run starts empty: no order, pallet or truck, the lines free, the vehicles in their parking areas with
  `initial_charge × E_max`.
- It lasts from 0 to `t_1 = warm_up + observation_duration`. Events at `t_1` are not processed and nothing is
  completed at the end: production in progress stays open, and a truck that holds all its pallets but whose
  vehicle has not left it is not complete.
- Every random draw comes from a named stream of the environment, one for each purpose:
  `demand.interarrival`, `demand.composition`, `demand.lead_time`, `demand.deviation`, `plant.line_choice`, and
  `policy.<slot>` for a policy that draws. Changing a policy therefore changes no draw of the demand.

## Orders and production

An order has an issue time, a composition (its SKUs and quantities, in the order its batches are produced), an
appointment, a deviation of its truck's arrival, and a deadline. From them:

```text
release        = appointment − k
actual_arrival = appointment + deviation
```

- **Release.** An order becomes releasable at its release time. Releasable orders are served by appointment, ties
  by sequence number.
- **Batches.** Each (order, SKU) pair is one indivisible batch, made on one line, one pallet at a time. A line
  holds at most one batch and one finished pallet.
- **Assignment to lines.** While a line is free and a releasable order has a pending batch, the first such order
  gives its first pending batch, in composition order, to a free line. Once all batches of an order are assigned,
  those of the next releasable order follow without waiting for the earlier ones to finish.
- **Which line.** The line is drawn among the free lines sorted by index, one draw for each batch from the stream
  `plant.line_choice`: line `floor(u × n_free)` for a uniform `u`.
- **Pallets.** The line makes a pallet in the `pallet_production_time` of its SKU and puts it on its stand, where
  it waits for its pick-up. At the end of the pick-up the line starts the next pallet at once, even while the
  vehicle is still on the line's node. After the pick-up of the batch's last pallet the line is free.
- **A full warehouse.** A pallet that finds no free rack slot waits on its line, and the line waits with it.

Production needs no goods, no vehicle and no staging area, and commits no pallet to an order: a pallet of a SKU
can be shipped with any order that requests that SKU. No slot changes the sequence of batches.

## Pallets and commitment

- A position holds at most one pallet. A pallet leaves its position at the end of the pick-up's base time and
  reaches its destination at the end of the drop-off's base time.
- Pallets on a line feed fleet A only, pallets in racks fleet B only, pallets in staging fleet C only. Every
  pallet passes through the warehouse: there is no transport from a line to staging.
- **Commitment.** A pallet is committed to an order when its B mission is confirmed. Neither production nor an A
  mission commits one. For an order and a SKU, `residual = requested − committed`, never negative.
- A committed pallet passes through the five [commitment states](#commitment-states) below. Delivery does not
  decrement the committed count.
- **Revocation.** Revoking a B mission before its start releases the pallet's commitment and the mission's
  reservations. Replacing its pallet swaps it for an available pallet of the same SKU, and the committed count
  does not change. Revoking a C mission releases only its reservations: the pallet stays committed to its order.
- **Conservation.** For each SKU, after every event, the pallets created equal those on lines, in racks, on
  vehicles, in staging and in trucks, departed trucks included.

### Commitment states

| State | The pallet is | From |
|---|---|---|
| `in_rack` | in its rack slot, awaiting the pick-up of its B mission | the confirmation of the B mission, or the replacement that gave the pallet to it |
| `to_staging` | on board a vehicle of fleet B, towards its staging position | the end of the base time of the B pick-up |
| `in_staging` | in its staging position | the end of the base time of the B drop-off |
| `to_truck` | on board a vehicle of fleet C, towards the truck | the end of the base time of the C pick-up |
| `delivered` | in its truck, or gone with it | the end of the base time of the drop-off in the truck |

A committed pallet is in exactly one state, so for an order the counts over the five states sum to its committed
count. `view.commitment_states(order)` returns the counts, and `COMMITMENT_STATES` holds the five names in this
order.

## Racks

- Storage is single-depth and shared: any slot holds any SKU, one pallet at a time.
- A slot is free, reserved by a confirmed A mission, or occupied. An occupied slot may carry the exit reservation
  of a confirmed B mission; its pallet is still in stock. An A mission can be confirmed only to a free, unreserved
  slot.
- A slot becomes occupied, and the pallet's warehouse entry time is set, at the end of the drop-off's base time.
- All slots served from one aisle node, both sides and every level, share one exclusive service: one vehicle is
  served at a time.

**Services** run in a fixed sequence at constant vertical speeds. Horizontal and vertical motion never overlap.
For a slot at height `h`:

| Service | Sequence |
|---|---|
| A drop-off into a slot | lift loaded, `h / v_lift_loaded`; drop off, `t_dropoff_base`; descend unloaded, `h / v_descent_unloaded` |
| B pick-up from a slot | lift unloaded, `h / v_lift_unloaded`; pick up, `t_pickup_base`; descend loaded, `h / v_descent_loaded` |
| pick-up at a line, drop-off and pick-up in staging | the base time only |

At the ground level the vertical times are zero.

## Staging areas

Each staging area belongs to one dock, has 33 positions in 3 rows and 11 columns, and serves one order at a time.

### Assignment

- An order is **eligible** for an area when it has been issued, is not completed and has never been assigned.
- An order is assigned once in a run. An assignment is never revoked, and assigning the order again is an invalid
  decision, also after its area is freed.
- The assignment reserves only the area. It fixes the order's dock and its place in the dock's queue, and makes
  the order's needs visible to the missions slots. It selects and reserves no pallet.
- The area stays assigned until the last pick-up of its order by fleet C, even while it is empty. It is then free
  for another order.

When an order gets an area, and which, is decided by the [area assignment slot](slots.md#the-slots).

### Columns

The **expected positions** of an order of `q` pallets are the first `q` of this sequence: columns 11, 10, ..., 1,
and in each column rows 3, 2, 1. Column 11 is on the truck side. The last column used may be partial.

![A staging area of three rows and eleven columns that serves an order of 14 pallets. The expected positions are numbered 1 to 14 from column 11, on the truck side, back to column 7. Column 11 is the pick column: one of its pallets is already picked up. Column 10 is the open column: two pallets stand in it and its third position is reserved. Fleet B enters the rows on the warehouse side and fleet C on the truck side](../../assets/plant/staging-columns.svg)

<!-- Drawn by scripts/docs/plant_figures.py; a schematic, not a recorded frame. -->

*An area that serves an order of 14 pallets, with the expected positions numbered in their sequence. Column 10 is
still the open column, because the drop-off at position 6 is only reserved. Column 11 is still the pick column,
because two of its pallets are not picked up.*

- **The open column**, for drop-offs, is column 11 from the assignment. The next column opens when every drop-off
  expected in the previous one has happened. That is judged by the order's history, not by what stands in the
  area: a position that is only reserved does not count, and a pallet that fleet C has already picked up does.
- A B mission may be confirmed only to the first position of the sequence, in the open column, that is neither
  used nor reserved. Several B missions may be confirmed in the open column. A revoked B mission reopens its
  position.
- A position used by a drop-off of the order and then emptied is not used again for that order.
- **The pick column**, for pick-ups, is the column nearest the truck whose expected pick-ups are not all done. A
  C mission may pick only a pallet of that column that has no exit reservation, in any row. Fleet C may pick
  the pallets present while others of the column are still to arrive, and does not move on until the column is
  done.

### Rows

Each row is a lane that admits one vehicle at a time.

- A vehicle enters along its row from its fleet's side, B from the warehouse side and C from the truck side,
  serves its position and leaves by the side it entered. There are no row changes.
- Up to three vehicles are in an area at once, one in each row.
- A position that holds a pallet cannot be crossed. A mission whose path inside its row would cross an occupied
  or reserved position is refused at its confirmation. Under the column rules the path of a valid mission is
  always free.
- A B vehicle that has dropped off and has no mission must leave the area.

## The yard, docks and trucks

- **The yard.** Each order has one truck, which arrives at `actual_arrival` and waits in the yard: a queue of
  unlimited capacity outside the network. No truck is refused or leaves early.
- **The dock's queue.** Each dock keeps its orders in the order in which they were assigned to its areas.
- **Admission.** When the dock is free, only the first order of its queue whose truck has not entered is
  considered. Its truck enters if it is in the yard. If it is not, no later truck enters: a truck never overtakes
  an absent earlier one. Admission is checked when a truck arrives, when an order is assigned to an area of the
  dock, and when the dock is freed.
- A truck may enter while its area is still empty. It is loaded while fleet B is still staging.
- A dock holds one truck. A truck holds at most 33 pallets and accepts only pallets of its order.
- **One vehicle inside.** One vehicle at a time is inside a truck, under free flow too. A loaded C vehicle at the
  dock's node travels half the bed's length into the truck, `(13.6 / 2) / v_loaded`, drops the pallet off in
  `t_dropoff_base`, and travels back, `(13.6 / 2) / v_unloaded`.
- **Departure.** When the last pallet of its order is in the truck and the vehicle has left it, the truck leaves.
  At that instant, with no manoeuvring time, the order is complete, its `loading_end` is set and the dock is free.

The deadline is part of the order and does not move with the truck's actual arrival. The built-in generator sets
it to `appointment + loading_time_allowance`.

## Fleets

| Fleet | Carries | Lifts |
|---|---|---|
| A | line stands to rack slots | yes |
| B | rack slots to staging positions, entering a row from the warehouse side | yes |
| C | staging positions, entered from the truck side, into trucks | no |

**`management_AB`.** With `separate`, A and B are two fleets, and a vehicle serves only its own leg. With
`shared`, they are one fleet of one vehicle type with `N_A + N_B` vehicles, `fleet-AB`, and every vehicle is a
candidate for both legs. A and B must then have the same vehicle parameters.

**`management_C`.** With `shared`, any C vehicle may serve any truck. With `dedicated`, a C vehicle serves only
one truck from its first confirmed mission for it, and no other C vehicle serves that truck, until the truck
leaves or the vehicle is sent to charge. The plant applies the dedication when the mission is confirmed; your
slot does not.

**At the start** fleet A is in the parking area of interface A, fleet B in that of B and fleet C in that of C.
Under shared management the first `N_A` vehicles of `fleet-AB` are in the parking area of A and the others in
that of B.

**Parking and charging.** The parking area of an interface admits the fleet that starts there, and both areas A
and B admit `fleet-AB`. Stations A and B admit the vehicles of fleets A and B under either management; station C
admits fleet C only.

**Motion.** Vehicles move only on the network, with the acceleration and deceleration of their fleet, and take no
time to turn or reverse. A draining battery does not slow them.

## Missions

A mission moves one pallet from its position to a destination with one vehicle. Its states are `confirmed`,
`unloaded_travel`, `picking_up`, `loaded_travel`, `dropping_off`, `leaving`, `concluded`, and `revoked` for a
mission revoked before its start.

| Type | Concludes |
|---|---|
| A | after the descent that follows its drop-off |
| B | at the end of its drop-off |
| C | when the vehicle has left the truck |

**Confirmation is one transaction.** It checks, on the live state, the vehicle's fleet and compatibility; that
the pallet is at its position and available; that the destination is free and unreserved; that a route exists
from the vehicle's expected origin to the pallet and on to the destination; and the vehicle's queue. It then
reserves the pallet's exit and the destination, and for a B mission commits the pallet. If any check fails,
nothing changes. A route that exists but is blocked by vehicles at that moment does not fail the check.

By type, a confirmation also requires:

| Type | Requires |
|---|---|
| A | the pallet on a line's stand; the destination a free, unreserved rack slot |
| B | an order assigned to an area, with a residual of the pallet's SKU; the destination the position the [column rules](#columns) allow |
| C | the pallet in its order's pick column; the order's truck at its dock; a vehicle the dedication allows |

[Slots and triggers](slots.md#the-order-of-the-checks) lists the checks in their order, with the rule name of
each refusal.

**Queue.** A vehicle has at most one mission in progress and an ordered queue of confirmed ones. A queued mission
starts from its predecessor's destination when the predecessor concludes.

**Before its start** a mission may be revoked or reassigned to another vehicle, and a B mission may be given
another pallet of the same SKU.

**After its start** a mission is never revoked, reassigned, given another pallet or interrupted, by charging or
anything else, and a loaded vehicle never abandons its pallet. An unloaded vehicle may give up its travel to the
pallet when its traffic policy says so. The mission then returns to `confirmed` at the head of the queue, and
starts again after the retry delay unless it is revoked or reassigned meanwhile.

## Idle vehicles

- **The service-node rule.** Under congestion, a vehicle without a started mission may not stay on a
  [service node](geometry.md#service-nodes): a line, a node of a rack aisle, a staging position, a row's access
  node or junction, a dock, or a station where it is not charging. The rest slot must send it to a parking area
  or to a node that is not a service node; a `Stay` there is an invalid decision.
- A move to a parking area or out of another vehicle's way does not make the vehicle busy. When a mission or a
  charge is confirmed for a vehicle on such a move, the move ends at the first node where the vehicle can stop,
  and the mission or the charge starts from there.
- A parking place is reserved when the move to it is confirmed, taken on arrival and released when the vehicle
  has left. A move to a parking area with no free place is invalid.
- A vehicle that travels to a station, waits for a place of one or charges receives no new mission until it has
  left the station.

## Traffic

Under congestion, the default, a traffic controller enforces the [capacities](geometry.md#capacities) of nodes and
connections. A vehicle that cannot advance waits in `traffic_wait`, holding what it already has.

**One vehicle per staging row.** Each row is a zone of capacity 1 over its access nodes and positions. A vehicle
that finds the row held waits on the node before the row's junction, never on the junction or the access node,
so the row's way out stays free.

**One vehicle per rack aisle.** Each rack aisle is a zone of capacity 1, named `aisle:W<k>`. A vehicle that finds
the aisle held waits outside it, on the node before the aisle's junction. The plant enforces this whatever your
policies decide, so no policy can put two vehicles inside an aisle.

In a transverse warehouse that vehicle waits on an end aisle, which is why
[those aisles need two lanes](known-limits.md#a-transverse-warehouse-needs-two-lane-cross-aisles).

**Routes.** A route uses existing arcs and never crosses an occupied staging position. Inside a staging row the
route is the row's own path.

**Passing.** On the two-lane arcs of the backbones and of the cross and end aisles, vehicles going opposite ways
pass each other. With `network.passing_speed` set, a vehicle granted such an arc while a vehicle going the other
way holds it crosses the arc more slowly; [Traffic control](../../intralogistics/reference/traffic.md#passing-speed)
states the rule. A vehicle at rest on a two-lane node holds nothing behind it, so passing it costs nothing.

Two point vehicles pass free. When a point vehicle meets one with a body, the slowed stretch is half the body's
length plus gap, and the vehicle granted the arc second is the one slowed, whichever of the two it is. Routes, the
sizer and the energy reserve of `EnergyAware` do not anticipate passing.

**Reactions.** What a blocked vehicle does is decided by the traffic policy you choose; see
[choosing a traffic policy](../explanation/traffic.md#choosing-a-traffic-policy). For every policy, a loaded
vehicle never gives up, and a deadlock that the policy does not resolve [fails the run](failures.md).

### Free flow

`network.congestion = False` selects free flow: vehicles never wait for one another in circulation, so node and
connection capacities and the zones of rows and aisles are not enforced, and no deadlock occurs.

The rules that are not circulation still hold: one pallet per position, every reservation, the exclusive service
at a rack node and inside a truck, one truck per dock, and the places of parking areas and stations. A vehicle
that arrives while another is being served waits in `operational_wait`.

!!! warning "The service-node rule is not checked under free flow"
    A `Stay` on a service node is accepted, so a vehicle may rest in an aisle, in a row or at a dock. A policy
    that reads `held_aisles` or `held_rows` then sees that aisle or row held for as long as the vehicle rests
    there. [Known limits](known-limits.md#free-flow-with-a-rest-slot-that-stays) shows how this stops a plant
    without a failure.

## Energy and charging

With `energy.battery` inactive nothing drains and no vehicle charges. With an active battery:

- **Drain.** Only horizontal motion drains: `consumption_by_meter × distance`, the same loaded and unloaded.
  Inside a truck the distance is the bed's length, 13.6 m, for each pallet. Waiting, services, lifting and
  standing consume nothing.
- **Depletion.** A drain that would take a level below zero fails the run with `battery_depleted`. Nothing is
  clamped, and no vehicle is moved or recharged to hide it.
- **Decision points.** The charging slot is asked when a vehicle becomes idle (every vehicle at the start, after
  a mission with no queued successor, after a charge) and before a queued mission starts. A mission given to a
  vehicle on a rest or make-way move starts where the move ends, with no decision point before it.
- **A charge** names a station that admits the vehicle's fleet and a level `until`, a fraction of `E_max` above
  the vehicle's present level and at most 1. The vehicle travels to the station, takes its place on arrival and
  charges for `(until × E_max − level on arrival) / charging_rate` without interruption.
- **After a charge** the vehicle is idle on the station's node and still holds its place, which is released only
  when the vehicle has left the node. The rest slot must move it.
- **A full station.** A charge that names a station with no free place records a request, served first in first
  out. The vehicle waits in `charging_wait` and may not stay on a service node meanwhile.
- **Fleet C.** A C vehicle sent to charge has its unstarted C missions revoked, their pallets staying committed
  to their orders, and loses its dedication. An A or B vehicle keeps its queued missions.

No policy interrupts a started mission to charge, and the plant does no energy planning of its own.
[Reference policies](policies.md#charging) says what each charging policy guarantees.

## What the model leaves out

- The topology is fixed: lines, one block of racks, staging areas, docks, three interfaces, parking and charging
  below.
- Orders have 1 to 33 pallets, a vehicle carries one pallet, and a staging area has 3 rows by 11 columns whatever
  the order size.
- Two vehicles that meet on a two-lane arc pass each other without moving sideways, and no rule checks their
  width. Passing costs time only through `network.passing_speed`; see [passing](#traffic).
- Trucks spend no manoeuvring time, and the yard has no geometry.
- Not modelled: battery swap, consumption while lifting or idle, diagonal movements in the interfaces, parking
  areas at positions given by hand, a slot that chooses which truck enters next, revocation of an area
  assignment, and a battery check before a mission.
