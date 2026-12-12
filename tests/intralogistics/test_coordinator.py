"""The coordinator in whole-model runs, restated from 0.18.0's ``test_coordinator.py`` on the new layer (W30): transport
requests opened, served, left open and cancelled, the triggers that bring a vehicle to them and the decision round
that applies the dispatch, under free flow and under ``ReservationController``.

The scenarios keep the networks, the starting nodes, the vehicle types and the times of the 0.18.0 tests (acceptance
record, Task 14); the models are built by :func:`tests.intralogistics.test_fleet.model`. The decision round itself is
tested on hand-built worlds in ``test_decision_round.py``; the fleet's missions, rest and charging in ``test_fleet.py``.
"""

from __future__ import annotations

import dataclasses
from typing import Any, ClassVar

import pytest

from simulatte.entities import FieldSpec, StateSchema
from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import (
    AgvStateChanged,
    DecisionApplied,
    MissionConfirmed,
    RequestClosed,
    RequestOpened,
    TrafficWaitStuck,
)
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.policies import NearestIdle
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import RouteRequest
from simulatte.intralogistics.traffic import TrafficView

from tests.intralogistics.test_fleet import SIMPLE, concluded, kind, line, model, reserving

# --- a request and its mission -----------------------------------------------------------------------------


def test_a_request_is_served_and_its_mission_runs_through_its_times() -> None:
    """The vehicle stands on the source's node: the request opened at 0 is assigned at once, the pallet is on board
    at 2 (pick 1.0, load 1.0), the vehicle is at ``WH_B_IN`` at 3.01 and the mission concludes at 5.01 (put 1.0,
    unload 1.0), leaving the vehicle idle where it delivered."""
    env = Environment()
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"})
    request = m.request()
    assert request.open and request.opened_at == 0.0 and request.mission is None
    env.run()

    mission = request.mission
    assert not request.open and mission is not None and mission.request is request
    assert [(e.t, e.request, e.mission, e.reason) for e in m.of(RequestClosed)] == [
        (0, request.id, mission.id, "assigned")
    ]
    assert [(e.t, e.slot, e.decision) for e in m.of(DecisionApplied)] == [(0, "dispatch", "assign")]
    assert mission.state is MissionState.CONCLUDED
    assert (mission.started_at, mission.picked_up_at, mission.dropped_off_at) == (0.0, 2.0, 5.01)
    assert mission.started_at <= mission.picked_up_at <= mission.dropped_off_at == mission.concluded_at
    agv = m.agvs["AGV-1"]
    assert [(e.t, e.state) for e in m.of(AgvStateChanged)] == [
        (0, "SERVICE"),
        (2.0, "LOADED_TRAVEL"),
        (3.01, "SERVICE"),
        (5.01, "IDLE"),
    ]
    assert agv.state is AGVState.IDLE and agv.current_node == m.node("WH_B_IN")
    assert m.coordinator is not None and m.coordinator.requests == ()


def test_a_pallet_moves_from_one_buffer_to_the_other() -> None:
    """Two plain buffers that count their stock: one of the two pallets of ``WH-A`` is in ``WH-B`` at the end."""
    env = Environment()
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"}, stock=2)
    m.request()
    env.run()
    origin, destination = m.buffers["WH-A"], m.buffers["WH-B"]
    assert [p.pallet is not None for p in origin.positions] == [False, True]
    assert [p.pallet is not None for p in destination.positions] == [True, False]
    assert concluded(m) == [(5.01, "AGV-1")]


def test_a_request_records_the_time_it_was_opened() -> None:
    env = Environment()
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"})
    opened = []
    m.at(5.0, lambda: opened.append(m.request()))
    env.run()
    (request,) = opened
    assert request.opened_at == 5.0
    assert [(e.t, e.request) for e in m.of(RequestOpened)] == [(5.0, request.id)]


def test_a_second_request_stays_open_while_the_only_vehicle_is_busy() -> None:
    env = Environment()
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"})
    env.activate()
    first, second = m.request(), m.request()
    env.run(until=0.5)
    assert m.coordinator is not None and m.coordinator.requests == (second,)
    assert not first.open and second.open and second.mission is None
    assert m.fleet.current(m.agvs["AGV-1"]) is first.mission


def test_an_open_request_is_cancelled() -> None:
    """The second request waits for the busy vehicle; cancelled, it closes without a mission and its pallet is
    available again."""
    env = Environment()
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"})
    env.activate()
    m.request()
    second = m.request()
    env.run(until=0.5)
    assert m.coordinator is not None
    m.coordinator.cancel(second)
    assert not second.open and second.mission is None and second.pallet.request is None
    assert m.coordinator.requests == ()
    assert [(e.request, e.mission, e.reason) for e in m.of(RequestClosed)][-1] == (second.id, None, "cancelled")
    env.run()
    assert len(concluded(m)) == 1


class _OwnKindCoordinator(Coordinator, kind="test_own_kind_coordinator"):
    """A coordinator of a layer above with an entity kind of its own, as the plant's is (W109)."""

    state_schema: ClassVar[StateSchema] = StateSchema(
        {"requests": FieldSpec("str", collection="list"), "note": FieldSpec("str")}
    )

    def __init__(self, **kwargs: Any) -> None:
        self.note = "own"
        super().__init__(**kwargs)

    def snapshot(self) -> dict[str, Any]:
        return {**super().snapshot(), "note": self.note}


def test_a_coordinator_of_a_kind_of_its_own_opens_and_closes_requests_in_debug_mode() -> None:
    """W109: the request events declare the touches of the kinds ``coordinator`` and ``plant_coordinator``; a subclass
    of :class:`Coordinator` with a kind of its own takes its base kind's touches, so debug mode accepts its
    ``request.opened`` and ``request.closed`` (assigned and cancelled), and the replayed state equals the live one."""
    env = Environment(debug=True)
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"}, controller=False)
    own = _OwnKindCoordinator(env=env, fleets=[m.fleet], controller=Controller(dispatch=NearestIdle()))
    m = dataclasses.replace(m, coordinator=own)
    env.activate()
    first, second = m.request(), m.request()
    env.run(until=0.5)
    own.cancel(second)
    env.run()
    assert own.kind == "test_own_kind_coordinator" and own.requests == ()
    assert [(e.request, e.reason) for e in m.of(RequestClosed)] == [(first.id, "assigned"), (second.id, "cancelled")]
    assert len(m.of(RequestOpened)) == 2 and len(concluded(m)) == 1


def test_a_closed_request_cannot_be_cancelled() -> None:
    """0.18.0 ignored the cancellation of a completed order; a request closed by its mission is no open request of
    the coordinator, and cancelling it raises ``ValueError``, changing nothing."""
    env = Environment()
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"})
    request = m.request()
    env.run()
    assert m.coordinator is not None and request.mission is not None
    with pytest.raises(ValueError, match="not an open request"):
        m.coordinator.cancel(request)
    assert request.mission.state is MissionState.CONCLUDED


def test_the_second_request_is_delivered_after_the_first() -> None:
    """One vehicle, two requests at 0: the first is delivered at 5.01, the vehicle takes the second at once and
    delivers it at 11.06 (its runs are slower at the level the first mission left)."""
    env = Environment()
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"})
    first, second = m.request(), m.request()
    env.run()
    assert first.mission is not None and second.mission is not None
    assert concluded(m) == [(5.01, "AGV-1"), (11.060359173366317, "AGV-1")]
    assert [e.mission for e in m.of(MissionConfirmed)] == [first.mission.id, second.mission.id]


# --- requests no vehicle can serve -------------------------------------------------------------------------


def test_a_request_without_a_route_stays_open() -> None:
    """The source and the sink are not connected: 0.18.0 failed the order after its travel found no route. The
    dispatch slot serves no request whose routes the fleet would refuse (stage 2 ruling 21), so the request stays
    open, no mission is made and the vehicle stays idle; the run ends at 0."""
    env = Environment()
    a, b = Node(id="WH_A_OUT", x=0.0, y=0.0), Node(id="WH_B_IN", x=100.0, y=100.0)
    m = model(env, LayoutGraph([a, b], []), vehicles={"AGV-1": "WH_A_OUT"})
    request = m.request()
    env.run()
    assert env.now == 0 and request.open and request.mission is None
    assert m.of(MissionConfirmed) == [] and m.agvs["AGV-1"].state is AGVState.IDLE


def test_a_router_without_routes_leaves_the_request_open() -> None:
    """A router that never finds a route: 0.18.0 failed the order cleanly; the request stays open and nothing moves."""

    class NoRoute:
        def route(self, request: RouteRequest, view: TrafficView) -> None:
            return None

    env = Environment()
    m = model(
        env,
        line("A", "B", spacing=10.0),
        vehicles={"AGV-1": "B"},
        source=("WH-A", "A"),
        sink=("WH-B", "B"),
        router=NoRoute(),  # type: ignore[arg-type]
    )
    request = m.request()
    env.run()
    assert request.open and m.of(MissionConfirmed) == []
    assert m.agvs["AGV-1"].state is AGVState.IDLE and m.agvs["AGV-1"].current_node == m.node("B")


# --- several vehicles, traffic ------------------------------------------------------------------------------


def test_two_vehicles_on_a_line_both_deliver() -> None:
    """Two vehicles at A on a line of node capacity 2 under ``ReservationController``: both requests are assigned at
    0 and delivered one behind the other."""
    env = Environment()
    m = model(
        env,
        line("A", "B", "C"),
        vehicles={"AGV-1": "A", "AGV-2": "A"},
        agv_type=kind(length=0.0),
        source=("WH-A", "A"),
        sink=("WH-C", "C"),
        traffic=reserving(node_capacity=2),
    )
    m.request("WH-A", "WH-C")
    m.request("WH-A", "WH-C")
    env.run()
    assert concluded(m) == [(5.01, "AGV-1"), (5.01, "AGV-2")]


def test_two_vehicles_share_the_bays_of_a_diamond() -> None:
    """Two vehicles compete for the source's node A and the sink's node D (capacity 2 each) of a diamond; both
    deliver."""
    env = Environment()
    a0, a = Node(id="A0", x=-5.0, y=0.0), Node(id="A", x=0.0, y=0.0)
    b, c, d = Node(id="B", x=5.0, y=5.0), Node(id="C", x=5.0, y=-5.0), Node(id="D", x=10.0, y=0.0)
    graph = LayoutGraph([a0, a, b, c, d], [Arc(a0, a), Arc(a, b), Arc(a, c), Arc(b, d), Arc(c, d)])
    m = model(
        env,
        graph,
        vehicles={"AGV-1": "A", "AGV-2": "A0"},
        agv_type=kind(length=0.0),
        source=("WH-A", "A"),
        sink=("WH-D", "D"),
        traffic=reserving(),
        capacities={"A": 2, "D": 2},
    )
    m.request("WH-A", "WH-D")
    m.request("WH-A", "WH-D")
    env.run()
    assert concluded(m) == [(5.424213562373096, "AGV-1"), (6.143401944375588, "AGV-2")]


def test_blocked_by_an_idle_vehicle_the_mission_waits_and_the_run_ends() -> None:
    """An idle vehicle on CHOKE, the only way, blocks the delivery, and no node takes it out of the way. Traffic fails
    no mission (spec §8.4): the traveler waits at its node, is reviewed once 30 after the wait started and reported
    stuck, and with nothing changing no timer is left, so ``env.run()`` returns.

    Graph: ``START -- CHOKE -- END``."""
    env = Environment()
    m = model(
        env,
        line("START", "CHOKE", "END"),
        vehicles={"blocker": "CHOKE", "traveler": "START"},
        agv_type=kind(length=1.0),
        source=("WH-START", "START"),
        sink=("WH-END", "END"),
        traffic=reserving(),
    )
    request = m.request("WH-START", "WH-END")
    env.run()
    assert env.now == 32.0  # loaded at 2, reviewed at 32
    assert request.mission is not None and request.mission.state is MissionState.LOADED_TRAVEL
    assert m.agvs["traveler"].current_node == m.node("START")
    assert [(e.t, e.agv) for e in m.of(TrafficWaitStuck)] == [(32.0, "traveler")]


def test_a_request_opened_before_the_run_is_served_under_reservation() -> None:
    """A request opened before activation, under ``ReservationController``: the vehicle is placed at activation,
    before the round of time 0 assigns the mission."""
    env = Environment()
    m = model(
        env,
        line("WH_A_OUT", "WH_B_IN", spacing=10.0),
        vehicles={"AGV-1": "WH_A_OUT"},
        agv_type=kind(length=1.0),
        traffic=reserving(node_capacity=2),
    )
    request = m.request()
    env.run()
    assert request.mission is not None and request.mission.state is MissionState.CONCLUDED
    traffic = m.fleet.traffic_controller
    assert isinstance(traffic, ReservationController)
    assert concluded(m) == [(5.01, "AGV-1")]
