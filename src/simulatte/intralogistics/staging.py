"""The staging area: a grid of positions, one node per position, each row a lane.

A vehicle enters a row from one of its two ends, travels along it to its position, serves it and leaves by the end it
entered: it drops off entering from the area's ``drop_off`` side and picks up entering from its ``pick_up`` side. A
position holding or awaiting a pallet cannot be crossed, so the area refuses a mission whose path inside its row would
cross one (``lane_blocked``), and a drop-off on the path of a mission already confirmed in the same row
(``lane_conflict``). The traffic side of a lane is the network's: each row is covered by a zone of capacity 1 with
hold-back over its nodes, which the area checks once the layout is prepared (:mod:`simulatte.intralogistics.lanes`).
The area keeps no order logic.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction
from typing import TYPE_CHECKING, Any, ClassVar

from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.intralogistics.control import register_rules
from simulatte.intralogistics.lanes import SIDES, Lane, Side, resolve_lanes
from simulatte.intralogistics.pallet import Holder, Operation, Position, PositionState
from simulatte.layout.auto import outline_box, unit_vector
from simulatte.layout.binding import ComponentKind, node_input, pending, register_kind
from simulatte.layout.errors import LayoutError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.graph import Node
    from simulatte.layout.auto import NetworkGeometry
    from simulatte.layout.binding import Outline
    from simulatte.layout.refs import NodeRef, PortRef
    from simulatte.layout.types import Point

__all__ = ["StagingArea"]

register_rules(("lane_blocked", "lane_conflict"))

_ALIASED = "StagingArea {name!r}: two of its node handles resolve to one node; the nodes of an area must be distinct"


def _real(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _pair(name: str, field: str, value: Any, *, positive: bool) -> tuple[float, float]:
    """`value` as two finite numbers, positive or at least 0; ``ValueError`` naming `field` otherwise."""
    bound = "finite and positive" if positive else "finite and at least 0"
    try:
        first, second = value
    except (TypeError, ValueError):
        raise ValueError(f"StagingArea {name!r}: {field} must be two numbers {bound}, got {value!r}") from None
    for number in (first, second):
        if not (_real(number) and (number > 0 if positive else number >= 0)):
            raise ValueError(f"StagingArea {name!r}: {field} must be two numbers {bound}, got {value!r}")
    return float(first), float(second)


class StagingArea(Holder, Entity, kind="staging_area"):
    """A grid of positions, one node per position, each row a lane.

    A vehicle enters a row from one side to drop off and from one side to pick up. The services take the vehicle's
    base time only and are not exclusive. The positions' nodes, the access nodes and the junctions are service nodes.

    Each row must be a lane of the network. The area checks it when the environment activates, or at once when it is
    built after the layout is prepared, and raises ``LayoutError`` naming the row and the fault.

    Its recorded state maps position ids to the pallet, the SKU, the mission reserving the position and the mission
    taking its pallet (``pallets``, ``skus``, ``reserved``, ``exits``), and holds the constants ``capacity``,
    ``rows``, ``columns``, ``drop_off`` and ``pick_up``.

    Args:
        env: The environment, not yet activated.
        name: The id of the area.
        rows: ``rows[r][c]`` is the handle of the node of the position at row ``r``, column ``c``, which is the position
            of index ``r * columns + c``. Every row has the same number of columns, at least one, and every handle is
            distinct.
        access: ``access[r]`` is the pair (start, end) of the handles of the access nodes of row ``r``; the start is at
            column 0.
        drop_off: The side a vehicle enters from to drop off, ``"start"`` or ``"end"``.
        pick_up: The side a vehicle enters from to pick up; it differs from `drop_off`.
        pitch: The distance between positions along the rows and across them, in metres. With `margin` and `heading` it
            draws the area's outline in the layout only.
        margin: The margin around the positions along the rows and across them, in metres.
        heading: The direction of the rows in degrees; None for the heading from position (0, 0) to position (0, columns
            - 1).
        label: Optional display label; defaults to the id.

    Raises:
        RuntimeError: The environment is already activated.
        LayoutError: The layout is prepared and a row is not a lane of the network.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "pallets": FieldSpec("str", collection="map"),
            "skus": FieldSpec("str", collection="map"),
            "reserved": FieldSpec("str", collection="map"),
            "exits": FieldSpec("str", collection="map"),
            "capacity": FieldSpec("int"),
            "rows": FieldSpec("int"),
            "columns": FieldSpec("int"),
            "drop_off": FieldSpec("str"),
            "pick_up": FieldSpec("str"),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        rows: Sequence[Sequence[NodeRef | PortRef]],
        access: Sequence[tuple[NodeRef | PortRef, NodeRef | PortRef]],
        drop_off: Side = "start",
        pick_up: Side = "end",
        pitch: tuple[float, float] = (1.2, 0.8),
        margin: tuple[float, float] = (0.2, 0.0),
        heading: float | None = None,
        label: str | None = None,
    ) -> None:
        if env.activated:
            raise RuntimeError("StagingArea: a staging area is built before activation")
        grid = tuple(tuple(row) for row in rows)
        if not grid:
            raise ValueError(f"StagingArea {name!r}: rows must have at least one row")
        columns = len(grid[0])
        if columns == 0 or any(len(row) != columns for row in grid):
            raise ValueError(f"StagingArea {name!r}: every row must have the same number of columns, at least one")
        pairs = tuple(tuple(pair) for pair in access)
        if len(pairs) != len(grid) or any(len(pair) != 2 for pair in pairs):
            raise ValueError(f"StagingArea {name!r}: access must give one (start, end) pair of nodes per row")
        positions = tuple(handle for row in grid for handle in row)
        accesses = tuple(handle for pair in pairs for handle in pair)
        if len(set(positions + accesses)) != len(positions) + len(accesses):
            raise ValueError(f"StagingArea {name!r}: the node handles must be distinct")
        for field, side in (("drop_off", drop_off), ("pick_up", pick_up)):
            if side not in SIDES:
                raise ValueError(f"StagingArea {name!r}: {field} must be 'start' or 'end', got {side!r}")
        if drop_off == pick_up:
            raise ValueError(
                f"StagingArea {name!r}: drop_off and pick_up must be different sides, both are {pick_up!r}"
            )
        self.pitch = _pair(name, "pitch", pitch, positive=True)
        self.margin = _pair(name, "margin", margin, positive=False)
        if heading is not None and not _real(heading):
            raise ValueError(f"StagingArea {name!r}: heading must be finite or None, got {heading!r}")
        self.env = env
        self.name = name
        resolved = [node_input(env, handle, component="StagingArea", parameter="rows")[0] for handle in positions]
        resolved += [node_input(env, handle, component="StagingArea", parameter="access")[0] for handle in accesses]
        self.rows = len(grid)
        self.columns = columns
        self.capacity = self.rows * columns
        self.drop_off: Side = drop_off
        self.pick_up: Side = pick_up
        self.heading = None if heading is None else float(heading)
        self._positions: tuple[Node, ...] | None = None
        self._access: tuple[Node, ...] | None = None
        self._pending_positions: tuple[NodeRef | PortRef, ...] | None = positions
        self._pending_access: tuple[NodeRef | PortRef, ...] | None = accesses
        self._lanes: tuple[Lane, ...] | None = None
        nodes = tuple(node for node in resolved if node is not None)
        if len(nodes) == len(resolved):  # the layout is finalized: every handle resolved at once
            if len(set(nodes)) != len(nodes):
                raise LayoutError(_ALIASED.format(name=name))
            self._positions, self._access = nodes[: len(positions)], nodes[len(positions) :]
            self._pending_positions = self._pending_access = None
            self.lanes()  # the checks, before anything is attached
        env.entities.attach(self, name=name, label=label)
        self.positions = tuple(
            Position(self, index, lambda index=index: self._node(index)) for index in range(self.capacity)
        )
        env.on_activate(self.lanes)

    # Addresses

    def position(self, row: int, column: int) -> Position:
        """The position at `row`, `column`.

        Args:
            row: The index of the row.
            column: The index of the column.

        Returns:
            The position.

        Raises:
            ValueError: The address is outside the area.
        """
        for field, value, bound in (("row", row, self.rows), ("column", column, self.columns)):
            if type(value) is not int or not 0 <= value < bound:
                raise ValueError(f"StagingArea {self.id!r}: {field} must be an int in [0, {bound}), got {value!r}")
        return self.positions[row * self.columns + column]

    def address(self, position: Position) -> tuple[int, int]:
        """The address of `position`, the inverse of :meth:`position`.

        Args:
            position: A position of the holder.

        Returns:
            Its (row, column).
        """
        if position.holder is not self:
            raise ValueError(f"StagingArea {self.id!r}: {position.id} is not one of its positions")
        row, column = divmod(position.index, self.columns)
        return row, column

    def side(self, operation: Operation) -> Side:
        """The side a vehicle enters from for `operation`.

        Args:
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            :attr:`drop_off` or :attr:`pick_up`.
        """
        if operation == "drop_off":
            return self.drop_off
        if operation == "pick_up":
            return self.pick_up
        raise ValueError(f"StagingArea {self.id!r}: operation must be 'pick_up' or 'drop_off', got {operation!r}")

    def _node(self, index: int) -> Node:
        if self._pending_positions is not None:
            pending(self, "positions")
        assert self._positions is not None
        return self._positions[index]

    # Lanes

    def lanes(self) -> tuple[Lane, ...]:
        """The lanes of the area, resolved and checked on first use after the layout is prepared.

        Returns:
            The lanes, in row order.

        Raises:
            LayoutNotReady: The layout is not prepared yet.
            LayoutError: A row is not a lane; the error names the row and the fault.
        """
        lanes = self._lanes
        if lanes is None:
            for field in ("positions", "access"):
                if getattr(self, "_pending_" + field) is not None:
                    pending(self, field)
            positions, access = self._positions, self._access
            assert positions is not None and access is not None
            network = self.env.layout.prepare().network
            columns = self.columns
            lanes = self._lanes = resolve_lanes(
                self,
                [positions[row * columns : (row + 1) * columns] for row in range(self.rows)],
                [(access[2 * row], access[2 * row + 1]) for row in range(self.rows)],
                network.graph,
                network.zones,
                others=self._other_rows(),
            )
        return lanes

    def _other_rows(self) -> dict[Node, str]:
        """The nodes of the rows of the environment's other live staging areas whose nodes are resolved, each with its
        row (``"StagingArea 'B', row 0"``); an area resolved later checks this one in turn."""
        found: dict[Node, str] = {}
        for entity in self.env.entities.live():
            positions = access = None
            if entity is not self and isinstance(entity, StagingArea):
                positions, access = entity._positions, entity._access
            if positions is None or access is None:
                continue
            assert isinstance(entity, StagingArea)
            for index, node in enumerate(positions):
                found[node] = f"StagingArea {entity.name!r}, row {index // entity.columns}"
            for index, node in enumerate(access):
                found[node] = f"StagingArea {entity.name!r}, row {index // 2}"
        return found

    def lane(self, row: int) -> Lane:
        """The lane of `row`.

        Args:
            row: The index of the row.

        Returns:
            The lane.
        """
        if type(row) is not int or not 0 <= row < self.rows:
            raise ValueError(f"StagingArea {self.id!r}: row must be an int in [0, {self.rows}), got {row!r}")
        return self.lanes()[row]

    def path(self, position: Position, side: Side) -> tuple[Node, ...]:
        """The way into a row up to `position`.

        Args:
            position: A position of the area.
            side: ``"start"`` or ``"end"``.

        Returns:
            The nodes from the access node of `side` of the position's row up to the position's node, both included.
        """
        row, _ = self.address(position)
        return self.lane(row).path(position.node, side)

    def reachable(self, position: Position, side: Side) -> bool:
        """Whether the way to `position` from `side` is clear.

        Args:
            position: A position of the area.
            side: ``"start"`` or ``"end"``.

        Returns:
            True when no other position on :meth:`path` from that side is occupied or reserved.
        """
        row, column = self.address(position)
        if side not in SIDES:
            raise ValueError(f"StagingArea {self.id!r}: side must be 'start' or 'end', got {side!r}")
        before = range(column) if side == "start" else range(column + 1, self.columns)
        first = row * self.columns
        return all(self.positions[first + other].state is PositionState.FREE for other in before)

    # Holder

    def service_nodes(self) -> frozenset[Node]:
        """The nodes on which no vehicle may rest.

        Returns:
            The positions' nodes, the access nodes and the junctions of every row.
        """
        nodes: set[Node] = set()
        for lane in self.lanes():
            nodes.update(lane.nodes)
            nodes.update(lane.junctions)
        return frozenset(nodes)

    def approach(self, position: Position, operation: Operation) -> tuple[Node, ...]:
        """The path into the row from the side of `operation`.

        Args:
            position: A position of the area.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            ``path(position, side(operation))``.
        """
        return self.path(position, self.side(operation))

    def check_reachable(self, position: Position, agv: AGV, operation: Operation) -> str | None:
        """Whether `agv` can serve `position` now.

        Args:
            position: A position of the holder.
            agv: The vehicle that serves it.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            ``"lane_blocked"`` when `position` is not :meth:`reachable` from the side of `operation`. Else, for a
            drop-off, ``"lane_conflict"`` when `position` lies on the in-row path of a mission that holds a reservation
            or an exit reservation on another position of the same row. Else None.
        """
        side = self.side(operation)
        if not self.reachable(position, side):
            return "lane_blocked"
        if operation == "drop_off":
            row, column = self.address(position)
            first = row * self.columns
            for other in range(self.columns):
                held = self.positions[first + other]
                if other == column:
                    continue
                if held.reserved_by is not None:
                    entered = self.drop_off
                elif held.exit_reserved_by is not None:
                    entered = self.pick_up
                else:
                    continue
                on_its_path = column < other if entered == "start" else column > other
                if on_its_path:
                    return "lane_conflict"
        return None

    # State

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: for each occupied or reserved position its pallet, SKU and missions, and the constants
        of the area.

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
            "capacity": self.capacity,
            "rows": self.rows,
            "columns": self.columns,
            "drop_off": self.drop_off,
            "pick_up": self.pick_up,
            "label": self.label,
        }

    def __repr__(self) -> str:
        return f"StagingArea(name={self.name!r}, rows={self.rows}, columns={self.columns})"


# The outline


def _heading(area: StagingArea, first: Point, last: Point) -> float:
    """The heading in degrees from position (0, 0) to position (0, columns - 1); ``LayoutError`` naming the area when
    they are at one point (an area of one column gives its ``heading``)."""
    dx, dy = Fraction(last.x) - Fraction(first.x), Fraction(last.y) - Fraction(first.y)
    if dx == 0 and dy == 0:
        where = "it has one column" if area.columns == 1 else "its positions (0, 0) and (0, last) are at one point"
        raise LayoutError(
            f"StagingArea {area.id!r}: {where}, so its heading is not defined; give StagingArea(heading=...)"
        )
    if dy == 0:
        return 0.0 if dx > 0 else 180.0
    if dx == 0:
        return 90.0 if dy > 0 else 270.0
    return math.degrees(math.atan2(float(dy), float(dx))) % 360


def _outline(area: StagingArea, nodes: Mapping[str, tuple[str, ...]], geometry: NetworkGeometry) -> Outline:
    """The area's box at position (0, 0): along and across from the least to the greatest projection and offset of the
    position nodes, widened by ``pitch / 2 + margin`` on each axis."""
    positions, access = nodes["positions"], nodes["access"]
    if len(positions) != area.capacity or len(access) != 2 * area.rows or set(positions) & set(access):
        raise LayoutError(_ALIASED.format(name=area.id))  # the layout lists each bound node of a field once
    points = [geometry.positions[node_id] for node_id in positions]
    origin = points[0]
    heading = area.heading if area.heading is not None else _heading(area, origin, points[area.columns - 1])
    cosine, sine = unit_vector(heading)
    x0, y0 = Fraction(origin.x), Fraction(origin.y)
    offsets = [(Fraction(point.x) - x0, Fraction(point.y) - y0) for point in points]
    along = [dx * cosine + dy * sine for dx, dy in offsets]
    across = [dy * cosine - dx * sine for dx, dy in offsets]
    half_along = Fraction(area.pitch[0]) / 2 + Fraction(area.margin[0])
    half_across = Fraction(area.pitch[1]) / 2 + Fraction(area.margin[1])
    return outline_box(
        origin,
        heading,
        (float(min(along) - half_along), float(max(along) + half_along)),
        (float(min(across) - half_across), float(max(across) + half_across)),
    )


register_kind(ComponentKind("staging_area", nodes=("positions", "access"), placement="outlined", outline=_outline))
