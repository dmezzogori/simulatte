# Concepts

This page explains how the parts of Simulatte fit together: the environment, the two domains, the layout, events
and traces, Studio and experiments. After it you know which part a task belongs to and where its documentation
is.

Read the [Quickstart](quickstart.md) first: this page names the objects that it used.

## The whole in one picture

```mermaid
graph LR
    subgraph Model
        PC["Production control<br/>ShopFloor"]
        IL["Intralogistics<br/>Coordinator"]
    end
    Env["Environment<br/>clock · seed · event bus · layout"]
    KPI["Collectors<br/>KPIs"]
    Trace["TraceRecorder<br/>trace file"]
    Studio["Studio"]
    Exp["Experiments<br/>replications"]

    PC -->|events| Env
    IL -->|events| Env
    Env --> KPI
    Env --> Trace
    Trace --> Studio
    Exp -.runs many.-> Env
```

The components of a model share one `Environment`, and everything that observes a run reads the events that
the environment carries.

## The environment

`Environment` wraps SimPy's environment: the simulation clock and the event queue. It adds:

- **The seed.** Every component that draws has a random stream of its own, derived from `Environment(seed=...)`,
  so a seeded run is reproducible.
- **The event bus.** Components publish what happens to them, and observers subscribe.
- **The entities.** Every component has a stable id, such as `wc-1` or `job-0`, by which events, KPIs and Studio
  name it.
- **The layout.** Where things are, and the network that vehicles travel.

## Two domains

**Production control** models jobs that flow through machines. **Intralogistics** models pallets carried by
vehicles. A model can use either or both, on the same clock.

### Production control

A `Router` creates jobs at random intervals, each with a routing, processing times and a due date. In a push
system the jobs go straight to the `ShopFloor`. In a pull system they wait in a `PreShopPool` until a release
policy admits them. The `ShopFloor` moves each job through the machines of its routing. A machine is a
`Server`, and it orders its queue with a dispatching rule.

```mermaid
graph LR
    Router["Router<br/>arrivals"] -->|pull| PSP["PreShopPool"]
    Router -->|push| SF["ShopFloor"]
    RP["Release policy"] -->|releases from| PSP
    PSP --> SF
    SF -->|routes jobs through| S["Server"]
    DR["Dispatching rule"] -->|orders the queue of| S
```

The builders in `simulatte.builders` assemble these parts for each release policy, from a `Scenario` that
describes the shop and its demand. Start at [Production control](../guides/production-planning.md).

### Intralogistics

Stock is individual pallets, held in the positions of holders: buffers, racks, staging areas, docks. A `Fleet`
owns the AGVs of one type and carries out missions, each of which moves one pallet to a destination. The fleet
decides nothing.

Decisions belong to the `Coordinator`, which asks a `Controller` what to do whenever something has happened. The
controller has three slots, which you fill with stock policies or your own: dispatch (which vehicle carries which
pallet), rest (what an idle vehicle does) and charging. The coordinator checks every answer before it applies
it.

```mermaid
graph LR
    CO["Coordinator"] -->|asks| CT["Controller<br/>dispatch · rest · charging"]
    CT -->|decisions| CO
    CO -->|commands| FL["Fleet"]
    FL -->|moves| AGV["AGV"]
    AGV -->|picks up and drops off at| H["Holders"]
    AGV -->|asks for a route| RT["Router"]
    AGV -->|asks for the way| TC["Traffic controller"]
```

A vehicle travels the route that a router finds on the layout's network. By default vehicles pass through one
another; a `ReservationController` makes them wait for the nodes and segments they need. Start at
[Intralogistics](../intralogistics/index.md).

!!! note "Two things are called router"
    The `Router` of production control, `simulatte.router.Router`, is the arrival process: it creates the jobs.
    A router of intralogistics, such as `ShortestDistanceRouter`, finds the route of a vehicle on the network.
    They share the name and nothing else.

The [plant warehouse](../plant/index.md) is a complete model built from these parts, with a decision slot for
every choice in the plant.

## The layout

Every environment has one layout, `env.layout`. It positions the components and holds the transport network of
an intralogistics model. A production-only model needs no layout code. The layout is saved in every trace, which
is how Studio knows where to draw things. [Layouts and networks](../intralogistics/explanation/layouts.md) covers it.

## Events and traces

Every change of state is a typed event on the environment's bus: a job released, a vehicle moved, a pallet
dropped off. Observers subscribe to the bus and never change the run:

- **Collectors** compute KPIs, over an observation window that starts after a warm-up.
- **A `TraceRecorder`** writes the run to a file. `Trace` reads it back, returns the state at any time and
  verifies that the events give the recorded result.
- **Log sinks** write log messages as text, JSON or SQLite.

[Events and KPIs](../observe/events-and-kpis.md), [Record and replay a trace](../observe/traces.md) and
[Logging](../observe/logging.md) cover them.

## Studio

Studio is a viewer that runs on your machine and shows in your browser. `simulatte view <file>.simtrace` replays
a trace: a map or a scene of the model, a timeline, the events and the KPIs. `simulatte studio MODEL.py` runs a
model from a form of its parameters and shows the result. It needs the `studio` extra.

The [Studio quickstart](../studio/index.md) opens a first recording, and
[Reading the map](../studio/reading-the-map.md) explains what the map draws.

## Experiments

`Runner` repeats one model over a list of seeds, as the Quickstart does. An experiment goes further: it runs
several configurations of a model, each over the same replications, on your machine or on remote workers. It
reports each KPI with a confidence interval, and the differences between configurations paired by replication.
[Experiments and comparisons](../observe/experiments.md) covers it.
