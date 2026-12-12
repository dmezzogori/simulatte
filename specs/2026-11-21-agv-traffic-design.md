# AGV traffic control, motion and routing

- **Status:** revision 3, approved by Davide on 2026-11-21 with the answers recorded in §20. Revision 2
  incorporated a builder check of revision 1 (§21). Nothing is implemented; approval is not verification
  evidence.
- **Baseline:** Simulatte 0.17.0, `main` at `ea1292c6c5c1d8f2abc18a20f610da107cc8863c`.
- **Branch:** `feature/agv-traffic`, from `main`. One pull request and one release for all three parts.
- **Supersedes:** decision D61 and [SP2 §7](2026-10-10-sp2-layout-design.md#7-traffic-semantics-approved-a1--d61)
  (node-only traffic, distance-only routing, no per-arc resources).
- **Amends:** [SP1 §5.2, §6.4, §6.5](2026-10-08-sp1-events-trace-design.md) (state schemas, event catalog, motion
  description) and [SP2 §6, §8.1, §10](2026-10-10-sp2-layout-design.md) (edge properties, schema version, traffic
  owner validation). The amendment paragraphs are appended to those documents by the last task of the routing
  plan.
- **Plans:** [control](../plans/2026-11-21-agv-traffic-a-control.md),
  [motion](../plans/2026-11-21-agv-traffic-b-motion.md),
  [routing and release](../plans/2026-11-21-agv-traffic-c-routing.md), executed in that order.
- **Decision ids:** `T1`–`T24` are recorded in §4 of this document only. There is no separate log; D61 gets a
  one-line note in [studio-decisions.md](studio-decisions.md) saying this design supersedes it.

## 1. Outcome and boundaries

### 1.1 Intent

Today the only congestion-aware traffic manager turns ordinary congestion into failed orders or permanent
gridlock, and the default manager has no vehicle interaction at all. Waiting, queueing and blocking between AGVs
therefore cannot be studied with Simulatte. This design replaces node reservation with claim-based control over
nodes, segments and zones, plans speed across nodes instead of per hop, and makes routing time-based and aware
of traffic. Route choice, traffic control and the reaction to a conflict become three separate, replaceable
parts.

Davide listed nine limitations of the current implementation and asked for all of them to be fixed, with higher
importance on 1, 5, 6, 7 and 8.

### 1.2 Goals

Each goal names the limitation it removes.

| # | Limitation today | Goal |
|---|---|---|
| 1 | Any shared future node between two paths is a conflict, with no notion of time; the outcome is a reroute or a failed order | Conflicts are settled in time: an AGV waits for the resources it needs and proceeds when they are free |
| 2 | Deadlock is inferred from a 30 s timeout and never resolved | Deadlock is detected exactly from the wait relation, at the moment it forms, and resolved by a replaceable policy |
| 3 | Idle AGVs keep their node forever; `ParkingArea.enter` is never called | Idle AGVs leave service nodes, make way when they block a claim, and parking capacity is real |
| 4 | A travel failure is terminal and not retried | Congestion never fails an order; only an unreachable destination does |
| 5 | Only nodes are resources; no segment or zone control, no vehicle length, no turning | Nodes, segments and zones are resources; vehicles have a length; turning costs time |
| 6 | Each hop is a stop-to-stop trapezoid; distance is the chord between node coordinates | Speed is carried through nodes; free-flow travel time does not depend on how a line is split into nodes; arcs can carry a length |
| 7 | Planners minimise distance and see traffic only through an `avoid` list | A router sees the network and the traffic state and minimises time; time-based and congestion-aware routers are built in |
| 8 | The reaction to a conflict is hard-coded in `FleetCoordinator._travel`, which probes the manager with `getattr` | `_travel` only executes; `Router`, `TrafficController` and `TrafficPolicy` are protocols with no private probing |
| 9 | An interrupted AGV snaps back to the node it left; waiting and partial hops cost no energy | An interrupt takes effect at the next node where the AGV can stop; energy follows distance covered, plus an optional idle power |

### 1.3 Non-goals

- AGVs waiting between nodes, and several AGVs accumulating on one arc. An AGV stops only at nodes. Following on
  a long arc is obtained by splitting it into blocks (§6.1, §12), which §9 makes free in travel time.
- Replanning speed in the middle of an arc when a claim is granted there (§9.3 states the resulting limit).
- Curved lane geometry in the layout package. `Arc.length` is the hook for it.
- A space-time (time-window) reservation planner. The router interface must allow one later (§10.1).
- Turn restrictions at junctions, lane width, two-dimensional footprints and swept-area collision checks.
- A proof of deadlock freedom on arbitrary graphs.
- A new `AGVState` for blocked AGVs. Blocked time is observable through events and a collector (§11.4).
- Occupancy-aware charger choice, changes to dispatch order, and fixes to `ReorderPointPolicy`.
- Drawing reservations, zones or routes in Studio. The trace carries them; Studio only has to keep working (§13).

### 1.4 Anti-goals

- A run that hangs silently, or that fails or drops an order because of traffic.
- A timeout used as a deadlock detector.
- Results that change with `PYTHONHASHSEED`, with the presence of observers, or with the order of set iteration.
- Free-flow travel times that depend on node discretisation.
- A coordinator that reaches into a controller, router or policy through attributes outside its protocol.

### 1.5 Constraints

- Python >= 3.11, CPython 3.11–3.15 and PyPy 3.11 lanes, no new runtime dependency, the existing 99% branch
  coverage gate, and the observer-invariance requirement (`tests/core/test_invariance.py`,
  `tests/intralogistics/test_invariance.py`).
- Every state change is a typed event behind `if env.wants(Cls)`, and replaying deltas reproduces live state at
  every event (SP1 §6). Event construction calls no user code.
- All APIs are unstable (repository `CLAUDE.md`). Old names are removed without aliases; the migration is
  documented (§14).
- Without a `Layout`, explicit `LayoutGraph` scripts keep working with the renamed arguments. Layout mode keeps
  the single-graph, single-resource-owner rule of SP2 §10.
- The default stays free traffic and shortest-distance routing. Travel times still change for every model,
  because of §9.

## 2. Evidence from the current code

| Existing implementation | Consequence |
|---|---|
| `traffic.py:200-213`: `check_path` compares future nodes of registered intents; `fleet.py:851-890` reroutes around the conflict or returns `MISSION_FAILED` | Removed. Waiting on resources replaces path checks (§7) |
| `fleet.py:1059-1116`: `_enter_with_timeout` waits `deadlock_timeout`, reroutes or backs off three times, then gives up; the AGV keeps its node while backing off | Removed. Detection uses the wait relation (§7.8); thresholds belong to the policy (§7.9) |
| `fleet.py:893`, `fleet.py:1111`: `getattr(manager, "deadlock_timeout")`, `getattr(manager, "priority")` | Removed. The protocol is complete (§7.1) |
| `fleet.py:897-969`: per hop, `math.hypot` distance, `travel_time`, `enter_node`, `timeout`, `leave_node`; both nodes are held for the whole hop | Replaced by the executor (§8) and the speed plan (§9); release follows the vehicle's tail (§6.6) |
| `fleet.py:974-979`, `events.py:161-170`: an interrupt mid-hop clears `motion`; the AGV stays at the node it left; no energy is charged | Replaced by stop requests (§8.3) |
| `fleet.py:609-612`, `650-655`: `MISSION_FAILED` sets `FAILED` with `travel_failed`; nothing re-queues | Only `NO_ROUTE` fails; traffic re-queues (§8.4) |
| `fleet.py:677-695`, `policies.py:118-122`: the default `StayInPlace` leaves the AGV on the delivery bay; `parking.py:37`: the coordinator never calls `enter`/`leave` | §7.10 |
| `speed.py:84-108`: `TrapezoidalProfile.travel_time` always starts and ends at rest | §9.1 adds `limits`; the plan spans arcs |
| `pathfinding.py:52`, `95`: edge weight is the chord length; `speed_limit` is ignored | §10 |
| `graph.py:25-30`: `Arc(source, target, bidirectional, speed_limit)`; no length, no lane count | §6.1 |
| `layout/network.py:633-645`: a `both` edge becomes two unrelated directed `Arc`s; every polyline vertex is a node; crossings become nodes | Segments are keyed by the unordered node pair (§6.3); no lane identity is needed at run time |
| `layout/layout.py:318-331`: `_validate_fleet` compares `type(manager)` with the two built-in classes | Validation by protocol (§12) |
| `layout/schema/layout-v1.schema.json`: `schema_version` is the constant `"1.0"`, `additionalProperties: false` everywhere; `studio/packages/trace/src/layout-schema.ts` carries a copy | New fields need schema 1.1 on both sides (§12) |
| `studio/packages/scene/src/motion.ts`: `trapezoidal` is validated by recomputing a rest-to-rest duration; `project.ts:122-141` interpolates on the straight line between the two node positions; entities without a position are drawn in an "unplaced" row | A new curve is needed for nonzero entry and exit speed; new entity kinds must be skipped (§11.3, §13) |
| `tests/intralogistics/test_builders.py:312-326` pins a digest for `build_simple_system`; `tests/fixtures/traces/generated/*.expected.json` are generated goldens | Re-pinned in parts A and B, with the reason in the PR (§17) |

Two scenarios were run on the baseline with `ResourceBasedTrafficManager` on the five-node T layout of
`examples/building_an_agv_system.py` (`STORE_OUT–C1–C2–LINE_IN`, `PARK` off `C1`). With two AGVs and three
simultaneous orders, two orders fail at t=0 with "No alternative path". With one AGV picking at `STORE_OUT` and a
second dispatched nine seconds later, both orders fail after about 300 s, both AGVs stay `IDLE` holding
`STORE_OUT` and `C1`, and a third order submitted 1,500 s later fails the same way. Both are acceptance
scenarios in §17; Appendix A gives their exact setup.

## 3. Approaches considered

1. **Patch the node manager.** Return a delay instead of a conflict and add cycle detection. Cheap, and it
   addresses limitations 1–4, but it leaves 5, 6, 7 and 8, which are the ones ranked highest.
2. **Claim-ahead control on a resource graph, with three protocols (chosen).** AGVs claim nodes, segments and
   zones ahead of them and wait at nodes when a claim is not granted. It mirrors block control in real AGV
   systems, produces waiting and queueing, stays event-driven and deterministic, and gives the motion and routing
   work a state to build on.
3. **Space-time reservation planning.** Every route is planned conflict-free in time. It solves 1 and 7
   together, but random pick, put, load and charging durations invalidate the planned windows continuously, so
   it needs a replanning layer on top, and parked vehicles need special handling. It remains possible later
   behind the `Router` and `TrafficView` interfaces.

Davide chose approach 2 on 2026-11-21.

## 4. Decisions

Author's calls unless marked. Each is justified in the section named.

- **T1.** An AGV stops only at nodes. Segments admit by direction and by length, but a leg is claimed together
  with its end node (§6.3, §7.2).
- **T2.** Both directions between two nodes share one segment. `Arc.passing` (default false) says whether
  opposite traffic may pass on it (§6.1).
- **T3.** Resources behind a vehicle are released when its tail clears them. `AGVType.length` and `min_gap`
  define the tail. `length` has no default and is required with `ReservationController` (Davide, §20); 0.0 is
  allowed and means a point vehicle (§6.6).
- **T4.** Dead-end branches are entered with one atomic claim from the node before the root to the stop inside.
  No zone is derived for them (§6.5, §7.2).
- **T5.** Single-lane two-way chains between junctions are derived as corridors with a same-direction token,
  claimed one leg early (§6.4, §7.2).
- **T6.** Authored zones are exclusive with a capacity. Corridors are derived only (§6.4).
- **T7.** Claims are all-or-nothing and granted in priority, then request order, with a fairness gate on
  resources that have a direction or a length budget (§7.4).
- **T8.** Granted claims are never revoked by the controller (§7.5).
- **T9.** Deadlock detection is the standard reduction over stopped, waiting AGVs; it has no false positives
  (§7.8).
- **T10.** The traffic policy is a collaborator of `ReservationController`, shared by all fleets that share the
  controller (§7.9).
- **T11.** An unresolvable deadlock is reported and left standing; it fails no order (§7.8, §8.4).
- **T12.** Service nodes (bays, charging nodes) are cleared after use when the controller controls occupancy
  (§7.10).
- **T13.** A parking slot is taken when the repositioning decision is made and released at departure (§7.10).
- **T14.** Kinematic limits are sampled when an AGV starts from rest and hold until it next stops (§9.2).
- **T15.** Speed is replanned at node events only (§9.3).
- **T16.** A new motion curve `piecewise` replaces the idea of extending `trapezoidal` (§11.3).
- **T17.** `Router` replaces `PathPlanner`; the default is `ShortestDistanceRouter`, so default decisions do not
  change (§10).
- **T18.** `DispatchStrategy.select` and `RepositioningContext` receive the router and the view (§10.4).
- **T19.** Layout schema 1.1 adds `passing`, `block_length` and `zones` (§12).
- **T20.** No container format change in the trace; new kinds and events use the catalog (§11.5).
- **T21.** Free traffic remains the default controller (approved by Davide).
- **T22.** Mid-arc replanning, curved lanes and a time-window router are out of this round (approved by Davide).
- **T23.** Traffic schedules no timer while the traffic state does not change, and resolutions and re-queues are
  bounded, so a run with a standing deadlock ends when its event queue drains (§7.9, §8.4).
- **T24.** An AGV with cargo on board never gives up a travel; without cargo, giving up re-queues the order a
  bounded number of times (§8.2).

## 5. Vocabulary

- **Leg:** the traversal of one arc `u → v`.
- **Segment:** the physical lane piece between two adjacent nodes, shared by both directions.
- **Zone:** a named set of nodes and segments with an exclusive capacity. **Corridor:** a derived chain with a
  same-direction rule.
- **Resource:** a node, a segment, a zone or a corridor.
- **Claim:** the set of resources an AGV needs for one or more consecutive legs, granted all at once.
- **Horizon:** the last node up to which an AGV holds granted claims.
- **Run:** the motion of an AGV from rest to its next rest.
- **Extent:** `AGVType.length + AGVType.min_gap`.
- **Disposition** of an AGV, as traffic sees it: `moving`, `waiting` (at rest with a pending claim), `serving`
  (loading, unloading, charging, turning), `idle`, `stranded`.

## 6. Traffic network

### 6.1 Graph additions

`Arc` gains two trailing fields, so positional construction is unchanged:

```python
@dataclass(frozen=True)
class Arc:
    source: Node
    target: Node
    bidirectional: bool = True
    speed_limit: float | None = None
    length: float | None = None  # None: the chord between the endpoints
    passing: bool = False  # opposite traffic may pass on this arc
```

`length` must be finite and not smaller than the chord (relative tolerance 1e-9); otherwise `ValueError`.
`LayoutGraph.length(source, target)` returns the effective length and raises `ValueError` when no arc exists.
`LayoutGraph.path_length(path)` sums it. `distance` and `path_distance` keep their chord meaning. Two arcs
between the same pair of nodes must agree on `length` and `passing`, or construction raises.

`LayoutGraph.subdivide(max_length)` returns a new graph in which every arc longer than `max_length` is replaced
by `ceil(length / max_length)` equal pieces, without the piece that float noise in the quotient would add (the
quotient is reduced by a relative 1e-9 before the ceiling, as the layout's `block_length` does). Original `Node`
instances are kept. New nodes lie at equal fractions
of the chord, are shared by both directions, and get deterministic ids derived from the two endpoint ids in
sorted order and the piece index. Pieces inherit `bidirectional`, `speed_limit` and `passing`, and split `length`
equally: each piece is the parent's `length` divided by the number of pieces. It is not available on a layout-frozen graph (§12 covers layouts).

### 6.2 Nodes

A node's capacity is the first of: an explicit capacity (layout node capacity, or the controller's
`capacities` mapping); the sum of the capacities of the facilities on the node (`ParkingArea` capacity,
`ChargingStation` slot count); the controller's `node_capacity` (default 1). If an explicit capacity is smaller
than the facility sum, the controller logs a warning at activation.

### 6.3 Segments

There is one segment per unordered pair of adjacent nodes. Its directions are the traversals the graph allows.
Its length is the arc length. Its entity id is the two node ids in sorted order joined by `~`.

A segment is claimed with a direction. T1: although a segment may admit several vehicles (§7.3), a leg's claim
always contains the end node as well, so a second vehicle can be on the same segment only when the end node has
capacity for it.

### 6.4 Zones and corridors

`Zone(id, members, capacity=1, hold_back=False)` is authored. `members` are nodes and node pairs (segments). At
most `capacity` AGVs hold the zone. An AGV holds a zone while it holds any member. With `hold_back`, the zone is
also claimed one leg early (§7.2).

Corridors are derived at finalization (§7.7) when `derive_corridors` is true (the default). A corridor is a
maximal chain of at least two segments such that:

- every segment is traversable in both directions and has `passing == False`;
- every interior node has exactly two neighbours in the whole graph, ignoring direction, and capacity 1;
- both end nodes (the **ports**) are places where vehicles can pass each other: three or more neighbours, or
  capacity above 1.

Its members are its segments and interior nodes; the ports are not members. A chain that leaves a port and returns
to the same port is a corridor too, with that port at both ends. A corridor has two orientations, `forward` from the
port with the smaller id (for a chain back to its own port, the direction whose first interior node has the smaller
id). Its id is deterministic from its member ids. Chains that end in a
leaf are dead-end branches (§6.5), not corridors. A cycle with no port is not derived; the controller logs it
once at activation.

### 6.5 Dead-end branches

A dead-end branch is found from every node with exactly one neighbour (a leaf), whatever its capacity: walk
away from the leaf through nodes with exactly two neighbours and capacity 1 until the first node with three or
more neighbours or capacity above 1, the **root**. A leaf with capacity above 1 ends a walk as a root too. The
branch is the starting leaf, the walked nodes and the segments between them and to the root. The root is not a
member. If the walk reaches a leaf of capacity 1, the component is a plain line with no passing place and has no
branch. On a line whose two end leaves both have capacity above 1, each interior node belongs to two branches,
one per direction; a leg enters the branch in which it moves away from the root. A leaf is never a corridor
port. Branches carry no resource of their own; they
only shape claims (§7.2). `hold_back_dead_ends` (default true) turns the rule off.

### 6.6 Vehicle extent and release

`AGVType` gains `length: float | None = None` and `min_gap: float = 0.0`. A fleet whose AGVs have a type without
a length cannot register with `ReservationController`: `register_fleet` raises `ValueError` naming the type.
`FreeFlowController` does not need it. The extent is `length + min_gap`. The executor keeps an odometer per
travel and a trail of held resources with the odometer value at which the tail clears each:

- a node, when the front is one extent past it;
- a segment, when the front is one extent past its far node.

A resource is released when the odometer reaches its clear point. If the AGV stops first, it stays held. With
extent 0 a node is released at the instant the AGV leaves it and a segment at the instant the AGV reaches its
far node. A zone or corridor is released by the controller when the AGV holds none of its members and has no
pending entry (§7.5).

A node of capacity above 1 is a place with room for whole vehicles (a bay with several slots, a charger, a
parking area, a passing place): when an AGV comes to rest on one, every entry of its trail clears, and the
executor releases them with the resources that clear on arrival. Without this rule two vehicles with a positive
extent that rest on such a node each keep the segment they arrived on in its arrival direction, and neither can
leave back over it. An AGV that passes such a node without stopping keeps its ordinary clear points.

The trail follows the path travelled: the body is taken to be the last extent of that path. The model does not
track a rigid body through a reversal, so what a reversing vehicle longer than its last arcs would sweep or
overhang is not held.

A segment has one entry in the trail, with one clear point and one direction. When the AGV starts a leg over a
segment that its trail still holds from the other direction (it reverses while its body is on it), the entry is
replaced: from that instant the body on the segment is taken in the new direction, and its clear point is the one
of the new leg. A segment that was claimed again before that leg starts (§7.2) keeps its old clear point until
then, and the executor tells the controller, with `cleared` (§7.1), when the body as it arrived no longer lies on
it: when the odometer reaches the old clear point, when the leg over the segment starts, or when the AGV comes to
rest on a node of capacity above 1.

The time at which the odometer reaches a value inside the current arc is exact for kinematic profiles (§9.1).
For other profiles, a clear point at the arc start is released at departure and every other clear point is
released, or reported with `cleared`, at the next arrival.

## 7. Claims and the controller

### 7.1 Protocol

```python
class TrafficController(Protocol):
    controls_occupancy: bool
    view: TrafficView

    def register_fleet(self, fleet: FleetCoordinator) -> None: ...
    def place(self, agv: AGV, node: Node) -> None: ...
    def next_claim(self, agv: AGV, route: Sequence[Node], index: int) -> Claim: ...
    def request(self, agv: AGV, claim: Claim, hooks: WaitHooks) -> ClaimRequest: ...
    def stopped(self, request: ClaimRequest) -> None: ...
    def idle(self, agv: AGV) -> None: ...
    def withdraw(self, request: ClaimRequest) -> None: ...
    def release(self, agv: AGV, resources: Collection[Resource]) -> None: ...
    def retain(self, agv: AGV, resources: Collection[Resource]) -> None: ...
    def cleared(self, agv: AGV, resources: Collection[Resource]) -> None: ...
```

- `place` records the initial position at activation. It raises `RuntimeError` when the node, or a zone that
  contains it, is not admissible. An AGV placed inside a corridor holds it without an orientation.
- `next_claim` returns the claim that starts at leg `index` of `route`: its resources and the number of legs it
  covers (`Claim.legs >= 1`).
- `request` returns a `ClaimRequest` whose `event` succeeds with `Granted`, or with a directive that the
  controller has already staged through `hooks` (§7.9). An AGV has at most one pending request.
- `stopped` tells the controller that the AGV is now at rest and waiting on the request. The wait, its events,
  deadlock detection and policy calls start here. The executor calls it at once when a request made at rest is
  not granted immediately.
- `idle` tells the controller that the AGV has just come to rest without a travel where it stands, or that it
  cannot move: it became `IDLE` or `STRANDED`, or its run stalled (§9.1). The coordinator calls it on every
  transition to `IDLE` and to `STRANDED`, and the executor when a run stalls. `ReservationController` uses it for
  the waits the AGV blocks (§7.10): only an idle AGV is asked to make way. `FreeFlowController` does nothing.
- `withdraw` cancels a pending request. When the AGV is a member of a deadlocked set left unresolved (§7.8),
  `ReservationController` forgets the set and, after the scan the withdrawal allows, looks at the waits left
  again: detection may call `on_deadlock` and stage reactions of other travels, and a former member in no deadlock
  may get `on_blocked` (§7.8, §7.9). The executor withdraws before it settles, so the policy and the standard
  search see the withdrawing AGV in its travel's state, with what it held while waiting; detection ignores its
  holdings, since it no longer waits. `release` frees specific resources. `retain` frees everything the AGV holds
  except the given resources.
- `cleared` tells the controller that the body of the AGV, as it arrived, no longer lies on resources it still
  holds: segments it claimed again while its body lay on them (§6.6). Nothing is released. The executor cannot
  tell which of them have the both-directions state (§7.2), so the call may name segments without it (a segment
  with `passing`, or a single-lane segment that the claim names in the direction in which it is already held,
  which begins no state): `ReservationController` ends the state of those that have it, and `FreeFlowController`
  does nothing. Within an instant the call comes after `agv.move_started` when the leg
  over the segment starts, and after the releases at a clear point or at an arrival. The executor makes it only
  for a controller that controls occupancy, and such a controller must have it.
- `WaitHooks` carries what the controller and the policy may ask of the waiting travel: `route` (remaining
  nodes), `loaded`, `resolutions` (the reactions staged for the AGV since it last arrived at the goal it travels to,
  §7.9), and the callables `try_reroute(avoid, max_cost_ratio)`,
  `try_step_aside(target)` and `give_up()`, each returning whether the action was staged.

Nothing else on a controller is read by the coordinator.

### 7.2 Building a claim

For the leg `u → v` of a route, the base claim is the segment `{u, v}` in that direction, the node `v`, and
every zone or corridor that contains the segment or `v`. Resources the AGV already holds are left out. Three
rules extend it:

- **Dead ends (T4).** If the leg enters a dead-end branch, or the leg's end node is the root of a branch that the
  next leg enters, the claim also covers every following leg down to the route's final node. A route that enters
  a branch ends inside it, because routers return simple paths. When the route starts at the root or inside the
  branch and goes deeper, the claim covers all remaining legs. Legs that leave a branch are claimed one at a
  time.
- **Corridors (T5).** If the next leg enters a corridor from one of its ports, the claim for the leg into that
  port also contains the corridor with the orientation of travel. When the route starts at the port, the first
  leg carries it. A leg inside a corridor that the AGV already holds with a different orientation, or with none,
  contains the corridor with the leg's orientation. Likewise a leg over a segment the AGV still holds in the
  other direction (it reverses while its body is on the segment) contains the segment with the new direction.
  These are the two cases in which a held resource is claimed again; a grant then changes the recorded
  direction.
- **Zones with `hold_back`.** The claim for the leg before the first leg that takes a member also contains the
  zone.

The purpose of all three is the same: an AGV that cannot get in must wait where it does not block the way out.

**Both directions.** A single-lane segment that is claimed again in a new direction is, from that grant, held in
both directions by its holder: the recorded direction is the new one, and for every other claimant the holder also
counts in the direction in which its body, as it arrived, lies on the segment, so that no other claimant is
admissible on it (§7.3). It makes no difference whether the holder is at rest or moving, nor whether the segment
is its next leg or lies farther along the route. The state ends at the first of:

- the holder starts its own leg over the segment;
- its odometer reaches the clear point the segment had in the trail when it was claimed again (§6.6), on whichever
  arc that happens; for a profile without kinematic limits, at the arrival that ends that arc, as for any clear
  point inside an arc;
- the holder comes to rest on a node of capacity above 1, where its whole trail clears (§6.6);
- the holder releases the segment (§7.5).

The first three release nothing: the segment stays held in the new direction, and the executor reports them with
`cleared` (§7.1). A `retain` that keeps the segment keeps the state: a travel that ends before the vehicle is back
on the segment leaves it held in the new direction with the body as it arrived, for as long as the vehicle rests
there. The segment is then a trail entry again with its old clear point: a later travel that reaches that point
releases it, a rest on a node of capacity above 1 releases it with the rest of the trail, and a later travel
whose granted claim names it again, in either direction, ends the state by its own leg, at the old clear point
or at a rest on a node of capacity above 1, as above. A holder in the state that is granted the segment again in the direction its body lies in stays in the
state until one of those ends: the record then equals the body, and the state keeps a follower out for longer
than the body requires, never for less. Without this state the record shows one direction while the body lies in the other, and a second vehicle
is admitted head-on into the lane the body still occupies. The state is kept by the controller's ledger, which
answers for it (`HoldingsLedger`); the `segment` entity lists the holder in the new direction only (§11.1), and no
event marks the beginning or the end of the state, as none marks a waived gate (§7.8). A corridor's orientation
has no such state: the corridor test of §7.3 already refuses an opposite entrant while the holder is inside, and
what is exposed in a corridor or a dead-end branch is the segment next to a node of capacity above 1, which this
rule covers. A segment with `passing` has no such state either.

### 7.3 Admission

A resource is admissible for claimant `a` given the other holders `H` (the claimant's own holdings never block
it):

- node: `len(H) < capacity`;
- segment, direction `d`, single lane: no other holder is in the both-directions state (§7.2), every holder has
  direction `d`, and `H` is empty or the extents of `H` plus `a`'s extent do not exceed the length. With
  `passing`, the same test over the holders with direction `d` only, and no both-directions state;
- zone: `len(H) < capacity`;
- corridor, orientation `o`: no other holder has the opposite orientation. Holders without an orientation do
  not count. The same test applies to an AGV that already holds the corridor and sets or reverses its own
  orientation. An AGV keeps its orientation while it stays inside, including when it becomes idle there.

A claim is admissible when all its resources are.

A holder in the both-directions state blocks every claim it makes inadmissible as any holder does: for the
fairness gate (§7.4), for deadlock detection among the members (§7.8), for the blockers of a wait, the stuck rule
and make-way (§7.9, §7.10), and for `TrafficView.blockers` (§10.1).

### 7.4 Queueing and grants

Pending claims are ordered by priority (higher first, from the controller's `priority_fn(agv)`, default 0) and
then by a request counter. After every request, release, withdrawal or waiver, and after the end of a
both-directions state that blocked a pending claim (§7.2), the controller scans the queue in order and grants
every claim that is admissible and not gated.

**Fairness gate (T7).** A claim is gated on a segment or corridor `r` when an earlier, non-yielding pending claim
names `r`, is inadmissible on `r`, and each of its other resources is either admissible or blocked only by AGVs
that hold `r`. The gate stops a stream in one direction from starving a waiter in the other: the stream's
vehicles leave through the waiter's port and hold it on their last leg, which must not reopen the gate; for that
reason a vehicle keeps the corridor until it releases the port it left through (§7.5). A claim is never gated on
a resource its own AGV already holds. Gates never cause a reported deadlock; §7.8 waives the ones that would.

A grant records the holdings, emits one `traffic.reserved` (§11.2) and succeeds the request's event.

### 7.5 Release

Releases come from the executor (`release` at clear points, `retain` when a travel ends or its route changes).
The controller releases a zone or corridor itself when the AGV's last member is released, with three
exceptions. A zone or corridor held ahead of entry under a hold-back rule stays; `retain` drops those. A zone or
corridor named by the AGV's pending claim stays, because the pending claim was built on holding it; for the same
reason the resources of a pending claim that the AGV already holds are determined when the claim is granted, not
when it is requested. A corridor that the AGV left onto one of its ports stays for as long as the AGV holds that
port, and is released in the same event as the port. A port of capacity above 1 is often a parking or
charging node where the vehicle that left comes to rest; a record kept for as long as it stays would hold the
corridor oriented and block every opposite entrant. So on such a port the record lasts while the vehicle passes
or waits there for its next claim, and is dropped, with the corridor if the AGV holds none of its members, when
its travel ends on the port (the `retain` of a travel that ends or changes route at rest there). Only a `release` at a clear point counts as leaving: when
`retain` drops the last members (a travel that ends before entering), the corridor goes with them. The executor
therefore releases what clears on arrival before it calls `retain` at the end of a travel. T8: the controller never takes a granted resource
back. Every release emits one `traffic.released` and triggers a scan.

### 7.6 `FreeFlowController`

`controls_occupancy` is false. `next_claim` returns an empty claim that covers the rest of the route. `request`
returns an already granted request. It creates no entities and emits no events. It is the default. It serves
one graph, the one its view exposes to routers: registering a fleet on a different graph raises `ValueError`.
Fleets on different graphs each take their own controller, as they do by default.

### 7.7 `ReservationController`

```python
ReservationController(
    *, env, graph,                      # LayoutGraph or GraphRef
    node_capacity=1, capacities=None,   # Mapping[Node, int]
    zones=(), derive_corridors=True, hold_back_dead_ends=True,
    policy=None,                        # default StandardTrafficPolicy()
    priority_fn=None,
)
```

Fleets register in their constructor. The network (capacities, segments, zones, corridors, branches) is finalized
by an activation initializer that the controller registers at construction, so it runs before any fleet places
its AGVs. Registering a fleet after finalization raises. Finalization attaches one `segment` entity per segment
and one `zone` entity per zone and corridor, in id order. Node bindings are still created by the coordinator. A
node without a binding records no reservation and emits none, as today.

### 7.8 Deadlock detection

Let `W` be the AGVs that are at rest with a pending claim. Detection runs when an AGV joins `W`, and when a
member of a set left unresolved leaves `W` by withdrawal (§7.1) or by a reaction staged by `on_blocked` (§7.9):

1. `S = W`.
2. Remove from `S` any AGV whose claim would be admissible if only the holdings of the other members of `S`
   existed. Gates are ignored.
3. Repeat until nothing is removed. The remainder `D` is deadlocked.

Holdings of AGVs outside `W` are ignored, so `D` is never a false positive: its members cannot proceed even if
everyone else releases everything. A real deadlock is found when its last member stops.

The reduction then runs a second time with gates applied, among the claims of `S`. Every gating claim that
belongs to that larger remainder is marked yielding, which removes its gate until it is granted, and the queue
is rescanned. This produces no policy call and no event. Only `D`, computed without gates, goes to the policy.

When `D` is not empty the controller asks the policy for attempts (§7.9) and stages the first that succeeds,
then emits `traffic.deadlock` with the members, the victim and the action. Removing one member does not always
break the deadlock (the victim may have been waiting behind a cycle it is not part of), so after the staged
attempt and the rescan the reduction runs again, and the resolution repeats for the new `D`, with one
`traffic.deadlock` per victim, until `D` is empty or no attempt succeeds. Each round removes one member from
`W`, so the rounds are bounded by its size. If no attempt succeeds it emits `traffic.deadlock` with action
`unresolved` and logs an error, once per set while it stands, and the members keep waiting (T11). Any later
release rescans as usual.

The controller remembers each set it reported unresolved until the wait of any of its members ends. A member whose
wait opened into such a set gets no `on_blocked` call and no review while the set stands, unless a blocker of its
wait strands (§7.10), which reviews it; that review starts the wait's ordinary review cycle. When the wait of a
member ends by withdrawal or by a reaction staged by `on_blocked`, the sets that hold it are forgotten and
detection runs again among the waits left, after the scan; when they hold no deadlock, `on_deadlock` is not called.
Then, after that detection and after the detection of every stop (a resolution can stage a reaction of a member of
a remembered set, which forgets it), each wait that opened into a set left unresolved, is still open, is held by no
remembered set and has had no review gets what a wait gets at its stop outside a deadlock: the `on_blocked` call
and, when it keeps waiting with a delay, its first review (§7.9). These waits are taken in the order they opened,
and at a stop before the stopping wait's own call. A member that was already waiting when its set formed keeps its
own reviews. A grant cannot end a member's wait while its set stands, since its claim is blocked by holdings of
waiting members, which do not change while they wait.

The AGV whose stop started the detection gets its `on_blocked` call (§7.9) when its wait is
still open and it is not a member of a set left unresolved.

### 7.9 Policy

```python
class TrafficPolicy(Protocol):
    def on_blocked(self, wait: Wait, view: TrafficView) -> Sequence[Reaction]: ...
    def on_deadlock(self, waits: Sequence[Wait], view: TrafficView) -> Sequence[tuple[AGV, Reaction]]: ...
    def make_way_target(self, blocker: AGV, wait: Wait, view: TrafficView) -> Node | None: ...
```

`Wait` holds the AGV, its claim, the start time, the blockers (each with its disposition and the resources it
blocks), the number of reviews, the priority read when the request was made, and the values the `WaitHooks`
callables `route`, `loaded` and `resolutions` return at the instant (not the hooks themselves). `loaded` means cargo on board
(`agv.current_load`), not the `loaded` argument of the travel: a charging diversion travels unloaded in name
while carrying cargo. `resolutions` counts the reactions staged for the AGV since it last arrived at the goal it
is travelling to. Reactions are frozen values:

- `KeepWaiting(review_after=None)`: always succeeds; with a delay, `on_blocked` is called again after it, subject
  to the rule on reviews below;
- `Reroute(avoid, max_cost_ratio=None)`: succeeds when the fleet's router finds a route that avoids the given
  resources, whose first claim is admissible now, and, when a ratio is given, whose cost is at most that ratio
  times the cost of the router's route to the goal without `avoid`. An AGV that stands on its goal when asked (it can be there in
  the middle of a step-aside excursion that passes through it) has arrived: the reroute succeeds with the
  one-node route and the travel ends with `ARRIVED`;
- `StepAside(target=None)`: succeeds when the target, or the node found by the standard search below, can be
  reached with a first claim that is admissible now;
- `GiveUp()`: succeeds when the travel's `give_up()` hook accepts (§8.2); the travel then ends with `GAVE_UP`.

The controller tries the returned reactions in order. `on_blocked` is called when a wait starts outside a
deadlock left unresolved, at each review, and, for a wait that opened into such a deadlock, at the instant no
remembered set holds it any longer (§7.8). The policy never moves anything itself.

**Reviews (T23).** The first review of a wait is scheduled `review_after` after the wait opens, or, for a
wait that opened into a deadlocked set left unresolved, `review_after` after the instant no remembered set holds it
any longer (§7.8). The change count that decides whether a review is followed by another is taken at the opening,
or, for such a wait, at the instant the wait is looked at, after the detection and after the calls for the waits
that opened before it. After a review,
the next is due `review_after` later if a grant or release happened anywhere since the previous review;
otherwise no timer is scheduled: the wait sleeps until the next grant or release and the delay starts then. The
end of a both-directions state that blocked a pending claim (§7.2) counts here as a release does, for the next
review and for the sleep: it frees a claimant without releasing anything; an end that blocked no pending claim
counts for nothing. A
blocker that strands also ends the sleep: the wait is reviewed at that instant (§7.10), since a stranding may release
nothing. The
grant or release that wakes a sleeping wait is consumed by the wake-up: the review it schedules is followed by
another only if something changed after the wake-up, so one change gives one review. A network in which nothing
moves therefore schedules at most one review per wait. A wait that ends takes its review timer with it: the
timer is removed from the event queue (`Environment.unschedule`), so it neither fires nor advances the clock.

**Stuck waits.** When a review ends in `KeepWaiting`, or a wait with no review left is checked (below), and
every blocker of the wait is idle, stranded or stalled, or is itself waiting in a wait that is stuck by the same rule (a cycle of such waits counts), the controller
emits `traffic.wait_stuck` and logs a warning, once per wait. It is a report, not a deadlock: deadlock detection
(§7.8) ignores the holdings of AGVs that are not waiting, so two waiting vehicles that block each other only
because a resting one holds a slot between them are not a deadlock, and without this rule nothing would report
them.

**Waits with no review left.** The stuck condition is also evaluated without a review, with the blockers
recomputed, for every open wait that carries no report, has no review scheduled and is no member of a deadlocked
set left unresolved (§7.8), at the end of each call of `stopped`, `withdraw` and `idle` and after each review on
its timer. Those are the entries at which a wait can become stuck without a grant or a release: a wait opens, a
pending claim ends without a grant (a withdrawal, or a reaction staged inside any of those calls), detection
waives a gate (§7.8: inside a stop, or where the end of a member's wait runs detection again), an AGV comes to rest or stalls (§7.10). A request that pends needs none: it
only adds a blocker that is not at rest. Nor does the end of a both-directions state (§7.2): one that changes a
claimant's blockers counts as a release and wakes the sleeping waits. A wait that a scheduled review will reach
(a wait ahead of it, through waiting blockers whose waits carry no report and are no member of such a set, has a
review scheduled) is left to that review. This is not a review: `on_blocked` is not called, no review is counted,
no timer is scheduled and nothing moves. A wait with no blocker is not stuck, and neither is a wait that reaches
one: it is never reported. Without this rule a wait that becomes stuck while it sleeps is never reported: a
sleeping wait is woken only by a grant or a release, and a wait can become stuck by an event that is neither (a
blocker of a wait ahead of it, already reported, comes to rest; a gate is waived; a gating claim is withdrawn; a
blocker stalls). The waits of a policy that asks for no review (`KeepWaiting()` with no delay) are checked in the
same way, with one limit: such a wait has no review for a grant or a release to wake, so when it becomes stuck
through a grant, a release or the end of a both-directions state, it is reported at the next of those entries (the
next stop, withdrawal or rest of any AGV), not at that instant. A run cut by `until` in between ends without the
report, and so does a run in which no such entry follows: at natural quiescence that needs every vehicle still
moving at that instant to end serving for ever (a pick waiting for stock), since every other way of coming to rest
is one of those entries.

**Standard search.** From a node, search outwards by router cost over legs, the first claim admissible now, for
the cheapest node that has free capacity and does not lie ahead on the remaining route of an AGV in the waits
concerned, unless the node would still have a free slot for each of them after the move. Ties break by node id.
The order in which the candidates are examined is not specified; the result is: the router is asked once for each
node that passes the checks that need no route, and the node returned is the one of least key (rank, cost, node id)
among those whose route passes the rest of the rules, whichever order the checks are made in (the rank is 0 for the
node of a parking area with a free slot when the AGV will be idle on arrival, as the next sentence says, and 1
otherwise). When every routed candidate's cost orders (a `float` other than NaN, or an `int`), the checks that read
the controller and the fleet run for the candidates up to the first that passes, not for every candidate; otherwise
they run for every candidate, in node order (amended 2026-11-29, see the route search amendment at the end).
For an AGV that will be idle on arrival (§7.10), the node of the cheapest parking area with a free slot is taken
first; failing that, the node must not be a service node. For such an AGV a node that any pending claim names is
not taken either, unless it would still have a free slot for each of those claims after the move: an idle AGV
moved out of one wait's way must not land in another's, or two waits could send it back and forth without end.
The search asks the router with the purpose and the load weight of the move it is for, so that the search and
the move agree. Three more rules apply to an AGV that will be idle on arrival. The root of a dead-end
branch (§6.5) is not taken unless it is the node of a parking area: an idle AGV on the root stops every vehicle
that must hold back for the branch, and the node where they hold back is often its only way out. Members of a
branch stay valid targets, since on a layout made of dead ends a leaf is the natural place to rest. A
candidate is not taken when a segment, zone or corridor of the last leg of its route is named by a pending
claim, nor when a zone or corridor of that leg is inadmissible for the AGV now: a node inside a full zone is no free
rest, though its own capacity has room, and the AGV would stop short of it and block the way. And a node the AGV has already made way from in the current chain of make-way moves is not taken
(§7.10). A make-way move has one fallback: when no node satisfies these rules, a service node or a root is taken
if its capacity is above 1 and it would still have a free slot, after the move, for each AGV in the waits
concerned and for each pending claim that names it. For this fallback the segment of the last leg may be
named by a pending claim (zones and corridors still may not): the AGV comes to rest on a node of capacity above
1, where its trail clears (§6.6), so it does not keep that segment. On a line whose only passing place is a charging node with
two slots, this is where an idle AGV in a bay steps out so that the next one can come in.

`StandardTrafficPolicy(*, reroute_after=30.0, max_detour=1.5, max_resolutions=8)` (keyword-only):

- `on_blocked`: with a stranded blocker, `Reroute(avoid=its resources)` then `KeepWaiting(reroute_after)`. On the
  first call otherwise, `KeepWaiting(reroute_after)`. At a review, `Reroute(avoid=blocked resources,
  max_cost_ratio=max_detour)` then `KeepWaiting(reroute_after)`. A `Reroute` is offered only while the wait's
  `resolutions` is below `max_resolutions`; after that the answer is `KeepWaiting(reroute_after)` alone, so a
  travel between standing blockers is not rerouted back and forth without end.
- `on_deadlock`: order the members by priority (lowest first), unloaded before loaded, latest wait first, id.
  First, `GiveUp` for each unloaded member whose `resolutions` reached `max_resolutions`. Then, for the members
  below that bound, `Reroute(avoid=the resources its claim is blocked on)` in order, then `StepAside()` in
  order.
- `make_way_target`: `None`, which selects the standard search.

A member at the bound is no longer moved by the standard policy. If nobody else can act, the deadlock is
reported as unresolved and stands (§7.8). This bounds the work a tight layout can cause.

### 7.10 Idle AGVs, service nodes, parking

- **Make way.** When a wait starts or is reviewed, or when an AGV becomes `IDLE`, each idle blocker of a wait is
  asked to move: the controller takes `make_way_target`, or the standard search, and calls
  `blocker.fleet.make_way(blocker, target, concerned=...)` with the AGVs of the waits it makes way for. The coordinator runs it as a short travel (`TRAVELING_EMPTY`, then
  `IDLE`, then the pending-queue check and the `on_agv_idle` hooks). One make-way move per AGV at a time. If no
  target exists the blocker stays and the waiter's `on_blocked` reviews continue. The idle case comes through
  `idle(agv)` (§7.1): the controller asks the AGV to make way once, for the waits it blocks taken in request
  order, and when the AGV does not move it checks those waits for the stuck condition (§7.9) at once, since a
  sleeping wait has no review left to report it. A stalled AGV (§7.1) is not asked to make way: the waits it blocks
  are checked for the stuck condition at once. `make_way` refuses a target the fleet's router cannot
  reach, and an AGV whose make-way move ended on the node it started from is not asked again at the same
  instant, so a move that fails at once cannot repeat without time passing. An AGV does not make way to a node
  it has already made way from in the same chain of moves, which bounds a chain by the number of nodes. The
  chain ends, and the memory is cleared, when the AGV starts a mission or becomes idle on a node where it blocks
  no wait. Nor does it start a make-way move from a node it already made way from in the chain: a move that is cut
  short before it leaves (a deadlock resolved by giving up, which a travel without an order always accepts)
  would otherwise be started again at every review, each attempt being itself the traffic change that keeps
  the reviews coming. A make-way move that charged on its way and ended elsewhere than its target first goes once
  through the decision of T12 (not while an order is pending), and the nodes it made way from stay remembered
  until the chain ends.
- **Service nodes (T12).** A service node is a bay of one of the fleet's warehouses or the node of one of its
  charging stations. `FleetCoordinator(clear_service_nodes=True)`: when the controller controls occupancy, an AGV
  that would become idle on a service node, and for which the repositioning policy returned no target, first
  travels to the standard-search target. If there is none it stays. An AGV does not clear while the pending
  queue holds an order: it becomes `IDLE` where it stands and the pending-queue check runs. An AGV whose
  repositioning, clearance or make-way move charged on its way and ended elsewhere than its target does not resume
  that move. Where it stands after the charge, if the pending queue is empty, it goes once through the decision of
  an AGV that ends a mission there (the battery check; the repositioning policy; then this clearance). If the queue
  holds an order it becomes `IDLE` there and the pending-queue check runs, also when that order is not given to
  it. A trip of that decision that charges on its way again is followed by no further decision: the AGV becomes
  `IDLE` where it charged. Without this an AGV that charged on its way to rest stayed on the charger's node,
  outside the rules for idle AGVs.
- **Parking (T13).** When the target of a repositioning, a service-node clearance or a make-way move is the node
  of a parking area with a free slot, the coordinator calls `area.enter(agv)` at the decision, which is granted
  at once, and `area.leave(agv)` when the AGV next departs from that node or when the travel does not arrive. A
  travel that turns to charge on the way does not arrive: its slot is given back at the turn, also when the charge
  never starts (the AGV strands on the way to the charger) and when the charger is on the node where the AGV
  stands, unless the charger is on the area's own node, where the AGV keeps the slot (it is given back if the AGV
  does not get there) and, after the charge, rests parked; elsewhere a parking node that the decision of T12
  names after the charge takes a slot at that decision. A full area is not a valid target. This applies with both controllers. AGVs placed on a parking node at
  activation take no slot.
- **Stranded and serving blockers** are left to `on_blocked`. When an AGV strands, the coordinator calls `idle(agv)`
  (§7.1) and each open wait the AGV blocks gets one review at that instant, as after a release: the policy can reroute
  around the stranded blocker, and a wait that keeps waiting is reported stuck by the rule of §7.9. A stranded AGV is
  not asked to make way, a review timer the wait had is dropped, the review schedules a new one only by the usual rule
  (T23), and nothing else is scheduled. Charging and stranding themselves do not change (§8.4).

Assigning `AGV.current_node` directly after activation still bypasses traffic, as today.

## 8. Travel execution

### 8.1 The executor

`FleetCoordinator._travel` becomes `intralogistics/travel.py`. For `travel(agv, goal, loaded)`:

1. If the AGV is at the goal, return `ARRIVED`. Ask the router for a route; with none, return `NO_ROUTE`. Emit
   `agv.routed`.
2. **Claim.** While there is no pending request, the route has legs beyond the horizon, and the horizon is
   nearer than the end of the next arc plus the look-ahead (§9.3): take `next_claim` and `request` it. A grant
   extends the horizon by `claim.legs` and repeats this step. Grants that arrive while the AGV is moving run this
   step from the request's callback, without waking the travel process.
3. **Wait.** If the AGV is at the horizon with a pending request, it is at rest (§9.2). Call `stopped`, then wait
   for the request's event. `Granted` returns to step 2. A directive replaces the route (reroute, step aside) or
   ends the travel (`GAVE_UP`); after a step-aside move the AGV routes to the goal again.
4. **Plan.** Plan the speeds from the current node to the horizon (§9.2), after applying stop requests (§8.3)
   and the energy horizon (§9.5). If the AGV is at rest and cannot enter the next arc for lack of energy, run the
   existing charging-or-stranded branch.
5. **Turn.** At rest with a heading change and a positive `turn_time`, wait that long.
6. **Traverse** the next arc: set `agv.motion`, emit `agv.move_started`, wait to each clear point and `release`
   there, wait to the end of the arc.
7. **Arrive:** deplete the battery, relocate the AGV, emit `agv.move_ended`, advance. At the goal the speed is
   0: `retain` the resources the body overlaps and return `ARRIVED`. Otherwise return to step 2.

Whenever a travel ends or its route changes, the executor withdraws any pending request and calls `retain` with
the resources the body overlaps. With `FreeFlowController` the whole route is one horizon and the plan is
computed once per travel.

### 8.2 Outcomes

| Outcome | Cause | Mission |
|---|---|---|
| `ARRIVED` | at the goal | continues |
| `RETRY_FROM_CURRENT_POSITION` | battery critical on arrival at a node other than the goal, or a charging diversion ended | as today |
| `BATTERY_STRANDED` | no energy for the next arc and no reachable charger | as today |
| `NO_ROUTE` | the router found no route | `FAILED` with `travel_failed`, cargo returned first, as today's `MISSION_FAILED` |
| `GAVE_UP` | a `GiveUp` directive accepted by the travel's `give_up()` hook | see below |

`_TravelOutcome.MISSION_FAILED` and `_EnterOutcome` are removed.

**Giving up (T24).** The coordinator's `give_up()` hook decides by what the travel is for:

- cargo on board, whatever the travel (delivery, cargo return, a charging diversion after pickup): refused;
- an order mission before pickup, including a charging diversion inside it: accepted while the order has been
  re-queued for traffic fewer than `FleetCoordinator(max_traffic_requeues=3)` times, refused afterwards. The
  order goes back to `PENDING` with reason `traffic_requeued`, is unassigned and appended to the pending queue;
  the AGV becomes `IDLE` where it stands, and §7.10 applies. On this path the controller is told first
  (`idle`, §7.1), so that the AGV can make way before the pending queue is checked, and the pending-queue check
  of that instant does not offer the order back to the AGV that gave it up: otherwise the nearest idle AGV,
  which is usually the same one, would take the order again at once, re-enter the same wait and spend every
  re-queue without time passing;
- a travel with no order (repositioning, make way, clearing a service node, charging after a mission):
  accepted; the travel ends and the AGV becomes `IDLE` where it stands.

### 8.3 Interrupts and stop requests

An interrupt, a critical battery found on arrival at a node other than the goal, and the energy horizon are
stop requests. A critical battery found on arrival at the goal does not change the outcome: the travel returns
`ARRIVED` and the energy check before the next arc handles it. A critical level read at a node passed at speed
is a stop request whatever level the plan expected there. A stop request
truncates the plan to the first node of the horizon at which the AGV can be at rest given its speed and
deceleration. For an AGV at rest, or waiting, that is the current node and the request takes effect at once.
When the AGV is at rest the executor withdraws its pending request, calls `retain`, and then:

- for an interrupt, emits `agv.move_interrupted` with the node and the cause, and raises the interrupt in the
  mission. Further interrupts received before rest are dropped; the flags their senders set still apply;
- for the battery, returns `RETRY_FROM_CURRENT_POSITION` or runs the stranded branch.

The AGV is therefore always at a node, at rest, with energy charged for the arcs it covered, when the mission
reacts.

An arc whose travel time is not finite (a stalled vehicle, §9.1) is never left. Nothing is released at its
departure, the AGV counts as at rest at the departure node, and a stop request takes effect at once: the
executor emits `agv.move_ended` at the departure node, which clears the motion with no change of position or
battery, and then proceeds as above. When the run stalls, the executor withdraws a request of the trip that is
still pending (a look-ahead claim asked for before the stall, which can never be used; it is no wait and emits
nothing) and calls `idle` (§7.1); the queue is scanned as after any withdrawal, so a claim it gated may be granted
at that instant.

### 8.4 Failure semantics

Traffic produces no `FAILED` order and no dropped cargo. Stranding, cancellation and `NO_ROUTE` behave as today.
A standing deadlock or a stuck wait leaves its orders in their current status, with `traffic.deadlock` or
`traffic.wait_stuck` in the event stream.

**Termination (T23).** `env.run()` without `until` must still return in those states, as it does today, where
many tests and examples rely on it. Traffic contributes no perpetual timer (§7.9), and resolutions and re-queues
are bounded (§7.9, §8.2). The one remaining poller is `FleetCoordinator._pending_retry_loop`, which today ticks
for as long as any order is pending. With the built-in dispatch strategies it must tick only while a pending
order is unserviceable (so that such orders still exhaust their retries); otherwise it stops, and the existing
pending-queue check on every transition to `IDLE` restarts dispatch. Custom strategies keep the polling loop.
A move without an order is followed by at most one decision of where to rest after a charge on its way, and a
trip of that decision by none (§7.10), so the charges of such a move are bounded (two on the way, with a charge
that fills the battery). An order's travel has no such bound: an order whose destination lies beyond what a full
charge reaches goes between the charger and the node before the arc without end (known limit).

## 9. Motion

### 9.1 Kinematic interface

`SpeedProfile` is unchanged. A profile may also implement

```python
def limits(self, load_weight: float, battery_level: float) -> Kinematics   # v_max, accel, decel
```

`TrapezoidalProfile` does, with the values `_effective` computes today before the speed limit. A non-positive
`v_max` or `accel` means the AGV cannot move: the run stalls as today (`t_end = +inf`, `stalled`). A profile
without `limits` is traversed arc by arc, rest to rest, with `travel_time` and `motion` as today.

`intralogistics/kinematics.py` is a pure module: arc profiles as lists of constant-acceleration phases, position
and speed at a time, the time at a position, and the planner of §9.2.

### 9.2 Speed plan

T14: `Kinematics` is sampled when the AGV starts from rest and holds for the run. For the run's nodes `k..m`
(current node to horizon), with arc lengths `L_j`, arc caps `u_j = min(v_max, speed_limit_j)`, acceleration `a`
and deceleration `d`:

- node caps: `c_k` is the current speed, `c_m = 0`, and for interior nodes
  `c_j = min(u_{j-1}, u_j, corner_j)`, with `c_j = 0` where the AGV must turn at rest (§9.4);
- backward pass: `b_m = 0`, `b_j = min(c_j, sqrt(b_{j+1}^2 + 2 d L_j))`;
- forward pass: `f_k = c_k`, `f_{j+1} = min(b_{j+1}, sqrt(f_j^2 + 2 a L_j))`;
- on arc `j` the AGV accelerates from `f_j` to the peak
  `p = min(u_j, sqrt((2 a d L_j + d f_j^2 + a f_{j+1}^2) / (a + d)))`, cruises, and decelerates to `f_{j+1}`.
  Phases of zero duration are omitted.

The plan always ends at rest at the horizon. Because horizons only grow (T8) and the limits are fixed for the
run, the current speed never exceeds what the backward pass allows. The plan is recomputed at each node arrival
with the horizon held then (T15); the profile of an arc is fixed when the AGV enters it.

Consequence for goal 6: with no corner cap, a straight line has the same free-flow time however many nodes split
it.

### 9.3 Look-ahead

The look-ahead distance is the braking distance `v_max^2 / (2 d)` plus
`FleetCoordinator(lookahead_margin=0.0)`; it is 0 for profiles without `limits`. Step 2 of §8.1 requests claims,
at every node event, until the horizon lies at least that far beyond the end of the arc the AGV is about to
enter. The profile of that arc is then never shaped by the stop at the horizon: the backward pass of §9.2 gives
a cap of at least `v_max` at the arc's end.

Requirement: when every claim is granted at once, an AGV under `ReservationController` has exactly the travel
time it has under `FreeFlowController`. Goal 6 and the discretisation anti-goal hold for both controllers.

An AGV therefore holds, ahead of itself, the next arc and its braking distance. With rest-to-rest profiles it
holds one claim ahead.

Known limit (T15, T22): a claim that is granted late, after the AGV entered an arc whose profile already brakes
for the horizon, does not change that arc's profile. The AGV finishes the arc as planned, at worst stopping at
the node, and replans there. The cost is at most one deceleration and acceleration per such node, and it shrinks
with the block length.

### 9.4 Turning

`AGVType` gains `corner_speed: Callable[[float], float] | None = None` and
`turn_time: Callable[[float], float] | None = None`. Both take the heading change at a node in radians, computed
from the chords of the incoming and outgoing arcs. `corner_speed` caps the speed through the node. A positive
`turn_time` forces a stop at the node and adds that wait before departure. An AGV's heading is that of the last
arc it traversed and is unknown after placement; an unknown heading turns for free. Both default to no effect.
A heading change below 1e-9 rad is taken as 0, so that rounding in the coordinates of collinear nodes does not
turn a straight continuation into a turn. At rest at a node the order is: the energy check for the next arc
(§8.1), then the turn wait, then the kinematic limits of the new run. The claim for the next arc is requested on
arrival and stays pending during the turn wait; the AGV reports a traffic wait (`stopped`) only if the claim is
still not granted when the turn is done, so a traffic wait counts the time lost beyond the turn.

### 9.5 Energy

- Each arc depletes the battery on arrival by `depletion(length, load_weight, average speed)`, as today with the
  arc length in place of the chord.
- **Energy horizon.** The plan covers only arcs whose cumulative estimate `estimate_energy(length, load_weight,
  u_j)` fits the battery level. A truncated plan stops at the last affordable node, where the existing branch
  runs. The plan also ends at the first node other than the goal at which the estimated level is critical, so
  that the AGV is at rest at the node where the critical-battery branch runs and does not pass a charger at
  speed with a battery it knows will be critical.
- **Idle power.** `AGVType.idle_power: float = 0.0`, energy per unit time in every state except `CHARGING`. It
  accrues lazily: the level is brought up to date at each event of the AGV that reads or changes the battery,
  and `agv.battery_changed` is emitted when an accrual outside a move changes it. No timer wakes an idle AGV to
  charge; the next dispatch or travel finds the level.

## 10. Routing

### 10.1 Protocol and view

```python
@dataclass(frozen=True)
class RouteRequest:
    agv: AGV | None  # None for a request that is not made for a vehicle
    origin: Node
    destination: Node
    load_weight: float = 0.0
    avoid: frozenset[Resource] = frozenset()
    purpose: str = "travel"


@dataclass(frozen=True)
class Route:
    nodes: tuple[Node, ...]  # a simple path from origin to destination
    cost: float  # the router's own unit; comparable only within one router


class Router(Protocol):
    def route(self, request: RouteRequest, view: TrafficView) -> Route | None: ...
```

`TrafficView` is read-only: `graph`, `length(u, v)`, `speed_limit(u, v)`, `capacity(node)`, `branch_root(node)` (whether the node is the root of a dead-end branch, §6.5; false when
`hold_back_dead_ends` is off),
`resources(u, v)` (what a leg needs), `holders(resource)`, `pending(resource)` (count of pending claims that still
need it, given the current holdings), `disposition(agv)`, `route_of(agv)`, `waiting_on(agv)` (the AGVs whose waits a resource held by `agv`
blocks), `admissible(agv, claim)`, `blockers(agv, u, v)` (for each resource of the leg from `u` to `v` that the
holders make inadmissible for `agv` now, whatever the queue and the gate say, the holders that block it, in the
leg's resource order) and `mean_hold(resource)`. With
`FreeFlowController` the dynamic members report an empty network. A space-time router can later be built on the
same request and a view extended with reservation times; nothing here depends on that.

A router may keep state between requests. The protocol does not say so and a caller cannot tell: each call returns a
new `Route`, and the answer to a request must be the one a search made for that request alone gives, whatever was
asked before. State is therefore keyed by everything the answer depends on, and it may hold only what does not change
while the key stays the same: the arcs of a graph that nothing edits, a vehicle's limits for a given load and battery
level, a turning model. It must not hold anything read from the traffic (the dynamic members of the view above), which
nothing tells the router has changed, and it must not outlive the graph. The built-in routers keep searches of this
kind (§10.2).

### 10.2 Built-in routers

- `ShortestDistanceRouter(algorithm="dijkstra")` (or `"astar"`): cost is `path_length`; tie-breaking by node id
  as today. Default (T17).
- `FastestRouter()`: arc cost `length / min(v_max, speed_limit)` with `limits` for the request's load and the
  AGV's battery level now (idle power accrued, §9.5), or `travel_time` for profiles without `limits`. Node cost: `turn_time` plus the time lost
  slowing to `corner_speed` and regaining speed; where `turn_time` is positive the vehicle stops, so the corner speed
  is 0 there, and a profile without `limits` is at rest at every node, so its turns cost `turn_time` only. With a
  turning model the search state is the node and the incoming arc. A request without an AGV is routed by path
  length.
- `CongestionAwareRouter(base=FastestRouter(), *, wait_weight=1.0, horizon=60.0)` (`wait_weight` and `horizon`
  keyword-only; `base` must be exactly a `ShortestDistanceRouter` or a `FastestRouter`, any other router or a subclass
  raises `TypeError`): adds to each leg
  `wait_weight * w * exp(-t / horizon)`, where `t` is the cost accumulated when the leg is expanded and `w` is the
  largest, over the leg's resources that are not admissible now, of `(blocking holders + pending claims) *
  mean_hold(resource)`, read from `view.blockers`, `view.pending` and `view.mean_hold`. A resource held to
  capacity by stranded AGVs (every one of its blocking holders is stranded) is avoided. Without an AGV in the
  request no penalty applies, and with `wait_weight=0` the router is its base router exactly (no penalty and no
  exclusion). It is a heuristic and does not claim an optimum.

**What the built-in routers keep (amended 2026-11-28; design: [routers that continue a
search](2026-11-27-route-search-reuse-design.md)).** `ShortestDistanceRouter("dijkstra")` and `FastestRouter` keep,
per router object and graph, the state of the Dijkstra search from an origin and continue it for the next destination
asked from there, so that the standard search of §7.9, which asks once per candidate node from one origin, makes
one search and not one per candidate. The answer is the one a search for that destination alone gives: the same nodes, the
same cost to the last bit, `None` in the same cases, and the same exception from a user callable. A state is
reused only when the graph was built by the layout and is exactly a `LayoutGraph`, `avoid` is empty, the view is
exactly the reservation controller's or the free-flow one, and the origin is the graph's own node object; a
request that does not meet these, A* and a request of `CongestionAwareRouter` that carries a penalty are searched on
their own (with a faster loop where the graph and the view are the built-in ones). For `FastestRouter` the key adds
what a leg's time depends on: the limits sampled for the request (`v_max`, and with a turning model `accel`, `decel`,
the heading at the origin and the AGV type), or for a profile without `limits` the load, the battery level and the
AGV type. A state of a search by length also remembers the cost of each route it has answered (the cost is the
same float as when it is summed again), so a destination asked again costs the rebuilding of its path and no more.
A router keeps at most `max_states` states (default 1024), the least recently used discarded; states of a
graph that has been collected are dropped at the router's next use, and a pickled or deep-copied router starts empty
(a shallow copy shares the states of the router it was copied from).
`travel_time` of a profile without `limits` joins `limits`, `depletion_fn`, `corner_speed` and `turn_time` among the
callables that must be pure.

`mean_hold` is an exponential average (factor 0.1) of observed hold durations per resource, maintained by
`ReservationController` whether or not anything observes it.

### 10.3 Rerouting

Reroutes happen only through `Reroute` reactions (§7.9): at a blocked review, in deadlock resolution and for
stranded blockers. Every route assignment emits `agv.routed` with its reason.

### 10.4 Users of route cost

`DispatchStrategy.select(order, fleet, context)` receives a `DispatchContext` with `graph`, `router`, `view` and
`cost(agv, node)`. `NearestIdleStrategy` minimises the cost to the best output bay. `RepositioningContext` gains
`router` and `view`; `NearestParkingPolicy` uses cost. The coordinator chooses bays and chargers by cost, and the
reachable-charger energy estimate uses the route's arc lengths. A ranking asks the router with the purpose and
the load of the travel it ranks for, and keeps the tie rules of before this work: the first candidate of the
sequence among equal costs for bays, chargers and parking areas, the AGV id for dispatch. With the default router
every one of these decisions equals today's, except on a graph with an arc whose explicit `length` exceeds its
chord: the old rankings summed chords there, and the route cost sums arc lengths, as the executor does.

## 11. Events, state and trace

### 11.1 State schemas

| Kind | Id | State fields |
|---|---|---|
| `node` | `Node.id` | unchanged: `x`, `y`, `agvs`, `reserved_by` |
| `segment` | sorted node ids joined by `~` | `source`, `target`, `length`, `forward` (agv ids, grant order), `backward` |
| `zone` | zone id, or the derived corridor id | `rule` (`exclusive`, `same_direction`), `capacity` (null for corridors), `members` (ids), `reserved_by` (agv ids, grant order), `orientation` (`forward`, `backward` or null) |

`agv` gains `heading` (radians, the direction of the last arc traversed, null after placement); `motion` keeps
`{from, to, t_start, t_end, description}`. `segment` and `zone` entities exist
only with `ReservationController`.

### 11.2 Events

| Type | Change |
|---|---|
| `traffic.reserved` | payload `agv`, `resources` (ids); one event per grant or placement, with the deltas of every resource |
| `traffic.released` | payload `agv`, `resources`; one event per release call |
| `traffic.wait_started` | emitted by `stopped`; payload `agv`, `node` (next node), `resources`, `blockers` (agv ids), `reason` = `occupied`; its deltas set the AGV's `wait` (studio map spec §6.2) and add one to `waits` of its fleet (§6.6) |
| `traffic.wait_ended` | `reason` in `granted`, `rerouted`, `stepped_aside`, `gave_up`, `interrupted`; its deltas set the AGV's `wait` to null (studio map spec §6.2) |
| `traffic.wait_stuck` (new) | `agv`, `blockers` (agv ids with their dispositions); once per wait (§7.9); its deltas add one to `stuck_waits` of the AGV's fleet (amended by studio map spec §6.6; no deltas before) |
| `traffic.deadlock` (new) | `agvs` (sorted ids), `victim` (id or null), `action` in `reroute`, `step_aside`, `give_up`, `unresolved`; its deltas add one to `deadlocks` of each distinct fleet with an AGV in the set (amended by studio map spec §6.6; no deltas before) |
| `agv.routed` (new) | `agv`, `origin`, `destination`, `nodes`, `cost`, `reason` in `travel`, `blocked`, `deadlock`, `step_aside`, `make_way`, `clear_node`; its deltas set the AGV's `route` (amended by studio map spec §6.2; no deltas before) |
| `agv.move_started` | unchanged payload; `motion` may be `piecewise` |
| `agv.stranded` | `node` is the node the AGV stands on; `reason` in `no_reachable_charger`, `insufficient_after_charging` (a diversion charged and the level still does not cover the arc it turned at), `charger_not_reached` (new: a diversion ended before the charger, its level critical or without a route); no deltas |
| `agv.move_interrupted` | emitted at the node where an interrupted AGV came to rest; `agv`, `node`, `reason`; its deltas clear the AGV's `route` (amended by studio map spec §6.2; no deltas before) |
| `agv.battery_changed` | also emitted for idle-power accrual outside a move |
| `order.status_changed` | new reason `traffic_requeued`; `travel_failed` now means no route |
| `parking.entered`, `parking.left` | now emitted in normal operation (§7.10) |

No `traffic.reserved` or `traffic.released` is emitted when nothing is recorded: a grant or a release whose resources
have no entity (a node without a binding) changes no state and emits nothing. Removed wait reasons: `node_occupied`,
`path_delay`, `deadlock_backoff`, `cancelled`, `elapsed`. A pending
look-ahead request of a moving AGV is not a wait and emits nothing.

### 11.3 Motion curve `piecewise` (T16)

```json
{"curve": "piecewise", "v0": 0.8, "phases": [[1.25, 0.8], [3.1, 0.0], [0.6, -0.8]], "distance": 6.4}
```

Each phase is `[duration, acceleration]`. It is valid when there is at least one phase, every duration is
positive and finite, the durations sum to `t_end - t_start` within the tolerance already used for `keyframes`,
the speed never goes below zero beyond 1e-9, and the integrated distance equals `distance` within
`max(1e-9, 1e-9 * distance)`. The position fraction is the integrated distance over `distance`. An invalid
description falls back to linear with the approximate flag, as other curves do. Python and TypeScript share
generated fixtures. `trapezoidal` stays valid and is still what a profile's own `motion` may return.

### 11.4 Collector

`TrafficKPIs(fleet)` in `intralogistics/metrics.py` subscribes to the traffic events and declares,
per fleet: blocked time (sum of closed waits, clipped to the observation window), number of waits, stuck waits,
deadlocks resolved and unresolved (the action taken is in each `traffic.deadlock` event), reroutes, make-way moves
and re-queued orders. Declarations follow SP1 §12.

### 11.5 Trace format (T20)

No container, record or digest-algorithm change. New kinds and event types go through the catalog. Old traces
stay readable. Semantic digests of intralogistics runs change with this work.

## 12. Layout integration

- **Schema 1.1 (T19).** Readers accept `"1.0"` and `"1.1"`. A 1.0 file with a 1.1 field is an error that names
  the field. `save` writes 1.1 only when a 1.1 field is present. New fields, all physical inputs in the
  dependency closure and the physical hash:
  - `passing` (boolean) on lanes, explicit arcs, connectors, the lattice network and edge overrides;
  - `network.block_length` (positive number): after overrides, every enabled edge longer than it is split into
    `ceil(length / block_length)` equal pieces. Generated nodes get a new address kind derived from the parent
    edge address and the piece index, deterministic ids, and the network default capacity. Pieces inherit the
    parent edge's effective properties. Overrides cannot target a piece or a generated node. `max_nodes` and
    `max_directed_arcs` apply after splitting;
  - `network.zones`: a map of zone id to `{capacity, hold_back, members}`, where `members` is a list of the
    element addresses and selectors that overrides already accept. A member that matches nothing is a stale
    diagnostic, like a stale override. Members are matched against the network the overrides see, before
    splitting; a matched edge then stands for all its pieces and the generated nodes between them, so a zone
    covers the same stretch with and without `block_length`.
- **Resolution.** `resolve_network` sets `Arc.passing`, leaves `Arc.length` unset (lanes are straight) except on the
  pieces of `block_length`, which carry the parent's length divided by the number of pieces, and counts the pieces
  with the rule of `LayoutGraph.subdivide` (§6.1), so that a layout and the subdivided graph of the same nodes and
  arcs are the same network to the float; it adds
  `ResolvedNetwork.zones` as concrete nodes and node pairs.
- **Binding.** The built-in controller registers as the layout's resource owner as today and reads the graph,
  capacities and zones at bind. `_validate_fleet` accepts a controller with `controls_occupancy == False`
  without registration, requires the registered owner for `ReservationController`, and requires
  `register_resource_owner` for any other controller. It no longer compares classes.
- **Bundle.** The trace's layout bundle carries the resolved zones and generated nodes. A bundle is 1.1 exactly when
  its layers use a 1.1 field; a presentation re-resolution whose layers would change the bundle's version
  requires a rerun. The TypeScript schema
  copy and its tests follow.
- `build_simple_system` gains `traffic_controller=None`, `router=None` and `agv_length=None`, passed through.

## 13. Studio

- `studio/packages/scene/src/motion.ts` evaluates `piecewise` (§11.3), with tests against the shared fixtures.
- The scene projection skips `segment` and `zone` entities; they are neither placed nor listed as unplaced.
- `studio/packages/trace/src/layout-schema.ts` accepts schema 1.1.
- Nothing else changes. Position is still interpolated on the straight line between the two node positions.

## 14. Public surface and migration

New modules in `intralogistics/`: `kinematics.py`, `network.py` (resources, zones, derivation, claims),
`reservation.py` (`ReservationController` and its entities), `traffic_policy.py` (`StandardTrafficPolicy`),
`routing.py` and `travel.py`. `traffic.py` holds the protocols, the value types and `FreeFlowController`.
`pathfinding.py` is removed.

| Removed | Replacement |
|---|---|
| `TrafficManager`, `PathCheckResult` | `TrafficController`, `Claim`, `ClaimRequest` |
| `FreeTrafficManager` | `FreeFlowController` |
| `ResourceBasedTrafficManager(graph=, env=, node_capacity=, deadlock_timeout=, priority_fn=)` | `ReservationController(...)` (§7.7); `deadlock_timeout` has no equivalent, see `StandardTrafficPolicy.reroute_after` |
| `PathPlanner`, `DijkstraPlanner`, `AStarPlanner` | `Router`, `ShortestDistanceRouter(algorithm=...)` |
| `FleetCoordinator(traffic_manager=, path_planner=)` | `FleetCoordinator(traffic_controller=, router=, clear_service_nodes=, lookahead_margin=)` |
| `DispatchStrategy.select(order, fleet, graph)` | `select(order, fleet, context)` |

Added: `Arc.length`, `Arc.passing`, `LayoutGraph.length`, `path_length`, `subdivide`, `Zone`, `TrafficPolicy`,
`StandardTrafficPolicy`, the reactions, `TrafficView`, `Route`, `RouteRequest`, `FastestRouter`,
`CongestionAwareRouter`, `Kinematics`, `TrafficKPIs`, `FleetCoordinator.make_way`, `FleetCoordinator.best_bay`,
`DispatchContext`, the `RepositioningContext` fields `router` and `view` and its `cost`, and the `AGVType` fields
`length`, `min_gap`, `corner_speed`, `turn_time`, `idle_power`.

Docs to update: `docs/guides/intralogistics.md`, `docs/guides/layout.md` (the "Traffic reserves nodes only"
paragraph), `docs/tutorials/building-an-agv-system.md`, `docs/tutorials/logging.md` (event table),
`docs/api/intralogistics.md`, `docs/api/layout.md`, `docs/examples/intralogistics.md`, `docs/ai-skill.md`,
`docs/development/changelog.md` with a migration section, the three intralogistics examples, and the
architecture section of `CLAUDE.md`.

## 15. Determinism, purity, performance

- Every ordering is explicit: queues by priority and counter, entity creation by id, searches tie-broken by
  node id. No set or dict of nodes is iterated for a decision without a defined order.
- No randomness is added. Review timers and `mean_hold` exist whether or not anything observes them.
- Cost per leg is proportional to the resources of the claim. A scan pass is linear in pending claims, of which there
  is at most one per AGV, and at worst quadratic when gates apply. Detection runs when an AGV starts
  waiting and when a member of a set left unresolved stops waiting by withdrawal or by a staged `on_blocked`
  reaction; its reduction is quadratic in waiting AGVs and its gate pass cubic at worst. Measured on a line of
  80 waiters, the last `stopped` call takes about 11 ms and a scan 0.1 ms. A stuck report propagates along the chain
  of waits behind it and recomputes the blockers of every wait it reports, which is cubic in the length of the chain,
  once per chain. The check of the waits with no review left (§7.9) computes the blockers of the sleeping waits,
  and of the waits they reach, once per entry, and then makes one pass over their blocker edges; nothing is
  computed when no wait sleeps. The gate of a claim that names a segment or corridor reads every earlier pending
  claim, as the scan does, so for the claims a travel makes the check is quadratic in the sleeping waits. Measured
  on a line of waiters that each claim a leg: about 3 ms per entry with 80 sleeping waits and 11.5 ms with 160,
  against 0.10 and 0.20 ms without the check.
- With `FreeFlowController` the executor makes no controller calls per arc beyond the first claim.
- `benchmarks/intralogistics.py` is run before and after each part and reported; it stays ungated.

## 16. Delivery

Three parts, each its own plan, built in order on one branch and released together. Every task leaves the
test suite green; user documentation is written once, at the end.

**Part A, control (goals 1, 2, 3, 4, 5, 8).**

- A1: `kinematics.py` (profile evaluation only), `Arc.length`, `Arc.passing`, `LayoutGraph` additions.
- A2: network derivation and `ReservationController`: claims, admission, queue, gate, release, detection.
- A3: `Router` with `ShortestDistanceRouter`; the executor with rest-to-rest arcs; policy, make-way, service
  nodes, parking, outcomes, the pending-loop change of §8.4, events, `TrafficKPIs`; removal of the old API;
  docs. Interrupts already follow §8.3, which for rest-to-rest arcs means the AGV finishes its arc. `Reroute`
  with `max_cost_ratio` is enforced from this part on, with path-length cost.
- A4: layout schema 1.1, binding, TypeScript schema, scene skip.

**Part B, motion (goals 6, 9).** The planner, `limits`, look-ahead, turning, the energy horizon, idle power,
`piecewise` in Python and TypeScript.

**Part C, routing (goal 7).** `FastestRouter`, `CongestionAwareRouter`, `mean_hold`, cost users.

Part A alone gives waiting and queueing instead of failures. Parts B and C do not depend on each other.

## 17. Acceptance

Tests extend `tests/intralogistics`, `tests/layout` and the TypeScript suites.

- **Invariants.** A test helper replays any trace and asserts at every event: node holders within capacity; a
  single-lane segment never holds both directions; zone holders within capacity; a corridor never holds both
  orientations; an AGV at rest holds its node; an AGV that holds a member of a zone or corridor holds the zone
  or corridor. It runs over every scenario below and the three examples.
- **Baseline scenarios (Appendix A)** with `ReservationController`: all orders complete, none is `FAILED`, and
  in the second scenario the later AGV waits at `PARK`, not at `C1`.
- **Following.** Two AGVs on a subdivided one-way line: the second follows one block behind; neither fails.
- **Head-on.** A two-way corridor between two junctions: the second AGV waits before its port. A two-node line
  with two AGVs swapping: `traffic.deadlock` with `unresolved` once, no `FAILED` order, and `env.run()` without
  `until` returns.
- **Stuck wait.** A three-node line with a bay at each end, capacity 1 everywhere and two AGVs: one idle with no
  node to move to, one loaded and waiting. `traffic.wait_stuck` once, no timer left, `env.run()` returns.
- **Default builder.** `build_simple_system` with its two AGVs and a `ReservationController` completes a batch
  of transfer orders with no deadlock and no stuck wait: its parking node and charging node have capacity 2 and
  act as passing places.
- **Lone AGV.** One AGV under `ReservationController` has the same arrival times as under `FreeFlowController`,
  on the examples and on a line split into 1, 2 and 10 arcs.
- **Giving up.** An AGV carrying cargo on a charging diversion is never re-queued; an unloaded mission is
  re-queued at most `max_traffic_requeues` times.
- **Resolution.** A loop with a side node: a swap deadlock is resolved by reroute; a variant without an
  alternative route is resolved by step aside.
- **Fairness.** A stream in one direction does not delay an opposite waiter beyond the vehicles already inside.
  A gate that would complete a cycle is waived.
- **Idle and parking.** An idle AGV on a through node makes way; a bay is cleared after delivery; a parking area
  of capacity 2 never lists three AGVs; a full area is not chosen.
- **Capacity above one,** vehicle extent longer than a block, `passing` segments, authored zones with and without
  `hold_back`.
- **Vehicle length.** A fleet whose `AGVType` has no `length` cannot register with `ReservationController`.
- **Motion.** A straight line split into 1, 2 and 10 arcs has equal free-flow time within 1e-9 relative; speed
  limit changes, corner caps and turn waits match hand-computed values; `piecewise` descriptions integrate to
  the arc length and duration in both languages; a profile without `limits` reproduces today's hop times.
- **Stop requests.** A cancelled order: the AGV stops at the next feasible node, energy matches the arcs covered,
  the mission recovers as today. Critical battery during a run.
- **Routing.** `FastestRouter` prefers a longer, faster route; `CongestionAwareRouter` avoids a queue when the
  detour is cheaper; with the default router, dispatch and bay choices equal the baseline on the examples.
- **Replay and purity.** Replay equals live state for all scenarios with the new kinds; digests are identical
  across `PYTHONHASHSEED` values and with and without observers; CPython and PyPy agree.
- **Layout.** Schema 1.0 files still load; 1.1 fields round-trip; `block_length` and zones change the physical
  hash; an explicit-graph model and its layout twin give the same trajectories.
- **Free flow.** `FreeFlowController` creates no `segment` or `zone` entity and emits no traffic event.

The pinned digest in `tests/intralogistics/test_builders.py` and the generated golden traces are regenerated in
parts A and B; each PR states why they changed.

## 18. Risks

- **Size.** Part A is large. A2 is testable without the coordinator, which limits the risk.
- **Tight layouts.** A layout with no place to step aside produces standing deadlocks. That is reported, not
  hidden, but users may read it as a defect. The docs must say how to add passing places and parking. Two
  limits make this more likely on small layouts without parking: make-way is not transitive (an idle blocker
  whose only free neighbours are held by other idle AGVs stays), and the step-aside search excludes nodes ahead
  on the routes of the waits concerned even where a retreat exists.
- **Passing places defined by capacity.** The hold-back rules of §7.2 treat a port or a root of capacity above 1
  like any other: a vehicle that cannot enter the corridor or branch behind it waits one node before it. Two
  vehicles that meet head-on at such a node therefore deadlock and one steps aside, where they could have
  passed each other on the node. Letting a vehicle wait on the node itself is unsafe as a plain rule: with one
  slot taken by a resting AGV, the waiting vehicle takes the slot the oncoming one needs, and neither moves. A
  sound rule admits the waiting vehicle only while a slot remains for each oncoming one; it is not part of this
  release. Authoring `passing` segments, or a siding, gives a passing place that works today.
- **Look-ahead holds resources.** A fast AGV reserves its braking distance, which lowers density. This is the
  intended physical meaning, and `lookahead_margin` tunes it.
- **Heuristic router.** `CongestionAwareRouter` can choose worse routes than `FastestRouter` in some states. It
  is opt-in.

## 19. Left to the builder

Internal data structures; the exact id format of derived corridors and generated nodes, within the stated
constraints; the initial value of `mean_hold`; the file split of tests; the order of same-instant events,
provided replay equals live state and the order is deterministic; KPI declaration details; the wording of
diagnostics; whether `Wait` and `WaitHooks` are one object or two.

## 20. Resolved questions

Davide answered on 2026-11-21:

- **Base and sequencing.** Branch from `main` now; one release for all three parts.
- **Vehicle length.** Required with `ReservationController` (T3).
- **`clear_service_nodes`.** Default true (T12).
- **Decision log.** A separate log or none, at the author's judgment: none. §4 is the record.

## 21. Review record

A fresh reviewer read revision 1 as a builder on 2026-11-21 and returned seven questions. Revision 2 answers
them as the author's calls:

1. When the next claim is requested: the horizon must reach the look-ahead beyond the end of the next arc, and a
   lone AGV must match free-flow time (§8.1, §9.3).
2. The fairness gate lapsed whenever a stream vehicle held the waiter's port: the gate now ignores blockers that
   hold the gated resource, and only the set computed without gates goes to the policy (§7.4, §7.8).
3. Permanent blocks that are not deadlocks, and runs without `until`: `traffic.wait_stuck`, the rule on reviews
   and the pending-loop change (§7.9, §8.4, T23). The case the reviewer found on the default builder's line is
   also prevented: capacity above 1 now ends a dead-end branch and a corridor (§6.4, §6.5), and the standard
   search prefers parking (§7.9).
4. What "unloaded" means for giving up, and travels that serve no order (§7.9, §8.2, T24).
5. Corridor orientation for an AGV already inside (§7.2, §7.3).
6. The baseline scenarios could not be rebuilt from the text (Appendix A).
7. Whether the reroute cost ratio applies in part A: it does (§16).

## Appendix A. Baseline scenarios

Both use the graph of `examples/building_an_agv_system.py`: nodes `STORE_OUT (0, 0)`, `C1 (10, 0)`,
`C2 (20, 0)`, `LINE_IN (30, 0)`, `PARK (10, 10)`; two-way arcs `STORE_OUT–C1`, `C1–C2`, `C2–LINE_IN`, `C1–PARK`;
node capacity 1; no parking area and no charging station.

- One SKU, weight 5.0, volume 0.2.
- Warehouse `Storage`: input and output bay `STORE_OUT`, 3 slots, 50 units, `pick_time=5.0`, `put_time=3.0`.
- Warehouse `Line`: input and output bay `LINE_IN`, 3 slots, empty, `pick_time=2.0`, `put_time=2.0`.
- `AGVType`: `TrapezoidalProfile(max_speed=1.5, acceleration=0.8, deceleration=0.8)`, battery 1000.0, weight
  capacity 50.0, volume capacity 2.0, `load_time=5.0`, `unload_time=5.0`, `length=0.0`.
- Two AGVs: `agv-0` at `C1`, `agv-1` at `PARK`. Default dispatch, repositioning and load-recovery policies.
- Every order moves 2 units from `Storage` to `Line`.

Scenario 1: three orders submitted before activation; run until 400. On the baseline `order-0` completes at
51.52 and the other two fail at 0.

Scenario 2: `order-0` at 0, `order-1` at 9, `order-2` at 1509; run until 3000. On the baseline all three fail
(at 321.54, 317.54 and 1822.00) and the AGVs end `IDLE` at `STORE_OUT` and `C1`.

Expected with `ReservationController` and the standard policy: every order completes. In scenario 2, `agv-1`
waits at `PARK` under the dead-end rule while `agv-0` picks, and each idle AGV left at `C2` after a delivery
makes way to `PARK` when the other needs `C2`.

## Studio map amendment (2026-11-26)

The [Studio map design](2026-11-25-studio-map-design.md) (decisions M4, M6, M9, M18, M19, §6.2, §6.4 and §6.6) amends
this specification:

- **§1.3 (non-goals).** Drawing reservations and routes in Studio is done: Studio draws the held floor, the wait lines
  and a selected vehicle's route (map design §5.5). Lane width stays out of the simulation: the map draws a nominal
  width and nothing reads it.
- **§11.1 (state schemas).** `agv` gains `wait` (null, or `{since, node, resources, blockers}`), `route` (null, or
  `{nodes, destination, reason}`) and the constant `battery_capacity`; `parking_area` gains the constant `capacity` and
  `charging_station` the constant `slots`; `fleet` gains the counters `waits`, `stuck_waits` and `deadlocks`. All are
  kept without subscribers, and the three of the fleet count from the start of the run, where `TrafficKPIs` counts
  after the warm-up.
- **§11.2 (events).** `traffic.wait_started`, `traffic.wait_ended`, `traffic.wait_stuck`, `traffic.deadlock`,
  `agv.routed` and `agv.move_interrupted` now carry deltas for those fields, so the sentence "It changes no state" no
  longer holds for them. The rows of the table of §11.2 were edited in place when the fields were implemented and are
  not repeated here. `agv.move_ended` and `agv.state_changed` also clear `route`, where the travel ends without an
  event of its own to do it (map design §14).
- **§13 (Studio).** The scene no longer skips `segment` and `zone` entities: it reads them, with the `reserved_by`
  lists of nodes, to tint the floor that is held. Position is still interpolated on the straight line between two
  node positions.

## Route search amendment (2026-11-28)

The [route search design](2026-11-27-route-search-reuse-design.md) amends this specification:

- **§10.1.** A router may keep state between requests, on the conditions stated there (the answer is that of a search
  for the request alone; the state is keyed by everything the answer depends on; nothing read from the traffic is
  kept).
- **§10.2.** `ShortestDistanceRouter("dijkstra")` and `FastestRouter` continue a kept search from an origin for the next
  destination (`max_states`, default 1024). The routes, their costs and the cases of `None` and of an exception are
  those of a search for each request alone. `CongestionAwareRouter` uses them for a request without a penalty; a request
  that carries one is searched on its own. "One router call per candidate" (the rankings of §10.4 and the idle search)
  still holds; what changed is what a call costs. A kept search by length also remembers the cost of each route it has
  answered (second part of the amendment below). The idle search on the benchmark's 100-AGV world is faster by the
  factors recorded in the [acceptance record](research/2026-11-27-route-search-reuse-acceptance.md), which also records
  the time of the 8 simulated hours against the goal of 10 wall minutes.
- **§15 and the guide.** `travel_time` of a profile without `limits` must be pure. `LayoutGraph.outgoing(node)` returns
  the arcs leaving a node with their targets, in the order of `neighbors`.

### Kept costs and the order of the idle search (2026-11-29)

The same design's §12 adds two things to the amendment above.

- **§10.2.** A kept search by length remembers the cost of each route it has answered, so that a destination asked
  again returns the float computed the first time. Nothing a caller can see changes except the time.
- **§7.9.** `standard_target` asks the router once for each candidate node, in node order and with the requests of the
  single loop it replaced (kept under `tests/` as `idle_search_oracle.py`), and then examines the candidates that have a
  route from the least key `(rank, cost, node id)` up, stopping at the first that passes the checks of its route. Its
  signature, its rule and its result are those of §7.9; what changes is which candidates reach the checks that read the
  controller and the fleet (a `priority_fn`, the view's `resources`, `blockers` and `admissible`, `next_claim`): the
  candidates up to the first that passes, not every candidate. User code those checks reach must therefore be a pure
  function of the model's state. A route of one of the three built-in routers on the fleet's own graph is checked
  (`_check_route`) only when its candidate is examined; the route of any other router is checked when the router returns
  it, as that loop checks it. When a cost is NaN or is not exactly a `float` or an `int`, the candidates are not ordered
  and the search examines them in node order, as that loop does, and every candidate reaches the checks that read the
  controller and the fleet.

## Warehouse amendment (2026-12-03)

The [warehouse design](2026-12-02-warehouse-design.md) (W8, W17 to W19, W28, W33, W34, W42, W43, W47, W48, W56, W60 to
W62, §5.3, §5.4, §5.7, §5.8) and plan 1 of its work amend this specification. What follows states the rules of the code
at the end of plan 1; the [acceptance record](research/2026-12-02-warehouse-1-acceptance.md) holds their evidence and
lists the rulings made during the work that await Davide's confirmation (its last section). `FleetCoordinator` is
removed. Where the text above names it, its part is now split between three objects: a `Fleet` owns the vehicles and
validates the commands; its `MissionExecutor` is the host of the fleet's travels (`TravelHost`) and answers the hooks of
a wait; the environment's one `Coordinator` runs the decision round and the make-way moves.

- **The fleet's part in waits (§7.1, §7.9).** The traffic module's `Wait` is named `TrafficWait` (W33). `WaitHooks`
  gains `give_ups()`, the give-ups that count against the policy's bound (a mission's so far; for a rest or make-way
  move, the vehicle's give-ups of moves since one of its moves arrived or one of its missions concluded, W63), and its
  `give_up` takes the retry delay of the `GiveUp`; `TrafficWait` carries `give_ups`. `loaded` means a pallet on board. The
  `give_up` hook is the host's `may_give_up(agv, retry_after)`: refused with a pallet on board and for the travel of a
  charge; accepted for the unloaded travel of a mission, which keeps the delay, and for a rest or make-way move, which
  ends with no delay. The coordinator calls the controller's `idle(agv)` at the end of each decision round for the
  vehicles raised idle in it and for those whose mission came back from a give-up; a fleet without a coordinator calls
  it itself. The travel executor still calls it when a run stalls.
- **Give-ups and retry delays (§8.2 "Giving up", W28, W43).** A travel ends as `ARRIVED` or `GAVE_UP`. A mission whose
  unloaded travel gives up returns to `confirmed` at the head of its vehicle's queue, keeps its pallet and destination
  and counts the give-up; the vehicle stands out the delay in `TRAFFIC_WAIT` where it stopped, then is `IDLE` and the
  mission starts again (with a coordinator, the vehicle is raised ready). During the delay the mission may be revoked or
  reassigned, a charge ends the delay, and the vehicle may be moved out of the way (below). The re-queue of an order and
  `FleetCoordinator(max_traffic_requeues=)` are gone: the bound belongs to the policy,
  `StandardTrafficPolicy(*, reroute_after=30.0, max_detour=1.5, max_resolutions=8, max_give_ups=3, retry_after=1.0)`.
  Its `on_deadlock` offers `GiveUp(retry_after)` to an unloaded member at the bound on resolutions only while that
  member's `give_ups` is below `max_give_ups` (with `max_give_ups=0`, to no member), then `Reroute`
  and `StepAside` to the members below the bound, as before. `GiveUp(retry_after)` raises `ValueError` for a delay that
  is not positive and finite, and so does the policy at construction. The give-ups of a vehicle's rest and make-way
  moves count against the same bound, per vehicle (W63, Davide's ruling of 2026-12-03 on the 100381 livelock): the
  executor counts them and resets the count when a move of that vehicle arrives or a mission of it concludes, and a
  move's `give_ups()` answers that count; a mission's give-ups stay its own (W28). Past the bound the policy offers the
  move no give-up: when no other reaction resolves the deadlock it stands, and the run fails with
  `RunFailure(deadlock)`. Without it, a rest slot that sent a vehicle into the same deadlock after each give-up repeated
  it until the battery ran out (seed 100381, congestion router).
- **`on_blocked` (§7.9).** With no stranded state there is no stranded-blocker branch: the first call keeps waiting with
  `KeepWaiting(reroute_after)`, and a review offers `Reroute(avoid=blocked resources, max_cost_ratio=max_detour)` while
  the wait's resolutions are below `max_resolutions`, then `KeepWaiting(reroute_after)`.
- **`WaitOnly` and `StayIdle` (W8, W34).** `make_way_target` may answer `StayIdle()`: the idle blocker is not asked to
  move, its fleet is not called, and the waits behind it are checked for the stuck condition as when the fleet refuses.
  `WaitOnly`, the reference traffic policy of the warehouse design, answers `KeepWaiting(None)` to every blocked vehicle
  (no review), tries nothing in a deadlock, and answers `StayIdle()` to `make_way_target`. Under it every deadlock fails
  the run, and a wait behind an idle vehicle that nothing moves is reported stuck and the run goes on.
  `ReservationController` keeps `StandardTrafficPolicy()` as its default.
- **Make way through the coordinator (§7.10, W47, W61, W62).** The controller still calls
  `blocker.fleet.make_way(blocker, target, concerned=...)`; `Fleet.make_way` passes the call to its coordinator,
  `Coordinator.make_way`, and answers False without one. The coordinator sends the move with
  `Fleet.send(agv, goal, "make_way")`: a move without a pallet, in `UNLOADED_TRAVEL`, routed with reason `make_way`. It
  refuses, as 0.18.0 did, a vehicle that is not `IDLE`, has something in progress or has a queued mission, with two
  exceptions: a vehicle in `CHARGING_WAIT` whose charge request is queued at a full station and that stands still,
  whatever its queue, and a vehicle standing out the retry delay of a give-up (W61), whose delay keeps running during
  the move (when the move ends first the vehicle waits in `TRAFFIC_WAIT` for the rest of the delay; when the delay ends
  first it is ready where the move ends). It also refuses a target that is the vehicle's node, that the router cannot
  reach, a parking node whose areas are all full, any move when the vehicle's previous make-way move ended at the
  current time on the node it started from, and a target from which the router finds no route to where it must go next
  (the station of its queued or reserved charge, or the origin of the mission whose delay it stands out:
  `MissionExecutor.reaches_next`; the search leaves such a node out and searches again). A target on a parking node
  reserves a place of the first area there with one available (W48), and a move pre-empted by a mission or a charge
  (W47) releases it at once. A vehicle whose charge is queued may be made way to a parking node; it is the rest slot
  that never parks it (W62).
- **The make-way chain (§7.10; controller ruling, awaiting Davide's confirmation).** The chain of a vehicle's make-way
  moves ends when it starts a mission, or when it is idle where it blocks no wait *and may stay there*, off a service
  node; while the chain lasts, the nodes it made way from are no target of a make-way move, no rest target
  (`View.standard_target`, the areas of `NearestParking`), and no node a move may start from. `View.made_way_from(agv)`
  gives those nodes (the view's 26th query). A vehicle with a chain may therefore stay on a service node while a free
  rest node exists, when that node is one it made way from (the "no target" exception below); it keeps the chain until
  it starts a mission or rests elsewhere.
- **Service nodes and parking (§7.10 T12, T13; W56).** `clear_service_nodes` is gone. Under a controller that controls
  occupancy no vehicle may rest on a service node (every holder's service node and the nodes of the fleet's charging
  stations): the rest slot must move it, and when the controller has a rest slot, a vehicle left idle on one at the end
  of a round, or a `Stay` there, fails the run with `invalid_decision` (`stay_on_service_node`). Two exceptions: a
  vehicle for which the standard search finds no target stays (ruling 23 of the stage 2 result), and a vehicle whose
  last rest move ended at this instant without leaving its node is not failed at that instant (controller ruling,
  awaiting Davide's confirmation). The stock rest slots move a vehicle that must move whenever they are asked, answer
  `Wait(now + retry_after)` while it has no target and some vehicle is making progress, skip a vehicle whose rest move
  came back at this instant (`View.move_returned`), and move a vehicle whose charge is queued only off a service node,
  never to park (W62). Parking places are reserved at the decision, occupied on arrival and released when the vehicle
  leaves the node or the move ends elsewhere (W48); `ParkingArea.enter` is gone. The decision "after a charge on the
  way" of T12 and T13 no longer exists: a travel does not charge.
- **Stranded blockers (§7.9, §7.10).** The `STRANDED` state is removed (W17), and with it the stranded-blocker rules:
  the review a stranding triggered and the stranded case of the stuck rule. A vehicle in `CHARGING_WAIT`, or in
  `TRAFFIC_WAIT` without an open wait (a retry delay), has the disposition `IDLE` and may be asked to make way.
- **The travel executor (§8.1, §8.3).** `travel.py` serves any `TravelHost` and reads only its members. A router that
  finds no route raises `ValueError` naming the router (W42), after the battery check below; `NO_ROUTE` is removed, and
  so are `RETRY_FROM_CURRENT_POSITION` and `BATTERY_STRANDED`. A claim that leaves the vehicle waiting puts it in
  `TRAFFIC_WAIT` (W19); the controller gives it its travel state back when it ends the wait, right after
  `traffic.wait_ended`. The only interrupt left is the pre-emption of a rest or make-way move by a mission or a charge
  (W47): the move stops at `TravelExecutor.stop_node` and the new work starts there. Battery stop requests are gone.
- **No energy planning (§8.1 step 4, §8.3, §9.5; W17).** A run plans to its claim horizon whatever the battery: there is
  no energy horizon, no critical-battery stop and no diversion to a charger, and charging is the charging slot's
  decision before a mission or when a vehicle is idle. Each arc still drains on arrival and idle power still accrues
  lazily. Idle power, which 0.18.0 did not drain while a vehicle waited for a charging slot, now drains in
  `CHARGING_WAIT` too; only `CHARGING` stops it (W48). The default speed profile still slows a vehicle with its battery
  level (W60).
- **`RunFailure(deadlock)` (§7.8, §8.4; W8, W18).** A deadlocked set that no attempt breaks is no longer remembered and
  left standing: after `traffic.deadlock` with action `unresolved` the run fails with `RunFailure(deadlock)`, whose
  diagnosis names the vehicles of the set, what each holds and what its claim still needs, in vehicle id order, and the
  vehicles whose attempts were tried (`detail["victims_tried"]`). Nothing is released. The paragraphs on remembered sets
  and on the waits that opened into them no longer apply. A stuck wait is still a report, not a failure.
- **`RunFailure(battery_depleted)` (§8.4, §9.5; W8, W60).** A drain beyond the level fails the run at that event (an
  arc's arrival, an accrual of idle power, a phase of a service), with no clamping. A run that starts at rest with a
  level of 0, or with a level that does not cover the next arc, fails as it starts. Added during plan 1 (controller
  rulings, awaiting Davide's confirmation): an emptied battery also fails when a decision looks at the vehicle's route,
  whatever the router. A vehicle whose idle power has overdrawn its battery, or whose level is exactly 0, fails
  `battery_depleted` at the first request to move it (a make-way request, a travel that finds no route on either of its
  two no-route paths, the standard search for a rest move, `View.standard_target` and so the move off a service node of
  W62) and at the first route query about it (`View.route_cost`, `View.energy`, the fleet's route checks). One exception
  covers route queries only: a vehicle at exactly 0 on the node of a charging station of its fleet is not failed by a
  route query, which answers that no route leads from there to another node, under every router (it can charge where it
  stands); a request to move it fails. A vehicle that nothing looks at keeps the lazy rule and fails at its next
  accrual.
- **§8.4 termination.** The pending retry loop is gone: a request that no vehicle can serve stays open, and the dispatch
  slots skip it. The known limit of an order whose destination lies beyond a full charge is replaced by a
  `battery_depleted` failure.
- **§11 and §14.** The eight exclusive states of W19 replace the 0.18.0 states. The reason of `agv.routed` is the move's
  purpose (`rest`, `make_way`, `charging`) or `travel`; `clear_node` is gone. Removed with `FleetCoordinator`:
  `max_traffic_requeues`, `clear_service_nodes`, `best_bay`, `DispatchContext`, `RepositioningContext` and the other
  0.18.0 strategies; added: `TrafficWait`, `StayIdle`, `WaitOnly`, `GiveUp(retry_after)`, the two parameters of
  `StandardTrafficPolicy`, `Fleet.make_way` and `Coordinator.make_way`.
- **§17 (acceptance).** The traffic evidence, the §17 items, Appendix A and the lone-vehicle parity were run again on
  the reworked fleet: acceptance record, "Evidence", Task 20.

## Warehouse components amendment (2026-12-05)

The [warehouse design](2026-12-02-warehouse-design.md) (W16, W37, §5.6) and plan 2 of its work amend this specification
for staging rows. What follows states the rules of the code at the end of plan 2; the
[acceptance record](research/2026-12-02-warehouse-2-acceptance.md) holds the evidence (its "Lane evidence") and the
rulings made during the work. The traffic code (`ReservationController`, `TrafficNetwork`, the policies) is unchanged: a
lane is made of the existing zone, hold-back and service-node mechanisms.

- **Lane zones (§6.4, §7.2; W16, W37).** A row of a staging area is a chain of nodes: its start access node, the
  nodes of its positions and its end access node, each access node joined to an aisle at a junction outside the area. The
  network declares for each row one zone of capacity 1 with `hold_back` whose node members are exactly the row's nodes,
  access nodes included (the segments between consecutive row nodes may be members too). The companion's first draft put
  the zone over the positions only; with it the claim of the leg onto the access node carries the zone, a vehicle waiting
  for an occupied row stands on the junction, the row's only way out, and the wait ends in a deadlock (evidence: plan 2,
  Task 27, Step 1, `RunFailure("deadlock")` under `WaitOnly`). `StagingArea` refuses any other declaration at activation.
- **The junction as the waiting limit (D1, D2).** `TrafficNetwork._ahead` adds a held-back zone to the claim of leg `k`
  exactly when leg `k + 1` is in the same route and enters the zone, and no leg `0..k` of that route lies in the zone.
  With the access nodes in the zone the claim of the leg onto the junction carries it, so a vehicle waits on the node
  before the junction and the junction stays free. This holds only when the legs onto the junction and into the row belong
  to one travel, which the fleet layer ensures by composing the route (plan 2, Task 26; the routers know nothing of
  rows). A travel that starts on the junction claims the zone with its first leg and would wait where it blocks the way
  out, so a junction is a service node (D2) and no vehicle rests there. The rule keeps the waits for a row off the
  junctions in every case examined and in the stress, which checks it after every event; it does not establish it for
  every wait. A vehicle can wait on a junction for something else (in the stress, one that stepped aside along an aisle
  waits on a junction for the next aisle node), and while it does it blocks that row's way out.
- **Where a vehicle waits when junctions are consecutive.** The node before row `r`'s junction may be row `r - 1`'s
  junction: a vehicle waiting for row `r` then stands on the other row's way out. D1 keeps free the junction of the row
  waited for, not one that is the node before another row's junction; a layout with a node between consecutive junctions
  avoids it.
- **The step aside (§7.9, §7.10).** The standard search of a step aside is not an idle search, so it
  could choose a junction, a service node by D2, and the vehicle then waited on it for the row (ten violations in the
  first run of the stress). The search of a step aside by a vehicle whose travel has a tail leaves out the lane nodes and
  the two junctions of the row the tail enters (`Lane.junctions`, found from the tail and the host's graph); a travel with
  no tail searches as before. A first rule that left out every node joined to a lane node removed every in-aisle target
  from two-way aisles and turned resolvable deadlocks into failures, and was narrowed to this one. A reroute or a step
  aside is not offered while the vehicle stands inside a row (on its head or on the tail of its travel).
- **Two-way aisles (a limit).** Through traffic toward a vehicle that waits for a row on a two-way aisle closes a cycle:
  the waiter stands before the junction, the through vehicle takes the junction and waits for the waiter's node, the
  waiter waits for the row, and the vehicle in the row waits for the junction. Under `WaitOnly` the run fails
  `RunFailure("deadlock")` (`test_lanes.py::test_through_traffic_toward_a_waiter_on_a_two_way_aisle_closes_a_cycle`); the
  standard policy resolves it by a reroute. Aisles of one-way loops, with the rows the only two-way pieces, close no such
  cycle. In the lane stress every deadlock that involves a row under `WaitOnly` is in a world with two-way aisles. The
  plant's layout (plan 3) is to be checked against this limit.
- **No corridor through a row (§6.4).** Without a rule, a corridor would be derived over a row as over any chain between
  two ports, junction to junction. In the cases of §9 such a corridor changes nothing, because with D1's zone its claim
  from its port and the zone's held-back claim fall on the same leg. In the stress, under `WaitOnly`, a corridor that a
  vehicle keeps while it stands on a row's junction blocks the way out of a vehicle in the row by its other end, and some
  rows stayed held to the horizon (seed 9940056: 861.5 s with the corridors, none without). Davide ruled on 2026-12-05
  (warehouse design W67, ruling R1 of the acceptance record) for the remedy the design's §5.6 names: when it builds its
  `TrafficNetwork` at activation, the `ReservationController` passes the nodes of every lane of the live holders
  (`Holder.lanes()`) as `no_corridor`, and no corridor with one of them among its nodes, interior or port, is derived.
  Corridors that touch no row are unchanged, so a model without a staging area keeps its results; no layout-file field
  is added (files keep 1.0 and 1.1, W36) and bundles do not change. Because ports count, a corridor that touches a row only at a port is not derived
  either, and a chain through a row is dropped whole: when a row's junction has only two neighbours, the chain's
  stretch outside the row gets neither a corridor nor a zone, and two vehicles may meet head-on there (a known limit,
  ruling R11 of the acceptance record).
- **A row held by a vehicle with no mission.** The round does not fail it: a vehicle for which the standard search finds
  no node at the instant it becomes idle may stay, and the stock rest slots retry while some vehicle is busy outside a
  wait or ready, its mission about to start (W66 in part). A vehicle in the retry delay of a mission or a charge holds its row as well, and the rest slots leave it. The
  stress counts these episodes (`HELD_BOUND` = 60 s); on the final tree it found 21 in 21 `WaitOnly` runs of 2,000 worlds
  and none under the standard policy (27 in 27 and one in a second range), against 42 in 39 and one before R1 and W66
  in part, so `WaitOnly` still holds rows without a mission.
- **Evidence.** The cases of §9 (one vehicle for each lane, the way out held, two rows of one area, both sides at once,
  through traffic passing a junction while a vehicle waits for its row, the two-way cycle) are tests under both policies;
  two stresses of 2,000 random worlds each under both policies have no monitor violation (measured on `7dfd1933`, seeds
  9940000 and 9942000); the failure counts of the traffic
  evidence of the base are unchanged (`layout_safety.py --worlds 100`: 73 `deadlock` and 18 `battery_depleted`; W66 in part
  moves the traffic waits from 10,631 to 10,624 and the resolved deadlocks from 3,098 to 3,097). Figures and their commit are in the
  acceptance record.
