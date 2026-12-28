---
name: simulatte-intralogistics
description: >
  Use when building, configuring, debugging, or running intralogistics
  simulations with Simulatte. Trigger whenever code imports from
  `simulatte.intralogistics`, references intralogistics classes
  (Fleet, Coordinator, Controller, AGV, Buffer, Stand, Rack, StagingArea, Dock,
  Truck, Pallet, Mission, LayoutGraph, ChargingStation, ParkingArea), or code imports from
  `simulatte.intralogistics.plant` (PlantConfig, build_plant, size, PlantController, DemandTrace, PlantKPIs,
  builtin_demand, prepare_demand, plant_controller, REFERENCE_POLICIES), or the
  user asks about pallet transport,
  AGV fleet management, material transport, or layout design in a Python
  project. Also trigger when the user mentions decision slots (dispatch, rest,
  charging), transport requests, missions, AGV battery management, traffic
  control, deadlocks, routing, or a RunFailure in an intralogistics context.
---

# Simulatte Intralogistics Guide

The `simulatte.intralogistics` subpackage models the transport of individual
pallets between holders (buffers, stands, racks, staging areas, docks with trucks) by AGV fleets. It is a standalone subsystem:
no dependency on the production-planning side (ShopFloor, ProductionJob, etc.).
Python 3.12 or later and `simpy>=4.1.2`.

Read `references/api-reference.md` (in this skill's directory) for exact
constructor signatures, parameter types, and method listings.

For production-planning simulations (job-shop, release policies, dispatching),
use the `simulatte:dev` skill instead.

## How the layer is built

- **Pallets** are plain objects (`pallet-<n>`) held in **positions** of a
  **holder**. `Buffer` is the generic holder: positions served from one node,
  optionally an endless source (refills each position) or sink (removes each
  pallet). `Stand` is one position at one node. `Rack` serves slots by span,
  place, side and level from the aisle node of each vertical, with a lift and a
  descent above the floor. `StagingArea` is a grid whose rows are lanes. `Dock`
  and `Truck`: a truck of `capacity` positions loaded from the dock's node, one
  vehicle inside at a time.
- A **mission** moves one pallet from its position to a destination position
  with one vehicle. A **Fleet** owns the vehicles of one `AGVType` and five
  commands (`assign`, `revoke`, `replace_pallet`, `send`, `charge`). It takes
  no decision. A command validates completely, and either applies or raises
  `InvalidDecision(rule, message)` and changes nothing.
- One **Coordinator** per environment owns the fleets, the open transport
  requests and the decision round. At the end of each instant at which
  something happened (a request opened, a vehicle idle, a place freed, ...) it
  asks a **Controller** of three **slots** (charging, dispatch, rest) for
  decisions, validates each one and applies it before asking for the next.
- A decision that breaks a rule, an unresolved deadlock, a battery drained
  below zero, or an instant that never settles ends the run with a typed
  `RunFailure` (`invalid_decision`, `deadlock`, `battery_depleted`,
  `stalled`) and a diagnosis. There is no stranded state.

## Understanding the request

| They want to...                              | Start here                              |
|----------------------------------------------|-----------------------------------------|
| Get a minimal pallet + AGV simulation        | `build_simple_system` (quick)           |
| Design a custom layout                       | Manual composition (layout first)       |
| Choose or write a dispatch, rest or charging rule | Decision slots section             |
| Add battery management and charging          | Fleet section + charging slot           |
| Model a whole production-plant warehouse (lines, racks, staging, docks) | Plant warehouse model section |
| Analyze fleet performance                    | Metrics section                         |
| Model congestion, blocking and deadlocks     | Traffic control section                 |
| Model a rack, a staging area or a truck      | Warehouse holders section               |
| Route by travel time or around congestion    | Routing section                         |
| Understand a failed run                      | Failures section                        |

## Quick setup

`build_simple_system()` declares a 5-node linear network on `env.layout` and
builds a source buffer `WH-A`, a sink buffer `WH-B`, two AGVs (named
`vehicle-<i>`), a charging station, a parking area, a fleet and a coordinator
whose controller is `Controller(charging=ThresholdThenFull(threshold=0.6),
dispatch=NearestIdle(), rest=StayInPlace())`. Good for smoke tests.

```python
from simulatte.environment import Environment
from simulatte.intralogistics import MissionState, build_simple_system

with Environment(seed=1) as env:
    system = build_simple_system(env)
    request = system.transfer()  # one pallet of the first product, WH-A to WH-B
    env.run(until=120.0)
    print(request.mission.state is MissionState.CONCLUDED)
```

`system.transfer()` raises `ValueError` when the source has no pallet of the SKU
left that no mission or request has taken. Entity names (buffers, charging
stations, parking areas, AGV ids, graph node ids) share one namespace per
environment and must not look like `<kind>-<n>` (`agv-0` is reserved for
generated AGV ids).

## Manual composition

Every environment has a layout, `env.layout`. For custom systems:

1. **Define nodes and arcs**, make a `LayoutGraph`, declare it with
   `env.layout.set_network(Explicit(graph))` before activation
2. **Define SKUs** (weight, volume)
3. **Create buffers** on node handles (`layout.node("ID")`), with `initial=`
   stock, or `source=` / `sink=`, and pick and put times
4. **Create an `AGVType`** (speed profile, battery) and the `AGV`s, one type per
   fleet
5. **Create facilities** (parking areas, charging stations); call
   `parking_area.arrive(agv)` before activation for vehicles that start parked
6. **Create the `Fleet`** with `graph=layout.graph()`, `vehicles=`,
   `parking_areas=`, `charging_stations=`, and optionally a traffic controller
   and a router
7. **Create the `Coordinator`** with the fleets and a `Controller` of slots
8. **Open transport requests** (`coordinator.request(pallet, destination)`) or
   call fleet commands after `env.activate()`, and run

Components take handles of the layout, never `Node` or `LayoutGraph` objects:
a concrete one raises `LayoutError`.

```python
from simulatte.environment import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    NearestIdle,
    NearestParking,
    Node,
    ParkingArea,
    SKU,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit

with Environment(seed=1) as env:
    a, b, p = Node("A", 0, 0), Node("B", 20, 0), Node("P", 10, 5)
    env.layout.set_network(Explicit(LayoutGraph([a, b, p], [Arc(a, b), Arc(a, p), Arc(p, b)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=10, source=[box], pick_time=4.0)
    dock = Buffer(env=env, name="Dock", node=env.layout.node("B"), capacity=10, sink=True, put_time=3.0)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=None,  # no battery: nothing drains
    )
    agvs = [AGV(env=env, agv_type=cart, initial_node=env.layout.node("P")) for _ in range(2)]
    park = ParkingArea(env=env, name="Park", node=env.layout.node("P"), capacity=2)
    for agv in agvs:
        park.arrive(agv)
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=agvs, parking_areas=[park])
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
    )
    requests = [coordinator.request(store.available(box), dock) for _ in range(3)]
    env.run()
    print([request.mission.concluded_at for request in requests])
```

Fleet commands (`assign`, `send`, `charge`) before activation raise
`LayoutNotReady`: call `env.activate()` first. Requests opened before
activation are decided at time 0.

See `references/api-reference.md` for all constructor signatures.

## Layout design

### Nodes and arcs

Nodes have string IDs and (x, y) coordinates. An arc's travelled length is the
distance between its nodes unless you pass `length=` (never shorter than that);
`speed_limit=` caps the speed on it and `passing=True` lets opposite traffic pass
on it under traffic control (more slowly when the controller has a `passing_speed`).

```python
a = Node(id="A", x=0, y=0)
b = Node(id="B", x=20, y=0)
c1 = Node(id="C1", x=40, y=0)
graph = LayoutGraph([a, b, c1], [Arc(a, b, bidirectional=True), Arc(b, c1, bidirectional=True)])

layout = env.layout
layout.set_network(Explicit(graph))  # once, before activation; a second call before preparation replaces the first
# Components take handles: layout.graph(), layout.node("A")
```

`Lattice(...)` and `Lanes(...)` are the other two declarations (see the layout guide). An arc between two nodes at the
same position is rejected: model a lift or a transfer point with a small offset and an explicit `length`. With
`corner_speed` or `turn_time`, put the offset along the direction of travel, so that the lift adds no turn.

### Layout rules

**All corridors must allow return trips.** If AGVs travel from one buffer to
another, they must be able to return. Use bidirectional arcs for main corridors.
One-way arcs work for bypass routes.

**Spread AGV starting positions.** Under `ReservationController` the AGVs
placed on one node must fit its capacity (1 by default; a parking area or
charging station on the node gives it its capacity), or activation raises
`RuntimeError`.

**A buffer is served from one node.** Its node is a service node: no vehicle may
rest on it under a traffic controller that controls occupancy. Put a source and
a sink on one node as two buffers.

**Physical fields exist after preparation.** `agv.current_node`, `fleet.graph`,
`controller.graph`, `buffer.node`, `station.node` and `area.node` raise
`LayoutNotReady` until `env.layout.prepare()` or `env.activate()`. They hold
canonical nodes: equal to the ones you declared and different objects, so compare
with `==`, not `is`. The resolved graph's arcs are one-way: a two-way arc is two
arcs with `bidirectional` false, so test for the way back with
`fleet.graph.arc_between(v, u) is not None`. Declaring the network after
activation raises `LayoutError`. On a network declared before activation, an
AGV, buffer, parking area, charger and a free-flow fleet with handles may be
added later; a fleet on a `ReservationController` must be built before
activation (`RuntimeError`). `env.step()` needs `env.activate()` first.

## Decision slots

The controller asks its slots in this order: charging, dispatch, rest. A slot is
an object with a `listens` attribute (a `frozenset` of `Trigger` members) and a
`decide(view)` method that returns one decision, `Wait(until)` (be asked again
at that time, later than now) or `None`. The round applies each answer before
asking again, and calls `decide` again while it applied something.

| Slot | Decides | Answers | Stock slots |
|------|---------|---------|-------------|
| `dispatch` | which vehicle carries which open transport request | `Assign(pallet, destination, agv, after=None, request=None)` | `NearestIdle`, `RoundRobin` |
| `rest` | what an idle vehicle does | `Send(agv, target, "rest")`, `Stay(agv)` | `StayInPlace`, `NearestParking` |
| `charging` | whether a vehicle charges now, where, to which level | `Charge(agv, station, until)` | `ThresholdThenFull(threshold=0.2, until=1.0)`, `EnergyAware(reserve=0.0, until=1.0)` |

Other decisions: `Revoke(mission)`, `ReplacePallet(mission, pallet)`. A custom
slot reads the `View` (`idle_vehicles`, `ready_vehicles`, `requests`, `pallets`,
`first_free`, `route_cost`, `energy`, `level`, `stations`, `parking`, ...); it
changes nothing, and its queries must be pure functions of the model's state.
`Trigger` has `REQUEST_OPENED`, `PALLET_CREATED`, `POSITION_FREED`,
`POSITION_FILLED`, `VEHICLE_IDLE`, `VEHICLE_READY`, `MISSION_RETURNED`,
`PLACE_FREED`, `WAY_FREED`, `TRUCK_ARRIVED` and `TIMER`.

```python
from simulatte.intralogistics import Assign, Trigger


class OldestFirst:
    listens = frozenset({Trigger.REQUEST_OPENED, Trigger.VEHICLE_IDLE})

    def decide(self, view):
        for request in view.requests():
            position = view.first_free(request.destination)
            idle = view.idle_vehicles()
            if position is not None and idle:
                return Assign(request.pallet, position, idle[0], request=request)
        return None
```

Rules to remember:

- **A slot has one pending `Wait`.** A `Wait` answered while an earlier retry of
  the same slot is pending schedules nothing; the slot is asked again at the
  earlier time.
- **An `Assign` of a pallet with an open request must name that request**
  (`request=request`), else the round fails with `request_mismatch`. A request
  closed by an `Assign` stays closed when its mission is revoked: open a new one.
  A direct `fleet.assign` of such a pallet is not refused; a sink that removes
  it then raises `ValueError`. Cancel the request first.
- **A charged vehicle holds its station's place until it leaves the station's
  node**, and takes no mission until then. Leaving is the rest slot's decision:
  the stock rest slots move it off, under any traffic controller. A model with
  charging and no rest slot keeps charged vehicles on their stations.
- **Stock rest slots** decide rest once, when a vehicle ends a mission or a
  charge: a vehicle that may stay and has just ended a move (rest, make-way
  or charging; `view.move_ended(agv)` is not `None`) is not decided again. A vehicle that
  must move (charged, or on a service node under occupancy control) goes to the
  standard-search node; when it has none the slot keeps it and answers `None`,
  never `Wait`, and asks again only when another vehicle releases what blocks it
  (`Trigger.WAY_FREED`) or a place is freed (`PLACE_FREED`). There is no timer
  and no `retry_after`. A traffic controller of your own that controls
  occupancy must call `Coordinator.of(env).released(agv, resources)` (if there is
  a coordinator) when it frees resources, or its kept vehicles wait for a `PLACE_FREED`. A vehicle
  queued at a full station is moved only off a service node, never to park. A
  rest slot of your own that parks a vehicle at every `VEHICLE_IDLE` sends one
  that made way back to the vehicles it made way for, which make way in turn,
  and the run can loop for ever without a deadlock.
- **The service-node rule.** Under a traffic controller that controls occupancy,
  `Stay` on a service node from which the standard search finds a node is an
  invalid decision (`stay_on_service_node`), and so is leaving an idle vehicle
  there when the controller has a rest slot. A vehicle whose last rest move ended
  at this instant where it started (`view.move_returned(agv) == "rest"`) may
  stay for that instant.
- **`View.moving_vehicles` may hold a vehicle with a queued mission** (one in the
  retry delay of a give-up moved out of the way, or one whose charge is queued at
  a full station moved off a service node). `Assign(after=None)` to it is
  refused `vehicle_busy`.
- A joint controller subclasses `Controller` and overrides `decide(view)`; it is
  called at every round and sets `self.asking` to its name.

`Coordinator(max_round_decisions=10_000)` and `env.settle_limit` (1,000) bound a
round and the passes at one instant; one more fails the run as `stalled`.

## Missions and commands

`fleet.assign(pallet, destination, agv, after=None)` reserves the pallet's exit
and the destination, and appends a mission to the vehicle's queue. States:
`confirmed`, `unloaded_travel`, `picking_up`, `loaded_travel`, `dropping_off`,
`leaving` (only where the holder has a leave phase), `concluded`, `revoked`. A
started mission cannot be revoked or reassigned. A revocation emits
`mission.revoked` and no `mission.state_changed`.

Rule names raised by commands: `unknown_vehicle`, `pallet_not_at_position`,
`pallet_taken`, `same_position`, `holder_retired`, `destination_not_free`,
`incompatible`, `vehicle_charging`, `vehicle_busy`, `queue_order`,
`unreachable`, `unknown_mission`, `mission_started`, `same_node`,
`parking_full`, `target_is_service_node`, `no_battery`, `unknown_station`
(also for a parking area of another fleet), `invalid_level`, `level_reached`;
and of the round: `stay_on_service_node`, `wait_not_later`, `request_closed`,
`request_mismatch`, `not_idle`.

`assign` and `charge` may name a vehicle on a rest or make-way move: the move is
interrupted and the new work starts where the vehicle comes to rest
(`fleet.start_node(agv, pick_up=)`). A mission whose unloaded travel gives up (traffic
policy `GiveUp(retry_after)`) returns to `confirmed` at the head of the queue;
the vehicle stands out the delay in `TRAFFIC_WAIT` and may be moved out of the
way meanwhile (the delay keeps running); a charge ends the delay. A loaded travel
never gives up. A charge's travel that gives up keeps its reserved place and
counts the give-up on the charge; the vehicle stands out the delay in
`CHARGING_WAIT` where it stopped, may be moved out of the way meanwhile, and its
travel starts again when the delay or that move ends (`view.delayed(agv)`; the
stock rest slots leave it where it is). A rest or make-way move that gives up ends with no delay; its
vehicle counts such give-ups until one of its moves arrives or one of its
missions concludes, and the traffic policy's `max_give_ups` bounds that count as
it bounds a mission's: past it, unless another reaction of the policy resolves
the deadlock, it stands and the run fails with `RunFailure(deadlock)`.

A charge at a full station is queued first in first out, reserves nothing, and
the vehicle waits in `CHARGING_WAIT` where it stands; when a place is freed the
oldest request gets it.

`AGVType(compatible=)` is a pure predicate over a pallet or a position (the
fleet asks it with the pallet and with the destination). `AGV.pallet` is the pallet on
board; a vehicle carries one pallet or none.

## Warehouse holders

All have the holder interface of a `Buffer`; entity names are never `<kind>-<n>` (the
registry refuses them), and a name is never the id of a node. Details and times
are in `references/api-reference.md`; the site has a how-to
(<https://simulatte.dev/intralogistics/how-to/use-the-holders/>) and a reference
(<https://simulatte.dev/intralogistics/reference/holders/>). A `Stand`, `Rack`, `StagingArea` or `Dock`
is built before activation and raises `RuntimeError` after it; a `Truck` is the
exception, since trucks arrive during a run.

- `Stand(env=, name=, node=)`: one position, base time only.
- `Rack(env=, name=, aisle=[...], levels=(0.0, 1.5, ...), sides=("left", "right"),
  places_per_span=1, heading=None)`: slot `(span, place, side, level)` via
  `rack.slot(...)`. One lock for each vertical (a second vehicle waits in
  `OPERATIONAL_WAIT`). A service above the floor has a `lift` phase before the
  base time and a `descent` after it, at the type's
  `AGVType(lift=LiftSpeeds(up_loaded, up_unloaded, down_loaded, down_unloaded))`;
  none at level 0. A type without `lift` above the floor: rule `no_lift`. A rack
  of one vertical needs `heading=`.
- `StagingArea(env=, name=, rows=[[node, ...], ...], access=[(start, end), ...],
  drop_off="start", pick_up="end")`: a vehicle enters a row by one end and leaves
  by the same end. Rules `lane_blocked` and `lane_conflict`. The network must
  declare one zone for each row: `{"capacity": 1, "hold_back": True, "members":
  [every row node including both access nodes, optionally the segments between
  them]}`; any other declaration, or a row joined to another row, raises
  `LayoutError` at activation. A vehicle waiting for a row stands on the node before
  the row's junction; junctions are service nodes. `ReservationController`
  derives no corridor through a row (its zone alone governs it). Lanes are fixed
  at activation. Prefer one-way aisles: through traffic toward a waiter on a
  two-way aisle can close a cycle (a deadlock under `WaitOnly`).
- `Dock(env=, name=, node=, length=13.6, width=2.4)` and `Truck(env=, dock=,
  capacity=)`: a drop-off is `travel_in` (loaded), the base time, then the
  `leaving` phase `travel_out`; nothing is picked up (`no_pick_up`);
  `truck.depart()` refuses (`ValueError`, nothing changed) while a mission
  reserves a position, a vehicle is inside or a pallet has an open request;
  close the requests destined to a truck before it departs. `Trigger.TRUCK_ARRIVED`
  is raised when a truck is made.
- Your dispatch slot should ask `view.first_free(destination, agv)` and the
  origin's `check_reachable`: the stock slots do, and so are usable with every
  holder. `StagingArea.reachable(position, side)` answers the in-row question.
- The layout places a rack, a staging area and a dock by their outline and a
  stand beside its node; the bundle is schema 1.2, `layered-v3`. The Studio map
  draws a rack, a staging area and a dock to scale with their fill (a dock with
  its truck inside it), and a stand and a production line as small footprints (a
  line's stand is its output square); a truck has no place of its own on the floor.
  At true size a vehicle on a `passing=True` arc is drawn in the right-hand lane
  of its direction.

See `examples/intralogistics_components.py`.

## Traffic control

`Fleet(traffic_controller=...)` decides whether AGVs can block each other:

- `FreeFlowController` (default): every move is granted at once; AGVs share
  nodes and lanes and never wait. Use it when traffic is not studied.
- `ReservationController(env=, graph=layout.graph(), node_capacity=1,
  derive_corridors=True, hold_back_dead_ends=True, policy=None,
  priority_fn=None, no_corridor=(), passing_speed=None)`: AGVs claim nodes,
  lane segments, zones and derived corridors all or nothing, wait when they
  cannot, and deadlocks are detected and resolved by the policy. With a
  `passing_speed`, a vehicle granted a `passing=True` segment that an oncoming
  vehicle holds crosses it more slowly, for a stretch of the mean of the two
  vehicles' length plus gap (`Granted.passings`); routers and estimates do not
  anticipate it; vehicles at rest on a node of capacity above 1 are passed free, and two
  point vehicles too (a point and a body: half the body's extent, paid by the
  vehicle granted the segment second, whichever it is). Every `AGVType` needs a `length` (and
  optionally `min_gap`), or `register_fleet` raises `ValueError`. Build it before
  the fleet and pass the same instance to every fleet: an environment has one
  network. Node capacities and zones are declared with the network
  (`Explicit(graph, capacities={"N1": 2}, zones={"z": {"capacity": 1,
  "members": ["N1", ("N1", "N2")]}})`), not on the controller. `priority_fn`
  must be a pure function of the model's state: how many times it is called is
  not specified.

Traffic policies: `StandardTrafficPolicy(reroute_after=30.0, max_detour=1.5,
max_resolutions=8, max_give_ups=3, retry_after=1.0)` (reroute, step aside, give
up; the bound on give-ups, of a mission or of a vehicle's moves, and the delay
are its parameters) and `WaitOnly()` (a
blocked vehicle waits for ever, no deadlock is broken, so the run fails with
`RunFailure(deadlock)`, and no idle vehicle is asked to make way, so a wait
behind an idle vehicle is reported stuck and goes on).

Make-way goes through the coordinator: the controller asks the fleet, which asks
`Coordinator.make_way`. A vehicle in a chain of make-way moves does not make way
to, or from, a node it already made way from; `view.made_way_from(agv)` lists
them. A vehicle with decided work (its charge queued, or a mission's retry delay)
is not moved to a node from which the router finds no route to that work.

Design the layout for traffic: two vehicles cannot pass on a single lane, so give
them passing places (a siding, or a `passing=True` arc whose end nodes have room
for two), capacity above 1 on junctions and bays, parking areas off the main
lanes, and one-way loops around bays. `block_length` in the network declaration
splits long arcs into blocks. `TrafficKPIs(fleet).attach(env)` counts blocked
time, waits, deadlocks (resolved and unresolved), stuck waits, reroutes, make-way
moves and give-ups. See `examples/intralogistics_traffic.py`.

### Routing

`Fleet(router=...)`: `ShortestDistanceRouter()` (default), `FastestRouter()`
(travel time with the AGV's limits, speed limits and turning model) or
`CongestionAwareRouter(base=FastestRouter(), wait_weight=1.0, horizon=60.0)` (a
heuristic that penalises legs blocked now). Costs are comparable only within one
router. The slots rank candidates by the router's cost, one router call per
candidate. `ShortestDistanceRouter` and `FastestRouter` keep the search from
each origin and continue it for the next destination, at most `max_states` on
each network (default 1024; a count, not an amount of memory). A router of your
own and a `CongestionAwareRouter` request that carries a penalty pay one search
per candidate. A router reads lengths and speed limits from `view.graph`. A
router that finds no route for a travel the fleet validated raises `ValueError`.

## Fleet configuration

### Speed profile

`TrapezoidalProfile` models acceleration, cruising, and deceleration. Optional
functions degrade speed based on battery level and load weight. By default the
battery factor equals the battery level, so speed falls in proportion to the
charge; pass `lambda level: 1.0` for full speed at any level.

```python
speed = TrapezoidalProfile(
    max_speed=2.0,  # m/s
    acceleration=0.8,  # m/s²
    deceleration=1.0,  # m/s²
    battery_degradation_fn=lambda level: 1.0 if level >= 0.3 else 0.7 + level,
    load_speed_factor_fn=lambda weight: max(0.5, 1.0 - weight / 300),
)
```

### AGV type

```python
agv_type = AGVType(
    name="heavy-duty",
    speed_profile=speed,
    battery_capacity=100.0,  # None switches the battery off
    depletion_fn=lambda distance, load_weight, speed: distance * 0.02 * (1.0 + load_weight / 200),
    load_time=12.0,  # number, distribution (Uniform(8, 16)) or callable; bound to <agv id>/load
    unload_time=10.0,
)
```

Time parameters are *managed* when they are numbers or distribution descriptions
(`AGVType.load_time` / `unload_time`, `Buffer(pick_time=, put_time=)`,
`ChargingStation(recharge_time=)`): they draw from named streams of `env.seed` and
the run stays reproducible. A plain callable is accepted but *opaque*: it is
recorded in `env.opaque_sampler_owners` and makes the run manifest incomplete.

### Battery and energy

Travels do no energy planning: a run plans to its claim horizon whatever the
battery, and nothing diverts a vehicle to a charger. Charging is the charging
slot's decision, at two points: when a vehicle becomes idle, and before a queued
mission starts. A drain that would take the level below zero fails the run with
`RunFailure(battery_depleted)`, whose diagnosis names the vehicle, the arc, the
level and the energy needed.

An undersized battery shows as a slow vehicle before it shows as a failure (the
default speed profile slows a vehicle with its level). **An emptied battery, or a
level of exactly 0, fails the run when a decision looks at the vehicle's route**
(`View.route_cost`, `energy`, the fleet's route checks, a make-way request,
`View.standard_target`, a travel that finds no route), under every router
(`battery_depleted`, cause `idle` or `empty`). A route query (`route_cost`,
`energy`, the fleet's route checks) about a vehicle at 0 on the node of a station
of its fleet does not fail (it can charge there; the answer is "no route"); a
request to move it (make-way, `standard_target`, a travel) does. A vehicle nothing looks at keeps
the lazy idle-power rule. Read a vehicle's level with `agv.battery_level_now()`
(or `View.level`), which accounts nothing.

**Before running:** check that the threshold of the charging slot leaves the
energy for the longest mission and the way to the nearest station:

```
level at the threshold  >=  longest mission energy + energy to the nearest station
```

`ThresholdThenFull(threshold=0.2)` fails an undersized fleet after a few
missions; `EnergyAware(reserve=...)` budgets the next mission and the way to a
station, and `reserve * capacity` must cover the moves that follow a decision (a
rest or make-way move away from the station).

## Plant warehouse model

`simulatte.intralogistics.plant` builds the finished-goods warehouse of a production plant from one `PlantConfig`: production
lines, a rack block, staging areas of three lane rows, docks with trucks, three fleets (A from the lines into the racks,
B from the racks into staging, C from staging into the trucks), parking areas and stations below. `import simulatte` and
`import simulatte.intralogistics` do not load it. The library fixes the physical rules and the network; every decision they
leave open is a slot you fill. The site has an overview (<https://simulatte.dev/plant/>), a tutorial
(<https://simulatte.dev/plant/tutorial/>) and reference pages that state every rule, formula and default
(under <https://simulatte.dev/plant/reference/>: `configuration`, `geometry`, `fixed-rules`, `slots`, `view`, `policies`,
`kpis`, `failures`, `sizing`, `demand`, `reference-plants`, `known-limits`). Examples: `examples/plant_mini.py` (a short
first plant: the small reference plant and its orders, named policies, recorded for Studio), `examples/plant_warehouse.py`
(the same plant with a policy of your own for every slot), `examples/plant_reference.py` (the built-in demand generator and
the named reference policies), `examples/plant_user_policy.py` (one slot of your own among named ones, a demand trace
replayed) and `examples/plant_realistic.py` (a plant sized from target utilisations with headroom, with an active
battery).

```python
from simulatte.intralogistics.plant import (
    PlantConfig,
    validate,
    size,  # configuration, validation, sizer
    Profiles,
    FixedComposer,
    sr01_config,
    sr02_config,
    sr03a_config,
    sr03b_config,
    sr04_config,  # the short form of the demand and the reference configurations
    build_plant,
    plant_environment,
    preflight,  # builder
    PlantController,
    AssignArea,
    PlantTrigger,
    PlantView,  # slots
    DemandTrace,
    Order,
    DemandError,  # demand
    builtin_demand,
    prepare_demand,
    demand_shares,
    DemandReport,  # the built-in generator
    REFERENCE_POLICIES,
    policy,
    plant_controller,  # the registry of named policies
)

config = PlantConfig.read("plant.json")  # frozen tree; origins given / default / computed; JSON with decimal text
problems = validate(config)  # every problem, with path, value, constraint, rule name, severity
env = plant_environment(config)  # Environment(seed=run.seed) with the KPI warm-up run.warm_up
plant = build_plant(env, config, controller=controller, demand=trace)  # PreflightError lists the empty required slots
collectors = plant.attach_kpis()  # before the run: PlantKPIs, FleetKPIs and TrafficKPIs per fleet
plant.run()  # to plant.horizon = warm_up + observation_duration
kpis = collectors.plant.scalars()  # "coordinator/<name>"; fleets "fleet-<key>/<name>"
```

- **Configuration.** Fields have short parameter names (`N_docks`, `v_loaded`, `d_1`); a count is an `int`, every
  other number a `Decimal` (a float through its `repr`). `config.get("fleets.A.v_loaded")`, `replace`, `with_overrides`
  (a key may write `__` for `.`), `with_defaults`, `origin(path)`. A dependent default (`skus`, `parking_capacity`,
  `aspect_ratio`, `mono_sku_percentage`) with origin `default` is recomputed: a hand edit of it needs its entry removed from `origins`.
  The reference plants are functions: `sr01_config()` (the small reference plant), `sr02_config()`, `sr03a_config()`,
  `sr03b_config()` and `sr04_config()` (the large one) each return a new `PlantConfig` (test data, not a recommended plant;
  none names a policy; vehicles 2.0 m long, 0.8 m wide, gap 0.5 m, `network.passing_speed` 0.5 m/s, and
  `fleets.<f>.vehicle_width` only draws), and their orders
  come from `builtin_demand(composer=FixedComposer())`. A first plant is a few dozen lines: one of them, `with_overrides` for
  what you change, every slot named through `plant_controller`, `plant.run()` (`examples/plant_mini.py`).
- **Sizer.** `size(base)` computes the counts the base leaves out and `k` in exact fractions; a count given is left alone.
  SKUs whose production times differ need `pallet_shares=demand_shares(config)`. `report.ok`, `report.config`,
  `report.values`, `report.candidates`. The report warns (`report.warnings`, never an error) for each nominal utilisation at or above 0.85
  (`sizing.UTILIZATION_WARNING_THRESHOLD`): the formulas guarantee neither punctuality nor the absence of queues, so
  simulate such a plant, or lower the targets. `utilizations["staging"]` (areas held from the release, as
  `AssignAtRelease` holds them; above 1 in the small reference plant) is reported and not warned;
  `staging_from_retrieval` (from the retrieval start) and `aisles` (the rack aisles, one active mission per aisle) are
  warned and say what they assume. A rack sized for a small `k` has few aisles, and its `aisles` utilisation can be
  above 1: give `k`, or more aisles through `aspect_ratio`.
- **Network ids** use `:`: `L<i>`, backbones `A:<j>`, `B:<j>`, `C:<j>`, `P<f>`, `S<f>`, aisles `W<k>:<v>`, `W<k>:in`, rows
  `SA<g>.<a>:<r>.<c>` with `.in` and `.out`, docks `D<g>`. Backbone nodes hold 2 vehicles (two lanes); each row is the zone
  `lane:SA<g>.<a>:<r>` and each rack aisle the zone `aisle:W<k>`, capacity 1 with hold-back; every aisle node is a service node.
- **Slots.** `PlantController(area_assignment=, storage=, retrieval=, missions_ab=, missions_c=, rest=, charging=,
  traffic=, routing=)`; the round asks area assignment, charging, missions A and B, missions C, rest. A slot has `listens`
  (`AREA_ASSIGNMENT_TRIGGERS`, `MISSIONS_AB_TRIGGERS`, `MISSIONS_C_TRIGGERS`, `REST_TRIGGERS`, `CHARGING_TRIGGERS`) and
  `decide(view: PlantView)`; storage and retrieval are helpers with `choose`. A missions slot answers its own types only.
  A slot may read the demand's laws from `view.config`, never a realisation before its event. A policy may read only the
  view's listed queries and the documented fields of what they return: the environment (`env`, its entities and
  random streams), other attributes reached through those objects and state-changing calls outside an answer are outside
  the benchmark; rebuilding a random stream of the run from the seed the configuration shows (`view.config.run.seed`)
  is reading a realisation before its event, and the seed cannot be hidden from the configuration; the demand trace
  records each deviation at the order's issue and is not a slot's to read. Under congestion a `Stay` on a service node
  (where every plant mission ends) fails the run (`stay_on_service_node`); under free flow that rule is not checked and a
  `Stay` there leaves the vehicle holding that aisle or row for good. The stock `StayInPlace` does not answer `Stay` on
  a service node (it sends the vehicle to the standard search's node) and is not among the plant's named rest policies.
- **Demand.** The built-in generator, `builtin_demand(composer=None)`, a factory that draws each order from the
  configuration's profiles (weighted SKU supports with a concentration per profile) on the streams `demand.interarrival`,
  `demand.composition`, `demand.lead_time` and `demand.deviation`; or a factory of your own `(DemandContext) -> generator with
  next_order()`; or a `DemandTrace`. The short form is `Profiles.automatic(**fields)` (four profiles, the code and pallet
  shares of `plant_reference.py`, `profile_seed` 9960710, each a keyword you may change; a keyword that is no field of
  `Profiles`, or `profile_mode`, raises `TypeError`), written into the configuration with origin given; `Profiles(profile_mode="automatic")` alone is refused. `concentration_mode` defaults to
  `simplified` (calibrated to `mono_sku_percentage`, 45 by default); `advanced` must be named, and manual profiles that
  give an `alpha` with no mode named are refused. `prepare_demand(config)` constructs automatic profiles from the shares of three SKU
  classes (`profile_mode="automatic"`), calibrates the share of mono-SKU orders (`mono_sku_percentage`, simplified mode, or
  an `alpha` per profile in advanced mode) **once** and returns `PreparedDemand(config, report)`; a run uses the saved
  profiles, and `build_plant` refuses unsaved profiles, a stale calibration (profiles, `Q`, target or a parameter of the
  bases or the search edited) or a stale construction (`profile_seed`, the shares, `class_share_ratio`, the SKUs,
  `profile_count`, a bound a degree breaks; `prepare_demand` refuses it too: replace `profiles`, `construction`
  and `calibration` with None and prepare again). `report` is a `DemandReport`
  (`expected`, `ranking`, `notices`, `warnings`, `deviations`, `construction`, `calibration`; `report.versus(observed)`,
  `observed_summary(orders, skus, classes)`); `demand_shares(config)` gives the sizer the pallet shares. A custom composer
  (`identity`, `version`, `compose(*, skus, Q, sequence, issue, parameters, rng)`) goes to `builtin_demand(composer=)`
  with a `CustomComposer` record in the configuration, and the arrival and truck-time draws do not change with it. The
  generator draws with the methods of `random.Random`: a seed's orders are equal across CPython 3.12 to 3.15
  and PyPy 3.12 on one platform, and are not guaranteed equal across platforms (`math.log` can differ in the last place),
  so to compare runs across machines record the demand trace and replay it; the trace's hash is the identity of a demand.
  An order that breaks a constraint every order must satisfy (`check_order` lists them)
  raises `DemandError`, which is not a `RunFailure`. The trace is canonical (`sha256`, `until(horizon)`, `TRACE_FILE` under
  `env.artifacts_dir`); a trace replayed gives the same orders and calls no generator.
- **Reference policies, by name.** `REFERENCE_POLICIES` (18 policies in 9 slots, each under its class name:
  `AssignAtRelease`, `AssignAtRetrievalStart`; `RandomFreeSlot`, `RandomNearestSlot`; `RandomPallet`, `FifoPallet`, `NearestPallet`, `FarthestPallet`;
  `OldestRequestNearestVehicle`; `ByAssignmentNearestVehicle`; `NearestParking`; `ThresholdThenFull`, `EnergyAware`;
  `WaitOnly`, `StandardTrafficPolicy`; `ShortestDistanceRouter`, `FastestRouter`, `CongestionAwareRouter`),
  `policy(slot, name, **params)` and `plant_controller(area_assignment=, ...)` taking a name or an object per slot, so a
  policy of your own replaces one slot and the others stay names (`plant_controller(**(names | {"retrieval": MyPolicy()}))`; a keyword given twice is a `TypeError`).
  The reference set is one name per slot, with `AssignAtRetrievalStart(margin_factor=1)` for area assignment: an order
  gets its area at `max(release, appointment - (T_B(q) + margin_factor x T_B(q) + margin))`, evaluated left to right,
  where `T_B(q)` is a nominal estimate of fleet B's retrieval of its `q` pallets, so its pallets wait in the rack until
  then. The estimate is not a bound: an order can be staged after its appointment, and `margin` in seconds adds to it.
  The area is a free one of the dock with the fewest orders assigned and not departed. `AssignAtRelease` assigns at the
  release and takes the first free area by (dock, area), which loads the docks unevenly.
  **No slot has a default**: one not given stays empty and `build_plant` raises `PreflightError`. `StayInPlace` is not in
  the registry. `EnergyAware` by its name (no `reserve`) takes the reserve `build_plant` derives from the network, the
  energy of `4 x (D + 2 x W)` m plus the length of a truck's bed, over `E_max` (D the longest shortest route outside the
  rows, W the longest way from a row's junction to its farthest position). A reserve not below `until` raises
  `ValueError`, whose message gives the bound's terms and the least `E_max` that passes; a reserve above half of `until`
  warns before the build (`BatteryWarning`: the battery is too small to work with). With
  `reserve=` it is the plain class. The missions policies keep one active mission per row and per aisle and serve the oldest open request
  (the aisle of a request that is passed over is reserved for it). The stock rest and charging slots break ties by the text of the
  vehicle's id. `WaitOnly` is the traffic policy of the reference plants as given; use `StandardTrafficPolicy` for fleets
  of more than two vehicles, fleets that charge and shared management of A and B
  (<https://simulatte.dev/plant/reference/known-limits/>).
- **Failures.** `RunFailure` with the kinds above, diagnosis `inputs` with `type`, `order`, `area`, `dedication` and
  the order's `residual`, columns, `drop_position`, `truck`, `dock`. KPIs of a failed run cover the window up to the failure
  (`observed_duration` absent before the warm-up); experiments keep it out of means (`failures()`, `missing()`,
  `removed_by_failure`). An exception in a slot has no kind.

Pitfalls: three or four vehicles on one backbone can deadlock under `WaitOnly` (none is expected in the reference
plants as given; more with more vehicles through one gate; a failed replication is reported apart, never
averaged), and a policy that sends several vehicles to one rack aisle or
staging row meets it (the reference policies keep one active mission per aisle and per row, for fleet C too:
`view.held_aisles(agv)` with `aisle_of(slot)`, `view.held_rows(agv)` with `row_of(position)` and `vehicle_row(agv)`;
without the row rule two C vehicles deadlock on the dock node of a dock with one staging area, the node before row 2's
junction); two vehicles of one fleet with an active battery can deadlock under `WaitOnly` where one leaves its station
to park while the other leaves the parking area to charge (resolved under `StandardTrafficPolicy`); a route that crosses a rack aisle can deadlock
under `WaitOnly` with a vehicle waiting for that aisle (the diagnosis' shape is `aisle_crossing`); the large reference
plant with four shared AB vehicles deadlocks on a backbone in about 1 run in 10 under `WaitOnly` and in none under
`StandardTrafficPolicy` (`benchmarks/plant_deadlock_survey.py --family sr04-shared`); `validate` warns (`vehicle_blocks_junction`) when `vehicle_length + min_gap`
exceeds the way from a service point to its junction, but not when it exceeds the 1 m and 2 m last legs of a rest move;
a vehicle at rest on a two-lane backbone node holds no floor behind it; `cross_aisle_capacity` 1 in a transverse warehouse reopens a deadlock; `build_plant`
refuses an environment whose warm-up is not `run.warm_up`; the plant uses the environment's seed, not `run.seed`; a
model for experiments declares the warm-up on `@simulatte.model(warmup=...)` and calls no `configure_kpis`.

## Metrics and plots

Collectors are bound to a fleet and attached with `collector.attach(env)` before
the run; none is attached by default.

- `FleetKPIs(fleet)`, keyed `"<fleet id>/<kpi>"`, over the window from the end
  of the warm-up (`env.configure_kpis(warmup=...)`): `time_idle`,
  `time_unloaded_travel`, `time_loaded_travel`, `time_service`,
  `time_traffic_wait`, `time_operational_wait`, `time_charging_wait`,
  `time_charging` (shares of the vehicles; they sum to 1), `utilization`,
  `missions`, `throughput`, `mission_time`, `empty_leg_time`, `loaded_leg_time`,
  `mission_distance`, `request_wait`, `energy_consumed`, `energy_charged`,
  `charges`. A run that fails reports them over the window up to the failure.
  The counts `missions` and `charges` are 0, not absent, for a window that was
  observed; a mean without observations is absent.
- `TrafficKPIs(fleet)`: `blocked_time`, `waits`, `stuck_waits`,
  `deadlocks_resolved`, `deadlocks_unresolved`, `reroutes`, `make_way_moves`,
  `give_ups`; each 0, not absent, for a window that was observed (all 0 under
  `FreeFlowController`), none before the warm-up ends.
- `FleetTimeSeries(fleet)`: `plot_fleet_utilization()`, `plot_open_requests()`,
  `plot_throughput()`, `plot_buffer_fill()` (data in `fleet_utilization_ts`,
  `open_requests_ts`, `throughput_ts`, `buffer_fill_ts`).

`env.fingerprint().kpis` merges the scalars of every attached collector.

## Failures

`env.run()` raises the `RunFailure`; `env.failure` holds it; its `diagnosis`
holds the time, vehicles, missions, positions, held and requested resources, and
for `invalid_decision` the slot, the decision (each object by its id), the rule
and the view's inputs. Nothing happens after a failure.

| Kind | Cause |
|---|---|
| `invalid_decision` | a slot's decision broke a rule (see the rule names above) |
| `deadlock` | the traffic controller reported a deadlock that the policy did not resolve (always under `WaitOnly`) |
| `battery_depleted` | a drain below zero, or an emptied battery found by a decision that looks at the vehicle's route |
| `stalled` | settling repeated more than `env.settle_limit` times at one instant, or a round applied more than `max_round_decisions` items |

A long wait is not a deadlock. `traffic.wait_stuck` is an event and a count; it
does not fail the run. Experiments record the kind, the instant and the KPIs of a
failed replication, and keep it out of every mean and interval.

## Tracking and debugging

Requests and missions are plain objects: `request.mission` is the mission a
request was closed with (`None` while open, or when cancelled), and `mission.agv`,
`pallet`, `origin`, `destination`, `confirmed_at`, `picked_up_at`,
`dropped_off_at`, `concluded_at` and `give_ups` say what happened. Subscribe to
`decision.applied` (slot, decision kind, subjects) to see what each slot did, to
`mission.state_changed` for the lifecycle, and to `run.failed` for the diagnosis.
Ids: `pallet-<n>`, `mission-<n>`, `request-<n>`, positions `<holder id>/<index>`.

Common causes of a request that stays open: no idle vehicle is compatible with
the pallet and the destination (`AGVType.compatible`), the destination holder has
no free position, no route exists from the vehicle to the pallet or from the
pallet to the destination (the dispatch slots skip such a request), or the
vehicles are all in `CHARGING_WAIT` or queued behind a full station.

## Common pitfalls

**Reading a physical field too early.** `agv.current_node` right after
construction raises `LayoutNotReady`; call `env.layout.prepare()` first, or read
it after the run starts.

**Fleet commands before activation.** `fleet.assign`, `send` and `charge` need the
vehicles' nodes: call `env.activate()` first. `coordinator.request(...)` before
activation is fine.

**Changes from a subscriber.** A subscriber of `env.bus` only observes: a fleet
command, `coordinator.request` or `cancel`, `create_pallet`, `remove_pallet`, a new
`Truck` and `truck.depart()` raise `RuntimeError` there and change nothing. To act on
an event, make the call from `env.at_settle(callback)`, which runs after the last
event of each instant, or from a process, or leave the decision to a slot.

**No rest slot with charging.** A charged vehicle keeps its station's place and
takes no mission until it leaves the node; without a rest slot it stays. Give the
controller a rest slot (`StayInPlace` or `NearestParking`).

**A threshold that is too low.** `ThresholdThenFull(0.2)` can leave too little for
the next mission and the way to a station: the run fails with `battery_depleted`.
Size the battery and the threshold together.

**Giving a pallet with an open request to `assign` without the request.** Name
`request=` in the `Assign`, or cancel the request first.

**A source and a sink on one buffer.** A `Buffer` cannot be both: use two buffers on
the node.

**One-way corridors with no return path.** AGVs need to return after delivery. Use
bidirectional arcs for main corridors; reserve one-way for bypass routes.

**More than 100,000 entities before activation.** Entities created before
activation are layout targets; past `LayoutLimits.max_placements` preparation
raises `LayoutError`. Use `Layout(env, limits=...)` before anything reads
`env.layout`.

**Multiple AGVs at one node under `ReservationController`.** At activation the
controller places each AGV and requires an immediate grant. With a node capacity
of 1, placing two AGVs at the same node raises `RuntimeError`. Start them on a
parking node with enough capacity, or spread them.

**Single-lane layouts under `ReservationController`.** On a line or corridor
without passing places, opposite traffic takes turns and head-on meetings become
deadlocks resolved by a step aside, or fail the run when no vehicle can move
aside. Add sidings, capacity and parking.

**Recordings of an older version.** The Python reader refuses a trace or a layout
bundle of an older version that has a `warehouse`; Studio opens it and skips the
warehouses and orders. For a model written for an older version, see the upgrading
note (<https://simulatte.dev/development/upgrading/>).

## Examples

Ten progressive examples in `examples/`:

- `intralogistics_simple.py`: `build_simple_system`, 2 AGVs, four transfers, text output
- `intralogistics_intermediate.py`: 10-node custom layout, 3 AGVs, 3 SKUs, staggered batches, `FleetTimeSeries`
- `intralogistics_advanced.py`: 16-node hub, 5 AGVs, 5 SKUs, four buffers, battery, charging slot, replenishment process, `FleetKPIs`
- `intralogistics_traffic.py`: two-way corridor with a siding, 3 AGVs, `ReservationController`, `FastestRouter`, `TrafficKPIs`
- `intralogistics_components.py`: a stand, a rack, a staging area whose rows are lanes and a dock with trucks, three fleets, one dispatch slot for each, `WaitOnly`
- `plant_mini.py`: a short first plant: the small reference plant, `sr01_config()`, with two overrides, `plant_controller` with registry names (the reference set), `FixedComposer`, `TraceRecorder` for `simulatte view`, `orders_due_completed` against `orders_completed`
- `plant_warehouse.py`: the small reference plant: `PlantConfig` through a JSON file, `size`, a policy of your own for every plant slot, five orders as a `DemandTrace`, `attach_kpis()`, `WaitOnly`
- `plant_reference.py`: the small reference plant with twelve SKUs, automatic profiles, `prepare_demand` and its report, `plant_controller` with registry names, `builtin_demand()`, expected against observed demand
- `plant_user_policy.py`: the same plant with a retrieval policy of your own among named ones; the demand trace of the first run replayed in the second
- `plant_realistic.py`: a plant sized from target utilisations with headroom: an order every 720 s, 1,080 rack slots in nine aisles (`aspect_ratio=4`), six docks, 6, 8 and 8 vehicles, `k` of 5 hours given, an active battery, `AssignAtRetrievalStart`, `StandardTrafficPolicy` and `EnergyAware` by name. The sizer warns of nothing for it and the script prints the report's warnings in full. `benchmarks/plant_realistic_seeds.py` runs it over several seeds, and `benchmarks/plant_realistic_compare.py` compares two such runs paired by seed
