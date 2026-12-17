# Layouts and networks

This page explains the layout: the object that places every entity on the floor and holds the transport
network. After it you know why components take handles and not nodes, what happens when a layout is prepared,
and what you can no longer change afterwards.

You need the [intralogistics overview](../index.md). To write a network, follow
[Declare a network and place facilities](../how-to/declare-a-network.md); the arguments are in
[Network declarations](../reference/network-declarations.md).

## Every model has a layout

`env.layout` is the environment's layout. It is created the first time you read it, and a model that never
reads it gets one when the run starts. The layout does three things:

- it gives every entity a position, automatically unless you give one;
- it holds the transport network, when the model has one;
- it is written, in its resolved form, to every recorded trace and to the run manifest, so that Studio can
  draw the run and a reader can tell which floor a result came from.

A production model needs no layout code at all:

```python { .run }
from simulatte import Environment
from simulatte.server import Server

with Environment(seed=7) as env:
    Server(env=env, capacity=1, name="cutting")
    Server(env=env, capacity=1, name="packing")
    env.run(until=1)
    result = env.layout.prepare()
    print(sorted(result.bundle["resolved"]["placements"]))
    print("network:", result.bundle["network"])
```

```text
['cutting', 'packing']
network: None
```

## One network, declared once

A transport network is declared on the layout with `env.layout.set_network(...)`, in one of three ways:

| Declaration | The network is |
|---|---|
| `Explicit(graph)` | a `LayoutGraph` of `Node` and `Arc` objects that you write by hand |
| `Lattice(bounds, neighbors=4)` | generated on a grid, around the obstacles you place on it |
| `Lanes({...})` | built from named lanes of vertices; where lanes cross, a node is made |

An environment has one layout and so one network. Several fleets share it, with one traffic controller, since
vehicles of different fleets meet on the same floor. Node capacities and zones are properties of the floor,
so they are declared with the network and not on the traffic controller.

## Components take handles

A generated network does not exist while you build the model: the lattice is laid out, and the lanes are cut
at their crossings, when the layout is prepared. So a component that needs a node or the graph takes a
**handle**, a reference that the layout resolves later.

| Handle | Stands for |
|---|---|
| `layout.graph()` | the network's graph |
| `layout.node(id)` | the node of an explicit graph with that id |
| `layout.node_at(address)` | a node of a generated network: a lattice cell or a lane vertex |
| `layout.port(entity, name)` | a named port of a placed entity, joined to the network by a connector |

The rule is the same for a network you write by hand. `Fleet(graph=...)` takes `layout.graph()` and
`Buffer(node=...)` takes `layout.node("A")`; giving the `LayoutGraph` or a `Node` itself raises `LayoutError`.
One rule for all three declarations means that a model can change the way its network is made without
changing its components.

## Preparation and activation

```mermaid
flowchart LR
    D["declare: network, components, placements"] --> P["prepare: generate the network, resolve handles, place entities"]
    P --> A["activate: vehicles take their nodes, traffic control takes the network"]
    A --> R["run"]
```

**Preparation** turns the declarations into a resolved layout. `layout.prepare()` does it, and returns the
result for you to inspect; otherwise `env.activate()` or the first `env.run()` does. It never advances
simulated time. A failed preparation is final for that environment: correct the model and build a new one.

**Activation** starts the model on the prepared layout: vehicles stand on their nodes, the traffic controller
derives its resources, and the holders check the network they are bound to. `env.run()` activates on first
use; stepping the environment by hand with `env.step()` needs `env.activate()` first.

Before preparation, the physical fields of a component, such as `agv.current_node`, `fleet.graph` and
`buffer.node`, have no value yet, and reading one raises `LayoutNotReady`. A script that wants to inspect them
before the run calls `env.layout.prepare()`.

## What the resolved network is

After preparation the physical fields hold the nodes and the graph of the resolved network.

- **A resolved node is equal to the node you declared and is a different object.** Compare nodes with `==`,
  never with `is`.
- **The resolved graph's arcs are one-way.** An arc declared in both directions, the default, becomes two
  arcs. Test for the way back with `graph.arc_between(v, u) is not None`.
- **The network is frozen.** You cannot declare it again, and the node of a buffer, a station or a parking
  area cannot be assigned. A vehicle moves among the network's nodes.

A component built after preparation, with handles, resolves at once and attaches to the frozen network. A
`ReservationController` and its fleets are the exception: they must exist before activation, because the
controller derives its resources from the whole network at that point.

## Positions are presentation, the network is physical

The layout keeps two kinds of data apart.

**Physical** data changes what the simulation does: the network, node capacities, zones, and any value that
your model reads to build itself. **Presentation** data changes only what a reader sees: where a buffer is
drawn, a colour, a label. Automatic positions are presentation, and a model cannot read them as inputs.

The separation is what allows a recorded run to be given better positions afterwards without running it
again, and it is why the layout has two hashes: one of the physical inputs, and one of everything. Two runs
with the same physical hash were simulated on the same floor.

Values come from three layers, and the later wins, leaf by leaf: automatic, then your code
(`layout.place(...)`), then a layout file. [Layout files, stages and diagnostics](../reference/layout-files.md)
describes the file and the hashes, and [Placement rules](../reference/placement.md) where each kind of
facility is put when you give no position.
