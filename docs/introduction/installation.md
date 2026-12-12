# Installation

Simulatte requires **Python 3.12 or later** (CI tests CPython 3.12–3.15 and PyPy 3.12).

Install from PyPI with pip:

```bash
pip install simulatte
```

Or with [uv](https://docs.astral.sh/uv/):

```bash
uv init --bare   # `uv add` needs a project: this makes a pyproject.toml, skip it in an existing one
uv add simulatte
```

The base install includes production and intralogistics simulation, collectors, traces, and `Runner`.
Plotting, reinforcement learning and the Studio viewer are optional:

```bash
pip install "simulatte[plot]"    # Collector plot_* methods and plotting examples
pip install "simulatte[rl]"      # Experimental SimulatteEnv Gymnasium wrapper
pip install "simulatte[studio]"  # The viewer: `simulatte view` opens a recorded trace in the browser
pip install "simulatte[all]"     # plot, rl and studio
```

With uv, use `uv add "simulatte[plot]"`, `uv add "simulatte[rl]"`, `uv add "simulatte[studio]"`, or `uv add "simulatte[all]"`.
Starting in 0.13, existing applications that plot or use `SimulatteEnv` must select the corresponding extra.
Collecting time series and KPIs does not require plotting dependencies.

**Run an example.** The example scripts are not part of the package. Download one from the `examples/` directory of the [repository](https://github.com/dmezzogori/simulatte/tree/main/examples) into your project, or copy it from a checkout, and run it with `python` (with uv, `uv run python plant_reference.py`). A trace that a script records opens with `uv run simulatte view <file>.simtrace` (`simulatte view <file>.simtrace` in an activated environment), which needs the `studio` extra.

## Windows

Simulatte runs natively on Windows. CI runs there, with CPython 3.12, 3.14 and 3.15, the intralogistics tests (the plant's among them), the layout tests, the tests that execute the documentation's examples (`record.py` below among them), the plant examples as scripts and the PowerShell commands of the [plant tutorial](../tutorials/plant-warehouse.md#on-windows) for a checkout; the execution, experiment and Studio tests run there with CPython 3.14 and 3.15. The installer, `winget`, `py -3.12 -m venv` and `Set-ExecutionPolicy` commands below are not run in CI. The commands below are for PowerShell; the others on this page work in it unchanged. Remote workers are the exception: Windows is never a remote host, and SSH workers from a Windows coordinator are untested (see [Remote Workers](../guides/remote-workers.md)).

Install [uv](https://docs.astral.sh/uv/), which also installs the Python interpreters it needs:

```powershell
winget install --id=astral-sh.uv -e
# or
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new PowerShell window so that `uv` is on the path, then make a project and add Simulatte with the Studio viewer:

```powershell
mkdir simulatte-project
cd simulatte-project
uv init --bare --python 3.12
uv add "simulatte[studio]"
```

`--bare` makes `pyproject.toml` alone. A plain `uv init` (current uv) also makes a `src` package with a build system, and a project that deletes that package no longer runs.

`uv run` uses the project's virtual environment without activating it. To work with `pip` and an activated environment instead:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install "simulatte[studio]"
```

If PowerShell refuses to run `Activate.ps1` because scripts are disabled, allow the scripts of your own account once with `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

**Run an example.** Download a script from the `examples/` directory of the [repository](https://github.com/dmezzogori/simulatte/tree/main/examples) into the project, or copy it from a checkout, and run it:

```powershell
Copy-Item <checkout>\examples\plant_reference.py .
uv run python plant_reference.py
```

**Record a run.** Attach a `TraceRecorder` to the environment before it runs and close the environment afterwards (a `with` block does it); [Events, Traces & KPIs](../guides/events-and-traces.md#6-recording-a-trace) describes the recording. Write this to `record.py`:

```python
from simulatte import Environment, Trace, TraceRecorder
from simulatte.builders import build_immediate_release_system
from simulatte.scenario import Scenario

with Environment(seed=7) as env:
    build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
    TraceRecorder(env, "run.simtrace")
    env.run(until=200)

trace = Trace.open("run.simtrace")
print(trace.level, trace.outcome, trace.verify())  # full completed True
```

```powershell
uv run python record.py
```

**Open Studio.** The viewer serves `127.0.0.1` and opens your browser; Ctrl-C stops it (`--no-browser` prints a one-use link instead):

```powershell
uv run simulatte view run.simtrace
```

The [plant tutorial](../tutorials/plant-warehouse.md#on-windows) gives the same path for the plant warehouse.

What differs from the POSIX commands in these pages:

| POSIX | PowerShell |
|---|---|
| `source .venv/bin/activate` | `.venv\Scripts\Activate.ps1` |
| `export NAME=value` | `$env:NAME = "value"` |
| `cp a b` | `Copy-Item a b` |
| a command continued with `\` at the end of a line | continued with a backtick `` ` `` at the end of a line, or written on one line |
| `/tmp/file` | a relative path, or `$env:TEMP\file` |

A path in a command accepts `/` or `\`. Python source that opens a text file should pass `encoding="utf-8"`: from Python 3.15 UTF-8 is the default encoding on Windows, and in 3.12 to 3.14 the default is the system's code page. Simulatte reads and writes its own files as UTF-8 or as bytes, and the scripts in `benchmarks/` that bound a run by wall-clock time (`plant_load.py`, `plant_deadlock_survey.py`, `plant_policy_safety.py`, `plant_reference_table.py`, `plant_realistic_seeds.py`, `layout_safety.py` and `lane_safety.py`) run on POSIX only.

Once installed, continue with [Basic Usage](basic-usage.md) for your first simulation.
