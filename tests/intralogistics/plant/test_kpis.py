"""The plant's KPIs over the observation window: what is clipped to the window and how, the denominators of the means
and shares, the window of a run that fails, and the measures that show a standstill.

The values of the small reference plant's run are computed here from the run's events, independently of the collector:
from the event payloads and the holders' id prefixes, never from the collector's tables.
"""

from __future__ import annotations

import functools
import math
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
import simpy

from simulatte._wire import FrozenMap
from simulatte.events import DomainEvent
from simulatte.failures import Diagnosis, RunFailure, fail
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.control import Charge, Trigger
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvMoveStarted,
    AgvStateChanged,
    ChargingEnded,
    ChargingStarted,
    MissionConcluded,
    MissionConfirmed,
    MissionRevoked,
    MissionStarted,
    MissionStateChanged,
    PalletCreated,
    PalletMoved,
    PalletRemoved,
    PositionReleased,
    PositionReserved,
    ServicePhase,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
    TruckDeparted,
)
from simulatte.intralogistics.metrics import FleetKPIs, TrafficKPIs
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.plant import (
    AreaFreed,
    DemandTrace,
    OrderAssigned,
    OrderCompleted,
    OrderIssued,
    Plant,
    PlantCollectors,
    PlantKPIs,
    PlantView,
    ProductionFinished,
    ProductionStarted,
    TruckAdmitted,
    TruckYardArrived,
    build_plant,
    plant_environment,
)
from simulatte.intralogistics.plant.config import PlantConfig
from simulatte.intralogistics.policies import StayInPlace
from simulatte.intralogistics.traffic import GiveUp, KeepWaiting, StayIdle
from tests.intralogistics.plant.policies import test_controller
from tests.intralogistics.plant.support import (
    SR01_ROWS,
    IdleSlot,
    PlantInvariants,
    approx,
    checked_run,
    fixed_demand,
    idle_controller,
    orders_of,
    plant_with,
    recorded,
    sr01_config,
    sr02_config,
    timed_order,
)

STEPS = 100_000
SEED = 9950460
"""The first seed of this module's runs (9950460 to 9950467)."""

TRAVEL_OR_SERVICE = frozenset({"UNLOADED_TRAVEL", "LOADED_TRAVEL", "SERVICE"})


def plant_kpis(plant: Plant) -> dict[str, float]:
    """The plant's scalars, without their ``coordinator/`` prefix."""
    kpis = plant.env.fingerprint().kpis
    return {key.removeprefix("coordinator/"): value for key, value in kpis.items() if key.startswith("coordinator/")}


def integral(changes: list[tuple[float, float]], start: float, end: float) -> float:
    """The integral over ``[start, end)`` of a signal that is 0 before its first change and takes `value` at each
    ``(t, value)`` of `changes`, in time order."""
    value, last, parts = 0.0, start, []
    for t, new in changes:
        clamped = min(max(t, start), end)
        parts.append(value * (clamped - last))
        last, value = clamped, new
    parts.append(value * (end - last))
    return math.fsum(parts)


def peak(changes: list[tuple[float, float]], start: float, end: float) -> float:
    """The largest value held on a non-empty part of ``[start, end)`` by the signal of :func:`integral`."""
    last = dict(changes)  # the value after the last change at each instant
    at_start = max((t for t in last if t <= start), default=None)
    held = [0.0 if at_start is None else last[at_start]]
    return max(held + [value for t, value in last.items() if start < t < end])


def overlap(a: float, b: float, start: float, end: float) -> float:
    """The part of ``[a, b)`` in ``[start, end)``: a duration is clipped to the window."""
    return max(0.0, min(b, end) - max(a, start))


# --- A scripted window -----------------------------------------------------------------------------------------------


def empty_plant(config: PlantConfig) -> Plant:
    """The plant of `config` with slots that decide nothing and an empty demand trace: nothing happens but what a test
    script emits."""
    env = plant_environment(config)
    skus = tuple(record.id for record in config.with_defaults().demand.skus or ())
    return build_plant(env, config, controller=idle_controller(), demand=DemandTrace(skus=skus, orders=()))


def emitting(env: Any, script: list[tuple[float, DomainEvent]]) -> Iterator[simpy.Event]:
    """A process that emits each event of `script` at its instant, in time order (the order of the list within an
    instant)."""
    for t, event in sorted(script, key=lambda pair: pair[0]):
        if t > env.now:
            yield env.timeout(t - env.now)
        env.emit(event)


def test_durations_are_clipped_and_each_mean_has_its_own_denominator() -> None:
    """Warm-up 10 and observation 10, so W = [10, 20). A script emits the plant's order,
    truck and area events (the collector reads each event alone): dock stays [5, 15) (order Z, whose truck has no yard
    event) and [15, 25) (order X) give clipped occupations 5 and 5, ``dock_utilization`` 1.0 with one dock, one
    complete stay of 10 and one open stay clipped to 5, apart; order X, deadline 12, incomplete, has the minimum delay
    8; order Y, deadline 14, completed at 17, the lateness 3 over one completed order, while ``incomplete_share`` is
    1/2 over the two orders of ``O_W``. Z (deadline 9) is outside ``O_W``; U (deadline 5) and X are the backlog past
    its deadline, W (deadline 40) the backlog not past it, its truck in the yard at the end (clipped 2) with that of an
    order 7, there since 8, before ``t_0`` (clipped 10, not 12). X's yard wait of 4 ended in the window, Z's
    admission without a yard arrival counts no wait. One pallet goes into Z's truck at 12; a dock stay from 2 to 4,
    before the window, counts nowhere; a departure of a truck the plant did not admit and an event of a vehicle outside
    the plant are ignored. Area ``area-0.0`` is assigned from 12 to 16 and empty."""
    config = sr01_config().with_overrides({"run.warm_up": 10, "run.observation_duration": 10})
    plant = empty_plant(config)
    env = plant.env
    collectors = plant.attach_kpis()
    assert isinstance(collectors, PlantCollectors) and isinstance(collectors.plant, PlantKPIs)

    def issued(n: int, deadline: float) -> OrderIssued:
        return OrderIssued(
            order=f"order-{n}", sequence=n, issue=1.0, composition=(("S1", 1),), appointment=0.0, deadline=deadline
        )

    script: list[tuple[float, DomainEvent]] = [
        (2.0, TruckAdmitted(order="order-6", dock="dock-D0", truck="truck-order-6")),
        (4.0, TruckDeparted(truck="truck-order-6", dock="dock-D0", pallets=())),  # before the window
        (1.0, issued(1, 12.0)),  # X
        (1.0, issued(2, 14.0)),  # Y
        (1.0, issued(3, 9.0)),  # Z
        (1.0, issued(4, 5.0)),  # U
        (1.0, issued(5, 40.0)),  # W
        (5.0, TruckAdmitted(order="order-3", dock="dock-D0", truck="truck-order-3")),
        (11.0, TruckYardArrived(order="order-1", dock="dock-D0")),
        (12.0, PalletMoved(pallet="pallet-0", source="C-1", target="truck-order-3/0")),
        (12.0, OrderAssigned(order="order-5", area="area-0.0", dock="dock-D0", sequence=1)),
        (12.5, MissionConfirmed(mission="m", agv="outside-1", pallet="p", origin="o/0", destination="d/0", after=None)),
        (15.0, TruckDeparted(truck="truck-order-3", dock="dock-D0", pallets=("pallet-0",))),
        (15.0, OrderCompleted(order="order-3", loading_end=15.0, truck="truck-order-3")),
        (15.0, TruckAdmitted(order="order-1", dock="dock-D0", truck="truck-order-1")),
        (16.0, AreaFreed(area="area-0.0", order="order-5")),
        (16.0, TruckDeparted(truck="truck-elsewhere", dock="dock-D0", pallets=())),
        (17.0, OrderCompleted(order="order-2", loading_end=17.0, truck="truck-order-2")),
        (18.0, TruckYardArrived(order="order-5", dock=None)),
    ]
    script.append((8.0, TruckYardArrived(order="order-7", dock=None)))  # in the yard from before t_0 to the end

    env.process(emitting(env, script))
    checked_run(plant, steps=STEPS)()
    kpis = plant_kpis(plant)
    assert env.now == 20.0
    expected = {
        "planned_duration": 10.0,
        "observed_duration": 10.0,
        "orders_due": 2.0,
        "orders_due_completed": 1.0,
        "orders_incomplete": 1.0,
        "orders_completed": 2.0,  # Y at 17 and Z at 15 (Z's deadline of 9 is outside O_W)
        "incomplete_share": 0.5,
        "lateness_mean": 3.0,
        "lateness_max": 3.0,
        "late_share": 1.0,
        "overdue_count": 1.0,
        "overdue_delay_mean": 8.0,
        "overdue_delay_max": 8.0,
        "backlog_past_deadline": 2.0,
        "backlog_not_past_deadline": 1.0,
        "yard_wait_count": 1.0,
        "yard_wait_mean": 4.0,
        "yard_wait_open_count": 2.0,
        "yard_wait_open_mean": 6.0,
        "dock_stay_count": 1.0,
        "dock_stay_mean": 10.0,
        "dock_stay_open_count": 1.0,
        "dock_stay_open_mean": 5.0,
        "truck_throughput": 0.1,
        "pallet_throughput": 0.1,
        "dock_utilization": 1.0,
        "area-0.0:assigned_share": 0.4,
        "area-0.0:assigned_empty_share": 0.4,
        "area-0.0:pallets_mean": 0.0,
        "area-0.1:assigned_share": 0.0,
        "staging_assigned_share": 0.2,
        "staging_assigned_empty_share": 0.2,
        "staging_pallets_mean": 0.0,
        "rack_occupancy_mean": 0.0,
        "rack_occupancy_max": 0.0,
        "rack_free_mean": 24.0,
        "a_missions": 0.0,
        "a_open_missions": 0.0,
        "operational_occupancy": 0.0,
    }
    assert {name: kpis[name] for name in expected} == {name: approx(value) for name, value in expected.items()}
    # no mission concluded: the means are absent and the counts present
    assert not any(name.endswith("_mean") and name[:2] in ("a_", "b_", "c_") for name in kpis)


def test_the_window_boundaries() -> None:
    """The window is closed at its start and open at its end: W = [10, 20). Events at ``t_0`` are inside: order F, due
    at 10, completes at 10 (lateness 0), a truck leaves at 10 (its stay of 7 counted) and another enters at 10 (its yard
    wait of 4 counted). Order D, due at ``t_0``, is in ``O_W`` and overdue by 10. An event at ``t_1`` is not processed:
    D's completion scheduled at 20 does not happen, and order E, due at 20, is outside ``O_W`` and not past its
    deadline."""
    config = sr01_config().with_overrides({"run.warm_up": 10, "run.observation_duration": 10, "run.seed": SEED + 5})
    plant = empty_plant(config)
    env = plant.env
    plant.attach_kpis()

    def issued(n: int, deadline: float) -> OrderIssued:
        return OrderIssued(
            order=f"order-{n}", sequence=n, issue=1.0, composition=(("S1", 1),), appointment=0.0, deadline=deadline
        )

    script: list[tuple[float, DomainEvent]] = [
        (1.0, issued(1, 10.0)),  # D
        (1.0, issued(2, 10.0)),  # F
        (1.0, issued(3, 20.0)),  # E
        (3.0, TruckAdmitted(order="order-4", dock="dock-D0", truck="truck-order-4")),
        (6.0, TruckYardArrived(order="order-5", dock="dock-D0")),
        (10.0, OrderCompleted(order="order-2", loading_end=10.0, truck="truck-order-2")),
        (10.0, TruckDeparted(truck="truck-order-4", dock="dock-D0", pallets=())),
        (10.0, TruckAdmitted(order="order-5", dock="dock-D0", truck="truck-order-5")),
        (20.0, OrderCompleted(order="order-1", loading_end=20.0, truck="truck-order-1")),
    ]
    env.process(emitting(env, script))
    checked_run(plant, steps=STEPS)()
    kpis = plant_kpis(plant)
    expected = {
        "orders_due": 2.0,
        "orders_due_completed": 1.0,
        "orders_completed": 1.0,  # F at 10; D's completion at 20 is not processed
        "incomplete_share": 0.5,
        "lateness_mean": 0.0,
        "late_share": 0.0,
        "overdue_count": 1.0,
        "overdue_delay_mean": 10.0,
        "backlog_past_deadline": 1.0,
        "backlog_not_past_deadline": 1.0,
        "yard_wait_count": 1.0,
        "yard_wait_mean": 4.0,
        "dock_stay_count": 1.0,
        "dock_stay_mean": 7.0,
        "dock_stay_open_count": 1.0,
        "dock_stay_open_mean": 10.0,
        "truck_throughput": 0.1,
        "dock_utilization": 1.0,
    }
    assert {name: kpis[name] for name in expected} == {name: approx(value) for name, value in expected.items()}


def test_a_failure_inside_the_window_closes_it_at_the_failure() -> None:
    """``sr02_config()`` with ``E_max`` 0.005 and a warm-up of 5 fails ``battery_depleted`` at 13, inside
    the window, which becomes [5, 13] with the effective duration 8. ``observed_duration`` is 8.0 and
    ``planned_duration`` stays 3600. Orders issued by a script are due at 10, 13 (at ``t_stop``) and 20 (between
    ``t_stop`` and ``t_1``): ``O_W`` holds the first two, the third is censored at ``t_stop``; the order due at 10 is
    overdue by 3, the one due at 13 is not past its deadline. Each fleet's ``time_*`` shares are its vehicle's times in
    [5, 13] over 8 s, from the events, and sum to 1.0. Three orders the script does not issue complete at 4, 9 and 13:
    ``orders_completed`` counts the last two (a completion before ``t_0`` is outside, one at ``t_stop``
    is inside the closed window)."""
    config = sr02_config().with_overrides({"energy.E_max": 0.005, "run.warm_up": 5, "run.seed": SEED + 6})
    env = plant_environment(config)
    plant = build_plant(
        env, config, controller=test_controller(config), demand=DemandTrace(skus=("S1", "S2"), orders=())
    )
    plant.attach_kpis()
    events: list[DomainEvent] = []
    env.bus.subscribe(events.append, "*")
    script: list[tuple[float, DomainEvent]] = [
        (
            1.0,
            OrderIssued(
                order=f"order-{n}", sequence=n, issue=1.0, composition=(("S1", 1),), appointment=0.0, deadline=deadline
            ),
        )
        for n, deadline in ((1, 10.0), (2, 13.0), (3, 20.0))
    ]
    # orders completed at 4 (before t_0, not counted), at 9 and at t_stop itself (the closed window)
    script += [
        (t, OrderCompleted(order=f"order-{n}", loading_end=t, truck=f"truck-order-{n}"))
        for n, t in ((8, 4.0), (9, 9.0), (10, 13.0))
    ]
    env.process(emitting(env, script))
    with pytest.raises(RunFailure) as failed:
        checked_run(plant, steps=STEPS)()
    assert failed.value.kind == "battery_depleted" and env.now == 13.0
    kpis = plant_kpis(plant)
    expected = {
        "planned_duration": 3600.0,
        "observed_duration": 8.0,
        "orders_due": 2.0,
        "orders_due_completed": 0.0,
        "orders_incomplete": 2.0,
        "orders_completed": 2.0,
        "incomplete_share": 1.0,
        "overdue_count": 1.0,
        "overdue_delay_mean": 3.0,
        "overdue_delay_max": 3.0,
        "backlog_past_deadline": 1.0,
        "backlog_not_past_deadline": 2.0,
        "operational_occupancy": 0.0,
        "rack_free_mean": 24.0,
        "traffic_wait_open_max": 0.0,  # no wait open at the failure
        "time_since_last_mission": 8.0,  # no mission concluded, so from t_0 to t_stop
    }
    assert {name: kpis[name] for name in expected} == {name: approx(value) for name, value in expected.items()}
    assert "lateness_mean" not in kpis
    fleets = env.fingerprint().kpis
    for key, fleet in plant.fleets.items():
        (agv,) = fleet.vehicles
        times: dict[str, float] = defaultdict(float)
        for a, b, state in states_of(events, agv.id, 13.0):
            times[state] += overlap(a, b, 5.0, 13.0)
        shares = {name.rpartition("/time_")[2].upper(): v for name, v in fleets.items() if f"fleet-{key}/time_" in name}
        assert shares == {state.name: approx(times[state.name] / 8.0) for state in AGVState}
        assert math.fsum(shares.values()) == pytest.approx(1.0, abs=1e-12)


def test_the_oldest_open_wait_and_the_time_since_the_last_mission() -> None:
    """The two measures of a standstill: W = [10, 20). A script emits the traffic waits and missions of the plant's
    vehicles (the collector reads each event alone). A-1 waits from 4, before ``t_0``, to the end: clipped, its age is
    10, not 16. B-1 waits from 12 to 15 and again from 16 to the end (age 4); C-1's wait from 1 to 3 ended before the
    window. So the oldest open wait is 10. A C mission concluded at 8, before ``t_0``, and another at 14: the time since
    the last mission is
    6. In a second run no vehicle of the plant waits at the end (A-1's wait ends at 19; a wait of a vehicle outside the
    plant from 5 is ignored) and the only mission concluded at 8: the oldest open wait is 0 and the time since the last
    mission runs from the window's start, 10. In a third run the script fails the run at 17 (W = [10, 17]) with
    B-1 waiting since 12 and a mission concluded at 14: both are measured at the failure's instant, 5 and 3."""
    config = sr01_config().with_overrides({"run.warm_up": 10, "run.observation_duration": 10})

    def started(agv: str) -> TrafficWaitStarted:
        return TrafficWaitStarted(agv=agv, node="n", resources=(), blockers=(), reason="occupied")

    def ended(agv: str) -> TrafficWaitEnded:
        return TrafficWaitEnded(agv=agv, node="n", reason="granted")

    def mission(name: str, confirmed: float, concluded: float) -> list[tuple[float, DomainEvent]]:
        return [
            (
                confirmed,
                MissionConfirmed(
                    mission=name, agv="C-1", pallet="p", origin="area-0.0/0", destination="d/0", after=None
                ),
            ),
            (confirmed, MissionStarted(mission=name, agv="C-1")),
            (concluded, MissionConcluded(mission=name, agv="C-1")),
        ]

    def run(script: list[tuple[float, DomainEvent]]) -> dict[str, float]:
        plant = empty_plant(config)
        PlantKPIs(plant).attach(plant.env)  # alone: the fleet collectors would ask a concluded mission for its pallet
        plant.env.process(emitting(plant.env, script))
        checked_run(plant, steps=STEPS)()
        assert plant.env.now == 20.0
        return plant_kpis(plant)

    kpis = run(
        [
            (1.0, started("C-1")),
            (3.0, ended("C-1")),
            (4.0, started("A-1")),
            (12.0, started("B-1")),
            (15.0, ended("B-1")),
            (16.0, started("B-1")),
            *mission("m-1", 6.0, 8.0),
            *mission("m-2", 12.0, 14.0),
        ]
    )
    assert (kpis["traffic_wait_open_max"], kpis["time_since_last_mission"]) == (10.0, 6.0)
    kpis = run([(4.0, started("A-1")), (5.0, started("outside-1")), (19.0, ended("A-1")), *mission("m-1", 6.0, 8.0)])
    assert (kpis["traffic_wait_open_max"], kpis["time_since_last_mission"]) == (0.0, 10.0)

    plant = empty_plant(config)
    env = plant.env
    PlantKPIs(plant).attach(env)

    def failing() -> Iterator[simpy.Event]:
        yield from emitting(env, [(12.0, started("B-1")), *mission("m-1", 11.0, 14.0)])
        yield env.timeout(17.0 - env.now)
        fail(env, "stalled", "a scripted failure", Diagnosis(time=float(env.now)))

    env.process(failing())
    with pytest.raises(RunFailure):
        checked_run(plant, steps=STEPS)()
    assert env.now == 17.0
    kpis = plant_kpis(plant)
    measured = ("observed_duration", "traffic_wait_open_max", "time_since_last_mission")
    assert [kpis[name] for name in measured] == [7.0, 5.0, 3.0]


def test_the_lines_wait_for_a_pick_up() -> None:
    """``pickup_wait_share``: W = [10, 20) in the small reference plant with two lines. A script emits the pallets
    created on the lines' stands and the ``pallet.moved`` that takes each onto a vehicle (the collector reads each event
    alone). Line 1's pallet created at 4, before ``t_0``, is picked up at 13: clipped, it waits 3, not 9; its next
    pallet, created at 15, is still on the stand at the end and waits 5. Line 2's pallet from 1 to 3 waited before the
    window; its next from 11 to 12 waits
    1. So the shares are 8 / 10 and 1 / 10, and ``pickup_wait_share`` is their mean. A pallet created in a rack and
    moved onto a vehicle counts nowhere. In a second run the script fails the run at 17 (W = [10, 17]) with
    line 1's second pallet still waiting: it waits 2 up to the failure, so line 1's share is 5 / 7, line 2's 1 / 7."""
    config = sr01_config().with_overrides({"run.warm_up": 10, "run.observation_duration": 10, "production.N_lines": 2})

    def created(pallet: str, line: int) -> PalletCreated:
        return PalletCreated(
            pallet=pallet, sku="S1", holder=f"stand-L{line}", position=f"stand-L{line}/0", tags=FrozenMap({})
        )

    def picked(pallet: str, line: int) -> PalletMoved:
        return PalletMoved(pallet=pallet, source=f"stand-L{line}/0", target="A-1")

    def script() -> list[tuple[float, DomainEvent]]:
        return [
            (1.0, created("pallet-1", 2)),
            (3.0, picked("pallet-1", 2)),
            (4.0, created("pallet-2", 1)),
            (11.0, created("pallet-3", 2)),
            (12.0, picked("pallet-3", 2)),
            (
                12.0,
                PalletCreated(pallet="pallet-9", sku="S1", holder="rack-W0", position="rack-W0/0", tags=FrozenMap({})),
            ),
            (13.0, picked("pallet-2", 1)),
            (14.0, PalletMoved(pallet="pallet-9", source="rack-W0/0", target="A-1")),
            (15.0, created("pallet-4", 1)),
        ]

    plant = empty_plant(config)
    PlantKPIs(plant).attach(plant.env)
    plant.env.process(emitting(plant.env, script()))
    checked_run(plant, steps=STEPS)()
    assert plant.env.now == 20.0
    kpis = plant_kpis(plant)
    shares = ("line-L1:pickup_wait_share", "line-L2:pickup_wait_share", "pickup_wait_share")
    assert [kpis[name] for name in shares] == [approx(0.8), approx(0.1), approx(0.45)]

    plant = empty_plant(config)
    env = plant.env
    PlantKPIs(plant).attach(env)

    def failing() -> Iterator[simpy.Event]:
        yield from emitting(env, script())
        yield env.timeout(17.0 - env.now)
        fail(env, "stalled", "a scripted failure", Diagnosis(time=float(env.now)))

    env.process(failing())
    with pytest.raises(RunFailure):
        checked_run(plant, steps=STEPS)()
    kpis = plant_kpis(plant)
    assert [kpis[name] for name in shares] == [approx(5 / 7), approx(1 / 7), approx(3 / 7)]


# --- Empty windows, and KPIs attached too late -----------------------------------------------------------------------


def test_no_order_due_and_a_failure_before_the_window() -> None:
    """A run with no order in ``O_W`` (the small reference plant from 1500 to 2400: order 1 is due at 2400, at
    ``t_1``, outside the window; orders 2 and 3 later):
    ``orders_due`` 0 and the other order counts 0 though order 1 completed in the window, the lateness, share and
    overdue means absent, the backlog orders 2 and 3, not past their deadlines. A run failing before ``t_0``
    (``sr02_config()`` with ``E_max`` 0.005 and a warm-up of 100: each vehicle empties its battery on the way to its
    station, ``battery_depleted`` at 13): ``observed_duration`` absent, ``planned_duration`` kept, every count 0 and
    nothing else; ``FleetKPIs`` and ``TrafficKPIs`` report nothing over the empty window."""
    plant, _ = sr01_run(attach=True)
    kpis = plant_kpis(plant)
    counts = ("orders_due", "orders_due_completed", "orders_incomplete", "overdue_count", "backlog_past_deadline")
    assert [kpis[name] for name in counts] == [0.0] * 5 and kpis["backlog_not_past_deadline"] == 2.0
    assert plant.orders()[0].loading_end == approx(2052.3)
    assert kpis["orders_completed"] == 1.0  # order 1 completed in the window, whatever its deadline
    absent = ("incomplete_share", "lateness_mean", "lateness_max", "late_share", "overdue_delay_mean")
    assert not set(absent) & set(kpis) and "overdue_delay_max" not in kpis

    config = sr02_config().with_overrides({"energy.E_max": 0.005, "run.warm_up": 100, "run.seed": SEED})
    env = plant_environment(config)
    failing = build_plant(
        env, config, controller=test_controller(config), demand=fixed_demand(orders_of(config, *SR01_ROWS))
    )
    collectors = failing.attach_kpis()
    with pytest.raises(RunFailure) as failed:
        checked_run(failing, steps=STEPS)()
    assert failed.value.kind == "battery_depleted" and env.now == 13.0 < env.warmup
    kpis = plant_kpis(failing)
    assert kpis.pop("planned_duration") == 3600.0
    declared = {kpi.name: kpi for kpi in collectors.plant.kpis}
    assert set(kpis) == {name for name, kpi in declared.items() if kpi.aggregation == "count"}
    assert set(kpis.values()) == {0.0}
    others = [key for key in env.fingerprint().kpis if not key.startswith("coordinator/")]
    assert others == []


def test_kpis_attached_after_activation_are_refused() -> None:
    """``attach_kpis`` after activation raises ``RuntimeError`` naming it and attaches nothing, rather
    than KPIs that miss the start of the window; ``PlantKPIs.attach`` refuses alike. Before activation a second call
    raises (its KPIs are already produced) and attaches nothing more; so does a first call when one fleet's
    ``FleetKPIs`` is already attached, though its clash comes after the plant's and fleet A's collectors."""
    config = sr01_config().replace("run.seed", SEED + 1)
    plant = empty_plant(config)
    env = plant.env
    collectors = plant.attach_kpis()
    assert len(env.collectors) == 1 + 2 * len(plant.fleets)
    assert set(collectors.fleets) == set(collectors.traffic) == {"A", "B", "C"}
    assert all(isinstance(c, FleetKPIs) for c in collectors.fleets.values())
    assert all(isinstance(c, TrafficKPIs) for c in collectors.traffic.values())
    with pytest.raises(ValueError, match="already produce 157 of these KPIs.*nothing was attached"):
        plant.attach_kpis()
    assert len(env.collectors) == 7

    clashing = empty_plant(config.replace("run.seed", SEED + 7))
    own = FleetKPIs(clashing.fleets["B"]).attach(clashing.env)
    with pytest.raises(ValueError, match="fleet-B/"):
        clashing.attach_kpis()
    assert clashing.env.collectors == (own,)

    late = empty_plant(config.replace("run.seed", SEED + 2))
    late.env.activate()
    with pytest.raises(RuntimeError, match="attach_kpis"):
        late.attach_kpis()
    with pytest.raises(RuntimeError, match="PlantKPIs.attach"):
        PlantKPIs(late).attach(late.env)
    assert late.env.collectors == ()


# --- The small reference plant from 1500 to 2400: values from the events ---------------------------------------------


def sr01_window_config() -> PlantConfig:
    """``sr01_config()`` with a warm-up of 1500 and an observation of 900: W = [1500, 2400), in which order 1's truck is
    loaded."""
    return sr01_config().with_overrides({"run.warm_up": 1500, "run.observation_duration": 900})


@functools.cache
def sr01_run(*, attach: bool) -> tuple[Plant, list[DomainEvent]]:
    """The small reference plant with ``test_controller`` (the aisle rule on) and its fixed demand from 1500 to 2400,
    the digest enabled and ``PlantInvariants`` after every event, with or without ``attach_kpis``, and its events; run
    once per process."""
    config = sr01_window_config()
    env = plant_environment(config)
    plant = build_plant(
        env, config, controller=test_controller(config), demand=fixed_demand(orders_of(config, *SR01_ROWS))
    )
    env.enable_digest()
    if attach:
        plant.attach_kpis()
    PlantInvariants(plant)
    events: list[DomainEvent] = []
    env.bus.subscribe(events.append, "*")
    checked_run(plant, steps=STEPS)()
    assert env.failure is None and env.now == 2400.0
    return plant, events


@dataclass
class _Run:
    """A mission as the events tell it."""

    kind: str
    agv: str
    confirmed: float
    starts: list[float] = field(default_factory=list)
    stops: list[float] = field(default_factory=list)  # the give-ups, then the conclusion
    concluded: float | None = None
    loaded: list[float] = field(default_factory=list)
    unloaded: list[float] = field(default_factory=list)
    bed: dict[str, tuple[float, float]] = field(default_factory=dict)  # phase name -> (distance, duration)


def _kind(origin: str) -> str:
    prefix = origin.split("-")[0]
    return {"stand": "a", "rack": "b", "area": "c"}[prefix]


def missions_of(events: list[DomainEvent]) -> dict[str, _Run]:
    """The missions of `events`, with their distances from the moves' recorded ``motion`` and the service phases by
    name: the truck's ``travel_in`` loaded and its ``travel_out`` unloaded, as the dock defines them."""
    runs: dict[str, _Run] = {}
    current: dict[str, str] = {}
    moves: dict[str, AgvMoveStarted] = {}
    for e in events:
        if isinstance(e, MissionConfirmed):
            runs[e.mission] = _Run(_kind(e.origin), e.agv, e.t)
        elif isinstance(e, MissionStarted):
            runs[e.mission].starts.append(e.t)
            current[e.agv] = e.mission
        elif isinstance(e, MissionStateChanged) and e.reason == "gave_up":
            runs[e.mission].stops.append(e.t)
            del current[e.agv]
        elif isinstance(e, MissionConcluded):
            runs[e.mission].stops.append(e.t)
            runs[e.mission].concluded = e.t
            del current[e.agv]
        elif isinstance(e, AgvMoveStarted):
            moves[e.agv] = e
        elif isinstance(e, AgvMoveEnded):
            move = moves.pop(e.agv)
            if e.agv in current and e.node == move.to_node:
                run = runs[current[e.agv]]
                (run.loaded if move.loaded else run.unloaded).append(move.motion["distance"])
        elif isinstance(e, ServicePhase) and e.distance:
            run = runs[e.mission]
            assert e.phase in ("travel_in", "travel_out") and e.phase not in run.bed
            (run.loaded if e.phase == "travel_in" else run.unloaded).append(e.distance)
            run.bed[e.phase] = (e.distance, e.duration)
    return runs


def states_of(events: list[DomainEvent], agv: str, end: float) -> list[tuple[float, float, str]]:
    """The intervals ``(a, b, state)`` of `agv`'s states from 0 to `end`, from ``agv.state_changed``."""
    found, since, state = [], 0.0, "IDLE"
    for e in events:
        if isinstance(e, AgvStateChanged) and e.agv == agv:
            found.append((since, e.t, state))
            since, state = e.t, e.state
    found.append((since, end, state))
    return found


def in_progress(run: _Run, end: float) -> list[tuple[float, float]]:
    """The intervals in which `run` was in progress: from each start to the give-up or conclusion that follows."""
    stops = [*run.stops, end]
    return [(a, stops[i]) for i, a in enumerate(run.starts)]


def expected_values(plant: Plant, events: list[DomainEvent]) -> dict[str, float]:
    """The values of the KPIs checked on the small reference plant, from `events` alone (and the plant's counts of
    slots, docks, areas and vehicles)."""
    start, end = plant.env.warmup, float(plant.env.now)
    length = end - start
    values: dict[str, float] = {}
    rack_changes: list[tuple[float, float]] = []
    reserved_changes: list[tuple[float, float]] = []
    area_changes: dict[str, list[tuple[float, float]]] = defaultdict(list)
    assigned: dict[str, list[tuple[float, float]]] = defaultdict(list)
    empty: dict[str, list[tuple[float, float]]] = defaultdict(list)
    counts: dict[str, float] = defaultdict(float)
    is_assigned: dict[str, float] = defaultdict(float)
    stand_changes: dict[str, list[tuple[float, float]]] = defaultdict(list)

    def changed(holder: str, change: int, t: float) -> None:
        if holder.startswith("rack-"):
            counts["rack"] += change
            rack_changes.append((t, counts["rack"]))
        elif holder.startswith("stand-"):
            counts[holder] += change
            stand_changes[holder].append((t, counts[holder]))
        elif holder.startswith("area-"):
            counts[holder] += change
            area_changes[holder].append((t, counts[holder]))
            empty[holder].append((t, float(is_assigned[holder] == 1.0 and counts[holder] == 0)))

    for e in events:
        if isinstance(e, PalletMoved):
            changed(e.source.rpartition("/")[0], -1, e.t)
            changed(e.target.rpartition("/")[0], 1, e.t)
        elif isinstance(e, (PalletCreated, PalletRemoved)):
            changed(e.holder, 1 if isinstance(e, PalletCreated) else -1, e.t)
        elif isinstance(e, (PositionReserved, PositionReleased)) and not e.exit and e.holder.startswith("rack-"):
            counts["reserved"] += 1 if isinstance(e, PositionReserved) else -1
            reserved_changes.append((e.t, counts["reserved"]))
        elif isinstance(e, (OrderAssigned, AreaFreed)):
            is_assigned[e.area] = float(isinstance(e, OrderAssigned))
            assigned[e.area].append((e.t, is_assigned[e.area]))
            empty[e.area].append((e.t, float(is_assigned[e.area] == 1.0 and counts[e.area] == 0)))
    values["orders_completed"] = float(  # by the loading end, whatever the deadline
        sum(isinstance(e, OrderCompleted) and start <= e.loading_end < end for e in events)
    )
    slots = sum(len(rack.positions) for rack in plant.racks)
    occupancy = integral(rack_changes, start, end) / length
    reserved = integral(reserved_changes, start, end) / length
    values |= {
        "rack_occupancy_mean": occupancy,
        "rack_occupancy_relative": occupancy / slots,
        "rack_reserved_mean": reserved,
        "rack_free_mean": slots - occupancy - reserved,
        "rack_occupancy_max": peak(rack_changes, start, end),
    }
    pallets = []
    for area in plant.areas:
        held = integral(area_changes[area.id], start, end) / length
        pallets.append(held)
        values[f"{area.id}:pallets_mean"] = held
        values[f"{area.id}:assigned_share"] = integral(assigned[area.id], start, end) / length
        values[f"{area.id}:assigned_empty_share"] = integral(empty[area.id], start, end) / length
    values["staging_pallets_mean"] = math.fsum(pallets)
    waits = []  # the time a finished pallet stands on its line's stand
    for line in plant.lines:
        waits.append(integral(stand_changes[line.stand.id], start, end) / length)
        values[f"{line.id}:pickup_wait_share"] = waits[-1]
    values["pickup_wait_share"] = math.fsum(waits) / len(waits)

    runs = missions_of(events)
    for t in ("a", "b", "c"):
        done = [r for r in runs.values() if r.kind == t and r.concluded is not None and r.concluded >= start]
        values[f"{t}_missions"] = float(len(done))
        if done:
            mean = lambda f: math.fsum(f(r) for r in done) / len(done)  # noqa: E731
            values[f"{t}_mission_time_mean"] = mean(lambda r: r.concluded - r.confirmed)
            values[f"{t}_active_time_mean"] = mean(lambda r: r.concluded - r.starts[0])
            values[f"{t}_loaded_distance_mean"] = mean(lambda r: math.fsum(r.loaded))
            values[f"{t}_unloaded_distance_mean"] = mean(lambda r: math.fsum(r.unloaded))
            values[f"{t}_service_time_mean"] = mean(  # the vehicle in SERVICE, less the travel in the truck
                lambda r: math.fsum(
                    [
                        *(
                            overlap(a, b, r.starts[0], r.concluded)
                            for a, b, s in states_of(events, r.agv, end)
                            if s == "SERVICE"
                        ),
                        *(-duration for _, duration in r.bed.values()),
                    ]
                )
            )
        opened = [r for r in runs.values() if r.kind == t and r.starts and r.concluded is None]
        values[f"{t}_open_missions"] = float(len(opened))
        if opened:
            values[f"{t}_open_partial_mean"] = math.fsum(end - max(r.starts[0], start) for r in opened) / len(opened)
    occupied, productive = [], []
    for key, fleet in plant.fleets.items():
        held, worked = [], []
        for agv in fleet.vehicles:
            own = [r for r in runs.values() if r.agv == agv.id and r.starts]
            held += [overlap(r.starts[0], r.concluded or end, start, end) for r in own]
            states = [(a, b) for a, b, s in states_of(events, agv.id, end) if s in TRAVEL_OR_SERVICE]
            for r in own:
                for a, b in in_progress(r, end):
                    worked += [overlap(max(a, sa), min(b, sb), start, end) for sa, sb in states if sa < b and sb > a]
        occupied.append(math.fsum(held))
        productive.append(math.fsum(worked))
        values[f"{key}:operational_occupancy"] = occupied[-1] / (len(fleet.vehicles) * length)
        values[f"{key}:productive_activity"] = productive[-1] / (len(fleet.vehicles) * length)
    vehicles = sum(len(fleet.vehicles) for fleet in plant.fleets.values())
    values["operational_occupancy"] = math.fsum(occupied) / (vehicles * length)
    values["productive_activity"] = math.fsum(productive) / (vehicles * length)
    waiting: dict[str, float] = {}  # the waits open at the end, by vehicle
    for e in events:
        if isinstance(e, TrafficWaitStarted):
            waiting[e.agv] = e.t
        elif isinstance(e, TrafficWaitEnded):
            waiting.pop(e.agv, None)
    values["traffic_wait_open_max"] = max((end - max(t, start) for t in waiting.values()), default=0.0)
    concluded = [r.concluded for r in runs.values() if r.concluded is not None]
    values["time_since_last_mission"] = end - max([start, *concluded])
    return values


def fleets_time_service_includes_the_bed(plant: Plant, events: list[DomainEvent]) -> bool:
    """Whether the ``FleetKPIs`` of fleet C counts the truck's bed in ``time_service``: the vehicle stays in ``SERVICE``
    through a service's phases, so the generic collector counts the bed travel that ``PlantKPIs`` leaves out of its
    service times."""
    start, end = plant.env.warmup, float(plant.env.now)
    service = math.fsum(overlap(a, b, start, end) for a, b, s in states_of(events, "C-1", end) if s == "SERVICE")
    bed = math.fsum(e.duration for e in events if isinstance(e, ServicePhase) and e.distance)
    share = plant.env.fingerprint().kpis["fleet-C/time_service"]
    return share == approx(service / (end - start)) and service > bed > 0


def test_sr01_kpis_equal_the_values_of_the_events() -> None:
    """The small reference plant with ``test_controller`` from 1500 to 2400. Every rack and staging KPI, every
    mission count and mean and the occupancies equal the values computed here from the run's events (the distances
    from the moves' recorded motion and the service phases, not from the network). Six A, ten B and six C missions
    concluded in the window, none open at its end; each C mission's loaded distance holds its ``travel_in`` and its
    unloaded distance its ``travel_out``, and its service time leaves both out (8 s, the pick-up and the
    drop-off), while ``FleetKPIs`` counts them in ``time_service``. Order 1's truck stayed from 1800 to
    2052.3. Fleet A's rest moves are outside its operational occupancy, which is below its utilization; with no wait in
    a mission (the policies' aisle rule on) each fleet's occupancy equals its productive activity. The ``time_*`` shares
    of each fleet sum to 1.0. Attaching the KPIs changes neither the digest nor any stream's state."""
    plant, events = sr01_run(attach=True)
    kpis = plant_kpis(plant)
    expected = expected_values(plant, events)
    assert {name: kpis.get(name) for name in expected} == {name: approx(value) for name, value in expected.items()}
    assert [kpis[f"{t}_missions"] for t in "abc"] == [6.0, 10.0, 6.0]
    assert [kpis[f"{t}_open_missions"] for t in "abc"] == [0.0] * 3 and "c_open_partial_mean" not in kpis
    assert 0.0 < kpis["line-L1:pickup_wait_share"] == kpis["pickup_wait_share"] < 1.0  # one line
    # a run that does not stand still: no wait open at the end, the last mission concluded 36 s before it
    assert kpis["traffic_wait_open_max"] == 0.0 and 0.0 < kpis["time_since_last_mission"] < 900.0
    phases = [e for e in events if isinstance(e, ServicePhase) and e.distance and e.t >= 1500.0]
    assert sorted({e.phase for e in phases}) == ["travel_in", "travel_out"] and len(phases) == 12
    c_runs = [r for r in missions_of(events).values() if r.kind == "c" and r.concluded is not None]
    assert len(c_runs) == 6 and all(sorted(r.bed) == ["travel_in", "travel_out"] for r in c_runs)
    for r in c_runs:  # the bed once per pallet, the travel in loaded and the travel out unloaded
        assert r.bed["travel_in"][0] in r.loaded and r.bed["travel_out"][0] in r.unloaded
    # the travel in the truck is not service: every mission's service is its pick-up and drop-off, 4 s each
    assert [kpis[f"{t}_service_time_mean"] for t in "abc"] == [approx(8.0)] * 3
    assert fleets_time_service_includes_the_bed(plant, events)
    assert (kpis["dock_stay_count"], kpis["dock_stay_mean"]) == (1.0, approx(2052.3 - 1800.0))
    assert kpis["pallet_throughput"] == approx(6 / 900) and kpis["truck_throughput"] == approx(1 / 900)
    fleets = plant.env.fingerprint().kpis
    assert kpis["A:operational_occupancy"] < fleets["fleet-A/utilization"]  # rest moves: busy, not occupied
    for key in plant.fleets:  # no wait in a mission
        assert kpis[f"{key}:operational_occupancy"] == approx(kpis[f"{key}:productive_activity"])
    for key in plant.fleets:
        shares = [value for name, value in fleets.items() if name.startswith(f"fleet-{key}/time_")]
        assert len(shares) == len(AGVState) and math.fsum(shares) == pytest.approx(1.0, abs=1e-12)

    bare, _ = sr01_run(attach=False)
    assert bare.env.fingerprint().digest == plant.env.fingerprint().digest is not None
    assert {n: s.getstate() for n, s in bare.env._streams.items()} == {
        n: s.getstate() for n, s in plant.env._streams.items()
    }


# --- a mission that gave up and restarted ----------------------------------------------------------------------------


class GiveUpOnce:
    """A traffic policy that gives up the first wait of an unloaded travel (retry after 2.5 s), then keeps every wait
    waiting, and never moves an idle vehicle out of the way."""

    def __init__(self) -> None:
        self.given = False

    def on_blocked(self, wait: Any, view: Any) -> tuple[Any, ...]:
        if not self.given and not wait.loaded:
            self.given = True
            return (GiveUp(2.5),)
        return (KeepWaiting(None),)

    def on_deadlock(self, waits: Any, view: Any) -> list[Any]:
        return []

    def make_way_target(self, blocker: Any, wait: Any, view: Any) -> StayIdle:
        return StayIdle()


def give_up_run(horizon: float, *, revoke: bool = False) -> tuple[Plant, list[DomainEvent]]:
    """The small reference plant to `horizon` with one order of one S1 pallet, a stocked S1 pallet in rack W0's first
    slot and a script: A-1 takes the order's pallet from the stand to the rack's far end; when it has the pallet on
    board, B-1 is sent for the stocked pallet to the order's drop position. A-1, loaded, holds the aisle's zone when B-1
    reaches it, so B-1's unloaded travel waits, gives up (``GiveUpOnce``), stands out the retry delay in
    ``TRAFFIC_WAIT``, starts its mission again, waits again, and concludes. With `revoke` the script revokes the mission
    1 s into the retry delay."""
    config = sr01_config().with_overrides({"run.observation_duration": horizon, "run.seed": SEED + 3})
    plant = plant_with(config, [timed_order(1, 600.0, (("S1", 1),))], missions_ab=IdleSlot(), traffic=GiveUpOnce())
    env = plant.env
    plant.attach_kpis()
    PlantInvariants(plant)
    rack = plant.racks[0]
    stocked = create_pallet(rack.slot(0, 0, "left", 0), plant.coordinator.skus["S1"])
    events: list[DomainEvent] = []
    env.bus.subscribe(events.append, "*")
    (a,), (b,) = plant.fleets["A"].vehicles, plant.fleets["B"].vehicles

    def script() -> Iterator[simpy.Event]:
        line = plant.lines[0]
        while line.pallet is None:
            yield env.timeout(0.5)
        plant.fleets["A"].assign(line.pallet, rack.slot(1, 2, "right", 0), a)
        while a.pallet is None:
            yield env.timeout(0.5)
        (order,) = plant.orders()
        mission = plant.fleets["B"].assign(stocked, plant.coordinator.view.drop_position(order), b)
        if revoke:
            while mission.give_ups == 0:
                yield env.timeout(0.5)
            yield env.timeout(1.0)
            plant.fleets["B"].revoke(mission)

    env.process(script())
    checked_run(plant, steps=STEPS)()
    assert env.failure is None
    return plant, events


def test_a_mission_that_gave_up_counts_from_its_first_start() -> None:
    """B-1's mission starts, gives up, stands out its retry
    delay in ``TRAFFIC_WAIT``, starts again (a second ``mission.started``) and concludes. Its active time runs
    from its first start, its waits and retry delay included, and so does B's operational occupancy; B's productive
    activity leaves out the delay and the waits. With the horizon inside the retry delay the mission is open, its
    partial time clipped from its first start, and B is occupied though no mission is in progress. A mission revoked
    during the delay (``mission.revoked``) is dropped: neither concluded nor open, B occupied up to the revocation."""
    plant, events = give_up_run(760.0)
    runs = [r for r in missions_of(events).values() if r.kind == "b"]
    (run,) = runs
    assert len(run.starts) == 2 and run.concluded is not None
    first, gave_up, again = run.starts[0], run.stops[0], run.starts[1]
    assert first < gave_up < again < run.concluded
    states = states_of(events, "B-1", 760.0)
    assert (gave_up, again, "TRAFFIC_WAIT") in states  # the retry delay
    waits = math.fsum(overlap(a, b, first, run.concluded) for a, b, s in states if s == "TRAFFIC_WAIT")
    kpis = plant_kpis(plant)
    assert kpis["b_missions"] == 1.0 and kpis["b_open_missions"] == 0.0
    assert kpis["b_active_time_mean"] == approx(run.concluded - first)
    assert kpis["b_active_time_mean"] > run.concluded - again  # not from the last start
    assert kpis["b_mission_time_mean"] == approx(run.concluded - run.confirmed)
    assert kpis["B:operational_occupancy"] == approx((run.concluded - first) / 760.0)
    assert kpis["B:productive_activity"] == approx((run.concluded - first - waits) / 760.0)
    assert waits > again - gave_up > 0

    horizon = (gave_up + again) / 2
    plant, events = give_up_run(horizon)
    kpis = plant_kpis(plant)
    assert kpis["b_missions"] == 0.0 and kpis["b_open_missions"] == 1.0
    assert kpis["b_open_partial_mean"] == approx(horizon - first)
    assert kpis["B:operational_occupancy"] == approx((horizon - first) / horizon)
    assert kpis["B:productive_activity"] == approx((gave_up - first) / horizon)

    plant, events = give_up_run(760.0, revoke=True)
    (revoked,) = [e.t for e in events if isinstance(e, MissionRevoked)]
    assert revoked == approx(gave_up + 1.0)
    kpis = plant_kpis(plant)
    assert (kpis["b_missions"], kpis["b_open_missions"]) == (0.0, 0.0) and "b_mission_time_mean" not in kpis
    assert kpis["B:operational_occupancy"] == approx((revoked - first) / 760.0)
    assert kpis["B:productive_activity"] == approx((gave_up - first) / 760.0)


# --- Open activities at the horizon ----------------------------------------------------------------------------------


class ChargeBAndC:
    """A charging slot that sends each vehicle of fleets B and C to its interface's station once, when it is idle, and
    decides nothing else: A carries order 1's pallets meanwhile."""

    listens = frozenset({Trigger.VEHICLE_IDLE})

    def __init__(self, plant: Callable[[], Plant]) -> None:
        self.plant = plant
        self.sent: set[str] = set()

    def decide(self, view: PlantView) -> Charge | None:
        for agv in view.idle_vehicles():
            key = agv.id.partition("-")[0]
            if key in ("B", "C") and agv.id not in self.sent:
                self.sent.add(agv.id)
                return Charge(agv, self.plant().stations[key], 1.0)
        return None


def open_activities_run(duration: float, probe: float | None = None) -> tuple[Plant, list[DomainEvent], list[float]]:
    """``sr02_config()`` to `duration` with ``ChargeBAndC`` and the fixed demand of ``SR01_ROWS``, KPIs attached, and
    the instants at which a process that sleeps until `probe` (the horizon by default) ran: an event scheduled at that
    instant."""
    config = sr02_config().with_overrides({"run.observation_duration": duration, "run.seed": SEED + 4})
    env = plant_environment(config)
    built: list[Plant] = []
    controller = test_controller(config, charging=ChargeBAndC(lambda: built[0]))
    plant = build_plant(env, config, controller=controller, demand=fixed_demand(orders_of(config, *SR01_ROWS)))
    built.append(plant)
    plant.attach_kpis()
    PlantInvariants(plant)
    events: list[DomainEvent] = []
    env.bus.subscribe(events.append, "*")
    fired: list[float] = []

    def sleeper() -> Iterator[simpy.Event]:
        yield env.timeout(duration if probe is None else probe)
        fired.append(float(env.now))

    env.process(sleeper())
    checked_run(plant, steps=STEPS)()
    assert env.failure is None
    return plant, events, fired


def test_open_activities_at_the_horizon_are_clipped_not_completed() -> None:
    """A first run of the small plant with batteries to 900, B and C charging from 13.0 to 814.1, finds the first
    instant at which an A mission and a production are in progress during the charges (the middle of their overlap).
    A second run ends there: none of the three activities completes, no event at the horizon is processed (a process
    scheduled to run exactly at the horizon does not run, where the same process runs in the first run, whose horizon
    lies beyond it), the A mission is in ``a_open_missions`` with its time clipped from its start, and the charges'
    time is in ``time_charging`` of fleets B and C up to the horizon."""
    _, events, _ = open_activities_run(900.0)
    charges = [(e.t, e.agv) for e in events if isinstance(e, ChargingStarted)]
    assert sorted(agv for _, agv in charges) == ["B-1", "C-1"] and {t for t, _ in charges} == {13.0}
    charged = min(e.t for e in events if isinstance(e, ChargingEnded))
    productions = [(e.t, e.until) for e in events if isinstance(e, ProductionStarted)]
    runs = [r for r in missions_of(events).values() if r.kind == "a" and r.concluded is not None]
    instant = next(
        round((max(a, r.starts[0]) + min(b, r.concluded)) / 2, 1)
        for r in runs
        for a, b in productions
        if a < r.concluded and b > r.starts[0]
    )
    assert 13.0 < instant < charged

    _, _, control = open_activities_run(900.0, probe=instant)
    assert control == [instant]  # an event scheduled at that instant is processed when the horizon lies beyond it
    plant, events, fired = open_activities_run(instant)
    env = plant.env
    assert env.now == plant.horizon == instant and max(e.t for e in events) < instant
    assert fired == []  # the same event, scheduled at the horizon, is not processed
    (open_a,) = [r for r in missions_of(events).values() if r.kind == "a" and r.concluded is None]
    assert open_a.starts[0] < instant
    assert len([e for e in events if isinstance(e, ProductionStarted)]) == 1 + len(
        [e for e in events if isinstance(e, ProductionFinished)]
    )
    assert not [e for e in events if isinstance(e, ChargingEnded)]
    kpis = plant_kpis(plant)
    assert kpis["a_open_missions"] == 1.0 and kpis["a_open_partial_mean"] == approx(instant - open_a.starts[0])
    assert kpis["a_missions"] == float(len([r for r in missions_of(events).values() if r.concluded is not None]))
    fleets = env.fingerprint().kpis
    for key in ("B", "C"):
        assert fleets[f"fleet-{key}/time_charging"] == approx((instant - 13.0) / instant)


# --- A standstill made visible ---------------------------------------------------------------------------------------


def test_a_stuck_wait_open_to_the_horizon() -> None:
    """A standstill of the small reference plant made by a script, like the three vehicles beside the aisle that
    ``test_backbones`` pins in a world of its own. A-1 rests on ``B:base-``, the one place on the
    way out of fleet B's parking (not a service node), and the slots decide nothing. At 200 B-1 is sent to rest on
    ``B:4``: it waits on ``B:park`` for ``B:base-`` behind A-1, idle, which ``WaitOnly`` never moves. The wait is
    reported stuck once and stays open to the horizon, 600; the run does not fail. The oldest open wait is the horizon
    less its start, fleet B's ``stuck_waits`` is 1, and no mission concluded, so the time since the last mission is the
    window's length."""
    config = sr01_config().with_overrides({"run.observation_duration": 600})
    plant = plant_with(config, missions_ab=IdleSlot(), missions_c=IdleSlot(), rest=IdleSlot())
    env = plant.env
    plant.attach_kpis()
    waits = recorded(plant, TrafficWaitStarted, TrafficWaitEnded, TrafficWaitStuck)
    (a,), (b,) = plant.fleets["A"].vehicles, plant.fleets["B"].vehicles

    def node(node_id: str) -> Any:
        return next(node for node in plant.fleets["A"].graph.nodes if node.id == node_id)

    def script() -> Iterator[simpy.Event]:
        plant.fleets["A"].send(a, node("B:base-"), "rest")
        yield env.timeout(200.0)
        plant.fleets["B"].send(b, node("B:4"), "rest")

    env.process(script())
    checked_run(plant, steps=STEPS)()
    assert env.failure is None and env.now == 600.0
    (wait, stuck) = waits
    assert isinstance(wait, TrafficWaitStarted) and isinstance(stuck, TrafficWaitStuck)
    assert (wait.agv, wait.node, wait.blockers) == ("B-1", "B:base-", ("A-1",)) and 200.0 < wait.t < 210.0
    assert a.current_node.id == "B:base-" and b.current_node.id == "B:park"
    kpis = plant_kpis(plant)
    assert kpis["traffic_wait_open_max"] == approx(600.0 - wait.t)
    assert kpis["time_since_last_mission"] == 600.0
    assert env.fingerprint().kpis["fleet-B/stuck_waits"] == 1.0


def test_free_flow_with_stay_in_place_stops_the_plant() -> None:
    """The small reference plant under free flow with the stock ``StayInPlace`` as rest slot and
    the aisle rule on. A-1 rests in the aisle after each storage, so the aisle is held for B-1 for good: 24 A missions
    fill the rack, no B or C mission is given, no order completes, and the run neither fails nor waits. The time since
    the last mission is the horizon less the last A mission's conclusion, over 900 s; no wait is open (free flow)."""
    config = sr01_config().with_overrides({"network.congestion": False})
    env = plant_environment(config)
    plant = build_plant(
        env,
        config,
        controller=test_controller(config, rest=StayInPlace()),
        demand=fixed_demand(orders_of(config, *SR01_ROWS)),
    )
    plant.attach_kpis()
    concluded = recorded(plant, MissionConcluded)
    checked_run(plant, steps=STEPS)()
    assert env.failure is None and env.now == 3600.0
    kpis = plant_kpis(plant)
    assert [kpis[f"{t}_missions"] for t in "abc"] == [24.0, 0.0, 0.0] and kpis["orders_due_completed"] == 0.0
    last = concluded[-1].t
    assert kpis["time_since_last_mission"] == approx(3600.0 - last) and kpis["time_since_last_mission"] > 900.0
    assert kpis["traffic_wait_open_max"] == 0.0
    assert all(env.fingerprint().kpis[f"fleet-{key}/stuck_waits"] == 0.0 for key in plant.fleets)
