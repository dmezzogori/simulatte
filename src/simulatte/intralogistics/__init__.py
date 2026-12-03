"""Warehouse-to-warehouse material transport by AGV fleets.

The names of ``__all__`` are imported from their modules on first use, so that importing one module of the package,
such as ``graph`` for the network of a layout, does not import the fleet, traffic and AGV modules (spec §9 of
``specs/2026-11-23-layout-only-models-design.md``).
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from simulatte.intralogistics.agv import AGV, BUSY_STATES, AGVState, AGVType, LiftSpeeds
    from simulatte.intralogistics.battery import Battery
    from simulatte.intralogistics.buffer import Buffer
    from simulatte.intralogistics.builders import SimpleSystem, build_simple_system
    from simulatte.intralogistics.charging import ChargingStation, StationUse
    from simulatte.intralogistics.control import (
        Assign,
        Charge,
        Charging,
        Controller,
        Decision,
        Dispatch,
        InvalidDecision,
        ReplacePallet,
        Rest,
        Revoke,
        Send,
        Stay,
        Trigger,
        Wait,
        register_rules,
    )
    from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
    from simulatte.intralogistics.fleet import Fleet, FleetCoordinator, MissionRules, SendPurpose
    from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
    from simulatte.intralogistics.kinematics import Kinematics
    from simulatte.intralogistics.metrics import FleetKPIs, FleetTimeSeries, OrderEMACollector, TrafficKPIs
    from simulatte.intralogistics.mission import Mission, MissionExecutor, MissionState
    from simulatte.intralogistics.network import Claim, ClaimItem, Corridor, Segment, Zone
    from simulatte.intralogistics.order import OrderStatus, TransferOrder
    from simulatte.intralogistics.pallet import (
        Holder,
        Operation,
        Pallet,
        Phase,
        Position,
        PositionState,
        Service,
        create_pallet,
        live_pallets,
        remove_pallet,
    )
    from simulatte.intralogistics.parking import ParkingArea
    from simulatte.intralogistics.policies import (
        DispatchContext,
        DispatchStrategy,
        EnergyAware,
        LoadRecoveryStrategy,
        NearestIdle,
        NearestIdleStrategy,
        NearestParking,
        NearestParkingPolicy,
        ReorderPointPolicy,
        ReplenishmentPolicy,
        RepositioningContext,
        RepositioningPolicy,
        ResumeDelivery,
        ReturnToOrigin,
        RoundRobin,
        RoundRobinStrategy,
        StayInPlace,
        ThresholdThenFull,
    )
    from simulatte.intralogistics.reservation import ReservationController
    from simulatte.intralogistics.routing import (
        CongestionAwareRouter,
        FastestRouter,
        Route,
        Router,
        RouteRequest,
        ShortestDistanceRouter,
    )
    from simulatte.intralogistics.sku import SKU
    from simulatte.intralogistics.speed import SpeedProfile, TrapezoidalProfile
    from simulatte.intralogistics.traffic import (
        Blocker,
        ClaimRequest,
        Disposition,
        FreeFlowController,
        GaveUp,
        GiveUp,
        Granted,
        KeepWaiting,
        Reroute,
        Rerouted,
        StayIdle,
        StepAside,
        SteppedAside,
        TrafficController,
        TrafficPolicy,
        TrafficView,
        TrafficWait,
        WaitHooks,
    )
    from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
    from simulatte.intralogistics.view import View
    from simulatte.intralogistics.warehouse import Warehouse

_MODULES = {
    "AGV": "agv",
    "AGVState": "agv",
    "AGVType": "agv",
    "BUSY_STATES": "agv",
    "LiftSpeeds": "agv",
    "Battery": "battery",
    "Buffer": "buffer",
    "build_simple_system": "builders",
    "SimpleSystem": "builders",
    "ChargingStation": "charging",
    "StationUse": "charging",
    "Assign": "control",
    "Charge": "control",
    "Charging": "control",
    "Controller": "control",
    "Decision": "control",
    "Dispatch": "control",
    "InvalidDecision": "control",
    "ReplacePallet": "control",
    "Rest": "control",
    "Revoke": "control",
    "Send": "control",
    "Stay": "control",
    "Trigger": "control",
    "Wait": "control",
    "register_rules": "control",
    "Coordinator": "coordinator",
    "TransportRequest": "coordinator",
    "Fleet": "fleet",
    "FleetCoordinator": "fleet",
    "MissionRules": "fleet",
    "SendPurpose": "fleet",
    "Arc": "graph",
    "LayoutGraph": "graph",
    "Node": "graph",
    "Kinematics": "kinematics",
    "FleetKPIs": "metrics",
    "FleetTimeSeries": "metrics",
    "OrderEMACollector": "metrics",
    "TrafficKPIs": "metrics",
    "Mission": "mission",
    "MissionExecutor": "mission",
    "MissionState": "mission",
    "Claim": "network",
    "ClaimItem": "network",
    "Corridor": "network",
    "Segment": "network",
    "Zone": "network",
    "OrderStatus": "order",
    "TransferOrder": "order",
    "Holder": "pallet",
    "Operation": "pallet",
    "Pallet": "pallet",
    "Phase": "pallet",
    "Position": "pallet",
    "PositionState": "pallet",
    "Service": "pallet",
    "create_pallet": "pallet",
    "live_pallets": "pallet",
    "remove_pallet": "pallet",
    "ParkingArea": "parking",
    "DispatchContext": "policies",
    "DispatchStrategy": "policies",
    "LoadRecoveryStrategy": "policies",
    "NearestIdleStrategy": "policies",
    "NearestParkingPolicy": "policies",
    "ReorderPointPolicy": "policies",
    "ReplenishmentPolicy": "policies",
    "RepositioningContext": "policies",
    "RepositioningPolicy": "policies",
    "ResumeDelivery": "policies",
    "ReturnToOrigin": "policies",
    "RoundRobinStrategy": "policies",
    "StayInPlace": "policies",
    "NearestIdle": "policies",
    "RoundRobin": "policies",
    "NearestParking": "policies",
    "ThresholdThenFull": "policies",
    "EnergyAware": "policies",
    "ReservationController": "reservation",
    "CongestionAwareRouter": "routing",
    "FastestRouter": "routing",
    "Route": "routing",
    "Router": "routing",
    "RouteRequest": "routing",
    "ShortestDistanceRouter": "routing",
    "SKU": "sku",
    "SpeedProfile": "speed",
    "TrapezoidalProfile": "speed",
    "Blocker": "traffic",
    "ClaimRequest": "traffic",
    "Disposition": "traffic",
    "FreeFlowController": "traffic",
    "GaveUp": "traffic",
    "GiveUp": "traffic",
    "Granted": "traffic",
    "KeepWaiting": "traffic",
    "Reroute": "traffic",
    "Rerouted": "traffic",
    "StayIdle": "traffic",
    "StepAside": "traffic",
    "SteppedAside": "traffic",
    "TrafficController": "traffic",
    "TrafficPolicy": "traffic",
    "TrafficView": "traffic",
    "TrafficWait": "traffic",
    "WaitHooks": "traffic",
    "StandardTrafficPolicy": "traffic_policy",
    "WaitOnly": "traffic_policy",
    "View": "view",
    "Warehouse": "warehouse",
}
"""The module of each exported name."""

__all__ = [
    # graph
    "Node",
    "Arc",
    "LayoutGraph",
    # routing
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
    # controller protocol values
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
    # sku
    "SKU",
    # agv
    "AGV",
    "AGVType",
    "AGVState",
    "BUSY_STATES",
    "LiftSpeeds",
    # speed
    "SpeedProfile",
    "TrapezoidalProfile",
    "Kinematics",
    # battery
    "Battery",
    # warehouse
    "Warehouse",
    # pallets and holders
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
    # charging
    "ChargingStation",
    "StationUse",
    # parking
    "ParkingArea",
    # order
    "OrderStatus",
    "TransferOrder",
    # policies
    "DispatchContext",
    "DispatchStrategy",
    "NearestIdleStrategy",
    "RoundRobinStrategy",
    "ReplenishmentPolicy",
    "ReorderPointPolicy",
    "RepositioningPolicy",
    "RepositioningContext",
    "StayInPlace",
    "NearestParkingPolicy",
    "LoadRecoveryStrategy",
    "ReturnToOrigin",
    "ResumeDelivery",
    # fleet
    "FleetCoordinator",
    "Fleet",
    "MissionRules",
    "SendPurpose",
    "Mission",
    "MissionState",
    "MissionExecutor",
    # control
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
    "ThresholdThenFull",
    "EnergyAware",
    # metrics
    "OrderEMACollector",
    "FleetTimeSeries",
    "FleetKPIs",
    "TrafficKPIs",
    # builders
    "build_simple_system",
    "SimpleSystem",
]


if not TYPE_CHECKING:  # pragma: no branch  (type checkers see the imports above and report unknown names)

    def __getattr__(name: str) -> Any:
        module = _MODULES.get(name)
        if module is None:
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
        value = getattr(import_module(f"{__name__}.{module}"), name)
        globals()[name] = value
        return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
