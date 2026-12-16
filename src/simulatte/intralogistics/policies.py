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
from simulatte.intralogistics.control import Assign, Charge, Send, Trigger
from simulatte.intralogistics.pallet import Position

# ── Rest slots of the decision round (design §5.4, W55, W56) ──────────


class _RestSlot:
    """What the stock rest slots share: their triggers and the vehicles they examine."""

    listens: frozenset[StrEnum] = frozenset({Trigger.VEHICLE_IDLE, Trigger.PLACE_FREED, Trigger.WAY_FREED})

    def decide(self, view: View) -> Send | None:
        """The rest move of the first vehicle, in fleet order and then id order, that is at rest and is due a decision,
        and for which :meth:`_move` names one; else None.

        A vehicle is due a decision when it was raised ``VEHICLE_IDLE`` this round, unless it may stay and that ends a
        move of ``Fleet.send``, whatever its purpose (``view.move_ended``): the rest decision is taken once, when a
        mission or a charge ends.
        A vehicle that must move is due one whenever it is at rest and not kept; one that got no move is kept until
        another vehicle releases what blocks it (``WAY_FREED`` with it as subject) or a ``PLACE_FREED`` is raised, and
        is due a decision again then.

        A vehicle whose rest move ended at the current time without leaving its node (``view.move_returned``, for
        example a travel given up at its first claim) is skipped at this instant, as one with no move: sent again now,
        the move would end the same way, at the same instant, without end (the guard ``Coordinator.make_way`` has for
        make-way moves)."""
        idle = tuple(_raised(view, Trigger.VEHICLE_IDLE))
        freed = tuple(_raised(view, Trigger.WAY_FREED))
        place = any(trigger is Trigger.PLACE_FREED for trigger, _ in view.raised())
        for agv in _in_fleet_order(view):
            if not _at_rest(view, agv):
                continue
            must = _must_move(view, agv)
            if must:
                due = _contains(idle, agv) or not view._kept(agv) or place or _contains(freed, agv)
            else:
                due = _contains(idle, agv) and view.move_ended(agv) is None
            if not due:
                continue
            if view.move_returned(agv) != "rest":
                send = self._move(view, agv, must)
                if send is not None:
                    return send
            if must:
                view._keep(agv)
        return None

    def _move(self, view: View, agv: AGV, must: bool) -> Send | None:
        """The rest move of `agv`, at rest; `must` tells whether it may not stay where it stands."""
        return _off_service_node(view, agv) if must else None


class StayInPlace(_RestSlot):
    """Rest slot: the idle vehicle stays where it is, unless it may not rest there.

    Asked at ``VEHICLE_IDLE``, ``PLACE_FREED`` and ``WAY_FREED``. A vehicle at rest (nothing in progress, no queued
    mission, not in a retry delay) must move in two cases:

    - it has charged and still stands on its station's node, under any traffic controller, since it holds the place;
    - it stands on a service node under a traffic controller that controls occupancy. That includes a vehicle queued
      at a full station in ``CHARGING_WAIT``.

    Such a vehicle gets ``Send(agv, target, "rest")`` to the node of the standard search (``view.standard_target``). A
    target that is the node of a parking area of its fleet with a place available is sent as that area, so that the
    place is reserved. A vehicle whose charge request is queued is never sent to park. Staying anywhere else is the
    absence of a decision; the slot answers no ``Wait``.

    The slot decides once for a vehicle, at the first round in which it is asked once the vehicle is at rest. When the
    standard search finds no node the vehicle is kept, and the slot asks again when another vehicle releases what blocks
    it (``WAY_FREED``, raised by ``Coordinator.released``) and at any ``PLACE_FREED``. Under a traffic controller of
    your own that does not call ``Coordinator.released``, a kept vehicle waits for a ``PLACE_FREED``.

    A vehicle whose rest move ended at the current time without leaving its node is not sent again at that instant.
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
    """``view.route_cost`` as a ranking reads it: a route of negative or NaN cost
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
    stands on a service node under a traffic controller that controls occupancy."""
    return _charged_on_station(view, agv) or view.on_service_node(agv)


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
    """Dispatch slot: the nearest idle vehicle carries the oldest request it can serve.

    Asked at ``REQUEST_OPENED``, ``VEHICLE_IDLE``, ``POSITION_FREED``, ``PALLET_CREATED`` and ``TIMER``. It takes the
    open requests in opening order and answers for the first one it can serve. A request can be served when its pallet
    stands at a position with no exit reservation and some idle vehicle:

    - may pick it up there (the origin holder's ``check_reachable``);
    - has a free position at the destination that its holder lets it drop off at (``view.first_free``);
    - has a type compatible with the pallet and that position;
    - has a finite ``view.route_cost`` to the pallet's position and from there to the destination.

    The vehicle of least ``(cost, id)`` gets ``Assign(pallet, position, agv, request=request)``. A request whose
    destination is full stays open and is served at a later round, such as the one a freed position raises. The slot
    answers None when no request can be served.
    """

    listens: frozenset[StrEnum] = _DISPATCH_TRIGGERS

    def decide(self, view: View) -> Assign | None:
        for request, candidates in _servable(view):
            agv, _, position = min(candidates, key=lambda candidate: (candidate[1], candidate[0].id))
            return Assign(request.pallet, position, agv, request=request)
        return None


class RoundRobin:
    """Dispatch slot: the idle vehicles take the requests in turn.

    It serves the requests that :class:`NearestIdle` can serve, with the same candidate vehicles, in fleet then id
    order. The vehicle is ``candidates[cursor % len(candidates)]`` and the cursor advances by one with each answer, so
    strict turns are not kept when the set of candidates changes between answers.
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
    """Rest slot: an idle vehicle goes to the nearest parking area with a place.

    Asked at ``VEHICLE_IDLE``, ``PLACE_FREED`` and ``WAY_FREED``. It decides for a vehicle at rest when the vehicle ends
    a mission or a charge, and for a vehicle that must move by :class:`StayInPlace`'s rule. It does not decide again for
    a vehicle that may stay and ends a move of ``Fleet.send``: that vehicle stays where the move left it.

    A vehicle that stands on the node of a parking area of its fleet and need not move stays. Any other gets ``Send(agv,
    area, "rest")`` to the area with a place available of least ``view.route_cost``, ties by the fleet's order of its
    areas. Three kinds of area are left out:

    - an area on the vehicle's own node;
    - an area on a node where the vehicle may not rest (a service node under a controller that controls occupancy);
    - an area on a node the vehicle made way from in its current chain of make-way moves.

    When no area with a place has a route, the vehicle gets :class:`StayInPlace`'s rule. So does a vehicle whose charge
    request is queued: it is never sent to a parking area, whose distance its level was not budgeted for.

    The slot answers no ``Wait``, keeps a vehicle that must move and gets no move as :class:`StayInPlace` does, and
    answers None when no vehicle needs a move.
    """

    def _move(self, view: View, agv: AGV, must: bool) -> Send | None:
        if _queued(view, agv):
            return _off_service_node(view, agv) if must else None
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
    """The vehicles a charging slot may answer for, in id order: raised ``VEHICLE_IDLE`` or ``VEHICLE_READY`` this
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
    """Charging slot: charge at a threshold, up to `until` of the capacity.

    Asked at ``VEHICLE_IDLE`` and ``VEHICLE_READY``. It answers for a vehicle raised with one of them this round that is
    idle or ready, has no charge and has a battery whose level is below ``until * capacity``. For the first such
    vehicle, in id order, whose ``level / capacity <= threshold``, it answers ``Charge(agv, station, until)``.

    The station is the one of least route cost among those whose energy from the vehicle's node the level covers, else
    the one of least route cost, ties by the fleet's order. A vehicle for which no station has a route is skipped. A
    full station queues the vehicle. A ready vehicle keeps its mission confirmed and starts it when the charge has
    ended.

    A threshold at or above the level a rest move leaves charges again after every rest move.

    Args:
        threshold: The share of the capacity at or below which a vehicle is charged, in ``[0, 1]``.
        until: The share of the capacity to charge to, in ``(0, 1]``.

    Raises:
        ValueError: `threshold` or `until` is out of its range.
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
    """Charging slot: charge a vehicle whose level does not cover what it is about to do.

    Asked at ``VEHICLE_IDLE`` and ``VEHICLE_READY``, for the vehicles :class:`ThresholdThenFull` answers for, in id
    order:

    - a ready vehicle is charged when its level is below the energy (``view.energy``) from its node to its next
      mission's origin, from there to the destination with the pallet, and from the destination to the nearest
      station, plus ``reserve * capacity``;
    - an idle vehicle is charged when its level is at most the energy from its node to the nearest station plus
      ``reserve * capacity``.

    The station is chosen as :class:`ThresholdThenFull` chooses it, and the charge goes up to `until`.

    The reserve covers the moves that follow a charging decision, which neither rule sees: a rest move decided in the
    same round, a make-way move at any time, and a mission given to a moving vehicle. ``reserve * capacity`` must cover
    the most energy such a move adds to the way to a station. The default 0.0 suits a model without such moves only:
    after a mission that leaves just the way to the station, a move away from it can empty the battery.

    A vehicle queued at a full station stands in ``CHARGING_WAIT`` and is not busy: the stock rest slots then only move
    it off a service node, and never send it to a parking area.

    Args:
        reserve: The share of the capacity kept beyond the energy computed, in ``[0, 1]``.
        until: The share of the capacity to charge to, in ``(0, 1]``.

    Raises:
        ValueError: `reserve` or `until` is out of its range.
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
