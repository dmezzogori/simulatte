from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

import simpy

from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.network import Claim, Segment

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Sequence

    from simulatte.events import DeltaBuilder
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.graph import LayoutGraph, Node
    from simulatte.intralogistics.network import Resource


class Disposition(Enum):
    """What an AGV is doing, as far as traffic is concerned.

    Attributes:
        MOVING: Travelling along an arc.
        WAITING: In an open traffic wait.
        SERVING: In service or an operational wait, charging, or turning at rest between two arcs.
        IDLE: At rest with nothing to do, queued at a full charging station, or standing out the delay after a
            give-up; such a vehicle may be asked to make way.
    """

    MOVING = auto()
    WAITING = auto()
    SERVING = auto()
    IDLE = auto()


@dataclass(frozen=True)
class Passing:
    """A slow stretch of a two-lane arc, decided when the claim for it was granted.

    A vehicle granted a segment that opposite traffic may pass on, while another vehicle holds it in the opposite
    direction, has to slow down for the length of the two vehicles' meeting.

    Attributes:
        segment: The segment on which the vehicle passes.
        stretch: The length of the slow stretch, in metres: the mean of the two vehicles' length plus gap, at most the
            segment's length, and more than 0.
        speed: The passing speed of the controller, in metres per unit of simulation time.
    """

    segment: Segment
    stretch: float
    speed: float

    def cap(self, speed: float) -> float:
        """The speed cap of the segment for a vehicle that without the pass could cover it at `speed`.

        The cap is the one speed at which the whole segment takes as long as covering the stretch at the passing
        speed and the rest at `speed`.

        Args:
            speed: The vehicle's speed cap of the segment without the pass.

        Returns:
            `speed` when the passing speed is not lower, the passing speed when the stretch is the whole segment,
            else the speed described above; never more than `speed`, also where the formula rounds above it.
        """
        if self.speed >= speed:
            return speed
        length = self.segment.length
        if self.stretch >= length:
            return self.speed
        return min(speed, length / (length / speed + self.stretch * (1.0 / self.speed - 1.0 / speed)))


@dataclass(frozen=True)
class Granted:
    """The request was granted.

    Attributes:
        passings: The slow stretches the vehicle has to keep on the segments of the claim, in claim order; empty when
            the controller applies no passing speed or no segment is passed.
    """

    passings: tuple[Passing, ...] = ()


@dataclass(frozen=True)
class Rerouted:
    """The request was withdrawn because the controller staged a reroute through the hooks.

    Attributes:
        reason: ``"blocked"`` for a reaction of ``on_blocked``, ``"deadlock"`` for a deadlock resolution.
    """

    reason: str = "blocked"


@dataclass(frozen=True)
class SteppedAside:
    """The request was withdrawn because the controller staged a step aside through the hooks."""


@dataclass(frozen=True)
class GaveUp:
    """The request was withdrawn because the controller staged a give-up through the hooks."""


@dataclass
class WaitHooks:
    """What the controller and the policy may ask of the waiting travel.

    The travel executor builds it for each request. A controller calls these functions; a reaction is staged only
    when its function returns true.

    Attributes:
        route: The remaining route, current node first.
        loaded: Whether a pallet is on board.
        resolutions: The reactions already staged for the vehicle's travels to this goal.
        give_ups: The give-ups that count against a policy's bound (see :attr:`TrafficWait.give_ups`).
        try_reroute: Take the router's route that avoids the given resources, under the given cost ratio or none.
        try_step_aside: Move to the given node, or to the node of the standard search for None.
        give_up: End the travel with ``GAVE_UP``; the argument is the ``retry_after`` of the :class:`GiveUp`.
    """

    route: Callable[[], tuple[Node, ...]]  # remaining route, current node first
    loaded: Callable[[], bool]  # cargo on board
    resolutions: Callable[[], int]
    give_ups: Callable[[], int]  # the mission's, the vehicle's moves' since one completed, or the charge's
    try_reroute: Callable[[frozenset[Resource], float | None], bool]
    try_step_aside: Callable[[Node | None], bool]
    give_up: Callable[[float], bool]  # the retry delay of the GiveUp


class ClaimRequest:
    """A claim an AGV has asked for, as :meth:`TrafficController.request` returns it.

    Args:
        agv: The vehicle that asks.
        claim: The resources it asks for.
        hooks: What the controller may call while the vehicle waits.
        event: Succeeds with :class:`Granted` at the grant, or with :class:`Rerouted`, :class:`SteppedAside` or
            :class:`GaveUp` when the controller withdrew the request for a reaction staged through `hooks`.
    """

    def __init__(self, agv: AGV, claim: Claim, hooks: WaitHooks, event: simpy.Event) -> None:
        self.agv = agv
        self.claim = claim
        self.hooks = hooks
        self.event = event

    @property
    def granted(self) -> bool:
        """Whether the event has succeeded with ``Granted``."""
        return self.event.triggered and self.event.ok and isinstance(self.event.value, Granted)


@dataclass(frozen=True)
class Blocker:
    """An AGV that holds resources a waiting AGV needs.

    Attributes:
        agv: The blocking vehicle.
        disposition: What it is doing, as traffic sees it.
        resources: The resources of the wait's claim that it blocks.
    """

    agv: AGV
    disposition: Disposition
    resources: tuple[Resource, ...]


@dataclass(frozen=True)
class TrafficWait:
    """A waiting AGV as the policy sees it.

    Attributes:
        agv: The waiting vehicle.
        claim: Its pending claim.
        since: The time the wait started.
        blockers: The vehicles that hold what the claim needs, and those whose earlier claims are served first.
        reviews: The reviews of this wait so far; 0 when the wait has just started.
        route: The remaining route, current node first.
        loaded: Whether a pallet is on board.
        resolutions: The reactions already staged for the vehicle's travels to this goal.
        priority: The vehicle's priority when the request was made.
        give_ups: The give-ups that a policy bounds: those of the travel's mission so far; for a charge's travel, the
            charge's; for a rest or make-way move, the vehicle's give-ups of moves since its last move that arrived or
            mission that concluded.
    """

    agv: AGV
    claim: Claim
    since: float
    blockers: tuple[Blocker, ...]
    reviews: int
    route: tuple[Node, ...]
    loaded: bool
    resolutions: int
    priority: float = 0.0
    give_ups: int = 0


@dataclass(frozen=True)
class KeepWaiting:
    """Reaction: keep waiting. It always succeeds and ends the sequence of reactions.

    Attributes:
        review_after: The delay after which ``on_blocked`` is asked again; None for no review.
    """

    review_after: float | None = None


@dataclass(frozen=True)
class Reroute:
    """Reaction: take the fleet's router's route that avoids `avoid`.

    It succeeds when that route exists and its first claim is admissible now.

    Attributes:
        avoid: The resources the new route must go around.
        max_cost_ratio: With a value, the new route may cost at most this many times the route without `avoid`;
            None for no bound.
    """

    avoid: frozenset[Resource] = frozenset()
    max_cost_ratio: float | None = None


@dataclass(frozen=True)
class StepAside:
    """Reaction: move out of the way, then route to the goal again.

    It succeeds when the target can be reached with a first claim admissible now.

    Attributes:
        target: The node to move to; None for the node of the standard search, which leaves out a node from which
            the router finds no route to the goal.
    """

    target: Node | None = None


@dataclass(frozen=True)
class GiveUp:
    """Reaction: end the travel with ``GAVE_UP``.

    It succeeds when the travel's ``give_up`` hook accepts; a travel with a pallet on board refuses.

    Attributes:
        retry_after: The delay after which the mission starts again.

    Raises:
        ValueError: `retry_after` is not positive and finite.
    """

    retry_after: float = 1.0

    def __post_init__(self) -> None:
        if not (math.isfinite(self.retry_after) and self.retry_after > 0):
            raise ValueError(f"GiveUp: retry_after must be positive and finite, got {self.retry_after}")


@dataclass(frozen=True)
class StayIdle:
    """An answer of ``make_way_target``: the idle blocker is not asked to move."""


Reaction = KeepWaiting | Reroute | StepAside | GiveUp


@runtime_checkable
class TrafficView(Protocol):
    """Read-only view of the network and its traffic, as routers and traffic policies read it.

    Every controller has one, as ``controller.view``. Under :class:`FreeFlowController` the graph is real and every
    query of traffic answers empty: no holder, no pending claim, every claim admissible.
    """

    @property
    def graph(self) -> LayoutGraph:
        """The graph of the network."""
        ...

    def length(self, u: Node, v: Node) -> float:
        """The travelled length of the arc from `u` to `v`.

        Args:
            u: The node the arc leaves.
            v: The node it enters.

        Returns:
            The arc's length.
        """
        ...

    def speed_limit(self, u: Node, v: Node) -> float | None:
        """The speed limit of the arc from `u` to `v`.

        Args:
            u: The node the arc leaves.
            v: The node it enters.

        Returns:
            The arc's speed limit, or None when it has none.
        """
        ...

    def capacity(self, node: Node) -> int:
        """The capacity of `node`: how many vehicles may hold it at once.

        Args:
            node: A node of the graph.

        Returns:
            The node's capacity.
        """
        ...

    def branch_root(self, node: Node) -> bool:
        """Whether `node` is the root of a dead-end branch.

        Args:
            node: A node of the graph.

        Returns:
            True for the root of a branch; false for every node when ``hold_back_dead_ends`` is off.
        """
        ...

    def resources(self, u: Node, v: Node) -> tuple[Resource, ...]:
        """What the leg from `u` to `v` needs.

        Args:
            u: The node the leg leaves.
            v: The node it enters.

        Returns:
            Its segment, its end node, and the zones and corridors that contain them.
        """
        ...

    def holders(self, resource: Resource) -> tuple[AGV, ...]:
        """The AGVs that hold `resource` now.

        Args:
            resource: A node, segment, zone or corridor.

        Returns:
            The holders.
        """
        ...

    def pending(self, resource: Resource) -> int:
        """How many queued claims still need `resource`.

        Args:
            resource: A node, segment, zone or corridor.

        Returns:
            The number of claims, the claim of the AGV that asks included.
        """
        ...

    def disposition(self, agv: AGV) -> Disposition:
        """What `agv` is doing as traffic sees it.

        Args:
            agv: A vehicle.

        Returns:
            Its disposition; ``WAITING`` for a vehicle at rest with a pending claim.
        """
        ...

    def route_of(self, agv: AGV) -> tuple[Node, ...]:
        """The remaining route of the travel of `agv`.

        Args:
            agv: A vehicle.

        Returns:
            The route while the vehicle has a pending claim, else an empty tuple.
        """
        ...

    def waiting_on(self, agv: AGV) -> tuple[AGV, ...]:
        """The vehicles whose waits `agv` blocks.

        Args:
            agv: A vehicle.

        Returns:
            The vehicles whose open waits a resource held by `agv` blocks.
        """
        ...

    def admissible(self, agv: AGV, claim: Claim) -> bool:
        """Whether `claim` would be granted to `agv` now, as a new request.

        Args:
            agv: A vehicle.
            claim: The claim to test.

        Returns:
            True if the claim's resources are free for it and no earlier claim is served first.
        """
        ...

    def blockers(self, agv: AGV, u: Node, v: Node) -> tuple[tuple[Resource, tuple[AGV, ...]], ...]:
        """The holders that keep `agv` off the leg from `u` to `v` now.

        The queue of pending claims is ignored.

        Args:
            agv: A vehicle.
            u: The node the leg leaves.
            v: The node it enters.

        Returns:
            For each resource of the leg that its holders make inadmissible for `agv`, the resource and those holders,
            in the leg's resource order.
        """
        ...

    def mean_hold(self, resource: Resource) -> float:
        """How long `resource` is usually held.

        Args:
            resource: A node, segment, zone or corridor.

        Returns:
            The exponential average, with factor 0.1, of the observed hold durations of `resource`; before the first
            one, the average over resources of the same kind, else 0.0.
        """
        ...


@runtime_checkable
class TrafficPolicy(Protocol):
    """Decides how a waiting AGV reacts.

    Give one to ``ReservationController(policy=...)``; the default is
    :class:`~simulatte.intralogistics.traffic_policy.StandardTrafficPolicy`.
    """

    def on_blocked(self, wait: TrafficWait, view: TrafficView) -> Sequence[Reaction]:
        """How `wait` reacts, asked when the wait starts and at each review.

        Args:
            wait: The open wait.
            view: The traffic view.

        Returns:
            Reactions, tried in order until one succeeds. A :class:`KeepWaiting` ends the sequence; a sequence that
            runs out keeps waiting without a review.
        """
        ...

    def on_deadlock(self, waits: Sequence[TrafficWait], view: TrafficView) -> Sequence[tuple[AGV, Reaction]]:
        """How to break a deadlock among `waits`.

        Args:
            waits: The waits of the deadlocked vehicles.
            view: The traffic view.

        Returns:
            Pairs of a member and a reaction, tried in order until one succeeds; :class:`KeepWaiting` entries are
            skipped. When none succeeds, the run fails with ``RunFailure("deadlock")``.
        """
        ...

    def make_way_target(self, blocker: AGV, wait: TrafficWait, view: TrafficView) -> Node | StayIdle | None:
        """Where the idle `blocker` moves to clear the way for `wait`.

        A target the fleet's router cannot reach, or a parking area without a free place, is refused: the blocker
        stays, even where the standard search would have found a node. The waits behind a blocker that stays are
        checked for the stuck condition.

        Args:
            blocker: The idle vehicle that blocks the wait.
            wait: The wait it blocks.
            view: The traffic view.

        Returns:
            A node; None for the node of the standard search; ``StayIdle()`` to leave the blocker where it is
            without asking its fleet.
        """
        ...


@runtime_checkable
class TrafficController(Protocol):
    """Grants claims to AGVs: the protocol of a traffic controller.

    Give one to every fleet of an environment as ``Fleet(traffic_controller=...)``; the default is
    :class:`FreeFlowController`. The fleet, the coordinator and the travel executor call its methods; a model calls
    none of them.

    A controller that controls occupancy tells the environment's coordinator, if there is one, of every resource it
    frees: ``Coordinator.of(env).released(agv, resources)``. Without that notice, a vehicle that the stock rest slots
    kept because it found no way out is asked again only at a ``PLACE_FREED`` or its own ``VEHICLE_IDLE``.

    Attributes:
        controls_occupancy: Whether the controller enforces occupancy; true turns on the service-node rule.
        view: The read-only view of the network and its traffic.
    """

    controls_occupancy: bool
    view: TrafficView

    def register_fleet(self, fleet: Fleet) -> None:
        """Serve `fleet`. A fleet built with this controller calls it.

        Args:
            fleet: The fleet.
        """
        ...

    def place(self, agv: AGV, node: Node) -> None:
        """Record `agv` standing on `node`. The fleet calls it at activation for each vehicle that has a node.

        Args:
            agv: The vehicle.
            node: The node it stands on.
        """
        ...

    def next_claim(self, agv: AGV, route: Sequence[Node], index: int) -> Claim:
        """The claim that starts at leg `index` of `route`. The travel executor calls it before each request.

        Args:
            agv: The travelling vehicle.
            route: The nodes of its route.
            index: The index of the leg the claim starts at; leg ``k`` goes from ``route[k]`` to ``route[k + 1]``.

        Returns:
            The resources the vehicle needs to go on from there.
        """
        ...

    def request(self, agv: AGV, claim: Claim, hooks: WaitHooks) -> ClaimRequest:
        """Ask for `claim` on behalf of `agv`. The travel executor calls it.

        Args:
            agv: The travelling vehicle.
            claim: The resources it asks for.
            hooks: What the controller may call while the vehicle waits.

        Returns:
            The request; its event succeeds with :class:`Granted` at the grant.
        """
        ...

    def stopped(self, request: ClaimRequest) -> None:
        """Open the wait of `request`: its vehicle has come to rest with the claim still pending.

        The travel executor calls it.

        Args:
            request: The pending request.
        """
        ...

    def idle(self, agv: AGV) -> None:
        """Tell the controller that `agv` is at rest: idle without a travel, or stalled.

        The coordinator calls it for a vehicle that has become idle (the fleet does, when it has no coordinator), and
        the travel executor when a vehicle's run stalls. ``ReservationController`` asks an idle vehicle to make way
        for the waits it blocks and checks the waits a stalled vehicle blocks for the stuck condition;
        ``FreeFlowController`` does nothing.

        Args:
            agv: The vehicle at rest.
        """
        ...

    def withdraw(self, request: ClaimRequest) -> None:
        """Cancel `request` if it is still pending.

        The travel executor calls it when a vehicle comes to rest, or its run stalls, with the request pending.

        Args:
            request: The request to cancel.
        """
        ...

    def release(self, agv: AGV, resources: Collection[Resource]) -> None:
        """Free `resources`, which `agv` holds. The travel executor calls it as the vehicle's tail clears them.

        Args:
            agv: The vehicle that holds them.
            resources: The nodes and segments to free.
        """
        ...

    def retain(self, agv: AGV, resources: Collection[Resource]) -> None:
        """Free everything `agv` holds except `resources`. The travel executor calls it when the vehicle comes to rest.

        Args:
            agv: The vehicle.
            resources: What its body still covers: its node and the trail it has not cleared.
        """
        ...

    def cleared(self, agv: AGV, resources: Collection[Resource]) -> None:
        """Report that the body of `agv` has left `resources`, segments it still holds; nothing is released.

        The travel executor calls it, for a controller that controls occupancy, for a segment the vehicle claimed
        again while its body lay on it: when the body has passed the segment's clear point, when the vehicle starts
        its own leg over it, or when it comes to rest on a node of capacity above 1. ``ReservationController`` ends
        the both-directions state of the segments that have it and ignores the others; ``FreeFlowController`` does
        nothing. A controller that controls occupancy must define this method.

        Args:
            agv: The vehicle.
            resources: The segments its body has left.
        """
        # For a profile without kinematic limits the clear point is the arrival that ends the arc. The executor cannot
        # tell which segments are in the both-directions state, so the call may name segments without it: one with
        # ``passing``, or a single-lane segment claimed in the direction in which it is already held. A controller
        # that controls occupancy and lacks this method makes the travel raise AttributeError at the first report.
        ...


_DISPOSITIONS = {
    AGVState.IDLE: Disposition.IDLE,
    AGVState.UNLOADED_TRAVEL: Disposition.MOVING,
    AGVState.LOADED_TRAVEL: Disposition.MOVING,
    AGVState.SERVICE: Disposition.SERVING,
    AGVState.TRAFFIC_WAIT: Disposition.IDLE,
    AGVState.OPERATIONAL_WAIT: Disposition.SERVING,
    AGVState.CHARGING_WAIT: Disposition.IDLE,
    AGVState.CHARGING: Disposition.SERVING,
}
"""The disposition each state implies. A controller reports ``WAITING`` for a wait it has open itself, so
the entry of ``TRAFFIC_WAIT`` speaks only for a vehicle in that state without an open wait: one that stands out the
retry delay of a give-up, and may be asked to make way meanwhile. A vehicle in ``CHARGING_WAIT`` waits for a place at
a station wherever it stands, so it is idle as traffic sees it and may be asked to make way."""


def disposition_of(agv: AGV) -> Disposition:
    """The disposition that the AGV's state implies; a controller reports ``WAITING`` for an open wait instead.

    A travelling AGV without an active motion is at rest between two arcs and not in a traffic wait (the travel
    executor puts a vehicle whose claim leaves it waiting in ``TRAFFIC_WAIT``): it is turning (the only such
    rest that lasts), so it is ``SERVING``. Inside an ``agv.move_ended`` handler at a node the AGV passes at speed it
    also reads ``SERVING``: its motion is cleared at that event and set again for the next arc at the same instant.
    """
    disposition = _DISPOSITIONS[agv.state]
    if disposition is Disposition.MOVING and agv.motion is None:
        return Disposition.SERVING
    return disposition


TrafficCounter = Literal["waits", "stuck_waits", "deadlocks"]
"""The traffic counters of the ``fleet`` state."""


def count_traffic(counter: TrafficCounter, agvs: Iterable[AGV]) -> tuple[tuple[str, int], ...]:
    """Add one to a traffic counter of each fleet that has a vehicle among `agvs`.

    A controller of your own calls it where it emits the counted event (``waits`` for ``traffic.wait_started``,
    ``stuck_waits`` for ``traffic.wait_stuck``, ``deadlocks`` for ``traffic.deadlock``), whether or not the event is
    wanted, and adds :func:`counter_deltas` of the result to the event's deltas, so that a replay of the deltas
    equals the snapshot. A vehicle that no fleet took (``agv.fleet`` is None) counts nowhere.

    Args:
        counter: The counter: ``"waits"``, ``"stuck_waits"`` or ``"deadlocks"``.
        agvs: The vehicles the event names. A fleet is counted once, however many of its vehicles are named.

    Returns:
        ``(fleet id, new value)`` pairs, in the order of the vehicles.

    Raises:
        AttributeError: ``agv.fleet`` is an object without the traffic counters of a
            :class:`~simulatte.intralogistics.fleet.Fleet`.
    """
    fleets = dict.fromkeys(agv.fleet for agv in agvs if agv.fleet is not None)
    return tuple((fleet.id, fleet._count_traffic(counter)) for fleet in fleets)


def counter_deltas(build: DeltaBuilder, counter: TrafficCounter, counted: Iterable[tuple[str, int]]) -> DeltaBuilder:
    """Add to an event's deltas the new values of a traffic counter.

    Args:
        build: The deltas of the event being built.
        counter: The counter that :func:`count_traffic` changed.
        counted: The pairs :func:`count_traffic` returned.

    Returns:
        `build`, with a ``set`` of `counter` to its new value for each fleet.
    """
    for fleet, value in counted:
        build.set(fleet, counter, value)
    return build


class _FreeFlowView:
    """The view of a network without traffic: the graph is real, everything dynamic is empty."""

    def __init__(self, controller: FreeFlowController) -> None:
        self._controller = controller

    @property
    def graph(self) -> LayoutGraph:
        fleet = self._controller._fleet
        if fleet is None:
            raise RuntimeError("no fleet registered with the traffic controller")
        return fleet.graph

    def length(self, u: Node, v: Node) -> float:
        return self.graph.length(u, v)

    def speed_limit(self, u: Node, v: Node) -> float | None:
        arc = self.graph.arc_between(u, v)
        if arc is None:
            raise ValueError(f"Nodes {u.id} and {v.id} are not connected by an arc")
        return arc.speed_limit

    def capacity(self, node: Node) -> int:
        return 1

    def branch_root(self, node: Node) -> bool:
        return False

    def resources(self, u: Node, v: Node) -> tuple[Resource, ...]:
        return ()

    def holders(self, resource: Resource) -> tuple[AGV, ...]:
        return ()

    def pending(self, resource: Resource) -> int:
        return 0

    def disposition(self, agv: AGV) -> Disposition:
        return disposition_of(agv)

    def route_of(self, agv: AGV) -> tuple[Node, ...]:
        return ()

    def waiting_on(self, agv: AGV) -> tuple[AGV, ...]:
        return ()

    def admissible(self, agv: AGV, claim: Claim) -> bool:
        return True

    def blockers(self, agv: AGV, u: Node, v: Node) -> tuple[tuple[Resource, tuple[AGV, ...]], ...]:
        return ()

    def mean_hold(self, resource: Resource) -> float:
        return 0.0


class FreeFlowController:
    """Grants every claim at once: AGVs never wait for one another. It creates no entities and emits no events.

    It is the default controller of a fleet. One controller serves the fleets of one environment; each environment
    needs its own. Its methods other than :meth:`register_fleet` do nothing or grant at once.
    """

    controls_occupancy = False

    def __init__(self) -> None:
        self._fleet: Fleet | None = None
        self.view: TrafficView = _FreeFlowView(self)

    def register_fleet(self, fleet: Fleet) -> None:
        """Serve `fleet`. A fleet built with this controller calls it.

        Args:
            fleet: The fleet; it must belong to the environment of the fleets already registered.

        Raises:
            ValueError: `fleet` belongs to another environment's layout.
        """
        # The view exposes one graph to the routers, and an environment has one network, so the fleets of one
        # environment share it and a fleet of another environment cannot be served.
        if self._fleet is None:
            self._fleet = fleet
        elif fleet.env.layout is not self._fleet.env.layout:
            raise ValueError(
                "register_fleet: this FreeFlowController already serves the network of another environment's layout; "
                "each environment needs its own FreeFlowController"
            )

    def place(self, agv: AGV, node: Node) -> None:
        """Do nothing: free flow holds no resources.

        Args:
            agv: The vehicle.
            node: The node it stands on.
        """
        pass

    def next_claim(self, agv: AGV, route: Sequence[Node], index: int) -> Claim:
        """An empty claim that covers the rest of the route.

        Args:
            agv: The travelling vehicle.
            route: The nodes of its route.
            index: The index of the leg the claim starts at.

        Returns:
            A claim of no resources for every leg from `index` to the end of `route`.
        """
        return Claim((), len(route) - 1 - index)

    def request(self, agv: AGV, claim: Claim, hooks: WaitHooks) -> ClaimRequest:
        """Grant `claim` at once.

        Args:
            agv: The travelling vehicle.
            claim: The claim.
            hooks: Not called.

        Returns:
            A request whose event has already succeeded with :class:`Granted`.
        """
        event = simpy.Event(agv.env)
        event.succeed(Granted())
        return ClaimRequest(agv, claim, hooks, event)

    def stopped(self, request: ClaimRequest) -> None:
        """Do nothing: no request is ever pending.

        Args:
            request: The request.
        """
        pass

    def idle(self, agv: AGV) -> None:
        """Do nothing: no vehicle ever blocks another.

        Args:
            agv: The vehicle at rest.
        """
        pass

    def withdraw(self, request: ClaimRequest) -> None:
        """Do nothing: no request is ever pending.

        Args:
            request: The request.
        """
        pass

    def release(self, agv: AGV, resources: Collection[Resource]) -> None:
        """Do nothing: free flow holds no resources.

        Args:
            agv: The vehicle.
            resources: The resources.
        """
        pass

    def retain(self, agv: AGV, resources: Collection[Resource]) -> None:
        """Do nothing: free flow holds no resources.

        Args:
            agv: The vehicle.
            resources: The resources.
        """
        pass

    def cleared(self, agv: AGV, resources: Collection[Resource]) -> None:
        """Do nothing: free flow holds no resources.

        Args:
            agv: The vehicle.
            resources: The resources.
        """
        pass
