from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, cast

from simpy.events import ProcessGenerator
from simpy.resources.resource import Request

from simulatte._wire import wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind
from simulatte.intralogistics._resources import NotifyingContainer, NotifyingResource
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    ChargingEnded,
    ChargingLeft,
    ChargingPoolChanged,
    ChargingRequested,
    ChargingReserved,
    ChargingStarted,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from simpy.resources.container import ContainerAmount

    from simulatte.environment import Environment
    from simulatte.layout.refs import NodeRef, PortRef
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.graph import Node
    from simulatte.rng import SamplerDescription


@dataclass(frozen=True)
class StationUse:
    """How the places of a charging station are used now: vehicles on their places (charging or not), places
    reserved, requests queued and the number of places."""

    occupied: int
    reserved: int
    queued: int
    places: int


class _SlotRequest(Request):
    """A slot request of a charging station that names the AGV and the mode: ``"swap"`` for the slot of :meth:`swap
    <ChargingStation.swap>`, ``"place"`` for a place reserved for a fleet's vehicle (it reports nothing).

    Both are set before SimPy's constructor runs, because a free slot is granted inside it.
    """

    def __init__(self, resource: NotifyingResource, agv: AGV, mode: str) -> None:
        self.agv = agv
        self.mode = mode
        super().__init__(resource)


class ChargingStation(Entity, kind="charging_station"):
    """Models a battery charging/swapping facility placed on a graph node.

    AGVs navigate to this station when their battery is low. The station has `n_slots` places and optionally supports
    battery swapping via a finite pool of pre-charged batteries (modeled as a ``simpy.Container``). Its id is ``name``.

    The places of a fleet's vehicles (design §5.2, W48, companion E-05 to E-07): a place is reserved at the decision of
    a charge (:meth:`reserve`), taken on arrival (:meth:`arrive`) and freed when the vehicle has left the station's node
    (:meth:`leave`), even after its level is reached; available places are ``n_slots - len(occupants) -
    len(reserved)``. A charge that finds no place available joins the station's queue (:meth:`request`), first in first
    out, and reserves nothing; when a place is freed the oldest request gets it reserved. :meth:`recharge` charges an
    occupant on its place.

    :meth:`swap` requests a slot of a ``simpy.Resource``, waits for it and releases it when the swap ends; a slot
    granted is a place taken at once, as a reservation and an arrival in one step. Every place reserved for a fleet's
    vehicle also holds a request of that resource, so that a swap's wait counts it.

    Events (spec §6.4): ``charging.reserved``, ``charging.requested``, ``charging.started`` when an AGV takes a place
    (its arrival, or a swap's slot granted), ``charging.ended`` when its charge or swap ends, ``charging.left`` when a
    vehicle leaves its place (a fleet's vehicle leaving the station's node, or a swap's slot released after its
    ``charging.ended``), ``charging.pool_changed`` whenever the swap pool changes, and ``agv.battery_changed`` after a
    recharge or a swap. Idle power (spec §9.5) does not drain while the AGV is charging: a recharge brings the level up
    to date when it starts and the time after that is not accounted. Recorded state: ``slots_in_use`` (vehicles on
    their places, charging or not), ``reserved``, ``queue`` (oldest first), ``swap_pool`` and ``slots``.

    ``recharge_time`` is a distribution description or a number (managed) or a callable
    ``(current_level, target_level) -> float`` (opaque), bound to the stream ``<name>/recharge``; without it the
    recharge time is computed from the AGV battery's charging rate.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "slots_in_use": FieldSpec("int"),
            "reserved": FieldSpec("str", collection="list"),
            "queue": FieldSpec("str", collection="list"),
            "swap_pool": FieldSpec("float", nullable=True),
            "slots": FieldSpec("int"),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        node: NodeRef | PortRef,
        n_slots: int,
        recharge_time: SamplerDescription[float] | float | Callable[[float, float], float] | None = None,
        supports_swap: bool = False,
        swap_pool_size: int = 0,
        swap_time: float = 0.0,
        swap_recharge_time: float = 0.0,
        label: str | None = None,
    ) -> None:
        self.env = env
        self.name = name
        self._node, self._pending_node = node_input(env, node, component="ChargingStation", parameter="node")
        self.supports_swap = supports_swap
        self.swap_time = swap_time
        self.swap_recharge_time = swap_recharge_time

        self._slots = NotifyingResource(env, capacity=n_slots, on_change=self._slot_changed)
        self._n_slots = int(self._slots.capacity)  # the state's constant, read once (studio map spec §6.4)
        self._occupants: list[AGV] = []  # on their places, charging or not: the slots in use
        self._reserved: list[AGV] = []
        self._queue: list[AGV] = []  # the requests, oldest first
        self._places: dict[AGV, _SlotRequest] = {}  # the request of every place of a fleet's vehicle

        self._swap_pool: NotifyingContainer | None = None
        if supports_swap:
            self._swap_pool = NotifyingContainer(
                env, capacity=max(swap_pool_size, 1), init=swap_pool_size, on_change=self._pool_changed
            )

        # Metrics
        self.total_recharges: int = 0
        self.total_swaps: int = 0
        self.total_occupied_time: float = 0.0
        env.entities.attach(self, name=name, label=label)
        self._recharge_time: Callable[..., float] | None = (
            None
            if recharge_time is None
            else env.bind(recharge_time, kind="contextual", stream=f"{self.id}/recharge", owner=self.id)
        )

    @property
    def node(self) -> Node:
        if self._pending_node is not None:
            pending(self, "node")
        assert self._node is not None
        return self._node

    @node.setter
    def node(self, value: Node) -> None:
        readonly("node")

    @property
    def n_slots(self) -> int:
        """The number of charging slots."""
        return int(self._slots.capacity)

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the places in use (vehicles on their places, charging or not), the ids of the AGVs with
        a reserved place and of those whose request is queued (oldest first), the swap-pool level (None without battery
        swapping) and the number of slots, a constant written once in the initial state (studio map spec §6.4), as read
        at construction."""
        pool = self._swap_pool
        return {
            "slots_in_use": len(self._occupants),
            "reserved": [agv.id for agv in self._reserved],
            "queue": [agv.id for agv in self._queue],
            "swap_pool": None if pool is None else wire_float(pool.level),
            "slots": self._n_slots,
            "label": self.label,
        }

    @property
    def available(self) -> int:
        """The places neither taken nor reserved: ``n_slots - len(occupants) - len(reserved)``."""
        return self.n_slots - len(self._occupants) - len(self._reserved)

    @property
    def occupants(self) -> tuple[AGV, ...]:
        """The AGVs on their places, charging or not, in order of arrival."""
        return tuple(self._occupants)

    @property
    def reserved(self) -> tuple[AGV, ...]:
        """The AGVs for which a place is reserved, in order of reservation."""
        return tuple(self._reserved)

    @property
    def queue(self) -> tuple[AGV, ...]:
        """The AGVs whose charge waits for a place, oldest request first."""
        return tuple(self._queue)

    def _holds(self, agv: AGV) -> bool:
        return agv in self._places or agv in self._occupants or any(queued is agv for queued in self._queue)

    def _reserve(self, agv: AGV) -> None:
        """Hold a place for `agv` with a request of the slots, granted at once."""
        request = _SlotRequest(self._slots, agv, "place")
        assert request.triggered  # a place is available: SimPy grants it at once
        self._places[agv] = request
        self._reserved.append(agv)

    def reserve(self, agv: AGV) -> None:
        """Reserve a place for `agv`, at the decision of a charge; emits ``charging.reserved``.

        ``ValueError``, changing nothing, when no place is available or `agv` holds a place or a request here.
        """
        if self._holds(agv):
            raise ValueError(f"{self.id}: {agv.id} already holds a place or a request here")
        if self.available < 1 or self._slots.count >= self.n_slots:
            raise ValueError(f"{self.id}: no place is available for {agv.id}")
        self._reserve(agv)
        env = self.env
        if env.wants(ChargingReserved):
            index = len(self._reserved) - 1
            env.emit(
                ChargingReserved(
                    station=self.id,
                    agv=agv.id,
                    from_queue=False,
                    deltas=Deltas.build().insert(self.id, "reserved", index, agv.id).done(),
                )
            )

    def request(self, agv: AGV) -> None:
        """Queue the request of `agv` to charge at a station with no place available; emits ``charging.requested``.
        ``ValueError``, changing nothing, when a place is available or `agv` holds a place or a request here. The level
        it charges to is kept by whoever charges it (the fleet's executor)."""
        if self._holds(agv):
            raise ValueError(f"{self.id}: {agv.id} already holds a place or a request here")
        if self.available > 0:
            raise ValueError(f"{self.id}: a place is available for {agv.id}: reserve it")
        queue = self._queue
        queue.append(agv)
        env = self.env
        if env.wants(ChargingRequested):
            env.emit(
                ChargingRequested(
                    station=self.id,
                    agv=agv.id,
                    deltas=Deltas.build().insert(self.id, "queue", len(queue) - 1, agv.id).done(),
                )
            )

    def arrive(self, agv: AGV) -> None:
        """`agv` arrived on its reserved place, which it now occupies, and its charge starts; emits
        ``charging.started``. ``ValueError``, changing nothing, for a vehicle without a reserved place here."""
        if agv not in self._reserved:
            raise ValueError(f"{self.id}: {agv.id} has no reserved place here")
        self._reserved.remove(agv)
        occupants = self._occupants
        occupants.append(agv)
        env = self.env
        if env.wants(ChargingStarted):
            env.emit(
                ChargingStarted(
                    station=self.id,
                    agv=agv.id,
                    mode="recharge",
                    deltas=Deltas.build()
                    .remove(self.id, "reserved", agv.id)
                    .set(self.id, "slots_in_use", len(occupants))
                    .done(),
                )
            )

    def leave(self, agv: AGV) -> AGV | None:
        """`agv` left the station's node: its place is free (``charging.left``). The oldest request then gets the place
        reserved (``charging.reserved`` with `from_queue`), and its vehicle is returned; None when the queue is empty.

        ``ValueError``, changing nothing, for a vehicle that does not occupy a place reserved for it here.
        """
        if agv not in self._occupants or agv not in self._places:
            raise ValueError(f"{self.id}: {agv.id} occupies no place of a fleet here")
        occupants = self._occupants
        occupants.remove(agv)
        self._slots.release(self._places.pop(agv))
        env = self.env
        if env.wants(ChargingLeft):
            env.emit(
                ChargingLeft(
                    station=self.id,
                    agv=agv.id,
                    deltas=Deltas.build().set(self.id, "slots_in_use", len(occupants)).done(),
                )
            )
        if not self._queue:
            return None
        granted = self._queue.pop(0)
        self._reserve(granted)
        if env.wants(ChargingReserved):
            env.emit(
                ChargingReserved(
                    station=self.id,
                    agv=granted.id,
                    from_queue=True,
                    deltas=Deltas.build()
                    .remove(self.id, "queue", granted.id)
                    .insert(self.id, "reserved", len(self._reserved) - 1, granted.id)
                    .done(),
                )
            )
        return granted

    def recharge(self, agv: AGV, target_pct: float = 1.0) -> ProcessGenerator:
        """Recharge the battery of `agv`, on its place (:meth:`arrive`), to `target_pct` of its capacity, then emit
        ``charging.ended``; the vehicle keeps its place until it leaves the station's node (:meth:`leave`).

        ``ValueError``, before the charge starts, for a vehicle that occupies no place reserved for it here. Uses the
        station's ``recharge_time`` if set, otherwise falls back to the AGV battery's own ``recharge_time`` method. Idle
        power that would drain the battery below zero before the charge starts fails the run (design §5.7). The time of
        the charge, ended or interrupted, does not drain idle power, whatever the vehicle's state (a fleet's vehicle is
        in ``CHARGING``, a direct caller's need not be): the level is declared up to date when it ends.
        """
        if agv not in self._places or agv not in self._occupants:
            raise ValueError(f"{self.id}: {agv.id} occupies no place here: reserve one and arrive before recharging")
        try:
            yield from self._charge(agv, target_pct)
        finally:
            if self.env.failure is None:  # a failed run is left as it was at the failure (design §5.7)
                agv.skip_idle_power()  # the time since the charge started was spent charging: it does not drain
        env = self.env
        if env.failure is None and env.wants(ChargingEnded):
            env.emit(ChargingEnded(station=self.id, agv=agv.id, mode="recharge", deltas=Deltas.EMPTY))

    def _charge(self, agv: AGV, target_pct: float) -> ProcessGenerator:
        """The charge itself, on a place: from the level now to `target_pct` of the capacity."""
        battery = agv.battery
        assert battery is not None  # a vehicle without a battery is never charged
        agv.accrue_idle_power()  # the level the charge starts from (while charging nothing accrues)
        target_level = target_pct * battery.capacity

        if target_level <= battery.level:
            duration = 0.0
        elif self._recharge_time is not None:
            duration = self._recharge_time(battery.level, target_level)
        else:
            duration = battery.recharge_time(target_pct)

        start = self.env.now
        yield self.env.timeout(duration)

        # Restore battery level
        recharge_amount = target_level - battery.level
        if recharge_amount > 0:
            battery.recharge(recharge_amount)
            self._battery_changed(agv)

        occupied = self.env.now - start
        self.total_occupied_time += occupied
        self.total_recharges += 1

    def swap(self, agv: AGV) -> ProcessGenerator:
        """Swap the AGV's depleted battery with a pre-charged one from the pool.

        Raises ``RuntimeError`` if this station does not support swapping. Interrupting before the swap
        completes returns any reserved charged battery to the pool and releases or cancels the slot. A run that fails
        is left as it was at the failure (design §5.7).
        """
        if not self.supports_swap:
            raise RuntimeError("Swap not supported by this station")

        req = _SlotRequest(self._slots, agv, "swap")
        try:
            yield req
            start = self.env.now

            # Always wait for a battery to be available in the pool
            assert self._swap_pool is not None
            battery = self._swap_pool.get(1)
            try:
                yield battery
                # Until this wait completes the charged battery still belongs to the pool.
                yield self.env.timeout(self.swap_time)
            except BaseException:
                if self.env.failure is None:  # a failed run is left as it was at the failure (design §5.7)
                    if battery.triggered:
                        self._swap_pool.put(1)
                    else:
                        battery.cancel()
                raise

            # Set AGV battery to full
            battery = agv.battery
            assert battery is not None  # a vehicle without a battery is never charged
            battery.level = battery.capacity
            agv.skip_idle_power()  # the level was replaced: idle power counts again from here
            self._battery_changed(agv)

            occupied = self.env.now - start
            self.total_occupied_time += occupied
            self.total_swaps += 1

            # Kick off background recharge of the depleted battery
            self.env.process(self._replenish_pool())
        finally:
            if self.env.failure is None:  # a failed run is left as it was at the failure (design §5.7)
                if req.triggered:
                    self._slots.release(req)
                else:
                    req.cancel()

    def _battery_changed(self, agv: AGV) -> None:
        """Emit ``agv.battery_changed`` after a recharge or a swap changed the AGV's battery level."""
        env = self.env
        battery = agv.battery
        if battery is not None and env.wants(AgvBatteryChanged):
            level = wire_float(battery.level)
            env.emit(
                AgvBatteryChanged(agv=agv.id, battery=level, deltas=Deltas.build().set(agv.id, "battery", level).done())
            )

    def _slot_changed(self, request: Request, granted: bool) -> None:
        """For the slot of a swap: take the place and emit ``charging.started`` after the slot was granted; free it and
        emit ``charging.ended``, then ``charging.left``, after it was released. A place of a fleet's vehicle reports
        nothing here."""
        slot = cast("_SlotRequest", request)
        if slot.mode == "place":
            return
        occupants = self._occupants
        agv = slot.agv
        env = self.env
        if granted:
            occupants.append(agv)
            if env.wants(ChargingStarted):
                env.emit(
                    ChargingStarted(
                        station=self.id,
                        agv=agv.id,
                        mode=slot.mode,
                        deltas=Deltas.build().set(self.id, "slots_in_use", len(occupants)).done(),
                    )
                )
            return
        if env.wants(ChargingEnded):  # the swap ended; the vehicle still holds its place
            env.emit(ChargingEnded(station=self.id, agv=agv.id, mode=slot.mode, deltas=Deltas.EMPTY))
        occupants.remove(agv)
        if env.wants(ChargingLeft):
            env.emit(
                ChargingLeft(
                    station=self.id,
                    agv=agv.id,
                    deltas=Deltas.build().set(self.id, "slots_in_use", len(occupants)).done(),
                )
            )

    def _pool_changed(self, pool: NotifyingContainer, amount: ContainerAmount) -> None:
        """Emit ``charging.pool_changed`` after a swap took a battery or ``_replenish_pool`` returned one."""
        env = self.env
        if env.wants(ChargingPoolChanged):
            level = wire_float(pool.level)
            env.emit(
                ChargingPoolChanged(
                    station=self.id, swap_pool=level, deltas=Deltas.build().set(self.id, "swap_pool", level).done()
                )
            )

    def _replenish_pool(self) -> ProcessGenerator:
        """Background process: recharge a depleted battery and return it to the pool."""
        yield self.env.timeout(self.swap_recharge_time)
        assert self._swap_pool is not None
        yield self._swap_pool.put(1)


register_kind(ComponentKind("charging_station", nodes=("node",), placement="centred"))
