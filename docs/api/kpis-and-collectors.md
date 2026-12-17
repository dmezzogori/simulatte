# KPIs and collectors

This page lists the KPI framework and the collectors of a shop floor. Use it to look up what a collector
produces and how to write one of your own.

A collector subscribes to the event bus, measures over an observation window and is attached with
`collector.attach(env)`. Collectors are observers: attaching one changes no result of the run.
[Events and KPIs](../observe/events-and-kpis.md) explains the model, and
[KPI declarations and collectors](../observe/kpi-reference.md) states the rules. The collectors of an AGV fleet are
on [Metrics and events](intralogistics/metrics-and-events.md).

## Framework

::: simulatte.kpi.KPI

::: simulatte.kpi.Collector

::: simulatte.kpi.Window

::: simulatte.kpi.TimeWeighted

::: simulatte.kpi.observation_window


## Shop floor collectors

Every `ShopFloor` attaches an `EMACollector` as `shopfloor.metrics`, unless it is built with
`default_metrics=False`. The others are attached by you.

::: simulatte.collectors.ShopFloorKPIs

::: simulatte.collectors.EMACollector

::: simulatte.collectors.ShopFloorTimeSeries

::: simulatte.collectors.CurrentWorkloadCollector

::: simulatte.collectors.ServerTimeSeries
