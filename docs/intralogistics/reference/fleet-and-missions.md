# Fleet commands and mission states

This page is the reference of the fleet: its five commands with the checks each makes, the states of a
mission and of a vehicle, give-ups, motion, batteries, and parking areas and charging stations. Use it to
look up why a command was refused or what a state means.

[Pallets, holders and missions](../explanation/pallets-holders-missions.md) explains the model. Every rule
name used here is defined in [Rule names](decisions-and-rules.md#rule-names).

## Fleet

```python
Fleet(
    *,
    env,
    graph,
    vehicles,
    parking_areas=(),
    charging_stations=(),
    traffic_controller=None,
    router=None,
    lookahead_margin=0.0,
    rules=None,
    name=None,
    label=None,
)
```

| Argument | Default | Meaning |
|---|---|---|
| `graph` | required | `env.layout.graph()` |
| `vehicles` | required | the fleet's vehicles, of one `AGVType` |
| `parking_areas`, `charging_stations` | `()` | the fleet's facilities |
| `traffic_controller` | `None` | `None` is a `FreeFlowController`; see [Traffic control](traffic.md) |
| `router` | `None` | `None` is a `ShortestDistanceRouter`; see [Routers](routing.md) |
| `lookahead_margin` | `0.0` | added to the distance a vehicle claims ahead, for a speed profile with `limits`; see [Claims](traffic.md#claims) |
| `rules` | `None` | the `MissionRules` of a layer built on the fleet |
| `name` | `None` | the fleet's id; `fleet-<n>` without it |

- All the vehicles of a fleet share one `AGVType`; otherwise `ValueError`.
- A command called before the layout is prepared raises `LayoutNotReady`. `env.activate()` prepares it.
- Without a coordinator, a mission given to an idle vehicle starts at once. With one, the vehicle is ready and
  the mission starts at the end of the instant's round.
- `fleet.service_nodes` is the set of nodes where no vehicle may rest, known after activation. A holder built later
  adds its nodes.
- `fleet.lanes` maps each node of the environment's [staging rows](holders.md#stagingarea), access nodes
  included, to the row's `Lane`. It is fixed at activation; before, it holds the rows of the areas built so far. Code
  of your own that looks for a route into or out of a row passes it as `lanes` to
  [`lane_route`](../../api/intralogistics/holders.md#simulatte.intralogistics.lanes.lane_route).

## Commands

A command validates completely before it changes anything. It applies completely, or raises
`InvalidDecision` with a rule name and changes nothing.

A subscriber of the event bus cannot give a command, since it
[only observes](../../observe/events-and-kpis.md#listen-to-events): the command raises `RuntimeError` before any
other check and changes nothing. To act on an event, see [Commands after an event](#commands-after-an-event).

| Command | Effect |
|---|---|
| `assign(pallet, destination, agv, after=None)` | confirms a mission and returns it |
| `revoke(mission)` | withdraws a confirmed mission |
| `replace_pallet(mission, pallet)` | gives a confirmed mission another pallet |
| `send(agv, target, purpose)` | moves a vehicle without a pallet to a node, a parking area or a station |
| `charge(agv, station, until=1.0)` | sends a vehicle to charge up to `until` of its capacity |

### assign

The checks, in order, with the rule each raises:

1. the vehicle is of this fleet (`unknown_vehicle`);
2. the pallet is at a position (`pallet_not_at_position`), no mission takes it (`pallet_taken`), and the
   destination is not that position (`same_position`);
3. the destination's holder is in the model (`holder_retired`) and the destination is free
   (`destination_not_free`);
4. the vehicle type's `compatible` accepts the pallet and the destination (`incompatible`);
5. the vehicle has no charge (`vehicle_charging`);
6. without `after`: the queue is empty and the vehicle is not busy, unless it is on a rest or make-way move
   (`vehicle_busy`). With `after`: it is the last mission of the queue, or the mission in progress when the
   queue is empty, and is neither concluded nor revoked (`queue_order`);
7. both holders' `check_reachable`, for the pick-up and for the drop-off;
8. `rules.check_assign`, when the fleet has rules;
9. a route from the vehicle's start node to the pallet's node, and from there to the destination's node with
   the pallet's weight (`unreachable`).

The start node is where the vehicle will be: its node when at rest, the node where a moving vehicle would
stop, or the destination of the mission it follows. `assign` then reserves the pallet's exit and the
destination, appends the mission to the queue and emits `mission.confirmed`.

### revoke and replace_pallet

`revoke` checks: a mission of this fleet (`unknown_mission`), still `confirmed` (`mission_started`),
`rules.check_revoke`, and, for a mission that follows it, that the follower's routes still exist from its new
start (`unreachable`).

It releases both reservations, makes a follower follow the revoked mission's predecessor and emits
`mission.revoked`. The vehicle becomes idle, or ready if a follower is now next. A transport request that the
mission served stays closed.

`replace_pallet` checks: a mission of this fleet, still `confirmed`; then the checks of `assign` for the new
pallet (position, exit, compatibility, `check_reachable`, `rules.check_replace`) and the routes from the
mission's start node. The exit reservation moves from the old pallet to the new one.

### send

`purpose` is `"rest"`, `"make_way"` or `"charging"`; another value raises `ValueError`. It is the reason of
the move's `agv.routed`. The checks, in order:

1. the vehicle is of this fleet (`unknown_vehicle`);
2. it is not busy and its queue is empty (`vehicle_busy`), with the two exceptions below;
3. a parking area or a station named as the target is of this fleet (`unknown_station`);
4. the target is not the vehicle's own node (`same_node`);
5. a parking area has a place available, counting reservations (`parking_full`);
6. the router finds a route (`unreachable`);
7. for the purpose `rest`, the target is not a service node, unless it is a parking area's node
   (`target_is_service_node`).

Two vehicles may be sent although they are not idle:

- a vehicle that stands still with a charge queued at a full station, or in the delay after a charge's
  give-up: to rest or out of the way;
- a vehicle in the delay after a mission's give-up: out of the way only.

A bare node that is the node of a parking area of the fleet stands for that area, and a place is reserved. A
`ChargingStation` named as a target stands for its node and reserves nothing.

### charge

The checks, in order: a vehicle of this fleet (`unknown_vehicle`) with a battery (`no_battery`), not busy
unless on a rest or make-way move (`vehicle_busy`), without a charge (`vehicle_charging`); a station of this
fleet (`unknown_station`); `0 < until <= 1` (`invalid_level`); a level below `until * capacity`
(`level_reached`); `rules.check_charge`; a route from the vehicle's start node (`unreachable`).

### An example

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Coordinator,
    Fleet,
    InvalidDecision,
    LayoutGraph,
    Node,
    SKU,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit

with Environment(seed=7) as env:
    a, b = Node("A", 0, 0), Node("B", 20, 0)
    env.layout.set_network(Explicit(LayoutGraph([a, b], [Arc(a, b)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=4, initial={box: 3}, pick_time=4.0)
    dock = Buffer(env=env, name="Dock", node=env.layout.node("B"), capacity=4, put_time=3.0)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=None,  # no battery: nothing drains and no charge is possible
    )
    agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("A"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
    Coordinator(env=env, fleets=[fleet])
    env.activate()

    first, second, third = store.pallets()
    m1 = fleet.assign(first, dock.positions[0], agv)
    m2 = fleet.assign(second, dock.positions[1], agv, after=m1)  # the vehicle's queue: m1, m2
    for pallet, destination in ((first, dock.positions[2]), (third, dock.positions[0])):
        try:
            fleet.assign(pallet, destination, agv, after=m2)
        except InvalidDecision as error:  # nothing changed
            print(f"{error.rule}: {error.message}")

    m3 = fleet.assign(third, dock.positions[2], agv, after=m2)
    fleet.revoke(m3)  # not started: it can be withdrawn
    print([mission.id for mission in agv.queue], m3.state.value)

    env.run(until=1.0)
    print(m1.state.value, m2.state.value)
    try:
        fleet.revoke(m1)
    except InvalidDecision as error:
        print(f"{error.rule}: {error.message}")

    env.run()
    print(f"{m1.id} dropped off at {m1.dropped_off_at}, {m2.id} at {m2.dropped_off_at}")
    print(len(dock.pallets()), "pallets in", dock.id, "and", len(store.pallets()), "in", store.id)
```

```text
pallet_taken: pallet-0 is taken by mission-0
destination_not_free: Dock/0 is reserved
['mission-0', 'mission-1'] revoked
picking_up confirmed
mission_started: mission-0 is picking_up, not confirmed
mission-0 dropped off at 19.0, mission-1 at 50.0
2 pallets in Dock and 1 in Store
```

### Commands after an event

Give a command that answers an event from a callback of `env.at_settle(callback)`. The callback runs after the last
event of each instant, so the command still applies at the instant of the event. It may run more than once at an
instant: decide from the state of the model whether there is anything to do. A process may give commands too. With a
coordinator, a [decision slot](decisions-and-rules.md#the-controller-and-its-slots) can take the decision instead.

Do the same to open or cancel a transport request, to create or remove a pallet, and to make a truck or let it depart.

The program below gives a vehicle a mission as soon as it has parked:

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Fleet,
    LayoutGraph,
    Node,
    ParkingArea,
    SKU,
    TrapezoidalProfile,
)
from simulatte.intralogistics.events import MissionStarted, ParkingEntered, ParkingLeft
from simulatte.layout import Explicit

with Environment(seed=7) as env:
    a, b = Node("A", 0, 0), Node("B", 20, 0)
    env.layout.set_network(Explicit(LayoutGraph([a, b], [Arc(a, b)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=1, initial={box: 1})
    dock = Buffer(env=env, name="Dock", node=env.layout.node("B"), capacity=1)
    park = ParkingArea(env=env, name="Park", node=env.layout.node("B"), capacity=1)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=None,
    )
    agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("A"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv], parking_areas=[park])
    env.activate()

    def work_for_a_parked_vehicle():
        if agv in park.parked and not fleet.busy(agv) and store.pallets():
            fleet.assign(store.pallets()[0], dock.positions[0], agv)

    env.at_settle(work_for_a_parked_vehicle)
    env.bus.subscribe(lambda e: print(f"{e.t:5.1f}  {e.type_name}"), (ParkingEntered, MissionStarted, ParkingLeft))
    fleet.send(agv, park, "rest")
    env.run()
    print(len(dock.pallets()), "pallet in", dock.id)
```

```text
 12.0  parking.entered
 12.0  mission.started
 12.0  parking.left
1 pallet in Dock
```

## Missions

A `Mission` is a plain object, not an entity.

| Field | Holds |
|---|---|
| `id` | `mission-<n>` |
| `pallet`, `origin`, `destination` | what moves, from which position, to which |
| `agv`, `fleet` | the vehicle and its fleet |
| `after`, `request` | the mission it follows and the transport request it serves, or `None` |
| `state`, `live` | its `MissionState`; `live` is true until it is concluded or revoked |
| `confirmed_at`, `started_at`, `picked_up_at`, `dropped_off_at`, `concluded_at` | the times of its steps |
| `give_ups` | the give-ups of its unloaded travel |

| State | The mission |
|---|---|
| `confirmed` | waits in the vehicle's queue; also again after a give-up |
| `unloaded_travel` | the vehicle travels to the origin's node |
| `picking_up` | the pick-up service |
| `loaded_travel` | the vehicle travels to the destination's node |
| `dropping_off` | the drop-off service |
| `leaving` | the way out of the holder after the drop-off, where the holder has one |
| `concluded` | is done |
| `revoked` | was withdrawn before it started |

Each change emits `mission.state_changed` with a reason: `started`, `arrived`, `picked_up`, `dropped_off`,
`left` or `gave_up`. When the vehicle already stands on a travel's goal, the mission passes through that
travel's state within the instant and the vehicle's own state does not change.

A revocation emits `mission.revoked` and no `mission.state_changed`. A collector of missions subscribes to
`mission.revoked` as well as to `mission.concluded`.

## Give-ups

A travel without a pallet may give up when the traffic policy offers it. A travel with a pallet never does.

| The travel of | After a give-up |
|---|---|
| a mission, unloaded | the mission returns to `confirmed` at the head of the queue and counts the give-up; the vehicle stands in `TRAFFIC_WAIT` for the policy's retry delay, then the mission starts again |
| a charge | the charge keeps its reserved place and counts the give-up; the vehicle stands in `CHARGING_WAIT` for the delay, then travels again |
| a move that `send` started | the move ends where the vehicle stopped, with no delay; a parking place reserved for it is released (`parking.released`, reason `stopped`); the vehicle counts it |

- During a mission's delay, the mission can be revoked or its pallet replaced, and a charge decided for the
  vehicle ends the delay.
- A vehicle in a mission's delay may be moved out of the way, and the delay keeps running during the move.
- A vehicle in a charge's delay may be moved to rest or out of the way, and its charge travel starts again
  when the move ends.
- A vehicle counts the give-ups of its moves until one of its moves arrives or one of its missions concludes.
- The traffic policy bounds each count: `StandardTrafficPolicy(max_give_ups=3)` offers no give-up past it.
  See [Traffic control](traffic.md#standardtrafficpolicy).
- `fleet.move_returned(agv)` is the purpose of a move that ended at this instant on the node it started from,
  and `fleet.move_ended(agv)` of a move that ended at this instant anywhere; both are `None` otherwise.

## Moves that a mission or a charge interrupts

A vehicle on a rest or make-way move may be given a mission or a charge. The move is interrupted and the new
work starts where the vehicle comes to rest. `Fleet.start_node(agv)` returns that node, and the command's route
checks start from it.

| The vehicle | Comes to rest |
|---|---|
| is moving | on the first node ahead on its route that it can brake for |
| waits for a traffic claim | where it waits, at once |

- The parking place that the move had reserved is released at once.
- A mission given to a moving vehicle and revoked before the vehicle stops never starts.
- A vehicle on a mission or on its way to a charger is not interrupted.
- A charge queued at a full station keeps its turn in the station's queue through a move of its vehicle.
- A mission that enters a staging row does not start on a junction of that row: the move goes on to the next
  node of its route. `Fleet.start_node(agv, pick_up=position)` returns that node.

## Vehicles

`AGV(*, env, agv_type, agv_id=None, initial_node=None, label=None)`. Its id is `agv_id`, or `agv-<n>`.
`initial_node` is a handle of the node the vehicle starts on.

| Member | Holds |
|---|---|
| `pallet` | the pallet on board, or `None` |
| `mission`, `queue` | the mission in progress and the confirmed ones not started |
| `current_node` | its node, after the layout is prepared |
| `state` | its `AGVState` |
| `battery` | its battery, or `None`; `battery.level` is the level as last accounted |
| `battery_level_now()` | the level now, idle power included |
| `utilization()` | the share of time in the utilised states, those of `BUSY_STATES` |

### AGVType

| Argument | Default | Meaning |
|---|---|---|
| `name`, `speed_profile` | required | the type's name and its `SpeedProfile` |
| `battery_capacity` | required | the capacity; `None` switches the battery off |
| `depletion_fn` | one unit of energy per metre | `(length, load_weight, average speed) -> energy` of an arc |
| `recharge_fn` | one unit of time per unit of energy | `(level, target level) -> time` of a charge, used when the station sets no `recharge_time` |
| `load_time`, `unload_time` | `0.0` | the base time of a pick-up and of a drop-off: a number, a distribution or a callable |
| `length`, `min_gap` | `None`, `0.0` | the vehicle's length and the gap it keeps; `ReservationController` requires the length |
| `width` | `None` | descriptive: only the layout and Studio read it |
| `corner_speed`, `turn_time` | no effect | functions of the heading change at a node, in radians in `[0, pi]` |
| `idle_power` | `0.0` | energy drained per unit time in every state except `CHARGING` |
| `compatible` | always true | a predicate over a pallet or a position |
| `lift` | `None` | `LiftSpeeds(up_loaded, up_unloaded, down_loaded, down_unloaded)`, in metres per second, for racks |

`AGVType.size` is `(length, width)`, with half the length when there is no width, and `None` when no length
is declared. The layout uses it as the vehicle's footprint.

### States

| `AGVState` | The vehicle | Utilised |
|---|---|---|
| `IDLE` | has nothing in progress | no |
| `UNLOADED_TRAVEL`, `LOADED_TRAVEL` | travels, whatever the purpose | yes |
| `SERVICE` | picks up or drops off | yes |
| `TRAFFIC_WAIT` | waits for a traffic claim, or stands out the delay after a mission's give-up | yes |
| `OPERATIONAL_WAIT` | waits, in a started mission, for a holder's exclusive service | yes |
| `CHARGING_WAIT` | waits for a place at a station, or stands out the delay after a charge's give-up | no |
| `CHARGING` | charges | no |

The states are exclusive and their durations sum to the observed time. `BUSY_STATES` holds the utilised ones: `utilization` is the
share of time in them. They are not what `view.busy(agv)` answers, which is whether the vehicle has work in
progress; see [The view's queries](view.md#vehicles).

## Motion

`TrapezoidalProfile(max_speed, acceleration, deceleration, battery_degradation_fn=None,
load_speed_factor_fn=None)` is the stock speed profile, in metres and units of time. The two functions return a
factor on the speed, from the battery level as a share of the capacity and from the load's weight.

A vehicle whose speed profile has a `limits(load_weight, battery_level)` method moves in runs: it accelerates
from rest, passes intermediate nodes at speed, and stops only where it must. `TrapezoidalProfile` has one. A
profile without it is travelled arc by arc, from rest to rest, with its `travel_time`.

- **Limits.** `Kinematics(v_max, accel, decel)` is sampled when the vehicle starts from rest and holds until
  it next stops.
- **Arc speed limits.** `Arc.speed_limit` caps the speed on its arc.
- **Battery and speed.** By default `TrapezoidalProfile` scales the maximum speed and the acceleration with
  the battery level: the default `battery_degradation_fn` returns the level itself. Pass
  `battery_degradation_fn=lambda level: 1.0` for full speed at any level.
- **Turning.** `corner_speed` caps the speed through a node, for profiles with limits. A positive `turn_time`
  stops the vehicle at the node for that long. A vehicle's heading is unknown after placement, and an unknown
  heading turns for free.

### Pure functions

`limits`, `depletion_fn`, `corner_speed`, `turn_time`, and the `travel_time` of a profile without `limits`
must be pure: the same arguments give the same result and nothing else changes. The planner and the routers
call them for arcs that are never travelled and reuse their results. Do not replace one on a type or a profile
that a run already uses.

## Batteries

- Each arc drains the battery on arrival by `depletion_fn(length, load_weight, average speed)`.
- A service phase with a distance, such as the travel into a truck, drains at its end.
- `idle_power` drains in every state except `CHARGING`. It is accounted lazily, at the events of the vehicle
  that read or change the battery: no timer wakes an idle vehicle. Read the level at any time with
  `battery_level_now()`, or `view.level(agv)` in a slot.
- Travels do no energy planning. A vehicle never diverts to a charger by itself: it charges when the charging
  slot decides.

A drain that would take the level below zero fails the run with `RunFailure("battery_depleted")`. The
diagnosis names the vehicle and, in its `detail`, the level, the energy needed and the cause:

| Cause | The battery was emptied by |
|---|---|
| `arc` | the travel of an arc |
| `service` | a phase of a holder's service |
| `idle` | idle power |
| `empty` | nothing: the level is exactly 0 and the vehicle is asked to move |

With the default speed profile an undersized battery shows as a slow vehicle before it shows as a failure:
a nearly empty vehicle crawls.

### When an empty battery fails the run

Lazy accounting alone would let a vehicle with an emptied battery stand idle for ever. So every decision that
looks at a vehicle's route checks its battery first, whatever the router:

- the view's `route_cost`, `energy` and `standard_target`;
- the route checks of `assign`, `revoke`, `replace_pallet`, `send` and `charge`;
- the start of a drop-off into a truck;
- a make-way request, and a travel that finds no route.

The run fails with the cause `idle` when idle power has overdrawn the battery, and with the cause `empty`
when the level is exactly 0.

One exception: a vehicle at exactly 0 that stands on the node of a charging station of its fleet can charge
there. `route_cost`, `energy` and the route checks of the commands do not fail for it: the queries answer that
no route leads elsewhere, and the commands refuse with `unreachable`. A make-way request, `standard_target`
and a travel still fail.

A vehicle that no decision looks at keeps the lazy rule: its idle drain is accounted at its next event.

## Parking areas and charging stations

Both hold a place for a vehicle in three steps: reserved when the move is decided, taken on arrival, freed
when the vehicle leaves the facility's node.

### ParkingArea

`ParkingArea(*, env, name, node, capacity, label=None)`

| Member | Meaning | Event |
|---|---|---|
| `reserve(agv)` | reserves a place | `parking.reserved` |
| `arrive(agv)` | the vehicle takes its place | `parking.entered` |
| `leave(agv)` | the vehicle leaves the node | `parking.left` |
| `release(agv, reason)` | ends a reservation without an arrival; the reason is `preempted` or `stopped` | `parking.released` |
| `available` | `capacity - len(parked) - len(reserved)` | |

A vehicle that starts on a parking node takes a place only if you call `area.arrive(agv)` for it before
activation. `build_simple_system` does so for its vehicles.

### ChargingStation

`ChargingStation(*, env, name, node, n_slots, recharge_time=None, label=None)`

`n_slots` is the number of places. `recharge_time` is the time of a charge: a number, a distribution, or a
function `(level, target level) -> time`, which makes the run manifest incomplete. Without it the time is the
vehicle type's `recharge_fn`.

| Member | Meaning | Event |
|---|---|---|
| `reserve(agv)` | reserves a place | `charging.reserved` |
| `arrive(agv)` | the vehicle takes its place and the charge starts | `charging.started` |
| `recharge(agv, target_pct=1.0)` | charges a vehicle that holds a place; `ValueError` otherwise | `charging.ended` when the level is reached |
| `leave(agv)` | the vehicle leaves the node and the place is freed | `charging.left` |
| `request(agv)` | queues a charge that finds no place | `charging.requested` |
| `queue`, `reserved` | the queued vehicles, first in first out, and those with a place reserved | |

- A vehicle keeps its place after its level is reached, until it leaves the station's node. It takes no
  mission and no other charge meanwhile.
- `charging.ended` is the end of a charge at a place. It frees no place, and an interrupted charge emits none.
- A queued vehicle is in `CHARGING_WAIT` where it stands and drains idle power there. When a place is freed,
  the oldest request gets it and its vehicle is sent at once.
- The time of a charge drains no idle power.

The program below sends two vehicles to a station with one place:

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    ChargingStation,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    Node,
    StayInPlace,
    TrapezoidalProfile,
)
from simulatte.intralogistics.events import (
    AgvStateChanged,
    ChargingLeft,
    ChargingRequested,
    ChargingReserved,
    ChargingStarted,
)
from simulatte.layout import Explicit

with Environment(seed=7) as env:
    a, b, c = Node("A", 0, 0), Node("B", 10, 0), Node("C", 10, 8)
    env.layout.set_network(Explicit(LayoutGraph([a, b, c], [Arc(a, b), Arc(b, c)])))
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=100.0,
    )
    agvs = [AGV(env=env, agv_type=cart, agv_id=f"v{i}", initial_node=env.layout.node("A")) for i in range(2)]
    station = ChargingStation(env=env, name="Charger", node=env.layout.node("B"), n_slots=1)
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=agvs, charging_stations=[station])
    Coordinator(env=env, fleets=[fleet], controller=Controller(rest=StayInPlace()))

    env.bus.subscribe(
        lambda e: print(f"{e.t:6.1f}  {e.agv} {e.type_name}"),
        (ChargingRequested, ChargingReserved, ChargingStarted, ChargingLeft),
    )
    env.bus.subscribe(lambda e: print(f"{e.t:6.1f}  {e.agv} {e.previous} -> {e.state}"), (AgvStateChanged,))
    for agv in agvs:
        agv.battery.level = 40.0
    env.activate()
    fleet.charge(agvs[0], station, until=0.8)  # a place is reserved and the vehicle travels to it
    fleet.charge(agvs[1], station, until=0.8)  # no place left: the request is queued
    print("queued:", [agv.id for agv in station.queue], "reserved:", [agv.id for agv in station.reserved])
    env.run()
```

```text
   0.0  v0 charging.reserved
   0.0  v0 IDLE -> UNLOADED_TRAVEL
   0.0  v1 charging.requested
   0.0  v1 IDLE -> CHARGING_WAIT
queued: ['v1'] reserved: ['v0']
  13.9  v0 charging.started
  13.9  v0 UNLOADED_TRAVEL -> CHARGING
  63.9  v0 CHARGING -> IDLE
  63.9  v0 IDLE -> UNLOADED_TRAVEL
  63.9  v0 charging.left
  63.9  v1 charging.reserved
  63.9  v1 CHARGING_WAIT -> UNLOADED_TRAVEL
  70.7  v0 UNLOADED_TRAVEL -> IDLE
  77.8  v1 charging.started
  77.8  v1 UNLOADED_TRAVEL -> CHARGING
 127.8  v1 CHARGING -> IDLE
 127.8  v1 IDLE -> UNLOADED_TRAVEL
 127.8  v1 charging.left
 134.6  v1 UNLOADED_TRAVEL -> IDLE
```

The first vehicle leaves the station at 63.9 because the rest slot, `StayInPlace`, moves a charged vehicle
off its station's node. Without a rest slot it would stay, and the second vehicle would wait for ever.
