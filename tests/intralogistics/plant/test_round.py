"""The plant's decision round, its view and its controller (companion F-20 to F-25, F-08, K-06; design §6.4, W6, W27,
W49, W68, W69; plan 3b Task 41; acceptance AC-26)."""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Iterator
from enum import StrEnum
from typing import Any, cast

import pytest
import simpy

from simulatte.failures import RunFailure
from simulatte.intralogistics import control
from simulatte.intralogistics.control import Assign, Charge, Revoke, Stay, Trigger, Wait
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import DecisionApplied, MissionConcluded, MissionConfirmed
from simulatte.intralogistics.fleet import MissionRules
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.pallet import PositionState, create_pallet, remove_pallet
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    BARRIER_SLOTS,
    CHARGING_TRIGGERS,
    COMMITMENT_STATES,
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    PERMITTED,
    PLANT_RULE_IDS,
    PLANT_RULES,
    REST_TRIGGERS,
    AssignArea,
    Plant,
    PlantController,
    PlantTrigger,
    PlantView,
    PreflightError,
    build_plant,
    plant_environment,
)
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.demand import Order
from simulatte.intralogistics.policies import NearestParking, ThresholdThenFull
from simulatte.rng import derive_seed
from tests.intralogistics.plant.policies import AppointmentNearest, ReleaseFirstFree, test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    IdleSlot,
    PlantInvariants,
    checked_run,
    fixed_demand,
    orders_of,
    sr01_config,
    sr02_config,
    sr03a_config,
    timed_order,
)
from tests.intralogistics.traffic_support import FullReplay

STEPS = 100_000
SEED = 9950015
"""The first seed of this module's runs, to 9950039 (test_production holds 9950000 to 9950014)."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


def plant_of(config: PlantConfig, orders: Any = (), *, replay: bool = False, **slots: Any) -> Plant:
    env = plant_environment(config)
    if replay:
        FullReplay(env)
    return build_plant(env, config, controller=test_controller(config, **slots), demand=fixed_demand(list(orders)))


def nodes(plant: Plant) -> dict[str, Node]:
    """The resolved nodes of the plant's network by id (after activation)."""
    return {node.id: node for node in plant.fleets["A"].graph.nodes}


class Scripted:
    """A barrier slot that listens to `listens`, records each ask (time and raised pairs) and answers the next of
    `answers` (each a function of the view), then None."""

    def __init__(self, listens: frozenset[StrEnum], *answers: Callable[[PlantView], Any]) -> None:
        self.listens = listens
        self.answers = list(answers)
        self.asked: list[tuple[float, tuple[tuple[StrEnum, object | None], ...]]] = []

    def decide(self, view: PlantView) -> Any:
        self.asked.append((view.now, view.raised()))
        return self.answers.pop(0)(view) if self.answers else None


# --- AC-26 ---------------------------------------------------------------------------------------------------------


def test_ac26_preflight_and_an_incompatible_destination() -> None:
    """AC-26 (F-20, F-08, F-25, K-06). The preflight: a controller without a missions slot builds nothing and names
    the slot (Task 38's preflight, restated). Then a missions slot answers an A mission of the first pallet ready to a
    staging position: the run fails ``invalid_decision`` with slot ``missions_ab``, rule ``not_a_rack_slot`` and
    ``rule_id`` F-08, the inputs naming what bears on the decision; nothing was confirmed or reserved and the state
    replayed from the events is the state before the answer."""
    config = sr01_config().replace("run.seed", SEED)
    env = plant_environment(config)
    with pytest.raises(PreflightError) as caught:
        build_plant(env, config, controller=test_controller(config, missions_ab=None), demand=fixed_demand([]))
    assert caught.value.preflight.missing == ("missions_ab",)
    assert "missions_ab" in str(caught.value)
    assert env.entities.live() == () and Coordinator.of(env) is None

    before: list[dict[str, Any]] = []

    def to_staging(view: PlantView) -> Assign:
        before.append(view._coordinator.env.entities.snapshot())
        (pallet,) = view.ready_pallets()
        return Assign(pallet, plant.areas[0].position(2, 10), view.fleet_of("A").vehicles[0])

    missions = Scripted(frozenset({PlantTrigger.PALLET_READY}), to_staging)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), replay=True, missions_ab=missions)
    confirmed: list[MissionConfirmed] = []
    plant.env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    failure = failed.value
    diagnosis = failure.diagnosis
    assert (failure.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", "missions_ab", "not_a_rack_slot")
    assert diagnosis.time == approx(605.0)
    assert diagnosis.decision == (
        "Assign(pallet='pallet-0', destination='area-0.0/32', agv='A-1', after=None, request=None)"
    )
    inputs = dict(diagnosis.inputs or {})
    assert inputs["rule_id"] == "F-08" and inputs["type"] == "A"
    assert (inputs["pallet"], inputs["position"]) == ("pallet-0", "stand-L1/0")
    assert (inputs["destination"], inputs["destination_state"]) == ("area-0.0/32", "free")
    assert (inputs["vehicle"], inputs["node"], inputs["state"], tuple(inputs["queue"])) == ("A-1", "PA", "IDLE", ())
    assert ("pallet_ready", "pallet-0") in [tuple(pair) for pair in inputs["triggers"]]
    assert confirmed == []
    assert plant.areas[0].position(2, 10).state is PositionState.FREE
    assert plant.stands[0].position.exit_reserved_by is None
    assert plant.env.entities.snapshot() == before[0]  # FullReplay checked every event against the live state


# --- F-21, F-24: the order of the round and what each slot may answer ----------------------------------------------


def test_the_round_asks_the_five_slots_in_the_order_of_f21() -> None:
    """F-21: five slots listening to ``ORDER_ISSUED`` each answer one decision at 900, the issue of order 2; each is
    asked until it answers None, ``decision.applied`` follows area assignment, charging, missions A and B, missions C,
    rest, and the pass is repeated, asking each again in that order, until a pass applies nothing.

    Before 900 the slots are the test policies', with no C mission and no charge: order 1, of one S1 pallet, gets
    ``area-0.0`` at 600 and a stocked pallet by a B vehicle, dropped at (2, 10); its truck arrives at 640 and is
    admitted. At 900 the answers are: order 2 to ``area-0.1``, a charge of B-2, a B mission of order 2 by B-1, the C
    mission of order 1's staged pallet into its truck by C-1 (F-24: the missions C slot's own type), a stay of A-1."""
    config = sr02_config().with_overrides({"fleets.N_B": 2, "network.parking_capacity.B": 2, "run.seed": SEED + 1})
    issued = frozenset({PlantTrigger.ORDER_ISSUED})
    at = 900.0
    order: list[str] = []

    class Phased:
        """`before` (or nothing) until `at`; in the round of order 2's issue, records each ask and answers `answer`
        once, then None; after it, None."""

        def __init__(self, name: str, answer: Callable[[PlantView], Any], before: Any = None) -> None:
            self.name, self.answer, self.before = name, answer, before
            self.listens = issued | (before.listens if before is not None else frozenset())
            self.answered = False

        def decide(self, view: PlantView) -> Any:
            if view.now < at:
                return None if self.before is None else self.before.decide(view)
            if not any(trigger is PlantTrigger.ORDER_ISSUED for trigger, _ in view.raised()):
                return None  # a later round (the vehicles leaving their parking places)
            order.append(self.name)
            if self.answered:
                return None
            self.answered = True
            return self.answer(view)

    def mission_c(view: PlantView) -> Assign:
        first = view.orders()[0]
        (staged,) = view.pick_pallets(first)
        return Assign(staged, cast("Any", view.truck_position(first)), view.fleet_of("C").vehicles[0])

    plant: Plant
    slots = {
        "area_assignment": Phased(
            "area_assignment", lambda view: AssignArea(view.orders()[1], plant.areas[1]), ReleaseFirstFree()
        ),
        "charging": Phased("charging", lambda view: Charge(view.fleet_of("B").vehicles[1], plant.stations["B"], 1.0)),
        "missions_ab": Phased(
            "missions_ab",
            lambda view: Assign(
                view.stock(stored.sku)[0], view.drop_position(view.orders()[1]), view.fleet_of("B").vehicles[0]
            ),
            AppointmentNearest(),
        ),
        "missions_c": Phased("missions_c", mission_c),
        "rest": Phased("rest", lambda view: Stay(view.fleet_of("A").vehicles[0]), NearestParking()),
    }
    rows = [timed_order(1, 600.0, (("S1", 1),), arrival=640.0), timed_order(2, at, (("S1", 1),))]
    plant = plant_of(config, rows, **slots)
    stored = create_pallet(plant.racks[0].slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    create_pallet(plant.racks[0].slot(0, 0, "right", 0), plant.coordinator.skus["S1"])
    invariants = PlantInvariants(plant)
    applied: list[DecisionApplied] = []
    plant.env.bus.subscribe(applied.append, (DecisionApplied,))
    checked_run(plant, steps=STEPS, until=at + 1.0)()
    assert invariants.checked > 0
    assert plant.env.failure is None
    assert [(event.t, event.slot, event.decision) for event in applied if event.t >= at] == [
        (approx(at), "area_assignment", "assign_area"),
        (approx(at), "charging", "charge"),
        (approx(at), "missions_ab", "assign"),
        (approx(at), "missions_c", "assign"),
        (approx(at), "rest", "stay"),
    ]
    assert all(event.slot in ("area_assignment", "missions_ab", "rest") for event in applied if event.t < at)
    assert next(event for event in applied if event.t >= at).subjects == ("order-2", "area-0.1")
    first = plant.orders()[0]
    mission = plant.fleets["C"].vehicles[0].mission
    assert first.entered_at == approx(640.0) and mission is not None
    assert (mission.origin, mission.destination.holder) == (plant.areas[0].position(2, 10), first.truck)
    # each slot asked until it answers None, in the order of F-21; then the pass again, which applies nothing
    assert order == [name for name in BARRIER_SLOTS for _ in range(2)] + list(BARRIER_SLOTS)
    assert list(BARRIER_SLOTS) == ["area_assignment", "charging", "missions_ab", "missions_c", "rest"]


def test_a_slot_is_asked_only_for_the_triggers_it_listens_to() -> None:
    """F-24: each slot listens to its own set and is asked only when one of its triggers was raised. ``TIMER`` is in
    the sets of the area, missions and charging slots, so the ``Wait`` of the area slot asks the three others at its
    instant too; the rest slot, which listens to ``VEHICLE_IDLE``, ``PLACE_FREED`` and ``WAY_FREED``, is not asked
    there."""
    config = sr01_config().replace("run.seed", SEED + 2)
    area = Scripted(AREA_ASSIGNMENT_TRIGGERS, lambda view: Wait(until=700.0))
    slots = {
        "area_assignment": area,
        "charging": Scripted(CHARGING_TRIGGERS),
        "missions_ab": Scripted(MISSIONS_AB_TRIGGERS),
        "missions_c": Scripted(MISSIONS_C_TRIGGERS),
        "rest": Scripted(REST_TRIGGERS),
    }
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), **slots)
    checked_run(plant, steps=STEPS, until=800.0)()
    assert plant.env.failure is None
    for name, slot in slots.items():
        for _, raised in slot.asked:
            assert any(trigger is member for trigger, _ in raised for member in slot.listens), (name, raised)
    times = {name: [t for t, _ in slot.asked] for name, slot in slots.items()}
    assert times["area_assignment"] == [approx(600.0), approx(700.0)]  # its order issued, then its timer
    assert 605.0 in times["missions_ab"] and 605.0 not in times["missions_c"]  # PALLET_READY is A and B's only
    for name in ("charging", "missions_ab", "missions_c"):
        assert 700.0 in times[name]  # asked at the area slot's timer, as the generic round matches TIMER
    # every vehicle is idle at activation (E-04); then no vehicle idle, no place freed: never asked again
    assert 700.0 not in times["rest"] and times["rest"] == [approx(0.0)]
    assert times["charging"][0] == approx(0.0) and 0.0 not in times["area_assignment"]
    ((_, raised),) = [entry for entry in area.asked if entry[0] == 700.0]
    assert [(trigger, subject) for trigger, subject in raised] == [(Trigger.TIMER, "area_assignment")]

    assert NearestParking.listens == REST_TRIGGERS  # the stock rest slots answer no Wait (W68)
    assert ThresholdThenFull.listens <= CHARGING_TRIGGERS and Trigger.TIMER in CHARGING_TRIGGERS
    for listens in (AREA_ASSIGNMENT_TRIGGERS, MISSIONS_AB_TRIGGERS, MISSIONS_C_TRIGGERS):
        assert Trigger.TIMER in listens


@pytest.mark.parametrize(
    ("slot", "answer"),
    [
        ("rest", lambda plant, stored: Assign(stored, plant.areas[0].position(2, 10), plant.fleets["B"].vehicles[0])),
        ("area_assignment", lambda plant, stored: Charge(plant.fleets["C"].vehicles[0], plant.stations["C"], 1.0)),
        ("missions_c", lambda plant, stored: AssignArea(plant.orders()[0], plant.areas[0])),
    ],
)
def test_an_answer_outside_its_slot_is_not_permitted(slot: str, answer: Callable[[Plant, Any], Any]) -> None:
    """F-24: a rest slot that answers ``Assign`` and an area slot that answers ``Charge`` fail the run with their
    slot and rule ``not_permitted`` (``rule_id`` F-24), before anything is applied. The missions slot decides nothing,
    so that no B mission of the stored pallet is confirmed before."""
    config = sr01_config().replace("run.seed", SEED + 3)
    scripted = Scripted(frozenset({PlantTrigger.ORDER_ISSUED}), lambda view: answer(plant, stored))
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), **{"missions_ab": IdleSlot(), slot: scripted})
    stored = create_pallet(plant.racks[0].slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    confirmed: list[MissionConfirmed] = []
    plant.env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", slot, "not_permitted")
    inputs = dict(diagnosis.inputs or {})
    assert inputs["rule_id"] == "F-24"
    if slot == "missions_c":
        assert (inputs["order"], inputs["area"]) == ("order-1", "area-0.0")
    assert confirmed == [] and not plant.fleets["C"].charging(plant.fleets["C"].vehicles[0])


def test_revoking_a_started_mission_names_its_type() -> None:
    """F-11, F-25: a missions A and B slot that revokes the A mission in progress fails ``mission_started``; the
    diagnosis carries ``rule_id`` F-11 and the mission's type. The slot decides as the test policy and, at a pallet
    ready while A-1's mission is in progress, revokes it."""
    config = sr01_config().replace("run.seed", SEED + 12)

    class Late(AppointmentNearest):
        def decide(self, view: PlantView) -> Assign | Revoke | None:
            mission = view.fleet_of("A").vehicles[0].mission  # in progress: the second pallet is ready at 625.3
            ready = any(trigger is PlantTrigger.PALLET_READY for trigger, _ in view.raised())
            return Revoke(mission) if ready and mission is not None else super().decide(view)

    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=Late())
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    inputs = dict(diagnosis.inputs or {})
    assert (diagnosis.slot, diagnosis.rule, diagnosis.time) == ("missions_ab", "mission_started", approx(625.3))
    assert (inputs["rule_id"], inputs["type"], inputs["mission"]) == ("F-11", "A", "mission-0")
    assert "order" not in inputs and "residual" not in inputs  # an A mission's pallet is committed to no order


def test_permitted_decisions_by_slot() -> None:
    """F-24: the decisions of each slot; a joint controller may answer all of them."""
    names = {slot: {kind.__name__ for kind in kinds} for slot, kinds in PERMITTED.items()}
    assert names == {
        "area_assignment": {"AssignArea"},
        "charging": {"Charge"},
        "missions_ab": {"Assign", "Revoke", "ReplacePallet"},
        "missions_c": {"Assign", "Revoke"},
        "rest": {"Send", "Stay"},
        "controller": {"Assign", "Revoke", "ReplacePallet", "Send", "Charge", "Stay", "AssignArea"},
    }


def test_the_rule_ids_cover_every_rule_the_plant_can_meet() -> None:
    """F-25 and the Global Constraints: the plant's rules are registered, and every rule the plant can meet, its own
    and the generic layer's (plans 1 and 2), has a companion id."""
    assert PLANT_RULES == {
        "wrong_fleet",
        "not_a_rack_slot",
        "not_permitted",
        "not_a_free_slot",
        # Task 42: area assignment, B missions, replacement and retrieval
        "unknown_order",
        "unknown_area",
        "order_completed",
        "order_assigned_once",
        "area_not_free",
        "not_a_staging_position",
        "no_order",
        "no_residual",
        "wrong_position",
        "not_b_mission",
        "wrong_sku",
        "pallet_committed",
        "pallet_not_available",
        # Task 43: C missions
        "truck_absent",
        "wrong_truck",
        "column_not_current",
        # Task 44: the dedication of C vehicles
        "dedicated_elsewhere",
        "truck_dedicated",
    }
    assert PLANT_RULES <= control.RULES
    # from the generic layer's own sets, not from the global RULES, which other test modules extend
    generic = {
        *control._FLEET_RULES,
        *control._ROUND_RULES,
        *("no_lift", "no_pick_up", "lane_blocked", "lane_conflict"),  # the holders of plan 2
    }
    assert generic <= control.RULES
    missing = sorted(name for name in PLANT_RULES | generic if name not in PLANT_RULE_IDS)
    assert missing == []
    assert set(PLANT_RULE_IDS) == PLANT_RULES | generic
    assert all(re.fullmatch(r"[A-Z]-\d\d", rule_id) for rule_id in PLANT_RULE_IDS.values())
    assert (PLANT_RULE_IDS["not_a_rack_slot"], PLANT_RULE_IDS["pallet_taken"]) == ("F-08", "C-03")
    assert (PLANT_RULE_IDS["stay_on_service_node"], PLANT_RULE_IDS["wait_not_later"]) == ("F-13", "F-23")


def test_a_wait_not_later_than_now_carries_its_rule_id() -> None:
    """F-23, F-25: a ``Wait`` at the current time is an invalid decision whose diagnosis carries ``rule_id``."""
    config = sr01_config().replace("run.seed", SEED + 4)
    area = Scripted(AREA_ASSIGNMENT_TRIGGERS, lambda view: Wait(until=view.now))
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), area_assignment=area)
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (diagnosis.slot, diagnosis.rule, dict(diagnosis.inputs or {})["rule_id"]) == (
        "area_assignment",
        "wait_not_later",
        "F-23",
    )


def test_attach_receives_the_slots_own_stream() -> None:
    """R-02: ``build_plant`` calls ``attach`` once on each slot that defines it, with ``env.rng("policy.<slot>")``;
    a slot without it is left alone, and nothing is drawn."""

    class Drawing(IdleSlot):
        def __init__(self) -> None:
            self.streams: list[random.Random] = []

        def attach(self, rng: random.Random) -> None:
            self.streams.append(rng)

    class DrawingStorage:
        def __init__(self) -> None:
            self.streams: list[random.Random] = []

        def attach(self, rng: random.Random) -> None:
            self.streams.append(rng)

        def choose(self, view: Any, pallet: Any) -> tuple[()]:
            return ()

    config = sr01_config().replace("run.seed", SEED + 5)
    storage, missions = DrawingStorage(), Drawing()
    plant = plant_of(config, storage=storage, missions_c=missions)
    env = plant.env
    (stream,) = storage.streams
    assert stream is env.rng("policy.storage")
    assert stream.getstate() == random.Random(derive_seed(env.seed, "policy.storage")).getstate()
    (other,) = missions.streams
    assert other is env.rng("policy.missions_c") and other is not stream


# --- the view ------------------------------------------------------------------------------------------------------


def test_the_view_is_the_plants() -> None:
    """The plant's coordinator holds a PlantView, and its queries of the configuration, the fleets by role and the
    racks; under shared management fleets A and B are one (F-02)."""
    config = sr01_config().replace("run.seed", SEED + 6)
    plant = plant_of(config)
    view = plant.coordinator.view
    assert isinstance(view, PlantView) and plant.coordinator._view is view
    assert view.k == 1200.0 and view.config == config.with_defaults()
    assert (view.fleet_of("A"), view.fleet_of("B"), view.fleet_of("C")) == (
        plant.fleets["A"],
        plant.fleets["B"],
        plant.fleets["C"],
    )
    assert view.racks() == plant.racks and view.lines() == plant.lines and view.orders() == ()
    assert len(view.free_slots()) == 24 and view.free_slots()[0] is plant.racks[0].positions[0]
    assert view.level_height(plant.racks[0].slot(0, 0, "right", 1)) == 1.7
    with pytest.raises(ValueError, match="not a slot"):
        view.level_height(plant.areas[0].position(0, 0))
    with pytest.raises(ValueError, match="role"):
        view.fleet_of("D")  # type: ignore[arg-type]
    shared = plant_of(sr03a_config().replace("run.seed", SEED + 6))
    assert shared.coordinator.fleet_of("A") is shared.coordinator.fleet_of("B") is shared.fleets["AB"]


def test_releasable_orders_and_the_controllers_triggers() -> None:
    """P-01: ``releasable`` holds the issued orders whose release, ``appointment - k``, is not later than now, by
    (appointment, sequence); with ``k`` 600 s, order 1 (issued 600, due 1800) is releasable from 1200 and order 2
    (issued 1200) from 1800. The controller listens to the union of its barrier slots' triggers."""
    config = sr01_config().with_overrides({"production.k": 600, "run.seed": SEED + 14})
    plant = plant_of(config, orders_of(config, *SR01_ROWS[:2]), missions_ab=IdleSlot())
    env = plant.env
    seen: list[tuple[float, list[str], list[str]]] = []

    def probe() -> Iterator[simpy.Event]:
        for until in (900.0, 1250.0, 1850.0):
            yield env.timeout(until - env.now)
            view = plant.coordinator.view
            seen.append((until, [o.id for o in view.orders()], [o.id for o in view.releasable()]))

    env.process(probe())
    checked_run(plant, steps=STEPS, until=1900.0)()
    assert env.failure is None and plant.coordinator.view.k == 600.0
    assert seen == [
        (900.0, ["order-1"], []),
        (1250.0, ["order-1", "order-2"], ["order-1"]),
        (1850.0, ["order-1", "order-2"], ["order-1", "order-2"]),
    ]
    # the idle slot listens to nothing; the area assignment slot (Task 42) and missions C (Task 43) to their own sets
    assert plant.coordinator.controller.listens() == AREA_ASSIGNMENT_TRIGGERS | MISSIONS_C_TRIGGERS | REST_TRIGGERS
    assert test_controller(config).listens() == (
        AREA_ASSIGNMENT_TRIGGERS | MISSIONS_AB_TRIGGERS | MISSIONS_C_TRIGGERS | REST_TRIGGERS
    )


def test_distance_is_the_composed_legs_length_and_is_kept() -> None:
    """``distance`` is the length of plan 2's composed leg, from the chronology of SR-01's order 1: a rack slot at
    ``W0:0`` to the staging position (3, 11), entering from the left, 23.9 m (B1 loaded); the position (3, 11) to the
    dock, leaving to the right, 6.6 m (C1 loaded); the line's stand to that rack slot, 5.6 m (A loaded). A second
    call asks no router; a node of a row given as a node has no route."""
    config = sr01_config().replace("run.seed", SEED + 7)
    plant = plant_of(config)
    plant.env.activate()
    view = plant.coordinator.view
    slot, position = plant.racks[0].slot(0, 0, "left", 0), plant.areas[0].position(2, 10)
    asked: list[Any] = []
    router = view._distance_router
    route = router.route

    def counted(request: Any, traffic_view: Any) -> Any:
        asked.append(request)
        return route(request, traffic_view)

    router.route = counted  # type: ignore[method-assign]
    assert view.distance(slot, position, loaded=True) == approx(23.9)
    assert asked
    count = len(asked)
    assert view.distance(slot, position, loaded=True) == approx(23.9)
    assert len(asked) == count  # kept: no router asked
    assert view.distance(position, plant.docks[0].node, loaded=True) == approx(6.6)
    assert view.distance(plant.stands[0].position, slot, loaded=True) == approx(5.6)
    assert view.distance(slot, slot) == 0.0
    assert view.distance(position.node, plant.docks[0].node) == float("inf")
    access = nodes(plant)["SA0.0:3.in"]  # an access node given as a node: no approach leaves it, as for route_cost
    assert view.distance(access, position, loaded=True) == float("inf")


def test_route_length_of_a_vehicle_in_a_row_includes_its_head() -> None:
    """``route_length`` from a vehicle's own node in a row starts with its way out (the part of its row it entered
    by): B-1, at the end of a drop-off at (3, 11), has 21.3 m to its parking node, the length of ``distance`` from
    that position left after a drop-off."""
    config = sr01_config().replace("run.seed", SEED + 8)
    plant = plant_of(config, missions_ab=IdleSlot())
    env = plant.env
    plant.fleets["B"].rules = MissionRules()  # a scripted mission: this test reads the view, not the plant's rules
    pallet = create_pallet(plant.racks[0].slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    position = plant.areas[0].position(2, 10)
    b = plant.fleets["B"].vehicles[0]
    invariants = PlantInvariants(plant)
    seen: list[tuple[float, float]] = []

    def at_conclusion(event: MissionConcluded) -> None:
        view = plant.coordinator.view
        parking = plant.parking["B"].node
        seen.append((view.route_length(b, b.current_node, parking), view.distance(position, parking)))
        assert view.route_length(b, elsewhere.node, parking) == float("inf")

    env.bus.subscribe(at_conclusion, (MissionConcluded,))
    elsewhere = plant.areas[0].position(1, 10)  # a node of another row, which is not the vehicle's: no route
    run = checked_run(plant, steps=STEPS, until=100.0)
    plant.fleets["B"].assign(pallet, position, b)
    run()
    assert env.failure is None and invariants.checked > 0
    assert seen == [(approx(21.3), approx(21.3))]


def test_start_node_on_a_rest_move_and_past_a_rows_junction() -> None:
    """``start_node`` of a vehicle on a rest move is where an interrupt would stop it (``stop_node``); with a pick-up
    in a row whose junction that is, the node past the junction on the move's route (W69): C-1 moving up backbone C
    from ``PC`` to ``C:4`` would stop on ``C:3``, the junction of row 3, and for a mission picking up at (3, 11) it
    stops on ``C:4``."""
    config = sr01_config().replace("run.seed", SEED + 9)
    plant = plant_of(config)
    env = plant.env
    invariants = PlantInvariants(plant)
    run = checked_run(plant, steps=STEPS, until=30.0)
    fleet = plant.fleets["C"]
    c = fleet.vehicles[0]
    by_id = nodes(plant)
    position = plant.areas[0].position(2, 10)
    found: list[tuple[str, str, str]] = []

    def probe() -> Iterator[simpy.Event]:
        yield env.timeout(1.0)
        fleet.send(c, by_id["C:4"], "rest")
        for _ in range(400):
            yield env.timeout(0.05)
            if not fleet.moving(c):
                return
            view = plant.coordinator.view
            stop = fleet.executor.travels.stop_node(c)
            assert view.start_node(c) == stop
            if stop.id == "C:3":
                found.append((stop.id, view.start_node(c).id, view.start_node(c, pick_up=position).id))

    env.process(probe())
    run()
    assert env.failure is None and invariants.checked > 0
    assert found and set(found) == {("C:3", "C:3", "C:4")}


def test_free_vehicles() -> None:
    """§15: a free vehicle has no mission in progress and none queued, is not destined to charge, and is idle or on a
    rest move (F-14), in fleet order. SR-02: A-1 idle, then with a queued mission, then with it in progress; B-1 with a
    charge decided; C-1 on a rest move."""
    config = sr02_config().replace("run.seed", SEED + 15)
    plant = plant_of(config, missions_ab=IdleSlot(), charging=IdleSlot())
    env = plant.env
    pallet = create_pallet(plant.stands[0].position, plant.coordinator.skus["S1"])
    invariants = PlantInvariants(plant)
    run = checked_run(plant, steps=STEPS, until=30.0)
    view = plant.coordinator.view
    (fleet_a, fleet_b, fleet_c) = (plant.fleets[key] for key in "ABC")
    a, b, c = fleet_a.vehicles[0], fleet_b.vehicles[0], fleet_c.vehicles[0]
    assert [view.free_vehicles(fleet) for fleet in (fleet_a, fleet_b, fleet_c)] == [(a,), (b,), (c,)]  # idle
    mission = fleet_a.assign(pallet, plant.racks[0].positions[0], a)
    assert a.queue == (mission,) and view.free_vehicles(fleet_a) == ()  # queued
    fleet_b.charge(b, plant.stations["B"], 1.0)
    assert view.free_vehicles(fleet_b) == ()  # destined to charge
    fleet_c.send(c, nodes(plant)["C:4"], "rest")
    seen: list[tuple[Any, ...]] = []

    def probe() -> Iterator[simpy.Event]:
        yield env.timeout(2.0)
        seen.append((a.mission is mission, fleet_c.moving(c), view.free_vehicles(fleet_a), view.free_vehicles(fleet_c)))

    env.process(probe())
    run()
    assert env.failure is None and invariants.checked > 0
    assert seen == [(True, True, (), (c,))]  # A-1's mission in progress; C-1 on its rest move is free


def test_ready_pallets_by_appointment_ready_instant_and_line() -> None:
    """``ready_pallets`` orders the pallets awaiting their pick-up by the appointment of their batch's order, then the
    instant each was ready, then the line's index; two lines, S2 produced in 30 s. Order 1, due at 1810, is ready at
    640, after order 2's pallet, due at 1820 and ready at 625, and comes first. Within one order, S1 ready at 605 comes
    before S2 ready at 630. Two pallets of one order ready at one instant come by line index."""
    from simulatte.intralogistics.plant.config import SkuRecord
    from simulatte.intralogistics.plant.demand import Order

    def order(sequence: int, issue: float, composition: tuple[tuple[str, int], ...], appointment: float) -> Order:
        return Order(
            sequence=sequence,
            issue=issue,
            composition=composition,
            appointment=appointment,
            deviation=0.0,
            deadline=appointment + 600.0,
        )

    def ready(seed: int, s2: float, orders: list[Order]) -> list[tuple[str, str, Any, int]]:
        skus = (SkuRecord("S1"), SkuRecord("S2", pallet_production_time=s2))
        config = sr01_config().with_overrides({"production.N_lines": 2, "run.seed": seed, "demand.skus": skus})
        plant = plant_of(config, orders, missions_ab=IdleSlot())
        checked_run(plant, steps=STEPS, until=650.0)()
        view = plant.coordinator.view
        line_of = {line.pallet.id: line.index for line in plant.lines if line.pallet is not None}
        return [(dict(p.tags)["order"], p.sku.id, view.ready_at(p), line_of[p.id]) for p in view.ready_pallets()]

    first, second = order(1, 600.0, (("S2", 1),), 1810.0), order(2, 601.0, (("S1", 1),), 1820.0)
    by_appointment = ready(SEED + 16, 30, [first, second])
    assert [entry[:3] for entry in by_appointment] == [
        ("order-1", "S2", approx(640.0)),
        ("order-2", "S1", approx(625.0)),
    ]
    by_instant = ready(SEED + 17, 30, [order(1, 600.0, (("S2", 1), ("S1", 1)), 1800.0)])
    assert [entry[:3] for entry in by_instant] == [("order-1", "S1", approx(605.0)), ("order-1", "S2", approx(630.0))]
    by_line = ready(SEED + 18, 5, [order(1, 600.0, (("S1", 1), ("S2", 1)), 1800.0)])
    assert [entry[2] for entry in by_line] == [approx(605.0)] * 2 and [entry[3] for entry in by_line] == [1, 2]


def test_ordinal_is_creation_order_across_removals() -> None:
    config = sr01_config().replace("run.seed", SEED + 10)
    plant = plant_of(config)
    rack, s1 = plant.racks[0], plant.coordinator.skus["S1"]
    first = create_pallet(rack.positions[0], s1)
    second = create_pallet(rack.positions[1], s1)
    remove_pallet(second)
    third = create_pallet(rack.positions[1], s1)
    view = plant.coordinator.view
    assert [view.ordinal(pallet) for pallet in (first, second, third)] == [1, 2, 3]
    assert view.entered_at(first) is None  # created in the rack, never dropped off there


def test_the_trigger_sets() -> None:
    """F-24: the sets name ``PLACE_FREED`` (a charged vehicle leaving its station's place, W55) and ``ROW_LEFT``
    (W59); missions A and B listen to ``AISLE_LEFT`` (W72), missions C do not; missions C listen to
    ``MISSION_REVOKED`` (E-08); the members of the plant's triggers."""
    for listens in (MISSIONS_AB_TRIGGERS, MISSIONS_C_TRIGGERS):
        assert Trigger.PLACE_FREED in listens and PlantTrigger.ROW_LEFT in listens
    assert PlantTrigger.AISLE_LEFT in MISSIONS_AB_TRIGGERS and PlantTrigger.AISLE_LEFT not in MISSIONS_C_TRIGGERS
    assert PlantTrigger.MISSION_REVOKED in MISSIONS_C_TRIGGERS and PlantTrigger.MISSION_REVOKED in MISSIONS_AB_TRIGGERS
    assert AREA_ASSIGNMENT_TRIGGERS == {
        PlantTrigger.ORDER_ISSUED,
        PlantTrigger.AREA_FREED,
        PlantTrigger.PALLET_STORED,
        Trigger.TIMER,
    }
    assert REST_TRIGGERS == {Trigger.VEHICLE_IDLE, Trigger.PLACE_FREED, Trigger.WAY_FREED}
    assert {member.name: member.value for member in PlantTrigger} == {
        member: member.lower()
        for member in (
            "ORDER_ISSUED",
            "ORDER_RELEASED",
            "LINE_FREED",
            "PALLET_READY",
            "PALLET_STORED",
            "MISSION_REVOKED",
            "AREA_ASSIGNED",
            "COLUMN_OPENED",
            "PALLET_STAGED",
            "ROW_LEFT",
            "AISLE_LEFT",
            "COLUMN_DONE",
            "AREA_FREED",
            "TRUCK_IN_YARD",
            "TRUCK_ADMITTED",
            "DOCK_FREED",
            "ORDER_COMPLETED",
            "DEDICATION_ENDED",
        )
    }


def test_a_revocation_raises_mission_revoked() -> None:
    """F-10: ``PlantRules.revoked`` raises ``MISSION_REVOKED`` with the revoked mission as subject."""
    config = sr01_config().replace("run.seed", SEED + 11)
    spy = Scripted(frozenset({PlantTrigger.MISSION_REVOKED}))
    plant = plant_of(config, missions_c=spy, missions_ab=IdleSlot())
    env = plant.env
    pallet = create_pallet(plant.racks[0].slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    invariants = PlantInvariants(plant)
    run = checked_run(plant, steps=STEPS, until=10.0)
    fleet = plant.fleets["B"]
    rules = fleet.rules
    fleet.rules = MissionRules()  # a scripted B mission: this test is about the revocation, by the plant's rules
    mission = fleet.assign(pallet, plant.areas[0].position(2, 10), fleet.vehicles[0])
    fleet.rules = rules
    fleet.revoke(mission)
    run()
    assert env.failure is None and invariants.checked > 0
    revoked = PlantTrigger.MISSION_REVOKED
    assert [(t, [subject for trigger, subject in raised if trigger is revoked]) for t, raised in spy.asked] == [
        (0.0, [mission])
    ]


def test_the_rules_bind_once_and_check_nothing_unbound(monkeypatch: pytest.MonkeyPatch) -> None:
    """``PlantRules`` checks nothing until it is bound, and is bound once; ``mission_type`` reads the holder; a
    ``WarehouseRack`` with no listener forwards nothing; the coordinator refuses a rack that cannot forward its
    drop-offs."""
    from simulatte.intralogistics.plant import PlantRules, mission_type
    from simulatte.intralogistics.plant import builder as builder_module
    from simulatte.intralogistics.plant.holders import WarehouseRack
    from simulatte.intralogistics.rack import Rack

    config = sr01_config().replace("run.seed", SEED + 13)
    plant = plant_of(config)
    rules = plant.fleets["A"].rules
    assert isinstance(rules, PlantRules) and rules._coordinator is plant.coordinator
    assert all(fleet.rules is rules for fleet in plant.fleets.values())
    with pytest.raises(ValueError, match="bound"):
        rules.bind(plant.coordinator)
    rack = plant.racks[0]
    assert isinstance(rack, WarehouseRack) and type(rack).kind == "rack"
    pallet = create_pallet(rack.positions[0], plant.coordinator.skus["S1"])
    origins = (pallet, plant.stands[0].position, plant.areas[0].positions[0])
    assert [mission_type(origin) for origin in origins] == ["B", "A", "C"]
    unbound = PlantRules()
    b = plant.fleets["B"].vehicles[0]
    assert unbound.check_assign(plant.fleets["A"], pallet, plant.areas[0].positions[0], b, None) is None
    unbound.revoked(cast("Any", None))  # nothing to raise it on
    remove_pallet(pallet)
    assert mission_type(pallet) is None
    assert rules.check_assign(plant.fleets["A"], pallet, rack.positions[0], b, None) is None  # no type: no rule

    from simulatte.environment import Environment

    env = Environment(seed=SEED + 13)
    alone = WarehouseRack(env=env, name="rack-alone", aisle=[env.layout.node("N")], levels=[0.0])
    alone.dropped_off(alone.positions[0], pallet)  # no listener: nothing happens

    monkeypatch.setattr(builder_module, "WarehouseRack", Rack)
    with pytest.raises(TypeError, match="WarehouseRack"):
        plant_of(config)


# --- the gate review of parts A and B: rest under a joint controller, slot types, the view ------------------------


class JointWithoutRest(PlantController):
    """A joint controller that decides as the test slots it is given and never decides rest (F-20)."""

    def decide(self, view: PlantView) -> Iterator[Any]:
        yield from PlantController.decide(self, view)


def test_a_joint_controller_that_leaves_a_vehicle_on_a_service_node_fails() -> None:
    """F-13, F-20 (design §5.4, W56; Review Focus 5 for a joint controller): a joint controller decides rest whether or
    not it fills `rest`, so the round's end checks F-13 for it. SR-01's first order under a joint controller that
    decides as the test policies and never moves an idle vehicle: A-1 is left idle on the rack service node ``W0:2``
    after an A drop-off, and the run fails ``invalid_decision`` with slot ``controller``, rule
    ``stay_on_service_node`` and ``rule_id`` F-13. Before, ``decides_rest`` was false for it and A-1 stood there to the
    horizon with no failure."""
    config = sr01_config().replace("run.seed", SEED + 19)
    slots = vars(test_controller(config))
    names = ("area_assignment", "storage", "retrieval", "missions_ab", "missions_c", "traffic", "routing")
    controller = JointWithoutRest(**{name: slots[name] for name in names})
    assert controller.joint and controller.rest is None and controller.decides_rest
    assert not PlantController().decides_rest and PlantController(rest=NearestParking()).decides_rest
    env = plant_environment(config)
    plant = build_plant(env, config, controller=controller, demand=fixed_demand(orders_of(config, SR01_ROWS[0])))
    invariants = PlantInvariants(plant)
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=1500.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule) == (
        "invalid_decision",
        "controller",
        "stay_on_service_node",
    )
    assert dict(diagnosis.inputs or {})["rule_id"] == "F-13" and diagnosis.vehicles == ("A-1",)
    assert diagnosis.time == approx(756.9) and invariants.checked > 0  # A6 concluded (W72: 786.2 to 792.5; W77)
    (a1,) = plant.fleets["A"].vehicles
    assert a1.current_node.id == "W0:2" and a1.mission is None and not a1.queue  # W77 (was W0:1)


@pytest.mark.parametrize("slot", ["missions_ab", "missions_c"])
def test_a_missions_slot_may_not_decide_the_other_slots_missions(slot: str) -> None:
    """F-24: missions A and B decides A and B missions, missions C decides C missions. A ``missions_ab`` answer that
    assigns a pallet in staging (a C mission), and a ``missions_c`` answer that assigns a pallet in a rack (a B
    mission), fail the run with their slot, rule ``not_permitted`` and ``rule_id`` F-24, before anything is applied;
    the inputs name the mission's type."""
    config = sr01_config().replace("run.seed", SEED + 20)

    def answer(view: PlantView) -> Assign:
        if slot == "missions_ab":
            return Assign(staged, plant.areas[0].position(2, 9), plant.fleets["C"].vehicles[0])
        return Assign(stored, plant.areas[0].position(2, 10), plant.fleets["B"].vehicles[0])

    scripted = Scripted(frozenset({PlantTrigger.ORDER_ISSUED}), answer)
    slots = {"missions_ab": IdleSlot(), "missions_c": IdleSlot(), slot: scripted}
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), **slots)
    stored = create_pallet(plant.racks[0].slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    staged = create_pallet(plant.areas[0].position(2, 10), plant.coordinator.skus["S1"])
    confirmed: list[MissionConfirmed] = []
    plant.env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", slot, "not_permitted")
    assert diagnosis.time == approx(600.0)
    inputs = dict(diagnosis.inputs or {})
    assert (inputs["rule_id"], inputs["type"]) == ("F-24", "C" if slot == "missions_ab" else "B")
    assert confirmed == []


def test_apply_outside_the_round_checks_no_slot() -> None:
    """F-24, W25: the coordinator checks the slots' decisions only in its round. A script that calls
    ``coordinator.apply(AssignArea(order-1, area-0.0))`` at 610, while ``controller.asking`` still names a slot that
    may not answer it (``missions_c``, the last asked; in the round the same answer is refused ``not_permitted``, see
    ``test_an_answer_outside_its_slot_is_not_permitted``), has it applied; a second call is refused by the assignment's
    own rule, ``order_assigned_once``, raised to the caller with nothing changed."""
    config = sr01_config().replace("run.seed", SEED + 21)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot())
    env, coordinator = plant.env, plant.coordinator
    found: dict[str, Any] = {}

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(610.0)
        (order,) = plant.orders()
        coordinator.controller.asking = "missions_c"
        found["subjects"] = coordinator.apply(AssignArea(order, plant.areas[0]))
        found["area"], found["assignment"] = order.area, order.assignment
        try:
            coordinator.apply(AssignArea(order, plant.areas[1]))
        except control.InvalidDecision as error:
            found["second"] = (error.rule, order.area, order.assignment)

    env.process(script())
    checked_run(plant, steps=STEPS, until=620.0)()
    assert env.failure is None
    assert found["subjects"] == ("order-1", "area-0.0")
    assert (found["area"], found["assignment"]) == (plant.areas[0], 1)
    assert found["second"] == ("order_assigned_once", plant.areas[0], 1)


def test_the_view_shows_every_batch_by_order_sequence() -> None:
    """F-22, P-01, P-02: ``batches()`` lists every batch made so far, by the order's sequence and then composition
    order, with its state and line; the coordinator's own list is in release order. Order 2 is issued after order 1
    with an earlier appointment, so it is released first (601 against 1200) and its first batch takes the only line;
    no mission is decided, so the line keeps it."""
    config = sr01_config().replace("run.seed", SEED + 22)
    orders = [
        Order(
            sequence=1,
            issue=600.0,
            composition=(("S1", 2), ("S2", 1)),
            appointment=2400.0,
            deviation=0.0,
            deadline=3000.0,
        ),
        Order(sequence=2, issue=601.0, composition=(("S2", 1),), appointment=1801.0, deviation=0.0, deadline=2401.0),
    ]
    plant = plant_of(config, orders, area_assignment=IdleSlot(), missions_ab=IdleSlot(), missions_c=IdleSlot())
    view = plant.coordinator.view
    found: dict[float, Any] = {}

    def script() -> Iterator[simpy.Event]:
        for t in (600.5, 700.0, 1210.0):
            yield env.timeout(t - env.now)
            found[t] = [(batch.id, batch.state, batch.line) for batch in view.batches()]

    env = plant.env
    env.process(script())
    checked_run(plant, steps=STEPS, until=1220.0)()
    (line,) = plant.lines
    assert found[600.5] == []  # order 1 is issued, not released
    assert found[700.0] == [("order-2/S2", "assigned", line)]
    assert found[1210.0] == [
        ("order-1/S1", "pending", None),
        ("order-1/S2", "pending", None),
        ("order-2/S2", "assigned", line),
    ]
    assert [batch.id for batch in plant.coordinator.batches()] == ["order-2/S2", "order-1/S1", "order-1/S2"]


def test_the_view_counts_each_orders_committed_pallets_by_state() -> None:
    """F-22, C-04: ``commitment_states(order)`` counts the order's committed pallets in the five states, which sum to
    its committed count. Over SR-01's first order under the test policies, sampled every 0.5 s, its six pallets pass
    one at a time from the rack to staging (one B vehicle: in the rack, then on board), then one at a time to the truck,
    and stay delivered after the truck has left with them (2052.3); by SKU, four of S1 and two of S2."""
    config = sr01_config().replace("run.seed", SEED + 23)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]))
    env, view = plant.env, plant.coordinator.view
    assert COMMITMENT_STATES == ("in_rack", "to_staging", "in_staging", "to_truck", "delivered")
    seen: list[tuple[int, ...]] = []
    sums: set[bool] = set()

    def watch() -> Iterator[simpy.Event]:
        while True:
            yield env.timeout(0.5)
            for order in plant.orders():
                states = view.commitment_states(order)
                assert tuple(states) == COMMITMENT_STATES
                counts = tuple(states.values())
                sums.add(sum(counts) == sum(order.committed(sku) for sku, _ in order.composition))
                if any(counts) and (not seen or seen[-1] != counts):
                    seen.append(counts)

    env.process(watch())
    checked_run(plant, steps=STEPS, until=2100.0)()
    assert plant.env.failure is None and sums == {True}
    staging = [step for i in range(6) for step in ((1, 0, i, 0, 0), (0, 1, i, 0, 0))]
    loading = [step for j in range(6) for step in ((0, 0, 5 - j, 1, j), (0, 0, 5 - j, 0, j + 1))]
    assert seen == [*staging, (0, 0, 6, 0, 0), *loading]
    (order,) = plant.orders()
    assert order.loading_end == approx(2052.3) and plant.coordinator._committed_to(order) == ()
    s1, s2 = (sku for sku, _ in order.composition)
    assert dict(view.commitment_states(order, s1)) == {**dict.fromkeys(COMMITMENT_STATES, 0), "delivered": 4}
    assert dict(view.commitment_states(order, s2))["delivered"] == 2
