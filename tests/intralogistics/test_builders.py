from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.events import ChargingStarted
from simulatte.intralogistics.sku import SKU

from tests.intralogistics.test_collectors import _declare_lines, _roles

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Part 1: Import surface test
# ---------------------------------------------------------------------------


class TestImportSurface:
    """Every public type is importable from simulatte.intralogistics."""

    def test_graph_exports(self) -> None:
        from simulatte.intralogistics import Arc, LayoutGraph, Node

        assert Node is not None
        assert Arc is not None
        assert LayoutGraph is not None

    def test_routing_exports(self) -> None:
        from simulatte.intralogistics import Route, Router, RouteRequest, ShortestDistanceRouter

        assert Router is not None
        assert Route is not None
        assert RouteRequest is not None
        assert ShortestDistanceRouter is not None

    def test_traffic_exports(self) -> None:
        from simulatte.intralogistics import (
            FreeFlowController,
            GiveUp,
            KeepWaiting,
            Reroute,
            ReservationController,
            StandardTrafficPolicy,
            StayIdle,
            StepAside,
            TrafficController,
            TrafficPolicy,
            TrafficView,
            WaitOnly,
            Zone,
        )

        assert TrafficController is not None
        assert TrafficView is not None
        assert TrafficPolicy is not None
        assert FreeFlowController is not None
        assert ReservationController is not None
        assert StandardTrafficPolicy is not None
        assert WaitOnly is not None
        assert (KeepWaiting, Reroute, StepAside, GiveUp, StayIdle) is not None
        assert Zone is not None

    def test_controller_protocol_exports(self) -> None:
        """What a third-party traffic controller needs (spec §14: ``Claim`` and ``ClaimRequest`` replace the old
        types)."""
        import simulatte.intralogistics as intralogistics
        from simulatte.intralogistics import network, traffic, traffic_policy

        names = {
            "StayIdle": traffic,
            "WaitOnly": traffic_policy,
            "Claim": network,
            "ClaimItem": network,
            "Segment": network,
            "Corridor": network,
            "ClaimRequest": traffic,
            "WaitHooks": traffic,
            "TrafficWait": traffic,
            "Blocker": traffic,
            "Disposition": traffic,
            "Granted": traffic,
            "Rerouted": traffic,
            "SteppedAside": traffic,
            "GaveUp": traffic,
        }
        for name, module in names.items():
            assert name in intralogistics.__all__, name
            assert getattr(intralogistics, name) is getattr(module, name), name

    def test_sku_export(self) -> None:
        from simulatte.intralogistics import SKU

        assert SKU is not None

    def test_agv_exports(self) -> None:
        from simulatte.intralogistics import AGV, BUSY_STATES, AGVState, AGVType
        from simulatte.intralogistics import agv as agv_module

        assert AGV is not None
        assert AGVType is not None
        assert AGVState is not None
        assert BUSY_STATES is agv_module.BUSY_STATES

    def test_speed_exports(self) -> None:
        from simulatte.intralogistics import Kinematics, SpeedProfile, TrapezoidalProfile

        assert SpeedProfile is not None
        assert TrapezoidalProfile is not None
        assert Kinematics is not None

    def test_battery_export(self) -> None:
        from simulatte.intralogistics import Battery

        assert Battery is not None

    def test_warehouse_export(self) -> None:
        from simulatte.intralogistics import Warehouse

        assert Warehouse is not None

    def test_charging_export(self) -> None:
        from simulatte.intralogistics import ChargingStation

        assert ChargingStation is not None

    def test_parking_export(self) -> None:
        from simulatte.intralogistics import ParkingArea

        assert ParkingArea is not None

    def test_order_exports(self) -> None:
        from simulatte.intralogistics import OrderStatus, TransferOrder

        assert OrderStatus is not None
        assert TransferOrder is not None

    def test_policies_exports(self) -> None:
        from simulatte.intralogistics import (
            DispatchStrategy,
            LoadRecoveryStrategy,
            NearestIdleStrategy,
            NearestParkingPolicy,
            ReorderPointPolicy,
            ReplenishmentPolicy,
            RepositioningContext,
            RepositioningPolicy,
            ResumeDelivery,
            ReturnToOrigin,
            RoundRobinStrategy,
            StayInPlace,
        )

        assert DispatchStrategy is not None
        assert NearestIdleStrategy is not None
        assert RoundRobinStrategy is not None
        assert ReplenishmentPolicy is not None
        assert ReorderPointPolicy is not None
        assert RepositioningPolicy is not None
        assert RepositioningContext is not None
        assert StayInPlace is not None
        assert NearestParkingPolicy is not None
        assert LoadRecoveryStrategy is not None
        assert ReturnToOrigin is not None
        assert ResumeDelivery is not None

    def test_fleet_export(self) -> None:
        from simulatte.intralogistics import FleetCoordinator

        assert FleetCoordinator is not None

    def test_metrics_exports(self) -> None:
        from simulatte.intralogistics import FleetKPIs, FleetTimeSeries, OrderEMACollector

        assert OrderEMACollector is not None
        assert FleetTimeSeries is not None
        assert FleetKPIs is not None

    def test_builder_export(self) -> None:
        from simulatte.intralogistics import SimpleSystem, build_simple_system
        from simulatte.intralogistics import builders

        assert build_simple_system is builders.build_simple_system
        assert SimpleSystem is builders.SimpleSystem


# ---------------------------------------------------------------------------
# Part 2: build_simple_system returns a named result that works
# ---------------------------------------------------------------------------


@pytest.fixture
def env() -> Environment:
    return Environment()


class TestBuildSimpleSystem:
    """build_simple_system() creates a functional intralogistics system on two buffers."""

    def test_creates_working_coordinator(self, env: Environment) -> None:
        """Open a transfer, run the simulation, and verify the mission concludes with the pallet at the sink."""
        from simulatte.intralogistics import build_simple_system

        system = build_simple_system(env, layout=env.layout)
        request = system.transfer()
        env.run()

        assert request.mission is not None and request.mission.concluded_at is not None
        assert system.coordinator.requests == ()

    def test_return_types_and_defaults(self, env: Environment) -> None:
        """Verify the returned objects have expected structure and defaults."""
        from simulatte.intralogistics import (
            AGV,
            Buffer,
            ChargingStation,
            Controller,
            Coordinator,
            Fleet,
            LayoutGraph,
            NearestIdle,
            ParkingArea,
            SimpleSystem,
            StayInPlace,
            ThresholdThenFull,
            build_simple_system,
        )
        from simulatte.layout import GraphRef

        system = build_simple_system(env, layout=env.layout)

        assert isinstance(system, SimpleSystem)
        assert isinstance(system.coordinator, Coordinator) and Coordinator.of(env) is system.coordinator
        assert isinstance(system.fleet, Fleet) and system.fleet.coordinator is system.coordinator
        assert isinstance(system.agvs, tuple) and system.fleet.vehicles == system.agvs
        assert all(isinstance(a, AGV) for a in system.agvs)
        assert isinstance(system.source, Buffer) and system.source.source
        assert isinstance(system.sink, Buffer) and system.sink.sink
        assert isinstance(system.charging_station, ChargingStation)
        assert isinstance(system.parking_area, ParkingArea)
        assert isinstance(system.graph, GraphRef)  # the layout's graph; it resolves to a LayoutGraph
        assert isinstance(env.layout.prepare().network.graph, LayoutGraph)
        assert len(system.agvs) == 2  # the default n_agvs

        slots = system.coordinator.controller
        assert isinstance(slots, Controller)
        assert isinstance(slots.charging, ThresholdThenFull) and slots.charging.threshold == 0.6
        assert isinstance(slots.dispatch, NearestIdle) and isinstance(slots.rest, StayInPlace)
        assert system.agvs[0].agv_type.battery_capacity == 100.0

    def test_graph_has_five_nodes(self, env: Environment) -> None:
        """The graph should have 5 nodes in a linear layout."""
        from simulatte.intralogistics import build_simple_system

        build_simple_system(env, layout=env.layout)
        graph = env.layout.prepare().network.graph
        assert len(graph._nodes) == 5

    def test_removed_parameters_are_refused(self, env: Environment) -> None:
        """The warehouses' weight and volume capacities and initial inventories are gone with the warehouses (§5.8)."""
        from simulatte.intralogistics import build_simple_system

        for name in ("agv_weight_capacity", "agv_volume_capacity", "initial_inventory_a", "initial_inventory_b"):
            with pytest.raises(TypeError, match=name):
                build_simple_system(env, **{name: 1})  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]


# ---------------------------------------------------------------------------
# Part 3: Custom configuration
# ---------------------------------------------------------------------------


class TestCustomConfiguration:
    """Custom parameters are reflected in the built system."""

    def test_custom_agv_count(self, env: Environment) -> None:
        from simulatte.intralogistics import build_simple_system

        system = build_simple_system(env, n_agvs=4, layout=env.layout)
        assert len(system.agvs) == 4
        assert len(system.fleet.vehicles) == 4
        assert system.charging_station.n_slots == 4 and system.parking_area.capacity == 4
        assert system.sink.capacity == 4  # max(2, n_agvs)
        assert build_simple_system(Environment(), n_agvs=1).sink.capacity == 2

    def test_custom_products_and_capacities(self, env: Environment) -> None:
        from simulatte.intralogistics import build_simple_system

        custom_products = [SKU("X", 3.0, 0.3), SKU("Y", 4.0, 0.4)]
        system = build_simple_system(
            env, products=custom_products, source_capacity=6, sink_capacity=3, layout=env.layout
        )

        assert system.source.source == tuple(custom_products)
        assert (system.source.capacity, system.sink.capacity) == (6, 3)
        assert [position.pallet.sku for position in system.source.positions if position.pallet] == [
            custom_products[k % 2] for k in range(6)
        ]
        assert [position.pallet for position in system.sink.positions] == [None, None, None]
        default = build_simple_system(Environment())
        assert default.source.source == (SKU("A", 1.0, 0.1), SKU("B", 2.0, 0.2))
        assert default.source.capacity == 100
        assert default.source.service_time(default.agvs[0].agv_type, default.source.positions[0], "pick_up") == 1.0
        assert default.sink.service_time(default.agvs[0].agv_type, default.sink.positions[0], "drop_off") == 1.0

    def test_custom_products_transfer_completes(self, env: Environment) -> None:
        """A transfer of a custom product completes successfully, and the default is the first product."""
        from simulatte.intralogistics import build_simple_system

        custom_sku = SKU("CUSTOM", 2.0, 0.2)
        system = build_simple_system(env, products=[custom_sku], layout=env.layout)
        request = system.transfer()
        assert request.pallet.sku == custom_sku
        env.run()

        assert request.mission is not None and request.mission.concluded_at is not None

    def test_transfer_of_a_named_sku(self, env: Environment) -> None:
        from simulatte.intralogistics import build_simple_system

        system = build_simple_system(env, layout=env.layout)
        sku_b = SKU("B", 2.0, 0.2)
        assert system.transfer().pallet.sku == SKU("A", 1.0, 0.1)
        assert system.transfer(sku_b).pallet.sku == sku_b
        env.run()
        assert system.coordinator.requests == ()

    def test_transfer_raises_once_the_source_has_no_available_pallet(self, env: Environment) -> None:
        """A source of capacity 2 and one product serves two transfers; the third raises, opening no request."""
        from simulatte.intralogistics import build_simple_system

        sku = SKU("A", 1.0, 0.1)
        system = build_simple_system(env, products=(sku,), source_capacity=2, layout=env.layout)
        system.transfer()
        system.transfer()
        with pytest.raises(ValueError, match=r"'A'.*WH-A"):
            system.transfer()
        assert len(system.coordinator.requests) == 2
        with pytest.raises(ValueError, match=r"'B'.*WH-A"):
            system.transfer(SKU("B", 2.0, 0.2))
        env.run()
        assert system.coordinator.requests == ()
        system.transfer()  # the source refilled its positions as the pallets left: a pallet is available again

    def test_agv_battery_capacity_none_switches_the_battery_off(self, env: Environment) -> None:
        from simulatte.intralogistics import build_simple_system

        system = build_simple_system(env, agv_battery_capacity=None, controller=None)
        assert all(agv.agv_type.battery_capacity is None and agv.battery is None for agv in system.agvs)

    def test_a_custom_controller_goes_to_the_new_coordinator(self, env: Environment) -> None:
        from simulatte.intralogistics import Controller, NearestIdle, build_simple_system

        slots = Controller(dispatch=NearestIdle())
        system = build_simple_system(env, controller=slots)
        assert system.coordinator.controller is slots and system.coordinator.id == "coordinator"
        request = system.transfer()
        env.run()
        assert request.mission is not None and request.mission.concluded_at is not None

    def test_a_controller_with_an_existing_coordinator_raises(self, env: Environment) -> None:
        """The coordinator's controller decides for every fleet: a second one is refused, before anything is built."""
        from simulatte.intralogistics import Controller, Coordinator, build_simple_system

        first = build_simple_system(env, layout=env.layout)
        before = len(env.entities.live())
        with pytest.raises(ValueError, match="coordinator"):
            build_simple_system(env, prefix="b.", controller=Controller(), layout=env.layout)
        assert Coordinator.of(env) is first.coordinator and len(env.entities.live()) == before


# ---------------------------------------------------------------------------
# Part 4: Parking area, charging station and placement
# ---------------------------------------------------------------------------


class TestBuildSimpleSystemParkingArea:
    def test_vehicles_are_parked_at_time_zero(self) -> None:
        from simulatte.environment import Environment
        from simulatte.intralogistics.builders import build_simple_system

        env = Environment()
        system = build_simple_system(env, layout=env.layout)
        assert system.fleet.parking_areas == (system.parking_area,)
        assert system.fleet.charging_stations == (system.charging_station,)
        assert system.parking_area.parked == system.agvs  # arrive() was called before activation
        env.activate()
        assert system.parking_area.parked == system.agvs
        assert all(agv.current_node is system.parking_area.node for agv in system.agvs)


class TestBuildSimpleSystemPlacement:
    def test_buffers_are_placed_without_obstacle_and_handles_wait_for_preparation(self) -> None:
        from simulatte.intralogistics.builders import build_simple_system
        from simulatte.layout import LayoutNotReady

        env = Environment()
        system = build_simple_system(env)
        with pytest.raises(LayoutNotReady):
            system.source.node
        with pytest.raises(LayoutNotReady):
            system.agvs[0].current_node
        resolved = env.layout.prepare().bundle["resolved"]["placements"]
        for name, kind in (("WH-A", "buffer"), ("WH-B", "buffer"), ("CS-CENTER", "charging_station")):
            assert resolved[name]["kind"] == kind
        assert resolved["WH-A"]["obstacle"] is False and resolved["WH-B"]["obstacle"] is False
        assert resolved["PA-N1"]["kind"] == "parking_area"
        nodes = {node.id: node for node in env.layout.prepare().network.graph.nodes}
        assert system.source.node is nodes["WH_A_OUT"] and system.sink.node is nodes["WH_B_IN"]
        assert system.charging_station.node is nodes["N2"] and system.parking_area.node is nodes["N1"]
        assert system.graph is not None


# ---------------------------------------------------------------------------
# Part 5: Entity names and prefixes
# ---------------------------------------------------------------------------


class TestBuildSimpleSystemNames:
    def test_default_ids(self, env: Environment) -> None:
        from simulatte.intralogistics.builders import build_simple_system

        system = build_simple_system(env, layout=env.layout)
        assert [agv.id for agv in system.agvs] == ["vehicle-0", "vehicle-1"]  # named by the builder
        assert all(env.entities.is_named(agv.id) for agv in system.agvs)
        assert (system.coordinator.id, system.fleet.id) == ("coordinator", "fleet")
        assert (system.source.id, system.sink.id) == ("WH-A", "WH-B")
        graph = env.layout.prepare().network.graph
        assert [node.id for node in graph.nodes] == ["WH_A_OUT", "N1", "N2", "N3", "WH_B_IN"]
        assert (system.charging_station.id, system.parking_area.id) == ("CS-CENTER", "PA-N1")

    def test_prefixes_keep_two_systems_apart(self, env: Environment) -> None:
        from simulatte.intralogistics.builders import build_simple_system

        _declare_lines(env, "a.", "b.")  # one network for the two systems
        a = build_simple_system(env, prefix="a.", layout=env.layout, nodes=_roles(env, "a."))
        b = build_simple_system(env, prefix="b.", n_agvs=1, layout=env.layout, nodes=_roles(env, "b."))
        assert [agv.id for agv in a.agvs] == ["a.agv-0", "a.agv-1"]
        assert [agv.id for agv in b.agvs] == ["b.agv-0"]
        assert (a.fleet.id, b.fleet.id, b.source.id, b.sink.id) == ("a.fleet", "b.fleet", "b.WH-A", "b.WH-B")
        assert a.coordinator is b.coordinator  # one coordinator, each system its own fleet
        assert a.coordinator.fleets == (a.fleet, b.fleet) and a.coordinator.id == "coordinator"
        graph = env.layout.prepare().network.graph
        assert [node.id for node in graph.nodes if node.id.startswith("b.")] == [
            "b.WH_A_OUT",
            "b.N1",
            "b.N2",
            "b.N3",
            "b.WH_B_IN",
        ]
        # system b stands on its own nodes
        endpoints = (b.source.node, b.agvs[0].current_node, b.charging_station.node, b.sink.node)
        assert [node.id for node in endpoints] == ["b.WH_A_OUT", "b.N1", "b.N2", "b.WH_B_IN"]
        with pytest.raises(ValueError, match="already used"):
            build_simple_system(env, prefix="a.", layout=env.layout, nodes=_roles(env, "a."))

        request = b.transfer()
        a_request = a.transfer()
        env.run()
        assert request.mission is not None and request.mission.agv is b.agvs[0]
        assert a_request.mission is not None and a_request.mission.agv in a.agvs

    def test_errors_of_the_network_declaration(self, env: Environment) -> None:
        from simulatte.intralogistics.builders import build_simple_system
        from simulatte.layout import LayoutError

        with pytest.raises(LayoutError, match="nodes mapping requires an already declared network"):
            build_simple_system(env, nodes={"N1": env.layout.node("N1")})
        other = Environment()
        with pytest.raises(LayoutError, match="another environment"):
            build_simple_system(env, layout=other.layout)
        build_simple_system(env)
        with pytest.raises(LayoutError, match="existing network requires a nodes mapping"):
            build_simple_system(env, prefix="b.")


def test_builder_passes_traffic_controller_router_and_length_through(env: Environment) -> None:
    from simulatte.intralogistics import FreeFlowController, ShortestDistanceRouter, build_simple_system

    controller, router = FreeFlowController(), ShortestDistanceRouter("astar")
    system = build_simple_system(env, traffic_controller=controller, router=router, agv_length=1.5, layout=env.layout)
    fleet = system.fleet
    assert fleet.traffic_controller is controller and fleet.router is router
    graph = env.layout.prepare().network.graph
    assert controller.view.graph is graph
    assert all(agv.agv_type.length == 1.5 for agv in system.agvs)
    other = Environment()
    default = build_simple_system(other, layout=other.layout)
    assert isinstance(default.fleet.traffic_controller, FreeFlowController)
    assert isinstance(default.fleet.router, ShortestDistanceRouter) and default.fleet.router.algorithm == "dijkstra"
    assert default.agvs[0].agv_type.length is None


def test_builder_passes_width_through_to_the_type_and_the_footprint() -> None:
    from simulatte.intralogistics import build_simple_system

    env = Environment()
    system = build_simple_system(env, agv_length=1.5, agv_width=0.8)
    assert all(agv.agv_type.width == 0.8 and agv.agv_type.size == (1.5, 0.8) for agv in system.agvs)
    footprint = env.layout.prepare().bundle["resolved"]["placements"]["vehicle-0"]["footprint"]
    assert (footprint["width"], footprint["depth"]) == (1.5, 0.8)
    other = Environment()
    defaults = build_simple_system(other, agv_length=1.5).agvs
    assert defaults[0].agv_type.width is None and defaults[0].agv_type.size == (1.5, 0.75)


# ---------------------------------------------------------------------------
# Part 6: times, charging and the digest
# ---------------------------------------------------------------------------


def test_three_transfers_keep_the_018_times() -> None:
    """Three transfers of the default system conclude at the delivery times of 0.18.0 (the gate of part B, built by
    the builder): two are served at once, the third when the sink frees a position, by ``vehicle-0``. The final
    levels are 95.0 and 75.0: with the default threshold of 0.6 ``vehicle-0`` charges at 35.0 (the gate of part B, with
    the threshold of 0.2, keeps 35.0 and 75.0)."""
    from simulatte.intralogistics import build_simple_system

    env = Environment(debug=True)
    system = build_simple_system(env)
    requests = [system.transfer() for _ in range(3)]
    env.run()
    missions = [request.mission for request in requests]
    assert all(mission is not None for mission in missions)
    concluded = [(mission.concluded_at, mission.agv.id) for mission in missions]  # type: ignore[union-attr]
    assert concluded == [
        (20.976315789473684, "vehicle-0"),
        (20.976315789473684, "vehicle-1"),
        (59.7914673046252, "vehicle-0"),
    ]
    assert [agv.battery_level_now() for agv in system.agvs] == [95.0, 75.0]


def _twenty_transfers(*, reserving: bool) -> None:
    from simulatte.intralogistics import ReservationController, build_simple_system

    env = Environment(debug=True)
    traffic = ReservationController(env=env, graph=env.layout.graph()) if reserving else None
    system = build_simple_system(env, traffic_controller=traffic, agv_length=1.0 if reserving else None)
    started: list[ChargingStarted] = []
    env.bus.subscribe(started.append, (ChargingStarted,))
    requests = [system.transfer() for _ in range(20)]
    env.run()  # a RunFailure would raise here
    assert all(request.mission is not None and request.mission.concluded_at is not None for request in requests)
    assert system.coordinator.requests == () and started


@pytest.mark.parametrize("reserving", [False, True], ids=["free-flow", "reservation"])
def test_the_default_system_charges_and_completes_twenty_transfers(reserving: bool) -> None:
    """Battery 100 and the default controller: twenty transfers at time 0 all conclude, with charging between them
    (the default threshold of 0.6 leaves a vehicle the energy of its worst mission: see the builder's docstring)."""
    _twenty_transfers(reserving=reserving)


def test_the_stock_threshold_of_0_2_would_deplete_the_default_battery() -> None:
    """The builder's docstring: with battery 100 and ``ThresholdThenFull()`` (threshold 0.2) the run fails with
    ``battery_depleted`` after four deliveries, which is why the default controller charges at 0.6."""
    from simulatte.failures import RunFailure
    from simulatte.intralogistics import Controller, NearestIdle, StayInPlace, ThresholdThenFull, build_simple_system

    env = Environment(debug=True)
    slots = Controller(charging=ThresholdThenFull(), dispatch=NearestIdle(), rest=StayInPlace())
    system = build_simple_system(env, controller=slots)
    for _ in range(20):
        system.transfer()
    with pytest.raises(RunFailure) as caught:
        env.run()
    assert caught.value.kind == "battery_depleted"


_DIGEST_SCRIPT = """
from simulatte.environment import Environment
from simulatte.intralogistics import build_simple_system

with Environment(seed=17) as env:
    env.enable_digest()
    system = build_simple_system(env)
    for _ in range(4):
        system.transfer()
    env.run(until=120)
    print(env.fingerprint().digest)
"""

DIGEST = "bde079836a8bcf6128abdd51c8d070967dab6b7a06269ca66347e282ab4e3962"


def test_builder_digest() -> None:
    """The digest of a run of the builder's model on the environment's layout, its AGVs named ``vehicle-<i>``. Pinned
    again for the new layer (buffers, pallets, requests, missions, the coordinator and its decisions replace the
    warehouses, orders and the fleet coordinator: the run's projection changes with its entities); the same value in
    fresh processes with different ``PYTHONHASHSEED`` values."""
    digests = set()
    for hash_seed in ("0", "1", "123"):
        completed = subprocess.run(
            [sys.executable, "-c", _DIGEST_SCRIPT],
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        digests.add(completed.stdout.strip())
    assert digests == {DIGEST}
