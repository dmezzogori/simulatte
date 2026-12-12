# Review round B of the warehouse release: result

Studio's part of the rulings of 2026-12-10 (`ruling-2026-12-10-interactive-review.md`): W100 (the trace records the
yard and the orders; the Overview and the map show them), D5 (a truck at a dock reads as a truck) and D1 with the final
review's C8 and C12 (a legend; the rack's click detail; orders in the Overview). Branch
`feature/warehouse-review-studio` from `16f7bc1f`, worktree `.worktrees/warehouse-studio`, host bigboss. The plan is
`plans/2026-12-10-warehouse-review-round-b.md` (written by the controller, since the assignment gave none).

Work was done by subagent-driven development: one implementer per task (Opus for Tasks 1 to 4 and the final fixes,
Sonnet for Task 5), a review of each task (Fable for Tasks 1 to 4, Sonnet for Task 5 and for every scoped re-review), and
one Fable review of the whole branch, whose findings were fixed in one wave and re-reviewed.

## Tasks and commits

| Task | What | Commits | Review |
|---|---|---|---|
| 1 | W100: the plant coordinator's recorded state | `c97e286f`, `252e3cd7`, `00b95680`, `735c9878` | approved; one fix round (the counts renamed, unreachable branches) |
| 2 | W100 in Studio: Overview Yard and Orders, the yard's count by the docks, details naming orders | `b63b9482`, `3edd48ed`, `00f6ade3` | approved with minor findings, carried into Task 3 and 4 |
| 3 | D5: a truck at a dock drawn as a truck; Task 2's minor findings | `30050291`, `1ce3e96a`, `4d0a562b`, `d6d6077d` | one fix round (windscreen threshold, the dock's count) |
| 4 | D1, C8: the legend, the rack's detail; tests of the Overview's new sections | `0d315e8c`, `0c21f23f`, `50ac2b84`, `b15a616a` | one fix round (two legend sentences, a CSS rule, accessibility) |
| 5 | Stored images, renders, bench, documents | `f1b621f8`, `d6887ebf`, `064414c8` | approved with minor findings |
| Final | Whole-branch review fixes | `8d054535`, `1bac2dc3`, `f17b769b`, `f1ed215e` | re-review approved |
| 6 | The coordinator's follow-up of 2026-12-10: the trailer fills by its order's progress, the yard's mark an outlined trailer, late orders in amber on the map | `0a578cba`, `c90f1064` | approved (Fable) with minor findings, carried into Task 7 |
| 7 | Task 6's follow-ups: "past appointment", the stored shot `plant-yard-true`, stored images, renders | `f8224504`, `805a4be0`, `682dbe62` | one fix round (stale shot counts, the fit test against the cap) |

The plan is `a4b23ff8`. The note was first committed as `f509d48b` and pushed; Tasks 6 and 7 followed, and this
amendment is the last commit.

## What the recorded state now holds (W100)

The plant's coordinator (entity id `coordinator`) has its own entity kind, `plant_coordinator`, registered when
`simulatte.intralogistics.plant` is imported. Its recorded state:

- `requests`: the open transport requests, as before.
- `yard`: the trucks waiting in the yard, in the order the yard serves them, each `{"order": <id>, "arrival": <s>}`.
  A truck enters at its arrival (T-01) and leaves at its admission (T-03); at the truck's `entity.created` and
  `truck.arrived`, which come just before `truck.admitted`, it is still in `yard`.
- `orders`: the open orders (issued and not completed) by id, each with `appointment`, `deadline`, `release`, `state`
  (the furthest reached of `issued`, `released`, `assigned`, `in_yard`, `at_dock`), `quantity`, `staged` (drop-offs
  made for it in its area so far; it never decreases), `loaded`, `area`, `dock`, `area_freed`, `truck_arrival` and
  `truck`. An order leaves at its completion (T-07). Every change is a whole-record `put`.
- `completed` and `completed_late`: the orders completed since the start of the run, warm-up included, and of those the
  ones whose truck left after the deadline. They are not the windowed KPI `orders_completed`.

Only what has happened or been released is recorded: `truck_arrival` and the yard entry are written when the truck
arrives, and the demand trace's deviation is never copied. No event is scheduled at a deadline, so an open order is
late when the frame's time is past its `deadline`; a reader computes it.

Events: the order events that change the state (`order.issued`, `order.released`, `order.assigned`, `area.freed`,
`truck.yard_arrived`, `truck.admitted`, `order.completed`) now declare `plant_coordinator` touches and carry deltas;
two new events, `order.staged` and `order.loaded`, follow the `pallet.moved` of a drop-off for an order in its area and
into its truck; `request.opened` and `request.closed` touch both `coordinator` and `plant_coordinator`. Orders stay
plain objects (W44): the coordinator records them.

## What it moved

Semantic digests of plant runs only (no non-plant digest or fingerprint pin moved):

| pin | before | after |
|---|---|---|
| `test_determinism.py` `DIGESTS["SR-01"]` | `c91b7eb3f01b64755605cb2c05824eaf66ec94e751d26ce7c85686b681577e68` | `ba081d6e84517735584a484c787d13d9c9b1c8e278ed550a4050e9c16037782d` |
| `test_determinism.py` `DIGESTS["SR-03A"]` | `7c85d7a6eb1c3fce52f2e19d8bb0543e0a65af409a52f7d88793a5d779011168` | `ba09e1c8a163ef915b8b9f3b45248823be7c1df0c90fddcc4ccd1422d6af6b6e` |
| `test_named_scenarios.py` `DIGESTS["SR-01"]` | `9f0550387999cc8d31978c179835fdf09d71678db6bb3b02f3473003b2e322ed` | `a388e35ec485b8a6fa5dbf759cec18532f704fab478b6faa8d38b1ddd9b5be59` |
| `test_named_scenarios.py` `DIGESTS["SR-02"]` | `3e20ea6245e8395775039a5933d1642441e795f45ace057fce44ea6f6c2cdf8b` | `b8a35b0094523c586ffc8d2c5fda5819c1f3a3470cb8f6e68b09c855f83b6bc3` |
| `test_named_scenarios.py` `DIGESTS["SR-03A"]` | `5b4e0fea2e0f2c14892ff7be89a4e988a8ca6511cbf0b536c37b19209a9343ce` | `5e8ce30e1ede667a78487a75eff7ac249f3205a1181166ea351b2994f6d91fac` |
| `example_plant.simtrace` fingerprint (not pinned) | `fc512188820eb4fe584da43cd7ce0c73343154f0c58dc115da0aec0b35effe21` | `6293b2544c4c4a3ac0da15969e950813f83add3e18343d2ee6b595272ce1f58d` |

Other expectations: `test_slot_contract.py::test_ac41_each_slot_decides_only_what_f24_lists` allows an `AssignArea` to
change the entity `coordinator` (its order's record): `set()` became `{"coordinator"}`. The label-sweep test of the map
(`studio/packages/scene/test/map-labels.test.ts`) pins the count with memory (`total(held) <= 14`) instead of a ratio.

Fixtures (sha256 prefixes):

- `tests/fixtures/traces/generated/example_plant.simtrace` `0ef48027b3d353d1` -> `9139f0a50bf18830` and its
  `.expected.json` `8fc64abfd5bc110c` -> `04dea320d39ab90b`: by content (the kind, the events, the fields; the
  expected JSON's chunk-boundary cursors moved because the run has more events).
- `example_components.simtrace` `654b56d24da42484` -> `e75998762e982c9e` and `example_traffic.simtrace`
  `d4ee632a746da11e` -> `2391e1cb8626a5d6`: by catalog bytes only (the touches of the request events); their digests and
  expected JSON are unchanged.
- `generate.py` also rewrites `cell_ops`, `layout_full`, `lumscor` and `shop_small.simtrace` (their catalogs gain
  `run.failed` and their headers the kind `node`, a staleness from before this round, which the fixture test does not
  see because it compares canonical content). They were restored by hand; whoever regenerates must do the same.
- `studio/fixtures/map/plant.json`: by content (`788b3d9801382ca8` -> `dbd2c61a67aac9ce`); new frame
  `studio/fixtures/map/plant-yard.json` (SR-01's plant under the tests' controller, seed 9,950,200, three fixed
  orders, at 2,480 s: two trucks in the yard, an order at its dock, two orders late).
- The plant layout bundle and its hashes did not move (the coordinator is not a bundle target).

Stored map images (`studio/browser/map.spec.ts-snapshots/`, made in the arm64 Playwright container by the README's
recipe): `warehouse-symbol`, `warehouse-select-vehicle`, `components-fit` and `plant-fit` (the truck at a dock; the
plant's fitted scale also changed with the room reserved for the yard's text). The other eight did not move. Also
`docs/assets/studio-map-warehouse.png`.

Hand chronologies: SR-01's chronology test selects the events it compares by type, so the new events are left out (a
comment names W100); it passes unchanged. With `order.staged` and `order.loaded` filtered out, the event streams of six
runs (SR-01, SR-02 and SR-03A under the named policies, SR-01 and SR-03A under the test policies, the yard scenario)
are equal before and after in type, time, payload and order (11,176 to 23,700 events each; scratch comparison, not
committed). Observers change nothing: a new test runs SR-03A with no subscriber of the plant events (asserted through
`env.wants`) and with a full `TraceRecorder`, and both end in the same state, the recorded yard, orders and counts
included; `state_at` at the trace's last cursor equals it. It sits in the plant's `test_determinism.py` rather than
`tests/core/test_invariance.py`, because no core test imports the plant's test support.

A trace recorded before this round reads as before: in Python the coordinator is `{"$kind": "coordinator", requests,
label}`; Studio shows its open requests and no yard or orders.

## What Studio shows

- **Overview**: a Yard section (the count, each waiting truck with its order and how long it has waited) and an Orders
  section (the open, late and completed counts, and a line per open order: its state, appointment, area and dock,
  staged and loaded against its quantity, late or on time), from `map/shipping.ts`.
- **Map**: `yard · N trucks` beyond the docks' closed ends, with a small truck mark at true size (a symbol, not a truck
  entity); the fit reserves room for it on that side. A truck at a dock is a violet trailer with a dark cab and a
  windscreen at the dock's closed end, filling with brown from the cab; an empty dock is its bracket alone. The dock's
  count is the order's progress, `order-1 · 4 / 5`, or the truck's label and bed count without an order.
- **Map, after Task 6** (the coordinator's follow-up of 2026-12-10): the trailer fills by its order's progress,
  `loaded / quantity` clamped to 0..1, so a truck whose order is complete looks full; by its bed without an order or a
  recorded quantity. The yard's mark is a truck in outline, 34 by 12 px (a long trailer, a 3 px gap, a cab of 8 px with
  a windscreen line), nothing filled. A dock's count is amber (`PALETTE.waitingText`) while its truck's order is past
  its deadline, a staging area's while the order it holds is; the yard's text adds ` · K past appointment` for the trucks
  past their order's appointment and is then amber, its mark too (`PALETTE.waiting`). All from the recorded state and
  the frame's time (`time > deadline`, `time > appointment`). The first wording of the yard's text, `overdue`, could be
  read as the Overview's `late` (past the deadline) or as a truck that has not arrived; `past appointment` is the term
  the map, the legend, the guide, `CLAUDE.md` and the changelog now use. An amber count at a dock names an order past
  its deadline; at a staging area it marks that it holds such an order (its count is its occupancy), and the legend and
  the guide say so.
- **Task 6 follow-up** (review of Task 6, 2026-12-10). A stored shot, `plant-yard-true` (`frame=plant-yard` at 30 px
  per metre, centred on dock-D0 and the yard's mark), pins the trailer filled by its order's progress (pallet brown) and
  the truck's cab (dark violet); `map.spec.ts` compares thirteen canvases now. With labels hidden the yard's text and
  its mark, and the amber counts, are not drawn, so the shot cannot pin them: the harness render `plant-yard-true`
  shows them. Regenerated in the Playwright container (`linux/arm64`): `plant-fit` (moved by Task 6's wider fitted
  scale) and the new `plant-yard-true`; the other eleven images are byte-identical. Constants changed, both from Task 6
  and with their reasons: `YARD_MARGIN_SHARE` in `studio/packages/scene/src/draw/fit.ts` 0.3 -> 1/3 (Task 6: the longer
  text no longer fitted whole on the 640 x 360 canvas of the fit test, cut 6 px past the edge) and then 1/3 -> 1/2 (this
  follow-up: `past appointment` makes the text reach 307 px past the dock, against about 220, which a third of a canvas
  800 or 640 px wide no longer holds; the share binds only on canvases narrow enough to cut the text). With the half,
  the narrow-canvas check of `shipping.test.ts` (200, 234 and 640 px, with `plant`'s short text and `plant-yard`'s long
  one) now asserts against the cap, that the strips' span is more than 60 % of `width - 64 - YARD_MARGIN_SHARE * width`
  (the constants are exported from `fit.ts` for it), instead of a fifth of the width (23.7 px of 200 px at the half). And the vehicle-label sweep bound in
  `studio/packages/scene/test/map-labels.test.ts` 14 -> 15 (Task 6: the fit reserves the yard mark's width even at
  symbol level, so the wider mark changes the fitted plant's scale; measured 26 changes without memory and 15 with, the
  memory still roughly halves them). Open as follow-ups: the yard mark's look at true size (an outlined truck of 34 x
  12 px, not judged by a first-time user yet), and the amber's contrast on a floor strip, about 3.4:1, as the labels of
  waiting vehicles already have; a fixed widest yard text for the fit remains the better cure for the margin.
- **Details**: a dock names the order at it and the orders of its areas; a staging area the order it holds; a truck
  its order; a rack says that it is the two faces of one aisle and that at true size a band's rows are its levels,
  level 0 by the aisle (only where the map draws it so).
- **Legend**: a panel beside the map (a dockview panel in the viewer, a column in the offline player), shown and hidden
  from the toolbar's Legend button, remembered by the viewer; its swatches are drawn by the map's own drawing code. It
  covers the warehouse first (the rack rule with a figure, the truck, the empty dock, the yard), then vehicles with
  their states and fleet stripes, pallets and reservations, lanes, held floor and wait lines, and the job trail.

## Renders

In `/Users/davide/.local/state/simulatte-warehouse/studio-renders/review/` (its README names each file): the plant
fitted and at true size; the yard frame fitted, at true size, with its Overview and with the dock's detail; the
rack's detail; the legend beside the plant. What still looks wrong to a first-time user:

- The trailer fills by the bed (4 of 33 positions) while the count beside it says `order-1 · 4 / 5`: a truck about to
  leave looks nearly empty. This is the controller's ruling (the trailer is drawn to scale); the guide and the legend
  say it. (Changed by Task 6: the trailer fills by the order's progress.)
- The yard's truck mark at true size (24 x 10 px) reads more like a battery than a truck. (Changed by Task 6: a truck
  in outline, 34 x 12 px.)
- Lateness is in the Overview and the details only; nothing on the map marks a late order. (Changed by Task 6: amber
  counts and the yard's trucks past their appointment.)
- Zoomed out, a rack group fills from its back edge; at true size level 0 is by the aisle, so the same pallets change
  side at the detail threshold (issue #117).
- At true size the plant's labels are crowded (node ids over staging cells; final review C9, deferred).

## Gates

On `f1ed215e` (the code of the final commit; this note adds a document only), bigboss (Apple M4 Pro), CPython 3.14.3.

| Gate | Command | Outcome |
|---|---|---|
| Python suite under coverage | `uv run --all-extras pytest -n 4` (load 3.87 at the start, 5.18 at the end: another session's tests) | `9089 passed, 1 skipped, 12 warnings in 582.05s`; `Required test coverage of 99% reached. Total coverage: 99.41%` |
| Lint, format, types | `ruff check src tests benchmarks examples docs`, `ruff format --check ...`, `ty check src` | `All checks passed!`, `590 files already formatted`, `All checks passed!` |
| Studio unit tests | `pnpm test` | trace 405, playback 24, scene 484, export 15, viewer 98: all passed |
| Studio typecheck, build | `pnpm typecheck`, `pnpm build` | done; built |
| Browser specs | `pnpm test:browser` (macOS; the map shot comparisons skip there) | `126 passed (2.0m)` |
| Map shots against the stored images | `playwright test map.spec.ts --project chromium` in `mcr.microsoft.com/playwright:v1.64.0-noble`, arm64 | `23 passed`: the twelve shots compared |
| Wheel | `package_assets.py` (`Packaged 14 Studio assets`), `uv build --wheel`, a Python 3.14 venv with `simulatte-0.18.0-py3-none-any.whl[studio]`, `installed-smoke.mjs ... shop_small.simtrace`, `studio-smoke.mjs ... <browser> required` for chromium, firefox and webkit | `"errors":0` in all four, every checked field `true` |
| Overhead (CI `bench` job, "Mode none") | `run.py --mode none --warmup 1 --repeat 5 --processes 3` on `jobshop10-u90-5k` and `-u95-5k`, head an editable install, base `simulatte==0.12.0` with the head's dependency versions and its stripped copy; load 1.27 at the start, 2.48 at the end | pass: released 0.12.0 -24.9 % (u90), -22.4 % (u95), limit +5.0 %; stripped +8.0 %, +9.4 %, limit +12.5 % |
| The plant's event path | `benchmarks/plant_load.py --seeds 20261129 --horizon 2000000` (SR-04, named policies, `WaitOnly`, no subscriber), `16f7bc1f` and `f1ed215e` alternated, two runs each, one at a time; load 2.05 at the start, 1.47 at the end | 4,474,216 steps in both; wall 218.96 s and 224.18 s before, 224.03 s and 223.62 s after (within the spread of the runs before) |

The overhead gate's job-shop workloads do not run the plant, whose event path the recorded state is on; the last row
measures that path: the records change whether or not anyone subscribes, and the run without a subscriber costs the
same before and after.

The suite also ran after Task 1 (`735c9878`): `9089 passed, 1 skipped`, 99.41 %, 571 s.

Frame time (`studio/bench`, `plant100` at the fitted zoom, ANGLE on Metal): `renderP95` 6.2 to 6.4 ms on `d6887ebf`
(load 2.4 to 2.8) and 6.2 ms on the final fixes (load 2.6 to 3.1), against 5.8 to 6.0 ms before this round; inside the
16.7 ms budget. The documents give the new figure.

Gates after Tasks 6 and 7, on `682dbe62` (the code of the final commit; the amendment of this note adds a document
only), bigboss, CPython 3.14.3. No Python source or test changed after `f1ed215e`, so the overhead gate and the plant's
event path were not run again.

| Gate | Outcome |
|---|---|
| Python suite under coverage, `uv run --all-extras pytest -n 4` | `9089 passed, 1 skipped, 12 warnings in 601.17s`; `Total coverage: 99.41%` (load 2.84 at the start, 5.66 at the end). A first run on the same code, started at load 8.71, failed one test, `tests/execution/test_replay.py::test_kpi_replication_replayed_at_full_is_verified` (9088 passed); the file passed alone (6 passed) and the rerun above passed whole. No Python changed after `f1ed215e`, where the suite passed; read as intermittent under load, as the execution tests' known flakiness under xdist, not investigated further |
| Lint, format, types | `All checks passed!`, `590 files already formatted`, `All checks passed!` |
| `pnpm test` | trace 405, playback 24, scene 492, export 15, viewer 98: all passed (scene 492 counts one untracked probe file a subagent left in the worktree, `studio/packages/scene/test/tmp-reach.test.ts`, which is not committed; 491 without it) |
| `pnpm typecheck`, `pnpm build` | done; built |
| `pnpm test:browser` (macOS) | `129 passed (2.0m)` |
| Map shots in the arm64 Playwright container | `24 passed`: the thirteen shots compared, `plant-yard-true` included |
| Wheel (as above, a fresh build) | `Packaged 14 Studio assets`; `"errors":0` in `installed-smoke.mjs` and in `studio-smoke.mjs` for chromium, firefox and webkit |

Not verified: the stored images on x86_64 (the README's residual risk, as before); Firefox and WebKit for the legend's
panel outside `pnpm test:browser`'s viewer spec; the legend in presentation mode.

## Decisions taken that the plan did not fix

- The plan was written by the controller; it named the plant coordinator's kind wrongly (`coordinator`: one kind has
  one schema). Ruling: the plant coordinator gets its own kind, `plant_coordinator`, so that only plant runs' digests
  move and the generic layer records nothing about orders. Cost: the request events name the plant's kind in their
  touches (catalog bytes of every trace with them), and another `Coordinator` subclass with a kind of its own would need
  the same (follow-up below).
- The state holds open orders only, with the counts `completed` and `completed_late`; no event at a deadline.
- The counts are named `completed` and `completed_late`, not `orders_completed`, which is a windowed KPI.
- `staged` counts drop-offs since the assignment (progress), not what stands in the area now.
- The dock's count with an order is the order's progress; the trailer's fill stays the bed's, drawn to scale.
  Superseded by the coordinator's follow-up of 2026-12-10 (Task 6): the trailer fills by the order's progress.
- The legend is a panel beside the map, not over it (the overlay hid the docks it explains).
- `stripesOf` calls `rackStriped`: for a rack without its recorded constants at true size with a merge factor above 1,
  `frameRack` now marks group boundaries rather than every vertical, as its fill already did. Every 0.19.0 rack records
  its constants, so only hand-built or older frames reach it.
- W100 is in the design's decision table ("Decided by Davide on 2026-12-10"); W94 to W99 are round A's.

## For the plant guide and the companion

Done after the rebase, when the files became this round's to edit (`a8fae23f`, `1f18a96e`, `23422677`).

Not edited here. They should say:

- The plant's coordinator is the entity `coordinator` of kind `plant_coordinator`. Besides the open transport
  `requests` it records the `yard`, the trucks waiting for a dock, each with its `arrival` and in the order the yard
  serves them; the open `orders` by id, each with its `state`, `appointment`, `deadline`, `release`, `quantity`,
  `staged` and `loaded` so far, `area`, `dock`, `area_freed`, `truck_arrival` and `truck`; and the counts `completed`
  and `completed_late` since the start of the run, warm-up included.
- Only what has happened is recorded: a truck's arrival is not in the state before the truck reaches the yard, and a
  deadline has no event, so an open order is late when the frame's time is past its deadline.
- `order.staged` and `order.loaded` follow the `pallet.moved` of a drop-off for an order in its area and into its
  truck; `staged` never decreases, and the area's own count says what stands in it now.
- `completed` and `completed_late` count orders since the start of the run; the KPI `orders_completed` counts those of
  the observation window.
- Studio shows the yard, the orders and a legend; a recording made before this round has neither yard nor orders.
- The companion's events (near T-01 to T-07 and A-30) gain the two events, and W44's "order events touch no entity" is
  amended: orders stay plain objects and the coordinator records them.

## The rebase onto round A (2026-12-11)

On the coordinator's instruction the branch was rebased onto round A's final commit `66a205f7` (W94 to W99 and W101;
its note is `specs/research/2026-12-02-warehouse-review-round-a-result.md`) and pushed under a new name,
`feature/warehouse-review-joined` (a force push is refused on this machine). The 30 commits of this round kept their
messages, authors and dates and are signed; the rebase's review redid the three-way merge of every file both rounds
changed and found each resolution equal to it.

- **Conflicts.** `example_plant.simtrace` (binary: regenerated below) and `CLAUDE.md`'s plant paragraph (round A's text
  with this round's `plant_coordinator` clause). `CHANGELOG.md`, `docs/api/intralogistics.md`,
  `docs/development/studio.md`, the design spec, `plant/__init__.py` and the three plant test files merged without a
  conflict. W100's row merged into the old decision table and was moved into the amendment's table, between W99 and
  W101 (`e1d7140b`).
- **No pin moved.** Round A names `AssignAtRelease` in every pinned run, and this round's W100 digests were computed
  under the same policies; recomputed on the joined head, SR-01, SR-02 and SR-03A match (SR-01 under the reference set,
  `AssignAtRetrievalStart`, gives another digest, which no test pins).
- **Fixtures.** Only `example_plant.simtrace` moved (`9139f0a5` -> `98f53701`: W100's coordinator and W101's KPI
  `orders_completed_in_window`; it verifies, its digest is this round's `6293b254...`) (`d27ab6cd`). The expected JSON,
  every map frame and all thirteen stored images came out byte-identical (regenerated in the arm64 container and
  compared), so none was committed; `docs/assets/studio-map-warehouse.png` did not move either.
- **The slot contract.** A parametrized test runs every named area assignment, `AssignAtRetrievalStart` included, and
  each changes only the coordinator (`fb1c8d0e`); a second case, with the truck already in the yard, changes exactly
  the coordinator, the dock and the truck, through the fixed admission rule that the assignment runs (companion F-21;
  `4d0509d1`). That admission inside the decision is the original plant's (`_assign_area` ends with `admit()`); round A
  made it the ordinary case of an early truck and this round made it also write the coordinator's record.
- **The realistic plant in Studio.** `examples/plant_realistic.py` (1,050 rack slots in seven racks, 22 vehicles 6/8/8,
  4 lines, 6 docks; the coordinator's "21" is its count of trucks) recorded at `full` level: the trace verifies, and
  `state_at` at 26,600 s shows `yard` with one truck (order-12, past its appointment) and 28 open orders. Renders in
  `studio-renders/review/` (`realistic-fit-panel.png`, `realistic-fit-scene.png`, `realistic-true-docks.png`,
  `realistic-true-dock.png`). Fitted (about 8 px/m), the docks, their trucks filled by their order's progress with
  `order-N · k / 33`, and the amber `yard · 1 truck · 1 past appointment` read well; of the seven racks two show their
  name and count, the others and most area names are hidden rather than overprinted; rack bands and staging cells show
  their fill as texture; all 22 vehicles are drawn, a few labels lie over pallets in the busy staging aisle. At about
  15.6 px/m cells and pallets are countable; at about 30 px/m node ids crowd the staging cells (the known limit). The
  Overview carries what the fitted map cannot (every vehicle, the yard's waits, the orders). With seed 1 the yard holds
  at most one truck for any stretch of time.
- **Frame time**, `studio/bench` on the realistic trace at the fitted zoom, Chromium on ANGLE Metal, Apple M4 Pro,
  three runs at a 1-minute load of 1.7 to 2.4: `renderP95` 6.2, 6.3 and 6.0 ms (`plant100`: 6.2 ms), cold seeks about
  36 ms at the median (`0f83b096`, in `docs/guides/studio-map.md`).
- **The documents.** The plant guide and the companion gained the sentences of the section above (`a8fae23f`; the
  companion's new rule T-08 lists every event that changes the coordinator's record; W44 amended by W100); the
  contrast of `completed` with both KPIs, `orders_completed` (orders due in the window) and round A's
  `orders_completed_in_window` (completions in the window), in the coordinator's docstring, the events guide, W100's row,
  the guide and the companion (`1f18a96e`); the design amendment's introduction now holds W94 to W101 (`ad06a02a`); the
  changelog no longer lists the piped `simulatte view` link, which round A fixed (`d38bb25f`); the agent skill's
  reference names `order.staged`, `order.loaded` and the `plant_coordinator` (`5d15f455`); the rebase review's
  document fixes (`23422677`).

Gates on the joined head, `23422677` (the code of the final commit; the amendment of this note adds a document only),
bigboss (Apple M4 Pro), CPython 3.14.3, 2026-12-11:

| Gate | Outcome |
|---|---|
| Python suite under coverage, `uv run --all-extras pytest -n 4 --ignore tests/execution/test_tmp_race_before.py` (round A's untracked scratch file, as its note does) | `9161 passed, 1 skipped, 12 warnings in 667.45s`; `Total coverage: 99.41%`; load 2.28 at the start, 2.58 at the end. Also on `5d15f455` (the same code before the last documents commit): `9161 passed, 1 skipped in 657.89s`, 99.41 % |
| Invariance, `tests/core/test_invariance.py` and `tests/intralogistics/plant/test_determinism.py` | `20 passed` |
| Lock, lint, format, types | `uv lock --check` `Resolved 79 packages`; `All checks passed!`; `597 files already formatted`; `All checks passed!` |
| Docs | `zensical build`: `No issues found` |
| `pnpm test`, `pnpm typecheck`, `pnpm build` | trace 405, playback 24, scene 492 (one is the untracked scratch file `tmp-reach.test.ts`), export 15, viewer 98: all passed; done; built |
| `pnpm test:browser` (macOS) | `129 passed (2.0m)` |
| Map shots in the arm64 Playwright container | `24 passed`: the thirteen shots compared |
| Wheel | `Packaged 14 Studio assets`, `uv build --wheel`, a Python 3.14 venv with the wheel's `[studio]`: `"errors":0` in `installed-smoke.mjs` and in `studio-smoke.mjs` for chromium, firefox and webkit |

Not run again on the joined head: the overhead gate and the plant's event path (round A changed no generic simulation
code and nothing on the no-subscriber path, by its note; this round's measurements stand). Round B's plant tests get
their first run on round A's Windows lane with this push.

## Open, for whom

- Follow-ups (the coordinator, as issues if accepted): a subclass kind of `Coordinator` inheriting its base kind's
  touches; a fixed widest yard text for the fit (more pressing now that the text grows with ` · K past appointment`);
  the legend's presentation mode and its Firefox and WebKit checks;
  the `test_determinism.py` assertion over four plant event types rather than every domain event; the stale catalogs of
  the four unrelated trace fixtures.
- Deferred by the rulings: issues #115, #116, #117; the final review's C6, C7, C9, C10, C11 and C13.
