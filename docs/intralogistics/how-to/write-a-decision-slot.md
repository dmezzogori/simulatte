# Write a decision slot

This how-to shows how to write the rule that decides what the vehicles of a fleet do: which vehicle carries which
request, when a vehicle charges, where an idle vehicle goes. After it you can write a slot of each of the three
kinds and ask to be woken at a later time.

You should have built a model with the stock slots, as in the
[tutorial](../tutorial/network-and-buffers.md); its [step 4](../tutorial/your-own-dispatch-slot.md) writes a
first dispatch slot.

## What a slot is

A slot is an object with two members, and needs no base class:

- `listens`: a `frozenset` of `Trigger` members. The slot is asked in a round in which one of them was raised.
- `decide(view)`: returns one decision, `None` for "nothing now", or `Wait(until)` for "ask me again at `until`".

The coordinator applies the decision and asks again, until the slot answers `None` or a `Wait`. So return one
decision at a time: the next call sees the model as the decision left it.

A `Controller` holds one slot of each kind and asks them in this order:

| Slot | Decides | Answers | Usual triggers |
|---|---|---|---|
| `charging` | which vehicle charges now, where, and up to which level | `Charge(agv, station, until)` | `VEHICLE_IDLE`, `VEHICLE_READY` |
| `dispatch` | which vehicle carries which request | `Assign(pallet, position, agv, request=request)` | `REQUEST_OPENED`, `VEHICLE_IDLE` |
| `rest` | where an idle vehicle goes | `Send(agv, target, "rest")`, `Stay(agv)` | `VEHICLE_IDLE` |

## 1. Read the model through the view

`decide` receives a `View`: queries and no commands. A slot changes nothing itself; it answers, and the
coordinator acts.

The view sorts the vehicles that can take a decision in two groups. An **idle** vehicle has nothing in
progress and no mission waiting: `view.idle_vehicles()`, and the trigger `VEHICLE_IDLE` when one becomes so. A
**ready** vehicle has nothing in progress and a mission waiting, which starts when the round's decisions end:
`view.ready_vehicles()`, and the trigger `VEHICLE_READY`. A charging slot looks at both, since it may send a
ready vehicle to charge before its mission starts.

`view.route_cost` takes the `purpose` of the travel it prices, `"travel"` by default. Pass `"charging"` for
the way to a station: the fleet routes a charge with that purpose, and a router may treat purposes
differently.
 The queries used most are `view.requests()`, `view.idle_vehicles()`, `view.node(agv)`,
`view.level(agv)`, `view.first_free(holder)` and `view.route_cost(agv, origin, destination)`.
[The view's queries](../reference/view.md) lists them all.

## 2. Answer with a decision the fleet accepts

Every decision is checked before it is applied. One that breaks a rule ends the run with a `RunFailure` of kind
`invalid_decision`. Answer only what holds now:

- `Assign` a vehicle from `view.idle_vehicles()`, to a free position, and name the request.
- `Charge` a vehicle that is idle or ready and has no charge yet: `not view.charging(agv)`. `until` is the level
  to charge to, as a fraction of the battery's capacity: `1.0` is full.
- `Send` a vehicle to a node, or to a parking area with a free place: `view.parking_free(area) > 0`.

[Rule names](../reference/decisions-and-rules.md#rule-names) lists every rule.

## 3. Ask to be woken with `Wait`

A slot is asked only when one of its triggers is raised. To act at a time when nothing else happens, answer
`Wait(until)` with a time later than `view.now`: the slot is asked again then, whatever it listens to. A slot
has one pending `Wait` at a time, and an earlier one replaces a later one.
[Decisions](../reference/decisions-and-rules.md#decisions) has the details.

## 4. Start a rest slot from a stock one

A rest slot has more duties than it seems. It must take a charged vehicle off its station, which holds its place
until it leaves. Under traffic control it must also move an idle vehicle off a node where others are served. And
it must not send a vehicle that has just ended a rest move again, or two vehicles can send each other round for
ever.

The stock slots `StayInPlace` and `NearestParking` do all three. The safe way to write your own is to hold
them and call their `decide` for the cases you do not change, as `ParkAtNight` does below.
[Idle vehicles and service nodes](../explanation/decision-round.md#idle-vehicles-and-service-nodes) explains
these duties, and [Rest](../reference/decisions-and-rules.md#rest) states them in full.

## The complete program

Three slots written by hand: a dispatch slot that serves requests two at a time, or one alone once it has waited
25 s; a charging slot; and a rest slot that parks vehicles only from 150 s on. The program prints each decision as
it is applied.

```python { .run }
from simulatte import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Assign,
    Buffer,
    Charge,
    ChargingStation,
    Controller,
    Coordinator,
    Fleet,
    LayoutGraph,
    NearestParking,
    Node,
    ParkingArea,
    SKU,
    StayInPlace,
    TrapezoidalProfile,
    Trigger,
    Wait,
)
from simulatte.intralogistics.events import DecisionApplied
from simulatte.layout import Explicit


class Batch:
    """Dispatch slot: serve requests two at a time, or one alone once it has waited `patience` seconds."""

    listens = frozenset({Trigger.REQUEST_OPENED, Trigger.VEHICLE_IDLE})

    def __init__(self, patience):
        self.patience = patience
        self.releasing = 0  # requests of the current batch still to assign

    def decide(self, view):
        requests = view.requests()
        if not requests:
            return None
        if self.releasing == 0:
            due = requests[0].opened_at + self.patience
            if len(requests) < 2 and view.now < due:
                return Wait(due)  # ask me again when the oldest request has waited long enough
            self.releasing = min(len(requests), 2)
        vehicles = view.idle_vehicles()
        position = view.first_free(requests[0].destination)
        if not vehicles or position is None:
            return None  # asked again when a vehicle becomes idle
        self.releasing -= 1
        return Assign(requests[0].pallet, position, vehicles[0], request=requests[0])


class ChargeBelow:
    """Charging slot: a vehicle at or below `threshold` of its battery charges to full at the nearest station."""

    listens = frozenset({Trigger.VEHICLE_IDLE, Trigger.VEHICLE_READY})

    def __init__(self, threshold):
        self.threshold = threshold

    def decide(self, view):
        for fleet in view.fleets():
            for agv in (*view.idle_vehicles(fleet), *view.ready_vehicles(fleet)):
                if view.charging(agv) or view.level(agv) > self.threshold * view.capacity(agv):
                    continue
                here = view.node(agv)
                station = min(
                    view.stations(fleet), key=lambda s: view.route_cost(agv, here, s.node, purpose="charging")
                )
                return Charge(agv, station, until=1.0)
        return None


class ParkAtNight:
    """Rest slot: by day an idle vehicle stays where it is, from `night` on it parks."""

    listens = NearestParking.listens

    def __init__(self, night):
        self.night = night
        self.by_day, self.by_night = StayInPlace(), NearestParking()

    def decide(self, view):
        slot = self.by_night if view.now >= self.night else self.by_day
        return slot.decide(view)


env = Environment(seed=7)
a, b, p, c = Node("A", 0, 0), Node("B", 20, 0), Node("P", 10, 6), Node("C", 10, -6)
env.layout.set_network(Explicit(LayoutGraph([a, b, p, c], [Arc(a, b), Arc(a, p), Arc(p, b), Arc(a, c), Arc(c, b)])))
node = env.layout.node

box = SKU("box", weight=10.0, volume=0.1)
store = Buffer(env=env, name="Store", node=node("A"), capacity=4, source=[box], pick_time=4.0)
line = Buffer(env=env, name="Line", node=node("B"), capacity=4, sink=True, put_time=3.0)

profile = TrapezoidalProfile(
    max_speed=2.0, acceleration=1.0, deceleration=1.0, battery_degradation_fn=lambda level: 1.0
)
cart = AGVType(name="cart", speed_profile=profile, battery_capacity=100.0)
agvs = [AGV(env=env, agv_type=cart, initial_node=node("P")) for _ in range(2)]
park = ParkingArea(env=env, name="Park", node=node("P"), capacity=2)
for agv in agvs:
    park.arrive(agv)
charger = ChargingStation(env=env, name="Charger", node=node("C"), n_slots=1, recharge_time=30.0)
fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=agvs, parking_areas=[park], charging_stations=[charger])
controller = Controller(dispatch=Batch(patience=25.0), charging=ChargeBelow(0.5), rest=ParkAtNight(night=150.0))
coordinator = Coordinator(env=env, fleets=[fleet], controller=controller)


def orders():
    for gap in (5.0, 60.0, 5.0, 100.0, 0.0):
        coordinator.request(store.available(box), line)
        yield env.timeout(gap)


env.process(orders())
env.bus.subscribe(
    lambda e: print(f"{e.t:6.1f}  {e.slot:<9} {e.decision:<7} {', '.join(e.subjects)}"), (DecisionApplied,)
)
env.run(until=400)
```

```text
   5.0  dispatch  assign  mission-0, agv-0, pallet-0, Line/0, request-0
   5.0  dispatch  assign  mission-1, agv-1, pallet-1, Line/1, request-1
  70.0  dispatch  assign  mission-2, agv-0, pallet-4, Line/0, request-2
  70.0  dispatch  assign  mission-3, agv-1, pallet-5, Line/1, request-3
 101.0  charging  charge  agv-0, Charger
 101.0  charging  charge  agv-1, Charger
 138.8  rest      send    agv-0, Park
 176.7  rest      send    agv-1, Park
 195.0  dispatch  assign  mission-4, agv-0, pallet-6, Line/0, request-4
 221.8  charging  charge  agv-0, Charger
 259.7  rest      send    agv-0, Park
```

Reading it:

- **Batches.** The requests opened at 0 and 5 s leave together at 5 s, and those of 65 and 70 s at 70 s.
- **The wait.** The request of 170 s is alone: `Batch` answered `Wait(195.0)` and is asked again then.
- **Charging.** At 101 s both vehicles are at 28 %, under the threshold of 50 %, and are sent to the one-place
  station, where `agv-1` queues.
- **Rest.** At 138.8 s the rest slot takes the charged `agv-0` off the station, though it is not night yet: that
  is the stock slot's doing.
