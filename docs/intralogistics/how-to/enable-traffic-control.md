# Enable traffic control and design the layout for it

This how-to makes the vehicles of a model take up room, so that they wait for one another, and shows how to lay
out a network on which they do not block each other for good. After it you can switch traffic control on and
read whether your layout copes.

You should have a model with a fleet, a coordinator and a rest slot, as after
[step 3 of the tutorial](../tutorial/parking-and-rest.md).

By default a fleet runs under free flow: vehicles share nodes and arcs and never wait. That is right when
congestion is not what you study. With `ReservationController` a vehicle moves only over the nodes and arcs it
has reserved, and waits when they are taken.

## 1. Give the vehicle type a length

```python
cart = AGVType(name="cart", speed_profile=profile, battery_capacity=None, length=1.2, min_gap=0.3)
```

`length` is required: without it the fleet is refused. `min_gap`, 0 by default, is the distance a vehicle keeps
to the one ahead.

## 2. Give the fleet a reservation controller

```python
traffic = ReservationController(env=env, graph=env.layout.graph())
fleet = Fleet(..., traffic_controller=traffic)
```

Make one controller for the environment, before the run, and give it to every fleet that shares the floor.

## 3. Say how many vehicles a node holds

A node holds one vehicle unless you say otherwise, with the network:

```python
env.layout.set_network(Explicit(graph, capacities={"W": 2, "E": 2}))  # or capacity=2 for every node
```

The node of a parking area or a charging station holds as many vehicles as the facility has places.

## 4. Keep a rest slot

Under traffic control an idle vehicle may not rest on a **service node**: a node from which a holder or a
charging station is served. The rest slot moves it off, and a controller that leaves it there fails the run:
[the service-node rule](../reference/decisions-and-rules.md#the-service-node-rule). Give the controller `NearestParking` or `StayInPlace`,
and the fleet a parking area with a place for every vehicle.

## 5. Design the layout

A wait ends when the vehicle ahead moves on. It never ends when two vehicles each need what the other holds: that
is a deadlock, and a deadlock that cannot be broken fails the run. Deadlocks come from layouts with no place for
one vehicle to let another by.

- **Give vehicles a place to pass.** A siding, a second way between two junctions, lets opposite traffic pass. So
  does an arc declared with `passing=True` whose end nodes hold two vehicles. A pass costs no time unless you
  give the controller a [passing speed](../reference/traffic.md#passing-speed).
- **Give nodes room.** A capacity above 1 on junctions and on bays, the nodes where vehicles are served, lets a
  vehicle wait there without blocking the one that must get past.
- **Give idle vehicles somewhere to go.** Parking areas off the main routes are where idle vehicles are sent to
  make way. Without them idle vehicles end up on the routes and in front of bays.
- **Use one-way loops** around bays and in busy areas, so that vehicles do not meet head-on at all.
- **Split long arcs.** An arc is reserved whole, so on a long one a follower waits until the leader has left it.
  `Explicit(graph, block_length=5.0)` cuts every longer arc into equal pieces.

The controller already protects a chain of two-way arcs between two junctions: it lets vehicles into it from one end
at a time. A vehicle bound for a dead end waits outside it until the dead end is free.

## 6. Choose what happens in a wait

`ReservationController(policy=...)` takes a traffic policy:

| Policy | A blocked vehicle | A deadlock |
|---|---|---|
| `StandardTrafficPolicy()`, the default | waits, and after 30 s looks for a detour | one vehicle is rerouted, steps aside or gives up its travel; idle vehicles are asked to make way |
| `WaitOnly()` | waits | fails the run |

Use `WaitOnly` to find out whether a layout is free of deadlocks by itself.

## The complete program

Two vehicles carry pallets in both directions along a two-way corridor. Between `C` and `D` a siding gives a
second way, and the parking area is on it.

![A corridor of four nodes in a line, W, C, D and E, 15 m apart, with a fifth node S above the middle joined to C and to D; the buffers West and West-In are at W, East and East-In at E, both nodes of capacity 2, and the parking area Siding is at S](../../assets/intralogistics/siding-network.svg)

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
    TrafficKPIs,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit

env = Environment(seed=7)
w, c, d, e, s = Node("W", 0, 0), Node("C", 15, 0), Node("D", 30, 0), Node("E", 45, 0), Node("S", 22.5, 6)
arcs = [Arc(w, c), Arc(c, d), Arc(d, e)]  # a two-way corridor
arcs += [Arc(c, s), Arc(s, d)]  # a siding: a second way between C and D, with the parking area on it
# Step 3: the two bays hold two vehicles each, so that one can wait while the other is served.
env.layout.set_network(Explicit(LayoutGraph([w, c, d, e, s], arcs), capacities={"W": 2, "E": 2}))
node = env.layout.node

box = SKU("box", weight=10.0, volume=0.1)
west = Buffer(env=env, name="West", node=node("W"), capacity=4, source=[box], pick_time=5.0)
west_in = Buffer(env=env, name="West-In", node=node("W"), capacity=4, sink=True, put_time=5.0)
east = Buffer(env=env, name="East", node=node("E"), capacity=4, source=[box], pick_time=5.0)
east_in = Buffer(env=env, name="East-In", node=node("E"), capacity=4, sink=True, put_time=5.0)

# Steps 1 and 2: a length on the vehicle type, and one controller for the environment.
profile = TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5)
cart = AGVType(name="cart", speed_profile=profile, battery_capacity=None, length=1.2, min_gap=0.3)
agvs = [AGV(env=env, agv_type=cart, initial_node=node("S")) for _ in range(2)]
park = ParkingArea(env=env, name="Siding", node=node("S"), capacity=2)
for agv in agvs:
    park.arrive(agv)
traffic = ReservationController(env=env, graph=env.layout.graph())
fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=agvs, parking_areas=[park], traffic_controller=traffic)
# Step 4: a rest slot, so that idle vehicles leave the nodes where others are served.
coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking()))
kpis = TrafficKPIs(fleet).attach(env)
requests = []


def orders():
    for i in range(12):  # one transfer every 20 s, in alternate directions
        origin, destination = (west, east_in) if i % 2 == 0 else (east, west_in)
        requests.append(coordinator.request(origin.available(box), destination))
        yield env.timeout(20.0)


env.process(orders())
env.run()
done = sum(request.mission is not None and request.mission.concluded_at is not None for request in requests)
print(f"t = {env.now:.1f} s: {done} of {len(requests)} transfers delivered")
for name, value in kpis.scalars().items():
    print(f"{name}: {value:.1f}")
```

```text
t = 602.8 s: 12 of 12 transfers delivered
fleet-0/blocked_time: 203.5
fleet-0/waits: 22.0
fleet-0/stuck_waits: 0.0
fleet-0/deadlocks_resolved: 0.0
fleet-0/deadlocks_unresolved: 0.0
fleet-0/reroutes: 0.0
fleet-0/make_way_moves: 0.0
fleet-0/give_ups: 0.0
```

All twelve transfers are delivered. There were 22 waits, 203.5 s in all, and no deadlock: every wait ended because
the vehicle ahead moved on. A layout in trouble shows as `stuck_waits`, `deadlocks_resolved` or `give_ups` above 0
long before a run fails.

[Traffic control](../reference/traffic.md) lists the controller's arguments, the
[policies and the reactions](../reference/traffic.md#the-policy);
[The traffic model](../explanation/traffic.md) explains reservations and deadlocks, and
[Known limits](../reference/known-limits.md#traffic) says where a layout can still deadlock. To see the waits on a map,
record the run and open it in [Studio](../../studio/reading-the-map.md#traffic).
