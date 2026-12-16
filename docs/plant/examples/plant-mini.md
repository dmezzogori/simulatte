# Example: a plant in one short script

A whole plant run in one short script: the small reference plant, `sr01_config()`, with a named policy in every
slot, run for three simulated hours and recorded for Studio. Read it to see the smallest complete program, or
copy it as the start of your own. The [overview](../index.md#a-first-plant) explains the plant it builds.

**File:** [`examples/plant_mini.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_mini.py)

## What it shows

- **A reference configuration with two values changed.** `with_overrides` sets an order every 900 s and a run
  of three hours.
- **Policies by name.** `plant_controller` fills the eight slots this plant needs.
- **The plant's KPIs.** `attach_kpis()` before the run, then the orders completed, the late share and the
  utilisation of each fleet.
- **A recording.** A `TraceRecorder` on the environment before `build_plant`, and `env.close()` after the run,
  write `plant_mini.simtrace`.

## Run it

```bash
python examples/plant_mini.py
simulatte view plant_mini.simtrace
```

The second command needs the `studio` extra and opens the recording in your browser.

```text
t = 10800 s; 11 orders issued, 10 completed
orders_due_completed 9 of 9 due in the window, orders_completed 10
late share 0.0, mean lateness 0.0 s
fleet A: utilisation 0.17
fleet B: utilisation 0.37
fleet C: utilisation 0.24
```

Ten of the eleven orders are complete after three hours; the eleventh was issued 900 s before the end.
`orders_due_completed` counts the completed orders whose deadline falls in the observed window, and
`orders_completed` every order completed in it.

## The script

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

This block has no Run button, because Python in the browser cannot write the recording.
