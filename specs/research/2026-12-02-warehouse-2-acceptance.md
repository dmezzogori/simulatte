# Warehouse release, plan 2: acceptance record

Branch `feature/warehouse`, design `specs/2026-12-02-warehouse-design.md`, plans `plans/2026-12-02-warehouse-2*.md`.
Each task of plan 2 that changes or deletes a test of plan 1, or runs a gate, adds to this record.

## Result

In progress. Task 22 (layout kinds of 0.19.0: outlined placement, schema 1.2, `layered-v3`) is done; no pinned layout
hash, digest or trace fixture moved. Task 26 (routes into and out of staging rows, `lane_route`) is done; no pinned
time, fingerprint, digest or fixture moved, and `benchmarks/layout_safety.py --worlds 100 --first 100000` gives the
base's figures exactly (Gates).

## Changed expectations

Every test of plan 1 whose expectation changes, and every test deleted, with its old and new value and its cause (a task
number and a design or companion item).

| Test id | Old | New | Cause |
|---|---|---|---|
| `tests/core/test_public_api.py::test_the_exports_of_0_19_0` | the pinned `EXPORTS` of plan 1 | plus `Stand` (Task 23), `Rack`, `RackSlot`, `RackSide` (Task 24) and `StagingArea`, `Lane`, `Side` (Task 25) | Tasks 23 to 25; design §5.2, §5.6 |
| `tests/intralogistics/test_vehicle_states.py::test_a_travel_through_lanes_is_not_supported_yet` (replaced by `test_a_minimal_hosts_lanes_compose_its_travel`) | a travel with a tail, a head or a lane node raises `NotImplementedError` | without lane nodes a tail or a head leaves the travel and its times as they were (arrival at `LINE_IN` at 21.875); a lane node that the router's only route crosses leaves the travel without a route (`ValueError`, W42); a tail along that lane node arrives | Task 26 fills plan 1's stub (Task 7); design §5.6, D3 |
| `tests/intralogistics/test_view.py::test_a_position_with_an_approach_is_not_composed_yet` (replaced by `test_a_position_with_an_approach_and_no_lanes_costs_the_routers_route`) | `View.route_cost` of a position whose holder has an approach raises `NotImplementedError` | without lane nodes it is the router's cost to the position's node, as for any position | Task 26 fills plan 1's stub (Task 10); design §5.6, D3 |
| `tests/intralogistics/test_large_fleet_benchmark.py::test_the_librarys_own_callers_are_answered_from_kept_searches` | expected callers `{"fleet", "travel", "view"}` | unchanged; the test's `Asking` router names the module that called `lane_route` (every router call of the fleet layer now goes through it, so the frame above the router is `lanes`) | Task 26; D3 |

## Lane evidence

## Gates

Task 26, on bigboss (macOS, arm64), on the tree of its commit (base `6396d5bc`), other sessions running on the machine:

- `uv run --all-extras python benchmarks/layout_safety.py --worlds 100 --first 100000` exits 0 with the base's figures
  (`5020d4fc`) exactly: 600 runs, 0 raised, 0 monitor violations; failed 91 (`deadlock` 73, `battery_depleted` 18);
  `ReservationController` runs 300: traffic waits 10,631, resolved deadlocks 3,098, stuck waits 479. No world of the
  run has a row, so every router call asks once, as before.
- `uv run --all-extras pytest -n auto -p no:cacheprovider`: 7,428 passed, 1 skipped; total coverage 99.37 %
  (`lanes.py`, `travel.py`, `mission.py`, `fleet.py`, `view.py` and `policies.py` at 100 %). Plan 1's gate tests
  `test_three_transfers_keep_the_018_times` (`test_builders.py`, `test_stock_slots.py`), the route oracle and the
  idle-search oracle pass unchanged; no pinned time, fingerprint, digest or fixture changed.
- `uv run --all-extras ty check src` and `ruff check` / `ruff format --check` clean.

## Decisions

Decisions that plan 2 takes (D1 to D8 of `plan-common.md`) are copied here by Task 32.

Rulings of the coordinator on the open choices of Task 26 (2026-12-04):

- **R2, the departure record.** The direction of a departure is kept in the executor's own record; the protocol
  `departed(agv, node)` of `TravelHost` and `MissionRules` is unchanged (plan 3b, Task 42, reads
  `MissionRules.departed(agv, node)` as it is). `MissionExecutor` keeps, per vehicle, the tail of the travel in progress
  (set by `_travel` while the travel runs) and the entry (the lane and the tail the vehicle entered its row by). A
  departure from the junction of the travel's tail records that tail as the entry (a simple route that ends with the
  tail reaches its access node only from that junction); a departure from the entry's access node clears the entry
  unless the travel in progress goes along that tail (any other route leaves the access node for the junction).
  `test_a_departure_into_the_row_keeps_the_record_and_one_out_to_the_junction_clears_it` departs from `SA0` into the
  row and later out of it to `SJ0`: only the second clears the record.
- **R3, the stock dispatch slots.** `_servable` (`policies.py`) asks both checks: the origin holder's
  `check_reachable(origin, agv, "pick_up")`, and the destination's through `view.first_free(destination, agv)`, so a
  candidate carries its own position. A request whose destination has no free position at all is still skipped at
  once. For buffers `check_reachable` answers None and every value is as before (the gate below). Tested by
  `test_a_stock_dispatch_slot_never_proposes_what_the_holders_refuse` for `NearestIdle` and `RoundRobin`.
- **R4, a row held by a vehicle with no mission.** The round does not fail it: a vehicle for which the standard search
  finds no node at the instant it becomes idle may stay, and the stock rest slots retry (`Wait`) while another vehicle
  is busy outside a wait. Tested by `test_a_row_held_by_a_vehicle_with_no_mission_is_not_failed_by_the_round`. The
  count of rows held without a mission (vehicles in a retry delay reported apart) belongs to Task 27's lane monitor.

Decisions of Task 26 that the plan left open:

- **A leg whose vehicle stands on its goal is not travelled, tail or not**, in all four places that shortcut it
  (`TravelExecutor.travel`, `MissionExecutor._travel`, `Fleet._reachable`, `MissionExecutor.reaches_next`; the view
  answers the router's cost of the one-node route). The vehicle stays in its row and leaves it later by the side it
  entered; `Fleet.assign` composes the loaded leg of such a mission with the start node's head, as the executor travels
  it. Tested by `test_a_leg_on_its_goal_is_not_travelled_and_the_vehicle_leaves_by_the_side_it_entered`.
- **"A head and a tail in one lane"** is told inside `lane_route` from the view's graph: the lane nodes joined by arcs
  to the head's access node reach the tail's access node. `lane_route` keeps the brief's signature (the travel reads
  only `TravelHost`, which has no map of nodes to lanes). The walk is exact because the lane resolution (Task 25's
  `resolve_lanes`, fix of the review of `1a2632f2`) refuses at activation, with a `LayoutError` naming the area, the
  row and the nodes, a position joined in either direction to a node of another row of the area or of another
  staging area, and a junction that is a node of another area's row (one area's own rows were already kept apart by
  the access-node check). Each area checks the areas resolved before it, so the first to resolve its lanes refuses.
- **A pallet on the vehicle's own row node** (fix of the review of `1a2632f2`): `View.route_cost` and `energy` compose
  a leg from a position whose node is the vehicle's start node inside a row with the vehicle's head, as
  `Fleet.assign` does (the leg to the pallet is not travelled), not with the reversed pick-up approach; so the stock
  dispatch slots no longer propose such a transfer when the fleet would refuse it `unreachable`.
- **`lane_route` answers None without a router call** also for an origin that is a lane node and starts neither the
  head nor the tail, and for a destination that is a lane node without a tail: no route has the shape then. So the idle
  search never asks the router for a lane node, and the view's "a lane node that is not the vehicle's gives `inf`"
  follows from the same rule.
- **No route resumes along a tail.** A vehicle that stopped inside the tail of its own travel would find no route for
  the retry (head and tail in one lane). This cannot occur under the built-in controllers: the claim of the leg onto
  the junction includes the lane zone (hold-back), so no in-row leg waits after it.

