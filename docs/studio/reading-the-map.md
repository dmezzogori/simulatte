# Reading the map

Studio draws the recording of an intralogistics model as a map: the floor to scale, a mark for each vehicle and
facility, the floor that traffic control holds and the vehicles that wait. This page is the reference for what
each mark means, and for the two views that say more than the map can: the Overview panel and the detail of a
selection.

Read the [quickstart](index.md) first if you have not opened a recording yet. The pictures on this page show a
small plant warehouse; the same marks are used for any model with vehicles on a network.

## The map at a glance

![The map of a small plant with ten numbered marks: a production line, a rack, two staging areas, a dock with a truck, the yard's count, a parking area, a charging station, an idle vehicle, a moving vehicle and the scale bar](../assets/studio/map-annotated.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from examples/plant_mini.py (the environment's seed, 0), at t = 2,240 s. -->

1. A **production line**, with the square of its output stand at its end.
2. A **rack**: the two bands either side of its aisle, and its count, `5 / 24` slots occupied.
3. Two **staging areas**, one cell for each position. Brown cells hold a pallet.
4. A **dock** with a **truck** at it. The truck's trailer fills with brown as it is loaded.
5. The **yard's count**: the trucks that wait for a dock.
6. A **parking area**, with a "P".
7. A **charging station**, with a bolt.
8. An **idle vehicle**, grey, in its parking area.
9. A **moving vehicle** that carries a pallet, blue with a brown square. The blue tint around it is the floor it
   holds.
10. The **scale bar**, in metres.

Everything on the map is read from the state recorded at the current instant. A seek into the middle of a wait
shows that wait, without playing through its start.

## The floor

- **Lanes** are the grey strips along the arcs of the network. A one-way lane carries chevrons along its
  direction. A two-way lane carries a mark at each end, pointing out of it, from the zoom at which node ids
  appear.
- **Lane width is nominal.** A layout declares no lane width, so the map draws a lane a little wider than the
  widest vehicle, and twice as wide where vehicles can pass. It is a drawing aid: the simulation does not read
  it.
- **Nodes** are small circles, drawn when vehicles are at their real size. Their ids appear from a closer zoom;
  see [Two levels of detail](#two-levels-of-detail). A selected node is drawn with its id at any zoom.
- **The scale bar** at the bottom left shows a round length in metres for the current zoom.

## Vehicles

A vehicle is a rounded body with a pointed nose toward its heading. Its colour and its mark show what it is
doing:

| Shown as | Colour | Mark | When |
|---|---|---|---|
| moving | blue | none | it travels, or has stopped on the way to its goal |
| working | blue | a small square at the nose | it picks up or drops off at a holder |
| waiting for traffic | amber | pause bars and a dashed ring | traffic control makes it wait |
| idle | grey | none | it has no work |
| charging | green | a bolt | it charges at a station |
| stranded | red | a cross | only in recordings made by an older version of Simulatte |

A vehicle that carries a pallet has a **brown square** on its deck, in every state. When a recording has several
fleets, each vehicle has a **stripe at its tail** in the colour of its fleet; with one fleet there is no stripe.

Each vehicle has a short label. Zoomed in, the label also says what the vehicle is doing, for example
`A-1 · dropping off`, `AGV-2 · to West-In` or `AGV-1 · waiting 6 s for AGV-2`.

### Two-lane arcs

Where vehicles can pass, on an arc declared with `passing=True`, the lane is drawn twice as wide and vehicles at
real size keep to the right, seen in their direction of travel. Two vehicles that pass are drawn side by side.

![Two vehicles on a two-lane backbone of a plant, going opposite ways: each is drawn in the right-hand half of the strip, side by side](../assets/studio/map-passing.png)

<!-- The harness shot `plant-passing-true` (node studio/harness/render.mjs), cut by scripts/docs/studio_screenshots.mjs: the fixture plant-passing of studio/fixtures/map, the transverse reference plant with ten fixed orders and the configuration's seed, recorded by `record_passing` of tests/fixtures/traces/generate_map_frames.py, at t = 797 s. -->

- **Moving.** A vehicle on such an arc is drawn half a lane to the right of the line of nodes, for the whole arc,
  whether or not it meets another vehicle.
- **At rest, about to take the strip.** A vehicle at rest on a node of the strip whose next leg runs along the
  strip is drawn turned towards that leg, in its right-hand lane, whatever its recorded heading. A vehicle that
  came from a side arc is thus drawn already turned. The detail still gives its recorded heading.
- **At rest along the strip.** Otherwise, a vehicle at rest that heads along the strip, either way, is drawn in
  the right-hand lane of its heading, so a vehicle that stops does not move sideways.
- **Side by side.** Vehicles at rest that would be drawn at the same point of such a node are spread across their
  heading, in the order of their ids: two half a lane either side of the line of nodes, more evenly over the same
  width.
- **At a node** a vehicle changes lane at once, as its heading changes.

The label, the ring, the wait line, the route of a selected vehicle, the place a click picks and the point that
focus centres on all follow the vehicle where it is drawn. The detail gives the recorded position. When vehicles
are symbols they are drawn on the line of nodes. A recording made by an older version is drawn the same way,
since the lanes are read from its layout.

## Facilities

Each facility has its name above it and, below it, a count of what it holds.

| Facility | Drawn as | Count |
|---|---|---|
| Buffer | a box with a bar that rises with its fill | `occupied / capacity` |
| Stand | a small square: filled when it holds a pallet, outlined in brown when reserved | none |
| Production line | a small rectangle with roller lines; a blue triangle while it produces, two orange bars while a finished pallet waits for its pick-up | none |
| Rack | a band of cells on each side of its aisle | `occupied / capacity` |
| Staging area | a dotted outline with one cell for each position | `occupied / capacity` |
| Dock | a bracket, open toward its node; a truck at it is drawn inside | the truck's order or label, and its load |
| Parking area | a dashed outline with a "P" | `places held / capacity` |
| Charging station | a filled outline with a bolt | `places held / places` |

The places held by a parking area or a charging station include those reserved for vehicles still on their
way.

**Pallets.** A pallet is never drawn as an object of its own. Brown marks a pallet and nothing else: the square
on a vehicle's deck and the fill of a position that holds one. A position that a mission has reserved is
outlined in brown and not filled.

**Racks.** Seen from above, the rows of a rack's band are its levels side by side: level 0, the floor, is by
the aisle and the higher levels are further out. Zoomed in, each slot is drawn on its own. Zoomed out,
neighbouring cells are merged and each group fills with its share of pallets over all its levels.

**Trucks.** A truck at a dock is violet, with its cab at the dock's closed end. In a plant its trailer fills by
the order it serves: `order-1 · 3 / 6` under the dock means three of the order's six pallets are loaded. In a
model without orders the trailer fills by the pallets in its bed over its capacity.

## Traffic

With a traffic controller that reserves the floor, `ReservationController`, the map shows what is held and who
waits.

![Two vehicles on a corridor at true size: one is amber with a dashed ring and a dashed line to the vehicle it waits for, whose floor is tinted blue](../assets/studio/map-wait.png)

<!-- The harness shot `corridor-true` (node studio/harness/render.mjs): the fixture corridor-wait of studio/fixtures/map, a frame of examples/intralogistics_traffic.py recorded with seed 19. -->

- **Held floor** is tinted blue: a node, a segment or every member of a zone that a vehicle holds.
- **A wait line**, dashed and amber, joins each waiting vehicle to the first vehicle that blocks it. The
  blockers are those known when the wait started.
- **A cycle of wait lines is how a deadlock looks.** Deadlocks and stuck waits are counted in the Overview
  panel; they have no mark of their own.

Under free flow, the default, nothing is held and nothing is tinted.

## The yard and the orders of a plant

![The map of a plant whose yard holds two trucks, one of them late: the yard's text, a dock's count and a staging area's count are amber](../assets/studio/map-yard.png)

<!-- The harness shot `plant-yard-symbol` (node studio/harness/render.mjs): the fixture plant-yard of studio/fixtures/map, the small reference plant with three fixed orders, recorded by `record_yard` of tests/fixtures/traces/generate_map_frames.py with seed 9950200, at t = 2,480 s. -->

A plant's yard, where trucks wait for their dock, has no place in the layout. The map shows its count beyond
the closed end of the docks: `yard · 2 trucks`.

**Amber means late.** An order is late when the current time is past its deadline. Then:

- the yard's text says how many of its trucks serve a late order, `yard · 2 trucks · 1 late`;
- the count of the dock whose truck serves the order is amber;
- the count of the staging area that holds the order is amber.

## Two levels of detail

The zoom chooses between two ways of drawing, and from a closer zoom adds the node ids.

![The fitted map of the plant: vehicles and small facilities are symbols](../assets/studio/map-symbols.png)

*Zoomed out, vehicles, buffers, stands and lines are symbols of a fixed size, so that they stay visible on a
large floor. Racks, staging areas and docks are always drawn at their footprint.*

![The same map zoomed in on the rack: each slot of the rack is drawn, nodes have their ids and the vehicle's label says where it goes](../assets/studio/map-true-size.png)

*Zoomed in, everything has its real size. Nodes show their ids, each slot of a rack is drawn, and a vehicle's
label says what it is doing.*

<!-- Both made by scripts/docs/studio_screenshots.mjs from examples/plant_mini.py (the environment's seed, 0), at t = 2,240 s. -->

The map switches to real sizes at the zoom where the longest vehicle is as long as its symbol, so a vehicle
never changes size at the switch. The longer the vehicles, the sooner that comes: a map whose vehicles are 2 m
long can open at real size when it is fitted to the window.

Node ids and the marks of two-way lanes appear from the zoom at which a metre is as long as a vehicle symbol, and
not before the switch to real sizes. With vehicles of 1 m or less the two zooms are the same. With longer vehicles
the map is first drawn at real size without node ids, so that a fitted map is not covered by them.

Names, counts and node ids never overprint one another: a text with no free place among the other texts is
hidden. Zoom in to bring it back, or read it in the Overview panel. A text can lie over the floor, the nodes and
the cells of a facility, as in the picture above. A vehicle's label is never hidden; in a crowd it can lie over a
facility or another vehicle.

## Selecting

Click an element on the map, a line of the Overview panel or a name in the Inspector's list.

- **A vehicle:** the floor it holds is tinted in a stronger blue, its route is drawn to its destination, and a
  curved arrow joins the origin and the destination of its mission.
- **A facility:** its footprint is highlighted, with the vehicles bound for it.
- **A truck or the stand of a line** is selected by clicking it; the map outlines its dock or its line.

Pallets and missions are not entities and cannot be selected. A vehicle's detail names its pallet and its
mission.

## The legend

Press **Legend**, among the camera's buttons, to open a panel beside the map that shows every mark as the map
draws it. Press the button again, **Hide**, or Escape inside the panel to close it. The legend never covers
the map: the Scene narrows to make room, and a map that was fitted to the window is fitted again.

![The viewer with the legend open in a panel between the map and the Inspector](../assets/studio/legend.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from examples/plant_mini.py (the environment's seed, 0), at t = 2,240 s. -->

## The Overview panel

The Overview tab, beside the Inspector, says in words what the map shows, one line for each element. A click
on a line selects the element and centres the map on it.

![The Overview panel of the plant: its vehicles by fleet with one selected, the missions, the yard, two open orders, the traffic counters and the facilities](../assets/studio/overview-panel.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from examples/plant_mini.py (the environment's seed, 0), at t = 2,240 s, with the vehicle B-1 selected. -->

| Section | What it lists |
|---|---|
| Vehicles | Each fleet with a count of its vehicles by state, then one line for each vehicle: what it carries, its goal and what it is doing. Waiting vehicles come first, longest wait first. |
| Goods | The missions under way, counted by state, and one line for each transport request that no vehicle has taken yet. |
| Yard | In a plant: the trucks waiting, each with its order and how long it has waited. |
| Orders | In a plant: the open and completed orders, with how many are late, then one line for each open order. |
| Traffic | The vehicles waiting now and the longest wait; the waits, stuck waits and deadlocks counted so far. |
| Facilities | One line each, with its fill and what is reserved in it. |

The filter at the top narrows the vehicles by text, and **Waiting only** keeps the vehicles that wait. A
section shows at most 200 lines and says how many it hides.

An order's line reads, for example,
`order-1 · at the dock · appointment 2100 s · area-0.0, dock-D0 · staged 6 / 6 · loaded 3 / 6 · on time`: its
state, its appointment, its staging area and dock, the pallets staged for it and loaded in its truck out of its
quantity, and whether it is late.

## The detail of a selection

Selecting an element fills the Inspector with a description of it. Names in the description are buttons that
select what they name. The raw recorded fields are below it, under **Recorded fields**.

![The Inspector with the detail of a dock: its bed, its truck and load, the order at it, the orders of its staging areas and its node](../assets/studio/click-detail.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from examples/plant_mini.py (the environment's seed, 0), at t = 2,240 s, with dock-D0 selected. -->

| Selected | The detail says |
|---|---|
| Vehicle | its fleet and state; its pallet and mission; where it is, its heading and speed; its battery; its route; its wait and what blocks it; the floor it holds |
| Buffer | the pallets it holds by SKU, its node, the vehicles at it and the missions from it and to it |
| Parking area, charging station | the vehicles parked or the places in use, the places reserved and, at a station, the queued requests |
| Rack | its occupied, reserved and leaving slots; its levels; which vehicle serves which part of it |
| Staging area | its occupancy by row and, in a plant, the order it holds |
| Dock | its truck and load, the vehicle inside and, in a plant, the order at it and the orders of its staging areas |
| Truck | its dock, the order it serves and the pallets loaded |
| Stand, production line | the pallet held; a line adds whether it is producing and its batch |
| Node, segment, zone | who holds it and who stands on it |

Segments and zones are selected from the Inspector's list or from a vehicle's detail, not by clicking the
floor.

## Recordings with less on the map

- A recording of a **production model**, which has no transport network, is not drawn as a map. Its servers are
  boxes on the layout's grid, with the scale bar. The Overview panel says "No map for this trace".
- A recording made **without `ReservationController`** has no held floor and no waits.
- A **KPI-only recording** has no entities to draw. See [Record and replay a trace](../observe/traces.md)
  for the recording levels.
- A recording made by an **older version** opens, with what it recorded: the map leaves out what that version
  did not record.
- The page saved by **Export HTML** draws the same map, legend and detail, without the Overview panel.

## Limits

- A vehicle moves on the straight line between two nodes, or half a lane beside it on a
  [two-lane arc](#two-lane-arcs).
- Vehicles can still be drawn over one another on a two-lane strip. A vehicle at rest across the strip, with no
  next leg along it or with no known heading, is drawn on the line of nodes, and passing traffic is drawn over it.
  Vehicles at rest on one node with different headings can overlap in part. A vehicle with a length that stops on
  a node with room for more than one holds no floor behind it, so another vehicle can be drawn over its tail.
- The SKU of a pallet on a vehicle is not recorded. The Overview and the detail name the pallet by its id.
- A wait line goes to the blockers known when the wait started, and does not follow them if they change.
- With about 1,000 vehicles the map takes longer than a screen refresh to draw, and playback is less smooth.
  With 100 vehicles it is well inside it. `studio/bench` in the repository reproduces both.

To give vehicles and facilities their real sizes and places, see
[Map sizes and positions](map-sizes-and-positions.md).
