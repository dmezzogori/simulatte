"""The plant's builder and its preflight: what ``build_plant`` refuses before it builds anything, and the components,
fleets, vehicle types, batteries and placements it builds for the reference plants."""

from __future__ import annotations

import re
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGVState, LiftSpeeds
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.dock import Dock, Truck
from simulatte.intralogistics.events import AgvMoveStarted
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.plant import (
    SLOT_NAMES,
    ConfigError,
    Plant,
    PlantController,
    PlantCoordinator,
    Preflight,
    PreflightError,
    build_plant,
    plant_environment,
    preflight,
)
from simulatte.intralogistics.rack import Rack
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import ShortestDistanceRouter
from simulatte.intralogistics.stand import Stand
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.traffic import FreeFlowController
from simulatte.intralogistics.traffic_policy import WaitOnly
from simulatte.layout import Explicit, Layout, LayoutError, LayoutLimits
from simulatte.server import Server
from tests.intralogistics.plant.support import (
    POINT_VEHICLES,
    fixed_demand,
    idle_controller,
    sr01_config,
    sr02_config,
    sr03a_config,
    sr04_config,
)

SR01_REQUIRED = (
    "area_assignment",
    "storage",
    "retrieval",
    "missions_ab",
    "missions_c",
    "rest",
    "traffic",
    "routing",
)
"""The slots the small reference plant requires: every slot but charging, since its battery is inactive."""


def build(config: Any = None, env: Environment | None = None, **slots: Any) -> Plant:
    config = sr01_config() if config is None else config
    env = plant_environment(config) if env is None else env
    return build_plant(env, config, controller=idle_controller(**slots), demand=fixed_demand([]))


def declarations(env: Environment) -> tuple[list[Any], frozenset[str]]:
    """What the layout of `env` holds from code: its declarations (a network, placements) and its targets. Read from
    the layout's state as ``build_simple_system`` reads it, without freezing the network."""
    coordinator = env.layout._coordinator
    return list(coordinator._code), frozenset(coordinator._targets)


def network_declared(env: Environment) -> bool:
    coordinator = env.layout._coordinator
    return any("network" in patch for _, patch in coordinator._code)


def live_ids(env: Environment) -> list[str]:
    return sorted(entity.id for entity in env.entities.live())


# --- the preflight: a plant with a required slot empty is refused, with nothing built ------------------------------


@pytest.mark.parametrize("slot", SR01_REQUIRED)
def test_a_missing_slot_builds_nothing(slot: str) -> None:
    config = sr01_config()
    env = plant_environment(config)
    Server(env=env, capacity=1, name="other")  # the environment already holds an entity of another model
    before, declared = live_ids(env), declarations(env)
    assert declared == ([], frozenset({"other"}))
    with pytest.raises(PreflightError) as caught:
        build(config, env, **{slot: None})
    assert caught.value.preflight == Preflight(required=SR01_REQUIRED, missing=(slot,))
    assert slot in str(caught.value)
    assert live_ids(env) == before
    assert declarations(env) == declared and not network_declared(env)
    assert Coordinator.of(env) is None
    plant = build(config, env)  # the same environment then builds with a complete controller
    assert network_declared(env) and Coordinator.of(env) is plant.coordinator
    assert "other" in live_ids(env)


def test_several_missing_slots_are_listed_in_slot_order() -> None:
    controller = idle_controller(routing=None, area_assignment=None, missions_c=None)
    found = preflight(sr01_config(), controller)
    assert found == Preflight(SR01_REQUIRED, ("area_assignment", "missions_c", "routing"))
    assert not found.ok
    assert preflight(sr01_config(), idle_controller()).ok


def test_charging_is_required_exactly_when_the_battery_is_active() -> None:
    assert "charging" not in preflight(sr01_config(), idle_controller()).required
    assert preflight(sr01_config(), idle_controller(charging=None)).ok
    active = preflight(sr02_config(), idle_controller(charging=None))
    assert active.required == tuple(name for name in SLOT_NAMES)
    assert active.missing == ("charging",)
    with pytest.raises(PreflightError, match="charging"):
        build(sr02_config(), charging=None)


def test_without_helpers_storage_and_retrieval_are_not_required() -> None:
    controller = idle_controller(storage=None, retrieval=None, uses_helpers=False)
    found = preflight(sr01_config(), controller)
    assert found.required == ("area_assignment", "missions_ab", "missions_c", "rest", "traffic", "routing")
    assert found.ok
    assert not preflight(sr01_config(), idle_controller(storage=None)).ok


class Joint(PlantController):
    """A joint controller: it decides for the five barrier slots itself."""

    def decide(self, view: Any) -> Any:
        return iter(())


def test_a_joint_controller_needs_only_traffic_and_routing() -> None:
    joint = Joint(traffic=WaitOnly(), routing=ShortestDistanceRouter())
    assert joint.joint and not idle_controller().joint
    assert preflight(sr01_config(), joint) == Preflight(("traffic", "routing"), ())
    assert preflight(sr02_config(), joint).ok  # charging too is decided by the joint controller
    assert preflight(sr01_config(), Joint(traffic=WaitOnly())).missing == ("routing",)
    plant = build_plant(plant_environment(sr01_config()), sr01_config(), controller=joint, demand=fixed_demand([]))
    assert plant.coordinator.controller is joint


def test_the_controller_must_be_a_plant_controller() -> None:
    from simulatte.intralogistics.control import Controller

    with pytest.raises(TypeError, match="PlantController"):
        preflight(sr01_config(), Controller())  # type: ignore[arg-type]


class NoListens:
    """A decision slot without ``listens``."""

    def decide(self, view: Any) -> None:
        return None


class NoChoose:
    """A decision slot given for a helper slot: it has ``listens`` and ``decide`` and no ``choose``."""

    listens = frozenset()

    def decide(self, view: Any) -> None:
        return None


@pytest.mark.parametrize(
    ("slot", "value", "expected"),
    [
        (
            "missions_ab",
            NoListens(),
            "the slot missions_ab is an instance of NoListens, which has no listens (a decision slot has listens and "
            "decide)",
        ),
        ("missions_ab", NoListens, "the slot missions_ab is the class NoListens (give an instance)"),
        (
            "retrieval",
            NoChoose(),
            "the slot retrieval is an instance of NoChoose, which has no choose (a helper slot has choose)",
        ),
        ("retrieval", NoChoose, "the slot retrieval is the class NoChoose (give an instance)"),
        ("traffic", WaitOnly, "the slot traffic is the class WaitOnly (give an instance)"),
        ("routing", object(), "the slot routing is an instance of object, which has no route (a router has route)"),
    ],
)
def test_a_slot_object_that_is_not_a_slot_builds_nothing(slot: str, value: object, expected: str) -> None:
    """An object without the slot's interface (``listens`` and ``decide`` for a decision slot,
    ``choose`` for a helper, a traffic policy's or a router's methods), or a class given for an instance, is refused
    by ``preflight`` and so by ``build_plant`` with a ``TypeError`` naming the slot, before anything is built; left to
    the run, it would fail later with an ``AttributeError`` that names no slot."""
    config = sr01_config()
    with pytest.raises(TypeError, match=re.escape(expected)):
        preflight(config, idle_controller(**{slot: value}))
    env = plant_environment(config)
    with pytest.raises(TypeError, match=re.escape(expected)):
        build(config, env, **{slot: value})
    assert live_ids(env) == [] and declarations(env) == ([], frozenset()) and Coordinator.of(env) is None


def test_every_slot_object_that_is_not_a_slot_is_named_in_slot_order() -> None:
    controller = idle_controller(routing=ShortestDistanceRouter, storage=NoListens(), missions_c=NoListens)
    with pytest.raises(TypeError) as caught:
        preflight(sr01_config(), controller)
    message = str(caught.value)
    assert message.index("storage") < message.index("missions_c") < message.index("routing")
    assert "which has no choose" in message and "the class NoListens" in message
    assert "the class ShortestDistanceRouter" in message


# --- what the builder refuses before it builds -------------------------------------------------------------------


def test_an_invalid_configuration_builds_nothing() -> None:
    config = sr01_config().replace("warehouse.N_x", None)
    env = Environment(seed=9950000)
    with pytest.raises(ConfigError) as caught:
        build(config, env, routing=None)  # validation comes before the preflight
    assert [problem.path for problem in caught.value.problems] == ["warehouse.N_x"]
    assert live_ids(env) == [] and declarations(env) == ([], frozenset())


def test_a_second_build_on_the_environment_raises() -> None:
    plant = build()
    before = live_ids(plant.env)
    with pytest.raises(ValueError, match="coordinator"):
        build(env=plant.env)
    assert live_ids(plant.env) == before


def test_a_declared_network_raises() -> None:
    config = sr01_config()
    env = plant_environment(config)
    from simulatte.intralogistics.plant import plant_geometry, plant_network

    env.layout.set_network(plant_network(plant_geometry(config), config).explicit())
    code = declarations(env)
    with pytest.raises(LayoutError, match="network"):
        build(config, env)
    assert declarations(env) == code and live_ids(env) == []


def test_a_warm_up_mismatch_raises() -> None:
    config = sr01_config().replace("run.warm_up", 10)
    env = Environment(seed=9950001)  # warm-up 0.0
    with pytest.raises(ValueError, match=r"warm-up.*in an experiment, set the model's warmup="):
        build(config, env)
    assert env._layout is None  # the refused build did not create the layout
    assert live_ids(env) == [] and declarations(env) == ([], frozenset())
    env.configure_kpis(warmup=10.0)
    assert build(config, env).horizon == 3610.0


def test_build_plant_on_an_activated_environment_raises_and_creates_nothing() -> None:
    env = plant_environment(sr01_config())
    env.layout.set_network(Explicit(sr01_network_graph()))
    env.activate()
    before = live_ids(env)
    with pytest.raises(RuntimeError, match="activation"):
        build(env=env)
    assert live_ids(env) == before and Coordinator.of(env) is None


def sr01_network_graph() -> Any:
    from simulatte.intralogistics.plant import plant_geometry, plant_network

    return plant_network(plant_geometry(sr01_config()), sr01_config()).graph


@pytest.mark.parametrize(
    ("name", "congestion"),
    [
        ("parking-A", True),
        ("coordinator", True),
        ("A-1", True),
        ("fleet-C", True),
        ("rack-W0", False),
        ("PA", True),  # a node: its binding is an entity
        ("lane:SA0.0:1", True),  # a zone of the reservation controller
        ("aisle:W0", True),  # an aisle zone
        ("B:1~B:2", True),  # a segment of the reservation controller
    ],
)
def test_a_name_clash_builds_nothing(name: str, congestion: bool) -> None:
    """The plant's components, nodes and, under congestion, zones and segments share the entities' namespace: an
    entity already named as one of them is refused before anything is declared or created."""
    config = sr01_config().replace("network.congestion", congestion)
    env = plant_environment(config)
    Server(env=env, capacity=1, name=name)
    before, declared = live_ids(env), declarations(env)
    with pytest.raises(ValueError, match=f"already holds entities named {name!r}"):
        build(config, env)
    assert live_ids(env) == before and declarations(env) == declared and Coordinator.of(env) is None


@pytest.mark.parametrize("config", [sr01_config(), sr03a_config()], ids=["sr01", "sr03a"])
def test_the_names_refused_cover_every_entity_the_plant_makes(config: Any) -> None:
    """Every id the clash check refuses is an entity once the plant is activated, and every entity of the activated
    plant is one of them; no corridor is among them (the plant's controller derives none)."""
    from simulatte.intralogistics.plant.builder import _Builder

    env = plant_environment(config)
    names = _Builder(env, config, config.with_defaults(), idle_controller(), fixed_demand([])).names()
    build(config, env)
    env.activate()
    live = set(live_ids(env))
    assert live == set(names)
    assert not any(name.startswith("corridor:") for name in live)


@pytest.mark.parametrize("seed", range(9950000, 9950040))
def test_no_corridor_is_derived_over_the_rows_or_the_aisles(seed: int) -> None:
    """The builder passes the nodes of the rows and of the aisle zones to the reservation controller's ``no_corridor``,
    so no corridor is derived over a row's nodes or an aisle zone's nodes (a row and an aisle are zones already).
    On the plant's network (two-lane backbones, end aisles two-lane) every corridor that derivation with only the rows
    left out would give lies over an aisle zone, so with the aisle zones left out too none is left. Checked on
    ``sr01_config()``, ``sr03a_config()`` and ``sr04_config()`` and on 40 of `test_network`'s random plants (both
    orientations, 0 to 2 cross aisles), and on the built small and transverse reference plants."""
    from simulatte.intralogistics.network import TrafficNetwork
    from simulatte.intralogistics.plant import plant_geometry, plant_network
    from tests.intralogistics.plant.support import sr04_config
    from tests.intralogistics.plant.test_network import random_config

    configs = [random_config(seed)]
    if seed == 9950000:
        configs += [sr01_config(), sr03a_config(), sr04_config()]
    for config in configs:
        net = plant_network(plant_geometry(config), config)
        node = {n.id: n for n in net.graph.nodes}

        def nodes_of(prefix: str) -> set[Any]:
            return {
                node[m]
                for zone_id, zone in net.zones.items()
                if zone_id.startswith(prefix)
                for m in zone["members"]
                if isinstance(m, str)
            }

        lanes, aisles = nodes_of("lane:"), nodes_of("aisle:")
        capacities = {node[k]: v for k, v in net.capacities.items()}
        rows_only = TrafficNetwork(net.graph, capacities=capacities, no_corridor=lanes)
        assert rows_only.corridors and all(not aisles.isdisjoint(c.nodes) for c in rows_only.corridors)
        assert TrafficNetwork(net.graph, capacities=capacities, no_corridor=lanes | aisles).corridors == ()
    if seed == 9950000:
        for config in (sr01_config(), sr03a_config()):
            plant = build(config)
            plant.env.activate()
            traffic = plant.traffic_controller
            assert isinstance(traffic, ReservationController) and traffic.network.corridors == ()


def test_zones_and_segments_are_entities_only_under_congestion() -> None:
    config = sr01_config().replace("network.congestion", False)
    env = plant_environment(config)
    Server(env=env, capacity=1, name="lane:SA0.0:1")
    Server(env=env, capacity=1, name="B:1~B:2")
    build(config, env)
    env.activate()  # the free-flow plant makes neither entity
    assert env.entities.kind_of("lane:SA0.0:1") == "server" and env.entities.kind_of("B:1~B:2") == "server"


def test_a_demand_trace_is_not_accepted_yet() -> None:
    env = plant_environment(sr01_config())
    with pytest.raises(TypeError, match="DemandContext"):
        build_plant(env, sr01_config(), controller=idle_controller(), demand=object())  # type: ignore[arg-type]
    assert env._layout is None  # the refused build did not create the layout
    Layout(env, limits=LayoutLimits())  # so a layout can still be given its file or limits
    assert live_ids(env) == [] and declarations(env) == ([], frozenset())


def test_plant_environment() -> None:
    env = plant_environment(sr01_config())
    assert env.seed == 20261129 and env.warmup == 0.0
    env = plant_environment(sr01_config().replace("run.warm_up", 10), debug=True)
    assert env.warmup == 10.0 and env.seed == 20261129


# --- the reference plants, built ---------------------------------------------------------------------------------


def test_sr01_builds() -> None:
    plant = build()
    env = plant.env
    names = {entity.id: entity for entity in env.entities.live()}
    expected = {
        "stand-L1": Stand,
        "rack-W0": Rack,
        "area-0.0": StagingArea,
        "area-0.1": StagingArea,
        "dock-D0": Dock,
        "parking-A": ParkingArea,
        "parking-B": ParkingArea,
        "parking-C": ParkingArea,
        "station-A": ChargingStation,
        "station-B": ChargingStation,
        "station-C": ChargingStation,
        "fleet-A": Fleet,
        "fleet-B": Fleet,
        "fleet-C": Fleet,
        "coordinator": PlantCoordinator,
    }
    for name, kind in expected.items():
        assert isinstance(names[name], kind), name
    assert {name for name in names if name[0] in "ABC" and name[1] == "-"} == {"A-1", "B-1", "C-1"}
    assert [stand.id for stand in plant.stands] == ["stand-L1"]
    assert [(rack.id, rack.capacity) for rack in plant.racks] == [("rack-W0", 24)]
    assert [(area.id, area.capacity) for area in plant.areas] == [("area-0.0", 33), ("area-0.1", 33)]
    assert [dock.id for dock in plant.docks] == ["dock-D0"]
    assert {key: [agv.id for agv in fleet.vehicles] for key, fleet in plant.fleets.items()} == {
        "A": ["A-1"],
        "B": ["B-1"],
        "C": ["C-1"],
    }
    assert {key: area.capacity for key, area in plant.parking.items()} == {"A": 1, "B": 1, "C": 1}
    assert {key: station.n_slots for key, station in plant.stations.items()} == {"A": 1, "B": 1, "C": 1}
    assert plant.coordinator is Coordinator.of(env) and plant.coordinator.id == "coordinator"
    assert plant.horizon == 3600.0
    assert isinstance(plant.traffic_controller, ReservationController)
    assert all(fleet.traffic_controller is plant.traffic_controller for fleet in plant.fleets.values())
    assert all(fleet.router is plant.router for fleet in plant.fleets.values())
    assert plant.fleet_of("A") is plant.fleets["A"] and plant.fleet_of("C") is plant.fleets["C"]
    with pytest.raises(ValueError, match="'A', 'B' or 'C'"):
        plant.fleet_of("AB")  # type: ignore[arg-type]
    assert plant.orders() == ()

    env.activate()  # the layout is prepared: nodes, lanes and placements resolve
    assert {fleet: [agv.current_node.id for agv in plant.fleets[fleet].vehicles] for fleet in "ABC"} == {
        "A": ["PA"],
        "B": ["PB"],
        "C": ["PC"],
    }
    assert {key: [agv.id for agv in area.parked] for key, area in plant.parking.items()} == {
        "A": ["A-1"],
        "B": ["B-1"],
        "C": ["C-1"],
    }
    assert plant.stands[0].node.id == "L1" and plant.docks[0].node.id == "D0"
    assert [node.id for node in plant.racks[0].aisle] == [f"W0:{v}" for v in range(6)]
    for area in plant.areas:
        lanes = area.lanes()
        assert len(lanes) == 3
        name = f"SA{area.id[len('area-') :]}"
        assert [lane.zone.id for lane in lanes] == [f"lane:{name}:{r}" for r in (1, 2, 3)]
        assert [lane.junctions[0].id for lane in lanes] == [
            {"SA0.0": f"B:{r}", "SA0.1": f"B:{r + 4}"}[name] for r in (1, 2, 3)
        ]
    assert plant.areas[0].position(0, 0).node.id == "SA0.0:1.1"
    assert plant.areas[1].position(2, 10).node.id == "SA0.1:3.11"
    assert (plant.areas[0].drop_off, plant.areas[0].pick_up) == ("start", "end")


def test_sr01_vehicle_types() -> None:
    plant = build()
    types = {key: fleet.vehicles[0].agv_type for key, fleet in plant.fleets.items()}
    for key, kind in types.items():
        profile = kind.speed_profile
        assert profile.limits(load_weight=1.0).v_max == 1.0  # loaded
        assert profile.limits(load_weight=0.0).v_max == 1.0  # unloaded
        assert profile.limits(load_weight=1.0, battery_level=0.1).v_max == 1.0  # not slowed by its battery
        limits = profile.limits()
        assert (limits.accel, limits.decel) == (0.5, 0.5)
        assert (kind.load_time, kind.unload_time) == (4.0, 4.0)
        assert (kind.length, kind.width, kind.min_gap) == (2.0, 0.8, 0.5)
        assert kind.battery_capacity is None and kind.depletion_fn is None and kind.idle_power == 0.0
        assert kind.lift == (None if key == "C" else LiftSpeeds(0.5, 0.5, 0.5, 0.5)), key
    assert [agv.battery for fleet in plant.fleets.values() for agv in fleet.vehicles] == [None, None, None]
    assert [sku.id for sku in plant.coordinator.skus.values()] == ["S1", "S2"]
    assert {(sku.weight, sku.volume) for sku in plant.coordinator.skus.values()} == {(1.0, 1.0)}


def test_sr01_compatibility_by_holder_kind() -> None:
    """Vehicles of A and B serve stands, racks and staging areas; vehicles of C staging areas and trucks."""
    plant = build()
    env = plant.env
    env.activate()
    truck = Truck(env=env, dock=plant.docks[0], capacity=33)
    sku = plant.coordinator.skus["S1"]
    places = {
        "stand": plant.stands[0].position,
        "rack": plant.racks[0].positions[0],
        "area": plant.areas[0].positions[0],
        "truck": truck.positions[0],
    }
    lifting = plant.fleets["A"].vehicles[0].agv_type.compatible
    loading = plant.fleets["C"].vehicles[0].agv_type.compatible
    assert {name: lifting(place) for name, place in places.items()} == {
        "stand": True,
        "rack": True,
        "area": True,
        "truck": False,
    }
    assert {name: loading(place) for name, place in places.items()} == {
        "stand": False,
        "rack": False,
        "area": True,
        "truck": True,
    }
    pallet = create_pallet(plant.stands[0].position, sku)
    assert lifting(pallet) and not loading(pallet)
    assert plant.fleets["B"].vehicles[0].agv_type.compatible(pallet)


def test_sr01_stations_and_parking_by_fleet() -> None:
    """The parking area of each interface admits its fleet; stations A and B admit A and B, station C admits C."""
    plant = build()
    names = {
        key: ([a.id for a in fleet.parking_areas], [s.id for s in fleet.charging_stations])
        for key, fleet in plant.fleets.items()
    }
    assert names == {
        "A": (["parking-A"], ["station-A", "station-B"]),
        "B": (["parking-B"], ["station-A", "station-B"]),
        "C": (["parking-C"], ["station-C"]),
    }


def test_sr01_placements() -> None:
    """The racks and the staging areas are placed at the boxes the plant's geometry gives them; the outline the layout
    computes from each component's constants is the same box; the dock is placed by its outline."""
    plant = build()
    rack = plant.racks[0]
    assert (rack.bay_width, rack.depth, rack.aisle_width, rack.heading) == (1.2, 1.3, 3.0, 0.0)
    assert rack.levels == (0.0, 1.7) and rack.places_per_span == 3 and rack.sides == ("left", "right")
    area = plant.areas[0]
    assert (area.pitch, area.margin, area.heading) == ((1.2, 0.8), (0.2, 0.0), 0.0)
    bundle = plant.env.layout.prepare().bundle
    placements, targets = bundle["resolved"]["placements"], bundle["targets"]

    def box(key: str) -> tuple[float, float, float, float]:
        xs = [corner[0] for corner in targets[key]["outline"]]
        ys = [corner[1] for corner in targets[key]["outline"]]
        return min(xs), min(ys), max(xs), max(ys)

    expected = {
        "rack-W0": ((7.95, 2.8), (5.9, 5.6), (5.0, 0.0, 10.9, 5.6)),
        "area-0.0": ((22.7, 1.2), (13.6, 2.4), (15.9, 0.0, 29.5, 2.4)),
        "area-0.1": ((22.7, 4.4), (13.6, 2.4), (15.9, 3.2, 29.5, 5.6)),
    }
    for key, (centre, size, corners) in expected.items():
        placement = placements[key]
        assert tuple(placement["position"])[:2] == pytest.approx(centre, abs=1e-9), key
        assert placement["rotation"] == 0.0
        assert (placement["footprint"]["width"], placement["footprint"]["depth"]) == pytest.approx(size, abs=1e-9)
        assert box(key) == pytest.approx(corners, abs=1e-9), key
    assert {key: targets[key]["explicitly_placed"] for key in ("rack-W0", "area-0.0", "area-0.1", "dock-D0")} == {
        "rack-W0": True,
        "area-0.0": True,
        "area-0.1": True,
        "dock-D0": False,
    }
    assert box("dock-D0") == pytest.approx((34.5, 1.6, 48.1, 4.0), abs=1e-9)


def test_congestion_false_selects_free_flow() -> None:
    plant = build(sr01_config().replace("network.congestion", False))
    assert isinstance(plant.traffic_controller, FreeFlowController)
    assert all(fleet.traffic_controller is plant.traffic_controller for fleet in plant.fleets.values())


def test_the_vehicle_width_is_given_to_the_vehicle_type_and_is_absent_otherwise() -> None:
    points = sr01_config().with_overrides(POINT_VEHICLES)
    plant = build(points.with_overrides({"fleets.A.vehicle_width": "0.8", "fleets.C.vehicle_width": "0.9"}))
    assert {key: fleet.vehicles[0].agv_type.width for key, fleet in plant.fleets.items()} == {
        "A": 0.8,
        "B": None,
        "C": 0.9,
    }
    assert build(points).fleets["A"].vehicles[0].agv_type.width is None


def travel(plant: Plant, agv: Any, goal: str) -> Any:
    """Move `agv` of fleet A to the node `goal`, as a mission does."""
    nodes = {node.id: node for node in plant.env.layout.prepare().network.graph.nodes}

    def mission() -> Any:
        agv.transition_to(AGVState.UNLOADED_TRAVEL)
        yield from plant.fleets["A"].executor.travels.travel(agv, nodes[goal], loaded=False, purpose="travel")
        agv.transition_to(AGVState.IDLE)

    return plant.env.process(mission())


def backbone_meeting(**given: Any) -> tuple[float, list[Any]]:
    """The load plant with point vehicles but those of fleet A, of length 2 m and gap 0.5 m, and no passing speed but
    `given`, one at each end of its backbone and sent to the other end at once: the time they take, and their moves."""
    bodies = {"fleets.A.vehicle_length": 2, "fleets.A.min_gap": "0.5"}
    config = sr04_config().with_overrides({**POINT_VEHICLES, **bodies, **given})
    env = plant_environment(config)
    moves: list[Any] = []
    env.bus.subscribe(moves.append, (AgvMoveStarted,))
    plant = build(config, env)
    env.activate()
    first, second = plant.fleets["A"].vehicles
    env.run(until=travel(plant, second, "A:6"))
    env.run(until=travel(plant, first, "A:0"))
    start, mark = env.now, len(moves)
    env.run(until=travel(plant, first, "A:6") & travel(plant, second, "A:0"))
    return env.now - start, moves[mark:]


def test_a_passing_speed_slows_two_vehicles_that_meet_on_a_backbone() -> None:
    """Two vehicles crossing on the two-lane backbone take the same time with no passing speed as with one at the
    vehicles' speed of 1 m/s or above, and longer with 0.5 m/s: the moves on the arcs where they pass are recorded
    longer."""
    free, free_moves = backbone_meeting()
    slowed, slowed_moves = backbone_meeting(**{"network.passing_speed": "0.5"})
    assert slowed > free
    for off in ("1", "100"):
        assert backbone_meeting(**{"network.passing_speed": off}) == (free, free_moves)

    def durations(moves: list[Any]) -> dict[tuple[str, str, str], float]:
        return {(m.agv, m.from_node, m.to_node): m.t_end - m.t for m in moves}

    before, after = durations(free_moves), durations(slowed_moves)
    assert after.keys() == before.keys()
    assert any(after[key] > before[key] + 1e-9 for key in before)
    assert all(after[key] >= before[key] - 1e-9 for key in before)


def test_a_passing_speed_without_congestion_builds_and_runs() -> None:
    config = sr01_config().with_overrides({"network.passing_speed": "0.5", "network.congestion": False})
    plant = build(config)
    assert isinstance(plant.traffic_controller, FreeFlowController)
    plant.env.run(until=60)
    assert plant.env.now == 60


def test_sr02_battery() -> None:
    """The vehicles of the small plant with batteries (``sr02_config()``) start with initial_charge x E_max, drain
    consumption_by_meter per metre and charge at charging_rate."""
    plant = build(sr02_config())
    for fleet in plant.fleets.values():
        kind = fleet.vehicles[0].agv_type
        assert kind.battery_capacity == 1.0 and kind.idle_power == 0.0
        assert kind.depletion_fn is not None and kind.recharge_fn is not None
        assert kind.depletion_fn(11.0, 1.0, 1.0) == pytest.approx(0.0011, abs=1e-12)
        assert kind.depletion_fn(11.0, 0.0, 0.5) == kind.depletion_fn(11.0, 1.0, 1.0)  # loaded or not, any speed
        assert kind.recharge_fn(0.1989, 1.0) == pytest.approx(801.1, abs=1e-9)
        for agv in fleet.vehicles:
            assert agv.battery is not None and agv.battery.level == 0.2


def test_sr03a_builds() -> None:
    """Shared management of A and B (the transverse plant): one shared fleet AB, its first N_A vehicles at PA and the
    others at PB."""
    plant = build(sr03a_config())
    assert list(plant.fleets) == ["AB", "C"]
    shared = plant.fleets["AB"]
    assert shared.id == "fleet-AB" and [agv.id for agv in shared.vehicles] == ["AB-1", "AB-2", "AB-3", "AB-4"]
    assert plant.fleet_of("A") is shared and plant.fleet_of("B") is shared
    assert [agv.id for agv in plant.fleets["C"].vehicles] == ["C-1", "C-2"]
    assert [station.id for station in shared.charging_stations] == ["station-A", "station-B"]
    assert [area.id for area in shared.parking_areas] == ["parking-A", "parking-B"]
    assert [(rack.id, rack.capacity) for rack in plant.racks] == [("rack-W0", 24), ("rack-W1", 24)]
    assert [rack.heading for rack in plant.racks] == [90.0, 90.0]
    assert [area.id for area in plant.areas] == ["area-0.0", "area-1.0"]
    assert [dock.id for dock in plant.docks] == ["dock-D0", "dock-D1"]
    assert [stand.id for stand in plant.stands] == ["stand-L1", "stand-L2", "stand-L3"]
    plant.env.activate()
    assert [agv.current_node.id for agv in shared.vehicles] == ["PA", "PA", "PB", "PB"]
    assert {key: [agv.id for agv in area.parked] for key, area in plant.parking.items()} == {
        "A": ["AB-1", "AB-2"],
        "B": ["AB-3", "AB-4"],
        "C": ["C-1", "C-2"],
    }
    bundle = plant.env.layout.prepare().bundle
    for rack in plant.racks:  # the explicit placement and the outline agree in a transverse warehouse too
        corners = bundle["targets"][rack.id]["outline"]
        placement = bundle["resolved"]["placements"][rack.id]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        assert placement["rotation"] == 90.0
        assert tuple(placement["position"])[:2] == pytest.approx(
            ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), abs=1e-9
        )
        assert placement["footprint"]["width"] == pytest.approx(max(ys) - min(ys), abs=1e-9)
        assert placement["footprint"]["depth"] == pytest.approx(max(xs) - min(xs), abs=1e-9)


def test_a_rack_of_one_vertical_builds_and_prepares() -> None:
    """A rack of one vertical (N_x = N_y = 1, R = 1) has no heading from its nodes: the builder gives it one."""
    config = sr01_config().with_overrides({"warehouse.N_x": 1, "warehouse.N_y": 1, "warehouse.rack_span_positions": 1})
    plant = build(config)
    (rack,) = plant.racks
    assert rack.verticals == 1 and rack.heading == 0.0
    bundle = plant.env.layout.prepare().bundle
    assert bundle["resolved"]["placements"]["rack-W0"]["rotation"] == 0.0
    plant.env.activate()
    assert [node.id for node in rack.aisle] == ["W0:0"]


def test_every_component_is_built_before_activation() -> None:
    """A stand, rack, staging area or dock built after activation raises: the builder builds none after."""
    plant = build()
    plant.env.activate()
    with pytest.raises(RuntimeError, match="before activation"):
        Stand(env=plant.env, name="stand-late", node=plant.env.layout.node("L1"))
