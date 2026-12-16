# The traffic model

This page explains how vehicles are kept apart: what a vehicle holds as it moves, why it waits, how a deadlock
forms and how it is resolved, and why the rows of a staging area are declared as they are. After it you can
read the waits of a run, choose between the two traffic policies and design a network that does not deadlock.

Read [Pallets, holders and missions](pallets-holders-missions.md) first. The rules are stated in full in
[Traffic control](../reference/traffic.md), and what you can still meet in [Known limits](../reference/known-limits.md).

## Two controllers

Every fleet has a traffic controller, which grants its vehicles the right to move.

- **`FreeFlowController`**, the default, grants everything at once. Vehicles never wait for one another and
  can share nodes and arcs. Travel times are those of a vehicle alone on the network. Use it when traffic is
  not what you study.
- **`ReservationController`** enforces occupancy. A vehicle moves only on floor that it holds, so two vehicles
  never share a node beyond its capacity and never meet head-on between two nodes. Use it when congestion, blocking
  and waiting are part of what you measure.

The rest of this page is about `ReservationController`. The model has no continuous collision avoidance:
vehicles are kept apart only by what they hold.

## What a vehicle holds

The controller derives its resources from the network when the run starts.

```mermaid
flowchart LR
    subgraph branch["dead-end branch with root J"]
        BAY --- X
    end
    X --- J
    J --- PARK["PARK, capacity 2"]
    J --- C1
    subgraph corridor["corridor between J and K"]
        C1 --- C2
    end
    C2 --- K["K, capacity 2"]
    K --- OUT
```

*A small network. `J` has three neighbours and `K` has room for two vehicles, so the chain of arcs between them
is a corridor, and `BAY` and `X` form a dead-end branch.*

- A **node** admits as many vehicles as its capacity, 1 unless you declare more.
- A **segment** is the floor between two adjacent nodes: one segment for an arc and its way back. Vehicles on
  it all travel the same way, unless the arc is declared with `passing=True`.
- A **zone** is a set of nodes and segments that you declare with the network; at most its capacity of
  vehicles may hold any of them. An intersection that admits one vehicle at a time is a zone.
- A **corridor** is derived for you: a chain of segments without `passing` between two nodes where vehicles can get
  out of each other's way. Vehicles in a corridor all travel in the same direction, and a vehicle going the
  other way waits at its end until the corridor is empty of oncoming traffic.
- A **dead-end branch** is derived too: the nodes from a leaf of the network up to the first node with a way
  round. A vehicle claims the whole of its way into a branch before it leaves that node, so a vehicle that
  cannot get in waits where it does not block the way out.

Corridors and branches exist because a stretch with no room to pass is where two vehicles block each other
for good. Granting the stretch as a whole moves the wait to its ends, where another vehicle can still pass.

### Length

A vehicle type has a `length` and a `min_gap`, the distance it keeps to the vehicle ahead. Their sum is its
**extent**. The controller keeps every node and segment under the vehicle's body held until its front is one
extent past them, so longer vehicles hold more floor and follow each other at a distance.
`ReservationController` requires a `length` on every vehicle type.

## Claims and waits

For each leg of its route a vehicle claims the segment in its direction, the node at its end, and every zone
and corridor that contains them. A claim is granted **all at once or not at all**, and a granted resource is
never taken back. Half-granted claims are how vehicles end up facing each other, so there are none.

A moving vehicle claims ahead of itself: the next leg plus its braking distance. When every claim is granted
at once, the vehicle never slows, and its travel times equal those under free flow.

When a vehicle reaches the last node it holds with its next claim still pending, it stops and waits. The
event `traffic.wait_started` names the resources it needs and the vehicles that hold them. Resources are
released as the tail of the holder clears them, and each release grants every pending claim that has become
admissible.

![Two vehicles on a corridor: one is amber with a dashed ring and a dashed line to the vehicle it waits for, whose floor is tinted blue](../../assets/studio/map-wait.png)

<!-- The harness shot `corridor-true` (node studio/harness/render.mjs): the fixture corridor-wait of studio/fixtures/map, a frame of examples/intralogistics_traffic.py recorded with seed 19. -->

*A wait as Studio draws it. The floor that the leading vehicle holds is tinted, and a dashed line joins the
waiting vehicle to the one that blocks it.*

## The policy decides what a waiting vehicle does

While a vehicle waits, the controller asks its **traffic policy**. The policy never moves anything; it
proposes reactions, and the controller stages the first that can succeed:

| Reaction | The waiting vehicle |
|---|---|
| keep waiting | stays, and may be reviewed again after a delay |
| reroute | takes another route around what blocks it |
| step aside | moves to a nearby node that is free, then routes to its goal again |
| give up | ends its travel where it stands; only a vehicle without a pallet may |

The library has two policies.

- **`StandardTrafficPolicy`**, the default, keeps waiting at first, tries a reroute at each review, resolves
  deadlocks, and asks idle vehicles that stand in the way to move.
- **`WaitOnly`** does none of that. Every blocked vehicle waits, no deadlock is broken and no idle vehicle is
  asked to move. It is a reference: it shows what the network and your decisions produce without help from
  traffic control.

### Idle vehicles make way

An idle vehicle holds the node it stands on. Under the standard policy, when it blocks a waiting vehicle the
controller looks for a node where it can rest out of the way, preferring a parking area, and the coordinator
sends it there. This is a **make-way move**. It is why a network needs places off the main routes for vehicles
with nothing to do.

## Deadlocks

A **deadlock** is a set of waiting vehicles none of which could proceed even if every other vehicle released
everything. In the network above it forms like this:

```mermaid
flowchart LR
    J --- C1
    C1 --- C2["C2: vehicle 1, with a pallet for OUT"]
    C2 --- K["K, capacity 2"]
    K --- OUT["OUT: vehicle 0, going back to BAY"]
    OUT -. "waits for the corridor" .-> C2
    C2 -. "waits for OUT" .-> OUT
```

Vehicle 0 has dropped its pallet at `OUT` and needs the corridor to go back, which vehicle 1 holds. Vehicle 1
comes down the corridor with a pallet and needs `OUT`, the end of a dead-end branch, where vehicle 0 stands.
Each waits for the other.

The controller looks for a deadlock each time a vehicle starts to wait. It asks the policy, and the standard
policy moves the least important member first: lowest priority, without a pallet before with one, latest to
wait. The program below runs that network with two vehicles and prints the waits and the deadlock:

```python { .run }
from simulatte import Environment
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
    ReservationController,
    SKU,
    TrapezoidalProfile,
)
from simulatte.intralogistics.events import TrafficDeadlock, TrafficWaitEnded, TrafficWaitStarted
from simulatte.layout import Explicit

with Environment(seed=7) as env:
    bay, x, j, park = Node("BAY", 0, 0), Node("X", 10, 0), Node("J", 20, 0), Node("PARK", 20, 10)
    c1, c2, k, out = Node("C1", 30, 0), Node("C2", 40, 0), Node("K", 50, 0), Node("OUT", 60, 0)
    graph = LayoutGraph(
        [bay, x, j, c1, c2, k, out, park],
        [Arc(bay, x), Arc(x, j), Arc(j, c1), Arc(c1, c2), Arc(c2, k), Arc(k, out), Arc(j, park)],
    )
    layout = env.layout
    layout.set_network(Explicit(graph, capacities={"K": 2}))
    box = SKU("box", weight=1.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=layout.node("BAY"), capacity=10, source=[box], pick_time=5.0)
    line = Buffer(env=env, name="Line", node=layout.node("OUT"), capacity=10, sink=True, put_time=5.0)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5),
        battery_capacity=None,
        length=1.2,  # required by ReservationController
        min_gap=0.3,
    )
    agvs = [AGV(env=env, agv_type=cart, initial_node=layout.node("PARK")) for _ in range(2)]
    parking = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=2)  # PARK admits two
    for agv in agvs:
        parking.arrive(agv)  # the vehicles start parked
    traffic = ReservationController(env=env, graph=layout.graph())
    fleet = Fleet(env=env, graph=layout.graph(), vehicles=agvs, parking_areas=[parking], traffic_controller=traffic)
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
    )

    def show(event):
        if isinstance(event, TrafficDeadlock):
            print(f"{event.t:6.1f}  deadlock of {', '.join(event.agvs)}: {event.victim} takes {event.action}")
        elif isinstance(event, TrafficWaitStarted):
            print(f"{event.t:6.1f}  {event.agv} waits for {', '.join(event.blockers)}")
        else:
            print(f"{event.t:6.1f}  {event.agv} goes on: {event.reason}")

    env.bus.subscribe(show, (TrafficWaitStarted, TrafficWaitEnded, TrafficDeadlock))
    for _ in range(3):
        coordinator.request(store.available(box), line)
    env.run()
    print(f"{len(line.pallets())} pallets left at the line, {env.now:.1f} s")
```

```text
   0.0  agv-1 waits for agv-0
  43.8  agv-1 goes on: granted
  76.0  agv-0 waits for agv-1
 101.5  agv-1 waits for agv-0
 101.5  agv-0 goes on: stepped_aside
 101.5  deadlock of agv-0, agv-1: agv-0 takes step_aside
 111.2  agv-1 goes on: granted
 111.2  agv-0 waits for agv-1
 120.3  agv-0 goes on: granted
0 pallets left at the line, 249.0 s
```

At 101.5 the two vehicles face each other as in the drawing. Vehicle 0 has no pallet, so it is the one that
moves: it steps aside to `K`, which has room for two, and vehicle 1 passes it to reach `OUT`.

When no reaction succeeds, the deadlock stands and the run fails with `RunFailure("deadlock")`. Its diagnosis
names the members, what each holds and what it still needs. Under `WaitOnly` every deadlock ends the run this
way, which is what makes it a reference: a run that completes under `WaitOnly` had no deadlock at all.

### A stuck wait is not a deadlock

A wait is **stuck** when every vehicle that blocks it is idle, or is itself in a stuck wait. The blocker is
not waiting for anything; it has no reason to move. The controller reports it once with `traffic.wait_stuck`
and the run goes on, since the wait can still end if a decision moves the idle vehicle.

Under the standard policy the idle vehicle is asked to make way, so stuck waits are rare. Under `WaitOnly` a
vehicle can wait behind an idle one to the end of the run. That shows in the KPIs `stuck_waits` and
`blocked_time`, and does not fail the run.

## Designing a network that does not deadlock

Deadlocks and stuck waits come from networks with no place for one vehicle to let another by.

- **Give vehicles a place to pass.** A siding, a second way between two junctions, or an arc declared with
  `passing=True` whose end nodes have room for two vehicles.
- **Give nodes room.** A capacity above 1 on junctions, bays and charger nodes lets a vehicle wait there
  without blocking the one that has to get past.
- **Give idle vehicles somewhere to go.** Parking areas off the main routes are where rest and make-way moves
  send them. Without parking, idle vehicles end up on the routes and in front of bays.
- **Use one-way loops** around bays and in busy areas, so that vehicles do not meet head-on at all.
- **Split long arcs into blocks.** A claim holds a whole segment, so on a long arc a follower waits until the
  leader has left it. `block_length` in the network declaration cuts every longer arc into equal pieces.

## The rows of a staging area

A staging area is a grid of floor positions in which each row takes one vehicle at a time: a vehicle enters a row from one end,
serves its position and leaves by the end it entered. Two things can go wrong in a row, and each has its own
guard.

**Pallets in the way.** A position behind an occupied one cannot be reached. The staging area refuses such a
mission when it is decided, with the rule `lane_blocked`.

**Vehicles in the way.** One vehicle fits in a row. The network declares a zone of capacity 1 over each row,
and the zone is claimed one leg early.

```mermaid
flowchart LR
    W["W: a vehicle waits here"] --> JS["junction"]
    JS --> E["aisle"]
    JS --- SA["access"]
    subgraph row["one row: a zone of capacity 1"]
        SA --- P0
        P0 --- P1
        P1 --- P2
        P2 --- EA["access"]
    end
    EA --- JE["junction"]
```

*A row between two aisles. Its zone covers the positions and both access nodes.*

The zone covers the access nodes, and is claimed with the leg onto the junction. A vehicle that finds the row
held therefore waits on the node **before** the junction, and the junction stays free for the vehicle inside
to leave by. If the zone covered the positions only, the waiting vehicle would stand on the junction, and
every wait for an occupied row would end in a deadlock.

For the same reason a junction is a service node, where no vehicle rests, and no corridor is derived through a
row: the row's zone alone governs it. `StagingArea` checks the declaration when the run starts and refuses a
network that declares its rows differently. [Staging areas](../reference/holders.md#stagingarea) lists what it
checks.

On aisles that are one-way, with the rows the only two-way pieces, this arrangement has no cycle. Two-way
aisles beside a staging area can still deadlock under `WaitOnly`; see [Known limits](../reference/known-limits.md).

## Where next

- The how-tos of the [intralogistics section](../index.md) enable traffic control on a model of your own.
- [Traffic control](../reference/traffic.md) has every rule, argument and event.
- [Traffic and deadlocks in the plant](../../plant/explanation/traffic.md) applies the model to the plant
  warehouse.
