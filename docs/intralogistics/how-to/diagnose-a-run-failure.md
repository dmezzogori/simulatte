# Diagnose a RunFailure

This how-to reads the failure of a run that could not go on. After it you can tell the four kinds of failure
apart, find what caused one and know what to change.

You should have a model that runs, as after [step 4 of the tutorial](../tutorial/your-own-dispatch-slot.md).

A run of an intralogistics model does not go on in a state that makes no sense: a decision that breaks a rule, a
deadlock that nothing resolves or an empty battery ends it at once, with a `RunFailure`. The model stays as it
was at that instant, and nothing happens after it.

## 1. Catch the failure

`env.run()` raises the failure. Catch it to read it, or let it stop the program:

```python
from simulatte import RunFailure

try:
    env.run(until=3600)
except RunFailure as failure:
    print(failure.kind, failure.message)
```

After the failure `env.failure` holds it. KPI collectors report over the window up to the failure.

## 2. Read the kind

| `failure.kind` | The run ended because | Look first at |
|---|---|---|
| `invalid_decision` | a slot answered a decision that breaks a rule | `diagnosis.slot`, `diagnosis.rule`, `diagnosis.decision` |
| `deadlock` | vehicles wait for one another and the traffic policy found no way out | `diagnosis.vehicles`, `diagnosis.held`, `diagnosis.requested` |
| `battery_depleted` | a vehicle needed more energy than it had | `diagnosis.vehicles`, `diagnosis.detail` |
| `stalled` | the decisions of one instant never ended | `diagnosis.detail` |

`failure.message` says the same in one sentence, and is often enough.

## 3. Read the diagnosis

`failure.diagnosis` holds the state involved. `time` is the instant of the failure, and `vehicles`, `missions`
and `positions` the ids involved. The other fields depend on the kind.

**`invalid_decision`.** `slot` is the slot that answered, `decision` what it answered and `rule` the name of the
rule it broke. `inputs` is what the slot could see: the triggers raised, and the state of the vehicle, the pallet
and the destination the decision names. Fix the slot so that it answers only what holds:
[Rule names](../reference/decisions-and-rules.md#rule-names) says what each rule requires.

**`deadlock`.** `held` pairs each vehicle with the nodes and segments it holds, and `requested` with those it waits
for. Draw the cycle: each vehicle waits for something another one holds. The cause is nearly always the layout.
[Enable traffic control](enable-traffic-control.md#5-design-the-layout) says what to change.

**`battery_depleted`.** `detail` holds the vehicle's level, the energy it needed, the arc, and the `cause`: `arc`
for a travel, `idle` for idle power, `service` for the travel inside a holder, `empty` for a vehicle found at a
level of exactly 0. Charge earlier: see [Add charging](add-charging.md#4-size-the-rule).

**`stalled`.** A slot kept answering at one instant without the model moving on: more than 10,000 decisions in a
round, or more than 1,000 passes at one time. Usually a slot answers the same decision again and again, or
two slots undo each other. `detail` holds the count, and [Bounds](../reference/decisions-and-rules.md#bounds)
says how to change the two limits.

## 4. Look at the instant in Studio

A recorded run that fails is still a complete recording: its last event is `run.failed`. Record the model with a
`TraceRecorder`, open the file with `simulatte view`, and drag the timeline to the end. The map shows where every
vehicle stood, what it held and whom it waited for, and the **Events** panel what happened just before.
[Reading the map](../../studio/reading-the-map.md#traffic) describes the marks.

## The complete program

A dispatch slot with a defect: its `Assign` does not name the request it serves.

```python { .run }
from simulatte import Environment, RunFailure
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Assign,
    Buffer,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    Node,
    SKU,
    TrapezoidalProfile,
    Trigger,
)
from simulatte.layout import Explicit


class Careless:
    """A dispatch slot with a defect: its Assign does not name the request it serves."""

    listens = frozenset({Trigger.REQUEST_OPENED})

    def decide(self, view):
        for request in view.requests():
            position = view.first_free(request.destination)
            return Assign(request.pallet, position, view.idle_vehicles()[0])  # request=request is missing
        return None


env = Environment(seed=7)
a, b = Node("A", 0, 0), Node("B", 20, 0)
env.layout.set_network(Explicit(LayoutGraph([a, b], [Arc(a, b)])))
box = SKU("box", weight=10.0, volume=0.1)
store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=2, source=[box])
line = Buffer(env=env, name="Line", node=env.layout.node("B"), capacity=2, sink=True)
profile = TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0)
cart = AGVType(name="cart", speed_profile=profile, battery_capacity=None)
agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("A"))
fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=Careless()))
coordinator.request(store.available(box), line)

try:
    env.run(until=600)
except RunFailure as failure:
    diagnosis = failure.diagnosis
    print(f"kind:     {failure.kind}")
    print(f"message:  {failure.message}")
    print(f"time:     {diagnosis.time}")
    print(f"slot:     {diagnosis.slot}")
    print(f"rule:     {diagnosis.rule}")
    print(f"decision: {diagnosis.decision}")
    for key, value in diagnosis.inputs.items():
        print(f"  {key}: {value}")

print(f"env.failure is set: {env.failure is not None}")
```

```text
kind:     invalid_decision
message:  the slot dispatch answered Assign(pallet='pallet-0', destination='Line/0', agv='agv-0', after=None, request=None): request_mismatch: pallet-0 has the open request request-0; the Assign names no request
time:     0.0
slot:     dispatch
rule:     request_mismatch
decision: Assign(pallet='pallet-0', destination='Line/0', agv='agv-0', after=None, request=None)
  destination: Line/0
  destination_state: free
  level: None
  node: A
  pallet: pallet-0
  position: Store/0
  queue: ()
  state: IDLE
  triggers: (('request_opened', 'request-0'), ('pallet_created', 'pallet-0'), ('pallet_created', 'pallet-1'))
  vehicle: agv-0
env.failure is set: True
```

The message alone gives the answer: the pallet has an open request and the `Assign` names none. The diagnosis
adds what the slot saw: an idle vehicle at `A`, the pallet at `Store/0`, a free destination, and the trigger
`request_opened` that had the slot asked. Adding `request=request` to the `Assign` fixes it.
