"""Whole-system runs on ``build_simple_system`` (design §5.8): the five-node line ``WH_A_OUT -- N1 -- N2 -- N3 --
WH_B_IN`` of 0.18.0's integration helper, with a source and a sink in place of its two warehouses, the charging
station at the centre and the vehicles starting at ``N1``; transfers are transport requests."""

from __future__ import annotations

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGVState
from simulatte.intralogistics.builders import build_simple_system
from simulatte.intralogistics.coordinator import TransportRequest
from simulatte.intralogistics.events import PalletRemoved
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.reservation import ReservationController


def _delivered(request: TransportRequest) -> bool:
    return request.mission is not None and request.mission.state is MissionState.CONCLUDED


# ===========================================================================
# 1. Full mission lifecycle
# ===========================================================================


class TestFullMissionLifecycle:
    """End-to-end: one transfer from the source to the sink, every stage of its mission."""

    def test_transfer_is_delivered(self, env: Environment) -> None:
        system = build_simple_system(env, n_agvs=1)
        request = system.transfer()
        env.run()

        assert _delivered(request)

    def test_the_pallet_leaves_the_source_and_the_sink_removes_it(self, env: Environment) -> None:
        system = build_simple_system(env, n_agvs=1)
        removed: list[PalletRemoved] = []
        env.bus.subscribe(removed.append, (PalletRemoved,))
        request = system.transfer()
        pallet = request.pallet
        env.run()

        assert [(e.pallet, e.holder) for e in removed] == [(pallet.id, "WH-B")]
        assert all(position.pallet is not None for position in system.source.positions)  # the source refills
        assert all(position.pallet is None for position in system.sink.positions)

    def test_lifecycle_timestamps_set(self, env: Environment) -> None:
        system = build_simple_system(env, n_agvs=1)
        request = system.transfer()
        env.run()

        mission = request.mission
        assert mission is not None
        assert mission.started_at is not None
        assert mission.picked_up_at is not None
        assert mission.dropped_off_at is not None
        assert request.opened_at <= mission.started_at <= mission.picked_up_at <= mission.dropped_off_at

    def test_agv_returns_to_idle(self, env: Environment) -> None:
        system = build_simple_system(env, n_agvs=1)
        system.transfer()
        env.run()

        assert system.agvs[0].state == AGVState.IDLE


# ===========================================================================
# 2. Concurrent transfers
# ===========================================================================


class TestConcurrentOrders:
    """3 vehicles, 5 transfers: all are delivered."""

    def test_all_transfers_are_delivered(self, env: Environment) -> None:
        system = build_simple_system(env, n_agvs=3)
        requests = [system.transfer() for _ in range(5)]
        env.run()

        assert all(_delivered(request) for request in requests)


# ===========================================================================
# 3. Traffic with ReservationController
# ===========================================================================


class TestTrafficManagement:
    """Two vehicles of length 1 on the line with ``ReservationController`` and node capacity 2.

    Both start at ``N1`` and take a transfer each at once, travel together to the source and on to the sink: the
    simulation terminates and both transfers are delivered. Resting on a node of capacity 2 holds a vehicle wholly
    (spec §6.6), so neither keeps the segment it arrived on and both can turn back over it.
    """

    def test_no_deadlock(self, env: Environment) -> None:
        traffic = ReservationController(env=env, graph=env.layout.graph(), node_capacity=2)
        system = build_simple_system(
            env, n_agvs=2, agv_battery_capacity=1000.0, agv_length=1.0, traffic_controller=traffic
        )
        first, second = system.transfer(), system.transfer()

        # The simulation must terminate (no deadlock / infinite hang)
        env.run()

        assert _delivered(first)
        assert _delivered(second)


# ===========================================================================
# 4. build_simple_system end-to-end
# ===========================================================================


class TestBuildSimpleSystemE2E:
    """The builder with its defaults: a transfer is delivered and its vehicle is idle again."""

    def test_build_simple_system_transfer_is_delivered(self, env: Environment) -> None:
        system = build_simple_system(env)
        request = system.transfer()
        env.run()

        mission = request.mission
        assert _delivered(request) and mission is not None
        assert mission.started_at is not None
        assert mission.picked_up_at is not None
        assert mission.dropped_off_at is not None
        # The vehicle that carried the pallet is idle
        assert mission.agv.state == AGVState.IDLE
