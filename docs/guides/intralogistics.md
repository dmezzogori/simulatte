# Intralogistics

For generated lattices, lanes, ports and handles, see the [layout guide](../guides/layout.md). Pallets, positions, holders, missions and the fleet's commands are in [Pallets, positions and missions](pallets-and-missions.md); the slots that decide what the vehicles do are in [Decision slots, the coordinator and the controller](decisions.md). This guide covers the layout's network, the vehicles, traffic control, motion, routing and the fleet's KPIs. A whole warehouse built from one configuration, with its production lines, racks, staging areas, docks and three fleets, is the [plant warehouse model](plant.md); its [first plant](plant.md#a-first-plant) is a short script that you can copy, run and record for Studio.

Simulatte's intralogistics subpackage models the transport of individual pallets between holders (buffers, stands, racks, staging areas and docks with trucks) by AGV (Automated Guided Vehicle) fleets. It provides a complete toolkit for building, running, and analyzing intralogistics simulations.

Import everything from a single namespace:

```python
from simulatte.intralogistics import (
    Node,
    Arc,
    LayoutGraph,  # spatial layout
    SKU,
    Buffer,
    Stand,
    Rack,
    StagingArea,
    Dock,
    Truck,  # products and holders of pallets
    AGV,
    AGVType,
    TrapezoidalProfile,  # vehicles
    Fleet,
    Coordinator,  # missions, and the decision round
    Controller,
    NearestIdle,
    RoundRobin,  # dispatch slots
    StayInPlace,
    NearestParking,  # rest slots
    ThresholdThenFull,
    EnergyAware,  # charging slots
    ChargingStation,
    ParkingArea,  # facilities
    FreeFlowController,  # traffic control (default)
    ReservationController,
    StandardTrafficPolicy,
    WaitOnly,
    Zone,
    ShortestDistanceRouter,  # routing (default)
    FastestRouter,
    CongestionAwareRouter,
    FleetTimeSeries,  # time-series + plots
    FleetKPIs,  # window-aware KPIs
    TrafficKPIs,  # waits, deadlocks, reroutes
)
```

`simulatte.intralogistics` loads its names on first use. Import the names you need, as above, or a submodule such as `simulatte.intralogistics.graph`. After a bare `import simulatte.intralogistics` its submodules are not yet attributes, and its event types are registered only when the first name is used.

## Core concepts

**Layout** --- Every environment has a layout, `env.layout`, and the transport network is declared on it with `env.layout.set_network(...)`: a `Lattice`, `Lanes`, or `Explicit(graph)` for a directed graph of `Node` and `Arc` objects that you write by hand. Components never take the graph or its nodes themselves: they take handles of the layout (`layout.graph()`, `layout.node(id)`, `layout.node_at(address)`, `layout.port(entity, name)`), which the layout resolves when it is prepared. A concrete `LayoutGraph` or `Node` raises `LayoutError`. After `env.layout.prepare()` or `env.activate()`, `agv.current_node`, `fleet.graph` and the other physical fields hold the resolved objects. Resolved nodes are equal to the ones you declared and are different objects: compare nodes with `==`. The resolved graph is not equal to the declared one, and its arcs are one-way: a two-way arc is two arcs with `bidirectional` false, so test for the way back with `fleet.graph.arc_between(v, u) is not None`. Before that, reading one raises `LayoutNotReady`. In an explicit graph, nodes have (x, y) coordinates; arcs can be one-way or bidirectional, carry an optional `speed_limit`, a travelled `length` (the chord between the endpoints when omitted; never shorter than it) and a `passing` flag (opposite traffic may pass on the arc). `LayoutGraph.length(u, v)` and `path_length(path)` use the travelled length; `distance` and `path_distance` keep the chord.

**Pallets and holders** --- Stock is individual pallets. A `Pallet` lies in a `Position` of a holder or stands on a vehicle, and a holder is an entity that owns positions and says how a vehicle serves them. The generic holder is `Buffer`: positions served from one node, optionally an endless source or sink of pallets. `Stand`, `Rack`, `StagingArea`, `Dock` and `Truck` are holders that add what a warehouse needs: one handover position, slots served by a lift, rows that are lanes, and a truck loaded from a dock's node. A `Stand`, `Rack`, `StagingArea` or `Dock` is built before activation and raises `RuntimeError` after it; a `Truck` is the exception, since trucks arrive during a run. See [Pallets, positions and missions](pallets-and-missions.md).

**AGV fleet** --- `AGV` instances are typed by `AGVType`, which bundles a `SpeedProfile`, battery parameters (`battery_capacity=None` switches the battery off), a `compatible` predicate over pallets and positions, the vehicle's `length`, `width` and `min_gap`, and optional turning and idle-power models. A vehicle carries one pallet or none. `TrapezoidalProfile` models acceleration, cruising, and deceleration with optional battery degradation and load speed factors; it reports its kinematic limits, so its vehicles pass nodes at speed (see [Motion](#motion)). Without a `battery_degradation_fn` the speed factor equals the battery level, so maximum speed and acceleration fall in proportion to the charge (deceleration is unscaled); pass `lambda level: 1.0` for full speed at any level. A vehicle is in one of eight exclusive states, whose durations sum to the observed time: `IDLE`, `UNLOADED_TRAVEL` and `LOADED_TRAVEL` (any travel, whatever its purpose), `SERVICE` (a pick-up or a drop-off), `TRAFFIC_WAIT` (a traffic claim leaves it waiting, or it stands out the retry delay of a give-up; it is back in its travel state when the wait ends), `OPERATIONAL_WAIT` (a started mission waiting for something that is not traffic: the exclusive lock of a holder's service), `CHARGING_WAIT` (waiting for a place at a charging station) and `CHARGING`. `AGV.utilization()` is the share of time in `BUSY_STATES`: the two travels, `SERVICE` and the two waits of a travel or a mission.

**Fleet** --- Owns the vehicles of one `AGVType`, their missions and the commands that change them (`assign`, `revoke`, `replace_pallet`, `send`, `charge`). It takes no decision: it never chooses a vehicle, a station, a parking area or a moment. Its `traffic_controller` decides which vehicles may move (default `FreeFlowController`, see [Traffic control](#traffic-control)) and its `router` chooses their routes (default `ShortestDistanceRouter`, see [Routing](#routing)).

**Coordinator and slots** --- One `Coordinator` per environment owns the fleets, the open transport requests and the decision round, and asks a `Controller` for decisions at the end of each instant at which something happened. The controller bundles three slots, charging, dispatch and rest, which you choose from the stock ones (`NearestIdle`, `RoundRobin`, `StayInPlace`, `NearestParking`, `ThresholdThenFull`, `EnergyAware`) or write yourself. See [Decision slots, the coordinator and the controller](decisions.md).

**Failures** --- A run that cannot continue ends with a `RunFailure` of one of four kinds: `invalid_decision`, `deadlock`, `battery_depleted` and `stalled`, with a diagnosis. An emptied battery ends the run; no vehicle is left stranded.

**Metrics** --- Collectors on the event bus, bound to a fleet and attached with `collector.attach(env)`. `FleetTimeSeries(fleet)` records time-series data (fleet utilization, open requests, cumulative missions and the fill of every buffer) and provides plot methods: `plot_fleet_utilization()`, `plot_open_requests()`, `plot_throughput()`, `plot_buffer_fill()`. `FleetKPIs(fleet)` computes window-aware KPIs, keyed `"<fleet id>/<kpi>"` (see [Fleet KPIs](#fleet-kpis)). `TrafficKPIs(fleet)` counts the fleet's traffic waits, deadlocks, reroutes, make-way moves and give-ups (see [Traffic KPIs](#traffic-kpis)).

## Traffic control

### The two controllers

A traffic controller grants each AGV the right to move. A travel asks it for a claim before entering the arcs ahead; the fleet also tells it where the AGVs start and when one becomes idle.

- `FreeFlowController` (the default) grants everything at once. Vehicles never wait for one another and can share nodes and lanes; it creates no entities and emits no traffic events. Use it when traffic is not what the study is about: travel times are those of a vehicle alone on the layout. One controller serves one environment: registering a fleet of another environment raises `ValueError`, and fleets of different environments each take their own controller, as they do by default.
- `ReservationController` enforces occupancy. An AGV moves only on resources it holds, so two vehicles never share a node beyond its capacity and never meet head-on on a lane. Use it when congestion, blocking and waiting are part of what you measure. It requires every vehicle type of its fleets to have a `length` (`register_fleet` raises `ValueError` naming the type otherwise).

```python
ReservationController(
    env=env,
    graph=env.layout.graph(),
    node_capacity=1,  # default capacity of a node
    derive_corridors=True,
    hold_back_dead_ends=True,
    policy=None,  # default StandardTrafficPolicy()
    priority_fn=None,  # agv -> float, higher first; default 0
    no_corridor=(),  # ids of nodes no corridor is derived over
)
```

The `priority_fn` of `ReservationController` (no other component takes one) must be a pure function of the model's state, and how many times the controller calls it for an AGV is not specified: the idle search calls it for the candidates it examines, which are fewer than all of them (see [The idle search](#the-idle-search)). In a run of this work's acceptance, a `priority_fn` that draws from a random generator of its own gave a different run in 15 of 20 random worlds when the number of calls changed; a function of the AGV alone gave the same run in all 20.

Fleets register in their constructor and, on a reservation controller, must do so before the environment is activated (a later one raises `RuntimeError`; under `FreeFlowController` a fleet may be built after activation); the network is built by an activation initializer of the controller. A fleet on a reservation controller is passed as `Fleet(traffic_controller=controller)`. Several fleets share one controller, because an environment has one network. Assigning `AGV.current_node` directly after activation bypasses traffic.

### The traffic network

The controller derives its resources from the layout's network when the environment is activated. Node capacities and zones belong to the network, so they are declared with it (`capacity`, `capacities` and `zones` of `Explicit`, `capacity` and `zones` of `Lattice` and `Lanes`, the `capacity` of a network override; see the [layout guide](layout.md#traffic-fields-schema-11)); the controller has no arguments for them.

- **Nodes.** A node's capacity is the first of: the `capacity` of a network override of the node; the node's own capacity (`Explicit(capacities=)`, or the `capacity` of an explicit node in a layout file); the network's `capacity` (of `Explicit`, `Lattice` or `Lanes`); the sum of the capacities of the facilities on the node (a `ParkingArea`'s capacity, a `ChargingStation`'s slot count); `node_capacity`. A declared capacity smaller than the facility sum, the network's included, is logged as a warning at activation: `Explicit(graph, capacity=3)` gives capacity 3 to a node whose facilities sum to 5.
- **Segments.** One per pair of adjacent nodes, shared by both directions, with the arc's length. Its id is the two node ids in sorted order joined by `~` (`"C1~J"`). A segment is held with a direction. On a single-lane segment every holder has the same direction, and the extents of the holders (see below) must fit in its length. A vehicle that claims a single-lane segment again in the other direction while its body still lies on it (it reverses) holds it in both directions: no other vehicle is admitted onto the segment, in either direction, until the body as it arrived has left it (the vehicle starts its own leg over the segment, it has travelled far enough for its tail to clear the segment, which for a speed profile without kinematic limits counts at the arrival that ends that arc, or it comes to rest on a node of capacity above 1) or the segment is released. A vehicle waiting for the segment then names the reversing one as its blocker. On a segment whose arc has `passing=True` the test counts only the holders in the same direction, so opposite traffic may be on it at once.
- **Zones.** A zone, declared as `zones={id: {"capacity": 1, "hold_back": False, "members": [...]}}` with the network, is a set of nodes and node pairs (segments) of which at most `capacity` AGVs may hold any member. In `Explicit`, a member is a node id (`"J"`) or a pair of ids (`("X", "J")`), the segment between the two nodes; the controller's zones are `Zone(id, members, capacity, hold_back)` values over the resolved nodes, ordered by zone id, and the `zone` entity lists its members as nodes in id order, then segments. An AGV holds the zone while it holds any member. With `hold_back=True` the zone is claimed one leg before its first member, so that an AGV that cannot enter waits outside it.
- **Corridors.** Derived when `derive_corridors` is true: a maximal chain of at least two two-way, non-passing segments whose interior nodes have exactly two neighbours and capacity 1, between two **ports**, nodes with three or more neighbours or capacity above 1, and with no node of a staging row among its nodes (see [Lanes](#lanes-the-rows-of-a-staging-area)) nor, ports included, a node whose id is in `no_corridor` (empty by default; the warehouse plant passes the nodes of its rack aisles, each a zone of its own). An id of `no_corridor` that is not a node of the graph raises `ValueError` at activation, whether or not corridors are derived, and a single string, which would be read as its characters, raises `TypeError` at construction. Its id is `"corridor:<smallest interior node id>"`. Vehicles in a corridor all travel in the same direction: an AGV going the other way waits at the port until it is empty of oncoming traffic. A cycle with no port is not a corridor; the controller logs it once at activation.
- **Dead-end branches.** From every leaf (a node with one neighbour), whatever its capacity, the controller walks through nodes with two neighbours and capacity 1 to the first node with three or more neighbours or capacity above 1, the **root**. The walked nodes form a branch. An AGV that enters a branch claims everything down to the end of its route in it before it leaves the root, so a vehicle that cannot get in waits where it does not block the way out. `hold_back_dead_ends=False` turns the rule off. A line whose two ends are both leaves of capacity 1 has no passing place and no branch.

For example:

```
                PARK  parking area, capacity 2
                  |
    BAY ---- X ---- J ---- C1 ---- C2 ---- K ---- OUT
                                           capacity 2
```

Here `C1~J`, `C1~C2` and `C2~K` with the interior nodes `C1` and `C2` form `corridor:C1`, between the ports `J` (three neighbours) and `K` (capacity 2). `BAY` and `X` form a branch with root `J`; `PARK` and `OUT` are branches of one node, with roots `J` and `K`. For an AGV at `C2` travelling to `BAY`, the claim for the leg from `C1` to `J` also covers the legs to `X` and `BAY`, because `J` is the root of their branch: the AGV does not leave the corridor until the branch is free.

The same layout with two carts, the parking area, an explicit capacity on `K` and a zone that admits one vehicle at a time around `J`:

```python
from simulatte.environment import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    NearestIdle,
    NearestParking,
    Node,
    ParkingArea,
    ReservationController,
    SKU,
    TrafficKPIs,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit

with Environment() as env:
    bay, x, j, park = Node("BAY", 0, 0), Node("X", 10, 0), Node("J", 20, 0), Node("PARK", 20, 10)
    c1, c2, k, out = Node("C1", 30, 0), Node("C2", 40, 0), Node("K", 50, 0), Node("OUT", 60, 0)
    graph = LayoutGraph(
        [bay, x, j, c1, c2, k, out, park],
        [Arc(bay, x), Arc(x, j), Arc(j, c1), Arc(c1, c2), Arc(c2, k), Arc(k, out), Arc(j, park)],
    )
    layout = env.layout
    layout.set_network(
        Explicit(
            graph,
            capacities={"K": 2},  # K gets capacity 2
            zones={"junction": {"capacity": 1, "members": ["J", ("X", "J"), ("J", "C1"), ("J", "PARK")]}},
        )
    )
    box = SKU("box", weight=1.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=layout.node("BAY"), capacity=10, source=[box], pick_time=5.0)
    line = Buffer(env=env, name="Line", node=layout.node("OUT"), capacity=10, sink=True, put_time=5.0)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=1.5, acceleration=0.5, deceleration=0.5),
        battery_capacity=None,
        length=1.2,  # required by ReservationController
        min_gap=0.3,  # extent 1.5
    )
    agvs = [AGV(env=env, agv_type=cart, initial_node=layout.node("PARK")) for _ in range(2)]
    parking = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=2)  # PARK gets capacity 2
    for agv in agvs:
        parking.arrive(agv)  # the vehicles start parked
    traffic = ReservationController(env=env, graph=layout.graph())
    fleet = Fleet(env=env, graph=layout.graph(), vehicles=agvs, parking_areas=[parking], traffic_controller=traffic)
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
    )
    kpis = TrafficKPIs(fleet).attach(env)
    for _ in range(3):
        coordinator.request(store.available(box), line)
    env.run()
    print(kpis.scalars())
```

The resources of a run appear in the trace: each segment is a `segment` entity (fields `source`, `target`, `length`, `forward`, `backward`), each zone and corridor a `zone` entity (`rule`, `capacity`, `members`, `reserved_by`, `orientation`), and nodes record their holders in `reserved_by`. These entities exist only under `ReservationController`.

### Vehicle length

`AGVType.width` (keyword-only, finite and not negative, `None` by default) is the width of the vehicle. It is descriptive: no component reads it, and it changes no result of a run. The layout and Studio read it. A type that declares a positive `length` has a size, `AGVType.size`, which is `(length, width)`, with half the length for a `width` of 0 or `None`. The layout writes the size to the vehicle's target, and the vehicle's placement footprint becomes `length` along its heading by `width` across it, which Studio draws and uses to set the nominal width of lanes (see [the Studio map](../studio/map-sizes-and-positions.md#give-a-vehicle-its-size)). A `length` of 0 or `None` means no size is declared: the footprint stays 1 m by 1 m. A footprint you give the vehicle with `layout.place(agv, footprint=...)` wins over the type's size.

`AGVType.length` is the length of the vehicle and `min_gap` (default 0) the distance it keeps to the vehicle ahead; the **extent** is `length + min_gap`. As the vehicle travels, the controller keeps every node and segment under its body held: a node until the front is one extent past it, a segment until the front is one extent past its far node. A vehicle that stops keeps what its body covers. With a length of 0 and no gap, a node is released the instant the AGV leaves it and a segment the instant it reaches the far node; a positive length makes vehicles hold more and follow each other at a distance.

When an AGV comes to rest on a node of capacity above 1 (a bay with several slots, a charger, a parking area, a passing place), its whole trail is released: such a node has room for whole vehicles. The model does not track a rigid body through a reversal: the body is taken to be the last extent of the path travelled.

### Claims, waiting and release

For each leg `u -> v` of its route an AGV needs the segment in its direction, the node `v`, and every zone and corridor containing them, less what it already holds. The dead-end, corridor and hold-back rules above can extend a claim over several legs. A claim is granted all at once or not at all. Pending claims are queued by priority (`priority_fn`, higher first) and then by request order, and after every request, release and withdrawal, and when a reversing vehicle's body has left a segment that a pending claim needs, the controller grants every claim that has become admissible. A fairness rule stops a stream of vehicles in one direction from starving a vehicle waiting to go the other way through a corridor or segment.

An AGV requests ahead of itself (see [Look-ahead](#look-ahead)). When it reaches the last node it holds with its next claim still pending, it stops and waits: `traffic.wait_started` names the next node, the resources still needed and the vehicles that hold them. The wait ends with `traffic.wait_ended` and the reason `granted`, `rerouted`, `stepped_aside`, `gave_up` or `interrupted`. While it lasts, the AGV's `wait` state field holds the announcement (`since`, `node`, `resources`, `blockers`); `traffic.wait_ended` sets it back to null. In the same way the `route` field holds the route of the travel under way (`nodes`, `destination`, `reason`, from its last `agv.routed`) and is null once the travel ends. Both are kept whether or not anything observes the run. Resources are released as the tail of the vehicle clears them (`traffic.released`), and a granted resource is never taken back.

### The policy

While an AGV waits, the controller asks its `TrafficPolicy` what to do. The policy returns reactions, tried in order until one succeeds:

| Reaction | Succeeds when |
|---|---|
| `KeepWaiting(review_after=None)` | always; with a delay, the policy is asked again after it |
| `Reroute(avoid, max_cost_ratio=None)` | the fleet's router finds a route around `avoid` whose first claim is admissible now and, with a ratio, whose cost is at most that ratio times the cost of the route without `avoid` |
| `StepAside(target=None)` | the target, or the node of the standard search, can be reached with a first claim admissible now; the AGV then routes to its goal again |
| `GiveUp(retry_after=1.0)` | the travel accepts to end (`GAVE_UP`); a travel with cargo on board never does. The delay, positive and finite, is passed to the travel's `give_up` hook |

`StandardTrafficPolicy(reroute_after=30.0, max_detour=1.5, max_resolutions=8, max_give_ups=3, retry_after=1.0)` is the default. When a wait starts it keeps waiting. At each review, every `reroute_after` time units, it tries a reroute around the blocked resources that costs at most `max_detour` times the remaining route, then keeps waiting. A travel stops being rerouted after `max_resolutions` reactions. A review is scheduled only while the network changes: a wait in a network where nothing moves gets at most one more review, so a run with a standing wait still ends.

`WaitOnly()` is the reference policy: every blocked vehicle keeps waiting without a review, no deadlock is broken (the run fails with `RunFailure(deadlock)`) and no idle vehicle is asked to make way (`make_way_target` answers `StayIdle()`), so a wait behind an idle vehicle is reported stuck and goes on.

A policy implements three methods: `on_blocked(wait, view)`, `on_deadlock(waits, view)` and `make_way_target(blocker, wait, view)`. `TrafficWait` carries the AGV, its claim, the start time, the blockers (`Blocker` values with the AGV, its `Disposition` and the resources it blocks), the number of reviews, the remaining route, whether cargo is on board, the reactions staged for this travel (`resolutions`), the priority and the give-ups that count against the policy's bound (`give_ups`: the mission's so far for a travel of a mission; for a rest or make-way move, the vehicle's give-ups of moves since one of its moves arrived or one of its missions concluded; for a charge's travel, the charge's). The `TrafficView` gives read-only access to the network: capacities, holders, pending claims, dispositions, routes and admissibility. The policy never moves anything itself. Subclassing the standard policy is the shortest way to change one decision:

```python
from simulatte.intralogistics import KeepWaiting, Reroute, StandardTrafficPolicy


class EagerReroute(StandardTrafficPolicy):
    """Look for a detour as soon as a wait starts, not after `reroute_after`."""

    def on_blocked(self, wait, view):
        if wait.reviews == 0 and wait.resolutions < self.max_resolutions:
            avoid = frozenset(resource for blocker in wait.blockers for resource in blocker.resources)
            return (Reroute(avoid, max_cost_ratio=self.max_detour), KeepWaiting(self.reroute_after))
        return super().on_blocked(wait, view)


traffic = ReservationController(env=env, graph=env.layout.graph(), policy=EagerReroute())
```

### Idle vehicles: make way, service nodes, parking

An idle AGV that stands in the way of a waiting one is asked to move: the controller takes the policy's `make_way_target`, or, when it returns None, the standard search, and calls `fleet.make_way(agv, target)`, which hands the request to the fleet's coordinator (`Coordinator.make_way`; a fleet without a coordinator refuses). When it returns `StayIdle()` the fleet is not asked and the AGV stays, as when the fleet refuses. The search looks outwards by router cost for the nearest node with a free slot that is not on the remaining route of the waiting vehicles, unless it would still have a free slot for each of them after the move; it prefers the cheapest parking area with a free slot, and avoids service nodes, roots of dead-end branches, nodes that other pending claims need and nodes inside a zone or corridor that is closed to the AGV now (a node with a free slot inside a full zone is no place to rest: the AGV would stop short of it, in the way). When nothing qualifies, a service node or root with room to spare is taken. The move is `Fleet.send` with the purpose `make_way` (`agv.routed` with that reason), and a mission or a charge decided for the vehicle meanwhile interrupts it where the vehicle comes to rest.

`TrafficController.idle(agv)` is how the controller is told that an AGV has come to rest without a travel where it stands, or cannot move: the coordinator calls it for a vehicle that has become idle or whose mission was returned, and the travel executor when a run stalls (a stalled AGV is not asked to make way; the waits it blocks are checked for the stuck condition at once).

**What a make-way request may do.** `Coordinator.make_way(agv, target=None, *, concerned=())` returns whether a move was started. Nothing happens, and it returns false, in these cases:

- the vehicle cannot be moved: it is not idle, or has something in progress, or a queued mission. Two exceptions may be moved: a vehicle in `CHARGING_WAIT` whose charge request is queued at a full station and that stands still, whatever its queue, and a vehicle standing out the retry delay of a give-up (its mission is back at the head of its queue), which is moved out of the way and whose delay keeps running;
- there is no target, or the target is the vehicle's node, or the fleet's router cannot reach it (asked with the purpose `make_way`), or it is the node of a parking area whose places are all taken;
- the vehicle's previous make-way move ended at this instant on the node it started from (`Fleet.move_returned`: sending it again would end the same way);
- the target is a node from which the router finds no route to where the vehicle must go next, when its work is decided: the station of a charge that is queued or reserved, or the origin of the mission whose retry delay it stands out. The standard search leaves such a node out and searches again;
- the vehicle is in a chain of moves and the target, or the node the move would start from, is a node it already made way from (below).

A target that is the node of a parking area of the fleet reserves a place of the first area there with one available.

A limit of the make-way search: a make-way move may rest a vehicle on the parking node of another fleet, which takes room that a reservation of that fleet counts on.

**The chain of make-way moves.** A vehicle that makes way, and is then asked to make way again from where it came to rest, could go round the network without end. Within one chain of moves it does not make way to, or start a make-way move from, a node it already made way from, which bounds a chain by the number of nodes. The chain ends when the vehicle starts a mission, or becomes idle where it blocks no wait and may stay: off a service node. While it lasts, the nodes it made way from are no rest target either (`View.standard_target`, `NearestParking`), and `View.made_way_from(agv)` lists them. A vehicle that must move off a service node and finds no target stays there, as does one whose only candidates are the nodes of its chain; it keeps the chain until it starts a mission or rests elsewhere.

**A limit of the standard search: a vehicle longer than its last leg.** The search checks the target node against the remaining route of the waiting vehicle, but against the pending claims only the segment, zone or corridor of the last leg of the route. A vehicle whose length plus minimum gap exceeds that last leg rests with its tail on the node before the target, which may be a node or segment that the waiter needs, and the vehicle that waited for it waits again. A chain of waits that ends in such an idle vehicle is a stuck wait, which the controller does not break, and it stands to the end of the run. The lane stress met it with vehicles of 1.6 m on legs of 1.0 m (seed 9940095 under the standard policy), where it ended with a vehicle holding a row. Nothing in the library checks a layout against it: with a `length` or a `min_gap` on the vehicle type, check that the last leg to a rest or make-way target is longer than `length + min_gap`. That is a heuristic, not a guarantee: it keeps the tail of a vehicle that stops short off the node before the target, and it does not show that no waiter needs a node or segment that the vehicle's body still covers.

**Service nodes** are the nodes a holder serves its positions from (a buffer's, a stand's or a dock's node, a rack's aisle nodes, and a staging area's position and access nodes with the junction of each row) and the nodes of the fleet's charging stations (`fleet.service_nodes`), computed at activation. Under a controller that enforces occupancy, no vehicle may rest on one. This replaces the clearing of service nodes that the coordinator of 0.18.0 did by itself (see the [changelog](https://github.com/dmezzogori/simulatte/blob/main/CHANGELOG.md)): moving off is now a decision of the rest slot (`StayInPlace` and `NearestParking` make it), `Stay` on a service node from which the standard search finds a node is an invalid decision, and the round fails the run when a controller that decides rest leaves an idle vehicle there (rule `stay_on_service_node`; see [the decisions guide](decisions.md#the-service-node-rule)). A vehicle whose last rest move ended at that instant where it started may stay for that instant.

**Parking.** A move to the node of a parking area with a place available reserves the place at the decision (`parking.reserved`); the vehicle takes it on arrival (`parking.entered`) and gives it back when it next departs from that node (`parking.left`), and a move that ends elsewhere, or is interrupted by a mission or a charge, releases the reservation (`parking.released`). A full area is not a valid target: `Fleet.send` refuses it with `parking_full`. This holds under both controllers. AGVs placed on a parking node at activation take a place only if `ParkingArea.arrive(agv)` is called for them before activation.

### Deadlocks and stuck waits

The controller looks for a deadlock each time an AGV starts to wait: a set of waiting AGVs none of which could proceed even if every vehicle outside the set released everything. Such a set is never a false positive. The policy's `on_deadlock` proposes reactions (the standard policy moves the least important member first: lowest priority, unloaded before loaded, latest to wait) and the controller stages the first that succeeds; `traffic.deadlock` reports the members, the victim and the action (`reroute`, `step_aside` or `give_up`). When no reaction succeeds, the action is `unresolved`: the controller logs an error and the run fails with `RunFailure(deadlock)`, whose diagnosis names the members, what each holds and what its claim still needs, and the members whose reactions were tried. Nothing happens after the failure: `env.run()` raises it, the model stays as it was, and `run.failed` is the last event.

A wait is **stuck** when every vehicle that blocks it is idle or stalled, or is itself waiting in a stuck wait (a cycle of such waits counts). This is not a deadlock: deadlock detection ignores vehicles that are not waiting, so two waiting AGVs that block each other only because an idle one holds a slot between them are not a deadlock. The controller emits `traffic.wait_stuck`, with the blockers and their dispositions, and logs a warning, once per wait: at a review that keeps the wait waiting, when a blocker comes to rest or stalls and does not move, and for the waits behind a wait just reported. A wait with no review scheduled (it sleeps, or its policy asks for no review) is checked whenever the controller is entered for something other than a grant or a release: when a wait opens, a claim is withdrawn, a review ends, or a vehicle comes to rest or stalls; a wait that a review already scheduled will reach is left to that review. A wait whose policy asks for no review that becomes stuck through a grant or a release (a blocker that moves on and frees what it held) is reported at the next of those occasions, not at that instant; a run cut by `until` in between ends without the report, and so does a run in which no such occasion follows: at natural quiescence that needs every vehicle still moving at that instant to end serving for ever (a pick waiting for stock). A stuck wait can still end if traffic changes. A stuck report changes no mission: standing waits leave their missions as they are, and `env.run()` without `until` still returns unless a deadlock that no reaction resolves fails the run. Under `WaitOnly` a vehicle that waits for ever behind an idle one shows in the KPIs (`stuck_waits`, `blocked_time`) and does not fail the run by itself.

An unloaded AGV that gives up a travel of a mission puts the mission back at the head of its queue (state `confirmed`, `mission.state_changed` with the reason `gave_up`) and counts the give-up; the wait's `give_ups` is that count. The policy's `GiveUp(retry_after)` carries a positive, finite delay: the vehicle stands out the delay in `TRAFFIC_WAIT` where it stopped, then the mission starts again, and meanwhile it may be revoked, reassigned or moved out of the way (see [Pallets, positions and missions](pallets-and-missions.md#give-ups)). The give-up of a rest or make-way move ends it where the vehicle stopped, with no delay and no event, and counts for the vehicle: its moves' give-ups add up until one of its moves arrives or one of its missions concludes, and the wait of a move carries that count as `give_ups` (a mission's give-ups stay its own). The standard policy offers a give-up only while the wait's count is below `StandardTrafficPolicy(max_give_ups=3)`; with `max_give_ups=0` it offers a give-up to no member. A charge's travel that gives up keeps the charge's reserved place, and the vehicle stands out the delay in `CHARGING_WAIT` where it stopped (see [Pallets, positions and missions](pallets-and-missions.md#give-ups)); the charge counts its give-ups. Past the bound a member is not moved by a give-up: when nothing else resolves the deadlock it stands, and the run fails with `RunFailure(deadlock)`. Without the count of moves, a rest slot that sends a vehicle again after each give-up could repeat the same deadlock for ever. The bound on give-ups and the delay belong to the policy (in 0.18.0 the coordinator held the bound), and a policy that offers `GiveUp` must check `wait.give_ups` itself: nothing else refuses a give-up of an unloaded travel. A loaded travel never gives up.

### Designing a layout that avoids deadlocks

Standing deadlocks and stuck waits come from layouts with no place for one vehicle to let another by. Two vehicles that meet head-on on a single lane cannot pass, and an idle vehicle needs somewhere to go. In practice:

- **Give vehicles a place to pass.** A siding (two lanes between two junctions), or a lane authored with `passing=True` whose end nodes have room for two vehicles, lets opposite traffic pass. See the warning on capacity-defined passing places under [Known limits](#known-limits).
- **Give nodes room.** A capacity above 1 on junctions, bays and charger nodes lets a vehicle wait there without blocking the one that has to get past.
- **Give idle vehicles somewhere to go.** Parking areas off the main lanes are where make-way and rest moves send idle vehicles; without them, idle AGVs end up on lanes and in front of bays.
- **Use one-way loops** around bays and in busy areas, so that vehicles do not meet head-on at all.
- **Split long arcs into blocks.** A claim holds a whole segment, so on a long arc a follower waits until the leader has left it. `block_length` in the network declaration replaces every arc longer than it by equal pieces, with generated nodes named `"<a>~<b>#<k>"` (`a` and `b` the endpoint ids in sorted order, `k` counted from `a`; see the [layout guide](layout.md#traffic-fields-schema-11)). For a graph you write by hand, `LayoutGraph.subdivide(max_length)` does the same before you declare it with `Explicit`, with the same nodes and the same arc lengths to the float; it refuses a graph the layout built. With a profile that has kinematic limits, a straight line takes the same free-flow time however many nodes split it.

The [traffic example](../examples/intralogistics.md#traffic) runs a two-way corridor with one-way loops at the bays and a siding that doubles as the parking area.

### Lanes: the rows of a staging area

A staging area's rows are lanes: one vehicle at a time, entering and leaving a row by the same end. The area keeps
pallets out of a row's way (`lane_blocked`, `lane_conflict`: see [Staging areas](pallets-and-missions.md#staging-areas));
the traffic side is the network's, with no claim rule of its own. A row is a chain of nodes, its start access node, the
nodes of its positions and its end access node, and each access node joins an aisle at a **junction**, a node outside
the area, which is the row's only way out on that side.

**The declaration.** The network declares one zone for each row, with the network (the `zones` of `Explicit`; see the
[layout guide](layout.md#traffic-fields-schema-11)): capacity 1, `hold_back` true, and as node members every node of the
row, the two access nodes included. The segments between consecutive row nodes may be members too; no other node or
segment may.

```python
chain = ["SA0", "P00", "P01", "P02", "P03", "EA0"]  # a row: start access node, four positions, end access node
zones = {"row:0": {"members": [*chain, *zip(chain, chain[1:])], "capacity": 1, "hold_back": True}}
env.layout.set_network(Explicit(graph, zones=zones))
```

`StagingArea` refuses any other declaration when the layout is prepared, at activation, or at once when it is made after
the layout is prepared, with a `LayoutError` that names the area, the row and the fault:

- no node of a row (position or access node) is a node of another staging area's row: a node belongs to one area;
- consecutive row nodes must be joined by arcs in both directions;
- each access node has exactly two neighbours, ignoring direction: its row end and a junction that is not a node of the
  area;
- exactly one zone touches the row, of capacity 1 and with `hold_back`, whose node members are exactly the row's nodes
  and whose segment members join consecutive row nodes (a zone over the positions only, or with an extra node, is
  refused);
- no position is joined, in either direction, to a node of another row of the area or of another staging area, and no
  junction is a node of another area's row: **rows may not be joined to other rows**.

Lanes are fixed at activation. The fleet computes its lane nodes, the lane of each, and its service nodes then, and the
reservation controller leaves the lane nodes out of corridor derivation then, from the areas that exist: an area built
afterwards checks its own rows, as above, but no fleet sees it, and a vehicle added to a fleet afterwards is not checked
against the rows. A vehicle placed on a lane node at activation raises `ValueError` naming the vehicle and the lane.

**Where a vehicle waits.** With `hold_back`, the zone is part of the claim of the leg onto the row's junction, granted
all or nothing together with the rest of the claim. A vehicle that finds the row held therefore waits on the node before
the junction, and the junction stays free for the vehicle inside to leave by. This is why the zone covers the access
nodes: over the positions only, the claim of the leg onto the access node would carry the zone, the waiting vehicle would
stand on the junction, and every wait for an occupied row would end in a deadlock. For the same reason **junctions are
service nodes**: a travel that starts on a junction claims the zone with its first leg and would wait where it blocks the
way out, so no vehicle rests there.

For the same reason a mission given to a vehicle on a rest or make-way move does not start on a junction of the row its
first travel enters. The move would come to rest on that junction (it was on its way to it, or it stood on it, waiting
in traffic or turning); it goes on to the next node of its route that is not such a junction instead, and the mission
starts there. `Fleet.start_node(agv, pick_up=position)` and `View.node(agv, pick_up=position)` give that node, and
`Fleet.assign` checks the mission's routes from it; without `pick_up` they give the node the move would stop on for any
other work. Two cases keep the junction: a move whose goal is the junction (only a make-way move can have one, since a
rest move may not end on a service node) ends there, and so does a move whose run cannot leave the junction (a stalled
run). A charge stops the move where it always did, and so does a mission whose first travel enters no row or another
row: its travel leaves the junction without waiting for that row.

The rule does not look at whether the row is held, so its cost is paid also when the row is free: the mission goes back
to the junction, once round the loop on one-way aisles, one node back on two-way aisles. From the instant the mission is
assigned until the move reaches its stop, the move refuses a reroute, a step aside and a give-up: while it waits on the
junction for its next node it does not yield, and under the standard policy a deadlock in which it is the only vehicle
that could give way (head-on with a loaded vehicle that has no way round) fails the run with `RunFailure(deadlock)`. A
mission revoked before the vehicle comes to rest and replaced by another, or one whose pallet is replaced, keeps the
junctions of the first mission. When the wait on the junction is a stuck wait behind an idle vehicle, the mission stays
`confirmed` and unstarted, holding its exit and destination reservations; `revoke` it to free them. And a wait on the junction that the traffic policy has already ended with a give-up, a
reroute or a step aside, in the same instant and before the mission is assigned (only a `Fleet.assign` from a process of
your own can come between; a decision round cannot), stops the move where it stands, on the junction, as
`start_node` predicts.

**No corridor through a row.** A row between two junctions is a chain of nodes with two neighbours each, which the
`ReservationController` would otherwise derive as a corridor (a chain between two ports). It derives no corridor that
has a node of a row (an access node or a position) among its nodes, so the row's zone alone governs the row: a corridor
kept by a vehicle standing on one junction would block the way out of a vehicle in the row by the other end, and in the
lane stress rows then stayed held to the end of a run under `WaitOnly`. Corridors that touch no row are derived as
before, so a model without a staging area is unchanged; in a model with one, the corridors through its rows are absent,
also from the recorded state (a corridor is recorded as a `zone` entity with the rule `same_direction`).

Two consequences follow from counting every node of a corridor, its ports included:

- A corridor that touches a row only at a port is not derived either: a chain from a position joined to a node outside
  the rows, or from an access node given capacity 2. Fleet routes enter and leave a row only by its access nodes, so
  such a chain carries no route into the row.
- A chain through a row is dropped whole. When a row's junction has only two neighbours, the chain runs on past the
  junction to the next port, and its stretch outside the row gets neither a corridor nor a zone: two vehicles can meet
  head-on there, which under `WaitOnly` is a deadlock that a corridor would have prevented. Give each row's junction
  three or more neighbours (a junction on an aisle that runs on in both directions does), as the examples and the
  stress worlds do.

**Routes.** Routers know nothing of rows. Every route of the fleet layer that starts or ends inside a row is composed: the
router's route outside the rows, and the row's own path inside (`lanes.lane_route`). A vehicle that leaves a row follows a
fixed *head* (its nodes back to the access node of the side it entered by); a vehicle that goes to a position ends with a
fixed *tail* (the access node of the operation's side to the position). The plain route is asked first and kept when it
already has that shape, so the router's kept searches still serve most requests; otherwise the router is asked once more
with the other lane nodes avoided, and the route that has the shape is the answer, or there is none. A vehicle leaves a row
by the end it entered, whatever is nearer, and a leg whose vehicle already stands on its goal is not travelled. The view's
`route_cost` and `energy` and every route check of a fleet command compose in the same way, so a position in a row costs
what its travel costs, and a node of a row that the vehicle is not in costs `inf`. The stock dispatch slots ask the origin's
and the destination's `check_reachable` as well as the routes, so they never propose what a holder would refuse and can be
used with every holder. The travel's reroute and step aside are not offered while the vehicle is inside a row, on its head
or its tail, and a step aside by a vehicle whose travel enters a row never lands on either junction of that row.

**A row held by a vehicle with no mission.** A vehicle that has dropped off in a row and has nothing to do holds its zone
until it leaves. The round does not fail it: when the standard search finds no way out at that instant the vehicle may
stay, and the stock rest slots keep it and ask again when another vehicle releases what blocks it (`WAY_FREED`) or a place
is freed (W68). Under `ReservationController` that covers the usual ways out: the vehicle that held the junction moves
on, and the kept vehicle is asked again at that release. It can be asked late when its way opens without a release (a
segment or corridor renewed in a new direction), and under a traffic controller of your own that does not call
`Coordinator.released` it waits for a `PLACE_FREED`. A rest slot of your own must ask again too, or
the row stays held. A vehicle that stands out the retry delay of a mission or a charge in a row (`View.delayed`) holds it
too, and the stock rest slots leave it where it is until its retry or a make-way move ends the delay.

Rows are still held without a mission for a while in some runs, and that is not the rest slots' doing. In the reviewer's
lane stress of stage 4 (600 `WaitOnly` worlds from 9940000, run on `a8015033` with each retry rule switched in memory,
`specs/research/2026-12-02-warehouse-retry-rule.md` §4.1), nine runs hold a row for more than 60 s: the same nine seeds
under the rule of that commit and under the two release-driven rules (the one built here among them), eight of them and
one other under 0.18.0's single decision; under those three no vehicle is left idle on a service node with a way out
free (three are under 0.18.0's rule). In eight of them the holder is a vehicle on its rest move, in
`TRAFFIC_WAIT` on its access node, waiting for its junction, on which a through vehicle waits on its own move for the aisle
ahead; the ninth left after 71 s. These are rest moves that wait in traffic, which no rule of asking again changes.

**Limits.**

- *Two-way aisles.* Through traffic toward a vehicle that waits for a row on a two-way aisle closes a cycle: the waiter
  stands on the node before the junction, the through vehicle arrives from the other side, takes the junction and waits for
  the waiter's node, the waiter waits for the row, and the vehicle in the row waits for the junction. Under `WaitOnly` this
  is a deadlock, and the standard policy resolves it by a reroute. A layout whose aisles are one-way, with the rows the
  only two-way pieces, has no such cycle (the [components example](../examples/intralogistics.md#components) is built so).
  In the random worlds of the lane stress, recorded in the repository's acceptance record
  (`specs/research/2026-12-02-warehouse-2-acceptance.md`; two ranges of 2,000 worlds on `7dfd1933`), two-way aisles
  account for every deadlock that involves a row under `WaitOnly` (47 of 1,236 failed runs in one range and 53 of 1,222
  in the other).
- *Waiting off the junction is not guaranteed by a rule.* The rules above keep the waits for a row off the junctions in
  the cases examined, and the stress checks it after every event, but together they do not establish it. One case was
  found and is closed: before the rule on interrupted moves, a mission given to a vehicle whose rest move was about to
  stop on the junction of the mission's row started there and waited for the row on it, and under `WaitOnly` that was a
  deadlock with the vehicle leaving the row. Still open: a vehicle that a make-way move leaves idle on a junction and that
  is given a mission into that row before a rest slot moves it. A vehicle can also wait on a junction for something else
  (in the stress, one that stepped aside along an aisle waits on a junction for the next aisle node; a move that goes on
  past a junction for a mission may wait there for its next node), and while it does it blocks that row's way out.
- *Consecutive junctions.* When the node before row `r`'s junction is row `r - 1`'s junction, the vehicle waiting for row
  `r` stands on the other row's way out. A layout that puts a node between consecutive junctions avoids it.

### Known limits

- **Passing places defined by node capacity.** A vehicle that cannot enter a corridor or a dead-end branch waits one node before its port or root, also when the port or root has capacity above 1. Two vehicles that meet head-on at such a node therefore deadlock, and one steps aside, where they could have passed each other on the node. Authoring `passing` segments, or a siding, gives a passing place that works.
- **Make-way is not transitive.** An idle blocker whose only free neighbours are held by other idle vehicles stays, and the step-aside search excludes nodes ahead on the routes of the waits concerned even where a retreat exists. Small layouts without parking can therefore end with stuck waits and unresolved deadlocks. Parking areas, capacity above 1 and one-way loops avoid this.
- **The fairness rule lapses** when a vehicle that does not hold the corridor rests on a slot of the waiting vehicle's port.
- **Charging.** A vehicle charges only when the charging slot decides it, at one of two points: when it becomes idle, and before a queued mission starts. Travels do no energy planning, so a threshold that leaves too little for the next mission, or for the way to a station, empties the battery on the way, and the run fails with `RunFailure(battery_depleted)`. `EnergyAware` budgets the next mission and the way to the nearest station, and its `reserve` the moves that follow a decision.
- **Late grants.** See [Look-ahead](#look-ahead).
- **Lanes.** Two-way aisles next to a staging area can close a cycle through traffic and a vehicle waiting for a row, and
  consecutive junctions put a waiting vehicle on another row's way out; see [Lanes](#lanes-the-rows-of-a-staging-area).
- **Two-lane backbones** (the plant's interfaces). A backbone node that admits two vehicles, with passing arcs between consecutive nodes, breaks the cycle of a vehicle waiting for a row, the vehicle leaving it and through traffic; it does not make a network free of deadlock. Three or four vehicles on one backbone can still close a cycle under `WaitOnly`, with or without a row (four vehicles head-on across two consecutive nodes, each filled by two vehicles that wait for the other node, is the simplest). The limits and the two pinned examples are in [the plant guide](plant.md#known-limits-of-traffic).

## Motion

A vehicle whose speed profile has a `limits(load_weight, battery_level)` method (`TrapezoidalProfile` has one) moves in runs: from rest it accelerates, passes intermediate nodes at speed, and comes to rest only where it must. Its limits (`Kinematics(v_max, accel, decel)`) are sampled when it starts from rest and hold until it next stops; the speed is planned again at each node it reaches, and the profile of an arc is fixed when the vehicle enters it. Arc speed limits (`Arc.speed_limit`, positive and finite) cap the speed on their arc. Without kinematic limits a profile is traversed arc by arc, from rest to rest, with its `travel_time`. The `agv.move_started` motion of a run is a `piecewise` curve (phases of constant acceleration), which Studio plays back.

### Look-ahead

Under `ReservationController` a moving vehicle requests claims ahead until it holds the next arc plus its braking distance `v_max**2 / (2 * decel)` plus `Fleet(lookahead_margin=0.0)`. When every claim is granted at once, an AGV therefore has exactly the travel times it has under `FreeFlowController`. Holding the braking distance lowers the density of traffic on purpose; `lookahead_margin` adds to it.

Known limit: a claim granted late, after the vehicle has entered an arc whose profile already brakes for the end of its holdings, does not change that arc's profile. The vehicle finishes the arc as planned, at worst stopping at the node, and plans again there. The cost is at most one deceleration and acceleration per such node, and it shrinks with the block length.

### Turning

`AGVType.corner_speed` and `turn_time` take the heading change at a node in radians, in `[0, pi]`, measured between the chords of the arcs in and out. `corner_speed` caps the speed through the node (0 is a stop, infinity no cap; profiles with limits only). A positive `turn_time` stops the vehicle at the node and waits that long before it leaves. A vehicle's heading is that of the last arc it traversed (the `heading` field of its state) and is unknown after placement; an unknown heading turns for free. Both default to no effect. At rest a vehicle that cannot move and whose battery is empty or does not cover the next arc fails the run first ([Energy and idle power](#energy-and-idle-power)), before the turn wait and before any claim ahead; a type with idle power is checked again after the turn, whose idle power may empty the battery. A traffic wait counts only the time lost beyond the turn.

### Energy and idle power

Each arc depletes the battery on arrival by `depletion_fn(length, load_weight, average speed)`, with the travelled arc length; an energy that is negative or NaN raises `ValueError`. A run is planned to the end of its claims whatever the battery level: travels do no energy planning, divert to no charger and strand no vehicle. A drain that would take the level below zero (beyond a rounding tolerance of 1e-9 of the capacity) fails the run with `RunFailure(battery_depleted)` at that arrival, before `agv.move_ended`: the vehicle stays on the node it left, with its motion, its holdings and its level as they were. The diagnosis names the vehicle, its holdings and, in its detail, the level, the energy needed, the cause, the travel's purpose, the arc, its length and the remaining route. The cause is `arc` (the depletion of an arc), `idle` (idle power), `service` (the drain of a holder's service phase) or `empty` (see below). A run that starts at rest and whose limits cannot move the vehicle (the default profile's speed is proportional to the battery level, so it is 0 at a level of 0) fails in the same way at its start, before any segment, when the level is 0 or does not cover the energy of the next arc at speed 0; a vehicle that cannot move for another reason, with energy enough, stalls on its arc as before. With the default speed profile an undersized battery therefore shows as a slow vehicle before it shows as a failure: a nearly empty vehicle crawls, and the run fails only when a drain goes beyond the level or when the vehicle cannot start its next arc.

`AGVType.idle_power` (default 0) drains energy per unit time in every state except `CHARGING`, waiting for a place at a station (`CHARGING_WAIT`) included. It is accounted lazily: the level is brought up to date at the events of the AGV that read or change the battery (`agv.battery_changed` when an accrual outside a move changes it), and no timer wakes an idle AGV. `agv.battery.level` is therefore the level as last accounted; `AGV.battery_level_now()` is the level now, without accounting anything. To read the level of a vehicle at any time, use `battery_level_now()`, or `View.level` in a slot. Idle power that would take the level below zero fails the run as an arc's drain does, at the accrual, or at the arrival of the move whose idle drain it is (with the arc's drain, which is then not kept either).

**An emptied battery fails the run when a decision looks at the vehicle's route.** Lazy accounting alone would let a vehicle whose idle power emptied its battery stand idle for ever, and a router that costs by time finds no route for a vehicle that cannot move, which would hide the empty battery that the default router reports. So these decisions check the battery first, under every router:

- a route query of the view (`View.route_cost`, `View.energy`), so a dispatch slot that ranks vehicles by route cost reads every idle vehicle's battery;
- the route checks of the fleet's commands (`assign`, `replace_pallet`, `send`, `charge`);
- a make-way request, the standard search for a rest move (`View.standard_target`), and a travel that finds no route.

When the idle power drained since the level was last accounted overdraws the battery, the level is accounted and the run fails with the cause `idle`. When the level is exactly 0, the run fails with the cause `empty` (nothing needed, no arc): a vehicle at rest with a level of 0 cannot move. One exception: a route query about a vehicle at exactly 0 that stands on the node of a charging station of its fleet does not fail, since it can charge there without moving. The query answers that no route leads to any other node (`inf` for `route_cost`), whatever the router; a request to move such a vehicle (a make-way request, the standard search, the move off a service node of a vehicle queued at a full station, a travel that finds no route) fails. A vehicle that nothing looks at keeps the lazy rule: its idle drain is accounted at its next event, and not at all if no event comes. The check does not read whether the profile could move the vehicle: a vehicle type that the level does not slow, at 0, fails at the first such decision too. Where the shortest-distance router finds a route the failure comes at the vehicle's first arc (cause `arc`), and where a router by time finds none it comes at the no-route check (cause `empty`), at the same instant and of the same kind.

### Pure functions

The `limits` method of a speed profile, `AGVType.depletion_fn`, `corner_speed` and `turn_time`, and the `travel_time` of a profile without `limits`, must be pure: the same arguments give the same result and nothing else changes. The planner, the energy estimates and `FastestRouter` call them for arcs and turns that are never travelled, the executor reuses their results within a run, and the built-in routers keep the searches that used them (see [Searches kept between requests](#searches-kept-between-requests)).

Do not replace one of these callables on an `AGVType` or a profile that a router has already been asked about: the searches it kept are not told. In a check, a `travel_time` that was replaced between two requests was answered with the cost of the first, and a router that keeps nothing (`max_states=0`) answered with the cost of the second. A callable that itself asks the router (a `limits` that routes a request on the same router) is answered correctly, but its request is searched on its own, with no kept search.

## Routing

A router answers a `RouteRequest(agv, origin, destination, load_weight, avoid=frozenset(), purpose="travel")` with a `Route(nodes, cost)`, a simple path and its cost, or None. Every route assignment emits `agv.routed` with the nodes, the cost and a reason (`travel`, `blocked`, `deadlock`, `step_aside`, and the purpose of a fleet's move without a pallet: `rest`, `make_way` or `charging`). The request's `purpose` is the same word. Pass a router with `Fleet(router=...)`. A router that finds no route for a travel that the fleet's command validated is a defect of the router or the model, and raises `ValueError` naming it, not a failure of the run. A router's cost is in its own unit and is comparable only with costs of the same router.

- `ShortestDistanceRouter(algorithm="dijkstra")` (the default; `"astar"` for A*) minimises the summed arc length; ties break by node id.
- `FastestRouter()` minimises the time of the request's AGV: each arc costs `length / min(v_max, speed_limit)` with the limits for the request's load and the AGV's battery level now, or the profile's `travel_time` for a profile without limits. With a turning model, a node costs its `turn_time` plus the time lost slowing to the corner speed and regaining speed, and the search runs over (node, incoming arc) states. The cost omits the acceleration from rest at the start and the braking at the end. With turn costs the route is the least-cost walk cut to a simple path, which is not guaranteed to be the least-cost simple path. A request without an AGV is routed by length.
- `CongestionAwareRouter(base=FastestRouter(), wait_weight=1.0, horizon=60.0)` is a heuristic. It adds to each leg `wait_weight * w * exp(-t / horizon)`, where `t` is the cost accumulated when the search reaches the leg and `w` is the largest, over the leg's resources that their holders make inadmissible for the AGV now, of `(blocking holders + pending claims) * mean_hold`. It reads `view.blockers`, `view.pending` (which counts the requesting AGV's own queued claim too) and `view.mean_hold`, the exponential average of the observed hold times of a resource kept by `ReservationController`. With `wait_weight=0`, or a request without an AGV, it is its base router exactly. `base` must be exactly a `ShortestDistanceRouter` or a `FastestRouter`; any other router, or a subclass, raises `TypeError`. The penalty is a snapshot of the traffic at the instant of the request and depends on the cost at which a leg is reached, which a shortest-path search does not model: the route is a good one, not the best one, and it can be worse than `FastestRouter`'s in some states. Under this router `StandardTrafficPolicy`'s `max_detour` compares costs that include penalties, so it no longer bounds the detour in time. Under `FreeFlowController` the view is empty and the router equals its base. On randomized stress layouts used to review it, it completed more orders with fewer deadlocks than `FastestRouter` under load; this is an observation on those layouts, not a guarantee.

### Searches kept between requests

`ShortestDistanceRouter("dijkstra")` and `FastestRouter` keep the search they made from an origin and continue it when the next request asks from that origin for another destination, instead of starting again. The route of a request is the one a search for that request alone gives: the same nodes, the same cost to the last bit, `None` in the same cases, and a callable of yours that raises does so for the same request (it is called no more often than separate searches would call it, and never with other arguments). A kept search by length also remembers the cost of each route it has answered, so that a destination asked again returns the float computed the first time and the route is rebuilt from the kept predecessors. The repository's tests compare every route of the built-in routers with the search the routers made before this change, kept under `tests/` as `route_oracle.py`. "Kept search" is this guide's name for what a router keeps; the code, and `max_states`, call it a state. The module that holds them, `simulatte.intralogistics.route_search`, is internal: its names are not part of the library's interface.

What a kept search serves:

| Router and request | A kept search serves requests with the same |
|---|---|
| `ShortestDistanceRouter("dijkstra")`; `FastestRouter` for a request without an AGV | origin |
| `FastestRouter`, profile with `limits`, no turning model | origin and `v_max` of the limits sampled for the request |
| `FastestRouter`, profile with `limits` and a turning model | origin, heading at the origin, AGV type, `v_max`, `accel` and `decel` |
| `FastestRouter`, profile without `limits` | origin, AGV type, load and battery level (and the heading, with a turning model) |
| `CongestionAwareRouter` | as its base for a request without an AGV or with `wait_weight=0`; none for a request that carries a penalty |

A request is answered from a kept search only if all of these hold:

- the graph was built by the layout and is exactly a `LayoutGraph` (a graph written by hand and not given to a layout is searched on its own);
- `avoid` is empty;
- the view is exactly the reservation controller's or the free-flow one: not a subclass of either, a view of your own or a wrapper of one;
- the origin is the graph's own node object (`graph.nodes`, or what the layout hands out), not an equal copy of it.

Otherwise the request is searched on its own, as by a router that keeps nothing, with a faster loop where the graph and the view are the built-in ones. The timings in this section and the next were taken on a Ryzen 7 3800X with CPython 3.14.0, each run alone, against the same code at the commit before this work (unreleased; not 0.17.0), called "before this change" below. Nothing is kept, and nothing is gained from a kept search, for:

- A*: `ShortestDistanceRouter("astar")` expands nodes in an order that depends on the destination. A fixed set of 2,450 requests took 1.9 s with it at this release against 2.8 s before this change, from the faster loop alone.
- A request with `avoid`, which is what reroutes use.
- A custom view, or a wrapper that delegates to a built-in one. A repeated dispatch decision on such a view took as long as the first (16.6 ms with the default router, against 0.10 ms on a built-in view); the first took 0.75 of the time before this change with the default router (16.7 ms against 22.3 ms) and 1.03 of it with `FastestRouter` (50.3 ms against 49.0 ms). The idle search still examines its candidates cheapest first on such a view, but asks the view's `resources`, `blockers` and `admissible` for the examined candidates only.
- Every request of `CongestionAwareRouter` that carries a penalty, that is a request with an AGV under a positive `wait_weight`: the penalty reads the traffic at the instant of the request. On the 100-AGV benchmark a congestion-aware router took 717 s for the first 180 simulated seconds against 768 s before this change, and 1,800 s for the first 277 of 8 hours; its 2,450 requests of the fixed set took 27.1 s against 31.1 s.
- A router of your own. It is called once per candidate and costs what it costs; it can keep state the same way (see below).

What a kept search needs from your code:

- `limits`, `depletion_fn`, `corner_speed`, `turn_time` and `travel_time` are pure and are not replaced on a live `AGVType` or profile (see [Pure functions](#pure-functions)).
- The numbers of a key are exactly `float` or `int` (an `int` of at most 2**53 in size): the `v_max` of the limits sampled for the request, with a turning model also `accel`, `decel` and the heading at the origin, and, for a profile without `limits`, the load and the battery level. With a number of any other type among them (a `bool`, a numpy scalar, a subclass of `float`) no search is kept and the request is searched on its own: limits whose `v_max` is a `numpy.float64` gave 0 kept searches where the same value as a `float` gave 1. Numbers that are not in the key do not matter: the load of a request for a profile with `limits`, and `accel` and `decel` without a turning model. The type is part of the key, so an `int` and an equal `float` never share a search; and for a profile without `limits` a load or a level of `-0.0` is searched on its own, since a `travel_time` may tell it from `0.0`.

What is shared between requests, in plain words:

- Limits that follow the battery share a state only while the level stands still. The default `TrapezoidalProfile` scales `v_max` with the battery level: an AGV asked twice at level 1.0 uses one state, and the first request at level 0.9 makes a second. A profile whose limits do not depend on the level keeps one state per origin whatever the level.
- A profile without `limits` is keyed by the load and the level, so a state is shared only while both are the same.

`max_states` is a keyword argument of both routers: the most kept searches (states) a router holds, over all of its graphs and kinds of search together. The default is 1,024; 0 keeps none, and the router searches each request on its own; a negative or non-integer value raises `ValueError`. `CongestionAwareRouter` has no `max_states` of its own: its kept searches are its base's, so `CongestionAwareRouter(base=FastestRouter(max_states=...))` bounds them. When the bound is exceeded the least recently used state is discarded, which changes no answer, only the cost of the next one. The bound is a count, not an amount of memory, and a state has an entry per node (per arc for a search with a turning model), so the memory at the bound grows with the layout. Measured with CPython 3.14 on an Apple M4 Pro: a state of a search by length takes about 21 bytes per node once the search has settled (a cost, a predecessor and a flag per node, and the cost of each route answered), and up to about 25 bytes per node while it is under way on a graph of 2,562 nodes (22 on the graphs of 10,062 and 22,562 nodes; the heap of the nodes reached and not yet popped is the difference, and a small graph has a larger share of it); a state of a search by time without a turning model takes about 13 bytes per node settled and up to about 17; a state of a search with a turning model takes about 32 bytes per directed arc, up to about 40. On the benchmark's graph (2,562 nodes: a 50 x 50 lattice and the spurs of its facilities; 5,024 directed arcs) that is 54 to 63 kB per state by length, 35 to 43 kB by time and 162 to 204 kB with a turning model, so the default bound of 1,024 states holds up to about 65 MB of the first kind, about 44 MB of the second or about 210 MB of the third. Per 1,000 nodes that is up to about 25 MB by length (509 MB at most on a lattice of 22,562 nodes) and about 17 MB by time, and for turning states about 42 MB per 1,000 arcs. A graph that has been searched also holds an index shared by all its states, 0.7 MB at 2,562 nodes and 6.9 MB at 22,562, and 1.0 MB and 9.5 MB more once it has been searched by time. Other interpreters differ. The bound counts states over all the graphs of a router, so a router that has searched several graphs holds at most 1,024 in all, and what a state costs depends on the graph it was made for. Set `max_states` for a large layout, and for a fleet whose limits follow the battery or whose profile has no limits: their key changes with the level, so a state is made per request and the store fills to the bound. The states of a graph that has been collected are freed at the router's next use. A pickled or deep-copied router starts with no states and the same bound; a shallow copy (`copy.copy`) shares the kept searches of the router it was copied from.

A router of your own can keep a state the same way. The condition is the one the built-in routers meet: the answer to a request must be the one a search for that request alone gives, so the state is keyed by everything the answer depends on, holds nothing read from the traffic, and is bounded. This one keeps the whole tree of each origin, keyed by the graph and the origin, and hands a request that avoids anything to the built-in router:

```python
from heapq import heappop, heappush

from simulatte.intralogistics import ShortestDistanceRouter
from simulatte.intralogistics.routing import Route


class TreeRouter:
    def __init__(self):
        self._fallback = ShortestDistanceRouter()
        self._trees = {}  # (id(graph), origin id) -> (graph, {node: previous node or None})

    def route(self, request, view):
        graph, origin = view.graph, request.origin
        if request.avoid:
            return self._fallback.route(request, view)
        key = (id(graph), origin.id)
        entry = self._trees.get(key)
        if entry is None:
            entry = self._trees[key] = (graph, self._tree(graph, origin))  # the graph is kept alive with its tree
        previous = entry[1]
        if request.destination not in previous:
            return None
        nodes = [request.destination]
        while previous[nodes[-1]] is not None:
            nodes.append(previous[nodes[-1]])
        nodes.reverse()
        return Route(tuple(nodes), graph.path_length(nodes))

    @staticmethod
    def _tree(graph, origin):
        best, previous, done = {origin: 0.0}, {origin: None}, set()
        heap = [(0.0, origin.id, origin)]
        while heap:
            cost, _, node = heappop(heap)
            if node in done:
                continue
            done.add(node)
            for neighbor in graph.neighbors(node):
                new = cost + graph.length(node, neighbor)
                if new < best.get(neighbor, float("inf")):
                    best[neighbor], previous[neighbor] = new, node
                    heappush(heap, (new, neighbor.id, neighbor))
        return previous
```

It reads the graph, not the view, so it is right for a view whose lengths are the graph's, and the graph must not change while the router lives (a layout-built graph does not). It meets the condition for an origin that is the graph's own node: for an equal copy of it, its route starts at the graph's node where `ShortestDistanceRouter` returns the request's object. Its trees are not bounded: bound them as `max_states` does if the layout is large. `LayoutGraph.outgoing(node)` gives the arcs leaving a node, each with its target, in the order of `neighbors`, so that a search of your own can read a neighbour and the arc's `length` in one step. On the graphs of 60 random worlds and a 5 x 5 mesh (76,676 ordered pairs) it returned the nodes and the cost bits of `ShortestDistanceRouter`, and a run of the benchmark's world on a 16 x 16 lattice with 20 AGVs under reservation control for 1,800 s has the same fingerprint with it as with the default router.

### The idle search

The standard search of idle vehicles (see [Idle vehicles](#idle-vehicles-make-way-service-nodes-parking)) returns the node of least key `(rank, cost, node id)` among the candidates whose route passes the rules of the search (for an AGV that will be idle on arrival, rank 0 for the node of a parking area with a free slot; else rank 1). It does so in two passes. The router is asked in node order (step 1); the order in which the candidates are then examined (step 2) is not specified; the result is. Below, "the single loop the search replaced" is the search before this change, which checked every candidate in node order; it is kept under `tests/` as `idle_search_oracle.py`, and each of the 696,380 searches of 15,600 runs of random worlds in this work's acceptance gave the node it gives.

1. **The router is asked once for each candidate, in node order, with the requests of the single loop the search replaced.** The candidates are the nodes that pass the checks that need no route: not the AGV's own node or a node the search is told to exclude; a free slot, still free after the move for each AGV in the waits concerned whose remaining route the node lies on; and, for an AGV that will be idle on arrival, not a full parking node and, unless it is a parking node with a free slot, not a service node or the root of a dead-end branch (the make-way fallback takes only those, with capacity above 1), and a free slot still free after the move for each pending claim that names the node. In 120 runs of random worlds (three routers, reservation control) the sequence of router requests of a whole run was the same under this search and under the single loop the search replaced, request by request, and so was the run. A router of your own is therefore asked exactly the requests that loop made, and costs what it cost there, unless the search answers at once (below, *A vehicle with no way out*).
2. **The candidates that have a route are then examined from the least key up, and the search stops at the first that passes** the checks of its route: for an AGV that will be idle on arrival the last leg's resources and blockers, and for every search the admissibility of the first claim. The result is the candidate of least key among those that pass, the one the single loop the search replaced returns after checking every candidate.

**A vehicle with no way out.** Under `ReservationController` with its own view (those exact types, a subclass counts as a controller of your own), a claim with a resource that its holders make inadmissible for the vehicle now is never admissible, and every candidate's first claim holds the resources of the leg by which its route leaves the vehicle's node. So when every arc leaving that node has such a resource (`view.blockers` is not empty for it), an idle search (a rest or make-way move) answers None before step 1: no router is asked, of any type, no route is checked and no user code that the checks reach is called. That answer is the one the two steps give when they answer; where they would raise (a router that raises, or a router of your own that returns an invalid route) the search answers None instead. On the first simulated hour of the 100-AGV benchmark at this release (on buffers and transport requests), 1,698 of its 3,005 idle searches end this way. A search that is not idle (a waiting vehicle stepping aside), and every search under another controller or view, runs both steps, and a router of your own is asked as step 1 says. Under that controller and view, an examined candidate's first claim is also tested for a blocked resource right after the check of its route, once per distinct claim of a search; a candidate refused there reads neither the view nor `priority_fn`.

What a caller can see of this:

- `ReservationController`'s `priority_fn`, the view's `resources`, `blockers` and `admissible`, and `next_claim` are called for the examined candidates only. In a run of 20 random worlds that have a `priority_fn`, the number of calls was 5,753 against 10,175 under the single loop the search replaced, and the run was the same in all 20.
- A route of one of the three built-in routers (that exact type: a subclass counts as a router of your own) on the fleet's own graph is checked as a path of that graph (`ValueError` otherwise) only when its candidate is examined: those routers return paths along the graph's arcs. The route of any other router, and every route under a view that shows another graph, is checked when the router returns it, so a router of yours that returns an invalid route raises `ValueError` wherever its candidate ranks, with the message the single loop the search replaced gives. On a three-candidate scene, with the invalid route given to the cheapest, to the winner and to the one after it in turn, the search and that loop raised the same `ValueError`.
- Every router call of a search comes before the first read of the controller or the view in step 2 (the view's `resources`, `blockers` and `admissible`, `next_claim`, and the `priority_fn` that `admissible` reads). With a router that is not built in, each route is checked as soon as the router returns it, between the router calls. The cost of every routed candidate is read.
- On one simulated hour of the 100-AGV benchmark (below) as 0.18.0 ran it (warehouses and orders), the 1,297 idle searches asked the router 2,917,138 times (about 2,250 per search) and examined 401,248 routes, a mean of 309 per search, a median of 1 and at most 2,393.

**Your code must be pure.** User code that the checks of a candidate reach, `priority_fn`, a custom view or controller, must be a pure function of the model's state, and the number of times it is called is not specified: the search calls it for fewer candidates than the single loop it replaced. This is a requirement on a `priority_fn` carried over from 0.17.0 as much as on a new one. In a run of this work's acceptance, a `priority_fn` that depends only on the AGV gave the same run in every world tried (20 of 20); one that draws from a random generator of its own gave a different run in 15 of the same 20 worlds, with no exception anywhere. An exception raised by such code for one candidate leaves the search only if that candidate is examined before one that passes: a run where nothing raises is the same as under the single loop the search replaced, and a run where something raises may continue where that loop stops (and, with a router that is not built in, the exception that leaves the search can be the router's or the invalid route's instead of the check's).

**Costs that do not order.** The ranked pass needs the costs of the routed candidates to order. If one of them is NaN, or is not exactly a `float` or an `int`, the search examines the candidates in node order and compares keys among those that pass only, as the single loop it replaced does: the result is the same and the speed-up is lost. A subclass of `float` or `int` does not count as one of them, and neither does a numpy scalar. A `ShortestDistanceRouter` made to answer with `numpy.float64` costs, or with a subclass of `float`, or with NaN for some of its candidates, was compared with the single loop the search replaced in 20 random worlds each (873 to 887 searches each, 0 differences), and 762 to 817 of the searches took this path. The built-in routers always answer with `float` costs and never take it. A dispatch decision raises `ValueError` for a NaN cost, so a router that returns one fails there.

On the standard search of the 946-node lattice and on the benchmark the figures are in the next section.

### What this gains, and what it does not

Measured on a Ryzen 7 3800X with CPython 3.14.0, each run alone, the routers and the idle search before this change against this release's, alternated. The first table is one standard search of an idle AGV and one dispatch decision of 0.18.0's nearest-idle strategy (10 idle AGVs, 2 output bays) in the benchmark's world on a 30 x 30 lattice (946 nodes) under `ReservationController`, median of 7 runs, each on a fresh router; "asked again" is the same decision or search from the same origins right after:

| Router | Case | before this change | this release, first time | this release, asked again |
|---|---|---|---|---|
| `ShortestDistanceRouter` | standard search | 713 ms | 14.2 ms | 5.6 ms |
| `ShortestDistanceRouter` | dispatch decision | 22.4 ms | 3.9 ms | 0.10 ms |
| `FastestRouter` | standard search | 1,367 ms | 12.4 ms | 9.1 ms |
| `FastestRouter` | dispatch decision | 43.7 ms | 5.2 ms | 0.17 ms |
| `CongestionAwareRouter` | standard search | 4,893 ms | 4,491 ms | 4,487 ms |
| `CongestionAwareRouter` | dispatch decision | 164.5 ms | 145.9 ms | 145.6 ms |

(Each figure is the mean of the medians of the two runs of that side. The standard search is the idle search of the previous section: it asks the router about every candidate and examines the cheapest ones only. Asked again from the same origin the search is 2.5 times faster with the default router, since the searches are already made.) The same fixed set of 2,450 requests between 50 nodes of a plain 50 x 50 lattice (2,500 nodes) took 8.1 s with `ShortestDistanceRouter` before this change and 0.13 s at this release, 20.9 s and 0.18 s with `FastestRouter`, 85.9 s and 1.68 s with `FastestRouter` and a turning model, 2.8 s and 1.9 s with A*, and 31.1 s and 27.1 s with `CongestionAwareRouter`; the answers are equal digest for digest.

On the 100-AGV benchmark (`benchmarks/large_fleet.py`, 2,562 nodes: a 50 x 50 lattice and the spurs of its facilities; rate 11, reservation control, default router) the first 600 simulated seconds took 863 s before this change and 9.0 s at this release, with the same fingerprint at every slice. The whole 8 simulated hours took 543.6 s and 541.8 s (9.06 and 9.03 minutes) on the Ryzen 7 3800X, in two runs 77 minutes apart, with the same fingerprint as every earlier run; the code before this change cannot run them in a practical time, and the same 8 hours took 1,986 s with kept searches alone, before kept route costs and the ranked idle search. The cost does not grow with the length of the run: about 68 s per simulated hour, between 63 and 72 s in any hour.

Where the time of one simulated hour of that run goes now: the idle search is about two thirds of it (64.7 % of an unprofiled hour, against 89.8 % before). Inside it, the router is about half: 2,917,138 requests in the hour, about 2,250 per search, each answered from a kept search; building the nodes of each route is about an eighth of the profile, and summing a route's cost (`path_length`) 7 % where it was 22 %. The rest is the checks of the candidates the search examines, a mean of 309 per search (a median of 1) of the 2,250 it asks the router about: the travel executor's check of the route (about 11 % of the profile), and the controller's claim and admissibility reads. A router of your own, a custom view, A* and the congestion penalty keep the costs of the first column: a custom router is asked once per candidate and costs what it costs, and a custom view or controller is called for the examined candidates only. The acceptance record of this work, `specs/research/2026-11-27-route-search-reuse-acceptance.md` in the repository (it is not part of this site), has the commands, the profile and the machines.


### Route cost in decisions

The slots rank candidates by the router's cost of the travel that would follow, with one router call per candidate, asked with the load and purpose of that travel (`View.route_cost(agv, origin, destination, *, load_weight=0.0, purpose="travel", loaded=False)`, `inf` when there is no route):

- `NearestIdle` picks the idle AGV of least cost to the pallet's position (unloaded), among those that also have a route from there to the destination with the pallet's weight; ties by AGV id. A custom dispatch slot reads `view.idle_vehicles()`, which leaves out vehicles that are making way.
- `NearestParking` picks the parking area with a place available at the least cost (purpose `rest`), the first of the fleet's areas among equal costs.
- `ThresholdThenFull` and `EnergyAware` pick the station of least cost (purpose `charging`) among those whose energy the level covers, else the nearest; `View.energy` is computed on the route the router gives, from its arc lengths and the battery level now.

A route of negative or NaN cost raises `ValueError` naming the router, in the stock slots; `View.route_cost` itself returns the cost as given. Under `CongestionAwareRouter` a ranking depends on the traffic at the instant of the decision.

Rankings ask the router once per candidate. With the built-in routers the candidates asked from one origin share a kept search (see [Searches kept between requests](#searches-kept-between-requests)), so a decision costs about one search per origin and not one per candidate: the table in [What this gains](#what-this-gains-and-what-it-does-not) gives one decision on a 946-node lattice with 10 idle AGVs, from 0.10 ms to 146 ms by router and state. A router of your own, a custom view, A* and the congestion penalty still pay one search per candidate, which on large layouts with frequent decisions can dominate the run time.

The standard search of idle vehicles (see [Idle vehicles](#idle-vehicles-make-way-service-nodes-parking) and [The idle search](#the-idle-search)) asks the router once per candidate node (none for an idle vehicle whose every way out is blocked under `ReservationController`), so its cost grows with the layout: on the 946-node lattice of that table it took 713 ms before the search was reworked in 0.18.0 and 14 ms with the default router, and on the benchmark's 2,562 nodes it is still about two thirds of a run under `ReservationController`. Under that controller it runs when a rest slot moves a vehicle off a service node, when an AGV makes way, and when it steps aside.

## Traffic KPIs

`TrafficKPIs(fleet)` subscribes to the traffic events of the fleet's AGVs and reports, keyed `"<fleet id>/<name>"`:

| KPI | Meaning |
|---|---|
| `blocked_time` | time spent in waits, clipped to the observation window |
| `waits` | waits started |
| `stuck_waits` | waits reported stuck |
| `deadlocks_resolved` | `traffic.deadlock` events with a victim |
| `deadlocks_unresolved` | `traffic.deadlock` events with action `unresolved` |
| `reroutes` | routes staged by traffic (`agv.routed` with reason `blocked` or `deadlock`) |
| `make_way_moves` | make-way moves of idle AGVs |
| `give_ups` | unloaded travels of missions given up in traffic (`mission.state_changed` with the reason `gave_up`; the give-up of a rest or make-way move emits no event and is not counted) |

Every KPI is reported for a window that was observed, 0 when its event did not happen, so a fleet under `FreeFlowController` reports 0 for each, and an experiment's mean of `waits` counts a replication without a wait as 0. A window was observed when it has a length, or is closed at its start (a run that fails at exactly the end of the warm-up); a run that stopped before the warm-up ended reports none. Deadlocks are counted as resolved or unresolved, not by action; the action is in each `traffic.deadlock` event. Attach the collector before the run:

```python
kpis = TrafficKPIs(fleet).attach(env)
env.run()
print(kpis.scalars())
```

The state of each fleet also counts its traffic from the start of the run, with or without observers: `waits` (one per `traffic.wait_started` of its AGVs), `stuck_waits` (one per `traffic.wait_stuck`) and `deadlocks` (one per `traffic.deadlock` with at least one of its AGVs, however many). A trace therefore shows them at any instant. They differ from the KPIs, which count from the end of the warm-up. An AGV that no fleet took counts nowhere. The state also records three constants once, in the initial state: a parking area's `capacity`, a charging station's `slots` and an AGV's `battery_capacity` (that of its type).

## Fleet KPIs

`FleetKPIs(fleet)` reports, keyed `"<fleet id>/<name>"`, over the observation window that starts at the end of the warm-up (`env.configure_kpis(warmup=...)`). Attach it before the run. The time-weighted KPIs are means over the window of a signal that changes with the events, starting from the vehicles' states at activation and clipped at the window's boundaries; the mission KPIs are over the missions of the fleet's vehicles that were concluded in the window (a mission still in progress at the end, or revoked, is not counted).

| KPI | Meaning |
|---|---|
| `time_idle`, `time_unloaded_travel`, `time_loaded_travel`, `time_service`, `time_traffic_wait`, `time_operational_wait`, `time_charging_wait`, `time_charging` | a share (a fraction, 0 to 1) of the fleet's vehicle-time in each of the eight states; over a non-empty window they sum to 1 |
| `utilization` | a share (a fraction, 0 to 1) of the vehicles in a busy state (`BUSY_STATES`) |
| `missions` | missions concluded in the window |
| `throughput` | `missions` divided by the length of the window |
| `mission_time` | mean time from `mission.confirmed` to the conclusion |
| `empty_leg_time` | mean time from the mission's first `mission.started` to its pallet on the vehicle (the `pallet.moved` onto it) |
| `loaded_leg_time` | mean time from the pallet on the vehicle to the conclusion |
| `mission_distance` | mean distance: the travelled length of every arc the vehicle ended while the mission was in progress, plus the distance of every `service.phase` of the mission, so that a distance inside a holder (a truck's bed) is counted once |
| `request_wait` | mean time from `request.opened` to its `request.closed` with a mission of a vehicle of the fleet, over the requests so closed in the window; a request whose mission is later revoked is dropped and counted nowhere |
| `energy_consumed`, `energy_charged` | the sums of the falls and of the rises of the vehicles' battery levels, each from the vehicle's level before, over the events at or after the warm-up; at the end of the window the fall from each vehicle's last reported level to its level now (the idle power not yet accounted) is added, clipped to the idle power of the window when the last report precedes it; a charge still running adds nothing to `energy_charged`, since the level rises when the charge ends |
| `charges` | the `charging.started` events of the fleet's vehicles |

The counts `missions` and `charges` are reported for a window that was observed (as for [Traffic KPIs](#traffic-kpis)), 0 without an event. A mean without observations (`mission_time` with no mission concluded, `request_wait` with no request closed), and `throughput` or a time share over a window of length 0, is left out of `scalars()`: it has no denominator. An energy is a sum, not a ratio: it is left out over a window of length 0 because the collector reports the energies only over a window with a length. The energies are 0 over a non-empty window without a change (only for a fleet with a battery). A replication that ends with a `RunFailure` reports its KPIs over the window up to the failure, and they are kept with the failed replication (see [Experiments](../observe/experiments.md#failed-replications)). The collectors read simulation objects through pure getters only, so attaching them does not change a run.

```python
from simulatte.intralogistics import FleetKPIs

kpis = FleetKPIs(fleet).attach(env)
env.run()
print(kpis.scalars()[f"{fleet.id}/mission_time"])
```

## Placement of facilities

A buffer, parking area or charging station gets its place on the floor from the layout. With no explicit position, the layout places it at the node it is bound to, so that Studio draws it where it serves the network (the layout's automatic placement of other kinds is unchanged):

- A buffer is placed beside its node. The direction is away from the network: opposite to the mean of the unit vectors from that node to its neighbours, or +y when they cancel (the mean is shorter than 1e-9). The buffer's centre is the node moved along that direction by half the buffer's extent in it plus 1 m, so that its footprint does not cover the lane.
- A parking area or a charging station is centred on its node, with a default footprint of 3 m by 3 m. This default applies only where the rule places the station. Two of them on one node coincide.
- A buffer that would overlap the footprint of an explicit placement, or of a buffer placed before it, is moved further along its direction in steps of its own extent until it does not. Buffers are processed in id order. Nodes, parking areas and charging stations are not obstacles for this test, so a buffer and a charging station on the same node overlap by 0.5 m with the default sizes. The automatic grid for the other entities avoids all of these footprints.
- A facility with no node binding, and every production kind, keeps the grid placement.
- A stand is placed beside its node, as a buffer. A rack, a staging area and a dock are placed by their own outline: the
  centre of the four corners that the component computes from its nodes, with the footprint and rotation of that
  rectangle (a rack from its aisle and slots, an area from its positions widened by `pitch` and `margin`, a dock from its
  node away from the network by its `length` and `width`). These are placed before the buffers and the stands, which move
  away from them, and the automatic grid avoids them too. A truck has no place on the floor (it is not a layout target).

An explicit position (`layout.place(entity, position=...)`, or a layout file) wins, and so does an explicit footprint. Inside a lattice the neighbours of a node cancel, so a buffer goes to +y of its node, where it can cover part of the next lane; give it a position.

The rule reads two inputs that the layout saves in the bundle's targets: a vehicle's `size` and the `node_ids` a facility is bound to. A bundle that has either is named `layered-v2`, and any other bundle keeps its name `layered-v1` and its hashes. A bundle with a stand, rack, staging area or dock is schema 1.2 and named `layered-v3` (see the [layout guide](layout.md#components-of-the-fleet-layer)). Facility positions are presentation: they are not part of `physical_hash`.

## State recorded for the map

Studio draws the floor from state recorded at each instant. These fields were added in 0.18.0. All are kept whether or not anything observes the run:

| Entity | Field | Value |
|---|---|---|
| `agv` | `wait` | null, or `{since, node, resources, blockers}` while a traffic wait is open: set by `traffic.wait_started`, cleared by `traffic.wait_ended`. The blockers are those named when the wait started |
| `agv` | `route` | null, or `{nodes, destination, reason}` of the travel under way: set by `agv.routed`, cleared when the travel ends (see the event table in [logging](../reference/events.md#intralogistics)) |
| `agv` | `battery_capacity` | the type's battery capacity, written once; null for a vehicle without a battery |
| `parking_area` | `capacity` | its number of slots, written once |
| `charging_station` | `slots` | its number of charging slots, written once |
| `fleet` | `waits`, `stuck_waits`, `deadlocks` | counters from the start of the run, described under [Traffic KPIs](#traffic-kpis) |

0.19.0 adds the state of pallets and missions. An `agv` also records its `pallet` (the id of the pallet on board, or null), its `mission` (`{id, pallet, origin, destination, state}`, or null) and its `queue` (the ids of the confirmed missions not started). A `buffer` records `pallets` and `skus` (position id to pallet id and SKU), `reserved` and `exits` (position id to mission id) and its `capacity`. A `stand`, `rack`, `staging_area` and `truck` record the same fields as a buffer; a `rack` also records `serving` (position id to the vehicle serving it) and the constants `levels`, `sides`, `verticals`, `places_per_span`, `bay_width`, `depth` and `aisle_width`, a `staging_area` the constants `rows`, `columns`, `drop_off` and `pick_up`, a `truck` its `dock` and `inside` (the vehicle inside, or null), and a `dock` its `truck` (or null), `length` and `width`. A `parking_area` also records `parked` and `reserved`, a `charging_station` also `slots_in_use`, `reserved` and `queue`, and a `coordinator` its `requests`. The `fleet` loses the `pending` field it had in 0.18.0. Missions, pallets and requests are plain objects, not entities: what happens to one is in the events and in these fields.

Two limits of the route: a give-up and a one-node route clear it at the next `agv.state_changed`; and the position along the route is not recorded, so a reader finds the vehicle's node or arc in `nodes`. These fields are in the initial state of every run with AGVs, and the waits, routes and counters also in its deltas, so the digest of every run with AGVs differs from a digest of the same model before 0.18.0.

## Examples

Ten runnable examples in the [`examples/`](https://github.com/dmezzogori/simulatte/tree/main/examples) folder provide a progressive learning path:

- [Examples walkthrough](../examples/intralogistics.md): layout diagrams, feature progression, and annotated output for all ten examples, including traffic control on a two-way corridor, a model with a stand, a rack, a staging area and a dock, a mini warehouse of the plant model that records its run for Studio, and the plant warehouse model with a policy of your own for every slot and as a realistic plant of 1,080 rack slots and 22 vehicles sized from target utilisations.

## Next

- [Pallets, positions and missions](pallets-and-missions.md)
- [Decision slots, the coordinator and the controller](decisions.md)
- [The plant warehouse model](plant.md)
- [Examples walkthrough](../examples/intralogistics.md)
- [Basic Usage](../introduction/basic-usage.md) (production planning quick start)
- [Tutorials](../tutorials/index.md) (job-shop tutorials)
