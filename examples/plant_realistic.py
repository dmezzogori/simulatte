"""A realistic plant sized from target utilisations: 1,080 rack slots, trucks of 33 pallets, an active battery."""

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
    policy,
    prepare_demand,
    size,
)

HOURS = 4  # the hours observed after the warm-up of 5 h; HOURS = 24 is a full day
SEED = 1

# The sizer computes every count that is not given from target utilisations. The targets 0.7, 0.6 and 0.45 for fleets
# A, B and C and 0.5 for the docks give 6, 8 and 8 vehicles and 6 docks with the sizer's own rack of seven aisles; each
# is set one step of 0.05 lower, for room above the demand. The rack is given nine aisles (below).
FLEET_TARGETS = {"A": 0.65, "B": 0.55, "C": 0.40}
DOCK_TARGET = 0.45

# Vehicles of 1 m/s; fleets A and B lift and lower at 0.5 m/s, fleet C works on the floor.
motion = dict(v_loaded=1, v_unloaded=1, acceleration=0.5, deceleration=0.5, t_pickup_base=4, t_dropoff_base=4)
lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)

config = PlantConfig(
    # 40 SKUs; a truck of 33 pallets about every 10 minutes, due 4 to 5 hours after its order, with an hour to load.
    demand=DemandConfig(
        sku_count=40,
        Q=33,
        composition=Profiles.automatic(),
        order_interarrival_time=Dist.exponential(600),
        order_lead_time=Dist.uniform(4 * 3600, 5 * 3600),
        arrival_deviation=Dist.constant(0),
        loading_time_allowance=3600,
    ),
    # A pallet every 30 s on a line. k is given: production starts 4 h before the appointment, so that the pallets wait
    # in the rack, and the sizer sizes the rack for the stock k holds. Left to the sizer, k is 29 min and the rack 180
    # slots in three aisles, which carry every storage and retrieval (a nominal utilisation of 1.75).
    production=ProductionConfig(pallet_production_time=30, k=4 * 3600),
    # The docks and the vehicles are counted by the sizer against the targets above, the lines against its default.
    docks=DockConfig(dock_utilization=DOCK_TARGET),
    # Nine aisles: an aspect ratio of 4 and a search radius of 0 make the sizer choose 4 x 9 modules (1,080 slots)
    # rather than 5 x 7 (1,050). The named policies keep one active mission per rack aisle; with seven aisles at a
    # nominal 0.97, 10 % more orders left the lines waiting for pick-ups and trucks late on two of four seeds.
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
    run=RunConfig(warm_up=5 * 3600, observation_duration=HOURS * 3600, seed=SEED),
)

# The profiles of the demand, then the sizer: it computes what is not given, the counts and the rack.
config = prepare_demand(config).config
report = size(
    DemandSummary.from_config(config, pallet_shares=demand_shares(config)), Targets.from_config(config), config
)
for warning in report.warnings:
    print(f"sizer, {warning.rule}: {warning.path} = {warning.value}")
config = report.config

# The reference policies by name; the retrieval starts 900 s before the estimate (margin) and fleets charge by need.
controller = plant_controller(
    area_assignment=policy("area_assignment", "AssignAtRetrievalStart", margin=900),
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
print(f"late share {kpis['late_share']:.3f}, mean lateness {kpis['lateness_mean']:.0f} s")
print(f"yard wait {kpis['yard_wait_mean']:.0f} s on average over {kpis['yard_wait_count']:.0f} trucks")
print(f"rack occupancy {kpis['rack_occupancy_mean']:.0f} pallets on average, {kpis['rack_occupancy_max']:.0f} at most")
for key, fleet in collectors.fleets.items():
    own = {name.split("/")[1]: value for name, value in fleet.scalars().items()}
    print(f"fleet {key}: utilisation {own['utilization']:.2f}, {own['charges']:.0f} charges")
