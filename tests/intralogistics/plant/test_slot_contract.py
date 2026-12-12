"""The slot contract of the plant (companion F-22 to F-25, F-33, D-72; design §6.4, W27; plan 3b Task 44; acceptance
AC-37, AC-41): what each slot may decide, what a decision changes, the refusals of objects that are not the plant's, the
``Wait`` answers, what the view does not show, and the rules that hold under free flow."""

from __future__ import annotations

import random
import types
from collections import deque
from collections.abc import Callable, Collection, Iterator, Mapping
from decimal import Decimal
from enum import Enum, StrEnum
from fractions import Fraction
from typing import Any

import pytest
import simpy

from simulatte.events import DomainEvent
from simulatte.failures import RunFailure
from simulatte.intralogistics.control import (
    Assign,
    Charge,
    InvalidDecision,
    ReplacePallet,
    Revoke,
    Send,
    Stay,
    Trigger,
    Wait,
)
from simulatte.intralogistics.events import (
    AgvStateChanged,
    ChargingLeft,
    ChargingRequested,
    ChargingStarted,
    DecisionApplied,
    TrafficWaitStarted,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, PositionState, create_pallet
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    CHARGING_TRIGGERS,
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    PLANT_RULE_IDS,
    REFERENCE_POLICIES,
    REST_TRIGGERS,
    AssignArea,
    DemandTrace,
    Dist,
    Order,
    Plant,
    PlantConfig,
    PlantTrigger,
    PlantView,
    ShippingOrder,
    build_plant,
    plant_environment,
    policy,
)
from simulatte.intralogistics.policies import NearestParking, ThresholdThenFull
from tests.intralogistics.plant.policies import ReleaseFirstFree, test_controller
from tests.intralogistics.plant.support import (
    DrawnDemand,
    PlantInvariants,
    approx,
    checked_run,
    plant_with,
    recorded,
    sr01_config,
    sr02_config,
    timed_order,
)

STEPS = 200_000
SEED = 9950320
"""The first seed of this module's runs (test_management holds 9950310 to 9950319)."""


def contract_config(seed: int) -> Any:
    """SR-02 with every vehicle at 0.9, so that the charging policy sends none to charge."""
    return sr02_config().with_overrides({"energy.initial_charge": 0.9, "run.seed": seed})


ROWS = [timed_order(1, 600.0, (("S1", 2),), arrival=650.0)]
"""One order of two S1 pallets, issued at 600, its truck at the dock from 650."""


def stock(plant: Plant) -> list[Pallet]:
    """Two S1 pallets in rack 0's second span, away from the slots the A missions take first."""
    rack = plant.racks[0]
    return [create_pallet(rack.slot(1, place, "right", 0), plant.coordinator.skus["S1"]) for place in (2, 1)]


def other_plant() -> tuple[Plant, Mission]:
    """A second plant of the same configuration, activated, with an A mission of its own confirmed."""
    plant = plant_with(contract_config(SEED + 19), [])
    plant.env.activate()
    pallet = create_pallet(plant.stands[0].position, plant.coordinator.skus["S1"])
    mission = plant.fleets["A"].assign(pallet, plant.racks[0].slot(0, 0, "left", 0), plant.fleets["A"].vehicles[0])
    return plant, mission


# --- AC-41: what each decision changes ------------------------------------------------------------------------------


class Contract:
    """A barrier slot of the contract test: from `at` it answers each of `answers` (functions of the view) in turn,
    then defers to `fallback` (or None); before `at` it defers to `fallback` and, once, answers ``Wait(until=at)``.
    Each answer is recorded in `log`, with the entity registry's snapshot before it once `registry` is set."""

    def __init__(
        self,
        name: str,
        listens: frozenset[StrEnum],
        at: float,
        answers: list[Callable[[PlantView], Any]],
        log: list[dict[str, Any]],
        fallback: Any = None,
    ) -> None:
        self.name, self.at, self.answers, self.log, self.fallback = name, at, list(answers), log, fallback
        self.listens = listens | frozenset({Trigger.TIMER})
        self.waiting = False
        self.registry: Any = None  # the plant environment's entity registry, set once the plant is built

    def decide(self, view: PlantView) -> Any:
        if view.now >= self.at and self.answers:
            answer = self.answers.pop(0)(view)
            before = None if self.registry is None else self.registry.snapshot()
            self.log.append({"slot": self.name, "answer": answer, "before": before})
            return answer
        if view.now < self.at and not self.waiting:
            self.waiting = True
            return Wait(until=self.at)
        return None if self.fallback is None else self.fallback.decide(view)


def node(view: PlantView, ident: str) -> Any:
    """The resolved node `ident` of the plant's network."""
    return next(candidate for candidate in view.fleet_of("A").graph.nodes if candidate.id == ident)


def changed(before: dict[str, Any], after: dict[str, Any]) -> set[str]:
    return {ident for ident in before.keys() | after.keys() if before.get(ident) != after.get(ident)}


def test_ac41_each_slot_decides_only_what_f24_lists() -> None:
    """AC-41, F-24 (SR-02 with the vehicles at 0.9; one order of two pallets): each slot answers every decision F-24
    gives it on a minimal live state, at an instant reached by its own ``Wait``, and each decision applied changes the
    state of no entity but those it names, compared on the registry's snapshot before the answer and at its
    ``decision.applied``. Area assignment: ``AssignArea`` changes no entity but the coordinator, whose record of the
    order gets the area and its dock (W100; it reserves nothing, a vehicle is not needed, A-10); the order gets the
    area. Charging: ``Charge`` the vehicle and the station. Missions A and B:
    ``Assign`` and ``Revoke`` of an A mission the stand, the rack and the vehicle; ``Assign`` of a B mission the rack,
    the area and the vehicle; ``ReplacePallet`` the rack and the vehicle. Missions C: ``Assign`` and ``Revoke`` the
    area, the truck and the vehicle. Rest: ``Send`` the vehicle and its parking area; ``Stay`` nothing.

    The snapshot is the entity registry's (``env.entities.snapshot()``). Orders, commitments and dedications are not
    entities and are compared separately where a decision changes them: the order gets its area, the B mission's
    confirmation commits its pallet and the replacement moves the commitment to the new pallet (C-05); no dedication
    exists under shared management of C."""
    config = contract_config(SEED)
    log: list[dict[str, Any]] = []
    plant: Plant
    held: dict[str, Any] = {}

    def a_mission(view: PlantView) -> Assign:
        (pallet,) = view.ready_pallets()
        return Assign(pallet, view.free_slots()[0], view.fleet_of("A").vehicles[0])

    def a_revoke(view: PlantView) -> Revoke:
        (mission,) = view.queue(view.fleet_of("A").vehicles[0])
        return Revoke(mission)

    def b_mission(view: PlantView) -> Assign:
        (order,) = view.orders()
        destination = view.drop_position(order)
        assert destination is not None
        return Assign(pallets[0], destination, view.fleet_of("B").vehicles[0])

    def b_replace(view: PlantView) -> ReplacePallet:
        (mission,) = view.queue(view.fleet_of("B").vehicles[0])
        return ReplacePallet(mission, pallets[1])

    def c_mission(view: PlantView) -> Assign:
        (order,) = view.orders()
        destination = view.truck_position(order)
        assert destination is not None
        return Assign(view.pick_pallets(order)[0], destination, view.fleet_of("C").vehicles[0])

    def c_revoke(view: PlantView) -> Revoke:
        (mission,) = view.queue(view.fleet_of("C").vehicles[0])
        return Revoke(mission)

    def area(view: PlantView) -> AssignArea:
        (order,) = view.orders()
        held["order"] = order
        return AssignArea(order, plant.areas[0])

    slots = {
        "area_assignment": Contract("area_assignment", AREA_ASSIGNMENT_TRIGGERS, 600.0, [area], log),
        "charging": Contract(
            "charging",
            CHARGING_TRIGGERS,
            10.0,
            [lambda view: Charge(view.fleet_of("C").vehicles[0], plant.stations["C"], 1.0)],
            log,
            ThresholdThenFull(0.2),
        ),
        "missions_ab": Contract(
            "missions_ab", MISSIONS_AB_TRIGGERS, 605.0, [a_mission, a_revoke, b_mission, b_replace], log
        ),
        "missions_c": Contract("missions_c", MISSIONS_C_TRIGGERS, 760.0, [c_mission, c_revoke], log),
        "rest": Contract(
            "rest",
            REST_TRIGGERS,
            800.0,
            [
                lambda view: Send(view.fleet_of("A").vehicles[0], node(view, "A:0"), "rest"),
                lambda view: Stay(view.fleet_of("C").vehicles[0]),
            ],
            log,
            NearestParking(),
        ),
    }
    plant = plant_with(config, ROWS, **slots)
    pallets = stock(plant)
    env = plant.env
    for contract in slots.values():
        contract.registry = env.entities
    invariants = PlantInvariants(plant)

    def applied(event: DecisionApplied) -> None:  # the decision applied next after a contract answer is that answer
        if log and "after" not in log[-1]:
            assert event.slot == log[-1]["slot"]
            log[-1]["after"] = env.entities.snapshot()

    env.bus.subscribe(applied, (DecisionApplied,))
    checked_run(plant, steps=STEPS, until=900.0)()
    assert env.failure is None and invariants.checked > 0
    found = [
        (f"{entry['slot']}:{type(entry['answer']).__name__}", changed(entry["before"], entry["after"])) for entry in log
    ]
    allowed = {
        "area_assignment:AssignArea": {"coordinator"},  # W100: the order's record, its area and dock
        "charging:Charge": {"C-1", "station-C"},
        "missions_ab:Assign": {"stand-L1", "rack-W0", "A-1", "area-0.0", "B-1"},
        "missions_ab:Revoke": {"stand-L1", "rack-W0", "A-1"},
        "missions_ab:ReplacePallet": {"rack-W0", "B-1"},
        "missions_c:Assign": {"area-0.0", "truck-order-1", "C-1"},
        "missions_c:Revoke": {"area-0.0", "truck-order-1", "C-1"},
        "rest:Send": {"A-1", "parking-A"},
        "rest:Stay": set(),
    }
    assert [name for name, _ in found] == [
        "charging:Charge",
        "area_assignment:AssignArea",
        "missions_ab:Assign",
        "missions_ab:Revoke",
        "missions_ab:Assign",
        "missions_ab:ReplacePallet",
        "missions_c:Assign",
        "missions_c:Revoke",
        "rest:Send",
        "rest:Stay",
    ]
    for name, ids in found:
        assert ids <= allowed[name], (name, ids)
    by_kind = dict(found)
    assert {"C-1", "station-C"} <= by_kind["charging:Charge"]
    a_assign, b_assign = [ids for name, ids in found if name == "missions_ab:Assign"]
    assert a_assign == {"stand-L1", "rack-W0", "A-1"} and b_assign == {"rack-W0", "area-0.0", "B-1"}
    assert by_kind["missions_c:Assign"] == {"area-0.0", "truck-order-1", "C-1"}
    assert held["order"].area is plant.areas[0]
    coordinator = plant.coordinator
    assert coordinator.commitment(pallets[1]) is held["order"] and coordinator.commitment(pallets[0]) is None
    assert [coordinator.dedication(agv) for agv in plant.fleets["C"].vehicles] == [None]


class RecordedArea:
    """The named area-assignment policy `inner`, each ``AssignArea`` it answers logged with the entity registry's
    snapshot before the question (`registry`, set once the plant is built)."""

    def __init__(self, inner: Any, log: list[dict[str, Any]]) -> None:
        self.inner, self.log, self.listens = inner, log, inner.listens
        self.registry: Any = None

    def decide(self, view: PlantView) -> Any:
        before = self.registry.snapshot()
        answer = self.inner.decide(view)
        if isinstance(answer, AssignArea):
            self.log.append({"answer": answer, "before": before})
        return answer


@pytest.mark.parametrize("name", sorted(REFERENCE_POLICIES["area_assignment"]))
def test_ac41_each_named_area_assignment_changes_only_the_coordinator(name: str) -> None:
    """AC-41, F-24, W100: the ``AssignArea`` of every named area-assignment policy, ``AssignAtRetrievalStart`` (W96)
    as ``AssignAtRelease``, changes no entity but the coordinator (its record of the order gets the area and dock),
    compared on the registry's snapshot before the question and at its ``decision.applied``; the order gets its area.
    Its truck arrives at the appointment, after either policy assigns the order: a truck already in the yard would be
    admitted to the dock within the decision's application by the fixed rule of admission, which changes the dock and
    the truck as well (the case of :data:`ROWS` under ``AssignAtRetrievalStart``)."""
    log: list[dict[str, Any]] = []
    slot = RecordedArea(policy("area_assignment", name), log)
    plant = plant_with(contract_config(SEED + 5), [timed_order(1, 600.0, (("S1", 2),))], area_assignment=slot)
    stock(plant)
    env = plant.env
    slot.registry = env.entities

    def applied(event: DecisionApplied) -> None:
        if event.slot == "area_assignment":
            assert log and "after" not in log[-1]
            log[-1]["after"] = env.entities.snapshot()

    env.bus.subscribe(applied, (DecisionApplied,))
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert env.failure is None
    assert len(log) == 1 and "after" in log[0]
    assert changed(log[0]["before"], log[0]["after"]) == {"coordinator"}
    (order,) = plant.orders()
    assert log[0]["answer"].order is order and order.area is log[0]["answer"].area


def test_ac41_an_area_assignment_admits_a_truck_waiting_in_the_yard() -> None:
    """AC-41, F-21, T-03, W100: applying an area assignment checks the dock's admission at once (F-21; the
    coordinator's ``_assign_area`` ends with ``admit()``), so when the order's truck already waits in the yard the
    ``AssignArea`` changes the coordinator, the dock and the truck, which the fixed rule of admission creates and
    admits within the decision's application. :data:`ROWS`' truck arrives at 650 s and ``AssignAtRetrievalStart``
    assigns the order later, when its retrieval starts."""
    log: list[dict[str, Any]] = []
    slot = RecordedArea(policy("area_assignment", "AssignAtRetrievalStart"), log)
    plant = plant_with(contract_config(SEED + 5), ROWS, area_assignment=slot)
    stock(plant)
    env = plant.env
    slot.registry = env.entities
    yard: list[int] = []

    def applied(event: DecisionApplied) -> None:
        if event.slot == "area_assignment":
            assert log and "after" not in log[-1]
            yard.append(len(log[-1]["before"]["coordinator"]["yard"]))
            log[-1]["after"] = env.entities.snapshot()

    env.bus.subscribe(applied, (DecisionApplied,))
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert env.failure is None
    assert len(log) == 1 and "after" in log[0]
    (order,) = plant.orders()
    assert yard == [1] and log[0]["answer"].order is order
    assert order.dock is not None
    assert changed(log[0]["before"], log[0]["after"]) == {"coordinator", order.dock.id, f"truck-{order.id}"}


# --- AC-41: what each slot may not name -----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def others() -> dict[str, Any]:
    """Objects of two other plants, built here: an order (issued, of a plant run to 601), and an area, a vehicle, a
    station, a parking area and a confirmed mission (of an activated plant)."""
    plant, mission = other_plant()
    order_plant = plant_with(contract_config(SEED + 18), ROWS)
    checked_run(order_plant, steps=STEPS, until=601.0)()
    return {
        "order": order_plant.orders()[0],
        "area": plant.areas[0],
        "vehicle": plant.fleets["C"].vehicles[0],
        "station": plant.stations["C"],
        "parking": plant.parking["A"],
        "mission": mission,
    }


CASES: list[tuple[str, str, Callable[[Plant, PlantView, dict[str, Any]], Any], str]] = [
    ("area_assignment", "order", lambda p, v, o: AssignArea(o["order"], p.areas[0]), "unknown_order"),
    ("area_assignment", "area", lambda p, v, o: AssignArea(v.orders()[0], o["area"]), "unknown_area"),
    ("charging", "vehicle", lambda p, v, o: Charge(o["vehicle"], p.stations["C"], 1.0), "unknown_vehicle"),
    ("charging", "station", lambda p, v, o: Charge(v.fleet_of("C").vehicles[0], o["station"], 1.0), "unknown_station"),
    ("missions_ab", "mission", lambda p, v, o: Revoke(o["mission"]), "unknown_mission"),
    (
        "missions_ab",
        "vehicle",
        lambda p, v, o: Assign(v.ready_pallets()[0], v.free_slots()[0], o["vehicle"]),
        "unknown_vehicle",
    ),
    ("missions_c", "mission", lambda p, v, o: Revoke(o["mission"]), "unknown_mission"),
    ("rest", "parking", lambda p, v, o: Send(v.fleet_of("B").vehicles[0], o["parking"], "rest"), "unknown_station"),
    ("rest", "vehicle", lambda p, v, o: Stay(o["vehicle"]), "unknown_vehicle"),
    (
        "rest",
        "outside F-24",
        lambda p, v, o: Charge(v.fleet_of("C").vehicles[0], p.stations["C"], 1.0),
        "not_permitted",
    ),
]


@pytest.mark.parametrize(("slot", "named", "answer", "rule"), CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_ac41_a_decision_naming_what_is_not_the_plants_fails(
    slot: str, named: str, answer: Callable[[Plant, PlantView, dict[str, Any]], Any], rule: str, others: dict[str, Any]
) -> None:
    """AC-41, F-24, F-25: a slot's decision that names an order, an area, a vehicle, a mission or a station of another
    plant fails the run ``invalid_decision`` with ``unknown_order``, ``unknown_area``, ``unknown_vehicle``,
    ``unknown_mission`` or ``unknown_station``, and one outside F-24 with ``not_permitted``; the diagnosis names the
    slot and the companion id, and nothing was applied. Each slot answers at 605, reached by its own ``Wait``, when
    order 1 is issued and its first pallet is ready; the other slots are the test policies'."""
    config = contract_config(SEED + 1)
    plant: Plant
    applied: list[DecisionApplied] = []
    listens = {
        "area_assignment": AREA_ASSIGNMENT_TRIGGERS,
        "charging": CHARGING_TRIGGERS,
        "missions_ab": MISSIONS_AB_TRIGGERS,
        "missions_c": MISSIONS_C_TRIGGERS,
        "rest": REST_TRIGGERS,
    }
    contract = Contract(slot, listens[slot], 605.0, [lambda view: answer(plant, view, others)], [])
    plant = plant_with(config, ROWS, **{slot: contract})
    plant.env.bus.subscribe(applied.append, (DecisionApplied,))
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", slot, rule)
    assert diagnosis.time == approx(605.0) and (diagnosis.inputs or {})["rule_id"] == PLANT_RULE_IDS[rule]
    assert [e for e in applied if e.slot == slot] == []


# --- AC-41: Wait, and what the view does not show --------------------------------------------------------------------


def test_ac41_a_wait_asks_again_at_its_instant_and_a_wait_at_now_fails() -> None:
    """AC-41, F-23, W27: the area slot answers ``Wait(until=now + 5)`` at the issue of order 1 (600) and is asked again
    at 605 with its own ``TIMER``; there it answers ``Wait(until=now)``, which fails the run ``invalid_decision`` with
    ``wait_not_later`` (F-23)."""
    config = contract_config(SEED + 2)
    asked: list[tuple[float, tuple[tuple[Any, Any], ...]]] = []

    class Waiting:
        listens = AREA_ASSIGNMENT_TRIGGERS

        def decide(self, view: PlantView) -> Wait | None:
            asked.append((view.now, view.raised()))
            return Wait(until=view.now + 5.0) if len(asked) == 1 else Wait(until=view.now)

    plant = plant_with(config, ROWS, area_assignment=Waiting())
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (diagnosis.slot, diagnosis.rule, diagnosis.time) == ("area_assignment", "wait_not_later", approx(605.0))
    assert [t for t, _ in asked] == [approx(600.0), approx(605.0)]
    assert (Trigger.TIMER, "area_assignment") in asked[1][1]
    assert any(trigger is PlantTrigger.ORDER_ISSUED for trigger, _ in asked[0][1])


def test_ac41_the_view_shows_no_future_and_no_stream() -> None:
    """AC-41, F-22, D-72: no view lists an order before its issue; a shipping order has no deviation attribute; its
    ``actual_arrival`` is None until its truck arrives (650, before its appointment at 1800) and is then the arrival;
    no attribute of the view is a random stream or named after one."""
    config = contract_config(SEED + 3)
    plant = plant_with(config, ROWS)
    view = plant.coordinator.view
    seen: list[tuple[float, int, Any]] = []
    env = plant.env

    def look() -> Iterator[simpy.Event]:
        for t in (0.0, 599.0, 600.0, 649.0, 650.0, 651.0):
            yield env.timeout(t - env.now)
            orders = view.orders()
            seen.append((env.now, len(orders), orders[0].actual_arrival if orders else "none"))
            for order in orders:
                assert not hasattr(order, "deviation")

    env.process(look())
    checked_run(plant, steps=STEPS, until=700.0)()
    assert plant.env.failure is None
    assert seen[:3] == [(0.0, 0, "none"), (599.0, 0, "none"), (600.0, 1, None)]
    assert seen[3] == (649.0, 1, None) and seen[5] == (651.0, 1, 650.0)
    streams = []
    for name in dir(view):
        if "rng" in name.lower() or "random" in name.lower() or "stream" in name.lower():
            streams.append(name)
            continue
        try:
            value = getattr(view, name)
        except Exception:  # a query that needs arguments of its own is not a stream
            continue
        if isinstance(value, random.Random) or type(value).__name__ == "Generator" and hasattr(value, "integers"):
            streams.append(name)
    assert streams == []


# --- W80: what a policy may read reaches no realisation of the demand -----------------------------------------------


def _answers(view: PlantView) -> Iterator[tuple[str, Any]]:
    """Every query of the plant view, the generic ``View``'s and the plant's, with its name and its answer, asked with
    arguments drawn from the view's own answers."""
    fleets = view.fleets()
    vehicles = [agv for fleet in fleets for agv in fleet.vehicles]
    orders = view.orders()
    racks, areas, docks, lines = view.racks(), view.areas(), view.docks(), view.lines()
    holders = (*racks, *areas, *(line.stand for line in lines))
    slots = [position for rack in racks for position in rack.positions]
    positions = [*slots, *(position for area in areas for position in area.positions)]
    pallets = view.pallets()
    skus = {sku.id: sku for order in orders for sku, _ in order.composition} | {p.sku.id: p.sku for p in pallets}
    trucks = [truck for truck in (dock.truck for dock in docks) if truck is not None]
    target = docks[0].node
    yield "now", view.now
    yield "k", view.k
    yield "config", view.config
    yield "raised", view.raised()
    for name in ("fleets", "requests", "orders", "releasable", "eligible", "lines", "batches", "ready_pallets"):
        yield name, getattr(view, name)()
    for name in ("racks", "free_slots", "areas", "free_areas", "docks", "yard"):
        yield name, getattr(view, name)()
    for name in ("idle_vehicles", "ready_vehicles", "moving_vehicles"):
        yield name, getattr(view, name)()
        for fleet in fleets:
            yield name, getattr(view, name)(fleet)
    for fleet in fleets:
        yield "stations", view.stations(fleet)
        yield "parking", view.parking(fleet)
        yield "free_vehicles", view.free_vehicles(fleet)
        for station in view.stations(fleet):
            yield "station_use", view.station_use(station)
        for parking in view.parking(fleet):
            yield "parking_free", view.parking_free(parking)
    for role in ("A", "B", "C"):
        yield "fleet_of", view.fleet_of(role)
    for agv in vehicles:
        for name in ("busy", "charging", "delayed", "move_returned", "move_ended", "queue", "node", "level"):
            yield name, getattr(view, name)(agv)
        for name in ("capacity", "on_service_node", "made_way_from", "vehicle_aisle", "held_aisles", "dedication"):
            yield name, getattr(view, name)(agv)
        for name in ("vehicle_row", "held_rows"):
            yield name, getattr(view, name)(agv)
        yield "start_node", view.start_node(agv)
        yield "standard_target", view.standard_target(agv)
        origin = view.node(agv)
        yield "route_cost", view.route_cost(agv, origin, target)
        yield "energy", view.energy(agv, origin, target)
        yield "route_length", view.route_length(agv, origin, target)
        yield "distance", view.distance(origin, target)
        for holder in holders:
            yield "first_free", view.first_free(holder, agv)
    for holder in holders:
        yield "free_positions", view.free_positions(holder)
        yield "first_free", view.first_free(holder)
        yield "pallets", view.pallets(holder=holder)
    yield "pallets", view.pallets(available=True)
    for position in positions:
        yield "aisle_of", view.aisle_of(position)
        yield "row_of", view.row_of(position)
    for position in slots:
        yield "level_height", view.level_height(position)
    for pallet in pallets:
        for name in ("entered_at", "commitment", "ordinal"):
            yield name, getattr(view, name)(pallet)
    for pallet in view.ready_pallets():
        yield "ready_at", view.ready_at(pallet)
        yield "storage", view.storage(pallet)
    for sku in skus.values():
        yield "stock", view.stock(sku)
    for area in areas:
        yield "order_of", view.order_of(area)
        yield "dock_of", view.dock_of(area)
    for dock in docks:
        yield "dock_queue", view.dock_queue(dock)
    for truck in trucks:
        yield "dedicated_to", view.dedicated_to(truck)
    for order in orders:
        for name in ("commitment_states", "drop_position", "pick_pallets", "truck_position"):
            yield name, getattr(view, name)(order)
        for sku, _ in order.composition:
            yield "commitment_states", view.commitment_states(order, sku)
            yield "retrieval", view.retrieval(order, sku)


_SCALARS = (int, float, str, bytes, bool, type(None), Fraction, Decimal, Enum)
_CODE = (types.FunctionType, types.MethodType, types.BuiltinFunctionType, types.ModuleType, type)
_INTERPRETER = (types.GeneratorType, types.FrameType, types.CodeType, types.TracebackType)


def _fields(value: object) -> Iterator[tuple[str, object]]:
    """The fields of `value`: the keys and values of a mapping; the items of a collection (a tuple, list, set, deque
    or any other sized, iterable container) and, for a collection that is not a built-in one, its public data
    attributes and public properties too; otherwise its public data attributes and the values of its public properties
    (a property that raises is skipped). No method is called, and what a method would answer is not walked: a stated
    limit of the walk."""
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield f"[{key!r}]", key
            yield f"[{key!r}]", item
        return
    if isinstance(value, Collection):
        for index, item in enumerate(value):
            yield f"[{index}]", item
        if isinstance(value, (tuple, list, set, frozenset, deque)) or type(value).__module__ == "builtins":
            return
    names = {name for name in getattr(value, "__dict__", {}) if not name.startswith("_")}
    for klass in type(value).__mro__:
        names.update(getattr(klass, "__slots__", ()) if isinstance(getattr(klass, "__slots__", ()), tuple) else ())
        names.update(name for name, member in vars(klass).items() if isinstance(member, property))
    for name in sorted(name for name in names if not name.startswith("_")):
        try:
            field_value = getattr(value, name)
        except Exception:  # a property that does not apply to this object now
            continue
        yield f".{name}", field_value


def _walk(roots: list[tuple[str, object]]) -> tuple[list[tuple[str, float]], list[tuple[str, object]]]:
    """Every value reachable from `roots` through :func:`_fields`, each object once: the floats, with their paths, and
    the objects, with their paths. The walk does not enter the environment (``Environment``, out of bounds by W80 and
    not closable), code or the interpreter's frames and generators."""
    floats: list[tuple[str, float]] = []
    objects: list[tuple[str, object]] = []
    seen: set[int] = set()
    stack = list(reversed(roots))
    while stack:
        path, value = stack.pop()
        if isinstance(value, float):
            floats.append((path, value))
            continue
        if isinstance(value, _SCALARS) or isinstance(value, (simpy.Environment, *_CODE, *_INTERPRETER)):
            continue
        if id(value) in seen:
            continue
        seen.add(id(value))
        objects.append((path, value))
        stack.extend((path + step, item) for step, item in reversed(list(_fields(value))))
    return floats, objects


def test_w80_what_a_policy_may_read_reaches_no_realisation_of_the_demand() -> None:
    """W80, W76, D-72, F-22 (SR-01 with a drawn demand: interarrival uniform on [400, 800], lead time on [1200, 1500]
    and arrival deviation on [0, 300]; the reviewer's probe of finding I2): each time the area assignment slot is asked
    once an order is issued, the issue of each order among them, it asks every query of the view (each at least once
    over the run) and walks the view and every public field of every answer, recursively, through data attributes,
    properties and the items of collections, the documented fields among them. It calls no method other than the
    view's queries and does not enter the environment: what a method of a returned object answers is not walked, a
    stated limit. Nothing it reaches is a realisation of the demand before its event: no demand ``Order``, no
    ``DemandTrace``, no random stream, no shipping order not yet issued, no float equal to the deviation or the actual
    arrival of an order whose truck has not arrived or to the issue, appointment or deadline of an order not yet
    issued, and every pending order's ``actual_arrival`` is None. Before W80 the walk reached the coordinator's
    ``demand_trace`` through ``listener`` of a line's stand, a rack or an area, ``Fleet.coordinator`` and
    ``PlantRules.coordinator``. The seed the configuration shows is out of the walk's reach and out of bounds by W80's
    rule, not closed."""
    walks: list[tuple[float, int, list[tuple[str, float]], list[str], list[tuple[int, float | None]]]] = []
    asked: set[str] = set()

    class Walking(ReleaseFirstFree):
        def decide(self, view: PlantView) -> Any:
            if view.orders():
                answers = list(_answers(view))
                asked.update(name for name, _ in answers)
                floats, objects = _walk([("view", view), *((f"view.{name}", answer) for name, answer in answers)])
                demand = [path for path, value in objects if isinstance(value, (Order, DemandTrace, random.Random))]
                shipping = [(v.sequence, v.actual_arrival) for _, v in objects if isinstance(v, ShippingOrder)]
                walks.append((view.now, max(order.sequence for order in view.orders()), floats, demand, shipping))
            return super().decide(view)

    config = sr01_config().with_overrides(
        {
            "demand.order_interarrival_time": Dist.uniform(400, 800),
            "demand.order_lead_time": Dist.uniform(1200, 1500),
            "demand.arrival_deviation": Dist.uniform(0, 300),
        }
    )
    env = plant_environment(config)
    plant = build_plant(
        env, config, controller=test_controller(config, area_assignment=Walking()), demand=DrawnDemand()
    )
    checked_run(plant, steps=STEPS)()
    assert plant.env.failure is None
    assert asked == {name for name in dir(PlantView) if not name.startswith("_")}  # every query, at some instant
    issued = plant.demand_trace.orders
    assert len(issued) >= 3 and all(order.deviation > 0 for order in issued)  # each deviation is a realisation
    seen = {(now, newest) for now, newest, *_ in walks}
    assert {(order.issue, order.sequence) for order in issued} <= seen  # a walk at each issue, that order the newest
    for now, newest, floats, demand, shipping in walks:
        future = [order for order in issued if order.actual_arrival > now]
        hidden = {order.deviation for order in future} | {order.actual_arrival for order in future}
        hidden |= {time for order in issued if order.issue > now for time in (order.issue, order.appointment)}
        hidden |= {order.deadline for order in issued if order.issue > now}
        leaks = [(path, value) for path, value in floats if value in hidden]
        assert leaks == [], (now, leaks[:3])
        assert demand == [], (now, demand[:3])
        assert all(sequence <= newest for sequence, _ in shipping), now
        pending = {order.sequence for order in future}
        assert all(arrival is None for sequence, arrival in shipping if sequence in pending), now


def ac37_config(*, congestion: bool) -> PlantConfig:
    """AC-37's SR-02: shared A and B, the vehicles at 0.9, two C vehicles, with or without ``congestion``."""
    return sr02_config().with_overrides(
        {
            "network.congestion": congestion,
            "fleets.management_AB": "shared",
            "fleets.N_C": 2,
            "network.parking_capacity.C": 2,
            "energy.initial_charge": 0.9,
            "run.seed": SEED + 4,
        }
    )


def test_ac37_free_flow_keeps_every_rule_but_circulation() -> None:
    """AC-37, F-33, E-06, E-07, F-16, A-21, T-05 (SR-02 with ``congestion`` false, shared A and B, the vehicles at
    0.9, two C vehicles; one order of two pallets, two S1 pallets stocked). At 100, ``AB-1`` and then ``AB-2`` are sent
    to charge at ``station-A``, of one place: the second records a request (``charging.requested``) and takes the
    place only when the first has left. At 500, with both back in their parking areas of one place each, a move to the
    full one fails ``parking_full``; a pallet put at (1, 6) of the free area makes a drop-off at (1, 11) fail
    ``lane_blocked`` and one at (1, 6) ``destination_not_free``, and a drop-off into the occupied rack slot fails
    ``destination_not_free``. At 1800 the truck arrives and both C vehicles take a pallet: the second waits for the
    truck in ``operational_wait`` while the first is inside, and one vehicle at a time is inside. No vehicle ever waits
    for another in circulation: there is no ``traffic.wait_started`` in the run (the control, the same case with
    ``congestion`` true, is ``test_ac37_the_same_case_waits_under_congestion``: there the second C vehicle waits for the
    first at 1800, so that the absence of a wait here is the mode's and not the case's)."""
    config = ac37_config(congestion=False)
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 2),))])
    env = plant.env
    invariants = PlantInvariants(plant)
    assert not invariants.lanes
    pallets = stock(plant)
    fleet = plant.fleets["AB"]
    ab1, ab2 = fleet.vehicles
    requested: list[ChargingRequested] = recorded(plant, ChargingRequested)
    charging: list[DomainEvent] = recorded(plant, ChargingLeft, ChargingStarted)
    waits: list[TrafficWaitStarted] = recorded(plant, TrafficWaitStarted)
    states: list[AgvStateChanged] = recorded(plant, AgvStateChanged)
    found: dict[str, Any] = {}
    inside: set[str | None] = set()

    def watch(event: DomainEvent) -> None:
        truck = plant.docks[0].truck
        if truck is not None:
            inside.add(None if truck.inside is None else truck.inside.id)

    env.bus.subscribe(watch, "*")
    waiting: list[tuple[str, str | None]] = []  # a C vehicle entering operational_wait, and who is inside the truck

    def entered(event: AgvStateChanged) -> None:
        truck = plant.docks[0].truck
        if event.agv.startswith("C-") and event.state == "OPERATIONAL_WAIT" and truck is not None:
            waiting.append((event.agv, None if truck.inside is None else truck.inside.id))

    env.bus.subscribe(entered, (AgvStateChanged,))

    def refused(call: Callable[[], Any]) -> str:
        with pytest.raises(InvalidDecision) as error:
            call()
        return error.value.rule

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(100.0)
        station = plant.stations["A"]
        fleet.charge(ab1, station, 1.0)
        fleet.charge(ab2, station, 1.0)
        found["queued"] = fleet.charging(ab2)
        yield env.timeout(500.0 - env.now)
        full = [
            (agv, area)
            for agv in fleet.vehicles
            for area in fleet.parking_areas
            if area.available == 0 and area.node != agv.current_node
        ]
        agv, area = full[0]
        found["parking"] = (agv.current_node.id, refused(lambda: fleet.send(agv, area, "rest")))
        free = plant.areas[1]
        create_pallet(free.position(0, 5), plant.coordinator.skus["S1"])
        found["lane"] = refused(lambda: fleet.assign(pallets[0], free.position(0, 10), ab1))
        found["occupied"] = refused(lambda: fleet.assign(pallets[0], free.position(0, 5), ab1))
        rack = plant.racks[0]
        found["rack"] = refused(lambda: fleet.assign(pallets[0], rack.slot(1, 1, "right", 0), ab1))

    env.process(script())
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert env.failure is None and invariants.checked > 0
    (order,) = plant.orders()
    assert order.completed
    assert found["queued"] is True
    assert [(e.t, e.agv, e.station) for e in requested] == [(100.0, ab2.id, "station-A")]
    left = next(e for e in charging if isinstance(e, ChargingLeft) and e.agv == ab1.id)
    taken = next(e for e in charging if isinstance(e, ChargingStarted) and e.agv == ab2.id)
    assert left.seq < taken.seq
    assert found["parking"][1] == "parking_full"
    assert (found["lane"], found["occupied"], found["rack"]) == (
        "lane_blocked",
        "destination_not_free",
        "destination_not_free",
    )
    operational = [e for e in states if e.agv.startswith("C-") and e.state == "OPERATIONAL_WAIT"]
    assert operational and all(e.t >= 1800.0 for e in operational)
    assert waiting and all(inside is not None and inside != agv for agv, inside in waiting)  # the other is inside
    assert inside == {None, "C-1", "C-2"}
    assert waits == []
    assert not [e for e in states if e.state == "TRAFFIC_WAIT"]
    assert PositionState.OCCUPIED is plant.areas[1].position(0, 5).state


def test_ac37_the_same_case_waits_under_congestion() -> None:
    """The control of ``test_ac37_free_flow_keeps_every_rule_but_circulation``: its case (the same order, stock,
    charges at 100 and two C vehicles), without its scripted refusals, run with ``congestion`` true. The second C
    vehicle waits for the first at 1800 and again at 1824.43 (``traffic.wait_started`` with ``C-1`` as the blocker), so
    that the free-flow test's ``waits == []`` is not true of every run of the case."""
    plant = plant_with(ac37_config(congestion=True), [timed_order(1, 600.0, (("S1", 2),))])
    env = plant.env
    invariants = PlantInvariants(plant)
    stock(plant)
    fleet = plant.fleets["AB"]
    ab1, ab2 = fleet.vehicles
    waits: list[TrafficWaitStarted] = recorded(plant, TrafficWaitStarted)

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(100.0)
        fleet.charge(ab1, plant.stations["A"], 1.0)
        fleet.charge(ab2, plant.stations["A"], 1.0)

    env.process(script())
    checked_run(plant, steps=STEPS, until=2400.0)()
    assert env.failure is None and invariants.checked > 0
    assert [(w.t, w.agv, w.blockers) for w in waits] == [
        (1800.0, "C-2", ("C-1",)),
        (approx(1824.428427124746), "C-2", ("C-1",)),
    ]
