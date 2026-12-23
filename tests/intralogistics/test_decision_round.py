"""The coordinator and its decision round: a round only at an instant with a raised trigger, the slots asked in a fixed
order for the triggers they listen to, each decision applied before the next question, ``Wait``, requests, the end of
the round, the rest rule, the hooks of a layer above, the wake-ups and the settle passes, and the rules of
``Coordinator.make_way`` for a vehicle with decided work (``test_idle_traffic`` holds the make-way tests of an idle
vehicle).

The worlds of the round are the builder's five-node line of ``pallet_support`` with a full replay and the pallet
invariants after every event; the make-way worlds are built like those of ``test_idle_traffic``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import pytest

import simulatte.intralogistics.control as control
from simulatte.environment import Environment
from simulatte.events import RunFailed
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import (
    Assign,
    Charge,
    Controller,
    InvalidDecision,
    ReplacePallet,
    Revoke,
    Send,
    Stay,
    Trigger,
    Wait,
    register_rules,
)
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.events import (
    AgvRouted,
    ChargingEnded,
    ChargingStarted,
    DecisionApplied,
    MissionConcluded,
    MissionConfirmed,
    MissionStarted,
    MissionStateChanged,
    RequestClosed,
    RequestOpened,
    TrafficDeadlock,
    TrafficWaitStuck,
)
from simulatte.intralogistics.fleet import Fleet, MissionRules
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import Mission, MissionState
from simulatte.intralogistics.pallet import Pallet, Position, remove_pallet
from simulatte.intralogistics.policies import StayInPlace
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import CongestionAwareRouter, FastestRouter, ShortestDistanceRouter
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
from simulatte.layout import Explicit
from simulatte.layout.types import placement_defaults

from tests.intralogistics.pallet_support import SKU_A, FleetWorld, PalletInvariants, builder_type, line_world
from tests.intralogistics.traffic_support import (
    FullReplay,
    TrafficInvariants,
    build,
    t_layout,
    vehicle,
)
from tests.intralogistics.traffic_support import World as Declared

register_rules(["round_test_refused"])


class Plant(StrEnum):
    """The triggers of a layer above; ``REQUEST_OPENED`` has the value of the library's member of that name."""

    ORDER_RELEASED = "order_released"
    REQUEST_OPENED = "request_opened"


class Scripted:
    """A slot that listens to `listens` and gives its `answers` in turn, then None; an answer that is a function is
    called with the view. Every question is recorded in `asked` as ``(now, raised)``, and its name in `log`."""

    def __init__(self, *listens: StrEnum, answers: Iterable[Any] = (), name: str = "", log: list[str] | None = None):
        self.listens = frozenset(listens)
        self.answers = list(answers)
        self.asked: list[tuple[float, tuple[tuple[StrEnum, object], ...]]] = []
        self.name = name
        self.log = log

    def decide(self, view: Any) -> Any:
        self.asked.append((view.now, view.raised()))
        if self.log is not None:
            self.log.append(self.name)
        if not self.answers:
            return None
        answer = self.answers.pop(0)
        return answer(view) if callable(answer) else answer

    @property
    def times(self) -> list[float]:
        return [time for time, _ in self.asked]


class Endless:
    """A rest slot that answers `answer` at every question."""

    listens = frozenset({Trigger.PALLET_CREATED})

    def __init__(self, answer: Any) -> None:
        self.answer = answer

    def decide(self, view: Any) -> Any:
        return self.answer


class Counting(Controller):
    """A joint controller that decides nothing and records the instant of each call."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[float] = []

    def decide(self, view: Any) -> Iterable[Any]:
        self.calls.append(view.now)
        return ()


def coordinated(
    slots: Controller | None = None,
    *,
    coordinator: type[Coordinator] = Coordinator,
    activate: bool = True,
    before: Callable[[FleetWorld], object] | None = None,
    **world: Any,
) -> tuple[FleetWorld, Coordinator]:
    """The line of ``pallet_support`` with a coordinator of its fleet deciding by `slots`; `world` goes to
    ``line_world`` (its ``controller`` is the traffic controller); `before` runs before activation."""
    w = line_world(activate=False, **world)
    c = coordinator(env=w.env, fleets=[w.fleet], controller=slots)
    if before is not None:
        before(w)
    if activate:
        w.env.activate()
    return w, c


def pallets(w: FleetWorld) -> list[Pallet]:
    found = [position.pallet for position in w.source.positions]
    assert all(pallet is not None for pallet in found)
    return found  # type: ignore[return-value]


def failure(w: FleetWorld, until: Any = None) -> RunFailure:
    with pytest.raises(RunFailure) as caught:
        w.env.run(until)
    return caught.value


def settle_log(env: Environment) -> list[float]:
    """The instants of the settle passes, from a callback registered now."""
    passes: list[float] = []
    env.at_settle(lambda: passes.append(float(env.now)))
    return passes


def reserving(env: Environment, graph: Any) -> ReservationController:
    return ReservationController(env=env, graph=graph)


# --- when the round runs and whom it asks -----------------------------------------------------------------------------


def test_a_round_runs_only_at_an_instant_with_a_raised_trigger() -> None:
    """The pallets created before activation are raised at 0; three timeouts later raise nothing."""
    joint = Counting()
    w, _ = coordinated(joint)
    passes = settle_log(w.env)
    for time in (1.0, 2.0, 3.0):
        w.env.timeout(time)
    w.env.run()
    assert joint.calls == [0.0]
    assert passes == [0.0, 1.0, 2.0, 3.0]


def test_a_slot_is_asked_only_for_the_triggers_it_listens_to() -> None:
    dispatch = Scripted(Trigger.REQUEST_OPENED)
    rest = Scripted(Trigger.VEHICLE_IDLE)
    w, c = coordinated(Controller(dispatch=dispatch, rest=rest), sides=[("SIDE", 5.0, 5.0, "N1")])
    agv = w.agvs["vehicle-0"]
    first, _ = pallets(w)
    w.at(1.0, lambda: c.request(first, w.sink))
    w.at(2.0, lambda: w.fleet.send(agv, w.nodes["SIDE"], "rest"))
    w.env.run()
    (request,) = c.requests
    assert dispatch.asked == [(1.0, ((Trigger.REQUEST_OPENED, request),))]
    idle_at = [t for t, _, state in w.states("vehicle-0") if state == "IDLE"]
    assert rest.asked == [(idle_at[0], ((Trigger.VEHICLE_IDLE, agv),))]


def test_pallets_positions_and_vehicles_raise_their_triggers() -> None:
    """One mission from ``WH-A/0`` to ``WH-B/0``, the source refilled at the pick-up, the sink emptied at the drop-off;
    then a mission revoked frees its destination, and its vehicle, which had nothing else, is idle again."""
    listening = Scripted(*Trigger)
    w, c = coordinated(Controller(rest=listening))
    first, second = pallets(w)
    agv = w.agvs["vehicle-0"]
    w.fleet.assign(first, w.sink.positions[0], agv)
    w.env.run()
    source, sink = w.source.positions[0], w.sink.positions[0]
    refill = source.pallet
    assert refill is not None and refill.id == "pallet-2"
    (concluded,) = w.of(MissionConcluded)
    moved = [float(e.t) for e in w.replay.events if type(e).__name__ == "PalletMoved"]
    picked_up, dropped_off = moved[0], moved[1]
    assert float(concluded.t) == dropped_off
    assert listening.asked == [
        (0.0, ((Trigger.PALLET_CREATED, first), (Trigger.PALLET_CREATED, second), (Trigger.VEHICLE_READY, agv))),
        (picked_up, ((Trigger.POSITION_FREED, source), (Trigger.PALLET_CREATED, refill))),
        (dropped_off, ((Trigger.POSITION_FILLED, sink), (Trigger.POSITION_FREED, sink), (Trigger.VEHICLE_IDLE, agv))),
    ]
    mission = w.fleet.assign(second, w.sink.positions[1], agv)
    w.fleet.revoke(mission)
    assert c.view.raised()[-2:] == (  # the vehicle had nothing else: idle again
        (Trigger.POSITION_FREED, w.sink.positions[1]),
        (Trigger.VEHICLE_IDLE, agv),
    )


def test_the_slots_are_asked_in_the_order_charging_dispatch_rest() -> None:
    log: list[str] = []
    slots = {name: Scripted(Trigger.PALLET_CREATED, name=name, log=log) for name in ("rest", "dispatch", "charging")}
    w, _ = coordinated(Controller(**slots))
    w.env.run()
    assert log == ["charging", "dispatch", "rest"]


def test_each_decision_is_applied_before_the_next_question() -> None:
    seen: list[Any] = []
    first, second = None, None

    def again(view: Any) -> Assign:
        seen.append((view.first_free(w.sink), view.ready_vehicles(), view.idle_vehicles()))
        return Assign(second, view.first_free(w.sink), w.agvs["vehicle-1"])

    dispatch = Scripted(
        Trigger.PALLET_CREATED,
        answers=[lambda view: Assign(first, view.first_free(w.sink), w.agvs["vehicle-0"]), again],
    )
    w, _ = coordinated(Controller(dispatch=dispatch), vehicles={"vehicle-0": "N1", "vehicle-1": "N2"})
    first, second = pallets(w)
    w.env.run()
    v0, v1 = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    assert seen == [(w.sink.positions[1], (v0,), (v1,))]  # the first answer's reservation and queue, through the view
    assert [(e.agv, e.destination) for e in w.of(MissionConfirmed)] == [
        ("vehicle-0", "WH-B/0"),
        ("vehicle-1", "WH-B/1"),
    ]
    assert len(w.of(MissionConcluded)) == 2


def test_decide_is_called_again_after_a_call_that_applied_and_the_round_ends_after_an_empty_call() -> None:
    class Once(Counting):
        def decide(self, view: Any) -> Iterable[Any]:
            self.calls.append(view.now)
            if len(self.calls) == 1:
                return [Assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])]
            return []

    joint = Once()
    w, _ = coordinated(joint)
    w.env.run()
    (concluded,) = w.of(MissionConcluded)
    (started,) = w.of(MissionStarted)
    mission = w.agvs["vehicle-0"]
    assert float(started.t) == 0.0
    picked = [float(e.t) for e in w.replay.events if type(e).__name__ == "PalletMoved" and e.target == "vehicle-0"]
    # the round at 0 asks twice; one call each at the pick-up (a position freed and refilled) and at the end
    assert joint.calls == [0.0, 0.0, picked[0], float(concluded.t)]
    assert mission.state is AGVState.IDLE


@pytest.mark.parametrize(("opened", "until"), [(1.0, 7.0), (0.7, 2.9), (1.1, 7.3)])
def test_a_wait_asks_the_slot_again_at_its_time_and_not_before(opened: float, until: float) -> None:
    """0.7 + (2.9 - 0.7) and 1.1 + (7.3 - 1.1) are not 2.9 and 7.3 in floating point: the timer lands on `until`."""
    dispatch = Scripted(Trigger.REQUEST_OPENED, answers=[Wait(until)])
    w, c = coordinated(Controller(dispatch=dispatch))
    joint_rounds = settle_log(w.env)
    w.at(opened, lambda: c.request(pallets(w)[0], w.sink))
    w.at(2.0, lambda: c.raise_trigger(Trigger.PLACE_FREED, None))  # a round at 2 that does not concern the slot
    w.env.run()
    assert dispatch.times == [opened, until]
    assert dispatch.asked[1][1] == ((Trigger.TIMER, "dispatch"),)
    assert 2.0 in joint_rounds


def test_a_wait_for_ever_asks_the_slot_no_more() -> None:
    dispatch = Scripted(Trigger.REQUEST_OPENED, answers=[Wait(math.inf)])
    w, c = coordinated(Controller(dispatch=dispatch))
    w.at(1.0, lambda: c.request(pallets(w)[0], w.sink))
    w.env.run()
    assert dispatch.times == [1.0] and w.env.now == 1.0


def test_a_slot_has_one_pending_retry_the_earliest() -> None:
    """Round 2, N2: a slot that answers ``Wait`` while a retry of it is pending gets no second timer; the earliest of
    its retries is kept (the later one, scheduled first, asks nothing). Three waits of one round, until 2.0, 1.0 and
    1.0, ask the slot again at 1.0 only."""

    class Waiting(Counting):
        def __init__(self) -> None:
            super().__init__()
            self.asking = "rest"

        def decide(self, view: Any) -> Iterable[Any]:
            self.calls.append(view.now)
            return [Wait(2.0), Wait(1.0), Wait(1.0)] if len(self.calls) == 1 else []

    joint = Waiting()
    w, _ = coordinated(joint)
    w.env.run()
    assert joint.calls == [0.0, 1.0] and w.env.now == 2.0


@pytest.mark.parametrize("until", [1.0, 0.5, math.nan])
def test_a_wait_that_is_not_later_than_now_is_an_invalid_decision(until: float) -> None:
    dispatch = Scripted(Trigger.REQUEST_OPENED, answers=[Wait(until)])
    w, c = coordinated(Controller(dispatch=dispatch))
    w.at(1.0, lambda: c.request(pallets(w)[0], w.sink))
    caught = failure(w)
    assert (caught.kind, caught.diagnosis.slot, caught.diagnosis.rule) == (
        "invalid_decision",
        "dispatch",
        "wait_not_later",
    )
    assert caught.diagnosis.time == 1.0


def test_a_slot_that_returns_an_applied_decision_again_fails_the_run_naming_the_slot_and_the_rule() -> None:
    """A stale view in user code answers the same assignment twice; the second fails validation."""
    dispatch = Scripted(Trigger.PALLET_CREATED)
    w, _ = coordinated(Controller(dispatch=dispatch))
    decision = Assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])
    dispatch.answers.extend([decision, decision])
    caught = failure(w)
    diagnosis = caught.diagnosis
    assert (caught.kind, diagnosis.slot, diagnosis.rule) == ("invalid_decision", "dispatch", "pallet_taken")
    assert (
        diagnosis.decision
        == "Assign(pallet='pallet-0', destination='WH-B/0', agv='vehicle-0', after=None, request=None)"
    )
    assert dict(diagnosis.inputs or {}) == {
        "triggers": (("pallet_created", "pallet-0"), ("pallet_created", "pallet-1"), ("vehicle_ready", "vehicle-0")),
        "vehicle": "vehicle-0",
        "node": "N1",
        "state": "IDLE",
        "level": 100.0,
        "queue": ("mission-0",),
        "pallet": "pallet-0",
        "position": "WH-A/0",
        "destination": "WH-B/0",
        "destination_state": "reserved",
    }
    assert (diagnosis.time, diagnosis.vehicles, diagnosis.positions) == (0.0, ("vehicle-0",), ("WH-B/0", "WH-A/0"))
    assert len(w.of(DecisionApplied)) == len(w.of(MissionConfirmed)) == 1
    assert len(w.of(RunFailed)) == 1


# --- requests ------------------------------------------------------------------------------------------------------


def test_a_request_served_by_an_assign_is_closed_with_its_mission() -> None:
    def serve(view: Any) -> Assign:
        (request,) = view.requests()
        return Assign(request.pallet, view.first_free(request.destination), w.agvs["vehicle-0"], request=request)

    dispatch = Scripted(Trigger.REQUEST_OPENED, answers=[serve])
    w, c = coordinated(Controller(dispatch=dispatch), activate=False)
    pallet = pallets(w)[1]
    request = c.request(pallet, w.sink)
    assert (request.id, request.open, pallet.request) == ("request-0", True, request)
    w.env.activate()
    w.env.run()
    (mission,) = [e.mission for e in w.of(MissionConfirmed)]
    (closed,) = w.of(RequestClosed)
    assert (closed.request, closed.mission, closed.reason, float(closed.t)) == ("request-0", mission, "assigned", 0.0)
    assert (request.open, request.mission.id if request.mission else None, pallet.request) == (False, mission, None)
    assert request.mission is not None and request.mission.request is request
    assert c.requests == () and w.env.entities.snapshot()[c.id]["requests"] == ()
    (opened,) = w.of(RequestOpened)
    assert (opened.request, opened.pallet, opened.destination) == ("request-0", "pallet-1", "WH-B")
    (applied,) = w.of(DecisionApplied)
    assert (applied.slot, applied.decision, applied.subjects) == (
        "dispatch",
        "assign",
        (mission, "vehicle-0", "pallet-1", "WH-B/0", "request-0"),
    )


@pytest.mark.parametrize(
    ("change", "rule"),
    [("pallet", "request_mismatch"), ("position", "request_mismatch"), ("cancelled", "request_closed")],
)
def test_an_assign_that_does_not_match_its_request_fails(change: str, rule: str) -> None:
    def serve(view: Any) -> Assign:
        (request,) = c.requests if change != "cancelled" else (opened[0],)
        if change == "cancelled":
            c.cancel(request)
        pallet = pallets(w)[0] if change == "pallet" else request.pallet
        return Assign(pallet, w.sink.positions[0], w.agvs["vehicle-0"], request=request)

    opened: list[TransportRequest] = []
    dispatch = Scripted(Trigger.REQUEST_OPENED, answers=[serve])
    w, c = coordinated(Controller(dispatch=dispatch))
    destination: Position | Buffer = w.sink.positions[1] if change == "position" else w.sink
    w.at(1.0, lambda: opened.append(c.request(pallets(w)[1], destination)))
    caught = failure(w)
    assert (caught.kind, caught.diagnosis.slot, caught.diagnosis.rule) == ("invalid_decision", "dispatch", rule)
    assert w.of(MissionConfirmed) == [] and w.of(DecisionApplied) == []
    reasons = [e.reason for e in w.of(RequestClosed)]
    assert reasons == (["cancelled"] if change == "cancelled" else [])


@pytest.mark.parametrize("named", ["none", "other"])
def test_an_assign_of_a_pallet_with_an_open_request_must_name_it(named: str) -> None:
    def assign(view: Any) -> Assign:
        first, second = pallets(w)
        other = None if named == "none" else c.request(second, w.sink)
        return Assign(first, w.sink.positions[0], w.agvs["vehicle-0"], request=other)

    w, c = coordinated(Controller(dispatch=Scripted(Trigger.REQUEST_OPENED, answers=[assign])))
    w.at(1.0, lambda: c.request(pallets(w)[0], w.sink))
    caught = failure(w)
    assert (caught.kind, caught.diagnosis.slot, caught.diagnosis.rule) == (
        "invalid_decision",
        "dispatch",
        "request_mismatch",
    )
    named_id = "no request" if named == "none" else "request-1"
    assert f"pallet-0 has the open request request-0; the Assign names {named_id}" in caught.message
    assert w.of(MissionConfirmed) == [] and w.of(DecisionApplied) == []
    assert c.requests[0].open and pallets(w)[0].request is c.requests[0]
    assert w.sink.positions[0].reserved_by is None and w.source.positions[0].exit_reserved_by is None


def test_requests_refuse_a_pallet_twice_and_cancel_only_open_ones() -> None:
    w, c = coordinated()
    first, second = pallets(w)
    request = c.request(first, w.sink)
    with pytest.raises(ValueError, match="has the open request request-0"):
        c.request(first, w.sink)
    with pytest.raises(TypeError, match="a position or a holder"):
        c.request(second, w.nodes["N1"])  # type: ignore[arg-type]
    assert c.request(second, w.sink.positions[1]).id == "request-1"
    assert c.requests[0] is request and len(c.requests) == 2
    with pytest.raises(ValueError, match="pallet-1 has the open request request-1: cancel it first"):
        remove_pallet(second)
    assert second.holder is w.source.positions[1]  # nothing changed
    c.cancel(c.requests[1])
    remove_pallet(second)
    with pytest.raises(ValueError, match="pallet-1 is not at a position"):
        c.request(second, w.sink)
    c.cancel(request)
    assert first.request is None and not request.open and request.mission is None
    with pytest.raises(ValueError, match="not an open request"):
        c.cancel(request)
    assert [(closed.request, closed.mission, closed.reason) for closed in w.of(RequestClosed)] == [
        ("request-1", None, "cancelled"),
        ("request-0", None, "cancelled"),
    ]


# --- the end of the round ------------------------------------------------------------------------------------------


def test_ready_vehicles_start_at_the_end_of_the_round_and_a_charge_keeps_its_mission_confirmed() -> None:
    w: FleetWorld
    states: list[Any] = []

    def first(view: Any) -> Assign:
        a, b = pallets(w)
        return Assign(a, w.sink.positions[0], w.agvs["vehicle-0"])

    def second(view: Any) -> Assign:
        a, b = pallets(w)
        return Assign(b, w.sink.positions[1], w.agvs["vehicle-1"])

    dispatch = Scripted(Trigger.PALLET_CREATED, answers=[first, second])
    charging = Scripted(Trigger.VEHICLE_READY, answers=[lambda view: Charge(w.agvs["vehicle-0"], w.stations["CS"])])
    w, _ = coordinated(
        Controller(charging=charging, dispatch=dispatch),
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        sides=[("C", 10.0, 5.0, "N2")],
        stations={"CS": ("C", 1)},
        levels={"vehicle-0": 50.0},
    )
    m0 = w.agvs["vehicle-0"]
    w.at(1.0, lambda: states.append((m0.queue[0].state, m0.state)))
    w.env.run()
    at_0 = [e for e in w.replay.events if e.t == 0.0 and isinstance(e, (DecisionApplied, MissionStarted))]
    kinds = [type(e).__name__ for e in at_0]
    assert kinds == ["DecisionApplied", "DecisionApplied", "DecisionApplied", "MissionStarted"]
    assert [e.decision for e in w.of(DecisionApplied)] == ["assign", "assign", "charge"]
    assert [e.slot for e in w.of(DecisionApplied)] == ["dispatch", "dispatch", "charging"]
    started = {e.agv: float(e.t) for e in w.of(MissionStarted)}
    (ended,) = w.of(ChargingEnded)
    assert started == {"vehicle-1": 0.0, "vehicle-0": float(ended.t)}  # the charged vehicle starts when it is ready
    assert states == [(MissionState.CONFIRMED, AGVState.UNLOADED_TRAVEL)]
    assert len(w.of(MissionConcluded)) == 2


def stay_world(controller: Any, vehicles: dict[str, str], answer: Any = None) -> tuple[FleetWorld, Coordinator]:
    rest = Scripted(Trigger.PALLET_CREATED, answers=[] if answer is None else [answer])
    return coordinated(
        Controller(rest=rest),
        vehicles=vehicles,
        agv_type=builder_type(length=0.0),
        controller=controller,
    )


def test_a_stay_on_a_service_node_fails_under_a_controller_of_occupancy() -> None:
    w, c = stay_world(reserving, {"vehicle-0": "WH_B_IN"}, lambda view: Stay(w.agvs["vehicle-0"]))
    agv = w.agvs["vehicle-0"]
    assert c.view.on_service_node(agv) and c.view.standard_target(agv) is not None
    caught = failure(w)
    assert (caught.kind, caught.diagnosis.slot, caught.diagnosis.rule) == (
        "invalid_decision",
        "rest",
        "stay_on_service_node",
    )
    assert caught.diagnosis.decision == "Stay(agv='vehicle-0')"


@pytest.mark.parametrize(
    ("controller", "vehicles"),
    [
        (None, {"vehicle-0": "WH_B_IN"}),  # free flow
        (reserving, {"vehicle-0": "WH_B_IN", "vehicle-1": "N1", "vehicle-2": "N2", "vehicle-3": "N3"}),  # no node
        (reserving, {"vehicle-0": "N2"}),  # not a service node
    ],
)
def test_a_stay_is_applied_under_free_flow_off_a_service_node_or_when_the_search_finds_no_node(
    controller: Any, vehicles: dict[str, str]
) -> None:
    w, _ = stay_world(controller, vehicles, lambda view: Stay(w.agvs["vehicle-0"]))
    w.env.run()
    (applied,) = w.of(DecisionApplied)
    assert (applied.slot, applied.decision, applied.subjects) == ("rest", "stay", ("vehicle-0",))


def test_a_stay_of_a_vehicle_that_is_not_idle_fails() -> None:
    w, _ = stay_world(None, {"vehicle-0": "N1"}, lambda view: Stay(w.agvs["vehicle-0"]))
    w.fleet.send(w.agvs["vehicle-0"], w.nodes["N2"], "rest")
    caught = failure(w)
    assert (caught.diagnosis.slot, caught.diagnosis.rule) == ("rest", "not_idle")


class StayEveryIdle:
    """A rest slot without memory: ``Stay`` for the first idle vehicle that is not on a service node."""

    listens = frozenset({Trigger.VEHICLE_IDLE})

    def decide(self, view: Any) -> Stay | None:
        for agv in view.idle_vehicles():
            if not view.on_service_node(agv):
                return Stay(agv)
        return None


def test_a_rest_slot_without_memory_that_answers_stay_stops_asking() -> None:
    """A four-node line under free flow, one request, and a rest slot that answers ``Stay`` for every idle vehicle not
    on a service node. The vehicle a ``Stay`` was applied for is not idle in the view until the round ends, so the slot
    answers None once it has answered for every idle vehicle, and the round ends: one ``Stay`` at the conclusion, no
    ``stalled`` failure."""
    from simulatte.intralogistics.policies import NearestIdle

    from tests.intralogistics.test_fleet import line, model

    env = Environment()
    m = model(
        env,
        line("WH_A_OUT", "N1", "N2", "WH_B_IN"),
        vehicles={"AGV-1": "N1"},
        controller=Controller(dispatch=NearestIdle(), rest=StayEveryIdle()),
    )
    m.at(0.0, m.request)
    env.run()
    assert env.failure is None
    (concluded,) = m.of(MissionConcluded)
    stays = [(float(e.t), e.subjects) for e in m.of(DecisionApplied) if e.decision == "stay"]
    assert stays == [(float(concluded.t), ("AGV-1",))]
    assert m.coordinator is not None and m.coordinator.view.idle_vehicles() == (m.agvs["AGV-1"],)  # after the round


def test_a_second_round_at_the_same_instant_sees_the_stayed_vehicles_idle_again() -> None:
    """The mark of a ``Stay`` lasts one round: a trigger raised after the first round at 0 (from a settle callback)
    makes a second round at 0, in which the slot without memory answers ``Stay`` once more for each idle vehicle, and
    the run ends."""
    w, c = coordinated(
        Controller(rest=StayEveryIdle()), vehicles={"vehicle-0": "N1", "vehicle-1": "N2"}, activate=False
    )
    for agv in w.agvs.values():
        c.raise_trigger(Trigger.VEHICLE_IDLE, agv)
    raised: list[float] = []

    def again() -> None:
        if not raised:
            raised.append(float(w.env.now))
            c.raise_trigger(Trigger.VEHICLE_IDLE, w.agvs["vehicle-0"])

    w.env.at_settle(again)
    w.env.activate()
    w.env.run()
    stays = [(float(e.t), e.subjects) for e in w.of(DecisionApplied) if e.decision == "stay"]
    assert raised == [0.0]
    assert stays == [(0.0, ("vehicle-0",)), (0.0, ("vehicle-1",))] * 2
    assert c.view.idle_vehicles() == (w.agvs["vehicle-0"], w.agvs["vehicle-1"])


def test_a_vehicle_left_idle_on_a_service_node_fails_the_round_when_the_controller_decides_rest() -> None:
    w, c = coordinated(
        Controller(rest=Scripted(Trigger.VEHICLE_IDLE)), agv_type=builder_type(length=0.0), controller=reserving
    )
    w.fleet.assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])
    caught = failure(w)
    (concluded,) = w.of(MissionConcluded)
    failed = (caught.kind, caught.diagnosis.slot, caught.diagnosis.rule)
    assert failed == ("invalid_decision", "rest", "stay_on_service_node")
    assert caught.diagnosis.time == float(concluded.t)
    assert caught.diagnosis.decision == "Stay(agv='vehicle-0')"
    inputs = dict(caught.diagnosis.inputs or {})
    assert inputs["node"] == "WH_B_IN"
    assert inputs["triggers"] == (  # the round's triggers: the sink filled and emptied, the vehicle idle
        ("position_filled", "WH-B/0"),
        ("position_freed", "WH-B/0"),
        ("vehicle_idle", "vehicle-0"),
    )


@pytest.mark.parametrize("late", [False, True])
def test_a_vehicle_left_idle_at_a_buffer_fails_the_round_whenever_the_buffer_was_built(late: bool) -> None:
    w, c = coordinated(
        Controller(rest=Scripted(Trigger.VEHICLE_IDLE)),
        agv_type=builder_type(length=0.0),
        controller=reserving,
        activate=late,
    )
    buffer = Buffer(env=w.env, name="C", node=w.env.layout.node("N3"), capacity=1)
    w.env.activate()
    w.fleet.assign(pallets(w)[0], buffer.positions[0], w.agvs["vehicle-0"])
    caught = failure(w)
    assert (caught.diagnosis.slot, caught.diagnosis.rule) == ("rest", "stay_on_service_node")
    assert w.agvs["vehicle-0"].current_node == buffer.node and c.view.on_service_node(w.agvs["vehicle-0"])


def test_without_a_rest_slot_a_vehicle_may_stay_on_a_service_node() -> None:
    w, _ = coordinated(Controller(), agv_type=builder_type(length=0.0), controller=reserving)
    w.fleet.assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])
    w.env.run()
    assert w.agvs["vehicle-0"].current_node == w.nodes["WH_B_IN"]


def test_a_joint_controller_may_return_a_list() -> None:
    class Joint(Controller):
        def __init__(self) -> None:
            super().__init__()
            self.asking = "joint"
            self.done = False

        def decide(self, view: Any) -> Iterable[Any]:
            if self.done:
                return []
            self.done = True
            a, b = pallets(w)
            return [
                Assign(a, w.sink.positions[0], w.agvs["vehicle-0"]),
                Assign(b, w.sink.positions[1], w.agvs["vehicle-1"]),
            ]

    w, _ = coordinated(Joint(), vehicles={"vehicle-0": "N1", "vehicle-1": "N2"})
    w.env.run()
    assert [(e.slot, e.decision) for e in w.of(DecisionApplied)] == [("joint", "assign"), ("joint", "assign")]
    assert len(w.of(MissionConcluded)) == 2


def test_one_coordinator_per_environment_and_fleets_join_before_activation() -> None:
    w, c = coordinated(activate=False)
    assert Coordinator.of(w.env) is c and c.fleets == (w.fleet,) and w.fleet._coordinator is c
    with pytest.raises(ValueError, match="one coordinator per environment"):
        Coordinator(env=w.env, fleets=[])
    with pytest.raises(ValueError, match="has joined a coordinator already"):
        c.add(w.fleet)
    with pytest.raises(TypeError, match="a Fleet joins"):
        c.add(object())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="max_round_decisions"):
        Coordinator(env=Environment(), fleets=[], max_round_decisions=0)
    fresh = line_world(activate=False)
    with pytest.raises(ValueError, match="is given twice"):
        Coordinator(env=fresh.env, fleets=[fresh.fleet, fresh.fleet])
    assert Coordinator.of(fresh.env) is None and fresh.fleet._coordinator is None  # nothing changed
    w.env.activate()
    with pytest.raises(RuntimeError, match="before activation"):
        c.add(w.fleet)
    other = line_world()
    with pytest.raises(RuntimeError, match="built before activation"):
        Coordinator(env=other.env, fleets=[])
    assert Coordinator.of(other.env) is None
    assert not placement_defaults("coordinator", explicitly_placed=True).placeable


def test_more_decisions_in_a_round_than_its_bound_stall_the_run() -> None:
    w = line_world(activate=False)
    agv = w.agvs["vehicle-0"]
    Coordinator(env=w.env, fleets=[w.fleet], controller=Controller(rest=Endless(Stay(agv))), max_round_decisions=5)
    w.env.activate()
    caught = failure(w)
    assert caught.kind == "stalled"
    assert dict(caught.diagnosis.detail or {})["decisions"] == 6
    assert len(w.of(DecisionApplied)) == 5


def two_transfers(env_options: dict[str, Any], observe: bool) -> tuple[Environment, dict[str, Any]]:
    """Two requests served by a dispatch slot, with or without every subscriber."""

    def serve(view: Any) -> Assign | None:
        idle = view.idle_vehicles()
        for request in view.requests():
            free = view.first_free(request.destination)
            if idle and free is not None:
                return Assign(request.pallet, free, idle[0], request=request)
        return None

    dispatch = Scripted(Trigger.REQUEST_OPENED, Trigger.VEHICLE_IDLE, answers=[serve] * 6)
    w = line_world(activate=False, observed=observe, vehicles={"vehicle-0": "N1", "vehicle-1": "N2"})
    if env_options.get("digest"):
        w.env.enable_digest()
    if observe:
        w.env.bus.subscribe(lambda event: None, "*")
    c = Coordinator(env=w.env, fleets=[w.fleet], controller=Controller(dispatch=dispatch))
    for pallet in pallets(w):
        c.request(pallet, w.sink)
    w.env.run()
    assert c.requests == ()
    return w.env, w.env.entities.snapshot()


def test_a_run_without_subscribers_has_the_digest_and_the_state_of_the_observed_run() -> None:
    bare_env, bare = two_transfers({}, observe=False)
    digest_env, _ = two_transfers({"digest": True}, observe=False)
    observed_env, observed = two_transfers({"digest": True}, observe=True)
    assert bare == observed
    assert digest_env.fingerprint().digest == observed_env.fingerprint().digest
    assert bare_env.now == observed_env.now


# --- hooks of a layer above ----------------------------------------------------------------------------------------


def test_before_round_is_called_once_per_round_before_the_first_decide() -> None:
    log: list[tuple[str, float]] = []

    class Logging(Counting):
        def decide(self, view: Any) -> Iterable[Any]:
            log.append(("decide", view.now))
            return ()

    class Before(Coordinator):
        def before_round(self) -> None:
            log.append(("before", float(self.env.now)))

    w, c = coordinated(Logging(), coordinator=Before)
    for time in (1.0, 2.0):
        w.env.timeout(time)
    w.at(3.0, lambda: c.request(pallets(w)[0], w.sink))
    w.env.run()
    assert log == [("before", 0.0), ("decide", 0.0), ("before", 3.0), ("decide", 3.0)]


def test_apply_and_inputs_may_be_extended() -> None:
    class Checked(Coordinator):
        def apply(self, item: object) -> tuple[str, ...]:
            return (*super().apply(item), "checked")

        def inputs(self, item: object) -> dict[str, Any]:
            return {**super().inputs(item), "rule_id": "custom_check"}

    dispatch = Scripted(Trigger.PALLET_CREATED)
    w, _ = coordinated(Controller(dispatch=dispatch), coordinator=Checked)
    decision = Assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])
    dispatch.answers.extend([decision, decision])
    caught = failure(w)
    (applied,) = w.of(DecisionApplied)
    assert applied.subjects == ("mission-0", "vehicle-0", "pallet-0", "WH-B/0", "checked")
    assert dict(caught.diagnosis.inputs or {})["rule_id"] == "custom_check"


def test_a_trigger_of_another_strenum_is_raised_and_listened_to() -> None:
    plant = Scripted(Plant.ORDER_RELEASED)
    library = Scripted(Trigger.REQUEST_OPENED)
    w, c = coordinated(Controller(dispatch=plant, rest=library))

    lines = ["line-1"]  # a subject that cannot be hashed is told apart by its identity

    def release() -> None:
        c.raise_trigger(Plant.ORDER_RELEASED, "order-1")
        c.raise_trigger(Plant.REQUEST_OPENED, "order-1")
        c.raise_trigger(Plant.ORDER_RELEASED, "order-1")  # once per round
        c.raise_trigger(Plant.ORDER_RELEASED, lines)
        c.raise_trigger(Plant.ORDER_RELEASED, lines)

    w.at(2.0, release)
    w.env.run()
    raised = ((Plant.ORDER_RELEASED, "order-1"), (Plant.REQUEST_OPENED, "order-1"), (Plant.ORDER_RELEASED, lines))
    assert plant.asked == [(2.0, raised)]
    assert library.asked == []  # equal values, another enum
    with pytest.raises(TypeError, match="StrEnum member"):
        c.raise_trigger("order_released")  # type: ignore[arg-type]


def test_an_invalid_decision_with_a_slot_names_that_slot() -> None:
    class Helper(MissionRules):
        def check_assign(self, fleet: Fleet, pallet: Pallet, destination: Position, agv: AGV, after: Any) -> None:
            raise InvalidDecision("round_test_refused", "the helper refuses", slot="helper")

    dispatch = Scripted(
        Trigger.PALLET_CREATED, answers=[lambda view: Assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])]
    )
    w, _ = coordinated(Controller(dispatch=dispatch), rules=Helper())
    caught = failure(w)
    assert (caught.diagnosis.slot, caught.diagnosis.rule) == ("helper", "round_test_refused")


def test_register_rules_adds_names_once_and_an_unregistered_rule_is_a_value_error() -> None:
    register_rules(["round_test_added"])
    registered = control.RULES
    assert "round_test_added" in registered
    register_rules(["round_test_added"])
    assert control.RULES == registered

    class Unregistered(MissionRules):
        def check_assign(self, fleet: Fleet, pallet: Pallet, destination: Position, agv: AGV, after: Any) -> str:
            return "round_test_never_registered"

    w = line_world(rules=Unregistered())
    with pytest.raises(ValueError, match="'round_test_never_registered' is not registered"):
        w.fleet.assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])


# --- wake-ups and settle passes ------------------------------------------------------------------------------------


def test_a_request_opened_before_the_run_on_an_empty_queue_gets_its_round_at_0() -> None:
    dispatch = Scripted(Trigger.REQUEST_OPENED)
    w, c = coordinated(Controller(dispatch=dispatch))
    w.env.run()
    assert w.env.peek() == math.inf and dispatch.asked == []
    request = c.request(pallets(w)[0], w.sink)
    w.env.run()
    assert dispatch.asked == [(0.0, ((Trigger.REQUEST_OPENED, request),))]


def test_a_request_opened_before_activation_is_raised_at_0_with_the_pallets() -> None:
    dispatch = Scripted(Trigger.REQUEST_OPENED)
    opened: list[TransportRequest] = []

    def before(w: FleetWorld) -> None:
        coordinator = Coordinator.of(w.env)
        assert coordinator is not None
        opened.append(coordinator.request(pallets(w)[0], w.sink))

    w, _ = coordinated(Controller(dispatch=dispatch), before=before)
    w.env.run()
    first, second = pallets(w)
    assert dispatch.asked == [
        (
            0.0,
            (
                (Trigger.REQUEST_OPENED, opened[0]),
                (Trigger.PALLET_CREATED, first),
                (Trigger.PALLET_CREATED, second),
            ),
        )
    ]


@pytest.mark.parametrize("raising", [False, True])
def test_a_trigger_raised_inside_a_step_adds_no_settle_pass(raising: bool) -> None:
    joint = Counting()
    w, c = coordinated(joint)
    passes = settle_log(w.env)
    w.at(1.0, lambda: c.raise_trigger(Plant.ORDER_RELEASED) if raising else None)
    w.env.run()
    assert passes.count(1.0) == 1
    assert joint.calls == ([0.0, 1.0] if raising else [0.0])


def test_a_trigger_raised_by_a_later_settle_callback_gets_a_second_pass() -> None:
    joint = Counting()
    w, c = coordinated(joint)
    raised: list[float] = []

    def later() -> None:
        if w.env.now == 1.0 and not raised:
            raised.append(1.0)
            c.raise_trigger(Plant.ORDER_RELEASED)

    w.env.at_settle(later)
    passes = settle_log(w.env)
    w.env.timeout(1.0)
    w.env.run()
    assert passes.count(1.0) == 2
    assert joint.calls == [0.0, 1.0]


def test_a_settle_callback_that_raises_at_every_pass_stalls_at_the_settle_limit() -> None:
    w = line_world(activate=False)
    w.env.settle_limit = 5
    c = Coordinator(env=w.env, fleets=[w.fleet], controller=Counting())
    w.env.at_settle(lambda: c.raise_trigger(Plant.ORDER_RELEASED))
    w.env.activate()
    caught = failure(w)
    detail = dict(caught.diagnosis.detail or {})
    assert (caught.kind, detail["passes"], detail["coordinator"]) == ("stalled", 6, c.id)


def test_after_a_run_until_an_event_the_decisions_of_its_instant_wait_for_the_run_to_go_on() -> None:
    def serve(view: Any) -> Assign:
        (request,) = view.requests()
        return Assign(request.pallet, w.sink.positions[0], w.agvs["vehicle-0"], request=request)

    dispatch = Scripted(Trigger.REQUEST_OPENED, answers=[serve])
    w, c = coordinated(Controller(dispatch=dispatch))
    stop = w.env.event()

    def at_two() -> None:
        stop.succeed()
        c.request(pallets(w)[0], w.sink)

    w.at(2.0, at_two)
    w.env.run(until=stop)
    assert (w.env.now, dispatch.asked, len(c.requests)) == (2.0, [], 1)
    w.env.run(until=3.0)
    assert set(dispatch.times) == {2.0}  # asked until it answers None, then once more after the call that applied
    (closed,) = w.of(RequestClosed)
    assert float(closed.t) == 2.0


@pytest.mark.parametrize("until", ["event", "process"])
def test_after_a_run_until_an_event_processed_after_the_wake_up_the_decisions_come_at_its_instant(until: str) -> None:
    """The request is opened before the stop event succeeds (or by the last act of the process the run waits for):
    the wake-up is processed before the stop, and SimPy 4.1.2 processes the stop event again when the run goes on, so
    a pass follows at the stop instant. In the ``event`` variant the stop is the last event of the instant (it succeeds
    from the callback of a timeout of 0 made after the request): were it succeeded by the process itself, the end of
    the process would be processed after it on the way on and would give the pass whether or not the stop came again."""

    def serve(view: Any) -> Assign:
        (request,) = view.requests()
        return Assign(request.pallet, w.sink.positions[0], w.agvs["vehicle-0"], request=request)

    dispatch = Scripted(Trigger.REQUEST_OPENED, answers=[serve])
    w, c = coordinated(Controller(dispatch=dispatch))
    stop = w.env.event()

    def at_two() -> Any:
        yield w.env.timeout(2.0)
        c.request(pallets(w)[0], w.sink)
        if until == "event":
            after_the_wake_up = w.env.timeout(0)
            after_the_wake_up.callbacks.append(lambda _: stop.succeed())

    process = w.env.process(at_two())
    w.env.run(until=stop if until == "event" else process)
    assert (w.env.now, dispatch.asked, len(c.requests)) == (2.0, [], 1)
    w.env.run(until=3.0)
    assert set(dispatch.times) == {2.0}
    (closed,) = w.of(RequestClosed)
    assert float(closed.t) == 2.0


def test_a_round_whose_second_answer_is_invalid_applies_the_first_only_and_no_pass_follows() -> None:
    def invalid(view: Any) -> Assign:
        return Assign(pallets(w)[0], w.sink.positions[1], w.agvs["vehicle-0"])

    dispatch = Scripted(
        Trigger.PALLET_CREATED,
        answers=[lambda view: Assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"]), invalid],
    )
    w, _ = coordinated(Controller(dispatch=dispatch))
    passes = settle_log(w.env)
    caught = failure(w)
    assert caught.diagnosis.rule == "pallet_taken"
    assert len(w.of(DecisionApplied)) == 1 and len(w.of(RunFailed)) == 1
    assert passes == []  # the later callback of the failing pass did not run
    with pytest.raises(RunFailure):
        w.env.run()
    assert passes == []


# --- the other decisions and their failures ------------------------------------------------------------------------


def test_a_controller_with_a_rest_slot_decides_rest() -> None:
    controller = Controller(dispatch=Scripted(Trigger.REQUEST_OPENED), rest=Scripted(Plant.ORDER_RELEASED))
    assert controller.decides_rest and not Controller().decides_rest


def test_a_mission_assigned_to_a_vehicle_on_a_rest_move_starts_once_where_it_stops() -> None:
    stops: list[Node] = []

    def assign(view: Any) -> Assign:
        agv = w.agvs["vehicle-0"]
        stops.append(view.node(agv))
        assert view.moving_vehicles() == (agv,)
        return Assign(pallets(w)[0], w.sink.positions[0], agv)

    w, c = coordinated(Controller(dispatch=Scripted(Trigger.REQUEST_OPENED, answers=[assign])))
    w.fleet.send(w.agvs["vehicle-0"], w.nodes["N3"], "rest")
    w.at(1.0, lambda: c.request(pallets(w)[1], w.sink))
    w.env.run()
    (started,) = w.of(MissionStarted)
    assert started.mission == "mission-0" and float(started.t) > 1.0
    travels = [e.origin for e in w.of(AgvRouted, agv="vehicle-0") if e.reason == "travel"]
    assert travels[0] == stops[0].id  # the mission's first travel starts where the view said the move would stop
    assert len(w.of(MissionConcluded)) == 1


def test_revoke_replace_and_send_are_applied_by_the_round() -> None:
    class Script(Controller):
        def __init__(self) -> None:
            super().__init__()
            self.asking = "script"
            self.calls = 0

        def decide(self, view: Any) -> Iterable[Any]:
            self.calls += 1
            agv = w.agvs["vehicle-0"]
            first, second = pallets(w)
            if self.calls == 1:
                yield Assign(first, w.sink.positions[0], agv)
                (mission,) = view.queue(agv)
                yield ReplacePallet(mission, second)
                yield Revoke(mission)
                yield Send(agv, w.nodes["SIDE"], "rest")

    w, _ = coordinated(Script(), sides=[("SIDE", 5.0, 5.0, "N1")])
    w.env.run()
    applied = [(e.decision, e.subjects) for e in w.of(DecisionApplied)]
    assert applied == [
        ("assign", ("mission-0", "vehicle-0", "pallet-0", "WH-B/0")),
        ("replace_pallet", ("mission-0", "pallet-1")),
        ("revoke", ("mission-0", "vehicle-0")),
        ("send", ("vehicle-0", "SIDE")),
    ]
    assert w.of(MissionStarted) == [] and w.agvs["vehicle-0"].current_node == w.nodes["SIDE"]


def revoking_world(missions: int) -> tuple[FleetWorld, Coordinator, list[Mission], Scripted]:
    """``vehicle-0`` on ``N1`` under ``ReservationController`` with `missions` queued missions, one after the other,
    from the source (capacity 3) to the sink and to ``WH-C`` on ``R``, a side node beside ``N3``; the dispatch slot
    revokes the second mission in the round in which the vehicle is ready for it, and ``StayInPlace`` is the rest
    slot."""

    def revoke(view: Any) -> Any:
        agv = w.agvs["vehicle-0"]
        head = view.queue(agv)[0]
        assert head is queued[1] and agv in view.ready_vehicles()
        return Revoke(head)

    dispatch = Scripted(Trigger.VEHICLE_READY, answers=[None, revoke])
    rest = Scripted(Trigger.VEHICLE_IDLE, answers=[lambda view: StayInPlace().decide(view)])
    w, c = coordinated(
        Controller(dispatch=dispatch, rest=rest),
        agv_type=builder_type(length=1.0),
        sides=[("R", 15.0, 5.0, "N3")],
        holders=lambda env, ref: {"WH-C": Buffer(env=env, name="WH-C", node=ref("R"), capacity=2)},
        controller=reserving,
        source_capacity=3,
    )
    agv = w.agvs["vehicle-0"]
    places = [w.sink.positions[0], w.sink.positions[1], w.holders["WH-C"].positions[0]]
    queued: list[Mission] = []
    for index in range(missions):
        after = queued[-1] if queued else None
        queued.append(w.fleet.assign(pallets(w)[index], places[index], agv, after))
    return w, c, queued, rest


def test_revoking_the_next_mission_of_a_ready_vehicle_raises_it_idle() -> None:
    """``vehicle-0`` concludes ``mission-0`` on ``WH_B_IN`` and is ready for ``mission-1``, which the dispatch slot
    revokes in that round. Its queue is empty and nothing is in progress: it is raised ``VEHICLE_IDLE``, so the rest
    slot is asked in the same round and moves it off the sink's node (with no trigger it would stay there)."""
    w, c, (first, second), rest = revoking_world(2)
    w.env.run()
    agv = w.agvs["vehicle-0"]
    end = first.concluded_at
    assert second.state is MissionState.REVOKED and end is not None
    assert rest.asked and rest.asked[0][0] == end
    assert (Trigger.VEHICLE_IDLE, agv) in rest.asked[0][1]
    (send,) = [e for e in w.of(DecisionApplied) if e.slot == "rest"]
    assert (float(send.t), send.decision) == (end, "send")
    assert agv.current_node not in w.fleet.service_nodes and agv.state is AGVState.IDLE


def test_revoking_the_next_mission_of_a_ready_vehicle_with_a_follower_raises_it_ready() -> None:
    """The follower of the revoked mission is now the head of the queue: the vehicle is raised ``VEHICLE_READY`` and
    starts it at the end of the round, at the instant ``mission-0`` concluded."""
    w, c, (first, second, third), rest = revoking_world(3)
    w.env.run()
    assert second.state is MissionState.REVOKED and third.after is first
    started = {e.mission: float(e.t) for e in w.of(MissionStarted)}
    assert started == {first.id: 0.0, third.id: first.concluded_at}
    assert third.state is MissionState.CONCLUDED and rest.asked != []


def test_a_replace_pallet_naming_a_pallet_with_an_open_request_fails() -> None:
    """``ReplacePallet`` gets the refusal of ``Assign``: a pallet with an open request is refused with
    ``request_mismatch`` and nothing changes (were the replacement applied, the sink's removal of the pallet
    would raise ``ValueError`` at the drop-off)."""

    class Script(Controller):
        def __init__(self) -> None:
            super().__init__()
            self.asking = "script"
            self.calls = 0

        def decide(self, view: Any) -> Iterable[Any]:
            self.calls += 1
            first, second = pallets(w)
            if self.calls == 1:
                yield Assign(first, w.sink.positions[0], w.agvs["vehicle-0"])
                (mission,) = view.queue(w.agvs["vehicle-0"])
                yield ReplacePallet(mission, second)

    w, c = coordinated(Script())
    request = c.request(pallets(w)[1], w.sink)
    caught = failure(w)
    assert (caught.kind, caught.diagnosis.slot, caught.diagnosis.rule) == (
        "invalid_decision",
        "script",
        "request_mismatch",
    )
    assert "pallet-1 has the open request request-0" in caught.message
    (mission,) = w.agvs["vehicle-0"].queue
    assert mission.pallet is pallets(w)[0] and w.source.positions[0].exit_reserved_by is mission
    assert w.source.positions[1].exit_reserved_by is None and request.open and pallets(w)[1].request is request


def test_an_item_that_is_not_a_decision_is_a_type_error() -> None:
    class Nonsense(Counting):
        def decide(self, view: Any) -> Iterable[Any]:
            self.calls.append(view.now)
            return ["nonsense"] if len(self.calls) == 1 else []

    joint = Nonsense()
    w, c = coordinated(joint)
    with pytest.raises(TypeError, match="'nonsense' is not a decision"):
        w.env.run()
    c.raise_trigger(Plant.ORDER_RELEASED)  # the coordinator still wakes: its round is over
    w.env.run()
    assert joint.calls == [0.0, 0.0]


def test_a_revoke_of_a_started_mission_names_the_mission_in_the_diagnosis() -> None:
    def revoke(view: Any) -> Any:
        mission = w.agvs["vehicle-0"].mission
        assert mission is not None
        return Revoke(mission)

    dispatch = Scripted(
        Trigger.PALLET_CREATED, answers=[lambda view: Assign(pallets(w)[0], w.sink.positions[0], w.agvs["vehicle-0"])]
    )
    w, c = coordinated(Controller(dispatch=dispatch, rest=Scripted(Plant.ORDER_RELEASED, answers=[revoke])))
    w.at(1.0, lambda: c.raise_trigger(Plant.ORDER_RELEASED))
    caught = failure(w)
    diagnosis = caught.diagnosis
    assert (diagnosis.slot, diagnosis.rule, diagnosis.time) == ("rest", "mission_started", 1.0)
    assert (diagnosis.missions, diagnosis.vehicles, diagnosis.positions) == (("mission-0",), ("vehicle-0",), ())
    inputs = dict(diagnosis.inputs or {})
    assert (inputs["mission"], inputs["vehicle"], inputs["state"], inputs["pallet"], inputs["destination"]) == (
        "mission-0",
        "vehicle-0",
        "UNLOADED_TRAVEL",
        "pallet-0",
        "WH-B/0",
    )
    assert diagnosis.decision == "Revoke(mission='mission-0')"


@pytest.mark.parametrize(
    ("decision", "rule", "key", "value"),
    [
        (lambda w: Send(w.agvs["vehicle-0"], w.nodes["N1"]), "same_node", "target", "N1"),
        (lambda w: Charge(w.agvs["vehicle-0"], w.stations["CS"]), "level_reached", "station", "CS"),
        (lambda w: Assign(pallets(w)[0], w.sink.positions[0], w.agvs["stray"]), "unknown_vehicle", "vehicle", "stray"),
        (lambda w: Revoke(foreign_mission()), "unknown_mission", "mission", "mission-0"),
    ],
    ids=["send", "charge", "stray", "foreign"],
)
def test_the_inputs_of_a_refused_decision(
    decision: Callable[[FleetWorld], Any], rule: str, key: str, value: str
) -> None:
    w, _ = coordinated(
        Controller(rest=Scripted(Trigger.PALLET_CREATED, answers=[lambda view: decision(w)])),
        strays={"stray": "N3"},
        sides=[("C", 10.0, 5.0, "N2")],
        stations={"CS": ("C", 1)},
    )
    caught = failure(w)
    assert (caught.diagnosis.rule, dict(caught.diagnosis.inputs or {})[key]) == (rule, value)


def foreign_mission() -> Mission:
    """A mission of a fleet of another environment."""
    other = line_world()
    pallet = other.source.positions[0].pallet
    assert pallet is not None
    return other.fleet.assign(pallet, other.sink.positions[0], other.agvs["vehicle-0"])


def test_an_invalid_decision_raised_while_a_slot_is_asked_fails_the_run() -> None:
    class Asking(Counting):
        def decide(self, view: Any) -> Iterable[Any]:
            raise InvalidDecision("round_test_refused", "no slot is free", slot="storage")
            yield  # a generator

    w, _ = coordinated(Asking())
    caught = failure(w)
    diagnosis = caught.diagnosis
    assert (diagnosis.slot, diagnosis.rule, diagnosis.decision) == ("storage", "round_test_refused", None)
    assert set(dict(diagnosis.inputs or {})) == {"triggers"}


def test_make_way_refuses_a_vehicle_of_no_fleet_of_the_coordinator() -> None:
    w, c = coordinated(strays={"stray": "N3"}, sides=[("SIDE", 5.0, 5.0, "N1")])
    assert c.make_way(w.agvs["stray"], w.nodes["N2"]) is False


# --- make way: the rules of Coordinator.make_way for a vehicle with decided work ------------------------------------


@dataclass
class Ways:
    """A world of make-way moves: one fleet of all the vehicles and its coordinator."""

    env: Environment
    fleet: Fleet
    coordinator: Coordinator
    nodes: dict[str, Node]
    agvs: dict[str, AGV]
    buffers: dict[str, Buffer]
    areas: dict[str, ParkingArea]
    replay: FullReplay

    @property
    def controller(self) -> Any:
        return self.fleet.traffic_controller

    def routed(self, agv: str) -> list[tuple[str, str, str]]:
        return [(e.reason, e.origin, e.destination) for e in self.replay.of(AgvRouted) if e.agv == agv]


def ways(
    shape: Callable[[Environment], Declared],
    agvs: dict[str, str],
    *,
    sources: dict[str, str] | None = None,
    sinks: dict[str, str] | None = None,
    parking: dict[str, tuple[str, int]] | None = None,
    traffic: Callable[[Environment, Any], Any] | None = None,
    coordinator: type[Coordinator] = Coordinator,
    agv_type: AGVType | None = None,
    **options: Any,
) -> Ways:
    """An activated world: `shape` declares the graph, `agvs` maps each vehicle to its start node, `sources` and
    `sinks` put a buffer of one position on a node (a source holds a pallet), `parking` maps parking areas to ``(node,
    capacity)``, `traffic` builds the traffic controller (default a ``ReservationController`` with `options`)."""
    env = Environment(debug=True)
    declared = shape(env)
    controller = (
        ReservationController(env=env, graph=declared.graph, **options)
        if traffic is None
        else traffic(env, declared.graph)
    )
    kind = agv_type or vehicle()
    vehicles = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=declared.ref(start)) for name, start in agvs.items()
    }
    replay = FullReplay(env, from_snapshot=True)
    PalletInvariants(env)
    buffers = {
        name: Buffer(env=env, name=name, node=declared.ref(node), capacity=1, source=[SKU_A], pick_time=1.0)
        for name, node in (sources or {}).items()
    }
    buffers.update(
        {
            name: Buffer(env=env, name=name, node=declared.ref(node), capacity=1, sink=True, put_time=1.0)
            for name, node in (sinks or {}).items()
        }
    )
    areas = {
        name: ParkingArea(env=env, name=name, node=declared.ref(node), capacity=size)
        for name, (node, size) in (parking or {}).items()
    }
    fleet = Fleet(
        env=env,
        graph=declared.graph,
        vehicles=list(vehicles.values()),
        parking_areas=list(areas.values()),
        traffic_controller=controller,
    )
    made = coordinator(env=env, fleets=[fleet])
    if isinstance(controller, ReservationController):
        TrafficInvariants(env, controller)
    env.activate()
    nodes = {node.id: node for node in declared.canonical_graph().nodes}
    return Ways(env, fleet, made, nodes, vehicles, buffers, areas, replay)


def travel(w: Ways, name: str, goal: str) -> Any:
    """A travel of `name` to `goal` by the fleet's travel executor, outside any mission (as ``_travel`` of
    ``test_idle_traffic``)."""
    agv = w.agvs[name]
    agv.transition_to(AGVState.UNLOADED_TRAVEL)
    yield from w.fleet.executor.travels.travel(agv, w.nodes[goal], loaded=False)
    agv.transition_to(AGVState.IDLE)


def chain() -> Ways:
    """The world of the chain test of ``test_idle_traffic``, run until X made way from A to B."""
    zones = {"Z1": {"members": ["A1", "A"], "capacity": 2}, "Z2": {"members": ["B", "B1"], "capacity": 2}}
    w = ways(
        lambda env: build(
            env,
            [("P1", 0, 0), ("A1", 10, 0), ("A", 20, 0), ("B", 30, 0), ("B1", 40, 0), ("P2", 50, 0)],
            [("P1", "A1"), ("A1", "A"), ("A", "B"), ("B", "B1"), ("B1", "P2")],
            zones=zones,
        ),
        {"X": "A", "S1": "A1", "S2": "B1", "W1": "P1", "W2": "P2"},
        sources={"WP1": "P1"},
        sinks={"WP2": "P2"},
        derive_corridors=False,
        hold_back_dead_ends=False,
    )
    for name in ("S1", "S2"):
        w.agvs[name].transition_to(AGVState.SERVICE)
    w.env.process(travel(w, "W1", "A1"))
    w.env.process(travel(w, "W2", "B1"))
    w.env.run()
    return w


def test_no_make_way_move_starts_from_a_node_the_chain_left() -> None:
    """X, sent back to A by its rest slot's decision, blocks W1's wait there: it is not moved again from A."""
    w = chain()
    c, x = w.coordinator, w.agvs["X"]
    w.fleet.send(x, w.nodes["A"], "rest")
    w.env.run()
    assert w.routed("X") == [("make_way", "A", "B"), ("rest", "B", "A")]
    assert w.agvs["W1"] in w.controller.view.waiting_on(x)
    assert c.make_way(x) is False and x in c._chains
    assert w.routed("X")[-1] == ("rest", "B", "A")  # the controller's call at its arrival did not move it either


def test_a_make_way_move_to_a_parking_node_reserves_a_place() -> None:
    w = ways(t_layout, {"A": "C1", "B": "C2"}, parking={"PA": ("PARK", 1)})
    area = w.areas["PA"]
    assert w.coordinator.make_way(w.agvs["A"], w.nodes["PARK"]) is True
    assert area.reserved == (w.agvs["A"],)
    assert w.coordinator.make_way(w.agvs["B"], w.nodes["PARK"]) is False  # every place is taken or reserved
    w.env.run()
    assert area.parked == (w.agvs["A"],)


@pytest.mark.parametrize(("policy", "asked"), [(WaitOnly, []), (StandardTrafficPolicy, ["A"])])
def test_stay_idle_skips_the_make_way_call(policy: type, asked: list[str]) -> None:
    """Idle A on M blocks B's travel from S to D: the coordinator is asked to make way only when the policy names no
    ``StayIdle()``; otherwise the wait is reported stuck."""
    calls: list[str] = []

    class Asked(Coordinator):
        def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Any = ()) -> bool:
            calls.append(agv.id)
            return super().make_way(agv, target, concerned=concerned)

    w = ways(
        lambda env: build(
            env,
            [("S", 0, 0), ("M", 10, 0), ("D", 20, 0), ("SIDE", 10, 10)],
            [("S", "M"), ("M", "D"), ("M", "SIDE")],
        ),
        {"A": "M", "B": "S"},
        coordinator=Asked,
        policy=policy(),
    )
    w.env.process(travel(w, "B", "D"))
    w.env.run()
    assert calls == asked
    stuck = [e.agv for e in w.replay.of(TrafficWaitStuck)]
    assert stuck == ([] if asked else ["B"])


def test_a_vehicle_waiting_to_charge_makes_way_and_others_that_are_not_idle_do_not() -> None:
    """The exception to the refusal of a vehicle that is not idle: a queued charge request, standing still."""
    w = line_world(
        activate=False,
        vehicles={"vehicle-0": "N1", "vehicle-1": "N3", "vehicle-2": "WH_A_OUT"},
        sides=[("C", 10.0, 5.0, "N2"), ("SIDE", 5.0, 5.0, "N1")],
        stations={"CS": ("C", 1)},
        levels={"vehicle-0": 50.0, "vehicle-1": 50.0},
    )
    c = Coordinator(env=w.env, fleets=[w.fleet])
    w.env.activate()
    v0, v1 = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    station = w.stations["CS"]
    w.fleet.charge(v1, station)  # takes the place
    w.fleet.charge(v0, station)  # queued, standing on N1
    assert v0.state is AGVState.CHARGING_WAIT and v1.state is AGVState.UNLOADED_TRAVEL
    assert c.make_way(v1, w.nodes["N2"]) is False  # travelling to charge
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    w.fleet.assign(pallet, w.sink.positions[0], w.agvs["vehicle-2"])
    assert c.make_way(w.agvs["vehicle-2"], w.nodes["N1"]) is False  # ready: its mission starts at the round
    assert c.make_way(v0, w.nodes["SIDE"]) is True
    w.env.run(until=1.0)
    assert [(e.reason, e.destination) for e in w.of(AgvRouted, agv="vehicle-0")] == [("make_way", "SIDE")]


# --- a vehicle in its retry delay may be moved out of the way ---------------------------------------------------------


def head_on(retry_after: float) -> tuple[FleetWorld, Coordinator, list[Mission]]:
    """A head-on pair under ``ReservationController`` and ``StandardTrafficPolicy`` without resolutions:
    ``vehicle-0`` picks up on ``WH_A_OUT`` and carries its pallet east to the sink, ``vehicle-1`` leaves ``WH_B_IN`` for
    the other pallet; ``SIDE``, beside ``N3``, is a node to make way to. The give-up's retry delay is `retry_after`."""
    policy = StandardTrafficPolicy(max_resolutions=0, retry_after=retry_after)
    w, c = coordinated(
        Controller(),
        vehicles={"vehicle-0": "WH_A_OUT", "vehicle-1": "WH_B_IN"},
        agv_type=builder_type(length=0.0),
        sides=[("SIDE", 15.0, 5.0, "N3")],
        controller=lambda env, graph: ReservationController(env=env, graph=graph, policy=policy),
    )
    first, second = pallets(w)
    missions = [
        w.fleet.assign(first, w.sink.positions[0], w.agvs["vehicle-0"]),
        w.fleet.assign(second, w.sink.positions[1], w.agvs["vehicle-1"]),
    ]
    return w, c, missions


@pytest.mark.parametrize(
    ("retry_after", "after_move"),
    [
        (1.0, [(16.0, "UNLOADED_TRAVEL", "IDLE")]),  # the delay ended during the move: ready where it ends
        (20.0, [(16.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"), (29.0, "TRAFFIC_WAIT", "IDLE")]),  # a wait again
    ],
    ids=["move-outlasts", "delay-outlasts"],
)
def test_a_head_on_pair_is_resolved_by_moving_the_vehicle_that_gave_up(retry_after: float, after_move: Any) -> None:
    """At the deadlock (9.0) the unloaded ``vehicle-1`` gives up on ``WH_B_IN``; standing out its delay, it blocks the
    loaded ``vehicle-0`` and is made way to ``SIDE`` at once (the move ends at 16.0), as an idle vehicle of a head-on
    pair is. The pair is resolved and both missions conclude, with no deadlock failure (a vehicle that could not be
    moved would fail the run with ``deadlock``). The delay keeps running during the move; the vehicle is ready, and
    restarts its mission, when both are over."""
    w, c, (loaded, unloaded) = head_on(retry_after)
    w.env.run()
    (returned,) = [e for e in w.of(MissionStateChanged) if e.reason == "gave_up"]
    assert (float(returned.t), returned.agv) == (9.0, "vehicle-1")
    assert (9.0, "make_way", "WH_B_IN", "SIDE") in [
        (float(e.t), e.reason, e.origin, e.destination) for e in w.of(AgvRouted, agv="vehicle-1")
    ]
    expected = [
        (9.0, "TRAFFIC_WAIT", "UNLOADED_TRAVEL"),  # its wait ended by the deadlock's give-up
        (9.0, "UNLOADED_TRAVEL", "TRAFFIC_WAIT"),  # the retry delay
        (9.0, "TRAFFIC_WAIT", "UNLOADED_TRAVEL"),  # made way
        *after_move,
        (after_move[-1][0], "IDLE", "UNLOADED_TRAVEL"),
    ]
    assert w.states("vehicle-1")[2 : 2 + len(expected)] == expected
    restarted = after_move[-1][0]
    assert [float(e.t) for e in w.of(MissionStarted, agv="vehicle-1")] == [0.0, restarted]
    assert loaded.state is unloaded.state is MissionState.CONCLUDED and unloaded.give_ups == 1
    assert w.of(TrafficDeadlock) and not w.of(RunFailed)


def test_a_ready_vehicle_queued_to_charge_is_made_way_and_moved_off_a_service_node() -> None:
    """The queued charge request whatever the queue: ``vehicle-1`` on ``WH_B_IN`` gets a mission and, ready, a
    charge at the full station ``CS`` (``vehicle-0`` charges there): queued in ``CHARGING_WAIT`` with its mission
    confirmed. ``StayInPlace`` moves it off the sink's node (the move off a service node of the stock rest slots,
    without a parking place), and the coordinator may move it out of the way; once ``vehicle-0`` has charged and left,
    it charges and then carries its pallet."""

    def build(rest: Any) -> tuple[FleetWorld, Coordinator]:
        w, c = coordinated(
            Controller(rest=rest),
            vehicles={"vehicle-0": "C", "vehicle-1": "WH_B_IN"},
            levels={"vehicle-0": 20.0, "vehicle-1": 50.0},
            sides=[("C", 10.0, 5.0, "N2"), ("R", 15.0, 5.0, "N3")],
            stations={"CS": ("C", 1)},
            agv_type=builder_type(length=0.0),
            controller=reserving,
        )
        v0, v1 = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
        w.fleet.charge(v0, w.stations["CS"])
        mission = w.fleet.assign(pallets(w)[0], w.sink.positions[0], v1)
        w.fleet.charge(v1, w.stations["CS"])
        assert v1.state is AGVState.CHARGING_WAIT and w.fleet.queue(v1) == (mission,)
        return w, c

    w, c = build(None)
    v1 = w.agvs["vehicle-1"]
    assert c.make_way(v1, w.nodes["R"]) is True
    w.env.run(until=1.0)
    assert [(e.reason, e.destination) for e in w.of(AgvRouted, agv="vehicle-1")] == [("make_way", "R")]

    w, c = build(StayInPlace())
    w.env.run()
    v1 = w.agvs["vehicle-1"]
    (first,) = [e for e in w.of(DecisionApplied) if e.slot == "rest" and e.subjects[0] == "vehicle-1"][:1]
    assert float(first.t) == 0.0 and w.nodes[first.subjects[1]] not in w.fleet.service_nodes
    assert all(area.node.id != first.subjects[1] for area in w.areas.values())
    (concluded,) = w.of(MissionConcluded)
    started = [e.agv for e in w.of(ChargingStarted)]
    assert concluded.agv == "vehicle-1" and started == ["vehicle-0", "vehicle-1"]


# --- the give-ups of rest and make-way moves count against the policy's bound -----------------------------------------


class Shuttle:
    """A rest slot that sends `agv`, whenever it is at rest, to `ends[0]` and `ends[1]` in turn, as the stock rest slot
    sent the vehicle of seed 100381 to the two ends of a corridor; a move that ended where it started at this instant
    (its first claim given up) is answered with ``Wait`` 1.0 later."""

    listens = frozenset({Trigger.VEHICLE_IDLE})

    def __init__(self, agv: AGV, ends: tuple[Node, Node]) -> None:
        self.agv = agv
        self.ends = ends
        self.sent = 0

    def decide(self, view: Any) -> Send | Wait | None:
        agv = self.agv
        if view.busy(agv) or agv.state is not AGVState.IDLE:
            return None
        if view.move_returned(agv) is not None:
            return Wait(until=view.now + 1.0)
        target = self.ends[self.sent % 2]
        self.sent += 1
        return Send(agv, target, "rest")


def corridor(router: Any) -> tuple[Environment, Any]:
    """The shape of seed 100381 in seven nodes on a line, ``RL - ZS - EL - M - ER - XS - RR``, with ``XD`` beside
    ``RL`` and ``ZD`` beside ``RR``. ``Z`` picks up on ``ZS`` and carries its pallet east to ``ZD``; ``X`` picks up on
    ``XS`` and carries its pallet west to ``XD``; ``F``, on ``M``, is sent to rest at ``RL`` and then by
    :class:`Shuttle` to ``RR`` and ``RL`` in turn. ``ReservationController`` with ``StandardTrafficPolicy`` without
    resolutions: only an unloaded member may be moved, by a give-up, and the router is `router`."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    places = {"RL": (-5.0, 0.0), "ZS": (0.0, 0.0), "EL": (5.0, 0.0), "M": (10.0, 0.0), "ER": (15.0, 0.0)}
    places |= {"XS": (20.0, 0.0), "RR": (25.0, 0.0), "XD": (-5.0, 5.0), "ZD": (25.0, 5.0)}
    nodes = {name: Node(name, x, y) for name, (x, y) in places.items()}
    line = ("RL", "ZS", "EL", "M", "ER", "XS", "RR")
    pairs = [*zip(line, line[1:]), ("XD", "RL"), ("ZD", "RR")]
    arcs = [Arc(nodes[a], nodes[b], bidirectional=True) for a, b in pairs]
    env.layout.set_network(Explicit(LayoutGraph(nodes.values(), arcs)))
    ref = env.layout.node
    kind = builder_type(length=0.0)
    f, x, z = (
        AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(at)) for name, at in zip("FXZ", ("M", "XS", "ZS"))
    )
    sources = [
        Buffer(env=env, name=f"{n}-SRC", node=ref(f"{n}S"), capacity=1, source=[SKU_A], pick_time=1.0) for n in "XZ"
    ]
    sinks = [Buffer(env=env, name=f"{n}-SNK", node=ref(f"{n}D"), capacity=1, sink=True) for n in "XZ"]
    policy = StandardTrafficPolicy(max_resolutions=0)
    controller = ReservationController(env=env, graph=env.layout.graph(), policy=policy)
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[f, x, z], traffic_controller=controller, router=router)
    canonical = {node.id: node for node in env.layout.prepare().network.graph.nodes}
    Coordinator(env=env, fleets=[fleet], controller=Controller(rest=Shuttle(f, (canonical["RR"], canonical["RL"]))))
    env.activate()
    for carrier, source, sink in zip((x, z), sources, sinks):
        pallet = source.positions[0].pallet
        assert pallet is not None
        fleet.assign(pallet, sink.positions[0], carrier)
    fleet.send(f, canonical["RL"], "rest")
    return env, replay


@pytest.mark.parametrize("router", [ShortestDistanceRouter, FastestRouter, CongestionAwareRouter])
def test_the_rest_moves_of_a_vehicle_give_up_to_the_bound_then_the_deadlock_fails_the_run(router: type) -> None:
    """A small world in which rest moves could go on for ever: ``F``'s rest moves meet the loaded ``X`` and ``Z`` in a
    deadlock, and the policy gives ``F``'s move up each time. Its give-ups count against ``max_give_ups`` (3) until a
    move or a mission of ``F`` completes, which none does: the fourth move closes the same deadlock with nothing left to
    try, and the run fails with ``deadlock``, naming the three vehicles; the same under the three routers. Were a
    move's give-ups not counted, the rest slot would send ``F`` again every 1.0 for ever."""
    env, replay = corridor(router())
    with pytest.raises(RunFailure) as failed:
        env.run(until=100.0)
    failure = failed.value
    assert failure.kind == "deadlock" and env.now == 11.0
    assert failure.diagnosis.vehicles == ("F", "X", "Z")
    deadlocks = [(float(e.t), e.agvs, e.victim, e.action) for e in replay.events if isinstance(e, TrafficDeadlock)]
    assert deadlocks == [
        (4.5, ("F", "Z"), "F", "give_up"),  # on EL, having left M
        (9.0, ("F", "X", "Z"), "F", "give_up"),  # at its first claim, from EL, as the next two
        (10.0, ("F", "X", "Z"), "F", "give_up"),
        (11.0, ("F", "X", "Z"), None, "unresolved"),
    ]
    rests = [(float(e.t), e.destination) for e in replay.events if isinstance(e, AgvRouted) and e.agv == "F"]
    assert rests == [(0.0, "RL"), (4.5, "RR"), (10.0, "RL"), (11.0, "RR")]
    assert not [e for e in replay.events if isinstance(e, MissionConcluded)]
