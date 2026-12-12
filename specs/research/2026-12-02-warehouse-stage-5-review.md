The probe scripts, run files and gate outputs this review cites were under `/tmp/sim-s5r/` on bigboss and were not kept in the repository.

# Review of stage 5 (plans 3a to 3c, the plant) of the Simulatte warehouse release

Commits `80165f90..c83a3579` of `feature/warehouse`, reviewed on 2026-12-07 on bigboss in a detached copy
(`.worktrees/warehouse-probe`, removed at the end). Reviewer session on Mythos; three subagents (plans 4 and 5 against
the code; the stage's own reviews and re-pins; a researcher's first hour), whose findings I verified where this report
relies on them. Probe scripts, run files and gate outputs: `/tmp/sim-s5r/` (the scripts import from the probe
worktree's path: create it again at `c83a3579` to rerun them).

## Verdict

- **Plan 4 may start after one fix and three amendments of its text.** The fix is B1: the intake refuses orders that
  D-11's own formula produces (17 of 50 seeds with the guide's generator). The amendments: W78's request id does not
  exist; the row rule needs a row query the view lacks; "no deadlock of SR-03A under `WaitOnly`" cannot be a zero.
- **The plant is fit to be a benchmark's first version.** My own sizer agrees with `size()` on 403 configurations; my
  own KPI recomputation from live state agrees on 40 KPIs over five windows; digests are equal across hash seeds,
  trace replays and recorders; no two vehicles were in one zone in 1,636 runs; SR-01, SR-02 and SR-04 as given never
  failed under `WaitOnly` (0 of 350).
- **Before the release:** fleet and traffic count KPIs absent when zero (I3); a standstill reported as a completed run
  (I6); demand realisations reachable from the view (I2); AC-23's test (I1); the record of the chronology's 45 moved
  events (I4); two structural deadlocks to fix or state, the dock node without the row rule (T1) and the parking and
  station swap with a battery (T2); the guide's defects (I7); and "0 of 450", which is 1 in 50 for SR-03A (I8).
- Findings: 1 blocking, 9 important, 7 minor groups and the guide's minors.

## Findings

Ranks: **B** blocking before plan 4, **I** important before the release, **M** minor. Paths are relative to the
repository at `c83a3579`; `COMP` is `specs/2026-12-02-plant-warehouse-model.md`, `REC`
`specs/research/2026-12-02-warehouse-3-acceptance.md`, `P` `src/simulatte/intralogistics/plant`, `T`
`tests/intralogistics/plant`. Probe scripts and run files are under `/tmp/sim-s5r/`.

### Blocking before plan 4

**B1. The intake's D-02 check refuses orders that D-11's own formula produces (`P/demand.py:210`).**
`check_order` tests `order.appointment - order.issue >= k` in floats. An appointment computed as `issue + L` with
`L = k` (SR-01: lead constant 1200 s, `k` = 1200 s) falls short of `k` by one unit in the last place for about half of
all drawn issue times, and the run ends in `DemandError`.
- Evidence: the guide's own generator (`docs/guides/plant.md:313-328`, `appointment = self.issue + max(self.k, 1200.0)`)
  given to `build_plant` as SR-01's demand: 17 of 50 seeds (1 to 50) end in
  `DemandError: ... appointment - issue >= k (2048.0320216211585 - 848.0320216211587 < 1200.0)`
  (`steady_probe.py`). In plain float arithmetic, 464 of 1000 one-hour sequences of `expovariate(1/600)` issues hold at
  least one such order. The first-hour run met it at its first random generator. Stage 5's own test generator hides it
  with `math.nextafter` (`T/support.py:384-386`).
- Why blocking: plan 4's built-in generator computes `appointment = issue + L` (D-11) and SR-01 has `L_min = k`; its
  runs would stop in error, and no researcher's first random demand written from the guide survives five seeds.
- Fix: test the constraint in the form the generator computes it, `order.appointment >= order.issue + k` (monotone in
  floats: it accepts `fl(issue + L)` for every `L >= k`), and the same care for `actual_arrival >= issue` when the
  deviation equals minus the lead (`fl(fl(issue + L) - L)` can fall below `issue`). Word D-02 so. Add a test over drawn
  issues with `L = k`; replace the guide's `check_order` demonstration, which passes only because it checks one order of
  seed 7.

### Important before the release

Nine: I1 to I4 here, I6 in section 2, T1 and T2 in section 3, I7 in the first hour, I8.

**I1. AC-23's test no longer shows what AC-23 says (`T/test_management.py:107`).** COMP's AC-23: "Both vehicles serve
A, then both serve B". Commit `be63b77f` (W77 in the test policies) re-pinned
`kinds[:2] == [("A","AB-1"),("A","AB-2")]` to `[("A","AB-1"),("A","AB-1")]`: with one aisle and the aisle rule on,
`AB-2` never serves an A mission. A builder that never let the vehicle that starts in `parking-B` serve A would pass.
REC:155-158 records the re-pin as "AC-23 holds". Fix: run the case with `aisle_rule=False` (F-02 is the fixed rule under
test; W77 is a policy's) or on a plant of two aisles, and assert both vehicles in both roles.

**I2. A slot reaches unreleased demand through public attributes of what the view returns.** The view itself shows no
deviation (verified: `ShippingOrder.actual_arrival` is None before the arrival; the view's own public attributes are
`config`, `k`, `now`). But the objects it returns link to everything: at the issue of order 1 (t = 600 s, deviation law
uniform(0, 300)) a slot read `view.areas()[0].listener.demand_trace.orders[-1].deviation` = 244.468..., the truck then
arrived at 2044.468 (`leak.py`). Other public paths: `view.fleet_of("A").coordinator.demand_trace`,
`fleet.env.entities.get("coordinator")`, `fleet.env.rng("demand.deviation")`. The same objects give a slot the fleets'
commands (`fleet.assign` called from a rest slot is validated by the mission rules but not by `PERMITTED`, which is
checked only for answers; W25). Python cannot make the view a sandbox; a benchmark still needs the rule written and the
cheap paths closed. Fix: (a) state in the guide, beside "What a slot may know of the demand" (`plant.md:279`), that a
policy that reads or calls anything but the view's listed queries and the listed fields of the objects they return is
outside the benchmark; (b) `listener` of racks and areas and `Fleet.coordinator` private or documented as out of
bounds; (c) keep the deviation out of `demand_trace` reads during a run, or accept and say it; (d) one test that walks
the documented fields and finds no deviation. Judgment of W76: right as worded; it is enforced by convention only.

**I3. Count KPIs of the fleet collectors are absent when zero, so an experiment's mean is over the replications that
had the event (`src/simulatte/intralogistics/metrics.py:687-709`; stated in `docs/guides/plant.md:699`).** In the
first-hour experiment `fleet-C/waits` is 16.5 with n = 2 of 5 replications; the three replications with no wait do not
count as 0. Paired differences of such counts pair only the replications where both levels had the event. A researcher
who compares policies by traffic waits, stuck waits, give-ups or deadlocks resolved gets a biased mean. The guide says
it; a benchmark should not have it. Fix: `TrafficKPIs` (and the `FleetKPIs` counts) report 0 for a window that was
observed, as `PlantKPIs` does, or `Plant.attach_kpis()` fills them.

**I4. The chronology of SR-01's first order: 126 of 171 events are derived before any run; 45 are that derivation plus
6.3 s, a shift first seen in a run and then given its rule.** History of
`T/fixtures/sr01_order1_chronology.json`: `cf5078f0` (12-06 09:40, before any plant module that runs) creates it;
`cdb6e743` (12-06 19:19, the `feat` commit of W72) moves exactly 45 events, each by +6.3 s (A2's `traffic.wait_ended`
652.5 to 658.8 ... A6's `mission.concluded` 786.2 to 792.5), in the commit that changes the code; nothing else changed.
The investigation, written on a prototype before that commit, reports the value from the failing test
(`specs/research/2026-12-02-warehouse-aisle-deadlock.md:219-224`), and REC:780-799 gives the rule (G-38: the A vehicle
is admitted when the B vehicle has left `W0:out`) with "checked against the run within 1e-9". I re-derived the 6.3 s by
hand: `W0:0` (x = 5.6) to `W0:out` (x = 10.9) is 5.3 m; from rest at 0.5 m/s² the first metre takes 2 s, the remaining
4.3 m at 1 m/s take 4.3 s. So the fixture is still a derivation and not a run's output, and the rule is correct; but
"never set to a run" (5b note, the fixture's `source`) overstates it for these 45. The test compares every event: each
of the 171 exactly once at its instant (absolute tolerance 1e-9, read from the fixture, not fixed in the test), the
whole order of the sequence, no other event of order 1; it does not read the fixture's `assignment` and `batches`
sections or the missions' `sku`, `start_node`, `level`, and its mission counts compare the fixture with itself
(`T/test_chronology.py:199-250`). It runs with `aisle_rule=False`: no hand-derived reference exists for the behaviour of
the default test policies or of plan 4's. Fix: say in the fixture's `source` and in REC that the 6.3 s was observed
first and derived after; fix the tolerance in the test; plan 4 derives its chronology (W77, W78) before its policies
run, as planned.

**I6. A run can stand still to its horizon and be reported as a completed run.** In section 2 (d).

**T1. Without the row rule fleet C deadlocks at the dock; with one area per dock two C vehicles are enough.** In
section 3.

**T2. The parking and station swap: two vehicles of one fleet with an active battery deadlock under `WaitOnly` with the
stock rest and charging slots.** In section 3, with a minimal case.

**I7. The guide: ten important defects met in the first hour** (D2 to D10 and D1 with B1). In "A researcher's first
hour".

**I8. "0 of 450 runs deadlock with the aisle rule" is stated as the property of the plant in the design (W77), COMP
(G-38, "Amendments from plan 3") and the guide (`docs/guides/plant.md:230`); on other seeds it is 1 in 50 for SR-03A.**
In section 3. Fix: state the measured rates and the shape (W71's first residual at a gate), and amend plan 4's gate.

### Minor

- **M1.** `LANE_COUNTS` re-pinned 21 minutes after its first pin (`07f21c5a`: held 30 to 5, 30 to 5, 53 to 52) and not
  listed under REC's "Changed expectations" (the cause, zero-length episodes no longer counted, is real and is a test
  helper's).
- **M2.** `T/test_missions_a.py:231` asserts a time with `abs=1e-3`, the only tolerance of the package looser than
  1e-9; `T/test_failures.py` moved the stalled case from exact `605.0` to `approx`.
- **M3.** Weak assertions: AC-18's "events at `t_1` are not processed" cannot fail in its AC-named test (nothing is
  scheduled at that horizon); AC-37's `waits == []` is true by construction under free flow; "the third residual does
  not form on the plant networks" is a structural check through the test's own helper, not a run.
- **M4.** A sized configuration that is sized again keeps its computed counts (P3-D5): after a change of `Q` the counts
  are stale and only warned about. Say so in the guide's sizing section.
- **M5.** `validate` accepts `cross_aisle_capacity = 1` under `congestion`, which COMP G-36 says reopens the SR-03A
  deadlock. A warning costs nothing.
- **M7.** Private names of the generic layer: the design's "one list" misses four (`specs/2026-12-02-warehouse-design.md:913-924`):
  `AGV._has_node()` (`P/view.py:189`, `:375`), `simulatte.kpi._ExactSum` (`P/kpis.py:47`), `View._fleet`
  (`P/view.py:453`), `View._coordinator` (`P/view.py:79`). None of the nine reads changes a benchmark result and none is
  in a user's path, so all can wait for a later round; the list should be complete. If one is to become public before
  the release, it is the view factory of the coordinator (`Coordinator._view`), since a second layer on the generic one
  would copy the assignment.
- **M6.** The items the three result notes leave for the next fix round stand as listed there (share tables returning
  early, X-11; two ways an aisle is freed without `AISLE_LEFT`; a replacement that frees a pallet without a trigger; the
  T-06 test that cannot see the two bed phases swapped; the example's failure path untested; nothing checks that a
  managed model's horizon equals `run.warm_up + run.observation_duration`).

## 1. The model against the companion

Read whole: `exact.py`, `sizing.py`, `geometry.py` (from `docks_height`), `network.py`, `rules.py`, `coordinator.py`,
`view.py`, `control.py`, `orders.py` (columns and commitment), the production assignment and line choice of
`production.py`, the build and the vehicle types of `builder.py`, `kpis.py` (the collector), the test policies and
`support.py` to line 520. Not read line by line: `config.py`, `validation.py`, `holders.py`, `demand.py` beyond the
intake's checks and the context, `events.py`.

| Family | Where | Verdict | How it was checked |
|---|---|---|---|
| Exact numbers, S-02 | `P/exact.py` | as the rule words it | read; `sqrt_floor` takes `isqrt` of the floor of the fraction, which is the floor of the root |
| Sizer, S-01 to S-41 | `P/sizing.py` | no deviation | **an independent sizer of my own** written from COMP §4 (`sizing_check.py`) agrees with `size()` on SR-01's sizing base, SR-03A, SR-04 and on 400 of 400 random configurations (both layouts, 0 to 2 cross aisles, `Q` 1 to 33, `k` given, 0 or omitted, radius 0 to 2, decimal targets): every count, `k_reference`, `k_estimated`, the footprint, the three mission times, `d_A`, `d_B`, the utilisations, the iteration log of the fixed point of `k` and the rule of each error (S-20, S-21, S-32 by revisit and by limit) |
| Geometry, G-10 to G-31 | `P/geometry.py` | no deviation | read against G-11, G-20 to G-27 and recomputed by hand for SR-03A (blocks from the top, slot nodes 6.6, 7.5, 8.4, cross aisle at 12) and AC-44's margins (1.3 and 0.15) |
| Network, G-30 to G-38 | `P/network.py` | as written; two structural remarks in the traffic section (the dock of a one-area group; the node before a junction) | read whole; zones, capacities and service nodes against G-34, G-36, G-38 |
| Production, P-01 to P-08 | `P/production.py`, `coordinator._release` | no deviation | read: queue by (appointment, sequence), one draw per batch from `plant.line_choice`, the next pallet at the end of the pick-up |
| Columns and commitment, A-30 to A-33, C-04, C-05 | `P/orders.py`, `P/rules.py`, `P/view.py:298-330` | no deviation | read: open column by history, the sequence never skipped, the pick column, commitment at the confirmation of a B mission, release at revocation, swap at replacement |
| Yard and admission, T-01 to T-07 | `P/coordinator.py:455-505` | no deviation | read: one truck per dock, the first entry of the queue or none, departure when the order's `q` pallets are in the truck and the C mission has concluded |
| Management, F-02, F-03 | `P/rules.py:119-165`, `P/builder.py:502-512` | no deviation in the code; **AC-23's test is weakened (I1)** | read |
| Charging, E-01 to E-09 | `P/rules.py:216-226`, `P/builder.py:616-679` | no deviation | read: drain per metre only, no slowing, E-08's revocation of C missions last first; first-hour runs of an undersized battery |
| KPIs, M-01 to M-09, M-11, R-08 | `P/kpis.py` | no deviation | **recomputed from sampled live state** (`kpi_check.py`): the run is stepped event by event, the racks, areas, docks and missions are read from the objects after every step and integrated over the window, the orders and trucks read at the end; 40 KPIs equal `PlantKPIs` (which reads events only) on SR-01 over [900, 3600), [0, 3600), [1800, 2500) and SR-03A over [600, 3600), [2000, 3000); the stepped run has the digest of the plain run |
| KPIs of the fleet collectors, M-10, M-12 | generic `metrics.py` | **I3** (absent zero counts), and the recorded deviation on the truck bed | read; first-hour experiment |
| Demand intake, D-02, D-70 to D-72 | `P/coordinator.py:706-842`, `P/demand.py` | **B1** (the float check); **I2** (reachable realisations) | probes |

## 2. The benchmark's soundness

**(a) Determinism.** With a drawn demand (exponential spacing, a drawn split, seed 7100) and the test policies:

| Scenario | `PYTHONHASHSEED` 0, 1, 4242 | Replay from the written demand trace | `TraceRecorder` at `kpi` and at `full` | `Trace.verify()` at `full` |
|---|---|---|---|---|
| SR-01, 3600 s | one digest, one trace hash, one KPI set | the same digest and KPIs | the same digest | true |
| SR-03A, 3600 s | one digest, one trace hash, one KPI set | the same digest and KPIs | the same digest | true |
| SR-04, 5 days, 109 orders | one digest, trace hash and KPI set (hash seeds 0 and 1) | the same digest and KPIs | not run | not run |

A managed replication replayed with `simulatte replay` (first-hour run): `verified`. No result of this review depended
on the hash seed.

**(b) Information.** The view shows no realisation before its event; the objects it returns do (I2).

**(c) Authority.** Answers are held to `PERMITTED` and the mission rules sit inside the fleets' commands, so an invalid
answer fails the run with the plant's rule id: seen for `lane_blocked` (A-21) from a missions-C slot, with `order`,
`open_column` 10 and `pick_column` 11 in the inputs, and for `stay_on_service_node` (F-13) from a rest slot, in the
first-hour runs; the implementers' tests cover the rest (of the subagent's sample of 18 AC-named tests, 12 assert the rule's outcome
fully; the others are I1, I4 and M3). What the rules leave open is decided by a slot and by nothing else in the code I read. The reverse does
not hold by construction: a slot holds live fleets and may call their commands (I2).

**(d) Failures.** A `deadlock` (58 of this review's runs) and a `battery_depleted` report kind, instant and
diagnosis; `observed_duration` equals the failure's instant less the warm-up and the counts cover the window up to it
(checked on each failed run of the batches); in an experiment the failed replication is excluded and listed. Two gaps:
**a standstill is not a failure** (I6, below), and **a by-hand loop averages what it is given** (first hour, D6).

**I6. A run can stand still to its horizon and be reported as a completed run.** Three ways were met: a vehicle that a
user's rest slot leaves on a station (first hour, D5: no order completed after 1955 s, `stuck_waits` 1, a warning on
stderr); free flow with `StayInPlace` (D10: the rack fills, nothing is retrieved, nothing is reported); and the pinned
third residual of W71, which `T/test_backbones.py:549-553` asserts as `failure is None` with a wait open to the horizon.
Such a replication is averaged with the good ones: its KPIs are those of a plant that stopped. `fleet-<key>/stuck_waits`
is the only sign and is absent when zero (I3). Fix for a first version: report the stuck waits always, add to
`PlantKPIs` the age of the oldest traffic wait open at the window's end, and say in the guide's "Failures" that a
replication with stuck waits must be read before it is averaged. Whether a stuck wait that lasts to the horizon should
be a `stalled` failure is a ruling to take; I would take it for the benchmark.

**(e) Random streams.** One stream per purpose, by name: `demand.<name>` only through `DemandContext.stream`
(`P/demand.py:97-99`), `plant.line_choice` drawn once per batch in `choose_line` only (`P/production.py:267-271`),
`policy.<slot>` given once by the builder to a slot that defines `attach` (`P/builder.py:479-482`). No stream is shared
between demand, policy and production in the code; the suite's audit of `.rng(` calls agrees. Common random numbers:
replication `i` has seed `base_seed + i` in every configuration and the demand's streams do not depend on the policy,
so two configurations face one demand (the first-hour experiment's paired table; AC-14's test). A demand generator
receives the environment privately (`DemandContext._env`), which is the same convention as I2.

## 3. Traffic in the plant

All runs are my own: `/tmp/sim-s5r/harness.py` (one process per run, a wall-clock limit per run, at most four
workers), the test policies of `T/policies.py`, `WaitOnly` unless said, drawn demand from seeds 7100 to 7149
(exponential spacing, a drawn split of the SKUs; the investigation used 9960200 onward and 20261129 onward) or the
fixed composition at 50 spacings. Each run carries **a monitor of my own**, independent of `PlantInvariants`: from
`agv.move_started` and `agv.move_ended` alone it keeps which vehicles are inside each lane and aisle zone and records
any instant with two. Results: `runs-b1.jsonl` to `runs-b5.jsonl`, summaries `batch1.txt` to `batch5.txt`. 1,636 runs
ended (1,578 at their horizon, 58 in a reported `deadlock`); 4 were cut by my per-run wall limit, and two batches of
slow families (SR-04 with 4 vehicles a fleet and my row rule) were cut by my own timeout and are not counted.

**Two vehicles in one zone: never.** 0 violations in 1,636 runs, with the aisle rule on or off, under both traffic
policies, with a battery, with up to 12 vehicles. A vehicle inside an aisle or a row left it in every run that did not
end in a reported deadlock; the oldest traffic wait open at any horizon was 38.7 s. W72's infrastructure does
what it says.

**The reference scenarios under `WaitOnly`, aisle rule on (W77), test policies:**

| Family | Runs | To the horizon | Failed |
|---|---|---|---|
| SR-01, drawn demand, 3600 s | 50 | 50 | 0 |
| SR-01, drawn demand, 6 h | 50 | 50 | 0 |
| SR-01, 50 spacings (200 to 1180 s) | 50 | 50 | 0 |
| SR-02 (battery), drawn, 3600 s and 6 h | 100 | 100 | 0 |
| SR-01 with shared A and B, drawn | 50 | 50 | 0 |
| SR-03A, drawn demand (mean spacing 300 s), 3600 s | 50 | 49 | **1** `deadlock` (seed 7112, 3512.1 s) |
| SR-03A, the same to 6 h | 50 | 49 | the same run; the other 49 reach 6 h |
| SR-03A, 50 spacings (150 to 640 s) | 50 | 50 | 0 |
| SR-04, the companion's laws, 5 days | 50 | 50 | 0 |
| SR-04, lead uniform(7200, 14400), 2 days | 50 | 50 | 0 |
| SR-04, twice the demand, 5 days | 20 | 20 | 0 |
| SR-04, dedicated C, 2 days | 30 | 30 | 0 |

SR-03A's failure: `AB-1` and `AB-2` stand on backbone node `B:5` and ask for `H1:out`, `AB-3` and `AB-4` stand on
`H1:out` and ask for `B:5`: four vehicles head-on across two two-place nodes, W71's first residual, here between a
backbone and the access of the internal cross aisle, which in SR-03A is the gate between the warehouse and the staging
rows. The aisle rule does not bear on it. **So "0 of 450" (W77, the guide's known limits) is a count on the
investigation's seeds, not a property**: on other seeds the SR-03A family fails at about 1 run in 50.

**Variations a researcher will make** (aisle rule on, `WaitOnly`):

| Family | Runs | Failed | Shape |
|---|---|---|---|
| SR-01 with 2 and with 3 vehicles a fleet (2 h) | 100 | 0 | |
| SR-01, 4 x 2 modules, one cross aisle, 2 A and 2 B (2 h) | 50 | 0 | 293 waits for an aisle |
| SR-04 with 2 internal cross aisles (2 days) | 30 | 0 | 16,943 waits for an aisle, the longest 107 s: aisles other than the slot's are crossed |
| SR-04 with 3 vehicles a fleet (1 day) | 16 | 0 | 4 more runs cut at my wall limit |
| SR-04 with shared A and B (4 AB vehicles, 2 days) | 30 | **1** (89,055 s) | two on `B:4` for the aisle beyond `B:5`, two on `B:5` for `B:4`; 13,194 waits for an aisle in the family: under shared management in a longitudinal warehouse the aisles are the only way through, and W77 looks at the slot's aisle only |
| SR-03A with 3 x 2 modules and 2 cross aisles (2 h) | 50 | **1** (2469.9 s) | two on `H2:out`, two on `B:9` |
| SR-03A with 3 vehicles a fleet (6 AB, 3 C; 2 h) | 50 | **8** | every one in fleet C, at a dock: see T1 |
| SR-04 with 4 vehicles a fleet and 6 docks | 30 | **30**, before any order completes | fleet C, head-on by the dock: see T1 |
| SR-04 with a battery of 0.1 kWh (2 days) | 30 | **1** (171,401 s) | see T2 |

**T1 (important). Without the row rule, fleet C deadlocks at the dock, and with one area per dock two C vehicles are
enough.** With `staging_areas_by_dock = 1` the dock stands at the centre of its group, the height of row 2 (G-27), so
the dock's backbone node is row 2's junction and the node before that junction, where a held-back vehicle waits
(G-34), is the dock node itself, of one place. Seed 7144 of the SR-03A family with three vehicles, 3026 s: `C-2`,
loaded in row 2 of `SA1.0`, asks for `C:5` and `D1`; `C-3`, at `D1`, asks for `lane:SA1.0:2`. The test policies carry
no row rule (`T/policies.py:186`, "without its row rule F-34"), the guide's and the example's policies leave it out
"since each fleet has one vehicle" (`docs/guides/plant.md:388`), and a researcher who raises `N_C` to 2 with them on a
plant of one area per dock meets it. With a row rule of my own added (`f34.py`: no mission into a row in which another
vehicle's mission has its staging-side position or another vehicle stands), the same families: SR-03A 50 of 50,
SR-03A with three a fleet 50 of 50, SR-01 with one, two, three and four a fleet 200 of 200. Fix: plan 4's policies carry
F-34 for fleet C before any of its runs is read; the guide's known limits say that a C policy without the row rule
deadlocks from two C vehicles and why (the dock node); the example keeps the rule in, as it keeps the aisle rule.

**T2 (important). A vehicle that leaves its station to park and one that leaves the parking area to charge deadlock
at the base of their backbone: two vehicles of one fleet, the stock rest and charging slots.** Minimal case
(`swap.py`): SR-01 with `N_B = 2` and the battery active; `B-2` ends a charge at `SB` and `NearestParking` sends it to
`PB`; `B-1` is sent from `PB` to `SB` 0, 1 or 2 s later: `RunFailure(deadlock)` at 123.1 s. `B-1`, on `B:base-`, asks
in one claim for `B:0`, `B:base+`, `B:charge` and `SB`; `B-2`, on `B:base+`, for `B:0`, `B:base-`, `B:park` and `PB`.
Each stands in the stub the other claims whole, and the second place of `B:0` is never used. With 3 s between them it
does not form; under `StandardTrafficPolicy` it is resolved. It is the failure of the SR-04 battery family (seed 7105).
The geometry is every plant's (G-35), so every plant with an active battery and two vehicles in a fleet has it at a
low rate per charge; SR-02 has one vehicle a fleet and cannot show it. Fix, one of: the claim of a vehicle leaving a
stub stops at `<f>:0` (generic claim rule for a dead-end branch); the stock rest slot does not send a charged vehicle
to park while a vehicle of its interface is on the way to that station; or the limit is written among the known ones
with this case pinned. It needs a ruling.

**A user's policy that ignores W77** (aisle rule off, `WaitOnly`): SR-01 50 of 50 and SR-01 with two a fleet 50 of 50
reach the horizon (816 and 10,433 waits for the aisle); SR-01 with shared A and B fails 5 of 50 (a vehicle on the line
node `L1` waits for the aisle while the vehicle in the aisle wants `L1`: the known limit of G-38); SR-03A fails 8 of 50
(two and two on the internal cross aisle with waiters for an aisle) and leaves 37 stuck waits. The investigation had 3
of 50 and 8 of 150 for these; the order is the same.

**With both policy rules and more vehicles.** SR-03A with 4 vehicles a fleet (8 AB, 4 C), my row rule and the aisle
rule: 2 of 50 fail (5671 s and 3666 s), again two and two head-on between `H1:out` and `X0:1`. The residual grows with
the vehicles that share a gate; in the longitudinal plants with separate fleets it did not appear with 4 a fleet.

**Under `StandardTrafficPolicy`, with the zones and the aisle rule:** SR-03A 50 of 50 (seed 7112 included), SR-03A
with three a fleet and no row rule 50 of 50 with more orders completed (22.3 a run against 19.9), the swap of T2
resolved. The investigation's failures of the standard policy (SR-04 48 of 50) were measured before the zones existed;
nobody has measured it on SR-04 since, and I did not.

**Is the plant robust enough to be a benchmark under `WaitOnly`?** As a first version, yes, with what follows said in
the guide in these terms:
1. The reference traffic policy can fail a replication by deadlock, and a failed replication is reported apart, never
   averaged. Expect none in SR-01, SR-02 and SR-04 as given (0 of 350 here); about 1 in 50 one-hour runs of SR-03A
   under random demand; more with more vehicles in one pool or through one gate.
2. A policy must keep one active mission per rack aisle (W77) **and** per staging row (F-34), for fleet C too. Without
   the first, shared or transverse plants fail in about 1 run in 6 to 10; without the second, a plant of one area per
   dock deadlocks its C fleet from two vehicles.
3. With an active battery and two or more vehicles in a fleet, T2.
4. `StandardTrafficPolicy` removed every deadlock of the families I ran it on; it is the remedy to offer for larger
   fleets, once measured on SR-04 with the zones.
5. A standstill is not reported as a failure (I6).

**The generic change.** `ReservationController(no_corridor=)` is narrow: empty by default, checked against the graph at
activation, a single string refused, and the set given to the network unchanged without it
(`src/simulatte/intralogistics/reservation.py`). The two generic benchmarks are in the gates section.

## A researcher's first hour

Done by a fresh subagent with the documents only (`docs/guides/plant.md`, the example, and the guides the plant guide
points to), in `/tmp/sim-s5r/first-hour/`, a new uv project with the package installed from the probe worktree. All
seven steps were completed in about fifteen minutes of work: SR-01 built and sized, a missions-C slot and a rest slot
of its own, five replications by hand and through the experiments package, three failures on purpose, a replay, free
flow. Every number the guide states after a block was found again (124 nodes, 484 s, 1.246, 623.8 s and 323.8 s,
771 s, the example's output and trace hash). The experiment's means equal the by-hand loop's; a failed replication is
excluded from the means, listed by `missing()` with its instant, 103 KPIs over the window up to it and its diagnosis,
and counted by `failures()` (`{'battery_depleted': 3}`); `paired` reports `removed_by_failure` 3;
`simulatte replay` of one replication: **verified**, 1.6 s. The same replication run twice by hand has one digest.

Where the documents are wrong, silent or misleading (rank for the release; each was met by doing the step literally):

| # | Rank | Where | What happens | What it should say |
|---|---|---|---|---|
| D1 | B | `plant.md:313-328`, `Steady` | finding B1: `DemandError` at seed 2, and in 1 to 3 of 12 orders for seeds 1, 2, 3, 5, 7 | a generator that cannot break D-02, after B1's fix |
| D2 | I | `plant.md:741`, "`[tool.simulatte.bundle] include` names the model's modules" | in a project made by `uv init` (a git project with a `src` package) the run fails with `Snapshot import roots must be existing directories` until the project's own package is included | a complete `pyproject.toml`; that only tracked or included files are captured |
| D3 | I | `plant.md:727-738`, the experiment block | `warmup=300.0` against the guide's only configuration (`run.warm_up` 0): `build_plant` refuses, and its message advises `configure_kpis`, which line 743 forbids; `my_controller` and `my_demand` are undefined; the block is not executed by the docs test | `warmup=0.0` or a file with 300; a hint that matches the guide; a runnable block |
| D4 | I | the `Params` example (`energy__battery`, `energy__E_max`) | switching the battery on by parameter fails X-04: `energy.charging_rate` and `energy.consumption_by_meter` are required | that `plant.json` must carry them (an unselected mode's values are not checked) |
| D5 | I | the Rest row and the charging paragraph | a rest slot written from the guide (each `view.idle_vehicles(fleet)` to its parking area) never moves a vehicle that has charged and still stands on its station: the view counts it as charging. Seen with battery active, `E_max` 0.02, seed 4: `A-1` charged at `SB`, the station of interface B, and stayed; `B-1` queued for `SB` in `CHARGING_WAIT` on a staging position; `C-1` waited for that row from 1955 s to the horizon; no order completed, no failure, one warning on stderr | that a rest slot of the user's must move charged vehicles off stations and how to find them (`view.charging`); that fleets A and B may charge at either station |
| D6 | I | nowhere | the guide's `run` helper returns scalars also after a `RunFailure` or a `DemandError`; a run ended by a `DemandError` still reports KPIs (`observed_duration` 848); the first by-hand mean silently included it | a by-hand loop that excludes failed and errored runs, or a pointer to the experiments package as the only supported way to average |
| D7 | I | `experiments.md:191`, `simulatte replay REQUEST_ID` | no command or field shows the request id (`status --json`, `results` and the report show the attempt id); `replay <attempt id>` prints a bare `KeyError` text; the id was found in `.simulatte/index.sqlite` | where the id comes from; a real error message |
| D8 | I | the Missions C row, "refused as `column_not_current`" | a pallet behind the pick column is refused `lane_blocked` (A-21) first | list the holders' rules for missions C and the order of the checks |
| D9 | I | text output of `experiment results` | the table of replications without a result shows a configuration index and no failure kind, instant or count by kind; these are only in `--json` and the Python API | show kind and instant in the text table |
| D10 | I | `plant.md:221`, free flow with `StayInPlace` | 24 A missions fill the rack, no B or C mission, 0 of 6 orders, no failure and no warning | that the whole plant stops, silently |
| D11 | M | installation | the base install suffices (true) and is not said in the plant guide; `pyproject.toml` still has version 0.18.0 | one line |
| D12 | M | `config.origin(...)` on a field never set | prints `given` | "given or absent" |
| D13 | M | rows and columns | `StagingArea.address` is 0-based, node ids and `open_column`/`pick_column` 1-based; the plant guide documents neither | one sentence |
| D14 | M | the `PlantView` list (`plant.md:271-275`) | no signatures for `free_vehicles`, `start_node`, `distance`, `route_length`, `truck_position`; `view.ordinal` and `view.k` are not listed | signatures or a link to the API page |
| D15 | M | `experiments.md:75` | `run(..., slots=None)` names no `SlotConfig` and no import path | the import |
| D16 | M | a development install | `uv add --editable <path>` writes `[tool.uv.sources]`, and `simulatte experiment run` then fails with `Local path dependency escapes project root` (`src/simulatte/execution/snapshot.py:232-259`); a release from PyPI does not meet it | a line in the contributing notes |

Names the first policy needed that the plant guide does not give (they are in `decisions.md` or
`pallets-and-missions.md`): `Send`, `view.fleets()`, `view.idle_vehicles(fleet)`, `view.parking(fleet)`,
`view.parking_free(area)`, `view.pallets(holder=)`, `StagingArea.address`; and nowhere: `ParkingArea.node`,
`view.charging(agv)`, that `Missing.configuration` is an index.

Two behaviours of the model that a first user meets and no document prepares: `ThresholdThenFull(0.2)` does not protect
a battery of which one mission costs more than a fifth (every `E_max` up to 0.02 kWh in SR-01 fails mid-mission, as
E-09 allows); and a standstill is not a failure (D5, D10): the run reaches its horizon with a warning or with nothing.

## Judgment of W72 to W78 and of the points the 5c note raises

| Ruling | Judgment | Evidence, and what I would change |
|---|---|---|
| W72: each service aisle one zone of one place with hold-back, no corridor over it, two-lane end aisles; `WaitOnly` the reference | **Right.** | 0 instants with two vehicles in a zone in 1,636 runs under my own monitor; no vehicle was shut in an aisle; SR-01, SR-02 and SR-04 as given never failed. One wording to add to G-34 and G-38: the node before a junction can be a one-place service node, not only `L1` but the dock node when a dock has one area (T1) |
| W73: W71's wording stands | Right, with two additions | The first residual also forms between a backbone node and a cross-aisle access (`B:5` and `H1:out`, `H1:out` and `X0:1`), which is where I met it, 5 times; and its rate should be stated (about 1 in 50 one-hour SR-03A runs under random demand, more with more vehicles) |
| W74: W69 confirmed | Not tested by me | No run of mine bears on it |
| W75: `StayInPlace` not among the plant's named rest policies | **Right, as corrected.** | Under free flow it stops the plant silently (first hour, D10); under congestion it is a parking policy. The guide should state the silent stop |
| W76: a slot may read the demand's laws, never a realisation | Right as a rule; **enforced by convention only** (I2) | The realisation is two public attributes away from the view |
| W77: the reference policies keep one active mission per rack aisle | **Keep it; its evidence is overstated and it is not enough alone.** | It removes most deadlocks (aisle rule off: 5 of 50 and 8 of 50; on: 0 of 50 and 1 of 50 in the same families). "0 of 450" does not hold on other seeds (1 of 50 SR-03A; 1 of 30 SR-04 shared; 1 of 50 with two cross aisles; 2 of 50 with 8 AB vehicles). It does not see aisles that a route only crosses (shared management, internal cross aisles of a longitudinal warehouse: thousands of waits for an aisle). It needs F-34 beside it, for fleet C too (T1). Reword the claim in the design, COMP G-38 and the guide as a measured rate |
| W78: a held aisle goes to the oldest open request | Not built, so not tested; **its tie rule cannot be built as worded** | The plant has no request id (plan 4, point 1). The starvation it answers is real (B waits behind A in a one-aisle plant with the test policies). Its measurement must use seeds other than the investigation's as well |
| P4-D16 of plan 4 (SR-03A must not deadlock under `WaitOnly`) | **Change it** | A gate of zero will stop plan 4 on the first unlucky seed. Make it a stated rate with the shapes allowed (W71's first residual), or change the reference traffic policy for SR-03A |
| `Missing.diagnosis` | Right | The first-hour experiment read a failed replication's arc and level from it |

**The one ruling I would put back on the table** is `WaitOnly` as the only reference traffic policy once fleets grow:
with the zones and the aisle rule, `StandardTrafficPolicy` resolved every deadlock of the families I gave it (100 of 100
runs, and T2), and completed more orders. I would keep `WaitOnly` as the reference of SR-01 to SR-04 in 0.19.0, because
their results then depend on no heuristic, and measure the standard policy with the zones on the investigation's nine
families and on SR-04's horizon before the release, so that the guide can name it as the policy for larger fleets with
numbers behind it.

**The generic follow-ups: before the release or later.**

| Item | When | Why |
|---|---|---|
| Fleet and traffic count KPIs absent when zero (I3) | **before the release** | an experiment's mean of a count is biased; the plant's users compare exactly these |
| A standstill reported as a completed run (I6) | **before the release** (the KPI and the guide's rule; the `stalled` ruling can follow) | a stopped plant is averaged with good ones |
| `FleetKPIs` counting the truck bed in `time_service` (M-10) | **decide before the release**, code can wait | one benchmark cannot carry two definitions of vehicle time: either COMP M-10 is amended to the built one (the truck service is service; `PlantKPIs` keeps the mission-level split), or `PlantKPIs` publishes the M-10 shares per fleet. The amendment is the cheap one |
| The deadlock diagnosis without missions, positions and loads (R-06) | can wait | vehicles, held and requested resources are there and were enough to read every deadlock of this review; in an experiment the environment is gone, so filling the vehicles' nodes would be the first thing to add |
| The private generic names (I5) | can wait | none is in a user's path; complete the list |
| `Missing.diagnosis` in the experiments package | done; show kind and instant in the text table too (first hour, D9) | |
| The PyPy race | **before the pull request** | see the gates |

## The gates on `c83a3579`

Machine: bigboss (Apple M4 Pro), CPython 3.14.3. Other sessions ran on the machine throughout (a second repository's
tests, and the Studio stage of this release): the load averages beside each run are theirs and mine together, so no
time below is a timing measure.

| Gate | Command | Outcome |
|---|---|---|
| Whole suite with coverage | `timeout 1500 uv run --all-extras pytest -n 4 -p no:cacheprovider -q` | `Required test coverage of 99% reached. Total coverage: 99.39%`; `8716 passed, 1 skipped, 12 warnings in 446.34s (0:07:26)`; exit 0; load 3.82 at the start, 3.59 at the end |
| Lint, format, types | `uv run --all-extras ruff check`; `ruff format --check`; `ty check src` | `All checks passed!`; `673 files already formatted` (the 5c note records 672; the worktree was clean and I did not look for the difference); `All checks passed!` |
| Generic traffic safety | `timeout 900 uv run --all-extras python benchmarks/layout_safety.py --worlds 200 --first 100000 --jobs 4` | exit 0, 168.2 s (load 6.05 before). The reservation runs under the standard policy: traffic waits 21,251, resolved deadlocks 6,016, stuck waits 925, failed `deadlock` 163, `invalid_decision` 0, `stalled` 0: each equal to the value of `specs/research/2026-12-02-warehouse-plan-2-fixes-result.md` (line 42). I kept the last 25 lines of the output, so the totals of runs and events printed above them are not in my record |
| Generic lane stress | `timeout 1500 uv run --all-extras python benchmarks/lane_safety.py --worlds 500 --first 9942000 --jobs 4` | exit 0, 558.7 s (load 5.77 before). Unresolved deadlocks 415 (`WaitOnly` 335, standard 80), rows held without a mission beyond the bound 12 (10 and 2): equal to the recorded values (line 44); the script exits non-zero on a violation, an exception, a timeout or a run that does not end, and exited 0. Same remark on the head lines |
| Plant tests on PyPy 3.12.15 | `/tmp/sim-s5r/venv-pypy/bin/python -m pytest tests/intralogistics/plant -o addopts="-q -p no:cacheprovider" -n 4`, the environment made by `uv sync --dev --python pypy-3.12 --frozen` outside the worktree | `1051 passed in 77.53s`; load 2.11 |
| Plant tests on CPython 3.12.8 | the same with an environment made by `uv sync --dev --all-extras --python 3.12 --frozen` | `1051 passed in 98.92s`; load 4.52 |
| The whole PyPy lane (about 30 minutes in CI) | not run | only the plant's tests and the racy test below |
| Determinism of SR-04 (5 days, 109 orders, drawn demand, seed 7100) | `det.py sr04 7100 432000 gen` under `PYTHONHASHSEED` 0 and 1, then `replay` of the written trace under 9 | one digest (`51174960c57d4af9...`), one trace hash, one KPI set, 45 orders completed in all three |
| Overhead gate, the 8-hour large-fleet run | not run | the machine was never quiet (load 3.6 to 7.8 from other sessions); the 5c note's three runs of the overhead gate stand as the evidence |
| CPython 3.13 and 3.15, the browser specs, the documentation build, the native Windows and macOS lanes, `publish.yml` | not run | |

**The PyPy race** (`tests/core/test_kpi.py::test_writer_failure_propagates_on_samples`). On this machine it failed
**19 times in 40** single runs on PyPy 3.12.15 (load 3.47; the 5c note has 6 in 50), every time at
`tests/core/test_kpi.py:735` with `OSError: disk full` raised by `_on_sample`'s `raise error`. With the change below
tried in a copy of the test outside the repository: **40 of 40 pass**.
The test replaces `write_record` by a function that raises for every record of type `KPI`. The first
`collector.sample` makes the recorder enqueue the KPI **declarations** record
(`src/simulatte/trace/writer.py`, `_sync_kpi_declarations`), which is of that type too. The writer thread therefore
fails as soon as it writes that record, and when it does so before the second `collector.sample("level", 2.0)` reads
`self._error` (`_on_sample`, the first lines), that call raises `OSError` outside any `pytest.raises`: the test fails at
its line 735, not at the sample it expects to fail. On CPython the simulation thread keeps the interpreter between the
two calls almost always; PyPy switches threads more readily. The code is right (a writer error is raised by the next
sample or event, as the docstring says); the test's fake is too broad. Fix, in the test: let the fake fail only the
samples record (its payload starts with the one-key map `samples`; `rtype == RecordType.KPI and b"samples" in
payload[:16]`), so that the declarations are written and the failure comes where the comment says, at the publication
of the second sample; or accept the error at either the second or the third `sample` call and assert the rest from
there.

## What plans 4 and 5 must know or change

Read against the code at `c83a3579` by a read-only subagent; I verified the three blocking points of plan 4 myself
(the request id, the float lead, the absence of F-34 from the test policies). Line numbers of plan 4 are those of
`plans/2026-12-02-warehouse-4-demand-and-policies.md`.

### Plan 4

Blocking for its execution:
1. **W78's request id does not exist** (lines 195-200, 753-766, 830-833: "ties by request id ... one counter for both
   kinds"). The plant opens no transport request (`P/control.py`, "the plant has no dispatch slot") and has no request
   object, id or counter. Opening times exist: an A request's is `PlantView.ready_at(pallet)` (`P/view.py:146`), a B
   request's is `ShippingOrder.assigned_at` (`P/orders.py:98`), which the plan does not name. The plan must define the
   id: a stateless key from the view, or a counter the policy keeps from `view.raised()`. Task 57's hand chronology and
   the tie tests depend on it.
2. **The row rule needs what the view does not give** (lines 705-710, 818-825: `row_held` "computed from the view ...
   plans 1 to 3 gain no interface for it"). The test policies do not implement F-34 at all (`T/policies.py:117`,
   `:186`), so nothing is moved or superseded. The view has no row or node occupancy (COMP "Amendments from plan 3"
   leaves it to plan 4). `agv.current_node` is the node left during a segment and `ROW_LEFT` is raised at the departure
   (`P/rules.py:234-240`), so a `row_held` that reads `current_node` still sees the row held at the instant of
   `ROW_LEFT`, and "the B mission is confirmed at the instant of `ROW_LEFT`" fails. Use the node the motion goes to, as
   `PlantView.vehicle_aisle` does (`P/view.py:181-192`), or add `PlantView.row_of`, `vehicle_row`, `held_rows`
   mirroring the aisle queries, and amend lines 708-710. (My own F-34 for the runs of this review is
   `/tmp/sim-s5r/f34.py`.)
3. **`appointment = issue + L` breaks D-02** (lines 549-552, 840-842, 912-913, 1030-1033): finding B1.
4. **The gate "no deadlock of SR-03A under `WaitOnly`" (P4-D16, Task 57) will not hold as a zero** with the rules as
   they are: see the traffic section. The gate must be a stated rate with its shapes, or the ruling must change.

Important:
5. Tasks 56 and 59 (lines 787-794, 981-982) still say a named `StayInPlace` "fails by construction"; W75's reason was
   corrected (it does not fail; `docs/guides/plant.md:248` already has the corrected text).
6. Task 55 (lines 660-662) has the helpers answer one element or none; Task 56 (lines 763-766) takes "the storage
   slot's first slot outside the aisles held". With one answer in a held aisle the request is passed over although other
   aisles have free slots, and a draw is spent at each question. Decide how many candidates the reference helpers
   return and how many draws that costs (the test policies return every candidate).
7. Task 56 (lines 840-844), `plant_named_model.py`: the experiment's child imports only the project's snapshot;
   `FixedComposer` is planned in `T/support.py`, which imports pytest and `tests.*` and cannot be bundled.
   `demand_trace.sha256` is not a result of an experiment: it is read from each succeeded replication's artifact
   `demand-trace.jsonl`.
8. Task 57 (lines 877-886): the comparison with a chronology is inline in one test with a module-level `FIXTURE`, and
   `run_sr01` fixes `test_controller` and the demand (`T/test_chronology.py:53, 175-340`; `T/test_sr01.py:64-79`): a
   refactoring step is missing. "Order 1's KPIs" from a run to 3600 s is the wording plan 3 corrected (a second run to
   2400.5 s).
9. Review Focus 2 (lines 235-237): `[("S2", 2), ("S1", 0), ("S1", 4)]` has no duplicate once the zero is removed, so
   the intake accepts it; the example does not test what it says.
10. Task 53 (line 415): `class_counts(sku_count, ...)`; `sku_count` is None whenever `skus` is given
    (`P/config.py:480-481`): use `len(skus)`.
11. Task 54 (lines 556-559): `validate` reads saved profiles only in manual mode (`P/validation.py:359-376`), so the
    factory's `check` must validate the saved profiles of automatic mode itself.
12. Plan 4 inherits the dock geometry of one area per dock (traffic section, finding on the dock node): its C policy
    must carry F-34 before any SR-03A run with two C vehicles is read as evidence.

Minor: the `.rng(` audit allows `production.py`, `demand.py` and `builder.py`, not `production.py` alone (lines
62-64); the intake wants a tuple of 2-tuples (`P/demand.py:190-193`); `named_controller(config)` (line 219) is never
specified; plan 4 ranks vehicles by `route_length`, the test policies by `route_cost`; the stock rest and charging
slots see vehicles sorted by id text, so `AB-10` precedes `AB-2` from ten vehicles a fleet (P4-D12); `entered_at` can
be None; the pinned block counts of `tests/test_docs_run_blocks.py:40-47, 65`; `builtin_demand` on SR-03A issues every
600 s where plan 3's SR-03A evidence used 300 s.

### Plan 5

1. **The copy of plan 5 in `feature/warehouse` is stale.** `feature/warehouse-studio` is already rebased onto
   `c83a3579` and moved during this review (`f1205531` to `e618adca` at 03:48: another session works on it). Tasks 62
   to 68 and 70 are built there; Task 69 is not (no `studio/fixtures/map/plant.json`, no `plant.test.ts`). Review the
   plan at that branch's tip, not this copy; while this review ran, the Studio session recorded Task 69 as done
   (Cortex: `f579352a`, then `4cbd0f71`, pushed), which I did not read: check point 2 against those commits (lines 6-8 say "No task is implemented yet"; P11, line 133, names
   `stand-<i>`, the code has `stand-L<i>`).
2. **Task 69, the rack's cells (important; from code and data, not rendered).** The scene centres a cell of width
   `bay_width` on each aisle node (`studio/packages/scene/src/draw/holders.ts:89-99, 177-192` at `e618adca`). Every
   Studio fixture has `bay_width` equal to the node pitch. The plant records `bay_width` as
   `pallet_front + 2 x (side_clearance + upright_thickness)` = 1.2 m, an outline constant (`P/builder.py:689-697`),
   while SR-01's aisle nodes are 0.9 m apart inside a span (5.6, 6.5, 7.4 and 8.5, 9.4, 10.3): the six cells overlap by
   0.3 m. Bound a cell by the gaps to its neighbouring nodes in the scene, with a test on the plant frame; changing the
   recorded constant would move the rack's outline.
3. Minor: `line-L1` is 1.0 x 1.0 m at (-1.5, 2.8) and `stand-L1` at (-2.5, 2.8), both beside node `L1`: Task 69's
   "within its footprint's reach of its bound node" must allow the offset. `CLAUDE.md`'s list of layout kinds omits
   `production_line` (`P/production.py:252`). `CHANGELOG.md`, `CLAUDE.md`, `skills/simulatte-intralogistics/SKILL.md`
   and the design are changed on both branches and by plan 4's Tasks 59 and 60: expect the same conflicts again.
4. Matching: bundle schema 1.2 and `layered-v3`; the TypeScript reader's kinds include `production_line`; the state
   fields of rack, staging area, dock, truck and line against the scene's readers; trucks have no placement.
5. The viewer's type of a missing replication does not declare the failure fields (`diagnosis` among them), as the 5c
   note says.

## What I did not check

- `config.py`, `validation.py`, `holders.py` and `events.py` line by line; the JSON round trip of the configuration
  beyond the guide's block; the validation rules X-20 to X-23 beyond what the sizer's random configurations exercised.
- W74 (W69) and the pinned examples of W71 themselves; vehicles of positive length; `StandardTrafficPolicy` on SR-04 and
  on the investigation's nine families.
- Plants with 4 vehicles a fleet on SR-04's layout with the row rule: the runs were too slow for the time I had (about
  160 s of wall time for 10,000 simulated seconds with six docks) and my own timeouts cut them. SR-04's whole horizon
  of 37 days: not run (the investigation ran three seeds).
- The node spacings of the chronology beyond the 5.3 m of the moved events; the 126 unmoved events against a derivation
  of my own.
- The overhead gate, the large-fleet run, CPython 3.13 and 3.15, the browser specs, the documentation build, the
  Windows and macOS execution lanes, `publish.yml`.
- The Studio branch beyond what the subagent read of it; no frame was rendered.
- The first-hour defects D2, D3, D7 and D9 were met by the subagent and not reproduced by me; B1, the leak (I2), the
  swap (T2) and the dock case (T1) I reproduced or read from my own runs.
- Whether the deadlock of T2 is a property of the dead-end-branch claim of the generic controller or of the look-ahead:
  I read the claims in the wait events, not the claim code.
