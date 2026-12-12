# Warehouse release, stage 5 first part (plan 3a, Tasks 33 to 39): result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `80165f90`, executed on bigboss (Apple M4 Pro, CPython 3.14.3)
on 2026-12-06 by subagent-driven development under a controller session. Assignment: stage 5a, plan
`plans/2026-12-02-warehouse-3a-configuration-and-builder.md`. Implementers: Sonnet for Tasks 33 and 34, Opus for Tasks
35 to 39 and the final fix wave; reviewers: Sonnet for Tasks 33 and 34 and two scoped re-reviews, Fable for Tasks 35 to
39, their re-reviews and the final whole-part review. At most two subagents ran at once. Davide ruled W70 and W71 at the
gate of Task 37. 20 commits from `80165f90` to `17043eb6`, plus the commit of this note; all signed, none with a
trailer; no merge, tag or version change; pushed once at the end. The acceptance record of plan 3,
`2026-12-02-warehouse-3-acceptance.md`, holds the backbone evidence, the chronology and the decisions; this note does
not repeat them.

## Items and commits

| Item | Commits | What | Review |
|---|---|---|---|
| Plan amendment | `984eb343` | Plan 3a read against the code at `80165f90` (an explorer's check, 11 disagreements), each corrected where it stands: components built after activation raise `RuntimeError` (M2); the intake starts from a `@deferrable` method; the warm-up is `env.warmup`, set by `configure_kpis`; no staging area of one column comes from a configuration; a stale line reference; the length test of passing segments; the rack's `bay_width`, `depth`, `aisle_width`; placeholder slot protocols in Task 38 before plan 3b; `DemandContext`'s environment; the check of a declared network; `vehicle_length` and `min_gap` default to 0. Commits carry no trailer and the branch is pushed at the end of the part | none needed |
| Task 33 | `34078a2a`, fix `971db2f3` | `plant/exact.py` (S-02), `plant/config.py` (`PlantConfig` tree, origins, dotted paths, overrides, JSON with decimal tokens), `support.py` (SR-01 to SR-04, the sizing base), the import audit's two checks, the acceptance file's headings | Sonnet: 1 important (an integral `Decimal` count converted to `int`, X-02), fixed |
| Task 34 | `188a666b`, fix `e299debc` | `plant/validation.py`: `validate` lists every problem (path, value, constraint, rule, severity) | Sonnet: 1 important (non-text SKU ids crashed validation), fixed with the other structural inputs and the rule ids in docstrings |
| Task 35 | `e41088e1`, fix `35bef772` | `plant/sizing.py`: the sizer in exact fractions, its report, the three modes of `k` and the S-32 fixed point | Fable (formulas checked independently): 1 important (default targets written back as `given`, X-10), fixed with test gaps and rule ids |
| Task 39 | `cf5078f0` | the chronology of SR-01's first order, derived from the rules before any plant run: 171 events, truck departure 2052.3 s; committed before Tasks 36 to 38, depending on none of their code | Fable: correct, every event recomputed independently; documentation of hook-dependent same-instant orders and the corridor's reach added before the commit |
| Task 36 | `57c34f3a` | `plant/geometry.py`: the geometry in exact fractions, one procedure for both orientations; the sizer's geometric helpers moved here | Fable: approved (2,520 unpinned configurations checked against an independent reading) |
| W70, W71 | `8ce329fb`, `7cb29e0b`, `69897e78`, `1724a12e`, `17043eb6` | Davide's rulings at Task 37's gate and their corrections (below) in the design, the companion (G-36, A-22, Appendix A) and plan 3a (P3-D1, Task 37) | the review of Task 37 and the final review |
| Task 37 | `1206a790`, fix `a587919f` | `plant/network.py`: the network generated from the geometry, two-lane backbones, lane zones, roles, service nodes; `test_network.py`, `test_backbones.py`; the acceptance file's "Two-lane backbones" | Fable: 1 important (a four-vehicle deadlock on a two-lane backbone exists), pinned and the specs corrected |
| Task 38 | `db6871b0`, fix `b632efd2` | `plant/builder.py`, `demand.py`, `orders.py`, `coordinator.py`, `control.py`, `events.py`: `build_plant` with its preflight, the components, the demand intake; `PlantInvariants` with the lane checks, `fixed_demand`, `orders_of`, `idle_controller` | Fable: 2 important (a name clash half-built the environment; a vacuous negative invariant test), fixed with six minors |
| Final review and fix wave | `ad5fa1d7`, `ffff798c` | Dependent defaults (`skus`, `parking_capacity`, `aspect_ratio`) recomputed after an override (X-14); `len(skus)` against `sku_count`; the three-vehicle residual pinned; seed range, empty SKU list, the sizer's `Q` against the configuration's, problem paths readable by `PlantConfig.get`; the rulings of Tasks 33 to 36 recorded in the acceptance file | Fable on `80165f90..b632efd2`: no critical; 3 important (dependent defaults; W71 not carried to other documents; plan 3b's `env.rng` constraint), the first fixed, the other two below; scoped re-review: all addressed |

## Gates

| Gate | Command | Outcome |
|---|---|---|
| After Task 37: the evidence of P3-D1 | `tests/intralogistics/plant/test_backbones.py`, recorded under "Two-lane backbones" | Holds as amended by W70 and W71: with one lane every scripted case deadlocks naming its vehicles; with two lanes the waiter cycle, the head-on case and the dock case pass, through traffic is never blocked by the waiter, the W69 case stops where `Fleet.start_node` predicts and both missions conclude; the old residual example does not deadlock; three other residuals do (two with four vehicles, one with three) |
| After Task 38: SR-01 with slots that decide nothing | `test_builder.py`, `test_intake.py` | SR-01 builds and runs to 3600.0 with `idle_controller()` in 16 steps (cap 10,000), `order.issued` at 600, 1200, 1800, 2400 and 3000, none at 3600, the generator asked six times; `PlantInvariants` and its lane checks hold after each of 270 events. Nothing moves in this run; a scripted test with real lane traffic and a truck departure (992 events) holds too, and the lane check fails under free flow, as it should |
| After Task 39: the chronology before part B | `git log` | `cf5078f0` precedes every commit of part B (none exists) |
| Whole suite with coverage, final code commit `17043eb6` | `uv run --all-extras pytest -n 4 -p no:cacheprovider` | `Required test coverage of 99% reached. Total coverage: 99.40%`; `8424 passed, 1 skipped, 12 warnings in 392.13s (0:06:32)`, exit 0 (the 12 warnings are those of `80165f90`) |
| Lint, format, types on `17043eb6` | `ruff check src tests`, `ruff format --check`, `ty check src` | all clean |

The whole suite ran with coverage after every task as well (99.38 % to 99.41 %). A run of 99.30 % during the fix wave was
an artefact: files were edited while the suite ran; the final run gives 99.40 %. The PyPy lane, CPython 3.12, 3.13 and
3.15, the docs build and the long benchmarks were not run: this part touches only the new package and its tests.

## Changed expectations

None of plan 1 or plan 2: no existing test changed its expected value. `tests/intralogistics/test_import_audit.py` gained
two tests (the plant is imported neither by `import simulatte.intralogistics` nor by any module outside `plant/`).

## Decisions taken that the plan did not fix

Davide's rulings (design §4): **W70** (a waiter may wait on the junction for the junction–access connector once the
leaver has left the row's access node; the lane zone is not extended to the connector) and **W71** (the example of the
residual of W39 does not close a cycle with two lanes). W71 was corrected after Task 37's review, as its first wording,
mine, said no four-vehicle deadlock was known: the limit itself stands with three other examples, pinned by tests
(four vehicles head-on across two backbone nodes, with no row, so W59 does not exclude it; a row's waiter whose
junction's second place is taken by through traffic; two vehicles on a backbone node waiting for a single-place rack
access held by a third that waits for that node). Davide was told of the correction by notification and has not
objected at the time of writing.

The controller's rulings, each with its cost if wrong:

- Plan amendment: the eleven corrections above. Cost: low, each follows the code.
- Task 33: a count given as anything other than an `int` is kept as given for validation to report. Cost: a user's
  `3.0` count is an error, as X-02 asks.
- Task 34: structurally wrong inputs (a non-text SKU id, a list where a table is expected) are listed as problems.
- Task 35: the plan's "no admissible pair by capacity with radius 0" cannot occur (the estimates multiply to
  `module_count`); the test uses the `N > n` rule. `k_initial` 0 with the warehouse computed fails with S-20. Re-sizing a
  sized configuration keeps every non-None count and `k` (P3-D5), and the warnings name their origin. Cost: a user who
  expects a new sizing after a demand change must clear the counts.
- Task 36: AC-44's "changing `pallet_front` changes no staging coordinate" cannot hold in absolute x; tested as the
  companion words it (the grid does not turn).
- Task 37: the geometry check against the vehicle's length plus its gap is a sentence of the guide (plan 3c Task 49)
  with the distances of SR-01 to SR-04 in the acceptance file, not a validation: `validate` runs before the geometry and
  the network. The soundness test's 1.0 × 1.2 pallet, which G-10 refuses, is replaced by 0.8 × 1.0. Cost if wrong: no
  automatic warning for long vehicles until a later task adds one.
- Task 38 and the final wave: the name-clash pre-check refuses every `corridor:<node id>` a corridor could take (a
  superset); a hand-edited dependent default left with origin `default` in the file's `origins` is recomputed (the
  guide must say to drop the `origins` entry).
- Left as they are, with reason: the loaded speed of a vehicle is `float(v_unloaded) × float(v_loaded / v_unloaded)`
  (exact for the reference scenarios; 1 ulp off for, e.g., 1.2 and 0.8); backbone nodes admit 2 even when
  `node_capacity` is larger (G-36's letter); the package exports none of Task 33's names yet (Task 49).

What the geometry check against the vehicle covers: (a) the distance from each row's junction to its first position
(3.3 m in SR-01) against `vehicle_length + min_gap`, and (b) every rest or make-way target whose last leg is shorter than
that and lies behind a node of capacity 1. It flags the configurations in which plan 1's standard search can rest a
vehicle with its tail on a node or segment a waiter needs (lane stress world 9940095: 1.6 m vehicles on 1.0 m legs); it
does not prevent it at run time. The reference scenarios (length 0) are not affected.

## Left open, and for whom

- **Davide, before plan 3b's Task 44:** SR-03A under `WaitOnly`. With W71 corrected, three or four vehicles on one
  backbone can deadlock with rest moves alone and no row, which W59 does not exclude, and SR-03A has four AB vehicles on
  backbones A and B. Plan 3b's Task 44 gate and plan 3c's Task 47 run SR-03A under `WaitOnly` and expect no failure;
  plan 4's P4-D16 and Task 57 call such a deadlock a defect of F-34 that stops the task. What those tasks do when SR-03A
  deadlocks is his to rule. Neither residual was run under `StandardTrafficPolicy`.
- **The plan 3b session, before Task 40:** its Global Constraint "no module of `plant/` other than `production.py` calls
  `env.rng`" (3b lines 41-42) contradicts plan 3a's `DemandContext.stream` (`demand.py`, `demand.*`) and plan 3b's own
  Task 41 (`builder.py`, `policy.*`); amend it to those three modules. Plan 3b should also list W70 and W71 under "plan
  1 and plan 2 as they now are".
- **Plans 3b and 3c, interfaces this part made different from their text** (none impossible): `PlantCoordinator`
  keeps only the `ShippingOrder` at the issue, so Task 43 (the deviation, T-01) and Task 45 (`Plant.demand_trace`) must
  keep the `Order` privately; the coordinator receives only the demand context; `Plant.config` is the configuration as
  given (the plant was built from `with_defaults()`); the fleets are built without `rules=` and before the coordinator,
  so Task 41 must order them; `names()` of the builder does not know the production lines (Task 40 adds them); the
  trace branch of `build_plant` goes before the callable check (Task 45); the five slot protocols are placeholders with
  `Any` views; `PlantInvariants`' row check ignores vehicle length (the reference scenarios use 0) and costs about
  51 µs per event; plan 3c Task 48's model must call `env.configure_kpis(warmup=...)` before `build_plant`; plan 4's
  generator must read `len(skus)` when `sku_count` is absent; a scenario that changes SR-01's SKU list must also set
  `sku_count` (X-12).
- **Plan 3c, Task 49 (guide):** the vehicle-length sentence above; a hand-edited dependent default needs its `origins`
  entry removed.
- **Next fix round on the plant package:** `validation.py`'s share tables return early after a missing class, hiding an
  out-of-range share beside it (X-11); `network.py` branches no generated network executes (a node asked twice, a
  shared piece, a one-height backbone); no range check on `profile_seed`, nor on `run.seed + replication_count - 1`;
  smaller test and naming points in the review records.
- **Generic follow-ups:** the `TrafficController` protocol's `view` should be read-only (the builder casts); a public
  layout query for "a network is declared" (two private copies); an idle vehicle inside a corridor holds it without
  orientation; `Layout.place` re-resolves the layers each time (a plant of 2,505 nodes builds in 4.3 s).
- **Plan 5 (Studio branch):** P11 still names `stand-<i>`; the code has `stand-L<i>`.

## Processes

Before and after each batch the controller checked for its processes; none was left. Every subagent was given the
worktree's absolute path, the four-worker limit and bounded runs. Scratch files outside the repository remain, since
deleting them was refused by the permission system: `/tmp/sr01`, `/tmp/sr01_calc.py`, `/tmp/t36review`, `/tmp/t37`,
`/tmp/t38`, `/tmp/t38-review`, `/tmp/t39review`, `/tmp/t3a-final`.

## Verified and not verified

Verified on `17043eb6`: the gates above; the sizer's formulas against an independent reading on unpinned
configurations (Task 35's review); the geometry on 2,520 unpinned configurations (Task 36's review); the 171 events of
the chronology recomputed independently (Task 39's review), and its assumptions against the built network and plant
(the final review: one corridor `corridor:W0:0`, 18 backbone nodes of capacity 2, look-ahead margin 0, the vehicle
types and the initial placement); SR-02, SR-03A, SR-03B and SR-04 build and activate. Not verified: any plant run with
moving vehicles beyond the scripted backbone and lane tests (part B makes them possible); the residuals under
`StandardTrafficPolicy`; vehicles of positive length beyond building and activating; the platforms and lanes named under
Gates.
