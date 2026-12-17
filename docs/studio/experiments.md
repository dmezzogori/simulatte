# Experiments and comparisons in Studio

An experiment runs one model over several configurations, each with several replications, and compares them.
Studio starts experiments, shows their statistics as they complete, and plays two recordings side by side.

This page shows how to run an experiment from Studio, read its results and compare two runs. You need a model
that runs in Studio, as in [Running a model](running-a-model.md). The statistics themselves, the experiment
file and the command line are in the [experiments page](../observe/experiments.md).

## 1. Define the experiment

An experiment is a file named `*.experiment.json` in the project. This one runs the model of
[Running a model](running-a-model.md) with 1, 2 and 3 vehicles, five replications each:

```json
{
  "schema": 1,
  "name": "vehicles",
  "model": "model.py",
  "replications": {"count": 5, "base_seed": 0},
  "configurations": {"grid": {"vehicles": [1, 2, 3]}},
  "level": "full"
}
```

Save it as `vehicles.experiment.json` beside `model.py`. Studio lists the experiment files that belong to the
project: in a Git repository the tracked ones, otherwise those that `include` matches.

```toml
[tool.simulatte.bundle]
include = ["model.py", "*.experiment.json"]
```

`"level": "full"` records every event of every replication, so that each can be played. The default, `"kpi"`,
records the KPIs only and takes far less space.

You can also write the file from Studio. Open **Experiments**, press **New experiment** and fill the form: the
name, the replications and base seed, the values of each parameter separated by commas, the stopping rule and
the recording level. **Save** writes `<name>.experiment.json` into the project.

## 2. Start it

```bash
simulatte studio model.py
```

Open **Experiments**, choose the file and press **Start**. The table lists the run with its state (`running`,
`paused`, `completed`, `failed` or `cancelled`) and its replications counted by state. Replications run in the
background, several at a time: **Worker pool** shows the slots and what each is running.

Editing the model or its parameters while an experiment runs starts a new interactive run and leaves the
experiment alone: an experiment keeps the files it started with.

Each run has **Cancel**, **Resume** when it is paused, **Start again** and **Delete**.

## 3. Read the results

Click the name of a run.

![The Experiments section of Studio with a completed run: its three configurations, and a table of KPIs with mean, half-width and state for each configuration and the differences against a baseline](../assets/studio/studio-experiments.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from the model of running-a-model.md and the experiment of this page (base seed 0). -->

The table has one row for each configuration and KPI: the number of replications `n`, the mean over the
replications, the half-width of its confidence interval and a state.

| State | Meaning |
|---|---|
| `ok` | At least two replications, with different values. |
| `degenerate` | All replications gave the same value. The interval has zero width, which is not evidence of precision. |
| `insufficient` | Fewer than two replications. No interval is shown. |

Three controls change what the table shows:

- **Level** is the confidence level, 0.95 by default.
- **Bonferroni** widens the intervals so that the level holds for all rows of the table together. The line
  above the table always says which of the two it shows.
- **Baseline** adds, for every other configuration, the difference from the baseline with its own interval.
  Differences are paired by replication: replication 3 of one configuration is compared with replication 3 of
  the other, which ran with the same seed.

**Missing pairs** lists the replications that have no result, with their status and error. They are left out of
every mean and difference, and are never replaced.

In the picture, one replication is `reused`: its inputs equal those of a run that Studio had already made, so
the stored result is used.

## 4. Look at single replications

**Replications** lists every replication with its status. **Open** loads a finished one in the viewer, like
any recording.

**Charts** draws two kinds of plot from recorded KPI series:

- **Overlay selected** draws one KPI of up to eight replications, ticked in the list, on one time axis.
- **Welch plot** averages one KPI over the replications of a configuration and smooths it with a moving
  average whose window you choose. Use it to choose a warm-up; see
  [Choose a warm-up](../observe/experiments.md#choose-a-warm-up).

## 5. Compare two recordings side by side

Open **Compare**. Choose an experiment run, or keep **Interactive runs only**, then a recording for **Side A**
and one for **Side B**.

![The Compare section with two recordings side by side at the same time: the line of the model with two vehicles on the left and with one vehicle on the right](../assets/studio/studio-compare.png)

<!-- Made by scripts/docs/studio_screenshots.mjs: side A is the interactive run of the model (2 vehicles, seed 0), side B replication 3 of the experiment's configuration vehicles=1, both at t = 300 s. -->

Both sides run on one clock. **Play both**, the step buttons, the speed and the slider act on the two
together, and a recording that is shorter than the other holds its last instant. The main viewer below is not
affected. **Close compare** removes the two scenes.

A replication recorded at level `kpi` has no events to play. Choose it and press **Replay at full level**:
Studio runs the same inputs again with full recording and checks the new run against the stored result. The
replay is then labelled **verified replay**, or **unverified replay** with the reason, for example a different
version of a dependency. Unverified replays are hidden from the lists until you tick **Include unverified
replays**.

## See also

- [Experiments and comparisons](../observe/experiments.md): the experiment file in full, the Python API, how the
  intervals are computed, replays and deleting old runs.
- [Remote workers](../observe/remote-workers.md): running replications on other machines.
