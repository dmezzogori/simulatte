# Core

This page lists the objects every model uses: the environment, the parts of a shop floor, the runner, run
failures, stopping conditions and the `@model` decorator. Use it to look up a constructor, a method or an
attribute.

To learn how these objects work together, read [Concepts](../introduction/concepts.md) and the
[quickstart](../introduction/quickstart.md).

## Environment and runner

`Environment` is the simulation clock. It also carries the event bus, the entity registry, the random streams,
the layout, the KPI collectors and the log sinks. `Runner` repeats a model over several seeds.

::: simulatte.environment.Environment

::: simulatte.runner.Runner


## Shop floor

The parts of a production system. The [builders](utilities.md#builders) wire them together in one call;
[Production control](../guides/production-planning.md) describes the model.

::: simulatte.shopfloor.ShopFloor

::: simulatte.server.Server

::: simulatte.job.ProductionJob

::: simulatte.job.BaseJob

::: simulatte.job.JobType
    options:
      show_if_no_docstring: true

::: simulatte.router.Router

::: simulatte.psp.PreShopPool


## Extension points

What you pass to a `ShopFloor` to change how it counts work in process, what happens around an operation and
how materials are supplied.

::: simulatte.shopfloor.OperationHook

::: simulatte.shopfloor.Dispatcher

::: simulatte.shopfloor.WIPStrategy

::: simulatte.shopfloor.StandardWIPStrategy

::: simulatte.shopfloor.CorrectedWIPStrategy

::: simulatte.shopfloor.MaterialCoordinator


## Run failures

A model ends a run it cannot continue by calling `fail`, which raises a `RunFailure` of one of four kinds:
`invalid_decision`, `deadlock`, `battery_depleted` or `stalled`. After a failure every later `env.step()` or
`env.run()` raises it again, and `env.failure` holds it.

::: simulatte.failures.RunFailure

::: simulatte.failures.Diagnosis

::: simulatte.failures.fail

::: simulatte.failures.FailureKind


## Stopping conditions

A run ends at a time horizon or when a finite population of jobs has been served. A stopping condition is
given to [`@model`](#model-declarations) and applied by `simulatte run` and Studio; a script that calls
`env.run(until=...)` does not need one.

::: simulatte.stopping.Horizon

::: simulatte.stopping.FinitePopulation

::: simulatte.stopping.Population

::: simulatte.stopping.StopResult

::: simulatte.stopping.StoppingError


## Model declarations

`@model` declares a build function as a model that the command line and Studio can run: its parameters, its
horizon and its input files. [Running a model](../studio/running-a-model.md) shows how to use it.

::: simulatte.model.model

::: simulatte.model.Range

::: simulatte.model.Length

::: simulatte.model.Description

::: simulatte.model.get_model_spec

::: simulatte.model.ModelSpec

::: simulatte.model.ParameterSchema

::: simulatte.model.ParameterField
