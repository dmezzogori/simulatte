# Routers

This page is the reference of routing: the three routers, which to choose, what a router of your own must do,
and what a decision costs in router calls. Use it when you set `Fleet(router=...)`.

You need [the traffic model](../explanation/traffic.md) only for the congestion-aware router.

## Which router

| Router | Minimises | Choose it when |
|---|---|---|
| `ShortestDistanceRouter()` | the summed length of the arcs | distance is what matters, or you have no reason to choose another. The default |
| `FastestRouter()` | the travel time of the vehicle that asks | arcs have speed limits, vehicles turn slowly, or speed depends on load or battery |
| `CongestionAwareRouter()` | the base router's cost plus a penalty for traffic now | traffic is heavy under `ReservationController` and vehicles should spread over alternative routes |

Pass a router with `Fleet(router=...)`.

## The interface

A router has one method, `route(request, view)`, which returns a `Route` or `None`.

| Type | Fields |
|---|---|
| `RouteRequest` | `agv`, `origin`, `destination`, `load_weight=0.0`, `avoid=frozenset()`, `purpose="travel"` |
| `Route` | `nodes`, a simple path from the origin to the destination, and its `cost` |

- `purpose` is `travel` for the travel of a mission, or the purpose of a move without a pallet: `rest`,
  `make_way`, `charging` or `step_aside`, the move by which a traffic policy takes a vehicle out of a deadlock.
- `avoid` holds what the route must go around: the traffic resources of a reroute, and nodes, such as those
  of the staging rows the travel does not enter.
- A cost is in the router's own unit and is comparable only with costs of the same router.
- A router that finds no route for a travel that a fleet command validated raises `ValueError`: that is a
  defect of the router or the model, not a failure of the run.

## ShortestDistanceRouter

`ShortestDistanceRouter(*, max_states=1024)`

Minimises the summed travelled length of the arcs. Ties break by node id.

## FastestRouter

`FastestRouter(*, max_states=1024)`

Minimises the time of the request's vehicle.

- An arc costs `length / min(v_max, speed_limit)`, with the limits of the vehicle's speed profile for the
  request's load and the battery level now. A profile without limits is asked for its `travel_time`.
- With `corner_speed` or `turn_time` on the vehicle type, a node costs its turn time plus the time lost
  slowing to the corner speed and regaining speed.
- The cost leaves out the acceleration from rest at the start and the braking at the end.
- With turn costs, the route is the least-cost walk cut to a simple path, which is not guaranteed to be the
  least-cost simple path.
- A request without a vehicle is routed by length.

## CongestionAwareRouter

`CongestionAwareRouter(base=None, *, wait_weight=1.0, horizon=60.0)`

A heuristic. `base` is a `FastestRouter` when none is given, and must be exactly a `ShortestDistanceRouter`
or a `FastestRouter`: a subclass raises `TypeError`.

It adds to each leg `wait_weight * w * exp(-t / horizon)`. `t` is the cost accumulated when the search reaches
the leg. `w` is the largest, over the leg's resources that are closed to the vehicle now, of
`(blocking holders + pending claims) * mean hold time` of the resource.

- The penalty is a snapshot of traffic at the instant of the request. The route is a good one, not the best
  one, and can be worse than the base router's.
- With `wait_weight=0`, for a request without a vehicle, and under `FreeFlowController`, it equals its base.
- Under this router, `StandardTrafficPolicy(max_detour=)` compares costs that include penalties, so it no
  longer bounds a detour in time.

## Purity

A router calls the functions of the speed profile and of the vehicle type for arcs and turns that are never
travelled, and reuses their results. They must be pure; [Pure functions](fleet-and-missions.md#pure-functions)
lists them.

## max_states

`ShortestDistanceRouter` and `FastestRouter` keep the searches they have made and continue a kept search when
the next request can use it; the answers are the same as without it. `ShortestDistanceRouter` keeps one
search per origin, and `FastestRouter` one per origin and per value of what its times depend on, such as the
vehicle's maximum speed. A request that avoids something is searched afresh and not kept.

`max_states` is the most searches a router keeps on one network, 1,024 by default, the least recently used
discarded first; `0` keeps none. A router that serves several environments keeps up to that many for each, as long
as the environment's network exists. Lower it when memory matters on a large network.

## The cost of a decision

The stock slots rank candidates by route cost and ask the router for each candidate.

| Slot | Asks for |
|---|---|
| `NearestIdle`, `RoundRobin` | each idle vehicle's route to the pallet and from there to the destination: two requests per candidate |
| `NearestParking` | the vehicle's route to each parking area with a place available |
| `ThresholdThenFull`, `EnergyAware` | the vehicle's route to each station |
| a rest or make-way move through the [standard search](traffic.md#the-standard-search) | a route to every candidate node of the network |

With the built-in routers the candidates asked from one origin share one search. A router of your own, and a
`CongestionAwareRouter` request that carries a penalty, pay one search per candidate, which on a large network with
frequent decisions can dominate the run time.

`benchmarks/large_fleet.py` runs 100 vehicles on a network of 2,562 nodes under `ReservationController` and
is the place to measure a router of your own.

## A router of your own

Any object with `route(request, view)` is a router.

- Return a simple path along the graph's arcs from `request.origin` to `request.destination`, or `None`. Any
  other route raises `ValueError` where it is checked.
- Return a cost that is a `float` or an `int` and not NaN. The stock slots raise `ValueError` for a negative
  or NaN cost.
- Honour `request.avoid`, resources and nodes: reroutes and the routes around staging rows depend on it.
- Read the graph from `view.graph`. `LayoutGraph.outgoing(node)` gives the arcs leaving a node with their
  targets, each arc with its `speed_limit`, and `graph.length(u, v)` the travelled length.
- If the router keeps results between requests, key them by everything the answer depends on, keep nothing
  read from traffic, and bound what is kept.

A router need know nothing of the rows of a staging area. The fleet asks it for the whole route, the way into
the row included, and takes the answer when it crosses rows only by the ends the travel uses. Otherwise it
asks once more, with the other nodes of the rows in `avoid`. See [Rows of a staging area](traffic.md#rows-of-a-staging-area).
