# 2. A fleet and dispatch

This step of the [tutorial](network-and-buffers.md) adds two vehicles and has them carry four pallets. After it
you know what a transport request, a mission and a dispatch slot are.

You need the `agv.py` of [step 1](network-and-buffers.md).

## The program

Add the two marked parts and replace the prints:

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    SKU,
    AGVType,
    Arc,
    Buffer,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    NearestIdle,
    Node,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit

env = Environment(seed=42)

store, n1, line = Node("STORE", 0, 0), Node("N1", 15, 0), Node("LINE", 30, 0)
n2, n3, n4 = Node("N2", 30, 10), Node("N3", 15, 10), Node("N4", 0, 10)
loop = [store, n1, line, n2, n3, n4]
arcs = [Arc(a, b, bidirectional=False) for a, b in zip(loop, loop[1:] + loop[:1])]
layout = env.layout
layout.set_network(Explicit(LayoutGraph(loop, arcs)))

box = SKU("box", weight=20.0, volume=1.0)
storage = Buffer(env=env, name="Storage", node=layout.node("STORE"), capacity=10, initial={box: 6}, pick_time=6.0)
assembly = Buffer(env=env, name="Assembly", node=layout.node("LINE"), capacity=10, put_time=4.0)

# new: two vehicles of one type, a fleet, and a coordinator whose dispatch slot gives the requests to vehicles
cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5),
    battery_capacity=None,
    load_time=3.0,
    unload_time=3.0,
)
agvs = [AGV(env=env, agv_type=cart, initial_node=layout.node("N4")) for _ in range(2)]
fleet = Fleet(env=env, graph=layout.graph(), vehicles=agvs)
coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle()))

# new: four transport requests, each a pallet and a destination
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
print(f"Storage {len(storage.pallets())} pallets, Assembly {len(assembly.pallets())} pallets")
```

```text
t = 124.0 s
request-0: agv-0 confirmed   0.0, picked up  18.7, dropped off  48.7
request-1: agv-1 confirmed   0.0, picked up  18.7, dropped off  48.7
request-2: agv-0 confirmed  48.7, picked up  94.0, dropped off 124.0
request-3: agv-1 confirmed  48.7, picked up  94.0, dropped off 124.0
agv-0: IDLE at LINE
agv-1: IDLE at LINE
Storage 2 pallets, Assembly 4 pallets
```

## What was added

- **A vehicle type.** `AGVType` holds what the vehicles of a fleet share: a speed profile, a battery and the
  seconds they take to load and unload. `TrapezoidalProfile` accelerates, cruises at `max_speed` and brakes,
  in metres and seconds. `battery_capacity=None` switches the battery off until [step 5](charging.md).
- **The fleet.** An `AGV` starts at a node and carries one pallet at a time. A `Fleet` owns the vehicles of one
  type and moves them, but decides nothing.
- **The coordinator and its controller.** A `Coordinator` asks its `Controller` what to do whenever something
  happened: a request was opened, a vehicle became idle. The controller has three **slots**, one for each kind of
  decision: `dispatch`, `rest` and `charging`. `NearestIdle` is a stock dispatch slot: it gives the oldest
  request to the nearest idle vehicle.
- **The requests.** `coordinator.request(pallet, destination)` opens a **transport request**: a pallet and where
  it must go, waiting for a vehicle. `storage.available(box)` is a pallet of that SKU that no request has taken.

`env.run()` without `until` runs until nothing is left to do.

## Reading the output

When the dispatch slot gives a request to a vehicle, the request becomes a **mission**, `request.mission`. A
mission is confirmed, the vehicle travels to the pallet, picks it up, travels to the destination and drops it
off.

The first two missions are confirmed at 0, one for each vehicle. The next two wait until a vehicle is idle again,
at 48.7 s. A pick-up takes 9 s, the buffer's 6 and the vehicle's 3, and a drop-off 7 s.

Two things in the output are worth a second look:

- **The two vehicles have the same times.** They drive side by side and are served at the same instant. By
  default nothing keeps vehicles apart; [step 6](traffic-control.md) changes that.
- **Both vehicles end at `LINE`,** in front of Assembly, because nothing told them where to go once idle. The
  next step does.

[Pallets, holders and missions](../explanation/pallets-holders-missions.md) explains the lifecycle of a mission,
and [Fleet commands and mission states](../reference/fleet-and-missions.md) lists its states.

Next: [3. Parking and a rest slot](parking-and-rest.md).
