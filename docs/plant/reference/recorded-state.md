# Recorded state

A recording of a plant run holds, at every instant, the state of each production line and of the plant's
coordinator, which keeps the open orders and the trucks waiting in the yard. This page is the reference for those
fields.

You need it to read a plant's recording in code, or to write a tool that does.
[Record and replay a trace](../../observe/traces.md) shows how to record a run and read a trace, and
[Recorded state](../../intralogistics/reference/recorded-state.md) of the intralogistics section lists the fields
of the other entities of a plant: vehicles, fleets, racks, staging areas, docks, trucks, parking areas and charging
stations.

## Two entities of the plant

| Entity kind | Id | Records |
|---|---|---|
| `production_line` | `line-L<i>` | what the line is producing |
| `plant_coordinator` | `coordinator` | the open orders, the yard and two counts |

Orders, batches and the trucks waiting in the yard are plain objects, not entities, so they have no state of their
own in a recording. The coordinator records them in its state.

Only what has happened is recorded. A truck's arrival is absent until the truck reaches the yard, so a recording
read up to an instant shows nothing of the demand that a policy could not know at that instant.

## A production line

| Field | Value |
|---|---|
| `state` | `free`, `producing` or `awaiting_pickup` |
| `batch` | `{id, order, sku, quantity, produced}` of its batch, or null when the line is free |
| `since` | the instant its present state began |
| `until` | the instant the pallet in production will be finished, while one is; else null |
| `stand` | the id of its stand, `stand-L<i>`; written once |
| `index` | its index `i`, from 1; written once |

A line is `producing` while it makes a pallet, and `awaiting_pickup` while a finished pallet stands on its stand:
it makes nothing more until fleet A has picked the pallet up. A batch's id is `<order id>/<SKU id>`, and
`produced` counts the pallets of the batch made so far.

The stand is an entity of its own, of kind `stand`, and records the pallet on it.

## The coordinator

| Field | Value |
|---|---|
| `yard` | the trucks waiting for a dock, each as `{order, arrival}`, by arrival and then by order sequence |
| `orders` | the open orders by id: issued and not completed |
| `completed` | the orders completed since the start of the run, warm-up included |
| `completed_late` | those of them whose truck left after the deadline |
| `requests` | always empty: a plant opens no transport request |

A truck enters `yard` when it arrives and leaves it when its dock admits it. An order leaves `orders` when it is
completed.

`completed` and `completed_late` are not [KPIs](kpis.md#orders): they count from the start of the run, where the
KPIs count over the observed window.

### An open order

Each value of `orders` is a record:

| Key | Value |
|---|---|
| `state` | the furthest stage the order has reached, see below |
| `appointment`, `deadline`, `release` | its times, in seconds |
| `quantity` | its number of pallets |
| `staged` | the pallets dropped off for it in its staging area so far |
| `loaded` | the pallets dropped off in its truck so far |
| `area`, `dock` | the ids of its staging area and its dock; null before its assignment |
| `area_freed` | whether fleet C has picked its last pallet from the area, which is then free for another order |
| `truck_arrival` | when its truck arrived in the yard; null until it has |
| `truck` | the id of its truck at the dock, `truck-order-<n>`, from the admission; null before |

| `state` | The order |
|---|---|
| `issued` | is known, and its production may not start yet |
| `released` | may be produced: its release time, `appointment − k`, has come |
| `assigned` | has its staging area |
| `in_yard` | has its truck waiting in the yard |
| `at_dock` | has its truck at its dock |

The stages are ordered, and `state` never goes back. A truck can arrive before its order has an area: the order is
then `in_yard` with `area` null.

**Lateness.** A deadline has no event, so nothing in the record says that an open order is late. It is late when
the instant you read the state at is past its `deadline`.

## Reading the state

In a recording, `Trace.open(path).state_at((t, 10**9))` is the state at the end of time `t`, a dictionary from
entity id to fields: `state["coordinator"]["orders"]`, `state["line-L1"]["state"]`.
[Move to an instant](../../observe/traces.md#move-to-an-instant) explains the cursor.

In a live run an entity's `snapshot()` returns the same fields. The program runs the small reference plant,
`sr01_config()`, to 2450 s and prints both entities:

```python { .run }
from simulatte.intralogistics.plant import (
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)

config = sr01_config()
controller = plant_controller(
    area_assignment="AssignAtRetrievalStart",
    storage="RandomNearestSlot",
    retrieval="FifoPallet",
    missions_ab="OldestRequestNearestVehicle",
    missions_c="ByAssignmentNearestVehicle",
    rest="NearestParking",
    traffic="WaitOnly",
    routing="ShortestDistanceRouter",
)
env = plant_environment(config)
plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
env.run(until=2450)

state = plant.coordinator.snapshot()
print("yard", state["yard"], "completed", state["completed"], "of them late", state["completed_late"])
for order, record in state["orders"].items():
    print(order, {key: record[key] for key in ("state", "staged", "loaded", "area", "truck")})
line = plant.lines[0].snapshot()
print(plant.lines[0].id, line["state"], line["batch"]["id"], "produced", line["batch"]["produced"])
```

```text
yard [] completed 1 of them late 0
order-2 {'state': 'at_dock', 'staged': 6, 'loaded': 1, 'area': 'area-0.1', 'truck': 'truck-order-2'}
order-3 {'state': 'assigned', 'staged': 4, 'loaded': 0, 'area': 'area-0.0', 'truck': None}
order-4 {'state': 'released', 'staged': 0, 'loaded': 0, 'area': None, 'truck': None}
line-L1 awaiting_pickup order-4/S1 produced 2
```

The first order is complete and has left `orders`. The truck of the second is at the dock with one pallet loaded,
the third order is being staged, and the fourth is released and has no area yet.

## What changes the state

Each field changes at an event, and a recording at the `full` level holds every one:

| Field | Changed by |
|---|---|
| a line's `state`, `batch`, `since`, `until` | `batch.assigned`, `production.started`, `production.finished`, `batch.completed` |
| `yard` | `truck.yard_arrived`, `truck.admitted` |
| `orders` | `order.issued`, `order.released`, `order.assigned`, `order.staged`, `order.loaded`, `area.freed`, `truck.yard_arrived`, `truck.admitted`, `order.completed` |
| `completed`, `completed_late` | `order.completed` |

The [event catalogue](../../reference/events.md#plant-warehouse) lists the fields of each event. Studio draws the
yard and the orders from this state: see
[The yard and the orders of a plant](../../studio/reading-the-map.md#the-yard-and-the-orders-of-a-plant).
