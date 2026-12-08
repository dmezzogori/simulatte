"""Named set-ups of the plant's tests that an experiment's project can bundle beside its model: this module imports only
``simulatte`` and the standard library, never pytest or ``tests`` (plan 4, Tasks 54 and 56).

:class:`FixedComposer` is the composer of the ``CustomComposer`` records ``fixed`` version ``1`` that SR-01 and SR-04
carry (``sr01_config()``, ``sr04_config()``). :data:`SR01_POLICIES` names SR-01's policies in the registry and
:func:`named_controller` builds a controller from them; :class:`AsFirstWorded` is the missions A and B policy with W88's
reservation off.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any

from simulatte.intralogistics.plant import OldestRequestNearestVehicle, PlantConfig, PlantController, plant_controller

__all__ = ["SR01_POLICIES", "AsFirstWorded", "FixedComposer", "named_controller"]


class FixedComposer:
    """A custom composer (companion D-60) that returns its record's ``parameters["composition"]``, a list of
    ``[SKU, quantity]`` lists, for every order, and draws nothing."""

    identity = "fixed"
    version = "1"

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


def named_controller(config: PlantConfig, **slots: Any) -> PlantController:
    """``plant_controller(**(SR01_POLICIES | charging | slots))``: SR-01's named policies, ``ThresholdThenFull`` as the
    charging slot when the battery of `config` is active (as plan 3b's ``test_controller`` fills it), and each slot of
    `slots` (a name or an object) in place of SR-01's."""
    charging = {"charging": "ThresholdThenFull"} if config.with_defaults().energy.battery == "active" else {}
    return plant_controller(**(dict(SR01_POLICIES) | charging | slots))


class AsFirstWorded(OldestRequestNearestVehicle):
    """``OldestRequestNearestVehicle`` with the order of service as P4-D18 first worded it: the first request that can
    be served is served, and a request passed over for the aisle rule reserves nothing (W88's reservation off). Never in
    the registry; it serves the measurements of W88's cost only."""

    def reserve(self, aisles: frozenset[str]) -> frozenset[str]:
        return frozenset()
