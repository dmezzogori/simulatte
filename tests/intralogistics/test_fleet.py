"""The fleet in whole-model runs, restated from 0.18.0's ``test_coordinator.py`` on the new layer (W30): missions and
their times, travels held or rerouted by traffic, the traffic resources a fleet holds, rest and parking after a
mission, charging at rest, energy failures and the stations a charging slot ranks.

Each scenario keeps the network, the starting nodes, the vehicle type and the times of the 0.18.0 test it restates
(acceptance record, Task 14): a warehouse that was the origin of an order is a source :class:`Buffer` on its bay node
with the warehouse's pick time, one that was its destination a sink with its put time, and an order is a transport
request opened at the same time (or a :meth:`Fleet.assign` where the 0.18.0 test drove a fleet that refused to make
way). The vehicle's load and unload times are its base time of the services, so a pick-up still takes the
warehouse's pick time and the vehicle's load time.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.agv import AGV, AGVState, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller, Trigger
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.events import (
    AgvRouted,
    DecisionApplied,
    ChargingStarted,
    MissionConcluded,
)
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.mission import Mission, MissionState
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import (
    EnergyAware,
    NearestIdle,
    NearestParking,
    RoundRobin,
    StayInPlace,
    ThresholdThenFull,
)
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.routing import FastestRouter, Route, Router, RouteRequest
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.traffic import TrafficController, TrafficView

from tests.intralogistics.traffic_support import FullReplay, World, declare

SKU_A = SKU(id="SKU-A", weight=5.0, volume=0.1)

FAST = TrapezoidalProfile(max_speed=10.0, acceleration=1000.0, deceleration=1000.0)
"""Constant-speed profile: 10 m/s, practically instant acceleration and deceleration (0.18.0's ``simple_speed``)."""


def kind(
    speed: Any = FAST,
    *,
    battery_capacity: float | None = 1000.0,
    length: float | None = None,
    load_time: float = 1.0,
    unload_time: float = 1.0,
) -> AGVType:
    """0.18.0's ``_make_agv_type``: a battery of 1000 and a load and an unload time of 1.0 by default. Its battery
    thresholds are gone: thresholds are parameters of the charging slots (§5.7)."""
    return AGVType(
        name="test-type",
        speed_profile=speed,
        battery_capacity=battery_capacity,
        load_time=load_time,
        unload_time=unload_time,
        length=length,
    )


def line(*names: str, spacing: float = 5.0) -> LayoutGraph:
    """Nodes named `names` at ``x = spacing * i`` on a line, joined by two-way arcs."""
    nodes = [Node(id=name, x=spacing * i, y=0.0) for i, name in enumerate(names)]
    return LayoutGraph(nodes, [Arc(source=a, target=b) for a, b in zip(nodes, nodes[1:])])


SIMPLE = ("WH_A_OUT", "CORRIDOR", "WH_B_IN")
"""0.18.0's ``_build_simple_system``: ``WH_A_OUT(0,0) -- CORRIDOR(5,0) -- WH_B_IN(10,0)``."""


@dataclass
class Model:
    """A whole model: the environment, the layout's world, one fleet, its vehicles by id, the buffers, stations and
    areas by name, the coordinator (None for a fleet driven by its commands) and a full replay of every event."""

    env: Environment
    world: World
    fleet: Fleet
    agvs: dict[str, AGV]
    buffers: dict[str, Buffer]
    stations: dict[str, ChargingStation]
    areas: dict[str, ParkingArea]
    coordinator: Coordinator | None
    replay: FullReplay

    def node(self, name: str) -> Node:
        return self.world.node(name)

    def request(self, origin: str = "WH-A", destination: str = "WH-B") -> TransportRequest:
        """A transport request of the first available pallet of `origin` to `destination`."""
        assert self.coordinator is not None
        pallet = self.buffers[origin].available(SKU_A)
        assert pallet is not None
        return self.coordinator.request(pallet, self.buffers[destination])

    def assign(self, agv: str, origin: str = "WH-A", destination: str = "WH-B") -> Mission:
        """A mission of the first available pallet of `origin` to the first free position of `destination`."""
        pallet = self.buffers[origin].available(SKU_A)
        assert pallet is not None
        position = next(p for p in self.buffers[destination].positions if p.pallet is None and p.reserved_by is None)
        return self.fleet.assign(pallet, position, self.agvs[agv])

    def of(self, *types: type, **match: Any) -> list[Any]:
        return [
            event
            for event in self.replay.events
            if isinstance(event, types) and all(getattr(event, name, None) == value for name, value in match.items())
        ]

    def at(self, time: float, action: Any) -> None:
        """Call `action` at the absolute time `time`, from a process."""
        env = self.env

        def later() -> Any:
            yield env.timeout(time - env.now)
            action()

        env.process(later())


def model(
    env: Environment,
    graph: LayoutGraph,
    *,
    vehicles: Mapping[str, str | None],
    agv_type: AGVType | None = None,
    levels: Mapping[str, float] | None = None,
    source: tuple[str, str] | None = ("WH-A", "WH_A_OUT"),
    sink: tuple[str, str] | None = ("WH-B", "WH_B_IN"),
    stock: int | None = None,
    pick_time: float = 1.0,
    put_time: float = 1.0,
    stations: Mapping[str, str] | None = None,
    areas: Mapping[str, tuple[str, int]] | None = None,
    traffic: Any = None,
    router: Router | None = None,
    controller: Controller | None | bool = True,
    capacities: Mapping[str, int] | None = None,
    **network: Any,
) -> Model:
    """`graph` declared on the layout of `env`; a source buffer ``source = (name, node)`` of ``SKU_A`` (capacity 2,
    `pick_time`) and a sink ``sink`` (capacity 2, `put_time`), or, with `stock`, a plain buffer holding `stock` pallets
    and an empty plain one (capacity `stock`); the stations ``name -> node`` (one place each) and the areas ``name ->
    (node, capacity)``; one fleet of the `vehicles` ``id -> start node``, sharing `agv_type` (default :func:`kind`),
    with `levels` set before anything is observed. `traffic` builds the traffic controller from the environment and
    the graph handle. `controller`: True for a coordinator with 0.18.0's defaults (``NearestIdle``, ``StayInPlace``,
    ``ThresholdThenFull(threshold=0.2)`` when there is a station), a :class:`Controller` for a coordinator with it,
    False or None for a fleet without a coordinator, which refuses every make-way request."""
    world = declare(env, graph, capacities=capacities, **network) if capacities else declare(env, graph, **network)
    shared = kind() if agv_type is None else agv_type
    agvs = {
        name: AGV(env=env, agv_type=shared, agv_id=name, initial_node=None if start is None else world.ref(start))
        for name, start in vehicles.items()
    }
    for name, level in (levels or {}).items():
        battery = agvs[name].battery
        assert battery is not None
        battery.level = level
    replay = FullReplay(env, from_snapshot=True)
    buffers: dict[str, Buffer] = {}
    if source is not None:
        name, node = source
        if stock is None:
            buffers[name] = Buffer(
                env=env, name=name, node=world.ref(node), capacity=2, source=[SKU_A], pick_time=pick_time
            )
        else:
            buffers[name] = Buffer(
                env=env, name=name, node=world.ref(node), capacity=stock, initial={SKU_A: stock}, pick_time=pick_time
            )
    if sink is not None:
        name, node = sink
        if stock is None:
            buffers[name] = Buffer(env=env, name=name, node=world.ref(node), capacity=2, sink=True, put_time=put_time)
        else:
            buffers[name] = Buffer(env=env, name=name, node=world.ref(node), capacity=stock, put_time=put_time)
    chargers = {
        name: ChargingStation(env=env, name=name, node=world.ref(node), n_slots=1)
        for name, node in (stations or {}).items()
    }
    parking = {
        name: ParkingArea(env=env, name=name, node=world.ref(node), capacity=n)
        for name, (node, n) in (areas or {}).items()
    }
    controller_: TrafficController | None = None if traffic is None else traffic(env, world.graph)
    fleet = Fleet(
        env=env,
        graph=world.graph,
        vehicles=list(agvs.values()),
        parking_areas=list(parking.values()),
        charging_stations=list(chargers.values()),
        traffic_controller=controller_,
        router=router,
    )
    coordinator: Coordinator | None = None
    if controller is True:
        charging = ThresholdThenFull(threshold=0.2) if chargers else None
        controller = Controller(charging=charging, dispatch=NearestIdle(), rest=StayInPlace())
    if isinstance(controller, Controller):
        coordinator = Coordinator(env=env, fleets=[fleet], controller=controller)
    return Model(env, world, fleet, agvs, buffers, chargers, parking, coordinator, replay)


def reserving(**options: Any) -> Any:
    """A ``ReservationController`` factory for :func:`model`."""
    return lambda env, graph: ReservationController(graph=graph, env=env, **options)


def concluded(m: Model) -> list[tuple[float, str]]:
    """The conclusions of the run: ``(time, vehicle)``."""
    return [(float(e.t), e.agv) for e in m.of(MissionConcluded)]


# --- missions and their times ------------------------------------------------------------------------------


def test_a_held_claim_delays_the_mission_until_released() -> None:
    """The delivery waits at A for B, held by the other vehicle, until that vehicle leaves B at 5; the fleet refuses to
    move it out of the way (no coordinator), as the still fleet of 0.18.0's tests did."""
    env = Environment()
    m = model(
        env,
        line("A", "B", "C", spacing=10.0),
        vehicles={"AGV-1": "A", "AGV-2": "B"},
        agv_type=kind(length=0.0),
        source=("WH-A", "A"),
        sink=("WH-B", "B"),
        traffic=reserving(),
        controller=False,
    )
    env.activate()
    mission = m.assign("AGV-1")
    m.at(5.0, lambda: m.fleet.send(m.agvs["AGV-2"], m.node("C"), "rest"))
    env.run()
    assert mission.state is MissionState.CONCLUDED
    assert mission.concluded_at == 8.01  # left A at 5, the 10 m arc at 6.01, the put and the unload
    assert m.agvs["AGV-1"].current_node == m.node("B")


def test_a_review_reroutes_when_an_alternative_exists() -> None:
    """The standard policy keeps waiting 30, then reroutes around BLOCKED (13.4 m against 10, within 1.5); the idle
    blocker is not moved (no coordinator)."""
    env = Environment()
    start, blocked = Node(id="START", x=0.0, y=0.0), Node(id="BLOCKED", x=5.0, y=0.0)
    alt, end = Node(id="ALT", x=8.0, y=4.0), Node(id="END", x=10.0, y=0.0)
    graph = LayoutGraph(
        [start, blocked, alt, end], [Arc(start, blocked), Arc(blocked, end), Arc(start, alt), Arc(alt, end)]
    )
    m = model(
        env,
        graph,
        vehicles={"blocker": "BLOCKED", "traveler": "START"},
        agv_type=kind(length=0.0),
        source=("WH-START", "START"),
        sink=("WH-END", "END"),
        traffic=reserving(derive_corridors=False),
        controller=False,
    )
    env.run(until=0.001)
    mission = m.assign("traveler", "WH-START", "WH-END")
    env.run(until=200.0)
    traveler = m.agvs["traveler"]
    assert mission.state is MissionState.CONCLUDED
    assert traveler.state is AGVState.IDLE and traveler.current_node == m.node("END")
    assert [(e.t, e.reason, e.nodes) for e in m.of(AgvRouted, agv="traveler")][:2] == [
        (2.001, "travel", ("START", "BLOCKED", "END")),
        (32.001, "blocked", ("START", "ALT", "END")),
    ]


def test_the_traveler_waits_and_then_proceeds() -> None:
    """The blocker leaves CHOKE for SIDE at 4.001: the traveler, waiting at START, proceeds and delivers at END."""
    env = Environment()
    start, choke = Node(id="START", x=0.0, y=0.0), Node(id="CHOKE", x=5.0, y=0.0)
    end, side = Node(id="END", x=10.0, y=0.0), Node(id="SIDE", x=5.0, y=5.0)
    graph = LayoutGraph([start, choke, end, side], [Arc(start, choke), Arc(choke, end), Arc(choke, side)])
    m = model(
        env,
        graph,
        vehicles={"blocker": "CHOKE", "high": "START"},
        agv_type=kind(length=0.0),
        source=("WH-START", "START"),
        sink=("WH-END", "END"),
        traffic=reserving(priority_fn=lambda agv: 10.0 if agv.agv_id == "high" else 0.0),
        controller=False,
    )
    env.run(until=0.001)
    m.at(4.001, lambda: m.fleet.send(m.agvs["blocker"], m.node("SIDE"), "rest"))
    mission = m.assign("high", "WH-START", "WH-END")
    env.run(until=200.0)
    assert mission.state is MissionState.CONCLUDED and mission.concluded_at == 7.011
    assert m.agvs["high"].current_node == m.node("END")


def test_an_arc_speed_limit_slows_the_mission() -> None:
    """A 2 m/s limit on the only arc: the delivery ends at 9.0 instead of 5.0 (pick 1, load 1, the 10 m arc, put 1,
    unload 1)."""
    times = []
    for limit in (None, 2.0):
        env = Environment()
        a, b = Node(id="A", x=0.0, y=0.0), Node(id="B", x=10.0, y=0.0)
        m = model(
            env,
            LayoutGraph([a, b], [Arc(a, b, speed_limit=limit)]),
            vehicles={"AGV-1": "A"},
            source=("WH-A", "A"),
            sink=("WH-B", "B"),
        )
        m.request()
        env.run()
        ((time, _),) = concluded(m)
        times.append(time)
    assert times == [5.01, pytest.approx(9.002, abs=1e-12)]


def test_the_starting_node_is_held_from_activation() -> None:
    """At activation the vehicle holds its starting node in the ``ReservationController``."""
    env = Environment()
    m = model(
        env,
        line("START", "END", spacing=10.0),
        vehicles={"AGV-1": "START"},
        agv_type=kind(length=1.0),
        source=None,
        sink=("WH", "START"),
        traffic=reserving(),
    )
    env.run(until=0.001)
    traffic = m.fleet.traffic_controller
    assert isinstance(traffic, ReservationController)
    assert traffic.view.holders(m.node("START")) == (m.agvs["AGV-1"],)
    assert env.entities.bind_node(m.node("START")).reserved_by == ["AGV-1"]


def test_a_vehicle_without_a_node_is_not_placed() -> None:
    env = Environment()
    m = model(
        env,
        LayoutGraph([Node(id="A", x=0.0, y=0.0)], []),
        vehicles={"no-node": None, "with-node": "A"},
        agv_type=kind(length=1.0),
        source=None,
        sink=("WH", "A"),
        traffic=reserving(node_capacity=2),
    )
    env.run(until=0.001)
    traffic = m.fleet.traffic_controller
    assert isinstance(traffic, ReservationController)
    assert traffic.view.holders(m.node("A")) == (m.agvs["with-node"],)


@pytest.mark.parametrize(
    "slots",
    [
        pytest.param(lambda: Controller(dispatch=NearestIdle()), id="NearestIdle"),
        pytest.param(lambda: Controller(dispatch=RoundRobin()), id="RoundRobin"),
        pytest.param(lambda: Controller(rest=StayInPlace()), id="StayInPlace"),
        pytest.param(lambda: Controller(rest=NearestParking()), id="NearestParking"),
        pytest.param(lambda: Controller(charging=ThresholdThenFull(threshold=0.2)), id="ThresholdThenFull"),
        pytest.param(lambda: Controller(charging=EnergyAware()), id="EnergyAware"),
    ],
)
@pytest.mark.parametrize("reservation", [False, True], ids=["free_flow", "reservation"])
def test_the_stock_slots_leave_out_a_vehicle_without_a_node(slots: Any, reservation: bool) -> None:
    """The review's model (plan 1, I3): ``ghost`` without a node, ``real`` on ``WH_B_IN``, one request at 0, and
    ``ghost`` raised ``VEHICLE_IDLE`` at 0 with a tenth of its battery (as a user's ``raise_trigger`` may), so that
    every slot reads it. The view lists neither as idle nor ready a vehicle without a node, and the rest slots do not
    examine it: no slot asks for its node (``RuntimeError: ghost has no current node`` before), and the request is
    served by ``real`` under a dispatch slot. 0.18.0's policies skipped such a vehicle in the same way. Under
    ``ReservationController`` too (vehicles of length 1.0), where the end of the round passes ``ghost`` to the traffic
    controller's ``idle``."""
    env = Environment()
    m = model(
        env,
        line(*SIMPLE),
        vehicles={"ghost": None, "real": "WH_B_IN"},
        agv_type=kind(length=1.0) if reservation else None,
        levels={"ghost": 100.0},
        stations={"CS": "CORRIDOR"},
        traffic=reserving() if reservation else None,
        controller=slots(),
    )
    assert m.coordinator is not None
    ghost = m.agvs["ghost"]
    m.coordinator.raise_trigger(Trigger.VEHICLE_IDLE, ghost)
    m.at(0.0, m.request)
    env.run(until=100.0)
    assert env.failure is None and ghost.current_node is None
    view = m.coordinator.view
    assert ghost not in view.idle_vehicles() and ghost not in view.ready_vehicles()
    served = m.coordinator.controller.dispatch is not None
    assert [agv for _, agv in concluded(m)] == (["real"] if served else [])


def test_a_concluded_mission_keeps_the_destination_node_held() -> None:
    """At the end of a mission the vehicle keeps the node it stands on, and only it."""
    env = Environment()
    m = model(
        env,
        line("ORIGIN", "DEST", spacing=10.0),
        vehicles={"AGV-1": "ORIGIN"},
        agv_type=kind(length=0.0),
        source=("WH-ORIGIN", "ORIGIN"),
        sink=("WH-DEST", "DEST"),
        pick_time=0.0,
        put_time=0.0,
        traffic=reserving(),
        controller=Controller(dispatch=NearestIdle()),
    )
    m.request("WH-ORIGIN", "WH-DEST")
    env.run()
    traffic = m.fleet.traffic_controller
    assert isinstance(traffic, ReservationController)
    assert concluded(m) == [(3.01, "AGV-1")]
    assert m.agvs["AGV-1"].current_node == m.node("DEST")
    assert traffic.view.holders(m.node("ORIGIN")) == ()
    assert traffic.view.holders(m.node("DEST")) == (m.agvs["AGV-1"],)


def test_a_vehicle_reports_its_utilization_and_time_allocation_after_a_mission() -> None:
    """0.18.0's fleet aggregates (``fleet_utilization``, ``fleet_time_allocation``, ``agv_report``) are gone with its
    coordinator (§5.8); each vehicle reports its own: a utilization in (0, 1] and shares summing to one, over
    a run that ends at 5.01."""
    env = Environment()
    m = model(env, line(*SIMPLE), vehicles={"AGV-1": "WH_A_OUT"})
    m.request()
    env.run()
    agv = m.agvs["AGV-1"]
    assert env.now == 5.01
    assert 0.0 < agv.utilization() <= 1.0
    assert sum(agv.time_allocation().values()) == pytest.approx(1.0, abs=0.01)
    assert agv.state is AGVState.IDLE


# --- rest and parking --------------------------------------------------------------------------------------


def test_a_vehicle_goes_to_park_after_its_delivery() -> None:
    """``NearestParking`` sends the vehicle to the area on PARK once it is idle at B."""
    env = Environment()
    m = model(
        env,
        line("A", "B", "PARK", spacing=10.0),
        vehicles={"AGV-1": "A"},
        source=("WH-A", "A"),
        sink=("WH-B", "B"),
        areas={"P1": ("PARK", 2)},
        controller=Controller(dispatch=NearestIdle(), rest=NearestParking()),
    )
    m.request()
    env.run()
    agv = m.agvs["AGV-1"]
    assert concluded(m) == [(5.01, "AGV-1")]
    assert agv.state is AGVState.IDLE and agv.current_node == m.node("PARK")
    assert m.areas["P1"].snapshot()["parked"] == ["AGV-1"]
    assert [(e.t, e.reason) for e in m.of(AgvRouted)] == [(2.0, "travel"), (5.01, "rest")]


def test_a_parking_area_without_a_route_leaves_the_vehicle_where_it_delivered() -> None:
    """No arc reaches PARK: ``NearestParking`` finds no area with a route and the vehicle stays idle at B."""
    env = Environment()
    a, b, park = Node(id="A", x=0.0, y=0.0), Node(id="B", x=10.0, y=0.0), Node(id="PARK", x=20.0, y=0.0)
    m = model(
        env,
        LayoutGraph([a, b, park], [Arc(a, b)]),
        vehicles={"AGV-1": "A"},
        source=("WH-A", "A"),
        sink=("WH-B", "B"),
        areas={"P1": ("PARK", 2)},
        controller=Controller(dispatch=NearestIdle(), rest=NearestParking()),
    )
    m.request()
    env.run()
    agv = m.agvs["AGV-1"]
    assert concluded(m) == [(5.01, "AGV-1")]
    assert agv.state is AGVState.IDLE and agv.current_node == m.node("B")
    assert [e.reason for e in m.of(AgvRouted)] == ["travel"]


def test_a_rest_move_beyond_the_battery_fails_the_run() -> None:
    """The vehicle has 240 of 1000 after its delivery and ``NearestParking`` sends it 300 m to PARK: the run fails at
    the first arc of the move, with the vehicle on the node it left (design §5.7)."""
    env = Environment()
    a, b, park = Node(id="A", x=0.0, y=0.0), Node(id="B", x=10.0, y=0.0), Node(id="PARK", x=310.0, y=0.0)
    m = model(
        env,
        LayoutGraph([a, b, park], [Arc(a, b), Arc(b, park)]),
        vehicles={"AGV-1": "A"},
        levels={"AGV-1": 250.0},
        source=("WH-A", "A"),
        sink=("WH-B", "B"),
        areas={"P1": ("PARK", 2)},
        controller=Controller(dispatch=NearestIdle(), rest=NearestParking()),
    )
    m.request()
    with pytest.raises(RunFailure) as caught:
        env.run()
    agv = m.agvs["AGV-1"]
    assert concluded(m) == [(8.00625, "AGV-1")]  # the delivery succeeded
    assert caught.value.kind == "battery_depleted"
    assert dict(caught.value.diagnosis.detail or {})["arc"] == "B->PARK"
    assert agv.state is AGVState.UNLOADED_TRAVEL and agv.current_node == m.node("B")


# --- energy and charging at rest ---------------------------------------------------------------------------


def test_a_battery_that_cannot_cover_the_first_arc_fails_the_run() -> None:
    """1 of 100 left: the run fails at the end of the first loaded arc, with the vehicle on the node it left and the
    mission in loaded travel (design §5.7)."""
    env = Environment()
    m = model(
        env,
        line(*SIMPLE),
        vehicles={"AGV-1": "WH_A_OUT"},
        agv_type=kind(battery_capacity=100.0),
        levels={"AGV-1": 1.0},
    )
    m.request()
    with pytest.raises(RunFailure) as caught:
        env.run()
    agv = m.agvs["AGV-1"]
    assert caught.value.kind == "battery_depleted" and caught.value.diagnosis.vehicles == ("AGV-1",)
    assert agv.state is AGVState.LOADED_TRAVEL and agv.battery is not None and agv.battery.level == 1.0
    mission = m.fleet.current(agv)
    assert mission is not None and mission.state is MissionState.LOADED_TRAVEL


def test_a_low_battery_after_a_mission_is_charged_at_rest() -> None:
    """25 of 100 before the delivery, 15 after it: ``ThresholdThenFull(threshold=0.2)`` charges the idle vehicle at the
    station on CORRIDOR, to full."""
    env = Environment()
    m = model(
        env,
        line(*SIMPLE),
        vehicles={"AGV-1": "WH_A_OUT"},
        agv_type=kind(battery_capacity=100.0),
        levels={"AGV-1": 25.0},
        stations={"CS-1": "CORRIDOR"},
    )
    request = m.request()
    env.run()
    agv = m.agvs["AGV-1"]
    assert request.mission is not None and request.mission.state is MissionState.CONCLUDED
    assert agv.state is AGVState.IDLE
    assert agv.battery is not None and agv.battery.level / agv.battery.capacity > 0.2
    assert [(e.t, e.agv, e.station) for e in m.of(ChargingStarted)] == [(11.345333333333333, "AGV-1", "CS-1")]


def test_a_vehicle_critical_at_its_destination_delivers_then_charges() -> None:
    """7 of 100 at S, 2 left at D after the 5 m loaded arc: the vehicle delivers, then charges at the station on D
    (``ThresholdThenFull(threshold=0.05)``; the type's critical threshold is gone, §5.7)."""
    env = Environment()
    m = model(
        env,
        line("S", "D"),
        vehicles={"AGV-1": "S"},
        agv_type=kind(battery_capacity=100.0, load_time=0.0, unload_time=0.0),
        levels={"AGV-1": 7.0},
        source=("WH-O", "S"),
        sink=("WH-D", "D"),
        stations={"CS": "D"},
        controller=Controller(charging=ThresholdThenFull(threshold=0.05), dispatch=NearestIdle()),
    )
    m.request("WH-O", "WH-D")
    env.run()
    log = [e.type_name for e in m.replay.events if e.type_name in ("mission.concluded", "charging.started")]
    assert log == ["mission.concluded", "charging.started"]
    assert m.stations["CS"].total_recharges == 1


def test_a_charge_beyond_the_battery_fails_the_run() -> None:
    """20 of 100: the delivery A -> B leaves 10, the charging slot sends the vehicle to the only station, 90 m on, and
    the battery is emptied on the arc B -> CS.

    The threshold is 0.15, not 0.18.0's 0.2: the charging slot also decides before a mission starts (§5.4), and at 0.2
    the ready vehicle, at 20 of 100, would go to charge before its delivery."""
    env = Environment()
    a, b, cs = Node(id="A", x=0.0, y=0.0), Node(id="B", x=10.0, y=0.0), Node(id="CS", x=100.0, y=0.0)
    m = model(
        env,
        LayoutGraph([a, b, cs], [Arc(a, b), Arc(b, cs)]),
        vehicles={"AGV-1": "A"},
        agv_type=kind(battery_capacity=100.0),
        levels={"AGV-1": 20.0},
        source=("WH-A", "A"),
        sink=("WH-B", "B"),
        stations={"CS-1": "CS"},
        controller=Controller(charging=ThresholdThenFull(threshold=0.15), dispatch=NearestIdle(), rest=StayInPlace()),
    )
    m.request()
    with pytest.raises(RunFailure) as caught:
        env.run()
    assert concluded(m) == [(9.006, "AGV-1")]
    assert caught.value.kind == "battery_depleted"
    assert dict(caught.value.diagnosis.detail or {})["arc"] == "B->CS"


def test_a_station_without_a_route_is_not_chosen() -> None:
    """25 of 100, 15 after the delivery A -> B: the only station stands on a node no arc reaches, so the charging slot
    answers nothing and the vehicle stays idle where it delivered."""
    env = Environment()
    a, b, cs = Node(id="A", x=0.0, y=0.0), Node(id="B", x=10.0, y=0.0), Node(id="CS", x=100.0, y=100.0)
    m = model(
        env,
        LayoutGraph([a, b, cs], [Arc(a, b)]),
        vehicles={"AGV-1": "A"},
        agv_type=kind(battery_capacity=100.0),
        levels={"AGV-1": 25.0},
        source=("WH-A", "A"),
        sink=("WH-B", "B"),
        stations={"CS-1": "CS"},
    )
    m.request()
    env.run()
    agv = m.agvs["AGV-1"]
    assert concluded(m) == [(8.00625, "AGV-1")]
    assert agv.state is AGVState.IDLE and agv.current_node == m.node("B")
    assert m.of(ChargingStarted) == []


def slow_arm(env: Environment, *, router: Router | None = None, at: str = "S", **options: Any) -> Model:
    """0.18.0's ``_slow_arm_world``: a vehicle at ``S`` (100 of 1000, below the slot's threshold); ``P`` is 10 m away
    behind a 0.5 m/s limit (20 s), ``Q`` 15 m away (1.5 s at 10 m/s), ``E`` 10 m beyond ``P`` and 25 m beyond ``Q``,
    ``R`` 25 m beyond ``E``; the stations ``CS-P`` and ``CS-Q`` stand on ``P`` and ``Q``, unless `options` gives
    others. The charging slot is ``ThresholdThenFull()``; no buffer."""
    s, p, q = Node(id="S", x=0.0, y=0.0), Node(id="P", x=10.0, y=0.0), Node(id="Q", x=0.0, y=15.0)
    e, r, t = Node(id="E", x=20.0, y=0.0), Node(id="R", x=20.0, y=25.0), Node(id="T", x=30.0, y=0.0)
    arcs = [Arc(s, p, speed_limit=0.5), Arc(s, q), Arc(p, e), Arc(q, e, length=25.0), Arc(e, r), Arc(e, t)]
    options.setdefault("stations", {"CS-P": "P", "CS-Q": "Q"})
    return model(
        env,
        LayoutGraph([s, p, q, e, r, t], arcs),
        vehicles={"AGV-1": at},
        levels={"AGV-1": 100.0},
        source=None,
        sink=None,
        router=router,
        controller=Controller(charging=ThresholdThenFull()),
        **options,
    )


def charged_at(m: Model) -> list[tuple[str, ...]]:
    """Ask the charging slot for the idle vehicle at 0 and return the subjects of the decisions applied."""
    assert m.coordinator is not None
    m.env.activate()
    m.coordinator.raise_trigger(Trigger.VEHICLE_IDLE, m.agvs["AGV-1"])
    m.env.run(until=0.5)
    return [tuple(e.subjects) for e in m.of(DecisionApplied)]


def test_stations_rank_by_the_routers_cost() -> None:
    """By distance ``CS-P`` (10 m) comes first; by time ``CS-Q`` (1.5 s against 20 s)."""
    assert charged_at(slow_arm(Environment())) == [("AGV-1", "CS-P")]
    assert charged_at(slow_arm(Environment(), router=FastestRouter())) == [("AGV-1", "CS-Q")]


def test_stations_at_equal_cost_keep_the_fleets_order() -> None:
    """From ``E`` the stations on ``P`` and ``T`` are both 10 m away: the first of the fleet's order is taken."""
    first = slow_arm(Environment(), at="E", stations={"CS-T": "T", "CS-P": "P", "CS-Q": "Q"})
    assert charged_at(first) == [("AGV-1", "CS-T")]
    second = slow_arm(Environment(), at="E", stations={"CS-Q": "Q", "CS-P": "P", "CS-T": "T"})
    assert charged_at(second) == [("AGV-1", "CS-P")]


def test_an_invalid_route_fails_the_charging_decision_naming_the_router() -> None:
    """A router whose answer visits a node twice: the charging slot's route query raises the ``ValueError`` of a
    travel's route, as 0.18.0's charger estimate did."""

    class Detour:
        def route(self, request: RouteRequest, view: TrafficView) -> Route | None:
            return Route((request.origin, request.origin, request.destination), 1.0)

    with pytest.raises(ValueError, match="Detour returned an invalid route from S to P: it visits a node twice"):
        charged_at(slow_arm(Environment(), router=Detour()))


@pytest.mark.parametrize("router", [None, FastestRouter()], ids=["shortest", "fastest"])
def test_a_vehicle_at_zero_on_its_station_has_no_route_elsewhere_and_does_not_fail(router: Router | None) -> None:
    """A vehicle at a level of exactly 0 on the node of its fleet's station can charge there and move nowhere: the
    fleet's route check refuses a move or a mission elsewhere with ``unreachable``, under a router by length and one
    by time alike, and the run does not fail (the query is not a request to move, ``AGV._stranded_on_station``)."""
    from simulatte.intralogistics.control import InvalidDecision
    from tests.intralogistics.pallet_support import line_world

    w = line_world(vehicles={"vehicle-0": "N2"}, levels={"vehicle-0": 0.0}, stations={"CS": ("N2", 1)}, router=router)
    agv = w.agvs["vehicle-0"]
    with pytest.raises(InvalidDecision) as moved:
        w.fleet.send(agv, w.nodes["N3"], "rest")
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    with pytest.raises(InvalidDecision) as assigned:
        w.fleet.assign(pallet, w.sink.positions[0], agv)
    assert moved.value.rule == assigned.value.rule == "unreachable"
    assert w.env.failure is None and agv.current_node == w.nodes["N2"] and w.fleet.queue(agv) == ()
