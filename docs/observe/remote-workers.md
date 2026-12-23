# Remote workers

An experiment can run some or all of its replications on other machines. This page shows how to name a machine
as a worker, check it, prepare a project for it and run an experiment there, and what to do when a remote
replication fails.

You should have run an experiment locally first: see [Experiments and comparisons](experiments.md). You need:

- a Linux or macOS machine that you reach with `ssh`, without typing a password;
- [uv](https://docs.astral.sh/uv/) on that machine, or your agreement to let Simulatte install it;
- a project that is a uv project, with a `uv.lock`.

Simulatte copies the project to the worker, builds a Python environment there from the project's lock file,
and runs each replication in a fresh process. Nothing needs to be installed on the worker beforehand except uv.

## 1. Name the worker

Workers belong to you, not to a project, so they are listed in a file of your user account:
`~/.config/simulatte/workers.toml`. Set the environment variable `SIMULATTE_WORKERS` to use another path.

```toml
[workers.lab]
host = "lab-machine"    # what you would type after `ssh`
slots = 4               # replications that run there at the same time
```

| Key | Meaning | Default |
|---|---|---|
| `host` | The destination given to `ssh`. | required |
| `slots` | How many replications run on the machine at once. | 1 |
| `ssh_args` | A list of further arguments for `ssh`, such as `["-o", "ServerAliveInterval=15"]`. | none |
| `uv` | The path of uv on the machine. | found on `PATH`, in `~/.local/bin` or in `~/.cargo/bin` |
| `cache` | The directory Simulatte uses on the machine. | `~/.cache/simulatte` |
| `provision_timeout` | The seconds allowed for building one environment. | 600 |

A worker's name is made of letters, digits, `_`, `.` and `-`. The names of its slots, such as `lab-4`, have at
most 64 characters. The names `local` and `interactive`, and names that start with `local-`, are taken.

!!! warning "No credentials in `workers.toml`"
    The user, the port and the key of a machine come from your `~/.ssh/config`. A password, a token or a key
    path in `workers.toml` is refused, and so is a host written as `user:secret@host`.

Simulatte runs `ssh` without a terminal, so it cannot answer a prompt. Load your key into an SSH agent. It
forwards none of your shell's variables to the worker; a worker that needs credentials for a private package
index must have them in its own uv configuration.

## 2. Check the worker

`workers list` prints the name, the host and the slots of each worker of the file:

```bash
simulatte workers list
```

```text
lab  lab-machine  4
```

`workers check` connects to one worker, once, and installs nothing:

```bash
simulatte workers check lab
```

```text
worker lab (lab-machine)
  reachable: yes
  platform: Darwin arm64
  shell: /bin/zsh
  uv: 0.13.16
  cache: writable
```

| Line | A worker that can run replications shows |
|---|---|
| `reachable` | `yes`. With `no`, the next line is what `ssh` said, and the other lines are missing. |
| `platform` | the system and the processor of the machine; not Windows |
| `shell` | the login shell: `sh`, `bash`, `zsh` or `fish` |
| `uv` | a version. `missing` means uv was not found. |
| `cache` | `writable`: the check creates the directory if it is missing. With `not writable`, change `cache` in `workers.toml` or the directory's permissions. |

The command exits with 0 when the worker is ready, 1 when it is reachable and uv or the cache is not, and 2 when
it cannot be reached. If uv is missing, install it yourself, or let Simulatte ask:

```bash
simulatte workers setup lab --install-uv
```

The command prints the installer command it would run on the machine and asks for confirmation. Any answer but
`y` or `yes` installs nothing.

## 3. Prepare the project

A remote run needs a project that `uv sync --locked` can build:

- `pyproject.toml` and `uv.lock` are in the project's directory, and `uv.lock` is among the project's files: in
  a Git repository it is tracked, otherwise it is listed in `[tool.simulatte.bundle] include`.
- The lock contains `simulatte`, in the same minor version as the Simulatte you run the experiment with.
- A dependency given by a path lies inside the project's directory.
- The project's files, with its layouts, stay under 64 MiB.

The worker uses the Python version of the project's `.python-version` file, or without one the minor version of
your own Python. Write `3.14`, not `3.14.2`: a worker whose uv does not offer the exact patch version cannot
build the environment.

Simulatte checks all of this on your machine before it starts anything, and refuses the run with one of these
codes:

| Code | The problem |
|---|---|
| `missing_lock` | no `pyproject.toml` or `uv.lock`, or `uv.lock` is not among the project's files |
| `missing_simulatte_dependency` | the lock has no `simulatte` |
| `incompatible_simulatte` | the lock's `simulatte` has another minor version than yours |
| `path_dependency_outside_root` | a path dependency lies outside the project |
| `invalid_python_pin` | `.python-version` is not of the form `3.12` or `3.12.4` |
| `python_pin_outside_requires` | `.python-version` does not satisfy `requires-python` |
| `bundle_too_large` | the project's files exceed 64 MiB |

`examples/uv_project/` in the repository is a small project that passes these checks, with a path dependency
inside it.

## 4. Run the experiment

Name the workers in the experiment file, or on the command line:

```json
"workers": ["local", "lab"]
```

```bash
simulatte experiment run sweep.experiment.json --workers local,lab
```

`local` stands for the slots of your own machine. The replications are shared among all the slots named, and
the results come back to the project's `.simulatte` directory, where the statistics treat them like local ones.

The first replication on a worker takes longer: Simulatte copies the project and builds the environment. Both
are kept on the worker, and a file the worker already has is not sent again.

If replications of one configuration ran on different Python versions, as can happen between your machine and
a worker, the report flags the configuration as `mixed_runtime`.

## When a remote replication fails

A lost connection is not a failure. The replication is marked `lost` and started again, at most twice more, on
any free slot. A worker that cannot be reached is left alone for a while and tried again later.

The following end a replication as `failed`, and it is not retried:

| Code | Meaning |
|---|---|
| `uv_missing` | uv was not found on the worker. Run `simulatte workers setup NAME --install-uv`. |
| `provisioning_failed` | `uv sync` failed or passed `provision_timeout`. Raise the timeout if the first build is slow. |
| `bootstrap_failed` | The start on the worker failed, for example because the Python version is not available there. |
| `runtime_missing`, `runtime_changed` | The worker's copy of Simulatte or its environment is not what the request asked for. |

The message of the failure, with the end of what uv or the worker printed, is kept with the replication:
`simulatte experiment results RUN_ID --json` gives it as `error`.

## Clean a worker

Everything Simulatte writes on a worker is under its `cache` directory. To remove the project copies and
environments that no running replication uses:

```bash
simulatte workers prune lab --dry-run    # list them
simulatte workers prune lab
```

Run it when no experiment is using the worker. Deleting the whole directory is safe too: the next run copies
and builds again.

## Limits

- A Windows machine cannot be a worker. Starting remote runs from Windows is untested;
  [Running on Windows](../running-on-windows.md) says what works there.
- The login shell of the worker must be `sh`, `bash`, `zsh` or `fish`.
- Remote replications run on CPython, whichever interpreter you start the experiment with.
- Workers are the machines you list. There is no automatic discovery.

## See also

- [Command line](../reference/cli.md#simulatte-workers): the `workers` commands, their options and exit codes.
- [Experiment files and results](experiment-reference.md): replication states, retries and `mixed_runtime`.
