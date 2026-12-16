"""Storage and A missions: a pallet goes from its line's stand to a free rack slot, which the mission reserves.

The missions are decided by the test policies ``AppointmentNearest`` and ``NearestSlotFirst`` (`policies.py`), which
choose for the small reference plant (``sr01_config()``) what the reference policies choose.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from enum import StrEnum
from typing import Any

import pytest
import simpy

from simulatte.failures import RunFailure
from simulatte.intralogistics.control import Assign, InvalidDecision
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    MissionConcluded,
    MissionConfirmed,
    MissionStateChanged,
)
from simulatte.intralogistics.fleet import MissionRules
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, Position, PositionState, create_pallet
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    MISSIONS_AB_TRIGGERS,
    Plant,
    PlantTrigger,
    PlantView,
    ProductionStarted,
    build_plant,
    plant_environment,
)
from simulatte.intralogistics.plant.config import PlantConfig
from tests.intralogistics.plant.policies import test_controller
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
SEED = 9950040
"""The first seed of this module's runs (test_production holds 9950000 to 9950014, test_round 9950015 to 9950039)."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


def plant_of(config: PlantConfig, orders: Any = (), **slots: Any) -> Plant:
    env = plant_environment(config)
    return build_plant(env, config, controller=test_controller(config, **slots), demand=fixed_demand(list(orders)))


class Stored:
    """An area assignment slot that records the subjects of ``PALLET_STORED`` with the time, and decides nothing."""

    listens: frozenset[StrEnum] = AREA_ASSIGNMENT_TRIGGERS

    def __init__(self) -> None:
        self.stored: list[tuple[float, str]] = []

    def decide(self, view: PlantView) -> None:
        for trigger, subject in view.raised():
            entry = (view.now, getattr(subject, "id", subject))
            if trigger is PlantTrigger.PALLET_STORED and entry not in self.stored:  # asked again in the same round
                self.stored.append(entry)


class Missions:
    """The missions of a run in confirmation order, with the state of each destination seen at each change of the
    mission until its conclusion, and the pallet's warehouse entry at the confirmation and at the conclusion."""

    def __init__(self, plant: Plant) -> None:
        self.plant = plant
        self.missions: list[Mission] = []
        self.by_id: dict[str, Mission] = {}
        self.states: dict[str, list[tuple[str, PositionState]]] = {}
        self.entries: dict[str, list[float | None]] = {}
        plant.env.bus.subscribe(self, (MissionConfirmed, MissionStateChanged, MissionConcluded))

    def __call__(self, event: Any) -> None:
        view = self.plant.coordinator.view
        if isinstance(event, MissionConfirmed):
            agv = next(a for f in self.plant.fleets.values() for a in f.vehicles if a.id == event.agv)
            mission = next(m for m in (*agv.queue, agv.mission) if m is not None and m.id == event.mission)
            self.missions.append(mission)
            self.by_id[mission.id] = mission
            self.states[mission.id] = []
            self.entries[mission.id] = [view.entered_at(mission.pallet)]
        mission = self.by_id[event.mission]
        label = event.state if isinstance(event, MissionStateChanged) else type(event).__name__
        self.states[mission.id].append((label, mission.destination.state))
        if isinstance(event, MissionConcluded):
            self.entries[mission.id].append(view.entered_at(mission.pallet))


# --- the small reference plant: order 1 into the racks -------------------------------------------------------------


def test_order_1_of_the_small_plant_is_stored() -> None:
    """The small reference plant's order 1 with ``AppointmentNearest`` and ``NearestSlotFirst``. Each of its six pallets
    is carried by A-1 from the line's stand to the free slot of least nominal time (``W0:0`` level 0, both sides, then
    ``W0:1``, ``W0:2``; ties by index), one mission at a time, each confirmed when A-1 is free; the slot is reserved
    from the confirmation to the end of the base drop-off, then occupied, and the pallet's warehouse entry is set then
    and ``PALLET_STORED`` raised; the line starts its next pallet at each pick-up end. The first A mission keeps the
    times derived by hand in ``test_chronology.py``: confirmed 605, on board 620.3, placed and concluded 631.9."""
    config = sr01_config().replace("run.seed", SEED)
    spy = Stored()
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), area_assignment=spy)
    invariants = PlantInvariants(plant)
    missions = Missions(plant)
    started: list[ProductionStarted] = []
    plant.env.bus.subscribe(started.append, (ProductionStarted,))
    checked_run(plant, steps=STEPS, until=1000.0)()
    assert plant.env.failure is None and invariants.checked > 0

    done = missions.missions
    a = plant.fleets["A"].vehicles[0]
    assert [(m.agv, m.pallet.id, m.origin.id, m.destination.id) for m in done] == [
        (a, f"pallet-{n}", "stand-L1/0", f"rack-W0/{2 * n}") for n in range(6)
    ]
    first = done[0]
    assert (first.confirmed_at, first.picked_up_at, first.dropped_off_at, first.concluded_at) == (
        approx(605.0),
        approx(620.3),
        approx(631.9),
        approx(631.9),
    )
    for previous, mission in zip(done, done[1:]):
        assert mission.confirmed_at == previous.concluded_at  # A-1 is free with the next pallet ready
    for mission in done:
        seen = missions.states[mission.id]
        assert seen[0] == ("MissionConfirmed", PositionState.RESERVED)
        labels = [label for label, _ in seen]
        placed = labels.index("concluded")  # the end of the base drop-off: at level 0 the mission concludes there
        assert labels[placed - 1] == "dropping_off" and labels[-1] == "MissionConcluded"
        assert all(state is PositionState.RESERVED for _, state in seen[:placed]), seen
        assert all(state is PositionState.OCCUPIED for _, state in seen[placed:]), seen
        assert missions.entries[mission.id] == [None, mission.dropped_off_at]
        assert mission.destination.pallet is mission.pallet
    assert spy.stored == [(m.dropped_off_at, m.pallet.id) for m in done]
    # the next pallet starts at the end of each pick-up (the S2 batch's first at the end of S1's last)
    assert [event.t for event in started] == [approx(t) for t in (600.0, *(m.picked_up_at for m in done[:5]))]
    assert plant.lines[0].state == "free" and {b.state for b in plant.coordinator.batches()} == {"completed"}
    assert len(plant.coordinator.view.free_slots()) == 24 - 6


# --- no free slot: the pallet waits on its line --------------------------------------------------------------------


@pytest.mark.parametrize("aisle_rule", [False, True], ids=["rule-off", "rule-on"])
def test_a_pallet_waits_on_its_line_for_a_free_slot(aisle_rule: bool) -> None:
    """A rack of two slots (``N_x`` = ``N_y`` = 1, ``R`` 1, one level) and an order of three pallets. The third waits on
    its stand, and its line waits with it (no production starts), until a scripted B pick-up frees a slot
    (``POSITION_FREED``, 721.9). With the test policy's rule of one active mission per rack aisle off, its A mission is
    confirmed at that instant, to that slot. With the rule on, the aisle is held for A-1 while B-1 is in it, and the A
    mission is confirmed when B-1 leaves the aisle (``AISLE_LEFT``, 721.9 + sqrt(2.4) = 723.449). The B mission is
    confirmed under the generic rules (no order holds the area), then fleet B gets the plant's rules back, which raise
    ``AISLE_LEFT``."""
    config = sr01_config().with_overrides(
        {
            "warehouse.N_x": 1,
            "warehouse.N_y": 1,
            "warehouse.rack_span_positions": 1,
            "warehouse.n_levels": 1,
            "run.seed": SEED + 1,
        }
    )
    plant = plant_of(
        config, orders_of(config, (600.0, (("S1", 3),))), aisle_rule=aisle_rule, area_assignment=IdleSlot()
    )  # no B mission
    (rack,) = plant.racks
    assert rack.capacity == 2
    env = plant.env
    invariants = PlantInvariants(plant)
    missions = Missions(plant)
    started: list[ProductionStarted] = []
    env.bus.subscribe(started.append, (ProductionStarted,))
    departures: list[AgvMoveStarted] = []
    env.bus.subscribe(departures.append, (AgvMoveStarted,))
    fleet_b = plant.fleets["B"]
    rules = fleet_b.rules
    line = plant.lines[0]
    waiting: list[tuple[float, str, int]] = []
    taken: list[Mission] = []

    def script() -> Iterator[simpy.Event]:
        while any(position.pallet is None for position in rack.positions) or line.pallet is None:
            yield env.timeout(1.0)
        waiting.append((float(env.now), line.state, len(started)))
        yield env.timeout(50.0)  # the third pallet still waits
        waiting.append((float(env.now), line.state, len(started)))
        pallet = rack.positions[0].pallet
        assert pallet is not None
        fleet_b.rules = MissionRules()  # the scripted B mission that frees a slot, into an area with no order
        taken.append(fleet_b.assign(pallet, plant.areas[0].position(2, 10), fleet_b.vehicles[0]))
        fleet_b.rules = rules  # the plant's rules again: B-1's departures are told to the plant

    env.process(script())
    checked_run(plant, steps=STEPS, until=1000.0)()
    assert env.failure is None and invariants.checked > 0
    (b_mission,) = taken
    a_missions = [m for m in missions.missions if m is not b_mission]
    assert [(m.pallet.id, m.destination.id) for m in a_missions] == [
        ("pallet-0", "rack-W0/0"),
        ("pallet-1", "rack-W0/1"),
        ("pallet-2", "rack-W0/0"),
    ]
    (start, state, count), (later, state_later, count_later) = waiting
    assert (state, state_later) == ("awaiting_pickup", "awaiting_pickup") and count == count_later == 3
    third = a_missions[2]
    assert b_mission.picked_up_at == approx(721.9) and third.confirmed_at > later
    if not aisle_rule:
        assert third.confirmed_at == approx(b_mission.picked_up_at)
    else:  # one mission per aisle: at B-1's departure out of the aisle's zone after its pick-up
        aisle = {member for member in plant.network.zones["aisle:W0"]["members"] if isinstance(member, str)}
        left = [
            e.t
            for e in departures
            if e.agv == "B-1" and e.from_node in aisle and e.to_node not in aisle and e.t >= b_mission.picked_up_at
        ]
        # B-1 picks up at W0:0 and goes on to W0:out: 0.6 m from rest at 0.5 m/s^2 with its claims ahead granted, so
        # it does not brake and the leg takes sqrt(2 * 0.6 / 0.5) s
        nodes = {node.id: node for node in fleet_b.graph.nodes}
        assert fleet_b.graph.path_length([nodes["W0:0"], nodes["W0:out"]]) == approx(0.6)
        assert third.confirmed_at == approx(left[0])
        assert left[0] == approx(b_mission.picked_up_at + math.sqrt(2 * 0.6 / 0.5))
    assert third.pallet.created_at < start  # ready before both slots were full, and kept waiting
    picked = (600.0, a_missions[0].picked_up_at, a_missions[1].picked_up_at)
    assert [event.t for event in started] == [approx(t) for t in picked]


# --- what an A mission may be: a rack slot as destination, a vehicle of fleet A ------------------------------------


def ready_plant(seed: int) -> tuple[Plant, Pallet]:
    """The small reference plant with order 1 and a missions slot that decides nothing, run to 610: the first pallet
    waits on the stand."""
    config = sr01_config().replace("run.seed", seed)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=IdleSlot())
    checked_run(plant, steps=STEPS, until=610.0)()
    (pallet,) = plant.coordinator.view.ready_pallets()
    return plant, pallet


def test_a_direct_a_mission_to_a_staging_position_is_refused() -> None:
    """The plant's rules hold for every command, not only for a slot's answer: ``fleet_of("A").assign`` of a pallet on a
    line to a staging position, from user code outside any round, raises ``InvalidDecision`` with ``not_a_rack_slot``
    and nothing changes."""
    plant, pallet = ready_plant(SEED + 2)
    env = plant.env
    before = env.entities.snapshot()
    confirmed: list[MissionConfirmed] = []
    env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    fleet = plant.coordinator.fleet_of("A")
    with pytest.raises(InvalidDecision) as caught:
        fleet.assign(pallet, plant.areas[0].position(2, 10), fleet.vehicles[0])
    assert caught.value.rule == "not_a_rack_slot"
    assert env.entities.snapshot() == before and confirmed == []
    assert pallet.holder is plant.stands[0].position and pallet.holder.exit_reserved_by is None
    assert plant.areas[0].position(2, 10).state is PositionState.FREE and fleet.vehicles[0].queue == ()


def test_an_a_mission_by_a_b_vehicle_is_wrong_fleet() -> None:
    """Under separate management a B vehicle given an A mission (its type lifts and serves stands and
    racks, so ``compatible`` accepts it) is refused ``wrong_fleet``; a C vehicle, whose type serves neither, is
    refused ``incompatible`` first."""
    plant, pallet = ready_plant(SEED + 3)
    env = plant.env
    before = env.entities.snapshot()
    slot = plant.racks[0].positions[0]
    for key, rule in (("B", "wrong_fleet"), ("C", "incompatible")):
        fleet = plant.fleets[key]
        with pytest.raises(InvalidDecision) as caught:
            fleet.assign(pallet, slot, fleet.vehicles[0])
        assert caught.value.rule == rule
    assert env.entities.snapshot() == before
    mission = plant.fleets["A"].assign(pallet, slot, plant.fleets["A"].vehicles[0])  # its own fleet: confirmed
    assert slot.state is PositionState.RESERVED and mission.destination is slot


# --- the storage helper's answers are validated as the storage slot's ---------------------------------------------


class FirstSlot:
    """A storage slot that always proposes the first slot of the first rack, free or not."""

    def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]:
        return (view.racks()[0].positions[0],)


class EveryAsk:
    """A missions slot that, at each ask while a pallet is ready, asks the storage slot for it and answers an A mission
    to its first answer by the first vehicle of fleet A, whether or not it has one already (the second asks in the
    same round)."""

    listens: frozenset[StrEnum] = MISSIONS_AB_TRIGGERS

    def __init__(self) -> None:
        self.answered = 0

    def decide(self, view: PlantView) -> Assign | None:
        ready = view.ready_pallets()
        if not ready or self.answered >= 2:
            return None
        self.answered += 1
        slots = view.storage(ready[0])
        return Assign(ready[0], slots[0], view.fleet_of("A").vehicles[0])


def test_a_storage_answer_reserved_in_the_same_round_fails_as_the_storage_slots() -> None:
    """The missions slot applies an A mission to the storage slot's answer; asked again in the round, the storage slot
    proposes the same slot, now reserved: the run fails with slot ``storage`` and rule ``not_a_free_slot`` (with the
    rule's id and the helper's answers in the inputs), not with the mission's rule, and the first mission stays
    applied."""
    config = sr01_config().replace("run.seed", SEED + 4)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), storage=FirstSlot(), missions_ab=EveryAsk())
    confirmed: list[MissionConfirmed] = []
    plant.env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule, diagnosis.time) == (
        "invalid_decision",
        "storage",
        "not_a_free_slot",
        approx(605.0),
    )
    assert diagnosis.decision is None
    assert str(failed.value) == (  # the message gives what the helper answered, not None
        "invalid_decision: the slot storage answered [rack-W0/0]: not_a_free_slot: the storage slot answered "
        "rack-W0/0, which is reserved"
    )
    inputs = dict(diagnosis.inputs or {})
    assert inputs["rule_id"] == "F-24"
    assert [dict(asked) for asked in inputs["helpers"]] == [
        {"slot": "storage", "subject": "pallet-0", "answers": ("rack-W0/0",)},
        {"slot": "storage", "subject": "pallet-0", "answers": ("rack-W0/0",)},
    ]
    assert [(e.mission, e.pallet, e.destination) for e in confirmed] == [("mission-0", "pallet-0", "rack-W0/0")]
    assert plant.racks[0].positions[0].state is PositionState.RESERVED


def test_storage_answers_are_checked() -> None:
    """A storage answer that is not a rack slot, or that repeats a slot, is ``not_a_free_slot``; a controller
    without a storage slot proposes nothing."""
    config = sr01_config().replace("run.seed", SEED + 5)

    class Repeating:
        def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]:
            free = view.free_slots()[0]
            return (free, free)

    class Staging:
        def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]:
            return (plant.areas[0].position(0, 0),)

    for storage, words in ((Repeating(), "twice"), (Staging(), "not a rack slot")):
        plant = plant_of(config, storage=storage, missions_ab=IdleSlot())
        pallet = create_pallet(plant.stands[0].position, plant.coordinator.skus["S1"])
        with pytest.raises(InvalidDecision, match=words) as caught:
            plant.coordinator.view.storage(pallet)
        assert (caught.value.rule, caught.value.slot) == ("not_a_free_slot", "storage")
    plant = plant_of(config, storage=None, retrieval=None, uses_helpers=False, missions_ab=IdleSlot())
    pallet = create_pallet(plant.stands[0].position, plant.coordinator.skus["S1"])
    assert plant.coordinator.view.storage(pallet) == ()
