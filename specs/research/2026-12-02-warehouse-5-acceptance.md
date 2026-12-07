# Warehouse plan 5 (Studio draws the warehouse): acceptance record

The record of plan 5 ([`plans/2026-12-02-warehouse-5-studio.md`](../../plans/2026-12-02-warehouse-5-studio.md)). Task
62 created it with its headings; each task adds to the headings below, and Task 70 completes it. Every changed
expectation, re-pinned digest, regenerated fixture and regenerated image is listed with its cause (task number and
design item).

## Result

Plan 5 is built. Stage 7 built every task but Task 69 (the plant frame), which needed plan 3; stage 7b rebased the branch
onto plan 3 as built (`c83a3579`) and built Task 69 (section "Stage 7b" at the end). The commit hashes of this record
up to "Stage 7b" are those before the rebase; `specs/research/2026-12-02-warehouse-stage-7b-result.md` maps each to its
rebased commit. The commits are `8fdef4c2` (the
plan amended against the code) and `45c164a9` to `fdd41f4f` (Tasks 62 to 68), and the commit of Task 70 that completes
this record (`8bc37e49`); the fix wave after the final whole-branch review adds `5f93a2a2` (the mission arrow ends at the
slot and the cell, finding I1, and the detail's unrecorded facts, M8) and `514fb9a9` (documentation corrections M1 to
M7), and the commit after them that records the gates. One line for each point of design §7 ([warehouse design](../2026-12-02-warehouse-design.md)):

| Point of §7 | Result | Task and commit |
|---|---|---|
| A rack: a narrow rectangle with cross bars and a fill per vertical | Met on hand-built and recorded frames. Bands on each side of an aisle with slots, cross bars at vertical and span boundaries, fill per vertical over all its levels and sides, one stripe per slot at true size. The geometry rests on plan 2, Task 24 (P1). | 63 (`a896816c`, `69994f6b`), 64 (`729714a2`) |
| A staging area: a dotted outline with its positions, filled where a pallet stands | Met: the dotted outline, one cell on each position, filled, outlined (reserved) or empty. | 63, 64 |
| A dock: a three-sided bracket with its truck and the count loaded | Met: the bracket, its truck as a bed with a load bar, `<loaded> / <capacity>` below; the truck is selectable and drawn nowhere else (P8). | 63, 64, 66 (`1f4de531`) |
| A production line with the state of its output | Met on the hand-built frame, from the state plan 3, Task 40 fixes (`state`, `batch`, `stand`, `index`); the line's stand is its output square (P11). Met on the recorded plant too (Task 69, stage 7b): `line-L1` awaiting pick-up with its output square filled. | 63, 65 (`96f0bc4c`) |
| A buffer and a stand as small footprints | Met: the buffer is plan 1, Task 17's; the stand is a small square, filled, outlined or empty. | plan 1 Task 17, 63, 65 |
| Pallets only as the fill of a position and as a mark on a loaded vehicle | Met: no pallet is an object on the map; one colour is used for pallets and nothing else. The vehicle mark is plan 1, Task 17's. | 64, 65 |
| The Overview panel and the click detail, one line per new facility | Met: a line and a readable description for a rack, staging area, dock, truck, stand and line; selection relates vehicles by mission and focuses a truck on its dock. | 66 |
| The frame budget for 100 vehicles and 2,000 rack slots, measured and recorded | Met: `plant100` scene p95 5.8 to 5.9 ms against 16.7 ms (section "Bench"). | 68 (`fdd41f4f`), 70 |
| Fixtures, stored images and packaging | Met: the `warehouse-sprites` fixture, four stored images (eleven compared canvases), the wheel gate. | 62 (`45c164a9`), 67 (`03913e24`) |
| Documentation and the amendment | Done: the Studio map guide, the development guide, `CLAUDE.md`, the skill, the changelog, the amendment to the Studio map design and the status of the warehouse design. | 70 |

Design §10 "Studio shows the plant with fill states" and §11 row 5 ("the plant is legible in Studio") are met by Task 69
(stage 7b): the recorded plant is drawn with every element at its place and its fill (section "Stage 7b").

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
| `warehouse-select-vehicle-chromium-linux.png` | final review I1 (fix wave, `5f93a2a2`) | Regenerated by the README recipe in the linux/arm64 container (`--update-snapshots`); `git status` showed this image only, the other ten unchanged. Cause: the mission arrow ignored the slot and cell points of the new kinds (it was drawn between the centres of the boxes of the two holders and clipped at their edges: A10's arrow ran from (4.875, -1.26) to (11.625, -0.96) instead of from the slot (1.25, -2.0) to the cell (14.25, 0.75)); `flowPath` now starts and ends the curve at the point of the flow for a rack, staging area, dock or truck and does not clip it on that holder. The eleven shot tests then compare, none skipped. |
| `components.test.ts`, header and the title of "gives the new kinds plain glyphs..." | final review M5 | The header said the map does not draw the new kinds yet, and the title that they have plain glyphs; both are corrected (the map draws the sprites, the projection still lists a plain glyph for each). The title is now "lists a plain glyph, placed and on the map, for each new kind, and leaves the truck off it"; no assertion changed. |
| `pick.test.ts` ("the flow of a mission on warehouse-sprites"), `describe.test.ts` (two cases on facts that are not recorded) | final review I1, M8 | New tests: the ends of A10's arrow are the slot (1.25, -2.0) and the cell (14.25, 0.75) at three zooms, a mission between two slots of one rack draws an arrow; a rack or staging area whose entity lacks `verticals`, `sides`, `levels` or `rows`, `columns`, `drop_off`, `pick_up` prints no fact for them. No existing assertion changed. |
| `docs/assets/studio-map-warehouse.png` | 70 | New, 2400 x 1000. The `warehouse-symbol` render of the harness (`node studio/harness/render.mjs`, labels on, device scale 2), the picture of the guide's Sprites section, as `studio-map-sprites.png` is the render of the `sprites` shot. Not a stored comparison image. |

## Bench

The figures are taken at the bench's fitted zoom, which is symbol level (the scene fits the view on its first render,
`studio/packages/scene/src/index.ts`, line 331, and the timing loops of `studio/bench/main.ts` never move the camera). Drawing at true size, where each rack slot is a stripe of its own, and panning are not measured; the final
review's estimate of the JavaScript side alone is 0.10 ms per frame for a rack of 500 slots at true size and 0.8 ms for
5,000, not a measurement of the whole frame.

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

After the label rule (facility names, counts and node ids placed in priority order, hidden rather than overlapping),
measured again on bigboss (Apple M4 Pro) with the workloads regenerated by `glyphs.py` (the same sizes: `plant100`
9,057,453 bytes) and the bench page rebuilt, three runs of each workload per commit, `webglRenderer` `ANGLE (Apple,
ANGLE Metal Renderer: Apple M4 Pro, Unspecified Version)`, `softwareRendered` false and no browser error in every run.
Another session's Python processes held one to four cores; each measurement waited for a 1-minute load average below
3 (up to 30 minutes) and records the load before each run. The bench's fitted zoom is symbol level for both workloads
(about 6 to 10 px/m against thresholds of 22 and 18.3), so no node id is placed: the placement measured is that of the
facility names and counts.

| Commit | Workload | Load before the runs | `renderP95` | `projectP95` | `restOfRenderP95` |
|--------|----------|----------------------|-------------|--------------|-------------------|
| `0408fc33` (placement per view) | `plant100` | 2.42, 2.58, 2.57 | 5.9 to 6.0 | 3.3 to 3.5 | 3.1 to 3.2 |
| `0408fc33` | `fleet100` | 2.84, 3.47, 3.52 | 4.6 to 4.7 | 2.7 to 2.8 | 2.1 to 2.2 |
| `b4648aeb` (whole map, cached) | `plant100` | 2.83, 2.77, 3.51 | 5.9 | 3.4 to 3.6 | 3.0 to 3.2 |
| `b4648aeb` | `fleet100` | 3.43, 3.21, 3.51 | 4.4 to 4.5 | 2.7 | 1.9 to 2.0 |

Against the figures above (Task 68): `plant100`'s `renderP95` is unchanged within 0.1 ms (5.8 to 5.9 before) and its
`restOfRenderP95`, where the placement is counted, too (3.0 to 3.1 before); its `projectP95` moved from 3.2 to 3.3 to
3.3 to 3.6, in the projection, which the label rule does not touch, so it is read as the load of the machine.
`fleet100`'s `restOfRenderP95` moved from 1.9 to 2.1 to 2.1 to 2.2 at `0408fc33` and is back to 1.9 to 2.0 at
`b4648aeb`; its `renderP95` is 4.4 to 4.7 against 4.5 to 4.7. The gate (below 16.7 ms) is met. Placing a whole map at
true size, which the bench does not reach, was measured apart in Node (`docs/development/studio.md`, "Label
placement"): about 2 ms for the 2,562 nodes of the `large_fleet` world with the cache cold.

## Gates

Task 70 ran its gates on `fdd41f4f` with its documentation changes in the working tree (its entries are in the history of
this file, `8bc37e49`). The fix wave after the final review ran them again, on bigboss (macOS, Apple M4 Pro), on the final
code and documentation tree, `514fb9a9` (the code commit is `5f93a2a2`; the commit after `514fb9a9` changes only this
file). At most four worker processes at a time, one batch at a time; none of mine was left running.

| Gate | Command | Outcome | Last lines |
|---|---|---|---|
| Python suite with coverage | `uv run --all-extras pytest -n 4` | pass | `Required test coverage of 99% reached. Total coverage: 99.37%` and `7615 passed, 1 skipped, 12 warnings in 391.11s (0:06:31)` |
| Lint | `uv run --all-extras ruff check src tests` | pass | `All checks passed!` |
| Format of the code | `uv run --all-extras ruff format --check src tests` | pass | `405 files already formatted` |
| Python types | `uv run --all-extras ty check src` (run by the controller on `dbddf0c4`, whose Python is that of `514fb9a9`) | pass | `All checks passed!` |
| TypeScript types | `pnpm typecheck` (in `studio/`) | pass | six packages `Done`, no error |
| TypeScript tests | `pnpm test` | pass | trace 400, playback 24, scene 382 (16 files), export 15, viewer 86 (14 files), all passed |
| Build | `pnpm build` | pass | `built in 3.75s` (the chunk-size warning that was there before) |
| Browser specs | `pnpm test:browser --workers 4` | pass | `117 passed (43.5s)` on chromium, firefox and webkit; on macOS the stored-image comparison is skipped and the palette check runs |
| Documentation site | `uv run --all-extras zensical build` | pass | `No issues found`, `Build finished in 0.33s` |
| Documentation tests | `uv run --all-extras pytest tests/test_docs_links.py tests/test_docs_run_blocks.py --no-cov` | pass | `5 passed in 0.12s` |
| Wheel gate | `pnpm --dir studio build`, `uv run python studio/scripts/package_assets.py`, `uv build --out-dir /tmp/fw-dist-1` (the sandbox refuses `rm`, so a fresh output directory and `uv venv --clear` stand for removing `dist/` and the old venv), `uv pip install "<wheel>[studio]"` into `/tmp/s7-wheel-venv` (Python 3.14) | pass | `Packaged 14 Studio assets`; `simulatte-0.18.0-py3-none-any.whl` |
| Installed smoke | `node studio/scripts/installed-smoke.mjs /tmp/s7-wheel-venv/bin/simulatte tests/fixtures/traces/generated/shop_small.simtrace` | pass | `{"installedCLI":true,"bootstrap":true,"rangePlayback":true,"reload":true,"htmlExport":true,"offlinePlayback":true,"networkRequests":0,"errors":0}` |
| Studio smoke | `node studio/scripts/studio-smoke.mjs /tmp/s7-wheel-venv/bin/simulatte chromium required` | pass | every field `true` from `studioCLI` to `compare`, `"errors":0` |
| Stored images | the recipe of `studio/browser/README-baselines.md` with `--platform linux/arm64` and without `--update-snapshots` (`/tmp/check.sh`, the committed snapshots kept in the copy), image `mcr.microsoft.com/playwright:v1.64.0-noble` | pass | `20 passed (15.4s)`: the eleven `map shot` tests compare, none skipped |

CI's lint job runs `uv run --all-extras ruff format --check` with no path (`.github/workflows/ci.yml:53`), so the ten
Markdown files under `plans/` and `skills/` that `ruff format` would reformat (before this stage: the Python blocks of
eight files under `plans/` and two under `skills/`) will fail it on push; this stage does not change those files.
`ruff format --check src tests` passes.

`git status` shows nothing untracked under `studio/`. The wheel is of version 0.18.0 because plan 5 does not change
the version. The stored images were made on linux/arm64 and CI runs on x86_64, which has not been verified (the
residual risk in `studio/browser/README-baselines.md`).

Gates of the earlier tasks are in their task reports (`.superpowers/sdd/2026-12-02-warehouse-5-studio/task-62-report.md`
to `task-68-report.md`).

## Decisions

Plan 5's decisions P1 to P11 ([plan](../../plans/2026-12-02-warehouse-5-studio.md), "Decisions this plan takes"), with
their status at Task 70. The maintainer has given no ruling on P1, P2, P5 and P11 yet; each is built as the plan states
it and is marked awaiting his ruling. No ruling is recorded here that was not given.

| Id | Decision | Status |
|----|----------|--------|
| P1 | The rack's recorded state holds `bay_width`, `depth` and `aisle_width`; a rack without them is drawn as its outline with cross bars and the fill over the whole outline. Built by plan 2, Task 24. | built; awaiting the maintainer's ruling |
| P2 | Outlined kinds (rack, staging area, dock) are drawn at their true footprint at both levels, each side at least `OUTLINE_MIN_PX` (8 px), inner cells merged to at least `CELL_MIN_PX` (3 px) at symbol level; the small kinds keep M21. Task 64. | built; awaiting the maintainer's ruling |
| P3 | The fill of a holder is derived from its maps once per change and cached by entity id while the three map objects are the same; a seek or a chunk boundary recomputes. Task 63. | built |
| P4 | Per-vertical fill is occupied slots over the slots of the vertical, over all its levels and sides; at true size each slot is drawn on its own. Tasks 63 and 64. | built |
| P5 | A buffer is drawn as a small footprint, not with the warehouse's symbol. Built by plan 1, Task 17; the corridor and advanced images were regenerated there. | built; awaiting the maintainer's ruling |
| P6 | The SKU of a carried pallet is not recorded; the panel and the detail name the pallet id. Recording it on the vehicle is left to the maintainer. A known limit in the guide. | built; the recording left to the maintainer |
| P7 | The eight vehicle states of W19 are shown by plan 1, Task 17's table. Built there. | built |
| P8 | A truck is selectable and drawn inside its dock; it has no placement of its own and no glyph. Tasks 63, 64 and 66. | built |
| P9 | The static layer gains the frames of the outlined kinds; its signature gains `staticGeneration(model)`, outside the compared model. Tasks 63 and 64. | built |
| P10 | The new kinds have their own fixture, `warehouse-sprites`; the `sprites` fixture and image are unchanged. Task 62. | built |
| P11 | A line's stand is drawn as the line's output square and is not an item of its own (listed in `MapModel.parts`); a stand that no line names is drawn as a stand. Tasks 63 and 65. | built; awaiting the maintainer's ruling |

Task 62's own choices:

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

## Stage 7b

Stage 7b (2026-12-07, bigboss) rebased the branch onto `c83a3579`, where plan 2's fix round and plan 3 are built, amended
this plan against that code (`e618adca`, `3a4f8b64`) and built Task 69: `6a5f7126` (the frame of the reference plant),
with `630db035` and `e0f2ced5` (a rack's cells where its verticals stand closer than its bay, and the review's minors).
The viewer's table of missing replications shows a failed replication's kind, instant and diagnosis (`9561a9f2`). The
result note, `specs/research/2026-12-02-warehouse-stage-7b-result.md`, holds the rebase, the gates with their output and
the decisions.

The recorded plant (`examples/plant_warehouse.py`, SR-01, seed 19) at 1,912 s: `line-L1` awaiting pick-up with its output
square filled, `rack-W0` 4 of 24 (its first vertical full on both sides, `A-1` serving it), `area-0.0` 3 and `area-0.1` 6
of 33, `dock-D0` with `truck-order-1` 2 of 33 loaded and `C-1` inside, `B-1` in `parking-B`, the three charging stations
free. Every element is drawn at its place with its fill; design §10 "Studio shows the plant" and §11 row 5 are met.

| Fixture, test or image | Cause | What changed |
|---|---|---|
| `studio/fixtures/map/plant.json` | 69 | New: `plant_frame()` and `check_plant` in `generate_map_frames.py`; every other fixture regenerates unchanged |
| `studio/packages/scene/test/plant.test.ts` | 69, amendment item 11 | New: nine tests |
| `studio/packages/scene/test/fixtures.test.ts` | 69 | `NAMES` gains `plant`; no assertion changed |
| `studio/packages/scene/test/holders-draw.test.ts` | amendment item 11 | Four new tests ("the cells of a rack"); no assertion changed |
| `studio/apps/viewer/test/results-table.test.tsx` | the missing table | One new test; the existing missing-pairs test gains an assertion (two dashes without failure fields) |
| `plant-fit-chromium-linux.png` | 69, then item 11 | New in `6a5f7126`, regenerated in `630db035` (only the rack's cells moved). The eleven earlier images come back byte-identical from the recipe, and all twelve compare |

No pinned digest, layout hash or Python test moved.
