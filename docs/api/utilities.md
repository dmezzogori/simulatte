# Builders and utilities

This page lists the system builders, the scenario description, the distributions and the log sinks. Use it to
look up a builder's arguments or a distribution's parameters.

## Builders

Each builder wires a shop floor, its servers, a router and a release policy on an environment and returns the
parts by name. The [quickstart](../introduction/quickstart.md) uses one.

::: simulatte.builders.build_immediate_release_system

::: simulatte.builders.build_lumscor_system

::: simulatte.builders.build_slar_system

::: simulatte.builders.build_slar_limit_system

::: simulatte.builders.build_draco_system

::: simulatte.builders.build_conwip_system

::: simulatte.builders.build_continuous_release_system

::: simulatte.builders.build_starvation_avoidance_system

::: simulatte.builders.build_focus_system


## Scenario

The shop and its demand, as the builders read them.

::: simulatte.scenario.Scenario

::: simulatte.scenario.ShopType
    options:
      show_if_no_docstring: true

::: simulatte.scenario.SkuFamily


## Distributions

A distribution is a description: `sampler(rng)` builds a sampler that draws from a stream of the environment,
and a component binds it with `env.bind`. A plain callable is accepted in its place, but the run manifest then
cannot describe it.

::: simulatte.distributions.Distribution

::: simulatte.distributions.Exponential

::: simulatte.distributions.Erlang

::: simulatte.distributions.TruncatedErlang

::: simulatte.distributions.LogNormal

::: simulatte.distributions.Uniform

::: simulatte.distributions.Deterministic

::: simulatte.distributions.PureJobShopRouting

::: simulatte.distributions.GeneralFlowShopRouting

::: simulatte.distributions.FlowShopRouting

::: simulatte.distributions.pure_job_shop_routing

::: simulatte.distributions.general_flow_shop_routing

::: simulatte.distributions.pure_flow_shop_routing

::: simulatte.distributions.arrival_rate_for_utilization

::: simulatte.distributions.twk_due_date

::: simulatte.distributions.RunningStats


## Log sinks

A sink writes the environment's log events, and at `DEBUG` its domain events, as text, JSON lines, SQLite
rows or an in-memory history. The [logging tutorial](../tutorials/logging.md) shows them.

::: simulatte.logsinks.LogSink

::: simulatte.logsinks.TextSink

::: simulatte.logsinks.JsonSink

::: simulatte.logsinks.SQLiteSink

::: simulatte.logsinks.HistorySink

::: simulatte.logsinks.LEVELS
