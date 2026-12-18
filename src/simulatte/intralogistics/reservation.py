"""The traffic controller that enforces occupancy with claims.

An AGV asks :class:`ReservationController` for a :class:`~simulatte.intralogistics.network.Claim` and gets all of it or
waits. The controller orders pending claims by priority and request counter behind the fairness gate and grants
those that are admissible. Its :class:`~simulatte.intralogistics.traffic_holdings.HoldingsLedger` keeps the
holdings of every resource, frees them on release and records them in the entities: each segment, zone and
corridor is an entity (``segment``, ``zone``, in :mod:`~simulatte.intralogistics.traffic_entities`); nodes record their
holders in the existing ``node`` entities. ``traffic.reserved`` and ``traffic.released`` carry every change of that
state.

An AGV that stops on a pending claim opens a wait (``traffic.wait_started``). The controller then asks idle blockers
to make way, looks for a deadlock among the waiting AGVs and asks the policy how the AGV reacts, staging the first
reaction that the travel's hooks accept; reviews follow on a timer only while the network
changes.
"""

from __future__ import annotations

import math
from bisect import insort
from dataclasses import dataclass
from typing import TYPE_CHECKING, NoReturn, cast

from simulatte._wire import FrozenMap, freeze
from simulatte.events import Deltas
from simulatte.failures import Diagnosis, fail
from simulatte.intralogistics.control import coordinator_of
from simulatte.layout.binding import graph_input, pending
from simulatte.intralogistics.events import (
    TrafficDeadlock,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
)
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.network import Claim, ClaimItem, Corridor, Segment, TrafficNetwork, Zone
from simulatte.intralogistics.lanes import live_lanes
from simulatte.intralogistics.traffic import (
    Blocker,
    ClaimRequest,
    Disposition,
    GaveUp,
    GiveUp,
    Granted,
    KeepWaiting,
    Passing,
    Reroute,
    Rerouted,
    StayIdle,
    SteppedAside,
    TrafficWait,
    count_traffic,
    counter_deltas,
)
from simulatte.intralogistics.traffic_entities import SegmentBinding, ZoneBinding
from simulatte.intralogistics.traffic_holdings import HoldingsLedger, extent, no_length
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy
from simulatte.intralogistics.traffic_view import ReservationView

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator, Sequence

    from simpy.events import Timeout

    from simulatte.environment import Environment
    from simulatte.layout.network import ResolvedNetwork
    from simulatte.layout.refs import GraphRef
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.coordinator import Coordinator
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.graph import LayoutGraph
    from simulatte.intralogistics.network import Resource
    from simulatte.intralogistics.traffic import Reaction, TrafficPolicy, WaitHooks

__all__ = ["ReservationController", "SegmentBinding", "ZoneBinding"]


@dataclass(eq=False)
class _Pending:
    """A pending claim: the request (with its full claim), its queue key and, once the AGV stopped, its wait.

    What the claim still needs is determined from the current holdings whenever it is tested.
    """

    request: ClaimRequest
    key: tuple[float, int]  # (-priority, request counter)
    stopped: bool = False  # the wait is open
    yielding: bool = False  # set by deadlock detection; the gate skips yielding claims
    since: float = 0.0
    node: str = ""  # the next node, as in traffic.wait_started
    reviews: int = 0
    timer: Timeout | None = None  # the scheduled review
    seen: int = 0  # the change count at the opening of the wait or at its last review
    dormant: float | None = None  # the delay of a review that waits for the next grant or release
    stuck: bool = False  # traffic.wait_stuck was emitted

    @property
    def agv(self) -> AGV:
        return self.request.agv

    @property
    def priority(self) -> float:
        return -self.key[0]


class ReservationController:
    """Traffic controller that grants claims all or nothing and enforces the occupancy of nodes, segments, zones and
    corridors.

    Construct it before the layout is prepared, and give it to each fleet as `traffic_controller`. Fleets register
    before activation and their vehicle types must have a ``length``. At activation the controller derives its
    resources from the network (node capacities, segments, zones, corridors, dead-end branches) and logs the
    network's warnings once. The traffic reference page states how each is derived and the rules of claims, waits
    and deadlocks.

    Attributes:
        ledger: A :class:`~simulatte.intralogistics.traffic_holdings.HoldingsLedger` that records who holds what.
            Read it freely; only the controller changes it.
        view: The read-only :class:`~simulatte.intralogistics.traffic.TrafficView` of the network and its traffic.

    Args:
        env: The environment.
        graph: The handle of the network, ``env.layout.graph()``.
        node_capacity: The capacity of a node that declares none.
        derive_corridors: Whether single-lane stretches between junctions become corridors, which vehicles enter in one
            direction at a time.
        hold_back_dead_ends: Whether a vehicle is held back from a dead-end branch that another vehicle occupies.
        policy: How a waiting vehicle reacts. Defaults to
            :class:`~simulatte.intralogistics.traffic_policy.StandardTrafficPolicy`.
        priority_fn: The priority of a vehicle's claims, higher first; 0 for every vehicle by default. It must be a pure
            function of the model's state; how many times it is called is not specified.
        no_corridor: Ids of nodes to leave out of corridor derivation.
        passing_speed: The speed, in metres per unit of simulation time, at which a vehicle passes an oncoming one on a
            segment that opposite traffic may pass on. When the controller grants a claim with such a segment that
            another vehicle holds in the opposite direction, the grant carries a :class:`Passing` for the segment,
            whose stretch is the mean of the two vehicles' length plus gap, at most the segment's length; the default
            None applies no passing speed.

    Raises:
        TypeError: `no_corridor` is a single string.
        ValueError: `passing_speed` is not positive and finite; at activation, an id of `no_corridor` is not a node
            of the graph.
    """

    controls_occupancy = True

    def __init__(
        self,
        *,
        env: Environment,
        graph: GraphRef,
        node_capacity: int = 1,
        derive_corridors: bool = True,
        hold_back_dead_ends: bool = True,
        policy: TrafficPolicy | None = None,
        priority_fn: Callable[[AGV], float] | None = None,
        no_corridor: Iterable[str] = (),
        passing_speed: float | None = None,
    ) -> None:
        if passing_speed is not None and not (math.isfinite(passing_speed) and passing_speed > 0):
            raise ValueError(f"passing_speed {passing_speed} must be positive and finite, or None")
        self._passing_speed = passing_speed
        self._env = env
        if isinstance(no_corridor, str):
            raise TypeError(f"no_corridor: give an iterable of node ids, not the string {no_corridor!r}")
        self._no_corridor: frozenset[str] = frozenset(no_corridor)
        self._graph, self._pending_graph = graph_input(env, graph, component="ReservationController")
        env.layout._register_manager(self)
        self._node_capacity = node_capacity
        self._capacities: dict[Node, int] = {}  # the network's, installed at binding
        self._zones: tuple[Zone, ...] = ()
        self._derive_corridors = derive_corridors
        self._hold_back_dead_ends = hold_back_dead_ends
        self._policy: TrafficPolicy = StandardTrafficPolicy() if policy is None else policy
        self._priority_fn: Callable[[AGV], float] = priority_fn or (lambda agv: 0.0)
        self._fleets: list[Fleet] = []
        self._network: TrafficNetwork | None = None
        self.ledger = HoldingsLedger(env)
        self._queue: list[_Pending] = []  # sorted by key
        self._pending: dict[AGV, _Pending] = {}
        self._counter = 0
        self._changes = 0  # grants, releases and ends of a state that blocked a claim: a review is due after one
        self._revision = 0  # changes of the queue and of the holdings: the view's count of pending claims lives by it
        self.view = ReservationView(self)
        self._coordinator: Coordinator | None = None  # told of each release; found at activation
        env.on_activate(self._finalize)

    # Layout and finalization

    @property
    def graph(self) -> LayoutGraph:
        """The graph of the network; available once the layout is prepared."""
        if self._pending_graph is not None:
            pending(self, "graph")
        assert self._graph is not None
        return self._graph

    def _install_layout_graph(self, network: ResolvedNetwork) -> None:
        self._graph = network.graph
        self._pending_graph = None
        self._capacities = {node: capacity for node, capacity in network.capacities.items() if capacity is not None}
        self._zones = tuple(network.zones)

    @property
    def network(self) -> TrafficNetwork:
        """The traffic network; available once the environment is activated."""
        if self._network is None:
            raise RuntimeError("the traffic network is built at activation; activate the environment first")
        return self._network

    def _finalize(self) -> None:
        facilities: dict[str, tuple[Node, int]] = {}  # by entity id: a facility shared by two fleets counts once
        for fleet in self._fleets:
            for area in fleet.parking_areas:
                facilities[area.id] = (area.node, area.capacity)
            for station in fleet.charging_stations:
                facilities[station.id] = (station.node, station.n_slots)
        facility_capacities: dict[Node, int] = {}
        for node, capacity in facilities.values():
            facility_capacities[node] = facility_capacities.get(node, 0) + capacity
        named = self._no_corridor_nodes()  # checked whatever the corridors
        network = TrafficNetwork(
            self.graph,
            node_capacity=self._node_capacity,
            capacities=self._capacities,
            facility_capacities=facility_capacities,
            zones=self._zones,
            derive_corridors=self._derive_corridors,
            hold_back_dead_ends=self._hold_back_dead_ends,
            no_corridor=frozenset(live_lanes(self._env)) | named if self._derive_corridors else (),
        )
        env = self._env
        for warning in network.warnings:
            env.warning(warning, component="ReservationController")
        self.ledger.build(network)
        self._network = network
        self._coordinator = coordinator_of(env)  # built before activation, if at all

    def _no_corridor_nodes(self) -> frozenset[Node]:
        """The nodes of ``no_corridor``; ``ValueError`` naming the ids that are not nodes of the graph. With the nodes
        of the live lanes they are the nodes no corridor is derived over."""
        by_id = {node.id: node for node in self.graph.nodes}
        unknown = sorted(self._no_corridor - by_id.keys())
        if unknown:
            raise ValueError(f"no_corridor: {', '.join(map(repr, unknown))} not a node of the graph")
        return frozenset(by_id[node_id] for node_id in self._no_corridor)

    # Protocol

    def register_fleet(self, fleet: Fleet) -> None:
        """Take the vehicles and facilities of `fleet` into account. A ``Fleet`` built with this controller calls it.

        Args:
            fleet: A fleet of the environment, registered before activation.

        Raises:
            RuntimeError: The environment is already activated.
            ValueError: A vehicle type of the fleet has no ``length``.
        """
        if self._network is not None:
            raise RuntimeError("register_fleet: the traffic network is already built; register before activation")
        for agv in fleet.vehicles:
            if agv.agv_type.length is None:
                raise ValueError(no_length(agv.agv_type))
        self._fleets.append(fleet)

    def place(self, agv: AGV, node: Node) -> None:
        """Hold `node` and every zone and corridor containing it for `agv`.

        Args:
            agv: The vehicle placed.
            node: The node it stands on.

        Raises:
            RuntimeError: The node, a zone or a corridor is full; the error names it and its capacity.
            ValueError: The vehicle's type has no length.
        """
        extent(agv)
        network = self.network
        ledger = self.ledger
        items = [ClaimItem(container) for container in ledger.containers_at(node)]
        items = [item for item in (*items, ClaimItem(node)) if not ledger.holds(agv, item)]
        for item in items:
            if ledger.blockers(agv, item):
                resource = item.resource
                capacity = network.capacity(resource) if isinstance(resource, Node) else cast(Zone, resource).capacity
                raise RuntimeError(
                    f"cannot place {agv.id} at node {node.id}: {resource.id} is fully reserved (capacity {capacity})"
                )
        ledger.place(agv)
        self._take(agv, items)
        self._scan()

    def next_claim(self, agv: AGV, route: Sequence[Node], index: int) -> Claim:
        """The claim that starts at leg `index` of `route`.

        Args:
            agv: The travelling vehicle.
            route: The nodes of its route.
            index: The index of the leg the claim starts at.

        Returns:
            The resources the vehicle needs to go on from there.
        """
        return self.network.claim(route, index)

    def request(self, agv: AGV, claim: Claim, hooks: WaitHooks) -> ClaimRequest:
        """Ask for `claim` on behalf of `agv`.

        What the vehicle already holds is dropped from the claim, except a corridor or a segment held in another
        direction, which is claimed again. If nothing is left the request is granted at once.

        Args:
            agv: The travelling vehicle.
            claim: The resources it asks for.
            hooks: What the controller calls while the vehicle waits.

        Returns:
            The request; its event succeeds with ``Granted`` at the grant.

        Raises:
            RuntimeError: The vehicle already has a pending request. The queue is unchanged.
            ValueError: The vehicle's type has no length. The queue is unchanged.
        """
        extent(agv)
        if agv in self._pending:
            raise RuntimeError(f"{agv.id} already has a pending traffic request")
        items = tuple(dict.fromkeys(claim.items))
        if len(items) < len(claim.items):
            claim = Claim(items, claim.legs)
        request = ClaimRequest(agv, claim, hooks, self._env.event())
        if not self.ledger.needed(agv, claim):
            request.event.succeed(Granted())
            return request
        waiting = _Pending(request, (-self._priority_fn(agv), self._counter))
        self._counter += 1
        self._revision += 1
        insort(self._queue, waiting, key=lambda claim: claim.key)
        self._pending[agv] = waiting
        self._scan()
        return request

    def stopped(self, request: ClaimRequest) -> None:
        """Open the wait of `request`, whose vehicle is now at rest.

        Emits ``traffic.wait_started``, asks idle blockers to make way, and runs deadlock detection, which fails the
        run for a deadlock that no reaction breaks. When the wait is still open, the policy is asked how the vehicle
        reacts. Nothing happens unless the request is still pending.

        Args:
            request: The pending request of the vehicle that stopped.
        """
        self._stop(request)
        self._check_asleep()

    def _stop(self, request: ClaimRequest) -> None:
        """:meth:`stopped` without the check of the waits with no review left."""
        agv = request.agv
        waiting = self._pending.get(agv)
        if waiting is None or waiting.request is not request or waiting.stopped:
            return
        waiting.stopped = True
        waiting.since = float(self._env.now)
        waiting.seen = self._changes
        route = request.hooks.route()
        node = route[1] if len(route) > 1 else agv.current_node
        assert node is not None
        waiting.node = node.id
        blockers = self._blocking(waiting)
        needed = self.ledger.needed(agv, request.claim)
        agv._open_wait(waiting.since, waiting.node, needed, blockers)  # vehicle state, observed or not
        counted = count_traffic("waits", (agv,))  # the fleet's counter, observed or not
        env = self._env
        if env.wants(TrafficWaitStarted):
            env.emit(
                TrafficWaitStarted(
                    agv=agv.id,
                    node=waiting.node,
                    resources=tuple(item.resource.id for item in needed),
                    blockers=tuple(blocker.agv.id for blocker in blockers),
                    reason="occupied",
                    deltas=counter_deltas(Deltas.build().set(agv.id, "wait", agv.wait), "waits", counted).done(),
                )
            )
        self._make_way(self._wait(waiting, blockers))
        self._detect()
        if self._pending.get(agv) is not waiting:
            return
        kept = self._react(waiting, self._wait(waiting, self._blocking(waiting)))
        if kept is not None and kept.review_after is not None:
            self._schedule(waiting, kept.review_after)

    def idle(self, agv: AGV) -> None:
        """Ask the idle `agv` to make way for the open waits it blocks.

        The coordinator calls it for a vehicle that has become idle (the fleet does, when it has no coordinator), and
        the travel executor when a vehicle's run stalls. An idle vehicle's fleet is asked once, with the policy's
        ``make_way_target`` for the first wait in request order. When the vehicle does not move, each of those waits
        is checked for the stuck condition now.

        Args:
            agv: The vehicle that came to rest.
        """
        self._idle(agv)
        self._check_asleep()

    def _idle(self, agv: AGV) -> None:
        """:meth:`idle` without the check of the waits with no review left."""
        waits = self._waits_blocked_by(agv)
        if not waits:
            return
        fleet = agv.fleet
        first = waits[0]
        if fleet is not None and self.view.disposition(agv) is Disposition.IDLE:
            target = self._policy.make_way_target(agv, self._wait(first, self._blocking(first)), self.view)
            if not isinstance(target, StayIdle) and fleet.make_way(
                agv, target, concerned=tuple(waiting.agv for waiting in waits)
            ):
                return
        for waiting in waits:
            self._report_stuck(waiting, self._blocking(waiting))

    def _waits_blocked_by(self, agv: AGV) -> list[_Pending]:
        """The open waits blocked by a resource `agv` holds, in request order."""
        return [
            waiting
            for waiting in sorted((waiting for waiting in self._queue if waiting.stopped), key=lambda w: w.key[1])
            if any(
                agv in self.ledger.blockers(waiting.agv, item)
                for item in self.ledger.needed(waiting.agv, waiting.request.claim)
            )
        ]

    def withdraw(self, request: ClaimRequest) -> None:
        """Cancel `request` if it is still pending; an open wait ends with ``interrupted``.

        Args:
            request: The request to cancel.
        """
        self._withdraw(request)
        self._check_asleep()

    def _withdraw(self, request: ClaimRequest) -> None:
        """:meth:`withdraw` without the check of the waits with no review left."""
        waiting = self._pending.get(request.agv)
        if waiting is None or waiting.request is not request:
            return
        self._dequeue(waiting)
        self._end_wait(waiting, "interrupted")
        self._scan()

    def release(self, agv: AGV, resources: Collection[Resource]) -> None:
        """Free the given resources that `agv` holds, and each zone or corridor whose last held member goes with them.

        Resources the vehicle does not hold are ignored, and so is a zone or corridor of which it keeps a member.
        Three containers stay: one held ahead of entry, one named by the vehicle's pending claim, and a corridor left
        onto a port the vehicle still holds, which then goes with that port. Each release is told to the
        environment's coordinator (``Coordinator.released``).

        Args:
            agv: The vehicle that holds them.
            resources: The nodes and segments to free.
        """
        self._drop(agv, self.ledger.releasing(agv, resources, self._named(agv)))

    def retain(self, agv: AGV, resources: Collection[Resource]) -> None:
        """Free everything `agv` holds except `resources`.

        Also kept are the zones and corridors containing one of them, those its pending claim names, and a corridor
        with an exit record whose port is kept, unless the vehicle rests on that port and its capacity is above 1.

        Args:
            agv: The vehicle.
            resources: The nodes and segments it keeps.
        """
        self._drop(agv, self.ledger.retaining(agv, resources, self._named(agv)))

    def cleared(self, agv: AGV, resources: Collection[Resource]) -> None:
        """End the both-directions state of the resources the body of `agv` no longer lies on.

        The vehicle still holds them and nothing is released; resources without that state are ignored. The end
        counts as a change for the waiting vehicles only when the state made a pending claim inadmissible at this
        instant.

        Args:
            agv: The vehicle that arrived.
            resources: The resources its body has left.
        """
        ledger = self.ledger
        ending = {resource for resource in resources if agv in ledger.both_directions(resource)}
        if not ending:
            return
        blocked = [
            (waiting.agv, item)
            for waiting in self._queue
            for item in ledger.needed(waiting.agv, waiting.request.claim)
            if item.resource in ending and agv in ledger.blockers(waiting.agv, item)
        ]
        ledger.end_both_directions(agv, ending)
        if self._coordinator is not None:
            self._coordinator.released(agv, ending)
        if any(agv not in ledger.blockers(claimant, item) for claimant, item in blocked):
            self._changes += 1
            self._scan()

    def _named(self, agv: AGV) -> set[Resource]:
        """The resources named by the pending claim of `agv`, if any."""
        waiting = self._pending.get(agv)
        return set() if waiting is None else {item.resource for item in waiting.request.claim.items}

    # Admission

    def _gating(
        self,
        agv: AGV,
        items: Iterable[ClaimItem],
        earlier: Iterable[_Pending],
        among: Collection[AGV] | None = None,
    ) -> Iterator[tuple[_Pending, ClaimItem]]:
        """The earlier pending claims whose fairness gate holds the claim of `items` by `agv`, each with the
        item it is gated on.

        A claim is gated on a segment or corridor ``r`` it names, and that its AGV does not hold, when an earlier,
        non-yielding claim names ``r``, is inadmissible on ``r``, and each of its other resources is admissible or
        blocked only by holders of ``r``. With `among`, only the holdings of those AGVs exist.
        """
        others = [
            (claim, self.ledger.needed(claim.agv, claim.request.claim)) for claim in earlier if not claim.yielding
        ]
        for item in items:
            resource = item.resource
            if not isinstance(resource, (Segment, Corridor)):
                continue
            holders = self.ledger.holders(resource)
            if agv in holders:
                continue
            for other, needed in others:
                mine = next((own for own in needed if own.resource == resource), None)
                if mine is None or not self.ledger.blockers(other.agv, mine, among):
                    continue
                if all(
                    all(blocker in holders for blocker in self.ledger.blockers(other.agv, own, among))
                    for own in needed
                    if own is not mine
                ):
                    yield other, item

    def _gated(
        self,
        agv: AGV,
        items: Iterable[ClaimItem],
        earlier: Iterable[_Pending],
        among: Collection[AGV] | None = None,
    ) -> bool:
        """Whether the claim of `items` by `agv` is held by the fairness gate of an earlier pending claim."""
        return next(self._gating(agv, items, earlier, among), None) is not None

    def _admissible(self, agv: AGV, claim: Claim) -> bool:
        """Admission and gate for `claim`, as for a new request of `agv`."""
        items = self.ledger.needed(agv, claim)
        if any(self.ledger.blockers(agv, item) for item in items):
            return False
        key = (-self._priority_fn(agv), self._counter)
        earlier = [waiting for waiting in self._queue if waiting.key < key and waiting.agv is not agv]
        return not self._gated(agv, items, earlier)

    def _scan(self) -> None:
        """Grant, in queue order, every pending claim that is admissible and not gated, until none is."""
        granted = True
        while granted:
            granted = False
            earlier: list[_Pending] = []
            for waiting in list(self._queue):
                agv = waiting.agv
                items = self.ledger.needed(agv, waiting.request.claim)
                if any(self.ledger.blockers(agv, item) for item in items) or self._gated(agv, items, earlier):
                    earlier.append(waiting)
                    continue
                self._dequeue(waiting)
                self._end_wait(waiting, "granted")
                passings = self._passings(agv, items) if self._passing_speed is not None else ()
                self._take(agv, items)
                waiting.request.event.succeed(Granted(passings))
                granted = True
        for waiting in self._queue:  # dormant waits are reviewed once the network has changed
            if waiting.dormant is not None and waiting.seen != self._changes:
                delay, waiting.dormant = waiting.dormant, None
                waiting.seen = self._changes  # the wake-up consumes the change
                self._schedule(waiting, delay)

    def _passings(self, agv: AGV, items: Sequence[ClaimItem]) -> tuple[Passing, ...]:
        """The passes `agv` makes on the segments of `items`, in claim order, given the holdings before the grant.

        On a segment that opposite traffic may pass on, the stretch is the mean of the two vehicles' length plus gap, at
        most the segment's length; the largest over the holders in the opposite direction counts.
        """
        assert self._passing_speed is not None
        found: list[Passing] = []
        own = extent(agv)
        for item in items:
            segment = item.resource
            if not isinstance(segment, Segment) or not segment.passing:
                continue
            stretch = max(
                (
                    min(segment.length, (own + extent(holder)) / 2)
                    for holder in self.ledger.holders(segment)
                    if holder is not agv and self.ledger.direction(segment, holder) != item.direction
                ),
                default=0.0,
            )
            if stretch > 0:
                found.append(Passing(segment, stretch, self._passing_speed))
        return tuple(found)

    # Waits, reviews and deadlocks

    def _blocking(self, waiting: _Pending) -> tuple[Blocker, ...]:
        """The blockers of a pending claim: the AGVs whose holdings make one of its resources inadmissible, by the
        claim's resource order and then grant order, followed by the AGVs whose earlier claims gate it."""
        agv = waiting.agv
        items = self.ledger.needed(agv, waiting.request.claim)
        found: dict[AGV, dict[Resource, None]] = {}
        for item in items:
            for holder in self.ledger.blockers(agv, item):
                found.setdefault(holder, {})[item.resource] = None
        earlier = self._queue[: self._queue.index(waiting)]
        for gate, item in self._gating(agv, items, earlier):
            found.setdefault(gate.agv, {})[item.resource] = None
        view = self.view
        return tuple(Blocker(holder, view.disposition(holder), tuple(resources)) for holder, resources in found.items())

    def _wait(self, waiting: _Pending, blockers: tuple[Blocker, ...]) -> TrafficWait:
        """The policy's picture of an open wait."""
        hooks = waiting.request.hooks
        return TrafficWait(
            agv=waiting.agv,
            claim=waiting.request.claim,
            since=waiting.since,
            blockers=blockers,
            reviews=waiting.reviews,
            route=tuple(hooks.route()),
            loaded=hooks.loaded(),
            resolutions=hooks.resolutions(),
            priority=waiting.priority,
            give_ups=hooks.give_ups(),
        )

    def _make_way(self, wait: TrafficWait) -> None:
        """Ask each idle blocker of a fleet to move out of the way, once; a blocker for which the policy
        answers ``StayIdle()`` is not asked, as if its fleet refused."""
        view = self.view
        for blocker in wait.blockers:
            agv = blocker.agv
            if blocker.disposition is not Disposition.IDLE or agv.fleet is None:
                continue
            target = self._policy.make_way_target(agv, wait, view)
            if isinstance(target, StayIdle):
                continue
            concerned = (wait.agv, *(other for other in view.waiting_on(agv) if other is not wait.agv))
            agv.fleet.make_way(agv, target, concerned=concerned)

    def _react(self, waiting: _Pending, wait: TrafficWait) -> KeepWaiting | None:
        """Try the reactions of ``on_blocked`` in order: None when one was staged, otherwise the
        ``KeepWaiting`` that ended the sequence (``KeepWaiting()`` when it ran out)."""
        for reaction in self._policy.on_blocked(wait, self.view):
            if isinstance(reaction, KeepWaiting):
                return reaction
            if self._attempt(waiting, reaction, "blocked") is not None:
                self._scan()
                return None
        return KeepWaiting()

    def _attempt(self, waiting: _Pending, reaction: Reaction, cause: str) -> str | None:
        """Try `reaction` through the request's hooks; when they accept, end the wait and the request with the
        directive and return the ``traffic.deadlock`` action name. The caller scans."""
        hooks = waiting.request.hooks
        if isinstance(reaction, Reroute):
            staged = hooks.try_reroute(reaction.avoid, reaction.max_cost_ratio)
            action, reason, outcome = "reroute", "rerouted", Rerouted(cause)
        elif isinstance(reaction, GiveUp):
            staged = hooks.give_up(reaction.retry_after)
            action, reason, outcome = "give_up", "gave_up", GaveUp()
        else:
            assert not isinstance(reaction, KeepWaiting)
            staged = hooks.try_step_aside(reaction.target)
            action, reason, outcome = "step_aside", "stepped_aside", SteppedAside()
        if not staged:
            return None
        self._dequeue(waiting)
        self._end_wait(waiting, reason)
        waiting.request.event.succeed(outcome)
        return action

    def _schedule(self, waiting: _Pending, delay: float) -> None:
        """Schedule the next review of the wait `delay` from now."""
        timer = self._env.timeout(delay)
        timer.callbacks.append(lambda _: self._timed_review(waiting))
        waiting.timer = timer

    def _timed_review(self, waiting: _Pending) -> None:
        """The review of a timer, then the check of the waits with no review left (:meth:`_check_asleep`): the review
        may have staged a reaction that ended a gating claim, or have left a wait behind its own asleep."""
        self._review(waiting)
        self._check_asleep()

    def _review(self, waiting: _Pending) -> None:
        """A review: make way and ``on_blocked`` again, with the blockers recomputed before and after the make-way step.

        When it keeps waiting with a delay, the next review is scheduled if a grant or release happened since the
        previous review (or the opening, or the wake-up); otherwise the wait is dormant until the next one.
        """
        waiting.timer = None
        if self._pending.get(waiting.agv) is not waiting:  # the wait ended meanwhile
            return
        waiting.reviews += 1
        changed = waiting.seen != self._changes
        waiting.seen = self._changes
        self._make_way(self._wait(waiting, self._blocking(waiting)))
        if self._pending.get(waiting.agv) is not waiting:  # making way granted or withdrew the claim
            return
        wait = self._wait(waiting, self._blocking(waiting))  # a blocker that accepted a make-way move is moving now
        kept = self._react(waiting, wait)
        if kept is None:
            return
        if kept.review_after is not None:
            if changed:
                self._schedule(waiting, kept.review_after)
            else:
                waiting.dormant = kept.review_after
        self._report_stuck(waiting, wait.blockers)

    def _report_stuck(self, waiting: _Pending, blockers: tuple[Blocker, ...]) -> None:
        """Emit ``traffic.wait_stuck`` and log a warning, once per wait, when the wait is stuck; then do
        the same, at once, for the open waits behind it.

        A wait behind a reported one may be stuck now and have no review left to report it (it sleeps), so each report
        checks the open waits that its AGV blocks, in queue
        order, and so on along the chain. This is not a review: ``on_blocked`` is not called, no review is counted and
        no timer is scheduled.
        """
        todo: list[tuple[_Pending, tuple[Blocker, ...]]] = [(waiting, blockers)]
        while todo:
            current, current_blockers = todo.pop(0)
            if not self._report_one(current, current_blockers):
                continue
            agv = current.agv
            for behind in self._queue:
                if behind.stopped and not behind.stuck:
                    found = self._blocking(behind)
                    if any(blocker.agv is agv for blocker in found):
                        todo.append((behind, found))

    def _report_one(self, waiting: _Pending, blockers: tuple[Blocker, ...]) -> bool:
        """Report the wait if it is stuck and not reported yet; whether it was reported now."""
        if waiting.stuck:
            return False
        found = self._stuck(waiting, blockers)
        if found is None:
            return False
        waiting.stuck = True
        agv = waiting.agv
        counted = count_traffic("stuck_waits", (agv,))  # the fleet's counter, observed or not
        env = self._env
        if env.wants(TrafficWaitStuck):
            env.emit(
                TrafficWaitStuck(
                    agv=agv.id,
                    blockers=cast("FrozenMap", freeze(found)),
                    deltas=counter_deltas(Deltas.build(), "stuck_waits", counted).done(),
                )
            )
        named = ", ".join(f"{blocker} ({state})" for blocker, state in found.items())
        env.warning(f"wait of {agv.id} is stuck: blockers {named}", component="ReservationController")
        return True

    def _check_asleep(self) -> None:
        """Report the waits with no review left that are stuck ("Waits with no review left").

        Called once at the end of each controller entry that is not a plain grant or release (:meth:`stopped`,
        :meth:`withdraw`, :meth:`idle` and a review on its timer), which covers a wait that opens, a pending claim that
        ends without a grant (a withdrawal, a staged reaction), a gate that detection waives, an AGV that comes to rest
        or stalls, and the end of each review. The waits checked are the open ones that carry no report and have no
        review scheduled, except a wait that a review already scheduled will reach: a wait ahead of it, through waiting
        blockers whose waits carry no report, has a review scheduled, and that review's report reaches it
        (:meth:`_report_stuck`). A wait checked and stuck is reported as every report is, with the waits behind it; they
        are taken in queue order. This is not a review: ``on_blocked`` is not called, no review is counted, no timer is
        scheduled and nothing changes but the report.

        One pass: the blockers of the waits checked, and of every wait reached from them through waiting blockers, are
        computed once. A wait with no blocker, or with a blocker that is none of stalled, idle or waiting, is not stuck,
        and neither is a wait behind it; the waits left are stuck (:meth:`_stuck` agrees). Nothing is computed when no
        wait sleeps.
        """
        asleep = [waiting for waiting in self._queue if waiting.stopped and waiting.timer is None and not waiting.stuck]
        if not asleep:
            return
        blockers: dict[_Pending, tuple[Blocker, ...]] = {}
        behind: dict[_Pending, list[_Pending]] = {}  # the waits that have the key's AGV as a waiting blocker
        not_stuck: dict[_Pending, None] = {}  # a blocker that moves or serves, or no blocker; then the waits behind
        todo = list(asleep)
        while todo:
            current = todo.pop()
            if current in blockers:
                continue
            found = blockers[current] = self._blocking(current)
            if not found:
                not_stuck[current] = None
            for blocker in found:
                state = self._at_rest(blocker)
                if state is None:
                    not_stuck[current] = None
                elif state == "WAITING":
                    ahead = self._pending[blocker.agv]
                    behind.setdefault(ahead, []).append(current)
                    todo.append(ahead)
        self._behind_all(not_stuck, behind, lambda waiting: True)
        # The waits a scheduled review reaches: those with a timer, then the waits behind them, through waits that
        # carry no report (the report chain does not pass those).
        open_to_chain = {waiting: None for waiting in blockers if not waiting.stuck}
        reached = {waiting: None for waiting in open_to_chain if waiting.timer is not None}
        self._behind_all(reached, behind, open_to_chain.__contains__)
        for waiting in asleep:
            if not (waiting.stuck or waiting in not_stuck or waiting in reached):
                self._report_stuck(waiting, blockers[waiting])

    @staticmethod
    def _behind_all(
        marked: dict[_Pending, None], behind: dict[_Pending, list[_Pending]], admits: Callable[[_Pending], bool]
    ) -> None:
        """Add to `marked`, in place, every wait behind a marked one that `admits` accepts, and so on."""
        todo = list(marked)
        while todo:
            for waiting in behind.get(todo.pop(), ()):
                if waiting not in marked and admits(waiting):
                    marked[waiting] = None
                    todo.append(waiting)

    @staticmethod
    def _at_rest(blocker: Blocker) -> str | None:
        """How the stuck rule sees `blocker`: ``STALLED`` for an AGV whose motion is stalled, else its
        disposition name when it is idle or waiting; None when it moves or serves."""
        motion = blocker.agv.motion
        if motion is not None and motion.get("stalled"):
            return "STALLED"
        if blocker.disposition in (Disposition.IDLE, Disposition.WAITING):
            return blocker.disposition.name
        return None

    def _stuck(self, waiting: _Pending, blockers: tuple[Blocker, ...]) -> dict[str, str] | None:
        """The disposition of each of the given blockers of `waiting` by AGV id when the wait is stuck, otherwise None.

        A wait is stuck when every blocker is stalled or idle, or is waiting in a wait that is stuck by the same rule; a
        cycle of such waits is stuck. The waits reached through waiting blockers are taken as they stand now, with their
        blockers recomputed: one blocker among them that is none of these (moving, serving, charging)
        makes every wait that reaches it not stuck, so the wait is stuck exactly when no wait it reaches has one. A wait
        with no blocker is not stuck (the next scan grants it), and neither is a wait that reaches one.
        """
        found: dict[str, str] = {}
        reached = {waiting}
        todo = [(waiting, blockers)]
        while todo:
            current, current_blockers = todo.pop()
            if not current_blockers:
                return None
            for blocker in current_blockers:
                state = self._at_rest(blocker)
                if state is None:
                    return None
                if current is waiting:
                    found[blocker.agv.id] = state
                if state == "WAITING":
                    behind = self._pending[blocker.agv]
                    if behind not in reached:
                        reached.add(behind)
                        todo.append((behind, self._blocking(behind)))
        return found

    def _end_wait(self, waiting: _Pending, reason: str) -> None:
        """Close the open wait of a claim that left the queue: drop its review, emit ``traffic.wait_ended`` and give the
        vehicle back the state it waited in (``TRAFFIC_WAIT`` ends with the wait)."""
        if not waiting.stopped:
            return
        timer = waiting.timer
        if timer is not None:  # no timer survives its wait
            waiting.timer = None
            self._env.unschedule(timer)
        agv = waiting.agv
        agv._close_wait()
        env = self._env
        if env.wants(TrafficWaitEnded):
            deltas = Deltas.build().set(agv.id, "wait", None).done()
            env.emit(TrafficWaitEnded(agv=agv.id, node=waiting.node, reason=reason, deltas=deltas))
        agv._leave_traffic_wait()  # the vehicle is back in its travel state at once, not when its travel resumes

    def _reduce(self, waiters: list[_Pending], *, gates: bool) -> list[_Pending]:
        """The waiters that cannot proceed even if every AGV outside them released everything.

        Repeatedly removes a waiter whose claim is admissible given only the holdings of the remaining ones (and,
        with `gates`, not gated by an earlier remaining claim); the queue order is kept.
        """
        remaining = list(waiters)
        removed = True
        while removed:
            removed = False
            among = {waiting.agv for waiting in remaining}
            for index, waiting in enumerate(remaining):
                agv = waiting.agv
                items = self.ledger.needed(agv, waiting.request.claim)
                if any(self.ledger.blockers(agv, item, among) for item in items):
                    continue
                if gates and self._gated(agv, items, remaining[:index], among):
                    continue
                del remaining[index]
                removed = True
                break
        return remaining

    def _detect(self) -> None:
        """Deadlock detection and resolution among the stopped waiters.

        Gating claims among the remainder of the reduction with gates are marked yielding and the queue is rescanned,
        without an event. A non-empty ``D`` goes to the policy; after a staged attempt and its rescan the reduction
        runs again, and the resolution repeats for the new ``D`` until it is empty. Each round removes one waiter from
        the queue, so the rounds are bounded by their number. A ``D`` that no attempt breaks fails the run
        (:meth:`_resolve`).
        """
        waiters = [waiting for waiting in self._queue if waiting.stopped]
        deadlocked = self._reduce(waiters, gates=False)
        remainder = self._reduce(waiters, gates=True)
        among = {waiting.agv for waiting in remainder}
        yielded = False
        for index, waiting in enumerate(remainder):
            items = self.ledger.needed(waiting.agv, waiting.request.claim)
            for gate, _ in self._gating(waiting.agv, items, remainder[:index], among):
                gate.yielding = yielded = True
        if yielded:
            self._scan()
        while deadlocked:
            self._resolve(deadlocked)
            deadlocked = self._reduce([waiting for waiting in self._queue if waiting.stopped], gates=False)

    def _resolve(self, deadlocked: list[_Pending]) -> None:
        """Stage the first attempt of ``on_deadlock`` that succeeds and rescan; when none does, emit
        ``traffic.deadlock`` with the action ``unresolved`` and fail the run (:meth:`_unresolved`)."""
        env = self._env
        ids = tuple(sorted(waiting.agv.id for waiting in deadlocked))
        members = {waiting.agv: waiting for waiting in deadlocked}
        waits = [self._wait(waiting, self._blocking(waiting)) for waiting in deadlocked]
        tried: dict[str, None] = {}
        for agv, reaction in self._policy.on_deadlock(waits, self.view):
            waiting = members.get(agv)
            if waiting is None or isinstance(reaction, KeepWaiting):
                continue
            tried[agv.id] = None
            action = self._attempt(waiting, reaction, "deadlock")
            if action is not None:
                # each fleet's counter, observed or not, in the order of `ids`
                counted = count_traffic("deadlocks", sorted(members, key=lambda member: member.id))
                if env.wants(TrafficDeadlock):
                    deltas = counter_deltas(Deltas.build(), "deadlocks", counted).done()
                    env.emit(TrafficDeadlock(agvs=ids, victim=agv.id, action=action, deltas=deltas))
                self._scan()
                return
        # each fleet's counter, observed or not, in the order of `ids`
        counted = count_traffic("deadlocks", sorted(members, key=lambda member: member.id))
        if env.wants(TrafficDeadlock):
            deltas = counter_deltas(Deltas.build(), "deadlocks", counted).done()
            env.emit(TrafficDeadlock(agvs=ids, victim=None, action="unresolved", deltas=deltas))
        env.error(f"deadlock among {', '.join(ids)}: no resolution succeeded", component="ReservationController")
        self._unresolved(deadlocked, tuple(tried))

    def _unresolved(self, deadlocked: list[_Pending], tried: tuple[str, ...]) -> NoReturn:
        """Fail the run with ``RunFailure(deadlock)`` for the deadlocked set `deadlocked` that no attempt broke: the
        diagnosis names its vehicles, what each holds and what its claim still needs, in vehicle id order,
        and the vehicles whose attempts were tried (``detail["victims_tried"]``, in the order first tried). Nothing is
        released."""
        env, ledger = self._env, self.ledger
        ordered = sorted(deadlocked, key=lambda waiting: waiting.agv.id)
        ids = tuple(waiting.agv.id for waiting in ordered)
        held = tuple(
            (waiting.agv.id, tuple(resource.id for resource in ledger.held(waiting.agv))) for waiting in ordered
        )
        requested = tuple(
            (waiting.agv.id, tuple(item.resource.id for item in ledger.needed(waiting.agv, waiting.request.claim)))
            for waiting in ordered
        )
        fail(
            env,
            "deadlock",
            f"deadlock among {', '.join(ids)} at time {env.now}: no resolution succeeded",
            Diagnosis(
                time=float(env.now),
                vehicles=ids,
                held=held,
                requested=requested,
                detail=cast(FrozenMap, freeze({"victims_tried": tried})),
            ),
        )

    # Holdings

    def _dequeue(self, waiting: _Pending) -> None:
        """Take the pending claim `waiting` out of the queue."""
        self._revision += 1
        self._queue.remove(waiting)
        del self._pending[waiting.agv]

    def _take(self, agv: AGV, items: Sequence[ClaimItem]) -> None:
        """Record `items` as held by `agv` (one ``traffic.reserved``)."""
        self._changes += 1
        self._revision += 1
        self.ledger.take(agv, items)

    def _drop(self, agv: AGV, gone: Collection[Resource]) -> None:
        """Free `gone` (resources `agv` holds; one ``traffic.released``) and scan."""
        if not gone:
            return
        self._changes += 1
        self._revision += 1
        self.ledger.drop(agv, gone)
        if self._coordinator is not None:
            self._coordinator.released(agv, gone)
        self._scan()
