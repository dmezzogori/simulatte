"""The plant warehouse model: configuration, sizing, geometry, network, the builder and the demand intake
(specs/2026-12-02-plant-warehouse-model.md).

Nothing outside this package imports it: ``import simulatte`` and ``import simulatte.intralogistics`` leave it unloaded.
"""

from __future__ import annotations

from simulatte.intralogistics.plant.builder import (
    SLOT_NAMES,
    Plant,
    Preflight,
    PreflightError,
    build_plant,
    plant_environment,
    preflight,
)
from simulatte.intralogistics.plant.control import (
    AreaAssignment,
    MissionsAB,
    MissionsC,
    PlantController,
    PlantTrigger,
    Retrieval,
    Storage,
)
from simulatte.intralogistics.plant.coordinator import PlantCoordinator
from simulatte.intralogistics.plant.demand import (
    DemandContext,
    DemandError,
    DemandFactory,
    DemandGenerator,
    Order,
    check_order,
)
from simulatte.intralogistics.plant.events import OrderIssued
from simulatte.intralogistics.plant.geometry import (
    AisleGeometry,
    AreaGeometry,
    Box,
    PlantGeometry,
    plant_geometry,
)
from simulatte.intralogistics.plant.network import NodeRole, PlantNetwork, plant_network
from simulatte.intralogistics.plant.orders import ShippingOrder
from simulatte.intralogistics.plant.sizing import (
    Candidate,
    DemandSummary,
    Iteration,
    SizingReport,
    Targets,
    size,
)
from simulatte.intralogistics.plant.validation import ConfigError, Problem, Severity, validate

__all__ = [
    "SLOT_NAMES",
    "AisleGeometry",
    "AreaAssignment",
    "AreaGeometry",
    "Box",
    "Candidate",
    "ConfigError",
    "DemandContext",
    "DemandError",
    "DemandFactory",
    "DemandGenerator",
    "DemandSummary",
    "Iteration",
    "MissionsAB",
    "MissionsC",
    "NodeRole",
    "Order",
    "OrderIssued",
    "Plant",
    "PlantController",
    "PlantCoordinator",
    "PlantGeometry",
    "PlantNetwork",
    "PlantTrigger",
    "Preflight",
    "PreflightError",
    "Problem",
    "Retrieval",
    "Severity",
    "ShippingOrder",
    "SizingReport",
    "Storage",
    "Targets",
    "build_plant",
    "check_order",
    "plant_environment",
    "plant_geometry",
    "plant_network",
    "preflight",
    "size",
    "validate",
]
