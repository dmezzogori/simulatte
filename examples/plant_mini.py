"""A mini warehouse: SR-01's plant, a drawn demand, named policies, three hours, recorded for Studio."""

from simulatte import TraceRecorder
from simulatte.intralogistics.plant import (
    Dist,
    Profiles,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    prepare_demand,
    sr01_config,
)

# SR-01: one line, 24 rack slots, one dock, one vehicle per fleet. The demand is drawn instead of fixed: twelve SKUs in
# four automatic profiles, an order of 6 pallets about every 15 minutes, due 20 minutes after it is issued.
config = sr01_config().with_overrides(
    {
        "demand.skus": None,
        "demand.sku_count": 12,
        "demand.composition": Profiles.automatic(),
        "demand.order_interarrival_time": Dist.exponential(900),
        "run.observation_duration": 3 * 3600,
    }
)
config = prepare_demand(config).config  # construct and calibrate the profiles once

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
plant = build_plant(env, config, controller=controller, demand=builtin_demand())
collectors = plant.attach_kpis()
plant.run()
env.close()  # the trace file is complete only after this; open it with `simulatte view plant_mini.simtrace`

kpis = collectors.plant.scalars()
print(f"t = {env.now:.0f} s; {len(plant.orders())} orders issued, {kpis['coordinator/orders_completed']:.0f} completed")
print(f"late share {kpis['coordinator/late_share']}, mean lateness {kpis['coordinator/lateness_mean']} s")
for key, fleet in collectors.fleets.items():
    print(f"fleet {key}: utilisation {fleet.scalars()[f'fleet-{key}/utilization']:.2f}")
