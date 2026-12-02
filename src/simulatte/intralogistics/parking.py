from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

import simpy
import simpy.resources.resource
from simpy.events import ProcessGenerator

from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind
from simulatte.intralogistics.events import ParkingEntered, ParkingLeft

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
    """A facility where idle AGVs wait for their next assignment.

    Wraps a ``simpy.Resource`` to model finite parking capacity. Each AGV's
    resource request is tracked individually so that ``leave()`` releases the
    correct slot. Its id is ``name``.

    Events (spec §6.4): ``parking.entered`` when ``enter`` obtained a slot and ``parking.left`` when ``leave``
    released it. ``FleetCoordinator`` takes a slot at the decision to move an idle AGV to the node of an area and gives
    it back when the AGV next departs from that node or when the move ends without arriving, which for a move that turns
    to charge is when it turns, unless the charger is on the area's own node: there the AGV keeps the slot (it is given
    back if the AGV does not get there) and rests parked after the charge (spec §7.10).
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {"parked": FieldSpec("str", collection="list"), "capacity": FieldSpec("int")}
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
        self._agv_requests: dict[AGV, simpy.resources.resource.Request] = {}
        self._pending_entries: dict[AGV, _PendingEntry] = {}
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
        """Current entity state: the ids of the parked AGVs, in order of arrival, and the capacity, a constant written
        once in the initial state (studio map spec §6.4), as read at construction."""
        return {"parked": [agv.id for agv in self._agv_requests], "capacity": self._capacity, "label": self.label}

    @property
    def capacity(self) -> int:
        """The number of parking slots."""
        return int(self._resource.capacity)

    @property
    def available_capacity(self) -> int:
        return int(self._resource.capacity - self._resource.count)

    def enter(self, agv: AGV) -> ProcessGenerator:
        """Request a parking slot. Blocks if the area is full.

        Emits ``parking.entered`` once the slot is obtained. Entering again for an already parked AGV is a
        no-op: it keeps its original slot and emits no event. Concurrent calls for the same AGV share one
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
            requests = self._agv_requests
            requests[agv] = pending.request
            env = self.env
            if env.wants(ParkingEntered):
                env.emit(
                    ParkingEntered(
                        area=self.id,
                        agv=agv.id,
                        deltas=Deltas.build().insert(self.id, "parked", len(requests) - 1, agv.id).done(),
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
        """Release the parking slot held by *agv*.

        Raises ``KeyError`` if the AGV is not currently parked.
        """
        req = self._agv_requests.pop(agv)
        self._resource.release(req)
        env = self.env
        if env.wants(ParkingLeft):
            env.emit(
                ParkingLeft(area=self.id, agv=agv.id, deltas=Deltas.build().remove(self.id, "parked", agv.id).done())
            )

    def __repr__(self) -> str:
        node = "unbound" if self._node is None else repr(self._node.id)  # unbound until the layout is prepared
        return f"ParkingArea(name={self.name!r}, node={node}, capacity={self._resource.capacity})"


register_kind(ComponentKind("parking_area", nodes=("node",), placement="centred"))
