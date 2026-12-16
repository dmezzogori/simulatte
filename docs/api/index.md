# API reference

This reference lists the public classes and functions of Simulatte with their signatures, arguments and
members. Use it to look a name up once you know what you are looking for. To learn a part of the library, start
from its section of the site: each page below links to it.

Each entry shows the public members that have a description. The rules of a subsystem (when a decision is
invalid, how a KPI is computed, what an event carries) are stated in the reference pages of its section, and
the entries here link to them.

!!! warning "The API is not stable yet"
    Simulatte is under active development. A release may change any name on these pages; the
    [changelog](../development/changelog.md) says what changed.

## Pages

| Page | What it lists |
|------|---------------|
| [Core](core.md) | `Environment`, the shop floor, servers, jobs, the pre-shop pool, `Runner`, run failures, stopping conditions and `@model` |
| [KPIs and collectors](kpis-and-collectors.md) | `KPI`, `Collector`, observation windows and the collectors of a shop floor |
| [Events and traces](events-and-traces.md) | events and the bus, entities, random streams, the digest, the manifest, `TraceRecorder` and `Trace` |
| [Release policies](release-policies.md) | the policies that release jobs from the pre-shop pool, and their triggers |
| [Dispatching rules](dispatching-rules.md) | the priority rules of a server's queue |
| [Builders and utilities](utilities.md) | the system builders, `Scenario`, distributions and log sinks |
| [Experiments and statistics](experiments.md) | experiment definitions, `run`, reports and the statistics behind them |
| [Execution](execution.md) | the run store, slots and remote workers |
| [Layout](layout.md) | `Layout`, networks, handles and placement |
| [Intralogistics](intralogistics.md) | fleets, holders, the coordinator, traffic, routing, metrics and the plant warehouse |
| [Experimental](experimental.md) | the Gymnasium wrapper |


## Imports

The names you need most often are exported from the top-level package:

```python
from simulatte import Environment, Runner, TraceRecorder, Trace, KPI, Collector, RunFailure, fail, model
```

Component classes are imported from their modules (`simulatte.shopfloor.ShopFloor`, `simulatte.server.Server`).
Every intralogistics name is exported from `simulatte.intralogistics`, every layout name from `simulatte.layout`
and every name of the plant warehouse from `simulatte.intralogistics.plant`.

The command line has [its own reference](../reference/cli.md), and so have the
[events](../reference/events.md).
