# Slots and triggers

Every decision that the plant's [fixed rules](fixed-rules.md) leave open is taken by a slot of the plant's
controller. This page is the reference for the slots, the order in which they are asked, the triggers each
listens to, what each may answer, and the name and meaning of every rule that can refuse an answer.

You need it to write a policy of your own or to read the diagnosis of an invalid decision.
[Write a decision slot](../how-to/write-a-decision-slot.md) writes one step by step,
[Reference policies](policies.md) lists the policies you can choose by name, and [the plant view](view.md) what
a slot can read.

## The controller

`PlantController` holds the slots. Every argument is keyword-only and `None` when not given:

```python
PlantController(
    area_assignment=None,
    storage=None,
    retrieval=None,
    missions_ab=None,
    missions_c=None,
    rest=None,
    charging=None,
    traffic=None,
    routing=None,
    uses_helpers=True,
)
```

`plant_controller(...)` builds one from [names of the registry](policies.md) and objects of your own. There is no
default policy: a slot that is not given stays empty.

**Preflight.** `preflight(config, controller)` returns a `Preflight` whose `required` and `missing` name slots,
in the order of `SLOT_NAMES`, and whose `ok` says that none is missing. `build_plant` runs it before it builds
anything:

| Raises | When |
|---|---|
| `TypeError` | a slot holds a class instead of an instance, or an object without the slot's interface; the message names every such slot |
| `PreflightError` | a required slot is empty; the error lists them all |

| Slot | Required |
|---|---|
| `area_assignment`, `missions_ab`, `missions_c`, `rest`, `traffic`, `routing` | always |
| `charging` | when the battery is active |
| `storage`, `retrieval` | unless `uses_helpers=False` |

**Random draws.** A slot that draws defines `attach(rng)`. `build_plant` calls it once with the environment's
stream `policy.<slot name>`. A policy never draws from a stream of the demand or of production.

**A joint controller** subclasses `PlantController` and overrides `decide(view)`. It then decides for the five
slots of the round itself and is required to fill only `traffic` and `routing`. Its rest decisions are held to
the [service-node rule](fixed-rules.md#idle-vehicles) as a rest slot's are, and in a diagnosis its slot is named
`controller`.

## The decision round

The plant's coordinator runs a round at each instant at which a trigger was raised, after every physical update
of that instant and after the fixed rules of production and admission.

1. The round asks the slots that listen to a raised trigger, in this order: **area assignment, charging, missions
   A and B, missions C, rest**. The order is `BARRIER_SLOTS`.
2. A slot is asked again and again until it answers `None` or a `Wait`. Each decision is validated on the live
   state and applied before the next question.
3. The pass repeats while some slot returned a decision.

Applying an area assignment checks the dock's admission at once. Storage and retrieval are helper slots: the
missions slots ask them through the view, and they are not asked by the round. The plant opens no transport
request and has no dispatch slot.

**Answers.** A slot answers a decision, `None` (nothing now) or `Wait(until=t)` with `t` later than now, which
asks for the slot to be asked again at `t`. After `None` or `Wait` the slot still listens to its triggers.

**An invalid decision** is not applied and is never corrected or replaced by another policy: it
[fails the run](failures.md#invalid_decision). A request that waits for goods, a vehicle, a place or a route free
of traffic is a normal wait, not an invalid decision.

!!! warning "List every trigger that can change your answer"
    A slot is asked only when a trigger of its `listens` was raised, or at the time of its own `Wait`. A slot that
    answers `None` and is never asked again leaves its work undone, with no failure.

## The slots

| Slot | Interface | May answer | Decides |
|---|---|---|---|
| `area_assignment` | `listens`, `decide(view)` | `AssignArea(order, area)`, `Wait` | which eligible order gets which free staging area, and when |
| `storage` | `choose(view, pallet)` | a sequence of rack slots, best first | where a pallet ready on a line goes |
| `retrieval` | `choose(view, order, sku)` | a sequence of pallets, best first | which pallet of a SKU serves an order |
| `missions_ab` | `listens`, `decide(view)` | `Assign`, `Revoke`, `ReplacePallet`, `Wait` | the A and B missions: which vehicle takes which pallet where, now or queued |
| `missions_c` | `listens`, `decide(view)` | `Assign`, `Revoke`, `Wait` | the C missions |
| `rest` | `listens`, `decide(view)` | `Send(agv, target, "rest")`, `Stay(agv)`, `Wait` | where an idle vehicle rests |
| `charging` | `listens`, `decide(view)` | `Charge(agv, station, until)`, `Wait` | when a vehicle charges, where and to which level |
| `traffic` | a `TrafficPolicy` | its reactions | what a blocked vehicle does: wait, make way, reroute, give up |
| `routing` | a `Router` | a route | the route of each travel |

`listens` is a `frozenset` of triggers. `PERMITTED` is the table of the "may answer" column for the five slots of
the round, and a joint controller may answer all of them. A missions slot decides only the missions of its own
types: `missions_ab` A and B missions, `missions_c` C missions.

`AssignArea` is imported from `simulatte.intralogistics.plant`; `Assign`, `Revoke`, `ReplacePallet`, `Send`,
`Stay`, `Charge` and `Wait` from `simulatte.intralogistics`, the fleet layer that the plant is built from.
[Decisions](../../intralogistics/reference/decisions-and-rules.md#decisions) describes them.

**The helpers' answers are checked too.** Every slot the storage slot proposes must be a free, unreserved slot of
the plant's racks, given once. Every pallet the retrieval slot proposes must be available in the racks, of the
SKU asked, given once.

## Triggers

The plant exports the set of triggers that each slot of the round is expected to listen to:

| Set | Members |
|---|---|
| `AREA_ASSIGNMENT_TRIGGERS` | `ORDER_ISSUED`, `AREA_FREED`, `PALLET_STORED`, `TIMER` |
| `MISSIONS_AB_TRIGGERS` | `PALLET_READY`, `POSITION_FREED`, `PALLET_STORED`, `AREA_ASSIGNED`, `COLUMN_OPENED`, `VEHICLE_IDLE`, `MISSION_RETURNED`, `MISSION_REVOKED`, `PLACE_FREED`, `ROW_LEFT`, `AISLE_LEFT`, `TIMER` |
| `MISSIONS_C_TRIGGERS` | `TRUCK_ADMITTED`, `PALLET_STAGED`, `COLUMN_DONE`, `VEHICLE_IDLE`, `MISSION_RETURNED`, `MISSION_REVOKED`, `DEDICATION_ENDED`, `PLACE_FREED`, `ROW_LEFT`, `TIMER` |
| `REST_TRIGGERS` | `VEHICLE_IDLE`, `PLACE_FREED`, `WAY_FREED` |
| `CHARGING_TRIGGERS` | `VEHICLE_IDLE`, `VEHICLE_READY`, `TIMER` |

A slot that answers `Wait(until=t)` is asked again at `t` whether or not it lists `TIMER`. A slot that lists
`TIMER` is also asked at the time of every other slot's `Wait`. `REST_TRIGGERS` leaves it out, so the stock rest
slots are not asked at those times.

### The plant's triggers

Members of `PlantTrigger`, each raised by the rule that makes its change:

| Trigger | Raised when | Subject |
|---|---|---|
| `ORDER_ISSUED` | an order is issued | the order |
| `ORDER_RELEASED` | an order becomes releasable | the order |
| `LINE_FREED` | a line has completed its batch and is free | the line |
| `PALLET_READY` | a pallet is created on a line's stand | the pallet |
| `PALLET_STORED` | a pallet reaches a rack slot | the pallet |
| `MISSION_REVOKED` | a confirmed mission is revoked | the mission |
| `AREA_ASSIGNED` | an order is assigned its area | the order |
| `COLUMN_OPENED` | a column opens for drop-offs, column 11 at the assignment included | the order |
| `PALLET_STAGED` | a drop-off in a staging area ends | the pallet |
| `ROW_LEFT` | a vehicle leaves a row's access node, in either direction | the area |
| `AISLE_LEFT` | a vehicle departs from a node of an aisle's zone to a node outside it | the zone's id, `aisle:W<k>` |
| `COLUMN_DONE` | every pick-up expected in the pick column has happened | the order |
| `AREA_FREED` | the last pallet of an order is picked up from its area | the area |
| `TRUCK_IN_YARD` | a truck arrives in the yard | the order |
| `TRUCK_ADMITTED` | a truck enters its dock | the order |
| `DOCK_FREED` | a truck leaves its dock | the dock |
| `ORDER_COMPLETED` | an order is complete | the order |
| `DEDICATION_ENDED` | a C vehicle's dedication to a truck ends | the truck |

### The fleet layer's triggers

Members of `Trigger`, from `simulatte.intralogistics`, that the plant's slots listen to:

| Trigger | Raised when |
|---|---|
| `POSITION_FREED` | a position becomes free; for the plant's missions, a rack slot |
| `VEHICLE_IDLE` | a vehicle becomes idle: at the start, after a mission with no queued successor, after a charge |
| `VEHICLE_READY` | a queued mission is about to start |
| `MISSION_RETURNED` | a mission returns to `confirmed` after its vehicle gave up the travel to the pallet |
| `PLACE_FREED` | a place of a parking area or a station is freed |
| `WAY_FREED` | another vehicle releases what blocks a vehicle that a stock rest slot keeps waiting for a place to go |
| `TIMER` | the time of a slot's `Wait` is reached |

## Rule names

A refused decision names the rule it breaks. The name is `error.diagnosis.rule` of the failure, and
`InvalidDecision.rule` of a refused command. `PLANT_RULES` is the set of the plant's own names.

### The plant's rules

| Rule | Refuses |
|---|---|
| `not_permitted` | an answer that its slot may not give, or a mission of the other missions slot's type |
| `not_a_free_slot` | an answer of the storage slot that is not a free, unreserved rack slot, or that repeats one |
| `unknown_order`, `unknown_area` | an area assignment of an order or an area that is not the plant's |
| `order_completed` | an area assignment of a completed order |
| `order_assigned_once` | an area assignment of an order that was assigned before |
| `area_not_free` | an area assignment to an area that holds an order |
| `wrong_fleet` | a mission given to a vehicle whose fleet does not serve its type |
| `not_a_rack_slot` | an A mission whose destination is not a rack slot |
| `not_a_staging_position` | a B mission whose destination is not a position of the plant's staging areas |
| `no_order` | a B mission to an area that holds no order; a C mission of a pallet committed to no order |
| `no_residual` | a B mission for an order that needs no more pallets of that SKU |
| `wrong_position` | a B mission whose destination is not the position the column rules allow |
| `not_b_mission` | another pallet for a mission that is not a B mission |
| `wrong_sku` | another pallet, or an answer of the retrieval slot, of another SKU |
| `pallet_committed` | another pallet that is already committed to an order |
| `pallet_not_available` | another pallet, or an answer of the retrieval slot, that is not available in a rack |
| `truck_absent` | a C mission whose order's truck is not at its dock |
| `wrong_truck` | a C mission whose destination is not a position of its order's truck |
| `column_not_current` | a C mission of a pallet that is not in its order's pick column |
| `dedicated_elsewhere` | a C mission for a vehicle dedicated to another truck |
| `truck_dedicated` | a C mission to a truck that has another dedicated vehicle |

### Rules of the fleet layer and the holders

The plant's decisions also meet these rules of the generic components below it:

| Rule | Refuses |
|---|---|
| `unknown_vehicle` | a decision about a vehicle that is not of the fleet |
| `pallet_not_at_position` | a mission of a pallet that is not at a position |
| `pallet_taken` | a mission of a pallet whose exit another mission has reserved |
| `same_position` | a mission whose destination is the pallet's own position |
| `holder_retired` | a mission into a truck that has left |
| `destination_not_free` | a mission to a position that is occupied or reserved |
| `incompatible` | a vehicle that may not serve that holder or station |
| `vehicle_charging` | a mission or a charge for a vehicle that travels to a station, waits for one or charges |
| `vehicle_busy` | a mission, with no `after=`, for a vehicle that has a mission in progress or queued |
| `queue_order` | a mission queued after a mission that is not the last of the vehicle's queue |
| `unreachable` | a mission, a move or a charge with a leg that has no route |
| `unknown_mission`, `mission_started` | a revocation or a new pallet for a mission that is not the fleet's, or that has started |
| `no_lift` | a mission to or from a slot above the ground for a vehicle that does not lift |
| `no_pick_up` | a pick-up from a truck |
| `lane_blocked` | a pick-up or a drop-off for which another position on the path inside the row is occupied or reserved |
| `lane_conflict` | a drop-off at a position that lies on the path of a mission already confirmed in the row |
| `stay_on_service_node` | a `Stay` on a service node, or a round that leaves an idle vehicle on one |
| `target_is_service_node` | a rest move whose target is a service node |
| `same_node` | a move whose target is the vehicle's own node |
| `parking_full` | a move to a parking area with no free place |
| `not_idle` | a `Stay` for a vehicle that is not idle |
| `no_battery` | a charge with the battery inactive |
| `unknown_station` | a charge at a station that is not of the fleet |
| `invalid_level` | a charge whose `until` is not above 0 and at most 1 |
| `level_reached` | a charge whose `until` is not above the vehicle's present level |
| `wait_not_later` | a `Wait` whose time is not later than now |

A program that handles a refusal reads `rule`:

```python
try:
    plant.run()
except RunFailure as failure:
    if failure.kind == "invalid_decision":
        print(failure.diagnosis.slot, failure.diagnosis.rule)  # for example: missions_c truck_absent
```

The excerpt assumes a `plant` and `RunFailure` from `simulatte.failures`. [Failures](failures.md#invalid_decision)
lists the other fields of the diagnosis, and
[Rule names](../../intralogistics/reference/decisions-and-rules.md#rule-names) of the fleet layer gives the rules
of the layers below in full.

## The order of the checks

A decision is refused at the first check that fails. For an `Assign`, in this order:

1. The controller refuses an answer outside its slot's, `not_permitted`.
2. The vehicle: `unknown_vehicle`.
3. The pallet: `pallet_not_at_position`, `pallet_taken`, `same_position`.
4. The destination: `holder_retired`, `destination_not_free`.
5. `incompatible`, then `vehicle_charging`, then `vehicle_busy`, or `queue_order` with `after=`.
6. The holders' rules, the origin's pick-up first and then the destination's drop-off: `no_lift` at a rack,
   `lane_blocked` and `lane_conflict` at a staging area, `no_pick_up` at a truck.
7. The plant's rules, in the order of the table below.
8. Last, `unreachable`.

| Mission | The plant's checks, in order |
|---|---|
| A | `wrong_fleet`, `not_a_rack_slot` |
| B | `wrong_fleet`, `not_a_staging_position`, `no_order`, `no_residual`, `wrong_position` |
| C | `wrong_fleet`, `no_order`, `truck_absent`, `wrong_truck`, `column_not_current`, `dedicated_elsewhere`, `truck_dedicated` |

So for a C mission, a pallet with an occupied or reserved position between it and the truck side of its row is
refused `lane_blocked`, and the column rule is not reached. `column_not_current` refuses a pallet that its row
lets through but that is not in the order's pick column. `view.pick_pallets(order)` lists only the pallets that a
C mission may pick now.

For a `ReplacePallet` the plant's checks are `not_b_mission`, `wrong_sku`, `pallet_committed` and
`pallet_not_available`, in this order. They come after the fleet's checks of the pallet and before
`unreachable`, so a pallet that another mission takes from its rack is refused `pallet_taken`.

## Changes that raise no trigger

A slot that passed over a request because a row or an aisle was held is asked again when a vehicle leaves it
(`ROW_LEFT`, `AISLE_LEFT`). Four changes free something without a trigger that the missions slots listen to, so
a policy that depends on them is asked again only at its next trigger:

- A `ReplacePallet` makes the previous pallet available in its rack and raises nothing for it.
- A `ReplacePallet` that moves a B mission's origin to another aisle frees the first aisle with no `AISLE_LEFT`.
- A vehicle whose segment out of an aisle or a row has an infinite travel time counts as out of it from then,
  with no departure raised.
- A C mission concluded at the truck by a vehicle with a queued successor raises `VEHICLE_READY`, not
  `VEHICLE_IDLE`, and neither missions set holds `VEHICLE_READY`. The reference policies queue no mission and do
  not meet this.

`ROW_LEFT` and `AISLE_LEFT` are raised by the plant's mission rules, `PlantRules`. A subclass of `PlantRules`
that overrides `departed` without calling `super()` raises neither.
