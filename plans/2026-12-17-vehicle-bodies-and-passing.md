# Vehicle Bodies, Passing Cost and Two-Lane Drawing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The reference plants run with vehicles that have a body, passing on a two-lane arc costs time through an optional parameter, and Studio's map draws two-lane traffic as two lanes.

**Architecture:** `ReservationController` judges each passing segment at the grant and sends the result with `Granted`; the travel executor turns it into a speed cap for that one arc. The plant exposes it as `network.passing_speed` and gains `vehicle_width`; the five reference configurations set real values. The scene computes a drawing offset per vehicle from the recorded layout and leaves the model's positions alone.

**Tech Stack:** Python 3.12+, SimPy, pytest; TypeScript, PixiJS, Vitest, Playwright; Zensical docs.

**Spec:** `specs/2026-12-17-vehicle-bodies-and-passing-design.md`

## Global Constraints

- Branch `feature/vehicle-bodies-and-passing`; one pull request that closes #115 and #116. Conventional commits, signed.
- With `passing_speed` absent, and lengths and gaps unchanged, every event, time, digest and configuration hash stays as today.
- Reference values: `vehicle_length` 2.0 m, `vehicle_width` 0.8 m, `min_gap` 0.5 m, `network.passing_speed` 0.5 m/s. Package defaults of length and gap stay 0; `vehicle_width` and `passing_speed` have no default.
- If a reference plant fails its acceptance (Task 4 or 5), stop and report to Davide. Do not adjust the vehicle or the plant.
- Nothing that stays may point at `specs/`, `plans/`, a task or a measurement's date. Write the rule or its reason in plain words.
- Any work under `docs/` or on a public docstring: load the `simulatte-docs` skill first.
- Run only the tests of what changed, with `--no-cov`. The whole suite runs once, in Task 8. Before each Python commit: `uv run --all-extras ruff check src tests`, `ruff format`, `ty check src`.

## Review Focus

- A passing speed above the vehicles' speed: identical events to `None`, never a faster vehicle (Task 2).
- A travel interrupted or rerouted while a slowed arc is still ahead: the next route is not slowed by the old grant (Task 2).
- A vehicle that turns in place before a slowed arc it has already been granted: it is still slowed (Task 2).
- `passing_speed` set on a plant of point vehicles: a warning, not a silent no-op (Task 3).
- A map frame whose vehicle has no heading, no route, or a route node the layout does not know: drawn on the line of nodes, no exception and no NaN (Task 6).

---

### Task 1: The controller judges a pass at the grant

**Files:**
- Modify: `src/simulatte/intralogistics/traffic.py` (beside `Granted`), `src/simulatte/intralogistics/reservation.py` (`__init__`, `_scan`), `src/simulatte/intralogistics/__init__.py` (export)
- Test: `tests/intralogistics/test_reservation.py`

**Interfaces:**
- Produces, in `traffic.py`:

```python
@dataclass(frozen=True)
class Passing:
    segment: Segment
    stretch: float   # e, in metres: 0 < stretch <= segment.length
    speed: float     # the controller's passing speed

    def cap(self, speed: float) -> float:
        """The speed cap of the segment for a vehicle whose cap without the pass is `speed`."""

@dataclass(frozen=True)
class Granted:
    passings: tuple[Passing, ...] = ()
```

- Produces: `ReservationController(..., passing_speed: float | None = None)`.

- [ ] **Step 1: Write the failing tests.** `Passing.cap`, for a segment of 10 m:

```python
assert Passing(seg10, 2.5, 0.5).cap(1.0) == pytest.approx(0.8)   # 10 / (10 + 2.5 * (2 - 1))
assert Passing(seg10, 10.0, 0.5).cap(1.0) == 0.5                  # exactly s when the stretch is the arc
assert Passing(seg10, 2.5, 1.0).cap(1.0) == 1.0                   # s >= v: exactly v
assert Passing(seg10, 2.5, 2.0).cap(1.0) == 1.0
```

  On a `line` world whose nodes have capacity 2 and whose arcs pass, with vehicles of length 2.0 and gap 0.5, using the file's request helpers:
  - `test_a_grant_against_an_oncoming_holder_names_the_pass`: the first grant has `passings == ()`; the opposite one on a 10 m segment has one `Passing` with `stretch == 2.5`, `speed == 0.5`.
  - `test_the_stretch_is_the_mean_extent_and_the_largest_counts`: oncoming holders of extents 1.5 and 3.5 against 2.5 give `stretch == 3.0`; on a 0.8 m segment `stretch == 0.8`.
  - `test_nothing_is_passed`: `passings == ()` for a holder in the same direction, for a segment without `passing`, for two vehicles of length and gap 0, and with `passing_speed=None`.
  - `test_a_pending_claim_is_judged_when_it_is_granted`: a claim that waited, granted after the oncoming holder released, has `passings == ()`.
  - `test_the_passing_speed_is_checked`: `0`, `-1`, `math.inf`, `math.nan` raise `ValueError` matching `passing_speed`.

- [ ] **Step 2: Run them.** `uv run --all-extras pytest tests/intralogistics/test_reservation.py --no-cov -q`. Expected: the new tests fail (`Passing` is not defined).

- [ ] **Step 3: Implement.** In `_scan`, compute the passings from `items` and the ledger before `_take`, only when `passing_speed` is set, in claim order. For each `Segment` item with `passing`, the holders are those other than the vehicle whose `ledger.direction` differs from the item's; `stretch = min(segment.length, (extent(agv) + extent(holder)) / 2)`, the largest over the holders; a stretch of 0 gives no entry. `cap` returns `speed` when `self.speed >= speed`, `self.speed` when `stretch >= segment.length`, else `L / (L / v + e * (1 / s - 1 / v))`.

- [ ] **Step 4: Run** the same file and `tests/intralogistics/test_traffic.py`. Expected: PASS.

- [ ] **Step 5: Commit** `feat(intralogistics): judge a pass on a two-lane arc when its claim is granted`.

### Task 2: The travel is slowed on a passed arc

**Files:**
- Modify: `src/simulatte/intralogistics/travel.py` (`_Trip`: `__init__`, `run`, `_rest_plan`, `_arc_caps`, `_follow`, `_granted`, `_settle`)
- Test: create `tests/intralogistics/test_passing.py`

**Interfaces:**
- Consumes: `Granted.passings`, `Passing.cap`, `ReservationController(passing_speed=...)`.
- Produces: `_Trip.passings: dict[int, Passing]`, keyed by the route position where the arc starts.

- [ ] **Step 1: Write the failing tests.** A helper `head_on(arc, total, *, passing_speed, profile, length=2.0, gap=0.5)` builds a line of nodes of capacity 4 with passing arcs, `WaitOnly`, no derived corridors, sends one vehicle from each end at t = 0 and returns both arrival times. Kinematic profile: 1 m/s, acceleration and deceleration 0.5 m/s².
  - `test_the_time_of_one_meeting_is_bounded_on_a_long_arc`: arcs of 10 m, 80 m in total. Each vehicle is slowed on one arc: cap 0.8 m/s, 2.5 s more on the arc and 0.04 s on each side of it. `added == approx(2.58, abs=1e-6)` for each.
  - `test_the_time_of_one_meeting_on_short_arcs`: arcs of 0.8 m, 80 m. Three arcs each at 0.5 m/s: 3 × 0.8 s more, and 0.25 s on each side. `added == approx(2.9, abs=1e-6)` for each.
  - `test_the_cost_does_not_grow_with_the_arc`: for arcs 0.2, 0.8, 2.8, 5.6, 10, 20 and 40 m the two added times sum to between 4 and 9 s.
  - `test_a_profile_without_limits_is_slowed_too`: a constant 1 m/s profile that honours `speed_limit`, three arcs of 10 m. Both claim the middle arc at t = 10; arrivals are 30.0 and 32.5. The recorded `AgvMoveStarted` of the slowed arc has a duration of 12.5.
  - `test_a_passing_speed_not_below_the_vehicles_changes_nothing`: event streams with `passing_speed` 1.0 and 5.0 equal those with `None`.
  - `test_point_vehicles_pass_free`: length and gap 0, equal to `None`.
  - `test_a_stopped_vehicle_on_a_roomy_node_is_passed_free`.
  - `test_the_cap_survives_a_turn_before_the_arc`: an agv type with `turn_time`, whose slowed arc is granted during the turn, crosses it at the cap.
  - `test_a_new_route_is_not_slowed_by_an_old_grant`: one case by interrupt and a second travel, one by reroute; with the oncoming vehicle gone, the second route takes its free-flow time.
  - `test_replay_and_invariants`: one head-on run under `TrafficInvariants` and `FullReplay`.

- [ ] **Step 2: Run** `uv run --all-extras pytest tests/intralogistics/test_passing.py --no-cov -q`. Expected: the tests that expect an added time fail with 0 added.

- [ ] **Step 3: Implement.**
  - `_granted`: map each new leg `k` in `[old horizon, new horizon)` whose segment is in `event.value.passings` to `self.passings[k]`, and call `_forget_arc_caps()` when any was added.
  - `_arc_caps`: apply `passing.cap(cap)` per position when the list is built, so the caps survive `_start_run`.
  - `_rest_plan`: with a passing on this arc, `v` is the arc's `speed_limit`, else length over the unslowed `travel_time` (skip when that is not finite or not positive); pass `min(speed_limit, passing.cap(v))` to `travel_time` and `describe_motion`. In `run`, compute the rest plan again after the claim when `self.index in self.passings`.
  - `_follow` and `_settle` clear `self.passings`.

- [ ] **Step 4: Run** `test_passing.py`, `test_travel.py`, `test_travel_motion.py`, `test_turning.py`, `test_stop_requests.py`, `test_traffic_scenarios.py`, `test_random_worlds.py`, `test_route_oracle.py` with `-n auto --no-cov`. Expected: PASS, with no pinned value changed.

- [ ] **Step 5: Commit** `feat(intralogistics): slow a vehicle on the arc where it passes another`.

### Task 3: The plant's parameters and warnings

**Files:**
- Modify: `src/simulatte/intralogistics/plant/config.py` (`NetworkConfig`, `VehicleConfig`), `validation.py` (`_VEHICLE_FIELDS`, `vehicle`, `same_vehicles`, `network`), `builder.py` (`_vehicle_type`, the `ReservationController` call)
- Test: `tests/intralogistics/plant/test_validation.py`, `test_config.py`, `test_builder.py`, `test_network.py`

**Interfaces:**
- Consumes: `ReservationController(passing_speed=...)`.
- Produces: `network.passing_speed: Real | None = None`; `fleets.<f>.vehicle_width: Real | None = None`; problem rules `vehicle_blocks_junction` and `passing_speed_unused`, both warnings.

- [ ] **Step 1: Write the failing tests.**
  - Config: both fields absent from `to_json()` when `None`, and the pinned hashes of `test_scenarios.py` unchanged; a round trip through JSON keeps `0.5` and `0.8`; neither is filled by `with_defaults()`.
  - Validation: `0` and `-1` are errors (`invalid_value`) at `network.passing_speed` and at `fleets.A.vehicle_width`. Under shared management, A 0.8 with B absent, and A 0.8 with B 0.9, give `shared_fleet_vehicles`.
  - `passing_speed_unused`: warned when `passing_speed` is set and all three fleets have length plus gap 0; not when one has a body, nor with congestion off.
  - `vehicle_blocks_junction` at `fleets.<f>.vehicle_length`, on the small plant with separate fleets, length plus gap `x`:

| Fleet | Shortest distance | No warning at | Warning at |
|---|---|---|---|
| A | 2.5 m (line) | 2.5 | 2.6 |
| B | 3.1 m (rack slot) | 3.1 | 3.2 |
| C | 2.5 m (dock) | 2.5 | 2.6 |

    None with congestion off. One warning per fleet, whose text names the service point and the distance.
  - A test in `test_network.py` compares the distances the validator uses with those measured on `plant_network` for the small, transverse and load plants (rack slot of the transverse plant: 3.6 m, to its crossing).
  - Builder: the built vehicle type has `width == 0.8`, and `None` when absent; with `passing_speed` 0.5 a two-vehicle meeting on a backbone records a slowed move; with congestion off the plant builds and runs.

- [ ] **Step 2: Run** the four files. Expected: FAIL with unknown paths.

- [ ] **Step 3: Implement.** Distances, all exact fractions: line `d_1 / 2`; dock `d_3 / 2`; first position of a row `d / 2 + (13.6 - 10 * longer pallet side) / 2` with `d_2` for B and `d_3` for C; first rack slot: the offset of the first vertical from the aisle's end, plus `d_1 / 2` for A or `d_2 / 2` for B in a longitudinal warehouse, plus half the cross aisle's width in a transverse one. A serves lines and slots, B slots and rows, C rows and docks; under shared management A and B take the union. `validation.py` cannot import `geometry.py`, which imports it. The check compares with `>`, and is skipped when a value it needs is missing or wrong. `same_vehicles` treats one `vehicle_width` given and one absent as different.

- [ ] **Step 4: Run** the four files and `test_scenarios.py`. Expected: PASS.

- [ ] **Step 5: Commit** `feat(plant): a passing speed, a vehicle width and warnings for long vehicles`.

### Task 4: Reference plants and examples with real vehicles

**Files:**
- Modify: `src/simulatte/intralogistics/plant/scenarios.py` (`_vehicle`, `sr01_config`); `examples/plant_reference.py`, `plant_warehouse.py`, `plant_user_policy.py`, `plant_realistic.py`; the pages that embed them and their outputs under `docs/plant/examples/`
- Test: `tests/intralogistics/plant/test_scenarios.py`, `test_chronology.py`, `test_named_scenarios.py`, and the plant tests whose values depend on traffic

**Interfaces:**
- Produces: `POINT_VEHICLES: dict[str, Any]` in `tests/intralogistics/plant/support.py`, the overrides that set length and gap to `Decimal(0)` and width and passing speed to `None`.

- [ ] **Step 1: Write the failing tests** in `test_scenarios.py`: every reference configuration has length 2, width 0.8, gap 0.5 for A, B and C and `passing_speed` 0.5, and `validate(...) == ()`; `make().with_overrides(POINT_VEHICLES)` has the hash pinned today for each of the five (keep today's values as `POINT_PINNED`).

- [ ] **Step 2: Record today's behaviour first.** Before changing `scenarios.py`, run `benchmarks/plant_reference_table.py --seeds 20261129 --out /tmp/before.md --json /tmp/before.jsonl`.

- [ ] **Step 3: Set the values** in `_vehicle` and in `sr01_config`'s `NetworkConfig`. Replace the five hashes of `PINNED`.

- [ ] **Step 4: Run the chronologies:** `pytest tests/intralogistics/plant/test_chronology.py tests/intralogistics/plant/test_named_scenarios.py tests/intralogistics/plant/test_sr01.py --no-cov`. The two hand-derived fixtures must pass unchanged. If an event moved, derive its new time by hand from the rules and record the derivation in the fixture's `source`; never copy it from a run. Pinned digests and measured values of the transverse plant may change: update them, and list each in the commit body.

- [ ] **Step 5: Run the whole plant directory** with `-n auto --no-cov`. A test that checks one-lane or point-vehicle mechanics keeps its meaning through `POINT_VEHICLES`; a test that checks a reference result takes the new value. `PlantInvariants` stays on wherever it is on today.

- [ ] **Step 6: Check the restore.** Run the small, battery and transverse plants and 14 days of the load plant with `POINT_VEHICLES` on seed 20261129: orders, mission times and traffic waits equal `/tmp/before.jsonl`.

- [ ] **Step 7: Update the examples** to length 2, width 0.8, gap 0.5 and `passing_speed` 0.5, copy them into their pages and refresh shown outputs. Run `pytest tests/intralogistics/test_examples.py tests/intralogistics/plant/test_guide.py tests/test_docs_run_blocks.py --no-cov`. Expected: PASS.

- [ ] **Step 8: Commit** `feat(plant)!: the reference plants run vehicles with a body and a passing cost`.

### Task 5: Verification runs and the published table

**Files:**
- Modify: `benchmarks/plant_reference_table.py` and `benchmarks/plant_deadlock_survey.py` (an option `--point-vehicles` that applies the overrides; their headers), `docs/plant/reference/reference-plants.md`

- [ ] **Step 1: Add `--point-vehicles`** to both scripts, with one test each in `tests/intralogistics/plant/test_plant_benchmarks.py` that the run specification carries the overrides.

- [ ] **Step 2: Run the acceptance,** three jobs at most: the reference table on its three default seeds under both area assignments; the same with `--load-observation 2592000` for the load plant (37 days); the nine-dock plant to its hour, once per area assignment. Expected: every outcome `completed`, no unresolved deadlock, none `stood_still`. Note every wait reported as stuck that cleared. Otherwise stop and report.

- [ ] **Step 3: Run the survey** under `WaitOnly` for `--seeds 20261129 9960200:9960400`, `--random 9960400:9960600` and the families `sr01-fixed` and `sr04`, each with and without `--point-vehicles`, then `--summary`. A deadlock in a case for which the site advises `WaitOnly` stops the work and goes to Davide. Keep the two summaries for the pull request's description.

- [ ] **Step 4: Update the reference plants page:** the results table from seed 20261129, "Point vehicles" replaced by the four values, and how to run with point vehicles. Demand hashes must not change.

- [ ] **Step 5: Commit** `bench(plant): reference results and deadlock survey with vehicle bodies`.

### Task 6: The map draws two lanes

**Files:**
- Create: `studio/packages/scene/src/map/lanes.ts`
- Modify: `studio/packages/scene/src/map/model.ts` (`VehicleItem`), `map/vehicles.ts`, `map/overlay.ts` (`routeAhead`, `focusPoint`), `project.ts`, `draw/vehicle.ts` (`vehicleFrame`), and the drawing of wait lines, rings and labels where they read `vehicle.x`, `vehicle.y`
- Test: create `studio/packages/scene/test/lanes.test.ts`; extend `pick.test.ts`, `map-items.test.ts`

**Interfaces:**
- Produces, in `lanes.ts`:

```ts
export interface Drawn extends Point { heading: number }
/** Where each vehicle is drawn at true size, by id. */
export function lanePlaces(vehicles: readonly LaneVehicle[], strips: readonly StaticStrip[], laneWidth: number): Map<string, Drawn>;
export type LaneVehicle = Pick<VehicleItem, "id" | "x" | "y" | "heading" | "headingKnown" | "arc" | "node" | "route">;
```

- `VehicleItem.drawn: Drawn`, read by everything drawn at true size. `x`, `y`, `heading` and `offset` keep their meaning, and symbol level does not read `drawn`.

- [ ] **Step 1: Write the failing tests** in `lanes.test.ts`, lane width 1.12, a vertical passing strip `C:4` (0, 0) to `C:5` (0, 0.8), a side arc `D0` (2.5, 0) to `C:4` without passing:
  - moving up: drawn at x + 0.56; moving down: x − 0.56; y unchanged; the two differ by one lane width.
  - moving on the side arc: unchanged.
  - standing on `C:4`, heading up: x + 0.56. Heading along the side arc with the next route leg `C:4 -> C:5`: x + 0.56 and drawn heading π/2. With next leg back to `D0`, or no route: unchanged.
  - `headingKnown: false` without a next leg on the strip: unchanged. A route node that is not in the layout: unchanged, all values finite.
  - two at rest on `C:4`, both heading up: x − 0.56 for the first id in natural order and x + 0.56 for the second; three: −0.56, 0, +0.56.
  - one standing and one moving through the same point: the standing one is not moved by it.
  - a diagonal strip: the shift is perpendicular, `(sin h, -cos h) * laneWidth / 2`. Parallel means within 1e-6 rad, either way.
  Then: `vehicleFrame(v, scale, "true")` uses `drawn`, `"symbol"` does not; a click at the drawn place picks the vehicle; `focusPoint` at true size returns the drawn place; `routeAhead` starts there; the wait line joins drawn places at true size; the detail panel's heading is the recorded one.

- [ ] **Step 2: Run** `pnpm --dir studio --filter "./packages/scene" test`. Expected: the new tests fail.

- [ ] **Step 3: Implement** `lanePlaces` and call it where the map's vehicles are built, with the floor's strips. A frame without a floor gives `drawn` equal to the position.

- [ ] **Step 4: Run** the scene tests and `pnpm --dir studio typecheck`. Expected: PASS.

- [ ] **Step 5: Commit** `feat(studio): draw vehicles in the right-hand lane of a two-lane arc`.

### Task 7: Fixtures, baselines and packaged assets

**Files:**
- Modify: `tests/fixtures/traces/generate_map_frames.py`, `studio/fixtures/map/*.json`, the trace fixtures made from the plant examples, `studio/browser/map.spec.ts-snapshots/*`, the packaged Studio assets, `docs/assets/studio/*.png`

- [ ] **Step 1: Regenerate the frames** with `generate_map_frames.py` and the plant trace fixture with its generator. Where a `check_*` fact moved, choose the new instant by the rule the docstring states. Frozen fixtures are not touched.
- [ ] **Step 2: Add one frame** `plant-passing.json`: the transverse plant at the first whole second at which two vehicles move in opposite directions on one backbone arc. A scene test asserts their drawn centres are one lane width apart.
- [ ] **Step 3: Render** `node studio/harness/render.mjs /tmp/map-frames` and look at `plant-passing`, `plant` and `plant-yard` at true size: no two moving vehicles overlap on a backbone. Send the `plant-passing` picture to Davide.
- [ ] **Step 4: Make the browser baselines** as `studio/browser/README-baselines.md` says, build Studio and run `studio/scripts/package_assets.py`. Retake the site's screenshots that show a plant with `scripts/docs/studio_screenshots.mjs`.
- [ ] **Step 5: Run** `pnpm --dir studio test`, `pnpm --dir studio test:browser` and the Python Studio tests. Expected: PASS.
- [ ] **Step 6: Commit** `test(studio): frames, baselines and assets for two-lane drawing`.

### Task 8: Documentation, changelog and the final gates

**Files:**
- Modify: `docs/intralogistics/reference/traffic.md`, `docs/intralogistics/explanation/traffic.md`, `docs/intralogistics/how-to/enable-traffic-control.md`; `docs/plant/reference/{configuration,fixed-rules,geometry,known-limits}.md`, `docs/plant/explanation/traffic.md`, `docs/plant/how-to/run-an-experiment.md`; `docs/studio/reading-the-map.md`; `docs/development/upgrading.md`; `skills/simulatte-intralogistics/`; `CHANGELOG.md`

- [ ] **Step 1: Load `simulatte-docs`,** then write:
  - Traffic reference: the rule of the spec with its formula, who pays, what is free (a vehicle at rest on a node with room, point vehicles), that routers and estimates ignore it, and that a custom profile that ignores `speed_limit` pays nothing.
  - Plant configuration: the two fields and the two warning rules. `network.passing_speed` is off when absent.
  - Experiment how-to: a sweep over `network__passing_speed` with the vehicles' speed (1.0) as "off", since a parameter cannot hold `None`.
  - Known limits, fixed rules, traffic explanation: remove that passing is free and that runs with a length are not verified. Keep the 1 m last legs and the release of the floor behind a vehicle that stops on a two-lane node as limits. Correct the traffic-policy advice where Task 5 contradicts it.
  - Reading the map: the right-hand lane, the waiting vehicle drawn already turned, and the overlaps that remain.
  - Upgrading and changelog: the reference plants' results change (breaking), with the four overrides that restore the earlier ones.
- [ ] **Step 2: Run the docs checks:** `pytest tests/test_docs_run_blocks.py tests/test_docs_production.py tests/test_docs_observe.py tests/test_docs_links.py tests/test_docs_internal.py tests/intralogistics/plant/test_guide.py tests/layout/test_acceptance.py --no-cov` and `zensical build`. Expected: PASS.
- [ ] **Step 3: Run everything once:** `uv run --all-extras pytest -n auto` (coverage floor 99 %), `ruff check`, `ruff format --check`, `ty check src`, and `benchmarks/compare.py` as the CI job `bench` runs it: a run with no subscriber stays inside its gate.
- [ ] **Step 4: Commit** `docs: vehicle bodies, the passing cost and two-lane drawing`.
- [ ] **Step 5: Hand over.** Open a draft pull request only when Davide asks. Its description carries the survey summaries and the list of changed reference values. `specs/` and `plans/` are removed in a commit of their own before it is marked ready.
