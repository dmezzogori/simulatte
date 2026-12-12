# Review round B of the warehouse release: the yard and the orders in the trace and in Studio, the truck, a legend

**Assignment:** `/Users/davide/.local/state/simulatte-warehouse/review-round-b.md` (coordinator, 2026-12-10).
**Rulings it carries out:** `/Users/davide/.local/state/simulatte-warehouse/ruling-2026-12-10-interactive-review.md`:
W100 (D6, G9), D5, D1 (with the final review's C8 and C12, `specs/research/2026-12-02-warehouse-final-review.md`).
**Evidence:** `/Users/davide/.local/state/simulatte-warehouse/interactive-review/feedback.md` (D1, D5, D6, G9).
**Specs:** `specs/2026-12-02-warehouse-design.md` (decisions `W1` onwards) and `specs/2026-12-02-plant-warehouse-model.md`
(the companion: the plant's rules, cited as D-xx, A-xx, T-xx). **Binding execution rules:**
`plans/2026-12-02-warehouse-0-execution.md`.

Branch `feature/warehouse-review-studio` from `16f7bc1f`, worktree
`/Users/davide/Developer/simulatte/.worktrees/warehouse-studio`.

## Global constraints

- Work only in the worktree above. A second session works at the same time on `feature/warehouse`; do not edit
  `.github/workflows/ci.yml`, `src/simulatte/intralogistics/plant/policies*`, `plant/control.py`, `plant/sizing.py`,
  `docs/guides/plant.md`, `docs/tutorials/plant-warehouse.md`, `examples/` or the companion spec. What the plant
  guide or the companion should say about the recorded state goes into `docs/guides/studio-map.md` or into the
  task's report, for the result note.
- Commits: conventional, signed by the host key (the default configuration does it; never pass `--no-gpg-sign`),
  made with `SKIP=pytest` in the environment, no attribution or session trailer, linear history. Before every commit
  run `uv run --all-extras ruff check src tests benchmarks examples docs`,
  `uv run --all-extras ruff format --check src tests benchmarks examples docs` and `uv run --all-extras ty check src`
  by hand (the pre-commit hooks are not installed; do not install them). No merge, tag or version change; the controller
  pushes the branch once, at the end.
- Tests: before a commit, the test files the task names and the test files of every module it touched pass. Python:
  `uv run --all-extras pytest <files> -n 4 --no-cov` (at most 4 workers). Studio: from `studio/`, `pnpm test` and,
  when a canvas or the viewer changed, `pnpm build`.
- Processes: at most 4 worker processes in total, never two batches at once; a bound (event or step cap, or
  `timeout`) on every probe or plant run; nothing started detached (`nohup`, `&`, `disown`); check for and stop
  your own leftover processes before and after each batch. Other sessions' processes are not yours: leave them.
- Rules of the event layer (`CLAUDE.md`, "Events and entities"): every state change is a typed event
  (`@event_type`, `DomainEvent` with deltas declared in `touches`), emitted behind
  `if env.wants(Cls): env.emit(Cls(...))`; event construction calls no user code; observers never change results
  (`tests/core/test_invariance.py`).
- No realisation before its event (W76, W80): the recorded state holds only what has happened or been released.
  The demand trace's deviation (the truck's actual arrival before it happens) is never copied into the state.
- Nothing about papers, venues, deadlines or people other than Davide as maintainer anywhere in the repository.
- Plain prose in documents; British spelling as the surrounding documents use it.

## Task 1: W100, the recorded state of the yard and the orders (Python; Opus)

The plant coordinator (`src/simulatte/intralogistics/plant/coordinator.py`, `PlantCoordinator`, entity kind
`coordinator`) records today only `requests`. From this task its recorded state also carries the yard and the open
orders, so that a trace, `Trace.state_at` and Studio's frame can show them.

Required content:

- **The yard**: the trucks waiting in the yard, in the order of the coordinator's `_yard` queue as the plant serves
  it (`PlantCoordinator.yard()` order), each with its order id and its arrival instant (T-01). A truck leaves the
  yard at its admission (T-03).
- **The open orders**: every order issued and not yet completed, keyed or listed by order id, each with its
  appointment, deadline, release, its state (one value naming where it stands in its life, from issue to its
  truck at the dock), pallets required (its quantity), pallets staged (dropped off in its area for it) and pallets
  loaded (on its truck), its area and dock once assigned (A-11, A-12) and whether its area has been freed (A-13),
  its truck's arrival instant once arrived and its truck entity id once admitted. An order leaves the open orders
  at its completion (T-07).
- **Lateness once known**: an order's lateness becomes known at its completion, when it leaves the open orders.
  The coordinator's state also counts the orders completed and, of those, the late ones (`loading_end` after the
  deadline), so that the lateness that is known stays in the state. An open order past its deadline is late by
  what has happened, and a reader computes it from the frame time and the recorded deadline; record no event at a
  deadline instant (it would add SimPy events to the schedule).

Required mechanics:

- Every change is a delta of a typed event. Where an existing plant event marks the change (`order.issued`,
  `order.assigned`, `area.freed`, `truck.yard_arrived`, `truck.admitted`, `order.completed`), give that event type
  the coordinator's `touches` and its deltas. Where none does (a pallet dropped off in an order's area, a pallet
  loaded on its truck), add a plant event type emitted at the instant of the change, after the generic event it
  follows, constructed without user code and behind `env.wants`. Choose the state's wire shape with the existing
  `FieldSpec` types (`map` items are allowed) and keep it readable by Studio's trace reader and by
  `Trace.state_at`.
- The entity's `state()` and the replay of the deltas must agree at every event (the existing checks of the trace
  and of `PlantInvariants` will say so if they do not).
- New events must not move the time or the relative order of any existing event: check it on SR-01's hand
  chronology (`tests/intralogistics/plant/`, the chronology of SR-01's first order) and on the pinned regressions.
  Where a chronology test compares the full list of events, say in the test how it treats the new ones (filtered
  out with a comment naming W100, or listed), and keep every existing time and order.
- Observers never change results: a plant run without subscribers and one with a `TraceRecorder` at `full` level
  give equal results; add such a check for a plant run to the invariance tests if none covers the plant.

What it moves, and must be listed in the task's report with old and new values or hashes: the semantic digest of
plant runs and every pinned digest or fingerprint in tests; the plant trace fixtures under `tests/fixtures` and their
generators; the Studio map frame fixtures (`studio/fixtures/map/plant.json` and any other plant frame:
regenerate them with `tests/fixtures/traces/generate_map_frames.py`, which `tests/core/test_map_frame_fixtures.py`
checks); the Python reader's handling of a trace recorded before this change (a 0.19.0 development trace has no
yard or orders fields: say what the reader does with it, and keep it readable if that costs little); anything in
`docs/guides/events-and-traces.md` or the design spec that lists the coordinator's recorded state. Record W100 in
the design's decision table (`specs/2026-12-02-warehouse-design.md`) as the ruling file words it ("Decided by Davide
on 2026-12-10"), describing what the state holds as built.

Tests: `tests/intralogistics/plant/` (all of it), `tests/core/test_invariance.py`, `tests/core/test_map_frame_fixtures.py`,
the trace tests (`tests/core/` files on the trace, the digest and the manifest), and new tests for the recorded
state: the yard and the orders at chosen instants of a plant run with trucks waiting in the yard and a late order,
checked against `PlantCoordinator.yard()`, `orders()` and the orders' own fields; `Trace.state_at` at those
instants equal to the live state.

Gate after Task 1: the whole Python suite with coverage, `uv run --all-extras pytest -n 4`, under the floor
(the controller runs it).

## Task 2: W100 in the viewer: the Overview, the map's yard count, the click detail (TypeScript; Opus)

Studio reads the new state (the scene, `studio/packages/scene/src/map/`, and the viewer,
`studio/apps/viewer/src/overview-panel.ts`):

- A map frame fixture of a plant with trucks waiting in the yard and an open order past its deadline: add it to
  `tests/fixtures/traces/generate_map_frames.py` (a plant small enough to keep the fixture small, recorded at an
  instant chosen for it; name the scenario, seed and instant in the generator) and to the scene's fixture list.
- The Overview gains a yard section (the count, and each waiting truck with its order and how long it has waited,
  frame time minus arrival) and an orders section (a line per open order: its id, appointment, area and dock when
  assigned, staged and loaded counts against the order's quantity, and late or on time; with the completed and
  late counts). Built from the frame alone, in the scene's `overview()` as the other sections are, and drawn by the
  viewer's panel; capped as the other lists are.
- The map shows the yard's count by the docks: a label (and, at the detail level that has room for it, a mark)
  near the docks, placed by the existing label placer (`draw/labels.ts`, `draw/map-labels.ts`) and hidden rather
  than overlapping, as the other facility labels are. A yard with no truck shows nothing or a zero, consistently
  with how the other facility counts behave.
- The click detail (`describe`) of a dock names the order whose truck is at it and the orders assigned to its
  areas; that of a staging area names the order it holds (assigned and not freed).
- A trace without the new fields (any older trace) opens as before with no yard and no orders section.

Tests: the scene's tests (`studio/packages/scene/test/`) for the model, the overview and `describe` on the new
fixture and on an old one; the viewer's tests for the panel; `pnpm test`, `pnpm build`.

## Task 3: D5, a truck at a dock reads as a truck (TypeScript; Opus)

Today (`draw/holders.ts`, `drawTruck`; `docs/guides/studio-map.md`) a truck is a thin outlined bed inside the dock's
bracket with a load bar, and a truck that has just arrived differs from an empty dock only by that outline and a
count. Draw a truck at a dock as a truck at both levels of detail (symbol and true size): a body with a cab or
another shape that reads as a vehicle, in a colour of its own distinct from the dock, with its load shown; an empty
dock clearly different (only its bracket). Its label or click detail names the order it serves (from Task 2's state
when present, else the truck's id). Keep the drawing in the static layer's rules (`staticGeneration`), the palette in
`draw/palette.ts`, and the frame time of the plant at the fitted zoom no worse than today beyond noise.

Tests: the scene's drawing and pick tests; `pnpm test`, `pnpm build`.

## Task 4: D1 and C8, a legend and the rack's click detail (TypeScript; Opus)

- A legend the viewer can show and hide (a toggle in the map's toolbar or panel, remembered as other view options
  are), drawn from the palette so that it cannot drift from the map: pallets (with their SKU colours as the map
  shows them), reservations, held floor, fleet stripes, waits, the truck and the empty dock of Task 3, the yard
  count of Task 2, and the rack rule: a rack's rows are its levels, level 0 by the aisle; one rack is the two faces
  of an aisle. Replace the single-line `LEGEND` of `apps/viewer/src/controller.ts` if the new legend covers it.
- The click detail of a rack says the same rule (its levels, level 0 by the aisle, its two faces) next to what it
  says today.
- The better drawing of a rack's levels is issue #117: not part of this task.

Tests: the viewer's and the scene's tests for the legend and the rack's detail; `pnpm test`, `pnpm build`.

## Task 5: fixtures, stored images, bench, documents (Sonnet)

- The stored map images (`studio/browser/map.spec.ts-snapshots/`) by the recipe of `studio/browser/README-baselines.md`
  (arm64 container, as the existing ones), for every shot whose image moved, and a new shot of the plant with the
  yard and a late order if `map.spec.ts` gains one; update the README's list of shots. `pnpm test:browser` passes.
- The render harness (`node studio/harness/render.mjs <out-dir>`, out-dir outside `studio/`): render the plant
  frames, look at them, and copy them to `/Users/davide/.local/state/simulatte-warehouse/studio-renders/review/`,
  with one of the plant with trucks in the yard and a late order, at both levels of detail, with and without the
  legend.
- The frame-time bench (`studio/bench`, its README) at low load (`uptime` recorded before and after): the plant at
  the fitted zoom, compared with the figure the documents give today.
- Documents: `docs/guides/studio-map.md` (the yard, the orders, the truck, the legend, the rack rule, what the
  recorded coordinator state holds), `docs/development/studio.md` (its Overview description, line 51's "the open
  orders"), and the unreleased section of `CHANGELOG.md`. What the plant guide should say goes into the report.

## Gates on the final commit (the controller)

The whole Python suite under the coverage floor (`uv run --all-extras pytest -n 4`); ruff check, ruff format, ty;
Studio's `pnpm test`, `pnpm build`, `pnpm test:browser`; the wheel gate (`package_assets.py`, `uv build --wheel`,
install with `[studio]`, `installed-smoke.mjs`, `studio-smoke.mjs chromium required`); the invariance tests; the
overhead gate (CI `bench` job, "Mode none" step, run locally at low load, load recorded); the result note
`specs/research/2026-12-02-warehouse-review-round-b-result.md`.
