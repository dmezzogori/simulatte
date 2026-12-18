# Giving the map sizes and positions

The map draws each vehicle and facility with a size and at a place. When you declare neither, it uses defaults:
a vehicle of 1 m by 1 m, and a facility beside or on the node it serves. This page shows how to declare the
real ones in Python, so that the map looks like your floor.

You need a model with vehicles on a network, such as the one of the [quickstart](index.md). To move things by
hand instead, without changing the code, use the Layout section of
[Studio with a model](running-a-model.md#edit-the-layout).

## Give a vehicle its size

Set `length` and, if you want, `width` on the vehicle type, in metres:

```python
cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5),
    battery_capacity=1000.0,
    length=1.2,  # along the heading
    width=0.6,  # across it; keyword-only
)
```

*An excerpt: the type of a fleet's vehicles, with the two arguments that give its size.*

- The map draws the vehicle at this size when you zoom in, and draws lanes a little wider than the widest
  vehicle, twice as wide where vehicles can pass, with each vehicle in the right-hand lane:
  [Two-lane arcs](reading-the-map.md#two-lane-arcs). The longer the vehicle, the sooner the map switches to real
  sizes as you zoom in.
- Without a `length` the vehicle is drawn 1 m by 1 m. With a `length` and no `width`, the width is half the
  length.
- `width` only describes the vehicle. `length` is also read by the simulation when traffic is controlled by
  `ReservationController`, which keeps vehicles apart by their length; see
  [Enable traffic control](../intralogistics/how-to/enable-traffic-control.md).

With `build_simple_system`, pass `agv_length` and `agv_width`.

## Give a facility its place and size

A buffer, a parking area or a charging station that you do not place is placed by the layout at the node it
serves:

- a buffer **beside** its node, away from the network, 1 m by 1 m;
- a parking area or a charging station **centred** on its node, 3 m by 3 m.

To choose, call `layout.place` before the run starts. What you give is kept; what you leave out still follows
the rule.

```python
from simulatte.layout import Footprint, Point

env.layout.place(store, position=Point(-4, 3), footprint=Footprint(4, 2))  # a place and a size
env.layout.place(parking, footprint=Footprint(4, 3))  # a size; the place still follows the node
```

`Point(x, y)` is the centre, in metres, in the coordinates of the network's nodes. `Footprint(width, depth)` is
the size along x and y.

!!! warning "Place the buffers of a lattice yourself"
    Inside a grid of lanes a node has neighbours on every side, so the automatic rule puts a buffer above its
    node, where it can cover part of the next lane. Give such a buffer a position.

A rack, a staging area and a dock take their place and size from their own nodes and dimensions and need
nothing here. The full rule is in
[Placement of facilities](../intralogistics/reference/placement.md).

## A complete program

This program is the quickstart's model with a sized vehicle, a source buffer moved away from the line and a
larger parking area. It records the run and prints the size and place of each facility.

```python
from simulatte import Environment, TraceRecorder
from simulatte.intralogistics.builders import build_simple_system
from simulatte.layout import Footprint, Point

with Environment(seed=17) as env:
    TraceRecorder(env, "sized.simtrace")
    system = build_simple_system(env, n_agvs=1, agv_length=1.2, agv_width=0.6)
    # The source buffer: 4 m by 2 m, away from the line. The parking area: larger, still on its node.
    env.layout.place(system.source, position=Point(-4, 3), footprint=Footprint(4, 2))
    env.layout.place(system.parking_area, footprint=Footprint(4, 3))
    for _ in range(4):
        system.transfer()
    env.run(until=120)
    placements = env.layout.prepare().values.data["placements"]

print("vehicle size:", system.agvs[0].agv_type.size)
for name in ("WH-A", "WH-B", "PA-N1", "CS-CENTER"):
    x, y, _ = placements[name]["position"]
    footprint = placements[name]["footprint"]
    print(f"{name}: at ({x:g}, {y:g}), {footprint['width']:g} m by {footprint['depth']:g} m")
```

```text
vehicle size: (1.2, 0.6)
WH-A: at (-4, 3), 4 m by 2 m
WH-B: at (21.5, 0), 1 m by 1 m
PA-N1: at (5, 0), 4 m by 3 m
CS-CENTER: at (10, 0), 3 m by 3 m
```

`WH-A` and `PA-N1` have what the program gave them. `WH-B`, which it did not place, stands beside the last
node of the line, at x = 20, and the charging station is centred on its node with the default size.

Open the recording to see the result:

```bash
simulatte view sized.simtrace
```

![The map of the program: the source buffer stands above and left of the line, joined to its node by a line, and the parking area is wider than the charging station](../assets/studio/map-sized.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from the complete program of this page (seed 17), at t = 15 s. -->
