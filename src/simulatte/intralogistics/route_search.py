"""Searches that a router keeps per origin and continues for the next destination.

The search of :func:`~simulatte.intralogistics.routing.shortest_path` pops nodes in the order (cost, node id), relaxes
by strict ``<`` and returns at the first pop of the destination, before expanding it. The pops before that one do not
depend on the destination, so a search stopped at one destination and continued to the next is, pop for pop, the
search for whichever of the two is popped later, and the path read at the first pop of each is the one a search for it
alone reads: costs are non-negative, so the predecessors of a popped node never change afterwards. A kept search
therefore records the last destination as popped but not expanded, and expands it only when it is continued past it.

:class:`LengthSearch` is such a search by arc length; :class:`SearchStates` is a router's bounded store of them;
:func:`reusable` says whether a request may be answered from one.
"""

from __future__ import annotations

import functools
import itertools
import math
import weakref
from array import array
from collections import OrderedDict
from heapq import heappop, heappush
from typing import TYPE_CHECKING, Any, Generic, Protocol, TypeVar, cast

from simulatte.intralogistics.graph import LayoutGraph
from simulatte.intralogistics.traffic import _FreeFlowView
from simulatte.intralogistics.traffic_view import ReservationView

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable

    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.routing import RouteRequest
    from simulatte.intralogistics.traffic import TrafficView

S = TypeVar("S")
R = TypeVar("R", covariant=True)

DEFAULT_MAX_STATES = 1024
"""The number of search states a router keeps by default, over all graphs, the least recently used discarded beyond
it. A state by length on a graph of 2,562 nodes takes about 34 to 43 kB, so a router holds at most about 44 MB of them;
one simulated hour of the 100-AGV benchmark (``benchmarks/large_fleet.py``) asks the default router from 301 origins
whose requests can be continued."""

_BUILT_IN_VIEWS = (ReservationView, _FreeFlowView)
"""The views whose ``length`` and ``speed_limit`` are those of the arc of their graph, which a search therefore reads
itself. Any other view, a subclass of one of these included, may answer differently and is asked."""


class _Index:
    """A layout-built graph's nodes by position (their order in ``graph.nodes``), their ids, and the arcs leaving each
    as ``(position of the target, length)`` in the order of ``graph.outgoing``. It holds no reference to the graph."""

    __slots__ = ("arcs", "ids", "nodes", "positions")

    def __init__(self, graph: LayoutGraph) -> None:
        nodes = graph.nodes
        positions = {node: i for i, node in enumerate(nodes)}
        self.nodes = nodes
        self.positions = positions
        self.ids = tuple(node.id for node in nodes)
        # an arc's length is never None once it is constructed
        self.arcs: tuple[tuple[tuple[int, float], ...], ...] = tuple(
            tuple((positions[target], cast("float", arc.length)) for target, arc in graph.outgoing(node))
            for node in nodes
        )


_INDEXES: weakref.WeakKeyDictionary[LayoutGraph, _Index] = weakref.WeakKeyDictionary()


def _index(graph: LayoutGraph) -> _Index:
    index = _INDEXES.get(graph)
    if index is None:
        index = _INDEXES[graph] = _Index(graph)
    return index


def reusable(graph: LayoutGraph, request: RouteRequest, view: TrafficView) -> bool:
    """Whether `request`, asked on `view` whose graph is `graph`, may be answered from a kept search: the view is
    exactly one of the two built-in views, the request avoids nothing, the graph was built by the layout (read-only)
    and is exactly a :class:`~simulatte.intralogistics.graph.LayoutGraph` (a subclass may answer ``neighbors`` or
    ``length`` differently), and the origin is the graph's own node object (a state is keyed by the origin's
    identity)."""
    if type(view) not in _BUILT_IN_VIEWS or request.avoid or type(graph) is not LayoutGraph or not graph._layout_frozen:
        return False
    origin = request.origin
    index = _index(graph)
    position = index.positions.get(origin)
    return position is not None and index.nodes[position] is origin


class LengthSearch:
    """Dijkstra by arc length from `origin` over a layout-built `graph`, continued as far as each destination needs.

    :meth:`reach` answers what ``shortest_path(graph, origin, destination)`` answers, path only, the same node objects.
    The best cost, the predecessor and whether it was popped are kept per node in arrays indexed by the node's position
    in ``graph.nodes``; the search holds no reference to the graph.
    """

    __slots__ = ("_best", "_heap", "_index", "_pending", "_popped", "_previous", "origin")

    def __init__(self, graph: LayoutGraph, origin: Node) -> None:
        index = _index(graph)
        start = index.positions.get(origin)
        if start is None:
            raise ValueError(f"node {origin.id!r} is not in the graph")
        size = len(index.nodes)
        self.origin = origin
        self._index = index
        self._best = array("d", [math.inf]) * size
        self._best[start] = 0.0
        self._previous = array("i", [-1]) * size
        self._popped = bytearray(size)
        self._heap: list[tuple[float, str, int]] = [(0.0, origin.id, start)]
        self._pending = -1  # the last destination reached: popped, not yet expanded

    def reach(self, destination: Node) -> tuple[Node, ...] | None:
        """The path of least summed arc length from the origin to `destination`, or None when there is none (a node
        outside the graph included, which pops every node); ties break by node id."""
        origin = self.origin
        if origin == destination:
            return (origin,)
        target = self._index.positions.get(destination)
        if target is not None and self._popped[target]:
            return self._path(target)
        heap, best, previous, popped = self._heap, self._best, self._previous, self._popped
        arcs, ids = self._index.arcs, self._index.ids
        node, self._pending = self._pending, -1
        cost = best[node] if node >= 0 else 0.0
        while True:
            if node >= 0:  # the node popped last (or the destination of the last request): expand it
                for neighbor, length in arcs[node]:
                    new_cost = cost + length
                    if new_cost < best[neighbor]:
                        best[neighbor] = new_cost
                        previous[neighbor] = node
                        heappush(heap, (new_cost, ids[neighbor], neighbor))
            while heap:
                cost, _, node = heappop(heap)
                if not popped[node]:  # else an entry left behind by a cheaper one, which was popped first
                    break
            else:
                return None
            popped[node] = 1
            if node == target:
                self._pending = node
                return self._path(node)

    def _path(self, target: int) -> tuple[Node, ...]:
        """The path to the popped node at `target`, from the origin object (`target` is never the origin's position)."""
        nodes, previous = self._index.nodes, self._previous
        path = [nodes[target]]
        node = previous[target]
        while previous[node] >= 0:
            path.append(nodes[node])
            node = previous[node]
        path.append(self.origin)
        path.reverse()
        return tuple(path)


_TOKENS = itertools.count()


class SearchStates(Generic[S]):
    """A router's kept searches, by graph and key: at most `max_states` over all graphs, the least recently used
    discarded beyond it; 0 keeps none. The states of a graph that has been collected are dropped at the next use of the
    store (not inside the collection, which can run in the middle of a change to the store). The bound is fixed at
    construction. A pickled or copied store is an empty one with the same bound: its states hold node objects of the
    graphs they were made on, which a copy must not answer with (``copy.copy`` of a router copies no store: the copy
    shares it)."""

    def __init__(self, max_states: int) -> None:
        if type(max_states) is not int or max_states < 0:
            raise ValueError(f"max_states must be an integer >= 0, not {max_states!r}")
        self._max_states = max_states
        self._states: OrderedDict[tuple[int, Hashable], S] = OrderedDict()
        self._tokens: weakref.WeakKeyDictionary[LayoutGraph, int] = weakref.WeakKeyDictionary()
        self._watches: dict[int, weakref.ref[LayoutGraph]] = {}
        self._collected: list[int] = []  # the tokens of graphs collected since the last use

    @property
    def max_states(self) -> int:
        """The most states the store keeps, over all graphs."""
        return self._max_states

    def __reduce__(self) -> tuple[type[SearchStates[S]], tuple[int]]:
        return (type(self), (self._max_states,))

    def __len__(self) -> int:
        if self._collected:
            self._drop_collected()
        return len(self._states)

    def get(self, graph: LayoutGraph, key: Hashable, make: Callable[[], S]) -> S:
        """The state of `key` on `graph`, made by `make` if there is none."""
        if self._max_states == 0:
            return make()
        if self._collected:
            self._drop_collected()
        entry = (self._token(graph), key)
        states = self._states
        state = states.get(entry)
        if state is None:
            state = states[entry] = make()
            if len(states) > self._max_states:
                states.popitem(last=False)
        else:
            states.move_to_end(entry)
        return state

    def discard(self, graph: LayoutGraph, key: Hashable) -> None:
        """Forget the state of `key` on `graph`, if there is one."""
        if self._collected:
            self._drop_collected()
        token = self._tokens.get(graph)
        if token is not None:
            self._states.pop((token, key), None)

    def _token(self, graph: LayoutGraph) -> int:
        """The number that stands for `graph` in the keys; a graph collected never gives its number to another."""
        token = self._tokens.get(graph)
        if token is None:
            token = self._tokens[graph] = next(_TOKENS)
            self._watches[token] = weakref.ref(graph, functools.partial(_note, self._collected, token))
        return token

    def _drop_collected(self) -> None:
        collected = set()
        while self._collected:
            token = self._collected.pop()
            del self._watches[token]
            collected.add(token)
        for entry in [entry for entry in self._states if entry[0] in collected]:
            del self._states[entry]


def _note(collected: list[int], token: int, _: object) -> None:
    """The callback of a graph's collection: notes its token (a list append, safe wherever the collection runs)."""
    collected.append(token)


class _Continued(Protocol[R]):
    def reach(self, destination: Node) -> R: ...


def continued(
    states: SearchStates[Any], graph: LayoutGraph, key: Hashable, make: Callable[[], _Continued[R]], destination: Node
) -> R:
    """What the state of `key` on `graph` in `states` (made by `make` if there is none) reaches for `destination`. A
    state whose continuation raised may be half relaxed: it is discarded before the exception leaves, so that the next
    request searches from the start."""
    state: _Continued[R] = states.get(graph, key, make)
    try:
        return state.reach(destination)
    except BaseException:
        states.discard(graph, key)
        raise
