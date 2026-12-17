# Experiments and statistics

This page lists the experiments API: the definition of an experiment, the function that runs it, the report of
a finished run and the statistics the report is computed with. Use it to look up a field of a definition or a
method of the report.

An experiment runs several configurations of one model over the same replications.
[Experiments and comparisons](../observe/experiments.md) explains how to define and read one.

## Definition

An experiment names a model, its configurations and its replications. A definition is written in Python or
read from an `*.experiment.json` file.

::: simulatte.experiments.Experiment

::: simulatte.experiments.Configuration

::: simulatte.experiments.Grid

::: simulatte.experiments.Explicit

::: simulatte.experiments.LayoutVariant

::: simulatte.experiments.Replications

::: simulatte.experiments.experiment_type

::: simulatte.experiments.experiment_id

::: simulatte.experiments.load_experiment


## Running

::: simulatte.experiments.run

::: simulatte.experiments.expand

::: simulatte.experiments.ExperimentRun


## Reports

::: simulatte.experiments.results.ExperimentReport

::: simulatte.experiments.results.Row

::: simulatte.experiments.results.PairedRow

::: simulatte.experiments.results.Missing


## Statistics

Intervals and paired differences over one value per replication. The module uses the standard library only.

::: simulatte.statistics.summarize

::: simulatte.statistics.Estimate

::: simulatte.statistics.paired

::: simulatte.statistics.Paired

::: simulatte.statistics.bonferroni

::: simulatte.statistics.welch

::: simulatte.statistics.t_quantile
