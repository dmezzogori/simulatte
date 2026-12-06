"""SR-01 with the test policies (companion §16.1; plan 3b Task 43): the gate of design §11 row 3, and order 1 against
its chronology, derived by hand before any plant code (`fixtures/sr01_order1_chronology.json`, the acceptance record's
"SR-01 order 1 chronology").

The fixture numbers pallets and A and B missions from 1; the generic ids count from 0 (``pallet-0``, ``mission-0``):
the comparison maps them and leaves the fixture as derived.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from simulatte.events import DomainEvent, RunFailed
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.events import (
    AgvStateChanged,
    MissionConfirmed,
    MissionStateChanged,
    PalletCreated,
    ServicePhase,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
    TruckDeparted,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.plant import (
    AreaFreed,
    BatchAssigned,
    BatchCompleted,
    ColumnDone,
    ColumnOpened,
    OrderAssigned,
    OrderCompleted,
    OrderIssued,
    OrderReleased,
    Plant,
    ProductionStarted,
    TruckAdmitted,
    TruckYardArrived,
    build_plant,
    mission_type,
    plant_environment,
)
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
"""The cap of SimPy steps of an SR-01 run with the test policies: it takes about 4,300."""

FIXTURE = Path(__file__).parent / "fixtures" / "sr01_order1_chronology.json"


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


@dataclass
class Recorded:
    """What one run of SR-01 recorded: the plant, its invariants, the steps taken, the missions by id, the events of
    the plant and the generic layer that the chronology names, and the mission of each traffic wait."""

    plant: Plant
    invariants: PlantInvariants
    steps: int = 0
    missions: dict[str, Mission] = field(default_factory=dict)
    events: list[DomainEvent] = field(default_factory=list)
    waits: list[tuple[str, str, float, tuple[str, ...]]] = field(default_factory=list)  # kind, mission, t, resources


def run_sr01(trace: Path | None = None, *, aisle_rule: bool = True) -> Recorded:
    """SR-01 with ``test_controller`` (W77's aisle rule on unless `aisle_rule` is false) and the fixed demand of
    §16.1, ``PlantInvariants`` after every event, bounded by :data:`STEPS`; with `trace`, a full trace recorded there
    and closed."""
    config = sr01_config()
    env = plant_environment(config)
    controller = test_controller(config, aisle_rule=aisle_rule)
    plant = build_plant(env, config, controller=controller, demand=fixed_demand(orders_of(config, *SR01_ROWS)))
    if trace is not None:
        TraceRecorder(env, trace)
    found = Recorded(plant, PlantInvariants(plant))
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
    """The gate of design §11 row 3 (§16.1): SR-01 with ``test_controller``, W77's aisle rule on, and the fixed demand
    runs to 3600 s with ``PlantInvariants`` (C-04, C-07, A-11, T-04, the lanes and the aisles) after every event and no
    failure. The rule moves order 1's missions but not the orders' completion times, which are pinned here (addendum
    of 2026-12-06, 20:15). Orders 1 and 2 complete
    (T-07), their trucks leaving before 3600; orders 3 to 5 wait for an area (the areas are saturated, §16.1): each is
    assigned after its release, once an area is freed (A-13). 30 pallets are requested; every pallet created is on a
    stand, in a rack, on a vehicle, in staging, in a truck or left with one (C-07); the trace holds the 5 orders."""
    path = tmp_path / "sr01.simtrace"
    found = run_sr01(path)
    plant, env = found.plant, found.plant.env
    failed = [event for event in found.events if isinstance(event, RunFailed)]
    assert env.now == plant.horizon == 3600.0 and env.failure is None and failed == []
    assert found.steps < STEPS and found.invariants.checked == len(found.events) > 10_000

    orders = plant.orders()
    assert [order.id for order in orders] == [f"order-{n}" for n in range(1, 6)]
    first, second, third, fourth, fifth = orders
    assert first.completed and second.completed
    assert first.loading_end == approx(2052.3) and second.loading_end == approx(2653.9)
    assert [order.entered_at for order in (first, second)] == [1800.0, 2400.0]
    # T-01: a truck arrives at its actual arrival before the horizon; orders 4 and 5 arrive at or after it
    assert [order.actual_arrival for order in orders] == [1800.0, 2400.0, 3000.0, None, None]
    # §16.1: orders 1 and 2 get an area at their release, orders 3 to 5 wait for one
    assert [order.assigned_at for order in (first, second)] == [600.0, 1200.0]
    assert [order.assigned_at for order in (third, fourth, fifth)] == [approx(2023.3), approx(2626.5), approx(3223.3)]
    assert all(order.assigned_at > order.release for order in (third, fourth, fifth))
    assert [order.area.id for order in orders if order.area is not None] == ["area-0.0", "area-0.1"] * 2 + ["area-0.0"]
    # order 3 has its area from 2023.3 and its truck from 3000: it completes too, before its deadline
    assert third.completed and third.loading_end == approx(3252.3) and third.deadline == 3600.0
    assert not fourth.completed and not fifth.completed and plant.coordinator.view.orders() == (fourth, fifth)
    departed = [(e.t, e.truck) for e in found.events if isinstance(e, TruckDeparted)]
    assert departed == [(approx(t), f"truck-order-{n}") for n, t in ((1, 2052.3), (2, 2653.9), (3, 3252.3))]

    # C-07: every pallet created is accounted for
    assert sum(order.quantity for order in orders) == 30
    created = Counter(e.sku for e in found.events if isinstance(e, PalletCreated))
    assert created == Counter({"S1": 20, "S2": 10})  # §16.1: every requested pallet is produced before 3600
    assert +(found.invariants.departed) == Counter({"S1": 12, "S2": 6})
    held: Counter[str] = Counter()
    trucks = [dock.truck for dock in plant.docks if dock.truck is not None]
    for holder in (*plant.stands, *plant.racks, *plant.areas, *trucks):
        held.update(p.pallet.sku.id for p in holder.positions if p.pallet is not None)
    held.update(agv.pallet.sku.id for f in plant.fleets.values() for agv in f.vehicles if agv.pallet is not None)
    assert held + found.invariants.departed == created

    issued = [e.payload["order"] for e in Trace.open(path).events() if e.type == "order.issued"]
    assert issued == [f"order-{n}" for n in range(1, 6)]


# --- order 1 against its chronology ---------------------------------------------------------------------------------


ARRIVALS = ("picking_up", "dropping_off", "leaving")
"""The mission states whose ``mission.state_changed`` the chronology names: the arrivals at the service nodes (no lock
is contended in order 1, so each is the start of its service) and the start of a C mission's travel out."""


def _shifted(ident: str) -> str:
    """The fixture's id of a generic id counted from 0: ``pallet-0`` is the fixture's ``pallet-1``."""
    prefix, _, number = ident.rpartition("-")
    return f"{prefix}-{int(number) + 1}"


def observed(found: Recorded, labels: dict[str, str]) -> dict[tuple[str, str], list[float]]:
    """The instants of the run's events under the fixture's labels and subjects (`labels` maps each run mission id to
    its fixture label): the order, production and area events of order 1, the missions' instants and arrivals, the
    truck's phases, the waits by the mission that waits, order 1's columns and area, and the trucks."""
    seen: dict[tuple[str, str], list[float]] = {}

    def add(label: str, subject: str, t: float) -> None:
        seen.setdefault((label, subject), []).append(float(t))

    started = 0
    for e in found.events:
        if isinstance(e, OrderIssued):
            add("order.issued", e.order, e.t)
        elif isinstance(e, OrderReleased):
            add("order.released", e.order, e.t)
        elif isinstance(e, OrderAssigned):
            add("area.assigned", e.order, e.t)
        elif isinstance(e, BatchAssigned):
            add("batch.assigned", e.batch, e.t)
        elif isinstance(e, BatchCompleted):
            add("batch.completed", e.batch, e.t)
        elif isinstance(e, ProductionStarted):
            started += 1
            add("production.started", f"pallet-{started}", e.t)  # one line: the pallets in production order
        elif isinstance(e, PalletCreated):
            add("pallet.created", _shifted(e.pallet), e.t)
        elif isinstance(e, MissionStateChanged) and e.mission in labels and e.state in ARRIVALS:
            add(f"mission.{e.state}", labels[e.mission], e.t)
        elif isinstance(e, ServicePhase) and e.mission in labels and e.phase == "base" and e.holder.startswith("truck"):
            add("truck.travel_in_ended", labels[e.mission], e.t)
        elif isinstance(e, TruckYardArrived):
            add("truck.arrived", f"truck-{e.order}", e.t)
        elif isinstance(e, TruckAdmitted):
            add("truck.admitted", e.truck, e.t)
        elif isinstance(e, ColumnOpened) and e.order == "order-1":
            add("column.opened", f"{e.area}/{e.column}", e.t)
        elif isinstance(e, ColumnDone) and e.order == "order-1":
            add("column.done", f"{e.area}/{e.column}", e.t)
        elif isinstance(e, AreaFreed) and e.order == "order-1":
            add("area.freed", e.area, e.t)
        elif isinstance(e, TruckDeparted):
            add("truck.departed", e.truck, e.t)
        elif isinstance(e, OrderCompleted):
            add("order.completed", e.order, e.t)
    for kind, mission, t, _ in found.waits:
        if mission in labels:
            add(f"traffic.wait_{kind}", labels[mission], t)
    for mission_id, label in labels.items():
        mission = found.missions[mission_id]
        add("mission.confirmed", label, mission.confirmed_at)
        add("mission.started", label, mission.started_at)
        add("mission.picked_up", label, mission.picked_up_at)
        add("mission.placed", label, mission.dropped_off_at)
        add("mission.concluded", label, mission.concluded_at)
    return seen


def test_sr01_order_1_matches_the_chronology() -> None:
    """AC-55's reference, ahead of plan 3c's Task 47: SR-01's order 1 under the test policies against the chronology
    derived by hand (P3-D11). Every one of its 171 events (the order, production, area and truck events; each A, B
    and C mission's confirmation, start, arrival at its origin, pick-up end, arrival at its destination, drop-off end,
    leaving and conclusion; the truck's travel in; the waits; the columns opened and done; the area freed; the
    departure and the completion) happens at the derived instant within the fixture's tolerance, once; the missions
    carry the derived vehicles, pallets, positions and (A, B) ids; and the counts agree (T-01 to T-07, A-13, A-33).
    The test policies run with W77's aisle rule off: the hand derivation has no such rule, and the fixture is never set
    to a run (addendum of 2026-12-06, 20:15; with the rule, B1 is confirmed at 760.3 for 631.9)."""
    chronology = json.loads(FIXTURE.read_text())
    tolerance = chronology["tolerance"]
    assert len(chronology["events"]) == 171
    found = run_sr01(aisle_rule=False)
    assert found.plant.env.failure is None

    # the missions of order 1: by type and fixture pallet, as derived
    by_key = {(mission_type(m.origin), _shifted(m.pallet.id)): m for m in found.missions.values()}
    labels: dict[str, str] = {}
    for label, derived in chronology["missions"].items():
        mission = by_key[(derived["type"], derived["pallet"])]
        labels[mission.id] = label
        assert (mission.agv.id, mission.origin.id, mission.destination.id) == (
            derived["vehicle"],
            derived["origin"],
            derived["destination"],
        ), label
        assert (mission.origin.node.id, mission.destination.node.id) == (
            derived["origin_node"],
            derived["destination_node"],
        ), label
        if derived["generic_id"] is not None:
            assert mission.id == f"mission-{int(derived['generic_id'].rpartition('-')[2]) - 1}", label
    # open point 5: the C missions' ids are not derived; the independent review's (from 1) are these, from 0
    assert [m for m, label in labels.items() if label.startswith("C")] == [
        f"mission-{n}" for n in (24, 27, 30, 32, 34, 35)
    ]

    seen = observed(found, labels)
    for event in chronology["events"]:
        key = (event["event"], event["subject"])
        times = seen.get(key, [])
        assert times == [pytest.approx(event["time"], abs=tolerance)], (key, times)
    derived_keys = {(event["event"], event["subject"]) for event in chronology["events"]}
    columns = {f"area-0.0/{column}" for column in range(1, 12)}
    order_1 = {"order-1", "order-1/S1", "order-1/S2", "truck-order-1", "area-0.0", *columns, *labels.values()}
    assert {key for key in seen if key not in derived_keys and key[1] in order_1} == set()

    # the counts of order 1
    counts = chronology["counts"]
    kinds = Counter(derived["type"] for derived in chronology["missions"].values())
    assert (kinds["A"], kinds["B"], kinds["C"]) == (counts["missions_A"], counts["missions_B"], counts["missions_C"])
    waits = [w for w in found.waits if w[0] == "started" and w[1] in labels]
    assert len(waits) == counts["traffic_waits"]
    lanes = {lane.zone.id for area in found.plant.areas for lane in area.lanes()}
    assert sum(1 for w in waits if lanes & set(w[3])) == counts["lane_waits"]
    own = [found.missions[mission_id] for mission_id in labels]

    def during(agv: str, t: float) -> bool:  # while a mission of order 1 of `agv` is under way
        return any(m.agv.id == agv and m.started_at <= t <= m.concluded_at for m in own)

    operational = [
        e
        for e in found.events
        if isinstance(e, AgvStateChanged) and e.state == AGVState.OPERATIONAL_WAIT.name and during(e.agv, e.t)
    ]
    assert len(operational) == counts["operational_waits"]
    stuck = [e for e in found.events if isinstance(e, TrafficWaitStuck) and during(e.agv, e.t)]
    assert len(stuck) == counts["stuck_waits"]
    first = found.plant.orders()[0]
    assert first.entered_at is not None and first.actual_arrival is not None
    assert first.entered_at - first.actual_arrival == counts["yard_wait"]
    (departure,) = [e for e in found.events if isinstance(e, TruckDeparted) and e.truck == "truck-order-1"]
    assert len(departure.pallets) == counts["truck_pallets"] == first.quantity
    assert sorted(map(_shifted, departure.pallets)) == sorted(f"pallet-{n}" for n in range(1, counts["pallets"] + 1))
