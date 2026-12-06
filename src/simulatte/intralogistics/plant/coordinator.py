"""The plant's coordinator: the generic coordinator with the demand intake (companion D-02, D-03, D-70, D-72, R-07)
and the plant's round (F-21 to F-25).

It issues the orders, releases them (P-01), applies the fixed rules in the plant's round (production, P-03; the other
rules are added by the tasks that build them), holds the plant's view and validates each answer against its slot
(F-24).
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
from simulatte.intralogistics.plant.events import OrderIssued, OrderReleased
from simulatte.intralogistics.plant.holders import WarehouseRack
from simulatte.intralogistics.plant.orders import ShippingOrder
from simulatte.intralogistics.plant.production import Batch, Production, ProductionLine, production_times
from simulatte.intralogistics.plant.rules import mission_type
from simulatte.intralogistics.plant.view import PlantView

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence

    import simpy

    from simulatte.environment import Environment
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.plant.config import PlantConfig
    from simulatte.intralogistics.plant.control import PlantController
    from simulatte.intralogistics.plant.demand import DemandContext, DemandFactory, DemandGenerator
    from simulatte.intralogistics.rack import Rack
    from simulatte.intralogistics.sku import SKU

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
            return (item.order.id, item.area.id)
        return super().apply(item)

    def inputs(self, item: object) -> dict[str, Any]:
        """The generic inputs of `item`, and: ``rule_id``, the companion id of the rule of the invalid decision being
        diagnosed (:data:`~simulatte.intralogistics.plant.control.PLANT_RULE_IDS`); ``type``, the type of a mission
        decided (A, B or C, from its pallet's holder, C-03); ``order`` and ``area`` of an area assignment; and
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
        if isinstance(item, AssignArea):
            found["order"] = item.order.id
            found["area"] = item.area.id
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
