# Core Concepts & Architecture

Simulatte models two complementary domains — production planning (job-shop) and intralogistics (pallets and AGVs) — both built on a shared SimPy `Environment` that drives the simulation clock and event queue. The two domains can run independently or side by side within the same simulation; their orchestrators (`ShopFloor` and `Coordinator`) coordinate all domain-specific behaviour while delegating timing to the common environment.

## Production planning

The `Router` is the stochastic arrival process: it creates `ProductionJob`s — each carrying its server routing, processing times, and absolute due date — and feeds them into the `PreShopPool` (in a pull system) or directly to the `ShopFloor` (in a push system). A release policy (LumsCor, SLAR, SlarLimit, DRACO, ConWIP, or ContinuousRelease) monitors the pool and admits jobs to the `ShopFloor`, the central orchestrator that tracks WIP, fires lifecycle hooks, and maintains EMA performance metrics. The `ShopFloor` then routes each job through its sequence of `Server`s. Each `Server` is a SimPy priority resource that re-orders its queue before every dispatch — calling `sort_queue` to re-evaluate the job's priority policy — and that priority policy is the dispatching rule (SPT, EDD, ATC, Focus, and others). `Runner` repeats the whole simulation across multiple seeds. Every state change is published as a typed event on the environment's event bus, where log sinks, KPI collectors and trace recorders pick it up (see [Observability](#observability-events-traces-and-kpis)).

```mermaid
graph TD
    Env["Environment<br/>clock + events"]
    Router["Router<br/>stochastic arrivals"]
    Job["ProductionJob<br/>routing · processing times · due date"]
    PSP["PreShopPool"]
    RP["Release Policy<br/>LumsCor / SLAR / SlarLimit / DRACO / ConWIP / ContinuousRelease"]
    SF["ShopFloor<br/>orchestrator · WIP"]
    S["Server<br/>priority queue"]
    DR["Dispatching Rule<br/>SPT / EDD / ATC / Focus"]
    Runner["Runner<br/>multi-seed runs"]
    Log["Event bus<br/>sinks · collectors · trace"]

    Router -->|creates| Job
    Router -->|pull system| PSP
    Router -->|push system| SF
    RP -->|releases jobs from| PSP
    PSP -->|released to| SF
    SF -->|routes job through| S
    S -->|queue ordered by| DR
    S -->|completes step| SF
    Env -.drives.-> Router
    Env -.drives.-> SF
    Env -.drives.-> S
    SF -.records.-> Log
    Runner -.runs many.-> SF
```

## Intralogistics

Stock is individual `Pallet`s in the positions of holders (`Buffer`, and the holders that layers above add). A `Fleet` owns the `AGV`s of one type and carries out *missions*: a mission moves one pallet from its position to a destination position. The fleet takes no decision. A `Coordinator`, one per environment, owns the fleets and the open transport requests, and at the end of each instant at which something happened it asks a `Controller` for decisions. The controller bundles three slots: dispatch (which vehicle carries which request), rest (what an idle vehicle does) and charging (whether, where and how far a vehicle charges). The coordinator checks each decision against the state and applies it through the fleet's commands; a decision that breaks a rule ends the run with a `RunFailure`. Travels ask a `Router` for a route across the graph of the environment's layout (`LayoutGraph`, a directed graph of nodes and arcs, declared on `env.layout`) and move as the `TrafficController` grants the nodes, lane segments, zones and corridors they need: `FreeFlowController`, the default, grants everything at once; `ReservationController` enforces occupancy, with a `TrafficPolicy` for waits and deadlocks. A vehicle picks a pallet at a holder, delivers it to another, and then charges at a `ChargingStation` or parks at a `ParkingArea` as the slots decide. Every state change is published as an event on the environment's bus, and the fleet's KPIs and time series are collectors subscribed to it.

```mermaid
graph TD
    Env2["Environment"]
    LG["Layout network<br/>LayoutGraph: Nodes + Arcs"]
    BF["Buffer<br/>positions + pallets"]
    CO["Coordinator<br/>decision round"]
    CT["Controller<br/>charging / dispatch / rest slots"]
    FL["Fleet<br/>missions + commands"]
    RT["Router"]
    TM["TrafficController"]
    AGV["AGV<br/>AGVType + SpeedProfile + Battery"]
    CH["ChargingStation"]
    PK["ParkingArea"]
    M["Event bus<br/>collectors · trace"]

    CO -->|asks| CT
    CT -->|decisions| CO
    CO -->|commands| FL
    FL -->|routes with| RT
    RT -->|searches| LG
    FL -->|claims from| TM
    LG -->|resources of| TM
    FL -->|moves| AGV
    AGV -->|picks/puts at| BF
    AGV -->|charges at| CH
    AGV -->|parks at| PK
    Env2 -.drives.-> CO
    Env2 -.drives.-> AGV
    AGV -.records.-> M
```

The decision round runs on `env.at_settle`, a hook that runs once after every event of an instant has been processed. Guides: [Pallets, positions and missions](../guides/pallets-and-missions.md) and [Decision slots, the coordinator and the controller](../guides/decisions.md).

## The layout

Every `Environment` owns a layout, `env.layout`, created on first use or at activation. It positions the entities of the model, holds the transport network of an intralogistics model (declared once with `env.layout.set_network(...)`, and referred to by components through handles), and its resolved form is part of every trace and run manifest. A production-only model needs no layout code. The [Layouts and transport networks guide](../guides/layout.md) covers it.

## Observability: events, traces and KPIs

The `Environment` carries an event bus. Components such as `Server`, `ShopFloor`, `PreShopPool`, `Fleet`, `Coordinator`, `Buffer` and `AGV` register as *entities* with stable ids (`job-0`, `wc-1`, `agv-0`) and publish typed *events* with state deltas when they change. Subscribers sit on the bus and never alter the simulation: log sinks write `log` events, collectors (`EMACollector`, `ShopFloorKPIs`, `FleetTimeSeries`, ...) compute metrics, the semantic digest fingerprints the trajectory and a `TraceRecorder` writes the whole run to a file that `Trace` can replay and verify. Randomness comes from named streams derived from the environment seed, so a seeded run is reproducible and its manifest says how. The [Events, traces and KPIs guide](../guides/events-and-traces.md) covers each piece.

## How the two domains connect

Both orchestrators — `ShopFloor` for production and `Coordinator` for intralogistics — run on the same `Environment` clock, so their events interleave naturally without any special coupling. You can combine them in a single simulation by passing the shared `env` instance to both. For the full API surface see the [API Reference](../api/index.md); for worked walkthroughs see the [Production Planning & Control guide](../guides/production-planning.md) and the [Intralogistics guide](../guides/intralogistics.md).
