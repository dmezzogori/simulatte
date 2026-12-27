"""Pallets, the positions that hold them and the base of the entities that own positions.

A pallet is a plain object with an id (``pallet-<n>``, counted from 0 per environment), not a registry entity:
what happens to it is recorded as events and in the recorded state of its holder and of the vehicle that carries it.
A position is a plain object with an id (``"<holder id>/<index>"``) that holds at most one pallet. Conservation holds
at every event: each pallet created and not removed is at exactly one position or on exactly one vehicle.

The environment's coordinator, when one was built, is told as they happen: ``PALLET_CREATED`` (subject the pallet),
``POSITION_FREED`` when a position becomes free (a pick-up, a released reservation, a removed pallet) and
``POSITION_FILLED`` when it becomes occupied by a drop-off (subject the position).
"""

from __future__ import annotations

import math
import weakref
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Any, Literal

from simulatte._wire import FrozenMap, freeze
from simulatte.entities import FieldSpec
from simulatte.events import Deltas
from simulatte.intralogistics.control import Trigger, raise_on
from simulatte.intralogistics.events import (
    PalletCreated,
    PalletMoved,
    PalletRemoved,
    PositionReleased,
    PositionReserved,
    ServiceEnded,
    ServiceStarted,
)

if TYPE_CHECKING:
    import simpy

    from simulatte.environment import Environment
    from simulatte.intralogistics.agv import AGV, AGVType
    from simulatte.intralogistics.coordinator import TransportRequest
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.mission import Mission
    from simulatte.intralogistics.sku import SKU

__all__ = [
    "Holder",
    "Operation",
    "Pallet",
    "Phase",
    "Position",
    "PositionState",
    "Service",
    "create_pallet",
    "live_pallets",
    "remove_pallet",
]

Operation = Literal["pick_up", "drop_off"]
"""What a vehicle does at a position."""

POSITION_FIELDS = {name: FieldSpec("str", collection="map") for name in ("pallets", "skus", "reserved", "exits")}
"""The recorded fields that the events of a :class:`Position` change. A holder's state schema starts with them, and
its snapshot with their values, ``Holder._positions_state``."""


class PositionState(Enum):
    FREE = "free"
    RESERVED = "reserved"
    OCCUPIED = "occupied"


class Pallet:
    """A pallet: an id, a SKU, its creation time, its tags and where it is now.

    Created by :func:`create_pallet` and ended by :func:`remove_pallet`; the library moves it between positions and
    vehicles.
    """

    __slots__ = ("__weakref__", "_holder", "_request", "created_at", "id", "sku", "tags")

    def __init__(self, id: str, sku: SKU, created_at: float, tags: FrozenMap, holder: Position) -> None:
        self.id = id
        self.sku = sku
        self.created_at = created_at
        self.tags = tags
        self._holder: Position | AGV | None = holder
        self._request: TransportRequest | None = None

    @property
    def holder(self) -> Position | AGV | None:
        """The position or the vehicle that holds the pallet; None once it was removed."""
        return self._holder

    @property
    def request(self) -> TransportRequest | None:
        """The pallet's open transport request, set by the coordinator; None while it has none."""
        return self._request

    def __repr__(self) -> str:
        return f"Pallet({self.id!r}, sku={self.sku.id!r})"


class Position:
    """A place of a holder that holds at most one pallet; its id is ``"<holder id>/<index>"``.

    Its state is ``free``, ``reserved`` (for the pallet a mission will bring) or ``occupied``; an occupied position
    may also carry an exit reservation, the mission that will take its pallet. A reservation belongs to the mission
    that made it and only that mission ends it, except at the end of the physical event (a drop-off ends the
    reservation with reason ``"arrived"``, a pick-up the exit reservation with ``"departed"``).
    """

    __slots__ = ("_exit_by", "_id", "_node", "_pallet", "_reserved_by", "holder", "index")

    def __init__(self, holder: Holder, index: int, node: Callable[[], Node]) -> None:
        self.holder = holder
        self.index = index
        self._node = node
        self._id: str | None = None
        self._pallet: Pallet | None = None
        self._reserved_by: Mission | None = None
        self._exit_by: Mission | None = None
        _book(holder.env).positions += 1

    @property
    def id(self) -> str:
        """``"<holder id>/<index>"``; the holder has its id once it is attached, before the positions are made."""
        if self._id is None:
            self._id = f"{self.holder.id}/{self.index}"
        return self._id

    @property
    def node(self) -> Node:
        """The service node, from which a vehicle serves the position; ``LayoutNotReady`` until it is bound."""
        return self._node()

    @property
    def state(self) -> PositionState:
        if self._pallet is not None:
            return PositionState.OCCUPIED
        if self._reserved_by is not None:
            return PositionState.RESERVED
        return PositionState.FREE

    @property
    def pallet(self) -> Pallet | None:
        return self._pallet

    @property
    def reserved_by(self) -> Mission | None:
        """The mission bringing a pallet, while the position is reserved."""
        return self._reserved_by

    @property
    def exit_reserved_by(self) -> Mission | None:
        """The mission that will take the pallet away."""
        return self._exit_by

    def reserve(self, mission: Mission) -> None:
        """``FREE`` to ``RESERVED`` for `mission`; ``ValueError`` in any other state."""
        if self.state is not PositionState.FREE:
            raise ValueError(f"position {self.id} is {self.state.value}, only a free position can be reserved")
        self._reserved_by = mission
        self._reserved(mission, exit=False)

    def release(self, mission: Mission, reason: str) -> None:
        """``RESERVED`` to ``FREE``; only the mission that reserved the position can release it (``ValueError``)."""
        if self._reserved_by is not mission:
            raise ValueError(f"position {self.id} is not reserved by {mission.id}: it is {self.state.value}")
        self._reserved_by = None
        self._released(mission, reason, exit=False)
        raise_on(self.holder.env, Trigger.POSITION_FREED, self)

    def reserve_exit(self, mission: Mission) -> None:
        """Reserve the pallet of an occupied position for `mission`; ``ValueError`` when the position is not occupied
        or already has an exit reservation."""
        if self.state is not PositionState.OCCUPIED:
            raise ValueError(f"position {self.id} is {self.state.value}, only an occupied position has an exit")
        if self._exit_by is not None:
            raise ValueError(f"position {self.id} already has an exit reservation of {self._exit_by.id}")
        self._exit_by = mission
        self._reserved(mission, exit=True)

    def release_exit(self, mission: Mission, reason: str) -> None:
        """End the exit reservation; only the mission that made it can (``ValueError``)."""
        if self._exit_by is not mission:
            raise ValueError(f"position {self.id} has no exit reservation of {mission.id}")
        self._exit_by = None
        self._released(mission, reason, exit=True)

    def _place(self, pallet: Pallet) -> None:
        """Library use, at the end of a drop-off: the pallet on a vehicle goes into the reserved position, which
        becomes occupied, and the reservation ends with reason ``"arrived"``.

        Two events, with conservation holding after each: ``position.released``, then ``pallet.moved``. Raises
        ``ValueError``, changing nothing, for a position that is not reserved or a pallet that is not on a vehicle.
        """
        mission, vehicle = self._reserved_by, pallet._holder
        if mission is None or self._pallet is not None:
            raise ValueError(f"position {self.id} is {self.state.value}, a pallet is placed in a reserved position")
        if vehicle is None or isinstance(vehicle, Position):
            raise ValueError(f"{pallet.id} is not on a vehicle: it is at {getattr(vehicle, 'id', 'no holder')}")
        if vehicle.pallet is not pallet:
            raise ValueError(f"{vehicle.id} does not carry {pallet.id}")
        self._reserved_by = None
        self._released(mission, "arrived", exit=False)
        self._pallet = pallet
        pallet._holder = self
        vehicle.pallet = None
        self._moved(pallet, source=vehicle.id, target=self.id, vehicle=vehicle, onto_vehicle=False)
        raise_on(self.holder.env, Trigger.POSITION_FILLED, self)

    def _take(self, agv: AGV) -> Pallet:
        """Library use, at the end of a pick-up: the pallet of the occupied position goes onto `agv`, the position
        becomes free and the exit reservation, if any, ends with reason ``"departed"``.

        Two events, with conservation holding after each: ``position.released`` (when there is an exit
        reservation), then ``pallet.moved``. Raises ``ValueError``, changing nothing, for a position that is not
        occupied or a vehicle that already carries a pallet.
        """
        pallet = self._pallet
        if pallet is None:
            raise ValueError(f"position {self.id} is {self.state.value}, only an occupied position can be taken from")
        if agv.pallet is not None:
            raise ValueError(f"{agv.id} already carries {agv.pallet.id}")
        mission = self._exit_by
        if mission is not None:
            self._exit_by = None
            self._released(mission, "departed", exit=True)
        self._pallet = None
        pallet._holder = agv
        agv.pallet = pallet
        self._moved(pallet, source=self.id, target=agv.id, vehicle=agv, onto_vehicle=True)
        raise_on(self.holder.env, Trigger.POSITION_FREED, self)
        return pallet

    def _reserved(self, mission: Mission, *, exit: bool) -> None:
        holder = self.holder
        env = holder.env
        if env.wants(PositionReserved):
            field = "exits" if exit else "reserved"
            env.emit(
                PositionReserved(
                    holder=holder.id,
                    position=self.id,
                    mission=mission.id,
                    exit=exit,
                    deltas=Deltas.build().put(holder.id, field, self.id, mission.id).done(),
                )
            )

    def _released(self, mission: Mission, reason: str, *, exit: bool) -> None:
        holder = self.holder
        env = holder.env
        if env.wants(PositionReleased):
            field = "exits" if exit else "reserved"
            env.emit(
                PositionReleased(
                    holder=holder.id,
                    position=self.id,
                    mission=mission.id,
                    exit=exit,
                    reason=reason,
                    deltas=Deltas.build().delete(holder.id, field, self.id).done(),
                )
            )

    def _moved(self, pallet: Pallet, *, source: str, target: str, vehicle: AGV, onto_vehicle: bool) -> None:
        holder = self.holder
        env = holder.env
        if env.wants(PalletMoved):
            build = Deltas.build()
            if onto_vehicle:
                build.delete(holder.id, "pallets", self.id).delete(holder.id, "skus", self.id)
                build.set(vehicle.id, "pallet", pallet.id)
            else:
                build.put(holder.id, "pallets", self.id, pallet.id).put(holder.id, "skus", self.id, pallet.sku.id)
                build.set(vehicle.id, "pallet", None)
            env.emit(PalletMoved(pallet=pallet.id, source=source, target=target, deltas=build.done()))

    def __repr__(self) -> str:
        return f"Position({self.id!r}, {self.state.value})"


@dataclass(frozen=True)
class Phase:
    """A timed phase of a service inside a holder (a lift, a descent, the travel into a truck)."""

    name: str
    """``"lift"``, ``"descent"``, ``"travel_in"``, ``"travel_out"`` or a holder's own."""
    duration: float
    """Finite and not negative."""
    distance: float = 0.0
    """Metres travelled inside the holder during the phase, drained at its end; positive only with a positive
    duration."""
    loaded: bool = False
    """Whether the pallet is on board during the phase (the load weight of the drain)."""

    def __post_init__(self) -> None:
        for field in ("duration", "distance"):
            value = getattr(self, field)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"phase {self.name!r}: {field} must be finite and not negative, got {value!r}")
        if self.distance > 0 and self.duration == 0:
            raise ValueError(f"phase {self.name!r}: a distance of {self.distance!r} takes a positive duration")


@dataclass(frozen=True)
class Service:
    """What a holder adds to a vehicle's service at one of its positions."""

    extra: float = 0.0
    """The holder's time added to the vehicle's base time, in one timeout."""
    before: Phase | None = None
    """Before the base time (a lift, the travel into a truck)."""
    after: Phase | None = None
    """After the physical event, in the same mission state (a descent)."""
    leave: Phase | None = None
    """After the physical event, in the mission state ``LEAVING``; for a drop-off only."""

    def __post_init__(self) -> None:
        if not math.isfinite(self.extra) or self.extra < 0:
            raise ValueError(f"service: extra must be finite and not negative, got {self.extra!r}")


class Holder:
    """The base of the entities that own positions; it says how they are reached and served.

    A subclass is an entity (it has ``env`` and ``id``), makes its :attr:`positions` once it is attached and records
    the pallet and SKU of each position in its state. The defaults here are those of a holder with no geometry and
    no time of its own; the other holders override ``service`` and ``service_lock`` (racks, trucks),
    ``check_reachable``, ``approach`` and ``lanes`` (staging areas), and a holder that records its services
    (``serving`` of a rack, ``inside`` of a truck) overrides ``_begin_service`` and ``_end_service``.

    A holder must remove its pallets (:func:`remove_pallet`) before it is dropped: the environment keeps its live
    pallets by weak reference only, so a pallet whose position is no longer reachable vanishes from
    :func:`live_pallets` without a ``pallet.removed``, and conservation no longer holds for the run's record.
    """

    env: Environment
    id: str
    positions: tuple[Position, ...] = ()
    """The holder's positions in index order, made by its constructor (after the holder is attached as an entity, so
    that each position's id holds the holder's): a rack's slots, a staging area's cells."""

    def service_nodes(self) -> frozenset[Node]:
        """The nodes at which a vehicle serves the positions; no vehicle may rest on one.

        Returns:
            The nodes; for a holder without geometry, the node of each position.
        """
        return frozenset(position.node for position in self.positions)

    def free_positions(self) -> tuple[Position, ...]:
        """The free positions.

        Returns:
            The positions that are neither occupied nor reserved, in index order.
        """
        return tuple(position for position in self.positions if position.state is PositionState.FREE)

    def pallets(self, sku: SKU | None = None) -> tuple[Pallet, ...]:
        """The pallets held now.

        Args:
            sku: Keep only the pallets of this SKU; None for all.

        Returns:
            The pallets, in index order.
        """
        found = (position.pallet for position in self.positions)
        return tuple(pallet for pallet in found if pallet is not None and (sku is None or pallet.sku == sku))

    def check_reachable(self, position: Position, agv: AGV, operation: Operation) -> str | None:
        """Whether `agv` can serve `position` now.

        Args:
            position: A position of the holder.
            agv: The vehicle that serves it.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            The name of the rule that forbids it, or None when the vehicle can serve the position.
        """
        return None

    def service(self, position: Position, pallet: Pallet, agv: AGV, operation: Operation) -> Service:
        """Called once when a service starts; draws the holder's random times.

        Args:
            position: A position of the holder.
            pallet: The pallet picked up or dropped off.
            agv: The vehicle that serves it.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            The holder's own time for the service and its phases, added to the vehicle's base time.
        """
        return Service()

    def service_time(
        self, agv_type: AGVType, position: Position, operation: Operation, *, load_weight: float = 0.0
    ) -> float:
        """The holder's own time for a service at a full battery, without the vehicle's base time. It draws nothing.

        Args:
            agv_type: The type of the vehicle.
            position: A position of the holder.
            operation: ``"pick_up"`` or ``"drop_off"``.
            load_weight: The weight the vehicle carries.

        Returns:
            The time; 0 for a holder with no time of its own.
        """
        return 0.0

    def service_lock(self, position: Position) -> simpy.Resource | None:
        """The exclusive lock of a service at `position`.

        Args:
            position: A position of the holder.

        Returns:
            A resource that one vehicle holds during its service, or None when the service is not exclusive.
        """
        return None

    def approach(self, position: Position, operation: Operation) -> tuple[Node, ...]:
        """The fixed path from the node where the router hands over to ``position.node``.

        Args:
            position: A position of the holder.
            operation: ``"pick_up"`` or ``"drop_off"``.

        Returns:
            The nodes of the path, both ends included; one node for a holder without rows.
        """
        return ()

    def lanes(self) -> tuple[object, ...]:
        """The holder's lanes.

        Returns:
            The lanes, in row order; none for a holder without rows.
        """
        return ()

    def picked_up(self, position: Position, pallet: Pallet) -> None:
        """Hook called after the position changed at the end of a pick-up.

        Args:
            position: The position that changed.
            pallet: The pallet moved.
        """

    def dropped_off(self, position: Position, pallet: Pallet) -> None:
        """Hook called after the position changed at the end of a drop-off.

        Args:
            position: The position that changed.
            pallet: The pallet moved.
        """

    def _positions_state(self) -> dict[str, dict[str, str]]:
        """Library use: the values of :data:`POSITION_FIELDS` now, each a map from position id to the id of the pallet,
        of its SKU, of the mission reserving the position or of the mission taking its pallet."""
        pallets: dict[str, str] = {}
        skus: dict[str, str] = {}
        reserved: dict[str, str] = {}
        exits: dict[str, str] = {}
        for position in self.positions:  # none yet while the entity is being attached
            if (pallet := position.pallet) is not None:
                pallets[position.id], skus[position.id] = pallet.id, pallet.sku.id
            if (mission := position.reserved_by) is not None:
                reserved[position.id] = mission.id
            if (mission := position.exit_reserved_by) is not None:
                exits[position.id] = mission.id
        return {"pallets": pallets, "skus": skus, "reserved": reserved, "exits": exits}

    def _begin_service(
        self, position: Position, agv: AGV, mission: Mission, operation: Operation, *, deltas: Deltas = Deltas.EMPTY
    ) -> None:
        """Library use: `agv` starts the service `operation` of `mission` at `position`, a service with a phase or a
        lock (the services that report their events); called once its lock is granted, after the mission
        entered ``picking_up`` or ``dropping_off``. Emits ``service.started`` with `deltas` when it is wanted.

        Here the holder keeps no service state, and the deltas are empty. A holder that records its services overrides
        it: it changes its state whether or not the event is wanted, then calls this method with the deltas of that
        change. A service of the base time only calls neither hook, so it changes no such state."""
        env = self.env
        if env.wants(ServiceStarted):
            env.emit(
                ServiceStarted(
                    holder=self.id,
                    position=position.id,
                    agv=agv.id,
                    mission=mission.id,
                    operation=operation,
                    deltas=deltas,
                )
            )

    def _end_service(
        self, position: Position, agv: AGV, mission: Mission, operation: Operation, *, deltas: Deltas = Deltas.EMPTY
    ) -> None:
        """Library use: the service that :meth:`_begin_service` started ends, after its last phase and before its lock
        is released. Emits ``service.ended`` with `deltas` when it is wanted; a holder that records its services
        overrides it as it overrides :meth:`_begin_service`."""
        env = self.env
        if env.wants(ServiceEnded):
            env.emit(
                ServiceEnded(
                    holder=self.id,
                    position=position.id,
                    agv=agv.id,
                    mission=mission.id,
                    operation=operation,
                    deltas=deltas,
                )
            )


class _Book:
    """The pallets of one environment: the live pallets in creation order, the number of positions made to hold them,
    which grows with every holder built and so tells a fleet when to look for new ones, and whether the lanes of the
    holders have been read for good; and the next numbers of its pallets, missions and requests.

    The live pallets are held weakly: a pallet is kept alive by its position or its vehicle, and a strong reference here
    would chain the book to the environment that is its own key, so that the environment was never collected."""

    __slots__ = ("lanes_fixed", "live", "missions", "next", "positions", "requests")

    def __init__(self) -> None:
        self.lanes_fixed = False
        self.positions = 0
        self.next = self.missions = self.requests = 0
        self.live: weakref.WeakValueDictionary[str, Pallet] = weakref.WeakValueDictionary()


_BOOKS: weakref.WeakKeyDictionary[Environment, _Book] = weakref.WeakKeyDictionary()


def _book(env: Environment) -> _Book:
    book = _BOOKS.get(env)
    if book is None:
        book = _BOOKS[env] = _Book()
    return book


def create_pallet(position: Position, sku: SKU, *, tags: Mapping[str, Any] | None = None) -> Pallet:
    """Create a pallet of `sku` at the free `position`. Emits ``pallet.created``.

    Args:
        position: A free position.
        sku: The SKU of the pallet.
        tags: Optional mapping of values of your own, kept on the pallet.

    Returns:
        The new pallet.

    Raises:
        ValueError: The position is not free.
    """
    if position.state is not PositionState.FREE:
        raise ValueError(f"position {position.id} is {position.state.value}, a pallet is created at a free position")
    holder = position.holder
    env = holder.env
    frozen_tags = freeze(dict(tags or {}))
    assert isinstance(frozen_tags, FrozenMap)
    book = _book(env)
    pallet = Pallet(f"pallet-{book.next}", sku, env.now, frozen_tags, position)
    book.next += 1
    book.live[pallet.id] = pallet
    position._pallet = pallet
    if env.wants(PalletCreated):
        env.emit(
            PalletCreated(
                pallet=pallet.id,
                sku=sku.id,
                holder=holder.id,
                position=position.id,
                tags=frozen_tags,
                deltas=Deltas.build()
                .put(holder.id, "pallets", position.id, pallet.id)
                .put(holder.id, "skus", position.id, sku.id)
                .done(),
            )
        )
    raise_on(env, Trigger.PALLET_CREATED, pallet)
    return pallet


def remove_pallet(pallet: Pallet) -> None:
    """Take `pallet` out of the model from its position. Emits ``pallet.removed``.

    A mission given directly by ``Fleet.assign`` to a pallet with an open request reaches the error below when a sink
    removes the pallet at the drop-off; the coordinator's round refuses such an assignment.

    Args:
        pallet: A pallet at a position.

    Raises:
        ValueError: With nothing changed: the pallet is on a vehicle, was removed already, has an exit reservation (the
            mission that will take it must end first) or has an open transport request (cancel it first).
    """
    position = pallet.holder
    if not isinstance(position, Position):
        where = "removed already" if position is None else f"on {position.id}"
        raise ValueError(f"{pallet.id} is {where}: only a pallet at a position can be removed")
    taker = position.exit_reserved_by
    if taker is not None:
        raise ValueError(f"{pallet.id} has an exit reservation of {taker.id} at {position.id}")
    request = pallet._request
    if request is not None:
        raise ValueError(f"{pallet.id} has the open request {request.id}: cancel it first")
    holder = position.holder
    env = holder.env
    position._pallet = None
    pallet._holder = None
    del _book(env).live[pallet.id]
    if env.wants(PalletRemoved):
        env.emit(
            PalletRemoved(
                pallet=pallet.id,
                holder=holder.id,
                position=position.id,
                deltas=Deltas.build()
                .delete(holder.id, "pallets", position.id)
                .delete(holder.id, "skus", position.id)
                .done(),
            )
        )
    raise_on(env, Trigger.POSITION_FREED, position)


def live_pallets(env: Environment) -> tuple[Pallet, ...]:
    """The pallets created and not removed in `env`.

    Args:
        env: An environment.

    Returns:
        The pallets, in creation order.
    """
    return tuple(_book(env).live.values())
