# Known limits

This page lists the limits of the transport model that you can meet in a run: what you see, when it happens
and what to do about it. Read it when a run deadlocks, a vehicle waits for ever or a battery empties, and
before you design a network for `ReservationController`.

[The traffic model](../explanation/traffic.md) explains the terms used here. The limits of the plant warehouse
are in [its own page](../../plant/reference/known-limits.md).

## Traffic

### Head-on at a node with room for two

- **What you meet.** Two vehicles deadlock head-on at the end of a corridor or of a dead-end branch, although
  the node there has capacity for both. Under the standard policy one steps aside; under `WaitOnly` the run
  fails.
- **When.** The passing place is made only by a node capacity above 1. A vehicle that cannot enter a corridor
  or a branch waits one node before it, not on the roomy node.
- **What to do.** Make the passing place a siding, or an arc declared with `passing=True`.

### Make-way does not cascade

- **What you meet.** Stuck waits, and deadlocks that no reaction resolves, on a small network.
- **When.** An idle vehicle that blocks a wait has no free node to go to, because its neighbours are held by
  other idle vehicles. Idle vehicles are not asked to move in a chain.
- **What to do.** Give the fleet parking areas off the main routes, node capacities above 1, or one-way loops.

### A vehicle longer than the last leg to its rest

- **What you meet.** A wait that stays stuck to the end of the run, behind an idle vehicle.
- **When.** A vehicle's `length + min_gap` exceeds the last leg of its route to a rest or make-way target. It
  rests with its tail on the node before the target, which a waiting vehicle may need.
- **What to do.** Check that the legs into parking areas and other rest targets are longer than
  `length + min_gap`. This keeps the tail off the node before the target; it is not a guarantee.
  `benchmarks/lane_safety.py` draws worlds with vehicles longer than their legs.

### A make-way move onto another fleet's parking

- **What you meet.** A vehicle rests on the parking node of another fleet, and a vehicle of that fleet finds
  less room than its reservation counted on.
- **When.** Several fleets share a network, and the nearest free node for a make-way move is that parking
  node.
- **What to do.** No rule prevents it. Allow for it when you size a parking area on a network that fleets
  share.

### A late grant costs one stop

- **What you meet.** A vehicle slows down or stops at a node and starts again, with no wait reported.
- **When.** A claim is granted after the vehicle has entered an arc on which it already brakes for the end of
  what it holds.
- **What to do.** Nothing is wrong. The cost is at most one braking and one acceleration per such node, and
  it shrinks with `block_length`.

### Starvation at the end of a corridor

- **What you meet.** A vehicle waits a long time to enter a corridor against a stream of oncoming vehicles.
- **When.** The fairness rule lapses while a vehicle that does not hold the corridor rests on a place of the
  node where the vehicle waits.
- **What to do.** Keep idle vehicles off corridor ends: parking areas, and a rest slot that uses them.

### A stuck wait reported late

- **What you meet.** `traffic.wait_stuck` comes later than the instant the wait became stuck, or not at all
  in a run cut by `until`.
- **When.** The policy asks for no review, as `WaitOnly` does, and the wait became stuck because its blocker
  moved on and came to rest.
- **What to do.** Read `blocked_time` as well as `stuck_waits`. `blocked_time` counts the wait in any case.

### The body through a reversal

- **What you meet.** Nothing in most models. The floor held by a vehicle that reverses is the last extent of
  the path it travelled, not a rigid body.
- **When.** Vehicles with a length reverse on the network.
- **What to do.** Prefer loops to reversals where the exact floor held matters.

## Staging areas

### Two-way aisles beside a row

- **What you meet.** A deadlock of three vehicles: one waits for a row, one is inside the row, and one in
  through traffic. The standard policy resolves it by a reroute; under `WaitOnly` the run fails.
- **When.** The aisle that a row's junction is on is two-way, and through traffic arrives from the side
  opposite to the waiting vehicle.
- **What to do.** Make the aisles one-way, with the rows the only two-way pieces. `benchmarks/lane_safety.py`
  counts the deadlocks by aisle style.

### Consecutive junctions

- **What you meet.** A vehicle that waits for one row blocks the way out of the row before it.
- **When.** The node before a row's junction is the junction of the next row.
- **What to do.** Put an aisle node between the junctions of consecutive rows.

### A junction with two neighbours

- **What you meet.** Two vehicles meet head-on on the aisle beyond a row, which under `WaitOnly` is a
  deadlock.
- **When.** A row's junction has only two neighbours. No corridor is derived through a row, and the chain
  that would have been one runs on past the junction, so that stretch of aisle has no corridor either.
- **What to do.** Put each junction on an aisle that runs on in both directions, so that it has three
  neighbours.

### A vehicle left on a junction

- **What you meet.** A vehicle waits for a row on that row's junction, and blocks the vehicle inside.
- **When.** A make-way move left the vehicle idle on the junction, and it is given a mission into that row
  before the rest slot moves it. A vehicle that steps aside along an aisle can also wait on a junction for its
  next node.
- **What to do.** No rule prevents it. `StandardTrafficPolicy` resolves the deadlock that follows; under
  `WaitOnly` the run fails.

### A row held with no mission

- **What you meet.** A row stays held for a while by a vehicle that has nothing to do.
- **When.** The vehicle dropped off and has no way out yet, or its rest move waits in traffic on the row's
  access node.
- **What to do.** With the stock rest slots, nothing: the vehicle is asked again when a way opens. A rest
  slot of your own must ask again for a vehicle it could not move; see
  [Rest](decisions-and-rules.md#rest).

## Decisions

### A rest slot that parks at every idle

- **What you meet.** A run that never ends, with no failure: vehicles go back and forth between a parking
  area and the nodes they made way to.
- **When.** A rest slot of your own sends every vehicle raised `VEHICLE_IDLE` to park, including those that
  have only ended a make-way move.
- **What to do.** Leave a vehicle whose `view.move_ended(agv)` is not `None` where it is, unless it must move.

### Charged vehicles that never leave

- **What you meet.** A vehicle stands on a charging station to the end of the run, and requests stay open.
- **When.** The controller has a charging slot and no rest slot. A charged vehicle keeps its place until it
  leaves the node, and leaving is a decision of the rest slot.
- **What to do.** Give the controller `StayInPlace` or `NearestParking` as its rest slot.

### No energy planning

- **What you meet.** `RunFailure("battery_depleted")`.
- **When.** A vehicle charges only when the charging slot decides it: when it becomes idle, and before a
  queued mission starts. A threshold that leaves too little for the next mission, or for the way to a
  station, empties the battery on the way.
- **What to do.** Use `EnergyAware` with a `reserve` that covers the rest and make-way moves after a
  decision, or raise the threshold of `ThresholdThenFull`. See [Charging](decisions-and-rules.md#charging).

## Routing

### The standard search grows with the network

- **What you meet.** A slow run under `ReservationController` on a large network.
- **When.** Every rest move off a service node, make-way move and step aside asks the router about every
  candidate node. On a large network with many vehicles these searches can take most of the run time.
- **What to do.** Keep the built-in routers where you can: they answer the candidates of one origin from one
  search. `benchmarks/large_fleet.py` runs 100 vehicles on a network of 2,562 nodes and prints the wall time
  for each simulated second: run it to compare a router of your own with the built-in ones.

### The congestion-aware router is a heuristic

- **What you meet.** A route that is worse than the fastest one.
- **When.** The penalty is a snapshot of traffic at the instant of the request, and traffic changes while the
  vehicle travels.
- **What to do.** Compare it with `FastestRouter` on your own model over several seeds before you adopt it.

### Turn costs and the fastest route

- **What you meet.** A route that is not the fastest simple path.
- **When.** `FastestRouter` is used with `corner_speed` or `turn_time`: the search finds the least-cost walk
  and cuts its loops.
- **What to do.** Nothing in most networks. The difference appears only where the fastest walk would pass a
  node twice.

## Layout

### A buffer inside a lattice

- **What you meet.** A buffer drawn over the next aisle of the lattice.
- **When.** Its node is inside a lattice, where "away from the network" has no direction.
- **What to do.** Give it a position with `layout.place`.

### Headings that are not multiples of 90 degrees

- **What you meet.** Layout hashes that differ between two platforms for the same model.
- **When.** A rack, a staging area or a dock lies at an angle that is not a multiple of 90 degrees, or a
  placement is rotated by one.
- **What to do.** Compare runs across platforms by the digest of the run, not by the layout's `full_hash`.
