# Warehouse plan 3, part B: fixed rules and the plant's slots — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** amended on 2026-12-04 from the review of plan 1 (`90242def`), section 7 of
[`specs/research/2026-12-02-warehouse-plan-1-review.md`](../specs/research/2026-12-02-warehouse-plan-1-review.md), and
on 2026-12-05 from the review of stage 4 (`a8015033`), section 7 of
[`specs/research/2026-12-02-warehouse-stage-4-review.md`](../specs/research/2026-12-02-warehouse-stage-4-review.md),
with the rulings of the fix round of plan 2 (W68, W69, I2, M4); amended on 2026-12-06 against the code at `0c6ff6de`
(the check of stage 5b: thirty points where the plan disagreed with the code after plan 3a, each corrected where it
stands or in "Amendment of 2026-12-06" below, with W70 and W71); written on 2026-12-02 from the approved design and the
companion. No task is implemented yet.

**Goal:** The plant runs: production by batches, the plant's decision round with its view, controller and slots,
storage and A missions, area assignment, columns, commitment, retrieval and B missions, the yard, admission, C
missions and truck departure, shared and dedicated management and charging in the plant; SR-01 runs to its horizon
with test policies, and SR-02 and SR-03A start and run.

**Architecture:** `PlantCoordinator(Coordinator)` applies the fixed rules at the end of each instant (P3-D2) and then
asks the plant's slots in the order of F-21. The plant's checks on missions sit inside the fleet's command transaction
through plan 1's `MissionRules` hook (P3-D3), so they hold whoever calls a command. Holders are plan 2's; the plant
subclasses `Stand`, `Rack`, `StagingArea` and `Truck` privately, keeping their kinds, only to receive the `picked_up`
and `dropped_off` hooks. Slots see a `PlantView`, a subclass of plan 1's `View`, and answer with plan 1's decisions
plus `AssignArea`.

**Tech Stack:** Python 3.12 to 3.15 and PyPy 3.12, SimPy 4.1, pytest with 99 % branch coverage, uv, ruff, ty.

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md) §5.3 to §5.5, §6.2 to
§6.4, W3, W6, W7, W22, W25, W27, W29; the companion
[`specs/2026-12-02-plant-warehouse-model.md`](../specs/2026-12-02-plant-warehouse-model.md) §6 to §12 and §15. Read
both whole before any task.

**Follows:** [part A](2026-12-02-warehouse-3a-configuration-and-builder.md), whose decisions P3-D1 to P3-D15 and list
of consumed interfaces hold here; the acceptance table is part C's Task 50. **Followed by:**
[part C](2026-12-02-warehouse-3c-trace-kpis-failures.md).

## Global Constraints

All constraints of part A hold (commits carry no attribution or session trailer; the branch is pushed once, at the end
of the part, as the stage's assignment says). In addition:

- The plant applies only the fixed rules written in the companion (P-, A-, T-, C-, F-, E- rules) and decides nothing
  else: every choice the rules leave open is a slot's. A test (`ast`) checks that `.rng(` is called in three modules of
  `plant/` only (amended 2026-12-06: plan 3a's `DemandContext.stream` draws the demand streams): `production.py`, with
  the literal `"plant.line_choice"` only; `demand.py` (`DemandContext.stream`, `"demand." + name`); and `builder.py`
  (`"policy." + slot name`, Task 41, R-02). The receiver is not always named `env` (`self._env.rng` in `demand.py`), so
  the check looks for any call of an attribute `rng`. `before_round` draws through a function of `production.py`.
- Every plant decision that is refused raises `InvalidDecision` with a rule name of `PLANT_RULES` or of plan 1's and
  plan 2's `RULES`; `PLANT_RULE_IDS` maps every name the plant can meet to its companion id, and each diagnosis of an
  invalid plant decision carries it as `inputs["rule_id"]`.
- Scenario tests run `PlantInvariants` (part A, Task 38, extended here) after every event, with the lane checks that
  part A gives it (amended 2026-12-05, review of stage 4, I2): SR-01, SR-02 and SR-03A are where the junctions have
  capacity 2, the profile is kinematic and the vehicles park, which the lane stress of plan 2 reaches only in part of
  its worlds.
- Test policies live in `tests/intralogistics/plant/policies.py`; they are test code and are not exported. Their
  choices for SR-01 equal those of the companion's reference policies (P3-D11), with ties broken by the smaller index.
  The helper `test_controller` keeps its name (plans 3c and 4 use it) and carries `test_controller.__test__ = False`,
  so that pytest does not collect it as a test in the modules that import it (amended 2026-12-06).
- The test mission policies (`AppointmentNearest`, `AssignmentNearest`) do not apply the reference policies' row rule
  (companion F-34, W59), and need not for AC-55: in SR-01 it never binds. Each fleet has one vehicle, and a row is
  never held for the vehicle that stands in it; B and C work in one area only when the area passes from an order to
  the next, when the last C pick-up of the old order is in row 1 and the first B drop-off of the new one in row 3, and
  the C vehicle has left row 1 before a B mission can be confirmed into it; an order's truck arrives at its
  appointment, after its six B drop-offs. Plan 4's re-run with named policies (Task 57) checks it. Elsewhere the test
  policies may send a vehicle to a row another vehicle holds.

## Plan 1 and plan 2 as they now are (amended 2026-12-04, from the review of plan 1)

Facts of the code that these tasks meet; each is repeated in the task it concerns.

- `Coordinator` builds its `View` itself (`coordinator.py:192`, `self._view = View(self, self._raised_pairs)`) and has no way to be
  given a `PlantView` (Task 41).
- `before_round` runs only at an instant at which a trigger was raised (`coordinator.py:503-510`: `_settle` returns when
  nothing was raised; a trigger raised inside `before_round` joins the same round), so production assignment and admission, which Tasks 40 and 43 put there, run only at such
  instants.
- A slot that lists `TIMER` is asked at every slot's timer, not only at its own: `control.py:262-278` matches a listed
  trigger by member whatever the subject (review of plan 1, M2; amended 2026-12-06: `_listening` is at `control.py:274-283`). Amended 2026-12-05 (review of stage 4, section 7,
  point 9): `PlantController` asks each slot by the slot's own `listens` (plan 1's `control._listening`), never by a
  plant-wide set; the sets of Task 41 are the `listens` of the plant's own and test slots. The sets of the area,
  missions and charging slots list `TIMER`; `REST_TRIGGERS` does not, because the stock rest slots (`NearestParking`,
  `StayInPlace`) listen to `VEHICLE_IDLE`, `PLACE_FREED` and `WAY_FREED` and answer no `Wait` (W68), so they are not
  asked at another slot's timer. A rest slot of a user that answers `Wait` adds `TIMER` to its own `listens`.
- `check_assign` runs after the fleet's own checks, the type's `compatible` and both holders' `check_reachable`
  (`fleet.py:320-344`; amended 2026-12-06), so a vehicle that the type's `compatible` refuses gets `incompatible` and
  never the plant's `wrong_fleet`, and a decision that breaks a holder's rule (`lane_blocked`, `lane_conflict`,
  `no_lift`, `no_pick_up`) and a plant rule gets the holder's. The hook returns a rule name; a name not registered with
  `register_rules` raises `ValueError` (`fleet.py:573-580`).
- `replace_pallet` checks its routes from the node where the mission's turn begins: `_start_head_after(agv,
  mission.after)` (`fleet.py:418-441`, 596-601), which during a charge travel is the node the vehicle left (E-08
  recomputes the origins after a charge), or the previous mission's destination when the mission is queued behind one.
  `_check_pallet`, `compatible(pallet)` and the origin's `check_reachable` run before `check_replace`; applying notifies
  `rules.replaced(mission, previous)` (`fleet.py:441`).
- Findings I2 and I3 of the review of plan 1 are fixed in plan 1's code (`0a82d927`, `183352da`; amended 2026-12-05,
  review of stage 4, section 7, point 7). I2: a slot that answers `Stay` needs no memory of its own, since the vehicle
  is left out of `view.idle_vehicles()` until the round's decisions end; the test slots of this part keep none. I3: a
  vehicle without a node is left out of `idle_vehicles` and `ready_vehicles`, and the stock slots no longer raise for
  it; `build_plant` still places every vehicle on its parking node.
- The retry of the stock rest slots is gone (W68, ruled 2026-12-05; amended the same day): the rest decision is taken
  once, when a vehicle ends a mission or a charge, and a vehicle that must move and has no way out is kept and asked
  again only when another vehicle releases what blocks it (`Coordinator.released` raises `Trigger.WAY_FREED`) or at a
  `PLACE_FREED`. There is no timer, no `retry_after` and no `Wait` answer of a stock rest slot. In a valid plant the
  stock rest slot never keeps a vehicle: `NearestParking` always has a place to send it to (each fleet has as many
  places as vehicles, G-35, X-12), so W68 moves no result of SR-01 to SR-04 run with the reference policies, and plan
  3's first profile shows nothing about it (review of stage 4, section 7, point 10). A traffic controller of a user that
  controls occupancy must call `Coordinator.released(agv, resources)` at every release; the plant's own models use
  plan 1's `ReservationController`, which does.
- A rest or make-way move interrupted for a mission does not come to rest on a junction of the row that the mission's
  first travel enters, when the move's route has a later node (W69, awaiting Davide's confirmation; amended
  2026-12-05, review of stage 4, I1). `free_vehicles` includes vehicles on a rest move, so the mission slots pre-empt,
  and the stop node of a vehicle depends on the mission it is given: `Fleet.start_node(agv, pick_up=)` and
  `View.node(agv, pick_up=)` give it. Still open in W69: a make-way move whose goal is the junction, and a vehicle left
  idle on a junction by a make-way move and then given a mission into that row; a test policy that queues for a held
  row can still reach them. The W69 row states the rest: the move refuses every reaction while it waits on the junction
  (a `deadlock` failure under the standard policy, when only it could give way); the first announcement holds through
  revoke-and-reassign and `replace_pallet`; a stalled run or an already-decided wait keeps the junction.
- A name of the form `<kind>-<n>` of a registered kind is refused by the registry: the trucks of Task 43 are named
  `truck-order-<sequence>`, not `truck-<sequence>` (Task 43), and a `ProductionLine` is given a name that is not
  `production_line-<n>` (Task 40). Node ids use `:`, not `/` (part A, Task 37).
- W70 (ruled by Davide on 2026-12-06; added here the same day): a vehicle waiting for a held row waits for its lane zone
  on the node before the junction; once the vehicle leaving the row has left the row's access node it may move onto
  the junction and wait there for the connector between junction and access node, until the leaver reaches the
  junction. No test of this part asserts that a vehicle never waits on a junction, only that it never waits there for
  the row's zone (`PlantInvariants` already allows W70's wait, `support.py:381-382`).
- W71 (ruled by Davide on 2026-12-06; added here the same day): with two-lane backbones the example of W39 does not
  deadlock, but three or four vehicles on one backbone can under `WaitOnly` with rest moves alone and no row (four
  vehicles head-on across two backbone nodes; a row's waiter whose junction's second place is taken by through traffic;
  two vehicles on a backbone node waiting for a single-place rack access held by a third that waits for that node),
  which W59 does not exclude. SR-01 and SR-04 cannot reach them; SR-03A, with four AB vehicles on backbones A and B, can.
  Task 44's gate runs SR-03A as written; if it deadlocks, the gate is not weakened, the scenario is not changed and no
  generic traffic code is changed: the failure's diagnosis (vehicles, nodes, which residual) is recorded and the
  outcome is Davide's to rule.

## Amendment of 2026-12-06: what part A left and what the code is (check of stage 5b at `0c6ff6de`)

Each point below holds for the task it names and overrides that task's text where they differ. The rulings are the
controller's of stage 5b (recorded in the stage's result note); none changes generic code.

**What part A built that these tasks consume.**

- `PlantCoordinator(*, env, fleets, controller, demand, context, skus, horizon, max_round_decisions, name, label)`
  (`plant/coordinator.py:49-62`) receives only the demand context; Tasks 40 to 43 add the keyword arguments they need
  (the configuration with defaults, lines, racks, areas, docks, the rules). At an issue it keeps only the
  `ShippingOrder` (`_issue`, 133-160; `release` is already set there, 142); Task 43 keeps each `Order` privately (never
  through the view) to schedule its truck's arrival at `Order.actual_arrival` (`demand.py:62-65`), waiting with
  `_until` (121-131), which lands on the exact instant.
- `Plant.config` is the configuration as given (`builder.py:158`, 375); the plant is built from `with_defaults()`.
  `PlantView.config` is `config.with_defaults()`. Values are `Decimal`s, read with `plant.exact`. The production time
  of a SKU is its `SkuRecord.pallet_production_time`, else `production.pallet_production_time`; the plant's `SKU`
  objects carry none.
- The fleets are built without `rules=` and before the coordinator (`builder.py:338-372`). `Fleet.rules` is a public
  attribute read at each call; `build_plant` (Task 41) makes one `PlantRules` before the fleets, passes it as `rules=`
  and binds it to the coordinator once that exists.
- `_Builder.names()` (`builder.py:405-424`) does not know production lines, and `test_builder.py:240-252` asserts that
  every live entity is in it: Task 40 adds the lines' names there and to the builder's docstring.
- The five slot protocols of `plant/control.py` are placeholders with `Any` views; Task 41 completes them in place.
  `PlantTrigger` has only `ORDER_ISSUED`: Task 41 defines every member of this part (those that Tasks 40 and 42 to 44
  list as theirs included, since Task 41's sets name them), and each task raises its own.
- `PlantInvariants` (`tests/intralogistics/plant/support.py`) already checks "at most one truck at each dock" as T-04;
  its row check counts vehicles by node and ignores vehicle length (the reference scenarios use 0); a `pallet.removed`
  from anything but a truck fails C-07.
- `MissionRules` (`fleet.py:59-101`): `check_assign(fleet, pallet, destination, agv, after) -> str | None`,
  `check_revoke(mission)`, `check_replace(mission, pallet)`, `check_charge(agv, station)`, `confirmed(mission)`,
  `revoked(mission)`, `replaced(mission, previous)`, `charging(agv)`, `concluded(mission)`, `departed(agv, node)`.
  `charging` is called after `charge`'s validation and before the reservation; `concluded` after `mission.concluded`,
  the leave phase and the end of the service (a truck's `inside` is already None). `Mission` has `__slots__`: plant data
  per mission lives in a side table.
- Holder hooks `picked_up(position, pallet)` and `dropped_off(position, pallet)` (`pallet.py:378-382`) are called at the
  end of the `before` phase plus the base time, after the position changed, before the `after` and `leave` phases. A
  private subclass without `kind=` keeps the kind, the schema and the layout binding.
- `FullReplay(env, *, from_snapshot=False)` is in `tests/intralogistics/traffic_support.py`. The gate test
  `test_three_transfers_keep_the_018_times` exists twice, in `tests/intralogistics/test_builders.py` and
  `tests/intralogistics/test_stock_slots.py`: the gate is both.
- `StagingArea.position(row, column)` is 0-based: the companion's (3, 11) is `area.position(2, 10)`.

**Task 40.** Creates `plant/holders.py` with the private subclass of `Stand` that forwards its `picked_up` hook to the
coordinator, and changes `builder.py` to build it; later tasks add their subclasses to the same module (Rack in Task
41, StagingArea in Task 42; a truck is never picked from and needs none: departure is `PlantRules.concluded`). The line
of `L<i>` is named `line-L<i>` (a name `L<i>` collides with the network node id at activation, `production_line-<n>`
is refused by the registry); its automatic placement beside `L<i>` moves the stand's (`stand-L1` from (-1.5, 2.8) to
(-2.5, 2.8) in SR-01), which no test pins and is accepted. The release (P-01) is already on the `ShippingOrder`;
`order.released` is emitted at that instant, reached with the coordinator's `_until`. In the interface block the comment
"index from 0 in the batch" belongs to `index`, not `until`. `plant/orders.py` gains nothing from this task (it is
dropped from the Modify list). The bundle test also checks the target `line-L1`: kind `production_line`, `node_ids`
`("L1",)` (schema 1.2 and `layered-v3` already hold without a line). `tests/intralogistics/plant/test_builder.py` is
added to the Modify list.

**Task 41.** The open choice of the view: the plant assigns `self._view = PlantView(self, self._raised_pairs)` after
`super().__init__` (no generic change; every read is `self._view` at call time). `rule_id`: plan 1's
`Coordinator.inputs(item)` never receives the error, and every invalid decision, the helpers' (item None) and the end of
round's `stay_on_service_node` included, goes through `Coordinator._invalid(item, error)`; `PlantCoordinator` overrides
`_invalid` to keep the error, then calls the parent's, and its `inputs(item)` adds `rule_id = PLANT_RULE_IDS[rule]`
(both private names are recorded as a generic follow-up: an `inputs(item, error)` hook and a view factory).
`PlantController` overrides `listens()` as well as `decide`, over its five barrier slots, and sets `asking` as the
generic controller does. `AssignArea` defines `__repr__` by ids, and `PlantCoordinator.apply` handles it before
`super().apply` and returns `(order.id, area.id)`. `PlantView.start_node(agv, *, pick_up=None)` is `View.node(agv,
pick_up=)` under the name plan 4 consumes. `CHARGING_TRIGGERS` lists `TIMER`; the stock `ThresholdThenFull` listens to
`VEHICLE_IDLE` and `VEHICLE_READY` only, so with `test_controller` the charging slot is asked at no timer. `wrong_fleet`
against `incompatible`: the A and B types' `compatible` accepts a staged pallet and any stand, rack or staging
destination (`builder.py:490-492`), so an A, B or AB vehicle moving a staged pallet to a rack slot or a staging position
reaches `check_assign` and is `wrong_fleet`; it is `incompatible` only toward a truck position. K-06: the slot is freed
by a scripted B pick-up through `fleet.assign`, not by `remove_pallet` (C-07). `tests/intralogistics/plant/test_intake.py`
is added to the Modify list: `test_the_plant_invariants_hold_through_lane_traffic` (340-383) scripts missions the
plant's rules refuse from Tasks 41 to 43 (`wrong_fleet`, `no_order`, `truck_absent`); it tests the invariants, not the
rules, so it sets `fleet.rules = MissionRules()` (plan 1's no-op rules) on the plant's fleets after the build.

**Task 42.** `pallet_committed` is not a refusal of `check_assign`: a committed pallet in a rack always carries its B
mission's exit reservation and `Fleet.assign` refuses it `pallet_taken` first (AC-03 expects that); it stays a refusal
of `check_replace`. The commitment swap is made in `PlantRules.replaced(mission, previous)`. `departed`: plan 2 kept
the protocol `departed(agv, node)` (`fleet.py:100`); the executor keeps the direction (`mission.py:400-405`), so
`ROW_LEFT` is raised for a departure from a row's access node in both directions, and a policy that needs the direction
reads `fleet.executor.head(agv)` (empty after a departure out to the junction).

**Task 43.** The trucks' names are `truck-order-<sequence>`; `build_plant` refuses an environment holding an entity whose
name starts with `truck-order-` (the name pre-check covers build-time names only). `PlantInvariants` gains "every pallet
in a truck belongs to that truck's order" (T-04's second half; one truck per dock is already checked).
`test_intake.py:109` (`actual_arrival is None` for every order) changes: orders 1 to 3 arrive at 1800, 2400 and 3000
in the intake gate, orders 4 and 5 stay None; listed under the acceptance file's changed expectations.

**Task 44.** E-04's first decision point is plant code: "at the start" no vehicle trigger is raised by the generic layer
(`coordinator.py:129-130`), so `PlantCoordinator` raises `Trigger.VEHICLE_IDLE` for every vehicle at activation, from a
`@deferrable` method like `_start_intake` (whatever the battery mode: E-04 names every vehicle). AC-48 compares the end
of the charge with `approx(abs=1e-9)` (814.1 is 814.0999999999999 in floats). SR-03A under `WaitOnly`: see W71 above.

## Review Focus

1. Two lines freed by two pick-ups ending at one instant, processed in either order, while an order is released at
   that instant: the line drawn for each batch is the same in both runs (P3-D2). Test in Task 40.
2. User code that calls `fleet.assign` directly, outside any round, for a B mission to a column that is not open, or
   an A mission to a staging position: `InvalidDecision` is raised to the caller with the plant's rule and nothing
   changes (P3-D3, W25). Tests in Tasks 41 and 42.
3. A storage slot that answers a rack slot reserved earlier in the same round by another A mission: the run fails with
   slot `storage` and rule `not_a_free_slot`, not with the mission's rule, and the earlier mission stays applied.
   Test in Task 41.
4. An order of one pallet when `Q` is 33: its one expected position is (3, 11), its column 10 is never opened, and its
   truck leaves after that one pallet and the vehicle's exit, with 32 positions of the truck never used. Test in
   Task 43.
5. A rest slot that leaves a B vehicle on the junction of the row it has just left (plan 2 D2): the run fails with
   `invalid_decision`, rule `stay_on_service_node`, rather than closing the row for the next B vehicle. Test in
   Task 43.

## Sequence and gates

Tasks run in order. Tasks 41, 42 and 43 are the difficult ones and should go to the most capable implementer; Task 40
is routine. Gates: after Task 41 plan 1's gate test `test_three_transfers_keep_the_018_times` unchanged, in both
`tests/intralogistics/test_builders.py` and `tests/intralogistics/test_stock_slots.py` (the plant changes no generic
code); after Task 43 SR-01 runs to 3600 with the test policies and `PlantInvariants`, orders 1 and
2 complete; after Task 44 SR-02 and SR-03A run to their horizons without failure, and one review of parts A and B
against §6 of the design and §6 to §12 of the companion.

---

### Task 40 — Production by batches (P-01 to P-08, P3-D2, P3-D12)

Amended 2026-12-06: the paragraph **Task 40** of "Amendment of 2026-12-06" above holds where it differs from the text below.

**Create:** `src/simulatte/intralogistics/plant/production.py`, `tests/intralogistics/plant/test_production.py`.
**Modify:** `plant/coordinator.py` (`before_round`, plan 1's hook), `plant/control.py`, `plant/events.py`,
`plant/builder.py` (`Plant.lines`), `plant/orders.py`, `tests/intralogistics/plant/support.py`.

**Interfaces (produces):**

```python
# plant/production.py
BatchState = Literal["pending", "assigned", "completed"]
LineState = Literal["free", "producing", "awaiting_pickup"]


@dataclass(eq=False)
class Batch:  # P-02: the pair (order, SKU)
    id: str  # "<order id>/<sku id>"
    order: ShippingOrder
    sku: SKU
    quantity: int
    state: BatchState
    line: ProductionLine | None
    produced: int
    picked: int


class ProductionLine(Entity, kind="production_line"):
    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        node: NodeRef | PortRef,
        stand: Stand,
        index: int,
        label: str | None = None,
    ) -> None: ...

    stand: Stand
    index: int  # index from 1, as L<i>

    @property
    def state(self) -> LineState: ...
    @property
    def batch(self) -> Batch | None: ...


# registered: ComponentKind("production_line", nodes=("node",), placement="beside")


# plant/events.py
@event_type("order.released")
class OrderReleased(DomainEvent):
    order: str
    release: float


@event_type("batch.assigned", touches={"production_line": ("state", "batch", "since", "until")})
class BatchAssigned(DomainEvent):
    line: str
    batch: str
    order: str
    sku: str
    quantity: int


@event_type("production.started", touches={"production_line": ("state", "since", "until")})
class ProductionStarted(DomainEvent):
    line: str
    batch: str
    index: int
    until: float  # index from 0 in the batch


@event_type("production.finished", touches={"production_line": ("state", "batch", "since", "until")})
class ProductionFinished(DomainEvent):
    line: str
    batch: str
    pallet: str


@event_type("batch.completed", touches={"production_line": ("state", "batch", "since", "until")})
class BatchCompleted(DomainEvent):
    line: str
    batch: str


# plant/control.py
class PlantTrigger(StrEnum):  # this task's members
    ORDER_RELEASED = "order_released"
    LINE_FREED = "line_freed"
    PALLET_READY = "pallet_ready"


# plant/coordinator.py
class PlantCoordinator(Coordinator):
    def before_round(self) -> None: ...  # plan 1's hook: production assignment, then admission (Task 43)
```

Recorded state of `production_line`, written once in the initial state and then changed only by the four events
above: `state` (`"free"`, `"producing"` or `"awaiting_pickup"`), `batch` (null or a map `id`, `order`, `sku`,
`quantity`, `produced`), `since` (the instant the state began), `until` (the end of the current production while
`producing`, else null), and the constants `stand` (the stand's id) and `index`. Plan 5 draws a line from these fields
and its stand's `pallets`.

Rules fixed here. At an issue the coordinator records the order's release `appointment − k` (P-01) and, at that instant
(at once when it equals the issue), emits `order.released` and raises `ORDER_RELEASED`. `before_round` of the plant
runs, in this order, production assignment then admission (Task 43). Plan 1's `Coordinator` calls it only at an instant
at which a trigger was raised, so every change of state that can enable an assignment or an admission raises one at its
own instant (`ORDER_RELEASED`, `LINE_FREED`, `TRUCK_IN_YARD`, `DOCK_FREED`, `AREA_ASSIGNED`). In it, while some line is
free and some released order has a pending batch, the first such order by (appointment, sequence) gives its first
pending batch in composition order (P-03), the free lines sorted by index are counted, one `u = rng.random()` of
`env.rng("plant.line_choice")` is drawn for every batch, also when one line is free (P3-D12), and the batch goes to line
`free[floor(u × n_free)]` (P-04): `batch.assigned`, then `production.started` with `until = now +
pallet_production_time[sku]`. At `until`: `create_pallet(stand.position, sku, tags={"batch": id, "order": order id})`
(P3-D9), then `production.finished` (`produced + 1`, state `awaiting_pickup`), and `PALLET_READY` (subject the pallet).
The stand's `picked_up` hook (the end of the A base pick-up) starts the next pallet at once (`production.started`), or,
after the last, emits `batch.completed`, frees the line and raises `LINE_FREED` (P-05). Nothing commits a pallet (P-06).
At the end of the run timers stay open (P-08). The kind registers against the `production_line` entry that plan 2, Task
22 put in `PLACEMENTS` and `KINDS_1_2` (drawing is plan 5's).

- [ ] Tests: AC-12: `test_ac12_batches_and_lines` (two lines; O1 = [(S1, 3), (S2, 1)] released at its issue, O2
  released later; A pick-ups made by a scripted test process calling `fleet.assign` on the generic layer): S1 is one
  batch on one line and each of its pallets is created `pallet_production_time` after the pick-up of the previous one;
  `batch.assigned` of S1 precedes that of S2 at the same instant; O2's first batch is assigned at the instant the
  first line is freed after both O1 batches were assigned; the lines drawn equal those computed in the test from
  `random.Random(derive_seed(seed, "plant.line_choice"))` and `floor(u × n_free)`. Review Focus 1:
  `test_line_draws_do_not_depend_on_event_order`. Further: a release equal to the issue releases at the issue; one
  draw also with one free line (draw count equals the batch count); a line waits while its pallet is not picked up and
  nothing is created in advance at the horizon (P-08); `FullReplay` of `production_line` through SR-01's production;
  `PlantInvariants` hold; the `ast` check of this part's Global Constraints; SR-01's bundle, with its production
  line, is schema 1.2 and `layered-v3`.
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): production by batches on lines, applied at the end of each instant`.

### Task 41 — The plant's round, view and controller; storage and A missions (F-06 to F-08, F-20 to F-25, K-05, K-06)

Amended 2026-12-06: the paragraph **Task 41** of "Amendment of 2026-12-06" above holds where it differs from the text below.

**Create:** `src/simulatte/intralogistics/plant/view.py`, `plant/rules.py`,
`tests/intralogistics/plant/test_round.py`, `tests/intralogistics/plant/test_missions_a.py`,
`tests/intralogistics/plant/policies.py`.
**Modify:** `plant/control.py`, `plant/coordinator.py` (`apply`, `inputs`, plan 1's hooks), `plant/builder.py`.

**Interfaces (produces):**

```python
# consumed from plan 1: InvalidDecision(rule, message, slot=), register_rules (Task 10); Coordinator.apply and inputs
# (Task 10); MissionRules and Fleet(rules=) (Task 9)

# plant/control.py
class PlantTrigger(StrEnum):  # this task adds
    PALLET_STORED = "pallet_stored"
    MISSION_REVOKED = "mission_revoked"


AREA_ASSIGNMENT_TRIGGERS: frozenset[StrEnum]  # F-24: ORDER_ISSUED, AREA_FREED, PALLET_STORED, TIMER
MISSIONS_AB_TRIGGERS: frozenset[StrEnum]  # PALLET_READY, POSITION_FREED, PALLET_STORED, AREA_ASSIGNED,
# COLUMN_OPENED, VEHICLE_IDLE, MISSION_RETURNED, MISSION_REVOKED,
# PLACE_FREED, ROW_LEFT, TIMER
MISSIONS_C_TRIGGERS: frozenset[StrEnum]  # TRUCK_ADMITTED, PALLET_STAGED, COLUMN_DONE, VEHICLE_IDLE,
# MISSION_RETURNED, MISSION_REVOKED, DEDICATION_ENDED, PLACE_FREED,
# ROW_LEFT, TIMER
# ROW_LEFT (Task 42): a vehicle leaves a staging row, which may free it for the reference policies (W59, F-34).
# PLACE_FREED (plan 1's Trigger): a vehicle that has charged becomes free only when it leaves its station (F-15),
# which frees its place (W55, companion F-24); MISSION_REVOKED lets missions C reassign the work of a vehicle sent to
# charge (E-08)
REST_TRIGGERS: frozenset[StrEnum]  # VEHICLE_IDLE, PLACE_FREED, WAY_FREED (no TIMER, W68)
CHARGING_TRIGGERS: frozenset[StrEnum]  # VEHICLE_IDLE, VEHICLE_READY, TIMER


@dataclass(frozen=True)
class AssignArea:
    order: ShippingOrder
    area: StagingArea


PlantDecision = Assign | Revoke | ReplacePallet | Send | Charge | Stay | AssignArea


class AreaAssignment(Protocol):
    listens: frozenset[StrEnum]

    def decide(self, view: PlantView) -> AssignArea | Wait | None: ...


class Storage(Protocol):  # helper (F-24)
    def choose(self, view: PlantView, pallet: Pallet) -> Sequence[Position]: ...


class Retrieval(Protocol):  # helper (F-24)
    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> Sequence[Pallet]: ...


class MissionsAB(Protocol):
    listens: frozenset[StrEnum]

    def decide(self, view: PlantView) -> Assign | Revoke | ReplacePallet | Wait | None: ...


class MissionsC(Protocol):
    listens: frozenset[StrEnum]

    def decide(self, view: PlantView) -> Assign | Revoke | Wait | None: ...


# A slot that draws defines `attach(self, rng: random.Random) -> None`; build_plant calls it once with
# env.rng("policy.<slot name>") (R-02). Rest and charging are plan 1's protocols, asked with a PlantView.

PERMITTED: Mapping[str, tuple[type, ...]]  # F-24: area_assignment (AssignArea,), charging (Charge,),
# missions_ab (Assign, Revoke, ReplacePallet), missions_c (Assign,
# Revoke), rest (Send, Stay); a joint controller ("controller") all
PLANT_RULES: frozenset[str]  # registered with register_rules at import
PLANT_RULE_IDS: Mapping[str, str]  # every plant rule and every generic rule the plant can meet


class PlantController(Controller):
    def decide(self, view: PlantView) -> Iterable[PlantDecision | Wait]:
        ...
        # F-21: area_assignment, charging, missions_ab, missions_c, rest; each slot that listens to a raised trigger
        # (or is the subject of a raised TIMER) is asked until it returns None or a Wait, each answer yielded before
        # the next question; `asking` is the slot's name, "controller" for a joint controller. Each slot is asked by
        # its own `listens` (plan 1's `control._listening`), not by a set of the plant. A slot that lists TIMER is asked
        # at every slot's timer, not only at its own (review of plan 1, M2): the area, missions and charging sets list
        # TIMER, so a `Wait` of one of them asks the others again; the rest slots do not (W68)


# plant/view.py
class PlantView(View):  # this task's queries; later tasks add theirs
    @property
    def k(self) -> float: ...
    @property
    def config(self) -> PlantConfig: ...
    def orders(self) -> tuple[ShippingOrder, ...]: ...  # issued, not completed, by sequence
    def releasable(self) -> tuple[ShippingOrder, ...]: ...  # release <= now, by (appointment, sequence)
    def lines(self) -> tuple[ProductionLine, ...]: ...
    def ready_pallets(self) -> tuple[Pallet, ...]:
        ...  # on stands, by (appointment of the producing order,
        # instant ready, line index)

    def ready_at(self, pallet: Pallet) -> float: ...
    def racks(self) -> tuple[Rack, ...]: ...
    def free_slots(self) -> tuple[Position, ...]: ...  # free and unreserved rack slots, by rack, then index
    def level_height(self, position: Position) -> float: ...
    def entered_at(self, pallet: Pallet) -> float | None: ...  # C-01 warehouse entry, None before it
    def fleet_of(self, role: Literal["A", "B", "C"]) -> Fleet: ...
    def free_vehicles(self, fleet: Fleet) -> tuple[AGV, ...]:
        ...
        # §15: no mission in progress or queued, not destined to charge, idle or on a rest or make-way move; id order

    def distance(self, origin: Node | Position, destination: Node | Position, *, loaded: bool = False) -> float:
        ...
        # the shortest length over the plant's network, composed with in-row paths as plan 2 composes a leg,
        # ignoring vehicles; cached (the network never changes, W16); inf without a route

    def route_length(
        self, agv: AGV, origin: Node | Position, destination: Node | Position, *, loaded: bool = False
    ) -> float:
        ...
        # the length of the route the fleet's router gives that vehicle from where it starts; inf without a route

    def start_node(self, agv: AGV, *, pick_up: Position | None = None) -> Node:
        ...
        # plan 1's Fleet.start_node: where a vehicle on a move would stop, and where a mission picking up at `pick_up`
        # would start (W69: not on a junction of the row that mission's first travel enters, but past it on the
        # move's route)

    def ordinal(self, pallet: Pallet) -> int: ...  # creation order over the run, from 1
    def storage(self, pallet: Pallet) -> tuple[Position, ...]:
        ...
        # asks the storage slot; every answer must be a free, unreserved rack slot, without repetition, else
        # InvalidDecision("not_a_free_slot", slot="storage"); reserves nothing (P3-D13)


# plant/rules.py
class PlantRules(MissionRules): ...  # one per plant; the fleets of build_plant get it
```

Rules fixed here. The mission type follows from the pallet's holder: a stand gives A, a rack B, a staging area C (C-03);
a pallet in a truck is refused by plan 2 (`no_pick_up`). Refusals of this task, checked by `PlantRules.check_assign` in
this order (which runs after the type's `compatible`, `fleet.py:320-344`, so that a vehicle whose type refuses the
pallet or the destination gets plan 1's `incompatible`, never `wrong_fleet`. With the types of Task 38 (A and B: stands,
racks, staging areas; C: staging areas and trucks), a C vehicle given an A or B mission and an A or B vehicle given a C
mission are `incompatible`, and only an A vehicle given a B mission or a B vehicle given an A mission, under separate
management, is `wrong_fleet`): the vehicle's fleet is not the type's (`wrong_fleet`, F-02, F-04); an A mission whose
destination is not a rack slot (`not_a_rack_slot`, F-08, K-06). `PlantCoordinator.apply` refuses an item outside
`PERMITTED` for the asking slot (`not_permitted`, F-24) and passes plan 1's decisions to the fleets;
`PlantCoordinator.inputs` adds `rule_id`, the order, the type and the helper's answers when a helper was asked. A rack
slot's drop-off end (the rack's `dropped_off` hook) sets the pallet's warehouse entry time and raises `PALLET_STORED`
(subject the pallet); `MISSION_REVOKED` is raised by `PlantRules.revoked`. `build_plant` passes the controller's
`routing` to every fleet, calls `attach` on the slots that define it, and makes the `PlantCoordinator` with the
controller. The `PlantCoordinator` must hold a `PlantView`, and plan 1's `Coordinator` builds its own `View` in its
constructor (`coordinator.py:192`, `self._view = View(self, self._raised_pairs)`), with no parameter to give it another. Open choice,
which the review of plan 1 leaves open: either a hook is added to plan 1's class (a factory the subclass overrides, or a
parameter), a change this task makes in `coordinator.py` and tests; or the plant assigns the private field `_view` after
`super().__init__`. The first is the one that does not read a private name of another module; the choice is recorded in
the acceptance file's Decisions.

`policies.py` (test code): `NearestSlotFirst` (storage: the free, unreserved slots by the least nominal time from the
pallet's line, route distance divided by `v_loaded_A` plus `level_height / v_lift_loaded_A`, ties by rack then index;
it returns them all in that order) and `AppointmentNearest` (missions A and B; this task's half: the ready pallets in
`ready_pallets()` order, for the first whose fleet has a free vehicle, the free vehicle of least `(route cost to the
pallet's node, id)` and the first slot of `view.storage(pallet)`; one decision per answer, no queue), and
`test_controller(config, **overrides)` that fills every slot with the test policies of part B and plan 1's
`NearestParking`, `WaitOnly`, `ShortestDistanceRouter` and, with the battery active, `ThresholdThenFull(0.2)`.

- [ ] Tests (`test_round.py`): AC-26: `test_ac26_preflight_and_an_incompatible_destination` (the preflight half of Task
  38 restated by name; then a missions slot that answers an A mission to a staging position: `RunFailure` of kind
  `invalid_decision`, slot `missions_ab`, rule `not_a_rack_slot`, `inputs["rule_id"] == "F-08"`, the inputs naming the
  pallet's position, the destination's state, the vehicle's node, state and queue, and the raised triggers; no
  `mission.confirmed`, no reservation, `FullReplay` equal before and after). The order of F-21 with five recording slots
  that each answer once (a `decision.applied` sequence area, charging, A/B, C, rest, then the pass repeated); a slot
  asked only for the triggers it listens to (`TIMER` is one of them for the area, missions and charging slots, so a
  slot's `Wait` also asks the others at its instant, and this test counts no such ask as a fault; the stock rest slot
  listens to `VEHICLE_IDLE`, `PLACE_FREED` and `WAY_FREED` and is asked at no timer); `not_permitted` for a rest slot
  that answers `Assign` and for an area slot that answers `Charge`; `attach` receives a stream equal to
  `env.rng("policy.storage")`.
- [ ] Tests (`test_missions_a.py`): with `NearestSlotFirst` and `AppointmentNearest` on SR-01: every pallet of order 1
  reaches a rack slot; each slot is `RESERVED` from the confirmation, `OCCUPIED` and its pallet's `entered_at` set at
  the end of the base drop-off (K-05, C-01); the line's next production starts at each pick-up end; K-06: a rack of
  two slots (`N_x` = `N_y` = 1, `R` 1, one level) and three pallets ready: the third waits on its stand, its line
  waits with it, and its A mission is confirmed at the instant a slot is freed (`POSITION_FREED`); Review Focus 2 (A
  half): `plant.fleet_of("A").assign(pallet, area_position, vehicle)` from a test process raises `InvalidDecision`
  with rule `not_a_rack_slot` and nothing changes; Review Focus 3: a storage slot that answers the slot reserved in
  the same round fails with slot `storage`, rule `not_a_free_slot`, the first mission applied; an A mission by a B
  vehicle under separate management is `wrong_fleet`; `PlantInvariants` after every event.
- [ ] Tests (`test_round.py`), the view's lengths: `distance` equals the length of plan 2's composed leg for a rack
  slot to a staging position (entering from the left) and for a staging position to a dock (leaving to the right), and
  is cached (a second call asks no router); `route_length` of a vehicle in a row includes its head; `start_node` of a
  vehicle on a rest move is `TravelExecutor.stop_node`, and with `pick_up` in a row it is the node past the row's
  junction (W69); `ordinal` is creation order across removals; the trigger sets
  hold `PLACE_FREED` and `ROW_LEFT`, and `MISSIONS_C_TRIGGERS` `MISSION_REVOKED`.
- [ ] Implement.
- [ ] Focused run of `tests/intralogistics/plant`, full suite.
- [ ] Commit `feat(plant): the plant's decision round, view and controller; storage and A missions`.

**Acceptance (gate):** plan 1's gate test `test_three_transfers_keep_the_018_times` passes unchanged.

### Task 42 — Area assignment, columns, commitment and B missions (A-10 to A-13, A-30 to A-32, C-04, C-05, F-10)

Amended 2026-12-06: the paragraph **Task 42** of "Amendment of 2026-12-06" above holds where it differs from the text below.

**Create:** `tests/intralogistics/plant/test_areas.py`, `tests/intralogistics/plant/test_missions_b.py`.
**Modify:** `plant/orders.py`, `plant/rules.py`, `plant/coordinator.py`, `plant/view.py`, `plant/control.py`,
`plant/events.py`, `tests/intralogistics/plant/policies.py`, `tests/intralogistics/plant/support.py`
(`PlantInvariants`: C-04, A-11).

**Interfaces (produces):**

```python
# plant/orders.py
class ShippingOrder:  # this task adds
    area: StagingArea | None
    dock: Dock | None
    assignment: int | None  # A-11's sequence number over the run, from 1
    assigned_at: float | None

    def requested(self, sku: SKU) -> int: ...
    def committed(self, sku: SKU) -> int: ...  # C-04, never decremented by a delivery
    def residual(self, sku: SKU) -> int: ...
    @property
    def expected(self) -> tuple[Position, ...]: ...  # A-30: the first q of (column 11 .. 1) x (row 3, 2, 1)
    @property
    def open_column(self) -> int | None: ...  # A-31, by the order's history; None before the assignment
    def dropped(self, position: Position) -> bool: ...  # its drop-off for this order happened
    def used(self, position: Position) -> bool: ...  # dropped and then emptied (A-32)


# plant/control.py
class PlantTrigger(StrEnum):  # this task adds
    AREA_ASSIGNED = "area_assigned"
    COLUMN_OPENED = "column_opened"
    PALLET_STAGED = "pallet_staged"
    ROW_LEFT = "row_left"

    # plant/view.py (PlantView adds)
    def eligible(self) -> tuple[ShippingOrder, ...]: ...  # A-11: issued, not completed, never assigned
    def areas(self) -> tuple[StagingArea, ...]: ...  # by (dock, area)
    def free_areas(self) -> tuple[StagingArea, ...]: ...
    def order_of(self, area: StagingArea) -> ShippingOrder | None: ...
    def stock(self, sku: SKU) -> tuple[Pallet, ...]: ...  # available in racks (C-03), by rack, then index
    def commitment(self, pallet: Pallet) -> ShippingOrder | None: ...
    def drop_position(self, order: ShippingOrder) -> Position | None: ...  # A-31's next allowed position
    def retrieval(self, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]:
        ...
        # asks the retrieval slot; each answer an available pallet of `sku`, without repetition, else
        # InvalidDecision("pallet_not_available" | "wrong_sku", slot="retrieval"); reserves nothing


# plant/events.py
@event_type("order.assigned")
class OrderAssigned(DomainEvent):
    order: str
    area: str
    dock: str
    sequence: int


@event_type("column.opened")
class ColumnOpened(DomainEvent):
    order: str
    area: str
    column: int


@event_type("commitment.made")
class CommitmentMade(DomainEvent):
    order: str
    pallet: str
    mission: str


@event_type("commitment.released")
class CommitmentReleased(DomainEvent):
    order: str
    pallet: str
    mission: str
    reason: str  # "revoked" | "replaced"
```

Rules fixed here. `AssignArea` (applied by `PlantCoordinator.apply`), refusals in order: an order or area not of this
plant (`unknown_order`, `unknown_area`); the order not eligible (`order_completed`, or `order_assigned_once` for any
second assignment, also after its area was freed, A-11); the area not free (`area_not_free`, A-01, A-13). Applying: the
order gets the area, its dock and the next assignment sequence number (A-11), the dock's queue gains it (T-02, used by
Task 43), the area's position memory is reset (A-32), `order.assigned`, `COLUMN_OPENED` for column 11 and
`AREA_ASSIGNED` are raised, and admission is checked at once (F-21; Task 43 implements admission). B missions, refusals
of `PlantRules.check_assign` after Task 41's: destination not a staging position (`not_a_staging_position`); its area
assigned to no order (`no_order`); the pallet committed (`pallet_committed`, C-03); `residual(sku) == 0`
(`no_residual`); destination not `drop_position(order)` (`wrong_position`, A-31, also for a queued mission). Confirming
commits the pallet (`commitment.made`, C-04). `check_replace` (plan 1's `replace_pallet` checks its routes from the node
where the mission's turn begins: the vehicle's start node, which during a charge travel is the node it left, or the
previous mission's destination when the mission is queued behind one; E-08 recomputes the origins after a charge): the
mission not B (`not_b_mission`, F-10), another SKU (`wrong_sku`, C-05), a committed pallet (`pallet_committed`);
applying swaps the commitment in one step (`commitment.released` with `replaced`, then `commitment.made`). Revoking a B
mission releases its commitment (`commitment.released` with `revoked`); the position reopens by plan 1's reservation
release (A-31). A staging position's drop-off end (the area's `dropped_off` hook) marks it dropped for the order, raises
`PALLET_STAGED`, and opens the next column when every expected drop-off of the current one has happened
(`column.opened`, `COLUMN_OPENED`). `PlantRules.departed(agv, node)` (plan 1's hook, Task 9) raises `ROW_LEFT`, subject
the area, when `node` is one of a row's access nodes (W59, companion F-34); a departure into the row raises it too,
which only asks the mission slots again. The hook as plan 1 has it passes only the node left (`travel.py:1414`), not the
node entered; plan 2's Task 26 decides whether the next node is added to `MissionRules.departed` or the direction is
kept in the executor's record, and this rule reads whichever it left (with the next node, a departure out and a
departure into the row can be told apart; without it, `ROW_LEFT` is raised for both, as the sentence above already
allows).

`policies.py` adds `ReleaseFirstFree` (area assignment: eligible orders by (appointment, sequence); the first with
`now >= release` gets the first free area by (dock, area); otherwise `Wait(until=the next release)`), `OldestPallet`
(retrieval: available pallets of the SKU by (`entered_at`, id)), and the B half of `AppointmentNearest` (after the A
requests: assigned orders by (appointment, sequence), SKUs in composition order with positive residual, the pallet
from `view.retrieval`, the destination `drop_position`, the free B (or AB) vehicle of least `(route cost to the
pallet's node, id)`).

- [ ] Tests (`test_areas.py`): area assignment: eligible orders only; a second assignment of an order fails
  `order_assigned_once` (the area-freed and completed cases are AC-38 in Task 43); an area holding an order fails
  `area_not_free`; sequence numbers increase over the run and two assignments at one instant take them in application
  order; an assignment reserves no pallet and needs no vehicle (A-10, A-12); `expected` for `q` 4 is (3, 11), (2, 11),
  (1, 11), (3, 10); `drop_position` follows it, skips reserved positions so that three B missions coexist in column
  11, returns a revoked mission's position again (no skipping), and opens column 10 only after the three drop-offs, by
  history (a pallet on the way or a reservation does not count); `ReleaseFirstFree` waits until the release.
- [ ] Tests (`test_missions_b.py`): AC-03: `test_ac03_a_pallet_is_committed_once` ((a) a joint controller yields B
  missions (P, O1) and (P, O2): the first applied, the second fails with slot `controller`, rule `pallet_taken`,
  `rule_id` C-03, the diagnosis naming P; one mission, one `commitment.made`; (b) a missions slot answers (P, O1) and
  is asked again in the round: its view has `commitment(P) is O1` and P not in `stock(S)`; no failure). AC-04:
  `test_ac04_revoking_a_queued_b_mission` (P available again, `residual` + 1, the position back as `drop_position`,
  the queue and the expected origins of the mission after it recomputed, `commitment.released` with `revoked`, no
  reservation without owner). AC-05: `test_ac05_a_started_b_mission_keeps_its_pallet` (a B mission in
  `unloaded_travel`: a slot's `Revoke` fails with `mission_started`, and in a second run a `ReplacePallet` fails the
  same way; nothing applied; the pallet in its slot with its exit reservation). AC-32:
  `test_ac32_a_held_node_is_waited_for_on_the_same_route` (under `WaitOnly` a B vehicle's route passes `W0:3` while an
  A vehicle serves a slot there: the B vehicle is in `traffic_wait` until the node is freed and resumes with no new
  `agv.routed`; no failure). AC-40: `test_ac40_retrieval_answers_reserve_nothing` (O1 and O2 assigned with residual of
  S, pallets P1 and P2, two free vehicles; the missions slot asks retrieval for O1, then O2, and confirms (O2, P1):
  only that confirmation commits P1; the next view's `retrieval(O1, S)` and `stock(S)` exclude P1; O1 is not served
  first because it was asked first; an answer that uses P1 twice fails at its second decision). Review Focus 2 (B
  half): a direct `fleet_of("B").assign(...)` to (3, 10) while column 10 is closed raises
  `InvalidDecision("wrong_position")`; a queued B mission to a closed column is refused the same way. Replacement with
  another pallet of the same SKU keeps one commitment; with another SKU fails `wrong_sku`; a replacement on an A
  mission fails `not_b_mission`; a B vehicle with no mission after its drop-off is sent out of the area by
  `NearestParking` (A-34); `ROW_LEFT` raised, subject the area, at each departure from a row's access node (out to its
  junction, and into the row), and at no other node of the row; `PlantInvariants` with C-04 and A-11.
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): area assignment, staging columns, commitment and B missions`.

### Task 43 — The yard, admission, C missions and departure (T-01 to T-07, A-13, A-33, A-34, F-08)

Amended 2026-12-06: the paragraph **Task 43** of "Amendment of 2026-12-06" above holds where it differs from the text below.

**Create:** `tests/intralogistics/plant/test_trucks.py`, `tests/intralogistics/plant/test_missions_c.py`,
`tests/intralogistics/plant/test_sr01.py`.
**Modify:** `plant/orders.py`, `plant/rules.py`, `plant/coordinator.py`, `plant/view.py`, `plant/control.py`,
`plant/events.py`, `tests/intralogistics/plant/policies.py`, `tests/intralogistics/plant/support.py`
(`PlantInvariants`: T-04).

**Interfaces (produces):**

```python
# plant/orders.py
class ShippingOrder:  # this task adds
    truck: Truck | None  # from the admission to the departure
    entered_at: float | None
    loading_end: float | None

    @property
    def pick_column(self) -> int | None: ...  # A-33
    def picked(self, position: Position) -> bool: ...
    @property
    def completed(self) -> bool: ...


# plant/control.py
class PlantTrigger(StrEnum):  # this task adds
    COLUMN_DONE = "column_done"
    AREA_FREED = "area_freed"
    TRUCK_IN_YARD = "truck_in_yard"
    TRUCK_ADMITTED = "truck_admitted"
    DOCK_FREED = "dock_freed"
    ORDER_COMPLETED = "order_completed"

    # plant/view.py (PlantView adds)
    def docks(self) -> tuple[Dock, ...]: ...
    def dock_queue(self, dock: Dock) -> tuple[ShippingOrder, ...]: ...  # T-02, not yet entered, in sequence order
    def yard(self) -> tuple[ShippingOrder, ...]: ...  # trucks arrived and not entered, by arrival then sequence
    def pick_pallets(self, order: ShippingOrder) -> tuple[Pallet, ...]:
        ...
        # A-33: in the order's pick column, without an exit reservation, by decreasing row

    def truck_position(self, order: ShippingOrder) -> Position | None: ...  # first free position of its truck


# plant/events.py
@event_type("truck.yard_arrived")
class TruckYardArrived(DomainEvent):
    order: str
    dock: str | None  # the dock is None while unassigned


@event_type("truck.admitted")
class TruckAdmitted(DomainEvent):
    order: str
    dock: str
    truck: str


@event_type("column.done")
class ColumnDone(DomainEvent):
    order: str
    area: str
    column: int


@event_type("area.freed")
class AreaFreed(DomainEvent):
    area: str
    order: str


@event_type("order.completed")
class OrderCompleted(DomainEvent):
    order: str
    loading_end: float
    truck: str
```

Rules fixed here. At an issue the coordinator schedules the truck's arrival at `actual_arrival` when it is before the
horizon (T-01): at that instant the order's `actual_arrival` becomes visible, `truck.yard_arrived` is emitted and
`TRUCK_IN_YARD` raised. Admission (T-03) runs in `before_round` after production, for each dock in index order, and at
once after an `AssignArea`: when the dock holds no truck, only the first entry of its queue whose truck has not
entered is considered; it enters when its truck is in the yard: `Truck(env=env, dock=dock, capacity=TRUCK_CAPACITY,
name="truck-order-<sequence>")` (plan 2 emits `entity.created`, `truck.arrived`, raises `TRUCK_ARRIVED`), then
`truck.admitted` and `TRUCK_ADMITTED`; otherwise no later truck enters. C missions, refusals of
`PlantRules.check_assign`, in this order: the truck of the pallet's order is not at its dock (`truck_absent`, F-08);
the destination is not a position of that truck (`wrong_truck`, T-04); the pallet is not in the order's pick column
(`column_not_current`, A-33). A staging position's pick-up end (the area's `picked_up` hook) marks it picked; when
every expected pick-up of the pick column is done, `column.done` and `COLUMN_DONE`; when it was the order's last, the
area is freed (A-13: `area.freed`, `AREA_FREED`; the order keeps its area id, sequence and dock link).
`PlantRules.concluded` of a C mission: when the truck holds the order's `q` pallets, `truck.depart()` (plan 2), then
`order.completed` with `loading_end` now (T-07), the dock freed (`DOCK_FREED`), `ORDER_COMPLETED` raised and admission
run at the next pass. A C vehicle with no pallet to pick waits where the rest slot sends it (A-34).

`policies.py` adds `AssignmentNearest` (missions C: orders whose truck is at its dock, by assignment sequence; the
first pallet of `pick_pallets`, by decreasing row; the free C vehicle of least `(route cost to the pallet's node,
id)`; the destination `truck_position(order)`; one decision per answer, no queue).

- [ ] Tests (`test_trucks.py`): AC-01: `test_ac01_a_later_truck_never_overtakes` (one dock, two areas, O1 assigned
  before O2, O2's truck in the yard, O1's absent, the dock free: the dock stays free until O1's truck arrives, which
  enters at its arrival; O2 enters only after O1 leaves; the same with both assignments in one round, where the
  application order decides). AC-02: `test_ac02_a_truck_enters_with_its_area_empty` (it enters and holds the dock;
  `pick_pallets(O1)` is empty and no C mission into O1's truck is valid until a pallet of O1 is in column 11: one
  naming a staged pallet of another order fails `wrong_truck`; after O1's first drop-off its C mission is accepted).
  AC-43: `test_ac43_a_hundred_trucks_wait_in_the_yard` (one dock occupied, 100 trucks arrive: no `Truck` entity for
  any of them until admitted, none refused, no network node occupied by them, admitted in queue order, arrived = in
  yard + at dock + departed at every event). AC-38: `test_ac38_an_order_is_assigned_once` (O1 in area A1: assigning O1
  to A2 fails `order_assigned_once`, again after O1's last C pick-up while its truck is still at the dock, again after
  O1 is complete; each failure changes nothing (separate runs); O2 gets A1 once freed; O1 is once in its dock's queue
  and keeps area, sequence and dock). Review Focus 4: `test_a_one_pallet_order_with_Q_33` (expected positions (3, 11)
  only, no `column.opened` for 10, the truck leaves at the vehicle's exit after one pallet).
- [ ] Tests (`test_missions_c.py`): AC-06: `test_ac06_a_new_order_behind_a_vehicle_still_in_the_row` (`Q` 1; O1's last C
  pick-up done with the C vehicle still in row 3, O1's truck at the dock: assigning O2 to the area is valid; O2's B
  mission to (3, 11) is confirmed; its vehicle waits off the junction until the C vehicle has left row 3; O1 stays in
  its dock's queue until its truck leaves; O2's truck queues behind it). AC-07: `test_ac07_lanes_of_a_generated_area` on
  SR-01's network under `WaitOnly`: (a) a B and a C vehicle for row 2: one at a time, the other waits on the node before
  the junction (amended 2026-12-05, review of stage 4, section 7, point 8: this holds for a vehicle that arrives by a
  composed route, and, since W69, for one whose rest or make-way move was pre-empted for the mission, which does not
  come to rest on the junction; the cases W69 leaves open are not asserted); (b) B drops off in row 1 while C picks up
  in row 3 and a second B enters row 2: three vehicles in the
  area, no `traffic.wait_started`; (c) a B vehicle in row 3 finishes while two vehicles pass on backbone B: it leaves by
  the left access and nothing enters row 3 meanwhile; (d) a mission whose in-row path crosses an occupied position:
  `invalid_decision` with `lane_blocked` (A-21). AC-08: `test_ac08_columns_open_by_history` (`Q` 4, drop-offs at (3,
  11), (2, 11), (1, 11) done, C has picked (3, 11): `drop_position` is (3, 10); column 10 holds only row 3; (3, 11) is
  not offered again). AC-09: `test_ac09_the_third_pallet_still_on_board` (`Q` 4, two drop-offs of column 11 done, the
  third pallet on board: a B mission to (3, 10), current or queued, fails `wrong_position`; C picks the two pallets
  present and its pick column stays 11 until the third is picked). AC-20: `test_ac20_one_vehicle_inside_a_truck` (shared
  C, two C vehicles, one truck: the second, arriving loaded while the first drops off, waits outside the dock node; the
  truck leaves at the last exit, not at the last drop-off; each C mission's distance counts 13.6 m of truck bed once).
  AC-36: `test_ac36_replacing_and_revoking_without_losing_commitments` (a B mission not started given another pallet of
  the same SKU: one commitment kept; a C mission not started revoked: its pallet stays committed to its order in staging
  and `pick_pallets` of no other order lists it; the batches and lines are unchanged; a B replacement with another SKU
  fails `wrong_sku`). Review Focus 5: a rest slot answering `Stay` for a B vehicle on the junction `B:2` after it
  left row 2 fails with `stay_on_service_node` (the slot has no memory of having answered: plan 1 leaves the vehicle
  out of `view.idle_vehicles()` until the round's decisions end, review of stage 4, section 7, point 7; and the round
  checks the stay rule only when the vehicle is raised idle in that round and the
  search finds a node at that instant, review M3: the test is set up so that both hold).
- [ ] Test (`test_sr01.py`): `test_sr01_runs_to_its_horizon_with_test_policies`: SR-01 with `test_controller` and the
  fixed demand of §16.1, `PlantInvariants` after every event: no failure; orders 1 and 2 complete (their trucks leave
  before 3600); orders 3 to 5 wait for an area (§16.1); 30 pallets requested, every created pallet accounted for by
  C-07; the trace of the run has 5 orders. This is the gate of design §11 row 3.
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): the yard, dock admission, C missions and truck departure`.

**Acceptance (gate):** SR-01 runs to its horizon with test policies; orders 1 and 2 complete.

### Task 44 — Shared and dedicated management, and charging in the plant (F-02, F-03, F-05, F-14, F-15, E-01 to E-09)

Amended 2026-12-06: the paragraph **Task 44** of "Amendment of 2026-12-06" above holds where it differs from the text below.

**Create:** `tests/intralogistics/plant/test_management.py`, `tests/intralogistics/plant/test_charging.py`,
`tests/intralogistics/plant/test_slot_contract.py`.
**Modify:** `plant/rules.py`, `plant/view.py`, `plant/control.py`, `plant/events.py`,
`tests/intralogistics/plant/policies.py`.

**Interfaces (produces):**

```python
# plant/control.py
class PlantTrigger(StrEnum):  # this task adds
    DEDICATION_ENDED = "dedication_ended"

    # plant/view.py (PlantView adds)
    def dedication(self, agv: AGV) -> Truck | None: ...
    def dedicated_to(self, truck: Truck) -> AGV | None: ...


# plant/events.py
@event_type("dedication.started")
class DedicationStarted(DomainEvent):
    agv: str
    truck: str


@event_type("dedication.ended")
class DedicationEnded(DomainEvent):
    agv: str
    truck: str
    reason: str  # "departed" | "charging"
```

Rules fixed here. Shared management (F-02, W29): one fleet `fleet-AB` of one type, every vehicle a candidate for A and
B missions, `wrong_fleet` never raised between A and B; F-05's placement is Task 38's. Dedicated management (F-03):
refusals of `check_assign` for a C mission: the vehicle is dedicated to another truck (`dedicated_elsewhere`); the
truck has another dedicated vehicle (`truck_dedicated`); `PlantRules.confirmed` of a vehicle's first C mission for a
truck dedicates it (`dedication.started`); the dedication ends when the truck leaves or the vehicle is sent to charge
(`dedication.ended`, `DEDICATION_ENDED` with the truck as subject). E-08, in `PlantRules.charging` of a C vehicle
(both management modes): every C mission of its queue is revoked through the fleet (each `mission.revoked`; the
pallets stay committed in staging; `MISSION_REVOKED`), and its dedication ends with `charging`; an A or B vehicle
keeps its queue (plan 1 recomputes the expected origins). Amended 2026-12-05 (review of stage 4, M4 and section 7):
`Fleet.revoke` checks the followers' legs and reads battery state through `_reachable`, so a revoke inside a charging
notification can fail the run `battery_depleted` (`_fail_if_emptied`), and a vehicle at a level of exactly 0 on a
station has its revoke refused `unreachable`. Both are plan 1's behaviour, tested there; the plant's E-08 test (AC-11)
keeps the level above 0 so that its revocations are not refused, and does not assert them. Nothing else of charging is
plant code: the decision points (E-04), the queue at a full station (E-07, W48), the place held until departure (E-05,
E-06), no mission before
leaving the station (F-15) and the pre-emption of a rest move (F-14, W47) are the generic layer's (plan 1, Task 9).

- [ ] Tests (`test_management.py`): AC-23: `test_ac23_a_shared_pool_has_no_partition` (`N_A` = `N_B` = 1 shared:
  `AB-1` starts in `parking-A`, `AB-2` in `parking-B`, each of capacity 1; first only A requests: both serve A; then
  only B requests: both serve B). AC-10: `test_ac10_a_vehicle_leaving_an_area_is_pre_empted` (shared AB: a vehicle
  ends a B drop-off with no mission; `NearestParking` sends it out of the area (a `Stay` there would be invalid); an A
  pallet becomes ready during its move; the missions slot assigns it: the move ends at the stop node predicted by
  `TravelExecutor.stop_node` (`Fleet.start_node(agv, pick_up=)`, W69), `parking.released` with `preempted`, the
  distance, time and energy of the move counted,
  the unloaded leg starts there). Dedicated C: a vehicle's first C mission for truck X dedicates it; a mission for
  truck Y fails `dedicated_elsewhere`; another vehicle's mission for X fails `truck_dedicated`; X's departure ends the
  dedication with `departed`.
- [ ] Tests (`test_charging.py`): AC-48: `test_ac48_sr02_charges_before_any_mission` (SR-02 with `test_controller`: at
  0 each vehicle is sent to the station of its interface, its parking place freed when it leaves; each arrives after
  11 m at 13.0 with level `0.1989` (`approx(abs=1e-12)`), charges for 801.1 s to 814.1, takes no mission before its
  `charging.left`, and its station place is freed when it leaves). AC-11:
  `test_ac11_a_dedicated_vehicle_sent_to_charge_loses_its_truck` (dedicated C vehicle V1 with a mission in progress
  and two queued C missions for truck X, battery active, `ThresholdThenFull`, V1 below the threshold during the
  mission: the mission completes; before the next would start V1 is sent to charge; the two queued missions are
  revoked with their pallets still committed to X's order in staging; `dedication.ended` with `charging`; V2's C
  mission for X is then accepted; V1 after its charge is not dedicated to X and its mission for X is accepted only
  when V2's dedication has ended). AC-30: `test_ac30_physical_updates_then_the_round` (at t = 10 a B drop-off ends, a
  truck first in its queue arrives, an A vehicle concludes below its charging threshold and a pallet becomes ready:
  the pallet is in staging and the truck admitted before the first slot is asked; the slots are asked area, charging
  (the vehicle sent to charge), A/B (that vehicle not among `free_vehicles`), C, rest; no queued mission starts before
  the charging slot was asked).
- [ ] Tests (`test_slot_contract.py`): AC-41: `test_ac41_each_slot_decides_only_what_f24_lists` (for each slot a
  minimal live state: each permitted decision applied changes only what F-24 lists, compared on a state snapshot; a
  decision naming an object of another plant fails `unknown_order`, `unknown_area`, `unknown_vehicle`,
  `unknown_mission` or `unknown_station`; one outside F-24 fails `not_permitted`; `Wait(until=now + 5)` asks the slot
  again at that instant, `Wait(until=now)` fails `wait_not_later`; no view lists an order before its issue, none has a
  deviation attribute, `actual_arrival` is None before the arrival, and `dir(view)` holds no random stream). AC-37:
  `test_ac37_free_flow_keeps_every_rule_but_circulation` (`congestion` false: two C vehicles and one truck, one inside
  at a time with the other in `operational_wait`; no drop-off into an occupied slot; a full station queues and a move
  to a full parking area fails `parking_full`; a staging row with a pallet on the way refuses `lane_blocked`; no
  `traffic.wait_started` in the run).
- [ ] `test_sr03a_runs_with_test_policies` (not AC-53, which is plan 4's): SR-03A with `test_controller` and a fixed
  demand of ten orders: no failure, each of the four AB vehicles concludes A and B missions, `PlantInvariants` hold.
- [ ] Implement.
- [ ] Focused run, full suite.
- [ ] Commit `feat(plant): shared and dedicated management, and charging in the plant`.

**Acceptance (gate):** SR-02 and SR-03A run to their horizons without failure; part B reviewed against design §6 and
companion §6 to §12.

## Self-review

- Spec coverage: P-01 to P-08 and the `production_line` kind (Task 40); F-06 to F-08 for A, F-20 to F-25, K-05, K-06,
  storage as a helper, plan 1's coordinator and fleet hooks filled, the trigger sets of F-24 with W55 (Task 41);
  A-10 to A-13, A-30 to A-32, C-03 to C-05, F-09
  and F-10, retrieval as a helper (Task 42); T-01 to T-07, A-13, A-33, A-34, the end-to-end SR-01 run of §11 row 3
  (Task 43); F-02, F-03, F-05, E-04 to E-09 in the plant, F-14 and F-15 through the generic layer, the slot contract
  of F-24 (Task 44). C-07 and the other invariants of design §9 run after every event in every scenario test.
- Types: `ProductionLine`, `Batch`, `PlantTrigger`, the trigger sets, `AssignArea`, the slot protocols,
  `PlantController.decide`, `PlantView`'s queries (with `distance`, `route_length`, `start_node` and `ordinal`),
  `PlantRules`, `PERMITTED`, `PLANT_RULES`, `PLANT_RULE_IDS`, `ShippingOrder`'s fields, the recorded state of
  `production_line` and the plant events are the names part C and plans 4 and 5 consume.
- Proportion: signatures, rules by id, test names and the companion's values; no bodies.
