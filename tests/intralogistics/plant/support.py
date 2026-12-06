"""Test support of the plant package: the reference configurations of companion §16 and, in later tasks, the helpers
their tests share. Scenario values live here and in the tests, never in the package's sources.

Every configuration holds all its counts by hand; the mission policies and the charging policy named by the companion
are not part of a configuration.
"""

from __future__ import annotations

from simulatte.intralogistics.plant.config import (
    CustomComposer,
    DemandConfig,
    DockConfig,
    Dist,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    ProductionConfig,
    RunConfig,
    SkuRecord,
    VehicleConfig,
    WarehouseConfig,
)


def _vehicle(*, vertical: bool) -> VehicleConfig:
    """§16.1 "Vehicles, all fleets" and "Vertical, fleets A and B"."""
    lift = (
        {}
        if not vertical
        else dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    )
    return VehicleConfig(
        v_loaded=1,
        v_unloaded=1,
        acceleration=0.5,
        deceleration=0.5,
        t_pickup_base=4,
        t_dropoff_base=4,
        vehicle_length=0,
        min_gap=0,
        **lift,
    )


def fixed_composer(*pairs: tuple[str, int]) -> CustomComposer:
    """The custom composer that always returns the given (SKU, quantity) pairs."""
    return CustomComposer(identity="fixed", version="1", parameters={"composition": [[sku, q] for sku, q in pairs]})


def sr01_config() -> PlantConfig:
    """§16.1, SR-01: the functional scenario, every count given."""
    return PlantConfig(
        demand=DemandConfig(
            skus=(SkuRecord("S1"), SkuRecord("S2")),
            sku_count=2,
            Q=6,
            composition=fixed_composer(("S1", 4), ("S2", 2)),
            order_interarrival_time=Dist.constant(600),
            order_lead_time=Dist.constant(1200),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=600,
        ),
        production=ProductionConfig(pallet_production_time=5, N_lines=1, line_utilization=1, k=1200, safety_factor_k=1),
        docks=DockConfig(N_docks=1, staging_areas_by_dock=2, g_s=0.8, g_d=0.8, dock_utilization=1),
        warehouse=WarehouseConfig(
            warehouse_layout="longitudinal",
            rack_span_positions=3,
            n_levels=2,
            pallet_side_1=0.8,
            pallet_side_2=1.2,
            pallet_height=1.5,
            pallet_front=0.8,
            upright_thickness=0.1,
            beam_height=0.1,
            inter_pallet_clearance=0.1,
            side_clearance=0.1,
            top_clearance=0.1,
            rear_clearance=0.1,
            aisle_clear_width=3,
            n_cross_aisles=0,
            l_cross_aisles=6,
            N_x=2,
            N_y=1,
            aspect_ratio=0.5,
            target_occupancy=0.8,
            search_radius=0,
        ),
        network=NetworkConfig(
            d_1=5,
            d_2=5,
            d_3=5,
            interface_movements="orthogonal",
            node_capacity=1,
            congestion=True,
            parking_capacity={"A": 1, "B": 1, "C": 1},
        ),
        fleets=FleetsConfig(
            A=_vehicle(vertical=True),
            B=_vehicle(vertical=True),
            C=_vehicle(vertical=False),
            N_A=1,
            N_B=1,
            N_C=1,
            fleet_utilization={"A": 1, "B": 1, "C": 1},
            fleet_availability={"A": 1, "B": 1, "C": 1},
            management_AB="separate",
            management_C="shared",
        ),
        energy=EnergyConfig(battery="inactive"),
        run=RunConfig(warm_up=0, observation_duration=3600, replication_count=1, seed=20261129),
    )


def sr01_sizing_base() -> PlantConfig:
    """§16.1 "Worked sizing": SR-01 with every count the sizer computes left out and ``k`` = 1200 s given, the
    nominal parameters of the "Nominal parameters" row (utilisations and availabilities 1, ``target_occupancy`` 0.8,
    ``aspect_ratio`` 0.5, ``search_radius`` 0) in place."""
    return sr01_config().with_overrides(
        {
            "production.N_lines": None,
            "docks.N_docks": None,
            "warehouse.N_x": None,
            "warehouse.N_y": None,
            "fleets.N_A": None,
            "fleets.N_B": None,
            "fleets.N_C": None,
            "network.parking_capacity.A": None,
            "network.parking_capacity.B": None,
            "network.parking_capacity.C": None,
        }
    )


def sr01_cycling_base() -> PlantConfig:
    """SR-01's sizing base with ``Q`` 12, ``n_levels`` 4, ``k`` omitted and every count computed: the iteration of
    ``k`` (S-32) visits 86400, 1702, 926, 1062 and comes back to 926 (the plan's Review Focus 3)."""
    return sr01_sizing_base().with_overrides({"demand.Q": 12, "warehouse.n_levels": 4, "production.k": None})


def sr02_config() -> PlantConfig:
    """§16.2, SR-02: SR-01 with the battery active (the charging policy is not part of the configuration)."""
    return sr01_config().with_overrides(
        {
            "energy.battery": "active",
            "energy.E_max": 1,
            "energy.consumption_by_meter": 0.0001,
            "energy.charging_rate": 0.001,
            "energy.initial_charge": 0.20,
        }
    )


_SR03A = {
    "warehouse.warehouse_layout": "transverse",
    "warehouse.N_x": 2,
    "warehouse.N_y": 2,
    "warehouse.n_cross_aisles": 1,
    "production.N_lines": 3,
    "docks.N_docks": 2,
    "docks.staging_areas_by_dock": 1,
    "fleets.N_A": 2,
    "fleets.N_B": 2,
    "fleets.N_C": 2,
    "fleets.management_AB": "shared",
    "fleets.management_C": "shared",
    "network.parking_capacity.A": 2,
    "network.parking_capacity.B": 2,
    "network.parking_capacity.C": 2,
}


def sr03a_config() -> PlantConfig:
    """§16.3, SR-03A: a transverse warehouse of 2 x 2 modules with one cross aisle, three lines, two docks of one
    area each, two vehicles per fleet and shared management of A and B."""
    return sr01_config().with_overrides(_SR03A)


def sr03b_config() -> PlantConfig:
    """§16.3, SR-03B: SR-03A with nine docks."""
    return sr03a_config().replace("docks.N_docks", 9)


def sr04_config() -> PlantConfig:
    """§16.4, SR-04: the load scenario; the run holds three replications from seed 20261129."""
    return sr01_config().with_overrides(
        {
            "demand.Q": 33,
            "demand.composition": fixed_composer(("S1", 22), ("S2", 11)),
            "demand.order_interarrival_time": Dist.exponential(3600),
            "demand.order_lead_time": Dist.uniform(172800, 345600),
            "demand.loading_time_allowance": 7200,
            "production.k": 7200,
            "production.N_lines": 2,
            "docks.N_docks": 2,
            "warehouse.N_x": 10,
            "warehouse.N_y": 4,
            "warehouse.n_levels": 4,
            "fleets.N_A": 2,
            "fleets.N_B": 2,
            "fleets.N_C": 2,
            "network.parking_capacity.A": 2,
            "network.parking_capacity.B": 2,
            "network.parking_capacity.C": 2,
            "run.warm_up": 604800,
            "run.observation_duration": 2592000,
            "run.replication_count": 3,
        }
    )
