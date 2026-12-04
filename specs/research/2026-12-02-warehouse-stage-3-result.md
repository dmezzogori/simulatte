# Warehouse release, stage 3 (plan 1c, Tasks 12 to 20): result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `7cf2c73f`, executed on bigboss by subagent-driven
development: one implementer per task or part of a task (Sonnet for Tasks 12, 15 and 19 and the plan amendment; Opus for
Tasks 13, 14, 16, 17, 18 and 20), one reviewer per task (Fable for the tasks with code in `src/`, Sonnet or Opus for the
others), every fix round followed by a scoped re-review. Plan: `plans/2026-12-02-warehouse-1c-migration.md`. The
acceptance record of plan 1, `specs/research/2026-12-02-warehouse-1-acceptance.md`, holds every changed expectation,
the evidence, the gates, the benchmark and the table of the design questions plan 1 decided; this note does not repeat
them. 90 commits, all signed; no push, merge, tag or version change.

## Tasks and commits

| Task | Commits | What |
|---|---|---|
| plan amendment | `64c54139` | plan 1c read against the stage 2 result and the code (35 disagreements, 4 points where the intent needed a ruling, 13 modules no task named), W62 recorded |
| 12 | `968cdbe0` | `build_simple_system` on two buffers, `SimpleSystem` |
| 13 | `dde21dcb` .. `fbe61c30`, `3290bea4` .. `dd78f6da` (without Task 14's two) | rest-slot loop fixed; `traffic_support.py` and the travel, motion, routing and traffic modules; the random worlds on fleets, buffers and requests with the battery mapping; seven fixes in `src/` found by the migrated scenarios |
| 14 | `bc689cb4`, `2bb060c9`, `530b055d`, `94401ad3` | coordinator and fleet tests (`test_fleet.py`, `test_coordinator.py` rewritten) |
| 15 | `ffe85025` .. `13aec861`, `dab8fa6d` | vehicle, station, policy and layout tests; the five minors deferred by stage 2 |
| 16 | `904977da`, `c5290fae`, `be826127`, `ccccf18e`, `b75fa7e4` | `FleetKPIs`, `TrafficKPIs`, `FleetTimeSeries` on fleets; examples and benchmarks on buffers |
| 17 | `cbcdd24b`, `9782f4b8`, `5adc5b0c`, `16262a6e` | Studio: buffers, missions, the eight states; fixtures and Linux baselines regenerated; bench workloads |
| 18 | `dfbc61ac`, `cb197d94` | the aggregate layer removed |
| 19 | `57ffa08b` .. `b62c51e8` | guides, API pages, both skills, `CLAUDE.md`, `README.md`, changelog with the migration table |
| 20 | `8a6e78bf` .. `b08bd2aa`, `b1ff7ffc` .. `df47020a` | traffic evidence, monitor and battery-mapping fixes, design amendments, W63, gates, benchmark, acceptance |

## Gates

| Gate | Command | Commit | Outcome | Output |
|---|---|---|---|---|
| After Task 13 | `benchmarks/layout_safety.py --worlds 200 --first 100000` and the travel/motion/routing literal diff | `125e5af7` (100 worlds re-run unchanged after each later fix of Task 13) | pass: exit 0; N = 100; 10,970 waits, 3,331 resolved deadlocks under `ReservationController`; `battery_depleted` only in the undersized worlds 100017, 100041, 100087; 36 hole runs reach their end; no expected time changed | acceptance record, Gates → Task 13 |
| After Task 16 | every example runs; pinned lines unchanged or listed | `c5290fae` | pass | acceptance record, Task 16 |
| After Task 18 | the grep of Task 18; overhead gate | `dfbc61ac` (overhead on `7b99ad1c`, same `src/` and `benchmarks/`) | pass: grep empty; -25.4 % / -22.8 % against released 0.12.0, +7.5 % / +8.1 % against stripped | acceptance record, Task 18 |
| Task 20 evidence | `layout_safety.py --worlds 1000` from 100000, 2000000, 9930000 | after W63 (`0418a6a4`) | pass: 3 x 6,000 runs, exit 0, no violation, no raise; `deadlock` 993, 975, 1,404; `battery_depleted` 18, all in the undersized worlds; Task 13's floors at N = 103 (11,071 waits, 3,263 resolved), by the gate's rule, after W63 made 100066 fail earlier | acceptance record, Evidence → Task 20 |
| Task 20 release gates | whole suite, ruff, format, ty, zensical, pnpm, browser specs and Linux baselines, overhead gate | `2621453c` (same code as the final commit) | pass: 7205 passed, 1 skipped, 99.34 %; lint, types, docs build clean; 739 TS tests, 96 browser specs, 14 container checks; overhead -24.7 % / -22.9 % and +8.1 % / +8.7 % | acceptance record, Gates → Task 20 |
| Final | `uv run --all-extras pytest -n auto -p no:cacheprovider` | this note's commit | see "Final run" | below |

The pre-commit hooks are not installed in the repository's shared hooks directory, so `SKIP=pytest` had no effect and
ruff, format and ty were run by hand before each commit (stated in each implementer's report). The hooks were not
installed, because the directory is shared with the main checkout and other worktrees.

## Changed expectations of existing tests

All are in the acceptance record (sections Task 12 to Task 20, with each task's fix rounds), with old value, new value
and cause, and each module's tests classified before it was edited (Task 18's implementer classified as it edited and
says so). The record's Changed expectations were checked once more at the end (`b08bd2aa`): seven gaps found by the task
reviews were added or corrected. Coverage stayed above the floor between Tasks 14 and 17 only through verbatim copies of
old tests (`test_legacy_*.py`, ruling below); Task 18 deleted them with the old layer.

## Decisions taken that the plans did not fix

Davide's rulings in this stage: W62 (confirmed ruling 26 of stage 2, recorded in `64c54139`) and W63 (2026-12-03, the
give-ups of rest and make-way moves count against the traffic policy's bound; asked by this session when the evidence
showed a livelock at seed 100381).

Controller rulings, each with what it costs if wrong. Those that amend a design rule are marked for Davide's
confirmation; the acceptance record's decisions table lists them with their status.

1. Plan amendment (B1): zero `battery_depleted` outside the undersized worlds kept as the gate; reached. (B2) the Python
   reader of 0.19.0 refuses a 0.18.0 bundle or trace with a `warehouse` target (`LayoutError`, `TraceCorrupted`), Studio
   still opens it. Cost: stored 0.18.0 intralogistics results cannot be read by the Python side of 0.19.0. For Davide.
2. Task 13: a vehicle whose rest move ended where it started may stay on a service node for that instant (an exception
   to §5.4/W56 of the same class as stage 2 ruling 23); public `move_returned`. For Davide.
3. Task 13: the make-way chain rule of 0.18.0 amended and `View.made_way_from` added (two livelocks between rest and
   make-way moves); a vehicle with decided work (queued to charge, in a retry delay) is not moved where it cannot reach
   that work. For Davide.
4. Task 13: an emptied battery, or a level of exactly 0, fails the run with `battery_depleted` when a decision looks at
   the vehicle's route, whatever the router (cause `empty`); route queries about a vehicle at 0 on its fleet's station
   node answer "no route" without failing, requests to move it fail. This also changes default-router runs (an
   overdrawn idle vehicle that dispatch looks at fails earlier). For Davide.
5. Tasks 14 to 16: verbatim old tests kept in `test_legacy_*.py` only where the coverage floor would otherwise break
   solely from old-layer lines; deleted in Task 18. Cost: none left.
6. Task 14: `pallet.moved` comes at the end of a service, a move across instants beyond W30's "within one instant"
   (from part B's services in phases, W46). For Davide.
7. Task 17: a 0.18.0 `warehouse` or `order` is neither drawn nor picked on a map (Review Focus 3 as written); other
   unknown kinds keep the plain glyph; the Overview's Goods section shows counts of missions by state.
8. Task 20: a random world in which some vehicle start or buffer node cannot reach a charger gets a battery for the whole
   run (about a fifth of the low-battery worlds); charging in the evidence falls from 1,794 / 1,745 runs (layout-only
   acceptance) to 868 / 771, queueing at a full station is still exercised (345, 289, 287 runs per range). Two monitor
   gaps fixed (a give-up back into a retry delay ends the travel; a trip to park pre-empted in its instant).
9. Task 20: N = 103 for the floors after W63, by the gate's own rule (least N).
10. Process: a Task 13 part 2 finding was fixed by the part 3 implementer (it owned the file); fix rounds of parallel
    tasks were deferred when two agents would have edited the acceptance record at once.

## Interfaces of later plans that this stage made wrong or must be told

- Plan 2 (components): a `Buffer` cannot be source and sink at once; `View.move_returned`, `View.made_way_from` and the
  battery rule of ruling 4 above are new; holders' `check_reachable` is still not asked by `NearestIdle`/`RoundRobin`
  (stage 2, plan 2 Task 26); `ChargingStation.recharge` now serves only a vehicle already on its place.
- Plan 3c (KPIs): `FleetKPIs.energy_consumed` counts idle power not yet accounted at the window's end and caps the drain of
  a vehicle last reported before the window at `idle_power * window`.
- Plan 5 (Studio): buffers on one node are laid out in a row; the Goods section is counts by mission state; pending
  requests appear nowhere in the Overview (open for Davide).
- No plan file of a later stage was changed.

## Left open

- **For Davide:** confirmation of the controller rulings marked above (1, 2, 3, 4, 6), and two points the reviews left to
  him: whether untaken transport requests should appear in Studio's Overview; `ChargingStation.swap` as the last user
  of 0.18.0's slot protocol and the two meanings of `charging.ended`.
- **Large-fleet benchmark:** the 8-hour target run completes with no failure but takes 968.8 s on bigboss, against
  304.9 s for 0.18.0 on the same machine and the design's 600 s target. The profile gives 92.7 % of the first hour to the
  idle search, 80 % of it for `StayInPlace`'s moves off service nodes (2.3 times the searches and 9.7 times the
  candidates of 0.18.0); the dispatch slots' route queries are 0.4 %. Not investigated further and not changed, as plan
  1c says. For the coordinator.
- Coverage headroom: 99.34 % with the old layer gone.
- Deferred minor findings of the task reviews (none Important): kept in the controller's ledger and named in the
  acceptance record where they touch an expectation; among them the duplicated make-way guard (`Coordinator._returned`
  and `move_returned`), a move's give-ups bookkeeping per `(agv, goal)` in `travel.py`, `ParkingArea`'s unused
  `simpy.Resource`, `SKU.volume` with no reader, rounding and text-overlap details of the buffer drawing.
- The whole-branch review prescribed by the skill was not run in this session: the coordinator's independent reviewer
  session reads plan 1 as a whole (`07fbc29a..HEAD`).

## Verified and not verified

Verified: each task's tests and the whole suite at each task (implementers' runs), each task review and each scoped
re-review, the gates above with their output in the acceptance record, the three 1000-world evidence ranges after W63,
the PyPy lane (7,072 passed, 24 skipped) after W63, the Studio unit and browser specs and the Linux baseline comparison,
the overhead gate on the final code, the large-fleet run, and the final run below.

Not verified: the whole suite on CPython 3.12, 3.13 and 3.15; the overhead gate on PyPy; the large-fleet run on a quiet
strangelove (the record's machine); the docs' run blocks in Pyodide.

## Final run

`uv run --all-extras pytest -n auto -p no:cacheprovider` on bigboss (Apple M4 Pro, CPython 3.14.3, load average 1.81
at the start), on the tree of the final commit of the stage (this note; the amend that writes this section changes
nothing else), then `ruff check src tests benchmarks examples`, `ruff format --check src tests benchmarks examples docs`
and `ty check src`:

```
TOTAL                                               26245    112   9108    121    99%
Coverage XML written to file coverage.xml
Required test coverage of 99% reached. Total coverage: 99.34%
=========== 7205 passed, 1 skipped, 36 warnings in 178.76s (0:02:58) ===========
All checks passed!
490 files already formatted
All checks passed!
```

The 36 warnings are the deprecation warnings of the Studio server tests, present since stage 1.
