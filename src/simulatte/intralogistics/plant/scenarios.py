"""The reference configurations of companion §16, SR-01 to SR-04, and the composer of their fixed demand (W98).

Each function returns a new :class:`~simulatte.intralogistics.plant.config.PlantConfig` with every count given by hand,
the values of §16 and nothing else: the scenarios are test data, not defaults and not a real plant, and their numbers
are the oracles of the plant's tests, which import them from here. A configuration chooses no policy: SR-01's policies
(§16.1) and SR-02's charging policy (§16.2) are named when the plant is built, as for any other configuration.

SR-01 to SR-04 draw their orders with a custom composer, the record ``fixed`` version ``1``, whose composer is
:class:`FixedComposer`: build them with ``builtin_demand(composer=FixedComposer())``.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from simulatte.intralogistics.plant.config import (
    CustomComposer,
    DemandConfig,
    Dist,
    DockConfig,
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

__all__ = ["FixedComposer", "sr01_config", "sr02_config", "sr03a_config", "sr03b_config", "sr04_config"]


class FixedComposer:
    """A custom composer (companion D-60) that returns its record's ``parameters["composition"]``, a list of
    ``[SKU, quantity]`` lists, for every order, and draws nothing: the composer of SR-01 to SR-04, whose record
    :meth:`record` writes."""

    identity = "fixed"
    version = "1"

    @staticmethod
    def record(*pairs: tuple[str, int]) -> CustomComposer:
        """The record of a composition that is always `pairs`, each ``(SKU, quantity)``, in this order:
        ``FixedComposer.record(("S1", 4), ("S2", 2))`` is SR-01's."""
        return CustomComposer(
            identity=FixedComposer.identity,
            version=FixedComposer.version,
            parameters={"composition": [[sku, q] for sku, q in pairs]},
        )

    def compose(
        self,
        *,
        skus: tuple[str, ...],
        Q: int,
        sequence: int,
        issue: float,
        parameters: Mapping[str, Any],
        rng: random.Random,
    ) -> Sequence[Any]:
        return parameters["composition"]


def _vehicle(*, vertical: bool) -> VehicleConfig:
    """§16.1 "Vehicles, all fleets" and "Vertical, fleets A and B"."""
    lift = (
        {}
        if not vertical
        else dict.fromkeys(
            ("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), Decimal("0.5")
        )
    )
    return VehicleConfig(
        v_loaded=Decimal(1),
        v_unloaded=Decimal(1),
        acceleration=Decimal("0.5"),
        deceleration=Decimal("0.5"),
        t_pickup_base=Decimal(4),
        t_dropoff_base=Decimal(4),
        vehicle_length=Decimal(0),
        min_gap=Decimal(0),
        **lift,
    )


def sr01_config() -> PlantConfig:
    """§16.1, SR-01: the functional scenario, every count given. One line, a longitudinal warehouse of 2 x 1 modules
    of 2 levels (24 slots), one dock with two staging areas, one vehicle in each fleet, no battery, and an order of
    [(S1, 4), (S2, 2)] every 600 s for an hour (seed 20261129). Its policies, named by §16.1, are not part of it."""
    return PlantConfig(
        demand=DemandConfig(
            skus=(SkuRecord("S1"), SkuRecord("S2")),
            sku_count=2,
            Q=6,
            composition=FixedComposer.record(("S1", 4), ("S2", 2)),
            order_interarrival_time=Dist.constant(600),
            order_lead_time=Dist.constant(1200),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=Decimal(600),
        ),
        production=ProductionConfig(
            pallet_production_time=Decimal(5),
            N_lines=1,
            line_utilization=Decimal(1),
            k=Decimal(1200),
            safety_factor_k=Decimal(1),
        ),
        docks=DockConfig(
            N_docks=1, staging_areas_by_dock=2, g_s=Decimal("0.8"), g_d=Decimal("0.8"), dock_utilization=Decimal(1)
        ),
        warehouse=WarehouseConfig(
            warehouse_layout="longitudinal",
            rack_span_positions=3,
            n_levels=2,
            pallet_side_1=Decimal("0.8"),
            pallet_side_2=Decimal("1.2"),
            pallet_height=Decimal("1.5"),
            pallet_front=Decimal("0.8"),
            upright_thickness=Decimal("0.1"),
            beam_height=Decimal("0.1"),
            inter_pallet_clearance=Decimal("0.1"),
            side_clearance=Decimal("0.1"),
            top_clearance=Decimal("0.1"),
            rear_clearance=Decimal("0.1"),
            aisle_clear_width=Decimal(3),
            n_cross_aisles=0,
            l_cross_aisles=Decimal(6),
            N_x=2,
            N_y=1,
            aspect_ratio=Decimal("0.5"),
            target_occupancy=Decimal("0.8"),
            search_radius=0,
        ),
        network=NetworkConfig(
            d_1=Decimal(5),
            d_2=Decimal(5),
            d_3=Decimal(5),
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
            fleet_utilization=dict.fromkeys(("A", "B", "C"), Decimal(1)),
            fleet_availability=dict.fromkeys(("A", "B", "C"), Decimal(1)),
            management_AB="separate",
            management_C="shared",
        ),
        energy=EnergyConfig(battery="inactive"),
        run=RunConfig(warm_up=Decimal(0), observation_duration=Decimal(3600), replication_count=1, seed=20261129),
    )


def sr02_config() -> PlantConfig:
    """§16.2, SR-02: SR-01 with the battery active (``E_max`` 1 kWh, 0.0001 kWh/m, 0.001 kWh/s, an initial charge of
    0.20). The charging policy, ``ThresholdThenFull(threshold=0.20)`` in §16.2, is not part of the configuration."""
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
    area each, two vehicles per fleet and shared management of A and B; everything else is SR-01's."""
    return sr01_config().with_overrides(_SR03A)


def sr03b_config() -> PlantConfig:
    """§16.3, SR-03B: SR-03A with nine docks (SR-03B-S; the companion does not run it)."""
    return sr03a_config().replace("docks.N_docks", 9)


def sr04_config() -> PlantConfig:
    """§16.4, SR-04: the load scenario, SR-01 with orders of [(S1, 22), (S2, 11)] about every hour, a warehouse of
    10 x 4 modules of 4 levels, two lines, two docks and two vehicles per fleet, a warm-up of a week and an observation
    of 30 days; the run holds three replications from seed 20261129."""
    return sr01_config().with_overrides(
        {
            "demand.Q": 33,
            "demand.composition": FixedComposer.record(("S1", 22), ("S2", 11)),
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
