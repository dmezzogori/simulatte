# Running on Windows

This page sets up Simulatte on Windows with PowerShell and lists what differs from the POSIX commands used on
the rest of the site. After it you can follow every page of the site on Windows.

Simulatte runs natively on Windows: you need no WSL. You need PowerShell and an internet connection.

## Install uv and make a project

Install [uv](https://docs.astral.sh/uv/), which also installs the Python interpreters it needs:

```powershell
winget install --id=astral-sh.uv -e
# or
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new PowerShell window, so that `uv` is on the path. Then make a project and add Simulatte with the Studio
viewer:

```powershell
mkdir simulatte-project
cd simulatte-project
uv init --bare --python 3.12
uv add "simulatte[studio]"
```

`--bare` makes `pyproject.toml` alone. A plain `uv init` also makes a `src` package with a build system, which
these pages do not use.

`uv run` uses the project's virtual environment without activating it:

```powershell
uv run python my_model.py
uv run simulatte view run.simtrace
```

## With pip instead of uv

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install "simulatte[studio]"
```

If PowerShell refuses to run `Activate.ps1` because scripts are disabled, allow the scripts of your own account
once with `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Run an example

Download a script from the
[`examples/` directory](https://github.com/dmezzogori/simulatte/tree/main/examples) of the repository into the
project, or copy it from a checkout, and run it:

```powershell
Copy-Item <checkout>\examples\plant_mini.py .
uv run python plant_mini.py
uv run simulatte view plant_mini.simtrace
```

The viewer serves `127.0.0.1` and opens your browser. Ctrl-C stops it.

## What differs from the POSIX commands

| POSIX | PowerShell |
|---|---|
| `source .venv/bin/activate` | `.venv\Scripts\Activate.ps1` |
| `export NAME=value` | `$env:NAME = "value"` |
| `cp a b` | `Copy-Item a b` |
| `curl -O <url>` | `Invoke-WebRequest <url> -OutFile <file>` |
| a command continued with `\` at the end of a line | continued with a backtick `` ` `` at the end of a line, or written on one line |
| `/tmp/file` | a relative path, or `$env:TEMP\file` |

A path in a command accepts `/` or `\`.

!!! warning "Pass `encoding=\"utf-8\"` when your own code opens a text file"
    Up to Python 3.14 the default encoding on Windows is the system's code page, not UTF-8. Simulatte reads and
    writes its own files as UTF-8 or as bytes, so this concerns only the files your code opens.

## What does not run on Windows

- **Remote workers.** A Windows machine cannot be a remote worker, and driving SSH workers from Windows is
  untested. Local experiments run. See [Remote workers](observe/remote-workers.md).
- **Some benchmark scripts.** `lane_safety.py`, `layout_safety.py`, `plant_deadlock_survey.py`, `plant_load.py`
  and `plant_policy_safety.py` in `benchmarks/` stop a run with a POSIX signal and run on Linux and macOS only.
