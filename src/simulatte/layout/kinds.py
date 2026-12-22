"""The automatic placement rule of each component kind that is placed at its node (layered-v2, layered-v3).

This is a static table, not a registry: a bundle reader must know the rules without importing the component modules.
A component module registers with `simulatte.layout.binding.register_kind` how its kind is bound, and, for a kind this
table calls ``"outlined"``, how its outline is computed.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .binding import Placement

PLACEMENTS: Mapping[str, Placement] = MappingProxyType(
    {
        "buffer": "beside",
        "parking_area": "centred",
        "charging_station": "centred",
        "stand": "beside",
        "production_line": "beside",
        "rack": "outlined",
        "staging_area": "outlined",
        "dock": "outlined",
    }
)
"""A buffer, a stand and a production line are placed beside their first node, a parking area and a charging station
are centred on it, and a rack, a staging area and a dock take the four corners of their own outline."""

KINDS_1_2: frozenset[str] = frozenset({"stand", "rack", "staging_area", "dock", "production_line"})
"""The warehouse kinds. A bundle with a target of one of them is schema 1.2 and names its placement ``layered-v3``;
a ``truck`` is never placed and does not make a bundle 1.2."""
