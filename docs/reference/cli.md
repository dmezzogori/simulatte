# Command line

This page lists every command of `simulatte`, with its arguments, options and exit codes. The pages that show
the commands at work are linked from each section.

Installing the package installs the command. With uv, write `uv run simulatte ...`; `python -m simulatte ...`
is the same program.

| Command | What it does |
|---|---|
| [`simulatte view`](#simulatte-view) | open a recorded trace in Studio |
| [`simulatte run`](#simulatte-run) | run a model once, or repeat an earlier run |
| [`simulatte studio`](#simulatte-studio) | run and edit a model in Studio |
| [`simulatte experiment`](#simulatte-experiment) | run and manage experiments |
| [`simulatte replay`](#simulatte-replay) | run one replication again with full recording and verify it |
| [`simulatte store`](#simulatte-store) | clean the results kept in a project |
| [`simulatte workers`](#simulatte-workers) | list, check and prepare remote workers |

## Common rules

- **The project.** `run`, `studio`, `experiment`, `replay` and `store` work on a project: the directory given
  with `--project DIR`, or else the one found from the model or the experiment file, or the current directory.
  Results are kept in its `.simulatte` directory, which one program at a time may use.
- **`--json`.** Where a command has it, it prints one JSON object on standard output and nothing else there.
  The object has a `status`, and a `message` when the command failed. The object of `workers check` and of
  `workers setup` is the exception: it holds [the check](#simulatte-workers) and has no `status`.
- **Exit codes.** Unless a section says otherwise:

| Code | Meaning |
|---|---|
| 0 | the command did what it was asked |
| 1 | a run, a replication or the command itself failed |
| 2 | the arguments, a file or an id are not valid; nothing was run |
| 130 | interrupted with Ctrl-C, or the run was cancelled |

## `simulatte view`

Opens a trace in the Studio viewer, served on your own machine. It needs the `studio` extra. See the
[Studio quickstart](../studio/index.md).

```bash
simulatte view TRACE [--port N] [--no-browser]
```

| Argument or option | Meaning | Default |
|---|---|---|
| `TRACE` | The path of a trace file. | required |
| `--port N` | The port to serve on, from 0 to 65535. 0 takes any free port. | 0 |
| `--no-browser` | Print the link and do not open the browser. | off |

The command runs until you stop it with Ctrl-C. Type `link` and Enter in its terminal for a fresh link. It
exits with 2 when the file cannot be opened or the `studio` extra is not installed.

## `simulatte run`

Runs a model declared with `@simulatte.model` once, in a fresh process, and keeps the result in the project.
See [Running a model](../studio/running-a-model.md).

```bash
simulatte run MODEL [options]
simulatte run --reproduce REQUEST_ID [--project DIR] [--timeout SECONDS] [--output PATH] [--json]
```

| Argument or option | Meaning | Default |
|---|---|---|
| `MODEL` | `path.py`, or `path.py:name` for a file with several models. | required without `--reproduce` |
| `--project DIR` | The project directory. | the nearest directory at or above the model with a `pyproject.toml`; without one, the Git repository of the model, or its directory |
| `--layout PATH` | The layout file, relative to the project. | `layout.json` |
| `--param NAME=VALUE` | Set a parameter of the model. Repeat it for each one. | the model's defaults |
| `--seed N` | The seed of the run. | 0 |
| `--horizon T` | Stop at time `T`, in place of the model's stopping rule. | the model's rule |
| `--warmup T` | Observe the KPIs from time `T`. Only with a horizon. | the model's, or 0 with `--horizon` |
| `--arrivals N` | Stop when `N` units of work have arrived and all are completed. | the model's rule |
| `--cutoff T` | Stop when the work that arrived before time `T` is completed. | the model's rule |
| `--safety-limit T` | The time at which a finite run that has not finished is stopped as failed. Only with <span class="nowrap">`--arrivals`</span>, <span class="nowrap">`--cutoff`</span> or a model that stops on a finite population. | the model's |
| `--level full` or `kpi` | Record every event, or the KPIs only. | `full` |
| `--kpi KEY` | Record this KPI only. Repeat it for each one. | all KPIs |
| `--timeout SECONDS` | Stop the attempt after this wall-clock time, preparation included. | none |
| `--output PATH` | Also copy the trace to `PATH`. An existing file is never replaced. | none |
| `--json` | Print one JSON object. | off |
| `--reproduce REQUEST_ID` | Run the stored request again, from the files it captured, and compare the result with the stored one. | none |

- `--horizon`, `--arrivals` and `--cutoff` exclude one another.
- `--arrivals` and `--cutoff` need a safety limit, from the option or from the model.
- `--reproduce` takes no model and none of the options that set a run's inputs.

Without `--json` the command prints one line on standard error:

```text
succeeded: request a04c06e5cfd1… attempt dec38f4b322b… at /path/to/project/.simulatte/results/dec38f4b322b…
```

With `--json` the object has `status`, `request_id`, `attempt_id`, `path` (the directory of the result), `trace`
and `reproduced`.

| Code | Meaning |
|---|---|
| 0 | The run succeeded. With `--reproduce`, the new result equals the stored one. |
| 1 | The run failed. With `--reproduce`, also: the results differ, or the store has no such request. |
| 2 | An argument, a parameter value or the model is not valid. |
| 130 | Cancelled. |

## `simulatte studio`

Opens Studio on a model: it runs the model, plays each run as it advances and runs it again when you save a
file. It needs the `studio` extra. See [Running a model](../studio/running-a-model.md#3-run-it-in-studio).

```bash
simulatte studio MODEL [options]
```

It takes `MODEL` and the options `--project`, `--layout`, `--param`, `--seed`, `--horizon`, `--warmup`,
`--arrivals`, `--cutoff`, `--safety-limit`, `--level`, `--kpi` and `--timeout` of
[`simulatte run`](#simulatte-run), which fill the form of the first run, and `--port` and `--no-browser` of
[`simulatte view`](#simulatte-view). A parameter you do not give keeps its default, or stays to be filled in
the form.

The command runs until you stop it with Ctrl-C, and exits with 2 when it cannot start.

## `simulatte experiment`

Runs and manages experiments. See [Experiments and comparisons](../observe/experiments.md).

```bash
simulatte experiment run FILE [--workers NAME,...] [--local-slots N] [--timeout SECONDS]
simulatte experiment status [RUN_ID]
simulatte experiment results RUN_ID [--level P] [--baseline LABEL] [--bonferroni]
simulatte experiment resume RUN_ID [--local-slots N] [--timeout SECONDS]
simulatte experiment cancel RUN_ID
simulatte experiment delete RUN_ID
```

Every subcommand also takes `--project DIR` and `--json`.

| Subcommand | What it does |
|---|---|
| `run FILE` | Runs the experiment of an `*.experiment.json` file and waits for it. For a file that was run before, it resumes or reports that run. |
| `status` | Without an id, lists the newest runs: id, state, name. With one, prints the count of replications by state for each configuration. |
| `results RUN_ID` | Prints the intervals of each configuration and KPI, the paired differences, the published files and the replications without a result. |
| `resume RUN_ID` | Continues a paused run and waits for it. |
| `cancel RUN_ID` | Cancels a paused run. |
| `delete RUN_ID` | Removes a run that is not running, with the results that only it refers to. |

| Option | Of | Meaning | Default |
|---|---|---|---|
| `--workers NAME,...` | `run` | The [remote workers](../observe/remote-workers.md) to use, separated by commas; `local` is your own machine. | the file's `workers`, or local only |
| `--local-slots N` | `run`, `resume` | How many replications run on your machine at once. | 4, and at most the number of processors less one |
| `--timeout SECONDS` | `run`, `resume` | A bound on the preparation and on each replication. | none |
| `--level P` | `results` | The confidence level. | 0.95 |
| `--baseline LABEL` | `results` | Compare every other configuration with this one, paired by replication. | no comparison |
| `--bonferroni` | `results` | Adjust the level for the number of intervals shown. | off |

`run` prints a warning on standard error for each thing a remote worker needs that Simulatte cannot check,
such as a private package index.

| Code | Meaning |
|---|---|
| 0 | `run`, `resume`: the run completed. The others: done. |
| 1 | `run`, `resume`: the run failed. Any subcommand: an error while reading or writing the store. |
| 2 | The file, a worker name or the run id is not valid, the project has no results, or the project cannot run on a remote worker. With `--json`, `code` then names the [problem](../observe/remote-workers.md#3-prepare-the-project). |
| 130 | `run`, `resume`: interrupted, which leaves the run paused, or the run was cancelled. |

## `simulatte replay`

Runs the request of one replication again at `full` level, keeps the new result beside the original and
compares the two. See [Replays](../observe/experiment-reference.md#replays).

```bash
simulatte replay REQUEST_ID [--project DIR] [--worker NAME] [--timeout SECONDS] [--json]
```

| Argument or option | Meaning | Default |
|---|---|---|
| `REQUEST_ID` | The request id of a replication or of a single run. Not the id of an experiment run, and not an attempt id. | required |
| `--project DIR` | The project directory. | the current directory |
| `--worker NAME` | Where to run the replay; `local` is your own machine. | where the original ran |
| `--timeout SECONDS` | A bound on the replay. | none |
| `--json` | Print one JSON object, with `verified` and `reason`. | off |

| Code | Meaning |
|---|---|
| 0 | The replay is verified. |
| 1 | The replay is unverified, or it failed. |
| 2 | The store has no such request. If the id is an attempt's, the message gives its request id. |
| 130 | Interrupted. |

## `simulatte store`

```bash
simulatte store prune [--dry-run] [--project DIR] [--json]
```

`prune` removes the results that no experiment, replay or open view refers to, except the 20 newest single
runs, and the copies of project files that no request uses. `--dry-run` only counts them. It exits with 2
when the project has no `.simulatte` directory.

## `simulatte workers`

Lists and prepares the machines of your `workers.toml`. See
[Remote workers](../observe/remote-workers.md).

```bash
simulatte workers list [--json]
simulatte workers check NAME [--json]
simulatte workers setup NAME [--install-uv] [--json]
simulatte workers prune NAME [--dry-run] [--json]
```

| Subcommand | What it does |
|---|---|
| `list` | Prints the name, the host and the slots of each worker. It connects to none. |
| `check NAME` | Connects once and reports the platform, the login shell, the version of uv and whether the cache directory can be written. It installs nothing, and creates the cache directory if it is missing. |
| `setup NAME` | Does the same check. With `--install-uv`, and uv missing, it prints the installer command, asks for confirmation and installs uv only on the answer `y` or `yes`. |
| `prune NAME` | Removes from the worker's cache the files and environments that no running replication uses. `--dry-run` lists them. |

| Code | `list` | `check`, `setup` | `prune` |
|---|---|---|---|
| 0 | done | the worker is reachable, has uv and a cache it can write | done |
| 1 | | uv or the cache is missing | |
| 2 | `workers.toml` is not valid | the name is unknown, or the worker cannot be reached | the name is unknown, or the worker cannot be reached |

With `--json`, each subcommand prints one object:

| Subcommand | Keys of the object |
|---|---|
| `list` | `status` (`succeeded`) and `workers`, a list of objects with `name`, `host` and `slots` |
| `check`, `setup` | `name`, `host`, `reachable`, `platform`, `shell`, `uv_version`, `cache_writable` and `messages`, a list of strings. There is no `status`: read `reachable`, `uv_version` and `cache_writable`, or the exit code. A value that could not be read is null |
| `prune` | `status` (`succeeded` or `unreachable`), `name`, `dry_run`, `removed` (a list of paths), and `message` when the worker could not be reached |

When the name is unknown or `workers.toml` is not valid, every subcommand prints an object with `status`
(`validation_failed`) and `message`.

## `simulatte worker`

`simulatte worker --stdio` is the process that executes runs for the commands above. They start it themselves,
on your machine and on remote workers; you do not need to run it.
