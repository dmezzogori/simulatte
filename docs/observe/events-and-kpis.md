# Events and KPIs

Every state change of a run is a typed event on the environment's event bus, and a KPI collector is a subscriber
of that bus that turns events into numbers. This page shows how to listen to events, attach the built-in
collectors, set the observation window, read scalars and series, and write a collector of your own.

You should have done the [quickstart](../introduction/quickstart.md). The examples use the small shop of its
first steps; every block runs in your browser with **Run**.

## Listen to events

Subscribe a function to one or more event classes before the run. It is called with each event, at the moment
the event is emitted:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.scenario import Scenario
from simulatte.shopfloor import JobFinished

env = Environment(seed=7)
finished = []
subscription = env.bus.subscribe(finished.append, (JobFinished,))
build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
env.run(until=200)
subscription.cancel()

first = finished[0]
print(f"{len(finished)} jobs finished")
print(f"first: {first.job} at t = {first.t:.2f}, makespan {first.makespan:.2f}")
```

```text
272 jobs finished
first: job-0 at t = 2.21, makespan 1.22
```

An event is a frozen dataclass. It has the simulation time `t`, the sequence number `seq` that orders the events
of one environment, and the fields of its type: for `JobFinished` the ids of the job and of the shop floor, the
makespan, the lateness and the total queue time. The [event catalogue](../reference/events.md) lists every type
with its fields.

There are two families of events:

- **Domain events** describe what happens in the model: a job joined a queue, an operation started, a vehicle
  changed state.
- **Observer events** are made for observers and are not part of what happened: `log` records and `kpi.sample`
  points.

`subscribe` takes a tuple of event classes, or one of two strings: `"*"` for every domain event and `"**"` for
every event. `subscription.cancel()` stops the deliveries.

!!! warning "A subscriber only observes"
    A subscriber must not emit domain events, schedule SimPy events or draw random numbers from the environment:
    attaching an observer never changes a run. Emitting a domain event from a subscriber raises an error, and so do
    the calls that change a model: creating a `ProductionJob`, `psp.add`, `psp.remove`, `psp.release`,
    `shopfloor.add`, a fleet's commands and `coordinator.request`. To act on an event, make the call from a callback of
    `env.at_settle`, as in
    [Commands after an event](../intralogistics/reference/fleet-and-missions.md#commands-after-an-event).
    `Environment(debug=True)` also refuses a subscriber that schedules an event or draws a random number.

## Attach a collector

A collector is bound to one owner, such as a shop floor, a server or a fleet, and sees only that owner's
events. Create it with its owner and attach it to the environment before the run:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.scenario import Scenario

env = Environment(seed=7)
env.configure_kpis(warmup=50)
system = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
kpis = ShopFloorKPIs(system.shop_floor).attach(env)
env.run(until=200)

for name, value in kpis.scalars().items():
    print(f"{name}: {value:.3f}")
```

```text
shopfloor/makespan: 13.026
shopfloor/lateness: -24.214
shopfloor/tardiness: 0.000
shopfloor/tardy_fraction: 0.000
shopfloor/total_queue_time: 11.033
shopfloor/throughput: 1.413
shopfloor/utilization: 0.931
shopfloor/jobs_in_system: 17.763
```

Each result is keyed `<owner id>/<KPI name>`, so two shops or two fleets in one environment never mix their
results. The built-in collectors are:

| Collector | Owner | Gives |
|---|---|---|
| `ShopFloorKPIs` | a shop floor | scalars over the observation window: makespan, lateness, tardiness, throughput, utilization, jobs in the system |
| `ShopFloorTimeSeries` | a shop floor | WIP, job count, throughput and lateness over time |
| `CurrentWorkloadCollector` | a shop floor | the remaining processing work over time |
| `ServerTimeSeries` | a server | queue length and utilization over time |
| `EMACollector` | a shop floor | exponential moving averages of the completed jobs |
| `FleetKPIs`, `TrafficKPIs` | a fleet | scalars of a fleet and of its traffic; see [fleet and traffic KPIs](../intralogistics/reference/kpis.md) |
| `FleetTimeSeries` | a fleet | utilization, open requests, missions and buffer fill over time |

The first five are in `simulatte.collectors`, the fleet's in `simulatte.intralogistics`. A plant warehouse
attaches its own with `Plant.attach_kpis()`; see [the plant's KPIs](../plant/reference/kpis.md).

Every shop floor attaches an `EMACollector` by itself, as `shop_floor.metrics`. Its averages are attributes,
such as `metrics.ema_makespan`; they include the warm-up and are not among the scalars. Pass
`default_metrics=False` to a builder of `simulatte.builders` to leave the collector out. A fleet attaches no
collector by itself. `env.collectors` lists the collectors of an environment.

!!! note "Two meanings of tardy"
    `ShopFloorKPIs` counts a job as tardy when its lateness is positive. `EMACollector.ema_tardy_jobs` counts
    only the jobs that finish more than 7 time units after their due date.

## Set the observation window

A run that starts with an empty shop is not representative at first. The observation window leaves that start
out: it begins at the warm-up and ends where the run stops.

```python
env.configure_kpis(warmup=50)  # before the run starts
```

| The run | The window |
|---|---|
| `env.run(until=200)` | from 50 up to, and not including, 200 |
| `env.run()`, until no event is left | from 50 to the time of the last event |

Inside the window the two kinds of KPI are measured differently. A KPI of jobs, such as `makespan`, is the mean
over the jobs completed in the window. A time-weighted KPI, such as `utilization`, is the mean of a signal over
the window's length, counted from the window's start to its end.

Simulatte does not choose the warm-up. The [experiments page](experiments.md#choose-a-warm-up) describes a plot
that helps.

## Read scalars and series

**Scalars** are the single numbers of a run. Read them from one collector with `scalars()`, as above, or from
all the collectors of the environment at once with `env.fingerprint().kpis`.

**Series** are values over time. The time-series collectors keep them as lists of `(time, value)` pairs:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorTimeSeries
from simulatte.scenario import Scenario

env = Environment(seed=7)
system = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
series = ShopFloorTimeSeries(system.shop_floor).attach(env)
env.run(until=200)

print(f"{len(series.job_count_ts)} points")
for t, jobs in series.job_count_ts[:3]:
    print(f"t = {t:.2f}: {jobs} jobs on the shop floor")
```

```text
554 points
t = 0.99: 1 jobs on the shop floor
t = 1.40: 2 jobs on the shop floor
t = 1.71: 3 jobs on the shop floor
```

The time-series collectors also plot their series, with methods such as `plot_wip()`, which need the `plot`
extra. Each plot is a figure of its own: in a loop that saves many of them, close each with
`matplotlib.pyplot.close()`. A recorded run keeps its scalars and its sampled series in the file: see
[Record and replay a trace](traces.md).

## Write a collector

Subclass `Collector`, declare the KPIs it produces and the events it listens to, and handle each event in
`on_event`. Two methods record results:

- `observe(name, value)` adds one observation to a scalar KPI. The KPI's `aggregation` says how observations
  become the scalar: `mean`, `sum`, `count`, `min` or `max`. Unless the KPI declares another `cohort`,
  observations made before the warm-up are left out.
- `sample(name, value)` emits one point of a series KPI as a `kpi.sample` event, which a trace records and
  Studio plots.

The complete program below measures the queue time of the jobs both ways:

```python { .run }
from typing import ClassVar

from simulatte import KPI, Collector, Environment
from simulatte.builders import build_immediate_release_system
from simulatte.events import KpiSample
from simulatte.scenario import Scenario
from simulatte.shopfloor import JobFinished


class QueueTime(Collector):
    kpis: ClassVar = (
        KPI("max_queue_time", unit="time", aggregation="max", description="Longest total queue time of a job"),
        KPI("queue_time", unit="time", kind=("series",), description="Total queue time of each finished job"),
    )
    subscribes: ClassVar = (JobFinished,)
    scope_field: ClassVar = "shopfloor"  # deliver only the events whose `shopfloor` is the owner

    def on_event(self, event: JobFinished) -> None:
        self.observe("max_queue_time", event.total_queue_time)
        self.sample("queue_time", event.total_queue_time)


env = Environment(seed=7)
env.configure_kpis(warmup=50)
system = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
queue_time = QueueTime(system.shop_floor).attach(env)
samples = []
env.bus.subscribe(samples.append, (KpiSample,))
env.run(until=200)

for name, value in env.fingerprint().kpis.items():
    print(f"{name}: {value:.3f}")
print(f"{len(samples)} samples of {samples[0].scope}/{samples[0].kpi}")
```

```text
shopfloor/max_queue_time: 29.630
272 samples of shopfloor/queue_time
```

`scope_field` names the field of the events that holds the owner's id. With it, a collector of one shop floor
does not receive the events of another. A collector is an observer, so the rule of subscribers holds for it
too: it reads the model and changes nothing.

[KPI declarations and the Collector class](kpi-reference.md) lists every setting of a declaration and every
method of the class, and shows a KPI that is a mean over time.

## See also

- [KPI declarations and the Collector class](kpi-reference.md): the reference for collectors of your own.
- [Event catalogue](../reference/events.md): every event type and its fields.
- [Record and replay a trace](traces.md): keep the events and KPIs of a run in a file.
- [Experiments and comparisons](experiments.md): KPIs over replications, with confidence intervals.
- [Writing components that emit events](emitting-events.md): event types of your own.
