# Experiment files and results

This page is the reference for experiments: the keys of an experiment file, how a run is identified and when
results are reused, the states of runs and replications, the fields of the report, the verdicts of a replay and
what the store keeps. To learn how to run an experiment, start with
[Experiments and comparisons](experiments.md).

## The experiment file

An experiment file is named `*.experiment.json`. Its schema is published at
`https://simulatte.dev/schema/experiment-v1.schema.json`.

```json
{
  "schema": 1,
  "name": "servers-sweep",
  "model": "plant.py:build",
  "replications": {"count": 10, "base_seed": 0},
  "configurations": {"grid": {"servers": [2, 3, 4], "wip_norm": [10, 20]}},
  "layouts": [{"label": "base", "file": "layout.json"}, {"label": "wide", "file": "layouts/wide.json"}],
  "stopping": null,
  "level": "kpi",
  "kpis": [],
  "workers": ["local"]
}
```

| Key | Meaning | Default |
|---|---|---|
| `schema` | Always `1`. | required |
| `name` | A label of up to 256 characters. | required |
| `model` | `path.py` or `path.py:name`, relative to the project, as for `simulatte run`. | required |
| `replications` | `count`, at least 1, and `base_seed`. The seed of replication *i* is `base_seed + i`, which must stay below 2^63. | `base_seed` 0 |
| `configurations` | Exactly one of `{"grid": {name: [values]}}` and `{"explicit": [{"label": "...", "parameters": {...}}, ...]}`. | required |
| `layouts` | Layout variants, each with a `label` and a `file` relative to the project. | the project's layout, labelled `base` |
| `stopping` | `null` for the model's own rule, or a rule such as `{"type": "horizon", "horizon": 1000, "warmup": 100}` or `{"type": "finite_population", "arrivals": 200, "cutoff": null, "safety_limit": 5000}`. | `null` |
| `level` | `kpi` or `full`: what each replication records. | `kpi` |
| `kpis` | The KPI keys to record. An empty list records all. | all |
| `workers` | Names of [remote workers](remote-workers.md), or `local`. An empty list means local only. | local |

The file is read strictly. An unknown key, a key given twice, a number that is not finite and a file over
16 MiB are refused. The Python classes `Experiment`, `Replications`, `Grid`, `Explicit` and `LayoutVariant` of
`simulatte.experiments` hold the same definition, and `load_experiment(path)` reads a file into them.

### Configurations

A grid is the product of its lists. A configuration is one set of parameter values with one layout variant.

- **Label.** `<parameters>/<layout>`, for example `servers=3,wip_norm=10/base`. Parameter names are sorted, so
  the order of the keys in the file does not matter. An explicit entry uses its own `label` for the first part.
- **Values.** They are checked against the model's parameters when the experiment is prepared. A parameter that
  the file does not set takes the model's default; one without a default must be set.
- **Layout variants.** List each variant's file under `[tool.simulatte.bundle] layouts = [...]` in
  `pyproject.toml`.
- **Limits.** 10,000 configurations, 1,000,000 replications in total and 64 parameters in a grid.

### The project

The project is the directory given with `--project`, or the nearest directory above the experiment file that
has a `pyproject.toml`. A run uses a copy of the project's files, as `simulatte run` does:
[What a run captures](../studio/running-a-model.md#what-a-run-captures) says which. In a Git project an
experiment file must be tracked, or matched by `include`, for Studio to list it.

## Runs, identity and reuse

An experiment definition cannot be changed: its id is a hash of its content, so an edited file is a new
experiment. The id of a run is derived from the requests of its replications.

Each replication is one request. Its identity covers everything that can change its result:

| Part of a request | Changing it |
|---|---|
| the model's files and those it imports, `pyproject.toml` | runs every replication again |
| the data files the model declares with `inputs=` | runs every replication again |
| the Python interpreter and every installed package, with its version | runs every replication again |
| parameters, seed, stopping rule, level, KPIs, layout | makes a different request |
| the experiment file itself, a layout variant not used by the request | changes nothing |

A request that already has a result is not executed again: its replication is marked `reused`, whether the
result came from this experiment, another one or a single run. Running an unchanged file therefore returns the
existing run. It resumes a paused run and reports a finished one.

!!! note "Installing a package starts every replication again"
    The installed packages are part of each request. After you add or upgrade one, the same file gives a new
    run that reuses nothing.

## States

A run is `running`, `paused`, `completed`, `failed` or `cancelled`.

| Replication state | Meaning |
|---|---|
| `pending` | not yet started |
| `dispatched` | running in a slot |
| `succeeded` | ended with a result |
| `reused` | an earlier result with the same request was taken |
| `failed` | ended without a result; never retried |
| `lost` | the process or the connection that ran it died |
| `cancelled` | the run was cancelled before it ended |

- A `lost` replication is started again with the same request, at most twice more.
- A run is `completed` when every replication has ended and at least one is `succeeded` or `reused`.
  Replications still `lost` after their third start do not hold it back.
- Ctrl-C during `experiment run` pauses the run. The replications that were running go back to `pending`
  without using up a retry. Nothing resumes by itself: use `experiment resume`.
- To execute only the missing replications of a completed run, run a copy of the file under another `name`.
  The new run reuses every existing result. Do not delete the old run first, since that removes its results.

### Local slots

Replications run in slots, one process and one replication at a time each. The number of local slots is the
smaller of 4 and the number of processors less one, and at least 1. `--local-slots N` sets it. The cost of a
short replication is mostly the start of its process and the writing of its result, not the simulation.

## The report

`simulatte experiment results RUN_ID --json` and `ExperimentReport(store, run_id).to_dict(level, baseline=,
bonferroni=)` return the same document.

| Field | Content |
|---|---|
| `run_id`, `name`, `status` | the run |
| `level`, `effective_level`, `pointwise`, `m` | the requested confidence level, the level of each interval, whether the intervals are unadjusted, and the number of intervals |
| `configurations` | each configuration's `label`, its counts by replication state and `mixed_runtime` |
| `rows` | one entry per configuration and KPI |
| `same_replications` | false when the rows are over different sets of replications |
| `baseline`, `paired`, `paired_m`, `paired_effective_level` | with a baseline: one entry per other configuration and KPI |
| `missing`, `missing_total`, `failures_by_kind` | the replications without a result |
| `replications`, `replications_total` | every replication, with the files it published |

At most 1,000 entries of `missing` and of `replications` are listed, with at most 100 files each. The `_total`
fields give the full counts.

### Rows and estimates

A row has `label`, `kpi`, `n_succeeded` (the replications of the configuration that have a result) and an
`estimate`:

| Field of `estimate` | Meaning |
|---|---|
| `n` | the replications that reported a finite value of this KPI |
| `mean`, `sd` | their mean and sample standard deviation |
| `half_width`, `lower`, `upper` | the two-sided Student t interval of the mean |
| `state` | `ok`, `degenerate` or `insufficient` |
| `level` | the confidence level of this interval |

| State | Meaning |
|---|---|
| `ok` | At least two values and a positive standard deviation. |
| `degenerate` | At least two values, all equal. The interval has zero width, which is not evidence of precision. |
| `insufficient` | Fewer than two values. The mean of one value is given, with no interval. |

A replication that failed, was cancelled, has not finished, or did not report the KPI contributes nothing to
that row.

### Paired rows

A paired row has `label`, `kpi`, `n`, an `estimate` of the differences, `missing` and `removed_by_failure`.

- The differences are configuration minus baseline, paired by replication index only.
- An index without a value on either side is not paired. It is listed in `missing`, and `n` counts the pairs
  that were used. Replications are never paired by position after some are dropped.
- `removed_by_failure` is the number of indices at which either side ended with a `RunFailure`.

### Bonferroni

With `bonferroni`, the level of each interval becomes `1 - (1 - level) / m`, so that `m` intervals hold together
at the requested level. The rows and the paired rows are two separate families: `m` is the number of rows shown,
and `paired_m` the number of other configurations times the number of KPIs. Adjusting each gives no joint
guarantee over both. No other correction is offered.

### Replications without a result

Each entry of `missing` has:

| Field | Content |
|---|---|
| `configuration` | the index of the configuration in `configurations`, not its label |
| `index` | the replication index |
| `status`, `attempt` | its state and the id of its last attempt |
| `failure_kind` | for a `RunFailure`: `deadlock`, `battery_depleted`, `invalid_decision` or `stalled` |
| `stopped_at` | the instant of the failure |
| `kpis` | the finite KPIs over the window from the warm-up to that instant |
| `diagnosis` | the failure's diagnosis: the vehicles, missions and resources involved |
| `error`, `exception` | for any other error: the message and the name of the exception's type |

The first four fields of a `RunFailure` are null for a replication that ended in another error, and such a
replication is not counted in `failures_by_kind`. [Run failures](../intralogistics/reference/decisions-and-rules.md#run-failures) describes the four
kinds.

### Published files

A model may write files under `env.artifacts_dir`. They are published with the replication's result, under
`.simulatte/results/<attempt>/artifacts/`. Each entry of `replications` has `artifacts`, a map from path to
`sha256:<hex>`, and `artifacts_total`.

The text output lists the hashes by replication index and says, for each file, whether it is the same in every
configuration at each index. For a file that depends on the inputs alone, such as the demand trace of a plant
warehouse, this shows whether the configurations faced the same inputs.
`RunStore.replication_artifacts(run_id)` returns all of them.

### Mixed runtime

A configuration whose replications ran on different Python versions or dependency sets, for example on local
and remote slots, is flagged `mixed_runtime`. Its statistics are still computed; read them with that in mind.

## Replays

`simulatte replay REQUEST_ID` runs a request again at `full` level and compares the result with the original.
The replay is `verified` when all of the following hold, and `unverified` with the first reason that fails:

| Reason | What differs |
|---|---|
| `trace_unverified` | The replay's own trace does not verify. |
| `digest_mismatch` | The digest of the run. |
| `kpi_mismatch:<key>` | The named KPI scalar. |
| `runtime_mismatch` | The interpreter, the platform or the architecture. |
| `dependencies_mismatch` | The installed packages. |
| `layout_mismatch` | The layout. |

- An unverified replay stays in the store and can be opened.
- Without `--worker`, a replay runs where the original ran. If that machine has no free slot the replay fails
  and does not move elsewhere. With `--worker NAME` it runs there, and is unverified if the machine differs.
- A replay fails with `Installed runtime changed after preparation` when the packages installed now differ from
  those of the original. Restore the environment, or run the experiment again and replay the new run.
- The statistics always use the original replication. A verified replay stands in for it only where events are
  needed, such as playback.

## The store

Results live in `.simulatte/` in the project. One program at a time may use it.

- Nothing is deleted by itself. `simulatte experiment delete RUN_ID` removes a run and the results that only it
  refers to.
- `simulatte store prune` removes the results that no experiment, replay or open view refers to, except the 20
  newest single runs, and the copies of project files that no request uses. `--dry-run` lists them first.
- Deleting the directory `.simulatte` resets everything and is always safe.
- A store written by an older version is converted when it is first opened. One written by a newer version is
  refused.

## See also

- [Command line](../reference/cli.md): the options and exit codes of `experiment`, `replay` and `store`.
- [Remote workers](remote-workers.md): what a replication needs to run on another machine.
- [Running on Windows](../running-on-windows.md): what of this works there.
