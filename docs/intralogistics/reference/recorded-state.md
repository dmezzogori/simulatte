# Recorded state

This page lists the state that each entity of a transport model records: the fields you find in a trace, in
Studio's Inspector under "Recorded fields", and in `Trace.state_at((t, seq))`. Use it when you read a recorded run or
write a tool that does.

Recording and reading a trace are described in [Record and replay a trace](../../observe/traces.md),
and what Studio draws from these fields in [Reading the map](../../studio/reading-the-map.md).

## What is recorded

Every state change is an event that carries the fields it changes. A trace recorded at the `full` level holds
the initial state of every entity and the changes, so the state at any instant can be rebuilt. The fields are
kept up to date whether or not anything observes the run.

Pallets, missions and transport requests are plain objects, not entities. What happens to one is in the
events and in the fields below: a vehicle's `pallet` and `mission`, a holder's `pallets`, a coordinator's
`requests`.

Every entity also records a `label`.

## Vehicles and fleets

| Entity | Field | Value |
|---|---|---|
| `agv` | `node` | the id of its node, or null |
| `agv` | `state` | one of the eight [vehicle states](fleet-and-missions.md#states) |
| `agv` | `fleet` | the id of its fleet, or null |
| `agv` | `heading` | the direction of the last arc it travelled, or null after placement |
| `agv` | `motion` | the curve of the move under way, which Studio plays back; null at rest |
| `agv` | `battery`, `battery_capacity` | its level as last accounted, and its capacity, written once; null without a battery |
| `agv` | `pallet` | the id of the pallet on board, or null |
| `agv` | `mission` | `{id, pallet, origin, destination, state}` of the mission in progress, or null |
| `agv` | `queue` | the ids of its confirmed missions not started |
| `agv` | `wait` | `{since, node, resources, blockers}` while a traffic wait is open, else null |
| `agv` | `route` | `{nodes, destination, reason}` of the travel under way, else null |
| `fleet` | `waits`, `stuck_waits`, `deadlocks` | counters from the start of the run |
| `coordinator` | `requests` | the ids of the open transport requests, in opening order |

- The blockers of a `wait` are those named when the wait started.
- The position along a `route` is not recorded: a reader finds the vehicle's node or arc in `nodes`.
- `battery` is the level at the vehicle's last battery event. Idle power drawn since then is not in it.
- A vehicle that belongs to no fleet counts in no fleet's counters.

## Holders

Every holder that keeps pallets records the same four maps, keyed by position id:

| Field | Maps a position to |
|---|---|
| `pallets` | the id of the pallet it holds |
| `skus` | that pallet's SKU |
| `reserved` | the mission that will bring a pallet |
| `exits` | the mission that will take its pallet |

| Entity | Also records |
|---|---|
| `buffer`, `stand` | `capacity` |
| `rack` | `serving`, position to the vehicle serving it; and the constants `capacity`, `levels`, `sides`, `verticals`, `places_per_span`, `bay_width`, `depth`, `aisle_width` |
| `staging_area` | the constants `capacity`, `rows`, `columns`, `drop_off`, `pick_up` |
| `truck` | `capacity`, its `dock`, and `inside`, the vehicle inside or null |
| `dock` | `truck`, the truck at it or null; `length` and `width`. A dock keeps no pallets and has none of the four maps |

A constant is written once, in the initial state, and no event changes it.

## Parking areas and charging stations

| Entity | Field | Value |
|---|---|---|
| `parking_area` | `parked`, `reserved` | the vehicles parked, and those with a place reserved |
| `parking_area` | `capacity` | its places, written once |
| `charging_station` | `slots_in_use` | the places taken |
| `charging_station` | `reserved`, `queue` | the vehicles with a place reserved, and those queued |
| `charging_station` | `slots` | its places, written once |

## Traffic resources

Every node of the network is an entity, under any traffic controller. `segment` and `zone` entities exist
only under `ReservationController`, and under free flow a node's `reserved_by` stays empty.

| Entity | Field | Value |
|---|---|---|
| `node` | `x`, `y` | its coordinates |
| `node` | `agvs` | the vehicles located at the node, in arrival order |
| `node` | `reserved_by` | the vehicles that hold the node |
| `segment` | `source`, `target`, `length` | its two nodes and its length |
| `segment` | `forward`, `backward` | the vehicles that hold it in each direction |
| `zone` | `rule` | `exclusive` for a declared zone, `same_direction` for a corridor |
| `zone` | `capacity` | its capacity; null for a corridor |
| `zone` | `members` | for a declared zone, its nodes in id order, then its segments; for a corridor, its segments and the nodes between them, along the chain |
| `zone` | `reserved_by`, `orientation` | its holders and, for a corridor, the direction of travel |

A corridor is recorded as a `zone` entity. A model with staging areas has no corridor through their rows.

## The layout

The resolved layout, with the network and the placement of every entity, is recorded once at the start of
every trace. `Trace.layout` reads it. See [Layout files, stages and diagnostics](layout-files.md#traces).
