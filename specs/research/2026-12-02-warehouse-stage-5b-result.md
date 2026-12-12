# Warehouse release, stage 5 second part (plan 3b, Tasks 40 to 44): result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `0c6ff6de`, executed on bigboss (Apple M4 Pro, CPython 3.14.3)
on 2026-12-06 by subagent-driven development under a controller session. Assignment: stage 5b, plan
`plans/2026-12-02-warehouse-3b-rules-and-slots.md`. Implementers: Sonnet for Task 40 and the documentation of W72 to
W76, Opus for Tasks 41 to 44, W72 and every fix wave; reviewers: Fable for the plan check, Tasks 41 to 44, the review
of parts A and B, W72 and W77, Sonnet for Task 40 and the scoped re-reviews. At most two subagents ran at once. All
commits are signed and carry no trailer; no merge, tag or version change; the branch is pushed once at the end. The
acceptance record of plan 3, `2026-12-02-warehouse-3-acceptance.md`, holds the evidence of each gate, the changed
expectations and every task's decisions; this note does not repeat them.

Task 44's gate failed on SR-03A under `WaitOnly` (a rack-aisle deadlock). In the evening of 2026-12-06 Davide delegated
the release's decisions to the coordinator session, which ruled W72 to W78 (files
`~/.local/state/simulatte-warehouse/ruling-2026-12-06-aisles.md` with its addenda of 18:35, 19:50 and 20:15) on the
evidence of an independent investigation, committed as `specs/research/2026-12-02-warehouse-aisle-deadlock.md`. This
part built W72 and W77 and recorded W72 to W78.

## Items and commits

| Item | Commits | What | Review |
|---|---|---|---|
| Plan amendment | `cd66d66a` | Plan 3b read against the code at `0c6ff6de` (a Fable explorer's check, 30 disagreements), each corrected where it stands or in a new section "Amendment of 2026-12-06": the `env.rng` constraint over `production.py`, `demand.py` and `builder.py`; W70 and W71; the interfaces part A left; stale line references; `rule_id` and the view without generic change; `VEHICLE_IDLE` at activation for E-04; `pallet_committed` out of `check_assign`; `line-L<i>`; `plant/holders.py`; existing tests the tasks change; `test_controller.__test__ = False` | none needed |
| Task 40 | `60b7f187`, `a78490b0` | `plant/production.py` (batches, `ProductionLine` of kind `production_line`, the line draw in `before_round`), `plant/holders.py`, four events, three triggers | Sonnet: approved; three test minors fixed |
| Task 41 | `b986dc86`, `b1cf89b0` | `PlantView`, `PlantRules`, the plant's round and controller, `PERMITTED`, `PLANT_RULES`, `PLANT_RULE_IDS`, every `PlantTrigger` of the part, storage and A missions, the test policies and `test_controller` | Fable: approved; nine minors fixed |
| Task 42 | `8ed9eb2d`, `bbf85f36` | area assignment, columns by history (A-30 to A-32), commitment (C-03 to C-05), B missions, `ROW_LEFT`; `PlantInvariants` C-04 and A-11 | Fable: approved; minors fixed |
| Task 43 | `e03fc8dd`, `946057a5` | the yard, admission (T-01 to T-03), C missions (A-33, T-04), departure (T-07), area freed (A-13); the SR-01 gate; order 1 against the chronology | Fable: approved; minors fixed |
| Task 44 | `5b280838`, `df0ed8a6` | shared and dedicated management (F-02, F-03), E-04 at activation, E-08, the slot contract (AC-41), AC-30, AC-37, AC-48, SR-02 | Fable: approved, SR-03A's deadlock reproduced; minors fixed |
| Review of parts A and B | `3c03d00a`, `c99ada07` | the plan's last gate (Fable): rest decided by a joint controller (F-13), a missions slot decides only its own types, `PERMITTED` only inside a round, `PlantView.batches()` and `commitment_states` | Sonnet re-review: all fixed |
| W72 to W76 recorded | `87ad9078`, `aa7db7e8` | design §4 rows W72 to W76, the corridor limit (mechanism 2); companion G-38, G-36 amended, K-03, F-34, D-72 and F-22 (W76), §15 (W75); plans 3c and 4 amended where they run SR-03A, SR-03A-D and SR-04 | with W72's review |
| W72 | `fbea3ec7`, `cdb6e743`, `f8cec899`; fixes `69b8ee4d`, `a84b5f51`, `4fd82976`, `38016543`, `cf27babb` | one capacity-1 hold-back zone per service aisle (`aisle:W<k>`), no corridor over it through a generic keyword `ReservationController(no_corridor=)` (default empty), two-lane end aisles in a transverse warehouse, every node of an aisle a service node; `PlantInvariants` checks one vehicle per aisle zone; the gate tests | Fable: 2 important (a backbone test lost its through traffic; a vehicle could rest inside an aisle), 8 minor, all fixed; Sonnet re-review clean |
| Investigation committed | `628e212c` | the investigator's report, as written, with a first line on its probe scripts | |
| W77 (W72's second half) and W78 | `be63b77f`, `fae0ec37`; fixes `9d16425b`, `814ff44f`, `f23ffe10` | the test policies keep one active mission per rack aisle (on by default, `test_controller(config, aisle_rule=False)` switches it off), trigger `PlantTrigger.AISLE_LEFT`, view queries `aisle_of`, `vehicle_aisle`, `held_aisles`; design W77 and W78; plan 4's P4-D18 and Tasks 56 to 58; companion §15, F-24, F-34, SR-03A-D | Fable: 2 important (companion §15 and plan 4 Task 56 still said A before B against W78; K-06's re-pin hid a wake-up lost by its own set-up), 8 minor, fixed; Sonnet re-review, four doc residues fixed by the controller in `f23ffe10` |
| Result note | this commit | | |

## Gates

| Gate | Command | Outcome |
|---|---|---|
| After Task 41: plan 1's gate test unchanged | `pytest tests/intralogistics/test_builders.py::test_three_transfers_keep_the_018_times tests/intralogistics/test_stock_slots.py::test_three_transfers_keep_the_018_times` on `b1cf89b0` | 2 passed. No generic code changed in Tasks 40 to 44; W72 added one generic keyword (below) |
| After Task 43: SR-01 with test policies | `tests/intralogistics/plant/test_sr01.py` | to 3600, `PlantInvariants` after every event; orders 1, 2 and 3 complete at 2052.3, 2653.9 and 3252.3; orders 3 to 5 waited for an area; order 1 matched all 171 hand-derived events within 1e-9 with no difference to explain |
| After Task 44: SR-02 | `tests/intralogistics/plant/test_charging.py` | to 3600; each vehicle 11 m to its station, at 13.0 with 0.1989 kWh, charged to 814.1, no mission before `charging.left` |
| After Task 44: SR-03A | the plan's test | failed at first: `deadlock` at 443.43 under `WaitOnly` (AB-3 and AB-4 at the entry of aisle W0), the same class on SR-01 with `N_B = 2` (1374.4) and with shared A and B (2158.4). Ruled by W72 and W77; see the next rows |
| W72 and W77: SR-03A, SR-01 `N_B = 2`, SR-01 shared, under `WaitOnly` with the test policies (rule on) and `PlantInvariants` | `tests/intralogistics/plant/test_aisles.py` | all three to 3600 with no failure; SR-03A completes 7 of its 10 orders (order 8's truck arrives at 3600); both SR-01 variants complete orders 1 to 3 at 2052.3, 2653.9 and 3252.3. The W77 review ran the committed rule on the investigation's nine families: 0 failures in 450 runs (with the zones alone 11 of 450 deadlock, the investigation's count) |
| W72: SR-01's chronology | `tests/intralogistics/plant/test_sr01.py` (rule off, as the 20:15 addendum rules) | matches the fixture; under W72 45 of the 171 events, A-1's chain only, move by 6.3 s: B-1 holds the aisle's zone until it leaves `W0:out`, where the derived corridor admitted A-1 at B-1's pick-up end. The rule is shown in the acceptance record; no B or C time moved; the reviewer checked three moved events by hand. With W77's rule on, SR-01's completion times do not move and are pinned in a test with the rule on |
| W72: the W71 residuals | `tests/intralogistics/plant/test_backbones.py` | the first two still deadlock as pinned; the third no longer forms with two lanes (in a hand-built world without a rack it ends as a standstill, a stuck wait to the horizon, not a failure; with the plant's rack its rest move is refused); with one lane it is a head-on deadlock at 22.5 |
| Generic evidence, final code | `benchmarks/layout_safety.py --worlds 200 --first 100000 --jobs 4`; `benchmarks/lane_safety.py --worlds 500 --first 9942000 --jobs 4`, on `f23ffe10` | both exit 0 and equal the values of `2026-12-02-warehouse-plan-2-fixes-result.md`: layout 1,200 runs, failed 181 (`deadlock` 163, `battery_depleted` 18), 21,251 waits, 6,016 resolved deadlocks, 925 stuck waits, 20,846 missions; lanes 1,000 runs, violations 0, `deadlock` 415 (`WaitOnly` 335, standard 80), missions 10,553 and 28,237, waits for a row 2,170 and 4,046 |
| Whole suite with coverage, final code commit `f23ffe10` | `uv run --all-extras pytest -n 4 -p no:cacheprovider` | `Required test coverage of 99% reached. Total coverage: 99.38%`; `8610 passed, 1 skipped, 12 warnings in 451.46s (0:07:31)` (the 12 warnings are those of `0c6ff6de`); load averages 6.53, 8.02, 7.10 at 21:19 (other sessions on bigboss), so the time is not a timing measure |
| Lint, format, types on `f23ffe10` | `ruff check src tests benchmarks`, `ruff format --check src tests benchmarks`, `ty check src` | all clean |

The whole suite also ran with coverage after each task and each fix wave (99.37 % to 99.40 %). The PyPy lane, CPython
3.12, 3.13 and 3.15, the docs build and the long benchmarks were not run.

## Changed expectations

No expectation of plan 1's or plan 2's tests changed; the generic keyword is tested in `tests/intralogistics/test_lanes.py`.
Within plan 3's own tests, every moved expectation is listed with its cause in the acceptance file: Task 43 (orders 1 to
3 arrive in the intake gate, T-01), Task 44 (E-04 at activation), the review of parts A and B (a missions slot decides
only its own types), W72 (AC-49's service nodes 101 to 103, the short last legs 17/17/9/17 to 15/15/9/9, AC-07 (c),
the backbone tests, AC-32, the joint-controller test, the chronology's A-1 chain by 6.3 s, network and builder pins)
and W77 (the SR-03A gate's aisle waits, SR-01 `N_B = 2` and shared, AC-23, K-06 run both ways, the joint-controller
test, the trigger sets). The chronology fixture moved only by W72's 6.3 s, with its rule cited; it was never set to a
run.

## Decisions taken that the plan did not fix

Rulings of the coordinator on Davide's delegation (design §4): W72 (rack aisles as zones, remedy A with A2), W73 (W71
stands), W74 (W69 confirmed), W75 (`StayInPlace` not among the plant's named rest policies), W76 (a slot may read the
demand's laws from the configuration), W77 (W72's second half: the reference policies keep one active mission per rack
aisle), W78 (plan 4's reference policies give a held aisle to the oldest open request whatever its fleet).

The controller's rulings, each with its cost if wrong:

- The plant reads private generic names instead of new hooks: `Coordinator._view` (the view), an override of
  `Coordinator._invalid` (`rule_id`), `View._route`, `control._listening`, `env.entities._names`. Cost: a refactor of
  those names breaks the plant; the generic follow-ups below remove them.
- `test_controller` keeps its name with `__test__ = False`; `PlantView.start_node`, `orders()` and both `entered_at`
  keep their names. Lines are `line-L<i>`; the stand's automatic placement moves in SR-01 (no test pins it).
- `pallet_committed` is not a refusal of `check_assign`; `pallet_not_available` (C-05) refuses a replacement;
  `order_completed` comes before `order_assigned_once` (AC-38 after completion fails `order_completed`).
- E-04's first decision point is plant code (`VEHICLE_IDLE` for every vehicle at activation).
- A joint controller decides rest (F-13's end-of-round check holds for it, slot `controller`); a missions slot answers
  only its own mission types; `PERMITTED` is checked only inside a round.
- W72's zone is one per service aisle, not one per block as the 18:35 addendum first said: a zone per block still
  deadlocked SR-03A in 4, 10 and 9 of 50 runs of the investigation's families, and the addendum lets the prototype that
  passes decide the zone's nodes. Cost: an aisle's two blocks are exclusive together, less throughput in a transverse
  warehouse.
- "No corridor over an aisle" is a generic keyword (`ReservationController(no_corridor=)`, default empty) filled by the
  builder, not a rule over every capacity-1 hold-back zone (that form fails 19 generic tests); unknown ids raise, a bare
  string is refused.
- Every node of an aisle zone is a service node (W56's "a rack's aisle nodes"), so no vehicle rests inside an aisle.
- `cross_aisle_capacity` of 1 under congestion reopens the SR-03A deadlock: documented in G-36, not refused by
  validation. Cost: a user can configure it and meet the deadlock.
- With W77 on, `test_controller`'s policy serves A first and starves B in a single-aisle plant (in SR-01 B1 waits from
  631.9 to 760.3); recorded in the policy's docstring and the acceptance record. W78 fixes plan 4's named policies.
- A replacement makes the previous pallet available without a trigger, and two frees of an aisle raise no
  `AISLE_LEFT` (a `replace_pallet` moving a B mission's origin; a stalled segment on the way out): documented.
- Row and node occupancy are not a view query (plan 4's `row_held` builds its own).
- SR-03A's fixed demand of ten orders is ten orders 300 s apart, each SR-01's composition and times.

## Left open, and for whom

- **Plan 3c, interfaces this part made different from its text** (its file carries notes where W72 to W77 apply): AC-55
  is already compared event by event in `test_sr01.py::test_sr01_order_1_matches_the_chronology` (rule off), and Task
  47 names a second test; Task 47's SR-03A lane test can now pass (SR-03A runs to 3600; the test itself is plan 3c's); the coordinator keeps a demand `Order` only until its
  truck arrives (Task 45's `Plant.demand_trace` keeps its own record); `PlantCoordinator.inputs` gives `rule_id`,
  `type`, `order`, `area` and `helpers` (Task 48 adds the rest); `PlantView.orders()` and `eligible()` leave out
  completed orders; `PlantView.dock_queue` lists the orders not yet entered, `PlantCoordinator.dock_queue` the whole
  T-02 queue; the configuration types are not exported from `simulatte.intralogistics.plant` (Task 49); generic pallet
  and mission ids count from 0, the fixture's from 1 (mapped in the test); AC-07 is four `test_ac07_*` tests; the guide
  says `ROW_LEFT` and `AISLE_LEFT` come from `PlantRules.departed`.
- **Plan 4:** W77 and W78 (P4-D18: one queue by opening time, the 450-run measurement and its stop condition); an
  independent chronology of SR-01's first order with the rule on, derived by hand for the named policy before its
  regression (Task 57); W75 (`StayInPlace` leaves the named registry); at a `ROW_LEFT` round the leaving vehicle still
  stands on the access node (the direction is `fleet.executor.head(agv)`); `free_vehicles` is in fleet index order;
  the test policies rank by `view.route_cost`, plan 4 by `route_length`.
- **Known limits recorded, not treated:** W71's first residual on SR-03A's internal cross aisle and one shape of SR-01
  shared with random demand exist with the zones alone and not with W77's rule; a held-back waiter for an aisle may
  stand on a capacity-1 line node (SR-01's `L1`), and where a row's junction is also an aisle's junction it may wait on
  the row's access node holding the row (reasoned, not run; G-38); mechanism 2 of derived corridors (design).
- **Generic follow-ups:** an `inputs(item, error)` hook and a view factory on `Coordinator`; a public listing of entity
  names; `View._route` and `control._listening` public; the deadlock diagnosis lists `missions=()` for a vehicle in a
  mission; the generic view orders vehicles by id text, not by index; `WarehouseRack.service_nodes()` prepares the
  layout if read before activation.

## Processes

Before and after each batch the controller checked for its own leftover processes; none was left. Other sessions'
processes on bigboss were not touched. Every subagent was given the worktree's absolute path, the four-worker limit and
bounded runs, and kept its probes in the git-ignored workspace of the plan. Task 41's implementer left `/tmp/t41`, and
the W77 reviewer a 12 MB copy of the base sources under the git-ignored workspace (deletions were refused by the
permission system).

## Verified and not verified

Verified on `f23ffe10`: the gates above; SR-01's order 1 against the hand-derived chronology with the rule off; SR-02's
charging values; the committed aisle rule on 450 runs of the investigation's families (the W77 review); full replay and
digests of whole plant runs (the review of parts A and B); the generic benchmarks. Not verified: SR-01's order 1 with
W77's rule on against an independent chronology (plan 4 derives it); SR-04 beyond the 50 five-day runs of the W77
review; the platforms and lanes named under Gates; vehicles of positive length in a plant run.
