# Example: a realistic plant

This script sizes and runs a plant of a realistic size: 1,080 rack slots, four production lines, six docks and
22 vehicles with batteries, serving a truck of 33 pallets about every twelve minutes. Read it as the model of a
full study: a demand, targets, the sizer, named policies, and the KPIs of punctuality.
[Size a plant](../how-to/size-a-plant.md) and [Batteries and charging](../how-to/batteries-and-charging.md)
explain its two main parts on a small plant.

**File:** [`examples/plant_realistic.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_realistic.py)

## What it shows

- **A demand in its short form.** 40 SKUs with `Profiles.automatic()`, prepared by `prepare_demand`.
- **A plant sized from targets.** The script gives the demand, the target utilisations, the production lead
  time `k` and the shape of the rack. `size` counts the lines, the docks and the vehicles and sizes the rack.
- **A rack that holds stock.** `k` is five hours, so production starts well before the truck is due, and
  `AssignAtRetrievalStart` keeps the pallets in the rack until their retrieval must start.
- **The policies for a large fleet.** `StandardTrafficPolicy` for traffic and `EnergyAware` for charging.
  [Traffic and deadlocks in the plant](../explanation/traffic.md#choosing-a-traffic-policy) says why.

## Run it

```bash
python examples/plant_realistic.py
```

It takes about half a minute and prints:

```text
sizer: no warning
1080 rack slots, 4 lines, 6 docks, vehicles {'A': 6, 'B': 8, 'C': 8}
t = 39600 s; 18 orders due, 18 completed
late share 0.000, mean lateness 0 s
yard wait 56 s on average over 19 trucks
rack occupancy 566 pallets on average, 671 at most
fleet A: utilisation 0.57, 3 charges
fleet B: utilisation 0.54, 3 charges
fleet C: utilisation 0.45, 0 charges
```

The run observes four hours after a warm-up of seven. An order issued at the start is due six to seven hours
later, so the window opens once the first deadlines have passed. Set `HOURS = 24` to observe a day.

A KPI that is a mean over nothing is absent: the late share when no order due was completed, for instance. The
script tests for it and says so. The figures that depend on the orders can differ on another platform; the
first two lines do not.

## How it is sized

- **The targets.** 0.65, 0.55 and 0.40 for fleets A, B and C and 0.45 for the docks leave room above the
  demand. The lines' target is 0.85: with the default of 1 the sizer counts three lines and warns.
- **Nine rack aisles.** The named missions policies keep one mission in a rack aisle at a time, so the aisles
  limit storage and retrieval. `aspect_ratio=4` gives nine aisles where the default gives seven, and brings
  their nominal utilisation from 0.80 to 0.66.
- **`k` given, not computed.** Left to the sizer, `k` is about half an hour and the rack has 120 slots in two
  aisles. A `k` of five hours makes the sizer size the rack for the stock that five hours of production hold.
  `k` cannot exceed the shortest lead time of an order, which is why the lead time is five to six hours.

Over ten seeds of a day each, no order was late, and `AssignAtRetrievalStart` kept about 180 more pallets in
the rack than `AssignAtRelease` with a shorter wait of the trucks in the yard.
`benchmarks/plant_realistic_seeds.py` and `benchmarks/plant_realistic_compare.py` repeat the measurement.

## The script

```python
"""A realistic plant sized from target utilisations: 1,080 rack slots, 22 vehicles, trucks of 33 pallets."""

from simulatte.intralogistics.plant import (
    DemandConfig,
    DemandSummary,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    ProductionConfig,
    Profiles,
    RunConfig,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    demand_shares,
    plant_controller,
    plant_environment,
    prepare_demand,
    size,
)

HOURS = 4  # the hours observed after the warm-up of 7 h; HOURS = 24 is a full day
SEED = 1

# How the plant is sized. The demand is given (below), and the sizer computes every count that is not given from
# target utilisations: 0.65, 0.55 and 0.40 for fleets A, B and C and 0.45 for the docks, each one step of 0.05 below
# 0.7, 0.6, 0.45 and 0.5, so that the plant has room above its demand. Those are the nominal utilisations of the counts
# once chosen by hand for this plant at an order every 600 s (6, 8 and 8 vehicles and 6 docks: 0.663, 0.591, 0.428 and
# 0.451), each rounded up to the next multiple of 0.05; the sizer gives those counts for them. The lines' target is
# 0.85, the threshold of the sizer's warning: with the default of 1 the sizer counts 3 lines at a nominal 0.94.
FLEET_TARGETS = {"A": 0.65, "B": 0.55, "C": 0.40}
DOCK_TARGET = 0.45
LINE_TARGET = 0.85

# Vehicles of 1 m/s; fleets A and B lift and lower at 0.5 m/s, fleet C works on the floor.
motion = dict(v_loaded=1, v_unloaded=1, acceleration=0.5, deceleration=0.5, t_pickup_base=4, t_dropoff_base=4)
lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)

config = PlantConfig(
    # 40 SKUs; a truck of 33 pallets about every 12 minutes, due 5 to 6 hours after its order, with an hour to load.
    demand=DemandConfig(
        sku_count=40,
        Q=33,
        composition=Profiles.automatic(),
        order_interarrival_time=Dist.exponential(720),
        order_lead_time=Dist.uniform(5 * 3600, 6 * 3600),
        arrival_deviation=Dist.constant(0),
        loading_time_allowance=3600,
    ),
    # A pallet every 30 s on a line. k is given: production starts 5 h before the appointment, so that the pallets wait
    # in the rack, and the sizer sizes the rack for the stock k holds, about 1,000 slots; k may not exceed the least
    # lead time. Left to the sizer, k is 28 min and the rack 120 slots in two aisles, which carry every storage
    # and retrieval (a nominal utilisation of 2.06).
    production=ProductionConfig(pallet_production_time=30, k=5 * 3600, line_utilization=LINE_TARGET),
    # The lines, the docks and the vehicles are counted by the sizer against the targets above.
    docks=DockConfig(dock_utilization=DOCK_TARGET),
    # Nine aisles: an aspect ratio of 4 and a search radius of 0 make the sizer choose 4 x 9 modules (1,080 slots)
    # rather than 5 x 7 (1,050). The named policies keep one active mission per rack aisle, so the aisles' nominal
    # utilisation is kept well below 1: 0.66 with nine aisles, 0.80 with seven.
    warehouse=WarehouseConfig(
        warehouse_layout="longitudinal", rack_span_positions=3, n_levels=5, aspect_ratio=4, search_radius=0
    ),
    network=NetworkConfig(),
    fleets=FleetsConfig(
        A=VehicleConfig(**motion, **lift),
        B=VehicleConfig(**motion, **lift),
        C=VehicleConfig(**motion),
        fleet_utilization=FLEET_TARGETS,
        management_AB="separate",
        management_C="shared",
    ),
    # 1 kWh at 0.0001 kWh per metre is 10 km of travel; a charge from empty takes 1,000 s.
    energy=EnergyConfig(battery="active", E_max=1, consumption_by_meter=0.0001, charging_rate=0.001),
    # A warm-up of 7 h: an order's appointment is 5 to 6 h after it and its truck then has an hour to load, so an order
    # issued at the start is due 6 to 7 h later; the window opens at 7 h, once every deadline of those orders has
    # passed, rather than at 6 h, among them.
    run=RunConfig(warm_up=7 * 3600, observation_duration=HOURS * 3600, seed=SEED),
)

# The profiles of the demand, then the sizer: it computes what is not given, the counts and the rack.
config = prepare_demand(config).config
report = size(
    DemandSummary.from_config(config, pallet_shares=demand_shares(config)), Targets.from_config(config), config
)
if not report.warnings:
    print("sizer: no warning")
for warning in report.warnings:  # each warning in full: its path, value, text and rule
    print(f"sizer, {warning}")
config = report.config

# Policies by registry name: the reference set's for area assignment, storage, retrieval, the missions, rest and
# routing; StandardTrafficPolicy and EnergyAware where the reference set names WaitOnly and no charging, for 22
# vehicles with an active battery. An order's retrieval starts 2 x T_B(q) before its appointment, two estimates of it,
# in an area of the dock with the least committed work; the fleets charge by need.
controller = plant_controller(
    area_assignment="AssignAtRetrievalStart",
    storage="RandomNearestSlot",
    retrieval="FifoPallet",
    missions_ab="OldestRequestNearestVehicle",
    missions_c="ByAssignmentNearestVehicle",
    rest="NearestParking",
    charging="EnergyAware",
    traffic="StandardTrafficPolicy",
    routing="ShortestDistanceRouter",
)
env = plant_environment(config)
plant = build_plant(env, config, controller=controller, demand=builtin_demand())
collectors = plant.attach_kpis()
plant.run()

vehicles = {key: len(fleet.vehicles) for key, fleet in plant.fleets.items()}
print(f"{plant.geometry.capacity} rack slots, {len(plant.lines)} lines, {len(plant.docks)} docks, vehicles {vehicles}")
kpis = {name.split("/")[1]: value for name, value in collectors.plant.scalars().items()}
print(f"t = {env.now:.0f} s; {kpis['orders_due']:.0f} orders due, {kpis['orders_due_completed']:.0f} completed")
if kpis.get("late_share") is None:  # absent when no order due in the window was completed
    print("late share: no order due in the window was completed")
else:
    print(f"late share {kpis['late_share']:.3f}, mean lateness {kpis['lateness_mean']:.0f} s")
if kpis.get("yard_wait_mean") is None:  # absent when no truck left the yard in the window
    print("yard wait: no truck left the yard in the window")
else:
    print(f"yard wait {kpis['yard_wait_mean']:.0f} s on average over {kpis['yard_wait_count']:.0f} trucks")
print(f"rack occupancy {kpis['rack_occupancy_mean']:.0f} pallets on average, {kpis['rack_occupancy_max']:.0f} at most")
for key, fleet in collectors.fleets.items():
    own = {name.split("/")[1]: value for name, value in fleet.scalars().items()}
    print(f"fleet {key}: utilisation {own['utilization']:.2f}, {own['charges']:.0f} charges")
```

This block has no Run button: its run would take several minutes in the browser.

## Record it for Studio

The script records nothing. To record the run, replace its four lines from `env = plant_environment(config)`
to `plant.run()` with the block below, an excerpt with three lines added:

```python
from simulatte import TraceRecorder

env = plant_environment(config)
TraceRecorder(env, "plant_realistic.simtrace", level="full")  # before the build, to record the whole run
plant = build_plant(env, config, controller=controller, demand=builtin_demand())
collectors = plant.attach_kpis()
plant.run()
env.close()  # the trace file is complete only after this
```

Then `simulatte view plant_realistic.simtrace` opens it, with the `studio` extra. The file is about 28 MB.
