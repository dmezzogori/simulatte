from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
import simpy
from simpy.events import ProcessGenerator

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller, Trigger
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    ChargingEnded,
    ChargingPoolChanged,
    ChargingStarted,
    DecisionApplied,
)
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.policies import ThresholdThenFull
from simulatte.intralogistics.routing import FastestRouter
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.layout import NodeRef

from tests.intralogistics.pallet_support import line_world
from tests.intralogistics.test_fleet import kind, model
from tests.intralogistics.traffic_support import declare


@pytest.fixture
def env() -> Environment:
    return Environment()


@pytest.fixture
def charging_node(env: Environment) -> NodeRef:
    """The node ``CHARGE`` at (5, 5), declared as the network of `env`'s layout."""
    return declare(env, LayoutGraph([Node(id="CHARGE", x=5.0, y=5.0)], [])).ref("CHARGE")


@pytest.fixture
def agv_type() -> AGVType:
    return AGVType(
        name="test-agv",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=100.0,
    )


def _make_agv(env: Environment, agv_type: AGVType, battery_level: float) -> AGV:
    agv = AGV(env=env, agv_type=agv_type)
    agv.battery.level = battery_level
    return agv


def _on_place(station: ChargingStation, agv: AGV) -> AGV:
    """`agv` on a place of `station`: reserved and arrived, as a fleet's charge leaves it (the only way to recharge)."""
    station.reserve(agv)
    station.arrive(agv)
    return agv


class TestChargingStationRecharge:
    def test_basic_recharge_timing(self, env: Environment, charging_node: NodeRef, agv_type: AGVType) -> None:
        """AGV with 50% battery recharges to 100%. Verify timing and battery level."""
        station = ChargingStation(
            env=env,
            name="CS1",
            node=charging_node,
            n_slots=1,
        )
        agv = _on_place(station, _make_agv(env, agv_type, battery_level=50.0))

        # Default recharge: (target - current) * 1.0 = (100 - 50) * 1.0 = 50.0
        expected_time = 50.0

        def process() -> ProcessGenerator:
            yield from station.recharge(agv, target_pct=1.0)

        env.process(process())
        env.run()

        assert env.now == pytest.approx(expected_time)
        assert agv.battery.level == pytest.approx(100.0)
        assert agv.battery.level_pct == pytest.approx(1.0)

    def test_slot_blocking(self, env: Environment, charging_node: NodeRef, agv_type: AGVType) -> None:
        """1-slot station, two AGVs. The second AGV's request is queued until the first, charged, leaves its place."""
        station = ChargingStation(
            env=env,
            name="CS1",
            node=charging_node,
            n_slots=1,
        )
        agv1 = _on_place(station, _make_agv(env, agv_type, battery_level=50.0))
        agv2 = _make_agv(env, agv_type, battery_level=50.0)
        station.request(agv2)

        recharge_time_each = 50.0  # (100 - 50) * 1.0

        finish_times: list[float] = []

        def recharge_agv(agv: AGV) -> ProcessGenerator:
            yield from station.recharge(agv, target_pct=1.0)
            finish_times.append(env.now)
            if station.leave(agv) is agv2:  # the place goes to the queued request
                station.arrive(agv2)
                env.process(recharge_agv(agv2))

        env.process(recharge_agv(agv1))
        env.run()

        # Both should finish, first at 50.0, second at 100.0
        assert sorted(finish_times) == [
            pytest.approx(recharge_time_each),
            pytest.approx(recharge_time_each * 2),
        ]
        assert agv1.battery.level == pytest.approx(100.0)
        assert agv2.battery.level == pytest.approx(100.0)

    def test_station_recharge_time_overrides_battery(
        self, env: Environment, charging_node: NodeRef, agv_type: AGVType
    ) -> None:
        """Station with custom recharge_time produces different timing than AGV default."""

        # Custom recharge: twice as fast
        def fast_recharge(current_level: float, target_level: float) -> float:
            return (target_level - current_level) * 0.5

        station = ChargingStation(
            env=env,
            name="CS-fast",
            node=charging_node,
            n_slots=1,
            recharge_time=fast_recharge,
        )
        agv = _on_place(station, _make_agv(env, agv_type, battery_level=50.0))

        # Station override: (100 - 50) * 0.5 = 25.0 (vs battery default 50.0)
        expected_time = 25.0

        def process() -> ProcessGenerator:
            yield from station.recharge(agv, target_pct=1.0)

        env.process(process())
        env.run()

        assert env.now == pytest.approx(expected_time)
        assert agv.battery.level == pytest.approx(100.0)


class TestChargingStationSwap:
    def test_swap_with_available_pool(self, env: Environment, charging_node: NodeRef, agv_type: AGVType) -> None:
        """Station with available pool batteries. Swap is near-instant (swap_time)."""
        station = ChargingStation(
            env=env,
            name="CS-swap",
            node=charging_node,
            n_slots=2,
            supports_swap=True,
            swap_pool_size=2,
            swap_time=1.0,
            swap_recharge_time=60.0,
        )
        agv = _make_agv(env, agv_type, battery_level=20.0)

        finish_time: float = -1.0

        def process() -> ProcessGenerator:
            nonlocal finish_time
            yield from station.swap(agv)
            finish_time = env.now

        env.process(process())
        env.run()

        # The swap itself finishes at swap_time=1.0; background replenish runs later
        assert finish_time == pytest.approx(1.0)
        assert agv.battery.level == pytest.approx(agv.battery.capacity)

    def test_swap_with_empty_pool(self, env: Environment, charging_node: NodeRef, agv_type: AGVType) -> None:
        """Pool depleted, AGV must wait for swap_recharge_time before pool replenishes."""
        station = ChargingStation(
            env=env,
            name="CS-swap",
            node=charging_node,
            n_slots=2,
            supports_swap=True,
            swap_pool_size=1,
            swap_time=1.0,
            swap_recharge_time=10.0,
        )

        agv1 = _make_agv(env, agv_type, battery_level=20.0)
        agv2 = _make_agv(env, agv_type, battery_level=30.0)

        finish_times: list[float] = []

        def swap_agv(agv: AGV) -> ProcessGenerator:
            yield from station.swap(agv)
            finish_times.append(env.now)

        env.process(swap_agv(agv1))
        env.process(swap_agv(agv2))
        env.run()

        # AGV1 swaps at t=1 (swap_time). Its depleted battery starts a 10s recharge.
        # AGV2 waits for pool to replenish (t=1+10=11), then swap takes 1s -> finishes at t=12.
        assert sorted(finish_times) == [
            pytest.approx(1.0),
            pytest.approx(12.0),
        ]
        assert agv1.battery.level == pytest.approx(100.0)
        assert agv2.battery.level == pytest.approx(100.0)
        # Slot occupied: AGV1 holds slot from t=0 to t=1 (1s),
        # AGV2 holds slot from t=0 to t=12 (12s, including pool wait).
        assert station.total_occupied_time == pytest.approx(1.0 + 12.0)

    def test_swap_with_zero_pool_blocks_until_replenished(
        self, env: Environment, charging_node: NodeRef, agv_type: AGVType
    ) -> None:
        """T10: swap_pool_size=0 means the pool starts empty. swap() blocks
        until a battery is explicitly added to the pool."""
        station = ChargingStation(
            env=env,
            name="CS-swap-empty",
            node=charging_node,
            n_slots=1,
            supports_swap=True,
            swap_pool_size=0,
            swap_time=1.0,
            swap_recharge_time=60.0,
        )
        agv = _make_agv(env, agv_type, battery_level=20.0)

        finish_time: float = -1.0

        def do_swap() -> ProcessGenerator:
            nonlocal finish_time
            yield from station.swap(agv)
            finish_time = env.now

        def add_battery_later() -> ProcessGenerator:
            yield env.timeout(5.0)
            assert station._swap_pool is not None
            yield station._swap_pool.put(1)

        env.process(do_swap())
        env.process(add_battery_later())

        # At t=3, the swap should still be blocked (no battery in pool yet)
        env.run(until=3.0)
        assert finish_time == -1.0, "Swap should block when pool is empty"

        # Let the simulation finish
        env.run()

        # Battery added at t=5, swap takes swap_time=1.0, so finish at t=6
        assert finish_time == pytest.approx(6.0)
        assert agv.battery.level == pytest.approx(agv.battery.capacity)
        assert station.total_swaps == 1

    def test_swap_unsupported_raises(self, env: Environment, charging_node: NodeRef, agv_type: AGVType) -> None:
        """Station with supports_swap=False. Calling swap() raises RuntimeError."""
        station = ChargingStation(
            env=env,
            name="CS-no-swap",
            node=charging_node,
            n_slots=1,
            supports_swap=False,
        )
        agv = _make_agv(env, agv_type, battery_level=50.0)

        with pytest.raises(RuntimeError, match="Swap not supported by this station"):
            # swap() should raise immediately (before yielding anything)
            gen = station.swap(agv)
            next(gen)


class TestChargingStationRechargeEdgeCases:
    def test_recharge_already_at_target(self, env: Environment, charging_node: NodeRef, agv_type: AGVType) -> None:
        """Recharging an AGV already at target_pct should be a no-op (duration=0)."""
        station = ChargingStation(
            env=env,
            name="CS-noop",
            node=charging_node,
            n_slots=1,
        )
        agv = _on_place(station, _make_agv(env, agv_type, battery_level=100.0))

        def process() -> ProcessGenerator:
            yield from station.recharge(agv, target_pct=1.0)

        env.process(process())
        env.run()

        assert env.now == pytest.approx(0.0)
        assert agv.battery.level == pytest.approx(100.0)
        assert station.total_recharges == 1

    def test_recharge_without_station_recharge_time(
        self, env: Environment, charging_node: NodeRef, agv_type: AGVType
    ) -> None:
        """Station with no recharge_time falls back to battery.recharge_time()."""
        station = ChargingStation(
            env=env,
            name="CS-default",
            node=charging_node,
            n_slots=1,
            recharge_time=None,
        )
        agv = _on_place(station, _make_agv(env, agv_type, battery_level=50.0))

        def process() -> ProcessGenerator:
            yield from station.recharge(agv, target_pct=1.0)

        env.process(process())
        env.run()

        # Default battery recharge: (target - current) * 1.0 = 50.0
        assert env.now == pytest.approx(50.0)
        assert agv.battery.level == pytest.approx(100.0)


class TestChargingStationMetrics:
    def test_metrics_tracking(self, env: Environment, charging_node: NodeRef, agv_type: AGVType) -> None:
        """total_recharges, total_swaps, total_occupied_time accumulate correctly; the swap waits for a slot until the
        second recharged vehicle leaves its place."""
        station = ChargingStation(
            env=env,
            name="CS-metrics",
            node=charging_node,
            n_slots=2,
            supports_swap=True,
            swap_pool_size=5,
            swap_time=2.0,
            swap_recharge_time=30.0,
        )

        agv1 = _on_place(station, _make_agv(env, agv_type, battery_level=50.0))
        agv2 = _on_place(station, _make_agv(env, agv_type, battery_level=60.0))
        agv3 = _make_agv(env, agv_type, battery_level=10.0)

        def recharge_agv(agv: AGV) -> ProcessGenerator:
            yield from station.recharge(agv, target_pct=1.0)
            station.leave(agv)

        def swap_agv(agv: AGV) -> ProcessGenerator:
            yield from station.swap(agv)

        env.process(recharge_agv(agv1))  # recharge: (100-50)*1.0 = 50s
        env.process(recharge_agv(agv2))  # recharge: (100-60)*1.0 = 40s
        env.process(swap_agv(agv3))  # swap: 2s
        env.run()

        assert station.total_recharges == 2
        assert station.total_swaps == 1
        # occupied_time: 50 + 40 + 2 = 92
        assert station.total_occupied_time == pytest.approx(92.0)


@pytest.mark.parametrize(
    ("mode", "phase"), [("swap", "queued"), ("swap", "granted"), ("swap", "active"), ("recharge", "active")]
)
def test_interrupted_operation_releases_slot(
    env: Environment, charging_node: NodeRef, agv_type: AGVType, mode: str, phase: str
) -> None:
    """An interrupted swap cancels its wait or releases its slot. A recharge happens on a place (there is no slot wait
    to interrupt): interrupted, it changes no level, and the place is freed when the vehicle leaves."""
    station = ChargingStation(
        env=env,
        name="CS",
        node=charging_node,
        n_slots=1,
        recharge_time=10.0,
        supports_swap=True,
        swap_pool_size=1,
        swap_time=10.0,
    )
    interrupted = _make_agv(env, agv_type, 20.0)
    follower = _make_agv(env, agv_type, 30.0)
    causes = []

    def run_interrupted() -> ProcessGenerator:
        try:
            if mode == "recharge":
                yield from station.recharge(_on_place(station, interrupted))
            else:
                yield from station.swap(interrupted)
        except simpy.Interrupt as exc:
            causes.append(exc.cause)
            if mode == "recharge":
                station.leave(interrupted)

    def recharge_and_leave(agv: AGV) -> ProcessGenerator:
        yield from station.recharge(_on_place(station, agv))
        station.leave(agv)

    if phase == "queued":
        holder = _make_agv(env, agv_type, 40.0)
        env.process(recharge_and_leave(holder))
    process = env.process(run_interrupted())
    env.activate()
    if phase == "granted":
        env.step()  # slot granted by Initialize, before the process resumes
    else:
        env.run(until=1.0)
    process.interrupt("breakdown")
    follower_process = env.process(recharge_and_leave(follower) if mode == "recharge" else station.swap(follower))
    env.run()

    assert causes == ["breakdown"]
    assert interrupted.battery.level == 20.0
    assert follower_process.triggered
    assert follower.battery.level == 100.0
    assert station._slots.count == 0
    assert not station._slots.queue
    assert station._swap_pool is not None
    assert station._swap_pool.level == 1


def test_a_run_that_fails_during_a_swap_leaves_its_slot_taken(
    env: Environment, charging_node: NodeRef, agv_type: AGVType
) -> None:
    """A swap's ``finally`` releases its slot only while the run has not failed (design §5.7, as ``recharge``): a
    failure raised at the swap's ``agv.battery_changed`` leaves the place taken and reports no end of the swap."""
    from simulatte.failures import Diagnosis, RunFailure, fail

    station = ChargingStation(
        env=env, name="CS", node=charging_node, n_slots=1, supports_swap=True, swap_pool_size=1, swap_time=1.0
    )
    agv = _make_agv(env, agv_type, 20.0)
    ended: list[object] = []
    env.bus.subscribe(ended.append, (ChargingEnded,))
    env.bus.subscribe(
        lambda _: fail(env, "invalid_decision", "refused", Diagnosis(time=float(env.now))), (AgvBatteryChanged,)
    )
    env.process(station.swap(agv))
    with pytest.raises(RunFailure):
        env.run()
    assert env.failure is not None and float(env.now) == 1.0
    assert station.snapshot()["slots_in_use"] == 1 and station._slots.count == 1 and station.occupants == (agv,)
    assert ended == []


def test_a_swap_closed_after_a_failed_run_keeps_the_pool_as_at_the_failure(
    env: Environment, charging_node: NodeRef, agv_type: AGVType
) -> None:
    """A run that fails while a swap holds a battery of the pool (during its swap time): closing the suspended swap
    afterwards, as a collection of it does, neither returns the battery to the pool nor frees the slot, and emits no
    ``charging.pool_changed`` after the failure (design §5.7)."""
    from simulatte.failures import Diagnosis, RunFailure, fail

    station = ChargingStation(
        env=env, name="CS", node=charging_node, n_slots=1, supports_swap=True, swap_pool_size=1, swap_time=10.0
    )
    agv = _make_agv(env, agv_type, 20.0)
    pool_changes: list[object] = []
    env.bus.subscribe(pool_changes.append, (ChargingPoolChanged,))

    def failing() -> ProcessGenerator:
        yield env.timeout(5.0)
        fail(env, "invalid_decision", "refused", Diagnosis(time=float(env.now)))

    swap = env.process(station.swap(agv))
    env.process(failing())
    with pytest.raises(RunFailure):
        env.run()
    assert len(pool_changes) == 1 and station._swap_pool is not None and station._swap_pool.level == 0
    swap._generator.close()  # ty: ignore[unresolved-attribute]  # what a collection of the suspended process does
    assert len(pool_changes) == 1 and station._swap_pool.level == 0
    assert station._slots.count == 1 and agv.battery.level == 20.0


@pytest.mark.parametrize("phase", ["queued", "granted"])
def test_interrupted_swap_preserves_pool(
    env: Environment, charging_node: NodeRef, agv_type: AGVType, phase: str
) -> None:
    station = ChargingStation(
        env=env,
        name="CS",
        node=charging_node,
        n_slots=1,
        supports_swap=True,
        swap_pool_size=0,
        swap_time=10.0,
    )
    agv = _make_agv(env, agv_type, 20.0)

    def swap() -> ProcessGenerator:
        try:
            yield from station.swap(agv)
        except simpy.Interrupt:
            pass

    process = env.process(swap())
    env.run(until=1.0)
    pool = station._swap_pool
    assert pool is not None
    if phase == "granted":
        pool.put(1)
        env.step()  # get granted by the put callback, before swap resumes
    process.interrupt("breakdown")
    env.run()
    if phase == "queued":
        pool.put(1)
        env.run()
    assert pool.level == 1
    assert not pool.get_queue
    assert station._slots.count == 0
    assert agv.battery.level == 20.0
    assert station.total_swaps == 0


# ── Charges through the fleet and the choice of a station by route cost (spec §10.4) ──────────────────────────────────


class Plain:
    """A profile without limits: 2 m/s."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance / 2.0


def test_a_charge_through_the_fleet_holds_its_place_until_the_vehicle_leaves_and_the_queue_follows() -> None:
    """One station of one place, two vehicles at 50 told to charge at once: ``vehicle-0`` takes the place (reserved at
    the decision), ``vehicle-1``'s request waits in the queue with the vehicle in ``CHARGING_WAIT``. The place is held
    after ``vehicle-0``'s level is reached, until the vehicle has left the node (told to move at 100.0); then
    ``vehicle-1`` travels to the station and charges. The counters of the station
    follow: two recharges, and as much occupied time as the two charges lasted (0.18.0 held a slot for the length of a
    recharge)."""
    w = line_world(
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        levels={"vehicle-0": 50.0, "vehicle-1": 50.0},
        sides=[("C", 5.0, 5.0, "N1")],
        stations={"CS": ("C", 1)},
    )
    first, second = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    station = w.stations["CS"]
    seen: list[tuple[Any, ...]] = []
    w.fleet.charge(first, station)
    w.fleet.charge(second, station)
    seen.append((station.reserved, station.queue, second.state))
    w.at(100.0, lambda: seen.append((station.occupants, station.queue, first.state, w.fleet.charging(first))))
    w.at(100.0, lambda: w.fleet.send(first, w.nodes["N1"], "rest"))
    w.env.run()
    assert seen == [((first,), (second,), AGVState.CHARGING_WAIT), ((first,), (second,), AGVState.IDLE, True)]
    assert (station.occupants, station.queue, station.reserved) == ((second,), (), ())
    (ended0, ended1) = w.of(ChargingEnded)
    started0, started1 = w.of(ChargingStarted)
    assert (ended0.agv, ended1.agv) == ("vehicle-0", "vehicle-1")
    assert float(started1.t) > 100.0 > float(ended0.t)  # the place went to the queue when the first vehicle left
    charged = float(ended0.t) - float(started0.t) + float(ended1.t) - float(started1.t)
    assert station.total_recharges == 2 and station.total_occupied_time == pytest.approx(charged)
    assert (first.battery.level, second.battery.level) == (95.0, 100.0)  # type: ignore[union-attr]  # 5 m back to N1
    assert w.states("vehicle-1")[0] == (0.0, "IDLE", "CHARGING_WAIT")


@pytest.mark.parametrize("profile", [Plain(), TrapezoidalProfile(2.0, 1.0, 1.0)], ids=["no-limits", "limits"])
def test_the_energy_estimate_sums_the_route_arc_lengths(profile: object) -> None:
    """``A -- B`` has an explicit length of 12 m over a 10 m chord, ``B -- C`` its 10 m chord: the estimate of the view
    is 22, not the 20 of the chords (0.18.0 ``test_the_reachable_charger_estimate_sums_the_route_arc_lengths``)."""
    env = Environment()
    a, b, c = Node("A", 0.0, 0.0), Node("B", 10.0, 0.0), Node("C", 20.0, 0.0)
    m = model(
        env,
        LayoutGraph([a, b, c], [Arc(a, b, length=12.0), Arc(b, c)]),
        vehicles={"AGV-1": "A"},
        agv_type=kind(profile, battery_capacity=100.0),
        source=None,
        sink=None,
        stations={"CS": "C"},
        controller=Controller(),
    )
    env.activate()
    assert m.coordinator is not None
    energy = m.coordinator.view.energy(m.agvs["AGV-1"], m.node("A"), m.node("C"))
    assert 22.0 - 1e-9 <= energy <= 22.0  # a level of 22.0 covers it, as at 0.18.0's boundary


def test_the_station_a_level_reaches_is_chosen_by_the_level_now() -> None:
    """``FAR`` costs less than ``NEAR`` in time (30 m at full speed against 10 m on an arc limited to 0.2 m/s) and more
    energy (30 against 10). At the decision, at 100.0, a vehicle accounted at 30 that idled at 0.1 is at 20 now: ``FAR``
    (30) is out of its reach and ``NEAR`` (10) is chosen; with no idle power it is at 30, covers both and takes the
    station of least cost, ``FAR`` (0.18.0 ``test_the_reachable_charger_estimate_reads_the_level_now``: the level now,
    not the accounted one, decides what a level reaches)."""
    for power, chosen in ((0.1, "CS-NEAR"), (0.0, "CS-FAR")):
        env = Environment()
        n1, far, near = Node("N1", 0.0, 0.0), Node("FAR", 30.0, 0.0), Node("NEAR", 0.0, 10.0)
        arcs = [Arc(n1, far, bidirectional=True), Arc(n1, near, bidirectional=True, speed_limit=0.2)]
        profile = TrapezoidalProfile(2.0, 1.0, 1.0, battery_degradation_fn=lambda level: 1.0)
        m = model(
            env,
            LayoutGraph([n1, far, near], arcs),
            vehicles={"AGV-1": "N1"},
            agv_type=replace(kind(profile, battery_capacity=100.0), idle_power=power),
            levels={"AGV-1": 30.0},
            source=None,
            sink=None,
            stations={"CS-FAR": "FAR", "CS-NEAR": "NEAR"},
            router=FastestRouter(),
            controller=Controller(charging=ThresholdThenFull(threshold=0.5)),
        )
        agv = m.agvs["AGV-1"]
        levels: list[tuple[float, float | None]] = []

        def decide() -> None:
            levels.append((agv.battery.level, agv.battery_level_now()))  # type: ignore[union-attr]
            m.coordinator.raise_trigger(Trigger.VEHICLE_IDLE, agv)  # type: ignore[union-attr]

        m.at(100.0, decide)
        env.run(until=100.5)
        assert levels == [(30.0, 30.0 - 100.0 * power)]
        (decision,) = m.of(DecisionApplied)
        assert decision.subjects == ("AGV-1", chosen)


def test_an_arc_longer_than_its_chord_changes_the_station() -> None:
    """``N`` is 10 m away by its chord but 30 m along its arc; ``F`` is 20 m away. A ranking by chords would take ``N``;
    the charging slot ranks by the fleet's router, the arc lengths, and takes ``F`` (0.18.0
    ``test_an_arc_longer_than_its_chord_changes_the_charger_and_the_bay``; the bay half goes with the best bay, which
    a position with one node does not have)."""
    env = Environment()
    a, near, far = Node("A", 0.0, 0.0), Node("N", 10.0, 0.0), Node("F", 0.0, 20.0)
    m = model(
        env,
        LayoutGraph([a, near, far], [Arc(a, near, length=30.0), Arc(a, far)]),
        vehicles={"AGV-1": "A"},
        agv_type=kind(Plain(), battery_capacity=100.0),
        levels={"AGV-1": 40.0},
        source=None,
        sink=None,
        stations={"CS-N": "N", "CS-F": "F"},
        controller=Controller(charging=ThresholdThenFull(threshold=0.5)),
    )
    m.coordinator.raise_trigger(Trigger.VEHICLE_IDLE, m.agvs["AGV-1"])  # type: ignore[union-attr]
    env.run(until=0.5)
    (decision,) = m.of(DecisionApplied)
    assert decision.subjects == ("AGV-1", "CS-F")
