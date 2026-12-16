"""Missions and the executor that carries out the missions, moves and charges of a fleet.

A :class:`Mission` moves one pallet from its position to a destination position with one vehicle. It is a plain object
with an id (``mission-<n>``, counted from 0 per environment), not a registry entity: what happens to it is
recorded as events and in the ``mission`` and ``queue`` of the vehicle that carries it out.

A :class:`MissionExecutor` belongs to one :class:`~simulatte.intralogistics.fleet.Fleet`. It is the
:class:`~simulatte.intralogistics.travel.TravelHost` of the fleet's travels and runs, for each vehicle, one activity
at a time: a mission, a move without a pallet or a charge. The fleet validates its commands and then asks the executor
to apply them; the executor takes no decision of its own.
"""

from __future__ import annotations

import weakref
from enum import Enum
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

import simpy

from simulatte._wire import wire_float
from simulatte.events import Deltas
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.control import Trigger
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    MissionConcluded,
    MissionStarted,
    MissionStateChanged,
    ServicePhase,
)
from simulatte.intralogistics.lanes import lane_route, live_lanes
from simulatte.intralogistics.routing import RouteRequest
from simulatte.intralogistics.travel import TravelExecutor, TravelOutcome

if TYPE_CHECKING:
    from collections.abc import Sequence

    from simpy.events import ProcessGenerator

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.charging import ChargingStation
    from simulatte.intralogistics.coordinator import TransportRequest
    from simulatte.intralogistics.fleet import Fleet, SendPurpose
    from simulatte.intralogistics.graph import LayoutGraph, Node
    from simulatte.intralogistics.lanes import Lane
    from simulatte.intralogistics.pallet import Operation, Pallet, Phase, Position
    from simulatte.intralogistics.parking import ParkingArea
    from simulatte.intralogistics.routing import Router
    from simulatte.intralogistics.traffic import TrafficController

__all__ = ["Mission", "MissionExecutor", "MissionState"]


class MissionState(Enum):
    """The states of a mission: ``confirmed`` until it starts (and again after a give-up of its unloaded
    travel), then ``unloaded_travel``, ``picking_up``, ``loaded_travel``, ``dropping_off``, ``leaving`` (only for a
    drop-off with a leave phase) and ``concluded``; a confirmed mission may be ``revoked``."""

    CONFIRMED = "confirmed"
    UNLOADED_TRAVEL = "unloaded_travel"
    PICKING_UP = "picking_up"
    LOADED_TRAVEL = "loaded_travel"
    DROPPING_OFF = "dropping_off"
    LEAVING = "leaving"
    CONCLUDED = "concluded"
    REVOKED = "revoked"


_OVER = frozenset({MissionState.CONCLUDED, MissionState.REVOKED})

_COUNTS: weakref.WeakKeyDictionary[Environment, list[int]] = weakref.WeakKeyDictionary()
"""The next mission number of each environment."""


def _next_id(env: Environment) -> str:
    count = _COUNTS.get(env)
    if count is None:
        count = _COUNTS[env] = [0]
    number = count[0]
    count[0] = number + 1
    return f"mission-{number}"


class Mission:
    """One pallet moved by one vehicle from its position to a destination position.

    :meth:`Fleet.assign <simulatte.intralogistics.fleet.Fleet.assign>` makes it and reserves the pallet's exit and the
    destination for it; you do not build one. Read its fields; change it only through the fleet's commands.

    Attributes:
        id: ``mission-<n>``, counted from 0 in each environment.
        fleet: The fleet whose vehicle carries it out.
        agv: The vehicle.
        pallet: The pallet it moves.
        origin: The pallet's position at the confirmation, or at the last replacement of the pallet.
        destination: The position it drops the pallet at.
        after: The mission it follows in the vehicle's queue; None when it follows none.
        request: The transport request it serves, set by the coordinator; None otherwise.
        state: Its :class:`MissionState`.
        confirmed_at: The time of the confirmation.
        started_at: The time of the last start; None before it starts.
        picked_up_at: The time the pallet came onto the vehicle; None before.
        dropped_off_at: The time the pallet went into the destination; None before.
        concluded_at: The time of the conclusion; None before.
        give_ups: The number of give-ups of its unloaded travel.
    """

    __slots__ = (
        "after",
        "agv",
        "concluded_at",
        "confirmed_at",
        "destination",
        "dropped_off_at",
        "fleet",
        "give_ups",
        "id",
        "origin",
        "pallet",
        "picked_up_at",
        "request",
        "started_at",
        "state",
    )

    def __init__(
        self, *, fleet: Fleet, agv: AGV, pallet: Pallet, origin: Position, destination: Position, after: Mission | None
    ) -> None:
        env = fleet.env
        self.id = _next_id(env)
        self.fleet = fleet
        self.agv = agv
        self.pallet = pallet
        self.origin = origin
        self.destination = destination
        self.after = after
        self.request: TransportRequest | None = None
        self.state = MissionState.CONFIRMED
        self.confirmed_at = float(env.now)
        self.started_at: float | None = None
        self.picked_up_at: float | None = None
        self.dropped_off_at: float | None = None
        self.concluded_at: float | None = None
        self.give_ups = 0

    @property
    def live(self) -> bool:
        """Whether the mission is neither concluded nor revoked."""
        return self.state not in _OVER

    def wire(self) -> dict[str, Any]:
        """The mission as the vehicle's recorded ``mission`` field holds it.

        Returns:
            A map with the keys ``id``, ``pallet``, ``origin`` and ``destination`` (ids) and ``state`` (the state's
                value).
        """
        return {
            "id": self.id,
            "pallet": self.pallet.id,
            "origin": self.origin.id,
            "destination": self.destination.id,
            "state": self.state.value,
        }

    def __repr__(self) -> str:
        return f"Mission({self.id!r}, {self.pallet.id} {self.origin.id} -> {self.destination.id}, {self.state.value})"


Activity = Literal["mission", "move", "charge", "queued"]
"""What a vehicle is doing: a mission in progress, a move without a pallet, a charge (its travel to the station and the
charge itself), or the wait in ``CHARGING_WAIT`` of a charge, standing still: its request queued, or its travel given up
with its place reserved, standing out the retry delay."""


class _Charge:
    """A charge of a vehicle, from the command until the vehicle leaves the station's node: ``queued`` (its request
    waits for a place), ``reserved`` (a place waits for it), ``charging`` (on its place) or ``done`` (the level was
    reached; the place is held until it leaves). It counts the give-ups of its travel (bounded by the traffic policy,
    as those of a move are) and keeps the retry delay of the last one while it runs."""

    __slots__ = ("delay", "give_ups", "phase", "station", "until")

    def __init__(self, station: ChargingStation, until: float) -> None:
        self.station = station
        self.until = until
        self.phase: Literal["queued", "reserved", "charging", "done"] = "queued"
        self.give_ups = 0  # the give-ups of its travel
        self.delay: object | None = None  # the retry delay in progress after a give-up; its identity tells a later one


class _Delay:
    """The retry delay of a mission given up; its identity tells a delay that was cut short from a later one."""

    __slots__ = ("mission",)

    def __init__(self, mission: Mission) -> None:
        self.mission = mission


class _Where(NamedTuple):
    """The ids a service's events name."""

    holder: str
    position: str
    agv: str
    mission: str


class _Entry(NamedTuple):
    """A lane and the in-row path from one of its access nodes to a position (a tail)."""

    lane: Lane
    tail: tuple[Node, ...]

    @property
    def junction(self) -> Node:
        """The junction of the tail's access node."""
        lane = self.lane
        return lane.junctions[0] if self.tail[0] == lane.nodes[0] else lane.junctions[1]


class _Ended(NamedTuple):
    """How a move that was not cut short ended."""

    time: float
    origin: Node | None  # the node it started from
    node: Node | None  # the node it ended on
    purpose: SendPurpose


class _Vehicle:
    """What the executor knows of one vehicle."""

    __slots__ = (
        "activity",
        "area",
        "charge",
        "delay",
        "ended",
        "entry",
        "give_ups",
        "origin",
        "parked",
        "pending",
        "preempted",
        "process",
        "purpose",
        "retry",
        "travelling",
        "trip",
    )

    def __init__(self) -> None:
        self.activity: Activity | None = None
        self.process: simpy.Process | None = None  # the process of a move, which a mission or a charge interrupts
        self.purpose: SendPurpose | None = None  # the purpose of a move
        self.area: ParkingArea | None = None  # the parking area whose place the move in progress has reserved
        self.parked: ParkingArea | None = None  # the area the vehicle is parked in
        self.charge: _Charge | None = None
        self.pending: Mission | None = None  # the mission that starts where an interrupted move comes to rest
        self.preempted = False  # the move in progress was interrupted
        self.travelling = False  # the move's process has started its travel, which an interrupt now stops
        self.delay: _Delay | None = None  # the retry delay in progress
        self.retry: float | None = None  # the delay of the give-up the travel in progress was allowed
        self.origin: Node | None = None  # the node the move in progress started from
        self.ended: _Ended | None = None  # the last move, unless it was cut short or another move was sent since
        self.give_ups = 0  # the give-ups of moves since the last move or mission that completed
        self.entry: _Entry | None = None  # the lane the vehicle entered and the tail it entered by, until it leaves
        self.trip: _Entry | None = None  # the lane and the tail of the travel in progress, while it runs


class MissionExecutor:
    """Carries out the missions, moves without a pallet and charges of the vehicles of one fleet.

    Each :class:`~simulatte.intralogistics.fleet.Fleet` makes one, as ``fleet.executor``; you do not build one, and you
    do not call its commands. The fleet validates every command and then asks the executor to apply it
    (:meth:`start`, :meth:`move`, :meth:`charge`, :meth:`revoked`); the executor takes no decision of its own. It runs
    one activity at a time per vehicle and is the :class:`~simulatte.intralogistics.travel.TravelHost` of the fleet's
    travels, so the travel executor calls :meth:`departed`, :meth:`may_give_up` and :meth:`give_ups` while it moves a
    vehicle. Its queries are read by the fleet and the view: use :class:`~simulatte.intralogistics.fleet.Fleet`
    and :class:`~simulatte.intralogistics.view.View` instead.

    Args:
        fleet: The fleet whose vehicles it runs.
    """

    # Failures: the executor fails a run only through the battery's drains (AGV._consume) and the travel executor. It
    # catches neither RunFailure nor Exception, and after a failure nothing of it runs again, so the state stays as it
    # was at the failure.
    #
    # Lanes: a travel to a position whose holder has an approach ends with that approach (its tail), and a travel of a
    # vehicle inside a row starts with the way out by the side it entered (head). A leg whose vehicle already stands on
    # its goal is not travelled, tail or not: the vehicle stays in its row and leaves it later by the side it entered.

    def __init__(self, fleet: Fleet) -> None:
        self.fleet = fleet
        self.travels = TravelExecutor(self)
        """The travel executor of the fleet's travels."""
        self._vehicles: dict[AGV, _Vehicle] = {}
        self._lanes: dict[Node, Lane] | None = None  # the lane of each lane node, computed at activation
        self._lane_nodes: frozenset[Node] = frozenset()
        fleet.env.on_activate(self._parked_at_start)

    def _parked_at_start(self) -> None:
        """Activation initializer: a vehicle that a parking area of the fleet recorded on its place before activation
        (``ParkingArea.arrive``) holds it until it departs. The lanes of the environment's holders are resolved, and a
        vehicle that stands on a node of a lane raises ``ValueError`` naming it and the lane: it would have no side it
        entered by."""
        lanes = self._lanes = self._find_lanes()
        self._lane_nodes = frozenset(lanes)
        for agv in self.fleet.vehicles:
            node = agv.current_node
            lane = None if node is None else lanes.get(node)
            if lane is not None:
                assert node is not None
                raise ValueError(f"{agv.id} stands on {node.id}, a node of {lane!r}; a vehicle may not start in a row")
        areas = self.fleet.parking_areas
        for agv in self.fleet.vehicles:
            for area in areas:
                if agv in area.parked:
                    self._record(agv).parked = area

    def _find_lanes(self) -> dict[Node, Lane]:
        """The lane of each node of a lane of a live holder of the environment."""
        return live_lanes(self.env)

    # TravelHost

    @property
    def env(self) -> Environment:
        return self.fleet.env

    @property
    def graph(self) -> LayoutGraph:
        return self.fleet.graph

    @property
    def router(self) -> Router:
        return self.fleet.router

    @property
    def traffic_controller(self) -> TrafficController:
        return self.fleet.traffic_controller

    @property
    def lookahead_margin(self) -> float:
        return self.fleet.lookahead_margin

    @property
    def parking_areas(self) -> Sequence[ParkingArea]:
        return self.fleet.parking_areas

    @property
    def service_nodes(self) -> frozenset[Node]:
        return self.fleet.service_nodes

    @property
    def lane_nodes(self) -> frozenset[Node]:
        """The nodes of every lane of the environment's holders (``Holder.lanes``), computed at activation; before
        activation, those of the live holders now."""
        if self._lanes is None:
            return frozenset(self._find_lanes())
        return self._lane_nodes

    def head(self, agv: AGV) -> tuple[Node, ...]:
        """The way out of its staging row that the next travel of `agv` starts with.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            While the vehicle stands on the tail by which it entered its row, that tail reversed from its node to the
                tail's access node; otherwise ``()``.
        """
        # A travel with a tail records the tail when the vehicle moves from the junction onto the tail's access node;
        # the record is cleared when the vehicle moves from that access node to its junction (departed).
        record = self._vehicles.get(agv)
        entry = None if record is None else record.entry
        if entry is None:
            return ()
        tail = entry.tail
        node = agv.current_node
        if node not in tail:
            return ()
        return tail[tail.index(node) :: -1]

    def departed(self, agv: AGV, node: Node) -> None:
        """Record that `agv` leaves `node`; the travel executor calls it.

        A parking place the vehicle holds there is freed (``parking.left``, ``PLACE_FREED``), and so is a station place
        whose charge ended (``charging.left``, ``PLACE_FREED``); the station's oldest queued request then gets the place
        and starts its charge travel at once. Then the fleet's ``rules.departed`` is called, whatever the node.

        Args:
            agv: A vehicle of the fleet.
            node: The node it leaves.
        """
        # The record of head() follows the vehicle; the direction is told by the travel in progress, not by the
        # protocol. A departure from the access node of the tail it entered by clears it unless the travel in progress
        # goes along that tail (into the row: a route that ends with a tail enters its access node from the junction
        # and leaves it for the row, and any other route leaves it for the junction). A departure from the junction of
        # the travel's tail records that tail (the next node of such a route is the access node).
        record = self._record(agv)
        entry, trip = record.entry, record.trip
        if entry is not None and node == entry.tail[0] and not (trip is not None and trip.tail[0] == node):
            record.entry = None  # out of the row, to its junction
        if trip is not None and node == trip.junction:
            record.entry = trip  # onto the access node of the travel's tail
        area = record.parked
        if area is not None and area.node == node:
            record.parked = None
            area.leave(agv)
            self._raise(Trigger.PLACE_FREED, area)
        charge = record.charge
        if charge is not None and charge.phase == "done" and charge.station.node == node:
            record.charge = None
            station = charge.station
            granted = station.leave(agv)
            self._raise(Trigger.PLACE_FREED, station)
            if granted is not None:
                owner = granted.fleet
                assert owner is not None  # a station's queue holds the requests of fleets' vehicles
                owner.executor.granted(granted)
        self.fleet.rules.departed(agv, node)

    def may_give_up(self, agv: AGV, retry_after: float) -> bool:
        """Whether the waiting travel of `agv` may give up now; the travel executor asks it for the traffic policy.

        Never with a pallet on board. For a mission's or a charge's travel, `retry_after` is kept as the retry delay
        until the travel ends; a move that gives up ends with no delay.

        Args:
            agv: A vehicle of the fleet.
            retry_after: The retry delay the traffic policy allows the give-up, in simulated time.

        Returns:
            True when the vehicle is on a mission, a move or a charge's travel and carries no pallet.
        """
        record = self._vehicles.get(agv)
        if agv.loaded or record is None or record.activity not in ("mission", "move", "charge"):
            return False
        if record.activity != "move":
            record.retry = retry_after
        return True

    def give_ups(self, agv: AGV) -> int:
        """The number of give-ups of the travel of `agv` so far, which the traffic policy bounds.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            Those of its mission in progress; on a rest or make-way move, the vehicle's give-ups of moves since its last
                move that arrived or its last mission that concluded; on a charge's travel, those of the charge; 0
                otherwise.
        """
        mission = agv.mission
        if mission is not None:
            return mission.give_ups
        record = self._vehicles.get(agv)
        if record is None:
            return 0
        if record.activity == "move":
            return record.give_ups
        charge = record.charge
        return charge.give_ups if record.activity == "charge" and charge is not None else 0

    # Queries, for the fleet

    def busy(self, agv: AGV) -> bool:
        """Whether `agv` has work in progress, which :meth:`Fleet.busy <simulatte.intralogistics.fleet.Fleet.busy>`
        answers.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True for a mission in progress, a move, or a charge travelling or charging.
        """
        record = self._vehicles.get(agv)
        return record is not None and record.activity in ("mission", "move", "charge")

    def moving(self, agv: AGV) -> bool:
        """Whether `agv` is on a rest or make-way move, which a mission or a charge may interrupt.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True while such a move is under way.
        """
        record = self._vehicles.get(agv)
        return record is not None and record.activity == "move" and record.purpose in ("rest", "make_way")

    def charging(self, agv: AGV) -> bool:
        """Whether `agv` has a charge.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True from the charge command until the vehicle leaves the station's node.
        """
        record = self._vehicles.get(agv)
        return record is not None and record.charge is not None

    def delayed(self, agv: AGV) -> bool:
        """Whether `agv` stands out the retry delay of a give-up.

        The give-up is of a mission, which is back at the head of the queue and ready when the delay ends, also during
        a make-way move made meanwhile; or of a charge's travel, whose place stays reserved and which starts again
        when the delay ends or at the end of a move made meanwhile.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True while the delay runs.
        """
        record = self._vehicles.get(agv)
        if record is None:
            return False
        charge = record.charge
        return record.delay is not None or (charge is not None and charge.delay is not None)

    def move_returned(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move of `agv`, when that move ended at this instant on the node it started from.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            The purpose while the vehicle still stands there; None otherwise, also for a move cut short by a mission
                or a charge and for a vehicle sent another move since.
        """
        ended = self._ended_now(agv)
        return None if ended is None or ended.node != ended.origin else ended.purpose

    def move_ended(self, agv: AGV) -> SendPurpose | None:
        """The purpose of the last move of `agv`, when that move ended at this instant, arrived or given up.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            The purpose while the vehicle still stands where the move ended; None otherwise, also for a move cut short
                by a mission or a charge and for a vehicle sent another move since.
        """
        ended = self._ended_now(agv)
        return None if ended is None else ended.purpose

    def _ended_now(self, agv: AGV) -> _Ended | None:
        """How the last move of `agv` ended, when it ended at the current time on the node where the vehicle stands."""
        record = self._vehicles.get(agv)
        ended = None if record is None else record.ended
        if ended is None or ended.time != float(self.env.now) or agv.current_node != ended.node:
            return None
        return ended

    def reaches_next(self, agv: AGV, node: Node) -> bool:
        """Whether the fleet's router finds a route from `node` to where `agv` must go next.

        Where it must go next is work already decided: the station of a charge whose place is queued or reserved
        (purpose ``charging``), else the origin of the mission whose retry delay it stands out (purpose ``travel``,
        ending with the origin's pick-up approach, as the leg is travelled). A move to a node for which the answer is
        False would leave that travel without a route.

        Args:
            agv: A vehicle of the fleet.
            node: The node the next travel would start from.

        Returns:
            Whether a route exists; True for a vehicle with no such work, and when `node` is the goal.
        """
        record = self._vehicles.get(agv)
        if record is None:
            return True
        tail: tuple[Node, ...] = ()
        charge = record.charge
        if charge is not None and charge.phase in ("queued", "reserved"):
            goal, purpose = charge.station.node, "charging"
        elif record.delay is not None and agv.queue:
            origin = agv.queue[0].origin
            goal, purpose, tail = origin.node, "travel", origin.holder.approach(origin, "pick_up")
        else:
            return True
        if goal == node:
            return True
        request = RouteRequest(agv, node, goal, 0.0, purpose=purpose)
        view = self.traffic_controller.view
        return lane_route(self.router, view, request, lane_nodes=self.lane_nodes, tail=tail) is not None

    def waiting_to_charge(self, agv: AGV) -> bool:
        """Whether `agv` stands still in ``CHARGING_WAIT`` with a charge.

        Args:
            agv: A vehicle of the fleet.

        Returns:
            True while its request is queued at a full station, or while its charge's travel, given up, stands out the
                retry delay with its place reserved.
        """
        record = self._vehicles.get(agv)
        return record is not None and record.activity == "queued"

    # Commands, applied for the fleet once it validated them

    def start(self, mission: Mission) -> None:
        """Start `mission`, the next of its vehicle's queue; the fleet and the coordinator call it.

        It starts at once or, for a vehicle on a rest or make-way move, where the interrupted move comes to rest. A
        retry delay in progress ends.

        Args:
            mission: A confirmed mission, the first of its vehicle's queue.

        Raises:
            ValueError: The mission is not the next of its vehicle's queue, or the vehicle has another activity in
                progress.
        """
        agv = mission.agv
        if mission.state is not MissionState.CONFIRMED or not agv.queue or agv.queue[0] is not mission:
            raise ValueError(f"{mission.id} is not the next mission of {agv.id}")
        record = self._record(agv)
        if record.activity == "move":
            self._preempt(agv, record, mission)
            return
        if record.activity is not None:
            raise ValueError(f"{agv.id} cannot start {mission.id}: its {record.activity} is in progress")
        self._begin(mission, record)

    def move(self, agv: AGV, target: Node, purpose: SendPurpose) -> None:
        """Move `agv` without a pallet to `target`, as :meth:`Fleet.send <simulatte.intralogistics.fleet.Fleet.send>`
        validated it.

        The vehicle is ``UNLOADED_TRAVEL`` at once, travels with `purpose`, then is ``IDLE`` with ``VEHICLE_IDLE``.
        A vehicle whose charge request is queued is ``CHARGING_WAIT`` again instead, and a charge whose place is
        reserved, its travel given up before the move, starts its travel again. A parking place the fleet reserved at
        `target` becomes the vehicle's when the move ends on `target`; a move that ends elsewhere releases it
        (``stopped``). During a make-way move the retry delay of a give-up keeps running, and the vehicle goes on
        afterwards as after a delay that was not interrupted.

        Args:
            agv: A vehicle of the fleet.
            target: The node to move to.
            purpose: ``"rest"``, ``"make_way"`` or ``"charging"``.

        Raises:
            ValueError: The vehicle has a mission, a move or a charge in progress.
        """
        record = self._record(agv)
        if record.activity in ("mission", "move", "charge"):
            raise ValueError(f"{agv.id} cannot move: its {record.activity} is in progress")
        record.area = next((a for a in self.fleet.parking_areas if a.node == target and agv in a.reserved), None)
        record.activity, record.purpose, record.preempted = "move", purpose, False
        record.origin, record.ended = agv.current_node, None
        agv.transition_to(AGVState.UNLOADED_TRAVEL)
        record.process = self.env.process(self._move(agv, target, purpose, record))

    def charge(self, agv: AGV, station: ChargingStation, until: float) -> None:
        """Charge `agv` at `station`, as :meth:`Fleet.charge <simulatte.intralogistics.fleet.Fleet.charge>` validated
        it.

        With a place available it is reserved and the vehicle travels to the station's node (purpose ``charging``),
        occupies the place on arrival, charges in ``CHARGING`` and is then ``IDLE`` there with ``VEHICLE_IDLE``, or
        ready with a queued mission. Without one the request joins the station's queue and the vehicle waits in
        ``CHARGING_WAIT`` where it stands, with ``VEHICLE_IDLE``, until a place is reserved for it. A vehicle on a rest
        or make-way move stops first; a retry delay in progress ends.

        Args:
            agv: A vehicle of the fleet.
            station: A charging station of the fleet.
            until: The level to charge to, as a share of the capacity.

        Raises:
            ValueError: The vehicle has a charge, or a mission in progress.
        """
        record = self._record(agv)
        if record.charge is not None or record.activity in ("mission", "charge", "queued"):
            raise ValueError(f"{agv.id} cannot charge now")
        record.delay = None
        charge = record.charge = _Charge(station, until)
        if station.available > 0:
            station.reserve(agv)
            charge.phase = "reserved"
        else:
            station.request(agv)
        if record.activity == "move":
            self._preempt(agv, record, None)
            return
        self._charge_from_rest(agv, record)

    def granted(self, agv: AGV) -> None:
        """Start the charge travel of `agv`, for which a place of the station whose queue held its request was reserved.

        The executor of the fleet whose vehicle freed the place calls it. The travel starts now where the vehicle
        stands, or where its move comes to rest.

        Args:
            agv: A vehicle of the fleet whose charge request was queued.
        """
        record = self._record(agv)
        charge = record.charge
        assert charge is not None and charge.phase == "queued"
        charge.phase = "reserved"
        if record.activity == "move":
            self._preempt(agv, record, None)
        else:
            self._charge_from_rest(agv, record)

    def revoked(self, mission: Mission, *, head: bool = False) -> None:
        """Update the vehicle of `mission` after :meth:`Fleet.revoke <simulatte.intralogistics.fleet.Fleet.revoke>`
        revoked it.

        A vehicle standing out the retry delay of that mission is ``IDLE`` at once, and a move it interrupted no longer
        starts the mission where the vehicle comes to rest. A ready vehicle whose next mission it was is raised
        ``VEHICLE_IDLE`` with an empty queue, ``VEHICLE_READY`` with a follower, so that the round's end and the slots
        see it.

        Args:
            mission: The revoked mission.
            head: Whether it was the first of its vehicle's queue.
        """
        agv = mission.agv
        record = self._vehicles.get(agv)
        if record is not None and record.pending is mission:
            record.pending = None
        if record is not None and record.delay is not None and record.delay.mission is mission:
            record.delay = None
            if record.activity is None:  # on a make-way move it is idle where the move ends
                agv.transition_to(AGVState.IDLE)
                self._idle_or_ready(agv)
        elif head and (record is None or record.activity is None):
            self._idle_or_ready(agv)

    # Vehicles

    def _record(self, agv: AGV) -> _Vehicle:
        record = self._vehicles.get(agv)
        if record is None:
            record = self._vehicles[agv] = _Vehicle()
        return record

    def _raise(self, trigger: Trigger, subject: object) -> None:
        coordinator = self.fleet._coordinator
        if coordinator is not None:
            coordinator.raise_trigger(trigger, subject)

    def _idle_or_ready(self, agv: AGV) -> None:
        """`agv` is ``IDLE`` with nothing in progress: with a queued mission it is ready (the next mission starts at
        once without a coordinator, else ``VEHICLE_READY``); otherwise it is idle (``VEHICLE_IDLE``, and without a
        coordinator the traffic controller is told)."""
        coordinator = self.fleet._coordinator
        if agv.queue:
            if coordinator is None:
                self.start(agv.queue[0])
            else:
                coordinator.raise_trigger(Trigger.VEHICLE_READY, agv)
        elif coordinator is None:
            self.traffic_controller.idle(agv)
        else:
            coordinator.raise_trigger(Trigger.VEHICLE_IDLE, agv)

    def passing(self, origin: Position) -> frozenset[Node]:
        """The nodes on which a move interrupted for a mission that picks up at `origin` does not come to rest.

        This holds while the move's route has a later node: the mission's travel would claim the row from such a node
        and wait for it on the row's way out.

        Args:
            origin: The position the mission picks up from.

        Returns:
            The junctions of the staging row that the mission's first travel enters by its approach; empty for an
                origin outside a row.
        """
        return self.travels.tail_junctions(origin.holder.approach(origin, "pick_up"))

    # A mission or a charge given to a vehicle on a rest or make-way move interrupts the move: its parking reservation
    # is released at once and the new work starts where the vehicle comes to rest, the node TravelExecutor.stop_node
    # predicts.
    def _preempt(self, agv: AGV, record: _Vehicle, mission: Mission | None) -> None:
        """Interrupt the rest or make-way move of `agv` for a mission (`mission`) or a charge (its record): the parking
        reservation of the move is released at once (``preempted``); the work starts where the vehicle comes to rest,
        which for a mission is past the nodes of :meth:`passing` while the move's route has a later node
        (``TravelExecutor.stop_beyond``)."""
        if mission is not None:
            record.pending = mission
        area = record.area
        if area is not None:
            record.area = None
            area.release(agv, "preempted")
            self._raise(Trigger.PLACE_FREED, area)
        process = record.process
        if record.preempted:
            return
        record.preempted = True
        if not record.travelling:  # its process has not run yet: the move ends where the vehicle stands, untravelled
            return
        assert process is not None
        self.travels.stop_beyond(agv, frozenset() if mission is None else self.passing(mission.origin))
        if self.env.active_process is process:  # asked from inside the move itself: interrupt once it yields
            self.env.timeout(0).callbacks.append(lambda _: process.interrupt("preempted"))
        else:
            process.interrupt("preempted")

    def _travel(
        self,
        agv: AGV,
        record: _Vehicle,
        goal: Node,
        *,
        loaded: bool,
        purpose: str,
        state: AGVState,
        tail: tuple[Node, ...] = (),
    ) -> ProcessGenerator:
        """A travel of `agv` to `goal` in the vehicle state `state`, ending with `tail`; nothing changes for a vehicle
        on the goal, whatever the tail (it stays in its row, if it is in one). A router that finds no route for it
        raises ``ValueError`` naming the router (raised by the travel). The delay of a give-up allowed during the
        travel is kept only when the travel gives up."""
        if agv.current_node == goal:
            return TravelOutcome.ARRIVED
        if agv.state is not state:
            agv.transition_to(state)
        outcome: TravelOutcome | None = None
        lanes = self._lanes
        lane = None if not tail or lanes is None else lanes.get(tail[0])
        record.trip = None if lane is None else _Entry(lane, tail)
        try:
            outcome = yield from self.travels.travel(agv, goal, loaded=loaded, purpose=purpose, tail=tail)
        finally:
            record.trip = None
            if outcome is not TravelOutcome.GAVE_UP:
                record.retry = None
        return outcome

    # Moves

    def _move(self, agv: AGV, target: Node, purpose: SendPurpose, record: _Vehicle) -> ProcessGenerator:
        state = AGVState.UNLOADED_TRAVEL
        outcome = None  # pre-empted: the vehicle is at rest where the interrupt brought it, or never left
        if not record.preempted:
            record.travelling = True
            try:
                outcome = yield from self._travel(agv, record, target, loaded=False, purpose=purpose, state=state)
            except simpy.Interrupt:
                pass
        if outcome is not None:  # a move that ended by itself, not cut short
            record.ended = _Ended(float(self.env.now), record.origin, agv.current_node, purpose)
            record.give_ups = 0 if outcome is TravelOutcome.ARRIVED else record.give_ups + 1  # until a move arrives
        area = record.area
        if area is not None:
            record.area = None
            if outcome is TravelOutcome.ARRIVED or (outcome is not None and agv.current_node == target):
                area.arrive(agv)
                record.parked = area
            else:
                area.release(agv, "stopped")
                self._raise(Trigger.PLACE_FREED, area)
        record.activity = record.purpose = record.process = None
        record.preempted = record.travelling = False
        pending, record.pending = record.pending, None
        charge = record.charge
        if charge is not None and charge.phase in ("queued", "reserved"):
            # a charge decided during the move, or a request queued before it (granted meanwhile or not)
            self._charge_from_rest(agv, record)
        elif pending is not None and pending.state is MissionState.CONFIRMED and agv.queue[:1] == (pending,):
            self._begin(pending, record)
        elif record.delay is not None:  # a make-way move made during a retry delay that goes on: a wait again
            agv.transition_to(AGVState.TRAFFIC_WAIT)
        else:
            agv.transition_to(AGVState.IDLE)
            self._idle_or_ready(agv)

    # Charges

    def _charge_from_rest(self, agv: AGV, record: _Vehicle) -> None:
        """The charge of `agv`, standing still: its travel to the station when a place is reserved for it, else the wait
        in ``CHARGING_WAIT``."""
        charge = record.charge
        assert charge is not None
        if charge.phase == "reserved":
            record.activity = "charge"
            charge.delay = None  # a retry delay in progress ends: the travel starts again now
            if agv.current_node != charge.station.node and agv.state is not AGVState.UNLOADED_TRAVEL:
                agv.transition_to(AGVState.UNLOADED_TRAVEL)
            self.env.process(self._charging(agv, record, charge))
            return
        record.activity = "queued"
        agv.transition_to(AGVState.CHARGING_WAIT)
        if self.fleet._coordinator is None:
            self.traffic_controller.idle(agv)
        else:
            self._raise(Trigger.VEHICLE_IDLE, agv)

    def _charging(self, agv: AGV, record: _Vehicle, charge: _Charge) -> ProcessGenerator:
        station = charge.station
        state = AGVState.UNLOADED_TRAVEL
        outcome = yield from self._travel(agv, record, station.node, loaded=False, purpose="charging", state=state)
        if outcome is TravelOutcome.GAVE_UP:
            self._charge_returned(agv, record, charge)
            return
        station.arrive(agv)
        charge.phase = "charging"
        agv.transition_to(AGVState.CHARGING)
        yield from station.recharge(agv, charge.until)
        charge.phase = "done"
        record.activity = None
        agv.transition_to(AGVState.IDLE)
        self._idle_or_ready(agv)

    def _charge_returned(self, agv: AGV, record: _Vehicle, charge: _Charge) -> None:
        """The travel of `charge` gave up: the charge counts the give-up and keeps its reserved place; the vehicle
        stands out the retry delay in ``CHARGING_WAIT`` where it stopped (``VEHICLE_IDLE``), then its travel starts
        again, unless a move made meanwhile started it at its end."""
        retry = self._retry_of(agv, record)
        charge.give_ups += 1
        record.activity = "queued"
        agv.transition_to(AGVState.CHARGING_WAIT)
        delay = charge.delay = object()
        if self.fleet._coordinator is None:
            self.traffic_controller.idle(agv)
        else:
            self._raise(Trigger.VEHICLE_IDLE, agv)
        self.env.timeout(retry).callbacks.append(lambda _: self._charge_retry(agv, charge, delay))

    def _charge_retry(self, agv: AGV, charge: _Charge, delay: object) -> None:
        """The retry delay `delay` of `charge` ended: unless a move started the travel again meanwhile, or is in
        progress and will at its end, the travel starts again now."""
        record = self._vehicles[agv]
        if record.charge is not charge or charge.delay is not delay:
            return
        charge.delay = None
        if record.activity == "queued":
            self._charge_from_rest(agv, record)

    def _retry_of(self, agv: AGV, record: _Vehicle) -> float:
        """The delay of the give-up the travel of `agv` just ended with, taken from its record; ``RuntimeError`` when
        the controller ended the travel with ``GaveUp`` without asking the ``give_up`` hook."""
        retry, record.retry = record.retry, None
        if retry is None:
            raise RuntimeError(
                f"{type(self.traffic_controller).__name__} ended a travel of {agv.id} with GaveUp without asking its "
                "give_up hook"
            )
        return retry

    def _refuse_give_up(self, agv: AGV, outcome: TravelOutcome) -> None:
        """Fail loudly when a travel that may not give up ended with ``GAVE_UP``: only a controller that ends a travel
        with ``GaveUp`` without asking the ``give_up`` hook can cause it."""
        if outcome is TravelOutcome.GAVE_UP:
            raise RuntimeError(
                f"{type(self.traffic_controller).__name__} ended a travel of {agv.id} that may not give up with GaveUp"
            )

    # Missions

    def _begin(self, mission: Mission, record: _Vehicle) -> None:
        """`mission` starts: it leaves its vehicle's queue (``mission.started``), enters ``unloaded_travel`` and its
        process runs."""
        agv, env = mission.agv, self.env
        record.activity, record.delay = "mission", None
        agv.queue = agv.queue[1:]
        agv.mission = mission
        mission.started_at = float(env.now)
        if env.wants(MissionStarted):
            env.emit(
                MissionStarted(
                    mission=mission.id,
                    agv=agv.id,
                    deltas=Deltas.build()
                    .remove(agv.id, "queue", mission.id)
                    .set(agv.id, "mission", mission.wire())
                    .done(),
                )
            )
        self._state(mission, MissionState.UNLOADED_TRAVEL, "started")
        env.process(self._mission(mission, record))

    def _state(self, mission: Mission, state: MissionState, reason: str) -> None:
        """`mission`, in progress, enters `state` (``mission.state_changed``)."""
        previous, mission.state = mission.state, state
        env, agv = self.env, mission.agv
        if env.wants(MissionStateChanged):
            env.emit(
                MissionStateChanged(
                    mission=mission.id,
                    agv=agv.id,
                    state=state.value,
                    previous=previous.value,
                    reason=reason,
                    deltas=Deltas.build().set(agv.id, "mission", mission.wire()).done(),
                )
            )

    # A mission: the unloaded travel to the origin's node, the pick-up service, the loaded travel to the destination's
    # node, the drop-off service and the conclusion. A vehicle already on a travel's goal does not change state for it.
    def _mission(self, mission: Mission, record: _Vehicle) -> ProcessGenerator:
        agv, origin, destination = mission.agv, mission.origin, mission.destination
        tail = origin.holder.approach(origin, "pick_up")
        state = AGVState.UNLOADED_TRAVEL
        outcome = yield from self._travel(
            agv, record, origin.node, loaded=False, purpose="travel", state=state, tail=tail
        )
        if outcome is TravelOutcome.GAVE_UP:
            self._returned(mission, record)
            return
        yield from self._service(mission, "pick_up")
        self._state(mission, MissionState.LOADED_TRAVEL, "picked_up")
        tail = destination.holder.approach(destination, "drop_off")
        state = AGVState.LOADED_TRAVEL
        outcome = yield from self._travel(
            agv, record, destination.node, loaded=True, purpose="travel", state=state, tail=tail
        )
        self._refuse_give_up(agv, outcome)
        yield from self._service(mission, "drop_off")
        self._conclude(mission, record)

    def _conclude(self, mission: Mission, record: _Vehicle) -> None:
        agv, env = mission.agv, self.env
        mission.concluded_at = float(env.now)
        left = mission.state is MissionState.LEAVING
        self._state(mission, MissionState.CONCLUDED, "left" if left else "dropped_off")
        agv.mission = None
        if env.wants(MissionConcluded):
            env.emit(
                MissionConcluded(
                    mission=mission.id, agv=agv.id, deltas=Deltas.build().set(agv.id, "mission", None).done()
                )
            )
        self.fleet.rules.concluded(mission)
        record.activity, record.give_ups = None, 0  # a mission that completes resets the give-ups of moves
        agv.transition_to(AGVState.IDLE)
        self._idle_or_ready(agv)

    # Give-ups. An unloaded travel may give up when the traffic policy says so: the mission goes back to confirmed at
    # the head of the vehicle's queue, counts the give-up, and the vehicle stands out the retry delay in TRAFFIC_WAIT
    # where it stopped; then it is IDLE and the mission starts again, or the coordinator is told that the vehicle is
    # ready. Meanwhile it may be moved out of the way: the delay keeps running during the move. A revocation of the
    # mission meanwhile makes it IDLE at once (where the move ends, on a move), and a charge ends the delay. A loaded
    # travel never gives up. A charge's travel that gives up keeps its reserved place and counts the give-up on the
    # charge (_charge_returned). A rest or make-way move that gives up ends where the vehicle stopped, with no delay;
    # the vehicle counts the give-ups of its moves until one of its moves arrives or one of its missions concludes,
    # and a move's give_ups hook answers that count, which the traffic policy bounds.
    def _returned(self, mission: Mission, record: _Vehicle) -> None:
        """The unloaded travel of `mission` gave up: the mission goes back to ``confirmed`` at the head of the
        queue and counts the give-up; the vehicle stands out the retry delay in ``TRAFFIC_WAIT`` where it stopped
        (``MISSION_RETURNED``), then is ``IDLE`` and ready."""
        agv, env = mission.agv, self.env
        retry = self._retry_of(agv, record)
        mission.give_ups += 1
        previous, mission.state = mission.state, MissionState.CONFIRMED
        agv.mission = None
        agv.queue = (mission, *agv.queue)
        if env.wants(MissionStateChanged):
            env.emit(
                MissionStateChanged(
                    mission=mission.id,
                    agv=agv.id,
                    state=MissionState.CONFIRMED.value,
                    previous=previous.value,
                    reason="gave_up",
                    deltas=Deltas.build().set(agv.id, "mission", None).insert(agv.id, "queue", 0, mission.id).done(),
                )
            )
        record.activity = None
        agv.transition_to(AGVState.TRAFFIC_WAIT)  # the travel's state came back with the give-up: the delay is a wait
        delay = record.delay = _Delay(mission)
        if self.fleet._coordinator is None:
            self.traffic_controller.idle(agv)
        else:
            self._raise(Trigger.MISSION_RETURNED, mission)
        env.timeout(retry).callbacks.append(lambda _: self._retry(agv, delay))

    def _retry(self, agv: AGV, delay: _Delay) -> None:
        """The retry delay `delay` of `agv` ended: unless it was cut short, the vehicle is ``IDLE`` and ready, at once
        or, on a make-way move, where the move ends."""
        record = self._vehicles[agv]
        if record.delay is not delay:
            return
        record.delay = None
        if record.activity == "move":  # a make-way move made during the delay: ready where it ends
            return
        agv.transition_to(AGVState.IDLE)
        self._idle_or_ready(agv)

    # Services

    # A service is the holder's, in phases. The lock of service_lock is requested first, and until it is granted the
    # vehicle is OPERATIONAL_WAIT; then the mission enters picking_up or dropping_off and the vehicle SERVICE;
    # holder.service is called and the vehicle's base time drawn, in that order. Then come the before phase, one
    # timeout of the holder's extra plus the base time, the physical event (the pallet onto the vehicle or into the
    # position, then the holder's picked_up or dropped_off), the after phase and, for a drop-off, the leave phase in
    # the mission state leaving; then the lock is released. A phase drains the battery for its distance at its end; a
    # phase of duration 0 takes no time and is not reported. A service with a phase or a lock is opened and closed
    # through the holder's _begin_service and _end_service, which emit the service events with the holder's deltas
    # (right after the base time is drawn, and before the lock is released).
    def _service(self, mission: Mission, operation: Operation) -> ProcessGenerator:
        agv, env = mission.agv, self.env
        pick = operation == "pick_up"
        position = mission.origin if pick else mission.destination
        holder = position.holder
        lock = holder.service_lock(position)
        request = None
        if lock is not None:
            request = lock.request()
            if not request.triggered:
                agv.transition_to(AGVState.OPERATIONAL_WAIT)
                yield request
        self._state(mission, MissionState.PICKING_UP if pick else MissionState.DROPPING_OFF, "arrived")
        if agv.state is not AGVState.SERVICE:
            agv.transition_to(AGVState.SERVICE)
        pallet = mission.pallet
        service = holder.service(position, pallet, agv, operation)
        if pick and service.leave is not None:
            raise ValueError(f"{holder.id}: a pick-up at {position.id} has no leave phase; only a drop-off may leave")
        base = agv.sample_load_time() if pick else agv.sample_unload_time()
        reported = request is not None or any(
            phase is not None for phase in (service.before, service.after, service.leave)
        )
        where = _Where(holder.id, position.id, agv.id, mission.id) if reported else None
        if where is not None:
            holder._begin_service(position, agv, mission, operation)
        yield from self._phase(mission, service.before, where)
        duration = service.extra + base
        if duration > 0:
            self._report_phase(where, "base", duration, 0.0)
            yield env.timeout(duration)
        if pick:
            position._take(agv)
            mission.picked_up_at = float(env.now)
            holder.picked_up(position, pallet)
        else:
            position._place(pallet)
            mission.dropped_off_at = float(env.now)
            holder.dropped_off(position, pallet)
        yield from self._phase(mission, service.after, where)
        if service.leave is not None:
            self._state(mission, MissionState.LEAVING, "dropped_off")
            yield from self._phase(mission, service.leave, where)
        if where is not None:
            holder._end_service(position, agv, mission, operation)
        if lock is not None and request is not None:
            lock.release(request)

    def _phase(self, mission: Mission, phase: Phase | None, where: _Where | None) -> ProcessGenerator:
        """One timed phase of a service, then the drain of its distance; nothing for a phase of duration 0."""
        if phase is None or phase.duration == 0:
            return
        self._report_phase(where, phase.name, phase.duration, phase.distance)
        yield self.env.timeout(phase.duration)
        if phase.distance > 0:
            self._drain(mission, phase)

    def _report_phase(self, where: _Where | None, name: str, duration: float, distance: float) -> None:
        """``service.phase`` for a phase that starts now, of a service that reports its events (`where`)."""
        env = self.env
        if where is not None and env.wants(ServicePhase):
            env.emit(
                ServicePhase(
                    holder=where.holder,
                    position=where.position,
                    agv=where.agv,
                    mission=where.mission,
                    phase=name,
                    duration=duration,
                    distance=distance,
                    deltas=Deltas.EMPTY,
                )
            )

    def _drain(self, mission: Mission, phase: Phase) -> None:
        """Drain the energy of `phase`'s distance at its average speed, with the pallet's weight when the pallet is on
        board; a drain below zero fails the run (cause ``service``). Nothing without a battery."""
        agv = mission.agv
        battery = agv.battery
        if battery is None:
            return
        distance = phase.distance
        weight = float(mission.pallet.sku.weight) if phase.loaded else 0.0
        energy = battery.estimate_energy(distance, weight, distance / phase.duration)
        if not energy >= 0:
            raise ValueError(
                f"AGVType {agv.agv_type.name!r}: depletion_fn returned {energy} for the phase {phase.name!r} of "
                f"{mission.id} (distance {distance}, load {weight}); it must be >= 0"
            )
        before = battery.level
        agv._consume(energy, "service", purpose="service", distance=distance)
        env = self.env
        if battery.level != before and env.wants(AgvBatteryChanged):
            level = wire_float(battery.level)
            env.emit(
                AgvBatteryChanged(agv=agv.id, battery=level, deltas=Deltas.build().set(agv.id, "battery", level).done())
            )
