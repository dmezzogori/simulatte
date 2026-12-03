# Warehouse plan 1, part C: migration and removal — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** written on 2026-12-02 from the approved design. No task is implemented yet.

**Goal:** Every test, example, benchmark, Studio fixture and page moves to the layer of part B; the aggregate model
and `FleetCoordinator` are deleted; the collectors are rewritten; the traffic evidence, the overhead gate and the
large-fleet benchmark are re-run on the reworked fleet; the three designs this work amends get their amendment
sections.

**Architecture:** Migration in named groups, each a task that ends green: the builder first (the old one kept under a
private name for the groups not migrated yet), then travel, motion, routing and traffic tests (strict times), then the
mission-level tests in two groups, then collectors with the examples and benchmarks that use them, then Studio. The
old layer is deleted only when nothing uses it; documentation and the acceptance record come last.

**Tech Stack:** Python 3.12 to 3.15 and PyPy 3.12, SimPy 4.1, pytest with 99 % branch coverage, uv, ruff, ty; the
TypeScript workspace under `studio/` (pnpm, vitest, Playwright).

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md), W12, W13, W23, W24,
W30, §5.8, §5.9, §6.6 (the generic collectors), §8, §9, §11 row 1. Read it whole before any task.

**Follows:** [part B, the fleet layer](2026-12-02-warehouse-1b-fleet-layer.md). **Followed by:** [plan 2,
components](2026-12-02-warehouse-2-components.md) (`Stand`, `Rack`, `StagingArea`, `Dock`, `Truck`, layout schema 1.2)
and, once plan 2 has fixed the recorded state of the new kinds, [plan 5, Studio](2026-12-02-warehouse-5-studio.md).

## Global Constraints

All constraints of parts A and B hold. In addition:

- Migration rule (W30). A migrated test keeps its scenario: the same network, starting nodes, vehicle types and times.
  A warehouse that was the end of a mission becomes a `Buffer` on its bay node with pick and put times equal to the
  warehouse's, a source when it was an origin and a sink when it was a destination; an order becomes a transport
  request at the same time, or a command when the test drove the coordinator directly. Tests of travel, motion and
  routing keep every expected time. Mission-level tests keep their times; an event that moves within its instant, an
  expectation about a removed name and a test deleted with its behaviour are listed in the acceptance file with the
  cause. A test is deleted only when the behaviour it tests is removed by the design (load recovery, replenishment,
  cancellation of a started order, the pending retry loop, hooks, `clear_service_nodes=False`, energy diversion);
  every deletion names the design item.
- Private members are not read by migrated tests where a public query exists (`fleet.current`, `fleet.queue`,
  `coordinator.requests`, `coordinator.view`, the state snapshot); the sixteen private reads of the coordinator in
  today's tests disappear with it.
- Until Task 18 the old builder exists as `simulatte.intralogistics.builders._legacy_simple_system`, used only by the
  modules not migrated yet; Task 18 deletes it.

## Review Focus

1. A user who asks `build_simple_system` for more transfers than its source holds pallets of a SKU: `transfer` raises
   `ValueError` naming the SKU and the source, never a request without a pallet. Test in Task 12.
2. A run that ends with a `RunFailure`: `env.fingerprint()` and every collector still answer, with values over the
   window up to the failure. Test in Task 16.
3. A trace recorded by 0.18.0, with `warehouse` and `order` entities, opened in Studio: the map shows the rest and the
   unknown kinds are skipped without an error. Test in Task 17.
4. A layout bundle saved by 0.18.0 whose targets carry a `warehouse` with `node_ids`: loading it raises `LayoutError`
   naming the kind, not a `KeyError`. Test in Task 18.
5. A benchmark run that ends with a `RunFailure` (an undersized battery in `large_fleet.py`): it prints the kind and
   the diagnosis and exits non-zero, and a budget cut is still told apart from a failure. Test in Task 16.

## Sequence and gates

Tasks run in order. Tasks 13 and 14 are the largest and should go to the most capable implementer, split across
sessions by test module if needed (each module is committed only when it passes); Tasks 12, 18 and 19 are routine.
Gates: after Task 13, `benchmarks/layout_safety.py --worlds 200 --first 100000` exits 0 with the measures and floors
of Task 13's gate, and every travel, motion and routing test keeps its times; after Task 16 every example runs and its
pinned output is either unchanged or listed; after Task 18 the grep of its acceptance finds nothing; after Task 20 the
release gates of the acceptance record.

---

### Task 12 — `build_simple_system` on buffers (§5.8)

**Modify:** `src/simulatte/intralogistics/builders.py`, `__init__.py`, `tests/intralogistics/test_builders.py`;
mechanically, every other user of the old builder (tests listed by `grep -rl build_simple_system tests`, the examples
`intralogistics_simple.py` and `layout_intralogistics.py`, `benchmarks/`) switches to `_legacy_simple_system`.

**Interfaces (produces):**

```python
@dataclass(frozen=True)
class SimpleSystem:
    coordinator: Coordinator
    fleet: Fleet
    agvs: tuple[AGV, ...]
    source: Buffer              # "<prefix>WH-A" at WH_A_OUT
    sink: Buffer                # "<prefix>WH-B" at WH_B_IN
    charging_station: ChargingStation   # "<prefix>CS-CENTER" at N2
    parking_area: ParkingArea           # "<prefix>PA-N1" at N1
    graph: GraphRef
    def transfer(self, sku: SKU | None = None) -> TransportRequest: ...
        # coordinator.request(source.available(sku), sink); sku defaults to the first product;
        # ValueError naming the SKU and the source when no pallet of it is available

def build_simple_system(
    env: Environment, *, n_agvs: int = 2, agv_max_speed: float = 2.0, agv_acceleration: float = 1.0,
    agv_battery_capacity: float | None = 100.0, products: Sequence[SKU] | None = None,
    source_capacity: int = 100, sink_capacity: int | None = None, prefix: str = "",
    layout: Layout | None = None, nodes: Mapping[str, NodeRef | PortRef] | None = None,
    traffic_controller: TrafficController | None = None, router: Router | None = None,
    agv_length: float | None = None, agv_width: float | None = None, controller: Controller | None = None,
) -> SimpleSystem: ...
```

The network, node names, roles, `nodes` mapping and layout rules are today's. `WH-A` is a source of `products`
(default `SKU("A", 1.0, 0.1)` and `SKU("B", 2.0, 0.2)`) with `source_capacity` positions; `WH-B` a sink with
`sink_capacity` positions (default `max(2, n_agvs)`, the old slot count); both have pick and put times 1.0 and are
placed with `obstacle=False`. The type has load and unload times 1.0 and `battery_capacity=agv_battery_capacity`. The
fleet is named `<prefix>fleet`. The coordinator is `Coordinator.of(env)` when one exists (the system's fleet is added
to it; a `controller` argument then raises `ValueError`), else a new one named `coordinator` with `controller` or, by
default, `Controller(charging=ThresholdThenFull(threshold=0.6), dispatch=NearestIdle(), rest=StayInPlace())`. Removed
parameters: `agv_weight_capacity`, `agv_volume_capacity`, `initial_inventory_a`, `initial_inventory_b`.

The default battery stays `agv_battery_capacity=100.0` and the default charging slot is made safe for the builder's own
line (stage 1 review, "The builder's default battery"). A larger default is not available: the default speed profile
slows with the battery level, so another capacity, or `None`, changes the times W30 keeps. With 100 and
`ThresholdThenFull()` (threshold 0.2) the run fails with `battery_depleted` after four deliveries. The builder's
docstring gives the derivation: the worst case between two charging decisions is a mission from `WH_B_IN` (20 m
unloaded, 20 m loaded) and then 10 m to the charger at `N2`, 50 units; a threshold of 0.5 is exactly enough and 0.6
leaves 10 units for a step aside; the three pinned transfers are unchanged (the levels at the decisions are 100 and 75).

**Open, waits for Davide's ruling (Open 1 of the stage 1 review):** the default speed profile slows a vehicle in
proportion to its battery level; whether that default stays, or becomes no degradation from 0.19.0, is his. The
derivation above and "a larger default is not available" assume it stays. Until he rules, this task keeps the ruled
default (battery 100.0, `ThresholdThenFull(threshold=0.6)`) with the times pinned under the profile as it is, and
pins nothing about a vehicle travelling just above an empty battery.

- [ ] Tests (`test_builders.py`, migrated): the existing builder tests restated on `SimpleSystem` (names, nodes, the
  `nodes` mapping, prefixes, errors, placement, handles before preparation, `agv_length` and `agv_width`);
  `test_three_transfers_keep_the_018_times` with `system.transfer()` three times (conclusions 20.976315789473684,
  20.976315789473684 and 59.7914673046252); `transfer` raises once the source has no available pallet of the SKU
  (source capacity 2, products `(A,)`: two transfers, the third raises);
  `test_the_default_system_charges_and_completes_twenty_transfers` (the default system, battery 100 and the default
  controller, twenty `system.transfer()` at time 0, under free flow and under `ReservationController`: every mission
  concludes, at least one `charging.started`, no `RunFailure`); two prefixed systems in one environment share
  one coordinator and keep their entities apart; `test_builder_digest` re-pinned (cause: the new layer), its value
  identical in two fresh processes with different `PYTHONHASHSEED`.
- [ ] Implement; rename the old builder to `_legacy_simple_system` and point the remaining users at it.
- [ ] Focused run, full suite.
- [ ] Commit `feat(intralogistics)!: build_simple_system on two buffers, returning a named result`.

### Task 13 — Travel, motion, routing and traffic tests on the new layer (W30, §9)

**Modify:** `tests/intralogistics/traffic_support.py` (`world()` builds a `Fleet`; `make_way=True` adds a
`Coordinator` with `Controller()`; `StillFleet` goes; `TravelWorld.go` calls `fleet.executor.travels.travel`),
`random_worlds.py` and its monitor, `route_oracle.py`, `idle_search_oracle.py`, and the modules `test_travel.py`,
`test_travel_motion.py`, `test_motion.py`, `test_motion_piecewise.py`, `test_stop_requests.py`, `test_turning.py`,
`test_routing.py`, `test_route_search.py`, `test_route_oracle.py`, `test_idle_search_oracle.py`,
`test_wait_route_state.py`, `test_resource_events.py`, `test_reservation.py`, `test_deadlock.py`, `test_traffic.py`,
`test_idle_traffic.py`, `test_traffic_termination.py`, `test_traffic_scenarios.py`,
`test_capacities_and_counters.py`, `test_random_worlds.py`, `test_layout_safety.py`; `benchmarks/layout_safety.py`.

Rules fixed here. `random_worlds.py` keeps every draw of `world_spec`, so seeds stay comparable: a warehouse becomes a
source buffer at each output bay and a sink buffer at each input bay, with the warehouse's pick and put times and
capacity equal to its slot count; an order becomes a request at its time from the source buffer at the origin's first
output bay to the sink buffer at the destination's first input bay; the repositioning draw maps to `StayInPlace` or
`NearestParking`, the traffic policy draw is kept and `WaitOnly` is added as a fourth policy draw only for seeds from
9930000 on.

Batteries (stage 1 review, I4, what plan 1c must do, point 1). The low-battery draw maps to a capacity and a
`ThresholdThenFull` threshold under which no vehicle depletes: the threshold's share of the capacity is at least the
energy of the world's longest mission plus the way from its end to a charger, with the margin for rest and make-way
moves and idle power stated in the mapping's docstring. The mapping is made where the world is built from its
spec, so the draws of `world_spec` stay as they are and seeds stay comparable. A few worlds keep the drawn, undersized
battery, for the failure path only: a fixed list of seeds named in `random_worlds.py` and in the acceptance file, whose
runs the gate counts apart. `battery_depleted` then leaves every other random world. `random_worlds.ample` is not a
substitute for the pinned seeds: it changes speeds (the default profile slows with the level), so it gives a different
run.

**Open, waits for Davide's ruling (Open 1 of the stage 1 review):** the default speed profile slows a vehicle with its
battery level; the battery mapping above (energies at the arc cap, the margin) and the remark on `ample` assume that
default stays. Until he rules, the mapping is derived with the profile as it is and its docstring says so; no run is
pinned on a vehicle travelling just above an empty battery.

**Open, waits for Davide's ruling (Open 2 of the stage 1 review):** whether a vehicle in the retry delay of a give-up
may be moved out of the way. If not, the traffic scenarios of the 0.18.0 acceptance that relied on a give-up resolving
a head-on pair may fail the run after `max_give_ups` delays. Until he rules, each such scenario in
`test_traffic_scenarios.py` and each random-world run whose outcome turns on it is migrated with its outcome on the
new layer as it then is, and listed in the acceptance file as depending on this ruling, to be revisited when it is
given.

The monitor adds, after every event, `PalletInvariants` and the check that each vehicle's state durations sum to the
observed time; a run ends as returned, as a `RunFailure` (kind and time recorded) or as a violation, exception or
timeout (each a failure of the script). The closing check of the failure instant that stage 1's follow-up added to
`run_world` (review I5: after a `RunFailure`, the checks of a closing instant that make sense at a failure) keeps
working on the migrated worlds, with its test in `test_random_worlds.py`; this task migrates it and does not add it.
`benchmarks/layout_safety.py` prints, beside runs, events and failures by kind, what the monitor saw: arcs travelled
(`agv.move_ended`), traffic waits, resolved deadlocks, stuck waits, runs that reached their end, missions concluded and
simulated time, for all runs and for the `ReservationController` runs apart, and the runs of the undersized worlds
apart.
In `test_idle_traffic.py`, clearing becomes the rest slot (`StayInPlace` through a coordinator, reason `rest`
for `clear_node`); tests of `clear_service_nodes=False` and of charges on the way are deleted; the copies made in Task
10 of part B are removed. In `test_traffic_termination.py`,
`test_a_serviceable_pending_order_does_not_keep_the_run_alive` is true by construction now that an unresolved deadlock
ends the run (review M4): it is renamed for what it now checks, or deleted with that cause, and listed.

- [ ] Migrate `traffic_support.py`, then the modules in the order listed, each run alone before the next. A changed
  time in a travel, motion or routing test is a defect to fix, not a change to list.
- [ ] `test_traffic_scenarios.py`: Appendix A of the traffic design and the §17 items keep their assertions with
  requests in place of orders ("every order completed" becomes every request's mission concluded and no open request
  at the end); `test_two_fleets_share_a_controller` uses two fleets under one coordinator.
- [ ] `test_random_worlds.py`: the parity seeds (26, 88, 182, 236, 272) run explicit and layout-built with equal
  records on the new layer; `world_spec` unchanged for seeds 0 to 199 (draws compared with a copy taken before the
  change).
- [ ] `test_random_worlds.py`, the hole runs (stage 1 review, point 3): `HOLE_OUTCOMES` is derived again for all 36
  runs under the battery mapping above, not only for the 22 that fail today (19 `battery_depleted`, 3 `deadlock`).
  A run that reaches its end keeps its seed; a run that still fails is replaced by a fresh seed from 9930000 on that
  exercises the same case, which the 3 `deadlock` runs need in any case (the mapping does not touch a deadlock). The
  count of hole runs that reach their end and get the end-of-run check of the open waits goes back to 36. The five
  pinned safety runs (`SAFETY`, `test_a_run_of_the_safety_check_returns_with_no_violation`), which all fail today, are
  pinned again on the new layer: fingerprints, outcome (`FAILED` with kind and instant, or returned) and features.
  Every changed outcome, re-pin and replacement is listed in the acceptance file with its cause and the seed it
  replaces.
- [ ] Focused runs per module, full suite; `benchmarks/layout_safety.py --worlds 200 --first 100000` exits 0; record
  runs, events, failures by kind, the features exercised and the measures printed by the script in the acceptance
  file, those of seeds 100000 to 100099 beside the base column of the stage 1 review (600 runs on `07fbc29a`: 600 reach
  their end, 118,276 arcs, 9,939 traffic waits, 3,263 resolved deadlocks, 610 stuck waits, 9,053 orders delivered,
  421,298 simulated time; waits, deadlocks and stuck waits come from the 300 `ReservationController` runs).
- [ ] Commit `test(intralogistics): travel, routing and traffic tests run on fleets and buffers`.

**Acceptance (gate):** every expected time of the travel, motion and routing modules is unchanged
(`git diff` of those files shows no changed number literal in an assertion other than ids). The safety gate passes on
its measures, not on its exit status alone: no `battery_depleted` outside the undersized worlds; under
`ReservationController`, at least the base's 9,939 traffic waits and 3,263 resolved deadlocks over the first `N`
worlds from 100000, with `N = 100` (the base's seeds 100000 to 100099) when the count per world is at least the base's,
else the least `N` at which both totals reach those floors (worlds added from 100100 on, `--worlds` raised beyond 200
if needed), `N` recorded; 36 hole runs reach their end.

### Task 14 — Mission-level tests, first group: coordinator and fleet (W30)

**Create:** `tests/intralogistics/test_fleet.py` (what of `test_coordinator.py` concerns the fleet: dispatch results,
queues, rest and parking, charging at rest, make-way after missions, times).
**Modify:** `tests/intralogistics/test_coordinator.py` (rewritten for `Coordinator`: requests, triggers, the round in
whole-model runs), `test_fleet_events.py`, `test_entities.py`, `test_integration.py`, `test_activation.py`,
`test_logging.py`.

- [ ] Classify each of the 106 tests of `test_coordinator.py` as kept (restated on the new layer with its times),
  moved to `test_fleet.py`, or deleted with a design item (load recovery, replenishment, cancellation of a started
  order, retries, hooks, `max_dispatch_retries`, `max_traffic_requeues`, `on_low_battery`, best bay among several
  bays); write the classification into the acceptance file before editing.
- [ ] `test_fleet_events.py`: the event sequence of one transfer, with `pallet.*`, `position.*`, `mission.*`,
  `request.*` and `decision.applied` in place of `order.*` and `fleet.pending_changed`; deltas replayed equal the
  snapshot at every event; list each event whose position within its instant changed.
- [ ] `test_entities.py`, `test_activation.py`: kinds `buffer`, `fleet`, `coordinator`, `agv` with the state fields of
  part B; requests and pallets created before activation; `test_integration.py` on `build_simple_system`;
  `test_logging.py` with the new warnings (none from the round in a clean run).
- [ ] Focused runs, full suite.
- [ ] Commit `test(intralogistics): coordinator and fleet tests on missions and requests`.

### Task 15 — Mission-level tests, second group: vehicles, stations, policies, layout

**Modify:** `tests/intralogistics/test_agv.py`, `test_agv_purity.py`, `test_battery.py`, `test_charging.py`,
`test_parking.py`, `test_policies.py` (its tests of the old strategies stay until Task 18 deletes them with the
classes), `tests/intralogistics/test_stock_slots.py`, `test_idle_power.py`, `test_bindings.py`,
`tests/layout/test_builders.py`, `test_binding.py`, `test_handles_only.py`, `test_traffic_fields.py`,
`test_facility_placement.py`, `test_activation.py`, `test_environment_layout.py`, `test_vehicle_size.py`,
`test_acceptance.py`, `tests/core/test_public_api.py` (names added by parts A and B).

- [ ] `test_agv.py`: the snapshot with `pallet`, `mission`, `queue`; `time_allocation` over the eight states;
  `test_battery.py`: `consume` and its tolerance; `test_charging.py`: charges through `fleet.charge` with the places
  and the queue of Task 9 (a place held until the vehicle leaves, `CHARGING_WAIT` while queued); `test_parking.py`:
  places reserved by `send`, parked on arrival, freed on departure and released when the move ends elsewhere (Task
  9); the 0.18.0 tests of `NearestIdleStrategy`, `RoundRobinStrategy`, `NearestParkingPolicy` and
  `StayInPlace` in `test_policies.py` are restated in `test_stock_slots.py` on the stock slots with the same choices
  (the vehicle chosen, the parking area chosen, ties).
- [ ] Layout tests: `buffer` in place of `warehouse` (placed beside its node, bundle `layered-v2`); hashes of bundles
  that had a warehouse change and are re-pinned (cause: the kind and its single node); hashes of every other bundle
  unchanged.
- [ ] Focused runs, full suite.
- [ ] Commit `test: vehicle, station, policy and layout tests on the new fleet layer`.

### Task 16 — Collectors, examples and benchmarks (§6.6 generic part, §8 examples)

**Modify:** `src/simulatte/intralogistics/metrics.py`, `__init__.py`, `examples/intralogistics_simple.py`,
`intralogistics_intermediate.py`, `intralogistics_advanced.py`, `intralogistics_traffic.py`,
`building_an_agv_system.py`, `layout_intralogistics.py`, `studio_recording.py`, `benchmarks/intralogistics.py`,
`large_fleet.py`, `layout_acceptance.py`, `benchmarks/intralogistics-baseline.md`, `benchmarks/README.md`,
`.github/workflows/ci.yml` (the intralogistics loops of the `bench` job), `tests/intralogistics/test_collectors.py`,
`test_collectors_parity.py`, `tests/fixtures/fleet_collector_parity.json` (regenerated), `test_examples.py`,
`test_invariance.py`, `test_large_fleet_benchmark.py`.

**Interfaces (produces):**

```python
class FleetKPIs(Collector):          # scope: a Fleet; keys "<fleet id>/<name>"
    def __init__(self, fleet: Fleet) -> None: ...
    # time_idle, time_unloaded_travel, time_loaded_travel, time_service, time_traffic_wait,
    # time_operational_wait, time_charging_wait, time_charging: time-weighted share of the fleet's vehicles in the
    #   state over the window (they sum to 1 over a non-empty window)
    # utilization: share in BUSY_STATES
    # missions (count concluded in the window), throughput (missions per time unit)
    # mission_time (confirmation to conclusion), empty_leg_time (start to the pallet on board),
    # loaded_leg_time (pallet on board to conclusion), mission_distance (arc lengths travelled while the mission
    #   was in progress, plus the distance of its service.phase events, so that a distance inside a holder such as
    #   a truck's bed is counted once): means over missions concluded in the window
    # request_wait: mean from request.opened to its closing with a mission, over requests closed in the window
    # energy_consumed, energy_charged: sums of the falls and rises of the vehicles' levels in the window
    # charges: count of charging.started of the fleet's vehicles in the window

class TrafficKPIs(Collector):        # scope: a Fleet; as today, with give_ups in place of requeued_orders
    def __init__(self, fleet: Fleet) -> None: ...

class FleetTimeSeries(Collector):    # scope: a Fleet
    def __init__(self, fleet: Fleet) -> None: ...
    fleet_utilization_ts: list[tuple[float, float]]
    open_requests_ts: list[tuple[float, int]]      # the coordinator's open requests
    throughput_ts: list[tuple[float, int]]         # missions concluded so far
    buffer_fill_ts: dict[str, list[tuple[float, int]]]   # pallets held, per buffer
    # plot_fleet_utilization(), plot_open_requests(), plot_throughput(), plot_buffer_fill()
```

Every sum of floats in a collector is `math.fsum` (part A's Global Constraints). `OrderEMACollector` goes in Task 18
with the coordinator that attaches it. Examples, fixed: each keeps its network,
fleet and horizon; quantities of a SKU become pallets; `intralogistics_advanced.py` replaces the reorder-point
policy with a process of the example that requests a pallet for a buffer whose count of a SKU falls below its
reorder point (written in the example, showing how user logic issues requests); `intralogistics_traffic.py` keeps
its numbers if the run gives them, else lists each with its cause. `benchmarks/intralogistics.py` gets the workload
version `intralogistics-buffers-v1`, loses mode `default` (no collector is attached by default any more) and its
0.12.0 compatibility shim; the CI loops drop the base-pair comparison and `default`. `large_fleet.py` builds buffers
on the border in place of warehouses, prints failures by kind, and exits 1 on a `RunFailure` with its diagnosis and
2 on a budget cut (today's non-zero exit).

- [ ] Tests (`test_collectors.py`): each KPI on a scripted run with known values (two vehicles, one mission each of
  known times, one wait of 12.5, one charge from 50 to 100 of a capacity 100: `energy_charged == 50.0`; a mission
  into a test holder with a `before` phase of 6.0 m counts it once in `mission_distance`); the eight
  `time_*` sum to 1.0; a window that starts during a mission clips it; a run that fails with `battery_depleted` at
  t=30: `env.fingerprint()` answers and the KPIs cover `[warmup, 30]` (Review Focus 2); attaching every collector
  does not change the digest.
- [ ] `test_examples.py`: new pinned lines taken from the migrated examples, each line that changed listed with its
  cause; `test_invariance.py` on the migrated advanced example, both controllers, digests identical across
  observers and `PYTHONHASHSEED` values.
- [ ] `test_large_fleet_benchmark.py`: the 12 x 12 world with 10 vehicles under both controllers concludes at least
  one mission and gives one fingerprint for one seed; a world with batteries of 1.0 exits 1 and prints
  `battery_depleted` (Review Focus 5).
- [ ] Focused runs, full suite; `uv run python benchmarks/intralogistics.py --mode none --shifts 1 --repeat 1` runs.
- [ ] Commit `feat(intralogistics)!: collectors of the fleet layer; examples and benchmarks on buffers`.

### Task 17 — Studio after `warehouse` and `order`: buffers, vehicles and the bench (§7, W19, W24)

**Modify:** `studio/packages/trace/src/layout.ts` (`BOUND_KINDS`), `studio/packages/scene/src/index.ts`
(`FACILITIES`), `src/project.ts`, `src/map/facilities.ts`, `src/map/model.ts`, `src/map/vehicles.ts`,
`src/map/overview.ts`, `src/map/describe.ts`, `src/map/overlay.ts`, `src/draw/facility.ts`, `src/draw/palette.ts`,
`src/draw/pick.ts` (`UNPLACEABLE`), the tests under `studio/packages/scene/test/` and `studio/packages/trace/test/`
that name `warehouse` or `order` or the vehicle states, `tests/fixtures/traces/generate_map_frames.py`,
`studio/fixtures/map/*.json` (regenerated), `tests/fixtures/traces/generated/*` (regenerated with
`tests/fixtures/traces/generate.py`), the browser baselines of the map screenshot comparison (regenerated: the
corridor and advanced shots draw buffers), `studio/bench/glyphs.py` and `studio/bench/README.md`.

**Interfaces (produces):**

```ts
export interface MissionRef { id: string; pallet: string; origin: string; destination: string; state: string; }
// VehicleItem gains
pallet: string | null;          // the recorded `pallet`, null when empty or not recorded
mission: MissionRef | null;     // the recorded `mission`; null without one or when a field is missing
// map/model.ts
export function holderOf(position: string): string;   // "R1/12" -> "R1": everything before the last "/"
export function positionPoint(model: MapModel, position: string): Point | null;
    // a buffer position: the buffer's centre; null otherwise (plan 5, Task 63 adds the kinds of plan 2 and 3)
// draw/facility.ts
export function drawSmall(g: Graphics, item: FacilityItem, box: FacilityBox, nodes: ReadonlyMap<string, MapNode>,
                          scale: number): void;   // buffers here; plan 5, Task 65 adds stands and production lines
// SYMBOL_PX gains buffer: 20; palette.ts gains pallet (= load), buffer, bufferOutline
```

Rules fixed here; plan 5 draws the kinds of plans 2 and 3 on them.

Buffers, drawn as small footprints (design §7): at symbol level a rectangle of `SYMBOL_PX.buffer` at its position plus
its fan-out offset, moved clear of the bay square of its one node; at true size its footprint; a bay square on its
node and a bay line when they do not touch; a bar filled to `occupied / capacity` from its lower edge in
`PALETTE.pallet`, where `occupied` counts the keys of its recorded `pallets` that are positions `"<id>/<n>"` with `n`
a decimal integer, `0 <= n < capacity` (any other key is ignored). A pallet is always drawn in `PALETTE.pallet`, which
equals `PALETTE.load`; no other element uses that colour. The map text is its name and `<occupied> / <capacity>`; it
has no badge. Its Overview line is `<label> · <occupied> / <capacity> · <sku> <n>, ...` (SKUs in natural order); its
click detail lists the pallets per SKU, the capacity and the missions bound to or from it.

Vehicles: the eight states of W19 are shown by this table (the 0.18.0 names keep their rows for older recordings):

| Shown | Recorded condition, first that applies |
|---|---|
| stranded | `STRANDED` (0.18.0 recordings) |
| waiting | `wait` not null |
| moving | `motion` not null |
| working | `SERVICE`, `WAITING_LOAD`, `WAITING_UNLOAD` |
| idle | `IDLE` |
| charging | `CHARGING` |
| resting | `UNLOADED_TRAVEL`, `LOADED_TRAVEL`, `TRAFFIC_WAIT`, `OPERATIONAL_WAIT`, `CHARGING_WAIT`, `TRAVELING_*` |
| unknown | anything else |

`doing`: for `SERVICE`, from the mission's state, `picking up`, `dropping off`, `leaving`, else `in service`;
`OPERATIONAL_WAIT` `waiting for service`; `CHARGING_WAIT` `waiting to charge`; the other rows as in the Studio map
plan (`stopped` for resting). `loaded` is true when `pallet` is a non-empty string or, in a 0.18.0 recording, `load`
is not empty; the existing load mark is drawn from it. `goal`: with a mission in `confirmed`, `unloaded_travel` or
`picking_up`, the label of `holderOf(origin)`; in `loaded_travel`, `dropping_off` or `leaving`, the label of
`holderOf(destination)` (the holder's label, else its id); otherwise the route rule of the Studio map plan. The
Overview vehicle line is `<label> · <"loaded " + pallet, or "empty"><" → " + goal when known> · <doing>`. The
detail's second line is `<"Pallet " + pallet, or "Empty"> · mission <id> (<state>), <origin> → <destination>` with
refs to the two holders that are in the model, or the first part alone without a mission. The flow overlay of a
vehicle with a mission goes from `positionPoint(origin)` to `positionPoint(destination)`, each falling back to its
holder's centre. `UNPLACEABLE` gains `coordinator`: its glyph is not drawn and not picked. Orders are gone from the
model; unknown entity kinds, `warehouse` and `order` included, are skipped (Review Focus 3).

The bench: `studio/bench/glyphs.py` builds `fleet100` and `lanes1000` on `Warehouse` and `FleetCoordinator` today;
both are rewritten on `Buffer`, `Fleet` and `Coordinator` with the same network, counts and horizon, and the README's
commands and recorded figures say so.

- [ ] Tests (vitest): a frame with buffers, missions on vehicles and no order projects the facilities, the vehicle
  lines and the flows above; a frame of a 0.18.0 trace with `warehouse` and `order` entities projects without error
  and shows neither; on `sprites` (0.18.0 state names) every vehicle has the `shown` it had before; on a hand-built
  frame with one vehicle per state and mission state, the `shown`, `doing`, `loaded` and `goal` of the table, the
  Overview vehicle line and the detail's second line; the glyph of a `coordinator` entity is not drawn and not
  picked; a buffer's `facilityBox` at scale 8 is 20 by 20 px and clear of its bay square by 4 px, its footprint at
  scale 30, its bar three fifths full with three of five positions held, a `pallets` key `"<id>/x"` or beyond the
  capacity ignored; the Overview panel lists buffers; `pick.test.ts` and `describe.test.ts` restated.
- [ ] Regenerate the trace fixtures and the map fixtures; `tests/core/test_map_frame_fixtures.py` and
  `tests/core/test_trace_fixtures.py` pass; the frozen fixtures load unchanged.
- [ ] In `studio/`: `pnpm typecheck && pnpm test`, the browser specs, and the screenshot baselines regenerated on
  arm64 as before (the corridor and advanced shots, whose buffers changed, listed with their cause).
- [ ] The bench: `python studio/bench/glyphs.py` generates both workloads; the bench page builds and opens each.
- [ ] Commit `feat(studio): buffers, missions and the eight vehicle states replace warehouses and orders`.

### Task 18 — Removal of the aggregate model (W12, §5.8)

**Delete:** `src/simulatte/intralogistics/warehouse.py`, `order.py`, `tests/intralogistics/test_warehouse.py`,
`test_order.py`, `tests/fixtures/fleet_recovery_regression.json` and its test.
**Modify:** `fleet.py` (delete `FleetCoordinator` and its helpers; `Fleet` gets its own `StateSchema`, the three traffic
counters `waits`, `stuck_waits`, `deadlocks` and no `pending`, in place of the module-level schema it shared with
`FleetCoordinator` since part B, Task 9; the fleet-state fixtures, the digests that cover a fleet's state and the Studio
trace and map fixtures are regenerated, each listed in the acceptance file), `policies.py` (delete `DispatchStrategy`,
`DispatchContext`, `NearestIdleStrategy`, `RoundRobinStrategy`, `RepositioningPolicy`, `RepositioningContext`,
`NearestParkingPolicy`, `ReplenishmentPolicy`, `ReorderPointPolicy`, `LoadRecoveryStrategy`, `ReturnToOrigin`,
`ResumeDelivery`, `StayInPlace.reposition`), `metrics.py` (`OrderEMACollector`), `events.py` (`order.*`,
`fleet.pending_changed`, `warehouse.*`, `agv.load_changed`), `agv.py` (`current_load`, `order`, `can_carry`, the `load`
and `order` state fields; `AGVType.weight_capacity`, `volume_capacity`, `low_battery_threshold`,
`critical_battery_threshold`, `compatibility_fn`), `battery.py` (thresholds, `is_low`, `is_critical`), `travel.py`
(`TravelOutcome.NO_ROUTE`), `parking.py` (`enter`, `available_capacity`), `charging.py` (the `on_granted` argument of
`recharge` and the slot wait it served), `builders.py` (`_legacy_simple_system`), `__init__.py`,
`src/simulatte/__init__.py` docstring, `src/simulatte/layout/kinds.py`, `layout.py` (`_BUILTINS`: `warehouse`, `order`),
`types.py` (`placement_defaults`), `auto.py`, `tests/intralogistics/test_import_audit.py`,
`tests/core/test_public_api.py`.

- [ ] Tests: `test_import_audit.py` gains `test_removed_modules_are_gone` (`simulatte.intralogistics.warehouse` and
  `.order` do not import) and `test_removed_names_are_not_exported` (each removed name raises `AttributeError` from
  `simulatte.intralogistics`); a bundle whose targets have a `warehouse` with `node_ids` raises `LayoutError` naming
  `warehouse` (Review Focus 4); the public API test lists the exports of 0.19.0; a `Fleet`'s state schema has the
  three counters and no `pending`.
- [ ] Delete; remove every import and branch that only served the old layer.
- [ ] This grep finds nothing (one pattern, split here for width):

```bash
grep -rnE '\bWarehouse\b|TransferOrder|OrderStatus|FleetCoordinator|DispatchStrategy|DispatchContext|'\
'RepositioningPolicy|RepositioningContext|ReplenishmentPolicy|ReorderPointPolicy|LoadRecoveryStrategy|'\
'ReturnToOrigin|ResumeDelivery|NearestIdleStrategy|RoundRobinStrategy|NearestParkingPolicy|OrderEMACollector|'\
'create_order|max_traffic_requeues|max_dispatch_retries|clear_service_nodes|on_order_|current_load|'\
'_legacy_simple_system|available_capacity|on_granted' src tests examples benchmarks studio/packages studio/bench
```
- [ ] Full suite; coverage at least 99 % with the old code gone.
- [ ] Commit `refactor(intralogistics)!: remove warehouses, transfer orders and the fleet coordinator`.

**Acceptance (gate):** the grep above is empty; the overhead gate passes.

### Task 19 — Documentation, skills, `CLAUDE.md` and changelog (§8)

**Create:** `docs/guides/pallets-and-missions.md` (pallets, positions, holders and their services in phases with the
exclusive lock and `leaving`, `Buffer`, missions and their states, `Fleet` commands and their rules, parking and
charging places, the station queue, the pre-emption of rest and make-way moves, conservation),
`docs/guides/decisions.md` (the coordinator, triggers, the round, `Controller`, the three slots and `Wait`, the view,
the stock slots, `InvalidDecision` and `RunFailure`, the service-node rule, the settle hook and its bounds, and the
extension points for a layer above: `MissionRules`, `before_round`, `apply`, `inputs`, `register_rules`).
**Modify:** `docs/guides/intralogistics.md` (fleet and traffic sections: `WaitOnly`, give-ups with retry delays,
failures instead of stranding, no energy planning in travels, make-way through the coordinator),
`docs/guides/events-and-traces.md` (event tables: every event added and removed), `docs/guides/experiments.md`
(failure kinds, instants and KPIs of failed replications), `docs/guides/layout.md` (registration, `buffer`,
`coordinator`), `docs/guides/studio-map.md`, `docs/guides/index.md`, `docs/api/intralogistics.md`, `docs/api/core.md`,
`docs/tutorials/building-an-agv-system.md`, `docs/tutorials/index.md`, `docs/tutorials/logging.md`,
`docs/examples/intralogistics.md`, `docs/intralogistics/`, `docs/introduction/architecture.md`,
`docs/development/agent-skill.md`, `README.md`, `zensical.toml` (nav), `CLAUDE.md` (the intralogistics section, the
module list, `benchmarks/` and `tests/` lines), `skills/simulatte-intralogistics/SKILL.md` and
`references/api-reference.md`, `skills/simulatte-dev/` where it names the removed API, `CHANGELOG.md`.

- [ ] Every code block marked `{ .run }` runs (`tests/test_docs_run_blocks.py`); links resolve
  (`tests/test_docs_links.py`); `uv run --all-extras zensical build` is clean.
- [ ] `CHANGELOG.md`, an unreleased 0.19.0 section (no version or date change): what is new, and a migration table
  that maps every removed name of §5.8 and of Tasks 5 to 7 and 18 to what replaces it (for example
  `FleetCoordinator` → `Fleet` and `Coordinator`; `TransferOrder` → `Coordinator.request` or `Fleet.assign`;
  `Warehouse` → `Buffer`; `RepositioningPolicy` → the rest slot; `on_low_battery` → the charging slot;
  `AGVState.STRANDED` → `RunFailure("battery_depleted")`; `Wait` of `traffic` → `TrafficWait`;
  `max_traffic_requeues` → `StandardTrafficPolicy(max_give_ups=)`; `ParkingArea.enter` and `available_capacity` →
  `reserve`, `arrive`, `leave` and `available`; `ChargingStation.recharge(on_granted=)` → the station's places and
  queue; Python 3.11 → 3.12).
- [ ] The grep of Task 18, extended to `docs skills CLAUDE.md README.md`, finds the removed names only in the
  changelog's migration table.
- [ ] Commit `docs: pallets, missions and decision slots; the 0.19.0 migration table`.

### Task 20 — Acceptance of plan 1 (§9, §11 row 1)

**Modify:** `specs/research/2026-12-02-warehouse-1-acceptance.md`, `specs/2026-11-21-agv-traffic-design.md`,
`specs/2026-11-23-layout-only-models-design.md`, `specs/2026-11-25-studio-map-design.md` (an amendment section at the
end of each), `specs/2026-12-02-warehouse-design.md` (status line: plan 1 implemented, with the head commit).

- [ ] Traffic evidence, as the traffic and layout-only acceptances ran it: `benchmarks/layout_safety.py --worlds 1000
  --first 100000`, `--first 2000000` and `--first 9930000` (six runs per world: two controllers, three routers);
  exit 0, no violation, every run returned or ended with a `RunFailure`; record runs, events, failures by kind with
  their seeds, features exercised, the measures of Task 13 (arcs, traffic waits, resolved deadlocks, stuck waits, runs
  that reached their end, missions concluded, simulated time; the `ReservationController` runs and the undersized
  worlds apart), and the comparison with the counts of the layout-only acceptance. Seeds 100000 to 100099 are also
  reported beside the base column of the stage 1 review, with Task 13's floors (at least 9,939 waits and 3,263 resolved
  deadlocks under `ReservationController`, by adding worlds if the count per world stays lower). Expected failures: a
  `deadlock` that the monitor confirmed; `battery_depleted` only in the undersized worlds of Task 13, zero elsewhere
  (with the battery mapping of Task 13 the 37 runs of stage 1 that 0.18.0's diversion rescued, and the runs that
  stranded, are expected not to deplete). Any other failure, and any `battery_depleted` outside those worlds, is
  investigated and reported.
- [ ] The §17 items of the traffic design and Appendix A: list each with the test of `test_traffic_scenarios.py` that
  covers it on the new layer; the lone-vehicle parity tests under both controllers; digests across observers and
  `PYTHONHASHSEED`; the PyPy lane run locally (`uv run --python pypy-3.12 pytest tests/core tests/execution
  tests/intralogistics tests/layout -o addopts="-q -p no:cacheprovider"`).
- [ ] Gates: full suite with coverage, ruff check and format, ty, zensical build, `pnpm typecheck && pnpm test` and
  the browser specs, the overhead gate of the CI `bench` job run locally on CPython 3.14 (`--warmup 1 --repeat 5
  --processes 3`) against both baselines, with the figures of Task 2 beside them.
- [ ] Benchmarks: `benchmarks/intralogistics.py` every mode against `none` (report only); `benchmarks/large_fleet.py`
  at the 8-hour target run of the route-search acceptance, reservation control, default router, on one quiet core of
  bigboss: wall time, validity counts, failures by kind, peak memory, the largest number of open waits, against the
  record in `specs/research/2026-11-27-route-search-reuse-acceptance.md`. A slower run is reported with a profile
  (`--profile`); no change is made in this plan.
- [ ] Amendments: the traffic design (the fleet's part in waits, give-ups with retry delays and their bound in the
  policy, make-way through the coordinator, `StayIdle`, `WaitOnly`, `TrafficWait`, no energy planning,
  `RunFailure(deadlock)` and `battery_depleted`); the layout-only design (kinds registered by components,
  `buffer` and `coordinator` added, `warehouse` and `order` removed, the placement table and its reserved
  `"outlined"` entry); the Studio map design (buffers drawn as small footprints, the vehicle table of the eight
  states, missions in place of orders, the bench workloads on the new layer).
- [ ] The acceptance file complete: Result; Changed expectations (every entry of Tasks 5 to 18); Evidence; Gates;
  Benchmark; the design questions this plan decided (copied from the report of the plan's author) with the
  maintainer's rulings where given. Evidence states the liveness claim of the new layer (stage 1 review, point 6): a
  run returns with every open wait reported, or fails with a typed `RunFailure` whose deadlock the monitor confirmed;
  and records the share of `ReservationController` runs that end in `deadlock` under `StandardTrafficPolicy` and under
  `WaitOnly` separately, per evidence run (`WaitOnly` is drawn only from seed 9930000 on), beside stage 1's 64 of 300
  reservation runs of seeds 100000 to 100099 under the policies the worlds draw.

**Open, waits for Davide's ruling (Open 2 of the stage 1 review):** whether a vehicle in the retry delay of a give-up
may be moved out of the way. The share of reservation runs that end in `deadlock` depends on it. Until he rules, the
acceptance file records the share as measured on the layer as built, says that it depends on this ruling, and draws
no conclusion from its size.
- [ ] Commit `docs: acceptance of the fleet rework; amendments to the traffic, layout and Studio map designs`.

**Acceptance (gate):** plan 1 complete; plans 2 and 5 may start.

## Self-review

- Spec coverage: §5.8 removal (Task 18) and `build_simple_system` rewritten with a named result (Task 12); §5.9 kinds
  in the layout and Studio (Tasks 15, 17, 18); W30 migration standard (Tasks 13 to 16, with the list in the
  acceptance file); §6.6 generic collectors `FleetKPIs` with time by exclusive state and energy, and `TrafficKPIs`
  (Task 16); §8 documentation for this part (Task 19; the plant guide and tutorial are plans 3 and 4); §9 traffic
  evidence again, invariants after every event, determinism, coverage, overhead gate, large-fleet benchmark (Tasks
  13, 20); the amendment sections (Task 20). Lane cases of §9 belong to plan 2. Design §7's buffer as a small
  footprint and the eight states on the map, and the Studio bench on the new layer (Task 17).
- Types: `SimpleSystem`, `Coordinator.of`/`add`, `FleetKPIs(fleet: Fleet)`, `TrafficKPIs(fleet: Fleet)`,
  `FleetTimeSeries(fleet: Fleet)` match parts A and B.
- Proportion: interfaces, fixed rules, test assertions and commands; no bodies.
