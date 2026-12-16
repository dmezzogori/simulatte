# Guides

Guides explain the concepts and architecture behind each domain in Simulatte. They are not step-by-step tutorials — those live in [Tutorials](../tutorials/index.md) — but conceptual explanations of how the pieces fit together and why they are designed the way they are.

- [Production Planning & Control](production-planning.md): how jobs flow through the job-shop model — PreShopPool, release policies, Server dispatching, WIP tracking, and the ShopFloor orchestrator.
- [Intralogistics](../intralogistics/index.md): pallet transport by AGV fleets — the layout's network, the vehicles and their states and battery, traffic control, motion and routing, and the fleet's KPIs.
- [Pallets, positions and missions](../intralogistics/explanation/pallets-holders-missions.md): pallets and positions, holders and their services in phases, `Buffer`, missions and their states, the `Fleet` commands and their rules, parking and charging places and the station queue.
- [Decision slots, the coordinator and the controller](../intralogistics/explanation/decision-round.md): the decision round, triggers, the three slots and `Wait`, the view, the stock slots, invalid decisions and run failures, and the extension points of a layer above.
- [The plant warehouse model](plant.md): the plant of `simulatte.intralogistics.plant` — its configuration and JSON form, the sizer, geometry and node ids, the fixed rules, the slots and their view, the demand and its trace, the KPIs, failures, experiments, and the known limits of its traffic.
- [Events, Traces & KPIs](../observe/events-and-kpis.md): the event bus and catalog, RNG streams and activation, the semantic digest and run manifest, trace recording and reading, KPI collectors and logging sinks.
- [The Studio map](studio-map.md): how Studio draws an intralogistics recording as a map, its sprites and three levels of detail, and how to declare vehicle sizes and facility positions.
- [Experiments & Comparisons](../observe/experiments.md): experiment files and the Python API, seeds and common random numbers, replication-level statistics, paired comparisons, replays and retention.
- [Remote Workers](../observe/remote-workers.md): `workers.toml`, `simulatte workers`, uv provisioning, bundles, the remote cache and their limits.
- [Reinforcement Learning](reinforcement-learning.md): the experimental Gymnasium wrapper for wrapping Simulatte simulations as RL environments.
- [Troubleshooting](troubleshooting.md): solutions to common gotchas when building and running Simulatte simulations.
