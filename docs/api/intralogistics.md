# Intralogistics

This page is the index of the intralogistics API: pallets moved between holders by fleets of AGVs. Use it to
find the page that lists a name.

Each entry's heading shows where the name is imported from, which is `simulatte.intralogistics` for nearly all.
To learn the subsystem, start from the [intralogistics overview](../intralogistics/index.md). The plant
warehouse, which is built on these names, has [its own API pages](plant/index.md).

## Pages

| Page | What it lists |
|------|---------------|
| [Fleet and missions](intralogistics/fleet-and-missions.md) | `Fleet`, `Mission`, `AGV`, `AGVType`, speed profiles, the battery, charging stations and parking areas |
| [Holders](intralogistics/holders.md) | `Pallet`, `Position`, `Holder`, `Buffer`, `Stand`, `Rack`, `StagingArea`, `Dock` and `Truck` |
| [Coordinator and decisions](intralogistics/coordinator-and-decisions.md) | `Coordinator`, `Controller`, triggers, decisions, the slot protocols, `View`, the stock slots and `build_simple_system` |
| [Traffic](intralogistics/traffic.md) | `ReservationController`, the traffic policies and what a controller of your own exchanges with a travel |
| [Routing](intralogistics/routing.md) | `LayoutGraph`, `Node`, `Arc` and the routers |
| [Metrics and events](intralogistics/metrics-and-events.md) | `FleetKPIs`, `TrafficKPIs`, `FleetTimeSeries` and the event classes |
