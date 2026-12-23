"""Simulatte: discrete-event simulation for production planning and control and intralogistics.

The package exports the stable entry points. Component classes (``Server``, ``ShopFloor``, ``Fleet`` and so on)
stay importable from their modules.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from simulatte.layout import Layout
    from simulatte.runner import Runner

from simulatte.environment import Environment
from simulatte.events import DomainEvent, Event, ObserverEvent
from simulatte.failures import RunFailure, fail
from simulatte.kpi import KPI, Collector
from simulatte.model import Description, Length, Range, get_model_spec, model
from simulatte.provenance import Provenance
from simulatte.stopping import FinitePopulation, Horizon, Population
from simulatte.trace import Trace, TraceRecorder

__all__ = [
    "KPI",
    "Collector",
    "Description",
    "DomainEvent",
    "Environment",
    "Event",
    "FinitePopulation",
    "Horizon",
    "Layout",
    "Length",
    "ObserverEvent",
    "Population",
    "Provenance",
    "Range",
    "RunFailure",
    "Runner",
    "Trace",
    "TraceRecorder",
    "fail",
    "get_model_spec",
    "model",
]


def __getattr__(name: str) -> Any:
    if name == "Layout":
        from simulatte.layout import Layout

        globals()[name] = Layout
        return Layout
    if name == "Runner":
        from simulatte.runner import Runner

        globals()[name] = Runner
        return Runner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
