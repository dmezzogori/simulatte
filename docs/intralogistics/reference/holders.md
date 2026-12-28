# Holders

This page is the reference of pallets, positions and the holders that keep them: `Buffer`, `Stand`, `Rack`,
`StagingArea` and `Truck`, with the `Dock` a truck stands at. For each holder it gives the constructor, how a service runs and which
services it refuses. Use it to build a holder or to find out why a mission to one was refused.

[Pallets, holders and missions](../explanation/pallets-holders-missions.md) explains the model. The fields
each holder records are in [Recorded state](recorded-state.md#holders).

## Pallets and SKUs

| Name | Meaning |
|---|---|
| `SKU(id, weight, volume, attributes=())` | a frozen record. The weight is the load the vehicle carries: it enters the energy of a travel and the speed profile. `attributes` is a tuple of `(key, value)` pairs of your own, read with `get_attribute(key, default=None)` |
| `Pallet` | `id` (`pallet-<n>`), `sku`, `created_at`, `tags`, and `holder`: its `Position`, the `AGV` that carries it, or `None` once removed |
| `create_pallet(position, sku, *, tags=None)` | puts a new pallet on a free position; emits `pallet.created` |
| `remove_pallet(pallet)` | takes a pallet at a position out of the model; emits `pallet.removed` |
| `live_pallets(env)` | the pallets created and not removed, in creation order |

`remove_pallet` raises `ValueError` for a pallet on a vehicle, one already removed, one that a mission is set
to take, and one with an open transport request.

A subscriber of the event bus [only observes](../../observe/events-and-kpis.md#listen-to-events), so it cannot create
or remove a pallet, nor make a `Truck` or let it depart: each of these calls raises `RuntimeError` from a subscriber,
with nothing changed. To act on an event, see
[Commands after an event](fleet-and-missions.md#commands-after-an-event).

A pallet is a plain object, not an entity: a run holds thousands of them. What happens to one is in the
events and in the state of its holder and its vehicle.

## Positions

A `Position` has an `id` (`"<holder id>/<index>"`), a `holder`, the `node` it is served from, and a `state`.

| `PositionState` | Meaning | Field |
|---|---|---|
| `free` | no pallet and no reservation | |
| `reserved` | a confirmed mission will bring a pallet | `reserved_by` is the mission |
| `occupied` | it holds a pallet | `exit_reserved_by` is the mission that will take it, if any |

A mission ends its own reservations: the destination's when the drop-off ends, the exit's when the pick-up
ends, and both when it is revoked. Replacing its pallet ends the exit's and keeps the destination's. The events are `position.reserved` and
`position.released`.

## The Holder interface

`Holder` is the base class of the five holders. A `Dock` is not one: it has no positions. Every holder
answers:

| Member | Answers |
|---|---|
| `positions` | its positions, in index order |
| `free_positions()`, `pallets(sku=None)` | the free positions and the pallets held, in index order |
| `service_nodes()` | the nodes its positions are served from; no vehicle may rest on one |
| `check_reachable(position, agv, operation)` | the name of the rule that forbids the service now, or `None` |
| `approach(position, operation)`, `lanes()` | the fixed path inside the holder to a position, and the holder's rows as `Lane` values; both empty unless the holder has rows |
| `service(position, pallet, agv, operation)` | a `Service`, drawn once when the service starts |
| `service_lock(position)` | a `simpy.Resource` of capacity 1 for an exclusive service, or `None` |
| `picked_up(position, pallet)`, `dropped_off(position, pallet)` | hooks called after the position changed |

`operation` is `"pick_up"` or `"drop_off"`.

A `Stand`, `Rack`, `StagingArea` or `Dock` is built before activation and raises `RuntimeError` after it. A
`Truck` is not, since trucks arrive during a run. A `StagingArea` built in an `env.on_activate` callback also raises
`RuntimeError` when the callback is registered after the traffic controller or a fleet was built, since they read the
rows once. No holder's id may have the form `<kind>-<n>`, which is
reserved for generated ids.

## How a service runs

`Holder.service` returns `Service(extra, before, after, leave)`: a time `extra` added to the vehicle's base
time, and three optional phases. A `Phase(name, duration, distance=0.0, loaded=False)` has a duration, a
distance that is drained from the battery at its end, and whether the pallet is on board during it.

The vehicle's base time is `AGVType.load_time` for a pick-up and `unload_time` for a drop-off. A service runs
in this order:

1. If the holder has a `service_lock`, the vehicle requests it and waits in `OPERATIONAL_WAIT` until granted.
2. The mission enters `picking_up` or `dropping_off`, and the vehicle `SERVICE`.
3. The `before` phase, then one timeout of `extra` plus the base time, reported as the phase `base`.
4. The pallet changes hands: `pallet.moved`, then the holder's `picked_up` or `dropped_off` hook.
5. The `after` phase.
6. For a drop-off, the `leave` phase, in the mission state `leaving`.
7. The lock is released.

`service.started`, `service.phase` and `service.ended` are emitted only for a service that has a phase or a
lock. A phase of duration 0 takes no time and is not reported.

## Buffer

Positions served from one node, with an optional endless source or sink.

```python
Buffer(
    *,
    env,
    name,
    node,
    capacity,
    source=(),
    sink=False,
    initial=None,
    pick_time=0.0,
    put_time=0.0,
    label=None,
)
```

| Argument | Default | Meaning |
|---|---|---|
| `name` | required | the buffer's id |
| `node` | required | a handle of the node it is served from |
| `capacity` | required | the number of positions, at least 1 |
| `source` | `()` | SKUs: every position holds a pallet, and a pick-up refills it with the same SKU |
| `sink` | `False` | true: every drop-off removes the pallet at once |
| `initial` | `None` | SKU to a number of pallets at the start, from position 0; not with a source |
| `pick_time`, `put_time` | `0.0` | the holder's time of a pick-up and of a drop-off: a number, a distribution or a callable `(pallet) -> time` |

Every holder, vehicle, fleet and facility also takes `label=None`, a display name that Studio shows in place
of the id.

- With a source, position `k` holds a pallet of `source[k % len(source)]`, refilled right after its pick-up.
- A sink removes the pallet right after its drop-off, so the position is free again at that instant.
- A source cannot also be a sink or have `initial` pallets. For both, put two buffers on one node.
- `pick_time` and `put_time` are the `extra` of a service. A callable makes the run manifest incomplete.
- `buffer.available(sku)` returns the first pallet of the SKU that no mission takes and that has no open
  transport request, or `None`.
- `check_reachable` always answers `None`.

## Stand

One position served from one node: the place where a pallet is handed over, such as the output of a line.

```python
Stand(*, env, name, node, label=None)
```

- `stand.position` and `stand.pallet` read the position and its pallet.
- Its owner creates a pallet with `create_pallet(stand.position, sku)`, which raises while the position is
  occupied or reserved.
- A service takes the vehicle's base time only, and every vehicle reaches it.

## Rack

Slots by span, place in the span, side of the aisle and level. The aisle is one node for each **vertical**,
the column of slots over one floor location; every slot of a vertical is served from its aisle node.

![A rack seen from above and from the side: four aisle nodes R0 to R3 in a line, a slot on the left and one on the right of each, the four verticals grouped in two spans of two places; beside it the three levels of one vertical, at 0, 1.5 and 3 metres; one slot is marked in amber](../../assets/intralogistics/rack-slots.svg)

*A rack of four verticals with `places_per_span=2`, two sides and the levels `(0.0, 1.5, 3.0)`. The slot in amber
is `rack.slot(span=1, place=0, side="right", level=2)`, served from `R2`; its index is 17.*

```python
Rack(
    *,
    env,
    name,
    aisle,
    levels,
    sides=("left", "right"),
    places_per_span=1,
    bay_width=1.0,
    depth=1.2,
    aisle_width=3.0,
    heading=None,
    label=None,
)
```

| Argument | Default | Meaning |
|---|---|---|
| `aisle` | required | the handles of the aisle nodes, one for each vertical, in order along the aisle |
| `levels` | required | the heights of the levels in metres, from 0 up, strictly increasing |
| `sides` | `("left", "right")` | `"left"`, `"right"` or both, seen along the aisle from its first node to its last |
| `places_per_span` | `1` | verticals in a span; the number of aisle nodes is a multiple of it |
| `bay_width`, `depth`, `aisle_width` | `1.0`, `1.2`, `3.0` | metres; these three only draw the outline |
| `heading` | `None` | the direction of the aisle in degrees; `None` takes it from the first aisle node to the last |

| Member | Returns |
|---|---|
| `slot(span, place, side, level)` | the position |
| `address(position)` | its `RackSlot`, the inverse |
| `vertical(position)`, `height(position)`, `aisle_node(vertical)` | where the slot is |

- The index of slot `(span, place, side, level)` is
  `((vertical * len(sides)) + sides.index(side)) * len(levels) + level`, with
  `vertical = span * places_per_span + place`.
- A rack of one vertical needs `heading`; otherwise the layout raises `LayoutError` naming the rack.
- The aisle nodes must be distinct. The same handle given twice raises `ValueError` in the constructor; two
  handles that resolve to one node raise `LayoutError` naming the rack.
- **One vehicle per vertical.** Each vertical has one lock, shared by both sides and every level. A second
  vehicle waits in `OPERATIONAL_WAIT`. `rack.serving` maps the id of the position being served to the id of its vehicle.

A service above the floor has a vertical motion before and after the base time, at the speeds of the vehicle
type's `lift`:

| Operation at height `h` | `before` phase | `after` phase |
|---|---|---|
| drop-off | `lift`, `h / up_loaded` | `descent`, `h / down_unloaded` |
| pick-up | `lift`, `h / up_unloaded` | `descent`, `h / down_loaded` |

At height 0 there is neither phase.

**Refuses:** `no_lift`, for a slot above the floor and a vehicle type without `lift`.

## StagingArea

A grid of positions, one node each. A row takes one vehicle at a time: the vehicle enters it from one end,
serves its position and leaves by the end it entered. The API calls a row a lane, as in `lane(r)` and
`lane_blocked`.

```python
StagingArea(
    *,
    env,
    name,
    rows,
    access,
    drop_off="start",
    pick_up="end",
    pitch=(1.2, 0.8),
    margin=(0.2, 0.0),
    heading=None,
    label=None,
)
```

| Argument | Default | Meaning |
|---|---|---|
| `rows` | required | `rows[r][c]` is the handle of the node of row `r`, column `c`; every row has the same length |
| `access` | required | `access[r]` is the pair `(start, end)` of the handles of the access nodes of row `r`; the start is at column 0 |
| `drop_off` | `"start"` | the side a drop-off enters from, `"start"` or `"end"` |
| `pick_up` | `"end"` | the side a pick-up enters from; it differs from `drop_off` |
| `pitch`, `margin` | `(1.2, 0.8)`, `(0.2, 0.0)` | metres, along the rows and across them; these two only draw the outline |
| `heading` | `None` | the direction of the rows in degrees; `None` takes it from the first position of row 0 to its last |

| Member | Returns |
|---|---|
| `position(r, c)`, `address(position)` | the position of a row and column, and the inverse; its index is `r * columns + c` |
| `side(operation)` | the side an operation enters from |
| `lane(r)` | the row's `Lane`: its `nodes`, its two `junctions`, its `zone`, `access(side)` and `path(node, side)` |
| `reachable(position, side)` | whether the way from `side` to the position is clear of pallets and reservations |

- A service takes the vehicle's base time only and has no lock: the row's zone keeps two vehicles out of one
  row.
- The positions, the access nodes and both junctions of every row are service nodes.
- An area of one column needs `heading`.

**Refuses:**

| Rule | When |
|---|---|
| `lane_blocked` | a position between the operation's side and the target is occupied or reserved |
| `lane_conflict` | for a drop-off: the target is on the way of a mission that holds a reservation on another position of the same row |

!!! warning "Do not create pallets on a staging area during a run"
    The area checks the way into a row when a mission is confirmed. A pallet created later on the way of a
    confirmed mission is not checked against it.

### The network of a row

A row's chain is its start access node, the nodes of its positions and its end access node. Each access node
joins an aisle at a **junction**, a node outside the area. The network declares one zone per row:

![A staging area of two rows of three positions between two one-way aisles: each row runs from a junction on the left aisle through a start access node, three positions and an end access node to a junction on the right aisle, and is tinted from one access node to the other as one zone](../../assets/intralogistics/staging-rows.svg)

*Two rows of three positions between two one-way aisles. The tint is each row's zone: its positions and both
access nodes. An aisle node separates the junctions of the two rows.*

```python
chain = ["SA0", "P00", "P01", "P02", "P03", "EA0"]
zones = {"row:0": {"members": [*chain, *zip(chain, chain[1:])], "capacity": 1, "hold_back": True}}
env.layout.set_network(Explicit(graph, zones=zones))
```

This is an excerpt. `StagingArea` checks the declaration at activation, or in its constructor when
the layout is already prepared, and raises `LayoutError`
naming the area, the row and the fault unless all of these hold:

- no node of a row is a node of another staging area's row;
- consecutive nodes of a row are joined by arcs in both directions;
- each access node has exactly two neighbours: the end of its row, and a junction that is not a node of the
  area;
- exactly one zone touches the row. It has capacity 1 and `hold_back`, its node members are exactly the row's
  nodes, and its segment members, if any, join consecutive nodes of the row;
- no position is joined to a node of another row, and no junction is a node of another area's row.

Rows are fixed at activation. A vehicle placed on
a node of a row at activation raises `ValueError`.

[The traffic model](../explanation/traffic.md#the-rows-of-a-staging-area) explains why the zone covers the
access nodes, and [Traffic control](traffic.md#rows-of-a-staging-area) how routes and waits treat a row.

## Dock and Truck

A `Dock` is the place of one truck, with the node at which a vehicle enters it. A `Truck` holds `capacity`
positions, all served from the dock's node.

```python
Dock(*, env, name, node, length=13.6, width=2.4, label=None)
Truck(*, env, dock, capacity, name=None, label=None)
```

`length` and `width` are the bed's, in metres. A truck without a `name` has the id `truck-<n>`.

- A dock holds one truck: a second raises `ValueError`. The dock's node is a service node.
- Making a truck emits `truck.arrived` and raises the trigger `TRUCK_ARRIVED`.
- **One vehicle inside at a time**: `truck.inside` is the vehicle, from the start of a service to its end.

A drop-off into a truck has three parts:

| Phase | The vehicle | Mission state |
|---|---|---|
| `travel_in` | carries the pallet along half the bed | `dropping_off` |
| `base` | drops it | `dropping_off` |
| `travel_out` | drives out, unloaded | `leaving` |

Each travel takes the time to cover half the bed's `length` with that load, at the vehicle's battery level
when the service starts: at its maximum speed for a speed profile with `limits`, else the profile's
`travel_time` of that distance. The distance is drained from the battery.

`truck.depart()` takes the truck away with its pallets and returns them in position order. It raises
`ValueError`, with nothing changed, for a truck that already left, a position with a reservation, a vehicle
inside, and a pallet with an open transport request. Afterwards the fleet refuses the truck's positions with
`holder_retired`.

!!! warning "Close the requests to a truck before it departs"
    A transport request whose destination is a truck that departs stays open, and a round that applies it
    fails the run with `invalid_decision`.

**Refuses:** `no_pick_up`, for every pick-up.

## Writing a holder

Subclass `Holder`, or `Buffer` for positions on one node, and override `service`, `service_lock` and
`check_reachable`. A rule name that `check_reachable` returns must be registered with `register_rules`. The
program below gives a buffer an exclusive drop-off that drives in for 3, takes 2 and drives out for 5:

```python { .run }
import simpy

from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Coordinator,
    Fleet,
    LayoutGraph,
    Node,
    Phase,
    SKU,
    Service,
    TrapezoidalProfile,
)
from simulatte.intralogistics.events import MissionStateChanged, PalletMoved, ServiceEnded, ServicePhase, ServiceStarted
from simulatte.layout import Explicit


class LoadingBay(Buffer):
    """One vehicle at a time; a drop-off drives in for 3, takes 2 and drives out for 5."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._lock = simpy.Resource(self.env, capacity=1)

    def service(self, position, pallet, agv, operation):
        if operation == "drop_off":
            return Service(
                extra=2.0,
                before=Phase("travel_in", 3.0, distance=3.0, loaded=True),
                leave=Phase("travel_out", 5.0, distance=3.0),
            )
        return Service()

    def service_lock(self, position):
        return self._lock


with Environment(seed=7) as env:
    a, b = Node("A", 0, 0), Node("B", 20, 0)
    env.layout.set_network(Explicit(LayoutGraph([a, b], [Arc(a, b)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=2, initial={box: 1}, pick_time=4.0)
    bay = LoadingBay(env=env, name="Bay", node=env.layout.node("B"), capacity=2)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=100.0,
    )
    agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("A"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
    Coordinator(env=env, fleets=[fleet])

    def show(event):
        detail = getattr(event, "phase", None) or getattr(event, "state", None) or ""
        print(f"{event.t:6.1f}  {event.type_name:<22}{detail}".rstrip())

    env.bus.subscribe(show, (MissionStateChanged, PalletMoved, ServiceStarted, ServicePhase, ServiceEnded))
    env.activate()
    mission = fleet.assign(store.pallets()[0], bay.positions[0], agv)
    env.run()
    print(mission.state.value, f"battery {agv.battery.level:.1f}")
```

```text
   0.0  mission.state_changed unloaded_travel
   0.0  mission.state_changed picking_up
   4.0  pallet.moved
   4.0  mission.state_changed loaded_travel
  16.0  mission.state_changed dropping_off
  16.0  service.started
  16.0  service.phase         travel_in
  19.0  service.phase         base
  21.0  pallet.moved
  21.0  mission.state_changed leaving
  21.0  service.phase         travel_out
  26.0  service.ended
  26.0  mission.state_changed concluded
concluded battery 74.0
```
