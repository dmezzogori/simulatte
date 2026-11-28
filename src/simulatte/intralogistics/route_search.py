"""Searches that a router keeps per origin and continues for the next destination.

The search of :func:`~simulatte.intralogistics.routing.shortest_path` pops nodes in the order (cost, node id), relaxes
by strict ``<`` and returns at the first pop of the destination, before expanding it. The pops before that one do not
depend on the destination, so a search stopped at one destination and continued to the next is, pop for pop, the
search for whichever of the two is popped later, and the path read at the first pop of each is the one a search for it
alone reads: costs are non-negative, so the predecessors of a popped node never change afterwards. A kept search
therefore records the last destination as popped but not expanded, and expands it only when it is continued past it.
It is never continued beyond the farthest destination asked, so a search by time costs no leg that the search for that
destination alone would not cost, and calls the user's callables only with arguments that search would use.

:class:`LengthSearch` is such a search by arc length; :class:`TimedSearch` and :class:`TurningSearch` are the searches
by time of :class:`~simulatte.intralogistics.routing.FastestRouter`, without and with a turning model;
:class:`SearchStates` is a router's bounded store of them; :func:`reusable` says whether a request may be answered from
one.

The module is internal: its names are not part of the library's interface and may change. A router is configured
through its ``max_states`` argument.
"""

from __future__ import annotations

import functools
import itertools
import math
import weakref
from array import array
from collections import OrderedDict
from heapq import heappop, heappush
from typing import TYPE_CHECKING, Any, Generic, TypeVar, cast

from simulatte.intralogistics.graph import LayoutGraph
from simulatte.intralogistics.traffic import _FreeFlowView
from simulatte.intralogistics.traffic_view import ReservationView

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable

    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.routing import RouteRequest, _Timing
    from simulatte.intralogistics.traffic import TrafficView

S = TypeVar("S")
T = TypeVar("T")
R = TypeVar("R")

DEFAULT_MAX_STATES = 1024
"""The number of search states a router keeps by default, over all graphs and kinds, the least recently used discarded
beyond it. It is a count, not a size: what the states hold grows with the graphs they were made on.

A state by time without a turning model has an entry per node of its graph: 13 bytes (a cost, a predecessor and a flag
that the node was popped), and while its search is under way the heap of the nodes reached but not yet popped. A state
by length has 8 bytes more per node, the cost of the route to the node once it has been answered: 21 bytes. A state of
the turning search has an entry per directed arc: 32 bytes settled everywhere. Measured with ``tracemalloc`` on CPython
3.14.3 (bytes held, not resident size; other versions and PyPy differ) on the lattice of ``benchmarks/large_fleet.py``
at 2,562 nodes and 5,024 arcs, at 10,062 and 19,924, and at 22,562 and 44,824: a state by length takes 21.1 to 22.2
bytes per node settled everywhere and at most 24.7 at any point of a search; a state by time without a turning model
13.0 to 13.8 and at most 16.7; a turning state takes 32.0 to 32.3 bytes per arc settled everywhere and at most 40.5.

The default bound therefore holds, at most, about 25 MB per 1,000 nodes of a graph when every state is by length (65 MB
on 2,562 nodes), about 17 MB per 1,000 nodes when every state is by time without a turning model (44 MB on 2,562
nodes) and about 42 MB per 1,000 arcs when every state is a turning one (210 MB on 5,024 arcs). The layout's default
limit of 100,000 nodes would give about 2.5 GB of states by length, or 1.7 GB by time; those figures are extrapolated,
not measured. The bound counts the states of all the graphs a router has searched together, so a router
used on several graphs holds at most the same number of states in total. ``max_states`` lowers the bound and 0 keeps no
search. A graph searched also holds, shared by every state made on it and as long as the graph lives, an index of 270 to
305 bytes per node (0.7 MB on 2,562 nodes), and once it is searched by time a table of about 210 bytes per arc (1.1 MB
on 5,024 arcs).

One simulated hour of the 100-AGV benchmark (``benchmarks/large_fleet.py``) asks the default router from 301 origins
whose requests can be continued, and a fastest router keeps 301 states by time there (its vehicles have no turning model
and a constant ``v_max``). A key that changes at every request makes a state per request, which fills the store to the
bound: limits that follow a draining battery (the default :class:`~simulatte.intralogistics.speed.TrapezoidalProfile`
does: its ``v_max`` is scaled by its battery degradation function of the level), and a profile without limits whose
battery level moves, each give a :class:`~simulatte.intralogistics.routing.FastestRouter` one state per origin and per
level, most of them never used again."""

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


class _Legs:
    """The arcs of a layout-built graph numbered in the order of ``graph.outgoing`` node by node, for the searches by
    time: the arcs leaving each node as ``(number, position of the target)``, and per number the positions of the
    source and the target, the length, the speed limit and the direction (``arc_direction`` of source and target). The
    number of an arc also stands for the state of the turning search at its target entered along it. It holds no
    reference to the graph."""

    __slots__ = ("directions", "leaving", "lengths", "limits", "sources", "targets")

    def __init__(self, graph: LayoutGraph, index: _Index) -> None:
        from simulatte.intralogistics.routing import arc_direction  # routing imports this module

        positions = index.positions
        leaving: list[tuple[tuple[int, int], ...]] = []
        sources: list[int] = []
        targets: list[int] = []
        lengths: list[float] = []
        limits: list[float | None] = []
        directions: list[float] = []
        for position, node in enumerate(index.nodes):
            numbered = []
            for target, arc in graph.outgoing(node):
                numbered.append((len(targets), positions[target]))
                sources.append(position)
                targets.append(positions[target])
                lengths.append(cast("float", arc.length))  # an arc's length is never None once it is constructed
                limits.append(arc.speed_limit)
                directions.append(arc_direction(node, target))
            leaving.append(tuple(numbered))
        self.leaving = tuple(leaving)
        self.sources, self.targets = tuple(sources), tuple(targets)
        self.lengths, self.limits, self.directions = tuple(lengths), tuple(limits), tuple(directions)


_LEGS: weakref.WeakKeyDictionary[LayoutGraph, _Legs] = weakref.WeakKeyDictionary()


def _legs(graph: LayoutGraph) -> _Legs:
    legs = _LEGS.get(graph)
    if legs is None:
        legs = _LEGS[graph] = _Legs(graph, _index(graph))
    return legs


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


class _NodeSearch:
    """Dijkstra over the nodes of a layout-built `graph` from `origin`, continued as far as each destination needs: the
    loop shared by :class:`LengthSearch` and :class:`TimedSearch`, which differ only in what a leg costs
    (:meth:`_expand`) and in what :meth:`reach` returns.

    The best cost, the predecessor and whether it was popped are kept per node in arrays indexed by the node's position
    in ``graph.nodes``; the search holds no reference to the graph.
    """

    __slots__ = ("_best", "_heap", "_index", "_pending", "_popped", "_previous", "_start", "origin")

    def __init__(self, graph: LayoutGraph, origin: Node) -> None:
        index = _index(graph)
        start = index.positions.get(origin)
        if start is None:
            raise ValueError(f"node {origin.id!r} is not in the graph")
        size = len(index.nodes)
        self.origin = origin
        self._index = index
        self._start = start
        self._best = array("d", [math.inf]) * size
        self._best[start] = 0.0
        self._previous = array("i", [-1]) * size
        self._popped = bytearray(size)
        self._heap: list[tuple[float, str, int]] = [(0.0, origin.id, start)]
        self._pending = -1  # the last destination reached: popped, not yet expanded

    def _continue(self, target: int | None, context: Any) -> int:
        """Pop until the first pop of the node at `target` and return its position, or -1 when the heap runs out.

        The invariants this loop shares with :meth:`TurningSearch.reach` (a fix to one belongs in the other): pops in
        the order of the heap entries (cost, then node id); a destination is returned at its first pop and left as
        `_pending`, popped but not expanded, and expanded first when the search is continued; an entry of a node already
        popped was left behind by a cheaper one and is skipped; the search never pops beyond the destination asked.
        """
        heap, best, popped, expand = self._heap, self._best, self._popped, self._expand
        node, self._pending = self._pending, -1
        cost = best[node] if node >= 0 else 0.0
        while True:
            if node >= 0:  # the node popped last (or the destination of the last request): expand it
                expand(node, cost, context)
            while heap:
                cost, _, node = heappop(heap)
                if not popped[node]:  # else an entry left behind by a cheaper one, which was popped first
                    break
            else:
                return -1
            popped[node] = 1
            if node == target:
                self._pending = node
                return node

    def _expand(self, node: int, cost: float, context: Any) -> None:
        """Relax the arcs leaving the popped `node`, reached at `cost`, with what :meth:`_continue` was given."""
        ...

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


class LengthSearch(_NodeSearch):
    """Dijkstra by arc length from `origin` over a layout-built `graph`, continued as far as each destination needs.

    :meth:`reach` answers what ``shortest_path(graph, origin, destination)`` answers, the same node objects, with the
    cost of the path that the caller computes once per destination: the search keeps it, a float per node, for the next
    time the destination is asked. A popped node's path never changes afterwards, so the kept cost is the cost of the
    path every later answer gives.
    """

    __slots__ = ("_costs",)

    def __init__(self, graph: LayoutGraph, origin: Node) -> None:
        super().__init__(graph, origin)
        self._costs = array("d", [math.nan]) * len(self._index.nodes)  # NaN: no cost computed yet

    def reach(
        self, destination: Node, cost_of: Callable[[tuple[Node, ...]], float]
    ) -> tuple[tuple[Node, ...], float] | None:
        """The path of least summed arc length from the origin to `destination` and ``cost_of(path)``, or None when
        there is none (a node outside the graph included, which pops every node); ties break by node id.

        `cost_of` is called the first time a destination is answered (the origin included) and its float is kept and
        returned for that destination afterwards. A cost that is NaN is not kept: it is computed again at the next
        request. A `cost_of` that raises keeps nothing."""
        origin = self.origin
        if origin == destination:
            target = self._start
            path: tuple[Node, ...] = (origin,)
        else:
            target = self._index.positions.get(destination)
            if target is None or not self._popped[target]:
                target = self._continue(target, None)
                if target < 0:
                    return None
            path = self._path(target)
        costs = self._costs
        cost = costs[target]
        if cost != cost:  # NaN: not computed yet
            cost = costs[target] = cost_of(path)
        return path, cost

    def _expand(self, node: int, cost: float, context: Any) -> None:
        best, previous, heap = self._best, self._previous, self._heap
        ids = self._index.ids
        for neighbor, length in self._index.arcs[node]:
            new_cost = cost + length
            if new_cost < best[neighbor]:
                best[neighbor] = new_cost
                previous[neighbor] = node
                heappush(heap, (new_cost, ids[neighbor], neighbor))


class TimedSearch(_NodeSearch):
    """Dijkstra by the time of each leg from `origin` over a layout-built `graph`, without a turning model, continued
    as far as each destination needs: the search of :class:`~simulatte.intralogistics.routing.FastestRouter` for a
    vehicle whose turns cost nothing.

    :meth:`reach` answers what ``shortest_path(graph, origin, destination, weight=...)`` answers with the leg times of
    `timing`, the request's :class:`~simulatte.intralogistics.routing._Timing`: the path and the cost accumulated at its
    pop. A leg is timed when its source is expanded, which happens once, by the timing of the request that continues
    the search there; so the search may be continued for a request only if its legs are timed as those of the request
    that started it (the router's key says when). `agv_type`, if given, is only kept alive: the key of a state made for
    a vehicle without limits holds the identity of its type, which must not be reused while the state is kept.
    """

    __slots__ = ("_legs", "agv_type")

    def __init__(self, graph: LayoutGraph, origin: Node, agv_type: object = None) -> None:
        super().__init__(graph, origin)
        self.agv_type = agv_type
        self._legs = _legs(graph)

    def reach(self, destination: Node, timing: _Timing) -> tuple[tuple[Node, ...], float] | None:
        """The path of least time from the origin to `destination` and its time, or None when there is none (a node
        outside the graph included, which pops every node); ties break by node id. A leg timed by `timing` that raises
        leaves the search half expanded: it must then be discarded."""
        origin = self.origin
        if origin == destination:
            return (origin,), 0.0
        target = self._index.positions.get(destination)
        if target is None or not self._popped[target]:
            target = self._continue(target, timing)
            if target < 0:
                return None
        return self._path(target), self._best[target]  # the best cost of a popped node is the cost at its pop

    def _expand(self, node: int, cost: float, context: _Timing) -> None:
        best, previous, heap = self._best, self._previous, self._heap
        ids = self._index.ids
        legs = self._legs
        lengths, limits, time_of = legs.lengths, legs.limits, context.time_of
        for arc, neighbor in legs.leaving[node]:
            new_cost = cost + time_of(lengths[arc], limits[arc])[0]
            if new_cost < best[neighbor]:
                best[neighbor] = new_cost
                previous[neighbor] = node
                heappush(heap, (new_cost, ids[neighbor], neighbor))


class TurningSearch:
    """Dijkstra by time over the states (node, node the entering arc came from) from `origin` over a layout-built
    `graph`, continued as far as each destination needs: the search of
    :class:`~simulatte.intralogistics.routing.FastestRouter` for a vehicle with a turning model, entering the origin
    with `heading` (None: unknown).

    :meth:`reach` answers what ``_Timing.search`` answers with the leg and turn times of `timing`, the request's
    :class:`~simulatte.intralogistics.routing._Timing`: the path of the first state popped at the destination and the
    cost at its pop, or, when that walk returns to a node (a turn time made a loop pay), the walk cut to a simple path
    and re-costed as ``_Timing.path_cost`` costs it. Ties break by cost, then node id, then the id of the node the
    entering arc came from (``""`` at the origin).

    A state is the number of the arc that entered its node (the origin's state is the number after the last arc), so
    the best cost, the predecessor and whether it was popped are kept per arc, and per node the first state popped
    there. The time and the speed cap of each leg are kept once timed: a leg is timed when a state at its source is
    expanded, by the timing of the request that continues the search there, and turns are priced by that timing at
    each expansion. So the search may be continued for a request only if its legs and turns are timed as those of the
    request that started it (the router's key says when). `agv_type`, if given, is only kept alive, as for
    :class:`TimedSearch`.
    """

    __slots__ = (
        "_best",
        "_caps",
        "_first",
        "_heap",
        "_index",
        "_legs",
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

    def __init__(self, graph: LayoutGraph, origin: Node, heading: float | None, agv_type: object = None) -> None:
        index = _index(graph)
        start = index.positions.get(origin)
        if start is None:
            raise ValueError(f"node {origin.id!r} is not in the graph")
        legs = _legs(graph)
        count = len(legs.targets)  # the arcs; the origin's state is `count`
        self.origin = origin
        self.heading = heading
        self.agv_type = agv_type
        self._index = index
        self._legs = legs
        self._start = start
        self._best = array("d", [math.inf]) * (count + 1)
        self._best[count] = 0.0
        self._previous = array("i", [-1]) * (count + 1)
        self._popped = bytearray(count + 1)
        self._first = array("i", [-1]) * len(index.nodes)  # per node, the first state popped there
        self._times = array("d", [0.0]) * count  # per arc, the time and the speed cap of the leg, once timed
        self._caps = array("d", [0.0]) * count
        self._timed = bytearray(count)
        self._heap: list[tuple[float, str, str, int]] = [(0.0, origin.id, "", count)]
        self._pending = -1  # the state that reached the last destination: popped, not yet expanded

    def reach(self, destination: Node, timing: _Timing) -> tuple[tuple[Node, ...], float] | None:
        """The least-time walk from the origin to `destination` cut to a simple path, and its time; None when there is
        none (a node outside the graph included, which pops every state). A leg or a turn priced by `timing` that
        raises leaves the search half expanded: it must then be discarded."""
        origin = self.origin
        if origin == destination:
            return (origin,), 0.0
        first = self._first
        target = self._index.positions.get(destination)
        if target is not None and first[target] >= 0:
            return self._answer(first[target], timing)
        heap, best, previous, popped = self._heap, self._best, self._previous, self._popped
        times, caps, timed = self._times, self._caps, self._timed
        ids = self._index.ids
        legs = self._legs
        leaving, sources, targets = legs.leaving, legs.sources, legs.targets
        lengths, limits, directions = legs.lengths, legs.limits, legs.directions
        time_of, turn_from = timing.time_of, timing.turn_from
        count, start = len(targets), self._start
        # The invariants this loop shares with `_NodeSearch._continue` (a fix to one belongs in the other): pops in the
        # order of the heap entries (cost, then node id, here then the id of the node before); a destination is
        # returned at its first pop and left as `_pending`, popped but not expanded, and expanded first when the search
        # is continued; an entry of a state already popped was left behind by a cheaper one and is skipped; the search
        # never pops beyond the destination asked.
        state, self._pending = self._pending, -1
        cost = best[state] if state >= 0 else 0.0
        while True:
            if state >= 0:  # the state popped last (or the one that reached the last destination): expand it
                if state == count:
                    node, before, entering, cap_in = start, -1, self.heading, None
                else:
                    node, before, entering, cap_in = targets[state], sources[state], directions[state], caps[state]
                node_id = ids[node]
                for arc, neighbor in leaving[node]:
                    if neighbor == before:
                        continue  # no simple route goes back to the node it came from
                    if not timed[arc]:
                        times[arc], caps[arc] = time_of(lengths[arc], limits[arc])
                        timed[arc] = 1
                    new_cost = cost + (turn_from(entering, directions[arc], cap_in, caps[arc]) + times[arc])
                    if new_cost < best[arc]:
                        best[arc] = new_cost
                        previous[arc] = state
                        heappush(heap, (new_cost, ids[neighbor], node_id, arc))
            while heap:
                cost, _, _, state = heappop(heap)
                if not popped[state]:  # else an entry left behind by a cheaper one, which was popped first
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

    def _answer(self, state: int, timing: _Timing) -> tuple[tuple[Node, ...], float]:
        """The walk to the popped `state` and its cost, cut and re-costed if it returns to a node."""
        legs = self._legs
        targets = legs.targets
        count, previous = len(targets), self._previous
        positions = []
        reached = state
        while reached != count:
            positions.append(targets[reached])
            reached = previous[reached]
        positions.append(self._start)
        positions.reverse()
        nodes = self._index.nodes
        walk = (self.origin, *(nodes[position] for position in positions[1:]))
        if len(set(positions)) == len(positions):
            return walk, self._best[state]
        from simulatte.intralogistics.routing import _without_loops  # routing imports this module

        cut = _without_loops(walk)  # a perverse turn time made a loop pay: cut it, as a route is simple
        # its cost as `_Timing.path_cost` computes it, from the legs this search timed (every leg of the cut walk is one
        # of the walk's legs, which were timed when they were relaxed)
        index = self._index.positions
        cost, entering, cap_in = 0.0, self.heading, None
        for u, v in zip(cut, cut[1:]):
            target = index[v]
            arc = next(arc for arc, neighbor in legs.leaving[index[u]] if neighbor == target)
            cap = self._caps[arc]
            direction = legs.directions[arc]
            cost += timing.turn_from(entering, direction, cap_in, cap) + self._times[arc]
            entering, cap_in = direction, cap
        return cut, cost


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
        """The state of `key` on `graph`, made by `make` if there is none; it is now the most recently used."""
        state = self.take(graph, key)
        if state is None:
            state = make()
        self.put(graph, key, state)
        return state

    def take(self, graph: LayoutGraph, key: Hashable) -> S | None:
        """The state of `key` on `graph`, taken out of the store, or None if there is none."""
        if self._collected:
            self._drop_collected()
        token = self._tokens.get(graph)
        return None if token is None else self._states.pop((token, key), None)

    def put(self, graph: LayoutGraph, key: Hashable, state: S) -> None:
        """Keep `state` as that of `key` on `graph`, the most recently used, in place of any other; the least recently
        used state is discarded beyond the bound. A bound of 0 keeps nothing."""
        if self._max_states == 0:
            return
        if self._collected:
            self._drop_collected()
        entry = (self._token(graph), key)
        states = self._states
        states.pop(entry, None)
        states[entry] = state
        if len(states) > self._max_states:
            states.popitem(last=False)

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


def continued(
    states: SearchStates[Any], graph: LayoutGraph, key: Hashable, make: Callable[[], T], ask: Callable[[T], R]
) -> R:
    """What `ask` answers from the state of `key` on `graph` in `states` (made by `make` if there is none); `ask`
    continues the state for one request.

    The state is out of the store while `ask` runs, which can call user code (the timing's callables): a request that
    this code makes of the same router under the same key searches on a state of its own, never on the one being
    continued. The state goes back to the store, as the most recently used, only when `ask` returns. A state whose
    continuation raised may be half relaxed: it is not put back, so it is discarded before the exception leaves, and the
    next request searches from the start."""
    state = states.take(graph, key)
    if state is None:
        state = make()
    answer = ask(state)
    states.put(graph, key, state)
    return answer
