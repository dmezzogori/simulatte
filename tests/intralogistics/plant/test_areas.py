"""Area assignment and the staging columns: what an assignment gives an order and what it refuses, the positions an
order's pallets are dropped at, and how the columns of an area open.

The orders are assigned by the test policy ``ReleaseFirstFree`` (`policies.py`) or by a scripted area slot; B missions
are given through the fleets' commands, which run the plant's rules.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from enum import StrEnum
from typing import Any

import pytest
import simpy

from simulatte.failures import RunFailure
from simulatte.intralogistics.control import Wait
from simulatte.intralogistics.events import DecisionApplied
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import PositionState, create_pallet
from simulatte.intralogistics.plant import (
    MISSIONS_AB_TRIGGERS,
    AssignArea,
    ColumnOpened,
    OrderAssigned,
    Plant,
    PlantTrigger,
    PlantView,
    ShippingOrder,
    build_plant,
    plant_environment,
)
from simulatte.intralogistics.plant.config import PlantConfig
from tests.intralogistics.plant.policies import ReleaseFirstFree, test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    IdleSlot,
    PlantInvariants,
    checked_run,
    fixed_demand,
    orders_of,
    sr01_config,
)

STEPS = 100_000
SEED = 9950100
"""The first seed of this module's runs (test_missions_b holds 9950120 on)."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


def plant_of(config: PlantConfig, orders: Any = (), **slots: Any) -> Plant:
    env = plant_environment(config)
    return build_plant(env, config, controller=test_controller(config, **slots), demand=fixed_demand(list(orders)))


class Scripted:
    """A barrier slot that listens to `listens`, records each ask (time and raised pairs) and answers the next of
    `answers` (each a function of the view), then None."""

    def __init__(self, listens: frozenset[StrEnum], *answers: Callable[[PlantView], Any]) -> None:
        self.listens = listens
        self.answers = list(answers)
        self.asked: list[tuple[float, tuple[tuple[StrEnum, object | None], ...]]] = []

    def decide(self, view: PlantView) -> Any:
        self.asked.append((view.now, view.raised()))
        return self.answers.pop(0)(view) if self.answers else None


def order_by_id(plant: Plant, order_id: str) -> ShippingOrder:
    return next(order for order in plant.orders() if order.id == order_id)


# --- Area assignment -----------------------------------------------------------------------------------------------


def test_an_assignment_gives_the_area_its_dock_and_a_sequence() -> None:
    """Orders 1 and 2 are issued at 600 and 601; at 601 an area slot assigns order 2 to ``area-0.0``
    and then order 1 to ``area-0.1``: the sequence numbers follow the application order, not the orders' (2 gets 1),
    each order gets its area, the area's dock and the instant, and the dock's queue holds both in that order. An
    assignment reserves no position and no pallet and needs no vehicle; ``AREA_ASSIGNED`` and ``COLUMN_OPENED`` are
    raised with the order as subject; the assigned orders are no longer eligible and the areas no longer free."""
    config = sr01_config().replace("run.seed", SEED)
    plant: Plant

    def assign(order_id: str, area: int) -> Callable[[PlantView], AssignArea]:
        return lambda view: AssignArea(order_by_id(plant, order_id), plant.areas[area])

    class AtSecondIssue:
        listens = frozenset({PlantTrigger.ORDER_ISSUED})

        def __init__(self) -> None:
            self.answers = [assign("order-2", 0), assign("order-1", 1)]

        def decide(self, view: PlantView) -> AssignArea | None:
            if len(view.orders()) < 2 or not self.answers:
                return None
            return self.answers.pop(0)(view)

    spy = Scripted(MISSIONS_AB_TRIGGERS)
    rows = ((600.0, (("S1", 2),)), (601.0, (("S1", 1),)))
    plant = plant_of(config, orders_of(config, *rows), area_assignment=AtSecondIssue(), missions_ab=spy)
    stock = create_pallet(plant.racks[0].positions[0], plant.coordinator.skus["S1"])
    invariants = PlantInvariants(plant)
    assigned: list[OrderAssigned] = []
    plant.env.bus.subscribe(assigned.append, (OrderAssigned,))
    checked_run(plant, steps=STEPS, until=602.0)()
    assert plant.env.failure is None and invariants.checked > 0

    first, second = order_by_id(plant, "order-1"), order_by_id(plant, "order-2")
    dock = plant.docks[0]
    assert [(e.t, e.order, e.area, e.dock, e.sequence) for e in assigned] == [
        (approx(601.0), "order-2", "area-0.0", "dock-D0", 1),
        (approx(601.0), "order-1", "area-0.1", "dock-D0", 2),
    ]
    assert (second.area, second.dock, second.assignment, second.assigned_at) == (
        plant.areas[0],
        dock,
        1,
        approx(601.0),
    )
    assert (first.area, first.dock, first.assignment) == (plant.areas[1], dock, 2)
    assert plant.coordinator.dock_queue(dock) == (second, first)
    assert plant.coordinator.dock_of(plant.areas[1]) is dock
    view = plant.coordinator.view
    assert view.eligible() == () and view.free_areas() == ()
    assert view.areas() == plant.areas and (view.order_of(plant.areas[0]), view.order_of(plant.areas[1])) == (
        second,
        first,
    )
    # an assignment reserves nothing, commits no pallet and moves no vehicle
    assert all(p.state is PositionState.FREE for area in plant.areas for p in area.positions)
    assert stock.holder is plant.racks[0].positions[0] and plant.racks[0].positions[0].exit_reserved_by is None
    assert view.commitment(stock) is None
    assert all(not agv.queue and agv.mission is None for fleet in plant.fleets.values() for agv in fleet.vehicles)
    raised = {pair for t, pairs in spy.asked if t == approx(601.0) for pair in pairs}
    for order in (first, second):
        assert (PlantTrigger.AREA_ASSIGNED, order) in raised and (PlantTrigger.COLUMN_OPENED, order) in raised


def test_eligible_orders_and_the_release_wait() -> None:
    """An order is eligible from its issue to its assignment, and ``ReleaseFirstFree`` (as ``AssignAtRelease``) assigns
    it at its release, ``appointment - k``: with ``k`` 600 s order 1 (issued 600, due 1800) is releasable at 1200.
    ``ReleaseFirstFree`` answers ``Wait(until=1200)`` at the issue and assigns the order at 1200 to the first free area
    by (dock, area); the order is eligible until then, not after. Order 2 gets the second area at 1800; order 3,
    releasable at 2400 while both areas hold an order, gets none and stays eligible (no free area: None). Asked before
    any release, the policy waits; with no order it answers None."""
    config = sr01_config().with_overrides({"production.k": 600, "run.seed": SEED + 1})
    plant = plant_of(config, orders_of(config, *SR01_ROWS[:3]), missions_ab=IdleSlot())
    env = plant.env
    invariants = PlantInvariants(plant)
    applied: list[DecisionApplied] = []
    env.bus.subscribe(applied.append, (DecisionApplied,))
    seen: list[tuple[float, list[str]]] = []

    def probe() -> Iterator[simpy.Event]:
        for until in (900.0, 1250.0):
            yield env.timeout(until - env.now)
            seen.append((until, [order.id for order in plant.coordinator.view.eligible()]))

    env.process(probe())
    checked_run(plant, steps=STEPS, until=2500.0)()
    assert env.failure is None and invariants.checked > 0
    assert seen == [(900.0, ["order-1"]), (1250.0, ["order-2"])]
    areas = [(e.t, e.subjects) for e in applied if e.slot == "area_assignment"]
    assert areas == [
        (approx(1200.0), ("order-1", "area-0.0")),
        (approx(1800.0), ("order-2", "area-0.1")),
    ]
    third = order_by_id(plant, "order-3")  # released at 2400: no area is free, it stays eligible
    assert third.assignment is None and plant.coordinator.view.free_areas() == ()

    wait = ReleaseFirstFree()
    fresh = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=IdleSlot(), area_assignment=IdleSlot())
    checked_run(fresh, steps=STEPS, until=700.0)()
    answer = wait.decide(fresh.coordinator.view)
    assert isinstance(answer, Wait) and answer.until == approx(1200.0)
    no_orders = plant_of(config, missions_ab=IdleSlot())
    assert wait.decide(no_orders.coordinator.view) is None


@pytest.mark.parametrize(
    ("case", "rule", "rule_id"),
    [
        ("twice", "order_assigned_once", "A-11"),
        ("held", "area_not_free", "A-01"),
        ("unknown_order", "unknown_order", "A-11"),
        ("unknown_area", "unknown_area", "A-01"),
        ("no_order", "unknown_order", "A-11"),
        ("no_area", "unknown_area", "A-01"),
    ],
)
def test_area_assignment_refusals(case: str, rule: str, rule_id: str) -> None:
    """An area assignment of an order assigned before (to the other, free area) fails
    ``order_assigned_once``; one to an area that holds an order fails ``area_not_free``; an order or an area that is
    not the plant's, None included (an ill-typed answer), fails ``unknown_order`` or ``unknown_area``. Each fails the
    run with slot ``area_assignment``, the rule's id, the order and the area in the inputs (their ids, None
    for an answer without one), and changes nothing."""
    config = sr01_config().replace("run.seed", SEED + 2)
    other = plant_of(config)
    stranger = ShippingOrder(
        id="order-9",
        sequence=9,
        issue=0.0,
        appointment=1.0,
        deadline=2.0,
        release=0.0,
        composition=(),
        quantity=1,
    )
    plant: Plant

    def second(view: PlantView) -> AssignArea:
        first, later = view.orders()[0], view.orders()[-1]
        return {
            "twice": AssignArea(first, plant.areas[1]),
            "held": AssignArea(later, plant.areas[0]),
            "unknown_order": AssignArea(stranger, plant.areas[1]),
            "unknown_area": AssignArea(later, other.areas[1]),
            "no_order": AssignArea(None, plant.areas[1]),  # type: ignore[arg-type]
            "no_area": AssignArea(later, None),  # type: ignore[arg-type]
        }[case]

    def first(view: PlantView) -> AssignArea:
        return AssignArea(view.orders()[0], plant.areas[0])

    class Both:
        listens = frozenset({PlantTrigger.ORDER_ISSUED})

        def __init__(self) -> None:
            self.answers = [first, second]

        def decide(self, view: PlantView) -> AssignArea | None:
            if len(view.orders()) < 2 or not self.answers:
                return None
            return self.answers.pop(0)(view)

    rows = ((600.0, (("S1", 1),)), (601.0, (("S1", 1),)))
    plant = plant_of(config, orders_of(config, *rows), area_assignment=Both(), missions_ab=IdleSlot())
    assigned: list[OrderAssigned] = []
    plant.env.bus.subscribe(assigned.append, (OrderAssigned,))
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule, diagnosis.time) == (
        "invalid_decision",
        "area_assignment",
        rule,
        approx(601.0),
    )
    inputs = dict(diagnosis.inputs or {})
    assert inputs["rule_id"] == rule_id and "order" in inputs and "area" in inputs
    if case == "no_order":
        assert (inputs["order"], inputs["area"]) == (None, "area-0.1")
        assert diagnosis.decision == "AssignArea(order=None, area='area-0.1')"
    if case == "no_area":
        assert (inputs["order"], inputs["area"]) == ("order-2", None)
    order_1, order_2 = plant.orders()
    assert [(e.order, e.area, e.sequence) for e in assigned] == [("order-1", "area-0.0", 1)]
    assert (order_1.area, order_1.assignment, order_2.assignment) == (plant.areas[0], 1, None)
    assert plant.coordinator.order_of(plant.areas[1]) is None
    assert plant.coordinator.dock_queue(plant.docks[0]) == (order_1,)


def test_a_staging_area_of_the_plant_forwards_its_drop_offs() -> None:
    """The coordinator refuses a staging area that does not forward its drop-offs; a ``ShippingArea`` with no listener
    forwards nothing."""
    from simulatte.environment import Environment
    from simulatte.intralogistics.plant import builder as builder_module
    from simulatte.intralogistics.plant.holders import ShippingArea
    from simulatte.intralogistics.staging import StagingArea

    config = sr01_config().replace("run.seed", SEED + 3)
    plant = plant_of(config)
    assert all(isinstance(area, ShippingArea) and type(area).kind == "staging_area" for area in plant.areas)
    env = Environment(seed=SEED + 3)
    node = env.layout.node
    alone = ShippingArea(env=env, name="area-alone", rows=[[node("X")]], access=[(node("I"), node("O"))])
    pallet = create_pallet(plant.racks[0].positions[0], plant.coordinator.skus["S1"])
    alone.dropped_off(alone.positions[0], pallet)  # no listener: nothing happens

    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(builder_module, "ShippingArea", StagingArea)
        with pytest.raises(TypeError, match="ShippingArea"):
            plant_of(config)
    finally:
        monkeypatch.undo()


# --- The staging columns -------------------------------------------------------------------------------------------


def test_expected_positions_of_an_order_of_four() -> None:
    """The expected positions of an order of 4 are (3, 11), (2, 11), (1, 11), (3, 10) as (row, column) numbered from 1
    (``area.position(row - 1, column - 1)``): the last column first, and in a column the farthest row first; before its
    assignment it has none, no open column and no drop position."""
    config = sr01_config().replace("run.seed", SEED + 4)
    plant = plant_of(config, orders_of(config, (600.0, (("S1", 4),))), area_assignment=IdleSlot())
    checked_run(plant, steps=STEPS, until=610.0)()
    (order,) = plant.orders()
    view = plant.coordinator.view
    assert (order.expected, order.open_column, view.drop_position(order)) == ((), None, None)
    with pytest.raises(ValueError, match="no area"):
        order.column(plant.areas[0].positions[0])
    area = plant.areas[0]
    order._assign(area, plant.docks[0], 1, 610.0)  # the coordinator's, here only to read the sequence
    assert order.expected == (area.position(2, 10), area.position(1, 10), area.position(0, 10), area.position(2, 9))
    assert [order.column(position) for position in order.expected] == [11, 11, 11, 10]
    assert order.open_column == 11 and view.drop_position(order) is area.position(2, 10)
    (sku, _), *_ = order.composition
    assert (order.requested(sku), order.committed(sku), order.residual(sku)) == (4, 0, 4)


def test_drop_position_follows_the_sequence_and_opens_columns_by_history() -> None:
    """In the small reference plant, with an order of four S1, four pallets in stock and B missions through
    ``fleet.assign``:
    ``drop_position`` gives (3, 11), then skips the reserved positions so that three B missions, one current and two
    queued, coexist in column 11; with all three reserved it is None (column 10 is not open). Revoking the queued
    mission to (2, 11) gives (2, 11) back (no skipping), and a new queued mission takes it. Column 10 opens only at the
    third drop-off of column 11, by history: while the third pallet is on its way, and while its position is reserved,
    it stays closed; ``column.opened`` (10) and ``COLUMN_OPENED`` come at that drop-off's end, and ``drop_position`` is
    then (3, 10). A position whose pallet was picked up again stays used for the order."""
    config = sr01_config().replace("run.seed", SEED + 5)
    spy = Scripted(frozenset({PlantTrigger.COLUMN_OPENED, PlantTrigger.PALLET_STAGED}))
    plant = plant_of(config, orders_of(config, (600.0, (("S1", 4),))), missions_ab=IdleSlot(), missions_c=spy)
    env = plant.env
    rack, area = plant.racks[0], plant.areas[0]
    s1 = plant.coordinator.skus["S1"]
    stock = [create_pallet(rack.slot(0, place, "right", 1), s1) for place in range(3)]
    stock.append(create_pallet(rack.slot(1, 0, "right", 1), s1))
    invariants = PlantInvariants(plant)
    opened: list[ColumnOpened] = []
    env.bus.subscribe(opened.append, (ColumnOpened,))
    fleet = plant.fleets["B"]
    b = fleet.vehicles[0]
    view = plant.coordinator.view
    seen: list[tuple[str, Any]] = []
    missions: list[Mission] = []

    def drop(order: ShippingOrder) -> str | None:
        position = view.drop_position(order)
        return None if position is None else position.id

    def script() -> Iterator[simpy.Event]:
        while not plant.orders() or plant.orders()[0].area is None:
            yield env.timeout(1.0)
        (order,) = plant.orders()
        first = fleet.assign(stock[0], view.drop_position(order), b)
        seen.append(("after first", drop(order)))
        queued = fleet.assign(stock[1], view.drop_position(order), b, after=first)
        seen.append(("after second", drop(order)))
        third = fleet.assign(stock[2], view.drop_position(order), b, after=queued)
        seen.append(("all reserved", drop(order)))
        fleet.revoke(queued)
        seen.append(("revoked", drop(order)))
        again = fleet.assign(stock[1], view.drop_position(order), b, after=third)
        missions.extend((first, third, again))
        while again.state.value != "loaded_travel":  # the third drop-off of column 11 is on its way
            yield env.timeout(0.5)
        seen.append(("on the way", (order.open_column, drop(order))))

    env.process(script())
    checked_run(plant, steps=STEPS, until=900.0)()
    assert env.failure is None and invariants.checked > 0
    p = {name: area.position(row, column).id for name, (row, column) in {"3.11": (2, 10), "2.11": (1, 10)}.items()}
    assert seen == [
        ("after first", p["2.11"]),
        ("after second", area.position(0, 10).id),
        ("all reserved", None),
        ("revoked", p["2.11"]),
        ("on the way", (11, None)),
    ]
    first, third, again = missions
    assert [m.destination.id for m in missions] == [p["3.11"], area.position(0, 10).id, p["2.11"]]
    assert [(e.t, e.order, e.area, e.column) for e in opened] == [
        (approx(again.dropped_off_at), "order-1", area.id, 10)
    ]
    (order,) = plant.orders()
    assert order.open_column == 10 and view.drop_position(order) is area.position(2, 9)
    staged = {
        subject.id: t for t, raised in spy.asked for trigger, subject in raised if trigger is PlantTrigger.PALLET_STAGED
    }
    assert staged == {m.pallet.id: approx(m.dropped_off_at) for m in missions}
    column_opened = {t for t, raised in spy.asked for trigger, _ in raised if trigger is PlantTrigger.COLUMN_OPENED}
    assert sorted(column_opened) == [approx(600.0), approx(again.dropped_off_at)]  # column 11 at the assignment
    assert all(order.dropped(m.destination) and not order.used(m.destination) for m in missions)
    assert not order.dropped(area.position(2, 9))


def test_a_used_position_stays_unavailable_to_its_order() -> None:
    """A position whose drop-off for the order happened and whose pallet has left it again is used: it is not
    offered again, also while it is free, and the open column moves on by the history. A new order of the area starts
    with no history (the area's memory is reset)."""
    config = sr01_config().replace("run.seed", SEED + 6)
    plant = plant_of(config, area_assignment=IdleSlot())
    area, dock = plant.areas[0], plant.docks[0]
    s1 = plant.coordinator.skus["S1"]
    order = ShippingOrder(
        id="order-1",
        sequence=1,
        issue=0.0,
        appointment=1.0,
        deadline=2.0,
        release=0.0,
        composition=((s1, 4),),
        quantity=4,
    )
    order._assign(area, dock, 1, 0.0)
    elsewhere = create_pallet(plant.racks[0].positions[0], s1)  # dropped at (3, 11), since taken away
    order._drop(area.position(2, 10), elsewhere)
    view = plant.coordinator.view
    assert order.used(area.position(2, 10)) and area.position(2, 10).state is PositionState.FREE
    assert view.drop_position(order) is area.position(1, 10)
    staying = create_pallet(area.position(1, 10), s1)
    order._drop(area.position(1, 10), staying)
    assert order.dropped(area.position(1, 10)) and not order.used(area.position(1, 10))
    order._drop(area.position(0, 10), create_pallet(area.position(0, 10), s1))
    assert order.open_column == 10 and view.drop_position(order) is area.position(2, 9)
    later = ShippingOrder(
        id="order-2",
        sequence=2,
        issue=0.0,
        appointment=1.0,
        deadline=2.0,
        release=0.0,
        composition=((s1, 4),),
        quantity=4,
    )
    later._assign(area, dock, 2, 0.0)
    assert later.open_column == 11 and not later.dropped(area.position(2, 10))
    assert view.drop_position(later) is area.position(2, 10)
