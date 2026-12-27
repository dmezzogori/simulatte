# Upgrading

This page lists what you must change in your own code when you move to the current version of Simulatte from an
earlier one. Read the part for the version you come from; the [changelog](https://github.com/dmezzogori/simulatte/blob/main/CHANGELOG.md) has every change of every
release and the complete tables of replacements.

Results are not stable across versions: the numbers, digests and recordings of a model can change with a release
even when its code runs unchanged. Run your models again and record them again after an upgrade.

Results and recordings that an earlier version made can still be read. `simulatte run --reproduce` and
`simulatte replay` refuse to run them again: both need the version of Simulatte that made them.

## Requirements

- **Python 3.12** or later. Python 3.11 is no longer supported.
- **SimPy 4.1.2** or later. `pip` installs it with Simulatte.
- On **PyPy**, version 3.12, without the `plot`, `rl` and `all` extras: see [Running on PyPy](../running-on-pypy.md).

## From 0.21

- A subscriber of the event bus can no longer open or cancel a transport request (`coordinator.request`, `cancel`), create
  or remove a pallet (`create_pallet`, `remove_pallet`), create a `Truck` or let it `depart`, nor create a
  `ProductionJob`, add it to the shop floor or change the pre-shop pool (`psp.add`, `remove`, `release`): the call raises
  `RuntimeError`. Make it from a callback of `env.at_settle`, which runs at the end of the same instant.
- `Server` raises `ValueError` for a capacity that is not a whole number.
- `config.origin(path)` of a `PlantConfig` answers `default` or `computed` for a part of a value with that origin, where
  it answered `given`. Change code that compares it with `given`.
- These names are gone:

| Gone | Use |
|---|---|
| `holder.service_time(...)` | `holder.service(position, pallet, agv, operation)`: its `extra` and the durations of its phases |
| `shop_floor.job_finished_event` | `ShopFloor(on_job_finished=...)`, or the event `job.finished` |
| `trace.inspect_events()` | `trace.events()` and `trace.observer_events()`, merged by `(t, seq)` |
| `result.original_physical_hash` of a `PresentationResult` | `physical_hash` of the bundle you passed |
| `station.total_recharges`, `station.total_occupied_time` | the events `charging.started` and `charging.ended` |
| `simulatte.model.parameter_schema(spec)` | `spec.schema` |
| `ProjectWatcher.acknowledge_layout(...)` | `configure(baseline=...)` |

## From 0.20

- `simulatte.typing.Sampler` and `simulatte.typing.DiscreteDistribution` are gone: write `Callable[[], T]` and
  `dict[K, T]`.
- `simulatte.digest.project_event` and `DigestAccumulator.feed_event_parts` are gone: call `project_event_parts`, which
  now needs `kinds`, and give the result to `DigestAccumulator.feed`.
- `validate_event` moved from `simulatte.events` to `simulatte.entities`: call `validate_event(event, env.entities)`.
- `simulatte.layout.finalize_layout` is gone: `env.layout.prepare()` returns the `ResolvedLayout`.
- `simulatte.layout.binding.ComponentKind` no longer takes `placement`: leave it out of the registration of a kind.
  Give `relocate` and `outline` by name, since their position changed.
- `simulatte.intralogistics.lanes.lane_route` takes `lanes`, the lane of each lane node, instead of `lane_nodes`, a set
  of nodes: pass `lanes=fleet.lanes` where you passed `lane_nodes=fleet.executor.lane_nodes`. For staging areas without
  a fleet, pass `{node: lane for lane in area.lanes() for node in lane.nodes}`.
- `simulatte.intralogistics.travel.TravelHost` is gone, and with it the attributes of `fleet.executor` that repeated
  the fleet's: read `fleet.graph`, `fleet.router`, `fleet.traffic_controller`, `fleet.lookahead_margin`,
  `fleet.parking_areas` and `fleet.service_nodes`.
- `fleet.executor.lane_nodes` is gone: `fleet.lanes` maps the same nodes to their lanes.
- `ShortestDistanceRouter` has no `algorithm` argument and no A* search. Write `ShortestDistanceRouter()` for
  `ShortestDistanceRouter("dijkstra")` and for `ShortestDistanceRouter("astar")`. A model that used A* can take
  another route among routes of equal length.
- Code that reads the network, such as a router or a traffic policy of your own, uses the graph:

| Removed | Use |
|---|---|
| `view.length(u, v)` | `view.graph.length(u, v)` |
| `view.speed_limit(u, v)` | `view.graph.arc_between(u, v).speed_limit` |
| `graph.distance(u, v)` | `math.hypot(v.x - u.x, v.y - u.y)` |
| `graph.path_distance(path)` | the sum of `math.hypot` over the consecutive nodes of the path |

- A `TrafficView` of your own that answered lengths or speed limits of its own must return them in its `graph`: the
  built-in routers read nothing else for them.
- `max_states` of a router bounds the searches it keeps on each network, not on all networks together. Lower it if one
  router serves many environments at the same time and memory matters.
- The plant's sizer takes the configuration alone:

| Before | Now |
|---|---|
| `size(DemandSummary.from_config(base), Targets.from_config(base), base)` | `size(base)` |
| `size(DemandSummary.from_config(base, pallet_shares=shares), Targets.from_config(base), base)` | `size(base, pallet_shares=shares)` |
| a `Targets` or a `DemandSummary` of your own | the values in the configuration: `size(base.with_overrides({"warehouse.target_occupancy": 0.7}))` |

- These names of `simulatte.intralogistics.plant` are gone:

| Gone | Use |
|---|---|
| `construct_profiles(config).ranking`, `.notices` | `prepare_demand(config).report.ranking`, `.notices` |
| `class_counts`, `target_shares` | `construct_profiles(config).record`: its `classes` and `targets` |
| `exact_shares(profiles)` | `demand_shares(config)`, with the profiles saved in `config` |
| `bases`, `fingerprint` | `calibrate(profiles, Q, settings)`: its `bases` and `fingerprint` |
| `calibrated_specs` | the profiles of `prepare_demand(config).config` |
| `mono_probability(profiles, Q)` | `expected_summary(profiles, Q, skus).mono_share` |
| `view.start_node(agv, pick_up=position)` | `view.node(agv, pick_up=position)` |
| `view.releasable()` | `sorted((o for o in view.orders() if o.release <= view.now), key=lambda o: (o.appointment, o.sequence))` |
| `view.commitment_states(order)`, `COMMITMENT_STATES`, `CommitmentState` | the function `commitment_states` below |
| `order.used(position)` | `order.dropped(position) and position.pallet is None` |

  This function counts the pallets committed to an order by state, as the method did:

```python
from simulatte.intralogistics import Rack, StagingArea


def commitment_states(view, order):
    counts = dict.fromkeys(("in_rack", "to_staging", "in_staging", "to_truck", "delivered"), 0)
    for pallet in view.pallets():
        if view.commitment(pallet) is order:
            holder = pallet.holder.holder
            if isinstance(holder, Rack):
                counts["in_rack"] += 1
            elif isinstance(holder, StagingArea):
                counts["in_staging"] += 1
    for fleet in view.fleets():
        for agv in fleet.vehicles:
            if agv.pallet is not None and view.commitment(agv.pallet) is order:
                from_staging = isinstance(agv.mission.origin.holder, StagingArea)
                counts["to_truck" if from_staging else "to_staging"] += 1
    skus = {sku.id: sku for sku, _ in order.composition}.values()
    counts["delivered"] = sum(map(order.committed, skus)) - sum(counts.values())
    return counts
```

- `PlantRules()` followed by `bind(coordinator)` is `PlantRules(coordinator)`.
- `Controller.listens()` is gone. A controller of your own that overrides it can drop the method: the round asks each
  slot by the slot's own `listens`.
- `simulatte.intralogistics` no longer exports `MissionExecutor`. Call the commands and queries of the fleet, not those of
  `fleet.executor`. For a type annotation, import the class from `simulatte.intralogistics.mission`.
- A program of your own that talks to the Studio server: the WebSocket no longer takes `view.select`, `workers.get`,
  `layout.validate` and `layout.write`, and `GET /api/experiments/<run>/results` is gone. Use:

| Gone | Use |
|---|---|
| `workers.get` | the field `workers` of the state that `state.get` returns |
| `layout.validate`, `layout.write` | `PUT /api/layout/validate`, `PUT /api/layout`. After you have repaired a layout that kept the model from loading, send `project.rescan` with `{"retry": true}` |
| `GET /api/experiments/<run>/results` | the message `comparison.get`, or `simulatte experiment results <run> --json` |
| `view.select` | nothing: the state has the current view in `view` |

- The command `simulatte worker --stdio` is gone, and nothing replaces it: the commands that need a worker start it
  themselves.

Some names of production control had no effect, or nothing in the library used them. They are gone:

| Gone | Use |
|---|---|
| `BaseJob` and `JobType` of `simulatte.job`, `job.job_type` | `ProductionJob`, the class of every job |
| `job.current_server` | `job.unfinished_routing[0]`, for a job on the floor |
| `job.rework`, `job.release_evaluations` | a dictionary of your own, by job |
| `job.virtual_lateness` | `-job.slack_time` |
| `job.virtual_tardy`, `job.virtual_early` | `job.slack_time < 0`, `job.slack_time > 0` |
| `job.virtual_in_window` | `abs(job.slack_time) <= 7` |
| `job.would_be_finished_in_due_date_window(allowance)` | `abs(job.slack_time) <= allowance` |
| `shop_floor.maximum_wip_value` | `max(wip for _, wip in series.wip_ts)`, with `series` a `ShopFloorTimeSeries` attached before the run |
| `shop_floor.maximum_shopfloor_jobs` | `max(jobs for _, jobs in series.job_count_ts)`, with the same collector |
| `shop_floor.signal_job_finished(job)` | nothing: the shop floor reports each finished job itself |
| `simulatte.shopfloor.Dispatcher` | nothing: `shop_floor.attach_dispatcher` takes any object |
| `retain_job_history=` of `Server`, `Scenario.build_floor` and `build_immediate_release_system` | a function given to `shop_floor.on_processing_end`, called with each job and the server it leaves |
| `pure_job_shop_routing(servers)` | `PureJobShopRouting(servers)` |
| `general_flow_shop_routing(servers)` | `GeneralFlowShopRouting(servers)` |
| `pure_flow_shop_routing(servers)` | `FlowShopRouting(servers)` |
| `simulatte.distributions.RunningStats` | the `statistics` module of Python |

`MaterialCoordinator`, `ShopFloor(material_coordinator=)`, `ProductionJob(material_requirements=)` and
`job.get_materials_for_operation` are gone too. Wait for the materials in a before-operation hook, and keep what each
operation needs in a dictionary of your own. The coordinator was asked after the hooks, so give this hook last; the
results are then the same:

```python
def wait_for_materials(job, server, op_index, processing_time):
    yield from coordinator.ensure(job, server, op_index)


shop_floor = ShopFloor(env=env, on_before_operation=[*other_hooks, wait_for_materials])
```
- A subscriber of the event bus can no longer give a command of a fleet (`assign`, `revoke`, `replace_pallet`, `send`,
  `charge`): the command raises `RuntimeError`. Give it from a callback of `env.at_settle`, which runs at the end of the
  same instant, and read from the model whether there is anything to do:

```python
def work_for_a_parked_vehicle():
    if agv in area.parked and not fleet.busy(agv) and store.pallets():
        fleet.assign(store.pallets()[0], dock.positions[0], agv)


env.at_settle(work_for_a_parked_vehicle)  # instead of env.bus.subscribe(..., (ParkingEntered,))
```

- A holder class of your own, derived from `Holder`, must set `self.env` before it makes its positions.
- A `StagingArea` built in an `env.on_activate` callback raises `RuntimeError` when the callback was registered after the
  traffic controller or a fleet was built. Build the area before activation, or register the callback before you build
  them.
- A routing visits each server at most once: `ProductionJob` raises `ValueError` for one that repeats a server, also when a
  `Router` draws it from a list or a function of your own. Write two operations in a row on one server as one operation
  with the sum of their times. A job that returns to a server later is not supported, and nothing replaces it: the times,
  queue times and corrected workloads of such a model were wrong before.
- `build_starvation_avoidance_system` gives other results: a server that runs out of work gets one job of the pool, where it
  got every job that starts on it. Run again what you compare with this system. To keep the earlier release, register this
  rule on the system: `system.shop_floor.on_processing_end(release_all)`, with

```python
def release_all(job, server):
    for waiting in system.psp.jobs_starting_at(server):
        if server.is_idle:
            system.psp.release(waiting)
```

- The digest of a run under `Slar` or `SlarLimit` differs from the one recorded with an earlier version, with the same
  schedule and the same KPIs. Record the digests that you compare again.
- `ConWIP.on_arrival_release(job, psp)` releases jobs in order of due date until the floor holds `wip_cap` jobs, not only the
  job passed. To release one given job, call `psp.release(job)`.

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
share the floor. The plant examples build the same vehicles: the output of `plant_realistic.py` and of the
program of [Size a plant](../plant/how-to/size-a-plant.md) changes, and the recording of `plant_mini.py` shows the
new vehicles.

To run a reference plant with point vehicles and get the results of 0.19 back, apply the overrides of
[Point vehicles](../plant/reference/reference-plants.md#point-vehicles); the benchmark scripts
`plant_reference_table.py` and `plant_deadlock_survey.py` take them with `--point-vehicles`. Code that expects
`validate` to return at most the warning `end_aisle_deadlock` can now also meet `vehicle_blocks_junction` and
`passing_speed_unused`.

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
