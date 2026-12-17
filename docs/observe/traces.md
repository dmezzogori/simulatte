# Record and replay a trace

A trace is a file that holds a run: its initial state, every event with the state it changes, the KPIs and how
the run ended. This page shows how to record one, read it back in Python, move to any instant, check that the
file is sound, and open it in Studio.

You should have done the [quickstart](../introduction/quickstart.md), whose last steps record a first trace.
Recording needs only the core package.

## Record a run

Create a `TraceRecorder` on the environment before you build the model, and close the environment when the run
ends:

```python
from simulatte import Environment, TraceRecorder
from simulatte.builders import build_immediate_release_system
from simulatte.scenario import Scenario

with Environment(seed=7) as env:
    TraceRecorder(env, "run.simtrace")
    build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
    env.run(until=200)
```

The `with` block closes the environment, which completes the file. Without it, call `env.close()` yourself. A
recorder attached after the run has started raises `RuntimeError`.

The recorder observes and changes nothing: a run gives the same results with and without it. Several calls of
`env.run()` on one environment continue the same trace.

### Choose a level

`TraceRecorder(env, path, level=...)` takes one of two levels:

| Level | The file holds | Use it for |
|---|---|---|
| `"full"`, the default | the initial state, every domain event, log records, the KPIs | playback in Studio, seeking, verification |
| `"kpi"` | the initial state and the KPIs | small files when you only want the results; it cannot be played or verified |

Both levels record the scalars of every attached collector and the samples of their series.

## Read a trace

`Trace.open` reads a file back. [The complete program](#the-complete-program) at the end of this page records a
run and reads it.

A `Trace` gives you:

| Name | What it returns |
|---|---|
| `level` | `"full"` or `"kpi"` |
| `outcome` | how the run ended: `"completed"`, `"cancelled"` after a keyboard interrupt, `"failed"` if the run raised, or `None` for a file that was never closed |
| `manifest` | what the run was made of: seed, versions, warm-up and more; see [Reproducibility](reproducibility.md#the-run-manifest) |
| `fingerprint` | the digest of the run and its KPI scalars |
| `kpis()` | the KPI scalars, keyed `<owner id>/<KPI name>` |
| `kpi_series()` | the samples of each series KPI, as `(cursor, value)` pairs |
| `kpi_declarations` | the unit, description and other settings of each recorded KPI |
| `state_at(cursor)` | the state of every entity at an instant |
| `events(start, end)` | the domain events between two cursors |
| `observer_events()` | the log records and KPI samples, which are kept apart from the domain events |
| `layout` | the layout the run was drawn on |
| `cursor_range` | the first and the last cursor of the run |

### Move to an instant

A **cursor** is a pair `(t, seq)`: a time and the sequence number of an event. `state_at(cursor)` returns the
state after every event at or before the cursor, as a dictionary from entity id to that entity's fields. To get
the state at the end of time 100, use a sequence number larger than any event's:

```python
state = trace.state_at((100.0, 10**9))
print(state["wc-0"]["queue"])
```

`state_at` reads only the part of the file it needs, so jumping around a long run is cheap. The first cursor of
`cursor_range` gives the initial state.

`events(start, end)` yields the events after `start`, up to and including `end`. Each has `t`, `seq`, `type`
(the name of the [event type](../reference/events.md)), `payload` and `deltas`, the changes the event makes to
the state.

## Check a trace

Two methods answer two different questions:

- `check()` reads the whole file and raises `TraceCorrupted` if it is damaged.
- `verify()` replays the events from the initial state and compares the result with the digest that the recorder
  wrote at the end. It returns `True`, `False`, or `"not_verifiable"` for a `kpi` trace and for a file without
  an end.

A run that crashed still leaves a readable file. `Trace.open` shows everything written before the crash, and
`outcome` is `None` because the end was never written. Damage in the middle of a file raises `TraceCorrupted`.

When you read a file you do not trust, the reader bounds what it allocates. Pass
`Trace.open(path, limits=ReaderLimits(...))`, from `simulatte.trace`, to change the bounds.

!!! note "Recordings of an older version"
    `Trace.open` refuses a recording that holds entity kinds this version no longer has, and raises
    `TraceCorrupted` naming the kind. Studio still opens such a file and leaves those entities out.

## Open it in Studio

Studio plays a `full` trace in your browser. It needs the `studio` extra:

```bash
simulatte view run.simtrace
```

The [Studio quickstart](../studio/index.md) describes what you see, and
[Reading the map](../studio/reading-the-map.md) the map of a model with vehicles.

## The complete program

```python
from simulatte import Environment, Trace, TraceRecorder
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.scenario import Scenario

with Environment(seed=7) as env:
    env.configure_kpis(warmup=50)
    TraceRecorder(env, "run.simtrace")  # before the build, to record the whole run
    system = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
    ShopFloorKPIs(system.shop_floor).attach(env)
    env.run(until=200)

trace = Trace.open("run.simtrace")
print(f"level {trace.level}, outcome {trace.outcome}, verified {trace.verify()}")
print(f"seed {trace.manifest['seed']}, makespan {trace.kpis()['shopfloor/makespan']:.3f}")

state = trace.state_at((100.0, 10**9))  # after every event at t <= 100
server = state["wc-0"]
print(f"wc-0 at t = 100: serving {list(server['users'])}, {len(server['queue'])} waiting")

events = list(trace.events((99.0, 10**9), (100.0, 10**9)))
print(f"{len(events)} events in (99, 100], the first a {events[0].type} at t = {events[0].t:.2f}")
```

```text
level full, outcome completed, verified True
seed 7, makespan 13.026
wc-0 at t = 100: serving ['job-145'], 0 waiting
21 events in (99, 100], the first a server.work_credited at t = 99.03
```

The blocks of this page have no **Run** button, because Python in the browser cannot write a trace.

## See also

- [Events and KPIs](events-and-kpis.md): the collectors whose results a trace keeps.
- [Reproducibility](reproducibility.md): the digest that `verify()` compares.
- [Trace API](../api/events-and-traces.md): `TraceRecorder`, `Trace` and their options.
