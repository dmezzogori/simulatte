from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, Literal

import simpy
import simpy.resources.resource
from simpy.events import ProcessGenerator

from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind
from simulatte.intralogistics.events import ParkingEntered, ParkingLeft, ParkingReleased, ParkingReserved

if TYPE_CHECKING:
    from simulatte.environment import Environment
    from simulatte.layout.refs import NodeRef, PortRef
    from simulatte.intralogistics.agv import AGV
    from simulatte.intralogistics.graph import Node


@dataclass
class _PendingEntry:
    request: simpy.resources.resource.Request
    waiters: int = 0
    admitted: bool = False


class ParkingArea(Entity, kind="parking_area"):
    """A facility where idle AGVs wait for their next assignment: `capacity` places on one node. Its id is ``name``.

    A place is reserved when a move to the area is decided (:meth:`reserve`), taken on arrival (:meth:`arrive`) and
    freed when the vehicle has physically left the area's node (:meth:`leave`); a move that ends elsewhere gives its
    reservation back (:meth:`release`). Available places are ``capacity - len(parked) - len(reserved)`` (design §5.2,
    companion F-16). :meth:`arrive` before activation records a vehicle that starts on the area's node.

    ``FleetCoordinator`` takes a place with :meth:`enter`, a process that waits for one when the area is full; a place
    it obtains is taken at once, as a reservation and an arrival in one step. It gives it back when the AGV next departs
    from that node or when the move ends without arriving, which for a move that turns to charge is when it turns,
    unless the charger is on the area's own node: there the AGV keeps the place (it is given back if the AGV does not
    get there) and rests parked after the charge (spec §7.10). Every place, reserved or taken, holds a request of one
    ``simpy.Resource``, so that the waits of :meth:`enter` count them.

    Events: ``parking.reserved``, ``parking.entered`` (an arrival, or a place obtained by :meth:`enter`),
    ``parking.left`` and ``parking.released``. Recorded state: ``parked`` (in order of arrival), ``reserved`` (in order
    of reservation) and ``capacity``.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "parked": FieldSpec("str", collection="list"),
            "reserved": FieldSpec("str", collection="list"),
            "capacity": FieldSpec("int"),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        node: NodeRef | PortRef,
        capacity: int,
        label: str | None = None,
    ) -> None:
        self.env = env
        self.name = name
        self._node, self._pending_node = node_input(env, node, component="ParkingArea", parameter="node")
        self._resource = simpy.Resource(env, capacity=capacity)
        self._capacity = int(self._resource.capacity)  # the state's constant, read once (studio map spec §6.4)
        self._agv_requests: dict[AGV, simpy.resources.resource.Request] = {}  # the request of every place held
        self._pending_entries: dict[AGV, _PendingEntry] = {}
        self._parked: list[AGV] = []
        self._reserved: list[AGV] = []
        self._starting: list[AGV] = []  # vehicles recorded by an arrival before activation, checked at activation
        env.entities.attach(self, name=name, label=label)

    @property
    def node(self) -> Node:
        if self._pending_node is not None:
            pending(self, "node")
        assert self._node is not None
        return self._node

    @node.setter
    def node(self, value: Node) -> None:
        readonly("node")

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: the ids of the parked AGVs, in order of arrival, of the AGVs holding a reservation, in
        order of reservation, and the capacity, a constant written once in the initial state (studio map spec §6.4), as
        read at construction."""
        return {
            "parked": [agv.id for agv in self._parked],
            "reserved": [agv.id for agv in self._reserved],
            "capacity": self._capacity,
            "label": self.label,
        }

    @property
    def capacity(self) -> int:
        """The number of parking places."""
        return int(self._resource.capacity)

    @property
    def available(self) -> int:
        """The places neither taken nor reserved: ``capacity - len(parked) - len(reserved)``."""
        return self.capacity - len(self._parked) - len(self._reserved)

    @property
    def available_capacity(self) -> int:
        """The places :meth:`enter` would obtain at once (``FleetCoordinator``'s reading of :attr:`available`)."""
        return int(self._resource.capacity - self._resource.count)

    @property
    def parked(self) -> tuple[AGV, ...]:
        """The AGVs on their places, in order of arrival."""
        return tuple(self._parked)

    @property
    def reserved(self) -> tuple[AGV, ...]:
        """The AGVs holding a reservation, in order of reservation."""
        return tuple(self._reserved)

    def _take_place(self, agv: AGV, action: str) -> simpy.resources.resource.Request:
        """The request of a new place for `agv`; ``ValueError``, changing nothing, when none is available or `agv`
        holds one here."""
        if agv in self._agv_requests:
            raise ValueError(f"{self.id}: {agv.id} already holds a place here, it cannot {action}")
        if self.available < 1 or self.available_capacity < 1:
            raise ValueError(f"{self.id}: no place is available for {agv.id} to {action}")
        request = self._resource.request()
        assert request.triggered  # a place is available: SimPy grants it at once
        self._agv_requests[agv] = request
        return request

    def reserve(self, agv: AGV) -> None:
        """Reserve a place for `agv`, at the decision of a move to the area; emits ``parking.reserved``.

        ``ValueError``, changing nothing, when no place is available or `agv` holds one here.
        """
        self._take_place(agv, "reserve one")
        reserved = self._reserved
        reserved.append(agv)
        env = self.env
        if env.wants(ParkingReserved):
            env.emit(
                ParkingReserved(
                    area=self.id,
                    agv=agv.id,
                    deltas=Deltas.build().insert(self.id, "reserved", len(reserved) - 1, agv.id).done(),
                )
            )

    def arrive(self, agv: AGV) -> None:
        """`agv` arrived on its reserved place, which it now takes; emits ``parking.entered``.

        Before activation it records a vehicle that starts on the area's node, which takes a place without a
        reservation; activation checks that it stands there (``ValueError`` otherwise). After activation ``ValueError``,
        changing nothing, for a vehicle without a reservation here or that does not stand on the area's node.
        """
        env = self.env
        build = Deltas.build()
        if not env.activated:
            self._take_place(agv, "arrive")
            if not self._starting:
                env.on_activate(self._check_starting)
            self._starting.append(agv)
        else:
            if agv not in self._reserved:
                raise ValueError(f"{self.id}: {agv.id} has no reserved place here")
            if agv.current_node != self.node:
                node = agv.current_node
                where = "no node" if node is None else node.id
                raise ValueError(f"{self.id}: {agv.id} stands on {where}, not on the area's node {self.node.id}")
            self._reserved.remove(agv)
            build.remove(self.id, "reserved", agv.id)
        parked = self._parked
        parked.append(agv)
        if env.wants(ParkingEntered):
            build.insert(self.id, "parked", len(parked) - 1, agv.id)
            env.emit(ParkingEntered(area=self.id, agv=agv.id, deltas=build.done()))

    def _check_starting(self) -> None:
        """Activation initializer: every vehicle recorded by :meth:`arrive` before activation stands on the node."""
        for agv in self._starting:
            if agv.current_node != self.node:
                raise ValueError(
                    f"{self.id}: {agv.id} was recorded as parked here but does not start on {self.node.id}"
                )
        self._starting = []

    def release(self, agv: AGV, reason: Literal["preempted", "stopped"]) -> None:
        """Give back the reservation of `agv`, whose move ended without arriving: ``"preempted"`` (a mission or a charge
        interrupted it) or ``"stopped"`` (it ended elsewhere); emits ``parking.released``. ``ValueError``, changing
        nothing, for a vehicle without a reservation here."""
        if agv not in self._reserved:
            raise ValueError(f"{self.id}: {agv.id} has no reserved place here")
        self._reserved.remove(agv)
        self._resource.release(self._agv_requests.pop(agv))
        env = self.env
        if env.wants(ParkingReleased):
            env.emit(
                ParkingReleased(
                    area=self.id,
                    agv=agv.id,
                    reason=reason,
                    deltas=Deltas.build().remove(self.id, "reserved", agv.id).done(),
                )
            )

    def enter(self, agv: AGV) -> ProcessGenerator:
        """Request a parking place for ``FleetCoordinator``. Blocks if the area is full.

        Emits ``parking.entered`` once the place is obtained. Entering again for an already parked AGV is a
        no-op: it keeps its original place and emits no event. Concurrent calls for the same AGV share one
        admission. Interrupting a waiting call cancels only that caller's wait; the reservation is cancelled
        or released when no callers remain waiting for it.
        """
        if agv in self._agv_requests:
            return
        pending = self._pending_entries.get(agv)
        if pending is None:
            pending = _PendingEntry(self._resource.request())
            self._pending_entries[agv] = pending
        pending.waiters += 1
        try:
            yield pending.request
            # Remember admission on the shared reservation: a previous caller may
            # already have left the area before another caller resumes.
            if pending.admitted:
                return
            pending.admitted = True
            del self._pending_entries[agv]
            self._agv_requests[agv] = pending.request
            parked = self._parked
            parked.append(agv)
            env = self.env
            if env.wants(ParkingEntered):
                env.emit(
                    ParkingEntered(
                        area=self.id,
                        agv=agv.id,
                        deltas=Deltas.build().insert(self.id, "parked", len(parked) - 1, agv.id).done(),
                    )
                )
        finally:
            pending.waiters -= 1
            if not pending.admitted and pending.waiters == 0:
                del self._pending_entries[agv]
                pending.request.cancel()
                # The slot may have been granted before the interrupt was delivered.
                if pending.request.triggered:
                    self._resource.release(pending.request)

    def leave(self, agv: AGV) -> None:
        """Free the place of the parked *agv*, which left the area's node; emits ``parking.left``.

        Raises ``KeyError``, changing nothing, if the AGV is not parked here.
        """
        if agv not in self._parked:
            raise KeyError(agv)
        self._parked.remove(agv)
        self._resource.release(self._agv_requests.pop(agv))
        env = self.env
        if env.wants(ParkingLeft):
            env.emit(
                ParkingLeft(area=self.id, agv=agv.id, deltas=Deltas.build().remove(self.id, "parked", agv.id).done())
            )

    def __repr__(self) -> str:
        node = "unbound" if self._node is None else repr(self._node.id)  # unbound until the layout is prepared
        return f"ParkingArea(name={self.name!r}, node={node}, capacity={self._resource.capacity})"


register_kind(ComponentKind("parking_area", nodes=("node",), placement="centred"))
