"""The view of the decision round: what a slot may read of the live state (design §5.4, W6).

The view belongs to the coordinator and is read-only by convention: it offers queries and no command, no random
stream, and it returns tuples and numbers, never the internal lists of the model. It shows what a real control
system could know: the vehicles, their queues and battery levels, positions, pallets, requests, places and route
costs; nothing of future demand.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, cast

from simulatte.intralogistics.charging import StationUse
from simulatte.intralogistics.lanes import lane_route
from simulatte.intralogistics.pallet import Pallet, Position, PositionState, live_pallets
from simulatte.intralogistics.routing import RouteRequest
from simulatte.intralogistics.speed import KinematicProfile
from simulatte.intralogistics import travel
from simulatte.intralogistics.travel import estimate_arc_energy

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from enum import StrEnum

    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.charging import ChargingStation
    from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
    from simulatte.intralogistics.fleet import Fleet, SendPurpose
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.mission import Mission
    from simulatte.intralogistics.pallet import Holder
    from simulatte.intralogistics.parking import ParkingArea
    from simulatte.intralogistics.routing import Route
    from simulatte.intralogistics.sku import SKU

__all__ = ["View"]


class View:
    """The coordinator's read-only view of the live state, passed to every slot (design §5.4).

    Vehicles are those of the coordinator's fleets and are listed in id order. A vehicle is *idle* when it has nothing
    in progress, no queued mission and no charge (from the charge decision until it leaves the station's node); *ready*
    when it has nothing in progress, a queued mission, no charge request waiting for a place and no retry delay of a
    give-up: its next mission starts at the end of the round; *moving* when it is on a rest or make-way move.

    A :class:`~simulatte.intralogistics.pallet.Position` given to :meth:`route_cost` or :meth:`energy` stands for its
    node. For a holder with an approach, an origin position is left after a drop-off when `loaded` is false and after a
    pick-up when it is true, and a destination position is reached to pick up when `loaded` is false and to drop off
    when it is true; the route is composed with those approaches as the travels compose it
    (:func:`~simulatte.intralogistics.lanes.lane_route`): it leaves an origin position by its approach reversed and
    reaches a destination position by its approach. A node of a lane is accepted as an origin only when it is
    :meth:`node` of the vehicle, with the part of its way out of its row from there, also when it is given as a
    position (the vehicle stands on it: a leg on its goal is not travelled, and the vehicle leaves by the side it
    entered, as ``Fleet.assign`` composes it); any other end on a node of a lane has no route (``inf``). For a holder
    without approach every value is the router's.
    """

    __slots__ = ("_coordinator", "_raised")

    def __init__(
        self, coordinator: Coordinator, raised: Callable[[], tuple[tuple[StrEnum, object | None], ...]]
    ) -> None:
        self._coordinator = coordinator
        self._raised = raised

    # The round

    @property
    def now(self) -> float:
        """The current simulated time."""
        return float(self._coordinator.env.now)

    def raised(self) -> tuple[tuple[StrEnum, object | None], ...]:
        """The triggers raised for this round, with their subjects, in raising order (once each)."""
        return self._raised()

    def fleets(self) -> tuple[Fleet, ...]:
        """The coordinator's fleets, in the order they joined."""
        return self._coordinator.fleets

    def requests(self) -> tuple[TransportRequest, ...]:
        """The open transport requests, in opening order."""
        return self._coordinator.requests

    # Vehicles

    def _vehicles(self, fleet: Fleet | None) -> list[tuple[Fleet, AGV]]:
        fleets = self._coordinator.fleets if fleet is None else (fleet,)
        found = [(owner, agv) for owner in fleets for agv in owner.vehicles]
        found.sort(key=lambda pair: pair[1].id)
        return found

    def idle_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]:
        """The idle vehicles of `fleet`, or of every fleet: nothing in progress, no queued mission, no charge. A vehicle
        without a node is left out: it is not placed, and the fleet's commands find no route for it. A vehicle declared
        with a node counts as having one before the layout is prepared: this list and :meth:`ready_vehicles` read no
        physical field, so they answer before preparation, where :meth:`node` raises ``LayoutNotReady``.

        A vehicle a ``Stay`` was applied for in the round running is left out until the round's decisions end: the
        slot has decided where it rests, so a slot that keeps no memory of its answers is not asked about it again in
        that round (and the other slots, asked again after the ``Stay``, do not see it either)."""
        stayed = self._coordinator._stayed
        return tuple(
            agv for owner, agv in self._vehicles(fleet) if _idle(owner, agv) and agv not in stayed and agv._has_node()
        )

    def ready_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]:
        """The ready vehicles of `fleet`, or of every fleet: a queued mission about to start, no charge request waiting
        for a place and no retry delay; a vehicle without a node is left out, as from :meth:`idle_vehicles`."""
        return tuple(agv for owner, agv in self._vehicles(fleet) if _ready(owner, agv) and agv._has_node())

    def moving_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]:
        """The vehicles of `fleet`, or of every fleet, on a rest or make-way move."""
        return tuple(agv for owner, agv in self._vehicles(fleet) if owner.moving(agv))

    def busy(self, agv: AGV) -> bool:
        """Whether `agv` has a mission in progress, a rest or make-way move, or a charge travelling or charging
        (``Fleet.busy``). A vehicle whose charge request is queued while it stands still, and a charged vehicle that has
        not left the station, are not busy: with an empty :meth:`queue` they have nothing in progress, though they are
        not idle."""
        return self._fleet(agv).busy(agv)

    def charging(self, agv: AGV) -> bool:
        """Whether `agv` has a charge, from the charge decision until it leaves the station's node (``Fleet.charging``):
        the fleet refuses it a mission or another charge meanwhile."""
        return self._fleet(agv).charging(agv)

    def delayed(self, agv: AGV) -> bool:
        """Whether `agv` stands out the retry delay of a give-up (``Fleet.delayed``): a mission's, its mission back at
        the head of its queue, or a charge's travel, its place reserved, in ``CHARGING_WAIT``. It goes on by itself when
        the delay ends; meanwhile it may be moved out of the way, and the stock rest slots leave it where it is."""
        return self._fleet(agv).delayed(agv)

    def move_returned(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move of `agv` when it ended at the current time without leaving its node (for example
        a travel given up at its first claim), where the vehicle still stands (``Fleet.move_returned``); else None,
        also for a move cut short and once another move is sent. Sending the same move again at this instant would end
        the same way."""
        return self._fleet(agv).move_returned(agv)

    def move_ended(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move of `agv` when it ended at the current time, arrived or given up, where the
        vehicle still stands (``Fleet.move_ended``); else None, also for a move cut short and once another move is sent.
        A vehicle that may stay where it stands and became idle now at the end of a move is not decided again by the
        stock rest slots (W68)."""
        return self._fleet(agv).move_ended(agv)

    def queue(self, agv: AGV) -> tuple[Mission, ...]:
        """The confirmed missions of `agv` not started, in the order they will start."""
        return self._fleet(agv).queue(agv)

    def node(self, agv: AGV, *, pick_up: Position | None = None) -> Node:
        """Where the next travel of `agv` starts: for a moving vehicle the node where it would come to rest if
        interrupted now, otherwise its node (``Fleet.start_node``). With `pick_up`, where a mission that picks up there
        would start: a move interrupted for it does not come to rest on a junction of the row it enters first while
        the move's route has a later node."""
        return self._fleet(agv).start_node(agv, pick_up=pick_up)

    def level(self, agv: AGV) -> float | None:
        """The battery level of `agv` now, idle power included; None without a battery."""
        return agv.battery_level_now()

    def capacity(self, agv: AGV) -> float | None:
        """The battery capacity of `agv`; None without a battery."""
        battery = agv.battery
        return None if battery is None else battery.capacity

    def on_service_node(self, agv: AGV, node: Node | None = None) -> bool:
        """Whether `agv` stands on a service node, where no vehicle may rest (W56), under a traffic controller that
        controls occupancy; always false under free flow. With `node`, whether `node` is such a node for `agv` (a
        target where it could not stay)."""
        fleet = self._fleet(agv)
        where = agv.current_node if node is None else node
        return fleet.traffic_controller.controls_occupancy and where in fleet.service_nodes

    def standard_target(self, agv: AGV, *, parking: bool = True) -> Node | None:
        """The node of the standard search for `agv` as an idle vehicle resting there (purpose ``rest``), or None.

        The node of a parking area of its fleet that is a service node under a traffic controller that controls
        occupancy (:meth:`on_service_node`) is not taken: the vehicle could not stay there. Without `parking` no node of
        a parking area of its fleet is taken: the move off a service node of a vehicle whose charge request is queued,
        which the stock rest slots never send to park. Nor is a node the vehicle made way from in its current chain of
        make-way moves (``Coordinator.make_way``): sent back there to rest, it would be asked to make way again by the
        vehicle it made way for, without end. Nor, for a vehicle whose next travel is decided (its charge queued, or a
        mission's retry delay), a node from which the router finds no route to that travel's goal
        (``MissionExecutor.reaches_next``): such a node is left out and the search made again."""
        agv._fail_if_emptied(moving=True)
        fleet = self._fleet(agv)
        exclude = {
            area.node for area in fleet.parking_areas if not parking or self.on_service_node(agv, area.node)
        } | self.made_way_from(agv)
        executor = fleet.executor
        while True:
            target = travel.standard_target(executor, agv, idle=True, purpose="rest", exclude=frozenset(exclude))
            if target is None or executor.reaches_next(agv, target):
                return target
            exclude.add(target)

    def made_way_from(self, agv: AGV) -> frozenset[Node]:
        """The nodes `agv` made way from in its current chain of make-way moves (``Coordinator.make_way``); empty
        without one. The chain lasts until the vehicle starts a mission or is idle where it blocks no wait and may stay;
        meanwhile those nodes are no rest target (:meth:`standard_target`, ``NearestParking``)."""
        return frozenset(self._coordinator._chains.get(agv, ()))

    # The kept vehicles of the stock rest slots (W68): not queries, so kept out of the interface. The slots keep a
    # vehicle through `_keep`; the coordinator forgets it when it takes work.

    def _kept(self, agv: AGV) -> bool:
        """Whether a stock rest slot keeps `agv` until a release concerns it."""
        return agv in self._coordinator._kept

    def _keep(self, agv: AGV) -> None:
        self._coordinator._keep(agv)

    # Positions and pallets

    def free_positions(self, holder: Holder) -> tuple[Position, ...]:
        """The free positions of `holder`, in index order."""
        return holder.free_positions()

    def first_free(self, destination: Position | Holder, agv: AGV | None = None) -> Position | None:
        """The first free position of `destination` (the position itself, or a holder's positions in index order);
        with `agv`, the first whose holder lets `agv` drop off there (``check_reachable``). None when there is none,
        and for a holder that is no longer live (a departed truck: the fleet refuses it, ``holder_retired``)."""
        holder = destination.holder if isinstance(destination, Position) else destination
        if not self._coordinator.env.entities.is_live(cast("Any", holder)):
            return None
        positions = (destination,) if isinstance(destination, Position) else destination.positions
        for position in positions:
            if position.state is PositionState.FREE and (
                agv is None or position.holder.check_reachable(position, agv, "drop_off") is None
            ):
                return position
        return None

    def pallets(
        self, sku: SKU | None = None, *, holder: Holder | None = None, available: bool = False
    ) -> tuple[Pallet, ...]:
        """The pallets at positions, of `sku` when given: those of `holder` in index order, otherwise every pallet in
        creation order. With `available`, only those with no exit reservation and no open transport request."""
        if holder is None:
            found = [p for p in live_pallets(self._coordinator.env) if isinstance(p.holder, Position)]
            if sku is not None:
                found = [p for p in found if p.sku == sku]
        else:
            found = list(holder.pallets(sku))
        if available:
            found = [p for p in found if _available(p)]
        return tuple(found)

    # Routes

    def route_cost(
        self,
        agv: AGV,
        origin: Node | Position,
        destination: Node | Position,
        *,
        load_weight: float = 0.0,
        purpose: str = "travel",
        loaded: bool = False,
    ) -> float:
        """The cost of the route the fleet's router gives `agv` from `origin` to `destination`; ``inf`` without one.
        Costs compare within one router only. A vehicle whose battery is empty (overdrawn by its idle power, or at
        exactly 0) fails the run with ``battery_depleted`` here (``AGV._fail_if_emptied``), as with :meth:`energy` and
        :meth:`standard_target`; one at 0 that stands on the node of a charging station of its fleet does not, and has
        no route to another node (``inf``), whatever the router: it can charge there, not move. The route's shape is
        not checked here: a travel checks it when it follows the route, :meth:`energy` when it walks it."""
        route = self._route(agv, origin, destination, load_weight, purpose, loaded)
        return math.inf if route is None else route.cost

    def energy(
        self,
        agv: AGV,
        origin: Node | Position,
        destination: Node | Position,
        *,
        load_weight: float = 0.0,
        loaded: bool = False,
    ) -> float:
        """The energy `agv` is estimated to draw on the router's route from `origin` to `destination`; ``inf`` without
        a route, 0.0 without a battery.

        For a kinematic profile it is the sum (``math.fsum``) over the route's arcs of ``estimate_arc_energy`` at the
        arc cap, with the limits of `load_weight` at the battery level now; for another profile, the route's length at
        the profile's average speed over it. A route that is not a simple path of the graph's arcs from `origin` to
        `destination` raises ``ValueError`` naming the router, as a travel's route does (0.18.0's charger estimate
        refused it so).
        """
        route = self._route(agv, origin, destination, load_weight, "travel", loaded)
        if route is None:
            return math.inf
        fleet = self._fleet(agv)
        graph = fleet.graph
        path = route.nodes
        start = _node(origin)
        goal = _node(destination)
        _check_estimated(fleet, path, start, goal)
        battery = agv.battery
        if battery is None:
            return 0.0
        level = agv.battery_level_now()
        assert level is not None
        capacity = battery.capacity
        pct = level / capacity if capacity > 0 else 0.0
        profile = agv.agv_type.speed_profile
        if isinstance(profile, KinematicProfile):
            kin = profile.limits(load_weight, pct)
            parts: list[float] = []
            for u, v in zip(path, path[1:], strict=False):
                arc = graph.arc_between(u, v)
                assert arc is not None
                parts.append(estimate_arc_energy(battery, kin, graph.length(u, v), load_weight, arc.speed_limit))
            return math.fsum(parts)
        length = graph.path_length(path)
        time = profile.travel_time(length, load_weight, pct)
        speed = length / time if time > 0 else 0.0
        return battery.estimate_energy(length, load_weight, speed)

    def _route(
        self,
        agv: AGV,
        origin: Node | Position,
        destination: Node | Position,
        load_weight: float,
        purpose: str,
        loaded: bool,
    ) -> Route | None:
        agv._fail_if_emptied()
        fleet = self._fleet(agv)
        lane_nodes = fleet.executor.lane_nodes
        start, goal = _node(origin), _node(destination)
        if lane_nodes and start in lane_nodes and start == fleet.start_node(agv):  # leaves its row by its own way
            way_out = fleet.executor.head(agv)
            head = way_out[way_out.index(start) :] if start in way_out else ()
        elif isinstance(origin, Position):
            head = origin.holder.approach(origin, "pick_up" if loaded else "drop_off")[::-1]
        else:
            head = ()
        tail = (
            destination.holder.approach(destination, "drop_off" if loaded else "pick_up")
            if isinstance(destination, Position)
            else ()
        )
        if lane_nodes and ((start in lane_nodes and not head) or (goal in lane_nodes and not tail)):
            return None  # a node of a lane that is not the vehicle's, or not reached by an approach
        if start != goal and agv._stranded_on_station():  # at 0 on its station: it can charge, not move
            return None
        request = RouteRequest(agv, start, goal, load_weight, purpose=purpose)
        if start == goal:  # on its goal: no leg to travel, whatever the approaches
            head = tail = ()
            lane_nodes = frozenset()
        view = fleet.traffic_controller.view
        return lane_route(fleet.router, view, request, lane_nodes=lane_nodes, head=head, tail=tail)

    # Facilities

    def stations(self, fleet: Fleet) -> tuple[ChargingStation, ...]:
        """The charging stations of `fleet`, in its order."""
        return tuple(fleet.charging_stations)

    def station_use(self, station: ChargingStation) -> StationUse:
        """How the places of `station` are used now: occupied, reserved, queued requests, places."""
        return StationUse(len(station.occupants), len(station.reserved), len(station.queue), station.n_slots)

    def parking(self, fleet: Fleet) -> tuple[ParkingArea, ...]:
        """The parking areas of `fleet`, in its order."""
        return tuple(fleet.parking_areas)

    def parking_free(self, area: ParkingArea) -> int:
        """The places of `area` neither taken nor reserved."""
        return area.available

    # Helpers

    def _fleet(self, agv: AGV) -> Fleet:
        fleet = agv.fleet
        if fleet is None or not any(fleet is owner for owner in self._coordinator.fleets):
            raise ValueError(f"{agv.id} is not a vehicle of a fleet of {self._coordinator.id}")
        return fleet


def _idle(fleet: Fleet, agv: AGV) -> bool:
    return not agv.queue and not fleet.busy(agv) and not fleet.charging(agv)


def _ready(fleet: Fleet, agv: AGV) -> bool:
    return (
        bool(agv.queue) and not fleet.busy(agv) and not fleet.executor.waiting_to_charge(agv) and not fleet.delayed(agv)
    )


def _available(pallet: Pallet) -> bool:
    holder = pallet.holder
    return isinstance(holder, Position) and holder.exit_reserved_by is None and pallet.request is None


def _check_estimated(fleet: Fleet, path: Sequence[Node], start: Node, goal: Node) -> None:
    """Raise `ValueError`, naming the fleet's router, unless `path` is a simple path of the graph's arcs from `start`
    to `goal`: the shape the energy estimate walks (0.18.0's charger estimate refused the rest with the travel's
    message). Nodes are compared by equality, so a caller's node equal to the graph's is accepted; a travel checks
    their identity when it follows a route (``travel._check_route``)."""
    problem = None
    if not path or path[0] != start:
        problem = f"it does not start at {start.id}"
    elif path[-1] != goal:
        problem = f"it does not end at {goal.id}"
    elif len(set(path)) != len(path):
        problem = "it visits a node twice"
    else:
        graph = fleet.graph
        for u, v in zip(path, path[1:], strict=False):
            if graph.arc_between(u, v) is None:
                problem = f"there is no arc from {u.id} to {v.id}"
                break
    if problem is not None:
        raise ValueError(
            f"{type(fleet.router).__name__} returned an invalid route from {start.id} to {goal.id}: {problem}"
        )


def _node(point: Node | Position) -> Node:
    """The node a route starts or ends at for `point`; a position stands for its node."""
    return point.node if isinstance(point, Position) else point
