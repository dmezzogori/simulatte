"""The small reference plant (``sr01_config()``) with the test policies and its five fixed orders, run to its horizon.
:func:`run_sr01` also serves the comparison of order 1 with its chronology (``test_chronology.py``) and the
determinism tests (``test_determinism.py``).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.events import (
    MissionConfirmed,
    PalletCreated,
    TrafficReleased,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TruckDeparted,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.plant import (
    Plant,
    PlantCollectors,
    build_plant,
    plant_environment,
)
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.control import PlantController
from simulatte.intralogistics.plant.demand import DemandFactory
from simulatte.trace import Trace, TraceRecorder
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    PlantInvariants,
    checked_run,
    fixed_demand,
    orders_of,
    sr01_config,
)

STEPS = 100_000
"""The cap of SimPy steps of a run of the small reference plant with the test policies: it takes about 5,700."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


@dataclass
class Recorded:
    """What one run of the small reference plant recorded: the plant, its invariants, the steps taken, the missions by
    id, every event in the order of emission, the mission of each traffic wait, and the plant's collectors when they
    were attached."""

    plant: Plant
    invariants: PlantInvariants
    steps: int = 0
    collectors: PlantCollectors | None = None
    missions: dict[str, Mission] = field(default_factory=dict)
    events: list[DomainEvent] = field(default_factory=list)
    waits: list[tuple[str, str, float, tuple[str, ...]]] = field(default_factory=list)  # kind, mission, t, resources


def run_sr01(
    trace: Path | None = None,
    *,
    aisle_rule: bool = True,
    kpis: bool = False,
    digest: bool = False,
    config: PlantConfig | None = None,
    controller: PlantController | None = None,
    demand: DemandFactory | None = None,
) -> Recorded:
    """The small reference plant (or `config`, that plant with some values changed) with `controller` (by default
    ``test_controller``, which keeps one active mission per rack aisle unless `aisle_rule` is false) and `demand` (by
    default the plant's five fixed orders),
    ``PlantInvariants`` after every event, to the horizon, bounded by :data:`STEPS`; with `trace`, a full trace
    recorded there and closed; with `kpis`, the plant's KPIs attached (``Plant.attach_kpis``); with `digest`, the
    semantic digest enabled."""
    config = sr01_config() if config is None else config
    env = plant_environment(config)
    if controller is None:
        controller = test_controller(config, aisle_rule=aisle_rule)
    if demand is None:
        demand = fixed_demand(orders_of(config, *SR01_ROWS))
    plant = build_plant(env, config, controller=controller, demand=demand)
    if digest:
        env.enable_digest()
    if trace is not None:
        TraceRecorder(env, trace)
    found = Recorded(plant, PlantInvariants(plant))
    if kpis:
        found.collectors = plant.attach_kpis()
    vehicles = {agv.id: agv for fleet in plant.fleets.values() for agv in fleet.vehicles}

    def confirmed(event: MissionConfirmed) -> None:
        agv = vehicles[event.agv]
        found.missions[event.mission] = next(m for m in agv.queue if m.id == event.mission)

    def waited(event: TrafficWaitStarted | TrafficWaitEnded) -> None:
        mission = vehicles[event.agv].mission
        kind = "started" if isinstance(event, TrafficWaitStarted) else "ended"
        resources = tuple(event.resources) if isinstance(event, TrafficWaitStarted) else ()
        found.waits.append((kind, "" if mission is None else mission.id, float(event.t), resources))

    env.bus.subscribe(confirmed, (MissionConfirmed,))
    env.bus.subscribe(waited, (TrafficWaitStarted, TrafficWaitEnded))
    env.bus.subscribe(found.events.append, "*")
    found.steps = checked_run(plant, steps=STEPS)()
    if trace is not None:
        env.close()
    return found


def test_sr01_runs_to_its_horizon_with_test_policies(tmp_path: Path) -> None:
    """The small reference plant with ``test_controller``, one active mission per rack aisle, and the fixed demand
    runs to 3600 s with ``PlantInvariants`` (commitments, conservation, one assignment per order, one truck per dock,
    the lanes and the aisles) after every event and no failure. The aisle rule moves order 1's missions but not the
    orders' completion times, which are pinned here. Orders 1 and 2 complete, and each truck leaves when its last
    pallet is loaded, before 3600; orders 3 to 5 wait for an area, since the plant's two areas are held: each is
    assigned after its release, once an area is freed by its order's last pick-up. 30 pallets are requested; every
    pallet created is on a stand, in a rack, on a vehicle, in staging, in a truck or left with one (conservation); the
    trace holds the 5 orders."""
    path = tmp_path / "sr01.simtrace"
    found = run_sr01(path)
    plant, env = found.plant, found.plant.env
    failed = [event for event in found.events if isinstance(event, RunFailed)]
    assert env.now == plant.horizon == 3600.0 and env.failure is None and failed == []
    assert found.steps < STEPS and found.invariants.checked == len(found.events)
    # the size of the run, releases left out: a vehicle with a body lets go of several resources in one release
    assert sum(not isinstance(event, TrafficReleased) for event in found.events) > 7_500

    orders = plant.orders()
    assert [order.id for order in orders] == [f"order-{n}" for n in range(1, 6)]
    first, second, third, fourth, fifth = orders
    assert first.completed and second.completed
    assert first.loading_end == approx(2052.3) and second.loading_end == approx(2653.9)
    assert [order.entered_at for order in (first, second)] == [1800.0, 2400.0]
    # a truck arrives at its actual arrival when that is before the horizon; those of orders 4 and 5 are not
    assert [order.actual_arrival for order in orders] == [1800.0, 2400.0, 3000.0, None, None]
    # orders 1 and 2 get an area at their release, orders 3 to 5 wait for one
    assert [order.assigned_at for order in (first, second)] == [600.0, 1200.0]
    assert [order.assigned_at for order in (third, fourth, fifth)] == [approx(2023.3), approx(2626.5), approx(3223.3)]
    assert all(order.assigned_at > order.release for order in (third, fourth, fifth))
    assert [order.area.id for order in orders if order.area is not None] == ["area-0.0", "area-0.1"] * 2 + ["area-0.0"]
    # order 3 has its area from 2023.3 and its truck from 3000: it completes too, before its deadline
    assert third.completed and third.loading_end == approx(3252.3) and third.deadline == 3600.0
    assert not fourth.completed and not fifth.completed and plant.coordinator.view.orders() == (fourth, fifth)
    departed = [(e.t, e.truck) for e in found.events if isinstance(e, TruckDeparted)]
    assert departed == [(approx(t), f"truck-order-{n}") for n, t in ((1, 2052.3), (2, 2653.9), (3, 3252.3))]

    # conservation: every pallet created is accounted for
    assert sum(order.quantity for order in orders) == 30
    created = Counter(e.sku for e in found.events if isinstance(e, PalletCreated))
    assert created == Counter({"S1": 20, "S2": 10})  # every requested pallet is produced before 3600
    assert +(found.invariants.departed) == Counter({"S1": 12, "S2": 6})
    held: Counter[str] = Counter()
    trucks = [dock.truck for dock in plant.docks if dock.truck is not None]
    for holder in (*plant.stands, *plant.racks, *plant.areas, *trucks):
        held.update(p.pallet.sku.id for p in holder.positions if p.pallet is not None)
    held.update(agv.pallet.sku.id for f in plant.fleets.values() for agv in f.vehicles if agv.pallet is not None)
    assert held + found.invariants.departed == created

    issued = [e.payload["order"] for e in Trace.open(path).events() if e.type == "order.issued"]
    assert issued == [f"order-{n}" for n in range(1, 6)]
