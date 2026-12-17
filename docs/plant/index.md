# The plant warehouse

The plant warehouse is a complete model of the finished-goods warehouse of a production plant. Production lines
fill a rack, orders are retrieved to staging areas and loaded on trucks at the docks, and three AGV fleets move
the pallets. The library builds the plant and enforces its physical rules. You choose the policies that take its
decisions, by name or by writing your own, and compare them on the same plant, the same demand and the same
seeds.

This page shows what the model contains and runs a first plant. After it you can run a reference plant, read its
output and know which page to open for your task.

You need Simulatte [installed](../introduction/installation.md). You do not need the intralogistics pages first:
the plant pages link to them where a concept is used.

## Who it is for

Use the plant when your question is about control and not about the building: which pallet to retrieve, when
to give an order its staging area, which vehicle takes which mission, when to charge. The plant, its demand and
its KPIs are fixed by a configuration, so two policies can be compared with nothing else changed, and a result
can be reproduced by someone else from the configuration and the seeds.

If you want to lay out a network of your own, with your own holders and flows, build it with the
[intralogistics components](../intralogistics/index.md). The plant's topology is fixed. The plant is built from
those components, and the plant pages call them the **fleet layer**.

## The plant and its flow

A pallet crosses the plant in three legs, each carried by a fleet of its own:

```mermaid
graph LR
    Line["Production line"] -->|"fleet A"| Rack["Rack"]
    Rack -->|"fleet B"| Area["Staging area"]
    Area -->|"fleet C"| Truck["Truck at a dock"]
    Yard["Yard"] -.->|"a truck enters<br/>when the dock is free"| Truck
```

- A **production line** makes the pallets of an order, one at a time.
- Fleet **A** carries each pallet from the line to a free slot of the **rack**.
- Fleet **B** carries the pallets of an order from the rack to the order's **staging area**.
- Fleet **C** carries them from the staging area into the order's **truck** at a **dock**. The order is complete
  when its last pallet is loaded and the truck leaves.
- A truck that arrives before its dock is free waits in the **yard**.

An **order** asks for 1 to 33 pallets of one or more SKUs, on one truck with an **appointment**, the time the
truck is due. Production of an order starts a fixed time before its appointment, the **production lead** `k`. An
order is **late** when its truck is loaded after its **deadline**, a fixed allowance after the appointment.

On the floor the four parts stand in a row, in the direction of the flow:

![The map of a small plant: a production line on the left, a rack, two staging areas and a dock with a truck on the right, with a parking area and a charging station for each fleet below](../assets/studio/map-annotated.png)

<!-- Made by scripts/docs/studio_screenshots.mjs from examples/plant_mini.py (the environment's seed, 0), at t = 2,240 s. -->

*The plant of this page in Studio, 2,240 s into its run.*

1. The **production line**, with its output stand.
2. The **rack**, a band on either side of its aisle.
3. The two **staging areas** of the dock.
4. The **dock**, with a truck that is being loaded.
5. The count of trucks in the **yard**.
6. A **parking area**. Each fleet has one.
7. A **charging station**. Each fleet has one.
8. The vehicle of fleet A, at rest in its parking area.
9. The vehicle of fleet B, which carries a pallet.
10. The scale bar.

[Reading the map](../studio/reading-the-map.md#the-map-at-a-glance) explains every mark.

## A first plant

The script below is a whole run. It builds the small reference plant, `sr01_config()`: one line, a rack of 24
slots, one dock with two staging areas and one vehicle in each fleet. An order of six pallets arrives every
900 s. Every decision is taken by a named policy, and the run lasts three simulated hours.

```python
"""A mini warehouse: the small reference plant and its orders, named policies, three hours, recorded for Studio."""

from simulatte import TraceRecorder
from simulatte.intralogistics.plant import (
    Dist,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)

# The small reference plant: one line, 24 rack slots, one dock, one vehicle per fleet, and orders of 6 pallets
# (4 of S1, 2 of S2). Two overrides: an order every 900 s, not 600 s, and a run of three hours.
config = sr01_config().with_overrides(
    {"demand.order_interarrival_time": Dist.constant(900), "run.observation_duration": 3 * 3600}
)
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
TraceRecorder(env, "plant_mini.simtrace", level="full")  # before the build, to record the whole run
plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
collectors = plant.attach_kpis()
plant.run()
env.close()  # the trace file is complete only after this; open it with `simulatte view plant_mini.simtrace`

kpis = collectors.plant.scalars()
orders = plant.orders()
print(f"t = {env.now:.0f} s; {len(orders)} orders issued, {sum(order.completed for order in orders)} completed")
completed, due = kpis["coordinator/orders_due_completed"], kpis["coordinator/orders_due"]
print(
    f"orders_due_completed {completed:.0f} of {due:.0f} due in the window, "
    f"orders_completed {kpis['coordinator/orders_completed']:.0f}"
)
print(f"late share {kpis['coordinator/late_share']}, mean lateness {kpis['coordinator/lateness_mean']} s")
for key, fleet in collectors.fleets.items():
    print(f"fleet {key}: utilisation {fleet.scalars()[f'fleet-{key}/utilization']:.2f}")
```

Save it as `plant_mini.py` and run it with `python plant_mini.py`. It takes about a second and prints:

```text
t = 10800 s; 11 orders issued, 10 completed
orders_due_completed 9 of 9 due in the window, orders_completed 10
late share 0.0, mean lateness 0.0 s
fleet A: utilisation 0.17
fleet B: utilisation 0.37
fleet C: utilisation 0.24
```

This block has no Run button, because Python in the browser cannot write the recording.

The first line counts the orders as `plant.orders()` lists them. The second gives two KPIs:
`orders_due_completed` counts the completed orders whose deadline falls in the observed window, and
`orders_completed` every order completed in it. The [tutorial](tutorial.md) reads the KPIs one by one.

The script also records the run. With the `studio` extra installed, `simulatte view plant_mini.simtrace` opens
the recording in your browser, which is where the figure above comes from.
[The Studio quickstart](../studio/index.md) describes the viewer.

## What is fixed and what you decide

The plant applies its physical rules itself, whatever your policies answer. Each decision those rules leave open
belongs to a **slot**. A slot has no default: you fill each one with a named policy or an object of your own,
and the plant checks every answer before it applies it.

| Fixed by the plant | Decided by a slot |
|---|---|
| When production of an order starts, and on which line | Which order gets which free staging area, and when (`area_assignment`) |
| One pallet per rack slot; one vehicle in a rack aisle at a time | Which rack slot a pallet goes to (`storage`) |
| How a staging area fills, column by column; one vehicle in a staging row at a time | Which pallet of the rack serves an order (`retrieval`) |
| When a truck arrives, the order in which a dock admits trucks, when a truck leaves | Which vehicle carries which pallet, for fleets A and B (`missions_ab`) and for fleet C (`missions_c`) |
| The network, the travel and service times, the battery | Where an idle vehicle rests (`rest`) and when a vehicle charges (`charging`) |
| The KPIs and the observed window | How vehicles react to a blocked way (`traffic`) and how routes are found (`routing`) |

[Fixed rules](reference/fixed-rules.md) states the left column in full, [Slots and triggers](reference/slots.md)
the right one, and [Reference policies](reference/policies.md) lists the named policies of every slot.

## Where next

| I want to | Page |
|---|---|
| learn the plant step by step, from an empty file | [Tutorial](tutorial.md) |
| write a policy of my own | [Write a decision slot](how-to/write-a-decision-slot.md) |
| choose the number of lines, docks, rack slots and vehicles | [Size a plant](how-to/size-a-plant.md) |
| use orders of my own, or give two runs the same orders | [Use your own demand and demand traces](how-to/demand-and-traces.md) |
| run vehicles with batteries | [Batteries and charging](how-to/batteries-and-charging.md) |
| compare policies over replications | [Run a plant experiment](how-to/run-an-experiment.md) |
| check that a run did not stop working | [Detect a standstill](how-to/detect-a-standstill.md) |
| understand a deadlock and choose a traffic policy | [Traffic and deadlocks in the plant](explanation/traffic.md) |
| look up a field, a rule, a KPI or a failure | the reference pages, from [Configuration](reference/configuration.md) to [Known limits](reference/known-limits.md) |
| read complete scripts | the [examples](examples/index.md), from a first plant to a realistic one |
