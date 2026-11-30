# Routers that continue a search: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The built-in routers keep the state of a search per origin and continue it for another destination, and
the search's inner loop reads neighbour and arc length in one step, so that 100 AGVs on about 2,500 nodes run 8
simulated hours in 10 minutes, with every route unchanged to the last bit.

**Architecture:** A new module holds the continued searches and a bounded store of them; `routing.py` asks the
store when a request is eligible and falls back to today's functions otherwise. Today's search code is frozen
under `tests/` as an oracle, and a checking router compares the two on every request. A benchmark in
`benchmarks/` builds the target world.

**Tech Stack:** Python 3.11 to 3.15 and PyPy 3.11, SimPy, pytest, uv. No new dependency.

**Spec:** `specs/2026-11-27-route-search-reuse-design.md` (decisions P1 to P19). Read it whole before any task.

## Global Constraints

- Every route of a built-in router keeps its nodes, its cost to the last bit, and its `None` and exception cases.
  No pinned fingerprint, fixture, digest or snapshot is re-pinned by this plan; a pin that moves is a defect.
- Not changed: `Router`, `RouteRequest`, `Route`, `standard_target` and its callers, `ranking_route`, dispatch and
  repositioning strategies, `best_bay`, charger selection, the travel executor, `reservation.py`,
  `shortest_path`'s signature.
- A request is reused only if: the graph is layout-built (`_layout_frozen`); `avoid` is empty; the view's type is
  exactly `ReservationView` or the free-flow view (find the two classes in `traffic_view.py` and `traffic.py`);
  the origin `is` the graph's own node object. Otherwise today's path, with the faster loop where the view is
  built-in.
- `ShortestDistanceRouter(algorithm="astar")` and every request of `CongestionAwareRouter` that carries a penalty
  are never reused.
- Pop order (cost, node id, and for turning the id of the node before), strict `<` relaxation and every float
  operation stay as they are.
- A state whose continuation raised is discarded before the exception leaves the router.
- Conventional commits, signed by the host key, each ending with the session trailer of the session that makes
  it. Linear history. No merge, no tag, no version change, no push unless the controller's brief says so.
- Nothing about deadlines, venues or papers anywhere in the repository. Plain prose in all text.
- Timings are taken one run at a time on a quiet machine and state the machine and its load. Measurements may run
  on the host `strangelove` from a `git archive` copy of a commit; commits are made only on bigboss.
- Fresh random-world seeds start at 9920000. Seeds already used are listed in
  `specs/research/2026-11-23-layout-only-models-acceptance.md`; 9900000 to 9910299 are also used.

## Review Focus

1. A request whose origin is an equal copy of a graph node (not the graph's object): it must be searched as
   today, and `_check_route` must behave as today. Test in Task 4.
2. A router object shared by two fleets, or by two environments, on different graphs: states must not cross
   graphs, and a graph that is garbage-collected must free its states. Test in Task 4.
3. A user callable (`turn_time`, `corner_speed`, `travel_time`, `limits`) that raises for one leg: the request
   that reaches that leg raises as today, and so does the same request repeated. Test in Task 5.
4. A battery level, load or heading that differs between two requests from one origin under `FastestRouter`: the
   second must not be answered from the first's state. Test in Task 5.
5. More distinct origins than the bound: answers stay equal while states are discarded, and memory stays bounded.
   Test in Task 4.

---

### Task 1: The oracle and the checking router

**Files:**
- Create: `tests/intralogistics/route_oracle.py`
- Create: `tests/intralogistics/test_route_oracle.py`

**Interfaces:**
- Produces: `oracle_route(router, request, view) -> Route | None` (today's answer for any built-in router,
  computed only with code inside `route_oracle.py`); `class CheckingRouter` wrapping a built-in router, with
  `route(request, view)` that calls both, raises `AssertionError` naming the request on any difference in nodes
  (by identity), `cost` (compared with `struct.pack("d", ...)`), `None`, or exception type and message, and
  otherwise returns the router's own answer; `CheckingRouter.calls: int`; `checked_worlds(seeds, *, variants)`,
  a helper that runs random worlds with every fleet's router wrapped.

- [ ] **Step 1:** Copy into `route_oracle.py`, unchanged except for names, the baseline's `shortest_path`,
  `_leg_filter`, `_Timing`, `_without_loops`, `_Congestion` and the three `route`/`_route` bodies from
  `src/simulatte/intralogistics/routing.py` at `ad27ede`. The file must not import them from `routing.py` (it may
  import `Route`, `RouteRequest`, `checked_limits`, `checked_turning`, `cannot_move`, `arc_direction`,
  `heading_change`). Header comment: frozen copy, never edited to follow `routing.py`.
- [ ] **Step 2:** Write `CheckingRouter`. A `CongestionAwareRouter` is wrapped whole; its `base` is not wrapped.
- [ ] **Step 3:** Write `checked_worlds` on top of `tests/intralogistics/random_worlds.py` (`world_spec`,
  `run_world`), wrapping routers from outside the draw so that no seed's record changes; assert that the
  `RunRecord` with wrapping equals the one without for 5 seeds.
- [ ] **Step 4:** Tests: 50 worlds (seeds 9920000 to 9920049), both controllers, three routers, 0 differences
  and `calls > 0` per run; and the imposed variants of spec §8.1 each on 5 worlds: A*, one router shared by two
  fleets, a turning model (`turn_time` and `corner_speed`), a profile without limits, a wrapped view, an origin
  that is an equal copy of a node. Hand-built: a turning search that cuts a loop (a `turn_time` that makes a
  walk returning to a node cheaper), asserting the oracle's route has no repeated node.
- [ ] **Step 5:** Mutation check, recorded in the report, not committed: change one float operation and one tie
  order in `routing.py` in turn and show that the 50-world test fails for each.
- [ ] **Step 6:** Run the two test files and the full suite; commit
  `test(intralogistics): an oracle of today's route searches and a router that checks against it`.

### Task 2: The benchmark of the target run

> **Amended 2026-11-28** (design §11). Steps 2, 3 and 5 are done in two parts. With this task: the benchmark, its
> test, a provisional rate and a provisional baseline record. After Task 4, on its head: the rate is calibrated
> under reservation control (the largest rate at which the pending queue stays bounded for 8 hours, less one
> step), the validity counts of Step 3 are taken over the 8 hours, and the baseline record of Step 5 is taken at
> the calibrated rate from a tree with the baseline's `src`.

**Files:**
- Create: `benchmarks/large_fleet.py`
- Create: `tests/intralogistics/test_large_fleet_benchmark.py`
- Modify: `CLAUDE.md` (the `benchmarks/` line)

**Interfaces:**
- Produces: `build_world(env, *, grid=50, agvs=100, rate, controller="reservation", router="default", seed=1) -> World`
  and a command line `python benchmarks/large_fleet.py [--grid N] [--agvs N] [--rate R] [--controller
  reservation|free] [--router default|astar|fastest|congestion] [--until S] [--slice S] [--budget WALL_S]
  [--digest] [--profile FILE]` that prints per slice and at the end: simulated time reached, wall time, events,
  orders submitted, completed and pending, traffic waits, stuck waits, deadlocks, make-way moves, the largest
  number of waits open at once, AGVs stranded, fleet utilisation, peak resident memory, and the fingerprint with
  `--digest`. Exit status non-zero when a run is cut by `--budget`.

- [ ] **Step 1:** Start from the scratch script `/Users/davide/Developer/simulatte/.superpowers/sdd/coordinator/perf/bench_large.py`
  (its world, order stream, slicing and budget alarm) and from spec §8.4 and P8. Change the network to one-way
  aisles alternating in direction and one-way cross-aisles alternating in direction, with two-way spurs to the
  bays, built through `env.layout.set_network(...)`; warehouses on the border, parking areas and chargers as in
  the scratch script unless they obstruct the one-way flow.
- [ ] **Step 2:** Calibrate `rate` in free flow so that fleet utilisation is between 0.60 and 0.80 over one
  simulated hour, and make it the default. Record the calibration runs in the report.
- [ ] **Step 3:** Validity at the baseline under reservation control over the longest span the budget allows (20
  wall minutes): orders complete in every slice, no AGV stranded, deadlocks per simulated minute and unresolved
  deadlocks reported. If deadlocks exceed one per simulated minute or any stay unresolved, change the layout
  (more one-way discipline, fewer two-way arcs), not the load, and repeat. Report what was changed.
- [ ] **Step 4:** Test: a 12 x 12 world with 10 AGVs runs 120 simulated seconds under both controllers,
  completes at least one order, and two runs with one seed give one fingerprint.
- [ ] **Step 5:** Baseline record for Task 6, in the report: for each router, the fingerprint (`--digest`) of the
  50 x 50, 100-AGV world at the longest simulated span the baseline finishes in 15 wall minutes (find it; expect
  a few simulated minutes), with the exact command. Free flow: 1 simulated hour.
- [ ] **Step 6:** Suite, lint, types; commit `feat(benchmarks): a 100-AGV, 2,500-node world with one-way aisles`.

### Task 3: The inner loop

**Files:**
- Modify: `src/simulatte/intralogistics/graph.py` (`LayoutGraph`)
- Modify: `src/simulatte/intralogistics/routing.py` (`shortest_path`, `_Timing.search`, `_Timing.leg`)
- Test: `tests/intralogistics/test_graph.py`, `tests/intralogistics/test_routing.py`

**Interfaces:**
- Produces: `LayoutGraph.outgoing(node: Node) -> tuple[tuple[Node, Arc], ...]`, the arcs leaving `node` in the
  order of `neighbors(node)`; empty for a node outside the graph; computed once per node for a layout-built
  graph and on each call otherwise.

- [ ] **Step 1:** Tests for `outgoing`: order equals `neighbors`; lengths equal `length(u, v)` by `is`-identical
  arcs; a graph built by hand and then extended shows the new arc; a node outside the graph gives `()`.
- [ ] **Step 2:** Implement `outgoing`.
- [ ] **Step 3:** In `shortest_path`, iterate `graph.outgoing(node)` and take `arc.length` when `weight` is None.
  In `_Timing.search` and `_Timing.leg`, when `type(view)` is a built-in view, read length and speed limit from
  the arc; for any other view keep `view.length` and `view.speed_limit`. Nothing else changes.
- [ ] **Step 4:** Task 1's tests pass unchanged; the full suite passes with no pin moved.
- [ ] **Step 5:** Measure with `benchmarks/large_fleet.py` at Task 2's spans, baseline against head, one run
  each: wall time and equal fingerprints for the four routers and free flow. Report the ratios.
- [ ] **Step 6:** Commit `perf(intralogistics): a route search reads a neighbour and its arc in one step`.

### Task 4: Continued searches by length

**Files:**
- Create: `src/simulatte/intralogistics/route_search.py`
- Modify: `src/simulatte/intralogistics/routing.py` (`ShortestDistanceRouter`, `FastestRouter` for requests
  routed by length, `_BY_LENGTH`)
- Test: `tests/intralogistics/test_route_search.py`

**Interfaces:**
- Produces, in `route_search.py`:
  - `class LengthSearch`: `__init__(graph, origin)`; `reach(destination: Node) -> tuple[Node, ...] | None`, the
    path today's `shortest_path(graph, origin, destination)` returns, continuing the search as far as needed;
    arrays indexed by node position in `graph.nodes`.
  - `class SearchStates`: `__init__(max_states: int)`; `get(graph, key: tuple, make: Callable[[], S]) -> S`,
    least recently used discarded beyond `max_states` counted over all graphs; `discard(graph, key)`;
    `__len__`; states of a graph are dropped when the graph is collected (weak reference to the graph).
  - `reusable(graph, request: RouteRequest, view) -> bool`, the four conditions of Global Constraints.
- Produces, in `routing.py`: `ShortestDistanceRouter(algorithm="dijkstra", *, max_states=DEFAULT_MAX_STATES)`
  and `FastestRouter(*, max_states=DEFAULT_MAX_STATES)`; `DEFAULT_MAX_STATES` set in Step 5, not below 512.
  `max_states=0` turns reuse off.

- [ ] **Step 1:** Tests of `LengthSearch` against the oracle on graphs from 200 random worlds: for every origin,
  destinations asked in random order, in increasing and in decreasing distance, and each asked twice; equal
  paths by identity; an unreachable destination gives None before and after other requests; the destination
  equal to the origin.
- [ ] **Step 2:** Tests of `SearchStates`: the bound; least-recently-used order; two graphs; a graph deleted
  frees its states (`gc.collect()` and `len`); `max_states=0`.
- [ ] **Step 3:** Tests of eligibility through the routers with `CheckingRouter`: `avoid` non-empty, a hand-built
  graph, a wrapped view, an origin that is an equal copy (Review Focus 1), A*, `algorithm` reassigned after
  construction, a router shared by two fleets and by two environments (Review Focus 2), more origins than the
  bound (Review Focus 5). Each asserts equality with the oracle and, by `len(router._states)` or an equivalent
  the implementer exposes for tests, whether a state was used.
- [ ] **Step 4:** Implement. The route's cost stays `graph.path_length(path)`; a `Route` is built per request.
  `FastestRouter` keeps its own by-length states and `_BY_LENGTH` is constructed with `max_states=0`; the
  shortcut for `agv is None or origin == destination` stays the first statement of `FastestRouter._route`.
- [ ] **Step 5:** Measure one state's size on the 2,562-node graph (`tracemalloc`) and the number of distinct
  origins asked in one simulated hour of the benchmark; set `DEFAULT_MAX_STATES` to cover them at least twice
  and not below 512; report the memory at the bound.
- [ ] **Step 6:** Task 1's tests, the full suite with no pin moved, and the benchmark of Task 2 at its spans:
  equal fingerprints, wall times reported for the default router and free flow.
- [ ] **Step 7:** Commit `perf(intralogistics): the shortest-distance router continues a search from an origin`.

### Task 5: Continued searches by time

**Files:**
- Modify: `src/simulatte/intralogistics/route_search.py`
- Modify: `src/simulatte/intralogistics/routing.py` (`FastestRouter._route`, `_Timing`)
- Test: `tests/intralogistics/test_route_search.py`, `tests/intralogistics/test_routing.py`

**Interfaces:**
- Consumes: `SearchStates`, `reusable`, `LayoutGraph.outgoing`.
- Produces: `class TimedSearch` (no turning model): `reach(destination) -> tuple[tuple[Node, ...], float] | None`,
  today's `shortest_path(..., weight=timing.leg)` answer; `class TurningSearch`: `reach(destination) ->
  tuple[tuple[Node, ...], float] | None`, today's `_Timing.search` answer including the loop cut and `path_cost`.
  Both hold the leg times they computed. Keys, exactly as the spec's §5.1 table:
  `("timed", id(origin), v_max)`; `("turning", id(origin), heading, id(agv_type), v_max, accel, decel)`;
  without limits `("profile", id(origin), heading or None, id(agv_type), load_weight, level)`.

- [ ] **Step 1:** Tests against the oracle, on graphs of 200 random worlds, for: a profile with limits and no
  turning model; with `turn_time`; with `corner_speed`; with both; a profile without limits; destinations in the
  three orders of Task 4 and repeated; the hand-built loop-cut scenario of Task 1 with destinations asked before
  and after the node where the loop pays.
- [ ] **Step 2:** Tests of keys (Review Focus 4): two requests from one origin that differ only in battery level
  with a level-dependent `limits`, only in `load_weight`, only in heading, only in AGV type with equal numbers:
  each pair equals the oracle; a stalled vehicle has no route before and after a moving one from the same origin.
- [ ] **Step 3:** Tests of exceptions (Review Focus 3): a `turn_time` that raises for one angle, a
  `travel_time` that returns NaN for one length, a `limits` that returns a negative `decel`: the first request
  that reaches it raises the oracle's exception, the same request repeated raises it again, and a request that
  does not reach it is answered as the oracle answers.
- [ ] **Step 4:** Implement. `checked_limits` is called per request exactly where today's code calls it; the
  state is discarded in an `except BaseException` that re-raises.
- [ ] **Step 5:** `CongestionAwareRouter`: confirm by test that a request with a penalty creates no state in its
  base and that one without a penalty (no AGV; `wait_weight` 0) is answered by the base and equals the oracle.
- [ ] **Step 6:** Task 1's tests, the full suite with no pin moved, the benchmark with `--router fastest` and
  `--router congestion` at Task 2's spans: equal fingerprints, wall times reported.
- [ ] **Step 7:** Commit `perf(intralogistics): the fastest router continues a search from an origin`.

### Task 6: Acceptance, documentation and the record

**Files:**
- Create: `specs/research/2026-11-27-route-search-reuse-acceptance.md`
- Modify: `docs/guides/intralogistics.md` (the section on the cost of the idle search and of dispatch, and the
  list of callables that must be pure), `CHANGELOG.md` (one line under 0.18.0, no date change),
  `specs/2026-11-21-agv-traffic-design.md` (a paragraph in §10.1 and §10.2 and an amendment note),
  `specs/2026-11-27-route-search-reuse-design.md` (status), `CLAUDE.md` (Routing line)

- [ ] **Step 1:** Same routes: `checked_worlds` on seeds 9921000 to 9923999 (3,000 worlds), both controllers,
  three routers, plus each imposed variant on 300 of them; 0 differences; total checked calls recorded.
- [ ] **Step 2:** Same runs: paired records of the baseline `ad27ede` against the head on the same 3,000 worlds
  (a `git archive` copy of each; `reviewer-scratch-a3-T1i/scripts/measure.py` and `pair.py` under
  `/Users/davide/Developer/simulatte/.superpowers/sdd/2026-11-23-layout-only-models/` are a working starting
  point): identical in every pair. `benchmarks/layout_safety.py` on 100000 to 100999, 2000000 to 2000999 and
  9921000 to 9921999: exit 0.
- [ ] **Step 3:** Benchmark fingerprints equal to Task 2's baseline record for every router and free flow.
- [ ] **Step 4:** The target: the 8-hour run, reservation control, default router, on one quiet core; wall time,
  the validity counts of Task 2 Step 3 over the whole run, peak memory, the largest number of waits open at
  once. Then free flow, `fastest` and `congestion` for as long as 30 wall minutes each allow. The 10-minute
  figure is confirmed on bigboss, quiet; say so if it was converted from another machine. If it is missed, stop
  after this step's measurements, add a profile of the run (`--profile`) and report: no further change.
- [ ] **Step 5:** Gates: full suite, ruff check and format, ty, zensical build, the PyPy 3.11 and CPython 3.11
  lanes as the layout branch's acceptance ran them, the overhead gate, `benchmarks/intralogistics.py` baseline
  against head.
- [ ] **Step 6:** Write the guide section from the measurements (what is reused, what it needs from user
  callables, `max_states` and its memory, what does not benefit: A*, `avoid`, custom views, the congestion
  penalty, custom routers and how they can keep a state of their own), with every statement tried before it is
  written. Changelog line, spec paragraph and note, the acceptance record with commands and raw figures.
- [ ] **Step 7:** Commit `docs: routers continue a search; acceptance on the 100-AGV benchmark`.
