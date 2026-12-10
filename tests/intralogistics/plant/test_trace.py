"""The demand trace (companion §5.8, D-70 to D-72, R-02, R-04; design §6.5; plan 3c Task 45): its canonical bytes and
hash, its recording as orders are issued, its file under ``env.artifacts_dir``, and its replay.

SR-01's trace, the five orders of its fixed demand (§16.1), is pinned in ``fixtures/sr01_demand_trace.jsonl``. The
trace of a drawn demand is not pinned: its exponential draws go through the platform's maths library (design §9, W53).
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import random
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from simulatte.intralogistics.plant import (
    TRACE_FILE,
    TRACE_SCHEMA,
    TRACE_VERSION,
    DemandError,
    DemandTrace,
    Order,
    OrderIssued,
    Plant,
    build_plant,
    check_order,
    plant_environment,
)
from simulatte.intralogistics.plant.config import Dist, PlantConfig
from simulatte.intralogistics.plant.control import AREA_ASSIGNMENT_TRIGGERS, PlantTrigger
from simulatte.intralogistics.control import Trigger, _listening
from simulatte.intralogistics.events import MissionConfirmed
from simulatte.rng import derive_seed
from tests.intralogistics.plant.policies import OldestPallet, ReleaseFirstFree, test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    DrawnDemand,
    PlantInvariants,
    approx,
    checked_run,
    fixed_demand,
    orders_of,
    recorded,
    sr01_config,
)

if TYPE_CHECKING:
    from enum import StrEnum

    from simulatte.intralogistics.control import Wait
    from simulatte.intralogistics.pallet import Pallet
    from simulatte.intralogistics.plant import AssignArea, PlantView, ShippingOrder
    from simulatte.intralogistics.sku import SKU

SEED = 9950500
"""The first seed of this module's runs, to 9950509 (test_aisles holds 9950400)."""

STEPS = 100_000
"""The cap of SimPy steps of a run here: SR-01 takes about 4,300, the drawn demand of :data:`SEED` + 5 about 6,000."""

FIXTURE = Path(__file__).parent / "fixtures" / "sr01_demand_trace.jsonl"
ROOT = Path(__file__).resolve().parents[3]

SR01 = sr01_config()


def sr01_orders() -> list[Order]:
    """§16.1: SR-01's six fixed orders; the sixth, at 3600 s, is at the end of the run and is not issued."""
    return orders_of(SR01, *SR01_ROWS)


@dataclass
class Run:
    """One run: the plant, its ``order.issued`` events and its ``mission.confirmed`` events."""

    plant: Plant
    issued: list[OrderIssued]
    confirmed: list[MissionConfirmed]

    def orders(self) -> list[tuple[Any, ...]]:
        """Every field of each ``order.issued``, with its instant."""
        return [(e.t, e.order, e.sequence, e.issue, e.composition, e.appointment, e.deadline) for e in self.issued]

    def missions(self) -> list[tuple[Any, ...]]:
        """Each confirmed mission's instant, vehicle, pallet, origin and destination: the run's trajectory."""
        return [(e.t, e.agv, e.pallet, e.origin, e.destination) for e in self.confirmed]


def run(config: PlantConfig, demand: Any, *, artifacts: Path | None = None, debug: bool = False, **slots: Any) -> Run:
    """The plant of `config` with ``test_controller`` (`slots` replacing its slots) and `demand`, run to its horizon
    with ``PlantInvariants`` after every event, bounded by :data:`STEPS`."""
    env = plant_environment(config, artifacts_dir=artifacts, debug=debug)
    plant = build_plant(env, config, controller=test_controller(config, **slots), demand=demand)
    found = Run(plant, recorded(plant, OrderIssued), recorded(plant, MissionConfirmed))
    PlantInvariants(plant)
    assert checked_run(plant, steps=STEPS)() < STEPS
    assert env.now == plant.horizon and env.failure is None
    return found


# --- the format -----------------------------------------------------------------------------------------------------


def test_the_bytes_of_a_trace() -> None:
    """D-70: the header, then one line per order: keys sorted, separators ``,`` and ``:``, times as floats in their
    shortest ``repr`` (an ``int`` time as its float, ``-0.0`` as ``0.0``), counts as integers, the composition in the
    order's order, the profile or null; UTF-8, every line ended by ``\\n``."""
    orders = (
        Order(
            sequence=1, issue=600, composition=(("S2", 2), ("S1", 4)), appointment=1800, deviation=-0.0, deadline=2400
        ),
        Order(
            sequence=2,
            issue=0.1 + 0.2,
            composition=(("S1", 6),),
            appointment=1e22,
            deviation=-12.5,
            deadline=1e22,
            profile=3,
        ),
    )
    trace = DemandTrace(("S1", "S2"), orders)
    assert trace.to_bytes() == (
        b'{"schema":"simulatte.demand-trace","skus":["S1","S2"],"version":1}\n'
        b'{"appointment":1800.0,"composition":[["S2",2],["S1",4]],"deadline":2400.0,"deviation":0.0,"issue":600.0,'
        b'"profile":null,"sequence":1}\n'
        b'{"appointment":1e+22,"composition":[["S1",6]],"deadline":1e+22,"deviation":-12.5,'
        b'"issue":0.30000000000000004,"profile":3,"sequence":2}\n'
    )
    assert (TRACE_SCHEMA, TRACE_VERSION, TRACE_FILE) == ("simulatte.demand-trace", 1, "demand-trace.jsonl")
    assert trace.sha256 == "sha256:" + hashlib.sha256(trace.to_bytes()).hexdigest()
    # the orders are held canonical: equal orders, whatever their types, are identical records with equal bytes
    first = trace.orders[0]
    assert (first.issue, first.deviation, type(first.appointment)) == (600.0, 0.0, float)
    assert str(first.deviation) == "0.0"
    assert DemandTrace(["S1", "S2"], list(orders)) == trace  # type: ignore[arg-type]
    assert (
        DemandTrace(("S1", "S2"), ()).to_bytes()
        == b'{"schema":"simulatte.demand-trace","skus":["S1","S2"],"version":1}\n'
    )
    assert (
        DemandTrace(("é",), ()).to_bytes() == '{"schema":"simulatte.demand-trace","skus":["é"],"version":1}\n'.encode()
    )


@pytest.mark.parametrize(
    ("skus", "orders", "message"),
    [
        (("S1", "S1"), (), "distinct strings"),
        (("S1", 2), (), "distinct strings"),
        (("S1",), ("order",), "an order is an Order"),
        (("S1",), (dataclasses.replace(sr01_orders()[1], sequence=2),), "expected 1, got 2"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], sequence=True),), "the sequence is an integer"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], issue=float("nan")),), "issue is a finite number"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], deadline="1"),), "deadline is a finite number"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], composition=[("S1", 2.0)]),), "the composition holds"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], composition="S1"),), "the composition holds"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], profile=1.0),), "the profile is None or a non-negative"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], profile=-1),), "the profile is None or a non-negative"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], issue=10**400),), "issue is a finite number"),
        ("S1", (), "not the string 'S1'"),
        (("\ud800",), (), "distinct strings that UTF-8 can encode"),
        (("S1",), (dataclasses.replace(sr01_orders()[0], composition=(("\ud800", 6),)),), "UTF-8 can encode"),
    ],
)
def test_a_trace_holds_numbered_orders_of_canonical_types(skus: Any, orders: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        DemandTrace(skus, orders)


def test_check_order_refuses_a_profile_that_is_not_an_index() -> None:
    """D-01: the profile is the index of the profile an order was drawn from, when there is one; another value is a
    demand error at the issue rather than a trace that cannot be written (D-70)."""
    order = sr01_orders()[0]

    def checked(**changes: Any) -> str | None:
        return check_order(dataclasses.replace(order, **changes), previous=None, skus=("S1", "S2"), k=1200.0, Q=6)

    assert checked(profile=0) is None and checked(profile=2) is None
    assert checked(profile="p1") == "the profile is None or a non-negative integer index (got 'p1')"
    assert checked(profile=-1) == "the profile is None or a non-negative integer index (got -1)"


@pytest.mark.parametrize("name", ["issue", "appointment"])
def test_an_int_time_too_large_for_a_float_is_a_problem_not_an_overflow(name: str) -> None:
    """D-02: an ``int`` time that no float holds is not a finite number; ``check_order`` names it (a ``DemandError``
    at the issue) rather than raising ``OverflowError``."""
    order = dataclasses.replace(sr01_orders()[0], **{name: 10**400})
    problem = check_order(order, previous=None, skus=("S1", "S2"), k=1200.0, Q=6)
    assert problem is not None and problem.startswith("the times are finite numbers")


def test_to_bytes_and_from_bytes_round_trip(tmp_path: Path) -> None:
    """``from_bytes`` reads back what ``to_bytes`` writes, and ``write`` and ``read`` what they write: SR-01's trace,
    an empty one, and one of awkward floats, a profile and a SKU id outside ASCII."""
    sr01 = DemandTrace(("S1", "S2"), tuple(sr01_orders()))
    odd = DemandTrace(
        ("S1", "ß"),
        (
            Order(1, 1e-7, (("ß", 1),), 0.1 + 0.7, 2.5e-300, 1e300, profile=0),
            Order(2, 1 / 3, (("S1", 33),), 2 / 3, -1 / 3, 123456789.123456789, profile=None),
        ),
    )
    for trace in (sr01, DemandTrace(("S1", "S2"), ()), odd):
        data = trace.to_bytes()
        assert DemandTrace.from_bytes(data) == trace
        assert DemandTrace.from_bytes(data).to_bytes() == data
        path = tmp_path / "trace.jsonl"
        trace.write(path)
        assert path.read_bytes() == data
        assert DemandTrace.read(path) == trace and DemandTrace.read(str(path)).sha256 == trace.sha256


def test_until_keeps_the_orders_issued_before_the_horizon() -> None:
    """D-70: the orders whose issue is before the horizon; one at the horizon is not issued."""
    trace = DemandTrace(("S1", "S2"), tuple(sr01_orders()))
    assert [order.issue for order in trace.until(3600.0).orders] == [600.0, 1200.0, 1800.0, 2400.0, 3000.0]
    assert [order.issue for order in trace.until(1800.0).orders] == [600.0, 1200.0]
    assert trace.until(600.0).orders == () and trace.until(600.0).skus == ("S1", "S2")
    assert trace.until(1e9) == trace and trace.until(float("inf")) == trace
    for horizon in (float("nan"), "3600", None, True):
        with pytest.raises(ValueError, match="the horizon is a number"):
            trace.until(horizon)  # type: ignore[arg-type]


# --- Review Focus 2: a non-canonical file -------------------------------------------------------------------------

LINE_1 = b'{"schema":"simulatte.demand-trace","skus":["S1","S2"],"version":1}'
LINE_2 = (
    b'{"appointment":1800.0,"composition":[["S1",4],["S2",2]],"deadline":2400.0,"deviation":0.0,"issue":600.0,'
    b'"profile":null,"sequence":1}'
)
LINE_3 = (
    b'{"appointment":2400.0,"composition":[["S1",4],["S2",2]],"deadline":3000.0,"deviation":0.0,"issue":1200.0,'
    b'"profile":null,"sequence":2}'
)
CANONICAL = LINE_1 + b"\n" + LINE_2 + b"\n" + LINE_3 + b"\n"


def _edit(line: bytes, old: bytes, new: bytes) -> bytes:
    assert line.count(old) == 1
    return line.replace(old, new)


@pytest.mark.parametrize(
    ("data", "line"),
    [
        # whitespace
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":', b'"issue": ') + b"\n" + LINE_3 + b"\n", 2),
        (LINE_1 + b" \n" + LINE_2 + b"\n" + LINE_3 + b"\n", 1),
        (LINE_1 + b"\n" + LINE_2 + b"\n" + LINE_3 + b"\r\n", 3),
        (LINE_1 + b"\n" + LINE_2 + b"\n" + LINE_3 + b"\n\n", 4),
        (LINE_1 + b"\n" + LINE_2 + b"\n" + LINE_3, 3),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":', b'"issue": ') + b"\n" + LINE_3, 2),
        (LINE_1 + b"\n" + LINE_2 + b"\n" + _edit(LINE_3, b'"issue":', b'"issue": '), 3),
        (LINE_1, 1),
        (b"\xef\xbb\xbf" + CANONICAL, 1),
        # keys reordered, missing, extra or repeated
        (LINE_1 + b"\n" + _edit(LINE_2, b'"profile":null,"sequence":1', b'"sequence":1,"profile":null') + b"\n", 2),
        (_edit(LINE_1, b'"skus":["S1","S2"],"version":1', b'"version":1,"skus":["S1","S2"]') + b"\n", 1),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"profile":null,', b"") + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"profile":null,', b'"profile":null,"seed":1,') + b"\n", 2),
        (
            LINE_1
            + b"\n"
            + LINE_2
            + b"\n"
            + _edit(LINE_3, b'"issue":1200.0,', b'"issue":1200.0,"issue":1200.0,')
            + b"\n",
            3,
        ),
        # a value changed or spelt otherwise
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":600.0', b'"issue":600') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":600.0', b'"issue":6e2') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":600.0', b'"issue":600.00') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"deviation":0.0', b'"deviation":-0.0') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":600.0', b'"issue":NaN') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":600.0', b'"issue":1' + b"0" * 400) + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":600.0', b'"issue":1e400') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"profile":null', b'"profile":-1') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'["S1",4]', b'["\\ud800",4]') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"issue":600.0', b'"issue":"600.0"') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'["S1",4]', b'["S1",4.0]') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'["S1",4]', b'["S1",4,1]') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'[["S1",4],["S2",2]]', b'{"S1":4}') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"profile":null', b'"profile":false') + b"\n", 2),
        (LINE_1 + b"\n" + _edit(LINE_2, b'"sequence":1', b'"sequence":true') + b"\n", 2),
        (LINE_1 + b"\n" + LINE_3 + b"\n", 2),  # the sequence 2 on the first order's line
        (LINE_1 + b"\n" + LINE_2 + b"\n" + LINE_2 + b"\n", 3),
        (LINE_1 + b"\n" + b"[1, 2]" + b"\n", 2),
        (LINE_1 + b"\n" + b"{oops" + b"\n", 2),
        # the header
        (_edit(LINE_1, b'"version":1', b'"version":2') + b"\n", 1),
        (_edit(LINE_1, b'"version":1', b'"version":1.0') + b"\n", 1),
        (_edit(LINE_1, b'"version":1', b'"version":true') + b"\n", 1),
        (_edit(LINE_1, b"simulatte.demand-trace", b"simulatte.trace") + b"\n", 1),
        (_edit(LINE_1, b'["S1","S2"]', b'["S1","S1"]') + b"\n", 1),
        (_edit(LINE_1, b'["S1","S2"]', b'["S1",2]') + b"\n", 1),
        (_edit(LINE_1, b'["S1","S2"]', b'"S1"') + b"\n", 1),
        (_edit(LINE_1, b'"S1"', b'"\\u0053\\u0031"') + b"\n", 1),
        (_edit(LINE_1, b'"S1"', b'"\\ud800"') + b"\n", 1),
        (LINE_2 + b"\n", 1),
        (b"", 0),
        (b"\xff\n", 0),
    ],
)
def test_a_non_canonical_trace_is_refused(data: bytes, line: int) -> None:
    """Review Focus 2: a file edited by hand, its whitespace changed, its keys reordered or a value spelt or changed
    otherwise, is refused with a ``ValueError`` that names its first non-canonical line (0: the file as a whole, empty
    or not UTF-8; a last line not ended by ``\\n`` is named after the lines before it), so that a file read is the
    file of its trace and its hash the trace's."""
    assert DemandTrace.from_bytes(CANONICAL).to_bytes() == CANONICAL
    with pytest.raises(ValueError, match="DemandTrace: ") as error:
        DemandTrace.from_bytes(data)
    named = re.match(r"DemandTrace: line (\d+) ", str(error.value))
    assert (named and int(named[1])) == (line or None)


def test_a_value_changed_canonically_is_another_trace() -> None:
    """A value changed to another canonical value is read, and the file's hash is still the trace's hash."""
    data = LINE_1 + b"\n" + _edit(LINE_2, b'"issue":600.0', b'"issue":599.5') + b"\n"
    trace = DemandTrace.from_bytes(data)
    assert trace.orders[0].issue == 599.5 and trace.to_bytes() == data
    assert trace.sha256 == "sha256:" + hashlib.sha256(data).hexdigest()


# --- recording ------------------------------------------------------------------------------------------------------


def test_sr01_trace_is_pinned_and_written_as_orders_are_issued(tmp_path: Path) -> None:
    """D-70: SR-01's run records its five issued orders, not the sixth at 3600 s; with ``artifacts_dir`` set (the
    directory made by the plant) the file holds the header from activation, a line per order from its issue, and
    equals ``to_bytes()`` at the end. Its bytes are pinned."""
    artifacts = tmp_path / "out" / "run"
    config = SR01
    env = plant_environment(config, artifacts_dir=artifacts)
    plant = build_plant(env, config, controller=test_controller(config), demand=fixed_demand(sr01_orders()))
    path = artifacts / TRACE_FILE
    assert not artifacts.exists() and plant.demand_trace == DemandTrace(("S1", "S2"), ())
    seen: list[tuple[float, int, int]] = []

    def issued(event: OrderIssued) -> None:  # the line is on disk when the order's event is emitted
        seen.append((event.t, event.sequence, path.read_bytes().count(b"\n")))

    env.bus.subscribe(issued, (OrderIssued,))
    env.activate()
    assert path.read_bytes() == LINE_1 + b"\n"
    PlantInvariants(plant)
    assert checked_run(plant, steps=STEPS)() < STEPS
    assert seen == [(approx(600.0 * n), n, n + 1) for n in range(1, 6)]
    trace = plant.demand_trace
    assert trace == DemandTrace(("S1", "S2"), tuple(sr01_orders()[:5]))
    assert path.read_bytes() == trace.to_bytes() == FIXTURE.read_bytes()
    assert trace.sha256 == "sha256:" + hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    assert FIXTURE.read_bytes().startswith(CANONICAL)


@pytest.mark.timeout(180)  # measured: 0.8 s with its two fresh processes, each bounded by 25 s
def test_sr01_trace_bytes_are_equal_in_two_processes() -> None:
    """The global constraint: a trace's bytes are a function of its orders alone. SR-01 run in two fresh processes
    with different ``PYTHONHASHSEED`` writes the pinned bytes in both."""
    code = (
        "import sys\n"
        "from simulatte.intralogistics.plant import build_plant, plant_environment\n"
        "from tests.intralogistics.plant.policies import test_controller\n"
        "from tests.intralogistics.plant.support import SR01_ROWS, checked_run, fixed_demand, orders_of, sr01_config\n"
        "config = sr01_config()\n"
        "plant = build_plant(plant_environment(config), config, controller=test_controller(config),\n"
        "                    demand=fixed_demand(orders_of(config, *SR01_ROWS)))\n"
        f"checked_run(plant, steps={STEPS})()\n"
        "sys.stdout.write(plant.demand_trace.to_bytes().hex())\n"
    )
    found = []
    for seed in ("1", "4242"):
        done = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            timeout=25,
            check=True,
        )
        found.append(bytes.fromhex(done.stdout))
    assert found[0] == found[1] == FIXTURE.read_bytes()


def test_a_run_stopped_by_a_demand_error_leaves_the_orders_it_issued(tmp_path: Path) -> None:
    """D-70, R-07: a run stopped by a ``DemandError`` on its fourth order leaves in its file the three orders it
    issued, the file written as they were issued."""
    orders = sr01_orders()[:4]
    orders[3] = dataclasses.replace(orders[3], appointment=orders[3].issue + 1.0)  # appointment - issue < k
    config = SR01
    env = plant_environment(config, artifacts_dir=tmp_path)
    plant = build_plant(env, config, controller=test_controller(config), demand=fixed_demand(orders))
    with pytest.raises(DemandError) as error:
        checked_run(plant, steps=STEPS)()
    assert (error.value.generator, error.value.order) == ("fixed", 4)
    expected = DemandTrace(("S1", "S2"), tuple(orders[:3]))
    assert plant.demand_trace == expected
    assert (tmp_path / TRACE_FILE).read_bytes() == expected.to_bytes()


# --- replay ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("skus", [("S2", "S1"), ("S1",), ("S1", "S2", "S3")])
def test_a_trace_whose_skus_differ_is_refused_before_building(skus: tuple[str, ...]) -> None:
    """D-71: a trace's SKUs are the configuration's in master order, else ``ValueError`` and nothing is built."""
    env = plant_environment(SR01)
    trace = DemandTrace(skus, ())
    with pytest.raises(ValueError, match=r"the demand trace's SKUs .* are not the configuration's in master order"):
        build_plant(env, SR01, controller=test_controller(SR01), demand=trace)
    assert not env.entities._live and not env.entities._names and env._layout is None


def test_a_shorter_horizon_cuts_the_trace(tmp_path: Path) -> None:
    """Review Focus 1: SR-01's trace replayed with a horizon of 2400 s, an order's issue: the orders at or after it
    are neither issued nor written, and the run's trace equals ``trace.until(2400)`` byte for byte, with its hash."""
    trace = DemandTrace.read(FIXTURE)
    config = SR01.replace("run.observation_duration", 2400)
    found = run(config, trace, artifacts=tmp_path)
    plant = found.plant
    cut = trace.until(2400.0)
    assert [order.issue for order in cut.orders] == [600.0, 1200.0, 1800.0]
    assert [event.order for event in found.issued] == ["order-1", "order-2", "order-3"]
    assert plant.demand_trace == cut and plant.demand_trace.sha256 == cut.sha256 != trace.sha256
    assert (tmp_path / TRACE_FILE).read_bytes() == plant.demand_trace.to_bytes() == cut.to_bytes()


def test_a_replay_of_a_generator_run_has_its_digest_and_kpis() -> None:
    """D-71, R-04: SR-01 with the drawn demand of :data:`SEED` + 6, the digest enabled and the KPIs attached, and the
    same configuration given that run's trace: the replay calls no generator and has the run's digest, which is not
    None, and its KPIs."""
    config = SR01.replace("demand.order_interarrival_time", Dist.exponential(600)).replace("run.seed", SEED + 6)

    def digested(demand: Any) -> tuple[Plant, Any]:
        env = plant_environment(config)
        env.enable_digest()
        plant = build_plant(env, config, controller=test_controller(config), demand=demand)
        collectors = plant.attach_kpis()
        PlantInvariants(plant)
        assert checked_run(plant, steps=STEPS)() < STEPS
        assert env.now == plant.horizon and env.failure is None
        return plant, collectors.plant.scalars()

    drawn = DrawnDemand()
    first, kpis = digested(drawn)
    trace = first.demand_trace
    again, again_kpis = digested(trace)
    assert drawn.calls == 1 and len(trace.orders) > 1 and again.demand_trace.sha256 == trace.sha256
    digest = first.env.fingerprint().digest
    assert digest is not None and again.env.fingerprint().digest == digest
    assert again_kpis == kpis and kpis["coordinator/a_missions"] > 0


def test_a_replayed_order_that_breaks_d02_stops_the_run() -> None:
    """D-71, D-02: the trace's orders pass the same checks; the generator a demand error names is the trace."""
    orders = sr01_orders()[:2]
    orders[1] = dataclasses.replace(orders[1], composition=(("S1", 0),))  # a quantity that is not positive
    trace = DemandTrace(("S1", "S2"), tuple(orders))
    env = plant_environment(SR01)
    plant = build_plant(env, SR01, controller=test_controller(SR01), demand=trace)
    with pytest.raises(DemandError) as error:
        checked_run(plant, steps=STEPS)()
    assert (error.value.generator, error.value.order) == ("demand-trace " + trace.sha256, 2)
    assert plant.demand_trace == trace.until(1200.0)


# --- AC-14 ----------------------------------------------------------------------------------------------------------


class RandomPallet:
    """Retrieval: the available pallets of the SKU in an order drawn from its own stream ``policy.retrieval``."""

    def attach(self, rng: random.Random) -> None:
        self.rng = rng

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]:
        stock = list(view.stock(sku))
        self.rng.shuffle(stock)
        return tuple(stock)


class NewestPallet(OldestPallet):
    """Retrieval: :class:`OldestPallet`'s order reversed, the last pallet to enter first."""

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> tuple[Pallet, ...]:
        return tuple(reversed(super().choose(view, order, sku)))


class Probing:
    """The area slot :class:`ReleaseFirstFree`, asked when it would be, that also listens to every trigger and, at
    every round, records each order's ``actual_arrival`` as the view shows it and whether it has a ``deviation``
    (D-72)."""

    def __init__(self) -> None:
        self.inner = ReleaseFirstFree()
        self.listens: frozenset[StrEnum] = frozenset(PlantTrigger) | frozenset(Trigger)
        assert AREA_ASSIGNMENT_TRIGGERS <= self.listens
        self.seen: list[tuple[float, str, float | None]] = []
        self.deviations = 0

    def decide(self, view: PlantView) -> AssignArea | Wait | None:
        for order in view.orders():
            self.seen.append((view.now, order.id, order.actual_arrival))
            self.deviations += hasattr(order, "deviation")
        if _listening(self.inner, "area_assignment", view.raised()):
            return self.inner.decide(view)
        return None


def demand_streams(plant: Plant) -> dict[str, Any]:
    """The state of every ``demand.*`` stream of the plant's environment (R-02)."""
    return {name: stream.getstate() for name, stream in plant.env._streams.items() if name.startswith("demand.")}


def test_ac14_compared_runs_face_identical_demand() -> None:
    """AC-14 (R-04, D-71, D-72, R-02): SR-01 with an exponential interarrival of mean 600 s, a lead time uniform on
    [1200, 1500] s, an arrival deviation uniform on [-300, 300] s and a drawn demand, one seed, in debug mode. Run 1
    retrieves with ``OldestPallet``, run 2 at random from ``policy.retrieval``: the same trace hash and the same
    ``order.issued`` events, and no ``demand.*`` stream drawn otherwise (their states equal, each drawn). Run 3 is
    given run 1's trace and a third retrieval, ``NewestPallet``: the same hash and events, and no generator called (the
    counting factory of runs 1 and 2 was called once in each, and run 3 makes no ``demand.*`` stream). The
    trajectories differ. In each run a probing slot finds, at every round, no order's ``actual_arrival`` before its
    truck arrives, and no ``deviation`` on an order; it may read the demand's laws from ``view.config`` (W76), which
    is not counted. Trucks come early and late, so the probe tells the actual arrival from the appointment."""
    config = (
        SR01.replace("demand.order_interarrival_time", Dist.exponential(600))
        .replace("demand.order_lead_time", Dist.uniform(1200, 1500))
        .replace("demand.arrival_deviation", Dist.uniform(-300, 300))
        .replace("run.seed", SEED + 5)
    )
    first, second = DrawnDemand(), DrawnDemand()
    probes = [Probing(), Probing(), Probing()]
    one = run(config, first, debug=True, area_assignment=probes[0])
    two = run(config, second, debug=True, area_assignment=probes[1], retrieval=RandomPallet())
    trace = one.plant.demand_trace
    three = run(config, trace, debug=True, area_assignment=probes[2], retrieval=NewestPallet())

    assert len(trace.orders) == 7 and len({order.composition for order in trace.orders}) > 1
    assert first.calls == second.calls == 1
    assert {found.plant.demand_trace.sha256 for found in (one, two, three)} == {trace.sha256}
    assert one.orders() == two.orders() == three.orders() and len(one.orders()) == 7
    # R-02: changing a policy changes no demand draw; the replay draws none and makes no demand stream
    streams = demand_streams(one.plant)
    assert set(streams) == {"demand.interarrival", "demand.lead_time", "demand.deviation", "demand.composition"}
    seed = one.plant.env.seed
    assert all(state != random.Random(derive_seed(seed, name)).getstate() for name, state in streams.items())
    assert demand_streams(two.plant) == streams and demand_streams(three.plant) == {}
    assert "policy.retrieval" in two.plant.env._streams and "policy.retrieval" not in one.plant.env._streams
    # the retrieval policies change the trajectories
    assert one.missions() != two.missions() and one.missions() != three.missions()

    arrivals = {order.id: order.actual_arrival for order in trace.orders}
    appointments = {order.id: order.appointment for order in trace.orders}
    assert {order.deviation > 0 for order in trace.orders} == {True, False}
    for probe in probes:
        assert probe.deviations == 0
        assert {arrival is None for _, _, arrival in probe.seen} == {True, False}
        for now, order, arrival in probe.seen:
            assert arrival == (None if now < arrivals[order] else arrivals[order])
        # the view shows an early truck before its appointment and none yet for a late truck after its appointment
        assert any(arrival is not None and now < appointments[order] for now, order, arrival in probe.seen)
        assert any(arrival is None and now >= appointments[order] for now, order, arrival in probe.seen)
