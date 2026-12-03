"""The automatic placement rule of each component kind that is placed at its node (layered-v2).

This is a static table, not a registry: a bundle reader must know the rules without importing the component modules.
A component module registers its kind with `simulatte.layout.binding.register_kind`, whose `placement` must agree with
this table.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .binding import Placement

PLACEMENTS: Mapping[str, Placement] = MappingProxyType(
    {"warehouse": "beside", "buffer": "beside", "parking_area": "centred", "charging_station": "centred"}
)
"""A warehouse and a buffer are placed beside their first node, a parking area and a charging station are centred on
it."""
