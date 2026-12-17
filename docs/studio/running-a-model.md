# Running a model

Studio can run a model as well as play a recording. You describe the model's parameters once, in Python, and
then run it from the command line or from a form in the browser, where each run is recorded and played back as
it advances.

This page shows how to describe a model with `@simulatte.model`, run it with `simulatte run`, and run and edit
it with `simulatte studio`. You should have done the [quickstart](index.md). `simulatte run` needs only the core
package; `simulatte studio` needs the `studio` extra.

[Models and runs](model-reference.md) is the reference for what this page uses: the decorator's arguments, the
types a parameter can have, the stopping rules and the files a run captures.

## 1. Describe the model

Put the model in a build function and decorate it. Create an empty directory and write this in `model.py`. It is
the transport system of the quickstart, one line of five nodes with a source and a sink buffer, with the number
of vehicles and the rate of the pallets as parameters:

```python
from dataclasses import dataclass
from typing import Annotated

import simulatte
from simulatte.intralogistics import FleetKPIs
from simulatte.intralogistics.builders import build_simple_system


@dataclass(frozen=True)
class Params:
    vehicles: Annotated[int, simulatte.Range(1, 4), simulatte.Description("Vehicles of the fleet")] = 2
    interval: Annotated[float, simulatte.Range(10.0, 120.0), simulatte.Description("Mean time between pallets")] = 30.0


@simulatte.model(params=Params, horizon=600, time_unit="s")
def build(env, layout, params):
    """A fleet that carries pallets from a source buffer to a sink buffer."""
    system = build_simple_system(env, n_agvs=params.vehicles, layout=layout)
    FleetKPIs(system.fleet).attach(env)

    def arrivals():
        rng = env.rng("arrivals")
        while True:
            yield env.timeout(rng.expovariate(1 / params.interval))
            system.transfer()  # ask for one pallet to be carried from the source to the sink

    env.process(arrivals())
```

This block has no Run button: the model is run by the commands below, which start a process of their own.

The build function receives three arguments and builds the model. It does not run it:

- `env` is the `Environment` of the run, already seeded.
- `layout` is `env.layout`. Declare a transport network on it and place components with it, as in the
  how-to [Declare a network and place facilities](../intralogistics/how-to/declare-a-network.md). Here the
  builder declares the network.
- `params` is an instance of your `Params` class, with the values chosen for this run.

Attach collectors and start processes with `env.process`. Do not call `env.run`: the command that runs the
model advances the time and stops it, here at time 600, the `horizon` of the decorator.

`Params` is a frozen dataclass. Each field becomes one input of the form and one `--param` of the command
line; `Range` bounds its value and `Description` is the text shown under the input.

## 2. Run it from the command line

A run needs to know which files belong to the model. In a Git repository these are the tracked files. Outside
one, list them in a `pyproject.toml` beside the model:

```toml
[tool.simulatte.bundle]
include = ["model.py"]
```

Then run the model:

```bash
simulatte run model.py --param vehicles=3 --seed 17 --output run.simtrace
```

```text
succeeded: request 782c0a7c0485… attempt afe815f5f6cf… at /path/to/project/.simulatte/results/afe815f5f6cf…
```

The command prints both ids in full; they are cut here, and the attempt's id differs at every run. The run executes in a fresh process and its recording
is kept under `.simulatte/` in the project. `--output` also copies the recording where you ask, and you can open
it with `simulatte view run.simtrace`.

`--param NAME=VALUE` sets a parameter and `--seed N` the seed. Other options replace the model's stopping rule,
record the KPIs only, or bound the time of the run: the [command-line reference](../reference/cli.md#simulatte-run)
lists them all, with the exit codes.

A value outside its range is refused before anything runs:

```bash
simulatte run model.py --param vehicles=9
```

```text
vehicles: outside allowed range
```

## 3. Run it in Studio

```bash
simulatte studio model.py
```

Studio opens in your browser, runs the model once with its defaults and plays the recording. A model with a
required parameter is not run until you fill the form.

![Studio with the model of this page: the Parameters form with the inputs vehicles and interval, the seed and the stopping rule, and below it the map of the line with its two buffers, the parking area and the charging station](../assets/studio/studio-model.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from the program of this page, seed 0, at t = 300 s. -->

Above the viewer of the quickstart, Studio has one line of controls and the sections that open when you click
them:

- **Run**, **Cancel run** and **Rescan / retry**. Rescan looks for changed files and retries a model that
  failed to load.
- **Run history** lists the latest 20 finished runs. Select one to play it again.
- **Parameters** is the form of the picture: the model's parameters, the seed, the recording level, the
  stopping rule and the KPI keys. Typing starts nothing. **Apply and run** runs the model with the values of
  the form.
- **Layout** edits the positions, sizes and labels of the model's layout.
- **Experiments** and **Compare** are described in [Experiments and comparisons](experiments.md).
- **Run diagnostics**, under the sections, shows what the process of a run writes to its standard output and
  standard error while the page is open, for example what the model prints. Each entry names the revision and
  the attempt it comes from; older entries are dropped as new ones arrive.

While a run advances, the viewer plays what is recorded so far. **Follow live**, beside the speed, jumps to the
newest recorded instant and stays there; seeking or stepping returns to manual playback. The line beside
**Run diagnostics** reports the simulation time, the number of events and whether the worker process is alive.

Studio watches the project. When you save `model.py`, it cancels the run under way and runs the new version.
A model that fails to load, or a layout file that is not valid, stops new runs and keeps the last finished run
on screen.

When a run does not succeed, a line under the controls gives the revision and the status of its last attempt,
for example `Last attempt · revision 3 · validation_failed` when `build` raises an exception. It does not give
the error, and **Run diagnostics** has only what the model printed: run the model with `simulatte run`, which
prints the error.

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
from exactly what it used: the tracked files of a Git repository or the files that `include` lists, the data
files the model declares, and the layout file. [What a run captures](model-reference.md#what-a-run-captures) in
the reference gives the rules, and [Repeat a run](model-reference.md#repeat-a-run) shows how to run the same
inputs again.

!!! warning "One program at a time uses a project's `.simulatte` directory"
    Close Studio before you start `simulatte run` in the same project, and the other way round. Do not edit or
    move the files inside `.simulatte`.

## See also

- [Models and runs](model-reference.md): parameter types, stopping rules, captured files and repeating a run.
- [Experiments and comparisons](experiments.md): many runs of one model, and their statistics.
- [Record and replay a trace](../observe/traces.md): what a recording holds and the two recording
  levels.
- [Map sizes and positions](map-sizes-and-positions.md): declaring sizes and positions in Python instead of
  in the Layout section.
