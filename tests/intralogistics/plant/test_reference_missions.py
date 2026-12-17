"""The reference mission policies: ``OldestRequestNearestVehicle`` for missions A and B and
``ByAssignmentNearestVehicle`` for missions C.

Their rules, in short. A and B requests form one queue by opening time, and the oldest that can be served is served by
the nearest free vehicle. The aisle rule: at most one active mission per rack aisle. The row rule: at most one per
staging row. A request passed over for the aisle rule reserves its aisle for the rest of the question, so that no
younger request takes it first.

The states are those of the small reference plant (``sr01_config()``) and the transverse plant (``sr03a_config()``),
run with the named policies (``named_controller``, with ``AssignAtRelease`` for area assignment) under ``WaitOnly``,
some set by scripted commands: pallets created in rack slots before the run, areas assigned by the coordinator's
``apply`` at a chosen instant (outside the round a decision is any code's command), missions given by the fleets'
commands.
Every answer of the mission slots is checked against the aisle and row rules when it is made (:class:`Checked`).
``A1`` to ``A6`` and ``B1`` to ``B6`` name order 1's A and B missions in order of confirmation, as the chronology
fixtures label them.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
import simpy

from simulatte.events import DomainEvent
from simulatte.intralogistics.agv import AGV
from simulatte.intralogistics.control import Assign
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    ChargingLeft,
    MissionConcluded,
    MissionConfirmed,
    MissionRevoked,
    PalletCreated,
    TrafficWaitStarted,
)
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import Pallet, Position, create_pallet, live_pallets
from simulatte.intralogistics.plant import (
    MISSIONS_C_TRIGGERS,
    AssignArea,
    ByAssignmentNearestVehicle,
    OldestRequestNearestVehicle,
    Plant,
    PlantTrigger,
    PlantView,
    TruckAdmitted,
    build_plant,
    builtin_demand,
    plant_environment,
)
from simulatte.intralogistics.plant import policy as policy_of
from simulatte.intralogistics.plant.config import PlantConfig
from tests.intralogistics.plant.support import (
    POINT_VEHICLES,
    SR01_ROWS,
    SR03A_ROWS,
    AsFirstWorded,
    FixedComposer,
    IdleSlot,
    PlantInvariants,
    approx,
    checked_run,
    fixed_composer,
    fixed_demand,
    named_controller,
    orders_of,
    sr01_config,
    sr02_config,
    sr03a_config,
    timed_order,
)
from tests.intralogistics.plant.test_policy_legality import lane_wait
from tests.intralogistics.plant.test_rows import SEED_7125, SEED_7144

STEPS = 200_000
"""The cap of SimPy steps of each run: the transverse plant to 3600 takes about 10,000."""


# --- Recording and checking the answers ------------------------------------------------------------------------------


def rack_side(view: PlantView, answer: Assign) -> Position | None:
    """The rack slot of an A or B answer (an A destination, a B origin); None for a C answer."""
    origin = answer.pallet.holder
    if view.aisle_of(answer.destination) is not None:
        return answer.destination
    return origin if isinstance(origin, Position) and view.aisle_of(origin) is not None else None


def staging_side(view: PlantView, answer: Assign) -> Position | None:
    """The staging position of a B or C answer (a B destination, a C origin); None for an A answer."""
    origin = answer.pallet.holder
    if view.row_of(answer.destination) is not None:
        return answer.destination
    return origin if isinstance(origin, Position) and view.row_of(origin) is not None else None


@dataclass
class Asked:
    """One question of a mission slot: the instant, the triggers raised, the answer."""

    t: float
    raised: frozenset[str]
    answer: Assign | None


def check(view: PlantView, answer: Assign, broken: list[str]) -> None:
    """The aisle and row rules: an answer names no rack slot in an aisle held for its vehicle and no staging position in
    a row held for it; each breach is added to `broken`."""
    slot = rack_side(view, answer)
    if slot is not None and view.aisle_of(slot) in view.held_aisles(answer.agv):
        broken.append(f"{view.now}: {answer!r} into the held aisle {view.aisle_of(slot)}")
    position = staging_side(view, answer)
    if position is not None and view.row_of(position) in view.held_rows(answer.agv):
        broken.append(f"{view.now}: {answer!r} into the held row {view.row_of(position)}")


class Checked(OldestRequestNearestVehicle):
    """``OldestRequestNearestVehicle`` that records each question and checks each answer as it is made."""

    def __init__(self) -> None:
        self.asked: list[Asked] = []
        self.broken: list[str] = []

    def decide(self, view: PlantView) -> Assign | None:
        answer = super().decide(view)
        if answer is not None:
            check(view, answer, self.broken)
        self.asked.append(Asked(view.now, frozenset(str(t) for t, _ in view.raised()), answer))
        return answer


class CheckedC(ByAssignmentNearestVehicle):
    """``ByAssignmentNearestVehicle`` that records each question and checks each answer as it is made."""

    def __init__(self) -> None:
        self.asked: list[Asked] = []
        self.broken: list[str] = []

    def decide(self, view: PlantView) -> Assign | None:
        answer = super().decide(view)
        if answer is not None:
            check(view, answer, self.broken)
        self.asked.append(Asked(view.now, frozenset(str(t) for t, _ in view.raised()), answer))
        return answer


@dataclass
class Run:
    """A plant with the recorded slots, its invariants and its events."""

    plant: Plant
    ab: Checked
    c: CheckedC
    invariants: PlantInvariants
    events: list[DomainEvent] = field(default_factory=list)

    @property
    def view(self) -> PlantView:
        return self.plant.coordinator.view

    def of(self, kind: type) -> list[Any]:
        return [event for event in self.events if isinstance(event, kind)]

    def confirmed(self, destination: str) -> MissionConfirmed:
        (found,) = [e for e in self.of(MissionConfirmed) if e.destination == destination]
        return found

    def lane_waits(self) -> list[TrafficWaitStarted]:
        """The waits for a row (none under these policies): ``held`` or ``gated`` by
        ``test_policy_legality.lane_wait``, read when each wait starts."""
        return [event for event, kind in self.zone_waits if kind in ("held", "gated")]

    zone_waits: list[tuple[TrafficWaitStarted, str]] = field(default_factory=list)
    """Every wait whose resources name a lane zone, with its kind (``held``, ``gated``, ``bundled`` or ``leaving``)."""

    def left(self, agv: str, prefix: str) -> list[float]:
        """The instants at which `agv` departs from a node of a zone whose id starts with `prefix` (``lane:`` or
        ``aisle:``) to a node outside every such zone: ``ROW_LEFT``, ``AISLE_LEFT``."""
        members = {
            member: zone
            for zone, spec in self.plant.network.zones.items()
            if zone.startswith(prefix)
            for member in spec["members"]
            if isinstance(member, str)
        }
        return [
            float(e.t)
            for e in self.of(AgvMoveStarted)
            if e.agv == agv and e.from_node in members and e.to_node not in members
        ]


def named_run(
    config: PlantConfig,
    orders: Any = None,
    *,
    demand: Any = None,
    lanes: bool | None = None,
    **slots: Any,
) -> Run:
    """`config` with the named policies of ``named_controller`` and ``AssignAtRelease``, under which the states of these
    tests were set (`slots` replacing them), the recorded mission slots and the fixed demand `orders` (or `demand`),
    ``PlantInvariants`` after every event."""
    ab, c = slots.pop("missions_ab", Checked()), slots.pop("missions_c", CheckedC())
    env = plant_environment(config)
    controller = named_controller(
        config, missions_ab=ab, missions_c=c, **({"area_assignment": "AssignAtRelease"} | slots)
    )
    plant = build_plant(env, config, controller=controller, demand=demand or fixed_demand(list(orders or ())))
    run = Run(plant, ab, c, PlantInvariants(plant, lanes=lanes))
    env.bus.subscribe(run.events.append, "*")
    env.bus.subscribe(lambda event: _zone_wait(plant, event, run.zone_waits), (TrafficWaitStarted,))
    return run


def _zone_wait(plant: Plant, event: TrafficWaitStarted, found: list[tuple[TrafficWaitStarted, str]]) -> None:
    kind = lane_wait(plant, event)
    if kind is not None:
        found.append((event, kind))


def stock(plant: Plant, sku: str, *slots: tuple[int, int], created: list[Pallet] | None = None) -> list[Pallet]:
    """Pallets of `sku` created before the run in the rack slots ``(rack index, slot index)``."""
    found = [create_pallet(plant.racks[rack].positions[index], plant.coordinator.skus[sku]) for rack, index in slots]
    if created is not None:
        created.extend(found)
    return found


def at(env: simpy.Environment, t: float, action: Callable[[], Any], ready: Callable[[], bool] = lambda: True) -> None:
    """Call `action` at exactly `t` from a process of its own, once `ready()` holds at that instant (the process yields
    to the other events of the instant, a bounded number of times, until it does)."""

    def script() -> Iterator[simpy.Event]:
        yield env.timeout(t - env.now)
        for _ in range(1000):
            if ready():
                break
            yield env.timeout(0)
        assert ready(), f"not ready at {t}"
        action()

    env.process(script())


def assign_area(plant: Plant, sequence: int, area: int) -> None:
    """Assign order `sequence` to area `area` by the coordinator's ``apply``, a command of any code outside the
    round."""
    order = next(order for order in plant.orders() if order.sequence == sequence)
    plant.coordinator.apply(AssignArea(order, plant.areas[area]))


def assign_at(plant: Plant, t: float, sequence: int, area: int) -> None:
    """:func:`assign_area` at `t`, once order `sequence` is issued."""
    at(plant.env, t, lambda: assign_area(plant, sequence, area), lambda: len(plant.orders()) >= sequence)


NO_RELEASE = {"production.k": 100}
"""The small reference plant's ``k`` lowered to 100 s: an order issued at 600 with the plant's lead of 1200 s is
released, and production
starts, at 1700, so that no pallet is ready before then; areas are assigned by script."""


def pallet_of(plant: Plant, pallet_id: str) -> Pallet:
    (found,) = [pallet for pallet in live_pallets(plant.env) if pallet.id == pallet_id]
    return found


def quiet(config: PlantConfig, orders: Any = (), **slots: Any) -> Plant:
    """`config` with the named policies and ``AssignAtRelease``, its mission slots deciding nothing (``IdleSlot``)
    unless given in `slots`, and the fixed demand `orders`: a state set by script, at which the test asks a policy
    itself (:func:`ask`)."""
    slots = {"area_assignment": "AssignAtRelease", "missions_ab": IdleSlot(), "missions_c": IdleSlot(), **slots}
    env = plant_environment(config)
    plant = build_plant(env, config, controller=named_controller(config, **slots), demand=fixed_demand(list(orders)))
    PlantInvariants(plant)
    return plant


def ask(plant: Plant, t: float, policy: Any, found: list[Any], before: Callable[[], Any] | None = None) -> None:
    """At `t`, after `before` (a scripted command), ask `policy` once with the plant's view and keep its answer."""

    def action() -> None:
        if before is not None:
            before()
        found.append(policy.decide(plant.coordinator.view))

    at(plant.env, t, action)


def described(answer: Assign | None) -> tuple[str, str, str] | None:
    return None if answer is None else (answer.pallet.id, answer.destination.id, answer.agv.id)


# --- The queue of requests --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("assigned", "first"),
    [(600.0, "B"), (604.0, "B"), (605.5, "A"), ("tie", "B")],
    ids=["B at 600", "B at 604", "B at 605.5", "tie at 605"],
)
def test_the_a_and_b_requests_form_one_queue_by_opening_time(assigned: float | str, first: str) -> None:
    """A and B requests in one queue by opening time, not A before B. The small reference plant with a stock pallet of
    S1 in ``rack-W0/23`` and order 1's area assigned by script; at 606 the policy is asked, A-1 and B-1 free: the A
    request of ``pallet-1`` opened at ``view.ready_at(pallet-1)`` = 605 and the B request of S1 at
    ``order.assigned_at``; the older is served. At a tie (the area assigned at the instant ``pallet-1`` is created,
    after it) the B request comes first: its key ``(605, 0, 1, 0)`` before ``(605, 1, 1)``."""
    config = sr01_config()
    plant = quiet(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot())
    (held,) = stock(plant, "S1", (0, 23))
    env = plant.env
    if assigned == "tie":

        def on(event: PalletCreated) -> None:
            if event.pallet == "pallet-1":
                at(env, env.now, lambda: assign_area(plant, 1, 0))

        env.bus.subscribe(on, (PalletCreated,))
    else:
        assign_at(plant, float(assigned), 1, 0)
    answers: list[Any] = []
    ask(plant, 606.0, OldestRequestNearestVehicle(), answers)
    checked_run(plant, steps=STEPS, until=607.0)()
    view = plant.coordinator.view
    (order,) = plant.orders()
    ready = view.ready_at(pallet_of(plant, "pallet-1"))
    assert ready == 605.0
    assert order.assigned_at == (ready if assigned == "tie" else assigned)
    (order,) = plant.orders()
    destination = order.area.positions[32].id  # row 3, column 11: the first expected position
    expected = (held.id, destination, "B-1") if first == "B" else ("pallet-1", None, "A-1")
    (answer,) = answers
    found = described(answer)
    assert found is not None and found[0] == expected[0] and found[2] == expected[2]
    if first == "B":
        assert found[1] == expected[1]
    else:
        assert view.aisle_of(answer.destination) == "aisle:W0"


def test_two_a_requests_ready_at_one_instant_go_by_ordinal() -> None:
    """The transverse plant's order 1 (S1 and S2) is released at 300 on two of the three lines, and both pallets are
    ready at 305: two A requests of one opening time, served by ``view.ordinal``, the smaller first. Asked at 305.5 with
    the four AB vehicles free and nothing assigned, the policy gives the smaller ordinal; with that pallet's mission
    confirmed by script, it gives the other (a ready pallet whose A mission is confirmed is skipped)."""
    config = sr03a_config()
    plant = quiet(config, orders_of(config, SR03A_ROWS[0]), area_assignment=IdleSlot())
    view = plant.coordinator.view
    answers: list[Any] = []
    policy = OldestRequestNearestVehicle()
    ask(plant, 305.5, policy, answers)

    def confirm_first() -> None:
        first = answers[0]
        plant.fleets["AB"].assign(first.pallet, first.destination, first.agv)

    ask(plant, 305.75, policy, answers, before=confirm_first)
    checked_run(plant, steps=STEPS, until=306.0)()
    ready = sorted(view.ready_pallets(), key=view.ordinal)
    assert len(ready) == 2 and {view.ready_at(p) for p in ready} == {305.0}
    assert [answer.pallet for answer in answers] == ready
    assert answers[0].agv is not answers[1].agv


def test_two_b_requests_go_by_sequence_then_position() -> None:
    """Two orders (issued at 600 and 600.5) assigned at one instant (``area-0.0`` and ``area-0.1`` of the small
    reference plant at 601), order 1 composed ``[(S2, 2), (S1, 4)]`` and order 2 ``[(S1, 4), (S2, 2)]``: their B
    requests share the opening time, and go by order sequence, then position in the composition. With stock of S1 only,
    order 1's request of S1 (position 1) comes before order 2's of S1 (position 0); with stock of both, order 1's
    request of S2 (position 0). Nothing is released before 1700, so no A request is open."""
    config = sr01_config().with_overrides(NO_RELEASE)
    rows = ((600.0, (("S2", 2), ("S1", 4))), (600.5, (("S1", 4), ("S2", 2))))
    for skus, expected in ((("S1",), ("S1", "area-0.0")), (("S1", "S2"), ("S2", "area-0.0"))):
        plant = quiet(config, orders_of(config, *rows), area_assignment=IdleSlot())
        for n, sku in enumerate(skus):
            stock(plant, sku, (0, 23 - n))
        answers: list[Any] = []
        assign_at(plant, 601.0, 1, 0)
        assign_at(plant, 601.0, 2, 1)
        ask(plant, 602.0, OldestRequestNearestVehicle(), answers)
        checked_run(plant, steps=STEPS, until=603.0)()
        assert [order.assigned_at for order in plant.orders()] == [601.0, 601.0]
        (answer,) = answers
        assert (answer.pallet.sku.id, answer.destination.holder.id, answer.agv.id) == (*expected, "B-1")


def test_a_b_request_without_stock_gives_way_to_the_next_sku() -> None:
    """The small reference plant's order 1 assigned at 601 with stock of S2 only: the request of S1 (position 0) has no
    candidate and the request of S2 of the same order is served; nothing is reserved for the request offered nothing."""
    config = sr01_config().with_overrides(NO_RELEASE)
    plant = quiet(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot())
    (held,) = stock(plant, "S2", (0, 23))
    answers: list[Any] = []
    assign_at(plant, 601.0, 1, 0)
    ask(plant, 602.0, OldestRequestNearestVehicle(), answers)
    checked_run(plant, steps=STEPS, until=603.0)()
    assert [described(answer) for answer in answers] == [(held.id, "area-0.0/32", "B-1")]


def test_the_nearest_vehicle_and_the_tie_by_index() -> None:
    """The nearest free vehicle by ``route_length`` from ``start_node``, ties within 1e-9 m by the fleet's order. The
    transverse plant's AB-1 and AB-2 stand on ``PA`` and AB-3 and AB-4 on ``PB``: at 305.5 the pallet of the
    smaller ordinal goes to AB-1 (at equal distance with AB-2, nearer than AB-3 and AB-4)."""
    config = sr03a_config()
    plant = quiet(config, orders_of(config, SR03A_ROWS[0]), area_assignment=IdleSlot())
    view = plant.coordinator.view
    answers: list[Any] = []
    lengths: list[list[float]] = []

    def measure() -> None:
        pallet = min(view.ready_pallets(), key=view.ordinal)
        origin = pallet.holder
        assert isinstance(origin, Position)
        vehicles = view.free_vehicles(view.fleet_of("A"))
        lengths.append([view.route_length(agv, view.start_node(agv, pick_up=origin), origin) for agv in vehicles])

    ask(plant, 305.5, OldestRequestNearestVehicle(), answers, before=measure)
    checked_run(plant, steps=STEPS, until=306.0)()
    ((ab1, ab2, ab3, ab4),) = lengths
    assert ab1 == ab2 < min(ab3, ab4)
    (answer,) = answers
    assert answer.agv.id == "AB-1"


def test_with_no_free_a_vehicle_a_b_request_is_served() -> None:
    """Under separate management (the transverse plant with fleets A of one vehicle and B of two), at 305 two pallets
    are ready and A-1 is given the first by script; asked at 306, after order 1's area is assigned at 306 with stock of
    S1 in ``rack-W1``, the policy finds the older A request without a free A vehicle and serves the younger B
    request."""
    config = sr03a_config().with_overrides(
        {"fleets.management_AB": "separate", "fleets.N_A": 1, "network.parking_capacity.A": 1}
    )
    plant = quiet(config, orders_of(config, SR03A_ROWS[0]), area_assignment=IdleSlot())
    view = plant.coordinator.view
    (held,) = stock(plant, "S1", (1, 23))
    answers: list[Any] = []

    def busy() -> None:
        pallet = min(view.ready_pallets(), key=view.ordinal)
        (slot,) = [slot for slot in view.free_slots() if view.aisle_of(slot) == "aisle:W0"][:1]
        plant.fleets["A"].assign(pallet, slot, plant.fleets["A"].vehicles[0])
        assign_area(plant, 1, 0)

    ask(plant, 306.0, OldestRequestNearestVehicle(), answers, before=busy)
    checked_run(plant, steps=STEPS, until=307.0)()
    waiting = [p for p in view.ready_pallets() if isinstance(p.holder, Position) and p.holder.exit_reserved_by is None]
    assert len(waiting) == 1 and view.ready_at(waiting[0]) == 305.0 < plant.orders()[0].assigned_at
    (answer,) = answers
    assert answer.pallet is held and answer.agv in plant.fleets["B"].vehicles


class Counting:
    """A helper slot that wraps a reference helper, forwards ``attach``, and counts its asks by subject."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.asks: list[tuple[float, str]] = []
        self.answers: list[tuple[float, str, tuple[Any, ...]]] = []

    def attach(self, rng: random.Random) -> None:
        attach = getattr(self.inner, "attach", None)  # a helper that draws has one
        if attach is not None:
            attach(rng)

    def choose(self, view: PlantView, *args: Any) -> tuple[Any, ...]:
        subject = "/".join(getattr(arg, "id", str(arg)) for arg in args)
        answer = tuple(self.inner.choose(view, *args))
        self.asks.append((view.now, subject))
        self.answers.append((view.now, subject, answer))
        return answer


def test_no_helper_draw_without_a_free_vehicle_and_one_ask_per_request() -> None:
    """A helper is asked, and its stream drawn, only for a request that a free vehicle could serve: in the small
    reference plant to 3600 with ``RandomNearestSlot`` and
    ``RandomPallet``, at every question of the missions A and B slot the stream ``policy.storage`` is unchanged when no
    A vehicle is free, and ``policy.retrieval`` when no B vehicle is free; each helper is asked at most once per
    subject (a pallet, an order and SKU) and question; and both streams were drawn from."""
    config = sr01_config()
    env = plant_environment(config)
    storage, retrieval = (
        Counting(policy_of("storage", "RandomNearestSlot")),
        Counting(policy_of("retrieval", "RandomPallet")),
    )
    found: list[tuple[bool, bool, bool, bool]] = []
    repeated: list[str] = []

    class Watched(OldestRequestNearestVehicle):
        def decide(self, view: PlantView) -> Assign | None:
            a_free = bool(view.free_vehicles(view.fleet_of("A")))
            b_free = bool(view.free_vehicles(view.fleet_of("B")))
            states = env.rng("policy.storage").getstate(), env.rng("policy.retrieval").getstate()
            asked = len(storage.asks), len(retrieval.asks)
            answer = super().decide(view)
            for helper, start in ((storage, asked[0]), (retrieval, asked[1])):
                subjects = [subject for _, subject in helper.asks[start:]]
                if len(subjects) != len(set(subjects)):
                    repeated.append(f"{view.now}: {subjects}")
            after = env.rng("policy.storage").getstate(), env.rng("policy.retrieval").getstate()
            found.append((a_free, b_free, states[0] != after[0], states[1] != after[1]))
            return answer

    controller = named_controller(
        config, area_assignment="AssignAtRelease", missions_ab=Watched(), storage=storage, retrieval=retrieval
    )
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    checked_run(plant, steps=STEPS)()
    assert env.failure is None and repeated == []
    assert not any(drawn for a_free, _, drawn, _ in found if not a_free)
    assert not any(drawn for _, b_free, _, drawn in found if not b_free)
    assert any(drawn for _, _, drawn, _ in found) and any(drawn for *_, drawn in found)
    assert any(not a_free for a_free, *_ in found) and any(not b_free for _, b_free, *_ in found)


def test_the_storage_helpers_second_slot_when_the_first_is_in_a_held_aisle() -> None:
    """In the transverse plant the two pallets ready at 305 go to AB-1 and AB-2 in
    one round. ``RandomNearestSlot`` ranks the slots of ``rack-W0`` first; AB-1's mission holds ``aisle:W0``, so the
    storage answer for the second pallet starts with a slot of that aisle, held for AB-2, and the A mission takes the
    first slot of the answer outside it, in ``aisle:W1``. That question spends one storage draw."""
    config = sr03a_config()
    env = plant_environment(config)
    storage = Counting(policy_of("storage", "RandomNearestSlot"))
    draws: list[tuple[float, bool]] = []
    held: list[frozenset[str]] = []

    class Watched(Checked):
        def decide(self, view: PlantView) -> Assign | None:
            before = random.Random()
            before.setstate(env.rng("policy.storage").getstate())
            answer = super().decide(view)
            before.random()
            draws.append((view.now, before.getstate() == env.rng("policy.storage").getstate()))
            if answer is not None:
                held.append(view.held_aisles(answer.agv))
            return answer

    watched = Watched()
    controller = named_controller(config, missions_ab=watched, storage=storage, area_assignment=IdleSlot())
    plant = build_plant(env, config, controller=controller, demand=fixed_demand(orders_of(config, SR03A_ROWS[0])))
    PlantInvariants(plant)
    checked_run(plant, steps=STEPS, until=306.0)()
    view = plant.coordinator.view
    first, second = [asked.answer for asked in watched.asked if asked.answer is not None]
    assert (first.agv.id, second.agv.id) == ("AB-1", "AB-2") and watched.broken == []
    assert view.aisle_of(first.destination) == "aisle:W0"
    (_, _, slots) = [entry for entry in storage.answers if entry[1] == second.pallet.id][-1]
    assert view.aisle_of(slots[0]) == "aisle:W0" and "aisle:W0" in held[1]
    outside = [slot for slot in slots if view.aisle_of(slot) not in held[1]]
    assert second.destination is outside[0] and view.aisle_of(second.destination) == "aisle:W1"
    second_question = [ok for t, ok in draws if t == 305.0][1]
    assert second_question  # exactly one draw in the question that gave the second mission


def test_under_shared_management_a_and_b_draw_on_one_pool() -> None:
    """In the transverse plant (shared management of A and B) the A and B requests are served from the one AB fleet:
    every A and B answer names a vehicle of it, and each of the four AB vehicles is given A and B missions over the
    run."""
    run = named_run(sr03a_config(), orders_of(sr03a_config(), *SR03A_ROWS))
    checked_run(run.plant, steps=STEPS)()
    assert run.plant.env.failure is None
    view = run.view
    fleet = view.fleet_of("A")
    assert fleet is view.fleet_of("B")
    answers = [asked.answer for asked in run.ab.asked if asked.answer is not None]
    assert answers and all(answer.agv in fleet.vehicles for answer in answers)
    kinds: dict[str, set[str]] = {}
    for event in run.of(MissionConfirmed):
        if event.agv.startswith("AB-"):
            kinds.setdefault(event.agv, set()).add("A" if event.origin.startswith("stand") else "B")
    assert kinds == dict.fromkeys(("AB-1", "AB-2", "AB-3", "AB-4"), {"A", "B"})


# --- Missions C -------------------------------------------------------------------------------------------------------


def test_the_c_slot_by_decreasing_row() -> None:
    """The small reference plant's order 1 is loaded from its pick columns by decreasing row, column 11 then column 10
    (``area-0.0/32``, ``/21``, ``/10``, ``/31``, ``/20``, ``/9``), every C mission by C-1, the first at the truck's
    admission at 1800."""
    config = sr01_config()
    run = named_run(config, orders_of(config, SR01_ROWS[0]))
    checked_run(run.plant, steps=STEPS, until=2100.0)()
    answers = [(a.t, described(a.answer)) for a in run.c.asked if a.answer is not None]
    assert [answer[0] for _, answer in answers] == [_at(run, n) for n in (32, 21, 10, 31, 20, 9)]
    assert {answer[2] for _, answer in answers} == {"C-1"} and answers[0][0] == 1800.0
    assert run.c.broken == [] and run.plant.orders()[0].completed


def _at(run: Run, index: int) -> str:
    """The id of the pallet that order 1's B mission dropped at ``area-0.0/<index>``."""
    return run.confirmed(f"area-0.0/{index}").pallet


class Dedication(CheckedC):
    """``ByAssignmentNearestVehicle`` that records, at each answer, the dedication the view shows before it is applied:
    the truck's dedicated vehicle, the chosen vehicle's truck, and the docked orders of smaller assignment that had a
    pallet and a truck position (with the vehicles the dedication allowed them)."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[tuple[Assign, AGV | None, object, list[str]]] = []

    def decide(self, view: PlantView) -> Assign | None:
        holders = {id(order): view.dedicated_to(order.truck) for order in view.orders() if order.truck is not None}
        answer = super().decide(view)
        if answer is not None:
            order = next(o for o in view.orders() if o.truck is not None and answer.destination.holder is o.truck)
            earlier = [
                o.id
                for o in view.orders()
                if o.truck is not None
                and (o.assignment or 0) < (order.assignment or 0)
                and view.truck_position(o) is not None
                and any(
                    view.row_of(p.holder) not in view.held_rows(agv)
                    for p in view.pick_pallets(o)
                    for agv in view.free_vehicles(view.fleet_of("C"))
                    if agv is view.dedicated_to(o.truck)
                    or (view.dedicated_to(o.truck) is None and view.dedication(agv) is None)
                )
            ]
            self.seen.append((answer, holders[id(order)], view.dedication(answer.agv), earlier))
        return answer


def test_the_c_slot_by_assignment_and_dedication() -> None:
    """The transverse plant with dedicated management of fleet C. At every C answer the vehicle is the truck's dedicated
    vehicle when it has one, and otherwise a vehicle dedicated to no truck (a vehicle dedicated elsewhere is never
    chosen); no docked order of smaller assignment sequence had a pallet that a vehicle allowed to it could take outside
    a held row. Trucks of both docks are loaded, and at some answers both are at their docks."""
    config = sr03a_config().replace("fleets.management_C", "dedicated")
    c = Dedication()
    run = named_run(config, orders_of(config, *SR03A_ROWS), missions_c=c)
    checked_run(run.plant, steps=STEPS)()
    assert run.plant.env.failure is None and c.broken == [] and run.lane_waits() == []
    assert len(c.seen) >= 20
    for answer, holder, dedication, earlier in c.seen:
        truck = answer.destination.holder
        assert answer.agv is holder if holder is not None else dedication is None
        assert dedication in (None, truck)
        assert earlier == []
    assert sum(order.completed for order in run.plant.orders()) >= 5


def test_the_c_slot_is_asked_after_a_mission_revoked() -> None:
    """The missions C slot listens to ``MISSION_REVOKED``. In the small reference plant B-1 is given two B missions by
    script at 601, the second queued; its revocation at 610 raises ``MISSION_REVOKED``, and
    ``ByAssignmentNearestVehicle`` is asked at 610 with it raised (and answers None: no truck is at a dock)."""
    config = sr01_config().with_overrides(NO_RELEASE)
    asked: list[tuple[float, frozenset[str], Any]] = []

    class Spy(ByAssignmentNearestVehicle):
        def decide(self, view: PlantView) -> Assign | None:
            answer = super().decide(view)
            asked.append((view.now, frozenset(str(t) for t, _ in view.raised()), answer))
            return answer

    assert PlantTrigger.MISSION_REVOKED in Spy.listens and Spy.listens == MISSIONS_C_TRIGGERS
    plant = quiet(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot(), missions_c=Spy())
    first, second = stock(plant, "S1", (0, 23), (0, 22))
    fleet, view = plant.fleets["B"], plant.coordinator.view
    queued: list[Mission] = []

    def two() -> None:
        assign_area(plant, 1, 0)
        (order,) = plant.orders()
        agv = fleet.vehicles[0]
        mission = fleet.assign(first, view.drop_position(order), agv)
        queued.append(fleet.assign(second, view.drop_position(order), agv, after=mission))

    at(plant.env, 601.0, two, lambda: bool(plant.orders()))
    at(plant.env, 610.0, lambda: fleet.revoke(queued[0]))
    checked_run(plant, steps=STEPS, until=611.0)()
    assert [(t, answer) for t, raised, answer in asked if "mission_revoked" in raised] == [(610.0, None)]


def test_a_charged_vehicle_is_free_when_it_leaves_its_station() -> None:
    """In the small plant with batteries (``sr02_config()``: battery active, initial charge 0.2, ``ThresholdThenFull``)
    A-1 charges from the start and is not free until it leaves station A; the line's first pallet, ready at 605, gets
    its A mission at the instant of A-1's ``charging.left``, through ``PLACE_FREED``, at 814.1."""
    config = sr02_config()
    run = named_run(config, orders_of(config, SR01_ROWS[0]))
    checked_run(run.plant, steps=STEPS, until=900.0)()
    assert run.plant.env.failure is None
    left = [float(e.t) for e in run.of(ChargingLeft) if e.agv == "A-1"]
    first = next(e for e in run.of(MissionConfirmed) if e.agv == "A-1")
    assert first.origin == "stand-L1/0" and first.pallet == "pallet-0"  # the line's first pallet, ready at 605
    assert float(first.t) == left[0] == approx(814.1)  # A-1 leaves station A at 814.1 s
    (asked,) = [a for a in run.ab.asked if a.t == first.t and a.answer is not None]
    assert "place_freed" in asked.raised


# --- The aisle rule and the order of service
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("config", "rows"),
    [(sr01_config(), SR01_ROWS), (sr03a_config(), SR03A_ROWS)],
    ids=["sr01", "sr03a"],
)
def test_a_held_aisle_is_never_assigned(config: PlantConfig, rows: Any) -> None:
    """In runs of the small reference plant and the transverse plant to 3600 under ``WaitOnly``, no answer of the
    missions slots names a rack slot in an aisle held for its vehicle (nor a staging position in a row held for it),
    checked at each answer as ``test_aisles.py`` does; no wait for a lane zone starts."""
    run = named_run(config, orders_of(config, *rows))
    checked_run(run.plant, steps=STEPS)()
    assert run.plant.env.failure is None and run.plant.env.now == 3600.0
    assert run.ab.broken == [] and run.c.broken == [] and run.lane_waits() == []
    assert sum(asked.answer is not None for asked in run.ab.asked) >= 30


def test_a_request_passed_over_is_confirmed_at_aisle_left() -> None:
    """In the small reference plant, at 631.9 A-1 concludes its first A mission standing in ``aisle:W0``; the B request
    of S1 (open since 600) is passed over and reserves the aisle, so the A request of ``pallet-2`` is not served and A-1
    is sent to rest. B1 is confirmed at A-1's ``AISLE_LEFT``, 633.449, not later; the next A mission is confirmed at
    B-1's ``AISLE_LEFT`` after its pick-up, 660.349: the release each waits for."""
    config = sr01_config()
    run = named_run(config, demand=builtin_demand(composer=FixedComposer()))
    checked_run(run.plant, steps=STEPS, until=700.0)()
    at_6319 = [a for a in run.ab.asked if a.t == approx(631.9)]
    assert at_6319 and all(a.answer is None for a in at_6319)
    a_left, b_left = run.left("A-1", "aisle:"), run.left("B-1", "aisle:")
    b1 = next(e for e in run.of(MissionConfirmed) if e.agv == "B-1")
    a2 = [e for e in run.of(MissionConfirmed) if e.agv == "A-1"][1]
    # the hand-derived chronology of the named policies: 631.9 + s and 654.049 + 6.3, s = sqrt(2.4)
    assert float(b1.t) == a_left[0] == approx(633.4491933384829)
    assert float(a2.t) == b_left[0] == approx(660.3491933384829)
    asked = next(a for a in run.ab.asked if a.t == b1.t and a.answer is not None)
    assert "aisle_left" in asked.raised


@pytest.mark.parametrize(
    ("assigned", "served"),
    [(630.0, "A"), ("tie", "B"), (620.0, "B")],
    ids=["A older", "tie", "B older"],
)
def test_the_oldest_request_first_across_fleets(assigned: float | str, served: str) -> None:
    """The small reference plant with a stock pallet of S1 in ``rack-W0/23``; A-1's first A mission holds ``aisle:W0``
    from 605; the A request of ``pallet-2`` opens at 625.3 and the B request of S1 when order 1 is assigned by script.
    The older request is served first whatever its fleet: assigned at 630, the A request at 631.9 (A-1 concludes in the
    aisle, which is not held for itself) and B1 after A2; assigned at 625.3, the instant ``pallet-2`` is created (a tie
    of opening times), or at 620, the B request at A-1's ``AISLE_LEFT`` (633.449) and A2 at B-1's ``AISLE_LEFT``."""
    config = sr01_config()
    run = named_run(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot())
    (held,) = stock(run.plant, "S1", (0, 23))
    env = run.plant.env
    if assigned == "tie":

        def on(event: PalletCreated) -> None:
            if event.pallet == "pallet-2":
                at(env, env.now, lambda: assign_area(run.plant, 1, 0))

        env.bus.subscribe(on, (PalletCreated,))
    else:
        assign_at(run.plant, float(assigned), 1, 0)
    checked_run(run.plant, steps=STEPS, until=800.0)()
    assert run.plant.env.failure is None and run.ab.broken == []
    (order,) = run.plant.orders()
    pallet_2 = next(e for e in run.of(PalletCreated) if e.pallet == "pallet-2")
    assert float(pallet_2.t) == approx(625.3)
    if assigned == "tie":
        assert order.assigned_at == float(pallet_2.t)
    b1 = next(e for e in run.of(MissionConfirmed) if e.pallet == held.id)
    a2 = next(e for e in run.of(MissionConfirmed) if e.pallet == "pallet-2")
    if served == "A":
        assert float(a2.t) == approx(631.9) and float(b1.t) > float(a2.t)
    else:
        a_left, b_left = run.left("A-1", "aisle:"), run.left("B-1", "aisle:")
        assert float(b1.t) == a_left[0] == approx(633.4491933384829)  # the hand chronology's 631.9 + sqrt(2.4)
        assert float(a2.t) == b_left[0] > float(b1.t)


def test_a_passed_over_request_keeps_its_place() -> None:
    """The small reference plant with a stock pallet of S1 in ``rack-W0/23`` and order 1 assigned at 620, while A-1's
    first A mission holds ``aisle:W0``: the B request is passed over at 620, at 625.3 (``pallet-2`` ready) and at 631.9,
    each time reserving the aisle, and is served at A-1's ``AISLE_LEFT``, before the younger A request of ``pallet-2``
    for the same aisle, which is served at B-1's ``AISLE_LEFT``."""
    config = sr01_config()
    run = named_run(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot())
    (held,) = stock(run.plant, "S1", (0, 23))
    assign_at(run.plant, 620.0, 1, 0)
    checked_run(run.plant, steps=STEPS, until=800.0)()
    passed = [a.t for a in run.ab.asked if 620.0 <= a.t < 633.0 and a.answer is None]
    assert {round(t, 6) for t in passed} >= {620.0, 625.3, 631.9}
    b1 = next(e for e in run.of(MissionConfirmed) if e.pallet == held.id)
    a2 = next(e for e in run.of(MissionConfirmed) if e.pallet == "pallet-2")
    assert float(b1.t) == run.left("A-1", "aisle:")[0] and float(a2.t) == run.left("B-1", "aisle:")[0]


class Holding:
    """The plant's view with `held_aisles`, `held_rows` and `free_vehicles` replaced for some vehicles and fleets."""

    def __init__(
        self,
        view: PlantView,
        *,
        held: dict[str, frozenset[str]],
        no_free: tuple[str, ...] = (),
        rows: dict[str, frozenset[str]] | None = None,
    ) -> None:
        self.view, self.held, self.no_free, self.rows = view, held, no_free, rows or {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self.view, name)

    def held_aisles(self, agv: AGV) -> frozenset[str]:
        return self.held.get(agv.id, self.view.held_aisles(agv))

    def held_rows(self, agv: AGV) -> frozenset[str]:
        return self.rows.get(agv.id, self.view.held_rows(agv))

    def free_vehicles(self, fleet: Any) -> tuple[AGV, ...]:
        return () if fleet.id in self.no_free else self.view.free_vehicles(fleet)


@pytest.mark.parametrize(
    ("config", "row", "held", "no_free", "expected"),
    [
        (sr01_config(), SR01_ROWS[0], {}, (), "B"),
        (sr01_config(), SR01_ROWS[0], {"B-1": frozenset({"aisle:W0"})}, (), None),
        (sr01_config(), SR01_ROWS[0], {"B-1": frozenset({"aisle:W0"})}, ("fleet-B",), "aisle:W0"),
        (sr03a_config(), SR03A_ROWS[0], {f"AB-{n}": frozenset({"aisle:W0"}) for n in range(1, 5)}, (), "aisle:W1"),
    ],
    ids=["served", "same aisle reserved", "no free B vehicle", "another aisle"],
)
def test_a_request_passed_over_for_its_aisle_reserves_it_within_the_question(
    config: PlantConfig, row: Any, held: dict[str, Any], no_free: tuple[str, ...], expected: str | None
) -> None:
    """The reservation at one question, asked 6 s after order 1's issue with the view's ``held_aisles`` and
    ``free_vehicles`` replaced for some vehicles and fleets (:class:`Holding`): order 1's B request (assigned 1 s after
    the issue, stock of S1 in the first rack's last slot, in ``aisle:W0``) is older than the A request of the line's
    first pallet (ready 5 s after the issue). In the small reference plant the B request is served when nothing holds
    its aisle. Passed over for the aisle rule (``aisle:W0`` held for B-1), it reserves the aisle, and the younger A
    request, whose slots are all in that aisle, is not served: None. Offered no candidate (no free B vehicle), it
    reserves nothing, and the A request is served in the same aisle. In the transverse plant, with ``aisle:W0`` held for
    every AB vehicle, the A request passes over the slots of the reserved aisle at the head of its storage answer and
    takes the first slot in ``aisle:W1``."""
    orders = orders_of(config, row)
    plant = quiet(config, orders, area_assignment=IdleSlot())
    stock(plant, "S1", (0, 23))
    issue = orders[0].issue
    answers: list[Any] = []
    assign_at(plant, issue + 1, 1, 0)

    def question() -> None:
        answers.append(
            OldestRequestNearestVehicle().decide(Holding(plant.coordinator.view, held=held, no_free=no_free))
        )

    at(plant.env, issue + 6, question)
    checked_run(plant, steps=STEPS, until=issue + 7)()
    (answer,) = answers
    view = plant.coordinator.view
    if expected is None:
        assert answer is None
    elif expected == "B":
        assert answer.agv.id == "B-1" and view.row_of(answer.destination) is not None
    else:
        origin = answer.pallet.holder
        assert isinstance(origin, Position) and origin.holder.id.startswith("stand")
        assert view.aisle_of(answer.destination) == expected


def test_as_first_worded_reserves_nothing() -> None:
    """``AsFirstWorded`` (``named.py``; the variant that measures what the reservation costs): with the reservation
    off, the small reference plant's A-1 takes the A request of ``pallet-2`` at 631.9, standing in the aisle, and the
    first B mission waits until A-1 has stored the line's six pallets: it is confirmed at 760.3."""
    config = sr01_config()
    run = named_run(config, demand=builtin_demand(composer=FixedComposer()), missions_ab=AsFirstWorded())
    checked_run(run.plant, steps=STEPS, until=800.0)()
    a2 = [e for e in run.of(MissionConfirmed) if e.agv == "A-1"][1]
    b1 = next(e for e in run.of(MissionConfirmed) if e.agv == "B-1")
    # derived by hand for the policy without the reservation: the second A mission at 631.9, the first B at 760.3
    assert float(a2.t) == approx(631.9) and float(b1.t) == approx(760.3)


# --- The row rule
# ------------------------------------------------------------------------------------------------------

Q4 = {"demand.Q": 4, "demand.composition": fixed_composer(("S1", 2), ("S2", 2))}
"""The small reference plant with orders of four pallets: an order's last pallet is in row 3 of column 10, where the
next order assigned to the area drops its first pallet (row 3 of column 11)."""
Q4_ROWS = tuple((600.0 * n, (("S1", 2), ("S2", 2))) for n in range(1, 7))


@pytest.mark.parametrize(
    ("overrides", "rows"),
    [
        (
            {"fleets.N_B": 2, "fleets.N_C": 2, "network.parking_capacity.B": 2, "network.parking_capacity.C": 2},
            SR01_ROWS,
        ),
        (Q4, Q4_ROWS),
    ],
    ids=["two B and two C vehicles", "orders of four pallets"],
)
def test_a_held_row_is_never_assigned(overrides: dict[str, Any], rows: Any) -> None:
    """In runs of the small reference plant with two B and two C vehicles, and with orders of four pallets, to 3600
    under ``WaitOnly``, no answer of the mission slots names a staging position in a row held for its vehicle (nor a
    rack slot in an aisle held for it), no wait for a lane zone starts and the invariants hold (at most one vehicle on a
    row's nodes). With two C vehicles, at the admission of order 1's truck (1800) C-1 is given the pallet of row 3 and
    C-2 the pallet of row 2 of column 11, both in one round."""
    config = sr01_config().with_overrides(overrides)
    run = named_run(config, orders_of(config, *rows))
    checked_run(run.plant, steps=STEPS)()
    assert run.plant.env.failure is None and run.plant.env.now == 3600.0
    assert run.ab.broken == [] and run.c.broken == [] and run.lane_waits() == []
    assert sum(order.completed for order in run.plant.orders()) >= 3
    if "fleets.N_C" in overrides:
        first = [(float(e.t), e.origin, e.agv) for e in run.of(MissionConfirmed) if e.agv.startswith("C-")][:2]
        assert first == [(1800.0, "area-0.0/32", "C-1"), (1800.0, "area-0.0/21", "C-2")]  # rows 3 and 2


def test_a_held_row_is_never_assigned_while_a_b_vehicle_stands_in_it() -> None:
    """The small reference plant with two B vehicles, order 1 (six pallets of S1) on ``area-0.0`` and order 2 on
    ``area-0.1``, assigned at 601, with missions given by script at 601: B-2 to ``area-0.1/32`` and then, queued, to
    ``area-0.0/32``; B-1 to ``area-0.0/21`` and then ``/10``. B-2's drop-off at ``area-0.0/32`` is the third of column
    11 and opens column 10: the next drop position, ``area-0.0/31``, is in row 3, where B-2 stands. B-1, free on ``PB``,
    is the nearest free B vehicle to the stock pallet, and the row is held for it (``held_rows`` leaves out B-2 itself):
    the policy answers None. The B mission is confirmed at the instant of B-2's ``ROW_LEFT``, its departure from the
    row's access node on its rest move; no wait for a lane zone. Nothing is released before 1700."""
    config = sr01_config().with_overrides({"fleets.N_B": 2, "network.parking_capacity.B": 2, **NO_RELEASE})
    run = named_run(config, orders_of(config, (600.0, (("S1", 6),)), (600.5, (("S2", 6),))), area_assignment=IdleSlot())
    plant, view = run.plant, run.view
    s1 = stock(plant, "S1", (0, 0), (0, 1), (0, 4), (0, 5))
    (s2,) = stock(plant, "S2", (0, 23))
    fleet = plant.fleets["B"]
    b1, b2 = fleet.vehicles
    scripted: list[Mission] = []

    def script() -> None:
        assign_area(plant, 1, 0)
        assign_area(plant, 2, 1)
        one, two = plant.orders()
        first = fleet.assign(s2, view.drop_position(two), b2)
        scripted.append(fleet.assign(s1[3], view.drop_position(one), b2, after=first))
        third = fleet.assign(s1[0], view.drop_position(one), b1)
        fleet.assign(s1[1], view.drop_position(one), b1, after=third)

    at(plant.env, 601.0, script, lambda: len(plant.orders()) == 2)
    checked_run(plant, steps=STEPS, until=900.0)()
    assert plant.env.failure is None and run.ab.broken == [] and run.lane_waits() == []
    (dropped,) = scripted
    assert dropped.destination.id == "area-0.0/32" and dropped.concluded_at is not None
    at_drop = [a for a in run.ab.asked if a.t == dropped.concluded_at]
    assert at_drop and all(a.answer is None for a in at_drop) and "column_opened" in at_drop[0].raised
    confirmed = run.confirmed("area-0.0/31")
    (left,) = [t for t in run.left("B-2", "lane:") if dropped.concluded_at < t <= float(confirmed.t)]
    assert float(confirmed.t) == left
    between = [a for a in run.ab.asked if dropped.concluded_at <= a.t < left]
    assert all(a.answer is None for a in between)


def test_a_held_row_is_never_assigned_until_the_c_mission_concludes() -> None:
    """The small reference plant with orders of four pallets. Order 1's last pallet is picked from ``area-0.0/31``
    (row 3), which frees the area: order 3 is assigned to it at once, and its first drop position, ``area-0.0/32``, is
    in row 3, held by the C mission until it concludes at the truck. The policy answers None at the assignment and at
    C-1's ``ROW_LEFT`` out of row 3 (the departure between the C mission's confirmation and its conclusion; 1940.7 in
    this run), and the B mission is confirmed at the instant of the C mission's ``mission.concluded`` (1965.1 in this
    run), through its ``VEHICLE_IDLE``. The instants are read from the run's events, not pinned."""
    config = sr01_config().with_overrides(Q4)
    run = named_run(config, orders_of(config, *Q4_ROWS))
    checked_run(run.plant, steps=STEPS, until=2100.0)()
    assert run.plant.env.failure is None and run.ab.broken == [] and run.lane_waits() == []
    last_c = next(e for e in run.of(MissionConfirmed) if e.origin == "area-0.0/31" and e.agv == "C-1")
    concluded = next(e for e in run.of(MissionConcluded) if e.mission == last_c.mission)
    b = next(e for e in run.of(MissionConfirmed) if e.destination == "area-0.0/32" and float(e.t) > 1800.0)
    (left,) = [t for t in run.left("C-1", "lane:") if float(last_c.t) < t < float(concluded.t)]
    at_left = [a for a in run.ab.asked if a.t == left]
    assert at_left and all(a.answer is None for a in at_left) and "row_left" in at_left[0].raised
    assert float(b.t) == float(concluded.t)
    (asked,) = [a for a in run.ab.asked if a.t == b.t and a.answer is not None]
    assert "vehicle_idle" in asked.raised


def test_a_held_row_is_freed_by_a_revocation() -> None:
    """The small reference plant with order 1's truck arriving at 900 and the missions C given by script: at the
    admission C-1 is given the pallet of ``area-0.0/32`` and, queued after it, that of ``area-0.0/10`` (row 1). B6's
    drop position, ``area-0.0/9``, is in row 1, held by the queued C mission: the policy answers None when B5 concludes
    (933.149) and at A-1's ``AISLE_LEFT`` (938.398, the aisle then free). The queued mission is revoked at 940: B6 is
    confirmed at 940, at ``MISSION_REVOKED``."""
    config = sr01_config()
    order = timed_order(1, 600.0, (("S1", 4), ("S2", 2)), arrival=900.0)
    run = named_run(config, [order], missions_c=IdleSlot())
    plant, view = run.plant, run.view
    fleet = plant.fleets["C"]
    queued: list[Mission] = []

    def script() -> None:
        (shipping,) = plant.orders()
        by_position = {pallet.holder.id: pallet for pallet in view.pick_pallets(shipping)}  # type: ignore[union-attr]
        agv = fleet.vehicles[0]
        first = fleet.assign(by_position["area-0.0/32"], view.truck_position(shipping), agv)
        queued.append(fleet.assign(by_position["area-0.0/10"], view.truck_position(shipping), agv, after=first))

    def admitted(event: TruckAdmitted) -> None:
        at(plant.env, plant.env.now, script)

    plant.env.bus.subscribe(admitted, (TruckAdmitted,))
    at(plant.env, 940.0, lambda: fleet.revoke(queued[0]))
    checked_run(plant, steps=STEPS, until=1000.0)()
    assert plant.env.failure is None and run.ab.broken == [] and run.lane_waits() == []
    (revoked,) = run.of(MissionRevoked)
    assert float(revoked.t) == 940.0
    # the hand chronology's B5 conclusion (933.149) and A-1's AISLE_LEFT after A6 (936.849 + sqrt(2.4)); the C side
    # does not touch A and B before 940
    for t in (933.1491933384829, 938.3983866769658):
        asked = [a for a in run.ab.asked if a.t == approx(t)]
        assert asked and all(a.answer is None for a in asked), t
    b6 = run.confirmed("area-0.0/9")
    assert float(b6.t) == 940.0
    (asked,) = [a for a in run.ab.asked if a.t == 940.0 and a.answer is not None]
    assert "mission_revoked" in asked.raised


def test_three_rows_of_a_column_at_once() -> None:
    """The transverse plant with three stock pallets of S1, two in ``rack-W0``
    and one in ``rack-W1``, and order 1 assigned at 301: one AB vehicle is given the first pallet of ``rack-W0`` for
    row 3 and another the pallet of ``rack-W1`` for row 2 at 301; the second pallet of ``rack-W0`` waits for its
    aisle, which the first B mission holds until its pick-up, and is given to a third AB vehicle for row 1 at the first
    vehicle's ``AISLE_LEFT`` (AB-1, AB-3 and AB-2, the last at 343.3, in this run). Which vehicles they are is the
    nearest-vehicle rule's (AB-1 and AB-2 stand on ``PA``, AB-3 and AB-4 on ``PB``); the test asserts the order of the
    slots, the instants by their causes and three distinct vehicles. Three missions to rows 3, 2 and 1 of column 11,
    at most one vehicle in each row at every event (the invariants), no wait for a row. With this timing the three
    vehicles are not inside the area at one instant (the most at once is two)."""
    config = sr03a_config().with_overrides(NO_RELEASE)
    run = named_run(config, orders_of(config, SR03A_ROWS[0]), area_assignment=IdleSlot())
    plant, view = run.plant, run.view
    stock(plant, "S1", (0, 23), (0, 22), (1, 23))
    assign_at(plant, 301.0, 1, 0)
    inside: list[int] = []
    rows = {f"lane:SA0.0:{r}" for r in (1, 2, 3)}

    def count(event: AgvMoveStarted) -> None:
        inside.append(sum(view.vehicle_row(agv) in rows for agv in plant.fleets["AB"].vehicles))

    plant.env.bus.subscribe(count, (AgvMoveStarted,))
    checked_run(plant, steps=STEPS, until=500.0)()
    assert plant.env.failure is None and run.ab.broken == [] and run.lane_waits() == []
    missions = [run.confirmed(f"area-0.0/{n}") for n in (32, 21, 10)]
    # FifoPallet offers the pallets by creation ordinal: rack-W0/23 first, then rack-W0/22 (held), then rack-W1/23
    assert [(float(e.t), e.origin) for e in missions[:2]] == [(301.0, "rack-W0/23"), (301.0, "rack-W1/23")]
    assert missions[2].origin == "rack-W0/22" and float(missions[2].t) > 301.0
    assert float(missions[2].t) in run.left(missions[0].agv, "aisle:W0")  # the first B vehicle's AISLE_LEFT
    assert len({e.agv for e in missions}) == 3
    assert max(inside) == 2


class W1Slots:
    """A storage helper of the test that proposes the free slots of ``rack-W1`` only, in the view's order."""

    def choose(self, view: PlantView, pallet: Pallet) -> tuple[Position, ...]:
        return tuple(slot for slot in view.free_slots() if view.aisle_of(slot) == "aisle:W1")


class Gated(Checked):
    """``OldestRequestNearestVehicle`` that answers None until it is opened (`open`): the scripted part of a state."""

    open = False

    def decide(self, view: PlantView) -> Assign | None:
        return super().decide(view) if self.open else None


def test_the_row_rule_under_shared_management() -> None:
    """The row rule under shared management (the transverse plant, four AB vehicles, one production line, storage into
    ``rack-W1`` by a test helper): order 1 (six of S1) on ``area-0.0`` and order 2 on ``area-1.0`` from 301, missions by
    script: AB-4 to ``area-1.0/32`` and then, queued, to ``area-0.0/32``; AB-3 to ``area-0.0/21`` and ``/10``. The
    missions slot answers None until AB-4's drop-off at ``area-0.0/32``, which opens column 10. Then the B request of
    order 1 (open since 301) has a stock pallet in ``rack-W0``, whose nearest free vehicle is AB-2, on ``PA``; row 3,
    where AB-4 stands after its drop-off, is held for AB-2, so the request waits (passed over for the row, which
    reserves nothing) while the younger A request of the line's pallet is served by AB-1 at that instant. The B mission
    is confirmed for AB-2 at AB-4's ``ROW_LEFT``."""
    config = sr03a_config().with_overrides({"demand.Q": 6, "production.N_lines": 1})
    gate = Gated()
    orders = orders_of(config, (300.0, (("S1", 6),)), (300.5, (("S2", 6),)))
    run = named_run(config, orders, missions_ab=gate, area_assignment=IdleSlot(), storage=W1Slots())
    plant, view = run.plant, run.view
    s1 = stock(plant, "S1", (1, 23), (1, 22), (1, 21), (0, 0))
    (s2,) = stock(plant, "S2", (1, 0))
    fleet = plant.fleets["AB"]
    vehicles = {agv.id: agv for agv in fleet.vehicles}
    scripted: list[Mission] = []

    def script() -> None:
        assign_area(plant, 1, 0)
        assign_area(plant, 2, 1)
        one, two = plant.orders()
        first = fleet.assign(s2, view.drop_position(two), vehicles["AB-4"])
        scripted.append(fleet.assign(s1[0], view.drop_position(one), vehicles["AB-4"], after=first))
        third = fleet.assign(s1[1], view.drop_position(one), vehicles["AB-3"])
        fleet.assign(s1[2], view.drop_position(one), vehicles["AB-3"], after=third)

    def opened(event: MissionConcluded) -> None:
        if scripted and event.mission == scripted[0].id:
            gate.open = True

    at(plant.env, 301.0, script, lambda: len(plant.orders()) == 2)
    plant.env.bus.subscribe(opened, (MissionConcluded,))
    checked_run(plant, steps=STEPS, until=700.0)()
    assert plant.env.failure is None and gate.broken == [] and run.lane_waits() == []
    (dropped,) = scripted
    drop = dropped.concluded_at
    assert dropped.destination.id == "area-0.0/32" and drop is not None
    # AB-1 and AB-2 stand on PA (by the line), AB-3 on PB: the line's pallet goes to AB-1, the tie by index;
    # the pallet of rack-W0/0 to AB-2 on PA (observed in this run: PA is nearer rack-W0 than PB or the row)
    a_mission = next(e for e in run.of(MissionConfirmed) if e.origin.startswith("stand") and float(e.t) >= drop)
    assert (float(a_mission.t), a_mission.agv) == (drop, "AB-1")
    b = run.confirmed("area-0.0/31")
    assert (b.agv, b.pallet) == ("AB-2", s1[3].id)
    (left,) = [t for t in run.left("AB-4", "lane:") if drop < t <= float(b.t)]
    assert float(b.t) == left
    given = [(a.t, a.answer.agv.id, a.answer.pallet.id) for a in gate.asked if a.t < left and a.answer is not None]
    assert given == [(drop, "AB-1", a_mission.pallet)]  # before AB-4's ROW_LEFT only the A mission is given


ROW_RULE_WAITS = {
    ("three", "points"): {
        "bundled": [
            (1947.462, "C-3", "lane:SA0.0:1", "C:1", ("C-1", "C-2")),
            (3246.341, "C-3", "lane:SA0.0:1", "C:1", ("C-1", "C-2")),
        ]
    },
    ("three", "reference"): {
        "leaving": [(2393.465, "C-1", "lane:SA0.0:2", "C:2", ("AB-2",))],
        "bundled": [(2720.176, "AB-4", "lane:SA0.0:1", "B:2", ("AB-3",))],
    },
    ("two", "points"): {},
    ("two", "reference"): {},
}
"""The waits naming a lane zone in each dock case, by kind, observed: instant, vehicle, lane zone, next node and
blockers (the holder first)."""


@pytest.mark.parametrize("vehicles", ["points", "reference"])
@pytest.mark.parametrize("case", ["three", "two"])
def test_the_row_rule_keeps_fleet_c_out_of_the_dock_deadlock(case: str, vehicles: str) -> None:
    """The two dock cases that ``test_rows.py`` pins as deadlocks without the row rule (with point vehicles), run with
    the named policies under ``WaitOnly``, with point vehicles and with the reference vehicle: the transverse plant
    with three vehicles a fleet and the orders of ``SEED_7144`` (fleet C ordered by decreasing row, as
    ``ByAssignmentNearestVehicle`` orders it), and the plant's own fleets with the orders of ``SEED_7125``. Neither
    fails (so no deadlock names a lane zone or ``D1``), no wait for a row starts (``held`` or ``gated``), and every C
    answer keeps the row rule. The waits naming a lane zone are those of :data:`ROW_RULE_WAITS`. In ``three`` with
    point vehicles C-3 twice waits on ``C:0`` for the junction ``C:1``, which C-1 and C-2 hold on their way to rows 3
    and 2: the wait names ``lane:SA0.0:1``, claimed with the leg onto its junction, which no vehicle holds
    (``bundled``). With the reference vehicle C-1 waits at 2393.465 for row 2, which the policies see free since AB-2
    left its access node at 2392.808, while AB-2's body holds its zone until 2396.308 (``leaving``)."""
    overrides: dict[str, Any] = {"run.warm_up": 0, "run.observation_duration": 3600}
    if case == "three":
        overrides |= {"fleets.N_A": 3, "fleets.N_B": 3, "fleets.N_C": 3, "run.seed": 7144}
        overrides |= {f"network.parking_capacity.{role}": 3 for role in "ABC"}
        orders = SEED_7144
    else:
        overrides |= {"run.seed": 7125}
        orders = SEED_7125
    config = sr03a_config().with_overrides(overrides | (POINT_VEHICLES if vehicles == "points" else {}))
    run = named_run(config, orders)
    checked_run(run.plant, steps=STEPS)()
    assert run.plant.env.failure is None and run.plant.env.now == 3600.0
    assert run.ab.broken == [] and run.c.broken == [] and run.lane_waits() == []
    # 8 completed, observed in these runs; test_rows.py pins 8 for the same orders in its run to 3600 with the row rule
    # on (``RowRule`` in ``three``, ``NearestPallet(row_rule=True)`` in ``two``), after the deadlock without it
    assert sum(order.completed for order in run.plant.orders()) == 8
    found: dict[str, list[tuple[float, str, str, str, tuple[str, ...]]]] = {}
    for e, kind in run.zone_waits:
        (lane,) = [r for r in e.resources if r.startswith("lane:")]
        found.setdefault(kind, []).append((round(float(e.t), 3), e.agv, lane, e.node, tuple(e.blockers)))
    assert found == ROW_RULE_WAITS[(case, vehicles)]


class Unreachable:
    """The plant's view with ``route_length`` infinite for the vehicles of `ids` and ``truck_position`` None for the
    orders of `full`: a vehicle that no route reaches (an emptied battery on a station answers so) and a full truck."""

    def __init__(self, view: PlantView, ids: tuple[str, ...], full: tuple[str, ...] = ()) -> None:
        self.view, self.ids, self.full = view, ids, full

    def __getattr__(self, name: str) -> Any:
        return getattr(self.view, name)

    def route_length(self, agv: AGV, origin: Any, destination: Any, *, loaded: bool = False) -> float:
        return math.inf if agv.id in self.ids else self.view.route_length(agv, origin, destination, loaded=loaded)

    def truck_position(self, order: Any) -> Position | None:
        return None if order.id in self.full else self.view.truck_position(order)


def test_a_vehicle_at_infinite_distance_is_no_candidate() -> None:
    """A vehicle at infinite distance is not a candidate. In the small reference plant with stock of S1 and order 1
    assigned at 601, asked at 606 with A-1 and B-1 unreachable: neither the A request of the line's first pallet nor the
    B request is served (no candidate, nothing reserved). With B-1 only unreachable, the A request is served. At order
    1's truck (1800), with C-1 unreachable or the truck full, the C slot answers None; else it gives C-1 the pallet of
    row 3."""
    config = sr01_config()
    plant = quiet(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot())
    stock(plant, "S1", (0, 23))
    assign_at(plant, 601.0, 1, 0)
    view = plant.coordinator.view
    answers: list[Any] = []
    policy = OldestRequestNearestVehicle()
    at(plant.env, 606.0, lambda: answers.append(policy.decide(Unreachable(view, ("A-1", "B-1")))))
    at(plant.env, 606.5, lambda: answers.append(policy.decide(Unreachable(view, ("B-1",)))))
    checked_run(plant, steps=STEPS, until=607.0)()
    none, served = answers
    assert none is None and served is not None and served.agv.id == "A-1"

    run = named_run(config, orders_of(config, SR01_ROWS[0]), missions_c=IdleSlot())
    found: list[Any] = []
    c = ByAssignmentNearestVehicle()

    def ask_c() -> None:
        found.extend(c.decide(Unreachable(run.view, ids)) for ids in (("C-1",), ()))
        found.append(c.decide(Unreachable(run.view, (), full=("order-1",))))

    run.plant.env.bus.subscribe(lambda event: at(run.plant.env, run.plant.env.now, ask_c), (TruckAdmitted,))
    checked_run(run.plant, steps=STEPS, until=1801.0)()
    unreachable, given, full = found
    assert unreachable is None and full is None
    assert given is not None and given.agv.id == "C-1" and run.view.row_of(given.pallet.holder) == "lane:SA0.0:3"


def test_the_c_slot_serves_the_docked_orders_by_assignment_sequence() -> None:
    """``ByAssignmentNearestVehicle``: the docked orders are served by assignment sequence, not by order sequence nor by
    dock. The transverse plant with one C vehicle: order 2 is assigned first (to ``area-1.0``, dock ``D1``; assignment
    1) and order 1 second (to ``area-0.0``, dock ``D0``; assignment 2), one pallet of each is staged by script, and both
    trucks are at their docks from 600.5. Asked at 650, the slot gives order 2's pallet into order 2's truck."""
    config = sr03a_config().with_overrides({"fleets.N_C": 1, "network.parking_capacity.C": 1, **NO_RELEASE})
    orders = [
        timed_order(1, 300.0, (("S1", 4), ("S2", 2)), arrival=600.0),
        timed_order(2, 300.5, (("S1", 4), ("S2", 2)), arrival=600.5),
    ]
    plant = quiet(config, orders, area_assignment=IdleSlot())
    first, second = stock(plant, "S1", (0, 23), (1, 23))
    fleet, view = plant.fleets["AB"], plant.coordinator.view
    vehicles = {agv.id: agv for agv in fleet.vehicles}
    staged: dict[str, str] = {}

    def script() -> None:
        assign_area(plant, 2, 1)
        assign_area(plant, 1, 0)
        one, two = plant.orders()
        fleet.assign(first, view.drop_position(two), vehicles["AB-1"])
        fleet.assign(second, view.drop_position(one), vehicles["AB-3"])
        staged.update({two.id: first.id, one.id: second.id})

    at(plant.env, 301.0, script, lambda: len(plant.orders()) == 2)
    answers: list[Any] = []
    ask(plant, 650.0, ByAssignmentNearestVehicle(), answers)
    checked_run(plant, steps=STEPS, until=651.0)()
    assert plant.env.failure is None
    one, two = plant.orders()
    assert (one.sequence, one.assignment, one.dock.id) == (1, 2, "dock-D0")
    assert (two.sequence, two.assignment, two.dock.id) == (2, 1, "dock-D1")
    assert one.truck is not None and two.truck is not None
    assert [p.id for p in view.pick_pallets(one)] == [staged[one.id]]
    assert [p.id for p in view.pick_pallets(two)] == [staged[two.id]]
    (answer,) = answers
    assert answer.pallet.id == staged[two.id] and answer.destination.holder is two.truck


def test_retrieval_is_not_asked_when_the_row_is_held_for_every_free_b_vehicle() -> None:
    """When the destination's row is held for every free B vehicle the request is passed over without asking the
    retrieval helper. The small reference plant at 602 with order 1 assigned at 601 and stock of S1: with
    ``lane:SA0.0:3`` (the row of ``area-0.0/32``) held for B-1, the only B vehicle, the answer is None and retrieval is
    not asked; asked again without the hold, it is asked once and the request is served."""
    config = sr01_config().with_overrides(NO_RELEASE)
    retrieval = Counting(policy_of("retrieval", "FifoPallet"))
    plant = quiet(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot(), retrieval=retrieval)
    stock(plant, "S1", (0, 23))
    assign_at(plant, 601.0, 1, 0)
    asks: list[int] = []
    answers: list[Any] = []
    policy = OldestRequestNearestVehicle()
    rows = {"B-1": frozenset({"lane:SA0.0:3"})}

    def question(held: bool) -> None:
        before = len(retrieval.asks)
        view = plant.coordinator.view
        answers.append(policy.decide(Holding(view, held={}, rows=rows) if held else view))
        asks.append(len(retrieval.asks) - before)

    at(plant.env, 602.0, lambda: question(True))
    at(plant.env, 602.5, lambda: question(False))
    checked_run(plant, steps=STEPS, until=603.0)()
    assert asks == [0, 1]
    assert answers[0] is None and described(answers[1])[1:] == ("area-0.0/32", "B-1")


@pytest.mark.parametrize(("policy", "served"), [(OldestRequestNearestVehicle, None), (AsFirstWorded, "B-1")])
def test_a_reserved_aisle_refuses_a_younger_b_request(policy: type, served: str | None) -> None:
    """The reservation against a younger request of the other kind: the small reference plant with the A request of the
    line's first pallet (605) older than order 1's B request (its area assigned at 606, stock of S1 in ``rack-W0/23``),
    asked at 607 with ``aisle:W0`` held for A-1 only. The A request is passed over for the aisle and reserves it, so the
    B request, whose pallet lies in it although the aisle is not held for B-1, is not served: None. ``AsFirstWorded``
    reserves nothing and serves it."""
    config = sr01_config()
    plant = quiet(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot())
    stock(plant, "S1", (0, 23))
    assign_at(plant, 606.0, 1, 0)
    answers: list[Any] = []
    held = {"A-1": frozenset({"aisle:W0"})}
    at(plant.env, 607.0, lambda: answers.append(policy().decide(Holding(plant.coordinator.view, held=held))))
    checked_run(plant, steps=STEPS, until=608.0)()
    (answer,) = answers
    assert (None if answer is None else answer.agv.id) == served


def test_a_refusal_for_the_row_alone_reserves_nothing() -> None:
    """Only a refusal for the aisle reserves it. The small reference plant with two B vehicles on ``PB``, order 1
    assigned at 601 with stock of S1 in ``rack-W0/23``, asked at 606 with the row of ``area-0.0/32`` held for B-1 only:
    the B request (older) asks retrieval, the pallet's nearest free B vehicle is B-1 (a tie with B-2 broken by index),
    whose row is held, and the request is passed over for the row; the younger A request of the line's first pallet, in
    the same aisle, is served by A-1."""
    config = sr01_config().with_overrides({"fleets.N_B": 2, "network.parking_capacity.B": 2})
    plant = quiet(config, orders_of(config, SR01_ROWS[0]), area_assignment=IdleSlot())
    stock(plant, "S1", (0, 23))
    assign_at(plant, 601.0, 1, 0)
    answers: list[Any] = []
    rows = {"B-1": frozenset({"lane:SA0.0:3"})}
    view = plant.coordinator.view
    at(
        plant.env,
        606.0,
        lambda: answers.append(OldestRequestNearestVehicle().decide(Holding(view, held={}, rows=rows))),
    )
    checked_run(plant, steps=STEPS, until=607.0)()
    (answer,) = answers
    assert answer is not None and answer.agv.id == "A-1" and view.aisle_of(answer.destination) == "aisle:W0"


class Recording:
    """The plant's view that records every ``start_node`` call's ``pick_up``."""

    def __init__(self, view: PlantView) -> None:
        self.view = view
        self.calls: list[Any] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self.view, name)

    def start_node(self, agv: AGV, *, pick_up: Position | None = None) -> Any:
        self.calls.append(pick_up)
        return self.view.start_node(agv, pick_up=pick_up)


def test_the_distance_is_measured_from_where_a_mission_that_picks_up_there_starts() -> None:
    """A vehicle's distance to a pallet is ``route_length`` from ``start_node(agv, pick_up=position)``, the position of
    the pallet the mission would pick up. In the small reference plant at 606 (order 1 assigned at 600, stock of S1, the
    line's first pallet ready), every ``start_node`` call of both mission slots names the pick-up position."""
    config = sr01_config()
    plant = quiet(config, orders_of(config, SR01_ROWS[0]))
    (held,) = stock(plant, "S1", (0, 23))
    views: list[Recording] = []

    def question() -> None:
        for policy in (OldestRequestNearestVehicle(), AsFirstWorded()):
            views.append(Recording(plant.coordinator.view))
            policy.decide(views[-1])

    at(plant.env, 606.0, question)
    checked_run(plant, steps=STEPS, until=607.0)()
    calls = [pick_up for view in views for pick_up in view.calls]
    assert calls and all(isinstance(pick_up, Position) for pick_up in calls)
    assert held.holder in calls


class Shifted:
    """The plant's view with ``route_length`` longer by a given amount for some vehicles."""

    def __init__(self, view: PlantView, by: dict[str, float]) -> None:
        self.view, self.by = view, by

    def __getattr__(self, name: str) -> Any:
        return getattr(self.view, name)

    def route_length(self, agv: AGV, origin: Any, destination: Any, *, loaded: bool = False) -> float:
        return self.view.route_length(agv, origin, destination, loaded=loaded) + self.by.get(agv.id, 0.0)


@pytest.mark.parametrize(("shift", "chosen"), [(5e-10, "AB-1"), (2e-9, "AB-2")])
def test_two_distances_within_1e_9_are_a_tie(shift: float, chosen: str) -> None:
    """AB-1 and AB-2 stand on ``PA`` of the transverse plant at equal distance from the first pallet ready at 305;
    with AB-1's distance longer by 5e-10 m they are still a tie, broken by index (AB-1); longer by 2e-9 m, AB-2 is the
    nearest."""
    config = sr03a_config()
    plant = quiet(config, orders_of(config, SR03A_ROWS[0]), area_assignment=IdleSlot())
    answers: list[Any] = []
    at(
        plant.env,
        305.5,
        lambda: answers.append(OldestRequestNearestVehicle().decide(Shifted(plant.coordinator.view, {"AB-1": shift}))),
    )
    checked_run(plant, steps=STEPS, until=306.0)()
    (answer,) = answers
    assert answer.agv.id == chosen
