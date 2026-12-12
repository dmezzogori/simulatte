"""Named set-ups of the plant's tests that an experiment's project can bundle beside its model: this module imports only
``simulatte`` and the standard library, never pytest or ``tests`` (plan 4, Tasks 54 and 56).

:class:`FixedComposer`, the composer of the ``CustomComposer`` records ``fixed`` version ``1`` that SR-01 and SR-04
carry (``sr01_config()``, ``sr04_config()``), is the package's (W98) and is re-exported here for the models that take it
from this module. :data:`SR01_POLICIES` names SR-01's policies in the registry (§16.1, with ``AssignAtRelease``),
:data:`REFERENCE_SET` the reference set (the same with W96's ``AssignAtRetrievalStart`` for area assignment) and
:func:`named_controller` builds a controller from the reference set; :class:`AsFirstWorded` is the missions A and B
policy with W88's reservation off. :func:`area_assignment` reads the benchmarks' ``--area-assignment`` text, a name or
``AssignAtRetrievalStart:F`` (W103).
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from typing import Any

from simulatte.intralogistics.plant import (
    REFERENCE_POLICIES,
    AssignAtRetrievalStart,
    FixedComposer,
    OldestRequestNearestVehicle,
    PlantConfig,
    PlantController,
    plant_controller,
)

__all__ = [
    "REFERENCE_SET",
    "SR01_POLICIES",
    "AsFirstWorded",
    "FixedComposer",
    "area_assignment",
    "area_assignment_text",
    "named_controller",
]


SR01_POLICIES: Mapping[str, str] = MappingProxyType(
    {
        "area_assignment": "AssignAtRelease",
        "storage": "RandomNearestSlot",
        "retrieval": "FifoPallet",
        "missions_ab": "OldestRequestNearestVehicle",
        "missions_c": "ByAssignmentNearestVehicle",
        "rest": "NearestParking",
        "traffic": "WaitOnly",
        "routing": "ShortestDistanceRouter",
    }
)
"""The registry names of SR-01's policies (§16.1), by slot; no charging slot (SR-01's battery is inactive)."""


REFERENCE_SET: Mapping[str, str] = MappingProxyType(dict(SR01_POLICIES) | {"area_assignment": "AssignAtRetrievalStart"})
"""The registry names of the reference set, by slot: SR-01's with ``AssignAtRetrievalStart`` for area assignment (W96).
A test that pins a run's values derived by hand or measured under ``AssignAtRelease`` names that policy explicitly."""


def named_controller(config: PlantConfig, **slots: Any) -> PlantController:
    """``plant_controller(**(REFERENCE_SET | charging | slots))``: the reference set's named policies,
    ``ThresholdThenFull`` as the charging slot when the battery of `config` is active (as plan 3b's ``test_controller``
    fills it), and each slot of `slots` (a name or an object) in place of the reference set's."""
    charging = {"charging": "ThresholdThenFull"} if config.with_defaults().energy.battery == "active" else {}
    return plant_controller(**(dict(REFERENCE_SET) | charging | slots))


def area_assignment(text: str) -> str | AssignAtRetrievalStart:
    """The area assignment slot that `text` names, for the benchmarks' ``--area-assignment``: a registry name of the
    slot, returned as it is (the registry builds it, ``AssignAtRetrievalStart`` with the reference set's factor), or
    ``AssignAtRetrievalStart:F``, an ``AssignAtRetrievalStart(margin_factor=Decimal(F))`` (W103). Any other text, or a
    factor the policy refuses, raises ``ValueError``."""
    name, colon, factor = text.partition(":")
    if name not in REFERENCE_POLICIES["area_assignment"]:
        raise ValueError(f"not an area assignment policy of the registry: {name!r}")
    if not colon:
        return name
    if name != "AssignAtRetrievalStart":
        raise ValueError(f"only AssignAtRetrievalStart takes a factor, not {name!r}")
    try:
        value = Decimal(factor)
    except InvalidOperation:
        raise ValueError(f"not a decimal factor: {factor!r}") from None
    return AssignAtRetrievalStart(margin_factor=value)


def area_assignment_text(text: str) -> str:
    """`text` once :func:`area_assignment` has accepted it: the type of the benchmarks' ``--area-assignment`` options,
    which keep the text (a worker process builds the policy)."""
    area_assignment(text)
    return text


class AsFirstWorded(OldestRequestNearestVehicle):
    """``OldestRequestNearestVehicle`` with the order of service as P4-D18 first worded it: the first request that can
    be served is served, and a request passed over for the aisle rule reserves nothing (W88's reservation off). Never in
    the registry; it serves the measurements of W88's cost only."""

    def reserve(self, aisles: frozenset[str]) -> frozenset[str]:
        return frozenset()
