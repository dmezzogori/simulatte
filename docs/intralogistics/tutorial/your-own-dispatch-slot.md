# 4. Your own dispatch slot

This step of the [tutorial](network-and-buffers.md) replaces the stock dispatch slot by one you write: pallets of
a rush SKU are carried first. After it you can write a slot from scratch.

You need the `agv.py` of [step 3](parking-and-rest.md).

## The program

Add the class and change the marked lines:

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Assign,
    Buffer,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    NearestParking,
    Node,
    ParkingArea,
    SKU,
    TrapezoidalProfile,
    Trigger,
)
from simulatte.layout import Explicit


class RushFirst:  # new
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
loop = [store, n1, line, n2, n3, n4]
arcs = [Arc(a, b, bidirectional=False) for a, b in zip(loop, loop[1:] + loop[:1])]
arcs.append(Arc(n3, park))
layout = env.layout
layout.set_network(Explicit(LayoutGraph([*loop, park], arcs)))

box = SKU("box", weight=20.0, volume=1.0)
rush = SKU("rush", weight=20.0, volume=1.0)  # new: a second SKU
initial = {box: 4, rush: 2}  # changed
storage = Buffer(env=env, name="Storage", node=layout.node("STORE"), capacity=10, initial=initial, pick_time=6.0)
assembly = Buffer(env=env, name="Assembly", node=layout.node("LINE"), capacity=10, put_time=4.0)

cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5),
    battery_capacity=None,
    load_time=3.0,
    unload_time=3.0,
)
agvs = [AGV(env=env, agv_type=cart, initial_node=layout.node("PARK")) for _ in range(2)]
parking = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=2)
for agv in agvs:
    parking.arrive(agv)
fleet = Fleet(env=env, graph=layout.graph(), vehicles=agvs, parking_areas=[parking])
controller = Controller(dispatch=RushFirst(), rest=NearestParking())  # changed
coordinator = Coordinator(env=env, fleets=[fleet], controller=controller)

skus = (box, box, box, box, rush, rush)  # changed: the two rush pallets are requested last
requests = [coordinator.request(storage.available(sku), assembly) for sku in skus]

env.run()

print(f"t = {env.now:.1f} s")
for request in requests:
    mission = request.mission
    print(
        f"{request.id} ({request.pallet.sku.id}): {mission.agv.id} confirmed {mission.confirmed_at:5.1f}, "
        f"picked up {mission.picked_up_at:5.1f}, dropped off {mission.dropped_off_at:5.1f}"
    )
```

```text
t = 237.0 s
request-0 (box): agv-0 confirmed  62.7, picked up 108.0, dropped off 138.0
request-1 (box): agv-1 confirmed  62.7, picked up 108.0, dropped off 138.0
request-2 (box): agv-0 confirmed 138.0, picked up 183.3, dropped off 213.3
request-3 (box): agv-1 confirmed 138.0, picked up 183.3, dropped off 213.3
request-4 (rush): agv-0 confirmed   0.0, picked up  32.7, dropped off  62.7
request-5 (rush): agv-1 confirmed   0.0, picked up  32.7, dropped off  62.7
```

The two rush pallets were requested last and are carried first.

## How a slot works

A slot is any object with two members. It needs no base class.

- **`listens`** is the set of triggers the slot wants to be asked at. `RushFirst` is asked when a request is
  opened and when a vehicle becomes idle.
- **`decide(view)`** looks at the model through `view` and returns one decision, or `None` for "nothing now".

The coordinator applies the decision and asks the slot again, until it answers `None`. So `decide` returns one
`Assign` at a time and never a list: the second call sees the model as the first decision left it, with one
request and one idle vehicle fewer.

`RushFirst` uses four queries of the view:

| Query | Answers |
|---|---|
| `view.idle_vehicles()` | the vehicles with nothing to do |
| `view.requests()` | the open requests, oldest first |
| `view.first_free(holder)` | a free position of the destination, or `None` when it is full |
| `view.route_cost(agv, origin, destination)` | the cost of the vehicle's route, here its length |

`view.node(agv)` is where the vehicle's next travel starts, and `request.pallet.holder` the position the pallet
lies in. `sorted` keeps the opening order among requests of equal rank, so the oldest rush request comes first.

The decision is `Assign(pallet, position, agv, request=request)`. Name the request: an `Assign` for a pallet with
an open request that it does not name is refused.

!!! warning "A decision is checked before it is applied"
    A decision that breaks a rule, such as an `Assign` to a vehicle that is not free, ends the run with a
    `RunFailure` that names the slot, the decision and the rule.
    [Diagnose a RunFailure](../how-to/diagnose-a-run-failure.md) shows how to read it.

[Write a decision slot](../how-to/write-a-decision-slot.md) covers the rest and charging slots and `Wait`.
[The view's queries](../reference/view.md) lists every query, and the reference of the round every
[trigger](../reference/decisions-and-rules.md#triggers) and [decision](../reference/decisions-and-rules.md#decisions).

Next: [5. Charging](charging.md).
