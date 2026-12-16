"""The view of the decision round: what a slot may read of the live state.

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
    """The read-only picture of the live state that the coordinator gives every slot during a decision round.

    A slot receives the view in ``decide(view)`` and reads the model only through it. The view has queries and no
    command, and no random stream; its answers are numbers, tuples and the model's objects, never the model's internal
    lists. Outside a slot, ``coordinator.view`` is the same object. You never build one.

    Vehicles are those of the coordinator's fleets, always listed in id order. A query about a vehicle that is in none
    of those fleets raises ``ValueError``. The queries are grouped as on the reference page of the view: the round
    (:attr:`now`, :meth:`raised`, :meth:`fleets`, :meth:`requests`), the vehicles (:meth:`idle_vehicles`,
    :meth:`ready_vehicles`, :meth:`moving_vehicles`, :meth:`busy`, :meth:`charging`, :meth:`delayed`, :meth:`queue`,
    :meth:`node`, :meth:`level`, :meth:`capacity`), rest and make-way (:meth:`on_service_node`,
    :meth:`standard_target`, :meth:`made_way_from`, :meth:`move_returned`, :meth:`move_ended`), positions and pallets
    (:meth:`free_positions`, :meth:`first_free`, :meth:`pallets`), routes (:meth:`route_cost`, :meth:`energy`) and
    facilities (:meth:`stations`, :meth:`station_use`, :meth:`parking`, :meth:`parking_free`).
    """

    # The view shows what a real control system could know (vehicles, queues, battery levels, positions, pallets,
    # requests, places and route costs) and nothing of future demand. It returns copies (tuples, numbers) so that a
    # slot cannot change the model by changing an answer.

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
        """The triggers raised for this round, with their subjects.

        Returns:
            The pairs ``(trigger, subject)``, in the order they were first raised; a pair raised twice appears once.
                The subject is None for a trigger raised without one.
        """
        return self._raised()

    def fleets(self) -> tuple[Fleet, ...]:
        """The coordinator's fleets.

        Returns:
            The fleets, in the order they joined the coordinator.
        """
        return self._coordinator.fleets

    def requests(self) -> tuple[TransportRequest, ...]:
        """The open transport requests.

        Returns:
            The requests, in the order they were opened.
        """
        return self._coordinator.requests

    # Vehicles

    def _vehicles(self, fleet: Fleet | None) -> list[tuple[Fleet, AGV]]:
        fleets = self._coordinator.fleets if fleet is None else (fleet,)
        found = [(owner, agv) for owner in fleets for agv in owner.vehicles]
        found.sort(key=lambda pair: pair[1].id)
        return found

    def idle_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]:
        """The idle vehicles: nothing in progress, no queued mission and no charge.

        A vehicle has a charge from the charge decision until it leaves the station's node. Left out are a vehicle
        without a node, which is not placed, and, until the round's decisions end, a vehicle for which a ``Stay`` was
        applied in this round. The query reads no physical field, so it answers before the layout is prepared, where
        :meth:`node` raises ``LayoutNotReady``; a vehicle declared with a node counts as having one.

        Args:
            fleet: A fleet of the coordinator; None for every fleet.

        Returns:
            The vehicles, in id order.
        """
        # A vehicle with a Stay is left out so that a slot that keeps no memory of its answers is not asked about it
        # again in the same round; the other slots, asked again after the Stay, do not see it either.
        stayed = self._coordinator._stayed
        return tuple(
            agv for owner, agv in self._vehicles(fleet) if _idle(owner, agv) and agv not in stayed and agv._has_node()
        )

    def ready_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]:
        """The ready vehicles: a queued mission that starts when the round's decisions end.

        A ready vehicle has nothing in progress, a queued mission, no charge request waiting for a place and no retry
        delay of a give-up. A vehicle without a node is left out, as from :meth:`idle_vehicles`.

        Args:
            fleet: A fleet of the coordinator; None for every fleet.

        Returns:
            The vehicles, in id order.
        """
        return tuple(agv for owner, agv in self._vehicles(fleet) if _ready(owner, agv) and agv._has_node())

    def moving_vehicles(self, fleet: Fleet | None = None) -> tuple[AGV, ...]:
        """The vehicles on a rest or make-way move.

        Such a vehicle may also have a queued mission.

        Args:
            fleet: A fleet of the coordinator; None for every fleet.

        Returns:
            The vehicles, in id order.
        """
        return tuple(agv for owner, agv in self._vehicles(fleet) if owner.moving(agv))

    def busy(self, agv: AGV) -> bool:
        """Whether `agv` has work in progress, as :meth:`Fleet.busy <simulatte.intralogistics.fleet.Fleet.busy>`.

        A vehicle whose charge request is queued while it stands still, and a charged vehicle that has not yet left
        the station, are not busy, though they are not idle either.

        Args:
            agv: A vehicle of a fleet of the coordinator.

        Returns:
            True for a mission in progress, a rest or make-way move, or a charge travelling or charging.
        """
        return self._fleet(agv).busy(agv)

    def charging(self, agv: AGV) -> bool:
        """Whether `agv` has a charge, as :meth:`Fleet.charging <simulatte.intralogistics.fleet.Fleet.charging>`.

        Meanwhile the fleet refuses the vehicle a mission or another charge.

        Args:
            agv: A vehicle of a fleet of the coordinator.

        Returns:
            True from the charge decision until the vehicle leaves the station's node.
        """
        return self._fleet(agv).charging(agv)

    def delayed(self, agv: AGV) -> bool:
        """Whether `agv` stands out the retry delay of a give-up, as :meth:`Fleet.delayed
        <simulatte.intralogistics.fleet.Fleet.delayed>`.

        The give-up is of a mission, which is back at the head of the vehicle's queue, or of a charge's travel, whose
        place stays reserved while the vehicle waits in ``CHARGING_WAIT``. The vehicle goes on by itself when the delay
        ends; meanwhile it may be moved out of the way, and the stock rest slots leave it where it is.

        Args:
            agv: A vehicle of a fleet of the coordinator.

        Returns:
            True while the delay runs.
        """
        return self._fleet(agv).delayed(agv)

    def move_returned(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move of `agv`, when that move ended at this instant on the node it started from.

        An example is a travel given up at its first claim. Sending the same move again at this instant would end the
        same way.

        Args:
            agv: A vehicle of a fleet of the coordinator.

        Returns:
            ``"rest"``, ``"make_way"`` or ``"charging"`` while the vehicle still stands there; None otherwise, also for
                a move cut short by a mission or a charge and once another move is sent.
        """
        return self._fleet(agv).move_returned(agv)

    def move_ended(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move of `agv`, when that move ended at this instant, arrived or given up.

        The stock rest slots do not decide again a vehicle that may stay where it stands and became idle at this
        instant at the end of a move.

        Args:
            agv: A vehicle of a fleet of the coordinator.

        Returns:
            ``"rest"``, ``"make_way"`` or ``"charging"`` while the vehicle still stands where the move ended; None
                otherwise, also for a move cut short by a mission or a charge and once another move is sent.
        """
        return self._fleet(agv).move_ended(agv)

    def queue(self, agv: AGV) -> tuple[Mission, ...]:
        """The confirmed missions of `agv` that have not started.

        Args:
            agv: A vehicle of a fleet of the coordinator.

        Returns:
            The missions, in the order they will start.
        """
        return self._fleet(agv).queue(agv)

    def node(self, agv: AGV, *, pick_up: Position | None = None) -> Node:
        """The node the next travel of `agv` starts from, as :meth:`Fleet.start_node
        <simulatte.intralogistics.fleet.Fleet.start_node>`.

        For a vehicle on a rest or make-way move it is the node where it would come to rest if interrupted now;
        otherwise the node it stands on.

        Args:
            agv: A vehicle of a fleet of the coordinator.
            pick_up: The position a mission would pick up from. With it, the answer is where that mission would start:
                it differs only for a moving vehicle that would otherwise stop on a junction of the staging row the
                mission enters, while its route has a later node.

        Returns:
            The node.

        Raises:
            LayoutNotReady: The layout is not prepared yet.
            RuntimeError: The vehicle has no node.
        """
        return self._fleet(agv).start_node(agv, pick_up=pick_up)

    def level(self, agv: AGV) -> float | None:
        """The battery level of `agv` now, including the idle power drawn since the level was last accounted.

        Args:
            agv: A vehicle.

        Returns:
            The level, in the unit of the battery's capacity and floored at 0; None without a battery.
        """
        return agv.battery_level_now()

    def capacity(self, agv: AGV) -> float | None:
        """The battery capacity of `agv`.

        Args:
            agv: A vehicle.

        Returns:
            The capacity, in the unit the battery was declared with; None without a battery.
        """
        battery = agv.battery
        return None if battery is None else battery.capacity

    def on_service_node(self, agv: AGV, node: Node | None = None) -> bool:
        """Whether `agv` stands on a service node, a node where no vehicle may rest.

        Service nodes count only under a traffic controller that controls occupancy: under free flow the answer is
        always False.

        Args:
            agv: A vehicle of a fleet of the coordinator.
            node: A node to ask about instead of the vehicle's own: whether `agv` could not stay there as a target.

        Returns:
            True for a service node of the vehicle's fleet under a controller that controls occupancy.
        """
        fleet = self._fleet(agv)
        where = agv.current_node if node is None else node
        return fleet.traffic_controller.controls_occupancy and where in fleet.service_nodes

    def standard_target(self, agv: AGV, *, parking: bool = True) -> Node | None:
        """The node where the standard search would send `agv` to rest, or None.

        The search is the one the traffic controller makes for an idle vehicle (purpose ``rest``). It leaves out the
        nodes of :meth:`made_way_from`, the node of a parking area of the fleet that is a service node
        (:meth:`on_service_node`), and, for a vehicle whose next travel is already decided (a queued or reserved
        charge, or the retry delay of a mission), any node from which the router finds no route to that travel's goal.

        Args:
            agv: A vehicle of a fleet of the coordinator.
            parking: False to leave out every parking area's node of the fleet, as for the move off a service node of
                a vehicle whose charge request is queued.

        Returns:
            The node, or None when the search finds none.

        Raises:
            RunFailure: ``battery_depleted``, for a vehicle whose battery is empty.
        """
        # A node the vehicle made way from is left out because, sent back there to rest, it would be asked to make way
        # again by the vehicle it made way for, without end. A node with no route to the next decided travel is left
        # out and the search made again (MissionExecutor.reaches_next).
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
        """The nodes `agv` made way from in its current chain of make-way moves.

        The chain lasts until the vehicle starts a mission, or is idle where it blocks no waiting vehicle and may stay.
        Meanwhile those nodes are no rest target for :meth:`standard_target` and the stock rest slots.

        Args:
            agv: A vehicle of the coordinator's fleets.

        Returns:
            The nodes; empty when the vehicle is in no chain.
        """
        return frozenset(self._coordinator._chains.get(agv, ()))

    # The kept vehicles of the stock rest slots: not queries, so kept out of the interface. The slots keep a
    # vehicle through `_keep`; the coordinator forgets it when it takes work.

    def _kept(self, agv: AGV) -> bool:
        """Whether a stock rest slot keeps `agv` until a release concerns it."""
        return agv in self._coordinator._kept

    def _keep(self, agv: AGV) -> None:
        self._coordinator._keep(agv)

    # Positions and pallets

    def free_positions(self, holder: Holder) -> tuple[Position, ...]:
        """The free positions of `holder`.

        Args:
            holder: A holder of pallets (:class:`~simulatte.intralogistics.pallet.Holder`).

        Returns:
            The positions, in index order.
        """
        return holder.free_positions()

    def first_free(self, destination: Position | Holder, agv: AGV | None = None) -> Position | None:
        """The first free position of `destination`.

        Args:
            destination: A position, which is its own only candidate, or a holder, whose positions are tried in index
                order.
            agv: A vehicle; with it, only a position at which the holder lets that vehicle drop off counts (the
                holder's ``check_reachable``).

        Returns:
            The position, or None when there is none. None also for a holder that is no longer in the model, such as a
                truck that departed: the fleet would refuse it with ``holder_retired``.
        """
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
        """The pallets that stand at positions, a vehicle's load excluded.

        Args:
            sku: Only the pallets of this SKU; None for every SKU.
            holder: Only the pallets of this holder; None for every holder.
            available: Only the pallets that no mission takes (no exit reservation) and that have no open transport
                request.

        Returns:
            The pallets: those of `holder` in the order of its positions' indices, otherwise every pallet in creation
                order.
        """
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
        """The cost of the route that the fleet's router gives `agv` from `origin` to `destination`.

        A cost is in the router's own unit: compare it only with costs of the same router. A negative or NaN cost is
        returned as the router gave it. A position stands for its node; for a holder with an approach, the route
        leaves an origin position and reaches a destination position by the approach, as the travels do. A node inside a
        staging row is an end only when a position's approach leads to it or, as the origin, when the vehicle stands
        there; any other end inside a row costs ``inf``. The router is asked once per call.

        Args:
            agv: A vehicle of a fleet of the coordinator.
            origin: Where the route starts: a node or a position.
            destination: Where the route ends: a node or a position.
            load_weight: The weight the vehicle carries, as the router reads it.
            purpose: The purpose of the route request, as the router reads it.
            loaded: Whether the vehicle carries a pallet: it is then taken to leave `origin` after a pick-up and to
                reach `destination` for a drop-off; otherwise after a drop-off and for a pick-up.

        Returns:
            The cost; ``inf`` without a route. A vehicle with an empty battery that stands on the node of a charging
                station of its fleet has no route to another node.

        Raises:
            RunFailure: ``battery_depleted``, for a vehicle whose battery is empty, unless it stands on the node of a
                charging station of its fleet.
        """
        # An empty battery means overdrawn by idle power, or at exactly 0. A vehicle at 0 on its own station can
        # charge there but not move, hence no route to another node whatever the router. The route's shape is not
        # checked here: a travel checks it when it follows the route, energy() when it walks it.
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
        """The energy `agv` is estimated to draw on the router's route from `origin` to `destination`.

        The route is the one :meth:`route_cost` asks for, with purpose ``"travel"``. For a kinematic speed profile the
        estimate is the sum over the route's arcs of the energy of each arc at its speed limit, with the limits for
        `load_weight` at the battery level now; for another profile, the battery's estimate for the route's length at
        the profile's average speed over it.

        Args:
            agv: A vehicle of a fleet of the coordinator.
            origin: Where the route starts: a node or a position.
            destination: Where the route ends: a node or a position.
            load_weight: The weight the vehicle carries.
            loaded: Whether the vehicle carries a pallet, as for :meth:`route_cost`.

        Returns:
            The energy, in the unit of the battery's capacity; ``inf`` without a route, 0.0 without a battery.

        Raises:
            ValueError: The router's route is not a simple path of the graph's arcs from `origin` to `destination`;
                the message names the router.
            RunFailure: ``battery_depleted``, as for :meth:`route_cost`.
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
        # The route is composed with the holders' approaches as the travels compose it (lane_route): it leaves an
        # origin position by its approach reversed and reaches a destination position by its approach. A node of a lane
        # is accepted as an origin only when it is the vehicle's start node, with the part of its way out of its row
        # from there: the vehicle leaves by the side it entered, as Fleet.assign composes it.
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
        """The charging stations of `fleet`.

        Args:
            fleet: A fleet.

        Returns:
            The stations, in the order the fleet was given them.
        """
        return tuple(fleet.charging_stations)

    def station_use(self, station: ChargingStation) -> StationUse:
        """How the places of `station` are used now.

        Args:
            station: A charging station.

        Returns:
            The vehicles on their places (charging or not), the places reserved, the requests queued and the number of
                places.
        """
        return StationUse(len(station.occupants), len(station.reserved), len(station.queue), station.n_slots)

    def parking(self, fleet: Fleet) -> tuple[ParkingArea, ...]:
        """The parking areas of `fleet`.

        Args:
            fleet: A fleet.

        Returns:
            The areas, in the order the fleet was given them.
        """
        return tuple(fleet.parking_areas)

    def parking_free(self, area: ParkingArea) -> int:
        """The places of `area` available now.

        Args:
            area: A parking area.

        Returns:
            The capacity less the vehicles parked and the places reserved.
        """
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
    to `goal`: the shape the energy estimate walks. Nodes are compared by equality, so a caller's node equal to the
    graph's is accepted; a travel checks their identity when it follows a route (``travel._check_route``)."""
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
