# The decision round

This page explains how decisions are taken in a transport model: who asks, when, in what order, and what
happens to a decision that breaks a rule. After it you can predict when a slot of yours is asked, what it sees,
and why a run fails with `invalid_decision`.

Read [Pallets, holders and missions](pallets-holders-missions.md) first. The tables of triggers, decisions,
rule names and stock slots are in [Triggers, decisions and rule names](../reference/decisions-and-rules.md).

## You decide, the library checks

A fleet takes no decision. Which vehicle carries which pallet, where an idle vehicle rests and when a vehicle
charges are decided by **slots**: small objects with one method, `decide(view)`, that look at a read-only view
of the model and answer with a decision, with `None` for "nothing now", or with `Wait(until)` for "ask me
again then".

One `Coordinator` per environment asks the slots and applies their answers through the fleets' commands. Every
answer is validated before it is applied. So you can write the logic of a study, a dispatch rule for example,
without writing the bookkeeping, and a mistake in your rule stops the run with a diagnosis and does not
corrupt it.

A `Controller` bundles three slots:

| Slot | Decides |
|---|---|
| `charging` | whether a vehicle goes to charge now, at which station, up to which level |
| `dispatch` | which vehicle carries which open transport request |
| `rest` | what an idle vehicle does: stay, or go to a node or a parking area |

You fill each with a stock slot (`NearestIdle`, `NearestParking`, `ThresholdThenFull` and others), with a
slot of your own, or leave it empty.

## Decisions are taken at the end of an instant

Several things can happen at one simulated instant: a vehicle arrives, a pallet is dropped, a position becomes
free. A decision taken in the middle of them would see a state that is about to change. The coordinator
therefore waits until every event of the instant is processed, and then runs one **round**. The hook it uses
is public: `env.at_settle(callback)` runs code of your own at the same point.

A round runs only when something raised a **trigger** at that instant: a request was opened, a vehicle became
idle, a position was freed. Each slot declares the triggers it listens to, and is asked only when one of them
was raised. A model in which nothing happens costs no decision.

```mermaid
sequenceDiagram
    participant M as Components
    participant C as Coordinator
    participant S as Slots
    participant F as Fleets
    participant T as Traffic controller
    M->>C: raise triggers during the instant
    Note over C: every event of the instant is processed
    loop while a slot answers a decision
        C->>S: decide(view): charging, then dispatch, then rest
        S-->>C: a decision, Wait or None
        C->>F: validate, then apply
    end
    C->>F: start the next mission of each ready vehicle
    Note over C: check that no idle vehicle rests on a service node
    C->>T: tell it which vehicles are idle
```

Four properties follow from this order.

- **One decision at a time.** Each answer is applied before the next question, so the next question sees its
  effect through the view. A dispatch slot asked twice in one round does not give the same vehicle twice: after
  the first `Assign` the vehicle is no longer idle.
- **Charging comes first.** A vehicle that must charge is taken before dispatch can give it a mission, and rest
  is decided last, for the vehicles that got nothing else.
- **Missions start after the decisions.** A vehicle given a mission is *ready*, and its mission starts when the
  round's decisions end. A charging slot can still send a ready vehicle to charge before it leaves.
- **Equal conditions give equal runs.** Vehicles, requests and positions are offered in a fixed order, and a
  slot has no random stream, so a seed gives one run.

## Transport requests

A transport request is a pallet and a destination that wait for a vehicle. It separates two decisions: your
model says *what* must move with `coordinator.request(pallet, destination)`, and the dispatch slot says *which
vehicle* moves it, with an `Assign` that names the request and closes it.

A closed request stays closed, also when its mission is later revoked: a model that still wants the transport
opens a new one. While a request is open its pallet is offered to nothing else.

## Asking again later

A slot that cannot decide now answers `None` and is asked again at the next trigger it listens to. When no
trigger will come, it answers `Wait(until)`, and the coordinator asks it again at that time. The program below
has a dispatch slot that serves nothing before time 50:

```python { .run }
from simulatte import Environment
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
    SKU,
    TrapezoidalProfile,
    Trigger,
    Wait,
)
from simulatte.intralogistics.events import DecisionApplied
from simulatte.layout import Explicit


class Shift:
    """A dispatch slot that serves requests from `start` on, and asks again then."""

    listens = frozenset({Trigger.REQUEST_OPENED, Trigger.VEHICLE_IDLE})

    def __init__(self, start):
        self.start = start
        self.inner = NearestIdle()

    def decide(self, view):
        if view.now < self.start:
            return Wait(self.start) if view.requests() else None
        return self.inner.decide(view)


with Environment(seed=7) as env:
    a, b, p = Node("A", 0, 0), Node("B", 20, 0), Node("P", 10, 5)
    env.layout.set_network(Explicit(LayoutGraph([a, b, p], [Arc(a, b), Arc(a, p), Arc(p, b)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=4, source=[box], pick_time=4.0)
    dock = Buffer(env=env, name="Dock", node=env.layout.node("B"), capacity=4, sink=True, put_time=3.0)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=None,
    )
    agvs = [AGV(env=env, agv_type=cart, initial_node=env.layout.node("P")) for _ in range(2)]
    park = ParkingArea(env=env, name="Park", node=env.layout.node("P"), capacity=2)
    for agv in agvs:
        park.arrive(agv)  # the vehicles start parked
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=agvs, parking_areas=[park])
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(dispatch=Shift(50.0), rest=NearestParking())
    )

    env.bus.subscribe(lambda e: print(f"{e.t:6.1f}  {e.slot:<10}{e.decision:<8}{e.subjects}"), (DecisionApplied,))
    requests = [coordinator.request(store.available(box), dock) for _ in range(2)]
    env.run()
    for request in requests:
        mission = request.mission
        print(f"{request.id}: confirmed at {mission.confirmed_at}, concluded at {mission.concluded_at:.1f}")
```

```text
  50.0  dispatch  assign  ('mission-0', 'agv-0', 'pallet-0', 'Dock/0', 'request-0')
  50.0  dispatch  assign  ('mission-1', 'agv-1', 'pallet-1', 'Dock/1', 'request-1')
  76.6  rest      send    ('agv-0', 'Park')
  76.6  rest      send    ('agv-1', 'Park')
request-0: confirmed at 50.0, concluded at 76.6
request-1: confirmed at 50.0, concluded at 76.6
```

Both requests are opened at time 0 and served at 50, in one round: the slot is asked again after its first
`Assign` and gives the second request to the other vehicle. When the missions end, the rest slot sends each
vehicle back to the parking area.

## Idle vehicles and service nodes

A **service node** is a node where vehicles are served: a node a holder serves its positions from, or the node
of a charging station. `fleet.service_nodes` lists them once the environment is activated.

When traffic control enforces occupancy, an idle vehicle that rests on a service node blocks the next vehicle
that is served there. Moving it off is a decision like any other, and it belongs to the rest slot: the stock
slots `StayInPlace` and `NearestParking` make it. A controller that decides rest and leaves a vehicle idle on a
service node fails the run. [The service-node rule](../reference/decisions-and-rules.md#the-service-node-rule)
says which answers are invalid and when the rule yields.

The same slot moves a charged vehicle off its station. A charged vehicle holds its place, and takes no
mission, until it leaves the station's node. So when you fill the charging slot, fill the rest slot too.

## When a decision is invalid

A decision that breaks a rule changes nothing and ends the run with `RunFailure("invalid_decision")`. Its
diagnosis names the slot, the decision, the rule and the inputs the decision was taken on, so you can see
which line of your slot to correct. The stock slots never propose what a fleet or a holder would refuse.

`invalid_decision` is one of four kinds of `RunFailure`. The others are `deadlock`, from traffic that no
reaction resolves, `battery_depleted`, and `stalled`, for a round or an instant that does not end. After a
failure nothing more happens in the run: `env.run()` raises it and `env.failure` holds it.
[Run failures](../reference/decisions-and-rules.md#run-failures) describes each kind.

Commands stay public. Your own code may call `fleet.assign` or `fleet.charge` at any time, and they are
validated in the same way. The round only governs when the controller is asked.
