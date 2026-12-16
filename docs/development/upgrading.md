# Upgrading

This page lists what you must change in your own code when you move to the current version of Simulatte from an
earlier one. Read the part for the version you come from; the [changelog](https://github.com/dmezzogori/simulatte/blob/main/CHANGELOG.md) has every change of every
release and the complete tables of replacements.

Results are not stable across versions: the numbers, digests and recordings of a model can change with a release
even when its code runs unchanged. Run your models again and record them again after an upgrade.

## Requirements

- **Python 3.12** or later. Python 3.11 is no longer supported.
- **SimPy 4.1.2** or later. `pip` installs it with Simulatte.
- On **PyPy**, version 3.12, without the `plot`, `rl` and `all` extras: see [Running on PyPy](../running-on-pypy.md).

## From 0.18

A production model, with a shop floor, servers, a pool, release policies and dispatching rules, runs unchanged.

An intralogistics model must be rewritten. Stock is now individual pallets in the positions of holders, a vehicle
carries one pallet on a mission, and every decision is taken by a slot of a controller. The main replacements:

| In 0.18 | Now |
|---|---|
| `FleetCoordinator` | a `Fleet`, which owns the vehicles, and a `Coordinator` with a `Controller` |
| `Warehouse` | a `Buffer` at each node the warehouse served |
| `TransferOrder`, `create_order`, `submit` | `coordinator.request(pallet, destination)` |
| `NearestIdleStrategy`, `RoundRobinStrategy`, a `DispatchStrategy` of your own | the dispatch slot: `NearestIdle`, `RoundRobin`, or an object of your own that answers `Assign` |
| `NearestParkingPolicy`, a `RepositioningPolicy` of your own | the rest slot: `NearestParking`, `StayInPlace`, or your own |
| `low_battery_threshold`, `critical_battery_threshold`, `on_low_battery` | the charging slot: `ThresholdThenFull`, `EnergyAware`, or your own |
| `ReorderPointPolicy` | a process of your own that opens transport requests |
| the hooks of the coordinator, such as `on_delivery_complete` | events: subscribe on `env.bus` |
| the default order collector, `coordinator.metrics` | `FleetKPIs(fleet).attach(env)` and `TrafficKPIs(fleet).attach(env)`; none is attached by default |
| a stranded vehicle | the run fails with `RunFailure("battery_depleted")` |
| `build_simple_system` returning a tuple | it returns a `SimpleSystem` with named fields |

Three behaviours changed and can end a run that used to continue:

- A battery that would go below zero fails the run. A travel no longer diverts to a charger by itself: charging
  is the charging slot's decision.
- A deadlock that the traffic policy does not resolve fails the run.
- A decision that breaks a rule fails the run, with the slot, the decision and the rule in the diagnosis.

A recording made by 0.18 of a model with a warehouse opens in Studio and is refused by `Trace.open`. Record the
model again.

The [intralogistics overview](../guides/intralogistics.md) describes the present model, and the
[0.19.0 migration table](https://github.com/dmezzogori/simulatte/blob/main/CHANGELOG.md#migration) has every removed name with its replacement.

## From 0.17 or earlier

Do the steps above, and also:

- **A network is declared on the layout.** A `LayoutGraph` or a `Node` passed to a component raises
  `LayoutError`. Declare the graph with `env.layout.set_network(Explicit(graph))` and give components the handles
  `env.layout.graph()` and `env.layout.node(id)`.
- **Traffic and routing names.** `TrafficManager` became `TrafficController`, `FreeTrafficManager`
  `FreeFlowController`, `ResourceBasedTrafficManager` `ReservationController`, and the path planners
  `ShortestDistanceRouter`.
- **`ReservationController` needs a vehicle length.** Give `AGVType(length=...)`.

## From 0.12 or earlier

- **Extras.** Plotting needs `pip install "simulatte[plot]"` and the Gymnasium wrapper `simulatte[rl]`.
- **Seeds.** Pass the seed to `Environment(seed=...)`. `Runner` no longer calls `random.seed`. Describe random
  times with the classes of `simulatte.distributions`, and draw your own numbers from `env.rng("a-name")`.
- **Builders** take keyword arguments only and name their machines `wc-0`, `wc-1`, ...; job ids are `job-0`,
  `job-1`, ...
- **Collectors.** `ShopFloor(metrics_collector=...)` and the time-series arguments are gone. Attach the
  collectors of `simulatte.collectors` with `attach(env)`.
- **Logging.** `simulatte.logger` is gone. Use `Environment(log_level=...)` and the log sinks.
- **`ShopFloor.jobs`** is a dictionary in order of entry, not a set.

The changelog's section [Migrating from 0.12](https://github.com/dmezzogori/simulatte/blob/main/CHANGELOG.md#migrating-from-012) shows each of these before and after.
