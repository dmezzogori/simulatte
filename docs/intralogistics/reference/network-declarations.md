# Network declarations

This page is the reference of the transport network: the three declarations `Explicit`, `Lattice` and
`Lanes`, the handles that components take, the traffic fields, network overrides and the limits. Use it to
look up an argument or the id of a generated node.

[Layouts and networks](../explanation/layouts.md) explains the model, and
[Declare a network and place facilities](../how-to/declare-a-network.md) shows each declaration in a program.

## Declaring

`env.layout.set_network(declaration)` declares the network.

- An environment has one network. Disconnected regions are declared together, in one call; preparation then
  gives the warning `disconnected-network`.
- Call `set_network` once. A second call before preparation does not start afresh: a field it leaves out
  keeps the value of the first. After preparation it raises `LayoutError`.
- A declared network is generated even when no component uses it.

## The graph you write: Node, Arc, LayoutGraph

| Name | Arguments |
|---|---|
| `Node(id, x, y)` | an id and coordinates in metres |
| `Arc(source, target, bidirectional=True, speed_limit=None, length=None, passing=False)` | see below |
| `LayoutGraph(nodes, arcs)` | the graph |

- `length` is the travelled length. Without it an arc is as long as the straight line between its nodes; it
  is never shorter.
- `passing=True` lets opposite traffic pass on the arc, under traffic control at the cost of a
  [passing speed](traffic.md#passing-speed) when the controller has one.
- `speed_limit` is positive and finite, and caps the speed on the arc.
- `graph.length(u, v)` and `graph.path_length(path)` use the travelled length; `distance` and
  `path_distance` the straight line.
- `graph.subdivide(max_length)` returns a graph whose longer arcs are cut into equal pieces. It refuses a
  graph that a layout built.
- Two nodes at the same position cannot be joined. Model a lift or a transfer point as a small offset between
  the nodes and an explicit `length` on the arc.

## Explicit

```python
Explicit(graph, *, clearance=0, blocked=None, capacity=None, capacities=None, block_length=None, zones=None)
```

| Argument | Meaning |
|---|---|
| `graph` | the `LayoutGraph` |
| `capacity` | the capacity of every node that declares none |
| `capacities` | node id to capacity. An unknown id, or a capacity below 1, raises `LayoutError` |
| `block_length` | cuts every longer arc into pieces; see [Traffic fields](#traffic-fields) |
| `zones` | zone id to `{capacity, hold_back, members}`. A member is a node id, a pair of node ids for the segment between them, or an address |

## Lattice

```python
Lattice(
    bounds,
    neighbors=4,
    clearance=0,
    blocked=...,
    capacity=None,
    enabled=True,
    direction="both",
    speed_limit=None,
    passing=None,
    block_length=None,
    zones=None,
)
```

A lattice is generated on the layout's grid, which you set first with `layout.set_grid(Grid(dx, dy))`.

| Argument | Meaning |
|---|---|
| `bounds` | `(x_min, y_min, x_max, y_max)`, in metres |
| `neighbors` | `4`, or `8` to add diagonals. A diagonal never cuts the corner of an obstacle |
| `clearance` | widens the exclusion around obstacles |
| `direction` | `both`, `forward` or `backward`, for every edge |
| `speed_limit`, `passing`, `capacity` | the defaults of every edge and node |

- A placement declared with `obstacle=True` removes the cells it covers. Touching an obstacle's boundary
  counts as contact.
- A lattice node has the address `Address({"kind": "lattice", "i": i, "j": j})`.
- Nothing is snapped to the grid for you: call `Grid.snap(Point(...))`.

## Lanes

```python
Lanes(lanes, clearance=0, blocked=..., capacity=None, block_length=None, zones=None)
```

`lanes` maps a lane id to `{"vertices": [{"id": ..., "position": [x, y, z]}, ...]}` and, optionally, the
edge fields `enabled`, `passing`, `direction` and `speed_limit`.

- Where two lanes cross or meet in a T, a node is made and the lanes are joined.
- Two lanes that overlap along a stretch raise an error.
- A vertex has the address `Address({"kind": "lane_vertex", "lane": lane_id, "vertex": vertex_id})`.

## Handles

| Handle | Type | Resolves to | Accepted by |
|---|---|---|---|
| `layout.graph()` | `GraphRef` | the network's graph | `Fleet(graph=)`, `ReservationController(graph=)` |
| `layout.node(id)` | `NodeRef` | the node of an explicit graph | every node argument |
| `layout.node_at(address)` | `NodeRef` | a lattice cell or a lane vertex | every node argument |
| `layout.port(entity, name)` | `PortRef` | a named port of a placed entity | every node argument |

The node arguments are `AGV(initial_node=)`, the `node=` of a buffer, a stand, a dock, a parking area and a
charging station, `Rack(aisle=)`, `StagingArea(rows=, access=)` and the `nodes=` of `build_simple_system`.

- A `LayoutGraph` or a `Node` given where a handle is expected raises `LayoutError` with the code
  `foreign-handle`, and so does a handle of another environment's layout.
- `layout.require_path(a, b)` makes preparation fail unless a directed route exists from `a` to `b`.

### Ports and connectors

A port joins a placed entity to the network. `Port(position, approach, connector)` has a position and an
approach direction in the entity's own coordinates. Its `Connector` travels from the port through an approach
point to its target, or to the nearest visible node of the network.

```python
Connector(target=None, *, max_distance=None, approach_margin=0.01, enabled=True, direction="both",
          speed_limit=None, passing=None)
```

The owner of a port needs an explicit position, rotation and footprint: the network cannot be generated from
automatic positions.

## After preparation

| Field | Holds |
|---|---|
| `agv.current_node` | the vehicle's node |
| `fleet.graph`, `controller.graph` | the resolved graph |
| `buffer.node`, `station.node`, `area.node` | the facility's node |

- Reading one before preparation raises `LayoutNotReady`. `repr()` of a component never raises.
- A resolved node equals the declared node and is another object: compare with `==`.
- The resolved graph's arcs are one-way. A two-way arc is two arcs, `arc_between(u, v)` and
  `arc_between(v, u)`.
- The fields of facilities and the graph cannot be assigned. `agv.current_node` takes a node of the resolved
  network only.
- `layout.prepare()` returns the result: `result.network.graph`, `result.network.nodes`,
  `result.network.zones`, `result.bundle` and `result.diagnostics`.

## Traffic fields

Four fields of a declaration exist for traffic control. `ReservationController` reads them; under free flow
they change nothing but the arcs.

| Field | On | Meaning |
|---|---|---|
| `passing` | lanes, explicit arcs, connectors, a lattice, edge overrides | opposite traffic may pass on the edge. Default false |
| `length` | explicit arcs | the travelled length, when it is not the straight line |
| `block_length` | the network | every enabled edge longer than it is cut into `ceil(length / block_length)` equal pieces |
| `zones` | the network | zone id to `{capacity, hold_back, members}` |

**Blocks.** A node generated by `block_length` has the id `"<a>~<b>#<k>"`, where `a` and `b` are the ids of
the edge's ends in sorted order and `k` counts from `a`. It has the network's default capacity. Pieces inherit
the properties of their edge.

The address of a generated node is `{"kind": "block_node", "edge": <the edge's address>, "index": k}`, and that
of a piece the same with the kind `block_edge` and the piece's index from 1. An override cannot target either.

**Zones.** Members are matched before the edges are cut, and a matched edge stands for all its pieces and the
nodes between them. So a zone covers the same stretch with and without `block_length`. A member that matches
nothing gives a `stale-zone-member` warning.

**Node capacities** are separate: `capacity` for the whole network, `Explicit(capacities=)` for one node, or
the `capacity` of an override. [Traffic control](traffic.md#nodes) gives the order in which they apply.

The program below declares a passing lane cut into blocks, with a zone over it:

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import ReservationController
from simulatte.layout import Lanes

with Environment(seed=7) as env:
    layout = env.layout
    layout.set_network(
        Lanes(
            {
                "aisle": {
                    "vertices": [{"id": "west", "position": [0, 0, 0]}, {"id": "east", "position": [20, 0, 0]}],
                    "passing": True,
                }
            },
            block_length=5,
            zones={"aisle": {"capacity": 2, "members": [{"kind": "lane", "id": "aisle"}]}},
        )
    )
    traffic = ReservationController(env=env, graph=layout.graph())
    result = layout.prepare()
    print([address.to_dict()["kind"] for address in result.network.nodes])
    (zone,) = result.network.zones
    print(zone.id, "capacity", zone.capacity, "members", len(zone.members))
    env.activate()
    print([zone.id for zone in traffic.network.zones])
```

```text
['lane_vertex', 'lane_vertex', 'block_node', 'block_node', 'block_node']
aisle capacity 2 members 9
['aisle']
```

The lane of 20 m becomes four pieces of 5 m with three generated nodes, and the zone covers all of them.

## Overrides

`layout.override(NetworkOverride(id, target, properties))` changes the properties of one element of a
generated network, addressed by its logical identity.

| Property | Values |
|---|---|
| `enabled` | true or false |
| `capacity` | a node's capacity |
| `direction` | `both`, `forward` or `backward` |
| `speed_limit` | metres per time unit |
| `passing` | true or false |

An override whose target no longer exists stays saved, has no effect and gives the warning `stale-override`.

A target, and a member of a zone, is an address or one of four selectors:

| Selector | Matches |
|---|---|
| `{"kind": "row", "j": j}`, `{"kind": "column", "i": i}` | the nodes of a row or a column of a lattice, and the edges between them |
| `{"kind": "rectangle", "bounds": [x_min, y_min, x_max, y_max]}` | the nodes inside the rectangle, and the edges between them |
| `{"kind": "lane", "id": lane_id}` | the edges of a lane and their nodes |

A node id and a pair of node ids are members of a zone of `Explicit` only.

## Limits

`Layout(env, limits=LayoutLimits(...))` sets the limits, before the first read of `env.layout`.

| Limit | Default |
|---|---|
| `max_placements` | 100,000 |
| `max_nodes` | 100,000 |
| `max_directed_arcs` | 400,000 |
| `max_lane_segment_pairs` | 1,000,000 |
| `max_file_bytes` | 16 MiB |
| `max_nesting` | 64 |

`max_placements` counts the layout's targets: every node of the network, every entity created before
activation of a kind the layout knows, also one that is never placed, such as a job, and every placement of a
layout file.
Entities created during the run are not placed. `max_nodes` and `max_directed_arcs` apply after
`block_length` has cut the edges.
