# 1. A network and two buffers

This tutorial builds an intralogistics model from an empty file, in seven short steps: vehicles carry pallets from
a storage buffer to an assembly line, park, charge, and wait for one another. After it you can build a model of
your own, write the rule that dispatches its vehicles, read its KPIs and replay it in Studio.

You need Simulatte [installed](../../introduction/installation.md) and some Python. Each step shows the whole
file, with the lines that changed marked `# new` or `# changed`, and runs in your browser: press **Run** on a
block. To see what the finished parts look like first, read the [overview](../index.md).

This first step declares where vehicles can drive and puts two buffers of pallets on it.

## The model

![The network of this step: six nodes joined into a one-way rectangular loop of 30 m by 10 m, with the buffer Storage at the node STORE, bottom left, and the buffer Assembly at the node LINE, bottom right](../../assets/intralogistics/tutorial-loop.svg)

Pallets wait in **Storage** and are needed at **Assembly**. The two are joined by a one-way loop, so that vehicles
never meet head-on. That costs nothing now and matters in [step 6](traffic-control.md), when vehicles start to
wait for one another.

## The program

Make an empty file, `agv.py`, and write:

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import SKU, Arc, Buffer, LayoutGraph, Node
from simulatte.layout import Explicit

env = Environment(seed=42)

# The network: six nodes on a rectangle of 30 m by 10 m, joined into a one-way loop.
store, n1, line = Node("STORE", 0, 0), Node("N1", 15, 0), Node("LINE", 30, 0)
n2, n3, n4 = Node("N2", 30, 10), Node("N3", 15, 10), Node("N4", 0, 10)
loop = [store, n1, line, n2, n3, n4]
arcs = [Arc(a, b, bidirectional=False) for a, b in zip(loop, loop[1:] + loop[:1])]
layout = env.layout
layout.set_network(Explicit(LayoutGraph(loop, arcs)))

# Two buffers: six pallets wait in Storage, Assembly is empty.
box = SKU("box", weight=20.0, volume=1.0)
storage = Buffer(env=env, name="Storage", node=layout.node("STORE"), capacity=10, initial={box: 6}, pick_time=6.0)
assembly = Buffer(env=env, name="Assembly", node=layout.node("LINE"), capacity=10, put_time=4.0)

env.run(until=60)

print(f"t = {env.now:.0f} s")
for buffer in (storage, assembly):
    print(f"{buffer.id}: {len(buffer.pallets())} pallets, served from {buffer.node.id}")
```

Run it with `python agv.py` (with uv, `uv run python agv.py`):

```text
t = 60 s
Storage: 6 pallets, served from STORE
Assembly: 0 pallets, served from LINE
```

Nothing moves yet: there is no vehicle. The program has three parts.

- **The environment.** `Environment(seed=42)` is the simulation clock and the source of every random draw. The
  model draws nothing until [step 5](charging.md).
- **The network.** A `Node` has an id and coordinates in metres. An `Arc` joins two nodes and is two-way unless
  you pass `bidirectional=False`; its length is the distance between its nodes. `Explicit(graph)` declares the
  graph as the network of the environment's layout, `env.layout`.
- **The buffers.** A `Buffer` is a set of positions, each for one pallet, served from one node. `initial` puts
  pallets of an `SKU` in its first positions. `pick_time` and `put_time` are the seconds a pick-up and a drop-off
  take at the buffer, on top of the vehicle's own time.

Components never take a `Node` or the graph itself. They take a handle, `layout.node("STORE")` or
`layout.graph()`, which the layout resolves when the run starts. After that `storage.node` is the node itself.

A network can also be generated as a grid or from lanes, and loaded from a file:
[Declare a network and place facilities](../how-to/declare-a-network.md) shows how.

Next: [2. A fleet and dispatch](fleet-and-dispatch.md).
