# Warehouse release, stage 7 (plan 5, Studio, Tasks 61 to 70): result

Stage 7 ran on branch `feature/warehouse-studio` in the worktree `.worktrees/warehouse-studio`, from `a8015033` (the end
of stage 4), on bigboss, by subagent-driven development: one implementer and one reviewer per task, a Fable review of
the whole diff at the end, and one fix wave after it. The plan is `plans/2026-12-02-warehouse-5-studio.md`; its
acceptance record is `specs/research/2026-12-02-warehouse-5-acceptance.md`.

## Tasks and commits

| Task | Commits | What | Review |
|---|---|---|---|
| plan | `8fdef4c2` | Plan 5 amended against the code at `a8015033` (28 findings of a read-only audit, A1 to A13, B1 to B8, C1 to C7; see "Changes to the plan") | the audit itself (Fable) |
| 61 | none | Folded into plan 2, Task 24 (the rack's `bay_width`, `depth`, `aisle_width`) | |
| 62 | `45c164a9` | The `warehouse-sprites` fixture, the six harness shots, `check_components` gains "two rack verticals hold a pallet", the acceptance file | Sonnet: clean |
| 63 | `a896816c`, `69994f6b` | The map model of the new kinds, the fill cache (`HolderFills`), `staticGeneration`, `MapModel.parts`, `DRAWN` | Fable: one Important (holder geometry stale after a floor rebuild under one layout object), fixed in `69994f6b` with four minors; Sonnet re-review: clean |
| 64 | `729714a2` | Racks, staging areas, docks and trucks drawn to scale with their fill | Sonnet: clean |
| 65 | `96f0bc4c` | Stands and production lines drawn as small footprints; a line's stand as its output square | Sonnet: clean |
| 66 | `1f4de531` | Overview lines, details, `related`, `focus` of a truck | Sonnet: clean |
| 67 | `03913e24` | Browser specs and four stored images (eleven compared canvases) | Sonnet: clean |
| 68 | `fdd41f4f` | The `plant100` bench workload and its figures | Sonnet: clean |
| 69 | none | **Not done**: the plant frame needs plan 3 (`production_line`, the plant example). It is marked deferred in the plan | |
| 70 | `8bc37e49` | Guide, development page, skill, `CLAUDE.md`, changelog, the Studio map design's amendment, the design's status line, the acceptance record | inside the final review |
| final review | `5f93a2a2`, `514fb9a9`, `dbddf0c4`, and the commit of this note | Fix wave: the mission arrow ends at the slot and the cell (I1, one stored image regenerated), the detail omits unrecorded facts (M8), documentation corrections (M1 to M7); the acceptance record's citations and the `ty` row | Sonnet re-review: all addressed |

## Gates

| Gate | Command | Outcome | Recorded |
|---|---|---|---|
| Whole suite with coverage, final tree | `uv run --all-extras pytest -n 4` (four workers: the coordinator's memory notice) | see "Final run" below | this note |
| Same, fix-wave tree `514fb9a9` | as above | 7,615 passed, 1 skipped, 99.37 % | acceptance file, Gates |
| Lint, format, types | `ruff check src tests`, `ruff format --check src tests`, `ty check src` | pass | acceptance file, Gates |
| TypeScript | `pnpm typecheck`, `pnpm test` (trace 400, playback 24, scene 382, export 15, viewer 86), `pnpm build`, `pnpm test:browser --workers 4` (117 on Chromium, Firefox, WebKit) | pass | acceptance file, Gates; task reports |
| Stored images | the README recipe in the native linux/arm64 Playwright 1.64.0 container, check step without `--update-snapshots` | 20 passed: all eleven shots compared, none skipped | acceptance file |
| Wheel gate | build, `package_assets.py`, `uv build`, fresh venv with `[studio]`, `installed-smoke.mjs`, `studio-smoke.mjs ... chromium required` | pass, 0 errors | acceptance file |
| Docs | `zensical build`, `tests/test_docs_links.py`, `tests/test_docs_run_blocks.py` | pass | acceptance file |
| Frame budget (Task 68) | `run.mjs chromium` on bigboss, ANGLE Metal, `softwareRendered` false, three runs | `plant100` renderP95 5.8 to 5.9 ms against 16.7 ms; `fleet100` 4.5 to 4.7 ms (plan 1, Task 17: 4.3 to 4.4 ms) | acceptance file, Bench |

`ruff format --check` with no path, as CI's lint job runs it (`.github/workflows/ci.yml`), fails on 10 Markdown files
under `plans/` and `skills/` that this stage does not change (two of them fail at `a8015033` already). See "Left open".

## Changes to the plan

The plan was written before plans 1 and 2 were built. The amendment `8fdef4c2` records the audit's corrections in place.
The ones that change what is built: the components frame stays at 1340 s (the plan's rule gave 640 s, where the existing
"every fleet at work" check fails; A1); new kinds keep their plain glyph until their drawing exists, through `DRAWN` (A2);
`staticGeneration(model)` reaches the scene through a WeakMap, outside the compared model (A3); the rack rules hold for a
one-sided rack, measured from the aisle line, and R2's placement is stated (A4); the pick test at scale 2 could not hold
and became a box test at scale 0.5 (A5); figures of turned items compared to 1e-9 (A6); the cache test on a recorded
trace stays inside one chunk, since a chunk boundary rebuilds the state (A7); the 0.18.0 frame is the frozen one (A8);
`fill`, `stock` and `positionIndex` widen what plan 1 built (A9); a truck is never in `initialState` (A10); nodes of
outlined kinds stay drawn at true size (A11); `MapModel.parts` and the stand name `stand-L<i>` (A12); node ids of the
fixture named, no facility id a node id (A13); the dock's truck inset from the bed's width (B2); the `:`/`/` separators
(node and zone ids `:`, position ids `/`); commits without a trailer (C6); Task 69 deferred (C7).

## Changed expectations of existing tests

All are listed with their cause in the acceptance file, "Fixtures and baselines": `components.test.ts` (Task 63: the new
kinds are map items, the model no longer equals the frame without them, the Overview lists them; Task 66: their lines in
the new formats; final review M5: header and a title), `map-items.test.ts` "relates a facility" (Task 66: `related` now
counts vehicles by mission origin and destination, so East is `[AGV-1, AGV-2]` and West `[AGV-1, AGV-2, AGV-3]`),
`map-floor.test.ts` (Task 65: `SYMBOL_PX` gains `stand` and `line`), `map-holders.test.ts` (Task 65: `DRAWN` and a line
stand's point). No Python test changed. `components.json` was not regenerated. Stored images: four new (Task 67), one
regenerated (`warehouse-select-vehicle`, final review I1); the seven earlier ones are byte-identical.

## Decisions taken that the plan did not fix

Controller rulings, each with what it costs if wrong:

1. A1: keep the components frame at 1340 s rather than move it to 640 s. Cost: `components-fit` shows a nearly full rack
   (23 of 24).
2. A2, A3, A12 as the audit proposed them (`DRAWN`, `staticGeneration` behind a WeakMap, `MapModel.parts`). Cost: three
   small interfaces to revisit if the maintainer prefers another shape.
3. Task 63's four minors fixed in its fix round, not carried (node lists per layout, a rack's count bounds, allocation
   after the cache check, a seek test that must cross a change). Cost: a larger fix diff.
4. Task 64's static signature carries, beside `staticGeneration` and each rack's merge factor, the ids of the outlined
   items and a dock's length and width, so that a frame repaints when one enters or leaves or a dock's constants differ;
   still nothing per slot (P9). Cost: none found.
5. Task 68 on Opus (the workload drives lanes, docks and slots on the fleet layer). Cost: budget.
6. Task 70 reviewed inside the final whole-diff review, not by its own reviewer. Cost: a documentation slip found later;
   the final review found seven, all fixed.
7. Final review I1 fixed (the arrow ends at the slot and the cell, as Task 66's rule and the guide say) rather than
   documented as box to box. Cost: one stored image regenerated.
8. Final review M6 to M8 fixed with M1 to M5; M9 to M16 left as recorded follow-ups (below). Cost: small inconsistencies
   on malformed input remain.
9. Final review I2 (CI's path-less format check) not fixed here: the files belong to other stages. Cost: CI's lint step
   fails on push until they are formatted.

Implementers' choices that the reviewers accepted, recorded in the task reports: a public getter
`Projector.computedFills`; `skus` in the fill cache's key; `overview(model, options, state?)` takes the frame's state to
name a stand's pallet (the viewer and the harness pass it); a line's output square drawn on the line's node in place of
its bay square; `Serving: nobody`; a dock's and a line's `related` include their truck's and stand's missions; finished
missions are not counted; `plant100`'s parking areas of fleets A and B outside the plant; `glyphs.py` reads `--seed` and
`--until` with `is None`, so `--seed 0` is honoured.

## Interfaces of other plans

Plan 3 (3b, Task 40): the recorded state of `production_line` that Studio now draws is exactly the plan's section
"Recorded state of a production line" (`state`, `batch`, `since`, `until`, constants `stand` and `index`); plan 3 must
keep it, and its stand named by `stand` is drawn as the line's output square (P11). Task 69 of plan 5 follows plan 3.
No plan file of another stage was changed.

## Left open

- **For Davide:** the rulings plan 5 reserves to him on P1, P2, P5 and P11 (marked "built; awaiting the maintainer's
  ruling" in the acceptance record); the renders of Tasks 64 and 65 were sent to him during the stage.
- **Task 69** (the plant frame, `plant-fit` and `plant-true`), and with it design §10 "Studio shows the plant" and §11
  row 5: after plan 3.
- **For the coordinator:** CI's `ruff format --check` without a path fails on 10 Markdown files under `plans/` and
  `skills/`; the stored images were made on linux/arm64 and CI is x86_64, so the first CI run may exceed
  `maxDiffPixels: 300` on the new shots (refresh from the CI artifact, as the README says).
- **For the owner of the layout (stage 4):** in `components.json` the stand "Line output" is placed at (-3.63, 9.25),
  5.85 m from its node AS and 0.84 m from node WT, on the lane. `components-fit-chromium-linux.png` pins it and must be
  regenerated when the placement is fixed.
- **Follow-ups, minor:** frames of outlined kinds are redrawn on every pan and true-size drawing is not measured (a
  JavaScript-side estimate: 0.8 ms per frame for 5,000 slots; `MAX_STRIPES` 200,000 does not protect the budget); label
  overlaps between neighbouring facilities at a fitted zoom; a line without a bound node has no output square while its
  pick and point fall back to its centre; the truck-of-a-dock lookup is written three times; a node inside an outlined
  footprint cannot be clicked on the map; `registerRenderer` for `production_line` hides the line's stand; the detail can
  show a serving vertical beyond the rack when `capacity` exceeds the rack's slots (malformed input); "1 verticals";
  `rackBand` close to a line body's colour weakens the palette check on non-Linux browsers; no truck departs within
  `plant100`'s 1,800 s; queued vehicles at the stands fan out over the line labels in the bench shot.

## Incidents

- An implementer of Task 66 ran an edit with a wrong working directory and changed
  `studio/packages/scene/src/map/describe.ts` in the main checkout (`/Users/davide/Developer/simulatte`, branch `main`).
  It saw that file's `git status` and `git diff` show only its own two hunks and restored it with `git checkout --`; the
  controller checked afterwards that the main checkout's `git status` is clean. Nothing else outside the worktree was
  written. Later dispatches carried the rule to use absolute worktree paths only.
- From the coordinator's memory notice onward every run used at most four workers, one batch at a time. A
  `warehouse-probe` Python batch (`lanebatch.py`, four workers) of another session was seen running and was not touched.
- The sandbox refused `rm`: implementers built wheels into fresh directories under `/tmp` and left scratch files there
  (`/tmp/s7-*`, `/tmp/s65-*`, `/tmp/fw-dist-1`, `/tmp/s7-old-67`, `/tmp/s7-final-review`, `/tmp/t63-review`).

## Verified and not verified

Verified on bigboss: every gate above, on the trees named; the renders of every visual task by the implementer, the
task reviewer and, for Tasks 64 and 65, the controller; the fill cache against a fresh `Projector` on a recorded trace
across a backward seek; hostile and malformed frames (28 edits by the final reviewer) throw nothing.

Not verified: the comparison of the stored images on x86_64 (no such runner here); the frame time at true size or while
panning; the PyPy lane and the other CPython versions (no Python changed); anything of plan 3.

## Final run

The whole suite on the tree of this commit (the note's own text aside), bigboss:

Command `uv run --all-extras pytest -n 4 -q -p no:cacheprovider`, run by the controller on the tree of `dbddf0c4` with the
two documentation changes of this commit (this note and the acceptance record's citations), exit 0:

```
Required test coverage of 99% reached. Total coverage: 99.37%
=========== 7615 passed, 1 skipped, 12 warnings in 402.25s (0:06:42) ===========
```
