# The view's queries

This page lists every query of `View`, the object a decision slot receives in `decide(view)`. Use it while you
write a slot, to find what you can ask and what each answer means.

The view is read-only: it has queries and no command, and no random stream. It shows what a real control
system could know. [The decision round](../explanation/decision-round.md) explains when a slot is asked.

## Conventions

- Vehicles, requests and positions are returned as tuples, in a fixed order: vehicles by id, requests in
  opening order, positions by index.
- Where a query takes a node, a `Position` stands for the node it is served from.
- `fleet=None` means every fleet of the coordinator.
- Outside a slot, `coordinator.view` is the same object.

## The round

| Query | Answers |
|---|---|
| `now` | the simulated time |
| `raised()` | the triggers raised for this round, as pairs `(trigger, subject)` |
| `fleets()` | the coordinator's fleets |
| `requests()` | the open transport requests, in opening order |

## Vehicles

| Query | Answers |
|---|---|
| `idle_vehicles(fleet=None)` | the vehicles with nothing in progress, no queued mission and no charge |
| `ready_vehicles(fleet=None)` | the vehicles with nothing in progress and a queued mission that starts when the round's decisions end |
| `moving_vehicles(fleet=None)` | the vehicles on a rest or make-way move |
| `busy(agv)` | whether it has a mission in progress, is on a move that a `Send` started, or travels to a charge or charges |
| `charging(agv)` | whether it has a charge, from the decision until it leaves the station's node |
| `delayed(agv)` | whether it stands out the delay after a give-up; it goes on by itself |
| `queue(agv)` | its confirmed missions not yet started |
| `node(agv, *, pick_up=None)` | the node its next travel starts from: where it stands, or where a moving vehicle would stop |
| `level(agv)`, `capacity(agv)` | its battery level now and its capacity; `None` without a battery |

Notes:

- `busy` is about work in progress. It is not the set of states that `utilization` counts, `BUSY_STATES`: a
  vehicle that charges is busy and is not utilised. See [States](fleet-and-missions.md#states).
- `idle_vehicles` and `ready_vehicles` leave out a vehicle that has no node.
- `idle_vehicles` also leaves out, until the round's decisions end, a vehicle for which a `Stay` was applied
  in this round.
- `ready_vehicles` leaves out a vehicle whose charge waits for a place and one in the delay after a give-up.
- `moving_vehicles` may hold a vehicle with a queued mission. `Assign(after=None)` to it is refused with
  `vehicle_busy`; `Assign` with `after` set to the last mission of its queue is accepted.
- `node(agv, pick_up=position)` gives the start node for a mission that picks up at `position`. It differs
  from `node(agv)` only for a moving vehicle that would stop on the junction of the staging row that the
  mission enters.
- `level` includes the idle power drawn since the battery was last accounted.

## Rest and make-way

| Query | Answers |
|---|---|
| `on_service_node(agv, node=None)` | whether the vehicle stands, or `node` is, on a node where no vehicle may rest; always false under free flow |
| `standard_target(agv, *, parking=True)` | the node of the standard search for a resting vehicle, or `None`; `parking=False` leaves the parking areas' nodes out |
| `made_way_from(agv)` | the nodes it made way from in its current chain of make-way moves |
| `move_returned(agv)` | the purpose of its last move, when that move ended at this instant on the node it started from; else `None` |
| `move_ended(agv)` | the purpose of its last move, when that move ended at this instant, arrived or given up; else `None` |

`standard_target` leaves out the nodes of the vehicle's make-way chain, the node of a parking area that is a
service node under a controller that enforces occupancy, and any node from which the vehicle
could not reach work already decided for it: the station of its queued or reserved charge, or the origin of
the mission whose retry delay it stands out. [The standard search](traffic.md#the-standard-search) says how
the node is chosen.

## Positions and pallets

| Query | Answers |
|---|---|
| `free_positions(holder)` | the free positions of a holder |
| `first_free(destination, agv=None)` | the first free position of a holder, or the position itself if it is free; with `agv`, the first at which the holder lets that vehicle drop off; else `None` |
| `pallets(sku=None, *, holder=None, available=False)` | the pallets at positions: of one holder in index order, or all in creation order; with `available`, only those that no mission takes and that have no open request |

`first_free` answers `None` for a holder that is no longer in the model, such as a truck that departed.

## Routes

| Query | Answers |
|---|---|
| `route_cost(agv, origin, destination, *, load_weight=0.0, purpose="travel", loaded=False)` | the cost that the fleet's router gives the route; `inf` without a route |
| `energy(agv, origin, destination, *, load_weight=0.0, loaded=False)` | the energy the vehicle is estimated to draw on that route; `inf` without a route, `0.0` without a battery |

- A cost is in the router's own unit. Compare it only with costs of the same router.
- `route_cost` returns a negative or NaN cost as the router gave it. The stock slots raise `ValueError` for
  one, naming the router.
- A position inside a staging row costs what the travel into the row costs. A node of a row that the vehicle
  is not in costs `inf`, and so does another position of the row the vehicle stands in; see
  [Rows of a staging area](traffic.md#rows-of-a-staging-area).
- The router is asked once per call in a model without staging areas, and up to twice in one with them. See [Routers](routing.md#the-cost-of-a-decision).

!!! warning "A route query fails the run for a vehicle with an empty battery"
    `route_cost`, `energy` and `standard_target` look at the vehicle's battery first. A vehicle whose battery
    is empty ends the run with `battery_depleted`. [Batteries](fleet-and-missions.md#when-an-empty-battery-fails-the-run)
    has the rule and its one exception.

## Stations and parking

| Query | Answers |
|---|---|
| `stations(fleet)` | the fleet's charging stations |
| `station_use(station)` | a `StationUse(occupied, reserved, queued, places)` |
| `parking(fleet)` | the fleet's parking areas |
| `parking_free(area)` | the places available: its capacity less the vehicles parked and the places reserved |
