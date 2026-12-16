"""Named set-ups of the plant's tests that an experiment's project can bundle beside its model: this module imports only
``simulatte`` and the standard library, never pytest or ``tests``.

:class:`FixedComposer`, the composer of the ``CustomComposer`` records ``fixed`` version ``1`` that the small reference
plant and the load plant carry (``sr01_config()``, ``sr04_config()``), is the package's and is re-exported here for the
models that take it from this module. :data:`SR01_POLICIES` names in the registry the policies the small reference
plant's hand-derived runs are pinned under (with ``AssignAtRelease``), :data:`REFERENCE_SET` the reference set (the same
with ``AssignAtRetrievalStart`` for area assignment) and :func:`named_controller` builds a controller from the reference
set; :class:`AsFirstWorded` is the missions A and B policy without its reservation of an aisle for a request it passed
over. :func:`area_assignment` reads the benchmarks' ``--area-assignment`` text, a name or ``AssignAtRetrievalStart:F``.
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
"""The registry names of the small reference plant's policies, by slot; no charging slot (its battery is inactive)."""


REFERENCE_SET: Mapping[str, str] = MappingProxyType(dict(SR01_POLICIES) | {"area_assignment": "AssignAtRetrievalStart"})
"""The registry names of the reference set, by slot: :data:`SR01_POLICIES` with ``AssignAtRetrievalStart`` for area
assignment. A test that pins a run's values derived by hand or measured under ``AssignAtRelease`` names that policy
explicitly."""


def named_controller(config: PlantConfig, **slots: Any) -> PlantController:
    """``plant_controller(**(REFERENCE_SET | charging | slots))``: the reference set's named policies,
    ``ThresholdThenFull`` as the charging slot when the battery of `config` is active (as ``test_controller`` of
    ``policies.py`` fills it), and each slot of `slots` (a name or an object) in place of the reference set's."""
    charging = {"charging": "ThresholdThenFull"} if config.with_defaults().energy.battery == "active" else {}
    return plant_controller(**(dict(REFERENCE_SET) | charging | slots))


def area_assignment(text: str) -> str | AssignAtRetrievalStart:
    """The area assignment slot that `text` names, for the benchmarks' ``--area-assignment``: a registry name of the
    slot, returned as it is (the registry builds it, ``AssignAtRetrievalStart`` with the reference set's factor), or
    ``AssignAtRetrievalStart:F``, an ``AssignAtRetrievalStart(margin_factor=Decimal(F))``. Any other text, or a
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
    """``OldestRequestNearestVehicle`` without its reservation: the first request that can be served is served, and a
    request passed over for the aisle rule reserves no aisle for itself. Never in the registry; it serves only to
    measure what the reservation costs (the benchmarks' ``--policy no-aisle-reservation``)."""

    def reserve(self, aisles: frozenset[str]) -> frozenset[str]:
        return frozenset()
