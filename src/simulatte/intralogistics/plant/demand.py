"""The demand of a plant: the order record, the generator contract, the checks of each order and the demand trace
(companion §5.1, D-01 to D-03, §5.8, D-70, D-71, R-07; design §6.5).

A :data:`DemandFactory` is called once per run with a :class:`DemandContext` and returns a :class:`DemandGenerator`,
which the plant asks for its first order at the start and for the next one each time it issues an order. The plant
checks every order with :func:`check_order` and stops the run with a :class:`DemandError`, never a ``RunFailure``,
at the first violation (R-07). The orders a run issued form its :class:`DemandTrace` (D-70), a canonical file whose
SHA-256 is its identity, which another run can be given in place of a factory (D-71).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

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
    "DemandTrace",
    "Order",
    "TRACE_FILE",
    "TRACE_SCHEMA",
    "TRACE_VERSION",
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
    """Whether `value` is a finite ``int`` or ``float``: an ``int`` too large for a float is not."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _profile(value: object) -> bool:
    """Whether `value` is a profile index: None or a non-negative integer (D-01, D-70)."""
    return value is None or (isinstance(value, int) and not isinstance(value, bool) and value >= 0)


def _utf8(text: object) -> bool:
    """Whether `text` is a string that UTF-8 can encode (no lone surrogate)."""
    if not isinstance(text, str):
        return False
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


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
    ``(SKU, quantity)`` pairs; SKUs known and distinct; quantities positive integers; the profile None or a
    non-negative integer index (D-01, D-70); ``1 <= q <= 33``; ``q = Q``; ``appointment >= issue + k``;
    ``actual_arrival >= issue``; ``deadline >= appointment``.

    The two time constraints are tested in the form in which a generator computes the time, since a float sum is
    monotone in each operand: ``issue + k`` is at most ``fl(issue + L)`` for every lead time ``L >= k``, and
    ``issue - deviation`` is at most ``fl(issue + L)`` for every deviation ``>= -L``. The difference
    ``appointment - issue`` and the sum ``appointment + deviation`` can fall short of ``k`` and of ``issue``, by at most
    half a unit in the last place of the appointment, for an order that D-11's own formula yields (W79)."""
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
    if not _profile(order.profile):
        return f"the profile is None or a non-negative integer index (got {order.profile!r})"
    q = order.quantity
    if not 1 <= q <= TRUCK_CAPACITY:
        return f"1 <= q <= {TRUCK_CAPACITY} (q is {q})"
    if Q is not None and q != Q:
        return f"q = Q, the size the generator declares (q is {q}, Q is {Q})"
    if not order.appointment >= order.issue + k:
        return f"appointment >= issue + k ({order.appointment!r} < {order.issue!r} + {k!r} = {order.issue + k!r})"
    if not order.appointment >= order.issue - order.deviation:
        return (
            f"actual_arrival >= issue (appointment {order.appointment!r} < issue {order.issue!r} - deviation "
            f"{order.deviation!r} = {order.issue - order.deviation!r})"
        )
    if not order.deadline >= order.appointment:
        return f"deadline >= appointment ({order.deadline!r} < {order.appointment!r})"
    return None


# ---------------------------------------------------------------------------------------------------------------------
# The demand trace (D-70, D-71)


TRACE_SCHEMA = "simulatte.demand-trace"
"""The ``schema`` of a demand trace's header line."""
TRACE_VERSION = 1
"""The ``version`` of a demand trace's header line."""
TRACE_FILE = "demand-trace.jsonl"
"""The name of the trace a plant writes under ``env.artifacts_dir`` (D-70)."""

_HEADER_KEYS = ("schema", "skus", "version")
_ORDER_KEYS = ("appointment", "composition", "deadline", "deviation", "issue", "profile", "sequence")


def _line(record: dict[str, Any]) -> bytes:
    """One canonical line: keys sorted, separators ``,`` and ``:``, no other whitespace, UTF-8, ended by ``\\n``."""
    text = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return (text + "\n").encode("utf-8")


def trace_header(skus: tuple[str, ...]) -> bytes:
    """The header line of a trace of `skus` (D-70)."""
    return _line({"schema": TRACE_SCHEMA, "skus": list(skus), "version": TRACE_VERSION})


def trace_line(order: Order) -> bytes:
    """The line of `order`, canonical (:func:`canonical_order` first, so equal orders give equal bytes) (D-70)."""
    order = canonical_order(order)
    return _line(
        {
            "appointment": order.appointment,
            "composition": [[sku, quantity] for sku, quantity in order.composition],
            "deadline": order.deadline,
            "deviation": order.deviation,
            "issue": order.issue,
            "profile": order.profile,
            "sequence": order.sequence,
        }
    )


def _real(value: object, name: str) -> float:
    if not _time(value):
        raise ValueError(f"DemandTrace: {name} is a finite number, got {value!r}")
    # a float, so that 600 and 600.0 give the same bytes; + 0.0 makes -0.0 the 0.0 it equals
    return float(value) + 0.0  # ty: ignore[invalid-argument-type]


def canonical_order(order: Order) -> Order:
    """`order` with every time a float (``-0.0`` as ``0.0``), every count an ``int`` and its composition a tuple of
    ``(str, int)`` pairs in its order (D-01): equal orders become identical records, whose lines are equal. A value of
    another type is a ``ValueError``. The order's constraints (D-02) are not checked here: the plant checks them at each
    issue."""
    if not isinstance(order, Order):
        raise ValueError(f"DemandTrace: an order is an Order, got {order!r}")
    if not _count(order.sequence):
        raise ValueError(f"DemandTrace: the sequence is an integer, got {order.sequence!r}")
    composition = order.composition
    if not isinstance(composition, (tuple, list)) or not all(
        isinstance(pair, (tuple, list)) and len(pair) == 2 and _utf8(pair[0]) and _count(pair[1])
        for pair in composition
    ):
        raise ValueError(
            "DemandTrace: the composition holds (SKU, integer quantity) pairs, each SKU a string that UTF-8 can "
            f"encode, got {composition!r}"
        )
    if not _profile(order.profile):
        raise ValueError(f"DemandTrace: the profile is None or a non-negative integer, got {order.profile!r}")
    return Order(
        sequence=int(order.sequence),
        issue=_real(order.issue, "issue"),
        composition=tuple((str(sku), int(quantity)) for sku, quantity in composition),
        appointment=_real(order.appointment, "appointment"),
        deviation=_real(order.deviation, "deviation"),
        deadline=_real(order.deadline, "deadline"),
        profile=None if order.profile is None else int(order.profile),
    )


@dataclass(frozen=True)
class DemandTrace:
    """The orders of a run, by sequence, with the master order of the configuration's SKUs (D-70, design §6.5).

    Its file (:meth:`to_bytes`) is canonical: UTF-8, lines ended by ``\\n``, no other whitespace. Line 1 is the header
    ``{"schema":"simulatte.demand-trace","skus":[...],"version":1}``; each following line is one order, with the keys
    ``appointment``, ``composition`` (``[[SKU, quantity], ...]`` in the order's order, D-01), ``deadline``,
    ``deviation``, ``issue``, ``profile`` (null when there is none) and ``sequence``, sorted, separators ``,`` and
    ``:``, times as JSON numbers in the shortest ``repr`` of the float that round-trips, counts as integers. Nothing
    else is written: no generator, seed or policy, so that a run given a trace (D-71) writes the trace it was given.
    The bytes are a function of the orders alone, the same on every interpreter and under every ``PYTHONHASHSEED``, and
    :attr:`sha256`, their SHA-256, is the trace's identity.

    The orders are made canonical when the trace is made (:func:`canonical_order`); their sequence numbers must be 1,
    2, ... without gaps and the SKUs a sequence (not a string) of distinct strings that UTF-8 can encode
    (``ValueError``). Whether the orders satisfy D-02 is checked by
    the plant that issues them."""

    skus: tuple[str, ...]
    orders: tuple[Order, ...]

    def __post_init__(self) -> None:
        if isinstance(self.skus, str):
            raise ValueError(f"DemandTrace: the SKUs are a sequence of SKU ids, not the string {self.skus!r}")
        skus = tuple(self.skus)
        if not all(_utf8(sku) for sku in skus) or len(set(skus)) != len(skus):
            raise ValueError(f"DemandTrace: the SKUs are distinct strings that UTF-8 can encode, got {skus!r}")
        orders = tuple(canonical_order(order) for order in self.orders)
        for expected, order in enumerate(orders, start=1):
            if order.sequence != expected:
                raise ValueError(
                    f"DemandTrace: the orders are numbered 1, 2, ... without gaps (expected {expected}, got "
                    f"{order.sequence})"
                )
        object.__setattr__(self, "skus", skus)
        object.__setattr__(self, "orders", orders)

    @property
    def sha256(self) -> str:
        """``"sha256:"`` and the hexadecimal SHA-256 of :meth:`to_bytes` (D-70)."""
        return "sha256:" + hashlib.sha256(self.to_bytes()).hexdigest()

    def to_bytes(self) -> bytes:
        """The trace's canonical file: the header line, then one line per order."""
        return trace_header(self.skus) + b"".join(trace_line(order) for order in self.orders)

    @classmethod
    def from_bytes(cls, data: bytes) -> DemandTrace:
        """The trace whose canonical file is `data`. A byte that is not canonical (whitespace, the order of keys, a
        number's spelling, a missing or extra key or line ending, a sequence out of order) is a ``ValueError`` naming
        the first line it is on, so that a file read is always the file of its trace and its hash the trace's. A file
        that is empty or not UTF-8 is refused as a whole; a last line not ended by ``\\n`` is named once the lines
        before it and its own content have been read."""
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError(f"DemandTrace: the file is not UTF-8 ({error})") from None
        if not text:
            raise ValueError("DemandTrace: the file is empty")
        ended = text.endswith("\n")
        lines = (text[:-1] if ended else text).split("\n")
        unended = None if ended else len(lines)  # the number of the last line, when it is not ended by a newline
        header = _parsed(lines[0], 1)
        skus = header.get("skus")
        if (
            sorted(header) != list(_HEADER_KEYS)
            or header["schema"] != TRACE_SCHEMA
            or type(header["version"]) is not int
            or header["version"] != TRACE_VERSION
            or not isinstance(skus, list)
            or not all(_utf8(sku) for sku in skus)
            or len(set(skus)) != len(skus)
        ):
            raise ValueError(
                f"DemandTrace: line 1 is not the header of a {TRACE_SCHEMA} version {TRACE_VERSION} trace with "
                f"distinct SKUs: {lines[0]!r}"
            )
        if trace_header(tuple(skus)) != _encoded(lines[0]):
            raise ValueError(f"DemandTrace: line 1 is not canonical: {lines[0]!r}")
        _ended(1, unended)
        orders: list[Order] = []
        for number, line in enumerate(lines[1:], start=2):
            record = _parsed(line, number)
            if sorted(record) != list(_ORDER_KEYS):
                keys = ", ".join(_ORDER_KEYS)
                raise ValueError(f"DemandTrace: line {number} does not hold the keys {keys}: {line!r}")
            composition = record["composition"]
            if isinstance(composition, list):
                composition = tuple(tuple(pair) if isinstance(pair, list) else pair for pair in composition)
            try:
                order = canonical_order(
                    Order(
                        sequence=record["sequence"],
                        issue=record["issue"],
                        composition=composition,
                        appointment=record["appointment"],
                        deviation=record["deviation"],
                        deadline=record["deadline"],
                        profile=record["profile"],
                    )
                )
            except ValueError as error:
                raise ValueError(f"DemandTrace: line {number} is not an order ({error}): {line!r}") from None
            if order.sequence != number - 1:
                raise ValueError(f"DemandTrace: line {number} holds order {order.sequence}, not {number - 1}: {line!r}")
            if trace_line(order) != _encoded(line):
                raise ValueError(f"DemandTrace: line {number} is not canonical: {line!r}")
            _ended(number, unended)
            orders.append(order)
        return cls(tuple(skus), tuple(orders))

    @classmethod
    def read(cls, path: str | Path) -> DemandTrace:
        """The trace in the file `path` (:meth:`from_bytes`)."""
        return cls.from_bytes(Path(path).read_bytes())

    def write(self, path: str | Path) -> None:
        """Write the trace's canonical file to `path`, replacing it."""
        Path(path).write_bytes(self.to_bytes())

    def until(self, horizon: float) -> DemandTrace:
        """The trace of the orders issued before `horizon`: those before the first whose issue is at or after it, as a
        run to `horizon` given this trace issues them (D-70). A horizon that is not a number, or is NaN, is a
        ``ValueError``."""
        if isinstance(horizon, bool) or not isinstance(horizon, (int, float)) or horizon != horizon:
            raise ValueError(f"DemandTrace.until: the horizon is a number, got {horizon!r}")
        kept: list[Order] = []
        for order in self.orders:
            if not order.issue < horizon:
                break
            kept.append(order)
        return DemandTrace(self.skus, tuple(kept))


def _encoded(line: str) -> bytes:
    return (line + "\n").encode("utf-8")


def _ended(number: int, unended: int | None) -> None:
    """A ``ValueError`` when line `number` is the last line and is not ended by ``\\n``."""
    if number == unended:
        raise ValueError(f"DemandTrace: line {number} is not ended by \\n")


def _parsed(line: str, number: int) -> dict[str, Any]:
    """The JSON object of line `number`, or a ``ValueError`` naming the line."""
    try:
        record = json.loads(line)
    except ValueError as error:
        raise ValueError(f"DemandTrace: line {number} is not JSON ({error}): {line!r}") from None
    if not isinstance(record, dict):
        raise ValueError(f"DemandTrace: line {number} is not a JSON object: {line!r}")
    return record
