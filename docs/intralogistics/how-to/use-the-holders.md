# Use the holders

This how-to adds the holders of a warehouse to a model: a stand, a rack, a staging area and a dock with its
truck. After it you can build each one, address its positions and send a pallet through all four.

You should know buffers and decision slots, as after
[step 4 of the tutorial](../tutorial/your-own-dispatch-slot.md).

A **holder** owns positions, each for one pallet, and says how a vehicle serves them. A `Buffer` is the plain
one. The four below add what a warehouse needs. Build a stand, a rack, a staging area and a dock before the run
starts; a truck may arrive during it.

## 1. A stand: one position

```python
stand = Stand(env=env, name="Line output", node=node("IN"))
create_pallet(stand.position, box)
```

A stand is one position at one node, the place where a pallet is handed over. It has no source: your model puts
a pallet on it with `create_pallet`, which raises while the position is taken.

## 2. A rack: slots along an aisle

```python
rack = Rack(
    env=env,
    name="Rack",
    aisle=[node("R0"), node("R1")],
    levels=(0.0, 2.0),
    sides=("left",),
)
# the upper slot of the second column
slot = rack.slot(span=1, place=0, side="left", level=1)
```

`aisle` is one node for each column of slots, in order along the aisle, `levels` the heights in metres from
the floor, and `sides` the sides of the aisle that have slots.

A slot has four coordinates. Columns are grouped in **spans** of `places_per_span` columns, one by default.
`span` counts the spans along the aisle from 0 and `place` the columns inside the span, so with the default
the column is `span` and `place` is 0. `side` is `"left"` or `"right"`, seen along the aisle from its first
node, and `level` is the index into `levels`. [Rack](../reference/holders.md#rack) has a drawing.

 A slot above the floor costs a lift before the pallet changes hands and a descent after it, at the
speeds of `AGVType(lift=LiftSpeeds(...))`. A vehicle type without `lift` serves the floor only. One vehicle at a
time serves a column; a second one waits.

## 3. A staging area: rows for one vehicle at a time

```python
staging = StagingArea(
    env=env,
    name="Staging",
    rows=[[node("P0"), node("P1")]],
    access=[(node("SA"), node("EA"))],
)
```

Each row is a chain of nodes, one for each position, between two access nodes. A vehicle enters a row from one
end, goes along it to its position and leaves by the end it entered. It drops off from the `drop_off` side,
`"start"` by default, and picks up from the `pick_up` side, `"end"`.

Two things follow:

- **A pallet can be in the way.** A position behind an occupied one cannot be reached from that side.
  `holder.check_reachable(position, agv, "drop_off")` returns the name of the rule that forbids the service, or
  `None`. `view.first_free(holder, agv)` returns the first free position the vehicle may drop off at.
- **The network must declare each row as a [zone](../reference/traffic.md#zones)** of capacity 1 with
  `hold_back`, over the row's nodes and the arcs between them, as the program does. The area refuses any other
  declaration when the run starts; [The network of a row](../reference/holders.md#the-network-of-a-row) lists
  what it checks.

## 4. A dock and its truck

```python
dock = Dock(env=env, name="Dock", node=node("D"), length=6.0, width=2.4)
truck = Truck(env=env, dock=dock, capacity=2, name="Truck")
```

A dock is the place of one truck, and `dock.truck` is the truck at it or `None`. A truck is a holder of
`capacity` positions, served from the dock's node: the vehicle drives into the bed, drops the pallet and drives
out. Nothing is picked up from a truck. `truck.depart()` takes it away with its pallets and returns them.

## The complete program

A line puts two pallets on a stand. A forklift stores them in the rack. When a truck arrives at 120 s, the
forklift brings them to the staging area and loads them.

![The network of the program: a line of ten nodes from IN, with the stand, past R0 and R1, with the rack, to the staging row SA, P0, P1, EA between the junctions J1 and J2, and on to D, with the dock; a second way joins J1 and J2 through BY, where the parking area is](../../assets/intralogistics/holders-network.svg)

*The row of the staging area, tinted, is entered at its start from `J1` to drop off and at its end from `J2` to
pick up. The way through `BY` joins the two.*

```python { .run }
import math

from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Assign,
    Controller,
    Coordinator,
    Dock,
    Fleet,
    LayoutGraph,
    LiftSpeeds,
    NearestParking,
    Node,
    ParkingArea,
    Rack,
    SKU,
    StagingArea,
    Stand,
    TrapezoidalProfile,
    Trigger,
    Truck,
    create_pallet,
)
from simulatte.intralogistics.events import PalletMoved
from simulatte.layout import Explicit


class Flow:
    """Dispatch slot: move each pallet one stage on, and choose a position its holder lets the vehicle serve."""

    listens = frozenset({Trigger.PALLET_CREATED, Trigger.POSITION_FILLED, Trigger.VEHICLE_IDLE, Trigger.TRUCK_ARRIVED})

    def __init__(self, stages):
        self.stages = stages  # a function that returns the (origin, destination) pairs to try, in order

    def decide(self, view):
        for agv in view.idle_vehicles():
            for origin, destination in self.stages():
                for pallet in view.pallets(holder=origin, available=True):
                    if origin.check_reachable(pallet.holder, agv, "pick_up") is not None:
                        continue  # for example a pallet behind another in a row
                    if view.route_cost(agv, view.node(agv), pallet.holder) == math.inf:
                        continue  # no way from where the vehicle stands
                    for position in reversed(view.free_positions(destination)):  # the farthest position first
                        if destination.check_reachable(position, agv, "drop_off") is None:
                            return Assign(pallet, position, agv)
        return None


env = Environment(seed=7)

# The network: a stand, a rack aisle of two nodes, a staging row between two junctions with a way round it, a dock.
names = {"IN": (0, 0), "R0": (8, 0), "R1": (10, 0), "J1": (18, 0), "SA": (20, 0), "P0": (22, 0), "P1": (24, 0)}
names |= {"EA": (26, 0), "J2": (28, 0), "D": (36, 0), "BY": (23, 5)}
nodes = {name: Node(name, x, y) for name, (x, y) in names.items()}
line = ["IN", "R0", "R1", "J1", "SA", "P0", "P1", "EA", "J2", "D"]
arcs = [Arc(nodes[a], nodes[b]) for a, b in zip(line, line[1:])]
arcs += [Arc(nodes["J1"], nodes["BY"]), Arc(nodes["BY"], nodes["J2"])]
row = ["SA", "P0", "P1", "EA"]  # one zone over the row's nodes and the segments between them
zones = {"row:0": {"members": [*row, *zip(row, row[1:])], "capacity": 1, "hold_back": True}}
env.layout.set_network(Explicit(LayoutGraph(list(nodes.values()), arcs), zones=zones))
node = env.layout.node

stand = Stand(env=env, name="Line output", node=node("IN"))
rack = Rack(env=env, name="Rack", aisle=[node("R0"), node("R1")], levels=(0.0, 2.0), sides=("left",))
staging = StagingArea(
    env=env,
    name="Staging",
    rows=[[node("P0"), node("P1")]],
    access=[(node("SA"), node("EA"))],
)
dock = Dock(env=env, name="Dock", node=node("D"), length=6.0, width=2.4)

forklift = AGVType(
    name="forklift",
    speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
    battery_capacity=None,
    load_time=2.0,
    unload_time=2.0,
    lift=LiftSpeeds(up_loaded=0.5, up_unloaded=1.0, down_loaded=0.5, down_unloaded=1.0),  # metres per second
)
agv = AGV(env=env, agv_type=forklift, initial_node=node("BY"))
park = ParkingArea(env=env, name="Park", node=node("BY"), capacity=1)
park.arrive(agv)
fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv], parking_areas=[park])


def stages():
    if dock.truck is None:
        return [(stand, rack)]  # no truck: store what the line makes
    return [(rack, staging), (staging, dock.truck), (stand, rack)]


coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=Flow(stages), rest=NearestParking()))


def day():
    box = SKU("box", weight=10.0, volume=0.1)
    for _ in range(2):
        create_pallet(stand.position, box)  # a pallet appears on the stand
        yield env.timeout(40.0)
    yield env.timeout(40.0)
    Truck(env=env, dock=dock, capacity=2, name="Truck")  # a truck arrives at the dock at 120 s


def show(event):
    if event.target != agv.id:  # the drop-offs only
        print(f"{event.t:6.1f} s  {event.pallet} dropped at {event.target}")


env.process(day())
env.bus.subscribe(show, (PalletMoved,))
env.run()
truck = dock.truck
print(f"t = {env.now:.1f} s: {truck.id} holds {len(truck.pallets())} pallets")
print(f"it leaves with {[pallet.id for pallet in truck.depart()]}; the dock is free: {dock.truck is None}")
```

```text
  29.5 s  pallet-0 dropped at Rack/3
  66.6 s  pallet-1 dropped at Rack/2
 142.5 s  pallet-1 dropped at Staging/1
 169.5 s  pallet-0 dropped at Staging/0
 198.1 s  pallet-1 dropped at Truck/1
 223.1 s  pallet-0 dropped at Truck/0
t = 234.1 s: Truck holds 2 pallets
it leaves with ['pallet-0', 'pallet-1']; the dock is free: True
```

`pallet-0` goes to `Rack/3`, the upper slot of the second column: its drop-off starts with a lift of 2 m at
0.5 m/s, 4 s that `pallet-1`, on the floor at `Rack/2`, does not need. In the staging area the first pallet goes to `Staging/1`,
the far position, so that the second can still reach `Staging/0`. Both are then picked up from the other end,
nearest first.

Three lines of the slot are there because of the holders:

- the pick-up check skips a pallet that is behind another in its row;
- the route check skips a pallet the vehicle cannot drive to. A vehicle that stands in a row has
  [no route to another position of the same row](../reference/traffic.md#rows-of-a-staging-area): it must leave
  the row first, and the rest slot takes it out;
- the drop-off check chooses a position the holder lets the vehicle reach.

[Holders](../reference/holders.md) gives every argument, field and rule name of the holders, and
[Pallets, holders and missions](../explanation/pallets-holders-missions.md) explains services and their phases.
The [components example](../examples/components.md) is a larger model with three fleets.
