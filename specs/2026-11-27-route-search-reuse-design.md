# Routers that continue a search instead of repeating it

- **Status:** approved by Davide on 2026-11-27; implemented on this branch. Measured at `80310d5` in the first part of
  [the acceptance record](research/2026-11-27-route-search-reuse-acceptance.md) (before §12: the 8 simulated hours took
  1,986 s on the host strangelove and the target was missed, by P10 nothing was changed and the decision was Davide's)
  and, after §12 (E1 and E2; E1 replaces P3 in part), at the final head `dfd4bfd` in its second part, dated 2026-11-29.
  At `dfd4bfd`, against the baseline `ad27ede`: goal 2 is met (same routes: 29,400 runs, 15,790,943 requests, 0
  differences, seeds 9950000 to 9952999 with the variants on 9950000 to 9950299; same runs: 18,000 paired records
  identical, seeds 9950000 to 9952999; the benchmark's fingerprints equal at 86 of 86 slices; the safety monitor exits 0
  on seeds 100000 to 100999, 2000000 to 2000999 and 9950000 to 9950999), the acceptance of §12.3 is met (15,600 runs,
  696,380 idle searches, 0 differences from the single loop the search replaced, same seeds) and goal 3 holds except
  for `standard_target`, which §12 lifted. **Goal 1 is not shown on the workstation, which was not timed:** the 8
  simulated hours took 543.6 s and 541.8 s (9.06 and 9.03 minutes) on strangelove, against 10 minutes on the
  workstation; the confirmation, with its command and the fingerprint it must print, is open in the record's "Open for
  the maintainer". Approval is not verification evidence. He chose the approach (A plus C of §4) and the acceptance
  (§8) in conversation on 2026-11-27, and E1 and E2 (§12) on 2026-11-28; everything marked "call" in §9 is the author's
  and is his to overturn.
- **Baseline:** branch `feature/studio-map` at `ad27ede` (the head of the 0.18.0 stack: AGV traffic, layout-only
  models, Studio map). Part of the 0.18.0 release.
- **Branch:** `feature/search-performance`, from that baseline.
- **Adds to:** the [AGV traffic design](2026-11-21-agv-traffic-design.md) §10.1 and §10.2, which say nothing today
  about what a router keeps between requests: a paragraph and an amendment note. The costs of the idle search and
  of dispatch are stated in the guide (`docs/guides/intralogistics.md`), which is rewritten (§7).
- **Decision ids:** `P1` to `P19`, in §9.
- **Amended:** 2026-11-28, by the controller of the implementation, in §11: §8 point 4 and P8 (the load of the
  benchmark), §4 (the measured gain of the inner loop), §5.1 and §5.3 (graphs that are exactly a `LayoutGraph`; the
  numbers of a key; a request made from inside a search). None of §11 is confirmed by Davide yet. §12 is his
  decision of 2026-11-28 at the P10 stop (Assignment 2), in the release coordinator's wording with two corrections
  from the code that are the controller's and are marked there.
- **Builder check:** a reviewer read the first draft on 2026-11-27 as a builder would and checked it against the
  code. Its nine corrections are in the text (P15 to P19, §3, §5.1, §5.4) and its five questions are answered by
  P3, P5, P16, P17 and P18.

## 1. Outcome and boundaries

### 1.1 Intent

A model of 50 to 100 AGVs on a layout of a few thousand nodes must run fast enough to be used for a fleet-sizing
study. Davide accepted this target on 2026-11-27: 100 AGVs on a layout of about 2,500 nodes,
`ReservationController`, the default router, 8 hours of simulated time, at a load where the fleet is busy and
traffic waits occur, in at most 10 minutes of wall time on one core of the maintainer's workstation (an Apple
M4 Pro).

### 1.2 What was measured

Scratch benchmark at `ad27ede`, a 50 x 50 lattice (2,562 nodes) with 100 AGVs; timings from loaded machines,
so they are rough (raw outputs are kept outside the repository; §8.4 replaces them with a benchmark in it).

| Case | Wall seconds per simulated second | 8 hours |
|---|---|---|
| Target | 0.021 | 10 min |
| Free flow | 0.075 | about 36 min |
| Reservation control | 2.1 | about 17 h |

Under reservation control 97.7 % of the wall time is `standard_target` (the search for where an idle AGV goes),
which asks the router once per candidate node: about 2,500 calls of 1.8 ms per search, 4.3 s per search. In free
flow 94.8 % is `NearestIdleStrategy.select`, which asks the router once per idle AGV per output bay, and 3.2 % is
`best_bay`. Events, entity state and SimPy together are under 1 %; the controller outside the idle search is 0.2 %.
Inside a router call, most of the time is `graph.length` and `graph.arc_between` (four node hashes and two
dictionary reads per relaxed arc).

The idle search alone is therefore not enough: by the table's own figures the 2.3 % of the reservation run
outside it is about 23 minutes for 8 hours. That remainder is the dispatch and bay rankings measured in free
flow, which ask from the nodes where idle AGVs rest, so goal 1 depends on states being kept per origin across
decisions (§5.5) and on the faster inner loop, not only on one search per idle search.

An earlier read-only check found that one search from an origin, continued until every node is settled, gives
for each destination the same path and the same cost, bit for bit, as today's search that stops at that
destination, for `ShortestDistanceRouter` (Dijkstra), `FastestRouter` with and without a turning model and the
penalised search of `CongestionAwareRouter`; not for `ShortestDistanceRouter(algorithm="astar")`, whose
expansion order depends on the destination.

### 1.3 Goals

1. The target run of §1.1 within its time.
2. Every route a built-in router returns is the same as today: the same nodes and the same cost to the last bit,
   and `None` and exceptions in the same cases. Consequently every decision that reads a route is the same, and
   every fingerprint.
3. No change to the `Router` protocol, to `standard_target`, to the make-way and clearing rules, to dispatch
   strategies or to any caller of a router.

### 1.4 Non-goals

- A faster custom router. A router written by a user is called once per candidate as today and costs what it
  costs. The guide says how to get the same effect in a custom router (§7).
- The stuck-wait code of `reservation.py` (the cubic propagation and the check of waits with no review left). It
  took 0.0 % of the measured run. See P13.
- The pending-queue check with a custom dispatch strategy.
- Any change to what the idle search chooses. In particular the second search of make-way (the `roomy` fallback)
  stays; it becomes cheap because it asks from the same origin.

### 1.5 Anti-goals

- A route that differs from today's in any bit, even where the new one would be as good.
- A cache that returns an answer computed from inputs that have since changed.
- Memory that grows without bound with the length of a run.

## 2. Terms

A **search state** is what a Dijkstra search holds when it stops: the best cost per node (or per turning state),
the predecessor of each, the heap, and the set of nodes already popped. A search is **continued** when it resumes
popping from its saved state until a further destination is popped. A search continued to a destination has done
exactly the pops that today's search for that destination does, no more.

## 3. Why continuing is exact

Today's search for a destination pops in the order (cost, node id) and returns at the first pop of the
destination, with relaxation by strict `<`. The pops before that first pop do not depend on the destination. So a
search stopped at destination `a` and later continued to `b` is, pop for pop, today's search for whichever of the
two is popped later, and the path and cost read at the first pop of each are the ones today's separate searches
read: costs are non-negative, so the predecessor chain of a popped node never changes afterwards.

Two conditions make this hold. Today the destination is returned when popped, before it is expanded, so a state
records each node as "popped, not yet expanded" and expands it only when the search is continued past it. And a
callable that raises during an expansion leaves a state half relaxed: such a state is discarded, so that the next
request searches from the start and raises as today.

Two consequences matter for goal 2.

- **No leg is costed that today's code would not cost.** A search is never expanded beyond the farthest
  destination asked for. A user callable (`limits`, `travel_time`, `turn_time`, `corner_speed`) that raises for
  some leg raises for the same request as today. Callables are called fewer times, never for new arguments.
- **A* is excluded.** `ShortestDistanceRouter(algorithm="astar")` keeps today's code path, also as the base of a
  `CongestionAwareRouter`.

## 4. Approaches

- **A. Routers continue a search (chosen).** The built-in routers keep search states and answer `route()` from
  them. The protocol and every caller stay as they are; "one router call per candidate" stays true.
- **B. An optional single-source method on the protocol**, used by the idle search, dispatch and bay selection.
  Rejected: it changes the callers, which is the code where four earlier rulings were withdrawn after measured
  regressions; it changes a published statement; and dispatch needs the opposite direction (many origins, one
  destination), so it would need a second method.
- **C. A faster inner loop (chosen, together with A).** The search reads each neighbour and its arc length in one
  step instead of through `graph.length`. Not enough alone (an estimated 5 to 10 times), but it also speeds the
  routes of actual travel, A* and requests that cannot reuse a state.

Davide chose A plus C on 2026-11-27.

## 5. Design

### 5.1 What is kept, and its key

A state is kept per router object and per graph object, and only when all of these hold; otherwise the request
is searched as today:

- the graph was built by the layout (read-only, `LayoutGraph._layout_frozen`) and is exactly a `LayoutGraph`,
  not a subclass (P1; §11);
- the request's `avoid` is empty (P2): only reroutes use `avoid`;
- the view is exactly one of the two built-in views (the reservation controller's and the free-flow one), whose
  `length` and `speed_limit` read the graph alone. `TrafficView` is a protocol and a wrapped or custom view may
  answer differently, so it is never cached, and the direct arc read of §5.3 is not used for it (P15);
- the request's origin is the graph's own node object. Nodes compare by value, a route's first node is the
  request's origin object, and `_check_route` tests identity, so a state is keyed by the identity of the origin
  (P16).

The shortcut of `FastestRouter` for a request without an AGV or with `origin == destination` stays first, before
any sampling, stall check or state lookup, as today (such a request is routed by length, `avoid` ignored when
the two nodes are equal). The by-length states of a `FastestRouter` are its own, inside its bound: the
module-level `_BY_LENGTH` router keeps none (P17). `algorithm`, `wait_weight`, `horizon` and `base` are public
attributes that can be assigned after construction; a router reads them at each request as today and
`algorithm` is part of the key (P18).

| Router and case | A state is reused for requests with the same | Lives |
|---|---|---|
| `ShortestDistanceRouter("dijkstra")`; `FastestRouter` without an AGV | origin | as long as the graph |
| `FastestRouter`, profile with limits, no turning model | origin, `v_max` of the sampled limits | as long as the graph |
| `FastestRouter`, profile with limits, turning model | origin, heading at the origin, AGV type (identity), `v_max`, `accel`, `decel` | as long as the graph |
| `FastestRouter`, profile without limits | origin, heading if turning, AGV type (identity), `load_weight`, battery level | as long as the graph; in practice reused within one instant, since the level moves |
| `CongestionAwareRouter` with a penalty | not reused (§5.4) | — |

Where today's code samples the limits (once per request that reaches `_Timing`, through `checked_limits`), it
still does, and a stalled vehicle still has no route; the sampled values are part of the key, they are not cached
themselves. Keys compare numbers exactly, and a number is part of a key only when its type is exactly `float` or
`int`, with its type in the key; a request with any other number, or with a load or level of -0.0 for a profile
without limits, is searched as today (§11).

### 5.2 What a state answers

If the destination is not yet popped, the search is continued to it. The `Route` is then built from the state at
each request, a new object as today; routes are not kept, because a state per resting node with every route
built would cost about a megabyte each on the target layout (P3). The route's cost is computed as
today for each router: `graph.path_length` of the path (an `fsum`) for the shortest-distance router; the
accumulated cost at the pop for the fastest router; for a turning search the first popped state at the
destination, cut to a simple path by `_without_loops` and re-costed by `path_cost` when it repeats a node, exactly
as `_Timing.search` does now.

### 5.3 The inner loop

`shortest_path` and `_Timing.search` iterate a node's outgoing arcs once, reading neighbour and arc together, in
the graph's present neighbour order. Leg times of the fastest router are kept in the state (today's per-request
`_legs`). Whether nodes are replaced by integer indices inside the search is the builder's choice; the pop order
(cost, node id, and for turning the id of the node before) and every float operation stay as they are (P4).

As built: a search by time without a turning model keeps no leg times, because each leg is timed at most once
in a search's life; the turning search keeps them. A state is said in §5.1 to live as long as the graph: its
memory is given back at the router's next use after the graph is collected, not at the collection itself, and
always within the bound of §5.5.

### 5.4 The congestion-aware router

Its penalty reads the traffic now (`view.blockers`, `view.disposition`, `view.pending`, `view.mean_hold`) for the
requesting AGV. The controller's existing revision does not cover those reads: the end of a both-directions
state, a wait marked stopped and every change of an AGV's state are written without it, the last outside the
controller. A sound revision would need hooks in the AGV and the fleet. That is not done in this work: a request
that carries a penalty is searched as today, with the faster inner loop of §5.3 only, and the guide says so (P5).
Requests of this router without a penalty (no AGV, or `wait_weight` 0) go to the base and are reused there. The
target of §1.1 is on the default router and does not depend on this.

### 5.5 Memory

States are compact (arrays indexed by node, not dictionaries of nodes) and each router keeps at most a fixed
number of them, discarding the least recently used (P6). Dispatch asks from every node where an idle AGV rests,
so the default bound must exceed the number of such nodes on the target run with room to spare; the builder
measures the size of one state on a 2,562-node graph, sets the default from it (not below 512 states) and writes
both in the guide. The bound is a constructor argument of the two routers. Discarding a state never changes an
answer, only its cost.

### 5.6 What does not change

`Router`, `RouteRequest`, `Route`; `standard_target` and its callers; `ranking_route`, the dispatch and
repositioning strategies, `best_bay`, charger selection; the travel executor; `shortest_path`'s signature and
results for a caller outside the routers; subclasses that override `route` (they call the inherited one and
are counted per call as today); `agv.routed`; fingerprints, traces, pins and fixtures.

## 6. Purity

Reuse rests on what the guide already requires: `route` changes no state, and `limits`, `depletion_fn`,
`corner_speed` and `turn_time` are pure. `travel_time` of a profile without limits is added to that list (P7); it
is the only new requirement on user code, and a profile that breaks it is already unsound for rankings.

## 7. Documentation

The intralogistics guide's section on the cost of the idle search and of dispatch is rewritten with the new
measurements; it says that built-in routers continue a search, what that needs from user callables, the memory
bound, that A* and requests with `avoid` do not benefit, and how a custom router can do the same (keep its own
state keyed by origin). The changelog's 0.18.0 entry gets one line. The traffic design gets its amendment note.

## 8. Acceptance

1. **Same routes.** A test oracle keeps today's search code (the search functions of `routing.py` at the
   baseline, copied unchanged) under `tests/`. A checking router calls both for every request and fails on any
   difference in nodes, cost bits, `None` or exception. The oracle stays in the suite on a small sample (about 50
   worlds, sized to the suite's time); the acceptance run, recorded once, is at least 3,000 random worlds of
   `tests/intralogistics/random_worlds.py` on seeds not used before (from 9920000 up; the seeds used so far are
   listed in the layout-only acceptance record), under both controllers and the three routers, and a short span
   of the large benchmark. Variants the generator does not draw (A*, one router shared by two fleets, a turning
   model, a profile without limits, a wrapped view, an origin that is an equal copy of a node) are imposed from
   outside the draw, so that no existing seed changes (P19). A scenario that makes the turning search cut a loop,
   and one in which a callable raises part-way through a search, are included by construction.
2. **Same runs.** No pinned fingerprint, fixture or digest moves. Paired runs of the base against the head on
   those worlds give identical records. The large benchmark with `env.enable_digest()` gives the same fingerprint
   at the base and at the head, per router, on a span the base can finish.
3. **The safety monitor** (`benchmarks/layout_safety.py`) stays clean on both recorded ranges (seeds 100000 to
   100999 and 2000000 to 2000999) and on the fresh worlds.
4. **The benchmark.** `benchmarks/large_fleet.py`: a seeded world of about 2,500 nodes and 100 AGVs built
   through the layout, with one-way aisles and cross-aisles, two-way spurs to the bays, parking and charging,
   and an order stream calibrated under reservation control: the largest rate, in whole orders per AGV per
   hour, at which the queue of pending orders stays bounded for the 8 hours (below the fleet size at the end of
   every simulated hour), less one step (P8, amended: §11). The fleet's busy share at that rate is recorded
   under reservation control and in free flow. The world is valid only if the fleet keeps up with the orders
   for the 8 hours and deadlocks are occasional; a world that seizes, or whose queue grows without end, is
   recalibrated, not measured. The 8-hour run under reservation control with the default router takes at most 10
   minutes on one quiet core of the workstation. The other two routers and free flow are measured and recorded,
   without a limit. It is not a CI gate (P9); a run of a few simulated minutes is a test, for the code path only.
5. **Memory** of the target run, peak, recorded, with the bound of §5.5 in force.
6. Suite, lint, types, docs build, PyPy and CPython 3.11 lanes, the overhead gate, as for every branch of this
   release.

If the target of point 4 is missed with points 1 to 3 met, the work stops there with a profile of what remains,
and Davide decides (P10). No further change is made to reach it.

## 9. Decisions

Davide's: the target (§1.1); approach A plus C; one-way lanes in the benchmark; acceptance as §8.1, §8.2 and the
target.

Calls of the author:

- **P1** Only layout-built graphs are cached. A hand-built graph can be mutated, and nothing tells the router.
- **P2** A request with `avoid` is not cached.
- **P3** Routes are rebuilt from the state at each request and not kept (memory).
- **P4** Indices inside the search are allowed if pop order and float operations are unchanged.
- **P5** A request of the congestion-aware router that carries a penalty is not reused in this work; it gains
  the faster inner loop only. Reuse there needs a traffic revision with hooks outside the controller, a work item
  of its own.
- **P6** A bounded number of states per router, least recently used discarded, the bound a constructor argument.
- **P7** `travel_time` joins the callables that must be pure.
- **P8** The benchmark world's shape and calibration (the calibration amended on 2026-11-28: §11).
- **P9** The 8-hour run is not a CI gate.
- **P10** A missed target stops the work for a decision.
- **P11** The state lives in the router object, per graph, not in the view or the fleet: a router shared by two
  fleets on one graph then shares it, which is exact because the keys carry everything a route depends on.
- **P12** Reuse is exact across simulated time for the keys of §5.1 marked "as long as the graph", because
  nothing in those searches reads the clock or the traffic.
- **P13** The stuck-wait code is not touched in 0.18.0. It was 0.0 % of the measured run, it was rewritten two
  days before this design, and its known cost (about 12 ms per controller entry at 160 sleeping waits) appears
  only in a jam. The benchmark of §8.4 records the number of sleeping waits so that the question can be reopened
  with a measurement.
- **P14** Measurements may be taken on another machine and converted with a calibration run; the 10-minute
  figure is confirmed on the workstation itself, quiet, before the acceptance record is written.

- **P15** Only the two built-in views are cached.
- **P16** A state is keyed by the identity of the origin node, and only the graph's own node objects are cached.
- **P17** `_BY_LENGTH` keeps no state; a `FastestRouter` keeps its own by-length states.
- **P18** Public settings are read at each request; `algorithm` is in the key.
- **P19** Variants are imposed on the random worlds from outside the draw.

## 10. Left to the builder

The data layout of a state; where the faster adjacency is built and kept; the default bound within §5.5; the
benchmark world's exact shape within P8; how the oracle is wired into the random-world harness.

## 11. Amendments

**2026-11-28, the load of the benchmark (§8 point 4, P8).** The first text calibrated the order stream in free
flow, to a fleet busy 60 to 80 % of the time. Task 2 of the plan built the world and measured it at the baseline
(50 x 50, one-way rows and columns, 100 AGVs, on the host strangelove). At 18 orders per AGV per hour the fleet is
busy 71 % of the time in free flow and keeps up. Under reservation control the same world completes about 0.33
orders per second against 0.5 submitted, in five layouts of the one-way family and at every rate from 13 to 18;
1,800 simulated seconds at rates 13, 14, 16 and 17 with a cross-aisle every seventh column complete 466, 481, 492
and 492 orders. After 8 hours at rate 18, 4,754 orders are pending. Reservation control lengthens both legs of an
order, by about 35 s each at this load (traffic waits, a tenth of the AGVs' time, explain about 30 s per order; more
than half of the waiting is on the border lanes, where every bay is), and it is slower already while idle AGVs
remain, so rate 18 is near what the fleet can carry before any queue forms. Once no AGV is idle an order goes to
the AGV that finishes next, not to the nearest, and the empty leg grows from 26 s to 133 s (98 s in a free-flow
world driven past its own capacity). The review of Task 2 reproduced these figures with a run and a diagnostic of
its own and found no defect of the world or of the order stream. From about 450 simulated seconds on no AGV is idle,
the idle search of §1.2 does not run, and the unchanged baseline finishes the 8 hours in 1,005 s on that host. A
target measured there is met without this work and says nothing about a run in which the fleet keeps up, which is
the run §1.1 is about and the one §1.2 measured.

The load is therefore calibrated under reservation control, to the largest rate the fleet sustains less one
step, and the band of 60 to 80 % is no longer a condition: the busy share at the calibrated rate is recorded. The
stable regime cannot be run at the baseline in a practical time, so the calibration is made on the first head
that continues a search (the routes, and so the world's behaviour, are the baseline's by goal 2), and the
baseline fingerprints are taken at the calibrated rate on spans the baseline can finish. The saturated run is
kept in the acceptance record as a second line. Goals 1 to 3 and decisions P1 to P7 and P9 to P19 are unchanged.

**2026-11-28, the estimate of §4 C.** Task 3 measured the faster inner loop alone on the host strangelove: a fixed
set of route requests takes 0.66 of the baseline's time with the shortest-distance router, 0.84 to 0.89 with the
fastest router and 0.88 with the congestion-aware router, and the benchmark's runs take 0.74 to 0.95 of the
baseline's wall time with equal fingerprints. That is 1.1 to 1.5 times, not the 5 to 10 times §4 estimated; the
searches that are not continued still hash nodes for their costs and predecessors. No decision changes.

**2026-11-28, graphs that are not exactly a `LayoutGraph` (§5.1, §5.3).** The review of Task 3 showed that reading
a node's arcs directly changes the routes on a subclass of `LayoutGraph` that overrides `neighbors` or `length`,
and raises on an object that only behaves like a graph; nothing in the repository is either, but goal 2 and §5.6
keep their results. The direct arc read of §5.3 and the kept states of §5.1 therefore apply only to a graph whose
type is exactly `LayoutGraph` (a subclass sealed by the layout's factory is frozen too, so the flag alone is not
enough); any other graph is searched through `neighbors` and `length` as before.

**2026-11-28, the numbers of a key and a request made from inside a search (§5.1, §3).** The review of Task 5
showed three things the first text did not cover. A key built from any number would answer a `Decimal` where the
baseline raises and a single-precision value with other bits, so a guard is needed; a guard that admits only
`float` drops every kept search for the library's own trapezoidal profile given an integer deceleration. A number
is therefore part of a key when its type is exactly `float` or exactly `int` (an `int` no larger than 2 ** 53),
and the types are in the key, so that 1 and 1.0 never share a state. The two zeros compare equal but a pure
`travel_time` may tell them apart, so a load or a level of -0.0 is not kept for a profile without limits. And a
user callable that asks the same router during a search would continue the state it is being called from: a state
is taken out of the store while it is continued and returns only after a normal return, which also discards it
when the continuation raises.

## 12. Assignment 2: the cost of a route is kept, and the idle search stops at the first candidate that passes

Davide read the figures of the P10 stop on 2026-11-28 (the 8 hours in 1,958 s on the host strangelove; the idle
search still about nine tenths of the run; about a quarter of the run in the route's cost; about two thirds of the
idle search in the per-candidate checks of its caller) and decided that 0.18.0 goes further, by E1 and E2 below.
This lifts goal 3 for `standard_target` only and replaces decision P3 in part. Everything else of this design
stands, P10 included: if the target is missed again, the work stops with a profile.

### 12.1 E1: a kept search remembers the cost of each route it has answered

For a destination already answered, `ShortestDistanceRouter` returns the cost it computed the first time
(`graph.path_length` of the same path, the same float) instead of summing again: one float per node per state, so
a by-length state grows by 8 bytes per node and the memory figures of §5.5 and of the docstrings are measured
again. The path is still built per request and a new `Route` is returned. `FastestRouter` already has its cost from
the search; if building the path or re-costing a loop-cut route shows in the profile, the same rule applies to it.
Exactness as before: the oracle of Task 1.

### 12.2 E2: the idle search examines candidates in ranked order

`standard_target` keeps its signature, its documented rule and its result. It runs in two passes.

- **Pass 1**, over `view.graph.nodes` in order, exactly as today up to and including the router call: the cheap
  filters (origin, full, exclude, rank, excluded and roomy, free slots, concerned routes, pending claims on the
  node), then `fleet.router.route(...)` with today's request. The router is still asked once per candidate, in
  today's order, with today's requests: the guide's statement, custom routers and the tests that count requests
  are untouched. A candidate with a route is kept with its key `(rank, route.cost, node.id)`.
- **Route validation in pass 1.** When `type(fleet.router)` is exactly one of the three built-in routers and the
  view's graph is the fleet's graph object, `_check_route` is not called in pass 1: such routes are paths of the
  graph's own nodes and arcs by construction, which a test over the random worlds shows and the docstring states.
  For any other router, or a view that shows another graph, `_check_route` is called in pass 1 for every
  candidate, as today, so an invalid route raises as today.
- **Pass 2**, over the kept candidates in increasing key: `_check_route` if pass 1 did not call it, then the two
  `idle` filters on the last leg (`view.resources`, `view.blockers`), then
  `view.admissible(agv, controller.next_claim(agv, route.nodes, 0))`. The first candidate that passes is returned;
  None if none passes.
- **Why the result is the same.** Today's result is the candidate of least key among those that pass every
  filter, and keys are distinct because node ids are. The filters of pass 2 read the controller and the fleet and
  change nothing, and the search runs inside one instant.
- **Costs that do not order.** Today's loop compares keys only among the candidates that passed every filter;
  the ranked pass orders every routed candidate. If the cost of any kept candidate is NaN, or is not exactly a
  `float` or an `int` (a custom router may return anything; a subclass of either does not count), the candidates
  are not ordered: the filters are applied to them in node order and the least key among those that pass is kept,
  with exactly the comparisons today's loop makes. (The router has been asked for every candidate by then, so
  today's loop itself could run only by asking it twice. This corrects the first wording, "runs today's single
  loop".) Today's function stays under `tests/` as the oracle.
- **What a user can observe.** `priority_fn` of the controller, the view's reads and `next_claim` are called for
  fewer candidates and, in a run where no user code raises, never for one that today's loop does not reach. With a
  router that is not built in, every router call of a search now comes before its first filter call, and
  `route.cost` is read for every routed candidate. If today some candidate reaches the
  admissibility test, so does the ranked pass, since it stops only at a candidate that passed it. With a built-in
  router `_check_route` runs only on examined candidates.
- **Exceptions (a correction of the first wording, from the code).** Today's loop runs the filters of pass 2 for
  every routed candidate, so user code reached from them (a `priority_fn`, a custom view or controller) that raises
  for one candidate raises from the search whatever the others do. The ranked pass raises only if it examines that
  candidate before one that passes. A run in which no such callable raises is identical; a run in which one raises
  may now continue where it raised before, and where both raise, the candidate involved and, with a router that is
  not built in, the exception itself may differ (the router's, or the invalid route's, instead of a filter's). The
  converse also occurs: today's loop stops at the first candidate in node order whose check raises, so a ranked
  search that does not raise there goes on to candidates today's loop never reached. The checking wrapper of the
  acceptance therefore compares results in runs without raising callables and asserts nothing about calls when
  one raises.
- **Purity (a requirement the review of Task 8 added, by measurement).** The user code the per-candidate checks
  reach — a controller's `priority_fn`, the reads of a custom view or controller — must be a pure function of the
  model's state, as §6 requires of the routers' callables. A `priority_fn` that draws from a random generator of
  its own gave a different run in 40 of 60 random worlds, with no exception anywhere, because it is called fewer
  times. A function of the AGV alone is safe: the ranked search calls it for an AGV exactly when today's loop
  calls it at least once.
- **Not changed:** every caller of `standard_target`, the make-way fallback (two searches), `fleet.py`,
  `reservation.py`, the rules of the traffic design's §7.9 and §7.10.

### 12.3 Acceptance of E2, in addition to §8

A frozen copy of today's `standard_target` under `tests/` as an oracle; a checking wrapper that, at every call of
the search in a run, calls both and fails on a different node or a different exception type; at least 3,000 fresh
random worlds under `ReservationController` and the three routers with 0 differences and the number of compared
searches recorded, with how many returned None, how many took the path of costs that do not order and how many
used each purpose; the imposed variants of Task 1 plus a custom router that returns an invalid route for one
candidate (raises as today) and a `priority_fn` that counts its calls (fewer, never for a new argument); paired
records base against head identical; benchmark fingerprints equal on every row; both safety ranges clean. The
traffic design's §7.9 gets one sentence (the order in which candidates are examined is not specified; the result
is) and the guide's section on the idle search is rewritten from measurements.

### 12.4 Tasks

Task 7 is E1; Task 8 is E2; Task 9 repeats the acceptance of the whole branch at the final head (§8.1 to §8.6
and §12.3), measures the 8-hour target with a profile and writes the second part of the acceptance record, the
guide, the changelog line and the sentences of the traffic design.

