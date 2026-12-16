# Running a model

Studio can run a model as well as play a recording. You describe the model's parameters once, in Python, and
then run it from the command line or from a form in the browser, where each run is recorded and played back as
it advances.

This page shows how to describe a model with `@simulatte.model`, run it with `simulatte run`, and run and edit
it with `simulatte studio`. You should have done the [quickstart](index.md). `simulatte run` needs only the core
package; `simulatte studio` needs the `studio` extra.

## 1. Describe the model

Put the model in a build function and decorate it. Write this in `model.py`:

```python
from dataclasses import dataclass
from typing import Annotated

import simulatte
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.scenario import Scenario


@dataclass(frozen=True)
class Params:
    servers: Annotated[int, simulatte.Range(1, 16), simulatte.Description("Servers of the shop")] = 5


@simulatte.model(params=Params, horizon=120)
def build(env, layout, params):
    """A job shop that releases every job on arrival."""
    system = build_immediate_release_system(env=env, scenario=Scenario.pure_job_shop(n_servers=params.servers))
    ShopFloorKPIs(system.shop_floor).attach(env)
```

The build function receives three arguments and builds the model. It does not run it:

- `env` is the `Environment` of the run, already seeded.
- `layout` is `env.layout`. Declare a transport network on it and place components with it, as in the
  [layout guide](../guides/layout.md).
- `params` is an instance of your `Params` class, with the values chosen for this run.

Attach components and start processes with `env.process`. Do not call `env.run`: the command that runs the
model advances the time and stops it.

The decorator does not wrap the function. It records the parameters and the stopping rule, and you can still
call `build` yourself in an ordinary script.

### Parameters

`params` is a frozen dataclass. Each field becomes one input of the form and one `--param` of the command
line.

| Field type | Notes |
|---|---|
| `bool`, `int`, `float`, `str` | A float must be finite. |
| `Literal[...]` | The choices, all of one type. |
| an `Enum` | The command line takes the member's name. A default must be a member. |

Wrap a type in `Annotated` to constrain or describe it:

| Annotation | Meaning |
|---|---|
| `simulatte.Range(min, max)` | Inclusive bounds of a number. Either bound may be `None`. |
| `simulatte.Length(min, max)` | Inclusive bounds of the length of a string. |
| `simulatte.Description(text)` | A text shown under the input. |

A field without a default is required. Default factories are not supported.

### The stopping rule

Give the decorator exactly one of `horizon` and `stop`:

| Argument | The run stops |
|---|---|
| `horizon=120` | at time 120. Add `warmup=20` to observe KPIs from time 20 only. |
| `stop=FinitePopulation(arrivals=5, safety_limit=1000)` | when five units of work have arrived and all are completed. |
| `stop=FinitePopulation(cutoff=4, safety_limit=1000)` | when the work that arrived before time 4 is completed. |

`safety_limit` is the time at which a finite run that has not finished is stopped as failed. A model with a
finite population tells the run which work is open through a `Population`; `examples/studio_finite.py` in the
repository is a complete one.

The decorator also takes `time_unit`, a label such as `"min"`, and `inputs`, the data files the model reads
(see [What a run captures](#what-a-run-captures)).

## 2. Run it from the command line

A run needs to know which files belong to the model. In a Git repository these are the tracked files. Outside
one, list them in a `pyproject.toml` beside the model:

```toml
[tool.simulatte.bundle]
include = ["model.py"]
```

Then run the model:

```bash
simulatte run model.py --param servers=3 --seed 17 --output run.simtrace
```

```text
succeeded: request a04c06e5cfd1… attempt dec38f4b322b… at /path/to/project/.simulatte/results/dec38f4b322b…
```

The run executes in a fresh process and its recording is kept under `.simulatte/` in the project. `--output`
also copies the recording where you ask, and you can open it with `simulatte view run.simtrace`.

| Option | Meaning |
|---|---|
| `--param NAME=VALUE` | Set a parameter. Repeat it for each one. |
| `--seed N` | The seed of the run. The default is 0. |
| `--horizon T`, `--warmup T` | Replace the model's horizon and warm-up. |
| `--arrivals N` or `--cutoff T`, with `--safety-limit T` | Stop on a finite population instead. |
| `--level kpi` | Record the KPIs only. The default, `full`, records every event and state. |
| `--kpi KEY` | Record this KPI only. Repeat it for each one. |
| `--timeout SECONDS` | Stop the attempt after this wall-clock time, preparation included. |
| `--output PATH` | Copy the recording to `PATH`. An existing file is never replaced. |
| `--json` | Print one JSON object with the status, the request id and the paths. |
| `--project DIR`, `--layout PATH` | Choose the project directory and its layout file. |

A file with several decorated models is run as `model.py:build_name`. The command exits with 0 when the run
succeeds, 2 when the inputs are invalid, 1 when the run fails and 130 when it is cancelled.

A value outside its range is refused before anything runs:

```bash
simulatte run model.py --param servers=40
```

```text
servers: outside allowed range
```

## 3. Run it in Studio

```bash
simulatte studio model.py
```

Studio opens in your browser, runs the model once with its defaults and plays the recording. A model with a
required parameter is not run until you fill the form.

![Studio with a model: the Parameters form open above the scene, with the input of the parameter servers and the seed, recording level and stopping rule of the run](../assets/studio/studio-model.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from the program of this page, seed 0, at t = 60. -->

Above the viewer of the quickstart, Studio has one line of controls and five sections that open when you click
them:

- **Run**, **Cancel run** and **Rescan / retry**. Rescan looks for changed files and retries a model that
  failed to load.
- **Run history** lists the latest 20 finished runs. Select one to play it again.
- **Parameters** is the form of the picture: the model's parameters, the seed, the recording level, the
  stopping rule and the KPI keys. Typing starts nothing. **Apply and run** runs the model with the values of
  the form.
- **Layout** edits the positions, sizes and labels of the model's layout.
- **Experiments** and **Compare** are described in [Experiments and comparisons](experiments.md).

While a run advances, the viewer plays what is recorded so far. **Follow live**, beside the speed, jumps to the
newest recorded instant and stays there; seeking or stepping returns to manual playback. The line under the
controls reports the simulation time, the number of events and whether the worker process is alive.

Studio watches the project. When you save `model.py`, it cancels the run under way and runs the new version.
A model that fails to load, or a layout file that is not valid, stops new runs and keeps the last finished run
on screen.

Options of `simulatte run` that set a run's inputs (`--param`, `--seed`, the stopping options, `--level`,
`--kpi`) are accepted by `simulatte studio` too and fill the form. `--port N` fixes the port and `--no-browser`
prints a link instead of opening the browser.

### Edit the layout

The **Layout** section changes where things are drawn and, for a model that reads its layout, where they are.

- Select handles in the list or on the draft canvas, with Shift for several, and drag them, or type a move or
  a rotation.
- **Validate layout** checks the draft without running the model.
- **Apply layout** saves the layout file. A change that the simulation reads runs the model again; a change of
  presentation only, such as a label or a colour, updates the view of the same run.
- **Reset** on a value removes your override, and the value is again the one from the code or the automatic
  placement.
- **Undo layout** and **Redo layout** work on the changes of this browser tab.

## What a run captures

`simulatte run` and `simulatte studio` run a copy of your project's files, so that a run can be repeated later
from exactly what it used.

- **Source files.** In a Git repository, the tracked files, as they are on disk, uncommitted changes included.
  A new file that is not tracked yet must be listed in `include`. Outside Git, only the files that `include`
  lists.
- **Data files.** Declare the data a model reads with `inputs=("data/rates.json",)` in the decorator, and read
  it inside `build`, relative to the model file: `Path(__file__).parent / "data/rates.json"`. Reading declared
  data at import time is refused.
- **The layout file**, `layout.json` in the project unless `--layout` names another.

```toml
[tool.simulatte.bundle]
include = ["model.py", "helpers/*.py", "data/rates.json"]
exclude = ["scratch/**"]
python-path = ["."]
```

Imports of the model must resolve to captured files or to packages installed in the Python environment.

!!! warning "One program at a time uses a project's `.simulatte` directory"
    Close Studio before you start `simulatte run` in the same project, and the other way round. Do not edit or
    move the files inside `.simulatte`.

### Repeat a run

Every run has a request id, printed by `simulatte run`. To run the same inputs again and check that the result
is the same:

```bash
simulatte run --reproduce a04c06e5cfd13c7b0ed97be0640c5ca4d5e74102bb56e881b1ca0285a65b9acb
```

The command uses the files captured by that request, not the files on disk now, and compares the new result
with the stored one. It fails if they differ.

A run is repeatable for what the simulation controls. Writes outside `env.artifacts_dir`, network calls, the
wall clock and random numbers that do not come from the environment's streams are outside that guarantee. The
separate process keeps runs from sharing imported modules; it is not a sandbox for code you do not trust.

## See also

- [Experiments and comparisons](experiments.md): many runs of one model, and their statistics.
- [Events, traces and KPIs](../guides/events-and-traces.md): what a recording holds and the two recording
  levels.
- [Map sizes and positions](map-sizes-and-positions.md): declaring sizes and positions in Python instead of
  in the Layout section.
