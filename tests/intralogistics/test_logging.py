"""Logs of the fleet layer (spec §7.2): transitions are domain events, not log messages; a clean run logs nothing,
the decision round included, and a warning of the new layer, a wait reported stuck, is muted with its component."""

from __future__ import annotations

from simulatte.environment import Environment
from simulatte.events import DomainEvent
from simulatte.intralogistics.builders import build_simple_system
from simulatte.intralogistics.events import (
    AgvMoveStarted,
    AgvStateChanged,
    DecisionApplied,
    MissionStateChanged,
    PalletMoved,
    RequestOpened,
)

from tests.intralogistics.test_fleet import kind, line, model, reserving


def _run_one_transfer(env: Environment) -> None:
    system = build_simple_system(env, n_agvs=1)
    system.transfer()
    env.run()


def _run_blocked(env: Environment) -> None:
    """An idle vehicle on CHOKE, the only way, blocks a delivery under ``ReservationController``: the wait is reported
    stuck at 32 (``test_coordinator.py::test_blocked_by_an_idle_vehicle_the_mission_waits_and_the_run_ends``)."""
    m = model(
        env,
        line("START", "CHOKE", "END"),
        vehicles={"blocker": "CHOKE", "traveler": "START"},
        agv_type=kind(length=1.0),
        source=("WH-START", "START"),
        sink=("WH-END", "END"),
        traffic=reserving(),
    )
    m.request("WH-START", "WH-END")
    env.run()


def test_intralogistics_transitions_are_events() -> None:
    """Fleet, vehicle, request, mission and pallet transitions are domain events, not debug logs (spec §7.2): even at
    DEBUG, a run without errors records no log message, none from the decision round."""
    env = Environment(log_level="DEBUG", log_history_size=5000)
    seen: list[DomainEvent] = []
    env.bus.subscribe(
        seen.append,
        (RequestOpened, DecisionApplied, MissionStateChanged, AgvStateChanged, AgvMoveStarted, PalletMoved),
    )
    _run_one_transfer(env)

    assert {event.type_name for event in seen} == {
        "request.opened",
        "decision.applied",
        "mission.state_changed",
        "agv.state_changed",
        "agv.move_started",
        "pallet.moved",
    }
    assert [e.state for e in seen if isinstance(e, MissionStateChanged)][-1] == "concluded"
    for component in (
        "Coordinator",
        "Fleet",
        "MissionExecutor",
        "AGV",
        "Buffer",
        "FreeFlowController",
        "ReservationController",
        "ChargingStation",
        "ParkingArea",
    ):
        assert env.log_history.query(component=component) == [], component
    assert env.log_history.query() == []


def test_disable_component_suppresses_its_logs() -> None:
    """``env.log_history.disable_component("ReservationController")`` suppresses the warning of a wait reported
    stuck, which is recorded otherwise."""
    muted = Environment(log_history_size=5000)
    muted.log_history.disable_component("ReservationController")
    _run_blocked(muted)
    assert muted.log_history.query(component="ReservationController") == []

    env = Environment(log_history_size=5000)
    _run_blocked(env)
    events = env.log_history.query(component="ReservationController")
    assert [event.level for event in events] == ["WARNING"]
    assert events[0].message == "wait of traveler is stuck: blockers blocker (IDLE)"
