# Warehouse plan 2: components — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** amended again on 2026-12-04 at the start of stage 4, against the code at `5020d4fc` (after the two fix
rounds of plan 1: I1 to I4, W65's leftovers, D1 and D2 of the deadlock-share investigation; points marked "amended at
stage 4"); amended on 2026-12-04 from the review of plan 1 (`90242def`), section 7 of
[`specs/research/2026-12-02-warehouse-plan-1-review.md`](../specs/research/2026-12-02-warehouse-plan-1-review.md);
written on 2026-12-02 from the approved design. Plan 2 is implemented on `feature/warehouse` in stage 4 (code at
`7dfd1933`); its result note is [`specs/research/2026-12-02-warehouse-stage-4-result.md`](../specs/research/2026-12-02-warehouse-stage-4-result.md).
Below, "D1" and "D2" without qualification
are this plan's decisions (the lane zone, the junction); the fix round's D1 (`NearestParking`, `055f9374`) and D2 (a
charge's travel may give up, `547d68df`) are named with their commits.

**Goal:** The generic holders `Stand`, `Rack`, `StagingArea` with lanes, `Dock` and `Truck` on plan 1's holder
interface; the layout kinds of 0.19.0 with their placement, schema 1.2 and the placement algorithm `layered-v3`; each
component tested alone and in small hand-built networks, and the lane evidence of §9 and §12.

**Architecture:** The components fill the extension points that plan 1 leaves for them: services in phases with an
exclusive lock (plan 1, Tasks 8 and 9), approaches, lanes, rule names and triggers. First the layout side of the new
kinds, then the components one by one. A route that starts or ends inside a staging row is composed by the fleet layer
from the router's route outside the rows and the holder's in-row path, and travelled as one route, so that the
traffic controller's held-back claim sees the row. Lanes get their own evidence task. A model with every component
closes the plan with an example, a trace fixture and Studio reading it.

**Tech Stack:** Python 3.12 to 3.15 and PyPy 3.12, SimPy 4.1, pytest with 99 % branch coverage, uv, ruff, ty; the
TypeScript workspace under `studio/` (pnpm, vitest).

**Spec:** [`specs/2026-12-02-warehouse-design.md`](../specs/2026-12-02-warehouse-design.md), W5, W14, W16, W24, W31,
§5.1 to §5.4, §5.6, §5.9, §9, §11 row 2, §12. For the rules that hold whatever the plant's numbers:
[`specs/2026-12-02-plant-warehouse-model.md`](../specs/2026-12-02-plant-warehouse-model.md) G-34, K-03, K-04, A-20 to
A-22, T-04 to T-07, F-13, F-33. Read the design whole and those rules before any task.

**Follows:** [plan 1, part C](2026-12-02-warehouse-1c-migration.md), whose interfaces are consumed as named there.
**Followed by:** [plan 3](2026-12-02-warehouse-3a-configuration-and-builder.md) (plant), which builds on Tasks 22 to
28, and [plan 5](2026-12-02-warehouse-5-studio.md) (Studio), which draws from the recorded state fixed in Tasks 23 to
25 and 28.

## Global Constraints

All constraints of plan 1 (part A's list and the additions of parts B and C) hold. In addition:

- Tasks are numbered 21 to 32, after plan 1's 1 to 20. One conventional commit per task, with that task's files only.
- Task 22 creates `specs/research/2026-12-02-warehouse-2-acceptance.md` (headings: Result, Changed expectations, Lane
  evidence, Gates, Decisions). Every plan 1 test whose expectation changes, and every test deleted, is listed there
  under "Changed expectations" (test id, old, new, cause as a task number and a design or companion item).
- Fresh random-world seeds start at 9940000 (plan 1 uses 9930000 to 9930999).
- Positions follow plan 1: ids `"<holder id>/<index>"`; a position changes at the end of the base pick-up or drop-off;
  conservation holds at every event (`PalletInvariants`).
- A holder of positions (stand, rack, staging area, truck, as plan 1's buffer) records `pallets` (position id → pallet
  id), `skus` (position id → SKU id), `reserved` (position id → mission id), `exits` (position id → mission id), each
  holding only the positions concerned, plus `capacity` and the constants of its kind, written once in the initial
  state.
- Components take handles (`NodeRef | PortRef`), never nodes. Nothing in `simulatte.layout` imports the intralogistics
  package: the layout calls component code only through `ComponentKind`.
- No order logic in this plan: no column sequence, no order-to-area or order-to-truck rule, no truck admission. Those
  are plan 3's.
- The lane rule of this plan (Task 25, D1 below): a row's lane zone has capacity 1, `hold_back`, and covers the row's
  position nodes and its two access nodes.
- Entity names (amended 2026-12-04). Once a kind is registered, a name of the form `<kind>-<n>` is refused by the
  registry (`entities.py:337-346`: `buffer-1` is refused today, and `stand-1`, `rack-1`, `dock-1` and `truck-1` are
  refused as soon as this plan defines the kinds). A name given to a stand, rack, staging area, dock or truck, in a test,
  an example or by plan 3, is therefore never `<kind>-<n>`; `Truck` and the others still generate `<kind>-<n>` ids when
  no name is given. Entity ids and node ids share one namespace and an id in it must also have no `/` or NUL: a
  component is never named as the node it stands on (Task 24).

## Plan 1 as it now is (amended 2026-12-04, from the review of plan 1)

The signatures this plan consumes are in the code as the plan writes them: the `Holder` interface, `Service`, `Phase`,
`LiftSpeeds`, `AGVType.lift`, the `Position` interface, `create_pallet`, `remove_pallet`, `register_rules`,
`Trigger.TRUCK_ARRIVED`, `ComponentKind` with `outline`, `TravelHost.lane_nodes` and `head` (which answer empty values,
`mission.py:325-332`), `TravelExecutor.travel`, which raises `NotImplementedError` for a tail, a lane node or a head
(`travel.py:507`), the view's `_end`, which raises it for a position whose holder has an approach (`view.py:384-390`,
behind `View.route_cost` and `energy`; so from Task 25 until Task 26 a view cost or a mission on a staging position
raises), `PalletInvariants` and `FullReplay` (amended at stage 4). Tasks 21, 29 and 30 were built by plan 1. What is new
or different, for the authors of the tasks below (each point is also stated in the task it concerns):

- Plan 1's review (section 7, point 12, finding I1) is done before this plan starts: Task 26 rewrites the router calls of
  `travel.standard_target`, which the fix of I1 (parts (a) and (b): a `None` before any router call when every arc
  leaving the vehicle's node has a blocked item, and the first claim tested first, once per distinct claim) changes.
  Start Task 26 from the function as that fix leaves it, and keep what its docstring then says of the router not being
  asked. Amended at stage 4: the early None is narrower than "every arc has a blocked item" alone. It applies only to an
  idle search, under exactly `ReservationController` with its own `ReservationView`, on the host's graph
  (`travel.py:353-355`); free flow, a custom controller or view, and a step aside get the whole search. It reads every
  arc leaving the node (`host.graph.outgoing(origin)`), including arcs a head forbids, so with a head it stays correct
  and fires only when the other arcs are blocked too. Task 26 keeps these conditions, and changes the docstring's "asks
  the router once for each node" (`travel.py:313-314`) to once, or twice when the host has lane nodes and the plain
  route crosses a row.
- `View.move_returned`, `View.made_way_from`, and (amended at stage 4) `View.move_ended` (`view.py:137`) and
  `View.delayed` (`view.py:124`) exist; the view's `idle_vehicles` and `ready_vehicles` leave out a vehicle without a
  node, and a vehicle a `Stay` was applied for is left out of `idle_vehicles` until the round's decisions end (I2,
  `0a82d927`); the stock rest slots leave alone a vehicle in a retry delay, of a mission or of a charge
  (`policies.py:132-137`), and `NearestParking` does not park again a vehicle that has just made way
  (`policies.py:314-315`); a charge's travel may give up, the vehicle keeping its place and standing out the delay in
  `CHARGING_WAIT` where it stopped (`547d68df`, `mission.py:699-722`). A route
  query about a vehicle with an emptied battery fails the run (`agv._fail_if_emptied`; `Fleet._reachable`, `View`'s
  reads); `Fleet.service_nodes` is computed once, at activation, from the live entities that define `service_nodes()`
  (a `Dock` covers its trucks, as Task 28 says, though they arrive after activation).
- `register_rules` rebinds `control.RULES`: read it as `control.RULES` (an `import` of the name at module load would see
  the old set).
- `Controller` has three slots (charging, dispatch, rest): a per-fleet dispatch needs a joint controller.
- `ChargingStation.request` takes no `until`.
- Rulings of 2026-12-04, done (amended at stage 4): `ChargingStation.swap`, the station's `swap_pool` field and the
  `mode` of the charging events are removed (W65, `afcef110`, `8fbbe2bc`; a charge is a `Charge` decision); the
  Overview lists untaken transport requests (W64, `8dc454bf`) and `docs/guides/studio-map.md` already says so.
- The file:line references below are those of `5020d4fc` (amended at stage 4). The travel's router call is in
  `_Trip._route` (`travel.py:974-990`), a method of the trip, not of `TravelExecutor`.

## Decisions this plan takes

Copied into the acceptance file by Task 32. D4 deserves the maintainer's ruling; Davide confirmed D1, D2 and D5 to D8
(W36, W37, W46 to W48) on 2026-12-02. Each is recorded in the design as a decision taken during planning (the W id in
brackets); D5 to D7 were folded into plan 1, which builds what they decide.

- **D1 (amends companion G-34; W37).** The lane zone covers the access nodes as well as the positions. With G-34's
  zone over the positions only, hold-back puts the zone into the claim of the leg onto the access node, so a vehicle
  waiting for the row stands on the junction (the aisle node the access node joins), which is the only way out of the
  row: every wait for an occupied row then ends in a deadlock. With the access nodes in the zone the wait moves one
  node back and the junction stays free. The traffic code is unchanged; `StagingArea` refuses any other declaration.
  The companion's G-34 and A-22 say so.
- **D2 (W37).** The junction of each access node counts as a service node: no vehicle rests there. A travel that
  starts on a junction claims the zone with its first leg and would wait on the way out, as a travel that starts on
  the access node would.
- **D3.** Routers know nothing of rows. Every route of the fleet layer avoids lane nodes except a fixed in-row head
  (from a vehicle inside a row to its access node) and tail (from an access node to the target position). The plain
  route is asked first and kept when it already has that shape, so the routers' kept searches still serve most
  requests.
- **D4 (W38).** `Truck` has `capacity` positions, all served from the dock's node and without geometry, because a
  mission's destination is a `Position` (plan 1, Task 9). The design's "no internal positions" is read as "no internal
  geometry".
- **D5 (companion F-14 in the generic fleet; W47; built by plan 1, Task 9).** `assign` and `charge` may name a
  vehicle on a rest or make-way move: the move is interrupted and the new work starts where it stops. The stock slots
  of plan 1 do not use this, so their results do not change.
- **D6 (companion E-07 in the generic station; W48; built by plan 1, Task 9).** A `charge` to a station with no
  available place records a request in the station's first-in first-out queue; the place is reserved for the oldest
  request when one is released, and its vehicle is sent at once.
- **D7 (W46; built by plan 1, Tasks 8 and 9).** A holder's service is `Holder.service(...)`, which returns phases;
  `LEAVING` is a timed phase at the holder (the return from inside a truck), not a travel to an exit node;
  `service_time` is a query that draws nothing.
- **D8 (W36).** The layout schema 1.2 is a bundle version: a bundle is 1.2 exactly when one of its targets is a
  `stand`, `rack`, `staging_area`, `dock` or `production_line`, and its automatic placement is then named
  `layered-v3`. Layout files keep 1.0 and 1.1 (no file field is added). A `truck` is never placed and never makes a
  bundle 1.2. `production_line` is plan 3's kind (Task 40); its layout entry is made here, with the others, so that
  every reader knows the kinds of 0.19.0 before plan 3 lands.

## Extension points of plan 1 that this plan fills

This plan changes no signature of plan 1. It fills these extension points:

| Plan 1 name | What this plan does | Task |
|---|---|---|
| `Placement` `"outlined"`, `ComponentKind.outline` (Task 4) | outlined placement, schema 1.2, `layered-v3`; `PLACEMENTS` gains the kinds of 0.19.0 | 22 |
| touches of the pallet, position and service events (Tasks 8, 9) | gain `stand`, `rack`, `staging_area`, `truck` | 23 to 25, 28 |
| `AGVType.lift` (Task 9); `Holder.service`, `service_lock`, `service_time` (Task 8) | read and overridden by `Rack` and `Truck` | 24, 28 |
| `Holder.check_reachable`, `approach`, `lanes` (Task 8) | overridden by `StagingArea` | 25 |
| `TravelHost.lane_nodes`, `head`, `travel(tail=)` (Task 7); the view's position costs (Task 10) | routes composed with the rows' paths | 26 |
| `register_rules` (Task 10) | `no_lift`, `lane_blocked`, `lane_conflict`, `no_pick_up` | 24, 25, 28 |
| `Trigger.TRUCK_ARRIVED` (Task 10) | raised by `Truck` | 28 |
| `Fleet.service_nodes` (Task 9) | `Dock.service_nodes()` | 28 |

## Review Focus

1. A vehicle that has dropped off in a row and has no mission: if the rest slot leaves it there it holds the row's
   zone for ever. The standard search must find a node outside by the side it entered. Plan 1's round fails a `Stay`
   (rule `stay_on_service_node`) only in the case it checks: the vehicle was raised idle in that round and the search
   finds a node at that instant (review M3; `coordinator.py:535-542`). A vehicle in a row whose way out is not
   admissible at that instant stays, legally; the stock slots retry, a custom slot may never. Task 26 tests the case the
   round catches, and decides how a row held by a vehicle with no mission is caught otherwise. Amended at stage 4: a
   vehicle in the retry delay of a mission (`TRAFFIC_WAIT`) or of a charge (`CHARGING_WAIT`, `547d68df`) also holds its
   row with no mission in progress; it is not idle, the round's stay rule does not apply and the stock rest slots leave
   it (`view.delayed`), so it leaves by its own retry or a make-way move. Whatever counts rows held without a mission
   says whether it counts these.
2. Two drop-offs confirmed into one row from the same side, in either order, and a pick-up whose path crosses a
   reserved position: the later confirmation is refused with `lane_conflict` or `lane_blocked` and nothing changes.
   Test in Task 26.
3. A rack slot at height 0, and a vehicle type without lift: no lift or descent phase and no zero-length timeout;
   above height 0 the type without lift is refused with `no_lift`. Test in Task 24.
4. A truck asked to depart while a mission into it is confirmed or a vehicle is inside: `ValueError` naming the
   mission or the vehicle, nothing removed, nothing retired. Test in Task 28.

## Sequence and gates

Tasks run in order; Tasks 21, 29 and 30 were folded into plan 1 and are kept as headings. Tasks 26 and 27 are the
difficult ones and should go to the most capable implementer; Tasks 23 and 28 are routine. The fix of finding I1 of the
review of plan 1 (the idle search, parts (a) and (b)) comes before Task 26, which rewrites the same function. Gates:
after Task 22, every pinned layout hash unchanged; after Task 26, `benchmarks/layout_safety.py --worlds 100 --first
100000` exits 0 with the counts of the base of this stage (`5020d4fc`, measured at the start of stage 4, after the fix
round's D1 and D2: 600 runs, 73 failed `deadlock`, 18 `battery_depleted`, and for the reservation runs 10,631 waits,
3,098 resolved deadlocks and 479 stuck waits, no violation), which Task 26 must leave unchanged (no world of that run
has a row), and plan 1's gate tests `test_three_transfers_keep_the_018_times` (`test_builders.py` and
`test_stock_slots.py`) unchanged (the floors of plan 1's Task 13 are met over the first 105 worlds, not 100, so a run
over exactly 100 worlds is compared with these figures and not with the floors); after Task 27, the lane evidence
recorded; after Task 28, the overhead gate of CI (plan 1, Task 2) and `layout_safety.py --worlds 200 --first 100000`
exits 0 with any change in its counts listed (against the base's figures for 200 worlds: 1,200 runs, 161 `deadlock`, 18
`battery_depleted`; 21,232 waits, 5,911 resolved deadlocks, 932 stuck waits); after Task 32, the gates of the acceptance record and one
review of the whole plan against §5.2, §5.6, §5.9, W5, W16, W24, W31 and W36 to W38.

---

### Task 21 — Services delegated to holders: folded into plan 1, Tasks 8 and 9

`Phase`, `Service`, `Holder.service`, `service_time`, `service_lock` and `approach`, the service events, the mission
process with its lock, phases and `LEAVING`, the drain of a phase (cause `"service"`), `LiftSpeeds` and
`AGVType.lift` are built by plan 1, Tasks 8 and 9 (W46), with the tests this task held (`test_services.py`). The
acceptance file is created by Task 22. Nothing is left here.

### Task 22 — Layout kinds of 0.19.0: outlined placement, schema 1.2 and `layered-v3` (§5.9, W24, W36, D8)

**Create:** `tests/layout/test_kinds_1_2.py`, `studio/packages/trace/test/layout-components.test.ts`,
`specs/research/2026-12-02-warehouse-2-acceptance.md`.
**Modify:** `src/simulatte/layout/kinds.py`, `binding.py`, `auto.py` (`auto_algorithm` is rewritten, below),
`identity.py` (the normalization of a saved `outline`, below), `bundle.py` (the version, below), `layout.py`
(`_validate`: `node_ids` and `outline` of registered kinds), `types.py` (`placement_defaults`),
`studio/packages/trace/src/layout.ts`, `studio/packages/scene/src/draw/pick.ts` (`UNPLACEABLE`).

**Interfaces (produces):**

```python
# layout/binding.py: plan 1's Placement "outlined" and ComponentKind.outline (plan 1, Task 4) are implemented here

# layout/kinds.py
PLACEMENTS: Mapping[str, Placement]  # plan 1's, plus stand, production_line: beside; rack, staging_area, dock:
# outlined
KINDS_1_2: frozenset[str]  # {"stand", "rack", "staging_area", "dock", "production_line"}


# layout/auto.py
@dataclass(frozen=True)
class TargetMetadata:  # today's fields, plus
    outline: Outline | None = None  # outlined kinds only, required for them; saved as four [x, y, 0.0] points


def auto_algorithm(targets: Iterable[TargetMetadata]) -> str:
    ...
    # "layered-v3" when a target's kind is in KINDS_1_2; else "layered-v2" or "layered-v1" as before


def outline_box(origin: Point, heading: float, along: tuple[float, float], across: tuple[float, float]) -> Outline:
    ...
    # the rectangle along[0]..along[1] by across[0]..across[1] in the frame at `origin` turned by `heading` degrees,
    # across positive to the left; corners counter-clockwise from (along[0], across[0]); shared by the components


# layout/identity.py
AUTO_ALGORITHMS = ("layered-v1", "layered-v2", "layered-v3")
```

Rules fixed here. An outlined target without an explicit position is placed at the mean of its four corners (exact,
one conversion to float), with rotation the heading of corner 0 to corner 1 in degrees modulo 360, footprint width
`|c0 c1|`, depth `|c1 c2|`, height 0; explicit fields win field by field. Outlined footprints are placed before the
beside rule and are obstacles for it and for the grid, as explicit placements are. `stand` is placed beside its node
with the default footprint 1 by 1 m; `production_line` beside its node with `placement_defaults` as for a facility
(its class is plan 3's, Task 40, which registers it against this entry); `truck` is not placeable (as `job`), and the
scene's `UNPLACEABLE` gains `truck`, so that no glyph is drawn for it. A bundle is schema 1.2 exactly when a target's
kind is in `KINDS_1_2` (W36: a bundle whose only new kind is `buffer` keeps its schema and `layered-v2`); its network
records are those of 1.1; layout files keep 1.0 and 1.1. Both readers refuse: 1.2 without such a target and 1.0 or
1.1 with one; an algorithm name that disagrees with the targets; an `outline` on a kind that is not outlined or
missing on one that is; a target of a 1.2 kind without `node_ids`; an outline that is not four finite points with
positive side lengths. `register_kind`'s checks of plan 1 (an outlined spec needs an outline function, a placement
must agree with `PLACEMENTS`) apply to the new entries.

What the code needs for this, amended 2026-12-04 (review of plan 1, section 7, point 1). The bundle's version comes from
its layers, not from its targets, in four places of `layout/bundle.py`: `_VERSIONS = ("1.0", "1.1")` (`:24`); `_version`
(`:568-571`), which returns `"1.1"` when a layer uses a 1.1 field and `"1.0"` otherwise; the choice of the network
records by `version == "1.1"` (`:269`, `:607`), which a 1.2 bundle must also take (its records are those of 1.1); and
the check at `:791`, where a saved bundle whose `schema_version` differs from `_version` of its layers reads as changed,
so a bundle that a target made 1.2 would always read as changed. This task changes all four: `_version` takes the
targets into account (1.2 exactly when one is in `KINDS_1_2`, else as today), the record choice is "1.1 or 1.2", and the
check at `:791` compares with the version so computed. `layout/auto.py:149` indexes `AUTO_ALGORITHMS` by a `bool`
(`auto_algorithm` returns `AUTO_ALGORITHMS[any(target.versioned ...)]`), so a third name needs the function rewritten,
not a longer tuple. `identity.py` normalizes a target's `size` by its path (`:65`, so that 2 and 2.0 hash alike); the
saved `outline` points (four `[x, y, 0.0]`) need the same normalization by their path.

- [ ] Tests, Python (`test_kinds_1_2.py`), on targets built by hand: `outline_box` at heading 0 and 90 with dyadic
  numbers gives exact corners; `auto_layout` with a rack target whose outline is a 5 by 5 box centred at (1.875, 0.0)
  places it at (1.875, 0.0), rotation 0.0, footprint 5.0 by 5.0; a buffer whose beside position would overlap that
  outline is moved past it; the grid avoids it; a stand target alone, and a production line target alone, name
  `layered-v3`; a bundle with buffers only keeps `layered-v2` and its hash; `TargetMetadata.from_dict`
  refuses each malformed case above; the saved-bundle validation of `bundle.py` accepts a 1.1 bundle of a test model
  extended by hand with a stand target (`schema_version` 1.2, `layered-v3`) and refuses each inconsistent variant;
  every hash pinned under `tests/layout` is unchanged; a saved 1.2 bundle, read back with its layers
  unchanged, is not reported as changed (the check at `:791`), and an outline written as `2` and as `2.0` hashes alike.
- [ ] Tests, TypeScript (`layout-components.test.ts`): the same extended bundle, and one with a `production_line`
  target, are read; each refusal of the list above; the 1.0 and 1.1 bundles of the trace fixtures read as before; a
  `truck` entity is neither drawn nor picked (`pick.test.ts`).
- [ ] Create the acceptance file with its headings.
- [ ] Implement both readers and the writer in this task.
- [ ] `uv run --all-extras pytest tests/layout --no-cov -q`; in `studio/`, `pnpm typecheck && pnpm test`; full suite.
- [ ] Commit `feat(layout): outlined placement, schema 1.2 and layered-v3 for the kinds of 0.19.0`.

**Acceptance (gate):** no pinned hash, digest or fixture changes.

### Task 23 — `Stand` (§5.2)

**Create:** `src/simulatte/intralogistics/stand.py`, `tests/intralogistics/test_stand.py`.
**Modify:** `src/simulatte/intralogistics/events.py` (`stand` in the touches of the pallet and position events, plan
1 Task 8), `__init__.py`.

**Interfaces (produces):**

```python
class Stand(Holder, Entity, kind="stand"):
    def __init__(self, *, env: Environment, name: str, node: NodeRef | PortRef, label: str | None = None) -> None: ...

    node: Node  # property, pending until bound; readonly
    position: Position  # its one position, "<id>/0"

    @property
    def pallet(self) -> Pallet | None: ...


# registered: ComponentKind("stand", nodes=("node",), placement="beside")
```

Rules fixed here: no source and no sink; its owner creates pallets on it with `create_pallet(stand.position, sku)`,
which raises while it is occupied or reserved; its services are the base time only (`Service()`); `service_nodes()` is
`{node}`; `check_reachable` returns None; `approach` returns (). Recorded state: `pallets`, `skus`, `reserved`,
`exits`, `capacity` (1).

- [ ] Tests: a pick-up mission from a stand to a sink buffer concludes at the time of the same mission from a source
  buffer with `pick_time=0.0`; `create_pallet` on an occupied stand raises and changes nothing; reservations as for
  any position; `FullReplay` and `PalletInvariants`; a model with a stand is placed beside its node, its bundle is 1.2
  and `layered-v3`, and the saved bundle reads back; the same model without the stand keeps its plan 1 hash; the
  bundle with the stand's `node_ids` removed is refused.
- [ ] Implement; focused run, full suite.
- [ ] Commit `feat(intralogistics): stands`.

### Task 24 — `Rack` (§5.2, W31, K-01 to K-05)

**Create:** `src/simulatte/intralogistics/rack.py`, `tests/intralogistics/test_rack.py`.
**Modify:** `src/simulatte/intralogistics/events.py` (`rack` in the touches of the pallet and position events, and
`rack.serving` in those of `service.started` and `service.ended`, plan 1 Tasks 8 and 9), `__init__.py`. The module
registers `no_lift` with `register_rules` (plan 1, Task 10).

**Interfaces (produces):**

```python
RackSide = Literal["left", "right"]  # seen along the aisle, from its first vertical to its last


@dataclass(frozen=True)
class RackSlot:
    span: int
    place: int
    side: RackSide
    level: int


class Rack(Holder, Entity, kind="rack"):
    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        aisle: Sequence[NodeRef | PortRef],
        levels: Sequence[float],
        sides: Sequence[RackSide] = ("left", "right"),
        places_per_span: int = 1,
        bay_width: float = 1.0,
        depth: float = 1.2,
        aisle_width: float = 3.0,
        heading: float | None = None,
        label: str | None = None,
    ) -> None:
        ...
        # aisle: the aisle node of each vertical, in order along the aisle; levels: heights in metres

    verticals: int
    spans: int
    levels: tuple[float, ...]
    sides: tuple[RackSide, ...]

    def slot(self, span: int, place: int, side: RackSide, level: int) -> Position: ...
    def address(self, position: Position) -> RackSlot: ...
    def vertical(self, position: Position) -> int: ...  # span * places_per_span + place
    def height(self, position: Position) -> float: ...
    def aisle_node(self, vertical: int) -> Node: ...


# registered: ComponentKind("rack", nodes=("aisle",), placement="outlined", outline=<the rack's box>)
```

Rules fixed here. Validation (`ValueError`): `aisle` distinct and not empty, its length a multiple of
`places_per_span` (at least 1); `levels` not empty, finite, at least 0 and strictly increasing; `sides` a non-empty
subsequence of `("left", "right")`; `bay_width`, `depth` and `aisle_width` finite and positive; `heading` finite or
None. Position index `((vertical * len(sides)) + sides.index(side)) * len(levels) + level`. Services: drop-off at
height `h`, `before = Phase("lift", h / up_loaded)`, `after = Phase("descent", h / down_unloaded)`; pick-up, `before =
Phase("lift", h / up_unloaded)`, `after = Phase("descent", h / down_loaded)`; at `h == 0` neither phase.
`service_lock`: one `simpy.Resource(capacity=1)` per vertical, shared by both sides and every level. `check_reachable`
returns `no_lift` when `h > 0` and the vehicle's type has no `lift` (plan 1's `AGVType.lift`, `LiftSpeeds`).
`service_time` is lift plus descent, and raises
`ValueError` naming the type for `h > 0` without `lift`. `service_nodes()` is the aisle nodes. Outline: `outline_box`
at the first aisle node with heading `heading` or, when None, the heading from the first aisle node to the last (a
rack of one vertical without `heading` raises `LayoutError` naming it at preparation), along from the least to the
greatest projection of the aisle nodes widened by `bay_width / 2`, across from `-(aisle_width / 2 + depth)` (or
`-aisle_width / 2` without a right side) to `aisle_width / 2 + depth` (or `aisle_width / 2` without a left side).
Recorded state: `pallets`, `skus`, `reserved`, `exits`, `serving` (position id → vehicle id, set by `service.started`
and cleared by `service.ended`), and the constants `capacity`, `levels`, `sides`, `verticals`, `places_per_span`,
`bay_width`, `depth` and `aisle_width` (the constructor's values, written once in the initial state and touched by no
event: the outline spans `aisle_width / 2 + depth` per side, and Studio needs the split to draw the rack's bands to
scale, plan 5).

- [ ] Tests, on a rack named `rack-R` whose aisle node is `R` (amended 2026-12-04: a rack is not named as its node,
  because entity ids and node ids share one namespace and `LayoutError: network node id collision with existing entity:
  'R'` follows; position ids are then `rack-R/0` and so on, in every test below) with a source buffer and the vehicle
  there, load 1.0, unload 2.0, levels `(0.0, 1.5, 3.0)`, `LiftSpeeds(0.25, 0.5, 0.25, 0.5)`:
  `test_a_drop_off_at_height_lifts_then_lowers` (level 1: slot occupied at 9.0, concluded at 12.0, `serving` set from
  1.0 to 12.0); `test_a_pick_up_at_height` (a pallet in a level 2 slot, a sink buffer at `R`: slot free and pallet on
  board at 7.0, loaded travel from 19.0, concluded at 21.0); `test_level_zero_has_no_vertical_phase` (times of the base
  time only; `service.phase` only `base`) and `test_a_type_without_lift` (level 0 served; level 1 refused with
  `no_lift`, nothing changed) (Review Focus 3); `test_one_vehicle_per_vertical` (free flow: two vehicles at a left level
  0 and a right level 2 slot of one vertical, the second in `OPERATIONAL_WAIT` until the first's `service.ended`; two
  verticals served at once); `test_ac21_one_service_per_vertical` (companion AC-21: slots of one vertical at levels 0
  and 1, an A drop-off and a B pick-up at that node at once: one service at a time, vertical times in K-04's sequence,
  the slot freed at the end of the base pick-up and the node when the vehicle leaves);
  `test_a_rack_records_its_drawing_geometry` (`bay_width` 1.25, `depth` 1.0 and `aisle_width` 3.0 in the entity snapshot
  and in the trace's initial state); `test_slot_addresses` (2 spans by 2 places by 2 sides by 3 levels: `slot` and
  `address` invert each other, ids `rack-R/0` to `rack-R/23` by the formula, `free_positions` in index order);
  `service_time` values and its `ValueError`; invalid constructor arguments; `FullReplay` with `serving`.
- [ ] Tests, layout: a rack of 4 verticals at x = 0, 1.25, 2.5, 3.75 on y = 0, `bay_width=1.25`, `depth=1.0`,
  `aisle_width=3.0`, both sides: outline corners (-0.625, -2.5), (4.375, -2.5), (4.375, 2.5), (-0.625, 2.5); placed at
  (1.875, 0.0), rotation 0.0, footprint 5.0 by 5.0; with the left side only, across runs from -1.5 to 2.5; a rack of
  one vertical without `heading` raises `LayoutError` at preparation; with `heading=90.0` it is turned.
- [ ] Implement; focused run, full suite.
- [ ] Commit `feat(intralogistics): multi-level racks served by vertical`.

### Task 25 — `StagingArea` and the lane declaration (§5.2, §5.6, W5, W16, W37, D1, D2)

**Create:** `src/simulatte/intralogistics/staging.py`, `src/simulatte/intralogistics/lanes.py`,
`tests/intralogistics/test_staging.py`, `tests/intralogistics/lane_support.py`.
**Modify:** `src/simulatte/intralogistics/events.py` (`staging_area` in the touches of the pallet and position
events), `__init__.py`. The module registers `lane_blocked` and `lane_conflict` with `register_rules` (plan 1,
Task 10); `StagingArea` overrides plan 1's `Holder.lanes`, `approach` and `check_reachable`.

**Interfaces (produces):**

```python
# lanes.py
Side = Literal["start", "end"]  # the end of a row at column 0, and the end at the last column


@dataclass(frozen=True, eq=False)
class Lane:
    area: StagingArea
    row: int
    nodes: tuple[Node, ...]  # start access node, the positions by column, end access node
    junctions: tuple[Node, Node]  # the other neighbour of the start access node, and of the end access node
    zone: Zone  # the declared lane zone, as the network resolved it

    def access(self, side: Side) -> Node: ...
    def path(self, node: Node, side: Side) -> tuple[Node, ...]: ...  # the access node of `side` up to `node`


# staging.py
class StagingArea(Holder, Entity, kind="staging_area"):
    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        rows: Sequence[Sequence[NodeRef | PortRef]],
        access: Sequence[tuple[NodeRef | PortRef, NodeRef | PortRef]],
        drop_off: Side = "start",
        pick_up: Side = "end",
        pitch: tuple[float, float] = (1.2, 0.8),
        margin: tuple[float, float] = (0.2, 0.0),
        heading: float | None = None,
        label: str | None = None,
    ) -> None:
        ...
        # rows[r][c]: the node of the position at row r, column c; access[r]: (start, end) access nodes of row r;
        # pitch and margin (along the rows, across them) are drawing geometry only

    rows: int
    columns: int
    drop_off: Side
    pick_up: Side

    def position(self, row: int, column: int) -> Position: ...
    def address(self, position: Position) -> tuple[int, int]: ...
    def side(self, operation: Operation) -> Side: ...
    def lane(self, row: int) -> Lane: ...  # after activation
    def lanes(self) -> tuple[Lane, ...]: ...  # plan 1's Holder.lanes, in row order
    def path(self, position: Position, side: Side) -> tuple[Node, ...]: ...
    def reachable(self, position: Position, side: Side) -> bool: ...

    # Holder: approach(position, op) == path(position, side(op)); check_reachable -> "lane_blocked" |
    # "lane_conflict" | None; service_nodes(): positions, access nodes and junctions; service: Service();
    # service_lock: None; service_time: 0.0


# registered: ComponentKind("staging_area", nodes=("positions", "access"), placement="outlined", outline=<box>)
# (constructor flattens rows row by row into _pending_positions and access into (start, end) pairs, row by row)
```

Rules fixed here. Validation (`ValueError`): at least one row, every row with the same number of columns (at least
one); every node handle distinct; `drop_off != pick_up`; pitch finite and positive, margin finite and at least 0.
Position index `row * columns + column`. At activation, from `env.layout.prepare().network`, for every row: exactly
one declared zone of capacity 1 with `hold_back` whose node members are exactly the row's nodes (both access nodes and
the positions) and whose node-pair members join consecutive row nodes; consecutive row nodes joined by arcs in both
directions; each access node with exactly two neighbours, ignoring direction, its row end and a junction that is not a
node of the area. Otherwise `LayoutError` naming the area, the row and the fault; for a zone over the positions only
the message names the missing access nodes. `reachable(position, side)`: no position on `path(position, side)` other
than `position` is `OCCUPIED` or `RESERVED`. `check_reachable(position, agv, operation)`: `lane_blocked` when not
`reachable` from `side(operation)`; else `lane_conflict` when the operation is a drop-off and `position` lies on the
in-row path, other than its own position, of a mission that holds a reservation or an exit reservation on a position
of the same row (its path is from the side of that mission's operation there); else None. Outline: `outline_box` at
position (0, 0) with heading `heading` or, when None, the heading from position (0, 0) to (0, columns - 1) (one column
without `heading`: `LayoutError` at preparation), along and across from the least to the greatest projection and
offset of the position nodes, widened by `pitch / 2 + margin` on each axis. `lanes()` and `service_nodes()` resolve
the lanes on first use after the layout is prepared, so the order of activation callbacks does not matter; the area's
own activation callback calls `lanes()` to run the checks. Recorded state: `pallets`, `skus`, `reserved`, `exits`,
`capacity`, `rows`, `columns`, `drop_off`, `pick_up`.

`lane_support.py` (fixed): `lane_world(env, *, rows=3, columns=4, zone="lane", aisles="loop",
controller="reservation", policy=None, derive_corridors=True, fleets=...)` builds by `Explicit` an area between a
start aisle and an end aisle with junctions on them (`aisles`: `"loop"`, one-way aisles each with a return aisle;
`"two_way"`, the companion's backbones; `"crossing"`, a junction with four neighbours where the waiting approach comes
from a feeder), a source buffer below the start aisle and a sink buffer below the end aisle; `zone="lane"` declares
D1's zones, `"positions"` G-34's, `"none"` none. Lengths and speeds give dyadic times.

- [ ] Tests (`test_staging.py`): addressing round trip; `path` and `approach` for both sides of a 3 by 4 area;
  `reachable` with an occupied and with a reserved position between, and with only the target occupied;
  `service_nodes` contains the junctions; activation refuses: no zone, a zone over the positions only (message names
  the access nodes), capacity 2, `hold_back` false, an extra member, an access node with three neighbours, a one-way
  arc inside a row; each refusal raises before the first event; invalid constructor arguments; outline of a 2 by 3
  area with columns at x = 1.0, 2.25, 3.5, rows at y = 0.0, 0.75, `pitch=(1.25, 0.75)`, `margin=(0.25, 0.125)`: along
  0.125 to 4.375, across -0.5 to 1.25, placed at (2.25, 0.375), footprint 4.25 by 1.75; `FullReplay` with pallets
  created on positions before activation.
- [ ] Implement; focused run, full suite.
- [ ] Commit `feat(intralogistics): staging areas whose rows are lanes`.

### Task 26 — Routes into and out of rows (§5.6, A-20, A-21, F-31, D2, D3)

**Create:** `tests/intralogistics/test_lane_routes.py`.
**Modify:** `src/simulatte/intralogistics/lanes.py`, `travel.py`, `mission.py`, `fleet.py`, `view.py`, and, if the first
choice of point 6 below is taken, `policies.py`.

**Interfaces (produces):**

```python
# lanes.py
def lane_route(
    router: Router,
    view: TrafficView,
    request: RouteRequest,
    *,
    lane_nodes: frozenset[Node],
    head: tuple[Node, ...] = (),
    tail: tuple[Node, ...] = (),
) -> Route | None: ...


# consumed, with their plan 1 signatures: TravelHost.lane_nodes and head, TravelExecutor.travel(tail=) (plan 1,
# Task 7); View.route_cost, energy and first_free with positions (plan 1, Task 10)
```

Rules fixed here. `lane_route`: `head`, when given, starts at `request.origin` and ends at an access node; `tail`, when
given, starts at an access node and ends at `request.destination`; a head and a tail in one lane give None without a
router call. With no lane nodes the router is asked once and its answer returned. Otherwise the router is asked
`request` as it is, and the answer kept when it begins with `head`, ends with `tail` and has no other lane node; else it
is asked once more with `avoid = request.avoid | (lane_nodes - set(head) - set(tail))` and that answer kept under the
same test; else None. The cost is the router's. `MissionExecutor`: `lane_nodes` is the union of `holder.lanes()` nodes
over the environment's holders, computed at activation; a vehicle whose node at activation is a lane node raises
`ValueError` naming the vehicle and the lane. A travel with a tail records (lane, tail) for its vehicle; `head(agv)` is
the reversed tail from the vehicle's node to the tail's access node while the vehicle's node is on that tail, else ().
The record is cleared by a departure from an access node to its junction. As the code is, `departed(agv, node)`
(`travel.py:1248`) passes only the node left, so that "a departure from an access node to its junction" cannot be told
from a departure from the same node into the row (amended 2026-12-04, review of plan 1, section 7, point 3). Open choice
for the implementer of this task, which the review leaves open: either add the next node to the protocol
(`TravelHost.departed` and `MissionRules.departed`, which plan 3b's `PlantRules.departed` also reads, Task 42), or keep
the direction in the executor's record. Whichever is taken, a test departs from an access node into the row and out of
it, and only the second clears the record; plan 3b is told which. The mission legs already pass their approaches as
tails and every travel its head (plan 1, Task 9). Every router call of the fleet layer goes through `lane_route`, and
they are more than the travel and the search (amended 2026-12-04, review point 5; lines amended at stage 4, and these
five are all the router calls of the fleet layer at `5020d4fc`): `Fleet._reachable` (`fleet.py:567`, its router call at
`:575`, shared by `assign`, `replace_pallet`, `send` and `charge`); the idle search (`travel.py:390`, each candidate,
with `head(agv)`); the travel (`_Trip._route`, `travel.py:974-990`, called at `:1003`, `:1375`, `:1379`, `:1406`,
`:1411`: its start, a reroute and a step aside); `View._route` (`view.py:300`, router call at `:316`, behind the view's
costs and energies; the view's `standard_target` now takes `parking=` and leaves out the nodes of
`View.made_way_from`, which the composed search keeps); and `MissionExecutor.reaches_next` (`mission.py:431`, router
call at `:449`, used by make-way and by the rest search). One more case is not a router call: `MissionExecutor._travel`
returns `ARRIVED` when the vehicle is already on the goal (`mission.py:612`), before the travel executor sees a tail, so
a non-empty tail would be skipped; this task says what a leg with a tail does for a vehicle standing on its goal and
tests it. Amended at stage 4: the same shortcut is taken in `TravelExecutor.travel` (`travel.py:509`), `Fleet._reachable`
(`fleet.py:569`, which answers True when origin equals destination) and `MissionExecutor.reaches_next`
(`mission.py:446`); what this task fixes holds in all four, and `reaches_next` composes a delayed mission's leg with its
pick-up approach as tail, as the leg is travelled (`mission.py:785-789`). A reroute or a step aside is not offered while
the vehicle is on a node of its head or its tail. `Fleet.assign` validates two legs: from `Fleet.start_node(agv)` (the
vehicle's node or, on a rest or make-way move, the node at which an interrupt would stop it, `TravelExecutor.stop_node`,
possibly a later node of its head; amended at stage 4, `fleet.py:251-261`, `:334`; `replace_pallet` and `charge` start
there too) or `after.destination` to the pallet's position unloaded, and from it to the destination loaded, each
composed as the executor will travel it, after the holders' `check_reachable` (plan 1's order), with `unreachable`. The
view composes a position's approach by plan 1's meaning of `loaded` (Task 10); an origin node that is a lane node is
accepted only as `start_node(agv)` (which `View.node(agv)` returns), with the part of `head(agv)` from that node on; any
other lane node end gives `inf`. The stock slots of plan 1 cost vehicles with positions (plan 1, Task
11) through the view, so their costs use the composed legs; but the stock dispatch slots do not use them unchanged for
holders with these rules (amended 2026-12-04, review point 6): `policies.py:221` calls
`view.first_free(request.destination)` without the vehicle, and no stock slot asks the origin's `check_reachable`, so
that `Fleet.assign` refuses (`lane_blocked`, `lane_conflict`, `no_lift`) and the round fails the run as
`invalid_decision`. Open choice, which the review leaves open: either the stock slot's `_servable` asks both checks (the
origin's `check_reachable(origin, agv, "pick_up")` and, through `first_free(destination, agv)`, the destination's), a
change to `policies.py` that this task then makes and tests; or the plan states, in its guide (Task 32) and in the
docstrings of the stock dispatch slots, that they are not for holders with these rules, and the models of this plan
(Task 27's controller, Task 31's example) write their own dispatch, as they already do. For holders without approach
every value is plan 1's.

- [ ] Tests (`test_lane_routes.py`, on `lane_world`): `test_a_drop_off_enters_by_the_drop_off_side` (the loaded leg
  ends with start access, P(1,0), P(1,1), P(1,2); no node of another row or of the end access);
  `test_a_vehicle_leaves_by_the_side_it_entered` (a C vehicle picks from the end side and leaves by it although the
  start side is nearer its destination; a B vehicle's next queued leg starts with the reversed path);
  `test_no_route_crosses_a_row` (a rest move and a make-way target across the area take the way around; with none,
  `send` is refused `unreachable`); `test_the_plain_route_is_kept_when_it_has_the_shape` (a counting router: one call
  when the plain answer has the shape, two when it crosses a row); Review Focus 1:
  `test_a_vehicle_left_in_a_row_is_sent_out` (`view.standard_target` of a B vehicle at P(0,2) is outside the area,
  reached by the start side; at the instant the vehicle is raised idle, with that node found, a rest slot that answers
  `Stay` for it fails the run `invalid_decision`, rule `stay_on_service_node`. Amended at stage 4: the slot needs no
  memory; once a `Stay` is applied the vehicle is left out of `view.idle_vehicles()` until the round's decisions end
  (I2, `0a82d927`), so the round ends and fails with that rule; the stayed vehicle is hidden from the dispatch slot too
  for the rest of that round), and, as restated (amended 2026-12-04, review point 4; cause amended at stage 4),
  `test_a_row_held_by_a_vehicle_with_no_mission_is_not_failed_by_the_round` (the standard search finds no node at the
  instant the vehicle becomes idle. The access node is in the zone the vehicle holds and is never the cause; a case
  that occurs is a vehicle idle on its access node at the end of a rest move that gave up there, the junction held,
  under the standard policy: `Stay` is not refused; the stock rest slots answer `Wait` while some other vehicle is busy
  outside a wait (`policies.py:59-61`, `:168-173`), else None until a later `VEHICLE_IDLE` or `PLACE_FREED`, and the
  vehicle leaves when the way is free; the row is not held for ever) and, if the choice below is taken, the lane
  monitor's count of a row held by a vehicle with no mission for longer than a bound; a give-up of an empty leg, and
  (amended at stage 4) of a charge's travel (`547d68df`), on the start access node: the vehicle stands out the delay
  there (`TRAFFIC_WAIT`, or `CHARGING_WAIT` with its place kept), the stock rest slots do not move it
  (`view.delayed`), and the retry, or a make-way move made meanwhile, starts with the head. Open choice for the
  implementer, which the review leaves open: whether such a row is caught some other way (a count in Task 27's lane
  monitor) or by nothing beyond the stock slots' retries; the plan's earlier statement that the stay rule fails the run
  in every such case does not hold; Review Focus
  2: drop-offs into row 0 from the start side at column 3 then column 1 (second refused `lane_conflict`), at column 1
  then column 3 (`lane_blocked`), a pick-up from the end side past a reserved position (`lane_blocked`), each with
  reservations, queues and events unchanged; `view.route_cost` of positions equals the composed route's cost, a lane
  node that is not the vehicle's gives `inf`; `first_free` skips a blocked position; a vehicle placed on a lane node
  raises at activation; under free flow the same routes are composed.
- [ ] Plan 1's gate test and every travel, motion and routing test keep their values (no holder has an approach, so
  one router call as before). The counting-router tests of this task count the calls of a travel or of a validation:
  after the fix of finding I1 the idle search does not ask the router at all when every arc leaving the vehicle's node
  has a blocked item, so no test of this task counts the router's calls of the idle search.
- [ ] Implement; focused runs of `tests/intralogistics`, full suite; `benchmarks/layout_safety.py --worlds 100 --first
  100000` exits 0 with the base's figures (amended at stage 4: 73 `deadlock` and 18 `battery_depleted` failures,
  10,631 waits, 3,098 resolved deadlocks and 479 stuck waits, as measured on `5020d4fc`).
- [ ] Commit `feat(intralogistics): routes into and out of staging rows are composed from the router and the area`.

### Task 27 — Lane evidence (W5, W16, §5.6, §9, §12, D1)

**Create:** `tests/intralogistics/test_lanes.py`, `tests/intralogistics/lane_worlds.py`,
`tests/intralogistics/test_lane_worlds.py`, `benchmarks/lane_safety.py`, `benchmarks/lane_throughput.py`,
`tests/intralogistics/test_lane_benchmarks.py`.
**Modify:** `specs/research/2026-12-02-warehouse-2-acceptance.md` (Lane evidence), `CLAUDE.md` (the `benchmarks/`
line).

**Interfaces (produces):**

```python
# lane_worlds.py
@dataclass(frozen=True)
class LaneWorldSpec: ...    # every draw below, frozen
def lane_world_spec(seed: int) -> LaneWorldSpec: ...
def run_lane_world(spec: LaneWorldSpec, *, policy: Literal["wait_only", "standard"]) -> LaneRunRecord: ...
class LaneMonitor(Monitor): ...   # plan 1's traffic monitor plus the lane checks below; see the next paragraph
@dataclass(frozen=True)
class LaneRunRecord: outcome: str; failure: tuple[str, float] | None; events: int; violations: tuple[str, ...]
                     lane_waits: int; lane_deadlocks: int; features: frozenset[str]
                     returned_moves: int; rest_waits: int   # rest and make-way moves that ended where they started;
                                                            # the rest slot's Wait answers
```

`LaneMonitor(Monitor)` cannot extend plan 1's monitor as it is (amended 2026-12-04, review of plan 1, section 7, point
7): `Monitor.__init__` takes a `BuiltWorld` and reads its `WorldSpec` throughout, with `reference_graph(spec)` for the
geometry (`tests/intralogistics/random_worlds.py:1392` on, `__init__` at `:1413`, lines of `5020d4fc`), and a lane world has neither. Open choice for the
implementer, which the review leaves open: either give lane worlds a spec the monitor can read (a `WorldSpec` for the
lane worlds, with the reference graph of their network), or split the part of the monitor that needs no spec into a base
that `LaneMonitor` extends; the interface above holds for both.

What the code does, to be stated in the acceptance file with these tests as evidence: `TrafficNetwork._ahead` adds a
held-back zone to the claim of leg `k` exactly when leg `k + 1` exists in the same route and enters the zone (its
segment or its end node is a member) and no leg `0..k` of that route lies in the zone; `ReservationController` grants
the claim all or nothing; `FreeFlowController` enforces nothing. So the zone is in the claim of the leg onto the node
just before the zone's first member, only when the legs into the row belong to the same travel (Task 26 composes them
into one), and a travel that starts on that node claims the zone with its first leg instead (D2).

- [ ] Step 1, the claim (`test_lanes.py`, on `TrafficNetwork` and `ReservationController` directly):
  `test_the_claim_onto_the_junction_includes_the_lane_zone` (zone over A, P0, P1: the claims of legs X→J and J→A of
  the route X, J, A, P0, P1 contain it; the route X, J alone does not);
  `test_a_zone_over_the_positions_only_is_claimed_one_leg_later` (zone over P0, P1: leg X→J without it, J→A with it);
  `test_a_zone_over_the_positions_only_deadlocks_a_wait_for_the_row` (buffers on the row's nodes, one vehicle serving
  P1, a second arriving for the row, `WaitOnly`: `RunFailure("deadlock")` naming both, the second holding J; the same
  scenario with A in the zone completes, the second having waited on X);
  `test_a_travel_that_starts_on_the_junction_waits_on_it` (the evidence for D2).
- [ ] Step 2, the cases of §9 (`test_lanes.py`, on `lane_world`, each under `WaitOnly` and `StandardTrafficPolicy`):
  `test_one_vehicle_per_lane` (a drop-off at P(0,0) from the start side and a pick-up at P(0,3) from the end side
  confirmed at 0: the second enters after the first has left; never two vehicles on row 0's nodes);
  `test_the_way_out_is_held` (`aisles="loop"`: a vehicle arriving for an occupied row waits on the node before the
  junction, never on J or A; the vehicle inside leaves with no `traffic.wait_started`; the waiter then enters);
  `test_two_vehicles_enter_one_area_in_different_rows`; `test_a_drop_off_side_and_a_pick_up_side_at_once` (rows 0 and
  1 at once from opposite sides; for row 2 the pick-up vehicle waits before its junction until the drop-off vehicle
  has left by the start side); `test_through_traffic_passes_a_junction_while_a_vehicle_waits_for_its_row`
  (`aisles="crossing"`: the through vehicle's arrival times equal those of the same world without the row's two
  vehicles); `test_through_traffic_toward_a_waiter_on_a_two_way_aisle_closes_a_cycle` (`aisles="two_way"`: under
  `WaitOnly`, `RunFailure("deadlock")` with the waiter, the vehicle inside and the through vehicle; under the standard
  policy the outcome is recorded; this is the limit Task 32 reports for plan 3).
- [ ] Step 3, corridors: `test_corridors_over_rows_change_nothing` runs every case of Step 2 with `derive_corridors`
  true and false and asserts equal records (arrival times by vehicle and node, wait intervals, conclusion times and
  outcomes). Expected: equal, because with D1's zone the corridor's claim from its port and the zone's held-back claim
  fall on the same leg, onto the junction. If a pair differs, apply the fallback in this task before going on: `Zone`
  gains `corridors: bool = True`; the members of a zone declared with `corridors: False` are not interior nodes for
  corridor derivation; `corridors` is a field of the network's `zones` declaration and makes a layout file and its
  bundle 1.2; `StagingArea` requires it false on lane zones; the test then asserts equality with corridors excluded.
- [ ] Step 4, stress. `lane_world_spec` draws, in this order: areas 1 or 2; rows 1 to 3; columns 2 to 6; aisles per area
  `loop`, `two_way` or `crossing`; drop-off vehicles 1 to 4, pick-up vehicles 1 to 3, through vehicles 0 to 2; vehicle
  lengths 0 or 0.5 to 1.0; speeds; horizon 900 s. Its controller is written in `lane_worlds.py` with the stream
  `lanes/dispatch`: each idle drop-off vehicle gets a pallet of the source to a position drawn among the free positions
  its `check_reachable` accepts; each idle pick-up vehicle a pallet drawn among those whose pick-up check passes, to the
  sink; through vehicles shuttle between the aisle ends by rest moves. Every world also has a rest slot (plan 1's stock
  slots) and runs under `StandardTrafficPolicy` as well as `WaitOnly`, and each run counts the rest and make-way moves
  that end where they started and the `Wait` answers of the rest slot, so that a loop between rest moves, make-way moves
  and the hold-back wait at a row shows as a number before it shows as `stalled` (review of plan 1, section 2: every
  position of a staging area, every access node and every junction is a service node, so most vehicles end a mission
  where they must move, behind a lane zone that admits one vehicle). `LaneMonitor` adds, after every event: at most one
  vehicle on a lane's nodes; a vehicle enters a position holding a pallet only to pick it up; no `traffic.wait_started`
  on an access node or junction whose needed resources include that lane's zone; a vehicle leaves a row by the access
  node it entered by; `PalletInvariants`; `FullReplay`. Each world runs under both policies. `test_lane_worlds.py`:
  seeds 9940000 to 9940019 give no violation and end returned or with a `RunFailure`; the monitor reports each lane
  check on a synthetic event stream that breaks it.
- [ ] Step 5, `benchmarks/lane_safety.py --worlds N --first S [--jobs J] [--limit SECONDS]` prints runs, events,
  outcomes by kind with their seeds, violations, lane waits, lane deadlocks by aisle style, the moves that ended where
  they started, the rest slot's `Wait` answers and the features exercised, and exits 0 exactly when no run has a
  violation, an exception or a timeout. Evidence: `--worlds 2000 --first 9940000`; record the output and the commit in
  the acceptance file.
- [ ] Step 6, the cost of a closed row (§12). `benchmarks/lane_throughput.py [--hours H] [--vehicles N ...]`: one 3 by
  11 area with `loop` aisles, an endless source feeding the drop-off fleet and an endless sink for the pick-up fleet;
  drop-offs fill the area from the column farthest from the drop-off side, three rows per column, and pick-ups empty
  it from the column nearest the pick-up side once a column is full (a controller written in the script, the plant's
  sequence in miniature); `N` vehicles per fleet for N = 1 to 4; under `ReservationController` with `WaitOnly` and
  with the standard policy, and under `FreeFlowController`. It prints, per configuration: pallets through the area per
  hour, mean drop-off and pick-up mission times, the mean and 95th percentile of the time a mission waits for a lane
  zone, the share of time each row is closed, failures by kind. Record an 8-hour run of every configuration.
  `test_lane_benchmarks.py`: both scripts run briefly, exit 0 and print every field.
- [ ] Focused runs, full suite.
- [ ] Commit `test(intralogistics): lane evidence, a lane stress and the cost of a closed row`.

**Acceptance (gate):** the lane safety run exits 0; the acceptance file states the hold-back finding, D1 with Step 1
as evidence, the corridor result and the throughput table.

### Task 28 — `Dock` and `Truck` (§5.2, T-04 to T-07, W38, D4)

**Create:** `src/simulatte/intralogistics/dock.py`, `tests/intralogistics/test_dock.py`.
**Modify:** `src/simulatte/intralogistics/events.py` (the truck events; `truck` in the touches of the pallet and
position events, and `truck.inside` in those of `service.started` and `service.ended`), `__init__.py`. The module
registers `no_pick_up` with `register_rules`; `Truck` raises plan 1's `TRUCK_ARRIVED`; `Dock` defines
`service_nodes()`, so that plan 1's `Fleet.service_nodes` holds its node although trucks arrive after activation.

**Interfaces (produces):**

```python
class Dock(Entity, kind="dock"):
    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        node: NodeRef | PortRef,
        length: float = 13.6,
        width: float = 2.4,
        label: str | None = None,
    ) -> None: ...

    node: Node
    length: float
    width: float

    @property
    def truck(self) -> Truck | None: ...
    def service_nodes(self) -> frozenset[Node]: ...  # {node}


# registered: ComponentKind("dock", nodes=("node",), placement="outlined", outline=<the bed's box>)


class Truck(Holder, Entity, kind="truck"):
    def __init__(
        self, *, env: Environment, dock: Dock, capacity: int, name: str | None = None, label: str | None = None
    ) -> None: ...  # the truck arrives at the dock

    dock: Dock
    capacity: int

    @property
    def inside(self) -> AGV | None: ...
    def depart(self) -> tuple[Pallet, ...]: ...  # the pallets it leaves with, in index order


@event_type("truck.arrived", touches={"dock": ("truck",)})
class TruckArrived(DomainEvent):
    truck: str
    dock: str


@event_type("truck.departed", touches={"dock": ("truck",)})
class TruckDeparted(DomainEvent):
    truck: str
    dock: str
    pallets: tuple[str, ...]
```

Rules fixed here. `Truck(...)` raises `ValueError` when the dock holds a truck; it emits `entity.created`, then
`truck.arrived`, and raises `TRUCK_ARRIVED`; created after activation it is no layout target. Its `capacity` positions
(at least 1) are served at `dock.node` and have no geometry. Drop-off service: `before = Phase("travel_in", (length / 2)
/ v_loaded, distance=length / 2, loaded=True)`, `leave = Phase("travel_out", (length / 2) / v_unloaded, distance=length
/ 2)`, with `v_loaded` and `v_unloaded` the `v_max` of the type's `speed_profile.limits` with the pallet's load weight
and with 0, at the battery level when the service starts; a `v_max` that is not positive raises `ValueError` naming the
type. Amended 2026-12-04 (review of plan 1, section 7, point 8): `limits` exists only for a `KinematicProfile`
(`speed.py:116-125`), so this task states, and tests, what a profile without `limits` does (the review does not say
which behaviour; the choice is recorded in the acceptance file's Decisions); the level `limits` takes is a share of the
battery capacity, 1.0 for a type without a battery (W41), not a charge in energy units. `service_lock`: one per truck,
so one vehicle is inside from `service.started` to `service.ended`. `check_reachable` returns `no_pick_up` for a
pick-up. `service_time` is `travel_in + travel_out` at level 1.0. `service_nodes()` is `{dock.node}`. `depart()` raises
`ValueError` naming the mission when a position is `RESERVED` and naming the vehicle when one is inside, changing
nothing; it also checks, before removing any pallet, that no pallet of the truck has an open transport request, and
raises `ValueError` naming the request when one has, changing nothing (`remove_pallet` refuses such a pallet,
`pallet.py:499-501`, and would do so after the pallets before it were removed); otherwise it emits `pallet.removed` for
each pallet in index order, then `truck.departed`, then retires the truck; plan 1's `Fleet.assign` then refuses its
positions (`holder_retired`). Dock outline: `outline_box` at the dock's node with the heading of the facility direction
of studio map §6.3 (away from the network), along 0 to `length`, across `-width / 2` to `width / 2`. Plan 1's
`FleetKPIs.mission_distance` counts the `distance` of the mission's `service.phase` events, so the bed is counted once.
A recorded `inside` is set and cleared through `Holder._begin_service` and `_end_service` with `deltas=`
(`pallet.py:384-424`: the holder changes its state whether or not `service.started` and `service.ended` are wanted, then
calls the base method with the deltas of that change); the same holds for a rack's `serving` (Task 24). Recorded state
of `dock`: `truck` (truck id or null), `length`, `width`; of `truck`: `pallets`, `skus`, `reserved`, `exits`,
`capacity`, `dock`, `inside` (vehicle id or null, set and cleared by the service events).

- [ ] Tests (`test_dock.py`), a dock named `dock-D` at node `D` (not named as its node, Task 24) with a source buffer
  and the vehicle there, a test profile giving `v_max` 1.0 loaded and 2.0 unloaded, length 12.0, unload 2.0, battery
  100: `test_a_drop_off_into_a_truck` (`travel_in` from 1.0, pallet in the truck at 9.0, `LEAVING` from 9.0, concluded
  at 12.0; level 94.0 at 7.0 and 88.0 at 12.0; `inside` from 1.0 to 12.0; `mission_distance` 12.0);
  `test_one_vehicle_inside_a_truck` (free flow: a second vehicle `OPERATIONAL_WAIT` until 12.0); Review Focus 4:
  `depart` with a confirmed mission into the truck, and with a vehicle inside, raises and changes nothing, and so does
  one with an open transport request on a pallet of the truck, after which no pallet was removed;
  `test_a_truck_leaves_with_its_pallets` (`pallet.removed` per pallet, then `truck.departed`, then `entity.retired`;
  `PalletInvariants` hold; `dock.truck` is None; a new truck can arrive); a second truck at an occupied dock raises; a
  mission into a departed truck's position is refused `holder_retired`; a pick-up from a truck is refused `no_pick_up`;
  a dock whose node's only neighbour lies at -x is outlined towards +x; `FullReplay` across arrival, loading and
  departure.
- [ ] Implement; focused run, full suite.
- [ ] Commit `feat(intralogistics): docks and trucks loaded from the dock's node`.

### Task 29 — Parking reservations and pre-empted moves: folded into plan 1, Task 9

`ParkingArea.reserve`, `arrive`, `leave` and `release`, the `parking.reserved` and `parking.released` events,
`PLACE_FREED`, `Fleet.moving` and `start_node`, `TravelExecutor.stop_node`, `View.moving_vehicles` and the
pre-emption of rest and make-way moves by `assign` and `charge` (D5, W47) are built by plan 1, Task 9, with the tests
this task held. Nothing is left here.

### Task 30 — Charging places and the station queue: folded into plan 1, Tasks 9 to 11

The station's places held until the vehicle leaves, its first-in first-out queue (D6, W48), `StationUse`,
`View.station_use`, `Fleet.charging` until the departure and `CHARGING_WAIT` as the idle disposition are built by
plan 1, Task 9 (and Task 10 for the view), with the tests this task held; the stock slot tests at a full station are
plan 1, Task 11's. Nothing is left here.

### Task 31 — A model with every component: example, determinism, trace fixture and Studio (§7, §9)

**Create:** `examples/intralogistics_components.py`, `tests/intralogistics/test_components_model.py`,
`studio/packages/scene/test/components.test.ts`, `studio/fixtures/map/components.json`.
**Modify:** `tests/intralogistics/test_examples.py` (pinned lines), `tests/fixtures/traces/generate.py`
(`EXAMPLE_FIXTURES` gains `"example_components": ("intralogistics_components", 200)`),
`tests/fixtures/traces/generate_map_frames.py`, `tests/fixtures/traces/generated/` (the new fixture).

The example, fixed: a stand fed by a process of the example that creates a pallet every 30 s while the stand is free;
a rack of 2 spans by 2 places, both sides, levels (0.0, 1.5, 3.0); a 3 by 4 staging area between a `loop` start aisle
and an end aisle; a dock whose trucks (capacity 6) arrive every 600 s and depart when full; fleets A (stand to rack),
B (rack to staging, from the start side) and C (staging to truck, from the end side) with a parking area and a
charging station each; `ReservationController` with `WaitOnly`; a controller written in the example with one dispatch
slot per fleet using only view queries and the area's `reachable`; horizon 3,600 s. It prints pallets created, stored,
staged, loaded, trucks departed and failures.

- [ ] Tests: `PalletInvariants` and `FullReplay` after every event of the example's run; the digest is equal with and
  without every subscriber and in two fresh processes with different `PYTHONHASHSEED`; the bundle is 1.2 and
  `layered-v3` with its hash pinned; the example's pinned lines; `test_no_event_touches_the_drawing_geometry` (over
  the example's recorded trace, no delta names the rack's `bay_width`, `depth` or `aisle_width`).
- [ ] Generate the trace fixture and the map frame; `tests/core/test_trace_fixtures.py` and the TypeScript conformance
  reader pass on it; `components.test.ts`: the frame projects without error, and every map item of another kind equals
  that of the same frame with the entities of the new kinds removed; the Overview panel builds (it also lists the
  untaken transport requests, W64: let the test expect the requests the example leaves untaken at its end, if any).
- [ ] In `studio/`: `pnpm typecheck && pnpm test`. Full suite.
- [ ] Commit `feat(examples): a model with a stand, a rack, a staging area and a dock`.

### Task 32 — Documentation, amendments and acceptance (§8, §11 row 2)

**Modify:** `docs/guides/pallets-and-missions.md` (the holders of this plan and their services: lift and descent, the
truck's bed; lanes and composed routes, reachability rules, docks and trucks), `docs/guides/intralogistics.md` (lanes in
the traffic section: the declaration, where a vehicle waits, the two-way aisle limit), `docs/guides/layout.md` (the four
kinds, outlined placement, schema 1.2, `layered-v3`), `docs/guides/events-and-traces.md` (every event added or changed),
`docs/guides/studio-map.md` (amended at stage 4: a stand, rack, staging area and dock keep the plain glyph of a kind
the map does not know until plan 5, `studio/packages/scene/src/index.ts:613-617`; a truck is not drawn; the Overview's
untaken requests are already documented),
`docs/api/intralogistics.md`, `docs/examples/intralogistics.md`, `zensical.toml` if pages are added, `CLAUDE.md`,
`skills/simulatte-intralogistics/SKILL.md` and `references/api-reference.md`, `CHANGELOG.md` (the unreleased 0.19.0
section: the new holders, lanes, layout kinds and schema 1.2), `specs/2026-11-21-agv-traffic-design.md`,
`specs/2026-11-23-layout-only-models-design.md`, `specs/2026-11-25-studio-map-design.md`,
`specs/2026-12-02-warehouse-design.md`, `specs/2026-12-02-plant-warehouse-model.md` (G-34), the acceptance file.
- [ ] Every `{ .run }` block runs, links resolve, `uv run --all-extras zensical build` is clean.
- [ ] Amendments, one section at the end of each: the traffic design (lane zones over the access nodes and the
  positions, the junction as the waiting limit, the two-way aisle cycle of Task 27); the layout-only design (the
  kinds, outlined placement, schema 1.2, `layered-v3`); the Studio map design (the 1.2 reader, the recorded state plan
  5 draws from: Tasks 23 to 25 and 28); the warehouse design (the hold-back finding under W37, the status line "plan
  2 implemented" with the head commit; D1 to D8 are already W36 to W38 and W46 to W48); the companion: check that
  G-34, A-22 and F-13, amended during planning, say what Task 25 built, and correct them if building showed
  otherwise.
- [ ] Gates: full suite with coverage, ruff check and format, ty, zensical, `pnpm typecheck && pnpm test` and the
  browser specs, the overhead gate on CPython 3.14 against both baselines, `benchmarks/layout_safety.py --worlds 1000
  --first 100000` (exit 0; the base's figures for those worlds, measured on `5020d4fc` at the start of stage 4: 6,000
  runs, 989 failed `deadlock` and 18 `battery_depleted`, and for the reservation runs 107,879 waits, 32,289 resolved
  deadlocks and 4,986 stuck waits, with no violation) and `benchmarks/lane_safety.py --worlds 2000 --first 9942000` (exit 0), the PyPy lane run locally as
  plan 1 Task 20 ran it, `benchmarks/large_fleet.py` at a span of 10 simulated minutes against plan 1's figures (report
  only).
- [ ] The acceptance file complete: Result; Changed expectations; Lane evidence; Gates; Decisions (D1 to D8 with
  their W ids and the maintainer's rulings where given).
- [ ] Commit `docs: holders, lanes and reservations; acceptance of plan 2; amendments to five documents`.

**Acceptance (gate):** plan 2 complete; plans 3 and 5 may start.

## Self-review

- Spec coverage: §5.2 `Stand` (Task 23), `Rack` with W31 levels and K-03 to K-05 (Task 24), `StagingArea` with W5,
  §5.6 and W37 (Tasks 25 to 27), `Dock` and `Truck` with T-04 to T-07 and W38 (Task 28); §5.3 `leaving` through the
  truck's `leave` phase (Task 28, on plan 1's services); §5.9, W24 and W36 kinds, schema and algorithm (Tasks 22 to
  25, 28); §9 lane cases, traffic evidence on lanes, invariants after every event, determinism (Tasks 27, 31); §12
  cost of a closed row (Task 27); §8 for this part (Task 32). Parking and charging places, pre-emption and services in
  phases are plan 1's (Tasks 21, 29 and 30 folded). The plant's order logic, admission and slots are plan 3's; drawing
  is plan 5's. - Types used later: `RackSlot`, `Lane`, `Side`, `lane_route`, `Stand`, `Rack`, `StagingArea`, `Dock`,
  `Truck`,
  `Truck.depart`, `KINDS_1_2`, `outline_box`, and the rules `no_lift`, `lane_blocked`, `lane_conflict`, `no_pick_up`
  are the names plans 3 and 5 consume, beside plan 1's.
- Proportion: signatures, fixed rules, test names and assertions; no bodies.
