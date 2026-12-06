# Warehouse plan 4: built-in demand generator and named reference policies — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written on 2026-12-02 from the approved design, the companion and plans 1 to 3. No task is implemented
yet. Amended on 2026-12-06 from the rulings W72 to W76 of the coordinator on Davide's delegation (design §4), noted at the
places they touch: the rack-aisle zones (P4-D16, Tasks 56 to 58), `StayInPlace` out of
the plant's named rest policies (W75, Task 56), and what a slot may read of the configuration (W76, Task 55); amended again
the same evening from W77 and W78: the second half of W72, one active mission per rack aisle, is in force for the reference
mission policies with the oldest open request served first (P4-D18, Tasks 56 to 58).

**Goal:** The plant's built-in demand generator (orders composed from weighted SKU profiles with a concentration per
profile, profiles optionally constructed from the shares of three SKU classes, the share of mono-SKU orders
calibrated, expected and observed summaries, custom composers) and a named reference policy for every plant slot,
chosen through a registry; ending with the reference scenarios SR-01 to SR-04 run with named policies only (design
§11 row 4).

**Architecture:** Five modules are added to `simulatte.intralogistics.plant`: `draws.py` (the draw of each
distribution form of X-20 and P-04's index rule, through the methods of `random.Random`), `profiles.py` (profiles, the
composer of D-22, the summaries of D-30 and the calibration of D-50), `construction.py` (the automatic construction of
D-40) and `generator.py` (the generator, its factory, custom composers and the demand report); and `reference.py`
holds the reference policies, their registry and `plant_controller`. Everything is additive (W2): plan 3 runs with
user generators, traces and test policies whether or not this plan lands, and no test of plans 1 to 3 changes its
expectation.

**Tech Stack:** Python 3.12 to 3.15 and PyPy 3.12, SimPy 4.1, pytest with 99 % branch coverage, uv, ruff, ty; zensical
for the documentation.

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md) W2, W7, W9, W20, §5.4,
§6.4 (last paragraph), §6.5, §8, §9, §11 row 4; the normative companion
[`specs/2026-12-02-plant-warehouse-model.md`](../specs/2026-12-02-plant-warehouse-model.md) §2.2, §2.10, §5 (D-01 to
D-72), §13 (R-02 to R-05), §15, §16 and §17. Read both whole before any task. Formulas are the companion's; this plan
cites them by id and does not restate them.

**Follows:** [plan 3, part C](2026-12-02-warehouse-3c-trace-kpis-failures.md), whose interfaces (and those of parts
[A](2026-12-02-warehouse-3a-configuration-and-builder.md) and [B](2026-12-02-warehouse-3b-rules-and-slots.md), of
plan 1 parts [A](2026-12-02-warehouse-1a-groundwork.md), [B](2026-12-02-warehouse-1b-fleet-layer.md) and
[C](2026-12-02-warehouse-1c-migration.md), and of [plan 2](2026-12-02-warehouse-2-components.md)) are consumed as
named there. **Followed by:** nothing; plan 5 (Studio) does not depend on this plan.

## Global Constraints

- All constraints of plans 1, 2 and 3 hold (plan 1 part A's list and its additions, plan 2's list, plan 3 part A's
  list and parts B and C's additions). Worktree `/Users/davide/Developer/simulatte/.worktrees/warehouse`, branch
  `feature/warehouse`. One conventional commit per task with that task's files only, signed by the host key, ending
  with the session trailer of the session that makes it. Linear history. No merge, tag, version change or push.
- Tasks are numbered 51 to 60, after plan 3's 33 to 50 (plan 5 starts at 61). After every task the full suite passes
  with branch coverage of at least 99 % (`uv run --all-extras pytest`), and `ruff check`, `ruff format --check` and
  `ty check src` are clean.
- Task 51 creates `specs/research/2026-12-02-warehouse-4-acceptance.md` (headings: Result, Changed expectations,
  Demand across interpreters, Reference policies, Scenario runs, SR-03A under WaitOnly, SR-04 measurements, Gates,
  Decisions). Every test of plans 1 to 3 whose expectation changes, and every test deleted, is listed under "Changed
  expectations" (test id, old, new, cause as a task number and a design or companion item). None is expected.
- Additive only (W2): the generator and the policies live in new modules, and every member of an earlier plan they
  need is already there (the list below); no plan 3 test is rewritten to use them. If this plan stopped after any
  task, plans 1 to 3 and 5 would ship unchanged.
- Draws (P4-D1): the modules of this plan draw only with the methods of the `random.Random` streams they are given
  (D-22, D-44, D-45, P4-D2, and P-04's index rule for policies) and re-implement none of them; they call no
  module-level function of `random`, never `env.rng` (streams reach them through `DemandContext.stream` and
  `attach`), and only `construction.py` constructs a `random.Random` (D-44's stream). No float is summed with the
  built-in `sum`: every sum of floats is `math.fsum` (plan 1's Global Constraints, W53). An `ast` test (Task 51)
  checks these modules, and plan 3's check that no module of `plant/` but `production.py` calls `env.rng` keeps
  holding.
- No scenario is special (plan 3, AC-52): no source file of `plant/` contains `SR-0`, a scenario name or a scenario's
  values; the policy names of SR-01 live in the tests and the examples.
- Fresh random seeds of this plan's tests start at 9960000 (plan 3 uses 9950000 onward): 9960000 to 9960039 the
  legality worlds of the suite, 9960200 to 9960399 the SR-03A survey, 9960600 to 9960799 the generator tests,
  9961000 onward the legality benchmark.
- Every rule a task implements is cited by its companion id in the docstring that implements it; every acceptance case
  becomes a test named `test_acNN_<what it checks>`. Simulated times are compared with `pytest.approx(abs=1e-9)`;
  probabilities and shares of the summaries with X-06's absolute and relative tolerance of 1e-12; the mono-SKU
  calibration with `mono_tolerance` (D-52, default 1e-8); counts, ids and orders exactly.
- Generated demand is reproducible for a seed on one interpreter version and platform only (W53, companion D-04). A
  test compares draws with draws only within the interpreter that runs it (the same seed twice, or a method against a
  stream of the same seed); no fixture or test pins a value that depends on the generator's draws across
  interpreters. A digest or a trace that is pinned comes from a run whose demand is fixed (`FixedComposer` with
  constant times) or replayed from a trace; the simulation given a trace keeps equal digests on every supported
  interpreter (design §9).
- Plain prose in code comments, docstrings and documents; nothing about papers, venues, deadlines or people.

## Decisions this plan takes

Copied into the acceptance file by Task 60. P4-D5 deserves the maintainer's ruling; Davide confirmed P4-D8 to P4-D10
(W54, W55), ruled on P4-D1 (W53) and decided P4-D16 (W59) on 2026-12-02. The design records the ones that are
architecture as decisions taken during planning (the W id in brackets); P4-D5, P4-D8 and P4-D9 change what earlier
plans build and were folded into them.

- **P4-D1 (draws with the standard library; companion D-04; W53, ruled by Davide on 2026-12-02).** The generator
  and the construction draw with the methods of `random.Random` that the companion names (`random`, `gammavariate`,
  `binomialvariate`, `randint`, `sample`), and the forms of X-20 with those of P4-D2, from their named streams.
  Simulatte does not re-implement them; a first version of this decision did, and Davide ruled against it. Python
  guarantees only `random()` across versions: `binomialvariate` changed in CPython 3.15 (a zero uniform is rejected),
  `randint` (3.14) and `sample` (3.13) were rewritten, and PyPy 3.12 can differ. The demand generated for a seed is
  therefore reproducible on one interpreter version and platform and is not guaranteed equal between interpreter
  versions or platforms' maths libraries. To give two runs identical demand across interpreters or machines, a demand
  trace recorded on one is replayed on the other; a replayed trace calls no generator. A second trap found while
  writing this plan stays ruled: D-22 gave different compositions on PyPy 3.12.15 than on CPython 3.12.8 to 3.15.2
  for one seed, because CPython 3.12 made the built-in `sum` of floats compensated and PyPy did not. Every sum of
  floats is `math.fsum` (W53's first half). Policy draws use P-04's rule, `index = floor(random() × n)`.
- **P4-D2 (draws of the distribution forms, X-20).** `constant` draws nothing; `exponential(mean)` is
  `rng.expovariate(1 / mean)`; `uniform(min, max)` is `rng.uniform(min, max)`; `triangular(min, mode, max)` is
  `rng.triangular(min, max, mode)` (the standard library's order of arguments); `gamma(shape, scale)` is
  `rng.gammavariate(shape, scale)`. Parameters are converted from `Decimal` with `float()` once, when the sampler is
  made.
- **P4-D3 (the composition's configuration).** Plan 3's `Profiles` (Task 33) holds `ProfileSpec` (a manual or saved
  profile, with its `alpha`), `ConstructionRecord` (D-49) and `CalibrationRecord` (D-54) as data; this plan computes
  them. In automatic
  mode the generator uses only saved profiles (D-49); in simplified mode it requires a calibration whose fingerprint
  matches the current profiles (D-48: an edit requires a new calibration). `prepare_demand(config)` constructs,
  calibrates and reports, and returns the configuration with the computed values marked `computed` (X-10). Nothing is
  constructed or calibrated implicitly at build time.
- **P4-D4 (custom composers, D-60).** A composer is an object passed to `builtin_demand(composer=...)`; its `identity`
  and `version` must equal the configuration's `CustomComposer` record, which supplies its `parameters`. There is no
  global registry of composers. A composer may declare `pallet_shares` as decimal text, which `demand_shares` hands to
  the sizer (S-04).
- **P4-D5 (where the built-in generator's orders are checked; built by plan 3, Task 38).** A generator may declare
  `quantity: int`; the intake then passes it to `check_order(..., Q=quantity)`, so that `q = Q` (D-02) is checked at
  the issue with the other checks, and an order at or after the horizon is dropped unchecked (D-70). The generator
  removes zero quantities (D-60) and passes every other output into the `Order` unchanged, so that a duplicate, an
  unknown SKU, a wrong total or a non-integer quantity is reported by the intake at the issue, naming the generator
  `custom:<identity>@<version>` (AC-29). Only an output that is neither a sequence of pairs nor a mapping is raised
  by the generator itself, when it draws the order, one interarrival before the issue.
- **P4-D6 (calibration details, D-52, D-53).** The two ends of the search interval are evaluated first; an end within
  `mono_tolerance` of the target is accepted (the lower end first). Bisection is on `log sigma`: the midpoint is
  `exp((log lo + log hi) / 2)`; `P(mono)` above the target moves the lower bound up. With `Q = 1` or every active
  profile of one SKU, only a `mono_sku_percentage` equal to 100 (as decimal) is admitted.
- **P4-D7 (classes given in `skus`, D-43).** In automatic mode a SKU record that names a class other than D-43's is a
  configuration error naming both; nothing is reassigned.
- **P4-D8 (when a charged vehicle becomes free; amends F-24; W55; built by plan 3, Task 41).** A vehicle that has
  charged is idle at its station but not free until it has left the station (F-15); its departure raises
  `PLACE_FREED` (plan 1, Task 9), which was not among F-24's triggers of the mission slots. Plan 3's trigger sets of
  the mission slots hold `PLACE_FREED`, and the C set `MISSION_REVOKED` (E-08); the reference slots listen to them.
  Without this, in SR-02 the first pallet of order 1, ready at 605 s, would wait for the next trigger the slot listens
  to (the area assignment of order 2 at 1200 s) although A-1 leaves station A at 814.1 s.
- **P4-D9 (stock charging slots never answer an illegal charge; W54; built by plan 1, Task 11).** `ThresholdThenFull`
  and `EnergyAware` answer only for a vehicle that the view lists as idle or ready and whose level is below `until ×
  capacity`. Before, a full battery under `ThresholdThenFull(threshold=1.0)` and a vehicle whose next mission needs
  more than `until` gave `Charge` decisions that `Fleet.charge` refuses (`level_reached`), and a vehicle queued at a
  full station could be asked to charge again (`vehicle_charging`).
- **P4-D10 (the reference charging policy keeps plan 1's station choice; amends §15; W54).** Companion §15 says
  `ThresholdThenFull` charges at the nearest station with a free place, else at the nearest; plan 1 Task 11 chose the
  nearest station whose energy the level covers, else the nearest, and a full station queues (E-07). This plan keeps
  plan 1's class and amends §15's row to it. The alternative, changing plan 1's choice, would change the stock slot of
  every generic model.
- **P4-D11 (distances).** "Route distance" is a length, whatever the router. `PlantView.distance(origin, destination,
  loaded=)` (plan 3, Task 41) is the shortest length over the plant's network, composed with in-row paths as plan 2
  composes a leg, ignoring vehicles and cached (the network never changes, W16); it serves storage and retrieval.
  `route_length(agv, origin, destination, loaded=)` (plan 3, Task 41) is the length of the route the fleet's router
  gives that vehicle from where it starts; it serves the choice of vehicles. Ties are equality within 1e-9 (X-06's
  geometric tolerance), in metres for distances and in seconds for nominal times.
- **P4-D12 (tie-break indices).** The companion's "smaller index" is, for a vehicle, its position in `fleet.vehicles`;
  for a pallet, its creation ordinal (`PlantView.ordinal`); for a slot or a position, its order in the view's queries;
  for an area, (dock, area). Never the text of an id (`AB-10` comes after `AB-9`).
- **P4-D13 (names; W57).** A registry name is the class name, one name per class, no alias; the routing reference is
  `ShortestDistanceRouter` (the companion's `ShortestDistance`, amended). `plant_controller` takes a name or an object
  per slot and fills no slot it is not given (W7).
- **P4-D14 (one plant per drawing policy).** A policy that draws keeps the stream `attach` gave it; a second `attach`
  raises `RuntimeError`, so that one instance cannot serve two plants and mix their draws.
- **P4-D15 (AC-55 with named policies).** `RandomNearestSlot` draws the side of a vertical, which the derivation of
  Task 39 fixed to the smaller index; the companion states that the side changes no time (Appendix A). The re-run
  compares rack positions by (rack, vertical, level) and everything else exactly. Amended 2026-12-06 (W77, W78): the
  re-run compares with the chronology of SR-01's first order with the aisle rule on that this plan derives by hand
  for the named reference policy (Task 57), not with Task 39's fixture, which has no aisle rule; the side of a vertical
  is handled the same way in that derivation.
- **P4-D16 (the row rule of the reference mission policies; AC-53 and the residual of P3-D1; companion F-34; W59,
  decided by Davide on 2026-12-02).** `ByAppointmentNearestVehicle` and `ByAssignmentNearestVehicle` never assign a
  mission whose staging-side position (a B destination, a C origin) lies in a row another vehicle holds: another
  mission confirmed and not concluded has its staging-side position there, or another vehicle stands on one of the
  row's nodes. At most one active mission is in a row at a time, so no vehicle of these policies waits at a row's
  junction and the residual cycle of P3-D1 is unreachable from them; three vehicles still work in one area at once.
  With every usable row held the policy answers None and is asked again on `MISSION_REVOKED`, `VEHICLE_IDLE` (a
  mission concluded) and `ROW_LEFT` (a vehicle leaving a row), which both mission trigger sets hold; `ROW_LEFT` and
  the hook it is raised from were folded into plan 3, Task 42 and plan 1, Task 9. It is a rule of these policies, not
  of the plant: a user policy may queue vehicles for a row, and a deadlock that follows is a result about that
  policy (plan 3, Task 37 keeps the test). Task 57's survey of SR-03A under `WaitOnly` stays as evidence and is
  expected to record no `RunFailure("deadlock")`; one found is a defect of the rule and goes to the maintainer, not
  an accepted limit. Neither the network nor `WaitOnly` is changed, and no other traffic policy stands in for AC-53.
  Amended 2026-12-06 (W72, W75). Each rack aisle of the plant is one zone of capacity 1 with hold-back, with no corridor over it, and the end aisles of a
  transverse warehouse are two-lane (companion G-38, G-36), built in plan 3b's closing work, so a vehicle of these policies
  does not wait on a node of a rack aisle and the three mechanisms of the aisle deadlocks of SR-03A,
  SR-01 and SR-04 are in the network and not in the policies. W72's second half, that these policies keep at most one active
  mission per rack aisle (a mission whose pick-up or drop-off is a slot of that aisle), was suspended and is now in force
  (W77, P4-D18). A deadlock of SR-03A-D or SR-04 under `WaitOnly` with the named
  policies is a defect of F-34's row rule or of W72's zones, not a limit to record, and W72's fallback applies: the gate is
  not weakened, no further rule is stacked, and work stops with the trace.
- **P4-D17 (no index in reference policies).** Policies scan the view's queries linearly; SR-04 measures the cost
  (§16.4). An index, if one is wanted later, must pass the comparison against the linear version that §16.4 requires.
- **P4-D18 (one active mission per rack aisle and the order of service; W77, W78, decided by the coordinator on
  Davide's delegation on 2026-12-06).** `ByAppointmentNearestVehicle` never assigns a mission whose rack slot (an A
  destination, a B origin) lies in an aisle held for the chosen vehicle: another vehicle is in the aisle (by the node
  its motion goes to, `view.vehicle_aisle`) or another vehicle's confirmed mission has its rack service still to do
  there (an A mission until concluded, a B mission until its pallet is picked up); `view.held_aisles(agv)` and
  `view.aisle_of(position)` give it, as plan 3b built them. The policy is asked again at `AISLE_LEFT` (plan 3b, in
  `MISSIONS_AB_TRIGGERS`). A held aisle is given to the oldest open request whatever its fleet (W78): A storage and B
  retrieval requests form one queue by the request's opening time, ties by request id. An A request opens when its
  pallet is ready on its line (`view.ready_at`); a B request, one per assigned order and SKU of its composition with a
  positive residual, opens when the order is assigned its area (A-10) and stays open until its residual is 0; request
  ids number the requests in the order they open, one counter for both kinds, so the ids of the B requests of one
  order follow its composition order. The within-kind order by appointment does not survive as a key: the queue's
  only keys are the opening time and the id. It agrees with the appointment order wherever production and area
  assignment follow the appointments (the lines produce batches, and `AssignAtRelease` assigns areas, by appointment),
  and where they differ the opening time decides; the
  first request of that queue that can be served is served, and one passed over for the rule keeps its place. Reason:
  serving A first, as plan 3b's test policies do, starves retrieval in a single-aisle plant (B1 of SR-01 waits from
  631.9 to 760.3, about 128 s), which no real warehouse control accepts and which would make the benchmark's baseline
  artificially weak on the staging side. It is a rule of these policies, not of the plant: a user's policy that
  queues vehicles for one aisle meets W71's limit under `WaitOnly`. Measurement and stop condition: Task 57 runs the
  rule with this order of service on the 450 runs of the aisle investigation's families
  (`specs/research/2026-12-02-warehouse-aisle-deadlock.md`) under `WaitOnly`; the rule is kept only if no run
  deadlocks, and otherwise the task stops with the trace for the coordinator (no further rule is stacked).

## Interfaces of plans 1 to 3 that this plan consumes

This plan changes no interface of plans 1 to 3. It fills their extension points: the profile records of plan 3's
`Profiles` (Task 33: `ProfileSpec`, `CalibrationRecord`, `ConstructionRecord`); a generator's optional `quantity` and
a factory's optional `check` (plan 3, Task 38); the `attach` of a drawing slot and the trigger sets of the plant's
slots (plan 3, Task 41); and it uses `PlantView.distance`, `route_length`, `start_node` and `ordinal` (plan 3, Task
41) and plan 1's stock slots with their guards (plan 1, Task 11). Test support gains `FixedComposer`, `SR01_POLICIES`
and `named_controller(config)` (Tasks 54 and 56). The row trigger `ROW_LEFT` and the hook that raises it, which
P4-D16 needs, were folded into plan 3 (Task 42) and plan 1 (Task 9).

## Acceptance cases

The owner of every case of companion §17 is in plan 3, Task 50's table. This plan owns AC-15 (Task 52), AC-27 (Task
53), AC-28, AC-29, AC-31, AC-35, AC-39 and AC-42 (Task 54), AC-53 (Task 57) and AC-54 (Task 58): every case whose
stated outcome needs the built-in generator or a named reference policy. It re-runs AC-14 (Task 56), AC-48 and AC-55
(Task 57) with its generator and named policies as regressions, not as owners.

## Review Focus

1. Sums of floats: a list of floats on which the built-in `sum` gives different results on CPython and PyPy cannot
   reach a draw or a recorded value, because no module of this plan calls `sum` on floats; and no test pins a draw
   across interpreters (W53). Test in Task 51.
2. A custom composer returning `[("S2", 2), ("S1", 0), ("S1", 4)]` (a zero between two entries of one SKU), and one
   returning a quantity `False`: the zero is removed without reordering and the duplicate S1 is then reported by the
   intake; `False` is not a zero and is reported as not an integer (X-02). Test in Task 54.
3. `AssignAtRelease` with a release one unit in the last place after the issue: it answers `Wait(until=release)`,
   which is later than now and is accepted, not `wait_not_later`, and assigns at the release. Test in Task 55.
4. SR-02: the first pallet of order 1 gets its A mission at the instant A-1 leaves station A (814.1 s), through
   `PLACE_FREED`, not at the next unrelated trigger. Test in Task 57.

## Sequence and gates

Tasks run in order. Tasks 52 and 56 are the difficult ones and should go to the most capable implementer; Tasks 51 and
59 are routine. Gates: after Task 54
the generator issues SR-01's five orders through `build_plant`; after Task 56 `benchmarks/plant_policy_safety.py
--worlds 1000 --first 9961000` exits 0; after Task 57 the gate of design §11 row 4 (SR-01 to SR-03 run with named
policies only) and the survey recorded; after Task 58 SR-04 measured; after Task 60 the release gates.

---

### Task 51 — Distribution draws and the draw rules (X-20, R-02, P4-D1, P4-D2)

**Create:** `src/simulatte/intralogistics/plant/draws.py`, `tests/intralogistics/plant/test_draws.py`,
`specs/research/2026-12-02-warehouse-4-acceptance.md`.
**Modify:** `plant/__init__.py`.

**Interfaces (produces):**

```python
# plant/draws.py
def index(rng: random.Random, n: int) -> int: ...  # floor(rng.random() * n), one draw also when n == 1; n >= 1
def sampler(dist: Dist, rng: random.Random) -> Callable[[], float]: ...  # P4-D2, for every form of X-20
```

Rules fixed here. `sampler` maps each form of X-20 to the method of `random.Random` that P4-D2 names, with the
parameters converted once; nothing here re-implements a method of `random.Random` (P4-D1). Draw counts: `index` one
`random()`; `sampler` of `constant` none, of `exponential`, `uniform` and `triangular` one `random()` per value, of
`gamma` what `rng.gammavariate` draws. The `ast` check of the Global Constraints starts here and each later task
extends it to the module it creates.

- [ ] Tests: Review Focus 1: `test_no_builtin_sum_of_floats` (`ast`: no call of `sum` in `draws.py`, and the same
  check extended to each module of this plan as it is created; no module-level `random.<function>` call; no
  `env.rng`; `random.Random(` only in `construction.py`), with beside it the list `[1.0, 1e100, 1.0, -1e100]`, whose
  `math.fsum` is 2.0, written out as the reason; `test_sampler_forms` (a `random.Random` subclass returning scripted
  uniforms: `uniform(2, 4)` at u = 0.25 gives 2.5; `exponential(3600)` at u = 0.5 gives `-log(0.5) × 3600` within
  1e-12 relative; `triangular(0, 1, 4)` at u = 0.1 gives `4 × sqrt(0.025)` and at u = 0.9 gives
  `4 − 4 × sqrt(0.075)`, the inverse of its distribution function, within 1e-12; `constant(5)` draws nothing;
  `gamma(2, 3)` equals `rng.gammavariate(2.0, 3.0)` from the same seed); `test_same_seed_same_draws` (two streams
  of one seed give equal values for every form, in one process); `test_draw_counts` (the counts above, through a
  counting subclass); `ValueError` for `index` with `n < 1`. No test compares a draw with a value recorded on
  another interpreter (W53).
- [ ] Implement; create the acceptance file with its headings.
- [ ] Focused run `uv run --all-extras pytest tests/intralogistics/plant/test_draws.py -q --no-cov -p
  no:cacheprovider`, full suite.
- [ ] Commit `feat(plant): draws of the distribution forms through the standard library`.

**Acceptance:** every form of X-20 draws through the method P4-D2 names, and the `ast` check is in place for Tasks 52
to 54.

### Task 52 — Profiles, composer, summaries and mono-SKU calibration (D-20 to D-23, D-30 to D-33, D-50 to D-54)

**Create:** `src/simulatte/intralogistics/plant/profiles.py`, `tests/intralogistics/plant/test_profiles.py`,
`tests/intralogistics/plant/test_calibration.py`.
**Modify:** `plant/__init__.py`.

**Interfaces (produces):**

```python
# consumed: ProfileSpec, CalibrationRecord and Profiles.profiles and .calibration (plan 3, Task 33); this task
# computes the calibration record, whose fingerprint is "sha256:" over Q and each profile's skus, weights and
# probability

# plant/profiles.py
@dataclass(frozen=True)
class Profile:  # D-20 in floats
    index: int  # z, from 1
    id: str
    skus: tuple[str, ...]
    p: tuple[float, ...]
    w: float
    alpha: float

    @classmethod
    def from_spec(cls, spec: ProfileSpec, index: int) -> Profile: ...  # p_zi = weight / fsum(weights)


class ProfileComposer:  # D-21, D-22
    def __init__(self, profiles: Sequence[Profile], Q: int) -> None: ...
    def compose(self, rng: random.Random) -> tuple[int, tuple[tuple[str, int], ...]]: ...  # (z, composition)


@dataclass(frozen=True)
class SkuSummary:
    sku: str
    sku_class: str | None
    share: float
    presence: float
    mean_when_present: float | None  # None: undefined (D-32)
    count: int | None  # observed: orders containing the SKU; None for expected values


@dataclass(frozen=True)
class Summary:  # D-31, expected or observed
    skus: tuple[SkuSummary, ...]  # in master order
    mono_share: float
    class_shares: Mapping[str, float]  # "A", "B", "C" for the classes present
    orders: int | None  # observed: the number of orders summarised
    notices: tuple[Problem, ...]  # D-32


def expected_summary(
    profiles: Sequence[Profile], Q: int, skus: Sequence[SkuRecord], classes: Mapping[str, str] | None = None
) -> Summary: ...  # D-30, D-32
def observed_summary(
    orders: Iterable[Order], skus: Sequence[SkuRecord], classes: Mapping[str, str] | None = None
) -> Summary: ...  # D-31, D-32
def exact_shares(specs: Sequence[ProfileSpec]) -> dict[str, Fraction]: ...  # D-33, from decimal text
def mono_probability(profiles: Sequence[Profile], Q: int) -> float: ...  # D-30
def bases(
    profiles: Sequence[Profile], shares: Mapping[str, float], *, base_alpha_min: float, base_alpha_max: float
) -> tuple[float, ...]: ...  # D-51
def calibrate(specs: Sequence[ProfileSpec], Q: int, settings: Profiles) -> CalibrationRecord:
    ...
    # D-50 to D-54; ConfigError with one Problem (rule D-52, D-53 or D-54) when the target is not reachable or the
    # search does not converge; advanced mode records the expected share and no search
```

Rules fixed here. The composer, per order, in this order (D-22): `u = rng.random()`; the prefix sums `c_z =
math.fsum(w_1 … w_z)` are computed once; z is the first index with `u < c_z`, else the last profile with `w_z > 0`.
A profile of one SKU returns `Q` pallets of it with no further draw. Otherwise, for each SKU i of `S_z` in order,
`a_i = alpha_z * p_zi`, `G_i = rng.gammavariate(a_i + 1.0, 1.0)`, then `U_i = 1.0 - rng.random()`, and
`g_i = log(G_i) + log(U_i) / a_i`; with `M = max(g)`, `theta_i = exp(g_i - M) / math.fsum(exp(g_j - M) for j)`.
Then `n = Q`, `m = 1.0`, and for each SKU except the last while `n > 0`: `p = min(1.0, max(0.0, theta_i / m))` when
`m > 0.0`, else `0.0`; `x_i = rng.binomialvariate(n, p)`; `n -= x_i`; `m -= theta_i`; the last SKU gets `n`.
Zero quantities are removed without reordering. The ratio `(x)_[Q] / (alpha)_[Q]` of D-30 is the product over
`j = 0 … Q − 1` of `(x + j) / (alpha + j)` in increasing `j`; `p_zs = 0` gives presence 0 and `p_zs = 1` presence 1
and mono 1 exactly, without the product. Calibration follows D-51, D-52 and P4-D6; `sigma` and
`alpha_z = sigma × b_z` are stored as the decimal text of their float `repr` (S-02); D-53 keeps `alpha_z = b_z`.
`exact_shares` normalises each profile's weights and the probabilities as `Fraction`s of their decimal text and sums
`w_z × p_zs` exactly; a class's share is the sum of its SKUs' (D-30).

- [ ] Tests (`test_profiles.py`), the closed-form checks: `test_uniform_profile_in_closed_form` (one profile of two
  SKUs with weights (1, 1) and `alpha` 2, so that theta is uniform: with `Q` 6, presence 6/7 for each SKU, mono 2/7,
  mean when present 7/2, each within 1e-12 absolute and relative, X-06); `test_one_pallet_and_singletons_are_mono`
  (`Q` 1, and a mixture of singleton profiles: `mono_probability == 1.0` exactly, D-53);
  `test_zero_and_one_weights_exactly` (presence 0.0 and 1.0 by `==`); `test_mono_decreases_between_its_limits` (D-52:
  for sigma = 10^k, k = −6 … 6, `P(mono)` strictly decreases and lies strictly between `Σ_z w_z Σ_i p_zi^Q` and 1);
  `test_d33_shares_are_exact` (profiles `P1` with probability 0.6, SKUs (S1, S2), weights (2, 1) and `P2` with 0.4,
  (S2, S3, S4), (1, 1, 2): shares S1 2/5, S2 3/10, S3 1/10, S4 1/5 as `Fraction`s, and `DemandSummary.from_config`
  with them and production times S1 5 s, the others 7 s gives `t_prod == Fraction(31, 5)`);
  `test_the_composer_matches_its_summaries` (declared before the run: 20,000 orders from seed 9960600 for `Q` 6 and
  33, three profiles with probabilities 0.5, 0.3, 0.2, supports (1, 2, 3, 4), (2, 5), (6, 7, 8), weights (0.4, 0.3,
  0.2, 0.1), (1, 1), (0.6, 0.3, 0.1) and `alpha` 0.05, 3, 40; each SKU's observed pallet share and presence and the
  observed mono share within five standard errors of `expected_summary`, the standard error estimated from the
  sample; the seed is fixed, so the test is deterministic on the interpreter that runs it, and its tolerances hold
  on any); compositions keep support order and hold no zero; a
  profile of one SKU draws once per order; `ProfileComposer` with `u` above the total takes the last active profile.
- [ ] Tests (`test_calibration.py`): `test_a_two_sku_profile_calibrates_to_alpha_one` (one profile (1, 1), `Q` 2,
  target 75 %: `|P(mono) − 0.75| <= 1e-8`, `alpha` within 1e-6 of 1 (`sigma` 10/3 with `b` 0.3), 25 bisection steps
  recorded, `fingerprint` set); AC-15: `test_ac15_unreachable_and_degenerate_targets` ((a) `Q` 1, simplified, target
  45: `ConfigError` with rule D-53 naming the target and the interval [1, 1]; (b) `Q` 1, target 100: accepted, no
  iteration, every `alpha_z == b_z`; (c) one profile (1, 1), `Q` 6, target 3: `ConfigError` with rule D-52 naming the
  target 0.03, the theoretical interval (0.03125, 1), the search interval [1e-6, 1e6] and its end values 0.99999965750
  and 0.03125156251 to ten digits; the configuration unchanged in each case); `max_iterations_alpha` 3 on the
  two-SKU case fails with rule D-54 and the three steps; an end within tolerance is accepted without bisection;
  advanced mode records `expected_mono` and no `sigma`; the bases of D-51 for three profiles ranked by popularity,
  ties by index, and `b = base_alpha_min` for one profile.
- [ ] Implement; extend Task 51's `ast` check to `profiles.py`.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): demand profiles, their composer and summaries, and the mono-SKU calibration`.

### Task 53 — Automatic construction of profiles (D-40 to D-49, P4-D7)

**Create:** `src/simulatte/intralogistics/plant/construction.py`, `tests/intralogistics/plant/test_construction.py`.
**Modify:** `plant/__init__.py`.

**Interfaces (produces):**

```python
# consumed: ConstructionRecord and Profiles.construction (plan 3, Task 33); this task computes the record

# plant/construction.py
def class_counts(sku_count: int, code_shares: Mapping[str, Exact]) -> dict[str, int]: ...  # D-40
def target_shares(
    skus: Sequence[str], counts: Mapping[str, int], pallet_shares: Mapping[str, Exact], class_share_ratio: Exact
) -> dict[str, Fraction]: ...  # D-42, D-43


@dataclass(frozen=True)
class Construction:
    profiles: tuple[ProfileSpec, ...]  # "P1" … "PZ", supports in master order, alpha None
    record: ConstructionRecord
    ranking: tuple[tuple[str, str, Fraction], ...]  # (SKU, class, target share) by decreasing share (D-47)
    notices: tuple[Problem, ...]  # D-47 overlaps and D-32 inactive SKUs; never errors


def construct_profiles(config: PlantConfig) -> Construction:
    ...
    # D-40 to D-46; ConfigError with every problem it can list before any draw (D-41, D-43, D-44's precondition),
    # or with the one failure of a draw (D-44 attempts, D-45 numerical zero)
```

Rules fixed here. Class counts and targets in exact fractions (D-40, D-42); classes and ranks by master order (D-43,
P4-D7). The stream is `random.Random(derive_seed(profile_seed, "demand.profiles"))`, kept across attempts (D-44). Per
attempt, for each active SKU in master order: its degree is `rng.randint(min, max)`, with no draw when `min == max`;
its profiles are `rng.sample(range(1, profile_count + 1), degree)`. An attempt that leaves a profile empty is
discarded; after `max_profile_attempts` discarded attempts the construction fails, naming the attempts. Then (D-45),
for each active SKU in master order, its float target `p_i` is split over its profiles in increasing index by the
draws `rng.gammavariate(share_split_concentration, 1.0)` normalised with `math.fsum` (no draw for one profile);
`J_zi = p_i × a_zi`, `w_z = math.fsum` over the profile's SKUs in master order, `p_zi = J_zi / w_z`; a draw, a
`J_zi` or a `w_z` that is zero or not finite fails the construction naming the SKU and the profile. Weights and
probabilities are saved as the decimal text of the floats (`repr`, S-02). Notices are D-47's and D-32's.

- [ ] Tests: AC-27: `test_ac27_class_counts_and_their_failures` (7 SKUs with code shares 0.2, 0.3, 0.5 give A 1, B 2,
  C 4, with pallet shares 0.5, 0.3, 0.2 and ratio 2 the targets A 1/2; B 1/5, 1/10; C 1/15, 1/18, 2/45, 1/30 and no
  notice; 3 SKUs with code shares 0.1, 0.3, 0.6 and pallet shares 0.2, 0.3, 0.5: `ConfigError` with rule D-41 naming
  class A, its code share 0.1 and pallet share 0.2 and the counts A 0, B 1, C 2, nothing moved; 7 SKUs with pallet
  shares 0.2, 0.5, 0.3: exactly one notice, A–B (A's minimum 1/5 is not greater than B's maximum 1/3), and the
  construction succeeds). Further: D-40's ties in the order A, B, C; D-42 with ratio 1 gives equal shares; a class of
  pallet share 0 keeps its SKUs inactive, in no support, with a D-32 notice; P4-D7's conflict; D-44's precondition
  (no active SKU; `active × max < profile_count`) listed before any draw; a run of attempts exhausted with
  `max_profile_attempts` 1 naming one attempt (the test searches seeds from 9960610 upward, at most 100, for one that
  exhausts the attempt, so that no seed is tied to one interpreter's draws); D-45's numerical zero with
  `share_split_concentration` 0.001 (a seed found likewise, from 9960650); `min == max` draws no `randint`
  (a counting `random.Random` subclass); every support in master order without duplicates; Σ_z `w_z × p_zi` equals
  `p_i` within 1e-12; the ranking and the notices of D-47.
- [ ] Implement; extend the `ast` check to `construction.py`.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): automatic construction of demand profiles from three SKU classes`.

### Task 54 — The built-in generator, custom composers and the demand report (D-01 to D-13, D-31, D-48, D-60)

Rules implemented: D-01 to D-04, D-10 to D-13, D-31 to D-33, D-48, D-49, D-60, D-70; decisions P4-D3 to P4-D5.

**Create:** `src/simulatte/intralogistics/plant/generator.py`, `tests/intralogistics/plant/test_generator.py`,
`tests/intralogistics/plant/test_demand_report.py`.
**Modify:** `plant/__init__.py`, `tests/intralogistics/plant/support.py` (`FixedComposer`, the composer of the
`CustomComposer` records that plan 3's `sr01_config()` and `sr04_config()` carry: identity `"fixed"`, version `"1"`).

**Interfaces (produces):**

```python
# plant/generator.py
class Composer(Protocol):  # D-60
    identity: str
    version: str

    def compose(
        self,
        *,
        skus: tuple[str, ...],
        Q: int,
        sequence: int,
        issue: float,
        parameters: Mapping[str, Any],
        rng: random.Random,
    ) -> Sequence[tuple[str, int]] | Mapping[str, int]: ...

    # optional: pallet_shares: Mapping[str, str]   decimal text by SKU, for the sizer (S-04)


@dataclass(frozen=True)
class ShareDeviation:  # D-48
    key: str  # a SKU id or "class:A"
    target: Fraction
    current: Fraction
    deviation: Fraction
    lost: bool  # target > 0 and current == 0: a warning


@dataclass(frozen=True)
class DemandReport:  # D-31, D-47, D-48, D-54
    expected: Summary
    ranking: tuple[tuple[str, str | None, float], ...]  # (SKU, class, expected share), decreasing
    notices: tuple[Problem, ...]
    warnings: tuple[Problem, ...]
    deviations: tuple[ShareDeviation, ...]  # empty without a construction record
    construction: ConstructionRecord | None
    calibration: CalibrationRecord | None

    def versus(self, observed: Summary) -> tuple[dict[str, Any], ...]:
        ...
        # one row per SKU, per class and for the mono share: expected and observed side by side

    def to_dict(self) -> dict[str, Any]: ...


@dataclass(frozen=True)
class PreparedDemand:
    config: PlantConfig
    report: DemandReport


def prepare_demand(config: PlantConfig, *, composer: Composer | None = None) -> PreparedDemand: ...
def demand_shares(config: PlantConfig, *, composer: Composer | None = None) -> dict[str, Fraction] | None: ...


class BuiltinGenerator:  # a DemandGenerator (plan 3 Task 38)
    name: str  # "profiles" or "custom:<identity>@<version>"
    quantity: int  # Q: plan 3's optional member, read by its intake (P4-D5)

    def next_order(self) -> Order: ...  # never None: the intake stops at the horizon


class BuiltinDemand:  # a DemandFactory
    def __init__(self, *, composer: Composer | None = None) -> None: ...
    def check(self, config: PlantConfig) -> None:
        ...  # plan 3's optional member; ConfigError listing
        # every problem

    def __call__(self, context: DemandContext) -> BuiltinGenerator: ...


def builtin_demand(*, composer: Composer | None = None) -> BuiltinDemand: ...
```

Rules fixed here. Three components on three streams of `DemandContext.stream` (D-04, R-02): `interarrival`
(`issue_n = issue_(n−1) + Δ_n`, `issue_0 = 0`, D-10), `composition` (the `ProfileComposer` or the composer), and
`lead_time` and `deviation` (D-11); per order the four are drawn in that order, each from its own stream, so that
replacing the composer changes no other draw. `deadline = appointment + loading_time_allowance`. The order's `profile`
is z, or None with a composer. A composer's output: a mapping is read in its order, a sequence as pairs; entries
whose quantity is the integer 0 (`type(q) is int`) are removed without reordering; everything else goes into the
`Order` unchanged (P4-D5); any other output raises `DemandError(name, sequence, repr(output), "a sequence of (SKU,
quantity) pairs or a mapping")`. `check` (called by `build_plant` before anything is built): a composition is present
(P3-D6); `Profiles`: every profile has an `alpha`, automatic mode has a construction record (D-49), simplified mode
a calibration whose fingerprint matches (D-48), and no composer is given; `CustomComposer`: a composer is given and
its identity and version equal the record's. A new generator per call (D-03). `prepare_demand`: for `Profiles`,
constructs when automatic and unsaved (Task 53), calibrates (Task 52), computes the expected summary, ranking,
notices, and deviations from the construction's targets with a warning for each `lost` share (D-48); nothing is
rebalanced; the returned configuration records profiles, construction and calibration with origin `computed`. For a
composer it returns the configuration unchanged and a report whose expected summary is empty with a notice (D-32: only
observed absence is reported). `demand_shares` is `exact_shares` of the saved profiles (D-33), or the composer's
declared shares normalised exactly, or None. Plan 3's intake passes `getattr(generator, "quantity", None)` as `Q`
(plan 3, Task 38).

- [ ] Tests (`test_generator.py`): AC-42: `test_ac42_sr01_demand_from_the_builtin_generator` (SR-01 with
  `builtin_demand(composer=FixedComposer())` and `idle_controller()`: `order.issued` at 600, 1200, 1800, 2400, 3000
  and none at 3600; appointments 1800 to 4200 and deadlines 2400 to 4800 by 600; releases equal to the issues; the
  trace holds 5 orders and 30 pallets, 20 S1 and 10 S2; the orders with their deadline in [0, 3600) are 1 and 2; then
  `size` on `DemandSummary.from_config(config, pallet_shares=demand_shares(config, composer=FixedComposer()))` gives
  Task 35's SR-01 values, `k_reference` 484 and `k` 1200). AC-35: `test_ac35_arrivals_start_after_the_first_gap`
  (SR-01 with interarrival constant 5, warm-up 12, `k` 600: issues at 5, 10, 15, 20, … (none at 0; 15, not 17, after
  the warm-up), order 1's `order.released` and first `batch.assigned` at 605). AC-29:
  `test_ac29_custom_composer_outputs` (interarrival exponential(600) and lead uniform(1200, 1800) so that time draws
  exist; a composer returning duplicates, one an unknown SKU, one a total of 5: each run ends with `DemandError`
  naming `custom:<identity>@1`, order 1, the output and the constraint, with no `run.failed`; one returning [(S2, 2),
  (S1, 4)]: its orders keep S2 before S1 and S2's batch is assigned first; issue, appointment and deviation of every
  order equal those of the same seed with `FixedComposer`). Review Focus 2. AC-39:
  `test_ac39_construction_is_reproducible` (12 SKUs `"1"` to `"12"`, code shares 0.25, 0.25, 0.5, pallet shares
  0.5, 0.3, 0.2, `profile_count` 5, `min = max = 2`, seed 9960701: two constructions give equal records, supports
  and attempts; in every support `"10"` follows `"9"`; no duplicate; 200 orders keep support order with zeros
  removed; three replications on seeds 9960702 to 9960704 use the saved profiles, with `construct_profiles` patched
  to raise during them). AC-31:
  `test_ac31_constructed_shares_replications_and_an_edit` (12 SKUs, code shares 0.2, 0.3, 0.5, pallet shares 0.5,
  0.3, 0.2, `profile_count` 4, degrees 1 to 2, seed 9960710, simplified 45 %, `Q` 6: class shares of the prepared
  profiles equal 0.5, 0.3, 0.2 within 1e-12; three replications use identical profiles; one weight edited by
  `config.replace`: `check` refuses the stale calibration (rule D-48), `prepare_demand` recalibrates, the report
  shows each SKU's and class's deviation, the other weights and every probability are unchanged). `check`'s refusals
  each listed; `quantity` checked by the intake (a composer whose total is 5 under `Q` 6 with plan 3's `check_order`);
  a generator per replication; the draw counts of the four `demand.*` streams in debug mode equal for two different
  controllers (R-02). `test_same_seed_same_orders` (two runs of one configuration and seed in one process issue equal
  orders); `test_components_draw_from_distinct_streams` (a recording `DemandContext` shows that interarrival times
  draw only from `demand.interarrival`, compositions only from `demand.composition`, lead times and deviations only
  from `demand.lead_time` and `demand.deviation`). No test pins the generated orders across interpreters (W53).
- [ ] Tests (`test_demand_report.py`): AC-28: `test_ac28_zero_and_absent_skus` (manual profiles in advanced mode,
  every `alpha` 1: a singleton {S1} with probability 0.5, {S2, S3} with 0.5 and weights (1, 1e-9), a profile {S0}
  with probability 0; S4 in no profile;
  classes given: S0 and S4 have share and presence 0, mean when present None and a D-32 notice; S3 keeps its positive
  expected values; a five-order trace from a pinned seed in which S3 never appears gives S3 an observed count 0 and an
  observed mean None; every class unchanged); `versus` rows for SKUs, classes and the mono share; `to_dict` is
  JSON-serialisable; a report for a composer carries only observed values.
- [ ] Implement; extend the `ast` check to `generator.py`.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): the built-in demand generator, custom composers and the demand report`.

**Acceptance (gate):** SR-01 built with `builtin_demand` issues its five orders.

### Task 55 — Reference policies for area assignment, storage and retrieval (§15, A-10, A-11, F-22, F-24)

Decisions applied: P4-D11, P4-D12, P4-D14.

Amended 2026-12-06 (W76): a slot, `AssignAtRelease` included, may read the demand's laws from the configuration (`view.config`),
the deviation law of truck arrivals among them, and never a realisation before its event: no drawn deviation before the
truck's arrival, no future order, no trace, no random stream of the demand (companion D-72, F-22). No policy of this plan
needs the deviation law; the rule says what a policy of a user may do.

**Create:** `src/simulatte/intralogistics/plant/reference.py`,
`tests/intralogistics/plant/test_reference_helpers.py`.
**Modify:** `plant/__init__.py`.

**Interfaces (produces):**

```python
# consumed: PlantView.distance, route_length, start_node and ordinal (plan 3, Task 41)

# plant/reference.py
class AssignAtRelease:                     # area assignment; listens AREA_ASSIGNMENT_TRIGGERS
    def decide(self, view: PlantView) -> AssignArea | Wait | None: ...
class RandomFreeSlot:                      # storage; draws from policy.storage
    def attach(self, rng: random.Random) -> None: ...
    def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]: ...
class RandomNearestSlot: ...               # storage; same members
class RandomPallet:                        # retrieval; draws from policy.retrieval
    def attach(self, rng: random.Random) -> None: ...
    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]: ...
class FifoPallet: ...; class NearestPallet: ...; class FarthestPallet: ...   # retrieval; draw nothing
```

Rules fixed here, each with its stream and what asks it again. Distances and ties follow P4-D11. A drawing policy
asked before `attach`, or attached twice, raises `RuntimeError` (P4-D14).

- `AssignAtRelease`, no draw: eligible orders (`view.eligible()`) by (appointment, sequence); the first whose
  `release <= now` gets the first of `view.free_areas()`; with no releasable order and a free area,
  `Wait(until=min release)`; otherwise None. Legal: an eligible order and a free area (A-01, A-11); the wait is later
  than now. Asked again on an order issued, an area freed, its timer.
- `RandomFreeSlot`, stream `policy.storage`: `free_slots()` in the view's order, one `index` draw when not empty; it
  answers one slot or (). Legal: the view's free, unreserved slots (K-06), validated again by `view.storage`.
- `RandomNearestSlot`, stream `policy.storage`: the nominal time of a slot is `distance(stand position, slot,
  loaded=True) / v_loaded_A + level_height / v_lift_loaded_A` (§15); the slots within 1e-9 s of the least, in the
  view's order, and one `index` draw among them. Legal as above.
- `RandomPallet`, stream `policy.retrieval`: `stock(sku)` in the view's order, one `index` draw when not empty. Legal:
  the view's available pallets (C-03, F-08), validated again by `view.retrieval`.
- `FifoPallet`, no draw: the least (`entered_at`, `ordinal`) of `stock(sku)`.
- `NearestPallet` and `FarthestPallet`, no draw: the destination is `view.drop_position(order)` (A-31); the least or
  greatest `distance(pallet position, destination, loaded=True)`, ties within 1e-9 m by `ordinal`; () when the
  destination is None.

The helpers are asked only by a missions slot. Each answers one element or none, so that an answer costs at most one
draw and draws equal answers; the reference missions slot asks a helper only once it has a free vehicle (Task 56), so
that no draw is spent on a request it cannot serve.

- [ ] Tests: on SR-01 with plan 3's `test_controller(config, area_assignment=AssignAtRelease())`: `AssignAtRelease`
  assigns order 1 at 600 to `area-0.0` and order 2 at 1200 to `area-0.1`, answers None for order 3 at 1800 with both
  areas held and assigns it at the `AREA_FREED` of `area-0.0`; with `k` 600 it answers `Wait(until=1200)` at 600 and
  assigns at 1200;
  Review Focus 3 (`test_a_release_one_ulp_after_the_issue_is_waited_for`, release `math.nextafter(issue, inf)`).
  `RandomNearestSlot` on SR-01's rack: the first answer is one of the two level-0 slots of `W0:0`, chosen by the
  first `index` draw of `env.rng("policy.storage")` computed in the test; the next is the other one; then the two of
  `W0:1` (0.9 s farther, while level 1 of `W0:0` is 3.4 s); one candidate still costs one draw; `RandomFreeSlot`
  uniform over 24 slots from its stream. `FifoPallet` by entry time, two pallets entered at one instant by ordinal;
  `NearestPallet` and `FarthestPallet` on SR-03A's two racks (distances computed in the test from the network's
  lengths), None destination gives (); `RandomPallet` from `policy.retrieval`; a drawing policy not attached or
  attached twice raises. `PlantInvariants` in every run.
- [ ] Implement; extend the `ast` check to `reference.py`.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): reference policies for area assignment, storage and retrieval`.

### Task 56 — Reference mission policies, the registry, `plant_controller` and their legality (§15, F-08 to E-09)

Rules and decisions applied: §15, F-08 to F-11, F-13 to F-16, F-24, F-34, E-04 to E-09, W7, W59, P4-D8 to P4-D10,
P4-D13, P4-D16, P4-D18 (W77, W78).

**Create:** `tests/intralogistics/plant/test_reference_missions.py`, `tests/intralogistics/plant/test_registry.py`,
`tests/intralogistics/plant/test_policy_legality.py`, `tests/intralogistics/plant/plant_named_model.py`,
`benchmarks/plant_policy_safety.py`.
**Modify:** `plant/reference.py`, `plant/__init__.py`, `tests/intralogistics/plant/support.py` (`SR01_POLICIES`,
`named_controller`), `CLAUDE.md` (the `benchmarks/` line).

**Interfaces (produces):**

```python
# plant/reference.py
class ByAppointmentNearestVehicle:  # missions A and B; listens MISSIONS_AB_TRIGGERS (with PLACE_FREED,
    #   MISSION_REVOKED, VEHICLE_IDLE, ROW_LEFT and AISLE_LEFT); W77's aisle rule with W78's order (P4-D18)
    def decide(self, view: PlantView) -> Assign | None: ...


class ByAssignmentNearestVehicle:  # missions C; listens MISSIONS_C_TRIGGERS (with PLACE_FREED,
    #   MISSION_REVOKED, VEHICLE_IDLE and ROW_LEFT)
    def decide(self, view: PlantView) -> Assign | None: ...


def row_held(view: PlantView, position: Position, agv: AGV) -> bool:
    ...
    # F-34: position's staging row is held for agv: another mission, confirmed and not concluded, has its
    # staging-side position in the row, or a vehicle other than agv is on one of the row's lane nodes; False for a
    # position that is not a staging position. Computed from the view (missions, queues, vehicle nodes, the area's
    # lanes); plans 1 to 3 gain no interface for it


REFERENCE_POLICIES: Mapping[str, Mapping[str, type]]  # slot name -> policy name -> class; read-only


def policy(slot: str, name: str, /, **params: Any) -> object:
    ...
    # KeyError listing the slot's names; a name of another slot is named with its slot


def plant_controller(
    *,
    area_assignment: str | object | None = None,
    storage: str | object | None = None,
    retrieval: str | object | None = None,
    missions_ab: str | object | None = None,
    missions_c: str | object | None = None,
    rest: str | object | None = None,
    charging: str | object | None = None,
    traffic: str | object | None = None,
    routing: str | object | None = None,
    uses_helpers: bool = True,
) -> PlantController:
    ...
    # a name is looked up for its slot and instantiated without parameters; an object is used as given (a user
    # policy, or a reference policy built with policy(...) and parameters); a reference class given for another slot
    # raises TypeError naming its slot; a reference missions slot with uses_helpers=False raises ValueError;
    # a slot not given stays empty and build_plant's preflight lists it (W7)
```

The registry, by slot (names are class names, P4-D13): `area_assignment`: `AssignAtRelease`; `storage`:
`RandomFreeSlot`, `RandomNearestSlot`; `retrieval`: `RandomPallet`, `FifoPallet`, `NearestPallet`, `FarthestPallet`;
`missions_ab`: `ByAppointmentNearestVehicle`; `missions_c`: `ByAssignmentNearestVehicle`; `rest`: `NearestParking`
(amended 2026-12-06, W75: `StayInPlace` is not among the plant's named rest policies, below); `charging`: `ThresholdThenFull`, `EnergyAware`; `traffic`: `WaitOnly`,
`StandardTrafficPolicy`;
`routing`: `ShortestDistanceRouter`, `FastestRouter`, `CongestionAwareRouter`.

Rules fixed here. A free vehicle is one of `view.free_vehicles(fleet)` (§15); its distance to a pallet is
`route_length(agv, view.start_node(agv, pick_up=pallet position), pallet position, loaded=False)` (the node where a
vehicle on a rest move would start the mission, W69); the nearest is the least (distance, vehicle
index), ties within 1e-9 m (P4-D11, P4-D12); a vehicle at infinite distance is not a candidate.

- `ByAppointmentNearestVehicle` (the order of requests in this sentence is replaced by W78's single queue, see the
  amendment below): requests in this order: the A requests, `view.ready_pallets()` without an exit
  reservation, in the view's order; then the B requests, for each assigned and uncompleted order by (appointment,
  sequence) whose `drop_position` is not None, each SKU of its composition in order with `residual > 0`. For the first
  request that can be served: the fleet is `view.fleet_of("A")` or `("B")`; with no free vehicle, the next request;
  for A, the nearest free vehicle to the pallet, then `view.storage(pallet)`, and with no slot the next request; for
  B, `view.retrieval(order, sku)`, with no pallet the next request, then the nearest free vehicle to its first pallet.
  The answer is `Assign(pallet, slot or drop_position, agv)`, one per call, with no `after` (no queues); else None.
  A B request whose `drop_position` is held for the chosen vehicle (`row_held`, F-34) cannot be served, and the
  policy passes to the next request without asking retrieval; the same under shared management, where an A request
  may then go to another AB vehicle. Amended 2026-12-06 (W77, W78, P4-D18): an A request takes the storage slot's
  first slot outside the aisles held for the chosen vehicle and a B request the retrieval slot's first pallet outside
  them; a request the aisle rule alone leaves unserved is passed over; and the A and B requests are taken in one queue
  by their opening time, ties by request id, instead of A before B.
- `ByAssignmentNearestVehicle`: orders whose truck is at its dock, by assignment sequence; for the first with a pallet
  in `view.pick_pallets(order)` (decreasing row) and a `truck_position`: its first pallet and the nearest free C
  vehicle, restricted under dedicated management to the truck's dedicated vehicle when it has one and otherwise to
  vehicles dedicated to no truck (F-03); a pallet whose position is held for that vehicle (`row_held`, F-34) is
  skipped for the next pallet of `pick_pallets(order)`; `Assign(pallet, truck_position, agv)`; else None.
- `ThresholdThenFull` and `EnergyAware` are plan 1's, with its guards (plan 1, Task 11, P4-D9) and station choice
  (P4-D10).

The legality argument, recorded under Reference policies with the test that checks each line: an A answer names a free
vehicle of the right fleet (F-02, F-15), a pallet on a stand without exit reservation (C-03), a slot validated by the
storage helper (K-06) and finite routes (the network is strongly connected, plan 3 Task 37); a B answer names an
assigned order with residual (C-04), the position A-31 allows (also for a queued mission: there is none), an available
pallet validated by the retrieval helper, and a row path that the column rules keep free (A-21: the columns before the
open one are unused); a C answer names an order whose truck is at the dock, a pallet of its pick column without exit
reservation (A-33), its truck's first free position (T-04) and a row path that A-33 keeps free (the columns nearer the
truck are picked), and respects dedication (F-03); no B or C answer names a position in a row held for its vehicle
(F-34), so no vehicle of these policies waits for a row; `AssignAtRelease` names an eligible order and a free area
(A-11) and waits only to a later instant; `NearestParking` sends a vehicle to an area with an available place counting
reservations (F-16), and in a valid plant never falls back, because each fleet's parking capacity is at least its
number of vehicles (G-35, X-12); the charging guards above (E-05); `WaitOnly` and the routers take no barrier
decision. `StayInPlace` is plan 1's stock rest slot. Amended 2026-12-06 (W75): it is not in the plant's registry and is not
among its named rest policies in 0.19.0, so that a benchmark's list of reference policies does not carry one that fails by
construction; the generic slot stays in the library and a user may pass it as an object. The reason, as the review of stage 4 gave it for the warning
this plan first put on its row: in a plant almost every node near the work is a service
node, so `StayInPlace` rests vehicles on the nearest backbone or access node, which `WaitOnly` never clears, and the
lane stress shows what follows (rows held for long by vehicles at rest, review of stage 4, M3). The registry's table has no row for it and
the guide's "Reference policies" says why a user's `StayInPlace` fails in a plant; no example of this plan uses it, the
legality test and the benchmark of this task draw rest policies from the registry only and count failures by rest policy. W68 moves no result here: the stock rest slots decide once, when a vehicle ends a
mission or a charge, and keep a vehicle that must move and has no way out only until another vehicle releases what
blocks it or a place is freed, with no timer; `NearestParking` in a valid plant never keeps one (see above).
Re-asking: every way in which a request becomes servable raises a trigger the slot listens to: a pallet
ready (`PALLET_READY`), a slot freed (`POSITION_FREED`), a pallet stored (`PALLET_STORED`), an area assigned or a
column opened (`AREA_ASSIGNED`, `COLUMN_OPENED`), a vehicle idle, returned or revoked (`VEHICLE_IDLE`,
`MISSION_RETURNED`, `MISSION_REVOKED`), a charged vehicle leaving its station (`PLACE_FREED`, P4-D8), a truck
admitted, a pallet staged, a column done, a dedication ended (the C triggers), and a held row freed: a mission revoked
(`MISSION_REVOKED`), a mission concluded (`VEHICLE_IDLE`), a vehicle leaving the row (`ROW_LEFT`), all in both mission
sets (F-34, P4-D16), and a held aisle freed: a mission revoked or concluded as for a row, and a vehicle leaving the
aisle (`AISLE_LEFT`, in the missions A and B set; W77, P4-D18).

- [ ] Tests (`test_reference_missions.py`): on SR-01 and SR-03A states set by scripted commands: the A and B
  requests in one queue by opening time, ties by request id (W78, P4-D18; no longer A before B); a ready
  pallet whose A mission is confirmed is skipped; the nearest vehicle by `route_length` with the tie by index (two
  AB vehicles at equal distance: `AB-1`); with no free A vehicle under separate management a B request is served;
  under shared management one pool; a B request whose SKU has no stock gives way to the next SKU of the same order;
  no storage or retrieval draw without a free vehicle (draw counts in debug mode); the C slot by assignment sequence,
  decreasing row, the dedicated vehicle only, a vehicle dedicated elsewhere never chosen; the C slot asked after a
  `MISSION_REVOKED`; `test_a_charged_vehicle_is_free_when_it_leaves_its_station` (a two-place fixture of P4-D8: the
  mission confirmed at the instant of `charging.left`).
- [ ] Tests (`test_reference_missions.py`), the row rule (F-34, P4-D16), under `WaitOnly`:
  `test_a_held_row_is_never_assigned` (separate management; one vehicle in a row of the column: the next pallet of
  that column goes to another row or the policy answers None, never to the same row; C: two C vehicles, the first
  picking in row 3 of the current column, the second is given the pallet of row 2; B: the `drop_position` in a row
  where a C vehicle picks, or where a B vehicle stands after its drop-off, gives None, and the B mission is confirmed
  at the instant of `ROW_LEFT`; a held row freed by a revocation: confirmed at `MISSION_REVOKED`; in every case no
  `traffic.wait_started` whose needed resources include a lane zone); `test_three_rows_of_a_column_at_once` (SR-03A,
  three free AB vehicles and three pallets for column 11: three missions to rows 3, 2 and 1, the three vehicles inside
  the area at one instant, no wait for a lane zone); `test_the_row_rule_under_shared_management` (SR-03A, four AB
  vehicles: an AB vehicle still in its row after a drop-off holds it; the B request into that row waits while an A
  request is served by another AB vehicle; the B mission is confirmed at `ROW_LEFT`).
- [ ] Tests (`test_reference_missions.py`), the aisle rule (W77, W78, P4-D18), under `WaitOnly`:
  `test_a_held_aisle_is_never_assigned` (every answer of a run of SR-01 and SR-03A names no rack slot in an aisle held
  for its vehicle, checked at each answer as plan 3b's `test_aisles.py` does); `test_a_request_passed_over_is_confirmed_at_aisle_left`
  (a B request whose pallet is in an aisle held by an A vehicle is confirmed at the instant of that vehicle's
  `AISLE_LEFT`, not later); `test_the_oldest_request_first_across_fleets` (SR-01: an A request and a B request for the
  same aisle open at different instants; when the aisle is freed the older one is served, whatever its fleet, and a
  tie of opening times goes to the smaller request id); `test_a_passed_over_request_keeps_its_place` (a request
  passed over for the aisle rule is served before a younger request for the same aisle once the aisle is freed).
- [ ] Tests (`test_registry.py`): every name of the registry resolves to its class; `policy("charging",
  "ThresholdThenFull", threshold=0.3)`; an unknown name lists the slot's names; `policy("storage", "FifoPallet")`
  names `retrieval`; `plant_controller()` fills nothing and `build_plant` raises `PreflightError` listing every
  required slot (W7); `plant_controller(**SR01_POLICIES)` builds SR-01; a user retrieval object replaces one slot; a
  reference class given for another slot raises `TypeError`; `uses_helpers=False` with the reference missions slot
  raises; `build_plant` attaches `env.rng("policy.storage")` and `env.rng("policy.retrieval")` to the drawing
  policies. Experiments by name (`plant_named_model.py`: `@simulatte.model` whose `Params` has `retrieval: str =
  "FifoPallet"` and builds SR-01 with interarrival exponential(600), `builtin_demand(composer=FixedComposer())` and
  `plant_controller(**SR01_POLICIES, retrieval=params.retrieval)`): two configurations, `FifoPallet` and
  `NearestPallet`, two replications each, run locally: the same `demand_trace.sha256` for equal replication indices
  across the two configurations (AC-14's outcome, as a regression), and a `paired` comparison reported.
- [ ] Tests (`test_policy_legality.py`): `test_reference_policies_never_decide_illegally`: for seeds 9960000 to
  9960039, a world drawn as plan 3's `test_generated_networks_are_sound` draws its network (counts 1 to 3 per fleet,
  both management modes, `congestion` true or false), a built-in demand (automatic profiles over 6 SKUs, `Q` from 1 to
  33, interarrival exponential with mean drawn so that the nominal fleet utilisations of S-41 stay below 0.7, `k`
  given at least `k_reference`), the battery inactive or active with `E_max` large enough for the horizon, and one
  registry name per slot drawn uniformly; run 4 simulated hours with `PlantInvariants`: no `RunFailure` of kind
  `invalid_decision` or `stalled`, and no `traffic.wait_started` whose needed resources include a lane zone (F-34);
  `deadlock` (a limit of the network outside the rows) and `battery_depleted` (a threshold does not guarantee a
  station is reached, E-09) are allowed and counted by traffic, charging and rest policy; each failure's seed and diagnosis
  printed by the test on failure.
- [ ] `benchmarks/plant_policy_safety.py --worlds N --first SEED` runs the same worlds (and exits 1 on an
  `invalid_decision` or `stalled`), printing failures by kind; a smoke test with two worlds.
- [ ] Implement.
- [ ] Focused run of `tests/intralogistics/plant`, full suite;
  `uv run --all-extras python benchmarks/plant_policy_safety.py --worlds 1000 --first 9961000` exits 0; its counts
  recorded under Reference policies.
- [ ] Commit `feat(plant): reference mission policies, the policy registry and plant_controller`.

**Acceptance (gate):** the benchmark exits 0 over 1,000 worlds; its deadlocks and depletions, by policy, are
recorded and each deadlock under `StandardTrafficPolicy` is listed with its diagnosis for the maintainer.

### Task 57 — SR-01, SR-02 and SR-03A with named policies; SR-03A surveyed under `WaitOnly` (AC-53, AC-55)

Also: the AC-48 re-run, R-05, P4-D15, P4-D16, P4-D18.

**Create:** `tests/intralogistics/plant/test_named_scenarios.py`, `benchmarks/plant_deadlock_survey.py`.
**Modify:** `specs/research/2026-12-02-warehouse-4-acceptance.md` (Scenario runs, SR-03A under WaitOnly).

Every run here uses `plant_controller` with names only (`SR01_POLICIES`, plus `charging="ThresholdThenFull"` for
SR-02) and `builtin_demand(composer=FixedComposer())`, with `PlantInvariants` and the lane checks of plan 3 (part A,
Task 38) after every event.

- [ ] AC-55: `test_ac55_sr01_order_1_with_named_policies`: SR-01 to 3600 compared with the chronology with the rule on
  derived below (amended 2026-12-06; not Task 39's fixture), by Task 47's comparison, with rack positions compared by (rack, vertical, level) (P4-D15) and every other field, time and order
  exactly; order 1's KPIs equal those that follow from the chronology with the rule on derived below (Task 47's
  follow from Task 39's fixture, which has no aisle rule); orders 1 and 2 complete. A difference is handled as Task 47 says:
  investigated, never absorbed into the fixture. Amended 2026-12-06 (W77, W78): Task 39's fixture has no aisle rule,
  and the named policy carries one; so, once P4-D18's order of service is fixed and before the regression compares,
  one independent chronology of SR-01's first order with the rule on is derived by hand for the named reference
  policy (in the manner of Task 39: from the companion's rules and the configuration, before the run is looked at)
  and committed as its own fixture; the regression compares with it, and a difference is handled as above. Task
  39's fixture stays the comparison for plan 3b's test policies with the rule off.
- [ ] The aisle rule with W78's order of service (P4-D18): the 450 runs of the aisle investigation's families
  (SR-01 as specified, with `N_B = 2` and shared, by spacings; SR-03A by spacings, by seeds and with random demand;
  SR-04 over five days, as `specs/research/2026-12-02-warehouse-aisle-deadlock.md` defines them) with the named
  policies under `WaitOnly`, recorded per family as orders completed, mission times, traffic waits and deadlocks. The
  rule is kept only if no run deadlocks; otherwise the task stops and reports the trace of the first deadlock to the
  coordinator, and nothing is changed to pass.
- [ ] `test_sr02_runs_to_its_horizon_with_named_policies`: no failure; AC-48's facts again (each vehicle sent to the
  station of its interface at 0, 11 m, 0.1989 kWh, 801.1 s, no mission before `charging.left`); Review Focus 4: the
  A mission of order 1's first pallet confirmed at A-1's `charging.left` (814.1 s).
- [ ] AC-53 (amended 2026-12-06, W72: SR-03A runs under `WaitOnly` with the aisle zones of G-38 and its two-lane end aisles;
  `PlantInvariants` also checks that no two vehicles are inside one aisle zone): `test_ac53_sr03a_d_with_named_policies` (seed 20261129, `WaitOnly`): no failure; each of `AB-1` to
  `AB-4` concludes at least one A and one B mission; at most one vehicle in each row at every event; no
  `traffic.wait_started` whose needed resources include a lane zone (F-34). If the run fails, AC-53 has failed: the
  task stops and reports to the maintainer, a deadlock as a defect of F-34's row rule or of W72's aisle zones (P4-D16); nothing in the scenario, the
  network or a policy is changed to pass it, no further rule is stacked (W72's fallback), and no other traffic policy stands in.
- [ ] `benchmarks/plant_deadlock_survey.py --seeds 20261129 9960200:9960400`: SR-03A with the named policies under
  `WaitOnly` for each seed (201 runs); prints, per seed, the outcome and for each `RunFailure("deadlock")` its
  instant, vehicles, nodes and held and requested resources, and whether two waiters share one backbone node (the
  residual of P3-D1); a smoke test with two seeds. Record under "SR-03A under WaitOnly": the seeds and the count of
  deadlocks, expected to be zero with the reference policies (F-34, P4-D16; the aisle zones of W72 are in the network, the
  one-mission-per-aisle rule of W77 is in the policies, P4-D18). A deadlock found is not accepted as a
  limit: its seed and diagnosis go to the maintainer as a defect of the rule, and the task stops. The demand of
  SR-03A is constant, so the seeds vary only line choices and storage draws; the record says so.
- [ ] Determinism (R-05): the digests of the three runs (whose demand is fixed) pinned, equal with and without a trace
  recorder and every collector, and equal in two fresh processes with different `PYTHONHASHSEED`; a fourth run, SR-01
  with interarrival exponential(600) and automatic profiles, gives equal digests in two fresh processes and with and
  without the recorder, and its digest is not pinned, because its demand is drawn (W53, Global Constraints).
- [ ] Focused run, full suite; run the survey; record.
- [ ] Commit `test(plant): the reference scenarios with named policies, and SR-03A surveyed under WaitOnly`.

**Acceptance (gate):** design §11 row 4 for SR-01 to SR-03: each runs to its horizon with named policies only, and
the survey records no deadlock (P4-D16).

### Task 58 — SR-04 under load (AC-54, §16.4, P4-D17)

**Create:** `benchmarks/plant_load.py`, `tests/intralogistics/plant/test_plant_benchmarks.py`.
**Modify:** `benchmarks/README.md`, `specs/research/2026-12-02-warehouse-4-acceptance.md` (SR-04 measurements).

- [ ] `benchmarks/plant_load.py --seeds 20261129 20261130 20261131 [--trace] [--profile] [--horizon H]`: SR-04
  (plan 3's `sr04_config()`, `builtin_demand(composer=FixedComposer())` with [(S1, 22), (S2, 11)], `SR01_POLICIES`),
  one process per run, each run to `t_1 = 3196800` unless `--horizon` cuts it. It reports §16.4's measurements: wall
  seconds, events processed, peak memory (`ru_maxrss` of the child), bytes written by kind (events trace and demand
  trace), pallets created and missions concluded per type, events per second, simulated over wall time, the final
  state (backlog past and not past deadline, trucks in the yard, ready pallets waiting, rack occupancy), the plant
  KPIs of the window, and the machine, operating system, interpreter and package versions. With `--profile` a
  separate run under `cProfile` reports the shares of time in the reference policies (`decide` and `choose`), in
  routing and traffic, and in recording, with the method and its overhead stated.
- [ ] Smoke test (`test_plant_benchmarks.py`): `--seeds 20261129 --horizon 172800` (two days, warm-up 0) and the same
  with `--trace` complete with a well-formed report; `PlantInvariants` hold through the two days.
- [ ] AC-54: run the three seeds with and without `--trace`, and once with `--profile`, one run at a time on one quiet
  core (bigboss or `strangelove` from a `git archive` copy); record every measurement under SR-04 measurements with
  the machine and its load; cite `test_sr04_nominal_values` for the sizing half. No budget is set (§16.4); a run that
  fails or does not finish is recorded with its failure, and nothing is enlarged to make it pass. Whether the linear
  scans of the policies dominate is stated from the profile; any index is a follow-up (P4-D17). Amended 2026-12-06 (W72):
  SR-04 runs with the aisle zones and the one-mission-per-aisle rule of the policies (W77, P4-D18); the investigation found SR-04 (seed
  20261129) deadlocked under `WaitOnly` through a rack aisle before the zones. A run that still deadlocks is not recorded as a
  measurement and not worked around: W72's fallback stops the work with the trace for the coordinator.
- [ ] Full suite.
- [ ] Commit `test(plant): SR-04 under load with named policies, measured`.

**Acceptance (gate):** three seeds of SR-04 measured with and without a trace subscriber.

### Task 59 — Examples, tutorial, guide, API pages, `CLAUDE.md`, skills and changelog (design §8)

**Create:** `examples/plant_reference.py`, `examples/plant_user_policy.py`, `docs/tutorials/plant-warehouse.md`.
**Modify:** `docs/guides/plant.md` (two sections), `docs/guides/decisions.md` (a pointer to the plant's reference
policies), `docs/api/intralogistics.md` (the new modules of the `plant` subpackage), `docs/examples/intralogistics.md`
(two run blocks), `docs/tutorials/index.md`, `zensical.toml` (nav), `CLAUDE.md`,
`skills/simulatte-intralogistics/SKILL.md` and `references/api-reference.md`, `skills/simulatte-dev/` where it lists
intralogistics features, `CHANGELOG.md`, `tests/intralogistics/test_examples.py` (pinned lines),
`tests/test_docs_run_blocks.py` (`INTRALOGISTICS_BLOCKS` gains the two scripts; the tutorial check),
`tests/core/test_public_api.py` (the plant's exports, if plan 3 lists them there).

- [ ] `examples/plant_reference.py`: SR-01's plant with automatic profiles (12 SKUs, code shares 0.2, 0.3, 0.5, pallet
  shares 0.5, 0.3, 0.2, `profile_count` 4, degrees 1 to 2, simplified 45 %, `Q` 6), `prepare_demand` with its report
  printed, `plant_controller` with SR-01's names, `builtin_demand()`, `attach_kpis()`, run to 3600; it prints the
  expected and observed summaries side by side, orders completed, order 1's lateness, the mean mission times by type,
  the trace hash and failures.
- [ ] `examples/plant_user_policy.py`: the same plant and demand; a retrieval policy written in the example (the
  available pallet on the lowest level, ties by entry time, using only view queries) replaces `FifoPallet` in
  `plant_controller`; the first run, with `FifoPallet`, writes its demand trace; the second replays it (D-71); it
  prints both trace hashes (equal) and the two runs' order and mission KPIs side by side.
- [ ] `docs/tutorials/plant-warehouse.md`: from a configuration to a compared run, through the two examples: the
  configuration and the sizer (plan 3), the demand (profiles, construction, calibration, the report, a custom
  composer), choosing policies by name and the absence of defaults (W7), running with KPIs, replacing one slot with a
  user policy, replaying the trace, running replications with policy names as parameters. Each code excerpt is a
  verbatim slice of one of the two scripts (a test in `test_docs_run_blocks.py` checks it).
- [ ] `docs/guides/plant.md`: "The built-in demand generator" (the three components and their streams, profiles and
  their summaries, the draws and what they reproduce, automatic construction and its diagnostics, the
  mono-SKU calibration and its failures, `prepare_demand`, custom composers, `demand_shares` for the sizer) and
  "Reference policies" (the registry table with, per policy, its rule, ties, stream and triggers; `plant_controller`;
  the legality argument in brief; the row rule of F-34 and why it is the policies' and not the plant's; the aisle zones of
  W72, which are the plant's, and the one-mission-per-aisle rule with its order of service (W77, W78), which is the
  policies', and that a user's policy that queues vehicles for one aisle meets W71's limit under `WaitOnly`; why
  `StayInPlace` is not a named rest policy
  (W75); what a slot may read of the configuration (W76); the SR-03A
  record under `WaitOnly` and the limit of P3-D1, which a user policy that queues vehicles for a row or an aisle can still
  reach, written from the survey).
  The demand section says, in two or three sentences (W53): the generator draws with the methods of `random.Random`
  from its named streams, so its demand for a seed is reproducible on one interpreter version and platform and not
  guaranteed equal between interpreter versions or platforms; to give two runs identical demand across interpreters
  or machines, record a demand trace on one and replay it on the other, which calls no generator.
- [ ] `CHANGELOG.md`, unreleased 0.19.0, these lines. Added: "The plant's built-in demand generator: orders composed
  from weighted SKU profiles with a concentration per profile, profiles constructed from the shares of three SKU
  classes, the share of mono-SKU orders calibrated, and expected and observed summaries (`builtin_demand`,
  `prepare_demand`, `demand_shares`, `DemandReport`)."; "Custom composers for the built-in generator, with the arrival
  and truck-time draws unchanged when the composer changes."; "The built-in generator draws with the methods of
  `random.Random`: its demand for a seed is reproducible on one interpreter version and platform, not guaranteed
  equal between interpreter versions or platforms. To compare runs across interpreters or machines, record a demand
  trace and replay it."; "Named reference policies for every
  plant slot (`REFERENCE_POLICIES`, `policy`, `plant_controller`); no slot has a default."; "Examples
  `plant_reference.py` and `plant_user_policy.py`, and the plant tutorial."
- [ ] `CLAUDE.md`: the plant subpackage's module list gains `draws.py`, `profiles.py`, `construction.py`,
  `generator.py`, `reference.py`, with the rule that policies are chosen by name or written, never defaulted; the
  `benchmarks/` line gains the three scripts. Skills: the intralogistics skill gains the generator, the registry, the
  named-policy controller and the two examples; its API reference the new names; the dev skill's feature list.
- [ ] `tests/test_docs_run_blocks.py`, `tests/test_docs_links.py`, `uv run --all-extras zensical build`; full suite.
- [ ] Commit `docs: the plant's demand generator and reference policies, with two examples and a tutorial`.

### Task 60 — Amendments and acceptance of plan 4 (design §9, §10, §11 row 4)

**Modify:** `specs/2026-12-02-plant-warehouse-model.md` (an amendment section at the end and Appendix A lines),
`specs/2026-12-02-warehouse-design.md` (an amendment section and the status line),
`specs/research/2026-12-02-warehouse-4-acceptance.md`.

- [ ] Companion amendments, one section "Amendments from plan 4" with a row per change and a line in Appendix A for
  each: D-22, D-44 and D-45 (the draws are the methods of `random.Random` the rules name, sums are `math.fsum`, the
  population of D-44's `sample` is the profile indices 1 to Z; P4-D1); §2.10 (the draw of each form, P4-D2); §2.2 and
  D-49 (the saved profiles, construction and calibration records, P4-D3); D-52 and D-53 (P4-D6); D-43 (P4-D7); D-60
  (P4-D4, P4-D5); §15 (distances and the tie tolerance, P4-D11; indices, P4-D12). F-24 (P4-D8, P4-D16), §15's
  charging row (P4-D10) and routing name (P4-D13), F-34 (P4-D16, W59), and D-04 and R-05's statement of what
  generated demand reproduces (P4-D1, W53) were amended while the plans were written: check them against what was
  built. Amended 2026-12-06: G-38, G-36's end aisles, F-34's statement of the second half of W72 in force (W77, W78),
  the `StayInPlace` note of §15 (W75), and D-72 and F-22 (W76) are already in the companion with their Appendix A lines;
  check them too against what was built.
- [ ] Design amendments: W53 to W55, W57 and W59 (recorded while the plans were written) checked against what was
  built, and W72 to W78 (recorded on 2026-12-06);
  §6.4 (the registry and `plant_controller`); §6.5 (`builtin_demand`, `prepare_demand`, what generated demand
  reproduces); the status
  line "plan 4 implemented" with the head commit.
- [ ] Gates, recorded in the acceptance file: full suite with coverage, ruff check and format, ty, zensical; the
  overhead gate on CPython 3.14 against both baselines; `benchmarks/plant_policy_safety.py --worlds 1000 --first
  9961000`; the PyPy lane run locally as plan 1 Task 20 ran it (with `tests/intralogistics/plant`).
- [ ] Under "Demand across interpreters", one observation, recorded as documentation and not a gate: SR-01 with
  interarrival exponential(600) and automatic profiles, one seed, run on bigboss under `uv run --python 3.12`, `3.15`
  and `pypy-3.12`; its `demand_trace.sha256` on each and whether they agree. A difference is recorded, not fixed
  (W53).
- [ ] The acceptance file complete: Result; Changed expectations; Demand across interpreters; Reference policies (the
  legality argument, the registry, the benchmark counts); Scenario runs; SR-03A under WaitOnly; SR-04 measurements;
  Gates; Decisions (P4-D1 to P4-D18 with the maintainer's rulings where given), and the evidence table: each of AC-15,
  AC-27, AC-28, AC-29, AC-31, AC-35, AC-39, AC-42, AC-53, AC-54 and the AC-55 re-run with its test id.
- [ ] Commit `docs: acceptance of the demand generator and reference policies; amendments to the companion and the
  design`.

**Acceptance (gate):** plan 4 complete; design §11 row 4 met.

## Self-review

- Spec coverage: X-20's forms and the draw rules of P4-D1 (Task 51); D-20 to D-23, D-30 to D-33, D-50 to D-54 (Task
  52); D-40 to D-49 (Task 53); D-01 to D-04, D-10 to D-13, D-31, D-48, D-49, D-60, D-70 for the generator, R-02's
  demand streams (Task 54); §15's area-assignment, storage and retrieval policies (Task 55); §15's mission policies
  with F-34's row rule, the stock policies made legal in the plant, W7's registry without defaults, F-24's re-asking
  (Task 56); §16.1 to §16.3 with named policies, AC-53, AC-55, R-05 (Task 57); §16.4 and AC-54 (Task 58); design §8
  for this part (Task 59); amendments and gates (Task 60). Every case that plan 3, Task 50's table gives this plan has
  its task here.
- Types used later: `sampler` and `index`, `Profile`, `ProfileComposer`, `Summary`, `Composer`, `DemandReport`,
  `prepare_demand`, `demand_shares`, `builtin_demand`, the reference classes, `REFERENCE_POLICIES`, `policy` and
  `plant_controller` are the names users and the examples consume.
- Proportion: signatures, rules by id, test names and the companion's values; no bodies.
