# The Studio map

Studio draws the scene of an intralogistics recording as a map: the floor to scale, one sprite for each kind of element, and three levels of detail. Everything it shows is read from the state recorded at the cursor, so a seek into the middle of a wait shows that wait without playing through its start. This page says how to read the map and how to give a model the sizes and positions that make the map accurate. For opening a recording, exporting and the other panels, see [Studio](../development/studio.md).

The map needs a recording that carries a layout with a transport network. The fields this version records add the waits, routes, vehicle sizes, counts and facility placements; a recording with a network but without them still draws the map, with less on it. Recordings without a layout or without a network are drawn as before (see [Older recordings and production models](#older-recordings-and-production-models)).

## The floor

The floor is drawn to scale, in metres.

- **Lanes** are strips along the arcs of the network, centred on the straight line between the two nodes. The two directions between the same pair of nodes make one strip. A one-way strip carries chevrons along its direction; a strip travelled both ways carries none when zoomed out and one pair at its ends when zoomed in. A disabled arc is not drawn.
- **Lane width is nominal.** The layout does not declare a lane width. The map draws a lane as wide as the widest vehicle of the recording plus a margin of 20 % of that width on each side, and twice as wide where the arc allows passing. It is a drawing aid, not a clearance: a real aisle may be much wider than its vehicles, and the simulation does not read it. The map's legend says so (see [The legend](#the-legend)). A vehicle without a declared size has the default footprint of 1 m by 1 m, so a recording whose vehicles have no size draws lanes 1.4 m wide; a recording with no vehicle draws them 1 m wide.
- **Zoomed out**, vehicles and facilities are symbols of a fixed size in pixels, so a lane would be thinner than them. A strip is therefore never drawn thinner than 10 pixels while the map is at symbol level. Zoomed in, it has its metric width.
- **The scale bar** at the bottom left shows a round length in metres (1, 2 or 5 times a power of ten, at most 150 pixels long) for the current zoom. It is part of the scene, so PNG and video exports include it.

Nodes of the network are hidden while zoomed out, except the selected one, and are drawn as small circles with their ids when zoomed in. A node bound to a buffer, a stand or a production line is drawn as its bay.

## Sprites

![The sprites of the map at symbol level, in one row: vehicles in each state, a parking area, two charging stations and two buffers](../assets/studio-map-sprites.png)

The picture is a hand-built row of elements, not the output of a simulation. From the left: vehicle A5 idle, A1 stranded (a state of recordings made before 0.19.0), A2 waiting (amber, with its dashed ring and wait line), A3 moving with a load, A8 in a state the map does not know, A7 moving; the parking area `Lot` holding three idle vehicles, fanned out; the charging stations `Charger-A` and `Charger-B` with A6 charging; A4 working at a bay; the buffers `Store`, holding 3 of its 5 positions, and `Dock`, holding 1 of 4. Three vehicles have labels too long for the map, so it shows the trailing digits of their ids: 2 between the parking area and the charging stations, 3 and 1 between `Store` and `Dock`. The scale bar is at the bottom left.

**Vehicle.** A rounded body with a pointed nose toward its heading: the direction of the arc under way, else the recorded heading, else east. At true size the body is the vehicle's footprint. A vehicle is drawn in the first of these states that applies, and each state has a mark as well as a colour:

| Shown | Recorded condition | Colour | Mark |
|---|---|---|---|
| stranded | `STRANDED` (recordings made before 0.19.0) | red | cross |
| waiting for traffic | the `wait` field is set | amber | pause bars and a dashed ring |
| moving | `motion` is set | blue | none |
| working | `SERVICE` (`WAITING_LOAD` or `WAITING_UNLOAD` before 0.19.0) | blue | a small square at the nose |
| idle | `IDLE` | grey | none |
| charging | `CHARGING` | green | bolt |
| at rest | `UNLOADED_TRAVEL`, `LOADED_TRAVEL`, `TRAFFIC_WAIT`, `OPERATIONAL_WAIT`, `CHARGING_WAIT` (`TRAVELING_*` before 0.19.0) | blue | none |

A state the map does not know is drawn grey, and the click detail names it. A vehicle with a pallet on board (`pallet` is set; before 0.19.0 a `load`) carries a brown square on its deck in every state. When the recording has several fleets, each vehicle has a stripe at its tail in the colour of its fleet (fleets in id order); with one fleet there is no stripe.

**Buffer.** A box with a bar that rises from its lower edge in proportion to its fill, its name above and `<occupied> / <capacity>` below, counted from the positions its recorded `pallets` holds. A small white square marks the bay it is bound to; the box is moved 4 px clear of the square, and several buffers on one node stand in a row away from it, clear of one another, with their texts beyond the row. A box is 20 px at symbol level and its footprint at true size. Several buffers on one node are normal: a source and a sink share a bay.

**Parking area.** A dashed outline with a "P" and the count `slots held / capacity`. The slots held include vehicles still on their way to the area. Vehicles are drawn where they stand, not in slots.

**Charging station.** A filled outline with a bolt and the count `slots held / slots`. The slots held are those in use and those reserved for vehicles still on their way; a request queued at a full station holds no slot and is not counted.

**Pallets.** A pallet is never drawn as an object of its own. Brown marks a pallet and nothing else: a brown square on a vehicle's deck, and the brown fill of a position that holds one. A position that a mission has reserved is outlined in brown and not filled; a position whose pallet is leaving (an exit reservation) is still filled, because the pallet is still there.

![The sprites of the warehouse kinds at symbol level, in one row: two racks, a staging area, two docks with a truck, two stands, a buffer and three production lines, with vehicles on the aisle](../assets/studio-map-warehouse.png)

The picture is a hand-built row too (the `warehouse-sprites` fixture of the repository), at 8 pixels per metre, which is symbol level. From the left: the rack `R1`, two narrow bands either side of a vehicle's aisle, with its fill `4 / 24`; the rack `R2`, one upright band of three cells, `0 / 3`, whose label is deliberately hostile text and is cut short with an ellipsis; the staging area `SA1`, a dotted outline with two filled cells and one outlined, `2 / 6`; the docks `D1`, empty, its bracket alone, and `D2`, with its truck `T1` loaded to two thirds, `T1 · 4 / 6`; the stands `S1`, holding a pallet, and `S2`, reserved; the buffer `B1`, `3 / 5`; and the production lines `L1`, producing (a blue triangle), `L2`, awaiting pickup (two orange bars, with its output square filled), and `L3`, free. The names and counts of the facilities give way to one another (the long name of `R2` moves up a line, clear of `R1`'s), and the short labels of vehicles give way to them (`A12` stands left of its vehicle, `A9` right of its own, `A11` above it); of the four vehicles that stand ten pixels apart by `B1`, two labels find no free place and lie over `B1`'s box and over a vehicle, clear of every text; the Overview panel carries their text.

The kinds of the warehouse are drawn at their footprint at both levels of detail, and a stand or a line as a small footprint:

- **Rack.** A narrow rectangle in bands, one either side of each aisle that has slots, with cross bars at the boundaries between verticals (twice as thick at a boundary between spans). Each vertical's cell is a bay centred on its aisle node; where verticals stand closer than a bay, as in the plant warehouse, whose bay also pads the rack's ends, neighbouring cells meet halfway between their nodes. Its name is above and `<occupied> / <capacity>` below. Zoomed out, consecutive verticals are merged so that no cell is narrower than 3 pixels, and each group is filled from its back edge toward the aisle in proportion to its occupied slots over all its levels and sides; a vertical's fill is that share. At true size each slot is drawn on its own, as a stripe of its vertical's cell with level 0 by the aisle, so the side and level of a pallet can be read: occupied and leaving slots are filled, reserved slots outlined.
- **Staging area.** A dotted outline with one cell on each position, filled, outlined or empty as the position is. Zoomed out, when its cells would be narrower than 3 pixels, the cells give way to a bar along the lower edge that fills with the occupied share. In a plant its count is written in amber while the order it holds (assigned to it, its area not freed) is past its deadline.
- **Dock.** A bracket of three sides on the edge of the building, open on the side toward its node; an empty dock is its bracket alone. A truck at it is drawn inside the bracket as a truck seen from above, in violet, which no vehicle state or other facility uses (the nearest colours are two fleet stripes, magenta and navy, drawn only as narrow stripes across vehicles): a light violet trailer with a dark outline, its rear at the open side, and a dark violet cab at the closed end, the side of the yard, with a white windscreen when the cab is at least 7 pixels long. The trailer fills with the pallet colour from the cab toward the rear. In a plant it fills by the order the truck serves, the pallets loaded for it over those the order requires (`4 / 5` fills four fifths of it), so a truck whose order is complete, about to leave, looks full whatever room is left in its bed; otherwise (a recording without orders, or an order without a recorded quantity) it fills by the pallets in it over the truck's capacity. The truck is drawn the same way at both levels of detail, at its footprint, its cab 12 % of its length, at least 7 pixels and at most 35 % of the truck. Under the dock's name its count names what the truck serves: in a plant, the order whose truck it is with the pallets loaded for it out of its quantity, `order-1 · 4 / 5`, as the Overview and the details count it, written in amber, the colour of waits, once the order is past its deadline; otherwise the truck's label with the pallets in its bed out of its capacity, `T1 · 4 / 6`. A name longer than 32 characters ends in an ellipsis, as facility names do. An empty dock has no count. The truck has no place of its own on the floor, so it is not drawn as a glyph.
- **Stand.** A small square, 12 pixels zoomed out and its own footprint (1 m by 1 m unless declared) at true size: filled when it holds a pallet, outlined in brown when reserved, empty and outlined in slate when free.
- **Production line.** A small rectangle with three roller lines across it and a mark at the other end: a blue triangle while it is producing, two orange bars while a finished batch awaits pickup, nothing when it is free. Its stand is drawn as its output square on the line's first node, and is not a second item (see below).

A side of an outlined kind is never drawn shorter than 8 pixels: a footprint smaller than that is drawn as its box with a fill bar, so a rack of 60 m is a floor plan at every zoom, and a facility of 1 m is still visible. A rack whose recorded state lacks its constants (`bay_width`, `depth` and `aisle_width`, which this version records) is drawn as its outline with cross bars, filled across the whole outline.

**Everything else.** Servers, the pre-shop pool, jobs and kinds the map does not know are drawn as before. Fleets and coordinators have no place on the floor and are not drawn; a plant's coordinator (the kind `plant_coordinator`) records the open transport requests, the trucks in the yard with their arrivals, the open orders and the counts of orders completed and completed late, and the Overview and the details read these (the yard has its count on the map, the orders are lines in the Overview). A recording made by 0.18.0 has `warehouse` and `order` entities: the map draws neither and picks neither, and other kinds it does not know keep their glyph.

## The legend

The **Legend** button among the camera's buttons (Fit, Focus, the zoom) shows a legend in a panel of its own, opened right of the Scene panel, which narrows to make room for it, so the legend covers nothing of the map. **Hide** in the legend, Escape inside it, closing its tab, or the button again, hides it; after **Hide** or Escape, the focus goes back to the button. It is hidden until you show it, and Studio remembers the choice in the browser, as it remembers the layout of the panels; like the other panels, it can be resized or moved. It is not part of the scene: PNG and video exports do not include it.

Each entry has a swatch drawn by the map's own drawing code, so the legend shows each mark as the map draws it. For a recording with a map it has, in this order:

- **Warehouse:** a rack (see below), a truck at a dock, an empty dock and the yard's count, `yard · N trucks`. In a plant the trailer fills by the order its truck serves, loaded over required, and the dock's count names that order and its progress; otherwise the trailer fills by its bed and the count names the truck and the pallets in its bed. An amber count at a dock names an order past its deadline, and one at a staging area marks that it holds such an order; the yard's text says how many of its trucks are past their order's appointment.
- **Vehicles:** the states as the table above draws them (moving, which also covers the vehicles at rest on a travel, working, waiting for traffic, idle, charging, stranded), a vehicle carrying a pallet, and the six colours of the fleet stripes in the order of the fleets' ids, which repeat after six fleets.
- **Pallets:** the pallet colour, which every SKU shares (the Overview and the click detail name the SKU), and a reservation, outlined in it and not filled.
- **Traffic:** a lane, whose width is nominal, the held floor and a wait line.
- **Scene:** the fading dashed trail of a job moving between pieces of equipment, which is a decoration and not a recorded path.

A recording without a map has the trail's entry alone.

The rack's entry states how a rack is drawn: one rack is the two faces of one aisle, a band on each side of it. Seen from above, a band's rows are the rack's levels side by side, level 0 (the floor) by the aisle and the higher levels further out. Zoomed out, a group of merged verticals fills over all its levels and both faces, so the two bands of a group show the same fill. Its swatch is a rack of four verticals and three levels with a vehicle in its aisle, the faces and levels named beside it. A rack's click detail says the same, for a rack the map draws in bands (one whose `bay_width`, `depth` and `aisle_width` are recorded), and names the rows only when its slots are drawn one by one. Drawing the levels of a rack in a way that reads more naturally from above is [issue #117](https://github.com/dmezzogori/simulatte/issues/117).

## Three levels of detail

1. **The map** carries very little text: facility names and their counts, and a short label for each vehicle. At symbol level the short label is the vehicle's label when it has at most four characters, otherwise the trailing digits of its id.
2. **The Overview panel** says a little more, one line for each element.
3. **The click detail** says everything about one element.

Whether vehicles and facilities are symbols or true-size shapes depends on one number, the zoom in pixels per metre. True size begins at the zoom where the longest vehicle is as long as its symbol (22 pixels), so a symbol never changes size at the switch. For the corridor example, whose vehicles are 1.2 m long, that is about 18 pixels per metre. At true size a vehicle also has a one-line label, `<label> · <what>`. For a vehicle that is moving, or at rest with a route whose destination is known, `<what>` is `to <destination>`: the facility bound to the route's last node, else that node's id. Otherwise it is what the vehicle is doing: `stranded`, `waiting <n> s for <first blocker>` (without the parts that are not recorded), `charging`, `picking up`, `dropping off` or `leaving` (from the state of its mission; `in service` when it has none, and `loading` and `unloading` in recordings made before 0.19.0), `moving`, `waiting for service`, `waiting to charge`, `stopped` (at rest otherwise), `idle`, or the recorded state in lower case for a state the map does not know.

Symbols of vehicles at the same position, in a parking area or on a node with capacity above one, are spread sideways by a fixed number of pixels at symbol level. At true size they are drawn where they are, and two vehicles at the same position overlap.

Facility names, facility counts and node ids give way to one another instead of overprinting. They are placed one at a time in a fixed order over the whole map, and each takes the first of its places that covers no text placed before it and no other facility's box; a text with no free place is hidden. The order is: the id of the selected node, which always shows; the name, then the count, of the selected facility (or of the dock or line whose truck or stand is selected), its name always showing; the names of the other facilities in natural order of id, then their counts; the count of the plant's yard; the ids of the other nodes. A name goes where it always went (above its box, or below it when a buffer, stand or line stands below its node), else one line further out, else on the other side of its box. A count goes where it always went, else one line further out, else beside its name on the same line. A node's id has one place, below the node, and may lie over a facility (the node is drawn inside it), but not over another text. The placement depends on the zoom and not on where the view is: panning shows and hides no text, and a text keeps its place as it comes into view. It is made again when the zoom, the selection, a facility's name, count or size, the yard's text, or whether an order a count names is late changes (lateness changes a count's colour, not its place). The labels of facilities drawn as plain glyphs (a kind the map does not draw, or one with a registered renderer) are not part of this and stay where they were. Zoom in to bring hidden texts back, or read the Overview panel.

The plant's yard, where trucks wait for their dock, has no place in the layout. A plant recorded by this version shows its count, `yard · 2 trucks` (`yard · 0 trucks` when it is empty, as a facility's count shows a zero), beyond the closed end of the docks, the side away from their nodes; with several docks, beyond the middle of their closed ends. When trucks in it are past their order's appointment the text says how many, `yard · 2 trucks · 2 past appointment`, and is written in amber. At true size a small truck stands left of the text: a truck seen from above as at the docks, 34 by 12 pixels, drawn in outline (a long trailer, a gap, and a cab with a windscreen line), dark violet, amber when a truck is past its order's appointment. The text goes beyond the docks, else a line to one side of that place, else to the other, and is hidden when none is free. Fitting the map to the window widens the margin on the side of the yard so that the text fits beyond the docks rather than being cut at the window's edge. A recording made before the yard was recorded shows nothing.

Vehicle labels are placed after these, on every frame, since vehicles move: they give way to the facility names and counts and the node ids, and never move or hide one. The selected vehicle's label comes first, then the others in natural order of id. A label goes where it always went (below the symbol at symbol level, above the vehicle at true size), else on the other side of the vehicle, else right of it, else left of it, on its line; it takes the first of these that covers no text (facility names and counts, node ids, the vehicle labels placed before it), no other vehicle's body and no facility's box, except the box of the facility the vehicle stands in (a rack's aisle, a staging row, the inside of a dock or a parking area), whose "P" or bolt it still avoids. A vehicle on the edge of a box, as at a dock's mouth, stands outside it. While a vehicle moves, its label keeps the place it had on the previous frame as long as that place stays free, so it does not change side at every box it passes; when the zoom crosses from symbols to true size or back, it starts again from the order above. A vehicle's label is never hidden: with no free place it takes a place that covers no text (the one it held, if it is one of these), over a box or another vehicle, and if every place covers a text, the place it held, else the place where it always went.

### The Overview panel

The panel is docked with the Inspector. It is built from the same data as the map, so the two cannot disagree. While playing it refreshes at most four times a second, and at once on pause, step and seek. It has four sections, and six for a plant recorded by this version.

- **Vehicles**, grouped by fleet. A group heading counts its vehicles by state: moving, waiting, working, idle, charging, stranded and stopped (a vehicle at rest on a travel). Each line has the state mark, the vehicle's label, what it carries (`loaded <pallet id>` or `empty`) and its goal, and what it is doing, for example `AGV-1 · loaded pallet-4 → East-In · waiting 6 s for AGV-2`. The goal is the facility of the mission's origin before the pick-up and of its destination after it, else the route's. Stranded vehicles come first, then the waiting ones by longest wait, then the rest by id. A text filter and a **Waiting only** switch narrow the list. A group shows at most 200 lines and says how many are hidden.
- **Goods.** The missions under way, counted by mission state (`unloaded_travel`, `picking_up`, `loaded_travel`, `dropping_off`, `leaving`; a confirmed mission has not started and is not a field of its vehicle). It lists no line for a mission: a mission is a field of its vehicle, whose line already names the pallet and the goal. A mission that has concluded or been revoked is not under way. With none, the section says "No recorded missions under way"; a recording made by 0.18.0 records no missions, so it says so even while its vehicles carry loads. Below the counts it lists the transport requests that no vehicle has taken yet, one line for each request the coordinator records as open, in natural order of id, for example `request-3 · waiting for a vehicle`. The coordinator records the ids of its open requests and not their pallet or destination, so a line names the id only. A request a vehicle takes is closed and its line goes; a recording without a coordinator, such as one made by 0.18.0, shows no line. These lines are not elements of the map and cannot be selected.
- **Yard** (a plant only). How many trucks wait in the yard (`2 trucks waiting`, or `No truck waiting`), then one line for each, in the order the yard serves them, with its order and how long it has waited: `order-2 · waiting 1079 s`.
- **Orders** (a plant only). The open orders, of which those past their deadline, and the orders completed since the start of the run, of which those completed late: `3 open (2 late) · 4 completed (1 late)`. Then one line for each open order, in natural order of id: its state (`issued`, `released`, `assigned`, `in the yard`, `at the dock`), its appointment, its staging area and dock once it is assigned (`(freed)` when all its pallets have left the area, which may then hold the next order), the pallets staged for it so far and those loaded in its truck against its quantity, and `late` or `on time`, for example `order-1 · at the dock · appointment 1800 s · area-0.0 (freed), dock-D0 · staged 5 / 5 · loaded 4 / 5 · late`. Staged counts the drop-offs made in its area since it was assigned and never decreases; the area's own count says what stands in it now. Lateness is not recorded: an order is late when the frame's time is past its deadline. These lines are not elements of the map and cannot be selected. Each section shows at most 200 lines and says how many are hidden. A recording made before the yard and the orders were recorded has neither section.
- **Traffic.** The vehicles waiting now and the longest current wait; the waits, stuck waits and deadlocks counted so far, summed over the fleets. A recording without these counters shows only the first two.
- **Facilities.** One line each, in natural order of id. A buffer: `<label> · <occupied> / <capacity>` and the pallets of each SKU. A parking area or a charging station: `<label> · <held> / <capacity>`, counted as on the map, then ` · 1 reserved` for the places reserved for vehicles on their way and, for a station, ` · 2 queued` for its queued requests, the parts that are 0 left out. A rack or staging area: `R1 · 4 / 24 occupied · 1 reserved · 1 leaving`, the parts that are 0 left out. A dock: `D2 · T1 4 / 6 loaded · A9 inside`, or `D1 · no truck`. A stand: `S1 · P-7 (A)` (its pallet and SKU), or `S2 · free`, then ` · 1 reserved` when a mission has reserved it. A production line: `L1 · producing A · batch b-1`, `L2 · awaiting pickup · P-20 (B)` or `L3 · free`.

A click on a line selects the element and centres the map on it. Vehicles and facilities are named by their labels. Without a map the panel says "No map for this trace".

### The click detail

Selecting an element on the map, in the Overview panel or in the Inspector's entity list fills the Inspector with a readable description first. The raw recorded fields stay below it, collapsed. Names in the description are buttons that select the element they name.

- **Vehicle:** label, fleet and state; the pallet on board or "Empty", and its mission (`mission-<n>`, its state, origin and destination, as buttons to the holders); the node it is at or the arc it is on, its heading if it is known, its speed; its battery, with a percentage when the capacity is recorded; its route, with the next node in brackets; its wait (since when, for how long, the node it wants, the resources it needs and its blockers); what it holds; and its size, taken from its type.
- **Buffer:** the pallets it holds out of its capacity, by SKU, the node it is bound to, the vehicles at it, and the missions from it and to it.
- **Parking area, charging station:** the vehicles parked (`Parked 1 of 3: A-2`) or the slots in use; the vehicles a place is reserved for, on their way (`Reserved 1: A-1`), and at a station the queued requests, oldest first (`Queued 2: A-3, A-4`), each line only when it is not empty; the node it is bound to and the vehicles at it.
- **Rack:** its occupied, reserved and leaving slots out of its capacity; its verticals, spans, sides and the heights of its levels; how the map draws it, as the legend says: `One rack, two faces: its slots left and right of one aisle, drawn as a band on each side of it` (`One face: its slots left of its aisle, drawn as one band beside it` for a rack with one side) and `At true size a band's rows are its levels seen from above: level 0 (0.0 m) by the aisle, level 2 (3.0 m) furthest out`, the first left out for a rack drawn as its outline and the second also for one whose slots are not drawn one by one; the occupied slots by level; which vehicle serves which vertical (`Serving: nobody` when none does); its aisle nodes (the first six, then `and <k> more`); and the vehicles at it.
- **Staging area:** its occupancy; in a plant, the order it holds (assigned to it and its area not freed), with the pallets staged and loaded for it and whether it is late, or `Order: none`; its rows and columns and the sides from which pallets are dropped off and picked up; one line for each row with its occupied and reserved positions; and the vehicles at it.
- **Dock:** the length and width of its bed; its truck, with the pallets loaded out of its capacity, as a button; the vehicle inside, or `Inside: nobody`; in a plant, the order whose truck is at it (`Order at it: order-1 · staged 5 / 5 · loaded 4 / 5 · late`) and the orders assigned to its staging areas, each with its area as a button; its node; and the vehicles at it.
- **Truck:** its dock, as a button; in a plant, the order it serves, with the pallets staged and loaded for it and whether it is late (`Order: order-1 · staged 5 / 5 · loaded 4 / 5 · late`), or `Order: none`; the pallets loaded out of its capacity by SKU; the vehicle inside; and the positions reserved.
- **Stand and production line:** the pallet held and its SKU, or "Free"; the mission that reserved it. A line adds its status in words (`producing`, `awaiting pickup`, `free`; a state the map does not know is printed as recorded), its SKU and batch, and its stand as a button.
- **Node, segment, zone:** who holds it, who stands on it, its capacity, and for a zone its members and orientation. Segments and zones are selected from the Inspector's list or from a vehicle's detail, not by clicking the floor.

What can be selected: every entity of the map, and a truck (from its dock's detail, or by clicking its bed) and the stand of a line (from the line's detail, or by clicking its output square, which selects the line). A pallet and a mission are not entities, so neither can be selected: a vehicle's detail names its pallet and its mission as text, and a mission is shown as the arrow of a selected vehicle. A selected rack, staging area, dock, stand or line highlights its footprint and the vehicles bound for it or whose mission starts or ends at one of its positions; a selected truck or line stand is outlined as its dock or line. Clicking a name that is a button focuses the map on that element, and the focus of a truck is its dock.

Every other kind of entity keeps the Inspector it had.

## Traffic on the map

With `ReservationController` the map shows what is held and who waits.

- **Held floor.** A node with a holder, a segment held in either direction, and every member of a zone with a holder are tinted in one translucent blue over the floor. Without `ReservationController` there are no such entities and nothing is tinted.
- **Wait line.** A dashed amber line joins each vehicle shown as waiting to the first of its blockers that is in the frame. The blockers are those known when the wait started: the simulation announces a wait once, and does not update its blockers when they change. A cycle of wait lines is how a deadlock looks. Deadlocks and stuck waits are counted in the Overview panel and are not drawn.

## Selection

Selecting a vehicle tints the floor it holds in a stronger blue, draws its route from its position to its destination (the part already travelled is left out), makes its wait line thicker, and draws the line of its mission from the origin position to the destination position. The route and the stronger tint are drawn below the vehicles, so that a route never hides the vehicle ahead; the thicker wait line and the mission's line are drawn above them. The line of a mission is a curved arrow that runs between the boxes of the two buffers (or stands, or lines) and ends on the destination's box, so that it does not lie on the corridor it follows. For a rack, a staging area, a dock or a truck it runs from the slot, the cell or the dock that the mission names, and ends there, since the arrow is drawn over the holder.

Selecting a facility highlights its bays and the vehicles bound for it, and, for a facility that holds pallets, those whose mission starts or ends at one of its positions. Selecting a lane, a node or a corridor tints it.

## Older recordings and production models

- A recording with no layout, written by a version before 0.18, has no map. Its entities keep the labelled fallback grid and the drawing they had.
- A recording made by 0.18.0 opens in Studio, whose reader accepts both generations of the layout and the state. The map shows its network, vehicles, parking areas and charging stations; its warehouses and orders are skipped without an error, and a vehicle in one of the seven states of 0.18.0 is drawn as in the table above. The Python reader of 0.19.0 does not read such a recording if it has a warehouse (see [Events, traces and KPIs](events-and-traces.md#the-fleet-layer)).
- A recording with a layout and no network, which is a production-only model, is drawn as before, with the scale bar added.
- A recording with a network that lacks the fields this version records (`wait`, `route`, the capacities, the fleets' counters, vehicle sizes) still draws the map. Facilities sit in the layout's grid, joined to their bays by a line, vehicles are 1 m by 1 m and lanes 1.4 m wide, no vehicle is shown as waiting and the Traffic section shows only what it has.
- The layout editor keeps its own glyphs.
- HTML export and the offline player draw the same map and show the readable detail of a selection, and the player has the same legend behind its **Legend** button, in a column right of the map, which narrows to make room for it (hidden when the page opens, not remembered; Escape inside it hides it). They have no Overview panel. Video and PNG export have no camera: the export fits the scene, and whether it draws symbols or true size follows the fitted zoom.

## Giving the map sizes and positions

### A vehicle's size

Set `length` and, optionally, `width` on the vehicle type:

```python
cart = AGVType(
    name="cart",
    speed_profile=TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5),
    battery_capacity=1000.0,
    length=1.2,  # metres along the heading; also read by ReservationController
    width=0.6,  # metres across it; keyword-only; descriptive
)
```

`width` is keyword-only. The simulation reads `length` and `min_gap` under `ReservationController`, and ignores `width`. The map uses both: they are the vehicle's footprint, written to the layout and to the recording. A length of 0 or `None` means the size is not declared, and the vehicle keeps the default footprint of 1 m by 1 m. A width of 0 or `None` with a positive length gives half the length. A footprint you place yourself with `layout.place(agv, footprint=...)` wins over the type's size. Lane width follows the widest vehicle (see [The floor](#the-floor)).

### A facility's position and footprint

A buffer, a parking area or a charging station with no explicit position is placed by the layout at the node it serves:

- A buffer is placed beside its node. The direction is away from the network: opposite to the mean direction of the neighbours of that node, or towards +y when they cancel. The buffer is moved along that direction by half its extent plus 1 m, so that it does not cover the lane.
- A parking area or a charging station is centred on its node, with a default footprint of 3 m by 3 m.
- A buffer that would overlap an explicit placement, or a buffer placed before it, is moved further along its direction until it does not. Buffers are processed in id order. The automatic grid then avoids all of these.
- A facility with no node binding keeps the grid placement, as every production kind does.

The default footprint of a buffer is 1 m by 1 m; at symbol level it is drawn at the fixed symbol size, so an undeclared size does not make it invisible.

To control the place or the size, declare them. The explicit value wins, and the facility is not moved:

```python
from simulatte.layout import Footprint, Point

layout.place(store, position=Point(-6, 4), footprint=Footprint(8, 4))
layout.place(parking, footprint=Footprint(6, 4))  # the position still follows the node
```

Known limits of the rule:

- Inside a lattice the neighbours of a node cancel, and a buffer goes to +y of its node, where it can cover part of the next lane. The 100-vehicle bench workload shows it. An explicit position fixes it.
- A buffer and a charging station on the same node overlap by 0.5 m with these numbers.

## Known limits

- The frame time of the warehouse workload `plant100` (100 vehicles, four racks of 500 slots, four staging areas, four docks, eight stands that lines would refill; 2,000 rack slots) is about 6 ms at the 95th percentile of the scene's own work at the fitted zoom (6.2 to 6.4 ms in three runs on 2026-12-10 at `d6887ebf`, with the yard, the trucks and the placement of facility and vehicle labels; the bench's 1-minute load was 2.4 to 2.8; it was 5.8 ms before the yard and the trucks), against 4.4 to 4.6 ms for the 100-vehicle workload `fleet100`, which has 24 buffers and none of the warehouse kinds, measured in Chromium with a GPU on an Apple M4 Pro. It is inside the budget of 16.7 ms; the first seeks into a recording of this size are slower (about 38 ms at the median, in decoding and reconstructing the state, not in drawing). The realistic plant of the examples (`examples/plant_realistic.py`, recorded at level `full`: 1,050 rack slots, 22 vehicles, four lines, six docks with their trucks, a trace of 27 MB over nine simulated hours) draws at 6.0 to 6.3 ms at the 95th percentile at the fitted zoom (three runs on 2026-12-11 at `fb1c8d0e`, the bench's 1-minute load 1.7 to 2.4, the same machine), with first seeks of about 36 ms at the median.
- The SKU of a pallet a vehicle carries is not recorded: the vehicle's state holds the pallet's id and the pallet leaves its holder's SKU map when it is picked up. The Overview and the detail name the pallet by id, and the mark on the vehicle has no SKU.
- A rack whose recorded state lacks its geometry (its constants `bay_width`, `depth` and `aisle_width` are missing) is drawn as its outline with the fill over the whole outline, not as bands to scale.
- Where facilities stand close together, as when a large plant is fitted to the window, some names, counts and node ids are hidden rather than overlap (see the rule above); a vehicle label with no free place, in a crowd of vehicles, lies over a box, a "P" or bolt or another vehicle rather than over a text, and over a text only when every place meets one. A vehicle's label can still change side as the vehicle moves, when the place it held stops being free. Zoom in, or read the Overview panel.
- The frame time at 1,000 vehicles is above the budget of 16.7 ms: about 22 ms at the 95th percentile of the scene's own work, measured in Chromium with a GPU on an Apple M4 Pro. The 100-vehicle workload is inside it, at about 5 ms. The 1,000-vehicle figure is accepted as a limit of this release.
- Lane width is nominal.
- A vehicle moves on the straight line between two node positions, as before.
- A wait line goes to the blockers known when the wait started.
- Vehicle labels overlap one another or a vehicle where no place around them is free, as at true size in a crowd of vehicles that stand closer together than their labels are long, or at 100 vehicles that wait close together (a known limit); the Overview panel carries their text.
