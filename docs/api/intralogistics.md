# Intralogistics API

All intralogistics symbols are exported from the single `simulatte.intralogistics` namespace.
For a conceptual overview and worked examples, see the
[Intralogistics guide](../intralogistics/index.md) and the
[Intralogistics example gallery](../examples/intralogistics.md).

## Layout

`Node`, `Arc` and `LayoutGraph` are how an explicit network is written. They are declared on the environment's layout with `env.layout.set_network(Explicit(graph))` (see the [layout API](layout.md)); components take handles of the layout (`layout.graph()`, `layout.node(id)`), never these objects.

::: simulatte.intralogistics.Node
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Arc
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.LayoutGraph
    options:
      heading_level: 3
      members: false

## Routing

A router finds the routes of a fleet's travels and its cost ranks the candidates of the slots' decisions. A cost is in the router's own unit and is comparable only within one router. See the [routing section of the guide](../intralogistics/reference/routing.md).

::: simulatte.intralogistics.Router
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.RouteRequest
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Route
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.ShortestDistanceRouter
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.FastestRouter
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.CongestionAwareRouter
    options:
      heading_level: 3
      members: false

## Traffic

A traffic controller grants each AGV the resources it needs to move. `FreeFlowController` is the default; `ReservationController` enforces the occupancy of nodes, segments, zones and corridors. Node capacities and zones are declared with the network on the layout, not on the controller (see the [layout guide](../intralogistics/reference/network-declarations.md#traffic-fields)); `Zone` is the value the controller takes from it. See the [traffic section of the guide](../intralogistics/explanation/traffic.md).

A custom controller that emits `traffic.wait_started`, `traffic.wait_stuck` or `traffic.deadlock` must also keep the fleets' traffic counters: at each such event, whether or not anything subscribes, it calls `count_traffic(counter, agvs)` from `simulatte.intralogistics.traffic` (`counter` is a `TrafficCounter`: `"waits"`, `"stuck_waits"` or `"deadlocks"`), and adds `counter_deltas(build, counter, counted)` to the event's deltas, as `ReservationController` does. The AGVs' `fleet` must be `Fleet` objects (or None, which counts nowhere).

::: simulatte.intralogistics.TrafficController
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.intralogistics.FreeFlowController
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.ReservationController
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Zone
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.TrafficView
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

### Policies and reactions

::: simulatte.intralogistics.TrafficPolicy
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.intralogistics.StandardTrafficPolicy
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.WaitOnly
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.KeepWaiting
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Reroute
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.StepAside
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.GiveUp
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.StayIdle
    options:
      heading_level: 3
      members: false

### Protocol values

The values a controller and a policy exchange with the travel executor. Custom controllers and policies use them; models that only configure the built-in ones do not need them.

::: simulatte.intralogistics.Claim
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.ClaimItem
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.ClaimRequest
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Segment
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Corridor
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.WaitHooks
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.TrafficWait
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Blocker
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Disposition
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Granted
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Rerouted
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.SteppedAside
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.GaveUp
    options:
      heading_level: 3
      members: false

## Products, pallets and holders

A stock is individual pallets in the positions of holders; see [Pallets, positions and missions](../intralogistics/explanation/pallets-holders-missions.md).

::: simulatte.intralogistics.SKU
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Pallet
    options:
      heading_level: 3
      members: false

A pallet's documented fields are `id`, `sku`, `created_at` (the simulated time at which `create_pallet` made it, in seconds, which the plant's `FifoPallet` reads for a pallet that never entered a rack slot by a drop-off), `tags`, `holder` (the `Position` or the vehicle that holds it, `None` once removed) and `request` (its open transport request).

::: simulatte.intralogistics.Position
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.PositionState
    options:
      heading_level: 3
      members: false

`create_pallet(position, sku, *, tags=None)`, `remove_pallet(pallet)` and `live_pallets(env)` create, remove and list pallets.

::: simulatte.intralogistics.Holder
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Service
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Phase
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Buffer
    options:
      heading_level: 3
      members: [node, available, service, service_time, picked_up, dropped_off]

### Stands, racks, staging areas, docks and trucks

These holders build on `Holder`; the guide describes each in [Pallets, positions and missions](../intralogistics/reference/holders.md#stand). A rack's slot is addressed by a `RackSlot(span, place, side, level)`, whose `side` is a `RackSide` (`"left"` or `"right"`); a staging area's rows are `Lane`s, whose methods `access` and `path` take a `side`, a `Side` (`"start"` or `"end"`). The rules `no_lift`, `lane_blocked`, `lane_conflict` and `no_pick_up` are returned by their holder's `check_reachable`. `simulatte.intralogistics.lanes.lane_route` composes a route with the rows' paths; every router call of the fleet layer goes through it, and its names are not part of the interface.

::: simulatte.intralogistics.Stand
    options:
      heading_level: 4
      members: [node, position, pallet]

::: simulatte.intralogistics.Rack
    options:
      heading_level: 4
      members: [positions, slot, address, vertical, height, aisle_node, aisle, serving, service, service_time, service_lock, check_reachable]
      inherited_members: [positions]

::: simulatte.intralogistics.RackSlot
    options:
      heading_level: 4
      members: false

::: simulatte.intralogistics.StagingArea
    options:
      heading_level: 4
      members: [positions, position, address, side, lane, lanes, path, reachable, approach, check_reachable, service_nodes]
      inherited_members: [positions]

::: simulatte.intralogistics.Lane
    options:
      heading_level: 4
      members: [access, path]

::: simulatte.intralogistics.Dock
    options:
      heading_level: 4
      members: [node, truck]

::: simulatte.intralogistics.Truck
    options:
      heading_level: 4
      members: [inside, depart, service, service_time, service_lock, check_reachable]

## Vehicles

::: simulatte.intralogistics.AGV
    options:
      heading_level: 3
      members: [pallet, mission, queue, battery_level_now, accrue_idle_power, utilization]

::: simulatte.intralogistics.AGVType
    options:
      heading_level: 3
      members: [compatible, lift, depletion_fn, load_time, unload_time, length, width, size, min_gap, corner_speed, turn_time, idle_power]

::: simulatte.intralogistics.AGVState
    options:
      heading_level: 3
      members: false

The entity state of an AGV also holds `pallet`, `mission` and `queue`, `wait` and `route` (the traffic wait and the travel under way, or null) and `battery_capacity` (null without a battery); a parking area's state holds `parked`, `reserved` and `capacity`, a charging station's `slots_in_use`, `reserved`, `queue` and `slots` and a fleet's `waits`, `stuck_waits` and `deadlocks`. They are described in the [intralogistics guide](../intralogistics/reference/recorded-state.md).

::: simulatte.intralogistics.LiftSpeeds
    options:
      heading_level: 3
      members: false


::: simulatte.intralogistics.SpeedProfile
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.TrapezoidalProfile
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Kinematics
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Battery
    options:
      heading_level: 3
      members: false

## Facilities

::: simulatte.intralogistics.ChargingStation
    options:
      heading_level: 3
      members: [available, occupants, reserved, queue, reserve, request, arrive, leave, recharge]

::: simulatte.intralogistics.ParkingArea
    options:
      heading_level: 3
      members: [capacity, available, parked, reserved, reserve, arrive, release, leave]

::: simulatte.intralogistics.StationUse
    options:
      heading_level: 3
      members: false


## Missions and the fleet

A `Fleet` owns vehicles of one type and the commands that change their missions; it takes no decision. See [Pallets, positions and missions](../intralogistics/explanation/pallets-holders-missions.md).

::: simulatte.intralogistics.Fleet
    options:
      heading_level: 3
      members: [assign, revoke, replace_pallet, send, charge, make_way, current, queue, busy, moving, charging, delayed, move_returned, move_ended, start_node, service_nodes]

::: simulatte.intralogistics.Mission
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.MissionState
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.MissionExecutor
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.MissionRules
    options:
      heading_level: 3
      members: false

`SendPurpose` is `Literal["rest", "make_way", "charging"]`, the purposes of `Fleet.send`.

## Coordinator, controller and slots

The coordinator runs the decision round; the controller bundles the slots it asks. See [Decision slots, the coordinator and the controller](../intralogistics/explanation/decision-round.md).

::: simulatte.intralogistics.Coordinator
    options:
      heading_level: 3
      members: [request, cancel, add, make_way, released, before_round, apply, inputs, raise_trigger, of, view, fleets, requests]

::: simulatte.intralogistics.TransportRequest
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Controller
    options:
      heading_level: 3
      members: false

### Triggers, decisions and errors

::: simulatte.intralogistics.Trigger
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Assign
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Revoke
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.ReplacePallet
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Send
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Charge
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Stay
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Wait
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.InvalidDecision
    options:
      heading_level: 3
      members: false

`Decision` is the union `Assign | Revoke | ReplacePallet | Send | Charge | Stay`. `register_rules(names)` adds rule names to `simulatte.intralogistics.control.RULES`, the set a command or the round may raise.

### Slots

A slot has a `listens` attribute, a `frozenset` of triggers, and a `decide(view)` method.

::: simulatte.intralogistics.Dispatch
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Rest
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Charging
    options:
      heading_level: 3
      members: false

### The view

::: simulatte.intralogistics.View
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

### Stock slots

::: simulatte.intralogistics.NearestIdle
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.RoundRobin
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.StayInPlace
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.NearestParking
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.ThresholdThenFull
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.EnergyAware
    options:
      heading_level: 3
      members: false

## Metrics

Built-in fleet collectors on the event bus. Each is bound to its fleet and attached with `collector.attach(env)`; a fleet attaches none by default. Their counts are 0, not absent, for a window that was observed; `TrafficKPIs` reports 0 for each KPI of a fleet under `FreeFlowController`. The KPIs are defined in the [intralogistics guide](../intralogistics/reference/kpis.md#fleetkpis).

::: simulatte.intralogistics.FleetTimeSeries
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.intralogistics.FleetKPIs
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.TrafficKPIs
    options:
      heading_level: 3
      members: false

## Builders

::: simulatte.intralogistics.build_simple_system
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.SimpleSystem
    options:
      heading_level: 3
      members: false

## Plant warehouse

The plant model of the [plant guide](../guides/plant.md): the finished-goods warehouse of a production plant, built from one configuration. Everything here is imported from `simulatte.intralogistics.plant`, which neither `import simulatte` nor `import simulatte.intralogistics` loads. The rules are cited by the ids of the companion specification (`specs/2026-12-02-plant-warehouse-model.md`).

### Configuration and validation

A `PlantConfig` is a frozen tree of the dataclasses below, read from and written to JSON (`read`, `write`, `from_json`, `to_json`, `from_dict`, `to_dict`), with `get`, `replace`, `with_overrides` and `with_defaults` and the `origins` of the values that are not given. Its field names are the companion's parameter names.

::: simulatte.intralogistics.plant.PlantConfig
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.intralogistics.plant.DemandConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ProductionConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DockConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.WarehouseConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.NetworkConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.FleetsConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.VehicleConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.EnergyConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.RunConfig
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Dist
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.SkuRecord
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.CustomComposer
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Profiles
    options:
      heading_level: 3
      members: [automatic]

::: simulatte.intralogistics.plant.ProfileSpec
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.CalibrationRecord
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ConstructionRecord
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.validate
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Problem
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ConfigError
    options:
      heading_level: 3
      members: false

### Reference configurations

`sr01_config()`, `sr02_config()`, `sr03a_config()`, `sr03b_config()` and `sr04_config()` return the reference scenarios SR-01 to SR-04 of the companion's section 16 as configurations, every count given and no policy chosen (W98). Their orders come from the custom composer `fixed`: build them with `builtin_demand(composer=FixedComposer())`. See [Reference configurations](../guides/plant.md#reference-configurations).

::: simulatte.intralogistics.plant.sr01_config
    options:
      heading_level: 3

::: simulatte.intralogistics.plant.sr02_config
    options:
      heading_level: 3

::: simulatte.intralogistics.plant.sr03a_config
    options:
      heading_level: 3

::: simulatte.intralogistics.plant.sr03b_config
    options:
      heading_level: 3

::: simulatte.intralogistics.plant.sr04_config
    options:
      heading_level: 3

::: simulatte.intralogistics.plant.FixedComposer
    options:
      heading_level: 3
      members: [record]

### Sizer

`size(demand, targets, base)` computes the counts a configuration leaves out and an estimate of `k` in exact fractions (S-01 to S-42); `SizingReport` holds the configuration it completes and every intermediate value, and its warnings include one for each nominal utilisation at or above 0.85 (S-42; `UTILIZATION_WARNING_THRESHOLD` in `simulatte.intralogistics.plant.sizing`, which the namespace does not export), the staging areas counted from the release (`utilizations["staging"]`) excepted: they are reported and not warned, and `staging_from_retrieval` (the areas from the retrieval start) and `aisles` (the rack aisles under one active mission per aisle) are warned with what they assume. A configuration that leaves `N_x` and `N_y` to the sizer must give `warehouse.search_radius` (X-04, S-21), which the [guide's sizing section](../guides/plant.md#sizing) explains.

::: simulatte.intralogistics.plant.size
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DemandSummary
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Targets
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.SizingReport
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Candidate
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Iteration
    options:
      heading_level: 3
      members: false

### Geometry and network

::: simulatte.intralogistics.plant.plant_geometry
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.PlantGeometry
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.AreaGeometry
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.AisleGeometry
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Box
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.plant_network
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.PlantNetwork
    options:
      heading_level: 3
      members: false

`NodeRole` is the literal type of `PlantNetwork.roles`: `line`, `backbone`, `base`, `parking_path`, `parking`, `station_path`, `station`, `slot`, `warehouse_access`, `cross`, `row_access`, `position` and `dock`.

### Builder and the plant

`build_plant(env, config, controller=, demand=)` checks the configuration and the controller (`preflight`), then declares the network on `env.layout` and builds every component. `plant_environment(config)` makes an environment with the configuration's seed and warm-up.

::: simulatte.intralogistics.plant.build_plant
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.plant_environment
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.preflight
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Preflight
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.PreflightError
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.BatteryWarning
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Plant
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.intralogistics.plant.PlantCoordinator
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.PlantRules
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ProductionLine
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Batch
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ShippingOrder
    options:
      heading_level: 3
      members: false

`SLOT_NAMES` lists the plant's slots in the order the preflight reports them.

### Demand and the demand trace

`DemandFactory`, `Callable[[DemandContext], DemandGenerator]`, is what a plant is given as `demand=` besides a `DemandTrace`. `TRACE_FILE` (`demand-trace.jsonl`), `TRACE_SCHEMA` and `TRACE_VERSION` name the trace file and its header.

::: simulatte.intralogistics.plant.Order
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DemandContext
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DemandGenerator
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DemandError
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.check_order
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DemandTrace
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

### The built-in demand generator

`builtin_demand(composer=None)` is a `DemandFactory` that draws orders from the profiles of the configuration, or from a composer of your own; `prepare_demand(config)` constructs and calibrates the profiles once and reports them, and `demand_shares(config)` gives the sizer the exact pallet shares of the saved profiles. The generator draws with the methods of `random.Random` from the streams `demand.interarrival`, `demand.composition`, `demand.lead_time` and `demand.deviation`: its demand for a seed is equal across the interpreters measured on one platform and not guaranteed equal across platforms (the maths library, W91); a demand trace is, and its hash identifies a demand. See [The built-in demand generator](../guides/plant.md#the-built-in-demand-generator).

::: simulatte.intralogistics.plant.builtin_demand
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.BuiltinDemand
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.BuiltinGenerator
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Composer
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.prepare_demand
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.PreparedDemand
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DemandReport
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.intralogistics.plant.ShareDeviation
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.demand_shares
    options:
      heading_level: 3
      members: false

### Profiles, summaries and calibration

A `Profile` is a saved `ProfileSpec` read in floats, and a `ProfileComposer` draws an order's composition from profiles. `expected_summary` computes, from profiles, a `Summary` of the shares, presences and mean quantities of the SKUs, the share of orders of one SKU and the class shares; `observed_summary` computes the same from orders. `exact_shares` gives the pallet shares in exact fractions, `bases`, `calibrate`, `calibrated_specs`, `fingerprint` and `mono_probability` are the steps of the mono-SKU calibration.

::: simulatte.intralogistics.plant.Profile
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ProfileComposer
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Summary
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.SkuSummary
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.expected_summary
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.observed_summary
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.exact_shares
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.bases
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.calibrate
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.calibrated_specs
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.fingerprint
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.mono_probability
    options:
      heading_level: 3
      members: false

### Automatic construction

`construct_profiles(config)` builds profiles from the shares of three SKU classes (D-40 to D-49) and returns a `Construction`; `class_counts` and `target_shares` are its first two steps. The draws of the generator and of the construction are the methods of `random.Random` that `sampler` (one value of a `Dist` from a stream) and `index` (the index rule of a policy's choice, `floor(u * n)`) name.

::: simulatte.intralogistics.plant.construct_profiles
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Construction
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.class_counts
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.target_shares
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.sampler
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.index
    options:
      heading_level: 3
      members: false

### Controller, slots and the view

The plant's slots are area assignment, storage, retrieval, missions A and B, missions C, rest, charging, traffic and routing; the first five are the protocols below, rest and charging are the [fleet layer's](#slots), traffic a `TrafficPolicy` and routing a `Router`. `PERMITTED` gives the decisions each slot may answer, `PLANT_RULES` the names of the plant's own refusals and `PLANT_RULE_IDS` the companion id of every rule name the plant can meet. The trigger sets of the slots are `AREA_ASSIGNMENT_TRIGGERS`, `MISSIONS_AB_TRIGGERS`, `MISSIONS_C_TRIGGERS`, `REST_TRIGGERS` and `CHARGING_TRIGGERS`, and `BARRIER_SLOTS` the order in which the round asks them.

::: simulatte.intralogistics.plant.PlantController
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.intralogistics.plant.PlantView
    options:
      heading_level: 3
      members: null
      filters: ["!^_"]

::: simulatte.intralogistics.plant.forbidden_reads
    options:
      heading_level: 3

::: simulatte.intralogistics.plant.AreaAssignment
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Storage
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.Retrieval
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.MissionsAB
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.MissionsC
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.AssignArea
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.PlantDecision
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.PlantTrigger
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.CommitmentState
    options:
      heading_level: 3
      members: false

### Reference policies

`REFERENCE_POLICIES` is the read-only registry of the named reference policies, by slot in the order of the plant's slots, each under its class name: area assignment `AssignAtRelease`, `AssignAtRetrievalStart` (by its name with `margin_factor` 1, W103); storage `RandomFreeSlot`, `RandomNearestSlot`; retrieval `RandomPallet`, `FifoPallet`, `NearestPallet`, `FarthestPallet`; missions A and B `OldestRequestNearestVehicle`; missions C `ByAssignmentNearestVehicle`; rest `NearestParking`; charging `ThresholdThenFull`, `EnergyAware`; traffic `WaitOnly`, `StandardTrafficPolicy`; routing `ShortestDistanceRouter`, `FastestRouter`, `CongestionAwareRouter`. `policy(slot, name, **params)` builds one (`EnergyAware` without a `reserve` takes one that `build_plant` derives from the plant, W97) and `plant_controller(...)` builds a `PlantController` from names and objects; a slot that is not given stays empty, and no slot has a default. The rest, charging, traffic and routing classes are the [fleet layer's](#slots). `StayInPlace` is not a named rest policy of the plant. See [Reference policies](../guides/plant.md#reference-policies).

::: simulatte.intralogistics.plant.policy
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.plant_controller
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.AssignAtRelease
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.AssignAtRetrievalStart
    options:
      heading_level: 3
      members: [start, area]

::: simulatte.intralogistics.plant.RandomFreeSlot
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.RandomNearestSlot
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.RandomPallet
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.FifoPallet
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.NearestPallet
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.FarthestPallet
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.OldestRequestNearestVehicle
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ByAssignmentNearestVehicle
    options:
      heading_level: 3
      members: false

### KPIs

`Plant.attach_kpis()` attaches `PlantKPIs` to the coordinator, and `FleetKPIs` and `TrafficKPIs` to each fleet, and returns them as `PlantCollectors`. The KPIs are listed in [the plant guide](../guides/plant.md#the-kpis).

::: simulatte.intralogistics.plant.PlantKPIs
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.PlantCollectors
    options:
      heading_level: 3
      members: false

### Events

The plant adds the events `order.issued`, `order.released`, `order.assigned`, `order.staged`, `order.loaded`, `order.completed`, `batch.assigned`, `production.started`, `production.finished`, `batch.completed`, `column.opened`, `column.done`, `area.freed`, `commitment.made`, `commitment.released`, `truck.yard_arrived`, `truck.admitted`, `dedication.started` and `dedication.ended`, with the classes below; see [the plant's events](../reference/events.md#plant-warehouse).

::: simulatte.intralogistics.plant.OrderIssued
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.OrderReleased
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.OrderAssigned
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.OrderStaged
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.OrderLoaded
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.OrderCompleted
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.BatchAssigned
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ProductionStarted
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ProductionFinished
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.BatchCompleted
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ColumnOpened
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.ColumnDone
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.AreaFreed
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.CommitmentMade
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.CommitmentReleased
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.TruckYardArrived
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.TruckAdmitted
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DedicationStarted
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.plant.DedicationEnded
    options:
      heading_level: 3
      members: false

## Interrupted moves and charges

A rest or make-way move is interrupted by a mission or a charge given to its vehicle, and the new work starts at the node where the vehicle comes to rest (`Fleet.start_node`). A vehicle waiting for a claim is interrupted at once, where it waits, unless the move was announced to go on past a junction of the row the new mission enters (W69): then it waits on for its next node and stops there. One that moves is interrupted at the first node where it can come to rest. A parking place reserved for the move is released at once (`parking.released`). A charge queued at a full station keeps its place in the station's queue until a place is freed.
