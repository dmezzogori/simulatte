"""The evidence of P3-D1 (two-lane interface backbones, W39; companion G-36): scripted scenarios on SR-01's generated
network, with single-lane backbones (``backbone_lanes=1``) and with the generated two-lane ones.

Every scenario runs under ``ReservationController`` with ``WaitOnly`` on the SR-01 network declared through
``PlantNetwork.explicit()``, with plan 1 and 2 components bound by node id: the staging areas ``area-0.0`` and
``area-0.1`` on ``SA0.0`` and ``SA0.1`` (drop-offs from the left, pick-ups from the right), a source buffer of four
pallets on ``W0:0``, a sink on ``PB``, and the vehicles of one fleet, at a constant 1 m/s with load and unload times of
4 s and length 0. A coordinator without slots decides nothing: the test process calls the fleet's commands. Every run is
bounded by a cap of SimPy steps (``StepLimit`` fails the test) and by a horizon, and a run that does not fail must end
quiescent: every mission concluded and no vehicle busy.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass, field
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.control import Controller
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
from simulatte.intralogistics.plant import plant_geometry, plant_network
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.staging import StagingArea
from simulatte.intralogistics.traffic_policy import WaitOnly
from tests.intralogistics.lane_support import Steady
from tests.intralogistics.lane_worlds import bounded
from tests.intralogistics.pallet_support import SKU_A
from tests.intralogistics.plant.support import sr01_config

STEPS = 100_000
"""The cap of SimPy steps of every run: each takes under 500."""
HORIZON = 400.0

TYPE = AGVType(name="plant", speed_profile=Steady(), battery_capacity=None, load_time=4.0, unload_time=4.0, length=0.0)
"""Every vehicle: 1 m/s, 4 s to load or unload, length and gap 0 (the reference scenarios' vehicles, without the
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


def world(lanes: int, starts: Mapping[str, str]) -> World:
    """SR-01's network with `lanes` lanes on its backbones, the components of the module's docstring and one vehicle
    per entry of `starts` (vehicle id -> start node). Not activated."""
    env = Environment(debug=True)
    config = sr01_config()
    net = plant_network(plant_geometry(config), config, backbone_lanes=lanes)  # type: ignore[arg-type]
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
    traffic = ReservationController(env=env, graph=env.layout.graph(), policy=WaitOnly())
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


def run(w: World, script: Callable[[World], Generator[Any, Any, None]]) -> World:
    """Activate, start `script` as a process and run to the horizon within the cap of steps. A failure is kept in
    ``w.failure``; a run that does not fail must end quiescent."""
    env = w.env
    env.activate()
    bounded(env, STEPS)
    env.process(script(w))
    try:
        env.run(until=HORIZON)
    except RunFailure as error:
        w.failure = error
        return w
    assert all(mission.concluded_at is not None for mission in w.missions)
    assert not any(w.fleet.busy(agv) for agv in w.vehicles.values())
    return w


def deadlock(w: World) -> tuple[str, tuple[str, ...], float]:
    assert w.failure is not None
    return w.failure.kind, tuple(w.failure.diagnosis.vehicles), w.failure.diagnosis.time


def assert_w70(w: World, waiter: str, leaver: str, before: str, junction: str, access: str) -> None:
    """W70 (the maintainer's ruling on F1): with two-lane backbones a vehicle waiting for a row that `leaver` holds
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
# A waiter for a row, the vehicle leaving it and through traffic (plan 2's cycle)


def waiter_cycle(lanes: int, *, through: bool) -> World:
    """R, on ``W0:0``, drops a pallet of the source off at ``SA0.0`` row 2, column 2, and stays in the row (concluded
    at 21.9). W, on ``W0:in``, is given at 22 a pallet for column 1 of that row: it comes up the aisle to ``B:4`` and
    waits for the row on ``B:3``, the node before the row's junction ``B:2``, from 35.2. With `through`, T, on
    ``A:1``, is given at 26 a pallet for the sink on ``PB`` (it reaches ``W0:0`` once W has left it): from the aisle it
    reaches ``B:4`` at 40.9 and goes down backbone B. At 42 R is sent to rest on ``W0:out``."""
    starts = {"R": "W0:0", "W": "W0:in"} | ({"T": "A:1"} if through else {})
    w = world(lanes, starts)
    area = w.areas["SA0.0"]

    def script(w: World) -> Generator[Any, Any, None]:
        w.assign(w.source.positions[0].pallet, area.position(1, 1), "R")
        yield w.env.timeout(22.0)
        w.assign(w.source.positions[1].pallet, area.position(1, 0), "W")
        if through:
            yield w.env.timeout(4.0)
            w.assign(w.source.positions[2].pallet, w.sink.positions[0], "T")
        yield w.env.timeout(42.0 - w.env.now)
        w.fleet.send(w.vehicles["R"], w.node("W0:out"), "rest")

    return run(w, script)


def assert_waited_for_the_row_on_b3(w: World) -> None:
    first = w.waits_of("W")[0]
    assert (first.at, first.node, first.blockers, first.since) == ("B:3", "B:2", ("R",), pytest.approx(35.2, abs=1e-9))


def test_two_lane_backbones_break_the_waiter_cycle() -> None:
    """Single-lane backbones: T waits on ``B:4`` for ``B:3``, held by W; R comes out of the row onto ``B:2`` and waits
    for ``B:3`` too, while W waits for ``B:2`` and the row: ``RunFailure`` ``deadlock`` at 46.5 naming R, T and W.
    Two-lane backbones: T passes W on ``B:3`` and reaches the sink, R passes W on ``B:3``, and every mission
    concludes. W waits for the row on ``B:3``; once R has left the row's access node, W stands on the junction ``B:2``
    and waits there for the connector until R reaches ``B:2`` (W70)."""
    one = waiter_cycle(1, through=True)
    assert deadlock(one) == ("deadlock", ("R", "T", "W"), pytest.approx(46.5, abs=1e-9))
    assert_waited_for_the_row_on_b3(one)
    assert [(wait.at, wait.node, wait.blockers) for wait in one.waits_of("T")] == [("B:4", "B:3", ("W",))]

    two = waiter_cycle(2, through=True)
    assert two.failure is None
    assert set(two.concluded) == {"R", "W", "T"}
    assert two.concluded["T"] == pytest.approx(51.7, abs=1e-9)
    assert_waited_for_the_row_on_b3(two)
    assert two.waits_of("T") == []  # T was never blocked, by W or anything else
    assert two.at("T", "B:3") == pytest.approx(41.7, abs=1e-9)  # while W waits there
    # W70: W waits for the row on B:3 only; once R has left SA0.0:2.in, W stands on the junction B:2 from 44.8 and
    # waits there for the connector until R reaches B:2 at 46.5.
    assert_w70(two, "W", "R", "B:3", "B:2", "SA0.0:2.in")
    assert [(wait.at, wait.since, wait.until) for wait in two.waits_of("W")][1:] == [
        ("B:2", pytest.approx(44.8, abs=1e-9), pytest.approx(46.5, abs=1e-9))
    ]


def test_a_leaver_and_a_waiter_pass_head_on() -> None:
    """The waiter cycle without T. Single-lane backbones: R comes out onto ``B:2`` and waits for ``B:3``, W waits for
    ``B:2``: ``RunFailure`` ``deadlock`` at 46.5 naming R and W. Two lanes: they pass, W waits as W70 says and its
    mission concludes."""
    one = waiter_cycle(1, through=False)
    assert deadlock(one) == ("deadlock", ("R", "W"), pytest.approx(46.5, abs=1e-9))
    two = waiter_cycle(2, through=False)
    assert two.failure is None
    assert two.concluded["W"] == pytest.approx(53.8, abs=1e-9)
    assert_waited_for_the_row_on_b3(two)
    assert_w70(two, "W", "R", "B:3", "B:2", "SA0.0:2.in")  # W70, as in the waiter cycle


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
        assert (first.at, first.node, first.blockers, first.since) == ("C:3", "C:4", ("L",), pytest.approx(26.6))
    assert two.concluded["L"] == pytest.approx(33.5, abs=1e-9) and two.concluded["W"] == pytest.approx(63.4, abs=1e-9)
    # L, on its way down, and W, on its way up, cross on the passing arc C:3-C:4.
    assert two.at("L", "C:3", after=40) == pytest.approx(43.3, abs=1e-9) == two.at("W", "C:4", after=40)
    assert two.at("L", "PC", after=40) == pytest.approx(49.3, abs=1e-9)
    assert not two.waits_of("L")


# ---------------------------------------------------------------------------------------------------------------------
# The residual of P3-D1: two waiters on one backbone node whose occupants both leave through it


def residual_case(lanes: int) -> World:
    """A user policy that sends a vehicle to a row another vehicle holds (W59, companion F-34: the reference policies
    never do). O1, on ``W0:0``, and O2, on ``W0:in``, drop pallets off at column 2 of ``SA0.0`` row 3 and of ``SA0.1``
    row 1 and stay in their rows (concluded 21.1 and 25.7). Then W1, on ``A:1``, and W2, on ``A:0``, are given pallets
    for column 1 of the same rows: they come up the aisle and wait for the rows on ``B:4``, between the two junctions
    ``B:3`` and ``B:5``. At 80 both occupants leave towards ``W0:out``, through ``B:4``: O1 is sent to rest on
    ``W0:in``, along the aisle, and O2 on ``W0:out``."""
    w = world(lanes, {"O1": "W0:0", "O2": "W0:in", "W1": "A:1", "W2": "A:0"})
    low, high = w.areas["SA0.0"], w.areas["SA0.1"]

    def script(w: World) -> Generator[Any, Any, None]:
        first = w.assign(w.source.positions[0].pallet, low.position(2, 1), "O1")
        second = w.assign(w.source.positions[1].pallet, high.position(0, 1), "O2")
        yield from until_concluded(w, first)
        yield from until_concluded(w, second)
        w.assign(w.source.positions[2].pallet, low.position(2, 0), "W1")
        w.assign(w.source.positions[3].pallet, high.position(0, 0), "W2")
        yield w.env.timeout(80.0 - w.env.now)
        w.fleet.send(w.vehicles["O1"], w.node("W0:in"), "rest")
        w.fleet.send(w.vehicles["O2"], w.node("W0:out"), "rest")

    return run(w, script)


def test_two_waiters_on_one_backbone_node_do_not_close_a_cycle() -> None:
    """W71 (the maintainer's ruling on F2): the example of the old known limit of P3-D1. Single lane: W1 waits on
    ``B:4`` for ``B:3`` and row 3 and W2 behind it on ``W0:out``; O1 comes out onto ``B:3`` and waits for ``B:4``:
    ``RunFailure`` ``deadlock`` at 84.5 naming O1, W1 and W2. Two lanes: W1 and W2 both wait on ``B:4`` for their rows;
    when an occupant leaves its row's access node the zone is freed while the occupant holds one of its junction's two
    places, so each waiter moves onto its junction (``B:3``, ``B:5``) before its occupant reaches it and needs ``B:4``;
    ``B:4`` empties and every mission concludes. Each waiter waits as W70 says."""
    one = residual_case(1)
    assert deadlock(one) == ("deadlock", ("O1", "W1", "W2"), pytest.approx(84.5, abs=1e-9))
    two = residual_case(2)
    assert two.failure is None
    assert set(two.concluded) == {"O1", "O2", "W1", "W2"}
    assert (two.concluded["W1"], two.concluded["W2"]) == (pytest.approx(91.8, abs=1e-9), pytest.approx(91.8, abs=1e-9))
    on_b4 = [(wait.agv, wait.node, wait.blockers) for wait in two.waits if wait.at == "B:4" and wait.agv[0] == "W"]
    assert on_b4 == [("W1", "B:3", ("O1",)), ("W2", "B:5", ("O2",))]
    for waiter, occupant, junction, access in (("W1", "O1", "B:3", "SA0.0:3.in"), ("W2", "O2", "B:5", "SA0.1:1.in")):
        assert_w70(two, waiter, occupant, "B:4", junction, access)
        assert (
            two.at(waiter, junction, after=80)
            < two.at(occupant, junction, after=80)
            < two.at(occupant, "B:4", after=80)
        )


# ---------------------------------------------------------------------------------------------------------------------
# W69 on the generated network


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
"""The conclusions of H's and M's missions in each W69 case (lanes, deep)."""


@pytest.mark.parametrize("deep", [False, True])
@pytest.mark.parametrize("lanes", [1, 2])
def test_a_pre_empted_rest_move_does_not_stop_on_the_junction_of_its_row(lanes: int, deep: bool) -> None:
    """W69 on the generated network. When M is given its pick-up its move would stop on ``C:2``, the junction of row
    2; with the pick-up in row 2 the fleet predicts ``C:1``, the next node of its route that is not a junction of that
    row. The move goes on to ``C:1``, M's mission starts there, and both missions conclude, with one and two lanes.
    With one lane M waits for the row on ``C:1``, the node before the junction, while H leaves by ``C:2``. With two
    lanes M waits as W70 says: for the row on ``C:1`` only (with `deep`; otherwise H has left the row before M gets
    there), then on the junction ``C:2`` for the connector until H reaches ``C:2``."""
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
    assert_w70(w, "M", "H", "C:1", "C:2", "SA0.0:2.out")
    waits = [(wait.at, wait.node) for wait in w.waits_of("M")]
    assert waits == ([("C:1", "C:2")] if deep else []) + [("C:2", "SA0.0:2.out")]
