# Intralogistics API

All intralogistics symbols are exported from the single `simulatte.intralogistics` namespace.
For a conceptual overview and worked examples, see the
[Intralogistics guide](../guides/intralogistics.md) and the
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

A router finds the routes of a fleet's travels and its cost ranks the candidates of the slots' decisions. A cost is in the router's own unit and is comparable only within one router. See the [routing section of the guide](../guides/intralogistics.md#routing).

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

A traffic controller grants each AGV the resources it needs to move. `FreeFlowController` is the default; `ReservationController` enforces the occupancy of nodes, segments, zones and corridors. Node capacities and zones are declared with the network on the layout, not on the controller (see the [layout guide](../guides/layout.md#traffic-fields-schema-11)); `Zone` is the value the controller takes from it. See the [traffic section of the guide](../guides/intralogistics.md#traffic-control).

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

A stock is individual pallets in the positions of holders; see [Pallets, positions and missions](../guides/pallets-and-missions.md).

::: simulatte.intralogistics.SKU
    options:
      heading_level: 3
      members: false

::: simulatte.intralogistics.Pallet
    options:
      heading_level: 3
      members: false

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

These holders build on `Holder`; the guide describes each in [Pallets, positions and missions](../guides/pallets-and-missions.md#stands). A rack's slot is addressed by a `RackSlot(span, place, side, level)`, whose `side` is a `RackSide` (`"left"` or `"right"`); a staging area's rows are `Lane`s, whose methods `access` and `path` take a `side`, a `Side` (`"start"` or `"end"`). The rules `no_lift`, `lane_blocked`, `lane_conflict` and `no_pick_up` are returned by their holder's `check_reachable`. `simulatte.intralogistics.lanes.lane_route` composes a route with the rows' paths; every router call of the fleet layer goes through it, and its names are not part of the interface.

::: simulatte.intralogistics.Stand
    options:
      heading_level: 4
      members: [node, position, pallet]

::: simulatte.intralogistics.Rack
    options:
      heading_level: 4
      members: [slot, address, vertical, height, aisle_node, aisle, serving, service, service_time, service_lock, check_reachable]

::: simulatte.intralogistics.RackSlot
    options:
      heading_level: 4
      members: false

::: simulatte.intralogistics.StagingArea
    options:
      heading_level: 4
      members: [position, address, side, lane, lanes, path, reachable, approach, check_reachable, service_nodes]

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

The entity state of an AGV also holds `pallet`, `mission` and `queue`, `wait` and `route` (the traffic wait and the travel under way, or null) and `battery_capacity` (null without a battery); a parking area's state holds `parked`, `reserved` and `capacity`, a charging station's `slots_in_use`, `reserved`, `queue` and `slots` and a fleet's `waits`, `stuck_waits` and `deadlocks`. They are described in the [intralogistics guide](../guides/intralogistics.md#state-recorded-for-the-map).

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

A `Fleet` owns vehicles of one type and the commands that change their missions; it takes no decision. See [Pallets, positions and missions](../guides/pallets-and-missions.md).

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

The coordinator runs the decision round; the controller bundles the slots it asks. See [Decision slots, the coordinator and the controller](../guides/decisions.md).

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

Built-in fleet collectors on the event bus. Each is bound to its fleet and attached with `collector.attach(env)`; a fleet attaches none by default. `TrafficKPIs` reports nothing for a fleet under `FreeFlowController`. The KPIs are defined in the [intralogistics guide](../guides/intralogistics.md#fleet-kpis).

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

## Interrupted moves and charges

A rest or make-way move is interrupted by a mission or a charge given to its vehicle, and the new work starts at the node where the vehicle comes to rest (`Fleet.start_node`). A vehicle waiting for a claim is interrupted at once, where it waits, unless the move was announced to go on past a junction of the row the new mission enters (W69): then it waits on for its next node and stops there. One that moves is interrupted at the first node where it can come to rest. A parking place reserved for the move is released at once (`parking.released`). A charge queued at a full station keeps its place in the station's queue until a place is freed.
