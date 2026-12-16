# Metrics and events

This page lists the collectors of a fleet and the event classes of the intralogistics layer. Use it to look
up a collector's arguments or the fields of an event.

A fleet attaches no collector by default: attach each with `collector.attach(env)` before the run starts. The
[fleet and traffic KPIs](../../intralogistics/reference/kpis.md) page defines every KPI, and the
[event catalogue](../../reference/events.md) says when each event is emitted.

## Collectors

::: simulatte.intralogistics.FleetKPIs

::: simulatte.intralogistics.TrafficKPIs

::: simulatte.intralogistics.FleetTimeSeries


## Events

The classes are imported from `simulatte.intralogistics.events`.

::: simulatte.intralogistics.events
    options:
      heading_level: 3
      show_root_heading: false
