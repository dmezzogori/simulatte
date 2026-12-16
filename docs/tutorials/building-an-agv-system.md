# Building an AGV System

This tutorial assembles a complete intralogistics simulation from scratch — layout, buffers, fleet, coordinator, and metrics — step by step. By the end you will have a running script that opens five transport requests for two AGVs and reports per-mission timings and fleet utilisation.

> Prefer to run it live? The [intralogistics examples](../examples/intralogistics.md) gallery runs end-to-end systems in your browser with inline plots.

For quick setups consider `build_simple_system()` from the [Intralogistics examples](../examples/intralogistics.md); this tutorial builds everything manually so you can see how the pieces fit together.

See also: [Intralogistics guide](../intralogistics/index.md) · [Pallets, positions and missions](../intralogistics/explanation/pallets-holders-missions.md) · [Decision slots](../intralogistics/explanation/decision-round.md) · [Intralogistics API](../api/intralogistics.md) · [Examples gallery](../examples/index.md)

---

## 1. Define the layout graph

The layout is a T-shaped corridor with a parking spur:

```
STORE_OUT(0,0) -- C1(10,0) -- C2(20,0) -- LINE_IN(30,0)
                      |
                   PARK(10,10)
```

```python
from simulatte.environment import Environment
from simulatte.intralogistics import Arc, LayoutGraph, Node
from simulatte.layout import Explicit

env = Environment()

store_out = Node(id="STORE_OUT", x=0.0, y=0.0)
c1 = Node(id="C1", x=10.0, y=0.0)
c2 = Node(id="C2", x=20.0, y=0.0)
line_in = Node(id="LINE_IN", x=30.0, y=0.0)
park_node = Node(id="PARK", x=10.0, y=10.0)

arcs = [
    Arc(source=store_out, target=c1, bidirectional=True),
    Arc(source=c1, target=c2, bidirectional=True),
    Arc(source=c2, target=line_in, bidirectional=True),
    Arc(source=c1, target=park_node, bidirectional=True),
]
graph = LayoutGraph([store_out, c1, c2, line_in, park_node], arcs)

# The graph is the network of the environment's layout. Every component below refers to its nodes and to the
# graph through handles; the layout resolves them when the run starts.
layout = env.layout
layout.set_network(Explicit(graph))
```

`LayoutGraph` builds an adjacency structure that the fleet's router uses to route AGVs. An arc's travelled length is the distance between its nodes unless you pass `length=`. `Explicit(graph)` declares it as the network of the environment's layout (`env.layout`); the components that follow take `layout.node(id)` and `layout.graph()` handles, never the `Node` and `LayoutGraph` objects themselves.

---

## 2. SKUs and buffers

Stock is made of pallets, each in a position of a holder. The plain holder is a `Buffer`: a set of positions served from one node. Define your SKUs first, then create the buffers. `initial` puts pallets in the first positions; `pick_time` and `put_time` are the holder's own time added to the vehicle's load and unload time. Each accepts a number, a distribution description such as `Uniform(4.0, 6.0)` (both managed: they draw from the environment's seeded RNG streams `<buffer>/pick` and `<buffer>/put`) or a callable `(pallet) -> float` (opaque: it is used as is and makes the run manifest incomplete).

```python
from simulatte.intralogistics import SKU, Buffer

sku_a = SKU(id="ComponentA", weight=5.0, volume=0.2)
sku_b = SKU(id="ComponentB", weight=10.0, volume=0.4)

storage = Buffer(
    env=env,
    name="Storage",
    node=layout.node("STORE_OUT"),
    capacity=80,
    initial={sku_a: 50, sku_b: 30},
    pick_time=7.0,
    put_time=4.0,
)

production_line = Buffer(
    env=env,
    name="ProductionLine",
    node=layout.node("LINE_IN"),
    capacity=20,
    pick_time=2.0,
    put_time=2.0,
)
```

A vehicle carries one pallet, so a mission moves one pallet. `Buffer(source=[sku_a])` makes an endless source that refills each position it loses, and `Buffer(sink=True)` an endless sink that removes each pallet it receives.

---

## 3. AGV fleet

An `AGVType` bundles the speed profile, battery, and load/unload times (`load_time` and `unload_time`, each a number, a distribution description or a zero-argument callable). All AGVs of the same type share these settings.

```python
from simulatte.intralogistics import AGV, AGVType, TrapezoidalProfile

speed_profile = TrapezoidalProfile(
    max_speed=1.5,
    acceleration=0.8,
    deceleration=0.8,
)
agv_type = AGVType(
    name="standard",
    speed_profile=speed_profile,
    battery_capacity=1000.0,
    load_time=5.0,
    unload_time=5.0,
)
# Two AGVs starting at the corridor junction C1 (ids are generated: agv-0, agv-1)
agvs = [AGV(env=env, agv_type=agv_type, initial_node=layout.node("C1")) for _ in range(2)]
```

Ids such as `agv-0` are reserved for generated ids; pass `agv_id=` only for a custom name like `"forklift-A"`.

`TrapezoidalProfile` models acceleration and deceleration. It reports its kinematic limits, so an AGV accelerates from rest, passes intermediate nodes at speed and brakes only where it stops; travel times follow from the arc lengths and the profile.

---

## 4. Wire the fleet and the coordinator

A `Fleet` owns the vehicles, their missions and the commands that change them. A `Coordinator` asks a `Controller` for decisions at the end of every instant at which something happened. The controller's slots decide: dispatch says which vehicle takes which transport request, rest says what an idle vehicle does.

```python
from simulatte.intralogistics import (
    Controller,
    Coordinator,
    Fleet,
    FreeFlowController,
    NearestIdle,
    NearestParking,
    ParkingArea,
    ShortestDistanceRouter,
)

parking = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=2)

fleet = Fleet(
    env=env,
    graph=layout.graph(),
    vehicles=agvs,
    parking_areas=[parking],
    traffic_controller=FreeFlowController(),
    router=ShortestDistanceRouter(),
)
coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking()))
```

- `NearestIdle` gives each open request to the idle AGV with the least route cost to the pallet's position.
- `NearestParking` sends idle AGVs to the parking area with the least route cost, to keep the main corridor clear.
- `FreeFlowController` (the default) lets AGVs share nodes and lanes without waiting for one another. Swap in a `ReservationController` to model congestion: it requires a `length` on the AGV type (see [traffic control](../intralogistics/explanation/traffic.md)).
- `ShortestDistanceRouter` (the default) routes by distance, with `algorithm="astar"` for A*; `FastestRouter` routes by travel time (see [routing](../intralogistics/reference/routing.md)).

The slots are the library's only decision makers: the fleet never chooses a vehicle or a moment. To write your own, see [Decision slots](../intralogistics/explanation/decision-round.md).

---

## 5. Open transport requests

A transport request is a pallet and a destination waiting for a vehicle. Open one per pallet with `coordinator.request()`; `Buffer.available(sku)` returns a pallet of the SKU that no mission or request has taken. The dispatch slot assigns the requests to AGVs as vehicles become idle.

```python
requests = []
for sku in [sku_a, sku_b, sku_a, sku_b, sku_a]:
    pallet = storage.available(sku)
    assert pallet is not None
    requests.append(coordinator.request(pallet, production_line))

env.run(until=300.0)
```

---

## 6. Read metrics

After the simulation, inspect the missions the requests were closed with, and the vehicles.

```python
from simulatte.intralogistics import MissionState

missions = [request.mission for request in requests]
completed = [m for m in missions if m is not None and m.state is MissionState.CONCLUDED]
avg_mission_time = sum(m.concluded_at - m.confirmed_at for m in completed) / len(completed)

print(f"Completed missions: {len(completed)}/{len(requests)}")
print(f"Avg mission time: {avg_mission_time:.1f}s")
for agv in agvs:
    level = agv.battery_level_now()
    print(f"  {agv.id}: state={agv.state.name}, utilization={agv.utilization():.1%}, battery={level / 1000.0:.0%}")
```

For window-aware KPIs, attach `FleetKPIs(fleet).attach(env)` before the run (see [Fleet KPIs](../intralogistics/reference/kpis.md#fleetkpis)).

---

## Full script

The complete runnable script is at [`examples/building_an_agv_system.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/building_an_agv_system.py).

**Run it:**

```bash
uv run python examples/building_an_agv_system.py
```

## Output

```text
Building an AGV System — step-by-step example
Layout: 5 nodes, 4 arcs
Fleet: 2 AGVs
Requests: 5 opened
Simulation time: 300.0s

Completed missions: 5/5
Avg mission time: 59.4s

request sku            state      confirm   pick   drop agv
      1 ComponentA     concluded      0.0    20.5    49.6 agv-0
      2 ComponentB     concluded      0.0    20.5    49.6 agv-1
      3 ComponentA     concluded     49.6    84.3   114.6 agv-0
      4 ComponentB     concluded     49.6    84.3   114.6 agv-1
      5 ComponentA     concluded    114.6   150.6   182.3 agv-0

Inventory (start -> end):
  Storage:
    ComponentA      50 ->  47
    ComponentB      30 ->  28
  ProductionLine:
    ComponentA       0 ->   3
    ComponentB       0 ->   2

Fleet report:
  Overall utilization: 57.7%
  agv-0: state=IDLE, battery=81%, node=PARK
  agv-1: state=IDLE, battery=87%, node=PARK
```

## What the output shows

All five requests are served within the 300-second window. The two AGVs take the first two requests in parallel (both confirmed at t=0), and the next pair at t=49.6, when they are free again; agv-0 takes the fifth alone. A mission takes 49.6 s for a vehicle that starts at C1: the unloaded travel to the storage node, the pick-up (7 s of the buffer's time and 5 s of the vehicle's load time), 30 m of corridor and the drop-off (2 s and 5 s). One that starts from the production line takes 65 to 67.7 s, since the vehicle first drives the 30 m back. A request is confirmed only when a vehicle is idle, so its confirmation time is also the time its vehicle became free. Both AGVs park at the PARK node when idle, keeping the main corridor free. Under the default `FreeFlowController` they share the corridor and the PARK node without waiting for each other.

---

## Next steps

This example deliberately uses a generous `battery_capacity` (1000.0) and omits a charging station so the fleet never needs to recharge — keeping the focus on the core wiring. To model a realistic battery lifecycle:

- Add a `ChargingStation` to the fleet's `charging_stations` and a `ThresholdThenFull` charging slot to the controller, and lower `battery_capacity`, to see automatic recharging in action (see the [advanced intralogistics example](../examples/intralogistics.md#advanced)); an undersized battery fails the run with `RunFailure(battery_depleted)`
- Call `FleetTimeSeries(fleet).attach(env)` before the run to record time series, then `plot_fleet_utilization()` after it for a visual breakdown
- Swap `NearestIdle` for `RoundRobin` to compare fleet balance
- Write your own dispatch slot (see [Decision slots](../intralogistics/reference/decisions-and-rules.md#the-controller-and-its-slots))
