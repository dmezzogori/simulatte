# Events, traces and KPIs

Every state change in a Simulatte run is a typed event on the environment's event bus. Logging, KPI collectors, the semantic digest and the trace recorder are all subscribers of that bus. This guide explains the pieces and how they fit together; the [Logging tutorial](../tutorials/logging.md) and [ShopFloor extensibility](../tutorials/shopfloor-extensibility.md) show the hands-on side, and the [Events & traces API](../api/events-and-traces.md) lists the classes.

The stable entry points are exported from the top-level package:

```python
from simulatte import (
    Collector,
    DomainEvent,
    Environment,
    Event,
    KPI,
    ObserverEvent,
    Provenance,
    Runner,
    Trace,
    TraceRecorder,
)
```

Component classes (`Server`, `ShopFloor`, `Fleet`, `Coordinator` and so on) stay importable from their modules.

## 1) The event bus

An event is a frozen dataclass stamped with the simulation time `t` and a per-environment sequence number `seq`. There are two families:

- **Domain events** (`DomainEvent`) describe the trajectory of the simulation: a job joined a queue, an operation started, an AGV changed state. They can carry **deltas**, the changes they make to the state of entities (`set`, `insert`, `remove`, `move`, `put`, `delete`, `create`, `retire`). Applying the deltas of all events to the initial state reproduces the state of the run at any point.
- **Observer events** (`ObserverEvent`) are emitted for observers: `log` records and `kpi.sample` points. They never carry deltas and are not part of the trajectory.

Subscribe a handler to one or more event classes, to `"*"` (every domain event, including types registered later) or to `"**"` (everything). Delivery is synchronous, in subscription order:

```python
from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.scenario import Scenario
from simulatte.shopfloor import JobFinished

env = Environment(seed=7)
finished = []
subscription = env.bus.subscribe(lambda e: finished.append((e.t, e.job, e.lateness)), (JobFinished,))
build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
env.run(until=200)

print(len(finished), finished[0])
subscription.cancel()  # stop listening
```

A subscriber observes: it must not emit domain events, schedule SimPy events or draw from `env.rng`. Emitting a domain event from a subscriber raises; `Environment(debug=True)` additionally rejects subscribers that schedule events or draw random numbers.

### Guarding emission with `env.wants`

Components build an event only when somebody listens. `env.wants(EventClass)` is a constant-time lookup, so the guard costs next to nothing on runs without subscribers:

```python
from simulatte import DomainEvent
from simulatte.events import event_type


@event_type("demo.maintenance_started")
class MaintenanceStarted(DomainEvent):
    server: str
    duration: float


if env.wants(MaintenanceStarted):
    env.emit(MaintenanceStarted(server="wc-0", duration=3.0))
```

Build the payload from data you already have; building an event must not call user policies or callbacks, because attaching an observer must never change what the simulation does. `env.emit` stamps `t` and `seq`; an instance that already has a `seq` is rejected.

### The event catalog

Every `@event_type` is registered in a global catalog with its payload fields, their wire types and the entity fields its deltas may touch. A field declared for a kind may also be changed on an entity whose class derives from that kind's class with a kind of its own (`simulatte.entities.base_kinds`): a subclass of `Coordinator` with its own kind takes the touches of `coordinator` in the request events, and debug mode accepts them. The built-in types are:

| Area | Types | Defined in |
|---|---|---|
| Lifecycle | `entity.created`, `entity.retired` | `simulatte.entities` |
| Runs | `run.failed` | `simulatte.events` |
| Pre-shop pool | `psp.entered`, `psp.exited` | `simulatte.psp` |
| Shop floor | `shopfloor.entered`, `operation.started`, `operation.completed`, `shopfloor.wip_updated`, `job.finished` | `simulatte.shopfloor` |
| Server | `job.queued`, `job.granted`, `job.queue_left`, `job.released`, `server.queue_reordered`, `server.work_credited` | `simulatte.server` |
| Release policies | `policy.decision` | `simulatte.policies` |
| Fleet | `fleet.agv_added` | `simulatte.intralogistics.events` |
| AGVs | `agv.state_changed`, `agv.placed`, `agv.move_started`, `agv.move_ended`, `agv.move_interrupted`, `agv.battery_changed`, `agv.routed` | `simulatte.intralogistics.events` |
| Pallets and positions | `pallet.created`, `pallet.moved`, `pallet.removed`, `position.reserved`, `position.released` | `simulatte.intralogistics.events` |
| Missions and services | `mission.confirmed`, `mission.started`, `mission.state_changed`, `mission.revoked`, `mission.concluded`, `service.started`, `service.phase`, `service.ended` | `simulatte.intralogistics.events` |
| Trucks | `truck.arrived`, `truck.departed` | `simulatte.intralogistics.events` |
| Coordinator | `request.opened`, `request.closed`, `decision.applied` | `simulatte.intralogistics.events` |
| Traffic | `traffic.reserved`, `traffic.released`, `traffic.wait_started`, `traffic.wait_ended`, `traffic.wait_stuck`, `traffic.deadlock` | `simulatte.intralogistics.events` |
| Plant orders and production | `order.issued`, `order.released`, `order.assigned`, `order.staged`, `order.loaded`, `order.completed`, `batch.assigned`, `production.started`, `production.finished`, `batch.completed`, `column.opened`, `column.done`, `area.freed`, `commitment.made`, `commitment.released`, `truck.yard_arrived`, `truck.admitted`, `dedication.started`, `dedication.ended` | `simulatte.intralogistics.plant.events` |
| Charging and parking | `charging.reserved`, `charging.requested`, `charging.started`, `charging.ended`, `charging.left`, `parking.reserved`, `parking.entered`, `parking.left`, `parking.released` | `simulatte.intralogistics.events` |
| Observer events | `log`, `kpi.sample` | `simulatte.events` |

The [Logging tutorial](../tutorials/logging.md#3-built-in-events-and-component-logs) lists the payload of each production and intralogistics event.

### The fleet layer

0.19.0 changes the intralogistics catalog. The events of pallets, missions, services, requests, decisions, places and trucks are new (`pallet.*`, `position.*`, `mission.*`, `service.*`, `request.*`, `decision.applied`, `charging.reserved`, `charging.requested`, `charging.left`, `parking.reserved`, `parking.released`, `truck.arrived`, `truck.departed`); `order.*`, `fleet.pending_changed`, `warehouse.*` and `agv.load_changed` are gone, with the entity kinds `warehouse` and `order`. A few points about the new ones:

- `pallet.moved` is emitted at the end of a service, when the physical event happens, at the end of the base time and of the holder's `before` phase; a `pallet.moved` onto a vehicle (a pick-up) and one into a position (a drop-off) are the two it has. A source buffer's `pallet.created` and a sink's `pallet.removed` follow the `pallet.moved` of the same service.
- A revocation emits `mission.revoked` and no `mission.state_changed`: a mission that has not started has no vehicle state to change. `mission.started` is followed by the `mission.state_changed` into `unloaded_travel`, and `mission.concluded` is preceded by the one into `concluded`.
- `service.*` events are emitted only for a service with a phase or a lock; a service of the base time only emits none. A rack's service above the floor has the phases `lift` and `descent`, a truck's the phases `travel_in` and `travel_out` (`service.phase` names the phase; the base time is `base`), and both holders record the vehicle being served: `service.started` sets and `service.ended` clears a rack's `serving` entry for the position and a truck's `inside`, with the change in the event's deltas.
- `truck.arrived` (`truck`, `dock`) is emitted when a `Truck` is made at an empty dock, after `entity.created`, and sets the dock's `truck`; `truck.departed` (`truck`, `dock`, `pallets`) comes at the end of `Truck.depart()`, after one `pallet.removed` for each pallet, clears it, and is followed by `entity.retired`.
- The pallet and position events (`pallet.created`, `pallet.moved`, `pallet.removed`, `position.reserved`, `position.released`) touch the `pallets`, `skus`, `reserved` and `exits` of every holder kind: `buffer`, `stand`, `rack`, `staging_area` and `truck`. The initial state of a rack, a staging area, a truck and a dock holds the constants of the kind, and no event writes them.
- A lane (a row of a staging area) has no events of its own: its zone is an ordinary `zone` entity of the traffic controller, so a wait for a row is a `traffic.wait_started` whose `resources` name the row's zone.
- `charging.ended` carries no delta: a vehicle that reached its level keeps its place until it leaves the station's node (`charging.left`).
- Missions, pallets and positions are plain objects: the recorded state of a vehicle carries its current mission and queue, and the state of a holder maps each position to its pallet and SKU. Their payloads are listed in the [Logging tutorial](../tutorials/logging.md#the-fleet-layer-and-agvs) and the guide to [pallets, positions and missions](pallets-and-missions.md).

### The plant's events

A model built with `build_plant` (see [the plant guide](plant.md)) adds the events of `simulatte.intralogistics.plant.events` to those above; they are registered when the plant package is imported. Orders, batches, pallets' commitments and trucks in the yard are plain objects, not entities. The plant's coordinator (kind `plant_coordinator`) records the open orders and the yard, so the events of an order's life and of its truck in the yard change its state; the four production events (`batch.assigned`, `production.started`, `production.finished`, `batch.completed`) change the recorded state of the `production_line` entity of a line; the other plant events touch no entity state.

- A `production_line` (id `line-L<i>`, a schema 1.2 kind placed beside its node) records `state` (`free`, `producing` or `awaiting_pickup`), `batch` (`null` or the map `id`, `order`, `sku`, `quantity`, `produced`), `since` (the instant the state began), `until` (the end of the pallet in production, or `null`) and the constants `stand` and `index`.
- The plant's coordinator, id `coordinator`, is of kind `plant_coordinator` (W100): its state holds the generic coordinator's `requests`; `yard`, the trucks in the yard in the order the plant serves them (by arrival, then order sequence), each the map `{order, arrival}`; `orders`, the open orders by id, each the map of `appointment`, `deadline`, `release`, `state` (the furthest of `issued`, `released`, `assigned`, `in_yard` and `at_dock`), `quantity`, `staged` (drop-offs made for it in its area), `loaded` (pallets on its truck), `area`, `dock`, `area_freed`, `truck_arrival` and `truck` (null until known); and the counts `completed` and `completed_late` (the orders completed since the start of the run, warm-up included, and, of those, the ones with `loading_end` after the deadline; neither is a KPI: `orders_due_completed` counts the completed orders whose deadline is in the observation window (M-02), and `orders_completed` the orders whose `loading_end` is in the window, whatever their deadline (M-15)). `order.issued`, `order.released`, `order.assigned`, `area.freed`, `truck.yard_arrived` and `truck.admitted` put the order's record, the last two also insert into and remove from `yard`; `order.staged` (`order`, `area`, `position`, `pallet`) and `order.loaded` (`order`, `truck`, `position`, `pallet`) follow the `pallet.moved` of a drop-off for the order in its area or into its truck; `order.completed` deletes the record and sets the two counts. `truck.admitted` comes after the truck's `entity.created` and `truck.arrived`, so at those two events the recorded state still shows the order in `yard`; it leaves it at `truck.admitted`. No event marks a deadline: an open order is past it when the time is.
- `order.issued` (`order`, `sequence`, `issue`, `composition`, `appointment`, `deadline`) is emitted at the order's issue and carries no deviation: a slot sees the truck's actual arrival only when `truck.yard_arrived` happens at it. `truck.admitted` (`order`, `dock`, `truck`) follows the dock's admission and comes just after the `entity.created` and `truck.arrived` of the truck `truck-order-<n>`; the generic `truck.departed` is followed by `order.completed` (`order`, `loading_end`, `truck`) at the same instant.
- `order.assigned` (`order`, `area`, `dock`, `sequence`) and `area.freed` (`area`, `order`) bracket the time an area belongs to an order; `column.opened` and `column.done` follow the columns of the area.
- A mission's type follows from the holder its pallet starts from: a stand is an A mission, a rack a B mission, a staging area a C mission. Pallet and position ids are `<holder id>/<index>`.
- **A mission's pallet after a replacement.** `Fleet.replace_pallet` emits no event that names the mission's new pallet. A reader learns a queued mission's pallet from `mission.confirmed`, and after a replacement either pairs the `position.released` (`reason` `replaced`, `exit` true) with the `position.reserved` of the same mission, or reads the plant's `commitment.released` (`reason` `replaced`) followed by `commitment.made`, which name the order, the pallet and the mission. Only B missions are replaced.
- The orders' composition and deviation are not all in the events; the run's demand is the demand trace, a separate canonical file whose hash identifies it (see [the demand trace](plant.md#the-demand-trace)).

A trace recorded by 0.18.0 with a warehouse carries `warehouse` and `order` entities, and the Python reader of 0.19.0 does not read it: `Trace.open` raises `TraceCorrupted` naming the kind, and the layout bundle of such a trace raises `LayoutError`. Studio still opens these traces and draws their map without the warehouses and orders.

## 2) Entities and ids

A component that appears in events is an **entity** with a string id. Ids are unique per environment: jobs are `job-0`, `job-1`, ..., servers `server-0` unless you pass `name=`, and the builders name theirs `wc-<i>`, `psp`, `shopfloor` and `router`. Pass `prefix=` to a builder to host several systems in one environment:

```python
env = Environment(seed=1)
a = build_immediate_release_system(env=env, scenario=Scenario(n_servers=2), prefix="a.")
b = build_immediate_release_system(env=env, scenario=Scenario(n_servers=2), prefix="b.")
print([s.id for s in a.servers], [s.id for s in b.servers])  # ['a.wc-0', 'a.wc-1'] ['b.wc-0', 'b.wc-1']
```

Names must not contain `/` or a NUL character, and must not look like a generated id (`<kind>-<n>`, for example `agv-0`); duplicates raise. `env.entities` is the registry: `env.entities.get(id)` returns an entity, `env.entities.snapshot()` the current state of all live entities. A job retires from the live registry once it has finished and all completion callbacks ran; an order retires at a terminal status. Your own references (`shopfloor.jobs_done`) are unaffected.

## 3) Seeds and RNG streams

`Environment(seed=...)` takes an integer in `[0, 2**63)`; `None` draws a seed from `os.urandom` and `env.seed` returns it, so any run can be reproduced. Randomness comes from **named streams**: `env.rng(name)` returns a `random.Random` whose seed is derived from the environment seed and the name, so streams are independent and adding a new stream never changes the others.

```python
env = Environment(seed=1)
print(env.rng("demo").random())  # 0.2604417134493162
print(env.rng("demo") is env.rng("demo"))  # True, cached per name
```

The library never touches Python's global `random` module, and `Runner` no longer seeds it: user code that draws from the global generator is not reproducible across runs. Draw from `env.rng("my-stream")` instead.

Distributions (`Exponential`, `Erlang`, `Uniform`, ...) and routings are *descriptions*: components bind them to named streams (`<router>/interarrival`, `<router>/service/<sku>/<server>`, `<agv id>/load`, `<warehouse>/pick`, ...). Numbers are managed too. A plain callable is accepted anywhere a sampler is, but it is **opaque**: the library cannot reproduce its draws, so its owner goes to `env.opaque_sampler_owners` and the run manifest is marked incomplete. Use `env.bind(value, kind="scalar", stream=..., owner=...)` to resolve a number or distribution in your own components; `kind` is `"scalar"` (`() -> float`), `"routing"` (`() -> Sequence[Server]`) or `"contextual"` (`(*context) -> float`).

## 4) Preparation and activation

An environment is **prepared** until it is activated. Activation runs the registered initializers, captures the initial state and starts the semantic projection. `env.run()` activates on first use; call `env.activate()` yourself to inspect the activated system first, and use `env.on_activate(fn)` to register an initializer (a plain function that must not schedule events or advance time).

Components can be given work before activation. A transport request opened with `Coordinator.request` before activation is an open request like any other: the coordinator raises its trigger at time 0, and the first decision round, in the settle pass after the events of time 0, decides the requests in the order they were opened. The commands of a `Fleet` (`assign`, `send`, `charge`) are different: they need the vehicles' nodes, which the layout binds when it is prepared, so before activation they raise `LayoutNotReady`. Call `env.activate()` first when a script drives the fleet by hand.

```python
from simulatte.intralogistics import build_simple_system

env = Environment(seed=1)
system = build_simple_system(env)
request = system.transfer()  # a request for one pallet of the first product, from WH-A to WH-B
print(request.id, request.open, request.mission)  # request-0 True None
env.run(until=10.0)
print(request.open, request.mission.state.value)  # False loaded_travel
```

If you drive the simulation manually with `env.step()` instead of `env.run()`, call `env.activate()` first; `step()` does not activate.

## 5) Digest, fingerprint and manifest

The **semantic digest** is a BLAKE2b hash of the initial state and of every domain event (time, payload and deltas, without display-only fields such as labels). Two runs have the same digest exactly when they have the same trajectory, whatever else observes them, and across `PYTHONHASHSEED` values. Enable it with `env.enable_digest()` (before activation); a `TraceRecorder` enables it too.

`env.fingerprint()` returns the digest and the KPI scalars of every attached collector, namespaced by scope. The **manifest** records what is needed to reproduce a run: Simulatte version, Python and platform, dependencies, the RNG derivation, the seed (as a decimal string), the time unit and warm-up, the schema and hashes of the layout and, once a run finished, the stopping policy. Every environment has a layout (see the [layout guide](layout.md)); before activation the manifest reports it as `{"schema_version": "1.0", "status": "unresolved"}`. A manifest is **complete** when nothing in it is unavailable: pass a `Provenance` with hashes of your model, source, inputs and dependencies, and use no opaque sampler.

```python
from simulatte import Provenance

provenance = Provenance(model="sha256:...", source="sha256:...", inputs="sha256:...", dependencies="sha256:...")
env = Environment(seed=7, time_unit="minute", provenance=provenance)
env.enable_digest()
build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
env.run(until=200)

print(env.fingerprint().digest)  # hex string; equal for equal trajectories
print(env.manifest().complete)  # True
```

`run(until=<simpy.Event>)` makes the manifest incomplete, because the stop cannot be described by it. CPython and PyPy give the same digest for the same seeded run (float sums are exactly rounded), but the library only guarantees it for the tested workloads; the manifest records the interpreter so a mismatch can be explained.

## 6) Recording a trace

`TraceRecorder` writes a run to a trace file. Attach it before activation:

```python
from simulatte import Environment, TraceRecorder

env = Environment(seed=7)
build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
TraceRecorder(env, "run.simtrace", level="full")
env.run(until=200)
env.close()  # seals the last chunk and writes the footer
```

Using the environment as a context manager (`with Environment(...) as env:`) closes it for you. The recording level is either:

| Level | Records | Use |
|---|---|---|
| `"full"` (default) | header, initial state, every domain event in compressed chunks, separate observer records, KPI records, footer | replay, seeking, verification |
| `"kpi"` | header, initial state, KPI records, footer | cheap summaries; the trace cannot be verified |

KPI sample buffers publish within the same wall-clock latency limit, even when no more simulation events arrive. Samples emitted before activation wait until the initial-state record.

Events are grouped into chunks sealed at 10,000 events, 1 MiB, 1 second of wall-clock time or an optional simulated-time window (`ChunkLimits`). A writer thread compresses and writes them; if it falls behind, the simulation waits (the pending bytes are bounded), so memory stays flat. Recorder warnings go directly to log sinks, outside the event bus, so they cannot recursively trigger recording or consume simulation sequence numbers. Compare trajectories by digest, rather than by observer-dependent sequence numbers. The recorder never changes the trajectory: the digest is identical with or without it. Several `env.run()` calls continue the same trace. The footer records how the run ended (`completed`, `cancelled` for a keyboard interrupt, `failed` if `run` raised).

## 7) Reading and verifying a trace

```python
from simulatte import Trace

trace = Trace.open("run.simtrace")
print(trace.level, trace.outcome, trace.truncated)  # full completed False
start, end = trace.cursor_range  # cursors are (t, seq) pairs
print(trace.manifest["seed"], trace.fingerprint.digest[:12])

state = trace.state_at((100.0, 10**9))  # entity states after all events at t <= 100
print(state["wc-0"]["queue"])

for event in trace.events(start, (1.0, 10**9)):  # events with start < (t, seq) <= end
    print(event.seq, event.type, event.t)
```

- `state_at(cursor)` returns `{entity id: state}` and seeks directly to the right chunk, so jumping around a long run is cheap. The activation cursor `(t, -1)` is the initial state.
- `events(start, end)` yields the domain events between two cursors.
- `observer_events()` yields the separate simulation observer history; `observer_events(prelude=True)` reads preparation observers. `inspect_events()` merges simulation domain and observer entries by `(t, seq)` without duplicating KPI observer entries.
- `kpi_series_display` exposes separate `interpolation` and `missing` rules. These are optional format 1.2 metadata; older traces use previous-sample display and gaps for missing samples.
- `kpi_declarations` maps `scope/name` to immutable metadata: unit, kind, description and observation settings. Older traces return an empty map.
- `kpis()` returns the scalars and `kpi_series()` the samples of the KPI records.
- `layout` is the resolved layout bundle that every trace written by this version carries in its initial state, for production-only models too. It is `None` only for traces of earlier versions, which have none; Studio draws those on a labelled fallback grid.
- `check()` validates the container (checksums, index, limits) and raises `TraceCorrupted` on damage.
- `verify()` recomputes the digest from the initial state and the events and compares it with the footer: `True`, `False`, or `"not_verifiable"` for `kpi` traces and traces without a footer.

A trace cut short by a crash still opens: the reader ignores the incomplete tail and shows every committed chunk. `trace.outcome` is `None` because no footer was written, which is how to recognise an unfinished run. `trace.truncated` may be `True`: it is only set when the last record was cut mid-write, so a run that died between records, or that never called `close()`, opens with `truncated` False. Damage in the middle of the file raises `TraceCorrupted`. `ReaderLimits` bounds record, chunk, nesting and collection sizes, so a hostile file cannot exhaust memory.

The format is a documented container (MessagePack records with CRC32 checksums and zlib-compressed chunks), and the repository ships a TypeScript reader, `@simulatte/trace` in `studio/`, that replays the same states in the browser.

## 8) KPIs and collectors

A **collector** subscribes to the bus, keeps its own state and exposes results as attributes. Each is bound to an owner entity (a shop floor, a server or a fleet) and sees only that owner's events, so two systems in one environment never mix results. Scalars and samples are keyed `"<scope id>/<kpi name>"`.

The built-in collectors are `EMACollector` (attached by default to every `ShopFloor` as `shopfloor.metrics`), `ShopFloorTimeSeries`, `CurrentWorkloadCollector`, `ServerTimeSeries` and `ShopFloorKPIs` in `simulatte.collectors`, and `FleetTimeSeries`, `FleetKPIs` and `TrafficKPIs` in `simulatte.intralogistics`; a fleet attaches none by default. `env.collectors` lists the attached ones. Every production `build_*_system` accepts `default_metrics=False`.

Window-aware KPIs honour the warm-up: set it before activation with `env.configure_kpis(warmup=...)`. Job KPIs average the jobs completed after the warm-up; time-weighted KPIs (utilization, jobs in the system) integrate from the start of the window and are clipped at its end.

```python
from simulatte.collectors import ShopFloorKPIs

env = Environment(seed=7)
env.configure_kpis(warmup=50.0)
system = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
kpis = ShopFloorKPIs(system.shop_floor).attach(env)
env.run(until=200)

print(kpis.scalars()["shopfloor/throughput"])
print(env.fingerprint().kpis)  # all scalars of all collectors
```

Write your own by subclassing `Collector` and declaring the KPIs it produces. `observe` feeds a scalar aggregate (mean, sum, count, min, max); `sample` emits a point of a `series` KPI as a `kpi.sample` event, which a trace records:

```python
from typing import ClassVar

from simulatte import Collector, KPI
from simulatte.shopfloor import JobFinished


class MaxLateness(Collector):
    kpis: ClassVar = (KPI("max_lateness", unit="time", aggregation="max", description="Largest lateness"),)
    subscribes: ClassVar = (JobFinished,)
    scope_field: ClassVar = "shopfloor"  # only the owner's events

    def on_event(self, event) -> None:
        self.observe("max_lateness", event.lateness)


env = Environment(seed=7)
system = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
MaxLateness(system.shop_floor).attach(env)
env.run(until=200)
print(env.fingerprint().kpis)  # {'shopfloor/max_lateness': ...}
```

Note that "tardy" is not the same thing in every collector. `EMACollector.ema_tardy_jobs` counts jobs that finish late *outside* the due-date window of 7 time units around the due date (jobs inside the window are counted separately), whereas `ShopFloorKPIs` `tardy_fraction` counts every job with positive lateness.

## 9) Logging sinks

`env.info(...)`, `env.warning(...)` and friends emit `log` events; **sinks** write them out. The default sinks (stderr or `log_file`, an in-memory history, and an optional SQLite database) are configured through the `log_*` arguments of `Environment`, and `simulatte.logsinks` provides `TextSink`, `JsonSink`, `SQLiteSink` and `HistorySink` to attach more. At `DEBUG` the sinks also render domain events, which makes every emitting site build its event, so a debug run is slower. `Environment(debug=True)` requires the `extra` values of log calls to be wire values (numbers, strings, booleans, `None`, lists and string-keyed maps) and records an immutable copy of them (lists become tuples). See the [Logging tutorial](../tutorials/logging.md) for the details.

Log calls below every attached sink's level are skipped without constructing an event or consuming a sequence number. An explicit bus subscription to log events (or `"**"`) still receives every level. Python evaluates arguments before the call, so guard expensive message construction with `env.bus.wants_log(10)` for DEBUG.

`env.close()` ends observation: subsequent emissions, including cancellation events from generator finalizers, are ignored. Close individual sinks when you only want to stop logging during a run. If environment setup fails, any sinks already opened are closed.

## 10) Debug mode

`Environment(debug=True)` validates every emitted event against the catalog (payload types, nullability, the fields its deltas may touch) and against the state schemas of the entities, rejects mutable containers (lists, dicts, sets) anywhere in payloads and deltas, since event contents must be immutable (tuples and `FrozenMap`), rejects subscribers that schedule events or draw random numbers, and refuses to bind two different values to one RNG stream. It is slower and meant for tests and model development; it never changes results.


Series KPIs may declare `interpolation="previous"`, `"linear"` or `"none"`, and
`missing="gap"` or `"hold"`. Defaults are `previous` and `gap`. These settings only
control display: original samples and estimands remain unchanged. Exact-event
inspection cannot use future samples. Continuous linear playback may use the
next sample and labels that value as interpolated. Missing means a non-finite
sample; hold substitutes the most recent finite value, when one exists.

Format 1.2 keeps the existing eleven-field KPI declaration unchanged and stores
these display rules separately. Its observer records also remain separate from
domain replay and digest verification. Readers continue to accept format 1.0 and
1.1; older readers can ignore the optional additions.

A development preview of Studio is available from the repository; see
[Studio development](../development/studio.md). The packaged viewer command and
video export are still in development.
