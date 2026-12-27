# Triggers, decisions and rule names

This page is the reference of the decision round: the coordinator, transport requests, the triggers, the
decisions a slot may answer, the stock slots, every rule name with its meaning, and the failures of a run.
Use it to look up when a slot is asked, what an answer does and why a decision was refused.

[The decision round](../explanation/decision-round.md) explains the model. The queries a slot reads are in
[The view's queries](view.md), and the commands that decisions make in
[Fleet commands and mission states](fleet-and-missions.md).

## The coordinator

```python
Coordinator(
    *,
    env,
    fleets,
    controller=None,
    max_round_decisions=10_000,
    name=None,
    label=None,
)
```

| Member | Meaning |
|---|---|
| `Coordinator.of(env)` | the environment's coordinator, or `None` |
| `add(fleet)` | takes a fleet built later, before activation |
| `fleets`, `requests` | its fleets and its open transport requests |
| `controller` | the `Controller`; one with no slots when none is given |
| `view` | the [view](view.md) that the slots receive |
| `request(pallet, destination)`, `cancel(request)` | open and close a transport request |
| `raise_trigger(trigger, subject=None)` | raises a trigger for the round of this instant |
| `released(agv, resources)` | the notice a traffic controller gives when `agv` frees floor; see [Rest](#rest) |

An environment has one coordinator: a second raises `ValueError`. It is built before activation and raises
`RuntimeError` after it. Its id is `name`, or `coordinator-<n>`.

## Transport requests

`coordinator.request(pallet, destination)` opens a `TransportRequest`. The destination is a position, or a
holder, of which the first free position will do. A request has `id` (`request-<n>`), `pallet`, `destination`,
`opened_at`, `open` and, once served, `mission`.

- `request` raises `ValueError` for a pallet that is not at a position or already has an open request, and
  `TypeError` for a destination that is neither a position nor a holder.
- `request` and `cancel` raise `RuntimeError`, with nothing changed, when a subscriber of the event bus calls them. To
  act on an event, see [Commands after an event](fleet-and-missions.md#commands-after-an-event).
- A request is closed by the `Assign` that names it, with the reason `assigned`, or by `cancel`, with the
  reason `cancelled`. The events are `request.opened` and `request.closed`.
- A closed request stays closed, also when its mission is revoked.
- While a request is open, `remove_pallet` refuses its pallet and `buffer.available(sku)` skips it.
- Requests opened before activation are decided at time 0, in the order they were opened.

The round refuses an `Assign` or a `ReplacePallet` that disagrees with the open requests; see
`request_mismatch` and `request_closed` under [Rule names](#rule-names).

!!! warning "A direct `fleet.assign` does not look at requests"
    A pallet with an open request can still be assigned by calling the fleet yourself. A sink that removes it
    at the drop-off then raises `ValueError`. Call `coordinator.cancel(request)` first.

## Triggers

A round runs only at an instant at which a trigger was raised, and asks only the slots that listen to one of
the raised triggers.

| `Trigger` | Raised when | Subject |
|---|---|---|
| `REQUEST_OPENED` | a transport request is opened | the request |
| `PALLET_CREATED` | a pallet is created; those created before activation, at time 0 | the pallet |
| `POSITION_FREED` | a position becomes free: a pick-up, a released reservation, a removed pallet | the position |
| `POSITION_FILLED` | a drop-off occupies a position | the position |
| `VEHICLE_IDLE` | a vehicle has nothing in progress and no queued mission; also a vehicle that starts to wait for a place at a full station, or to stand out the delay after a charge's give-up | the vehicle |
| `VEHICLE_READY` | a vehicle has nothing in progress and a queued mission | the vehicle |
| `MISSION_RETURNED` | a mission gave up its unloaded travel and is confirmed again | the mission |
| `PLACE_FREED` | a place of a parking area or a charging station is freed | the area or the station |
| `WAY_FREED` | another vehicle released what blocks a vehicle that a stock rest slot keeps | the kept vehicle |
| `TRUCK_ARRIVED` | a truck is made at its dock | the truck |
| `TIMER` | a slot's own `Wait` fires | the slot's name |

- A pair `(trigger, subject)` is recorded once per round.
- No vehicle trigger is raised at activation.
- A layer of your own defines its triggers as a `StrEnum` and raises them with `raise_trigger`. Members are
  compared as enum members, so two enums with equal values stay apart.

## The round

The round runs after the last event of an instant, before time advances. The coordinator registers it with
`env.at_settle(callback)`, which runs a callback at that point; code of your own can use the same hook.

1. `before_round()` is called once. It does nothing unless a subclass overrides it.
2. `controller.decide(view)` is called and each answer is applied in turn: a `Wait` schedules a timer, any
   other decision is validated and applied, and emits `decision.applied`. Triggers raised meanwhile join the
   round. `decide` is called again while a call applied a decision.
3. In vehicle id order, the next mission of every ready vehicle starts.
4. When the controller decides rest, the [service-node rule](#the-service-node-rule) is checked.
5. Every vehicle raised `VEHICLE_IDLE` or `MISSION_RETURNED` that has nothing in progress is handed to its
   traffic controller, which may ask it to make way.

An answer that is not a decision raises `TypeError`.

### Bounds

| Bound | Default | Past it |
|---|---|---|
| `env.settle_limit`, the times the `at_settle` callbacks run at one instant; settable until activation | 1,000 | the run fails as `stalled` |
| `Coordinator(max_round_decisions=)`, the answers applied in one round, `Wait` included | 10,000 | the run fails as `stalled` |

A run stopped with `env.run(until=t)` ends before the round at `t`. The round runs when the run continues.

## The controller and its slots

`Controller(*, charging=None, dispatch=None, rest=None)` asks its slots in this order: charging, dispatch, rest.

| Slot | Answers |
|---|---|
| `charging` | `Charge`, `Wait` or `None` |
| `dispatch` | `Assign`, `Wait` or `None` |
| `rest` | `Send`, `Stay`, `Wait` or `None` |

A slot is any object with:

- `listens`, a `frozenset` of trigger members;
- `decide(view)`, which returns one decision, a `Wait`, or `None`.

A slot is asked when it listens to a raised trigger, or when its own `Wait` fires, and is asked again until
it answers `None` or a `Wait`. `controller.asking` names the slot being asked: `"charging"`, `"dispatch"` or
`"rest"`.

### A joint controller

To decide the three together, subclass `Controller` and override `decide(view)` to yield decisions.

- The round calls it at every round, whatever was raised: read `view.raised()` yourself.
- Set `self.asking` to the name the round should report.
- `decides_rest` is true when the rest slot is set. Override it if your controller decides rest.

```python
class Joint(Controller):
    def __init__(self):
        super().__init__()
        self.asking = "joint"

    def decide(self, view):
        for request in view.requests():
            idle = view.idle_vehicles()
            position = view.first_free(request.destination)
            if idle and position is not None:
                yield Assign(request.pallet, position, idle[0], request=request)
```

This is an excerpt: it needs a model around it.

## Decisions

The decisions are frozen dataclasses.

| Decision | Fields | Effect |
|---|---|---|
| `Assign` | `pallet`, `destination`, `agv`, `after=None`, `request=None` | `Fleet.assign`; closes `request` when given |
| `Revoke` | `mission` | `Fleet.revoke` |
| `ReplacePallet` | `mission`, `pallet` | `Fleet.replace_pallet` |
| `Send` | `agv`, `target`, `purpose="rest"` | `Fleet.send` |
| `Charge` | `agv`, `station`, `until=1.0` | `Fleet.charge` |
| `Stay` | `agv` | leaves an idle vehicle where it stands |
| `Wait` | `until` | asks the slot again at `until` |

**`Stay`** changes nothing in the model. The round remembers it: the vehicle is left out of
`view.idle_vehicles()` until the round's decisions end, for every slot. A slot that finds its vehicles another
way, from `view.raised()` for example, must remember its own `Stay` answers, or it is asked again until the
round fails as `stalled`.

**`Wait(until)`** raises a `TIMER` at `until`, whose subject is the slot's name.

- `until` must be later than now: otherwise the decision is invalid, `wait_not_later`.
- `Wait(math.inf)` schedules nothing.
- A slot has one pending retry. A `Wait` earlier than the pending one replaces it; a later one schedules
  nothing, and the slot is asked at the earlier time.

## The stock slots

### Dispatch

`NearestIdle()` and `RoundRobin()` listen to `REQUEST_OPENED`, `VEHICLE_IDLE`, `POSITION_FREED`,
`PALLET_CREATED` and `TIMER`.

They take the open requests in opening order and answer for the first they can serve. A vehicle is a candidate
when it is idle, its type is compatible with the pallet and the destination, it has a route to the pallet and
from there to the destination, and neither holder refuses the service. They never propose what a fleet or a
holder would refuse. A request whose destination is full stays open.

| Slot | Takes |
|---|---|
| `NearestIdle` | the candidate of least route cost to the pallet; ties by vehicle id |
| `RoundRobin` | the candidates in turn, in the order of the fleets and by vehicle id within a fleet. Turns are not strict when the set of candidates changes |

### Rest

`StayInPlace()` and `NearestParking()` listen to `VEHICLE_IDLE`, `PLACE_FREED` and `WAY_FREED`.

| Slot | Does |
|---|---|
| `StayInPlace` | leaves a vehicle where it stands, unless it must move |
| `NearestParking` | sends an idle vehicle to the parking area with a place available of least route cost; ties by the order of the fleet's areas. A vehicle that already stands on the node of one of its fleet's areas stays, unless it must move |

A vehicle **must move** when it has charged and still stands on its station's node, under any traffic
controller, or when it stands on a service node under a controller that enforces occupancy. `StayInPlace`
then answers `Send(agv, target, "rest")` with the node of the
[standard search](traffic.md#the-standard-search), or with the parking area when that node is the node of an
area with a place. `NearestParking` sends the vehicle to the nearest area as above, and answers as
`StayInPlace` when no area qualifies.

Rules common to both:

- **One decision per mission or charge.** Rest is decided when a vehicle ends a mission or a charge. A vehicle
  that may stay and becomes idle at the end of a move is not decided again.
- **Kept until a release.** A vehicle that must move and has no target is kept, with no `Wait`. It is asked
  again when another vehicle releases what blocks it (`WAY_FREED`) or a place is freed (`PLACE_FREED`).
- **A vehicle queued at a full station** is moved only off a service node, never to a parking area.
- **A vehicle in the delay after a give-up** is left where it is.
- `NearestParking` leaves out the area on the vehicle's own node, an area on a node where it may not rest and
  an area on a node it made way from. When no area has a route it follows `StayInPlace`'s rule.

!!! warning "A rest slot of your own"
    `VEHICLE_IDLE` is raised at the end of a make-way move too. A slot that sends every idle vehicle to park
    sends such a vehicle back towards the vehicles it made way for, and the run can go on for ever without a
    failure. Leave a vehicle whose `view.move_ended(agv)` is not `None` where it is, unless it must move.

A traffic controller of your own that enforces occupancy calls `Coordinator.of(env).released(agv, resources)`
whenever it frees floor that `agv` held. Without the call, a vehicle that the stock rest slots keep is asked
again only at a `PLACE_FREED` or its own `VEHICLE_IDLE`.

### Charging

`ThresholdThenFull(threshold=0.2, until=1.0)` and `EnergyAware(reserve=0.0, until=1.0)` listen to
`VEHICLE_IDLE` and `VEHICLE_READY`. They answer for a vehicle raised in this round that is idle or ready, has
no charge, and whose level is below `until * capacity`.

Both choose the station of least route cost among those the battery can reach, else the station of least
route cost. A full station queues the vehicle. A vehicle with no route to any station is skipped.

| Slot | Charges a vehicle when |
|---|---|
| `ThresholdThenFull` | `level / capacity <= threshold` |
| `EnergyAware`, ready vehicle | its level is below the energy of its next mission and of the way from there to the nearest station, plus `reserve * capacity` |
| `EnergyAware`, idle vehicle | its level is at most the energy to the nearest station, plus `reserve * capacity` |

- A ready vehicle that charges keeps its mission confirmed and starts it when the charge has ended.
- With `ThresholdThenFull`, a threshold at or above the level that a rest move leaves charges again after
  every rest move.
- With `EnergyAware`, `reserve` must cover the energy of the rest and make-way moves that follow a decision.
  With `0.0`, a move away from the station after a mission can empty the battery.
- `EnergyAware` does not see a mission given to a vehicle on a rest move. A dispatch slot of your own that
  does so needs a reserve that covers such a mission.

## The service-node rule

Under a traffic controller that enforces occupancy, a vehicle may not rest on a service node: a node that a
holder serves from, or the node of a charging station. The round checks it at two points.

| Point | Checked | Result |
|---|---|---|
| a `Stay` decision | the vehicle is idle | else invalid, `not_idle` |
| a `Stay` decision | the vehicle is not on a service node | else invalid, `stay_on_service_node` |
| the end of a round, when the controller decides rest | no vehicle raised `VEHICLE_IDLE` in this round is still idle on a service node | else the run fails, slot `rest`, rule `stay_on_service_node` |

The rule yields in these cases:

- The standard search finds no node for the vehicle at that instant. It stays, and is not checked again later.
- The vehicle's last rest move ended at this instant on the node it started from
  (`view.move_returned(agv) == "rest"`). It may stay for that instant.
- A charged vehicle on its station and a vehicle queued at a full station are not idle, so they are not
  checked. The stock rest slots move them.
- Nothing is checked under free flow. The end of the round checks nothing for a controller that does not
  decide rest.

A rest slot of your own that should keep service nodes clear asks again for a vehicle it could not move, as
the stock slots do; listening to `PLACE_FREED` is one way.

## Rule names

A decision that breaks a rule raises `InvalidDecision(rule, message, *, slot=None)` and changes nothing.
`control.RULES` holds the names of the fleet and of the round, and the names of a holder once its class is
imported.

### Fleet commands

| Rule | The command was refused because |
|---|---|
| `unknown_vehicle` | the vehicle is not of this fleet |
| `unknown_mission` | the mission is not of this fleet |
| `unknown_station` | the charging station or parking area is not of this fleet |
| `pallet_not_at_position` | the pallet is on a vehicle or was removed |
| `pallet_taken` | another mission already takes the pallet |
| `same_position` | the destination is the pallet's own position |
| `holder_retired` | the destination's holder left the model, such as a departed truck |
| `destination_not_free` | the destination is occupied or reserved |
| `incompatible` | the vehicle type's `compatible` refuses the pallet or the destination |
| `vehicle_charging` | the vehicle has a charge |
| `vehicle_busy` | the vehicle has work in progress or a queue that the command does not allow |
| `queue_order` | `after` is not the vehicle's last mission, which is the last of its queue or, with an empty queue, the one in progress; or `after` is concluded or revoked |
| `unreachable` | the router finds no route for a leg of the work |
| `mission_started` | the mission is no longer `confirmed` |
| `same_node` | the target of a move is the vehicle's own node |
| `parking_full` | the parking area has no place available |
| `target_is_service_node` | the target of a rest move is a service node that is not a parking area's |
| `no_battery` | the vehicle has no battery to charge |
| `invalid_level` | `until` is not in `(0, 1]` |
| `level_reached` | the battery is already at `until` or above |

### The round

| Rule | The decision was refused because |
|---|---|
| `request_mismatch` | the pallet has an open request that the `Assign` does not name, the named request is for another pallet or destination, or a `ReplacePallet` takes a pallet with an open request |
| `request_closed` | the named request is closed |
| `not_idle` | a `Stay` names a vehicle that is not idle |
| `stay_on_service_node` | a vehicle would rest on a service node |
| `wait_not_later` | a `Wait` is not later than now |

### Holders

| Rule | Holder | The service was refused because |
|---|---|---|
| `no_lift` | `Rack` | the slot is above the floor and the vehicle type has no `lift` |
| `lane_blocked` | `StagingArea` | a position on the way into the row is occupied or reserved |
| `lane_conflict` | `StagingArea` | the drop-off's position is on the way of another mission in the same row |
| `no_pick_up` | `Truck` | nothing is picked up from a truck |

## Run failures

A run that cannot continue ends with a `RunFailure`. `env.run()` raises it, `env.failure` holds it, and
`run.failed` is the last event of the trace. Nothing happens after it.

| `kind` | The run failed because |
|---|---|
| `invalid_decision` | the round applied a decision that breaks a rule |
| `deadlock` | traffic control found a deadlock that no reaction resolved |
| `battery_depleted` | a drain would take a battery below zero, or a decision met an empty battery |
| `stalled` | an instant or a round did not end within its [bound](#bounds) |

A failure has `kind`, `message` and `diagnosis`. The `Diagnosis` has:

| Field | Holds |
|---|---|
| `time` | the instant of the failure |
| `vehicles`, `missions`, `positions` | the ids involved |
| `held`, `requested` | for each vehicle involved, the traffic resources it holds and asks for |
| `slot`, `decision`, `rule` | for an invalid decision: the slot, the decision with each object by its id, and the rule |
| `inputs` | for an invalid decision: the raised triggers and the state of what the decision names |
| `detail` | anything else: battery levels, the cause of a depletion, settle passes |

The program below has a dispatch slot that forgets to name the request, and prints the diagnosis:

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
    """A dispatch slot that forgets to name the request its pallet has."""

    listens = frozenset({Trigger.REQUEST_OPENED})

    def decide(self, view):
        for request in view.requests():
            return Assign(request.pallet, request.destination.positions[0], view.idle_vehicles()[0])
        return None


with Environment(seed=7) as env:
    a, b = Node("A", 0, 0), Node("B", 20, 0)
    env.layout.set_network(Explicit(LayoutGraph([a, b], [Arc(a, b)])))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=2, source=[box])
    dock = Buffer(env=env, name="Dock", node=env.layout.node("B"), capacity=2, sink=True)
    cart = AGVType(
        name="cart",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=None,
    )
    agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("A"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=Careless()))
    coordinator.request(store.available(box), dock)
    try:
        env.run()
    except RunFailure as failure:
        diagnosis = failure.diagnosis
        print(failure.kind, "at", diagnosis.time)
        print("slot:", diagnosis.slot, "rule:", diagnosis.rule)
        print("decision:", diagnosis.decision)
        print("inputs:", {key: diagnosis.inputs[key] for key in ("vehicle", "pallet", "position", "destination")})
    print("the run failed:", env.failure is not None)
```

```text
invalid_decision at 0.0
slot: dispatch rule: request_mismatch
decision: Assign(pallet='pallet-0', destination='Dock/0', agv='agv-0', after=None, request=None)
inputs: {'vehicle': 'agv-0', 'pallet': 'pallet-0', 'position': 'Store/0', 'destination': 'Dock/0'}
the run failed: True
```

A failed replication of an experiment keeps its kind, its instant and its KPIs up to the failure; see
[Failed replications](../../observe/experiments.md#failed-replications).

## Extension points

A layer built on the fleet adds rules and decisions without changing the fleet or the coordinator.

| Point | Use |
|---|---|
| `Fleet(rules=MissionRules())`, its checks | `check_assign`, `check_revoke`, `check_replace` and `check_charge` run inside the command, after the fleet's own checks and before its route checks, and return a registered rule name or `None` |
| `MissionRules`, its notifications | `confirmed`, `revoked`, `replaced`, `charging`, `concluded` and `departed` are called once the command is applied |
| `Coordinator.before_round()` | called once per round before the controller is asked |
| `Coordinator.apply(item)` | validates and applies a decision, and returns the ids its `decision.applied` names; handle your own decisions and call `super().apply(item)` for the rest |
| `Coordinator.inputs(item)` | returns the `inputs` of the diagnosis of an invalid decision |
| `register_rules(names)` | adds rule names; read them as `control.RULES` |
| a `StrEnum` of triggers | raised with `coordinator.raise_trigger` |

A holder of your own returns a registered rule name from `check_reachable`; see
[Writing a holder](holders.md#writing-a-holder).
