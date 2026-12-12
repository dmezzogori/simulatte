# Fix round after the scoped review of review rounds A and B (Simulatte 0.19.0)

**Assignment:** `/Users/davide/.local/state/simulatte-warehouse/review-rounds-fix.md` (coordinator, 2026-12-11).
**Review it carries out:** `specs/research/2026-12-02-warehouse-review-rounds-review.md` (committed unchanged from the
reviewer's report; its findings are cited as B1, B2, I1 to I8 and "Can wait").
**Rulings:** the coordinator's rulings of 2026-12-11 on Davide's delegation, recorded as W102 to W110 in the design's
amendment "after the scoped review of the two rounds" (`specs/2026-12-02-warehouse-design.md`).
**Earlier evidence:** `/Users/davide/.local/state/simulatte-warehouse/interactive-review/feedback.md` (Davide's
words), `specs/research/2026-12-02-warehouse-review-round-a-result.md`, `-round-b-result.md`.
**Specs:** `specs/2026-12-02-warehouse-design.md` (decisions `W1` onwards), `specs/2026-12-02-plant-warehouse-model.md`
(the companion: rules D-xx, A-xx, S-xx, M-xx, T-xx; §15 policies, §16 reference scenarios). **Binding execution
rules:** `plans/2026-12-02-warehouse-0-execution.md`.

Branch `feature/warehouse` from `47b397a2`, worktree `/Users/davide/Developer/simulatte/.worktrees/warehouse`, host
bigboss. Draft pull request #110.

## Global constraints

- Work only in the worktree above. The untracked `tests/execution/test_tmp_race_before.py` is not yours: leave it and
  pass `--ignore tests/execution/test_tmp_race_before.py` to every pytest run that collects `tests/`.
- Commits: conventional, signed by the host key (the default configuration does it; never pass `--no-gpg-sign`), made
  with `SKIP=pytest` in the environment, no attribution or session trailer, linear history. Before every commit run by
  hand `uv run --all-extras ruff check src tests benchmarks examples docs`,
  `uv run --all-extras ruff format --check src tests benchmarks examples docs` and `uv run --all-extras ty check src`
  (the pre-commit hooks are not installed; do not install them). No merge, tag, push, version, date, `CITATION.cff` or
  lock change; the controller pushes.
- Tests: before a commit, the test files the task names and the test files of every module it touched pass. Python:
  `uv run --all-extras pytest <files> -n 4 --no-cov`. Studio: from `studio/`, `pnpm test` and, when a canvas or the
  viewer changed, `pnpm typecheck` and `pnpm build`.
- Processes and memory: at most 4 worker processes in total (`-n 4`, `--jobs 4`), never two batches at once; a bound
  (an event or step cap, or `timeout`) on every probe, stress or plant run; nothing started detached (`nohup`, `&`,
  `disown`, `setsid`); check for and stop your own leftover processes before and after each batch. Other sessions'
  processes are not yours: leave them, report them. Record `uptime`'s load next to every timing you report.
- Pinned expectations: hand-derived chronologies and the pinned runs name `AssignAtRelease` and are not touched. Every
  pin, digest, fixture or stored image a task moves is listed in its report with before and after and the cause.
- Rules of the event layer (`CLAUDE.md`, "Events and entities"): typed events behind `env.wants`, deltas declared in
  `touches`, event construction calls no user code, observers never change results (`tests/core/test_invariance.py`).
  No realisation before its event (W76, W80).
- Documents: plain prose, British spelling as the surrounding text has it; every number in a page is one that was
  measured or derived, with its command; a claim is never stronger than its table. Nothing about papers, venues,
  deadlines or people other than Davide as maintainer, anywhere in the repository. Nowhere a reason for the Windows
  requirement. No private review id (such as "(G8)") in a public page.
- `CLAUDE.md`, `CHANGELOG.md` (the 0.19.0 section, no date change), `docs/api/`, the skill under
  `skills/simulatte-intralogistics/` and the design row of the task's W id follow every change a task makes.

## Task 1: Studio's fit is independent of fonts; the yard's text is never cut (B1, I1; W102; Opus, Fable review)

Files: `studio/packages/scene/src/index.ts` (`fit()`, around line 374, passes the font-measured `#measure` to
`fitCamera`), `studio/packages/scene/src/draw/fit.ts` (`yardReach`, `YARD_MARGIN_SHARE`, lines 62-66),
`studio/packages/scene/src/draw/map-labels.ts` (155-163: the margin from the frame shown at the fit), the viewer's
legend toggle (`studio/apps/viewer/src/map-legend.ts` and the dock panel code) and the offline player's,
`studio/browser/map.spec.ts-snapshots/plant-fit-chromium-linux.png`, `.github/workflows/ci.yml` (job `trace-ts`).

Required:

1. The fitted scale no longer depends on the host's fonts: the fit reserves the yard's room from a font-independent
   width (the fixed widest yard text, or the default `estimateWidth`), never from `measureText`.
2. The yard's text is never cut: not after a seek to a frame whose text is longer than the frame of the fit (the
   automatic fit happens at t = 0 with `yard · 0 trucks`), and not in the narrow canvases of the existing
   `shipping.test.ts` checks. The reserved width covers the longest text the map can draw for the yard (state it).
3. A fitted view is refitted when the legend is shown or hidden (viewer and offline player), so that opening the legend
   hides none of the cabs, dock counts or the yard's text. A view the user has panned or zoomed is not refitted.
4. `docs/guides/studio-map.md` (lines about fitting keeping the text whole, around :90, and the legend covering nothing
   of the map, around :64) is true afterwards.
5. `plant-fit-chromium-linux.png` regenerated by `studio/browser/README-baselines.md`'s recipe in the arm64 container
   (`--platform linux/arm64`, as the committed images were made); every other stored image that moves is listed and
   regenerated the same way; the check step passes with the thirteen shots compared.
6. `ci.yml`'s `trace-ts` job uploads Playwright's `studio/test-results` (and the report, if produced) as an artifact
   when the browser step fails (`if: failure()`), so a diff image can be read.
7. Tests: unit tests in `studio/packages/scene/test/` for (1) the scale equal under two different measure functions,
   (2) a long yard text after a seek fits whole, (3) the refit on legend toggle for a fitted view and none for a moved
   view (viewer test where the toggle lives).

After this task the controller pushes and waits for `trace-ts` and `bench` green on #110 before Task 9.

## Task 2: KPI names (W108, amends W101; Sonnet, Sonnet review)

`orders_completed` becomes the plain count of the orders completed in the window (what W101 added as
`orders_completed_in_window`), and the count of the orders due in the window (`O_W`) that were completed is renamed
`orders_due_completed`. `orders_completed_in_window` disappears. No alias: nothing was released.

Everything that names them follows: `src/simulatte/intralogistics/plant/kpis.py` and `coordinator.py` docstrings, the
companion's M-rules (M-02, M-15 and every rule or table that names the two), the design's W101 row (amended by
W108's row), `docs/guides/plant.md` (the first KPI example beside `plant.orders()`, the KPI table), the tutorial,
`docs/guides/events-and-traces.md`, `docs/guides/experiments.md`, `docs/examples/intralogistics.md`, the examples
(`examples/plant_*.py`), the benchmarks (`benchmarks/plant_*.py`) and their printed tables, the tests, the trace
fixtures (`tests/fixtures/traces/generated/example_plant.simtrace` and its expected JSON, regenerated by
`tests/fixtures/traces/generate.py`, restoring by hand the four unrelated fixtures that `generate.py` also rewrites, as
round B's note says), Studio's fixtures and panels if any names them (`grep -r orders_completed studio/ --include=*.ts
--include=*.json` outside `node_modules`), the skill, `CLAUDE.md` and `CHANGELOG.md`. Research notes and old plans
under `specs/research/` and `plans/` are historical and are not edited. The report lists every moved pin and fixture
(before and after). A grep for `orders_completed_in_window` outside `specs/research/` and `plans/` is empty at the end.

## Task 3: Python follow-ups of the event layer, W97 and W98 (W105, W109; Opus, Fable review)

1. A `Coordinator` subclass with its own entity kind works in debug mode: the request events
   (`src/simulatte/intralogistics/events.py` around 546 and 556) name the plant's kind `plant_coordinator` in their
   touches; a subclass with another kind fails. Make the touches follow the coordinator's actual kind (or an
   inheritance of kinds), with a test of a subclass of `Coordinator` with a kind of its own in debug mode. Report every
   digest, catalog byte or fixture that moves; none of the plant digests should move if the plant's kind is unchanged.
2. W97's refusal in `src/simulatte/intralogistics/plant/builder.py` (around 415-420) gives `E_max`, the metres of the
   bound (`4 x (D + 2W) + bed`, and D, W, the bed) and the smallest `E_max` that passes, and does not blame the battery
   when `until` is the small term (say which of the two the user can change). Test its text.
3. I4: `build_plant` warns (a `UserWarning` of its own category or the sizer's warning mechanism; choose and justify)
   when the derived reserve of the named `EnergyAware` exceeds about half of `until` (the review measured 5 of 5
   deadlocks under `StandardTrafficPolicy` with `E_max` 0.04 to 0.05 kWh in the realistic plant, reserve 0.79 to 0.99
   of `until`, and none from 0.06). The warning says the battery is too small to run at. Test it; the guide's sentence
   near `docs/guides/plant.md:360` and `:1014` says the same (the threshold of refusal is not a size to run at).
4. W98's typo: `Profiles.automatic`'s text names `Profiles.__init__` where it means itself (find and fix).

## Task 4: The reference table and the realistic-seeds benchmark run on Windows (I6; W106; Sonnet, Sonnet review)

`benchmarks/plant_reference_table.py` (SIGALRM, around 255) and `benchmarks/plant_realistic_seeds.py` (SIGALRM, around
104) bound each run from the parent process instead (each run is already a fresh process: the parent waits with a
timeout and terminates the child), with the same outcomes and printed bytes on POSIX. The tests in
`tests/intralogistics/plant/test_plant_benchmarks.py` that skip on `win32` (lines 40, 87, 253, 326) no longer skip
there; a test that exercises `ITIMER_REAL` itself is rewritten to test the parent's bound. `docs/guides/plant.md`
(around 1099-1106) and the examples page no longer say POSIX only. Verify locally that both benchmarks print the same
bytes as before on one short configuration (state the command).

## Task 5: The staging utilisation's warning (I8; W107, amends W99; Opus, Fable review)

S-42 (`src/simulatte/intralogistics/plant/sizing.py`) warns on staging for every sized plant of the documentation
(SR-01 and SR-02 1.246, SR-03A 2.476, SR-04 sized 1.2255, the realistic plant 2.2255), on-time plants among them, and is
silent for the plant that collapses (the realistic plant with `k` left to the sizer: 3 lines and 120 slots, no warning,
59 of 138 due orders completed, 56 late). Its text does not say that staging is counted as held from the release.

Required: read the review's analysis (finding I8 and B2/I5) and the companion's staging rules (S-xx for the staging
utilisation and §15's area assignment), decide the measure or threshold for staging so that the warning says what it
assumes (areas held from the release, `AssignAtRelease`) and does not fire on every sized plant of the documentation
while it does fire on the collapsing variant. Word the rule in the companion first, then build it. Check it against
SR-01 to SR-04, the realistic plant (`examples/plant_realistic.py` as it stands at the task's start) and the collapsing
variant (the realistic plant with `k` left to the sizer); give the table of each value and whether it warns in the
report and in W107's row. The other utilisations keep W99's 0.85. Test the new behaviour in `tests/intralogistics/
plant/test_sizing.py`; update every test that pins S-42 warnings with the cause.

## Task 6: The realistic plant's configuration by a stated method (W104, part 1; Opus, Fable review with Task 8)

`examples/plant_realistic.py` today gives hand counts (fleets 6/8/8, 4 lines, 6 docks, 1,050 slots, `k` 4 h,
`AssignAtRetrievalStart(margin=900)`); the review found these are exactly what the sizer gives for target utilisations
0.7, 0.6, 0.45 (fleets) and 0.5 (docks), and that with 10 % more demand the plant collapses. Required: the example states
its method as the sizer's targets with headroom, one step below the targets that reproduce the present counts (or what
the measurement asks), `k` given and stated (so that the rack keeps about 1,000 slots; with `k` left to the sizer the
plant collapses), about 20 vehicles. The counts come from `size(...)` in the example (or are printed by it), not typed
by hand, so a reader can redo it. Measure the new configuration under `AssignAtRelease` on tuning seeds (state them;
they are not used again in Task 8) for a day each: late share, yard wait, rack stock, line idle, charges. Fix the
comment that calls `staging_areas_by_dock=2` tuned (it is the default). The area assignment and margin are left as they
are until Task 7 chooses the margin; the page is Task 8's.

## Task 7: W96's margin, a rule that scales with the plant (W103; Opus, Fable review)

Davide's intent is stock held in the rack until closer to the appointment; it is not lateness. The reference set's
margin is no longer 0: it becomes a multiple of the order's own nominal retrieval time `T_B(q)` (the companion's
quantity of §15; `start(o) = max(release, appointment - (T_B(q) + margin))`, with `margin = f x T_B(q)`), not a number
of seconds tuned on one scenario.

1. Word the rule in the companion's §15 first, then build it in `AssignAtRetrievalStart` (`src/simulatte/
   intralogistics/plant/reference.py`): a dimensionless factor (name it; finite, at least 0, the same type checks as
   `margin`); the absolute `margin` in seconds may stay as an additional term (default 0). The registry name builds the
   reference set's factor.
2. Choose the factor by measurement: over SR-01, SR-03A (AC-53's set-up), SR-04 (to `warm_up` + 7 days, as the
   reference table) and the realistic plant (Task 6's configuration, a day), on at least five seeds each, compare each
   factor of the list 0, 0.25, 0.5, 1 with `AssignAtRelease` on the same seeds. Within noise means: the paired
   difference by seed (factor minus `AssignAtRelease`) of the late share and of the mean yard wait has a 95 % t
   interval (`simulatte.statistics`) that contains 0 or lies below it. Take the smallest factor of the list within noise
   in every scenario. Then confirm it on at least five seeds per scenario not used for the choice. If no factor of the
   list does it, stop and report the table: the controller takes it to the coordinator.
3. Record rack stock (mean and max occupancy), late share, yard wait and line wait (`pickup_wait_share`) for both
   policies: the reference table (`benchmarks/plant_reference_table.py`, regenerated, and the guide's table it prints)
   and the companion (§16 or where W96's figures are).
4. W85's gate under the chosen factor: SR-03A's survey (`benchmarks/plant_deadlock_survey.py`, 201 runs at constant
   demand and 200 under random demand) with no failure of a shape other than W71's first residual and a rate of at most
   5 %; SR-04 to `t_1` on three seeds (20261129 to 20261131) with no failure. If it does not hold, stop with the
   evidence.
5. Everything measured under the old reference set (margin 0) and printed in the guide, tutorial, examples page or the
   companion is measured again or labelled with the policy it was measured under. Hand-derived chronologies still name
   `AssignAtRelease` and are not touched; list every pin that moves.

## Task 8: The realistic example, measured (W104, part 2, I5, I8's print; Opus, Fable review)

`examples/plant_realistic.py` with Task 6's configuration and the reference set's area assignment (Task 7's factor):

- Measured on at least ten seeds never used to tune it (not Task 6's, not the old page's 1 to 10, not the review's
  101 to 505, 777, 888), a full day each, by `benchmarks/plant_realistic_seeds.py`. The page
  (`docs/examples/intralogistics.md`, the realistic section and its table) says exactly what was measured: late share,
  yard wait, rack stock, battery charges, line idle (measured, per line), that `arrival_deviation` is 0 (every truck on
  its appointment), and what happens with 10 % more demand (measured, on at least three of the seeds). Its claim is
  never stronger than its table: if a seed is late, the page says so.
- The page shows the three lines that record the run for Studio (`TraceRecorder` before `build_plant`, `env.close()`
  after the run, `simulatte view`), as the mini example does.
- The example prints the sizer's warnings in full (their text), not only rule, path and value.
- It keeps about 1,000 rack slots and about 20 vehicles. Its block stays a plain `python` block executed by
  `tests/test_docs_run_blocks.py`.
- The design's W94 row and the page's sentence "trucks left on time ..." are corrected to what was measured.

## Task 9: Studio's remaining items (W109; Sonnet, Sonnet review). After Task 1 is green on CI.

1. One truck shows `order-1 · 3 / 6` on the map and `3 / 33 loaded` in the Overview's Facilities line: the Facilities
   line of a dock whose truck serves an order says the order's progress, as the map and the dock's detail do, with the
   bed's capacity only where it adds something (state the wording).
2. "past appointment" is shown only when it means late: with `arrival_deviation` 0 every waiting truck is past its
   appointment. The yard's amber count and its words name the trucks whose order is past its deadline (late), with the
   Overview's wording; the legend, `docs/guides/studio-map.md`, `CLAUDE.md` and the changelog follow.
3. Stored images and renders that move are regenerated by the recipe and listed. Tests updated with the cause.

## Task 10: Documents and CI (W105, W109; Sonnet, Sonnet review)

1. I2: the "new deadlock shape" is the known `aisle_crossing` mechanism at a two-place node, under both area
   assignments, resolved by `StandardTrafficPolicy` (world 7340110 deadlocks under `AssignAtRelease`, world 9961320
   completes under the standard policy; over 300 fresh worlds forced to each policy, 2 of 66 `WaitOnly` deadlocks under
   `AssignAtRelease`, 3 of 66 under `AssignAtRetrievalStart`, 0 of 82 under the standard policy either way). Reword
   `docs/guides/plant.md` (around :1020 and :1045), `CLAUDE.md`'s plant paragraph, the design's W96 row and the
   companion where they say "seen under `AssignAtRetrievalStart` only" or that it cannot be told apart.
   Round A's result note is historical and is not edited.
2. I3: `docs/guides/plant.md` around :988 ("decides as `AssignAtRelease` ... as in a plant whose `k` the sizer
   computed with the default `safety_factor_k` of 1") is false; true only when `T_B(q) + margin >= k`. Reword with the
   margin rule of Task 7; the SR-03A lateness figure on that line is replaced by Task 7's measurement or removed.
3. I7: `plant.md:358` one vehicle left on a station (at 0.05 kWh), `plant.md:303` 12 segments, `plant.md:557` the field
   `weights`, `plant.md:27` and `examples/plant_mini.py:15` "saturates the staging areas" (it is the nominal
   utilisation 1.246; at 600 s SR-01 completes 14 of 14 on time), `docs/api/intralogistics.md:688`
   (`UTILIZATION_WARNING_THRESHOLD` is not exported from the namespace), `docs/guides/intralogistics.md:112` (the id is
   `C1~J`), `docs/introduction/installation.md:13` (`uv add simulatte` needs a project: `uv init --bare` first, on
   every platform). Line numbers are the review's at `47b397a2`; find the text.
4. The mini example's paragraph after its output in the guide is shortened as the review suggests (freed of `O_W`,
   M-02 and M-15 detail; one sentence on the two counts with the new names of Task 2).
5. `docs/examples/intralogistics.md` (around :2864) no longer cites "(G8)".
6. CI: `ci.yml`'s comments (around 172-173 and 183-184) and `CLAUDE.md`'s CI paragraph say 3.12, 3.14 and 3.15 and
   give the measured times; the Windows lanes' `timeout-minutes` set again by the workflow's own rule (the longest
   measured time times 1.45, rounded up to 5 minutes; the longest is 3.12 `plant-layout-docs`, 57 minutes at
   `66a205f7`, or a longer one on #110's last run).
7. The changelog's known limits list the review's "Can wait" items that a user meets (not those fixed in this round).
8. Design rows W102 to W110 carry their "Built:" parts for what this task did.

## Gates

- After Task 3: the whole suite with coverage (`uv run --all-extras pytest -n 4 --ignore
  tests/execution/test_tmp_race_before.py`), run by the controller.
- After Task 8: the whole suite with coverage.
- Final, on the last code commit: the whole suite with coverage, lint, format, types, `uv lock --check`,
  `zensical build`, Studio `pnpm test`, `pnpm typecheck`, `pnpm build`, `pnpm test:browser`, the map shots in the arm64
  container by the recipe, the wheel gate (as round B's note), the PyPy lane (`uv run --python pypy-3.12 pytest
  tests/core tests/execution tests/intralogistics tests/layout -n 4`, in a separate environment), the overhead gate at
  low load (`benchmarks` `run.py --mode none` as CI's `bench`), then the result note
  `specs/research/2026-12-02-warehouse-review-rounds-fixes-result.md`, pushed, and #110 green on every lane.
