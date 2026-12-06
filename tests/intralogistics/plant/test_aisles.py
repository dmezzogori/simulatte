"""W72: a rack aisle admits one vehicle at a time (companion G-38, G-36 as amended; design W72). Each service aisle is
one zone of capacity 1 with hold-back, the reservation controller derives no corridor over it, and the end aisles of a
transverse warehouse are two-lane. The gate of the ruling: SR-03A, SR-01 with two B vehicles and SR-01 with shared
management of A and B, each of which deadlocked under ``WaitOnly`` before W72 (at 443.4, 1374.4 and 2158.4), run to
their horizons with the test policies under ``WaitOnly`` and ``PlantInvariants`` after every event, within a cap of
SimPy steps; and the invariants' aisle check finds two vehicles in one aisle. W72's second half (W77): the test
policies keep at most one active mission per rack aisle (``PlantView.held_aisles``), asked again at ``AISLE_LEFT``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
import simpy

from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.control import Assign, InvalidDecision
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    MissionConcluded,
    MissionConfirmed,
    MissionStateChanged,
    TrafficWaitStarted,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.plant import Plant, build_plant, plant_environment
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.control import PlantTrigger
from simulatte.intralogistics.plant.view import PlantView
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.plant.policies import AppointmentNearest, test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    PlantInvariants,
    approx,
    checked_run,
    fixed_demand,
    orders_of,
    sr01_config,
    sr03a_config,
)
from tests.intralogistics.plant.test_intake import invariants_of, move

STEPS = 100_000
"""The cap of SimPy steps of each run: SR-03A takes about 9,800, the SR-01 variants about 4,900."""

SR03A_ROWS = tuple((300.0 * n, (("S1", 4), ("S2", 2))) for n in range(1, 11))
"""SR-03A's demand of the gate (Task 44's probe, the acceptance record's "After Task 44"): ten orders issued every
300 s from 300 to 3000 s, each SR-01's composition, with SR-01's lead of 1200 s, allowance of 600 s and deviation 0."""


@dataclass
class Run:
    """One run: the plant, its invariants, the steps taken, its events and the type of each concluded mission."""

    plant: Plant
    invariants: PlantInvariants
    steps: int = 0
    events: list[DomainEvent] = field(default_factory=list)
    concluded: Counter[tuple[str, str]] = field(default_factory=Counter)  # (vehicle, mission type)


def run(config: PlantConfig, rows: Any) -> Run:
    """`config` with ``test_controller`` (``WaitOnly``) and the fixed demand of `rows`, ``PlantInvariants`` after every
    event, to the horizon within :data:`STEPS`."""
    env = plant_environment(config)
    controller = test_controller(config)
    assert isinstance(controller.traffic, WaitOnly)
    plant = build_plant(env, config, controller=controller, demand=fixed_demand(orders_of(config, *rows)))
    found = Run(plant, PlantInvariants(plant))
    kinds: dict[str, str] = {}

    def on(event: DomainEvent) -> None:
        found.events.append(event)
        if isinstance(event, MissionConfirmed):
            origin = event.origin
            kinds[event.mission] = "A" if origin.startswith("stand") else "B" if origin.startswith("rack") else "C"
        elif isinstance(event, MissionConcluded):
            found.concluded[(event.agv, kinds[event.mission])] += 1

    env.bus.subscribe(on, "*")
    found.steps = checked_run(plant, steps=STEPS)()
    return found


def assert_ran_to_the_horizon(found: Run) -> int:
    """The run reached 3600 with no failure and the invariants checked every event; the number of traffic waits for
    an aisle zone, which W77's rule of the test policies makes rare (before W77, every gate had waits on ``aisle:W0``).
    """
    plant = found.plant
    env = plant.env
    failed = [event for event in found.events if isinstance(event, RunFailed)]
    assert env.now == plant.horizon == 3600.0 and env.failure is None and failed == []
    assert found.steps < STEPS and found.invariants.checked == len(found.events)
    waits = [e for e in found.events if isinstance(e, TrafficWaitStarted)]
    return sum(1 for e in waits if any(resource.startswith("aisle:") for resource in e.resources))


def test_sr03a_runs_to_its_horizon_under_wait_only() -> None:
    """SR-03A (seed 20261129) with the test policies under ``WaitOnly`` and the ten orders of :data:`SR03A_ROWS` runs
    to 3600 with no failure (before W72: ``deadlock`` at 443.4, AB-3 and AB-4 in aisle ``W0``). Orders 1 to 7 complete,
    each truck leaving 186.1 or 189.3 s after its arrival; orders 8 to 10 are issued and not complete. Each of the four
    AB vehicles concludes A and B missions, each C vehicle 21 C missions. With W77's rule, 3 traffic waits are for an
    aisle zone (52 without it)."""
    found = run(sr03a_config(), SR03A_ROWS)
    assert assert_ran_to_the_horizon(found) == 3
    orders = found.plant.orders()
    assert len(orders) == 10
    assert [order.completed for order in orders] == [True] * 7 + [False] * 3
    ends = [1686.1, 1989.3, 2286.1, 2589.3, 2886.1, 3189.3, 3486.1]
    assert [order.loading_end for order in orders[:7]] == [approx(t) for t in ends]
    ab = ("AB-1", "AB-2", "AB-3", "AB-4")
    kinds = {agv: {kind for (vehicle, kind) in found.concluded if vehicle == agv} for agv in ab}
    assert kinds == dict.fromkeys(ab, {"A", "B"})
    assert (found.concluded[("C-1", "C")], found.concluded[("C-2", "C")]) == (21, 21)


@pytest.mark.parametrize(
    ("overrides", "vehicles", "aisle_waits"),
    [
        ({"fleets.N_B": 2, "network.parking_capacity.B": 2}, {"A-1": 30, "B-1": 15, "B-2": 15, "C-1": 18}, 0),
        ({"fleets.management_AB": "shared"}, {"AB-1": 33, "AB-2": 27, "C-1": 18}, 5),
    ],
    ids=["N_B=2", "shared"],
)
def test_sr01_variants_run_to_their_horizons_under_wait_only(
    overrides: dict[str, Any], vehicles: dict[str, int], aisle_waits: int
) -> None:
    """SR-01 with two B vehicles (and two places in parking B) and SR-01 with shared management of A and B, with the
    test policies under ``WaitOnly`` and SR-01's demand, run to 3600 with no failure (before W72: ``deadlock`` at
    1374.4 and 2158.4). Orders 1 to 3 complete at SR-01's instants, 2052.3, 2653.9 and 3252.3; the missions concluded
    by each vehicle and the traffic waits for an aisle zone are as listed (W77's rule: shared, 33 and 27 missions for
    30 and 30, and 5 aisle waits for 15; ``N_B = 2``, 0 aisle waits for 18)."""
    found = run(sr01_config().with_overrides(overrides), SR01_ROWS)
    assert assert_ran_to_the_horizon(found) == aisle_waits
    orders = found.plant.orders()
    assert [order.completed for order in orders] == [True, True, True, False, False]
    assert [order.loading_end for order in orders[:3]] == [approx(2052.3), approx(2653.9), approx(3252.3)]
    per_vehicle: Counter[str] = Counter()
    for (agv, _), count in found.concluded.items():
        per_vehicle[agv] += count
    assert dict(per_vehicle) == vehicles


def test_the_aisle_check_finds_two_vehicles_in_one_aisle() -> None:
    """``PlantInvariants`` (W72): a vehicle moving onto a node of an aisle's zone while another stands in it raises;
    one that waits outside it, on the junction, and enters once the other has left, passes."""
    _, invariants = invariants_of()
    move(invariants, "A-1", ("A:1", "W0:in", "W0:0"))
    with pytest.raises(AssertionError, match="two vehicles in an aisle zone"):
        move(invariants, "B-1", ("B:4", "W0:out"))

    _, invariants = invariants_of()
    move(invariants, "A-1", ("A:1", "W0:in", "W0:0"))
    move(invariants, "B-1", ("B:3", "B:4"))  # waits on the junction
    move(invariants, "A-1", ("W0:0", "W0:in", "A:1"))
    move(invariants, "B-1", ("B:4", "W0:out", "W0:5"))


def test_no_vehicle_rests_on_a_node_of_an_aisle() -> None:
    """W72 with W56 (G-36 as amended): every node of an aisle's zone is a service node, the accesses ``W0:in`` and
    ``W0:out`` of SR-01's longitudinal aisle included (the rack's service nodes are its zone's nodes), so that no
    vehicle rests in the aisle and holds it to the horizon: a rest move to ``W0:out`` is refused
    ``target_is_service_node``. The fleets' service nodes, with the stations of all three, are the network's."""
    config = sr01_config()
    env = plant_environment(config)
    plant = build_plant(env, config, controller=test_controller(config), demand=fixed_demand([]))
    env.activate()
    aisle = {member for member in plant.network.zones["aisle:W0"]["members"] if isinstance(member, str)}
    assert {"W0:in", "W0:out"} < aisle <= plant.network.service_nodes
    assert {node.id for node in plant.racks[0].service_nodes()} == aisle
    found = {node.id for fleet in plant.fleets.values() for node in fleet.service_nodes}
    assert found == plant.network.service_nodes
    fleet = plant.fleets["B"]
    (target,) = [node for node in fleet.graph.nodes if node.id == "W0:out"]
    with pytest.raises(InvalidDecision, match="target_is_service_node"):
        fleet.send(fleet.vehicles[0], target, "rest")


# --- W72's second half (W77): the test policies keep one active mission per rack aisle -----------------------------


class AisleLeftSpy:
    """A missions A and B slot that listens to ``AISLE_LEFT`` only and records, at each ask, the instant, the subjects
    of the raised ``AISLE_LEFT`` and the aisles held for A-1 and for B-1; it decides nothing."""

    listens = frozenset({PlantTrigger.AISLE_LEFT})

    def __init__(self) -> None:
        self.asked: list[tuple[float, frozenset[object], frozenset[str], frozenset[str]]] = []

    def decide(self, view: PlantView) -> None:
        a, b = view.fleet_of("A").vehicles[0], view.fleet_of("B").vehicles[0]
        subjects = frozenset(subject for trigger, subject in view.raised() if trigger is PlantTrigger.AISLE_LEFT)
        self.asked.append((view.now, subjects, view.held_aisles(a), view.held_aisles(b)))


def test_an_aisle_is_held_by_a_vehicle_in_it_an_a_mission_until_concluded_and_a_b_mission_until_picked_up() -> None:
    """W77, W72's second half, a rule of the reference policies (``PlantView.held_aisles``): SR-01's one aisle
    ``aisle:W0`` is held for B-1 while A-1 is in it or A-1's A mission is not concluded, from its confirmation with A-1
    at its parking to its drop-off, and for A-1 while B-1 is in it or B-1's B mission has not picked its pallet up; a B
    mission on its loaded travel out of the aisle holds nothing. ``AISLE_LEFT``, subject the zone's id, is raised at
    each departure from a node of the zone to a node outside it, and at no other departure; at that ask the vehicle that
    left is out of the aisle (its motion goes out of it). A vehicle never holds an aisle for itself."""
    config = sr01_config().replace("run.seed", 9950400)
    spy = AisleLeftSpy()
    env = plant_environment(config)
    plant = build_plant(
        env,
        config,
        controller=test_controller(config, missions_ab=spy),
        demand=fixed_demand(orders_of(config, SR01_ROWS[0])),
    )
    view = plant.coordinator.view
    rack = plant.racks[0]
    stock = create_pallet(rack.slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    target = rack.slot(1, 0, "left", 1)
    a, b = plant.fleets["A"].vehicles[0], plant.fleets["B"].vehicles[0]
    aisle = frozenset({"aisle:W0"})
    members = {member for member in plant.network.zones["aisle:W0"]["members"] if isinstance(member, str)}
    samples: list[tuple[float, str, str, str | None, str | None, frozenset[str], frozenset[str]]] = []
    missions: list[Mission] = []

    def sample(event: Any) -> None:
        if missions and isinstance(event, (MissionStateChanged, MissionConcluded, AgvMoveStarted)):
            states = [m.state.value for m in missions] + ["-"] * (2 - len(missions))
            samples.append(
                (
                    float(event.t),
                    states[0],
                    states[1],
                    view.vehicle_aisle(a),
                    view.vehicle_aisle(b),
                    view.held_aisles(a),
                    view.held_aisles(b),
                )
            )

    departures: list[AgvMoveStarted] = []
    env.bus.subscribe(departures.append, (AgvMoveStarted,))
    env.bus.subscribe(sample, "*")

    def script() -> Iterator[simpy.Event]:
        while not view.ready_pallets():
            yield env.timeout(1.0)
        (ready,) = view.ready_pallets()
        missions.append(plant.fleets["A"].assign(ready, target, a))
        assert (view.held_aisles(b), view.held_aisles(a), view.vehicle_aisle(a)) == (aisle, frozenset(), None)
        yield env.timeout(625.0 - env.now)
        (order,) = plant.orders()
        missions.append(plant.fleets["B"].assign(stock, view.drop_position(order), b))
        assert view.held_aisles(a) == aisle and view.vehicle_aisle(b) is None

    env.process(script())
    checked_run(plant, steps=STEPS, until=800.0)()
    assert env.failure is None
    a_mission, b_mission = missions
    assert a_mission.concluded_at is not None and b_mission.picked_up_at is not None
    assert b_mission.concluded_at is not None

    # held for B-1: by the A mission until it is concluded, wherever A-1 is, then by A-1 while it is in the aisle
    for _, a_state, _, a_in, _, _, held_b in samples:
        assert held_b == (aisle if a_state not in ("concluded", "revoked") or a_in is not None else frozenset())
    assert any(a_in is None and a_state == "loaded_travel" for _, a_state, _, a_in, *_ in samples)
    # held for A-1: by the B mission until its pick-up, wherever B-1 is, then by B-1 while it is in the aisle
    for _, _, b_state, _, b_in, held_a, _ in samples:
        to_pick = b_state in ("confirmed", "unloaded_travel", "picking_up")
        assert held_a == (aisle if to_pick or b_in is not None else frozenset())
    assert any(
        b_in is None and b_state == "loaded_travel" and not held_a for _, _, b_state, _, b_in, held_a, _ in samples
    )

    # AISLE_LEFT at each departure out of the zone, and only there
    out = sorted((float(e.t), e.agv) for e in departures if e.from_node in members and e.to_node not in members)
    inside = [e for e in departures if e.from_node in members and e.to_node in members]
    assert [agv for _, agv in out] == ["A-1", "B-1"] and inside
    assert [(t, subjects) for t, subjects, _, _ in spy.asked] == [(approx(t), {"aisle:W0"}) for t, _ in out]
    (a_left, b_left) = (asked for asked in spy.asked)
    assert a_left[3] == frozenset()  # A-1 is out of the aisle from its departure: nothing holds it for B-1
    assert b_left[2] == frozenset()


def test_the_test_policies_give_no_second_mission_into_a_held_aisle_until_it_is_left() -> None:
    """W77 (W72's second half) with ``AppointmentNearest``: in SR-01, at 631.9, A-1 is given its second A mission into
    ``rack-W0`` and B-1, free, is not given order 1's first B mission, whose pallet is in the same aisle (``W0`` is held
    for it); the slot passes over the request and B-1's first mission is confirmed at an instant at which
    ``AISLE_LEFT`` was raised for ``aisle:W0``, when nothing holds the aisle for it. No answer of the slot up to 1100
    names a rack slot in an aisle held for the vehicle it names."""
    asked: list[tuple[float, frozenset[str], frozenset[str], object]] = []
    into_held: list[Assign] = []

    class Recording(AppointmentNearest):
        def decide(self, view: PlantView) -> Assign | None:
            answer = super().decide(view)
            b = view.fleet_of("B").vehicles[0]
            raised = frozenset(str(subject) for trigger, subject in view.raised() if trigger is PlantTrigger.AISLE_LEFT)
            asked.append((view.now, raised, view.held_aisles(b), answer))
            if isinstance(answer, Assign):
                rack_side = answer.destination if view.aisle_of(answer.destination) else answer.pallet.holder
                assert rack_side is not None
                if view.aisle_of(rack_side) in view.held_aisles(answer.agv):
                    into_held.append(answer)
            return answer

    config = sr01_config()
    env = plant_environment(config)
    plant = build_plant(
        env,
        config,
        controller=test_controller(config, missions_ab=Recording()),
        demand=fixed_demand(orders_of(config, *SR01_ROWS)),
    )
    checked_run(plant, steps=STEPS, until=1100.0)()
    assert env.failure is None
    assigned = [(t, raised, held, answer) for t, raised, held, answer in asked if isinstance(answer, Assign)]
    at_6319 = [answer for t, _, _, answer in assigned if t == approx(631.9)]
    assert [(answer.agv.id, answer.destination.holder.id) for answer in at_6319] == [("A-1", "rack-W0")]
    held_then = [held for t, _, held, answer in asked if t == approx(631.9) and answer is None]
    assert held_then and set(held_then) == {frozenset({"aisle:W0"})}
    (first_b, *_) = [entry for entry in assigned if entry[3].agv.id == "B-1"]
    t, raised, held, _ = first_b
    assert t > 631.9 and raised == {"aisle:W0"} and held == frozenset()
    assert len(assigned) == 12 and into_held == []  # order 1's six A and six B missions, none into a held aisle


def test_the_aisle_rule_switch_applies_to_the_default_slot_only() -> None:
    """``test_controller``'s `aisle_rule` switches W77's rule of its own ``AppointmentNearest``, on by default;
    passing it false with a `missions_ab` override, which it would not reach, is a ``TypeError``."""
    config = sr01_config()
    assert isinstance(test_controller(config).missions_ab, AppointmentNearest)
    assert test_controller(config).missions_ab.aisle_rule is True
    assert test_controller(config, aisle_rule=False).missions_ab.aisle_rule is False
    with pytest.raises(TypeError, match="aisle_rule=False"):
        test_controller(config, aisle_rule=False, missions_ab=AppointmentNearest())
