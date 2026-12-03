"""Tests of 0.18.0's charger choice of ``FleetCoordinator``, kept unchanged from ``test_charging.py`` at the base of
Task 15 while the old layer exists (plan 1c, Task 16; acceptance record, Task 16): Task 15 restated them on
``View.energy`` and ``ThresholdThenFull``, and once Task 16 moved the examples and collectors off ``FleetCoordinator``
no other test covers the coordinator's estimate for a profile without limits, so that the suite keeps its coverage floor
until Task 18 deletes this module with ``FleetCoordinator`` and ``Warehouse``. Fixture, helpers and bodies are copied
verbatim."""

from __future__ import annotations

from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.fleet import FleetCoordinator
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.warehouse import Warehouse

from tests.intralogistics.traffic_support import declare


@pytest.fixture
def env() -> Environment:
    return Environment()


# ── Charger choice by route cost (spec §10.4) ─────────────────────────


class Plain:
    """A profile without limits: 2 m/s."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance / 2.0


def _charger_fleet(
    env: Environment, nodes: list[Node], arcs: list[Arc], stations: list[str], profile: object, **options: Any
) -> tuple[FleetCoordinator, AGV, list[ChargingStation]]:
    """A fleet of one AGV on the first of `nodes` (battery 100, one unit of energy per metre) with a charger on each
    node named in `stations`, in that order; `options` go to the ``AGVType``. The graph is declared on the layout of
    `env`, which is prepared."""
    world = declare(env, LayoutGraph(nodes, arcs))
    kind = AGVType(
        name="t",
        speed_profile=profile,  # ty: ignore[invalid-argument-type]
        battery_capacity=100.0,
        weight_capacity=10.0,
        volume_capacity=1.0,
        **options,
    )
    agv = AGV(env=env, agv_type=kind, initial_node=world.ref(nodes[0].id))
    sku = SKU(id="A", weight=1.0, volume=0.1)
    warehouse = Warehouse(
        env=env,
        name="W",
        input_bays=[world.ref(nodes[0].id)],
        output_bays=[world.ref(nodes[0].id)],
        n_slots=1,
        products=[sku],
        pick_time=1.0,
        put_time=1.0,
    )
    chargers = [ChargingStation(env=env, name=f"CS-{name}", node=world.ref(name), n_slots=1) for name in stations]
    fleet = FleetCoordinator(
        env=env,
        graph=world.graph,
        fleet=[agv],
        warehouses=[warehouse],
        charging_stations=chargers,
        default_metrics=False,
    )
    env.layout.prepare()
    return fleet, agv, chargers


@pytest.mark.parametrize("profile", [Plain(), TrapezoidalProfile(2.0, 1.0, 1.0)], ids=["no-limits", "limits"])
def test_the_reachable_charger_estimate_sums_the_route_arc_lengths(env: Environment, profile: object) -> None:
    """``A -- B`` has an explicit length of 12 m over a 10 m chord, ``B -- C`` its 10 m chord: the estimate is 22, not
    the 20 of the chords."""
    a, b, c = Node("A", 0.0, 0.0), Node("B", 10.0, 0.0), Node("C", 20.0, 0.0)
    fleet, agv, (station,) = _charger_fleet(env, [a, b, c], [Arc(a, b, length=12.0), Arc(b, c)], ["C"], profile)
    agv.battery.level = 21.9
    assert fleet._find_reachable_charger(agv) is None
    agv.battery.level = 22.0
    assert fleet._find_reachable_charger(agv) is station


def test_the_reachable_charger_estimate_reads_the_level_now(env: Environment) -> None:
    """After 100 s idle at 0.1 the level now is 20, though 30 was last accounted: a charger 25 m away is out of
    reach."""
    a, c = Node("A", 0.0, 0.0), Node("C", 25.0, 0.0)
    fleet, agv, (station,) = _charger_fleet(env, [a, c], [Arc(a, c)], ["C"], Plain(), idle_power=0.1)
    agv.battery.level = 30.0
    assert fleet._find_reachable_charger(agv) is station
    env.run(until=100.0)
    assert agv.battery.level == 30.0 and agv.battery_level_now() == 20.0
    assert fleet._find_reachable_charger(agv) is None


def test_an_arc_longer_than_its_chord_changes_the_charger_and_the_bay(env: Environment) -> None:
    """``N`` is 10 m away by its chord but 30 m along its arc; ``F`` is 20 m away. The chord ranking of the warehouse's
    helpers picks ``N``; the coordinator ranks by the default router's cost, the arc lengths, and picks ``F``."""
    a, near, far = Node("A", 0.0, 0.0), Node("N", 10.0, 0.0), Node("F", 0.0, 20.0)
    fleet, agv, (on_near, on_far) = _charger_fleet(
        env, [a, near, far], [Arc(a, near, length=30.0), Arc(a, far)], ["N", "F"], Plain()
    )
    a, near, far = ({node.id: node for node in fleet.graph.nodes}[name] for name in ("A", "N", "F"))  # canonical
    assert fleet._find_nearest_charger(agv) is on_far
    assert fleet._find_reachable_charger(agv) is on_far
    assert fleet.best_bay(agv, [near, far]) is far
    (warehouse,) = fleet.warehouses
    assert warehouse._nearest_bay(a, [near, far], fleet.graph) is near
