"""Why the plant's interface backbones have two lanes: scripted scenarios on the generated network of the small
reference plant (``sr01_config()``), with single-lane backbones (``backbone_lanes=1``), on which they deadlock, and
with the generated two-lane ones, on which the vehicles pass. The last scenarios are the deadlocks that two lanes
still leave.

Every scenario runs under ``ReservationController`` with ``WaitOnly`` and no corridor over the aisle's zone, as the
plant's builder makes it (``no_corridor``), on the plant's network declared through ``PlantNetwork.explicit()``,
whose aisle ``W0`` is one zone of capacity 1 with hold-back (``aisle:W0``, ``W0:in`` to ``W0:out``), so that no two
vehicles start in the aisle; with components of the generic layer bound by node id: the staging areas
``area-0.0`` and ``area-0.1`` on ``SA0.0`` and ``SA0.1`` (drop-offs from the left, pick-ups from the right), a source
buffer of four pallets on ``W0:0``, a sink on ``PB``, and the vehicles of one fleet, at a constant 1 m/s with load and
unload times of 4 s and length 0. A coordinator without slots decides nothing: the test process calls the fleet's
commands. Every run is bounded by a cap of SimPy steps (``StepLimit`` fails the test) and by a horizon, and a run that
does not fail must end quiescent: every mission concluded and no vehicle busy. The world has no rack, so the aisle's
nodes are not service nodes here as they are in the plant: a rest move may target ``W0:in`` or
``W0:out``, and the cases that send one say where the plant differs.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import Controller, InvalidDecision
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.dock import Dock, Truck
from simulatte.intralogistics.events import (
    AgvMoveEnded,
    AgvRouted,
    MissionConcluded,
    TrafficWaitEnded,
    TrafficWaitStarted,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.mission import Mission
from simulatte.intralogistics.pallet import create_pallet
from simulatte.intralogistics.network import TrafficNetwork
from simulatte.intralogistics.plant import PlantNetwork, plant_geometry, plant_network
from simulatte.intralogistics.plant.holders import WarehouseRack
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.lane_support import Steady
from tests.intralogistics.lane_worlds import bounded
from tests.intralogistics.pallet_support import SKU_A
from tests.intralogistics.plant.support import sr01_config, sr03a_config, sr04_config
from tests.intralogistics.plant.test_network import SEEDS, random_config

STEPS = 100_000
"""The cap of SimPy steps of every run: each takes under 500."""
HORIZON = 400.0

TYPE = AGVType(name="plant", speed_profile=Steady(), battery_capacity=None, load_time=4.0, unload_time=4.0, length=0.0)
"""Every vehicle: 1 m/s, 4 s to load or unload, length and gap 0 (the reference plants' vehicles, without the
acceleration, so that every time is a sum of the network's lengths)."""


@dataclass
class Wait:
    agv: str
    at: str  # the node the vehicle waits on
    node: str  # the node it means to enter
    blockers: tuple[str, ...]
    resources: tuple[str, ...]
    since: float
    until: float | None = None


@dataclass
class World:
    env: Environment
    fleet: Fleet
    vehicles: dict[str, AGV]
    areas: dict[str, StagingArea]
    source: Buffer
    sink: Buffer
    waits: list[Wait] = field(default_factory=list)
    arrivals: list[tuple[str, str, float]] = field(default_factory=list)
    routes: list[tuple[str, float, tuple[str, ...], str]] = field(default_factory=list)
    concluded: dict[str, float] = field(default_factory=dict)
    missions: list[Mission] = field(default_factory=list)
    failure: RunFailure | None = None

    def node(self, node_id: str) -> Node:
        return self.env.layout.prepare().network.node(self.env.layout.node(node_id).address)

    def assign(self, pallet: Any, destination: Any, agv: str) -> Mission:
        assert pallet is not None
        mission = self.fleet.assign(pallet, destination, self.vehicles[agv])
        self.missions.append(mission)
        return mission

    def waits_of(self, agv: str) -> list[Wait]:
        return [wait for wait in self.waits if wait.agv == agv]

    def at(self, agv: str, node: str, after: float = -1.0) -> float:
        """The first arrival of `agv` on `node` later than `after`."""
        return next(t for vehicle, n, t in self.arrivals if vehicle == agv and n == node and t > after)


def world(lanes: int, starts: Mapping[str, str], *, rack: bool = False, aisle_zone: bool = True) -> World:
    """The small reference plant's network with `lanes` lanes on its backbones, the components of the module's docstring
    and one vehicle per entry of `starts` (vehicle id -> start node). With `rack`, also the plant's rack on the aisle's
    verticals (``WarehouseRack``), whose service nodes are the aisle zone's nodes, as in the plant. With `aisle_zone`
    false the network has no aisle zone, and so a corridor over the aisle. Not activated."""
    env = Environment(debug=True)
    config = sr01_config()
    net = plant_network(plant_geometry(config), config, backbone_lanes=lanes)  # type: ignore[arg-type]
    if not aisle_zone:
        net = replace(
            net, zones={zone_id: zone for zone_id, zone in net.zones.items() if zone_id not in net.aisle_zones}
        )
    env.layout.set_network(net.explicit())
    ref = env.layout.node
    areas = {}
    for a in (0, 1):
        name = f"SA0.{a}"
        areas[name] = StagingArea(
            env=env,
            name=f"area-0.{a}",
            rows=[[ref(f"{name}:{r}.{c}") for c in range(1, 12)] for r in (1, 2, 3)],
            access=[(ref(f"{name}:{r}.in"), ref(f"{name}:{r}.out")) for r in (1, 2, 3)],
        )
    source = Buffer(env=env, name="source", node=ref("W0:0"), capacity=4, initial={SKU_A: 4})
    sink = Buffer(env=env, name="sink", node=ref("PB"), capacity=4, sink=True)
    if rack:
        WarehouseRack(env=env, name="rack-W0", aisle=[ref(f"W0:{v}") for v in range(6)], levels=[0.0])
    traffic = ReservationController(env=env, graph=env.layout.graph(), policy=WaitOnly(), no_corridor=net.aisle_nodes())
    vehicles = {agv: AGV(env=env, agv_type=TYPE, agv_id=agv, initial_node=ref(node)) for agv, node in starts.items()}
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=list(vehicles.values()), traffic_controller=traffic)
    Coordinator(env=env, fleets=[fleet], controller=Controller())
    w = World(env, fleet, vehicles, areas, source, sink)

    def on(event: Any) -> None:
        t = float(event.t)
        if isinstance(event, TrafficWaitStarted):
            node = vehicles[event.agv].current_node
            assert node is not None
            w.waits.append(Wait(event.agv, node.id, event.node, tuple(event.blockers), tuple(event.resources), t))
        elif isinstance(event, TrafficWaitEnded):
            next(wait for wait in reversed(w.waits) if wait.agv == event.agv).until = t
        elif isinstance(event, AgvMoveEnded):
            w.arrivals.append((event.agv, event.node, t))
        elif isinstance(event, AgvRouted):
            w.routes.append((event.agv, t, tuple(event.nodes), event.reason))
        elif isinstance(event, MissionConcluded):
            w.concluded[event.agv] = t

    env.bus.subscribe(on, "*")
    return w


def run(w: World, script: Callable[[World], Generator[Any, Any, None]], *, quiescent: bool = True) -> World:
    """Activate, start `script` as a process and run to the horizon within the cap of steps. A failure is kept in
    ``w.failure``; a run that does not fail must end quiescent, unless `quiescent` is false."""
    env = w.env
    env.activate()
    bounded(env, STEPS)
    env.process(script(w))
    try:
        env.run(until=HORIZON)
    except RunFailure as error:
        w.failure = error
        return w
    if not quiescent:
        return w
    assert all(mission.concluded_at is not None for mission in w.missions)
    assert not any(w.fleet.busy(agv) for agv in w.vehicles.values())
    return w


def deadlock(w: World) -> tuple[str, tuple[str, ...], float]:
    assert w.failure is not None
    return w.failure.kind, tuple(w.failure.diagnosis.vehicles), w.failure.diagnosis.time


def assert_waits_before_the_junction(
    w: World, waiter: str, leaver: str, before: str, junction: str, access: str
) -> None:
    """Where a vehicle waits for a held row: with two-lane backbones a vehicle waiting for a row that `leaver` holds
    waits for the row (its zone) on `before`, the node before the row's `junction`, and never on the junction or the
    row's `access` node with the zone among what it still needs. Once the leaver has left the access node, the waiter
    may stand on the junction and wait there for the connector `junction`-`access` only, held by the leaver, until the
    leaver reaches the junction, whose two places hold both. Returns nothing; asserts each of these."""
    zone = f"lane:{access.split(':')[0]}:{access.split(':')[1].split('.')[0]}"
    connector = "~".join(sorted((junction, access)))
    for wait in w.waits_of(waiter):
        if zone in wait.resources:
            assert (wait.at, wait.node, wait.blockers) == (before, junction, (leaver,)), wait
        if wait.at in (junction, access):
            assert wait.at == junction and zone not in wait.resources, wait
            assert (wait.node, set(wait.resources), wait.blockers) == (access, {connector, access}, (leaver,)), wait
            assert wait.until == pytest.approx(w.at(leaver, junction, after=wait.since), abs=1e-9), wait


def until_concluded(w: World, mission: Mission) -> Generator[Any, Any, None]:
    while mission.concluded_at is None:
        yield w.env.timeout(0.1)


# ---------------------------------------------------------------------------------------------------------------------
# A waiter for a row, the vehicle leaving it and through traffic


def waiter_cycle(lanes: int, *, through: bool) -> World:
    """R, on ``W0:0``, drops a pallet of the source off at ``SA0.0`` row 2, column 2, and stays in the row (concluded
    at 21.9). W, on ``A:1``, is given at 22 a pallet for column 1 of that row: it comes through the aisle to ``B:4``
    and waits for the row on ``B:3``, the node before the row's junction ``B:2``, from 37.7. Without `through`, R is
    sent at 42 to rest on ``W0:out``. With `through`, T, on ``A:0``, is given at 26 a pallet for the sink on ``PB``:
    it waits on ``A:0`` for the aisle's zone, which W holds, until 34.4, then follows W through the aisle and reaches
    ``B:4`` at 52.1, on its way down backbone B; R is sent to rest on ``W0:out`` at 56, so that T meets W on ``B:3``
    before R leaves the row. (Two vehicles may not start in the aisle's zone, and with T held back by it R sent at 42
    would leave the row before T reached ``B:3``. In the plant R could not rest on ``W0:out``, a service node; here it
    arrives after everything the tests pin.)"""
    starts = {"R": "W0:0", "W": "A:1"} | ({"T": "A:0"} if through else {})
    w = world(lanes, starts)
    area = w.areas["SA0.0"]

    def script(w: World) -> Generator[Any, Any, None]:
        w.assign(w.source.positions[0].pallet, area.position(1, 1), "R")
        yield w.env.timeout(22.0)
        w.assign(w.source.positions[1].pallet, area.position(1, 0), "W")
        if through:
            yield w.env.timeout(4.0)
            w.assign(w.source.positions[2].pallet, w.sink.positions[0], "T")
        yield w.env.timeout((56.0 if through else 42.0) - w.env.now)
        w.fleet.send(w.vehicles["R"], w.node("W0:out"), "rest")

    return run(w, script)


def assert_waited_for_the_row_on_b3(w: World) -> None:
    first = w.waits_of("W")[0]
    assert (first.at, first.node, first.blockers, first.since) == ("B:3", "B:2", ("R",), pytest.approx(37.7, abs=1e-9))


def test_two_lane_backbones_break_the_waiter_cycle() -> None:
    """Single-lane backbones: T waits on ``B:4`` for ``B:3``, held by W, from 52.1; R comes out of the row onto ``B:2``
    and waits for ``B:3`` too, while W waits for ``B:2`` and the row: ``RunFailure`` ``deadlock`` at 60.5 naming R, T
    and W. Two-lane backbones: T passes W on ``B:3`` (at 52.9, while W waits there) and reaches the sink, R passes W
    on ``B:3`` without a wait, and every mission concludes. In both, T's only wait is for the aisle's zone, which W
    holds, on ``A:0``. W waits for the row on ``B:3``; once R has left the row's access node, W stands on the
    junction ``B:2`` and waits there for the connector until R reaches ``B:2``."""
    one = waiter_cycle(1, through=True)
    assert deadlock(one) == ("deadlock", ("R", "T", "W"), pytest.approx(60.5, abs=1e-9))
    assert_waited_for_the_row_on_b3(one)
    assert [(wait.at, wait.node, wait.blockers, wait.since) for wait in one.waits_of("T")][1:] == [
        ("B:4", "B:3", ("W",), pytest.approx(52.1, abs=1e-9))
    ]
    assert [(wait.at, wait.node, wait.blockers) for wait in one.waits_of("R")] == [("B:2", "B:3", ("W",))]

    two = waiter_cycle(2, through=True)
    assert two.failure is None
    assert set(two.concluded) == {"R", "W", "T"}
    assert (two.concluded["T"], two.concluded["W"]) == (pytest.approx(62.9, abs=1e-9), pytest.approx(67.8, abs=1e-9))
    assert_waited_for_the_row_on_b3(two)
    for w in (one, two):
        wait = w.waits_of("T")[0]  # for the aisle's zone, which W holds
        assert (wait.at, wait.node, wait.blockers, "aisle:W0" in wait.resources) == ("A:0", "A:1", ("W",), True)
        assert (wait.since, wait.until) == (pytest.approx(26.0, abs=1e-9), pytest.approx(34.4, abs=1e-9))
    assert len(two.waits_of("T")) == 1  # no wait on the backbone, by W or anything else
    assert two.waits_of("R") == []
    first = two.waits_of("W")[0]
    assert first.until == pytest.approx(58.0, abs=1e-9)
    assert two.at("T", "B:3") == pytest.approx(52.9, abs=1e-9)
    assert first.since < two.at("T", "B:3") < first.until  # while W waits there
    # W waits for the row on B:3 only; once R has left SA0.0:2.in, W stands on the junction B:2 from 58.8 and
    # waits there for the connector until R reaches B:2 at 60.5.
    assert_waits_before_the_junction(two, "W", "R", "B:3", "B:2", "SA0.0:2.in")
    assert [(wait.at, wait.since, wait.until) for wait in two.waits_of("W")][1:] == [
        ("B:2", pytest.approx(58.8, abs=1e-9), pytest.approx(60.5, abs=1e-9))
    ]


def test_a_leaver_and_a_waiter_pass_head_on() -> None:
    """The waiter cycle without T. Single-lane backbones: R comes out onto ``B:2`` and waits for ``B:3``, W waits for
    ``B:2``: ``RunFailure`` ``deadlock`` at 46.5 naming R and W. Two lanes: they pass, W waits before the junction as
    :func:`assert_waits_before_the_junction` says and its mission concludes."""
    one = waiter_cycle(1, through=False)
    assert deadlock(one) == ("deadlock", ("R", "W"), pytest.approx(46.5, abs=1e-9))
    two = waiter_cycle(2, through=False)
    assert two.failure is None
    assert two.concluded["W"] == pytest.approx(53.8, abs=1e-9)
    assert_waited_for_the_row_on_b3(two)
    assert_waits_before_the_junction(two, "W", "R", "B:3", "B:2", "SA0.0:2.in")  # as in the waiter cycle


# ---------------------------------------------------------------------------------------------------------------------
# A vehicle leaving a dock and a vehicle waiting for it


def dock_case(lanes: int) -> World:
    """Two C vehicles and a truck at ``D0``. L, on ``C:0``, takes the pallet of ``SA0.0`` row 1, column 11, into the
    truck and stands on ``D0`` once its mission concludes (33.5). W, on ``PC``, is given at 10 the pallet of row 2,
    column 11, for the truck: it waits on ``C:3``, the neighbour of the dock's junction ``C:4``, from 26.6 for ``C:4``
    and the dock (the claim that enters the dead end ``D0`` holds it whole). At 40 L is sent to rest on ``PC``, down
    backbone C through ``C:3``."""
    w = world(lanes, {"L": "C:0", "W": "PC"})
    dock = Dock(env=w.env, name="dock-D0", node=w.env.layout.node("D0"))
    area = w.areas["SA0.0"]
    create_pallet(area.position(0, 10), SKU_A)
    create_pallet(area.position(1, 10), SKU_A)

    def script(w: World) -> Generator[Any, Any, None]:
        truck = Truck(env=w.env, dock=dock, capacity=33)
        w.assign(area.position(0, 10).pallet, truck.positions[0], "L")
        yield w.env.timeout(10.0)
        w.assign(area.position(1, 10).pallet, truck.positions[1], "W")
        yield w.env.timeout(30.0)
        w.fleet.send(w.vehicles["L"], w.node("PC"), "rest")

    return run(w, script)


def test_a_vehicle_leaving_a_dock_passes_a_vehicle_waiting_for_it() -> None:
    """Single lane: L reaches ``C:4`` and waits for ``C:3``, held by W, which waits for ``C:4``: ``RunFailure``
    ``deadlock`` at 42.5 naming L and W. Two lanes: L passes W, which then enters the dock; both missions conclude."""
    one = dock_case(1)
    assert deadlock(one) == ("deadlock", ("L", "W"), pytest.approx(42.5, abs=1e-9))
    two = dock_case(2)
    assert two.failure is None
    for w in (one, two):
        first = w.waits_of("W")[0]
        assert (first.at, first.node, first.blockers, first.since) == (
            "C:3",
            "C:4",
            ("L",),
            pytest.approx(26.6, abs=1e-9),
        )
    assert two.concluded["L"] == pytest.approx(33.5, abs=1e-9) and two.concluded["W"] == pytest.approx(63.4, abs=1e-9)
    # L, on its way down, and W, on its way up, cross on the passing arc C:3-C:4.
    assert two.at("L", "C:3", after=40) == pytest.approx(43.3, abs=1e-9) == two.at("W", "C:4", after=40)
    assert two.at("L", "PC", after=40) == pytest.approx(49.3, abs=1e-9)
    assert not two.waits_of("L")


# ---------------------------------------------------------------------------------------------------------------------
# What two lanes still leave: two waiters on one backbone node whose occupants both leave through it


def two_waiters_case(lanes: int) -> World:
    """A user policy that sends a vehicle to a row another vehicle holds (the reference policies never do: they keep
    one active mission per row). O1, on ``W0:0``, and O2, on ``A:1``, drop pallets off at column 2 of ``SA0.0`` row 3
    and of ``SA0.1`` row 1 and stay in their rows (concluded 21.1 and 33.5; O2 waits on ``A:1`` for the aisle until O1
    has left it). Then W1, on ``A:0``, and W2, on ``PA``, are given pallets for column 1 of the same rows: they come
    through the aisle and wait for the rows on ``B:4``, between the two junctions ``B:3`` and ``B:5``. At 80 both
    occupants leave towards ``W0:out``, through ``B:4``, and back through the aisle: O1 is sent to rest on ``A:1`` and
    O2 on ``A:0``. (With the aisle's zone two vehicles may not start in it, and a vehicle resting in it would hold the
    other out to the horizon.)"""
    w = world(lanes, {"O1": "W0:0", "O2": "A:1", "W1": "A:0", "W2": "PA"})
    low, high = w.areas["SA0.0"], w.areas["SA0.1"]

    def script(w: World) -> Generator[Any, Any, None]:
        first = w.assign(w.source.positions[0].pallet, low.position(2, 1), "O1")
        second = w.assign(w.source.positions[1].pallet, high.position(0, 1), "O2")
        yield from until_concluded(w, first)
        yield from until_concluded(w, second)
        w.assign(w.source.positions[2].pallet, low.position(2, 0), "W1")
        w.assign(w.source.positions[3].pallet, high.position(0, 0), "W2")
        yield w.env.timeout(80.0 - w.env.now)
        w.fleet.send(w.vehicles["O1"], w.node("A:1"), "rest")
        w.fleet.send(w.vehicles["O2"], w.node("A:0"), "rest")

    return run(w, script)


def test_two_waiters_on_one_backbone_node_do_not_close_a_cycle() -> None:
    """Two vehicles waiting on one backbone node for two rows whose occupants leave through that node close no cycle
    with two-lane backbones. Single lane: W1 waits on
    ``B:4`` for ``B:3`` and row 3 and W2 behind it on ``W0:out``; O1 comes out onto ``B:3`` and waits for ``B:4``:
    ``RunFailure`` ``deadlock`` at 84.5 naming O1, W1 and W2. Two lanes: W1 and W2 both wait on ``B:4`` for their rows;
    when an occupant leaves its row's access node the zone is freed while the occupant holds one of its junction's two
    places, so each waiter moves onto its junction (``B:3``, ``B:5``) before its occupant reaches it and needs ``B:4``;
    ``B:4`` empties and every mission concludes. Each waiter waits before its junction."""
    one = two_waiters_case(1)
    assert deadlock(one) == ("deadlock", ("O1", "W1", "W2"), pytest.approx(84.5, abs=1e-9))
    two = two_waiters_case(2)
    assert two.failure is None
    assert set(two.concluded) == {"O1", "O2", "W1", "W2"}
    assert (two.concluded["W1"], two.concluded["W2"]) == (pytest.approx(91.8, abs=1e-9), pytest.approx(91.8, abs=1e-9))
    on_b4 = [(wait.agv, wait.node, wait.blockers) for wait in two.waits if wait.at == "B:4" and wait.agv[0] == "W"]
    assert on_b4 == [("W1", "B:3", ("O1",)), ("W2", "B:5", ("O2",))]
    for waiter, occupant, junction, access in (("W1", "O1", "B:3", "SA0.0:3.in"), ("W2", "O2", "B:5", "SA0.1:1.in")):
        assert_waits_before_the_junction(two, waiter, occupant, "B:4", junction, access)
        assert (
            two.at(waiter, junction, after=80)
            < two.at(occupant, junction, after=80)
            < two.at(occupant, "B:4", after=80)
        )


def head_on_pairs(lanes: int) -> World:
    """No row involved. X1 on ``B:0`` and X2 on ``B:1`` are sent to rest on ``B:4`` (X1 at 10.0, X2 at 10.4); Y1 on
    ``B:7`` and Y2 on ``B:6`` to rest on ``B:0`` (Y1 at 10.0, Y2 at 10.8): two pairs head on along backbone B."""
    w = world(lanes, {"X1": "B:0", "X2": "B:1", "Y1": "B:7", "Y2": "B:6"})

    def script(w: World) -> Generator[Any, Any, None]:
        yield w.env.timeout(10.0)
        w.fleet.send(w.vehicles["X1"], w.node("B:4"), "rest")
        w.fleet.send(w.vehicles["Y1"], w.node("B:0"), "rest")
        yield w.env.timeout(0.4)
        w.fleet.send(w.vehicles["X2"], w.node("B:4"), "rest")
        yield w.env.timeout(0.4)
        w.fleet.send(w.vehicles["Y2"], w.node("B:0"), "rest")

    return run(w, script)


def test_four_vehicles_head_on_across_two_backbone_nodes_deadlock() -> None:
    """A deadlock that two-lane backbones leave, without a row: two vehicles going up fill
    ``B:3`` and wait for ``B:4``, two going down fill ``B:4`` and wait for ``B:3``. Two lanes: ``RunFailure``
    ``deadlock`` at 12.4 naming the four. Single lane: the run deadlocks at the same instant among X1, X2 and Y2; Y1,
    still moving down behind Y2, is not a waiter when the cycle closes. Rest moves under ``WaitOnly`` suffice, so the
    reference mission policies' rule of one active mission per row does not exclude it."""
    two = head_on_pairs(2)
    assert deadlock(two) == ("deadlock", ("X1", "X2", "Y1", "Y2"), pytest.approx(12.4, abs=1e-9))
    assert two.failure is not None
    assert dict(two.failure.diagnosis.held) == {"X1": ("B:3",), "X2": ("B:3",), "Y1": ("B:4",), "Y2": ("B:4",)}
    waiting = {(wait.agv, wait.at, wait.node, frozenset(wait.blockers)) for wait in two.waits if wait.until is None}
    assert waiting == {
        ("X1", "B:3", "B:4", frozenset({"Y1", "Y2"})),
        ("X2", "B:3", "B:4", frozenset({"Y1", "Y2"})),
        ("Y1", "B:4", "B:3", frozenset({"X1", "X2"})),
        ("Y2", "B:4", "B:3", frozenset({"X1", "X2"})),
    }
    one = head_on_pairs(1)
    assert deadlock(one) == ("deadlock", ("X1", "X2", "Y2"), pytest.approx(12.4, abs=1e-9))


def full_junction(lanes: int) -> World:
    """Through a row. O1, on ``W0:0``, drops a pallet off at ``SA0.0`` row 3, column 2, and stays; W1, on ``A:1``, is
    given column 1 of that row and waits for it on ``B:4`` from 36.0. At 60 O1 is sent to rest on ``W0:out``, at 60.4
    Y, on ``B:7``, to rest on ``B:0``, and at 60.7 X, on ``B:0``, to rest on ``B:4``. (In the plant O1 could
    not rest on ``W0:out``, a service node; the cycle closes before O1 gets past ``B:3``.)"""
    w = world(lanes, {"O1": "W0:0", "W1": "A:1", "X": "B:0", "Y": "B:7"})
    area = w.areas["SA0.0"]

    def script(w: World) -> Generator[Any, Any, None]:
        first = w.assign(w.source.positions[0].pallet, area.position(2, 1), "O1")
        yield from until_concluded(w, first)
        w.assign(w.source.positions[1].pallet, area.position(2, 0), "W1")
        yield w.env.timeout(60.0 - w.env.now)
        w.fleet.send(w.vehicles["O1"], w.node("W0:out"), "rest")
        yield w.env.timeout(0.4)
        w.fleet.send(w.vehicles["Y"], w.node("B:0"), "rest")
        yield w.env.timeout(0.3)
        w.fleet.send(w.vehicles["X"], w.node("B:4"), "rest")

    return run(w, script)


def test_a_waiter_whose_junction_is_full_closes_a_cycle_through_a_row() -> None:
    """A deadlock that two-lane backbones leave, through a row: when O1 frees the zone of row 3, X holds the second
    place of the junction ``B:3``, so W1 is not admitted onto it (a waiter moves onto its junction only into a free
    place); Y fills ``B:4`` beside W1 and waits for
    ``B:3``, X waits for ``B:4``, and O1 comes out onto ``B:3`` and waits for ``B:4``. Two lanes: ``RunFailure``
    ``deadlock`` at 64.5 naming O1, W1, X and Y. Single lane: the same four deadlock earlier, at 62.7, with O1 still on
    the row's access node."""
    two = full_junction(2)
    assert deadlock(two) == ("deadlock", ("O1", "W1", "X", "Y"), pytest.approx(64.5, abs=1e-9))
    assert two.failure is not None
    held = dict(two.failure.diagnosis.held)
    assert (held["O1"], held["X"], held["Y"]) == (("B:3",), ("B:3",), ("B:4",)) and "B:4" in held["W1"]
    first = two.waits_of("W1")[0]
    assert (first.at, first.node, first.blockers, first.since, first.until) == (
        "B:4",
        "B:3",
        ("O1",),
        pytest.approx(36.0, abs=1e-9),
        None,
    )
    one = full_junction(1)
    assert deadlock(one) == ("deadlock", ("O1", "W1", "X", "Y"), pytest.approx(62.7, abs=1e-9))
    assert one.failure is not None
    assert dict(one.failure.diagnosis.held)["O1"] == ("lane:SA0.0:3", "SA0.0:3.in")


def three_on_one_node(lanes: int, *, aisle_zone: bool = True) -> World:
    """No row involved. V stands idle on ``W0:out``. At 10 P, on ``B:0``, and Q, on ``B:7``, are sent to rest on
    ``W0:in``: both routes go through ``B:4`` and ``W0:out``. At 20 V is sent to rest on ``B:0``, through ``B:4``. The
    run need not end quiescent: both rest on one node. (In the plant no vehicle stands idle on ``W0:out`` or rests on
    ``W0:in``, nodes of the aisle's zone and service nodes; this module's world has no rack.)"""
    w = world(lanes, {"V": "W0:out", "P": "B:0", "Q": "B:7"}, aisle_zone=aisle_zone)

    def script(w: World) -> Generator[Any, Any, None]:
        yield w.env.timeout(10.0)
        w.fleet.send(w.vehicles["P"], w.node("W0:in"), "rest")
        w.fleet.send(w.vehicles["Q"], w.node("W0:in"), "rest")
        yield w.env.timeout(10.0)
        w.fleet.send(w.vehicles["V"], w.node("B:0"), "rest")

    return run(w, script, quiescent=False)


def single_place_neighbours(net: PlantNetwork) -> list[tuple[str, str]]:
    """Every pair (backbone node of two places or more, neighbour of one place) whose neighbour is neither a member
    node of a hold-back zone (a row's or an aisle's) nor a node of a dead-end branch of the network's
    :class:`TrafficNetwork`: the shape the three-vehicle deadlock beside the aisle needs."""
    graph = net.graph
    held_back = {
        member
        for zone in net.zones.values()
        if zone["hold_back"]
        for member in zone["members"]
        if isinstance(member, str)
    }
    capacities = {node: net.capacities[node.id] for node in graph.nodes}
    branches = {node.id for branch in TrafficNetwork(graph, capacities=capacities).branches for node in branch.nodes}
    return [
        (node.id, neighbour.id)
        for node in graph.nodes
        if net.roles[node.id] == "backbone" and net.capacities[node.id] >= 2
        for neighbour in graph.neighbors(node)
        if net.capacities[neighbour.id] == 1 and neighbour.id not in held_back | branches
    ]


def test_the_three_vehicle_deadlock_beside_the_aisle_does_not_form_on_the_plant_networks() -> None:
    """The three-vehicle deadlock beside the aisle: without the aisle's zone, P and Q fill the two places of ``B:4``
    waiting for ``W0:out``, held by V, idle there, and V, sent to rest on ``B:0``, waits for ``B:4``: ``deadlock`` at
    20.0 naming P, Q and V, with one lane or two. The shape
    needs a two-place backbone node with a single-place neighbour on which a vehicle may stand idle or that a vehicle
    may hold while it waits for the backbone node: a neighbour in no hold-back zone (whose waiters stand before the
    zone) and in no dead-end branch (which a vehicle enters only when it can leave). With two-lane backbones the
    plant's networks have no such neighbour: every single-place neighbour of a backbone node is a row's
    access node or, in a longitudinal warehouse, an aisle's access (both in a hold-back zone; without the aisle zones
    the small reference plant has two, ``A:1``-``W0:in`` and ``B:4``-``W0:out``), or a line, a dock or a base node (each
    in a dead-end branch, the base nodes in a parking or station branch); a transverse warehouse's end-aisle accesses
    have ``cross_aisle_capacity`` places, 2 in these plants. So the deadlock does not form in the plant; a vehicle may
    not stand idle in the aisle either, whose nodes are service nodes. Checked on ``sr01_config()``, ``sr03a_config()``,
    ``sr04_config()`` and the 200 random plants of ``test_network``.

    This is a structural check and not a run of the plant: the shape cannot be scripted in a plant, whose aisle nodes
    are service nodes (a rest move to one is refused, as the standstill test below shows), and none of the plants'
    networks has a node to script it on. What makes the check able to fail is the same helper finding the shape on
    the small reference plant's network without its aisle zones (the two neighbours named above), where
    ``test_the_three_vehicle_deadlock_beside_the_aisle_forms_without_the_aisle_zone`` runs the scenario and the run
    deadlocks; with the zones, the same scenario's run is the standstill test below, which does not fail."""
    configs = [sr01_config(), sr03a_config(), sr04_config(), *(random_config(seed) for seed in SEEDS)]
    for config in configs:
        net = plant_network(plant_geometry(config), config)
        assert single_place_neighbours(net) == [], config.get("run.seed")
    config = sr01_config()
    net = plant_network(plant_geometry(config), config)
    without = replace(
        net, zones={zone_id: zone for zone_id, zone in net.zones.items() if zone_id not in net.aisle_zones}
    )
    assert single_place_neighbours(without) == [("A:1", "W0:in"), ("B:4", "W0:out")]


@pytest.mark.parametrize("lanes", [1, 2])
def test_the_three_vehicle_deadlock_beside_the_aisle_forms_without_the_aisle_zone(lanes: int) -> None:
    """The run that the structural check of
    ``test_the_three_vehicle_deadlock_beside_the_aisle_does_not_form_on_the_plant_networks`` stands for: the small
    reference plant's network without the aisle's zone, the scenario of ``three_on_one_node``: V idle on
    ``W0:out``, P and Q sent to rest on ``W0:in`` and filling the two places of ``B:4`` while they wait for ``W0:out``,
    V sent to rest on ``B:0`` and waiting for ``B:4``. ``RunFailure`` ``deadlock`` at 20.0 naming P, Q and V, with one
    lane or two; the bounded run is the evidence that the shape deadlocks where the check finds
    it."""
    w = three_on_one_node(lanes, aisle_zone=False)
    assert deadlock(w) == ("deadlock", ("P", "Q", "V"), pytest.approx(20.0, abs=1e-9))


def test_three_vehicles_beside_the_aisle_stand_still_with_two_lanes() -> None:
    """The scenario of ``three_on_one_node`` on two-lane backbones with the aisle's zone, which is no deadlock.
    ``W0:out`` is in the aisle's zone with hold-back, so P and Q wait for it before ``B:4``, on
    ``B:3`` (from 12.0) and ``B:5`` (from 11.6), and ``B:4`` stays free: V passes ``B:4`` at 22.5 and reaches ``B:0``
    at 25.3, Q enters the aisle and rests on ``W0:in`` at 30.9, and P's wait for the aisle stays open to the horizon
    behind Q, idle in the zone. The run does not fail: it is a standstill of this hand-built case (both rest moves
    target one node of the aisle), a stuck wait, not a deadlock and not a failure of a reference plant. In the
    plant it cannot be scripted so: the aisle's nodes are service nodes, and with the plant's rack in
    this world the rest move to ``W0:in`` is refused ``target_is_service_node``."""
    two = three_on_one_node(2)
    assert two.failure is None and two.env.now == HORIZON
    waits = [(wait.agv, wait.at, wait.node, wait.blockers, wait.since, wait.until) for wait in two.waits]
    assert waits == [
        ("Q", "B:5", "B:4", ("V",), pytest.approx(11.6, abs=1e-9), pytest.approx(20.0, abs=1e-9)),
        ("P", "B:3", "B:4", ("V",), pytest.approx(12.0, abs=1e-9), None),
        ("Q", "B:4", "W0:out", ("V",), pytest.approx(20.8, abs=1e-9), pytest.approx(22.5, abs=1e-9)),
    ]
    assert all("aisle:W0" in wait.resources for wait in two.waits[:2])  # held off B:4 by the zone's hold-back
    assert (two.at("V", "B:4"), two.at("V", "B:0"), two.at("Q", "W0:in")) == (
        pytest.approx(22.5, abs=1e-9),
        pytest.approx(25.3, abs=1e-9),
        pytest.approx(30.9, abs=1e-9),
    )
    assert two.vehicles["Q"].current_node.id == "W0:in" and two.fleet.busy(two.vehicles["P"])

    plant = world(2, {"V": "W0:out", "P": "B:0", "Q": "B:7"}, rack=True)
    plant.env.activate()
    with pytest.raises(InvalidDecision, match="target_is_service_node: W0:in is a service node"):
        plant.fleet.send(plant.vehicles["P"], plant.node("W0:in"), "rest")


def test_three_vehicles_beside_the_aisle_meet_head_on_on_a_single_lane_backbone() -> None:
    """The scenario of ``three_on_one_node`` with single-lane backbones and the aisle's zone, a plain head-on:
    ``W0:out`` is in the aisle's zone with hold-back, so P and Q wait for it before ``B:4``, on ``B:3`` (from 12.0) and
    ``B:5`` (from 11.6), and ``B:4`` stays free until V, sent to rest on ``B:0`` at 20, enters it; V on ``B:4`` then
    waits for ``B:3``, which P holds while it waits for ``B:4``: ``deadlock`` at 22.5 naming P, Q and V, a head-on of V
    and P across ``B:3`` and ``B:4`` with Q behind V. Single-lane backbones admit a head-on whatever the aisle's zone
    does (as the waiter cycle shows)."""
    one = three_on_one_node(1)
    assert deadlock(one) == ("deadlock", ("P", "Q", "V"), pytest.approx(22.5, abs=1e-9))
    assert one.failure is not None
    assert dict(one.failure.diagnosis.held) == {"P": ("B:3",), "Q": ("B:5",), "V": ("B:4",)}
    waiting = {(wait.agv, wait.at, wait.node) for wait in one.waits if wait.until is None}
    assert waiting == {("P", "B:3", "B:4"), ("Q", "B:5", "B:4"), ("V", "B:4", "B:3")}
    first = {wait.agv: (wait.at, wait.since, "aisle:W0" in wait.resources) for wait in one.waits[:2]}
    assert first == {
        "Q": ("B:5", pytest.approx(11.6, abs=1e-9), True),
        "P": ("B:3", pytest.approx(12.0, abs=1e-9), True),
    }


# ---------------------------------------------------------------------------------------------------------------------
# A mission that pre-empts a rest move, on the generated network


def preempted_case(lanes: int, *, deep: bool) -> tuple[World, dict[str, str], Mission, Mission]:
    """H, on ``C:0``, takes a pallet of ``SA0.0`` row 2 into the truck at ``D0`` and leaves the row by its junction
    ``C:2``: the pallet of column 11 (in the row from 4.5), or with `deep` the one of column 2 (from 15.3). M, on
    ``C:7``, is sent to rest on ``PC``, down backbone C, at 5.5 (16.5 with `deep`); 3.5 s later, on its way from ``C:3``
    to the junction ``C:2``, with H in the row, M is given the pallet of the column before H's (10, or 1 with `deep`)
    for a drain on ``C:park``. Returns the world, the start nodes the fleet predicted then (``plain`` and with
    ``pick_up``) and both missions."""
    w = world(lanes, {"H": "C:0", "M": "C:7"})
    dock = Dock(env=w.env, name="dock-D0", node=w.env.layout.node("D0"))
    drain = Buffer(env=w.env, name="drain", node=w.env.layout.node("C:park"), capacity=1, sink=True)
    area = w.areas["SA0.0"]
    held, taken = (1, 0) if deep else (10, 9)
    create_pallet(area.position(1, held), SKU_A)
    create_pallet(area.position(1, taken), SKU_A)
    predicted: dict[str, str] = {}

    def script(w: World) -> Generator[Any, Any, None]:
        truck = Truck(env=w.env, dock=dock, capacity=33)
        w.assign(area.position(1, held).pallet, truck.positions[0], "H")
        yield w.env.timeout(16.5 if deep else 5.5)
        w.fleet.send(w.vehicles["M"], w.node("PC"), "rest")
        yield w.env.timeout(3.5)
        origin, m = area.position(1, taken), w.vehicles["M"]
        predicted["plain"] = w.fleet.start_node(m).id
        predicted["pick_up"] = w.fleet.start_node(m, pick_up=origin).id
        w.assign(origin.pallet, drain.positions[0], "M")

    run(w, script)
    return w, predicted, w.missions[0], w.missions[1]


CONCLUDED = {
    (1, False): (33.7, 34.0),
    (2, False): (33.5, 33.0),
    (1, True): (55.1, 77.0),
    (2, True): (55.1, 76.2),
}
"""The conclusions of H's and M's missions in each case (lanes, deep) of the pre-empted rest move."""


@pytest.mark.parametrize("deep", [False, True])
@pytest.mark.parametrize("lanes", [1, 2])
def test_a_pre_empted_rest_move_does_not_stop_on_the_junction_of_its_row(lanes: int, deep: bool) -> None:
    """A mission that pre-empts a rest move does not start on a junction of the row its first travel enters, here on
    the generated network. When M is given its pick-up its move would stop on ``C:2``, the junction of row
    2; with the pick-up in row 2 the fleet predicts ``C:1``, the next node of its route that is not a junction of that
    row. The move goes on to ``C:1``, M's mission starts there, and both missions conclude, with one and two lanes.
    With one lane M waits for the row on ``C:1``, the node before the junction, while H leaves by ``C:2``. With two
    lanes M waits before the junction: for the row on ``C:1`` only (with `deep`; otherwise H has left the row before M
    gets there), then on the junction ``C:2`` for the connector until H reaches ``C:2``."""
    w, predicted, first, second = preempted_case(lanes, deep=deep)
    assert w.failure is None
    assert predicted == {"plain": "C:2", "pick_up": "C:1"}
    column = 1 if deep else 10
    travel = next(route for route in w.routes if route[0] == "M" and route[3] == "travel" and route[1] > 9.0)
    assert travel[2][0] == "C:1" and travel[2][-1] == f"SA0.0:2.{column}"
    assert travel[2][travel[2].index("SA0.0:2.out") - 1] == "C:2"
    expected = tuple(pytest.approx(t, abs=1e-9) for t in CONCLUDED[lanes, deep])
    assert (first.concluded_at, second.concluded_at) == expected
    if lanes == 1:
        assert [(wait.at, wait.node, wait.blockers) for wait in w.waits_of("M")] == [("C:1", "C:2", ("H",))]
        return
    assert_waits_before_the_junction(w, "M", "H", "C:1", "C:2", "SA0.0:2.out")
    waits = [(wait.at, wait.node) for wait in w.waits_of("M")]
    assert waits == ([("C:1", "C:2")] if deep else []) + [("C:2", "SA0.0:2.out")]
