from __future__ import annotations

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.events import DecisionApplied, ParkingEntered
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import NearestIdle, NearestParking
from simulatte.intralogistics.routing import FastestRouter
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.layout import NodeRef

from tests.intralogistics.test_resource_events import FullReplay
from tests.intralogistics.traffic_support import declare


@pytest.fixture
def env() -> Environment:
    return Environment()


@pytest.fixture
def parking_node(env: Environment) -> NodeRef:
    """The node ``PARK`` at the origin, declared as the network of `env`'s layout."""
    return declare(env, LayoutGraph([Node(id="PARK", x=0.0, y=0.0)], [])).ref("PARK")


@pytest.fixture
def agv_type() -> AGVType:
    return AGVType(
        name="test-agv",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=100.0,
    )


def _make_agv(env: Environment, agv_type: AGVType, agv_id: str | None = None) -> AGV:
    return AGV(env=env, agv_type=agv_type, agv_id=agv_id)


class TestAvailableCapacity:
    def test_full_capacity_when_empty(self, env: Environment, parking_node: NodeRef) -> None:
        """The available places equal the capacity when no AGV is parked."""
        area = ParkingArea(env=env, name="P1", node=parking_node, capacity=3)
        assert area.available == 3

    def test_decremented_after_a_reservation(self, env: Environment, parking_node: NodeRef, agv_type: AGVType) -> None:
        """The available places decrease by one when a place is reserved."""
        area = ParkingArea(env=env, name="P1", node=parking_node, capacity=2)
        agv = _make_agv(env, agv_type, agv_id="AGV-1")
        env.activate()
        area.reserve(agv)
        assert area.available == 1

    def test_restored_after_leave(self, env: Environment, parking_node: NodeRef, agv_type: AGVType) -> None:
        """The available places are restored after a parked AGV leaves."""
        area = ParkingArea(env=env, name="P1", node=parking_node, capacity=1)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=parking_node)
        area.arrive(agv)  # starts parked
        env.activate()
        assert area.available == 0
        area.leave(agv)
        assert area.available == 1

    def test_an_area_has_at_least_one_place(self, env: Environment, parking_node: NodeRef) -> None:
        with pytest.raises(ValueError, match='"capacity" must be > 0'):
            ParkingArea(env=env, name="P1", node=parking_node, capacity=0)


class TestRepr:
    def test_repr_contains_name(self, env: Environment, parking_node: NodeRef) -> None:
        """Repr includes the parking area name."""
        area = ParkingArea(env=env, name="Main-Parking", node=parking_node, capacity=5)
        env.layout.prepare()  # the repr names the node, a physical field
        r = repr(area)
        assert "Main-Parking" in r
        assert "ParkingArea" in r


# ── Parking after a mission, chosen by route cost ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("fast", [False, True])
def test_nearest_parking_ranks_areas_by_the_fleets_router(agv_type: AGVType, fast: bool) -> None:
    """One transfer between two buffers on ``S``, then the vehicle parks: area ``P-slow`` is 10 m away behind a 0.5 m/s
    limit (20 s), ``P-fast`` 15 m away (7.5 s at 2 m/s): the default router's cost sends it to ``P-slow``, the fastest
    one's to ``P-fast``."""
    env = Environment()
    s, p, q = Node("S", 0.0, 0.0), Node("P", 10.0, 0.0), Node("Q", 0.0, 15.0)
    world = declare(env, LayoutGraph([s, p, q], [Arc(s, p, speed_limit=0.5), Arc(s, q)]))
    sku = SKU(id="A", weight=1.0, volume=0.1)
    origin = Buffer(env=env, name="O", node=world.ref("S"), capacity=1, initial={sku: 1}, pick_time=1.0)
    destination = Buffer(env=env, name="D", node=world.ref("S"), capacity=1, put_time=1.0)
    agv = AGV(env=env, agv_type=agv_type, initial_node=world.ref("S"))
    areas = [
        ParkingArea(env=env, name=name, node=world.ref(node), capacity=1)
        for name, node in (("P-slow", "P"), ("P-fast", "Q"))
    ]
    fleet = Fleet(
        env=env,
        graph=world.graph,
        vehicles=[agv],
        parking_areas=areas,
        router=FastestRouter() if fast else None,
    )
    replay = FullReplay(env, from_snapshot=True)
    coordinator = Coordinator(
        env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
    )
    pallet = origin.positions[0].pallet
    assert pallet is not None
    coordinator.request(pallet, destination)
    env.run()
    chosen = areas[1] if fast else areas[0]
    decisions = [(e.slot, e.decision, tuple(e.subjects)) for e in replay.of(DecisionApplied)]
    assert [d[:2] for d in decisions] == [("dispatch", "assign"), ("rest", "send")]
    assert decisions[1][2] == (agv.id, chosen.id)
    assert agv.current_node is not None and agv.current_node.id == ("Q" if fast else "P")
    assert chosen.parked == (agv,) and [e.area for e in replay.of(ParkingEntered)] == [chosen.id]
