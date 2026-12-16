# Pallets, holders and missions

This page explains the objects that a transport model is made of: pallets, the positions and holders that keep
them, the vehicles, and the missions that move a pallet from one position to another. After it you can read a
mission's life in the events of a run and know when a pallet changes hands and which object owns each rule.

Read the [intralogistics overview](../index.md) first. The exact rules are in the reference pages:
[Holders](../reference/holders.md) and [Fleet commands and mission states](../reference/fleet-and-missions.md).

## Stock is individual pallets

A `Pallet` is one unit of stock with a `sku`. At every instant it is in exactly one place: in a `Position` of a
holder, or on a vehicle. `pallet.holder` says which. A vehicle carries one pallet or none, so a model has no
load capacity to check, only compatibility between a vehicle type and what it is asked to carry.

A `Position` holds at most one pallet and is served from one node of the network. It is in one of three states:

| State | Meaning |
|---|---|
| `free` | no pallet and no reservation |
| `reserved` | a mission will bring a pallet here |
| `occupied` | it holds a pallet; a mission may already be set to take it |

A mission reserves both ends when it is confirmed: the destination position, and the exit of the pallet from
its origin. Two missions therefore never race for one pallet or one free place, and a decision taken later sees
what earlier decisions already claimed.

## Holders say how positions are served

A holder is an entity that owns positions and answers three questions about each: from which node a vehicle
serves it, whether a service is allowed now, and how long it takes. The library has six kinds.

| Holder | What it models |
|---|---|
| `Buffer` | positions served from one node, with an optional endless source or sink of pallets |
| `Stand` | one handover position, such as the output of a line |
| `Rack` | slots on several levels along an aisle, reached with a lift |
| `StagingArea` | a grid of floor positions in rows, each entered and left by the same end |
| `Dock` | the place of one truck |
| `Truck` | the positions of a truck's bed, loaded from its dock's node |

A holder can refuse a service. A rack refuses a slot above the floor to a vehicle without a lift, a staging
area refuses a position behind an occupied one, and a truck refuses every pick-up. The refusal has a rule
name, and a decision that meets it is invalid: nothing changes. [Holders](../reference/holders.md) lists each
kind's constructor, service and refusals.

## A pallet moves at the physical event

A position changes when the pallet changes hands, not when a service starts. A pallet being picked up stays at
its position until the pick-up ends; one being dropped off stays on the vehicle until the drop-off ends. The
event `pallet.moved` marks that instant.

This is why the stock is consistent after every event: each pallet is at one position or on one vehicle, each
position holds at most one pallet, and every reservation belongs to a mission that is still alive. A collector
or a decision slot that reads the model between two events never sees a pallet in two places or in none.

A service can have phases around that instant. A drop-off in a rack lifts the pallet before it and lowers the
forks after it; a drop-off in a truck drives in before it and out after it. A holder can also make a service
exclusive, so that a second vehicle waits its turn.

## The life of a mission

A `Mission` moves one pallet from its position to a destination position with one vehicle. It is created by
the fleet's command `assign` and goes through these states:

```mermaid
stateDiagram-v2
    [*] --> confirmed: assign
    confirmed --> unloaded_travel: started
    unloaded_travel --> confirmed: gave_up
    unloaded_travel --> picking_up: arrived
    picking_up --> loaded_travel: picked_up
    loaded_travel --> dropping_off: arrived
    dropping_off --> concluded: dropped_off
    dropping_off --> leaving: dropped_off
    leaving --> concluded: left
    confirmed --> revoked: revoke
    concluded --> [*]
    revoked --> [*]
```

The labels are the reasons that the event `mission.state_changed` carries. Three things in the diagram are
worth knowing:

- **A confirmed mission waits in the vehicle's queue.** A vehicle has one mission in progress and may hold a
  queue of confirmed ones. Only a confirmed mission can be revoked or given another pallet; once started, a
  mission runs to its end.
- **Only the unloaded travel can give up.** When traffic blocks a vehicle on its way to the pallet, the
  traffic policy may let it give up: the mission returns to `confirmed` at the head of the queue and starts
  again after a short delay. A vehicle with a pallet on board never gives up.
- **`leaving` exists only where the holder has a way out**, such as a truck's bed. The pallet is already in
  place; the mission ends when the vehicle is out.

A vehicle that already stands on the node of a travel's goal travels nothing: the mission passes through that
travel's state within the instant.

The program below loads one pallet into a truck and prints the mission's states and the instant the pallet
changes hands:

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
    Node,
    SKU,
    TrapezoidalProfile,
    Truck,
)
from simulatte.intralogistics.events import MissionStateChanged, PalletMoved
from simulatte.layout import Explicit

with Environment(seed=7) as env:
    p, a, d = Node("P", 0, 0), Node("A", 10, 0), Node("D", 30, 0)
    env.layout.set_network(Explicit(LayoutGraph([p, a, d], [Arc(p, a), Arc(a, d)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=2, initial={box: 1}, pick_time=4.0)
    dock = Dock(env=env, name="Dock", node=env.layout.node("D"), length=6.0, width=2.5)
    truck = Truck(env=env, dock=dock, capacity=2, name="Truck")
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=None,
        unload_time=2.0,
    )
    agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("P"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
    Coordinator(env=env, fleets=[fleet])

    def show(event):
        if isinstance(event, PalletMoved):
            print(f"{event.t:5.1f}  pallet.moved")
        else:
            print(f"{event.t:5.1f}  {event.state:<16}{event.reason}")

    env.bus.subscribe(show, (MissionStateChanged, PalletMoved))
    env.activate()
    mission = fleet.assign(store.pallets()[0], truck.positions[0], agv)
    env.run()
    print(f"{mission.id} is {mission.state.value}; {truck.id} holds {len(truck.pallets())} pallet")
```

```text
  0.0  unloaded_travel started
  7.0  picking_up      arrived
 11.0  pallet.moved
 11.0  loaded_travel   picked_up
 23.0  dropping_off    arrived
 26.5  pallet.moved
 26.5  leaving         dropped_off
 28.0  concluded       left
mission-0 is concluded; Truck holds 1 pallet
```

The pallet moves twice: onto the vehicle when the pick-up ends, and into the truck when the drop-off ends.
The mission is concluded later, when the vehicle has driven out of the bed.

## Vehicles and their states

An `AGV` has a type, `AGVType`, which holds its speed profile, its battery, its length and the predicate that
says which pallets and positions it is compatible with. At every instant a vehicle is in one of eight states,
whose durations sum to the observed time:

| State | The vehicle |
|---|---|
| `IDLE` | has nothing in progress |
| `UNLOADED_TRAVEL`, `LOADED_TRAVEL` | travels, whatever the purpose of the travel |
| `SERVICE` | picks up or drops off |
| `TRAFFIC_WAIT` | waits for traffic, or stands out the delay after a give-up |
| `OPERATIONAL_WAIT` | has a started mission that waits for something other than traffic, such as its turn at a rack |
| `CHARGING_WAIT` | waits for a place at a charging station |
| `CHARGING` | charges |

The travel, service and the two waits of a mission count as busy; `utilization` is the share of time in them.

## The fleet executes and never decides

A `Fleet` owns the vehicles of one type and five commands: `assign`, `revoke`, `replace_pallet`, `send` and
`charge`. It never chooses a vehicle, a station, a parking area, a position or a moment. Something else
decides, and the fleet checks the decision and carries it out.

Each command checks everything before it changes anything. It either applies completely or raises
`InvalidDecision` with the name of the rule it breaks, and the model is as it was. This is what lets you write
your own decision logic without being able to corrupt the stock: a wrong decision is reported, never half
applied.

Decisions normally come from the slots of a coordinator, which [The decision round](decision-round.md)
explains. How a travel is granted the floor it moves on is the subject of [The traffic model](traffic.md).

## Places to park and to charge

A `ParkingArea` and a `ChargingStation` hold a place for a vehicle in three steps: the place is reserved when
the move towards it is decided, taken when the vehicle arrives, and freed when the vehicle has left the
facility's node. Reserving at the decision means that two vehicles are never sent to the last place.

A charged vehicle keeps its place until it leaves the station's node, and takes no mission meanwhile. A charge
decided for a full station is queued, first in first out, and the vehicle waits where it stands.
[Fleet commands and mission states](../reference/fleet-and-missions.md#parking-areas-and-charging-stations)
has the details.
