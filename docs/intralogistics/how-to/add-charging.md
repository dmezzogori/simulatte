# Add charging

This how-to gives the vehicles of a fleet a battery and keeps it charged. After it you can size a charging rule
so that no battery empties.

You should have a model with a fleet and a coordinator, as after
[step 4 of the tutorial](../tutorial/your-own-dispatch-slot.md).

## 1. Give the vehicle type a battery

```python
cart = AGVType(name="cart", speed_profile=profile, battery_capacity=300.0, idle_power=0.05)
```

- `battery_capacity` is the energy of a full battery. Vehicles start full. `None` switches the battery off.
- A vehicle uses one unit of energy for each metre it travels. For another rule give
  `depletion_fn=lambda length, load_weight, speed: ...`, which returns the energy of one arc.
- `idle_power` is the energy used per second whenever the vehicle is not charging. It is 0 by default.
- By default `TrapezoidalProfile` slows a vehicle in proportion to its battery level. Pass
  `battery_degradation_fn=lambda level: 1.0` for full speed at any level.

## 2. Add a station

```python
charger = ChargingStation(env=env, name="Charger", node=node("C"), n_slots=1, recharge_time=60.0)
fleet = Fleet(..., charging_stations=[charger])
```

`n_slots` is the number of vehicles that charge at once; a vehicle that finds them taken queues. `recharge_time`
is the duration of a charge: a number, a distribution, or a function `(level, target) -> seconds`. Without it a
charge takes one second for each unit of energy.

## 3. Add a charging slot and a rest slot

```python
controller = Controller(dispatch=NearestIdle(), charging=ThresholdThenFull(threshold=0.4), rest=NearestParking())
```

Vehicles plan no energy by themselves: they charge only when the charging slot says so. It is asked at two
moments, when a vehicle becomes idle and when it is about to start a mission. The two stock slots are:

| Slot | Charges a vehicle when |
|---|---|
| `ThresholdThenFull(threshold=0.2, until=1.0)` | its level is at or below `threshold` of the capacity |
| `EnergyAware(reserve=0.0, until=1.0)` | its level does not cover its next mission and the way from there to the nearest station, plus `reserve` of the capacity |

Both charge up to `until` of the capacity, at the nearest station the vehicle can reach.
[Charging](../reference/decisions-and-rules.md#charging) gives their rules in full.

Keep a rest slot in the controller. A charged vehicle holds its place at the station, and takes no mission, until
it leaves the station's node, and it is the rest slot that sends it away.

## 4. Size the rule

!!! warning "A battery that empties ends the run"
    A drain that would take a level below zero fails the run with `RunFailure` of kind `battery_depleted`. No
    vehicle is left stranded while the others go on.

Between two moments at which the slot is asked, a vehicle can do a whole mission and then drive to the station.
So for `ThresholdThenFull`, the threshold must cover the longest mission, from the farthest start, plus the way
from its destination to the station, plus the idle power meanwhile. In the program below that is 40 m unloaded,
40 m loaded and 21.5 m to the charger, about 102 of 300 units: the threshold is 0.4.

`EnergyAware` works that sum out for each mission, so it charges later and less often. Its `reserve` must cover
what it cannot see: the rest move that may follow a mission, and the idle power.

## The complete program

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    ChargingStation,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    NearestIdle,
    NearestParking,
    Node,
    ParkingArea,
    SKU,
    ThresholdThenFull,
    TrapezoidalProfile,
)
from simulatte.intralogistics.events import ChargingEnded, ChargingStarted
from simulatte.layout import Explicit

env = Environment(seed=7)
a, b, p, c = Node("A", 0, 0), Node("B", 40, 0), Node("P", 20, 8), Node("C", 20, -8)
env.layout.set_network(Explicit(LayoutGraph([a, b, p, c], [Arc(a, b), Arc(a, p), Arc(p, b), Arc(a, c), Arc(c, b)])))
node = env.layout.node

box = SKU("box", weight=10.0, volume=0.1)
store = Buffer(env=env, name="Store", node=node("A"), capacity=4, source=[box], pick_time=4.0)
line = Buffer(env=env, name="Line", node=node("B"), capacity=4, sink=True, put_time=3.0)

# 1. A battery: 300 units, one unit per metre (the default), and 0.05 units per second while not charging.
profile = TrapezoidalProfile(
    max_speed=2.0, acceleration=1.0, deceleration=1.0, battery_degradation_fn=lambda level: 1.0
)
cart = AGVType(name="cart", speed_profile=profile, battery_capacity=300.0, idle_power=0.05)
agvs = [AGV(env=env, agv_type=cart, initial_node=node("P")) for _ in range(2)]
park = ParkingArea(env=env, name="Park", node=node("P"), capacity=2)
for agv in agvs:
    park.arrive(agv)

# 2. A station with one place; a charge takes 0.2 s for each unit of energy.
charger = ChargingStation(
    env=env, name="Charger", node=node("C"), n_slots=1, recharge_time=lambda level, target: 0.2 * (target - level)
)
fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=agvs, parking_areas=[park], charging_stations=[charger])

# 3. A charging slot, and a rest slot that takes a charged vehicle off the station.
controller = Controller(dispatch=NearestIdle(), charging=ThresholdThenFull(threshold=0.4), rest=NearestParking())
coordinator = Coordinator(env=env, fleets=[fleet], controller=controller)


def orders():
    while True:
        coordinator.request(store.available(box), line)
        yield env.timeout(50.0)


def show(event):
    agv = next(agv for agv in agvs if agv.id == event.agv)
    what = "starts to charge" if isinstance(event, ChargingStarted) else "has charged"
    print(f"{event.t:6.1f} s  {agv.id} {what} at {agv.battery_level_now() / 300.0:.0%}")


env.process(orders())
env.bus.subscribe(show, (ChargingStarted, ChargingEnded))
env.run(until=700)
for agv in agvs:
    print(f"{agv.id}: {agv.state.name} at {agv.current_node.id}, battery {agv.battery_level_now() / 300.0:.0%}")
```

```text
 254.5 s  agv-0 starts to charge at 13%
 306.9 s  agv-0 has charged at 100%
 319.7 s  agv-1 starts to charge at 12%
 372.8 s  agv-1 has charged at 100%
 436.0 s  agv-0 starts to charge at 29%
 478.5 s  agv-0 has charged at 100%
 509.1 s  agv-1 starts to charge at 28%
 552.3 s  agv-1 has charged at 100%
 611.2 s  agv-0 starts to charge at 28%
 654.3 s  agv-0 has charged at 100%
agv-0: IDLE at P, battery 85%
agv-1: UNLOADED_TRAVEL at B, battery 35%
```

No vehicle starts to charge at 40 %. A vehicle just above the threshold after one mission does another before the
slot is asked again: `agv-0` is at 20 % when it is sent to charge, and at 13 % when it arrives. `agv-1` is sent at
19 %, queues for the one place while `agv-0` charges, and arrives at 12 %.

[FleetKPIs](../reference/kpis.md#fleetkpis) defines `energy_consumed`, `energy_charged` and `charges`, which
measure charging over a run, and [Diagnose a RunFailure](diagnose-a-run-failure.md#3-read-the-diagnosis) reads a `battery_depleted`
failure.
