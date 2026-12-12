# Studio: local execution and recorded simulations

Studio opens a `.simtrace` recording without running the model. Install the optional
server dependencies and open a recording:

```bash
pip install 'simulatte[studio]'
simulatte view run.simtrace
# Equivalent: python -m simulatte view run.simtrace
```

The command binds only to `127.0.0.1`, selects an unused port and opens your browser.
Use `--port 8765` for a fixed port or `--no-browser` to print a one-use access link.
Keep that link private. In an interactive terminal, enter `link` to create a fresh
link if browser launch failed or another tab needs access. Reloading the original
tab works; copying its token-free address to a new tab does not grant trace access.
Ctrl-C stops the server. A recording changed on disk must be reopened.

The read-only viewer is available starting with 0.15. Local model execution,
parameter/layout editing and live playback are available starting with 0.16.
Experiments, statistical comparisons, replays, side-by-side playback and remote
workers are available starting with 0.17. See the acceptance report for
platform-specific verification evidence.

## Make a recording

Record a model with `TraceRecorder` as described in
[events and traces](../guides/events-and-traces.md). Full recordings include entity
state, domain events, inspect-only observer events and recorded KPIs. KPI-only
recordings provide charts/results but no entity animation. Both retain the resolved
layout, which every model has.

The repository includes two small examples:

```bash
uv run python examples/studio_recording.py shop.simtrace --model shop
uv run python examples/studio_recording.py fleet.simtrace --model fleet
uv run --extra studio simulatte view fleet.simtrace
```

## Navigate and inspect

The scene uses recorded equipment placements, transport lanes and motion. A recording written
by an earlier version has no layout; its static entities use a labelled viewer fallback layout. Unlocated entities appear
in an unplaced tray; invalid or approximate motion is identified. Decorative
transfer trails are not job positions. Pan by dragging; use Fit, zoom or Focus
selected to navigate. The entity list provides selection without canvas picking.

From 0.18 a recording of an intralogistics model is drawn as a map: the floor to scale with a scale bar,
a sprite for each kind of element, the floor held by traffic and the vehicles that wait. The **Overview**
panel, docked with the Inspector, lists the vehicles by fleet, the missions under way and the open transport requests, a plant's yard and open orders,
the traffic counters and the facilities, one line each. Selecting an element shows a readable description in the Inspector, with the
raw recorded fields below it. See [the Studio map](../guides/studio-map.md) for how to read the map, what
older recordings show, and how to give vehicles sizes and facilities positions.

Play and the slider use continuous simulation time. Previous/Next event inspect
exact `(time, sequence)` positions, including distinct events at the same time.
Preparation history is separate. Non-finite event times remain inspectable but do
not enter playback arithmetic. Hidden tabs pause advancement without catching up
on return. Space toggles playback outside text controls and export dialogs.

The inspector shows paged fields and nested values, plus historical state for a
selected retired entity. Events can be filtered by time, type, changed entity or
payload text. “Changed entity” means a delta target, not every entity mentioned in
an arbitrary payload. Older recordings may contain domain-event history only.

Add up to eight recorded KPI series. Metadata shows units and declared display
rules. Exact-event values never look ahead. Continuous linear interpolation is
labelled; missing values follow the declared gap/hold rule. Older traces assume
previous-sample interpolation with gaps. End-of-run results remain separate from
playback values. Studio does not recalculate simulation KPIs.

Panels can be resized and docked. Reset panels restores the default arrangement;
only panel preferences are stored locally. Present hides inspectors and charts.
Trace data is never saved as a viewer preference.

## Share a recording

**Export HTML** creates a standalone read-only player that opens from `file://`
without a server or network. It contains the complete original recording,
including labels, payloads and metadata. Review that content before sharing.
Studio warns at 25 MiB of trace data and refuses traces above 100 MiB or an HTML
file above 150 MiB. Use local viewing or a video for larger recordings.

**Export video / PNG** renders a separate, fitted scene without moving the viewer.
Choose a finite interval, simulation units per second, 24/30/60 fps, background,
time overlay and even dimensions up to 3840 × 2160. Default resolution is 1920 ×
1080. MP4 requires H.264 encoding; WebM probes VP9 then VP8. If the selected codec
is unavailable, the error offers another format. PNG requires no video encoder.
Codec support depends on browser, platform and resolution.

Exports include the exact end state held for one frame. The frame count is
`ceil((end-start)*fps/rate)+1`, so a zero-length interval produces one frame.
Video is limited to 100,000 frames; PNG archives to 10,000. PNG ZIP64 archives
contain numbered images and `timing.json` with the same timing formula. Large
exports stream to disk instead of accumulating the whole output in memory.

Where available, the browser asks for a destination file. Otherwise Studio stages
the output in origin-private browser storage and offers **Download** and **Remove
temporary copy**. Keep the dialog open until the download finishes, then remove
the temporary copy. Closing the dialog also attempts removal. Cancellation stops
the export and removes owned staging files; an interrupted user-chosen file may
remain incomplete. Storage/cleanup errors are shown explicitly.

Temporary storage belongs to the exact `127.0.0.1:port` origin. A crash can leave
files behind. Studio offers removal of abandoned copies on that same origin,
without deleting an active export in another tab. A new random port cannot clean
the old origin; use browser site-data settings to remove it. Another service later
using that origin could access residual files. With neither supported disk API,
only PNG has a bounded, 64 MiB in-memory fallback.

Chromium and Playwright WebKit have exercised OPFS exports and offline playback;
Firefox has been exercised on Linux; WebM is its verified interoperable video
alternative (its H.264 encoder metadata produced FFmpeg parser warnings). Actual
Safari has passed manual export and offline-player checks. These results do not
promise every codec on every operating system.

## Development and verification

Use Node.js 24 and the pnpm version declared in `studio/package.json`:

```bash
pnpm --dir studio install --frozen-lockfile
pnpm --dir studio dev
```

Open the printed loopback address and choose a local recording. The fixture
`tests/fixtures/traces/viewer/viewer.simtrace` contains observer events,
duplicate-time samples, missing data and entity retirement.

```bash
pnpm --dir studio typecheck
pnpm --dir studio test
pnpm --dir studio build
pnpm --dir studio exec playwright install chromium firefox webkit
pnpm --dir studio test:browser
uv run python studio/scripts/package_assets.py
uv build
```

Editable Python installs need no frontend build for simulation use. The view
command reports missing/stale assets with the build command. Release wheels and
sdists include hashed assets, the player and dependency notices; the build hook
rejects stale inputs. Building a wheel from an sdist needs no Node or frontend
network access. See the repository’s `CONTRIBUTING.md` for the contribution workflow.

| Package | Responsibility |
| --- | --- |
| `packages/trace` | Binary reader, range sources, event/sample queries and replay |
| `packages/playback` | Prepared frames, clock and KPI eligibility |
| `packages/scene` | Recorded motion, projection, the map model, Pixi rendering, camera and the readable detail |
| `packages/export` | Manual export schedule, streamed media and offline HTML |
| `apps/viewer` | React shell, docked panels (including the Overview panel) and imperative chart/inspector adapters |
| `apps/player` | Bundled offline player |

Production browser checks enforce a restrictive content security policy and test
saved HTML with networking disabled. The acceptance evidence in `specs/research/`
records measured workloads, limits and outstanding platform checks.

## The map (0.18)

This section is for contributors to `studio/packages/scene` and the viewer. The design is in
`specs/2026-11-25-studio-map-design.md` and the acceptance record, with the measurements, in
`specs/research/2026-11-25-studio-map-acceptance.md`.

### The map model

`Scene` keeps its public class. Its `Projector.project(frame)` returns the projection it always returned and,
for a recording with a transport network, a `MapModel` (`scene.map`, built in `src/map/`). The model is a pure
function of the frame: it reads recorded state fields by name and never reduces events, so a frame reached by a
seek gives the same model as one reached by playing. It holds the floor strips, the nodes, the vehicles, the
facilities, the wait lines, the open and closed orders, the zones and the traffic summary. Its pieces, one file
each: `floor.ts` (strips, lane width, the level-of-detail threshold), `vehicles.ts` (shown state, heading,
load, wait, route, what the vehicle is doing), `facilities.ts` (bays, stock, badge), `shipping.ts` (a plant's yard and
open orders from its coordinator, W100, and the naming of an order for a dock or an area), `overlay.ts` (what a
selection highlights), `overview.ts` (the lines of the Overview panel), `describe.ts` (the lines of the click
detail) and `model.ts` (the types and the shared helpers). The Overview panel's DOM is
`apps/viewer/src/overview-panel.ts`; the detail is written by `renderDetail` in `map/detail-view.ts`. The panel and
the detail are built from the model, not from the scene, so the map, the panel and the detail cannot disagree.
Every displayed name goes through `nameOf`, and every figure that two views show (the seconds of a wait, a
buffer's fill, a vehicle's position on its route) is computed once in the model.

A trace without a layout, and a layout without a network, have no map model: the scene draws the glyphs it drew
before the map, with the scale bar added when there is a layout. The layout editor builds its own projection with
no map model and so keeps those glyphs. Missions are fields of their vehicles and appear in the panel as counts by state; fleets and coordinators are not drawn on a map, unless a renderer is registered for their kind.

### Layers and the level of detail

`draw/` has one drawing function per kind (`floor.ts`, `node.ts`, `vehicle.ts`, `facility.ts`, `traffic.ts`,
`overlay.ts`, `scale-bar.ts`), the picking in `pick.ts` and every colour and pixel size in `palette.ts` and
`map/model.ts` (`SYMBOL_PX`). Layers, bottom to top: grid, floor strips, held tint with the stronger tint of a
selection, facilities and their bay lines, ports, nodes, the selected vehicle's route, other glyphs and vehicles,
wait lines, the selection overlay (the selected vehicle's thicker wait line, its mission's arrow), labels, the scale
bar and the decorative trails. The route and the stronger tint are below the vehicles so that a route does not
hide the vehicle ahead. The grid and the floor strips are drawn
into one graphics object that is redrawn only when its signature changes (the camera, the canvas size, the level
of detail or the strips); everything above is redrawn each frame. `registerRenderer` still overrides the drawing
of a kind, and `Scene.labels = false` hides all text, which the screenshot comparison uses.

One number, the zoom in pixels per metre, selects the level: `detailAt(model, scale)` is `"true"` at or above
`model.threshold`, the zoom at which the longest vehicle's footprint is as long as the fixed symbol (22 px),
and `"symbol"` below it. At symbol level vehicles and facilities are symbols of fixed pixel size centred on
their true position, nodes are hidden unless selected and a lane is at least 10 px wide. Symbols that share a
position are fanned out by a pixel offset in natural id order.

### Label placement

Facility names, facility counts and node ids are placed by `placeLabels` in `draw/labels.ts`, a pure function in
pixels with no dependency on Pixi: requests in priority order, each with candidate anchors (or a place beside a label
placed before it), an owner id and a width from a `measure(content, bold, size)` function; obstacles are rectangles
with an owner. A request takes its first candidate that overlaps no placed label and, unless it ignores obstacles, no
obstacle of another owner and none that holds its `inside` point more than `INSIDE_PX` (1 px) inside its edges;
otherwise it is hidden, or shown at its first candidate when forced. `placeLabels` places into a `LabelField`, the
obstacles and the labels placed so far; a field may lie over a `base` field that its requests avoid too and that it
never changes, and `add` puts obstacles into a field after its labels are placed. `draw/map-labels.ts`
(`mapLabels`) builds the requests and obstacles of the whole map in pixels from the world's origin at the current
scale, so the result does not depend on where the camera looks: the candidates come from `facilityLabels` through
`facilityLabelCandidates`, the obstacles are each facility's box (grown by the selection outline when it carries one),
its bay squares and a line's output square, and the order and the exceptions are those of the guide (the selected
node's id and the selected facility's name are forced; node ids ignore obstacles; facilities drawn as plain glyphs keep
their unplaced labels). The scene keeps the result, and its field, in a `MapLabelCache` while the scale, the level of
detail, the selection and its outlined set
(the selected facility and its related vehicles), `staticGeneration`, the
number of labelled nodes and every facility's label, count and box are unchanged, and draws only the texts on the
canvas (`onCanvas`). In the scene `measure` is Pixi's `CanvasTextMetrics.measureText`, cached by weight, size and
content; tests pass `estimateWidth`. Collisions are looked up in a hashed grid of 64 px cells; a rectangle that covers
more than 64 cells (a long rack at a high zoom) is kept in a list that every query scans. Placing a whole map at true
size, measured in Node on bigboss with the cache cold (boxes included, median of 15): 0.4 to 0.7 ms for `plant100`
(554 nodes), 0.8 to 0.9 ms for `lanes1000` (100 nodes, 200 buffers) and 1.8 to 2.0 ms for the world of
`benchmarks/large_fleet.py` (2,562 nodes), at 30 and 120 px/m.

Vehicle labels are placed on every frame by `vehicleLabels`, after the map's texts: the cache's field gets the marks
of parking areas and charging stations (`markObstacles`) once its texts are placed, and each frame places the labels
in a fresh field over a read-only view of it (`MapLabelCache.field` answers `blocks` only), so a vehicle label never
moves or hides a facility text or node id and the cached placement is not touched. The vehicles labelled are those
within 480 by 220 px of the canvas (wider than the 200 by 100 px within which vehicles are drawn, since a label beside
its vehicle reaches about 250 px further), and only the labels on the canvas are drawn. The order is the selected
vehicle, then the others in model order (natural id order). A vehicle's candidates are its old place (below the
symbol, 1 px past its reach; above the vehicle at true size, 2 px past it), the other side, then right and left of it
on its line; its obstacles are every text placed before it (facility names and counts, node ids, vehicle labels), the
facilities' obstacles and marks, and the vehicles' bodies (each body's axis-aligned box, not a waiting vehicle's ring);
its `inside` point is its centre, so it may cover what it stands in (a rack whose aisle it is in, a staging area, a
dock it is inside, a parking area), but a vehicle on a box's edge, as at a dock's mouth, stands outside it.

Two rules keep the labels steady and off texts. Hysteresis: the scene keeps the candidate each vehicle's label took
on the last frame (`VehicleText.candidate`, by vehicle id, only the vehicles labelled on that frame) and passes it as
`held`; a request's `prefer` candidate is tried first and kept while it is free, else the candidates go in order. The
memory is dropped when the level of detail changes (the places above and below swap order) and kept across a change
of scale and across a seek, so the same instant can show a label on another side after a seek than when played up to,
and an export, which builds its own scene and starts with no memory, can differ from the viewer by a label's side.
`vehicleLabels` stays pure. No fit: every vehicle label is forced with `clearOfLabels`, so with no free place it
takes a candidate that meets no placed label (the held one first, then in order), over a footprint, a mark or a body,
and only when every candidate meets a label its held candidate, else its first; hiding it would make it blink as
vehicles pass one another, and its text has no other place on the map. Labels still change side as a vehicle moves,
whenever the held place stops being free. Sweeping one vehicle 900 px along x, one pixel a frame, with
`estimateWidth`, on six chosen strips (fitted: the plant's `A-1` and `C-1`, the components' `C-2`; at 30 px/m: the
plant's `A-1`, the components' `C-2` and `A-1`), the label changed place 39 times without memory and 22 with it (24 to
14 on the fitted three, the test's bound, and 15 to 8 at 30 px/m, measured again after the fit of a plant began to
widen its margin for the yard's text and a dock's count to name its order), and stays shorter than 16 px fell from 8
to 1 (9 to 1 before). These are not worst cases:
a wider sweep by the reviewer, before the held place was also preferred in the fallbacks, counted 139 changes
without memory and 119 with it on the components at 30 px/m.
Placing the labels of 100 vehicles, measured in Node on bigboss (`estimateWidth` behind a cache, four
frames of each recording in turn, median of 50 after 10 warm-up, all vehicles placed, 1-minute load 1.13 to 1.16):
0.14 to 0.18 ms for `plant100` and `fleet100` at 8, 30 and 120 px/m, and 1.2 to 1.7 ms for the 1,000 vehicles of
`lanes1000`.

The placement is a drawing concern: `MapModel` does not change. `test/label-placer.test.ts` checks the rule as data,
the field over a base, the `inside` point, `clearOfLabels` and `prefer`, and the grid against a scan of every pair;
`test/map-labels.test.ts` checks the fixtures at the harness's views, the obstacles of a facility, that a sweep of pans
changes no text's place, the vehicle labels on the plant, the components and the warehouse row, and the sweep of a
moving vehicle with and without memory. `draw/fit.ts` holds the fit of
`Scene.fit`, which those tests share; on a map with a yard it widens the margin on the yard's side to what the yard's
text reaches past the docks' closed end (`yardReach` in `draw/map-labels.ts`). The text is `yardReserve`, the widest
the yard shows for up to 99 trucks (`yard · 99 trucks · 99 late`), measured by `estimateWidth` and never
with the host's fonts, so the fitted camera is the same on every host and a seek from the fit's frame cuts no yard text,
except on a canvas under about 487 pixels wide (the widened margin is at most half the canvas) and with 100 or more
trucks waiting.

### The per-layout cache

What depends only on the layout (the strips with their widths, the nodes, the lane width, the threshold, and the
index from a facility to the nodes it is bound to) is computed once per layout object and held in a `StaticMap`
by the `Projector`. A frame's own state (held floor, vehicles, orders, waits) is never in it. The cache is
checked by a cheap comparison of the node positions and the count of placed graph nodes, and is dropped when the
frame carries another layout object, so a layout must not be mutated in place. Without it the projection of the
1,000-vehicle workload took 19 ms at the 95th percentile and with it about 9 ms.

### The render harness

`studio/harness` draws one fixture frame with the scene at a fixed size (1200 by 500 px). The fixtures are the
JSON files in `studio/fixtures/map`, each the parts of a prepared frame that come from a recording
(`time`, `cursor`, `state`, `initialState`, `layout`). They are produced by
`tests/fixtures/traces/generate_map_frames.py`, which records the intralogistics examples and fails if an example no
longer gives the facts the tests rely on; `tests/core/test_map_frame_fixtures.py` regenerates them and compares them
with the stored files, floats within 1e-12. Only `sprites` is built by hand (one of every sprite, including
hostile labels). `two-fleets` is the recorded corridor frame with one field edited (AGV-3 moved to a second fleet),
and `bare-layout` is a recorded corridor frame with the fields of this version stripped, standing for an older
recording.

`node studio/harness/render.mjs <out-dir>` builds the harness, serves it and writes one PNG for each shot, at
device scale 2 and with labels, plus `mockup.png`. The output directory must be outside `studio/`; the script
refuses a path inside it. Use it to look at a change: the screenshot comparison below does not judge the look.
The page also takes query parameters (`frame`, `scale`, `x`, `y`, `select`, `labels`, `panel=1`, `detail=<id>`,
`then=<fixture>`) for a browser test or a one-off look.

### The screenshot comparison

`studio/browser/map.spec.ts` opens the harness for thirteen shots with labels hidden (the corridor at symbol level
and at true size, a selection, the advanced example, a recording without a layout, a production model, the
sprite row, and for the warehouse kinds the hand-built row at symbol level, a rack at true size, a selected
vehicle, the components example, the reference plant, and the plant's yard and dock at true size,
`plant-yard-true`). Every browser checks that the canvas holds at least 20 pixels of each palette colour the shot
must show. On Chromium on Linux the canvas is also compared with a stored image in
`studio/browser/map.spec.ts-snapshots/`, with `maxDiffPixels: 300`, which is fewer than one vehicle symbol, so a
missing sprite fails and antialiasing does not. When the stored image is absent the comparison is skipped with a
message. Firefox and WebKit assert the palette check and no page error only, because pixels are not promised across
browsers.

The images were made in the Playwright container of the pinned version, on the native linux/arm64 image,
because amd64 emulation crashes Chromium on Apple Silicon. CI runs on x86_64 and has not been verified against
them, so the first CI run may find differences in antialiasing and need them refreshed (from the CI run's
`playwright-results` artifact, which the `trace-ts` job uploads from `studio/test-results` when a step fails: each
failed shot's actual, expected and diff images). To regenerate the baselines, and for the container recipe, the files to commit and
what to do when CI differs, see `studio/browser/README-baselines.md`.

### The bench

`studio/bench` measures the open time, the seeks and the frame time of the scene on recorded workloads. The
map workloads are `fleet100` (100 vehicles on a 20 by 20 lattice under `ReservationController`) and
`lanes1000` (1,000 vehicles on 50 lanes), generated by `studio/bench/glyphs.py`. The budget is a scene p95 below
16.7 ms. Run it in a browser with a GPU-backed WebGL renderer: without one, headless Chromium uses a software
renderer that reads each frame back on the main thread, and that wait lands in the next seek, so the seek
figures are about ten times too high. On macOS `run.mjs` launches Chromium with the flags for the Metal renderer
and every result reports `webglRenderer` and `softwareRendered`; do not report the seek or frame figures of a
run with `softwareRendered` true. See `studio/bench/README.md` for the commands and the page options.

## The map (0.19)

0.19.0 draws the warehouse kinds on the map: racks, staging areas, docks (with their trucks), stands and production
lines. The design is in the amendment at the end of `specs/2026-11-25-studio-map-design.md`, and the evidence in
`specs/research/2026-12-02-warehouse-5-acceptance.md`. What a reader sees is in [the Studio map](../guides/studio-map.md).

### Holders in the map model

`map/holders.ts` reads the recorded state of each kind into a shape on its facility item (`RackShape`,
`StagingShape`, `DockShape`, `LineShape`; a truck is the dock's `shape.truck`, and the pallet on a line's stand the line's
`shape.output`).
A part is not an item of its own. `MapModel.parts` holds the stands of lines; the truck of a dock is the dock's
`shape.truck`, and its plain glyph is skipped by `UNPLACEABLE` (`draw/pick.ts`). The scene and `pickMap` skip the glyphs
of both, and the selection resolves them to their owner (`ownerOf`). The layout-only part of a shape (the aisle points
of a rack and the cells of a staging area, with their constants) belongs to the `StaticMap`, built once per layout
object; the recorded state of a frame never enters it. The bands of a rack are computed when it is drawn
(`rackLocal` in `draw/holders.ts`). A rack whose state lacks `bay_width`, `depth` or
`aisle_width` (P1) has no bands and is drawn as its outline.

### The fill cache

The fill of a holder (`map/fill.ts`: occupied, reserved and leaving positions, by SKU, and for a rack by vertical)
is computed from its `pallets`, `reserved`, `exits`, `skus` and `capacity` by `HolderFills`, which the `Projector`
holds and which keeps one entry for each entity id (P3). An entry is valid while those maps are the same objects it
was computed from. This is sound because the trace's delta reader (`trace/src/deltas.ts`) replaces a map on every
change and never edits one in place, and the incremental replay (`Replay.advance`) keeps untouched entities by
reference, so a holder that did not change keeps its objects and its fill. A seek replays from a chunk's snapshot and
yields new objects. A forward cursor that crosses into another chunk does the same, because the replay restarts from
that chunk's snapshot: every fill is recomputed once at each chunk boundary (chunks hold 2,000 events in the example
fixture), and nothing invalidates an entry by hand. Equal content in a new object recomputes, which is correct and
only slower. Entries of entities that a frame no longer holds are dropped.

### The static layer and its signature

The frames of the outlined kinds (rack bands and cross bars, staging outlines and empty cells, dock brackets) are
drawn into the static layer with the floor (P9), and fills, trucks and selection outlines are drawn each frame. The
layer is redrawn only when its signature changes: the camera, the canvas size, the level of detail, the strips,
`staticGeneration(model)` and `outlinedSignature` (in `draw/holders.ts`: the ids of the outlined items, a dock's size and each rack's merge
factor). `staticGeneration` counts the builds of the `Projector`'s static geometry (a new layout object, or constants
that differ, or nodes that moved), so the signature costs the same for 2,000 slots as for none. The count reaches the
scene through a `WeakMap` filled by `project`, outside the compared model, so equal frames of different `Projector`s
stay equal. The camera is part of the signature, so the frames of a rack at true size are redrawn on each pan.

### The level of detail of the outlined kinds

The small kinds (buffer, stand, line) keep the rule of the 0.18 map: a symbol of fixed pixel size when zoomed out
(`SYMBOL_PX`). The outlined kinds are drawn at their footprint at both levels (P2), each side at least `OUTLINE_MIN_PX`
(8 px), and at symbol level their inner cells are merged so that none is narrower than `CELL_MIN_PX` (3 px)
(`mergeFactor`). The reason is that a rack of 60 m is far larger than any symbol, so a symbol of fixed size would hide
the floor plan it is part of. Drawing is in `draw/holders.ts` (`rackBands`, `drawOutlinedFrame`, `drawOutlinedFill`,
`truckBox`; `drawTruck` draws a truck in any rectangle, its front at the rectangle's +x end, and is shared by the
truck at a dock, turned by `truckFrame` so that its cab is at the closed end, and the yard's mark; `drawBracket` is
an empty dock; both are drawn by the map's legend, `draw/legend.ts`, whose swatches the map's drawing functions
draw on a 2D canvas through `draw/canvas-pen.ts`, the subset of Pixi's `Graphics` they call, and whose DOM is
`map/legend-view.ts`, shared by the viewer and the offline player; the viewer shows it in a dock panel right of the
Scene, which exists while the legend is shown, and the player in a column right of its map, so that it covers nothing
of the map) and `draw/facility.ts` for the small kinds
(`lineMark`, `outputBox`); `DRAWN` lists the kinds that have a sprite, and a kind that is not in it keeps the plain glyph.

### Fixtures and shots

`warehouse-sprites` is a hand-built frame (`warehouse_sprites_frame()` in `tests/fixtures/traces/generate_map_frames.py`;
no simulation): two racks, a staging area, two docks with one truck, two stands, a buffer, three lines with their
stands and eight vehicles, with a hostile label on the second rack. `components` is the recorded frame of the components
example at 1,340 s and holds one of each kind. `plant` is the recorded frame of the reference plant
(`examples/plant_warehouse.py`, seed 19) at 1,912 s, the first whole second at which its line is not free, a truck at
its dock holds at least two pallets with a vehicle inside it, the rack at least four and both staging areas hold
pallets. `plant-yard` is SR-01's plant with the tests' controller and three fixed orders (`record_yard()`, seed
9,950,200) at 2,480 s: two trucks wait in the yard, a third is at the dock, two open orders are past their deadlines and
one staging area was freed and holds the next order. The harness shots are `warehouse-symbol`, `warehouse-true-rack`,
`warehouse-true-dock`, `warehouse-select-vehicle`, `components-fit`, `components-true`, `plant-fit`, `plant-true`,
`plant-yard-fit`, `plant-yard-true`, `plant-yard-panel` and `plant-yard-dock-detail` (the last two with the Overview
panel or the dock's detail beside the canvas, in a wider page); the first, second,
fourth, fifth, seventh and tenth (`plant-yard-true`) are among the thirteen compared canvases of
`browser/map.spec.ts`, and
`docs/assets/studio-map-warehouse.png` is the `warehouse-symbol` render with labels on.

### The `plant100` bench

`plant100` in `studio/bench/glyphs.py` is a plant of four racks (2,000 slots), four staging areas, four docks, eight
stands (line outputs) and 100 vehicles on a network declared by `Explicit` under `ReservationController`, recorded
for 1,800 s. Its scene p95 on bigboss (Apple M4 Pro, ANGLE on Metal) is 6.2 to 6.4 ms in three runs (2026-12-10, `d6887ebf`, load 2.4 to 2.8, with the yard and the trucks drawn; 5.8 ms before them) against the budget of 16.7 ms, and
`fleet100` 4.4 to 4.6 ms (with the vehicle labels placed too, `51b41de7`, 1-minute load 3.8 to 4.2; 5.9 and 4.4 to 4.5
with the facility labels only, `78bef16e`; 5.8 to 5.9 and 4.5 to 4.7 before any placement); the figures and the shot are in the acceptance record, and the commands in `studio/bench/README.md`.

## Model metadata and stopping (0.16)

The optional `@simulatte.model` decorator describes a build function without
wrapping it: ordinary Python calls keep working. Use a frozen dataclass for
parameters. Supported fields are bool, safe integer, finite float, string,
scalar Literal and Enum. Annotated fields accept Range (inclusive bounds),
Length (Unicode code points) and Description. Enum command-line values use
member names; defaults must be members. Default factories are unsupported.

```python
from dataclasses import dataclass
from typing import Annotated
import simulatte


@dataclass(frozen=True)
class Params:
    rate: Annotated[float, simulatte.Range(0.1, 2.0)] = 0.8


@simulatte.model(params=Params, horizon=1000, warmup=100, time_unit="min")
def build(env, layout, params):
    # Attach components and schedule processes here; do not run the environment.
    pass
```

`get_model_spec(build)` returns immutable metadata. The decorator alone does
not start workers, create a run store or require Studio dependencies. Core
`Environment(parameters=..., artifacts_dir=...)` records supplied parameters
and exposes an optional output directory; ordinary scripts retain their defaults.

Stopping policies are `Horizon(until, warmup=0)` or
`FinitePopulation(arrivals=N, safety_limit=S)` /
`FinitePopulation(cutoff=T, safety_limit=S)`. Finite models explicitly bind
`Population(env, policy)` in scripts (the execution driver supplies the policy
in managed runs), admit unique work keys and complete them after their final
transition. Bracket scheduled arrivals with `pending(key)` and `unpending(key)`.
`admit` returns false after closure; generators must abandon pending arrivals
when `population.closed` fires. A finite run succeeds only after closure and
zero active/pending work, without waiting for unrelated housekeeping timers.
Arrivals exactly at a time cutoff are refused; completion exactly at the safety
limit is accepted. Failure to drain is an error. These are model-control
operations, not collector observations.

The following managed workflow is available in 0.16. Plain Python scripts and `Runner`
keep their existing execution path; adding metadata does not opt a script into
managed execution.

### Execution isolation foundation

Managed execution captures current working-tree bytes, including dirty tracked
files. Git projects start with tracked membership; non-Git projects must declare
`[tool.simulatte.bundle].include` in `pyproject.toml`. Additional include/exclude
patterns and project-relative `python-path` roots are supported. Source, declared
data inputs and the configured layout are separate inputs. Declared data must be
read during build or simulation, so metadata inspection can import the model
without reading it.

The internal worker uses disposable `-I -S` children. It does not execute `.pth`
or startup hooks; supported local imports come from the captured tree. Workspace
and installed local-package metadata determine import roots, and external local
packages are rejected. A development installation of the trusted Simulatte runtime
is frozen separately. Read-only materializations protect against accidental
writes; they are not a security sandbox.

Worker framing, diagnostic buffering and controls have fixed bounds. Native
stdout/stderr is drained separately from protocol traffic. Heartbeats belong to
the supervisor, so an unresponsive model can still be cancelled. POSIX cleanup
uses an independent guardian and process groups, including cleanup after parent
exit; deliberately detached sessions are outside this guarantee. Windows uses
suspended creation and Job assignment before execution, and refuses assignment
failure. CI exercises native Windows Job Object containment; mocked API checks
alone are not a substitute for native evidence.

Worker trace output now uses durable segments at existing record boundaries.
Temporary reservations and committed files share a 256 MiB / 1,024-file quota;
only validated acknowledgements release space. A full spool blocks recording
without dropping events, and blocked writes remain cancellable. The ordinary
file recorder retains its existing trace bytes.

The local run-store foundation uses one coordinator owner, durable segment
receipts and fenced result publication. Partial uploads stay private; a result
becomes visible only after trace verification, execution cleanup and the final
index transaction. Recovery removes unindexed output rather than adopting it.

Managed run and Studio use these same execution components. Each attempt gets
a fresh execution process; the local supervisor is reused, with no warm spare.

## Parameter and layout editing (0.16)

The `simulatte studio MODEL.py` command serves the local editor.
It inspects a decorated model in a fresh process and runs once when the declared
inputs and parameter defaults are valid. Missing required parameters open the
form without starting a run. `simulatte run MODEL.py` uses the same execution
inputs for a single headless run; ordinary scripts and the read-only `view`
command remain available.

Open **Parameters** to edit typed values, the decimal seed, stopping policy,
recording level and KPI keys. Typing does not start a run. **Apply and run**
submits one revision. When another tab or a source edit changes the inputs,
review the new revision before keeping your draft or reloading authoritative
values. Removed fields and incompatible types stay visible as validation issues.
An empty required string must be supplied explicitly.

Open **Layout** for structured SP2 controls and a draft canvas. Shift-click or
use the handle list for multiple selection; dragging commits one draft gesture
on pointer-up. Numeric movement and rotation work without dragging. Coordinates
use the existing y-up convention and z=0. Snap uses the declared grid. Vertex
insertion keeps existing lane vertex ids; segment overrides never move to new
segments automatically.

**Validate layout** checks presentation changes without executing the model.
Physical changes use a fresh disposable preparation process and stop at the
ready barrier, without stepping the simulation or publishing a run. Validation
does not write the working file or replace an active run. **Apply layout** saves
through the revision check and atomic replacement: physical changes run again;
presentation-only changes update the view association. A failed validation
retains the draft and the prior view.

**Reset** removes a file override and inherits the code or automatic value.
**Remove optional value ($unset)** suppresses an inherited optional value.
The provenance table describes the last resolved layout, including diagnostics.
Reassign or remove orphan entries explicitly. Generated entity ids may be used
for presentation overrides with a warning; physical overrides require explicit
names in Python.

Undo and redo submit inverse or repeated patches against the latest revision.
They preserve unrelated edits and reject overlapping changes. History is kept
in the browser, bounded to 64 entries and 32 MiB; reloading the page does not
restore that local history. Layout files retain the existing 16 MiB limit.

### Live playback and recovery

Studio opens a verified live prefix when the worker reaches INITIAL. Playback
starts at activation. **Follow live** moves to the newest committed simulation
time; seeking or stepping returns to manual playback. New live prefixes preserve
playback intent, including while a frame is loading; a manual seek stays paused.
The execution progress line separately reports simulation time, event count,
worker liveness, stalled
execution and trace-storage backpressure. Run diagnostics retain a bounded tail
and identify the originating revision and attempt.

**Run history** selects one of the latest 20 committed attempts with its recorded
layout, clearing any presentation edits even when that run is already open.
Selection stays pinned until **Follow live**. The current presentation
can change without rewriting the trace or rerunning the model. HTML, video and
PNG exports pin the selected committed run and presentation; a later edit or
run cannot change an open export dialog. Live export becomes available only
after the result is committed. Offline HTML contains the original trace bytes
plus separate presentation metadata bound to their SHA-256 digest.

**Rescan / retry** checks source and declared inputs and can retry a failed
initial inspection. Returning focus to the browser also checks for changed
files, but does not retry or rerun unchanged inputs. If the initial layout JSON
is invalid, the Layout editor offers a repair field. Saving preserves the exact
previous bytes in `.simulatte`, refuses a changed disk/revision baseline, and
restarts normal inspection. Invalid layouts are never silently replaced by
empty defaults for execution.

## Run a decorated model

Core-only installation is sufficient for a headless run:

```bash
pip install simulatte
simulatte run examples/studio_model.py --param servers=3 --seed 17 --json
simulatte run examples/studio_finite.py --arrivals 8 --safety-limit 100
```

From a source checkout, prefix commands with `uv run`. Install `[studio]` for
interactive editing:

```bash
pip install 'simulatte[studio]'
simulatte studio examples/studio_model.py --no-browser
```

A file containing multiple decorated models requires `MODEL.py:build_name`.
Build functions receive `(env, layout, params)` and must finish preparation
without advancing simulation time. `layout` is `env.layout`, created by the driver (with the project's
layout file, when it has one): declare the transport network on it with `layout.set_network(...)` and give components
its handles (see the [layout guide](../guides/layout.md)). Complete layout/component wiring there;
schedule generators with `env.process`. The worker activates and runs the
prepared environment only after the coordinator accepts durable initial state.

Use repeated `--param name=value`, `--seed`, `--horizon`/`--warmup`, or
`--arrivals`/`--cutoff` with `--safety-limit`. `--level kpi` records KPI-only
output; `--kpi KEY` selects KPI keys. `--timeout SECONDS` bounds the whole attempt,
including preparation. `--output PATH` copies the committed trace and refuses to
overwrite an existing file. `--json` prints one result envelope; diagnostics go
to stderr. Exit codes are 0 for success, 2 for validation failure, 1 for execution
failure and 130 for cancellation.

### Source and declared inputs

A project is discovered from the model path or selected with `--project DIR`.
Dirty tracked Git files are included; an untracked helper needs an explicit
include. Outside Git, declare membership in `pyproject.toml`:

```toml
[tool.simulatte.bundle]
include = ["model.py", "helpers/*.py", "data/rates.json"]
exclude = ["scratch/**"]
python-path = ["."]
```

Use `@model(params=Params, horizon=100, inputs=("data/rates.json",))` to declare
simulation data. Read it inside `build`, relative to the captured model file,
for example `Path(__file__).parent / "data/rates.json"`. Import-time reads of
declared data are rejected. External paths, special files and symlink escapes
are rejected; in-project links are materialized as bytes. Captures are capped at
1 GiB and 100,000 files, retry observable races three times and report
`snapshot_changed` when they cannot obtain a stable capture. Timestamps are not
part of input identity. The configured `layout.json` is captured separately and
cannot also be a declared input. Use `--layout PATH` to select another layout.

Imports from the project must resolve to captured files. Models in regular or
namespace packages support relative imports; their package name is relative to
the closest enclosing `python-path` root, including a configured `src` root.
Installed dependencies must be available in the selected Python environment;
external editable sources
and unverifiable loaders are refused. Adding or deleting a module can change
input identity, including negative dependencies. The watcher combines native
notifications with content rescans, so atomic saves and same-mtime edits matter.

Physical/source/input changes cancel obsolete attempts and schedule the newest
valid revision. Presentation changes use the recorded layout dependency closure.
If the model read a visual field, changing it is a simulation input and reruns.
Changes to unread labels/colors or positions classified as presentation update
the view without changing the original request or trace. Invalid source/layout
pauses admission and keeps the last committed run available with its origin label.

### Results, reproduction and side effects

The minimal `.simulatte` store holds snapshots, captured runtime documents,
revision/attempt records, durable receipts and committed results. A single local
coordinator owns the store at a time; close Studio before starting a headless run
in the same project. There is no retention/garbage-collection UI in this release.
Do not edit its index or move individual internal files. Partial attempts are
never adopted as successful results after a crash.

Write managed output under `env.artifacts_dir`; published artifacts are copied
and checked with the result. Arbitrary external writes, network services, wall
clock values and unbound randomness are outside reproducibility guarantees.
Process isolation prevents accidental module reuse; it is not an untrusted-code
sandbox. Normal descendants are cleaned up on completion/cancel; deliberately
detached POSIX sessions are outside containment.

Use the request id from the JSON envelope to reproduce captured inputs:

```bash
simulatte run --reproduce REQUEST_ID --project /path/to/project --json
```

This creates a new attempt and compares fingerprint and artifacts against a
committed baseline. It does not read the current working model, but requires a
compatible runtime/dependency environment. Incomplete provenance or a mismatch
fails verification rather than claiming success.

### Limits and recovery

A slow/disconnected browser cannot acknowledge worker data or determine success.
The coordinator durably receives output independently. Worker spool bounds are
256 MiB and 1,024 files with at most 16 MiB of unacknowledged transfer payload.
No events are dropped to regain space. No durable credit while a full spool is
blocked for 60 seconds produces `disk_full`. Diagnostic tails are bounded to
1 MiB per stream; the UI shows a smaller tail. Progress heartbeats can continue
while simulation progress is stalled.

Cancel targets an exact attempt. A stale tab must reload authoritative revision
state before saving; reconnection never replays mutation commands automatically.
Conflicting external edits preserve the draft and backup bytes. An uncooperative
editor can still race the final check/rename interval; recoverable backups make
that filesystem limitation explicit. Closing Studio cancels owned work and
cleans descendants before releasing the store owner lock.

0.16 is local single-run execution and editing. Experiments, statistical
comparisons and SSH workers arrive in 0.17 and are described below.

Request ids include the captured layout revision. Identical model bytes and
parameters reached through different revision histories can therefore have
different request ids, while producing the same semantic fingerprint. An exact
reproduction retains the stored request identity and creates a new attempt.

## Experiments and comparisons (0.17)

Studio runs the experiments described in the [experiments guide](../guides/experiments.md)
next to the interactive model. The panels below are part of `simulatte studio MODEL.py`;
they need the `[studio]` extra and a decorated model. Experiments run on their own
slots. They fence on the run id and the store, not on the project revision, so editing
parameters, the layout or the source supersedes the interactive run but never a running
experiment. Experiment and comparison commands do not hold the Studio mutation lock.

### Experiments

Open **Experiments**. The list shows the newest 20 runs with their state
(`running`, `paused`, `completed`, `failed`, `cancelled`) and replication counts per
state; selecting a count filters the replication list. Choose an `*.experiment.json`
file and **Start**, or open **New experiment** to fill the form: name, file, model,
replication count and base seed, a grid (comma-separated values per parameter) or an
explicit list of configurations, layout variants (`label=file` per line), stopping
policy, recording level, KPI keys and workers. The form validates against the model's
parameter schema and saves the file inside the project, refusing to replace an existing
file unless **Replace an existing file** is checked. Only files that are part of the
captured project (Git-tracked or matched by `[tool.simulatte.bundle] include`) are
listed after a reload; `include = ["*.experiment.json"]` keeps new files listed.

Each run has **Cancel** (running or paused), **Resume** (paused), **Start again**
(finished; the same definition on unchanged inputs returns the existing run) and
**Delete**. **Worker pool** shows the local slot count, the configured remote workers
(name, host and slot count only, never credentials) and the state of each slot.

### Results and charts

Selecting a run shows the configuration by KPI table: replications, mean, half-width,
interval bounds and state (`ok`, `degenerate`, `insufficient`). Set the confidence level,
tick **Bonferroni**, and pick a **Baseline** to add paired differences (configuration
minus baseline, paired by replication index). The table says "pointwise 95 % t
intervals, no multiple-comparison correction" or "Bonferroni-adjusted (m = ..., effective
level ...)", and the paired differences carry their own label because they are a
separate family. A **mixed runtime** badge marks configurations whose replications
resolved different dependency sets. **Missing pairs** lists replications without a
result and the unpaired indices of each comparison. An insufficient row shows no
half-width.

**Replications** lists replications by configuration and status. **Open** loads a
committed replication in the normal viewer. **Charts** overlays one KPI series from up
to eight selected recordings on a shared time axis, and draws a Welch plot for one
configuration and KPI: the replications are averaged on a 500-point grid and smoothed
with a centred moving average whose odd window you choose (5 by default, at most 64
replications). The warm-up remains your setting.

### Replays and compare playback

A KPI-only replication has no events to play. **Compare**, a section of the Studio
panel, offers two recordings at a time, chosen from interactive results, committed
replications of a chosen run, and replays. Picking a KPI-only recording shows **Replay
at full level**, which starts a replay and follows its status. A replay is labelled
**verified replay**, or **unverified replay: <reason>** (`digest_mismatch`,
`kpi_mismatch:<key>`, `runtime_mismatch`, `dependencies_mismatch`, `layout_mismatch` or
`trace_unverified`). Unverified replays are hidden from the pickers, with a count, until
**Include unverified replays** is on; once shown they are never hidden or restyled.

Both sides advance on one clock. **Play both** and **Pause both**, previous and next event,
speed and the seek slider act on both sides. Seeking either side seeks both; a shorter
recording holds its last time; a hidden tab pauses both and they resume together. Each
side has its own time and up to eight KPI tiles. Compare uses its own scenes, so closing
it leaves the main viewer, its time and its WebGL context untouched. Three-way or live
comparison is not offered.

### Protocol

The WebSocket envelope version is unchanged. New commands: `experiment.define`,
`experiment.start`, `experiment.cancel`, `experiment.resume`, `experiment.delete`,
`comparison.get`, `series.get`, `replay.start` and `workers.get`. New notifications:
`experiment_state`, `experiment_progress` (coalesced per run), `replay_state` and
`workers_state`. `state.get` adds `experiments` (the newest 20 runs), `workers` and
`replays`. `GET api/experiments/<run>/results` returns the bounded report under the
same authentication, with `level`, `baseline`, `bonferroni` and `configuration` query
parameters. The report lists at most 1,000 replications and 1,000 missing entries;
`series.get` takes up to eight recordings and four KPI keys. Layout variants are
project files, so there is no upload route.

### Browser and Safari verification

The compare and experiment panels are exercised with Playwright on Chromium and WebKit
(11 of 11 specs each, macOS) and on Firefox (10 of 11 on Linux; the failing spec is the
pre-existing MP4 export through OPFS, which also fails on the previous commit). Firefox
on macOS cannot launch Playwright's profile. The real-Studio smoke script passes the
compare stage on Chromium and WebKit. Actual Safari has **not** yet been run for compare
playback. Before release, check in Safari with Studio holding two committed full
results and one KPI-only experiment replication:

1. Open the Compare section. Pick two full recordings: both side scenes draw, and the
   main viewer's scene, time and transport are unchanged.
2. Play both for a few seconds: both side times advance together, the KPI tiles update,
   and the main viewer stays paused.
3. Pause both: the side times are equal. Drag the compare slider and use previous and
   next event: both sides move to the same time. Past the shorter recording's end, it
   holds its last time.
4. Change speed while playing: both continue together. Switch to another tab and back:
   both pause and resume together.
5. Pick the KPI-only replication: "Replay at full level" appears and there is no scene.
   Start it: the status follows the replay. A verified replay opens on that side with
   "verified replay". An unverified one shows "unverified replay: <reason>" and is not
   opened until "Include unverified replays" is on.
6. Close Compare: both compare canvases disappear. The main viewer still plays, seeks
   and steps, with no WebGL context loss, page errors or console errors (Web Inspector).
7. Reopen Compare and close it twice more: no growth in canvases or errors, and the main
   viewer still renders.
