"""The plant warehouse model: configuration, sizing, geometry, network and builder
(specs/2026-12-02-plant-warehouse-model.md).

Nothing outside this package imports it: ``import simulatte`` and ``import simulatte.intralogistics`` leave it unloaded.
"""

from __future__ import annotations

from simulatte.intralogistics.plant.geometry import (
    AisleGeometry,
    AreaGeometry,
    Box,
    PlantGeometry,
    plant_geometry,
)
from simulatte.intralogistics.plant.network import NodeRole, PlantNetwork, plant_network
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
    "AisleGeometry",
    "AreaGeometry",
    "Box",
    "Candidate",
    "ConfigError",
    "DemandSummary",
    "Iteration",
    "NodeRole",
    "PlantGeometry",
    "PlantNetwork",
    "Problem",
    "Severity",
    "SizingReport",
    "Targets",
    "plant_geometry",
    "plant_network",
    "size",
    "validate",
]
