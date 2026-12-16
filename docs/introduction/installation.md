# Installation

This page installs Simulatte and its optional extras, and runs one of the example scripts. After it you can go to
the [Quickstart](quickstart.md).

You need **Python 3.12 or later**. Simulatte runs on Linux, macOS and Windows.

## Install the package

With pip, in a virtual environment:

```bash
pip install simulatte
```

Or with [uv](https://docs.astral.sh/uv/), in a project:

```bash
uv init --bare   # makes a pyproject.toml; skip it in an existing project
uv add simulatte
```

## Extras

The base install runs every simulation: production control, intralogistics, the plant warehouse, KPIs, traces and
experiments. Three extras add what needs other packages:

| Extra | Adds | Install |
|---|---|---|
| `studio` | Studio, the viewer in your browser: `simulatte view` and `simulatte studio` | `pip install "simulatte[studio]"` |
| `plot` | the `plot_*` methods of the collectors, with Matplotlib | `pip install "simulatte[plot]"` |
| `rl` | the experimental Gymnasium wrapper, `SimulatteEnv` | `pip install "simulatte[rl]"` |
| `all` | the three above | `pip install "simulatte[all]"` |

With uv, write `uv add "simulatte[studio]"` and so on. The Quickstart uses the `studio` extra in its last step.

## Run an example

The example scripts are in the [`examples/` directory](https://github.com/dmezzogori/simulatte/tree/main/examples)
of the repository, not in the package. Download one into your project and run it:

```bash
curl -O https://raw.githubusercontent.com/dmezzogori/simulatte/main/examples/plant_mini.py
python plant_mini.py                    # with uv: uv run python plant_mini.py
```

```text
t = 10800 s; 11 orders issued, 10 completed
orders_due_completed 9 of 9 due in the window, orders_completed 10
late share 0.0, mean lateness 0.0 s
fleet A: utilisation 0.17
fleet B: utilisation 0.37
fleet C: utilisation 0.24
```

This script also records its run in `plant_mini.simtrace`. With the `studio` extra installed, open it:

```bash
simulatte view plant_mini.simtrace      # with uv: uv run simulatte view plant_mini.simtrace
```

## Windows

Simulatte runs natively on Windows, and the commands of this site work in PowerShell with few changes.
[Running on Windows](../running-on-windows.md) has the set-up and the differences.

## PyPy

Simulatte runs on PyPy 3.12, without the `plot` and `rl` extras. See [Running on PyPy](../running-on-pypy.md).

## Next

Write your first model in the [Quickstart](quickstart.md).
