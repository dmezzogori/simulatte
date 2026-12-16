# Declare a network and place facilities

This page shows how to give a transport model its network and put its facilities on the floor. After it you
can declare a network by hand, generate one from a grid or from lanes, bind buffers and vehicles to its nodes
and choose where each facility is drawn.

You need Simulatte installed and the [intralogistics overview](../index.md).
[Layouts and networks](../explanation/layouts.md) explains why the steps are what they are.

## 1. Write the graph and declare it

Write the nodes with their coordinates in metres and the arcs between them, then declare the graph on the
environment's layout. An arc is two-way unless you pass `bidirectional=False`.

```python
a, j, b, p = Node("A", 0, 0), Node("J", 10, 0), Node("B", 20, 0), Node("P", 10, 6)
layout = env.layout
layout.set_network(Explicit(LayoutGraph([a, j, b, p], [Arc(a, j), Arc(j, b), Arc(j, p)])))
```

This and the next three blocks are excerpts of the program at the end of the page.

## 2. Give components handles

A component takes a handle of the layout, never a `Node` or the graph itself: `layout.node(id)` for a node
and `layout.graph()` for the graph.

```python
store = Buffer(env=env, name="Store", node=layout.node("A"), capacity=5, initial={box: 5}, pick_time=2.0)
agv = AGV(env=env, agv_type=cart, initial_node=layout.node("P"))
fleet = Fleet(env=env, graph=layout.graph(), vehicles=[agv], parking_areas=[park])
```

## 3. Place what you want to place

Every facility gets a position by itself: a buffer beside its node, a parking area on its node. Give a
position, and a footprint if you like, only where the automatic one does not suit you.

```python
layout.place(store, position=Point(-3, 0), footprint=Footprint(4, 2))
```

A position changes what Studio draws and no result of the run. The rules of the automatic placement are in
[Placement rules](../reference/placement.md).

## 4. Prepare and check

`layout.prepare()` resolves the layout without running the model, so you can check it first. After it, the
components' nodes can be read.

```python
result = layout.prepare()
print(agv.current_node.id, result.values.data["placements"]["Store"]["position"])
```

Preparing is optional: `env.run()` does it. A mistake in the declaration raises `LayoutError`, whose
diagnostics name what is wrong; see [Diagnostics](../reference/layout-files.md#diagnostics).

## Generate the network from a grid

For a floor of regular aisles, declare a `Lattice` and the layout generates the nodes. Address a node by its
cell, with `layout.node_at`. A facility placed as an obstacle is joined to the lattice by a **port**.

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import SKU, build_simple_system
from simulatte.layout import Address, Connector, Footprint, Grid, Lattice, Point, Port

with Environment(seed=7) as env:
    layout = env.layout
    layout.set_grid(Grid(5, 5))
    layout.set_network(Lattice((0, 0, 20, 0), neighbors=4))  # x from 0 to 20, y = 0: five nodes in a line

    def node(i):
        return layout.node_at(Address({"kind": "lattice", "i": i, "j": 0}))

    roles = {"WH_A_OUT": layout.port("WH-A", "out"), "N1": node(1), "N2": node(2), "N3": node(3), "WH_B_IN": node(4)}
    system = build_simple_system(env, layout=layout, nodes=roles, products=[SKU("part", 1, 1)], source_capacity=10)
    layout.place(
        system.source,
        position=Point(-2, 0),
        rotation=0,
        footprint=Footprint(2, 2),
        obstacle=True,
        ports={"out": Port(Point(1, 0), Point(1, 0), Connector())},
    )
    layout.require_path(layout.port(system.source, "out"), node(4))
    result = layout.prepare()
    request = system.transfer()
    env.run()
    print(len(result.network.graph.nodes), "nodes;", f"mission concluded at {request.mission.concluded_at:.1f}")
```

```text
7 nodes; mission concluded at 22.1
```

`build_simple_system` builds a source, a sink, a fleet and a coordinator on the five nodes you name: `nodes`
maps each of the builder's five roles to a handle, as its
[API reference](../../api/intralogistics/coordinator-and-decisions.md#simulatte.intralogistics.build_simple_system)
says. The port
`out` is on the edge of the source, and its connector joins it to the nearest node of the lattice: the network
has the five nodes of the lattice and two of the connector. `require_path` makes preparation fail if no route
leads from the port to the last node.

## Build the network from lanes

When you think of the floor as aisles, declare `Lanes`: each lane is a line of named vertices, and where two
lanes cross the layout makes a node and joins them.

```python { .run }
from simulatte import Environment
from simulatte.layout import Address, Lanes

with Environment(seed=7) as env:
    layout = env.layout
    layout.set_network(
        Lanes(
            {
                "horizontal": {
                    "vertices": [{"id": "west", "position": [-2, 0, 0]}, {"id": "east", "position": [2, 0, 0]}]
                },
                "vertical": {
                    "vertices": [{"id": "south", "position": [0, -2, 0]}, {"id": "north", "position": [0, 2, 0]}]
                },
            }
        )
    )
    west = layout.node_at(Address({"kind": "lane_vertex", "lane": "horizontal", "vertex": "west"}))
    north = layout.node_at(Address({"kind": "lane_vertex", "lane": "vertical", "vertex": "north"}))
    layout.require_path(west, north)
    result = layout.prepare()
    print(len(result.network.graph.nodes), "nodes")
```

```text
5 nodes
```

Four vertices and the crossing make five nodes.

## The complete program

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
    LayoutGraph,
    NearestIdle,
    NearestParking,
    Node,
    ParkingArea,
    SKU,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit, Footprint, Point

with Environment(seed=7) as env:
    # 1. the graph, declared on the layout
    a, j, b, p = Node("A", 0, 0), Node("J", 10, 0), Node("B", 20, 0), Node("P", 10, 6)
    layout = env.layout
    layout.set_network(Explicit(LayoutGraph([a, j, b, p], [Arc(a, j), Arc(j, b), Arc(j, p)])))

    # 2. components take handles
    box = SKU("box", weight=1.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=layout.node("A"), capacity=5, initial={box: 5}, pick_time=2.0)
    line = Buffer(env=env, name="Line", node=layout.node("B"), capacity=5, put_time=2.0)
    park = ParkingArea(env=env, name="Park", node=layout.node("P"), capacity=1)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=None,
    )
    agv = AGV(env=env, agv_type=cart, initial_node=layout.node("P"))
    park.arrive(agv)  # the vehicle starts parked
    fleet = Fleet(env=env, graph=layout.graph(), vehicles=[agv], parking_areas=[park])
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
    )

    # 3. one explicit placement; the others are automatic
    layout.place(store, position=Point(-3, 0), footprint=Footprint(4, 2))

    # 4. prepare and check
    result = layout.prepare()
    placements = result.values.data["placements"]
    print("vehicle on", agv.current_node.id)
    for name in ("Store", "Line", "Park"):
        print(name, "at", tuple(placements[name]["position"][:2]))

    request = coordinator.request(store.available(box), line)
    env.run()
    print(f"{request.mission.state.value} at {request.mission.concluded_at:.1f}; vehicle back on {agv.current_node.id}")
```

```text
vehicle on P
Store at (-3.0, 0.0)
Line at (21.5, 0.0)
Park at (10.0, 6.0)
concluded at 26.0; vehicle back on P
```

The store is where the program put it. The line was placed beside node `B`, away from the network, and the
parking area on node `P`.

## Where next

- [Network declarations](../reference/network-declarations.md) has every argument, the node capacities and
  the zones that traffic control reads.
- [Layout files, stages and diagnostics](../reference/layout-files.md) covers a layout file that overrides
  the code.
- [Map sizes and positions](../../studio/map-sizes-and-positions.md) shows the result in Studio.
