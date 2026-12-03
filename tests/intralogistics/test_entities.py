"""Intralogistics entities: kinds, node bindings and deterministic ordering (spec §5), on the fleet layer of design
§5.3 to §5.5: buffers, fleets, the coordinator and vehicles with the state fields of part B. Requests and missions are
not entities (§5.9): they are recorded by events and in the ``coordinator`` and ``agv`` state."""

from __future__ import annotations

import dataclasses
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from simulatte.entities import EntityCreated
from simulatte.environment import Environment
from simulatte.events import DomainEvent, apply_deltas
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.builders import build_simple_system
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node, NodeBinding
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import NearestIdle, StayInPlace
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.layout import LayoutError

from tests.intralogistics.traffic_support import World, declare

SKU_A = SKU(id="SKU-A", weight=1.0, volume=0.1)


def _agv_type() -> AGVType:
    return AGVType(
        name="test",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=1000.0,
        weight_capacity=100.0,
        volume_capacity=10.0,
        load_time=1.0,
        unload_time=1.0,
    )


def _line_graph() -> tuple[list[Node], LayoutGraph]:
    nodes = [Node(id=name, x=5.0 * i, y=0.0) for i, name in enumerate(["OUT", "C1", "C2", "IN"])]
    arcs = [Arc(source=a, target=b) for a, b in zip(nodes, nodes[1:], strict=False)]
    return nodes, LayoutGraph(nodes, arcs)


def _buffers(env: Environment, world: World, *, capacity: int = 2) -> tuple[Buffer, Buffer]:
    """WH-A on OUT, a source of ``SKU_A`` with `capacity` positions (pick time 1.0), and WH-B on IN, a sink of two
    positions (put time 1.0): 0.18.0's two warehouses as the migration rule makes them."""
    source = Buffer(env=env, name="WH-A", node=world.ref("OUT"), capacity=capacity, source=[SKU_A], pick_time=1.0)
    sink = Buffer(env=env, name="WH-B", node=world.ref("IN"), capacity=2, sink=True, put_time=1.0)
    return source, sink


def _system(
    env: Environment, *, n_agvs: int = 1, resource_traffic: bool = False, capacity: int = 2, coordinated: bool = True
) -> tuple[Coordinator | None, Fleet, list[AGV], Buffer, Buffer, World]:
    """A line OUT - C1 - C2 - IN declared on the layout of `env`, with the source WH-A at OUT and the sink WH-B at IN
    (:func:`_buffers`); vehicles start at C1, C2, ...; one fleet and, unless `coordinated` is false, a coordinator with
    0.18.0's default slots (``NearestIdle``, ``StayInPlace``). Returns the coordinator (or None), the fleet, the
    vehicles, the two buffers and the world."""
    world = declare(env, _line_graph()[1])
    source, sink = _buffers(env, world, capacity=capacity)
    agv_type = dataclasses.replace(_agv_type(), length=1.0) if resource_traffic else _agv_type()
    starts = ["C1", "C2", "IN"]
    agvs = [AGV(env=env, agv_type=agv_type, initial_node=world.ref(starts[i])) for i in range(n_agvs)]
    traffic = ReservationController(graph=world.graph, env=env) if resource_traffic else None
    fleet = Fleet(env=env, graph=world.graph, vehicles=agvs, traffic_controller=traffic)
    coordinator = (
        Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=StayInPlace()))
        if coordinated
        else None
    )
    return coordinator, fleet, agvs, source, sink, world


class ReplayChecker:
    """Applies the deltas of every domain event; compares the replayed entity ids and kinds with the registry."""

    def __init__(self, env: Environment) -> None:
        self.env = env
        self.state: dict[str, dict[str, Any]] = {}
        self.checked: list[str] = []
        env.bus.subscribe(self, "*")

    def kinds(self) -> dict[str, Any]:
        return {entity_id: fields["$kind"] for entity_id, fields in self.state.items()}

    def __call__(self, event: DomainEvent) -> None:
        apply_deltas(self.state, event.deltas)
        live = {entity.id: entity.kind for entity in self.env.entities.live()}
        assert self.kinds() == live, event
        self.checked.append(event.type_name)


# --- kinds and snapshots -----------------------------------------------------------------------------------


def test_kinds_ids_and_initial_state() -> None:
    env = Environment(debug=True)  # validates every create delta against its kind's schema
    created: list[EntityCreated] = []
    env.bus.subscribe(created.append, (EntityCreated,))
    coordinator, fleet, (agv,), source, sink, world = _system(env)
    assert coordinator is not None
    ChargingStation(env=env, name="CS", node=world.ref("C2"), n_slots=1, supports_swap=True, swap_pool_size=2)
    ParkingArea(env=env, name="PARK", node=world.ref("C1"), capacity=2)
    pallet = source.available(SKU_A)
    assert pallet is not None
    request = coordinator.request(pallet, sink)  # before activation: in the initial state
    env.activate()

    # The layout binds the nodes at preparation, after the components, in id order.
    assert [(e.kind, e.entity) for e in created] == [
        ("buffer", "WH-A"),
        ("buffer", "WH-B"),
        ("agv", "agv-0"),
        ("fleet", "fleet-0"),
        ("coordinator", "coordinator-0"),
        ("charging_station", "CS"),
        ("parking_area", "PARK"),
        ("node", "C1"),
        ("node", "C2"),
        ("node", "IN"),
        ("node", "OUT"),
    ]
    assert (agv.id, agv.agv_id, fleet.id, coordinator.id, request.id) == (
        "agv-0",
        "agv-0",
        "fleet-0",
        "coordinator-0",
        "request-0",
    )
    assert (pallet.id, [p.pallet.id for p in source.positions if p.pallet]) == ("pallet-0", ["pallet-0", "pallet-1"])

    state = env.initial_state
    assert state["agv-0"] == {
        "$kind": "agv",
        "node": "C1",
        "state": "IDLE",
        "battery": 1000.0,
        "load": None,
        "pallet": None,
        "mission": None,
        "queue": (),
        "order": None,
        "motion": None,
        "fleet": "fleet-0",
        "heading": None,
        "wait": None,
        "route": None,
        "battery_capacity": 1000.0,
        "label": "agv-0",
    }
    assert state["fleet-0"] == {
        "$kind": "fleet",
        "pending": (),
        "waits": 0,
        "stuck_waits": 0,
        "deadlocks": 0,
        "label": "fleet-0",
    }
    assert state["coordinator-0"] == {"$kind": "coordinator", "requests": ("request-0",), "label": "coordinator-0"}
    assert state["WH-A"] == {
        "$kind": "buffer",
        "pallets": {"WH-A/0": "pallet-0", "WH-A/1": "pallet-1"},
        "skus": {"WH-A/0": "SKU-A", "WH-A/1": "SKU-A"},
        "reserved": {},
        "exits": {},
        "capacity": 2,
        "label": "WH-A",
    }
    assert state["WH-B"] == {
        "$kind": "buffer",
        "pallets": {},
        "skus": {},
        "reserved": {},
        "exits": {},
        "capacity": 2,
        "label": "WH-B",
    }
    assert state["CS"] == {
        "$kind": "charging_station",
        "slots_in_use": 0,
        "reserved": (),
        "queue": (),
        "swap_pool": 2.0,
        "slots": 1,
        "label": "CS",
    }
    assert state["PARK"] == {"$kind": "parking_area", "parked": (), "reserved": (), "capacity": 2, "label": "PARK"}
    assert state["C1"] == {"$kind": "node", "x": 5.0, "y": 0.0, "agvs": ("agv-0",), "reserved_by": (), "label": "C1"}

    agv.current_load = {SKU_A: 2}
    assert agv.snapshot()["load"] == {"SKU-A": 2}


def test_facility_snapshots_follow_their_resources() -> None:
    env = Environment()
    world = declare(env, _line_graph()[1])
    station = ChargingStation(env=env, name="CS", node=world.ref("OUT"), n_slots=1, label="Charger")
    area = ParkingArea(env=env, name="PARK", node=world.ref("OUT"), capacity=2)
    agvs = [AGV(env=env, agv_type=_agv_type(), agv_id=name, initial_node=world.ref("OUT")) for name in ("B", "A")]

    def park() -> Any:
        for agv in agvs:
            yield from area.enter(agv)

    env.process(park())
    env.run()
    assert station.snapshot() == {
        "slots_in_use": 0,
        "reserved": [],
        "queue": [],
        "swap_pool": None,
        "slots": 1,
        "label": "Charger",
    }
    assert area.snapshot()["parked"] == ["B", "A"]  # arrival order
    area.leave(agvs[0])
    assert area.snapshot()["parked"] == ["A"]


def test_reserved_agv_names_rejected_and_custom_names_kept() -> None:
    env = Environment()
    with pytest.raises(ValueError, match="reserved"):
        AGV(env=env, agv_type=_agv_type(), agv_id="agv-7")
    world = declare(env, _line_graph()[1])
    agv = AGV(env=env, agv_type=_agv_type(), agv_id="forklift", label="Forklift A")
    fleet = Fleet(env=env, graph=world.graph, vehicles=[agv], name="yard")
    coordinator = Coordinator(env=env, fleets=[fleet], name="control")
    assert (agv.id, agv.label, fleet.id, coordinator.id) == ("forklift", "Forklift A", "yard", "control")


# --- node bindings -----------------------------------------------------------------------------------------


def test_shared_graph_two_fleets_one_binding_per_node() -> None:
    env = Environment()
    world = declare(env, _line_graph()[1])
    first = AGV(env=env, agv_type=_agv_type(), initial_node=world.ref("C1"))
    fleet_a = Fleet(env=env, graph=world.graph, vehicles=[first])
    second = AGV(env=env, agv_type=_agv_type(), initial_node=world.ref("C1"))  # created after the first fleet
    fleet_b = Fleet(env=env, graph=world.graph, vehicles=[second])
    c1 = world.node("C1")  # prepares the layout, which binds the nodes

    bindings = [entity for entity in env.entities.live() if isinstance(entity, NodeBinding)]
    assert sorted(binding.id for binding in bindings) == ["C1", "C2", "IN", "OUT"]
    assert repr(bindings[0]) == f"NodeBinding(id={bindings[0].id!r})"
    equal = Node(id="C1", x=5.0, y=0.0)  # equal to the canonical node, another object
    assert env.entities.node_binding(equal) is env.entities.bind_node(c1)
    with pytest.raises(LayoutError, match="exact canonical"):  # a layout binds only its canonical nodes
        env.entities.bind_node(equal)
    assert env.entities.bind_node(c1).agvs == [first.id, second.id]
    assert (first.fleet, second.fleet) == (fleet_a, fleet_b)


def test_same_id_different_node_raises() -> None:
    """The layout binds every node of its network at preparation, and only those: binding a canonical node again
    returns its binding, a node equal to it finds the binding, a different node with a bound id is refused, and a
    network node with a reserved id fails the preparation."""
    env = Environment()
    world = declare(env, _line_graph()[1])
    out = world.node("OUT")  # prepares the layout
    bound = env.entities.node_binding(out)
    assert bound is not None and env.entities.bind_node(out) is bound  # bound at preparation: the existing binding
    assert env.entities.node_binding(Node(id="OUT", x=0.0, y=0.0)) is bound  # an equal node
    with pytest.raises(LayoutError, match="exact canonical"):
        env.entities.bind_node(Node(id="OUT", x=1.0, y=0.0))
    assert env.entities.node_binding(Node(id="OUT", x=1.0, y=0.0)) is None
    assert env.entities.node_binding(Node(id="B", x=0.0, y=0.0)) is None
    reserved = Environment()
    a, b = Node(id="node-3", x=0.0, y=0.0), Node(id="B", x=1.0, y=0.0)
    declare(reserved, LayoutGraph([a, b], [Arc(a, b)]))
    with pytest.raises(LayoutError, match="reserved"):
        reserved.layout.prepare()
    assert not any(entity.kind == "node" for entity in reserved.entities.live())


def test_agv_moves_update_node_agvs() -> None:
    env = Environment()
    world = declare(env, _line_graph()[1])
    agv = AGV(env=env, agv_type=_agv_type())  # no starting node
    loose = Node(id="LOOSE", x=9.0, y=9.0)  # not a node of the network
    Fleet(env=env, graph=world.graph, vehicles=[agv])
    nodes = [world.node(name) for name in ("OUT", "C1", "C2", "IN")]  # prepares the layout
    binding = env.entities.bind_node

    agv.current_node = nodes[0]
    agv.current_node = nodes[0]
    assert binding(nodes[0]).agvs == [agv.id]
    with pytest.raises(LayoutError, match="exact canonical"):  # the layout refuses a node outside its network
        agv.current_node = loose
    assert binding(nodes[0]).agvs == [agv.id] and agv.current_node is nodes[0]
    agv.current_node = nodes[3]
    assert binding(nodes[0]).agvs == []
    assert binding(nodes[3]).agvs == [agv.id]
    agv.current_node = None
    assert all(not binding(node).agvs for node in nodes)


def test_node_state_tracks_positions_and_reservations_during_a_run() -> None:
    env = Environment()
    coordinator, fleet, agvs, source, sink, world = _system(env, resource_traffic=True, capacity=3)  # no passing
    assert coordinator is not None
    requests = [coordinator.request(position.pallet, sink) for position in source.positions if position.pallet]
    traffic = fleet.traffic_controller
    assert isinstance(traffic, ReservationController)

    env.activate()
    assert env.initial_state["C1"]["reserved_by"] == ("agv-0",)
    nodes = [world.node(name) for name in ("OUT", "C1", "C2", "IN")]

    def check(*, quiescent: bool) -> None:
        for node in nodes:
            fields = env.entities.bind_node(node).snapshot()
            assert fields["agvs"] == [agv.id for agv in agvs if agv.current_node == node]
            held = {agv.id for agv in agvs if node in traffic.ledger.held(agv)}
            assert set(fields["reserved_by"]) == held
            if quiescent:
                assert held == set(fields["agvs"])

    moved = 0
    while env.peek() < float("inf"):
        env.step()
        check(quiescent=False)
        moved += 1
    check(quiescent=True)
    assert moved > 10
    assert len(requests) == 3
    assert all(r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in requests)


def test_placement_bookkeeping_changes_no_entity_state() -> None:
    """Without a coordinator (whose round at 0 would follow the pallets made before activation)."""
    env = Environment()
    _system(env, n_agvs=2, resource_traffic=True, coordinated=False)
    env.activate()
    assert env.peek() == math.inf  # placement schedules nothing
    assert env.initial_state["C1"]["reserved_by"] == ("agv-0",)
    before = env.entities.snapshot()
    env.run(until=1)
    assert env.entities.snapshot() == before == dict(env.initial_state)


# --- ordering ----------------------------------------------------------------------------------------------

_HASH_SEED_SCRIPT = """
from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.reservation import ReservationController
from simulatte.layout import Explicit

names = ["n%02d" % i for i in (7, 3, 11, 0, 5, 9, 1, 12, 4, 8, 2, 10, 6)]
nodes = [Node(id=name, x=float(i), y=0.0) for i, name in enumerate(names)]
env = Environment(seed=1)
env.layout.set_network(Explicit(LayoutGraph(nodes, [Arc(source=a, target=b) for a, b in zip(nodes, nodes[1:])])))
agv_type = AGVType(name="t", speed_profile=TrapezoidalProfile(max_speed=1.0, acceleration=1.0, deceleration=1.0),
                   battery_capacity=1.0, weight_capacity=1.0, volume_capacity=1.0, length=0.5)
first, second = AGV(env=env, agv_type=agv_type), AGV(env=env, agv_type=agv_type)
traffic = ReservationController(graph=env.layout.graph(), env=env)
Fleet(env=env, graph=env.layout.graph(), vehicles=[first, second], traffic_controller=traffic)
env.activate()
graph = env.layout.prepare().network.graph
claim = traffic.next_claim(second, list(reversed(graph.nodes)), 0)
print([n.id for n in graph.nodes])
print([item.resource.id for item in claim.items])
print([entity.id for entity in env.entities.live()])
"""


def test_graph_nodes_order_stable_across_hash_seeds() -> None:
    outputs = set()
    for hash_seed in ("0", "1", "123", "4242"):
        completed = subprocess.run(
            [sys.executable, "-c", _HASH_SEED_SCRIPT],
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            capture_output=True,
            text=True,
            check=False,
            cwd=Path(__file__).parent,
        )
        assert completed.returncode == 0, completed.stderr
        outputs.add(completed.stdout)
    assert len(outputs) == 1
    graph_nodes, claim, live = outputs.pop().splitlines()
    names = ["n07", "n03", "n11", "n00", "n05", "n09", "n01", "n12", "n04", "n08", "n02", "n10", "n06"]
    assert graph_nodes == repr(names)  # insertion order
    assert claim == repr(["n06~n10", "n10"])  # the first leg of the reversed line: its segment, then its end node
    segments = sorted("~".join(sorted(pair)) for pair in zip(names, names[1:]))
    # Nodes bound sorted by id, then the segment entities attached at activation in id order.
    assert live == repr(["agv-0", "agv-1", "fleet-0", *sorted(names), *segments])


# --- replay ------------------------------------------------------------------------------------------------


def test_replay_equals_live_for_creation_and_retirement() -> None:
    """The kinds replayed from the events equal the registry's at every event of a run of transfers; requests,
    missions and pallets are no entities, so nothing is retired."""
    env = Environment(seed=3, debug=True)
    replay = ReplayChecker(env)  # subscribed before any entity exists: replay starts from {}
    system = build_simple_system(env, n_agvs=2)
    requests = [system.transfer(sku) for sku in system.source.source]
    late = system.transfer()
    system.coordinator.cancel(late)
    env.run(until=5)
    after_activation = system.transfer()
    env.run()

    assert replay.kinds() == {entity.id: entity.kind for entity in env.entities.live()}
    assert all(
        r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in [*requests, after_activation]
    )
    assert not late.open and late.mission is None
    assert replay.checked.count("entity.retired") == 0
    assert replay.checked.count("entity.created") == len(env.entities.live())
