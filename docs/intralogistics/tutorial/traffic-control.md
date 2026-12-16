# 6. Traffic control

This step of the [tutorial](network-and-buffers.md) makes the vehicles take up room: a node holds one vehicle, and
a vehicle that finds its way taken waits. After it you know how to switch traffic control on and what a wait is.

You need the `agv.py` of [step 5](charging.md).

## The program

Until now the two vehicles drove through each other. `ReservationController` ends that. Change the marked lines:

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
    ReservationController,
    SKU,
    ThresholdThenFull,
    TrapezoidalProfile,
    Trigger,
)
from simulatte.intralogistics.events import TrafficWaitEnded, TrafficWaitStarted  # new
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
    length=1.2,  # new: traffic control needs the length of a vehicle, in metres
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
    traffic_controller=ReservationController(env=env, graph=layout.graph()),  # new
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

waits = []


def show(event):  # new: print the first three waits as they start and end
    if isinstance(event, TrafficWaitStarted):
        waits.append(event)
    if len(waits) <= 3:
        what = f"waits for {', '.join(event.blockers)}" if isinstance(event, TrafficWaitStarted) else event.reason
        print(f"{event.t:7.1f} s  {event.agv} before {event.node}: {what}")


env.bus.subscribe(show, (TrafficWaitStarted, TrafficWaitEnded))

try:
    env.run(until=3600)
except RunFailure as failure:
    print(f"the run failed at t = {env.now:.1f} s: {failure.kind}")
    print(failure.message)

served = [request for request in requests if request.mission is not None]
print(f"t = {env.now:.1f} s: {len(requests)} requests opened, {len(served)} given to a vehicle, {len(waits)} waits")
for agv in agvs:
    print(f"{agv.id}: {agv.state.name} at {agv.current_node.id}, battery {agv.battery_level_now() / 600.0:.0%}")
```

```text
  130.6 s  agv-0 before N3: waits for agv-1
  142.0 s  agv-0 before N3: granted
  269.7 s  agv-0 before N3: waits for agv-1
  288.9 s  agv-0 before N3: granted
  400.6 s  agv-0 before N3: waits for agv-1
  417.5 s  agv-0 before N3: granted
t = 3600.0 s: 60 requests opened, 59 given to a vehicle, 20 waits
agv-0: CHARGING at CHARGE, battery 16%
agv-1: UNLOADED_TRAVEL at N3, battery 46%
```

## What was added

- **The length.** `length=1.2` is the length of a vehicle in metres. Traffic control needs it to know how long a
  vehicle covers a node behind it.
- **The traffic controller.** `ReservationController` is given to the fleet with `traffic_controller=`. A vehicle
  now moves only over nodes and arcs it has reserved, and a node holds one vehicle. The node of a parking area or
  a charging station holds as many as it has places.
- **The subscription.** Every state change in a run is an event. `env.bus.subscribe(show, (types,))` calls `show`
  for each event of those types; here it prints the first three waits.

Without `traffic_controller=` a fleet runs under free flow, as in steps 2 to 5: nothing is reserved and nobody
waits. Use it when congestion is not what you study.

## Reading the output

At 130.6 s `agv-0` is parked and has a new mission. Its way out is the spur to `N3`, but `agv-1` is on its way in
to park and has reserved the spur and `N3`. `agv-0` waits in the parking area, in the state `TRAFFIC_WAIT`, and
leaves at 142.0 s, when `agv-1` has arrived and its own reservation is `granted`.

The spur is a single two-way arc, so one vehicle uses it at a time. The parking area, with its two places, is
where the two vehicles pass.

The hour has 20 waits and the same 59 requests served. The waits are short because every vehicle that blocks
another has somewhere to go. On a two-way arc with no place to pass, two vehicles can meet head-on and neither
can go on: that is a deadlock, and it ends the run.
[Design the layout](../how-to/enable-traffic-control.md#5-design-the-layout) shows how to lay out a network that
avoids them, and [The traffic model](../explanation/traffic.md) explains reservations, waits and deadlocks.

Under traffic control an idle vehicle may not rest on a node where others are served, such as `STORE` or `LINE`:
that is [the service-node rule](../reference/decisions-and-rules.md#the-service-node-rule). The rest slot of
step 3 already sends idle vehicles to the parking area.

Next: [7. KPIs and a recording](kpis-and-recording.md).
