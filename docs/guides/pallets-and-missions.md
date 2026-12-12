# Pallets, positions and missions

Stock in Simulatte's intralogistics package is made of individual pallets. A pallet lies in a position of a holder or
stands on a vehicle, and a vehicle moves it with a mission. This guide describes the objects (pallets, positions,
holders, `Buffer` and the holders that build on it: `Stand`, `Rack`, `StagingArea`, `Dock` and `Truck`), the missions and
the `Fleet` commands that make them, the parking and charging places, and the rules that keep the stock consistent. The decisions about which vehicle moves which pallet are taken by the slots of the
[coordinator](decisions.md); the traffic and routing that carry out the travels are in the
[intralogistics guide](intralogistics.md).

```python
from simulatte.intralogistics import (
    SKU,
    Buffer,
    Dock,
    Fleet,
    Mission,
    MissionState,
    Pallet,
    Position,
    PositionState,
    Rack,
    StagingArea,
    Stand,
    Truck,
)
```

## Pallets

A `Pallet` has an `id` (`pallet-<n>`, counted from 0 in each environment), a `sku`, the time it was created
(`created_at`), a `tags` mapping of wire values for a layer above, and `holder`: the `Position` that holds it, the `AGV`
that carries it, or `None` once it was removed. A pallet is a plain object, not a registry entity: a run holds thousands
of them, and what happens to one is recorded as events and in the state of its holder and of its vehicle.

`create_pallet(position, sku, tags=None)` puts a new pallet on a free position and emits `pallet.created`;
`remove_pallet(pallet)` takes a pallet at a position out of the model and emits `pallet.removed`. It raises
`ValueError` for a pallet on a vehicle, one that was removed already, one with an exit reservation (the mission that
will take it must end first) and one with an open transport request (cancel it first).
`live_pallets(env)` lists the pallets created and not removed, in creation order. The environment holds them weakly: a
holder must remove its pallets before it is dropped.

A `SKU` is a frozen record of an `id`, a `weight` and a `volume`. The weight is the load the vehicle carries (it enters
the depletion function and the speed profile's load factor); nothing checks a capacity, because a vehicle carries one
pallet.

## Positions

A `Position` holds at most one pallet. Its id is `"<holder id>/<index>"`, its `node` is the network node from which a
vehicle serves it, and its `state` is one of three:

| State | Meaning |
|---|---|
| `free` | no pallet and no reservation |
| `reserved` | a confirmed mission will bring a pallet (`reserved_by` is the mission) |
| `occupied` | it holds a pallet; the mission that will take it, if any, is `exit_reserved_by` |

A mission reserves the destination and the pallet's exit when it is confirmed, and ends both reservations itself:
the destination's when the drop-off ends (reason `arrived`), the exit's when the pick-up ends (reason `departed`), or
either one when the mission is revoked or the pallet replaced. `position.reserved` and `position.released` report them.

A position changes at the physical event, not at the start of a service. A pallet being picked up stays at its position
until the pick-up ends, and one being dropped off stays on the vehicle until the drop-off ends. `pallet.moved` is
emitted at that instant, at the end of the service's base time and its `before` phase; the `after` and `leave` phases
come after it. Conservation holds after every event: each pallet created and not removed is at exactly one position or
on exactly one vehicle, a position holds at most one pallet, and every reservation has a live mission as its owner.

## Holders

A holder is an entity that owns positions and says how they are reached and served. `Holder` is the base class; a
subclass is an `Entity`, sets its `positions` once it is attached, and records the pallet and SKU of each position in its
state. The defaults are those of a holder with no geometry and no time of its own:

| Member | What it answers |
|---|---|
| `service_nodes()` | the nodes a vehicle serves the positions from; no vehicle may rest on one |
| `free_positions()`, `pallets(sku=None)` | the free positions and the pallets held, in index order |
| `check_reachable(position, agv, operation)` | the name of a rule that forbids the service now, or `None` |
| `approach(position, operation)`, `lanes()` | the fixed path inside the holder from the node where the router hands over to the position's node, and the holder's lanes; both empty unless the holder has rows (a `StagingArea`) |
| `service(position, pallet, agv, operation)` | a `Service`, drawn once when the service starts |
| `service_time(agv_type, position, operation, *, load_weight=0.0)` | the holder's own time, without drawing anything |
| `service_lock(position)` | a `simpy.Resource` of capacity 1 for an exclusive service, or `None` |
| `picked_up(position, pallet)`, `dropped_off(position, pallet)` | hooks called after the position changed |

`operation` is `"pick_up"` or `"drop_off"`. A holder that records its services (a rack's `serving`, a truck's
`inside`) overrides `_begin_service` and `_end_service`.

A `Stand`, `Rack`, `StagingArea` or `Dock` is built before the environment's activation and raises `RuntimeError` after it, as `Coordinator` does; a `Truck` is the exception, since trucks arrive during a run.

### Services in phases

`Holder.service` returns a `Service`: a time `extra` added to the vehicle's base time (`AGVType.load_time` for a
pick-up, `unload_time` for a drop-off) and three optional `Phase` values. A `Phase` has a `name`, a `duration`, a
`distance` in metres that is drained from the battery at the end of the phase, and `loaded`, whether the pallet is on
board (the load weight of that drain). A service runs in this order:

1. If the holder has a `service_lock`, the vehicle requests it, and waits in `OPERATIONAL_WAIT` until it is granted.
2. The mission enters `picking_up` or `dropping_off` and the vehicle `SERVICE`. `holder.service` is called, then the
   vehicle's base time is drawn. `service.started` is emitted for a service that has a phase or a lock.
3. The `before` phase (a lift, the travel into a truck), then one timeout of `extra` plus the base time (a `service.phase`
   named `base`). A phase of duration 0 takes no time and is not reported.
4. The physical event: the pallet changes hands (`pallet.moved`), then the holder's `picked_up` or `dropped_off` hook runs.
5. The `after` phase, in the same mission state (a descent).
6. For a drop-off, the `leave` phase, in the mission state `leaving`: the way out of a holder that the vehicle must
   leave before the mission ends, such as a truck. `leaving` is a timed phase at the holder, not a travel to an exit
   node.
7. `service.ended`, then the lock is released.

A service of the base time only emits no service event. The next example writes a service with phases and a lock by hand, as a
`Buffer` subclass whose drop-off has a lock, a travel in, a base time of 2 and a travel out; `Rack` and `Truck`, below,
are holders of this kind that the library provides:

```python { .run }
import simpy

from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Coordinator,
    Fleet,
    LayoutGraph,
    Node,
    Phase,
    SKU,
    Service,
    TrapezoidalProfile,
)
from simulatte.intralogistics.events import MissionStateChanged, PalletMoved, ServiceEnded, ServicePhase, ServiceStarted
from simulatte.layout import Explicit


class LoadingBay(Buffer):
    """One vehicle at a time; a drop-off drives in for 3, takes 2 and drives out for 5."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._lock = simpy.Resource(self.env, capacity=1)

    def service(self, position, pallet, agv, operation):
        if operation == "drop_off":
            return Service(
                extra=2.0,
                before=Phase("travel_in", 3.0, distance=3.0, loaded=True),
                leave=Phase("travel_out", 5.0, distance=3.0),
            )
        return Service()

    def service_lock(self, position):
        return self._lock


with Environment() as env:
    a, b = Node("A", 0, 0), Node("B", 20, 0)
    env.layout.set_network(Explicit(LayoutGraph([a, b], [Arc(a, b)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=2, initial={box: 1}, pick_time=4.0)
    bay = LoadingBay(env=env, name="Bay", node=env.layout.node("B"), capacity=2)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=100.0,
    )
    agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("A"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
    Coordinator(env=env, fleets=[fleet])

    def show(event):
        detail = getattr(event, "phase", None) or getattr(event, "state", None) or ""
        print(f"{event.t:6.1f}  {event.type_name:<22}{detail}")

    env.bus.subscribe(show, (MissionStateChanged, PalletMoved, ServiceStarted, ServicePhase, ServiceEnded))
    env.activate()
    mission = fleet.assign(store.pallets()[0], bay.positions[0], agv)
    env.run()
    print(mission.state.value, f"battery {agv.battery.level:.1f}")
```

The pallet reaches the bay at 21.0, when the base time ends, and the mission is concluded at 26.0, after the way out.

## Buffer

A `Buffer` is the plain holder: positions served from one node, with a `capacity`, no geometry, and optionally an endless
source or an endless sink. Its node is a service node. It is what the examples and most tests use as the end of a
mission.

```python
Buffer(
    env=env,
    name="Store",
    node=env.layout.node("A"),  # a handle of the layout
    capacity=100,  # positions, an int of at least 1
    source=[sku_a, sku_b],  # every position holds a pallet; a pick-up refills it with the same SKU
    sink=False,  # True: every drop-off removes the pallet at once
    initial={sku_a: 10},  # pallets at the start, from position 0 (not with a source)
    pick_time=4.0,  # a number, a distribution description or a callable (pallet) -> time
    put_time=3.0,
)
```

A source cannot also be a sink or have `initial` pallets. With a source, position `k` holds a pallet of
`source[k % len(source)]`, and the position is refilled with `pallet.created` right after the `pallet.moved` of its
pick-up. A sink removes the pallet with `pallet.removed` right after the `pallet.moved` of its drop-off, so the position is
free again at that instant. A buffer that is both needs two buffers on one node, a source and a sink.

`pick_time` and `put_time` are the holder's `extra` of a service. Numbers and distribution descriptions are managed, drawn
from the streams `<id>/pick` and `<id>/put`; a callable is opaque and makes the run manifest incomplete.
`buffer.available(sku)` returns the first pallet of the SKU in index order that has no exit reservation and no open
transport request, or `None`: it is the pallet to give to a request or a mission. The recorded state of a buffer maps each
position id to its pallet, its SKU, the mission reserving it and the mission taking its pallet (`pallets`, `skus`,
`reserved`, `exits`) and records its `capacity`.

A buffer is placed beside its node by the layout, as a warehouse was in 0.18.0 (see the
[layout guide](layout.md#components-of-the-fleet-layer)).

## Stands

A `Stand` is one position served from one node: the place where a pallet is handed over, such as the output of a line.
It has no source and no sink; its owner creates a pallet on it with `create_pallet(stand.position, sku)`, which raises
while the position is occupied or reserved. Its services take the vehicle's base time only, its node is a service node,
and every vehicle reaches it.

```python
Stand(env=env, name="Line output", node=env.layout.node("S"))  # a handle of the layout; label= is optional
```

`stand.position` and `stand.pallet` read the position and its pallet. The recorded state is that of a buffer of capacity
1 (`pallets`, `skus`, `reserved`, `exits`, `capacity`). The layout places a stand beside its node, as a buffer.

## Racks

A `Rack` is a set of slots by span, place in the span, side of the aisle and level, along an aisle. The aisle is given as
one node handle for each **vertical**, the column of slots over one floor location, in order along the aisle. Every slot
of a vertical, on both sides and at every level, is served from the vertical's aisle node.

```python
Rack(
    env=env,
    name="Rack",
    aisle=[node("R0"), node("R1"), node("R2"), node("R3")],  # one node per vertical, in order along the aisle
    levels=(0.0, 1.5, 3.0),  # heights in metres, from 0 up, strictly increasing; one level is allowed
    sides=("left", "right"),  # the sides that have slots, seen along the aisle from its first node to its last
    places_per_span=2,  # verticals per span; the number of aisle nodes is a multiple of it
    bay_width=1.25,
    depth=1.2,
    aisle_width=3.0,  # metres; they draw the outline in the layout only
    heading=None,  # degrees; None takes the direction from the first aisle node to the last
)
```

`rack.slot(span, place, side, level)` returns the position, `rack.address(position)` is its inverse (a `RackSlot`), and
`rack.vertical(position)`, `rack.height(position)` and `rack.aisle_node(vertical)` read where it is. The position of
slot `(span, place, side, level)` has the index `((vertical * len(sides)) + sides.index(side)) * len(levels) + level`,
with `vertical = span * places_per_span + place`. A rack of one vertical, or whose first and last aisle nodes coincide,
has no direction to draw from: give `heading`, or the layout raises `LayoutError` naming the rack at preparation. The aisle
nodes must be distinct after the layout resolves them.

A vertical is served by one vehicle at a time: the rack has one lock for each vertical, shared by both sides and every
level, so a second vehicle at the node waits in `OPERATIONAL_WAIT` until the first service ends (a rack's `serving` maps
the position being served to the vehicle). A service above the floor has a vertical motion before or after the vehicle's
base time, at the vertical speeds of its type (`AGVType(lift=LiftSpeeds(up_loaded, up_unloaded, down_loaded,
down_unloaded))`, in metres per second), and the horizontal and vertical motions do not overlap:

| Operation | `before` phase | after the base time |
|---|---|---|
| drop-off at height `h` | `lift`, `h / up_loaded` | `descent`, `h / down_unloaded` |
| pick-up at height `h` | `lift`, `h / up_unloaded` | `descent`, `h / down_loaded` |

At height 0 there is neither phase, and no zero-length timeout. The pallet changes hands between the two: a drop-off's
slot is occupied when the base time ends, with the descent still to come, and a pick-up's slot is free when the base
time ends. A vehicle whose type has no `lift` serves level 0 only: a mission to or from a slot above the floor is refused
with the rule `no_lift`, and `Rack.service_time` raises `ValueError` naming the type. The recorded state is that of a
holder (`pallets`, `skus`, `reserved`, `exits`) with `serving` and the constants `capacity`, `levels`, `sides`,
`verticals`, `places_per_span`, `bay_width`, `depth` and `aisle_width`; no event writes a constant. The layout places a
rack by its own outline (see the [layout guide](layout.md#components-of-the-fleet-layer)).

## Staging areas

A `StagingArea` is a grid of positions, one node per position, in which each row is a lane: a vehicle enters a row from
one of its two ends, goes along it to its position, serves it, and leaves by the end it entered. It drops off entering
from the area's `drop_off` side and picks up entering from its `pick_up` side (`"start"`, at column 0, or `"end"`).

```python
StagingArea(
    env=env,
    name="Staging",
    rows=[[node(f"P{r}{c}") for c in range(4)] for r in range(3)],  # rows[r][c] is the node of row r, column c
    access=[(node(f"SA{r}"), node(f"EA{r}")) for r in range(3)],  # the (start, end) access nodes of each row
    drop_off="start",  # the side a drop-off enters from
    pick_up="end",  # the other side, for a pick-up
    pitch=(1.5, 2.0),
    margin=(0.25, 0.25),  # metres; they draw the outline in the layout only
    heading=None,
)
```

The position of row `r`, column `c` has the index `r * columns + c`: `area.position(r, c)` and `area.address(position)` are
inverse, `area.side(operation)` is the side an operation enters from, and `area.lane(r)` is the row's `Lane` (its `nodes`,
the two `junctions`, the declared `zone`, `access(side)` and `path(node, side)`). Its services take the vehicle's base time
only and are not exclusive: the row's zone, not a lock, keeps two vehicles out of one row. The positions, the access nodes
and the two junctions of every row are service nodes, so no vehicle rests on them.

A position that holds or awaits a pallet is not an obstacle that the traffic controller knows. The area checks the path
inside the row when a mission is validated (`check_reachable`):

- `lane_blocked`: a position on the path from the operation's side to the target, other than the target, is occupied or
  reserved (`area.reachable(position, side)` answers the same question);
- `lane_conflict`, for a drop-off only: the target lies on the in-row path of a mission that holds a reservation or an
  exit reservation on another position of the same row (it enters from its operation's side).

Either refusal changes nothing. The check runs when a mission is confirmed: do not create pallets on a staging area's positions during a run, since a pallet created on the in-row path of a confirmed mission is not checked against it. Whether the row's traffic is correct, with which zone over which nodes, is a property of
the network; [Lanes](intralogistics.md#lanes-the-rows-of-a-staging-area) in the intralogistics guide declares it, says
where a waiting vehicle stands and what is checked at activation. The area keeps no order logic: which pallet goes to
which row is the slot's decision.

## Docks and trucks

A `Dock` is the place of one truck, with the node at which a vehicle enters it. A `Truck` is a holder of `capacity`
positions, all served from the dock's node and without geometry of their own, because the destination of a mission is a
position: the design reads "no internal positions" as "no internal geometry".

```python
dock = Dock(env=env, name="Dock", node=env.layout.node("D"), length=13.6, width=2.4)  # the bed, in metres
truck = Truck(env=env, dock=dock, capacity=6)  # name= is optional: without it the id is truck-<n>
```

`length` and `width` are the bed that the vehicle drives along, half of it in and half of it out, and draw the dock's
outline in the layout, away from the network. The dock's node is a service node, though the trucks arrive after
activation. A truck made at a dock that holds one raises `ValueError` before anything is attached; creating one emits
`entity.created`, `truck.arrived` and raises the trigger `Trigger.TRUCK_ARRIVED`, which a slot of yours may listen to.

A drop-off into a truck is a service in phases, with one vehicle inside at a time (`truck.inside`, set from the start of
the service to the end of the last phase): the `travel_in` phase carries the pallet along half the bed (`loaded`, with the
distance drained from the battery), the base time drops it, and the `travel_out` phase, unloaded, is the mission state
`leaving`. Each phase takes the time to cover half the bed at the vehicle's speed with that load and at its battery level
when the service starts: the `v_max` that the type's speed profile reports through `limits(load_weight, level)` if it is a
`KinematicProfile` (the trapezoidal profile is), else the profile's `travel_time` of that distance. A speed or a time that
is not positive and finite raises `ValueError` naming the type. A battery that is empty when the service starts fails the
run with `RunFailure(battery_depleted)`, as it does where a travel looks at it, before the level is read. Nothing is picked
up from a truck: a pick-up is refused with the rule `no_pick_up`.

`truck.depart()` takes the truck away with its pallets, which it returns in position order. It raises `ValueError`,
changing nothing, for a truck that left already, a position with a reservation or an exit reservation (naming the
mission), a vehicle inside (naming it) and a pallet with an open transport request (naming the request). Otherwise it
emits `pallet.removed` for each pallet in position order, then `truck.departed`, then `entity.retired`, and the fleet
refuses the truck's positions from then on (`holder_retired`). A transport request destined to a truck that departs stays
open, and a round that applies it fails `invalid_decision`: closing such requests before a truck departs is the job of
whatever decides when it does.

The next example stores a pallet at the first level of a rack, which costs a lift and a descent, and loads a second one
into a truck:

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Coordinator,
    Dock,
    Fleet,
    LayoutGraph,
    LiftSpeeds,
    Node,
    Rack,
    SKU,
    TrapezoidalProfile,
    Truck,
)
from simulatte.intralogistics.events import PalletMoved, ServiceEnded, ServicePhase, ServiceStarted
from simulatte.layout import Explicit

with Environment() as env:
    a, r, d = Node("A", 0, 0), Node("R", 10, 0), Node("D", 20, 0)
    env.layout.set_network(Explicit(LayoutGraph([a, r, d], [Arc(a, r), Arc(r, d)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=2, initial={box: 2})
    rack = Rack(env=env, name="Rack", aisle=[env.layout.node("R")], levels=(0.0, 3.0), sides=("left",), heading=0.0)
    dock = Dock(env=env, name="Dock", node=env.layout.node("D"), length=6.0, width=2.5)
    truck = Truck(env=env, dock=dock, capacity=2, name="Truck")
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=None,
        load_time=1.0,
        unload_time=2.0,
        lift=LiftSpeeds(up_loaded=0.5, up_unloaded=1.0, down_loaded=0.5, down_unloaded=1.0),
    )
    agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("A"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
    Coordinator(env=env, fleets=[fleet])

    def show(event):
        detail = getattr(event, "phase", None) or getattr(event, "operation", None) or ""
        print(f"{event.t:6.1f}  {event.type_name:<16}{detail}")

    env.bus.subscribe(show, (PalletMoved, ServiceStarted, ServicePhase, ServiceEnded))
    env.activate()
    first, second = store.pallets()
    stored = fleet.assign(first, rack.slot(span=0, place=0, side="left", level=1), agv)
    fleet.assign(second, truck.positions[0], agv, after=stored)
    env.run()
    print(f"{truck.id} holds {len(truck.pallets())} pallet, {rack.id} holds {len(rack.pallets())}")
```

The first pallet is lifted 3 m loaded at 0.5 m/s (6 s), dropped (2 s) and the vehicle descends 3 m unloaded at 1 m/s
(3 s), so the mission ends 11 s after the service starts at 8.0. The second drives 3 m into the truck at the profile's
2 m/s (1.5 s), is dropped, and drives out for another 1.5 s.

## Vehicles

An `AGV` carries one pallet or none: `agv.pallet` is the pallet on board, `agv.mission` the mission in progress and
`agv.queue` the confirmed missions not started. `AGVType` has no weight or volume capacity and no battery thresholds. It
has:

- `compatible`, a keyword-only pure predicate `(Pallet | Position) -> bool`, by default always true. The fleet asks it with
  the pallet and with the destination of a mission.
- `battery_capacity=None`, which switches the battery off: nothing drains, `agv.battery` is `None`, and `charge` is
  refused with the rule `no_battery`.
- `lift`, an optional `LiftSpeeds` for holders whose positions are above the floor.

The eight states of a vehicle and its battery are described in the [intralogistics guide](intralogistics.md#core-concepts).
All the vehicles of a fleet share one `AGVType`; `Fleet` raises `ValueError` otherwise.

## Missions

A `Mission` moves one pallet from its position to a destination position with one vehicle. It is a plain object with an id
(`mission-<n>`), the `pallet`, `origin`, `destination`, `agv`, `fleet`, the mission it follows (`after`), the request it
serves (`request`), and the times `confirmed_at`, `started_at`, `picked_up_at`, `dropped_off_at` and `concluded_at`.
`give_ups` counts the give-ups of its unloaded travel. `mission.live` is true until it is concluded or revoked.

| State | The mission is |
|---|---|
| `confirmed` | waiting in the vehicle's queue; also again after a give-up |
| `unloaded_travel` | the vehicle travels to the origin's node |
| `picking_up` | the pick-up service |
| `loaded_travel` | the vehicle travels to the destination's node |
| `dropping_off` | the drop-off service |
| `leaving` | the `leave` phase of the drop-off, only where the holder has one |
| `concluded` | done |
| `revoked` | withdrawn before it started |

Each change of state emits `mission.state_changed` with a reason: `started`, `arrived` (a service starts), `picked_up`,
`dropped_off`, `left` or `gave_up`. A vehicle already standing on a travel's goal does not change state for it. A started
mission cannot be revoked, reassigned or given another pallet. A vehicle has one mission in progress and may hold a queue
of confirmed ones, each following the one before.

A revocation is an event of its own: `mission.revoked` is emitted and `mission.state_changed` is not, because a mission not
started has no vehicle state to change. A collector of missions subscribes to `mission.revoked` as well as to
`mission.concluded`.

### Give-ups

An unloaded travel may give up when the traffic policy offers a `GiveUp(retry_after)` (see the
[intralogistics guide](intralogistics.md#the-policy)). The mission goes back to `confirmed` at the head of the vehicle's
queue, keeps its pallet and destination, counts the give-up, and the vehicle stands in `TRAFFIC_WAIT` where it stopped
for the positive retry delay; then it is ready and the mission starts again. During the delay the mission can be
revoked (the vehicle is idle at once) or the pallet replaced, and a charge decided for the vehicle ends the delay. A
loaded travel never gives up.

A charge's travel may give up too, as 0.18.0 let a charging travel give up. The charge keeps its reserved place and
counts the give-up (the policy bounds that count as it bounds a mission's); the vehicle stands out the retry delay in
`CHARGING_WAIT` where it stopped, and its travel to the station starts again when the delay ends. Meanwhile it may be
moved out of the way, as a vehicle queued at a full station may: then its travel starts again at the end of that move,
and the end of the delay starts nothing more. The stock rest slots leave it where it is (`View.delayed`): it goes on by
itself, and a move would spend energy that no charging rule budgets.

A vehicle in the retry delay of a mission may be moved out of the way: `Fleet.send` with the purpose `make_way`, and
the coordinator's make-way, accept it, as 0.18.0 moved the idle vehicle of a head-on pair after a give-up. The delay
keeps running during the move: when the move ends first, the vehicle waits in `TRAFFIC_WAIT` for the rest of the delay,
then is ready; when the delay ends first, it is ready at the end of the move. A `rest` move is still refused. A vehicle in
the retry delay of a charge's travel is not refused a `rest` move, as a vehicle queued at a full station is not; only
the stock rest slots leave it where it is.

## Fleet commands

A `Fleet` owns the vehicles of one type, their queues and a `MissionExecutor` that carries out their missions, moves and
charges. It takes no decision: it never chooses a vehicle, a station, a parking area, a position or a moment. It exposes
five commands, which anything may call at any time after activation. A command validates completely before it changes
anything, and either applies completely or raises `InvalidDecision` with the name of the rule it breaks and nothing
changed.

```python
Fleet(
    env=env,
    graph=env.layout.graph(),
    vehicles=agvs,  # one AGVType
    parking_areas=[park],
    charging_stations=[charger],
    traffic_controller=None,  # FreeFlowController()
    router=None,  # ShortestDistanceRouter()
    lookahead_margin=0.0,
    rules=None,  # a MissionRules of a layer above
    name=None,
)
```

A command called before activation fails with `LayoutNotReady`, since the vehicles have no node yet: call `env.activate()`
first. Without a coordinator, a mission given to an idle vehicle starts at once; with one, the vehicle is *ready* and the
coordinator starts the mission at the end of the instant's round.

| Command | Effect |
|---|---|
| `assign(pallet, destination, agv, after=None)` | confirms a mission and returns it |
| `revoke(mission)` | withdraws a confirmed mission |
| `replace_pallet(mission, pallet)` | gives a confirmed mission another pallet |
| `send(agv, target, purpose)` | moves a vehicle without a pallet to a node, parking area or station |
| `charge(agv, station, until=1.0)` | sends a vehicle to charge to `until` of its capacity |

### assign

The checks, in this order, with the rule each one raises:

1. the vehicle belongs to the fleet (`unknown_vehicle`);
2. the pallet is at a position (`pallet_not_at_position`) and no mission takes it (`pallet_taken`); the destination is not
   that position (`same_position`);
3. the destination's holder is live (`holder_retired`) and the destination is free (`destination_not_free`);
4. `AGVType.compatible` accepts the pallet and the destination (`incompatible`);
5. the vehicle has no charge (`vehicle_charging`);
6. without `after`, the queue is empty and the vehicle is not busy, unless it is on a rest or make-way move
   (`vehicle_busy`); with `after`, it is the last mission of the queue, or the mission in progress when the queue is empty,
   and neither concluded nor revoked (`queue_order`);
7. the holders' `check_reachable` for the pick-up and the drop-off;
8. `rules.check_assign` of a layer above;
9. a route from the vehicle's start node to the pallet's node, and from there to the destination's node with the pallet's
   weight (`unreachable`). The start node is where the vehicle will be: the node of a vehicle at rest, the node where a
   moving vehicle would come to rest, or the destination of the mission it follows.

It then reserves the pallet's exit and the destination, appends the mission to the queue and emits `mission.confirmed`.
`assign` does not look at transport requests: a pallet with an open request is assigned here all the same, and a sink that
removes it at the drop-off then raises `ValueError`. The coordinator's round refuses that case; call
`coordinator.cancel(request)` before assigning such a pallet by hand.

### revoke and replace_pallet

`revoke` requires a mission of the fleet (`unknown_mission`) that is still `confirmed` (`mission_started`), then
`rules.check_revoke`, then, for a mission that follows it, the routes of the follower's two legs from the start it would
get, composed as `assign` composes them (`unreachable`, naming the follower): in a staging row a follower may have been
reachable only from the revoked mission's drop-off. Both reservations are released, a follower now follows the revoked
mission's predecessor, and `mission.revoked` is emitted. A vehicle whose next mission it was and that has nothing in
progress becomes idle (`VEHICLE_IDLE`), or ready if a follower is now next (`VEHICLE_READY`). A transport request the
mission served stays closed.

`replace_pallet` makes the first checks of `revoke` (a mission of the fleet, `unknown_mission`, still `confirmed`,
`mission_started`), not `rules.check_revoke` or the routes of a follower, then those of the new pallet in `assign`
(position, exit, compatibility, `check_reachable`, `rules.check_replace`) and the routes from the mission's start node.
The exit reservation moves from the old pallet to the new one.

### send

`send(agv, target, purpose)` moves a vehicle without a pallet. `purpose` is `"rest"` (to a parking area or a node),
`"make_way"` (out of the way of a waiting vehicle) or `"charging"` (the travel of a charge; the fleet's `charge` makes it
itself), and it is the reason of the move's `agv.routed`. Another value raises `ValueError`. The checks, in order:

1. the vehicle belongs to the fleet (`unknown_vehicle`);
2. it is not busy and has an empty queue (`vehicle_busy`). Two exceptions: a vehicle whose charge request is queued at a
   full station and that stands still may be sent to rest or out of the way whatever its queue, and a vehicle standing out
   the retry delay of a give-up may be sent out of the way, not to rest. A moving vehicle is busy;
3. a parking area or a station named as the target belongs to the fleet (`unknown_station`; also for a parking area of
   another fleet);
4. the target is not the vehicle's own node (`same_node`);
5. a parking area has a place available, counting reservations (`parking_full`);
6. the router finds a route (`unreachable`);
7. for the purpose `rest`, the target is not a service node, unless it is the node of a parking area
   (`target_is_service_node`).

A bare node that is the node of a parking area of the fleet is that area: the first of the fleet's areas there with a place
available, else the first there, which is then refused as `parking_full`. A `ChargingStation` named as a target stands for
its node and reserves nothing. A move reserves a place of the parking area; the vehicle takes it on arrival and frees it
when it leaves, and a move that ends elsewhere gives the reservation back (`parking.released`).

A move that gives up carries no retry delay; the vehicle counts the give-ups of its rest and make-way moves until one of
its moves arrives or one of its missions concludes, and the traffic policy bounds that count as it bounds a mission's (see
the [intralogistics guide](intralogistics.md#deadlocks-and-stuck-waits)). A rest move that ends where it started, because its first claim was given up,
is recorded: `fleet.move_returned(agv)` returns the move's purpose until the instant ends, and `None` otherwise. The stock
rest slots do not send the same move again at that instant (it would end the same way, without end), and the round does not
fail such a vehicle for standing on a service node for that instant. `fleet.move_ended(agv)` returns the purpose of a move
that ended at this instant, arrived or given up, wherever it ended; the stock rest slots read it to take no decision for a
vehicle that may stay and has just ended a move, since they decide rest once per mission or charge (W68).

### charge

`charge(agv, station, until=1.0)` checks, in order: a vehicle of the fleet (`unknown_vehicle`) with a battery
(`no_battery`), not busy unless it is on a rest or make-way move (`vehicle_busy`), without a charge already
(`vehicle_charging`); a station of the fleet (`unknown_station`); `0 < until <= 1` (`invalid_level`); a level now below
`until * capacity` (`level_reached`); `rules.check_charge`; a route from the vehicle's start node (`unreachable`).

### The rule names

`control.RULES` holds every name a command or the round may raise; a layer above adds its own with `register_rules`.

| Source | Rules |
|---|---|
| fleet commands | `unknown_vehicle`, `pallet_not_at_position`, `pallet_taken`, `same_position`, `holder_retired`, `destination_not_free`, `incompatible`, `vehicle_charging`, `vehicle_busy`, `queue_order`, `unreachable`, `unknown_mission`, `mission_started`, `same_node`, `parking_full`, `target_is_service_node`, `no_battery`, `unknown_station`, `invalid_level`, `level_reached` |
| decision round | `stay_on_service_node`, `wait_not_later`, `request_closed`, `request_mismatch`, `not_idle` (see the [decisions guide](decisions.md#invalid-decisions-and-run-failures)) |
| holders of this release | `no_lift` (a `Rack` slot above the floor and a type without `lift`), `lane_blocked` and `lane_conflict` (a `StagingArea`), `no_pick_up` (a `Truck`); each is returned by the holder's `check_reachable` and raised by the command as `InvalidDecision` |

`unknown_station` covers a parking area that is not the fleet's as well as a charging station that is not.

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

with Environment() as env:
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

## Moves that a mission or a charge interrupts

A vehicle on a rest or make-way move may be given a mission (`assign`) or a charge (`charge`). The move is interrupted, and
the new work starts where the vehicle comes to rest. That node is the first node of the planned route, from the end of the
current arc on, whose distance covers the braking distance at the speed planned there (the end of the arc for a profile
without limits). `Fleet.start_node(agv)` returns it, and the fleet's route checks start from it.
`TravelExecutor.stop_node(agv)` answers the same question; read from a subscriber of an event emitted at a node the vehicle
passes at speed, it gives that node. One exception: a mission whose first travel enters a staging row does not start on a
junction of that row while the move's route has a later node; the move goes on to the first later node that is not such a
junction, and `Fleet.start_node(agv, pick_up=position)` (or `View.node(agv, pick_up=position)`) returns that node (see
[Lanes](intralogistics.md#lanes-the-rows-of-a-staging-area)).

The parking place the move had reserved is released at once (`parking.released`, reason `preempted`). A move interrupted
before its process ran does not travel at all. A mission given to a moving vehicle and revoked before the vehicle comes to
rest never starts. Vehicles on a mission or a travel to a charger are not interrupted.

## Parking areas and charging stations

Both facilities hold a place for a vehicle in three steps: it is reserved when a move towards it is decided, taken on
arrival, and freed when the vehicle has physically left the facility's node.

**`ParkingArea(env, name, node, capacity)`.** `reserve(agv)` (event `parking.reserved`), `arrive(agv)` (`parking.entered`),
`leave(agv)` (`parking.left`) and `release(agv, reason)` for a reservation that ends without an arrival
(`parking.released`, reason `preempted` or `stopped`). `available` is `capacity - len(parked) - len(reserved)`.
`arrive` called before activation records a vehicle that starts on the area's node, which takes a place without a
reservation; activation checks that it stands there. A model whose vehicles start on a parking node calls `arrive` for each
before `env.activate()`, as `build_simple_system` does; a vehicle that was not recorded is not parked.

**`ChargingStation(env, name, node, n_slots, ...)`.** The places of a fleet's vehicle follow the same steps: `reserve(agv)`
(`charging.reserved`), `arrive(agv)` (`charging.started`: the charge starts), `leave(agv)` (`charging.left`). The
vehicle keeps its place after its level is reached, until it leaves the station's node, so it takes no mission and no
other charge meanwhile. `recharge(agv, target_pct=1.0)` charges a vehicle that holds a place; a vehicle without one raises
`ValueError`, and `charging.ended` is emitted when the level is reached. That is all `charging.ended` means: the end of a
charge at a place, with no delta and no place freed (the place is freed by `charging.left`); an interrupted charge emits
none. The time of the charge drains no idle power, whatever state the vehicle is in.

A charge that finds no place available is queued: `request(agv)` (`charging.requested`) adds it to the station's
first-in-first-out `queue` and reserves nothing. The vehicle is in `CHARGING_WAIT` where it stands, and it drains idle power
there. When a place is freed, the oldest request gets it reserved (`charging.reserved` with `from_queue`), and its vehicle is
sent at once. `StationUse(occupied, reserved, queued, places)` summarises a station, as `View.station_use` returns it.

A vehicle queued at a full station may be moved by the rest slot, but only off a service node, never to a parking area: a
parking move spends energy that no charging rule budgeted. The stock rest slots follow this rule.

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

with Environment() as env:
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

The first vehicle leaves the station because the rest slot (`StayInPlace`) moves a charged vehicle off its station's node; a
model with charging and no rest slot keeps charged vehicles on their stations (see
[the decisions guide](decisions.md#the-stock-slots)).

## Rules that a layer above adds

`Fleet(rules=MissionRules())` is the hook of a layer built on the fleet. Its `check_assign`, `check_revoke`,
`check_replace` and `check_charge` run inside the command's validation, after the fleet's own checks and before the route
checks, and return the name of a registered rule or `None`. Its notifications `confirmed`, `revoked`, `replaced`,
`charging`, `concluded` and `departed` run after the command is applied. See
[the extension points](decisions.md#extension-points-for-a-layer-above).

## Events

The events of this guide are listed with their payloads in [Events, traces and KPIs](events-and-traces.md#the-fleet-layer)
and in the [logging tutorial](../tutorials/logging.md#the-fleet-layer-and-agvs).

## Next

- [Decision slots, the coordinator and the controller](decisions.md)
- [Intralogistics guide](intralogistics.md)
- [Building an AGV system](../tutorials/building-an-agv-system.md)
