# KPI declarations and the Collector class

This page is the reference for writing a KPI collector: every setting of a `KPI` declaration, the class
attributes and methods of `Collector`, the observation window, and `TimeWeighted` for means over time. Use it
once you have written a first collector and need a setting it did not use.

[Write a collector](events-and-kpis.md#write-a-collector) is the introduction, with a first program. The
signatures are in the [API reference](../api/kpis-and-collectors.md).

## KPI declarations

A collector lists its KPIs in the class attribute `kpis`, a tuple of `KPI`. `name` is the first argument; the
others are given by keyword.

| Setting | Default | Meaning |
|---|---|---|
| `name` | required | the name of the KPI, unique in its collector, without `/`; the result is keyed `<owner id>/<name>` |
| `unit` | required | the unit of the value, as text: `"time"`, `"jobs"`, `"fraction"` |
| `kind` | `("scalar",)` | `("scalar",)` for one number per run, `("series",)` for points over time, or both |
| `cohort` | `"completed_in_window"` | which observations `observe` keeps, see [Cohorts](#cohorts) |
| `aggregation` | `"mean"` | how the kept observations become the scalar: `"mean"`, `"sum"`, `"count"`, `"min"` or `"max"`; any other text names a scalar that the collector computes itself |
| `empty` | `None` | the scalar of a KPI with no observation; `None` leaves the KPI out of the results |
| `description` | `""` | a sentence that says what the KPI measures |
| `interpolation` | `"previous"` | how Studio draws a series between two samples: `"previous"` holds the last value, `"linear"` joins the points, `"none"` draws points only |
| `missing` | `"gap"` | how Studio draws a sample that is not a finite number: `"gap"` breaks the line, `"hold"` keeps the last finite value |
| `observation` | `"job"` | what one observation is, as text: `"job"`, `"operation"`, `"time_weighted"` |
| `clip` | `"none"` | `"window"` says that intervals crossing the edges of the window are cut at them |
| `censoring` | `"exclude"` | whether what is still in the system when the run ends is left out, `"exclude"`, or counted, `"include"` |
| `ema_reset` | `False` | whether an exponential moving average starts again at the warm-up |

The settings from `kind` to `empty` change what the collector computes. `interpolation` and `missing` change
how a series is drawn, not its values. The last four describe the measure and compute nothing: write them so
that they say what your collector does. A trace records every declaration, and
[`Trace.kpi_declarations`](traces.md#read-a-trace) returns them.

A declaration with an unknown `kind`, `cohort`, `clip`, `censoring`, `interpolation` or `missing`, or a name
with a `/`, raises `ValueError` when it is created.

### Cohorts

The cohort decides which calls of `observe` count, by the time at which they are made:

| `cohort` | `observe` keeps the observation when |
|---|---|
| `"completed_in_window"` | it is made at or after the warm-up |
| `"arrived_in_window"` | the time you pass as `arrived=` is at or after the warm-up |
| `"all"` | always |

With `"arrived_in_window"`, `observe` needs `arrived=` and raises `ValueError` without it.

## The Collector class

A collector is created with its owner, an entity of the environment, and attached with `attach(env)` before the
run. A subclass sets three class attributes:

| Attribute | Default | Meaning |
|---|---|---|
| `kpis` | `()` | the declarations |
| `subscribes` | `()` | the event classes given to `on_event`; `"*"` for every domain event, `"**"` for every event |
| `scope_field` | `None` | the field of an event that holds the owner's id; events of another owner are not delivered |

With `scope_field` set, an event that does not have the field is delivered, and the collector decides itself
whether it concerns its owner.

The methods you override:

| Method | Called | Does |
|---|---|---|
| `on_event(event)` | for each subscribed event | records observations and samples |
| `on_activate()` | once, when the run starts and the warm-up can no longer change | builds what depends on the window, such as a `TimeWeighted` |
| `scalar_values()` | when the scalars are read | returns the scalars the collector computes itself, by KPI name; `None` for one without a value |

The methods you call:

| Member | Does |
|---|---|
| `observe(name, value, arrived=None)` | adds one observation to a scalar KPI whose aggregation is one of the five; ignored outside the cohort |
| `sample(name, value)` | emits one point of a series KPI as a [`kpi.sample`](../reference/events.md#observer-events) event, when something listens |
| `scalars()` | the results, keyed `<owner id>/<name>`, in the order of the declarations |
| `window` | the observation window as of now: `start`, `end`, `length` |
| `scope`, `env` | the owner and the environment |

A value of `scalar_values` replaces the aggregation of `observe` for the same KPI. `observe` on a KPI that is
not a declared scalar, `sample` on one that is not a declared series, and a name in `scalar_values` that is not
declared raise `ValueError`.

`attach` returns the collector. It raises `ValueError` when the owner is not an entity of the environment, when
two declarations share a name, or when another collector of the environment already produces a KPI with the
same key; and `RuntimeError` when the collector is already attached.

A collector is an observer. It reads the model and never changes it, schedules an event or draws a random
number: see [A subscriber only observes](events-and-kpis.md#listen-to-events).

## The observation window

`env.configure_kpis(warmup=t)` sets the start of the window and must be called before the run starts.
`collector.window`, or `simulatte.kpi.observation_window(env)`, returns the window as of now:

| The run | `start` | `end` | The end is |
|---|---|---|---|
| stopped by `env.run(until=h)` | the warm-up | `h` | not included |
| ended with no event left, or still going | the warm-up | the current time | included |
| ended before the warm-up | the warm-up | the warm-up | an empty window |

## Means over time

A KPI such as a mean queue length weighs each value by the time it lasted. `TimeWeighted(start, value)`, in
`simulatte.kpi`, accumulates such a signal from `start` on:

- `update(t, value)` says that the signal takes `value` from time `t`. Updates before `start` only set the value
  the signal has when the window opens.
- `mean(window.start, window.end)` returns the mean over the window, or `None` for an empty window.

Create it in `on_activate`, with `self.window.start`, and return its mean from `scalar_values`. The program
below measures the mean number of jobs waiting at each machine, and counts the jobs that joined its queue:

```python { .run }
from collections.abc import Mapping
from typing import ClassVar

from simulatte import KPI, Collector, Environment
from simulatte.builders import build_immediate_release_system
from simulatte.kpi import TimeWeighted
from simulatte.scenario import Scenario
from simulatte.server import JobGranted, JobQueued, JobQueueLeft


class QueueLength(Collector):
    kpis: ClassVar = (
        KPI(
            "queue_length",
            unit="jobs",
            observation="time_weighted",
            cohort="all",
            aggregation="time_weighted_mean",
            clip="window",
            description="Mean number of jobs waiting at the server",
        ),
        KPI("arrivals", unit="jobs", aggregation="count", empty=0.0, description="Jobs that joined the queue"),
    )
    subscribes: ClassVar = (JobQueued, JobGranted, JobQueueLeft)
    scope_field: ClassVar = "server"

    def on_activate(self) -> None:
        # The warm-up is fixed now: start the accumulator at the left edge of the window.
        self._waiting = TimeWeighted(self.window.start, len(self.scope.queue))

    def on_event(self, event) -> None:
        self._waiting.update(event.t, len(self.scope.queue))
        if isinstance(event, JobQueued):
            self.observe("arrivals", 1)

    def scalar_values(self) -> Mapping[str, float | None]:
        window = self.window
        return {"queue_length": self._waiting.mean(window.start, window.end)}


env = Environment(seed=7)
env.configure_kpis(warmup=50)
system = build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
collectors = [QueueLength(server).attach(env) for server in system.servers]
env.run(until=200)

for collector in collectors:
    for name, value in collector.scalars().items():
        print(f"{name}: {value:.3f}")
```

```text
wc-0/queue_length: 4.882
wc-0/arrivals: 148.000
wc-1/queue_length: 7.683
wc-1/arrivals: 139.000
wc-2/queue_length: 2.405
wc-2/arrivals: 135.000
```

`arrivals` is aggregated by `observe`: its cohort is the default, so the jobs that joined before time 50 are
not counted, and `empty=0.0` makes a machine with no arrival report 0 and not leave the KPI out.
`queue_length` is computed by the collector, so its `aggregation` is a name of your own.

## See also

- [Events and KPIs](events-and-kpis.md): the built-in collectors and a first collector of your own.
- [Event catalogue](../reference/events.md): the events a collector can subscribe to, with their fields.
- [Production control reference](../production/reference.md#collectors): what each collector of a shop measures.
