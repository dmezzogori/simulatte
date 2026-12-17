# Size a plant

This page computes the number of production lines, docks, rack modules and vehicles of a plant from its demand,
with the sizer, and runs the plant it gives. After it you can size a plant for a demand of your own.

You should know the plant's configuration by its paths, as the [tutorial](../tutorial.md) uses them.
[Reading and changing values](../reference/configuration.md#reading-and-changing-values) lists the calls.

## Steps

1. **Start from a configuration without its counts.** The sizer computes each count that is `None` and keeps
   each one that is given. The counts are `production.N_lines`, `docks.N_docks`, the rack modules
   `warehouse.N_x` and `warehouse.N_y`, and the vehicles `fleets.N_A`, `fleets.N_B` and `fleets.N_C`. A parking
   capacity left empty follows its fleet's count.
2. **Set the targets.** The sizer chooses the smallest count whose nominal utilisation stays at or under a
   target: `production.line_utilization`, `docks.dock_utilization`, `fleets.fleet_utilization` for each fleet
   and `warehouse.target_occupancy` for the rack. A lower target gives more room.
3. **Call `size(demand, targets, base)`.** `DemandSummary.from_config(base)` and `Targets.from_config(base)`
   read the demand and the targets from the configuration.
4. **Read the report.** `report.errors` says why no plant could be sized, and `report.warnings` names each
   nominal utilisation of 0.85 or more. `report.config` is the sized configuration, in which each computed
   count has the origin `computed`, and `report.utilizations` gives the nominal utilisation of each resource.
5. **Build and run `report.config`.**

The program sizes the small reference plant, `sr01_config()`, for three times its demand:

```python { .run }
from simulatte.intralogistics.plant import (
    DemandSummary,
    Dist,
    FixedComposer,
    Targets,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    size,
    sr01_config,
)

COUNTS = (
    "production.N_lines",
    "docks.N_docks",
    "warehouse.N_x",
    "warehouse.N_y",
    "fleets.N_A",
    "fleets.N_B",
    "fleets.N_C",
)

# The small reference plant with three times its demand. The counts are removed, for the sizer to compute.
base = sr01_config().with_overrides(
    {
        "demand.order_interarrival_time": Dist.constant(200),  # an order every 200 s, not 600 s
        "fleets.fleet_utilization": {"A": 0.7, "B": 0.7, "C": 0.7},  # the targets
        "docks.dock_utilization": 0.7,
        "warehouse.aspect_ratio": 8,  # a rack block of several short aisles
        **dict.fromkeys(COUNTS, None),
        **{f"network.parking_capacity.{fleet}": None for fleet in "ABC"},  # they follow the vehicle counts
    }
)
report = size(DemandSummary.from_config(base), Targets.from_config(base), base)
for problem in (*report.errors, *report.warnings):
    print(f"{problem.severity}: {problem.path} = {problem.value}")
if not report.ok:
    raise SystemExit("the sizer found errors")

config = report.config
for path in COUNTS:
    print(f"{path}: {config.get(path)} ({config.origin(path)})")
print("nominal utilisation:", ", ".join(f"{name} {float(value):.2f}" for name, value in report.utilizations.items()))

# The sized configuration is complete: build it and run it.
controller = plant_controller(
    area_assignment="AssignAtRetrievalStart",
    storage="RandomNearestSlot",
    retrieval="FifoPallet",
    missions_ab="OldestRequestNearestVehicle",
    missions_c="ByAssignmentNearestVehicle",
    rest="NearestParking",
    traffic="StandardTrafficPolicy",
    routing="ShortestDistanceRouter",
)
plant = build_plant(
    plant_environment(config), config, controller=controller, demand=builtin_demand(composer=FixedComposer())
)
collectors = plant.attach_kpis()
plant.run()
kpis = collectors.plant.scalars()
print(f"{kpis['coordinator/orders_due_completed']:.0f} of {kpis['coordinator/orders_due']:.0f} orders completed")
print(f"late share {kpis['coordinator/late_share']:.2f}")
for key in "ABC":
    print(f"fleet {key}: measured occupancy {kpis[f'coordinator/{key}:operational_occupancy']:.2f}")
```

```text
production.N_lines: 1 (computed)
docks.N_docks: 3 (computed)
warehouse.N_x: 1 (computed)
warehouse.N_y: 4 (computed)
fleets.N_A: 2 (computed)
fleets.N_B: 3 (computed)
fleets.N_C: 3 (computed)
nominal utilisation: lines 0.69, A 0.59, B 0.53, C 0.57, docks 0.49, staging 1.25, staging_from_retrieval 0.33, aisles 0.51
8 of 8 orders completed
late share 0.00
fleet A: measured occupancy 0.57
fleet B: measured occupancy 0.41
fleet C: measured occupancy 0.48
```

The sizer asks for three docks, a rack of four aisles and eight vehicles, where the small reference plant has
one dock, one aisle and three vehicles. With three vehicles in a fleet the program names `StandardTrafficPolicy`
for traffic: [Choosing a traffic policy](../explanation/traffic.md#choosing-a-traffic-policy) says why.

## Read the nominal figures as estimates

The sizer's formulas are nominal: they use mean distances and mean times, and no queue. Compare them with a
run. The last three lines print `coordinator/<fleet>:operational_occupancy`, the share of the fleet's time spent
on missions, the measure nearest to what the sizer estimates. In this run it is 0.57, 0.41 and 0.48 for fleets
A, B and C, against nominal figures of 0.59, 0.53 and 0.57. A fleet's own `utilization` is higher, because it
also counts the trips to the parking area. Size first, then run, and lower a target where the run is too
tight.

Two figures of the report need a note:

- **`aisles`** is the nominal load of the rack aisles under one mission per aisle, which the named missions
  policies keep. Remove `warehouse.aspect_ratio` from the program and the sizer gives a rack of one long aisle,
  with a warning: `warning: utilizations.aisles = 2.0405`. A larger aspect ratio gives more, shorter aisles.
- **`staging`** counts a staging area as held from the release of its order, and can exceed 1 without a
  warning. `staging_from_retrieval` counts it from the start of retrieval, which is what the named policy
  `AssignAtRetrievalStart` does.

[Sizing](../reference/sizing.md#formulas) states every formula, and its
[warnings](../reference/sizing.md#warnings) the conditions of each.

## A demand drawn from profiles

When the orders are drawn from SKU profiles, the sizer needs the pallet share of each SKU. Prepare the demand
first and pass the shares:

```python
config = prepare_demand(config).config
report = size(
    DemandSummary.from_config(config, pallet_shares=demand_shares(config)), Targets.from_config(config), config
)
```

This is an excerpt of `examples/plant_realistic.py`, which [A realistic plant](../examples/plant-realistic.md)
shows whole.
