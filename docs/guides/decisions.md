# Decision slots, the coordinator and the controller

In the fleet layer a user decides what the vehicles do, and the library checks every decision before it applies it. The
decisions are taken by *slots*: small objects with one method that look at a read-only view of the model and answer with a
decision, "nothing now" or "ask me again later". A `Coordinator` asks them at the end of an instant, after every physical
update of that instant is done, and applies each answer through the commands of the fleets before it asks for the next.
This guide describes the coordinator, its triggers and round, the controller and its three slots, the view, the stock
slots, what happens when a decision is invalid, and the extension points of a layer built above. The fleet commands are in
[Pallets, positions and missions](pallets-and-missions.md).

```python
from simulatte.intralogistics import (
    Assign,
    Charge,
    Controller,
    Coordinator,
    EnergyAware,
    InvalidDecision,
    NearestIdle,
    NearestParking,
    ReplacePallet,
    RoundRobin,
    Send,
    StayInPlace,
    Stay,
    ThresholdThenFull,
    Trigger,
    View,
    Wait,
)
```

## The coordinator

`Coordinator(env=, fleets=, controller=None, max_round_decisions=10_000, name=None)` owns the controller, the fleets, the
open transport requests and the decision round. There is one per environment (`ValueError` for a second), built before
activation (`RuntimeError` after). Its id is `name`, or `coordinator-<n>`, and its recorded state is `requests`, the ids of
the open requests in opening order. `Coordinator.of(env)` returns the environment's coordinator or `None`;
`coordinator.add(fleet)` takes a fleet built later, before activation; `coordinator.fleets` and `coordinator.requests` list
what it holds. `coordinator.controller` defaults to a `Controller` with no slots.

The coordinator is also the object the traffic controller calls back to move an idle vehicle out of the way, through
`Fleet.make_way` (see [Idle vehicles](intralogistics.md#idle-vehicles-make-way-service-nodes-parking)). Commands stay public:
any code may call `fleet.assign`, `send` or `charge` at any time, and they are validated in the same way. The barrier only
governs when the controller is asked. A model that wants every decision to pass through its controller calls no command
itself.

### Transport requests

A transport request is a pallet and a destination waiting for a vehicle. It exists for models that do not decide the pallet,
the destination and the vehicle together: the user opens a request, and the dispatch slot picks the vehicle.

```python
request = coordinator.request(pallet, destination)  # a position, or a holder whose first free position will do
coordinator.cancel(request)  # closes an open request without a mission
```

`request` raises `ValueError` for a pallet that is not at a position or that already has an open request, and `TypeError` for
a destination that is neither. A request has an id (`request-<n>`), `pallet`, `destination`, `opened_at`, `open`, and, once
served, the `mission`. It emits `request.opened` and `request.closed`.

The lifecycle follows from these rules:

- A request is closed by the `Assign` that serves it, with reason `assigned`, or by `cancel`, with reason `cancelled`.
- **A closed request stays closed.** When its mission is later revoked, the request does not reopen; a model that still wants
  the transport opens a new one.
- `remove_pallet` refuses a pallet with an open request, and `buffer.available(sku)` skips it: a pallet with an open request
  is not offered to anything else.
- The round refuses an `Assign` whose pallet has an open request that the `Assign` does not name, and an `Assign`
  that names a request for another pallet or destination: rule `request_mismatch`. It refuses a closed
  request: `request_closed`. A `ReplacePallet` with a pallet that has an open request is a `request_mismatch` too, since the
  mission serves no request of it.
- A direct `fleet.assign` of a pallet with an open request is not refused. The mission runs, and a sink that removes the
  pallet at the drop-off meets the `ValueError` of `remove_pallet`. Cancel the request first.

## Triggers and the round

A round runs only at an instant at which a trigger was raised, and asks only the slots that listen to one of the raised
triggers. Components raise triggers as things happen.

| `Trigger` | Raised when | Subject |
|---|---|---|
| `REQUEST_OPENED` | a transport request is opened | the request |
| `PALLET_CREATED` | a pallet is created (those created before activation, at time 0) | the pallet |
| `POSITION_FREED` | a position becomes free: a pick-up, a released reservation, a removed pallet | the position |
| `POSITION_FILLED` | a position becomes occupied by a drop-off | the position |
| `VEHICLE_IDLE` | a vehicle has nothing in progress and no queued mission | the vehicle |
| `VEHICLE_READY` | a vehicle has nothing in progress and a queued mission | the vehicle |
| `MISSION_RETURNED` | a mission gave up its unloaded travel and is confirmed again | the mission |
| `PLACE_FREED` | a parking place or a station place is freed | the area or the station |
| `WAY_FREED` | another vehicle released what blocks a vehicle that a stock rest slot keeps (`Coordinator.released`); only the stock rest slots listen to it | the kept vehicle |
| `TRUCK_ARRIVED` | a truck arrives at its dock (a `Truck` raises it itself when it is made) | the truck |
| `TIMER` | a slot's own `Wait` fires | the slot's name |

A layer above defines its own `StrEnum` of triggers: `coordinator.raise_trigger(trigger, subject=None)` accepts a member of
any, and compares members as enum members, so that two enums with equal values stay apart. A pair `(trigger, subject)` is
recorded once per round. At activation no vehicle trigger is raised; the pallets created and the requests opened before it
are raised at time 0.

### The round

The coordinator registers one callback with `env.at_settle`, which runs once every event scheduled for the current instant
has been processed and before time advances. In that callback, if a trigger was raised, the round:

1. calls `before_round()` once (a hook of a layer above; here it does nothing);
2. calls `controller.decide(view)` and applies each item in turn: a `Wait` schedules a timer, any other item goes through
   `apply` and emits `decision.applied`; triggers raised meanwhile join the round's set. `decide` is called again while a
   call applied a decision, until one applies nothing;
3. in vehicle id order, starts the next mission of every ready vehicle;
4. when the controller decides rest, checks the service-node rule (below);
5. hands every vehicle raised `VEHICLE_IDLE` or `MISSION_RETURNED` that has nothing in progress to its traffic controller's
   `idle`: dispatch first, then make-way, as in 0.18.0.

An item that is not a decision raises `TypeError`. Decisions are applied one at a time, each validated against the state
the previous one left. Equal conditions give equal runs.

### The settle hook and its bounds

`env.at_settle(callback, describe=None)` is the hook of the environment: `callback` runs after the last event of an instant
and again if it scheduled an event at that instant. A pass is counted per instant, and the pass beyond
`env.settle_limit` (default 1,000, settable until activation) fails the run as `stalled`. In the same way a round that
applies more than `Coordinator(max_round_decisions=10_000)` items, `Wait` included, fails the run as `stalled`. Both
bounds are hard caps, whether or not the recorded state changed between passes. The hook costs nothing when no callback is
registered, and stepping an environment without one is the step it always was.

A run stopped with `env.run(until=t)` ends before the pass at `t`, and the pass runs when the run continues. This needs
`simpy>=4.1.2`, which reschedules the stopping event; 0.19.0 raises the floor to it.

## The controller

`Controller(charging=None, dispatch=None, rest=None)` bundles the three slots. `decide(view)` asks them in this order:
charging, dispatch, rest. A slot is asked when it listens to a raised trigger, or when its name is the subject of a raised
`TIMER` (its own `Wait` coming back), and is asked again until it answers `None` or a `Wait`. Each answer is yielded before
the next question, so the round applies it first and the next question sees its effect through the view.

| Slot | Decides | Answers |
|---|---|---|
| `charging` | whether a vehicle goes to charge now, to which station, and up to which level | `Charge`, `Wait` or `None` |
| `dispatch` | which vehicle carries which open transport request | `Assign`, `Wait` or `None` |
| `rest` | what an idle vehicle does: stay, or go to which node or parking area | `Send`, `Stay`, `Wait` or `None` |

A slot is any object with a `listens` attribute (a `frozenset` of `Trigger` members) and a `decide(view)` method. The
decisions are plain frozen dataclasses, printed with the ids of what they name:

| Decision | Fields | The command it makes |
|---|---|---|
| `Assign` | `pallet`, `destination`, `agv`, `after=None`, `request=None` | `Fleet.assign`; with a request, closes it |
| `Revoke` | `mission` | `Fleet.revoke` |
| `ReplacePallet` | `mission`, `pallet` | `Fleet.replace_pallet` |
| `Send` | `agv`, `target`, `purpose="rest"` | `Fleet.send` |
| `Charge` | `agv`, `station`, `until=1.0` | `Fleet.charge` |
| `Stay` | `agv` | none: leaves an idle vehicle where it stands |
| `Wait` | `until` | a timer for the slot |

A `Stay` changes nothing in the model, so the round remembers it instead: the vehicle a `Stay` was applied for is left out
of `view.idle_vehicles()` until the round's decisions end. A rest slot that answers `Stay` for the first idle vehicle it
finds therefore moves on to the next one and answers `None` when none is left, without keeping a memory of its own; the
other slots, asked again after the `Stay`, do not see that vehicle in the same round either. The next round sees it idle
again.

`controller.asking` names the slot being asked (`"charging"`, `"dispatch"` or `"rest"`), and the round reports it with each
decision it applies and in the diagnosis of an invalid one.

### Wait

`Wait(until)` asks the slot again at `until`, a time later than now: the coordinator raises a `TIMER` trigger at that time
whose subject is the slot's name. A `Wait` that is not later than now is an invalid decision (`wait_not_later`), and
`Wait(math.inf)` schedules nothing.

**A slot has one pending retry.** A `Wait` answered while an earlier retry of the same slot is pending schedules nothing,
and the slot is asked again at the earlier time. A `Wait` earlier than the pending one replaces it. A slot that wants a
later time asks again when it is woken.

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


with Environment() as env:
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

### A joint controller

A user who wants to decide jointly subclasses `Controller` and overrides `decide(view)` to yield or return decisions. The
round calls it at every round, whatever was raised, so it examines `view.raised()` itself. It sets `self.asking` to the name
the round should report. `decides_rest` is true when the rest slot is set; a joint controller that decides rest overrides it.
A joint controller that answers `Stay` should dispatch first: the vehicle it stays is left out of `view.idle_vehicles()` for
the rest of the round, so a request that only that vehicle could serve stays open, with no failure, until a later trigger
starts another round.

The mark of a `Stay` shows only through `view.idle_vehicles()`. A slot that picks its vehicles otherwise (from
`view.raised()`, or from `fleet.vehicles` with `view.busy` and `view.queue`, as the stock rest slots do) and answers `Stay`
must remember its answers itself, or it is asked again and answers again until the round fails as `stalled`.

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

### Charging with no rest slot

A charged vehicle holds its station's place, and takes no new mission, until it leaves the station's node. Leaving is a
decision of the rest slot, so a model with charging and no rest slot keeps its charged vehicles on their stations until a
mission queued for them starts.

What happens next depends on the traffic control:

- Under free flow, or under a traffic policy that asks for no make-way move (`WaitOnly`), nothing moves the vehicle. It is
  never idle again, so the stock dispatch slots never give it a mission, and nothing fails the run: it stands on its
  station to the end, its level falling by its idle power if it has one, and a request that no other vehicle can serve
  stays open.
- Under a traffic controller that asks for make-way moves (`ReservationController` with `StandardTrafficPolicy`), a
  vehicle whose wait the charged vehicle blocks has it make way: it leaves the station's node and is idle again, and
  dispatch can use it. A vehicle with idle power that stood on the station until its battery emptied fails the run with
  `battery_depleted` at that make-way request.

The coordinator accepts such a controller, since a model may move its charged vehicles with fleet commands of its own;
with the stock slots, give the controller `StayInPlace` or `NearestParking` as its rest slot.

## The view

A slot receives a `View`, the coordinator's view of the live state (`coordinator.view`). It is read-only by convention: it
offers queries and no command, no random stream, and returns tuples and numbers, never the internal lists. It shows what a
real control system could know. Vehicles are listed in id order; a Position given where a node is wanted stands for its node.

| Query | Answers |
|---|---|
| `now`, `raised()` | the time, and the triggers raised for this round with their subjects |
| `fleets()`, `requests()` | the coordinator's fleets and open requests |
| `idle_vehicles(fleet=None)` | nothing in progress, no queued mission, no charge; not a vehicle without a node, nor one a `Stay` was applied for in this round |
| `ready_vehicles(fleet=None)` | nothing in progress, a queued mission, no charge waiting for a place, no retry delay: the mission starts at the end of the round; not a vehicle without a node |
| `moving_vehicles(fleet=None)` | on a rest or make-way move |
| `busy(agv)`, `charging(agv)`, `queue(agv)` | a mission, move or charge in progress; a charge from its decision until the vehicle leaves the station's node; the confirmed missions not started |
| `node(agv)` | where its next travel starts (the stop node for a moving vehicle) |
| `level(agv)`, `capacity(agv)` | battery level now (idle power included) and capacity, `None` without a battery |
| `on_service_node(agv, node=None)` | whether it stands (or `node` is) on a node where no vehicle may rest, under a traffic controller that controls occupancy |
| `standard_target(agv, parking=True)` | the node of the standard search for a resting vehicle, or `None` |
| `made_way_from(agv)` | the nodes it made way from in its current chain of make-way moves |
| `move_returned(agv)` | the purpose of its last move when it ended at this instant where it started |
| `move_ended(agv)` | the purpose of its last move when it ended at this instant, arrived or given up, where the vehicle stands |
| `delayed(agv)` | it stands out the retry delay of a give-up, a mission's or a charge's travel; it goes on by itself |
| `free_positions(holder)`, `first_free(destination, agv=None)`, `pallets(sku=None, holder=None, available=False)` | positions and pallets |
| `route_cost(agv, origin, destination, *, load_weight=0.0, purpose="travel", loaded=False)`, `energy(...)` | the router's cost and the estimated energy; `inf` without a route |
| `stations(fleet)`, `station_use(station)`, `parking(fleet)`, `parking_free(area)` | facilities and their occupancy |

Things a slot should know:

- **`moving_vehicles` may hold a vehicle with a queued mission**: one standing out the retry delay of a give-up and moved
  out of the way, or one whose charge is queued at a full station and that is moved off a service node. `Assign(after=None)`
  to such a vehicle is refused with `vehicle_busy`, because its queue is not empty; `Assign` with `after` the last mission
  of the queue is accepted.
- **The view's queries look at the vehicle's battery.** `route_cost`, `energy` and `standard_target` fail the run with
  `battery_depleted` when the vehicle's idle power has overdrawn its battery, or its level is exactly 0, whatever the
  router (see [Energy and idle power](intralogistics.md#energy-and-idle-power)). One exception, for the route queries
  `route_cost` and `energy` only: a vehicle at 0 on the node of a station of its fleet does not fail them, since it can
  charge there, and they answer that no route leads elsewhere (`inf`). `standard_target` is a request to move the vehicle,
  and it fails the run for such a vehicle, as a make-way request does.
- **`route_cost` returns a negative or NaN cost as it is given**; the stock slots read such a cost as a defect of the router
  and raise `ValueError` naming it.
- **A vehicle with decided work is not moved where it cannot reach it.** `standard_target` leaves out a node from which the
  fleet's router finds no route to where the vehicle must go next: the station of a charge that is queued or reserved, or the
  origin of the mission whose retry delay it stands out.
- **`standard_target` leaves out the nodes of the vehicle's make-way chain** (`made_way_from`), where it would be asked to
  make way again by the vehicle it made way for.

## The stock slots

The reference slots keep the behaviour of 0.18.0's strategies, not their results: digests of intralogistics runs change.

### Dispatch

`NearestIdle()` and `RoundRobin()` listen to `REQUEST_OPENED`, `VEHICLE_IDLE`, `POSITION_FREED`, `PALLET_CREATED` and
`TIMER`. They take the open requests in opening order and answer for the first one they can serve: the pallet is at a
position with no exit reservation, `view.first_free(destination)` is a position, and some idle vehicle's type is
compatible with the pallet and the position and has a finite route cost to the pallet and from the pallet to the position
(the routes `Fleet.assign` requires) and neither holder refuses the service: the origin's `check_reachable` for a pick-up
and the destination's, through `first_free(destination, agv)`, for a drop-off. A candidate therefore carries its own
destination position, and the stock slots never propose what a rack, a staging area or a truck would refuse (`no_lift`,
`lane_blocked`, `lane_conflict`, `no_pick_up`); for buffers `check_reachable` answers `None` and nothing changes. `NearestIdle` takes the vehicle of least `(cost, id)`; `RoundRobin` takes
`candidates[cursor % len(candidates)]` and advances the cursor, so strict turns are not kept when the candidates change. A
request whose destination is full stays open and is served at a later round.

### Rest

`StayInPlace()` and `NearestParking()` listen to `VEHICLE_IDLE`, `PLACE_FREED` and `WAY_FREED`.

**One decision per mission or charge.** The rest decision is taken once, when a vehicle ends a mission or a charge (its
`VEHICLE_IDLE`). A vehicle that may stay where it stands and becomes idle at the end of a move (`Fleet.send`,
whatever its purpose: rest, make-way or charging; `view.move_ended`) is not decided again: it stays where the move left
it, as in 0.18.0.

**A charged vehicle leaves its station under any controller.** A vehicle that has charged and still stands on its station's
node holds the place and takes no mission until it leaves, so the rest slot moves it, whichever traffic controller the model
uses, and a vehicle that stands on a service node under a controller that controls occupancy is moved too. A vehicle that
must move is decided at the first round in which the rest slot is asked once it is at rest, raised or not. For the first that has a node of the standard search they
answer `Send(agv, target, "rest")`; a target that is the node of a parking area of the fleet with a place available is sent
as that area, so that the place is reserved. Staying anywhere else is the absence of a decision.

`NearestParking` sends an idle vehicle to the parking area with a place available of least route cost (purpose `rest`),
ties by the order of the fleet's areas. It leaves out the area on the vehicle's own node, an area on a node where it may
not rest, and an area on a node it made way from in its current chain; when no area has a route, it falls back to
`StayInPlace`'s rule. It sends a vehicle whether or not its way is free now: the vehicle waits in traffic like any travel.

**A rest slot that parks a vehicle at every `VEHICLE_IDLE` can loop for ever.** `VEHICLE_IDLE` is raised at the end of a
make-way move too. A slot that sends such a vehicle to park sends it back towards the vehicles it made way for; arriving, it
asks the vehicles in the area, or beside it, to make way, and each of them, idle where it made way to, is sent back in turn.
Nothing deadlocks and nothing fails, time advances, and the run never returns (random world 9930742 under
`StandardTrafficPolicy` did so with `NearestParking` until it left such a vehicle where it stood). A rest slot of your own
that parks idle vehicles should leave one whose `view.move_ended(agv)` is not `None` where it is, unless it must move; the
stock slots take no decision for it at all.

**Kept until a release.** When a vehicle that must move has no target, the slot keeps it and answers no `Wait`: there is
no timer and no test of progress. It is kept with the resources that block every way out of its node, when every arc
leaving the node has a blocked item (under `ReservationController` and its own view), or with none. When another vehicle
releases one of those resources, or any traffic resource for a vehicle kept with none, the reservation controller tells the
coordinator (`Coordinator.released(agv, resources)`), which raises `WAY_FREED` for the kept vehicle; the slot asks again
for it then, and at any `PLACE_FREED`, and at no other time. So a vehicle in a retry delay that frees the way when its delay
ends asks the kept vehicle again as it moves off, and so does a ready vehicle whose mission starts. When nothing is ever
released the vehicle stays where it is: on a service node it may keep a vehicle waiting behind it for good (with staging
areas, hold a row), and a run without a horizon can end.

**A traffic controller of your own.** One that controls occupancy owes the coordinator the same notice: call
`Coordinator.of(env).released(agv, resources)` (if the environment has a coordinator) whenever it frees resources that `agv` held. Without it, a vehicle the stock
rest slots keep under that controller is asked again only at a `PLACE_FREED` or its own `VEHICLE_IDLE`. The notice does
nothing when no vehicle is kept.

**A vehicle queued at a full station.** One whose charge request is queued (`CHARGING_WAIT`) is only moved off a service
node by the rest slot and is never sent to park (a parking move spends energy no charging rule budgets): its search leaves
the parking areas' nodes out. A vehicle standing out the retry delay of a give-up (`view.delayed`), a mission's or a
charge's travel, is left where it is: it goes on by itself when the delay ends, and may be moved out of the way
meanwhile.

**A move that gave up at once.** A vehicle whose rest move ended at the current instant without leaving its node
(`view.move_returned` is `"rest"`) is not sent again at that instant. When it must move, it is kept as one without a
target, and asked again at a release by another vehicle.
The give-ups of a vehicle's rest and make-way moves count against the traffic policy's bound
(`StandardTrafficPolicy(max_give_ups=3)`) until one of its moves arrives or one of its missions concludes. A rest slot
that keeps sending a vehicle into the same deadlock does not repeat it for ever: past the bound the vehicle's move is
offered no give-up, so another member is moved, or the deadlock stands and the run fails with `deadlock`.

### Charging

`ThresholdThenFull(threshold=0.2, until=1.0)` and `EnergyAware(reserve=0.0, until=1.0)` listen to `VEHICLE_IDLE` and
`VEHICLE_READY`. They answer only for a vehicle raised with one of them in this round that is idle or ready, has no charge
and has a battery whose level is below `until * capacity`, so that they never return a charge the fleet refuses. Both choose
the station of least route cost among those whose energy (`view.energy` from the vehicle's node) the level covers, else the
station of least route cost; a full station queues the vehicle; a vehicle for which no station has a route is skipped.

- `ThresholdThenFull` charges the first such vehicle, in id order, whose `level / capacity <= threshold`, to `until`. A ready
  vehicle keeps its mission confirmed and starts it when the charge has ended. A threshold at or above the level a rest move
  leaves charges again after every rest move.
- `EnergyAware` charges a ready vehicle when its level is below the energy to its next mission's origin, to the destination
  (with the pallet's weight) and from there to the nearest station, plus `reserve * capacity`; and an idle vehicle when its
  level is at most the energy to the nearest station plus the reserve. The reserve must cover the most energy a rest or
  make-way move of the model adds to the way to a station; with `0.0` a move away from the station after a mission can empty
  the battery. A mission given to a vehicle on a rest or make-way move starts where the move ends with no `VEHICLE_READY`,
  so the ready rule does not see it either: the stock dispatch slots give missions to idle vehicles only, and a dispatch
  slot of your own that gives them to moving vehicles needs a reserve that covers such a mission too.

Vehicles do no energy planning of their own: a travel runs to its claim horizon whatever the battery. An energy rule that
cannot be met shows as a failure (below), not as a diversion.

The plant warehouse model (`simulatte.intralogistics.plant`) names `NearestParking`, `ThresholdThenFull`, `EnergyAware`, both traffic policies and the routers in a registry of reference policies beside its own slots, and takes them by name through `plant_controller`; in the plant `StayInPlace` is not a named rest policy, and `EnergyAware` by its name takes a reserve that `build_plant` derives from the plant's network, since the plant's missions slots give missions to vehicles on rest moves (W97). See [Reference policies](plant.md#reference-policies).

## The service-node rule

A vehicle may not rest on a service node: a node a holder serves from (a buffer's node), or the node of a charging station.
The rule holds under a traffic controller that controls occupancy (`on_service_node` is false under free flow). It
replaces the clearing of service nodes that the coordinator of 0.18.0 did by itself.

The round checks it at two points, and only for a vehicle from which the standard search (`view.standard_target`) finds a
node at that instant:

- A `Stay` decision for an idle vehicle on a service node is invalid (`stay_on_service_node`); so is a `Stay` for a vehicle
  that is not idle (`not_idle`).
- At the end of a round, when the controller decides rest (`controller.decides_rest`, true when the rest slot is set), a
  vehicle raised `VEHICLE_IDLE` in that round that is still idle on a service node fails the run, with the slot `rest` and
  the rule `stay_on_service_node`.

The rule yields in these cases:

- A vehicle for which the standard search finds no node at that instant stays, since it cannot do otherwise, and no later
  instant checks it again: the round looks only at vehicles raised `VEHICLE_IDLE` in it.
- A vehicle whose last rest move ended at this instant without leaving its node (`view.move_returned(agv) == "rest"`) is
  waiting to move and not resting by choice, so it may stay for that instant.
- A charged vehicle still on its station and a vehicle queued at a full station are not idle, so neither point checks them;
  the stock rest slots move them.
- Nothing is checked under free flow, and the end of the round checks nothing for a controller that does not decide rest
  (a `Stay` it answers is still checked).

The stock rest slots keep every vehicle that must move and has no target, and ask again for it when another vehicle
releases what blocks it or a place is freed (`WAY_FREED`, `PLACE_FREED`), so they move it once a way off opens. A rest slot
of your own need not; a vehicle it leaves on a service node after the instant it became idle is not failed, so a slot that
should keep service nodes clear asks again as the stock slots do (it may listen to `PLACE_FREED`; `WAY_FREED` is raised
only for the vehicles the stock slots keep).

## Invalid decisions and run failures

A decision that breaks a rule raises `InvalidDecision(rule, message, *, slot=None)` and changes nothing. `rule` is one of
`control.RULES` (the names are listed in [Pallets, positions and missions](pallets-and-missions.md#the-rule-names)); `slot`
names the slot that took the decision when a helper slot asked through the view raised it. The round turns it into the end of
the run: `RunFailure("invalid_decision")`.

A `RunFailure` has a `kind`, a `message` and a `diagnosis`. The four kinds are `invalid_decision`, `deadlock`,
`battery_depleted` and `stalled`. `env.run()` raises it, `env.failure` holds it, `run.failed` is the last event of the
trace, and nothing happens after it: resources stay as they were at the failure.

For an invalid decision the diagnosis (`failure.diagnosis`, a `Diagnosis`) holds the instant (`time`), the vehicles,
missions and positions involved, the `slot`, the `decision` as the `repr` of the item (each object by its id), the `rule`, and
`inputs`: the raised triggers (`triggers`) and, by what the decision names, `vehicle`, `node`, `state`, `level` and `queue`;
`pallet` and `position`; `destination` and `destination_state`; `mission`, `target` or `station`. A layer above adds keys by
overriding `inputs(item)`.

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


with Environment() as env:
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

The other kinds come from the traffic and energy rules: `deadlock` when the traffic controller reports a deadlock that
the traffic policy does not resolve (the standard policy's bound on give-ups counts a mission's give-ups and a vehicle's
give-ups of rest and make-way moves), `battery_depleted` when a drain would take a level below zero, and `stalled` when
settling or a round does not end. See [Deadlocks](intralogistics.md#deadlocks-and-stuck-waits) and
[Energy](intralogistics.md#energy-and-idle-power). Experiments record the kind, the instant and the KPIs of a failed
replication (see [Experiments](../observe/experiments.md#failed-replications)).

## Extension points for a layer above

A layer built on the fleet adds its rules and slots without changing the fleet or the coordinator. Four points exist.

- **`Fleet(rules=MissionRules())`.** `check_assign`, `check_revoke`, `check_replace` and `check_charge` run inside the
  command's transaction, after the fleet's own checks and before its route checks, and return the name of a registered rule
  or `None` (the fleet raises `ValueError` for an unregistered name). The notifications `confirmed`, `revoked`, `replaced`,
  `charging`, `concluded` and `departed` run once the command is applied: `charging` at the start of applying `charge`,
  `concluded` after `mission.concluded`, and `departed` for every node a vehicle leaves, after the fleet's own handling of it.
  The checks hold whoever calls a command.
- **Coordinator subclass hooks.** `before_round()` is called once per round before the controller is asked: a layer above
  applies there the fixed rules that react to the state of the instant. `apply(item)` validates and applies a decision and
  returns the ids its `decision.applied` names; a subclass handles its own decisions and calls `super().apply(item)` for the
  rest. `inputs(item)` returns the dict of the diagnosis of an invalid decision.
- **`control.register_rules(names)`** adds rule names to `control.RULES`; a name registered twice is a no-op and a name that
  is not a non-empty string raises `ValueError`. Read it as `control.RULES`: a registration replaces the set.
- **Triggers** of its own, as a `StrEnum`, raised with `coordinator.raise_trigger`.

A holder of a layer above uses the same points: `Holder.check_reachable` returns a registered rule, `service` and
`service_lock` describe its services (see [Holders](pallets-and-missions.md#holders)), and its slots listen to its triggers.

## Next

- [Pallets, positions and missions](pallets-and-missions.md)
- [Intralogistics guide](intralogistics.md)
- [Intralogistics API](../api/intralogistics.md)
