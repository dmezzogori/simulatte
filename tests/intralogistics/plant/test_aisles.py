"""W72: a rack aisle admits one vehicle at a time (companion G-38, G-36 as amended; design W72). Each service aisle is
one zone of capacity 1 with hold-back, the reservation controller derives no corridor over it, and the end aisles of a
transverse warehouse are two-lane. The gate of the ruling: SR-03A, SR-01 with two B vehicles and SR-01 with shared
management of A and B, each of which deadlocked under ``WaitOnly`` before W72 (at 443.4, 1374.4 and 2158.4), run to
their horizons with the test policies under ``WaitOnly`` and ``PlantInvariants`` after every event, within a cap of
SimPy steps; and the invariants' aisle check finds two vehicles in one aisle.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import pytest

from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.control import InvalidDecision
from simulatte.intralogistics.events import MissionConcluded, MissionConfirmed, TrafficWaitStarted
from simulatte.intralogistics.plant import Plant, build_plant, plant_environment
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.plant.policies import test_controller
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


def assert_ran_to_the_horizon(found: Run) -> None:
    plant = found.plant
    env = plant.env
    failed = [event for event in found.events if isinstance(event, RunFailed)]
    assert env.now == plant.horizon == 3600.0 and env.failure is None and failed == []
    assert found.steps < STEPS and found.invariants.checked == len(found.events)
    aisle_waits = [e for e in found.events if isinstance(e, TrafficWaitStarted) and "aisle:W0" in e.resources]
    assert aisle_waits  # the zone held vehicles out of an aisle


def test_sr03a_runs_to_its_horizon_under_wait_only() -> None:
    """SR-03A (seed 20261129) with the test policies under ``WaitOnly`` and the ten orders of :data:`SR03A_ROWS` runs
    to 3600 with no failure (before W72: ``deadlock`` at 443.4, AB-3 and AB-4 in aisle ``W0``). Orders 1 to 7 complete,
    each truck leaving 186.1 or 189.3 s after its arrival; orders 8 to 10 are issued and not complete. Each of the four
    AB vehicles concludes A and B missions, each C vehicle 21 C missions."""
    found = run(sr03a_config(), SR03A_ROWS)
    assert_ran_to_the_horizon(found)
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
    ("overrides", "vehicles"),
    [
        ({"fleets.N_B": 2, "network.parking_capacity.B": 2}, {"A-1": 30, "B-1": 15, "B-2": 15, "C-1": 18}),
        ({"fleets.management_AB": "shared"}, {"AB-1": 30, "AB-2": 30, "C-1": 18}),
    ],
    ids=["N_B=2", "shared"],
)
def test_sr01_variants_run_to_their_horizons_under_wait_only(
    overrides: dict[str, Any], vehicles: dict[str, int]
) -> None:
    """SR-01 with two B vehicles (and two places in parking B) and SR-01 with shared management of A and B, with the
    test policies under ``WaitOnly`` and SR-01's demand, run to 3600 with no failure (before W72: ``deadlock`` at
    1374.4 and 2158.4). Orders 1 to 3 complete at SR-01's instants, 2052.3, 2653.9 and 3252.3; the missions concluded
    by each vehicle are as listed."""
    found = run(sr01_config().with_overrides(overrides), SR01_ROWS)
    assert_ran_to_the_horizon(found)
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
