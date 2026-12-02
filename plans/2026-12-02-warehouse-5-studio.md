# Warehouse plan 5: Studio — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written on 2026-12-02 from the approved design, while plan 3 was being written, and brought in line with
plan 3 afterwards: the recorded state of `production_line` drawn here is plan 3's (Task 40). No task is implemented
yet.

**Goal:** Studio draws racks, staging areas, docks with their trucks, production lines, buffers and stands from the
recorded state and the layout, with their fill; a loaded vehicle carries a pallet mark; the Overview panel and the
click detail have one line, and one description, per new facility; the frame time of a plant with 100 vehicles and
2,000 rack slots is measured and recorded.

**Architecture:** The map model of the Studio map design grows one facility item per new kind, with a per-kind shape
(`map/holders.ts`), and a fill cache owned by the `Projector` (`map/fill.ts`) that derives the fill of a holder once
per change of its recorded position maps, so that a rack of thousands of slots costs nothing on frames that do not
change it. Drawing functions per kind (`draw/holders.ts`) draw the outlined kinds (rack, staging area, dock) to scale
at both levels of detail, merging cells that would be thinner than a few pixels, and the small kinds (buffer, stand,
production line) as symbols when zoomed out and footprints when zoomed in. The static frame of the outlined kinds
joins the cached floor layer. Everything is under `studio/` and in the fixture generator: the rack's drawing geometry
is recorded by plan 2, Task 24, and buffers and the eight vehicle states are drawn by plan 1, Task 17. Tasks 62 to 68
need plans 1 and 2 and the recorded state of `production_line` that plan 3, Task 40 fixes (its schema, not its code);
Task 69 needs plan 3.

**Tech Stack:** TypeScript, PixiJS 8, React 19, dockview, Vitest and Playwright under `studio/` (pnpm); Python 3.12 to
3.15 and PyPy 3.12, pytest with 99 % branch coverage, uv, ruff, ty; Zensical for the docs.

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md) §7, W10, W14, §5.1, §5.2,
§5.9, §10 ("Studio shows the plant with fill states"), §11 row 5. The [Studio map
design](../specs/2026-11-25-studio-map-design.md) it amends: M1, M17, M21 to M27, §5.1 to §5.7, §8, §12 and §14 (the
amendments made while building it). Read both whole before any task. The recorded state drawn here is fixed by
[plan 1, part B](2026-12-02-warehouse-1b-fleet-layer.md) Tasks 8 and 9 (`buffer`, `agv.pallet`, `agv.mission`), [part
C](2026-12-02-warehouse-1c-migration.md) Task 17 (Studio after the removal of `warehouse` and `order`: buffers, the
vehicle table, `MissionRef`, `holderOf`, `positionPoint` and `drawSmall`, which this plan extends and does not
repeat), [plan 2](2026-12-02-warehouse-2-components.md) Tasks 22 to 25, 28 and 31, and
[plan 3](2026-12-02-warehouse-3b-rules-and-slots.md) Task 40 (`production_line`).

**Follows:** plan 2, Task 32. Task 69 also follows plan 3, Task 49. **Followed by:** nothing in this release's plans.

## Global Constraints

- All constraints of plans 1 and 2 hold. Tasks are numbered 61 to 70. One conventional commit per task, with that
  task's files only, signed with the host key and ending with the session trailer. Linear history; no merge, tag,
  version change or push.
- Task 62 creates `specs/research/2026-12-02-warehouse-5-acceptance.md` (headings: Result, Recorded state, Fixtures
  and baselines, Bench, Gates, Decisions). Every changed expectation, re-pinned digest, regenerated fixture and
  regenerated image is listed there with its cause (task number and design item).
- The viewer never reduces events. Everything the map, the panel and the detail show is a function of `frame.state`,
  `frame.layout`, `frame.time` and the constants of `frame.initialState` (Studio map design, goal 6). A frame reached
  by a seek draws what the same frame reached by playing draws.
- Pallets and missions are not entities (W14). Nothing in the map model has one item per pallet or per mission: a
  pallet is the fill of the position that holds it and the mark on the vehicle that carries it; a mission is a field
  of its vehicle. No position and no pallet is selectable.
- No new panel and no new dock entry (W10). The Overview panel and the Inspector's detail get lines, nothing else.
- A missing or malformed field means "not known": the map draws what it can and the panel and the detail omit the
  rest. A recording with a field missing, and a recording of 0.18.0, draw without error.
- The public API of `@simulatte/scene` stays (the list in the Studio map plan's constraints). Fields and exports are
  added, none removed; `FacilityItem.kind` widens.
- Offline player rules: one script, no `eval`, no remote asset or font, sprites drawn with PixiJS primitives. Trace
  labels reach the DOM only through `textContent`, and reach the canvas only as Pixi `Text` set from strings.
- Every colour comes from `draw/palette.ts`, every pixel size from `map/model.ts` or `draw/`. A pallet is always drawn
  in `PALETTE.pallet`, which equals `PALETTE.load`; no other element uses that colour. State is never shown by colour
  alone (Studio map design §1.4): free, occupied and reserved differ by shape (empty, filled, outlined).
- Build outputs go to `studio/.build/` or outside `studio/`; `git status` shows nothing untracked under `studio/`
  after a task. `vite` is run as `pnpm --filter @simulatte/scene exec vite <cmd> --config <absolute path>`.
- TypeScript gates, from `studio/`: `pnpm typecheck`, `pnpm test`, `pnpm build`, `pnpm test:browser`. Python gates:
  `uv run --all-extras pytest` (branch coverage at least 99 %), `uv run --all-extras ruff check src tests`,
  `uv run --all-extras ruff format --check`, `uv run --all-extras ty check src`. Read the output of each.
- Wheel gate, after every task that changes a file under `studio/` (fixtures included: they enter the source
  fingerprint of `hatch_build.py`): `pnpm --dir studio build`, `uv run python studio/scripts/package_assets.py`,
  `uv build`, then the wheel installed with its `studio` extra in a fresh virtual environment and
  `node studio/scripts/installed-smoke.mjs <venv>/bin/simulatte tests/fixtures/traces/generated/shop_small.simtrace`,
  as the `trace-ts` job of CI runs it. `dist/` and `src/simulatte/studio/static/` are ignored by git.
- Stored images: a task that changes what a stored screenshot shows regenerates that image in the same task, by the
  recipe of `studio/browser/README-baselines.md` (the native `linux/arm64` Playwright 1.64.0 container on this
  machine), and lists it with its cause. An image whose shot the task does not mean to change must pass unchanged.
- Any task that changes a pinned digest, a layout hash or a generated fixture re-pins it in that task and shows that
  the task is the only cause. The frozen fixtures under `tests/fixtures/traces/frozen/` are never regenerated.
- Nothing about deadlines, venues or papers anywhere in the repository; plain prose in comments and documents.

## Recorded state of a production line

Plan 3, Task 40 defines it: kind `production_line`; state `state` (`"free"`, `"producing"` or `"awaiting_pickup"`),
`batch` (null or a map `id`, `order`, `sku`, `quantity`, `produced`), `since` (the instant the state began), `until`
(the end of the current production while `producing`, else null), and the constants `stand` (the id of the line's
`Stand`, which holds its output position) and `index`; changed only by `batch.assigned`, `production.started`,
`production.finished` and `batch.completed`. It is bound to one node by the binding `<id>:node` and placed beside it
(plan 2, Task 22's `PLACEMENTS`). Its output pallet is read from its stand's `pallets` and `skus`. Any other `state`
string is drawn as `free` with the string in the detail.

## Decisions this plan takes

Copied into the acceptance file by Task 70. P1, P2, P5 and P11 deserve the maintainer's ruling. P1, P5 and P7 change
what earlier plans build and were folded into them.

- **P1 (built by plan 2, Task 24).** The rack's recorded state holds three constants, `bay_width`, `depth` and
  `aisle_width`, beside `levels`, `sides`, `verticals` and `places_per_span`. The layout gives the outline, which
  spans `aisle_width / 2 + depth` per side present: the split between the aisle and the rack's depth cannot be derived
  from it, so without them the rack bands cannot be drawn to scale. Constants in the initial state cost nothing per
  event (as M9 of the Studio map design). A rack whose recorded state lacks them is drawn as its outline with cross
  bars and the fill spans the whole outline.
- **P2.** Outlined kinds (rack, staging area, dock) are drawn at their true footprint at both levels of detail, each
  side at least `OUTLINE_MIN_PX` (8 px); at symbol level their inner cells are merged so that none is narrower than
  `CELL_MIN_PX` (3 px). A rack of 60 m is far larger than any symbol, so a fixed-size symbol would hide the floor plan
  it is part of. The small kinds keep the rule of M21: a symbol of fixed size when zoomed out.
- **P3.** The fill of a holder is derived from its `pallets`, `reserved` and `exits` maps once per change of those
  maps and cached by the `Projector`, keyed by the entity id and valid while the three map objects are the same
  objects. This is sound because the delta reader replaces a map on every change and never edits one in place
  (`trace/src/deltas.ts`), and the incremental replay keeps untouched values by reference (`Replay.advance` in
  `trace/src/trace.ts`). A seek replays from a chunk snapshot and yields new objects, so the cache misses and
  recomputes: nothing invalidates it explicitly. Equal content in a new object recomputes, which is correct and only
  slower.
- **P4.** Per-vertical fill is occupied slots over the slots of the vertical, over all its levels and sides (design
  §7). At true size each slot is drawn on its own, as a stripe of its vertical's cell, so a reader who zooms in sees
  which side and level holds the pallet.
- **P5 (built by plan 1, Task 17).** A buffer is drawn as a small footprint, not with the warehouse's symbol (design
  §7). The corridor and advanced shots change with it and are regenerated there.
- **P6.** The SKU of the pallet a vehicle carries is not recorded: `agv.pallet` is an id and the pallet leaves its
  holder's `skus` map when it is picked up. The map does not need it (the mark has no SKU); the panel and the detail
  name the pallet id. Recording the SKU on the vehicle is left to the maintainer.
- **P7 (built by plan 1, Task 17).** The eight vehicle states of W19 are shown by plan 1, Task 17's table. `SERVICE`
  is "working"; `OPERATIONAL_WAIT` and `CHARGING_WAIT` are "at rest" with their own words; the 0.18.0 names keep their
  rows for older recordings.
- **P8.** A truck is selectable and drawn inside its dock; it has no placement of its own (plan 2, Task 28), so its
  glyph is not drawn, like an order's (M24; plan 2, Task 22 puts it in `UNPLACEABLE`). The `coordinator` entity is not
  drawn either (plan 1, Task 17).
- **P9.** The static layer gains the frames of the outlined kinds (rack bands and cross bars, staging outlines and
  empty cells, dock brackets). Its signature gains a generation number of the per-layout cache instead of the
  geometry, so the signature costs the same for 2,000 slots as for none.
- **P10.** The new kinds get their own hand-built fixture, `warehouse-sprites`, so that the `sprites` fixture and its
  stored image stay as they are.
- **P11.** A production line and its stand share a node (plan 3, Task 38 puts `stand-<i>` and line `<i>` on `L<i>`).
  The stand named by a line's `stand` constant is drawn as that line's output square, part of the line item, and is
  not an item of its own, as a truck is part of its dock; its pallet shows in the line's fill, Overview line and
  detail. A stand that no line names is drawn as a stand.

## Facts the tests rely on: the `warehouse-sprites` fixture

Hand-built by `warehouse_sprites_frame()` in `tests/fixtures/traces/generate_map_frames.py` (Task 62), no simulation;
time 50.0; a row along y = 0 joined by two-way strips. Coordinates in metres, placements given as position, rotation
in degrees and footprint width by depth.

- **Rack `R1`:** aisle nodes `R1a0` to `R1a3` at x = 0, 1.25, 2.5, 3.75; 2 spans of 2 places, sides left and right,
  levels (0.0, 1.5, 3.0), `bay_width` 1.25, `depth` 1.0, `aisle_width` 3.0, capacity 24 (plan 2's index
  `((vertical * 2) + side) * 3 + level`, side 0 left). Placement (1.875, 0.0), 0, 5.0 by 5.0; its target `outline`
  is plan 2 Task 24's. `pallets` at `R1/0`, `R1/1`, `R1/5`, `R1/12` (SKUs A, A, B, A); `reserved` `R1/7`; `exits`
  `R1/12`; `serving` `{R1/12: A12}`.
- **Rack `R2`:** label `</script><img src=x onerror=alert(1)>`; aisle nodes at (8, 0), (8, 1.25), (8, 2.5); one place
  per span, side left only, level (0.0,), `bay_width` 1.25, `depth` 1.0, `aisle_width` 3.0, capacity 3, empty;
  placement rotation 90.
- **Staging area `SA1`:** 2 rows by 3 columns; position nodes at x = 13.0, 14.25, 15.5 and y = 0.0 (row 0), 0.75
  (row 1); access nodes at x = 11.75 and 16.75 of each row; drop-off `start`, pick-up `end`; capacity 6; placement
  (14.25, 0.375), 0, 4.25 by 1.75 (plan 2 Task 25's outline case moved by 12 m). `pallets` at `SA1/0`, `SA1/1`;
  `reserved` `SA1/4`.
- **Docks:** `D1` at node `D1n` (22, 0) and `D2` at `D2n` (28, 0), each `length` 13.6, `width` 2.4, placement 6.8 m
  below its node, rotation 270, 13.6 by 2.4. `D1.truck` null; `D2.truck` `T1`: capacity 6, `pallets` at `T1/0` to
  `T1/3` (SKUs A, A, A, B), `inside` `A9`.
- **Stands:** `S1` at (34, 0) holding `P-7` (SKU A); `S2` at (36, 0), free, `reserved` `{S2/0: m-4}`; both placed 1.5
  m below their node, 1.0 by 1.0.
- **Buffer `B1`:** at (40, 0), capacity 5, `pallets` at `B1/0` to `B1/2` (SKUs A, A, B); drawn by plan 1's rules.
- **Production lines:** `L1`, `L2`, `L3` (`index` 1 to 3) at nodes (46, 0), (52, 0), (58, 0), placed 1.5 m below, 4.0
  by 1.5, with the stands `L1s`, `L2s`, `L3s` on the same nodes as their `stand`. `L1`: `state` `producing`, `batch`
  `{id: b-1, order: o-1, sku: A, quantity: 3, produced: 1}`, `since` 45.0, `until` 55.0, `L1s` free. `L2`:
  `awaiting_pickup`, `batch` `{id: b-2, order: o-1, sku: B, quantity: 2, produced: 1}`, `since` 48.0, `until` null,
  `L2s` holding `P-20` (SKU B) at `L2s/0`. `L3`: `free`, `batch` null, `since` 0.0, `until` null, `L3s` free.
- **Vehicles** (fleet `F`, length 1.2, width 0.6): `A9` at `D2n`, `SERVICE`, mission `{id: m-9, pallet: P-40, origin:
  SA1/2, destination: T1/3, state: leaving}`, no pallet; `A10` moving on an arc of the row, pallet `P-30`, mission
  `{m-1, P-30, R1/9, SA1/4, loaded_travel}`; `A11` at rest at a node of the row, `UNLOADED_TRAVEL`, mission `{m-2,
  P-31, R1/3, SA1/5, unloaded_travel}`; `A12` at `R1a2`, `SERVICE`, mission `{m-3, P-32, R1/12, SA1/3, picking_up}`;
  `A13` `CHARGING_WAIT`; `A14` `OPERATIONAL_WAIT`; `A15` `TRAFFIC_WAIT` with `wait` `{since: 47.0, node: R1a1,
  resources: [R1a1], blockers: [A14]}`; `A16` `IDLE`.

## Review Focus

1. A seek backward across a change of a rack: the map shows the earlier fill, never the later one (Task 63, on a
   recorded trace through `Trace.replay()`).
2. A truck that departed between two frames (its entity retired, the dock's `truck` null), and a dock whose `truck`
   names an id absent from the state: no truck is drawn, the dock reads "no truck", nothing throws (Task 63).
3. A `pallets` map with keys that are not this holder's positions (`R1/x`, `R2/0` in `R1`'s map, `R1/24` beyond the
   capacity, `__proto__`): each is ignored and counted nowhere (Task 63).
4. A rack whose recorded state lacks `bay_width`, `depth` and `aisle_width` (a hand-edited or malformed recording)
   and a recording of 0.18.0: the map draws, the rack as its outline with cross bars, and nothing throws (Tasks 63,
   64).
5. A rack of 2,000 slots seen whole at a small zoom: cells merge, the frame stays inside the budget (Tasks 64, 68).

## How visual results are verified

As in the Studio map plan: tests assert the model and the geometry as data and compare stored canvases with labels
hidden; every task marked **visual** ends with `node studio/harness/render.mjs <out-dir>` (out-dir outside `studio/`),
whose PNGs the reviewer checks against the task's **must see** and **must not see** lists. Task 62 adds these shots to
`render.mjs`: `warehouse-symbol` (warehouse-sprites, 8 px/m, centred at (29, -2)); `warehouse-true-rack` (30, at (4,
0)); `warehouse-true-dock` (30, at (28, -5)); `warehouse-select-vehicle` (8, select `A10`); `components-fit`
(components, fit); `components-true` (components, 30, centred on the rack's placement). Task 69 adds `plant-fit` and
`plant-true`. The controller shows Davide the renders of Tasks 64, 65 and 69.

---

### Task 61 — The rack records its drawing geometry: folded into plan 2, Task 24

`bay_width`, `depth` and `aisle_width` are constants of the rack's recorded state from plan 2, Task 24 (P1), whose
tests check them in the snapshot and the trace's initial state; plan 2, Task 31 checks that no event touches them. No
digest or fixture moves for them. The acceptance file is created by Task 62. Nothing is left here.

### Task 62 — The new fixtures and shots

**Create:** `specs/research/2026-12-02-warehouse-5-acceptance.md`, `studio/fixtures/map/warehouse-sprites.json`.
**Modify:** `tests/fixtures/traces/generate_map_frames.py`, `studio/harness/render.mjs` (the shots above),
`studio/packages/scene/test/fixtures.test.ts`; regenerate `studio/fixtures/map/components.json`.

The vehicles of 0.19.0 (the eight states, `pallet`, `mission`, `MissionRef`, `holderOf`, the Overview vehicle line and
the detail's second line) and the glyph rule of the `coordinator` and the `truck` are plan 1, Task 17's and plan 2,
Task 22's; this task builds the fixtures that the next tasks draw.

The generator: `warehouse_sprites_frame()` builds the fixture of "Facts the tests rely on", with nodes, strips,
bindings (`<id>:aisle/<i>`, `<id>:positions/<i>`, `<id>:access/<i>`, `<id>:node`), targets (with `node_ids` and, for
outlined kinds, `outline`), placements and initial state, as `sprites_frame()` does; schema 1.2, `layered-v3`. The
components frame is taken at the first whole second in 600..1800 at which a truck at the dock holds at least one
pallet and fewer than its capacity, a vehicle is inside it, at least two rack verticals hold a pallet and the staging
area holds one; the script prints the second and `check_components` asserts those four facts.

- [ ] Tests (`fixtures.test.ts`): both fixtures load; every vehicle of `warehouse-sprites` projects by plan 1's rules
  (`A10` loaded with `P-30`, `A13` `waiting to charge`), so that the facts above are the ones the next tasks read.
- [ ] Create the acceptance file with its headings.
- [ ] Implement; `pnpm typecheck && pnpm test`; `tests/core/test_map_frame_fixtures.py`; full suite; the wheel gate;
  the stored images unchanged.
- [ ] Commit `test(studio): the warehouse-sprites fixture, the components frame and their shots`.

### Task 63 — The map model of the new kinds and the fill cache

**Create:** `studio/packages/scene/src/map/{holders.ts,fill.ts}`,
`studio/packages/scene/test/{fill,map-holders}.test.ts`.
**Modify:** `studio/packages/scene/src/map/{model.ts,facilities.ts}`, `src/project.ts`, `src/index.ts` (exports),
`studio/packages/scene/test/components.test.ts`, `test/map-items.test.ts`.

**Interfaces (produces):**

```ts
// map/model.ts
export type FacilityKind = "buffer" | "stand" | "production_line" | "rack" | "staging_area" | "dock"
  | "parking_area" | "charging_station";
export const OUTLINED: ReadonlySet<FacilityKind>;   // rack, staging_area, dock
export interface Fill {
  capacity: number; occupied: number; reserved: number; leaving: number;   // leaving: occupied with an exit
  slots: Uint8Array;                     // by position index: 0 free, 1 occupied, 2 reserved, 3 leaving
  skus: Readonly<Record<string, number>>; // pallets held per SKU, no prototype
}
export interface RackShape { kind: "rack"; verticals: number; placesPerSpan: number;
  sides: readonly ("left" | "right")[]; levels: readonly number[];
  bayWidth: number | null; depth: number | null; aisleWidth: number | null;   // null when not recorded (P1)
  aisle: readonly (Point | null)[];       // the aisle node of each vertical
  perVertical: Uint16Array;               // occupied slots per vertical (P4)
  serving: readonly { vertical: number; agv: string }[]; }
export interface StagingShape { kind: "staging_area"; rows: number; columns: number; dropOff: string; pickUp: string;
  cells: readonly (Point | null)[];        // the node of each position, by index
  cell: { along: number; across: number }; }   // metres, 0.8 of the smallest spacing along and across the rows
export interface TruckItem { id: string; label: string; capacity: number; inside: string | null; fill: Fill | null; }
export interface DockShape { kind: "dock"; length: number; width: number; truck: TruckItem | null; }
export interface LineBatch { id: string; order: string; sku: string; quantity: number; produced: number; }
export interface LineShape { kind: "production_line"; state: string; batch: LineBatch | null;
  since: number | null; until: number | null;   // plan 3's recorded state (Task 40)
  stand: string | null; output: Fill | null; }  // the line's stand (P11) and its fill
export type Shape = RackShape | StagingShape | DockShape | LineShape;
// FacilityItem: kind becomes FacilityKind; gains
fill: Fill | null;          // holders with positions; null for parking, charging and docks, and when not recorded
shape: Shape | null;
// StaticMap.bindings becomes facility id -> field -> node ids by index; StaticMap gains `generation: number`
// map/fill.ts
export class HolderFills {
  fill(id: string, fields: Fields): Fill | null;
  rack(id: string, fields: Fields, sides: number, levels: number, verticals: number): Uint16Array;
  retain(ids: ReadonlySet<string>): void;   // drops every other entry
  readonly computed: number;                // fills computed so far, for tests
}
export function positionIndex(holder: string, position: string, capacity: number): number | null;
// plan 1's positionPoint (map/model.ts, plan 1, Task 17) gains the kinds below
```

Rules fixed here. `indexBindings` reads `<id>:<field>` and `<id>:<field>/<i>` for the fields `node`, `aisle`,
`positions`, `access`, `input_bays`, `output_bays`; `FacilityItem.nodes` stays the flattening in binding order.
`positionIndex` accepts exactly `"<holder>/<n>"` with `n` a decimal integer, `0 <= n < capacity`; anything else is
null and the key is ignored. `Fill`: `occupied` counts valid `pallets` keys, `reserved` valid `reserved` keys not
occupied, `leaving` valid `exits` keys that are occupied; `skus` from `skus` for occupied positions; null when
`capacity` is not a positive integer. `HolderFills` is a field of `Projector` (`#fills`); an entry for an id is reused
while `fields.pallets`, `fields.reserved`, `fields.exits` and `fields.capacity` are identical (`===`) to those it was
computed from (P3); `project` calls `retain` with the ids of the frame at its end. Rack geometry (the aisle points by
vertical and the bands) and staging cells depend on the layout and the constants of the initial state only: they are
built once per layout object into `StaticMap`, with the constants they used, and rebuilt when those differ.
`StaticMap.generation` counts the layout objects the `Projector` has seen. `count` (under the name on the map): rack,
staging area, buffer `<occupied> / <capacity>`; dock `<loaded> / <capacity>` of its truck, `""` without one; stand and
production line `""`. A dock's truck is `state[dock.truck]` when that entity has kind `truck`, else null. A line's
shape reads plan 3's fields; its `stand` is `state[line.stand]` when that entity has kind `stand`, and its `output` is
that stand's fill. Kinds that are items: those of `FacilityKind` with a position; a `truck` is part of its dock (P8)
and a stand named by a line is part of that line (P11). `positionPoint`: a rack slot
is the centre of its vertical's cell on its side (along the aisle node, across at `aisle_width / 2 + depth / 2` on the
left, the negative of it on the right, in the placement's frame); a staging position its node; a stand position the
item's centre, or the output square's centre for a line's stand (Task 65); a truck position its dock's centre; a
buffer position as plan 1 has it; null otherwise.

- [ ] Tests (`map-holders.test.ts`, on `warehouse-sprites`): `R1` fill `{capacity 24, occupied 4, reserved 1, leaving
  1}`, `perVertical` `[3, 0, 1, 0]`, `skus` `{A: 3, B: 1}`, `serving` `[{vertical: 2, agv: A12}]`, `aisle` the four
  nodes, `count` `4 / 24`; `R2` one side, rotation pi/2, `count` `0 / 3`, label unchanged; `SA1` fill occupied 2,
  reserved 1, `cells[4]` (14.25, 0.75), `cell` `{along: 1.0, across: 0.6}`, `count` `2 / 6`; `D1` truck null, `count`
  `""`; `D2` truck `{id T1, capacity 6, inside A9}`, fill occupied 4, `count` `4 / 6`; `S1` occupied 1, `S2` reserved
  1; `B1` `count` `3 / 5`; `L1` `state` `producing` with batch `b-1` of SKU A, `until` 55.0, output free; `L2`
  `awaiting_pickup` with output occupied 1 (`P-20`, SKU B); `L3` `free`; `L1s` to `L3s` are no items of their own;
  `positionPoint` of `R1/9` is (1.25, -2.0), of `SA1/4` (14.25, 0.75), of `T1/2` D2's centre, of `R1/99` null.
- [ ] Review Focus 2 and 3: with `T1` deleted from the state, `D2.truck` is null and nothing throws; with `D1.truck`
  set to `"ghost"`, null; `R1.pallets` with the keys `R1/x`, `R2/0`, `R1/24` and `__proto__` added gives the same
  fill.
- [ ] Review Focus 4: `R1` without `bay_width`, `depth` and `aisle_width` has them null and keeps its fill; a 0.18.0
  frame (`sprites`) projects as before.
- [ ] Tests (`fill.test.ts`): projecting one frame twice computes each fill once (`computed`); a frame whose
  `R1.pallets` is replaced by an equal copy computes `R1` again and gives an equal fill; a frame without `T1` drops
  its entry. Review Focus 1: on `tests/fixtures/traces/generated/example_components.simtrace` through
  `Trace.replay()`, for twenty cursors forward, then back to the third, then forward again, the rack's fill from one
  `Projector` equals that of a fresh `Projector` at each cursor, and the cursors that touched no rack position
  computed nothing.
- [ ] `components.test.ts` (plan 2's): every entity of the new kinds with a placement is an item, the truck at the
  dock is its `truck`; the plan 2 assertion on the other kinds still holds.
- [ ] `describe.test.ts`: `A10`'s second line now has the refs `R1` and `SA1`.
- [ ] Implement; `pnpm typecheck && pnpm test`; the wheel gate; the stored images unchanged.
- [ ] Commit `feat(studio): racks, staging areas, docks, trucks, lines, stands and buffers in the map model`.

### Task 64 — Drawing racks, staging areas, docks and trucks (visual)

**Create:** `studio/packages/scene/src/draw/holders.ts`, `studio/packages/scene/test/holders-draw.test.ts`.
**Modify:** `studio/packages/scene/src/index.ts` (layers, static signature, labels), `src/draw/{palette.ts,
facility.ts,pick.ts}`, `test/pick.test.ts`.

**Interfaces (produces):**

```ts
export const OUTLINE_MIN_PX = 8;
export const CELL_MIN_PX = 3;
export interface RackGroup { from: number; to: number; occupied: number; total: number; }   // verticals [from, to)
export function rackGroups(shape: RackShape, scale: number): RackGroup[];
export function rackBands(item: FacilityItem): { side: "left" | "right"; corners: readonly Point[] }[];
export function truckBox(item: FacilityItem): FacilityBox;
export function drawOutlinedFrame(g: Graphics, item: FacilityItem, scale: number, detail: Detail): void; // static
export function drawOutlinedFill(g: Graphics, item: FacilityItem, scale: number, detail: Detail): void;  // per frame
// palette.ts: pallet (= load), rackBand, rackFrame, stagingOutline, stagingCell, dockBracket, truck, truckOutline;
// the reserved entries rack, staging and dock are replaced by these
```

Rules fixed here. `facilityBox` of an outlined item is its footprint at both levels, each side at least
`OUTLINE_MIN_PX` pixels, centred, with no fan-out offset (P2). Rack: one band per side present, from `aisle_width / 2`
to `aisle_width / 2 + depth` across the aisle (left positive, the placement's frame), along the outline; a cross bar
at every vertical boundary (each cell `bay_width` long, centred on the projection of its aisle node), twice as thick
at a span boundary. `rackGroups` merges consecutive verticals into groups of `k = ceil(CELL_MIN_PX / (bay_width *
scale))` (1 when that is at most 1), the last group shorter; `total` is the group's verticals times sides times
levels. At symbol level each group is filled in both bands to `occupied / total` of the band's depth, from the back
edge toward the aisle. At true size each cell of each band is split across its depth into one stripe per level, level
0 nearest the aisle: occupied filled with `PALETTE.pallet`, reserved outlined in it, free empty; a leaving slot is
drawn as occupied. Without the constants of P1 the band is the whole outline on both sides and cells follow the aisle
nodes. Staging area: a dotted outline of its footprint (2 px dashes, 3 px gaps); a cell of `cell` size centred on each
position node, filled, outlined or empty as a rack stripe; at symbol level, when a cell would be smaller than
`CELL_MIN_PX`, no cells and a bar along the footprint's lower edge filled to `occupied / capacity`. Dock: a bracket of
three sides of its footprint, open on the side of its node, 3 px wide. Truck: `truckBox` is the dock's footprint inset
by 10 % of its width on every side; outlined, with a load bar from its closed end filled to `loaded / capacity` of its
length. Layers: the frames and the empty cells (`drawOutlinedFrame`) go into the cached static layer after the floor;
the signature gains `StaticMap.generation` and the merge factor of each rack, not the geometry (P9). Fills, trucks and
selection outlines are drawn per frame, after the held tint and before the other facilities. Texts: the name above and
the count below, at both levels. Picking, in order: vehicles; trucks (`truckBox`); the small kinds; parking and
charging; the outlined kinds by their box.

- [ ] Tests (`holders-draw.test.ts`): `rackBands(R1)` left corners (-0.625, 1.5), (4.375, 1.5), (4.375, 2.5), (-0.625,
  2.5) and right (-0.625, -2.5), (4.375, -2.5), (4.375, -1.5), (-0.625, -1.5); `rackBands(R2)` has one band, turned by
  90 degrees; `rackGroups(R1, 8)` four groups of one with occupied `[3, 0, 1, 0]` and total 6; `rackGroups(R1, 2)`
  `[{from 0, to 2, occupied 3, total 12}, {from 2, to 4, occupied 1, total 12}]`; a rack of 50 verticals at scale 2
  gives 25 groups, at scale 0.5 ten groups of 5; `truckBox(D2)` 13.12 by 1.92 at D2's centre; a dock bracket's open
  side contains its node.
- [ ] Tests (`pick.test.ts`) at scale 30 and 8: D2's centre hits `T1`; (29.1, -6.8) hits `D2`; a point of R1's left
  band hits `R1`; a vehicle standing in R1's aisle is hit before `R1`; a point inside SA1's outline between cells hits
  `SA1`; at scale 2 a point 3 px outside a rack's true outline but inside its minimum size hits the rack.
- [ ] `pnpm test`, `pnpm build`, `pnpm test:browser`; the wheel gate; the stored images unchanged (no shot has these
  kinds yet).
- [ ] Renders. **Must see:** in `warehouse-symbol`, R1 as two narrow bands with cross bars either side of its aisle,
  vertical 0 half filled and vertical 2 one sixth, R2 upright with one band, SA1's dotted outline with two filled
  cells and one outlined, D1's empty bracket, D2's bracket with a truck two thirds loaded, counts `4 / 24`, `0 / 3`,
  `2 / 6`, `4 / 6`, and R2's hostile label as plain text; in `warehouse-true-rack`, each slot of R1 as a stripe; in
  `warehouse-true-dock`, the bracket open toward D2n and A9 standing at it; in `components-fit` and
  `components-true`, the example's rack, staging area and dock with their fills. **Must not see:** a glyph box for
  `T1` or the coordinator; a pallet drawn anywhere but in a position or on a vehicle; brown on anything that is not a
  pallet.
- [ ] Commit `feat(studio): racks, staging areas, docks and trucks drawn to scale with their fill`.

### Task 65 — Drawing stands and production lines (visual)

**Modify:** `studio/packages/scene/src/draw/{holders.ts,facility.ts,palette.ts,pick.ts}`, `src/index.ts`,
`test/holders-draw.test.ts`, `test/pick.test.ts`.

**Interfaces (produces):** `SYMBOL_PX` gains `stand: 12`, `line: 36` (the line's short side 18), beside plan 1's
`buffer: 20`; plan 1's `drawSmall` (plan 1, Task 17) gains the stand and production line branches; `lineMark(item:
FacilityItem): "play" | "pause" | null`; palette entries `stand`, `line`, `lineOutline`, `lineProducing` (= `moving`),
`lineAwaiting` (= `waiting`).

Rules fixed here. The small kinds follow M21 and the warehouse rules of the Studio map design, as plan 1 draws a
buffer: a symbol of fixed size at its position plus its fan-out offset at symbol level, moved clear of the bay square
of its node; the footprint at true size; a bay square on its node and a bay line when they do not touch. Stand: a
square, filled when occupied, outlined in `PALETTE.pallet` when reserved, empty when free. Production line: a body
with three roller lines across it; its output is its stand (P11), drawn as a stand's square on its node from the
line's `output` fill; `lineMark` reads its `state`: `producing` carries a play triangle in `lineProducing`,
`awaiting_pickup` pause bars in `lineAwaiting`, `free` no mark, any other state none. The map text of these kinds is
their name.

- [ ] Tests: `facilityBox` at scale 8 gives 12 by 12 px for `S1` and 36 by 18 for `L1`, each clear of its bay square
  by 4 px; at scale 30, their footprints; picks of `S1` and `L2` at both scales, and a pick on `L2`'s output square
  selects `L2`; the line marks by `state`, as data from `lineMark`, including `null` for an unknown state.
- [ ] `pnpm test`, `pnpm build`, `pnpm test:browser`; the wheel gate; the stored images unchanged.
- [ ] Renders. **Must see:** in `warehouse-symbol`, S1 filled, S2 outlined, L1 with a play mark, L2 with pause bars
  and a filled output square, L3 plain, and B1 as plan 1 draws it. **Must not see:** a warehouse shelf pattern
  anywhere; a small kind covering its node; a line's stand drawn twice.
- [ ] Commit `feat(studio): stands and production lines drawn as small footprints`.

### Task 66 — The Overview lines, the click detail and the selection of the new kinds

**Modify:** `studio/packages/scene/src/map/{overview.ts,describe.ts,overlay.ts}`, `src/index.ts` (`focus`), `test/
{overview,describe,map-items}.test.ts`.

Rules fixed here. Facility lines of the Overview, in natural id order as before; a part with a count of 0 is left out:

| Kind | Line |
|---|---|
| rack, staging area | `<label> · <occupied> / <capacity> occupied`, then ` · <n> reserved` and ` · <n> leaving` |
| dock | `<label> · <truck label> <loaded> / <capacity> loaded` then ` · <vehicle> inside`; or `<label> · no truck` |
| stand | `<label> · <pallet> (<sku>)`, or `<label> · free`, then ` · 1 reserved` when reserved |
| buffer | plan 1's line (plan 1, Task 17) |
| production line | `<label> · producing <sku> · batch <batch id>`; `<label> · awaiting pickup · <pallet> (<sku>)` |
| | `<label> · free` |

A line's SKU and batch are its `batch.sku` and `batch.id`; its pallet and that pallet's SKU are its stand's.

The detail (`describe`), first line `<label> · <kind in words>`, then:

- rack: `Occupied <o> of <c> · reserved <r> · leaving <e>`; `<V> verticals · <S> spans of <P> · sides <sides> · levels
  <heights, one decimal> m`; `By level: <h> m <o> of <n> · ...`; `Serving: vertical <v> by <vehicle>, ...` (refs);
  `Aisle nodes <first six>` with ` and <k> more` (refs); `Vehicles at it: ...` (on its nodes, not under way).
- staging area: the occupancy line; `<R> rows × <C> columns · drop-off from <side> · pick-up from <side>`; one line
  per row, `Row <r>: <o> occupied, <r> reserved` with the zero parts left out, `Row <r>: empty`; vehicles at it.
- dock: `Bed <length> × <width> m`; `Truck <label>: <loaded> of <capacity> loaded` (ref) or `No truck`; `Inside: <v>`
  (ref) or `Inside: nobody`; `Node <id>` (ref); vehicles at it.
- truck: `<label> · truck at <dock label>` (ref); `Loaded <n> of <c>: <sku> <n>, ...`; `Inside: ...`; `Reserved <r>`.
- stand and production line: `Holds <pallet> (<sku>)` or `Free` (a line's from its stand); `Reserved by mission <id>`
  when reserved; a line adds `Status <words> · SKU <sku> · batch <batch id>` (missing parts left out; an unknown state
  printed as recorded) and `Stand <stand id>` (ref).
- buffer: plan 1's lines, unchanged.

Selection: a vehicle's flow arrow is plan 1's, from `positionPoint(origin)` to `positionPoint(destination)`, now with
the points of the new kinds (Task 63); a selected holder or truck has as `related` the vehicles whose mission's
origin or destination is one of its positions, with the vehicles bound for its nodes as before; `focus(<truck id>)`
centres on its dock. Truck ids are selectable (`selectableOf`).

- [ ] Tests (`overview.test.ts`, on `warehouse-sprites`): the lines `R1 · 4 / 24 occupied · 1 reserved · 1 leaving`,
  `SA1 · 2 / 6 occupied · 1 reserved`, `D1 · no truck`, `D2 · T1 4 / 6 loaded · A9 inside`, `S1 · P-7 (A)`,
  `S2 · free · 1 reserved`, `L1 · producing A · batch b-1`,
  `L2 · awaiting pickup · P-20 (B)`, `L3 · free`, and R2's hostile label unchanged in its line.
- [ ] Tests (`describe.test.ts`): R1 has `Occupied 4 of 24 · reserved 1 · leaving 1`, `4 verticals · 2 spans of 2 ·
  sides left, right · levels 0.0, 1.5, 3.0 m`, `By level: 0.0 m 2 of 8 · 1.5 m 1 of 8 · 3.0 m 1 of 8`, `Serving:
  vertical 2 by A12` with ref `A12`; SA1 has `Row 0: 2 occupied` and `Row 1: 1 reserved`; D2 has `Truck T1: 4 of 6
  loaded` with ref `T1`; T1 has `T1 · truck at D2` and `Loaded 4 of 6: A 3, B 1`; L2 has `Holds P-20 (B)`, `Status
  awaiting pickup · SKU B · batch b-2` and `Stand L2s`; a rack of 50 verticals names six aisle nodes and ` and 44
  more`.
- [ ] Tests (`map-items.test.ts`, `overlayFor`): `A10`'s flow from (1.25, -2.0) to (14.25, 0.75); `R1`'s `related`
  `[A10, A11, A12]`; `T1`'s `related` `[A9]`; `focusPoint(model, "T1")` is D2's position.
- [ ] Harness: `?panel=1&frame=warehouse-sprites` and `?detail=R2` show the hostile label as text.
- [ ] `pnpm typecheck && pnpm test`, `pnpm build`; the wheel gate; the stored images unchanged.
- [ ] Commit `feat(studio): Overview lines and readable details for the new kinds`.

### Task 67 — Browser specs and stored images of the new kinds

**Modify:** `studio/browser/map.spec.ts`, `studio/browser/viewer.spec.ts`, `studio/browser/README-baselines.md` (the
list of images and the `git add` command), `CLAUDE.md` (the count of compared canvases).
**Create:** `studio/browser/map.spec.ts-snapshots/{warehouse-symbol,warehouse-true-rack,components-fit,
warehouse-select-vehicle}-chromium-linux.png`.

- [ ] `SHOTS` gains `warehouse-symbol` (`frame=warehouse-sprites&scale=8&x=29&y=-2`), `warehouse-true-rack`
  (`scale=30&x=4&y=0`), `warehouse-select-vehicle` (`scale=8&select=A10`) and `components-fit`
  (`frame=components`); each requires at least 20 pixels of `PALETTE.pallet` and of `rackBand` or `stagingCell` where
  the shot has them. The palette check runs on every browser; the comparison on Linux Chromium only, as before.
- [ ] Panel and detail through the harness: `frame=warehouse-sprites&panel=1` shows R2's hostile label as text and no
  `img` element exists; a click on the D2 line selects `D2`; `detail=D2`, a click on the ref `T1` shows T1's lines.
- [ ] `viewer.spec.ts` with `tests/fixtures/traces/generated/example_components.simtrace`: selecting the rack in the
  entity list shows a detail line starting with `Occupied`; the Overview has one line per facility of the example; a
  seek back to the start and forward again shows the same rack line as before the seek (Review Focus 1 in the
  browser).
- [ ] Make the four images by the README's recipe and run the check step of the recipe: every shot compares, none
  skips. State the residual risk of CI on x86_64 in the report.
- [ ] `pnpm test:browser` on the three browsers locally; the wheel gate.
- [ ] Commit `test(studio): browser specs and stored images of racks, staging areas, docks and trucks`.

### Task 68 — The bench: 100 vehicles and 2,000 rack slots

**Modify:** `studio/bench/glyphs.py`, `studio/bench/README.md`, `specs/research/2026-12-02-warehouse-5-acceptance.md`.

`--workload plant100`, fixed: a network declared by `Explicit`; four racks of 25 spans of 2 places (50 verticals),
both sides, levels (0.0, 1.2, 2.4, 3.6, 4.8), `bay_width` 1.25, `depth` 1.2, `aisle_width` 3.0, so 2,000 slots, 60 %
of them holding a pallet at the start (positions drawn with the stream `bench/fill`); eight stands as line outputs,
refilled by a process of the script 30 s after each pick-up; four staging areas of 3 by 11 with D1's lane zones of
plan 2; four docks whose trucks of capacity 33 arrive when the previous one has departed full; 100 vehicles in three
fleets (40, 40, 20) with a parking area and a charging station each and no battery
(`battery_capacity=None`); `ReservationController` with `StandardTrafficPolicy`; a controller written in the script
whose dispatch slot gives each idle vehicle a mission from a random occupied position its fleet serves (stands to
racks, racks to staging positions, staging positions to the truck at the dock) to a random free position whose
holder's `check_reachable` accepts it, drawn with the stream `bench/dispatch`; horizon 1,800 s. The generator asserts
2,000 rack slots and 100 vehicles, prints the outcome, and exits 1 naming the kind when the run ends with a
`RunFailure`; the default seed is the first from 0 that runs to the horizon, written in the README. `fleet100` and
`lanes1000` run on the new layer since plan 1, Task 17.

- [ ] Generate `plant100`; build the bench page; run `run.mjs chromium` on bigboss with the Metal renderer (the README
  commands), `--shot`; check `softwareRendered` is false.
- [ ] Record in the acceptance file, with the commit, the machine and `webglRenderer`: open time, seek p50 and p95,
  scene p95, `projectP95` and `restOfRenderP95`, for `plant100`, and `fleet100` again beside its 0.18.0 figure.
- [ ] Gate: scene p95 of `plant100` below 16.7 ms. If not, stop and report with a profile; no change beyond the caches
  of P3 and P9 is made in this plan (the retained-sprite fallback of the Studio map design §3 goes to Davide).
- [ ] By eye, on the shot: racks, staging areas and docks distinguishable, no text beyond names and counts.
- [ ] Commit `test(studio): a bench workload of 100 vehicles and 2,000 rack slots`.

### Task 69 — The plant frame (after plan 3; visual)

**Modify:** `tests/fixtures/traces/generate_map_frames.py`, `studio/browser/map.spec.ts`, `studio/harness/render.mjs`.
**Create:** `studio/fixtures/map/plant.json`, `studio/packages/scene/test/plant.test.ts`,
`studio/browser/map.spec.ts-snapshots/plant-fit-chromium-linux.png`.

The kinds of plan 3 are drawn by Tasks 63 to 66 from plan 3's recorded state; this task only records the plant.

- [ ] The generator gains `plant_frame()`, read from the trace of plan 3's example `plant_warehouse.py` (fixture
  `example_plant`, plan 3, Task 49: SR-01 of the companion with the policies written in the example), at the first
  whole second at which its line is not free, a truck is loading, and a rack and a staging area hold pallets;
  `check_plant` asserts those facts. The generator stays within the 120 s of `tests/core/test_map_frame_fixtures.py`;
  if it cannot, the test's timeout is raised and the change listed.
- [ ] `plant.test.ts`: every entity of the plant with a placement is a map item, apart from the line's stand (P11)
  and the truck (P8); the Overview has one line per facility; the frame projects in the same model from a fresh
  `Projector` and from one that projected the `components` frame first.
- [ ] The shot `plant-fit` (labels hidden) and its stored image by the recipe; `plant-fit` and `plant-true` renders.
- [ ] `pnpm test`, `pnpm build`, `pnpm test:browser`, full Python suite; the wheel gate.
- [ ] Renders. **Must see:** the plant's lines on one side, the rack block, the staging areas, the docks with trucks,
  parking and charging below, every element at its place with its fill (design §6.1, §10). **Must not see:** a glyph
  box near the origin; an element away from its node.
- [ ] Commit `feat(studio): a frame of the reference plant`.

### Task 70 — Documentation, the amendment and the acceptance record

**Modify:** `docs/guides/studio-map.md`, `docs/development/studio.md`, `docs/guides/pallets-and-missions.md` (the
rack's recorded state), `CLAUDE.md` (the Studio map paragraph), `CHANGELOG.md` (the unreleased 0.19.0 section, no date
or version change), `specs/2026-11-25-studio-map-design.md`, `specs/2026-12-02-warehouse-design.md` (status line: plan
5 implemented, with the head commit), the acceptance file. **Create:** `docs/assets/studio-map-warehouse.png` (the
`warehouse-symbol` render, labels on).

- [ ] `studio-map.md`: the "Reserved shapes" paragraph replaced by the sprites of the new kinds with the new picture
  and its description, the vehicle table (plan 1, Task 17), the pallet colour rule, the Overview lines and the detail
  of Task 66, what is selectable and what is not (W14), a line's stand drawn as its output (P11), and in "Known
  limits" the measured frame time of `plant100`, the SKU of a carried pallet (P6) and a rack drawn as its outline when
  its recorded state lacks its geometry.
- [ ] `development/studio.md`: a section "The map (0.19)": `map/holders.ts`, the fill cache and why it is sound (P3),
  the static layer of the outlined kinds and its signature (P9), the level of detail of outlined kinds (P2), the
  fixtures `warehouse-sprites`, `components` and `plant`, the shots, and `plant100`.
- [ ] Studio map design: a section at the end, `Amendment for 0.19.0: the new kinds (warehouse plan 5)`, which
  replaces the paragraph "Reserved for 0.19.0" of §5.4 and the first non-goal of §1.3 (each gets a one-line pointer to
  it) and states P1 to P11 (P1, P5 and P7 built by plans 1 and 2), the bench figures and the stored images added.
- [ ] The acceptance file complete: Result (one line per point of design §7, with the task and commit), Recorded
  state, Fixtures and baselines, Bench, Gates, Decisions (P1 to P11, with the maintainer's rulings where given).
- [ ] Gates: every TypeScript and Python gate, `uv run --all-extras zensical build`, `tests/test_docs_links.py`, and
  the wheel gate with `studio/scripts/studio-smoke.mjs <venv>/bin/simulatte chromium required` as well.
- [ ] Commit `docs: the Studio map draws the warehouse; acceptance of plan 5; amendment to the Studio map design`.

**Acceptance (gate):** design §7 and §11 row 5 complete: the plant is legible in Studio, its fill states are drawn
from recorded state, and the frame budget is measured and recorded.

## Self-review

- Spec coverage, design §7: rack with cross bars and per-vertical fill (Tasks 63, 64, on plan 2, Task 24's geometry);
  staging area with dotted outline and filled positions (63, 64); dock as a bracket with its truck and count loaded
  (63, 64, 66); production line with the state of its output, from plan 3's recorded state (63, 65, 69); stand as a
  small footprint (63, 65; the buffer is plan 1, Task 17's); pallets only as position fill and vehicle mark (64, 65,
  global constraints; the vehicle mark is plan 1's); one Overview line and a detail per new facility (66); no new
  panels (W10, constraints); frame budget for 100 vehicles and 2,000 slots measured and recorded (68, 70); W14
  (constraints, 63, 66); §10 "Studio shows the plant with fill states" (69); fixtures, baselines and packaging (62 to
  69, the wheel gate); documentation and the amendment (70). Task 61 was folded into plan 2, Task 24.
- Types: `FacilityKind`, `Fill`, `RackShape`, `StagingShape`, `DockShape`, `TruckItem`, `LineBatch`, `LineShape`,
  `HolderFills`, `positionIndex`, `rackGroups`, `rackBands`, `truckBox`, `drawOutlinedFrame`, `drawOutlinedFill`,
  `lineMark`, `OUTLINE_MIN_PX`, `CELL_MIN_PX` are defined once (Tasks 63 to 65) and used under these names after;
  `positionPoint`, `holderOf`, `MissionRef` and `drawSmall` are plan 1, Task 17's, extended here.
- Review Focus: 1 (Tasks 63, 67), 2 and 3 (63), 4 (63, 64), 5 (64, 68).
- Proportion: signatures, fixed rules, test names and assertions, commands; no bodies.
