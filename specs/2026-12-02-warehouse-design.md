# Pallets, a reworked fleet layer and the plant warehouse

- **Status:** approved by Davide on 2026-12-02 (revision 3, with W17 confirmed); approval is not verification
  evidence. Plan 1 implemented on `feature/warehouse` at `2621453c` (its code is that of `0418a6a4`, W63); the
  commit that completes its acceptance record, `specs/research/2026-12-02-warehouse-1-acceptance.md`, follows.
  Plan 2 implemented on `feature/warehouse`: its code is that of the head of stage 4 (`83389e75` with the fix wave of
  its final review and ruling R1, W67); the commits that follow `83389e75` hold its documentation, the amendments to
  five documents and its acceptance record, `specs/research/2026-12-02-warehouse-2-acceptance.md`, whose long gates are
  run on the final tree. Plan 3 implemented on `feature/warehouse`: its code is that of `f592cf7d` (the head of stage
  5c, after the fix wave of its final review); the commit that follows holds the amendments to this document and to
  the companion and the acceptance record, `specs/research/2026-12-02-warehouse-3-acceptance.md`, whose release gates
  were run on that code. Plan 4 implemented on `feature/warehouse`: its code is that of `dd9ed5a2` (the head of stage
  6, Tasks 51 to 59 with the fix rounds of their reviews); the commit that follows holds the amendments to this
  document and to the companion and the completed acceptance record,
  `specs/research/2026-12-02-warehouse-4-acceptance.md`, whose gates were run on that code. Plan 5 implemented on
  `feature/warehouse-studio`, whose head when its documentation was written is `eec58a4b`; its acceptance record is
  `specs/research/2026-12-02-warehouse-5-acceptance.md`. Its Task 69 (the plant frame) was built after the rebase onto
  plan 3 by stage 7b (`specs/research/2026-12-02-warehouse-stage-7b-result.md`), which meets §10 "Studio shows the
  plant" and §11 row 5. All five plans are implemented on `feature/warehouse`; the final review of the whole branch
  (`specs/research/2026-12-02-warehouse-final-review.md`) and the fix round that answered it (2026-12-08, W89 to W93)
  leave no task of plans 1 to 5 open. What the round deferred is listed, for the release after 0.19.0, under "Left open,
  and for whom" at the end of plan 4's amendment and in the changelog's known limits.
- **Baseline:** `main` at `814bde89` (version 0.18.0 released, plus CI and dependency commits; the PyPy lanes
  run PyPy 3.12).
- **Branch:** `feature/warehouse`, from `main`. This work is the 0.19.0 release.
- **Amends:** the [AGV traffic design](2026-11-21-agv-traffic-design.md) (the fleet coordinator's part in waits,
  give-ups, make-way moves and energy), the [layout-only design](2026-11-23-layout-only-models-design.md) (the
  closed sets of component kinds) and the [Studio map design](2026-11-25-studio-map-design.md) (the shapes it
  reserved for this release). The last task of each plan appends an amendment section to the document it changes.
- **Companion:** `specs/2026-12-02-plant-warehouse-model.md` (written after this design was approved) holds
  the rules of the plant model in full: geometry, sizing formulas, demand, KPI definitions, reference scenarios
  and acceptance cases. This document decides the architecture; the companion is the reference for numbers and
  formulas.
- **Plans:** nine files, listed in §11 with their task ranges: `plans/2026-12-02-warehouse-1a-groundwork.md`,
  `-1b-fleet-layer.md`, `-1c-migration.md`, `-2-components.md`, `-3a-configuration-and-builder.md`,
  `-3b-rules-and-slots.md`, `-3c-trace-kpis-failures.md`, `-4-demand-and-policies.md`, `-5-studio.md`. Plans 1 (its
  three files), 2, 3 (its three files), 4 and 5 are implemented (see the status); the fix round that follows the final
  review (2026-12-08) is recorded in `research/2026-12-02-warehouse-final-fixes-result.md` and in W89 to W93.
- **Decision ids:** `W1` to `W93` (W66 closed by W68; W70 and W71 are Davide's rulings of 2026-12-06 at the gate of plan 3a, Task 37; W72 to W78 are
  rulings of the evening of the same day, taken by the coordinator on Davide's delegation, §4; W79 to W87 are the coordinator's rulings of 2026-12-07 on the review of stage 5, on the same delegation, measured by the fact that 0.19.0 is a first version of a warehouse benchmark simulation environment; W88 is the coordinator's ruling of 2026-12-07 on the order of service; W89 to W93 are the coordinator's rulings of 2026-12-08, on the same delegation: W89 confirms plan 4's P4-D5 on what a generator may declare, W90 renames the named policy of missions A and B, and W91 to W93 follow the final review of the whole branch, `research/2026-12-02-warehouse-final-review.md` (W91, a seed's demand across interpreters and platforms, with the trace's hash as the identity of a demand; W92, the time a line waits for a pick-up as a KPI of `PlantKPIs`; W93, the reference table of the named policies), and W82 is amended on the same day (the standstill filter)), recorded in §4 of this document (W1 to W88: its table ends at W88) and, for W89 to W93, as rows of the "What was checked" table of the amendment at the end of plan 4, below, where their text stands. `W1` to `W32` are approved; `W33` to `W58`
  were taken while the plans were written. Of those, Davide confirmed W36, W37, W46 to W50, W54 and W55 and ruled on
  W53 on 2026-12-02; he confirmed the others as a whole on 2026-12-05. W60 and W61 are his rulings of 2026-12-03 on the two points the
  review of stage 1 left open; W62 is his confirmation of the same day of a ruling of stage 2, and W63 his ruling of
  the same day on finding 1 of the plan 1 evidence. W64 and W65 are his rulings of 2026-12-04 on an open point of the
  stage 3 result and on one of the review of plan 1. W67 is his ruling of 2026-12-05 on R1 of stage 4, and W66 in part
  his ruling of the same day on the retry gap of the stock rest slots.
- **Builder check:** a reviewer read revision 1 on 2026-12-02 as a builder would. Its seven questions, three
  corrections and four contradictions are answered in the text (W14, W16, W17, W25 to W30, §5.3 to §5.7) and
  listed in §15.

## 1. Outcome and boundaries

### 1.1 Intent

Simulatte's intralogistics package moves quantities of a SKU between warehouses that hold aggregate stock, with a
fleet coordinator that both carries out the transports and decides most of what the vehicles do. That is enough to
study traffic. It is not enough to study how a warehouse is run: where a pallet is stored, which pallet is
retrieved for which order, how staging areas and docks are used, when vehicles charge.

Release 0.19.0 lets a user build a complete finished-goods warehouse of a plant from a configuration (production
lines, racks, staging areas, loading docks, three fleets, parking and charging) and run their own methods on it:
their own demand, and their own logic for every decision the system leaves open. The physical rules are fixed and
checked by the simulator, so two methods run on the same configuration and the same demand are comparable. This is
meant as the first shared reference model for research on warehouse operations; others can follow on the same
generic components.

### 1.2 Goals

| # | Goal | Limitation of 0.18.0 it removes |
|---|---|---|
| 1 | Pallets are individual objects held in positions; a mission moves one pallet from one position to another | Stock is a number per SKU; nothing can be said about a particular pallet |
| 2 | The fleet layer carries out missions and takes no decision of its own | `FleetCoordinator` decides charging, charger choice, rest, clearing and re-queueing in code the user cannot replace |
| 3 | Every decision is taken by a slot the user fills, through one mechanism, and is validated before it is applied | Five protocols and several callbacks with different shapes; some decisions hard-coded |
| 4 | Multi-level racks, staging areas, docks with trucks and single-position stands exist as generic components | Only `Warehouse`, `ParkingArea` and `ChargingStation` |
| 5 | A builder turns a plant configuration into a layout and a runnable model; a sizer derives the configuration from the demand | `build_simple_system` builds one fixed five-node line |
| 6 | KPI collectors for the plant: order service, trucks, docks, racks, staging areas, missions, vehicle time by exclusive state, traffic and energy | Fleet utilisation and order averages only; no energy, no time by state |
| 7 | A demand contract with a recorded trace that can be replayed, so that compared methods face identical demand | No way to record and replay exogenous input |
| 8 | Studio draws racks, staging areas, docks, trucks and production lines to scale with their fill state | The shapes are reserved and nothing draws them |
| 9 | A built-in demand generator and named reference policies for every slot (expected in 0.19.0; the release does not wait for them, see W2) | None |

### 1.3 Non-goals

- Other inbound models (pallets that arrive independently of the orders, cross-docking, a transit point).
- Free movement inside a staging area, row changes, or two vehicles in one row (W5).
- Racks deeper than one pallet, vehicles that carry more than one pallet, a pallet grid inside the truck,
  battery swap, lateral accesses to staging areas, reversing and manoeuvring times.
- A slot for truck admission or for the sequence of production batches; both are fixed rules in this release.
- A Gymnasium environment over the joint controller.
- A pluggable source of randomness (a user's NumPy or PyTorch generator in place of `random.Random`); Davide wants it
  in a later release.
- Compatibility with 0.18.0 models. The API is experimental and old names are removed without aliases (W13).

### 1.4 Anti-goals

- Two stock models, or two ways of supplying user logic, in the same library.
- A plant model that runs with a policy the user did not choose.
- Vehicle behaviour that rescues a run without the method under study having asked for it.
- Fixed rules that a user cannot find written down: every rule of the plant model is in the companion document
  and in the guide.
- A second fleet implementation inside the plant layer.

### 1.5 Constraints

- Models are built through the layout only: the network, node capacities, zones and lanes are declared on the
  layout, components take handles, and one traffic controller owns the network's resources.
- Every change of recorded state has an event type with matching deltas, emitted behind `env.wants`; the
  no-subscriber overhead gate of CI holds; observers do not change results.
- Branch coverage of at least 99 %, the import audit of `simulatte.intralogistics`, and a light
  `import simulatte`. The minimum Python is 3.12 from this release (W32), so Python 3.12 syntax is allowed; the
  PyPy lanes run PyPy 3.12.
- A feature updates its guide, API pages, examples run as tests, `CLAUDE.md` and both agent skills in the same
  release. Studio assets are rebuilt and their baselines regenerated.
- Nothing about any use of this work outside the library appears in the repository.

## 2. Evidence from the current code

Read at `be77ac8f`. Paths are under `src/simulatte/intralogistics/` unless stated.

- **The coordinator mixes mechanics and decisions.** `fleet.py` (1,475 lines) runs a mission as one process
  (`_run_mission`, 673–829) and also decides, in hard-coded branches: when to charge (`battery.is_low` in `_rest`,
  `is_critical` in the travel loops), which charger (`_find_reachable_charger`), that a charge always ends at
  100 %, that a slot of a parking area is taken, that service nodes are cleared, and that an order given up for
  traffic goes to the end of the queue. Dispatch, the rest target and replenishment are replaceable; the rest is not.
- **The travel executor decides too.** `travel.py` plans runs by estimated energy (`_affordable_end`), diverts a
  vehicle to a charger by calling the coordinator's `_charge_agv` (`_lacking_energy`, 872–917) and strands it when
  no charger is reachable. There is no switch. The executor and the coordinator call each other's private members.
- **Dispatch depends on the strategy's concrete type.** `type(strategy) in (NearestIdleStrategy,
  RoundRobinStrategy)` selects a fast path; a subclass counts as custom and is offered every order on every tick.
- **Stock is aggregate.** `Warehouse` holds a `simpy.Container` per SKU and `n_slots` pick/put slots;
  `TransferOrder` carries a SKU, a quantity and two warehouses; `agv.current_load` is `dict[SKU, int]`.
- **Simultaneous events have no decision barrier.** `Environment` offers no hook that runs after everything at
  the current instant has been processed. Order within an instant is SimPy's `(time, priority, event id)`.
- **The network is derived once and never changes.** Nothing makes a node or an arc non-traversable during a run.
  A `Zone(capacity=1)` admits one vehicle at a time over its members; with `hold_back=True` its claim starts one
  leg before the first member, so a vehicle does not stand at the access node while it waits for the zone
  (`network.py`, 359–363). Claims over several resources are granted all or nothing. A dead-end branch is claimed
  up to the route's final node inside it; that keeps out a vehicle that cannot reach its stop and does not hold
  the way out.
- **Component kinds are closed sets.** `bind_components` in `layout/binding.py` binds by `isinstance`; the
  layout's `_BUILTINS`, `_BOUND_KINDS` in `layout/auto.py`, `placement_defaults` and `BOUND_KINDS` in Studio's
  `trace/src/layout.ts` list the kinds by name. Studio's facility kinds are hard-coded in seven places of
  `studio/packages/scene`.
- **Experiments.** Replications share seeds across configurations; a failed replication is excluded from the
  intervals and listed as missing, without a reason class. Model parameters are scalars; data files are declared
  with `inputs=` and hashed.
- **Size of the migration.** Of 3,518 test functions, between about 960 and 1,070 (depending on how
  helpers and fixtures are counted) in about 40 modules touch `Warehouse`, `TransferOrder`, `create_order` or
  `build_simple_system`. About 280 are about stock, pick and put,
  replenishment or order semantics; the others use warehouses only as the two ends of a mission. Seven examples,
  four benchmarks, ten documentation pages and both skills use them. Tests read sixteen private members of the
  coordinator.

## 3. Approaches considered

1. **Add the new components beside the existing fleet layer.** A plant coordinator drives `FleetCoordinator`
   through adapter strategies. The least change to recently stabilised code. Rejected: the coordinator keeps
   deciding charging and rest moves in its own code, so the plant's slots would have to work against it, and the
   library would hold two stock models and two styles of user logic.
2. **Rework the fleet layer, then build on it.** Split the coordinator into a mission executor and decision
   slots, make pallets and positions the only stock model, and put the plant layer on top. The largest change:
   it touches the code that about a thousand tests exercise. **Chosen (W11).** It is the only approach in which a user
   meets one mechanism for every decision and in which a later reference model reuses the generic layer.
3. **A self-contained plant module on the traffic primitives.** The plant brings its own executor and registry
   and bypasses the coordinator. The fastest route to a running plant. Rejected: two fleet implementations in one
   library, with Studio support and KPIs written twice.

## 4. Decisions

Decisions W1 to W13, W31 and W32 are Davide's, taken on 2026-12-01 and 2026-12-02. W14 to W30 are the assistant's
calls, made while writing this document; each can be overturned at approval. W33 to W58 were taken while the plans
were written, each in the plan that names it in brackets, and are marked "planning". Davide confirmed W36, W37, W39,
W46 to W50, W54 and W55 on 2026-12-02 and ruled on W53 the same day, replacing its second half; with W39 he decided
W59, which is his. On 2026-12-03 he ruled W60 and W61, the two points the review of stage 1 left open, confirmed W62, and ruled W63 on
finding 1 of plan 1's evidence. On 2026-12-04 he ruled W64 and W65, an open point of the stage 3 result and one of
the review of plan 1. On 2026-12-05 he ruled W67, R1 of stage 4, W66 in part and then W68, which closes W66. W69 was
taken in the fix round after the review of stage 4, after that confirmation; W74 confirms it. The rows say so. On 2026-12-06 he ruled W70 and W71, at the gate of plan 3a's Task 37 (the evidence of W39).
On the evening of 2026-12-06 Davide delegated every decision of the release to the coordinator session, to be taken with the release's goal in
mind: 0.19.0 introduces a first version of a warehouse benchmark simulation environment. From then on a worker that needs a ruling ends its turn
with the question, the evidence and its recommendation, and the coordinator answers; W72 to W78 are such rulings, each recorded as "Decided on
2026-12-06 by the coordinator, on Davide's delegation". Davide, as maintainer, may overturn any of them.
On 2026-12-05 Davide also confirmed, as a whole, every decision that still awaited him (W33 to W35, W38, W40 to W45, W51, W52
and W56 to W58, and the rulings of the work recorded in the acceptance records); each such row says so. The Studio drawing
decisions P1, P2, P5 and P11 of plan 5 are excepted: he will judge them on the finished product. Where one of them contradicts an earlier
decision or a passage of §5 to §11, that passage has been corrected and the earlier decision carries a pointer to it.

| Id | Decision |
|---|---|
| W1 | Everything lives in Simulatte, in two layers. The generic layer has pallets, positions, their holders, missions and the fleet, with no operating rules. The plant layer on top has the builder, the sizer, the fixed rules of the plant, its slots, the demand contract, the KPI collectors and the reference policies. |
| W2 | The release needs the builder and the KPI collectors. A built-in demand generator and reference policies are expected in the same release and do not hold it up. A user can always supply their own demand generator and their own policies. |
| W3 | The plant is a finished-goods warehouse: each truck order triggers the production of its pallets, in batches per SKU, on production lines; pallets of one SKU are interchangeable between orders. |
| W4 | Pallets are individual objects with an identity. |
| W5 | A staging area is a grid of positions, one network node per position. Each row is a lane that admits one vehicle at a time; a vehicle enters along its row, serves its position and leaves by the side it entered. No row changes. |
| W6 | User logic fills decision slots. The coordinator calls a slot only after all physical updates of the current instant are done, validates each decision against the current state, applies it before asking for the next, and halts the run on an illegal decision. A slot receives a read-only view of the live state. A user fills single slots or supplies one controller that takes all decisions. |
| W7 | The plant layer has no default policy. The builder refuses to run until every required slot is filled, and reference policies are chosen by name. |
| W8 | What a blocked vehicle does and when, where and for how long a vehicle charges are slots. The reference implementations are "wait only" and "charge at a threshold, to full". The behaviours of 0.18.0 remain selectable by name. For every method: an unresolved deadlock or an empty battery ends the replication as failed, with a diagnosis; a loaded vehicle never abandons its pallet; vehicles do no energy planning of their own. |
| W9 | The builder takes a complete configuration; the sizer is a separate pure function that produces one from the demand and target utilisations, computing with exact fractions. Demand is a generator of orders, recorded as a trace that can be replayed. The engine accepts orders of 1 to 33 pallets; the built-in generator and the sizer assume one size per scenario. Production and truck admission are fixed rules. KPIs follow the definitions of the companion document. Records, random streams and replications use Simulatte's existing tooling. |
| W10 | Studio draws the new elements to scale with their fill state. No new panels. |
| W11 | The fleet layer is reworked first (approach 2 of §3). |
| W12 | The aggregate `Warehouse`, the quantity-based `TransferOrder` and what depends only on them are removed. |
| W13 | The 0.18.0 API is not a constraint. Names and signatures change where that gives a simpler implementation or a better API. The release stays a minor version. |
| W14 | Pallets and missions are not registry entities. Each is a plain object with an id; what happens to it is recorded as events, the recorded state of a holder maps each position to the pallet it holds, and the recorded state of a vehicle carries its current mission. Reason: a run has thousands of pallets and three missions per pallet; as entities each would cost a create and a retire in the trace and an item that Studio visits on every frame. |
| W15 | The decision barrier is a new hook of the environment, `env.at_settle(callback)`, described in §5.5. |
| W16 | A lane is a zone of capacity 1 with hold-back over the nodes of one row (§5.6): an existing mechanism, with no new claim rule. Pallets never change the network: which positions a vehicle may drive through is checked when a mission is validated. (The row's nodes include its two access nodes: W37.) |
| W17 | The mid-travel energy logic of 0.18.0 (runs cut by estimated energy, diversion to a charger during a travel, stranding) is removed, not kept as an option: it lives inside the travel executor and no policy could reproduce it. The stock policy `EnergyAware` gives foresight at the two decision points of charging instead (§5.4). This is the one 0.18.0 behaviour that does not stay selectable; see §14. |
| W18 | Failures of a run are a typed exception, `RunFailure`, with a kind (`invalid_decision`, `deadlock`, `battery_depleted`, `stalled`) and a diagnosis; experiments record the kind of a failed replication. |
| W19 | The vehicle states become the eight exclusive states of the companion document (§5.7), replacing the seven of 0.18.0. |
| W20 | The plant configuration is a frozen dataclass tree that reads from and writes to JSON. An experiment passes it as a declared input file; scalar model parameters may override single fields. |
| W21 | The plant layer is the subpackage `simulatte.intralogistics.plant`. The generic layer stays in `simulatte.intralogistics`. |
| W22 | Truck admission and the batch sequence stay fixed rules in 0.19.0, as the source documents have them. |
| W23 | A small generic holder, `Buffer` (§5.2), replaces `Warehouse` as the plain end of a mission, so that the traffic, motion and routing tests keep their shape. |
| W24 | The layout schema becomes 1.2 and the automatic placement algorithm gets a new name for bundles that contain one of the new kinds; bundles without them keep their hashes. (Amended by W36: a bundle whose only new kind is `buffer` keeps its schema and algorithm.) |
| W25 | One `Coordinator` per environment owns the controller, the fleets, the open transport requests and the decision round (§5.3). Commands are public and validated whenever they are called; the barrier governs only when the controller is asked. Tests and scripts may call commands directly. |
| W26 | Traffic and routing keep the shape of their 0.18.0 protocols and are called during a travel, not at the barrier. They are slots in the sense that the user chooses or writes them; the one-method shape of §5.4 applies to the slots asked at the barrier. |
| W27 | A decision round runs only at an instant at which a trigger was raised, and asks only the slots that listen to a raised trigger. A slot may answer `Wait(until=t)` with `t` later than now to be asked again at `t` (§5.5). |
| W28 | A mission given up by an unloaded vehicle returns to `confirmed`, can again be revoked or reassigned, and otherwise restarts after the positive delay the give-up carries (§5.7). |
| W29 | Under shared management fleets A and B are one `Fleet` with one vehicle type; the configuration must give both the same vehicle parameters. |
| W30 | Migrated tests of travel, motion and routing keep their expected times. Tests at mission level keep their times and may change in the order of events within one instant; every changed expectation is listed with its cause in the pull request (§9). |
| W31 | Racks are multi-level. A rack has one or more levels of slots above each floor location, each level at its own height; lifting and lowering take time that depends on that height. A single-level rack is the case of one level, not a separate component. |
| W32 | The minimum Python of 0.19.0 is 3.12, and the code may use Python 3.12 syntax. The PyPy lanes already run PyPy 3.12 on `main`. `requires-python`, the classifiers, the ruff target and the CI matrix still name 3.11 at the baseline; plan 1 raises them. |
| W33 | Planning (plan 1 Task 6). The traffic module's `Wait` is renamed `TrafficWait`, so that `Wait` names only the decision of §5.4 and §5.5. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W34 | Planning (plan 1 Task 6). A traffic policy's `make_way_target` may answer `StayIdle()`: the idle blocker is not asked to move, and the waits behind it are reported stuck as when the fleet refuses. `WaitOnly` answers it. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W35 | Planning (plan 1 Tasks 2, 10). The stalled bound is a hard cap, whether or not the state changed: `Environment.settle_limit` (default 1,000) settle passes per instant and `Coordinator(max_round_decisions=10_000)` decisions per round; exceeding either fails the run with `RunFailure(stalled)`. Amends §5.5. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W36 | Planning (plan 2 D8, Task 22); confirmed by Davide on 2026-12-02. Schema 1.2 and `layered-v3` apply exactly to bundles with a target of kind `stand`, `rack`, `staging_area`, `dock` or `production_line`; a bundle whose only new kind is `buffer` keeps its schema and `layered-v2` (a buffer is placed beside its node as a warehouse was); layout files keep 1.0 and 1.1; a `truck` is never placed. Amends W24. |
| W37 | Planning (plan 2 D1, D2, Tasks 25, 27); confirmed by Davide on 2026-12-02. A row's lane zone covers its two access nodes as well as its positions, so that a vehicle waiting for the row stands on the node before the row's junction and the junction, the row's only way out, stays free; the junction of each access node is a service node. Amends §5.6, companion G-34, A-22 and F-13. Plan 2's evidence is in the amendment at the end of this document. |
| W38 | Planning (plan 2 D4, Task 28). A `Truck` has `capacity` positions, all served from its dock's node, with no internal geometry, because a mission's destination is a position. Amends §5.2. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W39 | Planning (plan 3 P3-D1, Task 37); confirmed by Davide on 2026-12-02. The interface backbones are two-lane: every backbone node admits two vehicles and every arc between consecutive backbone nodes allows passing. Known limit (as first written): two vehicles waiting on one backbone node whose occupants leave through it still close a cycle; a user policy that sends a vehicle to a row another vehicle holds could reach it, and the reference policies never do (W59). Amended by W71: that example does not close a cycle with two lanes. Amends companion G-36. |
| W40 | Planning (plan 1 Task 10). Transport requests are recorded: events `request.opened` and `request.closed` and a `requests` field of the `coordinator` entity. Extends §5.9. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W41 | Planning (plan 1 Task 9). `AGVType(battery_capacity=None)` switches the battery off for a vehicle type: nothing drains, `agv.battery` is None, and `charge` is refused with `no_battery`. States §5.7's switch. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W42 | Planning (plan 1 Task 9). A router that finds no route for a travel that validation accepted raises `ValueError` naming the router: a defect of the router or the model, not a `RunFailure`. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W43 | Planning (plan 1 Task 6). `max_traffic_requeues` is replaced by `StandardTrafficPolicy(max_give_ups=3, retry_after=1.0)`: the bound on give-ups and the retry delay belong to the traffic policy. States §5.8's replacement. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W44 | Planning (plan 3 P3-D8). Orders, area assignments, dock queues and the yard are plain objects recorded by events only, with no entity kind and no `touches`; a truck is an entity from its admission to a dock to its departure, not while it waits in the yard. Extends W14 and §5.9. Confirmed by Davide on 2026-12-05 (blanket confirmation). Amended by W100: the plant's coordinator, kind `plant_coordinator`, records the open orders and the yard in its state, and the events that change them touch it; orders stay plain objects. |
| W45 | Planning (plan 3 P3-D6). `composition` is required only by the built-in generator: a run given a user generator or a demand trace does not read it, and validation checks it only when present. Amends companion §2.2. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W46 | Planning (plan 2 D7, built by plan 1 Tasks 8, 9); confirmed by Davide on 2026-12-02. A holder delegates its service in phases: `Holder.service()` returns a `Service` (a time added to the vehicle's base time, and optional `before`, `after` and `leave` phases, each with a duration and a distance drained at its end), and `service_lock()` may give an exclusive lock; `leaving` is a timed phase at the holder (the return from inside a truck), not a travel to an exit node. States §5.3. |
| W47 | Planning (plan 2 D5, built by plan 1 Task 9); confirmed by Davide on 2026-12-02. `assign` and `charge` may name a vehicle on a rest or make-way move: the move is interrupted, the vehicle stops at the first node its deceleration allows (`TravelExecutor.stop_node`), its parking reservation is released, and the new work starts there (companion F-14 in the generic fleet). (A mission whose first travel enters a staging row does not start on a junction of that row: W69.) |
| W48 | Planning (plan 2 D6, built by plan 1 Task 9); confirmed by Davide on 2026-12-02. A charge naming a station with no available place records a request in the station's first-in-first-out queue and reserves nothing; the vehicle is in `charging_wait` and may be moved by the rest slot; when a place is released the oldest request gets it reserved and its vehicle is sent at once. A charging place is held until the vehicle leaves the station's node (companion E-05 to E-07 in the generic station). |
| W49 | Planning (plan 3 P3-D3, P3-D4, built by plan 1 Tasks 9, 10); confirmed by Davide on 2026-12-02. Extension points for a layer above: `Fleet(rules=MissionRules)`, called inside the command transaction (checks after the fleet's own and before the route checks, notifications after applying), and the coordinator's hooks `before_round()`, `apply(item)` and `inputs(item)`; triggers may be members of any `StrEnum`; `InvalidDecision` carries an optional `slot`; rule names are added with `register_rules`. Extends §5.3 to §5.5. |
| W50 | Planning (plan 3 P3-D2); confirmed by Davide on 2026-12-02. The plant's fixed rules that react to the state of an instant, production assignment (P-03, P-04) and truck admission (T-03), run once per settle pass in `before_round`, after every physical update of the instant and before the decision round, production first; applying an area assignment checks admission at once. States §6.3; companion F-21. |
| W51 | Planning (plan 3 P3-D14). `build_plant` uses the environment's seed and never the configuration's `run.seed`; `plant_environment(config)` builds an environment from `run.seed` and `run.warm_up`, and `build_plant` refuses an environment whose warm-up differs. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W52 | Planning (plan 3 P3-D15, Task 38). The plant's vehicles are not slowed as their battery drains: the builder gives every speed profile a battery degradation of 1. Companion G-37 states it. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W53 | Planning (plan 4 P4-D1; plan 1's Global Constraints); ruled by Davide on 2026-12-02, which replaced the second half. A value that must be equal on every supported interpreter never comes from the built-in `sum` of floats, which CPython 3.12 and later compensate and PyPy does not: such sums are `math.fsum`. The built-in demand generator draws with the methods of `random.Random` (`random`, `gammavariate`, `binomialvariate`, `randint`, `sample`) from its named streams; Simulatte does not re-implement the standard library's samplers. The demand it generates for a seed is therefore reproducible on one interpreter version and platform, and is not guaranteed equal between interpreter versions or platforms' maths libraries; a demand trace recorded on one and replayed on the other gives two runs identical demand. States §6.5 and §9's determinism. W91 words the cause by what was measured: the maths library across platforms, not the interpreter. |
| W54 | Planning (plan 4 P4-D9, P4-D10, built by plan 1 Task 11); confirmed by Davide on 2026-12-02. `ThresholdThenFull` and `EnergyAware` answer only for an idle or ready vehicle whose level is below `until × capacity`, so they never return a charge the fleet refuses; `ThresholdThenFull` charges at the station of least route cost among those whose energy the level covers, else at the station of least route cost, and a full station queues. Amends companion §15. |
| W55 | Planning (plan 4 P4-D8, built by plan 3 Task 41); confirmed by Davide on 2026-12-02. A vehicle that has charged becomes free only when it leaves its station, which raises `PLACE_FREED`; the plant's mission slots listen to it, and missions C also to `MISSION_REVOKED`. Amends companion F-24. |
| W56 | Planning (plan 1 Task 9, plan 2 Tasks 25, 28). The service nodes on which no vehicle may rest are every holder's service nodes (a buffer's node, a stand's node, a rack's aisle nodes, a staging area's positions, access nodes and junctions, a dock's node) and the charging stations' nodes. Amends §5.4's list. When the round checks the rule, and its exceptions: §5.4 (rewritten after the review of plan 1, M3). Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W57 | Planning (plan 4 P4-D13). A reference policy's registry name is its class name, one per class; the routing reference is `ShortestDistanceRouter`. Amends companion §15 and §16.1. Confirmed by Davide on 2026-12-05 (blanket confirmation). |
| W58 | Planning (plan 3 Task 48, built by plan 1 Task 3). Experiments record a failed replication's kind, its failure instant and its KPIs over the window up to the failure; it stays out of every mean and interval. States §5.7 and §6.6. Confirmed by Davide on 2026-12-05 (blanket confirmation). Extended on 2026-12-07 by a decision of the controller of stage 5c (the final review of plan 3c, finding I2), which the coordinator may overturn: the failure's diagnosis is kept with the replication too and is read as `Missing.diagnosis`, from the store's replication key `failure_diagnosis`; None for a replication that did not end with a `RunFailure` and for a store written before the field (amendment at the end of plan 3). |
| W59 | Decided by Davide on 2026-12-02, with his confirmation of W39 (built by plan 4 Tasks 56 and 57, with a hook of plan 1 Task 9 and a trigger of plan 3 Task 42). The reference mission policies, `ByAppointmentNearestVehicle` under separate and shared management and `ByAssignmentNearestVehicle`, never assign a mission whose destination or origin position lies in a staging row that another vehicle holds: a row in which another mission that is confirmed and not concluded has its staging-side position, or in which another vehicle still stands. So at most one active mission is in a row at a time and no vehicle of these policies waits at a row's junction; with three rows per column up to three vehicles still work in one area. When every row the policy could use is held it waits, and it is asked again on the triggers that free a row: a mission revoked (`MISSION_REVOKED`), a mission concluded (`VEHICLE_IDLE`) and a vehicle leaving a row (`ROW_LEFT`, new in plan 3). It is a rule of the reference policies, not a fixed rule of the plant: a user policy may queue vehicles for a row, and a deadlock that follows is a result about that policy. Companion F-34. |
| W60 | Decided by Davide on 2026-12-03 (Open 1 of the review of stage 1). The default speed profile keeps slowing a vehicle in proportion to its battery level (`battery_degradation_fn`, as in 0.18.0): the default stays as it is, and the guide says that an undersized battery shows as a slow vehicle before it shows as a failure. A drain beyond the level, or a run that starts at rest with a level of 0 or one that does not cover the next arc, fails the run (W8). The plant's vehicles are not slowed (W52). |
| W61 | Decided by Davide on 2026-12-03 (Open 2 of the review of stage 1). A vehicle in the retry delay after a give-up (its mission back at the head of its queue, the vehicle in `traffic_wait`, W28) may be moved out of the way: `Fleet.send` with purpose `make_way` and the coordinator's make-way accept it, as 0.18.0 moved the idle vehicle of a head-on pair after a give-up. Amends §5.7 and plan 1b, Tasks 9 and 10. |
| W62 | Decided by Davide on 2026-12-03 (ruling 26 of the stage 2 result, part review I4). A vehicle whose charge request is queued at a full station (`charging_wait`, W48) is only moved off a service node by the rest slot and is never sent to park: a parking move spends energy no charging rule budgets. The stock rest slots `StayInPlace` and `NearestParking` follow it. Amends W48 ("may be moved by the rest slot"). |
| W63 | Decided by Davide on 2026-12-03 (finding 1 of the plan 1 evidence, seed 100381: a vehicle queued at a full station was sent by the rest slot on 94 rest moves, each given up at once in the same deadlock, until its battery ran out). The give-ups of a vehicle's rest and make-way moves count against the traffic policy's `max_give_ups`, per vehicle; the count is reset when a move or a mission of that vehicle completes (arrives). Past the bound the policy offers the move no give-up: the deadlock stands unless another reaction resolves it, and the run fails with `RunFailure(deadlock)`. A mission's give-ups are counted on the mission, as before (W28). The bound stays in the traffic policy (W43). Extends W43. |
| W64 | Decided by Davide on 2026-12-04 (open point of the stage 3 result). Transport requests that nobody has taken appear in Studio's Overview: its Goods section lists, beside the counts of missions by state, one line per open request of the coordinator's recorded `requests` (W40), in natural order of id. A trace without a coordinator, such as one recorded by 0.18.0, shows none. Adds to the Overview of §7, which named no request line. |
| W65 | Decided by Davide on 2026-12-04 (review of plan 1). `ChargingStation.swap` is dropped, with the last use of the 0.18.0 slot protocol. With it gone, `charging.ended` means only the end of a charge at a place: a fleet's vehicle reached its level and keeps its place until it leaves the station's node (`charging.left`); no slot is released by it. The code follows in a later commit. |
| W66 | Closed by W68, which replaces ruling 23's retry and settles the open question below. Decided in part by Davide on 2026-12-05 (review of stage 4); the main question stays open. Stage 2's ruling 23 stays: the stock rest slots are asked at every `VEHICLE_IDLE` and `PLACE_FREED` and retry a vehicle that must move. Its retry gap is fixed now: a vehicle that must move and has no target gets `Wait(now + retry_after)` while some vehicle is busy outside a traffic or operational wait or is ready (`View.ready_vehicles`: its queued mission starts at the end of the round); a vehicle in a retry delay or whose charge request is queued at a full station does not count. Before, a ready vehicle did not count, so when it was the only other vehicle the slot answered None and nothing asked again, and a vehicle left on a service node (in a staging row, holding it) stayed to the horizon. **Open, for Davide:** whether the rest decision is taken once per mission or charge, as in 0.18.0. The investigation of the deadlock share (`specs/research/2026-12-02-warehouse-deadlock-share.md`, §2.2 and §4) measured the cost of ruling 23 at 98 deadlocked runs in 8,199 reservation runs of the random worlds under the standard policy, and found it behind the review's I1 and the livelock D1. He rules on it after plan 3's first profile; until then ruling 23 stands, with the retry above. With it he rules on a gap of the retry: a vehicle in a retry delay is not counted, and the end of its delay raises only `VEHICLE_READY`, to which the rest slots do not listen, so a vehicle left on a service node whose way out only that vehicle could clear stays until a later `VEHICLE_IDLE` or `PLACE_FREED`. The options: the rest slots listen to `VEHICLE_READY`, or a delayed vehicle counts as progressing (bounded by the delay and `max_give_ups`); either moves pinned results. |
| W67 | Decided by Davide on 2026-12-05 (R1 of stage 4). No traffic corridor is derived through a staging row: when it builds its network at activation, the `ReservationController` leaves out every corridor with a node of a lane (an access node or a position of a row of any live holder's `lanes()`) among its nodes. No layout-file field is added: files keep 1.0 and 1.1 (W36) and a bundle's records do not change; only models with a staging area change. This is the remedy §5.6 names, built without plan 2's `Zone(corridors=False)` fallback. The evidence (lane stress, 2,000 worlds from 9940000, on `62f68fb0`): with corridors over the rows, `WaitOnly` rows held over 60 s 42, rest-slot `Wait` answers 3,649, missions 47,135; without them 21, 641 and 50,355; no violation either way; deadlock failures 1,610 against 1,618. The rule counts the ports too: a corridor that touches a row only at a port (a position joined to a node outside the rows, an access node of capacity 2) is not derived either. A chain through a row is dropped whole, so when a row's junction has only two neighbours its stretch outside the row gets neither a corridor nor a zone (a known limit, ruling R11 of the acceptance record; plan 3 checks the geometry, and a refinement is Davide's to decide). W72 extends the rule to the aisle zones of rack aisles. Known limit of derived corridors (the investigation behind W72, its second mechanism): a vehicle that holds a corridor in one direction and waits to reverse still counts in its old direction, so a second vehicle that must pass it the other way and a first that waits for it can each be refused by the other's claim (SR-01 with shared management, `management_AB = shared`, at 2158.4 s before W72). A real plant would not deadlock there; it is a property of the generic controller, recorded and not changed in 0.19.0, and it no longer occurs in the plant once its rack aisles are zones without corridors (W72). |
| W68 | Decided by Davide on 2026-12-05 (I3 of the review of stage 4; R3 of `specs/research/2026-12-02-warehouse-retry-rule.md`). The retry rule of the stock rest slots `StayInPlace` and `NearestParking`. The rest decision is taken once, when a vehicle ends a mission or a charge: a vehicle that may stay and becomes idle at the end of a move (`Fleet.send`, whatever its purpose: rest, make-way or charging) is not decided again (`view.move_ended`), as in 0.18.0. A vehicle that must move (charged on its station's node, or on a service node under a controller of occupancy) is decided at the first round in which the rest slot is asked once it is at rest; when the slot finds no move for it, the vehicle is kept, with the resources that block every way out of its node when every arc leaving the node has a blocked item (`travel.blocked_ways`, under the built-in `ReservationController` and its own view; the case in which the idle search answers None at once), else with none. It is asked again only when another vehicle releases what blocks it, or any traffic resource when it was kept with none (the fallback: the slot cannot name what blocks it then, and it is still a release by another vehicle), and at a `PLACE_FREED`; at no other time. No timer and no test of progress: the slots answer no `Wait`, and `retry_after` and the progress test of W66 are removed. The hook: `ReservationController` tells the environment's coordinator of every release (`HoldingsLedger.drop`, through its `_drop`) and of the end of a both-directions state (`cleared`), with `Coordinator.released(agv, resources)`; the coordinator raises `Trigger.WAY_FREED`, a public member, with the kept vehicle as subject, for each kept vehicle other than `agv` that the release concerns, and only the stock rest slots listen to it. With no vehicle kept the notice costs a method call and one test. The stock slots keep a vehicle through private view methods (`View._kept`, `View._keep`), the only state the view changes; the coordinator forgets a kept vehicle when it takes work through it (an applied `Assign`, `Send` or `Charge`, a make-way move), and one commanded directly through its fleet stays kept until the slot decides it again. A held passing segment or corridor renewed in a new direction (`HoldingsLedger.take`) changes what blocks a leg without a release, so it can unblock a kept vehicle's way that nothing then reports: that vehicle is asked late, at the next release that concerns it, a `PLACE_FREED` or its own `VEHICLE_IDLE`. A pending claim that its owner withdraws (a give-up or a reroute, `travel.py`) unblocks a way in the same manner, with no release, and is asked late in the same way. A kept vehicle queued at a full station stays kept when its place is granted (`MissionExecutor.granted` takes the charge on without the coordinator's forget), so it is asked again at the rounds that concern it until its charge ends: this costs rounds only. A traffic controller of your own that controls occupancy owes the same notice through `Coordinator.released` (stated in the `TrafficController` protocol); without it, a vehicle kept under it is asked again only at a `PLACE_FREED` or its own `VEHICLE_IDLE`. It closes W66's open question and its gap: a vehicle in a retry delay that frees the way when its delay ends releases resources as it moves off, and that asks the kept vehicle again. `NearestParking`'s own guard for a vehicle that has just made way (D1) is removed, the single decision covering it; the other special cases of the report's section 1 stay, and a vehicle in a retry delay is still not at rest. The round's end-of-round check on a service node (W56, §5.4) is unchanged. Moves the pinned random worlds 88 and 182, world 9930742 (2,035 events), one replacement hole run and two counts of the layout-safety benchmark; no example, trace fixture or map frame. |
| W69 | Fix round of plan 2, Task B (I1 of the review of stage 4, its option (a)); confirmed by W74 (2026-12-06), with its recorded cost. A rest or make-way move interrupted for a mission does not come to rest on a junction of the row that the mission's first travel enters by its tail (either junction of that row, as R7' for the step aside), while the move's route has a later node: it goes on to the first later node of its route that is not such a junction, and the mission starts there. It holds for a move interrupted on its way to the junction and for one standing on it, waiting in traffic or turning; the move claims on to that node, waits for it if it must, and refuses a reroute, a step aside and a give-up from the announcement of the interrupt (`stop_beyond`, at the instant of the command, before the interrupt arrives) until it gets there. The rule does not look at whether the row is held, which keeps the start node a pure prediction; its cost is the way back to the junction, once round the loop on one-way aisles, one node back on two-way aisles. A move whose goal is the junction ends there, and so does one whose run from the junction stalls (the prediction cannot know it). A charge, and a mission whose first travel enters no row or another row, stop the move as W47 says. `Fleet.start_node(agv, pick_up=)` and `View.node(agv, pick_up=)` give the node the mission starts on, `Fleet.assign` checks its routes from it, and `TravelExecutor.stop_node(agv, passing)` and `stop_beyond` carry the rule to the travel. Before it, such a mission started on the junction and waited there for its row, on the way out of the vehicle inside: a deadlock under `WaitOnly`, a wait on the junction under the standard policy (the review's scenario, now `test_lane_routes.py::test_a_mission_that_preempts_a_rest_move_does_not_start_on_the_junction_of_its_row`). Still open, and its consequences: a move that goes on past the junction does not yield while it waits there for its next node, so under the standard policy a deadlock in which it is the only vehicle that could give way (head-on with a loaded vehicle that has no way round) fails the run `deadlock`, where before the mission started on the junction and could enter a free row; and a mission that is revoked before the vehicle comes to rest and replaced by another, or whose pallet is replaced (`replace_pallet`), keeps the first mission's junctions (the first announcement holds), so the rule is not applied to the second (the prediction still agrees with the stop); and a wait on the junction that has already ended with a give-up, a reroute or a step aside not yet carried out when the mission is assigned (in the same instant: only a `Fleet.assign` from a process can come between, never a decision round) decides the way on, so the move stops where it stands, on the junction, as `start_node` predicts, and the mission starts there. Amends W47. When the wait on the junction is a stuck wait behind an idle vehicle, the mission stays `confirmed` and unstarted, holding its exit and destination reservations; `revoke` is the remedy. Moves no pinned value. |
| W70 | Decided by Davide on 2026-12-06 (finding F1 of plan 3a, Task 37, option (a)). With two-lane backbones a vehicle waiting for an occupied row waits for the row (its lane zone) on the node before the junction, as W37 says; once the vehicle leaving the row has left the row's access node, the zone is free and the waiter may move onto the junction and wait there for the connector between the junction and the access node, which the leaver still holds, until the leaver reaches the junction, whose two places hold both. The lane zone covers the row's nodes and the pairs between them, not that connector (plan 2, `resolve_lanes`), and is not extended to it. The wait on the junction ends by itself and closes no cycle; it is a wait for the connector, not for the row (the lane monitor's check, a wait on a junction or access node whose needed resources include the lane's zone, stays). With a single lane the junction holds the leaver and the waiter stays on the node before it. Amends companion A-22's note and P3-D1's reading. Evidence: `tests/intralogistics/plant/test_backbones.py` and the acceptance record of plan 3. |
| W71 | Decided by Davide on 2026-12-06 (finding F2 of plan 3a, Task 37, option (a)). The example of the known limit of W39, G-36 and P3-D1 is withdrawn: two vehicles waiting on one backbone node for two rows whose occupants leave through that node do not close a cycle with two-lane backbones. Each occupant releases its row's zone as it leaves its access node, so each waiter is admitted onto its own junction (W70) and the shared node empties before the occupants need it; every mission concludes. With a single lane the same scenario deadlocks. The limit itself stands with other examples, found by the review of Task 37 the same day: two consecutive backbone nodes each filled by two vehicles waiting for the other node close a cycle (four vehicles head-on, with no row and no queued row, so W59 does not exclude it: rest moves suffice under `WaitOnly`), and so does a row's waiter whose junction's second place is taken by through traffic when the row is freed. So does a backbone node filled by two vehicles waiting for a single-place neighbour (a rack access) held by a third vehicle that waits for that node. They need three or four vehicles on one backbone: possible in SR-03A (four AB vehicles on backbones A and B), not in SR-01 or SR-04. Amends W39 and companion G-36. Evidence: `tests/intralogistics/plant/test_backbones.py` (the example that does not deadlock, the two examples that deadlock and the third example's standstill, below). Stands, W73. W72 removed the third example as a deadlock: on two-lane backbones its scripted run now ends as a standstill of a hand-built case (a stuck wait to the horizon behind a vehicle resting in the aisle, a rest the plant refuses since the aisle's nodes are service nodes), its shape (a two-place backbone node with a single-place neighbour outside a hold-back zone or a dead-end branch) does not exist in the plant's networks, and on single-lane backbones it deadlocks as a head-on; the first two stay pinned as deadlocks (acceptance record of plan 3, "W72: the review's fixes"). |
| W72 | Decided on 2026-12-06 by the coordinator, on Davide's delegation (the rack-aisle deadlocks of SR-03A, SR-01 and SR-04 under `WaitOnly`; amended the same evening, 18:35). Built in plan 3b's closing work. A single-lane rack aisle is an exclusive block, as in real AGV and very-narrow-aisle installations: one vehicle in a block, the next waits outside it. The network declares each service aisle as one zone, `aisle:W<k>`, of capacity 1 with hold-back, as it declares a staging row (W37): its members are the aisle's non-crossing nodes and the pairs of consecutive ones inside each block, and no node of a cross aisle and no pair with one. A vehicle that finds the aisle held waits on the two-lane backbone or the cross aisle and never on a capacity-1 node of the aisle. The zone is one for the whole aisle and not one for each block, as the addendum of 18:35 first said: with a zone for each block SR-03A still deadlocked in 4, 10 and 9 of 50 runs in the investigation's three families (a vehicle in one block holds its zone and asks for the next block's across the internal cross aisle while another does the reverse); the addendum lets the prototype that passes decide the zone's nodes. No corridor is derived over such a zone: W67 is extended to aisle zones, built as a generic keyword `ReservationController(no_corridor=)` (node ids left out of corridor derivation, default empty, so a model that does not give it is unchanged) that the plant builder fills with the nodes of the aisle zones; `benchmarks/layout_safety.py` and `benchmarks/lane_safety.py` equal the values of plan 2's fix result. In a transverse warehouse the end aisles are two-lane, as the internal cross aisles are (companion G-36 amended), rather than one zone over an end aisle and every block that opens on it; real cross aisles at the ends of rack aisles are where vehicles pass and wait, the other choice makes a whole side of the warehouse exclusive and scales badly with the fleet, and in SR-03A the chosen one measured shorter missions (A 55.4 s against 66.8 s, B 73.6 s against 81.2 s). The acceptance record of plan 3 lists every expectation that moved (the geometry and the sizer's footprint did not: the end aisles already had their width, and two-lane is a capacity and passing rule); the generated zones equal the prototype's member by member. This is infrastructure, like the lanes of the staging rows (W16, W37): it holds whatever the slots decide, so a researcher's policy cannot deadlock two vehicles inside an aisle. `WaitOnly` stays the plant's reference traffic policy, since a benchmark's reference runs should not depend on a deadlock-breaking heuristic. `PlantInvariants` checks that no two vehicles are inside one aisle zone. The investigation found three mechanisms behind the failures, all from the corridor derived over a rack aisle, which lets a second vehicle follow the first in the same direction while every node of an aisle is a destination at which a vehicle stops and turns back: a follower at or beyond a leader that must leave by the far end (SR-01 with `N_B = 2`, SR-04); a follower nearer the entry than the leader, which is the corridor limit recorded under W67 (SR-01 shared); and the entry link of SR-03A shared by two aisles. **Second half, now W77:** the reference policies keep at most one active mission per rack aisle (a mission whose pick-up or drop-off is a slot of that aisle), mirroring W59 and companion F-34 for rows, so that waiters for one aisle do not fill a backbone node the vehicle leaving the aisle needs. It was suspended at 18:35 and lifted from suspension at 19:50; it is recorded and built as W77, a rule of the reference policies and not a check of the plant. Gate: SR-03A, SR-01 with `N_B = 2` and SR-01 with `management_AB = shared` run to their horizons under `WaitOnly` with the test policies and `PlantInvariants`, as committed tests; SR-01 as specified still matches its 171-event chronology; the three residuals of W71 stay pinned; the generic layer is unchanged, or the smallest change is justified in the result note and `benchmarks/layout_safety.py` and `benchmarks/lane_safety.py` are re-run against the values of plan 2's fix result (no generic world has an aisle zone). Fallback, already decided: if SR-03A, or SR-04 when plan 4 reaches it, still deadlocks under `WaitOnly` with W72 built, the gate is not weakened and no further rule is stacked: work stops with the trace. The number of orders SR-03A completes by 3600 s, and whether the sizer or the companion assumes two vehicles working in one aisle at once, are in the acceptance record of plan 3. The third residual of W71 (two vehicles on a backbone node waiting for a single-place rack access held by a third) no longer forms in the plant, whose waiters stand off the backbone node; the first two still deadlock (acceptance record of plan 3). After the review of the build, every node of an aisle zone is a service node (W56 lists a rack's aisle nodes; in a longitudinal warehouse this adds `W<k>:in` and `W<k>:out`), so that no vehicle rests in an aisle and holds it; a vehicle held out of an aisle waits on the node before the aisle's junction, as a waiter for a row does (companion G-38). Amends W67 (extended) and companion G-36 (end aisles, service nodes). |
| W73 | Decided on 2026-12-06 by the coordinator, on Davide's delegation. W71's corrected wording stands: the limit of two-lane backbones remains, with its three pinned examples. (Annotation after W72's build: two of the three examples still deadlock; the third no longer forms in the plant and its two-lane run is a standstill, its single-lane run a head-on; acceptance record of plan 3.) (Annotation after the review of stage 5, 2026-12-07: the first residual also forms between a backbone node and the access of a cross aisle (`B:5` and `H1:out`, `H1:out` and `X0:1` in SR-03A, where the cross aisle is the gate between the warehouse and the staging rows), at about 1 run in 50 of one hour of SR-03A under random demand, and more with more vehicles through one gate; W85.) |
| W74 | Decided on 2026-12-06 by the coordinator, on Davide's delegation. W69 is confirmed: a rest or make-way move interrupted for a mission does not stop on a junction of the row the mission enters, with its recorded cost. |
| W75 | Decided on 2026-12-06 by the coordinator, on Davide's delegation. `StayInPlace` is not among the plant's named rest policies in 0.19.0. Every plant mission ends on a service node (a rack's aisle node, a staging position, a dock node), where a `Stay` is invalid under a traffic controller that controls occupancy (companion F-13, `stay_on_service_node`). Under `congestion` the stock slot does not answer `Stay` there: it sends the vehicle to the node of the standard search (`View.standard_target`, §5.4), a parking area of its fleet when one has a place. So under congestion it never stays in place: it behaves as a parking policy, whose choice of area can differ from `NearestParking`'s (in SR-03A the two give different runs). Under free flow the rule is not checked (§5.4) and the slot does stay in place: it leaves vehicles on service nodes, which with the aisle rule of the reference policies (W77) stops retrieval (SR-01 then completes no order). In neither mode does it do what a reference rest policy of its name should. It does not fail the run; a rest slot that answers `Stay` on a service node under congestion does. The generic slot stays in the library and a user may pass it. For plan 4 (its registry and guide). Wording corrected on 2026-12-07 by the last task of plan 3: as first recorded the reason read "a vehicle left where its mission ended stands on a service node of a rack, a row or a dock, which the plant refuses; a benchmark's list of reference policies does not carry one that fails by construction", which the building contradicted (the stock slot moves the vehicle off the node and nothing fails). The decision itself, not among the named policies, stands. |
| W76 | Decided on 2026-12-06 by the coordinator, on Davide's delegation. A slot may read the demand's laws from the configuration (`view.config`), including the deviation law of truck arrivals, and never a realisation before its event. Knowing how punctual trucks are is what a real planner knows; with a constant deviation the scenario is deterministic and knowing the arrival is the scenario's nature. Companion D-72 and F-22 are worded so. |
| W77 | Decided on 2026-12-06 by the coordinator, on Davide's delegation (W72's second half, lifted from suspension at 19:50 after the investigator's final report). The reference policies keep at most one active mission per rack aisle: a vehicle is not given a mission whose rack slot lies in an aisle held for it, an aisle being held while another vehicle is in it or another vehicle's confirmed mission has its rack service still to do there (an A mission until concluded, a B mission until its pallet is picked up). The plant raises `AISLE_LEFT` (subject the zone's id) when a vehicle departs from a node of an aisle zone to a node outside it, which the missions A and B slot listens to, so a policy that passed over a request is asked again without polling; the view answers `aisle_of(position)`, `vehicle_aisle(agv)` and `held_aisles(agv)`, a vehicle counting as in an aisle by the node its motion goes to while it moves, so that it is out of the aisle at the instant of that trigger. Evidence: with the zones alone 11 of 450 runs of the investigation's families still deadlock under `WaitOnly` (8 on SR-03A's internal cross aisle, 3 of one shape of SR-01 shared with random demand); with the rule 0 of 450, at 0 to 7 % fewer orders in the one-hour scenarios and none in SR-04 (the investigator's prototype). The 0 of 450 holds for the committed rule too: the review of the build ran it on the same nine families, every run to its horizon (SR-04 to 432,000 s) with no failure, mean orders SR-01 3.58, with `N_B = 2` 3.68, shared 3.70, SR-03A 5.82, 7.00 and 6.56, SR-04 48.06, and with the rule off equal to the commit before it run by run on 400 runs. It is a rule of the reference policies, as W59 is for rows, not a check of the plant: a user's policy that queues vehicles for one aisle meets W71's limit under `WaitOnly`, and the guide says so. Built in plan 3b's closing work in the test policies (on by default; `test_controller(aisle_rule=False)` switches it off for the comparison with the hand-derived chronology of SR-01's first order, whose fixture is never set to a run); plan 4's named reference policies carry it with W78's order of service. (Annotation after the review of stage 5, 2026-12-07: the "0 of 450" above is a count on the investigation's seeds, and the review's own runs on other seeds do not repeat it: SR-03A under random demand deadlocks in about 1 run in 50 with the aisle rule on, of the shape of W71's first residual, which the aisle rule does not bear on. The rate to claim is W85's.) (Annotation after the fix round, 2026-12-07: the chronology's fixture was not wholly derived before a run, as "never set to a run" says: 45 of its 171 events, A-1's from A2's wait end on, carry a 6.3 s that the investigation observed in a run first and the record derived after, from the aisle's zone; the fixture's `source` and the acceptance record say so.) |
| W78 | Decided on 2026-12-06 by the coordinator, on Davide's delegation (20:15). In plan 4's named reference policies a held aisle is given to the oldest open request whatever its fleet: A storage and B retrieval requests in one queue by the request's opening time, ties by request id. Reason: serving A requests first, as plan 3b's test policies do, starves retrieval in a single-aisle plant (in SR-01, B1 waits about 128 s, from 631.9 to 760.3, while A-1 chains its A missions into the one aisle), which no real warehouse control accepts and which would make the benchmark's baseline artificially weak on the staging side. Plan 4 measures it on the 450 runs of the investigation's families and keeps it only if no run deadlocks; otherwise work stops with the trace. One independent chronology of SR-01's first order with the rule on is derived by hand in plan 4 for the named reference policy once this order of service is fixed, before its regression compares. (Annotation after the review of stage 5, 2026-12-07: the plant has no request id, so the tie "by request id" cannot be built as worded and W86 replaces it; "keeps it only if no run deadlocks" is read with W85, which makes the gate of SR-03A a stated rate and not a zero.) |
| W79 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (finding B1 of the review of stage 5). The intake's D-02 check is `appointment >= issue + k`, in the form the generator computes it, with the same care for `actual_arrival >= issue`; companion D-02 is worded so; a test draws issues with `L = k`; the guide's demonstration of `check_order` is replaced. Reason: the check as built, `appointment - issue >= k` in floats, refuses orders that D-11's own formula `appointment = issue + L` produces when `L = k` (SR-01: lead constant 1200 s, `k` 1200 s), since the difference falls short of `k` by one unit in the last place for about half of all drawn issue times: the guide's own generator ended in `DemandError` in 17 of 50 seeds. `appointment >= issue + k` is monotone in floats and accepts `fl(issue + L)` for every `L >= k`; the same holds for `actual_arrival >= issue` when the deviation equals minus the lead, where `fl(fl(issue + L) - L)` can fall below `issue`. (Annotation after the measurement of the fix, 2026-12-07: "about half of all drawn issue times" overstated the share of issues. Measured on 1,000 seeded one-hour runs of a Poisson process of mean interarrival 600 s, the sum falls short for about a tenth of the issues (637 of 5,951), which is about half of the one-hour runs (464 of 1,000 hold at least one such issue); the 17 of 50 seeds above are runs, not issues.) |
| W80 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (finding I2 of the review of stage 5, with W76). What a policy may read is the plant view's listed queries and the listed fields of the objects they return; anything else is outside the benchmark, and the guide says so beside "What a slot may know of the demand". The cheap paths are closed: `listener` of racks and areas and `Fleet.coordinator` become private or, where a rename would move generic interfaces of plans 1 and 2 widely, are documented as out of bounds, saying which and why; one test walks the documented fields of everything the view returns and finds no realisation of the demand before its event. The demand trace keeps recording an order's deviation at its issue, since replay needs it and its hash is pinned: accepted, and stated. Reason: W76 forbids a slot to read a realisation, but the objects the view returns link to everything (at the issue of an order a slot read `view.areas()[0].listener.demand_trace.orders[-1].deviation`, and the truck then arrived with that deviation), so W76 was enforced by convention only. Python cannot make the view a sandbox; a benchmark still needs the rule written and the cheap paths closed. |
| W81 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (finding I3 of the review of stage 5). A count KPI of a window that was observed is 0, never absent: `TrafficKPIs` and the counts of `FleetKPIs` report 0, as `PlantKPIs` does. A generic change; every pinned expectation it moves is listed. Reason: a count absent when zero makes an experiment's mean a mean over the replications that had the event (in the review's first-hour experiment `fleet-C/waits` was 16.5 over 2 of 5 replications), and paired differences pair only the replications where both levels had it; a researcher who compares policies by traffic waits, stuck waits, give-ups or resolved deadlocks gets a biased mean, which a benchmark should not have. |
| W82 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (finding I6 of the review of stage 5). A standstill is made visible, not yet a failure: stuck waits are always reported (0 when none); `PlantKPIs` gains the age of the oldest traffic wait still open at the window's end and the time since the last mission concluded; the guide's "Failures" says that a replication with an open stuck wait at its end must be read before it is averaged, and shows how to exclude it. A stuck wait that lasts to the horizon is not made a `stalled` failure in 0.19.0: stuck waits also occur and clear in runs that complete, and a new failure kind without a measured criterion would fail good replications. It is listed for the release after, with the measurement it needs. Reason: a run can stand still to its horizon and be reported as a completed run, and a stopped plant is then averaged with good ones. Amended on 2026-12-08 by the coordinator, on Davide's delegation (I3 of the final review): the guide's filter flagged healthy runs, 11 of the 50 SR-04 runs of the survey (`t57-a-sr04-wait-only.jsonl`), every one by `time_since_last_mission >= 600` alone, with no wait open and every due order completed, a lull of the demand. The filter keeps its two rules that involve a wait (a stuck wait reported and a wait open at the end; a wait open for `limit` s) and reads `time_since_last_mission >= limit` only while work is pending (`orders_incomplete`, `backlog_past_deadline` or `yard_wait_open_count` positive); alone that KPI marks a lull, and the guide says so. `backlog_not_past_deadline` is not read: the 11 lulls hold 64 to 91 such orders each. `limit` stays 600 s, the user's to choose. Measured (survey records of plan 4 and bounded runs of this fix round, `limit` 600): 0 of the 50 SR-04 runs flagged (0 of the 50 under the standard policy; 11 each before); of the 2,316 recorded runs that did not fail, the old filter flagged 72 and the new one 1, an SR-03A run of one hour (seed 20261129, spacing 290 s) with a stuck wait that had cleared 3.5 s after it was reported and an ordinary wait 8.2 s old open at the end, which is a false positive of the first rule that the guide already named; no run with work pending had more than 49.3 s since its last mission (520 runs). On the standstills this decision was written for: a stuck wait open to the horizon (`test_w82_a_stuck_wait_open_to_the_horizon`, a plant script of the shape of W71's third example) and free flow with `StayInPlace` are flagged; vehicles left on charging stations by a rest slot that sends only idle vehicles to parking are not, at 600 s, because that one-hour run ends 528.5 s after its last mission (flagged at a limit of 500 or less): 1 false negative in 3 cases. Not told apart: a stopped plant whose only unfinished orders are not yet due, from a lull (not found in the records, count not measured). The decision stands: a standstill is made visible, not a failure. |
| W83 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (finding T1 of the review of stage 5, F-34). The reference policies keep at most one active mission per staging row for fleet C as for fleet B (F-34), in plan 4's named policies, in the example and in the guide's policies (which keep the aisle rule too), so that raising `N_C` does not deadlock at the dock. The plant's view gains the row queries a policy needs for it, mirroring the aisle queries (`row_of`, `vehicle_row`, `held_rows`, reading the node a motion goes to, as `vehicle_aisle` does). The guide's known limits say that a C policy without the row rule deadlocks from two C vehicles on a plant of one area per dock, and why: the dock node is the node before the junction. G-34 and G-38 get the reviewer's sentence on one-place service nodes before a junction. Reason: with `staging_areas_by_dock = 1` the dock stands at the height of row 2, so the dock's backbone node is row 2's junction and the node before that junction, where a held-back vehicle waits (G-34), is the dock node itself, of one place; the test policies, the guide's and the example's policies leave the row rule out for fleet C, and a researcher who raises `N_C` to 2 meets the deadlock (the review: seed 7144 of SR-03A with three vehicles a fleet, 3026 s; with a row rule of the reviewer's added, 50 of 50 and 200 of 200 runs of the families it ran reach their horizon). |
| W84 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (finding T2 of the review of stage 5). The parking and station swap (two vehicles of one fleet with an active battery, one leaving its station to park while the other leaves the parking area to charge) is a known limit of 0.19.0 under `WaitOnly`: pinned by a test with the reviewer's minimal case, stated in the guide with its rate and with `StandardTrafficPolicy` as what resolves it. No change of the generic claim rule for dead-end branches in this release: it would move the pinned results of plans 1 and 2, for a case the reference scenarios do not reach (SR-02 has one vehicle a fleet). Reason: the geometry is every plant's (G-35), so every plant with an active battery and two vehicles in a fleet has the swap at a low rate per charge (the review's minimal case: SR-01 with `N_B = 2` and the battery active, `RunFailure(deadlock)` at 123.1 s; the SR-04 battery family fails once in 30 runs), and it is resolved under `StandardTrafficPolicy`. |
| W85 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (finding I8 of the review of stage 5; P4-D16). `WaitOnly` stays the reference traffic policy of SR-01 to SR-04 in 0.19.0, so that reference results depend on no deadlock-breaking heuristic. What the documents claim is the measured rate, not "0 of 450": none expected in SR-01, SR-02 and SR-04 as given (0 of 350 in the review); about 1 in 50 one-hour runs of SR-03A under random demand, of the shape of W71's first residual (four vehicles head-on across two two-place nodes, in SR-03A between a backbone node and the access of the internal cross aisle: `B:5` and `H1:out`); more with more vehicles through one gate. A failed replication is reported apart and never averaged. The 450 runs are the aisle investigation's seeds, and wherever the number stays it is said so. Plan 4's gate on SR-03A (P4-D16, Task 57) becomes: over its survey no failure of a shape other than W71's first residual, and a failure rate at most 5 %; a failure of another shape, or a higher rate, stops the task with the trace. Plan 4 also measures `StandardTrafficPolicy` with the zones and both rules on the investigation's nine families, on the reviewer's larger fleets and on SR-04's horizon, and the guide then names it, with those numbers, as the policy to use for larger fleets and for fleets that charge. Reason: "0 of 450" (W77, the guide's known limits) is a count on the investigation's seeds and not a property; on the review's other seeds SR-03A fails at about 1 run in 50 (seed 7112, 3512.1 s), and a gate of zero would stop plan 4 on the first unlucky seed. Under `StandardTrafficPolicy`, with the zones and the aisle rule, the review's 50 runs of SR-03A (seed 7112 included) and 50 of SR-03A with three vehicles a fleet and no row rule ended without a deadlock, but nobody has measured it on SR-04 since the zones. |
| W86 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (W78's tie, in the review of stage 5). A held aisle goes to the oldest open request; the opening time of an A request is `PlantView.ready_at(pallet)`, of a B request `ShippingOrder.assigned_at`; ties go to retrieval first (it feeds a truck with an appointment), then by pallet id for A and by order id and position for B: a stateless key read from the view, no counter. Replaces W78's "ties by request id". Reason: the plant has no request id, so W78's tie cannot be built as worded; the starvation W78 answers is real (B waits behind A in a one-aisle plant with the test policies). |
| W87 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (M-10, in the review of stage 5). The companion's M-10 is amended to what is built: for `FleetKPIs` the time on the truck bed is service time; `PlantKPIs` keeps the split by mission phase. One definition, stated in the guide. Reason: one benchmark cannot carry two definitions of vehicle time, and the amendment is the cheap one, against making `PlantKPIs` publish the M-10 shares per fleet; the state of a vehicle stays `service` through every phase of a truck service, so `FleetKPIs` cannot split it without a change of generic code, which can wait. Settles the open deviation of §6.6 and of the amendment at the end of plan 3. |
| W88 | Decided on 2026-12-07 by the coordinator, on Davide's delegation (W78's order of service, found by the hand derivation of SR-01's first order under the named policies in plan 4). Within one round of decisions, a request passed over because of the aisle rule (W77) reserves the aisles that blocked it against every younger request of either kind: no slot and no pallet in a reserved aisle is given to them; nothing is kept between rounds. Reason: it is what W78 meant, that a held aisle goes to the oldest open request. As P4-D18 first worded it (the first request that can be served is served), the order of service changed no decision of SR-01's first order: when `A-1` concludes an A mission it stands idle in the aisle, which holds the aisle for `B-1` and not for itself, so the older B request is passed over and `A-1` takes the next A request into the same aisle; retrieval then starves for 128 s (B1 waits from 631.9 to 760.3 s), the weakness W78 was written to remove. Cost: in a single-aisle plant the A vehicle leaves the aisle and parks between its missions (in SR-01, by hand: A6 concludes at 936.8 s against 756.9 s as first worded, B6 at 994.9 s against 1101.0 s), the price of alternating fairly in one aisle, which the guide states with both figures. Plan 4 records, for SR-01 and SR-04 under W88 against the reading as first worded, the time the production lines wait for a pick-up and the orders completed. The hand chronology under W88 is the one AC-55's re-run compares. (Annotation by the implementer of plan 4, 2026-12-07: "one round of decisions" is built as one question of the missions A and B slot, one call of its `decide`, as the hand derivation took it and as P4-D18's "the policy keeps no memory" requires; a round can ask the slot several times, and a request that has lost its free vehicle by a later question of the same round reserves nothing there. A candidate refused for its aisle reserves that aisle also when it was refused for its row too. Plan 4's acceptance record, Reference policies.) |

## 5. Design: the generic layer

### 5.1 Pallets and positions

A `Pallet` has an id, a SKU, its creation time and the position or vehicle that holds it. It may carry a `tags`
mapping for the layer above (the plant uses it for the batch a pallet came from and the order it is committed to).

A `Position` holds at most one pallet. It has an id, the network node from which a vehicle serves it, and a state:
`free`, `reserved` (for a pallet that a confirmed mission will bring) or `occupied`. An occupied position may
also carry an exit reservation: the mission that will take its pallet. A position is updated at the physical
event, the end of the pick-up or of the drop-off, and not at the end of the whole service. A pallet being picked
up stays at its position until the pick-up ends; a pallet being dropped off stays on the vehicle until the
drop-off ends.

Conservation holds at every event: every pallet created and not yet removed is at exactly one position, on
exactly one vehicle or in exactly one truck.

### 5.2 Holders

A holder owns positions and says how they are reached and served. Holders are entities; their recorded state
includes the map from position id to pallet id and SKU.

- **`Buffer`**: positions served from one node, with a capacity; optionally an endless source or an endless sink
  of pallets of given SKUs. It has no internal geometry; its node is a service node (W56). It is what examples and
  tests use as the end of a mission.
- **`Stand`**: one position at one node (a production line's output, a truck's loading point).
- **`Rack`**: multi-level (W31). Rack slots are arranged by span, side and level along an aisle; the number of
  levels and the height of each are parameters, and one level is allowed. All slots of one vertical are served
  from the same aisle node and share one exclusive service: the vehicle at that node. Service time depends on the
  level's height and the vehicle's lift and descent speeds, in a fixed sequence with no overlap between
  horizontal and vertical motion (the companion fixes the sequence for pick-up and for drop-off).
- **`StagingArea`**: a grid of rows and columns, one node per position, each row a lane (§5.6) with a side for
  entering to drop off and a side for entering to pick up. The area answers, for a position and a side, whether
  the vehicle can reach it (no occupied position between the entry and the target) and gives the path. It keeps
  no order logic; the column sequence of the plant is a rule of the plant layer.
- **`Dock`**: a place for one truck, with the node at which a vehicle enters the truck. A `Truck` is a holder
  with `capacity` positions, all served from the dock's node and without internal geometry (W38): it keeps the
  pallets dropped into it until it leaves, and they are removed with it. One vehicle at a time is inside it (an
  exclusive service), and a drop-off into it is a service whose phases, the travel in along half the bed and the
  travel out as `leaving`, take times computed from the truck bed length and the vehicle's speeds (W46).

`ParkingArea` and `ChargingStation` stay, with reservations added: a place is reserved when a move towards it is
confirmed, becomes occupied on arrival and is released when the vehicle has physically left. A charge naming a
station with no available place waits in the station's first-in-first-out queue (W48).

### 5.3 Missions and the fleet

A `Mission` moves one pallet from its position to a destination position with one vehicle. Its states are
`confirmed`, `unloaded_travel`, `picking_up`, `loaded_travel`, `dropping_off`, `leaving` (only where the
destination requires the vehicle to exit before the mission ends, as in a truck) and `concluded`; a confirmed
mission that has not started can be `revoked`. A started mission cannot be revoked, reassigned or given another
pallet.

Confirming a mission is one transaction: it checks the vehicle's compatibility, that the pallet is at its
position and not taken by another mission, that the destination is free and reachable, and the vehicle's queue;
then it reserves the pallet's exit, the destination and the place in the queue together. If any check fails,
nothing changes. A vehicle has one mission in progress and may hold a queue of confirmed future missions, each
with the mission it follows.

`FleetCoordinator` is replaced by two objects. A `Fleet` owns vehicles of one type, their queues and a
`MissionExecutor`, and exposes commands: `assign(pallet, destination, agv, after=None)`, `revoke(mission)`,
`replace_pallet(mission, pallet)`, `send(agv, target, purpose)` for moves without a pallet (to a parking area, to a
charger, out of the way) and `charge(agv, station, until)`. A command validates and either applies completely or
raises `InvalidDecision`. The fleet takes no decision: it never chooses a vehicle, a charger, a parking area or a
moment. `assign` and `charge` may name a vehicle on a rest or make-way move, which is interrupted where it can stop
(W47). A layer above adds its own checks to the transaction through `Fleet(rules=...)` (W49).

One `Coordinator` per environment owns the `Controller`, the fleets, the open transport requests
(`coordinator.request(pallet, destination)`) and the decision round of §5.5. It is the object the traffic
controller calls back for a make-way move. Commands may be called by any code at any time and are validated in
the same way; a model that wants every decision to pass through its controller calls no command itself. The
plant's coordinator is a subclass that adds the plant's rules and slots through the coordinator's hooks
`before_round`, `apply` and `inputs` (W49).

`MissionExecutor` carries out one mission: travel to the origin's service node, the pick-up service, travel to
the destination's service node, the drop-off service, and the exit where required. Each service is delegated to
its holder, which returns it in phases around the vehicle's base time and may serve under an exclusive lock; the
exit is the holder's timed `leave` phase, not a travel (W46). It uses `TravelExecutor` for travel, which keeps
claims, runs, kinematics and interrupts as in 0.18.0 and loses its energy logic (§5.4). A travel ends as arrived,
as given up (an unloaded vehicle only, when the traffic policy says so; §5.7), or with the failure of the run;
there is no retry loop in the executor. A router that finds no route for a travel that validation accepted raises
`ValueError` (W42).

Several fleets share one network and one traffic controller. The two-way private calls between coordinator and
travel executor are replaced by an explicit interface that the executor is given.

### 5.4 Decision slots

A slot asked at the barrier is a protocol with one method that takes a read-only view and returns a decision,
`None` for "nothing now", or `Wait(until=t)`. Dispatch, rest and charging are such slots, and so are the plant's
(§6.4). Traffic and routing are chosen or written by the user in the same way but are called during a travel,
synchronously, with the protocols they have in 0.18.0 (W26).

| Slot | Decides | Stock implementations |
|---|---|---|
| Dispatch | which vehicle carries which open transport request | `NearestIdle`, `RoundRobin` (from 0.18.0) |
| Rest | what an idle vehicle does: stay, or go to which parking area | `StayInPlace`, `NearestParking` (from 0.18.0) |
| Charging | whether a vehicle goes to charge now, to which station, and until which level | `ThresholdThenFull` (reference); `EnergyAware` (charges before a mission whose estimated energy, plus the way to a charger, the level does not cover) |
| Traffic | what a blocked vehicle or a deadlocked group does | `WaitOnly` (reference); `StandardTrafficPolicy` (from 0.18.0) |
| Routing | the route of a travel | the three routers of 0.18.0, unchanged |

A transport request is a pallet and a destination waiting for a vehicle; it exists for models that do not decide
pallet, destination and vehicle together. The plant layer does not use it: its mission slots confirm missions
directly.

The view offers queries (free positions of a holder, pallets of a SKU, idle and queued vehicles, route cost
between two nodes for a vehicle, occupancy of stations and parking areas) and no way to change anything. It
exposes what a real control system could know: no future demand, no random streams of other components.

A `Controller` bundles the slots. A user who wants to decide jointly implements `Controller.decide(view)` and
returns a sequence of decisions; the default `Controller` asks its slots in a fixed order: charging, dispatch, rest.
Decisions are applied one at a time, each validated against the state left by the previous one.

Charging has two decision points: when a vehicle becomes idle, and before a mission of its queue starts. No
policy interrupts a started mission. `ThresholdThenFull` checks `level / capacity <= threshold` and charges at the
station of least route cost whose energy the level covers, else at the station of least route cost. `EnergyAware`
uses the view's energy estimate of a route. Both answer only for an idle or ready vehicle whose level is below the
charge's target, so they never return a charge the fleet refuses (W54). A vehicle sent to charge receives no
mission until it has left the station.

Whether idle vehicles make way for waiting ones is part of the traffic policy, as in 0.18.0:
`StandardTrafficPolicy` asks for make-way moves and `WaitOnly` does not (its `make_way_target` answers `StayIdle()`,
W34); the bound on give-ups and the retry delay are parameters of `StandardTrafficPolicy` (W43). A vehicle may not
rest on a service node (a node a holder serves from: a buffer's, a stand's, a rack vertical's, a staging position,
a row's access node or junction, a dock's; or a charger it is not using; W37, W56), under a traffic controller that
controls occupancy. This replaces `clear_service_nodes`. The round checks the rule at two points, and only for a
vehicle from which the standard search finds a node at that instant: `Stay` for an idle vehicle on such a node is an
illegal decision (`stay_on_service_node`); and at the end of a round of a controller that decides rest (one with a
rest slot, or a joint controller that says so), a vehicle raised `VEHICLE_IDLE` in that round that is still idle
there fails the run with the same rule. The recorded exceptions: a vehicle for which the search finds no node at
that instant stays, and no later instant checks it again; a vehicle whose last rest move ended at that instant
without leaving its node may stay for that instant (`View.move_returned`, stage 3 ruling 2); a charged vehicle still
on its station and a vehicle queued at a full station are not idle and are not checked, and the stock rest slots
move them (stage 2 ruling 23); nothing is checked under free flow, and the end of a round checks nothing for a
controller that does not decide rest.
The stock rest slots take the rest decision once, when a vehicle ends a mission or a charge, and keep a vehicle that
must move and has no target; they ask again for it only when another vehicle releases what blocks it
(`Coordinator.released`, `WAY_FREED`) or a place is freed, with no timer (W68). A custom rest slot need not, and a
vehicle it leaves on a service node after the instant it became idle is not failed (rewritten after the review of plan
1, M3).

Slots that are stock behaviours of 0.18.0 keep their behaviour, not their results: digests of all intralogistics
runs change in this release.

### 5.5 The decision barrier

`env.at_settle(callback)` registers a function that runs once after every event scheduled for the current
instant has been processed, before time advances. If a callback schedules events at the current instant (a
decision that starts a zero-time step), they are processed and the callbacks run again. A run in which settling
repeats more than a bounded number of times at one instant, or in which one round applies more than a bounded
number of decisions, fails with `RunFailure(stalled)`; both bounds are hard caps, whether or not the recorded state
changed (W35).

The `Coordinator` registers one callback: the decision round. Components raise triggers on it as things happen
(a pallet is ready, a position is freed, a place is freed, a vehicle becomes idle, a mission returns, an order is
received, a truck arrives, a timer a slot asked for fires). A round runs only at an instant with a raised trigger,
first calls the coordinator's `before_round()`, where a layer above applies the fixed rules that react to the
instant (W49, W50), and then asks only the slots that listen to one of the raised triggers, in a fixed and
recorded order, until none returns a decision. Physical updates of the instant have already happened when the
round starts. Equal conditions give equal runs.

The hook costs nothing when no callback is registered. Production-only models do not use it.

### 5.6 Lanes

A lane is one row of a staging area: a chain of position nodes with an access node at each end, joined to the
aisle of that side at a junction. Every row has its own two access nodes. The network declares, for each row, a
zone of capacity 1 with hold-back over the row's nodes: its positions and its two access nodes (W37). Two existing
properties give the guarantee W5 asks for. The zone admits one vehicle, so nothing can stand between a vehicle in
the row and the end it entered by. Hold-back makes the claim for the leg onto the row's junction include the zone,
granted all or nothing, so a vehicle waiting for the row stands on the node before the junction, never on the
junction or on the access node; the vehicle inside finds its way out free or used by through traffic, which moves
on. The junction is a service node, so no vehicle rests on it. With a zone over the positions only, the waiting
vehicle would stand on the junction, the row's only way out, and every wait for an occupied row would end in a
deadlock (the evidence is plan 2, Task 27).

The zone is declared with the network, by whoever builds it (the plant builder; by hand in a small model). A
`StagingArea` checks when it is bound that each of its rows is covered by such a zone and raises otherwise.
Whether the corridors derived over the same nodes interfere with the zone is verified in plan 2; if they do, a
row is excluded from corridor derivation. They do, and rows are left out of corridor derivation (W67): the
reservation controller derives no corridor with a node of a row among its nodes, so the row's zone alone governs it.

A position that holds a pallet is not an obstacle known to the traffic controller. The holder refuses, at
validation, a mission whose path inside the row would cross an occupied position, and a route inside a row is
the holder's path, not the router's.

A corridor derived by the reservation controller lets a second vehicle follow the first in the same direction, on the premise that
vehicles cross it. That premise fails for a rack aisle, whose every node is a destination at which a vehicle stops and turns back, and
the plant declares each service aisle as one zone of capacity 1 with hold-back, as it does a row, with no corridor over it
(W72, extending W67, through the keyword `no_corridor` of `ReservationController`). A known limit of derived corridors, in the generic layer and not changed in 0.19.0: a vehicle that holds a
corridor in one direction and waits to reverse still counts in its old direction, so two vehicles that must pass each other can each be
refused by the other's claim (W67's row). It no longer occurs in the plant, whose aisles are zones without corridors.

### 5.7 Vehicles, energy and failures

Vehicle states, exclusive, with durations that sum to the observed time: `unloaded_travel`, `loaded_travel`,
`service`, `traffic_wait`, `operational_wait` (the vehicle has a started mission and waits for something that is
not traffic), `charging_wait` (waits for a place at a station), `charging`, `idle`. The purpose of a travel
(mission, parking, charging, clearing) is an attribute, not a state.

A vehicle carries one pallet or none. `AGVType` loses `weight_capacity`, `volume_capacity`,
`low_battery_threshold` and `critical_battery_threshold`; thresholds are parameters of charging policies.
Compatibility is a predicate over a pallet and over a position.

The battery is drained per arc and by idle power as in 0.18.0. When a drain would take the level below zero the
run fails with `RunFailure(battery_depleted)` at that event: no clamping and no stranded state. A battery can be
switched off for a vehicle type (`battery_capacity=None`, W41); then nothing drains and no charging policy is
required.

When the traffic controller reports a deadlock that the traffic policy does not resolve, the run fails with
`RunFailure(deadlock)`. A long wait is not a deadlock. `traffic.wait_stuck` remains an event, is counted, and does
not fail the run by itself: a vehicle that waits for ever behind an idle one under `WaitOnly` shows in the KPIs. A
policy may let an unloaded vehicle give up a travel, with a positive retry delay. Its mission then returns to
`confirmed` at the head of the vehicle's queue and keeps its pallet and destination; it can be revoked or
reassigned like any mission not started, and otherwise starts again after the delay. During the delay the vehicle
is in `traffic_wait` (companion M-10). A loaded vehicle never gives up.

`RunFailure` carries the instant, the vehicles, missions, positions, held and requested resources involved, and
for `invalid_decision` the slot, the view's inputs relevant to the decision, the decision and the violated rule.
Resources are left as they were at the failure. Experiments store the kind, the failure instant, the KPIs up to
it and the diagnosis with the failed replication (W58, as extended at the end of plan 3) and report counts by kind;
`paired` comparisons report how many pairs a failure
removed. (As built, the diagnosis of a `deadlock` carries the vehicles and the held and requested resources and no
missions or positions: an open deviation, amendment at the end of plan 3.)

### 5.8 What is removed

`Warehouse`, `TransferOrder`, `OrderStatus`, `FleetCoordinator`, `DispatchStrategy.select(order, fleet, context)`
in its present shape, `RepositioningPolicy`, `ReplenishmentPolicy`, `ReorderPointPolicy`, `LoadRecoveryStrategy`
and its two implementations, the coordinator's hooks (`on_order_submitted` and the others; events replace them),
`max_traffic_requeues` (replaced by `StandardTrafficPolicy(max_give_ups=, retry_after=)`, W43),
`max_dispatch_retries` and the pending retry loop, the `STRANDED` state,
`build_simple_system` in its present shape, `OrderEMACollector`, and the `warehouse` and `order` entity kinds with
their events, layout placement kind and Studio renderer.

`build_simple_system` is rewritten on two `Buffer`s with the same network and names, and returns a named result
instead of a tuple.

### 5.9 Layout, entities and events

New entity kinds: `buffer`, `stand`, `rack`, `staging_area`, `dock`, `truck`, `production_line`, `coordinator`.
`fleet` and `agv` keep their names with new state fields; the `agv` state carries the current mission (id,
pallet, origin, destination, state). Binding of components to nodes becomes a registration
that each component module makes with the layout, replacing the `isinstance` chain of `bind_components`, so that
a component kind is added in one place on the Python side; a kind may be outlined, placed by the outline its
registration computes. The closed sets of kinds in the layout and in Studio's reader are extended; the layout schema
becomes 1.2 for bundles with a stand, rack, staging area, dock or production line, and a bundle whose only new kind
is a buffer keeps its schema (W24, W36). The `coordinator` entity records its open transport requests (W40).

New events: `pallet.created`, `pallet.moved`, `pallet.removed`, `position.reserved`, `position.released`,
`mission.confirmed`, `mission.started`, `mission.state_changed`, `mission.revoked`, `mission.concluded`,
`request.opened`, `request.closed` (W40), `service.started`, `service.phase`, `service.ended` (W46),
`parking.reserved`, `parking.released`, `charging.reserved`, `charging.requested`, `charging.left` (W47, W48),
`truck.arrived`, `truck.departed`, `decision.applied`, `run.failed`, and the events of the plant layer (§6.6).
Truck entities are retired when the truck leaves. Orders, area assignments, dock queues and the yard are recorded by
events only (W44); from W100 the plant's coordinator records the yard and the open orders in its state.

## 6. Design: the plant layer

The rules below are stated in outline; the companion document is normative for every formula, default and
definition.

### 6.1 Configuration, sizer and builder

`PlantConfig` describes one plant completely: SKUs and their production times; the pallet format; counts and
dimensions of production lines, rack modules, staging areas per dock and docks; the three fleets with their
speeds, lift speeds, service times and battery; how fleets A and B are managed (separate or one shared pool) and
fleet C (shared or dedicated to a truck); the production lead `k`; the traffic settings; and, for the built-in
generator only, the composition of the demand (W45). It validates itself and lists every problem it finds. It reads
from and writes to JSON.

`size(demand, targets, base) -> SizingReport` computes, with exact fractions, the number of docks, rack
dimensions, lines and vehicles and an estimate of `k` from the mean demand and target utilisations, and returns a
`PlantConfig` together with every intermediate value and warning. Any count can be given by hand and is then
left alone. All formulas are nominal: they ignore congestion.

`build_plant(env, config, *, controller, demand) -> Plant` declares the network on `env.layout` (it raises if a
network exists), creates and places the components, the fleets and their parking areas and charging stations,
registers the plant coordinator's decision round, and returns a `Plant` with handles to everything it built. It
runs a preflight that lists every slot the configuration requires and the controller does not fill, and raises
without building if the list is not empty. It uses the environment's seed, not the configuration's (W51), and its
vehicles are not slowed as their battery drains (W52).

The plant's topology is fixed: production lines on one side, the rack block, the staging areas, the docks, with
three interface zones between them and parking and charging below. Its coordinates follow from the configuration.

### 6.2 Fleets

Fleet A carries pallets from lines to rack slots, fleet B from rack slots to staging positions, fleet C from
staging positions into trucks. Under shared management A and B are one pool whose vehicles serve both legs. C is
shared (any C vehicle may serve any truck, one inside a truck at a time) or dedicated (from its first confirmed
mission a C vehicle serves one truck only, until the truck leaves or the vehicle goes to charge).

### 6.3 Fixed rules

- **Production.** An order becomes releasable at its appointment minus `k`. Releasable orders are taken in order
  of appointment; each order's SKUs are produced as batches, in the order the demand gives them, each batch on
  one free line chosen at random. A line produces one pallet at a time and waits until the pallet has been
  picked up before it produces the next.
- **Staging.** An order is assigned once to a free staging area and keeps it until its last pallet has been
  picked up. Positions are used column by column from the truck side, three rows per column; a column opens for
  drop-off only when all drop-offs expected in the previous column have happened; fleet C empties the column
  nearest the truck that still has pallets to give. A position used and emptied is not used again for the same
  order. A vehicle of fleet B that has dropped off and has no mission must leave the area.
- **Trucks.** A truck arrives at its appointment plus a deviation and waits in a yard of unlimited capacity that
  is not part of the network. Each dock admits trucks in the order in which their orders were assigned to its
  staging areas; a later truck does not overtake an absent earlier one. The truck leaves, and the order is
  complete, when its last pallet is on board and the vehicle has exited.
- **Commitment.** A pallet is committed to a shipping order when the mission that retrieves it for that order is
  confirmed, and stays committed until it is loaded. Production does not commit pallets to orders.
- **When they apply.** Production assignment and truck admission are applied once per settle pass, after every
  physical update of the instant and before the decision round, production first; applying an area assignment
  checks admission at once (W50). The plant's checks on missions sit inside the fleet's command transaction, so
  they hold whoever calls a command (W49).

### 6.4 The plant's slots

| Slot | Decides | Called when |
|---|---|---|
| Area assignment | which received order gets which free staging area, or to wait | an order is received, an area becomes free, stock changes |
| Storage | the rack slot for a pallet ready on a line | fleet A's mission slot asks, a rack slot becomes free |
| Retrieval | the pallet of a given SKU for a given order | fleet B's mission slot asks |
| Missions A and B | which vehicle moves which pallet where, now or as a queued mission; revocation and reassignment of missions not started | a pallet is ready, a rack slot or a position becomes free, a column opens, a vehicle becomes free (idle, or a charged vehicle leaving its station, W55), a mission is revoked, a vehicle leaves a staging row (W59) |
| Missions C | which vehicle loads which pallet of the current column into the truck | a truck is at the dock, a pallet reaches the area, a vehicle becomes free (as above), a mission is revoked (W55), a vehicle leaves a staging row (W59) |

Rest, charging, traffic and routing are the generic slots of §5.4. Storage and retrieval are helper slots: the
mission slots call them through the view when they want their answer, and a joint controller may ignore them.
With shared management the A and B mission slot sees both kinds of demand together. The plant's round asks area
assignment, charging, missions A and B, missions C and rest, in this order (companion F-21); the generic round asks
charging, dispatch and rest (§5.4). The plant has no dispatch slot, since it does not use transport requests.

Reference policies, chosen by name: storage at a random free slot or at a random slot among the nearest to the line;
retrieval at random, first in first out, nearest or farthest; missions by order of appointment with the nearest free
vehicle, never into a staging row that another vehicle holds (W59); area assignment at release with the first free
area (`AssignAtRelease`), or, the reference set's from W96, when the order's retrieval must start, aiming to have its
pallets staged by its appointment (`AssignAtRetrievalStart`, companion §15); rest at the nearest parking area; charging
`ThresholdThenFull`; traffic `WaitOnly`; routing by shortest distance (`ShortestDistanceRouter`). A reference policy's
name is its class name (W57). `StayInPlace` is not among the plant's named rest policies (W75). Every plant mission
ends on a service node. Under `congestion` the stock slot answers no
`Stay` there and sends the vehicle to the node of the standard search, so it behaves as a parking policy, whose choice
of area can differ from `NearestParking`'s. Under free flow it leaves vehicles on service nodes, which with the aisle
rule (W77) stops retrieval. It does not fail the run (wording corrected at the end of plan 3). The generic slot stays
in the library and a user may pass it. The reference mission policies keep at most one active mission per rack aisle
(W77, W72's second half), and give a held aisle to the oldest open request whatever its fleet (W78); a user's policy
that queues vehicles for one aisle meets W71's limit under `WaitOnly`.

As built by plan 4 (`simulatte.intralogistics.plant.reference`): the missions A and B policy serves A and B requests
in one queue by opening time (W78, W86), with W88's reservation within one question; the reference mission policies
keep the row rule for fleets B and C (W59, W83). `REFERENCE_POLICIES` is the registry, read-only, by slot in the order
of the plant's slots: seventeen class names in nine slots, the policies above with `EnergyAware`,
`StandardTrafficPolicy`, `FastestRouter` and `CongestionAwareRouter`, one name per class (W57). `policy(slot, name,
**params)` builds one, and `plant_controller(...)` takes a name or an object for each slot and fills no slot it is not
given, so a controller that leaves a required slot empty is refused by the builder's preflight (W7). A reference policy that
draws keeps the stream `policy.<slot>` that `build_plant` attaches to it, and serves one plant.

### 6.5 Demand

A `DemandGenerator` yields `Order` records as the simulation asks for the next one: issue time, pallets per SKU
in production order, appointment, deadline and the truck's arrival deviation. It receives its own random streams
and nothing of the simulation's state. The run writes the orders it consumed to a demand trace, a hashed file
that can be given back as the demand of another run, which then calls no generator. Policies see an order from
its issue time, its appointment from then on, and the truck's actual arrival only when it happens; a slot may read the demand's laws
from the configuration, including the deviation law of truck arrivals, and never a realisation before its event (W76). A generator may
declare the size of its orders, which the plant then checks at each issue, and a demand factory may check the
configuration before the plant is built.

The built-in generator composes orders from weighted SKU profiles with a concentration parameter per profile, and
can construct its profiles from the shares of three SKU classes; the companion gives the algorithm and its
closed-form checks. It draws with the methods of `random.Random` from its named streams (W53). The demand it
generates for a seed was measured equal across CPython 3.12 to 3.15 and PyPy 3.12 on one platform (macOS arm64) and
differs between macOS and Linux for about one stream in 14 of 400 orders, from one order on, because `math.log` differs
in the last place between the two maths libraries (W91). It is therefore reproducible across interpreters on one
platform and not guaranteed across platforms; a change of interpreter version is not promised either (Python
guarantees only `random()` across versions, and no difference showed in the measurement). To give two runs identical demand across platforms, a demand trace recorded on one is
replayed on the other; a replayed trace calls no generator, and the trace's hash is the identity of a demand (W91).

As built by plan 4: `builtin_demand(composer=None)` is the built-in demand factory, with a user composer for a custom
composition (no registry of composers); its `check` refuses, before the plant is built, profiles that were not
prepared or whose calibration is stale, and a composer that is not the configuration's. `prepare_demand(config)`
constructs the profiles in automatic mode when none are saved, calibrates the concentrations, reports the expected
summaries with their notices and warnings, and returns the configuration with the computed values marked
`computed`; nothing is constructed or calibrated when a plant is built, and replications use the saved profiles.
`demand_shares(config)` gives the sizer the exact pallet shares of the saved profiles or a composer's declared ones.
What generated demand reproduces: for one seed, the same orders across interpreters on one platform and not
necessarily on another (W91); a recorded demand trace gives identical demand anywhere (W53). The saved
profiles of an automatic construction carry the profiles to another interpreter as data, so the construction's own
draws need not be repeated there.

### 6.6 KPIs

`PlantKPIs` and the generic `FleetKPIs` and `TrafficKPIs` report, over the window from the end of the warm-up to
the horizon: orders with their deadline in the window, completed and not, with lateness; truck waits in the yard
and stays at the dock; throughput; utilisation of docks, rack slots and staging areas; mission durations and
distances; vehicle time by exclusive state; traffic waits, deadlocks, charges and energy. A count of a window that
was observed is 0, never absent (W81). A replication that fails reports its measures up to the failure and is counted
apart. A standstill is made visible, not yet a failure (W82): `PlantKPIs` reports the age of the oldest traffic wait
still open at the window's end and the time since the last mission concluded. The time each production line waits for a
pick-up is reported as a share of the window, per line and as the mean over the lines (W92).

## 7. Studio

The map draws, from recorded state and the layout: a rack as a narrow rectangle with cross bars and a fill that
shows occupied slots per vertical; a staging area as a dotted outline with its positions, filled where a pallet
stands; a dock as a three-sided bracket with its truck and the count loaded; a production line with the state of
its output; a buffer and a stand as small footprints. Pallets are drawn only as the fill of the position that
holds them and as a mark on a loaded vehicle. The Overview panel and the click detail get one line per new
facility. The frame budget for a plant with 100 vehicles and 2,000 rack slots is measured and recorded.

## 8. Documentation

A new guide for pallets, positions, holders and missions; a new guide for decision slots and the controller; a
new guide and a tutorial for the plant, with the fixed rules written out; the traffic sections of the
intralogistics guide revised; the event tables; API pages; the examples rewritten on buffers, plus a plant
example with reference policies and one with a user policy; `CLAUDE.md`; both skills; the changelog with a
migration section that maps every removed name to what replaces it.

## 9. Verification

- **Migration standard (W30).** The traffic, motion and routing test modules move to `Buffer` endpoints together
  with the fleet rework, with service times equal to the pick and put times they had. Tests that drive
  `TravelExecutor` keep every expected time. Tests at mission level keep their times; the order of events within
  one instant may change because dispatch now happens at the barrier, and each changed expectation is listed
  with its cause.
- **The traffic evidence, again.** The safety and liveness evidence of the traffic design is re-run on the
  reworked fleet, and lanes get their own cases: one vehicle per lane, the way out held, two vehicles entering
  one area in different rows, a drop-off and a pick-up side at once.
- **Invariants checked in tests after every event** of scenario runs: pallet conservation, at most one pallet per
  position, no reservation without an owner, vehicle state durations summing to the observed time.
- **The companion's acceptance cases** become named tests; the worked sizing examples reproduce their published
  numbers exactly.
- **Determinism.** The same configuration, demand trace, controller and seed give the same digest on all
  supported interpreters; a subscriber does not change it. No such value is a built-in `sum` of floats (W53). Demand
  drawn by the built-in generator is reproducible for a seed across interpreters on one platform and not guaranteed
  across platforms (§6.5, W53, W91); a test that compares runs across interpreters gives them fixed orders or a demand trace, and no test pins the
  generator's draws across interpreters.
- **Gates.** Coverage, the no-subscriber overhead gate, and the large-fleet benchmark re-measured with the
  result recorded.

## 10. Acceptance

The release is acceptable when: a plant built from the companion's first reference scenario runs to its horizon
with reference policies and its KPIs match an independently derived chronology of its first order; the same run
with a demand trace and a different retrieval policy consumes identical demand; a controller that returns an
illegal decision, a scenario built to deadlock under `WaitOnly` and a scenario with an undersized battery each
end with the right `RunFailure`; Studio shows the plant with fill states; no removed name remains in code, tests,
examples or documentation.

## 11. Plans

Nine files in `plans/`, tasks numbered 1 to 70 across them:

| # | File | Tasks | Ends with |
|---|---|---|---|
| 1 | `2026-12-02-warehouse-1a-groundwork.md` | 1 to 7 | Python 3.12, `env.at_settle`, `RunFailure` and failure kinds, instants and KPIs in experiments, binding by registration, energy and failure rules, `TrafficWait`, `WaitOnly`, the eight vehicle states and the travel host, all under the old coordinator |
| 1 | `2026-12-02-warehouse-1b-fleet-layer.md` | 8 to 11 | `Buffer`, pallets, positions and holders with services in phases; missions, `Fleet` with its rules hook and `MissionExecutor`; parking and charging places with the station queue and pre-emption; `Coordinator` with its round and hooks; the controller, the view and the stock slots, tested beside the old layer |
| 1 | `2026-12-02-warehouse-1c-migration.md` | 12 to 20 | Tests, examples, benchmarks and Studio on the new layer (buffers, the eight states, the bench); the aggregate model removed; the existing intralogistics suite passes; the traffic evidence is re-run |
| 2 | `2026-12-02-warehouse-2-components.md` | 21 to 32 (21, 29, 30 folded into plan 1) | `Stand`, `Rack`, `StagingArea` with lanes, `Dock` and `Truck`; layout kinds, schema 1.2 and `layered-v3`; each component tested alone and in small hand-built networks; the lane evidence |
| 3 | `2026-12-02-warehouse-3a-configuration-and-builder.md` | 33 to 39 | Configuration, validation, sizer, geometry, network with two-lane backbones, `build_plant` with its preflight and demand intake; the chronology of SR-01's first order |
| 3 | `2026-12-02-warehouse-3b-rules-and-slots.md` | 40 to 44 | Production, the plant's round, view and slots, staging columns, commitment, the yard and admission, management modes and charging in the plant; SR-01 runs with test policies |
| 3 | `2026-12-02-warehouse-3c-trace-kpis-failures.md` | 45 to 50 | The demand trace, the KPI collectors, SR-01 against its chronology, failures of plant runs; the sizing examples reproduce; the owner of every acceptance case |
| 4 | `2026-12-02-warehouse-4-demand-and-policies.md` | 51 to 60 | Built-in demand generator and reference policies; the reference scenarios run with named policies only |
| 5 | `2026-12-02-warehouse-5-studio.md` | 61 to 70 (61 folded into plan 2) | Drawing of the new kinds, fixtures and baselines; the plant is legible in Studio |

Plans 1 to 3 are in sequence. Plan 5 can start once plan 2 has fixed the recorded state of the new kinds; its Task 69
needs plan 3. Plan 4 needs plan 3.

## 12. Risks

- **The rework is large and touches stabilised code.** Plan 1 also adds behaviour: services in phases, parking and
  charging places with the station queue, the pre-emption of rest and make-way moves, and the fleet's rules hook and
  the coordinator's hooks (W46 to W49, confirmed by Davide). Mitigation: the module-by-module parity of §9 for what
  is migrated, and each new mechanism built beside the old layer and tested alone before the migration.
- **The settle hook changes the order of processing within an instant** for models that use it. It is opt-in, and
  its cost when unused is gated.
- **A row is closed to others for the whole time a vehicle is in it**, travel and service included. The cost in
  throughput is measured in plan 2.
- **A read-only view is a convention**, not an enforcement: user code can reach the live objects. Accepted.
- **Digests and traces of every intralogistics run change**, as in 0.18.0.
- **The source documents of the plant model contain rules that disagree with each other in places.** The
  companion resolves each one explicitly and lists what it changed.

## 13. Left to the builder

Names of private members and of modules inside the two packages; the internal structure of the view; whether `Truck`
and `Stand` share an implementation; the exact fields of each event; the bound on settle repetitions (W35 gives its
default); how the migrated tests are grouped into commits.

## 14. Open questions

1. W17: the mid-travel energy diversion of 0.18.0 is removed and not kept selectable, against the letter of W8.
   Keeping it would mean leaving energy-cut runs in the travel executor as a mode of the vehicle type.
2. W14: pallets and missions as plain objects rather than registry entities.
3. W21: the name `simulatte.intralogistics.plant`.
4. W33 to W35, W38, W40 to W45, W51, W52 and W56 to W58, taken while the plans were written, were confirmed by Davide as
   a whole on 2026-12-05; no decision of W33 to W71 awaits him (W69, taken after that confirmation, is confirmed by W74). W72 to W93
   are the coordinator's rulings on his delegation, which he may overturn. The Studio drawing decisions P1, P2, P5 and P11 of plan 5 stand
   as built for 0.19.0 (ruling of 2026-12-06); his small remarks on the renders are taken after the release work. W36, W37, W39, W46 to
   W50, W54 and W55 were confirmed and W53 ruled by Davide on 2026-12-02.

## 15. Builder check

Questions of the reviewer and where they are answered: who owns the decision round and how work enters it (W25,
§5.3); whether traffic and routing take the one-method shape (W26, §5.4), who triggers make-way and clearing
(§5.4) and what a permanent wait under `WaitOnly` does (§5.7); what parity means for migrated tests (W30, §9);
how the way out of a lane is held (W16, §5.6); what triggers a round and whether a policy can ask to be woken
(W27, §5.5); what restarts a mission after a give-up (W28, §5.7); whether shared A and B are one fleet (W29).

Corrections: a dead-end claim does not hold the way out (§2, §5.6 rewritten on zones); `Lanes` already has a
`lanes` field (no new declaration is added); the count of affected tests (§2).

Contradictions removed: the outcomes of a travel (§5.3); energy planning against the 0.18.0 diversion (W17);
conservation and trucks (§5.1, §5.2); the reason for W14 against missions as entities (W14, §5.9).

## Amendment at the end of plan 2 (2026-12-05)

Plan 2 (Tasks 21 to 32) builds `Stand`, `Rack`, `StagingArea` with lanes, `Dock` and `Truck`, the layout kinds of 0.19.0,
outlined placement, schema 1.2 and `layered-v3`. The [acceptance record](research/2026-12-02-warehouse-2-acceptance.md)
holds the evidence, the rulings of the work and the decisions below. Decisions D1 to D8 of the plan are the ones this
document already has: D1 and D2 are W37, D4 is W38, D5 to D7 are W46 to W48 (built by plan 1), D8 is W36. Davide confirmed W36,
W37 and W46 to W48 on 2026-12-02; he confirmed D4 (W38) on 2026-12-05 with the other decisions that awaited him.

- **§5.6 and W37, the hold-back finding.** The zone over the access nodes does what W37 says, and the evidence adds three
  points. The hold-back claim reaches the leg onto the junction only when the legs onto the junction and into the row are
  one route, so the fleet layer composes every route into or out of a row (the routers stay unaware of rows, plan 2 D3).
  A travel that starts on the junction claims the zone with its first leg and waits on the junction, so the junction is a
  service node (D2). A vehicle waiting for row `r` stands on the node before its junction, which in a layout of
  consecutive junctions is row `r - 1`'s junction: W37 keeps free the junction of the row waited for, not another row's.
- **§5.6, what is not guaranteed.** That no vehicle waits for a row on a junction or an access node is checked by the
  stress after every event and holds in it, but no rule establishes it. A vehicle can wait on a junction for something
  else (in the stress, one that stepped aside along an aisle waits on a junction for the next aisle node), and while it
  does it blocks that row's way out. One case of a wait for a row on a junction was found after plan 2, by the review of
  stage 4 (I1): a mission given to a vehicle whose rest move was about to stop on the junction of the mission's row
  started there and waited for the row on it, a deadlock under `WaitOnly` with the vehicle leaving the row. The rule now
  (W69): a mission that pre-empts a rest or make-way move does not start on a junction of its own row while the move's
  route has a later node. Still open: a vehicle that a make-way move leaves idle on a junction (a make-way move may end
  on one) and that is given a mission into that row before a rest slot moves it, and a mission that pre-empts a make-way
  move whose goal is that junction. Through traffic toward a waiter on a two-way aisle closes a cycle, a deadlock under `WaitOnly`;
  plan 3's layout is to be checked against it. A row held by a vehicle with no mission is not failed by the round: the
  stock rest slots keep a vehicle that must move and has no way out, and ask again for it when another vehicle
  releases what blocks it or a place is freed (W68).
- **§5.6, corridors.** "Whether the corridors derived over the same nodes interfere with the zone is verified in plan 2;
  if they do, a row is excluded from corridor derivation." They do, in the stress under `WaitOnly`: some rows stay held to
  the horizon with the corridors derived over rows and not without them. Davide ruled on 2026-12-05 (W67, R1 of the
  acceptance record): the reservation controller derives no corridor with a lane node among its nodes, found from the
  live holders' lanes at activation. No layout-file field is added, files keep 1.0 and 1.1 (W36), and bundles do not
  change; only models with a staging area change.
- **§5.2.** `Rack` serves each vertical from its aisle node, with one lock for each vertical and a `lift` phase and a
  `descent` phase at the type's `LiftSpeeds` (W31); `Truck` is loaded from its dock's node (W38) and its bed times come
  from the speed profile (`limits` when it has them, else `travel_time`; an emptied battery fails the run
  `battery_depleted`); `StagingArea` checks the path inside a row (`lane_blocked`, `lane_conflict`).
- **§5.4.** The stock dispatch slots ask the origin's and the destination's `check_reachable` as well as the routes, so
  they are usable with every holder (ruling R3).
- **§5.9.** The kinds `stand`, `rack`, `staging_area` and `dock` register with the layout; schema 1.2 and `layered-v3`
  apply to bundles with a target of these kinds or of `production_line`, files keep 1.0 and 1.1 (W36), and an outline
  whose heading is not a multiple of 90 degrees (its corners from libm `cos` and `sin`, a derived heading and the
  rotation from `atan2`) is not pinned across platforms. The events `truck.arrived` and
  `truck.departed` are added; the state touches of the pallet and position events cover the new holder kinds.
- **§7.** Studio reads schema 1.2 and draws the new kinds as plain glyphs until plan 5; a truck is not drawn.


## Amendment at the end of plan 3 (2026-12-07)

Plan 3 (Tasks 33 to 50, in three files) builds the plant layer of §6: the configuration and its validation, the sizer,
the geometry and the generated network, `build_plant` with its preflight and demand intake, production, the plant's
round, view and slots, the staging columns, commitment, the yard and admission, the management modes and charging in
the plant, the demand trace, the KPI collectors, the failures of plant runs, and the plant's guide, example, API pages,
skills and changelog. Its code is that of `f592cf7d`. The
[acceptance record](research/2026-12-02-warehouse-3-acceptance.md) holds the evidence, every changed expectation, the
gates and the decisions (P3-D1 to P3-D15 and the rulings of the work); the companion's "Amendments from plan 3" holds
what the building corrected in the rules. The built-in demand generator and the named reference policies are plan 4's:
plan 3's scenario runs use the test policies of `tests/intralogistics/plant/policies.py` and fixed or test-drawn
demand.

### What was checked

The decisions taken while the plans were written that plan 3 builds or consumes, each against the code and its tests:

| Decision | As built |
|---|---|
| W39 | Holds: every backbone node admits 2 and the arcs between consecutive ones pass (`BACKBONE_CAPACITY`); its limit is as W71 and W72 word it, with the examples pinned in `tests/intralogistics/plant/test_backbones.py` |
| W44 | Holds: orders, area assignments, dock queues, the yard, commitments and dedications are plain objects recorded by events that touch no entity; a truck is an entity from its admission to its departure; the one new entity kind of the plant is `production_line` (amended by W100: the plant's coordinator, kind `plant_coordinator`, records the open orders and the yard, and the events that change them touch it; orders stay plain objects) |
| W45 | Holds: `composition` is validated only when present and no run of plan 3 reads it |
| W49 | Holds: the plant's rules are one `MissionRules` (`PlantRules`), and `PlantCoordinator` fills `before_round`, `apply` and `inputs`, with its own `PlantTrigger` and registered rule names. The hooks do not cover everything the plant needs: it reads private names of the generic layer, listed once under "Left open, and for whom" below |
| W50 | Holds: production assignment, then admission, once per settle pass in `before_round`; admission is checked at once when an area assignment is applied |
| W51 | Holds: `build_plant` uses the environment's seed and raises `ValueError` when `env.warmup` differs from `run.warm_up`; `plant_environment(config)` builds the environment from `run.seed` and sets the warm-up with `configure_kpis`. In a managed run the warm-up comes from the stopping policy of the model's declaration, which must equal `run.warm_up` |
| W52 | Holds: the builder gives every speed profile a battery degradation of 1 |
| W72 | Holds, read against the acceptance record. The zones: SR-01's `aisle:W0` has `W0:in`, the six verticals and `W0:out` with their 7 pairs; in SR-03A each of `aisle:W0` and `aisle:W1` has its six verticals and four pairs, and no crossing node. The counts: `benchmarks/layout_safety.py` and `benchmarks/lane_safety.py` equal the values of plan 2's fix result, measured again on `f592cf7d` (the record's Gates); SR-03A completes 7 of its 10 orders by 3600 s. The moved expectations are the record's "Changed expectations", under W72 and the review of W72. One precision: "waits on the two-lane backbone or the cross aisle" reads "waits on the node before the aisle's junction", which in SR-01 is the line node `L1` for a vehicle of fleet A (companion G-38's known limit) |
| W73, W74 | Hold as recorded |
| W75 | The decision stands; its reason was contradicted by the building and is corrected in its row and in §6.4 (below) |
| W76 | Holds: `PlantView.config` shows the configuration with its demand laws; no view shows a deviation or an actual arrival before the truck arrives |
| W77 | Holds in the test policies, on by default, with the trigger `AISLE_LEFT` and the view's `aisle_of`, `vehicle_aisle` and `held_aisles`; with the rule the gates pin 3, 0 and 5 waits for an aisle zone (SR-03A, SR-01 with `N_B = 2`, SR-01 shared). The named reference policies carry it in plan 4. The "0 of 450" of W77 is a count on the investigation's seeds, not a property; the rate to claim is W85's |
| W78 | Plan 4's; nothing of it is built |

### Corrections and additions

- **W75 and §6.4, wording corrected.** The row gave as its reason that `StayInPlace` leaves a vehicle on a service
  node, which the plant refuses, so that the policy fails by construction. The stock slot does not: on a service node
  under a controller of occupancy it answers no `Stay` and sends the vehicle to the node of the standard search, a
  parking area of its fleet when one has a place (`simulatte.intralogistics.policies`; found by Task 49 while writing
  the guide). The plant's missions all end on service nodes, so under `congestion` the slot never stays in place: it
  behaves as a parking policy. A rest slot that answers `Stay` on a service node is what fails the run
  (`stay_on_service_node`). Measured with the test policies under congestion (the acceptance record's Gates): SR-01
  with `StayInPlace` as its rest slot has the digest of SR-01 with `NearestParking`; SR-03A completes the same seven
  orders at the same instants with every rest decision a move to a parking area, but it is another run, with another
  digest, since the AB fleet has two parking areas and the standard search does not always choose the one
  `NearestParking` does (`parking-A`, `parking-B` and `parking-C` 40, 28 and 14 times against 37, 32 and 14). Under
  free flow the slot's `_must_move` is false on a service node and it does stay in place: SR-01 with it and the aisle
  rule completes no order, against three with `NearestParking`, because the A vehicle rests in the aisle and the
  aisle stays held for the B vehicle. So the corrected reason has two halves, one for each mode, and neither is
  "fails by construction". This corrects the wording of a ruling of the coordinator and is recorded as such; the
  decision, not among the named policies, is unchanged.
- **§5.4 and the plant: nothing of the service-node rule is checked under free flow.** §5.4 already says so. The
  companion's F-33 said that every rule that is not circulation holds under free flow; it now names F-13 as the
  exception, and the plant's guide says the same.
- **§5.7 and W58: the diagnosis of a failed replication, a decision of the controller of stage 5c** (the final review
  of plan 3c, finding I2; the coordinator may overturn it). W58 kept a failed replication's kind, instant and KPIs.
  The release's goal needs the diagnosis too: without it a user of experiments learns that a replication ended as
  `invalid_decision` or `battery_depleted` and not which rule, slot, vehicle or arc. `Missing` gains the field
  `diagnosis` (the `Diagnosis.to_dict()` the child stored, None for a replication that did not end with a
  `RunFailure`), read from the new key `failure_diagnosis` of the store's replication record, which comes from the
  same attempt details that give the kind, the instant and the KPIs. The change is additive: a store written before
  it reads None, and no schema changes. Cost if wrong: one field on plan 1's `Missing`, default None, to remove.
  Three plan 1 tests changed an expectation for it: one pins the keys of the store's record and gained the key, and
  two pin a `Missing` or its document and gained the field (the acceptance record's "Changed expectations").
- **§5.7: what a deadlock's diagnosis carries, an open deviation.** "`RunFailure` carries the instant, the vehicles,
  missions, positions, held and requested resources involved" holds for `invalid_decision` and `battery_depleted`. The
  diagnosis of a `deadlock`, built by plan 1's `ReservationController`, carries the instant, the vehicles, what each
  holds and what each requests, and the vehicles whose resolution was tried; its missions and positions are empty.
  Recorded by plan 3 (companion R-06), not fixed: it is generic code.
- **§6.5: how a run is given a trace, the format and its hash.** The `demand` argument of `build_plant` is a demand
  factory (a callable that receives the demand's context, with its named streams, and returns a generator) or a
  `DemandTrace`. A factory may carry a `check(config)` that the builder calls before building. The plant records every
  order it issues as `plant.demand_trace`; when the environment has an artifacts directory it also writes the file
  `demand-trace.jsonl` there, the header at activation and one line at each issue, so a run stopped by an error leaves
  the orders it issued. A managed run collects artifacts only after a successful run. The file is canonical JSON Lines:
  UTF-8, a header line `{"schema":"simulatte.demand-trace","skus":[...],"version":1}`, then one line for each order with
  the keys `appointment`, `composition`, `deadline`, `deviation`, `issue`, `profile` and `sequence`, sorted, without
  whitespace, each time a float in its shortest round-trip text and each count an integer. Nothing else is written, so
  the bytes are a function of the orders alone and the trace's identity is the SHA-256 of the file, the same on every
  interpreter; a file with any non-canonical byte is refused on reading. A run given a trace is refused before
  building when the trace's SKUs are not the configuration's, issues the trace's orders through the same checks as a
  generator's, calls no generator, and ends with the given trace cut at its horizon as its own. The companion's
  amendment gives the format in full (D-70 to D-72).
- **§6.6: `attach_kpis`.** `Plant.attach_kpis()` attaches the plant's collector, `PlantKPIs`, scoped to the plant's
  coordinator, and plan 1's `FleetKPIs` and `TrafficKPIs` for each fleet, and returns them as `PlantCollectors`
  (`plant`, `fleets`, `traffic`). It is called before activation: after it, it raises `RuntimeError` naming
  `attach_kpis` with nothing attached, since KPIs attached later would miss the start of the window. It is atomic:
  when a collector of the environment already produces one of the keys it raises `ValueError` and attaches nothing.
  `PlantKPIs` computes the measures of companion §14 that are the plant's, M-02 to M-09 and M-11 over the window of
  M-01, from events and from the static description of the plant read when it is built, never from live state. Vehicle
  time by exclusive state (M-10) and the charges and energy of M-12 are `FleetKPIs`'; the traffic waits, stuck waits
  and deadlocks of M-12 are `TrafficKPIs`'. Attaching the collectors changes no digest, draw or decision. Its KPIs are
  the fixed ones and one set for each area and fleet (`area-0.0:pallets_mean`, `A:operational_occupancy`). The window
  is the environment's observation window: `[warm-up, horizon)` for a run that reaches its horizon and `[warm-up,
  t_stop]` for one that fails (companion R-08 as corrected). A mean over no observation is absent from the scalars and
  its count is present and 0; this holds for `PlantKPIs`, while plan 1's `FleetKPIs` and `TrafficKPIs` leave some
  counts out over an empty window and are not changed. (Annotation of 2026-12-07: W81 changes them. A count of
  `FleetKPIs` (`missions`, `charges`) and every KPI of `TrafficKPIs` is 0, never absent, for a window that was observed,
  one with a length or closed at the warm-up, the test by which `PlantKPIs` reads the state at the window's end; a run
  that stopped before the warm-up ended reports none of them.)
- **§6.6 and companion M-10, an open deviation.** `PlantKPIs` counts the travel inside a truck apart from the
  drop-off, as M-10 asks. Plan 1's `FleetKPIs` reports vehicle time by the vehicle's state, which stays `service`
  through the phases of a truck service, so its `time_service` includes that travel. Recorded, not fixed: it is
  generic code. (Annotation of 2026-12-07: W87 settles it. The companion's M-10 is amended to what is built: for
  `FleetKPIs` the time on the truck bed is service time, and `PlantKPIs` keeps the split by mission phase. No code
  changes.)

### §10, as plan 3 leaves it

- Met by plan 3: a plant built from SR-01 runs to its horizon and matches the independently derived chronology of its
  first order, event by event, in the order within each instant and in its KPIs, with the test policies (AC-55; with the
  named reference policies it is plan 4's regression, which derives its own chronology with W77 and W78); a run given
  the demand trace of another with a different retrieval policy consumes identical demand (AC-14); an illegal decision,
  a deadlock under `WaitOnly` and an undersized battery each end with the right `RunFailure` (AC-03, AC-26, AC-17,
  AC-16). In experiments, the plant's test (`test_failures.py::test_r08_failed_replications_in_an_experiment`) covers
  `battery_depleted`, after and before the warm-up, with its instant, KPIs and diagnosis, and an error that is not a
  `RunFailure` (a demand error: no kind, instant, KPIs or diagnosis). The reporting does not depend on the kind, and
  the other kinds are covered by plan 1's generic tests, on a `deadlock` raised by a model
  (`tests/execution/test_scheduler.py`, the experiment with a `deadlock` mode, and
  `tests/execution/test_child.py::test_child_error_envelope_of_a_run_failure_carries_kind_instant_and_kpis`) and on
  stored `deadlock`, `battery_depleted` and `stalled` failures (`tests/core/test_experiment_results.py`); no
  experiment test runs an `invalid_decision`.
- Not plan 3's: the run with reference policies chosen by name (plan 4), Studio showing the plant with fill states
  (plan 5).

### Left open, and for whom

- **The generic layer, a later fix round:** the deadlock diagnosis without missions, positions and loads; `FleetKPIs`
  counting the truck bed in `time_service` (settled by W87 on 2026-12-07: it is service time by definition, and no code
  changes); and the private names of the generic layer that the plant reads for want
  of a hook. This is the one list of them, in seven groups (completed on 2026-12-07 by the fix round after the review
  of stage 5, M7, from a scan of every access to a name that begins with an underscore in `plant/`, on an object that
  is not the plant's own, and of every name that a plant class inherits from a generic class):
  1. `Coordinator._view`, assigned by `PlantCoordinator` to put the plant's view in place of the generic one, built
     with `Coordinator._raised_pairs` (wanted: a view factory);
  2. `Coordinator._invalid`, overridden to carry the companion id of the violated rule into the diagnosis (wanted: an
     `inputs(item, error)` hook), and `Coordinator._in_round`, read to check a slot's permission only inside a round;
  3. `control._listening`, imported by the plant's controller, and `View._route`, called by the plant's view (wanted:
     both public);
  4. `EntityRegistry._names`, read by `build_plant` to refuse a name clash with a retired truck (wanted: a public
     listing of the names an environment has given);
  5. `Environment._layout`, with the layout's `_coordinator` and its `_code`, read by `build_plant` to know whether a
     network is declared without creating the layout (wanted: a public query; `build_simple_system` reads the last
     two as well);
  6. `AGV._has_node()`, read by `PlantView` in `vehicle_aisle`, `vehicle_row` and the idle-vehicle query (wanted: a
     public read of whether a vehicle has a node; `AGV.current_node` raises before activation);
  7. `View._fleet` and `View._coordinator`, used by `PlantView` through inheritance (`_coordinator` as the plant's
     coordinator, `_fleet` for a vehicle's graph), and `simulatte.kpi._ExactSum`, imported by `PlantKPIs` to sum
     distances and times exactly (wanted: a public exact sum or the accessors in the view).

  None of the seven groups changes a benchmark result and none is in a user's path. Three names that look like members
  of the list are not: `_listener` of `LineStand`, `WarehouseRack` and `ShippingArea` is the plant's own attribute
  (`holders.py`, not a generic one); `PlantRules._coordinator` is the plant's own too; and `Fleet._coordinator`, which
  W80 made private (it was `Fleet.coordinator`; the generic layer reads it in `coordinator.py`, `mission.py` and
  `metrics.py`, and three test files assign it to a stub: `test_missions.py`, `test_places.py`, `test_fleet_commands.py`), is not read by the plant. A fleet's coordinator is read through
  `Coordinator.of(env)`, the public query for the coordinator of an environment.
- **The release after 0.19.0:** a stuck wait that lasts to the horizon as a `stalled` failure (W82; deferred again by the
  final review's C17, together with the review of M6's triggers). It needs a
  measured criterion that tells a stuck wait that would clear from one that would not, so that no good replication
  fails: over the reference scenarios and random plants under their reference and named policies, run to the horizon,
  the distribution of the duration of every stuck wait that cleared (from its `traffic.wait_stuck` to its
  `traffic.wait_ended`), and that of `traffic_wait_open_max` in the runs that stood still, with the runs read by hand
  to tell the two apart; a threshold is taken only where the two do not overlap, and the measurement is repeated for
  each scenario family, since the duration of a wait that clears depends on the services and travels it waits for.
  The review of stage 5 gives a first sample, not run to measure this: the oldest traffic wait open at any horizon of
  its runs was 38.7 s (its §3), and its batch records, which are not kept in the repository, count 26 runs to the
  horizon with a stuck wait among 1,578, 9 of them with no wait open at the end. No threshold is measured; the 600 s
  of the guide's example is a user's choice.
- **Plan 4 (settled, 2026-12-08):** the named policies with W77 and W78 and their chronology; the view's occupancy of
  rows and nodes (companion F-22); `StayInPlace` out of the named registry (W75 as corrected); the acceptance cases it
  owns. All built; see the amendment at the end of plan 4.
- **Davide:** the rulings W72 to W78, W79 to W87 (2026-12-07) and the decision on `Missing.diagnosis` were taken on his delegation or by the
  stage's controller and are his to overturn.

## Amendment at the end of plan 4 (2026-12-08)

Plan 4 (Tasks 51 to 60) builds the plant's built-in demand generator (the draws of the distribution forms, the profiles
and their composer, the summaries, the mono-SKU calibration, the automatic construction of profiles, custom composers
and the demand report) and a named reference policy for every plant slot with the registry and `plant_controller`,
and runs the reference scenarios with named policies only. Its code is that of `dd9ed5a2`. The
[acceptance record](research/2026-12-02-warehouse-4-acceptance.md) holds the evidence, the scenario runs and
measurements, the gates and the decisions (P4-D1 to P4-D18, W88 and the rulings of the work); the companion's
"Amendments from plan 4" holds what the building added to the rules.

### What was checked

The decisions taken while the plans were written that plan 4 builds or consumes, and the rulings of 2026-12-06 and
2026-12-07, each against the code and its tests:

| Decision | As built |
|---|---|
| W53 | Holds. The five modules of plan 4 draw only with the methods of the `random.Random` streams they are given, call no module-level function of `random` and never `env.rng`, construct a `random.Random` only in `construction.py` (D-44's stream), and sum floats only with `math.fsum`, as an `ast` check of the suite asserts. No test pins a draw across interpreters. Observed once (the acceptance record, "Demand across interpreters"): AC-31's plant, `run.seed` 20261129, gave the same saved profiles and the same demand trace hash on CPython 3.12.8, 3.14.3 and 3.15.2 and PyPy 3.12.15; one seed and five orders, so W53's statement stands as written; W91 adds the measurement of 2026-12-08 across five interpreters and two platforms |
| W54 | Holds: the registry's charging policies are plan 1's `ThresholdThenFull` and `EnergyAware`, unchanged; the legality worlds with an active battery end with no `invalid_decision` (on 2026-12-10, W97: `EnergyAware` by its name takes a reserve derived from the plant; the class is unchanged) |
| W55 | Holds: the reference mission policies listen to `PLACE_FREED`; in SR-02 the first A mission is confirmed at the instant `A-1` leaves its station, 814.1 s |
| W57 | Holds: a registry name is its class name, one per class |
| W59 | Holds in both reference mission policies, for fleets B and C (W83); no wait for a row in any run of plan 4. Read as built: a vehicle that waits for a row's junction names the free zone in its wait, since the zone is claimed with the leg onto the junction, and that is not a wait for the row (the record's "A wait for a lane zone") |
| W72, W73 | Hold. With the named policies the rates of W85 were measured again (below); W72's fallback did not apply: SR-04 as given meets no deadlock |
| W74 | Holds as recorded, and is exercised by the named policies: AC-55's re-run (`test_named_scenarios.py::test_ac55_sr01_order_1_with_named_policies`) pins `B-1`'s five interrupted rest moves, B2 to B6 each starting on the node that the hand derivation gives for the move's rest (the acceptance record's "The interrupted rest moves of `B-1`") |
| W75 | Holds: `StayInPlace` is not in the registry |
| W76, W80 | Hold: the reference policies read only the view's listed queries and documented fields, checked by the `ast` test |
| W77, W78, W86 | Hold: one active mission per rack aisle, one queue by opening time with W86's key built afresh at each question. In the legality benchmark a new `WaitOnly` shape, `aisle_crossing`: a route crossing a rack aisle meets a waiter for that aisle on a one-place line node (2 of 266 congested `WaitOnly` worlds); recorded by the coordinator as a `WaitOnly` limit of aisles that routes cross, no rule added (companion G-38) |
| W79 | Holds: the generator computes the appointment as the float sum `issue + L`, which the intake accepts for every `L ≥ k` |
| W81, W82 | Hold: every measurement records the counts as 0 where none occurred and the two standstill measures; no run that stood still was a standstill of the plant |
| W83 | Holds: the named C policy keeps the row rule, and the pinned C deadlock at a dock with one area does not form with it |
| W84 | Holds: the swap's minimal case deadlocks under `WaitOnly` and is resolved under `StandardTrafficPolicy`; companion Appendix A gains the line G-35 lacked |
| W85 | Measured. Under `WaitOnly` with the named policies: SR-03A-D 0 of 201 runs at constant demand and 0 of 200 under random demand (gate at most 10 of each); the 450 runs of P4-D18, none; SR-04 as given, three seeds to `t_1`, none. `StandardTrafficPolicy` failed none of 943 runs over 22 families (the nine, the review's larger fleets, `sr04-battery` and the swap), resolving every deadlock that `WaitOnly` met in four of them (38 failures under `WaitOnly`), and gave the same run as `WaitOnly` on SR-04 as given; the guide names it for larger fleets and fleets that charge |
| W87 | Holds: mission times are taken from `PlantKPIs` |
| W88 | Built as its annotation says, one question of the slot. Measured against the reading as first worded: in SR-01 (`sr01-fixed`, 50 runs) the line waits for a pick-up 1529.3 s against 865.9 s, longer in every run, and orders completed 3.72 against 3.58 (more in 7 runs, fewer in none); in SR-04 (three seeds to `t_1`) the orders completed are equal and the lines wait 0.2 to 0.3 % less under W88. So W88 holds production back noticeably in SR-01's single aisle and not in SR-04 |
| W89 | Decided on 2026-12-08 by the coordinator, on Davide's delegation (plan 4's P4-D5, which the plan said deserved a ruling). P4-D5 is confirmed as built: a generator may declare `quantity`, which the intake passes to `check_order` as `Q` so that `q = Q` (D-02) is checked at the issue with the other checks; an order at or after the horizon is dropped unchecked (D-70); the built-in generator removes zero quantities (D-60) and passes every other output of a composer into the `Order` unchanged, so that the intake reports it at the issue, naming the generator; only an output that is neither a sequence of pairs nor a mapping is raised by the generator itself. |
| W90 | Decided on 2026-12-08 by the coordinator, on Davide's delegation. The named reference policy of missions A and B, `ByAppointmentNearestVehicle`, is renamed `OldestRequestNearestVehicle` (class, registry key, documents, examples and tests; no alias, since the name was never released). Reason: since W78, W86 and W88 the policy serves the oldest open request first, A storage and B retrieval in one queue by opening time, and the order by appointment is no longer a key of its queue, so the old name described an order of service it does not have. Dated amendments, plans and research records keep the name they recorded. |
| W91 | Decided on 2026-12-08 by the coordinator, on Davide's delegation (I1 and I2 of the final review). A seed's demand is reproducible across interpreters on one platform and not guaranteed across platforms (the maths library); the documents say what was measured; the demand trace's hash is the identity of a demand, an experiment's results show it per replication (text and `--json`), the guide documents the trace's path and how to check that two configurations faced the same demand; a published comparison names its hashes. Measured (the review's probe, two configurations, the example's and one with gamma interarrival, triangular lead, uniform deviation and Q 33; 21 seeds of 400 orders each): on macOS arm64 the orders are byte-equal on CPython 3.12.8, 3.13.9, 3.14.3 and 3.15.2 and PyPy 3.12.15; on Linux (glibc 2.36, CPython 3.14.2, arm64 natively and x86_64 under emulation, equal to each other) 3 of the 42 streams differ from macOS, from one order on (seed 5 of the example's configuration from order 146), and a stream that has differed shares nothing afterwards. Cause: `math.log` differs in the last place between the two maths libraries (6 of 6,004 probes), and one such difference flips an acceptance inside `gammavariate`, after which the stream is out of step: about one divergence per 5,000 orders, rare in a one-hour run and likely in an SR-04 run of 880 orders (about one run in six). The earlier wording gave the interpreter as the reason ("some methods of `random` changed between CPython releases"); what the five interpreters measured does not show that, and it does not show the methods unchanged for every parameter either, so a change of interpreter version stays unpromised. |
| W92 | Decided on 2026-12-08 by the coordinator, on Davide's delegation (I4 of the final review). The time a production line waits for a pick-up is a KPI of `PlantKPIs` (companion M-14): per line, `<line id>:pickup_wait_share`, the share of the observation window in which a finished pallet stands on the line's stand waiting for its pick-up, from its `pallet.created` there to the `pallet.moved` that takes it onto the vehicle, clipped to the window (a pallet still on the stand at the window's end counts up to the end, the failure's instant after a failure); and `pickup_wait_share`, the mean of the lines' shares, which is the time summed over the lines over `N_lines x observed_duration`. Like every time-weighted share of `PlantKPIs` both are absent when `observed_duration` is (W81's rule is for counts). A share and not a time, as `<area id>:assigned_share` and `operational_occupancy`: it compares replications whose windows differ in length (a failed one) and scenarios of different horizons, and the time is the share times `observed_duration`. The mean over the lines and not their sum, as `staging_assigned_share`, so that plants with different numbers of lines compare. `benchmarks/plant_deadlock_survey.py` and `benchmarks/plant_load.py` read it instead of computing it. Reason: the measure on which W88 was decided, and on which the mission policies differ in SR-04, where the orders completed are at their ceiling, was computed only by a benchmark and was not a KPI, so an experiment could not report it. |
| W93 | Decided on 2026-12-08 by the coordinator, on Davide's delegation (C16 of the final review). The guide gains a reference table of the named policies' KPIs for SR-01 to SR-04, with seeds, platform, interpreter and demand trace hashes, generated by a committed script so that it can be regenerated; it is what a user checks an installation against. As built, and ratified by the controller's ruling of this round: SR-04 runs to 1,209,600 s (the companion's warm-up of 604,800 s plus a seven-day window, not `t_1`), SR-03A-D at a constant 300 s interarrival (AC-53's set-up), three seeds per scenario. The script is `benchmarks/plant_reference_table.py`: SR-01, SR-02, SR-03A-D (AC-53's set-up, an order every 300 s) and SR-04 with `named_controller` under `WaitOnly` on the three seeds of AC-54, a fresh process per run, at most three at once, a wall-clock limit and a step cap per run; its table has no wall time, so that two runs on one machine print the same bytes (they did). SR-04 runs to its warm-up and a window of seven days (1,209,600 s) and not to `t_1`, so that the script takes about two minutes (135 s, twelve runs, on a workstation shared with other work); `--sr04-observation 2592000` runs the companion's window. The columns are those on which the policies differ where SR-04's service is at its ceiling (I13) and the line's wait for a pick-up of W92. What to expect across platforms is W91's: the fixed demand of SR-01, SR-02 and SR-03A-D holds no draw and is expected to have the same hash everywhere (measured on one platform only), SR-04's drawn demand is not guaranteed to, and the guide says to compare the hash first. |

### §6.4, §6.5 and §10

- **§6.4.** The registry and `plant_controller` as built are added to the section ("As built by plan 4"). The
  sentence "missions by order of appointment" names the reference policy of the first version of the design; the
  order of service is W78's, with W86's key and W88's reservation.
- **§6.5.** `builtin_demand`, `prepare_demand` and `demand_shares` as built, and what generated demand reproduces,
  are added to the section.
- **§10, as plan 4 leaves it.** A plant built from SR-01 runs to its horizon with reference policies chosen by name and
  matches an independently derived chronology of its first order (AC-55's re-run with the named policies: 165 events
  derived by hand under W88, no difference); a run given the demand trace of another with a different retrieval
  policy consumes identical demand, now also with the built-in generator and policies chosen by name in an experiment
  (`test_registry.py::test_an_experiment_by_policy_name`). Studio showing the plant with fill states is plan 5's.

### §11, row 4

Met: the reference scenarios SR-01 to SR-04 run with named policies only (AC-55's re-run, SR-02, AC-53, AC-54), and the
generator's acceptance cases AC-15, AC-27 to AC-29, AC-31, AC-35, AC-39 and AC-42 pass (the record's Evidence).

### Left open, and for whom

- **Davide:** W88 (2026-12-07) and the rulings of stage 6 listed in the record's Decisions were taken on his
  delegation or by the stage's controller and are his to overturn; P4-D5, which the plan named as deserving his
  ruling, is confirmed as built by W89, a ruling of the coordinator on his delegation, as are W90 to W93 (rulings
  of 2026-12-08, on the same delegation), and these are his to overturn too.
- **A later release:** an index in the reference policies and in `PlantView.orders()` (P4-D17, measured on SR-04); a
  rule for routes that cross a rack aisle (`aisle_crossing`); the swap of W84; a stuck wait to the horizon as a
  `stalled` failure (W82, as recorded at the end of plan 3).
- **Plan 5 (settled):** the plant drawn in Studio, built by plan 5 and its Task 69 (stage 7b); it is not open.
- **The release after 0.19.0, deferred by the final fix round (2026-12-08, review findings C6 to C18):**
  - Studio's map: a vehicle at rest is drawn like a moving one (C6); there is no legend for pallets, reservations, held
    floor and fleet stripes (C8); at true size the node ids and chevrons cover the staging cells, `L1` is printed inside
    the line's output square and the parking areas' `P` sits on their corner (C9); three label rules and the scene's
    label memory have no test that fails without them (C10, internal).
  - Studio's panels: the results panel shows neither `failures_by_kind` nor `removed_by_failure` and its "Missing pairs
    (n)" counts replications (C11); the Overview shows no order, neither the order an area holds nor its truck nor the
    yard (C12); the Events panel does not follow the cursor; `simulatte view` prints its link block-buffered when piped;
    every `simulatte studio` start runs the model again (C14).
  - W82's `stalled` criterion and M6's triggers (C17), as above.
  - `benchmarks/layout_safety.py`: 163 of 600 reservation runs of the generic random worlds end in an unresolved deadlock
    under `StandardTrafficPolicy`, equal to plan 2's values; "resolved in every run" is the plant's result (C18).
  - A loaded variant of SR-04, in which the orders completed are below their ceiling, so that policies can be told apart
    on service as well as on the line's wait for a pick-up (I13); a scenario is not added in 0.19.0.
  - The benchmarks' own `stood_still` label (`plant_deadlock_survey.py`, `plant_policy_safety.py`, `plant_load.py`)
    follows W82's rule as first written and labels demand lulls (71 of the 72 labelled runs of the survey);
    `benchmarks/plant_reference_table.py` reads the amended filter.
  - `benchmarks/plant_reference_table.py` prints each run's demand trace hash and does not write the traces, so a user on
    another platform cannot replay the table's demand.
  - CI lanes on the runner's cores, and the Windows runs of the new execution tests if CI shows them failing in a way
    that needs a redesign.

## Amendment after the interactive review (2026-12-10)

Davide reviewed the release interactively on 2026-12-10, running the plant from the guide in scripts of his own. The
rulings that followed are recorded in `ruling-2026-12-10-interactive-review.md`, the maintainer's file kept outside the
repository with the review's notes and scripts, which is the source of this section: its rulings are W94 to W101,
entered here in id order, each with what was decided and what was built. W100 (the trace records the yard and the
orders) was built by review round B, with Studio's yard, orders and legend, and its row entered with that build.

| Decision | As built |
|---|---|
| W94 | Decided by Davide on 2026-12-10 (D8 of the interactive review). The documentation of the intralogistics module is correct and gives, in the documentation itself, at least two examples that a reader copies, pastes and runs: a mini-warehouse of about 30 lines, and a realistic plant of about 1,000 rack slots and 20 vehicles with several docks, an active battery and trucks that leave on time; both are blocks the docs test executes. Built: the mini example, `examples/plant_mini.py`, shown in the plant guide's section "A first plant" and on the examples page, is 46 lines. About 30 is not reachable honestly with today's interface: 10 lines are imports, 10 name the eight slots' policies and 9 build, record and run the plant, and W101 (G3) adds the KPI line. Ruled on 2026-12-10 by the coordinator, on Davide's delegation: the example is kept at 46 lines and that is said here. The realistic plant, `examples/plant_realistic.py`, as first built: 1,050 rack slots, 22 vehicles (6, 8 and 8 in fleets A, B and C), 4 production lines, 6 docks, `EnergyAware` by its registry name, `StandardTrafficPolicy`, `AssignAtRetrievalStart(margin=900)` (W96) and `k` of 4 h; on seeds 1 to 10, a day each, none of the 1,407 orders due was late, and none of the 710 of the five seeds not used to tune it, measured with `benchmarks/plant_realistic_seeds.py`; "trucks that leave on time" was measured as no late order on those seeds, not as a guarantee, and the trucks waited in the yard 152 s on average, 2,625 s at most. W104 replaced that plant by one sized from target utilisations (1,080 rack slots, 22 vehicles) with the reference set's area assignment by name; its measurement on ten fresh seeds is W104's. Both examples are plain `python` blocks with no Run button, for different reasons: the mini example records a trace, and the browser's Python cannot start the `TraceRecorder`'s writer thread; the realistic plant records none (the examples page shows the three lines that record it), and has no button because its run takes about 27 s here and longer in the browser; `tests/test_docs_run_blocks.py` checks that each block equals its script and executes it. |
| W95 | Decided by Davide on 2026-12-10 (D9 of the interactive review). The release runs on Windows without workarounds: the Windows CI lane runs the intralogistics, layout and plant tests, the plant examples and the documented runnable blocks, and the Windows user's path (install, run an example, record a run, open Studio) is documented and works. The repository and the documentation state the requirement only. Built: the lane `release-windows` of `ci.yml`, on CPython 3.12, 3.14 and 3.15, in two parts with no coverage: `intralogistics` runs `tests/intralogistics` without the plant's tests, and `plant-layout-docs` runs `tests/intralogistics/plant`, `tests/layout` and `tests/test_docs_run_blocks.py`, then the five plant examples as scripts, then a step in PowerShell that runs the plant tutorial's commands for a checkout as written, with the checkout's path filled in (a project, the editable install, `UV_NO_SYNC`, `Copy-Item`, an example, and the here-string piped to `uv run python -`). Its limit is 90 minutes, about twice the slowest part of its first run (46 minutes); CPython 3.12 was added after that run, and the limit is set again by the same rule from its first times. POSIX only by nature: the benchmarks that bound a run by wall-clock time with `SIGALRM` (`plant_load.py`, `plant_deadlock_survey.py`, `plant_policy_safety.py`, `plant_reference_table.py`, `plant_realistic_seeds.py`, `layout_safety.py`, `lane_safety.py`), whose plant tests are skipped on Windows, and the test that a caller's `ITIMER_REAL` runs again after them. Text files are read and written as UTF-8 (the layout schema, Studio's bundled manifests and the tests' own files, which Windows read in the system's code page on Python 3.12 to 3.14). The installation page has a Windows section (uv, a project, an activated environment, an example, `record.py`, `simulatte view` and a table of what differs from the POSIX commands) and the plant tutorial a section "On Windows"; the installation page's `record.py` is executed by `tests/test_docs_run_blocks.py`, and the installer, `winget`, `py -3.12 -m venv` and `Set-ExecutionPolicy` are not run in CI. |
| W96 | Decided by Davide on 2026-12-10 (G7 of the interactive review). A reference policy holds stock in the rack until closer to the appointment. Found: under `AssignAtRelease` an order has its area from its release, so fleet B takes each pallet out of the rack as soon as it is stored and the stock stands in the staging areas (in the plant the sizer computed for a truckload the racks never held more than 6 of 96 pallets, although S-20 sizes them for `lambda_p x k` of coverage; SR-01's rack fills only because its staging is saturated by design). Worded first, as the ruling asks, in companion §15 (the table's row and the paragraph "`AssignAtRetrievalStart` (W96)"): the named area-assignment policy `AssignAtRetrievalStart(margin=0)` gives an eligible order, by (appointment, sequence), the first free area once `now >= start(o) = max(release, appointment - (T_B(q) + margin))`, where `T_B(q)` is S-30's count of B missions made one after another for the order's `q` pallets with `N_B` vehicles, times S-23's B mission time with each term at its largest (the longest loaded and unloaded routes between a rack slot and a staging position by `PlantView.distance`, the top level by `PlantView.level_height`, fleet B's speeds and base times from `view.config`); it answers `Wait` until the least start, and None with no free area. The start is counted back from the appointment, not the deadline, and aims at having the order staged when its truck is due: a truck enters its dock only once its order holds an area (T-02, T-03), so in the estimate the appointment's start is the latest that does not delay a punctual truck, while a start counted back from the deadline would keep the truck in the yard and spend the allowance there (the review's prototype, SR-04, one seed, six days: 2 of 78 trucks late and a yard wait of 2800 s against 66 s); the appointment's start gives up the allowance less the loading of rack time for that. The per-mission time is an upper bound in free conditions; the window `T_B(q)` is not (other orders' retrievals, the aisle rule, the travel to the first pallet), and the allowance less the loading is the buffer (the prototype on SR-04: 19 of 58 orders staged after their appointment, every truck still left by its deadline). No order is assigned before its release, the earliest instant at which `AssignAtRelease` can assign it, though in a run an order can get its area earlier than in the run under `AssignAtRelease`, since areas are freed sooner; it guarantees no punctuality, and leaves each order's pallets in the rack for up to `k - T_B(q) - margin` after the release (SR-01: order 1's start at 1405.2 s against its release at 600 s; SR-04: 3278 s before the appointment against 7200 s). Production starts at `appointment - k`, so no area-assignment policy holds more stock than `k` allows: in a plant sized with the default `safety_factor_k` of 1 the rack holds little under either policy, and a larger `k` is what lets it hold stock (the prototype, one seed, rack maximum and mean: SR-04 84 and 8.4 under `AssignAtRelease` against 151 and 27.2). It becomes the reference set's area-assignment policy in the guide, the tutorial, the realistic example (W94) and the reference table (W93), which shows both; `AssignAtRelease` stays named, and SR-01's chronology derived by hand (AC-55) and the pinned regressions of SR-01 to SR-04 keep it explicitly, so that no oracle derived by hand is set to a run. To build, with this row completed by what is built: the class and its registry entry (eighteen names in nine slots), and W85's gate measured again under it (SR-03A's survey with no failure of a shape other than W71's first residual and a rate of at most 5 %; SR-04 to its horizon), stopping with the evidence if it does not hold. Built on 2026-12-10: `AssignAtRetrievalStart` in `plant/reference.py`, registered (eighteen names in nine slots) and exported; its `N_B` and `t_B` kept in a dict keyed by the plant's view (identity); `margin` an `int`, `float`, `Decimal` or `Fraction` (companion §15, the precisions of the wording's review); `named_controller` of the tests builds the reference set (`REFERENCE_SET`), and the pinned runs (`test_named_scenarios.py`, `test_reference_missions.py`, `plant_reference_table.py`) name `AssignAtRelease`. Measured (macOS arm64, CPython 3.14.3, a workstation shared with other work, load averages 2.5 to 9.8): SR-03A's survey under `AssignAtRetrievalStart` 0 of 201 runs at constant demand and 0 of 200 under random demand, none stood still (under `AssignAtRelease` on the same commit 0 of 201 and 0 of 200 failed, and one of the 200 runs under random demand, seed 9960534, is labelled as standing still by the survey's rule as first written, a lull that W82 as amended does not count, as said below); SR-04 to `t_1`, seeds 20261129 to 20261131, no failure under either policy, the same orders completed (777, 814, 762), none late, rack occupancy mean 45.6, 47.2 and 45.8 and maximum 177, 200 and 227 against 13.7, 14.7, 15.2 and 119, 134, 166, orders staged after their appointment 201 of 778, 229 of 814 and 203 of 762 (latest by 3496.0, 6124.0 and 6708.5 s) against 8, 41 and 21, yard wait mean 81.0, 97.8 and 113.3 s against 51.5, 59.0 and 89.4 s, stuck waits under `AssignAtRetrievalStart` and none under `AssignAtRelease` (3 on seed 20261129 to `t_1`; 1 on seed 20261129 and 3 on seed 20261131 in the reference table's runs of 7 days; the runs completed and none was open at the end); G7's plant (4 hours, seed 42) rack maximum and mean 17 and 3.91 against 6 and 1.41, `late_share` 0.636 under both. The gate holds. About a quarter of SR-04's orders are staged after their appointment (the worst, seed 20261131, 6708.5 s after it, 491.5 s before its deadline; seed 20261130 ends with one order past its appointment and not staged), and none is late only because SR-04's allowance is 7200 s. Where lateness is not zero it rises with `margin` 0: the plant of `examples/plant_user_policy.py` (three hours, the same 17 orders) 29.4 and 13.0 s of mean lateness against 6.6 and 8.2 s (`FifoPallet`, `LowestLevelPallet`); the tutorial's experiment, ten replications, 19.48, 16.89 and 16.79 s against 11.70, 10.02 and 10.21 s; SR-03A under random demand, 197 runs paired by seed, 2.54 s against 1.82 s (paired +0.73 s, 95 % about ± 0.55 s; higher in 15, lower in 2), late share 0.019 against 0.017 (not distinguishable), B missions 59.8 s against 53.1 s (longer in 199 of 200); the scoped review's runs of `plant_deadlock_survey.py --random 5160000:5160200` under each policy, paired by seed over 200 runs, did not reproduce the lateness (+0.13 ± 0.61 s, not distinguishable; B missions +6.2 ± 0.7 s), so a rise in SR-03A is not established (W105). Under `AssignAtRelease` one SR-03A run (seed 9960534) is labelled as standing still by the survey's rule as first written, a lull that W82 as amended does not count. Ruled on 2026-12-10 by the coordinator, on Davide's delegation, at the review of the build: the reference set keeps `margin` 0 as worded, the lateness cost is documented and `margin` named as the remedy; figures measured before W96 are labelled `AssignAtRelease`'s and their commands take `--area-assignment AssignAtRelease` (the 943 survey runs are not run again; the 1,000 legality worlds were run again, below). Measured again on 2026-12-10 (round A of the review, macOS arm64, CPython 3.14, 2,827 s, load 3.4 to 3.9): the 1,000 legality worlds (`--worlds 1000 --first 9961000`) with the area assignment drawn, 544 worlds `AssignAtRelease` and 456 `AssignAtRetrievalStart`, none illegal, none depleted; 5 `WaitOnly` deadlocks among the 266 congested `WaitOnly` worlds and none among the 258 under `StandardTrafficPolicy`: 1 in the worlds with `AssignAtRelease` (`aisle_crossing`) and 4 in those with `AssignAtRetrievalStart` (two of W71's first residual, one `aisle_crossing`, and seed 9961320, which this row first took for a new shape and which the scoped review (W105) showed to be `aisle_crossing` at a two-place node: three B vehicles, two on the two-place backbone node `B:1` that wait for the zone of rack aisle `W0` while the third holds that zone and `W0:out` and waits for a place on `B:1`; the same world completes under `AssignAtRelease` and under `StandardTrafficPolicy`, and seed 7340110 forms the shape under `AssignAtRelease` and completes under `AssignAtRetrievalStart`). The gate of W85 is SR-03A's survey and SR-04, which hold; this is a count on one platform, recorded as a known limit of `WaitOnly`, which `StandardTrafficPolicy` is named for. SR-04 as given (`k` 7200 s) is not a degenerate case; with `k` left to the sizer (3202 s) `T_B(33)` = 3278 s exceeds it and the policy decides as `AssignAtRelease`. |
| W97 | Decided on 2026-12-10 by the coordinator, on Davide's delegation (G10 of the interactive review). `EnergyAware` by its registry name must not empty a battery in a plant. Found: its ready rule (`VEHICLE_READY`, the vehicle's next mission) applies to a plant mission given to an idle vehicle, whose `Assign` raises `VEHICLE_READY` and has the charging slot asked again in the same round; it never applies to a mission given to a vehicle on a rest or make-way move, which the missions slots take as free (§15, F-14): that mission starts where the move ends with no `VEHICLE_READY` (W47) and no decision point (E-04, now worded so). In G10's plant (orders of a truckload, seven vehicles, 0.1 kWh at 0.0001 kWh a metre, `congestion` on by default, so a `ReservationController` under `StandardTrafficPolicy`, which made no reroute, make-way move or give-up in that run, `charging="EnergyAware"`) `B-1` took 21 missions, 4 of them on a rest move; the last two left it in a staging row with 0.00023 kWh against 0.00223 kWh for its way to a station, the idle rule sent it to charge and the run failed `battery_depleted` at 2750.7 s on that way (purpose `charging`). The registry's reserve of 0 covers neither such a mission nor the rest move after every mission. Built: the rule and the generic class are unchanged (an explicit `EnergyAware(reserve=...)` and `ThresholdThenFull` decide as before; the class's docstring and the decisions guide now say that a mission given to a moving vehicle is not seen); `policy("charging", "EnergyAware")` with no `reserve`, and the name given to `plant_controller`, build a plant subclass whose reserve `build_plant` computes before the build and sets once the plant is built: the energy of `4 × (D + 2 × W) + truck_bed_length` metres over `E_max`. Four travels between two decision points (the rest of a move, a mission's two travels, the way to a station) and the bed inside a truck; each travel, as `lane_route` composes it, is a way out of a row, a route outside the rows that avoids every other row's node and a way into a row, so W is the longest way from a row's junction to its farthest position (15.3 m in the reference plants) and D the longest shortest route between nodes outside the rows over the network without the rows' nodes. As first built (round 1 of the review), D was the whole network's diameter and the row term the row's length (13.6 m), which was not valid term by term (a way out of a row is 15.3 m with the arc to the junction, and the outside route avoids the rows) and held on the reference networks only because D spanned a crossing of a row that no travel makes; `test_charging.py::test_w97_no_travel_is_longer_than_the_bound` now composes, on the networks of SR-01 to SR-04 and G10, every travel between the nodes outside the rows and each row's farthest positions with the fleet's router and finds none longer than D + 2 × W (worst 38.4 against 61.1 m in SR-01's network, 73.2 against 91.3 m in SR-04's). A reserve not below `until` is refused (`ValueError`, nothing built); an inactive battery gives 0; one instance serves one plant. SR-02: 0.0258 (D 30.5 m, station A to station B); G10's plant: 0.261. With it G10 runs 4 hours with no failure under `StandardTrafficPolicy` (3 seeds); under `WaitOnly` one of the three ends in W84's swap at 2778 s. Over `E_max` 0.035 to 0.1 kWh (reserve 0.746 to 0.261), with and without `congestion`, 4 seeds of 2 hours each, 36 runs: none depleted; at 0.035 kWh with `congestion`, `WaitOnly` met the swap in 2 of 4, `StandardTrafficPolicy` in none. In `benchmarks/plant_policy_safety.py`'s 1,000 worlds the 278 that draw `EnergyAware` were run again: 9 failed `battery_depleted` with the reserve of 0 (the guide's nine, reproduced), none with the derived reserve; 50 stood still before, 47 now; no deadlock either way, so the benchmark's totals become 0 depletions and 172 runs standing still. Outside the bound, and said in the guide and companion §15: longer routes (another router, reroutes and give-ups of `StandardTrafficPolicy`), a move off a service node while a request waits at a full station, a battery too small for one mission; the object `EnergyAware()` keeps the reserve of 0. Tests: `test_charging.py::test_w97_g10_energy_aware_by_name_does_not_empty_a_battery` (G10 to one hour, failing before), `test_w97_every_named_charging_policy_keeps_the_batteries` (G10 to two hours under each named charging policy and `StandardTrafficPolicy`, every fleet charged), `test_w97_no_travel_is_longer_than_the_bound`, `test_registry.py::test_w97_*`. Left for a ruling: a decision point before a mission begun at the end of a pre-empted move (the rule fix). |
| W98 | Decided by Davide on 2026-12-10 (G2 of the interactive review; G1 with it). The built-in demand gets a short form, so that a first plant is about 30 lines. Found: `Profiles(profile_mode="automatic")` needed six more values with no default (`code_shares`, `pallet_shares`, `profiles_per_sku_min`, `profiles_per_sku_max`, `profile_seed`, `concentration_mode`), the reference scenarios lived in the tests (`tests/intralogistics/plant/support.py`), and the guide called simplified mode the default while validation required the mode. Built: `Profiles.automatic(*, profile_count=4, code_shares={A: 0.2, B: 0.3, C: 0.5}, pallet_shares={A: 0.5, B: 0.3, C: 0.2}, profiles_per_sku_min=1, profiles_per_sku_max=2, profile_seed=9960710, **fields)`, a constructor that writes those values (those of `examples/plant_reference.py`; the code shares are also D-40's example; the companion gives no reference value for automatic mode) into the record with origin given, so a file holds them; the companion's catalogue keeps them required, and `Profiles(profile_mode="automatic")` alone is refused as before. `concentration_mode` gets the default the guide claimed, `simplified` (origin default; companion §2.2 amended): it is a mode of the demand's construction (whether the concentrations are calibrated to `mono_sku_percentage`, which already defaulted to 45 in that mode, or given), not a policy, so X-04's intent holds; `advanced` must be named, and the default never discards a concentration the user gave (X-04 amended): manual profiles that give `alpha` (origin given) with no mode named are refused by validation, rule X-04, naming `concentration_mode` and the two ways to name it; an `alpha` written by `prepare_demand` (origin computed) is exempt, so a prepared configuration validates (fix round 1 of the review, finding 1). No configuration that validated before changes meaning; one that left the mode out was refused and is now in simplified mode. The reference configurations are public: `sr01_config()`, `sr02_config()`, `sr03a_config()`, `sr03b_config()`, `sr04_config()` and `FixedComposer` (with `FixedComposer.record(*pairs)`, the record of a fixed composition) in `simulatte.intralogistics.plant` (`plant/scenarios.py`), moved from the tests' support with the same values (the `sha256` of each file form is pinned in `tests/intralogistics/plant/test_scenarios.py`); the tests import them from the package, and no configuration names a policy (companion §16). Plan 3a's Global Constraint that scenario values live in the tests gives way to this ruling: its guard (`test_no_plant_source_names_a_scenario`, AC-52's one procedure) now excepts `scenarios.py` and checks, by reading every other module with `ast`, that none but `__init__.py` names that module, `FixedComposer` or an `sr0…` function, so no procedure reads a scenario. |
| W99 | Decided on 2026-12-10 by the coordinator, on Davide's delegation (G8 of the interactive review). The sizing report warns when a nominal utilisation it computes is close to 1, saying that the formulas guarantee neither punctuality nor the absence of queues. Found: a plant that the sizer computed for a truckload of 33 pallets (nominal utilisations C 0.98, docks 0.90, staging 0.91) was late under the named policies (11 of 15 due orders completed, 7 of the 11 late, `late_share` 0.64, `lateness_mean` 795 s; measured fleet utilisation A 0.66, B 0.61, C 0.77), as S-03 and the guide say, but the report's only hint was the utilisations themselves. Built: companion rule S-42 (section 4.6) and `sizing.UTILIZATION_WARNING_THRESHOLD`, 0.85 (the sizer's one constant; the comparison is exact and a value equal to it is warned, `Fraction(17, 20)`): after the warnings of S-40, in the order of S-41, one `Problem` of severity `warning`, rule `S-42`, path `utilizations.<lines|A|B|C|docks|staging>` and the value as decimal text, for each nominal utilisation at or above the threshold; its text names the resource, the value (with three digits when it has no finite decimal text), the threshold, and that the formulas guarantee neither punctuality nor the absence of queues, and says that the configuration is not changed. It is never an error and changes neither the configuration nor `report.ok`. The threshold is below the two values (0.90 and 0.98) of the plant that was late and above every utilisation of SR-04 (all below 0.65); it is a prompt, not a boundary between plants that queue and plants that do not, and no value of it is derived. Consequence: SR-01's staging areas, 623/500 = 1.246 by design (companion section 16.1), are warned (one S-42 warning in SR-01's report, and in the plant guide's sizing block); Davide's plant (`05_truckload_plant.py`) now reports three: fleet C 0.975, docks 0.902, staging 0.912. Tests: `test_sizing.py::test_w99_*` and the expectations of S-40's warnings, which now select their rule. |
| W100 | Decided by Davide on 2026-12-10 (D6 and G9 of the interactive review). The trace records the yard and the orders in the plant coordinator's recorded state, only what has happened or been released (W76). As built: the plant's coordinator is the entity kind `plant_coordinator` (registered when `simulatte.intralogistics.plant` is imported; the generic `coordinator` kind is unchanged, so only plant runs' digests move), whose state holds the generic `requests`; `yard`, the trucks in the yard as `PlantCoordinator.yard()` orders them, each `{order, arrival}`; `orders`, the open orders by id, each with `appointment`, `deadline`, `release`, `state` (the furthest of `issued`, `released`, `assigned`, `in_yard`, `at_dock`), `quantity`, `staged`, `loaded`, `area`, `dock`, `area_freed`, `truck_arrival` and `truck`; and the counts `completed` and `completed_late` (orders completed since the start of the run, warm-up included, and, of those, the ones with `loading_end` after the deadline; neither is a KPI: `orders_completed` counts the completed orders of `O_W`, whose deadline is in the observation window (M-02), and W101's `orders_completed_in_window` the orders whose `loading_end` is in the window, whatever their deadline (M-15)). `order.issued`, `order.released`, `order.assigned`, `area.freed`, `truck.yard_arrived`, `truck.admitted` and `order.completed` gain these touches, and `request.opened` and `request.closed` the new kind's `requests`; two events are added, `order.staged` and `order.loaded`, each just after the `pallet.moved` of a drop-off for the order in its area or into its truck. An order leaves `orders` at its completion; no event is scheduled at a deadline. It amends W44: orders stay plain objects, and the plant has two entity kinds of its own, `production_line` and `plant_coordinator`. No existing event's time, order or payload moved. |
| W101 | Decided on 2026-12-10 by the coordinator, on Davide's delegation (G3 of the interactive review). `orders_completed` keeps its definition, the orders of `O_W` completed (M-02), and the plant guide's first KPI example shows it beside the count of `plant.orders()` and says why they differ; a plain count of the orders completed in the window is added as a second KPI. Found: on the first run `plant.orders()` listed 6 completed orders and `coordinator/orders_completed` was 5.0, since the KPI counts only the orders whose deadline lies in the window, which is as specified (M-02) and reads as "orders completed in the run". Built: companion rule M-15 and `PlantKPIs`' `orders_completed_in_window`, the number of orders whose `loading_end` is in the window whatever their deadline, a count over `OrderCompleted` events that the collector already holds (no new event, no change to the coordinator or the orders); it is the count of M-05's departures, which the plant completes at the same instant (T-07). The name states the population, so that it is not read as `orders_completed`, whose population is `O_W`. Consequences: `PlantKPIs` reports one KPI more (SR-01's collectors produce 157, where the refusal message of `attach_kpis` named 156 before); no digest, run or other KPI changes, since collectors are observers, except that the recorded KPI set of the plant trace fixture (`tests/fixtures/traces/generated/example_plant.simtrace`) gains the key and the fixture is regenerated; the guide's KPI table lists it. Tests: `test_kpis.py` (the scripted windows of AC-19 and of the boundaries, a failure inside the window, and SR-01's values computed from the events). |

## Amendment after the scoped review of the two rounds (2026-12-11)

A scoped review of review rounds A and B (`specs/research/2026-12-02-warehouse-review-rounds-review.md`, commits
`16f7bc1f..47b397a2`) found W95 met and W94 met in form but not in substance, and CI red on one stored image. The
coordinator ruled on its findings on 2026-12-11, on Davide's delegation; the rulings are W102 to W110, each with what
was decided and, once built, what was built.

| Decision | As built |
|---|---|
| W102 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (B1 and I1 of the scoped review). Studio's fit takes a font-independent width for the yard's text (a fixed widest yard text or the default estimate), a fitted view is refitted when the legend is toggled, the yard's text is never cut after a seek; `plant-fit` is regenerated by the recipe; `ci.yml` uploads Playwright's `test-results` when the browser step fails. Built: `fitCamera` takes no measure: it keeps room for `yardReserve`, the yard's text for 99 trucks waiting and 99 past their appointment (`yard · 99 trucks · 99 past appointment`, or the frame's own counts where higher), measured by `estimateWidth` (0.6 of the size per character, wider than `system-ui` at 12 px in Chromium on macOS and in the Playwright container), so the fitted camera is the same on every host and a seek from the fit's frame to a longer text cuts none (W109 later changed the wording to `99 late`, for the trucks serving a late order: the figures of this row are those of the first wording, and with `99 late` the reach is about 235 pixels and the fitted scale 17.03 px/m at 1200 by 500); the reserved text is made by `yardText`, so a change of the wording changes it with no other edit. The reach is about 322 pixels past the docks, whole under the cap of half the canvas from 660 pixels wide. The fitted plant's scale falls (15.4 px/m at 1200 by 500): one count of the plant's fitted labels is hidden and the vehicle-label sweep's measured counts moved, both re-measured in `map-labels.test.ts`. `Scene` records whether its camera is the fit's (cleared by a pan, a zoom, a focus or a camera set) and `Scene.refit()` fits a fitted view again at the host's size, and once more at the host's next resize; the viewer's legend (every way it is shown or hidden) and the offline player's call it. `plant-fit` alone of the thirteen stored images moved, regenerated in the arm64 container; `trace-ts` uploads `studio/test-results` and `studio/playwright-report` as `playwright-results` when a step fails. |
| W103 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (A6 and B2 of the scoped review; amends W96). Davide's intent is stock held in the rack until closer to the appointment; it is not lateness. The reference set's `margin` is no longer 0: it is a rule that scales with the plant, a multiple of the order's own nominal retrieval time (or the companion's equivalent quantity), not a number of seconds tuned on one scenario. The factor is chosen by measurement: over SR-01, SR-03A, SR-04 and the realistic plant, on seeds, the smallest factor of a short list (0, 0.25, 0.5, 1) for which late share and yard wait are within noise of `AssignAtRelease`'s in every one of them, then confirmed on seeds not used for the choice; rack stock, late share, yard wait and line wait are recorded for both policies in the reference table and the companion. If no factor of the list does it, the work stops with the table. W85's gate is checked again under the chosen margin. The hand-derived chronologies still name `AssignAtRelease` and are not touched. Built: the rule is worded in the companion's §15 (`start(o) = max(release, appointment - (T_B(q) + margin_factor x T_B(q) + margin))`, evaluated left to right, so factor 0 is W96's start to the last bit) and built as `AssignAtRetrievalStart(margin_factor=1.0, margin=0)`, both checked as `margin` was; the registry's name builds factor 1. The benchmarks take `AssignAtRetrievalStart:F` (`tests/intralogistics/plant/named.py`'s `area_assignment`), and the reference table gives the rack stock's mean and maximum. The choice (2026-12-11, macOS arm64, CPython 3.14.3, the first free area, paired 95 % intervals of the yard wait's difference against `AssignAtRelease`): SR-01 and SR-03A (seeds 5101 to 5105) do not tell the factors apart, with no late order and no yard wait under any policy; SR-04 (5101 to 5110) +34.5 [11.1, 57.9] at 0, +19.5 [4.5, 34.5] at 0.25, +15.2 [8.2, 22.2] at 0.5, +2.9 [-2.8, 8.6] at 1, and at 1.5, 2 and 3 the decisions of `AssignAtRelease` (the window reaches back past `k`); the realistic plant (5101 to 5110) not within noise at any factor up to 3 (+118.4 [99.7, 137.1] at 0, +69.1 [48.9, 89.3] at 1, +32.6 [11.2, 54.0] at 3), the cause being the docks the late assignments went to, not the estimate (one seed: orders staged in 0.87 of `T_B(q)`, none after its appointment; every yard wait a truck waiting for its dock). At five seeds the SR-04 differences were not monotone (0.25 in, 0.5 out); the coordinator's ruling of 2026-12-11 took ten. Stopped with the table as the decision required; the coordinator then ruled W111: factor 1 with the dock rule, measured and confirmed there. |
| W104 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (B2 and I5 of the scoped review, option (a); amends W94). The realistic example states its method as the sizer's target utilisations, with headroom (one step below the targets that reproduce the present counts, or what the measurement asks), `k` and the margin by W103, so that a reader can redo it; it is then measured on at least ten seeds never used to tune it, and the page says exactly what was measured (late share, yard wait, rack stock, battery charges, line idle), that `arrival_deviation` is 0, what happens with 10 % more demand, and shows the three lines that record the run for Studio. It keeps about 1,000 rack slots and about 20 vehicles. Its claim is never stronger than its table. Built, in two parts. First the configuration (fix round 1, Task 6, amended on the coordinator's ruling: the demand rate is the example's free input, and the page says what 10 % more demand does rather than requiring the plant to absorb it; then on Fable's review). `examples/plant_realistic.py` gives the sizer the demand (an order every 720 s, lead time 5 to 6 h), `k` (5 h, so that the rack keeps about 1,000 slots; `L_min >= k`), target utilisations and the rack's shape, and prints the sizer's counts; its warm-up is 7 h, the time the first trucks need to leave (appointment 5 to 6 h after the order, then an hour to load), and it prints an absent KPI as such. The reproducing targets are the nominal utilisations of the hand counts of the plant as first written (an order every 600 s, `k` 4 h, 6, 8, 8 vehicles and 6 docks: 0.663, 0.591, 0.428, 0.451) rounded up to the next multiple of 0.05 (0.7, 0.6, 0.45, 0.5); each is one step of 0.05 lower (0.65, 0.55, 0.40, 0.45); the lines' target is 0.85, S-42's threshold (the default 1 gives 3 lines at 0.942, warned). The rack has nine aisles (`aspect_ratio=4`, `search_radius=0`: 4 x 9 modules, 1,080 slots, `aisles` 0.657; the sizer's own 5 x 7 has 0.7995 and the same other counts). The sizer counts 4 lines, 6 docks and 6, 8 and 8 vehicles (22; nominal lines 0.706, A 0.587, B 0.519, C 0.378, docks 0.376; no warning); 719 nodes; left to the sizer `k` is 1,663 s and the rack 2 x 2 modules (`aisles` 2.06, warned). Measured under `AssignAtRelease` (`benchmarks/plant_realistic_seeds.py --area-assignment AssignAtRelease [--interarrival 654.5454545454545]`, a day each after the 7 h warm-up, tuning seeds 2001 to 2005, never to be used again): nine aisles 0 late of 624 due (yard wait 58 s on average, 1,289 s at most; rack 377 to 559 pallets on average, 775 at most; lines idle 0.19 to 0.45 and waiting for a pick-up 0.26 to 0.43; fleets busy 0.46 to 0.63, 0.53 to 0.62, 0.44 to 0.51; charges a day A 17 to 22, B 29 to 36, C 16 to 17), with 10 % more orders (interarrival 720/1.1 s, the plant as sized) 0 late of 689 (yard wait 56 s, 1,566 s at most; rack 465 to 633, 834 at most; lines idle 0.11 to 0.32, waiting 0.31 to 0.49); seven aisles (the sizer's 5 x 7, same counts) 0 late of 624 and of 689, lines waiting 0.33 to 0.55 and 0.41 to 0.62, idle down to 0.07 and 0.00. Why nine aisles: an intermediate configuration (an order every 600 s, `k` 4 h, the targets above, 7, 9, 9 vehicles, 7 docks, 5 x 7 rack, `aisles` 0.972; 5 h warm-up) was on time at its demand (0 late of 733 on 2001 to 2005) but with 10 % more orders (`--interarrival 540`) had 79 late of 646 completed of 658 due, 12 not completed, on seeds 2001 to 2004, the lines waiting 0.54 to 0.64 of the day while fleets A, B, C were busy 0.50 to 0.53, 0.64 to 0.70, 0.54 to 0.59; a fifth line did not shorten the wait; nine aisles with 7, 10, 10 vehicles had none late (0 of 733, 0 of 658): consistent with the aisles limiting pick-ups, not isolated since the vehicles changed too; 27 vehicles were outside the ruling's about 20. Then the measurement (fix round 1, Task 8). The example names the reference set's area assignment by name, `AssignAtRetrievalStart` with W111's `margin_factor` 1 and dock rule, its tuned `margin` of 900 s removed; it prints each sizer warning in full (`sizer: no warning` here) and says when a KPI is absent (`tests/test_docs_run_blocks.py` runs it with a warm-up of 1 h and a window of 1 h, in which no order is due and no truck arrives, whatever the draws). Measured with `benchmarks/plant_realistic_seeds.py` (default seeds now 3001 to 3010, the screening seeds 2001 to 2005, 5101 to 5110 and 5211 to 5220) on seeds 3001 to 3010, never used before, a day each after the 7 h warm-up, under the script as it stands and under `AssignAtRelease` on the same seeds (macOS arm64, CPython 3.14.3, four runs at once, 109 to 150 s a run; paired differences, reference set minus `AssignAtRelease`, 95 % t, `simulatte.statistics.paired`): 0 late of 1,169 due under both; yard wait 41 s on average over 1,156 trucks, 1,481 s at most, against 65 s, 1,341 s (difference of the seeds' means -23.7 s [-44.5, -3.0], of their maxima -113 s [-394, 168]); rack stock 601 pallets on average (554 to 661 a seed), 912 at most, against 421 and 852 (+179 [170, 189], +119 [93, 145]); charges a day A 20.0, B 29.4, C 15.8 against 18.0, 31.4, 16.4 (+2.0 [1.0, 3.0], -2.0 [-3.1, -0.9], -0.6 [-1.1, -0.1]); line idle by line L1 to L4 0.34, 0.32, 0.31, 0.33 against 0.36, 0.35, 0.34, 0.36 (each lower, the interval of L3 reaching 0); wait for a pick-up 0.31, 0.34, 0.37, 0.37 against 0.28, 0.32, 0.34, 0.34 (+0.025 to +0.033, each interval above 0). With 10 % more orders (`--interarrival 654.5454545454545`, the plant as sized; 119 to 172 s a run): 0 late of 1,275 under both; yard wait 46 s, 1,073 s at most, against 59 s, 1,374 s (-13.1 s [-28.0, 1.9]); rack 648 against 492 on average (+156 [145, 168]); lines idle 0.23 to 0.27 and waiting for a pick-up 0.35 to 0.43 under the reference set. `arrival_deviation` is 0, so every truck arrives on its appointment. The examples page gives both tables, says what was measured and nothing stronger (ten seeds are a sample), cites the margin-choice seeds 5101 to 5110 and 5211 to 5220 as such, shows the three lines that record the run for Studio (with `HOURS = 4`, 36.5 s and a trace of 28.2 MB), corrects the `staging_from_retrieval` sentence to a lower bound (0.30, from the sizer's `T_B` of 995.5 s, against the reference set's start 3,841.2 s before the appointment), and drops the table of the plant as first written (W94 keeps its figures). On review: the page's tables are printed by `benchmarks/plant_realistic_compare.py` from the two runs' `--json` files (each KPI of both, the paired difference with its 95 % t interval), whose command the page gives; the script is described as the reference set's area assignment with `StandardTrafficPolicy` and `EnergyAware`, which the reference set does not name; a test pins the recording block to the script's four lines it replaces. |
| W105 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (I2, I3, I4 and I7 of the scoped review). The deadlock shape recorded as new in W96 is the known `aisle_crossing` mechanism at a two-place node, seen under both area assignments and resolved by the standard traffic policy, and the documents say so; the guide's sentence on when `AssignAtRetrievalStart` decides as `AssignAtRelease` is corrected; a battery just above W97's refusal threshold is not a size to run at, said in a sentence and by a build warning when the derived reserve exceeds about half of `until`; the wrong numbers and names of I7 are fixed. Built so far: I4's warning, `BatteryWarning` (a `UserWarning` of its own category, since `build_plant` returns a plant and no report), raised by `build_plant` before the build when the reserve that `EnergyAware` by its name derives is more than half of `until`, naming the least `E_max` that keeps it at half or below, or the `until` to raise when that is the small term, each checked against the warning's own test (the realistic plant at 0.05 kWh, reserve 0.79, deadlocked under `StandardTrafficPolicy` with seeds 1 and 2, and at 0.06 kWh, 0.66, completed both), with the plant guide's sentences; and the documents of I2, I3 and I7. I2: the guide, the companion, `CLAUDE.md`, the changelog and W96's row say that seed 9961320 is the `aisle_crossing` mechanism at a two-place node, seen under both area assignments (seed 7340110, a shared fleet of six, forms it under `AssignAtRelease` at 1,422.65 s and completes under `AssignAtRetrievalStart`; both worlds complete under `StandardTrafficPolicy`; in the review's run over 300 fresh worlds (seeds 7340000 to 7340299) forced to each policy, for which `benchmarks/plant_policy_safety.py --worlds 300 --first 7340000 --no-invariants --area-assignment NAME` is the equivalent command, `WaitOnly` deadlocked in 2 of 66 congested worlds under `AssignAtRelease` and 3 of 66 under `AssignAtRetrievalStart`, the standard policy in 0 of 82 under either), and no longer that it was seen under one name only or that its routes cannot be told apart; round A's note is historical and is not edited. I3: the guide says when `AssignAtRetrievalStart` decides as `AssignAtRelease` (`(1 + margin_factor) x T_B(q) + margin >= k`, which the default `safety_factor_k` of 1 does not give: in a plant sized for a truckload, `k` 1,660 s and `T_B(33)` 1,005.4 s, each start is 654.6 s after the release), and SR-03A's lateness of 2.5 s against 1.8 s is no longer given as a result: the review's runs of `plant_deadlock_survey.py --random 5160000:5160200` under each policy, paired by seed over 200 runs, give +0.13 ± 0.61 s, which is not distinguishable, in the guide, the tutorial, the companion, W96's row and the changelog. The sentence on the margin rule of the reference set was written under W103 and W111 (factor 1 and the dock rule; the guide's sentence gives the general form). I7: the guide's one vehicle left on a station, 12 segments of 1 m, `weights` of a profile, "saturated" for SR-01's staging areas (the guide, `examples/plant_mini.py`, the examples page: the nominal utilisation is 1.246, and the mini example with 600 s in place of 900 s completes its 14 due orders, none late), the API page's `UTILIZATION_WARNING_THRESHOLD`, the segment id `C1~J` and the installation page's `uv init --bare` before `uv add`; the mini example's paragraph after its output is one sentence on the two counts. |
| W106 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (I6 of the scoped review). The reference table and the realistic-seeds benchmark run on Windows: the parent bounds each child process, with no `SIGALRM`, and their tests no longer skip there. Built: `benchmarks/bounded_runs.py` starts each run in a spawned process (at most `--jobs` at once), starts its clock when the process begins to call the target, and stops it at the limit by `terminate` and then `kill`; the two scripts use it in place of `ProcessPoolExecutor` and `SIGALRM`, and read the load averages only where `os.getloadavg` exists. On POSIX the table, the `--out` and `--json` files (but for the wall and load fields) and the exit statuses are those of before, checked on SR-01 and SR-02 and on two seeds of the realistic plant. A cut run is listed as `cut` as before but with no figures, since its process is stopped with what it had computed (a run cut by the step cap still has them). The other benchmarks that use `SIGALRM` (`plant_load.py`, `plant_deadlock_survey.py`, `plant_policy_safety.py`, `layout_safety.py`, `lane_safety.py`) stay on POSIX. Added in the fix round (Task 10): a thread of each run's process waits on its parent's sentinel and ends the process with `os._exit` when the parent is gone, so a parent killed by `SIGKILL` (or a console closed on Windows) leaves no run going on or running for ever (a test kills a parent and finds its child gone within seconds, and fails without the thread); both scripts close the generator of their runs (`contextlib.closing`), and `run_bounded(jobs=0)` raises `ValueError`. |
| W107 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (I8 of the scoped review; amends W99). The staging utilisation's warning says what it assumes (areas held from the release) and uses a threshold or a measure that does not fire on every sized plant of the documentation while missing the one that collapses, decided with the companion and checked against SR-01 to SR-04, the realistic plant and the review's collapsing variant. The realistic example prints the warnings in full. Built: companion S-41 and S-42 amended (section 4.6, with §16.1's and §16.4's values and a row of Appendix A) and `sizing.size`: no threshold on the staging areas counted from the release separates the plants: SR-01 has 1.246 by design and the realistic example 2.2255, and that plant had 1 late order of 707 under `AssignAtRelease`, the policy the value assumes (the review's B2, seeds 101 to 505, a day each) and the plant measured to collapse, the realistic example with `k` left to the sizer, has 0.4565, so `staging` is reported and no longer warned. The staging areas are not what saturates in that plant: with `k` 1,663 s the sizer gives a rack of 2 x 2 modules (120 slots, two service aisles), and the named missions policies keep one active mission per rack aisle (W77), so two aisles carry every storage and retrieval. Measured with the example's text, `k` removed (bounded runs, one at a time, at load 1.4 to 2.1): over a day on seed 101, 59 of 138 orders due completed, 56 late (the review's figures to the order), fleets A, B and C at 0.26, 0.23 and 0.23, the lines waiting for a pick-up 0.78 of the window, the rack holding 1 pallet on average; over 4 hours on seed 1, 6 of 15, and the same with four lines given (8 of 15), while the same `k` with the rack given as 1 x 8 modules (8 aisles, three lines, 240 slots) and as 5 x 7 (7 aisles, 1,050 slots) completed 15 of 15 with none late. The realistic example with 10 % more demand (interarrival 540 s, B2; the sizer gives it 1,200 slots in 8 x 5 modules, five aisles) over a day on seed 101: 109 of 158 due completed, 60 late, yard wait 9,109 s on average (the review's figures), fleet A at 0.39 and the lines waiting for a pick-up 0.74 of the window (409 s of wall time). S-41 adds two values, both warned by S-42 at W99's 0.85 with what they assume in the warning's text: `staging_from_retrieval`, `(min(k, T_B) + Q x t_cycle_C) / (T x n_staging_areas)`, an area held from the retrieval start by S-30's nominal `T_B`, a lower bound of the time an order holds an area (`AssignAtRetrievalStart` starts at its own `T_B(q)` plus its margin, its `T_B(q)` 1.47 to 1.93 times S-30's: 394.8 against 267.8 s in SR-01, 3,278 against 1,888.3 s in SR-04, 1,920.6 against 995.5 s in the realistic plant as it now stands (1,861 against 945.3 s, 1.97 times, as first written); W103's margin adds one more `T_B(q)`), and `aisles`, `lambda_p x (t_mission_A + t_aisle_B) / n_aisles` with `t_aisle_B` S-23's `t_mission_B` without its loaded travel and drop-off and `n_aisles` `N_y` (longitudinal) or `N_x` (transverse), both in `report.values` (fix round 1). Check (sizing only; the realistic plant as `examples/plant_realistic.py` stood at `76daa4e4`; "sized" leaves the seven counts to the sizer with `search_radius` 0; values rounded to four digits): SR-01 and SR-02: aisles 0.5505 (1 aisle), staging 1.246, from the retrieval start 0.4692, no warning (before: staging warned); SR-03A: 0.407 (2), 1.238, 0.4453, none (before: staging); SR-03B: 0.4137 (2), 0.2751, 0.1009, none; SR-04: 0.2756 (4), 0.6128, 0.2439, none; SR-04 sized: 0.709 (1), 1.2255, 0.4878, none (before: staging); SR-04 with `k` sized: 0.2756 (4), 0.3351, 0.2439, none; SR-03A sized (one dock of one area): 0.73 (1), 2.476, 1.042, warned on `staging_from_retrieval` (before: staging), a nominal value not measured; the realistic plant: 0.9594 (7), 2.2255, 0.3568, warned on `aisles` (before: staging); the collapsing variant (`k` sized, 1,663 s): 2.4709 (2), 0.4565, 0.3419, warned on `aisles` (before: nothing); the realistic plant with 10 % more demand (interarrival 540 s, B2): 1.5541 (5), 2.4728, 0.4094, warned on `lines` 0.9164 and `aisles` (before: lines and staging); the same with `k` sized: 1.9063 (3), 0.5135, 0.3799, warned on `lines` 0.9686 and `aisles` (before: lines). The other utilisations keep W99's 0.85. Known limits: `aisles` leaves out the B vehicle's way out of the aisle, the A vehicle's stay in it after its mission concludes and the moves that cross an aisle, and assumes the named policies' aisle rule; the realistic plant as given, on time on the seeds of the examples page and late on two of seven fresh seeds (B2), is warned at 0.959. Tests: `test_sizing.py::test_w107_*` and the W99 tests and SR-01, SR-04 and per-fleet expectations with the two values; `test_docs_run_blocks.py`'s first line of the realistic example's output. The realistic example's printing of the warnings in full is W104's second part (built: `examples/plant_realistic.py` prints each warning with its path, value, text and rule). |
| W108 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (A14 of the scoped review, with G3 of the interactive review; amends W101). `orders_completed` becomes the plain count of the orders completed in the window (what W101 added as `orders_completed_in_window`), and the count of the orders due in the window that were completed is renamed `orders_due_completed`. No alias: nothing was released. Everything that names them follows. Built: `PlantKPIs` declares and reports `orders_completed` (the orders whose `loading_end` is in the window, M-15) and `orders_due_completed` (the completed orders of `O_W`, M-02); `late_share` keeps its denominator, the completed orders of `O_W`, and its description now cites `orders_due_completed`; the companion's M-02, M-15, T-08 and Appendix A row, the plant guide, tutorial, examples, benchmarks, the skill, `CLAUDE.md`, `CHANGELOG.md` and the plant trace fixture's recorded KPI set (regenerated) carry the new names; no event, digest or run changes. |
| W109 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (the scoped review's "Can wait", done now). W100's request events work for a `Coordinator` subclass with its own kind in debug mode; a truck's count agrees between the map and the Overview's Facilities; "past appointment" is shown only when it means late; W97's refusal message gives `E_max`, the metres and the smallest `E_max` that passes; the CI comments and `CLAUDE.md`'s CI paragraph are corrected and the Windows lanes' limit is set by the workflow's own rule; a private review id is removed from the examples page; W98's typo is fixed. The rest of "Can wait" is listed in the round's result note and, where a user meets it, in the changelog's known limits. Built so far: debug mode checks a field operation against the touches of the entity's kind and of the kinds its class derives from (`simulatte.entities.base_kinds`), so a `Coordinator` subclass of its own kind opens and closes requests, with the catalog unchanged; W97's refusal gives `E_max`, the bound's metres with D, W and the bed, and the least `E_max` with four significant digits that passes, or, when `until` is the small term, the `until` to raise, each checked against the refusal's own test, and says that a size that only passes is not one to run at; `Profiles.automatic` refuses a keyword that is no field, or `profile_mode`, naming itself instead of `Profiles.__init__`; the Overview's Facilities line of a dock whose truck serves an order gives the order and its progress as the map's count and the dock's detail do, `D2 · T1 · order-1 · loaded 4 / 5` (`loaded 4` without a quantity), and keeps `T1 4 / 6 loaded`, against the bed, for a truck with no order; `YardTruck.late` (the order's deadline is past, the Overview's `late`) replaces `pastAppointment` and `lateTrucks` replaces `overdue`, so the yard's text is `yard · 2 trucks · 1 late`, in amber only for a late order (with no deviation in the arrivals every waiting truck is past its appointment), the Overview's Yard section says `2 trucks waiting (1 late)` and marks each late truck `late`, and the legend, the guide, `CLAUDE.md` and the changelog say so; the widest text the fit keeps room for is `yard · 99 trucks · 99 late`, 235 px past the docks against about 322, so the plant's fitted scale is 17.03 against 15.39 px/m at 1200 x 500 and the text is whole on canvases from 487 px (it was 660), and `plant-fit-chromium-linux.png` is the one stored image that moved; a zoom that leaves the scale as it is and a press that stays within 2 px of where it began leave a fitted view fitted (the legend refits it, tested in `viewer.spec.ts`), the mark of a pending refit is dropped after two frames, and the changelog and `CLAUDE.md` give the two limits of "a seek cuts no yard text" (a canvas under about 487 px wide, 100 or more trucks); and, in the fix round's Task 10: `ci.yml`'s comments and `CLAUDE.md` name CPython 3.12, 3.14 and 3.15 and give the measured times of the five completed runs of `release-windows` on the branch that have the 3.12 jobs (48638571956, 48641830089, 48662653318, 48674752089, 48703773256), and the Windows lanes' `timeout-minutes` stays 90 by the workflow's own rule: the longest measured part (`plant-layout-docs` on 3.12, 58 min 43 s, run 48638571956) times 1.45 is 85.1, rounded up to 5 minutes (the earlier runs had no 3.12 job and took at most 46 min 13 s); the "(G8)" of the examples page was already gone; the changelog's known limits list what a user meets of the rest of "Can wait" (the aisle rule's count of a vehicle on a cross-aisle node, the first question's 2.5 s and the unpicklable used instance, `initial_charge` 0.01, two X-04 messages, six limits of Studio's map); a field of wire type `any` counts as in an entity's own schema when debug mode checks the touches of a base kind (`validate_event(in_schema=)`, tested); the refusal of W97 for `until` as the small term closes without a word on the battery; Studio's comment on the fit's estimate drops its stale figures and a test title says "late order". The result note with the rest of "Can wait" is `specs/research/2026-12-02-warehouse-review-rounds-fixes-result.md`. |
| W110 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (the scoped review's judgment of the rounds' decisions). Confirmed as built: W97 by a derived reserve; X-04 as amended; W96's anchor at the appointment; the mini example (the guide's paragraph after its output shortened); no Run button on the two examples; `plant_coordinator` as its own kind; open orders only in the recorded state, lateness read as time past the deadline; the trailer filled by the order's progress; the legend beside the map. |
| W111 | Decided on 2026-12-11 by the coordinator, on Davide's delegation (amends W96 and W103; the measurements of W103's choice). The dock imbalance is a defect of the policy, not a cost of holding stock: `AssignAtRetrievalStart` chooses, among the free areas, one of the dock with the least committed work (orders assigned to its areas and not yet departed, counting the trucks waiting for it; ties by dock order), which is what a real dock scheduler does; it is worded in the companion's §15 first, then built with a test that fails under first-free. What `AssignAtRelease` does for the same choice is checked and said in the page; `AssignAtRelease` is not changed (the hand chronologies pin it). The reference set's margin factor is 1: it is the smallest that is within noise in SR-04 and it keeps a rack-stock gain there. The corrected policy at factor 1 is measured on the same ten seeds of SR-04 and of the realistic plant and confirmed on ten seeds not used so far; it is accepted when the late share is not worse than `AssignAtRelease`'s in both and the yard wait in the realistic plant is within noise or its remaining cost is small and stated with its interval in the page and the reference table; if the late share is still worse after the dock rule, the work stops with the table and no further rule is tried. W85's gate is checked again under the final policy. Built: worded in the companion's §15 first, then built in `AssignAtRetrievalStart.area(view, free)`: of `view.free_areas()`, the first by (dock, area) whose dock has the fewest orders of `view.orders()` (issued, not departed) assigned to it, through the new query `PlantView.dock_of(area)` (the smallest the view lacked; W80's walk asks it); `test_retrieval_start.py::test_the_area_is_of_the_dock_with_the_least_committed_work` gives the area of the second dock where first-free, `AssignAtRelease`'s choice, gives the first. `AssignAtRelease` keeps the first free area; it assigns at the release, when areas are scarce, and spread its trucks evenly over the realistic plant's six docks (20, 20, 19, 19, 21, 20 on one seed, against 31, 27, 23, 21, 12, 6 under the late assignment with first-free). Measured at factor 1 against `AssignAtRelease` on the same seeds (macOS arm64, CPython 3.14.3; paired difference of the yard wait, 95 % t): SR-04 choice 5101 to 5110 -28.7 s [-43.2, -14.3], confirmation 5211 to 5220 -34.3 s [-47.0, -21.7], late 0 and 0 of 1,615 due and 1 and 1 of 1,701 (seed 5211 under both); the realistic plant (542d8150) choice -12.9 s [-32.9, 7.1], confirmation -32.5 s [-43.9, -21.1], 0 late of 1,241 and of 1,195 due under both; rack mean 18.8 and 21.7 against 14.4 and 17.3 (SR-04), 647.0 and 610.3 against 486.6 and 435.5 (realistic); the line's wait for a pick-up 0.120 and 0.128 against 0.119 and 0.127 (SR-04), 0.388 and 0.359 against 0.358 and 0.329 (realistic). SR-01 and SR-03A: no late order and no yard wait under either. Accepted: the late share is the same and the yard wait shorter. Factor 1 was chosen under W103 with the first free area; the factors below 1 were not measured with the dock rule. W85's gate under it: SR-03A's survey 0 of 201 and 0 of 200 failed (seed 9960483 has a stuck wait, C-2's at 3402.4 s, and ends with another wait open for 12.6 s, a mission having concluded 0.8 s before the end: listed by the filter, not a standstill); SR-04 to `t_1` on 20261129 to 20261131 ran to the end with no failure and no stuck wait, 8, 42 and 22 orders staged after their appointment. The guide, the tutorial, the changelog, `CLAUDE.md`, the skill and the reference table follow. The unevenness under `AssignAtRelease` that the dock rule answers is in SR-04: the areas of dock 0 are assigned 0.72 and 0.61 of the window against 0.48 and 0.30 for dock 1's (over ten seeds), and `AssignAtRelease` pays for that in yard wait, as the companion and the guide say. |
