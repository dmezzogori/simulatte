from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from simulatte._wire import wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema

if TYPE_CHECKING:
    from collections.abc import Iterable

    from simulatte.environment import Environment

_LENGTH_TOLERANCE = 1e-9
_LENGTH_ULPS = 4


def split(length: float, max_length: float, maximum: float = math.inf) -> tuple[int, float]:
    """The number of equal pieces into which an arc of `length` is split for `max_length`, and their length.

    The count is ``ceil(length / max_length)`` without the piece that float noise in the quotient would add (0.3 / 0.1,
    or a chord of 3.3000000000000007 for 3.3), and at most ``maximum + 1``; each piece is ``length / count`` long.
    ``LayoutGraph.subdivide`` and the layout's ``block_length`` both use it, so that the two build the same network
    to the float.
    """
    count = math.ceil(min(length / max_length * (1 - 1e-9), maximum + 1.0))
    return count, length / max(count, 1)


@dataclass(frozen=True)
class Node:
    """A node of a network written by hand, for a :class:`LayoutGraph`.

    Two nodes are equal when their id and coordinates are equal. A node of the resolved network equals the node
    you declared and is another object: compare nodes with ``==``.

    Attributes:
        id: The node's id, unique in its graph.
        x: The x coordinate, in metres.
        y: The y coordinate, in metres.
    """

    id: str
    x: float
    y: float

    def __hash__(self) -> int:
        # Equal nodes have equal ids, so the id alone is a hash consistent with equality; graphs and searches hash
        # nodes on every dict access, and hashing the coordinates as well cost about a third of a run.
        return hash(self.id)


def chord_length(ax: float, ay: float, bx: float, by: float) -> float:
    """The straight-line distance of two points: the length of an arc declared without one.

    The layout compares a declared length with it for exact equality, so the arc, the explicit declaration and the
    split of an edge all compute it here.
    """
    return math.hypot(bx - ax, by - ay)


def arc_direction(source: Node, target: Node) -> float:
    """The direction of the chord from `source` to `target` in radians.

    The two nodes of an arc of a resolved network never share a position, so every such arc has a direction. For two
    nodes at one position, which a graph built by hand and given to a router directly can still hold, it returns 0.0,
    the ``atan2`` of a zero vector.
    """
    return math.atan2(target.y - source.y, target.x - source.x)


@dataclass(frozen=True)
class Arc:
    """An arc between two nodes of a :class:`LayoutGraph`.

    Attributes:
        source: The node the arc leaves.
        target: The node the arc reaches.
        bidirectional: Whether the arc runs both ways; a :class:`LayoutGraph` then holds it for both directions.
        speed_limit: The highest speed on the arc, in metres per unit of simulation time; ``None`` sets none.
        length: The travelled length, in metres. Left ``None``, it is set to the straight-line distance between
            the nodes; a given length may not be shorter than that.
        passing: Whether opposite traffic may pass on the arc.

    Raises:
        ValueError: ``speed_limit`` is not positive and finite, or ``length`` is not finite or is shorter than the
            straight-line distance.
    """

    source: Node
    target: Node
    bidirectional: bool = True
    speed_limit: float | None = None
    length: float | None = None
    passing: bool = False

    def __post_init__(self) -> None:
        limit = self.speed_limit
        if limit is not None and not (math.isfinite(limit) and limit > 0):
            raise ValueError(
                f"arc {self.source.id}->{self.target.id} speed_limit {limit} must be positive and finite when given"
            )
        chord = chord_length(self.source.x, self.source.y, self.target.x, self.target.y)
        if self.length is None:
            object.__setattr__(self, "length", chord)
        elif not math.isfinite(self.length) or self.length < min(
            chord * (1.0 - _LENGTH_TOLERANCE), chord - _LENGTH_ULPS * self._spacing()
        ):
            raise ValueError(
                f"arc {self.source.id}->{self.target.id} length {self.length} must be finite and not smaller "
                f"than the chord {chord}"
            )

    def _spacing(self) -> float:
        """The floating-point spacing at the largest absolute coordinate of the two nodes.

        Points generated far from the origin (georeferenced coordinates) are rounded to this spacing, so a length
        computed along the way can fall under the chord of its points by up to about 1.3 times it (measured over
        random edges of 5 to 60 m at offsets up to 1e8); `_LENGTH_ULPS` leaves a margin of three. Near the origin it
        is far below the relative `_LENGTH_TOLERANCE`, which then decides alone.
        """
        source, target = self.source, self.target
        return math.ulp(max(abs(source.x), abs(source.y), abs(target.x), abs(target.y)))


def _check_pair(arc: Arc, reverse: Arc | None) -> None:
    if reverse is not None and reverse is not arc and (reverse.length != arc.length or reverse.passing != arc.passing):
        raise ValueError(
            f"arcs {arc.source.id}->{arc.target.id} and {reverse.source.id}->{reverse.target.id} "
            "disagree on length or passing"
        )


class NodeBinding(Entity, kind="node"):
    """The entity of a graph :class:`Node` in one environment.

    `Node` stays an environment-free definition; ``env.entities.bind_node(node)`` creates its binding, whose id is
    ``node.id``. ``agvs`` lists the AGVs located at the node and ``reserved_by`` the AGVs holding a traffic
    reservation on it, both in arrival order.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "x": FieldSpec("float"),
            "y": FieldSpec("float"),
            "agvs": FieldSpec("str", collection="list"),
            "reserved_by": FieldSpec("str", collection="list"),
        }
    )

    def __init__(self, env: Environment, node: Node) -> None:
        self.node = node
        # The layout binds every node at preparation, before any AGV has a node; placements and moves update the list
        # (AGV.current_node), and an AGV constructed later appends itself.
        self.agvs: list[str] = []
        self.reserved_by: list[str] = []
        env.entities.attach(self, name=node.id)

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: coordinates and the ids of the AGVs located at and reserving the node."""
        node = self.node
        return {
            "x": wire_float(node.x),
            "y": wire_float(node.y),
            "agvs": list(self.agvs),
            "reserved_by": list(self.reserved_by),
            "label": self.label,
        }

    def __repr__(self) -> str:
        return f"NodeBinding(id={self.id!r})"


class _ReadOnlyDict(dict):
    """A dict that refuses every change once built: the containers a layout-built graph shows.

    The mutating methods and ``__init__`` raise ``TypeError``; build one with :meth:`of`. Reading it is a ``dict``
    read, but CPython takes a slower path for a subclass, so the graph's own lookups use plain dicts built from the
    same data (``LayoutGraph._lookup``). The unbound ``dict`` methods can still change one; that is not a public path.
    """

    __slots__ = ()

    def _refuse(self, *args: object, **kwargs: object) -> Any:
        raise TypeError("a layout-built graph is read-only")

    __init__ = __setitem__ = __delitem__ = __ior__ = _refuse
    clear = pop = popitem = setdefault = update = _refuse

    @classmethod
    def of(cls, data: dict[Any, Any]) -> _ReadOnlyDict:
        container = dict.__new__(cls)
        dict.update(container, data)
        return container


class LayoutGraph:
    """A network written by hand: nodes and the arcs between them.

    Declare it with ``env.layout.set_network(Explicit(graph))``. The graph a layout resolves (``fleet.graph``) is a
    :class:`LayoutGraph` too: read-only, with one-way arcs, so a two-way arc is two arcs.

    Args:
        nodes: The nodes; a repeated node is kept once, at its first place.
        arcs: The arcs.

    Raises:
        ValueError: An arc and the arc the other way between the same nodes differ in ``length`` or ``passing``.
    """

    _layout_frozen: bool = False
    # The arcs leaving each node, computed once for a layout-built graph (`outgoing`); None for a graph written by hand.
    _outgoing: dict[Node, tuple[tuple[Node, Arc], ...]] | None = None

    def __init__(self, nodes: Iterable[Node], arcs: Iterable[Arc]) -> None:
        self._nodes: dict[Node, None] = dict.fromkeys(nodes)  # insertion-ordered
        self._adjacency: dict[Node, dict[Node, Arc]] = defaultdict(dict)
        # What `neighbors` and `arc_between` read: the adjacency itself, but for a layout-built graph.
        self._lookup: dict[Node, dict[Node, Arc]] = self._adjacency
        for arc in arcs:
            _check_pair(arc, self._adjacency[arc.target].get(arc.source))
            self._adjacency[arc.source][arc.target] = arc
            if arc.bidirectional:
                self._adjacency[arc.target][arc.source] = arc

    @classmethod
    def _from_layout(cls, nodes: Iterable[Node], arcs: Iterable[Arc]) -> LayoutGraph:
        """Seal already-resolved directed traversals without changing legacy construction.

        The resolver owns geometry and enabled validation. This boundary checks unique
        canonical nodes and directed endpoint identity, preserving supplied iteration order.
        NodeBinding's dynamic occupancy remains independent of this frozen topology.
        """
        ordered = tuple(nodes)
        by_id = {node.id: node for node in ordered}
        if len(by_id) != len(ordered):
            raise ValueError("layout graph contains duplicate node ids")
        adjacency: dict[Node, dict[Node, Arc]] = {node: {} for node in ordered}
        for arc in arcs:
            if by_id.get(arc.source.id) is not arc.source or by_id.get(arc.target.id) is not arc.target:
                raise ValueError("layout graph endpoint is not a canonical node")
            if arc.bidirectional:
                raise ValueError("layout graph factory requires directed arcs")
            if arc.target in adjacency[arc.source]:
                raise ValueError("layout graph contains duplicate directed arcs")
            adjacency[arc.source][arc.target] = arc
            _check_pair(arc, adjacency[arc.target].get(arc.source))
        graph = cls((), ())
        # The graph shows read-only containers and reads plain dicts of the same data, which nothing changes.
        graph._nodes = _ReadOnlyDict.of(dict.fromkeys(ordered))
        graph._adjacency = _ReadOnlyDict.of({node: _ReadOnlyDict.of(edges) for node, edges in adjacency.items()})
        graph._lookup = adjacency
        graph._outgoing = {node: tuple(edges.items()) for node, edges in adjacency.items()}
        graph._layout_frozen = True
        return graph

    @property
    def nodes(self) -> tuple[Node, ...]:
        """The nodes in insertion order (the first occurrence of each)."""
        return tuple(self._nodes)

    def neighbors(self, node: Node) -> list[Node]:
        """Return the nodes that an arc leaving ``node`` reaches.

        Args:
            node: The node.

        Returns:
            The nodes, in the order in which the arcs were added; empty for a node outside the graph.
        """
        try:
            return list(self._lookup[node])
        except KeyError:  # only a layout-built graph raises: a node outside it has no neighbors
            return []

    def outgoing(self, node: Node) -> tuple[tuple[Node, Arc], ...]:
        """Return the arcs leaving ``node``, each with the node it reaches.

        Args:
            node: The node.

        Returns:
            ``(target, arc)`` pairs, in the order of :meth:`neighbors`; empty for a node outside the graph.
        """
        # A search reads a neighbour and the arc to it in one step. A layout-built graph computes them once per node;
        # a graph written by hand reads its adjacency at each call, as `neighbors` does, so a change to it shows, and
        # like `neighbors` it adds an empty entry to that adjacency for a node outside the graph.
        outgoing = self._outgoing
        if outgoing is not None:
            return outgoing.get(node, ())
        return tuple(self._lookup[node].items())  # like `neighbors`, adds an empty entry for an unknown node

    def arc_between(self, source: Node, target: Node) -> Arc | None:
        """Return the arc from ``source`` to ``target``.

        A two-way arc of a graph written by hand is one object for both directions, so read the other way its
        ``source`` and ``target`` are swapped.

        Args:
            source: The node the arc leaves.
            target: The node the arc reaches.

        Returns:
            The arc, or ``None`` when no arc runs from ``source`` to ``target``.
        """
        try:
            return self._lookup[source].get(target)
        except KeyError:
            return None

    def distance(self, source: Node, target: Node) -> float:
        """Return the straight-line distance between two nodes joined by an arc.

        Args:
            source: The node the arc leaves.
            target: The node the arc reaches.

        Returns:
            The distance, in metres.

        Raises:
            ValueError: No arc runs from ``source`` to ``target``.
        """
        if self.arc_between(source, target) is None:
            raise ValueError(f"Nodes {source.id} and {target.id} are not connected by an arc")
        return math.hypot(target.x - source.x, target.y - source.y)

    def length(self, source: Node, target: Node) -> float:
        """Return the travelled length of the arc from ``source`` to ``target``.

        Args:
            source: The node the arc leaves.
            target: The node the arc reaches.

        Returns:
            The arc's ``length``, in metres.

        Raises:
            ValueError: No arc runs from ``source`` to ``target``.
        """
        arc = self.arc_between(source, target)
        if arc is None:
            raise ValueError(f"Nodes {source.id} and {target.id} are not connected by an arc")
        assert arc.length is not None
        return arc.length

    def path_length(self, path: Sequence[Node]) -> float:
        """Return the travelled length of a path.

        Args:
            path: The nodes of the path, in order.

        Returns:
            The sum of the lengths of its arcs, in metres; 0 for a path of fewer than two nodes.

        Raises:
            ValueError: Two consecutive nodes are not joined by an arc.
        """
        return math.fsum(self.length(path[i], path[i + 1]) for i in range(len(path) - 1))

    def subdivide(self, max_length: float) -> LayoutGraph:
        """Return a new graph in which every arc longer than ``max_length`` is cut into equal pieces.

        An arc of length ``L`` becomes ``ceil(L / max_length)`` pieces of equal length, which keep its
        ``bidirectional``, ``speed_limit`` and ``passing``. The generated nodes lie on the straight line between
        the arc's nodes and have the ids ``"<a>~<b>#<k>"``, with ``a`` and ``b`` the node ids in sorted order and
        ``k`` counted from ``a``; both directions of a node pair share them. The original nodes are kept as the same
        objects, followed by the generated ones in the order in which the arcs were added.

        Args:
            max_length: The longest piece, in metres.

        Returns:
            The new graph; this one is unchanged.

        Raises:
            ValueError: ``max_length`` is not positive and finite, or the graph is one a layout resolved.
        """
        # The count leaves out the piece that float noise in the quotient would add (see `split`).
        if self._layout_frozen:
            raise ValueError("a layout-built graph cannot be subdivided")
        if not (max_length > 0.0 and math.isfinite(max_length)):
            raise ValueError("max_length must be positive and finite")
        arcs: list[Arc] = []
        seen: set[int] = set()
        for edges in self._adjacency.values():
            for arc in edges.values():
                if id(arc) not in seen:
                    seen.add(id(arc))
                    arcs.append(arc)
        nodes = list(self._nodes)
        generated: dict[tuple[str, str], list[Node]] = {}
        pieces: list[Arc] = []
        for arc in arcs:
            assert arc.length is not None
            count, piece = split(arc.length, max_length)
            if count <= 1:
                pieces.append(arc)
                continue
            low, high = (arc.source, arc.target) if arc.source.id <= arc.target.id else (arc.target, arc.source)
            key = (low.id, high.id)
            if key not in generated:
                generated[key] = [
                    Node(
                        id=f"{low.id}~{high.id}#{k}",
                        x=low.x + (high.x - low.x) * k / count,
                        y=low.y + (high.y - low.y) * k / count,
                    )
                    for k in range(1, count)
                ]
                nodes.extend(generated[key])
            chain = [low, *generated[key], high]
            if arc.source is not low:
                chain.reverse()
            for a, b in zip(chain, chain[1:]):
                pieces.append(Arc(a, b, arc.bidirectional, arc.speed_limit, piece, arc.passing))
        return LayoutGraph(nodes, pieces)

    @staticmethod
    def path_distance(path: list[Node]) -> float:
        """Return the straight-line length of a path, whatever its arcs.

        Args:
            path: The nodes of the path, in order.

        Returns:
            The sum of the straight-line distances between consecutive nodes, in metres.
        """
        return math.fsum(math.hypot(path[i + 1].x - path[i].x, path[i + 1].y - path[i].y) for i in range(len(path) - 1))

    def shortest_path(self, source: Node, target: Node) -> list[Node] | None:
        """Return the path of least travelled length from ``source`` to ``target``; ties break by node id.

        Args:
            source: The first node.
            target: The last node.

        Returns:
            The nodes of the path, both ends included, or ``None`` when ``target`` cannot be reached.
        """
        from simulatte.intralogistics.route_search import LengthSearch, index_of

        found = LengthSearch(index_of(self, source)[0], source).reach(target, self.path_length)
        return None if found is None else list(found[0])
