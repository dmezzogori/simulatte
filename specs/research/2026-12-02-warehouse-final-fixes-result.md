# The warehouse release: result of the final fix round

The last fix round of 0.19.0, after the review of the whole branch
(`specs/research/2026-12-02-warehouse-final-review.md`), on `feature/warehouse` from `02f4e4a3`, on bigboss (Apple M4
Pro, macOS 27.2.1, arm64), 2026-12-08. The rulings it carried out are the coordinator's of the same day, on Davide's
delegation. The work was done by subagent-driven development: eleven tasks, a fresh implementer and a reviewer per
task (Sonnet for documents and routine fixes, Opus for the code that moves results or interfaces and for Studio,
Fable for the reviews of risky diffs), one review of the whole round by Fable, one fix wave and its scoped re-review.

## Items and their commits

| Item | State | Commits |
|---|---|---|
| B1, CI limits | done: `test`, `test-pypy` and `publish.yml`'s job at 120 minutes, comments with the measured figures, `CLAUDE.md` | `e56bec4f` |
| Review committed with its first line | done | `46751a10` |
| Plans amended (1a's trailer, the delegation in the execution plan, `-n 4`) | done | `51ffa52b` |
| I4, W92: the lines' wait for a pick-up in `PlantKPIs` | done: `coordinator/<line id>:pickup_wait_share` and `coordinator/pickup_wait_share` (mean over lines; time = share x `observed_duration`); benchmarks read it; companion M-14 | `d4ea3acf`, `b5deea29`, `e7acdbd4`, `253e4a68`, `875f3777` |
| I2 and I5 (W91's results part) | done: each replication's published artifacts by `sha256` in `experiment results` (text and `--json`), labels and exception types for failed replications, `removed_by_failure` in the text, a line when pointwise rows cover different replications; the guide's check by replication index | `b0260d03`, `26bad22a`, `7bdf75ae`, `df58c496` |
| I8, I9, I11, C2, C3, C4 | done: preflight refuses a class or a stranger as a slot, naming it (`TypeError`); a helper's answer printed; the 0.18.0 message; `.env` out of bounds and `forbidden_reads`; C3 by wording (a target such as 1/3 has no finite decimal, so the text stays `p/q`); the comment on pinned draws | `9266868b` to `c0b3e7a4` |
| C5, the flaky preview test | done: a test-side race (the child wrote its marker non-atomically); written to a temporary file and renamed | `6e608f94` |
| I6, I12, C7 part, C13 | done | `df2abc9a` to `acb6fb06` |
| I3, W82 amended | done | `2c18dd95`, `45df10d4`, `1cf91694`, `51c57982` |
| C14 document items, C15 | done | `62a0cd94` |
| I1 (W91), I7, I10, I13 | done | `f11cf178` to `a07cfb3b` |
| C16, W93: the reference table | done: `benchmarks/plant_reference_table.py`, the table in the guide | `5567da8d`, `ad504ef2`, `e22171ce` |
| Design status and ids to W93; changelog known limits | done | `6ade7f37`, `385032cc` |
| Fix wave of the round's review (17 items) | done | `02e7ae5b` to `6cc16334` |
| This note, and one doubled word in the guide | done | this commit |

## Gates on the final code commit `6cc16334`

The documents-only commit of this note follows it; no gate depends on it. Load is `uptime`'s.

| Gate | Command | Result |
|---|---|---|
| Lock, lint, format, types | `uv lock --check`, `ruff check`, `ruff format --check`, `ty check src` | exit 0; `All checks passed!`, `712 files already formatted`, `All checks passed!` |
| Suite, coverage, 4 workers | `uv run --all-extras pytest -n 4 --ignore=tests/execution/test_tmp_race_before.py` | `9084 passed, 1 skipped, 12 warnings in 616.87s`; `Total coverage: 99.41%`; load 2.0 to 3.6. The 12 warnings are the three known deprecation warnings of `starlette` and `websockets`, once per worker |
| Suite at the mid-round commit `47f6ccf1` | same, `-n 3` | `9081 passed, 1 skipped`, 99.41 %, 788.84 s |
| Docs | `zensical build` | `No issues found` |
| Studio | `pnpm typecheck`, `pnpm test`, `pnpm build` | exit 0; trace 405, playback 24, scene 439, export 15, viewer 88 tests |
| Studio browser, macOS | `pnpm test:browser` | `120 passed (1.9m)` (the screenshot comparison skips on macOS) |
| Studio browser, Linux Chromium, stored images | the recipe of `studio/browser/README-baselines.md` without `--update-snapshots`, container `mcr.microsoft.com/playwright:v1.64.0-noble`, `linux/arm64` | `21 passed`: the twelve shots compare against the stored images. No image moved, and none was regenerated |
| Wheel | `package_assets.py`, `uv build`, install with `[studio]` on CPython 3.14, `installed-smoke.mjs`, `studio-smoke.mjs chromium required` | exit 0; `errors: 0` in both; the wheel has 211 files |
| PyPy lane | `pytest tests/core tests/execution tests/intralogistics tests/layout` on PyPy 3.12, `-n 4`, in its own environment | `8949 passed, 24 skipped, 8 warnings in 531.01s`; load 2.3 to 4.8 |
| Overhead | not run | no module on the no-subscriber path changed: the round's only change in a module of the generic layer that runs during a simulation is the failure message of `intralogistics/coordinator.py` |
| SR-01 to SR-04 with the named policies | the digests pinned in the suite; `plant_reference_table.py` run three times at its defaults (twice by its implementer, once by its reviewer) and its SR-01, SR-02 and SR-03A-D rows again by the round's reviewer | unchanged except by W92's two KPIs: equal digests, steps and every other KPI at `d4ea3acf` against `51ffa52b` (task 2); the table reproduced byte for byte |

`simulatte view` of the installed wheel prints `Simulatte viewer: http://127.0.0.1:<port>`, `Ctrl-C to stop. ...` and,
with `--no-browser`, the one-use link, as the tutorial's step 9 says (observed with `PYTHONUNBUFFERED=1`; piped
without it the link is block-buffered, a known limit in the changelog).

## Pinned expectations that moved

- `tests/intralogistics/plant/test_kpis.py`: the clash test's count of `PlantKPIs` names, 154 to 156 (W92).
- `tests/fixtures/traces/generated/example_plant.simtrace`: regenerated with `tests/fixtures/traces/generate.py`; it
  differs only by the two KPIs of W92; every `expected.json` is unchanged (`253e4a68`).
- `tests/core/test_experiment_results.py`, `tests/execution/test_store_slots.py` and the CLI tests of experiments: the
  JSON gains `artifacts`, `artifacts_total`, `missing[].exception` and `same_replications`; the text gains the
  `removed_by_failure` column, `missing` as a count, the coverage line and the artifacts table (I2, I5). The tutorial's
  sample paired table gains the two columns, re-rendered from the same numbers.
- `tests/intralogistics/plant/test_missions_a.py`, `test_missions_b.py`: the exact messages of a helper's invalid
  answer (I9). The trace reader's and layout's tests: the 0.18.0 message (I11).
- `tests/intralogistics/plant/test_reference_helpers.py`: two tests passed a decision slot as the storage helper; the
  new preflight check refuses it, and they now pass `IdleHelper()` (I8).
- `tests/intralogistics/plant/test_policy_legality.py`: W80's check now calls the public `forbidden_reads`.
- `studio/packages/scene/test/map-floor.test.ts`: the `corridor-idle` count includes its reserved place (I6).
- No digest, trace hash, drawn demand or stored browser image moved.

## Decisions taken in this round that the rulings did not fix

Recorded by the controller with what each costs if it is wrong.

- The assignment holds over the execution plan where they differ: no notification of Davide (amended in
  `51ffa52b`); the whole suite with at most four workers.
- W91, W92 and W93 are rows of plan 4's "What was checked" table, after W89 and W90 as their precedent, and the
  design's pointer says so; §4's table ends at W88. Cost: the round's decisions are not in §4.
- The KPI of W92 is a share of the window per line and the mean of the shares over lines, not a time and a total, like
  its neighbours `assigned_share` and `staging_assigned_share`; the total time is the sum of the per-line shares
  times `observed_duration`. Cost: a user who wants seconds multiplies.
- The results show every artifact a replication published (at most 100 a replication), read from the store's
  existing table of artifacts; no new interface on the environment or the plant. Cost: a model that publishes many
  files gets a long table (follow-up below).
- I8's check also applies to the slots of a joint controller. Cost: none found; no joint controller outside tests.
- C2's function `forbidden_reads` was published (about 40 lines, `ast` only); its docstring and the guide list what
  it does not see.
- I3: the filter's default `limit` stays 600 s (the review's proposal and the benchmarks' `LIMIT`); the guide says a
  limit of 500 s or less also catches the charging-station standstill of a one-hour run. The three benchmarks and the
  legality test keep their own `stood_still` rule, the guide's filter as first written, reworded in their docstrings
  only, since their outcomes are pinned. Cost: their `stood_still` counts include lulls (71 of 72 labelled survey
  runs), as the guide and the changelog say.
- W91's documents keep the hedge that a change of interpreter version is not promised, based on Python's documented
  guarantee (only `random()` is stable across versions). Cost: a claim slightly weaker than the ruling's wording.
- W93 as built: SR-04 is run to 1,209,600 s (the companion's warm-up of 604,800 s plus a seven-day window, not
  `t_1`), SR-03A-D at a constant 300 s (AC-53's set-up), three seeds a scenario, so the script runs in about 135 s.
  Cost: the SR-04 rows are not comparable with the `t_1` figures, which the table and the guide state.
- A scratch file of the C5 implementer, `tests/execution/test_tmp_race_before.py` (untracked; a copy of the preview
  test with the racy write), was not deleted: the harness refused the deletion to the subagent, and the controller
  did not do in its place what was refused. Every gate ran with `--ignore` on it. It must be deleted before the
  acceptance command is run as written (`rm tests/execution/test_tmp_race_before.py`).

## Measured in the round

- I3: the new filter flags 0 of the 50 SR-04 runs of `t57-a-sr04-wait-only.jsonl` (the old one 11) and 1 of the 2,316
  recorded runs that did not fail (the old one 72), and misses 1 of the 3 standstill cases W82 was written for (the
  vehicles left on charging stations, whose one-hour run ends 528.5 s after its last mission; flagged at 600 s when
  run to 7,200 s).
- W92: the benchmarks' shares equal the old computation over 100 `sr01-fixed` runs and four SR-04 runs (the means
  stay 1529.3 s and 865.9 s); the seconds differ by at most about 2e-13 s from the stored survey rows.
- C5: with the child's write widened (open, sleep 0.5 s, write), the three parametrisations failed with CI's error;
  with the rename they passed.
- W93: `benchmarks/plant_reference_table.py` at its defaults, 12 runs, 135 s, three processes, load 3.6 to 5.1;
  three runs printed the same bytes.

## Left for the release after

In the changelog's known limits where a user meets them, and in the design's "Left open":

- Studio: C6 (a vehicle at rest drawn like a moving one), C8 (no legend), C9 (the plant at true size), C10 (label
  rules without a test of their own; internal), C11 (the results panel shows neither `failures_by_kind` nor
  `removed_by_failure`, nor the artifacts' hashes), C12 (no order in the Overview); the glyph badge of a trace
  without a network counts taken places only.
- C14's code items: `simulatte view` prints its link block-buffered when piped; every `simulatte studio` start runs
  the model again; the Events panel does not follow the cursor.
- C17 (W82's `stalled` criterion and M6's triggers), C18 (the generic random worlds' unresolved deadlocks under
  `StandardTrafficPolicy`).
- A loaded variant of SR-04 (I13).
- The benchmarks' `stood_still` label follows the first-written rule; `plant_reference_table.py` shows the demand
  traces' hashes but does not write the traces.
- The text of `experiment results` lists every artifact of every replication (up to 1,000 replications x 100 files)
  and says "the same in every configuration" also at an index where a configuration has no result.
- `Diagnosis.decision` stays `None` for a helper's failure (the message carries the answer).
- CI: the lanes on the runner's cores (three `tests/execution` tests fail intermittently under xdist on 3.12 and
  3.13); the Windows runs of the new execution tests, if CI shows them failing.

## Not verified

- CI itself: the 120-minute limits, the Linux and Windows lanes, the screenshot comparison on x86_64 (the stored
  images and this round's comparison are arm64), the new assertion of the reference table's rows on Linux and PyPy.
- The demand on Linux beyond the review's 42 streams; the reference table's hashes on any other platform.
- The tutorial's experiment run end to end as a reader would, after this round's edits (its blocks and project files
  run in `tests/test_docs_run_blocks.py`).

## Outside the repository

Scratch left by the round's agents, not in the repository: `/tmp/sim-fixround/` (this note's gate runs: the wheel,
its environment, the PyPy environment), `/tmp/uvchk-r1` (two `uv init` projects of a reviewer, whose deletion was
refused to it), `/tmp/t6review/`, `/tmp/t10-review/`, `/tmp/claude-review-out/` and `/tmp/claude-review-tests.diff`.
The review's probes stay under `/tmp/sim-final/`.
