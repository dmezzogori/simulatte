# Detect a standstill

This page tells a run in which the plant stopped working from a healthy one, by its KPIs. After it you can
check a run, or the replications of an experiment, before you average them.

You should have done the [tutorial](../tutorial.md).

## Why a check is needed

A run that fails raises a `RunFailure`, and an experiment leaves it out of every mean. A **standstill** is not
a failure: a vehicle waits for another that nothing will move, or the policies give no more missions, and the
run goes on to its end with nothing happening. Its KPIs are those of a plant that stopped, and an experiment
averages them with the good replications.

## Steps

1. **Read three KPIs** of the completed run:

    | KPI | Shows |
    |---|---|
    | `coordinator/traffic_wait_open_max` | the age of the oldest traffic wait still open at the end, in seconds |
    | `fleet-<key>/stuck_waits` | the waits that were reported stuck, for each fleet |
    | `coordinator/time_since_last_mission` | the time since a mission last concluded, in seconds |

2. **Read the last one only while work is pending.** A plant with no order to serve concludes no mission
   either. Work is pending when `orders_incomplete`, `backlog_past_deadline` or `yard_wait_open_count` is above
   0.
3. **Choose a limit**, above the longest pause of a healthy plant with work to do and below the time you would
   call a stop. The program uses 600 s.
4. **Look at a run that the check flags** before you discard it. Record it and open it in
   [Studio](../../studio/index.md): a cycle of waiting vehicles, or a vehicle resting in an aisle, is visible on
   the map.

The program runs the small reference plant, `sr01_config()`, twice. The second run has a rest policy that
leaves each vehicle where its mission ended. Under free flow nothing forbids it, and the vehicle left in the
rack aisle keeps fleet B out of it.

```python { .run }
from simulatte.intralogistics import StayInPlace
from simulatte.intralogistics.plant import (
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)


def stood_still(kpis, limit=600.0):
    """Whether the KPIs of a completed run show a plant that stopped working before the end of the run."""
    stuck = any(value > 0 for name, value in kpis.items() if name.endswith("/stuck_waits"))
    open_wait = kpis["coordinator/traffic_wait_open_max"]
    if (stuck and open_wait > 0) or open_wait >= limit:
        return True  # a vehicle was still waiting for another at the end
    pending = any(
        kpis[f"coordinator/{name}"] > 0
        for name in ("orders_incomplete", "backlog_past_deadline", "yard_wait_open_count")
    )
    return pending and kpis["coordinator/time_since_last_mission"] >= limit  # work to do, and no mission concluded


def run(rest):
    # Free flow: vehicles pass through one another, so nothing forces an idle vehicle off the node it stopped on.
    config = sr01_config().replace("network.congestion", False)
    controller = plant_controller(
        area_assignment="AssignAtRetrievalStart",
        storage="RandomNearestSlot",
        retrieval="FifoPallet",
        missions_ab="OldestRequestNearestVehicle",
        missions_c="ByAssignmentNearestVehicle",
        rest=rest,
        traffic="WaitOnly",
        routing="ShortestDistanceRouter",
    )
    plant = build_plant(
        plant_environment(config), config, controller=controller, demand=builtin_demand(composer=FixedComposer())
    )
    collectors = plant.attach_kpis()
    plant.run()  # no RunFailure: both runs complete
    kpis = dict(collectors.plant.scalars())
    for traffic in collectors.traffic.values():
        kpis.update(traffic.scalars())  # the fleets' stuck_waits
    return kpis


for label, rest in (("NearestParking", "NearestParking"), ("StayInPlace", StayInPlace())):
    kpis = run(rest)
    done, due = kpis["coordinator/orders_due_completed"], kpis["coordinator/orders_due"]
    idle = kpis["coordinator/time_since_last_mission"]
    print(
        f"{label}: {done:.0f} of {due:.0f} orders, {idle:.0f} s since the last mission, "
        f"stood still: {stood_still(kpis)}"
    )
```

```text
NearestParking: 2 of 2 orders, 18 s since the last mission, stood still: False
StayInPlace: 0 of 2 orders, 2843 s since the last mission, stood still: True
```

Both runs complete without a failure. In the second one no order is loaded, and no mission has concluded for
the last 2843 s while orders were waiting: the check flags it.

## In an experiment

An experiment stores only the KPIs listed under `"kpis"`, so list every name the check reads, or leave the list
empty to store them all. Then read the completed replications and apply the check to each:

```python
from simulatte.execution.store import RunStore

with RunStore.open(".simulatte") as store:
    replications = store.replication_kpis("RUN_ID")  # {(configuration, index): {name: value}}, completed only
read_first = sorted(key for key, kpis in replications.items() if stood_still(kpis))
print("read before averaging:", read_first)
```

This excerpt uses `stood_still` of the program above and the id of a run of
[your experiment](run-an-experiment.md). The experiment's tables do not apply such a filter. To leave
replications out, compute the statistics again over the ones you keep, with `summarize` and `paired` of
`simulatte.statistics`.

## What the check cannot see

- A standstill that begins less than the limit before the end of the run.
- A stopped plant whose only unfinished orders have their deadline after the end of the window.
- Whether a wait still open at the end is the one that was reported stuck. A run in which a stuck wait cleared
  and another wait is open at the end is flagged without having stood still.

[Standstill](../reference/kpis.md#standstill) defines the KPIs the check reads, and
[Standstills](../reference/known-limits.md#standstills) lists the known causes and how to avoid each.
