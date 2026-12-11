"""Events of the intralogistics subsystem (spec §6.4, §6.5): fleet, AGVs, traffic, charging stations, parking areas,
pallets, missions and the coordinator's requests and decisions.

Every event is emitted after the state change it describes, and its deltas carry every change of ``agv``, ``fleet``,
``node``, ``buffer``, ``charging_station``, ``parking_area`` and ``coordinator`` state made since the previous event,
so replaying the deltas reproduces the live state at each event. Payload values come from data the transition already
computed. Missions are plain objects (design W14): their events change the ``mission`` and ``queue`` of the vehicle
that carries them out.
"""

from __future__ import annotations

from simulatte._wire import FrozenMap
from simulatte.events import DomainEvent, event_type

__all__ = [
    "AgvBatteryChanged",
    "AgvMoveEnded",
    "AgvMoveInterrupted",
    "AgvMoveStarted",
    "AgvPlaced",
    "AgvRouted",
    "AgvStateChanged",
    "ChargingEnded",
    "ChargingLeft",
    "ChargingRequested",
    "ChargingReserved",
    "ChargingStarted",
    "DecisionApplied",
    "FleetAgvAdded",
    "MissionConcluded",
    "MissionConfirmed",
    "MissionRevoked",
    "MissionStarted",
    "MissionStateChanged",
    "PalletCreated",
    "PalletMoved",
    "PalletRemoved",
    "ParkingEntered",
    "ParkingLeft",
    "ParkingReleased",
    "ParkingReserved",
    "PositionReleased",
    "PositionReserved",
    "RequestClosed",
    "RequestOpened",
    "ServiceEnded",
    "ServicePhase",
    "ServiceStarted",
    "TrafficDeadlock",
    "TrafficReleased",
    "TrafficReserved",
    "TrafficWaitEnded",
    "TrafficWaitStarted",
    "TrafficWaitStuck",
]


# --- fleet -------------------------------------------------------------------------------------------------


@event_type("fleet.agv_added", touches={"agv": ("fleet",)})
class FleetAgvAdded(DomainEvent):
    """A fleet took the AGV at construction; the AGV's owner field ``fleet`` becomes its id."""

    fleet: str
    agv: str


# --- AGVs --------------------------------------------------------------------------------------------------


@event_type("agv.state_changed", touches={"agv": ("state", "route")})
class AgvStateChanged(DomainEvent):
    """``AGV.transition_to`` ran; `previous` equals `state` when a mission re-enters its state (after charging).

    Its deltas also clear the AGV's ``route`` when a travel ended without an event of its own to clear it: a give-up,
    a route of one node (studio map spec §6.2).
    """

    agv: str
    state: str
    previous: str


@event_type("agv.placed", touches={"agv": ("node", "heading"), "node": ("agvs",)})
class AgvPlaced(DomainEvent):
    """The AGV was located at `node` without a movement segment.

    Emitted when an AGV is created at a node that is already bound (the node's ``agvs`` gains the AGV) and when
    ``current_node`` is assigned directly, which makes the AGV's ``heading`` unknown (None). Movement along the graph
    emits :class:`AgvMoveEnded` instead.
    """

    agv: str
    node: str | None
    previous: str | None


@event_type("agv.routed", touches={"agv": ("route",)})
class AgvRouted(DomainEvent):
    """The AGV took the route `nodes` (node ids) from `origin` to `destination`, of router cost `cost` (spec §11.2).

    `reason` is ``"travel"`` for a new travel, or for the route back to the goal after a step aside,
    ``"blocked"`` or ``"deadlock"`` for a reroute the traffic controller staged, ``"step_aside"`` for a step aside,
    and ``"rest"``, ``"make_way"`` or ``"charging"`` for a fleet's moves of those purposes. Its deltas set the AGV's
    ``route`` to ``{nodes, destination, reason}`` (studio map spec §6.2).
    """

    agv: str
    origin: str
    destination: str
    nodes: tuple[str, ...]
    cost: float
    reason: str


@event_type("agv.move_started", touches={"agv": ("motion",)})
class AgvMoveStarted(DomainEvent):
    """The AGV started a segment from `from_node` to `to_node` (spec §6.5), holding the claim that covers it.

    `motion` is the speed profile's motion description; the AGV's ``motion`` state holds the active segment.
    `t_end` is ``+inf`` for a stalled segment (a non-finite travel time).
    """

    agv: str
    from_node: str
    to_node: str
    t_end: float
    motion: FrozenMap
    loaded: bool


@event_type("agv.move_ended", touches={"agv": ("node", "battery", "motion", "heading", "route"), "node": ("agvs",)})
class AgvMoveEnded(DomainEvent):
    """The AGV reached `node` at the end of a segment; `battery` is its level after the segment's depletion and the
    idle power of its duration, null for a vehicle without a battery.

    Its deltas also set the AGV's ``heading`` to the direction of the segment, and clear its ``route`` when `node` is
    the route's last node. An AGV that passes `node` at speed starts its next segment at the same instant.

    A stalled segment (``t_end`` infinite) that is interrupted ends with this event at its departure node: `node` is the
    node the AGV never left and the deltas only clear the motion. A consumer that counts arrivals must check that the
    node changed.
    """

    agv: str
    node: str
    battery: float | None


@event_type("agv.move_interrupted", touches={"agv": ("route",)})
class AgvMoveInterrupted(DomainEvent):
    """The travel was interrupted and the AGV came to rest at `node` (spec §8.3).

    An interrupt received while the AGV waits for a claim takes effect at once, at the node where it waits; one
    received while it moves takes effect where it comes to rest, after ``agv.move_ended``: the end node of the
    segment for a rest-to-rest profile, the node it held last when the interrupt arrived for a run, and the departure
    node for a stalled segment, which is never left. `reason` is the
    interrupt cause when it is a string, otherwise ``"interrupted"``. It ends the travel: its deltas clear the AGV's
    ``route`` (studio map spec §6.2); ``agv.move_ended`` already cleared the motion.
    """

    agv: str
    node: str | None
    reason: str


@event_type("agv.battery_changed", touches={"agv": ("battery",)})
class AgvBatteryChanged(DomainEvent):
    """The battery level changed outside movement: a recharge at a charging station, idle power
    accounted at an event of the AGV outside a move (inside a move it is part of ``agv.move_ended``), or the drain of a
    service phase. Never emitted for a vehicle without a battery."""

    agv: str
    battery: float


# --- traffic -----------------------------------------------------------------------------------------------


_HOLDINGS = {"node": ("reserved_by",), "segment": ("forward", "backward"), "zone": ("reserved_by", "orientation")}


@event_type("traffic.reserved", touches=_HOLDINGS)
class TrafficReserved(DomainEvent):
    """The AGV took hold of `resources` (entity ids, in claim order): one event per grant or placement (spec §11.2).

    The deltas insert the AGV into each node's and zone's ``reserved_by`` and into each segment's ``forward`` or
    ``backward``, and set a corridor's ``orientation`` when it changes. A node without a binding is left out. A
    corridor claimed again with the orientation it already has is listed in `resources` with no delta, so an event
    can carry empty deltas.
    """

    agv: str
    resources: tuple[str, ...]


@event_type("traffic.released", touches=_HOLDINGS)
class TrafficReleased(DomainEvent):
    """The AGV let go of `resources` (entity ids): one event per release call that frees something (spec §11.2).

    The deltas remove the AGV from the lists :class:`TrafficReserved` inserted it into, and set a corridor's
    ``orientation`` back to null when its last oriented holder leaves.
    """

    agv: str
    resources: tuple[str, ...]


@event_type("traffic.wait_started", touches={"agv": ("wait",), "fleet": ("waits",)})
class TrafficWaitStarted(DomainEvent):
    """The AGV stopped to wait before entering `node`, the next node it means to enter (spec §11.2).

    `resources` are the ids of the resources the waiting claim still needs, `blockers` the ids of the AGVs that hold
    them (then of those whose earlier claims gate it) and `reason` is ``"occupied"``. Its deltas set the AGV's ``wait``
    to ``{since, node, resources, blockers}``, `since` the event's time (studio map spec §6.2), and add one to ``waits``
    of the AGV's fleet, if it has one (§6.6). That is what ``ReservationController`` does. In 0.18 the AGV's ``wait``
    is maintained by ``ReservationController`` only: a custom controller that emits this event leaves ``wait`` null,
    in the state and in the deltas alike. It may count the wait with
    :func:`~simulatte.intralogistics.traffic.count_traffic` and add
    :func:`~simulatte.intralogistics.traffic.counter_deltas` to the event's deltas, whether or not the event is
    wanted; if it does not, the counters stay at 0, again consistently, so a replay of the deltas equals the snapshot.
    """

    agv: str
    node: str
    resources: tuple[str, ...]
    blockers: tuple[str, ...]
    reason: str


@event_type("traffic.wait_ended", touches={"agv": ("wait",)})
class TrafficWaitEnded(DomainEvent):
    """A wait announced by ``traffic.wait_started`` ended; `node` is the same node.

    `reason` is the outcome: ``"granted"`` (``traffic.reserved`` follows), ``"rerouted"``, ``"stepped_aside"`` or
    ``"gave_up"`` (the controller staged that reaction) or ``"interrupted"`` (the request was withdrawn, for example
    because the waiting travel was interrupted). Its deltas set the AGV's ``wait`` to null.
    """

    agv: str
    node: str
    reason: str


@event_type("traffic.wait_stuck", touches={"fleet": ("stuck_waits",)})
class TrafficWaitStuck(DomainEvent):
    """The AGV's wait is stuck (spec §7.9): every blocker is idle or stalled, or waits in a wait that is stuck by the
    same rule.

    `blockers` maps each blocker's id to its disposition name (``IDLE``, ``WAITING``), or ``STALLED``
    for an AGV whose motion is stalled. It is emitted at a review that keeps the wait waiting, when a blocker comes to
    rest or stalls and does not move (``idle``), for the waits behind a wait just reported, and for a wait with no
    review scheduled when the controller is entered for something other than a grant or a release (a wait opens, a
    pending claim is withdrawn, a review ends, an AGV comes to rest or stalls), unless a review already scheduled will
    reach it. Emitted once per wait; it is a report, not a deadlock. Its deltas add one to ``stuck_waits`` of the AGV's
    fleet, if it has one (studio map spec §6.6); a custom controller that emits it must carry the same delta and count
    with :func:`~simulatte.intralogistics.traffic.count_traffic` whether or not the event is wanted.
    """

    agv: str
    blockers: FrozenMap


@event_type("traffic.deadlock", touches={"fleet": ("deadlocks",)})
class TrafficDeadlock(DomainEvent):
    """The waiting AGVs `agvs` (sorted ids) are deadlocked (spec §7.8).

    `victim` is the AGV whose reaction was staged and `action` that reaction (``"reroute"``, ``"step_aside"`` or
    ``"give_up"``); when no attempt succeeded `victim` is null and `action` is ``"unresolved"``, and the run then fails
    with ``RunFailure(deadlock)`` (design §5.7). Its deltas add one to ``deadlocks`` of each distinct fleet that has an
    AGV in the set, once however many of its AGVs are in it (studio map spec §6.6); a custom controller that emits it
    must carry the same deltas and count with :func:`~simulatte.intralogistics.traffic.count_traffic` whether or not
    the event is wanted.
    """

    agvs: tuple[str, ...]
    victim: str | None
    action: str


# --- charging stations -------------------------------------------------------------------------------------


@event_type("charging.started", touches={"charging_station": ("reserved", "slots_in_use")})
class ChargingStarted(DomainEvent):
    """The AGV arrived on the place reserved for it (``ChargingStation.arrive``) and its charge starts: the deltas
    remove it from the station's ``reserved`` and set ``slots_in_use``."""

    station: str
    agv: str


@event_type("charging.ended")
class ChargingEnded(DomainEvent):
    """The charge of the AGV at its place ended: no delta. The vehicle reached its level and keeps its place until it
    leaves the station's node (``charging.left``); no place is freed by this event (design W65). An interrupted
    charge does not end and emits none."""

    station: str
    agv: str


@event_type("charging.reserved", touches={"charging_station": ("reserved", "queue")})
class ChargingReserved(DomainEvent):
    """A place of the station was reserved for the AGV: at the decision of a charge (`from_queue` false), or for the
    oldest request of the queue when a place was freed (`from_queue` true, the deltas also remove it from ``queue``)."""

    station: str
    agv: str
    from_queue: bool


@event_type("charging.requested", touches={"charging_station": ("queue",)})
class ChargingRequested(DomainEvent):
    """A charge found no place available: the AGV's request joins the station's queue, first in first out, and
    nothing is reserved (design W48)."""

    station: str
    agv: str


@event_type("charging.left", touches={"charging_station": ("slots_in_use",)})
class ChargingLeft(DomainEvent):
    """The AGV's place is free: it left the station's node (``ChargingStation.leave``)."""

    station: str
    agv: str


# --- parking areas -----------------------------------------------------------------------------------------


@event_type("parking.entered", touches={"parking_area": ("reserved", "parked")})
class ParkingEntered(DomainEvent):
    """The AGV took a place of the parking area: it arrived on the place reserved for it (``ParkingArea.arrive``); the
    area's ``reserved`` loses it and its ``parked`` gains it."""

    area: str
    agv: str


@event_type("parking.left", touches={"parking_area": ("parked",)})
class ParkingLeft(DomainEvent):
    """The AGV released its parking place (``ParkingArea.leave``); the area's ``parked`` loses it."""

    area: str
    agv: str


@event_type("parking.reserved", touches={"parking_area": ("reserved",)})
class ParkingReserved(DomainEvent):
    """A place of the parking area was reserved for the AGV at the decision of a move to it."""

    area: str
    agv: str


@event_type("parking.released", touches={"parking_area": ("reserved",)})
class ParkingReleased(DomainEvent):
    """The reservation of the AGV ended without an arrival: `reason` is ``"preempted"`` (a mission or a charge
    interrupted the move) or ``"stopped"`` (the move ended elsewhere)."""

    area: str
    agv: str
    reason: str


# --- pallets and positions ---------------------------------------------------------------------------------


_HOLDERS = ("buffer", "stand", "rack", "staging_area", "truck")
"""The kinds of the holders of positions, whose state the pallet and position events touch."""
_PALLETS = {kind: ("pallets", "skus") for kind in _HOLDERS}
_RESERVATIONS = {kind: ("reserved", "exits") for kind in _HOLDERS}


@event_type("pallet.created", touches=_PALLETS)
class PalletCreated(DomainEvent):
    """A pallet of `sku` was created at `position` of `holder`; the holder's ``pallets`` and ``skus`` gain it."""

    pallet: str
    sku: str
    holder: str
    position: str
    tags: FrozenMap


@event_type("pallet.moved", touches={**_PALLETS, "agv": ("pallet",)})
class PalletMoved(DomainEvent):
    """The pallet went from `source` to `target`, each the id of a position or of a vehicle.

    The deltas remove the pallet from the holder of a source position and from ``pallet`` of a source vehicle, and
    add it to the holder of a target position and to ``pallet`` of a target vehicle.
    """

    pallet: str
    source: str
    target: str


@event_type("pallet.removed", touches=_PALLETS)
class PalletRemoved(DomainEvent):
    """The pallet left the model from `position` of `holder`; the holder's ``pallets`` and ``skus`` lose it."""

    pallet: str
    holder: str
    position: str


@event_type("position.reserved", touches=_RESERVATIONS)
class PositionReserved(DomainEvent):
    """A mission reserved `position`: for the pallet it brings (`exit` false, the holder's ``reserved``) or for the
    pallet it will take away (`exit` true, ``exits``)."""

    holder: str
    position: str
    mission: str
    exit: bool


@event_type("position.released", touches=_RESERVATIONS)
class PositionReleased(DomainEvent):
    """A reservation of `position` ended, with `reason` ``"arrived"``, ``"departed"``, ``"revoked"`` or
    ``"replaced"``."""

    holder: str
    position: str
    mission: str
    exit: bool
    reason: str


# --- missions and services ---------------------------------------------------------------------------------


@event_type("mission.confirmed", touches={"agv": ("mission", "queue")})
class MissionConfirmed(DomainEvent):
    """A mission was confirmed for `agv`: it moves `pallet` from the position `origin` to `destination`, after the
    mission `after` (null when it follows none). The deltas append it to the vehicle's ``queue``."""

    mission: str
    agv: str
    pallet: str
    origin: str
    destination: str
    after: str | None


@event_type("mission.started", touches={"agv": ("mission", "queue")})
class MissionStarted(DomainEvent):
    """The mission started: it leaves the vehicle's ``queue`` and becomes its ``mission``."""

    mission: str
    agv: str


@event_type("mission.state_changed", touches={"agv": ("mission", "queue")})
class MissionStateChanged(DomainEvent):
    """The mission went from `previous` to `state` (``MissionState`` values) for `reason`: ``"started"``,
    ``"arrived"`` (a service starts), ``"picked_up"``, ``"dropped_off"``, ``"left"`` or ``"gave_up"`` (the mission
    went back to the head of the vehicle's ``queue``). The deltas set the vehicle's ``mission``."""

    mission: str
    agv: str
    state: str
    previous: str
    reason: str


@event_type("mission.revoked", touches={"agv": ("queue",)})
class MissionRevoked(DomainEvent):
    """The confirmed mission was revoked: it leaves the vehicle's ``queue``."""

    mission: str
    agv: str


@event_type("mission.concluded", touches={"agv": ("mission",)})
class MissionConcluded(DomainEvent):
    """The mission ended; the vehicle's ``mission`` becomes null."""

    mission: str
    agv: str


@event_type("service.started", touches={"rack": ("serving",), "truck": ("inside",)})
class ServiceStarted(DomainEvent):
    """A service with a phase or a lock started at `position` of `holder`; `operation` is ``"pick_up"`` or
    ``"drop_off"``. A service of the base time only emits no service event."""

    holder: str
    position: str
    agv: str
    mission: str
    operation: str


@event_type("service.phase")
class ServicePhase(DomainEvent):
    """A phase of a service started: the holder's `phase` (a lift, a descent, a travel inside it) or ``"base"``, the
    holder's time and the vehicle's base time; `distance` is drained at its end. Only for a positive `duration`."""

    holder: str
    position: str
    agv: str
    mission: str
    phase: str
    duration: float
    distance: float


@event_type("service.ended", touches={"rack": ("serving",), "truck": ("inside",)})
class ServiceEnded(DomainEvent):
    """The service started by ``service.started`` ended, before its lock is released."""

    holder: str
    position: str
    agv: str
    mission: str
    operation: str


@event_type("truck.arrived", touches={"dock": ("truck",)})
class TruckArrived(DomainEvent):
    """The truck `truck` arrived at `dock`, which held none: the dock's ``truck`` becomes the truck."""

    truck: str
    dock: str


@event_type("truck.departed", touches={"dock": ("truck",)})
class TruckDeparted(DomainEvent):
    """The truck left `dock` with its `pallets` (their ids in position order), each already removed by a
    ``pallet.removed``: the dock's ``truck`` becomes null. ``entity.retired`` follows."""

    truck: str
    dock: str
    pallets: tuple[str, ...]


# --- the coordinator: transport requests and decisions -------------------------------------------------------


@event_type("request.opened", touches={"coordinator": ("requests",), "plant_coordinator": ("requests",)})
class RequestOpened(DomainEvent):
    """A transport request opened: `pallet` to `destination` (a position or a holder). The deltas append it to the
    coordinator's ``requests`` (kind ``coordinator``, or ``plant_coordinator`` for a plant's, W100; a subclass of the
    coordinator with a kind of its own takes these touches through its base kinds, W109)."""

    request: str
    pallet: str
    destination: str


@event_type("request.closed", touches={"coordinator": ("requests",), "plant_coordinator": ("requests",)})
class RequestClosed(DomainEvent):
    """A transport request closed for `reason`: ``"assigned"`` (served by `mission`) or ``"cancelled"`` (`mission`
    null). The deltas remove it from the coordinator's ``requests``."""

    request: str
    mission: str | None
    reason: str


@event_type("decision.applied")
class DecisionApplied(DomainEvent):
    """The decision round of `coordinator` applied `decision` (``"assign"``, ``"revoke"``, ``"replace_pallet"``,
    ``"send"``, ``"charge"``, ``"stay"`` or a layer's own) answered by `slot`; `subjects` are the ids it concerns."""

    coordinator: str
    slot: str
    decision: str
    subjects: tuple[str, ...]
