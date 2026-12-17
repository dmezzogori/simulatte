# Intralogistics

`simulatte.intralogistics` models the transport of pallets by fleets of automated guided vehicles (AGVs): vehicles
drive on a network of nodes and arcs, pick pallets up, drop them off, park, charge and wait for one another. You
write the rules that decide which vehicle does what, or take the stock ones, and measure the result.

This page shows what the package contains and runs a first model. After it you know which page to read for what
you want to do.

Use it when the movement of goods is what you study: the size of a fleet, a dispatching rule, a charging rule,
the layout of the network, congestion. For a complete warehouse with production lines, racks, docks and orders,
start from the [plant warehouse](../plant/index.md), which is built on this package. You need Simulatte
[installed](../introduction/installation.md).

## The parts

![Five boxes joined by arrows from left to right: a transport request, a pallet and a destination; the coordinator, which asks its decision slots for dispatch, rest and charging; a mission, one pallet and one vehicle, reached by an arrow marked "a decision"; a fleet, vehicles on the network; and holders, positions that hold pallets, reached by an arrow marked "pick-up, drop-off"](../assets/intralogistics/parts.svg)

- A **pallet** is one unit of stock. It lies in a **position** of a holder, or stands on a vehicle.
- A **holder** owns positions and says how a vehicle serves them. The plain one is a buffer; the others are a
  stand, a rack, a staging area and a dock with its truck.
- A **transport request** is a pallet and a destination, waiting for a vehicle.
- A **mission** is the transport of one pallet by one vehicle: travel to the pallet, pick it up, travel to the
  destination, drop it off.
- A **fleet** owns the vehicles of one type. It moves them and checks every command, but takes no decision.
- The **coordinator** owns the open requests. When something happens it asks its **decision slots**: the dispatch
  slot gives requests to vehicles, the rest slot says where an idle vehicle goes, and the charging slot says when
  and where a vehicle charges.

Every decision is taken by a slot, and a slot is a small object that you can write. The library checks each
decision before it applies it, and a run that cannot go on ends with a failure that says why.

Two more parts are chosen for each fleet. A **traffic controller** decides whether vehicles take up room: by
default they do not, and with `ReservationController` they reserve the floor ahead and wait when it is taken. A
**router** chooses their routes.

## A first model

`build_simple_system` builds a small complete system, so that you can run one before you build your own:

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import build_simple_system

env = Environment(seed=42)
# two buffers, two vehicles, a parking area and a charging station on a line of 20 m
system = build_simple_system(env)

# four pallets from the source buffer to the sink buffer
requests = [system.transfer() for _ in range(4)]
env.run(until=120)

for request in requests:
    mission = request.mission
    picked, dropped = mission.picked_up_at, mission.dropped_off_at
    print(f"{request.pallet.id}: {mission.agv.id}", end=" ")
    print(f"picked up at {picked:4.1f} s, dropped off at {dropped:4.1f} s")
for agv in system.agvs:
    where = agv.current_node.id
    print(f"{agv.id}: {agv.state.name} at {where}, utilization {agv.utilization():.0%}")
```

```text
pallet-0: vehicle-0 picked up at  6.5 s, dropped off at 21.0 s
pallet-2: vehicle-1 picked up at  6.5 s, dropped off at 21.0 s
pallet-4: vehicle-0 picked up at 38.1 s, dropped off at 59.8 s
pallet-6: vehicle-1 picked up at 38.1 s, dropped off at 59.8 s
vehicle-0: CHARGING at N2, utilization 63%
vehicle-1: CHARGING at N2, utilization 63%
```

The builder puts a source buffer and a sink buffer at the ends of a line of 20 m, with a parking area and a
charging station between them, two vehicles, and a coordinator with stock slots. `system.transfer()` opens a
transport request from the source to the sink. The source holds pallets of two products in turn, and
`transfer()` asks for the first product, so the pallets carried have even numbers.

The two vehicles carry two pallets each. After their second mission their batteries are at 25 %, and the charging
slot sends them to the station at `N2`, where the run ends at 120 s. They have the same times because, by
default, nothing keeps vehicles apart.

The builder is for a first run and for tests: the
[API reference](../api/intralogistics/coordinator-and-decisions.md#simulatte.intralogistics.build_simple_system)
lists its arguments. The [tutorial](tutorial/network-and-buffers.md) builds a model part by part, which is how a
model of your own is made.

## Where to go next

| I want to | Read |
|---|---|
| build a model step by step | the tutorial, from [1. A network and two buffers](tutorial/network-and-buffers.md) |
| generate a network, or place facilities on the map | [Declare a network and place facilities](how-to/declare-a-network.md) |
| write the rule that dispatches, parks or charges vehicles | [Write a decision slot](how-to/write-a-decision-slot.md) |
| model a rack, a staging area or a dock | [Use the holders](how-to/use-the-holders.md) |
| give vehicles a battery and a charging station | [Add charging](how-to/add-charging.md) |
| make vehicles wait for one another, without deadlocks | [Enable traffic control](how-to/enable-traffic-control.md) |
| route by time or around congestion | [Choose a router](how-to/choose-a-router.md) |
| measure a fleet | [Read fleet and traffic KPIs](how-to/read-fleet-and-traffic-kpis.md) |
| find out why a run failed | [Diagnose a RunFailure](how-to/diagnose-a-run-failure.md) |
| read whole models | the [examples](examples/index.md) |
| watch a run | [Studio](../studio/index.md) |

To understand why the model behaves as it does, read the explanation pages:
[Pallets, holders and missions](explanation/pallets-holders-missions.md),
[The decision round](explanation/decision-round.md), [The traffic model](explanation/traffic.md) and
[Layouts and networks](explanation/layouts.md).

To look a fact up, use the reference:

- for decisions: [the view's queries](reference/view.md) and
  [triggers, decisions and rule names](reference/decisions-and-rules.md);
- for the fleet and what it serves: [fleet commands and mission states](reference/fleet-and-missions.md) and
  [holders](reference/holders.md);
- for movement: [traffic control](reference/traffic.md) and [routers](reference/routing.md);
- for the floor: [network declarations](reference/network-declarations.md),
  [placement rules](reference/placement.md) and [layout files](reference/layout-files.md);
- for results: [KPIs](reference/kpis.md) and [recorded state](reference/recorded-state.md);
- before you design a network: [known limits](reference/known-limits.md).

Every class and function is in the [API reference](../api/intralogistics.md).
