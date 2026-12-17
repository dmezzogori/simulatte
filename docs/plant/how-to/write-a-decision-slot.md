# Write a decision slot

This page writes a policy of your own for one decision slot of the plant, area assignment, and runs it beside
named policies in the other slots. After it you can write a policy for any slot.

You should have done the [tutorial](../tutorial.md), which writes a retrieval policy in its step 4.

## The two kinds of slot

A plant has nine slots. Seven take a policy object that you write. The other two, `traffic` and `routing`, take
a [traffic policy](../../intralogistics/reference/traffic.md#the-policy) and a
[router](../../intralogistics/reference/routing.md) of the fleet layer, the generic intralogistics components
that the plant is built from.

| Slot | You write | It answers |
|---|---|---|
| `area_assignment` | `listens` and `decide(view)` | `AssignArea(order, area)`, `Wait(until)` or `None` |
| `missions_ab` | `listens` and `decide(view)` | `Assign(pallet, destination, agv)`, `Revoke`, `ReplacePallet`, `Wait(until)` or `None` |
| `missions_c` | `listens` and `decide(view)` | `Assign(pallet, destination, agv)`, `Revoke`, `Wait(until)` or `None` |
| `rest` | `listens` and `decide(view)` | `Send(agv, target, "rest")`, `Stay(agv)` or `None` |
| `charging` | `listens` and `decide(view)` | `Charge(agv, station, until)` or `None` |
| `storage` | `choose(view, pallet)` | the candidate rack slots, best first |
| `retrieval` | `choose(view, order, sku)` | the candidate pallets, best first |

The first five are **decision slots**. The plant asks one after a trigger named in its `listens` was raised, and
applies each answer before it asks again, until the slot answers `None`. `storage` and `retrieval` are
**helpers**: they propose, and the missions slot chooses among their answers through `view.storage(pallet)` and
`view.retrieval(order, sku)`.

[Triggers](../reference/slots.md#triggers) lists the triggers of each slot, and
[The decision round](../reference/slots.md#the-decision-round) the order in which a round asks the slots.

## Steps

1. **Write a class with `listens` and `decide`.** `listens` is the set of triggers after which the plant asks
   the slot. The plant exports the set that suits each slot: `AREA_ASSIGNMENT_TRIGGERS`, `MISSIONS_AB_TRIGGERS`,
   `MISSIONS_C_TRIGGERS`, `REST_TRIGGERS` and `CHARGING_TRIGGERS`.
2. **Read the state from the view.** `decide` receives a [`PlantView`](../reference/view.md). Here
   `view.free_areas()` lists the staging areas with no order, `view.eligible()` the orders that have no area
   yet, and `view.now` is the time. An order has an `appointment`, the time its truck is due.
3. **Answer one decision, or say when to ask again.** `AssignArea(order, area)` is the decision. `Wait(until=t)`
   asks for the slot to be asked again at `t`. `None` means nothing to decide: the slot is asked again at its
   next trigger.
4. **Give the object to `plant_controller`** in place of a name.

The policy below gives an order its staging area `lead` seconds before its truck is due, earliest appointment
first.

```python { .run }
from simulatte.intralogistics import Wait
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    AssignArea,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)


class AssignBeforeAppointment:
    """Area assignment: an order gets a free staging area `lead` seconds before its truck is due."""

    listens = AREA_ASSIGNMENT_TRIGGERS  # the triggers after which the plant asks this slot

    def __init__(self, lead):
        self.lead = lead

    def decide(self, view):
        free = view.free_areas()
        if not free:
            return None  # asked again when an area is freed
        orders = sorted(view.eligible(), key=lambda order: (order.appointment, order.sequence))
        for order in orders:
            if order.appointment - self.lead <= view.now:
                return AssignArea(order, free[0])
        if orders:
            return Wait(until=orders[0].appointment - self.lead)  # asked again at that time
        return None  # asked again when an order is issued


def run(area_assignment):
    """Three hours of the small reference plant with `area_assignment` and named policies elsewhere; three KPIs."""
    config = sr01_config().replace("run.observation_duration", 3 * 3600)
    controller = plant_controller(
        area_assignment=area_assignment,
        storage="RandomNearestSlot",
        retrieval="FifoPallet",
        missions_ab="OldestRequestNearestVehicle",
        missions_c="ByAssignmentNearestVehicle",
        rest="NearestParking",
        traffic="WaitOnly",
        routing="ShortestDistanceRouter",
    )
    plant = build_plant(
        plant_environment(config), config, controller=controller, demand=builtin_demand(composer=FixedComposer())
    )
    collectors = plant.attach_kpis()
    plant.run()
    kpis = collectors.plant.scalars()
    return [kpis[f"coordinator/{name}"] for name in ("late_share", "dock_stay_mean", "staging_pallets_mean")]


for lead in (1200, 400, 0):
    late, stay, staged = run(AssignBeforeAppointment(lead))
    print(f"lead {lead:4} s: late share {late:.2f}, {stay:.0f} s at the dock, {staged:.2f} pallets staged on average")
```

```text
lead 1200 s: late share 0.00, 253 s at the dock, 8.20 pallets staged on average
lead  400 s: late share 0.00, 253 s at the dock, 2.79 pallets staged on average
lead    0 s: late share 0.00, 409 s at the dock, 0.25 pallets staged on average
```

The `lead` trades floor space for time at the dock. With areas given 1200 s ahead the staging areas hold eight
pallets on average, and a truck is loaded as soon as it docks. With areas given at the appointment they hold
almost none, and a truck stays at the dock two and a half minutes longer, while its pallets are retrieved.

## What the plant checks

The plant checks every answer before it applies it, and never corrects one. An order that already has an area, or
an area that is not free, fails the run with a `RunFailure` of kind `invalid_decision`. Its diagnosis names the
slot, the decision and the rule that was broken: [Failures](../reference/failures.md#invalid_decision) describes
it, and [Slots and triggers](../reference/slots.md#rule-names) lists the rule names.

A policy reads the plant only through the view's queries and the documented fields of what they return. It must
not read the environment or the orders not yet issued:
[What a policy may read](../reference/view.md#what-a-policy-may-read) states the rule.

## Missions slots

A missions slot is written the same way and has more to respect: a vehicle must be free, a rack slot must not
be reserved, a truck accepts only the pallets of its order. The
[plant warehouse example](../examples/plant-warehouse.md) writes both missions slots and both helpers from
scratch.

!!! warning "Keep one mission per staging row and per rack aisle"
    The named missions policies never give a second vehicle a mission into a staging row or a rack aisle that a
    mission already uses. A policy without that rule can deadlock two vehicles under the `WaitOnly` traffic
    policy. `view.held_rows(agv)` and `view.held_aisles(agv)` give the rows and aisles to avoid;
    [How vehicles share the floor](../explanation/traffic.md#how-vehicles-share-the-floor) explains why.
