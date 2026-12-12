# Warehouse plan 5: Studio — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written on 2026-12-02 from the approved design, while plan 3 was being written, and brought in line with
plan 3 afterwards: the recorded state of `production_line` drawn here is plan 3's (Task 40). Tasks 62 to 68 and 70 are implemented on `feature/warehouse-studio` (stage 7), Task 69 waited for plan 3 and is carried out by stage 7b, and Task 61
was folded into plan 2. Amended on 2026-12-05 by stage 7 against the code at a8015033 (the audit's findings A1 to A13, B1 to B8 and C1 to C7, recorded in the stage 7 result note). Amended again on 2026-12-07 by stage 7b, after the branch was rebased onto plan 3 as built (`c83a3579`): see "Amendment of 2026-12-07" at the end; Task 69 is carried out by stage 7b.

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
Task 69 needs plan 3; it was deferred in stage 7 and is carried out by stage 7b on plan 3 as built.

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

**Follows:** plan 2, Task 32. Task 69 also follows plan 3, Task 49 (built at `c83a3579`; stage 7b). **Followed by:** nothing in this release's plans.

## Global Constraints

- All constraints of plans 1 and 2 hold. Tasks are numbered 61 to 70. One conventional commit per task, with that
  task's files only, signed with the host key; no attribution or session trailer. Linear history; no merge, tag,
  version change or push.
- Task 62 creates `specs/research/2026-12-02-warehouse-5-acceptance.md` (headings: Result, Recorded state, Fixtures
  and baselines, Bench, Gates, Decisions). Every changed expectation, re-pinned digest, regenerated fixture and
  regenerated image is listed there with its cause (task number and design item).
- The viewer never reduces events. Everything the map, the panel and the detail show is a function of `frame.state`,
  `frame.layout`, `frame.time` and the constants of an entity, read from `frame.state` (a truck is created during the
  run and is not in `frame.initialState`; Studio map design, goal 6). A frame reached
  by a seek draws what the same frame reached by playing draws.
- Pallets and missions are not entities (W14). Nothing in the map model has one item per pallet or per mission: a
  pallet is the fill of the position that holds it and the mark on the vehicle that carries it; a mission is a field
  of its vehicle. No position and no pallet is selectable.
- No new panel and no new dock entry (W10). The Overview panel and the Inspector's detail get lines, nothing else.
- A missing or malformed field means "not known": the map draws what it can and the panel and the detail omit the
  rest. A recording with a field missing, and a recording of 0.18.0, draw without error.
- The public API of `@simulatte/scene` stays (the list in the Studio map plan's constraints). Fields and exports are
  added and `FacilityItem.kind` widens; the reserved `PALETTE` entries `rack`, `staging` and `dock` are removed
  (`PALETTE` is not in the pinned list); `pallet` exists since plan 1.
- Offline player rules: one script, no `eval`, no remote asset or font, sprites drawn with PixiJS primitives. Trace
  labels reach the DOM only through `textContent`, and reach the canvas only as Pixi `Text` set from strings.
- Every colour comes from `draw/palette.ts`, every pixel size from `map/model.ts` or `draw/`. A pallet is always drawn
  in `PALETTE.pallet`, which equals `PALETTE.load`; no other element uses that colour. State is never shown by colour
  alone (Studio map design §1.4): free, occupied and reserved differ by shape (empty, filled, outlined).
- Figures of an item with a rotation other than 0 (R2, the docks) are compared to 1e-9; those of R1 (rotation 0,
  dyadic numbers) are exact.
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
  recipe of `studio/browser/README-baselines.md`, run with `--platform linux/arm64` in place of the
  `linux/amd64` of its command block (the native Playwright 1.64.0 container on this machine; amd64 under qemu fails
  on Apple Silicon), and lists it with its cause. An image whose shot the task does not mean to change must pass unchanged.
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
  spans `aisle_width / 2` on each side and `depth` more on each side that has slots: the split between the aisle and the rack's depth cannot be derived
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
  `trace/src/trace.ts`). A seek replays from a chunk snapshot and yields new objects, and so does a forward cursor that enters another chunk
  (the replay restarts from that chunk's snapshot; chunks hold 2,000 events in the example fixture), so the cache
  misses at each chunk boundary and recomputes: nothing invalidates it explicitly. Equal content in a new object recomputes, which is correct and only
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
  glyph is not drawn, like an order's (M24; plan 2, Task 22 puts it in `UNPLACEABLE`). Selectable means through its
  dock's item: a pick inside `truckBox` of the dock selects the truck (Task 64), and the truck id is in
  `selectableOf` (Task 66); a truck is never an item of its own. The `coordinator` entity is not
  drawn either (plan 1, Task 17).
- **P9.** The static layer gains the frames of the outlined kinds (rack bands and cross bars, staging outlines and
  empty cells, dock brackets). Its signature gains `staticGeneration(model)`, the count of builds of the static geometry of the `Projector` (a new
  layout object, or constants that differ), instead of the geometry, so the signature costs the same for 2,000 slots
  as for none. The generation reaches the scene outside the compared model (a `WeakMap` filled by `project`), so equal
  frames from different `Projector`s stay equal.
- **P10.** The new kinds get their own hand-built fixture, `warehouse-sprites`, so that the `sprites` fixture and its
  stored image stay as they are.
- **P11.** A production line and its stand share a node (plan 3, Task 38 puts the stand `stand-L<i>` and the line
  `line-L<i>` of index `<i>` on node `L<i>`; the form `<kind>-<n>` with an integer `n` is refused as an entity name;
  node and zone ids use `:`, position ids `/`). Both are placed `beside` that node by the layout, each at its own
  point; the map ignores the stand's placement and draws its output square on the line's node.
  The stand named by a line's `stand` constant is drawn as that line's output square, part of the line item, and is
  not an item of its own, as a truck is part of its dock; its pallet shows in the line's fill, Overview line and
  detail. A stand that no line names is drawn as a stand. A line's stand is a real placed entity, so the model lists it in
  `MapModel.parts` and the scene and `pickMap` skip its plain glyph, which would otherwise draw it a second time.

## Facts the tests rely on: the `warehouse-sprites` fixture

Hand-built by `warehouse_sprites_frame()` in `tests/fixtures/traces/generate_map_frames.py` (Task 62), no simulation;
time 50.0; a row along y = 0 joined by two-way strips. Coordinates in metres, placements given as position, rotation
in degrees and footprint width by depth. These placements are written by hand: for a node inside a straight row the
layout's rule would place a facility above it (+y). The generator says so in a comment. A node is an entity of the
frame's state under its id, so no facility id is a node id; a node or zone id with a separator uses `:` (as the zones
`row:0` and `corridor:M1`), position ids keep `/`; the ids below have no separator. Bindings the generator writes:
`R1:aisle/<i>`, `SA1:positions/<r * columns + c>`, `SA1:access/<2r>` (start access) and `SA1:access/<2r + 1>` (end
access), and `<id>:node` for every other facility; each target's `node_ids` lists the nodes in that order, positions
before access (`staging.py`, `layout/binding.py`). In `initialState` every map of a holder is empty, `D1.truck` and
`D2.truck` are null and the lines are `free`; `T1` is in `state` only (a truck is created during the run).

- **Rack `R1`:** aisle nodes `R1a0` to `R1a3` at x = 0, 1.25, 2.5, 3.75; 2 spans of 2 places, sides left and right,
  levels (0.0, 1.5, 3.0), `bay_width` 1.25, `depth` 1.0, `aisle_width` 3.0, capacity 24 (plan 2's index
  `(vertical * S + s) * L + level` with `S` sides, `L` levels and `s` the index of the side in the recorded `sides`;
  for R1, `(vertical * 2 + side) * 3 + level` with side 0 left). Placement (1.875, 0.0), 0, 5.0 by 5.0; its target
  `outline` is plan 2 Task 24's: (-0.625, -2.5), (4.375, -2.5), (4.375, 2.5), (-0.625, 2.5). `pallets` at `R1/0`,
  `R1/1`, `R1/5`, `R1/12` (SKUs A, A, B, A); `reserved` `R1/7`; `exits` `R1/12`; `serving` `{R1/12: A12}`.
- **Rack `R2`:** label `</script><img src=x onerror=alert(1)>`; aisle nodes `R2a0` to `R2a2` at (8, 0), (8, 1.25),
  (8, 2.5); heading 90; one place per span, side left only, level (0.0,), `bay_width` 1.25, `depth` 1.0,
  `aisle_width` 3.0, capacity 3, empty. Its outline is (9.5, -0.625), (9.5, 3.125), (5.5, 3.125), (5.5, -0.625) (a side
  without slots still spans half the aisle), so the placement is (7.5, 1.25), 90, 3.75 by 4.0 and the aisle line is
  `depth / 2` from the placement's centre, toward the side without slots.
- **Staging area `SA1`:** 2 rows by 3 columns, `pitch` (1.25, 0.75), `margin` (0.25, 0.125) (the defaults, pitch (1.2,
  0.8) and margin (0.2, 0.0), give 4.1 by 1.55); position nodes `SA1p<r><c>` at x = 13.0, 14.25, 15.5 and y = 0.0 (row
  0), 0.75 (row 1); access nodes `SA1s<r>` (start) at x = 11.75 and `SA1e<r>` (end) at x = 16.75 of each row; drop-off
  `start`, pick-up `end`; capacity 6; outline (12.125, -0.5), (16.375, -0.5), (16.375, 1.25), (12.125, 1.25); placement
  (14.25, 0.375), 0, 4.25 by 1.75 (plan 2 Task 25's outline case moved by 12 m). `pallets` at `SA1/0`, `SA1/1`;
  `reserved` `SA1/4`.
- **Docks:** `D1` at node `D1n` (22, 0) and `D2` at `D2n` (28, 0), each `length` 13.6, `width` 2.4, placement 6.8 m
  below its node, rotation 270, 13.6 by 2.4. `D1.truck` null; `D2.truck` `T1`: capacity 6, `pallets` at `T1/0` to
  `T1/3` (SKUs A, A, A, B), `inside` `A9`.
- **Stands:** `S1` at node `S1n` (34, 0) holding `P-7` (SKU A); `S2` at `S2n` (36, 0), free, `reserved` `{S2/0: m-4}`;
  both placed 1.5 m below their node, 1.0 by 1.0.
- **Buffer `B1`:** at node `B1n` (40, 0), placement (40, -1.5), 1.0 by 1.0, capacity 5, `pallets` at `B1/0` to `B1/2`
  (SKUs A, A, B); drawn by plan 1's rules.
- **Production lines:** `L1`, `L2`, `L3` (`index` 1 to 3) at nodes `L1n`, `L2n`, `L3n` (46, 0), (52, 0), (58, 0)
  (plan 3 names a line's node `L<i>`; the fixture's line has that id, so its node is `L<i>n`), placed 1.5 m below, 4.0
  by 1.5, with the stands `L1s`, `L2s`, `L3s` on the same nodes as their `stand` (a real layout names them
  `stand-L<i>`); `L1s` to `L3s` have placements of their own (stands, 1.0 by 1.0), as a real layout gives them. `L1`:
  `state` `producing`, `batch` `{id: b-1, order: o-1, sku: A, quantity: 3, produced: 1}`, `since` 45.0, `until` 55.0,
  `L1s` free. `L2`: `awaiting_pickup`, `batch` `{id: b-2, order: o-1, sku: B, quantity: 2, produced: 1}`, `since`
  48.0, `until` null, `L2s` holding `P-20` (SKU B) at `L2s/0`. `L3`: `free`, `batch` null, `since` 0.0, `until` null,
  `L3s` free.
- **Row nodes between `B1n` and the lines:** `Q1` to `Q4` at x = 41.0, 42.25, 43.5, 44.75 on y = 0, joined to the row.
- **Vehicles** (fleet `F`, length 1.2, width 0.6): `A9` at `D2n`, `SERVICE`, mission `{id: m-9, pallet: P-40, origin:
  SA1/2, destination: T1/3, state: leaving}`, no pallet; `A10` moving on an arc of the row, pallet `P-30`, mission
  `{m-1, P-30, R1/9, SA1/4, loaded_travel}`; `A11` at rest at a node of the row, `UNLOADED_TRAVEL`, mission `{m-2,
  P-31, R1/3, SA1/5, unloaded_travel}`; `A12` at `R1a2`, `SERVICE`, mission `{m-3, P-32, R1/12, SA1/3, picking_up}`;
  `A13` at `Q1`, `CHARGING_WAIT`; `A14` at `Q2`, `OPERATIONAL_WAIT`; `A15` at `Q3`, `TRAFFIC_WAIT` with `wait`
  `{since: 47.0, node: R1a1, resources: [R1a1], blockers: [A14]}`, no mission and no route, so no route of A13 to A16
  ends on a node of R1 (it would join R1's `related`); `A16` at `Q4`, `IDLE`.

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
0)); `warehouse-true-dock` (30, at (28, -6): y from -14.33 to 2.33 on the 500 px canvas, so D2 with D2n and A9 is whole); `warehouse-select-vehicle` (8, select `A10`); `components-fit`
(components, fit); `components-true` (components, 30, centred on the rack's placement). Task 69 adds `plant-fit` and
`plant-true`. The controller shows Davide the renders of Tasks 64 and 65.

---

### Task 61 — The rack records its drawing geometry: folded into plan 2, Task 24

`bay_width`, `depth` and `aisle_width` are constants of the rack's recorded state from plan 2, Task 24 (P1), whose
tests check them in the snapshot and the trace's initial state; plan 2, Task 31 checks that no event touches them. No
digest or fixture moves for them. The acceptance file is created by Task 62. Nothing is left here.

### Task 62 — The new fixtures and shots

**Create:** `specs/research/2026-12-02-warehouse-5-acceptance.md`, `studio/fixtures/map/warehouse-sprites.json`.
**Modify:** `tests/fixtures/traces/generate_map_frames.py`, `studio/harness/render.mjs` (the shots above),
`studio/packages/scene/test/fixtures.test.ts`.

The vehicles of 0.19.0 (the eight states, `pallet`, `mission`, `MissionRef`, `holderOf`, the Overview vehicle line and
the detail's second line) and the glyph rule of the `coordinator` and the `truck` are plan 1, Task 17's and plan 2,
Task 22's; this task builds the fixtures that the next tasks draw.

The generator: `warehouse_sprites_frame()` builds the fixture of "Facts the tests rely on", with nodes, strips,
bindings and targets in the order stated there (`node_ids`, and `outline` for outlined kinds), placements and initial
state (a truck is in `state` only), as `sprites_frame()` does; `schema_version` `"1.2"` (a fixture's layout has no
`algorithms`, so no placement name is written). The components frame stays the one plan 2, Task 31 built, at 1340 s
(`check_components`); this task adds to `check_components` the fact that at least two rack verticals hold a pallet, and
`components.json` is not regenerated unless that addition changes it (then the change is listed in the acceptance file
with its cause).

- [ ] Tests (`fixtures.test.ts`): both fixtures load; every vehicle of `warehouse-sprites` projects by plan 1's rules
  (`A10` loaded with `P-30`, `A13` `waiting to charge`), so that the facts above are the ones the next tasks read.
- [ ] Create the acceptance file with its headings.
- [ ] Implement; `pnpm typecheck && pnpm test`; `tests/core/test_map_frame_fixtures.py`; full suite; the wheel gate;
  the stored images unchanged.
- [ ] Commit `test(studio): the warehouse-sprites fixture, the components frame and their shots`.

### Task 63 — The map model of the new kinds and the fill cache

**Create:** `studio/packages/scene/src/map/{holders.ts,fill.ts}`,
`studio/packages/scene/test/{fill,map-holders}.test.ts`.
**Modify:** `studio/packages/scene/src/map/{model.ts,facilities.ts}`, `src/project.ts`, `src/index.ts` (exports and
the sprite rule below), `src/draw/{facility.ts,pick.ts}` (`DRAWN`), `studio/packages/scene/test/components.test.ts`
(including its header comment, lines 8 to 13, which says the new kinds are not drawn), `test/map-items.test.ts`,
`test/describe.test.ts`.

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
// FacilityItem: kind becomes FacilityKind; `fill` (plan 1's { occupied, capacity }) widens to
fill: Fill | null;          // holders with positions; null for parking, charging and docks, and when not recorded
shape: Shape | null;
// `stock` stays, equal to `fill.skus` and null with it
// MapModel gains the ids that are part of another item (the stand of a line, P11), with their owner:
parts: readonly { id: string; of: string }[];
// StaticMap.bindings becomes facility id -> field -> node ids by index. StaticMap gains `generation: number`,
// which counts the builds of the static geometry of a Projector (a new layout object, or constants that differ).
// It reaches the scene outside the compared model: backed by a WeakMap that `project` fills,
export function staticGeneration(model: MapModel): number;
// map/fill.ts
export class HolderFills {
  fill(id: string, fields: Fields): Fill | null;
  rack(id: string, fields: Fields, sides: number, levels: number, verticals: number): Uint16Array;
  retain(ids: ReadonlySet<string>): void;   // drops every other entry
  readonly computed: number;                // fills computed so far, for tests
}
export function positionIndex(holder: string, position: string, capacity: number): number | null;
// plan 1's one-argument `positionIndex(text)` in map/model.ts is replaced by this one; its two callers (`positionPoint`
// and `bufferFill`) use it
// plan 1's positionPoint (map/model.ts, plan 1, Task 17) gains the kinds below
// draw/facility.ts
export const DRAWN: ReadonlySet<FacilityKind>;   // kinds with a sprite: buffer, parking_area, charging_station here
```

Rules fixed here. `indexBindings` reads `<id>:<field>` and `<id>:<field>/<i>` for the fields `node`, `aisle`,
`positions`, `access`, `input_bays`, `output_bays`; `FacilityItem.nodes` is the fields in the order `node`, `aisle`,
`positions`, `access`, `input_bays`, `output_bays`, each by index, every node once (the order of the target's
`node_ids`). `positionIndex` accepts exactly `"<holder>/<n>"` with `n` a decimal integer (no sign, no leading zero),
`0 <= n < capacity`; anything else is null and the key is ignored. `Fill`: `occupied` counts valid `pallets` keys,
`reserved` valid `reserved` keys not occupied, `leaving` valid `exits` keys that are occupied; `skus` from `skus` for
occupied positions; null when `capacity` is not a positive integer (a buffer of capacity 0 or of a capacity that is
not an integer now has no fill). `HolderFills` is a field of `Projector` (`#fills`); an entry for an id is reused
while `fields.pallets`, `fields.reserved`, `fields.exits` and `fields.capacity` are identical (`===`) to those it was
computed from (P3); `project` calls `retain` with the ids of the frame at its end. Rack geometry (the aisle points by
vertical and the bands) and staging cells depend on the layout and the constants of the initial state only: they are
built once per layout object into `StaticMap`, with the constants they used, and rebuilt when those differ, which
increments `StaticMap.generation`. `count` (under the name on the map): rack, staging area, buffer `<occupied> /
<capacity>`; dock `<loaded> / <capacity>` of its truck, `""` without one; stand and production line `""`. A dock's
truck is `state[dock.truck]` when that entity has kind `truck`, else null. A line's shape reads plan 3's fields; its
`stand` is `state[line.stand]` when that entity has kind `stand`, and its `output` is that stand's fill. Kinds that
are items: those of `FacilityKind` with a position; a `truck` is part of its dock (P8) and a stand named by a line is
part of that line (P11): `MapModel.parts` lists it, the scene and `pickMap` skip its glyph, and `selectableOf` holds
it, so that the line's `Stand <id>` is a ref whose detail is the stand's and whose focus is the line. Until its drawing
exists a new kind keeps the plain glyph: the scene and `pickMap` treat as sprites only the items whose kind is in
`DRAWN` (`draw/facility.ts`; `buffer`, `parking_area` and `charging_station` in this task), and the glyph of every other
item is drawn and picked as before (otherwise `drawFacility` would draw it as a charging station). Task 64 adds `rack`,
`staging_area` and `dock` to `DRAWN`, Task 65 `stand` and `production_line`. `positionPoint`: a rack slot is the centre
of its vertical's cell on its side, measured from the aisle line (the line through the aisle nodes, along the
placement's rotation; left is the rotation turned by +90 degrees): along the aisle node, across at `aisle_width / 2 +
depth / 2` on the left, the negative of it on the right. The aisle line is the placement's centre line for a rack with
both sides, and `depth / 2` from it toward the side without slots for a rack with one. A staging position is its node;
a stand position the item's centre, or the output square's centre for a line's stand (Task 65); a truck position its
dock's centre; a buffer position as plan 1 has it; null otherwise.

- [ ] Tests (`map-holders.test.ts`, on `warehouse-sprites`): `R1` fill `{capacity 24, occupied 4, reserved 1, leaving
  1}`, `perVertical` `[3, 0, 1, 0]`, `skus` `{A: 3, B: 1}`, `serving` `[{vertical: 2, agv: A12}]`, `aisle` the four
  nodes, `count` `4 / 24`; `R2` one side, rotation pi/2, `count` `0 / 3`, label unchanged; `SA1` fill occupied 2,
  reserved 1, `cells[4]` (14.25, 0.75), `cell` along 1.0 and across 0.6 (to 1e-9), `count` `2 / 6`; `D1` truck null,
  `count` `""`; `D2` truck `{id T1, capacity 6, inside A9}`, fill occupied 4, `count` `4 / 6`; `S1` occupied 1, `S2`
  reserved 1; `B1` `count` `3 / 5`; `L1` `state` `producing` with batch `b-1` of SKU A, `until` 55.0, output free;
  `L2` `awaiting_pickup` with output occupied 1 (`P-20`, SKU B); `L3` `free`; `L1s` to `L3s` are no items of their own
  and are in `parts` with their line as owner; `positionPoint` of `R1/9` is (1.25, -2.0), of `R2/1` (6.0, 1.25) (to
  1e-9), of `SA1/4` (14.25, 0.75), of `T1/2` D2's centre, of `R1/99` null.
- [ ] Review Focus 2 and 3: with `T1` deleted from the state, `D2.truck` is null and nothing throws; with `D1.truck`
  set to `"ghost"`, null; `R1.pallets` with the keys `R1/x`, `R2/0`, `R1/24` and `__proto__` added gives the same
  fill.
- [ ] Review Focus 4: `R1` without `bay_width`, `depth` and `aisle_width` has them null and keeps its fill; the frozen
  0.18.0 frame (`loadFrozen()`) and `sprites` project as before.
- [ ] Tests (`fill.test.ts`): projecting one frame twice computes each fill once (`computed`); a frame whose
  `R1.pallets` is replaced by an equal copy computes `R1` again and gives an equal fill; a frame without `T1` drops
  its entry; `staticGeneration` of the model of a fresh `Projector` and of one that projected another layout first
  differ in no compared field (`toEqual` on the models holds), and it increments when the layout object changes.
  Review Focus 1: on `tests/fixtures/traces/generated/example_components.simtrace` through
  `trace.replay().prepare(cursor)` (the public call that `Session` uses), for twenty cursors inside one chunk (2,000
  events per chunk in this fixture), then back to the third, then forward again, the rack's fill from one `Projector`
  equals that of a fresh `Projector` at each cursor, and the cursors that touched no rack position computed nothing; a
  cursor that crosses a chunk boundary recomputes every fill, since the replay restarts from the chunk's snapshot.
- [ ] `components.test.ts` (plan 2's): every entity of the new kinds with a placement is an item, the truck at the
  dock is its `truck`; the items of the other kinds, the glyphs and the links equal those of the frame without the new
  kinds. Three assertions of the file change and are listed in the acceptance file: line 50 (no facility of a new kind),
  lines 53 to 59 (the whole model equal to the frame without the new kinds, which also compares vehicles' goals and
  labels) and lines 67 to 74 (the Overview lists chargers and parking only; it now lists Dock, Line output, Rack and
  Staging too, in the generic form `<label> · <count> · <skus>` until Task 66).
- [ ] `describe.test.ts` (new test, on `warehouse-sprites`; its existing cases have no `A10`): `A10`'s second line has
  the refs `R1` and `SA1`.
- [ ] Implement; `pnpm typecheck && pnpm test`; the wheel gate; the stored images unchanged.
- [ ] Commit `feat(studio): racks, staging areas, docks, trucks, lines, stands and buffers in the map model`.

### Task 64 — Drawing racks, staging areas, docks and trucks (visual)

**Create:** `studio/packages/scene/src/draw/holders.ts`, `studio/packages/scene/test/holders-draw.test.ts`.
**Modify:** `studio/packages/scene/src/index.ts` (layers, static signature, labels), `src/draw/{palette.ts,
facility.ts,pick.ts}` (`DRAWN` gains `rack`, `staging_area` and `dock`; the header comment of `pick.ts`, lines 8 to 11,
says the new kinds are not drawn), `test/pick.test.ts`.

**Interfaces (produces):**

```ts
export const OUTLINE_MIN_PX = 8;
export const CELL_MIN_PX = 3;
export interface RackGroup { from: number; to: number; occupied: number; total: number; }   // verticals [from, to)
export function rackGroups(shape: RackShape, scale: number): RackGroup[];
export function rackBands(item: FacilityItem): { side: "left" | "right"; corners: readonly Point[] }[];
export function truckBox(item: FacilityItem): Rect;   // `Rect` of draw/facility.ts; a truck has no mark or holds
export function drawOutlinedFrame(g: Graphics, item: FacilityItem, scale: number, detail: Detail): void; // static
export function drawOutlinedFill(g: Graphics, item: FacilityItem, scale: number, detail: Detail): void;  // per frame
// palette.ts: pallet (= load, exists since plan 1), rackBand, rackFrame, stagingOutline, stagingCell, dockBracket,
// truck, truckOutline; the reserved entries rack, staging and dock are removed (PALETTE is not in the pinned list)
```

Rules fixed here. `facilityBox` of an outlined item is its footprint at both levels, each side at least
`OUTLINE_MIN_PX` pixels, centred, with no fan-out offset (P2). Rack: one band per side present, from `aisle_width / 2`
to `aisle_width / 2 + depth` across, measured from the aisle line (the line through the aisle nodes, along the
placement's rotation; left is the rotation turned by +90 degrees), along the outline. The aisle line is the
placement's centre line for a rack with both sides, and `depth / 2` from it toward the side without slots for a rack
with one. A cross bar at every vertical boundary (each cell `bay_width` long, centred on the projection of its aisle
node), twice as thick at a span boundary. `rackGroups` merges consecutive verticals into groups of `k = ceil(CELL_MIN_PX
/ (bay_width * scale))` (1 when that is at most 1), the last group shorter; `total` is the group's verticals times
sides times levels. At symbol level each group is filled in both bands to `occupied / total` of the band's depth, from
the back edge toward the aisle. At true size each cell of each band is split across its depth into one stripe per
level, level 0 nearest the aisle: occupied filled with `PALETTE.pallet`, reserved outlined in it, free empty; a leaving
slot is drawn as occupied. Without the constants of P1 the band is the whole outline on both sides and cells follow the
aisle nodes. Staging area: a dotted outline of its footprint (2 px dashes, 3 px gaps); a cell of `cell` size centred on
each position node, filled, outlined or empty as a rack stripe; at symbol level, when a cell would be smaller than
`CELL_MIN_PX`, no cells and a bar along the footprint's lower edge filled to `occupied / capacity`. Dock: a bracket of
three sides of its footprint, open on the side of its node, 3 px wide. Truck: `truckBox` is the dock's footprint inset
by 10 % of the bed's width (`shape.width`, the footprint's `depth`) on every side; outlined, with a load bar from its
closed end filled to `loaded / capacity` of its length. The nodes of an outlined kind stay drawn at true size: only
the small kinds, whose bay square covers their node, and parking and charging hide it (`boundToSprite`). Layers: the
frames and the empty cells (`drawOutlinedFrame`) go into the cached static layer after the floor; the signature gains
`staticGeneration(model)` and the merge factor of each rack, beside the strips' geometry, which stays, and not the
geometry of the frames (P9). Fills, trucks and selection outlines are drawn per frame, after the held tint and before
the other facilities. Texts: the name above and the count below, at both levels. Picking, in order: vehicles; trucks
(`truckBox`); the small kinds; parking and charging; the outlined kinds by their box.

- [ ] Tests (`holders-draw.test.ts`): `rackBands(R1)` left corners (-0.625, 1.5), (4.375, 1.5), (4.375, 2.5), (-0.625,
  2.5) and right (-0.625, -2.5), (4.375, -2.5), (4.375, -1.5), (-0.625, -1.5) (exact); `rackBands(R2)` one band with
  corners (6.5, -0.625), (6.5, 3.125), (5.5, 3.125), (5.5, -0.625), to 1e-9 (the rotation is pi / 2, not exact);
  `rackGroups(R1, 8)` four groups of one with occupied `[3, 0, 1, 0]` and total 6; `rackGroups(R1, 2)` `[{from 0, to 2,
  occupied 3, total 12}, {from 2, to 4, occupied 1, total 12}]`; a rack of 50 verticals at scale 2 gives 25 groups, at
  scale 0.5 ten groups of 5; `truckBox(D2)` 13.12 by 1.92 at D2's centre (to 1e-9); a dock bracket's open side contains
  its node; the nodes of R1, SA1 and D2 are drawn at true size (not in `boundToSprite`).
- [ ] Tests (`pick.test.ts`) at scale 30 and 8: D2's centre hits `T1`; (29.1, -6.8) hits `D2` (outside the truck, x
  27.04 to 28.96, inside the dock, 26.8 to 29.2); a point of R1's left band hits `R1`; a vehicle standing in R1's aisle
  is hit before `R1`; a point inside SA1's outline between cells hits `SA1`; at scale 0.5 `facilityBox(R1)` is 8 by 8
  px centred on R1's placement (its true size there is 2.5 px), and `hitsFacility` of that box accepts a point 2 px
  outside the true outline and refuses one 5 px outside (through the box, not `pickMap`: at that scale a vehicle
  symbol covers the rack).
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
their name. `DRAWN` gains `stand` and `production_line`.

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
centres on its dock. Truck ids are selectable (`selectableOf`), and so is the id of a line's stand (`MapModel.parts`; its focus is the line).

- [ ] Tests (`overview.test.ts`, on `warehouse-sprites`): the lines `R1 · 4 / 24 occupied · 1 reserved · 1 leaving`,
  `SA1 · 2 / 6 occupied · 1 reserved`, `D1 · no truck`, `D2 · T1 4 / 6 loaded · A9 inside`, `S1 · P-7 (A)`,
  `S2 · free · 1 reserved`, `L1 · producing A · batch b-1`,
  `L2 · awaiting pickup · P-20 (B)`, `L3 · free`, and R2's hostile label unchanged in its line.
- [ ] Tests (`describe.test.ts`): R1 has `Occupied 4 of 24 · reserved 1 · leaving 1`, `4 verticals · 2 spans of 2 ·
  sides left, right · levels 0.0, 1.5, 3.0 m`, `By level: 0.0 m 2 of 8 · 1.5 m 1 of 8 · 3.0 m 1 of 8`, `Serving:
  vertical 2 by A12` with ref `A12`; SA1 has `Row 0: 2 occupied` and `Row 1: 1 reserved`; D2 has `Truck T1: 4 of 6
  loaded` with ref `T1`; T1 has `T1 · truck at D2` and `Loaded 4 of 6: A 3, B 1`; L2 has `Holds P-20 (B)`, `Status
  awaiting pickup · SKU B · batch b-2` and `Stand L2s` as a ref whose detail is the stand's and whose focus is `L2`; a rack of 50 verticals names six aisle nodes and ` and 44
  more`.
- [ ] Tests (`map-items.test.ts`, `overlayFor`): `A10`'s flow from (1.25, -2.0) to (14.25, 0.75); `R1`'s `related`
  `[A10, A11, A12]` (no other vehicle of the fixture has a mission or a route ending on a node or a position of R1); `T1`'s `related` `[A9]`; `focusPoint(model, "T1")` is D2's position.
- [ ] Harness: `?panel=1&frame=warehouse-sprites` and `?detail=R2` show the hostile label as text.
- [ ] `pnpm typecheck && pnpm test`, `pnpm build`; the wheel gate; the stored images unchanged.
- [ ] Commit `feat(studio): Overview lines and readable details for the new kinds`.

### Task 67 — Browser specs and stored images of the new kinds

**Modify:** `studio/browser/map.spec.ts` (including its header, line 4, which gives the count), `studio/browser/viewer.spec.ts`,
`studio/browser/README-baselines.md` (the list of images, the count and the `git add` command), `CLAUDE.md` (the count
of compared canvases), `CONTRIBUTING.md` (line 63) and `docs/development/studio.md` (its screenshot section, lines 234
and 243). The count of compared canvases becomes eleven: the seven of the Studio map plus the four of this task.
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
- [ ] Make the four images by the README's recipe, run with `--platform linux/arm64` in place of the `linux/amd64` of
  its command block (the README's next paragraph says why: amd64 under qemu fails on Apple Silicon; Docker runs here
  and `mcr.microsoft.com/playwright:v1.64.0-noble` is present), and run the check step of the recipe: every shot
  compares, none skips. State the residual risk of CI on x86_64 in the report.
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
`lanes1000` run on the new layer since plan 1, Task 17. The fleet layer imposes these rules, which the script keeps:
a vehicle left idle on a service node fails the round (rule `stay_on_service_node`, `coordinator.py`), and every aisle
node, position, access node, junction, stand node and dock node is a service node, so the controller needs a rest slot
(`NearestParking`) and parking places for a whole fleet, beside the dispatch slot; the origin must be asked too, not the
destination only (a pick-up above the floor needs `AGVType.lift`, a row in use answers `lane_blocked` or
`lane_conflict`; the stock slots ask both); levels up to 4.8 m need `lift` on the types that serve racks, and
`ReservationController` needs `length` and `min_gap`; staging rows are one zone per row with both access nodes as
members, a junction with three or more neighbours (R11), no row joined to another and one area per node (stage 4
result, "Interfaces of later plans"); `truck.depart()` raises while a vehicle is inside or a position is reserved, so
the script departs a full truck after the last drop-off's service has ended. A workload is a function `(path, until,
seed)` and an entry of `WORKLOADS` in `studio/bench/glyphs.py` (name to function, seconds, seed).

- [ ] Generate `plant100`; build the bench page; run `run.mjs chromium` on bigboss with the Metal renderer (the README
  commands), `--shot`; check `softwareRendered` is false.
- [ ] Record in the acceptance file, with the commit, the machine and `webglRenderer`: open time, seek p50 and p95,
  `renderP95` (the scene p95), `projectP95` and `restOfRenderP95`, for `plant100`, and `fleet100` again beside its figure
  of plan 1, Task 17 (the 0.18.0 figure is of another workload of that name; the result keys are `openMs`,
  `coldSeekP50/P95`, `warmSeekP50/P95` and `renderP95`).
- [ ] Gate: scene p95 of `plant100` below 16.7 ms. If not, stop and report with a profile; no change beyond the caches
  of P3 and P9 is made in this plan (the retained-sprite fallback of the Studio map design §3 goes to Davide).
- [ ] By eye, on the shot: racks, staging areas and docks distinguishable, no text beyond names and counts.
- [ ] Commit `test(studio): a bench workload of 100 vehicles and 2,000 rack slots`.

### Task 69 — The plant frame (after plan 3; visual) (deferred in stage 7; carried out by stage 7b)

**Modify:** `tests/fixtures/traces/generate_map_frames.py` (its docstring names the new fixture and check),
`studio/browser/map.spec.ts` (its header gives the count), `studio/harness/render.mjs`, `studio/browser/README-baselines.md`
(the list of images, the count and the `git add` command), and the count of compared canvases, eleven to twelve, in
`CLAUDE.md`, `CONTRIBUTING.md` and `docs/development/studio.md`.
**Create:** `studio/fixtures/map/plant.json`, `studio/packages/scene/test/plant.test.ts`,
`studio/browser/map.spec.ts-snapshots/plant-fit-chromium-linux.png`.

The kinds of plan 3 are drawn by Tasks 63 to 66 from plan 3's recorded state; this task records the plant, and one
drawing rule moves with it (item 11 of the amendment below: a rack's cells where its verticals stand closer than its
bay, with `studio/packages/scene/src/draw/holders.ts`, `test/holders-draw.test.ts` and `test/fixtures.test.ts`). Plan
3b's recorded state of `production_line` equals the section "Recorded state of a production line" field by field
(`production.py`: `state`, `batch` with `id`, `order`, `sku`, `quantity`, `produced`, `since`, `until`, constants
`stand` and `index`), so the hand-built fixture stays and nothing it draws moves.

The plant of the example (`examples/plant_warehouse.py`, SR-01: one line `line-L1` with its stand `stand-L1` on node
`L1`, one rack `rack-W0` of 6 verticals, 2 sides and 2 levels (24 slots) with its aisle zone `aisle:W0`, two staging
areas `area-0.0` and `area-0.1` of 3 rows by 11 columns whose rows are the lane zones `lane:SA0.<a>:<r>`, one dock
`dock-D0` whose trucks are `truck-order-<n>`, a parking area `parking-<f>` and a charging station `station-<f>` for
each of the fleets A, B and C, one vehicle each) lies along x: the line at x = 0, the rack from about 5 to 11 m, the
staging areas from about 16 to 30 m, the dock at about 41 m; parking at y = -2 and charging at y = -5 below each
fleet's base.

- [ ] The generator gains `plant_frame()`, recorded from `examples/plant_warehouse.py` by `record_main` with seed 19
  (the seed of the `example_plant` fixture in `generate.SEEDS`), at the first whole second at which the line is not
  free, a truck at the dock holds at least two pallets with a vehicle inside it, the rack holds at least four pallets
  and both staging areas hold pallets (1912 s on the fixture's recording: the line awaiting pick-up, the first truck
  with two pallets and `C-1` inside, the rack 4 of 24, the areas 3 and 6 of 33). The first second at which the line is
  not free, a truck is loading and a rack and a staging area hold pallets (the rule first written here) is 1835 s,
  with one pallet in the rack and one in the truck, a poor frame for a fill. `check_plant` asserts the facts and that
  the kinds `production_line`, `stand`, `rack`, `staging_area`, `dock`, `truck`, `parking_area` and
  `charging_station` are in the state. The generator stays within the 120 s of `tests/core/test_map_frame_fixtures.py`
  (its time with the plant is measured and recorded; the bound that applies is the project's pytest timeout of 60 s,
  `pyproject.toml`, below the 120 s of the subprocess); if it cannot, the test's timeout is raised and the change listed.
- [ ] `plant.test.ts`: every entity of a facility kind (`FacilityKind`) with a placement is a map item, apart from the
  line's stand, which is in `parts` with the line as its owner (P11); the truck at the dock is the dock's `truck`
  (P8); every vehicle is a vehicle item; the Overview has one line per facility; the frame projects in the same model
  from a fresh `Projector` and from one that projected the `components` frame first. Each facility item lies within
  its footprint's reach of its bound node (no element away from its node).
- [ ] The shot `plant-fit` (`frame=plant`, fitted, labels hidden) with the palette check of Task 67 (pallet and rack
  band pixels) and its stored image by the recipe; the renders `plant-fit` (fitted) and `plant-true` (30 px/m, centred
  on the rack's placement).
- [ ] `pnpm test`, `pnpm build`, `pnpm test:browser`, full Python suite; the wheel gate.
- [ ] Renders. **Must see:** the plant's line on the left with its output square, the rack with its aisle and its fill,
  the two staging areas with their filled cells, the dock with its truck and the vehicle inside it, parking and charging
  below, every element at its place with its fill (design §6.1, §10). **Must not see:** a glyph box near the origin;
  an element away from its node; a line's stand drawn twice.
- [ ] Commit `feat(studio): a frame of the reference plant`.

### Task 70 — Documentation, the amendment and the acceptance record

**Modify:** `docs/guides/studio-map.md`, `docs/development/studio.md`, `skills/simulatte-intralogistics/SKILL.md` (line
359, which says the new kinds are not drawn), `CLAUDE.md` (the Studio map paragraph and the Layout and Studio bullet),
`CHANGELOG.md` (the unreleased 0.19.0 section, no date or version change; line 136 says the new kinds are not drawn),
`specs/2026-11-25-studio-map-design.md`, `specs/2026-12-02-warehouse-design.md` (status line: plan 5 implemented on
`feature/warehouse-studio` at `<head>`, except Task 69 (the plant frame), which needs plan 3; plans 3 and 4 are not
implemented), the acceptance file. **Create:** `docs/assets/studio-map-warehouse.png` (the `warehouse-symbol` render,
labels on).

- [ ] `studio-map.md`: the "Reserved shapes" paragraph (line 44) replaced by the sprites of the new kinds with the new
  picture and its description, the vehicle table (plan 1, Task 17), the pallet colour rule, the Overview lines and the
  detail of Task 66, what is selectable and what is not (W14), a line's stand drawn as its output (P11), and in "Known
  limits" the measured frame time of `plant100`, the SKU of a carried pallet (P6) and a rack drawn as its outline when
  its recorded state lacks its geometry.
- [ ] `development/studio.md`: a section "The map (0.19)": `map/holders.ts`, the fill cache and why it is sound (P3,
  including that a forward cursor that crosses a chunk boundary recomputes every fill), the static layer of the
  outlined kinds and its signature (P9), the level of detail of outlined kinds (P2), the fixtures `warehouse-sprites`
  and `components` (`plant` follows plan 3), the shots, and `plant100`.
- [ ] Studio map design: a section at the end, `Warehouse Studio amendment (<date>)`, which replaces the paragraph
  "Reserved for 0.19.0" of §5.4 and the first non-goal of §1.3 (each gets a one-line pointer to it), gives the same
  one-line pointer in the two warehouse amendments of 2026-12-03 and 2026-12-05 (their sentences "Racks, staging areas
  and docks stay reserved for plan 5", "relating them by mission is plan 5" and "What the map draws"), and states P1 to
  P11 (P1, P5 and P7 built by plans 1 and 2), the bench figures and the stored images added.
- [ ] The acceptance file complete: Result (one line per point of design §7, with the task and commit; §10 "Studio
  shows the plant" and §11 row 5 stay open until Task 69), Recorded state, Fixtures and baselines, Bench, Gates,
  Decisions (P1 to P11, with the maintainer's rulings where given).
- [ ] Gates: every TypeScript and Python gate, `uv run --all-extras zensical build`, `tests/test_docs_links.py`, and
  the wheel gate with `studio/scripts/studio-smoke.mjs <venv>/bin/simulatte chromium required` as well.
- [ ] Commit `docs: the Studio map draws the warehouse; acceptance of plan 5; amendment to the Studio map design`.

**Acceptance (gate):** design §7 complete on hand-built and recorded frames of the components: the fill states are
drawn from recorded state, and the frame budget is measured and recorded; §10 "Studio shows the plant" and §11 row 5
stay open until Task 69.

## Self-review

- Spec coverage, design §7: rack with cross bars and per-vertical fill (Tasks 63, 64, on plan 2, Task 24's geometry);
  staging area with dotted outline and filled positions (63, 64); dock as a bracket with its truck and count loaded
  (63, 64, 66); production line with the state of its output, from plan 3's recorded state (63, 65; the recorded plant frame is Task 69, stage 7b); stand as a
  small footprint (63, 65; the buffer is plan 1, Task 17's); pallets only as position fill and vehicle mark (64, 65,
  global constraints; the vehicle mark is plan 1's); one Overview line and a detail per new facility (66); no new
  panels (W10, constraints); frame budget for 100 vehicles and 2,000 slots measured and recorded (68, 70); W14
  (constraints, 63, 66); §10 "Studio shows the plant with fill states" (69, deferred until plan 3; stays open); fixtures, baselines and packaging (62 to
  69, the wheel gate); documentation and the amendment (70). Task 61 was folded into plan 2, Task 24.
- Types: `FacilityKind`, `Fill`, `RackShape`, `StagingShape`, `DockShape`, `TruckItem`, `LineBatch`, `LineShape`,
  `HolderFills`, `positionIndex`, `rackGroups`, `rackBands`, `truckBox`, `drawOutlinedFrame`, `drawOutlinedFill`,
  `lineMark`, `staticGeneration`, `DRAWN`, `OUTLINE_MIN_PX`, `CELL_MIN_PX` are defined once (Tasks 63 to 65) and used under these names after;
  `positionPoint`, `holderOf`, `MissionRef` and `drawSmall` are plan 1, Task 17's, extended here.
- Review Focus: 1 (Tasks 63, 67), 2 and 3 (63), 4 (63, 64), 5 (64, 68).
- Proportion: signatures, fixed rules, test names and assertions, commands; no bodies.

## Amendment of 2026-12-07 (stage 7b)

Stage 7 built Tasks 62 to 68 and 70 on `a8015033`. The branch was then rebased onto `c83a3579`, where plan 2's fix round
and plan 3 (3a to 3c) are built, and this plan was read again against that code. What changed, point by point:

1. **Commits (the stage 4 review, section 7, point 13).** The Global Constraints already say "no attribution or session
   trailer" (stage 7's C6); nothing more.
2. **Names and separators (point 14, P11).** The code names a line `line-L<i>`, its stand `stand-L<i>` and their node
   `L<i>` (`plant/builder.py`); node and zone ids use `:` (`W0:in`, `aisle:W0`, `lane:SA0.0:1`), position ids `/`
   (`rack-W0/3`). P11 says so now. The hand-built fixture keeps its short ids (`L1`, `L1s`, node `L1n`): no fixture
   id is a node id, as before.
3. **The components frame (point 15).** Settled in stage 7 by A1: the frame stays at 1340 s, `check_components` gained
   "two rack verticals hold a pallet", and `components.json` was not regenerated. Nothing moves here unless the rebase
   moved the example's run; the fixture test says which (stage 7b's result note).
4. **A truck's selection (point 16, P8).** As built: a truck is never an item; a pick inside its dock's `truckBox`
   selects it and its id is in `selectableOf`. P8 says so now.
5. **`StagingShape.cell` for one row or one column (point 17).** As built (`map/holders.ts`): a side with no two cells
   to measure takes the other side's spacing, and an area of one cell takes 1 m; the cell is 0.8 of that.
6. **The recorded state of a production line.** Plan 3b built it as this plan's section states, field by field. One
   precision: `until` is null while `producing` until the first pallet of the batch has started (the line is
   `producing` from the batch's assignment); the map, the Overview and the detail do not read `until`, so nothing
   moves. The hand-built fixture is not regenerated.
7. **New layout facts (W72).** Each rack aisle is one capacity-1 hold-back zone `aisle:W<k>` with no corridor over it,
   and the end aisles of a transverse warehouse have two lanes (nodes of capacity `network.cross_aisle_capacity`, 2 by
   default, and two-way strips). The map reads strips
   and zone holds from the recorded state as for a staging row (`row:<r>` in the fixtures, `lane:...` in the plant), so
   nothing is drawn differently. `production_line` is a registered layout kind (`placement="beside"`,
   `plant/production.py`) beside the nine of plan 2; `CLAUDE.md`'s list of kinds gains it in Task 70's part of stage 7b.
8. **A failed replication in the viewer.** Plan 3c added `Missing.diagnosis` (the store key `failure_diagnosis`) to the
   failure fields `failure_kind`, `stopped_at` and `kpis` of a missing replication; the viewer's `ExperimentReport` type
   (`studio-client.ts`) declares none of them. Stage 7b declares `failure_kind`, `stopped_at` and `diagnosis` and shows
   the kind, the instant and the diagnosis in the "Missing pairs" table of `results-table.tsx` (the experiments panel
   has the place; the change is small); the KPIs of a failed replication stay out of the table.
9. **Task 69.** Rewritten above against the example as built: `examples/plant_warehouse.py`, the fixture
   `example_plant` and its seed 19, the frame's instant (1912 s, a stronger rule than the first one, whose 1835 s shows one
   pallet in the rack and one in the truck), the real ids, the shot and the count of compared canvases (twelve).
10. **Task 70's sentences.** Its texts "except Task 69 (the plant frame), which needs plan 3" are replaced in the
    guide, the development page, the design's status line, the Studio map design's amendment, the acceptance record
    and `CHANGELOG.md` by stage 7b once Task 69 is built; design §10 "Studio shows the plant" and §11 row 5 are
    recorded as met there.
11. **A rack's cells (found by the renders of Task 69).** The plant's rack records `bay_width` 1.2 m, which pads its
    outline by half a bay at each end (`rack.py`'s `_outline`), while the verticals of a span stand 0.9 m apart and two
    spans 1.1 m. Task 64's rule, a cell `bay_width` long centred on its aisle node, drew overlapping cells. A cell is now
    a bay centred on its aisle node cut at the midpoint to the nearest placed vertical on either side that is closer
    than a bay, and the merge factor takes the smallest gap between aisle nodes when it is clearly shorter than the bay
    (`draw/holders.ts`, `cellsAlong`, `mergeFactor`). For racks whose verticals stand a bay apart (the components
    example, `warehouse-sprites`, `plant100`) both rules give the same figures, so no stored image other than
    `plant-fit` moves.
