"""Traffic, charging and parking events (spec §6.4, S6): every mutation of ``node``, ``charging_station`` and
``parking_area`` state has an event.

Mutation sites (``traffic.py``, ``charging.py``, ``parking.py``, ``_resources.py``) and the event
whose deltas carry each. ``NotifyingResource`` and ``NotifyingContainer`` (``_resources.py``) call their owner from
SimPy's ``_do_put``/``_do_get``, where SimPy changes ``users`` and ``level``: a request or a get that had to wait is
completed there, in the callback of a later release or put, before the waiting process resumes.

``node`` state

===========  ===========================================================================  =========================
field        site                                                                         event
===========  ===========================================================================  =========================
x, y         ``NodeBinding.__init__``; never changed                                      entity.created
agvs         ``AGV.__init__`` at a bound node, ``current_node`` setter, ``_end_segment``  agv.placed, agv.move_ended
             (Task 15, ``test_fleet_events.py``)
reserved_by  ``ReservationController.place``: initial placement (activation initializer)  traffic.reserved
reserved_by  ``ReservationController`` grant of a claim (``_take``)                        traffic.reserved
reserved_by  ``ReservationController.release`` / ``retain`` (``_drop``)                    traffic.released
===========  ===========================================================================  =========================

``FreeFlowController`` reserves nothing: ``reserved_by`` stays empty and several AGVs share a node's ``agvs``. The
controller's own tests (``test_reservation.py``, ``test_deadlock.py``) cover segments and zones.

``charging_station`` state

============  ==========================================================================  ===========================
field         site                                                                        event
============  ==========================================================================  ===========================
slots_in_use  ``arrive``: a fleet's vehicle takes its reserved place                       charging.started
slots_in_use  ``leave``: a fleet's vehicle leaves the station's node                         charging.left
slots_in_use  ``_slots._do_put``: the ``_SlotRequest`` of ``swap`` granted                  charging.started
slots_in_use  ``_slots._do_get``: the ``finally`` of ``swap`` releases it, after its         charging.left
              ``charging.ended``, which carries no delta
swap_pool     ``_swap_pool._do_get``: ``swap`` takes a battery (at once or after a        charging.pool_changed
              replenishment)
swap_pool     ``_swap_pool._do_put``: ``_replenish_pool`` returns it                      charging.pool_changed
============  ==========================================================================  ===========================

The AGV's ``battery`` set by ``recharge`` and ``swap`` is carried by ``agv.battery_changed`` (Task 15).

``parking_area`` state

======  ===============================================================================  ===========================
field   site                                                                             event
======  ===============================================================================  ===========================
parked  ``arrive``: the reserved vehicle takes its place                                parking.entered
parked  ``leave``: ``_agv_requests.pop(agv)``                                            parking.left
======  ===============================================================================  ===========================

Waits (no state): ``traffic.wait_started`` when a travel stops on a pending claim, ``traffic.wait_ended`` when the
claim is granted, a reaction is staged or the request is withdrawn (``test_travel.py``, ``test_deadlock.py``).
"""

from __future__ import annotations

import dataclasses
import random
import runpy
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import pytest
import simpy

from simulatte.environment import Environment
from simulatte.events import DomainEvent
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    ChargingEnded,
    ChargingLeft,
    ChargingPoolChanged,
    ChargingStarted,
    TrafficReleased,
    TrafficReserved,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import MissionState
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import NearestIdle, NearestParking, ThresholdThenFull
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import FreeFlowController

from tests.intralogistics.test_entities import SKU_A, _agv_type, _line_graph
from tests.intralogistics.traffic_support import FullReplay, World, declare

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"

TRAFFIC = (TrafficReserved, TrafficReleased, TrafficWaitStarted, TrafficWaitEnded)


def _line(env: Environment) -> World:
    """The line OUT - C1 - C2 - IN of ``test_entities._line_graph``, declared on the layout of `env`."""
    return declare(env, _line_graph()[1])


# --- traffic -----------------------------------------------------------------------------------------------


def _sized(length: float) -> AGVType:
    return dataclasses.replace(_agv_type(), length=length)


def test_node_capacity_two_reservations() -> None:
    env = Environment(debug=True)
    replay = FullReplay(env)
    world = _line(env)
    controller = ReservationController(env=env, graph=world.graph, node_capacity=2)
    kind = _sized(0.0)
    a, b = (AGV(env=env, agv_type=kind, agv_id=name, initial_node=world.ref("C1")) for name in ("A", "B"))
    c = AGV(env=env, agv_type=kind, agv_id="C", initial_node=world.ref("OUT"))
    fleet = Fleet(env=env, graph=world.graph, vehicles=[a, b, c], traffic_controller=controller)
    env.activate()
    c1, c2 = world.node("C1"), world.node("C2")
    with pytest.raises(RuntimeError, match="fully reserved"):
        controller.place(c, c1)  # capacity two: A and B hold C1

    def travel(agv: AGV, goal: Node, delay: float) -> Any:
        yield env.timeout(delay)
        yield from fleet.executor.travels.travel(agv, goal, loaded=False)

    env.process(travel(c, c1, 0.0))
    env.process(travel(a, c2, 2.0))
    env.run()

    seen = [
        (e.t, e.type_name, e.agv, getattr(e, "resources", None), getattr(e, "reason", None))
        for e in replay.of(*TRAFFIC)
    ]
    assert seen == [
        (0, "traffic.reserved", "A", ("C1",), None),
        (0, "traffic.reserved", "B", ("C1",), None),
        (0, "traffic.reserved", "C", ("OUT",), None),
        (0, "traffic.wait_started", "C", ("C1~OUT", "C1"), "occupied"),
        (2, "traffic.reserved", "A", ("C1~C2", "C2"), None),
        (2, "traffic.released", "A", ("C1",), None),  # extent 0: C1 goes as A leaves it
        (2, "traffic.wait_ended", "C", None, "granted"),
        (2, "traffic.reserved", "C", ("C1~OUT", "C1"), None),
        (2, "traffic.released", "C", ("OUT",), None),
        (6.5, "traffic.released", "A", ("C1~C2",), None),
        (6.5, "traffic.released", "C", ("C1~OUT",), None),
    ]
    reserved = [e for e in replay.of(TrafficReserved) if "C1" in e.resources]
    assert [e.deltas.ops[-1] for e in reserved] == [
        ("insert", "C1", "reserved_by", 0, "A"),
        ("insert", "C1", "reserved_by", 1, "B"),
        ("insert", "C1", "reserved_by", 1, "C"),
    ]
    assert replay.state["C1"]["reserved_by"] == ("B", "C")


def test_free_traffic_multiple_agvs_on_node() -> None:
    env = Environment(debug=True)
    replay = FullReplay(env)
    world = _line(env)
    wh_a = Buffer(env=env, name="WH-A", node=world.ref("OUT"), capacity=3, source=[SKU_A], pick_time=1.0, put_time=1.0)
    wh_b = Buffer(env=env, name="WH-B", node=world.ref("IN"), capacity=3, pick_time=1.0, put_time=1.0)
    kind = _agv_type()
    agvs = [AGV(env=env, agv_type=kind, initial_node=world.ref("C1")) for _ in range(3)]
    fleet = Fleet(env=env, graph=world.graph, vehicles=agvs, traffic_controller=None)
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle()))
    assert isinstance(fleet.traffic_controller, FreeFlowController)
    shared: list[int] = []  # after each event: the most AGVs on one node (replay is subscribed first)
    env.bus.subscribe(
        lambda e: shared.append(
            max((len(f["agvs"]) for f in replay.state.values() if f["$kind"] == "node"), default=0)
        ),
        "*",
    )
    for position in wh_a.positions:
        assert position.pallet is not None
        coordinator.request(position.pallet, wh_b)
    env.run()

    assert env.initial_state["C1"]["agvs"] == tuple(agv.id for agv in agvs)
    assert all(fields.get("reserved_by", ()) == () for fields in replay.state.values())
    assert replay.of(*TRAFFIC) == []
    assert shared[-1] == 3  # all three delivered to IN: one node, three AGVs
    assert sorted(replay.state["IN"]["agvs"]) == sorted(agv.id for agv in agvs)
    assert len(replay.state["WH-B"]["pallets"]) == 3


def test_a_blocked_travel_waits_and_reports_the_idle_blocker() -> None:
    """A traveler blocked by an idle AGV waits (no failed mission, spec §8.4), is reviewed once after 30 and reported
    stuck; nothing else is scheduled, so the run ends."""
    env = Environment(debug=True)
    replay = FullReplay(env)
    start, choke, end = Node("START", 0.0, 0.0), Node("CHOKE", 5.0, 0.0), Node("END", 10.0, 0.0)
    world = declare(env, LayoutGraph([start, choke, end], [Arc(start, choke), Arc(choke, end)]))
    controller = ReservationController(env=env, graph=world.graph)
    kind = _sized(1.0)
    blocker = AGV(env=env, agv_type=kind, agv_id="blocker", initial_node=world.ref("CHOKE"))
    traveler = AGV(env=env, agv_type=kind, agv_id="traveler", initial_node=world.ref("START"))
    wh_a = Buffer(env=env, name="WH-S", node=world.ref("START"), capacity=2, source=[SKU_A], pick_time=1.0)
    wh_b = Buffer(env=env, name="WH-E", node=world.ref("END"), capacity=2, sink=True, put_time=1.0)
    fleet = Fleet(env=env, graph=world.graph, vehicles=[traveler, blocker], traffic_controller=controller)
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle()))
    pallet = wh_a.available(SKU_A)
    assert pallet is not None
    coordinator.request(pallet, wh_b)
    env.run()

    assert env.now == 32.0
    mission = fleet.current(traveler)
    assert mission is not None and mission.state is MissionState.LOADED_TRAVEL
    seen = [(e.t, e.type_name, e.agv, e.node, e.reason) for e in replay.of(TrafficWaitStarted, TrafficWaitEnded)]
    assert seen == [(2.0, "traffic.wait_started", "traveler", "CHOKE", "occupied")]  # loaded at 2: pick 1, load 1
    (stuck,) = replay.of(TrafficWaitStuck)
    assert (stuck.t, stuck.agv, dict(stuck.blockers)) == (32.0, "traveler", {"blocker": "IDLE"})
    assert replay.state["CHOKE"]["reserved_by"] == ("blocker",)
    assert replay.state["START"]["reserved_by"] == ("traveler",)


# --- charging ----------------------------------------------------------------------------------------------


def _drained(env: Environment, name: str, level: float) -> AGV:
    agv = AGV(env=env, agv_type=_agv_type(), agv_id=name)
    agv.battery.level = level  # a user write: before the replay starts
    return agv


def test_swap_updates_pool_and_battery() -> None:
    env = Environment(debug=True)
    world = _line(env)
    station = ChargingStation(
        env=env,
        name="CS",
        node=world.ref("OUT"),
        n_slots=2,
        supports_swap=True,
        swap_pool_size=1,
        swap_time=1.0,
        swap_recharge_time=10.0,
    )
    first, second = _drained(env, "A", 100.0), _drained(env, "B", 200.0)
    replay = FullReplay(env, from_snapshot=True)
    env.process(station.swap(first))
    env.process(station.swap(second))  # waits for the pool
    env.run()

    seen = [
        (e.t, e.type_name, getattr(e, "agv", None), getattr(e, "mode", None), getattr(e, "swap_pool", None))
        for e in replay.of(ChargingStarted, ChargingEnded, ChargingLeft, ChargingPoolChanged, AgvBatteryChanged)
    ]
    assert seen == [
        (0, "charging.started", "A", "swap", None),
        (0, "charging.started", "B", "swap", None),
        (0, "charging.pool_changed", None, None, 0.0),  # taken by A; B waits for the pool
        (1, "agv.battery_changed", "A", None, None),
        (1, "charging.ended", "A", "swap", None),
        (1, "charging.left", "A", None, None),  # the slot freed
        (11, "charging.pool_changed", None, None, 1.0),  # replenished
        (11, "charging.pool_changed", None, None, 0.0),  # taken by B, before B resumes
        (12, "agv.battery_changed", "B", None, None),
        (12, "charging.ended", "B", "swap", None),
        (12, "charging.left", "B", None, None),
        (22, "charging.pool_changed", None, None, 1.0),
    ]
    in_use = [e.deltas.ops for e in replay.of(ChargingStarted, ChargingLeft)]
    assert in_use == [(("set", "CS", "slots_in_use", n),) for n in (1, 2, 1, 0)]
    assert all(e.deltas.ops == () for e in replay.of(ChargingEnded))
    assert replay.state["A"]["battery"] == replay.state["B"]["battery"] == 1000.0
    assert replay.state["CS"]["swap_pool"] == 1.0 and replay.state["CS"]["slots_in_use"] == 0
    assert station.total_swaps == 2


def test_a_slot_request_withdrawn_while_waiting_and_a_loose_container_report_nothing() -> None:
    """The two cases of 0.18.0's warehouse tests that are the resources' own, restated on a station's: a request of the
    slots interrupted while it waits leaves its ``with`` block, and SimPy releases a request that holds no slot, which
    changes nothing and emits nothing; a container made with ``type(container)(env, ...)`` has no owner and emits
    nothing."""
    env = Environment(debug=True)
    world = _line(env)
    station = ChargingStation(
        env=env, name="CS", node=world.ref("OUT"), n_slots=1, supports_swap=True, swap_pool_size=1, swap_time=2.0
    )
    agv = _drained(env, "A", 100.0)
    replay = FullReplay(env, from_snapshot=True)

    def wait() -> Any:
        try:
            with station._slots.request() as request:
                yield request
        except simpy.Interrupt:
            pass

    env.process(station.swap(agv))  # holds the only slot from 0 to 2
    waiting = env.process(wait())
    env.run(until=1.0)
    waiting.interrupt()
    env.run()
    seen = [(e.t, e.type_name) for e in replay.of(ChargingStarted, ChargingEnded, ChargingLeft)]
    assert seen == [(0, "charging.started"), (2, "charging.ended"), (2, "charging.left")]
    assert station._slots.count == 0 and replay.state["CS"]["slots_in_use"] == 0

    pool = station._swap_pool
    assert pool is not None
    changes: list[DomainEvent] = []
    env.bus.subscribe(changes.append, (ChargingPoolChanged,))
    loose = type(pool)(env=env, capacity=10, init=5)
    loose.get(2)
    loose.put(4)
    env.run()
    assert loose.level == 7 and changes == []


def test_recharge_slots_and_interruption() -> None:
    """Three vehicles charge in turn on the one place of a station: the first reserves it, the others' requests are
    queued, and each charged (or interrupted) vehicle leaves, which gives the place to the oldest request."""
    env = Environment(debug=True)
    world = _line(env)
    station = ChargingStation(
        env=env,
        name="CS",
        node=world.ref("OUT"),
        n_slots=1,
        recharge_time=lambda level, target: (target - level) / 100.0,
    )
    agvs = [_drained(env, name, 500.0) for name in ("A", "B", "C")]
    replay = FullReplay(env, from_snapshot=True)
    procs: dict[str, Any] = {}

    def charge(agv: AGV) -> Any:
        station.arrive(agv)
        try:
            yield from station.recharge(agv)
        except simpy.Interrupt:
            pass
        granted = station.leave(agv)
        if granted is not None:
            procs[granted.id] = env.process(charge(granted))

    def start() -> Any:
        station.reserve(agvs[0])
        procs["A"] = env.process(charge(agvs[0]))
        for agv in agvs[1:]:
            station.request(agv)
        yield env.timeout(0)

    env.process(start())
    env.run(until=6.0)
    procs["B"].interrupt("breakdown")  # B charges from 5 to 10: it leaves early
    env.run()

    seen = [
        (e.t, e.type_name, e.agv) for e in replay.of(ChargingStarted, ChargingEnded, ChargingLeft, AgvBatteryChanged)
    ]
    assert seen == [
        (0, "charging.started", "A"),
        (5, "agv.battery_changed", "A"),
        (5, "charging.ended", "A"),
        (5, "charging.left", "A"),
        (5, "charging.started", "B"),
        (6, "charging.left", "B"),  # interrupted: its charge did not end
        (6, "charging.started", "C"),
        (11, "agv.battery_changed", "C"),
        (11, "charging.ended", "C"),
        (11, "charging.left", "C"),
    ]
    assert {e.mode for e in replay.of(ChargingStarted, ChargingEnded)} == {"recharge"}
    assert replay.state["B"]["battery"] == 500.0 and replay.state["CS"]["slots_in_use"] == 0
    assert replay.of(ChargingPoolChanged) == []


# --- replay over full systems ------------------------------------------------------------------------------


def _run_advanced_example(monkeypatch: pytest.MonkeyPatch) -> FullReplay:
    """Run ``examples/intralogistics_advanced.py`` unchanged, with its environment in debug mode and replayed."""
    plotting = find_spec("matplotlib") is not None
    if plotting:
        import matplotlib.pyplot

    import simulatte.environment

    replays: list[FullReplay] = []

    class Checked(Environment):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, debug=True, **kwargs)
            replays.append(FullReplay(self))

    if plotting:
        monkeypatch.setattr(matplotlib.pyplot, "show", lambda: None)
    monkeypatch.setattr(simulatte.environment, "Environment", Checked)
    example_globals = runpy.run_path(
        str(EXAMPLES / "intralogistics_advanced.py"), run_name="__main__" if plotting else "__headless__"
    )
    if not plotting:
        example_globals["main"](plot=False)
    (replay,) = replays
    return replay


def _run_congested(monkeypatch: pytest.MonkeyPatch) -> FullReplay:
    """A grid with node capacity two, contended buffers, recharges at two stations, parking and cancelled requests,
    decided by the stock slots."""
    env = Environment(seed=11, debug=True)
    replay = FullReplay(env)
    rng = random.Random(7)
    grid = {(i, j): Node(f"N{i}{j}", 10.0 * i, 10.0 * j) for i in range(3) for j in range(3)}
    arcs = [Arc(grid[i, j], grid[i + 1, j]) for i in range(2) for j in range(3)]
    arcs += [Arc(grid[i, j], grid[i, j + 1]) for i in range(3) for j in range(2)]
    world = declare(env, LayoutGraph(grid.values(), arcs))

    def buffer(name: str, node: Node, capacity: int, **kind: Any) -> Buffer:
        return Buffer(
            env=env, name=name, node=world.ref(node.id), capacity=capacity, pick_time=4.0, put_time=3.0, **kind
        )

    source = buffer("SRC", grid[0, 0], 12, source=[SKU_A])
    sink = buffer("SNK", grid[2, 2], 1, sink=True)
    store = buffer("BUF", grid[2, 0], 8, initial={SKU_A: 4})
    agv_type = AGVType(
        name="small",
        speed_profile=TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0),
        battery_capacity=200.0,
        depletion_fn=lambda distance, load, speed: distance * 0.5,
        load_time=2.0,
        unload_time=2.0,
        length=1.0,
    )
    starts = [grid[1, 1], grid[0, 2], grid[1, 0], grid[2, 1]]
    agvs = [
        AGV(env=env, agv_type=agv_type, agv_id=f"V{k}", initial_node=world.ref(node.id))
        for k, node in enumerate(starts)
    ]
    swap = ChargingStation(
        env=env,
        name="SWAP",
        node=world.ref(grid[0, 1].id),
        n_slots=1,
        supports_swap=True,
        swap_pool_size=1,
        swap_time=2.0,
        swap_recharge_time=40.0,
    )
    plug = ChargingStation(env=env, name="PLUG", node=world.ref(grid[1, 2].id), n_slots=1)
    area = ParkingArea(env=env, name="LOT", node=world.ref(grid[0, 2].id), capacity=1)
    controller = ReservationController(env=env, graph=world.graph, node_capacity=2)
    fleet = Fleet(
        env=env,
        graph=world.graph,
        vehicles=agvs,
        charging_stations=[plug, swap],
        parking_areas=[area],
        traffic_controller=controller,
    )
    coordinator = Coordinator(
        env=env,
        fleets=[fleet],
        controller=Controller(charging=ThresholdThenFull(threshold=0.4), dispatch=NearestIdle(), rest=NearestParking()),
    )

    def orders() -> Any:
        while True:
            yield env.timeout(rng.uniform(3.0, 9.0))
            origin, destination = rng.choice([(source, sink), (store, sink), (source, store)])
            cancel = rng.random() < 0.1
            pallet = origin.available(SKU_A)
            if pallet is None:
                continue
            request = coordinator.request(pallet, destination)
            if cancel and request.open:
                coordinator.cancel(request)

    env.process(orders())
    env.run(until=1000.0)
    return replay


@pytest.mark.parametrize("scenario", [_run_advanced_example, _run_congested], ids=["advanced_example", "congested"])
def test_replay_equals_live_full_registry_fleet_example(scenario: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    replay = scenario(monkeypatch)  # FullReplay asserted every entity of every kind after every event

    types = {event.type_name for event in replay.events}
    expected = {"charging.started", "charging.ended", "agv.battery_changed", "agv.move_ended"}
    if scenario is _run_congested:
        expected |= {
            "pallet.moved",
            "mission.concluded",
            "request.closed",
            "traffic.reserved",
            "traffic.released",
            "traffic.wait_started",
            "traffic.wait_ended",
            "parking.entered",
            "parking.left",
        }
    else:  # the example on buffers: pallets, missions and requests
        expected |= {"pallet.moved", "mission.concluded", "request.closed", "parking.entered", "parking.left"}
    assert expected <= types, expected - types
    assert replay.seeded is not None and replay.seeded == replay.state
    assert len(replay.events) > 1000


@pytest.mark.parametrize(
    ("mode", "phase"), [("swap", "queued"), ("swap", "granted"), ("swap", "active"), ("recharge", "active")]
)
def test_charging_interruption_replays_resource_cleanup(mode: str, phase: str) -> None:
    """An interrupted swap cancels its wait or frees its slot; an interrupted recharge, on a place, frees it when the
    vehicle leaves. A recharge has no slot wait to interrupt."""
    env = Environment(debug=True)
    world = _line(env)
    station = ChargingStation(
        env=env,
        name="CS",
        node=world.ref("OUT"),
        n_slots=1,
        recharge_time=10.0,
        supports_swap=True,
        swap_pool_size=1,
        swap_time=10.0,
    )
    holder, waiter = (_drained(env, name, 500.0) for name in ("H", "W"))
    replay = FullReplay(env, from_snapshot=True)

    def on_place(agv: AGV) -> AGV:
        station.reserve(agv)
        station.arrive(agv)
        return agv

    def attempt() -> Any:
        try:
            if mode == "recharge":
                yield from station.recharge(on_place(waiter))
            else:
                yield from station.swap(waiter)
        except simpy.Interrupt:
            if mode == "recharge":
                station.leave(waiter)

    def recharge_and_leave(agv: AGV) -> Any:
        yield from station.recharge(on_place(agv))
        station.leave(agv)

    if phase == "queued":
        env.process(recharge_and_leave(holder))
    process = env.process(attempt())
    env.activate()
    if phase == "granted":
        env.step()
    else:
        env.run(until=1.0)
    process.interrupt("breakdown")
    env.run()
    started = [event.agv for event in replay.of(ChargingStarted)]
    ended = [event.agv for event in replay.of(ChargingEnded)]
    left = [event.agv for event in replay.of(ChargingLeft)]
    assert started == left == (["H"] if phase == "queued" else ["W"])
    assert ended == ([] if mode == "recharge" else started)  # an interrupted recharge did not end
    assert replay.state["CS"]["slots_in_use"] == 0
    assert replay.state["CS"]["swap_pool"] == 1.0
    assert replay.state["W"]["battery"] == 500.0
