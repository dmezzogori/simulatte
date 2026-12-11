Its evidence was under `/tmp/sim-rr/` on bigboss and was not kept.

# Review of the two rounds after the interactive review (Simulatte 0.19.0)

Commits `16f7bc1f..47b397a2` of `feature/warehouse` (draft pull request #110), reviewed on bigboss on 2026-12-11 in a
detached copy at `47b397a2`. Evidence is under `/tmp/sim-rr/` (one directory per task, each with its `REPORT.md` or
logs); every finding below was checked by me against the code, a log or a rerun, unless marked "reported".

## Verdict

- **W94: met in form, not in substance.** Both examples paste from the rendered pages, run, record and open in
  Studio, and the pages are largely correct (about 460 statements sampled, 12 wrong, every block runs). But the
  realistic plant is not reliably on time: 21 of 972 due orders late on seven seeds of my own, on two of them.
- **W95: met.** Six Windows lanes (CPython 3.12, 3.14, 3.15) pass on `47b397a2` with the plant tests, the docs
  blocks, the five examples and the tutorial's PowerShell commands; the documented path is complete and no file
  gives a reason. One gap: the reference-table benchmark is POSIX only.
- **Not ready to release.** First: CI is red on the head (`trace-ts`, one screenshot, caused by round B), and the
  realistic example's "trucks on time" must be made true or restated.
- Nothing the earlier reviews established was broken. W96, W97, W98, W100 and W101 are built as ruled; I would
  change W99 for staging, the realistic example's tuning, and how the "new" deadlock shape is documented.

## Blocking

### B1. CI is red on `47b397a2`: the `plant-fit` screenshot differs on CI's x86_64 host

- Where: `studio/packages/scene/src/index.ts:374` (`fit()` passes the font-measured `#measure` to `fitCamera`),
  `studio/packages/scene/src/draw/fit.ts:62-66` (the margin is widened by `yardReach(..., measure)`), baseline
  `studio/browser/map.spec.ts-snapshots/plant-fit-chromium-linux.png` (regenerated in `668968e8` in the arm64
  container).
- Evidence: CI run 48674752089, job `trace-ts`, step "Browser acceptance": `map shot plant-fit`, "6035 pixels (ratio
  0.02 of all image pixels) are different", limit 300; 128 passed, 1 failed. The `bench` job was skipped because of it,
  so the overhead gate has not run in CI on the joined head. The other twelve shots pass there, `plant-yard-true`
  included (fixed zoom). In the arm64 Playwright container all thirteen pass (`/tmp/sim-rr/gates/shots.log`). The same
  shot passed in CI at `16f7bc1f` and at round A's commits; round B's branch never had a CI run before the join.
- Cause: round B made the fitted scale depend on the width of the yard's text, measured with `system-ui` on the host.
  The shots hide labels to keep fonts out of the comparison, but the fit still measures the text, so the whole fitted
  picture is scaled differently where the font differs.
- Fix: the fit takes a font-independent width (the default `estimateWidth`, or the fixed widest yard text that round
  B's note already lists as the better cure), `plant-fit` is regenerated, and `trace-ts` and `bench` are seen green
  on the pull request. Also upload Playwright's `test-results` on failure in `ci.yml`: the diff image could not be read.

### B2. The realistic example's trucks are not on time on fresh seeds

- Where: `examples/plant_realistic.py`; `docs/examples/intralogistics.md:2838` ("whose trucks left on time in every
  measured run: none of the 1,407 orders due over ten seeds of a day was late"), the table at `:2874-2882`, `:2883`;
  the design's W94 row (`specs/2026-12-02-warehouse-design.md:1111`).
- Evidence, a full day per seed, the example's text with only `SEED` and `HOURS` changed:

  | Seed | Due | Late | Lateness max s | Yard wait mean (max) s | Rack mean (max) | Charges A, B, C |
  |---|---|---|---|---|---|---|
  | 101 | 138 | 13 | 3,151 | 305 (3,139) | 262 (725) | 22, 38, 19 |
  | 202 | 137 | 0 | 0 | 148 (1,322) | 499 (754) | 23, 33, 17 |
  | 303 | 146 | 0 | 0 | 271 (1,872) | 402 (758) | 25, 35, 18 |
  | 404 | 156 | 8 | 1,398 | 257 (3,652) | 321 (729) | 26, 41, 19 |
  | 505 | 130 | 0 | 0 | 96 (1,270) | 391 (639) | 23, 32, 17 |
  | 777 | 145 | 0 | 0 | 145 (1,713) | 441 (655) | 24, 36, 17 |
  | 888 | 120 | 0 | 0 | 142 (1,092) | 477 (602) | 21, 31, 15 |

  Seeds 101 to 505 are the subagent's own driver (`/tmp/sim-rr/realistic/`); I reran 101, 777 and 888 with the round's
  own `benchmarks/plant_realistic_seeds.py` (`/tmp/sim-rr/gates/realistic_mine.md`, 311 s at load 1.5 to 3.5) and seed
  101 is equal to the digit. 20.8 % of trucks left later than appointment plus nominal loading; the closest on-time
  order on the clean seeds had 808 s of slack, so punctuality rests on the one-hour allowance. With 10 % more demand
  (interarrival 540 s, seed 101) the plant collapses: 109 of 158 due completed, 60 late, yard wait 9,109 s on average
  (reported).
- The same plant and seeds 101 to 505 under `AssignAtRelease`: 1 late of 707 (against 21), yard wait 94 s (against
  219 s), rack mean 266 (against 375). The example's rack stock comes mostly from `k` = 4 h and full staging areas;
  the policy adds about 110 pallets and costs the punctuality (reported, `/tmp/sim-rr/realistic/tables.txt`).
- Fix, Davide's choice of one: (a) give the plant headroom and measure it again on seeds never used to tune it. The
  hand counts are exactly what the sizer gives for target utilisations 0.7, 0.6, 0.45 (fleets) and 0.5 (docks), so
  the example can state its method as targets and lower them one step; or (b) keep the plant and write what was
  measured (about 2 % of orders late on fresh seeds, on two seeds in seven; no room above its demand).

## Important before the release

- **I1. Studio cuts the yard's text after a seek and when the legend is opened.** `studio/packages/scene/src/draw/
  map-labels.ts:155-163` sizes the margin from the frame shown at the fit; the automatic fit is at t = 0 with `yard · 0
  trucks`, so the later, longer text runs off the edge (`/tmp/sim-rr/viewer/shots/realistic-tall-a-overview-tall-
  t26280.png`, `truckload-offline-player.png`). Opening the legend narrows the Scene without refitting and hides the
  cabs, the dock counts and the yard's text (`truckload-e-legend-open-before-fit-t7200.png`). `docs/guides/
  studio-map.md:90` says fitting keeps the text whole and `:64` that the legend covers nothing of the map. Fix with
  B1: a fixed widest text for the margin, and a refit when the legend is toggled on a fitted view.
- **I2. The "new deadlock shape" is described wrongly in four places.** `docs/guides/plant.md:1020` and `:1045`,
  `CLAUDE.md` (plant paragraph), the design's W96 row (`:1113`), round A's note (`:53`) say it was seen under
  `AssignAtRetrievalStart` only, that the world was not run under the standard policy, and that the diagnosis cannot
  tell missions from moves. I reran it: world 7340110 deadlocks in the same shape under `AssignAtRelease` (`AB-1` and
  `AB-4` on the two-place node `B:12`, `AB-5` holding `aisle:W2`, at 1,422.65 s) and completes under
  `AssignAtRetrievalStart`; world 9961320 completes under `StandardTrafficPolicy`. It is the known `aisle_crossing`
  mechanism at a two-place node. Over 300 fresh worlds forced to each policy: 2 of 66 `WaitOnly` deadlocks under
  `AssignAtRelease`, 3 of 66 under `AssignAtRetrievalStart`, 0 of 82 under the standard policy either way (reported).
  Fix: reword; the ruling stands.
- **I3. `docs/guides/plant.md:988` is false.** "decides as `AssignAtRelease` ... as in a plant whose `k` the sizer
  computed with the default `safety_factor_k` of 1": in the truckload plant sized that way (`k` 1,660 s, `T_B(33)`
  1,005.4 s) each start is 654.6 s after the release (`/tmp/sim-rr/w96-code/p3_g7.out`). True only when `T_B(q) +
  margin >= k`, as the companion and the examples page say. The same line's SR-03A lateness figure (1.8 to 2.5 s) did
  not reproduce on 200 paired seeds of ours (+0.13 ± 0.61 s).
- **I4. A battery just above the refusal threshold deadlocks under `StandardTrafficPolicy`.** The realistic plant with
  `E_max` 0.04 to 0.05 kWh (derived reserve 0.79 to 0.99, accepted by `build_plant`): 5 of 5 runs of 8 h end in
  `deadlock`; 0.06 kWh and above complete (`/tmp/sim-rr/w97/out_batch1.jsonl`, `out_p10_real.jsonl`). `plant.md:1014`
  advises `StandardTrafficPolicy` there and `:360` says "so that it does not empty a battery" without the exclusions.
  Fix: one sentence (the threshold is not a size to run at), or a build warning when the reserve exceeds about half of
  `until`.
- **I5. The realistic example's page.** It credits the policy with the rack's stock (see B2); "stand idle 0 to 5 %" is
  derived, measured 0 to 13 % per line; it does not say that `arrival_deviation` is 0 (every truck exactly on its
  appointment) nor how to record the run for Studio (the only hint is one sentence in the guide's "Running a plant");
  the comment at `examples/plant_realistic.py:49` calls `staging_areas_by_dock=2` tuned, which is the default; with
  `k` left to the sizer the same plant gets 3 lines and 120 slots, no warning, and completes 59 of 138 due orders, 56
  late (reported).
- **I6. Windows: the reference table cannot be regenerated.** `docs/guides/plant.md:1099-1106` calls it "what to check
  an installation against" and says it runs on POSIX only (`benchmarks/plant_reference_table.py:255`, `SIGALRM`); the
  same for `plant_realistic_seeds.py` behind the examples page's table. Each run is already a fresh process, so the
  parent can bound it. The eight tests skipped on Windows in the plant part are exactly these benchmark runners
  (`tests/intralogistics/plant/test_plant_benchmarks.py`), plus one layout test pinned on macOS.
- **I7. Wrong numbers and names in the pages.** `plant.md:358` "two vehicles left on stations" (one, at 0.05 kWh);
  `plant.md:303` "15 legs of 1 m" (12 segments); `plant.md:557` "a weight `p`" (the field is `weights`); `plant.md:27`
  and `examples/plant_mini.py:15` "saturates the staging areas" (at 600 s SR-01 completes 14 of 14 on time; it is the
  nominal utilisation 1.246); `docs/api/intralogistics.md:688` names `UTILIZATION_WARNING_THRESHOLD`, not exported
  from the namespace; `docs/guides/intralogistics.md:112` `J~C1` (the id is `C1~J`); `docs/introduction/
  installation.md:13` `uv add simulatte` with no project fails ("No pyproject.toml found"), the `uv init --bare` line
  being in the Windows section only.
- **I8. S-42 on staging warns on every sized plant of the documentation.** SR-01 and SR-02 1.246, SR-03A 2.476, SR-04
  sized 1.2255, the realistic plant 2.2255, on-time plants among them, while it is silent for the plant of I5 that
  collapses. Its text does not say that staging is counted as held from the release (the `AssignAtRelease`
  assumption). Nothing prints the warning by default; `plant_realistic.py:74-75` prints rule, path and value only.

## Can wait

- W96: `view.py:186-197` counts a vehicle on a cross-aisle node as out of its aisle, so a second mission can be given
  into an occupied aisle (the cause in world 9961320; predates the rounds); no digest pins a run under the reference
  set; `reference.py:261-263` (the `N_B` refusal) is unreachable in a plant, and the test's docstring says otherwise;
  the first question costs 2.5 s in the realistic plant; a used instance cannot be pickled.
- W97: the refusal message (`builder.py:415-420`) gives the reserve and `until` only, not `E_max`, the metres or the
  smallest `E_max` that passes, and blames the battery when `until` is low; the tests do not guard the factor 4 (only
  the pinned 0.0258 does); `initial_charge=0.01` empties at 13 s and is neither refused nor listed; no `WaitOnly` run
  asserts the name.
- W98: a typo in `Profiles.automatic` names `Profiles.__init__`; two X-04 messages (a filled file with origin
  `default` plus a hand-added `alpha`; an edited computed alpha); "SR-03A-D" reads as a range; the scenario guard is
  bypassable and the design row overstates it.
- W100: a `Coordinator` subclass with its own kind fails in debug mode (`intralogistics/events.py:546,556` name the
  plant's kind; cheaper to fix before the request events first ship); the committed TypeScript fixture never has a
  non-empty yard at a check cursor; `test_determinism.py:168` asserts four event types; four stale fixture headers.
- Studio: one truck shows `order-1 · 3 / 6` on the map and `3 / 33 loaded` in Facilities; vehicle labels over the
  trailer's fill; "past appointment" is true of every waiting truck when the deviation is 0; late staging areas are
  not marked at the fitted zoom; the yard is text only and not clickable; the Orders list is sorted by id; the legend
  omits staging areas, parking, stations, stands and lines; the offline player draws a raw `{"kpis": {}}` box.
- CI and documents: `ci.yml:172-173` and `:183-184` and `CLAUDE.md:167` still say 3.14 and 3.15 and "no measurement
  yet"; the 90-minute limit was not set again by its own rule (3.12 `plant-layout-docs` took 57 minutes at
  `66a205f7`); `execution-native` has no Windows 3.12 lane; `intralogistics.md:2864` cites "(G8)", an id of the private
  review; the sentences on a checkout reporting 0.18.0 go at the bump; 10 and 22 exports have no API directive.
- Not the rounds': Ctrl-C on `simulatte view` prints a traceback (`cli.py:82`); "untested in 0.17" strings.

## Decisions of the two rounds, and my judgment

| Decision | Judgment |
|---|---|
| A1, A2: W97 by a derived reserve, the rule unchanged | Keep. My subagent's prototype of the rule fix still emptied the truckload plant's batteries with reserve 0, and moved SR-01's and SR-02's digests. 0 depletions in 141 runs and 278 worlds; the bound by hand (SR-02: 4 × (30.5 + 2 × 15.3) + 13.6 = 258.0 m, 0.0258) equals the build's. About half of the reserve is never used. |
| A3: X-04 amended (given alphas need the mode named) | Keep. 19 configurations through both commits: none valid before changed meaning. |
| A5: W96's anchor is the appointment | Keep. |
| A6: the reference set keeps `margin` 0 | For Davide. SR-04 on two seeds of ours: 30 % of orders staged after their appointment (1.5 % under `AssignAtRelease`), yard wait +33 %, none late only because the allowance is 7,200 s; `margin` 1,800 matches `AssignAtRelease`'s yard wait and keeps twice its rack stock. |
| A8: the realistic example's `k`, `margin` 900 and sixth A vehicle | Change (B2). |
| A9: the mini example at 46 lines | Keep; it is seven imported names on a preset. A 25-line variant exists only with `# fmt: skip`. Davide may want the guide's paragraph after its output freed of `O_W`, M-02 and M-15. |
| A10: no Run button on the two examples | Keep. |
| A11, A15: Windows on 3.12 too; limits by the workflow's rule | Keep; apply the rule to the Windows limit. |
| A13: the new shape as a known limit, not a stop | Keep, reworded (I2). W85's gate holds on our seeds: 0 of 400 SR-03A runs, SR-04 to `t_1` on two seeds. |
| A14: `orders_completed_in_window` | Keep; correct at the boundaries. The unqualified `orders_completed` is the narrower count: a rename costs no user before the release (Davide). |
| W99: threshold 0.85 for every utilisation | Change for staging (I8). |
| B: `plant_coordinator` as its own kind | Keep; only plant digests moved, no realisation is recorded before its event (0 hits with random deviations), observers change nothing. |
| B: open orders only, with `completed` and `completed_late` | Keep; the ruling's "lateness when known" is the reader's `time > deadline`, which Davide should confirm. |
| B: the trailer fills by the order's progress; the legend beside the map | Keep; refit with the legend (I1). |
| B: the fit widened by the measured yard text | Change (B1, I1). |

W96's code matches the companion term by term (SR-01 1,405.2 s and SR-04 3,278 s by hand), reads only what a policy
may read, and all 36 mutants were killed. No hand-derived chronology or pin was edited; every pinned run names
`AssignAtRelease`.

## Gates on `47b397a2`

| Gate | Result |
|---|---|
| Suite, coverage, CPython 3.14.3, `-n 3` | 9161 passed, 1 skipped, 99.41 %, 820 s, load 2.9 to 3.8 |
| Suite, CPython 3.12.8, `--no-cov -n 3` | 9161 passed, 1 skipped, 869 s, load 4.0 to 4.2 |
| PyPy 3.12 lane, `-n 3` | 9020 passed, 24 skipped, 720 s, load 4.2 to 4.3 |
| `uv lock --check`, ruff check, ruff format, ty | all pass (597 files formatted) |
| `zensical build` | "No issues found" |
| `pnpm typecheck`, `pnpm build`, `pnpm test` | pass; trace 405, playback 24, scene 491, export 15, viewer 98 |
| `pnpm test:browser` (macOS) | 129 passed |
| Map shots, arm64 Playwright container | 24 passed, the thirteen shots compared |
| Wheel | 212 files, 15 Studio assets, `plant/scenarios.py` present, no test or benchmark file |
| Overhead, `--mode none`, load 2.4 to 2.8 | −25.8 % and −23.8 % against 0.12.0 (limit +5 %); +8.1 % and +8.2 % against the stripped copy (limit +12.5 %) |
| CI, run 48674752089 | **failure**: `trace-ts` (B1), `bench` skipped; the four test lanes, PyPy, the six Windows lanes and the four `execution-native` lanes pass |

The join: the rebased series equals a fresh three-way merge of `66a205f7` and round B's old tip except the two
conflicted files, both resolved rightly; W94 to W101 appear once each in the design's table. Hygiene: 97 commits, all
signed, no trailer, no merge; nothing about papers, venues, deadlines or other people; no reason for Windows; the
scratch file is not in the tree; no version, date, `CITATION.cff` or lock change.

## What I did not check

- Any command on a real Windows machine; Studio in a browser on Windows; Firefox and Safari for the legend.
- The screenshot fix itself (B1's cause is read from the code and the CI log; the diff image was not available).
- The page's ten seeds 1 to 10 beyond seed 1; the +10 % demand collapse on more than one seed and its cause in code.
- SR-04's 30-day window; SR-02 and SR-03B under the new policy; other platforms (W91).
- The 200-line cap of the Overview in a real run; video and PNG export; frame times.
- The long behavioural prose of `docs/guides/intralogistics.md` and the 38 signature sketches of the skill.

Process: one batch at a time behind a lock, at most 3 workers plus one short probe; two subagents at a time, except
for under a minute when a third was started by mistake and stopped. Untracked files of other sessions, left alone:
`tests/execution/test_tmp_race_before.py` in `.worktrees/warehouse`.
