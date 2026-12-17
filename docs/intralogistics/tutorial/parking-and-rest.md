# 3. Parking and a rest slot

This step of the [tutorial](network-and-buffers.md) gives idle vehicles a place to wait and a rule that sends
them there. After it you know what the rest slot decides.

You need the `agv.py` of [step 2](fleet-and-dispatch.md).

## The model

![The loop of step 1 with a two-way spur from the node N3 up to a new node PARK, where the parking area is](../../assets/intralogistics/tutorial-parking.svg)

A parking area sits on a spur off the loop, so that a parked vehicle is in nobody's way.

## The program

Change the marked lines:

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
    SKU,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit

env = Environment(seed=42)

store, n1, line = Node("STORE", 0, 0), Node("N1", 15, 0), Node("LINE", 30, 0)
n2, n3, n4 = Node("N2", 30, 10), Node("N3", 15, 10), Node("N4", 0, 10)
park = Node("PARK", 15, 16)  # new
loop = [store, n1, line, n2, n3, n4]
arcs = [Arc(a, b, bidirectional=False) for a, b in zip(loop, loop[1:] + loop[:1])]
arcs.append(Arc(n3, park))  # new: a two-way spur off the loop
layout = env.layout
layout.set_network(Explicit(LayoutGraph([*loop, park], arcs)))

box = SKU("box", weight=20.0, volume=1.0)
storage = Buffer(env=env, name="Storage", node=layout.node("STORE"), capacity=10, initial={box: 6}, pick_time=6.0)
assembly = Buffer(env=env, name="Assembly", node=layout.node("LINE"), capacity=10, put_time=4.0)

cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5),
    battery_capacity=None,
    load_time=3.0,
    unload_time=3.0,
)
agvs = [AGV(env=env, agv_type=cart, initial_node=layout.node("PARK")) for _ in range(2)]  # changed: they start parked
parking = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=2)  # new
for agv in agvs:
    parking.arrive(agv)  # new: each vehicle takes a place before the run
fleet = Fleet(env=env, graph=layout.graph(), vehicles=agvs, parking_areas=[parking])  # changed
controller = Controller(dispatch=NearestIdle(), rest=NearestParking())  # changed: a rest slot
coordinator = Coordinator(env=env, fleets=[fleet], controller=controller)

requests = [coordinator.request(storage.available(box), assembly) for _ in range(4)]

env.run()

print(f"t = {env.now:.1f} s")
for request in requests:
    mission = request.mission
    print(
        f"{request.id}: {mission.agv.id} confirmed {mission.confirmed_at:5.1f}, "
        f"picked up {mission.picked_up_at:5.1f}, dropped off {mission.dropped_off_at:5.1f}"
    )
for agv in agvs:
    print(f"{agv.id}: {agv.state.name} at {agv.current_node.id}")
print(f"Parking: {parking.capacity - parking.available} of {parking.capacity} places taken")
```

```text
t = 161.7 s
request-0: agv-0 confirmed   0.0, picked up  32.7, dropped off  62.7
request-1: agv-1 confirmed   0.0, picked up  32.7, dropped off  62.7
request-2: agv-0 confirmed  62.7, picked up 108.0, dropped off 138.0
request-3: agv-1 confirmed  62.7, picked up 108.0, dropped off 138.0
agv-0: IDLE at PARK
agv-1: IDLE at PARK
Parking: 2 of 2 places taken
```

## What was added

- **The spur.** `PARK` is joined to `N3` by a two-way arc, since vehicles go in and come out.
- **The parking area.** `ParkingArea` has a node and a number of places. The fleet is told about it with
  `parking_areas=`.
- **The start.** The vehicles now start at `PARK`. `parking.arrive(agv)` gives each its place before the run;
  without it they would stand on the node without holding a place.
- **The rest slot.** `rest=NearestParking()` decides what a vehicle does when it becomes idle: it sends it to the
  nearest parking area with a free place. The other stock rest slot, `StayInPlace`, leaves it where it is.

## Reading the output

Both vehicles end the run parked. The run is longer than in step 2, 161.7 s against 124.0 s, because the missions
start from the parking area and the vehicles drive back to it at the end.

The second pair of missions is confirmed at 62.7 s, the instant the first pair is dropped off. The controller
asks the dispatch slot before the rest slot, so a vehicle with a request waiting takes it and is never sent to
park.

[The decision round](../explanation/decision-round.md#decisions-are-taken-at-the-end-of-an-instant) explains when
each slot is asked and in which order.

Next: [4. Your own dispatch slot](your-own-dispatch-slot.md).
