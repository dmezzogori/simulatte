# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## API Stability

Simulatte is under active development. All APIs — including those outside `simulatte.experimental` — should be considered unstable and may introduce breaking changes between releases without prior deprecation.

## Build and Development Commands

```bash
# Setup
uv sync --dev --all-extras
uv run --all-extras pre-commit install

# Tests (serial, as CI runs them; `-n auto` runs them on every core, as the pre-commit hook does)
uv run --all-extras pytest
uv run --all-extras pytest -n auto

# Docs
uv run --all-extras zensical build
uv run --all-extras zensical serve
```

## Repository Structure

```
simulatte/
├── src/simulatte/          # Main package
│   ├── __init__.py         # Stable entry points (Environment, Runner, Provenance, TraceRecorder, Trace, KPI, Collector, event base classes)
│   ├── environment.py      # SimPy environment wrapper: event bus, entities, RNG streams, activation, log sinks
│   ├── events.py           # Event base classes, @event_type catalog, deltas, EventBus
│   ├── entities.py         # Entity base, registry, ids, state schemas, lifecycle
│   ├── rng.py              # RNG stream derivation and sampler binding
│   ├── digest.py           # Semantic projection and digest
│   ├── provenance.py       # Provenance and run manifest
│   ├── kpi.py              # KPI declarations, Collector base class, observation windows
│   ├── collectors.py       # Built-in production collectors (EMA, time series, KPIs)
│   ├── logsinks.py         # Text, JSON, SQLite and history log sinks
│   ├── trace/              # Trace container: writer (TraceRecorder) and reader (Trace)
│   ├── scenario.py         # Scenario definitions
│   ├── shopfloor.py        # Central orchestrator
│   ├── job.py              # BaseJob and ProductionJob
│   ├── server.py           # Processing resources
│   ├── psp.py              # Pre-shop pool
│   ├── router.py           # Job routing logic
│   ├── dispatching_rules/  # Dispatching rule implementations
│   ├── runner.py           # Multi-simulation execution
│   ├── statistics.py       # Replication-level t intervals, Bonferroni, paired differences, Welch averaging (pure Python)
│   ├── experiments/        # experiment-v1 definitions and JSON schema, expansion, run(), per-run reports (results.py)
│   ├── execution/          # Managed execution: coordinator, store, supervisor, child; SP5 adds the pieces below
│   │   ├── scheduler.py, slots.py            # Experiment dispatch over K slots; local slot default
│   │   ├── ssh.py, bootstrap_remote.py       # SSH transport and POSIX bootstrap scripts for remote hosts
│   │   ├── staging.py, provisioning.py       # Hash-verified staging and uv environment provisioning (coordinator and host sides)
│   │   ├── preflight.py                      # Local checks before a project runs remotely
│   │   ├── replay.py                         # Full-level replay verification
│   │   └── workers.py, workers_cli.py        # workers.toml and `simulatte workers list|check|setup|prune`
│   ├── studio/             # Optional Studio server; experiments.py holds the experiment, comparison and replay commands
│   ├── layout/             # Layout of every environment: placement (facilities at their nodes or by their outlines), generated transport networks, stages, bundle and hashes
│   ├── builders.py         # Factory functions for system setup
│   ├── distributions.py    # Statistical distributions
│   ├── typing.py           # Shared type definitions
│   ├── policies/           # Release policies and triggers
│   │   ├── draco.py        # DRACO policy
│   │   ├── norms.py        # Workload norm definitions
│   │   └── slar_limit.py   # SLAR-Limit policy
│   ├── intralogistics/     # Pallets and holders (buffer, stand, rack, staging area with lanes, dock and truck), AGV fleet, missions, the coordinator and its decision slots, material transport (graph, routing, traffic control, motion, metrics)
│   └── experimental/       # Unstable modules (gymnasium wrapper)
├── studio/                 # TypeScript workspace (pnpm): trace reader, playback, scene (the map), export, viewer app (experiments, results, compare panels, Overview panel) and offline player; harness/ (render harness), fixtures/map/ (frame fixtures), bench/, browser/ (Playwright specs and screenshot baselines)
├── benchmarks/             # Overhead benchmarks against simulatte 0.12.0 (CI bench job); layout_overhead.py measures what a layout costs; large_fleet.py is the 100-AGV world of 2,562 nodes (a 50 x 50 lattice of one-way aisles and the spurs of its facilities, each bay a buffer, served through transport requests and the stock slots) that the router search is measured on (not a CI gate): it prints the kind and diagnosis of a `RunFailure` and exits non-zero; layout_safety.py runs the random worlds of the tests and counts failed runs by kind; lane_safety.py runs the random lane worlds of the tests (`tests/intralogistics/lane_worlds.py`: staging areas whose rows are lanes, with drop-off, pick-up and through traffic) under `WaitOnly` and the standard policy with the lane monitor, counts outcomes, deadlocks by aisle style and rows held without a mission, and exits non-zero on a violation, an exception, a timeout or a run that does not end; lane_throughput.py measures what a closed row costs (one 3 x 11 area, 1 to 4 vehicles per fleet, under both policies and free flow)
├── examples/               # Runnable example scripts (intralogistics_simple, _intermediate, _advanced, _traffic, _components: a stand, a rack, a staging area and a dock with trucks)
├── tests/
│   ├── core/               # Tests for stable modules
│   ├── execution/          # Tests for managed execution, experiments' scheduler, workers (fake ssh and uv are POSIX-only)
│   ├── intralogistics/     # Tests for intralogistics modules; random_worlds.py draws random worlds built on buffers, fleets and requests through the layout, with an independent monitor; pallet_support.py holds the helpers of the pallet, mission and slot tests; route_oracle.py and idle_search_oracle.py keep the route search and the idle search that this branch's kept searches and ranked idle search replaced, and check every request and every search of a run against them; lane_support.py builds the small lane worlds (a staging area between two aisles, `lane_world(...)`) and lane_worlds.py the random ones with the `LaneMonitor`, behind test_lanes.py, test_lane_routes.py and test_lane_worlds.py
│   ├── layout/             # Tests for the layout package and the documented layout examples
│   ├── experimental/       # Tests for experimental modules
│   └── test_docs_run_blocks.py, test_docs_links.py  # The docs' `{ .run }` blocks (the examples page equals the five examples; the layout guide and the two fleet-layer guides execute) and the link checker
├── docs/                   # Website sources (simulatte.dev), built with Zensical
├── overrides/              # MkDocs theme overrides
├── pyproject.toml          # Project metadata, tool config
└── zensical.toml           # Documentation site config
```

## Architecture Overview

Simulatte is a discrete-event simulation framework for production planning and control and intralogistics, built on SimPy.

### Core Components

**Environment** (`src/simulatte/environment.py`): SimPy wrapper that carries the event bus (`env.bus`, `env.emit`, `env.wants`), the entity registry (`env.entities`), named RNG streams (`env.rng`, `env.bind`, seeded by `Environment(seed=)`), activation (`env.activate()`, `env.on_activate`; `env.run()` activates on first use, manual `env.step()` needs `env.activate()` first), the semantic digest and run manifest (`env.enable_digest()`, `env.fingerprint()`, `env.manifest()`), KPI collectors (`env.collectors`, `env.configure_kpis`) and per-environment logging through sinks (`simulatte.logsinks`: text/JSON/SQLite/history). Supports a context manager that closes trace recorders and sinks.

**Layout** (`src/simulatte/layout/`): every environment has one layout, `env.layout`, created on first read or at activation (`Layout(env, file=, limits=)` only to give it a file layer or limits, before the first read). It positions entities, holds the transport network and is written to every trace and manifest. A network is declared once with `env.layout.set_network(Explicit(graph) | Lattice(...) | Lanes(...))` before activation (the last declaration before preparation wins); components take handles only (`layout.graph()`, `layout.node(id)`, `layout.node_at(address)`, `layout.port(entity, name)`), and a concrete `LayoutGraph` or `Node` raises `LayoutError`. Physical fields (`agv.current_node`, `fleet.graph`, bays) raise `LayoutNotReady` until `env.layout.prepare()` or `env.activate()` and then hold canonical nodes: compare them with `==`. `import simulatte` imports neither the layout nor the intralogistics graph. A buffer, a stand, a parking area or a charging station without an explicit position is placed at the node it is bound to (`layout/auto.py`: beside its node and away from the network for a buffer and a stand, centred with a 3 x 3 m footprint for the other two); a rack, a staging area and a dock are placed by their own outline (`placement="outlined"`: four corners that the component's `outline` function computes from its nodes, saved in the target, placed at their mean with the rectangle's rotation and footprint); a vehicle's default footprint is its type's `size`. The rules read inputs saved in the bundle's `targets` (`size`, `node_ids`, `outline`). A bundle with a target of kind `stand`, `rack`, `staging_area`, `dock` or `production_line` is schema 1.2 (files keep 1.0 and 1.1) and named `layered-v3`; else one with `size` or `node_ids` is named `layered-v2`, every other `layered-v1`; the hashes differ and the readers accept all three. A rotation that is not a multiple of 90 degrees comes from `atan2` and is not pinned across platforms. A `truck` is never placed.

**Events and entities** (`events.py`, `entities.py`): every state change is a typed event (`DomainEvent` with deltas, `ObserverEvent` for logs and KPI samples) registered with `@event_type` and emitted behind `if env.wants(Cls): env.emit(Cls(...))`; event construction must call no user code. Components are entities with ids (`job-<n>`, `server-<n>` or `name=`, builder names `wc-<i>`, `shopfloor`, `router`, `psp` plus `prefix=`). Observers never change results (see `tests/core/test_invariance.py`).

**Trace** (`src/simulatte/trace/`): `TraceRecorder` writes a run to a chunked, checksummed file (levels `full` and `kpi`); `Trace` reads, seeks (`state_at`), verifies (`verify`) and checks (`check`) it. `studio/packages/trace` is the TypeScript reader.

**Studio map** (`studio/packages/scene`, `studio/apps/viewer/src/overview-panel.ts`): for a trace with a network the scene's `Projector` builds a pure `MapModel` (`src/map/`: floor strips, vehicles with shown state and their mission, facilities (buffers with their fill, parking areas, charging stations), wait lines, traffic summary) from the frame alone, and `src/draw/` draws one sprite per kind at one of two levels chosen by the zoom (`detailAt`: symbols of fixed pixel size, or true footprints). The static part of the model is computed once per layout object. The Overview panel and the click detail (`describe`, `renderDetail`) are built from the same model; its Goods section shows counts of missions by state (one line per mission would duplicate the vehicle lines) and one line per open transport request that no vehicle has taken (`openRequests`, the coordinator's recorded `requests`, W64). Traces without a network keep today's glyphs (`registerRenderer` still overrides a kind). A stand, rack, staging area and dock are drawn with the plain glyph of a kind the map does not know until plan 5 (`studio/packages/scene/src/index.ts`), and a truck is not drawn. `studio/harness` renders fixture frames (`node studio/harness/render.mjs <out-dir>`, out-dir outside `studio/`); `browser/map.spec.ts` compares seven canvases with Linux Chromium baselines (`browser/README-baselines.md`); `studio/bench` measures the frame time on a GPU-backed renderer.

**Experiments and remote workers** (`experiments/`, `execution/`, `statistics.py`): an experiment (`*.experiment.json`, the `simulatte.experiments` API or a Studio form) expands configurations x replications into ordinary execution requests, seed `base_seed + i` shared across configurations. The coordinator owns K slots (`interactive`, `local-<n>`, `<worker>-<n>`), each with one transport; the scheduler dispatches replication-major, re-dispatches `lost` attempts at most twice and never retries `failed`. Results are replication-level scalars; `statistics.py` and `experiments/results.py` produce t intervals (pointwise, or Bonferroni per family) and paired differences by replication index. `simulatte replay` reruns a request at `full` level and labels it `verified` or `unverified`. Remote workers are POSIX hosts named in the user-level `workers.toml` (no credentials), reached over system `ssh`; the project must be a uv project, `preflight.py` checks it locally, `staging.py` ships hash-verified bundles and `provisioning.py` builds immutable cached environments with `uv sync --locked`. uv is installed only by a confirmed `workers setup --install-uv`. The store (`execution/store.py`, schema 2) holds slots, experiments, replications and replays; retention is manual (`experiment delete`, `store prune`).

**ShopFloor** (`src/simulatte/shopfloor.py`): Central orchestrator managing job flow through the simulation. Tracks WIP, coordinates routing, attaches an `EMACollector` as `shopfloor.metrics` (`default_metrics=False` to opt out). Extensible via:
- `OperationHook`: Sync or generator-based hooks for before/after operations
- `WIPStrategy`: Pluggable WIP calculation (StandardWIPStrategy, CorrectedWIPStrategy)
- `Collector` subclasses (`simulatte.kpi`, built-ins in `simulatte.collectors`): bus subscribers bound to the shop floor with `collector.attach(env)`
- `Dispatcher`: Protocol for one-call hook wiring via `attach_dispatcher()`

**BaseJob/ProductionJob** (`src/simulatte/job.py`): `BaseJob` defines the common job interface and state; `ProductionJob` represents manufacturing jobs with routing, processing times, due dates, and optional material requirements.

**Server** (`src/simulatte/server.py`): Processing resource extending `simpy.PriorityResource`. Tracks queue times, utilization.

**Policies** (`src/simulatte/policies/`): Release policies for job scheduling:
- LumsCor: Load-based scheduling
- SLAR: Server load adjustment rule
- SlarLimit: SLAR with a workload limit
- Draco: Non-hierarchical WIP control
- ConWIP: Constant Work-In-Process release (shop-wide job count cap)
- ContinuousRelease: Workload-controlled continuous release (corrected aggregate load norms)
- `starvation_avoidance`: Callback for `psp.on_arrival()` that releases jobs when first server is idle

### Supporting Modules

- **Router** (`router.py`): Job routing logic through server sequences
- **Runner** (`runner.py`): Multi-simulation execution with seed management
- **PSP** (`psp.py`): Pre-shop pool for job release control
- **Builders** (`builders.py`): Factory functions (`build_immediate_release_system`, `build_lumscor_system`, `build_slar_system`), each with `scenario=None` and `prefix=""`
- **Distributions** (`distributions.py`): Statistical distribution descriptions (`sampler(rng)`), bound to named RNG streams by `env.bind`; plain callables are accepted but opaque (the run manifest becomes incomplete)
- **Triggers** (`policies/triggers.py`): Event-driven triggers for release policies
- **ConWIP** (`policies/conwip.py`): Constant WIP release policy with EDD selection
- **ContinuousRelease** (`policies/continuous_release.py`): Workload-controlled continuous release

### Intralogistics (`intralogistics/`)

Pallet transport between holders via AGV fleets. The generic layer has pallets, positions, holders, missions and the fleet, with no operating rules; every decision is taken by a slot the user fills and is validated before it is applied. Python 3.12 is the minimum and `simpy>=4.1.2` (a run stopped at `run(until=t)` applies that instant's decisions when it continues).

- **LayoutGraph** (`intralogistics/graph.py`): Directed graph of `Node`/`Arc` (`speed_limit`, travelled `length`, `passing`); `length`, `path_length`, `outgoing(node)` (the arcs leaving a node with their targets), `subdivide(max_length)`. Written by hand, it is declared with `Explicit(graph)`; the graph a model runs on is the layout's resolved, read-only one
- **Pallets, positions, holders** (`pallet.py`, `sku.py`): `Pallet` (`pallet-<n>`, plain objects with `sku`, `tags`, `holder`; not entities), `Position` (`free`/`reserved`/`occupied`, an exit reservation, id `<holder id>/<index>`), `create_pallet`, `remove_pallet`, `live_pallets`; `Holder` (`service`, `service_time`, `service_lock`, `check_reachable`, `approach`, `picked_up`, `dropped_off`, `service_nodes`), `Service(extra, before, after, leave)` and `Phase(name, duration, distance, loaded)`. A position changes at the physical event, so `pallet.moved` comes at the end of a service (after the base time and the `before` phase); conservation holds after every event. `Buffer` (`buffer.py`): positions served from one node, an optional endless source or sink (a refill or a removal follows the `pallet.moved`), `available(sku)`
- **Stands, racks, staging areas, docks and trucks** (`stand.py`, `rack.py`, `staging.py`, `lanes.py`, `dock.py`; their entity names are never `<kind>-<n>`, which the registry refuses): `Stand`, one position at one node. `Rack(aisle=, levels=, sides=, places_per_span=, ...)`: slots `(span, place, side, level)` served from the vertical's aisle node, one `service_lock` per vertical, a `lift` phase before and a `descent` after the base time at the type's `LiftSpeeds`, none at height 0, rule `no_lift` for a type without `lift` above the floor, recorded `serving`; a rack of one vertical needs `heading`. `StagingArea(rows=, access=, drop_off=, pick_up=, ...)`: each row a lane; `check_reachable` answers `lane_blocked` (a position on the in-row path is occupied or reserved) or, for a drop-off, `lane_conflict`; its position, access and junction nodes are service nodes. `Dock(node=, length=, width=)` and `Truck(dock=, capacity=)`: one truck per dock, all positions served from the dock's node, a drop-off is `travel_in` (loaded) then the base time then the `leave` phase `travel_out`, one vehicle inside (`truck.inside`) from the start of the service to its end, bed times from `limits(...).v_max` or, for a profile without `limits`, `travel_time` (a bad speed or time raises `ValueError`; an emptied battery fails the run `battery_depleted`), `no_pick_up`, `depart()` refuses (`ValueError`, nothing changed) while a mission reserves a position, a vehicle is inside or a pallet has an open request, and a request destined to a truck that departs stays open
- **Lanes** (`lanes.py`, `staging.py`, `travel.py`, `fleet.py`, `view.py`, `mission.py`): the network declares one zone for each row (capacity 1, `hold_back`, the row's nodes with both access nodes as members; `resolve_lanes` refuses any other declaration, a row joined to another row, and a junction that is a row node of another area, at activation). A vehicle that finds the row held waits on the node before the junction; junctions are service nodes. Routers know nothing of rows: `lane_route(router, view, request, lane_nodes=, head=, tail=)` composes the router's route outside the rows with the row's path (the plain route is kept when it has the shape), and every router call of the fleet layer goes through it (`Fleet._reachable`, the idle search, the travel, `View._route`, `reaches_next`). A vehicle leaves a row by the side it entered (the executor's own `entry` record, the protocol `departed(agv, node)` is unchanged); a leg on its goal is not travelled; a reroute or step aside is not offered inside a row; a step aside avoids the junctions of the row its travel's tail enters. The stock dispatch slots ask the origin's and the destination's `check_reachable`. A row held by a vehicle with no mission is not failed by the round (the stock rest slots keep it and ask again at a release, `WAY_FREED`); lanes are fixed at activation. `ReservationController` derives no corridor with a node of a row among its nodes (`TrafficNetwork(no_corridor=)` given the lane nodes of the live holders at activation; ruling R1), so a model without rows keeps its corridors. Known limits: through traffic toward a waiter on a two-way aisle closes a cycle (a deadlock under `WaitOnly`)
- **AGV** (`intralogistics/agv.py`): Eight exclusive states (IDLE, UNLOADED_TRAVEL, LOADED_TRAVEL, SERVICE, TRAFFIC_WAIT, OPERATIONAL_WAIT, CHARGING_WAIT, CHARGING; `BUSY_STATES` count as utilized) with battery (a drain below zero fails the run with `RunFailure(battery_depleted)`; `battery_capacity=None` switches it off) and speed profile; one pallet or none (`agv.pallet`, `mission`, `queue`); `AGVType` carries `compatible`, `lift`, `length`/`min_gap` (required by `ReservationController`), `width` (keyword-only, descriptive; `AGVType.size` is `(length, width)` and none for a length of 0 or None), `corner_speed`, `turn_time` and `idle_power` (lazy; `AGV.battery_level_now()` is the pure read). **An emptied battery or a level of exactly 0 fails the run when a decision looks at the vehicle's route** (`View.route_cost`/`energy`, the fleet's route checks, a make-way request, `View.standard_target`, a travel that finds no route), whatever the router (`battery_depleted`, causes `idle`, `empty`, `arc`, `service`); a route query (`route_cost`, `energy`, the fleet's route checks) about a vehicle at 0 on its fleet's station node answers "no route" and does not fail, a request to move it (make-way, `standard_target`, a travel) does. A vehicle nothing looks at keeps the lazy rule. The default speed profile slows a vehicle with its level, so an undersized battery shows as a slow vehicle before it fails the run. Its state also holds `wait` and `route` (set by `traffic.wait_started`/`agv.routed`, cleared by `traffic.wait_ended` and the event that ends the travel, kept without subscribers) and the constant `battery_capacity`
- **Speed and kinematics** (`speed.py`, `kinematics.py`): `SpeedProfile`, `KinematicProfile.limits` -> `Kinematics`, `TrapezoidalProfile`; the pure run planner (`plan_run`, constant-acceleration phases, the `piecewise` motion curve)
- **Fleet and missions** (`intralogistics/fleet.py`, `mission.py`): `Fleet` owns vehicles of one `AGVType` and five commands, each validated completely and raising `InvalidDecision(rule, ...)` with nothing changed: `assign(pallet, destination, agv, after=None)`, `revoke`, `replace_pallet`, `send(agv, target, purpose)` (`rest`, `make_way`, `charging`) and `charge(agv, station, until)`; it takes no decision. `Mission` (`mission-<n>`; states `confirmed`, `unloaded_travel`, `picking_up`, `loaded_travel`, `dropping_off`, `leaving`, `concluded`, `revoked`) is a plain object; a revocation emits `mission.revoked` and no `mission.state_changed`. `MissionExecutor` runs a vehicle's mission, move or charge, and is the `TravelHost` of the fleet's travels. A rest or make-way move is interrupted by `assign` or `charge` (`stop_node`, `start_node`); an unloaded travel that gives up (`GiveUp(retry_after)`) returns its mission to the head of the queue and the vehicle stands out the delay in `TRAFFIC_WAIT`, and may be moved out of the way meanwhile (its delay keeps running); a charge's travel that gives up keeps its reserved place, the vehicle standing out the delay in `CHARGING_WAIT` where it stopped (movable out of the way, left alone by the stock rest slots) until the delay or such a move ends, and the charge counts its give-ups; a vehicle queued at a full station is moved only off a service node, never to park (a parking move spends energy no charging rule budgets); `move_returned` says that a move ended at this instant where it started, `move_ended` that it ended at this instant, arrived or given up. `MissionRules` is the hook of a layer above (checks inside the command, notifications after it). Its state counts `waits`, `stuck_waits` and `deadlocks` from the start of the run (a deadlock once per distinct fleet; a vehicle with no fleet counts nowhere)
- **Coordinator and decisions** (`coordinator.py`, `control.py`, `view.py`, `policies.py`): one `Coordinator` per environment owns the fleets, the open `TransportRequest`s (`request`, `cancel`; a request closed by an `Assign` stays closed when its mission is revoked; `request_mismatch`) and the decision round, run on `env.at_settle` at an instant at which a `Trigger` (any `StrEnum`) was raised: `before_round()`, then `controller.decide(view)` with each answer applied (`apply`, `inputs` are hooks) before the next question, then the ready vehicles start, the service-node rule is checked (`stay_on_service_node`; a vehicle whose rest move ended at this instant where it started may stay) and idle vehicles go to their traffic controller. `Controller(charging, dispatch, rest)` asks the slots in that order; a slot has `listens` and `decide(view)` and answers a decision (`Assign`, `Revoke`, `ReplacePallet`, `Send`, `Charge`, `Stay`), `Wait(until)` (one pending retry per slot) or None. `View` is the read-only view (28 queries, including `route_cost`, `energy`, `standard_target`, `made_way_from`, `move_returned`, `move_ended`, `delayed`; `moving_vehicles` may hold a vehicle with a queued mission, which `Assign(after=None)` refuses `vehicle_busy`; `idle_vehicles` and `ready_vehicles` leave out a vehicle without a node, and `idle_vehicles` also, until the round's decisions end, one a `Stay` was applied for). Stock slots: `NearestIdle`, `RoundRobin`, `StayInPlace`, `NearestParking` (the rest slots also move a charged vehicle off its station under any controller; they decide rest once, when a vehicle ends a mission or a charge, and not again for a vehicle that may stay and ends a rest or make-way move (W68); a vehicle that must move and has no target is kept, with no `Wait`, and asked again only when another vehicle releases what blocks it or a place is freed: `ReservationController` calls `Coordinator.released(agv, resources)` at every release, which raises `Trigger.WAY_FREED` for the kept vehicles it concerns, and a custom traffic controller of occupancy owes the same call), `ThresholdThenFull`, `EnergyAware`. A model with charging and no rest slot keeps charged vehicles on their stations (under free flow or `WaitOnly`; under `ReservationController` with `StandardTrafficPolicy` a make-way request moves them off, and fails the run `battery_depleted` if idle power emptied the battery meanwhile). `make_way` of the coordinator serves the traffic controller: a vehicle with decided work (its charge queued, a mission's retry delay) is not moved where it cannot reach that work; the chain of make-way moves ends when the vehicle starts a mission or is idle where it blocks no wait and may stay. An invalid decision fails the run with `RunFailure(invalid_decision)` and a diagnosis (slot, decision, rule, inputs); `settle_limit` and `max_round_decisions` fail it as `stalled`; `register_rules` adds rule names
- **Travel** (`intralogistics/travel.py`): the travel executor, which reads only its `TravelHost` (`env`, `graph`, `router`, `traffic_controller`, `lookahead_margin`, `parking_areas`, `service_nodes`, `lane_nodes`, `head`, `departed`, `may_give_up`, `give_ups`; `MissionExecutor` is one): routes, `TRAFFIC_WAIT` while a claim leaves the vehicle waiting, claims with look-ahead, waits, runs through nodes, turns, stop requests (no energy planning: a run plans to its claim horizon whatever the battery), outcomes (`ARRIVED`, `GAVE_UP`; a router that finds no route for a travel its fleet validated raises `ValueError`), the standard search for idle targets (`standard_target`: under `ReservationController` and its own view an idle search whose every way out has a blocked item answers None without asking the router; otherwise the router is asked once per candidate in node order, then the candidates with a route are examined cheapest first and the first that passes is returned, the node of least key that the single loop the search replaced returns; `priority_fn` and the view's reads are called for the examined candidates only, so they must be pure; `tests/intralogistics/idle_search_oracle.py` keeps that loop and checks every call)
- **Traffic** (`traffic.py`, `network.py`, `reservation.py`, `traffic_holdings.py`, `traffic_view.py`, `traffic_entities.py`, `traffic_policy.py`): the `TrafficController`/`TrafficView`/`TrafficPolicy` protocols, reactions and value types (`TrafficWait`, not `Wait`) and `FreeFlowController` (default) in `traffic.py`; `TrafficNetwork` (capacities, segments, `Zone`s, derived corridors and dead-end branches, claims) in `network.py`; `ReservationController` (queue, fairness gate, grants, waits, reviews, deadlock detection, make-way, stuck waits; a deadlock no reaction resolves fails the run with `RunFailure(deadlock)`) with its holdings ledger (`controller.ledger`, also `mean_hold`), view and `segment`/`zone` entities; `StandardTrafficPolicy(max_give_ups=3, retry_after=1.0)` and `WaitOnly` (no review, no break of a deadlock, `make_way_target` answers `StayIdle()`)
- **Routing** (`intralogistics/routing.py`, `route_search.py`, the latter internal: its names are not part of the library's interface): `Router`, `RouteRequest`, `Route`; `ShortestDistanceRouter` (default), `FastestRouter`, `CongestionAwareRouter` (heuristic); costs are comparable only within one router; the shared validation of limits and turning values. The Dijkstra router and `FastestRouter` keep a search per origin (and, by time, per everything a leg's time depends on) and continue it for the next destination (a search by length also keeps the cost of each route it has answered), at most `max_states` of them (default 1024, least recently used discarded); a request is answered from one only for a layout-built graph that is exactly a `LayoutGraph`, an empty `avoid`, one of the two built-in views and the graph's own origin node, and not for A* or a request of the congestion-aware router that carries a penalty. Every route keeps the nodes, the cost to the last bit and the `None` and exception cases of a search made for that request alone (`tests/intralogistics/route_oracle.py` checks it); `limits`, `corner_speed`, `turn_time`, `depletion_fn` and `travel_time` must be pure
- **Metrics** (`intralogistics/metrics.py`): bus collectors scoped to a fleet, none attached by default: `FleetKPIs` (`time_<state>` for the eight states, `utilization`, `missions`, `throughput`, `mission_time`, `empty_leg_time`, `loaded_leg_time`, `mission_distance`, `request_wait`, `energy_consumed`, `energy_charged`, `charges`; over the window up to a failure), `TrafficKPIs` (including `give_ups`) and `FleetTimeSeries` (`plot_fleet_utilization()`, `plot_open_requests()`, `plot_throughput()`, `plot_buffer_fill()`)
- **Events** (`intralogistics/events.py`): fleet, AGV (including `agv.routed`), pallet (`pallet.created`/`moved`/`removed`, `position.reserved`/`released`), mission (`mission.confirmed`/`started`/`state_changed`/`revoked`/`concluded`), service (`service.started`/`phase`/`ended`, only for a service with a phase or a lock), request and decision (`request.opened`/`closed`, `decision.applied`), traffic (`traffic.reserved`/`released`/`wait_started`/`wait_ended`/`wait_stuck`/`deadlock`), charging (`charging.reserved`/`requested`/`started`/`ended`/`left`) and parking (`parking.reserved`/`entered`/`left`/`released`) events; `charging.ended` is only the end of a charge at a place (no place freed)
- **Facilities**: `ChargingStation` (`charging.py`, state constants `slots`; places reserved at the decision of a charge, taken on arrival, freed when the vehicle leaves the station's node; a full station queues requests first in first out; `recharge(agv, target_pct)` charges an occupant), `ParkingArea` (`parking.py`, state constant `capacity`; `reserve`, `arrive`, `leave`, `release`, `available`)
- **Builders** (`intralogistics/builders.py`): `build_simple_system(env)` for quick setup, on `env.layout`; returns a `SimpleSystem` (`coordinator`, `fleet`, `agvs`, `source`, `sink`, `charging_station`, `parking_area`, `graph`; `transfer(sku)` opens a request), AGVs named `vehicle-<i>`
- **Layout and Studio**: the layout kinds `buffer`, `stand`, `rack`, `staging_area`, `dock`, `parking_area`, `charging_station`, `agv` and `fleet` register themselves with `register_kind(ComponentKind(...))`; the Python reader refuses a 0.18.0 bundle or trace with a `warehouse` (`LayoutError`, `TraceCorrupted`), Studio's reader still opens it and skips warehouses and orders; the map draws buffers (the new kinds as plain glyphs), and the Overview's Goods section shows counts of missions by state and the open transport requests

### Experimental Modules (`experimental/`)

Unstable APIs, subject to change:

- **SimulatteEnv** (`experimental/gymnasium.py`): Gymnasium ABC for wrapping simulations as RL environments. Users subclass it and implement six abstract methods (setup, get_observation, apply_action, compute_reward, is_terminated, is_truncated). Two optional hooks: `teardown()` for resource cleanup between episodes, `get_info()` for step metadata. Base class handles reset/step/close lifecycle and state guards.


## CI/CD

GitHub Actions workflows live in `.github/workflows/`:

- **ci.yml**: CPython 3.12/3.13/3.14/3.15, plus a PyPy 3.12 compatibility lane (core, execution, intralogistics, layout); lint and type checks run on CPython 3.14. Coverage and its 99 % floor are measured on 3.14 and 3.15 (3.14 uploads to Codecov); 3.12 and 3.13 run every test with `--no-cov`, since coverage's line tracer made them two to three times slower there. An `execution-native` lane runs the execution, statistics, experiment and Studio tests on macOS and Windows, a two-slot local experiment through the CLI, and on Windows asserts that `workers check` reports SSH workers as untested (the fake-ssh, staging and provisioning tests are POSIX-only and skip on Windows). A `trace-ts` job tests the TypeScript workspace, browser specs (the map screenshot comparison runs on Linux Chromium against baselines made on arm64, unverified on x86_64) and packaged wheel, and a `bench` job gates the no-subscriber overhead against `simulatte==0.12.0`.
- **docs.yml**: Builds and deploys documentation to GitHub Pages on push to `main`.
- **publish.yml**: Publishes to PyPI via trusted publishing when a `v*` tag is pushed.

## Releasing

Releases are run by agents on the maintainer's instruction; he does not carry the steps in his head, so do all of them, in this order, and report each result.

1. **Before the merge**, on the release branch, in commits of their own:
   - `CHANGELOG.md`: the version's heading carries the day of the tag (`## X.Y.Z — YYYY-MM-DD`). A date written when the work started is stale: set it last.
   - `CITATION.cff`: `version` and `date-released` are those of this release. Zenodo reads this file at the tagged commit for the record's metadata. It carries the concept DOI only (`10.5281/zenodo.21027366`, which resolves to the latest version); a version DOI cannot be known before the release and is not written here.
   - `pyproject.toml`: `version`, with `uv lock` so that `uv lock --check` passes in the publish job.
   - `publish.yml`: its `build-and-test` job is not a lane of `ci.yml`: it runs the whole suite under coverage on the interpreter of `.python-version`, then lint, the Studio assets and the build. Run it by hand on the release branch before the merge (`gh workflow run publish.yml --ref <release-branch>`, then `gh run watch`): a manual run publishes nothing, and it is the only way to see this job fail before the tag (at 0.18.0 it failed after the tag, on a new runner image). Check that it ends well inside its `timeout-minutes`.
2. **Merge**: all checks green on the release pull request, then squash-merge (the pull request's title and body become the commit on `main`). The push to `main` deploys the docs site (`docs.yml`): check that run.
3. **Tag**: an annotated tag `vX.Y.Z` on the merge commit, pushed. That starts `publish.yml` (suite, lint, Studio assets, build, then PyPI by trusted publishing; the `release` environment has no approval step). Wait for it and check the version on PyPI.
4. **GitHub release**: `gh release create vX.Y.Z` as a full release (not a draft, not a pre-release), with notes in the form of the earlier releases (a sentence, then Highlights from the changelog). This step is not optional: a webhook on the `release` event makes Zenodo archive the tag and mint the version DOI. A tag without a GitHub release gets no DOI.
5. **After**: check the new version under the concept record (`https://zenodo.org/api/records?q=conceptrecid:21027366&all_versions=true&sort=mostrecent`) and report its DOI; re-lock `examples/uv_project` against the published version in a small pull request.

Do not print the repository's webhook configuration (`gh api repos/.../hooks` shows the Zenodo hook's URL, which contains its access token); to check that the hook exists, select the `name`, `active` and `events` fields only.

## Contributing

See `CONTRIBUTING.md` for the full workflow. Key rules: branch from `main` as `feature/<name>` or `fix/<name>`, open a PR, all checks must pass, squash-merge by maintainer only. Update `docs/` when adding or changing functionality.

## Documentation

The `docs/` folder contains the sources for the official website at [simulatte.dev](https://simulatte.dev), built with [Zensical](https://github.com/dmezzogori/zensical) (MkDocs-based). Configuration lives in `zensical.toml`; theme overrides in `overrides/`.
