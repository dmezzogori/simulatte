"""Parking and charging places: a place is reserved at the decision, taken on arrival and freed when the vehicle has
left the node; a charge with no place available waits in the station's queue, first in first out; a mission or a charge
interrupts a rest or make-way move where the vehicle can stop. A recording coordinator stands for the one of the
coordinator layer where its triggers are checked."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Any

import pytest

from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.charging import ChargingStation, StationUse
from simulatte.intralogistics.control import InvalidDecision, Trigger
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    AgvMoveEnded,
    AgvMoveInterrupted,
    AgvMoveStarted,
    AgvRouted,
    AgvStateChanged,
    ChargingEnded,
    ChargingLeft,
    ChargingRequested,
    ChargingReserved,
    ChargingStarted,
    MissionConcluded,
    MissionConfirmed,
    MissionStarted,
    PalletMoved,
    ParkingEntered,
    ParkingLeft,
    ParkingReleased,
    ParkingReserved,
    PositionReleased,
)
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.traffic import FreeFlowController
from simulatte.intralogistics.traffic_policy import WaitOnly
from simulatte.intralogistics.speed import TrapezoidalProfile

from tests.intralogistics.pallet_support import FleetWorld, builder_type, line_world
from tests.intralogistics.test_missions import GiveUpOnce, reserving


def use(station: ChargingStation) -> StationUse:
    """The places of `station` in use now, as the coordinator's view reports them."""
    return StationUse(len(station.occupants), len(station.reserved), len(station.queue), station.n_slots)


def steady(**changes: Any) -> Any:
    """The builder's type, not slowed by its battery (no time of these tests depends on a level)."""
    profile = TrapezoidalProfile(
        max_speed=2.0, acceleration=1.0, deceleration=1.0, battery_degradation_fn=lambda _: 1.0
    )
    return builder_type(speed_profile=profile, **changes)


class Recorder:
    """A coordinator as the fleet sees it: it records the triggers raised, in order, with their instant, and passes
    each to `react`; it refuses to make way."""

    def __init__(self, w: FleetWorld, react: Callable[[StrEnum, Any], object] | None = None) -> None:
        self.w = w
        self.react = react
        self.raised: list[tuple[float, StrEnum, Any]] = []
        self.ways: list[tuple[str, Node | None]] = []
        w.fleet._coordinator = self

    def raise_trigger(self, trigger: StrEnum, subject: object | None = None) -> None:
        self.raised.append((float(self.w.env.now), trigger, subject))
        if self.react is not None:
            self.react(trigger, subject)

    def make_way(self, agv: AGV, target: Node | None = None, *, concerned: Any = ()) -> bool:
        self.ways.append((agv.id, target))
        return False


def far_line(**options: Any) -> FleetWorld:
    """The line with a parking area ``PA`` (one place) on ``P`` beside ``N3``, a station ``CS`` (one place) on ``C``
    beside ``WH_A_OUT``, a free node ``X`` beside ``N1`` and a chain ``F1 .. F5`` beyond ``WH_B_IN``, with a parking
    area ``FAR`` on ``F5``; the type is not slowed by its battery."""
    options.setdefault("agv_type", steady())
    return line_world(
        sides=[
            ("P", 15.0, 5.0, "N3"),
            ("C", 0.0, 5.0, "WH_A_OUT"),
            ("X", 5.0, 5.0, "N1"),
            ("F1", 25.0, 0.0, "WH_B_IN"),
            ("F2", 30.0, 0.0, "F1"),
            ("F3", 35.0, 0.0, "F2"),
            ("F4", 40.0, 0.0, "F3"),
            ("F5", 45.0, 0.0, "F4"),
        ],
        areas={"PA": ("P", 1), "FAR": ("F5", 1)},
        stations={"CS": ("C", 1)},
        **options,
    )


def test_a_place_is_reserved_occupied_and_released() -> None:
    w = far_line()
    recorder = Recorder(w)
    agv, area = w.agvs["vehicle-0"], w.areas["PA"]
    w.fleet.send(agv, area, "rest")
    assert (area.reserved, area.parked, area.available) == ((agv,), (), 0)
    assert w.fleet.moving(agv) and w.fleet.busy(agv) and agv.state is AGVState.UNLOADED_TRAVEL
    w.env.run()
    (reserved,) = w.of(ParkingReserved)
    (entered,) = w.of(ParkingEntered)
    arrived = w.of(AgvMoveStarted, agv=agv.id)[-1]
    assert float(reserved.t) == 0.0 and float(entered.t) == float(arrived.t_end)
    assert (area.reserved, area.parked, area.available) == ((), (agv,), 0)
    assert agv.state is AGVState.IDLE and not w.fleet.busy(agv)
    w.fleet.send(agv, w.nodes["X"], "rest")
    w.env.run()
    (left,) = w.of(ParkingLeft)
    departure = next(e for e in w.of(AgvMoveStarted, agv=agv.id) if e.from_node == "P")
    assert float(left.t) == float(departure.t) and w.replay.events.index(departure) < w.replay.events.index(left)
    assert (area.reserved, area.parked, area.available) == ((), (), 1)
    freed = [(time, subject) for time, trigger, subject in recorder.raised if trigger is Trigger.PLACE_FREED]
    assert freed == [(float(left.t), area)]
    idle = [time for time, trigger, subject in recorder.raised if trigger is Trigger.VEHICLE_IDLE]
    assert idle == [float(entered.t), w.env.now]  # after each move


@pytest.mark.parametrize("controller", [None, reserving(WaitOnly())], ids=["free_flow", "reservation"])
def test_a_mission_given_at_settle_starts_at_the_instant_the_vehicle_parks(controller: Any) -> None:
    """The vehicle takes its place, and in the settle pass of that instant it is given a mission: it leaves at once,
    which frees the place."""
    w = far_line(agv_type=steady(length=0.0), controller=controller)
    agv, area = w.agvs["vehicle-0"], w.areas["PA"]

    def give_work() -> None:
        pallet = w.source.positions[0].pallet
        if agv in area.parked and not w.fleet.busy(agv) and pallet is not None:
            w.fleet.assign(pallet, w.sink.positions[0], agv)

    w.env.at_settle(give_work)
    w.fleet.send(agv, area, "rest")
    w.env.run()
    (entered,) = w.of(ParkingEntered)
    order = [ParkingEntered, MissionConfirmed, MissionStarted, AgvRouted, AgvMoveStarted, ParkingLeft]
    assert [type(event) for event in w.of(*order) if event.t == entered.t] == order
    assert (area.reserved, area.parked, area.available) == ((), (), 1)
    assert len(w.of(MissionConcluded)) == 1 and agv.state is AGVState.IDLE


def test_a_send_to_the_node_of_a_parking_area_is_a_send_to_the_area() -> None:
    """A move named by the node of a parking area of the fleet reserves a place of that area, refused with
    ``parking_full`` when none is available; the vehicle takes the place on arrival, frees it when it leaves, and a move
    interrupted on its way gives the reservation back."""
    w = far_line(vehicles={"vehicle-0": "N1", "vehicle-1": "N2"})
    Recorder(w)
    v0, v1, area, p = w.agvs["vehicle-0"], w.agvs["vehicle-1"], w.areas["PA"], w.nodes["P"]
    w.fleet.send(v0, p, "rest")
    assert (area.reserved, area.available) == ((v0,), 0)
    with pytest.raises(InvalidDecision) as refused:
        w.fleet.send(v1, p, "rest")
    assert refused.value.rule == "parking_full" and area.reserved == (v0,) and not w.fleet.busy(v1)
    w.env.run()
    assert area.parked == (v0,) and [e.agv for e in w.of(ParkingEntered)] == ["vehicle-0"]
    w.fleet.send(v0, w.nodes["X"], "rest")
    w.env.run()
    assert area.parked == () and [e.agv for e in w.of(ParkingLeft)] == ["vehicle-0"]
    w.fleet.send(v1, p, "make_way")
    assert area.reserved == (v1,)
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    w.at(w.env.now + 1.0, lambda: w.fleet.assign(pallet, w.sink.positions[0], v1))
    w.env.run()
    assert [(e.agv, e.reason) for e in w.of(ParkingReleased)] == [("vehicle-1", "preempted")]
    assert area.reserved == () and area.parked == ()


def test_arrive_records_a_vehicle_that_starts_on_the_area_before_activation_only() -> None:
    w = far_line(vehicles={"vehicle-0": "P", "vehicle-1": "N1"}, activate=False)
    area, agv, other = w.areas["PA"], w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    area.arrive(agv)
    with pytest.raises(ValueError, match="already holds"):
        area.arrive(agv)
    w.env.activate()
    assert area.parked == (agv,) and w.env.initial_state is not None
    assert w.env.initial_state["PA"]["parked"] == ("vehicle-0",)
    with pytest.raises(ValueError, match="no reserved place"):
        area.arrive(other)  # after activation: a vehicle elsewhere, without a reservation
    w.fleet.send(agv, w.nodes["X"], "rest")  # its departure frees the place it started on
    w.env.run()
    assert area.parked == () and [e.agv for e in w.of(ParkingLeft)] == ["vehicle-0"]

    w = far_line(vehicles={"vehicle-0": "N1"}, activate=False)
    w.areas["PA"].arrive(w.agvs["vehicle-0"])
    with pytest.raises(ValueError, match="does not start on P"):
        w.env.activate()


def test_a_reserved_vehicle_arrives_only_on_the_node() -> None:
    w = far_line()
    area, agv = w.areas["PA"], w.agvs["vehicle-0"]
    area.reserve(agv)
    with pytest.raises(ValueError, match="already holds"):
        area.reserve(agv)
    with pytest.raises(ValueError, match="stands on N1"):
        area.arrive(agv)
    area.release(agv, "stopped")
    with pytest.raises(ValueError, match="no reserved place"):
        area.release(agv, "stopped")
    with pytest.raises(KeyError):
        area.leave(agv)
    w.env.run()
    assert [e.reason for e in w.of(ParkingReleased)] == ["stopped"]


def test_a_rest_move_is_pre_empted() -> None:
    w = far_line()
    agv, area = w.agvs["vehicle-0"], w.areas["PA"]
    w.fleet.send(agv, area, "rest")  # N1, N2, N3, P
    predicted: list[Node] = []

    def decide() -> None:
        predicted.append(w.fleet.start_node(agv))
        pallet = w.source.positions[0].pallet
        assert pallet is not None
        mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
        assert w.fleet.queue(agv) == (mission,)  # it starts where the move comes to rest
        assert area.reserved == () and area.available == 1  # the reservation goes at the decision

    w.at(2.0, decide)
    w.at(3.0, lambda: predicted.append(w.fleet.start_node(agv)))  # the stop the interrupt chose, still on its way
    w.env.run()
    assert [stop.id for stop in predicted] == ["N3", "N3"]  # passed N2 at 2 m/s: 2 m of braking reach N3 first
    (released,) = w.of(ParkingReleased)
    assert (float(released.t), released.reason) == (2.0, "preempted")
    (interrupted,) = w.of(AgvMoveInterrupted)
    (started,) = w.of(MissionStarted)
    assert (interrupted.node, interrupted.reason) == ("N3", "preempted") and float(started.t) == float(interrupted.t)
    leg = w.of(AgvRouted, agv=agv.id)[1]
    assert (leg.origin, leg.reason, float(leg.t)) == ("N3", "travel", float(started.t))
    assert not w.of(ParkingEntered)


@pytest.mark.parametrize("revoke_at", [2.0, 3.0], ids=["same-instant", "mid-move"])
def test_a_mission_revoked_before_the_interrupted_move_comes_to_rest_never_starts(revoke_at: float) -> None:
    """A mission given to a vehicle on a rest move and revoked before the vehicle has stopped (in the instant of the
    assignment, or on its way to the stop node): the move ends where it stops, the vehicle is idle there, both
    reservations go back once and nothing starts."""
    w = far_line()
    agv, area = w.agvs["vehicle-0"], w.areas["PA"]
    w.fleet.send(agv, area, "rest")
    given: list[Any] = []

    def assign() -> None:
        pallet = w.source.positions[0].pallet
        assert pallet is not None
        given.append(w.fleet.assign(pallet, w.sink.positions[0], agv))

    def revoke() -> None:
        assert w.fleet.moving(agv)  # not at rest yet
        w.fleet.revoke(given[0])

    w.at(2.0, assign)
    w.at(revoke_at, revoke)
    w.env.run()
    (mission,) = given
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert interrupted.node == "N3" and float(interrupted.t) == 7.0
    assert mission.state.value == "revoked" and not w.of(MissionStarted)
    assert agv.state is AGVState.IDLE and agv.current_node == w.nodes["N3"] and agv.queue == () and agv.mission is None
    assert w.states(agv.id)[-1] == (7.0, "UNLOADED_TRAVEL", "IDLE")
    released = [(e.position, e.exit, e.reason, float(e.t)) for e in w.of(PositionReleased)]
    assert released == [("WH-A/0", True, "revoked", revoke_at), ("WH-B/0", False, "revoked", revoke_at)]
    assert [e.reason for e in w.of(ParkingReleased)] == ["preempted"] and area.available == 1


def test_a_pallet_replaced_before_the_interrupted_move_comes_to_rest_is_the_one_carried() -> None:
    w = far_line()
    agv = w.agvs["vehicle-0"]
    w.fleet.send(agv, w.areas["PA"], "rest")
    given: list[Any] = []

    def assign() -> None:
        pallet = w.source.positions[0].pallet
        assert pallet is not None
        given.append(w.fleet.assign(pallet, w.sink.positions[0], agv))

    def replace() -> None:
        other = w.source.positions[1].pallet
        assert other is not None and w.fleet.moving(agv)
        w.fleet.replace_pallet(given[0], other)

    w.at(2.0, assign)
    w.at(3.0, replace)
    w.env.run()
    (mission,) = given
    (started,) = w.of(MissionStarted)
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert float(started.t) == float(interrupted.t) and mission.origin is w.source.positions[1]
    onto = [e for e in w.of(PalletMoved) if e.target == agv.id]
    assert [e.pallet for e in onto] == [mission.pallet.id] and mission.state.value == "concluded"
    assert w.source.positions[0].exit_reserved_by is None


def test_a_charge_during_a_make_way_move_is_pre_empted() -> None:
    w = far_line(levels={"vehicle-0": 50.0})
    agv, station = w.agvs["vehicle-0"], w.stations["CS"]
    w.fleet.send(agv, w.nodes["F4"], "make_way")
    predicted: list[Node] = []

    def decide() -> None:
        predicted.append(w.fleet.start_node(agv))
        w.fleet.charge(agv, station)
        assert station.reserved == (agv,) and w.fleet.charging(agv)

    w.at(2.0, decide)
    w.env.run()
    (interrupted,) = w.of(AgvMoveInterrupted)
    assert predicted == [w.nodes[interrupted.node]] and interrupted.node == "N3"
    leg = w.of(AgvRouted, agv=agv.id)[1]
    assert (leg.origin, leg.reason, float(leg.t)) == ("N3", "charging", float(interrupted.t))
    assert [e.agv for e in w.of(ChargingStarted)] == [agv.id]
    assert agv.battery is not None and agv.battery.level == 100.0


@pytest.mark.parametrize("granted", [False, True], ids=["decided-during-the-move", "granted-during-the-move"])
def test_a_charge_that_starts_where_a_move_came_to_rest_enters_no_state_the_vehicle_is_in(granted: bool) -> None:
    """The vehicle is in ``UNLOADED_TRAVEL`` on its move when the charge starts from where the move came to rest, and
    its travel to the station goes on in the same state: no ``agv.state_changed`` from ``UNLOADED_TRAVEL`` to
    ``UNLOADED_TRAVEL``. The charge is decided during the move, or it was queued and its place is freed during a
    make-way move of the waiting vehicle."""
    if granted:
        w = far_line(vehicles={"vehicle-0": "N1", "vehicle-1": "C"}, levels={"vehicle-0": 50.0, "vehicle-1": 90.0})
        agv, station = w.agvs["vehicle-0"], w.stations["CS"]
        w.fleet.charge(w.agvs["vehicle-1"], station)  # charged by 10.0, holds the place until it leaves
        w.at(2.0, lambda: w.fleet.charge(agv, station))  # queued, in CHARGING_WAIT
        w.at(11.0, lambda: w.fleet.send(agv, w.nodes["F4"], "make_way"))
        w.at(12.0, lambda: w.fleet.send(w.agvs["vehicle-1"], w.nodes["X"], "rest"))  # the place goes to vehicle-0
        expected = [
            (2.0, "IDLE", "CHARGING_WAIT"),
            (11.0, "CHARGING_WAIT", "UNLOADED_TRAVEL"),
            (30.0, "UNLOADED_TRAVEL", "CHARGING"),
            (110.0, "CHARGING", "IDLE"),
        ]
        stopped_at = 18.0
    else:
        w = far_line(levels={"vehicle-0": 50.0})
        agv = w.agvs["vehicle-0"]
        w.fleet.send(agv, w.nodes["F4"], "make_way")
        w.at(2.0, lambda: w.fleet.charge(agv, w.stations["CS"]))
        expected = [(0.0, "IDLE", "UNLOADED_TRAVEL"), (19.0, "UNLOADED_TRAVEL", "CHARGING"), (99.0, "CHARGING", "IDLE")]
        stopped_at = 7.0
    w.env.run()
    (interrupted,) = [e for e in w.of(AgvMoveInterrupted) if e.agv == agv.id]
    assert (float(interrupted.t), interrupted.node) == (stopped_at, "N3")
    assert w.states(agv.id) == expected
    assert all(e.state != e.previous for e in w.of(AgvStateChanged))


def test_a_give_up_of_a_rest_move_releases_with_stopped() -> None:
    w = far_line(
        vehicles={"vehicle-0": "N1", "vehicle-1": "N2"},
        agv_type=steady(length=0.0),
        controller=reserving(GiveUpOnce()),
    )
    agv, area = w.agvs["vehicle-0"], w.areas["PA"]
    w.fleet.send(agv, area, "rest")
    w.env.run()
    (released,) = w.of(ParkingReleased)
    assert (float(released.t), released.reason, released.agv) == (0.0, "stopped", agv.id)
    assert agv.current_node == w.nodes["N1"] and agv.state is AGVState.IDLE and area.available == 1


def test_a_move_that_ends_on_its_parking_target_takes_the_place_whatever_its_outcome() -> None:
    """A move whose travel ends on the area's node keeps the place, though the travel reports no arrival (here a
    stand-in travel that puts the vehicle there and answers ``GAVE_UP``); a move that ends elsewhere releases it
    (above)."""
    from simulatte.intralogistics.travel import TravelOutcome

    w = far_line(controller=lambda env, graph: FreeFlowController())
    agv, area = w.agvs["vehicle-0"], w.areas["PA"]

    def gives_up_on_the_target(goal_agv: AGV, goal: Node, **options: Any) -> Any:
        goal_agv.current_node = goal
        return TravelOutcome.GAVE_UP
        yield  # pragma: no cover

    w.fleet.executor.travels.travel = gives_up_on_the_target  # type: ignore[method-assign]
    w.fleet.send(agv, area, "rest")
    w.env.run()
    assert area.parked == (agv,) and w.of(ParkingReleased) == []
    assert [e.agv for e in w.of(ParkingEntered)] == [agv.id] and agv.state is AGVState.IDLE


def test_send_to_a_moving_vehicle_is_refused() -> None:
    w = far_line()
    agv = w.agvs["vehicle-0"]
    w.fleet.send(agv, w.areas["PA"], "rest")
    refused: list[str] = []

    def again() -> None:
        with pytest.raises(InvalidDecision) as error:
            w.fleet.send(agv, w.nodes["X"], "make_way")
        refused.append(error.value.rule)

    w.at(1.0, again)
    w.env.run()
    assert refused == ["vehicle_busy"] and w.areas["PA"].parked == (agv,)


def test_a_place_is_held_until_the_vehicle_leaves() -> None:
    w = far_line(levels={"vehicle-0": 50.0})
    agv, station = w.agvs["vehicle-0"], w.stations["CS"]
    refused: list[str] = []

    def after_charge(trigger: StrEnum, subject: Any) -> None:
        if trigger is Trigger.VEHICLE_IDLE and subject is agv and agv.current_node == station.node:
            pallet = w.source.positions[0].pallet
            assert pallet is not None
            with pytest.raises(InvalidDecision) as error:
                w.fleet.assign(pallet, w.sink.positions[0], agv)
            refused.append(error.value.rule)
            assert station.occupants == (agv,) and w.fleet.charging(agv)  # the level is reached, the place held
            w.fleet.send(agv, w.nodes["X"], "rest")

    Recorder(w, after_charge)
    w.fleet.charge(agv, station)
    assert w.fleet.charging(agv) and w.fleet.busy(agv) and use(station) == StationUse(0, 1, 0, 1)
    w.env.run()
    (reserved,) = w.of(ChargingReserved)
    (started,) = w.of(ChargingStarted)
    (ended,) = w.of(ChargingEnded)
    (left,) = w.of(ChargingLeft)
    arrival = next(e for e in w.of(AgvMoveStarted, agv=agv.id) if e.to_node == "C")
    departure = next(e for e in w.of(AgvMoveStarted, agv=agv.id) if e.from_node == "C")
    assert (float(reserved.t), reserved.from_queue) == (0.0, False)
    assert float(started.t) == float(arrival.t_end)
    level = w.of(AgvMoveEnded, agv=agv.id, node="C")[0].battery  # 50 less the 10 m to the station
    assert float(ended.t) == float(started.t) + 100.0 - level == float(started.t) + 60.0  # one unit per unit of time
    assert float(left.t) == float(departure.t) == float(ended.t)
    assert refused == ["vehicle_charging"]
    assert not w.fleet.charging(agv) and use(station) == StationUse(0, 0, 0, 1)
    assert agv.state_durations[AGVState.CHARGING] == 60.0


def queued_world(n: int = 3, idle_power: float = 0.0) -> tuple[FleetWorld, list[AGV]]:
    """`n` vehicles on ``N1`` with levels 50, 60, 70, ...; each one charged is sent to ``X`` by the recording
    coordinator when its charge ends."""
    w = far_line(
        vehicles={f"vehicle-{i}": "N1" for i in range(n)},
        levels={f"vehicle-{i}": 50.0 + 10.0 * i for i in range(n)},
        agv_type=steady(idle_power=idle_power),
    )
    agvs = list(w.agvs.values())
    station = w.stations["CS"]

    def away(trigger: StrEnum, subject: Any) -> None:
        if trigger is Trigger.VEHICLE_IDLE and isinstance(subject, AGV) and subject.current_node == station.node:
            w.fleet.send(subject, w.nodes["X"], "rest")

    Recorder(w, away)
    for agv in agvs:
        w.fleet.charge(agv, station)
    return w, agvs


def test_the_queue_is_first_in_first_out() -> None:
    w, (a, b, c) = queued_world()
    station = w.stations["CS"]
    assert station.reserved == (a,) and station.queue == (b, c) and use(station) == StationUse(0, 1, 2, 1)
    assert (b.state, c.state) == (AGVState.CHARGING_WAIT, AGVState.CHARGING_WAIT)
    assert [e.agv for e in w.of(ChargingRequested)] == [b.id, c.id]
    w.env.run()
    granted = [(e.agv, float(e.t)) for e in w.of(ChargingReserved) if e.from_queue]
    left = [(e.agv, float(e.t)) for e in w.of(ChargingLeft)]
    assert [agv for agv, _ in granted] == [b.id, c.id]
    assert [time for _, time in granted] == [time for _, time in left[:2]]  # at each departure
    assert [e.agv for e in w.of(ChargingStarted)] == [a.id, b.id, c.id]
    assert use(station) == StationUse(0, 0, 0, 1)


def test_charge_to_a_queued_vehicle_is_refused() -> None:
    w, (_, b, _) = queued_world()
    with pytest.raises(InvalidDecision) as error:
        w.fleet.charge(b, w.stations["CS"])
    assert error.value.rule == "vehicle_charging"
    with pytest.raises(InvalidDecision) as error:
        w.fleet.send(b, w.stations["CS"], "charging")  # a queued vehicle moves to rest or out of the way only
    assert error.value.rule == "vehicle_busy"


def test_idle_power_drains_while_queued_to_charge() -> None:
    w, (a, b) = queued_world(2, idle_power=0.5)
    readings: list[tuple[float, float | None, float | None]] = []

    def read() -> None:
        assert b.battery is not None
        readings.append((w.env.now, b.battery.level, b.battery_level_now()))

    for time in (10.0, 20.0):
        w.at(time, read)
    w.env.run()
    # queued away from the station in CHARGING_WAIT: the level now drops by idle_power per unit of time, accounted at
    # its next event, the start of its travel when the place is granted
    assert readings == [(10.0, 60.0, 60.0 - 0.5 * 10.0), (20.0, 60.0, 60.0 - 0.5 * 20.0)]
    (granted,) = [float(e.t) for e in w.of(ChargingReserved) if e.from_queue]
    first = w.of(AgvBatteryChanged, agv=b.id)[0]
    assert (float(first.t), first.battery) == (granted, 60.0 - 0.5 * granted)
    # nothing drains in CHARGING: the level the charge started from rises to the full level at its end
    (started,) = [float(e.t) for e in w.of(ChargingStarted, agv=b.id)]
    (ended,) = [float(e.t) for e in w.of(ChargingEnded, agv=b.id)]
    level = w.of(AgvMoveEnded, agv=b.id, node="C")[0].battery  # the level on arrival at the station
    assert ended - started == 100.0 - level
    assert w.of(AgvBatteryChanged, agv=b.id)[-1].battery == 100.0


def test_a_charged_vehicle_starts_its_queued_mission_and_its_departure_serves_the_queue() -> None:
    """A vehicle whose charge ended and that has not left the station is refused a new mission and starts its queued
    one; its departure gives the place to the oldest request at the same instant, interrupting that vehicle's rest move
    at the stop node the fleet predicted."""
    w = far_line(vehicles={"vehicle-0": "WH_A_OUT", "vehicle-1": "N1"}, levels={"vehicle-0": 95.0, "vehicle-1": 90.0})
    a, b = w.agvs["vehicle-0"], w.agvs["vehicle-1"]
    station = w.stations["CS"]
    log: list[Any] = []

    def react(trigger: StrEnum, subject: Any) -> None:
        if trigger is Trigger.VEHICLE_READY and subject is a and a.current_node == station.node:
            second = w.source.positions[1].pallet
            assert second is not None
            with pytest.raises(InvalidDecision) as error:
                w.fleet.assign(second, w.sink.positions[1], a)
            log.append(("refused", error.value.rule))
            w.fleet.executor.start(a.queue[0])  # the coordinator starts a ready vehicle
        elif trigger is Trigger.PLACE_FREED and subject is station:
            log.append(("predicted", w.fleet.start_node(b).id, w.env.now))

    recorder = Recorder(w, react)
    first = w.source.positions[0].pallet
    assert first is not None
    mission = w.fleet.assign(first, w.sink.positions[0], a)
    assert w.fleet.queue(a) == (mission,) and recorder.raised[-1][1:] == (Trigger.VEHICLE_READY, a)  # ready
    w.fleet.charge(a, station)  # a charge before the queued mission keeps it confirmed
    w.fleet.charge(b, station)  # queued: the only place is reserved for a
    w.fleet.send(b, w.areas["FAR"], "rest")  # a queued vehicle standing still may be sent to rest
    w.env.run()
    (a_ended,) = w.of(ChargingEnded, agv=a.id)
    (started,) = w.of(MissionStarted)
    assert (started.mission, float(started.t)) == (mission.id, float(a_ended.t))
    assert log[0] == ("refused", "vehicle_charging")
    departure = next(e for e in w.of(AgvMoveStarted, agv=a.id) if e.from_node == "C")
    (left,) = w.of(ChargingLeft, agv=a.id)
    (granted,) = [e for e in w.of(ChargingReserved) if e.from_queue]
    (released,) = w.of(ParkingReleased)
    assert float(departure.t) == float(left.t) == float(granted.t) == float(released.t) == float(a_ended.t)
    assert (granted.agv, released.agv, released.reason) == (b.id, b.id, "preempted")
    (interrupted,) = w.of(AgvMoveInterrupted, agv=b.id)
    assert log[1] == ("predicted", interrupted.node, float(departure.t)) and interrupted.node not in ("N1", "F5")
    leg = [e for e in w.of(AgvRouted, agv=b.id) if e.reason == "charging"]
    assert [(e.origin, float(e.t)) for e in leg] == [(interrupted.node, float(interrupted.t))]
    assert mission.concluded_at is not None and [e.agv for e in w.of(ChargingStarted)] == [a.id, b.id]


def test_a_full_station_queues_a_charge_and_a_full_parking_area_refuses_a_move() -> None:
    """A station and a parking area of one place each, both taken; a second vehicle's charge records a request and waits
    in ``CHARGING_WAIT``, with no place beyond capacity; a third vehicle's move to the area is refused; the charged
    vehicle keeps its place until it leaves, and then the request gets it."""
    w = far_line(
        vehicles={"charger": "N1", "waiter": "N2", "parker": "P", "mover": "X"},
        levels={"charger": 50.0, "waiter": 50.0},
        activate=False,
    )
    charger, waiter, parker, mover = (w.agvs[name] for name in ("charger", "waiter", "parker", "mover"))
    station, area = w.stations["CS"], w.areas["PA"]
    area.arrive(parker)
    w.env.activate()
    w.fleet.charge(charger, station)
    w.fleet.charge(waiter, station)
    assert use(station) == StationUse(0, 1, 1, 1) and waiter.state is AGVState.CHARGING_WAIT
    with pytest.raises(InvalidDecision) as error:
        w.fleet.send(mover, area, "rest")
    assert error.value.rule == "parking_full"
    w.env.run()
    assert station.occupants == (charger,) and station.queue == (waiter,) and charger.state is AGVState.IDLE
    assert use(station) == StationUse(1, 0, 1, 1)  # the level is reached; the place is held
    w.fleet.send(charger, w.nodes["N1"], "rest")
    w.env.run()
    assert [e.agv for e in w.of(ChargingStarted)] == [charger.id, waiter.id]
    assert station.occupants == (waiter,) and station.queue == ()


def busy_day(observed: bool) -> FleetWorld:
    """A parking, a charging queue, a pre-empted rest move and a revoked queued mission, with or without subscribers."""
    w = far_line(
        vehicles={"vehicle-0": "N1", "vehicle-1": "N1", "vehicle-2": "N1"},
        levels={"vehicle-1": 50.0, "vehicle-2": 60.0},
        observed=observed,
    )
    a, b, c = w.agvs["vehicle-0"], w.agvs["vehicle-1"], w.agvs["vehicle-2"]
    station = w.stations["CS"]
    w.fleet.send(a, w.areas["PA"], "rest")
    w.fleet.charge(b, station)
    w.fleet.charge(c, station)

    def mission() -> None:
        first, second = (position.pallet for position in w.source.positions)
        assert first is not None and second is not None
        given = w.fleet.assign(first, w.sink.positions[0], a)  # pre-empts the move to FAR
        w.fleet.revoke(w.fleet.assign(second, w.sink.positions[1], a, after=given))

    w.at(12.0, lambda: w.fleet.send(a, w.areas["FAR"], "rest"))
    w.at(13.0, mission)
    w.at(150.0, lambda: w.fleet.send(b, w.nodes["X"], "rest"))  # charged long since: its place goes to c
    w.env.run()
    return w


def test_without_subscribers_the_places_end_in_the_same_state() -> None:
    observed, bare = busy_day(True), busy_day(False)
    assert bare.env.entities.snapshot() == observed.env.entities.snapshot()
    assert bare.env.now == observed.env.now
    assert [e.reason for e in observed.of(ParkingReleased)] == ["preempted"]
    assert [e.agv for e in observed.of(ChargingStarted)] == ["vehicle-1", "vehicle-2"]


def test_the_places_refuse_what_they_cannot_hold() -> None:
    w = far_line(vehicles={"vehicle-0": "P", "vehicle-1": "P", "vehicle-2": "N1"}, activate=False)
    area = w.areas["PA"]
    area.arrive(w.agvs["vehicle-0"])
    with pytest.raises(ValueError, match="no place is available"):
        area.arrive(w.agvs["vehicle-1"])
    with pytest.raises(ValueError, match="no place is available"):
        area.reserve(w.agvs["vehicle-2"])
    w.env.activate()
    station, (a, b, c) = w.stations["CS"], (w.agvs[name] for name in ("vehicle-0", "vehicle-1", "vehicle-2"))
    with pytest.raises(ValueError, match="reserve it"):
        station.request(a)
    with pytest.raises(ValueError, match="no reserved place"):
        station.arrive(a)
    station.reserve(a)
    for refused in (lambda: station.reserve(a), lambda: station.request(a)):
        with pytest.raises(ValueError, match="already holds"):
            refused()
    with pytest.raises(ValueError, match="no place is available"):
        station.reserve(b)
    station.request(b)
    with pytest.raises(ValueError, match="occupies no place"):
        station.leave(a)
    with pytest.raises(ValueError, match="occupies no place here: reserve one and arrive before recharging"):
        next(station.recharge(a))  # reserved, not arrived: a recharge happens on a place only
    station.arrive(a)
    assert station.leave(a) is b and station.reserved == (b,) and station.queue == ()
    assert use(station) == StationUse(0, 1, 0, 1)
    del c


def test_two_vehicles_may_start_on_one_area() -> None:
    w = line_world(
        vehicles={"vehicle-0": "X", "vehicle-1": "X"},
        sides=[("X", 5.0, 5.0, "N1")],
        areas={"LOT": ("X", 2)},
        activate=False,
    )
    area, (a, b) = w.areas["LOT"], (w.agvs["vehicle-0"], w.agvs["vehicle-1"])
    area.arrive(a)
    area.arrive(b)
    w.env.activate()
    assert area.parked == (a, b) and area.available == 0
    w.fleet.send(b, w.nodes["N3"], "rest")
    w.env.run()
    assert area.parked == (a,) and [e.agv for e in w.of(ParkingLeft)] == [b.id]
