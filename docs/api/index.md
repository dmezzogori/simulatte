# API Reference

This section is auto-generated from docstrings using [mkdocstrings](https://mkdocstrings.github.io/).
For narrative walkthroughs of how the pieces fit together, see the
[Tutorials](../tutorials/index.md) and [Guides](../guides/index.md).

- [**Core**](core.md) — Core simulation objects: `Environment`, `ShopFloor`, `Server`, `ProductionJob`, `Router`, `PreShopPool`, `Runner`, and the `ShopFloor` extension points.
- [**Release Policies**](release-policies.md) — Release policies that control when jobs are admitted to the shop floor: `LumsCor`, `Slar`, `SlarLimit`, `Draco`, `ConWIP`, `ContinuousRelease`, starvation avoidance, and event triggers.
- [**Dispatching Rules**](dispatching-rules.md) — Priority rules applied at each workstation queue: stateless rules (SPT, EDD, …), parameterized rules, and system-state rules (Focus).
- [**Intralogistics**](intralogistics.md) — Pallet, AGV fleet and material-transport API: layout graph, routing, traffic control, vehicles, pallets and buffers, missions, the coordinator and its decision slots, and metrics.
- [**Events & Traces**](events-and-traces.md) — The event bus and catalog, entities, RNG streams, the semantic digest, `Provenance` and the run manifest, `TraceRecorder` and `Trace`, and the `KPI` and `Collector` framework.
- [**Utilities**](utilities.md) — Builder functions for quick system setup, statistical distribution helpers, and the log sinks.
- [**Experimental**](experimental.md) — Unstable Gymnasium RL wrapper (`SimulatteEnv`); API subject to change without notice.
