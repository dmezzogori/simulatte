# The Studio scene drawn as a map

- **Status:** approved by Davide on 2026-11-25. Stage 1 (Tasks 1 to 10) and Stage 2 (Tasks 11 to 15) are implemented on
  `feature/studio-map`, and this document, the amendment notes and the documentation are Task 16. The decisions and
  deviations made while building are in §14, and the evidence for §10 is in the
  [acceptance record](research/2026-11-25-studio-map-acceptance.md); its point 4 (Davide's review of the Stage 2
  frames) is open. Approval is not verification evidence.
- **Baseline:** branch `feature/layout-only-models` at `66a5a96` (version 0.18.0 prepared, not released).
- **Branch:** `feature/studio-map`, from that baseline. Part of the 0.18.0 release.
- **Amends:** the [AGV traffic design](2026-11-21-agv-traffic-design.md) §1.3 (drawing reservations and routes in
  Studio is no longer a non-goal), §11.1 (the `agv`, `parking_area` and `charging_station` schemas gain fields),
  §11.2 (the sentence "It changes no state" of `traffic.wait_started`, `traffic.wait_ended` and `agv.routed`) and
  §13 (the scene no longer ignores `segment` and `zone` entities); the
  [SP3 viewer design](2026-10-11-sp3-viewer-design.md) §7 (scene layers and per-kind adapters) and §8 (the
  inspector); the [layout-only design](2026-11-23-layout-only-models-design.md) §5.5 (automatic placement of
  facilities). The amendment note was appended to each in Task 16.
- **Decision ids:** `M1` to `M28`, recorded in §4 of this document only.
- **Builder check:** a reviewer read the first draft on 2026-11-25 as a builder would and checked it against
  the code; its eight corrections and nine questions are answered in the text (M18 to M25) and listed in §13.
- **Mockup:** [the page Davide agreed to](research/2026-11-25-studio-map-mockup.html) (an HTML fragment with
  inline SVG). Where it and §5 differ, §5 wins.

## 1. Outcome and boundaries

### 1.1 Intent

Davide opened two recorded intralogistics examples in Studio and could not read them. In his words he "had a bad
time understanding where the corridor was, the geometry of the environment the AGVs were moving in, and what they
were about doing"; the gap is "in recognizing the objects, their status, the flow of goods, being able to
visually distinguish each component at a glance, and the floor plan itself". The point is not visual appeal:
"the representation is too abstract".

He wants to watch the new traffic features in Studio before 0.18.0 is released, and later to build and run
simulations through an agent and look at their behaviour. The scene must also hold for the next release's
scenario: a transit point with 50 to 100 AGVs in three fleets, racks, staging areas and docks.

Shown three mockups, he chose the map: the floor plan to scale, read like a map; symbols of a fixed readable
size when zoomed out, true sizes when zoomed in.

### 1.2 Goals

1. The floor is drawn to scale: lanes as strips with a width, facilities at the place where they serve the
   network, a scale bar.
2. Every kind of element has its own sprite and can be told apart by eye. A vehicle shows its heading, its state
   and whether it is loaded.
3. Three levels of detail (M1): the map carries very little text; a panel says a bit more, one line per
   element; a click on an element shows everything about it.
4. Traffic is visible: which floor is held, which vehicle waits and for whom.
5. Goods are visible: what a vehicle carries, what a warehouse holds, where an order goes.
6. Every instant is correct, including after a seek: what the map and the panel show is a function of the
   recorded state at the cursor.
7. The sprite vocabulary has room for racks, staging areas and docks.
8. The viewer, the offline player, the export, the compare view and the layout editor keep working.

### 1.3 Non-goals

- Racks, staging areas and docks (0.19.0). Only their place in the vocabulary is reserved. Replaced: 0.19.0 draws them, see
  [the Warehouse Studio amendment](#warehouse-studio-amendment-2026-12-05).
- A declared lane width in the layout (M5: later).
- Curved motion: a vehicle still moves on the straight line between two node positions.
- A panel in the offline player (M15).
- New sprites for production equipment (servers, pre-shop pool, jobs): they keep today's drawing, under the new
  zoom rule for labels.
- Interactive model editing beyond what Studio has; the performance of the standard search.

### 1.4 Anti-goals

- A view that is right only while playing forward. Nothing shown may depend on events the viewer happened to
  cross (goal 6).
- A second state implementation in the viewer: no reducer of event types in TypeScript (SP3 §4).
- Text on the map that grows with the fleet until it overlaps.
- State shown by colour alone: every state also has a mark or a shape (SP3 §7).
- A slower simulation for runs that do not record: the Python additions must cost nothing measurable when no
  subscriber wants the events.

### 1.5 Constraints

- The Studio rules already in force: deterministic scene state for a cursor; the export has its own scene and
  manual clock and never reads wall time; the offline player is one script under a CSP without `eval`, without
  remote assets or fonts; sprites are drawn with PixiJS primitives; trace labels are untrusted text; clock-bound
  values are written imperatively, not through React state.
- Browser matrix: Chromium, Firefox, Playwright WebKit; actual Safari by hand.
- Frame budget: p95 below 16.7 ms on the declared scene workload (SP3 §12).
- The layout file schema does not change (M4). The bundle written to a trace does, in its `targets` and its
  algorithm name, for the models §6.5 names.
- The Python additions touch files that Assignment 3 of the layout branch is changing (`reservation.py`,
  `travel.py`, `fleet.py`, pinned fingerprints). They are implemented after that assignment is complete, on the
  commit the release coordinator names (§9).

## 2. Evidence from the current code

Measured on 2026-11-24 and 2026-11-25 on `66a5a96`, from traces of `examples/intralogistics_traffic.py` and
`examples/intralogistics_advanced.py` recorded on this branch.

| Fact | Where |
|------|-------|
| Lanes are drawn as lines 2 px wide with an arrow; every placed entity is a rectangle, circle or diamond; labels appear only above 20 px per metre | `studio/packages/scene/src/index.ts` `draw`, `glyph` |
| A facility without an explicit position is packed in a grid near the origin. In the corridor example warehouse `East` is at (3, 3) and its bay node `E` at (95, 0); parking `Siding` at (9, 6), its node `S` at (45, 6) | `src/simulatte/layout/auto.py`; the trace's `resolved.placements` |
| The layout records which node a facility is bound to: `East:input_bays/0 -> E`, `Siding:node -> S`, `AGV-1:node -> S` | the trace's layout `bindings` |
| A vehicle's placement footprint is 1 x 1 m for every vehicle; `AGVType.length` and `min_gap` exist and are not written; there is no width | `layout/types.py` `placement_defaults`; `intralogistics/agv.py` |
| `network.graph.arcs` entries carry `source`, `target`, `speed_limit`, `passing` (traffic networks) and an optional `length`; `direction` and `enabled` are on `network.edges`. A disabled arc is absent from `graph.arcs`. Nothing carries a width; the only width-like value is the network `clearance` (0 by default) | `layout/bundle.py`; the trace's `network` |
| `agv` state: `node`, `state`, `battery`, `load`, `order`, `motion`, `fleet`, `heading`, `label` | `agv.py` `state_schema` |
| `order` state: `origin`, `destination`, `sku`, `quantity`, `status`, `agv`, `created_at`, `dispatched_at`, `picked_at`, `delivered_at`, `fleet` | the trace |
| Under `ReservationController`: `node.reserved_by`; `segment` `source`, `target`, `length`, `forward`, `backward`; `zone` `rule`, `capacity`, `members`, `reserved_by`, `orientation`. Corridors are zones named `corridor:<node>` | traffic design §11.1; the trace |
| `traffic.wait_started`, `traffic.wait_ended`, `traffic.wait_stuck`, `traffic.deadlock` and `agv.routed` carry no deltas. A waiting vehicle is in state `TRAVELING_*` with `motion: null` | `intralogistics/events.py`; the trace |
| A frame carries the events crossed since the previous frame (at most 256) and none after a seek | `studio/packages/playback/src/index.ts` `PreparedFrame` |
| Capacities are not in the state: `ParkingArea.capacity`, `ChargingStation.n_slots`, `AGVType.battery_capacity` | `parking.py`, `charging.py`, `agv.py` |
| `parking_area.parked` lists the holders of a slot; a slot is taken when the move to the area is decided, so the list includes vehicles still on their way. Several areas can share a node | `fleet.py`, `parking.py` |
| The totals of waits, stuck waits and deadlocks exist only as end-of-run scalars of `TrafficKPIs`, absent when there was no observation | `intralogistics/metrics.py` |
| The algorithm names are part of all three layout hashes; both readers accept only `layered-v1`; the automatic placement is a pure function of the saved `targets`, which hold `kind`, `explicitly_placed`, `graph_position` and, for a vehicle, `node_id`; the layout editor re-runs it from a saved bundle | `layout/identity.py`, `layout/bundle.py`, `layout/auto.py`, `studio/packages/trace/src/layout.ts` |
| Tests compare the entity snapshot of an observed run with that of a bare run, so every state field must be kept without subscribers | `tests/intralogistics/test_invariance.py`, `random_worlds.py` |
| The export has no camera: it fits the scene (at most 120 px per metre) on a background colour the user chooses | `studio/packages/export/src/media.ts`, `apps/viewer/src/export-dialog.tsx` |
| The bench generator declares no network and passes a concrete node, which this baseline rejects | `studio/bench/glyphs.py` |
| Orders and the fleet entity have no placement and are drawn as boxes in a tray at fixed coordinates near the origin | `scene/src/project.ts` |
| The scene skips entities of kind `segment` and `zone` | `scene/src/project.ts` `TRAFFIC_KINDS` |
| The viewer has four docked panels: Scene, Inspector, Recorded KPIs, Events. The offline player has a scene, a selection and a raw state view, no docking | `apps/viewer/src/controller.ts`, `apps/player/src/index.ts` |
| The layout editor draws through the same scene (`renderProjection`, `onEditorPointer`) | `apps/viewer/src/layout-canvas.tsx` |
| Studio has no screenshot comparison. The measured scene cost is 6.4 ms p95 for 1,000 vehicles | `studio/browser/`; SP3 acceptance report |

## 3. Approaches considered

How the scene is built:

1. **Extend the current scene (chosen, M16).** The projection becomes a pure map model; one drawing function per
   kind of element draws it with the PixiJS primitives used today; the floor is drawn once and cached. Every
   consumer of the scene keeps working through the same class. The frame time must be measured.
2. **Rebuild the scene around retained sprites.** Each element is a persistent object with a pre-rendered image
   that is moved, not redrawn. Fastest at thousands of vehicles; it rewrites the scene package and every
   consumer must be verified again, for speed that 50 to 100 vehicles do not need.
3. **A second map scene beside the old one.** Nothing existing can break; two scenes to maintain, and
   production models never get the better view.

Davide chose 1. If the measurement of §8.4 fails the budget, the cached floor layer and the per-kind drawing
functions are the units that move to retained objects.

The alternatives for the data the map needs are recorded with their decisions in §4 (M4, M6, M8).

## 4. Decisions

Davide's decisions are marked **D**; the others are calls made in this design, which he can overturn.

| Id | Decision |
|----|----------|
| M1 **D** | Three levels of detail. "On the map we should report very basic succint info"; "each element should be distinguishable by eye with different sprites"; "the panel should report a bit more infos"; "the highest detail level should be displayed when one clicks on an element". |
| M2 **D** | The sprites and the three levels as shown in the mockup of 2026-11-25 (§5.3 to §5.7 describe it): "looks good to me". |
| M3 **D** | In 0.18.0 a warehouse stays the model's stock with bays, drawn as one building. Racks with their own physicality are later work. |
| M4 **D** | Sizes are derived in 0.18.0. `AGVType` gains an optional `width`; a vehicle's length and width are written to the trace as its footprint; lanes are drawn as wide as the widest vehicle plus a margin, twice that where passing is allowed. The layout schema does not change and the simulation ignores the widths. |
| M5 **D** | A lane width declared in the layout comes later, with M4's rule as its default. |
| M6 **D** | Waits and routes are recorded as vehicle state by the simulation. Rejected: the viewer searching events backwards. |
| M7 | The blockers shown are those known when the wait started, because the simulation announces a wait once. Davide was told and did not object. |
| M8 **D** | A facility without an explicit position is placed by the layout beside the node it is bound to. Rejected: the viewer moving it. |
| M9 | Capacities the map needs are recorded as constant state fields (§6.4). |
| M10 | All held floor is tinted in one colour. A selection highlights what the selected vehicle holds, its route and its wait line. Agreed by Davide as a proposal ("all good"). |
| M11 | The line from a waiting vehicle to its first blocker is always drawn. Agreed as a proposal. |
| M12 | Goods on the map: the load mark on a vehicle, the stock count on a warehouse, a badge for orders waiting to leave it; a curved arrow from origin to destination for a selected order or loaded vehicle (§14). Agreed as a proposal. |
| M13 | The panel groups vehicles by fleet and puts those that need attention first; it has a text filter and a "waiting only" switch. Agreed as a proposal. |
| M14 | The click detail replaces the content of today's Inspector for the selected element; the raw recorded fields stay reachable below it. Agreed as a proposal. |
| M15 | The offline player gets the map and the click detail, and no panel. Agreed as a proposal. |
| M16 **D** | The scene is extended in place (approach 1). |
| M17 | Traces without a layout keep today's fallback grid and today's drawing. Agreed as a proposal. |
| M18 | The totals of waits, stuck waits and deadlocks are recorded as counters in the state of the `fleet` entity, so the panel shows them at the cursor (§6.6). The end-of-run scalars cannot follow the cursor. |
| M19 | `wait` and `route` are live vehicle state, kept whether or not anything subscribes; their cost in a bare run is measured (§8.5). |
| M20 | The new inputs of the automatic placement are saved in the bundle's `targets`. The algorithm is named `layered-v2` exactly when a target uses one of them; every other bundle stays `layered-v1` with its hashes (§6.5). |
| M21 | A parking area and a charging station have a fixed default footprint centred on their node. Vehicles are drawn where they stand, not in slots. The parking count is the slots held. |
| M22 | The export has no camera choice: its level of detail follows the fitted scale. |
| M23 | The layout editor keeps today's glyphs. |
| M24 | Entities that have no placement by kind (orders, fleets) are not drawn on the map when the trace has a network. |
| M25 | The screenshot comparison runs on Linux Chromium in CI with labels hidden; the images Davide reviews are separate renders with labels. |
| M26 | At symbol level a lane is never drawn thinner than a fixed number of pixels, as vehicles and facilities are symbols of a fixed size there. The corridor example's vehicle is 1.2 m long, so its nominal lane is 0.84 m, 7 px at the fitted scale. Added after the plan reviews of 2026-11-25. |
| M27 | The Overview panel always exists in the dock and says "No map for this trace" when there is none, so that saved panel arrangements stay valid. Added after the plan reviews. |
| M28 **D** | A warehouse with several bays is placed beside its first input bay; the other bays are joined to it by a line. The mean of the bays, the first draft's rule, puts the advanced example's bulk storage 47 m from both of its bays, in the middle of the network. Davide chose it on 2026-11-25 over the midpoint when the bays are close, and over explicit positions in the example. |

## 5. Design: the scene

### 5.1 Structure

`studio/packages/scene` keeps its public class `Scene` and its exports. Inside it:

- **Map model** (`project.ts`, split into files as the builder sees fit). `Projector.project(frame)` returns the
  projection of today plus the map model: floor strips, held resources, vehicles, facilities, wait lines, and
  the selection overlay's inputs. It is pure: a function of the frame and of nothing else. It reads state fields
  by name and never reduces events.
- **Drawing functions**, one per kind: floor, node, vehicle, warehouse, parking area, charging station, and the
  generic glyph of today for every other kind. Entities whose kind has no placement (orders, fleets) are in the
  map model for the panel and are not drawn when the trace has a network (M24). Each takes the graphics object, its element of the map model, the
  scale and the level of detail. `registerRenderer` keeps overriding the drawing of a kind.
- **Layers**, bottom to top: background grid; floor strips; held tint, with the stronger tint of what the selection
  holds; facilities and ports; nodes; the selected vehicle's route; jobs and generic glyphs; vehicles; wait lines;
  selection overlay; labels; scale bar; decorative trails (corrected in §14: the route and the stronger tint are
  below the vehicles). The floor
  strips are static geometry redrawn only when the camera, the canvas size or the layout changes (the existing
  signature mechanism). Everything above is redrawn each frame.

The fields of `Glyph` and `Projection` that the layout editor, the compare view and the tests read stay. New data
is added beside them. The layout editor builds its own projection and passes it to `renderProjection`; such a
projection has no map model and is drawn with today's glyphs (M23).

Sprites carry a light outline so that they stay legible on any export background colour.

### 5.2 Level of detail

One number decides it: the scale in pixels per metre.

- **Symbol level**, below the threshold: vehicles and facilities are symbols of a fixed size in pixels, centred
  on their true position; nodes are hidden unless selected; the only text is facility names, their stock or
  occupancy count, and the vehicle's short label.
- **True-size level**, at or above the threshold: vehicles and facilities take their footprint; nodes are drawn
  with their id; a vehicle gains its one-line label (§5.4).

The threshold is the scale at which the true length of the longest vehicle equals the fixed symbol's length, so
the symbol never jumps in size at the switch. The symbol sizes, the label size and the colours are constants of
the scene package (§12).

When symbols of vehicles at the same position overlap (a parking area, a node with capacity above one), they are
fanned out by a fixed pixel offset in id order at symbol level; at true-size level they are drawn where they are.

The vehicle's short label at symbol level is its label when it has at most four characters, otherwise the
trailing digits of its id, otherwise nothing.

### 5.3 The floor

- A lane is a strip along each arc of `network.graph.arcs`, centred on the straight line between its two node
  positions. Arcs in both directions between the same two nodes are one strip; a strip with one arc only is
  one-way.
- Width (M4): `w = max(vehicle footprint depth over all vehicles in the initial state) + 2 * margin`, with
  `margin = 0.2 * that depth`. A strip whose arcs have `passing` true is `2 * w` wide. With no vehicle in the
  trace, `w` is 1 m. The map states in its legend that lane width is nominal. At symbol level a strip is drawn at
  least a fixed number of pixels wide (M26).
- Direction: a one-way strip carries chevrons along its direction at a fixed pixel spacing; a strip travelled in
  both directions carries none at symbol level and one chevron pair at its ends at true-size level. A disabled
  arc is not drawn.
- A corridor (a zone whose id starts with `corridor:` and whose rule is `same_direction`) is not drawn as a
  separate shape; it shows when held (§5.5).
- A scale bar in a corner of the canvas shows a round length in metres for the current scale. It is part of the
  scene, so the export includes it.

### 5.4 Sprites

**Vehicle.** A rounded body with a pointed nose toward its heading: the direction of the arc under way when it
moves, else the recorded `heading`, else east. At true-size level the body is the footprint (`width` along the
heading is the vehicle's length, `depth` its width). The first row of the table that applies decides the shown
state.

| Shown state | Recorded condition | Colour | Mark |
|-------------|--------------------|--------|------|
| stranded | `STRANDED` | red | cross |
| waiting for traffic | `wait` not null (§6.2) | amber | pause bars and a dashed ring |
| moving | `motion` not null | blue | none |
| working | `WAITING_LOAD` or `WAITING_UNLOAD` | blue | a small square on the bay side |
| idle | `IDLE` | grey | none |
| charging | `CHARGING` | green | bolt |
| travelling, at rest | any other `TRAVELING_*` | blue | none |

A vehicle whose `load` is not empty carries the load mark, a brown square on its deck, in every state. A state
the table does not know is drawn grey with the state name in the click detail. A vehicle whose `fleet` differs
from the others carries a fleet stripe at its tail in one of a fixed set of fleet colours, in fleet id order;
with one fleet there is no stripe.

The one-line label at true-size level is `<label> · <what>`, where `<what>` is the first that applies: `waiting
<n> s for <first blocker>`; `charging`; `stranded`; `to <route destination>`; `idle`.

**Warehouse.** Its footprint rectangle with a shelf pattern, its name above, below it the stock: the quantity
when it holds one SKU, otherwise the number of SKUs. A bay is a small white square with the warehouse's outline
colour, on each node the warehouse is bound to (`<id>:input_bays/<i>`, `<id>:output_bays/<i>` in the layout
`bindings`), joined to the footprint by a thin line when they do not touch. The badge for waiting orders (M12)
is a count in a circle at the warehouse's corner: the orders whose `origin` is this warehouse and whose status
is `PENDING`.

**Parking area.** A dashed outline with a "P" around its node and the count `slots held / capacity`, where the
slots held are the length of the `parked` list (it includes vehicles on their way, M21). Vehicles are drawn where
they stand: those on the node are fanned out at symbol level (§5.2).

**Charging station.** A filled outline with a bolt and the count `slots_in_use / slots`.

**Node.** A small white circle at true-size level; a node bound to a facility is drawn as that facility's bay or
access point instead.

**Rack, staging area, dock.** Drawn by 0.19.0; see [the Warehouse Studio amendment](#warehouse-studio-amendment-2026-12-05).

**Everything else** (servers, pre-shop pool, jobs, unknown kinds) is drawn as today.

Colours and status are never the only signal: each state has a mark, and the panel and the click detail say the
state in words.

### 5.5 Traffic

- **Held floor (M10).** A node with a non-empty `reserved_by`, a segment with a non-empty `forward` or
  `backward`, and every member of a zone with a non-empty `reserved_by` are tinted with one translucent colour
  over the strip or the node. A segment id is `<a>~<b>`; its strip is the one between those two nodes. A zone's
  members are node ids and segment ids. Without `ReservationController` there are no such entities and nothing is
  tinted.
- **Wait line (M11).** For each vehicle with a wait, a dashed amber line from the vehicle to the position of its
  first blocker that exists in the frame.
- **Deadlocks and stuck waits** are counted in the panel (§5.6, §6.6) and are not drawn on the map. A cycle of wait lines is how a
  deadlock looks.
- **Selection.** With a vehicle selected: the floor it holds is tinted in a second, stronger colour; its route
  (§6.2) is drawn as a line along the strips from its position to its destination, the part already travelled
  omitted; its wait line is thicker; the origin-to-destination line of its order is drawn (M12). With an order
  selected: that line and the vehicle assigned to it are highlighted. With a facility selected: its bays and the
  vehicles bound for it (route destination among its nodes) are highlighted.

### 5.6 The panel (level 2)

A new docked panel, "Overview", in the viewer, placed with the Inspector. It is built from the same map model as
the scene, so it and the map cannot disagree. It is written imperatively at no more than 4 Hz while playing, and
flushed on pause, step and seek.

- **Vehicles**, grouped by fleet. Each group heading gives its counts: moving, waiting, working, idle, charging,
  stranded. One line per vehicle: the state mark's colour, the label, load and destination, and what it is doing:
  `AGV-1 · loaded, 1 crate → East · waiting 6 s for AGV-2`. Order inside a group (M13): stranded, then waiting by
  longest wait, then the rest by id. A text filter and a "waiting only" switch narrow the list. Groups render at
  most 200 lines and say how many are hidden.
- **Goods.** Counts of open orders by status, and one line per open order: quantity, SKU, origin, destination,
  vehicle, picked or not. At most 200 lines, oldest first.
- **Traffic.** The number of vehicles waiting now and the longest current wait; the waits, stuck waits and
  deadlocks so far, summed over the fleets' counters (§6.6). A trace without those counters shows only the first
  two.
- **Facilities.** One line each: stock per SKU for a warehouse, occupancy for parking and charging.

A click on a line selects the element and centres the map on it. The panel is always in the dock and says "No map
for this trace" when there is none (M27); in presentation mode it is hidden with the other panels.

### 5.7 The click detail (level 3)

Selecting an element, on the map, in the panel or in the Inspector's entity list, fills the Inspector with a
readable description first and the raw recorded fields below it, collapsed (M14).

- **Vehicle:** label, fleet, recorded state; load and order (SKU, quantity, origin, destination, picked at); the
  node it is at or the arc it is on, heading, current speed (evaluated from the recorded motion), battery as a
  value and, with a capacity, a percentage; its route with the next node marked; its wait: since when and for how
  long, the node it wants to enter, the resources it needs, its blockers; what it holds (the resources whose
  holder lists contain it); its size.
- **Order:** every field in a sentence each, and its vehicle.
- **Warehouse, parking, charging:** contents or occupancy, the nodes it is bound to, the vehicles at it, the
  open orders from and to it.
- **Node, segment, zone:** who holds it, who stands on it, capacity; for a zone its members and orientation.
  Segments and zones are selectable through the Inspector's list and through the vehicle detail, not by clicking
  the floor.

Every other kind keeps today's Inspector.

### 5.8 The offline player and the export

The player draws the same map through the same scene. Its selection shows the readable description of §5.7 above
its raw state view. It has no Overview panel (M15).

The video and PNG export draws the same map. The export fits the scene and has no camera choice, so its level of
detail is the one of the fitted scale (M22). No change to its dialog or its frame schedule.

### 5.9 Traces without a layout, and production-only models

A trace without a layout (written before 0.18.0) keeps the fallback grid and today's drawing; it has no map (M17). A trace with a layout and no network (a production-only model) is drawn as today, with
the scale bar added.

## 6. Design: what the simulation records

These are the additions on the Python side. All are implemented after Assignment 3 of the layout branch (§1.5).

### 6.1 Vehicle size (M4)

- `AGVType` gains `width: float | None = None`, validated like `length` (finite, not negative). It is
  descriptive: no component reads it.
- The layout target of a vehicle carries its type's size. The vehicle's default placement footprint becomes
  `width = length`, `depth = width` of the type (the layout's footprint `width` is the extent along the
  placement's x axis). When the type has no `length`, the footprint stays 1 x 1; when it has a length and no
  width, the depth is half the length. An explicit placement footprint for the vehicle wins.
- The scene uses the footprint for the true size and rotates it by the heading, not by the placement's rotation.
- The footprint of a vehicle enters the layout's hashes as any placement field does. The layout hashes of models
  with vehicles that declare a length change; they are re-pinned once (§8.5). Run fingerprints do not change with
  the size, because the fingerprint does not include the layout.

### 6.2 Waits and routes (M6)

The `agv` state schema gains two nullable map fields.

- `wait`: `{"since": <time>, "node": <id>, "resources": [<ids>], "blockers": [<ids>]}`. Set by a delta of
  `traffic.wait_started` with that event's values, set to null by a delta of `traffic.wait_ended`. Nothing else
  writes it. The blockers are those of the announcement (M7).
- `route`: `{"nodes": [<ids>], "destination": <id>, "reason": <reason>}`. Set by a delta of `agv.routed`. Set to
  null by a delta of the event that ends the travel: the builder finds the single place in the travel executor
  where a travel ends, for every outcome, and attaches the delta to an event already emitted there; if no event
  is emitted for an outcome, the route is cleared by the next `agv.state_changed` of that vehicle. The position
  along the route is not recorded: the viewer finds the vehicle's node or arc in `nodes`.

Both are attributes of the vehicle, kept whether or not anything subscribes, and returned by `AGV.snapshot()`
(M19): the tests compare the snapshot of an observed run with that of a bare run. Today the wait's resources and
the route's node ids are computed only behind `env.wants`. The builder keeps the bare run cheap: the field may
hold the objects the controller already has (the waiting record, the route) and turn them into ids only when a
snapshot or a delta is built.

Both events stay as they are in payload and timing; only their deltas change. (`traffic.wait_stuck` and
`traffic.deadlock` also carry deltas, those of the fleet counters of §6.6; the first draft said they keep having
none, which §6.6 contradicts. See §14.)

Assignment 3 changes when waits are reviewed and reported. This section is written against the events as they
are at `66a5a96`. The builder reads that assignment's rulings first; whatever it changes in when
`traffic.wait_started` and `traffic.wait_ended` are emitted, the rule stays "the field is set by one and cleared
by the other". If that assignment makes the simulation re-announce a wait when its blockers change, `wait` is
rewritten by each announcement with `since` kept, and M7's limit goes away.

Consequences: the semantic digest of every run with a traffic controller that reports waits, or with routed
travels, changes; pinned digests and generated fixtures are re-pinned once (§8.5). The frozen fixtures of
earlier trace versions are not regenerated. The sentence "It changes no state" in traffic design §11.2 is
amended for these three events.

### 6.3 Facility placement (M8)

In the automatic placement, a warehouse, parking area or charging station without an explicit position is placed
from its node bindings instead of being packed in the grid:

- Anchor: the position of its bound node; for a warehouse with several bays, its first input bay (M28).
- Direction: away from the network. It is the opposite of the mean of the unit vectors from the anchor to the
  neighbours of the anchor node; when that mean is shorter than 1e-9, the direction is +y (§14).
- Position: the anchor moved along that direction by half the facility's extent in that direction plus a gap of
  1 m, so that the footprint does not cover the lane.
- A parking area and a charging station are centred on their node instead, with a default footprint of 3 m by
  3 m, the marked area around it (M21). They are not moved: two of them on one node coincide, and the scene
  draws their symbols side by side.
- A warehouse whose raw footprint overlaps the raw footprint of an explicit placement or of a warehouse placed
  before it is moved further along the direction in steps of its own extent until it does not. Nodes, parking
  areas and charging stations are not obstacles for this test. Warehouses are processed in id order.
- A facility with no node binding, and every production kind, keeps the grid.

The rule is deterministic and uses the same number handling as the rest of the automatic placement. §6.5 says
how it reaches the bundle. The layout-only design §5.5 is amended.

The default footprint of a warehouse stays 1 x 1 m. At symbol level it is drawn at the fixed symbol size, so an
undeclared size does not make it invisible.

### 6.4 Capacities (M9)

Constant fields, written once in the initial state and never changed, so they cost nothing per event:

- `parking_area.capacity` (int), `charging_station.slots` (int), `agv.battery_capacity` (float).

They enter the digest as part of the initial state.

### 6.5 The bundle (M20)

The automatic placement is a pure function of the bundle's saved `targets`, and the layout editor re-runs it from
a saved bundle. Its new inputs are therefore saved there:

- a vehicle target may carry `size`: `[length, width]`, present when its type declares a length;
- a warehouse, parking area or charging station target may carry `node_ids`: the ids of the nodes it is bound
  to, in binding order.

The algorithm name is `layered-v2` exactly when at least one target carries one of these fields, and
`layered-v1` otherwise, as a bundle is schema 1.1 exactly when it uses a 1.1 field. `layered-v2` is `layered-v1`
plus §6.1 and §6.3; one implementation serves both. So production-only models and every bundle saved by a
released version keep their name, their output and their three hashes, and stay re-resolvable in the editor.
Models with sized vehicles or node-bound facilities get new layout hashes, re-pinned once (§8.5).

Both readers (Python `layout/bundle.py`, TypeScript `studio/packages/trace/src/layout.ts`) accept both names and
the two optional target fields, in the same task as the writer. The bundle's `schema_version` does not change.

### 6.6 Traffic counters (M18)

The `fleet` state schema gains three integer fields, `waits`, `stuck_waits` and `deadlocks`, starting at 0 and
incremented by a delta of `traffic.wait_started`, `traffic.wait_stuck` and `traffic.deadlock`. A wait and a
stuck wait count for the fleet of their vehicle; a deadlock counts once for the fleet of each vehicle in it. They
are kept without subscribers, like every state field. `TrafficKPIs` is unchanged: it counts after the warm-up,
the counters count from the start.

## 7. Documentation

- `docs/`: the Studio pages describe the map, the sprites with a legend image, the three levels, the nominal lane
  width and how to declare a vehicle's size and a facility's position. The intralogistics pages document
  `AGVType.width`, the new state fields and the placement rule. The migration notes of 0.18.0 list the changed
  fingerprints and the automatic placement.
- `docs/development/studio.md`: the map model, the layers, the level of detail, the screenshot check.
- `CLAUDE.md`: the scene and the state fields, where it describes them.
- The amendment notes named in the header.

## 8. Verification

### 8.1 Map model

Unit tests of the projection, without a GPU: for fixed frames of a fixture trace, the strips with their widths,
the held resources, each vehicle's shown state, heading, load and label, the wait lines, the facility elements
and the selection overlay are asserted as data. Cases: a waiting vehicle; a held corridor; a passing arc; a
vehicle without length; two fleets; no `ReservationController`; a trace without a layout; a production-only
trace; unknown kinds and states; hostile labels.

### 8.2 Screenshots of fixed frames

A browser spec opens a fixture trace, seeks to fixed cursors, sets a fixed camera and canvas size, and compares
the scene canvas with a stored image under a tolerance, with labels and the scale bar's text hidden by a scene
option, because text rendering differs between machines (M25); the labels are asserted as data in §8.1. Frames: the corridor example with a wait, at symbol
level and at true-size level; a selection; the advanced example with a charging station. They run on Linux Chromium in CI, with stored images produced in the Playwright container of the pinned version; Firefox and WebKit run the same steps and assert no error and a non-empty canvas, because pixels are not
promised across browsers (global design C7.1). Separately, each visual task of the plan ends with
renders of the same frames with labels, made on the development machine and shown to the reviewer and to Davide;
no test compares these.

### 8.3 Panel, detail, player, export, editor

- Tests of the Overview panel and of the readable detail from fixed frames: the lines, the order, the filter,
  the caps; no React commit per frame while playing.
- The existing viewer, export, compare and layout-editor specs pass. The export spec gains a frame with the map.
  The offline HTML spec gains a selection.
- After a seek to an instant inside a wait, the map, the panel and the detail show that wait without playing
  through its start: this is the test of goal 6.

### 8.4 Performance

The bench generator of `studio/bench` is rewritten on a declared network (it does not run on this baseline). Two
workloads: 100 vehicles on a lattice of 400 nodes with reservations, and 1,000 vehicles on 50 lanes. Frame p95
stays below 16.7 ms for both; the numbers are recorded. The 6.4 ms of the SP3 report was measured without a
network and is not a baseline for them. If it fails, the plan stops and the fallback of §3 is brought to Davide.

### 8.5 Python

- Tests for each addition of §6: the fields are set and cleared at the right events; a seek inside a wait reads
  it from `Trace.state_at`; the placement rule on the examples and on hand cases (one bay, two bays, a dead end,
  an overlap, no binding); the footprint from the type.
- The observers-never-change-results tests and the random-world monitor stay green.
- Re-pins: each pinned digest, layout hash and generated fixture that moves is re-pinned in the task that moves
  it, with the cause shown to be that task only.
- The overhead gates of the `bench` CI job hold. A bare intralogistics run (no subscriber) is timed before and
  after §6.2 and §6.6 on the corridor example and on a random world; the difference is recorded, and above 2 % it
  is brought to Davide.
- The TypeScript reader's fixtures generated from Python are regenerated in the same task as the fields.

## 9. Order of work

1. Under `studio/` only, on the current base, against a fixture trace: the map model, the floor, the sprites, the
   level of detail, the held tint, the Overview panel, the click detail, the player, the screenshot check, the
   bench. The fixture is a trace of the corridor example recorded on the base, with the fields of §6 added by a
   small script kept with the fixture, so the viewer work does not wait for the Python work.
2. After Assignment 3 of the layout branch, on the commit the coordinator names: §6.1 to §6.6, each with its
   re-pins and, for §6.5, both readers; then the fixture is replaced by a recorded one and the screenshots are reviewed again.
3. Documentation and the amendment notes.

The branch is not pushed and has no pull request of its own; 0.18.0 reaches `main` as one pull request.

## 10. Acceptance

1. A fresh trace of each of the four intralogistics examples opens with every facility at its node, lanes as
   strips, vehicles with heading, state and load, and no element drawn as a bare box.
2. In the corridor example, at an instant reached by a seek into a wait, the waiting vehicle, its blocker and
   the held corridor can be named from the map alone; the panel and the click detail say the same.
3. The three levels hold what §5 says and nothing shown depends on crossed events.
4. The screenshot frames are stored and were reviewed by Davide.
5. The frame budget holds on both bench workloads.
6. The existing Studio specs, the Python suite and the CI gates pass after the re-pins.
7. The documentation and the amendment notes are written.

## 11. Risks

- **Assignment 3 changes the wait events more than expected.** Then §6.2 is revisited with its rulings before
  that task starts; the viewer side depends only on the `wait` field's shape.
- **Recording cost.** Two more deltas on events that already exist; measured by the bench gate, which was close
  to its limit on the layout branch.
- **The placement rule produces an ugly result on some network** (a facility bound to a node in the middle of a
  lattice). The overlap rule keeps it legal, an explicit position fixes it, and the examples are checked by eye.
- **Nominal lane width misleads** where real aisles are much wider than the vehicle. The legend says it is
  nominal; M5 replaces it.
- **Screenshot tests are brittle.** One browser, a tolerance, few frames.
- **Text at 100 vehicles.** The symbol level shows only short labels and the panel carries the words; the bench
  workload is also looked at by eye.

## 12. Left to the builder

- The exact pixel sizes, colours, line widths, tolerance of the screenshot comparison and the file split inside
  the scene package. The colours start from the mockup (blue moving, amber waiting, grey idle, green charging,
  red stranded, brown load) and must keep the state marks legible on the scene's light background.
- The names of the new TypeScript types and of the fixture script.
- The event that carries the route-clearing delta (§6.2).
- Whether the Overview panel is one file or several, and its markup.

## 13. Builder check

A reviewer read the first draft as a builder and checked it against the code at `66a5a96`.

Corrections (the draft contradicted the code):

1. The algorithm name is in all three layout hashes, so renaming it for every model would re-pin every layout
   hash. Now M20, §6.5: the new name only for bundles that use the new inputs.
2. Both readers reject any name but `layered-v1`, and the automatic placement needs its inputs saved in
   `targets`. Now §6.5, §1.5.
3. The export has no camera. Now M22, §5.8.
4. The traffic totals exist only as end-of-run scalars. Now M18, §6.6.
5. `parked` lists slot holders, including vehicles on their way. Now M21, §5.4.
6. The bench generator has no network and does not run on this baseline. Now §8.4.
7. State fields must be kept without subscribers. Now M19, §6.2, §8.5.
8. `graph.arcs` has no `direction` and no disabled arcs. Now §2, §5.3.

Questions, with where they are answered: bundle compatibility (M20); the mockup (header); the platform of the
screenshot baselines (M25, §8.2); the export camera (M22); totals at the cursor (M18); the layout editor (M23);
the open geometry of the placement rule (§6.3, M21); non-placeable kinds (M24); parking semantics (M21).

None was put to Davide before the handover: each is a call of this design, marked in §4 as not his, for him to
check while reading.

## 14. Amendments during execution

Written by the last task of the plan, from the ledger kept while the plan was executed (Tasks 1 to 15). The text
above is corrected where a sentence was wrong (§4 M12, §5.1, §6.2, §6.3) and the rest is recorded here. Each item is a
call made by the controller during execution, which Davide can overturn, unless it says he decided it.

**§5.1 and M12: layers and the goods line.** A selected vehicle's route and the stronger tint of what it holds are
drawn below the vehicles, not above them, because above them the route hid the vehicle ahead. The goods line of M12 is
a curved arrow, because a straight one lay on the corridor, over the route and the wait line. Davide saw the renders
and said the look is fine.

**§5.4.** A vehicle that is moving, or at rest with a route whose destination is known, is labelled
`to <destination>` on the map, and the Overview's count for
vehicles at rest is named "stopped". A registered renderer still draws a kind that the map otherwise hides, orders
and fleets (M24).

**§5.4 and §5.7.** An order that has ended but is still in the state (status `COMPLETED`, `FAILED` or `CANCELLED`) is
not open: it has no goods arrow and is not among the open orders.

**§5.5.** A wait line is drawn only for a vehicle shown as waiting, so a stranded vehicle with a stale wait has none.
Selecting a lane, a node or a corridor tints it.

**§5.6 and §5.7.** The map, the panel and the detail name vehicles and facilities by their labels, and keep ids as the
targets of selection. The detail prints a vehicle's size from its type (the `size` of its layout target, not the
placement footprint, which an explicit footprint can override), its heading only when it is known, and the next node
of its route in brackets.

**Viewer.** The scene legend is at the bottom right of the Scene panel, inside the canvas, because at the bottom left it ran
into the scale bar, which has a light outline like every sprite, and at the top left it covered the dock's tab.

**§6.1.** A type's `length` of 0 or `None` means the size is not declared: no `size` in the target, a 1 m by 1 m
footprint and `layered-v1`, because about twenty existing tests use `length=0.0` for point vehicles and a footprint
must be positive. A `width` of 0 or `None` with a positive length gives half the length. `AGVType.width` is
keyword-only, so that a positional argument after `length` keeps meaning `min_gap`.

**§6.2.** The sentence "`traffic.wait_stuck` and `traffic.deadlock` keep having none" is wrong since §6.6: they carry
the deltas of the fleet counters. The route is cleared by the next `agv.state_changed` in four cases that have no
event of their own to carry the clearing (a retry on a critical battery, the turn to a charger, a give-up, and a
one-node route). When a fleet's `on_low_battery` callback replaces the charge without a state transition, the route
stays recorded until the vehicle's next state change. Assignment 3 of the layout branch did not change when waits are
announced, so a wait is still announced once and M7 stands.

**§6.3.** "When that mean is zero" is "when it is shorter than 1e-9". A warehouse with only output bays anchors on its
first output bay. The automatic grid avoids the footprints of facilities the rule placed (in `layered-v2` only;
`layered-v1` bundles keep their output). The 3 m by 3 m default footprint of a parking area or charging station
applies only where the rule places it; with an explicit position and no footprint the old 1 m by 1 m stays. By these
numbers a warehouse and a charging station on one node overlap by 0.5 m, because nodes and stations are not obstacles
of the overlap test. Inside a lattice the neighbours of a node cancel and the warehouse goes to +y, where it can cover
a lane (seen in the 100-vehicle bench); an explicit position fixes it. Facility positions are not part of
`physical_hash`.

**§6.5.** Both readers refuse a bundle whose algorithm name disagrees with its targets (`layered-v2` with no target
using a new field, or `layered-v1` with one), and a null `size` or `node_ids`.

**§6.6.** The deadlock counter counts once for each distinct fleet among the vehicles of the event, so two vehicles of
one fleet count once, and a vehicle with no fleet counts nowhere. A parking area's capacity and a charging station's
slot count are latched at construction.

**§8.2 and M25.** The screenshot comparison uses `maxDiffPixels: 300` (fewer than one vehicle symbol). Seven Linux
baselines exist: the four of the plan and three more that pin the scene without a map and the sprite row. They were
made with the native linux/arm64 Playwright image, because amd64 emulation crashes Chromium on Apple Silicon. CI runs
on x86_64 and has not been checked against them, so it may need them refreshed
(`studio/browser/README-baselines.md`).

**§8.4.** Davide accepted on 2026-11-25 the frame time at 1,000 vehicles (about 22 ms at the 95th percentile of the
scene's own work, against 16.7 ms) as a known limit for 0.18.0. The 100-vehicle workload meets the budget. The slow
seeks first measured were an artefact of software rendering in the bench, which had no GPU; the bench now runs on a
GPU-backed renderer on macOS and flags software rendering.

**§9.** Stage 1 was developed against JSON frame fixtures and a render harness (`studio/harness`), not against a
patched trace; Stage 2 replaced the hand-added fields by recorded ones.

## Warehouse amendment (2026-12-03)

The [warehouse design](2026-12-02-warehouse-design.md) (W12, W14, W19, W23, W24, §5.8, §5.9, §7) and Task 17 of plan 1
amend this specification: the map draws 0.19.0's generic layer, and the sprites, panel lines and detail of 0.18.0's
warehouses and orders give way to buffers, pallets and missions. The figures are in the Task 17 gates of the [acceptance
record](research/2026-12-02-warehouse-1-acceptance.md). Rulings made during the work are marked; they await Davide's
confirmation unless the text says otherwise.

**§5.4, vehicles: the eight states (W19).** The first row of this table that applies decides the shown state; the 0.18.0
names keep their rows for older recordings.

| Shown state | Recorded condition | Colour | Mark |
|---|---|---|---|
| stranded | `STRANDED` (recordings made before 0.19.0) | red | cross |
| waiting for traffic | `wait` not null | amber | pause bars and a dashed ring |
| moving | `motion` not null | blue | none |
| working | `SERVICE` (`WAITING_LOAD` or `WAITING_UNLOAD` before 0.19.0) | blue | a small square at the nose |
| idle | `IDLE` | grey | none |
| charging | `CHARGING` | green | bolt |
| at rest | `UNLOADED_TRAVEL`, `LOADED_TRAVEL`, `TRAFFIC_WAIT`, `OPERATIONAL_WAIT`, `CHARGING_WAIT` (`TRAVELING_*` before 0.19.0) | blue | none |

A vehicle whose `pallet` is set (before 0.19.0, whose `load` is not empty) carries the load mark. Its goal is the holder
of its mission's origin before the pick-up (mission states `confirmed`, `unloaded_travel`, `picking_up`) and of its
destination after it (`loaded_travel`, `dropping_off`, `leaving`), else the facility of its route's last node. The
`<what>` of its label is `to <goal>` for a vehicle that moves or is at rest with a goal, else the first that applies:
`stranded`; `waiting <n> s for <first blocker>`; `charging`; `picking up`, `dropping off` or `leaving` from its
mission's state in `SERVICE` (`in service` without a mission; `loading` and `unloading` before 0.19.0); `moving`;
`waiting for service` (`OPERATIONAL_WAIT`); `waiting to charge` (`CHARGING_WAIT`); `stopped`; `idle`; the recorded state
in lower case.

- **§5.4, the buffer in place of the warehouse (W23, design §7).** A buffer is drawn as a small footprint: a box with a
  bar that rises from its lower edge in proportion to its fill, its name above and `<occupied> / <capacity>` below,
  counted from the positions `"<id>/<n>"` of its recorded `pallets`. The box is 20 px at symbol level and its footprint
  at true size (1 m by 1 m unless declared). A white bay square is drawn on the node it is bound to, and the box is
  moved 4 px clear of it. Several buffers on one node, which is normal (a source and a sink share a bay), stand in a row
  away from the node in natural id order, 2 px apart, with their texts beyond the end of the row. The warehouse's shelf
  pattern, its stock line and its badge of waiting orders are gone. A buffer is placed by the layout beside its node
  (the layout-only design's warehouse amendment). Racks, staging areas and docks stay reserved for plan 5; stands and
  production lines are added there too (done: see [the Warehouse Studio amendment](#warehouse-studio-amendment-2026-12-05)).
- **§5.5, §5.7 and M12: missions in place of orders (W12, W14).** A mission is a field of its vehicle, not an entity, so
  the goods line belongs to a selected vehicle with a mission: a curved arrow from the buffer of the origin position to
  the buffer of the destination position, with both ends outside the drawn boxes by `FLOW_GAP_PX` and the tip on the
  destination's box (fix round 1 of Task 17). There is no order to select. The vehicle's detail gives its pallet or
  "Empty" and its mission (id, state, origin, destination, the two holders as links); a buffer's detail gives its
  pallets out of its capacity by SKU, its node, the vehicles at it and the missions from and to it. The order detail is
  removed. A selected buffer still relates the vehicles bound for its node (relating them by mission is plan 5; done, see [the Warehouse Studio amendment](#warehouse-studio-amendment-2026-12-05)).
- **§5.6, the Overview.** A vehicle line names what it carries (`loaded <pallet id>` or `empty`) and its goal, for
  example `AGV-1 · loaded pallet-0 → East-In · stopped`. **Goods** counts the missions under way by mission state and
  lists no line per mission (the vehicle's line names its pallet and goal); with none it says "No missions under way".
  Transport requests that no vehicle has taken are not shown (left for Davide by the review of Task 17, Minor 2).
  **Facilities** gives `<label> · <occupied> / <capacity>` and the pallets of each SKU for a buffer. **Traffic** reads
  the counters of the `fleet` entities, which since 0.19.0 have a state of their own (`waits`, `stuck_waits`,
  `deadlocks`; no `pending`).
- **M24 and §5.9: recordings made by 0.18.0 (controller ruling on Review Focus 3 of plan 1c).** On a map, a `warehouse`
  or `order` entity is neither drawn nor picked (with `fleet` and `coordinator`, the kinds that have no place on the
  floor); any other kind the map does not know keeps its plain glyph. On a trace without a network every glyph is drawn
  as before, the coordinator's included. Studio's reader keeps `warehouse` among its bound kinds, so such a trace opens
  and its network, vehicles, parking areas and charging stations are drawn; the frozen frame
  `studio/fixtures/frozen/corridor-wait-0.18.0.json` pins it. The fixtures of `studio/fixtures/map` are recorded from
  the migrated examples; the baselines `corridor-symbol`, `corridor-select-agv`, `advanced-symbol`, `sprites-symbol` and
  `no-layout` were regenerated.
- **§8.4, the bench on the new layer.** The workloads of `studio/bench/glyphs.py` are rewritten on `Buffer`, `Fleet` and
  `Coordinator`: `fleet100` is 100 vehicles on a 20 x 20 `Lattice` under `ReservationController`, carrying between 12
  sites that are each a source and a sink buffer on one node, with `NearestIdle` dispatch; `lanes1000` is 1,000 vehicles
  on 50 `Lanes` under free flow, one fleet of 20 per lane under one coordinator, with a source and a sink at each end.
  Measured at Task 17 (ANGLE Metal, three runs each): `fleet100` scene p95 4.3 to 4.4 ms, `lanes1000` 19.9 to 23.9 ms,
  against 4.2 and 22.1 ms for the 0.18.0 workloads of the same names, whose recordings differ. The 1,000-vehicle
  workload stays above the 16.7 ms budget, the known limit Davide accepted for 0.18.0 (§14, §8.4).

## Warehouse components amendment (2026-12-05)

The [warehouse design](2026-12-02-warehouse-design.md) (W24, W36, §5.2, §5.9, §7) and plan 2 of its work amend this
specification. Plan 2 changes no drawing: it makes the recorded state and the layout that plan 5 draws from. The
[acceptance record](research/2026-12-02-warehouse-2-acceptance.md) holds the evidence.

- **The reader of schema 1.2 (§5.9).** `studio/packages/trace` opens a bundle of version 1.2 (`VERSIONS` gains it) and
  knows `layered-v3`, `KINDS_1_2`, `OUTLINED_KINDS` and the bound kinds `stand`, `rack`, `staging_area`, `dock` and
  `production_line`; it validates a target's `outline` and `node_ids`, and the consistency of version, algorithm name and
  targets, as the Python reader does. The saved file layer and code patches of a bundle still accept 1.0 and 1.1 only,
  because a layout file is never 1.2. `studio/packages/scene` lists `truck` among the kinds that are never picked
  (`UNPLACEABLE`).
- **What the map draws (§5.4).** Plan 5 draws them: see [the Warehouse Studio amendment](#warehouse-studio-amendment-2026-12-05). At the time of plan 2 the reserved shapes of the map (a rack, a staging area, a dock) were not drawn yet, and
  nor is a stand: a recording with one opens, and the element is drawn with the plain glyph of a kind the map does not
  know, at the place the layout gave it (`studio/packages/scene/src/index.ts`, where the sprites of the map model are
  separated from the other glyphs). A truck has no place on the floor and is not drawn. The Overview's untaken requests
  are as the 2026-12-03 amendment says.
- **The recorded state plan 5 draws from (Tasks 23 to 25 and 28).** The state of each holder of positions is the buffer's
  (`pallets`, `skus`, `reserved`, `exits`, `capacity`, each holding only the positions concerned), written in the initial
  state and changed by the pallet and position events. A rack adds `serving` (position id to vehicle id, set by
  `service.started`, cleared by `service.ended`) and the constants `levels`, `sides`, `verticals`, `places_per_span`,
  `bay_width`, `depth` and `aisle_width`; a staging area the constants `rows`, `columns`, `drop_off` and `pick_up`; a truck
  `dock`, `capacity` and `inside` (the vehicle inside, or null); a dock `truck` (set by `truck.arrived`, cleared by
  `truck.departed`), `length` and `width`. The zone of each row is an ordinary `zone` entity of the traffic controller
  (`reserved_by`, `orientation`). No event writes a constant. A reader of a trace sees `levels` and `sides` as arrays.
- **Fixtures.** `studio/fixtures/map/components.json` is the frame of the components example
  (`examples/intralogistics_components.py`) at 1,340 s, and `tests/fixtures/traces/generated/example_components.simtrace`
  its recording, in chunks of 2,000 events, with the expected values beside it; `studio/packages/scene/test/components.test.ts`
  pins that the map projects the frame, draws no sprite for a new kind and leaves the rest of the frame as it was without them.

## Warehouse Studio amendment (2026-12-05)

The [warehouse design](2026-12-02-warehouse-design.md) (§7) and its plan 5 ([plan](../plans/2026-12-02-warehouse-5-studio.md),
[acceptance record](research/2026-12-02-warehouse-5-acceptance.md)) amend this specification: the map draws the
warehouse kinds that §5.4 reserved, and the two warehouse amendments above, which left them for plan 5, give way to it.
This section replaces the paragraph "Reserved for 0.19.0" of §5.4 and the first non-goal of §1.3. P1, P2, P5 and P11
await the maintainer's ruling; the others are plan 5's own decisions, listed in the plan.

**What the map draws.** A rack, a staging area and a dock are drawn at their footprint at both levels of detail
(P2), a stand and a production line as small footprints, and a truck only inside its dock.

- **Rack.** Bands on each side of its aisles that have slots, with cross bars at the boundaries of verticals (thicker at
  a span boundary), its name above and `<occupied> / <capacity>` below. The fill is per vertical, over all its levels and
  sides (P4). At true size each slot is a stripe of its vertical's cell, level 0 by the aisle.
- **Staging area.** A dotted outline with one cell on each position; at symbol level, when a cell would be narrower
  than 3 px, a bar along the lower edge.
- **Dock.** A bracket of three sides open toward its node, with its truck drawn inside it as a bed with a load bar.
- **Stand and production line.** A stand is a small square, filled for a pallet, outlined when reserved. A line is a
  small rectangle with three roller lines and a mark (producing, awaiting pickup, free). A line's stand is drawn as the
  line's output square on its first node (P11).
- **Pallets** are drawn only as the fill of a position and the mark on a vehicle, in one colour that nothing else uses.
- **The Overview and the detail.** One line for each facility kind and a readable description of a rack, staging area,
  dock, truck, stand and line; a selection relates the vehicles whose mission starts or ends at one of a holder's
  positions. A pallet and a mission are not entities and cannot be selected (W14); a truck and a line's stand can.

**Decisions P1 to P11.**

| Id | Decision | State |
|----|----------|-------|
| P1 | The rack's recorded state holds the constants `bay_width`, `depth` and `aisle_width`, so that its bands can be drawn to scale; a rack without them is drawn as its outline. Built by plan 2, Task 24. | built; awaiting the maintainer's ruling |
| P2 | Outlined kinds are drawn at their true footprint at both levels, each side at least 8 px, inner cells merged to at least 3 px at symbol level; the small kinds keep M21. | built; awaiting the maintainer's ruling |
| P3 | The fill of a holder is derived from its maps once per change and cached by entity id while the map objects are the same; sound because the delta reader never edits a map in place; a seek or a chunk boundary recomputes. | built |
| P4 | Per-vertical fill is occupied slots over the slots of the vertical, over all its levels and sides; at true size each slot is drawn on its own. | built |
| P5 | A buffer is drawn as a small footprint, not with the warehouse's symbol. Built by plan 1, Task 17. | built; awaiting the maintainer's ruling |
| P6 | The SKU of a carried pallet is not recorded; the panel and the detail name the pallet id. Recording it is left to the maintainer. | built (a known limit) |
| P7 | The eight vehicle states of W19 are shown by the table of the 2026-12-03 amendment. Built by plan 1, Task 17. | built |
| P8 | A truck is selectable and drawn inside its dock; it has no placement of its own. | built |
| P9 | The static layer holds the frames of the outlined kinds; its signature gains `staticGeneration`, so it costs the same for 2,000 slots as for none. | built |
| P10 | The new kinds have their own hand-built fixture, `warehouse-sprites`; the `sprites` fixture and its image are unchanged. | built |
| P11 | A line's stand is drawn as the line's output square and is not an item of its own; a stand that no line names is a stand. | built; awaiting the maintainer's ruling |

**Bench (§8.4).** `plant100`, recorded for 1,800 s (four racks of 2,000 slots in all, four staging areas, four docks,
eight stands (line outputs), 100 vehicles on an `Explicit` network under `ReservationController`), on an Apple M4 Pro with ANGLE on
Metal: scene p95 5.8 to 5.9 ms in three runs, against the budget of 16.7 ms. `fleet100` in the same runs: 4.5 to 4.7 ms.
The first seeks into `plant100` are slower than those of `fleet100` in decoding and reconstructing, not in drawing.

**Stored images (§8.2).** Four are added to the seven of the Studio map: `warehouse-symbol`, `warehouse-true-rack`,
`warehouse-select-vehicle` and `components-fit`, so eleven canvases are compared on Linux Chromium. The seven earlier
images are unchanged. All were made on linux/arm64 and the continuous integration runs on x86_64, which is unverified.

**The plant frame (stage 7b, 2026-12-07).** After the rebase onto plan 3, the `plant` fixture records the reference plant
(`examples/plant_warehouse.py`, SR-01) at 1,912 s, with its line awaiting pick-up, a truck loading, the rack and both
staging areas holding pallets; `plant-fit` is a twelfth compared canvas. The plant's rack places the verticals of a span
0.9 m apart and pads its ends with a bay of 1.2 m, so a cell is a bay centred on its aisle node cut at the midpoint to a
closer neighbour (equal to the earlier rule for racks whose verticals are a bay apart). Design §10, "Studio shows the
plant", is met.
