# Quickstart

This tutorial builds a first model from an empty file: a job shop with stochastic arrivals and a release policy.
After it you can run a shop, read its KPIs, repeat the run over several seeds, record it and replay it in Studio.

You need Simulatte [installed](installation.md), with the `studio` extra for the last step, and some Python. Steps
1 to 3 also run in your browser: press **Run** on a block.

## 1. A shop with a release policy

Make an empty file, `shop.py`, and write:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_lumscor_system
from simulatte.scenario import Scenario

env = Environment(seed=42)
system = build_lumscor_system(
    env=env,
    scenario=Scenario(n_servers=6, target_utilization=0.90),
    check_timeout=10.0,
    wl_norm_level=5.0,
    allowance_factor=2,
)
env.run(until=5000)

print(f"jobs completed: {len(system.shop_floor.jobs_done)}")
print(f"jobs waiting in the pool: {len(system.psp)}")
for server in system.servers:
    print(f"{server.id}: utilization {server.utilization_rate:.1%}")
```

Run it with `python shop.py` (with uv, `uv run python shop.py`):

```text
jobs completed: 7647
jobs waiting in the pool: 0
wc-0: utilization 88.0%
wc-1: utilization 86.9%
wc-2: utilization 88.3%
wc-3: utilization 88.0%
wc-4: utilization 86.5%
wc-5: utilization 87.8%
```

The program has three parts:

- `Environment(seed=42)` is the simulation clock and the source of every random draw. The same seed gives the
  same run.
- `Scenario` describes the shop and its demand: here a job shop of six machines, with arrivals at random
  intervals whose rate loads the machines to 90 %. Each job visits a random sequence of machines and has a due
  date.
- `build_lumscor_system` builds that shop with a release policy. Arriving jobs wait in a pre-shop pool, and the
  policy, LUMS COR, releases a job to the shop floor only while the workload of the machines it visits stays
  under `wl_norm_level`. It checks the pool every `check_timeout` time units, and takes the jobs in the order
  of their planned release dates, which `allowance_factor` sets back from the due date for each machine a job
  visits.

The builder returns the parts of the system by name: `system.psp` (the pool), `system.servers`,
`system.shop_floor`, `system.router` (the arrival process) and `system.policy`.

Time has no unit in a production model. `until=5000` is 5,000 time units, and the processing times, the due
dates and `check_timeout` are in the same unit: read it as minutes or hours, as suits your shop. The
intralogistics and plant models count in seconds and metres.

`simulatte.builders` has one builder for each release policy, and `build_immediate_release_system` for a shop
with no pool. [Production control](../guides/production-planning.md) lists them.

## 2. KPIs

The counts above cover the whole run, the start with an empty shop included. A KPI collector measures over an
observation window that starts after a warm-up. Add the three marked lines and replace the prints:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_lumscor_system
from simulatte.collectors import ShopFloorKPIs  # new
from simulatte.scenario import Scenario

env = Environment(seed=42)
env.configure_kpis(warmup=500)  # new: the window starts at t = 500
system = build_lumscor_system(
    env=env,
    scenario=Scenario(n_servers=6, target_utilization=0.90),
    check_timeout=10.0,
    wl_norm_level=5.0,
    allowance_factor=2,
)
kpis = ShopFloorKPIs(system.shop_floor).attach(env)  # new: before the run
env.run(until=5000)

for name, value in kpis.scalars().items():
    print(f"{name}: {value:.3f}")
```

```text
shopfloor/makespan: 19.350
shopfloor/lateness: -18.218
shopfloor/tardiness: 1.497
shopfloor/tardy_fraction: 0.091
shopfloor/total_queue_time: 6.320
shopfloor/throughput: 1.537
shopfloor/utilization: 0.878
shopfloor/jobs_in_system: 14.974
```

Each KPI is named `<owner>/<name>`. `makespan` is the mean time from a job's creation to its completion,
`tardy_fraction` the share of jobs completed after their due date, and `utilization` the mean share of the
machines' capacity in use. The job KPIs count the jobs completed in the window.
[Events and KPIs](../observe/events-and-kpis.md) describes the collectors.

## 3. Several seeds

One seed is one sample. `Runner` repeats the run, each time in a fresh environment with its own seed. Move the
construction into a function that takes the environment, and replace the file with:

```python { .run }
from statistics import mean, stdev

from simulatte import Environment
from simulatte.builders import build_lumscor_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.runner import Runner
from simulatte.scenario import Scenario


def build(env: Environment) -> ShopFloorKPIs:
    env.configure_kpis(warmup=500)
    system = build_lumscor_system(
        env=env,
        scenario=Scenario(n_servers=6, target_utilization=0.90),
        check_timeout=10.0,
        wl_norm_level=5.0,
        allowance_factor=2,
    )
    return ShopFloorKPIs(system.shop_floor).attach(env)


seeds = [1, 2, 3, 4, 5]
runner = Runner(builder=build, seeds=seeds, extract_fn=lambda kpis: kpis.scalars(), progress=False)
results = runner.run(until=5000)

for seed, scalars in zip(seeds, results):
    print(f"seed {seed}: makespan {scalars['shopfloor/makespan']:.2f}, tardy {scalars['shopfloor/tardy_fraction']:.3f}")
for name in ("makespan", "tardy_fraction"):
    values = [scalars[f"shopfloor/{name}"] for scalars in results]
    print(f"{name}: mean {mean(values):.3f}, standard deviation {stdev(values):.3f}")
```

```text
seed 1: makespan 24.41, tardy 0.172
seed 2: makespan 23.38, tardy 0.147
seed 3: makespan 25.84, tardy 0.196
seed 4: makespan 38.80, tardy 0.350
seed 5: makespan 25.08, tardy 0.162
makespan: mean 27.499, standard deviation 6.380
tardy_fraction: mean 0.205, standard deviation 0.083
```

`Runner` calls `build` once per seed, runs each environment to `until`, and gives what `build` returned to
`extract_fn`. The result is a list in the order of the seeds.

The seeds differ a great deal, seed 4 most of all: a conclusion from one run of this shop would be weak.
[Many seeds with Runner](../tutorials/multi-run-experiments.md) runs the seeds in parallel, and
[Experiments and comparisons](../observe/experiments.md) reports confidence intervals over replications.

## 4. Record the run

A `TraceRecorder` writes every event of a run to a file, which you can replay later. Go back to the single run of
step 2 and replace the file with:

```python
from simulatte import Environment, Trace, TraceRecorder
from simulatte.builders import build_lumscor_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.scenario import Scenario

with Environment(seed=42) as env:
    env.configure_kpis(warmup=500)
    TraceRecorder(env, "shop.simtrace")  # before the build, to record the whole run
    system = build_lumscor_system(
        env=env,
        scenario=Scenario(n_servers=6, target_utilization=0.90),
        check_timeout=10.0,
        wl_norm_level=5.0,
        allowance_factor=2,
    )
    ShopFloorKPIs(system.shop_floor).attach(env)
    env.run(until=5000)

trace = Trace.open("shop.simtrace")
print(f"level {trace.level}, outcome {trace.outcome}, verified {trace.verify()}")
print(f"makespan: {trace.kpis()['shopfloor/makespan']:.3f}")
```

```text
level full, outcome completed, verified True
makespan: 19.350
```

The `with` block closes the environment, which completes the file. `Trace.open` reads it back: `verify()` replays
the events and checks that they give the recorded result, and `kpis()` returns the KPIs of step 2 without
running the model again.

This block has no **Run** button, because Python in the browser cannot write a trace.

## 5. Open it in Studio

Studio replays a trace in your browser. It needs the `studio` extra:

```bash
simulatte view shop.simtrace      # with uv: uv run simulatte view shop.simtrace
```

The command serves the viewer on your own machine and opens your browser. Ctrl-C stops it.

<!-- Figure: the trace of step 4 (seed 42, until 5000), recorded and opened with simulatte 0.19.0;
     `simulatte view shop.simtrace`, window 1440 x 860, timeline at t = 2,500. -->
![Studio showing the recorded shop at t = 2,500: the pool and the six machines as boxes with their queues, the events of the run below, the list of entities on the right and the timeline at the bottom](../assets/studio-quickstart-shop.png)

Drag the timeline or press **Play** to move through the run. The scene shows the pool and the six machines with
the jobs queued at each, and **Events** lists what happened. **Recorded KPIs** has the final KPIs of the run under
"Final recorded scalars". Select a machine or a job in the **Inspector** to see its state at the time of the
timeline.

## Where next

- **More on shops.** [Production control](../guides/production-planning.md) lists the release policies and
  dispatching rules, and its tutorials start from [Build a shop by hand](../tutorials/basic-manufacturing-system.md).
- **Moving pallets with vehicles.** The [intralogistics overview](../intralogistics/index.md) runs a first fleet
  of AGVs, and [its tutorial](../intralogistics/tutorial/network-and-buffers.md) builds a model with charging and
  traffic control step by step.
- **A whole warehouse.** The [plant warehouse overview](../plant/index.md) runs a complete plant, from
  production lines to trucks, and [its tutorial](../plant/tutorial.md) compares the policies that control it.
- **Measuring and watching a run.** [Events and KPIs](../observe/events-and-kpis.md) describes the collectors,
  and the [Studio quickstart](../studio/index.md) the viewer.
- **How the parts fit together.** [Concepts](concepts.md) explains the environment, events, traces, Studio and
  experiments.
