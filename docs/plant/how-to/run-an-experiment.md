# Run a plant experiment

This page runs a plant in several configurations over several replications, from an experiment file and from
Python, and reads the results, failed replications included. After it you can set up a study of a plant of your
own.

You should have done the [tutorial](../tutorial.md), whose last step runs a first experiment, and have
[uv](https://docs.astral.sh/uv/) installed. [Experiments and comparisons](../../observe/experiments.md) describes
experiments in general: the statistics, resuming and replays.
[Experiment files and results](../../observe/experiment-reference.md) is the reference for the file and the
report.

## Steps

The study compares three battery capacities on the small reference plant, `sr01_config()`. It is a project of
five files in one directory.

### 1. Make a project

```bash
uv init --bare plantstudy
cd plantstudy
uv add simulatte
```

### 2. Write the configuration to a file

The plant's configuration is an input file of the experiment, so that a run records exactly which plant it
ran. Write and run `make_config.py`:

```python
# file: make_config.py
from simulatte.intralogistics.plant import Dist, sr01_config

config = sr01_config().with_overrides(
    {
        "demand.order_interarrival_time": Dist.uniform(200, 1200),
        "run.observation_duration": 2 * 3600,
        "energy.battery": "active",
        "energy.E_max": 0.5,
        "energy.consumption_by_meter": 0.0001,
        "energy.charging_rate": 0.001,
    }
)
config.write("plant.json")
print("plant.json written")
```

`uv run python make_config.py` writes `plant.json`, which you can also edit by hand.
[The JSON form](../reference/configuration.md#the-json-form) describes the file.

### 3. Write the model

`model.py` reads the file, applies the parameters of the experiment, and builds the plant in the environment
it is given:

```python
# file: model.py
from dataclasses import dataclass, fields
from pathlib import Path

import simulatte
from simulatte.intralogistics.plant import FixedComposer, PlantConfig, build_plant, builtin_demand, plant_controller


@dataclass(frozen=True)
class Params:
    energy__E_max: float = 0.5  # the path energy.E_max of plant.json
    charging: str = "ThresholdThenFull"


@simulatte.model(params=Params, horizon=2 * 3600.0, warmup=0.0, inputs=("plant.json",))
def build(env, layout, params):
    config = PlantConfig.read(Path(__file__).with_name("plant.json"))
    config = config.with_overrides({f.name: getattr(params, f.name) for f in fields(params) if "__" in f.name})
    controller = plant_controller(
        area_assignment="AssignAtRetrievalStart",
        storage="RandomNearestSlot",
        retrieval="FifoPallet",
        missions_ab="OldestRequestNearestVehicle",
        missions_c="ByAssignmentNearestVehicle",
        rest="NearestParking",
        charging=params.charging,
        traffic="StandardTrafficPolicy",
        routing="ShortestDistanceRouter",
    )
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    plant.attach_kpis()
```

- **`inputs=("plant.json",)`** declares the file, which becomes part of every run.
- **A parameter whose name holds `__` overrides a field of the configuration**: `energy__E_max` is the path
  `energy.E_max`, since a parameter name cannot hold a dot. Its default is applied too, in every run, so give a
  field a parameter only if the experiment varies it.
- **Another parameter is yours to use**, as `charging` here, which names a policy.
- **The horizon and the warm-up are declared on the decorator.** They must equal the file's
  `run.warm_up + run.observation_duration` and `run.warm_up`. The model calls neither `plant.run()` nor
  `configure_kpis`: the experiment runs it.

### 4. Say which files a run captures

A replication runs in a fresh process that imports a snapshot of the project. Replace `pyproject.toml` with:

```toml
# file: pyproject.toml
[project]
name = "plantstudy"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["simulatte"]

[tool.simulatte.bundle]
include = ["model.py"]
```

`include` lists the model and every module of yours that it imports. A project that is not a Git project,
as this one, needs it. In a Git project the tracked files are captured as well, and a model that is neither
tracked nor included fails the run with `Selected model is missing from source membership`.
[What a run captures](../../studio/model-reference.md#what-a-run-captures) gives the rules.

### 5. Write the experiment and run it

`battery.experiment.json`:

```json
{
  "schema": 1,
  "name": "battery",
  "model": "model.py:build",
  "replications": {"count": 5, "base_seed": 1},
  "configurations": {
    "explicit": [
      {"label": "0.5 kWh", "parameters": {"energy__E_max": 0.5}},
      {"label": "0.06 kWh", "parameters": {"energy__E_max": 0.06}},
      {"label": "0.02 kWh", "parameters": {"energy__E_max": 0.02}}
    ]
  },
  "kpis": ["coordinator/orders_due_completed", "coordinator/b_mission_time_mean", "fleet-B/charges"]
}
```

`"kpis"` lists the KPIs to store; an empty list stores all of them, about 150 for a plant.

```bash
uv run simulatte experiment run battery.experiment.json
```

```text
battery <run id> completed
configuration	pending	dispatched	succeeded	failed	lost	cancelled	reused
0.5 kWh/base	0	0	5	0	0	0	0
0.06 kWh/base	0	0	5	0	0	0	0
0.02 kWh/base	0	0	0	5	0	0	0
```

```bash
uv run simulatte experiment results RUN_ID --baseline "0.5 kWh/base"
```

Write the id of your run, which the first line of the output above holds, in place of `RUN_ID`. A configuration
is named by its label and its layout variant, which is `base` in an experiment that lists none.

```text
battery <run id> completed
pointwise 95 % t intervals
configuration    kpi                                 succeeded    n  mean     half-width    lower    upper    state
---------------  --------------------------------  -----------  ---  -------  ------------  -------  -------  ------------
0.5 kWh/base     coordinator/b_mission_time_mean             5    5  55.5556  0.947539      54.6081  56.5032  ok
0.5 kWh/base     coordinator/orders_due_completed            5    5  7        1.75598       5.24402  8.75598  ok
0.5 kWh/base     fleet-B/charges                             5    5  0        0             0        0        degenerate
0.06 kWh/base    coordinator/b_mission_time_mean             5    5  55.5203  0.639872      54.8804  56.1601  ok
0.06 kWh/base    coordinator/orders_due_completed            5    5  7        1.75598       5.24402  8.75598  ok
0.06 kWh/base    fleet-B/charges                             5    5  4.6      1.11058       3.48942  5.71058  ok
0.02 kWh/base    coordinator/b_mission_time_mean             0    0  -        -             -        -        insufficient
0.02 kWh/base    coordinator/orders_due_completed            0    0  -        -             -        -        insufficient
0.02 kWh/base    fleet-B/charges                             0    0  -        -             -        -        insufficient
the rows are over different replications: 0.5 kWh/base n 5, 0.06 kWh/base n 5, 0.02 kWh/base n 0; compare the configurations through the paired rows

paired differences, configuration - 0.5 kWh/base: pointwise 95 % t intervals
configuration    kpi                                 n  mean        half-width    lower      upper     state           missing    removed_by_failure
---------------  --------------------------------  ---  ----------  ------------  ---------  --------  ------------  ---------  --------------------
0.06 kWh/base    coordinator/b_mission_time_mean     5  -0.0353684  0.437777      -0.473145  0.402408  ok                    0                     0
0.06 kWh/base    coordinator/orders_due_completed    5  0           0             0          0         degenerate            0                     0
0.06 kWh/base    fleet-B/charges                     5  4.6         1.11058       3.48942    5.71058   ok                    0                     0
0.02 kWh/base    coordinator/b_mission_time_mean     0  -           -             -          -         insufficient          5                     5
0.02 kWh/base    coordinator/orders_due_completed    0  -           -             -          -         insufficient          5                     5
0.02 kWh/base    fleet-B/charges                     0  -           -             -          -         insufficient          5                     5
```

None of these blocks has a Run button, because an experiment starts worker processes.

## Read the results

The first table gives each KPI's mean and confidence interval over the replications of one configuration. The
second gives the paired differences from the baseline, replication by replication.

With a battery of 0.06 kWh fleet B charges 4.6 times in two hours, where it never did with 0.5 kWh. Neither the
B missions nor the orders completed change: the interval of the first contains 0 and the second is the same in
every pair.

**Failed replications.** The battery of 0.02 kWh fails every replication. A failed replication is left out of
every mean, interval and difference and is never replaced: its rows are `insufficient`, and the paired table
counts the pairs it removed. The end of the output lists the failures:

```text
failures by kind: battery_depleted 5
replications without a result (5):
configuration      index  status    attempt                           failure             stopped_at
---------------  -------  --------  --------------------------------  ----------------  ------------
0.02 kWh/base          0  failed    9ab87a4b6c6ca4d4a2b887cc7946e7c4  battery_depleted      1860.2
0.02 kWh/base          1  failed    0b643ab9bb0a5019b36c1847e76c846b  battery_depleted      1624.08
0.02 kWh/base          2  failed    b4dde81f2c130096338029cf5fba1fba  battery_depleted      1476.59
0.02 kWh/base          3  failed    a385693937d53fb05e98531b7f16c601  battery_depleted      1534.61
0.02 kWh/base          4  failed    4374a868349e53a355cb03b50490aba2  battery_depleted       873.963
```

When only some replications of a configuration fail, compare the configurations through the paired rows, which
use the replications that both completed. [Failures](../reference/failures.md#the-kinds) describes each kind.

**Replications that stood still.** A plant can stop working without failing, and such a replication is averaged
with the others. [Detect a standstill](detect-a-standstill.md) shows how to find them.

**The demand of each replication.** Replication *i* runs with the seed `base_seed + i` in every configuration,
so the configurations face the same orders at each index. The environment's seed is that seed: `run.seed` of
the file is not read. The results list the hash of each replication's demand trace, and end that list with
`demand-trace.jsonl: the same in every configuration at each index` when the demand was the same. Publish
those hashes with a comparison. [A plant in an experiment](../reference/building-a-plant.md#a-plant-in-an-experiment)
states these rules in one place.

## The same from Python

`simulatte.experiments` defines and runs the same experiment without a file, and `ExperimentReport` reads the
results from the project's store. Write `study.py` beside the model:

```python
# file: study.py
from simulatte.execution.store import RunStore
from simulatte.experiments import Experiment, Explicit, Replications, run
from simulatte.experiments.results import ExperimentReport

experiment = Experiment(
    name="battery",
    model="model.py:build",
    replications=Replications(count=5, base_seed=1),
    configurations=Explicit(
        [
            {"label": "0.5 kWh", "parameters": {"energy__E_max": 0.5}},
            {"label": "0.06 kWh", "parameters": {"energy__E_max": 0.06}},
            {"label": "0.02 kWh", "parameters": {"energy__E_max": 0.02}},
        ]
    ),
    kpis=["coordinator/orders_due_completed", "coordinator/b_mission_time_mean", "fleet-B/charges"],
)
outcome = run(experiment, project=".")
print(outcome["status"])
for item in outcome["configurations"]:
    print(f"{item['label']}: {item['counts']['succeeded']} succeeded, {item['counts']['failed']} failed")

with RunStore.open(".simulatte") as store:
    report = ExperimentReport(store, outcome["run_id"])
    print("failures by kind:", report.failures())
    for row in report.paired("0.5 kWh/base", 0.95):
        estimate = row.paired.estimate
        if row.paired.n >= 2:
            print(
                f"{row.label}, {row.kpi}: {estimate.mean:+.2f} +/- {estimate.half_width:.2f} over {row.paired.n} pairs"
            )
        else:
            print(f"{row.label}, {row.kpi}: no pair, {row.removed_by_failure} removed by a failure")
```

Run it with `uv run python study.py`:

```text
completed
0.5 kWh/base: 5 succeeded, 0 failed
0.06 kWh/base: 5 succeeded, 0 failed
0.02 kWh/base: 0 succeeded, 5 failed
failures by kind: {'battery_depleted': 5}
0.06 kWh/base, coordinator/b_mission_time_mean: -0.04 +/- 0.44 over 5 pairs
0.06 kWh/base, coordinator/orders_due_completed: +0.00 +/- 0.00 over 5 pairs
0.06 kWh/base, fleet-B/charges: +4.60 +/- 1.11 over 5 pairs
0.02 kWh/base, coordinator/b_mission_time_mean: no pair, 5 removed by a failure
0.02 kWh/base, coordinator/orders_due_completed: no pair, 5 removed by a failure
0.02 kWh/base, fleet-B/charges: no pair, 5 removed by a failure
```

`run` returns when every replication has ended. It also accepts the path of an experiment file. `report.missing()`
lists each replication without a result, with its failure kind, the time it stopped, its KPIs up to that time
and its diagnosis.

One process owns the project's store at a time: close Studio before you run an experiment in the same project.

## Sweep the passing speed

The reference plants slow a vehicle to `network.passing_speed`, 0.5 m/s, on a two-lane arc where it passes an
oncoming one. This sweep measures what that costs. It does not use the small reference plant: there each fleet
has one vehicle on an interface of its own, so no two vehicles ever meet on a two-lane arc and every passing
speed gives the same results. The transverse reference plant, `sr03a_config()`, has two vehicles in each fleet and
fleets A and B shared, so vehicles meet on the backbones.

Make a second project as in steps 1 and 4, and write its `plant.json` from the transverse plant, with an order
every 300 s:

```python
# file: make_transverse.py
from simulatte.intralogistics.plant import Dist, sr03a_config

config = sr03a_config().with_overrides(
    {"demand.order_interarrival_time": Dist.constant(300), "run.observation_duration": 2 * 3600}
)
config.write("plant.json")
print("plant.json written")
```

Copy `model.py` of step 3 and give it a parameter for the passing speed in place of the class `Params`:

```python
@dataclass(frozen=True)
class Params:
    network__passing_speed: float = 0.5  # the path network.passing_speed of plant.json
    charging: str = "ThresholdThenFull"
```

Then write `passing.experiment.json` and run it as in step 5:

```json
{
  "schema": 1,
  "name": "passing",
  "model": "model.py:build",
  "replications": {"count": 5, "base_seed": 1},
  "configurations": {
    "explicit": [
      {"label": "passing 0.5", "parameters": {"network__passing_speed": 0.5}},
      {"label": "passing 0.25", "parameters": {"network__passing_speed": 0.25}},
      {"label": "off", "parameters": {"network__passing_speed": 1.0}}
    ]
  },
  "kpis": ["fleet-AB/waits", "fleet-AB/blocked_time", "coordinator/b_mission_time_mean"]
}
```

```bash
uv run simulatte experiment run passing.experiment.json
uv run simulatte experiment results RUN_ID --baseline "off/base"
```

A parameter cannot hold `None`, so "off" is the vehicles' speed, 1.0 m/s: no vehicle is slowed to a speed it does
not exceed, and the results are those of a plant with no passing speed. The paired rows give what each passing
speed costs against it. [The configuration](../reference/configuration.md#network) states the field and
[Traffic control](../../intralogistics/reference/traffic.md#passing-speed) the rule.
