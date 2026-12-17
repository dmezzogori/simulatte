# Events and traces

This page lists what makes a run observable and reproducible: events and the bus, entities, random streams, the
digest, the run manifest and traces. Use it to look up how to subscribe to events, declare an event or an
entity of your own, and record or read a trace.

[Events and KPIs](../observe/events-and-kpis.md) explains the model, and
[Record and replay a trace](../observe/traces.md) the trace file. The
[event catalogue](../reference/events.md) lists every event with its fields.

## Events

Every state change is a typed event. Subscribe with `env.bus.subscribe(handler, types)`; emit with `env.emit`
behind an `env.wants` guard.

::: simulatte.events.Event

::: simulatte.events.DomainEvent

::: simulatte.events.ObserverEvent

::: simulatte.events.event_type

::: simulatte.events.EventBus

::: simulatte.events.Subscription

::: simulatte.events.Deltas

::: simulatte.events.DeltaBuilder

::: simulatte.events.apply_deltas

::: simulatte.events.Catalog

::: simulatte.events.CatalogEntry

::: simulatte.events.FieldInfo

::: simulatte.events.CATALOG


## Built-in events

The events of the core and of a shop floor. The events of a fleet are on
[Metrics and events](intralogistics/metrics-and-events.md#events).

::: simulatte.events.RunFailed

::: simulatte.events.LogEvent

::: simulatte.events.KpiSample

::: simulatte.entities.EntityCreated

::: simulatte.entities.EntityRetired

::: simulatte.shopfloor.ShopFloorEntered

::: simulatte.shopfloor.OperationStarted

::: simulatte.shopfloor.OperationCompleted

::: simulatte.shopfloor.ShopFloorWipUpdated

::: simulatte.shopfloor.JobFinished

::: simulatte.server.JobQueued

::: simulatte.server.JobGranted

::: simulatte.server.JobQueueLeft

::: simulatte.server.JobReleased

::: simulatte.server.ServerQueueReordered

::: simulatte.server.ServerWorkCredited

::: simulatte.psp.PspEntered

::: simulatte.psp.PspExited

::: simulatte.policies.PolicyDecision


## Entities

A component that appears in events is an entity: it has an id and a declared state. `env.entities` is the
registry.

::: simulatte.entities.Entity

::: simulatte.entities.EntityRegistry

::: simulatte.entities.StateSchema

::: simulatte.entities.FieldSpec

::: simulatte.entities.base_kinds


## Random streams

Each component draws from a named stream derived from the environment's seed. See `Environment.rng` and
`Environment.bind`.

::: simulatte.rng.derive_seed

::: simulatte.rng.SamplerDescription


## Digest and manifest

The digest is a hash of what a run did; two runs with the same digest took the same decisions. The manifest
records what a run was made of.

::: simulatte.digest.SemanticDigest

::: simulatte.digest.Fingerprint

::: simulatte.provenance.Provenance

::: simulatte.provenance.RunManifest


## Traces

`TraceRecorder` writes a run to a file and `Trace` reads, seeks and verifies it.

::: simulatte.trace.TraceRecorder

::: simulatte.trace.ChunkLimits

::: simulatte.trace.Trace

::: simulatte.trace.ReaderLimits

::: simulatte.trace.TraceEvent

::: simulatte.trace.ChunkInfo

::: simulatte.trace.TraceCorrupted

::: simulatte.trace.RecordType
    options:
      show_if_no_docstring: true

::: simulatte.trace.Cursor

::: simulatte.trace.KpiPoint

::: simulatte.trace.Outcome
