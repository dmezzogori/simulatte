"""Failures of plant runs and their reporting (companion R-06 to R-09, E-03, F-25, F-30; design §5.7, §10, W18,
W58; plan 3c Task 48; acceptance AC-16, AC-17, AC-45; Review Focus 4).

A run fails with a ``RunFailure`` of one kind (R-06): an empty battery (E-03), a deadlock no reaction resolves (F-30),
an invalid decision (F-25) or a round that does not settle. Its diagnosis names what is involved; the plant adds what
its view shows of the order a decision bears on to the inputs of an invalid decision. An error that is not a
``RunFailure``, a demand error or an exception in a slot, ends the run as itself (R-07). In an experiment a failed
replication keeps its kind, its instant and its KPIs over the window up to the failure, and stays out of the means and
of the paired differences (R-08, R-09, W58).
"""

from __future__ import annotations

import json
import shutil
from enum import StrEnum
from pathlib import Path
from typing import Any

import pytest

from simulatte.events import DomainEvent, RunFailed
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.control import Assign, Revoke
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvRouted,
    ChargingReserved,
    ChargingStarted,
    MissionConcluded,
    MissionConfirmed,
    MissionRevoked,
    TrafficDeadlock,
)
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.plant import (
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    Plant,
    PlantTrigger,
    PlantView,
    TruckAdmitted,
    TruckYardArrived,
)
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.plant.policies import AssignmentNearest
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    PlantInvariants,
    Watching,
    approx,
    checked_run,
    order_by_id,
    orders_of,
    plant_with,
    recorded,
    sr01_config,
    sr02_config,
    timed_order,
)
from tests.intralogistics.lane_worlds import bounded
from tests.intralogistics.traffic_support import line, world

STEPS = 100_000
"""The cap of SimPy steps of a plant run here (SR-01 to its horizon takes about 4,300)."""
SEED = 9950600
"""The first seed of this module's runs."""
PER_METRE = 0.0001
"""``consumption_by_meter`` of the batteries here, SR-02's, in kWh/m (§16.2)."""
COMPOSITION = (("S1", 4), ("S2", 2))
"""SR-01's composition (§16.1)."""


def battery(config: PlantConfig, e_max: float, initial: float) -> PlantConfig:
    """`config` with the battery active: SR-02's consumption and charging rate, `e_max` kWh and `initial` of it."""
    return config.with_overrides(
        {
            "energy.battery": "active",
            "energy.E_max": e_max,
            "energy.consumption_by_meter": PER_METRE,
            "energy.charging_rate": 0.001,
            "energy.initial_charge": initial,
            "run.seed": SEED,
        }
    )


def fails(plant: Plant, *, until: float | None = None) -> RunFailure:
    """Run `plant` bounded by :data:`STEPS` and return the ``RunFailure`` that ends the run."""
    with pytest.raises(RunFailure) as caught:
        checked_run(plant, steps=STEPS, until=until)()
    return caught.value


# --- AC-16 (E-03) -----------------------------------------------------------------------------------------------------


AC16 = {
    # case: (configuration, failure instant, mission, purpose, arc, distance, route, level, state of the vehicle)
    "to_a_pallet": (
        battery(sr01_config(), 0.0008, 1.0),
        616.3,
        "mission-0",
        "travel",
        "A:1->L1",
        2.5,
        ("A:1", "L1"),
        0.0008 - 0.00068,
        AGVState.UNLOADED_TRAVEL,
    ),
    "loaded": (
        battery(sr01_config(), 0.001, 1.0),
        623.8,
        "mission-0",
        "travel",
        "L1->A:1",
        2.5,
        ("L1", "A:1", "W0:in", "W0:0"),
        0.001 - 0.00093,
        AGVState.LOADED_TRAVEL,
    ),
    "to_a_station": (
        battery(sr02_config(), 0.004, 0.2),
        11.0,
        None,
        "charging",
        "A:base+->A:charge",
        5.0,
        ("A:base+", "A:charge", "SA"),
        0.2 * 0.004 - 0.0005,
        AGVState.UNLOADED_TRAVEL,
    ),
}


@pytest.mark.parametrize("case", list(AC16))
def test_ac16_an_empty_battery_fails_at_the_drain(case: str) -> None:
    """AC-16, E-03, R-06. SR-01 with the battery active (``consumption_by_meter`` 0.0001 kWh/m), ``test_controller``
    (charging ``ThresholdThenFull(0.2)``) and the fixed demand, with three small ``E_max``, one per case:

    - ``to_a_pallet``, 0.0008 kWh, full at the start: A-1 starts its first A mission at 605 with 0.00068 kWh to its
      last arc before the line, ``A:1`` to ``L1`` (2.5 m), which needs 0.00025 kWh with 0.00012 left: the run fails at
      the end of that arc, 616.3, the vehicle unloaded;
    - ``loaded``, 0.001 kWh: the same mission reaches the line with 0.00007 kWh and fails at the end of its first
      loaded arc, ``L1`` to ``A:1``, at 623.8, the pallet on board;
    - ``to_a_station``, SR-02 (initial charge 0.2) with 0.004 kWh: at 0 every vehicle is at the threshold and is sent
      to its station, 11 m away (§16.2); A-1 has 0.0003 kWh left before the 5 m arc ``A:base+`` to ``A:charge`` and
      fails at its end, 11.0.

    Each run ends with ``RunFailure("battery_depleted")`` at the drain that would go below zero, ``run.failed`` its last
    event and the only one. The diagnosis gives the instant, the vehicle, its mission (or none, for the move to the
    station, whose purpose is ``charging``), the arc, the level before the drain (the level the vehicle reported at its
    last arc's end), ``needed == consumption_by_meter x distance``, the distance and the planned route: the rest of the
    route the vehicle was given for its travel, from the arc's start, so no detour. No level is ever below zero and the
    failing drain is not applied; the mission is not concluded, the charge never starts."""
    config, at, mission, purpose, arc, distance, route, level, state = AC16[case]
    plant = plant_with(config, orders_of(config, *SR01_ROWS))
    invariants = PlantInvariants(plant)
    events = recorded(plant, DomainEvent)
    failure = fails(plant)
    env, diagnosis = plant.env, failure.diagnosis
    assert (failure.kind, diagnosis.time, env.now) == ("battery_depleted", approx(at), approx(at))
    assert env.failure is failure and invariants.checked > 0
    failed = [event for event in events if isinstance(event, RunFailed)]
    assert failed == [events[-1]] and failed[0].kind == "battery_depleted"

    (agv,) = [vehicle for vehicle in plant.fleet_of("A").vehicles if vehicle.id == "A-1"]
    detail = dict(diagnosis.detail or {})
    assert diagnosis.vehicles == ("A-1",) and diagnosis.missions == (() if mission is None else (mission,))
    assert (detail["cause"], detail["mission"], detail["purpose"]) == ("arc", mission, purpose)
    assert (detail["arc"], detail["distance"], detail["node"]) == (arc, distance, arc.split("->")[0])
    assert detail["needed"] == PER_METRE * distance and detail["level"] < detail["needed"]
    assert detail["level"] == pytest.approx(level, abs=1e-12)
    ends = [event for event in events if isinstance(event, AgvMoveEnded)]
    assert all(event.battery is not None and event.battery >= 0.0 for event in ends)
    last = [event for event in ends if event.agv == agv.id][-1]
    assert last.node == detail["node"] and last.battery == detail["level"] == agv.battery.level
    planned = [event for event in events if isinstance(event, AgvRouted) and event.agv == agv.id][-1].nodes
    assert tuple(detail["route"]) == route == tuple(planned[planned.index(detail["node"]) :])
    assert agv.state is state and (agv.pallet is not None) == (state is AGVState.LOADED_TRAVEL)
    if mission is None:
        assert agv.mission is None
        assert [(e.agv, e.station) for e in events if isinstance(e, ChargingReserved) and e.agv == agv.id] == [
            (agv.id, "station-A")
        ]
        assert not [event for event in events if isinstance(event, ChargingStarted)]
    else:
        assert agv.mission is not None and agv.mission.id == mission
        assert agv.mission.state is MissionState(state.name.lower())
        assert not [event for event in events if isinstance(event, MissionConcluded) and event.mission == mission]


# --- AC-17 (F-30, T-01 to T-03) --------------------------------------------------------------------------------------


def test_ac17_deadlock_and_a_long_yard_wait() -> None:
    """AC-17, F-30, R-06, T-01 to T-03.

    (a) Two vehicles head-on on a chain built by hand of three arcs, ``N0`` to ``N3``, with no way round, under
    ``WaitOnly``: A from ``N0`` to ``N3`` and B from ``N3`` to ``N0``. A reaches ``N2`` and B holds ``N3``; each needs
    the arc between them and the other's node: ``traffic.deadlock`` with the action ``unresolved`` and no victim, then
    ``RunFailure("deadlock")`` at that instant, whose diagnosis names both vehicles with what each holds and what its
    claim still needs, and no resolution attempt (``WaitOnly`` offers none: ``victims_tried == ()``).

    (b) SR-01 with two orders: the truck of order 1 (issued at 600) arrives at 2947.7, late; that of order 2 (issued at
    1200) arrives at 1200, its issue. Order 1 was assigned first, so order 2's truck waits in the yard behind the absent
    one (T-03): order 1's truck enters at its arrival and leaves at 3200, when order 2's truck enters, 2,000 s after its
    arrival. The run continues to its horizon with no failure, and ``yard_wait_mean`` holds the wait: the mean of 0 and
    2,000 s over two waits."""
    w = world(lambda env: line(env, 4), {"A": "N0", "B": "N3"}, policy=WaitOnly())
    steps = bounded(w.env, STEPS)  # a step cap besides the time bound (the world is activated)
    w.go("A", "N3")
    w.go("B", "N0")
    with pytest.raises(RunFailure) as caught:
        w.env.run(until=1000.0)
    assert 0 < steps[0] < STEPS
    failure = caught.value
    diagnosis = failure.diagnosis
    assert (failure.kind, diagnosis.time, w.env.now) == (
        "deadlock",
        approx(15.208333333333334),
        approx(15.208333333333334),
    )
    assert [(e.agvs, e.victim, e.action) for e in w.of(TrafficDeadlock)] == [(("A", "B"), None, "unresolved")]
    assert diagnosis.vehicles == ("A", "B")
    assert diagnosis.held == (("A", ("N2",)), ("B", ("N3",))) == tuple((name, tuple(w.held(name))) for name in "AB")
    assert diagnosis.requested == (("A", ("N2~N3", "N3")), ("B", ("N2~N3", "N2")))
    assert dict(diagnosis.detail or {}) == {"victims_tried": ()}

    config = sr01_config().replace("run.seed", SEED + 1)
    orders = [timed_order(1, 600.0, COMPOSITION, arrival=2947.7), timed_order(2, 1200.0, COMPOSITION, arrival=1200.0)]
    plant = plant_with(config, orders)
    invariants = PlantInvariants(plant)
    collectors = plant.attach_kpis()
    yard = recorded(plant, TruckYardArrived, TruckAdmitted)
    checked_run(plant, steps=STEPS)()
    assert plant.env.now == plant.horizon == 3600.0 and plant.env.failure is None and invariants.checked > 0
    first, second = order_by_id(plant, "order-1"), order_by_id(plant, "order-2")
    assert (first.assignment, second.assignment) == (1, 2)
    assert [(type(e).__name__, e.t, e.order) for e in yard] == [
        ("TruckYardArrived", approx(1200.0), "order-2"),
        ("TruckYardArrived", approx(2947.7), "order-1"),
        ("TruckAdmitted", approx(2947.7), "order-1"),
        ("TruckAdmitted", approx(3200.0), "order-2"),
    ]
    assert first.loading_end == approx(3200.0) == second.entered_at and second.completed
    wait = second.entered_at - second.actual_arrival
    assert wait == approx(2000.0)
    values = collectors.plant.scalar_values()
    assert values["yard_wait_count"] == 2.0 and values["yard_wait_mean"] == approx((0.0 + wait) / 2)


# --- AC-45 (R-03, F-21, design §5.5) ---------------------------------------------------------------------------------


class Tick(StrEnum):
    """The triggers of two scripted operations."""

    SUM = "sum"
    THIRD = "third"


class ConfirmThenRevoke:
    """A missions slot that, at the first pallet ready on a line, confirms an A mission of it by A-1 to the storage
    slot's first slot, then, asked again in the round, revokes it; then None, or, with `forever`, again and again. It
    records each answer with its instant in `answers`."""

    listens = frozenset({PlantTrigger.PALLET_READY})

    def __init__(self, *, forever: bool) -> None:
        self.forever = forever
        self.answers: list[tuple[float, str]] = []

    def decide(self, view: PlantView) -> Assign | Revoke | None:
        agv = view.fleet_of("A").vehicles[0]
        if agv.queue:
            self.answers.append((view.now, "revoke"))
            return Revoke(agv.queue[0])
        if self.answers and not self.forever:
            self.answers.append((view.now, "none"))
            return None
        (pallet,) = view.ready_pallets()
        self.answers.append((view.now, "assign"))
        return Assign(pallet, view.storage(pallet)[0], agv)


def test_ac45_instants_and_settling() -> None:
    """AC-45, R-03, F-21, design §5.5.

    (a) Two scripted operations end at ``0.1 + 0.2`` and at ``0.3`` s, each raising a trigger: two instants, ordered by
    their float values (0.3 first, then 0.30000000000000004), two rounds, never merged.

    (b) SR-01 with a warm-up of 1800 s and an observation of 600 s, so ``t_0`` = 1800 and ``t_1`` = 2400: order 1's
    truck is admitted at ``t_0`` and order 3 issued then, and both are measured (one yard wait, of 0 s; order 3 in the
    backlog at the window's end); order 2's truck would arrive and order 4 would be issued at ``t_1``: neither is
    processed.

    (c) A missions slot that confirms an A mission and revokes it in the same round, at 605, then answers None: the
    round settles, one ``mission.confirmed`` and one ``mission.revoked``, the pallet still on its stand, and the run
    goes on. One that does so for ever fails with ``RunFailure("stalled")`` at 605, at its first answer past
    ``max_round_decisions``, which is not applied."""
    config = sr01_config().replace("run.seed", SEED + 2)
    watching = Watching(frozenset(Tick))
    plant = plant_with(config, missions_ab=watching)
    env = plant.env

    def operation(steps: tuple[float, ...], trigger: Tick) -> Any:
        for step in steps:
            yield env.timeout(step)
        plant.coordinator.raise_trigger(trigger)

    env.process(operation((0.1, 0.2), Tick.SUM))
    env.process(operation((0.3,), Tick.THIRD))
    checked_run(plant, steps=STEPS, until=1.0)()
    assert 0.1 + 0.2 != 0.3
    assert watching.raised == [(0.3, "third", None), (0.1 + 0.2, "sum", None)]

    config = sr01_config().with_overrides({"run.warm_up": 1800, "run.observation_duration": 600, "run.seed": SEED + 3})
    plant = plant_with(config, orders_of(config, *SR01_ROWS))
    invariants = PlantInvariants(plant)
    collectors = plant.attach_kpis()
    yard = recorded(plant, TruckYardArrived, TruckAdmitted)
    checked_run(plant, steps=STEPS)()
    env = plant.env
    assert (env.warmup, plant.horizon, env.now, env.failure) == (1800.0, 2400.0, 2400.0, None)
    assert invariants.checked > 0
    assert [(type(e).__name__, e.t, e.order) for e in yard] == [
        ("TruckYardArrived", 1800.0, "order-1"),
        ("TruckAdmitted", 1800.0, "order-1"),
    ]
    assert [order.id for order in plant.orders()] == ["order-1", "order-2", "order-3"]
    assert order_by_id(plant, "order-3").issue == env.warmup and order_by_id(plant, "order-2").actual_arrival is None
    values = collectors.plant.scalar_values()
    assert (values["yard_wait_count"], values["yard_wait_mean"]) == (1.0, 0.0)
    assert values["backlog_not_past_deadline"] == 2.0  # orders 2 and 3, issued and not completed at t_1
    assert values["observed_duration"] == values["planned_duration"] == 600.0

    config = sr01_config().replace("run.seed", SEED + 4)
    slot = ConfirmThenRevoke(forever=False)
    plant = plant_with(config, orders_of(config, SR01_ROWS[0]), missions_ab=slot)
    invariants = PlantInvariants(plant)
    missions = recorded(plant, MissionConfirmed, MissionRevoked)
    checked_run(plant, steps=STEPS, until=700.0)()
    assert plant.env.failure is None and invariants.checked > 0
    answers = [answer for _, answer in slot.answers]
    instants = {t for t, _ in slot.answers}
    assert len(instants) == 1 and instants.pop() == approx(605.0)  # one round: a later pass asks again, gets None
    assert answers[:3] == ["assign", "revoke", "none"] and set(answers[3:]) <= {"none"}
    assert [(type(e).__name__, e.t) for e in missions] == [
        ("MissionConfirmed", approx(605.0)),
        ("MissionRevoked", approx(605.0)),
    ]
    (stand,) = plant.stands
    pallet = stand.positions[0].pallet
    assert pallet is not None and stand.positions[0].exit_reserved_by is None
    assert plant.fleet_of("A").vehicles[0].queue == ()

    slot = ConfirmThenRevoke(forever=True)
    plant = plant_with(config, orders_of(config, SR01_ROWS[0]), missions_ab=slot)
    failure = fails(plant, until=700.0)
    diagnosis = failure.diagnosis
    limit = plant.coordinator.max_round_decisions
    assert (failure.kind, diagnosis.time, diagnosis.slot) == ("stalled", approx(605.0), "missions_ab")
    assert dict(diagnosis.detail or {}) == {
        "coordinator": "coordinator",
        "decisions": limit + 1,
        "max_round_decisions": limit,
    }
    # the answer past the limit fails the round and is not applied: A-1's last confirmed mission was revoked
    assert [answer for _, answer in slot.answers] == ["assign", "revoke"] * (limit // 2) + ["assign"]
    instants = {t for t, _ in slot.answers}
    assert len(instants) == 1 and instants.pop() == approx(605.0) and plant.fleet_of("A").vehicles[0].queue == ()


# --- F-25: the plant's inputs of an invalid decision -----------------------------------------------------------------


def test_f25_a_b_mission_to_a_closed_column_carries_the_plant_inputs() -> None:
    """F-25, A-31, C-04. Order 1 of SR-01, [(S1, 4), (S2, 2)], holds ``area-0.0`` from 600; a missions slot answers a
    B mission of a pallet of S1 in the rack to (3, 10), whose column 10 is not open (A-31): the run fails
    ``invalid_decision``, rule ``wrong_position``, companion id A-31. Besides the generic inputs, the diagnosis gives
    the order (its id, its residual per SKU, its open and pick columns, 11 and 11, its ``drop_position`` (3, 11)), its
    area and its dock, no truck, and the vehicle's dedication, none."""
    config = sr01_config().replace("run.seed", SEED + 5)

    class Closed:
        listens = MISSIONS_AB_TRIGGERS

        def decide(self, view: PlantView) -> Assign | None:
            orders = view.orders()
            if not orders or orders[0].area is None:
                return None
            return Assign(pallet, orders[0].area.position(2, 9), view.fleet_of("B").vehicles[0])

    plant = plant_with(config, orders_of(config, SR01_ROWS[0]), missions_ab=Closed())
    rack = plant.racks[0]
    pallet = create_pallet(rack.slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    failure = fails(plant, until=700.0)
    diagnosis = failure.diagnosis
    area = plant.areas[0]
    assert (failure.kind, diagnosis.slot, diagnosis.rule, diagnosis.time) == (
        "invalid_decision",
        "missions_ab",
        "wrong_position",
        approx(600.0),
    )
    inputs = dict(diagnosis.inputs or {})
    assert (inputs["rule_id"], inputs["type"], inputs["pallet"], inputs["vehicle"]) == ("A-31", "B", pallet.id, "B-1")
    assert inputs["destination"] == area.position(2, 9).id
    assert (inputs["order"], dict(inputs["residual"])) == ("order-1", {"S1": 4, "S2": 2})
    assert (inputs["open_column"], inputs["pick_column"]) == (11, 11)
    assert inputs["drop_position"] == area.position(2, 10).id == "area-0.0/32"
    assert (inputs["area"], inputs["dock"], inputs["truck"]) == ("area-0.0", plant.docks[0].id, None)
    assert inputs["dedication"] is None
    assert "helpers" not in inputs


def test_f25_a_c_mission_names_the_truck_and_the_dedication() -> None:
    """F-25, F-03, A-33. Under dedicated management of fleet C, an order of 4 of S1 whose truck arrives at 1000: once
    C-1, dedicated to the truck by its first C mission, has picked (3, 11), a missions C slot answers a C mission of
    the pallet at (3, 10), whose column is not current (A-33). The inputs give the order the pallet is committed to, its
    residual 0, its pick column 11, no ``drop_position`` (every drop-off made), its area, its dock, its truck, and C-1's
    dedication to that truck."""
    config = sr01_config().with_overrides({"fleets.management_C": "dedicated", "run.seed": SEED + 6})
    nearest = AssignmentNearest()

    class Early:
        listens = MISSIONS_C_TRIGGERS

        def decide(self, view: PlantView) -> Assign | None:
            orders = view.orders()
            first = orders[0] if orders else None
            if first is None or first.truck is None or first.area is None:
                return None
            ahead, behind = first.area.position(2, 10), first.area.position(2, 9)
            free = view.free_vehicles(view.fleet_of("C"))
            if first.picked(ahead) and behind.pallet is not None and free:
                return Assign(behind.pallet, view.truck_position(first), free[0])
            return nearest.decide(view)

    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 4),), arrival=1000.0)], missions_c=Early())
    failure = fails(plant, until=1500.0)
    diagnosis = failure.diagnosis
    assert (failure.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", "missions_c", "column_not_current")
    inputs = dict(diagnosis.inputs or {})
    order = order_by_id(plant, "order-1")
    assert order.truck is not None and order.truck.id == "truck-order-1"
    assert (inputs["rule_id"], inputs["type"], inputs["vehicle"]) == ("A-33", "C", "C-1")
    assert (inputs["order"], dict(inputs["residual"]), inputs["pick_column"]) == ("order-1", {"S1": 0}, 11)
    assert (inputs["open_column"], inputs["drop_position"]) == (10, None)
    assert (inputs["area"], inputs["dock"], inputs["truck"]) == ("area-0.0", plant.docks[0].id, "truck-order-1")
    assert inputs["dedication"] == "truck-order-1"


# --- R-07, Review Focus 4 --------------------------------------------------------------------------------------------


def test_r07_an_exception_in_a_slot_is_not_a_run_failure() -> None:
    """R-07, Review Focus 4: a missions slot that raises ``KeyError`` (user code) at the first pallet ready ends the
    run with that ``KeyError``, not with a ``RunFailure``: no ``run.failed`` is emitted, the environment records no
    failure, and nothing was decided."""
    config = sr01_config().replace("run.seed", SEED + 7)

    class Faulty:
        listens = frozenset({PlantTrigger.PALLET_READY})

        def decide(self, view: PlantView) -> None:
            raise KeyError("S7")

    plant = plant_with(config, orders_of(config, SR01_ROWS[0]), missions_ab=Faulty())
    failed = recorded(plant, RunFailed, MissionConfirmed)
    with pytest.raises(KeyError, match="S7"):
        checked_run(plant, steps=STEPS, until=700.0)()
    assert plant.env.failure is None and failed == [] and plant.env.now == approx(605.0)


# --- R-08, R-09, W58: failed replications in an experiment ------------------------------------------------------------


WARM_UP = 300.0
"""The warm-up of ``plant_model.py`` (its ``WARM_UP``, which this module cannot import: the model imports the
``policies`` module beside it). ``plant.json`` holds the same value, or every build would refuse the environment's
warm-up."""


def plant_project(root: Path) -> Path:
    """A project at `root` for the model of ``plant_model.py``: the model and ``policies.py`` copied beside each other,
    a ``pyproject.toml`` whose bundle includes both, and ``plant.json``, SR-01 with a warm-up of :data:`WARM_UP` and
    an observation to 3600 s (the model's horizon)."""
    root.mkdir()
    here = Path(__file__).parent
    for name in ("plant_model.py", "policies.py"):
        shutil.copyfile(here / name, root / name)
    (root / "pyproject.toml").write_text('[tool.simulatte.bundle]\ninclude = ["plant_model.py", "policies.py"]\n')
    run = {"run.warm_up": WARM_UP, "run.observation_duration": 3600.0 - WARM_UP, "run.seed": SEED + 8}
    sr01_config().with_overrides(run).write(root / "plant.json")
    return root


@pytest.mark.timeout(240)
def test_r08_failed_replications_in_an_experiment(tmp_path: Path) -> None:
    """R-06 to R-09, W58, design §5.7, Review Focus 3, AC-34. ``plant_model.py`` run locally on one slot (one child
    process at a time), two replications of four configurations: SR-01; SR-01 with an undersized battery (0.0008 kWh,
    full at the start: A-1 fails on its way to its first pallet at 616.3, after the warm-up of 300 s); SR-01 whose
    demand raises a ``DemandError`` at its first issue; and SR-02's start (initial charge 0.2) with 0.004 kWh, where A-1
    fails on its way to its station at 11.0, before the warm-up.

    The report counts four failures, all ``battery_depleted``; each failed replication is missing with its kind, its
    instant, its KPIs over the window up to it and its diagnosis (the undersized battery's names the arc ``A:1->L1``
    and the 0.00025 kWh it needed). After the warm-up: ``observed_duration`` the instant less the
    warm-up, 316.3 s, ``planned_duration`` 3300 s. Before it the effective window is empty and no nominal duration is
    used: the plant's KPIs are exactly its counts, all 0, and the planned duration; no ``observed_duration``, mean,
    rate or share. The table's means are those of the completed replications only (the other configurations have
    none); the paired comparison against SR-01 says that failures removed two pairs of each battery configuration. The
    demand error is a replication in error with its message, of no kind and no diagnosis (R-07), and removes no
    pair."""
    from simulatte.execution.slots import SlotConfig
    from simulatte.execution.store import RunStore, _read
    from simulatte.experiments import run
    from simulatte.experiments.results import ExperimentReport

    counts = sorted(
        kpi.name for kpi in plant_with(sr01_config()).attach_kpis().plant.kpis if kpi.aggregation == "count"
    )
    root = plant_project(tmp_path / "project")
    early = {"energy__battery": "active", "energy__E_max": 0.004, "energy__initial_charge": 0.2}
    experiment = {
        "schema": 1,
        "name": "plant-failures",
        "model": "plant_model.py:build",
        "replications": {"count": 2},
        "configurations": {
            "explicit": [
                {"label": "sr01", "parameters": {}},
                {"label": "undersized", "parameters": {"energy__battery": "active", "energy__E_max": 0.0008}},
                {"label": "demand-error", "parameters": {"demand": "broken"}},
                {"label": "early", "parameters": early},
            ]
        },
    }
    path = root / "plant-failures.experiment.json"
    path.write_text(json.dumps(experiment))
    summary = run(path, project=root, slots=SlotConfig(local=1), timeout=240)
    assert summary["status"] == "completed"
    by_label = {item["label"]: item["counts"] for item in summary["configurations"]}
    assert [(by_label[label]["succeeded"], by_label[label]["failed"]) for label in by_label] == [
        (2, 0),
        (0, 2),
        (0, 2),
        (0, 2),
    ]
    with RunStore.open(root / ".simulatte") as store:
        report = ExperimentReport(store, summary["run_id"])
        assert report.failures() == {"battery_depleted": 4}
        # W82: the guide's exclusion of replications that stood still reads these per completed replication
        completed = store.replication_kpis(summary["run_id"])
        assert sorted(completed) == [(0, 0), (0, 1)]
        for kpis in completed.values():
            assert {"coordinator/traffic_wait_open_max", "coordinator/time_since_last_mission"} <= set(kpis)
        missing = report.missing()
        assert [(item.configuration, item.index) for item in missing] == [
            (configuration, index) for index in (0, 1) for configuration in (1, 2, 3)
        ]
        undersized, errors, before = missing[0::3], missing[1::3], missing[2::3]
        for item in undersized:
            assert (item.status, item.failure_kind, item.stopped_at) == ("failed", "battery_depleted", approx(616.3))
            kpis = dict(item.kpis or {})
            assert kpis["coordinator/observed_duration"] == approx(item.stopped_at - WARM_UP) == approx(316.3)
            assert kpis["coordinator/planned_duration"] == 3600.0 - WARM_UP
            diagnosis = dict(item.diagnosis or {})  # the failure's diagnosis, as the child stored it
            assert (diagnosis["time"], diagnosis["vehicles"], diagnosis["missions"]) == (
                approx(616.3),
                ["A-1"],
                ["mission-0"],
            )
            detail = diagnosis["detail"]
            assert (detail["cause"], detail["arc"], detail["needed"]) == ("arc", "A:1->L1", approx(0.00025))
        for item in before:  # Review Focus 3: a failure before the warm-up
            assert (item.status, item.failure_kind, item.stopped_at) == ("failed", "battery_depleted", approx(11.0))
            kpis = {name: value for name, value in (item.kpis or {}).items() if name.startswith("coordinator/")}
            assert kpis == {f"coordinator/{name}": 0.0 for name in counts} | {
                "coordinator/planned_duration": 3600.0 - WARM_UP
            }
        for item in errors:
            assert (item.status, item.failure_kind, item.stopped_at, item.kpis) == ("failed", None, None, None)
            assert item.diagnosis is None
        with store._transaction() as db:  # the error's context is kept with its attempt (R-07)
            details = [
                _read(row["details"])
                for row in db.execute(
                    "SELECT details FROM attempts WHERE id IN (?, ?)", tuple(item.attempt for item in errors)
                )
            ]
        assert len(details) == 2
        for detail in details:
            assert detail["code"] == "child_error" and "SKUs are known ('S9' is not a SKU" in detail["message"]

        rows = {(row.label, row.kpi): row for row in report.table(0.95)}
        sr01 = rows["sr01/base", "coordinator/observed_duration"]
        assert (sr01.n_succeeded, sr01.estimate.n, sr01.estimate.mean) == (2, 2, 3600.0 - WARM_UP)
        completed = rows["sr01/base", "coordinator/orders_completed"]
        assert (completed.estimate.n, completed.estimate.mean) == (2, 2.0)  # O_W = orders 1 and 2
        stays = rows["sr01/base", "coordinator/dock_stay_mean"].estimate
        assert stays.mean == approx((252.3 + 253.9 + 252.3) / 3)  # the trucks of orders 1 to 3, §16.1's run
        others = [row for (label, _), row in rows.items() if label != "sr01/base"]
        assert others and all(
            row.n_succeeded == 0 and row.estimate.n == 0 and row.estimate.mean is None for row in others
        )

        paired = {(row.label, row.kpi): row for row in report.paired("sr01/base", 0.95)}
        removed = {label: paired[label, "coordinator/observed_duration"].removed_by_failure for label, _ in paired}
        assert removed == {"undersized/base": 2, "demand-error/base": 0, "early/base": 2}
        assert paired["undersized/base", "coordinator/observed_duration"].paired.n == 0
