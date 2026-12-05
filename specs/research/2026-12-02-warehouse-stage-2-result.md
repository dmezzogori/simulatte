# Warehouse release, stage 2 (plan 1b, Tasks 8 to 11): result

Branch `feature/warehouse` in `.worktrees/warehouse`, base `32215328`, executed on bigboss by subagent-driven
development: one implementer per task (Sonnet for Task 8, Opus for Tasks 9 to 11), one reviewer per task (Sonnet for
Tasks 8 and 11, Fable for Tasks 9 and 10), fix rounds amended into the task's commit, then one review of the whole part
by Fable (the gate after Task 11) with its fixes in three commits, each re-reviewed. Plan:
`plans/2026-12-02-warehouse-1b-fleet-layer.md`. The acceptance record of plan 1,
`specs/research/2026-12-02-warehouse-1-acceptance.md`, holds every changed expectation of an existing test with its
cause (sections Task 8 to Task 11 and "Fixes after the review of the fleet layer"); this note does not repeat it.

## Tasks and commits

| Task | Commit | Subject |
|---|---|---|
| 8 | `e7348673` | feat(intralogistics): pallets, positions and buffers |
| 9 | `baef8b83` | feat(intralogistics): missions, fleet commands, services in phases, places and the mission executor |
| 10 | `93458285` | feat(intralogistics): the coordinator, its decision round and hooks, the controller and the view |
| 11 | `89057139` | feat(intralogistics): stock dispatch, rest and charging slots |
| part review | `967daa27` | fix(intralogistics): close the findings of the review of the fleet layer |
| part review | `78f2ef3f` | fix(intralogistics): one retry per slot and no rest timer behind a stuck wait |
| part review | `e9fad9e0` | fix(intralogistics): no rest target on a parking node that is a service node |
| rulings | `85be56f1` | docs: record Davide's rulings W60 and W61 on the two points left open by the stage 1 review |
| W61 | `f5bbe0ce` | feat(intralogistics): a vehicle in a give-up's retry delay may be moved out of the way (W61) |

All commits are signed and made with `SKIP=pytest`. Fix rounds of a task review were amended into the task's commit
(Task 8 one round, Task 9 one, Task 10 two, Task 11 one).

Davide's rulings on the two points the stage 1 review left open reached the stage through the coordinator after the
part review: W60 (the default speed profile keeps slowing a vehicle with its battery; the guide says that an undersized
battery shows as a slow vehicle before it shows as a failure) and W61 (a vehicle in the retry delay after a give-up may
be moved out of the way). `85be56f1` records them in the design's decision table and restates plans 1b and 1c at the
notes that waited for them; `f5bbe0ce` builds W61 and writes W60's sentence in `docs/guides/intralogistics.md`.

## Gates

| Gate | Command | Commit | Outcome | Output |
|---|---|---|---|---|
| Each task | focused files, whole suite with coverage, ruff, format, ty, by the implementer | each task commit | pass (Task 8: 7000 passed, 99.24 %; Task 9: 7118, 99.27 %; Task 10: 7199, 99.28 %; Task 11: 7250, 99.29 %) | implementers' reports |
| After Task 9: overhead | CI `bench` job, "Mode none" step, replicated in a private temp dir from a `git archive` of the commit (CPython 3.14.3, `--warmup 1 --repeat 5 --processes 3`, head an editable install) | `f5d14049` (Task 9 before its fix round, which touched no per-step path) | pass: released 0.12.0 -25.9 % (u90), -24.5 % (u95), limit +5.0 %; stripped +8.4 %, +7.9 %, limit +12.5 %; load 1.73 at the start, 1.47 at the end | table below |
| After Task 11: part gate (three transfers) | `test_stock_slots.py::test_three_transfers_keep_the_018_times` | `89057139` and every later commit | pass: missions conclude at 20.976315789473684, 20.976315789473684, 59.7914673046252 on `vehicle-0`, `vehicle-1`, `vehicle-0`; final levels 35.0 and 75.0 | the test |
| After Task 11: part review | one review of the part against §5.1 to §5.5 and W25 to W29 (Fable), with the two named checks | `89057139` | with fixes: five Important findings (I1 to I5) and seven minor; both named checks pass (below) | this note |
| Fix re-reviews | scoped re-review of each fix commit (Fable), probes re-run | `967daa27`, `78f2ef3f`, `e9fad9e0` | the first found three regressions of its own I1 change (N1 to N3), fixed in `78f2ef3f`; that one left R1, fixed in `e9fad9e0`; last verdict Approved | this note |
| W61 review | review of `f5bbe0ce` as a task (Fable), with probes: 60 stress runs with 1,329 give-ups and 1,433 make-way routes and a monitor of restarts and delays; charges decided in and around the delay; determinism on CPython and PyPy | `f5bbe0ce` | Approved; three minor findings (below) | this note |
| Overhead on the code of the part review | as after Task 9 | `e9fad9e0` (W61's commit touches no per-step path) | pass: released -27.1 %, -25.1 %; stripped +6.9 %, +7.9 %; load 2.84 at the start, 3.58 at the end (other sessions were running) | table below |
| Final | `uv run --all-extras pytest -n auto -p no:cacheprovider`, `ruff check src tests`, `ruff format --check src tests benchmarks examples docs`, `ty check src` | the final commit of the stage (this note) | see "Final run" | "Final run" |

Overhead, after Task 9 (`f5d14049`):

```
| cpython 3.14.3 | jobshop10-u90-5k.json | simulatte 0.12.0 `none` | head `none` | 0.647 s (0.008) | 0.479 s (0.006) | 0.741 | -25.9% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u90-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.442 s (0.003) | 0.479 s (0.006) | 1.084 | +8.4% | +12.5% (10.5% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | simulatte 0.12.0 `none` | head `none` | 0.688 s (0.010) | 0.520 s (0.003) | 0.755 | -24.5% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.482 s (0.003) | 0.520 s (0.003) | 1.079 | +7.9% | +12.5% (10.5% + 2.0%) | pass |
```

Overhead, final code (`e9fad9e0`):

```
| cpython 3.14.3 | jobshop10-u90-5k.json | simulatte 0.12.0 `none` | head `none` | 0.670 s (0.025) | 0.488 s (0.006) | 0.729 | -27.1% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u90-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.457 s (0.008) | 0.488 s (0.006) | 1.069 | +6.9% | +12.5% (10.5% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | simulatte 0.12.0 `none` | head `none` | 0.702 s (0.032) | 0.526 s (0.003) | 0.749 | -25.1% | +5.0% (3.0% + 2.0%) | pass |
| cpython 3.14.3 | jobshop10-u95-5k.json | 0.12.0 without env.debug calls `none` | head `none` | 0.488 s (0.007) | 0.526 s (0.003) | 1.079 | +7.9% | +12.5% (10.5% + 2.0%) | pass |
```

The cost of the settling step with a coordinator registered (asked by the stage 1 note for plan 1b, Task 10; not in the
plan): 200,000 timeouts at mostly distinct instants, so one settle pass per event (the worst case), CPython 3.14.3 on
bigboss, median of seven runs each: no callback 0.506 µs per event, a `Coordinator` registered and no trigger raised
0.649 µs per event, ratio 1.28 (+0.14 µs per instant). Measured on `d8ccd80c` (load 2.85) and again on `e9fad9e0` (load
2.65, other sessions running): indicative, not a timing on a quiet machine. A model without a coordinator pays nothing
(the overhead gate above).

### The part review's two named checks

- **No path of the new layer reads a private member of another object.** Every crossing is a library-use name the
  plan gives (`Position._take`, `Position._place`, `AGV._consume`, `fleet._count_traffic`, `Holder._begin_service`,
  `Holder._end_service`) or one sanctioned by a ruling below: the coordinator writes `pallet._request` and imports
  `control._register_coordinator`; `Fleet` calls `env.layout._validate_fleet`, the same check `FleetCoordinator`
  makes. Policies and the view read public members only. Pass.
- **Every reservation has a live owner at every event.** Traced through revoke, replace, pre-emption by an assignment
  and by a charge, a station grant during a move, the give-up of a mission and of a move, sink removal, source refill and
  failure; and a stress probe of the reviewer (five slot and traffic configurations, eight seeds, `FullReplay`,
  `PalletInvariants` and a monitor of parking and station places) found no violation. Pass. Event sequences of the same
  runs are identical under `PYTHONHASHSEED` 0, 1 and 12345 on CPython 3.14.3 and on PyPy 3.12.

## Changed expectations of existing tests

All are in the acceptance record with old value, new value and cause. In summary: the `agv` state gains `pallet`
(Task 8), `mission`, `queue` and nullable `battery`/`battery_capacity` (Task 9), and the parking and station states
gain `reserved` and `queue` (Task 9), so every pinned fingerprint of a run with a vehicle or a facility was re-pinned,
with the events compared payload by payload against the base (identical); eight Studio map frames and the
`example_traffic` trace were regenerated (only the new fields differ); a vehicle in `CHARGING_WAIT` drains idle power
(`test_idle_power.py`, renamed, and safety run 100045) and is idle as traffic sees it (one parametrised case of
`test_traffic.py`); the view's allow-list gains `busy` and `charging` (Task 11); the rest slots also listen to
`PLACE_FREED`, and a revoke of a ready vehicle's only mission also raises `VEHICLE_IDLE` (part review I1, I2). No count of
stuck waits of the old coordinator's tests moved. No test of `FleetCoordinator` changed otherwise; no test was deleted.

## Decisions the plan did not fix

Rulings of the controller, in the order they were made, each with what it costs if wrong.

1. P1. Task 8's `PalletInvariants` checked reservation owners by their `state` name (missions came in Task 9), with a
   stand-in mission; Task 9 tightened it to live `Mission`s of a live fleet. Cost: none found.
2. P2. `Pallet._request` is private, read by `Pallet.request` and `Buffer.available`, written by the coordinator (Task
   10). Cost: one library-use private write (below).
3. P3. Task 9 created `control.py` with `Trigger`, `InvalidDecision`, `RULES` and `register_rules` in their final form,
   since Task 9's commands need them; Task 10 added the rest. Cost: none.
4. P4. The overhead gate of Task 9 was run by the controller after the task's commit. Cost: none.
5. P5. The settling step's cost with a coordinator was measured (above), at a load that makes it indicative only.
6. Task 8: `Position._take(agv)` takes the vehicle (the plan writes `_take()`): a pick-up's physical event moves the
   pallet onto the vehicle in one step, so the recorded state is right after every event. `position.released` is
   emitted before `pallet.moved`. `buffer` was added to `BOUND_KINDS` in `studio/packages/trace/src/layout.ts` (the
   reader otherwise refuses a bundle with a buffer target). Cost: none found.
7. Task 8 fix: the pallet book holds pallets by weak reference (`WeakValueDictionary`); the first version kept every
   environment that ever held a pallet alive. A holder must remove its pallets before it is dropped (docstring).
8. Task 9: `InvalidDecision` carries `slot` in `args`, so it survives SimPy's re-raise; a third positional argument is
   the slot. Cost: none.
9. Task 9: `env.layout._validate_fleet` is sanctioned as a library-use private call. Follow-up: a public
   `Layout.validate_fleet` when plan 1c, Task 18 removes `FleetCoordinator`. Cost: one private read remains.
10. Task 9: `replace_pallet` calls `rules.check_replace` and not `rules.check_revoke` (the plan says "as `revoke`"): a
    replacement is not a revocation, and plan 3b uses `check_replace` only. Cost: a rule that wants both says so in
    `check_replace`.
11. Task 9: `charging.ended` keeps its `slots_in_use` touch until Task 18 (the plan says "none"; the old coordinator
    still releases a slot through it). The new layer's `charging.ended` carries no delta. Cost: none.
12. Task 9: a revocation emits `mission.revoked` and no `mission.state_changed` (an unstarted mission has no vehicle
    state to change; `mission.started` and `mission.concluded` are each preceded by their `mission.state_changed`).
    Collectors of plan 3c must subscribe to `mission.revoked`. Cost: none.
13. Task 9: `send` to a parking area or a station of another fleet is refused with `unknown_station` (the plan has the
    rule for `charge` only); a `ChargingStation` named by `send` stands for its node and reserves nothing; `send` with a
    purpose outside the three raises `ValueError`. The rule name for a foreign parking area should be settled before
    plan 1c, Task 19 documents the rule names. Cost: a misnomer in diagnoses.
14. Task 9: `MissionExecutor` has public queries and notifications beyond `start`, `move`, `charge` (`busy`, `moving`,
    `charging`, `waiting_to_charge`, `delayed`, `granted`, `revoked`), so that the fleet reads none of its private
    members. A rest or make-way move pre-empted before its process ran does not travel at all.
15. Task 9: a mission given to a moving vehicle and revoked before it comes to rest never starts (found by the task
    review: the first version started the revoked mission). A move's give-up keeps no retry delay.
16. Task 10: the SimPy floor is raised to `simpy>=4.1.2` (`pyproject.toml`, `uv lock`; only the specifier changed): the
    plan's rule that running past an instant at which `run(until=...)` stopped applies that instant's decisions holds on
    4.1.2 (which reschedules the stopping event) and not on 4.1.1. Pinned by a test. The changelog of plan 1c, Task 19
    must name it. Cost: users on an older SimPy upgrade.
17. Task 10: the round's `_in_round` flag is reset in a `finally`, so a non-failure exception from `apply` does not
    disable later rounds.
18. Task 10: transport requests. A request closed by an `Assign` stays closed when its mission is later revoked (a model
    that wants the transport again opens a new request). `remove_pallet` refuses a pallet with an open request. The
    round refuses an `Assign` or a `ReplacePallet` whose pallet has an open request it does not name (`request_mismatch`);
    a direct `fleet.assign` of such a pallet is not refused and meets the `ValueError` when a sink removes the pallet
    (documented). Cost if wrong: a model expecting a request to reopen opens a new one.
19. Task 10: the coordinator writes `pallet._request` and imports `control._register_coordinator` (a weak
    per-environment registry through which positions raise their triggers without importing the coordinator).
    Library-use, like `Position._take`. Cost: two private crossings remain.
20. Task 10: the coordinator is built before activation; `max_round_decisions` counts every item including `Wait`;
    `decision.applied.decision` is the kind in snake case and the diagnosis keeps `repr(item)`; a make-way target that
    is a parking area's node is sent as that area.
21. Task 11: the view gains `busy` and `charging`, and later `standard_target(agv, *, parking=True)` and
    `on_service_node(agv, node=None)`; the dispatch slots also skip a request without a loaded route from the pallet to
    the destination (the fleet would refuse it); `EnergyAware`'s "nearest station" is the one of least route cost.
22. Task 11: the brief's wording of `test_energy_aware_reserve_covers_the_rest_move_after_a_mission` cannot hold with
    one starting level (the ready rule before the mission and the idle rule after it compare the same sum), so the
    covering case starts at the boundary level; the test's docstring says why.
23. Task 11 and part review I1: the stock rest slots move a vehicle whose charge has ended and that still stands on its
    station's node, under any traffic controller (the plan says `StayInPlace` does nothing under free flow): the place
    is held until the vehicle leaves (W48, E-07) and it takes no mission until then (§5.4, W55), so leaving must be
    decided by someone, and the rest slot is the slot for it. When asked, they examine every vehicle that must move, not
    only those raised in the round; they listen to `VEHICLE_IDLE` and `PLACE_FREED`; when such a vehicle has no target
    and some vehicle is making progress (busy and in neither `TRAFFIC_WAIT` nor `OPERATIONAL_WAIT`) they answer
    `Wait(now + retry_after)` (new keyword, default 1.0), otherwise None. Cost if wrong: a deviation from the plan's
    letter for `StayInPlace`; periodic re-asks while a vehicle has no target (about 2,000 `Wait` answers over 3,000
    time units in the reviewer's small worlds).
24. Part review I2: a revoke of the head mission of a vehicle with nothing in progress raises `VEHICLE_IDLE` (queue now
    empty) or `VEHICLE_READY` (a follower is now the head). Cost: none.
25. Part review I3: `Holder._begin_service` and `_end_service` were built (Task 8 had left them out) and the service
    events go through them, with a keyword-only `deltas=`; plan 2 records `rack.serving` and `truck.inside` there.
26. Part review I4: for a vehicle whose charge request is queued, the stock rest slots make only the move off a service
    node and never a parking move; the docstring sentence the plan gave ("a `Charge` makes the vehicle busy, so the rest
    slot does not move it") is corrected for a full station. W48 says the vehicle "may" be moved; a parking move spends
    energy no charging rule budgets (the reviewer's free-flow probe failed `battery_depleted` in eight of eight seeds
    before, in none after). Cost if wrong: a queued vehicle stays where it queued unless on a service node. For Davide to
    confirm (decided by him on 2026-12-03 as W62).
27. Part review M2: `Fleet.send` to a bare node that is a parking area's node is a send to that area (reservation and
    `parking_full`), as F-16 asks. M3: annotations in final form (`Mission`, `TransportRequest`). M7: a test records a
    trace of the new layer and checks and verifies it.
28. Part review N1 to N3 and R1 (regressions of the first fix commit, and one residual): a second and third narrow fix
    round, against the single fix wave the method prescribes, because stage 3 builds on this code with no review in
    between. The coordinator keeps one pending timer per slot, the earliest (a `Wait` answered while an earlier retry is
    pending schedules nothing; stated at `Wait` and in the slot protocols); `NearestParking` names no area on a node the
    vehicle may not rest on; `View.standard_target` excludes the fleet's parking nodes that are service nodes under
    occupancy control (`travel.standard_target` and `Coordinator.make_way` are unchanged).
29. W61, what the ruling leaves open: `send` with purpose `make_way` and `Coordinator.make_way` accept a vehicle in its
    retry delay, and `send` with purpose `rest` still refuses it ("moved out of the way" is make-way). The delay keeps
    running during the make-way move: when the move ends first the vehicle waits in `TRAFFIC_WAIT` for the rest of the
    delay, then is ready, as after an uninterrupted delay; when the delay ends first it is ready at the move's end. A
    charge decided during the delay clears it. The `CHARGING_WAIT` exception (rest and make-way) applies whatever the
    vehicle's mission queue, which closes the case the part review found (a ready vehicle whose charge was queued at a
    full station could be neither rested nor made way). Cost if wrong: a mission restarts no earlier than the policy's
    delay; a rest slot cannot park a vehicle in its delay.
30. No further fix round for the pre-existing loop the W61 review found (below, plan 1c, Task 13): the failure is loud
    (`stalled`, with a diagnosis) and appeared under a non-default policy. Cost if wrong: stage 3 meets it in migrated
    worlds.

## Interfaces of later plans that this stage made wrong or must be told

- **Plan 1c, Task 12 (builder):** vehicles that start on a parking area's node are parked only if the builder calls
  `ParkingArea.arrive` before activation. A model with charging and no rest slot keeps charged vehicles on their
  stations (documented in `Controller`).
- **Plan 1c, Task 13 (migration of tests and random worlds):** the restated make-way test "ends at once" has routes
  `[0.0, 2.0]` instead of `[2.0]` (W42; acceptance record, Task 10); the make-way chain is not ended by a direct
  `fleet.assign` to a vehicle on a make-way move, and a charge that pre-empts one leaves the chain until the next
  `VEHICLE_IDLE` (a refused make-way, a wait reported stuck); a rest move whose first claim gives up at once is sent
  again by the stock rest slot at the same instant until `settle_limit` fails the run as `stalled` (9 of 60 stress runs
  of the W61 review, with `max_give_ups=50`; identical before W61; a move's give-ups are not counted against
  `max_give_ups`), and the make-way path has a guard for that case that the rest slots lack; in the reviewer's stress worlds under
  `ReservationController`, depletions remain where a vehicle queued to charge makes a move off a service node or a
  step-aside that no charging rule budgets: the retuning of the random worlds' batteries must allow for it.
- **Plan 1c, Task 18:** a public `Layout.validate_fleet`; `charging.ended` loses its `slots_in_use` touch;
  `ChargingStation.swap`'s `finally` is still unguarded; `ChargingStation.request` stores `until`, which nothing reads
  (the executor keeps it).
- **Plan 1c, Task 19:** document that `View.moving_vehicles` may hold a vehicle with a queued mission (in its retry
  delay, or queued to charge), to which `Assign(after=None)` is refused `vehicle_busy`; the SimPy floor, the rest slots' must-move rule and `retry_after`, the one-retry rule
  of `Wait`, the request lifecycle (ruling 18), `mission.revoked` without `mission.state_changed`, and that
  `TravelExecutor.stop_node` read by a subscriber of an event at a node passed at speed gives that node.
- **Plan 2, Task 26:** `MissionExecutor._travel` returns `ARRIVED` before the travel executor sees `tail` when the
  vehicle is already on the goal; a non-empty tail would be skipped.
- **Plan 3b, Task 42:** `replace_pallet`'s route check uses the vehicle's start node, which during a charge travel is the
  node it left (E-08 recomputes origins after a charge).
- **Plan 3c:** `mission.started_at` is overwritten at a restart after a give-up.
- No plan file was changed.

## Left open

- **Open 1 and Open 2** are closed by Davide's rulings W60 and W61 (above). He was notified once by this session, at the
  start of Task 9; the rulings came through the coordinator.
- W61's review left three minor findings: the charge decided during a make-way move in the delay has no test of its own
  (the reviewer's probe bodies exist); nothing is raised when a vehicle returns to `TRAFFIC_WAIT` after its make-way
  move, so the traffic controller's check of waits with no review left waits for the delay's end (bounded by
  `retry_after`); and `View.moving_vehicles` may now hold a vehicle with a queued mission (plan 1c, Task 19).
- **Ruling 26 (I4)** is for Davide to confirm (he confirmed it on 2026-12-03 as W62).
- Recorded and not changed: the round's stay rule tests `view.idle_vehicles()`, which leaves out a charged vehicle on
  its station and a queued vehicle, so a custom rest slot that leaves them fails nothing (part review M1); no vehicle
  trigger is raised at activation, as the plan says, while companion E-04 says the charging slot is asked for every
  vehicle at the start (M4); a stalled travelling vehicle counts as making progress for the rest slots' `Wait`; a
  `Fleet.send` with purpose `rest` to a parking node that is also a service node is accepted and the stay rule does not
  exempt it; no test with two fleets pins the rest slots' order (fleet, then id); one wasted settle pass when a settle
  callback registered before the coordinator's raises a trigger; `POSITION_FREED` before activation is recorded only if
  the coordinator already exists; the dispatch slots evaluate a route per open request and idle vehicle on every
  question (a note for the large-fleet benchmark); `NearestIdle`/`RoundRobin` do not ask holders' `check_reachable`
  (plan 2, Task 26).
- Minor findings deferred to plan 1c: `_place` does not check that the vehicle carries the pallet it places; a buffer's
  pick and put times accept `True`; no TypeScript test of a buffer target with `node_ids`; `layout/auto.py`'s error text
  omits `buffer`; no test pins the absence of the self-transition fixed in Task 9's round; the reverse-order settle test's
  `event` variant does not reach the case its docstring names (the `process` variant pins the floor).
- `CLAUDE.md`, `docs/` and the skills do not describe the new layer yet (plan 1c, Task 19).

## Verified and not verified

Verified: each task's tests and the whole suite at each task (implementers' runs), each task review and each scoped
re-review, the part review with its probes (reservation ownership, private members, determinism on CPython 3.14.3 and
PyPy 3.12, a recorded trace that checks and verifies), the overhead gate after Task 9 and on the final code, the part
gate's three transfers, and the final run below.

Not verified: the whole suite on CPython 3.12, 3.13, 3.15 and the PyPy lane (only the reviewer's determinism probe ran on
PyPy); the overhead gate on PyPy; the Playwright map screenshots (Linux baselines); the docs build; the TypeScript tests
after Task 9 (Task 8's implementer ran `pnpm -r test`; Task 9's reports it passing); the settling-step cost on a quiet
machine.

## Final run

`uv run --all-extras pytest -n auto -p no:cacheprovider` on bigboss (Apple M4 Pro, CPython 3.14.3, load average 1.84
at the start), on the tree of the final commit of the stage (this note; the amend that writes this section changes
nothing else), then `ruff check src tests`, `ruff format --check src tests benchmarks examples docs` and `ty check src`:

```
TOTAL                                               27096    119   9352    137    99%
Coverage XML written to file coverage.xml
Required test coverage of 99% reached. Total coverage: 99.29%
=========== 7287 passed, 1 skipped, 36 warnings in 127.76s (0:02:07) ===========
All checks passed!
493 files already formatted
All checks passed!
```

The 36 warnings are the `StarletteDeprecationWarning`s of `tests/core/test_studio.py`, unchanged since the base. The two
load-sensitive tests of `tests/execution/test_replay.py` failed once in each of two implementers' whole-suite runs
under parallel load and passed alone; they passed here.
