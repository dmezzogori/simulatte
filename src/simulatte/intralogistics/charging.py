from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, cast

from simpy.events import ProcessGenerator
from simpy.resources.resource import Request

from simulatte._wire import wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind
from simulatte.intralogistics._resources import NotifyingContainer, NotifyingResource
from simulatte.intralogistics.events import AgvBatteryChanged, ChargingEnded, ChargingPoolChanged, ChargingStarted

if TYPE_CHECKING:
    from collections.abc import Callable

    from simpy.resources.container import ContainerAmount

    from simulatte.environment import Environment
    from simulatte.layout.refs import NodeRef, PortRef
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.graph import Node
    from simulatte.rng import SamplerDescription


class _SlotRequest(Request):
    """A slot request of a charging station that names the AGV and the mode (``"recharge"`` or ``"swap"``).

    Both are set before SimPy's constructor runs, because a free slot is granted inside it.
    """

    def __init__(self, resource: NotifyingResource, agv: AGV, mode: str) -> None:
        self.agv = agv
        self.mode = mode
        super().__init__(resource)


class ChargingStation(Entity, kind="charging_station"):
    """Models a battery charging/swapping facility placed on a graph node.

    AGVs navigate to this station when their battery is low. The station
    provides concurrent charging slots (modeled as a ``simpy.Resource``) and
    optionally supports battery swapping via a finite pool of pre-charged
    batteries (modeled as a ``simpy.Container``). Its id is ``name``.

    Events (spec §6.4): ``charging.started`` when an AGV is granted a slot and ``charging.ended`` when it releases
    it, ``charging.pool_changed`` whenever the swap pool changes, and ``agv.battery_changed`` after a recharge or a
    swap. Idle power (spec §9.5) does not drain while the AGV is charging: a recharge brings the level up to date when
    its slot is granted and the time after that is not accounted.

    ``recharge_time`` is a distribution description or a number (managed) or a callable
    ``(current_level, target_level) -> float`` (opaque), bound to the stream ``<name>/recharge``; without it the
    recharge time is computed from the AGV battery's charging rate.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {"slots_in_use": FieldSpec("int"), "swap_pool": FieldSpec("float", nullable=True), "slots": FieldSpec("int")}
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
        """Current entity state: slots in use, the swap-pool level (None without battery swapping) and the number of
        slots, a constant written once in the initial state (studio map spec §6.4), as read at construction."""
        pool = self._swap_pool
        return {
            "slots_in_use": self._slots.count,
            "swap_pool": None if pool is None else wire_float(pool.level),
            "slots": self._n_slots,
            "label": self.label,
        }

    def recharge(
        self, agv: AGV, target_pct: float = 1.0, *, on_granted: Callable[[], None] | None = None
    ) -> ProcessGenerator:
        """Acquire a slot, recharge the AGV battery, and release the slot.

        Uses the station's ``recharge_time`` if set, otherwise falls back to the
        AGV battery's own ``recharge_time`` method. `on_granted`, when given, is called when the slot is granted,
        before the charge starts (the coordinator moves the AGV from ``CHARGING_WAIT`` to ``CHARGING`` there).
        Interrupting the operation cancels its waiting request or releases its granted slot. Idle power that would
        drain the battery below zero before the charge starts fails the run (design §5.7), and the slot is left as it
        was at the failure.
        """
        req = _SlotRequest(self._slots, agv, "recharge")
        try:
            yield req
            if on_granted is not None:
                on_granted()
            agv.accrue_idle_power()  # the level the charge starts from (while charging nothing accrues)
            target_level = target_pct * agv.battery.capacity

            if target_level <= agv.battery.level:
                duration = 0.0
            elif self._recharge_time is not None:
                duration = self._recharge_time(agv.battery.level, target_level)
            else:
                duration = agv.battery.recharge_time(target_pct)

            start = self.env.now
            yield self.env.timeout(duration)

            # Restore battery level
            recharge_amount = target_level - agv.battery.level
            if recharge_amount > 0:
                agv.battery.recharge(recharge_amount)
                self._battery_changed(agv)

            occupied = self.env.now - start
            self.total_occupied_time += occupied
            self.total_recharges += 1
        finally:
            if self.env.failure is None:  # a failed run is left as it was at the failure (design §5.7)
                if req.triggered:
                    agv.skip_idle_power()  # the time since the slot was granted was spent charging: it does not drain
                    self._slots.release(req)
                else:
                    req.cancel()

    def swap(self, agv: AGV) -> ProcessGenerator:
        """Swap the AGV's depleted battery with a pre-charged one from the pool.

        Raises ``RuntimeError`` if this station does not support swapping. Interrupting before the swap
        completes returns any reserved charged battery to the pool and releases or cancels the slot.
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
                if battery.triggered:
                    self._swap_pool.put(1)
                else:
                    battery.cancel()
                raise

            # Set AGV battery to full
            agv.battery.level = agv.battery.capacity
            agv.skip_idle_power()  # the level was replaced: idle power counts again from here
            self._battery_changed(agv)

            occupied = self.env.now - start
            self.total_occupied_time += occupied
            self.total_swaps += 1

            # Kick off background recharge of the depleted battery
            self.env.process(self._replenish_pool())
        finally:
            if req.triggered:
                self._slots.release(req)
            else:
                req.cancel()

    def _battery_changed(self, agv: AGV) -> None:
        """Emit ``agv.battery_changed`` after a recharge or a swap changed the AGV's battery level."""
        env = self.env
        if env.wants(AgvBatteryChanged):
            level = wire_float(agv.battery.level)
            env.emit(
                AgvBatteryChanged(agv=agv.id, battery=level, deltas=Deltas.build().set(agv.id, "battery", level).done())
            )

    def _slot_changed(self, request: Request, granted: bool) -> None:
        """Emit ``charging.started`` after a slot was granted and ``charging.ended`` after it was released."""
        env = self.env
        cls = ChargingStarted if granted else ChargingEnded
        if env.wants(cls):
            slot = cast("_SlotRequest", request)
            in_use = self._slots.count
            env.emit(
                cls(
                    station=self.id,
                    agv=slot.agv.id,
                    mode=slot.mode,
                    deltas=Deltas.build().set(self.id, "slots_in_use", in_use).done(),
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
