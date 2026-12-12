"""W100: the plant coordinator's recorded state, the yard and the open orders (design W100, companion T-01, T-03, T-07,
A-11 to A-13, A-30).

One dock with two areas and three orders of SR-01's times (``test_controller``, ``ReleaseFirstFree``): order 2's truck
arrives at 1401 and waits in the yard until order 1's truck, arriving at 2100, has left; order 3's truck arrives at
2600, after its deadline (2402), so order 3 is completed late. The state is read at chosen instants and checked against
values written here, against ``PlantCoordinator.yard()``, ``orders()`` and the orders' own fields, and against a full
trace's ``state_at`` at the same cursor. ``FullReplay`` compares the replay of the deltas with the live state of every
entity after every event.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import simpy

from simulatte.entities import KINDS
from simulatte.events import DomainEvent
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import PalletMoved
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.plant import (
    Order,
    OrderCompleted,
    OrderLoaded,
    OrderReleased,
    OrderStaged,
    Plant,
    PlantCoordinator,
    ShippingOrder,
)
from simulatte.intralogistics.plant.coordinator import STAGES
from simulatte.trace import Trace, TraceRecorder
from tests.intralogistics.plant.support import (
    Assigning,
    PlantInvariants,
    checked_run,
    plant_with,
    sr01_config,
    timed_order,
)
from tests.intralogistics.traffic_support import FullReplay

SEED = 9950200
STEPS = 200_000
PROBES = (1000.0, 1500.0, 2120.0, 2500.0, 2650.0, 3000.0)
"""The instants read: orders open and none arrived; order 2's truck in the yard; order 1's truck at the dock and order
2's in the yard; order 3 open past its deadline; order 3's truck at the dock; every order completed."""


def _plant() -> Plant:
    config = sr01_config().replace("run.seed", SEED)
    rows = [
        timed_order(1, 600.0, (("S1", 1),), arrival=2100.0),
        timed_order(2, 601.0, (("S1", 1),), arrival=1401.0),
        timed_order(3, 602.0, (("S1", 2),), arrival=2600.0),
    ]
    return plant_with(config, rows)


def _stage(plant: Plant, order: ShippingOrder) -> str:
    """The state an open order's record must show, from the order's own fields."""
    if order.truck is not None:
        return "at_dock"
    if order.actual_arrival is not None:
        return "in_yard"
    if order.area is not None:
        return "assigned"
    return "released" if order.release <= plant.env.now else "issued"


def _expected(plant: Plant) -> dict[str, Any]:
    """The coordinator's state as the plant's own reads give it (W100)."""
    coordinator = plant.coordinator
    records: dict[str, Any] = {}
    for order in plant.orders():
        if order.completed:
            continue
        area, truck = order.area, order.truck
        records[order.id] = {
            "appointment": order.appointment,
            "deadline": order.deadline,
            "release": order.release,
            "state": _stage(plant, order),
            "quantity": order.quantity,
            "staged": sum(order.dropped(position) for position in order.expected),
            "loaded": 0 if truck is None else sum(position.pallet is not None for position in truck.positions),
            "area": None if area is None else area.id,
            "dock": None if order.dock is None else order.dock.id,
            "area_freed": area is not None and coordinator.order_of(area) is not order,
            "truck_arrival": order.actual_arrival,
            "truck": None if truck is None else truck.id,
        }
    completed = [order for order in plant.orders() if order.completed]
    return {
        "yard": [{"order": order.id, "arrival": order.actual_arrival} for order in coordinator.yard()],
        "orders": records,
        "completed": len(completed),
        "completed_late": sum((order.loading_end or 0.0) > order.deadline for order in completed),
    }


def _plain(value: Any) -> Any:
    """A wire value as plain lists and dicts."""
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if hasattr(value, "items"):
        return {key: _plain(item) for key, item in value.items()}
    return value


def test_w100_the_yard_and_the_open_orders_at_chosen_instants(tmp_path: Path) -> None:
    plant = _plant()
    env = plant.env
    path = tmp_path / "yard.simtrace"
    TraceRecorder(env, path)
    replay = FullReplay(env, from_snapshot=True)
    invariants = PlantInvariants(plant)
    last: list[DomainEvent] = []
    env.bus.subscribe(lambda event: last.append(event) if isinstance(event, DomainEvent) else None, "*")
    seen: dict[float, tuple[tuple[float, int], dict[str, Any]]] = {}

    def probe() -> Iterator[simpy.Event]:
        for until in PROBES:
            yield env.timeout(until - env.now)
            state = env.entities.snapshot()["coordinator"]
            assert _plain({name: state[name] for name in _expected(plant)}) == _expected(plant), until
            seen[until] = ((last[-1].t, last[-1].seq), dict(state))

    env.process(probe())
    checked_run(plant, steps=STEPS, until=3600.0)()
    env.close()
    assert env.failure is None and invariants.checked > 0 and replay.events
    first, second, third = plant.orders()
    assert (first.loading_end, second.entered_at) == (pytest.approx(2141.5), pytest.approx(2141.5))
    assert third.loading_end is not None and third.loading_end > third.deadline

    shown = {until: _plain(state) for until, (_, state) in seen.items()}
    assert {until: [(item["order"], item["arrival"]) for item in state["yard"]] for until, state in shown.items()} == {
        1000.0: [],
        1500.0: [("order-2", 1401.0)],
        2120.0: [("order-2", 1401.0)],
        2500.0: [],
        2650.0: [],
        3000.0: [],
    }
    states = {
        until: {order: record["state"] for order, record in state["orders"].items()} for until, state in shown.items()
    }
    assert states == {
        1000.0: {"order-1": "assigned", "order-2": "assigned", "order-3": "released"},
        1500.0: {"order-1": "assigned", "order-2": "in_yard", "order-3": "released"},
        2120.0: {"order-1": "at_dock", "order-2": "in_yard", "order-3": "assigned"},
        2500.0: {"order-3": "assigned"},
        2650.0: {"order-3": "at_dock"},
        3000.0: {},
    }
    assert {until: (state["completed"], state["completed_late"]) for until, state in shown.items()} == {
        1000.0: (0, 0),
        1500.0: (0, 0),
        2120.0: (0, 0),
        2500.0: (2, 0),
        2650.0: (2, 0),
        3000.0: (3, 1),
    }
    # order 3 is open past its deadline at 2500 and nothing marks it: a reader compares the deadline with the time
    assert shown[2500.0]["orders"]["order-3"]["deadline"] == 2402.0 and shown[2500.0]["requests"] == []
    assert shown[2120.0]["orders"]["order-1"] == {
        "appointment": 1800.0,
        "deadline": 2400.0,
        "release": 600.0,
        "state": "at_dock",
        "quantity": 1,
        "staged": 1,
        "loaded": 0,
        "area": "area-0.0",
        "dock": "dock-D0",
        "area_freed": True,  # its one pallet is picked up from its area and not yet dropped off in its truck
        "truck_arrival": 2100.0,
        "truck": "truck-order-1",
    }

    # Trace.state_at at the cursor of the last event before each probe equals the live state then
    trace = Trace.open(path)
    assert trace.verify() is True
    for until, (cursor, state) in seen.items():
        assert trace.state_at(cursor)["coordinator"] == state, until


def test_w100_staged_and_loaded_follow_the_drop_offs() -> None:
    """``order.staged`` and ``order.loaded`` come just after the ``pallet.moved`` of their drop-off, at its instant,
    one for each pallet of each order."""
    plant = _plant()
    env = plant.env
    events: list[DomainEvent] = []
    env.bus.subscribe(events.append, "*")
    checked_run(plant, steps=STEPS, until=3600.0)()
    assert env.failure is None
    for index, event in enumerate(events):
        if isinstance(event, (OrderStaged, OrderLoaded)):
            moved = events[index - 1]
            assert moved.t == event.t
            assert isinstance(moved, PalletMoved) and (moved.pallet, moved.target) == (event.pallet, event.position)
    staged = [event.order for event in events if isinstance(event, OrderStaged)]
    loaded = [event.order for event in events if isinstance(event, OrderLoaded)]
    assert staged == loaded == ["order-1", "order-2", "order-3", "order-3"]


def test_w100_an_order_completed_before_its_release_keeps_no_record() -> None:
    """An order assigned at its issue (600), served from the rack's stock and whose truck arrives at 700 is completed
    before its release (2000, appointment 3200 less ``k``): its record left ``orders`` at ``order.completed``, and its
    ``order.released`` changes no state."""
    config = sr01_config().replace("run.seed", SEED)
    order = Order(
        sequence=1, issue=600.0, composition=(("S1", 1),), appointment=3200.0, deviation=-2500.0, deadline=3800.0
    )
    plant: Plant
    area = Assigning(lambda: plant, [("order-1", 0)], lambda view: len(view.orders()) == 1)
    plant = plant_with(config, [order], area_assignment=area)
    create_pallet(plant.racks[0].slot(1, 2, "right", 0), plant.coordinator.skus["S1"])
    env = plant.env
    replay = FullReplay(env, from_snapshot=True)
    invariants = PlantInvariants(plant)
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert env.failure is None and invariants.checked > 0
    completed, released = replay.of(OrderCompleted), replay.of(OrderReleased)
    assert [e.t for e in released] == [2000.0] and completed[0].t < 2000.0
    assert released[0].deltas.ops == ()
    state = env.entities.snapshot()["coordinator"]
    assert (state["orders"], state["completed"], state["completed_late"]) == ({}, 1, 0)


def test_w100_the_plant_coordinator_is_a_kind_of_its_own() -> None:
    """The plant's coordinator is the kind ``plant_coordinator``; the generic kind keeps ``requests`` alone, so a model
    without a plant records what it recorded before W100."""
    assert PlantCoordinator.kind == "plant_coordinator" and Coordinator.kind == "coordinator"
    assert list(KINDS["coordinator"]) == ["requests", "label"]
    assert list(KINDS["plant_coordinator"]) == [
        "requests",
        "yard",
        "orders",
        "completed",
        "completed_late",
        "label",
    ]
    assert STAGES == ("issued", "released", "assigned", "in_yard", "at_dock")
