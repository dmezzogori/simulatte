# Models and runs

This page is the reference for a model declared with `@simulatte.model` and for the runs that `simulatte run`
and `simulatte studio` make of it: the decorator's arguments, the types a parameter can have, the stopping
rules, the files a run captures and how a run is repeated.

To write and run a first model, follow [Running a model](running-a-model.md). The options of the two commands
are in the [command-line reference](../reference/cli.md#simulatte-run).

## The decorator

```python
@simulatte.model(params=Params, horizon=600)
def build(env, layout, params): ...
```

*An excerpt: the declaration of a model. [Running a model](running-a-model.md) has a complete one.*

| Argument | Meaning | Default |
|---|---|---|
| `params` | A frozen dataclass. Each field is one parameter of the model. | required |
| `horizon` | The time at which a run ends. | none |
| `warmup` | The time from which KPIs are observed. Only with `horizon`, and less than it. | 0 |
| `stop` | A stopping rule, in place of `horizon`. | none |
| `time_unit` | A label for the unit of simulated time, such as `"min"`. | none |
| `inputs` | The data files the model reads, as paths relative to the project. | none |

Give exactly one of `horizon` and `stop`. The decorator does not wrap the function: it records the declaration
on it, and you can still call `build` yourself in an ordinary script.

A file can hold several decorated functions. Name the one to run as `model.py:build_name`.

## The build function

The build function receives three arguments and builds the model. It does not call `env.run`: the command that
runs the model advances the time and stops it.

| Argument | What it is |
|---|---|
| `env` | The `Environment` of the run, already seeded. |
| `layout` | `env.layout`, on which the model declares its network and places its components. |
| `params` | An instance of the `params` class, with the values of this run. |

## Parameters

Each field of the `params` class becomes one input of Studio's form and one `--param` of the command line.

| Field type | On the command line | Notes |
|---|---|---|
| `bool` | `true` or `false` | |
| `int` | a whole number | |
| `float` | a number | It must be finite. |
| `str` | the text | |
| `Literal[...]` | one of the choices | The choices are all of one type. |
| an `Enum` | the member's name | A default must be a member. |

Wrap a type in `Annotated` to constrain or describe it:

| Annotation | Meaning |
|---|---|
| `simulatte.Range(min, max)` | Inclusive bounds of a number. Either bound may be `None`. |
| `simulatte.Length(min, max)` | Inclusive bounds of the length of a string. |
| `simulatte.Description(text)` | A text shown under the input. |

A field without a default is required: the command line refuses a run without it, and Studio does not run the
model until the form is filled. Default factories are not supported.

A value of the wrong type, outside its range or not among the choices is refused before anything runs, and
`simulatte run` exits with 2.

## Stopping rules

| Declaration | The run stops |
|---|---|
| `horizon=120` | at time 120. Add `warmup=20` to observe KPIs from time 20 only. |
| `stop=FinitePopulation(arrivals=5, safety_limit=1000)` | when five units of work have arrived and all are completed. |
| `stop=FinitePopulation(cutoff=4, safety_limit=1000)` | when the work that arrived before time 4 is completed. |

`FinitePopulation` takes exactly one of `arrivals` and `cutoff`. `safety_limit` is the time at which a finite
run that has not finished is stopped as failed.

A model with a finite population tells the run which work is open through a `Population`;
`examples/studio_finite.py` in the repository is a complete one.

A run can replace the model's rule: with `--horizon`, `--warmup`, `--arrivals`, `--cutoff` and
`--safety-limit` on the command line, or with the stopping rule of Studio's Parameters form.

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

The table `[tool.simulatte.bundle]` of the project's `pyproject.toml` says which files belong to the model:

```toml
[tool.simulatte.bundle]
include = ["model.py", "helpers/*.py", "data/rates.json"]
exclude = ["scratch/**"]
python-path = ["."]
```

| Key | Meaning | Default |
|---|---|---|
| `include` | Patterns of files to capture. Required outside a Git repository. | none |
| `exclude` | Patterns of files to leave out. | none |
| <span class="nowrap">`python-path`</span> | The directories of the project from which the model's imports resolve. | `.`, and `src` when the project has one |

Imports of the model must resolve to captured files or to packages installed in the Python environment.

!!! warning "One program at a time uses a project's `.simulatte` directory"
    The results of a project's runs are kept in its `.simulatte` directory. Close Studio before you start
    `simulatte run` in the same project, and the other way round. Do not edit or move the files inside it.

## Repeat a run

Every run has a request id, printed by `simulatte run`. To run the same inputs again and check that the result
is the same, give the whole id:

```bash
simulatte run --reproduce 782c0a7c048507f34256b21283096ed759634a1330eb03ada202100cb8d6265f
```

The command uses the files captured by that request, not the files on disk now, and compares the new result
with the stored one. It exits with 1 if they differ.

A run is repeatable for what the simulation controls. Writes outside `env.artifacts_dir`, network calls, the
wall clock and random numbers that do not come from the environment's streams are outside that guarantee. The
separate process keeps runs from sharing imported modules; it is not a sandbox for code you do not trust.

## See also

- [Running a model](running-a-model.md): a model written and run step by step, and the Studio window.
- [Experiment files and results](../observe/experiment-reference.md): the same model run over many
  configurations and seeds.
- [Reproducibility](../observe/reproducibility.md): seeds, the digest and the manifest of a run.
