"""Production by batches on lines: an order is released ``k`` before its appointment, each (order, SKU) pair is one
batch on one line, and a line makes its next pallet when the previous one is picked up.

The A pick-ups of these tests are made by a scripted process that calls ``fleet.assign`` on the generic layer; nothing
else of the plant's decides.
"""

from __future__ import annotations

import ast
import dataclasses
import math
import random
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
import simpy

import simulatte.intralogistics.plant as plant_package
from simulatte.environment import Environment
from simulatte.intralogistics.events import MissionConcluded, PalletCreated, PalletMoved
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, Position, live_pallets, remove_pallet
from simulatte.intralogistics.plant import (
    Batch,
    BatchAssigned,
    BatchCompleted,
    OrderIssued,
    OrderReleased,
    Plant,
    PlantTrigger,
    ProductionFinished,
    ProductionLine,
    ProductionStarted,
    build_plant,
    plant_environment,
)
from simulatte.intralogistics.plant.config import PlantConfig, SkuRecord
from simulatte.intralogistics.plant.demand import Order
from simulatte.intralogistics.policies import NearestParking
from simulatte.rng import derive_seed
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    IdleSlot,
    PlantInvariants,
    checked_run,
    fixed_demand,
    idle_controller,
    orders_of,
    sr01_config,
)
from tests.intralogistics.traffic_support import FullReplay

STEPS = 100_000
SEED = 9950000
"""The first of the seeds of the plant tests (each fresh test takes the next)."""

TRACED = (OrderIssued, OrderReleased, BatchAssigned, ProductionStarted, ProductionFinished, BatchCompleted)


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


def two_lines(seed: int = SEED, **overrides: Any) -> PlantConfig:
    """The small reference plant with two production lines and the given seed (its other counts hold)."""
    return sr01_config().with_overrides({"production.N_lines": 2, "run.seed": seed, **overrides})


def order_of(sequence: int, issue: float, composition: Sequence[tuple[str, int]], appointment: float) -> Order:
    """An order issued at `issue`, due at `appointment` (release ``appointment - 1200``), with the small reference
    plant's other times."""
    return Order(
        sequence=sequence,
        issue=issue,
        composition=tuple(composition),
        appointment=appointment,
        deviation=0.0,
        deadline=appointment + 600.0,
    )


def plant_of(config: PlantConfig, orders: Sequence[Order], *, replay: bool = False, **slots: Any) -> Plant:
    env = plant_environment(config)
    if replay:
        FullReplay(env)
    controller = idle_controller(rest=NearestParking(), **slots)
    return build_plant(env, config, controller=controller, demand=fixed_demand(orders))


class Recorder:
    """The production events of a plant, with the pallets created and the pick-ups from the lines' stands, in order of
    emission."""

    def __init__(self, plant: Plant) -> None:
        self.plant = plant
        self.events: list[Any] = []
        plant.env.bus.subscribe(self.events.append, (*TRACED, PalletCreated, PalletMoved))
        self.stands = {stand.id for stand in plant.stands}

    def of(self, *types: type) -> list[Any]:
        return [event for event in self.events if isinstance(event, types)]

    def pickups(self) -> list[PalletMoved]:
        """The ``pallet.moved`` events that take a pallet off a line's stand."""
        return [
            event
            for event in self.events
            if isinstance(event, PalletMoved) and event.source.split("/")[0] in self.stands
        ]


class Driver:
    """A scripted process that moves each pallet a line finishes, in the order they finish, from its stand to the next
    rack slot (level 0 first) with ``fleet.assign`` of the A fleet's first vehicle, one mission at a time."""

    def __init__(self, plant: Plant) -> None:
        self.plant = plant
        self.env = env = plant.env
        self.lines = {line.id: line for line in plant.lines}
        self.ready: list[Pallet] = []
        self.missions: list[Mission] = []
        self._wake: simpy.Event | None = None
        self._done: simpy.Event | None = None
        env.bus.subscribe(self._finished, (ProductionFinished,))
        env.bus.subscribe(self._concluded, (MissionConcluded,))
        env.process(self._run())

    def _slots(self) -> Iterator[Position]:
        rack = self.plant.racks[0]
        for level in range(len(rack.levels)):
            for span in range(rack.spans):
                for place in range(rack.places_per_span):
                    for side in rack.sides:
                        yield rack.slot(span, place, side, level)

    def _finished(self, event: ProductionFinished) -> None:
        pallet = self.lines[event.line].pallet
        assert pallet is not None and pallet.id == event.pallet
        self.ready.append(pallet)
        if self._wake is not None and not self._wake.triggered:
            self._wake.succeed()

    def _concluded(self, event: MissionConcluded) -> None:
        if self._done is not None and not self._done.triggered:
            self._done.succeed()

    def _run(self) -> Iterator[simpy.Event]:
        fleet, vehicle = self.plant.fleets["A"], self.plant.fleets["A"].vehicles[0]
        slots = self._slots()
        while True:
            while not self.ready:
                self._wake = self.env.event()
                yield self._wake
            mission = fleet.assign(self.ready.pop(0), next(slots), vehicle)
            self.missions.append(mission)
            while mission.concluded_at is None:
                self._done = self.env.event()
                yield self._done


def run_to(plant: Plant, until: float) -> None:
    checked_run(plant, steps=STEPS, until=until)()


# --- batches and lines ---------------------------------------------------------------------------------------------


def lines_by_the_rule(plant: Plant, recorder: Recorder) -> list[str]:
    """The line of each ``batch.assigned`` computed from the stream ``plant.line_choice`` alone: the lines free
    at that point of the event sequence, sorted by index, and ``floor(u x n_free)`` of the next ``random()``."""
    rng = random.Random(derive_seed(plant.env.seed, "plant.line_choice"))
    free = [line.id for line in plant.lines]
    chosen = []
    for event in recorder.of(BatchAssigned, BatchCompleted):
        if isinstance(event, BatchCompleted):
            free.append(event.line)
            free.sort(key=lambda line: int(line.rsplit("L", 1)[1]))
            continue
        line = free.pop(math.floor(rng.random() * len(free)))
        chosen.append(line)
    return chosen


def test_batches_take_lines_in_order_and_one_pallet_follows_each_pick_up() -> None:
    """Two lines; O1 = [(S1, 3), (S2, 1)] is released at its issue, O2 = [(S2, 2), (S1, 1)] ten seconds later, while
    both lines are busy. S1 is one batch on one line, each pallet made after the pick-up of the one before; S1's batch
    is assigned before S2's; O2's first batch is assigned once every batch of O1 is assigned and a line is free."""
    config = two_lines()
    orders = [
        order_of(1, 600.0, (("S1", 3), ("S2", 1)), 1800.0),  # release 600 = issue
        order_of(2, 610.0, (("S2", 2), ("S1", 1)), 1810.0),  # release 610 = issue
    ]
    plant = plant_of(config, orders)
    invariants = PlantInvariants(plant)
    recorder = Recorder(plant)
    driver = Driver(plant)
    run_to(plant, 1000.0)
    env = plant.env
    assert env.failure is None

    assigned = recorder.of(BatchAssigned)
    assert [(e.batch, e.order, e.sku, e.quantity) for e in assigned] == [
        ("order-1/S1", "order-1", "S1", 3),
        ("order-1/S2", "order-1", "S2", 1),
        ("order-2/S2", "order-2", "S2", 2),
        ("order-2/S1", "order-2", "S1", 1),
    ]  # the first order by (appointment, sequence), its batches in composition order, never re-sorted
    first, second = assigned[0], assigned[1]
    assert first.t == second.t == 600.0
    events = recorder.events
    assert events.index(first) < events.index(second)  # S1's batch.assigned precedes S2's at the same instant
    assert first.line != second.line  # both lines were free: the second batch took the other

    # S1 is one batch on one line, and each pallet is created pallet_production_time after the previous pick-up
    s1 = [e for e in recorder.of(ProductionStarted, ProductionFinished) if e.batch == "order-1/S1"]
    assert {e.line for e in s1} == {first.line}
    assert [(type(e).__name__, e.t) for e in s1[:2]] == [("ProductionStarted", 600.0), ("ProductionFinished", 605.0)]
    stand = f"stand-{first.line.removeprefix('line-')}"
    taken = [e.t for e in recorder.pickups() if e.source.split("/")[0] == stand]
    started = [e for e in s1 if isinstance(e, ProductionStarted)]
    finished = [e for e in s1 if isinstance(e, ProductionFinished)]
    assert [e.index for e in started] == [0, 1, 2] and len(finished) == 3
    for index in (1, 2):
        assert started[index].t == approx(taken[index - 1])  # the next pallet starts at the end of the A pick-up
        assert finished[index].t == approx(taken[index - 1] + 5.0)
        assert started[index].until == approx(taken[index - 1] + 5.0)

    completed = recorder.of(BatchCompleted)
    assert len(completed) >= 2 and {e.batch for e in completed} >= {"order-1/S1", "order-1/S2"}
    # O2's first batch is assigned at the instant the first line is freed after both O1 batches were assigned
    freed = completed[0]
    second_order = assigned[2]
    assert freed.t == second_order.t and freed.line == second_order.line
    assert events.index(freed) < events.index(second_order)
    assert all(e.t == 600.0 for e in assigned[:2]) and freed.t > 600.0
    assert second_order.t > 610.0  # O2 was released at 610 and waited for a line

    # the lines drawn are those of the stream, and there is one draw per batch
    assert [e.line for e in assigned] == lines_by_the_rule(plant, recorder)
    expected = random.Random(derive_seed(env.seed, "plant.line_choice"))
    for _ in assigned:
        expected.random()
    assert env.rng("plant.line_choice").getstate() == expected.getstate()

    assert len(driver.missions) == len([e for e in recorder.of(ProductionFinished)]) - len(driver.ready)
    assert invariants.checked > 0
    created = recorder.of(PalletCreated)
    assert {tuple(sorted(e.tags.items())) for e in created} >= {(("batch", "order-1/S1"), ("order", "order-1"))}


def test_the_line_state_follows_the_batch() -> None:
    """A line's state: free, producing, awaiting pick-up, producing the next pallet, awaiting, free; the recorded state
    ``batch``, ``since`` and ``until`` change with the four events only."""
    config = sr01_config().replace("run.seed", SEED + 1)
    plant = plant_of(config, orders_of(config, (600.0, (("S1", 2),))))
    line = plant.lines[0]
    assert (line.state, line.batch) == ("free", None)
    seen: list[tuple[float, str, dict[str, Any]]] = []
    plant.env.bus.subscribe(lambda e: seen.append((e.t, type(e).__name__, line.snapshot())), TRACED)
    Driver(plant)
    run_to(plant, 800.0)
    names = [name for _, name, _ in seen if name not in ("OrderIssued", "OrderReleased")]
    assert names == [
        "BatchAssigned",
        "ProductionStarted",
        "ProductionFinished",
        "ProductionStarted",
        "ProductionFinished",
        "BatchCompleted",
    ]
    states = [snapshot for _, name, snapshot in seen if name not in ("OrderIssued", "OrderReleased")]
    assert [(s["state"], s["until"]) for s in states] == [
        ("producing", None),
        ("producing", 605.0),
        ("awaiting_pickup", None),
        ("producing", states[3]["until"]),
        ("awaiting_pickup", None),
        ("free", None),
    ]
    batch = {"id": "order-1/S1", "order": "order-1", "sku": "S1", "quantity": 2}
    assert [s["batch"] for s in states] == [
        {**batch, "produced": 0},
        {**batch, "produced": 0},
        {**batch, "produced": 1},
        {**batch, "produced": 1},
        {**batch, "produced": 2},
        None,
    ]
    assert states[0]["since"] == 600.0 and states[1]["since"] == 600.0 and states[2]["since"] == 605.0
    assert (line.state, line.batch, line.pallet) == ("free", None, None)
    assert line.snapshot()["stand"] == "stand-L1" and line.snapshot()["index"] == 1
    assert plant.coordinator.batches()[0].state == "completed" and plant.coordinator.batches()[0].picked == 2


# --- the lines drawn do not depend on the order of the events of an instant ----------------------------------------


def focus_run(reverse: bool, release_first: bool) -> tuple[list[tuple[str, str]], list[str], Plant, Recorder]:
    """Two lines freed by the end-of-pick-up hooks of their stands, in either order, at 700, the instant
    order 2 is released (``1900 - 1200``), which is processed before the two frees (`release_first`) or after them. The
    hooks are called by a scripted process after the pallets are removed from the stands. Returns the line of each
    batch, the lines in the order they were freed, the plant and its recorder."""
    config = two_lines(SEED + 2)
    orders = [
        order_of(1, 600.0, (("S1", 1), ("S2", 1)), 1800.0),
        order_of(2, 650.0, (("S2", 1), ("S1", 1)), 1900.0),
    ]
    plant = plant_of(config, orders)
    recorder = Recorder(plant)
    env = plant.env
    freed: list[str] = []
    env.bus.subscribe(lambda e: freed.append(e.line), (BatchCompleted,))

    def pickups() -> Iterator[simpy.Event]:
        yield env.timeout(700.0)  # scheduled at 0: this wakes before the release, scheduled at 650
        if release_first:
            yield env.timeout(0.0)  # scheduled now: after the release of order 2
        stands = list(reversed(plant.stands)) if reverse else list(plant.stands)
        pallets = {stand.id: stand.pallet for stand in stands}
        for stand in stands:
            pallet = pallets[stand.id]
            assert pallet is not None
            remove_pallet(pallet)
            stand.picked_up(stand.position, pallet)

    env.process(pickups())
    run_to(plant, 800.0)
    return [(e.batch, e.line) for e in recorder.of(BatchAssigned)], freed, plant, recorder


def test_line_draws_do_not_depend_on_event_order() -> None:
    """Production assigns batches once per settle pass, after the instant's physical updates, not at each event: two
    lines freed by two pick-ups ending at one instant, processed in either order, while an order is
    released at that instant, before or after the frees: each batch gets the same line in the four runs, as the stream
    gives it, and an assignment made at each event (eager) would not.

    The frees are the stands' end-of-pick-up hooks called in turn by a scripted process, not pick-ups by two vehicles
    that end at the same float instant, which the routes of the small reference plant's one-vehicle fleets cannot
    give."""
    runs = {
        (reverse, release_first): focus_run(reverse, release_first)
        for reverse in (False, True)
        for release_first in (False, True)
    }
    for (reverse, _), (_, freed, _, _) in runs.items():
        assert freed == (["line-L2", "line-L1"] if reverse else ["line-L1", "line-L2"])
    draws = {key: run[0] for key, run in runs.items()}
    reference = draws[(False, False)]
    assert all(drawn == reference for drawn in draws.values())  # the same line for every batch in the four runs
    _, _, plant, recorder = runs[(False, False)]
    assigned = recorder.of(BatchAssigned)
    assert [(e.batch, e.t) for e in assigned[2:]] == [("order-2/S2", 700.0), ("order-2/S1", 700.0)]
    released = recorder.of(OrderReleased)
    assert [(e.order, e.t, e.release) for e in released] == [("order-1", 600.0, 600.0), ("order-2", 700.0, 700.0)]
    assert [line for _, line in reference] == lines_by_the_rule(plant, recorder)

    # An eager implementation gives each batch the line just freed, in the order the frees come: the first batch of
    # order 2 to line 1 when line 1 is freed first, to line 2 in the other run. It cannot equal both runs, so the
    # assertions above fail for it.
    eager_forward = [("order-2/S2", "line-L1"), ("order-2/S1", "line-L2")]
    eager_backward = [("order-2/S2", "line-L2"), ("order-2/S1", "line-L1")]
    assert eager_forward != eager_backward
    assert reference[2:] != eager_forward or reference[2:] != eager_backward


# --- the release ---------------------------------------------------------------------------------------------------


def test_a_release_equal_to_the_issue_releases_at_the_issue() -> None:
    """``order.released`` follows ``order.issued`` at the same instant when ``appointment - k`` is the issue, and
    comes at ``appointment - k`` when that is later; each raises ``ORDER_RELEASED`` with the order as subject."""
    config = two_lines(SEED + 3)
    orders = [order_of(1, 600.0, (("S1", 1),), 1800.0), order_of(2, 700.0, (("S1", 1),), 2900.0)]  # releases 600, 1700

    class Spy(IdleSlot):
        listens = frozenset({PlantTrigger.ORDER_RELEASED})

        def __init__(self) -> None:
            self.rounds: list[tuple[float, list[str]]] = []

        def decide(self, view: Any) -> None:
            subjects = [s.id for t, s in view.raised() if t is PlantTrigger.ORDER_RELEASED]
            self.rounds.append((float(view.now), subjects))

    spy = Spy()
    plant = plant_of(config, orders, charging=spy)
    recorder = Recorder(plant)
    run_to(plant, 1800.0)
    timeline = [(type(e).__name__, getattr(e, "order", None), e.t) for e in recorder.of(OrderIssued, OrderReleased)]
    assert timeline == [
        ("OrderIssued", "order-1", 600.0),
        ("OrderReleased", "order-1", 600.0),
        ("OrderIssued", "order-2", 700.0),
        ("OrderReleased", "order-2", 1700.0),
    ]
    released_first, assigned_first = recorder.of(OrderReleased)[0], recorder.of(BatchAssigned)[0]
    assert recorder.events.index(released_first) < recorder.events.index(assigned_first)
    assert spy.rounds == [(600.0, ["order-1"]), (1700.0, ["order-2"])]
    assert [(b.id, b.state) for b in plant.coordinator.batches()] == [
        ("order-1/S1", "assigned"),
        ("order-2/S1", "assigned"),
    ]


def test_orders_are_served_by_appointment_then_sequence() -> None:
    """Releasable orders are served in order of appointment, ties by sequence number, whatever their
    sequence: while order 1's long batch holds the only line, orders 2 (due at 1900), 3 and 4 (both due at 1850) wait;
    when the line is freed the batches follow in the order 3, 4, 2."""
    config = sr01_config().replace("run.seed", SEED + 4)
    orders = [
        order_of(1, 600.0, (("S1", 10),), 1800.0),
        order_of(2, 605.0, (("S1", 1),), 1900.0),
        order_of(3, 610.0, (("S1", 1),), 1850.0),
        order_of(4, 615.0, (("S2", 1),), 1850.0),
    ]
    plant = plant_of(config, orders)
    recorder = Recorder(plant)
    Driver(plant)
    run_to(plant, 1200.0)
    released = recorder.of(OrderReleased)
    assert [(e.order, e.t) for e in released] == [
        ("order-1", 600.0),
        ("order-3", 650.0),
        ("order-4", 650.0),
        ("order-2", 700.0),
    ]
    assert [e.order for e in recorder.of(BatchAssigned)] == ["order-1", "order-3", "order-4", "order-2"]
    first, later = recorder.of(BatchCompleted)[0], recorder.of(BatchAssigned)[1]
    assert first.t == later.t and later.t > 700.0  # all three were released before the line was freed


# --- the draw of the line ------------------------------------------------------------------------------------------


def test_one_draw_per_batch_also_with_one_free_line() -> None:
    """The small reference plant has one line, so each of its batches has one free line; the stream is still drawn once
    per batch and the draw does not change the line. The stream is the only one the plant draws in this part."""
    config = sr01_config().replace("run.seed", SEED + 6)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0], SR01_ROWS[1]))
    recorder = Recorder(plant)
    Driver(plant)
    run_to(plant, 1500.0)
    env = plant.env
    assigned = recorder.of(BatchAssigned)
    assert [(e.batch, e.line) for e in assigned] == [
        ("order-1/S1", "line-L1"),
        ("order-1/S2", "line-L1"),
        ("order-2/S1", "line-L1"),
        ("order-2/S2", "line-L1"),
    ]
    expected = random.Random(derive_seed(env.seed, "plant.line_choice"))
    for _ in assigned:
        expected.random()
    assert env.rng("plant.line_choice").getstate() == expected.getstate()


def test_the_free_lines_are_counted_by_index() -> None:
    """With three lines, ``free[floor(u x n_free)]`` among the free lines sorted by index: the first three batches
    of an order go to the lines the stream picks from three, then two, then one free line."""
    config = sr01_config().with_overrides(
        {"production.N_lines": 3, "run.seed": SEED + 7, "docks.N_docks": 2, "docks.staging_areas_by_dock": 1}
    )
    plant = plant_of(config, [order_of(1, 600.0, (("S1", 1), ("S2", 1)), 1800.0)])
    recorder = Recorder(plant)
    run_to(plant, 700.0)
    assigned = recorder.of(BatchAssigned)
    assert [e.line for e in assigned] == lines_by_the_rule(plant, recorder)
    rng = random.Random(derive_seed(SEED + 7, "plant.line_choice"))
    first, second = rng.random(), rng.random()
    names = ["line-L1", "line-L2", "line-L3"]
    chosen = names.pop(math.floor(first * 3))
    assert assigned[0].line == chosen and assigned[1].line == names[math.floor(second * 2)]


# --- a line waits for its pick-up; the end of the run ----------------------------------------------------------------


def test_a_line_waits_for_its_pallet_and_nothing_is_created_in_advance() -> None:
    """With no pick-up, the line creates one pallet and waits with it for the rest of the run; no
    second pallet is made in advance, no other batch is assigned, and production commits nothing."""
    config = sr01_config().replace("run.seed", SEED + 8)
    plant = plant_of(config, orders_of(config, *SR01_ROWS[:3]))
    recorder = Recorder(plant)
    run_to(plant, 3000.0)
    line = plant.lines[0]
    assert [(e.batch, e.t) for e in recorder.of(BatchAssigned)] == [("order-1/S1", 600.0)]
    assert [e.t for e in recorder.of(ProductionFinished)] == [605.0]
    assert len(live_pallets(plant.env)) == 1
    (pallet,) = live_pallets(plant.env)
    assert pallet.holder is plant.stands[0].position
    assert dict(pallet.tags) == {"batch": "order-1/S1", "order": "order-1"}
    assert (line.state, line.pallet) == ("awaiting_pickup", pallet)
    assert line.snapshot()["since"] == 605.0 and line.snapshot()["until"] is None
    assert [b.state for b in plant.coordinator.batches()] == ["assigned"] + ["pending"] * 5


def test_the_end_of_the_run_leaves_the_timers_open() -> None:
    """A pallet whose production ends after the horizon is not created; the line is producing, its ``until``
    after the horizon, and the batch is assigned."""
    config = sr01_config().replace("run.seed", SEED + 9)
    plant = plant_of(config, orders_of(config, (3598.0, (("S1", 1),))))
    recorder = Recorder(plant)
    run_to(plant, plant.horizon)
    assert plant.env.now == 3600.0
    (started,) = recorder.of(ProductionStarted)
    assert (started.t, started.until) == (3598.0, 3603.0)
    assert recorder.of(ProductionFinished) == [] and list(live_pallets(plant.env)) == []
    line = plant.lines[0]
    assert (line.state, line.snapshot()["until"]) == ("producing", 3603.0)
    assert [b.state for b in plant.coordinator.batches()] == ["assigned"]


def test_a_sku_has_its_own_production_time() -> None:
    """The production time of a SKU is its record's, else ``production.pallet_production_time``."""
    config = two_lines(SEED + 10).replace("demand.skus", (SkuRecord("S1"), SkuRecord("S2", pallet_production_time=7)))
    plant = plant_of(config, [order_of(1, 600.0, (("S2", 1), ("S1", 1)), 1800.0)])
    recorder = Recorder(plant)
    run_to(plant, 700.0)
    started = {e.batch: (e.t, e.until) for e in recorder.of(ProductionStarted)}
    assert started == {"order-1/S2": (600.0, 607.0), "order-1/S1": (600.0, 605.0)}
    assert {e.batch: e.t for e in recorder.of(ProductionFinished)} == {"order-1/S2": 607.0, "order-1/S1": 605.0}


def test_a_pallet_put_on_a_stand_by_user_code_is_not_the_productions() -> None:
    """A pick-up of a pallet the line does not await changes nothing."""
    config = sr01_config().replace("run.seed", SEED + 11)
    plant = plant_of(config, [])
    stand = plant.stands[0]
    from simulatte.intralogistics.pallet import create_pallet

    pallet = create_pallet(stand.position, plant.coordinator.skus["S1"])
    stand.picked_up(stand.position, pallet)
    assert (plant.lines[0].state, plant.coordinator.batches()) == ("free", ())


# --- FullReplay, the invariants, the bundle ------------------------------------------------------------------------


def test_production_line_replays_through_the_small_plants_production() -> None:
    """The deltas of the four events rebuild the state of every entity, ``production_line`` included, after every event
    of the small reference plant's first order (both from the first event and from the initial state)."""
    config = sr01_config().replace("run.seed", SEED + 12)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), replay=True)
    replay = FullReplay(plant.env, from_snapshot=True)  # a second reader, from the entities of the built plant
    invariants = PlantInvariants(plant)
    Driver(plant)
    run_to(plant, 800.0)
    assert plant.env.failure is None and invariants.checked > 0
    assert {type(e).__name__ for e in replay.events} >= {
        "BatchAssigned",
        "ProductionStarted",
        "ProductionFinished",
        "BatchCompleted",
    }
    assert plant.env.entities.kind_of("line-L1") == "production_line"


def test_the_bundle_has_the_production_line() -> None:
    """The bundle of the small reference plant with its production line is schema 1.2 and ``layered-v3``; the target
    ``line-L1`` is a ``production_line`` at the node ``L1``, placed beside it (the stand's placement moves with it)."""
    config = sr01_config()
    plant = plant_of(config, [])
    plant.env.activate()
    bundle = plant.env.layout.prepare().bundle
    assert bundle.schema_version == "1.2" and bundle["algorithms"]["auto"] == "layered-v3"
    target = bundle["targets"]["line-L1"]
    assert (target["kind"], tuple(target["node_ids"])) == ("production_line", ("L1",))
    assert bundle["targets"]["stand-L1"]["kind"] == "stand"
    placements = bundle["resolved"]["placements"]
    assert placements["line-L1"]["position"] != placements["stand-L1"]["position"]


def test_the_stand_of_a_line_is_a_stand_and_the_line_is_built_before_activation() -> None:
    from simulatte.intralogistics.plant.holders import LineStand
    from simulatte.intralogistics.stand import Stand

    plant = plant_of(sr01_config(), [])
    (stand,) = plant.stands
    assert isinstance(stand, LineStand) and isinstance(stand, Stand) and type(stand).kind == "stand"
    (line,) = plant.lines
    assert isinstance(line, ProductionLine) and line.stand is stand and plant.coordinator.lines == plant.lines
    assert line.id == "line-L1" and line.index == 1
    plant.env.activate()
    assert line.node.id == "L1" and stand.node.id == "L1"
    with pytest.raises(RuntimeError, match="before activation"):
        ProductionLine(env=plant.env, name="line-late", node=plant.env.layout.node("L1"), stand=stand, index=2)


def test_a_stand_that_cannot_forward_its_pick_ups_is_refused() -> None:
    from simulatte.intralogistics.plant.production import Production
    from simulatte.intralogistics.stand import Stand

    env = Environment(seed=SEED + 13)
    stand = Stand(env=env, name="stand-x", node=env.layout.node("N"))
    line = ProductionLine(env=env, name="line-x", node=env.layout.node("N"), stand=stand, index=1)

    class Stub:
        env = None

    stub: Any = Stub()
    stub.env = env
    with pytest.raises(TypeError, match="LineStand"):
        Production(stub, [line], {})


def test_batch_is_a_plain_object() -> None:
    config = sr01_config().replace("run.seed", SEED + 14)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]))
    run_to(plant, 601.0)
    first, second = plant.coordinator.batches()
    assert isinstance(first, Batch) and first != second and first == first
    assert (first.id, first.quantity, first.state, first.line, first.produced, first.picked) == (
        "order-1/S1",
        4,
        "assigned",
        plant.lines[0],
        0,
        0,
    )
    assert (second.id, second.state, second.line) == ("order-1/S2", "pending", None)
    assert [dataclasses.is_dataclass(b) for b in (first, second)] == [True, True]


# --- the stream ----------------------------------------------------------------------------------------------------

PLANT_DIR = Path(plant_package.__file__).parent
RNG_MODULES = ("production.py", "demand.py", "builder.py")


def rng_calls() -> dict[str, list[str]]:
    """Every call of an attribute ``rng`` in the modules of the plant package, by module, with the text of its
    argument."""
    found: dict[str, list[str]] = {}
    for path in sorted(PLANT_DIR.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "rng":
                found.setdefault(path.name, []).append(ast.unparse(node.args[0]) if node.args else "")
    return found


def test_the_streams_are_drawn_in_three_modules_only() -> None:
    """The plant draws from named streams in three places: ``.rng(`` is called in ``production.py``
    (``"plant.line_choice"`` only), ``demand.py`` (the demand streams) and ``builder.py`` (``"policy." + ...``) of the
    plant package, and nowhere else."""
    found = rng_calls()
    assert found.get("production.py") == ["'plant.line_choice'"]
    assert found.get("demand.py") == ["'demand.' + name"]
    assert found.get("builder.py") == ["'policy.' + name"]  # each slot's own stream
    others = {module: arguments for module, arguments in found.items() if module not in RNG_MODULES}
    assert others == {}  # every other module of the package calls none
    sources = [path for path in PLANT_DIR.glob("*.py") if '"plant.line_choice"' in path.read_text(encoding="utf-8")]
    assert [path.name for path in sources] == ["production.py"]


def test_the_trigger_members_of_this_part() -> None:
    assert PlantTrigger.ORDER_RELEASED == "order_released"
    assert PlantTrigger.LINE_FREED == "line_freed" and PlantTrigger.PALLET_READY == "pallet_ready"
