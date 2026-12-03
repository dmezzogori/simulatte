"""Fleet collectors on the event bus (spec §12.1-§12.3, §13, D52; design §6.6, the generic part).

``FleetKPIs``, ``TrafficKPIs`` and ``FleetTimeSeries`` are bound to a ``Fleet``. ``OrderEMACollector`` is bound to a
0.18.0 ``FleetCoordinator``: its three tests stay on the old builder and go with it in Task 18 (plan 1c)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import pytest

from simulatte._wire import FrozenMap
from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics import (
    AGV,
    AGVState,
    AGVType,
    Arc,
    Buffer,
    ChargingStation,
    Controller,
    Coordinator,
    Fleet,
    FleetCoordinator,
    FleetKPIs,
    FleetTimeSeries,
    LayoutGraph,
    NearestIdle,
    Node,
    OrderEMACollector,
    TrafficKPIs,
    TransferOrder,
)
from simulatte.intralogistics.coordinator import TransportRequest
from simulatte.intralogistics.agv import BUSY_STATES
from simulatte.intralogistics.control import Assign
from simulatte.intralogistics.builders import SimpleSystem, _legacy_simple_system, build_simple_system
from simulatte.intralogistics.events import (
    AgvBatteryChanged,
    AgvRouted,
    AgvStateChanged,
    MissionConcluded,
    MissionStateChanged,
    OrderStatusChanged,
    TrafficDeadlock,
    TrafficWaitEnded,
    TrafficWaitStarted,
    TrafficWaitStuck,
)
from simulatte.intralogistics.pallet import Operation, Pallet, Phase, Position, Service
from simulatte.layout import Explicit, NodeRef
from simulatte.layout.binding import ComponentKind, register_kind
from simulatte.typing import ProcessGenerator

from tests.intralogistics.pallet_support import SKU_A, builder_type, line_world

EMA_FIELDS = (
    "ema_fulfillment_time",
    "ema_dispatch_delay",
    "ema_travel_time_empty",
    "ema_travel_time_loaded",
    "ema_late_orders",
)
ROLES = ("WH_A_OUT", "N1", "N2", "N3", "WH_B_IN")  # the nodes of the builder's line, in line order


def _two_orders(env: Environment, **options: Any) -> tuple[FleetCoordinator, list[TransferOrder]]:
    """One AGV and two orders submitted before activation: the second waits in the pending queue (old layer)."""
    coordinator, _, wh_a, wh_b, _ = _legacy_simple_system(env, n_agvs=1, layout=env.layout, **options)
    sku_a, sku_b = list(wh_a.inventory)
    orders = [
        coordinator.create_order(sku=sku_a, quantity=2, origin=wh_a, destination=wh_b),
        coordinator.create_order(sku=sku_b, quantity=3, origin=wh_a, destination=wh_b, due_date=1.0),
    ]
    for order in orders:
        coordinator.submit(order)
    return coordinator, orders


def _times(order: TransferOrder) -> tuple[float, float, float, float]:
    """``(created_at, dispatched_at, picked_at, delivered_at)`` of a completed order."""
    assert order.dispatched_at is not None and order.picked_at is not None and order.delivered_at is not None
    return order.created_at, order.dispatched_at, order.picked_at, order.delivered_at


def _declare_lines(env: Environment, *prefixes: str) -> None:
    """Declare the builder's line once per prefix, its node ids prefixed, as the network of `env`'s layout: the
    network of several builder systems in one environment."""
    nodes: list[Node] = []
    arcs: list[Arc] = []
    for prefix in prefixes:
        line = [Node(f"{prefix}{role}", 5.0 * i, 0.0) for i, role in enumerate(ROLES)]
        nodes += line
        arcs += [Arc(a, b) for a, b in zip(line, line[1:], strict=False)]
    env.layout.set_network(Explicit(LayoutGraph(nodes, arcs)))


def _roles(env: Environment, prefix: str) -> dict[str, NodeRef]:
    """The ``nodes`` mapping of the builder for the line of `prefix` declared by `_declare_lines`."""
    return {role: env.layout.node(f"{prefix}{role}") for role in ROLES}


def _stream(env: Environment, system: SimpleSystem, stream: str) -> ProcessGenerator:
    """A transfer of a product drawn from `stream` every 3 to 12 time units."""
    skus = list(system.source.source)
    rng = env.rng(stream)
    while True:
        yield env.timeout(rng.uniform(3.0, 12.0))
        system.transfer(rng.choice(skus))


# ---------------------------------------------------------------------------------------------------------
# Default EMA collector
# ---------------------------------------------------------------------------------------------------------


def test_default_metrics_opt_out() -> None:
    env = Environment()
    env.layout.set_network(Explicit(LayoutGraph([Node("A", 0.0, 0.0)], [])))
    fleet = FleetCoordinator(
        env=env, graph=env.layout.graph(), fleet=[], warehouses=[], charging_stations=[], default_metrics=False
    )
    assert fleet.metrics is None
    assert env.collectors == ()
    assert not env.wants(OrderStatusChanged)  # nothing listens: the unobserved fast path stays


def test_default_order_ema_collector() -> None:
    env = Environment()
    coordinator, (first, second) = _two_orders(env)
    metrics = coordinator.metrics
    assert isinstance(metrics, OrderEMACollector)
    assert metrics.scope is coordinator and metrics.alpha == 0.01
    assert env.collectors == (metrics,)
    assert all(getattr(metrics, name) is None for name in EMA_FIELDS)  # no order completed yet
    env.run()

    c1, d1, p1, v1 = _times(first)
    c2, d2, p2, v2 = _times(second)
    assert d2 == v1  # the second order waited for the only AGV

    def ema(a: float, b: float) -> float:
        return a + 0.01 * (b - a)  # the first order seeds the average

    assert metrics.ema_fulfillment_time == ema(v1 - c1, v2 - c2)
    assert metrics.ema_dispatch_delay == ema(d1 - c1, d2 - c2)
    assert metrics.ema_travel_time_empty == ema(p1 - d1, p2 - d2)
    assert metrics.ema_travel_time_loaded == ema(v1 - p1, v2 - p2)
    assert metrics.ema_late_orders == ema(0.0, 1.0)  # the second is late, the first has no due date
    assert metrics.scalars() == {}  # the EMAs are attributes, not window KPIs


def test_order_ema_collector_attached_by_hand() -> None:
    env = Environment()
    coordinator, _, wh_a, wh_b, graph = _legacy_simple_system(env, n_agvs=1, layout=env.layout)
    other = FleetCoordinator(
        env=env, graph=graph, fleet=[], warehouses=[], charging_stations=[], default_metrics=False, name="other"
    )
    mine = OrderEMACollector(other, alpha=1.0).attach(env)
    sku = next(iter(wh_a.inventory))
    order = coordinator.create_order(sku=sku, quantity=1, origin=wh_a, destination=wh_b)
    coordinator.submit(order)
    env.run()

    assert order.delivered_at is not None
    assert all(getattr(mine, name) is None for name in EMA_FIELDS)  # another fleet's order
    metrics = OrderEMACollector(coordinator, alpha=1.0).attach(env)
    late = coordinator.create_order(sku=sku, quantity=1, origin=wh_a, destination=wh_b, due_date=env.now)
    coordinator.submit(late)
    env.run()
    created, dispatched, picked, delivered = _times(late)
    assert metrics.ema_fulfillment_time == delivered - created
    assert metrics.ema_dispatch_delay == dispatched - created
    assert metrics.ema_travel_time_empty == picked - dispatched
    assert metrics.ema_travel_time_loaded == delivered - picked
    assert metrics.ema_late_orders == 1.0


# ---------------------------------------------------------------------------------------------------------
# The scripted world of the fleet collectors
# ---------------------------------------------------------------------------------------------------------


class Steady:
    """One metre per second, whatever the load, the level and the limit: the times of a run are its distances."""

    def travel_time(
        self, distance: float, load_weight: float = 0.0, battery_level: float = 1.0, speed_limit: float | None = None
    ) -> float:
        return distance


class Shelf(Buffer, kind="collector_test_shelf"):
    """A buffer under a kind of its own: not of kind ``buffer``, so ``buffer_fill_ts`` leaves it out."""

    state_schema = Buffer.state_schema


register_kind(ComponentKind("collector_test_shelf", nodes=("node",)))


class Truck(Buffer):
    """A sink whose drop-off starts with a phase inside it: 3.0 s and 6.0 m (``travel_in``)."""

    def service(self, position: Position, pallet: Pallet, agv: AGV, operation: Operation) -> Service:
        base = super().service(position, pallet, agv, operation)
        if operation == "drop_off":
            return Service(extra=base.extra, before=Phase("travel_in", 3.0, 6.0))
        return base


@dataclass
class Scripted:
    """The scripted world: ``A(0,0) -- B(10,0) -- C(20,0) -- D(30,0)`` and ``S(10,10)`` on a spur of ``B``; a source
    ``SRC`` of ``A`` at ``A`` (pick time 2.0), a sink ``SINK`` at ``C`` (put time 1.0), the :class:`Truck` ``TRUCK`` at
    ``D``, a station ``CS`` at ``S``, and the fleet ``fleet`` of ``v0`` (at ``A``) and ``v1`` (at ``S``): one metre
    per second, one unit of energy per metre, a battery of 100, load and unload times of 1.0, ten units of charge per
    second; under a coordinator whose only slot is ``NearestIdle``. ``events`` records every ``agv.state_changed``."""

    env: Environment
    fleet: Fleet
    coordinator: Coordinator
    agvs: dict[str, AGV]
    holders: dict[str, Buffer]
    station: ChargingStation
    events: list[Any]

    def at(self, time: float, action: Any) -> None:
        env = self.env

        def later() -> ProcessGenerator:
            yield env.timeout(time - env.now)
            action()

        env.process(later())

    def request(self, destination: str) -> TransportRequest:
        source = self.holders["SRC"]
        pallet = source.available(SKU_A)
        assert pallet is not None
        return self.coordinator.request(pallet, self.holders[destination])

    def charge(self, agv: str) -> None:
        self.fleet.charge(self.agvs[agv], self.station, 1.0)

    def node(self, name: str) -> Node:
        """The canonical node `name` of the fleet's graph."""
        return next(node for node in self.fleet.graph.nodes if node.id == name)


def scripted(
    *,
    warmup: float = 0.0,
    starts: dict[str, str] | None = None,
    levels: dict[str, float] | None = None,
    idle_power: float = 0.0,
) -> Scripted:
    env = Environment(debug=True)
    env.configure_kpis(warmup=warmup)
    events: list[Any] = []
    env.bus.subscribe(events.append, (AgvStateChanged,))
    line = [Node(name, 10.0 * i, 0.0) for i, name in enumerate("ABCD")]
    spur = Node("S", 10.0, 10.0)
    arcs = [Arc(a, b) for a, b in zip(line, line[1:])] + [Arc(line[1], spur)]
    env.layout.set_network(Explicit(LayoutGraph([*line, spur], arcs)))
    ref = env.layout.node
    kind = AGVType(
        name="steady",
        speed_profile=Steady(),
        battery_capacity=100.0,
        weight_capacity=100.0,
        volume_capacity=1.0,
        recharge_fn=lambda current, target: (target - current) / 10.0,
        load_time=1.0,
        unload_time=1.0,
        idle_power=idle_power,
    )
    agvs = {
        name: AGV(env=env, agv_type=kind, agv_id=name, initial_node=ref(node))
        for name, node in (starts or {"v0": "A", "v1": "S"}).items()
    }
    for name, level in (levels or {}).items():
        battery = agvs[name].battery
        assert battery is not None
        battery.level = level
    holders = {
        "SRC": Buffer(env=env, name="SRC", node=ref("A"), capacity=2, source=[SKU_A], pick_time=2.0),
        "SINK": Buffer(env=env, name="SINK", node=ref("C"), capacity=2, sink=True, put_time=1.0),
        "TRUCK": Truck(env=env, name="TRUCK", node=ref("D"), capacity=2, sink=True),
    }
    station = ChargingStation(env=env, name="CS", node=ref("S"), n_slots=1)
    fleet = Fleet(
        env=env, graph=env.layout.graph(), vehicles=list(agvs.values()), charging_stations=[station], name="fleet"
    )
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle()))
    return Scripted(env, fleet, coordinator, agvs, holders, station, events)


def two_missions(world: Scripted) -> None:
    """``v0`` carries the pallet requested at 0 from ``SRC`` to ``SINK``: it picks at ``A`` (2.0 + 1.0, the pallet on
    board at 3), travels 20 m to ``C`` (23) and puts (1.0 + 1.0): concluded at 25. ``v1`` charges from 50 to 100 from
    0 to 5, is sent from its station to ``B`` at 6 (16) and there takes the pallet requested at 2 into ``TRUCK``: 10 m
    to ``A`` (26), the pick (on board at 29), 30 m to ``D`` (59), the truck's 3.0 s and 6.0 m inside (62) and the
    unload (63)."""
    world.request("SINK")
    world.at(0.0, lambda: world.charge("v1"))
    world.at(2.0, lambda: world.request("TRUCK"))
    world.at(6.0, lambda: world.fleet.send(world.agvs["v1"], world.node("B"), "rest"))


def shares(world: Scripted, start: float, end: float) -> dict[str, float]:
    """The share of the fleet's vehicles in each state over ``[start, end)``, from the recorded ``agv.state_changed``
    events (every vehicle starts ``IDLE``), computed apart from the collector."""
    spent = {state.name: 0.0 for state in AGVState}
    for agv in world.agvs:
        state, since = "IDLE", start
        for event in (e for e in world.events if e.agv == agv):
            t = min(max(float(event.t), start), end)
            spent[state] += t - since
            state, since = event.state, t
        spent[state] += end - since
    return {name: value / (len(world.agvs) * (end - start)) for name, value in spent.items()}


# ---------------------------------------------------------------------------------------------------------
# Fleet KPIs
# ---------------------------------------------------------------------------------------------------------


TIME_KPIS = tuple(f"time_{state.name.lower()}" for state in AGVState)


def test_fleet_kpis_of_a_scripted_run() -> None:
    world = scripted(levels={"v1": 50.0})
    kpis = FleetKPIs(world.fleet).attach(world.env)
    two_missions(world)
    world.env.run(until=70)

    values = {key.removeprefix("fleet/"): value for key, value in kpis.scalars().items()}
    expected_shares = shares(world, 0.0, 70.0)
    assert {name: values[name] for name in TIME_KPIS} == pytest.approx(
        {f"time_{name.lower()}": share for name, share in expected_shares.items()}, rel=1e-12
    )
    # by hand: v0 loaded 3-23, v1 to B 6-16 and to A 16-26, loaded 29-59; services 0-3, 23-25, 26-29, 59-63; the charge
    # 0-5; idle the rest (v0 25-70, v1 5-6 and 63-70)
    assert {name: values[name] for name in TIME_KPIS} == pytest.approx(
        {
            "time_idle": 53 / 140,
            "time_unloaded_travel": 20 / 140,
            "time_loaded_travel": 50 / 140,
            "time_service": (3 + 2 + 3 + 4) / 140,
            "time_traffic_wait": 0.0,
            "time_operational_wait": 0.0,
            "time_charging_wait": 0.0,
            "time_charging": 5 / 140,
        },
        rel=1e-12,
    )
    assert math.fsum(values[name] for name in TIME_KPIS) == pytest.approx(1.0, rel=1e-15)
    busy = math.fsum(expected_shares[state.name] for state in BUSY_STATES)
    assert values["utilization"] == pytest.approx(busy, rel=1e-12)
    rest = {name: value for name, value in values.items() if name not in TIME_KPIS and name != "utilization"}
    assert rest == {
        "missions": 2.0,
        "throughput": 2 / 70,
        "mission_time": (25.0 + (63.0 - 16.0)) / 2,
        "empty_leg_time": (3.0 + (29.0 - 16.0)) / 2,
        "loaded_leg_time": (22.0 + (63.0 - 29.0)) / 2,
        "mission_distance": (20.0 + (10.0 + 30.0 + 6.0)) / 2,  # the truck's 6.0 m once; v1's rest move is not counted
        "request_wait": (0.0 + (16.0 - 2.0)) / 2,
        "energy_consumed": 20.0 + 10.0 + 10.0 + 30.0 + 6.0,
        "energy_charged": 50.0,
        "charges": 1.0,
    }
    assert world.env.fingerprint().kpis == kpis.scalars()


def test_a_window_that_starts_during_a_mission_clips_it() -> None:
    world = scripted(warmup=10.0, levels={"v1": 50.0})
    kpis = FleetKPIs(world.fleet).attach(world.env)
    two_missions(world)
    world.env.run(until=70)

    values = {key.removeprefix("fleet/"): value for key, value in kpis.scalars().items()}
    expected = shares(world, 10.0, 70.0)
    assert {name: values[name] for name in TIME_KPIS} == pytest.approx(
        {f"time_{name.lower()}": share for name, share in expected.items()}, rel=1e-12
    )
    assert values["time_charging"] == 0.0  # the charge ended at 5
    assert values["time_service"] == pytest.approx((2 + 3 + 4) / 120, rel=1e-12)  # v0's pick-up (0 to 3) is out
    assert math.fsum(values[name] for name in TIME_KPIS) == pytest.approx(1.0, rel=1e-15)
    # The two missions conclude in the window and count whole; the first request closed (0), the charge (0) and its
    # rise (5) are before it; every drain is in it (the first arc ends at 13).
    assert values["missions"] == 2.0 and values["throughput"] == 2 / 60
    assert values["mission_time"] == (25.0 + 47.0) / 2
    assert values["request_wait"] == 14.0
    assert values["energy_consumed"] == 76.0 and values["energy_charged"] == 0.0 and values["charges"] == 0.0


def test_a_run_that_fails_reports_its_kpis_up_to_the_failure() -> None:
    """Review Focus 2: ``v0``, with 25 units, is sent from ``D`` to ``A`` (``v1`` charges and stays on its station); it
    drains 10 at ``C`` (10) and at ``B`` (20), and the arc ``B-A`` would take it below zero at 30: the run fails with
    ``battery_depleted``, and the fingerprint and every collector answer over ``[6, 30]``."""
    world = scripted(warmup=6.0, starts={"v0": "D", "v1": "S"}, levels={"v0": 25.0, "v1": 50.0})
    world.env.enable_digest()
    kpis = FleetKPIs(world.fleet).attach(world.env)
    traffic = TrafficKPIs(world.fleet).attach(world.env)
    series = FleetTimeSeries(world.fleet).attach(world.env)
    world.at(0.0, lambda: world.charge("v1"))
    world.request("SINK")
    with pytest.raises(RunFailure) as failure:
        world.env.run(until=100)
    assert failure.value.kind == "battery_depleted" and world.env.now == 30.0

    fingerprint = world.env.fingerprint()
    assert fingerprint.digest is not None
    assert fingerprint.kpis == kpis.scalars()
    values = {key.removeprefix("fleet/"): value for key, value in kpis.scalars().items()}
    assert values["time_unloaded_travel"] == 0.5 and values["time_idle"] == 0.5  # v0 travels, v1 waits charged
    assert values["missions"] == 0.0 and values["throughput"] == 0.0 and values["charges"] == 0.0
    assert values["energy_consumed"] == 20.0 and values["energy_charged"] == 0.0  # the drain at 30 is refused
    assert "mission_time" not in values and "request_wait" not in values  # closed at 0, before the window
    assert traffic.scalars() == {}
    assert series.throughput_ts == [(0.0, 0)] and series.fleet_utilization_ts[-1][0] == 5.0


def test_fleet_kpis_without_observations() -> None:
    env = Environment()
    system = build_simple_system(env)
    kpis = FleetKPIs(system.fleet).attach(env)
    assert kpis.scalars() == {}  # nothing observed, empty window

    env.run(until=4)
    key = f"{system.fleet.id}/"
    assert kpis.scalars() == {
        **{key + name: 1.0 if name == "time_idle" else 0.0 for name in TIME_KPIS},
        key + "utilization": 0.0,
        key + "missions": 0.0,
        key + "throughput": 0.0,
        key + "energy_consumed": 0.0,
        key + "energy_charged": 0.0,
        key + "charges": 0.0,
    }


def test_fleet_kpis_prelude_events() -> None:
    """State changes before activation reach the collector first; the accumulators start from the state then."""
    env = Environment()
    system = build_simple_system(env)
    kpis = FleetKPIs(system.fleet).attach(env)
    system.agvs[0].transition_to(AGVState.UNLOADED_TRAVEL)  # a prelude event, before the accumulators exist
    env.emit(AgvBatteryChanged(agv=system.agvs[1].id, battery=50.0))  # another: activation reads the levels
    env.run(until=10)
    scalars = kpis.scalars()
    assert scalars[f"{system.fleet.id}/energy_consumed"] == 0.0
    assert scalars[f"{system.fleet.id}/utilization"] == 0.5  # one of two vehicles busy throughout
    assert scalars[f"{system.fleet.id}/time_unloaded_travel"] == 0.5


def test_fleet_kpis_of_a_fleet_without_vehicles_or_batteries() -> None:
    env = Environment()
    system = build_simple_system(env, agv_battery_capacity=None)
    empty = Fleet(env=env, graph=system.graph, vehicles=[], name="empty")
    kpis = FleetKPIs(empty).attach(env)
    mine = FleetKPIs(system.fleet).attach(env)
    env.run(until=5)
    assert kpis.scalars() == {"empty/missions": 0.0, "empty/throughput": 0.0, "empty/charges": 0.0}
    assert "fleet/energy_consumed" not in mine.scalars() and mine.scalars()["fleet/time_idle"] == 1.0
    system.transfer()  # the moves of a vehicle without a battery report no level
    env.run(until=60)
    assert mine.scalars()["fleet/missions"] == 1.0 and "fleet/energy_consumed" not in mine.scalars()


def test_a_revoked_mission_is_counted_nowhere() -> None:
    """A request closed by a mission that is revoked before it starts drops its wait; the mission is not counted."""
    world = scripted(levels={"v1": 50.0})
    kpis = FleetKPIs(world.fleet).attach(world.env)
    world.at(0.0, lambda: world.charge("v1"))
    world.at(1.0, lambda: world.request("SINK"))  # v0 takes it at once: a wait of 0
    queued: list[TransportRequest] = []
    world.at(2.0, lambda: queued.append(world.request("SINK")))  # no vehicle is idle: it waits

    def assign_behind() -> None:  # closed at 4 (a wait of 2) by a mission queued behind v0's, revoked at 5
        (request,) = queued
        v0 = world.agvs["v0"]
        position = world.holders["SINK"].positions[1]
        world.coordinator.apply(Assign(request.pallet, position, v0, after=world.fleet.current(v0), request=request))

    world.at(4.0, assign_behind)
    world.at(5.0, lambda: world.fleet.revoke(queued[0].mission))
    world.at(6.0, lambda: world.coordinator.cancel(world.request("SINK")))  # cancelled: no wait either
    world.env.run(until=60)
    values = {key.removeprefix("fleet/"): value for key, value in kpis.scalars().items()}
    assert queued[0].mission is not None and queued[0].mission.state.value == "revoked"
    assert values["missions"] == 1.0 and values["request_wait"] == 0.0


def test_energy_consumed_counts_the_idle_power_not_yet_accounted() -> None:
    """Two vehicles idle for 100 s at 0.1 lose 10 each, though no event reports it: their levels now are read at the
    window's end (a pure read)."""
    world = scripted(idle_power=0.1)
    kpis = FleetKPIs(world.fleet).attach(world.env)
    world.env.run(until=100)
    assert [agv.battery_level_now() for agv in world.agvs.values()] == [90.0, 90.0]
    assert kpis.scalars()["fleet/energy_consumed"] == 20.0
    assert all(agv.battery is not None and agv.battery.level == 100.0 for agv in world.agvs.values())  # unaccounted


def test_the_idle_drain_read_at_the_end_is_clipped_to_the_window() -> None:
    """With a warm-up of 50, two vehicles idle until 100 at 0.1, last reported at activation: each lost 10 since, 5 of
    them in the window, so 10.0 in all."""
    world = scripted(idle_power=0.1, warmup=50.0)
    kpis = FleetKPIs(world.fleet).attach(world.env)
    world.env.run(until=100)
    assert [agv.battery_level_now() for agv in world.agvs.values()] == [90.0, 90.0]
    assert kpis.scalars()["fleet/energy_consumed"] == 10.0


def test_energy_consumed_after_a_mission_and_a_long_idle_is_the_fall_of_the_levels() -> None:
    """``v0`` carries a pallet 20 m and then stands idle with ``v1`` until 1000, at an idle power of 0.05: the
    batteries lost 20 by the arcs and 0.05 per second each, 120 in all."""
    world = scripted(idle_power=0.05)
    kpis = FleetKPIs(world.fleet).attach(world.env)
    world.request("SINK")
    world.env.run(until=1000)
    fall = math.fsum(100.0 - (agv.battery_level_now() or 0.0) for agv in world.agvs.values())
    consumed = kpis.scalars()["fleet/energy_consumed"]
    assert consumed == pytest.approx(fall, rel=1e-12) and consumed == pytest.approx(120.0, rel=1e-12)
    assert kpis.scalars()["fleet/energy_charged"] == 0.0


def test_reading_the_idle_power_leaves_the_digest_alone() -> None:
    def digest(observed: bool) -> tuple[str | None, list[float | None]]:
        world = scripted(idle_power=0.05)
        world.env.enable_digest()
        if observed:
            kpis = FleetKPIs(world.fleet).attach(world.env)
        world.request("SINK")
        world.env.run(until=500)
        if observed:
            kpis.scalars()  # reads the levels now
        world.env.run(until=1000)
        return world.env.fingerprint().digest, [agv.battery_level_now() for agv in world.agvs.values()]

    assert digest(True) == digest(False)


def test_a_mission_confirmed_before_the_collector_counts_without_its_times() -> None:
    """A collector attached during the run counts a mission confirmed before it (its times are unknown) and the
    requests closed after it but opened before it are not waits it saw."""
    world = scripted(levels={"v1": 50.0})
    two_missions(world)
    queued: list[Any] = []

    def behind() -> None:  # confirmed at 4 behind v0's mission (the pallet the source made at 3), started at 25
        v0 = world.agvs["v0"]
        pallet = world.holders["SRC"].available(SKU_A)
        assert pallet is not None
        position = world.holders["SINK"].positions[1]
        queued.append(world.fleet.assign(pallet, position, v0, after=world.fleet.current(v0)))

    world.at(4.0, behind)
    world.env.run(until=10)
    kpis = FleetKPIs(world.fleet).attach(world.env)
    world.env.run(until=120)
    values = {key.removeprefix("fleet/"): value for key, value in kpis.scalars().items()}
    assert not queued[0].live and queued[0].started_at == 25.0
    # three missions concluded; the times are those of v1's, the only one confirmed after the attachment
    assert values["missions"] == 3.0
    assert (values["mission_time"], values["empty_leg_time"], values["mission_distance"]) == (47.0, 13.0, 46.0)
    assert "request_wait" not in values  # the request of v1's mission was opened before the attachment


def test_a_give_up_is_counted_and_the_mission_keeps_its_first_start() -> None:
    """``vehicle-0`` gives up its unloaded travel at once behind ``vehicle-1`` and restarts after 2.5: the give-up is
    counted, the empty leg runs from the first start, and the distance is that of the travels in progress."""
    from tests.intralogistics.test_missions import GiveUpOnce, reserving

    w = line_world(
        vehicles={"vehicle-0": "N2", "vehicle-1": "N1"},
        agv_type=builder_type(length=0.0),
        sides=[("SIDE", 5.0, 5.0, "N1")],
        controller=reserving(GiveUpOnce(2.5)),
        activate=False,
    )
    kpis = FleetKPIs(w.fleet).attach(w.env)
    traffic = TrafficKPIs(w.fleet).attach(w.env)
    w.env.activate()
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], w.agvs["vehicle-0"])
    w.at(1.0, lambda: w.fleet.send(w.agvs["vehicle-1"], w.nodes["SIDE"], "rest"))
    w.env.run()
    assert mission.give_ups == 1 and mission.started_at == 2.5 and mission.concluded_at is not None
    values = {key.removeprefix(f"{w.fleet.id}/"): value for key, value in kpis.scalars().items()}
    assert traffic.scalars()[f"{w.fleet.id}/give_ups"] == 1.0
    assert values["empty_leg_time"] == mission.picked_up_at  # from the first start, at 0
    assert values["mission_time"] == mission.concluded_at
    assert values["mission_distance"] == 10.0 + 20.0  # N2 to WH_A_OUT, then to WH_B_IN


def test_a_mission_concluded_before_the_warm_up_is_not_counted() -> None:
    world = scripted(warmup=30.0, levels={"v1": 50.0})
    kpis = FleetKPIs(world.fleet).attach(world.env)
    two_missions(world)
    world.env.run(until=70)
    values = {key.removeprefix("fleet/"): value for key, value in kpis.scalars().items()}
    assert values["missions"] == 1.0 and values["mission_time"] == 47.0  # v0's concluded at 25


def test_two_fleets_one_env_scoped() -> None:
    """Two prefixed systems in one environment, under its one coordinator, give the results each gives alone (S18)."""
    alone = {}
    for prefix in ("a-", "b-"):
        env = Environment(seed=5)
        system = _scoped_system(env, prefix)
        env.run(until=300)
        alone[prefix] = _results(system)

    env = Environment(seed=5)
    _declare_lines(env, "a-", "b-")  # one network for the two systems
    systems = {prefix: _scoped_system(env, prefix, shared=True) for prefix in ("a-", "b-")}
    env.run(until=300)
    for prefix, system in systems.items():
        together = _results(system)
        assert together == alone[prefix]
        assert len(together["series"][1]) > 5  # missions concluded
        assert together["collectors"] == ["FleetKPIs", "FleetTimeSeries", "TrafficKPIs"]
        assert set(together["kpis"]) == {f"{prefix}fleet/{name}" for name in KPI_NAMES}
    assert env.fingerprint().kpis == {**alone["a-"]["kpis"], **alone["b-"]["kpis"]}


def _scoped_system(env: Environment, prefix: str, *, shared: bool = False) -> dict[str, Any]:
    """A prefixed builder system with its transfer stream and collectors; `shared`: on the lines declared by
    `_declare_lines`, else on its own line."""
    nodes = _roles(env, prefix) if shared else None
    system = build_simple_system(env, agv_battery_capacity=80.0, prefix=prefix, nodes=nodes)
    env.process(_stream(env, system, f"{prefix}orders"))
    return {
        "system": system,
        "series": FleetTimeSeries(system.fleet).attach(env),
        "kpis": FleetKPIs(system.fleet).attach(env),
        "traffic": TrafficKPIs(system.fleet).attach(env),
    }


def _results(scoped: dict[str, Any]) -> dict[str, Any]:
    system, series = scoped["system"], scoped["series"]
    own = {system.source.id, system.sink.id}
    return {
        "series": [list(ts) for ts in (series.fleet_utilization_ts, series.throughput_ts)],
        "fill": {holder: list(points) for holder, points in series.buffer_fill_ts.items() if holder in own},
        "kpis": scoped["kpis"].scalars(),
        "collectors": sorted(type(c).__name__ for c in system.fleet.env.collectors if c.scope is system.fleet),
    }


KPI_NAMES = (
    *TIME_KPIS,
    "utilization",
    "missions",
    "throughput",
    "mission_time",
    "empty_leg_time",
    "loaded_leg_time",
    "mission_distance",
    "request_wait",
    "energy_consumed",
    "energy_charged",
    "charges",
)


# ---------------------------------------------------------------------------------------------------------
# Fleet time series
# ---------------------------------------------------------------------------------------------------------


def test_fleet_time_series_of_the_scripted_run() -> None:
    world = scripted(levels={"v1": 50.0})
    series = FleetTimeSeries(world.fleet).attach(world.env)
    two_missions(world)
    world.env.run(until=70)

    assert series.throughput_ts == [(0.0, 0), (25.0, 1), (63.0, 2)]
    # the requests opened at 0 and 2, closed at 0 and 16
    assert series.open_requests_ts == [(0, 1), (0, 0), (2.0, 1), (16.0, 0)]
    # SRC is refilled at each pick-up (3 and 29), each sink removes its pallet at the drop-off (25 and 63)
    assert series.buffer_fill_ts == {
        "SRC": [(0, 2), (3.0, 1), (3.0, 2), (29.0, 1), (29.0, 2)],
        "SINK": [(0, 0), (25.0, 1), (25.0, 0)],
        "TRUCK": [(0, 0), (63.0, 1), (63.0, 0)],
    }
    times = [t for t, _ in series.fleet_utilization_ts]
    assert times == sorted(times) and times[-1] == 63.0
    assert len(series.fleet_utilization_ts) == len(world.events)


def test_a_fleet_without_a_coordinator_has_no_request_series() -> None:
    env = Environment()
    nodes = [Node("A", 0.0, 0.0), Node("B", 10.0, 0.0)]
    env.layout.set_network(Explicit(LayoutGraph(nodes, [Arc(*nodes)])))
    agv = AGV(env=env, agv_type=builder_type(), agv_id="v", initial_node=env.layout.node("A"))
    source = Buffer(env=env, name="S", node=env.layout.node("A"), capacity=2, source=[SKU_A])
    sink = Buffer(env=env, name="T", node=env.layout.node("B"), capacity=1, sink=True)
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv])
    alone = FleetTimeSeries(fleet).attach(env)
    other = Fleet(env=env, graph=env.layout.graph(), vehicles=[], name="other")
    coordinator = Coordinator(env=env, fleets=[other])
    early = Buffer(env=env, name="EARLY", node=env.layout.node("B"), capacity=1, initial={SKU_A: 1})  # a prelude
    Shelf(env=env, name="SHELF", node=env.layout.node("B"), capacity=1, initial={SKU_A: 1})
    env.activate()
    assert alone.buffer_fill_ts["EARLY"] == [(0, 1)]  # read at activation
    held = source.positions[1].pallet
    assert held is not None
    coordinator.request(held, sink)  # a request of the other fleet's coordinator, which this series does not show
    late = Buffer(env=env, name="LATE", node=env.layout.node("B"), capacity=1, initial={SKU_A: 1})
    pallet = source.positions[0].pallet
    assert pallet is not None
    fleet.assign(pallet, sink.positions[0], agv)
    env.run()
    assert alone.open_requests_ts == [] and alone.throughput_ts[-1][1] == 1 and early.pallets()
    assert alone.buffer_fill_ts["LATE"] == [(0, 1)] and late.pallets()  # made after activation: from its first pallet
    Shelf(env=env, name="LATE-SHELF", node=env.layout.node("B"), capacity=1, initial={SKU_A: 1})
    assert "SHELF" not in alone.buffer_fill_ts and "LATE-SHELF" not in alone.buffer_fill_ts  # another kind


def test_fleet_utilization_from_events_without_touching_agv_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """The utilization series is computed from ``agv.state_changed`` events (spec §12.3, §13)."""

    def run(patched: bool) -> list[tuple[float, float]]:
        env = Environment(seed=3)
        system = build_simple_system(env, n_agvs=3, agv_battery_capacity=80.0)
        series = FleetTimeSeries(system.fleet).attach(env)
        reference: list[tuple[float, float]] = []
        if patched:

            def untouchable(self: AGV, *args: object) -> None:
                raise AssertionError("the collector read the vehicle's accounting")

            for method in ("utilization", "state_percentage", "time_allocation", "_durations_now"):
                monkeypatch.setattr(AGV, method, untouchable)
        else:  # the vehicles' own accounting, read at each state change
            env.bus.subscribe(
                lambda e: reference.append((e.t, math.fsum(a.utilization() for a in system.agvs) / 3)),
                (AgvStateChanged,),
            )
        env.process(_stream(env, system, "orders"))
        env.run(until=250)
        assert any(agv.state_durations[AGVState.CHARGING] > 0 for agv in system.agvs)
        return series.fleet_utilization_ts if patched else reference

    reference = run(False)
    assert len(reference) > 50
    assert run(True) == reference  # exactly, value by value


def test_fleet_time_series_counts_direct_transitions() -> None:
    """An ``AGV.transition_to`` outside the fleet also changes the series; other fleets' vehicles do not."""
    env = Environment()
    _declare_lines(env, "", "x-")  # one network for the two systems
    system = build_simple_system(env, n_agvs=2, nodes=_roles(env, ""))
    series = FleetTimeSeries(system.fleet).attach(env)
    outsider = build_simple_system(env, n_agvs=1, prefix="x-", nodes=_roles(env, "x-")).agvs[0]
    env.run(until=4)
    system.agvs[0].transition_to(AGVState.UNLOADED_TRAVEL)
    outsider.transition_to(AGVState.UNLOADED_TRAVEL)
    env.run(until=10)
    system.agvs[0].transition_to(AGVState.IDLE)
    assert series.fleet_utilization_ts == [(4, 0.0), (10, 0.3)]


# ---------------------------------------------------------------------------------------------------------
# Purity
# ---------------------------------------------------------------------------------------------------------


def test_collectors_are_pure_observers() -> None:
    """Debug mode rejects subscribers that schedule or draw; the trajectory and the digest do not depend on
    collectors."""

    def run(observed: bool) -> tuple[list[tuple[str, str, float | None]], str | None]:
        env = Environment(seed=9, debug=True)
        env.enable_digest()
        system = build_simple_system(env, n_agvs=2, agv_battery_capacity=80.0)
        if observed:
            FleetTimeSeries(system.fleet).attach(env)
            FleetKPIs(system.fleet).attach(env)
            TrafficKPIs(system.fleet).attach(env)
        concluded: list[tuple[str, str, float | None]] = []
        env.bus.subscribe(lambda e: concluded.append((e.mission, e.agv, e.t)), (MissionConcluded,))
        env.process(_stream(env, system, "orders"))
        env.run(until=200)
        return concluded, env.fingerprint().digest

    observed, plain = run(True), run(False)
    assert len(observed[0]) >= 5
    assert observed == plain


# ---------------------------------------------------------------------------------------------------------
# Traffic KPIs
# ---------------------------------------------------------------------------------------------------------


def _wait_started(agv: str) -> TrafficWaitStarted:
    return TrafficWaitStarted(agv=agv, node="n", resources=(), blockers=(), reason="occupied")


def _wait_ended(agv: str, reason: str = "granted") -> TrafficWaitEnded:
    return TrafficWaitEnded(agv=agv, node="n", reason=reason)


def _routed(agv: str, reason: str) -> AgvRouted:
    return AgvRouted(agv=agv, origin="a", destination="b", nodes=("a", "b"), cost=1.0, reason=reason)


def _gave_up(agv: str) -> MissionStateChanged:
    return MissionStateChanged(
        mission="mission-9", agv=agv, state="confirmed", previous="unloaded_travel", reason="gave_up"
    )


def _script(env: Environment, steps: list[tuple[float, Any]]) -> None:
    """Emit each event at its time (the times are non-decreasing)."""

    def run() -> ProcessGenerator:
        for at, event in steps:
            yield env.timeout(at - env.now)
            env.emit(event)

    env.process(run())


def test_traffic_kpis_on_a_scripted_scenario() -> None:
    env = Environment()
    system = build_simple_system(env)
    first, second = system.agvs[0].id, system.agvs[1].id
    kpis = TrafficKPIs(system.fleet).attach(env)
    _script(
        env,
        [
            (2.0, _wait_started(first)),
            (14.5, _wait_ended(first, "rerouted")),
            (14.5, _routed(first, "blocked")),
            (15.0, _routed(second, "make_way")),
            (16.0, _routed(second, "travel")),
            (17.0, TrafficWaitStuck(agv=first, blockers=FrozenMap({second: "IDLE"}))),
            (17.0, TrafficWaitStuck(agv=second, blockers=FrozenMap({first: "WAITING"}))),
            (18.0, TrafficDeadlock(agvs=(first, second), victim=None, action="unresolved")),
            (19.0, TrafficDeadlock(agvs=(first, second), victim=first, action="reroute")),
            (19.0, _routed(first, "deadlock")),
            (20.0, TrafficDeadlock(agvs=("outside-1", "outside-2"), victim=None, action="unresolved")),
            (20.5, _wait_ended(second)),  # no wait of it started: nothing to add
            (21.0, _wait_started("outside-1")),
            (21.5, _wait_ended("outside-1")),
            (22.0, _gave_up(second)),
            (23.0, _gave_up("outside-1")),
            (
                24.0,
                MissionStateChanged(mission="m", agv=first, state="loaded_travel", previous="x", reason="picked_up"),
            ),
        ],
    )
    env.run(until=30)
    key = f"{system.fleet.id}/"
    assert kpis.scalars() == {
        key + "blocked_time": 12.5,
        key + "waits": 1.0,
        key + "stuck_waits": 2.0,
        key + "deadlocks_resolved": 1.0,
        key + "deadlocks_unresolved": 1.0,
        key + "reroutes": 2.0,
        key + "make_way_moves": 1.0,
        key + "give_ups": 1.0,
    }


@pytest.mark.pause_coverage
def test_traffic_kpis_of_a_run_that_fails_with_waits_open() -> None:
    """The stressed world of ``benchmarks/large_fleet.py`` (12 x 12, 30 vehicles, 80 transfers per vehicle per hour,
    seed 35) fails with an unresolved deadlock at about 241 with waits open: ``blocked_time`` is the sum of the waits
    clipped to ``[60, failure]``, counted apart from the collector."""
    from benchmarks import large_fleet

    env = Environment(seed=35, log_level="CRITICAL")
    env.configure_kpis(warmup=60.0)
    world = large_fleet.build_world(env, grid=12, agvs=30, rate=80.0, seed=35)
    kpis = TrafficKPIs(world.fleet).attach(env)
    started: dict[str, float] = {}
    spans: list[float] = []

    def observe(event: Any) -> None:
        if isinstance(event, TrafficWaitStarted):
            started[event.agv] = float(event.t)
        elif event.agv in started:
            spans.append(max(0.0, float(event.t) - max(started.pop(event.agv), 60.0)))

    env.bus.subscribe(observe, (TrafficWaitStarted, TrafficWaitEnded))
    with pytest.raises(RunFailure) as failure:
        env.run(until=600)
    assert failure.value.kind == "deadlock" and started
    spans += [max(0.0, float(env.now) - max(t, 60.0)) for t in started.values()]
    values = kpis.scalars()
    assert values["fleet/blocked_time"] == math.fsum(spans)
    assert values["fleet/deadlocks_unresolved"] == 1.0 and values["fleet/waits"] > 100


def _blocked_time(warmup: float, until: float, steps: list[tuple[float, Any]]) -> float:
    env = Environment()
    env.configure_kpis(warmup=warmup)
    system = build_simple_system(env, n_agvs=1)
    kpis = TrafficKPIs(system.fleet).attach(env)
    _script(env, [(at, event(system.agvs[0].id)) for at, event in steps])
    env.run(until=until)
    return kpis.scalars()[f"{system.fleet.id}/blocked_time"]


def test_traffic_kpis_clip_waits_to_the_window() -> None:
    # A wait that straddles the warm-up counts only from the warm-up on.
    assert _blocked_time(10.0, 30, [(4.0, _wait_started), (13.0, _wait_ended)]) == 3.0
    # A wait that ends before the warm-up counts nothing.
    assert _blocked_time(10.0, 30, [(1.0, _wait_started), (3.0, _wait_ended)]) == 0.0
    # A wait still open at the end is clipped at the window end.
    assert _blocked_time(0.0, 30, [(25.0, _wait_started)]) == 5.0
    assert _blocked_time(10.0, 30, [(4.0, _wait_started)]) == 20.0


def test_traffic_kpis_absent_with_free_flow() -> None:
    env = Environment(seed=3)
    system = build_simple_system(env)
    kpis = TrafficKPIs(system.fleet).attach(env)
    request = system.transfer()
    env.run(until=100)
    assert request.mission is not None and not request.mission.live
    assert kpis.scalars() == {}


def test_traffic_kpis_leave_the_digest_alone() -> None:
    def digest(observed: bool) -> str | None:
        env = Environment(seed=5)
        env.enable_digest()
        system = build_simple_system(env, n_agvs=1)
        if observed:
            TrafficKPIs(system.fleet).attach(env)
        _script(env, [(1.0, _wait_started(system.agvs[0].id)), (2.0, _wait_ended(system.agvs[0].id))])
        env.run(until=10)
        return env.fingerprint().digest

    assert digest(True) == digest(False)
