"""The rack: slots by span, side and level along an aisle, each vertical served from one aisle node.

A vertical is the column of slots above one floor location on one side or the other of the aisle: span ``s`` and place
``p`` in the span make vertical ``s * places_per_span + p``. Every slot of a vertical, on both sides and at every level,
is served from the vertical's aisle node, and they share one exclusive service: one vehicle at that node at a time. A
service above the floor has a lift before the vehicle's base time and a descent after it, at the
vertical speeds of the vehicle's type (``AGVType.lift``), with no overlap between the horizontal and the vertical
motion; a type without lift serves level 0 only (rule ``no_lift``).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING, Any, ClassVar, Literal

import simpy

from simulatte._wire import wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.intralogistics.control import register_rules
from simulatte.intralogistics.pallet import Holder, Operation, Phase, Position, Service
from simulatte.layout.auto import outline_box, unit_vector
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind
from simulatte.layout.errors import LayoutError
from simulatte.layout.types import Point

if TYPE_CHECKING:
    from collections.abc import Mapping

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV, AGVType, LiftSpeeds
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.mission import Mission
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.layout.auto import NetworkGeometry
    from simulatte.layout.binding import Outline
    from simulatte.layout.refs import NodeRef, PortRef

__all__ = ["Rack", "RackSide", "RackSlot"]

RackSide = Literal["left", "right"]
"""A side of the aisle, seen along the aisle from its first vertical to its last."""

_SIDES: tuple[RackSide, ...] = ("left", "right")

register_rules(("no_lift",))

_ALIASED = "Rack {name!r}: two of its aisle handles resolve to one node; the aisle nodes must be distinct"


@dataclass(frozen=True)
class RackSlot:
    """The address of a rack slot: its span, its place in the span, its side of the aisle and its level."""

    span: int
    place: int
    side: RackSide
    level: int


def _real(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class Rack(Holder, Entity, kind="rack"):
    """Slots arranged by span, side and level along an aisle; the slots of one vertical are served from its aisle node.

    The slot ``(span, place, side, level)`` is the position of index
    ``((vertical * len(sides)) + sides.index(side)) * len(levels) + level``, with
    ``vertical = span * places_per_span + place``.

    A drop-off at height ``h`` lifts loaded and descends unloaded, a pick-up lifts unloaded and descends loaded, each
    at its speed of ``AGVType.lift``; at height 0 there is neither phase. The services of one vertical are exclusive.

    Its recorded state maps position ids to the pallet, the SKU, the mission reserving the slot, the mission taking
    its pallet and the vehicle serving it (``pallets``, ``skus``, ``reserved``, ``exits``, ``serving``), and holds
    the constants ``capacity``, ``levels``, ``sides``, ``verticals``, ``places_per_span``, ``bay_width``, ``depth``
    and ``aisle_width``.

    Args:
        env: The environment, not yet activated.
        name: The id of the rack.
        aisle: The handle of the aisle node of each vertical, in order along the aisle. Its length is a multiple of
            `places_per_span`.
        levels: The heights of the levels in metres, from 0 up, strictly increasing. One level is allowed.
        sides: The sides of the aisle that have slots: ``"left"``, ``"right"`` or both.
        places_per_span: The number of verticals in a span.
        bay_width: The width of a bay along the aisle, in metres. With `depth` and `aisle_width` it draws the rack's
            outline in the layout: along the aisle from the first to the last vertical widened by half a bay at each
            end, across the aisle and a depth of slots on each side that has them.
        depth: The depth of a slot across the aisle, in metres.
        aisle_width: The width of the aisle, in metres.
        heading: The direction of the aisle in degrees; None for the heading from the first aisle node to the last. A
            rack of one vertical needs it.
        label: Optional display label; defaults to the id.

    Raises:
        RuntimeError: The environment is already activated.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "pallets": FieldSpec("str", collection="map"),
            "skus": FieldSpec("str", collection="map"),
            "reserved": FieldSpec("str", collection="map"),
            "exits": FieldSpec("str", collection="map"),
            "serving": FieldSpec("str", collection="map"),
            "capacity": FieldSpec("int"),
            "levels": FieldSpec("float", collection="list"),
            "sides": FieldSpec("str", collection="list"),
            "verticals": FieldSpec("int"),
            "places_per_span": FieldSpec("int"),
            "bay_width": FieldSpec("float"),
            "depth": FieldSpec("float"),
            "aisle_width": FieldSpec("float"),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        aisle: Sequence[NodeRef | PortRef],
        levels: Sequence[float],
        sides: Sequence[RackSide] = ("left", "right"),
        places_per_span: int = 1,
        bay_width: float = 1.0,
        depth: float = 1.2,
        aisle_width: float = 3.0,
        heading: float | None = None,
        label: str | None = None,
    ) -> None:
        if env.activated:
            raise RuntimeError("Rack: a rack is built before activation")
        handles = tuple(aisle)
        if not handles:
            raise ValueError(f"Rack {name!r}: aisle must name at least one node")
        if len(set(handles)) != len(handles):
            raise ValueError(f"Rack {name!r}: the aisle nodes must be distinct")
        if type(places_per_span) is not int or places_per_span < 1:
            raise ValueError(f"Rack {name!r}: places_per_span must be an int of at least 1, got {places_per_span!r}")
        if len(handles) % places_per_span:
            raise ValueError(
                f"Rack {name!r}: the {len(handles)} aisle nodes are not a multiple of places_per_span {places_per_span}"
            )
        heights = tuple(levels)
        if not heights:
            raise ValueError(f"Rack {name!r}: levels must have at least one height")
        for height in heights:
            if not (_real(height) and height >= 0):
                raise ValueError(f"Rack {name!r}: a level height must be finite and at least 0, got {height!r}")
        if any(lower >= upper for lower, upper in zip(heights, heights[1:])):
            raise ValueError(f"Rack {name!r}: the level heights must be strictly increasing, got {heights!r}")
        chosen = tuple(sides)
        if chosen not in (("left",), ("right",), _SIDES):
            raise ValueError(f"Rack {name!r}: sides must be 'left', 'right' or both in that order, got {chosen!r}")
        for field, value in (("bay_width", bay_width), ("depth", depth), ("aisle_width", aisle_width)):
            if not (_real(value) and value > 0):
                raise ValueError(f"Rack {name!r}: {field} must be finite and positive, got {value!r}")
        if heading is not None and not _real(heading):
            raise ValueError(f"Rack {name!r}: heading must be finite or None, got {heading!r}")
        self.env = env
        self.name = name
        resolved = [node_input(env, handle, component="Rack", parameter="aisle")[0] for handle in handles]
        nodes = tuple(node for node in resolved if node is not None)
        self._aisle: tuple[Node, ...] | None = None
        self._pending_aisle: tuple[NodeRef | PortRef, ...] | None = handles
        if len(nodes) == len(handles):  # the layout is finalized: every handle resolved at once
            if len(set(nodes)) != len(nodes):
                raise LayoutError(_ALIASED.format(name=name))
            self._aisle, self._pending_aisle = nodes, None
        self.levels: tuple[float, ...] = tuple(float(height) for height in heights)
        self.sides: tuple[RackSide, ...] = chosen
        self.verticals = len(handles)
        self.places_per_span = places_per_span
        self.spans = self.verticals // places_per_span
        self.bay_width, self.depth, self.aisle_width = float(bay_width), float(depth), float(aisle_width)
        self.heading = None if heading is None else float(heading)
        self.capacity = self.verticals * len(chosen) * len(self.levels)
        self._serving: dict[str, str] = {}
        env.entities.attach(self, name=name, label=label)
        self._locks = tuple(simpy.Resource(env, capacity=1) for _ in range(self.verticals))
        per_vertical = len(chosen) * len(self.levels)
        self.positions = tuple(
            Position(self, index, lambda vertical=index // per_vertical: self.aisle_node(vertical))
            for index in range(self.capacity)
        )

    # Addresses

    def slot(self, span: int, place: int, side: RackSide, level: int) -> Position:
        """The position of the slot ``(span, place, side, level)``.

        Args:
            span: The index of the span along the aisle.
            place: The index of the place in the span.
            side: ``"left"`` or ``"right"``.
            level: The index of the level, 0 for the floor.

        Returns:
            The position.

        Raises:
            ValueError: The address is outside the rack.
        """
        for field, value, bound in (("span", span, self.spans), ("place", place, self.places_per_span)):
            if type(value) is not int or not 0 <= value < bound:
                raise ValueError(f"Rack {self.id!r}: {field} must be an int in [0, {bound}), got {value!r}")
        if side not in self.sides:
            raise ValueError(f"Rack {self.id!r}: side must be one of {self.sides!r}, got {side!r}")
        if type(level) is not int or not 0 <= level < len(self.levels):
            raise ValueError(f"Rack {self.id!r}: level must be an int in [0, {len(self.levels)}), got {level!r}")
        vertical = span * self.places_per_span + place
        return self.positions[(vertical * len(self.sides) + self.sides.index(side)) * len(self.levels) + level]

    def address(self, position: Position) -> RackSlot:
        """The address of `position`, the inverse of :meth:`slot`.

        Args:
            position: A position of the holder.

        Returns:
            Its span, place, side and level.
        """
        index = self._index(position)
        level = index % len(self.levels)
        side = self.sides[index // len(self.levels) % len(self.sides)]
        span, place = divmod(index // (len(self.levels) * len(self.sides)), self.places_per_span)
        return RackSlot(span, place, side, level)

    def vertical(self, position: Position) -> int:
        """The vertical of `position`.

        Args:
            position: A position of the holder.

        Returns:
            ``span * places_per_span + place``.
        """
        return self._index(position) // (len(self.levels) * len(self.sides))

    def height(self, position: Position) -> float:
        """The height of the level of `position`.

        Args:
            position: A position of the holder.

        Returns:
            The height in metres.
        """
        return self.levels[self._index(position) % len(self.levels)]

    def aisle_node(self, vertical: int) -> Node:
        """The aisle node of `vertical`.

        Args:
            vertical: The index of a vertical.

        Returns:
            A canonical node of the layout's network.

        Raises:
            LayoutNotReady: The layout is not prepared yet.
        """
        if type(vertical) is not int or not 0 <= vertical < self.verticals:
            raise ValueError(f"Rack {self.id!r}: vertical must be an int in [0, {self.verticals}), got {vertical!r}")
        if self._pending_aisle is not None:
            pending(self, "aisle")
        assert self._aisle is not None
        return self._aisle[vertical]

    @property
    def aisle(self) -> tuple[Node, ...]:
        """The aisle node of each vertical, in order; read-only."""
        if self._pending_aisle is not None:
            pending(self, "aisle")
        assert self._aisle is not None
        return self._aisle

    @aisle.setter
    def aisle(self, value: tuple[Node, ...]) -> None:
        readonly("aisle")

    def _index(self, position: Position) -> int:
        if position.holder is not self:
            raise ValueError(f"Rack {self.id!r}: {position.id} is not one of its slots")
        return position.index

    # Services

    def service_nodes(self) -> frozenset[Node]:
        """The nodes at which a vehicle serves the slots.

        Returns:
            The aisle nodes.
        """
        return frozenset(self.aisle)

    def check_reachable(self, position: Position, agv: AGV, operation: Operation) -> str | None:
        """Whether `agv` can serve `position`.

        Args:
            position: A position of the holder.
            agv: The vehicle that serves it.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            ``"no_lift"`` for a slot above the floor and a vehicle whose type cannot lift, else None.
        """
        if self.height(position) > 0 and agv.agv_type.lift is None:
            return "no_lift"
        return None

    def service(self, position: Position, pallet: Pallet, agv: AGV, operation: Operation) -> Service:
        """The phases of a service: a lift before the vehicle's base time and a descent after it.

        Args:
            position: A position of the holder.
            pallet: The pallet picked up or dropped off.
            agv: The vehicle that serves it.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            The service; both phases last ``height / speed``, and there is neither at height 0.
        """
        height = self.height(position)
        if height == 0:
            return Service()
        lift = self._lift(agv.agv_type)
        if operation == "drop_off":
            up, down = lift.up_loaded, lift.down_unloaded
        else:
            up, down = lift.up_unloaded, lift.down_loaded
        return Service(before=Phase("lift", height / up), after=Phase("descent", height / down))

    def service_time(
        self, agv_type: AGVType, position: Position, operation: Operation, *, load_weight: float = 0.0
    ) -> float:
        """The time of the lift and the descent of a service.

        Args:
            agv_type: The type of the vehicle.
            position: A position of the holder.
            operation: ``"pick_up"`` or ``"drop_off"``.
            load_weight: The weight the vehicle carries.

        Returns:
            The time; 0 at height 0.

        Raises:
            ValueError: The slot is above the floor and the type cannot lift.
        """
        height = self.height(position)
        if height == 0:
            return 0.0
        lift = self._lift(agv_type)
        if operation == "drop_off":
            return height / lift.up_loaded + height / lift.down_unloaded
        return height / lift.up_unloaded + height / lift.down_loaded

    def service_lock(self, position: Position) -> simpy.Resource:
        """The lock of the vertical of `position`.

        Args:
            position: A position of the holder.

        Returns:
            The resource one vehicle holds during a service; both sides and every level of the vertical share it.
        """
        return self._locks[self.vertical(position)]

    def _lift(self, agv_type: AGVType) -> LiftSpeeds:
        lift = agv_type.lift
        if lift is None:
            raise ValueError(f"Rack {self.id!r}: AGVType {agv_type.name!r} cannot lift to a level above the floor")
        return lift

    def _begin_service(
        self, position: Position, agv: AGV, mission: Mission, operation: Operation, *, deltas: Deltas = Deltas.EMPTY
    ) -> None:
        """Record `agv` as serving `position` (``serving``), then emit ``service.started`` with that change."""
        self._serving[position.id] = agv.id
        super()._begin_service(
            position, agv, mission, operation, deltas=Deltas.build().put(self.id, "serving", position.id, agv.id).done()
        )

    def _end_service(
        self, position: Position, agv: AGV, mission: Mission, operation: Operation, *, deltas: Deltas = Deltas.EMPTY
    ) -> None:
        """Clear ``serving`` of `position`, then emit ``service.ended`` with that change."""
        del self._serving[position.id]
        super()._end_service(
            position, agv, mission, operation, deltas=Deltas.build().delete(self.id, "serving", position.id).done()
        )

    @property
    def serving(self) -> Mapping[str, str]:
        """The vehicle serving each slot now, by position id; a copy."""
        return dict(self._serving)

    # State

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: for each occupied, reserved or served slot its pallet, SKU, missions and vehicle, and
        the constants of the rack.

        Returns:
            The state, a mapping from field name to value, as events and traces record it.
        """
        pallets: dict[str, str] = {}
        skus: dict[str, str] = {}
        reserved: dict[str, str] = {}
        exits: dict[str, str] = {}
        for position in self.positions:  # none yet while the entity is being attached
            if (pallet := position.pallet) is not None:
                pallets[position.id], skus[position.id] = pallet.id, pallet.sku.id
            if (mission := position.reserved_by) is not None:
                reserved[position.id] = mission.id
            if (mission := position.exit_reserved_by) is not None:
                exits[position.id] = mission.id
        return {
            "pallets": pallets,
            "skus": skus,
            "reserved": reserved,
            "exits": exits,
            "serving": dict(self._serving),
            "capacity": self.capacity,
            "levels": [wire_float(height) for height in self.levels],
            "sides": list(self.sides),
            "verticals": self.verticals,
            "places_per_span": self.places_per_span,
            "bay_width": wire_float(self.bay_width),
            "depth": wire_float(self.depth),
            "aisle_width": wire_float(self.aisle_width),
            "label": self.label,
        }

    def __repr__(self) -> str:
        return f"Rack(name={self.name!r}, verticals={self.verticals}, levels={len(self.levels)}, sides={self.sides!r})"


# The outline


def _heading(rack: Rack, first: Point, last: Point) -> float:
    """The heading in degrees from the first aisle node to the last; ``LayoutError`` naming the rack when they are at
    one point (a rack of one vertical gives its ``heading``)."""
    dx, dy = Fraction(last.x) - Fraction(first.x), Fraction(last.y) - Fraction(first.y)
    if dx == 0 and dy == 0:
        where = "it has one vertical" if rack.verticals == 1 else "its first and last aisle nodes are at one point"
        raise LayoutError(f"Rack {rack.id!r}: {where}, so its heading is not defined; give Rack(heading=...)")
    if dy == 0:
        return 0.0 if dx > 0 else 180.0
    if dx == 0:
        return 90.0 if dy > 0 else 270.0
    return math.degrees(math.atan2(float(dy), float(dx))) % 360


def _outline(rack: Rack, nodes: Mapping[str, tuple[str, ...]], geometry: NetworkGeometry) -> Outline:
    """The rack's box: along the aisle from the least to the greatest projection of its aisle nodes on the heading,
    widened by half a bay at each end; across from the right edge to the left one, a depth of slots beyond half the
    aisle on each side that has slots."""
    ids = nodes["aisle"]
    if len(ids) != rack.verticals:  # the layout lists each bound node once
        raise LayoutError(_ALIASED.format(name=rack.id))
    points = [geometry.positions[node_id] for node_id in ids]
    origin = points[0]
    heading = rack.heading if rack.heading is not None else _heading(rack, origin, points[-1])
    cosine, sine = unit_vector(heading)
    x0, y0 = Fraction(origin.x), Fraction(origin.y)
    projections = [(Fraction(point.x) - x0) * cosine + (Fraction(point.y) - y0) * sine for point in points]
    half_bay = Fraction(rack.bay_width) / 2
    half_aisle = Fraction(rack.aisle_width) / 2
    depth = Fraction(rack.depth)
    along = (float(min(projections) - half_bay), float(max(projections) + half_bay))
    across = (
        float(-(half_aisle + depth) if "right" in rack.sides else -half_aisle),
        float(half_aisle + depth if "left" in rack.sides else half_aisle),
    )
    return outline_box(origin, heading, along, across)


register_kind(ComponentKind("rack", nodes=("aisle",), placement="outlined", outline=_outline))
