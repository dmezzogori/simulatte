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
    AREA_ASSIGNMENT_TRIGGERS,
    BARRIER_SLOTS,
    CHARGING_TRIGGERS,
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    PERMITTED,
    PLANT_RULE_IDS,
    PLANT_RULES,
    REST_TRIGGERS,
    AreaAssignment,
    AssignArea,
    MissionsAB,
    MissionsC,
    PlantController,
    PlantDecision,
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
from simulatte.intralogistics.plant.events import (
    BatchAssigned,
    BatchCompleted,
    ColumnOpened,
    CommitmentMade,
    CommitmentReleased,
    OrderAssigned,
    OrderIssued,
    OrderReleased,
    ProductionFinished,
    ProductionStarted,
)
from simulatte.intralogistics.plant.geometry import (
    AisleGeometry,
    AreaGeometry,
    Box,
    PlantGeometry,
    plant_geometry,
)
from simulatte.intralogistics.plant.network import NodeRole, PlantNetwork, plant_network
from simulatte.intralogistics.plant.orders import ShippingOrder
from simulatte.intralogistics.plant.production import Batch, BatchState, LineState, ProductionLine
from simulatte.intralogistics.plant.rules import MissionType, PlantRules, mission_type
from simulatte.intralogistics.plant.sizing import (
    Candidate,
    DemandSummary,
    Iteration,
    SizingReport,
    Targets,
    size,
)
from simulatte.intralogistics.plant.validation import ConfigError, Problem, Severity, validate
from simulatte.intralogistics.plant.view import PlantView

__all__ = [
    "AREA_ASSIGNMENT_TRIGGERS",
    "BARRIER_SLOTS",
    "CHARGING_TRIGGERS",
    "MISSIONS_AB_TRIGGERS",
    "MISSIONS_C_TRIGGERS",
    "PERMITTED",
    "PLANT_RULES",
    "PLANT_RULE_IDS",
    "REST_TRIGGERS",
    "SLOT_NAMES",
    "AisleGeometry",
    "AreaAssignment",
    "AreaGeometry",
    "AssignArea",
    "Batch",
    "BatchAssigned",
    "BatchCompleted",
    "BatchState",
    "Box",
    "Candidate",
    "ColumnOpened",
    "CommitmentMade",
    "CommitmentReleased",
    "ConfigError",
    "DemandContext",
    "DemandError",
    "DemandFactory",
    "DemandGenerator",
    "DemandSummary",
    "Iteration",
    "LineState",
    "MissionType",
    "MissionsAB",
    "MissionsC",
    "NodeRole",
    "Order",
    "OrderAssigned",
    "OrderIssued",
    "OrderReleased",
    "Plant",
    "PlantController",
    "PlantCoordinator",
    "PlantDecision",
    "PlantGeometry",
    "PlantNetwork",
    "PlantRules",
    "PlantTrigger",
    "PlantView",
    "Preflight",
    "PreflightError",
    "Problem",
    "ProductionFinished",
    "ProductionLine",
    "ProductionStarted",
    "Retrieval",
    "Severity",
    "ShippingOrder",
    "SizingReport",
    "Storage",
    "Targets",
    "build_plant",
    "check_order",
    "mission_type",
    "plant_environment",
    "plant_geometry",
    "plant_network",
    "preflight",
    "size",
    "validate",
]
