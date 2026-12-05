from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator
    from enum import StrEnum

    from simulatte.intralogistics.charging import ChargingStation
    from simulatte.intralogistics.coordinator import TransportRequest
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.parking import ParkingArea
    from simulatte.intralogistics.view import View

from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.control import Assign, Charge, Send, Trigger, Wait
from simulatte.intralogistics.pallet import Position

# ── Rest slots of the decision round (design §5.4, W55, W56) ──────────


class _RestSlot:
    """What the stock rest slots share: their triggers, their retry delay and the vehicles they examine (design §5.4,
    W55, W56, companion F-13)."""

    listens: frozenset[StrEnum] = frozenset({Trigger.VEHICLE_IDLE, Trigger.PLACE_FREED})

    def __init__(self, *, retry_after: float = 1.0) -> None:
        if not (math.isfinite(retry_after) and retry_after > 0):
            raise ValueError(f"retry_after must be finite and > 0, got {retry_after!r}")
        self.retry_after = retry_after

    def decide(self, view: View) -> Send | Wait | None:
        """The rest move of the first vehicle, in fleet order and then id order, that is at rest and either must move
        or was raised ``VEHICLE_IDLE`` this round, and for which :meth:`_move` names one; else a ``Wait`` when a vehicle
        that must move has none and some vehicle is busy outside a wait or ready (:func:`_progressing`); else None.

        A vehicle whose rest move ended at the current time without leaving its node (``view.move_returned``, for
        example a travel given up at its first claim) is skipped at this instant, as one with no move: sent again now,
        the move would end the same way, at the same instant, without end (the guard ``Coordinator.make_way`` has for
        make-way moves)."""
        raised = _raised(view, Trigger.VEHICLE_IDLE)
        stuck = False
        for agv in _in_fleet_order(view):
            if not _at_rest(view, agv):
                continue
            must = _must_move(view, agv)
            if not must and not _contains(tuple(raised), agv):
                continue
            if view.move_returned(agv) == "rest":
                stuck = stuck or must
                continue
            send = self._move(view, agv, must)
            if send is not None:
                return send
            stuck = stuck or must
        if stuck and _progressing(view):
            return Wait(view.now + self.retry_after)
        return None

    def _move(self, view: View, agv: AGV, must: bool) -> Send | None:
        """The rest move of `agv`, at rest; `must` tells whether it may not stay where it stands."""
        return _off_service_node(view, agv) if must else None


class StayInPlace(_RestSlot):
    """The idle vehicle stays where it is, unless it may not rest there (design §5.4, W55, W56, companion F-13).

    As a rest slot of the decision round (:meth:`decide`, asked at ``VEHICLE_IDLE`` and ``PLACE_FREED``) it examines,
    in fleet order and then id order, every vehicle that must move, not only those raised this round: a vehicle at rest
    (nothing in progress and no queued mission, read as not ``view.busy`` with an empty ``view.queue``) that has charged
    and still stands on its station's node, under any traffic controller, since it holds the place and takes no mission
    until it leaves (W48, W55); and a vehicle at rest on a service node (``view.on_service_node``, never under free
    flow), which includes a vehicle queued at a full station in ``CHARGING_WAIT``. For the first that has a node of the
    standard search (``view.standard_target``) it answers ``Send(agv, target, "rest")``; a target that is the node of a
    parking area of the vehicle's fleet with a place available is sent as that area, so that the place is reserved. A
    vehicle whose charge request is queued is never sent to park: its search leaves the parking areas' nodes out.
    Staying anywhere else is the absence of a decision.

    When a vehicle that must move has no target (the standard search finds no node) and some vehicle of the view is
    busy, with a mission, a move or a charge in progress, and not in ``TRAFFIC_WAIT`` or ``OPERATIONAL_WAIT``, or is
    ready (``view.ready_vehicles``: its queued mission starts at the end of the round), so that the network can still
    change by itself, it answers ``Wait(until=now + retry_after)`` and is asked again then (the coordinator keeps one
    pending retry per slot; W66 in part). A vehicle in a retry delay (``view.delayed``) or whose charge request is
    queued at a full station is not ready and does not count, nor does a wait, which may never end. Otherwise it
    answers None, so that a run without a horizon ends: the vehicle stays where it is, a charged one on its station,
    holding the place, until a later ``VEHICLE_IDLE`` or ``PLACE_FREED`` asks again, which may never come (on a service
    node it may keep a vehicle waiting behind it for good, and with staging areas hold a row). `retry_after`,
    keyword-only, is finite and above 0 (``ValueError`` otherwise).

    A vehicle whose rest move ended at the current time without leaving its node (for example its first claim given
    up, ``view.move_returned``) is not sent again at that instant. When it must move it counts as one that has no
    target, so the ``Wait`` above brings it back one ``retry_after`` later while some vehicle is busy outside a wait
    or ready (and None otherwise: it stays until a later ``VEHICLE_IDLE`` or ``PLACE_FREED``); when it need not move it
    stays where it is.
    """


# ── Stock slots of the decision round (design §5.4, W8, W54, W56) ──────


def _raised(view: View, *triggers: Trigger) -> list[AGV]:
    """The vehicles of the view's fleets raised with one of `triggers` this round, once each, in id order (a subject
    raised by user code that is not such a vehicle is ignored)."""
    ours = {id(agv) for fleet in view.fleets() for agv in fleet.vehicles}
    found: dict[str, AGV] = {}
    for trigger, subject in view.raised():
        if isinstance(subject, AGV) and id(subject) in ours and any(trigger is member for member in triggers):
            found[subject.id] = subject
    return [found[ident] for ident in sorted(found)]


def _fleet(view: View, agv: AGV) -> Fleet:
    """The fleet of the view that holds `agv`, one of the vehicles :func:`_raised` returns."""
    return next(fleet for fleet in view.fleets() if any(agv is vehicle for vehicle in fleet.vehicles))


def _route_cost(
    view: View, agv: AGV, origin: Node | Position, destination: Node | Position, **options: object
) -> float:
    """``view.route_cost`` as a ranking reads it, as 0.18.0's rankings read a route: a route of negative or NaN cost
    raises ``ValueError`` naming the router, where the view passes it on. ``inf`` is read as no route, as the slots
    do."""
    cost: float = view.route_cost(agv, origin, destination, **options)  # ty: ignore[invalid-argument-type]
    if cost < 0 or math.isnan(cost):
        raise ValueError(
            f"{type(_fleet(view, agv).router).__name__} returned a route of cost {cost} from {origin.id} to "
            f"{destination.id}; a route cost must not be negative or NaN"
        )
    return cost


def _at_rest(view: View, agv: AGV) -> bool:
    """Whether `agv` has nothing in progress and no queued mission: idle, queued at a full station standing still
    (whatever its queue: it is not ready until it has charged), or charged and not yet gone from the station. A vehicle
    standing out the retry delay of a give-up (``view.delayed``) is not: it goes on by itself when the delay ends, and a
    move now would spend energy no charging rule budgets."""
    return not view.busy(agv) and not view.delayed(agv) and (not view.queue(agv) or _queued(view, agv))


def _contains(vehicles: tuple[AGV, ...], agv: AGV) -> bool:
    return any(agv is vehicle for vehicle in vehicles)


def _charged_on_station(view: View, agv: AGV) -> bool:
    """Whether `agv`, at rest, has charged and still stands on its station's node: it has a charge (held until it leaves
    that node) and is ``IDLE``, not waiting in ``CHARGING_WAIT`` for a place."""
    if not view.charging(agv) or agv.state is not AGVState.IDLE:
        return False
    node = view.node(agv)
    return any(station.node == node for station in view.stations(_fleet(view, agv)))


def _queued(view: View, agv: AGV) -> bool:
    """Whether `agv` has a charge and waits in ``CHARGING_WAIT``: its request queued at a full station or, in a retry
    delay (``view.delayed``, which :func:`_at_rest` leaves out), its travel given up with its place reserved."""
    return view.charging(agv) and agv.state is AGVState.CHARGING_WAIT


def _must_move(view: View, agv: AGV) -> bool:
    """Whether `agv`, at rest, may not stay where it stands: it has charged and stands on its station's node, or it
    stands on a service node under a traffic controller that controls occupancy (W55, W56, companion F-13)."""
    return _charged_on_station(view, agv) or view.on_service_node(agv)


_WAITS = frozenset({AGVState.TRAFFIC_WAIT, AGVState.OPERATIONAL_WAIT})


def _progressing(view: View) -> bool:
    """Whether some vehicle of the view's fleets will produce an event by itself: one busy (``view.busy``) and in
    neither ``TRAFFIC_WAIT`` nor ``OPERATIONAL_WAIT``, or one ready (``view.ready_vehicles``: a queued mission that
    starts at the end of the round, no charge request waiting for a place, no retry delay). A rest slot's retry counts
    on no other vehicle: a wait may never end, nor may a charge request queued at a full station, and a vehicle in a
    retry delay goes on when the delay ends without raising a trigger a rest slot listens to.

    A retry not made is not always safe: the vehicle that must move stays where it stands until a later
    ``VEHICLE_IDLE`` or ``PLACE_FREED``, which may never come, and on a service node it may keep a vehicle waiting
    behind it for good (with staging areas, hold a row). The retry stops there so that a run without a horizon ends
    (W66 in part, Davide, 2026-12-05)."""
    ready = view.ready_vehicles()
    return any((view.busy(agv) and agv.state not in _WAITS) or _contains(ready, agv) for agv in _in_fleet_order(view))


def _in_fleet_order(view: View) -> list[AGV]:
    """The vehicles of the view's fleets that have a node, in fleet order, then id order within a fleet: a vehicle
    without a node is not placed and has no route (``view.node`` raises for it), so a rest slot leaves it where it is,
    as ``view.idle_vehicles`` leaves it out."""
    return [
        agv
        for fleet in view.fleets()
        for agv in sorted(fleet.vehicles, key=lambda vehicle: vehicle.id)
        if agv._has_node()
    ]


def _off_service_node(view: View, agv: AGV) -> Send | None:
    """The rest move of :class:`StayInPlace` for `agv`, which is at rest and must move: to the node of the standard
    search, a node of a parking area with a place available named as that area; for a vehicle whose charge request is
    queued, a search without the parking areas' nodes. None when the search finds no node."""
    queued = _queued(view, agv)
    target = view.standard_target(agv, parking=not queued)
    if target is None:
        return None
    if not queued:
        for area in view.parking(_fleet(view, agv)):
            if area.node == target and view.parking_free(area) > 0:
                return Send(agv, area, "rest")
    return Send(agv, target, "rest")


# Dispatch


_DISPATCH_TRIGGERS: frozenset[StrEnum] = frozenset(
    {Trigger.REQUEST_OPENED, Trigger.VEHICLE_IDLE, Trigger.POSITION_FREED, Trigger.PALLET_CREATED, Trigger.TIMER}
)


def _servable(view: View) -> Iterator[tuple[TransportRequest, list[tuple[AGV, float, Position]]]]:
    """The open requests that can be served now, in opening order, each with its candidates: the idle vehicles whose
    origin holder lets them pick the pallet up (``check_reachable``), for which ``view.first_free(destination, agv)``
    is a position (the destination holder lets them drop off there), whose type is compatible with the pallet and that
    position, and that have a route to the pallet and from the pallet to the position with its weight (the routes
    ``Fleet.assign`` requires), in fleet then id order, each with the cost of the route to the pallet (unloaded, from
    ``view.node``) and its position. A request whose destination has no free position at all is skipped at once."""
    for request in view.requests():
        pallet = request.pallet
        origin = pallet.holder
        if not isinstance(origin, Position) or origin.exit_reserved_by is not None:
            continue
        if view.first_free(request.destination) is None:
            continue
        candidates: list[tuple[AGV, float, Position]] = []
        for fleet in view.fleets():
            for agv in view.idle_vehicles(fleet):
                if origin.holder.check_reachable(origin, agv, "pick_up") is not None:
                    continue
                position = view.first_free(request.destination, agv)
                if position is None:
                    continue
                compatible = agv.agv_type.compatible
                if not (compatible(pallet) and compatible(position)):
                    continue
                cost = _route_cost(view, agv, view.node(agv), origin, loaded=False)
                if not math.isfinite(cost):
                    continue
                weight = float(pallet.sku.weight)
                if math.isfinite(_route_cost(view, agv, origin, position, load_weight=weight, loaded=True)):
                    candidates.append((agv, cost, position))
        if candidates:
            yield request, candidates


class NearestIdle:
    """Dispatch slot: the nearest idle vehicle carries the oldest request it can serve (design §5.4).

    Asked at ``REQUEST_OPENED``, ``VEHICLE_IDLE``, ``POSITION_FREED``, ``PALLET_CREATED`` and ``TIMER``. It takes the
    open requests in opening order and answers for the first one it can serve: its pallet stands at a position with no
    exit reservation, and some idle vehicle of a fleet may pick it up there (the origin holder's ``check_reachable``),
    has a position ``view.first_free(destination, agv)`` (the first free position whose holder lets it drop off there),
    has a type compatible with the pallet and that position, and has a finite ``view.route_cost`` from
    ``view.node(agv)`` to the pallet's position (unloaded) and from there to the position (with the pallet's weight).
    The vehicle of least ``(cost, id)`` gets ``Assign(pallet, position, agv, request=request)`` with its position, so
    that ``Fleet.assign`` never refuses it for a holder's rule (``lane_blocked``, ``lane_conflict``, ``no_lift``). A
    request whose destination is full stays open and is served at a later round, such as the one a freed position
    raises; None when no request can be served.
    """

    listens: frozenset[StrEnum] = _DISPATCH_TRIGGERS

    def decide(self, view: View) -> Assign | None:
        for request, candidates in _servable(view):
            agv, _, position = min(candidates, key=lambda candidate: (candidate[1], candidate[0].id))
            return Assign(request.pallet, position, agv, request=request)
        return None


class RoundRobin:
    """Dispatch slot: the idle vehicles take the requests in turn (design §5.4).

    The requests and the candidates of :class:`NearestIdle` (idle, allowed by the holders' checks, compatible, with a
    route to the pallet), in fleet then id order; the vehicle is ``candidates[cursor % len(candidates)]``, with its
    position, and the cursor advances by one with each answer. As in 0.18.0, strict turns are not kept when the set of
    candidates changes between answers.
    """

    listens: frozenset[StrEnum] = _DISPATCH_TRIGGERS

    def __init__(self) -> None:
        self._cursor = 0

    def decide(self, view: View) -> Assign | None:
        for request, candidates in _servable(view):
            agv, _, position = candidates[self._cursor % len(candidates)]
            self._cursor += 1
            return Assign(request.pallet, position, agv, request=request)
        return None


# Rest


class NearestParking(_RestSlot):
    """Rest slot: an idle vehicle goes to the nearest parking area with a place (design §5.4).

    Asked at ``VEHICLE_IDLE`` and ``PLACE_FREED``. It examines, in fleet order and then id order, the vehicles at rest
    (nothing in progress and no queued mission, as :class:`StayInPlace` reads it) that were raised ``VEHICLE_IDLE`` this
    round or must move (those of :class:`StayInPlace`: charged and still on the station's node, or on a service node
    under a controller of occupancy), whether raised or not. A vehicle that stands on the node of a parking area of its
    fleet and need not move stays, and so does one that need not move and became idle at this instant at the end of a
    make-way move (``view.move_ended`` is ``"make_way"``): sent to park, it would go back towards the vehicles it made
    way for and ask them to make way in turn, each sent back to park as it became idle, for ever. For the others:
    ``Send(agv, area, "rest")`` to the area with a place available (``view.parking_free``) of least ``view.route_cost``
    (purpose ``rest``), ties by the fleet's order of its areas, leaving out an area on the vehicle's own node, an area
    on a node where it may not rest (a service node under a controller of occupancy, ``view.on_service_node``), from
    which it would have to move again, and an area on a node the vehicle made way from in its current chain of make-way
    moves (``view.made_way_from``), where it would be asked to make way again. When no area with a place has a route, it
    falls back to :class:`StayInPlace`'s rule for that vehicle (which moves it off a service node, and off its station
    once charged, when the standard search finds a node). A vehicle whose charge request is queued is never sent to a
    parking area, whose distance its level was not budgeted for: it gets :class:`StayInPlace`'s rule only, the move off
    a service node under a controller of occupancy, without the parking areas' nodes.

    A vehicle that must move and gets no move makes it answer ``Wait(until=now + retry_after)`` when some vehicle is
    busy outside a wait or ready, and None otherwise, as :class:`StayInPlace` does; `retry_after` is keyword-only,
    finite and above 0. None when no vehicle needs a move. A vehicle whose rest move ended at once where it started is
    skipped at that instant, as :class:`StayInPlace` does.
    """

    def _move(self, view: View, agv: AGV, must: bool) -> Send | None:
        if _queued(view, agv):
            return _off_service_node(view, agv) if must else None
        if not must and view.move_ended(agv) == "make_way":
            return None  # idle where it made way to and may stay: sent to park, it would displace another, for ever
        node = view.node(agv)
        areas = view.parking(_fleet(view, agv))
        if not must and any(area.node == node for area in areas):
            return None
        best: tuple[float, ParkingArea] | None = None
        made_way_from = view.made_way_from(agv)
        for area in areas:
            if (
                area.node == node
                or view.parking_free(area) < 1
                or view.on_service_node(agv, area.node)
                or area.node in made_way_from
            ):
                continue
            cost = _route_cost(view, agv, node, area.node, purpose="rest")
            if math.isfinite(cost) and (best is None or cost < best[0]):
                best = (cost, area)
        if best is not None:
            return Send(agv, best[1], "rest")
        return _off_service_node(view, agv) if must else None


# Charging


_CHARGING_TRIGGERS: frozenset[StrEnum] = frozenset({Trigger.VEHICLE_IDLE, Trigger.VEHICLE_READY})


def _check_until(until: float) -> None:
    if not (0.0 < until <= 1.0):
        raise ValueError(f"until must lie in (0, 1], got {until!r}")


def _check_share(name: str, value: float) -> None:
    if not (0.0 <= value <= 1.0):
        raise ValueError(f"{name} must lie in [0, 1], got {value!r}")


def _chargeable(view: View, until: float) -> Iterator[tuple[AGV, float, float, bool]]:
    """The vehicles a charging slot may answer for (W54), in id order: raised ``VEHICLE_IDLE`` or ``VEHICLE_READY`` this
    round, idle or ready now, without a charge, with a battery whose level is below ``until * capacity``. Each comes
    with its level, its capacity and whether it is ready. The fleet accepts a ``Charge`` of such a vehicle to `until`
    (``level_reached`` and ``vehicle_charging`` cannot occur)."""
    idle, ready = view.idle_vehicles(), view.ready_vehicles()
    for agv in _raised(view, Trigger.VEHICLE_IDLE, Trigger.VEHICLE_READY):
        is_ready = _contains(ready, agv)
        if not (is_ready or _contains(idle, agv)) or view.charging(agv):
            continue
        level, capacity = view.level(agv), view.capacity(agv)
        if level is None or capacity is None or not level < until * capacity:
            continue
        yield agv, level, capacity, is_ready


def _station(view: View, agv: AGV, level: float) -> ChargingStation | None:
    """The station `agv` charges at: of least ``view.route_cost`` from ``view.node(agv)`` (purpose ``charging``) among
    those whose ``view.energy`` the level covers, else of least route cost; ties by the fleet's order of its stations.
    None when no station has a route."""
    node = view.node(agv)
    nearest: tuple[float, ChargingStation] | None = None
    covered: tuple[float, ChargingStation] | None = None
    for station in view.stations(_fleet(view, agv)):
        cost = _route_cost(view, agv, node, station.node, purpose="charging")
        if not math.isfinite(cost):
            continue
        if nearest is None or cost < nearest[0]:
            nearest = (cost, station)
        if view.energy(agv, node, station.node) <= level and (covered is None or cost < covered[0]):
            covered = (cost, station)
    chosen = covered if covered is not None else nearest
    return None if chosen is None else chosen[1]


def _way_to_station(view: View, agv: AGV, origin: Node | Position) -> float:
    """The energy of `agv` from `origin` to the nearest station (least ``view.route_cost``, purpose ``charging``, ties
    by the fleet's order); ``inf`` when no station has a route from there."""
    nearest: tuple[float, ChargingStation] | None = None
    for station in view.stations(_fleet(view, agv)):
        cost = _route_cost(view, agv, origin, station.node, purpose="charging")
        if math.isfinite(cost) and (nearest is None or cost < nearest[0]):
            nearest = (cost, station)
    return math.inf if nearest is None else view.energy(agv, origin, nearest[1].node)


class ThresholdThenFull:
    """Charging slot, the reference: charge at a threshold, up to `until` of the capacity (design §5.4, W8, W54).

    Asked at ``VEHICLE_IDLE`` and ``VEHICLE_READY``. It answers only for a vehicle raised with one of them this round
    that is idle or ready, has no charge and has a battery whose level is below ``until * capacity``, so that it never
    returns a charge the fleet refuses. For the first such vehicle, in id order, whose ``level / capacity <=
    threshold``, it answers ``Charge(agv, station, until)`` at the station of least route cost among those whose energy
    (``view.energy`` from ``view.node(agv)``) the level covers, else at the station of least route cost, ties by the
    fleet's order; a vehicle for which no station has a route is skipped. A full station queues the vehicle. A ready
    vehicle keeps its mission confirmed and starts it when the charge has ended.

    `threshold` lies in ``[0, 1]`` and `until` in ``(0, 1]``, else ``ValueError``. A threshold at or above the level a
    rest move leaves (``threshold=1.0`` always) charges again after every rest move of a model that makes them.
    """

    listens: frozenset[StrEnum] = _CHARGING_TRIGGERS

    def __init__(self, threshold: float = 0.2, until: float = 1.0) -> None:
        _check_share("threshold", threshold)
        _check_until(until)
        self.threshold = threshold
        self.until = until

    def decide(self, view: View) -> Charge | None:
        for agv, level, capacity, _ in _chargeable(view, self.until):
            if not level / capacity <= self.threshold:
                continue
            station = _station(view, agv, level)
            if station is not None:
                return Charge(agv, station, self.until)
        return None


class EnergyAware:
    """Charging slot: charge before a mission the level does not cover, and an idle vehicle that has just the way to a
    station left (design §5.4, W54).

    Asked at ``VEHICLE_IDLE`` and ``VEHICLE_READY``, for the vehicles of :class:`ThresholdThenFull` (raised, idle or
    ready, without a charge, below ``until * capacity``), in id order. A ready vehicle is charged when its level is
    below the energy (``view.energy``, summed with ``math.fsum``) from its node to its next mission's origin
    (unloaded), from the origin to the destination (with the pallet's weight, ``loaded=True``) and from the destination
    to the nearest station (least route cost), plus ``reserve * capacity``. An idle vehicle is charged when its level
    is at most the energy from its node to the nearest station plus ``reserve * capacity``: with ``reserve=0.0``, a
    vehicle below that energy could no longer reach the station, so the idle rule compares with "at most". The
    station is chosen as :class:`ThresholdThenFull` chooses it, and the charge goes up to `until`.

    The reserve covers the moves that follow a charging decision, which neither rule sees: the rest slot is asked after
    the charging slot in the same round and moves a vehicle the charging slot left uncharged, and a make-way move may
    come at any time. ``reserve * capacity`` must cover the most energy a rest or make-way move of the model adds to
    the way to a station: the move, plus the way from its target to the nearest station, less the way from where it
    started. The default 0.0 covers a model without such moves only: after a mission that leaves just the way to the
    station, a move away from it can empty the battery. The charging slot is asked again at the ``VEHICLE_IDLE`` that
    ends a move. A ``Charge`` answered in a round at a station with a place makes the vehicle busy, so the rest slot
    asked after it in the same round does not move it. At a full station the request is queued and the vehicle, in
    ``CHARGING_WAIT`` where it stands, is not busy: the stock rest slots then make only the move off a service node,
    under a traffic controller that controls occupancy, and never send it to a parking area.

    `reserve` lies in ``[0, 1]`` and `until` in ``(0, 1]``, else ``ValueError``.
    """

    listens: frozenset[StrEnum] = _CHARGING_TRIGGERS

    def __init__(self, reserve: float = 0.0, until: float = 1.0) -> None:
        _check_share("reserve", reserve)
        _check_until(until)
        self.reserve = reserve
        self.until = until

    def decide(self, view: View) -> Charge | None:
        for agv, level, capacity, ready in _chargeable(view, self.until):
            node = view.node(agv)
            reserve = self.reserve * capacity
            if ready:
                mission = view.queue(agv)[0]
                origin, destination = mission.origin, mission.destination
                weight = float(mission.pallet.sku.weight)
                need = math.fsum(
                    (
                        view.energy(agv, node, origin),
                        view.energy(agv, origin, destination, load_weight=weight, loaded=True),
                        _way_to_station(view, agv, destination),
                        reserve,
                    )
                )
                if not level < need:
                    continue
            elif not level <= math.fsum((_way_to_station(view, agv, node), reserve)):
                continue
            station = _station(view, agv, level)
            if station is not None:
                return Charge(agv, station, self.until)
        return None
