# Logging

Goal: trace simulation events, debug behavior, and analyze what happened during a run.

`env.debug()`, `env.info()`, `env.warning()` and `env.error()` emit `log` events (class `LogEvent` in
`simulatte.events`) on the environment's event bus, stamped with the simulation time. Log sinks
(`simulatte.logsinks`) subscribe to them and write them out. Every `Environment` attaches default sinks:

- a text sink writing to stderr, or to `log_file`, in text or JSON format
- an in-memory history for post-run analysis (`env.log_history`)
- an SQLite database when `log_db_path` is given (`env.log_db`)

Each sink has its own level and component filters.

## 1) Basic usage

```python
from simulatte.environment import Environment

env = Environment(log_level="DEBUG")
env.run(until=100)

env.info("Simulation checkpoint", component="Main")
env.debug("Detailed info", component="Server", job_id="J1")
env.warning("Queue getting long", component="Router", queue_size=15)
env.error("Timeout exceeded", component="AGV")
```

Output (to stderr by default):

```
0.0d 00:01:40.00 | INFO     | Main         | Simulation checkpoint
0.0d 00:01:40.00 | DEBUG    | Server       | Detailed info
0.0d 00:01:40.00 | WARNING  | Router       | Queue getting long
0.0d 00:01:40.00 | ERROR    | AGV          | Timeout exceeded
```

## 2) Log levels

Each environment has its own level, applied to its default sinks; the default is `INFO`:

```python
quiet = Environment(log_level="WARNING")  # Only WARNING and ERROR
verbose = Environment(log_level="DEBUG")  # Everything, including every domain event
```

At `DEBUG` the text, JSON and SQLite sinks also write every domain event (see section 3) as a `DEBUG` record, with
the namespace of its type as component:

```
0.0d 00:00:0.00 | DEBUG    | job          | job.queued job='job-0' server='wc-0' priority=0.0 queue_length=1
```

This makes every emitting site build its event, so a `DEBUG` run is slower. At any other level, and for the
history, sinks listen to `log` events only and domain events are not built for them.

## 3) Built-in events and component logs

The production components (`Server`, `ShopFloor`, `PreShopPool`, `Router`) write no log messages. They emit typed
events on `env.bus`; subscribe before the run to collect them:

```python
from simulatte.environment import Environment
from simulatte.server import JobQueued
from simulatte.shopfloor import JobFinished

env = Environment()
seen = []
env.bus.subscribe(seen.append, (JobQueued, JobFinished))  # or "*" for every domain event

# ... build the system and run ...

for event in seen:
    print(event.t, event.type_name, event.job)
```

Each event has `t` (simulation time), `seq` (emission order) and `type_name`, plus the payload fields listed below.
Ids in payloads are entity ids: `job-0`, `job-1`, ... for jobs, and the `name=` given to a component or its generated
id. The builders name their entities `wc-0`, `wc-1`, ..., `shopfloor`, `router` and `psp`, each with the optional
`prefix=`.

The intralogistics components (fleets, the coordinator, AGVs, traffic controllers, buffers, charging stations and
parking areas) emit typed events as well. They keep a few warnings and errors as log messages: the travel executor
logs "No path from ..." under its host's name (`component="MissionExecutor"`), and `ReservationController` logs its
warnings (a stuck wait) and errors (an unresolved deadlock) under its own name. Query them from the in-memory history
after the run:

```python
# ... run ...

traffic_problems = env.log_history.query(component="ReservationController")
for e in traffic_problems:
    print(e.t, e.level, e.message)
```

### Catalog

#### Server

Classes in `simulatte.server`:

| Event type | Class | Payload |
| --- | --- | --- |
| `job.queued` | `JobQueued` | `job`, `server`, `priority`, `queue_length` (waiting requests when the job joins, itself included) |
| `job.granted` | `JobGranted` | `job`, `server` |
| `job.queue_left` | `JobQueueLeft` | `job`, `server`, `reason` (`cancelled`) |
| `job.released` | `JobReleased` | `job`, `server` |
| `server.queue_reordered` | `ServerQueueReordered` | `server` |
| `server.work_credited` | `ServerWorkCredited` | `server`, `job`, `processing_time` (emitted by `Server.process_job` after it adds the processing time to `worked_time`) |

#### ShopFloor

Classes in `simulatte.shopfloor`, in the order they occur for each job:

| Event type | Class | Payload |
| --- | --- | --- |
| `shopfloor.entered` | `ShopFloorEntered` | `job`, `shopfloor` |
| `operation.started` | `OperationStarted` | `job`, `server`, `op_index`, `processing_time`, `planned_end` (after the before-operation hooks and material delivery) |
| `operation.completed` | `OperationCompleted` | `job`, `server`, `op_index`, `processing_time` |
| `shopfloor.wip_updated` | `ShopFloorWipUpdated` | `shopfloor`, `changes` (server id to its new WIP) |
| `job.finished` | `JobFinished` | `job`, `shopfloor`, `makespan`, `lateness`, `total_queue_time` |

After `job.finished`, the metrics collector and the `on_job_finished` callbacks, the job is retired:
`entity.retired` (class `EntityRetired` in `simulatte.entities`) removes it from `env.entities.live()`.
`shop_floor.jobs_done` still holds it.

#### PreShopPool

Classes in `simulatte.psp`:

| Event type | Class | Payload |
| --- | --- | --- |
| `psp.entered` | `PspEntered` | `job`, `psp`, `position` |
| `psp.exited` | `PspExited` | `job`, `psp`, `reason` (`released`, `postponed` or `removed`) |

#### Release policies

Class in `simulatte.policies`. `ConWIP`, `ContinuousRelease`, `Draco`, `LumsCor`, `Slar` and `SlarLimit` emit a
decision event for each action they take on a job (Draco can emit two for one job, see below); it carries no state
change (the `psp.exited` and `shopfloor.entered` events that follow do):

| Event type | Class | Payload |
| --- | --- | --- |
| `policy.decision` | `PolicyDecision` | `policy` (the policy's class name), `job`, `action` (`release`, `postpone` or `force_pin`) |

A `postpone` is a release after a short delay: the job leaves the pool at once (`psp.exited` with reason `postponed`,
location `transit`) and enters the shop floor 0.001 time units later. Draco emits `force_pin` when it pins the winner
at the server's queue head, followed by `release` when the winner came from the pool.

#### Router

The router has no events of its own. A new job appears as `entity.created` (class `EntityCreated` in
`simulatte.entities`, with `kind == "job"`), followed in the same instant by `psp.entered` or `shopfloor.entered`.

#### The fleet layer and AGVs

Classes in `simulatte.intralogistics.events`. Everything is an event; a run that cannot continue ends with `run.failed`
(see the [events guide](../guides/events-and-traces.md#the-event-catalog)). Pallets, missions and requests are plain
objects, so what happens to one is these events and the recorded state of its vehicle and its holder.

| Event type | Class | Payload |
| --- | --- | --- |
| `fleet.agv_added` | `FleetAgvAdded` | `fleet`, `agv` (at fleet construction, per AGV) |
| `agv.state_changed` | `AgvStateChanged` | `agv`, `state`, `previous` (every `AGV.transition_to`; `previous` equals `state` when a mission re-enters its state after charging; also clears the AGV's `route` when the travel ended without an event of its own to clear it: a give-up and a travel that ends on its goal with a one-node route) |
| `agv.placed` | `AgvPlaced` | `agv`, `node`, `previous` (created at a bound node, or `current_node` assigned directly; the heading becomes unknown) |
| `agv.routed` | `AgvRouted` | `agv`, `origin`, `destination`, `nodes`, `cost` (in the router's unit), `reason` (`travel`, `blocked`, `deadlock`, `step_aside`, or the purpose of a move without a pallet: `rest`, `make_way`, `charging`); sets the AGV's `route` to `{nodes, destination, reason}` |
| `agv.move_started` | `AgvMoveStarted` | `agv`, `from_node`, `to_node`, `t_end`, `motion` (the motion description; `piecewise` for a vehicle with kinematic limits), `loaded` |
| `agv.move_ended` | `AgvMoveEnded` | `agv`, `node`, `battery` (null without a battery; also sets the AGV's `heading`, and clears its `route` at the route's last node; an interrupted stalled segment ends at its departure node) |
| `agv.move_interrupted` | `AgvMoveInterrupted` | `agv`, `node` (the node where the interrupted AGV came to rest), `reason`; clears the AGV's `route` |
| `agv.battery_changed` | `AgvBatteryChanged` | `agv`, `battery` (recharge, idle power accounted outside a move, or the drain of a service phase) |
| `pallet.created` | `PalletCreated` | `pallet`, `sku`, `holder`, `position`, `tags` |
| `pallet.moved` | `PalletMoved` | `pallet`, `source`, `target` (each a position id or a vehicle id; emitted at the end of a service) |
| `pallet.removed` | `PalletRemoved` | `pallet`, `holder`, `position` |
| `position.reserved` | `PositionReserved` | `holder`, `position`, `mission`, `exit` (false: for the pallet the mission brings; true: for the pallet it will take away) |
| `position.released` | `PositionReleased` | `holder`, `position`, `mission`, `exit`, `reason` (`arrived`, `departed`, `revoked` or `replaced`) |
| `mission.confirmed` | `MissionConfirmed` | `mission`, `agv`, `pallet`, `origin`, `destination`, `after`; appends the mission to the vehicle's `queue` |
| `mission.started` | `MissionStarted` | `mission`, `agv`; the mission leaves the `queue` and becomes the vehicle's `mission` |
| `mission.state_changed` | `MissionStateChanged` | `mission`, `agv`, `state`, `previous`, `reason` (`started`, `arrived`, `picked_up`, `dropped_off`, `left` or `gave_up`); sets the vehicle's `mission` |
| `mission.revoked` | `MissionRevoked` | `mission`, `agv`; removes the mission from the `queue`. No `mission.state_changed` accompanies it |
| `mission.concluded` | `MissionConcluded` | `mission`, `agv`; the vehicle's `mission` becomes null |
| `service.started` | `ServiceStarted` | `holder`, `position`, `agv`, `mission`, `operation` (`pick_up` or `drop_off`); only for a service with a phase or a lock; sets a rack's `serving` entry or a truck's `inside` |
| `service.phase` | `ServicePhase` | `holder`, `position`, `agv`, `mission`, `phase` (the holder's phase, or `base`), `duration`, `distance`; only for a positive duration |
| `service.ended` | `ServiceEnded` | `holder`, `position`, `agv`, `mission`, `operation`; after the last phase, before the lock is released; clears a rack's `serving` entry or a truck's `inside` |
| `truck.arrived` | `TruckArrived` | `truck`, `dock`; a `Truck` made at an empty dock, after `entity.created`; sets the dock's `truck` |
| `truck.departed` | `TruckDeparted` | `truck`, `dock`, `pallets` (their ids in position order, each already removed by a `pallet.removed`); clears the dock's `truck`; `entity.retired` follows |
| `request.opened` | `RequestOpened` | `request`, `pallet`, `destination`; appends it to the coordinator's `requests` |
| `request.closed` | `RequestClosed` | `request`, `mission` (null when cancelled), `reason` (`assigned` or `cancelled`); removes it from `requests` |
| `decision.applied` | `DecisionApplied` | `coordinator`, `slot` (`charging`, `dispatch`, `rest`, or a joint controller's own name), `decision` (`assign`, `revoke`, `replace_pallet`, `send`, `charge`, `stay`), `subjects` (the ids it concerns); no delta |

A `Wait` of a slot is not a decision and emits nothing.

#### Traffic, charging stations and parking areas

Classes in `simulatte.intralogistics.events`:

| Event type | Class | Payload |
| --- | --- | --- |
| `traffic.reserved` | `TrafficReserved` | `agv`, `resources` (entity ids); one event per grant or placement, with the deltas of every resource |
| `traffic.released` | `TrafficReleased` | `agv`, `resources` (entity ids); one event per release |
| `traffic.wait_started` | `TrafficWaitStarted` | `agv`, `node` (the next node the AGV means to enter), `resources` (still needed), `blockers` (AGV ids), `reason` (`occupied`); sets the AGV's `wait` to `{since, node, resources, blockers}` and adds one to `waits` of its fleet |
| `traffic.wait_ended` | `TrafficWaitEnded` | `agv`, `node`, `reason` (`granted`, `rerouted`, `stepped_aside`, `gave_up` or `interrupted`); sets the AGV's `wait` to null |
| `traffic.wait_stuck` | `TrafficWaitStuck` | `agv`, `blockers` (AGV id to disposition: `IDLE`, `WAITING` or `STALLED`); once per wait; adds one to `stuck_waits` of the AGV's fleet |
| `traffic.deadlock` | `TrafficDeadlock` | `agvs` (sorted ids), `victim` (id or null), `action` (`reroute`, `step_aside`, `give_up` or `unresolved`, after which the run fails with `run.failed`); adds one to `deadlocks` of each fleet with an AGV in the set, once per fleet |
| `charging.reserved` | `ChargingReserved` | `station`, `agv`, `from_queue` (a place was reserved for the vehicle at the decision of a charge, or, with `from_queue`, for the oldest request when a place was freed) |
| `charging.requested` | `ChargingRequested` | `station`, `agv` (no place was available: the request joins the station's first-in-first-out queue and reserves nothing) |
| `charging.started` | `ChargingStarted` | `station`, `agv` (the AGV arrived on its reserved place) |
| `charging.ended` | `ChargingEnded` | `station`, `agv` (the charge at a place ended; no delta and no place freed: the vehicle keeps its place until `charging.left`) |
| `charging.left` | `ChargingLeft` | `station`, `agv` (the place is free: the vehicle left the station's node) |
| `parking.reserved` | `ParkingReserved` | `area`, `agv` (a place was reserved at the decision of a move to the area) |
| `parking.entered` | `ParkingEntered` | `area`, `agv` (the vehicle arrived on its reserved place, or was recorded on it before activation) |
| `parking.left` | `ParkingLeft` | `area`, `agv` (the place is free: the vehicle left the area's node) |
| `parking.released` | `ParkingReleased` | `area`, `agv`, `reason` (`preempted`: a mission or a charge interrupted the move; `stopped`: the move ended elsewhere) |

The `traffic.*` events come from a `ReservationController`, whose resources are `node` entities (their
`reserved_by`), `segment` entities (`forward` and `backward`) and `zone` entities for zones and corridors
(`reserved_by`, `orientation`). With the default `FreeFlowController` several AGVs share a node, no `segment` or
`zone` entity exists and no traffic event occurs. A pending claim of a moving AGV is not a wait and emits nothing.
A move to a parking area reserves a place at the decision (`parking.reserved`), takes it on arrival and frees it when the
vehicle departs, under both controllers.

#### MaterialCoordinator

`MaterialCoordinator` is a protocol used by `ShopFloor`; it emits no built-in event family, and a custom implementation may emit its own events under a documented component name.

## 4) Log to file

```python
env = Environment(log_file="simulation.log")
env.info("This goes to the file")
env.close()
```

The file is opened once, in append mode, when the environment is created, and closed by `env.close()`.

## 5) JSON format

For structured logging (useful for log aggregation tools):

```python
env = Environment(log_file="simulation.json", log_format="json")
env.info("Job completed", component="Server", job_id="J1", duration=5.2)
```

Output:

```json
{"sim_time": 0, "sim_time_formatted": "0.0d 00:00:0.00", "wall_time": "2025-12-25T12:00:00+00:00", "seq": 0, "kind": "log", "type": "log", "level": "INFO", "message": "Job completed", "component": "Server", "extra": {"job_id": "J1", "duration": 5.2}}
```

A domain event written at `DEBUG` has `"kind": "domain"`, its event type as `type`, the namespace of the type as
`component`, and its payload as `data`.

## 6) Query log history

`env.log_history` keeps the most recent log events (default: 1000 entries). Each one is a `LogEvent` with `t`
(simulation time), `seq`, `level`, `message`, `component` and `extra`:

```python
env = Environment(log_history_size=500)

# ... run simulation ...

# Get all ERROR events
errors = env.log_history.query(level="ERROR")

# Get Server events between t=100 and t=200
server_events = env.log_history.query(
    component="Server",
    since=100.0,
    until=200.0,
)

# Iterate all events
for event in env.log_history:
    print(f"{event.t}: {event.message}")
```

## 7) Query the SQLite log

With `log_db_path`, log events are also stored in an SQLite database, in the `events` table with the columns
`env_id, seq, t, kind, type, level, component, message, data_json`. `env.log_db` is the SQLite sink:

```python
env = Environment(log_db_path="runs.db")

# ... run simulation ...

errors = env.log_db.query(level="ERROR", since=100.0, limit=50)  # LogEvent objects of this environment
rows = env.log_db.execute_sql(
    "SELECT component, COUNT(*) AS n FROM events WHERE env_id = ? GROUP BY component",
    (env.log_db.env_id,),
)
env.close()
```

Several environments can share one database file; `env_id` tells their rows apart. `query()` returns the `log`
records only; at `DEBUG` the domain events are stored as rows with `kind = 'domain'` and their payload in
`data_json`. Query before `env.close()`: closing the environment closes the connection.

## 8) Component filtering and custom sinks

Component filters belong to each sink. `env.sinks` lists the sinks attached to the environment:

```python
for sink in env.sinks:
    sink.disable_component("ReservationController")  # Silence the traffic controller's warnings and errors
env.log_history.enable_component("ReservationController")  # Re-enable it in the history only
```

More sinks attach with `attach(env)`; `env.close()` closes them too:

```python
from simulatte.logsinks import HistorySink, JsonSink, TextSink

errors = HistorySink(10_000, level="ERROR").attach(env)
TextSink("traffic.log", components=["ReservationController"]).attach(env)
JsonSink("trace.jsonl", level="DEBUG", exclude=["agv"]).attach(env)  # log events and domain events, without AGVs
```

## 9) Per-simulation logs with Runner

When running parallel experiments, each simulation can write to its own log file:

```python
from pathlib import Path

from simulatte.builders import build_immediate_release_system
from simulatte.runner import Runner


def builder(*, env):
    env.info("Simulation starting", component="Main")
    return build_immediate_release_system(env=env)


def extract(system):
    _psp, servers, shopfloor, _router, _policy = system
    avg_util = sum(s.utilization_rate for s in servers) / len(servers)
    return {"jobs_done": len(shopfloor.jobs_done), "avg_utilization": avg_util}


if __name__ == "__main__":
    runner = Runner(
        builder=builder,
        seeds=range(10),
        parallel=True,
        extract_fn=extract,
        log_dir=Path("logs"),  # Each run gets its own file
        log_format="json",  # Optional: use JSON format
        log_level="INFO",  # Optional: the level of every run's environment
        # progress=None (default) auto-enables tqdm on TTY; set False to disable
    )

    results = runner.run(until=1000)
    print(results)
    # Creates: logs/sim_0000_seed_0.log, logs/sim_0001_seed_1.log, ...
```

## 10) Context manager

For explicit resource cleanup:

```python
with Environment(log_file="run.log") as env:
    # ... run simulation ...
    pass
# The log file and the other sinks are closed
```

## 11) Logging inside components

Add logging to your custom components:

```python
from simulatte.server import Server


class MyServer(Server):
    def process_job(self, job, processing_time):
        self.env.debug(
            f"Processing {job.sku}",
            component=self.__class__.__name__,
            job_id=job.id,
            processing_time=processing_time,
        )
        yield from super().process_job(job, processing_time)
        self.env.info(
            f"Completed {job.sku}",
            component=self.__class__.__name__,
            job_id=job.id,
            processing_time=processing_time,
        )
```

The keyword arguments become the `extra` of the record. With `Environment(debug=True)` they must be wire values
(numbers, strings, booleans, `None`, lists and string-keyed maps); anything else raises, so a log call cannot put
an arbitrary object into a trace or a digest.

## Next

- [Events, traces and KPIs](../guides/events-and-traces.md)
- [Troubleshooting](../guides/troubleshooting.md)
