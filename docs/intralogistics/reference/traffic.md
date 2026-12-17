# Traffic control

This page is the reference of traffic control: the two controllers, the resources that
`ReservationController` derives from the network, claims and waits, the traffic policy and its reactions,
make-way moves, deadlocks, the rows of a staging area, and the traffic events. Use it to look up a rule, an
argument or the meaning of an event.

[The traffic model](../explanation/traffic.md) explains the model with drawings. What you can still meet is in
[Known limits](known-limits.md).

## Controllers

| Controller | Does |
|---|---|
| `FreeFlowController()` | grants every claim at once. No vehicle waits; it creates no entity and emits no traffic event. The default |
| `ReservationController(...)` | enforces occupancy: a vehicle moves only on resources it holds |

```python
ReservationController(
    env=env,
    graph=env.layout.graph(),
    node_capacity=1,  # the capacity of a node that declares none
    derive_corridors=True,
    hold_back_dead_ends=True,
    policy=None,  # StandardTrafficPolicy()
    priority_fn=None,  # agv -> float, higher first
    no_corridor=(),  # ids of nodes that no corridor is derived over
    passing_speed=None,  # the speed of a vehicle that passes an oncoming one; None turns passing costs off
)
```

- Pass it as `Fleet(traffic_controller=controller)` to every fleet it controls. A fleet built without it
  moves in free flow.
- An environment takes one `ReservationController`: a second raises `LayoutError`.
- The controller is built before the layout is prepared; a later one raises `LayoutError` with the code
  `lifecycle-error`. A fleet that takes it is built before activation; a later one raises `RuntimeError`.
- `node_capacity` below 1 raises `ValueError` at activation, and `no_corridor` given as one string raises
  `TypeError`.
- `passing_speed` that is not positive and finite raises `ValueError`. Its rule is under
  [Passing speed](#passing-speed).
- Every vehicle type of its fleets needs a `length`; otherwise `ValueError` naming the type.
- `priority_fn` must be a pure function of the model's state. How many times it is called is not specified.
- An id in `no_corridor` that is not a node of the graph raises `ValueError` at activation.
- Assigning `agv.current_node` yourself after activation bypasses traffic control.

Node capacities and zones are declared with the network, not here; see
[Network declarations](network-declarations.md#traffic-fields).

## Resources

The controller derives its resources when the environment is activated.

### Nodes

A node's capacity is the first of these that exists:

1. the `capacity` of a network override of the node;
2. the node's own capacity: `Explicit(capacities=)`, or the node's `capacity` in a layout file;
3. the network's `capacity`, of `Explicit`, `Lattice` or `Lanes`;
4. the sum of the capacities of the facilities on the node: a parking area's capacity, a charging station's
   places;
5. `node_capacity`.

A declared capacity smaller than the facilities' sum is logged as a warning at activation.

### Segments

One segment per pair of adjacent nodes, shared by both directions, with the arc's length. Its id is the two
node ids in sorted order joined by `~`, such as `"C1~J"`.

- A segment is held with a direction. Every holder of a segment without `passing` has the same direction, and the
  extents of the holders must fit in its length.
- On a segment whose arc has `passing=True`, only holders in the same direction count, so opposite traffic
  may be on it at once.
- A vehicle that reverses on a segment without `passing` holds it in both directions until its body has left it.

### Zones

A zone is a set of nodes and segments of which at most `capacity` vehicles may hold any member. You declare it
with the network: `zones={id: {"capacity": 1, "hold_back": False, "members": [...]}}`.

- A vehicle holds the zone while it holds any member.
- With `hold_back=True` the zone is claimed one leg before its first member, so a vehicle that cannot enter
  waits outside it.

### Corridors

Derived when `derive_corridors` is true. A corridor is a maximal chain of at least two two-way segments
without `passing`, whose interior nodes have exactly two neighbours and capacity 1. It runs between two
**ends**: nodes with three or more neighbours, or capacity above 1. A chain that leaves an end and comes back
to it is a corridor too.

- Vehicles in a corridor all travel in the same direction. A vehicle going the other way waits one node
  before its end until the corridor is empty of oncoming traffic, or on the end when its route starts there.
- Its id is `"corridor:<smallest interior node id>"`.
- No corridor is derived over a node of a staging row, or over a node in `no_corridor`, the ends included.
- A cycle with no end is not a corridor; the controller logs it once at activation.

### Dead-end branches

From every leaf, a node with one neighbour, the controller walks through nodes with two neighbours and
capacity 1 to the first node with three or more neighbours or capacity above 1: the **root**. The walked nodes
are a branch.

- A vehicle whose route enters a branch claims the root together with the rest of its route, so it waits
  before the root and not on it.
- `hold_back_dead_ends=False` turns the rule off.
- A line whose two ends are both leaves of capacity 1 has no branch.

## What a vehicle holds

The **extent** of a vehicle is `AGVType.length + AGVType.min_gap`.

| Resource | Held until |
|---|---|
| a node | the vehicle's front is one extent past it |
| a segment | the vehicle's front is one extent past its far node |
| a zone or corridor | the vehicle holds none of its members |

- A vehicle that stops keeps what its body covers.
- When a vehicle comes to rest on a node of capacity above 1, its whole trail is released.
- With a length of 0 and no gap, a node is released the instant the vehicle leaves it.

## Claims

For each leg `u -> v` of its route, a vehicle needs the segment in its direction, the node `v`, and every zone
and corridor that contains them, less what it already holds. The dead-end, corridor and hold-back rules can
extend a claim over several legs.

- A claim is granted all at once or not at all. A granted resource is never taken back.
- Pending claims are queued by priority, `priority_fn` higher first, then by request order.
- After every request, release and withdrawal, the controller grants every claim that has become admissible.
- A fairness rule stops a stream of vehicles in one direction from starving a vehicle that waits to go the
  other way through a corridor or a segment.

**Look-ahead.** A moving vehicle requests claims ahead until it holds the next arc plus its braking distance,
`v_max**2 / (2 * decel)`, plus `Fleet(lookahead_margin=0.0)`. When every claim is granted at once, travel
times equal those under free flow, unless a vehicle passes another under a [passing speed](#passing-speed).

## Passing speed

With `passing_speed=s`, a vehicle that passes an oncoming one on a segment whose arc has `passing=True` crosses
that segment more slowly. With `None`, the default, passing costs nothing.

**When a vehicle passes.** When the controller grants a claim, it looks at each segment of the claim whose arc
has `passing=True`. If another vehicle holds that segment in the opposite direction at that instant, the claiming
vehicle passes it there. A holder counts while any part of its body is on the segment, or while it holds the
segment ahead of itself.

**How much slower.** The vehicle covers a slow stretch `e` at `s` and the rest of the segment at its usual speed.
It does so under one speed cap for the whole segment, which gives the same time:

```text
e   = min(L, (E1 + E2) / 2)
cap = L / (L / v + e × (1/s − 1/v))
```

`L` is the segment's length, `E1` and `E2` the [extents](#what-a-vehicle-holds) of the two vehicles, and `v` the
speed cap of the arc without the rule. With several oncoming holders the largest `e` counts. On a segment no
longer than `e` the cap is `s`, and when `s` is at least `v` there is no cap. Two vehicles of extent 2.5 m on a
10 m arc at `v` = 1 and `s` = 0.5: `e` is 2.5 m and the cap 0.8, so the arc takes 12.5 s at constant speed
instead of 10 s.

**Who pays.**

- The decision is taken once, at the grant, and travels with it. Holdings that change later, also within the
  same instant, do not change it.
- It is taken per segment: on each segment the vehicle granted it second is slowed. In a meeting one vehicle or
  both are slowed, each on its own segments, and a vehicle can still be slowed on a segment that the other has
  just left.
- A claim that reaches over several legs, as a claim into a [dead-end branch](#dead-end-branches) does, is
  judged on all of them when it is granted, also on a segment that the oncoming vehicle has not yet left. The
  vehicle that enters a dead end can therefore be slowed on two segments by one oncoming vehicle.
- The cap holds for that one crossing. It ends with the crossing, or when the claim is withdrawn or the vehicle
  takes a new route; a new claim is judged again.

**What passes free.**

- A vehicle at rest on a node with room for more than one: it holds nothing behind it (see
  [What a vehicle holds](#what-a-vehicle-holds)), so there is nothing to pass.
- Two vehicles that both have a length and a gap of 0: the slow stretch is 0. When only one of the two has
  none, the stretch is half the other's extent, and the vehicle granted the segment second is slowed over it,
  whichever of the two it is.
- Everything under `FreeFlowController`, which holds nothing and has no passing speed.

**How the cap reaches the motion.** For a speed profile with kinematic limits the cap lowers the arc's speed in
the vehicle's plan. The passed segment always lies beyond what the vehicle held before the grant, where its plan
ended at rest, so it can always slow down in time. For a profile without limits, `v` is the arc's length over its
travel time without the pass, and the cap is passed as `speed_limit` to `travel_time` and to the motion
description. A profile of your own that ignores `speed_limit` therefore pays nothing, and one whose travel time
includes acceleration pays only approximately the time above.

No router, route cost or travel estimate anticipates a pass, as none anticipates a wait, and neither do the plant's
sizer and energy reserves. `CongestionAwareRouter` sees past passes, as it sees past waits, only through the
measured hold times of the resources, which a slowed crossing lengthens. A slowed crossing is recorded as any other
move, with its real duration; no event or KPI counts passes. `Granted.passings` lists the passes of a grant, each a `Passing(segment, stretch, speed)`.

## Waits

A vehicle that reaches the last node it holds with its next claim pending stops and waits.

| Event | Says |
|---|---|
| `traffic.wait_started` | the vehicle, the next node, the resources still needed and the vehicles that hold them |
| `traffic.wait_ended` | the reason: `granted`, `rerouted`, `stepped_aside`, `gave_up` or `interrupted` |
| `traffic.wait_stuck` | the wait is [stuck](#deadlocks-and-stuck-waits), with the blockers and what each is doing |

While a wait lasts, the vehicle's `wait` field holds `{since, node, resources, blockers}`.

## The policy

While a vehicle waits, the controller asks its `TrafficPolicy`. A policy has three methods:

| Method | Asked | Returns |
|---|---|---|
| `on_blocked(wait, view)` | when a wait starts and at each review | reactions, tried in order |
| `on_deadlock(waits, view)` | when a deadlock is found | reactions for its members |
| `make_way_target(blocker, wait, view)` | when an idle vehicle blocks a wait | a node, `None` for the standard search, or `StayIdle()` |

### Reactions

| Reaction | Succeeds when |
|---|---|
| `KeepWaiting(review_after=None)` | always; with a delay, the policy is asked again after it |
| `Reroute(avoid, max_cost_ratio=None)` | the router finds a route around `avoid` whose first claim is admissible now and, with a ratio, whose cost is at most that ratio times the cost of the route without `avoid` |
| `StepAside(target=None)` | the target, or the node of the standard search, can be reached with a first claim admissible now; the vehicle then routes to its goal again |
| `GiveUp(retry_after=1.0)` | the travel may end; a travel with a pallet on board never does |

### What a policy reads

| `TrafficWait` field | Holds |
|---|---|
| `agv`, `claim`, `since` | the waiting vehicle, its pending claim and the time the wait started |
| `blockers` | `Blocker` values: the vehicle, its `Disposition` and the resources it blocks |
| `reviews` | the reviews of this wait so far |
| `route` | the remaining route |
| `loaded` | whether a pallet is on board |
| `resolutions` | the reroutes and step-asides already staged for this vehicle and goal. A give-up is not counted and does not reset it; arriving at the goal does |
| `priority` | the vehicle's priority when the claim was made |
| `give_ups` | the give-ups that count against the policy's bound |

`give_ups` is the count that a policy bounds: the mission's for a travel of a mission, the charge's for a
travel to a charge, and the vehicle's for a rest or make-way move. See
[Give-ups](fleet-and-missions.md#give-ups).

The `TrafficView` gives read-only access to the network: capacities, holders, pending claims, dispositions,
routes and admissibility.

### StandardTrafficPolicy

```python
StandardTrafficPolicy(reroute_after=30.0, max_detour=1.5, max_resolutions=8, max_give_ups=3, retry_after=1.0)
```

| Argument | Meaning |
|---|---|
| `reroute_after` | the time between reviews of a wait; `None` for no review |
| `max_detour` | a reroute of a review may cost at most this many times the router's route from the vehicle's node to its goal. A reroute out of a deadlock has no bound |
| `max_resolutions` | a travel is rerouted or stepped aside at most this many times, in reviews and deadlocks together |
| `max_give_ups` | a give-up is offered only in a deadlock, to a travel that has used up `max_resolutions`, while the wait's `give_ups` is below it; 0 offers none |
| `retry_after` | the delay of a give-up, positive and finite; otherwise `ValueError` |

- When a wait starts, it keeps waiting. At each review it tries a reroute around what blocks the vehicle.
- A review is scheduled only while the network changes, so a run with a standing wait still ends.
- It answers `None` to `make_way_target`: the standard search chooses.

**In a deadlock** it orders the members, the least important first: lowest priority, without a pallet before
with one, latest to wait, then by vehicle id. It proposes, in this order:

1. a give-up, for each member without a pallet that has used up `max_resolutions` and whose `give_ups` is
   below `max_give_ups`;
2. a reroute around what its blockers block, with no bound on the detour, for each member that has not used
   up `max_resolutions`;
3. a step aside to the node of the [standard search](#the-standard-search), for each of those same members.

The controller stages the first proposal that can be carried out and looks for a deadlock again. A member with
a pallet that has used up `max_resolutions` gets no proposal, and neither does one whose give-ups reached
`max_give_ups`. When no proposal can be carried out the deadlock is unresolved and the run fails; see
[Deadlocks and stuck waits](#deadlocks-and-stuck-waits).

So `max_give_ups` is not a bound on the reactions of a travel: it matters only after `max_resolutions`
reroutes and step-asides. A give-up does not reset that count, so the travel that starts again after one is
offered a give-up again at its next deadlock.

### WaitOnly

`WaitOnly()` keeps every blocked vehicle waiting without a review, resolves no deadlock and answers
`StayIdle()` to `make_way_target`. A deadlock fails the run; a wait behind an idle vehicle is reported stuck
and goes on.

### A policy of your own

Subclassing the standard policy is the shortest way to change one decision. A policy that offers `GiveUp`
must check `wait.give_ups` itself: nothing else refuses a give-up of a travel without a pallet.

```python
from simulatte.intralogistics import KeepWaiting, Reroute, StandardTrafficPolicy


class EagerReroute(StandardTrafficPolicy):
    """Look for a detour as soon as a wait starts, not after `reroute_after`."""

    def on_blocked(self, wait, view):
        if wait.reviews == 0 and wait.resolutions < self.max_resolutions:
            avoid = frozenset(resource for blocker in wait.blockers for resource in blocker.resources)
            return (Reroute(avoid, max_cost_ratio=self.max_detour), KeepWaiting(self.reroute_after))
        return super().on_blocked(wait, view)
```

This is an excerpt: pass it as `ReservationController(policy=EagerReroute())`.

## A controller of your own

A traffic controller implements the `TrafficController` protocol. One that enforces occupancy also:

- sets `controls_occupancy` to true, which turns on the [service-node rule](decisions-and-rules.md#the-service-node-rule);
- registers with the layout, `layout.register_resource_owner(controller, owner=..., graph=layout.graph(),
  binder=name)`, so that the layout knows which component holds the network's resources. `binder` is the name
  of a hook registered with `layout.on_bind(name, callback, reads=...)`; without the hook preparation raises
  `LayoutError`;
- calls `Coordinator.of(env).released(agv, resources)` whenever it frees floor that `agv` held; see
  [Rest](decisions-and-rules.md#rest).

The coordinator calls `controller.idle(agv)` for a vehicle that has come to rest with nothing to do.

## Make-way moves

An idle vehicle that blocks a waiting one is asked to move. The controller takes the policy's
`make_way_target`, or the node of the standard search, and asks the fleet's coordinator. The move is a
`Fleet.send` with the purpose `make_way`. A fleet without a coordinator refuses.

Nothing happens when:

- the vehicle cannot be moved: it has work in progress or a queued mission. A vehicle queued at a full
  station and one in the delay after a give-up may be moved;
- there is no target, the target is the vehicle's node, the router cannot reach it, or it is a parking node
  with no place left;
- the vehicle's previous make-way move ended at this instant on the node it started from;
- from the target the vehicle could not reach work already decided for it: the station of its charge, or the
  origin of the mission whose delay it stands out;
- the target, or the node the move would start from, is a node the vehicle already made way from in this
  **chain** of moves.

The last rule bounds a chain by the number of nodes. A chain ends when the vehicle starts a mission, or is
idle where it blocks no wait and may stay. `view.made_way_from(agv)` lists the chain's nodes.

A mission or a charge decided for a vehicle on a make-way move interrupts the move.

## The standard search

The standard search finds the node where an idle vehicle can rest or make way. Rest slots reach it as
`view.standard_target(agv)`.

It returns the nearest node, by router cost, that has a free place and passes these rules:

- it is not on the remaining route of a waiting vehicle, unless it would still have a free place for each of
  them;
- a parking area with a place available is preferred, the cheapest first;
- it is not a service node, nor the root of a dead-end branch, unless it is a parking node;
- no pending claim needs its place;
- it is not inside a zone or corridor that is closed to the vehicle now;
- its first claim is admissible now;
- it is not the node of a parking area with no place left;
- the last leg of the route to it needs no segment, zone or corridor that a pending claim names.

Ties are broken by node id. The search of a step aside is shorter: a free place, the routes of the waiting
vehicles and an admissible first claim.

When nothing qualifies for a make-way move, a service node or a root with room to spare is taken. When every
way out of the vehicle's node is blocked, the search answers `None` at once.

The router is asked once per candidate node, so the search's cost grows with the network. User code that the
search reaches, a `priority_fn` or a router of your own, must be pure: it is called for some candidates and
not for others.

## Deadlocks and stuck waits

**A deadlock** is a set of waiting vehicles none of which could proceed even if every vehicle outside the set
released everything. The controller looks for one each time a vehicle starts to wait.

- The policy's `on_deadlock` proposes reactions and the controller stages the first that succeeds.
- `traffic.deadlock` reports the members (`agvs`), the `victim` and the `action`: `reroute`, `step_aside`,
  `give_up` or `unresolved`.
- When the action is `unresolved`, the run fails with `RunFailure("deadlock")`. The diagnosis names the
  members, what each holds and what each still needs.

**A stuck wait** is a wait whose every blocker is idle or stalled, or is itself in a stuck wait. It is not a
deadlock: the detection ignores vehicles that are not waiting.

- The controller emits `traffic.wait_stuck` and logs a warning, once per wait.
- A stuck wait changes no mission and fails no run. It can still end if traffic changes.
- Under a policy that asks for no review, such as `WaitOnly`, the report can come later than the instant the
  wait became stuck; see [Known limits](known-limits.md#a-stuck-wait-reported-late).

## Rows of a staging area

Each row of a staging area takes one vehicle at a time. [Holders](holders.md#the-network-of-a-row) gives the
declaration; these are the rules that follow from it.

- **Waiting.** A vehicle that finds a row held waits on the node before the row's junction.
- **Junctions are service nodes.** No vehicle rests on one.
- **Routes.** A route that starts or ends inside a row is the router's route outside the rows joined to the
  row's own path. A vehicle leaves a row by the end it entered, whatever is nearer. Routers know nothing of
  rows.
- **No route within a row.** A vehicle that stands in a row has no route to another position of the same row:
  `view.route_cost` answers `inf` and a command is refused with `unreachable`. It must leave the row first.
- **Reactions.** A reroute and a step aside are not offered to a vehicle inside a row, and a step aside never
  lands on a junction of the row its travel enters.
- **Starting a mission.** A mission given to a moving vehicle does not start on a junction of the row it
  enters first; see [interrupted moves](fleet-and-missions.md#moves-that-a-mission-or-a-charge-interrupts).
- **A row held without a mission.** A vehicle that dropped off in a row holds its zone until it leaves. The
  round does not fail it when it has no way out, and the stock rest slots ask again for it when a way opens.
  A rest slot of your own must ask again too, or the row stays held.

## Events

| Event | Emitted when |
|---|---|
| `traffic.reserved` | a claim is granted: the vehicle and the resources |
| `traffic.released` | a vehicle's tail clears resources |
| `traffic.wait_started`, `traffic.wait_ended`, `traffic.wait_stuck` | see [Waits](#waits) |
| `traffic.deadlock` | a deadlock is found |
| `agv.routed` | a vehicle takes a route, with its nodes, cost and reason |

The reasons of `agv.routed` are `travel`, `blocked`, `deadlock`, `step_aside`, and the purposes of a move:
`rest`, `make_way` and `charging`. The traffic events exist only under `ReservationController`. The
[event catalogue](../../reference/events.md) has every field.

Segments, zones and corridors are entities of a recorded run; see
[Recorded state](recorded-state.md#traffic-resources).
