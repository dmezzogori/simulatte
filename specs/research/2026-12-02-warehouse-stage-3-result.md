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
confirmation; the acceptance record's decisions table lists them with their status. On 2026-12-05 Davide confirmed, as a whole, every
controller ruling and decision of this note that still awaited him (blanket confirmation).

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

## After the review of plan 1

The independent review of plan 1 (`specs/research/2026-12-02-warehouse-plan-1-review.md`, `90242def`) found nothing
blocking, five important findings (I1 to I5) and twelve minor ones. On the coordinator's follow-up assignment they were
handled by the same method (an implementer per fix, a reviewer per fix, a scoped re-review of every fix round), with
two hard rules: no run of the random worlds may change its result (a separate session compares them with 0.18.0 for
I5), and the retry behaviour of the stock rest slots does not change. Every fix that touched `src/` was checked by the
output of `benchmarks/layout_safety.py --worlds 100 --first 100000` before and after (identical apart from the
wall-clock line), and its reviewer compared per-run fingerprints on `git archive` copies. No pinned fingerprint, digest
or time moved. Commits carry no attribution trailer from here on.

| Commit | Subject | Closes |
|---|---|---|
| `df9400d3` | docs(plans): plans 2 and 3a to 3c against the code after the review of plan 1 | section 7 of the review |
| `6ee3f217` | docs(specs): W64 and W65, Davide's rulings of 2026-12-04 | rulings (a), (b) |
| `d7f8cf74` | perf(intralogistics): the idle search refuses at once a vehicle whose every way out is blocked | I1 (a), (b) |
| `8dc454bf` | feat(studio): the Overview lists transport requests nobody has taken (W64) | ruling (a) |
| `0a82d927` | fix(intralogistics): a vehicle a Stay was applied for is not idle in the view until the round ends | I2 |
| `183352da` | fix(intralogistics): the view and the stock slots leave out a vehicle without a node | I3 |
| `613654a7` | test(intralogistics): the energy estimate and the drain of an arc depend on the speed | I4 |
| `b5520696`, `37856439` | docs: a controller with charging and no rest slot loses each charged vehicle | M1 |
| `3ad1ec91` | docs: the service-node rule as the round checks it | M3 |
| `489b99d6` | docs(specs): correct the acceptance record where the review measured otherwise | M9 |
| `58decc27`, `84d6deb6` | test(intralogistics): a pre-empted move holds only the node it rests on; a second round after a Stay | M10 (part), review minors |
| `281f2b9b`, `9fb6577a` | docs: the idle search that answers at once; the ruling on the restrictions of I1 | review of I1 |
| `a0677b52`, `9a937e85` | docs(specs): the fixes and choices in the acceptance record | |
| `afcef110`, `b416150b`, `e952a499`, `066e8e65` | refactor(intralogistics)!: drop `ChargingStation.swap` and the 0.18.0 slot protocol (W65); docs; rulings confirmed | ruling (b), (c) |
| `e8d3d06f`, `e480d42e` | fix(intralogistics): the view's vehicle lists answer before the layout is prepared | review of I3 |
| `1ecfd877`, `2ca25e21`, `bebfcb89` | docs and test names after the reviews of the fixes | review minors |
| `327505e4` | docs(specs): the 8-hour large-fleet run after the fix of I1; the decisions' counts | I1, benchmark |

**Findings closed.**

- **I1** (parts (a) and (b); (c) not done, as assigned). (a) is restricted to the built-in controller: it applies only
  under exactly `ReservationController` with its own `ReservationView`, and only to idle searches. The property it
  relies on (a claim with a blocked item is never admissible) is not stated in the `TrafficView` protocol, because a
  property stated there binds every user controller, and one that broke it would get None where a node passes, with
  nothing to detect it. (b) tests the first claim right after the route check, once per distinct claim. Ruling: both
  restrictions stand. The pinned router logs document the order "routes checked only when examined" and "asked once
  per candidate" that a user's router may rely on, and widening gains nothing on the benchmark (the review counted
  7,283 of 9,807 route checks and 146 non-idle searches in 100 random worlds left as before). The idle-search oracle is
  unchanged and passes; the review of the fix found (a) answer-preserving on 300 random worlds and the benchmark hour's
  search log byte-identical, with route checks down from 3,896,781 to 5,004. Where the router would raise, the search
  that answers at once returns None; this is documented.
- **I2.** Chosen: the round remembers the vehicles a `Stay` was applied for, and the view's `idle_vehicles()` leaves
  them out until the round ends, so a stateless rest slot that answers `Stay` stops. The alternative was a
  `View.stayed()` query that a slot would have to read. Cost: a stayed vehicle is hidden from every slot, dispatch
  included, for the rest of its round. The stock slots never answer `Stay`, so no stock run changes.
- **I3.** The view's vehicle lists and every stock slot leave out a vehicle without a node; the lists answer before the
  layout is prepared, as before the fix.
- **I4.** Two tests with a depletion function proportional to the speed; each fails under the review's mutations.
- **M1.** Chosen: documentation (`Controller`, the decisions guide, the changelog). The alternative, refusing at
  construction a `Controller` with a charging slot and no rest slot, was ruled first and dropped because 21 tests build
  such a controller on purpose. The text states both cases: under free flow or `WaitOnly` the charged vehicle stays on
  its station; under `ReservationController` with `StandardTrafficPolicy` a make-way request moves it off, and with an
  emptied battery that request fails the run.
- **M3** (the design's sentence and the guide rewritten to the rule the round checks), **M9** (the record corrected),
  **M10** in part (exactly one interrupt again; what a pre-empted move holds under `ReservationController`).

**Davide's rulings of 2026-12-04.** (a) W64: the Overview's Goods section lists the transport requests nobody has
taken, one line `<request id> · waiting for a vehicle` per request in natural order. The `coordinator` entity records
request ids only; a fuller line would change its recorded state and every digest of a run with a coordinator, so it
is left. (b) W65: `ChargingStation.swap`, its battery pool, the SimPy slot resource, `total_swaps` and
`charging.pool_changed` are removed, and `charging.ended` means only the end of a charge at a place. Controller ruling:
the station's `swap_pool` state field (always null) and the `mode` field of the charging events (always `recharge`)
are kept, because dropping them changes the fingerprint of every run with a station, every random world included; their
removal is a later, digest-changing step for the coordinator to schedule once the I5 comparison is closed. (c) His "All
ok for me" confirms the controller rulings 1, 2, 3, 4 and 6 above; the acceptance record's decisions table marks them,
W64 and W65, and decision 34 (settled by W65): 23 decided, 44 awaiting his confirmation, none open (the 44 were confirmed
as a whole by Davide on 2026-12-05, blanket confirmation).

**Plans amended** (`df9400d3`): every point of the review's section 7 for plan 2 in the task that owns it, and its
points for plans 3a to 3c. Node and zone ids now use `:` where the plans had `/` (the entity registry refuses `/`); the
names reserved by `<kind>-<n>` are replaced by `stand-L<i>`, `rack-W<k>`, `dock-D<g>`, `truck-order-<sequence>`. Plan 4
Task 55 (`W0/0`, `W0/1`) and plan 5's decision P11 (`stand-<i>`) are affected and were not edited. The amendment was not
reviewed separately.

**Left.** I5, not acted on in code (a separate session investigates it). M2 (a `TIMER` wakes every slot that lists it;
dropping `TIMER` from the dispatch slots could change random-world results), M4 (no action under W63), M5, M6 (not for
this release unless a model with idle power is compared across methods), M7 (a refusal at the command needs the request
passed to `Fleet.assign`, a public signature change, and `replace_pallet` has the same gap), M8 (for plans 3c and 5), M10
in part (the two-fleet test with no rest slot; the `FleetTimeSeries` series), M11 (the hook's `ty` form, older than this
work), M12 (known, outside this work). From the reviews of the fixes: the second half of the review's minor 3 of fix B
(the mark is cleared before the round's end; not observable by the public API) and a shared test-helper module.

**Leftovers the coordinator saw** (item 6 of the assignment), all deliberate and kept: `class WarehouseSpec` in
`tests/intralogistics/random_worlds.py` is the spec of `world_spec`'s drawn warehouses, mapped to buffers when a world
is built; its name is in the `repr` that `SPEC_DRAWS` hashes. `STRANDED` in `tests/fixtures/traces/generate_map_frames.py`
and in Studio's `vehicles.ts`, its test and `docs/guides/studio-map.md` is the 0.18.0 state that Studio keeps for older
recordings (plan 1c, Task 17's table).

**Benchmark.** `benchmarks/large_fleet.py --until 28800 --slice 3600 --digest`, alone on bigboss (load 1.66 before,
2.47 after), code of `bebfcb89`: **252.4 s**, against 968.8 s before the fix of I1, 304.9 s for 0.18.0 on the same
machine and the design's 600 s target. The fingerprint is unchanged
(`de6d0fc8406756b0ef81eeefda60bcd5b4a64e559c14b04bb3f0248695c64b3e`); the run has 602 fewer events than the earlier
one, all outside the digest, not traced (acceptance record, Benchmark).

**Final run**, on the tree of this note's commit (the amend that writes this paragraph changes nothing else), bigboss,
Apple M4 Pro.

CPython 3.14.3, `uv run --all-extras pytest -n auto -p no:cacheprovider` (load 1.64 at the start), then `ruff check src
tests benchmarks examples`, `ruff format --check src tests benchmarks examples docs`, `ty check src`:

```
TOTAL                                               26153    112   9088    118    99%
Coverage XML written to file coverage.xml
Required test coverage of 99% reached. Total coverage: 99.34%
=========== 7214 passed, 1 skipped, 36 warnings in 176.92s (0:02:56) ===========
All checks passed!
489 files already formatted
All checks passed!
```

CPython 3.12.8, in an environment of its own (`UV_PROJECT_ENVIRONMENT`), `pytest -n auto -p no:cacheprovider --no-cov`,
the form of CI's 3.12 lane:

```
=========== 7214 passed, 1 skipped, 44 warnings in 152.30s (0:02:32) ===========
```

CPython 3.12.8 with coverage (`pytest -n auto -p no:cacheprovider`), run twice: `6 failed, 7207 passed` and `6 failed,
7208 passed`. The failures are not test failures: xdist workers crash ("node down: Not properly terminated") while
running the same heavy cases (`test_route_oracle.py::TestWorlds` on world 9920001 under reservation control and the
congestion router, `test_resource_events.py::test_replay_equals_live_full_registry_fleet_example[advanced_example]`,
`test_traffic_scenarios.py::test_the_examples_hold_the_traffic_invariants_under_a_reservation_controller[intralogistics_advanced]`)
plus, once, the known load-sensitive `test_replay.py::test_kpi_replication_replayed_at_full_is_verified`. Each of the
crashing tests passes alone on 3.12 with coverage and without; they crash only with coverage under xdist, and the same
crash occurs on `90242def`, before this fix round (`test_route_oracle.py::TestWorlds` with `-n 4` and coverage on a
`git archive` copy: `1 failed, 522 passed`, worker crashed on the same case). So it predates this work's fix round; CI
runs 3.12 without coverage. Not chased, as assigned; the three intermittent `tests/execution` failures the assignment
names did not occur on 3.12 apart from the `test_replay.py` one above.

## After the investigation of the deadlock share

The reviewer session investigated finding I5 on a detached copy of `90242def`
(`specs/research/2026-12-02-warehouse-deadlock-share.md`, committed unchanged but for a first line). Its conclusion: the
rise of runs with an unresolved deadlock comes from the worlds as the migration built them (batteries that no longer
strand, one bay per order), not from a regression of the fleet layer; and two defects. On the coordinator's second
follow-up assignment, by the same method (an implementer and a reviewer per fix, scoped re-reviews), with commits
carrying no attribution trailer:

| Commit | Subject |
|---|---|
| `64448a28` | docs(specs): the investigation of the share of runs with an unresolved deadlock |
| `a2fd90f5` | docs(specs): W66, the rest decision of stage 2's ruling 23, open for Davide |
| `055f9374` | fix(intralogistics): NearestParking does not park again a vehicle that has just made way (D1) |
| `547d68df` | fix(intralogistics): a charge's travel may give up, keeping its place (D2) |
| `8fbbe2bc` | refactor(intralogistics)!: drop the swap_pool field and the mode of the charging events (W65's leftovers) |
| `806d1c85` | test(intralogistics): the safety evidence runs the WaitOnly worlds under the standard policy too |
| `c28c8a2c` | test(intralogistics): the W61 world test asserts the give-up back into the delay itself (review of the fixes) |
| `6327f1f6` | docs(specs): the evidence after the fixes of D1 and D2, paired with 0.18.0 |
| `be01b207` | docs(specs): gates and benchmark after the fixes of D1 and D2 |

**D1.** World 9930742 under the standard policy never returned (`NearestParking` sent back to a parking area each
vehicle that had just made way out of it). Now a vehicle idle at this instant at the end of a make-way move that may stay
where it stands is not sent to park (`View.move_ended`); the world's run ends, and a test runs it. The guide says the
same loop is open to any rest slot that parks a vehicle at every `VEHICLE_IDLE`. Six pinned tests moved, each listed in
the acceptance record; two replaced pinned worlds (2000040 → 100250, 100059 → 100014) were checked by the review of
the fixes, which found that 100250 does not show its case: the W61 test now asserts the give-up back into the delay
itself and keeps world 2000422 only.

**D2.** A charge's travel may give up as 0.18.0 allowed: the vehicle keeps its reserved place, stands in
`CHARGING_WAIT` where it stopped, may be made way, and goes on after the policy's delay or at the end of a move made
meanwhile; its give-ups count against `max_give_ups` (`View.delayed`). Four pinned tests moved; the world that shows W63
deciding an outcome is now 100540 (100381 no longer does). **For Davide's confirmation (confirmed on 2026-12-05, blanket confirmation):** the stock rest slots leave a
vehicle in a charge's retry delay alone (otherwise `StayInPlace` moved it off a service node and a lane world failed
`battery_depleted`); W62 states the case of a queued vehicle, not of one in its delay.

**W65's leftovers.** The always-null `swap_pool` field and the `mode` of the charging events are removed (Davide agreed
on 2026-12-04); ten random-world fingerprints and two builder digests re-pinned, four trace fixtures and three map
frames regenerated (the Studio harness shots are byte-identical, so no baseline changed).

**Ruling 23** (the rest decision asked again while a vehicle must move) is unchanged and recorded as W66, an open point
for Davide after plan 3's first profile, with the report's figure (98 deadlocked runs in 8,199).

**Evidence.** The safety script now also runs the reservation runs of every `WaitOnly` world under the standard policy,
reported apart; the existing lines keep their meaning (checked by the review). The three 1,000-world ranges on the final
code: each exit 0, no raise, none not returned, no violation; `deadlock` 989, 972 and 1,400 runs (993, 975 and 1,404
after W63), and 293 of the 801 forced standard runs; `battery_depleted` 18, all in the undersized worlds 100017, 100041
and 100087. Task 13's floors are reached at N = 105 (11,189 waits, 3,269 resolved deadlocks; 104 gives 3,254). Paired
with 0.18.0 run by run (a per-run baseline of `07fbc29a` re-made for this round, matching the report's 748, 735 and 761):
runs with an unresolved deadlock under the standard policy over every world, 2,244 of 9,000 (24.9 %) on 0.18.0 and 2,954
(32.8 %) on the head; under `WaitOnly` over its quarter, 231 of 801 (28.8 %) and 700 (87.4 %). The report's accounting
(the worlds +727, the layer -68) is cited in the acceptance record, where I5 said the comparison was missing; its
switches were not re-measured on the new head.

**Gates.** Overhead gate on `6327f1f6`: against released 0.12.0 -24.6 % (u90), -22.4 % (u95); against the stripped copy
+8.8 %, +8.7 % (limit +12.5 %); load 2.79 before, 3.72 after. The 8-hour large-fleet run, alone but for two processes of
another worktree and a backup (load 2.79 before, 3.58 after): **268.0 s** (252.4 s after the fix of I1, 304.9 s for
0.18.0), 2,650,988 events, every count equal to the run after I1, `failures: none`, 176 MB peak; the fingerprint changed
as expected (D1, D2, W65's fields): `9273089ee9f28aac31542ff4bba670e7102f89137a5ea43333f16494d4447e7d`.

**Left.** Davide's confirmation of the D2 rest-slot rule (given on 2026-12-05, blanket confirmation); W66; the review of the fixes' Minors 5 and 6 (two cases without
a test, recorded); the reviews' remaining minors, in the ledger.

**Final run**, on the tree of this note's commit (the amend that writes this paragraph changes nothing else), bigboss,
CPython 3.14.3, load 8.08 at the start (another worktree's processes running): `uv run --all-extras pytest -n auto -p
no:cacheprovider`, then `ruff check src tests benchmarks examples`, `ruff format --check src tests benchmarks examples
docs`, `ty check src`:

```
Required test coverage of 99% reached. Total coverage: 99.34%
=========== 7224 passed, 1 skipped, 36 warnings in 199.93s (0:03:19) ===========
All checks passed!
489 files already formatted
All checks passed!
```

The branch is pushed to `origin/feature/warehouse` after this commit, as Davide asked.
