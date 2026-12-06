"""Production by batches on lines (companion P-01 to P-08; design §6.3, W50; P3-D2, P3-D9, P3-D12).

An issued order is released at ``appointment - k`` (P-01, the coordinator's). Each (order, SKU) pair of its composition
is one indivisible batch, produced on one line, one pallet at a time (P-02). In the plant's round, before admission,
:meth:`Production.assign` gives the first pending batch of the first released order to a free line drawn with one
``plant.line_choice`` draw per batch (P-03, P-04); the line starts the first pallet, creates it on its stand after the
pallet production time of the SKU and awaits its pick-up; at the end of the base pick-up the stand's hook starts the
next pallet at once, or, after the last, completes the batch and frees the line (P-05). Production commits no
pallet to an order (P-06). At the end of the run the timers and batches in progress stay open and nothing is created
in advance (P-08).

``plant.line_choice`` is drawn only here (:func:`choose_line`): the line of a batch depends on which lines are free
when the round runs, not on the order in which the instant's events freed them (P3-D2).
"""

from __future__ import annotations

import bisect
import math
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, Literal

from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.events import Deltas
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.plant.control import PlantTrigger
from simulatte.intralogistics.plant.events import (
    BatchAssigned,
    BatchCompleted,
    ProductionFinished,
    ProductionStarted,
)
from simulatte.intralogistics.plant.exact import exact
from simulatte.intralogistics.plant.holders import LineStand
from simulatte.layout.binding import ComponentKind, node_input, pending, readonly, register_kind

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from simulatte.environment import Environment
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.pallet import Pallet, Position
    from simulatte.intralogistics.plant.config import PlantConfig
    from simulatte.intralogistics.plant.coordinator import PlantCoordinator
    from simulatte.intralogistics.plant.orders import ShippingOrder
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.stand import Stand
    from simulatte.layout.refs import NodeRef, PortRef

__all__ = ["Batch", "BatchState", "LineState", "Production", "ProductionLine", "choose_line", "production_times"]

BatchState = Literal["pending", "assigned", "completed"]
"""The state of a batch (P-02)."""

LineState = Literal["free", "producing", "awaiting_pickup"]
"""The state of a production line (P-02): ``free`` (no batch), ``producing`` (a pallet's timer is running, or the first
one is about to start) and ``awaiting_pickup`` (a finished pallet stands on the stand)."""


@dataclass(eq=False)
class Batch:
    """The pair (order, SKU) of a composition (P-02): `quantity` pallets of `sku` for `order`, all produced on one line.
    `produced` counts the pallets created, `picked` those picked up from the stand. A plain object, not an entity; equal
    only to itself."""

    id: str
    order: ShippingOrder
    sku: SKU
    quantity: int
    state: BatchState
    line: ProductionLine | None
    produced: int
    picked: int


class ProductionLine(Entity, kind="production_line"):
    """A production line (companion P-02): at most one batch and one finished pallet, which it creates on its `stand`
    (the generic :class:`~simulatte.intralogistics.stand.Stand` at its node). `index` is the line's index from 1, the
    ``i`` of the node ``L<i>``. Built before activation.

    Recorded state, written in the initial state and changed only by ``batch.assigned``, ``production.started``,
    ``production.finished`` and ``batch.completed``: ``state`` (:data:`LineState`), ``batch`` (None or the map ``id``,
    ``order``, ``sku``, ``quantity``, ``produced``), ``since`` (the instant the state began), ``until`` (the end of
    the current production while ``producing`` with a pallet started, else None) and the constants ``stand`` (the
    stand's id) and ``index``. The fields change at the events' instants whether or not anything observes them.
    """

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "state": FieldSpec("str"),
            "batch": FieldSpec("map", nullable=True),
            "since": FieldSpec("float"),
            "until": FieldSpec("float", nullable=True),
            "stand": FieldSpec("str"),
            "index": FieldSpec("int"),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        name: str,
        node: NodeRef | PortRef,
        stand: Stand,
        index: int,
        label: str | None = None,
    ) -> None:
        if env.activated:
            raise RuntimeError("ProductionLine: a production line is built before activation")
        self.env = env
        self.name = name
        self._node, self._pending_node = node_input(env, node, component="ProductionLine", parameter="node")
        self.stand: Stand = stand
        """The stand on which the line creates its pallets."""
        self.index = index
        """The line's index, from 1, as in ``L<i>``."""
        self._state: LineState = "free"
        self._batch: Batch | None = None
        self._since = float(env.now)
        self._until: float | None = None
        self._pallet: Pallet | None = None
        env.entities.attach(self, name=name, label=label)

    @property
    def node(self) -> Node:
        """The line's node, a canonical node of the layout's network; read-only."""
        if self._pending_node is not None:
            pending(self, "node")
        assert self._node is not None
        return self._node

    @node.setter
    def node(self, value: Node) -> None:
        readonly("node")

    @property
    def state(self) -> LineState:
        """``free``, ``producing`` or ``awaiting_pickup`` (P-02)."""
        return self._state

    @property
    def batch(self) -> Batch | None:
        """The batch assigned to the line, or None while it is free."""
        return self._batch

    @property
    def pallet(self) -> Pallet | None:
        """The finished pallet awaiting its pick-up, or None."""
        return self._pallet

    def _batch_state(self) -> dict[str, Any] | None:
        batch = self._batch
        if batch is None:
            return None
        return {
            "id": batch.id,
            "order": batch.order.id,
            "sku": batch.sku.id,
            "quantity": batch.quantity,
            "produced": batch.produced,
        }

    def snapshot(self) -> dict[str, Any]:
        """Current entity state: see the class."""
        return {
            "state": self._state,
            "batch": self._batch_state(),
            "since": self._since,
            "until": self._until,
            "stand": self.stand.id,
            "index": self.index,
            "label": self.label,
        }

    def _set(self, state: LineState, until: float | None) -> None:
        self._state, self._since, self._until = state, float(self.env.now), until

    # The four changes of state, each with its event (called by Production only)

    def _assign(self, batch: Batch) -> None:
        batch.state, batch.line, self._batch = "assigned", self, batch
        self._set("producing", None)
        env = self.env
        if env.wants(BatchAssigned):
            env.emit(
                BatchAssigned(
                    line=self.id,
                    batch=batch.id,
                    order=batch.order.id,
                    sku=batch.sku.id,
                    quantity=batch.quantity,
                    deltas=self._deltas("state", "batch", "since", "until"),
                )
            )

    def _start(self, batch: Batch, until: float) -> None:
        self._set("producing", until)
        env = self.env
        if env.wants(ProductionStarted):
            env.emit(
                ProductionStarted(
                    line=self.id,
                    batch=batch.id,
                    index=batch.produced,
                    until=until,
                    deltas=self._deltas("state", "since", "until"),
                )
            )

    def _finish(self, batch: Batch, pallet: Pallet) -> None:
        batch.produced += 1
        self._pallet = pallet
        self._set("awaiting_pickup", None)
        env = self.env
        if env.wants(ProductionFinished):
            env.emit(
                ProductionFinished(
                    line=self.id,
                    batch=batch.id,
                    pallet=pallet.id,
                    deltas=self._deltas("state", "batch", "since", "until"),
                )
            )

    def _complete(self, batch: Batch) -> None:
        batch.state = "completed"
        self._batch, self._pallet = None, None
        self._set("free", None)
        env = self.env
        if env.wants(BatchCompleted):
            env.emit(
                BatchCompleted(
                    line=self.id,
                    batch=batch.id,
                    deltas=self._deltas("state", "batch", "since", "until"),
                )
            )

    def _deltas(self, *fields: str) -> Deltas:
        state = self.snapshot()
        build = Deltas.build()
        for name in fields:
            build.set(self.id, name, state[name])
        return build.done()

    def __repr__(self) -> str:
        return f"ProductionLine(name={self.name!r}, index={self.index}, state={self._state!r})"


register_kind(ComponentKind("production_line", nodes=("node",), placement="beside"))


def production_times(config: PlantConfig) -> dict[str, float]:
    """The pallet production time of each SKU of `config` (a configuration with its defaults): its own
    ``SkuRecord.pallet_production_time`` when given, else ``production.pallet_production_time``, converted to a float
    once."""
    default = config.production.pallet_production_time
    assert default is not None, "production_times: a configuration with its defaults"
    return {
        record.id: float(exact(default if record.pallet_production_time is None else record.pallet_production_time))
        for record in config.demand.skus or ()
    }


def choose_line(env: Environment, free: Sequence[ProductionLine]) -> ProductionLine:
    """The line of a batch (P-04): one ``u = random()`` of the stream ``plant.line_choice``, drawn for every batch (also
    when one line is free, P3-D12), and the free line of index ``floor(u x n_free)`` among `free`, sorted by index."""
    u = env.rng("plant.line_choice").random()
    return free[min(math.floor(u * len(free)), len(free) - 1)]


@dataclass(eq=False)
class _Queued:
    """A released order and its batches not yet assigned, in composition order; ordered by `key`."""

    key: tuple[float, int]
    pending: deque[Batch]


class Production:
    """The plant's production (P-01 to P-08) over `lines`, sorted by index, for the coordinator `coordinator`.

    `times` maps each SKU id to its pallet production time. It becomes the ``listener`` of the stand of each line, which
    must be a :class:`~simulatte.intralogistics.plant.holders.LineStand` (``TypeError`` otherwise)."""

    def __init__(
        self, coordinator: PlantCoordinator, lines: Sequence[ProductionLine], times: Mapping[str, float]
    ) -> None:
        self.coordinator = coordinator
        self.env = coordinator.env
        self.lines = tuple(sorted(lines, key=lambda line: line.index))
        self.times = dict(times)
        self._line_of = {line.stand.id: line for line in self.lines}
        self._queue: list[_Queued] = []
        self._batches: list[Batch] = []
        for line in self.lines:
            stand = line.stand
            if not isinstance(stand, LineStand):
                raise TypeError(f"Production: the stand of {line.id} is a LineStand, got {type(stand).__name__}")
            stand.listener = self

    def batches(self) -> tuple[Batch, ...]:
        """Every batch of a released order, in the order the orders were released and then by composition."""
        return tuple(self._batches)

    def release(self, order: ShippingOrder) -> None:
        """P-01, P-02: `order` is releasable; its batches are pending, one for each pair of its composition."""
        batches = [
            Batch(f"{order.id}/{sku.id}", order, sku, quantity, "pending", None, 0, 0)
            for sku, quantity in order.composition
        ]
        self._batches.extend(batches)
        entry = _Queued((order.appointment, order.sequence), deque(batches))
        bisect.insort(self._queue, entry, key=lambda queued: queued.key)

    def assign(self) -> None:
        """P-03, P-04: while some line is free and some released order has a pending batch, the first such order by
        (appointment, sequence) gives its first pending batch in composition order to a free line drawn by
        :func:`choose_line`, which starts its first pallet."""
        queue = self._queue
        while queue:
            free = [line for line in self.lines if line.state == "free"]
            if not free:
                return
            entry = queue[0]
            batch = entry.pending.popleft()
            if not entry.pending:
                del queue[0]
            line = choose_line(self.env, free)
            line._assign(batch)
            self._begin(line, batch)

    def _begin(self, line: ProductionLine, batch: Batch) -> None:
        """The line starts the next pallet of `batch`: its timer ends the production (P-05)."""
        delay = self.times[batch.sku.id]
        line._start(batch, float(self.env.now) + delay)
        self.env.timeout(delay).callbacks.append(lambda _: self._finished(line, batch))

    def _finished(self, line: ProductionLine, batch: Batch) -> None:
        """The production time of a pallet is over: it is created on the stand (P3-D9), the line awaits its pick-up."""
        pallet = create_pallet(line.stand.position, batch.sku, tags={"batch": batch.id, "order": batch.order.id})
        line._finish(batch, pallet)
        self.coordinator.raise_trigger(PlantTrigger.PALLET_READY, pallet)

    def picked_up(self, position: Position, pallet: Pallet) -> None:
        """The end of the base pick-up from a line's stand (P-05): the line starts the next pallet of its batch at once,
        or, after the last, completes the batch and is free. A pallet that is not the one a line awaits (put on a stand
        by user code) is not the production's."""
        line = self._line_of.get(position.holder.id)
        if line is None or line.pallet is not pallet:
            return
        batch = line.batch
        assert batch is not None
        batch.picked += 1
        line._pallet = None
        if batch.picked < batch.quantity:
            self._begin(line, batch)
            return
        line._complete(batch)
        self.coordinator.raise_trigger(PlantTrigger.LINE_FREED, line)
