"""The yard, dock admission and truck departure (companion T-01 to T-04, T-07, A-11, A-13, A-30, A-33; plan 3b Task 43;
acceptance AC-01, AC-02, AC-38, AC-43; Review Focus 4).

The orders are assigned by the test policy ``ReleaseFirstFree`` or by a scripted area slot; missions are decided by the
test policies (`policies.py`) or given through the fleets' commands, which run the plant's rules.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import simpy

from simulatte.entities import EntityCreated
from simulatte.events import Deltas, DomainEvent
from simulatte.failures import RunFailure
from simulatte.intralogistics.control import InvalidDecision, Wait
from simulatte.intralogistics.dock import Dock, Truck
from simulatte.intralogistics.fleet import MissionRules
from simulatte.intralogistics.events import MissionConfirmed, PositionReserved, TruckArrived, TruckDeparted
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    AssignArea,
    ColumnDone,
    ColumnOpened,
    OrderAssigned,
    OrderCompleted,
    Plant,
    PlantTrigger,
    PlantView,
    TruckAdmitted,
    TruckYardArrived,
    build_plant,
    plant_environment,
)
from simulatte.intralogistics.plant.events import AreaFreed
from tests.intralogistics.plant.policies import AssignmentNearest
from tests.intralogistics.plant.support import (
    Assigning,
    IdleSlot,
    PlantInvariants,
    checked_run,
    fixed_composer,
    fixed_demand,
    idle_controller,
    order_by_id,
    plant_with,
    recorded,
    sr01_config,
    timed_order,
)

STEPS = 200_000
SEED = 9950200
"""The first seed of this module's runs (test_missions_c holds 9950220 on)."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


# --- AC-01, T-02, T-03 ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("case", ["two rounds", "one round, order 1 first", "one round, order 2 first"])
def test_ac01_a_later_truck_never_overtakes(case: str) -> None:
    """AC-01, T-02, T-03: one dock, two areas; order 1 (issued 600, truck at 2100) and order 2 (issued 601, truck at
    1401). Assigned in two rounds (``ReleaseFirstFree``, order 1 first), order 2's truck waits in the yard from 1401
    while the dock is free: only the first entry of the dock's queue whose truck has not entered is considered, and
    order 1's is absent. Order 1's truck enters at its arrival, 2100, and order 2's at order 1's departure. Assigned in
    one round, the application order decides the queue: order 1 first gives the same; order 2 first lets order 2's
    truck enter at its arrival, 1401, and order 1's at 2100, after order 2 left."""
    config = sr01_config().replace("run.seed", SEED)
    rows = [timed_order(1, 600.0, (("S1", 1),), arrival=2100.0), timed_order(2, 601.0, (("S1", 1),), arrival=1401.0)]
    plant: Plant
    slots: dict[str, Any] = {}
    if case != "two rounds":
        pairs = [("order-1", 0), ("order-2", 1)] if case.endswith("order 1 first") else [("order-2", 0), ("order-1", 1)]
        slots["area_assignment"] = Assigning(lambda: plant, pairs, lambda view: len(view.orders()) == 2)
    plant = plant_with(config, rows, **slots)
    env, dock = plant.env, plant.docks[0]
    invariants = PlantInvariants(plant)
    admitted: list[TruckAdmitted] = recorded(plant, TruckAdmitted)
    yard: list[TruckYardArrived] = recorded(plant, TruckYardArrived)
    view = plant.coordinator.view
    seen: list[tuple[float, Any, list[str], list[str]]] = []

    def probe() -> Iterator[simpy.Event]:
        for until in (1500.0, 2000.0):
            yield env.timeout(until - env.now)
            seen.append(
                (
                    until,
                    dock.truck,
                    [o.id for o in view.yard()],
                    [o.id for o in view.dock_queue(dock)],
                )
            )

    env.process(probe())
    checked_run(plant, steps=STEPS, until=2700.0)()
    assert env.failure is None and invariants.checked > 0
    first, second = plant.orders()
    assert all(o.completed for o in (first, second))
    assert [(e.t, e.order, e.dock) for e in yard] == [(1401.0, "order-2", "dock-D0"), (2100.0, "order-1", "dock-D0")]
    queue = sorted((first, second), key=lambda o: o.assignment or 0)
    assert [e.order for e in admitted] == [o.id for o in queue]  # T-02: in the queue's order, whatever the arrivals
    head, behind = queue
    assert head.entered_at == head.actual_arrival
    assert behind.entered_at == max(behind.actual_arrival or 0.0, head.loading_end or 0.0)
    if case == "one round, order 2 first":
        assert [(e.t, e.order, e.truck) for e in admitted] == [
            (1401.0, "order-2", "truck-order-2"),
            (2100.0, "order-1", "truck-order-1"),
        ]
        assert second.loading_end is not None and second.loading_end < 2100.0
    else:
        assert first.entered_at == 2100.0 and second.entered_at == approx(first.loading_end)
        # order 2's truck in the yard, the dock free, order 1's truck absent: nothing enters
        assert [(t, truck, in_yard, queued) for t, truck, in_yard, queued in seen] == [
            (1500.0, None, ["order-2"], ["order-1", "order-2"]),
            (2000.0, None, ["order-2"], ["order-1", "order-2"]),
        ]


# --- AC-02, F-08, T-04, A-33 ---------------------------------------------------------------------------------------


def test_ac02_a_truck_enters_with_its_area_empty() -> None:
    """AC-02, T-03, F-08, T-04, A-33: two docks; order 1 in ``area-0.0`` of ``dock-D0``, order 2 in ``area-1.0`` of
    ``dock-D1``, both trucks arriving at once (650, 651). Order 1's truck enters with its area empty and holds the
    dock; ``pick_pallets`` of order 1 is empty, and a C mission into its truck naming order 2's staged pallet fails
    ``wrong_truck`` and changes nothing. After order 1's first drop-off its pallet is the one ``pick_pallets`` lists
    and its C mission is accepted."""
    config = sr01_config().with_overrides({"docks.N_docks": 2, "run.seed": SEED + 1})
    rows = [timed_order(1, 600.0, (("S1", 2),), arrival=650.0), timed_order(2, 601.0, (("S1", 1),), arrival=651.0)]
    plant: Plant
    area_slot = Assigning(lambda: plant, [("order-1", 0), ("order-2", 2)], lambda view: len(view.orders()) == 2)
    plant = plant_with(config, rows, area_assignment=area_slot, missions_ab=IdleSlot(), missions_c=IdleSlot())
    env = plant.env
    s1 = plant.coordinator.skus["S1"]
    mine, theirs = (create_pallet(plant.racks[0].slot(span, 0, "left", 0), s1) for span in (0, 1))
    invariants = PlantInvariants(plant)
    view = plant.coordinator.view
    b, c = plant.fleets["B"].vehicles[0], plant.fleets["C"].vehicles[0]
    found: dict[str, Any] = {}

    def until(mission: Mission) -> Iterator[simpy.Event]:
        while mission.concluded_at is None:
            yield env.timeout(1.0)

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        first, second = plant.orders()
        assert first.truck is not None and first.truck.dock is plant.docks[0] and first.entered_at == 650.0
        assert second.truck is not None and second.truck.dock is plant.docks[1]
        found["empty"] = (view.pick_pallets(first), first.truck.pallets(), first.pick_column)
        yield from until(plant.fleets["B"].assign(theirs, view.drop_position(second), b))
        target = view.truck_position(first)
        with pytest.raises(InvalidDecision) as refused:
            plant.fleets["C"].assign(theirs, target, c)
        found["refused"] = refused.value.rule
        found["unchanged"] = (theirs.holder.exit_reserved_by, target.state.value, c.queue, view.pick_pallets(second))
        yield from until(plant.fleets["B"].assign(mine, view.drop_position(first), b))
        found["listed"] = view.pick_pallets(first)
        loaded = plant.fleets["C"].assign(mine, view.truck_position(first), c)
        yield from until(loaded)
        found["loaded"] = (loaded.destination.id, first.truck.pallets(), first.completed)

    env.process(script())
    checked_run(plant, steps=STEPS, until=900.0)()
    assert env.failure is None and invariants.checked > 0
    assert found["empty"] == ((), (), 11)
    assert found["refused"] == "wrong_truck"
    assert found["unchanged"] == (None, "free", (), (theirs,))
    assert found["listed"] == (mine,)
    assert found["loaded"] == ("truck-order-1/0", (mine,), False)  # one of its two pallets: the truck stays


# --- AC-43, T-01 ---------------------------------------------------------------------------------------------------


class After:
    """A barrier slot that waits until `start`, then answers as `slot` does."""

    def __init__(self, slot: Any, start: float) -> None:
        self.slot = slot
        self.start = start
        self.listens = slot.listens  # with TIMER, for its own Wait

    def decide(self, view: PlantView) -> Any:
        if view.now < self.start:
            return Wait(until=self.start)
        return self.slot.decide(view)


def test_ac43_a_hundred_trucks_wait_in_the_yard() -> None:
    """AC-43, T-01 to T-03: order 1's truck holds the only dock from 650 (its C missions start at 1000) while the trucks
    of orders 2 to 101 arrive in the yard, one a second from 700. None is refused and none is an entity, or occupies a
    node, until it is admitted: at every event the trucks arrived equal those in the yard, those at the dock and those
    departed, and the live trucks are those at the docks. They are admitted in the dock's queue order, the order of
    the area assignments (T-02), and every one has left by the end of the run. ``PlantInvariants`` hold after every
    event."""
    count = 101
    config = sr01_config().with_overrides({"run.observation_duration": 30000, "run.seed": SEED + 2})
    rows = [timed_order(1, 600.0, (("S1", 1),), arrival=650.0)]
    rows += [timed_order(n, 600.0 + n, (("S1", 1),), arrival=698.0 + n) for n in range(2, count + 1)]
    plant = plant_with(config, rows, missions_c=After(AssignmentNearest(), 1000.0))
    env = plant.env
    invariants = PlantInvariants(plant)
    arrived: list[TruckYardArrived] = recorded(plant, TruckYardArrived)
    admitted: list[TruckAdmitted] = recorded(plant, TruckAdmitted)
    assigned: list[OrderAssigned] = recorded(plant, OrderAssigned)
    departed: list[TruckDeparted] = recorded(plant, TruckDeparted)
    checks = [0]
    in_yard_most = [0]

    def check(event: DomainEvent) -> None:
        gone = {e.truck for e in departed}  # retired just after its truck.departed
        live = [entity for entity in env.entities.live() if entity.kind == "truck" and entity.id not in gone]
        yard = plant.coordinator.yard()
        assert len(arrived) == len(yard) + len(live) + len(departed), event
        docked = [dock.truck for dock in plant.docks if dock.truck is not None]
        creating = event.entity if isinstance(event, EntityCreated) else None  # attached, at its dock just after
        assert [t for t in live if t.id != creating] == docked and len(live) <= 1, (event, live, docked)
        assert all(o.truck is None and o.entered_at is None for o in yard)
        in_yard_most[0] = max(in_yard_most[0], len(yard))
        checks[0] += 1

    env.bus.subscribe(check, "*")
    steps = checked_run(plant, steps=1_000_000)()
    assert env.failure is None and steps < 1_000_000 and checks[0] == invariants.checked > 10_000
    assert len(arrived) == count and in_yard_most[0] == count - 1  # all but order 1's, while it holds the dock
    by_sequence = [e.order for e in sorted(assigned, key=lambda e: e.sequence)]
    assert [e.order for e in admitted] == by_sequence and len(by_sequence) == count
    assert len(departed) == count and all(o.completed for o in plant.orders())
    assert [o.entered_at for o in plant.orders()][:2] == [650.0, approx(plant.orders()[0].loading_end)]


# --- AC-38, A-11, A-13 ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("moment", "rule"),
    [
        ("assigned", "order_assigned_once"),
        ("freed", "order_assigned_once"),
        ("completed", "order_completed"),
        (None, None),
    ],
)
def test_ac38_an_order_is_assigned_once(moment: str | None, rule: str | None) -> None:
    """AC-38, A-11, A-13: order 1 in ``area-0.0``. Assigning it to ``area-0.1`` fails ``order_assigned_once`` at once
    and again after its last C pick-up (``AREA_FREED``), while its truck is still at the dock; once it is complete
    (``ORDER_COMPLETED``) it fails ``order_completed``, the same rule A-11, checked first. Each failure fails the run
    with slot ``area_assignment`` and changes nothing (separate runs). Without the second assignment, order 2 gets
    ``area-0.0`` once freed, at the instant of order 1's last pick-up; order 1 is once in its dock's queue until its
    truck leaves and keeps its area, sequence number and dock."""
    config = sr01_config().replace("run.seed", SEED + 3)
    rows = [timed_order(1, 600.0, (("S1", 1),), arrival=900.0), timed_order(2, 601.0, (("S1", 1),), arrival=950.0)]
    plant: Plant
    queues: list[tuple[float, tuple[str, ...]]] = []

    class Script:
        listens = frozenset({PlantTrigger.ORDER_ISSUED, PlantTrigger.AREA_FREED, PlantTrigger.ORDER_COMPLETED})

        def __init__(self) -> None:
            self.done = False

        def decide(self, view: PlantView) -> AssignArea | None:
            first = order_by_id(plant, "order-1")
            raised = {trigger for trigger, _ in view.raised()}
            if first.assignment is None:
                return AssignArea(first, plant.areas[0])
            if self.done:
                return None
            if moment is None:
                if PlantTrigger.AREA_FREED in raised:
                    self.done = True
                    return AssignArea(order_by_id(plant, "order-2"), plant.areas[0])
                return None
            wanted = {
                "assigned": PlantTrigger.ORDER_ISSUED,
                "freed": PlantTrigger.AREA_FREED,
                "completed": PlantTrigger.ORDER_COMPLETED,
            }[moment]
            if wanted in raised and (moment != "assigned" or len(plant.orders()) == 2):
                self.done = True
                queues.append((view.now, tuple(o.id for o in plant.coordinator.dock_queue(plant.docks[0]))))
                return AssignArea(first, plant.areas[1])
            return None

    plant = plant_with(config, rows, area_assignment=Script())
    env, dock = plant.env, plant.docks[0]
    invariants = PlantInvariants(plant)
    assigned: list[OrderAssigned] = recorded(plant, OrderAssigned)
    freed: list[AreaFreed] = recorded(plant, AreaFreed)
    in_queue: list[tuple[str, ...]] = []
    env.bus.subscribe(
        lambda _: in_queue.append(tuple(o.id for o in plant.coordinator.dock_queue(dock))), (OrderAssigned,)
    )
    run = checked_run(plant, steps=STEPS, until=1100.0)
    if moment is None:
        run()
        assert env.failure is None and invariants.checked > 0
        first, second = plant.orders()
        event = freed[0]  # order 1's; order 2 frees the area again later
        assert [(e.t, e.order, e.area, e.sequence) for e in assigned] == [
            (600.0, "order-1", "area-0.0", 1),
            (event.t, "order-2", "area-0.0", 2),
        ]
        assert (first.area, first.assignment, first.dock) == (plant.areas[0], 1, dock)
        assert in_queue == [("order-1",), ("order-1", "order-2")]  # once, until its truck leaves
        assert first.completed and second.completed and first.loading_end > event.t
        return
    with pytest.raises(RunFailure) as failed:
        run()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", "area_assignment", rule)
    assert dict(diagnosis.inputs or {})["rule_id"] == "A-11"
    first, second = plant.orders()
    assert [(e.order, e.area, e.sequence) for e in assigned] == [("order-1", "area-0.0", 1)]
    assert (first.area, first.assignment, first.dock) == (plant.areas[0], 1, dock)
    assert second.assignment is None and plant.coordinator.order_of(plant.areas[1]) is None
    (at, queue), *_ = queues
    if moment == "assigned":
        assert queue == ("order-1",) and plant.coordinator.order_of(plant.areas[0]) is first
    elif moment == "freed":  # its last pick-up done, its truck at the dock: still in the queue, once
        assert at == approx(freed[0].t) and queue == ("order-1",)
        assert first.truck is not None and not first.completed and plant.coordinator.order_of(plant.areas[0]) is None
    else:
        assert queue == () and first.completed and first.truck is None and at == approx(first.loading_end)


# --- Review Focus 4: an order of one pallet with Q 33 ---------------------------------------------------------------


def test_a_one_pallet_order_with_Q_33() -> None:
    """Review Focus 4, A-30, A-31, A-33, T-07: with ``Q`` 33, an order of one pallet has the one expected position
    (3, 11); column 10 is never opened; its C mission takes the truck's first position, and the truck leaves after that
    one pallet, at the vehicle's exit (6.8 s after the drop-off), not at the drop-off, with 32 positions never
    reserved."""
    composer = fixed_composer(("S1", 22), ("S2", 11))
    config = sr01_config().with_overrides({"demand.Q": 33, "demand.composition": composer, "run.seed": SEED + 4})
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 1),))])
    env = plant.env
    invariants = PlantInvariants(plant)
    opened: list[ColumnOpened] = recorded(plant, ColumnOpened)
    done: list[ColumnDone] = recorded(plant, ColumnDone)
    completed: list[OrderCompleted] = recorded(plant, OrderCompleted)
    reserved: list[PositionReserved] = recorded(plant, PositionReserved)
    trucks: list[TruckArrived] = recorded(plant, TruckArrived)
    missions: list[Mission] = []

    def keep(event: Any) -> None:
        if event.destination.startswith("truck-order-1"):
            agv = plant.fleets["C"].vehicles[0]
            missions.append(next(m for m in agv.queue if m.id == event.mission))

    env.bus.subscribe(keep, (MissionConfirmed,))
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert env.failure is None and invariants.checked > 0
    (first,) = plant.orders()
    area = plant.areas[0]
    assert first.expected == (area.position(2, 10),) and first.quantity == 1
    assert opened == [] and [(e.order, e.column) for e in done] == [("order-1", 11)]
    (mission,) = missions
    (event,) = completed
    (truck,) = trucks
    assert mission.destination.id == "truck-order-1/0" and mission.dropped_off_at is not None
    assert event.t == approx(mission.concluded_at) == approx(mission.dropped_off_at + 6.8)
    assert first.loading_end == event.loading_end == approx(mission.concluded_at)
    in_truck = {e.position for e in reserved if e.position.startswith(truck.truck)}
    assert in_truck == {"truck-order-1/0"}  # 32 of the 33 positions never reserved


# --- the builder and the view ----------------------------------------------------------------------------------------


def test_build_plant_refuses_a_truck_order_name() -> None:
    """T-03: the trucks the plant admits are named ``truck-order-<sequence>``; ``build_plant`` refuses an environment
    that holds an entity of such a name, live or retired, and builds nothing."""
    config = sr01_config().replace("run.seed", SEED + 5)
    env = plant_environment(config)
    dock = Dock(env=env, name="spare", node=env.layout.node("X"))
    Truck(env=env, dock=dock, capacity=1, name="truck-order-7")
    with pytest.raises(ValueError, match="truck-order-7"):
        build_plant(env, config, controller=idle_controller(), demand=fixed_demand([]))
    assert not env.entities.is_named("coordinator")


def test_the_yard_and_the_dock_queue_in_the_view() -> None:
    """T-01, T-02, D-72: before its truck arrives an order shows no arrival; a truck in the yard of an order without an
    area has no dock (``truck.yard_arrived`` with dock None) and shows in ``yard``, by arrival then sequence; the view's
    ``dock_queue`` lists the orders whose truck has not entered, the coordinator's every order until its truck leaves;
    ``truck_position`` is None without a truck; ``docks`` are the plant's. A truck arriving at the issue arrives at
    once."""
    config = sr01_config().replace("run.seed", SEED + 6)
    rows = [
        timed_order(1, 600.0, (("S1", 1),), arrival=700.0),
        timed_order(2, 601.0, (("S1", 1),), arrival=650.0),
        timed_order(3, 602.0, (("S1", 1),), arrival=650.0),
        timed_order(4, 603.0, (("S1", 1),), arrival=603.0),
    ]
    plant: Plant
    area_slot = Assigning(lambda: plant, [("order-1", 0)], lambda view: True)
    plant = plant_with(config, rows, area_assignment=area_slot, missions_c=IdleSlot())
    env, dock = plant.env, plant.docks[0]
    yard: list[TruckYardArrived] = recorded(plant, TruckYardArrived)
    view = plant.coordinator.view
    seen: dict[float, Any] = {}

    def probe() -> Iterator[simpy.Event]:
        for until in (640.0, 680.0, 720.0):
            yield env.timeout(until - env.now)
            seen[until] = (
                [o.id for o in view.yard()],
                [o.id for o in view.dock_queue(dock)],
                [o.id for o in plant.coordinator.dock_queue(dock)],
                [o.actual_arrival for o in view.orders()],
            )

    env.process(probe())
    checked_run(plant, steps=STEPS, until=730.0)()
    assert env.failure is None
    assert [(e.t, e.order, e.dock) for e in yard] == [
        (603.0, "order-4", None),
        (650.0, "order-2", None),
        (650.0, "order-3", None),
        (700.0, "order-1", "dock-D0"),
    ]
    assert seen[640.0] == (["order-4"], ["order-1"], ["order-1"], [None, None, None, 603.0])
    assert seen[680.0] == (["order-4", "order-2", "order-3"], ["order-1"], ["order-1"], [None, 650.0, 650.0, 603.0])
    first = order_by_id(plant, "order-1")
    assert seen[720.0][:3] == (["order-4", "order-2", "order-3"], [], ["order-1"])
    assert view.docks() == plant.docks and first.truck is dock.truck
    assert view.truck_position(order_by_id(plant, "order-2")) is None
    assert view.truck_position(first) is first.truck.positions[0]
    assert view.pick_pallets(order_by_id(plant, "order-2")) == ()


def test_a_truck_in_the_yard_enters_at_its_orders_assignment() -> None:
    """T-03, F-21: order 1's truck arrives at 650 while the order has no area; the dock is free. At 700 the area slot
    assigns the order: admission is checked at once, so ``truck.admitted`` follows ``order.assigned`` at 700, and the
    missions C slot, asked later in that round, sees ``TRUCK_ADMITTED`` with the truck at its dock."""
    config = sr01_config().replace("run.seed", SEED + 7)
    plant: Plant

    class AtSeven:
        listens = AREA_ASSIGNMENT_TRIGGERS

        def decide(self, view: PlantView) -> AssignArea | Wait | None:
            (first,) = view.orders()
            if first.assignment is not None:
                return None
            if view.now < 700.0:
                return Wait(until=700.0)
            return AssignArea(first, plant.areas[0])

    asked: list[tuple[float, bool, bool]] = []

    class Spy:
        listens = frozenset({PlantTrigger.TRUCK_ADMITTED})

        def decide(self, view: PlantView) -> None:
            (first,) = view.orders()
            admitted = (PlantTrigger.TRUCK_ADMITTED, first) in view.raised()
            asked.append((view.now, admitted, first.truck is not None and first.truck is plant.docks[0].truck))

    plant = plant_with(
        config, [timed_order(1, 600.0, (("S1", 1),), arrival=650.0)], area_assignment=AtSeven(), missions_c=Spy()
    )
    env = plant.env
    invariants = PlantInvariants(plant)
    events = recorded(plant, TruckYardArrived, OrderAssigned, TruckAdmitted)
    checked_run(plant, steps=STEPS, until=710.0)()
    assert env.failure is None and invariants.checked > 0
    assert [(type(e).__name__, e.t) for e in events] == [
        ("TruckYardArrived", 650.0),
        ("OrderAssigned", 700.0),
        ("TruckAdmitted", 700.0),
    ]
    assert events[0].dock is None and events[2].truck == "truck-order-1"
    assert asked and set(asked) == {(700.0, True, True)}  # in the pass of the assignment, and in the repeated one


# --- the invariants of this task ------------------------------------------------------------------------------------


def test_the_area_check_finds_an_area_freed_for_another_order() -> None:
    """A-11, A-13: the invariants accept an area freed by the order it holds and then assigned to a later one, and
    raise on an ``area.freed`` naming an order the area does not hold."""
    plant = plant_with(sr01_config().replace("run.seed", SEED + 8))
    invariants = PlantInvariants(plant)
    plant.env.activate()
    invariants(OrderAssigned(order="order-1", area="area-0.0", dock="dock-D0", sequence=1, deltas=Deltas.EMPTY))
    invariants(AreaFreed(area="area-0.0", order="order-1", deltas=Deltas.EMPTY))
    invariants(OrderAssigned(order="order-2", area="area-0.0", dock="dock-D0", sequence=2, deltas=Deltas.EMPTY))
    with pytest.raises(AssertionError, match="A-13"):
        invariants(AreaFreed(area="area-0.0", order="order-1", deltas=Deltas.EMPTY))
    with pytest.raises(AssertionError, match="A-13"):
        invariants(AreaFreed(area="area-0.1", order="order-2", deltas=Deltas.EMPTY))


def test_the_truck_check_finds_a_pallet_of_another_order() -> None:
    """T-04: two docks; order 1's truck at ``dock-D0``, order 2's pallet staged in ``area-1.0`` under the plant's
    rules. A C mission given under plan 1's rules, which do not check the truck, drops order 2's pallet into order 1's
    truck: the invariants raise at its drop-off."""
    config = sr01_config().with_overrides({"docks.N_docks": 2, "run.seed": SEED + 9})
    rows = [timed_order(1, 600.0, (("S1", 1),), arrival=650.0), timed_order(2, 601.0, (("S1", 1),))]
    plant: Plant
    area_slot = Assigning(lambda: plant, [("order-1", 0), ("order-2", 2)], lambda view: len(view.orders()) == 2)
    plant = plant_with(config, rows, area_assignment=area_slot, missions_ab=IdleSlot(), missions_c=IdleSlot())
    env = plant.env
    PlantInvariants(plant)
    pallet = create_pallet(plant.racks[0].slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    view = plant.coordinator.view
    (b,), (c,) = plant.fleets["B"].vehicles, plant.fleets["C"].vehicles

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(660.0 - env.now)
        first, second = plant.orders()
        staging = plant.fleets["B"].assign(pallet, view.drop_position(second), b)
        while staging.concluded_at is None:
            yield env.timeout(1.0)
        plant.fleets["C"].rules = MissionRules()
        plant.fleets["C"].assign(pallet, view.truck_position(first), c)

    env.process(script())
    with pytest.raises(AssertionError, match="T-04: a pallet of another order"):
        checked_run(plant, steps=STEPS, until=900.0)()
    assert plant.docks[0].truck is not None and plant.docks[0].truck.positions[0].pallet is pallet
