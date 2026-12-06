"""The plant's coordinator: the generic coordinator with the demand intake (companion D-02, D-03, D-70, D-72, R-07)
and the plant's round (F-21 to F-25).

It issues the orders, releases them (P-01), applies the fixed rules in the plant's round (production, P-03; the other
rules are added by the tasks that build them), holds the plant's view and validates each answer against its slot
(F-24). It applies the area assignments (A-10 to A-13), keeps the commitment of pallets to orders (C-04, C-05) and the
orders' staging history (A-30 to A-32).
"""

from __future__ import annotations

import math
import weakref
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal, NoReturn, cast

from simulatte.environment import deferrable
from simulatte.events import Deltas
from simulatte.intralogistics.control import Assign, InvalidDecision, ReplacePallet, Revoke
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, Position
from simulatte.intralogistics.plant.control import PERMITTED, PLANT_RULE_IDS, AssignArea, PlantTrigger
from simulatte.intralogistics.plant.demand import DemandError, Order, check_order, issue_problem
from simulatte.intralogistics.plant.events import (
    ColumnOpened,
    CommitmentMade,
    CommitmentReleased,
    OrderAssigned,
    OrderIssued,
    OrderReleased,
)
from simulatte.intralogistics.plant.holders import ShippingArea, WarehouseRack
from simulatte.intralogistics.plant.orders import ShippingOrder
from simulatte.intralogistics.plant.production import Batch, Production, ProductionLine, production_times
from simulatte.intralogistics.plant.rules import mission_type
from simulatte.intralogistics.plant.view import PlantView

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence

    import simpy

    from simulatte.environment import Environment
    from simulatte.intralogistics.dock import Dock
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.graph import Node
    from simulatte.intralogistics.plant.config import PlantConfig
    from simulatte.intralogistics.plant.control import PlantController
    from simulatte.intralogistics.plant.demand import DemandContext, DemandFactory, DemandGenerator
    from simulatte.intralogistics.rack import Rack
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.staging import StagingArea

__all__ = ["PlantCoordinator"]


class PlantCoordinator(Coordinator):
    """The coordinator of a plant: the generic coordinator of `fleets` and `controller`, and the demand intake.

    **The intake** (D-03). When the environment activates, after the coordinator's own activation, `demand` is called
    once with `context` (what it raises comes out of the activation unchanged), and one process asks the generator for
    its first order, then for the next one each time it issues an order. An order whose issue is at or after `horizon`
    is dropped unchecked and ends the intake (D-70), and so does None. Otherwise the issue is checked at once
    (``issue_problem``), the process waits until the issue, and there checks the whole order (``check_order``, with
    ``Q`` the generator's ``quantity`` when it declares one, D-02). A violation raises
    :class:`~simulatte.intralogistics.plant.demand.DemandError` out of the run, naming the generator, the order, the
    output and the constraint; it is not a ``RunFailure`` (R-07). At the issue the order becomes a
    :class:`~simulatte.intralogistics.plant.orders.ShippingOrder` (:meth:`orders`), ``order.issued`` is emitted and
    ``ORDER_ISSUED`` is raised with the shipping order as subject.

    **Release and production** (P-01 to P-05). At the issue the order's release is ``appointment - k``; at that instant
    (at once when it is not later than the issue) ``order.released`` is emitted and ``ORDER_RELEASED`` raised with the
    shipping order as subject. The plant's round (:meth:`before_round`) runs the fixed rules before the slots are asked:
    production assignment (:class:`~simulatte.intralogistics.plant.production.Production`; admission follows it). A
    production line's events raise ``PALLET_READY`` (subject the pallet) and ``LINE_FREED`` (subject the line); the
    round runs only at an instant at which a trigger was raised, so each change that can enable an assignment raises
    one at its own instant.

    **Storage** (K-05, C-01). Each rack of `racks` must be a
    :class:`~simulatte.intralogistics.plant.holders.WarehouseRack` (``TypeError`` otherwise), whose drop-off end comes
    here (:meth:`stored`): the pallet's warehouse entry time is set (:meth:`entered_at`) and ``PALLET_STORED`` raised
    with the pallet as subject.

    **Areas and commitment** (A-10 to A-13, A-30 to A-32, C-04, C-05). `areas` maps each staging area, by (dock, area),
    to its dock; each must be a :class:`~simulatte.intralogistics.plant.holders.ShippingArea` (``TypeError`` otherwise),
    whose drop-off end comes here (:meth:`staged`). An :class:`~simulatte.intralogistics.plant.control.AssignArea` is
    applied here (:meth:`apply`): the order gets the area, its dock and the next assignment sequence number, joins its
    dock's queue (T-02, :meth:`dock_queue`), ``order.assigned`` is emitted, ``COLUMN_OPENED`` and ``AREA_ASSIGNED`` are
    raised with the order as subject, and admission is checked at once (:meth:`admit`). The plant's mission rules commit
    a pallet to its order at the confirmation of its B mission, release it at the mission's revocation and swap it at a
    replacement (:meth:`commitment`).

    **The plant's round** (F-21 to F-25). The slots receive a
    :class:`~simulatte.intralogistics.plant.view.PlantView` (:attr:`view`). :meth:`apply` refuses an answer outside its
    slot's decisions (``not_permitted``, F-24) before it applies it; :meth:`inputs` adds to the diagnosis of an invalid
    decision the companion id of the rule (``rule_id``), the mission's type, the order of an area assignment and the
    answers of the helper slots asked in the round. `roles` maps ``"A"``, ``"B"`` and ``"C"`` to the fleet that serves
    each (:meth:`fleet_of`); `config` is the configuration with its defaults.
    """

    def __init__(
        self,
        *,
        env: Environment,
        fleets: Sequence[Fleet],
        controller: PlantController,
        demand: DemandFactory,
        context: DemandContext,
        skus: Sequence[SKU],
        lines: Sequence[ProductionLine],
        racks: Sequence[Rack] = (),
        areas: Mapping[StagingArea, Dock] = MappingProxyType({}),
        roles: Mapping[str, Fleet],
        config: PlantConfig,
        horizon: float,
        max_round_decisions: int = 10_000,
        name: str | None = None,
        label: str | None = None,
    ) -> None:
        self._demand = demand
        self._context = context
        self._skus = MappingProxyType({sku.id: sku for sku in skus})
        self.horizon = horizon
        """The end of the run, ``t_1`` (R-03): no order is issued at or after it."""
        self._orders: list[ShippingOrder] = []
        self._lines = tuple(sorted(lines, key=lambda line: line.index))
        self._racks = tuple(racks)
        for rack in self._racks:
            if not isinstance(rack, WarehouseRack):
                raise TypeError(
                    f"PlantCoordinator: a rack of the plant forwards its drop-offs (a WarehouseRack); {rack.id} is a "
                    f"{type(rack).__name__}"
                )
        self._areas: Mapping[StagingArea, Dock] = MappingProxyType(dict(areas))
        for area in self._areas:
            if not isinstance(area, ShippingArea):
                raise TypeError(
                    f"PlantCoordinator: a staging area of the plant forwards its drop-offs (a ShippingArea); {area.id} "
                    f"is a {type(area).__name__}"
                )
        self._holding: dict[StagingArea, ShippingOrder | None] = dict.fromkeys(self._areas)
        self._queues: dict[Dock, list[ShippingOrder]] = {}
        self._assignments = 0  # the sequence number of the last area assignment (A-11)
        self._commitments: weakref.WeakKeyDictionary[Pallet, ShippingOrder] = weakref.WeakKeyDictionary()
        self._access: dict[Node, StagingArea] | None = None  # each row's access nodes, resolved on first use
        self._roles: Mapping[str, Fleet] = MappingProxyType(dict(roles))
        self._config = config
        self._production_times = production_times(config)
        self._entries: weakref.WeakKeyDictionary[Pallet, float] = weakref.WeakKeyDictionary()
        self._helpers: list[dict[str, Any]] = []  # the helper slots asked in the round running, with their answers
        self._error: InvalidDecision | None = None  # the error of the invalid decision being diagnosed
        super().__init__(
            env=env,
            fleets=fleets,
            controller=controller,
            max_round_decisions=max_round_decisions,
            name=name,
            label=label,
        )
        # The generic coordinator builds its own view and takes no other: the plant's replaces it before anything reads
        # it (every read is ``self._view`` at call time).
        self._view = PlantView(self, self._raised_pairs)
        for rack in self._racks:
            cast("WarehouseRack", rack).listener = self
        for area in self._areas:
            cast("ShippingArea", area).listener = self
        self._production = Production(self, self._lines, self._production_times)
        self._start_intake()

    @property
    def skus(self) -> Mapping[str, SKU]:
        """The plant's SKUs by id, in master order."""
        return self._skus

    @property
    def lines(self) -> tuple[ProductionLine, ...]:
        """The production lines, by index."""
        return self._lines

    @property
    def racks(self) -> tuple[Rack, ...]:
        """The racks of the warehouse, by service aisle."""
        return self._racks

    @property
    def areas(self) -> tuple[StagingArea, ...]:
        """The staging areas, by (dock, area)."""
        return tuple(self._areas)

    def dock_of(self, area: StagingArea) -> Dock:
        """The dock `area` belongs to (A-01)."""
        return self._areas[area]

    def order_of(self, area: StagingArea) -> ShippingOrder | None:
        """The order `area` holds, or None for a free area (A-01, A-13)."""
        return self._holding.get(area)

    def dock_queue(self, dock: Dock) -> tuple[ShippingOrder, ...]:
        """The orders assigned to the areas of `dock`, in assignment order (T-02): each once, whatever area it was
        given."""
        return tuple(self._queues.get(dock, ()))

    def commitment(self, pallet: Pallet) -> ShippingOrder | None:
        """The order `pallet` is committed to (C-04), or None; a commitment holds through delivery."""
        return self._commitments.get(pallet)

    @property
    def config(self) -> PlantConfig:
        """The plant's configuration with its defaults."""
        return self._config

    @property
    def k(self) -> float:
        """The production lead ``k`` in seconds (P-01)."""
        return self._context.k

    @property
    def view(self) -> PlantView:
        """The plant's read-only view, which the slots receive."""
        return cast("PlantView", self._view)

    def fleet_of(self, role: Literal["A", "B", "C"]) -> Fleet:
        """The fleet that serves `role` (F-02): the AB fleet for A and B under shared management; ``ValueError`` for
        another role."""
        fleet = self._roles.get(role)
        if fleet is None:
            raise ValueError(f"fleet_of: the role is 'A', 'B' or 'C' of a plant's fleets, got {role!r}")
        return fleet

    def entered_at(self, pallet: Pallet) -> float | None:
        """The warehouse entry time of `pallet`, the end of its last base drop-off into a rack slot (C-01, K-05); None
        before it."""
        return self._entries.get(pallet)

    def stored(self, position: Position, pallet: Pallet) -> None:
        """The end of the base drop-off of `pallet` into the rack slot `position` (K-05): its warehouse entry time is
        now (C-01) and ``PALLET_STORED`` is raised with the pallet as subject."""
        self._entries[pallet] = float(self.env.now)
        self.raise_trigger(PlantTrigger.PALLET_STORED, pallet)

    def staged(self, position: Position, pallet: Pallet) -> None:
        """The end of the drop-off of `pallet` at the staging position `position` (A-30, A-31). For a pallet committed
        to the order its area holds, the drop-off is marked in the order's history; ``PALLET_STAGED`` is raised with the
        pallet as subject; and when the drop-off completed the order's open column, the next column of its sequence
        opens: ``column.opened`` and ``COLUMN_OPENED`` with the order as subject."""
        self.raise_trigger(PlantTrigger.PALLET_STAGED, pallet)
        order = self._commitments.get(pallet)
        if order is None or self._holding.get(cast("StagingArea", position.holder)) is not order:
            return  # a pallet of no order this area holds (a mission under other rules): no history
        before = order.open_column
        order._drop(position, pallet)
        column = order.open_column
        if column is not None and column != before:
            env = self.env
            if env.wants(ColumnOpened):
                area = cast("StagingArea", position.holder)
                env.emit(ColumnOpened(order=order.id, area=area.id, column=column, deltas=Deltas.EMPTY))
            self.raise_trigger(PlantTrigger.COLUMN_OPENED, order)

    def access_area(self, node: Node) -> StagingArea | None:
        """The staging area of which `node` is an access node of a row (G-34), or None."""
        access = self._access
        if access is None:
            access = self._access = {
                lane.nodes[end]: area for area in self._areas for lane in area.lanes() for end in (0, -1)
            }
        return access.get(node)

    def orders(self) -> tuple[ShippingOrder, ...]:
        """The orders issued so far, by sequence."""
        return tuple(self._orders)

    def batches(self) -> tuple[Batch, ...]:
        """The batches of the released orders, in release order and then by composition (P-02)."""
        return self._production.batches()

    def before_round(self) -> None:
        """The plant's round, before the slots are asked (F-21, W50): production assignment (P-03, P-04); admission
        follows it."""
        super().before_round()
        self._helpers.clear()
        self._production.assign()
        self.admit()

    def admit(self) -> None:
        """Admission (T-03), checked in the plant's round after production assignment and at once after an area
        assignment (F-21). The yard and the trucks are not built yet: it does nothing."""

    # The plant's decisions (F-24, F-25)

    def apply(self, item: object) -> tuple[str, ...]:
        """Validate and apply `item`, a decision of the slot ``controller.asking``: ``not_permitted`` (F-24) for a
        decision that the slot may not answer (:data:`~simulatte.intralogistics.plant.control.PERMITTED`; a slot name
        it does not list, of a joint controller that sets its own, is not checked); an
        :class:`~simulatte.intralogistics.plant.control.AssignArea` is the plant's and names the order and the area;
        every other decision is the generic coordinator's, through the fleets' commands and the plant's mission
        rules."""
        asking = self.controller.asking
        permitted = PERMITTED.get(asking)
        if permitted is not None and not isinstance(item, permitted):
            raise InvalidDecision("not_permitted", f"the slot {asking} may not answer {type(item).__name__}")
        if isinstance(item, AssignArea):
            self._assign_area(item.order, item.area)
            return (item.order.id, item.area.id)
        return super().apply(item)

    def _assign_area(self, order: ShippingOrder, area: StagingArea) -> None:
        """A-10 to A-13: validate the assignment of `order` to `area` completely, then apply it.

        Refusals, in this order: ``unknown_order`` and ``unknown_area``, an order or an area that is not the plant's;
        ``order_assigned_once``, an order assigned before, to any area (A-11); ``area_not_free``, an area that holds an
        order (A-01, A-13). ``order_completed`` (A-11), which comes before ``order_assigned_once``, needs the trucks'
        departure, which completes an order (T-07); until it exists no order is completed. Applying: the order gets the
        area, its dock, the next sequence number and the instant (its history of drop-offs, the area's position memory,
        starts empty, A-32), the dock's queue gains it (T-02), ``order.assigned`` is emitted, ``COLUMN_OPENED`` (its
        column 11) and ``AREA_ASSIGNED`` are raised with the order as subject, and admission is checked (:meth:`admit`).
        Nothing else
        is reserved and no vehicle is needed (A-10, A-12)."""
        if not any(order is known for known in self._orders):
            raise InvalidDecision("unknown_order", f"{_shown(order)} is not an order of {self.id}")
        if not any(area is known for known in self._areas):
            raise InvalidDecision("unknown_area", f"{_shown(area)} is not a staging area of {self.id}")
        if order.assignment is not None:
            assert order.area is not None
            raise InvalidDecision(
                "order_assigned_once", f"{order.id} was assigned to {order.area.id} (assignment {order.assignment})"
            )
        holder = self._holding[area]
        if holder is not None:
            raise InvalidDecision("area_not_free", f"{area.id} holds {holder.id}")
        self._assignments += 1
        dock = self._areas[area]
        order._assign(area, dock, self._assignments, float(self.env.now))
        self._holding[area] = order
        self._queues.setdefault(dock, []).append(order)
        env = self.env
        if env.wants(OrderAssigned):
            env.emit(
                OrderAssigned(
                    order=order.id, area=area.id, dock=dock.id, sequence=self._assignments, deltas=Deltas.EMPTY
                )
            )
        self.raise_trigger(PlantTrigger.COLUMN_OPENED, order)
        self.raise_trigger(PlantTrigger.AREA_ASSIGNED, order)
        self.admit()

    def _commit(self, pallet: Pallet, order: ShippingOrder, mission: Mission) -> None:
        """C-04: `pallet` is committed to `order` by its B mission `mission` (``commitment.made``)."""
        self._commitments[pallet] = order
        order._commit(pallet.sku, 1)
        env = self.env
        if env.wants(CommitmentMade):
            env.emit(CommitmentMade(order=order.id, pallet=pallet.id, mission=mission.id, deltas=Deltas.EMPTY))

    def _release_commitment(self, pallet: Pallet, mission: Mission, reason: str) -> ShippingOrder | None:
        """C-05: the commitment of `pallet` is released, for `reason` (``commitment.released``); returns its order, or
        None for a pallet that was committed to none."""
        order = self._commitments.pop(pallet, None)
        if order is None:
            return None
        order._commit(pallet.sku, -1)
        env = self.env
        if env.wants(CommitmentReleased):
            env.emit(
                CommitmentReleased(
                    order=order.id, pallet=pallet.id, mission=mission.id, reason=reason, deltas=Deltas.EMPTY
                )
            )
        return order

    def inputs(self, item: object) -> dict[str, Any]:
        """The generic inputs of `item`, and: ``rule_id``, the companion id of the rule of the invalid decision being
        diagnosed (:data:`~simulatte.intralogistics.plant.control.PLANT_RULE_IDS`); ``type``, the type of a mission
        decided (A, B or C, from its pallet's holder, C-03); ``order``, the order an area assignment names, or the order
        held by the destination's area of a B mission (None for none); ``area`` of an area assignment; and
        ``helpers``, each helper slot asked in the round with the subject it was asked about and its answers."""
        found = super().inputs(item)
        error = self._error
        if error is not None:
            found["rule_id"] = PLANT_RULE_IDS.get(error.rule)
        origin: Pallet | Position | None = None
        mission = getattr(item, "mission", None)
        if isinstance(item, (Revoke, ReplacePallet)) and isinstance(mission, Mission):
            origin = mission.origin  # where its pallet was when it was confirmed, also once it is picked up
        elif isinstance(item, Assign):
            origin = item.pallet
        kind = None if origin is None else mission_type(origin)
        if kind is not None:
            found["type"] = kind
        if kind == "B" and isinstance(item, Assign) and isinstance(item.destination, Position):
            order = self._holding.get(cast("StagingArea", item.destination.holder))
            found["order"] = None if order is None else order.id
        if isinstance(item, AssignArea):  # by id, also for an ill-typed answer the round refuses
            found["order"] = getattr(item.order, "id", None)
            found["area"] = getattr(item.area, "id", None)
        if self._helpers:
            found["helpers"] = [dict(asked) for asked in self._helpers]
        return found

    def _helper_asked(self, slot: str, subject: str, answers: Sequence[object]) -> None:
        """A helper slot was asked through the view: kept for the diagnosis of the round."""
        shown = [getattr(answer, "id", repr(answer)) for answer in answers]
        self._helpers.append({"slot": slot, "subject": subject, "answers": shown})

    def _invalid(self, item: object, error: InvalidDecision) -> NoReturn:
        """The generic failure of an invalid decision, with the error kept while :meth:`inputs` reads it."""
        self._error = error
        try:
            super()._invalid(item, error)
        finally:
            self._error = None

    # The intake (D-03)

    @deferrable
    def _start_intake(self) -> None:
        """At activation, after the coordinator's own activation: call the factory, outside any process so that what
        it raises leaves the activation as it was raised, and start the intake process."""
        generator: DemandGenerator = self._demand(self._context)
        self.env.process(self._intake(generator))

    def _intake(self, generator: DemandGenerator) -> Generator[simpy.Event, Any, None]:
        context = self._context
        name = str(getattr(generator, "name", type(generator).__name__))
        quantity = getattr(generator, "quantity", None)
        previous: Order | None = None
        while True:
            order = generator.next_order()
            if order is None:
                return
            if not isinstance(order, Order):
                raise DemandError(name, None, repr(order), "the generator yields an Order or None")
            issue = order.issue
            if isinstance(issue, (int, float)) and not isinstance(issue, bool) and issue >= self.horizon:
                return  # D-70: at or after the end of the run, not issued and not checked
            problem = issue_problem(order, previous)
            if problem is not None:
                raise DemandError(name, order.sequence, repr(order), problem)
            yield from self._until(float(issue))
            problem = check_order(order, previous=previous, skus=context.skus, k=context.k, Q=quantity)
            if problem is not None:
                raise DemandError(name, order.sequence, repr(order), problem)
            self._issue(order)
            previous = order

    def _until(self, until: float) -> Generator[simpy.Event, Any, None]:
        """Wait until exactly `until`, not earlier than now: a step that would overshoot it is shortened, and a step
        that falls short of it is completed by an exact difference."""
        env = self.env
        now = float(env.now)
        delay = until - now
        while now + delay > until:
            delay = math.nextafter(delay, -math.inf)
        yield env.timeout(delay)
        if env.now < until:
            yield env.timeout(until - env.now)

    def _issue(self, order: Order) -> None:
        """Issue `order` now (D-72): its shipping order, ``order.issued`` and ``ORDER_ISSUED``."""
        appointment = float(order.appointment)
        shipping = ShippingOrder(
            id=order.id,
            sequence=order.sequence,
            issue=float(order.issue),
            appointment=appointment,
            deadline=float(order.deadline),
            release=appointment - self._context.k,
            composition=tuple((self._skus[sku], quantity) for sku, quantity in order.composition),
            quantity=order.quantity,
        )
        self._orders.append(shipping)
        env = self.env
        if env.wants(OrderIssued):
            env.emit(
                OrderIssued(
                    order=shipping.id,
                    sequence=shipping.sequence,
                    issue=shipping.issue,
                    composition=tuple((sku, quantity) for sku, quantity in order.composition),
                    appointment=shipping.appointment,
                    deadline=shipping.deadline,
                    deltas=Deltas.EMPTY,
                )
            )
        self.raise_trigger(PlantTrigger.ORDER_ISSUED, shipping)
        if shipping.release <= float(env.now):
            self._release(shipping)
        else:
            env.process(self._release_at(shipping))

    def _release_at(self, order: ShippingOrder) -> Generator[simpy.Event, Any, None]:
        yield from self._until(order.release)
        self._release(order)

    def _release(self, order: ShippingOrder) -> None:
        """P-01: `order` is releasable now: ``order.released``, its batches are pending and ``ORDER_RELEASED`` is
        raised."""
        env = self.env
        if env.wants(OrderReleased):
            env.emit(OrderReleased(order=order.id, release=order.release, deltas=Deltas.EMPTY))
        self._production.release(order)
        self.raise_trigger(PlantTrigger.ORDER_RELEASED, order)


def _shown(value: object) -> str:
    ident = getattr(value, "id", None)
    return repr(ident if isinstance(ident, str) else value)
