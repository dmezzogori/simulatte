# Warehouse plan 3, part C: demand trace, KPIs, failures and documentation — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** amended on 2026-12-04 from the review of plan 1 (`90242def`), section 7 of
[`specs/research/2026-12-02-warehouse-plan-1-review.md`](../specs/research/2026-12-02-warehouse-plan-1-review.md), and
on 2026-12-05 from the review of stage 4 (`a8015033`), section 7 of
[`specs/research/2026-12-02-warehouse-stage-4-review.md`](../specs/research/2026-12-02-warehouse-stage-4-review.md),
with the rulings of the fix round of plan 2 (W68, W69, I2), and on 2026-12-06 from the rulings W72 to W76 of the coordinator
on Davide's delegation (rack aisles as zones, W69 confirmed, `StayInPlace`, what a slot may read of the configuration), noted
at the tasks they touch;
written on 2026-12-02 from the approved design and the companion; and on 2026-12-06, before execution, from a check
of the plan against the code at `ead486f9` (section "Amendment of 2026-12-06" below, which overrides the tasks' text
where they differ).

**Goal:** The recorded, replayable demand trace; the plant's KPI collector and how it attaches; SR-01 compared with
the chronology of Task 39 and checked for determinism; failures of plant runs with the diagnoses the companion asks
for and their reporting in experiments; the guide, example, API pages, `CLAUDE.md`, skills and changelog of the plant;
the amendments to the companion and the design; and the acceptance of plan 3.

**Architecture:** The trace is a canonical JSON Lines file whose SHA-256 is its identity; the plant appends to it as
it issues orders and a run given a trace issues exactly its orders. `PlantKPIs` is a `Collector` scoped to the plant's
coordinator that computes every measure of companion §14 from events alone; `Plant.attach_kpis()` attaches it with
plan 1's `FleetKPIs` and `TrafficKPIs` for each fleet. Failure reporting uses plan 1's typed failures, the depletion
diagnosis of companion E-03 (plan 1, Task 5) and the failed replications' instant and KPIs in experiments (plan 1,
Task 3), and adds the plant's inputs to the diagnosis of an invalid decision.

**Tech Stack:** Python 3.12 to 3.15 and PyPy 3.12, SimPy 4.1, pytest with 99 % branch coverage, uv, ruff, ty;
zensical for the documentation; the TypeScript workspace under `studio/` for the trace fixture's conformance.

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md) §5.7, §6.5, §6.6, §8 to
§10; the companion [`specs/2026-12-02-plant-warehouse-model.md`](../specs/2026-12-02-plant-warehouse-model.md) §5.1,
§5.8, §13, §14, §16, §17. Read both whole before any task.

**Follows:** [part B](2026-12-02-warehouse-3b-rules-and-slots.md). **Followed by:**
[plan 4](2026-12-02-warehouse-4-demand-and-policies.md) (built-in demand generator and named reference policies) and
[plan 5](2026-12-02-warehouse-5-studio.md), Task 69 (the plant drawn in Studio).

## Global Constraints

All constraints of parts A and B hold. In addition:

- A collector is an observer: it reads events and the static description of the plant taken when it is built, never
  live state that a later event changes, and attaching it changes no digest, draw or decision (R-05).
- Every KPI states its unit, its population and its size (M-01); a mean over no observation is absent from the scalars
  (the collectors' `empty=None`), and its count is present and 0. (Amended 2026-12-06: the last clause holds for
  `PlantKPIs`; plan 1's `TrafficKPIs` and `FleetKPIs` leave some counts out over an empty window, and are not changed.)
- The demand trace is canonical: the bytes of a trace are a function of its orders alone, so equal orders give equal
  hashes on every interpreter and under every `PYTHONHASHSEED`.

## Amendment of 2026-12-06: the code at `ead486f9` (check of stage 5c)

A check of this plan against the code at `ead486f9` (an explorer's, 23 disagreements) before execution. Each point below
holds for the task it names and overrides that task's text where they differ. The rulings are the controller's of stage
5c, recorded in the stage's result note; none changes generic code.

**What parts A and B built that these tasks consume.**

- Events a collector reads (plant events in `plant/events.py`, generic in `intralogistics/events.py`): `order.issued`
  (`order`, `sequence`, `issue`, `composition`, `appointment`, `deadline`), `order.completed` (`order`, `loading_end`,
  `truck`); `truck.yard_arrived` (`order`, `dock`) at the actual arrival, `truck.admitted` (`order`, `dock`, `truck`) at
  the entry, generic `truck.departed` (`truck`, `dock`, `pallets`) at the departure; `order.assigned` (`order`, `area`,
  `dock`, `sequence`), `area.freed` (`area`, `order`); `pallet.created`, `pallet.moved` (`source`, `target`: position ids
  `<holder id>/<index>` or a vehicle id), `pallet.removed`; `position.reserved` and `position.released` (`exit`,
  `reason`); `commitment.made` and `commitment.released`; `mission.confirmed` (`mission`, `agv`, `pallet`, `origin`,
  `destination`, `after`), `mission.started` (again after a give-up), `mission.state_changed` (`reason` `gave_up`),
  `mission.revoked`, `mission.concluded`; `agv.move_started` (`from_node`, `to_node`, `loaded`; no length),
  `agv.state_changed`, `service.phase` (no `loaded` field). A mission's type follows from its origin holder's kind:
  stand A, rack B, staging area C. Ids: `area-<g>.<a>`, `dock-D<g>`, `rack-W<k>`, `stand-L<i>`, `line-L<i>`,
  `truck-order-<n>`, vehicles `<key>-<i>`, fleets `fleet-<key>`.
- The coordinator keeps an issued order's `Order` only until its truck arrives (`coordinator.py` `_sources`), and every
  issued order passes `_issue` after `check_order`; `_start_intake` runs at activation and calls the factory once.
  `build_plant` refuses a non-callable `demand` (`builder.py:273-274`): the trace branch goes before that check.
  `PlantCoordinator.inputs` already gives `rule_id`, `type`, `order` and `area` (ids, pinned by tests) and `helpers`.
- Experiments: `ExperimentReport.failures()`, `.missing()` (`Missing.failure_kind`, `stopped_at`, `kpis`), `.table()`,
  `.paired()` (`PairedRow.removed_by_failure`); an error that is not a `RunFailure` gives `failure_kind` None. The
  pattern to copy is `tests/execution/test_scheduler.py:345-409`.
- `Collector.kpis` is a class-level tuple read at `attach`; a KPI name may hold `:`, not `/`.
- Debug mode counts draws per environment, not per stream.

**Task 45.**

- "Draw counts of every stream" means the state of every named stream (`getstate()` over the environment's streams), as
  `tests/core/test_invariance.py` compares them; so in Tasks 45 and 47.
- The pinned trace bytes are those of SR-01's fixed demand of §16.1 (five orders), not of the `DrawnDemand` run, whose
  exponential draws go through libm and are not pinned across interpreters (design §9). `to_bytes` writes every time as
  a float (`check_order` accepts `int` times, and 600 and 600.0 must give the same bytes) and every count as an int.
- `env.artifacts_dir` is a `Path | None` that `Environment` does not create: the plant creates it
  (`mkdir(parents=True, exist_ok=True)`) and flushes and closes the file after each append, since a managed run refuses
  a file that changes while it is collected. A managed run collects artifacts only after a successful run: a failed
  replication's trace is not shipped (stated in the guide).

**Task 46.**

- The events of AC-19's scripted process and of the collector are those listed above: yard waits from
  `truck.yard_arrived` to `truck.admitted`, dock stays from `truck.admitted` to `truck.departed`, orders from
  `order.issued` (deadline) and `order.completed` (`loading_end`), areas from `order.assigned` and `area.freed`.
- Per-plant KPI names (`<area id>:pallets_mean`, `<fleet key>:operational_occupancy`) are set on the instance before
  `attach` (an instance-level `kpis` tuple), with `ty` clean.
- Loaded and unloaded distances: arc lengths from the plant's network graph taken at build (`agv.move_started` carries
  `loaded` and no length), and service phases by their load (`travel_in` loaded, `travel_out` unloaded, as the dock
  defines them). Service times come from `agv.state_changed` (state `service`), since `service.started` and
  `service.ended` are not emitted for a service of base time only.
- "The states of each vehicle in `FleetKPIs` sum to 1.0" reads: the `time_<state>` shares of each fleet sum to 1.0
  (`FleetKPIs` gives a fleet's shares of vehicle-time). AC-34's "counts 0" is about `PlantKPIs`' counts.

**Task 47.**

- AC-55's event comparison already exists, `tests/intralogistics/plant/test_sr01.py::test_sr01_order_1_matches_the_chronology`
  (all 171 events, vehicles, positions, counts; rule off). It moves to `test_chronology.py` as
  `test_ac55_sr01_order_1_matches_its_chronology` (helpers it needs move with it or are imported; no second comparison),
  and gains what it lacks: the order of events within one instant as the fixture gives it, honouring its `unordered`
  pair and `assumed_order` groups, and the KPIs below. `test_sr01.py` keeps its other tests. Not a changed expectation.
- The KPIs: in a run to 3600 the KPIs are window means over three trucks and 18 C missions, not order 1's values.
  The test compares order 1's lateness, yard wait, dock stay and C missions' mean time computed from the run's events
  with the chronology, and the KPIs of a second run of the same set-up with a horizon of 2400.5 s, in which `O_W` is
  order 1 alone (its deadline is 2400): `orders_due` 1, `orders_completed` 1, `lateness_mean` `max(0, loading_end −
  2400)`, `dock_stay_count` 1 with `dock_stay_mean` order 1's `departure − entry`, `c_missions` 6 with
  `c_mission_time_mean` the chronology's mean; `yard_wait_mean` and its count over the waits ended in that window
  (orders 1 and 2), each wait from the events. In the run to 3600 both orders of `O_W` complete.
- The lane test's three runs exist (`test_sr01.py`, `test_charging.py`, `test_aisles.py`); the new test counts, from
  events, the waits for a row, the rows held without a mission and the rest and make-way moves that end where they
  started (`PlantInvariants` keeps no counters), and the waits for an aisle zone. SR-03A's ten-order demand
  `SR03A_ROWS` moves from `test_aisles.py` to `support.py` (both files join the Modify list).
- AC-47 reads: with and without a trace recorder, collectors attached in both, the same digest, trace hash, KPIs and
  stream states; with and without the collectors, the same digest, trace hash and stream states.

**Task 48.**

- The warm-up of a managed run comes from the stopping policy: the driver sets `env.configure_kpis(warmup=)` from it
  before the build and again after it. So `plant_model.py` declares `@simulatte.model(params=Params, horizon=3600.0,
  warmup=W, inputs=("plant.json",))` with `run.warm_up == W` and `run.observation_duration == 3600 − W` in its
  `plant.json`, calls no `configure_kpis`, and no `Params` field overrides `run.warm_up` or `run.observation_duration`.
  The 5a result's sentence that the model must call `configure_kpis` does not hold.
- The experiment's child imports only the project's snapshot and the runtime, never the repository's `tests` package.
  `tests/intralogistics/plant/plant_model.py` is the model's source and imports nothing from `tests.*`: the test copies
  it and `tests/intralogistics/plant/policies.py` (which imports only `simulatte`) into the project root in `tmp_path`,
  writes `plant.json` (`sr01_config().write(...)`, with the warm-up above) and a `pyproject.toml` whose
  `[tool.simulatte.bundle] include` names both modules; the model imports `from policies import test_controller`,
  carries its own fixed demand (SR-01's five orders) and a `Params` switch to a demand that raises `DemandError`, and
  calls `plant.attach_kpis()`.
- The undersized battery's `E_max`, initial charge and the warm-up are chosen so that the failure comes after the
  warm-up and before 3600 (with SR-02's charging at t = 0 a battery too small for the way to the station fails before
  13 s, which is before any positive warm-up).
- The plant's new `inputs` keys go beside the existing ones (for example `residual`, `open_column`, `pick_column`,
  `drop_position`, `truck`, `dock`, `dedication`); `order` and `area` stay ids.

**Task 49.**

- Modify list gains `src/simulatte/intralogistics/plant/__init__.py` (the configuration names, `PlantConfig` and its
  parts, `size`, `validate`, `plant_environment`, are not yet exported; the example and the public-API test need them)
  and `tests/test_docs_run_blocks.py` (`INTRALOGISTICS_BLOCKS` gains `plant_warehouse.py`; `plant.md` with its block
  count joins the executed guides); `CLAUDE.md`'s "the examples page equals the five examples" becomes six.
- The trace fixture: `SEEDS["example_plant"] = 19` as well as `EXAMPLE_FIXTURES["example_plant"] =
  ("plant_warehouse", 2000)` (the second value is events per chunk, not a horizon). `record_example` replaces the
  example's `Environment` with one built without arguments, so the example's `main()` builds `with Environment() as
  env:` (SR-01's warm-up is 0, and the plant uses the environment's seed, W51), not `plant_environment(config)`.

**Task 50.**

- SR-03A's measurement with 100 orders: orders 300 s apart with `SR03A_ROWS`' composition and times extended by its
  rule, to the last order's deadline plus 600 s, under a step cap; report only.
- The chronology's comparison is already recorded under "After Task 43" in the acceptance file; Task 47 adds the KPIs
  and the instant order to it.

## Review Focus

1. A trace replayed with a horizon shorter than the one that recorded it: the orders at or after the new horizon are
   neither issued nor written, the new trace equals `trace.until(horizon)` byte for byte, and its hash is that one's.
   Test in Task 45.
2. A trace file edited by hand (whitespace changed, keys reordered, or a value changed): reading it raises
   `ValueError` naming the first non-canonical line, so a file's hash is always the trace's. Test in Task 45.
3. A run that fails before the warm-up ends: every duration-based KPI is absent (the effective window is empty),
   every count is 0, and the experiment counts the replication apart by kind without using the planned duration.
   Test in Task 46 (`AC-34`) and Task 48.
4. A slot that raises an ordinary exception (a `KeyError` in user code): the run ends with that exception, not with a
   `RunFailure`, and an experiment records it with `failure_kind` None (R-07). Test in Task 48.
5. The plant's KPIs attached after activation: `RuntimeError` naming `attach_kpis`, nothing attached, rather than KPIs
   that silently miss the start of the window. Test in Task 46.

## Sequence and gates

Tasks run in order. Tasks 46 and 47 are the difficult ones and should go to the most capable implementer; Task 49 is
routine. Gates: after Task 47 the comparison with the chronology recorded; after Task 48 the overhead gate; after Task
50 the release gates of the acceptance record.

---

### Task 45 — The demand trace: record, hash and replay (D-70 to D-72, R-02, R-04, design §6.5)

**Create:** `tests/intralogistics/plant/test_trace.py`.
**Modify:** `plant/demand.py`, `plant/coordinator.py`, `plant/builder.py` (`Plant.demand_trace`),
`plant/__init__.py`, `tests/intralogistics/plant/support.py` (`DrawnDemand`).

**Interfaces (produces):**

```python
TRACE_SCHEMA = "simulatte.demand-trace"
TRACE_VERSION = 1
TRACE_FILE = "demand-trace.jsonl"  # the name under env.artifacts_dir


@dataclass(frozen=True)
class DemandTrace:
    skus: tuple[str, ...]  # the master order of the configuration's SKUs
    orders: tuple[Order, ...]  # by sequence, 1, 2, ... without gaps

    @property
    def sha256(self) -> str: ...  # "sha256:" + hexdigest of to_bytes()
    def to_bytes(self) -> bytes: ...
    @classmethod
    def from_bytes(cls, data: bytes) -> DemandTrace: ...  # ValueError for any non-canonical byte
    @classmethod
    def read(cls, path: str | Path) -> DemandTrace: ...
    def write(self, path: str | Path) -> None: ...
    def until(self, horizon: float) -> DemandTrace: ...  # the orders whose issue is before horizon


class Plant:
    @property
    def demand_trace(self) -> DemandTrace: ...  # the orders issued so far
```

The format, fixed: UTF-8, lines ended by `\n`, no other whitespace. Line 1 is the header
`{"schema":"simulatte.demand-trace","skus":[...],"version":1}`; each following line is one order,
`{"appointment":...,"composition":[["S1",4],["S2",2]],"deadline":...,"deviation":...,"issue":...,"profile":null,
"sequence":1}`: keys sorted, separators `,` and `:`, times as JSON numbers in Python's shortest round-trip `repr` of
the float, counts as integers, composition in the order's order (D-01). Nothing else is in the file: no generator
identity, seed or policy, so that a replay writes the trace it was given. The hash is SHA-256 over the file's bytes.

Rules fixed here. The plant records every issued order (D-70: not one at or after the horizon); when
`env.artifacts_dir` is set it writes the header at activation and appends each order's line at its issue, so a failed
run leaves the orders it issued. `build_plant(..., demand=trace)` checks that `trace.skus` equals the configuration's
master order (`ValueError` before anything is built), issues the trace's orders at their times through Task 38's
checks and calls no generator (D-71); its own trace then equals `trace.until(plant.horizon)`.
`DemandContext.stream(name)` is `env.rng("demand." + name)`; a demand stream is drawn only by the generator, never by
the plant or a slot (R-02). `support.DrawnDemand` is a small generator for tests: interarrival from
`demand.interarrival` (exponential, mean from the configuration), lead time from `demand.lead_time`, deviation from
`demand.deviation`, and a composition drawn from `demand.composition` between two SKUs, `Q` pallets each order. It is
not plan 4's generator.

- [ ] Tests: AC-14: `test_ac14_compared_runs_face_identical_demand` (SR-01 with `order_interarrival_time`
  exponential(600) and `DrawnDemand`, one seed: run 1 with `OldestPallet`, run 2 with a test retrieval drawing at
  random from `policy.retrieval`: identical `demand_trace.sha256` and identical `order.issued` events; run 3 given run
  1's trace and a third retrieval: the same hash, the factory never called (a counting factory is passed to runs 1 and
  2 only and counts one call each), line choices or trajectories allowed to differ; a probing slot in each run
  records, at every round, each order's `actual_arrival` (None before its arrival) and finds no `deviation`
  attribute). Review Focus 1 and 2 (`test_a_shorter_horizon_cuts_the_trace`, `test_a_non_canonical_trace_is_refused`).
  Amended 2026-12-06 (W76): a slot may read the demand's laws from `view.config`, the deviation law of truck arrivals
  included (companion D-72 and F-22 as reworded); what it never sees is a realisation before its event. The probing slot's
  check above is about the realisation, an order's drawn deviation, and is unchanged; a read of the configuration is not a
  failure of it, and the test does not count one.
  The bytes of SR-01's trace are pinned (a fixture file) and equal in two fresh processes with different
  `PYTHONHASHSEED`; `to_bytes` and `from_bytes` round-trip; with `artifacts_dir` set the file equals `to_bytes()` at
  the end of the run and, after a run stopped by a `DemandError` on its fourth order, holds the three issued orders; a
  trace whose SKUs differ is refused before building; changing a slot's policy changes no draw of a `demand.*` stream
  (draw counts in debug mode).
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): a canonical demand trace, written as orders are issued and replayable`.

### Task 46 — The plant's KPIs (M-01 to M-12, R-08, design §6.6, P3-D10)

**Create:** `src/simulatte/intralogistics/plant/kpis.py`, `tests/intralogistics/plant/test_kpis.py`.
**Modify:** `plant/builder.py` (`Plant.attach_kpis`), `plant/__init__.py`.

**Interfaces (produces):**

```python
class PlantKPIs(Collector):  # scope: plant.coordinator; keys "coordinator/<name>"
    def __init__(self, plant: Plant) -> None: ...


@dataclass(frozen=True)
class PlantCollectors:
    plant: PlantKPIs
    fleets: Mapping[str, FleetKPIs]  # by fleet key of Plant.fleets
    traffic: Mapping[str, TrafficKPIs]


class Plant:
    def attach_kpis(self) -> PlantCollectors: ...  # before activation; RuntimeError after, nothing attached
```

The window is Simulatte's `observation_window(env)` (`simulatte/kpi.py`): `[t_0, t_1)` after `plant.run()`; `[t_0,
t_stop]` after a failure, whose length is the effective duration `D_eff` (R-08); `D_eff <= 0` leaves every
duration-based KPI absent. `D` below is `D_eff`. The KPIs, each with its unit, population and value, by companion
rule:

- Run (R-08): `planned_duration` (s, `observation_duration`), `observed_duration` (s, `D_eff`: the length of the
  window, so after a failure `stopped_at` less the warm-up, not `stopped_at`, and absent when the failure came before
  the warm-up ended).
- Orders (M-02), population `O_W`, the orders whose deadline is in the window whatever their issue: `orders_due`,
  `orders_completed` (`loading_end < t_1`), `orders_incomplete` (orders); `incomplete_share` (incomplete over
  `|O_W|`, absent when `O_W` is empty); over the completed orders of `O_W`, `lateness_mean` and `lateness_max` (s,
  `max(0, loading_end − deadline)`) and `late_share` (lateness above 0 over completed); over the incomplete orders of
  `O_W` past their deadline at `t_1`, `overdue_count` (orders), `overdue_delay_mean` and `overdue_delay_max` (s,
  `t_1 − deadline`, a minimum delay, never called final).
- Backlog at `t_1` (M-03), every issued order not completed, any deadline: `backlog_past_deadline`,
  `backlog_not_past_deadline` (orders).
- Trucks (M-04): `yard_wait_count` (trucks) and `yard_wait_mean` (s, `entry − actual_arrival`) over waits ended in
  the window; `yard_wait_open_count` and `yard_wait_open_mean` (clipped) over trucks in the yard at `t_1`;
  `dock_stay_count` and `dock_stay_mean` (s, `departure − entry`) over departures in the window;
  `dock_stay_open_count` and `dock_stay_open_mean` (clipped) over trucks at docks at `t_1`.
- Throughput (M-05): `truck_throughput` (departures in the window over `D`, 1/s), `pallet_throughput` (drop-offs into
  trucks in the window over `D`, 1/s), not limited to `O_W`.
- Docks (M-06): `dock_utilization` (clipped occupation of all docks over `N_docks × D`).
- Racks (M-07), over all rack slots: `rack_occupancy_mean` and `rack_occupancy_max` (pallets present, time-weighted
  and maximum), `rack_occupancy_relative` (the mean over the capacity), `rack_free_mean` and `rack_reserved_mean`
  (slots, time-weighted free, and reserved for drop-offs).
- Staging areas (M-08): `staging_pallets_mean` (pallets), `staging_assigned_share` and `staging_assigned_empty_share`
  (ratios, the mean over areas), and per area `<area id>:pallets_mean`, `<area id>:assigned_share`,
  `<area id>:assigned_empty_share`.
- Missions (M-09), for `t` in `a`, `b`, `c`, over missions concluded in the window: `<t>_missions` (count),
  `<t>_mission_time_mean` (s, confirmation to conclusion), `<t>_active_time_mean` (s, start to conclusion),
  `<t>_loaded_distance_mean` and `<t>_unloaded_distance_mean` (m, arcs and service phases by load),
  `<t>_service_time_mean` (s); over missions started and not concluded at `t_1`, `<t>_open_missions` (count) and
  `<t>_open_partial_mean` (s, clipped time since the start).
- Occupancy (M-11), per fleet key and in total: `<fleet key>:operational_occupancy` and `operational_occupancy` (the
  time with a started mission, its waits included, over `N × D`), `<fleet key>:productive_activity` and
  `productive_activity` (mission travel and services over `N × D`, without moves to parking, stations or out of the
  way).

M-10 (time by exclusive state, summing to `D` per vehicle) and M-12 (traffic waits, stuck waits, deadlocks, charges,
energy) are `FleetKPIs` and `TrafficKPIs` of plan 1 (amended 2026-12-04: the traffic counters of plan 1's `TrafficKPIs`
are `deadlocks_resolved` and `deadlocks_unresolved`, counted from `traffic.deadlock` events with a victim and with the
action `unresolved`; there is no `deadlocks` KPI, so M-12's deadlock line and every test below name those two), attached
by `attach_kpis` for every fleet. A pallet with an exit reservation counts as present in its rack until its pick-up ends
(M-07); the truck bed is counted once per pallet, in the mission's loaded and unloaded distances (T-06). During a
give-up's retry delay the vehicle is in `TRAFFIC_WAIT` (M-10, P3-D10; plan 1, Task 9 records it).

The collector reads events alone, and three facts of plan 1's mission events bear on M-09 (amended 2026-12-04, review of
plan 1, plans 3a to 3c). A mission that gives up goes back to the head of its vehicle's queue and starts again: it emits
`mission.started` again and `mission.started_at` is overwritten at each start, so "start" in `<t>_active_time_mean`,
`<t>_open_missions` and `<t>_open_partial_mean` is not fixed by M-09 for such a mission; the task states which start it
means (the events hold every one, the attribute only the last), records it in the acceptance file's Decisions and tests
a mission that gave up and restarted. A revocation emits `mission.revoked` and no `mission.state_changed` (an unstarted
mission has no vehicle state to change), so a collector that follows confirmed missions drops one on `mission.revoked`.
And `replace_pallet` emits no event that names the mission's new pallet (review M8): a reader learns a queued mission's
pallet from `mission.confirmed` only, and after a replacement it pairs `position.released` (reason `replaced`, `exit`
true) with the `position.reserved` of the same mission, or reads plant part B's `commitment.released` (`replaced`) and
`commitment.made`, which name the order, the pallet and the mission.

- [ ] Tests: AC-19: `test_ac19_clipping_and_separate_denominators` (a plant whose demand is an empty trace, warm-up 10
  and observation 10, and a test process emitting the plant's order, truck and dock events at scripted instants: dock
  stays [5, 15) and [15, 25) give clipped occupations 5 and 5 and `dock_utilization` 1.0 with one dock; order X with
  deadline 12 incomplete gives `overdue_delay_mean` 8; order Y with deadline 14 completed at 17 gives `lateness_mean`
  3 over one completed order, `incomplete_share` 1/2 over two; the open stay is in `dock_stay_open_count`, not in
  `dock_stay_count`). AC-34: `test_ac34_no_order_due` (a run with no order in `O_W`: `orders_due` 0, the lateness and
  share KPIs absent; a run failing before `t_0`: `observed_duration` absent, counts 0, `planned_duration` kept).
  AC-18: `test_ac18_open_activities_at_the_horizon` (SR-02 with a test charging slot that sends only the B and C
  vehicles to charge at the start, so that A carries order 1's pallets meanwhile, and the horizon set at an instant,
  read from a first run, at which an A mission, a production and a charge are in progress: none of the three
  completes; no event at `t_1` processed; the mission is in `<t>_open_missions` with its clipped time, the charge's
  time is in `time_charging` up to `t_1`). Review Focus 5. Values on SR-01 with `test_controller` up to 900 s computed
  in the test from the run's events independently of the collector (rack and staging integrals, mission counts and
  means); `operational_occupancy` excludes rest moves and `productive_activity` excludes waits; the states of each
  vehicle in `FleetKPIs` sum to 1.0; the digest equal with and without `attach_kpis`.
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): the plant's KPI collector over the observation window`.

### Task 47 — SR-01 against its chronology; determinism (AC-55, AC-47, R-05, design §9, §10)

**Create:** `tests/intralogistics/plant/test_chronology.py`, `tests/intralogistics/plant/test_determinism.py`.
**Modify:** `specs/research/2026-12-02-warehouse-3-acceptance.md` (SR-01 order 1 chronology: the comparison).

- [ ] Test: AC-55: `test_ac55_sr01_order_1_matches_its_chronology`: SR-01 with `test_controller(config,
  aisle_rule=False)` (amended 2026-12-06, W77: the comparison with the hand-derived chronology uses the test policies
  with the aisle rule off, since the derivation has no such rule; the fixture is never set to a run), the fixed demand of
  §16.1 and `attach_kpis`, run to 3600 with `PlantInvariants`; the events of order 1 (issue, release, assignment, the
  six productions, each A, B and C mission's confirmation, start, pick-up, drop-off and conclusion with vehicle and
  position, truck arrival and entry, last pick-up, last drop-off, exit, departure) equal Task 39's fixture, times
  within `1e-9`, events of one instant in the fixture's order, counts exact. Its KPIs equal the values that follow
  from the chronology: order 1's lateness `max(0, loading_end − 2400)`, its yard wait `entry − 1800`, its dock stay
  `departure − entry`, its six C missions' mean time; both orders of `O_W` complete.
- [ ] A difference is investigated before anything changes: a defect of the code is fixed in this task; an error of
  the derivation is written under the chronology with the rule that shows it, and the fixture is corrected only in a
  separate commit `test(plant): correct the chronology of SR-01's first order` that names the error, listed among the
  items for the maintainer. A difference is never absorbed by changing the expected value to the run's.
- [ ] Tests (`test_determinism.py`): AC-47: `test_ac47_a_subscriber_changes_nothing` (SR-01 with and without a trace
  recorder and every collector: the same digest, `demand_trace.sha256`, KPIs and draw counts of every stream). The
  digest of SR-01 equal in two fresh processes with different `PYTHONHASHSEED`, and pinned; the same for SR-03A with a
  fixed demand.
- [ ] Lane checks on the scenarios (amended 2026-12-05, review of stage 4, I2 and section 7, point 11):
  `test_the_lane_checks_hold_on_the_reference_scenarios` runs SR-01, SR-02 and SR-03A with `test_controller` and their
  fixed demands under `PlantInvariants` with the lane checks of part A (Task 38: the checks of plan 2's `LaneMonitor`,
  or the same checks): no violation, and the number of waits for a row, of rows held without a mission and of rest and
  make-way moves that end where they started is recorded in the acceptance file. These are the scenarios where the
  junctions have capacity 2, the profile is kinematic and the vehicles park, which plan 2's lane stress draws only in
  part of its worlds.
  Amended 2026-12-06 (W72): each rack aisle is one zone of capacity 1 with hold-back, with no corridor over it (the generic keyword
  `ReservationController(no_corridor=)`), and the end aisles of a transverse warehouse are two-lane (companion G-38, G-36), built
  in plan 3b's closing work. SR-03A therefore runs to its horizon under
  `WaitOnly` with `test_controller`, and `PlantInvariants` checks that no two vehicles are inside one aisle zone. A
  deadlock of SR-03A here is not recorded as a known limit: by W72's fallback the work stops with the trace. The numbers
  of orders SR-03A completes by 3600 and of waits for an aisle zone are recorded in the acceptance file with the others.
  The one-active-mission-per-aisle rule (W72's second half, W77) is on by default in `test_controller` (the
  scenarios here run with it; only AC-55's comparison with the hand-derived chronology switches it off). The pinned digest of SR-03A is taken after the zones, and the acceptance file lists the expectations they moved.
- [ ] Focused run, full suite.
- [ ] Commit `test(plant): SR-01 against the chronology of its first order, and determinism`.

**Acceptance (gate):** AC-55 passes against the fixture committed by Task 39, or each difference is recorded as above.
Amended 2026-12-06 (W72): SR-01 as specified still matches the 171-event chronology with the aisle zones built; if a zone
moves a time of the chronology, the rule that moves it is shown before the fixture is touched, under the rule above.
Amended 2026-12-06 (W77): the comparison runs with the aisle rule off; with it on, SR-01 is checked by `PlantInvariants`,
the lane and aisle checks and the orders' completion times (order 1 at 2052.3, three orders by 3600).

### Task 48 — Failures of plant runs and their reporting (F-25, E-03, R-06 to R-09, design §5.7, §10)

**Create:** `tests/intralogistics/plant/test_failures.py`, `tests/intralogistics/plant/plant_model.py` (a decorated
model used by the experiment test).
**Modify:** `plant/coordinator.py` (`inputs`).

Consumed from plan 1: the depletion diagnosis of companion E-03 (`detail` with `level`, `needed`, `cause`, `mission`,
`purpose`, `arc`, `distance`, `route`; Tasks 5 and 9), the deadlock diagnosis (Task 5), and the failed replications'
kind, instant and KPIs in experiments (`Missing.failure_kind`, `stopped_at`, `kpis`; Task 3).

Rules fixed here. The plant's `inputs(item)` adds to plan 1's: `rule_id`, the order (id, residual per SKU, open and
pick columns, `drop_position`), the area, the truck and its dock, the vehicle's dedication, and the helper answers
given in the round.

- [ ] Tests: AC-16: `test_ac16_an_empty_battery_fails_at_the_drain` (SR-01 with the battery active and three small
  `E_max`, one per case: a vehicle short of energy on its way to a pallet, on a loaded leg, and on its way to a
  station; each run ends with `RunFailure("battery_depleted")` at the arc whose drain would go below zero; the
  diagnosis gives the instant, the vehicle, its mission or its move's purpose, the arc, the level before the drain,
  `needed == consumption_by_meter × distance`, the distance and the planned route; no level below zero, no detour, the
  mission not concluded). AC-17: `test_ac17_deadlock_and_a_long_yard_wait` ((a) two vehicles head-on on a hand-built
  chain of capacity-1 arcs with no way round under `WaitOnly`: `RunFailure("deadlock")` whose diagnosis has both
  vehicles' held and requested resources and `detail["victims_tried"] == ()`; (b) a plant run in which a truck waits
  2,000 s in the yard behind an absent earlier truck: no failure, the wait in `yard_wait_mean`). AC-45:
  `test_ac45_instants_and_settling` (two scripted operations ending at `0.1 + 0.2` and at `0.3`: two instants, ordered
  by their float values, two rounds, never merged; an order event at `t_0` is in the window and one at `t_1` is not
  processed; a missions slot that confirms then revokes the same mission in one round settles; one that does so for
  ever fails with `RunFailure("stalled")`). The invalid-decision diagnosis of a B mission to a closed column carries
  the plant's inputs above. Review Focus 4: a slot raising `KeyError` ends the run with `KeyError` and no
  `run.failed`.
- [ ] Tests, experiments (`plant_model.py`: `@simulatte.model(params=Params, horizon=3600.0, inputs=("plant.json",))`
  whose `build` reads the configuration relative to its file, applies the `Params` fields as overrides by their `__`
  names, and builds SR-01 with `test_controller`): run locally over a project in `tmp_path` with two configurations,
  SR-01 and SR-01 with an undersized battery, two replications each: `report.failures() == {"battery_depleted": 2}`,
  each failed replication in `missing()` with `stopped_at` and its KPIs (`observed_duration` equal to `stopped_at` less
  the warm-up of the configuration, which the test sets above 0 so that the two values differ), the table's means over
  the completed replications only, `paired` against SR-01 reports `removed_by_failure == 2`; a configuration whose
  demand raises a `DemandError` gives `failure_kind` None.
- [ ] Implement.
- [ ] Focused run of `tests/intralogistics/plant`; full suite; the overhead gate.
- [ ] Commit `feat(plant): failures of plant runs with their diagnoses, and failed replications' KPIs in experiments`.

### Task 49 — Example, guide, API pages, `CLAUDE.md`, skills and changelog (design §8)

**Create:** `examples/plant_warehouse.py`, `docs/guides/plant.md`.
**Modify:** `docs/guides/index.md`,
`docs/guides/events-and-traces.md` (the plant's events and the `production_line` state; how a reader learns a mission's
pallet after a replacement, Task 46), `docs/guides/layout.md` (the `production_line` kind), `docs/guides/experiments.md`
(experiments with a plant), `docs/guides/intralogistics.md` (a pointer to the plant guide; the backbone note),
`docs/api/intralogistics.md` (the `plant` subpackage), `docs/examples/intralogistics.md`, `zensical.toml` (nav),
`CLAUDE.md` (the plant subpackage in the intralogistics section and the module list),
`skills/simulatte-intralogistics/SKILL.md` and `references/api-reference.md`, `skills/simulatte-dev/` where it lists
intralogistics features, `CHANGELOG.md`, `tests/intralogistics/test_examples.py` (pinned lines),
`tests/core/test_public_api.py` (the plant's exports), `tests/fixtures/traces/generate.py` (`EXAMPLE_FIXTURES` gains
`"example_plant": ("plant_warehouse", 3600)`), `tests/fixtures/traces/generated/` (the new fixture).

- [ ] `examples/plant_warehouse.py`: SR-01's configuration written to and read from a temporary JSON file, sized once
  with `size` to show the report, built with a controller whose slots are written in the example (a user policy for
  every plant slot, plan 1's stock rest and charging slots, `WaitOnly`, `ShortestDistanceRouter`), five orders as a
  `DemandTrace`, `attach_kpis()`, run to 3600; it prints the orders completed, the lateness of order 1, the mean
  mission times by type, the trace hash and failures. The example with named reference policies and the plant
  tutorial are plan 4's.
- [ ] `docs/guides/plant.md`: the configuration and its JSON form (P3-D5), validation, the sizer and its report, the
  geometry and the node ids (the separator is `:`, part A, Task 37), the two-lane backbones and their limit (P3-D1; W71 and W73), the aisle zones of rack aisles, the two-lane end aisles and the known
  limit of derived corridors that no longer occurs in the plant (W72), the one-active-mission-per-aisle rule of the
  reference policies (W77, W78) and that a user's policy that queues vehicles for one aisle meets W71's limit under
  `WaitOnly`, that `ROW_LEFT` and `AISLE_LEFT` come from `PlantRules.departed` (a fleet whose rules are replaced, or a
  subclass of `PlantRules` that overrides `departed` without `super()`, raises neither), the geometry limits against the vehicle's length (Task 37: a row's junction and the legs behind a node of capacity 1 that
  are shorter than `length` plus `min_gap`, where a rest or make-way move can leave a vehicle with its tail on the node
  it was asked to clear), the stock rest slots' single decision and the duty of a user's traffic controller that
  controls occupancy to call `Coordinator.released` (W68), the two cases W69 leaves open and its other limits (the W69 row: the move refuses every reaction while it waits on the junction, a `deadlock` failure under the standard policy; the first announcement holds through revoke-and-reassign and `replace_pallet`; a stalled run or an already-decided wait keeps the junction), `build_plant` and the
  preflight, the fixed rules written out (production, staging columns, the yard and admission, commitment, departure), the round and its order, every slot with its triggers, view queries, decisions and rules, the
  demand contract, the trace format and replay, the KPIs table, failures and their diagnoses, experiments with a plant
  (declared input, overrides by `__` names, failed replications). Every `{ .run }` block runs.
- [ ] `CHANGELOG.md`, unreleased 0.19.0: the plant layer (the generic names it uses are plan 1's and plan 2's
  entries; this plan changes none).
- [ ] The trace fixture of the example: `tests/core/test_trace_fixtures.py` and the TypeScript conformance reader pass
  on it. Its map frame and its drawing are plan 5's, Task 69.
- [ ] `tests/test_docs_run_blocks.py`, `tests/test_docs_links.py`, `uv run --all-extras zensical build`; in `studio/`,
  `pnpm typecheck && pnpm test`; full suite.
- [ ] Commit `docs: the plant guide, example, API pages and skills`.

### Task 50 — Amendments and acceptance of plan 3 (design §9, §10, §11 row 3)

**Modify:** `specs/2026-12-02-plant-warehouse-model.md` (an amendment section at the end),
`specs/2026-12-02-warehouse-design.md` (an amendment section and the status line),
`specs/research/2026-12-02-warehouse-3-acceptance.md`.

- [ ] Companion: the amendments recorded while the plans were written (G-34, A-22, F-13, G-36, F-21, F-24, §2.2,
  §15 and their lines in Appendix A, marked as taken during planning) are checked against what was built, and each
  that building contradicted is corrected with its reason. One section "Amendments from plan 3" adds, with a line in
  Appendix A for each: D-70 (the trace format of Task 45); F-14 and E-07 (rules of the generic layer, plan 1, Task 9,
  unchanged in content); G-36's residual case with the vehicle counts per scenario measured in Task 37. Amended 2026-12-06:
  the companion already carries G-38 (aisle zones), G-36's two-lane end aisles, F-34's note that the second half of W72 is
  in force for the reference policies (W77, W78), the `StayInPlace` note of §15 (W75), D-72 and F-22 as W76 words them, and their Appendix A lines (W72, W75,
  W76), written with the rulings; this task checks them against what was built and corrects any the building contradicted.
- [ ] Design: W39, W44, W45 and W49 to W52 (recorded while the plans were written) are checked against what was
  built; W72 to W78 (recorded on 2026-12-06 with their rows in §4) likewise, W72 against the acceptance record's zone nodes,
  its counts and its list of moved expectations; one amendment section adds §6.5 (how a run is given a trace, the format and its hash) and §6.6
  (`attach_kpis`); the status line "plan 3 implemented" with the head commit.
- [ ] Gates, recorded in the acceptance file: full suite with coverage, ruff check and format, ty, zensical, `pnpm
  typecheck && pnpm test`, the overhead gate on CPython 3.14 against both baselines, `benchmarks/layout_safety.py
  --worlds 200 --first 100000 --jobs 4` and `benchmarks/lane_safety.py --worlds 500 --first 9942000 --jobs 4`, each compared with the
  counts that `specs/research/2026-12-02-warehouse-plan-2-fixes-result.md` records on the final commit of the fix round
  of plan 2 (amended 2026-12-05, review of stage 4, section 7, point 12: the counts of the review at `a8015033` moved
  with W68 and with the new draws of the lane stress, so this plan carries no numbers of its own), the lane checks on
  SR-01, SR-02 and SR-03A (Task 47), the
  PyPy lane run locally as plan 1 Task 20 ran it (with `tests/intralogistics/plant`), and the wall time, events and
  peak memory of SR-01 and of SR-03A with a fixed demand of 100 orders on one quiet core (report only; SR-04's
  measurement is plan 4's, AC-54).
- [ ] The acceptance file complete: Result; Changed expectations; Two-lane backbones; SR-01 order 1 chronology and its
  comparison; Evidence (every acceptance case of the table below with its test id and its commit, the cases owned by
  plans 1, 2 and 4 included once they have landed); Gates; Decisions (P3-D1 to P3-D15 with the maintainer's rulings
  where given).
- [ ] Commit `docs: acceptance of the plant layer; amendments to the companion and the design`.

**Acceptance cases and their owners.** Every case of companion §17 has exactly one owning task; this table replaces
the partial tables the plans carried while they were written. A regression is a later test of the same outcome that
does not own the case.

| Case | Owner | Test | Regression |
|---|---|---|---|
| AC-01 | plan 3, Task 43 | `test_ac01_a_later_truck_never_overtakes` | |
| AC-02 | plan 3, Task 43 | `test_ac02_a_truck_enters_with_its_area_empty` | |
| AC-03 | plan 3, Task 42 | `test_ac03_a_pallet_is_committed_once` | |
| AC-04 | plan 3, Task 42 | `test_ac04_revoking_a_queued_b_mission` | |
| AC-05 | plan 3, Task 42 | `test_ac05_a_started_b_mission_keeps_its_pallet` | |
| AC-06 | plan 3, Task 43 | `test_ac06_a_new_order_behind_a_vehicle_still_in_the_row` | |
| AC-07 | plan 3, Task 43 | the four `test_ac07_*` tests of `test_missions_c.py` | |
| AC-08 | plan 3, Task 43 | `test_ac08_columns_open_by_history` | |
| AC-09 | plan 3, Task 43 | `test_ac09_the_third_pallet_still_on_board` | |
| AC-10 | plan 3, Task 44 | `test_ac10_a_vehicle_leaving_an_area_is_pre_empted` | |
| AC-11 | plan 3, Task 44 | `test_ac11_a_dedicated_vehicle_sent_to_charge_loses_its_truck` | |
| AC-12 | plan 3, Task 40 | `test_ac12_batches_and_lines` | |
| AC-13 | plan 3, Task 37 | `test_ac13_docks_taller_than_the_warehouse` | |
| AC-14 | plan 3, Task 45 | `test_ac14_compared_runs_face_identical_demand` | plan 4, Task 56 (experiments by name) |
| AC-15 | plan 4, Task 52 | `test_ac15_unreachable_and_degenerate_targets` | |
| AC-16 | plan 3, Task 48 | `test_ac16_an_empty_battery_fails_at_the_drain` | |
| AC-17 | plan 3, Task 48 | `test_ac17_deadlock_and_a_long_yard_wait` | |
| AC-18 | plan 3, Task 46 | `test_ac18_open_activities_at_the_horizon` | |
| AC-19 | plan 3, Task 46 | `test_ac19_clipping_and_separate_denominators` | |
| AC-20 | plan 3, Task 43 | `test_ac20_one_vehicle_inside_a_truck` | |
| AC-21 | plan 2, Task 24 | `test_ac21_one_service_per_vertical` | |
| AC-22 | plan 1, Task 9 | `test_ac22_full_station_and_parking` | |
| AC-23 | plan 3, Task 44 | `test_ac23_a_shared_pool_has_no_partition` | |
| AC-24 | plan 3, Task 35 | `test_ac24_sizing_modes` | |
| AC-25 | plan 3, Task 34 | `test_ac25_lead_and_deviation_bounds` | |
| AC-26 | plan 3, Task 41 | `test_ac26_preflight_and_an_incompatible_destination` | |
| AC-27 | plan 4, Task 53 | `test_ac27_class_counts_and_their_failures` | |
| AC-28 | plan 4, Task 54 | `test_ac28_zero_and_absent_skus` | |
| AC-29 | plan 4, Task 54 | `test_ac29_custom_composer_outputs` | |
| AC-30 | plan 3, Task 44 | `test_ac30_physical_updates_then_the_round` | |
| AC-31 | plan 4, Task 54 | `test_ac31_constructed_shares_replications_and_an_edit` | |
| AC-32 | plan 3, Task 42 | `test_ac32_a_held_node_is_waited_for_on_the_same_route` | |
| AC-33 | plan 3, Task 36 | `test_ac33_blocks_and_search` | |
| AC-34 | plan 3, Task 46 | `test_ac34_no_order_due` | |
| AC-35 | plan 4, Task 54 | `test_ac35_arrivals_start_after_the_first_gap` | |
| AC-36 | plan 3, Task 43 | `test_ac36_replacing_and_revoking_without_losing_commitments` | |
| AC-37 | plan 3, Task 44 | `test_ac37_free_flow_keeps_every_rule_but_circulation` | |
| AC-38 | plan 3, Task 43 | `test_ac38_an_order_is_assigned_once` | |
| AC-39 | plan 4, Task 54 | `test_ac39_construction_is_reproducible` | |
| AC-40 | plan 3, Task 42 | `test_ac40_retrieval_answers_reserve_nothing` | |
| AC-41 | plan 3, Task 44 | `test_ac41_each_slot_decides_only_what_f24_lists` | |
| AC-42 | plan 4, Task 54 | `test_ac42_sr01_demand_from_the_builtin_generator` (sizing half: Task 35's `test_sr01_worked_sizing`) | |
| AC-43 | plan 3, Task 43 | `test_ac43_a_hundred_trucks_wait_in_the_yard` | |
| AC-44 | plan 3, Task 36 | `test_ac44_pallet_formats` | |
| AC-45 | plan 3, Task 48 | `test_ac45_instants_and_settling` | |
| AC-46 | plan 3, Task 34 | `test_ac46_distribution_forms` | |
| AC-47 | plan 3, Task 47 | `test_ac47_a_subscriber_changes_nothing` | |
| AC-48 | plan 3, Task 44 | `test_ac48_sr02_charges_before_any_mission` | plan 4, Task 57 (`test_sr02_runs_to_its_horizon_with_named_policies`) |
| AC-49 | plan 3, Task 37 | `test_ac49_sr01_network` | |
| AC-50 | plan 3, Task 35 | `test_ac50_sr01_from_decimal_text_and_the_float_control` | |
| AC-51 | plan 3, Task 33 | `test_ac51_exact_reading_and_rounding` | |
| AC-52 | plan 3, Task 36 | `test_ac52_sr03_static_values` | |
| AC-53 | plan 4, Task 57 | `test_ac53_sr03a_d_with_named_policies` | |
| AC-54 | plan 4, Task 58 | `benchmarks/plant_load.py`, recorded (sizing half: Task 35's `test_sr04_nominal_values`) | |
| AC-55 | plan 3, Task 47 | `test_ac55_sr01_order_1_matches_its_chronology` | plan 4, Task 57 (`test_ac55_sr01_order_1_with_named_policies`) |

Counts: plan 1 owns 1, plan 2 owns 1, plan 3 owns 43, plan 4 owns 10. Cases whose mechanism is generic but whose
stated outcome only a plant test asserts stay with plan 3: AC-05 (a B mission keeping its exit reservation), AC-07
(lanes on the generated two-lane network), AC-10 (a B vehicle leaving an area), AC-16 (E-03's diagnosis in a plant),
AC-17 (the yard half), AC-20 (departure at the last exit), AC-32 (the unchanged route), AC-37 (every free-flow rule at
once) and AC-45 (instants, the window and settling together).

## Self-review

- Spec coverage: D-70 to D-72 and R-02, R-04 (Task 45); M-01 to M-12, R-08 for measures, design §6.6 and how it
  attaches (Task 46); AC-55 against an independently derived chronology and R-05 (Task 47); F-25's diagnosis with the
  plant's inputs, E-03's, R-06 to R-09 in experiments, design §10's failure cases (Task 48); design §8 for the plant
  (Task 49; the plant tutorial and the reference-policy example are plan 4's); the amendments, the gates of design §9
  and the owner of every acceptance case (Task 50).
- Types: `DemandTrace`, `TRACE_FILE`, `Plant.demand_trace`, `PlantKPIs`, `PlantCollectors` and `Plant.attach_kpis`
  are the names plan 4, plan 5 and users consume.
- Proportion: signatures, the format, the KPI table with its rules, test names and values; no bodies.
