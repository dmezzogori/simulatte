"""The stock slots of the decision round (design §5.4, W8, W34, W54, W56): the dispatch slots ``NearestIdle`` and
``RoundRobin``, the rest slots ``StayInPlace`` and ``NearestParking``, the charging slots ``ThresholdThenFull`` and
``EnergyAware``, and the gate of part B: three transfers on the new layer at the delivery times of 0.18.0.

Every world is a hand-built one with a full replay and the pallet invariants after every event; expected values are
computed from the model's rules (the default depletion is one unit of energy per metre, the default recharge one unit
per unit of time). Under the default speed profile a vehicle slows with its battery (Open 1 of the stage 1 review): no
test pins a time or an outcome of a vehicle travelling just above an empty battery.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import simpy

from simulatte import Trace, TraceRecorder
from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller, InvalidDecision, Send, Stay, Trigger, Wait
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.events import (
    AgvRouted,
    AgvStateChanged,
    ChargingEnded,
    ChargingRequested,
    ChargingReserved,
    ChargingStarted,
    DecisionApplied,
    MissionConcluded,
    MissionStarted,
    MissionStateChanged,
    TrafficWaitStarted,
    TrafficWaitStuck,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.pallet import Pallet, create_pallet, remove_pallet
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import (
    EnergyAware,
    NearestIdle,
    NearestParking,
    RoundRobin,
    StayInPlace,
    ThresholdThenFull,
)
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import (
    CongestionAwareRouter,
    FastestRouter,
    Route,
    RouteRequest,
    ShortestDistanceRouter,
)
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import ClaimRequest, GaveUp, TrafficView, WaitHooks
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
from simulatte.intralogistics.travel import standard_target
from simulatte.layout import Explicit

from tests.intralogistics.pallet_support import LINE, SKU_A, FleetWorld, PalletInvariants, builder_type, line_world
from tests.intralogistics.test_idle_traffic import Unreachable
from tests.intralogistics.test_missions import GiveUpOnce
from tests.intralogistics.traffic_support import FullReplay

DISPATCH = frozenset(
    {Trigger.REQUEST_OPENED, Trigger.VEHICLE_IDLE, Trigger.POSITION_FREED, Trigger.PALLET_CREATED, Trigger.TIMER}
)
CHARGING = frozenset({Trigger.VEHICLE_IDLE, Trigger.VEHICLE_READY})
REST = frozenset({Trigger.VEHICLE_IDLE, Trigger.PLACE_FREED, Trigger.WAY_FREED})


def coordinated(
    slots: Controller,
    *,
    idle: Iterable[str] = (),
    before: Callable[[FleetWorld, Coordinator], object] | None = None,
    after: Callable[[FleetWorld, Coordinator], object] | None = None,
    activate: bool = True,
    **world: Any,
) -> tuple[FleetWorld, Coordinator]:
    """The line of ``pallet_support`` with a coordinator deciding by `slots`; the vehicles named in `idle` are raised
    ``VEHICLE_IDLE`` before activation (no vehicle trigger is raised at activation), after `before` has run; `after`
    runs once the world is activated, at time 0 before the run (the commands that check routes need the traffic
    network of the activation)."""
    w = line_world(activate=False, **world)
    c = Coordinator(env=w.env, fleets=[w.fleet], controller=slots)
    if before is not None:
        before(w, c)
    for name in idle:
        c.raise_trigger(Trigger.VEHICLE_IDLE, w.agvs[name])
    if activate:
        w.env.activate()
        if after is not None:
            after(w, c)
    return w, c


def reserving(policy: Any = None) -> Callable[[Environment, Any], ReservationController]:
    return lambda env, graph: ReservationController(env=env, graph=graph, policy=policy)


def source_pallets(w: FleetWorld) -> list[Pallet]:
    found = [position.pallet for position in w.source.positions]
    assert all(pallet is not None for pallet in found)
    return found  # type: ignore[return-value]


def applied(w: FleetWorld, slot: str | None = None) -> list[tuple[float, str, str, tuple[str, ...]]]:
    """The decisions applied: ``(time, slot, decision, subjects)``, of `slot` when given."""
    return [
        (float(e.t), e.slot, e.decision, tuple(e.subjects))
        for e in w.of(DecisionApplied)
        if slot is None or e.slot == slot
    ]


def routed(w: FleetWorld, agv: str) -> list[tuple[float, str, str, str]]:
    """The routes of `agv`: ``(time, reason, origin, destination)``."""
    return [(float(e.t), e.reason, e.origin, e.destination) for e in w.of(AgvRouted, agv=agv)]


def level(agv: AGV) -> float:
    value = agv.battery_level_now()
    assert value is not None
    return value


# --- parameters and triggers ------------------------------------------------------------------------------------------


def test_the_slots_listen_to_their_triggers() -> None:
    assert NearestIdle().listens == RoundRobin().listens == DISPATCH
    assert StayInPlace().listens == NearestParking().listens == REST
    assert ThresholdThenFull().listens == EnergyAware().listens == CHARGING


@pytest.mark.parametrize(
    "build",
    [
        lambda: ThresholdThenFull(threshold=-0.1),
        lambda: ThresholdThenFull(threshold=1.5),
        lambda: ThresholdThenFull(threshold=math.nan),
        lambda: ThresholdThenFull(until=0.0),
        lambda: ThresholdThenFull(until=1.01),
        lambda: EnergyAware(reserve=-0.01),
        lambda: EnergyAware(reserve=1.01),
        lambda: EnergyAware(until=0.0),
        lambda: EnergyAware(until=math.nan),
    ],
)
def test_thresholds_reserves_and_targets_out_of_range_are_refused(build: Callable[[], object]) -> None:
    with pytest.raises(ValueError):
        build()


def test_the_bounds_of_the_ranges_are_accepted() -> None:
    assert (ThresholdThenFull(threshold=0.0, until=1.0).threshold, ThresholdThenFull(threshold=1.0).until) == (0.0, 1.0)
    assert (EnergyAware(reserve=0.0).reserve, EnergyAware(reserve=1.0, until=0.5).until) == (0.0, 0.5)


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_the_rest_slots_take_no_retry_delay(slot: type) -> None:
    """W68: the rest slots ask again at a release, not on a timer, so ``retry_after`` is gone."""
    with pytest.raises(TypeError):
        slot(retry_after=1.0)
    assert not hasattr(slot(), "retry_after")


# --- dispatch ---------------------------------------------------------------------------------------------------------


def test_nearest_idle_takes_the_vehicle_of_least_cost_ties_by_id() -> None:
    """``vehicle-0`` on ``WH_B_IN`` is 20 m from the pallets, ``vehicle-1`` and ``vehicle-2`` on ``N1`` 5 m: the two
    requests go to ``vehicle-1`` (the tie broken by id), then ``vehicle-2``; the sink is then full."""
    requests: list[TransportRequest] = []

    def open_two(w: FleetWorld, c: Coordinator) -> None:
        requests.extend(c.request(pallet, w.sink) for pallet in source_pallets(w))

    w, c = coordinated(
        Controller(dispatch=NearestIdle()),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N1", "vehicle-2": "N1"},
        before=open_two,
    )
    view, origin = c.view, w.source.positions[0]
    costs = [view.route_cost(w.agvs[f"vehicle-{i}"], view.node(w.agvs[f"vehicle-{i}"]), origin) for i in range(3)]
    assert costs == [20.0, 5.0, 5.0]
    w.env.run(until=0.5)
    assert applied(w) == [
        (0.0, "dispatch", "assign", ("mission-0", "vehicle-1", "pallet-0", "WH-B/0", "request-0")),
        (0.0, "dispatch", "assign", ("mission-1", "vehicle-2", "pallet-1", "WH-B/1", "request-1")),
    ]
    assert c.requests == () and [r.mission.agv.id for r in requests] == ["vehicle-1", "vehicle-2"]  # type: ignore[union-attr]


def test_nearest_idle_skips_a_request_whose_pallet_was_taken() -> None:
    """``pallet-0`` has an open request and is then taken by a mission given directly to ``vehicle-0``: the slot serves
    the next request instead."""

    def open_and_take(w: FleetWorld, c: Coordinator) -> None:
        first, second = source_pallets(w)
        c.request(first, w.sink)
        w.fleet.assign(first, w.holders["DST"].positions[0], w.agvs["vehicle-0"])
        c.request(second, w.sink)

    w, c = coordinated(
        Controller(dispatch=NearestIdle()),
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        holders=lambda env, ref: {"DST": Buffer(env=env, name="DST", node=ref("N3"), capacity=1)},
        before=open_and_take,
    )
    w.env.run(until=0.5)
    assert applied(w) == [(0.0, "dispatch", "assign", ("mission-1", "vehicle-1", "pallet-1", "WH-B/0", "request-1"))]
    assert [request.id for request in c.requests] == ["request-0"]


def test_a_request_to_a_full_destination_is_served_at_the_round_of_the_freed_position() -> None:
    """Review Focus 5: ``DST`` holds a pallet in its one position, so ``request-0`` stays open and the slot serves
    ``request-1``; at 3.0 the pallet of ``DST`` is removed and the round raised by ``POSITION_FREED`` serves
    ``request-0`` with the vehicle left idle."""
    seen: list[tuple[str, ...]] = []

    def open_two(w: FleetWorld, c: Coordinator) -> None:
        first, second = source_pallets(w)
        c.request(first, w.holders["DST"])
        c.request(second, w.sink)

    w, c = coordinated(
        Controller(dispatch=NearestIdle()),
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        holders=lambda env, ref: {
            "DST": Buffer(env=env, name="DST", node=ref("N3"), capacity=1, initial={SKU_A: 1}, put_time=1.0)
        },
        before=open_two,
    )
    dst = w.holders["DST"].positions[0]
    w.at(2.0, lambda: seen.append(tuple(request.id for request in c.requests)))
    w.at(3.0, lambda: remove_pallet(dst.pallet))  # type: ignore[arg-type]
    w.env.run()
    assert seen == [("request-0",)]
    assert applied(w) == [
        (0.0, "dispatch", "assign", ("mission-0", "vehicle-0", "pallet-1", "WH-B/0", "request-1")),
        (3.0, "dispatch", "assign", ("mission-1", "vehicle-1", "pallet-0", "DST/0", "request-0")),
    ]
    assert len(w.of(MissionConcluded)) == 2 and c.requests == ()


def test_nearest_idle_answers_nothing_when_no_vehicle_can_serve() -> None:
    """An incompatible type, then a router that finds no route to the pallets: the request stays open."""
    for compatible in (False, True):
        w, c = coordinated(
            Controller(dispatch=NearestIdle()),
            agv_type=builder_type(compatible=lambda item: compatible),
            before=lambda w, c: c.request(source_pallets(w)[0], w.sink),
        )
        if compatible:
            w.fleet.router = Unreachable(w.nodes["WH_A_OUT"])
        w.env.run()
        assert applied(w) == [] and [request.id for request in c.requests] == ["request-0"]


def test_dispatch_skips_a_destination_the_pallet_cannot_reach() -> None:
    """``ISLE`` has a single arc into ``N1``: no route leads there from the pallet, so the request to the buffer on it
    is skipped (``Fleet.assign`` would refuse it, ``unreachable``) and the next one is served; no run fails."""

    def open_two(w: FleetWorld, c: Coordinator) -> None:
        first, second = source_pallets(w)
        c.request(first, w.holders["DST"])
        c.request(second, w.sink)

    for slot in (NearestIdle, RoundRobin):
        w, c = coordinated(
            Controller(dispatch=slot()),
            one_way=[("ISLE", 5.0, -5.0, "N1")],
            holders=lambda env, ref: {"DST": Buffer(env=env, name="DST", node=ref("ISLE"), capacity=1)},
            before=open_two,
        )
        agv, origin = w.agvs["vehicle-0"], w.source.positions[0]
        assert c.view.route_cost(agv, origin, w.holders["DST"].positions[0], loaded=True) == math.inf
        w.env.run()
        assert applied(w) == [
            (0.0, "dispatch", "assign", ("mission-0", "vehicle-0", "pallet-1", "WH-B/0", "request-1"))
        ]
        assert [request.id for request in c.requests] == ["request-0"] and len(w.of(MissionConcluded)) == 1


def test_round_robin_cycles_over_the_idle_vehicles() -> None:
    """Three idle vehicles and a request every 30.0 (each transfer is over before the next request): the cursor gives
    ``vehicle-0``, ``vehicle-1``, ``vehicle-2`` and ``vehicle-0`` again, whatever the costs."""
    vehicles = {"vehicle-0": "N1", "vehicle-1": "N1", "vehicle-2": "N1"}
    w, c = coordinated(Controller(dispatch=RoundRobin()), vehicles=vehicles, source_capacity=4)

    def request() -> None:
        c.request(c.view.pallets(SKU_A, holder=w.source, available=True)[0], w.sink)

    for time in (0.0, 30.0, 60.0, 90.0):
        w.at(time, request)
    w.env.run()
    assert [(time, subjects[1]) for time, _, _, subjects in applied(w, "dispatch")] == [
        (0.0, "vehicle-0"),
        (30.0, "vehicle-1"),
        (60.0, "vehicle-2"),
        (90.0, "vehicle-0"),
    ]
    assert len(w.of(MissionConcluded)) == 4


def test_round_robin_answers_nothing_without_a_vehicle() -> None:
    w, c = coordinated(
        Controller(dispatch=RoundRobin()),
        agv_type=builder_type(compatible=lambda item: False),
        before=lambda w, c: c.request(source_pallets(w)[0], w.sink),
    )
    w.env.run()
    assert applied(w) == [] and len(c.requests) == 1


@pytest.mark.parametrize(
    ("slot", "chosen"), [(NearestIdle, ["vehicle-0", "vehicle-1"]), (RoundRobin, ["vehicle-9", "vehicle-1"])]
)
def test_dispatch_candidates_come_in_fleet_then_id_order(slot: type, chosen: list[str]) -> None:
    """Two fleets, ``second`` (``vehicle-9``) joined first, then the line's (``vehicle-0``, ``vehicle-1``), all on
    ``N1``: ``NearestIdle`` breaks the tie of cost by id across fleets; ``RoundRobin`` takes its candidates in fleet
    then id order, ``vehicle-9`` at the cursor 0 and, with ``vehicle-0`` and ``vehicle-1`` left, ``vehicle-1`` at the
    cursor 1. A vehicle of no fleet of the coordinator raised idle by user code is ignored."""
    w = line_world(
        activate=False, vehicles={"vehicle-0": "N1", "vehicle-1": "N1"}, strays={"vehicle-9": "N1", "x": "N3"}
    )
    second = Fleet(env=w.env, graph=w.env.layout.graph(), vehicles=[w.agvs["vehicle-9"]], name="second")
    c = Coordinator(env=w.env, fleets=[second, w.fleet], controller=Controller(dispatch=slot(), rest=StayInPlace()))
    for pallet in source_pallets(w):
        c.request(pallet, w.sink)
    c.raise_trigger(Trigger.VEHICLE_IDLE, w.agvs["x"])
    w.env.activate()
    w.env.run(until=0.5)
    assert [subjects[1] for _, _, _, subjects in applied(w)] == chosen


# --- rest -------------------------------------------------------------------------------------------------------------


def test_stay_in_place_moves_a_vehicle_off_a_service_node_under_a_controller_of_occupancy() -> None:
    """After its delivery ``vehicle-0`` is idle on ``WH_B_IN``, the sink's node: it is sent, for ``rest``, to the node
    of the standard search, computed here at the conclusion."""
    expected: list[Node | None] = []

    def assign(w: FleetWorld, c: Coordinator) -> None:
        w.fleet.assign(source_pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])

    w, _ = coordinated(
        Controller(rest=StayInPlace()), agv_type=builder_type(length=0.0), controller=reserving(), after=assign
    )
    agv = w.agvs["vehicle-0"]
    w.env.bus.subscribe(
        lambda event: expected.append(standard_target(w.fleet.executor, agv, idle=True, purpose="rest")),
        (MissionConcluded,),
    )
    w.env.run()
    (target,) = expected
    assert target is not None and target not in w.fleet.service_nodes
    (concluded,) = w.of(MissionConcluded)
    assert routed(w, "vehicle-0")[-1] == (float(concluded.t), "rest", "WH_B_IN", target.id)
    assert applied(w, "rest") == [(float(concluded.t), "rest", "send", ("vehicle-0", target.id))]
    assert agv.current_node == target and agv.state is AGVState.IDLE


def test_stay_in_place_leaves_a_vehicle_for_which_the_standard_search_finds_no_node() -> None:
    """Every other node of the line is taken: ``vehicle-0`` stays on ``WH_B_IN`` and the round's rest rule allows it."""
    w, c = coordinated(
        Controller(rest=StayInPlace()),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N1", "vehicle-2": "N2", "vehicle-3": "N3"},
        agv_type=builder_type(length=0.0),
        controller=reserving(),
        idle=["vehicle-0"],
    )
    assert c.view.on_service_node(w.agvs["vehicle-0"]) and c.view.standard_target(w.agvs["vehicle-0"]) is None
    w.env.run()
    assert applied(w) == [] and w.agvs["vehicle-0"].current_node == w.nodes["WH_B_IN"]


def test_stay_in_place_leaves_a_vehicle_on_a_service_node_under_free_flow() -> None:
    """Under free flow no node is a service node for the rest rule: the vehicle stays on the sink's node."""

    def assign(w: FleetWorld, c: Coordinator) -> None:
        w.fleet.assign(source_pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])

    w, _ = coordinated(Controller(rest=StayInPlace()), after=assign)
    w.env.run()
    assert applied(w) == [] and w.agvs["vehicle-0"].current_node == w.nodes["WH_B_IN"]


def test_stay_in_place_sends_to_a_parking_area_the_standard_search_finds() -> None:
    """The standard search for an idle vehicle takes the node of a parking area with a free place first: the slot names
    the area, so that a place is reserved."""
    w, _ = coordinated(
        Controller(rest=StayInPlace()),
        vehicles={"vehicle-0": "WH_B_IN"},
        agv_type=builder_type(length=0.0),
        controller=reserving(),
        sides=[("P", 10.0, 5.0, "N2")],
        areas={"PA": ("P", 1)},
        idle=["vehicle-0"],
    )
    w.env.run()
    assert applied(w) == [(0.0, "rest", "send", ("vehicle-0", "PA"))]
    assert w.areas["PA"].parked == (w.agvs["vehicle-0"],)


def test_nearest_parking_takes_a_place_and_falls_back_to_stay_in_place() -> None:
    """``vehicle-0`` on ``WH_B_IN`` takes the one place of ``PA``; ``vehicle-1`` on ``WH_A_OUT``, a service node, finds
    no place and is sent to the node of the standard search, computed here when the place is reserved."""
    expected: list[Node | None] = []
    w, _ = coordinated(
        Controller(rest=NearestParking()),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "WH_A_OUT"},
        agv_type=builder_type(length=0.0),
        controller=reserving(),
        sides=[("P", 15.0, 5.0, "N3")],
        areas={"PA": ("P", 1)},
        idle=["vehicle-0", "vehicle-1"],
        activate=False,
    )
    v1 = w.agvs["vehicle-1"]

    def first_send(event: Any) -> None:
        if not expected:
            expected.append(standard_target(w.fleet.executor, v1, idle=True, purpose="rest"))

    w.env.bus.subscribe(first_send, (DecisionApplied,))
    w.env.activate()
    w.env.run()
    (target,) = expected
    assert target is not None and target not in w.fleet.service_nodes and target.id != "P"
    assert applied(w) == [
        (0.0, "rest", "send", ("vehicle-0", "PA")),
        (0.0, "rest", "send", ("vehicle-1", target.id)),
    ]
    assert w.areas["PA"].parked == (w.agvs["vehicle-0"],) and v1.current_node == target


def test_nearest_parking_ties_by_the_area_order_and_leaves_a_parked_vehicle() -> None:
    """Two areas at 10 m from ``WH_B_IN``: the first of the fleet's order wins. A vehicle on a parking node stays."""
    w, _ = coordinated(
        Controller(rest=NearestParking()),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "Q"},
        sides=[("P", 15.0, 5.0, "N3"), ("Q", 15.0, -5.0, "N3")],
        areas={"PB": ("Q", 2), "PA": ("P", 1)},
        idle=["vehicle-0", "vehicle-1"],
    )
    view = Coordinator.of(w.env).view  # type: ignore[union-attr]
    origin = w.nodes["WH_B_IN"]
    assert view.route_cost(w.agvs["vehicle-0"], origin, w.nodes["P"]) == view.route_cost(
        w.agvs["vehicle-0"], origin, w.nodes["Q"]
    )
    w.env.run()
    assert applied(w) == [(0.0, "rest", "send", ("vehicle-0", "PB"))]


def test_nearest_parking_with_no_place_and_off_a_service_node_answers_nothing() -> None:
    w, _ = coordinated(
        Controller(rest=NearestParking()),
        vehicles={"vehicle-0": "N2"},
        sides=[("P", 15.0, 5.0, "N3")],
        areas={"PA": ("P", 1)},
        idle=["vehicle-0"],
    )
    w.fleet.router = Unreachable(w.nodes["P"])
    w.env.run()
    assert applied(w) == []


def test_wait_only_with_stay_in_place_leaves_an_idle_blocker_and_the_wait_is_stuck() -> None:
    """``vehicle-1``, idle on ``N1``, is in the way of ``vehicle-0``'s travel to ``WH_A_OUT``: ``StayInPlace`` leaves it
    there (``N1`` is not a service node) and ``WaitOnly`` does not ask it to move (W34)."""

    def assign(w: FleetWorld, c: Coordinator) -> None:
        w.fleet.assign(source_pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])

    w, _ = coordinated(
        Controller(rest=StayInPlace()),
        vehicles={"vehicle-0": "N2", "vehicle-1": "N1"},
        agv_type=builder_type(length=0.0),
        controller=reserving(WaitOnly()),
        sides=[("SIDE", 5.0, 5.0, "N1")],
        idle=["vehicle-1"],
        after=assign,
    )
    w.env.run()
    assert [e.agv for e in w.of(TrafficWaitStuck)] == ["vehicle-0"]
    assert routed(w, "vehicle-1") == [] and w.agvs["vehicle-1"].current_node == w.nodes["N1"]
    assert applied(w) == []


class Spy:
    """A slot that asks `slot` and records each answer: ``(now, answer, state)``, the state of the vehicle a ``Send``
    names when it is answered (None for another answer); and, in `freed`, ``(now, vehicle)`` for each ``WAY_FREED``
    raised in a round it is asked in (once per call)."""

    def __init__(self, slot: Any) -> None:
        self.slot = slot
        self.listens = slot.listens
        self.answers: list[tuple[float, Any, AGVState | None]] = []
        self.freed: list[tuple[float, str]] = []

    def decide(self, view: Any) -> Any:
        self.freed.extend((view.now, subject.id) for trigger, subject in view.raised() if trigger is Trigger.WAY_FREED)
        answer = self.slot.decide(view)
        self.answers.append((view.now, answer, answer.agv.state if isinstance(answer, Send) else None))
        return answer


def demand_world(seed: int, rest: Any, controller: Any = None) -> tuple[FleetWorld, Coordinator]:
    """The world of the review's probes: three vehicles on ``N1``, ``N2`` and ``N3`` at levels drawn from 75 to 100,
    the station ``CS`` of one place on ``S2`` beside ``N2``, the parking areas ``P`` on ``S1`` (beside ``N1``) and
    ``Q`` on ``S3`` (beside ``N3``) of one place each, a free side node ``S4`` beside ``N2`` and a source of capacity 4;
    ``ThresholdThenFull(0.6)``, ``NearestIdle`` and `rest`. A request of ``A`` to the sink is opened at exponential
    intervals of mean 25 while fewer than three are open. The draws come from ``random.Random(seed)``."""
    rng = random.Random(seed)
    names = ("vehicle-0", "vehicle-1", "vehicle-2")
    levels = {name: rng.uniform(75, 100) for name in names}
    w, c = coordinated(
        Controller(charging=ThresholdThenFull(0.6), dispatch=NearestIdle(), rest=rest),
        agv_type=builder_type(length=1.0, battery_capacity=100.0),
        vehicles=dict(zip(names, ("N1", "N2", "N3"), strict=True)),
        levels=levels,
        sides=[("S1", 5.0, 5.0, "N1"), ("S2", 10.0, 5.0, "N2"), ("S3", 15.0, 5.0, "N3"), ("S4", 10.0, -5.0, "N2")],
        areas={"P": ("S1", 1), "Q": ("S3", 1)},
        stations={"CS": ("S2", 1)},
        source_capacity=4,
        controller=controller,
    )

    def demand() -> Any:
        while True:
            yield w.env.timeout(rng.expovariate(1 / 25.0))
            pallet = w.source.available(SKU_A)
            if pallet is not None and len(c.requests) < 3:
                c.request(pallet, w.sink)

    w.env.process(demand())
    return w, c


def test_the_rest_slot_asks_again_while_a_vehicle_that_must_move_has_no_way_off() -> None:
    """Review I1, seed 4 of the review's probe, under ``ReservationController`` with ``StandardTrafficPolicy``. Before,
    the rest slot looked only at the vehicles raised in its round: ``vehicle-0``, charged at 109.86 with no node of the
    standard search and no free parking place, held the station for ever, and the fleet stopped at 138.13 with three
    requests open.

    Now, at 106.91, ``vehicle-2`` concludes a mission on the sink's node and is queued at the full station; it is not
    sent to park (I4), and the search without the parking areas' nodes finds no node while the others move: the slot
    keeps it and, asked again when another vehicle releases what blocks it (``WAY_FREED``, W68), moves it to ``S4``
    once that is free, still queued. The slot answers no ``Wait``. ``vehicle-0`` leaves the station at the instant it
    has charged, and the fleet serves requests to the end of the run."""
    rest = Spy(NearestParking())
    w, _ = demand_world(4, rest, reserving(StandardTrafficPolicy()))
    w.env.run(until=3000.0)
    answers = [(time, answer, state) for time, answer, state in rest.answers]
    assert not any(isinstance(answer, Wait) for _, answer, _ in answers)
    queued = [float(e.t) for e in w.of(AgvStateChanged, agv="vehicle-2") if e.state == "CHARGING_WAIT"]
    first = queued[0]
    assert math.isclose(first, 106.91, abs_tol=0.01) and w.of(MissionConcluded)[2].agv == "vehicle-2"
    assert (first, None, None) in answers  # no node for it in the round of its VEHICLE_IDLE: kept
    moved = next(
        (time, answer.target.id, state)
        for time, answer, state in answers
        if isinstance(answer, Send) and answer.agv.id == "vehicle-2"
    )
    assert moved[1:] == ("S4", AGVState.CHARGING_WAIT) and moved[0] > first + 10.0
    assert (moved[0], "vehicle-2") in rest.freed  # asked again at a release of what blocked it
    (ended, *_) = w.of(ChargingEnded)
    assert ended.agv == "vehicle-0" and (float(ended.t), "rest", "S2") in [r[:3] for r in routed(w, "vehicle-0")]
    concluded = [float(e.t) for e in w.of(MissionConcluded)]
    assert len(concluded) >= 30 and max(concluded) > 2900.0 and w.env.now == 3000.0


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_a_vehicle_that_must_move_and_cannot_with_nothing_busy_gets_no_wait(slot: type) -> None:
    """Every other node of the line is taken and no vehicle is busy: nothing is released, so the slot answers nothing
    (no ``Wait``, no endless timer), the vehicle is kept and the run ends at once."""
    rest = Spy(slot())
    w, _ = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N1", "vehicle-2": "N2", "vehicle-3": "N3"},
        agv_type=builder_type(length=0.0),
        controller=reserving(),
        idle=["vehicle-0"],
    )
    w.env.run()
    assert [answer for _, answer, _ in rest.answers] == [None] and w.env.now == 0.0
    assert w.agvs["vehicle-0"].current_node == w.nodes["WH_B_IN"]


class GivesUpUntil(ReservationController):
    """A reservation controller that ends with ``GaveUp`` at once every claim asked before `until` (inclusive) for a
    travel that may give up (a rest move may, with no delay); later claims are a reservation controller's."""

    def __init__(self, env: Environment, graph: Any, until: float = 0.0) -> None:
        super().__init__(env=env, graph=graph)
        self.until = until

    def request(self, agv: AGV, claim: Any, hooks: WaitHooks) -> ClaimRequest:
        if agv.env.now <= self.until and hooks.give_up(0.0):
            event = simpy.Event(agv.env)
            event.succeed(GaveUp())
            return ClaimRequest(agv, claim, hooks, event)
        return super().request(agv, claim, hooks)


def giving_up(until: float = 0.0) -> Callable[[Environment, Any], GivesUpUntil]:
    return lambda env, graph: GivesUpUntil(env, graph, until)


def test_a_rest_move_that_gives_up_at_once_is_not_sent_again_at_the_same_instant() -> None:
    """``vehicle-0``, idle on ``N1``, is sent to the parking area ``PA``; the controller ends the move's first claim
    with ``GaveUp``, so the move ends at once where it started and the vehicle is idle again. Before the fix the slot
    sent the same move again at the same instant until ``settle_limit`` failed the run as ``stalled``; now it skips the
    vehicle at that instant (``view.move_returned`` names the move's purpose then, and nothing later), and the vehicle,
    which may rest on ``N1``, stays there."""
    w, c = coordinated(
        Controller(rest=NearestParking()),
        agv_type=builder_type(length=0.0),
        controller=giving_up(),
        sides=[("P", 15.0, 5.0, "N3")],
        areas={"PA": ("P", 1)},
        idle=["vehicle-0"],
    )
    w.env.run()
    assert routed(w, "vehicle-0") == [(0.0, "rest", "N1", "P")]
    assert applied(w, "rest") == [(0.0, "rest", "send", ("vehicle-0", "PA"))]
    agv = w.agvs["vehicle-0"]
    assert (agv.state, agv.current_node, w.env.now) == (AGVState.IDLE, w.nodes["N1"], 0.0)
    assert w.areas["PA"].reserved == () and w.areas["PA"].parked == ()
    assert c.view.move_returned(agv) == "rest"
    w.env.run(until=1.0)
    assert c.view.move_returned(agv) is None


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_a_vehicle_on_a_service_node_whose_rest_move_gives_up_at_once_is_moved_later(slot: type) -> None:
    """``vehicle-0`` stands on ``WH_B_IN``, a service node, and must move; ``vehicle-1`` picks up on ``WH_A_OUT`` and
    leaves it at 2.0. Every claim asked at time 0 is given up, so the rest move ends at once where it started: the slot
    does not send it again at that instant but keeps it, with no resource named (its way out is not blocked), so any
    release by another vehicle asks again (W68). At 2.0 ``vehicle-1`` leaves ``WH_A_OUT``: the move is sent again and
    the vehicle leaves the service node for ``P`` (the parking area ``PA`` there, which both slots take). No
    ``Wait``."""
    rest = Spy(slot())

    def assign(w: FleetWorld, c: Coordinator) -> None:
        w.fleet.assign(source_pallets(w)[0], w.sink.positions[1], w.agvs["vehicle-1"])

    w, _ = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "WH_A_OUT"},
        agv_type=builder_type(length=0.0),
        controller=giving_up(),
        sides=[("P", 20.0, 5.0, "WH_B_IN")],
        areas={"PA": ("P", 1)},
        idle=["vehicle-0"],
        after=assign,
    )
    w.env.run()
    assert [r[:2] for r in routed(w, "vehicle-0")] == [(0.0, "rest"), (2.0, "rest")]
    assert not any(isinstance(answer, Wait) for _, answer, _ in rest.answers)
    assert sorted({time for time, agv in rest.freed if agv == "vehicle-0"}) == [2.0]
    agv = w.agvs["vehicle-0"]
    assert (agv.state, agv.current_node) == (AGVState.IDLE, w.nodes["P"]) and w.areas["PA"].parked == (agv,)
    assert len(w.of(MissionConcluded)) == 1


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_a_vehicle_whose_rest_move_gives_up_at_once_with_nothing_busy_stays_on_the_service_node(slot: type) -> None:
    """``vehicle-0`` alone on ``WH_B_IN``, a service node, and every claim at time 0 given up: its rest move ends at
    once where it started and the slot keeps it, as a vehicle without a target; no other vehicle releases anything, so
    nothing asks again (no ``Wait``, W68) and the run ends at 0 without a failure, the vehicle on the service node.
    ``Stay`` of that vehicle is legal at that instant (it waits to move, it does not rest by choice) and refused once
    time has passed."""
    rest = Spy(slot())
    w, c = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "WH_B_IN"},
        agv_type=builder_type(length=0.0),
        controller=giving_up(),
        sides=[("P", 20.0, 5.0, "WH_B_IN")],
        areas={"PA": ("P", 1)},
        idle=["vehicle-0"],
    )
    w.env.run()
    agv = w.agvs["vehicle-0"]
    assert routed(w, "vehicle-0") == [(0.0, "rest", "WH_B_IN", "P")]
    answers = [answer for _, answer, _ in rest.answers]
    assert sum(isinstance(answer, Send) for answer in answers) == 1 and answers[-1] is None
    assert not any(isinstance(answer, Wait) for answer in answers)
    assert (w.env.now, agv.state, agv.current_node) == (0.0, AGVState.IDLE, w.nodes["WH_B_IN"])
    assert c.view.on_service_node(agv) and c.view.standard_target(agv) is not None
    assert c.apply(Stay(agv)) == ("vehicle-0",)
    w.env.run(until=1.0)
    with pytest.raises(InvalidDecision) as refused:
        c.apply(Stay(agv))
    assert refused.value.rule == "stay_on_service_node"


def test_move_returned_answers_none_for_a_move_cut_short_and_after_another_move() -> None:
    """Without a coordinator: a rest move cut short by a mission before it travelled ends where it started at that
    instant, but was not given up, so ``move_returned`` answers None; a rest move given up at once answers ``"rest"``
    until another move is sent at the same instant, and stays None when that move is cut short in turn."""
    w = line_world(
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        agv_type=builder_type(length=0.0),
        controller=giving_up(),
    )
    fleet, first, second = w.fleet, *source_pallets(w)
    v0, v1 = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    fleet.send(v0, w.nodes["N3"], "rest")
    fleet.assign(first, w.sink.positions[0], v0)  # cuts the move short before it travels
    while fleet.current(v0) is None:
        w.env.step()
    assert (w.env.now, v0.current_node) == (0.0, w.nodes["N1"]) and fleet.move_returned(v0) is None
    fleet.send(v1, w.nodes["N3"], "rest")
    while fleet.busy(v1):
        w.env.step()
    assert (w.env.now, v1.current_node, fleet.move_returned(v1)) == (0.0, w.nodes["N2"], "rest")
    fleet.send(v1, w.nodes["N3"], "make_way")
    assert fleet.move_returned(v1) is None  # another move was sent
    fleet.assign(second, w.sink.positions[1], v1)  # and cut short
    while fleet.current(v1) is None:
        w.env.step()
    assert (w.env.now, v1.current_node) == (0.0, w.nodes["N2"]) and fleet.move_returned(v1) is None


def test_move_ended_answers_the_purpose_of_a_move_that_ended_now_only() -> None:
    """Without a coordinator: a make-way move that arrives answers ``"make_way"`` at its arrival instant, where
    ``move_returned`` answers None (it left its node), and None once time has passed; a move given up at once answers
    its purpose too, and None once another move is sent."""
    w = line_world(vehicles={"vehicle-0": "N1"}, agv_type=builder_type(length=0.0))
    fleet, agv = w.fleet, w.agvs["vehicle-0"]
    fleet.send(agv, w.nodes["N3"], "make_way")
    while fleet.busy(agv):
        w.env.step()
    assert agv.current_node == w.nodes["N3"] and fleet.move_ended(agv) == "make_way"
    assert fleet.move_returned(agv) is None
    w.env.run(until=w.env.now + 1.0)
    assert fleet.move_ended(agv) is None
    w = line_world(
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"}, agv_type=builder_type(length=0.0), controller=giving_up()
    )
    fleet, agv = w.fleet, w.agvs["vehicle-1"]
    fleet.send(agv, w.nodes["N3"], "rest")
    while fleet.busy(agv):
        w.env.step()
    assert (fleet.move_ended(agv), fleet.move_returned(agv)) == ("rest", "rest")
    fleet.send(agv, w.nodes["N3"], "rest")
    assert fleet.move_ended(agv) is None


def test_a_rest_move_given_up_in_a_head_on_wait_is_not_sent_again_at_that_instant() -> None:
    """The regression on a real path, under ``ReservationController`` with ``StandardTrafficPolicy(max_resolutions=0)``:
    ``vehicle-0`` is idle on ``WH_B_IN``, ``vehicle-1`` picks up on ``N3`` for the sink, and the parking area ``PA``
    is beyond ``N3`` (on ``P``, beside ``N2``); a spur ``S2`` leaves ``WH_B_IN``. The rest move to ``PA`` waits on
    ``vehicle-1`` and gives up at 2.0, where it started. Before the fix ``NearestParking`` sent it again at 2.0, each
    move given up at once, until the run failed ``stalled`` at 2.0 with 1001 rest routes. Now it is skipped at 2.0,
    the controller moves ``vehicle-0`` out of the way to ``S2``, where it stays: idle at the end of a make-way move and
    off a service node, it is not sent to park (D1 of the investigation of the deadlock share; before, the rest move
    was made at 6.5 and the run ended at 28.36). The run returns."""
    policy = StandardTrafficPolicy(max_resolutions=0)

    def assign(w: FleetWorld, c: Coordinator) -> None:
        pallet = w.holders["SRC"].positions[0].pallet
        w.fleet.assign(pallet, w.sink.positions[1], w.agvs["vehicle-1"])

    w, _ = coordinated(
        Controller(rest=NearestParking()),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N3"},
        agv_type=builder_type(length=1.0),
        controller=reserving(policy),
        sides=[("P", 10.0, 5.0, "N2"), ("S2", 20.0, 5.0, "WH_B_IN")],
        areas={"PA": ("P", 1)},
        holders=lambda env, ref: {
            "SRC": Buffer(env=env, name="SRC", node=ref("N3"), capacity=1, initial={SKU_A: 1}, pick_time=1.0)
        },
        idle=["vehicle-0"],
        after=assign,
    )
    w.env.run()
    assert [r[:2] for r in routed(w, "vehicle-0")] == [(0.0, "rest"), (2.0, "make_way")]
    assert round(w.env.now, 2) == 19.76 and len(w.of(MissionConcluded)) == 1
    assert w.agvs["vehicle-0"].current_node.id == "S2"


def test_nearest_parking_moves_a_charged_vehicle_off_a_station_on_a_parking_node() -> None:
    """The station ``CS`` and the parking area ``PC`` share the node ``C``: charged there, ``vehicle-0`` must leave the
    station all the same. ``PC``'s node is its own, so it goes to ``PB``, the other area."""
    w, c = station_world(
        Controller(charging=ThresholdThenFull(), rest=NearestParking()),
        levels={"vehicle-0": 20.0},
        sides=[("C", 10.0, 5.0, "N2"), ("P", 15.0, 5.0, "N3")],
        areas={"PC": ("C", 1), "PB": ("P", 1)},
    )
    w.env.run()
    agv = w.agvs["vehicle-0"]
    (ended,) = w.of(ChargingEnded)
    assert applied(w, "rest") == [(float(ended.t), "rest", "send", ("vehicle-0", "PB"))]
    assert w.areas["PB"].parked == (agv,) and not c.view.charging(agv) and w.stations["CS"].occupants == ()


def test_a_vehicle_queued_to_charge_is_not_sent_to_park() -> None:
    """Review I4 (seed 2 of the review's probe, free flow): ``vehicle-0`` concludes a mission at 153.83 with 23.9 left
    and is queued at the full station. The rest slot asked in that round leaves it where it stands (under free flow no
    node is a service node): it is never sent to a parking area, which is how it emptied its battery before, and the
    run reaches its end."""
    rest = Spy(NearestParking())
    w, _ = demand_world(2, rest)
    w.env.run(until=3000.0)
    sends = [(time, answer.agv.id, state) for time, answer, state in rest.answers if isinstance(answer, Send)]
    assert sends and all(state is not AGVState.CHARGING_WAIT for _, _, state in sends)
    queued = [float(e.t) for e in w.of(AgvStateChanged, agv="vehicle-0") if e.state == "CHARGING_WAIT"]
    assert queued and math.isclose(queued[0], 153.83, abs_tol=0.01)
    assert w.env.now == 3000.0


def stepped(env: Environment, limit: int = 5000) -> bool:
    """Step `env` until its queue is empty or `limit` steps were taken; whether the queue emptied (the run ended)."""
    for _ in range(limit):
        if env.peek() == math.inf:
            return True
        env.step()
    return env.peek() == math.inf


@pytest.mark.parametrize(("policy", "end"), [(WaitOnly, 49.98), (StandardTrafficPolicy, 51.0)])
@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_no_retry_is_answered_behind_a_wait_that_never_ends(policy: type, end: float, slot: type) -> None:
    """Round 2, N1 (the review's q3): ``vehicle-0`` concludes on ``WH_B_IN`` and must move, but finds no node, while
    ``vehicle-1``, loaded, waits behind it for good. The slot keeps ``vehicle-0``; a wait releases nothing, so nothing
    asks again (W68), and the run without a horizon ends with its stuck wait where it ended before the slots retried,
    at 49.98 (``StandardTrafficPolicy``: its last review, at 51.0). Before round 2's fix the slot answered ``Wait``
    every 1.0 for ever."""
    rest = Spy(slot())
    w, _ = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "N1", "vehicle-1": "SA"},
        agv_type=builder_type(length=1.0, unload_time=30.0),
        sides=[("SA", 5.0, 5.0, "N1")],
        holders=lambda env, ref: {"X": Buffer(env=env, name="X", node=ref("SA"), capacity=1)},
        controller=reserving(policy()),
    )
    first, second = source_pallets(w)
    w.fleet.assign(first, w.sink.positions[0], w.agvs["vehicle-0"])
    w.at(12.0, lambda: w.fleet.assign(second, w.sink.positions[1], w.agvs["vehicle-1"]))
    assert stepped(w.env)
    assert round(w.env.now, 2) == end and [e.agv for e in w.of(TrafficWaitStuck)] == ["vehicle-1"]
    assert not any(isinstance(answer, Wait) for _, answer, _ in rest.answers)
    assert w.agvs["vehicle-1"].state is AGVState.TRAFFIC_WAIT and len(w.of(MissionConcluded)) == 1


def ready_world(
    slot: type,
    policy: Any,
    vehicles: dict[str, str] | None = None,
    then: Callable[[FleetWorld], object] | None = None,
    **world: Any,
) -> tuple[FleetWorld, Spy]:
    """W66, closed by W68: ``vehicle-0`` stands on ``WH_B_IN``, the sink's node (a service node under the reservation
    controller of `policy`), and must move; its only way out is ``N3``, where ``vehicle-1`` stands, and ``P`` is a free
    side node of ``N3``. Before the run ``vehicle-1`` is given the source's first pallet for the sink, then `then`
    runs: ready at the round of time 0 (unless `then` changes it), its mission starts at the end of that round."""
    rest = Spy(slot())

    def assign(w: FleetWorld, c: Coordinator) -> None:
        w.fleet.assign(source_pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-1"])
        if then is not None:
            then(w)

    w, _ = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N3", **(vehicles or {})},
        agv_type=builder_type(length=0.0),
        controller=reserving(policy),
        idle=["vehicle-0"],
        after=assign,
        **{"sides": [("P", 15.0, 5.0, "N3")], **world},
    )
    return w, rest


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_the_rest_slot_asks_again_when_the_only_other_vehicle_starts_its_mission(slot: type) -> None:
    """W66 (Davide, 2026-12-05; closed by W68), under ``WaitOnly``: at 0.0 ``vehicle-0`` must leave the sink's node and
    finds no node (``vehicle-1`` stands on ``N3``), and ``vehicle-1`` is ready, its mission about to start at the end of
    the round. The slot keeps ``vehicle-0`` with ``N3``; ``vehicle-1`` leaves ``N3`` as its mission starts, and that
    release asks again in a round of the same instant (``WAY_FREED``): ``vehicle-0`` goes to ``P`` at 0.0 and
    ``vehicle-1`` delivers its pallet to the sink. No ``Wait``. Under W66 in part the slot answered ``Wait`` and moved
    it at 1.0; before that, a ready vehicle did not count: the slot answered None, nothing asked it again, and
    ``vehicle-1`` waited for good behind ``vehicle-0`` on the sink's node (its wait stuck at 19.23, no mission
    concluded)."""
    w, rest = ready_world(slot, WaitOnly())
    assert stepped(w.env)
    assert rest.answers[0][:2] == (0.0, None)
    assert routed(w, "vehicle-0") == [(0.0, "rest", "WH_B_IN", "P")]
    assert sorted(set(rest.freed)) == [(0.0, "vehicle-0")]
    assert not any(isinstance(answer, Wait) for _, answer, _ in rest.answers)
    assert [e.agv for e in w.of(MissionConcluded)] == ["vehicle-1"] and not w.of(TrafficWaitStuck)


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_a_vehicle_kept_behind_a_vehicle_that_never_leaves_is_not_asked_again(slot: type) -> None:
    """The scene above with ``vehicle-2`` idle on ``N2`` and ``GiveUpOnce(retry_after=10.0)``: ``vehicle-1``, ready at
    0.0 (the slot keeps ``vehicle-0``), gives up its first claim behind ``vehicle-2`` at once and stands out the delay
    on ``N3``; at 10.0 it goes on and waits behind ``vehicle-2`` for good, still on ``N3``. Nothing that blocks
    ``vehicle-0`` is released, so the slot is not asked again (W68: no timer), and ``vehicle-0`` stays on the sink's
    node; the run without a horizon ends."""
    w, rest = ready_world(slot, GiveUpOnce(retry_after=10.0), vehicles={"vehicle-2": "N2"})
    assert stepped(w.env)
    assert [(time, answer) for time, answer, _ in rest.answers] == [(0.0, None)] and rest.freed == []
    assert w.states("vehicle-1")[:3] == [
        (0.0, "IDLE", "UNLOADED_TRAVEL"),
        (0.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"),
        (10.0, "TRAFFIC_WAIT", "IDLE"),
    ]
    assert routed(w, "vehicle-0") == [] and w.agvs["vehicle-0"].current_node == w.nodes["WH_B_IN"]


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
def test_a_vehicle_queued_at_a_full_station_releases_nothing_for_the_kept_vehicle(slot: type) -> None:
    """The scene above with the station ``CS`` of one place on ``C``, a dead end beyond the sink's node:
    ``vehicle-2`` charges there from 0.0 to 0.5, and ``vehicle-1``, given a charge after its mission, is queued at the
    full station in ``CHARGING_WAIT``, its mission confirmed, so it is not ready. The slot keeps ``vehicle-0`` at 0.0;
    at 0.5 ``vehicle-2`` has charged and must leave the station's node, which it cannot either, and is kept in the
    round of its ``VEHICLE_IDLE``. Nothing is released (a request queued at a full station does not end by itself), so
    nothing asks again (W68: no timer), and the run without a horizon ends at 0.5."""

    def charges(w: FleetWorld) -> None:
        w.fleet.charge(w.agvs["vehicle-2"], w.stations["CS"])
        w.fleet.charge(w.agvs["vehicle-1"], w.stations["CS"])

    w, rest = ready_world(
        slot,
        WaitOnly(),
        vehicles={"vehicle-2": "C"},
        then=charges,
        sides=[("P", 15.0, 5.0, "N3"), ("C", 25.0, 0.0, "WH_B_IN")],
        stations={"CS": ("C", 1)},
        levels={"vehicle-1": 50.0, "vehicle-2": 99.5},
    )
    assert w.agvs["vehicle-1"].state is AGVState.CHARGING_WAIT and len(w.fleet.queue(w.agvs["vehicle-1"])) == 1
    assert stepped(w.env)
    answers = [(time, answer) for time, answer, _ in rest.answers]
    assert answers == [(0.0, None), (0.5, None)] and w.env.now == 0.5 and rest.freed == []
    assert w.states("vehicle-2") == [(0.0, "IDLE", "CHARGING"), (0.5, "CHARGING", "IDLE")]


def test_a_kept_vehicle_is_asked_again_at_each_freed_place_and_at_no_other_time() -> None:
    """Round 2, N2 (the review's q5), under W68: ``vehicle-0`` must leave ``WH_B_IN`` and finds no node while
    ``vehicle-2`` charges on ``N2`` for 90.0, so the rest slot keeps it. Twenty ``PLACE_FREED`` ask it again twenty
    times, each answered None, with no timer (before, each found a retry pending and the slot was asked once per
    ``retry_after`` to the end of the charge); the slot is asked once more when the charge ends, and the run ends
    then."""
    rest = Spy(StayInPlace())

    def nudge(w: FleetWorld, c: Coordinator) -> None:
        def nudges() -> Any:
            yield w.env.timeout(10.05)
            for _ in range(20):
                yield w.env.timeout(0.37)
                c.raise_trigger(Trigger.PLACE_FREED, w.sink)

        w.env.process(nudges())

    w, _ = coordinated(
        Controller(charging=ThresholdThenFull(), rest=rest),
        vehicles={"vehicle-0": "WH_B_IN", "vehicle-1": "N1", "vehicle-2": "N2", "vehicle-3": "N3"},
        levels={"vehicle-2": 10.0},
        stations={"CS": ("N2", 1)},
        agv_type=builder_type(length=0.0),
        controller=reserving(),
        idle=["vehicle-0", "vehicle-2"],
        after=nudge,
    )
    assert stepped(w.env, 20000)
    (ended,) = w.of(ChargingEnded)
    assert float(ended.t) == 90.0
    asked = [round(time, 2) for time, _, _ in rest.answers]
    nudges = [round(10.05 + 0.37 * (index + 1), 2) for index in range(20)]
    assert asked == [0.0, 0.0, *nudges, 90.0]  # at 0.0 once per Charge applied, then at the nudges and the end
    assert all(answer is None for _, answer, _ in rest.answers) and rest.freed == []
    assert w.agvs["vehicle-0"].current_node == w.nodes["WH_B_IN"]


def test_nearest_parking_names_no_area_its_vehicle_may_not_rest_on() -> None:
    """Round 2, N3 (the review's q6): the parking area ``PC`` shares ``C`` with the station ``CS``, a service node under
    a controller of occupancy. ``NearestParking`` does not send the idle ``vehicle-0`` there (it would have to move off
    again, and before this fix it went back and forth until its battery was empty): it stays on ``N1``, and the run
    ends."""
    rest = Spy(NearestParking())
    w, _ = coordinated(
        Controller(rest=rest),
        agv_type=builder_type(length=1.0),
        sides=[("C", 10.0, 5.0, "N2"), ("F", 15.0, 5.0, "N3")],
        areas={"PC": ("C", 1)},
        stations={"CS": ("C", 1)},
        controller=reserving(),
        idle=["vehicle-0"],
    )
    assert stepped(w.env)
    assert applied(w) == [] and [answer for _, answer, _ in rest.answers] == [None]
    assert w.agvs["vehicle-0"].current_node == w.nodes["N1"] and w.env.now == 0.0


@pytest.mark.parametrize("slot", [StayInPlace, NearestParking])
@pytest.mark.parametrize("two", [True, False], ids=["two-areas", "one-area"])
def test_no_rest_target_is_a_parking_node_that_is_a_service_node(slot: type, two: bool) -> None:
    """Round 3, R1 (the review's r1 and q6): parking areas on the nodes of stations, service nodes under a controller of
    occupancy, and one idle vehicle on ``WH_B_IN``. The standard search of the rest slots leaves such nodes out, so the
    vehicle is sent once, to a node where it may rest, and stays (before: with two such areas it went from one to the
    other until its battery was empty; with one, it made a hop through it first)."""
    areas = {"PC": ("C", 1), "PF": ("F", 1)} if two else {"PC": ("C", 1)}
    stations = {"CS": ("C", 1), "FS": ("F", 1)} if two else {"CS": ("C", 1)}
    rest = Spy(slot())
    w, c = coordinated(
        Controller(rest=rest),
        vehicles={"vehicle-0": "WH_B_IN"},
        agv_type=builder_type(length=1.0),
        sides=[("C", 10.0, 5.0, "N2"), ("F", 15.0, 5.0, "N3"), ("G", 5.0, 5.0, "N1")],
        areas=areas,
        stations=stations,
        controller=reserving(),
        idle=["vehicle-0"],
    )
    assert stepped(w.env)
    agv = w.agvs["vehicle-0"]
    (send,) = applied(w, "rest")
    here = agv.current_node
    assert send[3] == ("vehicle-0", here.id)
    assert here not in w.fleet.service_nodes and all(area.node != here for area in w.areas.values())
    assert agv.state is AGVState.IDLE and not c.view.on_service_node(agv)


# --- charging ---------------------------------------------------------------------------------------------------------


def station_world(slots: Controller, **options: Any) -> tuple[FleetWorld, Coordinator]:
    """``vehicle-0`` on ``N1``, raised idle, and the station ``CS`` of one place on ``C``, a side node off ``N2``: 10 m
    from ``N1``."""
    world: dict[str, Any] = {"sides": [("C", 10.0, 5.0, "N2")], "stations": {"CS": ("C", 1)}, "idle": ["vehicle-0"]}
    world.update(options)
    return coordinated(slots, **world)


@pytest.mark.parametrize(("start", "charged"), [(30.0, True), (math.nextafter(30.0, math.inf), False)])
def test_threshold_then_full_charges_at_the_threshold_and_not_above(start: float, charged: bool) -> None:
    w, _ = station_world(Controller(charging=ThresholdThenFull(threshold=0.3)), levels={"vehicle-0": start})
    w.env.run()
    agv = w.agvs["vehicle-0"]
    if charged:
        assert applied(w) == [(0.0, "charging", "charge", ("vehicle-0", "CS"))]
        (ended,) = w.of(ChargingEnded)
        assert level(agv) == 100.0 and agv.current_node == w.nodes["C"]
        assert float(ended.t) > 0.0
    else:
        assert applied(w) == [] and level(agv) == start


def test_a_charged_vehicle_leaves_its_station_under_free_flow_and_then_serves_a_request() -> None:
    """Under free flow ``vehicle-0`` (20.0) charges at ``CS``; charged, it holds the place and could take no mission
    until it leaves the station's node, so the rest slot moves it off, and the request opened at 300.0 is served by it
    then."""
    w, c = station_world(
        Controller(charging=ThresholdThenFull(), dispatch=NearestIdle(), rest=StayInPlace()), levels={"vehicle-0": 20.0}
    )
    agv = w.agvs["vehicle-0"]
    w.at(300.0, lambda: c.request(source_pallets(w)[0], w.sink))
    w.env.run()
    (ended,) = w.of(ChargingEnded)
    end = float(ended.t)
    assert end < 300.0
    (left,) = [move for move in routed(w, "vehicle-0") if move[1] == "rest"]
    assert left[:3] == (end, "rest", "C") and w.nodes[left[3]] not in w.fleet.service_nodes
    assert [d[:3] for d in applied(w)] == [
        (0.0, "charging", "charge"),
        (end, "rest", "send"),
        (300.0, "dispatch", "assign"),
    ]
    assert len(w.of(MissionConcluded)) == 1 and c.requests == () and not c.view.charging(agv)


def test_a_queued_vehicle_gets_the_place_when_the_charged_one_leaves_under_free_flow() -> None:
    """A one-place station and two vehicles at 20.0 under free flow: ``vehicle-1`` is queued behind ``vehicle-0``; when
    ``vehicle-0`` has charged the rest slot moves it off and its departure gives the place to ``vehicle-1``."""
    w, _ = station_world(
        Controller(charging=ThresholdThenFull(), rest=StayInPlace()),
        vehicles={"vehicle-0": "C", "vehicle-1": "N1"},
        levels={"vehicle-0": 20.0, "vehicle-1": 20.0},
        idle=["vehicle-0", "vehicle-1"],
    )
    w.env.run()
    first, second = w.of(ChargingEnded)
    assert (first.agv, second.agv) == ("vehicle-0", "vehicle-1")
    assert [move[:3] for move in routed(w, "vehicle-0")] == [(float(first.t), "rest", "C")]
    assert [move[:3] for move in routed(w, "vehicle-1")] == [
        (float(first.t), "charging", "N1"),
        (float(second.t), "rest", "C"),
    ]
    assert all(level(agv) > 90.0 for agv in w.agvs.values())


def test_threshold_then_full_charges_to_its_until() -> None:
    w, _ = station_world(Controller(charging=ThresholdThenFull(until=0.8)), levels={"vehicle-0": 20.0})
    w.env.run()
    assert level(w.agvs["vehicle-0"]) == 80.0


def fastest_world(start: float) -> tuple[Environment, Fleet, Coordinator, FullReplay]:
    """``vehicle-0`` on ``N1`` between the station ``FAR`` 30 m away at full speed and the station ``NEAR`` 10 m away
    on an arc limited to 0.2 m/s, under ``FastestRouter``: ``FAR`` costs less time, ``NEAR`` less energy. The type
    keeps its speed whatever its level, so that the costs do not depend on it."""
    env = Environment(debug=True)
    n1, far, near = Node("N1", 0.0, 0.0), Node("FAR", 30.0, 0.0), Node("NEAR", 0.0, 10.0)
    arcs = [Arc(n1, far, bidirectional=True), Arc(n1, near, bidirectional=True, speed_limit=0.2)]
    env.layout.set_network(Explicit(LayoutGraph([n1, far, near], arcs)))
    ref = env.layout.node
    profile = TrapezoidalProfile(2.0, 1.0, 1.0, battery_degradation_fn=lambda level: 1.0)
    agv = AGV(env=env, agv_type=builder_type(speed_profile=profile), agv_id="vehicle-0", initial_node=ref("N1"))
    assert agv.battery is not None
    agv.battery.level = start
    replay = FullReplay(env, from_snapshot=True)
    stations = [ChargingStation(env=env, name=f"CS-{name}", node=ref(name), n_slots=1) for name in ("FAR", "NEAR")]
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv], charging_stations=stations, router=FastestRouter())
    c = Coordinator(env=env, fleets=[fleet], controller=Controller(charging=ThresholdThenFull()))
    c.raise_trigger(Trigger.VEHICLE_IDLE, agv)
    env.activate()
    return env, fleet, c, replay


@pytest.mark.parametrize(("start", "station"), [(20.0, "CS-NEAR"), (5.0, "CS-FAR")])
def test_threshold_then_full_prefers_a_station_the_level_reaches(start: float, station: str) -> None:
    """With 20 the level covers ``NEAR`` (10) and not ``FAR`` (30): ``NEAR``, though ``FAR`` costs less. With 5 it
    covers neither: the station of least cost, ``FAR``."""
    env, fleet, c, replay = fastest_world(start)
    view, agv = c.view, fleet.vehicles[0]
    far, near = fleet.charging_stations
    here = view.node(agv)
    assert view.route_cost(agv, here, far.node) < view.route_cost(agv, here, near.node)
    assert (view.energy(agv, here, far.node), view.energy(agv, here, near.node)) == (30.0, 10.0)
    env.run(until=0.5)  # the decision only: with 5 the vehicle could not get there
    (decision,) = [e for e in replay.of(DecisionApplied)]
    assert (decision.decision, tuple(decision.subjects)) == ("charge", ("vehicle-0", station))


def test_threshold_then_full_answers_nothing_when_no_station_has_a_route() -> None:
    w, _ = station_world(Controller(charging=ThresholdThenFull()), levels={"vehicle-0": 10.0})
    w.fleet.router = Unreachable(w.nodes["C"])
    w.env.run()
    assert applied(w) == [] and w.agvs["vehicle-0"].state is AGVState.IDLE


def test_threshold_then_full_to_a_full_station_queues_the_vehicle() -> None:
    """``vehicle-0`` charges on ``C``; ``vehicle-1`` is then queued at the full station and waits in ``CHARGING_WAIT``
    where it stands."""
    w, c = station_world(
        Controller(charging=ThresholdThenFull()),
        vehicles={"vehicle-0": "C", "vehicle-1": "N1"},
        levels={"vehicle-0": 20.0, "vehicle-1": 20.0},
        idle=["vehicle-0", "vehicle-1"],
    )
    w.env.run(until=1.0)
    station, v1 = w.stations["CS"], w.agvs["vehicle-1"]
    assert applied(w) == [
        (0.0, "charging", "charge", ("vehicle-0", "CS")),
        (0.0, "charging", "charge", ("vehicle-1", "CS")),
    ]
    assert station.queue == (v1,) and v1.state is AGVState.CHARGING_WAIT and v1.current_node == w.nodes["N1"]
    assert w.agvs["vehicle-0"].state is AGVState.CHARGING


def test_a_queued_vehicle_is_moved_off_a_service_node() -> None:
    """``vehicle-1`` is queued at the full station while it stands on ``WH_B_IN``: ``StayInPlace`` moves it off the
    sink's node in ``CHARGING_WAIT``. When ``vehicle-0`` has charged, it is idle on the station's node, a service node
    it no longer uses (W56): the rest slot moves it off, and its departure gives the place to ``vehicle-1``."""
    w, c = station_world(
        Controller(charging=ThresholdThenFull(), rest=StayInPlace()),
        vehicles={"vehicle-0": "C", "vehicle-1": "WH_B_IN"},
        levels={"vehicle-0": 20.0, "vehicle-1": 20.0},
        idle=["vehicle-0", "vehicle-1"],
        agv_type=builder_type(length=0.0),
        controller=reserving(),
    )
    v1 = w.agvs["vehicle-1"]
    seen: list[Any] = []
    w.at(1.0, lambda: seen.append((v1.state, w.stations["CS"].queue, c.view.moving_vehicles())))
    w.env.run()
    assert seen == [(AGVState.UNLOADED_TRAVEL, (v1,), (v1,))]  # on its rest move, its request still queued
    assert [state[1:] for state in w.states("vehicle-1")[:3]] == [
        ("IDLE", "CHARGING_WAIT"),
        ("CHARGING_WAIT", "UNLOADED_TRAVEL"),
        ("UNLOADED_TRAVEL", "CHARGING_WAIT"),
    ]
    moves = routed(w, "vehicle-1")
    assert moves[0][:3] == (0.0, "rest", "WH_B_IN")
    rested = moves[0][3]
    assert w.nodes[rested] not in w.fleet.service_nodes
    (first_end, second_end) = w.of(ChargingEnded)
    assert (first_end.agv, second_end.agv) == ("vehicle-0", "vehicle-1")
    left = [move for move in routed(w, "vehicle-0") if move[1] == "rest"]
    assert left[0][:3] == (float(first_end.t), "rest", "C")
    assert moves[1][1:3] == ("charging", rested)
    assert moves[2][1:3] == ("rest", "C")  # charged in its turn, it leaves the station too


def test_a_queued_vehicle_makes_way() -> None:
    """``vehicle-1`` is queued at the station, occupied by ``vehicle-0``, while it stands on ``N1``, in the way of
    ``vehicle-2``'s travel to ``WH_A_OUT``: ``StandardTrafficPolicy`` asks it to make way, and the coordinator moves
    it to ``SIDE`` in its queue. The side nodes ``R1`` and ``R2`` give the rest slot room for the vehicles that leave
    the sink and the station; when ``vehicle-0`` leaves, ``vehicle-1`` gets the place and charges."""

    def assign(w: FleetWorld, c: Coordinator) -> None:
        w.fleet.assign(source_pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-2"])

    w, c = coordinated(
        Controller(charging=ThresholdThenFull(threshold=0.5), rest=StayInPlace()),
        vehicles={"vehicle-0": "C", "vehicle-1": "N1", "vehicle-2": "N2"},
        levels={"vehicle-0": 50.0, "vehicle-1": 50.0},
        sides=[("C", 15.0, 5.0, "N3"), ("SIDE", 5.0, 5.0, "N1"), ("R1", 10.0, -5.0, "N2"), ("R2", 15.0, -5.0, "N3")],
        stations={"CS": ("C", 1)},
        idle=["vehicle-0", "vehicle-1"],
        agv_type=builder_type(length=0.0),
        controller=reserving(StandardTrafficPolicy()),
        after=assign,
    )
    w.env.run()
    (waited,) = w.of(TrafficWaitStarted)
    assert (waited.agv, float(waited.t)) == ("vehicle-2", 0.0)
    assert routed(w, "vehicle-1")[0] == (0.0, "make_way", "N1", "SIDE")
    assert w.states("vehicle-1")[:3] == [
        (0.0, "IDLE", "CHARGING_WAIT"),
        (0.0, "CHARGING_WAIT", "UNLOADED_TRAVEL"),
        (w.states("vehicle-1")[2][0], "UNLOADED_TRAVEL", "CHARGING_WAIT"),  # queued still, on SIDE
    ]
    assert [e.agv for e in w.of(MissionConcluded)] == ["vehicle-2"]
    first, second = w.of(ChargingEnded)
    assert (first.agv, second.agv) == ("vehicle-0", "vehicle-1")
    assert routed(w, "vehicle-1")[1] == (float(first.t), "charging", "SIDE", "C")


@pytest.mark.parametrize(("made_way", "retry_after"), [(False, 10.0), (True, 10.0), (True, 2.5)])
def test_a_charge_travel_that_gives_up_keeps_its_place_and_goes_on_after_the_delay_or_a_move(
    made_way: bool, retry_after: float
) -> None:
    """D2 of the investigation of the deadlock share: ``vehicle-0`` is sent to charge at ``CS`` on ``C`` from ``N1``;
    its first claim is blocked by ``vehicle-1``, idle on ``N2``, and the policy gives the wait up with a delay of
    `retry_after`. Before the fix the hook refused (a charge's travel never gave up). Now the travel gives up:
    ``vehicle-0`` stands in ``CHARGING_WAIT`` on ``N1`` with its place reserved (``view.delayed``). ``vehicle-1`` leaves
    at 1.0. Without a move ``vehicle-0`` goes on at 10.0, when the delay ends. Made way to ``SIDE`` at 2.0, as a
    vehicle queued at a full station may be, it goes on from ``SIDE`` at the end of that move, whether the delay ends
    after the move (10.0: its end then starts nothing more) or during it (2.5). Either way it charges once, on the place
    reserved at 0.0."""
    w, c = coordinated(
        Controller(charging=ThresholdThenFull(threshold=0.5)),
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        levels={"vehicle-0": 50.0},
        sides=[("C", 15.0, 5.0, "N3"), ("SIDE", 5.0, 5.0, "N1"), ("R1", 10.0, -5.0, "N2")],
        stations={"CS": ("C", 1)},
        idle=["vehicle-0"],
        agv_type=builder_type(length=0.0),
        controller=reserving(GiveUpOnce(retry_after=retry_after)),
    )
    agv, station = w.agvs["vehicle-0"], w.stations["CS"]
    seen: list[tuple[float, AGVState, tuple[AGV, ...], bool]] = []

    def look() -> None:
        seen.append((w.env.now, agv.state, station.reserved, c.view.delayed(agv)))

    w.at(0.5, look)
    w.at(1.0, lambda: w.fleet.send(w.agvs["vehicle-1"], w.nodes["R1"], "rest"))
    if made_way:
        w.at(2.0, lambda: c.make_way(agv, w.nodes["SIDE"]))
    w.env.run()
    assert seen == [(0.5, AGVState.CHARGING_WAIT, (agv,), True)] and not c.view.delayed(agv)
    routes = routed(w, "vehicle-0")
    if made_way:
        _, _, (resumed, reason, origin, _) = routes
        assert routes[:2] == [(0.0, "charging", "N1", "C"), (2.0, "make_way", "N1", "SIDE")]
        assert (resumed, reason, origin) == (8.5, "charging", "SIDE")  # at the end of the move, in both cases
    else:
        assert routes == [(0.0, "charging", "N1", "C"), (10.0, "charging", "N1", "C")]
    assert w.states("vehicle-0")[:2] == [(0.0, "IDLE", "UNLOADED_TRAVEL"), (0.0, "UNLOADED_TRAVEL", "CHARGING_WAIT")]
    assert len(w.of(ChargingStarted)) == len(w.of(ChargingEnded)) == 1 and agv.current_node != w.nodes["N1"]
    assert [e.agv for e in w.of(ChargingReserved)] == ["vehicle-0"] and not w.of(ChargingRequested)


def test_the_rest_slot_leaves_a_vehicle_in_a_charge_retry_delay_on_a_service_node() -> None:
    """D2: the scene above without a move, with ``N1`` a buffer's node and ``StayInPlace`` as the rest slot.
    ``vehicle-0`` gives its charge travel up on ``N1`` at 0.0 and stands out the delay of 10 there in
    ``CHARGING_WAIT``: the rest slot, which moves a vehicle queued at a full station off a service node (W62), leaves a
    vehicle in a retry delay where it is (``view.delayed``), since it goes on by itself. Its first rest move is the one
    off the station once charged."""
    w, _ = coordinated(
        Controller(charging=ThresholdThenFull(threshold=0.5), rest=StayInPlace()),
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        levels={"vehicle-0": 50.0},
        sides=[("C", 15.0, 5.0, "N3"), ("R1", 10.0, -5.0, "N2"), ("R2", 20.0, 5.0, "C")],
        stations={"CS": ("C", 1)},
        holders=lambda env, ref: {"B1": Buffer(env=env, name="B1", node=ref("N1"), capacity=1, sink=True)},
        idle=["vehicle-0"],
        agv_type=builder_type(length=0.0),
        controller=reserving(GiveUpOnce(retry_after=10.0)),
    )
    w.at(1.0, lambda: w.fleet.send(w.agvs["vehicle-1"], w.nodes["R1"], "rest"))
    w.env.run()
    routes = routed(w, "vehicle-0")
    assert routes[:2] == [(0.0, "charging", "N1", "C"), (10.0, "charging", "N1", "C")]
    (ended,) = w.of(ChargingEnded)
    assert [r[:2] for r in routes[2:]] == [(float(ended.t), "rest")]


class Recorded(ThresholdThenFull):
    """``ThresholdThenFull`` that records each question: ``(now, answer)``."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[tuple[float, Any]] = []

    def decide(self, view: Any) -> Any:
        answer = super().decide(view)
        self.asked.append((view.now, answer))
        return answer


class GiveUpThenClear(GiveUpOnce):
    """``GiveUpOnce``, and at the give-up the idle blocker is raised ``VEHICLE_IDLE`` (so that a round, and the charging
    slot, run at that instant) and sent to ``SIDE`` 1.0 later, out of the way during the retry delay."""

    def __init__(self, w: Any) -> None:
        super().__init__()
        self.w = w

    def on_blocked(self, wait: Any, view: Any) -> tuple[Any, ...]:
        first = not self.given
        reactions = super().on_blocked(wait, view)
        if first and self.given:
            w = self.w
            blocker = w.agvs["vehicle-1"]
            Coordinator.of(w.env).raise_trigger(Trigger.VEHICLE_IDLE, blocker)  # type: ignore[union-attr]
            w.env.timeout(1.0).callbacks.append(lambda _: w.fleet.send(blocker, w.nodes["SIDE"], "rest"))
        return reactions


def test_a_charge_after_a_give_up_keeps_the_mission_confirmed() -> None:
    """Review Focus 4. ``vehicle-0`` (22.0, above the threshold 0.2 when its mission starts) leaves ``N3`` for the
    pallet and gives up its unloaded travel on ``N2``, behind the idle ``vehicle-1`` on ``N1``, with 17.0 left (5 m
    travelled). The charging slot asked at that instant answers nothing: the mission is back at the head of the queue
    and the vehicle stands out the retry delay, neither idle nor ready. When the delay ends the vehicle is ready and the
    charging slot is asked before the mission restarts: it charges at ``CS``, the mission stays confirmed, and it starts
    when the charge has ended."""
    charging = Recorded()
    policy: list[GiveUpThenClear] = []

    def controller(env: Environment, graph: Any) -> ReservationController:
        return ReservationController(env=env, graph=graph, policy=policy[0])

    def assign(w: FleetWorld, c: Coordinator) -> None:
        w.fleet.assign(source_pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])

    def make_policy(w: FleetWorld, c: Coordinator) -> None:
        policy[0].w = w

    policy.append(GiveUpThenClear(None))
    w, c = coordinated(
        Controller(charging=charging),
        vehicles={"vehicle-0": "N3", "vehicle-1": "N1"},
        levels={"vehicle-0": 22.0},
        sides=[("C", 15.0, 5.0, "N3"), ("SIDE", 5.0, 5.0, "N1")],
        stations={"CS": ("C", 1)},
        agv_type=builder_type(length=0.0),
        controller=controller,
        before=make_policy,
        after=assign,
    )
    agv = w.agvs["vehicle-0"]
    (mission,) = w.fleet.queue(agv)
    states: list[Any] = []
    w.env.bus.subscribe(
        lambda event: (
            states.append((mission.state, w.fleet.queue(agv), level(agv))) if event.slot == "charging" else None
        ),
        (DecisionApplied,),
    )
    w.env.run()
    (returned,) = [e for e in w.of(MissionStateChanged) if e.reason == "gave_up"]
    gave_up = float(returned.t)
    assert (gave_up, None) in charging.asked  # asked at the give-up: nothing
    assert applied(w, "charging") == [(gave_up + 2.5, "charging", "charge", ("vehicle-0", "CS"))]
    assert states == [(MissionState.CONFIRMED, (mission,), 17.0)]
    (ended,) = w.of(ChargingEnded)
    assert [float(e.t) for e in w.of(MissionStarted)] == [0.0, float(ended.t)]
    assert mission.state is MissionState.CONCLUDED and mission.give_ups == 1


def mission_world(slots: Controller, start: float, **options: Any) -> tuple[FleetWorld, Coordinator]:
    """``vehicle-0`` on ``N1`` at the level `start`, a request of the pallet on ``WH-A/0`` to ``WH-B`` opened before
    activation and served by ``NearestIdle``, and the station ``CS`` on ``C``, a node beyond ``WH_B_IN`` (5 m from
    it). The mission's energy is 5 m to the pallet and 20 m to the sink, 25.0, and 5.0 more from the sink to ``CS``."""
    world: dict[str, Any] = {
        "levels": {"vehicle-0": start},
        "sides": [("C", 25.0, 0.0, "WH_B_IN")],
        "stations": {"CS": ("C", 1)},
        "before": lambda w, c: c.request(source_pallets(w)[0], w.sink),
    }
    world.update(options)
    return coordinated(slots, **world)


@pytest.mark.parametrize(("start", "charged"), [(54.0, True), (55.0, False)])
def test_energy_aware_charges_before_a_mission_it_cannot_cover(start: float, charged: bool) -> None:
    """``reserve=0.25``: the ready vehicle's mission needs 25.0, the way on to the station 5.0 and the reserve 25.0;
    below 55.0 it charges first, its mission confirmed, and the mission starts when the charge has ended; at 55.0 the
    mission starts at once."""
    w, c = mission_world(Controller(charging=EnergyAware(reserve=0.25), dispatch=NearestIdle()), start)
    agv = w.agvs["vehicle-0"]
    view, request = c.view, c.requests[0]
    pallet = request.pallet
    origin, sink = pallet.holder, w.sink.positions[0]
    parts = (
        view.energy(agv, w.nodes["N1"], origin),  # type: ignore[arg-type]
        view.energy(agv, origin, sink, load_weight=pallet.sku.weight, loaded=True),  # type: ignore[arg-type]
        view.energy(agv, sink, w.nodes["C"]),
    )
    assert parts == (5.0, 20.0, 5.0)
    w.env.run()
    (started,) = w.of(MissionStarted)
    decisions = [d for d in applied(w) if d[0] <= float(started.t)]
    if charged:
        assert [d[2] for d in decisions] == ["assign", "charge"]
        ended = w.of(ChargingEnded)
        assert float(started.t) == float(ended[0].t) > 0.0
    else:
        assert [d[2] for d in decisions] == ["assign"] and float(started.t) == 0.0
    assert len(w.of(MissionConcluded)) == 1


@pytest.mark.parametrize(("start", "charged"), [(10.0, True), (10.5, False)])
def test_energy_aware_charges_an_idle_vehicle_with_just_the_way_left(start: float, charged: bool) -> None:
    """``reserve=0.0``: an idle vehicle charges when its level is at most the energy to the nearest station, 10.0 from
    ``N1`` to ``CS``; the decision only, since that travel ends at an empty battery."""
    w, c = station_world(
        Controller(charging=EnergyAware()),
        levels={"vehicle-0": start},
        sides=[("C", 10.0, 5.0, "N2"), ("D", 15.0, 5.0, "N3")],
        stations={"CS": ("C", 1), "DS": ("D", 1)},
    )
    agv = w.agvs["vehicle-0"]
    assert (c.view.energy(agv, w.nodes["N1"], w.nodes["C"]), c.view.energy(agv, w.nodes["N1"], w.nodes["D"])) == (
        10.0,
        15.0,
    )
    w.env.run(until=0.5)
    assert applied(w) == ([(0.0, "charging", "charge", ("vehicle-0", "CS"))] if charged else [])


def test_energy_aware_answers_nothing_when_no_station_has_a_route() -> None:
    w, _ = station_world(Controller(charging=EnergyAware()), levels={"vehicle-0": 10.0})
    w.fleet.router = Unreachable(w.nodes["C"])
    w.env.run()
    assert applied(w) == [] and w.agvs["vehicle-0"].state is AGVState.IDLE


def test_energy_aware_reserve_covers_the_rest_move_after_a_mission() -> None:
    """The rest move that ``StayInPlace`` makes from ``WH_B_IN`` under ``ReservationController`` adds to the way to
    ``CS`` the energy of the move plus the way from its node to ``CS``, less the way from ``WH_B_IN`` (5.0): computed
    here from the move the slot makes.

    With ``reserve=0.0`` and 36.0 at the start the mission leaves 11.0, the way to the station plus 6.0, less than the
    move adds: neither rule charges and the rest slot moves the vehicle. This documents the limit of the default
    reserve, not a behaviour wanted, and is asserted only up to the send and the start of the move.

    With a reserve that covers the move, the level at the start is the mission's 25.0 plus 5.0 plus the reserve: the
    ready rule does not charge (the level is not below that sum) and the idle rule does at the end of the mission (what
    is left, 5.0 plus the reserve, is at most 5.0 plus the reserve): the charge is answered in the round that ends the
    mission, the rest slot does not move the vehicle, and it reaches the station. Across a mission the two rules compare
    the same sums, so with that reserve and a level below the boundary the vehicle would charge before the mission."""
    options = {"agv_type": builder_type(length=0.0), "controller": reserving()}
    slots = Controller(charging=EnergyAware(), dispatch=NearestIdle(), rest=StayInPlace())
    w, c = mission_world(slots, 36.0, **options)
    agv = w.agvs["vehicle-0"]
    moved = w.env.event()
    w.env.bus.subscribe(lambda e: moved.succeed() if e.reason == "rest" and not moved.triggered else None, (AgvRouted,))
    w.env.run(until=moved)
    (concluded,) = w.of(MissionConcluded)
    end = float(concluded.t)
    assert level(agv) == 36.0 - 25.0 and applied(w, "charging") == []
    (send,) = applied(w, "rest")
    target = w.nodes[send[3][1]]
    assert send[:3] == (end, "rest", "send") and target not in w.fleet.service_nodes
    assert routed(w, "vehicle-0")[-1] == (end, "rest", "WH_B_IN", target.id)
    view, here, station = c.view, w.nodes["WH_B_IN"], w.nodes["C"]
    extra = math.fsum(
        (view.energy(agv, here, target), view.energy(agv, target, station), -view.energy(agv, here, station))
    )
    assert level(agv) - view.energy(agv, here, station) < extra

    reserve = extra / 100.0
    assert reserve * 100.0 == extra
    start = math.fsum((25.0, 5.0, extra))
    slots = Controller(charging=EnergyAware(reserve=reserve), dispatch=NearestIdle(), rest=StayInPlace())
    w, c = mission_world(slots, start, **options)
    agv = w.agvs["vehicle-0"]
    w.env.run()
    (concluded,) = w.of(MissionConcluded)
    end = float(concluded.t)
    assert applied(w, "charging") == [(end, "charging", "charge", ("vehicle-0", "CS"))]
    assert [send for send in applied(w, "rest") if send[0] <= end] == []  # later, charged, it leaves the station
    (started,) = w.of(ChargingStarted)
    assert started.agv == "vehicle-0" and (end, "charging", "WH_B_IN", "C") in routed(w, "vehicle-0")
    assert len(w.of(ChargingEnded)) == 1


def test_stock_charging_slots_answer_only_legal_charges() -> None:
    """Review Focus 7 and W54: no ``Charge`` the fleet would refuse is answered, and no run fails, for a full battery
    under ``ThresholdThenFull(threshold=1.0)``; for a vehicle queued at a full station and raised idle again when its
    rest move ends; for ``EnergyAware(until=0.3)`` before a mission that needs more than 30.0 with its reserve."""
    w, _ = station_world(Controller(charging=ThresholdThenFull(threshold=1.0)))
    w.env.run()
    assert applied(w) == [] and level(w.agvs["vehicle-0"]) == 100.0

    w, _ = station_world(
        Controller(charging=ThresholdThenFull(threshold=1.0), rest=StayInPlace()),
        vehicles={"vehicle-0": "C", "vehicle-1": "WH_B_IN"},
        levels={"vehicle-0": 10.0, "vehicle-1": 50.0},
        idle=["vehicle-0", "vehicle-1"],
        agv_type=builder_type(length=0.0),
        controller=reserving(),
    )
    v1 = w.agvs["vehicle-1"]
    queued: list[float] = []
    w.env.bus.subscribe(
        lambda e: queued.append(float(e.t)) if e.agv == "vehicle-1" and e.state == "CHARGING_WAIT" else None,
        (AgvStateChanged,),
    )
    w.env.run(until=50.0)  # vehicle-0 charges from 10.0 to 100.0 meanwhile
    assert len(queued) == 2 and queued[1] > 0.0  # queued at 0, then again (and raised idle) where its move ended
    assert [d[1:] for d in applied(w)] == [
        ("charging", "charge", ("vehicle-0", "CS")),
        ("charging", "charge", ("vehicle-1", "CS")),
        ("rest", "send", ("vehicle-1", routed(w, "vehicle-1")[0][3])),
    ]
    assert v1.state is AGVState.CHARGING_WAIT and w.agvs["vehicle-0"].state is AGVState.CHARGING

    w, _ = mission_world(Controller(charging=EnergyAware(reserve=0.5, until=0.3), dispatch=NearestIdle()), 60.0)
    w.env.run()
    assert [d[2] for d in applied(w)] == ["assign"]
    assert len(w.of(MissionConcluded)) == 1 and level(w.agvs["vehicle-0"]) == 35.0


# --- the gate of part B -----------------------------------------------------------------------------------------------

SKU_B = SKU("B", 2.0, 0.2)


def test_three_transfers_keep_the_018_times() -> None:
    """The builder's line and components built by hand on the new layer: two vehicles on ``N1``, the source ``WH-A``
    of ``A`` and ``B`` (capacity 100) and the sink ``WH-B`` (capacity 2), pick, put, load and unload 1.0, the
    station ``CS-CENTER`` on ``N2`` and the parking area ``PA-N1``, battery 100 and the trapezoidal profile at 2 m/s and
    1 m/s². Three requests of ``A`` at time 0: two are served at once, the third when the sink frees a position, by
    ``vehicle-0`` (the tie at ``WH_B_IN`` broken by id). The missions conclude at the delivery times of 0.18.0. No
    level reaches 0, so neither a depletion nor a stall bears on the run."""
    env = Environment(debug=True)
    nodes = {name: Node(name, 5.0 * i, 0.0) for i, name in enumerate(LINE)}
    arcs = [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in zip(LINE, LINE[1:], strict=False)]
    env.layout.set_network(Explicit(LayoutGraph(nodes.values(), arcs)))
    ref = env.layout.node
    kind = builder_type()
    agvs = [AGV(env=env, agv_type=kind, agv_id=f"vehicle-{i}", initial_node=ref("N1")) for i in range(2)]
    replay = FullReplay(env, from_snapshot=True)
    invariants = PalletInvariants(env)
    source = Buffer(env=env, name="WH-A", node=ref("WH_A_OUT"), capacity=100, source=[SKU_A, SKU_B], pick_time=1.0)
    sink = Buffer(env=env, name="WH-B", node=ref("WH_B_IN"), capacity=2, sink=True, put_time=1.0)
    station = ChargingStation(env=env, name="CS-CENTER", node=ref("N2"), n_slots=2)
    area = ParkingArea(env=env, name="PA-N1", node=ref("N1"), capacity=2)
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=agvs, parking_areas=[area], charging_stations=[station])
    slots = Controller(charging=ThresholdThenFull(), dispatch=NearestIdle(), rest=StayInPlace())
    c = Coordinator(env=env, fleets=[fleet], controller=slots)
    requests = [c.request(pallet, sink) for pallet in source.pallets(SKU_A)[:3]]
    env.run()
    missions = [request.mission for request in requests]
    assert all(mission is not None for mission in missions)
    concluded = [(mission.concluded_at, mission.agv.id) for mission in missions]  # type: ignore[union-attr]
    assert concluded == [
        (20.976315789473684, "vehicle-0"),
        (20.976315789473684, "vehicle-1"),
        (59.7914673046252, "vehicle-0"),
    ]
    assert [level(agv) for agv in agvs] == [35.0, 75.0]
    assert [e.decision for e in replay.of(DecisionApplied)] == ["assign"] * 3
    assert c.requests == () and invariants.checked > 0


def test_a_trace_of_a_run_of_the_new_layer_checks_and_verifies(tmp_path: Path) -> None:
    """Review M7: a run with buffers, initial and tagged pallets, requests, missions, charging and parking, recorded at
    level ``full``, reads back: ``check`` passes and ``verify`` holds."""
    out = tmp_path / "run.simtrace"
    with Environment(seed=7) as env:
        env.enable_digest()
        nodes = {name: Node(name, 5.0 * i, 0.0) for i, name in enumerate(LINE)}
        arcs = [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in zip(LINE, LINE[1:], strict=False)]
        for name, x, y, at in (("S1", 5.0, 5.0, "N1"), ("S2", 10.0, 5.0, "N2")):
            nodes[name] = Node(name, x, y)
            arcs.append(Arc(nodes[name], nodes[at], bidirectional=True))
        env.layout.set_network(Explicit(LayoutGraph(nodes.values(), arcs)))
        ref = env.layout.node
        TraceRecorder(env, out)
        kind = builder_type()
        agvs = [AGV(env=env, agv_type=kind, agv_id=f"vehicle-{i}", initial_node=ref("N1")) for i in range(2)]
        assert agvs[0].battery is not None
        agvs[0].battery.level = 60.0
        source = Buffer(env=env, name="WH-A", node=ref("WH_A_OUT"), capacity=3, source=[SKU_A], pick_time=1.0)
        sink = Buffer(env=env, name="WH-B", node=ref("WH_B_IN"), capacity=2, sink=True, put_time=1.0)
        store = Buffer(env=env, name="WH-C", node=ref("N3"), capacity=2, initial={SKU_A: 1})
        create_pallet(store.positions[1], SKU_A, tags={"batch": 3, "order": "o-1"})
        station = ChargingStation(env=env, name="CS", node=ref("S2"), n_slots=1)
        area = ParkingArea(env=env, name="PA", node=ref("S1"), capacity=2)
        fleet = Fleet(
            env=env, graph=env.layout.graph(), vehicles=agvs, parking_areas=[area], charging_stations=[station]
        )
        slots = Controller(charging=ThresholdThenFull(0.6), dispatch=NearestIdle(), rest=NearestParking())
        c = Coordinator(env=env, fleets=[fleet], controller=slots)
        for pallet in source.pallets(SKU_A)[:2]:
            c.request(pallet, sink)
        first = store.positions[0].pallet
        assert first is not None
        c.request(first, sink)
        env.run(until=400)
    trace = Trace.open(out)
    trace.check()
    assert trace.verify()
    counts: dict[str, int] = {}
    for event in trace.events():
        counts[event.type] = counts.get(event.type, 0) + 1
    assert (counts["mission.concluded"], counts["request.closed"], counts["charging.ended"]) == (3, 3, 3)
    assert counts["parking.entered"] > 0 and counts["pallet.created"] == 2


def test_a_vehicle_that_made_way_onto_a_service_node_is_not_sent_back_to_rest_where_it_made_way_from() -> None:
    """A livelock of rest and make-way moves (found in random world 100280, ``ReservationController``, shortest): on
    the line ``S1, X, P, Q, Y, S2`` only ``P`` and ``Q`` are not service nodes, and ``S1`` and ``S2`` hold two vehicles.
    ``b``, idle on ``S1``, must move and goes to rest on ``Q``, past ``a`` resting on ``P``; ``a`` makes way to ``S2``,
    the only node with room. Before the fix ``a``, idle on a service node, was sent back to rest on ``P`` past ``b``,
    which made way to ``S1`` and was sent back to ``Q``, without end (84 routes by 1000). Now the
    node ``a`` made way from stays out of its rest targets while its chain of make-way moves lasts, which it does while
    ``a`` stands on a service node: ``a`` has no target and stays on ``S2`` (ruling 23), and the run returns."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    PalletInvariants(env)
    nodes = {name: Node(name, 10.0 * index, 0.0) for index, name in enumerate(("S1", "X", "P", "Q", "Y", "S2"))}
    names = list(nodes)
    graph = LayoutGraph(list(nodes.values()), [Arc(nodes[a], nodes[b]) for a, b in zip(names, names[1:])])
    env.layout.set_network(Explicit(graph, capacities={"S1": 2, "S2": 2}))
    ref = env.layout.node
    controller = ReservationController(env=env, graph=env.layout.graph(), hold_back_dead_ends=False)
    for name in ("S1", "X", "Y", "S2"):
        Buffer(env=env, name=f"B-{name}", node=ref(name), capacity=1, sink=True)
    kind = builder_type(length=1.0, battery_capacity=None)
    agvs = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(at)) for name, at in (("a", "P"), ("b", "S1"))
    }
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=list(agvs.values()), traffic_controller=controller)
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(rest=StayInPlace()))
    env.activate()
    coordinator.raise_trigger(Trigger.VEHICLE_IDLE, agvs["b"])
    env.run(until=1000.0)
    routes = [(round(float(e.t), 2), e.agv, e.reason, e.destination) for e in replay.of(AgvRouted)]
    assert routes == [(0.0, "b", "rest", "Q"), (7.0, "a", "make_way", "S2")]
    assert [agvs[name].current_node.id for name in ("a", "b")] == ["S2", "Q"]
    last = replay.events[-1]  # ``a`` idle on ``S2`` at 24.0: nothing follows, the run returned long before 1000
    assert isinstance(last, AgvStateChanged) and (last.agv, last.state, float(last.t)) == ("a", "IDLE", 24.0)


def test_nearest_parking_does_not_send_a_vehicle_back_to_park_where_it_made_way_from() -> None:
    """The same livelock with ``NearestParking`` (random world 9933007, ``ReservationController``, congestion): a
    vehicle that made way from a parking area onto a service node was sent back to park in that area, where the vehicle
    it made way for asked it to make way again. ``a``, parked in ``A0`` on ``N0``, makes way to ``S``, a service node;
    there it must move, and ``A0``, the nearest area, is left out while its chain lasts: it goes to ``A1``."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    PalletInvariants(env)
    nodes = {name: Node(name, x, 0.0) for name, x in (("N0", 0.0), ("S", 10.0), ("M", 20.0), ("N1", 40.0))}
    names = list(nodes)
    graph = LayoutGraph(list(nodes.values()), [Arc(nodes[a], nodes[b]) for a, b in zip(names, names[1:])])
    env.layout.set_network(Explicit(graph))
    ref = env.layout.node
    controller = ReservationController(env=env, graph=env.layout.graph())
    Buffer(env=env, name="B-S", node=ref("S"), capacity=1, sink=True)
    areas = [ParkingArea(env=env, name=name, node=ref(at), capacity=1) for name, at in (("A0", "N0"), ("A1", "N1"))]
    agv = AGV(env=env, agv_type=builder_type(length=1.0, battery_capacity=None), agv_id="a", initial_node=ref("N0"))
    areas[0].arrive(agv)
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv], parking_areas=areas, traffic_controller=controller)
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(rest=NearestParking()))
    env.activate()
    assert coordinator.make_way(agv, nodes_of(env)["S"])
    env.run()
    routes = [(e.reason, e.destination) for e in replay.of(AgvRouted)]
    assert routes == [("make_way", "S"), ("rest", "N1")]
    assert areas[1].parked == (agv,) and coordinator.view.made_way_from(agv) == frozenset()


def test_nearest_parking_does_not_park_again_a_vehicle_that_has_just_made_way() -> None:
    """The livelock of random world 9930742 (D1 of the investigation of the deadlock share) in three arms ``A``, ``B``,
    ``C`` of two blocks around ``P``, which holds the area ``PA`` of two places; the vehicles are longer than a block,
    so one that came to rest beside ``P`` still holds it. ``a`` and ``b`` are parked; ``b`` makes way to ``A1``, and at
    5.0 ``c`` is raised idle and sent to the free place. ``a`` leaves ``P`` for ``B1`` and ``b`` goes on to ``A2``.
    Before the fix ``b``, idle where it made way to (its chain had left ``A1``, not ``P``), was sent back to park, where
    ``c`` and ``a`` (beside ``P``) had to make way for it, and so on for ever, a vehicle every 8.5 s (106 routes by
    300). Now a vehicle that became idle at the end of a make-way move and may stay is not sent to park
    (``view.move_ended``): first by a guard of ``NearestParking``, since W68 by the single rest decision of the stock
    rest slots, which takes none at the end of a move; and the run returns."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    nodes = {"P": Node("P", 0.0, 0.0)}
    arcs = []
    for arm, (dx, dy) in zip("ABC", ((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0))):
        previous = "P"
        for step in (1, 2):
            name = f"{arm}{step}"
            nodes[name] = Node(name, 4.5 * step * dx, 4.5 * step * dy)
            arcs.append(Arc(nodes[previous], nodes[name], bidirectional=True))
            previous = name
    env.layout.set_network(Explicit(LayoutGraph(list(nodes.values()), arcs), block_length=4.5))
    ref = env.layout.node
    controller = ReservationController(env=env, graph=env.layout.graph())
    area = ParkingArea(env=env, name="PA", node=ref("P"), capacity=2)
    kind = builder_type(length=6.0, min_gap=0.5, battery_capacity=None)
    agvs = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(at))
        for name, at in (("a", "P"), ("b", "P"), ("c", "C2"))
    }
    area.arrive(agvs["a"])
    area.arrive(agvs["b"])
    fleet = Fleet(
        env=env,
        graph=env.layout.graph(),
        vehicles=list(agvs.values()),
        parking_areas=[area],
        traffic_controller=controller,
    )
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(rest=NearestParking()))
    env.activate()
    assert coordinator.make_way(agvs["b"], nodes_of(env)["A1"])
    env.timeout(5.0).callbacks.append(lambda _: coordinator.raise_trigger(Trigger.VEHICLE_IDLE, agvs["c"]))
    env.run(until=300.0)
    routes = [(float(e.t), e.agv, e.reason, e.origin, e.destination) for e in replay.of(AgvRouted)]
    assert routes == [
        (0.0, "b", "make_way", "P", "A1"),
        (5.0, "c", "rest", "C2", "P"),
        (9.25, "a", "make_way", "P", "B1"),
        (9.25, "b", "make_way", "A1", "A2"),
    ]
    assert area.parked == (agvs["c"],) and [agvs[name].current_node.id for name in "ab"] == ["B1", "A2"]
    assert all(agv.state is AGVState.IDLE for agv in agvs.values()) and float(replay.events[-1].t) < 300.0


def nodes_of(env: Environment) -> dict[str, Node]:
    """The canonical nodes of `env`'s resolved network, by id."""
    return {node.id: node for node in env.layout.prepare().network.graph.nodes}


def one_way_world(*, sink: bool, policy: Any = None, sides: tuple[tuple[str, float, float], ...] = ()) -> Any:
    """The line ``S - C - E - F`` with the one-way spur ``S -> D``, under ``ReservationController``: a station of one
    place on ``C`` (and a sink on ``S`` with `sink`); ``v0`` on ``C`` and ``v1`` on ``S``, both at 20 of 100; the
    charging slot ``ThresholdThenFull()`` and the rest slot ``StayInPlace()``, both vehicles raised ``VEHICLE_IDLE``.
    From ``D`` no route leads anywhere. Returns ``(env, coordinator, fleet, agvs, replay)`` before the run."""
    env = Environment(debug=True)
    points = {"S": (0.0, 0.0), "C": (10.0, 0.0), "E": (20.0, 0.0), "F": (30.0, 0.0), "D": (0.0, 4.0)}
    points.update({name: (x, y) for name, x, y in sides})
    nodes = {name: Node(name, x, y) for name, (x, y) in points.items()}
    arcs = [Arc(nodes["S"], nodes["C"]), Arc(nodes["C"], nodes["E"]), Arc(nodes["E"], nodes["F"])]
    arcs.append(Arc(nodes["S"], nodes["D"], bidirectional=False))
    env.layout.set_network(Explicit(LayoutGraph(list(nodes.values()), arcs)))
    ref = env.layout.node
    controller = ReservationController(env=env, graph=env.layout.graph(), policy=policy)
    if sink:
        Buffer(env=env, name="B-S", node=ref("S"), capacity=1, sink=True)
    station = ChargingStation(env=env, name="CS", node=ref("C"), n_slots=1)
    kind = builder_type(length=1.0)
    agvs = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(at)) for name, at in (("v0", "C"), ("v1", "S"))
    }
    for agv in agvs.values():
        assert agv.battery is not None
        agv.battery.level = 20.0
    replay = FullReplay(env, from_snapshot=True)
    PalletInvariants(env)
    fleet = Fleet(
        env=env,
        graph=env.layout.graph(),
        vehicles=list(agvs.values()),
        charging_stations=[station],
        traffic_controller=controller,
    )
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(charging=ThresholdThenFull(), rest=StayInPlace())
    )
    for agv in agvs.values():
        coordinator.raise_trigger(Trigger.VEHICLE_IDLE, agv)
    return env, coordinator, fleet, agvs, replay


def test_a_vehicle_queued_at_a_full_station_is_not_moved_off_a_service_node_where_it_cannot_reach_the_station() -> None:
    """W62 on a one-way network: ``v1``, queued for the station ``v0`` holds, stands on the sink's node ``S`` and must
    move. The search's only node, ``D``, has no route to the station and is left out, so ``v1`` waits on ``S`` (no
    target, ruling 23); it charges when ``v0`` leaves at 80.0, and only then rests on ``D``, its work done. Before the
    fix ``v1`` was sent to ``D`` at 0.0 and the run raised ``ValueError`` (no route from ``D`` to ``C``) at 80.0."""
    env, coordinator, fleet, agvs, replay = one_way_world(sink=True)
    env.run()
    routes = [(round(float(e.t), 2), e.agv, e.reason, e.destination) for e in replay.of(AgvRouted)]
    assert [route[1:] for route in routes] == [("v0", "rest", "E"), ("v1", "charging", "C"), ("v1", "rest", "D")]
    assert routes[0][0] == routes[1][0] == 80.0 and len(replay.of(ChargingStarted)) == 2


def test_a_vehicle_queued_at_a_full_station_makes_no_way_to_a_node_where_it_cannot_reach_the_station() -> None:
    """The same world without the sink: asked to make way at 1.0, the queued ``v1`` is not sent to ``D``, from which its
    station has no route (before the fix it was, and the run raised ``ValueError`` at 80.0)."""
    env, coordinator, fleet, agvs, replay = one_way_world(sink=False)
    env.run(until=1.0)
    coordinator.make_way(agvs["v1"])
    env.run()
    routes = [(e.agv, e.reason, e.destination) for e in replay.of(AgvRouted)]
    assert ("v1", "make_way", "D") not in routes and ("v1", "charging", "C") in routes
    assert len(replay.of(ChargingStarted)) == 2


def test_a_vehicle_in_its_retry_delay_makes_no_way_to_a_node_where_it_cannot_reach_its_mission() -> None:
    """W61 on a one-way network: ``v1`` on ``S`` goes for the pallet on ``F``; its first claim is blocked by ``v0`` idle
    on ``E`` and it gives up at once (a delay of 5.0). Asked at 1.0 to make way to ``D`` (one way from ``C``), from
    which no route leads to ``F``, it refuses, and its mission starts again from ``S`` at 5.0. Before the fix it
    accepted, and its restart from ``D`` would have had no route."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    PalletInvariants(env)
    points = {"S": (0.0, 0.0), "C": (10.0, 0.0), "E": (20.0, 0.0), "F": (30.0, 0.0), "D": (10.0, 3.0)}
    nodes = {name: Node(name, x, y) for name, (x, y) in points.items()}
    arcs = [Arc(nodes["S"], nodes["C"]), Arc(nodes["C"], nodes["E"]), Arc(nodes["E"], nodes["F"])]
    arcs.append(Arc(nodes["C"], nodes["D"], bidirectional=False))
    env.layout.set_network(Explicit(LayoutGraph(list(nodes.values()), arcs)))
    ref = env.layout.node
    controller = ReservationController(env=env, graph=env.layout.graph(), policy=GiveUpOnce(retry_after=5.0))
    source = Buffer(env=env, name="SRC", node=ref("F"), capacity=1, source=[SKU_A], pick_time=1.0)
    sink = Buffer(env=env, name="SNK", node=ref("S"), capacity=1, sink=True, put_time=1.0)
    kind = builder_type(length=1.0, battery_capacity=None)
    agvs = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(at)) for name, at in (("v0", "E"), ("v1", "S"))
    }
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=list(agvs.values()), traffic_controller=controller)
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller())
    env.activate()
    pallet = source.positions[0].pallet
    assert pallet is not None
    fleet.assign(pallet, sink.positions[0], agvs["v1"])
    env.run(until=1.0)
    assert fleet.delayed(agvs["v1"]) and agvs["v1"].current_node.id == "S"
    graph_nodes = {node.id: node for node in env.layout.prepare().network.graph.nodes}
    assert not coordinator.make_way(agvs["v1"], graph_nodes["D"])
    env.run(until=100.0)
    routes = [(round(float(e.t), 2), e.reason, e.destination) for e in replay.of(AgvRouted) if e.agv == "v1"]
    assert routes == [(0.0, "travel", "F"), (5.0, "travel", "F")] and agvs["v1"].current_node.id == "S"


ROUTERS = {"shortest": ShortestDistanceRouter, "fastest": FastestRouter, "congestion": CongestionAwareRouter}


@pytest.mark.parametrize("router", sorted(ROUTERS))
def test_an_idle_vehicle_emptied_by_idle_power_fails_the_run_when_a_request_looks_at_it(router: str) -> None:
    """The reviewer's probe of part 4 (W8, W60): ``vehicle-0`` stands idle at 10 of 100 with an idle power of 1.0, and a
    request opens at 20.0. The dispatch slot asks the route cost of the vehicle: its idle power overdraws the battery,
    and the run fails ``battery_depleted`` at 20.0 whatever the router. Before the fix a router that costs by time
    found no route for a vehicle that cannot move, the run returned at 20.0 with the request open."""
    w, c = coordinated(
        Controller(dispatch=NearestIdle()),
        levels={"vehicle-0": 10.0},
        agv_type=builder_type(idle_power=1.0),
        router=ROUTERS[router](),
    )
    w.env.process(_request_at(w, c, 20.0))
    with pytest.raises(RunFailure) as failed:
        w.env.run()
    assert (failed.value.kind, float(w.env.now)) == ("battery_depleted", 20.0)
    assert failed.value.diagnosis.detail["cause"] == "idle"


def _request_at(w: FleetWorld, c: Coordinator, at: float) -> Any:
    yield w.env.timeout(at)
    c.request(source_pallets(w)[0], w.sink)


@pytest.mark.parametrize("router", sorted(ROUTERS))
def test_a_vehicle_emptied_while_queued_at_a_full_station_fails_the_run_when_its_charge_travel_starts(
    router: str,
) -> None:
    """``vehicle-1`` waits for the station's one place (W48, ``CHARGING_WAIT`` drains idle power) while ``vehicle-0``
    charges; when the place comes free its charge travel finds its battery overdrawn, and the run fails
    ``battery_depleted`` at that instant whatever the router. Before the fix a router that costs by time found no route
    for the travel and the run raised ``ValueError``."""
    w, c = station_world(
        Controller(charging=ThresholdThenFull(threshold=0.6), rest=StayInPlace()),
        vehicles={"vehicle-0": "N1", "vehicle-1": "N3"},
        idle=["vehicle-0", "vehicle-1"],
        levels={"vehicle-0": 50.0, "vehicle-1": 30.0},
        agv_type=builder_type(idle_power=0.5),
        router=ROUTERS[router](),
    )
    with pytest.raises(RunFailure) as failed:
        w.env.run()
    assert failed.value.kind == "battery_depleted" and failed.value.diagnosis.vehicles == ("vehicle-1",)
    (freed,) = [e for e in w.of(AgvStateChanged, agv="vehicle-0") if e.previous == "CHARGING"]
    assert float(w.env.now) == float(freed.t)


def _failure(w: FleetWorld, run: Callable[[], object] | None = None) -> tuple[str, float, tuple[str, ...]]:
    """The kind, the instant and the vehicles of the ``RunFailure`` that ends the run of `w` (by `run`, else
    ``env.run()``)."""
    with pytest.raises(RunFailure) as failed:
        (run or w.env.run)()
    return failed.value.kind, float(w.env.now), failed.value.diagnosis.vehicles


@pytest.mark.parametrize("router", sorted(ROUTERS))
@pytest.mark.parametrize("direct", [True, False], ids=["make_way", "a_mission_through"])
def test_an_idle_blocker_emptied_by_idle_power_fails_the_run_when_asked_to_make_way(router: str, direct: bool) -> None:
    """The re-review's probe: ``vehicle-0`` idle on ``N2`` at 1.5 of 100 with an idle power of 1.0 is overdrawn from
    1.5 on. Asked to make way, at 3.0 by a direct call or at 6.531 by ``vehicle-1``'s mission through ``N2``, it fails
    the run ``battery_depleted`` then, whatever the router. Before, a router that costs by time found no make-way target
    and the run returned, ``vehicle-1`` waiting for ever."""
    w, c = coordinated(
        Controller(dispatch=NearestIdle()),
        vehicles={"vehicle-0": "N2", "vehicle-1": "WH_A_OUT"},
        levels={"vehicle-0": 1.5},
        agv_type=builder_type(idle_power=1.0, length=1.0),
        sides=[("X", 10.0, 5.0, "N2")],
        controller=reserving(),
        router=ROUTERS[router](),
    )
    if direct:
        w.env.run(until=3.0)
        found = _failure(w, lambda: c.make_way(w.agvs["vehicle-0"]))
        assert found == ("battery_depleted", 3.0, ("vehicle-0",))
    else:
        c.request(source_pallets(w)[0], w.sink)
        kind, at, vehicles = _failure(w)
        assert (kind, round(at, 3), vehicles) == ("battery_depleted", 6.531, ("vehicle-0",))


@pytest.mark.parametrize("router", sorted(ROUTERS))
@pytest.mark.parametrize(
    ("form", "level", "power", "request_at", "at"),
    [("leg", 5.0, 0.0, 0.0, 53.05), ("drain", 10.0, 1.0, 10.0, 10.0), ("idle", 0.0, 0.0, 20.0, 20.0)],
)
def test_a_battery_at_exactly_zero_fails_the_run_whatever_the_router(
    router: str, form: str, level: float, power: float, request_at: float, at: float
) -> None:
    """A level of exactly 0, not overdrawn (W60: a vehicle at rest with a level of 0 cannot move): left by the unloaded
    leg ``N1 -> WH_A_OUT`` of 5 m from a level of 5 (``leg``), by an idle power that drains exactly the level when the
    request opens (``drain``), or set at 0 on an idle vehicle (``idle``). The run fails ``battery_depleted`` under every
    router, when the vehicle is asked to travel or a route query is about it. Before, a router that costs by time found
    no route: the loaded travel raised ``ValueError``, or the run returned with the request open."""
    w, c = coordinated(
        Controller(dispatch=NearestIdle()),
        levels={"vehicle-0": level},
        agv_type=builder_type(idle_power=power),
        router=ROUTERS[router](),
    )
    w.at(request_at, lambda: c.request(source_pallets(w)[0], w.sink))
    kind, found, vehicles = _failure(w)
    assert (kind, round(found, 3), vehicles) == ("battery_depleted", at, ("vehicle-0",))


@pytest.mark.parametrize("router", sorted(ROUTERS))
def test_a_vehicle_at_zero_on_its_station_is_charged_not_failed(router: str) -> None:
    """The exception of the rule above: a vehicle at a level of 0 that stands on the node of a charging station of its
    fleet can charge without moving, so a route query about it does not fail the run: ``ThresholdThenFull`` charges it
    there to full."""
    w, c = station_world(
        Controller(charging=ThresholdThenFull()),
        vehicles={"vehicle-0": "C"},
        levels={"vehicle-0": 0.0},
        router=ROUTERS[router](),
    )
    w.env.run()
    assert len(w.of(ChargingEnded)) == 1 and level(w.agvs["vehicle-0"]) == 100.0


STATION_C = {"sides": [("C", 10.0, 5.0, "N2")], "stations": {"CS": ("C", 1)}}
"""The station ``CS`` of one place on ``C``, a side node off ``N2``."""


@pytest.mark.parametrize("router", sorted(ROUTERS))
@pytest.mark.parametrize("rest", [True, False], ids=["rest_slot", "no_rest_slot"])
def test_a_vehicle_at_zero_queued_on_a_full_stations_node_fails_the_run_when_it_must_move(
    router: str, rest: bool
) -> None:
    """``ReservationController`` and the stock slots: ``vehicle-0``, on ``N1`` at 15, is charged first and takes the
    one place of ``CS``; ``vehicle-1`` at 0 stands on ``C`` and is queued (W62). It must leave the station's node, by
    the rest slot's move off a service node or by the make-way request of ``vehicle-0``'s wait, and cannot: the run
    fails ``battery_depleted`` at 0.0 under every router (controller ruling, Task 13 part 4 fix round 3). Before, the
    routers by time found it no target and the run returned at 30.0 with both vehicles waiting."""
    slots = Controller(charging=ThresholdThenFull(), rest=StayInPlace() if rest else None)
    w, _ = coordinated(
        slots,
        vehicles={"vehicle-0": "N1", "vehicle-1": "C"},
        levels={"vehicle-0": 15.0, "vehicle-1": 0.0},
        idle=["vehicle-0", "vehicle-1"],
        agv_type=builder_type(length=1.0),
        controller=reserving(),
        router=ROUTERS[router](),
        **STATION_C,
    )
    assert _failure(w) == ("battery_depleted", 0.0, ("vehicle-1",))


@pytest.mark.parametrize("router", sorted(ROUTERS))
@pytest.mark.parametrize("reservation", [True, False], ids=["reservation", "free_flow"])
def test_a_vehicle_at_zero_on_its_stations_node_asked_to_make_way_fails_the_run(router: str, reservation: bool) -> None:
    """A direct ``make_way`` at 1.0 of ``vehicle-0``, idle at 0 on ``C``, its station's node: it cannot move, and the
    run fails ``battery_depleted`` at 1.0 under every router, in the call. Before, the shortest-distance router started
    the move, which failed at its start, and the routers by time found no target and the call answered false."""
    w, c = coordinated(
        Controller(),
        vehicles={"vehicle-0": "C"},
        levels={"vehicle-0": 0.0},
        agv_type=builder_type(length=1.0),
        router=ROUTERS[router](),
        **({"controller": reserving()} if reservation else {}),
        **STATION_C,
    )
    w.env.run(until=1.0)
    assert _failure(w, lambda: c.make_way(w.agvs["vehicle-0"])) == ("battery_depleted", 1.0, ("vehicle-0",))


@pytest.mark.parametrize("router", sorted(ROUTERS))
@pytest.mark.parametrize("reservation", [True, False], ids=["reservation", "free_flow"])
def test_a_route_query_about_a_vehicle_at_zero_on_its_stations_node_finds_no_route(
    router: str, reservation: bool
) -> None:
    """Dispatch only (no charging slot), ``vehicle-0`` idle at 0 on ``C``, a request at 20.0: the dispatch slot's route
    query answers that no route leads from there, under every router, so the vehicle is not assigned and the run
    returns at 20.0 with the request open; it could still charge where it stands. Before, the shortest-distance router
    assigned it and the run failed at 20.0, while the routers by time returned."""
    w, c = coordinated(
        Controller(dispatch=NearestIdle()),
        vehicles={"vehicle-0": "C"},
        levels={"vehicle-0": 0.0},
        idle=["vehicle-0"],
        agv_type=builder_type(length=1.0),
        router=ROUTERS[router](),
        **({"controller": reserving()} if reservation else {}),
        **STATION_C,
    )
    w.at(20.0, lambda: c.request(source_pallets(w)[0], w.sink))
    w.env.run()
    agv = w.agvs["vehicle-0"]
    assert float(w.env.now) == 20.0 and len(c.requests) == 1 and agv.current_node.id == "C" and not applied(w)
    assert c.view.route_cost(agv, agv.current_node, w.nodes["N1"]) == math.inf


# --- the choices of 0.18.0's strategies, restated on the stock slots (W30) -------------------------------------------
#
# 0.18.0's tests of its dispatch strategies (nearest idle, round robin) and repositioning policies (stay in place,
# nearest parking) in ``test_policies.py``, which went with those classes in Task 18, chose a vehicle or a parking area
# for a hand-built order or vehicle. Here the same choices, in the same worlds but for two (the least-router-cost test
# runs on the slow arm where 0.18.0 had a four-node line, and the nearest-area test has areas at 10 m and 20 m with
# capacities 1 and 2 where 0.18.0 had 10 m and 30 m with 2 and 2), run through the coordinator, and the choice is read
# from ``decision.applied``: an order is a transport request, the output bay of a warehouse the position of its pallet,
# a context's ``cost`` the view's ``route_cost``.


class Costing(ShortestDistanceRouter):
    """The shortest route with the cost given in `costs` for ``"<origin id>><destination id>"``; no route for a pair not
    in it."""

    def __init__(self, costs: dict[str, float]) -> None:
        super().__init__()
        self.costs = costs

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        cost = self.costs.get(f"{request.origin.id}>{request.destination.id}")
        found = None if cost is None else super().route(request, view)
        return None if found is None else Route(found.nodes, cost)


@dataclass
class Arm:
    """A coordinated world on 0.18.0's slow arm: its environment, fleet, coordinator and replay."""

    env: Environment
    fleet: Fleet
    coordinator: Coordinator
    replay: FullReplay

    def decisions(self) -> list[tuple[str, str, tuple[str, ...]]]:
        """The decisions applied: ``(slot, decision, subjects)``."""
        return [(e.slot, e.decision, tuple(e.subjects)) for e in self.replay.of(DecisionApplied)]


def slow_arm(
    controller: Controller, vehicles: dict[str, str], *, router: Any = None, areas: dict[str, str] | None = None
) -> Arm:
    """0.18.0's ``_slow_arm``: ``S`` reaches ``E`` in 20 m through ``P`` (limited to 0.5 m/s, 40 s) or in 30 m through
    ``Q`` (15 s at 2 m/s); ``R`` reaches ``E`` in 25 m without a limit (12.5 s); a source of one pallet on ``E`` and a
    sink on ``D``, 5 m from ``E``. `vehicles` maps the ids of the vehicles to their nodes, `areas` the names of the
    parking areas (one place each) to theirs. Without `areas` the pallet of the source is requested for the sink;
    with them every vehicle is raised idle."""
    env = Environment(debug=True)
    spots = [("S", 0, 0), ("P", 10, 0), ("Q", 10, 10), ("E", 20, 0), ("R", 20, 25), ("D", 25, 0)]
    nodes = {name: Node(name, x, y) for name, x, y in spots}
    s, p, q, e, r, d = (nodes[name] for name in "SPQERD")
    arcs = [
        Arc(s, p, length=10.0, speed_limit=0.5),
        Arc(p, e, length=10.0, speed_limit=0.5),
        Arc(s, q, length=15.0),
        Arc(q, e, length=15.0),
        Arc(r, e),
        Arc(e, d, bidirectional=True),
    ]
    env.layout.set_network(Explicit(LayoutGraph(nodes.values(), arcs)))
    ref = env.layout.node
    replay = FullReplay(env, from_snapshot=True)
    kind = builder_type()
    fleet = Fleet(
        env=env,
        graph=env.layout.graph(),
        vehicles=[AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(node)) for name, node in vehicles.items()],
        parking_areas=[
            ParkingArea(env=env, name=name, node=ref(node), capacity=1) for name, node in (areas or {}).items()
        ],
        router=router,
    )
    source = Buffer(env=env, name="SRC", node=ref("E"), capacity=1, source=[SKU_A])
    sink = Buffer(env=env, name="DST", node=ref("D"), capacity=1, sink=True)
    c = Coordinator(env=env, fleets=[fleet], controller=controller)
    if areas:
        for agv in fleet.vehicles:
            c.raise_trigger(Trigger.VEHICLE_IDLE, agv)
    else:
        pallet = source.positions[0].pallet
        assert pallet is not None
        c.request(pallet, sink)
    env.activate()
    return Arm(env, fleet, c, replay)


@pytest.mark.parametrize(
    ("router", "chosen"), [(None, "agv-a"), (FastestRouter(), "agv-b")], ids=["shortest-distance", "fastest"]
)
def test_nearest_idle_ranks_by_the_fleets_router_past_a_slow_arm(router: Any, chosen: str) -> None:
    """``agv-a`` on ``S`` is 20 m from the pallet on ``E`` but 40 s through ``P`` or 15 s through ``Q``, ``agv-b`` on
    ``R`` 25 m and 12.5 s: the default router's cost chooses ``agv-a``, the fastest one ``agv-b`` (0.18.0
    ``test_the_fastest_router_picks_another_agv_than_the_default_one_past_a_slow_arm``)."""
    arm = slow_arm(Controller(dispatch=NearestIdle()), {"agv-a": "S", "agv-b": "R"}, router=router)
    arm.env.run(until=0.5)
    ((slot, decision, subjects),) = arm.decisions()
    assert (slot, decision, subjects[1]) == ("dispatch", "assign", chosen)


def test_nearest_idle_takes_the_vehicle_of_least_router_cost_and_none_without_a_route() -> None:
    """The router's costs decide, not the distances: ``agv-b``, farther from ``E`` but at the cost of 7 against the 8 of
    ``agv-a``, is chosen; a router with no route leaves the request open (0.18.0
    ``test_picks_the_lowest_router_cost_to_the_best_output_bay``; the bay of an order is the position of its pallet, so
    no ``best_bay`` is left to choose among)."""
    costs = {"S>E": 8.0, "R>E": 7.0, "E>D": 1.0}
    arm = slow_arm(Controller(dispatch=NearestIdle()), {"agv-a": "S", "agv-b": "R"}, router=Costing(costs))
    arm.env.run(until=0.5)
    assert [d[2][1] for d in arm.decisions()] == ["agv-b"]
    del costs["R>E"]
    arm = slow_arm(Controller(dispatch=NearestIdle()), {"agv-a": "S", "agv-b": "R"}, router=Costing(costs))
    arm.env.run(until=0.5)
    assert [d[2][1] for d in arm.decisions()] == ["agv-a"]
    arm = slow_arm(Controller(dispatch=NearestIdle()), {"agv-a": "S", "agv-b": "R"}, router=Costing({}))
    arm.env.run(until=0.5)
    assert arm.decisions() == [] and len(arm.coordinator.requests) == 1


@pytest.mark.parametrize(("router", "chosen"), [(None, "drained"), (FastestRouter(), "fresh")])
def test_the_fastest_router_ranks_a_vehicle_by_its_battery_level_now(router: Any, chosen: str) -> None:
    """The drained vehicle is 20 m from the pallet with idle power 0.1 after 800 s idle (100 accounted, 20 now: 50 s at
    0.4 m/s); the fresh one is 30 m away at 2 m/s (15 s): the fastest router chooses the fresh one, the default the
    drained one (0.18.0 ``test_the_fastest_router_ranks_an_agv_by_its_battery_level_now``). The two types differ, so
    each vehicle has its fleet (W29)."""
    env = Environment(debug=True)
    spots = [("N0", 0.0), ("N1", 10.0), ("N2", 20.0), ("N3", 30.0)]
    nodes = [Node(name, x, 0.0) for name, x in spots]
    arcs = [Arc(a, b, bidirectional=True) for a, b in zip(nodes, nodes[1:])]
    env.layout.set_network(Explicit(LayoutGraph(nodes, arcs)))
    ref = env.layout.node
    replay = FullReplay(env, from_snapshot=True)
    fleets = [
        Fleet(
            env=env,
            graph=env.layout.graph(),
            vehicles=[AGV(env=env, agv_type=builder_type(idle_power=power), agv_id=name, initial_node=ref(node))],
            name=f"fleet-{name}",
            router=router,
        )
        for name, node, power in (("drained", "N2", 0.1), ("fresh", "N3", 0.0))
    ]
    source = Buffer(env=env, name="SRC", node=ref("N0"), capacity=1, source=[SKU_A])
    sink = Buffer(env=env, name="DST", node=ref("N1"), capacity=1, sink=True)
    c = Coordinator(env=env, fleets=fleets, controller=Controller(dispatch=NearestIdle()))
    env.run(until=800.0)
    drained, fresh = (fleet.vehicles[0] for fleet in fleets)
    assert (drained.battery.level, drained.battery_level_now()) == (100.0, 20.0)  # type: ignore[union-attr]
    if router is not None:
        costs = [c.view.route_cost(agv, c.view.node(agv), source.positions[0]) for agv in (drained, fresh)]
        assert costs[0] == pytest.approx(50.0, rel=1e-12) and costs[1] == pytest.approx(15.0, rel=1e-12)
    pallet = source.positions[0].pallet
    assert pallet is not None
    c.request(pallet, sink)
    env.run(until=801.0)
    (decision,) = replay.of(DecisionApplied)
    assert decision.subjects[1] == chosen


def test_round_robin_skips_a_busy_and_an_incompatible_vehicle() -> None:
    """``busy`` is on a mission, ``weak`` (the first fleet, of a type that carries nothing) cannot carry the pallet:
    the slot's cursor takes the one vehicle left (0.18.0 ``test_skips_non_idle_and_incompatible``; the 0.18.0
    vehicle's weight capacity is its type's ``compatible`` now, one type to a fleet)."""
    w = line_world(activate=False, vehicles={"busy": "WH_A_OUT", "ok": "N2"})
    weak = AGV(
        env=w.env,
        agv_type=builder_type(compatible=lambda item: False),
        agv_id="weak",
        initial_node=w.env.layout.node("N1"),
    )
    second = Fleet(env=w.env, graph=w.env.layout.graph(), vehicles=[weak], name="weak-fleet")
    c = Coordinator(env=w.env, fleets=[second, w.fleet], controller=Controller(dispatch=RoundRobin()))
    first, other = source_pallets(w)
    w.fleet.assign(first, w.sink.positions[0], w.agvs["busy"])
    c.request(other, w.sink)
    w.env.activate()
    w.env.run(until=0.5)
    assert [subjects[1] for _, _, _, subjects in applied(w)] == ["ok"]


def test_nearest_parking_takes_the_nearest_area_with_a_place() -> None:
    """Two vehicles on ``WH_A_OUT`` and areas ``PN`` (one place, 10 m away by ``N1``) and ``PF`` (two places, 20 m by
    ``N3``): the first vehicle takes ``PN`` and the second, ``PN`` being taken, ``PF`` (0.18.0
    ``test_returns_nearest_parking_node_with_capacity`` and ``test_returns_none_when_all_full``: a full area is
    not chosen)."""
    w, _ = coordinated(
        Controller(rest=NearestParking()),
        vehicles={"vehicle-0": "WH_A_OUT", "vehicle-1": "WH_A_OUT"},
        sides=[("A", 5.0, 5.0, "N1"), ("B", 15.0, 5.0, "N3")],
        areas={"PF": ("B", 2), "PN": ("A", 1)},
        idle=["vehicle-0", "vehicle-1"],
    )
    c = Coordinator.of(w.env)
    assert c is not None
    view = c.view
    here = w.nodes["WH_A_OUT"]
    assert (
        view.route_cost(w.agvs["vehicle-0"], here, w.nodes["A"]),
        view.route_cost(w.agvs["vehicle-0"], here, w.nodes["B"]),
    ) == (10.0, 20.0)
    w.env.run()
    assert applied(w) == [(0.0, "rest", "send", ("vehicle-0", "PN")), (0.0, "rest", "send", ("vehicle-1", "PF"))]
    assert (w.areas["PN"].parked, w.areas["PF"].parked) == ((w.agvs["vehicle-0"],), (w.agvs["vehicle-1"],))


@pytest.mark.parametrize(
    ("router", "chosen"),
    [(None, "P-slow"), (FastestRouter(), "P-fast"), (Costing({"S>P": 4.0, "S>Q": 3.0}), "P-fast")],
    ids=["shortest-distance", "fastest", "costing"],
)
def test_nearest_parking_ranks_the_areas_by_the_fleets_router(router: Any, chosen: str) -> None:
    """``P-slow`` is 10 m from ``S`` behind a 0.5 m/s limit (20 s), ``P-fast`` 15 m away (7.5 s at 2 m/s): the default
    router's cost chooses ``P-slow``, the fastest one and a router that costs ``S>Q`` less ``P-fast`` (0.18.0
    ``test_ranks_areas_by_router_cost`` and ``test_nearest_parking_ranks_areas_by_the_fleets_router``)."""
    arm = slow_arm(
        Controller(rest=NearestParking()), {"agv-a": "S"}, router=router, areas={"P-slow": "P", "P-fast": "Q"}
    )
    arm.env.run()
    assert arm.decisions() == [("rest", "send", ("agv-a", chosen))]
    area = {"P-slow": "P", "P-fast": "Q"}[chosen]
    assert arm.fleet.vehicles[0].current_node.id == area


@pytest.mark.parametrize("cost", [-1.0, math.nan], ids=["negative", "nan"])
@pytest.mark.parametrize("slot", ["dispatch", "rest", "charging"])
def test_a_route_of_negative_or_nan_cost_is_refused_naming_the_router(slot: str, cost: float) -> None:
    """A router that costs the route the slot ranks -1 or NaN (``S>E`` for the dispatch slot, ``S>P`` for the rest slot,
    ``N1>C`` for the charging slot) is refused by the stock slots as 0.18.0's ranking refused it, with a ``ValueError``
    naming the router, which ends the run (0.18.0 ``test_invalid_route_cost_raises``). A route of infinite cost reads as
    no route, where 0.18.0 raised: the slots skip it as unreachable."""
    if slot == "charging":
        w, _ = station_world(
            Controller(charging=ThresholdThenFull()),
            levels={"vehicle-0": 10.0},
            router=Costing({"N1>C": cost}),
        )
        env = w.env
    else:
        controller = Controller(dispatch=NearestIdle()) if slot == "dispatch" else Controller(rest=NearestParking())
        arm = slow_arm(
            controller,
            {"agv-a": "S"},
            router=Costing({"S>E": cost, "E>D": 1.0, "S>P": cost}),
            areas={"P-slow": "P"} if slot == "rest" else None,
        )
        env = arm.env
    with pytest.raises(
        ValueError, match=rf"Costing returned a route of cost {cost} from \S+ to \S+; a route cost must"
    ):
        env.run()


@pytest.mark.parametrize("slot", ["dispatch", "rest", "charging"])
def test_a_route_of_infinite_cost_is_no_route_to_the_stock_slots(slot: str) -> None:
    """Where 0.18.0 raised for it (above), the stock slots read a route of infinite cost as no route: nothing is
    decided and the run ends."""
    if slot == "charging":
        w, _ = station_world(
            Controller(charging=ThresholdThenFull()),
            levels={"vehicle-0": 10.0},
            router=Costing({"N1>C": math.inf}),
        )
        w.env.run()
        assert applied(w) == []
        return
    controller = Controller(dispatch=NearestIdle()) if slot == "dispatch" else Controller(rest=NearestParking())
    arm = slow_arm(
        controller,
        {"agv-a": "S"},
        router=Costing({"S>E": math.inf, "E>D": 1.0, "S>P": math.inf}),
        areas={"P-slow": "P"} if slot == "rest" else None,
    )
    arm.env.run()
    assert arm.decisions() == []
