from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from simpy.events import ProcessGenerator

from simulatte._wire import wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    ChargingEnded,
    ChargingLeft,
    ChargingRequested,
    ChargingReserved,
    ChargingStarted,
)

if TYPE_CHECKING:
    from collections.abc import Callable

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


class ChargingStation(Entity, kind="charging_station"):
    """Models a battery charging facility placed on a graph node.

    AGVs navigate to this station when their battery is low. The station has `n_slots` places, at least one. Its id is
    ``name``.

    The places of a fleet's vehicles (design §5.2, W48, companion E-05 to E-07): a place is reserved at the decision of
    a charge (:meth:`reserve`), taken on arrival (:meth:`arrive`) and freed when the vehicle has left the station's node
    (:meth:`leave`), even after its level is reached; available places are ``n_slots - len(occupants) -
    len(reserved)``. A charge that finds no place available joins the station's queue (:meth:`request`), first in first
    out, and reserves nothing; when a place is freed the oldest request gets it reserved. :meth:`recharge` charges an
    occupant on its place.

    Events (spec §6.4): ``charging.reserved``, ``charging.requested``, ``charging.started`` when an AGV arrives on its
    place, ``charging.ended`` when its charge on that place ends (no place is freed by it, design W65),
    ``charging.left`` when it leaves the station's node, and ``agv.battery_changed`` after a recharge. Idle power (spec
    §9.5) does not drain while the AGV is charging: a recharge brings the level up to date when it starts and the time
    after that is not accounted. Recorded state: ``slots_in_use`` (vehicles on their places, charging or not),
    ``reserved``, ``queue`` (oldest first), ``swap_pool`` and ``slots``. ``swap_pool`` is always null: the battery swap
    it counted is gone (design W65), and the field is kept so that the digests made before W65 stay equal while the
    comparison of the random worlds with 0.18.0 is open (finding I5 of the review of plan 1,
    ``specs/research/2026-12-02-warehouse-plan-1-review.md``); its removal is a later step that changes every digest
    of a run with a charging station.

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
        label: str | None = None,
    ) -> None:
        if n_slots < 1:
            raise ValueError(f"ChargingStation {name!r}: n_slots must be at least 1, got {n_slots!r}")
        self.env = env
        self.name = name
        self._node, self._pending_node = node_input(env, node, component="ChargingStation", parameter="node")

        self._n_slots = int(n_slots)  # the state's constant (studio map spec §6.4)
        self._occupants: list[AGV] = []  # on their places, charging or not: the slots in use
        self._reserved: list[AGV] = []
        self._queue: list[AGV] = []  # the requests, oldest first

        # Metrics
        self.total_recharges: int = 0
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
        return self._n_slots

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the places in use (vehicles on their places, charging or not), the ids of the AGVs with
        a reserved place and of those whose request is queued (oldest first), ``swap_pool``, always None (kept for
        digest stability, see the class), and the number of slots, a constant written once in the initial state
        (studio map spec §6.4)."""
        return {
            "slots_in_use": len(self._occupants),
            "reserved": [agv.id for agv in self._reserved],
            "queue": [agv.id for agv in self._queue],
            "swap_pool": None,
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
        return agv in self._reserved or agv in self._occupants or any(queued is agv for queued in self._queue)

    def reserve(self, agv: AGV) -> None:
        """Reserve a place for `agv`, at the decision of a charge; emits ``charging.reserved``.

        ``ValueError``, changing nothing, when no place is available or `agv` holds a place or a request here.
        """
        if self._holds(agv):
            raise ValueError(f"{self.id}: {agv.id} already holds a place or a request here")
        if self.available < 1:
            raise ValueError(f"{self.id}: no place is available for {agv.id}")
        self._reserved.append(agv)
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
        if agv not in self._occupants:
            raise ValueError(f"{self.id}: {agv.id} occupies no place here")
        occupants = self._occupants
        occupants.remove(agv)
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
        self._reserved.append(granted)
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
        if agv not in self._occupants:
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

    def _battery_changed(self, agv: AGV) -> None:
        """Emit ``agv.battery_changed`` after a recharge changed the AGV's battery level."""
        env = self.env
        battery = agv.battery
        if battery is not None and env.wants(AgvBatteryChanged):
            level = wire_float(battery.level)
            env.emit(
                AgvBatteryChanged(agv=agv.id, battery=level, deltas=Deltas.build().set(agv.id, "battery", level).done())
            )


register_kind(ComponentKind("charging_station", nodes=("node",), placement="centred"))
