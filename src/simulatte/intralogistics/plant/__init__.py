"""The plant warehouse model: configuration, sizing, geometry and builder (specs/2026-12-02-plant-warehouse-model.md).

Nothing outside this package imports it: ``import simulatte`` and ``import simulatte.intralogistics`` leave it unloaded.
"""

from __future__ import annotations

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
    "Candidate",
    "ConfigError",
    "DemandSummary",
    "Iteration",
    "Problem",
    "Severity",
    "SizingReport",
    "Targets",
    "size",
    "validate",
]
