from __future__ import annotations

import json
from dataclasses import fields

import pytest

from simulatte import Environment, Layout
from simulatte.intralogistics import Arc, FleetKPIs, LayoutGraph, Node
from simulatte.intralogistics.builders import SimpleSystem, build_simple_system
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.events import AgvMoveEnded, AgvMoveStarted, MissionStateChanged
from simulatte.intralogistics.events import TrafficReserved
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.traffic import FreeFlowController
from simulatte.layout import Connector, Explicit, Footprint, GraphRef, LayoutError, LayoutNotReady, Point, Port

ROLES = ("WH_A_OUT", "N1", "N2", "N3", "WH_B_IN")


def line(prefix="", y=0):
    nodes = [Node(f"{prefix}{name}", i * 5, y) for i, name in enumerate(ROLES)]
    return nodes, [Arc(a, b, bidirectional=True) for a, b in zip(nodes, nodes[1:])]


def roles(layout, prefix=""):
    return {name: layout.node(f"{prefix}{name}") for name in ROLES}


@pytest.mark.parametrize("explicit", [False, True])
def test_layout_builder_defers_binding_and_returns_a_named_result(explicit):
    env = Environment()
    layout = Layout(env)
    system = build_simple_system(env, **({"layout": layout} if explicit else {}))
    fleet, agvs, origin, destination, graph = system.fleet, system.agvs, system.source, system.sink, system.graph
    assert isinstance(system, SimpleSystem) and isinstance(graph, GraphRef) and graph == layout.graph()
    assert [a.id for a in agvs] == ["vehicle-0", "vehicle-1"]
    assert all(env.entities.is_named(a.id) for a in agvs)
    for obj, field in ((fleet, "graph"), (agvs[0], "current_node"), (origin, "node")):
        with pytest.raises(LayoutNotReady):
            getattr(obj, field)
    assert env.now == 0 and not env._activated
    for buffer in (origin, destination):
        assert layout._coordinator.values.require(("placements", buffer.id, "obstacle"), explicit=True) is False
    layout.prepare()
    resolved = {n.id: n for n in fleet.graph.nodes}
    assert set(resolved) == set(ROLES)
    assert [(resolved[name].x, resolved[name].y) for name in ROLES] == [(i * 5, 0) for i in range(5)]
    assert origin.node is resolved["WH_A_OUT"]
    assert destination.node is resolved["WH_B_IN"]
    assert agvs[0].current_node is fleet.parking_areas[0].node is resolved["N1"]
    assert fleet.charging_stations[0].node is resolved["N2"]
    assert isinstance(fleet.traffic_controller, FreeFlowController)


def test_layout_builder_with_a_reservation_controller():
    """``build_simple_system`` passes the controller and the vehicle length on; the transfer concludes through
    claims."""
    env = Environment()
    layout = Layout(env)
    controller = ReservationController(env=env, graph=layout.graph())
    system = build_simple_system(env, n_agvs=1, traffic_controller=controller, agv_length=1.0)
    reserved: list[TrafficReserved] = []
    env.bus.subscribe(reserved.append, (TrafficReserved,))
    request = system.transfer()
    env.run()
    assert system.fleet.traffic_controller is controller and controller.graph is system.fleet.graph
    assert request.mission is not None and request.mission.state is MissionState.CONCLUDED
    assert reserved and reserved[0].resources == ("N1",)
    assert controller.view.holders(system.agvs[0].current_node) == (system.agvs[0],)


@pytest.mark.parametrize("union", [False, True])
def test_two_prefixed_systems_compose_on_caller_network(union):
    env = Environment()
    layout = Layout(env)
    nodes_a, arcs_a = line("a." if union else "")
    nodes_b, arcs_b = line("b.", 10) if union else ([], [])
    layout.set_network(Explicit(LayoutGraph(nodes_a + nodes_b, arcs_a + arcs_b)))
    before = layout._coordinator.values.explicit_data["network"]
    a = build_simple_system(env, prefix="a.", nodes=roles(layout, "a." if union else ""))
    b = build_simple_system(env, prefix="b.", nodes=roles(layout, "b." if union else ""))
    assert layout._coordinator.values.explicit_data["network"] == before
    assert [v.id for v in a.agvs + b.agvs] == ["a.agv-0", "a.agv-1", "b.agv-0", "b.agv-1"]
    assert a.coordinator is b.coordinator and a.fleet._coordinator is b.fleet._coordinator  # one coordinator for both
    requests = [system.transfer() for system in (a, b) for _ in range(2)]
    env.run(until=120)
    assert all(r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in requests)
    assert a.fleet.graph is b.fleet.graph
    assert len(a.fleet.graph.nodes) == (10 if union else 5)
    assert not layout._resource_managers


@pytest.mark.parametrize("case", ["missing", "extra", "foreign", "concrete", "absent_mapping"])
def test_existing_network_requires_exact_same_layout_role_mapping(case):
    env = Environment()
    layout = Layout(env)
    nodes, arcs = line()
    layout.set_network(Explicit(LayoutGraph(nodes, arcs)))
    mapping = roles(layout)
    if case == "missing":
        del mapping["N3"]
    elif case == "extra":
        mapping["extra"] = layout.node("N3")
    elif case == "foreign":
        mapping["N3"] = Layout(Environment()).node("N3")
    elif case == "concrete":
        mapping["N3"] = nodes[3]
    before = layout._coordinator.values.explicit_data
    with pytest.raises(LayoutError, match="nodes|same layout"):
        build_simple_system(env, nodes=None if case == "absent_mapping" else mapping)
    assert layout._coordinator.values.explicit_data == before
    assert not list(env.entities.live())


def test_mapping_without_network_and_foreign_layout_fail_before_attachment():
    env = Environment()
    layout = Layout(env)
    with pytest.raises(LayoutError, match="network"):
        build_simple_system(env, nodes=roles(layout))
    with pytest.raises(LayoutError, match="environment"):
        build_simple_system(Environment(), layout=layout)
    with pytest.raises(LayoutError, match="already declared network"):  # the fresh environment's own layout has none
        build_simple_system(Environment(), nodes=roles(layout))
    assert not list(env.entities.live())


def test_complete_file_network_is_not_overwritten():
    env = Environment()
    layout = Layout.from_dict(
        env,
        {
            "schema_version": "1.0",
            "network": {
                "type": "explicit",
                "nodes": [{"id": role, "position": [i * 8, 0, 0]} for i, role in enumerate(ROLES)],
                "arcs": [{"source": a, "target": b, "direction": "both"} for a, b in zip(ROLES, ROLES[1:])],
            },
        },
    )
    with pytest.raises(LayoutError, match="nodes"):
        build_simple_system(env)
    system = build_simple_system(env, nodes=roles(layout))
    layout.prepare()
    assert {n.id: n.x for n in system.fleet.graph.nodes}["WH_B_IN"] == 32


def test_file_network_patch_moves_named_endpoint(tmp_path):
    path = tmp_path / "layout.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "network": {
                    "nodes": [
                        {"id": role, "position": [25 if role == "WH_B_IN" else i * 5, 0, 0]}
                        for i, role in enumerate(ROLES)
                    ],
                },
            }
        ),
        encoding="utf-8",
    )
    env = Environment()
    layout = Layout(env, file=path)
    system = build_simple_system(env)
    layout.prepare()
    assert system.sink.node.id == "WH_B_IN"
    assert system.sink.node.x == 25
    n3 = next(node for node in system.fleet.graph.nodes if node.id == "N3")
    assert system.fleet.graph.distance(n3, system.sink.node) == 10


def test_port_mapping_supports_named_file_endpoint_override():
    env = Environment()
    layout = Layout.from_dict(
        env,
        {
            "schema_version": "1.0",
            "placements": {
                "WH-A": {"kind": "buffer", "position": [-4, 0, 0]},
            },
        },
    )
    nodes, arcs = line()
    layout.set_network(Explicit(LayoutGraph(nodes, arcs)))
    mapping = roles(layout)
    mapping["WH_A_OUT"] = layout.port("WH-A", "out")
    system = build_simple_system(env, nodes=mapping)
    fleet, origin = system.fleet, system.source
    layout.place(
        origin,
        position=Point(-2, 0),
        rotation=0,
        footprint=Footprint(2, 2),
        obstacle=True,
        ports={"out": Port(Point(1, 0), Point(1, 0), Connector(target=layout.node("WH_A_OUT")))},
    )
    layout.prepare()
    assert origin.node.x == -3
    assert origin.node in fleet.graph.nodes


def test_plain_bay_inside_buffer_obstacle_has_no_owner_exemption():
    env = Environment()
    layout = Layout(env)
    origin = build_simple_system(env).source
    layout.place(origin, position=Point(0, 0), rotation=0, footprint=Footprint(2, 2), obstacle=True)
    with pytest.raises(LayoutError, match="block|obstacle"):
        layout.prepare()
    assert "connector" in (build_simple_system.__doc__ or "")


def transport():
    with Environment(seed=17, debug=True) as env:
        env.enable_digest()
        system = build_simple_system(env, prefix="line.")
        kpis = FleetKPIs(system.fleet).attach(env)
        trajectory = []
        env.bus.subscribe(trajectory.append, (AgvMoveStarted, AgvMoveEnded, MissionStateChanged))
        requests = [system.transfer() for _ in range(4)]  # the four orders of 0.18.0, one pallet each
        env.run(until=120)
        assert all(request.mission is not None and not request.mission.live for request in requests)
        # Event sequence numbers are envelopes, not transport trajectories.
        observed = [
            (
                type(event),
                {
                    field.name: getattr(event, field.name)
                    for field in fields(event)
                    if field.name not in {"seq", "ordinal"}
                },
            )
            for event in trajectory
        ]
        return env.fingerprint(), kpis.scalars(), observed, env.entities.snapshot(), env.initial_state


def test_prefixed_trajectories_and_kpis_reproduce_the_run_both_modes_agreed_on():
    """The fingerprint and KPIs pinned at the last commit with explicit mode (e4afae4), where the same prefixed system
    built with concrete objects gave the same fingerprint, KPIs, trajectory and states; and the run is deterministic.
    The fingerprint is pinned again for the vehicle's ``wait`` and ``route`` (studio map spec §6.2), then for the
    capacities and the traffic counters (§6.4, §6.6), then for the eight vehicle states (design W19: the same events
    with the new state names), then for the system on buffers, its four transfers and the KPIs of the fleet layer
    (design §5.8, §6.6), then without the vehicle's ``load`` and ``order`` and the fleet's ``pending`` (Task 18), then
    without the charging station's ``swap_pool`` and the ``mode`` of the charging events (W65), each time the only
    change to the run's projection."""
    fingerprint, kpis, *_ = outcome = transport()
    assert fingerprint.digest == "9d4246ed5d54904a67b7bb12189736b155074252e069c905343667b2578c8121"
    assert kpis == {
        "line.fleet/charges": 2.0,
        "line.fleet/empty_leg_time": 11.791666666666666,
        "line.fleet/energy_charged": 0.0,
        "line.fleet/energy_consumed": 150.0,
        "line.fleet/loaded_leg_time": 18.104066985645936,
        "line.fleet/mission_distance": 32.5,
        "line.fleet/mission_time": 29.8957336523126,
        "line.fleet/missions": 4.0,
        "line.fleet/request_wait": 10.488157894736842,
        "line.fleet/throughput": 0.03333333333333333,
        "line.fleet/time_charging": 0.3714401534138376,
        "line.fleet/time_charging_wait": 0.0,
        "line.fleet/time_idle": 0.0,
        "line.fleet/time_loaded_travel": 0.26840111642743225,
        "line.fleet/time_operational_wait": 0.0,
        "line.fleet/time_service": 0.06666666666666667,
        "line.fleet/time_traffic_wait": 0.0,
        "line.fleet/time_unloaded_travel": 0.29349206349206347,
        "line.fleet/utilization": 0.6285598465861624,
    }
    assert transport() == outcome


@pytest.mark.parametrize("path", ["type", "network"])
def test_file_unset_does_not_replace_existing_code_network(tmp_path, path):
    env = Environment()
    layout = Layout(env)
    nodes, arcs = line()
    layout.set_network(Explicit(LayoutGraph(nodes, arcs)))
    file = tmp_path / "layout.json"
    network = {"type": {"$unset": True}} if path == "type" else {"$unset": True}
    file.write_text(json.dumps({"schema_version": "1.0", "network": network}), encoding="utf-8")
    original = tuple(layout._coordinator._code)
    with pytest.raises(LayoutError, match="network"):
        layout.load(file)
    with pytest.raises(LayoutError, match="nodes"):
        build_simple_system(env)
    assert tuple(layout._coordinator._code) == original
    build_simple_system(env, nodes=roles(layout))
    layout.prepare()
