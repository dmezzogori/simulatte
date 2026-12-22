"""The searches of the built-in routers, which a router keeps per origin and continues for the next destination.

A search pops nodes in the order (cost, node id), relaxes by strict ``<`` and stops at the first pop of the
destination, before expanding it. The pops before that one do not depend on the destination, so a search stopped at one
destination and continued to the next is, pop for pop, the search for whichever of the two is popped later, and the path
read at the first pop of each is the one a search for it alone reads: costs are non-negative, so the predecessors of a
popped node never change afterwards. A search therefore records the last destination as popped but not expanded, and
expands it only when it is continued past it. It is never continued beyond the farthest destination asked, so it calls
the user's callables only with arguments that the search for that destination alone would use.

:class:`LengthSearch` and :class:`TimedSearch` search over the nodes, by arc length and by the time of each leg;
:class:`TurningSearch` searches over the arcs that enter the nodes, for a vehicle whose turns take time. Each can leave
legs out (`allowed`) and add a cost to a leg (`penalty`); such a search answers one request and is not kept.
:func:`index_of` gives what a search reads of a graph, and :class:`SearchStates` is a router's bounded store.

The module is internal: its names are not part of the library's interface and may change. A router is configured
through its ``max_states`` argument.
"""

from __future__ import annotations

import math
import weakref
from array import array
from collections import OrderedDict
from heapq import heappop, heappush
from typing import TYPE_CHECKING, Any, TypeVar

from simulatte.intralogistics.graph import LayoutGraph, arc_direction

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable, Iterable, Sequence

    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.routing import _Timing

    Allowed = Callable[[Node, Node], bool]
    Penalty = Callable[[Node, Node, float], float]
    Found = tuple[tuple[Node, ...], float] | None

S = TypeVar("S")
R = TypeVar("R")

DEFAULT_MAX_STATES = 1024
"""The number of searches a router keeps on one graph by default, the least recently used discarded beyond it. It is a
count, not a size: what the searches hold grows with the graph.

A search by time without a turning model holds 13 bytes per node of the graph (a cost, a predecessor and a flag), a
search by length 21 (the cost of the route to the node as well) and a turning search 32 per directed arc; while a search
is under way its heap adds up to 5 bytes per node, or 9 per arc. The default bound therefore holds, on each graph, at
most about 25 MB per 1,000 nodes by length, 17 MB per 1,000 nodes by time, and 42 MB per 1,000 arcs with turns. The
index of a graph, which its searches share, takes about 500 bytes per node. These are bytes held, measured with
``tracemalloc`` on CPython 3.14 on lattices of 2,562 to 22,562 nodes; PyPy differs.

A key that changes at every request makes a search per request, which fills the store to the bound: limits that follow a
draining battery (the default :class:`~simulatte.intralogistics.speed.TrapezoidalProfile` does: its ``v_max`` is scaled
by its battery degradation function of the level), and a profile without limits whose battery level moves, each give a
:class:`~simulatte.intralogistics.routing.FastestRouter` one search per origin and per level, most of them never used
again."""


class Index:
    """What the searches read of `graph`: `nodes` and the nodes that can be reached from them, by position, their ids,
    and the arcs that leave them, numbered in the order of ``graph.neighbors`` node by node: per node ``(number,
    position of the target)``, and per number the positions of the source and the target, the length, the speed limit
    and the direction. The number of an arc also stands for the state of the turning search at its target entered along
    it. It holds no reference to the graph."""

    __slots__ = ("directions", "ids", "leaving", "lengths", "limits", "nodes", "positions", "sources", "targets")

    def __init__(self, graph: LayoutGraph, nodes: Iterable[Node]) -> None:
        self.nodes = list(nodes)
        self.positions = {node: position for position, node in enumerate(self.nodes)}
        self.leaving: list[list[tuple[int, int]]] = []
        self.sources: list[int] = []
        self.targets: list[int] = []
        self.lengths: list[float] = []
        self.limits: list[float | None] = []
        self.directions: list[float] = []
        for source, node in enumerate(self.nodes):  # which grows meanwhile
            numbered = []
            for neighbor in graph.neighbors(node):
                target = self.positions.setdefault(neighbor, len(self.nodes))
                if target == len(self.nodes):
                    self.nodes.append(neighbor)
                numbered.append((len(self.targets), target))
                arc = graph.arc_between(node, neighbor)
                self.sources.append(source)
                self.targets.append(target)
                self.lengths.append(graph.length(node, neighbor))
                self.limits.append(None if arc is None else arc.speed_limit)
                self.directions.append(arc_direction(node, neighbor))
            self.leaving.append(numbered)
        self.ids = [node.id for node in self.nodes]


_INDEXES: weakref.WeakKeyDictionary[LayoutGraph, Index] = weakref.WeakKeyDictionary()


def index_of(graph: LayoutGraph, origin: Node) -> tuple[Index, bool]:
    """The index to search `graph` by from `origin`, and whether a search from there may be kept for later requests.

    A graph that a layout built is read-only: its index is made once, and a search from one of its own node objects,
    with which the paths of the search start, may be kept. Any other graph can change between two requests, and a
    subclass may answer ``neighbors`` or ``length`` as it likes, so its index is made for the request, from `origin`;
    so is that of an `origin` outside the graph, which reaches nothing."""
    if type(graph) is LayoutGraph and graph._layout_frozen:
        index = _INDEXES.get(graph)
        if index is None:
            index = _INDEXES[graph] = Index(graph, graph.nodes)
        start = index.positions.get(origin)
        if start is not None:
            return index, index.nodes[start] is origin
    return Index(graph, [origin]), False


def _numbers(value: float, count: int, kept: bool) -> Any:
    """`count` times `value`, for the costs and times of a search: doubles for one that is kept, which take less memory,
    and a list for any other, which leaves each number as it was computed. The limits of a vehicle can be numbers that
    are no floats, such as numpy scalars, and round differently; a search over those has no key, so it is never kept."""
    return array("d", [value]) * count if kept else [value] * count


class _NodeSearch:
    """Dijkstra over the nodes of an `index` from `origin`, continued as far as each destination needs: what
    :class:`LengthSearch` and :class:`TimedSearch` share, which differ in what a leg costs.

    ``allowed(u, v)`` returning false leaves out the leg from ``u`` to ``v``. ``penalty(u, v, t)``, non-negative, is
    added to the cost of the leg when it is expanded at the accumulated cost ``t``; infinite leaves out the leg, which
    is then not timed. A penalty makes the answer a heuristic: a leg costs differently at different ``t``, which a
    shortest-path search does not account for. `kept` says whether the search may be kept for later requests.

    The best cost, the predecessor and whether it was popped are held per node, by its position.
    """

    __slots__ = ("_allowed", "_best", "_heap", "_index", "_penalty", "_pending", "_popped", "_previous", "origin")

    def __init__(
        self,
        index: Index,
        origin: Node,
        allowed: Allowed | None = None,
        penalty: Penalty | None = None,
        *,
        kept: bool = True,
    ) -> None:
        start, size = index.positions[origin], len(index.nodes)
        self.origin = origin
        self._index = index
        self._allowed, self._penalty = allowed, penalty
        self._best = _numbers(math.inf, size, kept)
        self._best[start] = 0.0
        self._previous = array("i", [-1]) * size
        self._popped = bytearray(size)
        self._heap: list[tuple[float, str, int]] = [(0.0, origin.id, start)]
        self._pending = -1  # the last destination reached: popped, not yet expanded

    def _reached(self, destination: Node, timing: _Timing | None) -> int:
        """The position of `destination`, popped before or by continuing the search until its first pop; -1 when there
        is no route to it (a node outside the index included, which pops every node). A leg costs its time by `timing`,
        its length without one.

        The rules this loop shares with :meth:`TurningSearch.reach` (a fix to one belongs in the other): pops in the
        order of the heap entries (cost, then node id); a destination is returned at its first pop and left as
        `_pending`, popped but not expanded, and expanded first when the search is continued; an entry of a node already
        popped was left behind by a cheaper one and is skipped; the search never pops beyond the destination asked.
        """
        index, best, previous, popped = self._index, self._best, self._previous, self._popped
        target = index.positions.get(destination)
        if target is not None and popped[target]:
            return target
        nodes, ids, leaving, lengths, limits = index.nodes, index.ids, index.leaving, index.lengths, index.limits
        heap, allowed, penalty = self._heap, self._allowed, self._penalty
        filtered = allowed is not None or penalty is not None
        time_of = None if timing is None else timing.time_of
        extra = 0.0
        node, self._pending = self._pending, -1
        while True:
            if node >= 0:  # the node popped last (or the destination of the last request): expand it
                cost = best[node]  # the best cost of a popped node is the cost at its pop
                for arc, neighbor in leaving[node]:
                    if filtered:
                        u, v = nodes[node], nodes[neighbor]
                        if allowed is not None and not allowed(u, v):
                            continue
                        if penalty is not None:
                            extra = penalty(u, v, cost)
                            if extra == math.inf:
                                continue
                    leg = lengths[arc] if time_of is None else time_of(lengths[arc], limits[arc])[0]
                    new_cost = cost + leg + extra
                    if new_cost < best[neighbor]:
                        best[neighbor] = new_cost
                        previous[neighbor] = node
                        heappush(heap, (new_cost, ids[neighbor], neighbor))
            while heap:
                _, _, node = heappop(heap)
                if not popped[node]:
                    break
            else:
                return -1
            popped[node] = 1
            if node == target:
                self._pending = node
                return node

    def _path(self, node: int) -> tuple[Node, ...]:
        """The path to the popped `node`, from the origin object."""
        nodes, previous = self._index.nodes, self._previous
        path = []
        while previous[node] >= 0:
            path.append(nodes[node])
            node = previous[node]
        path.append(self.origin)
        path.reverse()
        return tuple(path)


class LengthSearch(_NodeSearch):
    """The search by arc length. It keeps the cost of each route it has answered, which the caller computes from the
    path, a float per node: a popped node's path never changes afterwards, so it is the cost of every later answer."""

    __slots__ = ("_costs",)

    def __init__(
        self,
        index: Index,
        origin: Node,
        allowed: Allowed | None = None,
        penalty: Penalty | None = None,
        *,
        kept: bool = True,
    ) -> None:
        super().__init__(index, origin, allowed, penalty, kept=kept)
        self._costs = _numbers(math.nan, len(index.nodes), kept)  # NaN: no cost computed yet

    def reach(self, destination: Node, cost_of: Callable[[tuple[Node, ...]], float]) -> Found:
        """The path of least summed arc length to `destination` and ``cost_of(path)``, or None when there is none; ties
        break by node id. `cost_of` is called the first time a destination is answered and its float is returned for
        that destination afterwards; one that is NaN is computed again."""
        target = self._reached(destination, None)
        if target < 0:
            return None
        path, cost = self._path(target), self._costs[target]
        if cost != cost:  # NaN
            cost = self._costs[target] = cost_of(path)
        return path, cost


class TimedSearch(_NodeSearch):
    """The search by the time of each leg, for a vehicle whose turns cost nothing.

    A leg is timed when its source is expanded, which happens once, by the timing of the request that continues the
    search there; so the search may be continued for a request only if its legs are timed as those of the request that
    started it (the router's key says when). `agv_type` is only kept alive: the key of a kept search may hold its
    identity, which must not be given to another type meanwhile.
    """

    __slots__ = ("agv_type",)

    def __init__(
        self,
        index: Index,
        origin: Node,
        agv_type: object = None,
        allowed: Allowed | None = None,
        penalty: Penalty | None = None,
        *,
        kept: bool = True,
    ) -> None:
        super().__init__(index, origin, allowed, penalty, kept=kept)
        self.agv_type = agv_type

    def reach(self, destination: Node, timing: _Timing) -> Found:
        """The path of least time to `destination` and its cost, or None when there is none; ties break by node id. A
        leg timed by `timing` that raises leaves the search half expanded: it must then be discarded."""
        target = self._reached(destination, timing)
        return None if target < 0 else (self._path(target), self._best[target])


class TurningSearch:
    """Dijkstra by time over the states (node, arc that entered it) of an `index` from `origin`, for a vehicle with a
    turning model that enters the origin with `heading` (None: unknown): continued as far as each destination needs,
    with `allowed`, `penalty` and `kept` as for :class:`_NodeSearch` and `agv_type` as for :class:`TimedSearch`.

    A state is the number of the arc that entered its node (the origin's state is the number after the last arc), so
    the best cost, the predecessor and whether it was popped are kept per arc, and per node the first state popped
    there. The time and the speed cap of a leg are kept once timed, and turns are priced by the timing of the request at
    each expansion. So the search may be continued for a request only if its legs and turns are timed as those of the
    request that started it (the router's key says when).
    """

    __slots__ = (
        "_allowed",
        "_best",
        "_caps",
        "_first",
        "_heap",
        "_index",
        "_penalty",
        "_pending",
        "_popped",
        "_previous",
        "_start",
        "_timed",
        "_times",
        "agv_type",
        "heading",
        "origin",
    )

    def __init__(
        self,
        index: Index,
        origin: Node,
        heading: float | None,
        agv_type: object = None,
        allowed: Allowed | None = None,
        penalty: Penalty | None = None,
        *,
        kept: bool = True,
    ) -> None:
        count = len(index.targets)  # the arcs; the origin's state is `count`
        self.origin = origin
        self.heading = heading
        self.agv_type = agv_type
        self._index, self._start = index, index.positions[origin]
        self._allowed, self._penalty = allowed, penalty
        self._best = _numbers(math.inf, count + 1, kept)
        self._best[count] = 0.0
        self._previous = array("i", [-1]) * (count + 1)
        self._popped = bytearray(count + 1)
        self._first = array("i", [-1]) * len(index.nodes)  # per node, the first state popped there
        self._times = _numbers(0.0, count, kept)  # per arc, the time and the speed cap of the leg, once timed
        self._caps = _numbers(0.0, count, kept)
        self._timed = bytearray(count)
        self._heap: list[tuple[float, str, str, int]] = [(0.0, origin.id, "", count)]
        self._pending = -1  # the state that reached the last destination: popped, not yet expanded

    def reach(self, destination: Node, timing: _Timing) -> Found:
        """The least-time walk to `destination` cut to a simple path, and its cost; None when there is none. Ties break
        by cost, then node id, then the id of the node the entering arc came from (``""`` at the origin). A leg or a
        turn priced by `timing` that raises leaves the search half expanded: it must then be discarded."""
        index, first = self._index, self._first
        target = index.positions.get(destination)
        if target is not None and first[target] >= 0:
            return self._answer(first[target], timing)
        nodes, ids, leaving, sources, targets = index.nodes, index.ids, index.leaving, index.sources, index.targets
        lengths, limits, directions = index.lengths, index.limits, index.directions
        heap, best, previous, popped = self._heap, self._best, self._previous, self._popped
        times, caps, timed = self._times, self._caps, self._timed
        allowed, penalty = self._allowed, self._penalty
        filtered = allowed is not None or penalty is not None
        time_of, turn = timing.time_of, timing.turn
        count, start = len(targets), self._start
        extra = 0.0
        # The rules this loop shares with `_NodeSearch._reached` are listed there (a fix to one belongs in the other).
        state, self._pending = self._pending, -1
        while True:
            if state >= 0:  # the state popped last (or the one that reached the last destination): expand it
                cost = best[state]
                if state == count:
                    node, before, entering, cap_in = start, -1, self.heading, None
                else:
                    node, before, entering, cap_in = targets[state], sources[state], directions[state], caps[state]
                for arc, neighbor in leaving[node]:
                    if neighbor == before:
                        continue  # no simple route goes back to the node it came from
                    if filtered:
                        u, v = nodes[node], nodes[neighbor]
                        if allowed is not None and not allowed(u, v):
                            continue
                        if penalty is not None:
                            extra = penalty(u, v, cost)
                            if extra == math.inf:
                                continue
                    if not timed[arc]:
                        times[arc], caps[arc] = time_of(lengths[arc], limits[arc])
                        timed[arc] = 1
                    new_cost = cost + (turn(entering, directions[arc], cap_in, caps[arc]) + times[arc]) + extra
                    if new_cost < best[arc]:
                        best[arc] = new_cost
                        previous[arc] = state
                        heappush(heap, (new_cost, ids[neighbor], ids[node], arc))
            while heap:
                _, _, _, state = heappop(heap)
                if not popped[state]:
                    break
            else:
                return None
            popped[state] = 1
            node = start if state == count else targets[state]
            if first[node] < 0:
                first[node] = state
                if node == target:
                    self._pending = state
                    return self._answer(state, timing)

    def _answer(self, state: int, timing: _Timing) -> Found:
        """The walk to the popped `state` and its cost, cut and re-costed if it returns to a node."""
        index = self._index
        targets, reached, entered = index.targets, [], state
        while entered != len(targets):
            reached.append(targets[entered])
            entered = self._previous[entered]
        reached.append(self._start)
        reached.reverse()
        walk = (self.origin, *(index.nodes[position] for position in reached[1:]))
        if len(set(reached)) == len(reached):
            return walk, self._best[state]
        cut = _without_loops(walk)  # a perverse turn time made a loop pay: cut it, as a route is simple
        cost, entering, cap_in = 0.0, self.heading, None
        for u, v in zip(cut, cut[1:]):  # legs of the walk, so each was timed when the search relaxed it
            target = index.positions[v]
            arc = next(arc for arc, neighbor in index.leaving[index.positions[u]] if neighbor == target)
            direction, cap, before = index.directions[arc], self._caps[arc], cost
            cost += timing.turn(entering, direction, cap_in, cap) + self._times[arc]
            if self._penalty is not None:
                cost += self._penalty(u, v, before)
            entering, cap_in = direction, cap
        return cut, cost


def _without_loops(path: Sequence[Node]) -> tuple[Node, ...]:
    """`path` with every loop cut at the first visit of the node it returns to."""
    kept: list[Node] = []
    for node in path:
        if node in kept:
            del kept[kept.index(node) + 1 :]
        else:
            kept.append(node)
    return tuple(kept)


class SearchStates:
    """A router's kept searches, by graph and key: at most `max_states` on each graph, the least recently used discarded
    beyond it; 0 keeps none. The searches of a graph go with it. The bound is fixed at construction. A pickled or copied
    store is an empty one with the same bound: its searches hold node objects of the graphs they were made on, which a
    copy must not answer with (``copy.copy`` of a router copies no store: the copy shares it)."""

    def __init__(self, max_states: int) -> None:
        if type(max_states) is not int or max_states < 0:
            raise ValueError(f"max_states must be an integer >= 0, not {max_states!r}")
        self._max_states = max_states
        self._states: weakref.WeakKeyDictionary[LayoutGraph, OrderedDict[Hashable, Any]] = weakref.WeakKeyDictionary()

    @property
    def max_states(self) -> int:
        """The most searches the store keeps on one graph."""
        return self._max_states

    def __reduce__(self) -> tuple[type[SearchStates], tuple[int]]:
        return (type(self), (self._max_states,))

    def __len__(self) -> int:
        return sum(len(states) for states in self._states.values())

    def continued(self, graph: LayoutGraph, key: Hashable, make: Callable[[], S], ask: Callable[[S], R]) -> R:
        """What `ask` answers from the search of `key` on `graph`, made by `make` if there is none; `ask` continues the
        search for one request.

        The search is out of the store while `ask` runs, which can call user code (the timing's callables): a request
        that this code makes of the same router under the same key searches on a search of its own, never on the one
        being continued. The search goes back to the store, as the most recently used, only when `ask` returns: one
        whose continuation raised may be half relaxed, and the next request searches from the start."""
        states = self._states.get(graph)
        if states is None:
            states = self._states[graph] = OrderedDict()
        search = states.pop(key, None)
        if search is None:
            search = make()
        answer = ask(search)
        states[key] = search
        states.move_to_end(key)  # a request made inside this one may have kept a search under the key
        if len(states) > self._max_states:
            states.popitem(last=False)
        return answer
