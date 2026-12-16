# Placement rules

This page states where the layout puts each kind of component when you give it no position, and how to
override it. Use it when a facility is drawn where you do not expect, or to know what a footprint is computed
from.

A position is presentation: it changes what Studio draws and no result of a run.
[Layouts and networks](../explanation/layouts.md) explains the distinction, and
[Map sizes and positions](../../studio/map-sizes-and-positions.md) shows the effect on the map.

## By kind

| Kind | Component | Placed |
|---|---|---|
| `buffer` | `Buffer` | beside its node, away from the network |
| `stand` | `Stand` | beside its node, as a buffer |
| `rack` | `Rack` | by its outline |
| `staging_area` | `StagingArea` | by its outline |
| `dock` | `Dock` | by its outline |
| `truck` | `Truck` | nowhere: it is drawn inside its dock |
| `parking_area` | `ParkingArea` | centred on its node, 3 m by 3 m |
| `charging_station` | `ChargingStation` | centred on its node, 3 m by 3 m |
| `agv` | `AGV` | on its node, with the footprint of its type's size |
| `fleet`, `coordinator` | `Fleet`, `Coordinator` | nowhere: they have no place on the floor |
| any other | servers, shop floors, jobs | on an automatic grid that avoids the footprints above |

A facility with no node, and every production entity, keeps the grid placement.

Without a footprint of its own an entity is 1 m by 1 m, with no rotation, no ports and `obstacle=False`; a
node of the network is 0.1 m by 0.1 m. Lengths are in metres, and a position's `z` must be 0.

## Beside a node

A buffer or a stand is placed beside the node it is served from.

- **Direction.** Away from the network: opposite to the mean of the unit vectors from the node to its
  neighbours. When they cancel, the direction is +y.
- **Distance.** The centre is the node moved along that direction by half the facility's extent in it plus
  1 m, so that the footprint does not cover the arcs at the node.
- **Overlaps.** A buffer that would overlap an explicit placement, or a buffer placed before it, is moved
  further along its direction in steps of its own extent. Buffers are processed in id order.
- Nodes, parking areas and charging stations are not obstacles for that test. A buffer and a charging station
  on the same node overlap by 0.5 m with the default sizes.

!!! warning "Inside a lattice, give buffers a position"
    The neighbours of a node inside a lattice cancel, so a buffer goes to +y of its node, where it can cover
    part of the next aisle.

## Centred on a node

A parking area or a charging station is centred on its node, with a footprint of 3 m by 3 m. Two of them on
one node coincide.

## By an outline

A rack, a staging area and a dock compute a rectangle from the nodes they are bound to. The layout places the
component at the centre of the rectangle, with its rotation and its footprint.

| Component | Its rectangle |
|---|---|
| `Rack` | along the aisle from the first vertical to the last, widened by half a `bay_width` at each end; across, half the `aisle_width` plus a `depth` of slots on each side that has slots |
| `StagingArea` | the bounding rectangle of its positions in the direction of its first row, widened by `pitch / 2 + margin` on each axis |
| `Dock` | from its node away from the network by the bed's `length`, and `width` across, centred on that line |

- These are placed before the buffers and the stands, which move away from them.
- **A direction is needed.** A rack takes it from its first aisle node to its last, a staging area from the
  first position of its first row to the last. A rack of one vertical, or an area of one column, must be given
  `heading=`; otherwise the layout raises `LayoutError` naming the component.
- A rectangle whose heading is a multiple of 90 degrees is exact on every platform. Any other heading goes
  through the platform's trigonometry, so its last digits, and the layout hashes that contain them, can differ
  between platforms.

## Vehicles

A vehicle type that declares a positive `length` has a size, `AGVType.size`: `(length, width)`, with half the
length when no `width` is given. The vehicle's footprint is `length` along its heading by `width` across.
Without a length the footprint is 1 m by 1 m.

Studio draws the footprint and uses the widest vehicle to set the width of the lanes it draws for the arcs.

## Overriding

An explicit value wins over every rule on this page:

```python
from simulatte.layout import Footprint, Point

env.layout.place(store, position=Point(-2, 0), footprint=Footprint(2, 2))
```

This is an excerpt. A layout file wins over code in turn; see
[Layout files, stages and diagnostics](layout-files.md#precedence). Positions never move the nodes of the
network: graph coordinates stay authoritative.

## A kind of your own

A component kind added by a layer of your own registers how the layout binds and places it:
`simulatte.layout.binding.register_kind(ComponentKind(...))`, in the module that defines the component.

| Argument | Meaning |
|---|---|
| `nodes` | the names of the fields bound from node handles, such as `("node",)` |
| `graph` | true for a component that holds the network's graph |
| `placement` | `"beside"`, `"centred"` or `"outlined"` |
| `outline` | for `"outlined"`: a function of the component, the node ids bound to each of its fields and the network's geometry, which returns four corners; `simulatte.layout.auto.outline_box(origin, heading, along, across)` builds them |
| `relocate` | true for a vehicle, whose node changes |

Registering the same kind again with equal arguments does nothing; with different ones it raises `ValueError`.
