# Core API

The core of Simulatte is a small set of cooperating objects: `Environment` drives the SimPy
clock and carries the event bus and the log sinks; `ShopFloor` is the central orchestrator that tracks WIP, routes
jobs, and fires hooks; `ProductionJob` represents a unit of work that moves through a sequence
of `Server` resources via the `Router`; `PreShopPool` holds jobs before they are released to
the floor; and `Runner` repeats multiple simulation replications with independent random seeds.
See the [architecture diagram](../introduction/architecture.md) for how these objects interact.

## Core objects

::: simulatte.environment.Environment
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.shopfloor.ShopFloor
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.server.Server
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.job.ProductionJob
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.router.Router
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.psp.PreShopPool
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.runner.Runner
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

## Run failures

A model ends a run it cannot continue with `fail(env, kind, message, diagnosis)` (exported as `simulatte.fail`), which
raises a `RunFailure` (exported as `simulatte.RunFailure`) with one of four kinds: `invalid_decision`, `deadlock`,
`battery_depleted` or `stalled`. The `Diagnosis` names the instant and the vehicles, missions, positions and resources
involved; `fail` emits `run.failed` with it when a subscriber wants the event, and trace recorders report the run as
`failed`. A failure raised inside a SimPy process reaches `env.run()` with the same kind, message and diagnosis. After
the failure nothing more happens: every later `env.step()` or `env.run()` raises it again, and no settle pass runs,
even if the code that reported it caught it. A `RunFailure` raised without `fail` is reported by the step it reaches,
under `env.run()`, manual stepping and managed runs alike, but only then: the cleanup code it passes on its way there
runs first, as for any other error. Raise failures with `fail`.

`env.at_settle(callback, *, describe=None)` runs `callback` once the events of each instant are processed, before time
advances. A callback that schedules an event at the current instant gets another pass after it; more than
`env.settle_limit` (default 1000, settable until activation) passes at one instant fail the run as `stalled`, whether or
not the state changed between them. `describe` returns a map that the `stalled` diagnosis adds to its detail. A stop
event of `env.run(until=t)` ends the run before the pass at `t`; the pass runs when the run continues, which needs
`simpy>=4.1.2`. Without a callback, stepping costs what it did before. The intralogistics `Coordinator` registers one
callback, its decision round (see [Decision slots](../intralogistics/explanation/decision-round.md)); `env.failure` holds the `RunFailure` that
ended a run.

::: simulatte.failures.RunFailure
    options:
      heading_level: 3
      members: false

::: simulatte.failures.Diagnosis
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.failures.fail
    options:
      heading_level: 3

## Extension points

::: simulatte.shopfloor.OperationHook
    options:
      heading_level: 3
      members: false

::: simulatte.shopfloor.WIPStrategy
    options:
      heading_level: 3
      members: false

::: simulatte.shopfloor.StandardWIPStrategy
    options:
      heading_level: 3
      members: false

::: simulatte.shopfloor.CorrectedWIPStrategy
    options:
      heading_level: 3
      members: false

::: simulatte.shopfloor.Dispatcher
    options:
      heading_level: 3
      members: false

## Collectors

Built-in collectors on the event bus (`simulatte.collectors`). Each is bound to its owner (a shop floor or a server) and
attached with `collector.attach(env)`; every `ShopFloor` attaches an `EMACollector` as `shopfloor.metrics` unless built
with `default_metrics=False`.

::: simulatte.collectors.EMACollector
    options:
      heading_level: 3
      members: false

::: simulatte.collectors.ShopFloorTimeSeries
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.collectors.CurrentWorkloadCollector
    options:
      heading_level: 3
      members: false

::: simulatte.collectors.ServerTimeSeries
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.collectors.ShopFloorKPIs
    options:
      heading_level: 3
      members: false
