"""The stable entry points exported by the top-level package (spec section 3, D48)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import simulatte
from simulatte.environment import Environment
from simulatte.events import DomainEvent, Event, ObserverEvent
from simulatte.failures import RunFailure, fail
from simulatte.kpi import KPI, Collector
from simulatte.layout import Layout
from simulatte.provenance import Provenance
from simulatte.model import model, get_model_spec, Range, Length, Description
from simulatte.stopping import Horizon, FinitePopulation, Population
from simulatte.runner import Runner
from simulatte.trace import Trace, TraceRecorder

EXPECTED = {
    "model": model,
    "get_model_spec": get_model_spec,
    "Range": Range,
    "Length": Length,
    "Description": Description,
    "Horizon": Horizon,
    "FinitePopulation": FinitePopulation,
    "Population": Population,
    "Collector": Collector,
    "DomainEvent": DomainEvent,
    "Environment": Environment,
    "Event": Event,
    "KPI": KPI,
    "Layout": Layout,
    "ObserverEvent": ObserverEvent,
    "Provenance": Provenance,
    "RunFailure": RunFailure,
    "Runner": Runner,
    "Trace": Trace,
    "TraceRecorder": TraceRecorder,
    "fail": fail,
}


def test_top_level_exports() -> None:
    assert set(simulatte.__all__) == set(EXPECTED)
    for name, obj in EXPECTED.items():
        assert getattr(simulatte, name) is obj, name


def test_component_classes_stay_in_their_modules() -> None:
    for name in ("Server", "ShopFloor", "ProductionJob", "PreShopPool", "Router", "Fleet"):
        assert name not in simulatte.__all__
        assert not hasattr(simulatte, name)


def test_importing_a_submodule_first_does_not_cycle() -> None:
    import simulatte.intralogistics

    # The intralogistics package imports its names on first use: each of its modules is imported first, then every
    # name of the package is read, in a fresh interpreter.
    folder = Path(simulatte.intralogistics.__file__).parent
    intralogistics = [
        f"simulatte.intralogistics.{path.stem}" for path in sorted(folder.glob("*.py")) if path.stem != "__init__"
    ]
    assert len(intralogistics) > 20
    read = "import simulatte.intralogistics as p; [getattr(p, name) for name in p.__all__]"
    for module in (
        "simulatte.server",
        "simulatte.intralogistics",
        "simulatte.trace",
        "simulatte.logsinks",
        *intralogistics,
    ):
        result = subprocess.run(
            [sys.executable, "-c", f"import {module}; {read}"],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert result.returncode == 0, result.stderr


def test_runner_is_lazy_but_discoverable() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, simulatte; assert 'multiprocessing' not in sys.modules; "
            "assert 'tqdm' not in sys.modules; assert 'Runner' in dir(simulatte); "
            "from simulatte import Runner; assert Runner is simulatte.Runner",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_layout_is_lazy_but_discoverable() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, simulatte; "
            "assert 'simulatte.layout' not in sys.modules; "
            "assert 'simulatte.intralogistics.graph' not in sys.modules; "
            "assert 'Layout' in dir(simulatte); from simulatte import Layout; "
            "assert Layout is simulatte.Layout",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_a_layout_without_a_network_imports_no_fleet_traffic_or_agv_module() -> None:
    """Spec §9: preparing, running and reading the layout of a production model leaves these modules unloaded."""
    absent = (
        "simulatte.intralogistics.fleet",
        "simulatte.intralogistics.traffic",
        "simulatte.intralogistics.reservation",
        "simulatte.intralogistics.agv",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from simulatte import Environment, Layout; "
            "from simulatte.builders import build_immediate_release_system; "
            "env = Environment(seed=1); layout = Layout(env); build_immediate_release_system(env=env); "
            "result = layout.prepare(); env.run(until=50); assert result.bundle['network'] is None; "
            "assert env.manifest().requested['layout'] == result.bundle.manifest(); "
            f"loaded = [name for name in {absent!r} if name in sys.modules]; "
            "assert not loaded, loaded",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_intralogistics_names_are_imported_on_first_use() -> None:
    import importlib

    import simulatte.intralogistics as intralogistics

    assert set(intralogistics.__all__) <= set(dir(intralogistics))
    for name in intralogistics.__all__:
        module = importlib.import_module(f"simulatte.intralogistics.{intralogistics._MODULES[name]}")
        assert getattr(intralogistics, name) is getattr(module, name), name
    assert not hasattr(intralogistics, "Missing")
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from simulatte.intralogistics.graph import LayoutGraph; "
            "assert 'simulatte.intralogistics.fleet' not in sys.modules; "
            "from simulatte.intralogistics import Fleet; "
            "from simulatte.intralogistics.fleet import Fleet as F; assert Fleet is F",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


FLEET_LAYER = {
    "WaitOnly": "traffic_policy",
    "StayIdle": "traffic",
    "TrafficWait": "traffic",
    "BUSY_STATES": "agv",
    "LiftSpeeds": "agv",
    "Pallet": "pallet",
    "Position": "pallet",
    "PositionState": "pallet",
    "Operation": "pallet",
    "Holder": "pallet",
    "Phase": "pallet",
    "Service": "pallet",
    "create_pallet": "pallet",
    "remove_pallet": "pallet",
    "live_pallets": "pallet",
    "Buffer": "buffer",
    "StationUse": "charging",
    "Fleet": "fleet",
    "MissionRules": "fleet",
    "SendPurpose": "fleet",
    "Mission": "mission",
    "MissionState": "mission",
    "MissionExecutor": "mission",
    "Trigger": "control",
    "InvalidDecision": "control",
    "register_rules": "control",
    "Controller": "control",
    "Dispatch": "control",
    "Rest": "control",
    "Charging": "control",
    "Decision": "control",
    "Assign": "control",
    "Revoke": "control",
    "ReplacePallet": "control",
    "Send": "control",
    "Charge": "control",
    "Stay": "control",
    "Coordinator": "coordinator",
    "TransportRequest": "coordinator",
    "View": "view",
    "NearestIdle": "policies",
    "RoundRobin": "policies",
    "NearestParking": "policies",
    "ThresholdThenFull": "policies",
    "EnergyAware": "policies",
    "StayInPlace": "policies",
    "SimpleSystem": "builders",
}
"""Every name ``simulatte.intralogistics`` exports that 0.18.0 did not (the base of plan 1, 07fbc29a: parts A and B, the
vehicle states and the retry delay), each with the module that defines it; dropping one from ``__all__`` fails here."""


def test_the_names_of_the_fleet_layer_are_exported_and_imported_on_first_use() -> None:
    import importlib

    import simulatte.intralogistics as intralogistics

    for name, module in FLEET_LAYER.items():
        assert name in intralogistics.__all__, name
        defined = importlib.import_module(f"simulatte.intralogistics.{module}")
        assert getattr(intralogistics, name) is getattr(defined, name), name
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from simulatte.intralogistics.graph import LayoutGraph; "
            "assert 'simulatte.intralogistics.coordinator' not in sys.modules; "
            "from simulatte.intralogistics import Coordinator, Buffer; "
            "from simulatte.intralogistics.coordinator import Coordinator as C; assert Coordinator is C",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


EXPORTS = frozenset(
    {
        # graph and routing
        "Node",
        "Arc",
        "LayoutGraph",
        "Router",
        "Route",
        "RouteRequest",
        "ShortestDistanceRouter",
        "FastestRouter",
        "CongestionAwareRouter",
        # traffic
        "TrafficController",
        "TrafficView",
        "TrafficPolicy",
        "FreeFlowController",
        "ReservationController",
        "StandardTrafficPolicy",
        "WaitOnly",
        "KeepWaiting",
        "Reroute",
        "StepAside",
        "GiveUp",
        "StayIdle",
        "Zone",
        "Claim",
        "ClaimItem",
        "ClaimRequest",
        "Segment",
        "Corridor",
        "WaitHooks",
        "TrafficWait",
        "Blocker",
        "Disposition",
        "Granted",
        "Rerouted",
        "SteppedAside",
        "GaveUp",
        # vehicles
        "SKU",
        "AGV",
        "AGVType",
        "AGVState",
        "BUSY_STATES",
        "LiftSpeeds",
        "SpeedProfile",
        "TrapezoidalProfile",
        "Kinematics",
        "Battery",
        # pallets, holders and facilities
        "Pallet",
        "Position",
        "PositionState",
        "Operation",
        "Holder",
        "Phase",
        "Service",
        "create_pallet",
        "remove_pallet",
        "live_pallets",
        "Buffer",
        "Stand",
        "Rack",
        "RackSlot",
        "RackSide",
        "StagingArea",
        "Lane",
        "Side",
        "Dock",
        "Truck",
        "ChargingStation",
        "StationUse",
        "ParkingArea",
        # fleet, missions and decisions
        "Fleet",
        "MissionRules",
        "SendPurpose",
        "Mission",
        "MissionState",
        "MissionExecutor",
        "Trigger",
        "InvalidDecision",
        "register_rules",
        "Coordinator",
        "TransportRequest",
        "Controller",
        "View",
        "Dispatch",
        "Rest",
        "Charging",
        "Decision",
        "Assign",
        "Revoke",
        "ReplacePallet",
        "Send",
        "Charge",
        "Stay",
        "Wait",
        "NearestIdle",
        "RoundRobin",
        "NearestParking",
        "StayInPlace",
        "ThresholdThenFull",
        "EnergyAware",
        # collectors and builders
        "FleetTimeSeries",
        "FleetKPIs",
        "TrafficKPIs",
        "build_simple_system",
        "SimpleSystem",
    }
)
"""The names ``simulatte.intralogistics`` exports in 0.19.0."""


def test_the_exports_of_0_19_0() -> None:
    import simulatte.intralogistics as intralogistics

    assert len(intralogistics.__all__) == len(EXPORTS)
    assert set(intralogistics.__all__) == EXPORTS
    assert set(intralogistics._MODULES) == EXPORTS


PLANT_CONFIGURATION = {
    "PlantConfig",
    "DemandConfig",
    "ProductionConfig",
    "DockConfig",
    "WarehouseConfig",
    "NetworkConfig",
    "FleetsConfig",
    "VehicleConfig",
    "EnergyConfig",
    "RunConfig",
    "Dist",
    "SkuRecord",
    "CustomComposer",
    "Profiles",
    "ProfileSpec",
    "CalibrationRecord",
    "ConstructionRecord",
}
"""The parts of a plant configuration (companion section 2): what the example and the guide build it from."""


def test_the_plant_package_exports_its_configuration_and_its_entry_points() -> None:
    """``simulatte.intralogistics.plant`` exports the configuration tree, ``size``, ``validate`` and
    ``plant_environment`` that the guide and the example use, next to the builder, the slots, the demand and the KPIs;
    every name in ``__all__`` resolves, and none is listed twice."""
    import simulatte.intralogistics.plant as plant

    assert len(plant.__all__) == len(set(plant.__all__))
    for name in plant.__all__:
        assert hasattr(plant, name), name
    expected = PLANT_CONFIGURATION | {
        "size",
        "validate",
        "plant_environment",
        "build_plant",
        "preflight",
        "Plant",
        "PlantController",
        "PlantView",
        "PlantKPIs",
        "PlantCollectors",
        "DemandTrace",
        "Order",
        "DemandError",
        "AssignArea",
        "PlantTrigger",
    }
    assert expected <= set(plant.__all__)
    assert plant.PlantConfig.__module__ == "simulatte.intralogistics.plant.config"


def test_importing_simulatte_does_not_load_the_plant_package() -> None:
    """Neither ``import simulatte`` nor ``import simulatte.intralogistics`` imports the plant package."""
    code = "import sys, simulatte, simulatte.intralogistics; print('simulatte.intralogistics.plant' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"
