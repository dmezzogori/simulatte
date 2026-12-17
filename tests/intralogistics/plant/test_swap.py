"""The parking and station swap, a known limit under ``WaitOnly``.

The small reference plant (``sr01_config()``) with two vehicles in fleet B and the battery active, the stock rest slot
``NearestParking`` and charging slot ``ThresholdThenFull`` of the test controller, and no orders. At 1 s B-2 is sent to
charge at the station ``SB``; it ends the charge at 115.1 s and ``NearestParking`` sends it from ``SB`` to the parking
area ``PB`` (towards ``B:charge``, ``B:base+``, ``B:0``, ``B:base-``, ``B:park``). At that instant, or a little later,
B-1 is sent from ``PB`` to ``SB`` (``B:park``, ``B:base-``, ``B:0``, ``B:base+``, ``B:charge``). Both go through ``B:0``
and the two branches of interface B's backbone, each a dead end of one place that the vehicle claims whole: B-1 on
``B:base-`` asks for the stub of B-2 and B-2 on ``B:base+`` for the stub of B-1, and neither moves. The second place of
``B:0`` is never used. Every plant has this geometry (one parking area and one station per interface, each on a branch
of the interface's backbone), so every plant with an active battery and two vehicles in a fleet has the swap, at a low
rate per charge: about 1 run in 30 of the load plant (``sr04_config()``) with a battery of 0.1 kWh over two days
(``benchmarks/plant_deadlock_survey.py --family sr04-battery``). A plant with one vehicle a fleet cannot show it. The
generic layer lets a vehicle claim a dead-end branch whole, so the swap is a known limit, resolved under
``StandardTrafficPolicy``.

The vehicles are points. The requested resources are pinned with the segments between the nodes.
"""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass, field
from typing import Any

import pytest

from simulatte.failures import RunFailure
from simulatte.intralogistics.events import ChargingEnded, ChargingStarted, TrafficDeadlock
from simulatte.intralogistics.plant import build_plant, plant_environment
from simulatte.intralogistics.traffic_policy import StandardTrafficPolicy, WaitOnly
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import POINT_VEHICLES, approx, fixed_demand, sr01_config

CHARGE_ENDED = 115.1
"""When B-2 ends the charge it began at 1 s: the battery is 1 kWh, charged from 0.5 at 0.001 kWh/s to 0.6."""
DEADLOCK = 123.1
HORIZON = 1200.0
"""``run.observation_duration`` of the case; a run that does not fail ends there."""


@dataclass
class Swap:
    """What one run of the case gives."""

    failure: RunFailure | None = None
    end: float = 0.0
    parked: dict[str, str] = field(default_factory=dict)
    """Each vehicle's node at the end of the run."""
    charges_started: list[str] = field(default_factory=list)
    """The vehicles that began a charge, in order."""
    deadlocks: list[tuple[float, tuple[str, ...], str | None, str]] = field(default_factory=list)
    """Each ``traffic.deadlock`` the controller detected: instant, the vehicles, the victim and its reaction."""


def swap(traffic: Any, delay: float) -> Swap:
    """B-2 charges from 1 s; at its charge's end B-1 is sent to the same station `delay` seconds later. B-2's trip
    from the station to the parking area is not scripted: the stock rest slot ``NearestParking`` decides it when the
    charge ends, and the resources B-2 is seen to ask for (``B:park``, ``PB``) show it."""
    config = sr01_config().with_overrides(
        {
            **POINT_VEHICLES,
            "fleets.N_B": 2,
            "network.parking_capacity.B": 2,
            "energy.battery": "active",
            "energy.E_max": 1,
            "energy.consumption_by_meter": 0.0001,
            "energy.charging_rate": 0.001,
            "energy.initial_charge": 0.5,
            "run.observation_duration": HORIZON,
        }
    )
    env = plant_environment(config)
    controller = test_controller(config, traffic=traffic)
    plant = build_plant(env, config, controller=controller, demand=fixed_demand([]))
    fleet = plant.fleets["B"]
    first, second = fleet.vehicles
    station = plant.stations["B"]
    result = Swap()

    def send_second() -> Generator[Any, Any, None]:
        if delay:
            yield env.timeout(delay)
        fleet.charge(first, station, 0.6)

    def on_event(event: Any) -> None:
        if isinstance(event, ChargingEnded) and event.agv == second.id:
            env.process(send_second())
        elif isinstance(event, ChargingStarted):
            result.charges_started.append(event.agv)
        elif isinstance(event, TrafficDeadlock):
            result.deadlocks.append((event.t, event.agvs, event.victim, event.action))

    env.bus.subscribe(on_event, (ChargingEnded, ChargingStarted, TrafficDeadlock))

    def start() -> Generator[Any, Any, None]:
        yield env.timeout(1.0)
        fleet.charge(second, station, 0.6)

    env.process(start())
    try:
        plant.run()
    except RunFailure as failure:
        result.failure = failure
    result.end = env.now
    result.parked = {agv.id: agv.current_node.id for agv in fleet.vehicles}
    return result


@pytest.mark.parametrize("delay", [0.0, 1.0, 2.0])
def test_the_swap_deadlocks_under_wait_only(delay: float) -> None:
    """B-1 is sent 0, 1 or 2 s after B-2 leaves the station: ``RunFailure`` ``deadlock`` at 123.1 s, both times. B-1,
    on ``B:base-``, asks in one claim for ``B:0``, ``B:base+``, ``B:charge`` and ``SB`` (with the segments between
    them); B-2, on ``B:base+``, for ``B:0``, ``B:base-``, ``B:park`` and ``PB``. Each holds the node the other asks
    for, and the run ends at the failure instant."""
    result = swap(WaitOnly(), delay)
    failure = result.failure
    assert failure is not None
    assert failure.kind == "deadlock"
    diagnosis = failure.diagnosis
    assert diagnosis.time == approx(DEADLOCK)
    assert result.end == approx(DEADLOCK)
    assert diagnosis.vehicles == ("B-1", "B-2")
    assert dict(diagnosis.held) == {"B-1": ("B:base-",), "B-2": ("B:base+",)}
    requested = dict(diagnosis.requested)
    assert requested["B-1"] == (
        "B:0~B:base-",
        "B:0",
        "B:0~B:base+",
        "B:base+",
        "B:base+~B:charge",
        "B:charge",
        "B:charge~SB",
        "SB",
    )
    assert requested["B-2"] == (
        "B:0~B:base+",
        "B:0",
        "B:0~B:base-",
        "B:base-",
        "B:base-~B:park",
        "B:park",
        "B:park~PB",
        "PB",
    )
    assert result.parked == {"B-1": "B:base-", "B-2": "B:base+"}
    assert result.deadlocks == [(approx(DEADLOCK), ("B-1", "B-2"), None, "unresolved")]
    assert result.charges_started == ["B-2"]


def test_the_swap_does_not_form_three_seconds_apart() -> None:
    """With 3 s between them B-2 has left ``B:base+`` for ``B:0`` before B-1 is sent: B-1 waits at ``B:park`` for
    ``B:park`` and its segment while B-2 goes by, then follows, and both end at the horizon, B-1 having charged at
    ``SB``."""
    result = swap(WaitOnly(), 3.0)
    assert result.failure is None
    assert result.end == approx(HORIZON)
    assert result.charges_started == ["B-2", "B-1"]
    assert result.parked == {"B-1": "PB", "B-2": "PB"}


def test_standard_traffic_policy_resolves_the_swap() -> None:
    """Under ``StandardTrafficPolicy`` the same case, with B-1 sent at once, forms the same cycle at 123.1 s (each
    vehicle waits on its branch for the other's) and the policy's reviews resolve it, B-2 moving on to ``B:0``; the run
    ends at the horizon with both vehicles in the parking area, B-1 having charged."""
    result = swap(StandardTrafficPolicy(), 0.0)
    assert result.deadlocks == [(approx(DEADLOCK), ("B-1", "B-2"), "B-2", "step_aside")]
    assert result.failure is None
    assert result.end == approx(HORIZON)
    assert result.charges_started == ["B-2", "B-1"]
    assert result.parked == {"B-1": "PB", "B-2": "PB"}
