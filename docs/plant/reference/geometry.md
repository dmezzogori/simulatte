# Geometry and node ids

The plant's layout and its transport network are generated from the [configuration](configuration.md) by one
procedure. This page is the reference for where everything lies, how the network is built, the ids of its nodes
and components, and the capacity of each node.

You need it to read a node id in a diagnosis or on the Studio map, to write a policy that reasons about places,
and to check a layout by hand. `plant_geometry(config)` returns the coordinates, as exact fractions, and
`plant_network(geometry, config)` the network that `build_plant` declares.

## The plant at a glance

![The network of the small reference plant: a production line on the left, a rack aisle between two racks, two staging areas of three rows each, and a dock on the right, joined by three vertical backbones, with a parking area and a charging station below each backbone](../../assets/plant/network.svg)

<!-- Drawn by scripts/docs/plant_figures.py from plant_geometry and plant_network of sr01_config(). -->

*The network of the small reference plant, `sr01_config()`. Blue nodes hold two vehicles, grey nodes one.*

1. A **production line**, the node `L1`, at x = 0.
2. **Interface A**, between the lines and the warehouse, with its backbone `A:0`, `A:1`.
3. A **rack**: the slots on one side of the aisle. The warehouse is the block of racks and aisles.
4. A **rack aisle**, `W0`: its accesses `W0:in` and `W0:out`, and one node for each vertical of slots, `W0:0` to
   `W0:5`.
5. **Interface B**, between the warehouse and the staging areas, with its backbone `B:0` to `B:7`.
6. A **staging area**, `area-0.1`: three rows of eleven positions.
7. A **row** of the other staging area: an access node at each end and eleven position nodes.
8. **Interface C**, between the staging areas and the docks, with its backbone `C:0` to `C:7`.
9. A **dock**, the node `D0`. A truck stands at it; the yard where trucks wait is outside the network.
10. The **parking area** of interface C, `PC`, reached through `C:base-` and `C:park`.
11. The **charging station** of interface C, `SC`, reached through `C:base+` and `C:charge`.

Pallets flow in the direction of x: fleet A carries them across interface A into the racks, fleet B across
interface B into the staging areas, and fleet C across interface C into the trucks.

The small reference plant has a longitudinal warehouse: its rack aisle runs along x. In a transverse warehouse the
rack aisles run along y:

![The network of the transverse reference plant: three production lines on the left, a warehouse of two vertical rack aisles between a lower and an upper end aisle with one internal cross aisle between them, two staging areas and two docks on the right](../../assets/plant/network-transverse.svg)

<!-- Drawn by scripts/docs/plant_figures.py from plant_geometry and plant_network of sr03a_config(). -->

*The network of the transverse reference plant, `sr03a_config()`.*

1. The **lower end aisle**, horizontal aisle `H0`: its ends `H0:in` and `H0:out`, and its crossings `H0:0` and
   `H0:1` with the two rack aisles.
2. The **internal cross aisle**, horizontal aisle `H1`: its crossings with the rack aisles are `X0:0` and `X0:1`.
3. The **upper end aisle**, horizontal aisle `H2`.
4. A **rack aisle**, `W0`, from the lower end aisle to the upper one, with the nodes `W0:0` to `W0:5`.
5. A **warehouse access**, `H1:in`: the ends of the three horizontal aisles are the ways into the warehouse.
6. Two **racks** back to back, one served from each rack aisle.

## Coordinates

The origin is the bottom-left corner of the smallest rectangle that encloses the lines, the warehouse, the
staging areas and the docks. x grows in the direction of the flow and y upwards. The lines lie on x = 0, and the
parking areas and charging stations below y = 0.

`d_1`, `d_2`, `d_3`, `g_s` and `g_d` are free distances between footprints, not between centres.

```text
Y_layout           = max(Y_warehouse, Y_docks)
y_offset_warehouse = (Y_layout − Y_warehouse) / 2
y_offset_docks     = (Y_layout − Y_docks) / 2
```

The shorter of the warehouse and the dock groups is centred on the other. No rack is added to fill the height
of the docks.

## The warehouse

A **unit module** is two single-depth rack spans that face each other across a rack aisle. With `R` =
`rack_span_positions`, `s` = `upright_thickness` and `pallet_depth` the horizontal side of the pallet that is not
`pallet_front`:

```text
b = R × pallet_front + (R − 1) × inter_pallet_clearance + 2 × side_clearance + s      along the span
c = 2 × (pallet_depth + rear_clearance) + aisle_clear_width                           across the aisle
```

| | Longitudinal | Transverse |
|---|---|---|
| Rack aisles run along | x | y |
| Module step `l_x`, `l_y` | `b`, `c` | `c`, `b` |
| Rack aisles | `N_y`, one for each module across the spans | `N_x` |
| Modules along a span, `N` | `N_x` | `N_y` |
| `X_warehouse` | `N_x × l_x + n × l_cross_aisles + (n + 1) × s` | `N_x × l_x` |
| `Y_warehouse` | `N_y × l_y` | `N_y × l_y + (n + 2) × l_cross_aisles + (n + 1) × s` |
| End aisles | none | two, below and above the blocks |

`n` is `n_cross_aisles`, the internal cross aisles. The warehouse occupies x from `d_1` to `d_1 + X_warehouse`.
Its capacity is `N_x × N_y × 2 × R × n_levels` pallets.

**Blocks.** The internal cross aisles divide the modules along the span into `n + 1` blocks. Each block gets
`N // (n + 1)` modules and the first `N mod (n + 1)` blocks one more: 4, 3, 3 for `N` = 10 and `n` = 2. Blocks are
counted from the left in a longitudinal warehouse and from the top in a transverse one. `N` must exceed `n`.
Every span starts with its own upright, and every block ends with one more.

**End aisles.** A transverse warehouse has an end aisle of width `l_cross_aisles` below its blocks and one above.
They are mandatory and are not counted in `n_cross_aisles`.

**Levels.** Level `j`, from 0 at the ground, is at height `j × (pallet_height + top_clearance + beam_height)`.
All levels of a vertical are served from the same node of the aisle; there is no node for each level.

**Slots.** In a longitudinal warehouse the aisle of module row `j`, from 0 at the bottom, has its axis at
`y = y_offset_warehouse + j × l_y + pallet_depth + rear_clearance + aisle_clear_width / 2`. A span that starts at
`x_s` has its slot `q`, from 1 to `R`, centred at
`x_s + s + side_clearance + (q − 1) × (pallet_front + inter_pallet_clearance) + pallet_front / 2`. A transverse
warehouse is the same with x and y exchanged, its spans starting above the lower end aisle.

## Lines, staging areas and docks

**Lines.** Line `i`, from 1 to `N_lines`, is one node at x = 0 and
`y = y_offset_warehouse + i × Y_warehouse / (N_lines + 1)`.

**Dock groups.** A dock and its `p` = `staging_areas_by_dock` areas are a group. With 2.4 m the width of an area
and 13.6 m its length:

```text
Y_docks     = N_docks × (p × 2.4 + (p − 1) × g_s) + (N_docks − 1) × g_d
group start = y_offset_docks + g × (p × 2.4 + (p − 1) × g_s + g_d)         g = 0 … N_docks − 1
area base   = group start + a × (2.4 + g_s)                                a = 0 … p − 1
area_start  = d_1 + X_warehouse + d_2
```

Every area spans x from `area_start` to `area_start + 13.6`. The dock of a group is one node at
`x = area_start + 13.6 + d_3`, at the height of the centre of its group.

**The staging grid.** An area is a grid of 3 rows and 11 columns, with one node for each position. Rows are
numbered 1 to 3 from the bottom and columns 1 to 11 from the warehouse side, so column 11 is on the truck side.
In a staging area and in a truck the longer horizontal side of the pallet lies along x. The grid steps are the
pallet's sides, with no clearance between positions:

```text
margin_x = (13.6 − 11 × longer side) / 2
margin_y = (2.4 − 3 × shorter side) / 2
x(c)     = area_start + margin_x + (c − 0.5) × longer side
y(r)     = area base + margin_y + (r − 0.5) × shorter side
```

With the default pallet `margin_x` is 0.2 m and `margin_y` is 0. The grid is the same whatever `Q` is: an order
of 6 pallets uses two of the eleven columns.

## The network

Every arc is a straight segment of its Euclidean length, travelled in both directions. Every crossing of two
segments is a node. Nothing is reached except through the network.

**Interfaces and backbones.** Interface A lies between the lines and the warehouse, B between the warehouse and
the staging areas, C between the staging areas and the docks. Each has a vertical backbone at its centre:

```text
x_A = d_1 / 2
x_B = d_1 + X_warehouse + d_2 / 2
x_C = d_1 + X_warehouse + d_2 + 13.6 + d_3 / 2
```

A backbone runs from y = 0 to the highest thing connected to it, with a node at y = 0 and at every height where
something connects. At y = 0 a base segment runs from `(x_f − 1, 0)` through the backbone to `(x_f + 1, 0)`.
Because the base ends lie 1 m either side of the backbone, `d_1`, `d_2` and `d_3` must each exceed 2 m.

**Connections to the backbones**, each horizontal at the height of what it connects:

| Interface | Connects |
|---|---|
| A | each line; each warehouse access on the left edge |
| B | each warehouse access on the right edge; the left access node of each staging row |
| C | the right access node of each staging row; each dock |

**Inside the warehouse.** In a longitudinal warehouse each rack aisle is a chain along its axis from its left
access to its right access, with a node at every vertical of slots and at every cross aisle it meets. Each cross
aisle is a vertical chain between its crossings with the rack aisles.

In a transverse warehouse each rack aisle is a vertical chain from the lower end aisle to the upper one. Each end
aisle and each internal cross aisle is a horizontal chain across the warehouse with a node at every rack aisle,
and the warehouse accesses are the ends of these horizontal chains.

**Staging rows.** A row is a chain: its left access node, its 11 position nodes, its right access node. The
connector from an access node to the nearest position is `margin_x` plus half the pallet's longer side. There is
no arc between rows and none along the long sides of an area. The backbone node that an access node joins is the
row's **junction** on that side.

**Parking areas and charging stations.** Each interface has one parking area and one charging station, each a
single node whose capacity is its number of places:

| | Node | Path from the base |
|---|---|---|
| Parking area | `(x_f, −2)` | `(x_f − 1, 0)`, `(x_f − 1, −2)`, `(x_f, −2)` |
| Charging station | `(x_f, −5)` | `(x_f + 1, 0)`, `(x_f + 1, −5)`, `(x_f, −5)` |

The two paths are separate dead-end branches: there is no arc between a parking area and a station.

## Node ids

The parts of an id are separated by `:`.

| Id | Node |
|---|---|
| `L<i>` | production line `i`, from 1 |
| `<f>:<j>` | node `j` of the backbone of interface `f` (`A`, `B` or `C`), from 0 at y = 0 upwards |
| `<f>:base-`, `<f>:base+` | the left and right ends of the base segment of interface `f` |
| `<f>:park`, `P<f>` | the path node of the parking area of interface `f`, and the parking area |
| `<f>:charge`, `S<f>` | the path node of the charging station of interface `f`, and the station |
| `W<k>:<v>` | vertical `v`, from 0, of rack aisle `k`, from 0 |
| `W<k>:in`, `W<k>:out` | longitudinal only: the accesses of aisle `k` on the left and right edge |
| `X<m>:<k>` | the crossing of internal cross aisle `m` with rack aisle `k`, both from 0; `m` counts from the left in a longitudinal warehouse and from the bottom in a transverse one |
| `H<h>:<k>` | transverse only: the crossing of an end aisle with rack aisle `k` |
| `H<h>:in`, `H<h>:out` | transverse only: the left and right ends of horizontal aisle `h` |
| `SA<g>.<a>:<r>.<c>` | the position of row `r`, column `c` (both from 1) of area `a` of dock group `g` (both from 0) |
| `SA<g>.<a>:<r>.in`, `SA<g>.<a>:<r>.out` | the access nodes of that row, on the warehouse side and on the truck side |
| `D<g>` | dock `g`, from 0 |

In a transverse warehouse the horizontal aisles are numbered from the bottom: `h` = 0 is the lower end aisle,
then come the internal cross aisles, then the upper end aisle. A crossing with an internal cross aisle keeps its
`X` id, so horizontal aisle `h` crosses rack aisle `k` at `X<h−1>:<k>`.

Two zones are declared over these nodes:

| Zone id | Members |
|---|---|
| `lane:SA<g>.<a>:<r>` | a staging row: its two access nodes, its 11 positions and the connections between them |
| `aisle:W<k>` | a rack aisle: its slot nodes, in a longitudinal warehouse its two accesses, and the connections between them inside a block; no crossing with a cross or end aisle, and no connection to one |

**Rows and columns in code.** The node ids, and an order's `open_column`, `pick_column` and `column(position)`,
count from 1. `StagingArea.address(position)` and `area.position(row, column)` count from 0: address `(0, 0)` is
the node `SA0.0:1.1` and `(2, 10)` the node `SA0.0:3.11`.

## Component ids

| Component | Id |
|---|---|
| production line and its stand | `line-L<i>`, `stand-L<i>` |
| rack of an aisle | `rack-W<k>` |
| staging area | `area-<g>.<a>` |
| dock | `dock-D<g>` |
| truck at a dock | `truck-order-<n>`, for the order of sequence `n` |
| parking area, charging station | `parking-<f>`, `station-<f>` |
| fleets | `fleet-A`, `fleet-B`, `fleet-C`; `fleet-AB` and `fleet-C` under shared management of A and B |
| vehicles | `A-1`, `B-1`, `C-1`, ...; `AB-1`, `AB-2`, ... under shared management |
| coordinator | `coordinator` |

## Capacities

| Node | Vehicles it holds |
|---|---|
| backbone node, `<f>:<j>` | 2, whatever `node_capacity` says |
| node of an internal cross aisle, in a transverse warehouse its two ends included | `cross_aisle_capacity` (2 by default) |
| node of an end aisle of a transverse warehouse, its two ends included | `cross_aisle_capacity` |
| parking area, charging station | its places: `parking_capacity`, and the fleet's count for a station |
| every other node | `node_capacity` (1 by default) |

A connection admits one vehicle at a time, shared by both directions. The arcs between consecutive backbone
nodes and along a cross or end aisle allow passing, which costs time when `network.passing_speed` is set; see
[fixed rules](fixed-rules.md#traffic).

A staging row and a rack aisle are also [zones](#node-ids) of capacity 1.
[Fixed rules](fixed-rules.md#traffic) states what that means for the vehicles, with the other traffic rules, and
[the explanation of traffic](../explanation/traffic.md) says why the network is built this way.

Capacities are part of the plant, not of a policy: they are the same for every policy you compare.

## Service nodes

A service node is a node where pallets or vehicles are served. Under congestion a vehicle without a started
mission may not stay on one; see [the service-node rule](fixed-rules.md#idle-vehicles). The plant's service nodes
are:

- line nodes;
- every node of an aisle zone: the slot nodes and, in a longitudinal warehouse, `W<k>:in` and `W<k>:out`;
- staging positions, the access nodes of the rows, and the rows' junctions on the backbones;
- dock nodes;
- charging stations: for a vehicle, those that admit its fleet.

Parking areas, the other backbone nodes, the base and path nodes and the nodes of cross and end aisles are not
service nodes.

## Reading the geometry in code

```python { .run }
from simulatte.intralogistics.plant import plant_geometry, plant_network, sr01_config

config = sr01_config()
geometry = plant_geometry(config)
network = plant_network(geometry, config)

print(geometry.X_warehouse, geometry.Y_warehouse, geometry.capacity, len(network.graph.nodes))
print(geometry.x_A, geometry.x_B, geometry.x_C, geometry.level_heights)
print(network.capacities["B:3"], network.roles["B:3"], network.capacities["W0:2"], "W0:2" in network.service_nodes)
print(sorted(network.zones))
```

```text
59/10 28/5 24 124
5/2 67/5 32 (Fraction(0, 1), Fraction(17, 10))
2 backbone 1 True
['aisle:W0', 'lane:SA0.0:1', 'lane:SA0.0:2', 'lane:SA0.0:3', 'lane:SA0.1:1', 'lane:SA0.1:2', 'lane:SA0.1:3']
```

`PlantGeometry` holds the values named on this page (`l_x`, `l_y`, `blocks`, `X_warehouse`, `Y_warehouse`,
`Y_docks`, `Y_layout`, the two offsets, `margin_x`, `margin_y`, `x_A`, `x_B`, `x_C`, `area_start`, `capacity`,
`level_heights`) and the placed parts: `warehouse` (a box), `aisles`, `cross_aisles`, `end_aisles`, `lines`,
`areas` and `docks`.

`PlantNetwork` holds the `graph`, the `capacities` and `roles` of the nodes by id, the `zones` and the
`service_nodes`. A role is one of `line`, `backbone`, `base`, `parking_path`, `parking`, `station_path`,
`station`, `slot`, `warehouse_access`, `cross`, `row_access`, `position` and `dock`.
