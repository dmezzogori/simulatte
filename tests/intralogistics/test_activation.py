"""Fleet activation (spec §10) on the fleet layer of design §5.3 to §5.5: requests and pallets made before activation,
a request cancelled before the run, initial placement."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from simulatte.entities import EntityCreated
from simulatte.environment import Environment
from simulatte.events import DomainEvent
from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.traffic import FreeFlowController

from tests.intralogistics.test_entities import _agv_type, _line_graph, _system
from tests.intralogistics.test_fleet_events import FleetReplay
from tests.intralogistics.traffic_support import declare


def test_requests_and_pallets_made_before_activation() -> None:
    """Pallets and requests made before activation are prelude events and part of the initial state; the round of
    time 0 serves the first request and the second waits for the only vehicle. 0.18.0's ``PENDING_ACTIVATION`` went
    with its transfer orders (§5.8)."""
    env = Environment()
    created: list[EntityCreated] = []
    env.bus.subscribe(created.append, (EntityCreated,))
    seen: list[DomainEvent] = []
    env.bus.subscribe(seen.append, "*")
    coordinator, fleet, (agv,), source, sink, _ = _system(env, capacity=3)
    assert coordinator is not None
    first, second = (coordinator.request(source.positions[i].pallet, sink) for i in range(2))  # type: ignore[arg-type]

    assert (first.id, second.id) == ("request-0", "request-1") and first.open and second.open
    assert all(e.ordinal is None for e in seen)  # prelude events
    assert [e.type_name for e in seen].count("pallet.created") == 3
    assert fleet.current(agv) is None and agv.state is AGVState.IDLE  # nothing ran yet

    env.activate()
    assert env.initial_state[coordinator.id]["requests"] == (first.id, second.id)
    assert env.initial_state["WH-A"]["pallets"] == {"WH-A/0": "pallet-0", "WH-A/1": "pallet-1", "WH-A/2": "pallet-2"}
    assert first.open  # the round of time 0 runs at its settle pass, after activation

    env.run(until=0.5)
    assert not first.open and first.mission is not None and first.mission.started_at == 0.0
    assert second.open and coordinator.requests == (second,)

    third = coordinator.request(source.positions[2].pallet, sink)  # type: ignore[arg-type]
    assert third.open and third.opened_at == 0.5

    env.run()
    assert all(r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in (first, second, third))


def test_a_request_cancelled_before_the_run_is_closed_at_once() -> None:
    """0.18.0 deferred a submission and a cancellation before activation to it, dispatched the order at 0 and then
    cancelled it. A request is opened and cancelled at once, before activation: its pallet stays where it is and the
    round of time 0 has nothing to serve."""
    env = Environment(debug=True)
    FleetReplay(env)  # live state equals the replay at every event, in the prelude and after activation
    coordinator, fleet, (agv,), source, sink, _ = _system(env)
    assert coordinator is not None
    seen: list[DomainEvent] = []
    env.bus.subscribe(seen.append, "*")
    request = coordinator.request(source.positions[0].pallet, sink)  # type: ignore[arg-type]
    queued = coordinator.request(source.positions[1].pallet, sink)  # type: ignore[arg-type]
    assert coordinator.cancel(request) is None
    coordinator.cancel(queued)
    assert not request.open and not queued.open and coordinator.requests == ()

    env.run()
    assert request.mission is None and queued.mission is None
    assert [p.pallet.id for p in source.positions if p.pallet] == ["pallet-0", "pallet-1"]
    assert agv.state is AGVState.IDLE and fleet.current(agv) is None and env.now == 0

    def describe(e: DomainEvent) -> tuple[Any, ...]:
        fields = [getattr(e, name) for name in e.payload_fields if name not in ("motion", "t_end", "loaded")]
        return (e.t, e.type_name, *fields)

    assert [describe(e) for e in seen] == [
        (0, "request.opened", request.id, "pallet-0", "WH-B"),
        (0, "request.opened", queued.id, "pallet-1", "WH-B"),
        (0, "request.closed", request.id, None, "cancelled"),
        (0, "request.closed", queued.id, None, "cancelled"),
        # preparation: the layout binds the nodes in id order and places the AGV
        (0, "entity.created", "C1", "node", "C1"),
        (0, "entity.created", "C2", "node", "C2"),
        (0, "entity.created", "IN", "node", "IN"),
        (0, "entity.created", "OUT", "node", "OUT"),
        (0, "agv.placed", agv.id, "C1", None),
    ]


def test_placement_conflict_raises_at_activation() -> None:
    env = Environment()
    world = declare(env, _line_graph()[1])
    agv_type = dataclasses.replace(_agv_type(), length=1.0)
    agvs = [AGV(env=env, agv_type=agv_type, initial_node=world.ref("C1")) for _ in range(2)]
    traffic = ReservationController(graph=world.graph, env=env)
    Fleet(env=env, graph=world.graph, vehicles=agvs, traffic_controller=traffic)

    with pytest.raises(RuntimeError, match="cannot place agv-1 at node C1: C1 is fully reserved"):
        env.run()
    assert env.entities.bind_node(world.node("C1")).reserved_by == ["agv-0"]


def test_a_fleet_built_after_activation_cannot_register_with_a_reservation_controller() -> None:
    """The controller builds its network at activation, so no fleet built afterwards can register.

    A layout is final at activation and takes no new controller then: the controller is constructed before it."""
    env = Environment()
    world = declare(env, _line_graph()[1])
    agv = AGV(env=env, agv_type=dataclasses.replace(_agv_type(), length=1.0), initial_node=world.ref("C2"))
    traffic = ReservationController(graph=world.graph, env=env)
    env.activate()
    with pytest.raises(RuntimeError, match="register before activation"):
        Fleet(env=env, graph=world.graph, vehicles=[agv], traffic_controller=traffic)


def test_placement_after_activation_runs_at_construction() -> None:
    env = Environment()
    world = declare(env, _line_graph()[1])  # the network is declared before activation (ruling T4-a)
    agv = AGV(env=env, agv_type=_agv_type(), initial_node=world.ref("C2"))
    env.activate()
    placed: list[tuple[str, str]] = []

    class Recording(FreeFlowController):
        def place(self, agv: AGV, node: Node) -> None:
            placed.append((agv.id, node.id))

    Fleet(env=env, graph=world.graph, vehicles=[agv], traffic_controller=Recording())
    assert placed == [(agv.id, "C2")]
