# Warehouse release, stage 7b (plan 5, Studio, after plan 3): result

Stage 7b ran on branch `feature/warehouse-studio` in the worktree `.worktrees/warehouse-studio`, on bigboss (Apple M4
Pro, macOS, CPython 3.14.3) on 2026-12-07, under the assignment `stage-7b-assignment.md` of the coordinator. It rebased
the branch onto `c83a3579` (the plant of plans 3a to 3c), amended plan 5 against that code, built Task 69 (the frame of
the reference plant) by subagent-driven development (an Opus implementer; a Fable review of the diff), showed a failed
replication's diagnosis in the viewer, and completed the parts of Task 70 that waited. All commits are signed by the
host key and carry no trailer; no merge, tag or version change.

## The rebase

`git rebase c83a3579` replayed the fourteen commits of stage 7 (base `a8015033`). Three files conflicted, all in
`8bc37e49` (Task 70's documentation); every other overlap merged by itself.

| File | Plant side | Studio side | Resolution |
|---|---|---|---|
| `CHANGELOG.md` | the Studio bullet's tail ("drawn with the plain glyph ... until the map draws them") followed by the new plant bullet | the Studio bullet's tail saying what the map draws | Studio's tail, then the plant bullet whole |
| `CLAUDE.md` | a new "Plant warehouse" bullet before an unchanged "Layout and Studio" bullet | the "Layout and Studio" bullet saying what the map draws | the plant bullet, then Studio's bullet |
| `specs/2026-12-02-warehouse-design.md` | status line: plan 3 implemented, plans 4 and 5 not; decision ids W1 to W78 | status line: plan 5 implemented except Task 69, plans 3 and 4 not; decision ids W1 to W67 | both statuses (plan 3's sentence, then plan 5's), plan 4 not implemented; W1 to W78 |

`skills/simulatte-intralogistics/SKILL.md` merged without conflict and was read: the plant's lines and Studio's do not
contradict. `tests/core/test_map_frame_fixtures.py`, the fixture generators and the layout kinds were not changed by the
plant side. After the rebase every fixture regenerates unchanged, `components.json` included: the stand placement that
stage 7 reported was not moved by plan 2's fix round.

Old and rebased commits:

| Before | After | Subject |
|---|---|---|
| `8fdef4c2` | `80958ad8` | docs(plans): plan 5 amended against the code at the end of stage 4 |
| `45c164a9` | `45fc907e` | test(studio): the warehouse-sprites fixture, the components frame and their shots |
| `a896816c` | `7cc78d65` | feat(studio): racks, staging areas, docks, trucks, lines, stands and buffers in the map model |
| `69994f6b` | `52f375bd` | fix(studio): rebuild holder geometry with the floor, cache node lists, bound rack counts |
| `729714a2` | `73a9fe7f` | feat(studio): racks, staging areas, docks and trucks drawn to scale with their fill |
| `96f0bc4c` | `74ba86b7` | feat(studio): stands and production lines drawn as small footprints |
| `1f4de531` | `ed9f3e35` | feat(studio): Overview lines and readable details for the new kinds |
| `03913e24` | `bebeeca2` | test(studio): browser specs and stored images of racks, staging areas, docks and trucks |
| `fdd41f4f` | `495c335a` | test(studio): a bench workload of 100 vehicles and 2,000 rack slots |
| `8bc37e49` | `6b72f924` | docs: the Studio map draws the warehouse; acceptance of plan 5; amendment to the Studio map design |
| `5f93a2a2` | `8a4f1934` | fix(studio): the mission arrow ends at the slot and the cell |
| `514fb9a9` | `6ee62bfe` | docs: corrections after the final review of plan 5 |
| `dbddf0c4` | `51c57412` | docs: record the gates of the fix wave of plan 5 |
| `7e370ef7` | `f1205531` | docs(specs): the stage 7 result and the acceptance record's citations |

The acceptance record and the stage 7 note cite the hashes before the rebase; the record says so and points here.

Nothing the rebase brought broke a gate: the whole suite, lint, format, types, `pnpm test`, `pnpm build` and
`pnpm test:browser` passed on the rebased tree before any change of this stage (below), so no fix commit was needed.

## Items and commits

| Item | Commits | What | Review |
|---|---|---|---|
| Plan amendment | `e618adca`, `3a4f8b64` | P8 (a truck selectable through its dock's item), P11 (`line-L<i>`, `stand-L<i>`, node `L<i>`, `:` and `/`), Task 69 rewritten against the example as built, and "Amendment of 2026-12-07" items 1 to 11: review §7 points 13 to 17, the production line's recorded state field by field, W72's zones, `production_line`, `Missing.diagnosis`, Task 70's sentences, the rack-cell rule | Fable (claims checked against the code) |
| Missing replications | `9561a9f2` | `studio-client.ts` declares `failure_kind`, `stopped_at` and `diagnosis` (optional, for an older server); `results-table.tsx` shows the kind, the instant and a one-line summary of the diagnosis with its full text under it | Fable: minor (an empty kind), fixed in `e0f2ced5` |
| Task 69 | `6a5f7126` | `plant_frame()` and `check_plant`, `plant.json`, `plant.test.ts`, the shots `plant-fit` (compared) and `plant-true`, the stored image, the count of compared canvases (twelve) | Fable: no critical or important finding |
| Rack cells | `630db035` | The renders showed overlapping cells on the plant's rack (below); a cell is a bay centred on its aisle node cut at the midpoint to a closer neighbour, and the merge factor takes the smallest gap; `plant-fit` regenerated | Fable: three minors, fixed in `e0f2ced5` |
| Review fixes | `e0f2ced5`, `3a4f8b64` | the nearest placed neighbour across a vertical with no node; a gap counts only when clearly shorter than the bay (an ulp below it kept the bay's figure); the smallest gap kept per aisle list (a `WeakMap`), so the static signature stays constant per rack (P9); an empty failure kind shows a dash; the plan records the rule, the generator's real bound (the project's pytest timeout of 60 s) and `network.cross_aisle_capacity` | |
| Task 70's parts | the commit before this note | `CHANGELOG.md`'s unreleased Studio bullet, `CLAUDE.md` (the Studio map paragraph; `production_line` among the layout kinds), the guide's rack cells, the skill's line, the design's status line, the Studio map design's amendment, the acceptance record's Result and "Stage 7b" | |
| Result note | this commit | | |

### The rack cells

The plant's rack records `bay_width` 1.2 m: `rack.py`'s `_outline` widens the outline by half a bay at each end, and
`plant/builder.py`'s `_rack_frame` sets it to `pallet_front + 2 x (side_clearance + upright_thickness)`. Its verticals
stand 0.9 m apart within a span and 1.1 m across spans. Task 64's rule, each cell `bay_width` long centred on its aisle
node, drew cells that overlapped by 0.3 m. The new rule gives the same figures for every rack whose verticals stand a bay
apart: the components rack and `R1`, `R2` of `warehouse-sprites` compare bit-identical over about 2,500 scales (the
reviewer's sweep), every other render is byte-identical, and the eleven earlier stored images do not move.

## Gates

| Gate | Command | Outcome |
|---|---|---|
| After the rebase, tree `e618adca` (Python identical to `f1205531`) | `uv run --all-extras pytest -n 4 -p no:cacheprovider -q`, 03:50 to 03:57, load 4.35 to 4.65 | `Required test coverage of 99% reached. Total coverage: 99.39%`; `8716 passed, 1 skipped, 12 warnings in 419.36s (0:06:59)` |
| Same tree | `ruff check`, `ruff format --check` (no path, as CI), `ty check src`; `pnpm typecheck`, `pnpm test`, `pnpm build`, `pnpm test:browser --workers 4` | `All checks passed!`, `675 files already formatted`, `All checks passed!`; trace 405, playback 24, scene 382, export 15, viewer 87 (with the missing table's test); `117 passed` |
| Final code `3a4f8b64` with this stage's documentation in the tree | `uv run --all-extras pytest -n 4 -p no:cacheprovider -q`, 04:27 to 04:34, load 5.10 to 8.77 (other sessions' batches) | `Required test coverage of 99% reached. Total coverage: 99.39%`; `8716 passed, 1 skipped, 12 warnings in 421.26s (0:07:01)` |
| Lint, format, types, same tree | `uv run --all-extras ruff check`, `ruff format --check`, `ty check src` | `All checks passed!`, `675 files already formatted`, `All checks passed!` |
| Documentation | `uv run --all-extras zensical build`; `pytest tests/test_docs_links.py tests/test_docs_run_blocks.py --no-cov` | `No issues found`; `5 passed` |
| TypeScript | `pnpm -r --workspace-concurrency=1 exec vitest run --passWithNoTests --maxWorkers=4`, `pnpm typecheck`, `pnpm build`, `pnpm test:browser --workers 4` | trace 405, playback 24, scene 396 (17 files), export 15, viewer 87 (14 files), all passed; no type error; built; `120 passed` on chromium, firefox and webkit |
| Stored images | the recipe of `studio/browser/README-baselines.md` with `--platform linux/arm64` (`/tmp/s7b/baselines.sh`), on the final code | all twelve images regenerated byte-identical to the committed ones; the check step `21 passed`, every `map shot` compared, none skipped |
| Wheel gate | `package_assets.py` (`Packaged 14 Studio assets`), `uv build --wheel --out-dir /tmp/s7b/wheel-043650/dist`, a fresh Python 3.14 venv with `simulatte-0.18.0-py3-none-any.whl[studio]`, `installed-smoke.mjs ... shop_small.simtrace`, `studio-smoke.mjs ... chromium required` | `"errors":0` in both, every field `true` |
| Fixture generator | `tests/core/test_map_frame_fixtures.py` | 2 passed; the generator takes about 4.0 s (load 5.6; the implementer's measure), 6.7 s on PyPy 3.12 (the reviewer's) |

The suite's time is not a timing measure: other sessions ran batches on bigboss. No frame-time bench was run (no
drawing cost changed beyond the cell rule, which is per rack and constant after the first frame).

## Decisions taken that the plan did not fix

1. The frame's rule is stronger than the first one (a truck with at least two pallets and a vehicle inside, the rack at
   least four, both areas holding pallets): the first rule's 1835 s shows one pallet in the rack and one in the truck.
   Cost: none; the generator scans for it.
2. The rack-cell rule (amendment item 11) changed a drawing rule inside Task 69 rather than recording the plant with
   overlapping cells. Cost: one stored image regenerated (`plant-fit`, new in this stage).
3. The missing table shows the diagnosis as a summary line (`rule`, `slot`, `decision`, `vehicles`, `missions`,
   `positions` where present) with its JSON under it, and leaves the failed replication's KPIs out. Cost: up to 1,000
   rows each carry their JSON in the page.
4. `plant.test.ts`'s "near its node": every bound node within half the footprint's diagonal plus 1 m of the item's
   centre (the beside rule's clearance). Cost: a loose bound for large items (7.9 m for the dock).
5. The rebased hashes are mapped here, not rewritten into the acceptance record and the stage 7 note.
6. No change under `src/simulatte/`.

## Left open, and for whom

- **Push:** resolved. The coordinator pushed the branch as `feature/warehouse-studio-rebased`, which the local branch
  now tracks; the old remote name keeps the stage 7 head.
- **Rulings:** P1, P2, P5 and P11 stand as built (the coordinator's ruling on Davide's delegation, 2026-12-07).
- **The plant's owner (layout of plan 3):** each fleet's parking area and charging station are 3 x 3 m footprints whose
  nodes are 3 m apart, so the footprints touch and their labels overprint at true size; `stand-L1`'s own placement
  (beside `L1`, 1 m from the line's) is not drawn (P11), which is right for Studio but leaves a placement nothing uses.
- **Follow-ups, Studio, minor (the label overlaps are treated in "The label rule" below):** labels of neighbouring facilities overlap at a fitted zoom (the counts of `area-0.1`
  over the name of `area-0.0`, 0.8 m apart; a parking area's count touching its station's name; `C-1`'s label across
  the dock's frame), and node labels overprint at 30 px/m where nodes are about 1 m apart (staging positions, rack
  aisle nodes), as stage 7 recorded for large plants; a vehicle inside a truck is drawn at the dock's node; the merge
  factor's gap is Euclidean while cells are projections on the heading (only a hand-made rack whose nodes are not along
  its heading can make a merged cell narrower than 3 px), and two coincident aisle nodes still give overlapping cells
  (malformed recordings); `plant_filled` names the plant's ids (`dock-D0`, `rack-W0`, `area-0.0`, `area-0.1`), so a
  changed example fails `check_plant` rather than adapting.
- **The coordinator:** the stored images were made on linux/arm64 and CI is x86_64 (as in stage 7); `plant-fit` may need
  a refresh from the CI artifact.

## Processes

Before each batch this session and its subagents checked `pgrep -fl "pytest -n"` and the load; at the start the
coordinator's suite (four workers) ran in `.worktrees/warehouse` and this session waited for its end (03:50) before its
first batch. One batch at a time, at most four workers, every run bounded; none of this stage's processes or containers
was left. Other sessions' processes (a probe batch in `/tmp/sim-s5r`, an unrelated application's containers) were not
touched. Scratch files are under `/tmp/s7b/` and `/tmp/s7b-review/`.

## Verified and not verified

Verified on bigboss: every gate above on the trees named; the renders, looked at by the implementer and by this
session (below); the amendment's claims and the rack-cell rule by the Fable reviewer, including a byte-identical
regeneration of all thirteen fixtures on CPython and PyPy 3.12.

Renders, copied to `/Users/davide/.local/state/simulatte-warehouse/studio-renders/plant/`: `plant-fit.png` (fitted) and
`plant-true.png` (30 px/m on the rack). Must see, all present: the line on the left with its filled output square and
pause bars, the rack with its aisle (`A-1` in it, the held aisle zone tinted) and its first vertical full on both sides,
the two staging areas with 3 and 6 filled cells at their pick-up end, the dock's bracket with the truck, its load bar and
`C-1` at the door, parking (B-1 in `parking-B`) and charging below each fleet's base. Must not see: no glyph box near the
origin, no element away from its node, the line's stand drawn once. What looks wrong is label overlap only (above).

Not verified: the comparison of `plant-fit` on x86_64; the frame time with the plant; CPython 3.12, 3.13 and 3.15 and
the PyPy lane on the final tree (the fixture generator was run on PyPy by the reviewer); the push.

## The label rule (follow-up assignment of the coordinator, 2026-12-07)

The coordinator verified the result, pushed the branch as `feature/warehouse-studio-rebased`, and asked for the label
overlaps listed above to be fixed with a simple collision rule inside Studio. An Opus implementer built it, a Fable
reviewer reviewed it twice, and this session added the cache's test.

| Commit | What |
|---|---|
| `0408fc33` | `draw/labels.ts` (a pure placer in pixels: greedy in a fixed order, a hashed 64 px grid), `draw/map-labels.ts` (requests and obstacles from the map), `draw/fit.ts` (`Scene.fit` moved out unchanged), `facilityLabelCandidates`; the scene draws facility names, counts and node ids through it; `#measure` with Pixi's `CanvasTextMetrics`, cached; the guide, the development page, `CLAUDE.md` |
| `901e1d10` | the bench after the rule |
| `05892ec2` | the guide's warehouse picture regenerated (labels on) and its caption |
| `b4648aeb` | review I1 and I2: the whole map is placed in world pixels for the scale, kept in a `MapLabelCache`, and only culled at draw, so a pan shows, hides or moves no text; a pan-sweep test and the obstacles' tests; the review's minors |
| `f8551045` | the bench after the whole-map placement |
| `a6addc39` | the cache gives what a fresh placement gives across frames, selections, scales and layouts (review minor 1); wording |

**The rule.** Facility names, facility counts and node ids are placed one at a time, in this order: the selected node's
id and the selected facility's name (or the dock's or line's whose truck or stand is selected), both always shown; the
selected facility's count; the other facilities' names in natural id order, then their counts; then the other node ids
(every node at true size). A text takes the first of its places that overlaps no text placed before it and no other
facility's box, bay square or output square; else it is hidden. A name tries its place, one line further out, then
the other side of its box; a count its place, one line further, then beside the name; a node id only its place, and
ignores footprints (it is drawn inside its facility). Vehicle labels are not placed and are not obstacles (they move
every frame). The placement depends on the scale, the level of detail, the selection, the static layout and each
facility's label, count and box, never on the camera's position.

**What it shows.** In `plant-fit` the two staging areas' texts no longer collide (`area-0.1 6 / 33` on one line,
`area-0.0` and `3 / 33` below its area), and each parking area's count sits beside its name, clear of the station
below. In `plant-true` the staging positions' ids thin out to readable alternate ones, and the stations' names move
below their stations. In `components-fit` the overprints of the line output's name are gone. In `warehouse-symbol`
`R2`'s long name moves up a line clear of `R1`'s. The corridor and advanced renders are unchanged.

**Reviews.** First round: two Important findings, both about panning: ids flipped in bulk as a node entered the
128 px margin of the first version (73 changes over ±500 px of pan on the plant at 40 px/m), and a text drawn at a later
place vanished or appeared inside the canvas; fixed in `b4648aeb` by placing the whole map. Second round: both
reproductions give 0 changes; a fuzz of 27,000 steps over the fixtures found no stale cache entry; no critical or
important finding.

**Gates on `a6addc39`** (bigboss): the whole suite (on `f8551045`, whose Python is that of `a6addc39`), `uv run
--all-extras pytest -n 4 -p no:cacheprovider -q`, 05:56 to 06:04, load 2.57 to 7.50: `Required test coverage of 99%
reached. Total coverage: 99.39%`, `8716 passed, 1 skipped, 12 warnings in 457.61s (0:07:37)`; `ruff check`, `ruff
format --check`, `ty check src` clean; `pnpm typecheck` clean; vitest trace 405, playback 24, scene 421, export 15,
viewer 87, all passed; `pnpm build`; `pnpm test:browser --workers 4` `120 passed`; the stored images by the recipe
(arm64, on `b4648aeb`, the implementer): every image unchanged, all twelve compared (the shots hide labels); the wheel
gate (`/tmp/s7b/wheel-060526`): both smokes `"errors":0`; the renders of `a6addc39` byte-identical to those of
`b4648aeb`.

**Frame budget.** Measured by the implementer on `b4648aeb` after the 1-minute load fell below 3 (it took about 16
minutes; other sessions' batches), Chromium on ANGLE Metal, `softwareRendered` false, three runs each, the load before
each run recorded in the acceptance record's "Bench": `plant100` `renderP95` 5.9 ms in all three runs (loads 2.83,
2.77, 3.51), `fleet100` 4.4 to 4.5 ms (3.43, 3.21, 3.51), against 16.7 ms; earlier 5.8 to 5.9 and 4.5 to 4.7. The fitted
zoom of the bench is symbol level, where no node id is placed. Placing a whole map at true size, measured in Node with the
cache cold: 0.4 to 0.7 ms for `plant100` (554 nodes), 0.8 to 0.9 ms for `lanes1000`, 1.8 to 2.0 ms for the 2,562-node
`large_fleet` world.

**Decisions.** Whole-map placement cached per scale instead of a per-view placement (camera-invariant, and cheaper while
panning); vehicle labels left out of the rule; the cache keyed on the number of labelled nodes, not their contents
(node positions are fixed within a static generation, the selection is in the key); obstacles as axis-aligned boxes in
screen space (a rotated footprint blocks a little more than it covers).

**Follow-ups, Studio, minor:** vehicle labels still overlap facility texts and one another (`C-1` across the dock's
frame in `plant-fit`, `Rack` over `B-1` in `components-fit`); node circles and arrows are not obstacles; a name moved
to the far side of a long dock stands away from its mouth (`components`' dock); the placer's 14 px line is shorter than
Pixi's text box for 12 px `system-ui` (by reading, not measured); rectangles of more than 64 cells are scanned by every
query, quadratic in their number (none in today's models; 75 to 95 ms for 2,500 such footprints, synthetic); the
selection rings of bays are not obstacles; a facility inside another's footprint always has its texts hidden; any count
change re-places the whole map (0.04 to 0.35 ms on the fixtures); the scene's path is covered by smoke tests only, since
the stored images hide labels.

**Processes.** One batch at a time with one exception: this session ran one vitest file with two workers for about ten
seconds while its own Python suite (four workers) ran. No process was left; other sessions' processes were not touched.

**Renders** in `/Users/davide/.local/state/simulatte-warehouse/studio-renders/plant/`: `plant-fit.png` and
`plant-true.png` replaced by those of `a6addc39`, with `components-fit.png` and `warehouse-symbol.png` beside them.

