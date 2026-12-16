# 7. KPIs and a recording

This last step of the [tutorial](network-and-buffers.md) measures the model with KPI collectors and records the
run, then opens the recording in Studio. After it you can read the KPIs of a fleet and watch a run.

You need the `agv.py` of [step 6](traffic-control.md), and the `studio` extra to open the recording
([Installation](../../introduction/installation.md)).

## The program

Change `agv.py` in five places:

1. **The imports.** Add `TraceRecorder` to the first import and `FleetKPIs` and `TrafficKPIs` to the second.
   Remove the import of `TrafficWaitEnded` and `TrafficWaitStarted`.
2. **After the environment.** Add the two lines marked `new` under `env = Environment(seed=42)`.
3. **Before the run.** Remove the `waits` list, the function `show` and the line `env.bus.subscribe(...)` of
   step 6, and attach the two collectors in their place.
4. **After the run.** Add `env.close()` under the `try` block.
5. **The prints.** Replace the prints at the end of the file by the lines that read the KPIs.

The whole file is then:

```python
from simulatte import Environment, RunFailure, TraceRecorder  # changed
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Assign,
    Buffer,
    ChargingStation,
    Controller,
    Coordinator,
    Fleet,
    FleetKPIs,  # new
    LayoutGraph,
    NearestParking,
    Node,
    ParkingArea,
    ReservationController,
    SKU,
    ThresholdThenFull,
    TrafficKPIs,  # new
    TrapezoidalProfile,
    Trigger,
)
from simulatte.layout import Explicit


class RushFirst:
    """Dispatch slot: requests for a rush pallet first, then the oldest; the nearest idle vehicle carries it."""

    listens = frozenset({Trigger.REQUEST_OPENED, Trigger.VEHICLE_IDLE})

    def decide(self, view):
        vehicles = view.idle_vehicles()
        if not vehicles:
            return None
        for request in sorted(view.requests(), key=lambda request: request.pallet.sku.id != "rush"):
            position = view.first_free(request.destination)
            if position is None:
                continue  # the destination is full: try the next request
            origin = request.pallet.holder  # the position the pallet lies in
            agv = min(vehicles, key=lambda agv: (view.route_cost(agv, view.node(agv), origin), agv.id))
            return Assign(request.pallet, position, agv, request=request)
        return None


env = Environment(seed=42)
env.configure_kpis(warmup=600)  # new: the KPIs leave out the first ten minutes
TraceRecorder(env, "agv.simtrace")  # new: before the build, to record the whole run

store, n1, line = Node("STORE", 0, 0), Node("N1", 15, 0), Node("LINE", 30, 0)
n2, n3, n4 = Node("N2", 30, 10), Node("N3", 15, 10), Node("N4", 0, 10)
park = Node("PARK", 15, 16)
charge = Node("CHARGE", 0, 16)
loop = [store, n1, line, n2, n3, n4]
arcs = [Arc(a, b, bidirectional=False) for a, b in zip(loop, loop[1:] + loop[:1])]
arcs += [Arc(n3, park), Arc(n4, charge)]
layout = env.layout
layout.set_network(Explicit(LayoutGraph([*loop, park, charge], arcs)))

box = SKU("box", weight=20.0, volume=1.0)
rush = SKU("rush", weight=20.0, volume=1.0)
storage = Buffer(env=env, name="Storage", node=layout.node("STORE"), capacity=20, source=[box, rush], pick_time=6.0)
assembly = Buffer(env=env, name="Assembly", node=layout.node("LINE"), capacity=10, sink=True, put_time=4.0)

cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(
        max_speed=1.5,
        acceleration=0.5,
        deceleration=0.5,
        battery_degradation_fn=lambda level: 1.0,
    ),
    battery_capacity=600.0,
    load_time=3.0,
    unload_time=3.0,
    length=1.2,
)
agvs = [AGV(env=env, agv_type=cart, initial_node=layout.node("PARK")) for _ in range(2)]
parking = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=2)
for agv in agvs:
    parking.arrive(agv)
station = ChargingStation(env=env, name="Charger", node=layout.node("CHARGE"), n_slots=1, recharge_time=120.0)
fleet = Fleet(
    env=env,
    graph=layout.graph(),
    vehicles=agvs,
    parking_areas=[parking],
    charging_stations=[station],
    traffic_controller=ReservationController(env=env, graph=layout.graph()),
)
controller = Controller(
    dispatch=RushFirst(),
    rest=NearestParking(),
    charging=ThresholdThenFull(threshold=0.3),
)
coordinator = Coordinator(env=env, fleets=[fleet], controller=controller)

requests = []


def orders():
    rng = env.rng("orders")
    while True:
        sku = rush if rng.random() < 0.25 else box
        requests.append(coordinator.request(storage.available(sku), assembly))
        yield env.timeout(rng.uniform(40.0, 80.0))


env.process(orders())

fleet_kpis = FleetKPIs(fleet).attach(env)  # new: before the run
traffic_kpis = TrafficKPIs(fleet).attach(env)  # new

try:
    env.run(until=3600)
except RunFailure as failure:
    print(f"the run failed at t = {env.now:.1f} s: {failure.kind}")
    print(failure.message)

env.close()  # new: completes the recording

kpis = {**fleet_kpis.scalars(), **traffic_kpis.scalars()}  # new
for name in ("missions", "mission_time", "request_wait", "utilization", "time_charging", "charges"):
    print(f"{name}: {kpis[f'{fleet.id}/{name}']:.3f}")
for name in ("waits", "blocked_time", "deadlocks_unresolved"):
    print(f"{name}: {kpis[f'{fleet.id}/{name}']:.1f}")
```

```text
missions: 49.000
mission_time: 72.834
request_wait: 78.005
utilization: 0.787
time_charging: 0.204
charges: 11.000
waits: 16.0
blocked_time: 68.8
deadlocks_unresolved: 0.0
```

This block has no **Run** button, because Python in the browser cannot write a recording.

## What was added

- **The window.** `env.configure_kpis(warmup=600)` starts the observation window at 600 s, so the KPIs leave out
  the start of the run, when every vehicle is parked and full.
- **The collectors.** `FleetKPIs(fleet)` and `TrafficKPIs(fleet)` are attached before the run with
  `.attach(env)`. After it, `scalars()` returns their KPIs by name, `<fleet id>/<kpi>`.
- **The recorder.** `TraceRecorder(env, "agv.simtrace")` writes every event of the run to a file, and
  `env.close()` completes it.

Collectors and recorders only observe: the run is the same with or without them.

## Reading the KPIs

In the 3,000 s of the window the fleet concluded 49 missions. A mission took 72.8 s on average from its
confirmation, and a request waited 78.0 s for a vehicle. The vehicles were busy 78.7 % of the time and charging
20.4 % of it, in 11 charges.

Traffic cost little: 16 waits and 68.8 s of blocked time in all, and no deadlock.
[Fleet and traffic KPIs](../reference/kpis.md) defines every KPI, and
[Read fleet and traffic KPIs](../how-to/read-fleet-and-traffic-kpis.md) shows more ways to use them.

## Open the recording in Studio

```bash
simulatte view agv.simtrace      # with uv: uv run simulatte view agv.simtrace
```

The command serves the viewer on your own machine and opens your browser. Ctrl-C stops it.

![Studio showing the recorded model at t = 280 s: the loop drawn as strips of floor with chevrons, the two buffers, the parking area and the charging station, one vehicle amber in the parking area with a dashed line to the vehicle it waits for](../../assets/studio/tutorial-agv.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from the program of this page (seed 42), at t = 280 s. -->

*At 280 s `agv-0`, in amber, waits in the parking area for `agv-1`, which is on its way in: the second wait that
step 6 printed.*

Drag the timeline or press **Play** to move through the run. [The Studio quickstart](../../studio/index.md)
describes the window, and [Reading the map](../../studio/reading-the-map.md) every mark on the map.

## Where next

- **One task at a time.** The how-tos start with [Write a decision slot](../how-to/write-a-decision-slot.md).
- **Other holders.** [Use the holders](../how-to/use-the-holders.md) adds a stand, a rack, a staging area and a
  dock with a truck.
- **Whole models to read.** The [examples](../examples/index.md) run larger systems.
- **A whole warehouse.** The [plant warehouse](../../plant/index.md) is a complete plant built from one
  configuration.
