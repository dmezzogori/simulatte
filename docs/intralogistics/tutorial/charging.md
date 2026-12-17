# 5. Charging

This step of the [tutorial](network-and-buffers.md) gives the vehicles a battery, a charging station and a rule
that sends them to charge. After it you know how a battery drains and what happens when one empties.

You need the `agv.py` of [step 4](your-own-dispatch-slot.md).

## The model

![The network of step 3 with a second two-way spur, from the node N4 up to a new node CHARGE, where the charging station is](../../assets/intralogistics/tutorial-network.svg)

A battery matters only in a long run, so this step also replaces the six requests by a stream of them over an
hour.

## The program

Change the marked lines and replace everything from `requests =` down:

```python { .run }
from simulatte import Environment, RunFailure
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
    LayoutGraph,
    NearestParking,
    Node,
    ParkingArea,
    SKU,
    ThresholdThenFull,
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

store, n1, line = Node("STORE", 0, 0), Node("N1", 15, 0), Node("LINE", 30, 0)
n2, n3, n4 = Node("N2", 30, 10), Node("N3", 15, 10), Node("N4", 0, 10)
park = Node("PARK", 15, 16)
charge = Node("CHARGE", 0, 16)  # new
loop = [store, n1, line, n2, n3, n4]
arcs = [Arc(a, b, bidirectional=False) for a, b in zip(loop, loop[1:] + loop[:1])]
arcs += [Arc(n3, park), Arc(n4, charge)]  # changed: a second spur, to the charger
layout = env.layout
layout.set_network(Explicit(LayoutGraph([*loop, park, charge], arcs)))

box = SKU("box", weight=20.0, volume=1.0)
rush = SKU("rush", weight=20.0, volume=1.0)
# changed: Storage never runs out and Assembly never fills
storage = Buffer(env=env, name="Storage", node=layout.node("STORE"), capacity=20, source=[box, rush], pick_time=6.0)
assembly = Buffer(env=env, name="Assembly", node=layout.node("LINE"), capacity=10, sink=True, put_time=4.0)

cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(
        max_speed=1.5,
        acceleration=0.5,
        deceleration=0.5,
        battery_degradation_fn=lambda level: 1.0,  # new: full speed at any battery level
    ),
    battery_capacity=600.0,  # changed: a battery, drained by one unit per metre
    load_time=3.0,
    unload_time=3.0,
)
agvs = [AGV(env=env, agv_type=cart, initial_node=layout.node("PARK")) for _ in range(2)]
parking = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=2)
for agv in agvs:
    parking.arrive(agv)
station = ChargingStation(env=env, name="Charger", node=layout.node("CHARGE"), n_slots=1, recharge_time=120.0)  # new
fleet = Fleet(
    env=env,
    graph=layout.graph(),
    vehicles=agvs,
    parking_areas=[parking],
    charging_stations=[station],  # new
)
controller = Controller(
    dispatch=RushFirst(),
    rest=NearestParking(),
    charging=ThresholdThenFull(threshold=0.3),  # new: charge to full at 30 % or less
)
coordinator = Coordinator(env=env, fleets=[fleet], controller=controller)

requests = []


def orders():  # new: a request at random intervals of 40 to 80 s, one in four for a rush pallet
    rng = env.rng("orders")
    while True:
        sku = rush if rng.random() < 0.25 else box
        requests.append(coordinator.request(storage.available(sku), assembly))
        yield env.timeout(rng.uniform(40.0, 80.0))


env.process(orders())

try:
    env.run(until=3600)
except RunFailure as failure:
    print(f"the run failed at t = {env.now:.1f} s: {failure.kind}")
    print(failure.message)

served = [request for request in requests if request.mission is not None]
print(f"t = {env.now:.1f} s: {len(requests)} requests opened, {len(served)} given to a vehicle")
for agv in agvs:
    print(f"{agv.id}: {agv.state.name} at {agv.current_node.id}, battery {agv.battery_level_now() / 600.0:.0%}")
```

```text
t = 3600.0 s: 60 requests opened, 59 given to a vehicle
agv-0: UNLOADED_TRAVEL at N3, battery 88%
agv-1: UNLOADED_TRAVEL at LINE, battery 37%
```

## What was added

- **The battery.** `battery_capacity=600.0` gives each vehicle 600 units of energy, full at the start. A vehicle
  uses one unit for each metre it travels unless you give the type a `depletion_fn`.
- **Full speed at any level.** By default a vehicle slows down in proportion to its battery level.
  `battery_degradation_fn=lambda level: 1.0` keeps its speed, so that the times of this model stay easy to read.
- **The station.** `ChargingStation` has a node and a number of places, here one. `recharge_time=120.0` makes
  every charge take two minutes. The fleet is told about it with `charging_stations=`.
- **The charging slot.** `ThresholdThenFull(threshold=0.3)` is asked when a vehicle becomes idle or is about to start a
  mission, and sends it to charge to full if its level is at 30 % or less. A vehicle that finds the place taken
  queues for it.
- **Endless buffers.** `source=[box, rush]` refills each position of Storage as its pallet is picked up, and
  `sink=True` removes each pallet dropped at Assembly.
- **The order stream.** `orders` is a process: a generator that opens a request, then waits for
  `env.timeout(...)`. `env.rng("orders")` is a random stream of the environment's seed, so the same seed gives
  the same orders.

`env.run(until=3600)` stops the run after an hour; with an endless stream it would not stop by itself.

## When a battery empties

Delete the line `charging=ThresholdThenFull(threshold=0.3),` and run the file again:

```text
the run failed at t = 849.6 s: battery_depleted
agv-0 needs 15.0 of energy on N1->LINE (arc) with a level of 2.0
t = 849.6 s: 13 requests opened, 13 given to a vehicle
agv-0: LOADED_TRAVEL at N1, battery 0%
agv-1: IDLE at PARK, battery 8%
```

A vehicle whose battery cannot cover its next arc ends the run with a `RunFailure` of kind `battery_depleted`.
No vehicle is left stranded while the others go on: the model stops at the instant of the failure, and the
message names the vehicle, the arc and the level. Put the line back before the next step.

The vehicles plan no energy by themselves. Keeping them charged is the charging slot's job, and a threshold
that is too low for the longest trip between two charges fails the run in the same way.

[Add charging](../how-to/add-charging.md#4-size-the-rule) shows how to choose the threshold and the other stock
slot, `EnergyAware`.

Next: [6. Traffic control](traffic-control.md).
