"""The demand of a plant: the order record, the generator contract and the checks of each order (companion §5.1, D-01 to
D-03, D-70, R-07; design §6.5).

A :data:`DemandFactory` is called once per run with a :class:`DemandContext` and returns a :class:`DemandGenerator`,
which the plant asks for its first order at the start and for the next one each time it issues an order. The plant
checks every order with :func:`check_order` and stops the run with a :class:`DemandError`, never a ``RunFailure``,
at the first violation (R-07).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

from simulatte.intralogistics.plant.config import TRUCK_CAPACITY

if TYPE_CHECKING:
    import random

    from simulatte.environment import Environment
    from simulatte.intralogistics.plant.config import DemandConfig

__all__ = [
    "DemandContext",
    "DemandError",
    "DemandFactory",
    "DemandGenerator",
    "Order",
    "check_order",
]


@dataclass(frozen=True)
class Order:
    """An order as a generator yields it and a demand trace stores it (D-01).

    `sequence` numbers the orders 1, 2, ...; `issue` is when the plant receives it; `composition` the ``(SKU id,
    quantity)`` pairs in the order their batches are produced (P-02), never re-sorted; `appointment` the truck's
    appointment, `deviation` the truck's arrival deviation and `deadline` the end of loading (D-11). `profile` is the
    index of the profile it was drawn from, when there is one."""

    sequence: int
    issue: float
    composition: tuple[tuple[str, int], ...]
    appointment: float
    deviation: float
    deadline: float
    profile: int | None = None

    @property
    def id(self) -> str:
        """``order-<sequence>``."""
        return f"order-{self.sequence}"

    @property
    def quantity(self) -> int:
        """The order's quantity ``q``: the sum of its quantities (D-01)."""
        return sum(quantity for _, quantity in self.composition)

    @property
    def actual_arrival(self) -> float:
        """``appointment + deviation`` (D-01, D-11)."""
        return self.appointment + self.deviation


class DemandGenerator(Protocol):
    """What yields a plant's orders (D-03). `name` names it in a demand error. :meth:`next_order` gives the next order,
    or None when there is no further one. A generator may declare ``quantity: int``, the size every one of its orders
    must have, which the plant then checks at each issue (D-02)."""

    name: str

    def next_order(self) -> Order | None: ...


@dataclass(frozen=True)
class DemandContext:
    """What a generator receives (D-03): the SKU ids in master order, ``Q``, the demand parameters of the configuration
    and the production lead ``k``, and its own random streams; nothing of the simulation's state."""

    skus: tuple[str, ...]
    Q: int
    config: DemandConfig
    k: float
    _env: Environment = field(repr=False, compare=False)

    def stream(self, name: str) -> random.Random:
        """The environment's stream ``demand.<name>`` (R-02)."""
        return self._env.rng("demand." + name)


DemandFactory = Callable[[DemandContext], DemandGenerator]
"""Makes the generator of a run from its context (D-03). A factory may define ``check(config: PlantConfig) -> None``,
raising ``ConfigError`` for a configuration it cannot serve; ``build_plant`` calls it before it builds anything."""


class DemandError(ValueError):
    """An order that breaks D-01 or D-02 (R-07): `generator` names the generator, `order` the order's sequence (None
    for an output that is not an order), `output` is the ``repr`` of what the generator gave, `constraint` the
    violated constraint in words. Not a ``RunFailure``: the replication ends in error.

    ``args`` holds the four fields, so the copy SimPy makes when it re-raises a failed process,
    ``type(exc)(*exc.args)``, keeps them."""

    def __init__(self, generator: str, order: int | None, output: str, constraint: str) -> None:
        super().__init__(generator, order, output, constraint)
        self.generator = generator
        self.order = order
        self.output = output
        self.constraint = constraint

    def __str__(self) -> str:
        which = "an output that is not an order" if self.order is None else f"order {self.order}"
        return f"demand generator {self.generator!r}, {which}: {self.constraint}; it gave {self.output}"


def _time(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def issue_problem(order: Order, previous: Order | None) -> str | None:
    """The violated constraint of D-02 on the issue time, or None: a finite issue, ``issue_1 > 0``, and each issue
    strictly later than the previous one (D-10). The plant checks it before it waits for the issue."""
    if not _time(order.issue):
        return f"the times are finite numbers (issue {order.issue!r})"
    if previous is None:
        if not order.issue > 0:
            return f"issue_1 > 0 (the first issue is {order.issue!r})"
    elif not order.issue > previous.issue:
        return f"each issue is later than the previous one ({order.issue!r} after {previous.issue!r})"
    return None


def check_order(order: Order, *, previous: Order | None, skus: Collection[str], k: float, Q: int | None) -> str | None:
    """The first constraint of D-01 and D-02 that `order` violates, in words, or None.

    `previous` is the order issued before it, None for the first; `skus` the known SKU ids; `k` the production lead;
    `Q` the size every order must have, for a generator that declares one (the built-in generator), else None. In
    order: the issue (:func:`issue_problem`); the sequence numbers 1, 2, ...; finite times; the composition a tuple of
    ``(SKU, quantity)`` pairs; SKUs known and distinct; quantities positive integers; ``1 <= q <= 33``; ``q = Q``;
    ``appointment - issue >= k``; ``actual_arrival >= issue``; ``deadline >= appointment``."""
    problem = issue_problem(order, previous)
    if problem is not None:
        return problem
    expected = 1 if previous is None else previous.sequence + 1
    sequence = order.sequence
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence != expected:
        return f"the sequence numbers are 1, 2, 3, ... (expected {expected}, got {order.sequence!r})"
    for name in ("appointment", "deviation", "deadline"):
        if not _time(getattr(order, name)):
            return f"the times are finite numbers ({name} {getattr(order, name)!r})"
    composition = order.composition
    if not isinstance(composition, tuple) or not all(
        isinstance(pair, tuple) and len(pair) == 2 for pair in composition
    ):
        return f"the composition is a tuple of (SKU, quantity) pairs (got {composition!r})"
    seen: set[object] = set()
    for sku, quantity in composition:
        if sku not in skus:
            return f"SKUs are known ({sku!r} is not a SKU of the configuration)"
        if sku in seen:
            return f"SKUs are distinct ({sku!r} appears twice)"
        seen.add(sku)
        if not (isinstance(quantity, int) and not isinstance(quantity, bool) and quantity > 0):
            return f"quantities are positive integers ({quantity!r} of {sku!r})"
    q = order.quantity
    if not 1 <= q <= TRUCK_CAPACITY:
        return f"1 <= q <= {TRUCK_CAPACITY} (q is {q})"
    if Q is not None and q != Q:
        return f"q = Q, the size the generator declares (q is {q}, Q is {Q})"
    if not order.appointment - order.issue >= k:
        return f"appointment - issue >= k ({order.appointment!r} - {order.issue!r} < {k!r})"
    if not order.actual_arrival >= order.issue:
        return f"actual_arrival >= issue ({order.actual_arrival!r} < {order.issue!r})"
    if not order.deadline >= order.appointment:
        return f"deadline >= appointment ({order.deadline!r} < {order.appointment!r})"
    return None
