# Warehouse release, stage 7c (Studio, last pass): result

Stage 7c ran on branch `feature/warehouse-studio` in the worktree `.worktrees/warehouse-studio`, on bigboss (Apple M4
Pro, macOS, CPython 3.14.3) on 2026-12-08, under the assignment `stage-7c-assignment.md` of the coordinator. It rebased
the branch onto `184bd2a0` of `feature/warehouse` (the fix round of plan 3 and plan 4), adapted Studio to what the base
changed, and gave vehicle labels the collision rule of stage 7b. Steps 2 and 3 were done by subagent-driven development:
a Sonnet implementer for the adaptations, an Opus implementer for the vehicle labels and their fix rounds, and a Fable
review of the whole diff since the stage 7b head with a scoped re-review of its fix wave. Every commit is signed by the
host key and carries no trailer; no merge, tag or version change; nothing under `src/simulatte/` changed.

## The rebase

`git rebase 184bd2a0` replayed the 29 commits of stages 7 and 7b. Two commits conflicted, both in documentation; every
other overlap merged by itself.

| Commit (old, rebased) | File | Base side | Studio side | Resolution |
|---|---|---|---|---|
| `6b72f924`, `c6f823ee` | `CLAUDE.md` | the "Plant warehouse" bullet extended by plan 3's fixes and plan 4 (W80, the reference policies, the demand generator, the known limits) and the old "Layout and Studio" bullet | the old plant bullet and the "Layout and Studio" bullet saying what the map draws | the base's plant bullet, then Studio's "Layout and Studio" bullet |
| same | `specs/2026-12-02-warehouse-design.md` | status: plan 4 implemented, "Plan 5 is not implemented"; plans line "plans 4 and 5 are not"; decision ids `W1` to `W87` | status: plan 5 implemented except Task 69, "Plan 4 is not implemented"; plans line; ids `W1` to `W78` | the base's status with Studio's plan 5 sentence in place of "Plan 5 is not implemented"; plans line "1, 2, 3, 4 and 5 (except its Task 69) are implemented"; the base's ids |
| `519cc4e6`, `153f0d1b` | `CLAUDE.md` | as above | the "Layout and Studio" bullet gains `production_line` | the base's plant bullet, then Studio's new bullet |
| same | the design | as above | plan 5 complete (Task 69 by stage 7b) | the base's status with Studio's new plan 5 sentence; plans line "1, 2, 3, 4 and 5 are implemented" |

`CHANGELOG.md`, `skills/simulatte-intralogistics/SKILL.md`, `docs/guides/studio-map.md` and `docs/development/studio.md`
merged without conflict and were read: the base's plant and plan 4 text and Studio's text sit side by side, and no
sentence of one contradicts the other (the reviewer checked the same, including that no "plain glyph", "until plan 5"
or "seven canvases" survives). The design's "Decision ids" line says `W1` to `W87` on the base although W88 to W90 are
in its table; that is the base's line and was kept.

Old and rebased commits, in order: `80958ad8` `ffc55f4c`, `45fc907e` `ed5bf913`, `7cc78d65` `5de2ddc9`, `52f375bd`
`31e4d1dc`, `73a9fe7f` `df81baed`, `74ba86b7` `33b9bf38`, `ed9f3e35` `8b67e2e8`, `bebeeca2` `2cb6beaf`, `495c335a`
`eec58a4b`, `6b72f924` `c6f823ee`, `8a4f1934` `ccfdaf9e`, `6ee62bfe` `600194f4`, `51c57412` `73851504`, `f1205531`
`43633b1c`, `e618adca` `291d691f`, `9561a9f2` `67f28e2c`, `6a5f7126` `66e167b5`, `630db035` `fbc22176`, `e0f2ced5`
`0f57d429`, `3a4f8b64` `6b8183cf`, `519cc4e6` `153f0d1b`, `f579352a` `4fcac7da`, `0408fc33` `fed5d604`, `901e1d10`
`4b2a4056`, `05892ec2` `14dcc511`, `b4648aeb` `78bef16e`, `f8551045` `35e9b7e1`, `a6addc39` `979d66eb`, `4cbd0f71`
`8ec531cb`. The research records and plans cite the old hashes; they resolve while `origin/feature/warehouse-studio`
and `origin/feature/warehouse-studio-rebased` exist. Two live documents were changed to the new ones (`78bef16e` in the
development page, `eec58a4b` in the design's status). The rebased branch was pushed as
`origin/feature/warehouse-studio-final` before any change of this stage.

## Items and commits

| Item | Commits | What |
|---|---|---|
| `Missing.error` | `e28f74c1`, `10f397cd` | `MissingReplication.error` declared (optional, for an older server); the missing table gains an "Error" column: one line as text, a longer or multi-line message as its first line (cut at 80 code points) with the whole text under a `<details>`; a dash when absent, null, empty or not text |
| W81, W82 | none | No Studio code, fixture or doc assumes a count KPI absent when zero or lists the plant's KPIs by name; the panels read KPI names from the report's rows; the regenerated `example_plant` and `example_traffic` fixtures pass Studio's suites |
| W80 | none | The fixture generators, `studio/harness` and `studio/bench` read no name that became private |
| W90 and plan 4's examples | none | Nothing on the Studio side names `ByAppointmentNearestVehicle` or counts the examples |
| The plant frame | none | `examples/plant_warehouse.py` changed on the base (the row rule for fleets B and C), but the run of seed 19 did not move: all thirteen frame fixtures regenerate byte-identical, the frame is still at 1,912 s, `check_plant` passes |
| Vehicle labels (step 3) | `f4f1fe4c`, `18554a45`, `9ad7e1a9`; review fixes `f6bb998a`, `36697450`, `a5e86813`; round 2 `add86228`, `51b41de7` | below |
| Frame time | `c46e6da1` | the guide's and the development page's figures after the vehicle labels |
| Result note | this commit | |

### The review's section "Plan 5", point by point

1. The stale copy of plan 5 on `feature/warehouse`: resolved by the rebase, which brings stage 7b's plan (Tasks 62 to
   70 built, P11 naming `stand-L<i>`). Stage 7b had done it.
2. The rack's cells overlapping by 0.3 m: done by stage 7b (`fbc22176`, `0f57d429`, rebased hashes), with a test on the
   plant frame.
3. `line-L1` and `stand-L1` beside `L1`, `production_line` in `CLAUDE.md`'s kinds, the expected conflicts: done by
   stage 7b (`plant.test.ts`'s "near its node" allows the offset; `CLAUDE.md` names `production_line`); the conflicts
   came as expected and are resolved above.
4. Matching (schema 1.2, `layered-v3`, the reader's kinds with `production_line`, the state fields, no truck
   placement): already true at stage 7b (`studio/packages/trace/src/layout.ts`); checked again here by the byte-identical
   regeneration of the fixtures and by the scene's `plant.test.ts` on the rebased tree.
5. The viewer's type of a missing replication: the failure fields were added by stage 7b (`67f28e2c`); `error`, which
   the fix round added after it, is added here (`e28f74c1`).

### The vehicle label rule

Vehicle labels are placed on every frame after the cached placement of facility names, counts and node ids, which they
never move or hide (`vehicleLabels` in `draw/map-labels.ts`, in a `LabelField` over a read-only view of the cached one).
The selected vehicle comes first, then the others in natural order of id. A label tries the place it always had (below
the symbol at symbol level, above the vehicle at true size), then the other side, then right, then left; it takes the
first that covers no text (facility texts, node ids, the vehicle labels before it), no other vehicle's body, and no
facility's box except the box that holds the vehicle's centre more than a pixel inside its edges (a rack's aisle, a
staging row, the inside of a dock or a parking area; a vehicle at a dock's mouth is outside), whose "P" or bolt it still
avoids. While a vehicle moves, its label keeps last frame's place while that place is free (the scene keeps it by
vehicle id and drops it when the level of detail changes). A vehicle label is never hidden: with no free place it takes
a place that covers no text (the held one first), over a box, a mark or a body, and if every place covers a text, the
held place, else its first.

What the renders show: in `plant-fit`, `C-1` is left of the vehicle, clear of the dock's frame (stage 7b's follow-up);
in `components-fit`, `B-1` sits above its vehicle, clear of `Rack`; in `components-true`, `A-1 · picking up` is off
`Parking A`. The browser specs' stored images hide labels and did not move.

**Reviews.** The Fable review of `8ec531cb..9ad7e1a9` and the rebase: no critical finding; three important: (I1) labels
change side while vehicles move, on a 1 px sweep 1.0 to 3.3 changes per 100 px with stays of 1 px; (I2) a forced label
lands on a facility text when a text-free place exists; (I3) the frame-time figures predate the change; and eight
minors. Fixed: I1 (the held place, `f6bb998a`, then also preferred in the fallbacks, `add86228`), I2, I3 (this stage's
bench, below), minors 4 (tests that could not fail), 5 (docs), 6 (changelog, the experiments guide), 7 (rebased hashes),
9 (the cache's mutable field), 10 (the culling margin of labels), 11 (the error cell's cut by code points). Left: minor 8
(below). The scoped re-review found every fix in place and no new defect; I1 reduced, not removed, and acceptable for
the release (the reviewer's worst-case sweep: components at 30 px/m 139 changes without memory, 119 with it before round
2; its replay predicted 72 after round 2; the implementer's six sweeps, 39 without memory and 22 with it, stays under 16
px from 9 to 1). Round 2 was read by this session (the placer's fallback order and the docs' wording).

## Gates

| Gate | Command | Outcome |
|---|---|---|
| Whole suite with coverage, `9ad7e1a9` (Python identical to the final commit: no `.py` file and nothing under `src/` changed after it) | `timeout 1800 uv run --all-extras pytest -n 4 -p no:cacheprovider -q`, 06:16:56 to 06:27:37, load 2.01 at the start, 2.73 at the end | `Required test coverage of 99% reached. Total coverage: 99.41%`; `9066 passed, 1 skipped, 12 warnings in 640.55s (0:10:40)`, exit 0 |
| Lint, format, types, `c46e6da1` | `uv run --all-extras ruff check`, `ruff format --check`, `ty check src` | `All checks passed!`, `708 files already formatted`, `All checks passed!` |
| Documentation, `c46e6da1` | `uv run --all-extras zensical build` | `No issues found` |
| TypeScript, `51b41de7` (the code of the final commit) | `pnpm -r --workspace-concurrency=1 exec vitest run --passWithNoTests --maxWorkers=4`, `pnpm typecheck`, `pnpm build`, `pnpm test:browser --workers 4`, 06:40, load 2.0 | trace 405, playback 24, scene 437, export 15, viewer 88, all passed; no type error; built; `120 passed (41.5s)` |
| Stored images, `51b41de7` | the recipe of `studio/browser/README-baselines.md` with `--platform linux/arm64` (`/tmp/s7c/baselines.sh`), 06:41 | all twelve images regenerated byte-identical to the committed ones (none changed: the shots hide labels); the check step `21 passed`, every `map shot` compared, none skipped |
| Wheel gate, `51b41de7` | `package_assets.py` (`Packaged 14 Studio assets`), `uv build --wheel --out-dir /tmp/s7c/wheel-064213/dist`, a fresh Python 3.14 venv with `simulatte-0.18.0-py3-none-any.whl[studio]`, `installed-smoke.mjs ... shop_small.simtrace`, `studio-smoke.mjs ... <browser> required` for chromium, firefox and webkit | `"errors":0` in all four, every checked field `true` |
| Frame time, `51b41de7` | `/tmp/s7c/bench.sh` (stage 7b's script: `studio/bench/serve.py` and `run.mjs`, three runs each, the workloads of stage 7b in `/tmp/studio-map-bench/`), 06:43, 1-minute load 3.80 to 4.16 | Chromium on ANGLE Metal, `softwareRendered` false; `plant100` `renderP95` 5.8 ms in all three runs, `fleet100` 4.6, 4.5, 4.4 ms; budget 16.7 ms (stage 7b: 5.9 and 4.4 to 4.5) |
| Placement in Node | the implementer's measurement, `estimateWidth` behind a cache, median of 50 | 100 vehicles: 0.14 to 0.18 ms at load 1.13 to 1.16 (0.15 to 0.23 ms with the memory, at load 3.4 to 3.8); 1,000 vehicles of `lanes1000`: 1.2 to 1.7 ms |
| Fixture generator | `tests/core/test_map_frame_fixtures.py` (Task A) | 2 passed; the thirteen fixtures regenerated byte-identical |

The suite's time is not a timing measure (other sessions ran on bigboss). The bench ran at a load of about 4, above
stage 7b's 3; its figures equal stage 7b's within 0.1 ms.

## Decisions taken that the assignment did not fix

1. A vehicle label is never hidden: hiding would make labels blink as vehicles pass one another, and at symbol level a
   label is a vehicle's only name. Cost: in a crowd a label still lies over a box, a mark or a body (`A6` over a bolt in
   `sprites-symbol`), and over a text when every place meets one (`A14`, `A15` by `B1` in `warehouse-symbol`).
2. Vehicle bodies are obstacles to other vehicles' labels; the dashed ring of a waiting vehicle is not.
3. A label may cover the box that holds its vehicle (by point, not by owner). Cost: `B-1`'s label crosses the dashed
   border of `parking-B` in `plant-fit`.
4. The held place survives a seek and a change of scale within a level of detail. Cost: the same instant can show a
   label on another side after a seek than when played up to, and an export (its own scene) can differ from the viewer
   by a label's side; stated in the development page.
5. The review of Task A (29 lines of display code) was done by this session, not by a separate seat, since the
   assignment allows two subagents and the Fable review covered the diff again.
6. The bench reused stage 7b's recorded workloads rather than regenerating them, so that the figures compare the Studio
   change alone.

## Left open, and for whom

- **The coordinator:** the review's minor 8, `specs/2026-12-02-warehouse-design.md` (about line 1064) still lists
  "Plan 5: the plant drawn in Studio" under plan 4's dated "Left open", against the status line; the design's "Decision
  ids" line stops at `W87` while W88 to W90 are in its table (both base lines). `docs/guides/intralogistics.md:707` says
  "all six examples" where there are eight (base file). The stored images were made on linux/arm64 and CI is x86_64
  (as in stages 7 and 7b).
- **Studio, minor:** labels can still change side as a vehicle moves, when the held place stops being free (the
  reviewer's worst case above); in crowds vehicle labels overlap boxes, marks, bodies and, when every place meets one,
  texts (`components-true` at 30 px/m: `B-1 · to Staging` over node `R2`, `B-2 · to Rack` over `SJ2` and `SA2`, `C-1 ·
  dropping off` over `DK`); node circles, arrows, wait lines and rings are not obstacles, so at true size node ids touch
  the staging cells' arrows (`plant-true`), as stage 7b recorded; facility texts are not kept off vehicle bodies (they
  are placed first and cached); obstacles are axis-aligned boxes; the tests use `estimateWidth`, wider than Pixi's
  measure, and the scene's drawing path is covered by smoke tests and the harness renders only, since the stored images
  hide labels; the Node figure leaves out Pixi's measure of changing true-size texts (the GPU bench includes it, but at
  the fitted zoom, symbol level).

## Processes

At the start the coordinator's suite (four workers) ran in `.worktrees/warehouse`; this session rebased meanwhile and
started its first batch (the whole suite) at 06:16, after that suite had ended. The subagents checked `pgrep` before
each batch and waited where needed. At most two subagents at once, one batch at a time, at most four workers, every run
bounded by `timeout`, nothing detached; the stored images ran in a `--rm` container; no process or container of this
stage was left. Other sessions' processes were not touched. Scratch: `/tmp/s7c/`, `/tmp/s7c-renders-B/`,
`/tmp/s7c-renders-fix/`, `/tmp/s7c-renders-fix2/`, `/tmp/s7c-scratch/`; the ledger, briefs, reports and review packages
in the git-ignored `.superpowers/sdd/stage-7c/`.

## Verified and not verified

Verified on bigboss: every gate above on the commits named; the rebase's resolutions by this session and by the Fable
reviewer; the renders, looked at by the implementer, the reviewer and this session, copied (all 27, from `c46e6da1`) to
`/Users/davide/.local/state/simulatte-warehouse/studio-renders/final/`.

Not verified: the comparison of the stored images on x86_64; CPython 3.12, 3.13 and 3.15 and the PyPy lane (no Python
changed in this stage); live playback in the viewer by eye (the label sweeps are in Node); the frame time at true size;
the native Windows and macOS lanes; `publish.yml`.
