# Read fleet and traffic KPIs

This how-to measures a fleet: how busy its vehicles are, how long a mission and a request take, how much time is
lost in traffic. After it you can attach the two KPI collectors, read their results and know why a KPI is
missing.

You should have a model with a fleet, as after [step 3 of the tutorial](../tutorial/parking-and-rest.md).

## 1. Set the warm-up

```python
env.configure_kpis(warmup=300)
```

KPIs are measured over an observation window that starts at `warmup` and ends when the run ends. Set it before
the run, so that the empty start of the model does not count. Without it the window is the whole run.

## 2. Attach the collectors before the run

```python
fleet_kpis = FleetKPIs(fleet).attach(env)
traffic_kpis = TrafficKPIs(fleet).attach(env)
```

A collector measures one fleet: make one of each for every fleet you want to measure. Collectors only observe,
so the run is the same with or without them.

- `FleetKPIs` gives the share of time in each vehicle state, the utilization, the missions and their times, the
  wait of requests, and the energy.
- `TrafficKPIs` gives the waits and the time lost in them, the stuck waits, the deadlocks and how they were
  resolved. Under free flow every one is 0.

## 3. Read the scalars after the run

`collector.scalars()` returns a dict of numbers by name. A name is `<fleet id>/<kpi>`, so give the fleet a
`name=` to get names you choose.

```python
utilization = fleet_kpis.scalars()["carts/utilization"]
```

A mean with nothing to average is left out of the dict: `mission_time` when no mission was concluded in the
window, `request_wait` when no request was given to a vehicle. Read those with `.get(name)`. The counts,
`missions`, `charges` and every traffic KPI, are 0 and never missing.

## 4. Other ways to read them

- **From a recording.** A recorded run keeps its KPIs: `Trace.open("run.simtrace").kpis()` returns the same
  dict, and Studio shows it under **Recorded KPIs**.
- **Over time.** `FleetTimeSeries(fleet).attach(env)` records the utilization, the open requests, the missions
  concluded and the fill of each buffer as lists of `(time, value)`. Its `plot_fleet_utilization()`,
  `plot_open_requests()`, `plot_throughput()` and `plot_buffer_fill()` draw them, with the `plot` extra installed.
- **Over replications.** One run is one sample. [Experiments and comparisons](../../observe/experiments.md) repeats
  a model over seeds and reports each KPI with a confidence interval.

## The complete program

Two vehicles carry pallets along a corridor with a siding, under traffic control, for an hour after a warm-up of
five minutes.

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
    FleetKPIs,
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
env.configure_kpis(warmup=300)  # 1. the observation window starts at 300 s

w, c, d, e, s = Node("W", 0, 0), Node("C", 15, 0), Node("D", 30, 0), Node("E", 45, 0), Node("S", 22.5, 6)
arcs = [Arc(w, c), Arc(c, d), Arc(d, e), Arc(c, s), Arc(s, d)]
env.layout.set_network(Explicit(LayoutGraph([w, c, d, e, s], arcs), capacities={"W": 2, "E": 2}))
node = env.layout.node

box = SKU("box", weight=10.0, volume=0.1)
west = Buffer(env=env, name="West", node=node("W"), capacity=4, source=[box], pick_time=5.0)
east_in = Buffer(env=env, name="East-In", node=node("E"), capacity=4, sink=True, put_time=5.0)

profile = TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5)
cart = AGVType(name="cart", speed_profile=profile, battery_capacity=None, length=1.2, min_gap=0.3)
agvs = [AGV(env=env, agv_type=cart, initial_node=node("S")) for _ in range(2)]
park = ParkingArea(env=env, name="Siding", node=node("S"), capacity=2)
for agv in agvs:
    park.arrive(agv)
traffic = ReservationController(env=env, graph=env.layout.graph())
fleet = Fleet(
    env=env, graph=env.layout.graph(), vehicles=agvs, parking_areas=[park], traffic_controller=traffic, name="carts"
)
coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking()))

fleet_kpis = FleetKPIs(fleet).attach(env)  # 2. attach the collectors before the run
traffic_kpis = TrafficKPIs(fleet).attach(env)


def orders():
    rng = env.rng("orders")
    while True:
        coordinator.request(west.available(box), east_in)
        yield env.timeout(rng.uniform(30.0, 90.0))


env.process(orders())
env.run(until=3900)

for collector in (fleet_kpis, traffic_kpis):  # 3. read them after it
    print(type(collector).__name__)
    for name, value in collector.scalars().items():
        print(f"  {name}: {value:.3f}")
```

```text
FleetKPIs
  carts/time_idle: 0.232
  carts/time_unloaded_travel: 0.318
  carts/time_loaded_travel: 0.284
  carts/time_service: 0.083
  carts/time_traffic_wait: 0.083
  carts/time_operational_wait: 0.000
  carts/time_charging_wait: 0.000
  carts/time_charging: 0.000
  carts/utilization: 0.768
  carts/missions: 60.000
  carts/throughput: 0.017
  carts/mission_time: 67.872
  carts/empty_leg_time: 28.320
  carts/loaded_leg_time: 39.552
  carts/mission_distance: 72.324
  carts/request_wait: 2.247
  carts/charges: 0.000
TrafficKPIs
  carts/blocked_time: 596.622
  carts/waits: 44.000
  carts/stuck_waits: 0.000
  carts/deadlocks_resolved: 0.000
  carts/deadlocks_unresolved: 0.000
  carts/reroutes: 0.000
  carts/make_way_moves: 0.000
  carts/give_ups: 0.000
```

Reading it:

- **The eight time shares sum to 1.** The vehicles were idle 23.2 % of the time and lost 8.3 % of it waiting in
  traffic. `utilization` is the share in the utilised states: the two travels, the service and the two waits of a
  mission.
- **A mission took 67.9 s** from its confirmation: 28.3 s to reach the pallet and pick it up, and 39.6 s to carry it
  and drop it off.
- **A request waited 2.2 s** for a vehicle, so the fleet keeps up with the demand.
- **The energy KPIs are missing** because these vehicles have no battery. `charges` is a count, so it is 0.
- **Traffic cost 596.6 s** in 44 waits, with no stuck wait and no deadlock.

[Fleet and traffic KPIs](../reference/kpis.md) defines every KPI, and
[When a KPI is absent](../reference/kpis.md#when-a-kpi-is-absent) says when each is reported.
