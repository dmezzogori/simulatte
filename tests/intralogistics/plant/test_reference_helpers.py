"""The reference policies of area assignment, storage and retrieval (companion §15, A-10, A-11, F-22, F-24; plan 4's
P4-D11, P4-D12, P4-D14; Task 55).

``AssignAtRelease`` runs in SR-01 with plan 3's ``test_controller``. The storage helpers are asked through the view for
SR-01's first pallet (24 free slots), the retrieval helpers for pallets created in SR-03A's two racks; distances are
computed here from the network's arc lengths. Edge cases (no route, a tie within 1e-9, a pallet not at a position,
entry times) use the plant's own view with some answers replaced (:class:`Replaced`). Draws are compared with draws of
the same stream in this process only (W53).
"""

from __future__ import annotations

import heapq
import math
import random
from collections import Counter
from collections.abc import Callable, Mapping
from types import SimpleNamespace
from typing import Any

import pytest

from simulatte.intralogistics.control import Wait
from simulatte.intralogistics.events import DecisionApplied
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.pallet import Pallet, Position, create_pallet
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    AreaFreed,
    AssignArea,
    AssignAtRelease,
    FarthestPallet,
    FifoPallet,
    NearestPallet,
    Plant,
    PlantView,
    RandomFreeSlot,
    RandomNearestSlot,
    RandomPallet,
    build_plant,
    index,
    plant_environment,
)
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.plant.demand import Order
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    SR03A_ROWS,
    IdleHelper,
    IdleSlot,
    PlantInvariants,
    approx,
    checked_run,
    fixed_demand,
    order_by_id,
    orders_of,
    sr01_config,
    sr03a_config,
)

STEPS = 200_000


def plant_of(config: PlantConfig, orders: Any = (), **slots: Any) -> Plant:
    env = plant_environment(config)
    return build_plant(env, config, controller=test_controller(config, **slots), demand=fixed_demand(list(orders)))


def stream_copy(stream: random.Random) -> random.Random:
    """A new stream in the state of `stream`: its draws are those `stream` would make next."""
    copy = random.Random()
    copy.setstate(stream.getstate())
    return copy


def first_draw(config: PlantConfig, name: str) -> random.Random:
    """The stream `name` of a fresh environment of `config`, before any draw: the stream ``build_plant`` attaches."""
    return plant_environment(config).rng(name)


class Recorded(AssignAtRelease):
    """``AssignAtRelease`` that records each answer with its instant."""

    def __init__(self) -> None:
        self.answers: list[tuple[float, AssignArea | Wait | None]] = []

    def decide(self, view: PlantView) -> AssignArea | Wait | None:
        answer = super().decide(view)
        self.answers.append((view.now, answer))
        return answer


class Replaced:
    """The plant's view with the answers of some queries replaced: `distance` by the id of the origin or the
    destination (`by_origin`, `by_destination`) and ``entered_at`` by pallet id (`entered`); every other query is the
    view's."""

    def __init__(
        self,
        view: PlantView,
        *,
        by_origin: Mapping[str, float] | None = None,
        by_destination: Mapping[str, float] | None = None,
        entered: Mapping[str, float | None] | None = None,
    ) -> None:
        self.view = view
        self.by_origin = dict(by_origin or {})
        self.by_destination = dict(by_destination or {})
        self.entered = dict(entered or {})

    def __getattr__(self, name: str) -> Any:
        return getattr(self.view, name)

    def distance(self, origin: Any, destination: Any, *, loaded: bool = False) -> float:
        if getattr(origin, "id", None) in self.by_origin:
            return self.by_origin[origin.id]
        if getattr(destination, "id", None) in self.by_destination:
            return self.by_destination[destination.id]
        return self.view.distance(origin, destination, loaded=loaded)

    def entered_at(self, pallet: Pallet) -> float | None:
        if pallet.id in self.entered:
            return self.entered[pallet.id]
        return self.view.entered_at(pallet)


def answers(found: list[tuple[float, Any]], kind: type) -> list[tuple[float, Any]]:
    return [(t, answer) for t, answer in found if isinstance(answer, kind)]


# --- AssignAtRelease (A-10, A-11, §15) -------------------------------------------------------------------------------


def test_assign_at_release_on_sr01() -> None:
    """§15, A-10, A-11: in SR-01 (``k`` 1200 s, so each order is releasable at its issue) ``AssignAtRelease`` assigns
    order 1 at 600 to ``area-0.0`` and order 2 at 1200 to ``area-0.1``; at 1800 order 3 is issued while both areas
    hold an order, and it answers None; it assigns order 3 to ``area-0.0`` at the ``AREA_FREED`` of that area. With
    no eligible order and a free area it answers None."""
    config = sr01_config()
    policy = Recorded()
    plant = plant_of(config, orders_of(config, *SR01_ROWS[:3]), area_assignment=policy)
    env = plant.env
    invariants = PlantInvariants(plant)
    applied: list[DecisionApplied] = []
    freed: list[AreaFreed] = []
    env.bus.subscribe(applied.append, (DecisionApplied,))
    env.bus.subscribe(freed.append, (AreaFreed,))
    checked_run(plant, steps=STEPS)()
    assert env.failure is None and invariants.checked > 0
    assert policy.listens == AREA_ASSIGNMENT_TRIGGERS
    first_freed = next(event for event in freed if event.area == "area-0.0")
    assert first_freed.order == "order-1"
    areas = [(e.t, e.subjects) for e in applied if e.slot == "area_assignment"]
    assert areas == [
        (approx(600.0), ("order-1", "area-0.0")),
        (approx(1200.0), ("order-2", "area-0.1")),
        (approx(first_freed.t), ("order-3", "area-0.0")),
    ]
    assert first_freed.t > 1800.0
    at_issue = [answer for t, answer in policy.answers if t == 1800.0]
    assert at_issue and all(answer is None for answer in at_issue)
    assert order_by_id(plant, "order-3").assigned_at == approx(first_freed.t)
    assert answers(policy.answers, Wait) == []  # every order is releasable at its issue
    view = plant.coordinator.view
    assert view.free_areas() and view.eligible() == ()  # area-0.1 freed later, nothing left to assign
    assert AssignAtRelease().decide(view) is None


def test_assign_at_release_waits_for_the_release() -> None:
    """§15, P-01: with ``k`` 600 s order 1 (issued at 600, appointment 1800) is releasable at 1200: at 600 the policy
    answers ``Wait(until=1200)`` and at 1200 it assigns the order to ``area-0.0``."""
    config = sr01_config().replace("production.k", 600)
    policy = Recorded()
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), area_assignment=policy, missions_ab=IdleSlot())
    invariants = PlantInvariants(plant)
    applied: list[DecisionApplied] = []
    plant.env.bus.subscribe(applied.append, (DecisionApplied,))
    checked_run(plant, steps=STEPS, until=1300.0)()
    assert plant.env.failure is None and invariants.checked > 0
    waits = answers(policy.answers, Wait)
    assert [(t, answer.until) for t, answer in waits] == [(600.0, 1200.0)]
    assert [(e.t, e.subjects) for e in applied if e.slot == "area_assignment"] == [
        (approx(1200.0), ("order-1", "area-0.0"))
    ]


def test_a_release_one_ulp_after_the_issue_is_waited_for() -> None:
    """Review Focus 3 (stage-6 ruling): an order whose release ``appointment - k`` is the float after its issue is not
    releasable at its issue; the policy answers ``Wait`` until that float, later than now (F-23), and assigns the order
    then. ``k`` is 100 and the issue 600 and the appointment 700 + 1 ulp lie in one binade, so that the subtraction is
    exact; the equality is asserted before the run."""
    config = sr01_config().replace("production.k", 100)
    issue = 600.0
    release = math.nextafter(issue, math.inf)
    appointment = release + 100.0
    assert appointment - 100.0 == release and release > issue
    order = Order(
        sequence=1,
        issue=issue,
        composition=(("S1", 4), ("S2", 2)),
        appointment=appointment,
        deviation=0.0,
        deadline=appointment + 600.0,
    )
    policy = Recorded()
    plant = plant_of(config, [order], area_assignment=policy, missions_ab=IdleSlot())
    invariants = PlantInvariants(plant)
    applied: list[DecisionApplied] = []
    plant.env.bus.subscribe(applied.append, (DecisionApplied,))
    checked_run(plant, steps=STEPS, until=650.0)()
    assert plant.env.failure is None and invariants.checked > 0
    (issued,) = plant.orders()
    assert issued.release == release
    waits = answers(policy.answers, Wait)
    assert [(t, answer.until) for t, answer in waits] == [(issue, release)]
    assert [(e.t, e.subjects) for e in applied if e.slot == "area_assignment"] == [(release, ("order-1", "area-0.0"))]
    assert issued.assigned_at == release


def order_at(sequence: int, issue: float, appointment: float) -> Order:
    """An order of SR-01's composition with `appointment` given, deviation 0 and allowance 600 s."""
    return Order(
        sequence=sequence,
        issue=issue,
        composition=(("S1", 4), ("S2", 2)),
        appointment=appointment,
        deviation=0.0,
        deadline=appointment + 600.0,
    )


def test_assign_at_release_takes_the_earliest_appointment() -> None:
    """§15: the eligible orders are taken by (appointment, sequence), not by issue. Orders 1 and 2 hold SR-01's two
    areas; orders 3 (issued 1700, appointment 3000) and 4 (issued 1750, appointment 2950) are both releasable from
    1800 while no area is free. At the ``AREA_FREED`` of ``area-0.0`` the one free area goes to order 4, issued later
    with the earlier appointment; order 3 waits for the next area."""
    config = sr01_config()
    orders = [order_at(1, 600.0, 1800.0), order_at(2, 1200.0, 2400.0)]
    orders += [order_at(3, 1700.0, 3000.0), order_at(4, 1750.0, 2950.0)]
    policy = Recorded()
    plant = plant_of(config, orders, area_assignment=policy)
    invariants = PlantInvariants(plant)
    applied: list[DecisionApplied] = []
    freed: list[AreaFreed] = []
    plant.env.bus.subscribe(applied.append, (DecisionApplied,))
    plant.env.bus.subscribe(freed.append, (AreaFreed,))
    checked_run(plant, steps=STEPS, until=2300.0)()
    assert plant.env.failure is None and invariants.checked > 0
    first_freed = next(event for event in freed if event.area == "area-0.0")
    assert first_freed.t > 1800.0
    areas = [(e.t, e.subjects) for e in applied if e.slot == "area_assignment"]
    assert areas[:3] == [
        (approx(600.0), ("order-1", "area-0.0")),
        (approx(1200.0), ("order-2", "area-0.1")),
        (approx(first_freed.t), ("order-4", "area-0.0")),
    ]
    assert all(subjects[0] != "order-3" or t > first_freed.t for t, subjects in areas)


def test_assign_at_release_waits_for_the_earliest_release() -> None:
    """§15, F-23: with two eligible orders not yet releasable the wait is to the earlier release. With ``k`` 1200
    order 1 (issued 600, appointment 2000) is releasable at 800 and order 2 (issued 650, appointment 1900) at 700: the
    policy waits until 800 at 600, until 700 at 650, assigns order 2 at 700 and order 1 at 800."""
    config = sr01_config()
    policy = Recorded()
    orders = [order_at(1, 600.0, 2000.0), order_at(2, 650.0, 1900.0)]
    plant = plant_of(config, orders, area_assignment=policy, missions_ab=IdleSlot())
    invariants = PlantInvariants(plant)
    applied: list[DecisionApplied] = []
    plant.env.bus.subscribe(applied.append, (DecisionApplied,))
    checked_run(plant, steps=STEPS, until=900.0)()
    assert plant.env.failure is None and invariants.checked > 0
    waits = [(t, answer.until) for t, answer in answers(policy.answers, Wait)]
    assert waits[:2] == [(600.0, 800.0), (650.0, 700.0)]
    assert [(e.t, e.subjects) for e in applied if e.slot == "area_assignment"] == [
        (approx(700.0), ("order-2", "area-0.0")),
        (approx(800.0), ("order-1", "area-0.1")),
    ]


# --- Storage: RandomNearestSlot and RandomFreeSlot (§15, K-06, P-04) ------------------------------------------------

SR01_NEAREST = (4, 6, 8, 10, 12, 14, 1, 3, 16, 18, 5, 7, 20, 22, 9, 11, 13, 15, 17, 19, 21, 23)
"""The slots of SR-01's rack after the drawn group (``rack-W0/0`` and ``/2``, level 0 of ``W0:0``, 5.6 s), by
(nominal time, view's order): level 0 of ``W0:1`` at 6.5 s, of ``W0:2`` at 7.4 s and of ``W0:3`` at 8.5 s, then
level 1 of ``W0:0`` at 9.0 s, and so on (route distance from the stand at 1 m/s plus 1.7 m at 0.5 m/s for level 1)."""


def first_pallet(config: PlantConfig, **slots: Any) -> tuple[Plant, PlantInvariants, Pallet]:
    """SR-01 with its first order and missions idle, run until the first pallet is ready on its line (605 s)."""
    plant = plant_of(config, orders_of(config, SR01_ROWS[0]), missions_ab=IdleSlot(), **slots)
    invariants = PlantInvariants(plant)
    checked_run(plant, steps=STEPS, until=610.0)()
    (pallet,) = plant.coordinator.view.ready_pallets()
    return plant, invariants, pallet


def test_random_nearest_slot_on_sr01() -> None:
    """§15, P-04, P4-D11: asked through the view for SR-01's first pallet, ``RandomNearestSlot`` answers the 24 free
    slots. Its first is one of the two level-0 slots of ``W0:0`` (5.6 s), the one the first draw of
    ``policy.storage`` picks by ``index``; its second the other; then the two of ``W0:1`` (6.5 s, 0.9 s farther, while
    level 1 of ``W0:0`` is 9.0 s, 3.4 s farther), in the view's order, and every other slot by nominal time. A question
    with one candidate, and one with none, each cost one draw."""
    config = sr01_config()
    plant, invariants, pallet = first_pallet(config, storage=RandomNearestSlot())
    view = plant.coordinator.view
    stream = plant.env.rng("policy.storage")
    slots = view.free_slots()
    assert len(slots) == 24
    assert [slots[i].node.id for i in (0, 2)] == ["W0:0", "W0:0"]
    assert [view.level_height(slots[i]) for i in (0, 2)] == [0.0, 0.0]
    drawn = index(first_draw(config, "policy.storage"), 2)
    group = [slots[0], slots[2]]
    answer = view.storage(pallet)
    assert answer == (group[drawn], group[1 - drawn], *(slots[i] for i in SR01_NEAREST))
    assert len(set(map(id, answer))) == 24

    rack, s2 = plant.racks[0], plant.coordinator.skus["S2"]
    last = slots[23]
    for slot in slots[:23]:
        create_pallet(slot, s2)
    assert view.free_slots() == (last,)
    after = stream_copy(stream)
    after.random()
    assert view.storage(pallet) == (last,)
    assert stream.getstate() == after.getstate()  # one candidate: one draw

    create_pallet(last, s2)
    assert view.free_slots() == ()
    after.random()
    assert view.storage(pallet) == ()
    assert stream.getstate() == after.getstate()  # no candidate: one draw, made and unused
    assert rack.free_positions() == ()
    assert plant.env.failure is None and invariants.checked > 0


def test_random_free_slot_on_sr01() -> None:
    """§15, P-04: ``RandomFreeSlot``'s first slot is ``free_slots()[index(u, 24)]`` for the first draw ``u`` of
    ``policy.storage``, the 23 others after it in the view's order; one draw per question, every slot drawn over many
    questions."""
    config = sr01_config()
    plant, invariants, pallet = first_pallet(config, storage=RandomFreeSlot())
    view = plant.coordinator.view
    slots = view.free_slots()
    drawn = index(first_draw(config, "policy.storage"), 24)
    answer = view.storage(pallet)
    assert answer == (slots[drawn], *slots[:drawn], *slots[drawn + 1 :])
    stream = plant.env.rng("policy.storage")
    expected = stream_copy(stream)
    firsts = [view.storage(pallet)[0] for _ in range(960)]
    assert firsts == [slots[index(expected, 24)] for _ in range(960)]
    assert {slot.id for slot in firsts} == {slot.id for slot in slots}
    assert stream.getstate() == expected.getstate()
    assert plant.env.failure is None and invariants.checked > 0


def test_a_question_without_candidates_costs_one_draw() -> None:
    """P-04 (amended 2026-12-07): ``RandomPallet`` asked for a SKU with no stock, and ``RandomFreeSlot`` asked when
    every rack slot is taken, answer () after one draw each, made and unused."""
    plant, invariants, pallet = first_pallet(sr01_config(), storage=IdleHelper())
    view = plant.coordinator.view
    (order,) = plant.orders()
    s1, s2 = plant.coordinator.skus["S1"], plant.coordinator.skus["S2"]
    retrieval, storage = RandomPallet(), RandomFreeSlot()
    stream = random.Random(9960100)
    retrieval.attach(stream)
    storage.attach(stream)
    expected = stream_copy(stream)
    assert view.stock(s1) == ()  # the first pallet is on its line's stand
    assert retrieval.choose(view, order, s1) == ()
    expected.random()
    assert stream.getstate() == expected.getstate()
    for slot in view.free_slots():
        create_pallet(slot, s2)
    assert view.free_slots() == ()
    assert storage.choose(view, pallet) == ()
    expected.random()
    assert stream.getstate() == expected.getstate()
    assert plant.env.failure is None and invariants.checked > 0


def test_random_nearest_slot_ties_and_routes() -> None:
    """P4-D11: a slot without a route is left out; a slot within 1e-9 s of the least joins the drawn group (the draw
    picks it here, the others of the group follow in the view's order); one 2e-9 s from it does not and comes right
    after the group. The later groups follow the same rule: two slots 5e-10 s apart, the nearer later in the view's
    order, come in the view's order. A pallet that is not at a position has no candidate: the answer is (), after one
    draw."""
    config = sr01_config()
    plant, invariants, pallet = first_pallet(config, storage=IdleHelper())
    view = plant.coordinator.view
    slots = view.free_slots()
    stand = pallet.holder
    assert isinstance(stand, Position)
    base = view.distance(stand, slots[0], loaded=True)
    replaced = Replaced(
        view,
        by_destination={
            slots[4].id: base + 5e-10,
            slots[8].id: base + 2e-9,
            slots[23].id: math.inf,
            # a later group: 7.0 s and 7.0 s + 5e-10, the nearer one later in the view's order
            slots[12].id: 7.0 + 5e-10,
            slots[14].id: 7.0,
        },
    )
    policy = RandomNearestSlot()
    # a stream whose first draw picks the third of three, the slot 5e-10 s from the least, which comes first only if
    # it is in the group (searched here: draws are compared within this process only, W53)
    seed = next(seed for seed in range(9960040, 9960100) if index(random.Random(seed), 3) == 2)
    stream = random.Random(seed)
    policy.attach(stream)
    expected = stream_copy(stream)
    answer = policy.choose(replaced, pallet)  # ty: ignore[invalid-argument-type]
    assert index(expected, 3) == 2
    # the pair at 7.0 s comes in the view's order (12 before 14), not by time, between 6.5 s and 7.4 s
    rest = [6, 12, 14, 10, *(i for i in SR01_NEAREST if i not in (4, 6, 8, 10, 12, 14, 23))]
    assert rest[:6] == [6, 12, 14, 10, 1, 3]
    assert answer == (slots[4], slots[0], slots[2], slots[8], *(slots[i] for i in rest))
    assert slots[23] not in answer and len(answer) == 23

    expected.random()
    assert policy.choose(view, SimpleNamespace(holder=None)) == ()  # ty: ignore[invalid-argument-type]
    assert stream.getstate() == expected.getstate()
    assert invariants.checked > 0


# --- Retrieval: NearestPallet, FarthestPallet, RandomPallet, FifoPallet (§15, C-03, A-31) ---------------------------


def network_distances(plant: Plant, pallets: list[Pallet], destination: Position) -> dict[str, float]:
    """The length of the shortest route from each pallet's node to `destination`, from the arc lengths of the plant's
    network: Dijkstra over the nodes outside the staging rows and the nodes of the destination's drop-off approach,
    into the destination's row by that approach."""
    graph = plant.network.graph
    tail = destination.holder.approach(destination, "drop_off")
    lane = {
        member
        for zone_id, zone in plant.network.zones.items()
        if zone_id.startswith("lane:")
        for member in zone["members"]
        if isinstance(member, str)
    }
    allowed = {node for node in graph.nodes if node.id not in lane} | set(tail)

    def shortest(source: Node) -> float:
        best = {source: 0.0}
        queue: list[tuple[float, str, Node]] = [(0.0, source.id, source)]
        while queue:
            length, _, node = heapq.heappop(queue)
            if node == destination.node:
                return length
            if length > best[node]:
                continue
            for target, _arc in graph.outgoing(node):
                if target not in allowed:
                    continue
                candidate = length + graph.length(node, target)
                if candidate < best.get(target, math.inf):
                    best[target] = candidate
                    heapq.heappush(queue, (candidate, target.id, target))
        return math.inf

    found = {}
    for pallet in pallets:
        holder = pallet.holder
        assert isinstance(holder, Position)
        found[pallet.id] = shortest(holder.node)
    return found


SR03A_SLOTS = (
    # (rack, span, place, side, level, SKU), created in this order: the ordinals do not follow the view's order
    (1, 0, 2, "right", 1, "S1"),
    (0, 0, 0, "left", 0, "S1"),
    (1, 1, 0, "left", 0, "S1"),
    (0, 1, 0, "right", 0, "S1"),
    (1, 0, 2, "left", 0, "S1"),
    (0, 0, 2, "left", 1, "S1"),
    (1, 1, 2, "right", 0, "S1"),
    (0, 1, 2, "left", 0, "S1"),
    (1, 0, 1, "left", 0, "S2"),
    (0, 0, 1, "right", 0, "S2"),
)


def sr03a_stock(**slots: Any) -> tuple[Plant, PlantInvariants, list[Pallet]]:
    """SR-03A with its first three orders, missions idle and the pallets of :data:`SR03A_SLOTS` created in its two
    racks, run to 950 s: orders 1 and 2 hold the two areas, order 3 none."""
    config = sr03a_config()
    plant = plant_of(config, orders_of(config, *SR03A_ROWS[:3]), missions_ab=IdleSlot(), missions_c=IdleSlot(), **slots)
    invariants = PlantInvariants(plant)
    skus = plant.coordinator.skus
    pallets = [
        create_pallet(plant.racks[rack].slot(span, place, side, level), skus[sku])  # ty: ignore[invalid-argument-type]
        for rack, span, place, side, level, sku in SR03A_SLOTS
    ]
    checked_run(plant, steps=STEPS, until=950.0)()
    assert plant.env.failure is None and invariants.checked > 0
    return plant, invariants, pallets


def by_distance(view: PlantView, pallets: tuple[Pallet, ...], lengths: dict[str, float], sign: int) -> list[str]:
    """The pallets by increasing (`sign` 1) or decreasing (-1) length to a micrometre, ties by ordinal: the distinct
    lengths of the test lie 0.9 m apart or more."""
    return [pallet.id for pallet in sorted(pallets, key=lambda p: (sign * round(lengths[p.id], 6), view.ordinal(p)))]


def test_nearest_farthest_and_random_pallet_on_sr03a() -> None:
    """§15, A-31, P4-D11, P4-D12: on SR-03A's two racks, for order 1's drop position, ``NearestPallet`` answers every
    available pallet of S1 by increasing distance from its slot, ``FarthestPallet`` by decreasing distance, ties
    (two slots of one vertical) by ordinal; the distances are the network's (Dijkstra over its arc lengths here) and
    equal the view's to 1e-9 m. ``RandomPallet``'s first is the pallet the first draw of ``policy.retrieval`` picks from
    ``stock(S1)``, then the others in the view's order. For order 3, which holds no area, the destination is None and
    the nearest and farthest answers are ()."""
    plant, invariants, pallets = sr03a_stock(retrieval=RandomPallet())
    view = plant.coordinator.view
    order, third = order_by_id(plant, "order-1"), order_by_id(plant, "order-3")
    destination = view.drop_position(order)
    assert destination is not None and view.drop_position(third) is None
    s1 = plant.coordinator.skus["S1"]
    stock = view.stock(s1)
    assert {pallet.id for pallet in stock} == {pallet.id for pallet in pallets if pallet.sku is s1}
    assert {plant.racks.index(p.holder.holder) for p in stock} == {0, 1}  # ty: ignore[unresolved-attribute]
    lengths = network_distances(plant, list(stock), destination)
    for pallet in stock:
        holder = pallet.holder
        assert isinstance(holder, Position)
        assert view.distance(holder, destination, loaded=True) == pytest.approx(lengths[pallet.id], abs=1e-9)
    nearest = [pallet.id for pallet in NearestPallet().choose(view, order, s1)]
    farthest = [pallet.id for pallet in FarthestPallet().choose(view, order, s1)]
    assert nearest == by_distance(view, stock, lengths, 1)
    assert farthest == by_distance(view, stock, lengths, -1)
    assert len(nearest) == len(stock) == 8
    ties = Counter(round(length, 6) for length in lengths.values())
    assert max(ties.values()) >= 2  # the test meets a tie
    assert NearestPallet().choose(view, third, s1) == ()
    assert FarthestPallet().choose(view, third, s1) == ()

    drawn = index(first_draw(plant.config, "policy.retrieval"), len(stock))
    answer = view.retrieval(order, s1)
    assert answer == (stock[drawn], *stock[:drawn], *stock[drawn + 1 :])
    assert invariants.checked > 0


def test_nearest_pallet_ties_and_routes() -> None:
    """P4-D11, P4-D12: a pallet without a route to the destination is left out; two pallets within 1e-9 m are ordered
    by ordinal, against their distances; 2e-9 m apart, by distance."""
    plant, _, pallets = sr03a_stock()
    view = plant.coordinator.view
    order = order_by_id(plant, "order-1")
    s1 = plant.coordinator.skus["S1"]
    first, second, third, fourth = pallets[:4]
    positions = {pallet.id: pallet.holder.id for pallet in pallets}  # ty: ignore[unresolved-attribute]
    replaced = Replaced(
        view,
        by_origin={
            positions[first.id]: 1.0 + 5e-10,  # within 1e-9 of the second: ordinal first
            positions[second.id]: 1.0,
            positions[third.id]: 2.0 + 2e-9,  # 2e-9 beyond the fourth: by distance
            positions[fourth.id]: 2.0,
            **{positions[p.id]: math.inf for p in pallets[4:8]},
        },
    )
    nearest = [pallet.id for pallet in NearestPallet().choose(replaced, order, s1)]  # ty: ignore[invalid-argument-type]
    farthest = [pallet.id for pallet in FarthestPallet().choose(replaced, order, s1)]  # ty: ignore[invalid-argument-type]
    assert nearest == [first.id, second.id, fourth.id, third.id]
    assert farthest == [third.id, fourth.id, first.id, second.id]


def test_fifo_pallet() -> None:
    """§15, C-01, P4-D12: ``FifoPallet`` answers every available pallet of the SKU by warehouse entry; two pallets
    entered at one instant by ordinal; a pallet created in a rack, which never entered by a drop-off
    (``entered_at`` None), by its creation time. It draws nothing."""
    plant, _, pallets = sr03a_stock()
    view = plant.coordinator.view
    order = order_by_id(plant, "order-1")
    s1 = plant.coordinator.skus["S1"]
    late = create_pallet(plant.racks[0].slot(1, 1, "left", 1), s1)  # created at 950 in a rack
    assert late.created_at == 950.0 and view.entered_at(late) is None
    assert all(view.entered_at(pallet) is None for pallet in pallets)
    # created at 0, in a rack: by creation time, then ordinal
    created = [pallet.id for pallet in sorted(pallets[:8], key=view.ordinal)] + [late.id]
    assert [pallet.id for pallet in FifoPallet().choose(view, order, s1)] == created
    first, second, third, fourth = pallets[:4]
    replaced = Replaced(
        view,
        entered={first.id: 800.0, second.id: 500.0, third.id: 500.0, fourth.id: 500.0},
    )
    answer = [pallet.id for pallet in FifoPallet().choose(replaced, order, s1)]  # ty: ignore[invalid-argument-type]
    created_at_zero = [pallet.id for pallet in pallets[4:8]]  # entered None, created at 0
    assert answer == [*created_at_zero, second.id, third.id, fourth.id, first.id, late.id]


# --- One stream per drawing policy (P4-D14) -------------------------------------------------------------------------

DRAWING: tuple[Callable[[], Any], ...] = (RandomFreeSlot, RandomNearestSlot, RandomPallet)


@pytest.mark.parametrize("make", DRAWING, ids=lambda make: make.__name__)
def test_a_drawing_policy_asked_before_attach_raises(make: Callable[[], Any]) -> None:
    """P4-D14: a drawing policy asked before ``attach`` raises ``RuntimeError``, before it reads the view."""
    policy = make()
    args: tuple[Any, ...] = (None, None) if make is RandomPallet else (None,)
    with pytest.raises(RuntimeError, match="attach"):
        policy.choose(None, *args)


@pytest.mark.parametrize("make", DRAWING, ids=lambda make: make.__name__)
def test_a_drawing_policy_attached_twice_raises(make: Callable[[], Any]) -> None:
    """P4-D14: a second ``attach`` raises ``RuntimeError`` and keeps the first stream; so one instance cannot serve two
    plants: the second ``build_plant`` with it raises."""
    policy = make()
    first, second = random.Random(1), random.Random(2)
    policy.attach(first)
    with pytest.raises(RuntimeError, match="attached"):
        policy.attach(second)
    # the first stream is kept: a question (here with no candidate) draws from it and not from the second
    expected, untouched = stream_copy(first), second.getstate()
    expected.random()
    empty = SimpleNamespace(config=sr01_config().with_defaults(), free_slots=lambda: (), stock=lambda sku: ())
    args: tuple[Any, ...] = (None, None) if make is RandomPallet else (SimpleNamespace(holder=None),)
    assert policy.choose(empty, *args) == ()
    assert first.getstate() == expected.getstate() and second.getstate() == untouched
    shared = make()
    slot = "retrieval" if make is RandomPallet else "storage"
    config = sr01_config()
    plant_of(config, **{slot: shared})
    with pytest.raises(RuntimeError, match="attached"):
        plant_of(config, **{slot: shared})


def test_the_policies_that_draw_nothing_have_no_attach() -> None:
    """The policies that draw nothing define no ``attach``: ``build_plant`` gives them no stream (R-02)."""
    for policy in (AssignAtRelease(), FifoPallet(), NearestPallet(), FarthestPallet()):
        assert not hasattr(policy, "attach")


def test_no_eligible_order_gives_none() -> None:
    """A-10: with free areas and no eligible order, ``AssignAtRelease`` answers None (with no free area it answers None
    too: ``test_assign_at_release_on_sr01`` at 1800)."""
    config = sr01_config()
    plant = plant_of(config)
    plant.env.activate()
    view = plant.coordinator.view
    assert view.eligible() == () and len(view.free_areas()) == 2
    assert AssignAtRelease().decide(view) is None
