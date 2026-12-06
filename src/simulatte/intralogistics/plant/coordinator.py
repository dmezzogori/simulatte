"""The plant's coordinator: the generic coordinator with the demand intake (companion D-02, D-03, D-70, D-72, R-07).

It issues the orders, releases them (P-01) and, in the plant's round, applies the fixed rules (production, P-03; the
other rules are added by the tasks that build them).
"""

from __future__ import annotations

import math
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from simulatte.environment import deferrable
from simulatte.events import Deltas
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.plant.control import PlantTrigger
from simulatte.intralogistics.plant.demand import DemandError, Order, check_order, issue_problem
from simulatte.intralogistics.plant.events import OrderIssued, OrderReleased
from simulatte.intralogistics.plant.orders import ShippingOrder
from simulatte.intralogistics.plant.production import Batch, Production, ProductionLine, production_times

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence

    import simpy

    from simulatte.environment import Environment
    from simulatte.intralogistics.fleet import Fleet
    from simulatte.intralogistics.plant.config import PlantConfig
    from simulatte.intralogistics.plant.control import PlantController
    from simulatte.intralogistics.plant.demand import DemandContext, DemandFactory, DemandGenerator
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
        self._production_times = production_times(config)
        super().__init__(
            env=env,
            fleets=fleets,
            controller=controller,
            max_round_decisions=max_round_decisions,
            name=name,
            label=label,
        )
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
        self._production.assign()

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
