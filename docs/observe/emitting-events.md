# Writing components that emit events

This page is for people who extend Simulatte with components of their own. It shows how to give a component an
identity, declare an event type, emit it so that traces, Studio and KPI collectors see your component like a
built-in one, and check your work in debug mode.

You should have read [Events and KPIs](events-and-kpis.md) and [Reproducibility](reproducibility.md). A model
that only uses the built-in components needs none of this.

## 1. Make the component an entity

An entity is a component with an id that events and traces can name. Mix in `Entity` with a `kind`, declare the
fields of its recorded state, and attach the object in its constructor once those fields exist:

```python
from simulatte.entities import Entity, FieldSpec, StateSchema


class InspectionStation(Entity, kind="inspection_station"):
    state_schema = StateSchema({"inspected": FieldSpec("int")})

    def __init__(self, env, *, name=None):
        self.inspected = 0
        env.entities.attach(self, name=name)
```

`attach` gives the entity its id: the `name` you pass, or `<kind>-<n>` with a counter per kind, such as
`inspection_station-0`. It also emits `entity.created` with the entity's first state. The recorded state is the
attributes named in the schema, plus a `label` for display.

A `FieldSpec` takes the type of the field as it is written to a trace: `"str"`, `"int"`, `"float"`, `"bool"`,
`"array"`, `"map"` or `"any"`. Add `nullable=True` for a field that can be `None`, and `collection="list"` or
`collection="map"` for a field whose items have that type.

An id is unique in its environment: a second entity with the same name raises. A name has no `/` and no NUL
character, and is not of the form `<kind>-<n>`, which is kept for generated ids.

`env.entities.get(id)` returns an entity, `env.entities.live()` the entities that exist now, and
`env.entities.snapshot()` their states. `env.entities.retire(obj)` ends an entity's life and emits
`entity.retired`; your own references to the object stay valid.

The production builders accept `prefix=`, which is put before the ids of everything they build, so that two
systems can share one environment: `prefix="a."` gives `a.wc-0`, `a.shopfloor` and so on.

## 2. Declare an event type

An event type is a class decorated with `@event_type`. Its annotations are the fields of the event:

```python
from simulatte import DomainEvent
from simulatte.events import event_type


@event_type("inspection.finished", touches={"inspection_station": ("inspected",)})
class InspectionFinished(DomainEvent):
    station: str
    item: int
    duration: float
```

The decorator makes the class a frozen dataclass with keyword-only fields and registers it under its name.
`touches` says which state fields of which entity kinds this event may change. Leave it out for an event that
changes no recorded state.

Field values must be plain data: numbers, strings, booleans, `None`, tuples and `FrozenMap`. Refer to an entity
by its id, never by the object.

## 3. Emit behind a guard

Build and emit the event only when somebody listens. `env.wants(EventClass)` is a constant-time check, so a run
without subscribers pays almost nothing for your events:

```python
self.inspected += 1
if env.wants(InspectionFinished):
    deltas = Deltas.build().set(self.id, "inspected", self.inspected).done()
    env.emit(InspectionFinished(station=self.id, item=item, duration=duration, deltas=deltas))
```

`env.emit` stamps the event with the time and its sequence number and delivers it. An instance can be emitted
once.

Three rules keep observers from changing a run:

- **Change the state outside the guard.** The line `self.inspected += 1` runs whether or not anybody listens.
- **Build the event from data you already have.** Do not call a user's policy or callback to fill a field: the
  call would happen only when somebody listens.
- **Draw random numbers outside the guard**, from a stream of the environment.

### Deltas

The deltas of an event are the changes it makes to the recorded state. A reader that applies the deltas of
every event to the initial state gets the state at any instant: this is how
[`Trace.state_at`](traces.md#move-to-an-instant) and Studio work. An event whose component changed a recorded
field carries the delta of that change.

`Deltas.build()` returns a builder with one method per operation, each taking the entity id and the field
first:

| Operation | Changes |
|---|---|
| `set(entity, field, value)` | a field |
| `insert(entity, field, index, value)`, `remove(entity, field, value)`, `move(entity, field, value, index)` | a list field |
| `put(entity, field, key, value)`, `delete(entity, field, key)` | a map field |

## 4. Set up at activation

An environment is in preparation until it is activated. `env.run()` activates it on first use; `env.activate()`
does it by hand, which a script that advances time with `env.step()` must do first. Activation captures the
initial state that traces and the digest start from.

To compute something once every component exists, register a function with `env.on_activate(fn)`. It runs at
activation and must not schedule events or advance time. `Collector.on_activate` is the same hook for a
collector.

## 5. Check in debug mode

`Environment(debug=True)` checks every event as it is emitted, and raises at the first problem:

- a field whose value does not have the declared type, or is `None` where that is not allowed;
- a delta on a field that the event type does not list in `touches`, or that the entity's schema does not have;
- a mutable container, such as a list or a dict, anywhere in an event;
- a subscriber that schedules a SimPy event or draws a random number;
- two different values bound to one random stream with `env.bind`;
- an `extra` value of a log call that is not plain data.

Debug mode is slower and never changes results. Use it in the tests of a component.

## The complete program

The station inspects one item after another. The program runs it in debug mode, records it, and reads the
station's state back from the trace:

```python
from simulatte import DomainEvent, Environment, Trace, TraceRecorder
from simulatte.distributions import Exponential
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas, event_type


@event_type("inspection.finished", touches={"inspection_station": ("inspected",)})
class InspectionFinished(DomainEvent):
    station: str
    item: int
    duration: float


class InspectionStation(Entity, kind="inspection_station"):
    state_schema = StateSchema({"inspected": FieldSpec("int")})

    def __init__(self, env: Environment, *, name: str | None = None) -> None:
        self.env = env
        self.inspected = 0
        env.entities.attach(self, name=name)
        self._duration = env.bind(Exponential(0.5), kind="scalar", stream=f"{self.id}/duration", owner=self.id)
        env.process(self._work())

    def _work(self):
        env = self.env
        item = 0
        while True:
            duration = self._duration()
            yield env.timeout(duration)
            self.inspected += 1
            if env.wants(InspectionFinished):
                deltas = Deltas.build().set(self.id, "inspected", self.inspected).done()
                env.emit(InspectionFinished(station=self.id, item=item, duration=duration, deltas=deltas))
            item += 1


with Environment(seed=3, debug=True) as env:
    TraceRecorder(env, "inspection.simtrace")
    station = InspectionStation(env, name="inspection")
    env.run(until=20)

trace = Trace.open("inspection.simtrace")
start, end = trace.cursor_range
print(f"inspected {station.inspected} items; verified {trace.verify()}")
print(f"recorded state at the end: {dict(trace.state_at(end)['inspection'])}")
```

```text
inspected 11 items; verified True
recorded state at the end: {'$kind': 'inspection_station', 'inspected': 11, 'label': 'inspection'}
```

The state read from the trace equals the object's, which shows that the deltas are complete. This block has no
**Run** button, because Python in the browser cannot write a trace.

A collector can now subscribe to `InspectionFinished` with `scope_field = "station"`, as in
[Write a collector](events-and-kpis.md#write-a-collector).

## See also

- [Event catalogue](../reference/events.md): the built-in event types, as models for your own.
- [Events and traces API](../api/events-and-traces.md): `event_type`, `Entity`, `StateSchema` and `Deltas`.
- [Extending the shop floor](../tutorials/shopfloor-extensibility.md): hooks and strategies of the production
  components.
