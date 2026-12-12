"""Commitment and B missions (companion C-03 to C-05, F-08, F-10, F-11, A-31, A-34, W59; plan 3b Task 42; acceptance
AC-03, AC-04, AC-05, AC-32, AC-40; Review Focus 2, B half).

The missions are decided by the test policies (`policies.py`), by scripted slots, or given through the fleets' commands,
which run the plant's rules.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from enum import StrEnum
from typing import Any

import pytest
import simpy

from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.control import Assign, InvalidDecision, ReplacePallet, Revoke, Wait
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveStarted,
    AgvRouted,
    AgvStateChanged,
    DecisionApplied,
    MissionConfirmed,
    ServiceEnded,
    ServiceStarted,
    TrafficWaitEnded,
    TrafficWaitStarted,
)
from simulatte.intralogistics.mission import Mission, MissionState
from simulatte.intralogistics.pallet import Pallet, PositionState, create_pallet
from simulatte.intralogistics.plant import (
    MISSIONS_AB_TRIGGERS,
    PLANT_RULE_IDS,
    AssignArea,
    ColumnOpened,
    CommitmentMade,
    CommitmentReleased,
    Plant,
    PlantController,
    PlantTrigger,
    PlantView,
    ShippingOrder,
    build_plant,
    plant_environment,
)
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.routing import ShortestDistanceRouter
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.plant.policies import OldestPallet, test_controller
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
SEED = 9950120
"""The first seed of this module's runs (test_areas holds 9950100 to 9950119)."""


def approx(value: float) -> Any:
    return pytest.approx(value, abs=1e-9)


def plant_of(config: PlantConfig, orders: Any = (), **slots: Any) -> Plant:
    env = plant_environment(config)
    return build_plant(env, config, controller=test_controller(config, **slots), demand=fixed_demand(list(orders)))


def stocked(plant: Plant, *skus: str) -> list[Pallet]:
    """A pallet of each of `skus` in the slots of rack 0 at level 0, from vertical 0, left side first."""
    rack = plant.racks[0]
    slots = [rack.slot(span, place, side, 0) for span in range(2) for place in range(3) for side in ("left", "right")]
    return [create_pallet(slot, plant.coordinator.skus[sku]) for slot, sku in zip(slots, skus, strict=False)]


def commitments(plant: Plant) -> list[tuple[str, str, str, str]]:
    """A recorder of the ``commitment.*`` events as (kind, order, pallet, mission or reason)."""
    found: list[tuple[str, str, str, str]] = []

    def record(event: Any) -> None:
        if isinstance(event, CommitmentMade):
            found.append(("made", event.order, event.pallet, event.mission))
        else:
            found.append(("released", event.order, event.pallet, event.reason))

    plant.env.bus.subscribe(record, (CommitmentMade, CommitmentReleased))
    return found


def owned(plant: Plant) -> None:
    """No reservation without an owner: every reservation and exit reservation of the plant's holders is held by a
    mission that is neither revoked nor concluded and is its vehicle's mission in progress or in its queue."""
    for holder in (*plant.stands, *plant.racks, *plant.areas):
        for position in holder.positions:
            for mission in (position.reserved_by, position.exit_reserved_by):
                if mission is None:
                    continue
                assert mission.state not in (MissionState.REVOKED, MissionState.CONCLUDED), (position.id, mission.id)
                assert mission is mission.agv.mission or mission in mission.agv.queue, (position.id, mission.id)


def assigned(plant: Plant) -> Callable[[], Iterator[simpy.Event]]:
    """A process step that waits until every issued order of `plant` has its area."""

    def wait() -> Iterator[simpy.Event]:
        while not plant.orders() or any(order.area is None for order in plant.orders()):
            yield plant.env.timeout(1.0)

    return wait


# --- SR-01: order 1 into staging -----------------------------------------------------------------------------------


B_CHRONOLOGY = [
    # pallet, origin, destination, confirmed, on board, placed, concluded
    ("pallet-0", "rack-W0/0", "area-0.0/32", 631.9, 652.5, 682.4, 682.4),
    ("pallet-1", "rack-W0/2", "area-0.0/21", 682.4, 712.3, 743.0, 743.0),
    ("pallet-2", "rack-W0/0", "area-0.0/10", 743.0, 773.7, 805.2, 805.2),
    ("pallet-3", "rack-W0/4", "area-0.0/31", 805.2, 835.8, 863.6, 863.6),
    ("pallet-4", "rack-W0/2", "area-0.0/20", 863.6, 892.3, 921.8, 921.8),
    ("pallet-5", "rack-W0/6", "area-0.0/9", 921.8, 950.4, 979.8, 979.8),
]
"""B1 to B6 of the acceptance record's "SR-01 order 1 chronology" (pallets numbered from 0, as the generic ids are)."""


def test_order_1_of_sr01_goes_to_staging() -> None:
    """F-06 to F-08, C-04, A-30, A-31, A-34, W59: SR-01's order 1 with the test policies. ``ReleaseFirstFree`` assigns
    it ``area-0.0`` at 600; ``AppointmentNearest`` and ``OldestPallet`` give B-1 its six pallets, by warehouse entry, to
    (3, 11), (2, 11), (1, 11), (3, 10), (2, 10), (1, 10), each confirmed when B-1 is free, with the times of the
    chronology; each confirmation commits its pallet (``commitment.made``), column 10 opens at the third drop-off of
    column 11 (805.2). After its last drop-off B-1, with no mission, is sent out of the area by ``NearestParking``
    (A-34). ``ROW_LEFT`` is raised, subject the area, at each departure from a row's access node (into the row and out
    to its junction) and at no other departure. ``PlantInvariants`` (C-04, A-11) hold after every event. The times are
    the hand-derived chronology's, so the test policies run with W77's aisle rule off (addendum of 2026-12-06, 20:15).
    """
    config = sr01_config().replace("run.seed", SEED)
    spy_asked: list[tuple[float, tuple[tuple[StrEnum, object | None], ...]]] = []

    class RowSpy:
        listens = frozenset({PlantTrigger.ROW_LEFT})

        def decide(self, view: PlantView) -> None:
            spy_asked.append((view.now, view.raised()))

    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), aisle_rule=False, missions_c=RowSpy())
    env = plant.env
    invariants = PlantInvariants(plant)
    confirmed: list[MissionConfirmed] = []
    opened: list[ColumnOpened] = []
    applied: list[DecisionApplied] = []
    departures: list[AgvMoveStarted] = []
    arrivals: list[AgvMoveEnded] = []
    env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    env.bus.subscribe(opened.append, (ColumnOpened,))
    env.bus.subscribe(applied.append, (DecisionApplied,))
    env.bus.subscribe(departures.append, (AgvMoveStarted,))
    env.bus.subscribe(arrivals.append, (AgvMoveEnded,))
    made = commitments(plant)
    missions: dict[str, Mission] = {}

    def keep(event: MissionConfirmed) -> None:
        agv = next(a for f in plant.fleets.values() for a in f.vehicles if a.id == event.agv)
        missions[event.mission] = next(m for m in (*agv.queue, agv.mission) if m is not None and m.id == event.mission)

    env.bus.subscribe(keep, (MissionConfirmed,))
    checked_run(plant, steps=STEPS, until=1100.0)()
    assert env.failure is None and invariants.checked > 0

    b_missions = [missions[e.mission] for e in confirmed if e.agv == "B-1"]
    assert [
        (m.pallet.id, m.origin.id, m.destination.id, m.confirmed_at, m.picked_up_at, m.dropped_off_at, m.concluded_at)
        for m in b_missions
    ] == [(*row[:3], *(approx(t) for t in row[3:])) for row in B_CHRONOLOGY]
    assert made == [("made", "order-1", m.pallet.id, m.id) for m in b_missions]
    assert [(e.t, e.order, e.area, e.column) for e in opened] == [(approx(805.2), "order-1", "area-0.0", 10)]
    (order,) = plant.orders()
    s1, s2 = (sku for sku, _ in order.composition)
    assert (order.committed(s1), order.committed(s2), order.residual(s1), order.residual(s2)) == (4, 2, 0, 0)
    assert all(order.dropped(position) for position in order.expected) and order.open_column == 10
    assert plant.coordinator.view.drop_position(order) is None

    # A-34: B-1 has no mission after its last drop-off and is sent to its parking area
    rests = [(e.t, e.subjects) for e in applied if e.slot == "rest" and e.subjects[0] == "B-1"]
    assert rests == [(approx(979.8), ("B-1", "parking-B"))]
    assert [e.t for e in arrivals if e.agv == "B-1" and e.node == "PB"][-1] == approx(1000.3)
    assert plant.fleets["B"].vehicles[0].current_node.id == "PB"

    # W59: ROW_LEFT at each departure from a row's access node, and only there
    access = {lane.nodes[end].id for lane in plant.areas[0].lanes() for end in (0, -1)}
    rows = {node.id for lane in plant.areas[0].lanes() for node in lane.nodes}
    from_access = sorted({e.t for e in departures if e.from_node in access})
    inside = {e.t for e in departures if e.from_node in rows and e.from_node not in access}
    raised = sorted(
        {t for t, pairs in spy_asked for trigger, subject in pairs if trigger is PlantTrigger.ROW_LEFT}, key=float
    )
    subjects = {subject for _, pairs in spy_asked for trigger, subject in pairs if trigger is PlantTrigger.ROW_LEFT}
    assert len(from_access) == 12 and raised == from_access  # into and out of a row for each of six drop-offs
    assert subjects == {plant.areas[0]} and inside and not inside & set(from_access)


# --- AC-03, AC-40 --------------------------------------------------------------------------------------------------


def test_ac03_a_pallet_is_committed_once() -> None:
    """AC-03 (C-03, C-04, F-08, F-25). (a) With two free B vehicles, a joint controller assigns O1 and O2 to the two
    areas and yields the B missions (P, O1) by B-1 and (P, O2) by B-2: the first is applied, the second fails with slot
    ``controller``, rule ``pallet_taken`` and ``rule_id`` C-03, the diagnosis naming P; one mission and one
    ``commitment.made``. (b) A missions slot answers (P, O1) and, asked again in the same round (the same instant),
    sees ``commitment(P)`` O1 and P out of ``stock(S1)``; no failure."""
    config = sr01_config().with_overrides({"fleets.N_B": 2, "network.parking_capacity.B": 2, "run.seed": SEED + 1})
    rows = ((600.0, (("S1", 1),)), (601.0, (("S1", 1),)))

    class Joint(PlantController):
        def __init__(self) -> None:
            super().__init__(traffic=WaitOnly(), routing=ShortestDistanceRouter())
            self.done = False

        def decide(self, view: PlantView) -> Iterator[Any]:
            if self.done or len(view.orders()) < 2:
                return
            self.done = True
            first, second = view.orders()
            yield AssignArea(first, view.areas()[0])
            yield AssignArea(second, view.areas()[1])
            b1, b2 = view.fleet_of("B").vehicles
            yield Assign(pallet, view.drop_position(first), b1)
            yield Assign(pallet, view.drop_position(second), b2)

    env = plant_environment(config)
    plant = build_plant(env, config, controller=Joint(), demand=fixed_demand(orders_of(config, *rows)))
    (pallet,) = stocked(plant, "S1")
    invariants = PlantInvariants(plant)
    confirmed: list[MissionConfirmed] = []
    env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    made = commitments(plant)
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule, diagnosis.time) == (
        "invalid_decision",
        "controller",
        "pallet_taken",
        approx(601.0),
    )
    inputs = dict(diagnosis.inputs or {})
    assert (inputs["rule_id"], inputs["pallet"], inputs["type"], inputs["order"]) == ("C-03", pallet.id, "B", "order-2")
    assert inputs["vehicle"] == "B-2"
    assert pallet.id in (diagnosis.decision or "") and invariants.checked > 0
    assert [(e.pallet, e.destination) for e in confirmed] == [(pallet.id, "area-0.0/32")]
    assert made == [("made", "order-1", pallet.id, confirmed[0].mission)]

    # (b) asked again in the same round, the slot sees its own commitment
    config = sr01_config().replace("run.seed", SEED + 2)
    seen: list[tuple[float, float, ShippingOrder | None, tuple[Pallet, ...]]] = []

    class Again:
        listens = MISSIONS_AB_TRIGGERS

        def __init__(self) -> None:
            self.answered: float | None = None  # the instant of its answer

        def decide(self, view: PlantView) -> Assign | None:
            orders = view.orders()
            if not orders or orders[0].area is None:
                return None
            if self.answered is None:
                self.answered = view.now
                return Assign(stock, view.drop_position(orders[0]), view.fleet_of("B").vehicles[0])
            if not seen:
                seen.append((self.answered, view.now, view.commitment(stock), view.stock(stock.sku)))
            return None

    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=Again())
    (stock,) = stocked(plant, "S1")
    invariants = PlantInvariants(plant)
    checked_run(plant, steps=STEPS, until=610.0)()
    assert plant.env.failure is None and invariants.checked > 0
    (order,) = plant.orders()
    assert seen == [(approx(600.0), approx(600.0), order, ())]


def test_ac40_retrieval_answers_reserve_nothing() -> None:
    """AC-40 (F-22, F-24, C-04): O1 and O2, each of one S1, assigned to the two areas; pallets P1 and P2 of S1 in the
    racks and two free B vehicles. The missions slot asks the retrieval slot for O1, then for O2 (both answer P1, P2),
    and confirms (P1, O2): only that confirmation commits P1, O1 is not served first because it was asked first, and
    the next view's ``retrieval(O1, S1)`` and ``stock(S1)`` leave P1 out. An answer that uses P1 again fails at that
    decision (``pallet_taken``, C-03)."""
    config = sr01_config().with_overrides({"fleets.N_B": 2, "network.parking_capacity.B": 2, "run.seed": SEED + 3})
    rows = ((600.0, (("S1", 1),)), (601.0, (("S1", 1),)))
    asked: list[tuple[Any, ...]] = []

    class Asker:
        listens = MISSIONS_AB_TRIGGERS

        def decide(self, view: PlantView) -> Assign | None:
            orders = view.orders()
            if len(orders) < 2 or any(order.area is None for order in orders):
                return None
            first, second = orders
            s1 = first.composition[0][0]
            b1, b2 = view.fleet_of("B").vehicles
            if not asked:
                answers = (view.retrieval(first, s1), view.retrieval(second, s1))
                asked.append((*answers, list(made)))
                return Assign(answers[1][0], view.drop_position(second), b1)
            if len(asked) == 1:
                asked.append((view.retrieval(first, s1), view.stock(s1), view.commitment(p1), list(made)))
                return Assign(p1, view.drop_position(first), b2)
            return None

    plant = plant_of(config, orders_of(config, *rows), missions_ab=Asker())
    p1, p2 = stocked(plant, "S1", "S1")
    invariants = PlantInvariants(plant)
    made = commitments(plant)
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    assert invariants.checked > 0
    first, second = plant.orders()
    (before, after) = asked
    assert before == ((p1, p2), (p1, p2), [])  # answers reserve and commit nothing
    assert made == [("made", "order-2", p1.id, "mission-0")]
    assert after == ((p2,), (p2,), second, made[:1])
    s1 = first.composition[0][0]
    assert (first.committed(s1), second.committed(s1)) == (0, 1)
    diagnosis = failed.value.diagnosis
    assert (diagnosis.slot, diagnosis.rule, diagnosis.time) == ("missions_ab", "pallet_taken", approx(601.0))
    inputs = dict(diagnosis.inputs or {})
    assert (inputs["rule_id"], inputs["pallet"], inputs["order"]) == ("C-03", p1.id, "order-1")
    assert [asked_["slot"] for asked_ in inputs["helpers"]] == ["retrieval"] * 3


def test_retrieval_answers_are_checked() -> None:
    """F-24: a retrieval answer that is not a pallet available in the racks (on a line, not a pallet, taken by a
    mission) or that repeats a pallet is ``pallet_not_available``; one of another SKU is ``wrong_sku``; each with slot
    ``retrieval``. ``OldestPallet`` orders by warehouse entry, a pallet created in a rack by its creation; a
    controller without a retrieval slot proposes nothing."""
    config = sr01_config().replace("run.seed", SEED + 4)

    def answering(*answers: Callable[[Plant], Any]) -> tuple[Plant, ShippingOrder]:
        class Fixed:
            def choose(self, view: PlantView, order: ShippingOrder, sku: Any) -> tuple[Any, ...]:
                return tuple(answer(plant) for answer in answers)

        plant = plant_of(config, retrieval=Fixed(), missions_ab=IdleSlot())
        s1 = plant.coordinator.skus["S1"]
        order = ShippingOrder("order-1", 1, 0.0, 1.0, 2.0, 0.0, ((s1, 2),), 2)
        stocked(plant, "S1", "S2")
        create_pallet(plant.stands[0].position, s1)
        return plant, order

    first = lambda plant: plant.racks[0].positions[0].pallet  # noqa: E731
    for answers, rule, words in (
        ((lambda plant: plant.stands[0].position.pallet,), "pallet_not_available", "available"),
        ((lambda plant: plant.racks[0].positions[0],), "pallet_not_available", "available"),
        ((first, first), "pallet_not_available", "twice"),
        ((lambda plant: plant.racks[0].positions[2].pallet,), "wrong_sku", "of SKU S2 for SKU S1"),
    ):
        plant, order = answering(*answers)
        with pytest.raises(InvalidDecision, match=words) as caught:
            plant.coordinator.view.retrieval(order, plant.coordinator.skus["S1"])
        assert (caught.value.rule, caught.value.slot) == (rule, "retrieval")
        assert PLANT_RULE_IDS[rule] == "C-05"

    plant = plant_of(config, retrieval=None, storage=None, uses_helpers=False, missions_ab=IdleSlot())
    s1 = plant.coordinator.skus["S1"]
    assert plant.coordinator.view.retrieval(ShippingOrder("order-1", 1, 0.0, 1.0, 2.0, 0.0, ((s1, 1),), 1), s1) == ()

    plant = plant_of(config, missions_ab=IdleSlot())
    older, newer = stocked(plant, "S1", "S1")
    assert newer.holder is plant.racks[0].positions[2]
    view = plant.coordinator.view
    s1 = plant.coordinator.skus["S1"]
    order = ShippingOrder("order-1", 1, 0.0, 1.0, 2.0, 0.0, ((s1, 2),), 2)
    assert OldestPallet().choose(view, order, s1) == (older, newer)
    plant.coordinator._entries[older] = 50.0  # entered later than the other's creation
    assert OldestPallet().choose(view, order, s1) == (newer, older)


def test_an_invalid_retrieval_answer_fails_the_round_as_the_retrieval_slots() -> None:
    """F-24, F-25: in SR-01's round at 600, ``AppointmentNearest`` asks the retrieval slot for order 1's S1 and the slot
    answers an S2 pallet: the run fails with slot ``retrieval``, rule ``wrong_sku`` and ``rule_id`` C-05, before any
    decision of the missions slot (the decision is None), with the helper's answer in the inputs; nothing is
    confirmed."""
    config = sr01_config().replace("run.seed", SEED + 14)

    class Wrong:
        def choose(self, view: PlantView, order: ShippingOrder, sku: Any) -> tuple[Pallet, ...]:
            return (other,)

    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), retrieval=Wrong())
    _, other = stocked(plant, "S1", "S2")
    confirmed: list[MissionConfirmed] = []
    plant.env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (failed.value.kind, diagnosis.slot, diagnosis.rule, diagnosis.time) == (
        "invalid_decision",
        "retrieval",
        "wrong_sku",
        approx(600.0),
    )
    assert diagnosis.decision is None
    assert str(failed.value) == (  # finding I9: what the helper answered, not None, and the SKUs named as SKUs
        f"invalid_decision: the slot retrieval answered [{other.id}]: wrong_sku: the retrieval slot answered "
        f"{other.id} of SKU S2 for SKU S1"
    )
    inputs = dict(diagnosis.inputs or {})
    assert inputs["rule_id"] == "C-05"
    assert [dict(asked) for asked in inputs["helpers"]] == [
        {"slot": "retrieval", "subject": "order-1/S1", "answers": (other.id,)}
    ]
    assert confirmed == []


def test_an_ill_typed_assign_reaches_the_fleets_refusal() -> None:
    """F-25: a missions slot that answers a B mission of a pallet already taken, with no destination (None), fails
    with the fleet's own refusal, ``pallet_taken`` (C-03), and a diagnosis: the plant's inputs read no destination."""
    config = sr01_config().replace("run.seed", SEED + 15)

    class Taken:
        listens = MISSIONS_AB_TRIGGERS

        def __init__(self) -> None:
            self.answers = 0

        def decide(self, view: PlantView) -> Assign | None:
            orders = view.orders()
            if not orders or orders[0].area is None:
                return None
            self.answers += 1
            b = view.fleet_of("B").vehicles[0]
            if self.answers == 1:
                return Assign(pallet, view.drop_position(orders[0]), b)
            return Assign(pallet, None, b)  # type: ignore[arg-type]

    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=Taken())
    (pallet,) = stocked(plant, "S1")
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (diagnosis.slot, diagnosis.rule, diagnosis.time) == ("missions_ab", "pallet_taken", approx(600.0))
    inputs = dict(diagnosis.inputs or {})
    assert (inputs["rule_id"], inputs["type"], inputs["pallet"]) == ("C-03", "B", pallet.id)
    assert "destination" not in inputs and "order" not in inputs


# --- AC-04, AC-05 --------------------------------------------------------------------------------------------------


def test_ac04_revoking_a_queued_b_mission() -> None:
    """AC-04 (C-05, F-09, F-10, A-31): B-1 has a mission in progress to (3, 11) and two queued, to (2, 11) and
    (1, 11); revoking the first queued one makes its pallet available again (in ``stock``, committed to nothing),
    raises the residual by one, gives its position back as ``drop_position``, emits ``commitment.released``
    (``revoked``), leaves the queue with the other mission, which now follows the mission in progress (its expected
    origin that mission's destination), and leaves no reservation without an owner. The two others are delivered."""
    config = sr01_config().replace("run.seed", SEED + 5)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=IdleSlot())
    p1, p2, p3 = stocked(plant, "S1", "S1", "S1")
    env = plant.env
    invariants = PlantInvariants(plant)
    made = commitments(plant)
    fleet = plant.fleets["B"]
    b = fleet.vehicles[0]
    view = plant.coordinator.view
    area = plant.areas[0]
    seen: list[Any] = []
    missions: list[Mission] = []

    def script() -> Iterator[simpy.Event]:
        yield from assigned(plant)()
        (order,) = plant.orders()
        s1 = p1.sku
        first = fleet.assign(p1, view.drop_position(order), b)
        queued = fleet.assign(p2, view.drop_position(order), b, after=first)
        last = fleet.assign(p3, view.drop_position(order), b, after=queued)
        missions.extend((first, queued, last))
        yield env.timeout(5.0)
        seen.append((first.state, view.queue(b), order.residual(s1), view.stock(s1)))
        fleet.revoke(queued)
        owned(plant)
        seen.append(
            (
                queued.state,
                view.queue(b),
                last.after,
                order.residual(s1),
                view.stock(s1),
                view.commitment(p2),
                view.drop_position(order),
            )
        )

    env.process(script())
    checked_run(plant, steps=STEPS, until=900.0)()
    assert env.failure is None and invariants.checked > 0
    first, queued, last = missions
    assert seen[0] == (MissionState.UNLOADED_TRAVEL, (queued, last), 1, ())
    assert seen[1] == (MissionState.REVOKED, (last,), first, 2, (p2,), None, area.position(1, 10))
    assert made[:3] == [("made", "order-1", p.id, m.id) for p, m in zip((p1, p2, p3), missions, strict=True)]
    assert made[3:] == [("released", "order-1", p2.id, "revoked")]
    assert (first.state, last.state) == (MissionState.CONCLUDED, MissionState.CONCLUDED)
    assert (first.destination, last.destination) == (area.position(2, 10), area.position(0, 10))
    assert p2.holder is plant.racks[0].positions[2] and plant.racks[0].positions[2].exit_reserved_by is None
    owned(plant)


@pytest.mark.parametrize("decision", ["revoke", "replace"])
def test_ac05_a_started_b_mission_keeps_its_pallet(decision: str) -> None:
    """AC-05 (F-10, F-11): a B mission confirmed at 600 is in ``unloaded_travel`` at 605; the missions slot's
    ``Revoke`` of it fails ``mission_started`` (``rule_id`` F-11) and, in a second run, its ``ReplacePallet`` fails the
    same way. Nothing is applied: the pallet is in its slot with the mission's exit reservation, still committed. The
    inputs name the order the pallet is committed to, its residual and its area (F-25)."""
    config = sr01_config().replace("run.seed", SEED + 6)

    class Late:
        listens = MISSIONS_AB_TRIGGERS

        def __init__(self) -> None:
            self.step = 0

        def decide(self, view: PlantView) -> Assign | Wait | Revoke | ReplacePallet | None:
            orders = view.orders()
            b = view.fleet_of("B").vehicles[0]
            if self.step == 0 and orders and orders[0].area is not None:
                self.step = 1
                return Assign(pallet, view.drop_position(orders[0]), b)
            if self.step == 1:
                self.step = 2
                return Wait(until=view.now + 5.0)
            if self.step == 2 and view.now >= 605.0:
                self.step = 3
                mission = b.mission
                assert mission is not None and mission.state is MissionState.UNLOADED_TRAVEL
                return Revoke(mission) if decision == "revoke" else ReplacePallet(mission, other)
            return None

    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=Late())
    pallet, other = stocked(plant, "S1", "S1")
    invariants = PlantInvariants(plant)
    made = commitments(plant)
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS, until=700.0)()
    diagnosis = failed.value.diagnosis
    assert (diagnosis.slot, diagnosis.rule, diagnosis.time) == ("missions_ab", "mission_started", approx(605.0))
    inputs = dict(diagnosis.inputs or {})
    assert (inputs["rule_id"], inputs["type"]) == ("F-11", "B") and invariants.checked > 0
    # F-25: the order its pallet is committed to, as the view shows it (Task 48)
    assert (inputs["order"], dict(inputs["residual"]), inputs["area"]) == ("order-1", {"S1": 3, "S2": 2}, "area-0.0")
    mission = plant.fleets["B"].vehicles[0].mission
    assert mission is not None and mission.state is MissionState.UNLOADED_TRAVEL
    slot = plant.racks[0].positions[0]
    assert pallet.holder is slot and slot.exit_reserved_by is mission and mission.pallet is pallet
    assert plant.coordinator.commitment(pallet) is plant.orders()[0] and made == [
        ("made", "order-1", pallet.id, mission.id)
    ]
    assert other.holder.exit_reserved_by is None


# --- AC-32 ---------------------------------------------------------------------------------------------------------


def test_ac32_a_held_node_is_waited_for_on_the_same_route() -> None:
    """AC-32 (F-30, W28; under ``WaitOnly``): A-1 drops a pallet off at ``W0:3``, level 1, from 630.8 to 641.6; B-1's
    unloaded travel from ``PB`` to a pallet at ``W0:0``, confirmed at 625, is routed through ``W0:3``. B-1 waits in
    ``traffic_wait`` from 633.0, on ``B:3``, blocked by A-1: the wait is for the aisle's zone (``aisle:W0``, W72),
    which A-1 holds while it serves at ``W0:3``, and it ends when A-1 leaves the zone by ``W0:in`` at 646.1, 4.5 s after
    the end of its service. B-1 then resumes the same route, with no new ``agv.routed`` before its pick-up. No
    failure."""
    config = sr01_config().replace("run.seed", SEED + 7)
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=IdleSlot())
    env = plant.env
    rack = plant.racks[0]
    (stock,) = stocked(plant, "S1")
    target = rack.slot(1, 0, "left", 1)
    invariants = PlantInvariants(plant)
    events: list[Any] = []
    kinds = (AgvRouted, AgvStateChanged, TrafficWaitStarted, TrafficWaitEnded, ServiceStarted, ServiceEnded)
    env.bus.subscribe(events.append, kinds)
    departures: list[AgvMoveStarted] = []
    env.bus.subscribe(departures.append, (AgvMoveStarted,))
    a, b = plant.fleets["A"].vehicles[0], plant.fleets["B"].vehicles[0]
    missions: list[Mission] = []

    def script() -> Iterator[simpy.Event]:
        while not plant.coordinator.view.ready_pallets():
            yield env.timeout(1.0)
        (ready,) = plant.coordinator.view.ready_pallets()
        missions.append(plant.fleets["A"].assign(ready, target, a))
        yield env.timeout(625.0 - env.now)
        (order,) = plant.orders()
        missions.append(plant.fleets["B"].assign(stock, plant.coordinator.view.drop_position(order), b))

    env.process(script())
    checked_run(plant, steps=STEPS, until=760.0)()
    assert env.failure is None and invariants.checked > 0
    assert target.node.id == "W0:3"
    a_mission, b_mission = missions
    (service,) = [e for e in events if isinstance(e, ServiceStarted) and e.agv == "A-1"]
    (served,) = [e for e in events if isinstance(e, ServiceEnded) and e.agv == "A-1"]
    left = [e.t for e in departures if e.agv == "A-1" and e.from_node == "W0:in"]
    (wait,) = [e for e in events if isinstance(e, TrafficWaitStarted) and e.agv == "B-1"]
    (ended,) = [e for e in events if isinstance(e, TrafficWaitEnded) and e.agv == "B-1"]
    assert (service.t, served.t, wait.t, ended.t) == (approx(630.8), approx(641.6), approx(633.0), approx(646.1))
    assert service.t < wait.t < served.t < ended.t and left[-1] == approx(ended.t)
    assert "aisle:W0" in wait.resources and wait.blockers == ("A-1",)
    (route,) = [e for e in events if isinstance(e, AgvRouted) and e.agv == "B-1" and e.t == approx(625.0)]
    assert "W0:3" in route.nodes and route.nodes[-1] == "W0:0"
    states = [(e.t, e.state) for e in events if isinstance(e, AgvStateChanged) and e.agv == "B-1"]
    assert (approx(633.0), AGVState.TRAFFIC_WAIT.name) in states
    assert (approx(646.1), AGVState.UNLOADED_TRAVEL.name) in states
    routed = [e.t for e in events if isinstance(e, AgvRouted) and e.agv == "B-1" and e.t < b_mission.picked_up_at]
    assert routed == [approx(625.0)]  # the same route before and after the wait
    assert b_mission.state is MissionState.CONCLUDED and a_mission.state is MissionState.CONCLUDED


# --- Review Focus 2 (B half), F-08 ---------------------------------------------------------------------------------


def ready_b(seed: int, *skus: str, rows: Any = (SR01_ROWS[0],), observed: bool = True) -> tuple[Plant, list[Pallet]]:
    """SR-01 with `rows` (order 1 by default), the pallets of `skus` in rack 0 and a missions slot that decides
    nothing, run to 601: the order holds ``area-0.0``. `observed`: with ``PlantInvariants``."""
    config = sr01_config().replace("run.seed", seed)
    plant = plant_of(config, orders_of(config, *rows), missions_ab=IdleSlot())
    pallets = stocked(plant, *skus)
    if observed:
        PlantInvariants(plant)
    checked_run(plant, steps=STEPS, until=601.0)()
    assert plant.orders()[0].area is plant.areas[0]
    return plant, pallets


def test_a_direct_b_mission_to_a_closed_column_is_refused() -> None:
    """Review Focus 2, B half (P3-D3, W25, A-31): ``fleet_of("B").assign`` to (3, 10) while column 10 is closed, from
    user code outside any round, raises ``InvalidDecision("wrong_position")`` and changes nothing; so does a mission
    queued after one to (3, 11), to (2, 10). Queued to (3, 10) it is the row's rule first (``lane_conflict``)."""
    plant, (p1, p2) = ready_b(SEED + 8, "S1", "S1")
    env = plant.env
    area = plant.areas[0]
    fleet = plant.coordinator.fleet_of("B")
    b = fleet.vehicles[0]
    before = env.entities.snapshot()
    confirmed: list[MissionConfirmed] = []
    env.bus.subscribe(confirmed.append, (MissionConfirmed,))
    with pytest.raises(InvalidDecision) as caught:
        fleet.assign(p1, area.position(2, 9), b)
    assert caught.value.rule == "wrong_position" and PLANT_RULE_IDS["wrong_position"] == "A-31"
    assert env.entities.snapshot() == before and confirmed == []
    assert p1.holder.exit_reserved_by is None and area.position(2, 9).state is PositionState.FREE
    first = fleet.assign(p1, area.position(2, 10), b)
    for destination, rule in ((area.position(1, 9), "wrong_position"), (area.position(2, 9), "lane_conflict")):
        snapshot = env.entities.snapshot()
        with pytest.raises(InvalidDecision) as caught:
            fleet.assign(p2, destination, b, after=first)
        assert caught.value.rule == rule and env.entities.snapshot() == snapshot
    assert b.queue == (first,) and plant.orders()[0].committed(p1.sku) == 1


def test_b_mission_refusals() -> None:
    """F-08, C-04: a B mission to a rack slot is ``not_a_staging_position``; to an area that holds no order
    ``no_order``; of a SKU the order does not request, or once its residual is 0 (also queued), ``no_residual``.
    Each changes nothing."""
    plant, (p1, p2, q1) = ready_b(SEED + 9, "S1", "S1", "S2", rows=((600.0, (("S1", 1),)),))
    env = plant.env
    fleet = plant.fleets["B"]
    b = fleet.vehicles[0]
    (order,) = plant.orders()
    first_free = order.expected[0]
    cases = [
        (p1, plant.racks[0].positions[11], "not_a_staging_position"),
        (p1, plant.areas[1].position(2, 10), "no_order"),
        (q1, first_free, "no_residual"),
    ]
    for pallet, destination, rule in cases:
        before = env.entities.snapshot()
        with pytest.raises(InvalidDecision) as caught:
            fleet.assign(pallet, destination, b)
        assert caught.value.rule == rule and env.entities.snapshot() == before
    first = fleet.assign(p1, first_free, b)
    with pytest.raises(InvalidDecision) as caught:
        fleet.assign(p2, plant.areas[0].position(1, 10), b, after=first)
    assert caught.value.rule == "no_residual" and order.residual(p1.sku) == 0
    assert (PLANT_RULE_IDS["not_a_staging_position"], PLANT_RULE_IDS["no_order"], PLANT_RULE_IDS["no_residual"]) == (
        "F-08",
        "F-08",
        "C-04",
    )


# --- C-05, F-10: another pallet ------------------------------------------------------------------------------------


def test_replacing_the_pallet_of_a_b_mission() -> None:
    """C-05, F-10: replacing the pallet of a confirmed B mission with another available pallet of the same SKU swaps
    the commitment in one step (``commitment.released`` with ``replaced``, then ``commitment.made``; the order's count
    does not change) and the exit reservation. Refused, changing nothing: a pallet of another SKU (``wrong_sku``); a
    pallet on a line (``pallet_not_available``, it is not in a rack); another pallet for an A mission
    (``not_b_mission``); a pallet staged for the order, committed to it (``pallet_committed``)."""
    plant, (p1, p2, q1) = ready_b(SEED + 10, "S1", "S1", "S2")
    env = plant.env
    made = commitments(plant)
    fleet, fleet_a = plant.fleets["B"], plant.fleets["A"]
    b, a = fleet.vehicles[0], fleet_a.vehicles[0]
    (order,) = plant.orders()
    area = plant.areas[0]
    view = plant.coordinator.view
    refused: list[tuple[str, str]] = []
    missions: list[Mission] = []

    def refuse(label: str, command: Callable[[], object]) -> None:
        before = env.entities.snapshot()
        try:
            command()
        except InvalidDecision as error:
            refused.append((label, error.rule))
        assert env.entities.snapshot() == before

    def script() -> Iterator[simpy.Event]:
        mission = fleet.assign(p1, area.position(2, 10), b)
        fleet.replace_pallet(mission, p2)
        missions.append(mission)
        refuse("other sku", lambda: fleet.replace_pallet(mission, q1))
        while not view.ready_pallets():
            yield env.timeout(1.0)
        (ready,) = view.ready_pallets()
        queued = fleet.assign(p1, view.drop_position(order), b, after=mission)
        refuse("on a line", lambda: fleet.replace_pallet(queued, ready))
        fleet.revoke(queued)
        a_mission = fleet_a.assign(ready, plant.racks[0].positions[11], a)
        refuse("an A mission", lambda: fleet_a.replace_pallet(a_mission, p1))
        fleet_a.revoke(a_mission)  # an A mission commits nothing and its revocation releases nothing (C-06)
        while mission.state is not MissionState.CONCLUDED or fleet.busy(b) or fleet.moving(b):
            yield env.timeout(1.0)
        later = fleet.assign(p1, view.drop_position(order), b)
        refuse("staged", lambda: fleet.replace_pallet(later, p2))
        missions.append(later)

    env.process(script())
    env.run(until=900.0)
    assert env.failure is None
    assert refused == [
        ("other sku", "wrong_sku"),
        ("on a line", "pallet_not_available"),
        ("an A mission", "not_b_mission"),
        ("staged", "pallet_committed"),
    ]
    first, later = missions
    assert made[:3] == [
        ("made", "order-1", p1.id, first.id),
        ("released", "order-1", p1.id, "replaced"),
        ("made", "order-1", p2.id, first.id),
    ]
    assert [entry for entry in made if entry[0] == "released"] == [
        ("released", "order-1", p1.id, "replaced"),
        ("released", "order-1", p1.id, "revoked"),
    ]
    assert first.pallet is p2 and p2.holder is area.position(2, 10) and later.pallet is p1
    assert order.committed(p1.sku) == 2 and view.commitment(p2) is order and view.commitment(p1) is order
    assert (PLANT_RULE_IDS["not_b_mission"], PLANT_RULE_IDS["wrong_sku"], PLANT_RULE_IDS["pallet_committed"]) == (
        "F-10",
        "C-05",
        "C-03",
    )


def test_the_b_phase_does_not_depend_on_observers() -> None:
    """Observers never change results: SR-01's order 1 run to 1000 with no subscriber at all stages the same pallets at
    the same positions, with the same commitment and columns, as the run observed by ``PlantInvariants``; a
    commitment swapped and released with no subscriber changes the order's counts as with one."""

    def staged(observed: bool) -> tuple[Any, ...]:
        config = sr01_config().replace("run.seed", SEED + 11)
        plant = plant_of(config, orders_of(config, SR01_ROWS[0]))
        if observed:
            PlantInvariants(plant)
        assert plant.env.wants(CommitmentMade) is observed
        checked_run(plant, steps=STEPS, until=1000.0)()
        (order,) = plant.orders()
        held = tuple((p.id, p.pallet.id if p.pallet is not None else None) for p in plant.areas[0].positions)
        return held, order.open_column, [order.committed(sku) for sku, _ in order.composition]

    assert staged(observed=False) == staged(observed=True)

    plant, (p1, p2) = ready_b(SEED + 12, "S1", "S1", observed=False)
    assert not plant.env.wants(CommitmentReleased)
    fleet = plant.fleets["B"]
    (order,) = plant.orders()
    mission = fleet.assign(p1, order.expected[0], fleet.vehicles[0])
    fleet.replace_pallet(mission, p2)
    assert plant.coordinator.commitment(p2) is order and plant.coordinator.commitment(p1) is None
    fleet.revoke(mission)
    assert order.committed(p1.sku) == 0 and plant.coordinator.commitment(p2) is None


def test_the_rules_without_a_commitment_or_a_coordinator() -> None:
    """``PlantRules`` unbound checks nothing and notifies nothing; a B mission confirmed under other rules (no
    commitment) and given another pallet under the plant's commits nothing; ``access_area`` names the area of a row's
    access node only."""
    from simulatte.intralogistics.fleet import MissionRules
    from simulatte.intralogistics.plant import PlantRules

    plant, (p1, p2) = ready_b(SEED + 13, "S1", "S1")
    fleet = plant.fleets["B"]
    b = fleet.vehicles[0]
    rules = fleet.rules
    fleet.rules = MissionRules()
    mission = fleet.assign(p1, plant.areas[0].position(2, 10), b)  # confirmed with no commitment
    fleet.rules = rules
    fleet.replace_pallet(mission, p2)
    assert plant.coordinator.commitment(p2) is None and plant.orders()[0].committed(p1.sku) == 0

    unbound = PlantRules()
    assert unbound.check_replace(mission, p1) is None
    unbound.confirmed(mission)
    unbound.replaced(mission, p1)
    unbound.departed(b, b.current_node)
    lane = plant.areas[0].lane(2)
    access_area = plant.coordinator.access_area
    assert access_area(lane.nodes[0]) is plant.areas[0] and access_area(lane.nodes[-1]) is plant.areas[0]
    assert access_area(lane.nodes[1]) is None and access_area(lane.junctions[0]) is None
