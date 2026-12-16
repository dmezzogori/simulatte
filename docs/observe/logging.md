# Logging

This page shows how to write log messages from a model, choose where they go, and query them after a run. A log
message is stamped with the simulation time and goes to the sinks of its environment: the terminal or a file,
an in-memory history, and optionally an SQLite database.

You should know the `Environment` from the [quickstart](../introduction/quickstart.md). To follow what the
built-in components do, subscribe to their [events](events-and-kpis.md) instead: they report through events, not
through log messages.

## Write a message

The environment has one method per level. `component` names the part of the model that speaks, and any other
keyword argument is kept with the record as `extra`:

```python
env.debug("Job picked", component="Inspection", job="job-12")
env.info("Checkpoint", component="Main", jobs_done=41)
env.warning("Long queue", component="Watch", server="wc-1", waiting=8)
env.error("No route", component="Dispatch")
```

By default the messages go to the terminal, on standard error, with the simulation time first:

```text
0.0d 00:01:15.00 | WARNING  | Watch        | Long queue
```

In a component of your own, log through its environment in the same way, for example
`self.env.info(..., component=type(self).__name__)`.

## Choose the level

`Environment(log_level=...)` sets the lowest level its sinks keep: `"DEBUG"`, `"INFO"` (the default),
`"WARNING"` or `"ERROR"`. A message below the level of every sink costs almost nothing: no record is built.

Python still evaluates the arguments of the call. Guard a message that is expensive to build:

```python
if env.bus.wants_log(10):  # 10 is DEBUG, 20 INFO, 30 WARNING, 40 ERROR
    env.debug(describe_everything(), component="Main")
```

At `"DEBUG"` the terminal, file and database sinks also write every domain event as a record, with the first
part of its type as component:

```text
0.0d 00:00:0.00 | DEBUG    | job          | job.queued job='job-0' server='wc-0' priority=0.0 queue_length=1
```

This makes every component build its events, so a `DEBUG` run is slower.

## Write to a file

```python
env = Environment(log_file="simulation.log")                      # text lines
env = Environment(log_file="simulation.jsonl", log_format="json")  # one JSON object per line
```

The file is opened in append mode when the environment is created and closed by `env.close()`. Use the
environment in a `with` block to close it at the end:

```python
with Environment(log_file="run.log") as env:
    ...
```

A JSON line holds `sim_time`, `sim_time_formatted`, `wall_time`, `seq`, `kind`, `type`, `level`, `message`,
`component` and `extra`. A domain event written at `DEBUG` has `"kind": "domain"`, its event type as `type` and
its fields under `data`.

## Query the history

`env.log_history` keeps the latest records in memory, 1,000 unless you pass `log_history_size`. Each record has
`t`, `seq`, `level`, `message`, `component` and `extra`:

```python
errors = env.log_history.query(level="ERROR")
recent = env.log_history.query(component="Watch", since=100.0, until=200.0)
for record in env.log_history:
    print(record.t, record.message)
```

The traffic controller `ReservationController` and the mission executor report a few problems as log messages:
a stuck wait, an unresolved deadlock, a missing route. Read them with
`env.log_history.query(component="ReservationController")`.

## Query an SQLite database

With `log_db_path` the records also go to an SQLite file, in the table `events` with the columns `env_id`,
`seq`, `t`, `kind`, `type`, `level`, `component`, `message` and `data_json`. `env.log_db` reads it:

```python
env = Environment(log_db_path="runs.db")
# ... build and run ...
errors = env.log_db.query(level="ERROR", since=100.0, limit=50)
rows = env.log_db.execute_sql(
    "SELECT component, COUNT(*) AS n FROM events WHERE env_id = ? GROUP BY component",
    (env.log_db.env_id,),
)
env.close()
```

Several environments can share one file; `env_id` tells their rows apart. Query before `env.close()`, which
closes the connection.

## Filter by component and add sinks

Each sink has its own level and its own component filter. `env.sinks` lists the sinks of an environment:

```python
for sink in env.sinks:
    sink.disable_component("ReservationController")       # silence it everywhere
env.log_history.enable_component("ReservationController")  # and keep it in the history
```

To send records to more places, attach sinks of `simulatte.logsinks`. `env.close()` closes them too:

```python
from simulatte.logsinks import HistorySink, JsonSink, TextSink

errors = HistorySink(10_000, level="ERROR").attach(env)
TextSink("watch.log", components=["Watch"]).attach(env)
JsonSink("events.jsonl", level="DEBUG", exclude=["agv"]).attach(env)
```

## One log file per run

`Runner` gives each of its runs a file of its own when you pass `log_dir`:

```python
runner = Runner(builder=build, seeds=range(10), log_dir=Path("logs"), log_format="json", log_level="INFO")
```

The files are named `sim_0000_seed_0.log`, `sim_0001_seed_1.log` and so on.
[Multi-run experiments](../tutorials/multi-run-experiments.md) describes `Runner`.

## The complete program

A process checks the queues every 25 time units and warns about the long ones. The environment keeps warnings
and errors only, so the `info` call leaves no record:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.scenario import Scenario

env = Environment(seed=7, log_level="WARNING")
system = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))


def watch_queues(env, servers):
    while True:
        yield env.timeout(25)
        for server in servers:
            if len(server.queue) >= 8:
                env.warning("Long queue", component="Watch", server=server.id, waiting=len(server.queue))
        env.info("Checked the queues", component="Watch")


env.process(watch_queues(env, system.servers))
env.run(until=200)

warnings = env.log_history.query(component="Watch", level="WARNING")
print(f"{len(env.log_history)} records kept, {len(warnings)} warnings")
for record in warnings[:3]:
    print(f"t = {record.t:.0f}: {record.message} at {record.extra['server']}, {record.extra['waiting']} waiting")
```

```text
4 records kept, 4 warnings
t = 75: Long queue at wc-1, 8 waiting
t = 100: Long queue at wc-1, 11 waiting
t = 125: Long queue at wc-1, 8 waiting
```

The four warnings are also written to standard error as they happen. The other blocks of this page are excerpts
and have no **Run** button.

## See also

- [Events and KPIs](events-and-kpis.md): what the built-in components report, and how to listen to it.
- [Event catalogue](../reference/events.md): the fields of a `log` record and of every other event.
- [Troubleshooting](../guides/troubleshooting.md)
