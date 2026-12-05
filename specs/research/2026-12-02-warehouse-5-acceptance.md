# Warehouse plan 5 (Studio draws the warehouse): acceptance record

The record of plan 5 ([`plans/2026-12-02-warehouse-5-studio.md`](../../plans/2026-12-02-warehouse-5-studio.md)). Task
62 created it with its headings; each task adds to the headings below, and Task 70 completes it. Every changed
expectation, re-pinned digest, regenerated fixture and regenerated image is listed with its cause (task number and
design item).

## Result

Not yet complete. Task 62 is in: the `warehouse-sprites` fixture, the components frame check and the six shots that
Tasks 63 to 67 draw from. Task 63 is in: the map model of the new kinds and the fill cache (no drawing yet). Task 65 is in: stands and production lines are drawn as small footprints (the rack, staging area and dock drawing is Task 64). Task 68 is in: the bench workload `plant100` and its figures.

## Recorded state

The recorded state that Studio draws is the one the components record as built (`snapshot()` of `buffer.py`,
`stand.py`, `rack.py`, `staging.py` and `dock.py`), and, for `production_line`, the one plan 3, Task 40 fixes (kind
`production_line`; `state`, `batch`, `since`, `until`, and the constants `stand` and `index`). Nothing is added to a
recording by this plan. Task 62's fixture follows these schemas; a truck is in `state` only, and every map of a
holder is empty in `initialState`.

## Fixtures and baselines

| Fixture or image | Task | What changed and why |
|------------------|------|----------------------|
| `studio/fixtures/map/warehouse-sprites.json` | 62 (P10) | New. Hand-built by `warehouse_sprites_frame()` in `tests/fixtures/traces/generate_map_frames.py`: two racks, a staging area, two docks with one truck, two stands, a buffer, three production lines with their stands, eight vehicles, at 50 s. Layout schema 1.2 (resolved placements 1.0). The `sprites` fixture and its stored image are untouched. |
| `studio/fixtures/map/components.json` | 62 | Not regenerated and unchanged: `check_components` gained the fact that at least two rack verticals hold a pallet, and the frame at 1340 s already satisfies it (the rack holds 23 pallets in all four verticals). |
| Stored images (`studio/browser/map.spec.ts-snapshots/`) | 62 | None added or changed: Task 62 adds shots to the render harness only (browser specs and images are Task 67). The seven images pass unchanged. |
| `studio/packages/scene/test/components.test.ts`, "gives the new kinds plain glyphs..." (was line 50: `expect(map!.facilities.some((f) => NEW_KINDS.has(f.kind))).toBe(false)`) | 63 (P8, P11, design §7) | The assertion that no facility is of a new kind is gone: the stand, rack, staging area and dock of the components frame are now map items (the model holds the kinds that have a placement). It is replaced by a test that each is an item with its kind, count and fill and that the dock's `shape.truck` is `truck-1`, and that no item is a truck. The glyph assertions of the same test (plain glyph, placed, on the map; the truck off the map) are unchanged. |
| `components.test.ts`, "builds every map item of another kind as the same frame without the entities of the new kinds" (was lines 53 to 59: `expect(bare.map).toEqual(map)`) | 63 (design §7) | The whole model can no longer equal the frame without the new kinds: its `facilities` now also hold them. The test now compares the facilities of the other kinds with those of the bare frame, and the rest of the model (strips, nodes, zones, vehicles with their goals and labels, wait lines, traffic, requests) with `facilities` set aside; the glyphs and links of the other kinds still equal. Renamed "builds everything else as the same frame without the entities of the new kinds". |
| `components.test.ts`, "builds the Overview panel..." (was lines 67 to 74: the facility lines were chargers and parking only) | 63 (design §7) | The Overview lists every facility item, so it now also lists `Dock`, `Line output`, `Rack` and `Staging` (in natural id order), each in the generic form `<label> · <count> · <skus>` (`Rack · 23 / 24 · case 23`, `Dock · 4 / 6`, `Line output · case 1`) until Task 66 gives each kind its line. |
| `components.test.ts` header (lines 8 to 13) | 63 | The comment said the model does not hold the new kinds; it now says the model holds them and the map draws them as plain glyphs until Tasks 64 and 65. |
| `map-items.test.ts`, `describe.test.ts` (existing cases), `pick.test.ts`, `overview.test.ts` | 63 | No existing assertion changed. A buffer of capacity 0 or of a capacity that is not an integer now has no fill (it had `{occupied: 0, capacity: 0}` for 0), as the brief fixes; no existing test pinned that. |
| Stored images (`studio/browser/map.spec.ts-snapshots/`) | 63 | Unchanged: the seven shots compare equal in the Linux arm64 Playwright container (`14 passed`); the sprites fixture holds no new kind, and the new kinds still draw as plain glyphs. |
| `map-floor.test.ts`, "gives the vehicle, facility and strip symbol sizes" (was `{ vehicle: 22, facility: 36, buffer: 20, strip: 10 }`) | 65 | `SYMBOL_PX` gains `stand: 12` and `line: 36` (the brief fixes both). |
| `map-holders.test.ts`, "kinds without a sprite" (the `DRAWN` set and the stand's plain glyph) | 65 | `DRAWN` now also holds `stand` and `production_line`, so every kind of the map has its sprite; the stand `S1` is still picked at its position, now as its footprint rather than its glyph. The case is renamed "kinds of the map ... all have their sprites". |
| `map-holders.test.ts`, "puts a staging position at its node ..." (a line's stand at the line's centre) and "skips the glyph of a part" (title and a comment only) | 65 (P11) | `positionPoint` of a line's stand is the centre of the output square, which is the line's first node (the line's centre only when the line has no node); `L2s/0` is `(52, 0)`, not `(52, -1.5)`. |
| Stored images (`studio/browser/map.spec.ts-snapshots/`) | 65 | Unchanged: the seven shots compare equal in the Linux arm64 Playwright container (`14 passed`); no stored shot holds a stand or a line. |
| `warehouse-symbol-chromium-linux.png` | 67 | New. The hand-built `warehouse-sprites` frame at symbol level (`scale=8&x=29&y=-2`, labels hidden): the two racks, the staging area, the docks with the truck, the stands, the buffer, the lines and the vehicles. Cause: first stored image of the warehouse kinds at symbol level. |
| `warehouse-true-rack-chromium-linux.png` | 67 | New. The same frame at true size around the first rack (`scale=30&x=4&y=0`): rack bands and cells with their pallets, the second rack, the staging area with its cells, the lane and the vehicle. Cause: first stored image of the true-size footprints of a rack and a staging area. |
| `warehouse-select-vehicle-chromium-linux.png` | 67 | New. The `warehouse-sprites` frame at symbol level with vehicle A10 selected (`scale=8&select=A10`): selection ring, route and mission arrow beside the holders. Cause: first stored image of a selection on a map with the new kinds. |
| `components-fit-chromium-linux.png` | 67 | New. The components example at 1340 s, fitted (`frame=components`): the full rack, the staging area, the dock with its truck and the parking areas and chargers. Cause: first stored image of a recorded example with racks, a staging area and a dock. |
| Stored images (`studio/browser/map.spec.ts-snapshots/`), the seven earlier ones | 67 | Unchanged: they were made again in the Linux arm64 container with the four new ones and `git status` shows no change to them; the eleven shot tests then compare (`20 passed`, none skipped). |

## Bench

Task 68, on bigboss (Apple M4 Pro), the tree of the task's commit (Studio's sources as at 03913e24: the task changes
`studio/bench/glyphs.py` and its README only). The bench page built with the scene's `vite`, served by `serve.py` and
opened by `run.mjs chromium '...?mode=performance'`, headless Chromium with ANGLE on Metal: `webglRenderer` `ANGLE
(Apple, ANGLE Metal Renderer: Apple M4 Pro, Unspecified Version)`, `softwareRendered` false, no browser error, in
every run below. Three runs of each workload; the shot is a fourth run of `plant100` with `--shot`.

`plant100` (`glyphs.py --workload plant100`, seed 0, the first from 0 that runs to the horizon): 1,800 s recorded, 554
nodes, 2,000 rack slots (1,200 holding a pallet at the start), 100 vehicles; missions concluded A 100, B 91, C 84; no
truck departed full within the horizon (a 6,000 s run of the same script departs 7); at the end the racks hold 1,204
pallets and the staging areas 3. The recording is 9,057,453 bytes; it checks and verifies.

| Workload | `openMs` | `coldSeekP50` / `P95` | `warmSeekP50` / `P95` | `renderP95` | `projectP95` | `restOfRenderP95` |
|----------|----------|-----------------------|-----------------------|-------------|--------------|-------------------|
| `plant100` | 1,433 to 1,436 | 37.3 to 38.0 / 63.7 to 65.9 | 6.0 to 6.2 / 8.5 to 12.4 | 5.8 to 5.9 | 3.2 to 3.3 | 3.0 to 3.1 |
| `fleet100` | 2,127 to 2,137 | 8.2 to 8.5 / 23.5 to 24.4 | 5.1 to 5.4 / 7.6 to 7.7 | 4.5 to 4.7 | 2.7 | 1.9 to 2.1 |

All figures in milliseconds. The gate, a scene p95 (`renderP95`) of `plant100` below 16.7 ms, is met: 5.9 ms at most.
`fleet100` is the workload of plan 1, Task 17 (300 s, seed 100, regenerated by the same script); its figure there was
an open of about 2.0 s and a scene p95 of 4.3 to 4.4 ms (projection 2.6); here 2.1 s and 4.5 to 4.7 ms (projection
2.7). The 0.18.0 figure of 4.2 ms is of another workload of that name. `plant100`'s first seeks are slower than
`fleet100`'s, in their prepare (decode and reconstruction; `coldPrepareP95` 56 to 59 ms against 16 to 18 ms), not in
their render; this task did not profile which part of the prepare.

The shot (`plant100`, a frame late in the run, fitted): the four racks are tall bands, brown with the pallets of their
slots, with the chevrons of the aisles between them; the four staging areas are grey grids of 3 by 11 cells with a
few pallets and the row a vehicle holds lit; the four docks are upright truck beds below the end aisle, each with its
fill bar. The three are told apart at once. Text is names and counts only: facility names (`Rack 1` to `4`, `Staging
1` to `4`, `Dock 1` to `4`, `Line 1` to `8`, parking areas and chargers), counts (`n / 500`, `n / 33`, `n / 40`, `0 /
2`) and vehicle ids. At this zoom the names and counts of neighbouring racks (6 m apart) overlap one another, and so do
those of the docks; the vehicles parked on one node are fanned out in a row of fixed pixel width, which the script
keeps off the racks, staging areas and docks by placing the parking areas of fleets A and B outside the plant.

## Gates

Task 62: see the task report for the output of each gate.

## Decisions

Plan 5's decisions P1 to P11 are copied here by Task 70. Task 62's own choices:

- The outlines of the rack, staging area and dock targets in `warehouse_sprites_frame()` are computed with
  `outline_box`, the function the components' outline rules end in; the generator asserts the three that the plan
  states (`R1`, `R2`, `SA1`) against the plan's numbers.
- The stand of a production line (`L1s` to `L3s`) is placed at its line's position, as the layout's rule places two
  facilities of one node.

Task 63's own choices (the brief and the plan were silent):

- The fill cache key also includes the identity of `skus`, since the fill reads it (the plan names `pallets`,
  `reserved`, `exits` and `capacity`). A holder's maps change together, so this costs no recomputation in a recording.
- `StaticMap.generation` also counts a rebuild of the floor geometry for the same layout object (nodes that moved), not
  only a new layout object and rack or staging constants that differ: the static layer must repaint on all of them
  once its signature stands on the generation (Task 64).
- A capacity beyond 4,194,304 positions, a count of verticals, rows or columns beyond 65,536 and a staging area of more
  than 4,194,304 cells are taken as not recorded (a malformed recording must not allocate without bound).
- `positionPoint` of a rack that records no `depth` or `aisle_width`, or whose vertical has no placed aisle node, is the
  rack's centre; of the stand of a production line, the line's centre until Task 65 draws the output square.
- `describe` and `selectableOf` hold the truck of a dock (a ref to `T1` in a mission line selects it) besides the ids of
  `MapModel.parts`.

Task 65's own choices (the brief and the plan were silent):

- A production line's output square is drawn on the line's first bound node, in place of a bay square, at 12 px at symbol
  level and 1 m at true size (a stand's default footprint; the model holds no footprint for a part). The body is a small
  kind placed beside the node like a buffer. `positionPoint` of the line's stand and the pick of the output square follow
  from it (a pick on the square selects the line); the selection outline of the line's bays rings the square.
- The small kinds of one node (buffers, stands, lines) share one row and one rule for their texts, with sizes of their
  own, so that two stands of one node stand apart as two buffers do; a buffer's place is unchanged.
- The body of a line is clear of the node's 10 px bay square by 4 px (the brief's figure), so it is 3 px clear of the
  12 px output square.
- A line's mark and three roller lines sit along its longer side, rollers at one end and the mark at the other.

Task 66's own choices (the brief and the plan were silent):

- `overview(model, options, state?)` takes the frame's state as an optional third argument: the model keeps counts only,
  and the lines of a stand (`P-7 (A)`) and of a line awaiting pickup name the pallet. The viewer's controller and the
  render harness pass it. Without a state a stand reads `<label> · occupied` or `free`, and a line awaiting pickup names
  no pallet.
- A rack's detail says `Serving: nobody` when no vehicle holds a vertical's lock, as a dock says `Inside: nobody`.
  `<V> verticals` and `<S> spans` keep their plural for a count of 1, as the brief writes them; spans are
  `ceil(verticals / places per span)`.
- A dock selected by the map relates the vehicles of its truck's positions too (the truck is part of the dock, P8), a
  line those of its stand's; a truck or a line's stand selected as itself relates the vehicles bound for its dock's or
  line's nodes. A truck or a stand selected on the map is outlined as its dock or line (`ownerOf`).
- A mission that is over (`concluded`, `revoked`) is not counted for `related`.

Changed assertions of existing tests (cause: the lines and the `related` rule of this task):

- `components.test.ts`, the Overview panel: `Rack · 23 / 24 · case 23` is now `Rack · 23 / 24 occupied · 1 reserved · 1
  leaving`, `Dock · 4 / 6` is `Dock · truck-1 4 / 6 loaded · C-1 inside`, `Line output · case 1` is `Line output ·
  pallet-36 (case)`; a `Staging` line is added. The test already marked these as the generic lines "until Task 66".
- `map-items.test.ts`, "relates a facility to the vehicles bound for it" (corridor-wait): `East` is now `[AGV-1,
  AGV-2]` (was `[AGV-1]`) and `West` `[AGV-1, AGV-2, AGV-3]` (was `[AGV-2]`): the brief's rule adds the vehicles whose
  mission starts or ends at a position of the buffer (AGV-2's mission starts at `East/0`; AGV-1's at `West/0` and
  AGV-3's at `West/1`).
