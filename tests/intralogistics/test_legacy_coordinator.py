"""Tests of 0.18.0's ``FleetCoordinator``, kept unchanged from ``test_coordinator.py`` while the old layer exists
(plan 1c, Task 14; acceptance record, Task 14): the tests whose lines of the old layer no migrated test covers, so that
the suite keeps its coverage floor until Task 18 deletes this module with ``FleetCoordinator``, ``Warehouse`` and
``TransferOrder``. ``TestResumeDeliveryWithHooksAndCollector``, which attached ``FleetTimeSeries``, was deleted by
Task 16 with load recovery and the hooks (design §5.8). Their classes, helpers and bodies are copied verbatim; the
classes keep only the chosen tests."""

from __future__ import annotations

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.fleet import FleetCoordinator
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.order import OrderStatus, TransferOrder
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.events import (
    AgvRouted,
    OrderStatusChanged,
    TrafficWaitStuck,
)
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import Route, RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.traffic import TrafficView
from simulatte.intralogistics.warehouse import Warehouse
from tests.intralogistics.traffic_support import declare


# ---------------------------------------------------------------------------
# Shared test fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def env() -> Environment:
    return Environment()


@pytest.fixture
def sku_a() -> SKU:
    return SKU(id="SKU-A", weight=5.0, volume=0.1)


@pytest.fixture
def simple_speed() -> TrapezoidalProfile:
    """Constant-speed profile: max_speed=10, instant accel/decel."""
    return TrapezoidalProfile(max_speed=10.0, acceleration=1000.0, deceleration=1000.0)


class Severable(ShortestDistanceRouter):
    """The shortest-distance router, with no route over a severed leg: `severed` holds ``(source id, target id)``
    pairs, added during the run where the graph of a layout, which is frozen, cannot lose its arcs."""

    def __init__(self) -> None:
        super().__init__()
        self.severed: set[tuple[str, str]] = set()

    def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
        found = super().route(request, view)
        if found is None or any((u.id, v.id) in self.severed for u, v in zip(found.nodes, found.nodes[1:])):
            return None
        return found

    def sever(self, graph: LayoutGraph, node: Node, *neighbours: Node) -> None:
        """Sever every leg out of `node` when no `neighbours` are named, else the legs between `node` and each."""
        if neighbours:
            for other in neighbours:
                self.severed |= {(node.id, other.id), (other.id, node.id)}
        else:
            self.severed |= {(node.id, other.id) for other in graph.neighbors(node)}


def _four_arc_line() -> tuple[Node, Node, Node, LayoutGraph]:
    """``ORIGIN -- A -- MID -- B -- DEST`` with 25 m arcs; returns ORIGIN, MID, DEST and the graph."""
    names = ("ORIGIN", "A", "MID", "B", "DEST")
    nodes = [Node(id=name, x=25.0 * i, y=0.0) for i, name in enumerate(names)]
    graph = LayoutGraph(nodes, [Arc(source=u, target=v) for u, v in zip(nodes, nodes[1:])])
    return nodes[0], nodes[2], nodes[4], graph


def _make_agv_type(speed: TrapezoidalProfile, length: float | None = None) -> AGVType:
    return AGVType(
        name="test-type",
        speed_profile=speed,
        battery_capacity=1000.0,
        weight_capacity=100.0,
        volume_capacity=10.0,
        load_time=1.0,
        unload_time=1.0,
        low_battery_threshold=0.2,
        critical_battery_threshold=0.05,
        length=length,
    )


def _build_simple_system(
    env: Environment,
    sku: SKU,
    speed: TrapezoidalProfile,
    *,
    battery_capacity: float = 1000.0,
    initial_battery: float | None = None,
    origin_inventory: int = 100,
) -> tuple[FleetCoordinator, AGV, Warehouse, Warehouse]:
    """Build a minimal 3-node linear graph: WH_A(out) -- corridor -- WH_B(in).

    WH_A has output_bay=node_a_out, WH_B has input_bay=node_b_in.
    """
    node_a_out = Node(id="WH_A_OUT", x=0.0, y=0.0)
    node_corridor = Node(id="CORRIDOR", x=5.0, y=0.0)
    node_b_in = Node(id="WH_B_IN", x=10.0, y=0.0)

    arcs = [
        Arc(source=node_a_out, target=node_corridor),
        Arc(source=node_corridor, target=node_b_in),
    ]
    graph = LayoutGraph([node_a_out, node_corridor, node_b_in], arcs)
    world = declare(env, graph)

    wh_a = Warehouse(
        env=env,
        name="WH-A",
        input_bays=[world.ref("WH_A_OUT")],
        output_bays=[world.ref("WH_A_OUT")],
        n_slots=2,
        products=[sku],
        initial_inventory={sku: origin_inventory},
        pick_time=1.0,
        put_time=1.0,
    )

    wh_b = Warehouse(
        env=env,
        name="WH-B",
        input_bays=[world.ref("WH_B_IN")],
        output_bays=[world.ref("WH_B_IN")],
        n_slots=2,
        products=[sku],
        initial_inventory={sku: 0},
        pick_time=1.0,
        put_time=1.0,
    )

    agv_type = AGVType(
        name="test-type",
        speed_profile=speed,
        battery_capacity=battery_capacity,
        weight_capacity=100.0,
        volume_capacity=10.0,
        load_time=1.0,
        unload_time=1.0,
        low_battery_threshold=0.2,
        critical_battery_threshold=0.05,
    )
    agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("WH_A_OUT"))
    if initial_battery is not None:
        agv.battery.level = initial_battery

    coordinator = FleetCoordinator(
        env=env,
        graph=world.graph,
        fleet=[agv],
        warehouses=[wh_a, wh_b],
        charging_stations=[],
    )

    return coordinator, agv, wh_a, wh_b


# ===========================================================================
# Sub-commit 1: Basic lifecycle tests
# ===========================================================================


class TestBasicLifecycle:
    """Order goes through PENDING -> DISPATCHED -> PICKING -> IN_TRANSIT -> DELIVERING -> COMPLETED."""

    def test_full_order_lifecycle(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        assert order.status == OrderStatus.PENDING
        assert order.created_at == 0.0

        coordinator.submit(order)
        env.run()

        # Order completed
        assert order.status == OrderStatus.COMPLETED
        # Timestamps set
        assert order.dispatched_at is not None
        assert order.picked_at is not None
        assert order.delivered_at is not None
        assert order.dispatched_at <= order.picked_at <= order.delivered_at


# ===========================================================================
# Sub-commit 2: Cancellation and battery
# ===========================================================================


def _build_system_with_charger(
    env: Environment,
    sku: SKU,
    speed: TrapezoidalProfile,
    *,
    battery_capacity: float = 1000.0,
    initial_battery: float | None = None,
    origin_inventory: int = 100,
) -> tuple[FleetCoordinator, AGV, Warehouse, Warehouse, ChargingStation]:
    """3-node linear graph with a charging station at the corridor node."""
    node_a_out = Node(id="WH_A_OUT", x=0.0, y=0.0)
    node_corridor = Node(id="CORRIDOR", x=5.0, y=0.0)
    node_b_in = Node(id="WH_B_IN", x=10.0, y=0.0)

    arcs = [
        Arc(source=node_a_out, target=node_corridor),
        Arc(source=node_corridor, target=node_b_in),
    ]
    graph = LayoutGraph([node_a_out, node_corridor, node_b_in], arcs)
    world = declare(env, graph)

    wh_a = Warehouse(
        env=env,
        name="WH-A",
        input_bays=[world.ref("WH_A_OUT")],
        output_bays=[world.ref("WH_A_OUT")],
        n_slots=2,
        products=[sku],
        initial_inventory={sku: origin_inventory},
        pick_time=1.0,
        put_time=1.0,
    )

    wh_b = Warehouse(
        env=env,
        name="WH-B",
        input_bays=[world.ref("WH_B_IN")],
        output_bays=[world.ref("WH_B_IN")],
        n_slots=2,
        products=[sku],
        initial_inventory={sku: 0},
        pick_time=1.0,
        put_time=1.0,
    )

    charger = ChargingStation(
        env=env,
        name="CS-1",
        node=world.ref("CORRIDOR"),
        n_slots=1,
    )

    agv_type = AGVType(
        name="test-type",
        speed_profile=speed,
        battery_capacity=battery_capacity,
        weight_capacity=100.0,
        volume_capacity=10.0,
        load_time=1.0,
        unload_time=1.0,
        low_battery_threshold=0.2,
        critical_battery_threshold=0.05,
    )
    agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("WH_A_OUT"))
    if initial_battery is not None:
        agv.battery.level = initial_battery

    coordinator = FleetCoordinator(
        env=env,
        graph=world.graph,
        fleet=[agv],
        warehouses=[wh_a, wh_b],
        charging_stations=[charger],
    )

    return coordinator, agv, wh_a, wh_b, charger


class TestCancellation:
    """Cancellation tests for orders in various states."""

    def test_cancel_mid_travel_before_pickup(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """Cancel an order while AGV is traveling empty (before pickup).
        Order should be CANCELLED, AGV should go IDLE.
        """
        # Build a graph where the AGV starts far away so travel takes time
        node_far = Node(id="FAR", x=0.0, y=0.0)
        node_a_out = Node(id="WH_A_OUT", x=100.0, y=0.0)
        node_b_in = Node(id="WH_B_IN", x=110.0, y=0.0)
        arcs = [
            Arc(source=node_far, target=node_a_out),
            Arc(source=node_a_out, target=node_b_in),
        ]
        graph = LayoutGraph([node_far, node_a_out, node_b_in], arcs)
        world = declare(env, graph)

        wh_a = Warehouse(
            env=env,
            name="WH-A",
            input_bays=[world.ref("WH_A_OUT")],
            output_bays=[world.ref("WH_A_OUT")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_b = Warehouse(
            env=env,
            name="WH-B",
            input_bays=[world.ref("WH_B_IN")],
            output_bays=[world.ref("WH_B_IN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )
        agv_type = AGVType(
            name="test-type",
            speed_profile=simple_speed,
            battery_capacity=10000.0,
            weight_capacity=100.0,
            volume_capacity=10.0,
            load_time=1.0,
            unload_time=1.0,
        )
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("FAR"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_a, wh_b],
            charging_stations=[],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)

        # Travel to WH_A_OUT is 100 units at speed 10 = ~10 time units. Cancel at t=1.
        def cancel_later():
            yield env.timeout(1.0)
            coordinator.cancel(order)

        env.process(cancel_later())
        env.run()

        assert order.status == OrderStatus.CANCELLED
        assert agv.state == AGVState.IDLE

    def test_cancel_completed_order_is_noop(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """Cancelling an already completed order doesn't raise."""
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert order.status == OrderStatus.COMPLETED
        # Cancel after completion — should not raise
        coordinator.cancel(order)
        assert order.status == OrderStatus.COMPLETED  # terminal status is immutable

    def test_cancel_pending_order(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        """Cancel a pending (queued) order."""
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed, origin_inventory=200)
        order1 = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        order2 = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        env.activate()  # submissions before activation are deferred
        coordinator.submit(order1)
        coordinator.submit(order2)

        # order2 is pending — cancel it
        coordinator.cancel(order2)
        assert order2.status == OrderStatus.CANCELLED
        assert order2 not in coordinator._pending_queue

    def test_an_order_cancelled_at_the_instant_of_its_dispatch_stays_cancelled(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """The AGV stands on the origin, so the mission's first travel arrives without yielding. The cancellation
        comes before the mission process has run: the mission must not pick, re-queue or dispatch the order again."""
        from tests.intralogistics.traffic_support import FullReplay

        replay = FullReplay(env)
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed, origin_inventory=20)
        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        env.activate()

        def submit_and_cancel():
            yield env.timeout(1.0)
            coordinator.submit(order)  # dispatched at once to the idle AGV on the origin
            assert order.status is OrderStatus.DISPATCHED
            coordinator.cancel(order)

        env.process(submit_and_cancel())
        env.run()

        assert order.status is OrderStatus.CANCELLED
        statuses = [(e.status, e.reason) for e in replay.of(OrderStatusChanged) if e.order == order.id]
        assert statuses[-2:] == [("DISPATCHED", "dispatched"), ("CANCELLED", "cancelled")]
        assert [status for status, _ in statuses].count("CANCELLED") == 1
        assigned = [e for e in replay.events if e.type_name == "order.assigned" and e.order == order.id]
        assert len(assigned) == 1
        assert agv.state is AGVState.IDLE and agv.current_load is None and agv.order is None
        assert wh_a.get_inventory_level(sku_a) == 20 and wh_b.get_inventory_level(sku_a) == 0
        assert not coordinator._pending_queue and not coordinator._active_missions
        assert not env.entities.is_live(order)


class TestBattery:
    """Battery management: low-battery charging at rest, and an empty battery that fails the run."""

    def test_low_battery_after_mission_triggers_charge(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """AGV with low battery after mission should charge before going idle."""
        # Use depletion that consumes battery based on distance (1 unit per distance unit)
        # Total travel: ~10 units (WH_A_OUT to CORRIDOR to WH_B_IN).
        # With battery_capacity=100 and initial=25, after mission the battery
        # will be low (< 20%).
        coordinator, agv, wh_a, wh_b, charger = _build_system_with_charger(
            env, sku_a, simple_speed, battery_capacity=100.0, initial_battery=25.0
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        # After mission + charging, AGV should be idle with full battery
        assert agv.state == AGVState.IDLE
        assert order.status == OrderStatus.COMPLETED
        # Battery should have been recharged
        assert agv.battery.level_pct > 0.2


# ===========================================================================
# Sub-commit 3: Hooks, replenishment, pending queue, fleet metrics
# ===========================================================================


class TestLifecycleHooks:
    """Lifecycle hooks fire at the right times."""

    def test_on_delivery_complete_fires(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        delivered: list[tuple[TransferOrder, AGV]] = []
        coordinator.on_delivery_complete(lambda o, a: delivered.append((o, a)))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert len(delivered) == 1
        assert delivered[0][0] is order
        assert delivered[0][1] is agv

    def test_on_agv_idle_fires(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        idle_events: list[AGV] = []
        coordinator.on_agv_idle(lambda a: idle_events.append(a))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert len(idle_events) >= 1
        assert idle_events[0] is agv

    def test_on_order_dispatched_fires(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        dispatched: list[tuple[TransferOrder, AGV]] = []
        coordinator.on_order_dispatched(lambda o, a: dispatched.append((o, a)))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert len(dispatched) == 1
        assert dispatched[0][0] is order

    def test_on_pickup_complete_fires(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        pickups: list[tuple[TransferOrder, AGV]] = []
        coordinator.on_pickup_complete(lambda o, a: pickups.append((o, a)))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert len(pickups) == 1
        assert pickups[0][0] is order


class TestPendingQueue:
    """Pending queue: orders dispatched when AGVs become available."""

    def test_second_order_completes_after_first(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """With 1 AGV and 2 orders, the second completes after the first."""
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed, origin_inventory=200)
        order1 = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        order2 = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)

        coordinator.submit(order1)
        coordinator.submit(order2)

        env.run()

        assert order1.status == OrderStatus.COMPLETED
        assert order2.status == OrderStatus.COMPLETED
        assert order1.delivered_at is not None
        assert order2.delivered_at is not None
        assert order2.delivered_at > order1.delivered_at


class TestFleetMetrics:
    """Fleet convenience methods."""

    def test_fleet_time_allocation_sums_to_one(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        alloc = coordinator.fleet_time_allocation()
        total = sum(alloc.values())
        assert total == pytest.approx(1.0, abs=0.01)


class TestReplenishment:
    """Replenishment policy periodic check."""

    def test_periodic_replenishment(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        """Periodic replenishment check creates and submits orders when inventory is low."""
        from simulatte.intralogistics.policies import ReorderPointPolicy

        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed, origin_inventory=200)
        # Put initial inventory in WH-B so it can serve as source
        wh_b.inventory[sku_a]._level = 100

        # Set up reorder policy: when WH-A drops below 150, reorder 10 from WH-B
        # (10 * 5kg = 50kg, within the default AGV capacity)
        policy = ReorderPointPolicy(
            thresholds={sku_a: 150},
            reorder_quantity={sku_a: 10},
        )

        coordinator.add_replenishment_policy(policy, wh_a, check_interval=10.0)

        # First drain some inventory from WH-A
        def drain():
            yield from wh_a.pick(sku_a, 60)  # WH-A goes to 140 < 150

        env.process(drain())
        # Run for enough time for one replenishment check
        env.run(until=15.0)

        # The replenishment policy should have submitted an order
        # (either already dispatched or in pending queue)
        # Check that WH-A is being restocked or there's an active/pending order
        has_replenishment = (
            len(coordinator._active_missions) > 0
            or len(coordinator._pending_queue) > 0
            or wh_a.get_inventory_level(sku_a) > 140
        )
        assert has_replenishment


# ===========================================================================
# Batch 1: _travel() correctness fixes
# ===========================================================================


class TestTravelCorrectness:
    """Tests for Batch 1 _travel() correctness fixes."""

    def test_no_path_mission_order_failed(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        """T1: When origin and destination are disconnected, order should be FAILED."""
        # Two disconnected subgraphs: AGV starts at node_a_out, destination is on
        # a separate island with no connecting arc.
        node_a_out = Node(id="WH_A_OUT", x=0.0, y=0.0)
        node_b_in = Node(id="WH_B_IN", x=100.0, y=100.0)

        # No arcs connecting them — they are disconnected
        graph = LayoutGraph([node_a_out, node_b_in], [])
        world = declare(env, graph)

        wh_a = Warehouse(
            env=env,
            name="WH-A",
            input_bays=[world.ref("WH_A_OUT")],
            output_bays=[world.ref("WH_A_OUT")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_b = Warehouse(
            env=env,
            name="WH-B",
            input_bays=[world.ref("WH_B_IN")],
            output_bays=[world.ref("WH_B_IN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("WH_A_OUT"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_a, wh_b],
            charging_stations=[],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert order.status == OrderStatus.FAILED
        assert agv.state == AGVState.IDLE

    def test_two_agvs_on_a_line_both_complete(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """Two AGVs dispatched at once along a line with node capacity 2 travel one behind the other under
        ``ReservationController``: no path check fails the second order any more."""
        node_a = Node(id="A", x=0.0, y=0.0)
        node_b = Node(id="B", x=5.0, y=0.0)
        node_c = Node(id="C", x=10.0, y=0.0)
        graph = LayoutGraph([node_a, node_b, node_c], [Arc(source=node_a, target=node_b), Arc(node_b, node_c)])
        world = declare(env, graph)
        traffic = ReservationController(graph=world.graph, env=env, node_capacity=2)
        wh_a = Warehouse(
            env=env,
            name="WH-A",
            input_bays=[world.ref("A")],
            output_bays=[world.ref("A")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 200},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_c = Warehouse(
            env=env,
            name="WH-C",
            input_bays=[world.ref("C")],
            output_bays=[world.ref("C")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )
        agv_type = _make_agv_type(simple_speed, length=0.0)
        agv1 = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("A"))
        agv2 = AGV(env=env, agv_type=agv_type, agv_id="AGV-2", initial_node=world.ref("A"))
        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv1, agv2],
            warehouses=[wh_a, wh_c],
            charging_stations=[],
            traffic_controller=traffic,
        )
        order1 = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_c)
        order2 = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_c)
        coordinator.submit(order1)
        coordinator.submit(order2)
        env.run()

        assert order1.status == OrderStatus.COMPLETED
        assert order2.status == OrderStatus.COMPLETED

    def test_a_router_without_route_fails_the_order_cleanly(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        class NoRoute:
            def route(self, request: RouteRequest, view: TrafficView) -> None:
                return None

        node_a = Node(id="A", x=0.0, y=0.0)
        node_b = Node(id="B", x=10.0, y=0.0)
        graph = LayoutGraph([node_a, node_b], [Arc(source=node_a, target=node_b)])
        world = declare(env, graph)

        wh_a = Warehouse(
            env=env,
            name="WH-A",
            input_bays=[world.ref("A")],
            output_bays=[world.ref("A")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_b = Warehouse(
            env=env,
            name="WH-B",
            input_bays=[world.ref("B")],
            output_bays=[world.ref("B")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )
        agv = AGV(env=env, agv_type=_make_agv_type(simple_speed), agv_id="AGV-1", initial_node=world.ref("B"))
        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_a, wh_b],
            charging_stations=[],
            router=NoRoute(),
        )

        order = coordinator.create_order(sku=sku_a, quantity=1, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert order.status == OrderStatus.FAILED
        assert agv.state == AGVState.IDLE

    def test_blocked_by_an_idle_agv_the_order_waits_and_the_run_ends(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """An idle AGV on the only way blocks the delivery. Traffic fails no order (spec §8.4): the traveler waits
        at its node, is reviewed once 30 after the wait started and reported stuck, and with nothing changing no
        timer is left, so ``env.run()`` returns.

        Graph:  START -- CHOKE -- END
        """
        node_start = Node(id="START", x=0.0, y=0.0)
        node_choke = Node(id="CHOKE", x=5.0, y=0.0)
        node_end = Node(id="END", x=10.0, y=0.0)

        arcs = [
            Arc(source=node_start, target=node_choke),
            Arc(source=node_choke, target=node_end),
        ]
        graph = LayoutGraph([node_start, node_choke, node_end], arcs)
        world = declare(env, graph)
        traffic = ReservationController(graph=world.graph, env=env)

        wh_start = Warehouse(
            env=env,
            name="WH-START",
            input_bays=[world.ref("START")],
            output_bays=[world.ref("START")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_end = Warehouse(
            env=env,
            name="WH-END",
            input_bays=[world.ref("END")],
            output_bays=[world.ref("END")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed, length=1.0)
        agv_blocker = AGV(env=env, agv_type=agv_type, agv_id="blocker", initial_node=world.ref("CHOKE"))
        agv_traveler = AGV(env=env, agv_type=agv_type, agv_id="traveler", initial_node=world.ref("START"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv_traveler, agv_blocker],
            warehouses=[wh_start, wh_end],
            charging_stations=[],
            traffic_controller=traffic,
        )
        stuck: list[TrafficWaitStuck] = []
        env.bus.subscribe(stuck.append, (TrafficWaitStuck,))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_start, destination=wh_end)
        coordinator.submit(order)
        env.run()

        assert env.now == 32.0  # loaded at 2, reviewed at 32
        assert order.status == OrderStatus.IN_TRANSIT
        assert agv_traveler.current_node == world.node("START")
        assert [(event.t, event.agv) for event in stuck] == [(32.0, "traveler")]


# ===========================================================================
# Batch 2: Interrupt safety and inventory rollback
# ===========================================================================


class TestInterruptSafety:
    """Tests for H3, M2, H4, H5: interrupt safety and resource cleanup."""

    def test_interrupt_during_pick_rolls_back_inventory(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """H5: Interrupting a mission during warehouse.pick() (after
        container.get but before agv.current_load assignment) should
        roll back inventory via the committed picks mechanism.

        The AGV starts at origin. Pick begins with inventory.get(qty),
        then slot request, then timeout(pick_time=1.0). Interrupt during
        that timeout window.
        """
        node_origin = Node(id="ORIGIN", x=0.0, y=0.0)
        node_dest = Node(id="DEST", x=50.0, y=0.0)

        arcs = [Arc(source=node_origin, target=node_dest)]
        graph = LayoutGraph([node_origin, node_dest], arcs)
        world = declare(env, graph)

        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("ORIGIN")],
            output_bays=[world.ref("ORIGIN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=2.0,  # 2s pick time to widen the window
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("DEST")],
            output_bays=[world.ref("DEST")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("ORIGIN"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # AGV is at origin, so no empty travel. Pick starts immediately:
        # inventory.get(10) is instant (100 in stock), slot request is instant,
        # then timeout(2.0) for pick_time. Interrupt at t=1.0 — mid-pick.
        def cancel_later():
            yield env.timeout(1.0)
            coordinator.cancel(order)

        env.process(cancel_later())
        env.run()

        assert order.status == OrderStatus.CANCELLED
        assert agv.state == AGVState.IDLE
        assert agv.current_load is None
        # Committed pick should have been rolled back synchronously.
        assert wh_origin.get_inventory_level(sku_a) == 100

    def test_cancel_pick_wait_does_not_consume_later_restock(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """Cancelling while pick waits for stock cancels the pending Container.get."""
        coordinator, agv, wh_origin, wh_dest = _build_simple_system(
            env,
            sku_a,
            simple_speed,
            origin_inventory=0,
        )
        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        def cancel_then_restock():
            yield env.timeout(1.0)
            coordinator.cancel(order)
            yield from wh_origin.put(sku_a, 10)

        env.process(cancel_then_restock())
        env.run()

        assert order.status == OrderStatus.CANCELLED
        assert agv.current_load is None
        assert wh_origin.get_inventory_level(sku_a) == 10
        assert wh_dest.get_inventory_level(sku_a) == 0

    def test_cancel_during_travel_comes_to_rest_at_the_first_node_it_can(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """T4: Cancelling a mission mid-arc lets the AGV pass the end of that arc at speed and rest at the first node
        a braking distance (0.05 m) beyond it, END here (spec §8.3). It then holds END only.

        Graph:  FAR -- NEXT -- END (AGV starts at FAR, origin warehouse
        output bay is at END, so AGV must travel through NEXT).
        """
        node_far = Node(id="FAR", x=0.0, y=0.0)
        node_next = Node(id="NEXT", x=5.0, y=0.0)
        node_end = Node(id="END", x=10.0, y=0.0)

        arcs = [
            Arc(source=node_far, target=node_next),
            Arc(source=node_next, target=node_end),
        ]
        graph = LayoutGraph([node_far, node_next, node_end], arcs)
        world = declare(env, graph)

        traffic = ReservationController(graph=world.graph, env=env)

        # Origin warehouse is at END so the AGV must travel FAR -> NEXT -> END
        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("END")],
            output_bays=[world.ref("END")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("FAR")],
            output_bays=[world.ref("FAR")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed, length=0.0)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("FAR"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
            traffic_controller=traffic,
        )

        # Let initial placement complete
        env.run(until=0.001)
        assert traffic.view.holders(world.node("FAR")) == (agv,)

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # Travel from FAR to END in one run of 10 m at 10 m/s. Cancel at t=0.2, mid-arc.
        def cancel_later():
            yield env.timeout(0.2)
            coordinator.cancel(order)

        env.process(cancel_later())
        env.run()

        assert agv.current_node == world.node("END")
        assert [resource.id for resource in traffic.ledger.held(agv)] == ["END"]
        assert traffic.view.holders(world.node("FAR")) == traffic.view.holders(world.node("NEXT")) == ()
        assert order.status == OrderStatus.CANCELLED
        assert agv.state == AGVState.IDLE

    def test_cancel_after_pickup_returns_inventory_to_origin(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """T3: When the AGV is cancelled during loaded travel (after pickup),
        inventory should be returned to the origin warehouse.

        Graph: ORIGIN -- MID -- DEST (longer to widen the loaded-travel window).
        """
        node_origin = Node(id="ORIGIN", x=0.0, y=0.0)
        node_mid = Node(id="MID", x=50.0, y=0.0)
        node_dest = Node(id="DEST", x=100.0, y=0.0)

        arcs = [
            Arc(source=node_origin, target=node_mid),
            Arc(source=node_mid, target=node_dest),
        ]
        graph = LayoutGraph([node_origin, node_mid, node_dest], arcs)
        world = declare(env, graph)

        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("ORIGIN")],
            output_bays=[world.ref("ORIGIN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("DEST")],
            output_bays=[world.ref("DEST")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("ORIGIN"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # AGV starts at origin. pick_time=1.0, load_time=1.0, then loaded travel.
        # Travel to MID: distance=50, speed=10 -> 5.0s.
        # Pickup finishes at ~2.0 (pick_time=1 + load_time=1).
        # Cancel at t=4.0 — during loaded travel.
        def cancel_later():
            yield env.timeout(4.0)
            coordinator.cancel(order)

        env.process(cancel_later())
        env.run()

        assert order.status == OrderStatus.CANCELLED
        assert agv.state == AGVState.IDLE
        assert agv.current_load is None
        # AGV should have navigated back to origin
        assert agv.current_node == world.node("ORIGIN")
        # Inventory should be returned to origin synchronously.
        assert wh_origin.get_inventory_level(sku_a) == 100
        assert wh_dest.get_inventory_level(sku_a) == 0


class TestChargingHookSignature:
    """S7: Charging hooks fire with (AGV, ChargingStation) signature."""

    def test_charging_hooks_receive_agv_and_station(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """Register charging started/complete hooks. Verify they receive both
        the AGV and ChargingStation arguments."""
        coordinator, agv, wh_a, wh_b, charger = _build_system_with_charger(
            env, sku_a, simple_speed, battery_capacity=100.0, initial_battery=25.0
        )

        started_args: list[tuple[AGV, ChargingStation]] = []
        complete_args: list[tuple[AGV, ChargingStation]] = []

        coordinator.on_charging_started(lambda a, cs: started_args.append((a, cs)))
        coordinator.on_charging_complete(lambda a, cs: complete_args.append((a, cs)))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert order.status == OrderStatus.COMPLETED
        # Charging hooks should have fired with both AGV and station
        assert len(started_args) >= 1
        assert started_args[0][0] is agv
        assert started_args[0][1] is charger
        assert len(complete_args) >= 1
        assert complete_args[0][0] is agv
        assert complete_args[0][1] is charger


class TestOnLowBatteryOverride:
    """S8: on_low_battery callback overrides default charging."""

    def test_on_low_battery_callback_overrides_default_charging(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """When on_low_battery returns a generator, default charging (travel to
        station + recharge) is skipped. Verify station.total_recharges == 0."""
        node_a_out = Node(id="WH_A_OUT", x=0.0, y=0.0)
        node_corridor = Node(id="CORRIDOR", x=5.0, y=0.0)
        node_b_in = Node(id="WH_B_IN", x=10.0, y=0.0)

        arcs = [
            Arc(source=node_a_out, target=node_corridor),
            Arc(source=node_corridor, target=node_b_in),
        ]
        graph = LayoutGraph([node_a_out, node_corridor, node_b_in], arcs)
        world = declare(env, graph)

        wh_a = Warehouse(
            env=env,
            name="WH-A",
            input_bays=[world.ref("WH_A_OUT")],
            output_bays=[world.ref("WH_A_OUT")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_b = Warehouse(
            env=env,
            name="WH-B",
            input_bays=[world.ref("WH_B_IN")],
            output_bays=[world.ref("WH_B_IN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        charger = ChargingStation(
            env=env,
            name="CS-1",
            node=world.ref("CORRIDOR"),
            n_slots=1,
        )

        callback_called = False

        def custom_low_battery(agv: AGV):
            nonlocal callback_called
            callback_called = True
            # Custom handler: just recharge the battery directly (no station)
            agv.battery.level = agv.battery.capacity
            yield env.timeout(1.0)

        agv_type = AGVType(
            name="test-type",
            speed_profile=simple_speed,
            battery_capacity=100.0,
            weight_capacity=100.0,
            volume_capacity=10.0,
            load_time=1.0,
            unload_time=1.0,
            low_battery_threshold=0.2,
            critical_battery_threshold=0.05,
        )
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("WH_A_OUT"))
        agv.battery.level = 25.0  # Will be low after mission

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_a, wh_b],
            charging_stations=[charger],
            on_low_battery=custom_low_battery,
        )

        # Track whether default charging hooks fired
        charging_started_calls: list[tuple[AGV, ChargingStation]] = []
        coordinator.on_charging_started(lambda a, cs: charging_started_calls.append((a, cs)))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert order.status == OrderStatus.COMPLETED
        assert callback_called, "on_low_battery callback should have been called"
        # Default charging should NOT have been invoked
        assert charger.total_recharges == 0, (
            "Default charging should be skipped when on_low_battery returns a generator"
        )
        assert charging_started_calls == [], "Default charging hook should not fire when on_low_battery overrides"


# ===========================================================================
# Batch 4: Spec Compliance — Policies & Metrics
# ===========================================================================


class TestUnfulfillableOrderRetries:
    """S4: Unfulfillable orders are marked FAILED after max dispatch retries."""

    def test_unfulfillable_order_fails_after_max_retries(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """An order whose SKU weight exceeds all AGV capacities can never be
        dispatched. After enough pending-queue checks (driven by other
        orders completing), it should be marked FAILED."""
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed, origin_inventory=200)
        # Override max_dispatch_retries to a small value for the test
        coordinator._max_dispatch_retries = 3

        # Create a heavy SKU that exceeds the AGV's weight capacity (100.0)
        heavy_sku = SKU(id="HEAVY", weight=200.0, volume=0.01)
        # Add the heavy SKU to warehouse inventory so it is a valid product
        wh_a.inventory[heavy_sku] = wh_a.inventory[sku_a].__class__(env=env, capacity=100)
        wh_a.inventory[heavy_sku]._level = 50

        unfulfillable_order = coordinator.create_order(sku=heavy_sku, quantity=1, origin=wh_a, destination=wh_b)
        env.activate()  # submissions before activation are deferred
        coordinator.submit(unfulfillable_order)
        assert unfulfillable_order.status == OrderStatus.PENDING

        # Now submit and complete 3 normal orders to drive pending-queue checks
        for _ in range(3):
            normal_order = coordinator.create_order(sku=sku_a, quantity=1, origin=wh_a, destination=wh_b)
            coordinator.submit(normal_order)
            env.run()

        # After 3 completed missions (3 pending-queue checks), the unfulfillable
        # order should have been retried 3 times and marked FAILED
        assert unfulfillable_order.status == OrderStatus.FAILED
        assert unfulfillable_order not in coordinator._pending_queue


class TestResumeDeliveryRecovery:
    """S6: ResumeDelivery actually resumes travel after interrupt."""

    def test_resume_delivery_completes_after_interrupt(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """Interrupt a mission after pickup (during loaded travel).
        With ResumeDelivery strategy, the order should eventually complete.

        The line has four 25 m arcs and a reservation controller: at ORIGIN the AGV claims up to MID (the next arc and
        its braking distance), so the interrupt takes effect at MID and the resumed leg MID -> DEST is travelled."""
        from simulatte.intralogistics.policies import ResumeDelivery

        node_origin, node_mid, node_dest, graph = _four_arc_line()
        world = declare(env, graph)
        traffic = ReservationController(graph=world.graph, env=env)
        routed: list[AgvRouted] = []
        env.bus.subscribe(routed.append, (AgvRouted,))

        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("ORIGIN")],
            output_bays=[world.ref("ORIGIN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("DEST")],
            output_bays=[world.ref("DEST")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed, length=0.0)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("ORIGIN"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
            traffic_controller=traffic,
            load_recovery_strategy=ResumeDelivery(),
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # AGV at origin. pick_time=1.0, load_time=1.0 -> pickup done at ~2.0.
        # Loaded travel ORIGIN->A->MID at 10 m/s: at A about 4.5, at MID about 7.
        # Interrupt at t=4.0 — during loaded travel (after pickup); it takes effect at MID.
        def interrupt_later():
            yield env.timeout(4.0)
            process = coordinator._active_missions.get(order.id)
            if process is not None and process.is_alive:
                process.interrupt("test_interrupt")

        env.process(interrupt_later())
        env.run()

        # The order should complete via ResumeDelivery recovery, from MID
        assert [(e.origin, e.destination) for e in routed][-1] == ("MID", "DEST")
        assert order.status == OrderStatus.COMPLETED
        assert order.delivered_at is not None
        assert agv.state == AGVState.IDLE
        assert agv.current_load is None
        # Inventory should have been transferred
        assert wh_origin.get_inventory_level(sku_a) == 90
        assert wh_dest.get_inventory_level(sku_a) == 10


# ===========================================================================
# Batch 5: Test Coverage — closing coverage gaps
# ===========================================================================


class TestFleetEdgeCases:
    """Fleet convenience methods with edge cases."""

    def test_fleet_utilization_empty_fleet(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """fleet_utilization returns 0.0 when fleet is empty (line 220)."""
        node = Node(id="A", x=0.0, y=0.0)
        graph = LayoutGraph([node], [])
        world = declare(env, graph)
        wh = Warehouse(
            env=env,
            name="WH",
            input_bays=[world.ref("A")],
            output_bays=[world.ref("A")],
            n_slots=1,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )
        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[],
            warehouses=[wh],
            charging_stations=[],
        )
        assert coordinator.fleet_utilization == 0.0

    def test_fleet_time_allocation_empty_fleet(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """fleet_time_allocation returns zeros dict when fleet is empty (line 226)."""
        node = Node(id="A", x=0.0, y=0.0)
        graph = LayoutGraph([node], [])
        world = declare(env, graph)
        wh = Warehouse(
            env=env,
            name="WH",
            input_bays=[world.ref("A")],
            output_bays=[world.ref("A")],
            n_slots=1,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )
        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[],
            warehouses=[wh],
            charging_stations=[],
        )
        alloc = coordinator.fleet_time_allocation()
        for state in AGVState:
            assert alloc[state] == 0.0

    def test_on_battery_low_hook_registration(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """on_battery_low hook fires during charging (line 201, 706)."""
        coordinator, agv, wh_a, wh_b, charger = _build_system_with_charger(
            env, sku_a, simple_speed, battery_capacity=100.0, initial_battery=25.0
        )

        low_battery_events: list[AGV] = []
        coordinator.on_battery_low(lambda a: low_battery_events.append(a))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert order.status == OrderStatus.COMPLETED
        assert len(low_battery_events) >= 1
        assert low_battery_events[0] is agv


class TestRepositioningAfterDelivery:
    """Repositioning after delivery (lines 401-404)."""

    def test_agv_repositions_to_parking_after_delivery(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """NearestParkingPolicy sends AGV to parking area after mission."""
        from simulatte.intralogistics.parking import ParkingArea
        from simulatte.intralogistics.policies import NearestParkingPolicy

        node_a = Node(id="A", x=0.0, y=0.0)
        node_b = Node(id="B", x=10.0, y=0.0)
        node_park = Node(id="PARK", x=20.0, y=0.0)

        arcs = [
            Arc(source=node_a, target=node_b),
            Arc(source=node_b, target=node_park),
        ]
        graph = LayoutGraph([node_a, node_b, node_park], arcs)
        world = declare(env, graph)

        wh_a = Warehouse(
            env=env,
            name="WH-A",
            input_bays=[world.ref("A")],
            output_bays=[world.ref("A")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_b = Warehouse(
            env=env,
            name="WH-B",
            input_bays=[world.ref("B")],
            output_bays=[world.ref("B")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        parking = ParkingArea(env=env, name="P1", node=world.ref("PARK"), capacity=2)

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("A"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_a, wh_b],
            charging_stations=[],
            repositioning_policy=NearestParkingPolicy(),
            parking_areas=[parking],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        assert order.status == OrderStatus.COMPLETED
        assert agv.state == AGVState.IDLE
        # AGV should have traveled to parking area after delivery
        assert agv.current_node == world.node("PARK")


class TestRepositioningFailure:
    """Repositioning travel failure (line 404)."""

    def test_repositioning_fails_gracefully(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """Repositioning target exists but travel fails. AGV goes IDLE anyway."""
        from simulatte.intralogistics.parking import ParkingArea
        from simulatte.intralogistics.policies import NearestParkingPolicy

        node_a = Node(id="A", x=0.0, y=0.0)
        node_b = Node(id="B", x=10.0, y=0.0)
        node_park = Node(id="PARK", x=20.0, y=0.0)

        arcs = [
            Arc(source=node_a, target=node_b),
            # No arc from B to PARK — repositioning travel will fail
        ]
        graph = LayoutGraph([node_a, node_b, node_park], arcs)
        world = declare(env, graph)

        wh_a = Warehouse(
            env=env,
            name="WH-A",
            input_bays=[world.ref("A")],
            output_bays=[world.ref("A")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_b = Warehouse(
            env=env,
            name="WH-B",
            input_bays=[world.ref("B")],
            output_bays=[world.ref("B")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        parking = ParkingArea(env=env, name="P1", node=world.ref("PARK"), capacity=2)

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("A"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_a, wh_b],
            charging_stations=[],
            repositioning_policy=NearestParkingPolicy(),
            parking_areas=[parking],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        # Order completes, repositioning fails (no path to PARK), AGV goes IDLE at B
        assert order.status == OrderStatus.COMPLETED
        assert agv.state == AGVState.IDLE
        # AGV should remain at B (repositioning failed)
        assert agv.current_node == world.node("B")


class TestResumeDeliveryStranded:
    """ResumeDelivery path when re-travel results in STRANDED (lines 438-443)."""

    def test_resume_delivery_stranded_clears_cargo(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        from simulatte.intralogistics.policies import ResumeDelivery

        # Graph: ORIGIN -- A -- MID -- B -- DEST, under reservation: at ORIGIN the AGV claims up to MID, so the
        # interrupt takes effect at MID. The arcs out of MID are then severed (the router finds no route over them):
        # neither the resumed delivery nor the return to the origin has a route, and the cargo is dropped at MID.
        node_origin, node_mid, node_dest, graph = _four_arc_line()
        world = declare(env, graph)
        router = Severable()
        traffic = ReservationController(graph=world.graph, env=env)
        statuses: list[OrderStatusChanged] = []
        env.bus.subscribe(statuses.append, (OrderStatusChanged,))

        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("ORIGIN")],
            output_bays=[world.ref("ORIGIN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("DEST")],
            output_bays=[world.ref("DEST")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        # AGV with very limited battery: enough for first arc but not for resume
        agv_type = AGVType(
            name="test-type",
            speed_profile=simple_speed,
            battery_capacity=100.0,
            weight_capacity=100.0,
            volume_capacity=10.0,
            load_time=1.0,
            unload_time=1.0,
            low_battery_threshold=0.2,
            critical_battery_threshold=0.05,
            length=0.0,
        )
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("ORIGIN"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
            traffic_controller=traffic,
            load_recovery_strategy=ResumeDelivery(),
            router=router,
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # Interrupt after pickup (during loaded travel)
        # AGV at origin. pick_time=1.0, load_time=1.0 -> pickup done at ~2.0
        # Loaded travel to MID at 10 m/s, about 5 s. Interrupt at t=4.0; it takes effect at MID.
        def interrupt_and_block():
            yield env.timeout(4.0)
            process = coordinator._active_missions.get(order.id)
            if process is not None and process.is_alive:
                # Sever the arcs out of MID to strand the AGV on resume
                router.sever(world.canonical_graph(), world.node("MID"))
                process.interrupt("test_strand")

        env.process(interrupt_and_block())
        env.run()

        # After stranding on resume: cargo should be cleared, order failed
        assert agv.current_load is None
        assert agv.state == AGVState.IDLE
        assert agv.current_node == world.node("MID")
        assert ("FAILED", "cargo_dropped") in [(e.status, e.reason) for e in statuses if e.order == order.id]
        assert order.status == OrderStatus.FAILED
        assert [node.id for _, node, _, _ in coordinator._dropped_cargo] == ["MID"]

        # H1 fix: inventory conservation - cargo must be somewhere.
        # The test fixture severed ALL arcs from MID, so return-to-origin also
        # fails and cargo is dropped at MID.
        origin_level = wh_origin.get_inventory_level(sku_a)
        dest_level = wh_dest.get_inventory_level(sku_a)
        dropped = coordinator._dropped_cargo

        # Total inventory must be conserved: 100 (initial) = origin + dest + dropped
        total = origin_level + dest_level + sum(qty for _, _, _, qty in dropped)
        assert total == 100


class TestInterruptBeforePickup:
    """Non-cancel interrupt before pickup re-queues order (lines 468-470)."""

    def test_interrupt_before_pickup_requeues(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        # AGV starts far from origin so there's time to interrupt during empty travel
        node_far = Node(id="FAR", x=0.0, y=0.0)
        node_origin = Node(id="ORIGIN", x=100.0, y=0.0)
        node_dest = Node(id="DEST", x=110.0, y=0.0)

        arcs = [
            Arc(source=node_far, target=node_origin),
            Arc(source=node_origin, target=node_dest),
        ]
        graph = LayoutGraph([node_far, node_origin, node_dest], arcs)
        world = declare(env, graph)

        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("ORIGIN")],
            output_bays=[world.ref("ORIGIN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("DEST")],
            output_bays=[world.ref("DEST")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("FAR"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # AGV travels FAR->ORIGIN: 100/10=10s. Interrupt at t=1.0 (before pickup)
        def interrupt_later():
            yield env.timeout(1.0)
            process = coordinator._active_missions.get(order.id)
            if process is not None and process.is_alive:
                process.interrupt("test_requeue")

        env.process(interrupt_later())
        env.run()

        # After interrupt before pickup: order re-queued as PENDING
        # Then dispatched again and completed
        assert order.status == OrderStatus.COMPLETED
        assert agv.state == AGVState.IDLE


class TestChargeAgvNoStation:
    """_charge_agv with no reachable station (lines 697-701, 635->638)."""

    def test_charge_no_station_available(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        """AGV needs charging but no stations are configured -> warning, no crash."""
        # Build with charger on disconnected node
        node_a = Node(id="A", x=0.0, y=0.0)
        node_b = Node(id="B", x=10.0, y=0.0)
        node_cs = Node(id="CS", x=100.0, y=100.0)  # Disconnected!

        arcs = [Arc(source=node_a, target=node_b)]
        graph = LayoutGraph([node_a, node_b, node_cs], arcs)
        world = declare(env, graph)

        wh_a = Warehouse(
            env=env,
            name="WH-A",
            input_bays=[world.ref("A")],
            output_bays=[world.ref("A")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_b = Warehouse(
            env=env,
            name="WH-B",
            input_bays=[world.ref("B")],
            output_bays=[world.ref("B")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        charger = ChargingStation(env=env, name="CS-1", node=world.ref("CS"), n_slots=1)

        agv_type = AGVType(
            name="test-type",
            speed_profile=simple_speed,
            battery_capacity=100.0,
            weight_capacity=100.0,
            volume_capacity=10.0,
            load_time=1.0,
            unload_time=1.0,
            low_battery_threshold=0.2,
            critical_battery_threshold=0.05,
        )
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("A"))
        agv.battery.level = 25.0  # Low after mission

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_a, wh_b],
            charging_stations=[charger],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_a, destination=wh_b)
        coordinator.submit(order)
        env.run()

        # Mission completes but charging is skipped (no reachable station)
        assert order.status == OrderStatus.COMPLETED
        assert agv.state == AGVState.IDLE


class TestReturnToOriginRecoveryPath:
    """ReturnToOrigin recovery when AGV has no load after recover (line 465)."""

    def test_return_to_origin_clears_load(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        """Interrupt after pickup with ReturnToOrigin strategy.
        AGV returns cargo, then agv.current_load is set to None (line 465)."""
        node_origin = Node(id="ORIGIN", x=0.0, y=0.0)
        node_mid = Node(id="MID", x=50.0, y=0.0)
        node_dest = Node(id="DEST", x=100.0, y=0.0)

        arcs = [
            Arc(source=node_origin, target=node_mid),
            Arc(source=node_mid, target=node_dest),
        ]
        graph = LayoutGraph([node_origin, node_mid, node_dest], arcs)
        world = declare(env, graph)

        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("ORIGIN")],
            output_bays=[world.ref("ORIGIN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("DEST")],
            output_bays=[world.ref("DEST")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("ORIGIN"))

        # ReturnToOrigin is the default load_recovery_strategy
        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # Interrupt after pickup (during loaded travel)
        # Pick done at ~2.0. Cancel at t=4.0 (during loaded travel).
        def interrupt_later():
            yield env.timeout(4.0)
            process = coordinator._active_missions.get(order.id)
            if process is not None and process.is_alive:
                process.interrupt("test_return_to_origin")

        env.process(interrupt_later())
        env.run()

        # ReturnToOrigin puts cargo back, sets order PENDING, clears agv assignment
        # The coordinator then sets agv.current_load = None at line 465
        assert agv.current_load is None
        assert agv.state == AGVState.IDLE


class TestFindReachableChargerEdgeCases:
    """Edge cases for _find_reachable_charger (lines 767, 778)."""

    def test_find_reachable_charger_no_current_node(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """AGV with current_node=None returns None."""
        node_cs = Node(id="CS", x=0.0, y=0.0)
        graph = LayoutGraph([node_cs], [])
        world = declare(env, graph)
        charger = ChargingStation(env=env, name="CS-1", node=world.ref("CS"), n_slots=1)

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=None)

        wh = Warehouse(
            env=env,
            name="WH",
            input_bays=[world.ref("CS")],
            output_bays=[world.ref("CS")],
            n_slots=1,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh],
            charging_stations=[charger],
        )

        result = coordinator._find_reachable_charger(agv)
        assert result is None

    def test_find_nearest_charger_no_current_node(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        """_find_nearest_charger with current_node=None returns None (line 741)."""
        node_cs = Node(id="CS", x=0.0, y=0.0)
        graph = LayoutGraph([node_cs], [])
        world = declare(env, graph)
        charger = ChargingStation(env=env, name="CS-1", node=world.ref("CS"), n_slots=1)

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=None)

        wh = Warehouse(
            env=env,
            name="WH",
            input_bays=[world.ref("CS")],
            output_bays=[world.ref("CS")],
            n_slots=1,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh],
            charging_stations=[charger],
        )

        result = coordinator._find_nearest_charger(agv)
        assert result is None


# ===========================================================================
# Dropped cargo infrastructure
# ===========================================================================


class TestDropCargo:
    """Dropped cargo infrastructure for recovery fallback."""

    def test_on_cargo_dropped_hook_fires(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        agv.current_load = {sku_a: 3}
        env.layout.prepare()  # the AGV's node is resolved at preparation

        events: list[tuple] = []
        coordinator.on_cargo_dropped(lambda a, n, s, q: events.append((a, n, s, q)))

        coordinator._drop_cargo(agv)

        assert len(events) == 1
        assert events[0] == (agv, agv.current_node, sku_a, 3)


class TestReturnCargoToOrigin:
    def test_no_cargo_early_return(self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile) -> None:
        """When AGV has no cargo, _return_cargo_to_origin returns immediately."""
        coordinator, agv, wh_a, wh_b = _build_simple_system(env, sku_a, simple_speed)
        agv.current_load = None

        order = TransferOrder(
            sku=sku_a,
            quantity=10,
            origin=wh_a,
            destination=wh_b,
            created_at=0.0,
            status=OrderStatus.IN_TRANSIT,
            assigned_agv=agv,
        )

        def do_return():
            yield from coordinator._return_cargo_to_origin(order, agv)

        env.process(do_return())
        env.run()

        assert agv.current_load is None
        assert len(coordinator._dropped_cargo) == 0


class TestReleaseLifecycleRegressions:
    @pytest.mark.parametrize("resume", [False, True])
    @pytest.mark.parametrize("first_interrupt", [0.5, 1.5, 2.75])
    @pytest.mark.parametrize("cancel", [False, True])
    def test_repeated_interrupts_finish_inventory_recovery(
        self,
        env: Environment,
        sku_a: SKU,
        simple_speed: TrapezoidalProfile,
        first_interrupt: float,
        cancel: bool,
        resume: bool,
    ) -> None:
        coordinator, agv, origin, destination = _build_simple_system(env, sku_a, simple_speed)
        if resume:
            from simulatte.intralogistics.policies import ResumeDelivery

            coordinator._load_recovery_strategy = ResumeDelivery()
        order = coordinator.create_order(sku=sku_a, quantity=10, origin=origin, destination=destination)
        coordinator.submit(order)

        def interrupt_recovery():
            yield env.timeout(first_interrupt)
            mission = coordinator._active_missions[order.id]
            mission.interrupt("breakdown")
            for _ in range(3):
                yield env.timeout(0.1)
                if cancel:
                    coordinator.cancel(order)
                else:
                    mission.interrupt("another_breakdown")

        env.process(interrupt_recovery())
        env.run()

        assert order.status == (OrderStatus.CANCELLED if cancel else OrderStatus.COMPLETED)
        assert origin.get_inventory_level(sku_a) == (100 if cancel else 90)
        assert destination.get_inventory_level(sku_a) == (0 if cancel else 10)
        assert agv.current_load is None
        assert not coordinator._active_missions and not coordinator._agv_mission
        assert not coordinator._committed_picks and not coordinator._cancelled_missions
        assert coordinator.pending_count == 0
        assert not env.entities.is_live(order)

    def test_cancel_completed_order_during_repositioning(
        self,
        env: Environment,
        sku_a: SKU,
        simple_speed: TrapezoidalProfile,
    ) -> None:
        coordinator, agv, origin, destination = _build_simple_system(env, sku_a, simple_speed)

        class GoToOrigin:
            def reposition(self, agv, context):
                return origin.input_bays[0]

        coordinator._repositioning_policy = GoToOrigin()
        order = coordinator.create_order(sku=sku_a, quantity=10, origin=origin, destination=destination)
        coordinator.on_delivery_complete(lambda order, agv: coordinator.cancel(order))
        coordinator.submit(order)
        env.run()

        assert order.status == OrderStatus.COMPLETED
        assert agv.current_node == origin.input_bays[0]
        assert not env.entities.is_live(order)
        coordinator.cancel(order)
        assert order.status == OrderStatus.COMPLETED

    def test_custom_strategy_still_sees_busy_full_fleet_each_tick(
        self,
        env: Environment,
        sku_a: SKU,
        simple_speed: TrapezoidalProfile,
    ) -> None:
        from simulatte.intralogistics.policies import NearestIdleStrategy

        coordinator, agv, origin, destination = _build_simple_system(env, sku_a, simple_speed)
        calls = []

        class CustomStrategy(NearestIdleStrategy):
            def select(self, order, fleet, context):
                calls.append((env.now, tuple(fleet)))
                return super().select(order, fleet, context)

        coordinator._dispatch_strategy = CustomStrategy()
        for _ in range(2):
            coordinator.submit(coordinator.create_order(sku=sku_a, quantity=1, origin=origin, destination=destination))
        env.run(until=3.5)
        assert [t for t, _ in calls] == [0, 0, 1, 2, 3]
        assert all(fleet == (agv,) for _, fleet in calls)


class TestOnIdleHookAfterInterrupt:
    """on_agv_idle hook fires after interrupt cleanup (line 481)."""

    def test_idle_hook_fires_after_cancellation(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        node_far = Node(id="FAR", x=0.0, y=0.0)
        node_origin = Node(id="ORIGIN", x=100.0, y=0.0)
        node_dest = Node(id="DEST", x=110.0, y=0.0)

        arcs = [
            Arc(source=node_far, target=node_origin),
            Arc(source=node_origin, target=node_dest),
        ]
        graph = LayoutGraph([node_far, node_origin, node_dest], arcs)
        world = declare(env, graph)

        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("ORIGIN")],
            output_bays=[world.ref("ORIGIN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("DEST")],
            output_bays=[world.ref("DEST")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = _make_agv_type(simple_speed)
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("FAR"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
        )

        idle_events: list[AGV] = []
        coordinator.on_agv_idle(lambda a: idle_events.append(a))

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # Cancel during travel
        def cancel_later():
            yield env.timeout(1.0)
            coordinator.cancel(order)

        env.process(cancel_later())
        env.run()

        assert order.status == OrderStatus.CANCELLED
        assert len(idle_events) >= 1
        assert idle_events[-1] is agv


class TestCancelWithCargoReturn:
    """H5: Cancellation with cargo must physically return inventory (not fire-and-forget)."""

    def test_cancel_with_cargo_navigates_and_puts(
        self, env: Environment, sku_a: SKU, simple_speed: TrapezoidalProfile
    ) -> None:
        node_origin = Node(id="ORIGIN", x=0.0, y=0.0)
        node_mid = Node(id="MID", x=50.0, y=0.0)
        node_dest = Node(id="DEST", x=100.0, y=0.0)

        arcs = [
            Arc(source=node_origin, target=node_mid),
            Arc(source=node_mid, target=node_dest),
        ]
        graph = LayoutGraph([node_origin, node_mid, node_dest], arcs)
        world = declare(env, graph)

        wh_origin = Warehouse(
            env=env,
            name="WH-ORIGIN",
            input_bays=[world.ref("ORIGIN")],
            output_bays=[world.ref("ORIGIN")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 100},
            pick_time=1.0,
            put_time=1.0,
        )
        wh_dest = Warehouse(
            env=env,
            name="WH-DEST",
            input_bays=[world.ref("DEST")],
            output_bays=[world.ref("DEST")],
            n_slots=2,
            products=[sku_a],
            initial_inventory={sku_a: 0},
            pick_time=1.0,
            put_time=1.0,
        )

        agv_type = AGVType(
            name="test-type",
            speed_profile=simple_speed,
            battery_capacity=1000.0,
            weight_capacity=100.0,
            volume_capacity=10.0,
            load_time=1.0,
            unload_time=1.0,
        )
        agv = AGV(env=env, agv_type=agv_type, agv_id="AGV-1", initial_node=world.ref("ORIGIN"))

        coordinator = FleetCoordinator(
            env=env,
            graph=world.graph,
            fleet=[agv],
            warehouses=[wh_origin, wh_dest],
            charging_stations=[],
        )

        order = coordinator.create_order(sku=sku_a, quantity=10, origin=wh_origin, destination=wh_dest)
        coordinator.submit(order)

        # Cancel after pickup (AGV has cargo, mid-travel loaded)
        # pick_time=1, load_time=1 -> pickup done at t=2.
        # Loaded travel ORIGIN->MID: distance=50, speed=10 -> 5s, arrives MID at t=7.
        # MID->DEST: distance=50, speed=10 -> 5s, arrives DEST at t=12.
        # Cancel at t=4.0 — during loaded travel (before reaching MID).
        def cancel_after_pickup():
            yield env.timeout(4.0)
            coordinator.cancel(order)

        env.process(cancel_after_pickup())
        env.run()

        assert order.status == OrderStatus.CANCELLED
        assert agv.current_load is None
        # AGV should have navigated back to origin
        assert agv.current_node == world.node("ORIGIN")
        # Inventory conservation
        assert wh_origin.get_inventory_level(sku_a) == 100
