# Experiments and comparisons

An experiment runs one model over several configurations, each with several independent replications, and
reports a confidence interval for every KPI and the paired differences between configurations. This page builds
a small project from empty files, runs an experiment on it from the command line, reads the statistics, and then
shows the same from Python.

You need Simulatte installed and a model you can describe with `@simulatte.model`; step 1 shows one, and
[Models and runs](../studio/model-reference.md) describes the decorator. The same experiments can be defined and
watched in the browser: see [Experiments in Studio](../studio/experiments.md).
[Experiment files and results](experiment-reference.md) is the reference for every key, state and field named
here.

## 1. The model

Make an empty directory with two files. `shop.py` is the job shop of the quickstart, with the workload norm of
its release policy as a parameter:

```python
from dataclasses import dataclass
from typing import Annotated

import simulatte
from simulatte.builders import build_lumscor_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.scenario import Scenario


@dataclass(frozen=True)
class Params:
    wl_norm_level: Annotated[float, simulatte.Range(0.5, 50.0), simulatte.Description("Workload norm")] = 5.0


@simulatte.model(params=Params, horizon=2000, warmup=500)
def build(env, layout, params):
    """A job shop of six machines under LUMS COR."""
    system = build_lumscor_system(
        env=env,
        scenario=Scenario(n_servers=6, target_utilization=0.90),
        check_timeout=10.0,
        wl_norm_level=params.wl_norm_level,
        allowance_factor=2,
    )
    ShopFloorKPIs(system.shop_floor).attach(env)
```

`@simulatte.model` marks the function that builds the model, so that a command can run it with the seed and the
parameters it chooses. The function takes three arguments:

- `env` is the `Environment` of the replication, already seeded.
- `layout` is `env.layout`. A shop with no vehicles does not use it.
- `params` is an instance of `Params`, a frozen dataclass with one field for each parameter. `Annotated` adds
  to a field the range its value must be in and a description.

The function builds the model and does not run it. The decorator gives the stopping rule: each replication runs
to time 2,000 and its KPIs are observed from time 500. The KPIs of an experiment are the scalars of the
collectors that the model attaches.

`pyproject.toml` says which files belong to the model. In a Git repository the tracked files belong to it
already, and you can leave this out:

```toml
[tool.simulatte.bundle]
include = ["shop.py"]
```

## 2. The experiment file

An experiment file is a JSON file whose name ends in `.experiment.json`. Write `norms.experiment.json`:

```json
{
  "schema": 1,
  "name": "norms",
  "model": "shop.py:build",
  "replications": {"count": 10, "base_seed": 100},
  "configurations": {"grid": {"wl_norm_level": [2.0, 5.0, 10.0]}},
  "kpis": ["shopfloor/makespan", "shopfloor/tardy_fraction"]
}
```

- `model` is the file and the function, relative to the project.
- `replications` asks for ten replications of each configuration, with the seeds 100 to 109.
- `configurations` is a grid: every combination of the listed values of each parameter. Here it gives three
  configurations.
- `kpis` names the KPIs to keep. Leave it out to keep all of them.

A file can also list configurations one by one, replace the model's stopping rule, compare layouts and name the
machines to run on. [The experiment file](experiment-reference.md#the-experiment-file) has every key.

## 3. Run it

```bash
simulatte experiment run norms.experiment.json
```

```text
norms 9e74939c3afd… completed
configuration	pending	dispatched	succeeded	failed	lost	cancelled	reused
wl_norm_level=2.0/base	0	0	10	0	0	0	0
wl_norm_level=5.0/base	0	0	10	0	0	0	0
wl_norm_level=10.0/base	0	0	10	0	0	0	0
```

The command runs the thirty replications, each in a fresh process and several at a time, and waits for them.
The first line gives the name of the experiment, the id of the run and its state. Each configuration has a
label, `<parameters>/<layout>`, and a count of its replications by state.

The id of a run has 64 characters. This page shows its first twelve, followed by `…`. A command takes the whole
id and refuses a part of it: copy it from the first line, or from `simulatte experiment status`.

The results are kept in the directory `.simulatte` of the project. Running the same file again starts nothing:
the command finds the run and prints its table. `simulatte experiment status` lists the runs of the project
with their ids.

!!! warning "One program at a time uses a project's `.simulatte` directory"
    Close Studio before you run an experiment from the command line in the same project, and the other way
    round.

## 4. Read the results

Pass the whole id of the run to `experiment results`, in place of `RUN_ID`:

```bash
simulatte experiment results RUN_ID
```

```text
norms 9e74939c3afd… completed
pointwise 95 % t intervals
configuration            kpi                         succeeded    n        mean    half-width       lower       upper  state
-----------------------  ------------------------  -----------  ---  ----------  ------------  ----------  ----------  -------
wl_norm_level=2.0/base   shopfloor/makespan                 10   10  21.8604        1.84821    20.0122     23.7086     ok
wl_norm_level=2.0/base   shopfloor/tardy_fraction           10   10   0.129135      0.0363561   0.092779    0.165491   ok
wl_norm_level=5.0/base   shopfloor/makespan                 10   10  21.3595        1.64323    19.7163     23.0028     ok
wl_norm_level=5.0/base   shopfloor/tardy_fraction           10   10   0.118417      0.0312429   0.0871739   0.14966    ok
wl_norm_level=10.0/base  shopfloor/makespan                 10   10  19.9163        1.43029    18.486      21.3466     ok
wl_norm_level=10.0/base  shopfloor/tardy_fraction           10   10   0.0625839     0.0229448   0.0396392   0.0855287  ok
```

Each row is one KPI of one configuration. An observation is the value of the KPI in one replication, so `n` is
the number of replications that gave a value. The row has their mean and a two-sided Student t interval: the
mean plus and minus the half-width. Values inside one run, such as the queue time of each job, are never
treated as independent observations.

The intervals assume independent replications whose values are roughly normally distributed. The `state` of a
row is `ok`, `degenerate` when all values are equal, or `insufficient` with fewer than two values.

`--level 0.9` changes the confidence level, and `--json` prints the whole report as one JSON document.

## 5. Compare with a baseline

The three intervals of the makespan overlap, which says little: the replications differ far more from one seed
to the next than the configurations differ from each other. Ask for the differences against one configuration:

```bash
simulatte experiment results RUN_ID --baseline "wl_norm_level=5.0/base"
```

The command prints the table above, and then:

```text
paired differences, configuration - wl_norm_level=5.0/base: pointwise 95 % t intervals
configuration            kpi                         n        mean    half-width        lower       upper  state      missing    removed_by_failure
-----------------------  ------------------------  ---  ----------  ------------  -----------  ----------  -------  ---------  --------------------
wl_norm_level=2.0/base   shopfloor/makespan         10   0.500888     0.362559     0.13833      0.863447   ok               0                     0
wl_norm_level=2.0/base   shopfloor/tardy_fraction   10   0.0107183    0.00808689   0.00263139   0.0188052  ok               0                     0
wl_norm_level=10.0/base  shopfloor/makespan         10  -1.44322      0.334534    -1.77776     -1.10869    ok               0                     0
wl_norm_level=10.0/base  shopfloor/tardy_fraction   10  -0.0558329    0.0120408   -0.0678737   -0.0437921  ok               0                     0
```

A paired row takes, for each replication, the value of the configuration minus the value of the baseline in the
replication with the same index, and gives the interval of those differences. The makespan under a norm of 10
is 1.1 to 1.8 time units shorter than under a norm of 5, an interval about four times narrower than those of
the first table.

### Seeds and common random numbers

The pairing works because of how seeds are given. Replication *i* of every configuration has the seed
`base_seed + i`. The same index therefore draws from the same
[named random streams](reproducibility.md#named-streams) in every configuration: replication 4 under one norm
and replication 4 under another see the same arrivals and the same processing times, and differ only in what
the parameter changes.

How much variance this removes depends on the model. It works best when the configurations use their streams
in the same way, and less when a parameter changes which draws are made.

### Many intervals at once

By default each interval has the confidence level on its own. The more intervals you read, the more likely it
is that one of them misses its true value. `--bonferroni` widens every interval so that all of them hold
together at the requested level:

```text
Bonferroni-adjusted t intervals, 95 % family level (99.17 % each, 6 intervals)
```

The first table and the paired differences are adjusted separately, each for its own number of rows.

## Failed replications

A replication can fail: the model raises an error, or ends with a `RunFailure` such as a deadlock of vehicles.
A failed replication is never replaced and enters no mean and no interval. The report lists it with its
configuration, its index and, for a `RunFailure`, the kind and the instant of the failure.

!!! warning "With failed replications, compare through the paired rows"
    The rows of the first table are then over different replications, and the command says so under the
    table. A paired row uses only the indices that have a value on both sides, so it still compares like with
    like.

[Replications without a result](experiment-reference.md#replications-without-a-result) lists what the report
keeps of a failure.

## Choose a warm-up

The stopping rule decides what the replication means say:

| Stopping rule | The experiment estimates |
|---|---|
| a horizon with a warm-up | long-run averages, once the start of the run is left out |
| a horizon without a warm-up | a system that really starts empty and stops at a known time |
| a finite population | a fixed batch of work, run until it is done |

For long-run averages the warm-up must be long enough that the empty start no longer shows. Simulatte does not
choose it. Studio's Compare panel draws a [Welch plot](../studio/experiments.md#4-look-at-single-replications) to help: one KPI series
averaged over the replications of a configuration and smoothed. The warm-up is where the curve flattens.
`simulatte.statistics.welch` computes the same curve in Python.

## Record everything, or replay later

A replication keeps its KPIs only, which is enough for all statistics and keeps the results small. Two ways
give you the events of a replication to watch in Studio:

- `"level": "full"` in the experiment file records a full [trace](traces.md) of every replication. It costs
  time and disk space.
- `simulatte replay REQUEST_ID` runs one replication again with full recording, and checks that the new run
  equals the original.

```bash
simulatte replay REQUEST_ID
```

```text
verified: replay e99b180a4b1a… of 7b2c50dbbffc… attempt 817c6aeebaf4… at /path/to/project/.simulatte/results/817c6aeebaf4…
```

A replay is `verified` when it reproduces the digest, the KPIs and the Python environment of the original, and
`unverified` with a reason otherwise. The trace is `run.simtrace` in the directory the command prints.

`REQUEST_ID` is the request id of the replication, 64 characters as well. No command prints it: read it from
the store with a script in the project's directory. Each line it prints is the position of the configuration
in the experiment, counted from 0, the index of the replication, its state and its request id:

```python
from simulatte.execution.store import RunStore

run_id = "RUN_ID"  # the whole id of the run
with RunStore.open(".simulatte") as store:
    for item in store.replications(run_id):
        print(item["configuration"], item["index"], item["status"], item["request_id"])
```

## Interrupt, resume and delete

Ctrl-C pauses a run; replications that were running start again when you resume.

```bash
simulatte experiment status              # the runs of the project
simulatte experiment resume RUN_ID       # continue a paused run
simulatte experiment cancel RUN_ID       # give up a paused run
simulatte experiment delete RUN_ID       # remove a run and its results
simulatte store prune --dry-run          # list the results that nothing refers to
```

Nothing is deleted by itself. A replication whose inputs equal those of an earlier result is not run again,
whichever run made that result. Editing the model, a file it reads or the installed packages changes the
inputs, and the next run executes every replication.

The [command-line reference](../reference/cli.md#simulatte-experiment) has the options and exit codes of each
command.

## From Python

The same experiment as a script, `sweep.py`, beside `shop.py`:

```python
from simulatte.execution.store import RunStore
from simulatte.experiments import Experiment, Grid, Replications, run
from simulatte.experiments.results import ExperimentReport

experiment = Experiment(
    name="norms",
    model="shop.py:build",
    replications=Replications(count=10, base_seed=100),
    configurations=Grid({"wl_norm_level": [2.0, 5.0, 10.0]}),
    kpis=("shopfloor/makespan", "shopfloor/tardy_fraction"),
)

if __name__ == "__main__":
    outcome = run(experiment, project=".")
    print(outcome["status"], outcome["counts"]["succeeded"] + outcome["counts"]["reused"])

    with RunStore.open(".simulatte") as store:
        report = ExperimentReport(store, outcome["run_id"]).to_dict(0.95, baseline="wl_norm_level=5.0/base")
    for row in report["paired"]:
        estimate = row["estimate"]
        print(f"{row['label']} {row['kpi']}: {estimate['mean']:.3f} ± {estimate['half_width']:.3f}")
```

```text
completed 30
wl_norm_level=2.0/base shopfloor/makespan: 0.501 ± 0.363
wl_norm_level=2.0/base shopfloor/tardy_fraction: 0.011 ± 0.008
wl_norm_level=10.0/base shopfloor/makespan: -1.443 ± 0.335
wl_norm_level=10.0/base shopfloor/tardy_fraction: -0.056 ± 0.012
```

`run` also takes the path of an experiment file. `Experiment.to_dict()` gives the content of the file, and
`ExperimentReport.to_dict` the document that `--json` prints.

The blocks of this page have no **Run** button, because an experiment starts processes and writes files.

## See also

- [Experiment files and results](experiment-reference.md): every key of the file, the states of a run, the
  fields of the report, the reasons of an unverified replay.
- [Remote workers](remote-workers.md): run the replications on other machines.
- [Experiments in Studio](../studio/experiments.md): the form, the results table and the comparison panels.
- [Plant warehouse](../plant/how-to/run-an-experiment.md): experiments with a plant and its configuration file.
