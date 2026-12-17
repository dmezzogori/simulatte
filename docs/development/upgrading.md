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

## From 0.19

The plant's identifiers are plain words.

- Read `diagnosis.rule` where you read `inputs["rule_id"]`; `PLANT_RULE_IDS` is gone.
- Code that compares `Problem.rule`, or matches the bracketed label of a `ConfigError`, uses the new names:

| Old | New |
|---|---|
| `X-02` | `wrong_type` |
| `X-04` | `missing_value` |
| `X-06` | `shares_sum` |
| `X-12` | `invalid_value` |
| `X-20` | `distribution_form` |
| `X-21` | `distribution_parameters` |
| `X-22` | `distribution_not_allowed` |
| `D-12` | `lead_time_bounds` |
| `D-20` | `profile_record` |
| `D-32` | `absent_sku` |
| `D-41` | `empty_class` |
| `D-43` | `class_mismatch` |
| `D-44` | `profile_supports` |
| `D-45` | `profile_weights` |
| `D-47` | `class_share_order` |
| `D-48` | `stale_calibration`, and `lost_share` for the warning |
| `D-49` | `stale_construction` |
| `D-50` | `missing_alpha` |
| `D-52` | `mono_target_unreachable` |
| `D-53` | `mono_target_degenerate` |
| `D-54` | `mono_search_failed` |
| `D-60` | `custom_composer` |
| `P3-D6` | `missing_composition` |
| `F-02` | `shared_fleet_vehicles` |
| `G-10` | `pallet_format` |
| `G-31` | `backbone_spacing` |
| `G-35` | `parking_capacity` |
| `G-36` | `end_aisle_deadlock` |
| `S-01` | `warehouse_pair` |
| `S-04` | `sizing_input` |
| `S-20` | `zero_capacity` |
| `S-21` | `no_admissible_warehouse` |
| `S-32` | `k_not_converged` |
| `S-33` | `k_above_lead_time` |
| `S-40` | `below_nominal` |
| `S-42` | `high_utilization` |

- Code that matches the text of a plant, fleet or lane-zone message matches the new text, which has no identifier.
- The plant benchmarks take `sr01`, `sr02`, `sr03a-constant` and `sr04` as scenario names, `--load-observation`
  for `--sr04-observation` and `--policy no-aisle-reservation` for `--policy as-first-worded`.

The reference plants have vehicles with a body: 2.0 m long, 0.8 m wide, a gap of 0.5 m, and a passing speed of
0.5 m/s on the two-lane arcs. Their configuration hashes change, and so do the results of the plants where vehicles
share the floor, and the output and recordings of the plant examples, which build the same vehicles. To run a
reference plant with the point vehicles of 0.19 and get its results back, override the bodies and the passing
speed:

```python
from simulatte.intralogistics.plant import sr01_config

point_vehicles = {
    **{f"fleets.{fleet}.{name}": 0 for fleet in "ABC" for name in ("vehicle_length", "min_gap")},
    **{f"fleets.{fleet}.vehicle_width": None for fleet in "ABC"},
    "network.passing_speed": None,
}
config = sr01_config().with_overrides(point_vehicles)
```

The benchmark scripts `plant_reference_table.py` and `plant_deadlock_survey.py` take the same overrides with
`--point-vehicles`. Code that expects `validate` to return at most the warning `end_aisle_deadlock` can now also
meet `vehicle_blocks_junction` and `passing_speed_unused`.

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

The [intralogistics overview](../intralogistics/index.md) describes the present model, and the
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
