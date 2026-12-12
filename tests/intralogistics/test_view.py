"""The view of the decision round (design §5.4, W6): each query on a hand-built world with known values, and no command
or random stream among its attributes."""

from __future__ import annotations

import math
from typing import Any

import pytest

from simulatte.environment import Environment
from simulatte.intralogistics.agv import AGV, AGVState
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import StationUse
from simulatte.intralogistics.control import Trigger, register_rules
from simulatte.intralogistics.coordinator import Coordinator
from simulatte.intralogistics.events import AgvStateChanged
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.pallet import Operation, Position
from simulatte.intralogistics.reservation import ReservationController
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.routing import Route, RouteRequest, ShortestDistanceRouter
from simulatte.intralogistics.travel import estimate_arc_energy, standard_target

from tests.intralogistics.pallet_support import SKU_A, FleetWorld, builder_type, line_world
from tests.intralogistics.test_missions import GiveUpOnce, reserving
from tests.intralogistics.test_travel import Plain

register_rules(["view_test_walled"])

QUERIES = {
    "now",
    "raised",
    "fleets",
    "requests",
    "idle_vehicles",
    "ready_vehicles",
    "moving_vehicles",
    "busy",
    "charging",
    "queue",
    "node",
    "level",
    "capacity",
    "free_positions",
    "first_free",
    "pallets",
    "route_cost",
    "energy",
    "stations",
    "station_use",
    "parking",
    "parking_free",
    "on_service_node",
    "standard_target",
    "move_returned",
    "move_ended",
    "delayed",
    "made_way_from",
}
"""The public attributes of the view: queries only."""


class Walled(Buffer):
    """A sink whose position 0 ``vehicle-0`` may not reach to drop off."""

    def check_reachable(self, position: Position, agv: AGV, operation: Operation) -> str | None:
        refused = position.index == 0 and agv.id == "vehicle-0" and operation == "drop_off"
        return "view_test_walled" if refused else None


def world(**options: Any) -> tuple[FleetWorld, Coordinator]:
    """The line with ``vehicle-3`` on ``WH_A_OUT``, ``vehicle-0`` on ``N1``, ``vehicle-1`` on ``N2`` and ``vehicle-2``
    on ``N3`` (in that order in the fleet), a side node ``SIDE`` off ``N1`` with a parking area ``PA`` of two places, a
    side node ``C`` off ``N2`` with a station ``CS`` of one place, a node ``ISLE`` with a single arc into ``N1``, and a
    walled sink ``W`` on ``N3``."""
    w = line_world(
        activate=False,
        vehicles={"vehicle-3": "WH_A_OUT", "vehicle-0": "N1", "vehicle-1": "N2", "vehicle-2": "N3"},
        sides=[("SIDE", 5.0, 5.0, "N1"), ("C", 10.0, 5.0, "N2")],
        one_way=[("ISLE", 5.0, -5.0, "N1")],
        holders=lambda env, ref: {"W": Walled(env=env, name="W", node=ref("N3"), capacity=2, sink=True, put_time=1.0)},
        areas={"PA": ("SIDE", 2)},
        stations={"CS": ("C", 1)},
        levels={"vehicle-0": 50.0, "vehicle-3": 40.0},
        **options,
    )
    coordinator = Coordinator(env=w.env, fleets=[w.fleet])
    w.env.activate()
    return w, coordinator


def test_vehicles_idle_ready_and_moving_in_id_order() -> None:
    w, c = world()
    view, fleet, agvs = c.view, w.fleet, w.agvs
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = fleet.assign(pallet, w.sink.positions[0], agvs["vehicle-1"])  # ready: the round starts it
    fleet.send(agvs["vehicle-2"], w.areas["PA"], "rest")  # on a rest move
    assert [agv.id for agv in fleet.vehicles] == ["vehicle-3", "vehicle-0", "vehicle-1", "vehicle-2"]
    assert view.idle_vehicles() == (agvs["vehicle-0"], agvs["vehicle-3"])
    assert view.ready_vehicles() == (agvs["vehicle-1"],)
    assert view.moving_vehicles(fleet) == (agvs["vehicle-2"],)
    assert agvs["vehicle-2"] not in view.idle_vehicles(fleet)
    assert view.queue(agvs["vehicle-1"]) == (mission,)
    assert view.node(agvs["vehicle-0"]) == w.nodes["N1"]
    assert view.node(agvs["vehicle-2"]) == fleet.start_node(agvs["vehicle-2"])
    assert view.fleets() == (fleet,)
    assert view.now == 0.0
    raised = view.raised()
    assert (Trigger.VEHICLE_READY, agvs["vehicle-1"]) in raised
    assert raised[0] == (Trigger.PALLET_CREATED, w.source.positions[0].pallet)
    w.env.run(until=0.5)
    assert view.ready_vehicles() == () and mission.state.value == "unloaded_travel"


def test_the_vehicle_lists_answer_before_the_layout_is_prepared() -> None:
    """Before preparation a vehicle's node is pending and ``current_node`` raises ``LayoutNotReady``; the idle and ready
    lists read no physical field, as in the base of I3, and leave out only a vehicle declared without a node (review
    of fix session B, Important 2). They answer the same after activation."""
    from simulatte.intralogistics.control import Controller

    from tests.intralogistics.test_fleet import SIMPLE, line, model

    m = model(
        Environment(),
        line(*SIMPLE),
        vehicles={"real": "WH_B_IN", "ghost": None, "early": "WH_A_OUT"},
        controller=Controller(),
    )
    assert m.coordinator is not None
    view, agvs = m.coordinator.view, m.agvs
    assert view.idle_vehicles() == (agvs["early"], agvs["real"]) and view.ready_vehicles() == ()
    m.env.activate()
    assert view.idle_vehicles() == (agvs["early"], agvs["real"]) and view.ready_vehicles() == ()


def test_charging_and_retry_vehicles_are_neither_idle_nor_ready() -> None:
    w, c = world()
    view, fleet, agvs = c.view, w.fleet, w.agvs
    station = w.stations["CS"]
    fleet.charge(agvs["vehicle-0"], station)  # a place: travelling to charge
    fleet.charge(agvs["vehicle-3"], station)  # queued, standing still
    assert view.station_use(station) == StationUse(occupied=0, reserved=1, queued=1, places=1)
    assert agvs["vehicle-0"] not in view.idle_vehicles() and agvs["vehicle-3"] not in view.idle_vehicles()
    assert view.stations(fleet) == (station,) and view.parking(fleet) == (w.areas["PA"],)


def test_busy_and_charging_vehicles() -> None:
    """``busy``: a mission in progress, a move, or a charge travelling or charging; ``charging``: a charge, from the
    decision until the vehicle leaves the station's node. A vehicle queued at a full station is charging and not busy,
    and so is a charged vehicle that has not left the station."""
    w, c = world()
    view, fleet, agvs = c.view, w.fleet, w.agvs
    v0, v1, v2, v3 = (agvs[f"vehicle-{i}"] for i in range(4))
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    fleet.assign(pallet, w.sink.positions[0], v1)  # ready: neither busy nor charging until the round starts it
    fleet.send(v2, w.areas["PA"], "rest")
    fleet.charge(v0, w.stations["CS"])  # a place: travelling to charge
    fleet.charge(v3, w.stations["CS"])  # queued, standing still
    assert [(view.busy(agv), view.charging(agv)) for agv in (v0, v1, v2, v3)] == [
        (True, True),
        (False, False),
        (True, False),
        (False, True),
    ]
    w.env.run(until=1.0)
    assert view.busy(v1) and not view.charging(v1)  # its mission started
    ended: list[tuple[bool, bool]] = []

    def charged(event: AgvStateChanged) -> None:
        if event.agv == "vehicle-0" and event.previous == "CHARGING":
            ended.append((view.busy(v0), view.charging(v0)))

    w.env.bus.subscribe(charged, (AgvStateChanged,))
    w.env.run()
    assert ended == [(False, True)]  # charged, on the station's node
    assert (view.busy(v0), view.charging(v0)) == (False, True)


def test_a_vehicle_in_the_retry_delay_of_a_give_up_is_neither_idle_nor_ready() -> None:
    """``vehicle-0`` gives up its way to ``WH_A_OUT`` behind the idle ``vehicle-1`` at 0 and waits until 2.5."""
    w = line_world(
        activate=False,
        vehicles={"vehicle-0": "N2", "vehicle-1": "N1"},
        agv_type=builder_type(length=0.0),
        controller=reserving(GiveUpOnce()),
    )
    c = Coordinator(env=w.env, fleets=[w.fleet])
    w.env.activate()
    agv = w.agvs["vehicle-0"]
    pallet = w.source.positions[0].pallet
    assert pallet is not None
    mission = w.fleet.assign(pallet, w.sink.positions[0], agv)
    seen: list[Any] = []
    w.at(1.0, lambda: seen.append((agv.state, c.view.idle_vehicles(), c.view.ready_vehicles(), c.view.queue(agv))))
    w.env.run(until=3.0)
    assert seen == [(AGVState.TRAFFIC_WAIT, (w.agvs["vehicle-1"],), (), (mission,))]
    assert mission.give_ups == 1 and mission.started_at == 2.5  # ready when the delay ended, started by the round


def test_levels_and_capacities() -> None:
    w, c = world()
    view = c.view
    assert (view.level(w.agvs["vehicle-0"]), view.capacity(w.agvs["vehicle-0"])) == (50.0, 100.0)
    bare = line_world(activate=False, agv_type=builder_type(battery_capacity=None))
    coordinator = Coordinator(env=bare.env, fleets=[bare.fleet])
    bare.env.activate()
    agv = bare.agvs["vehicle-0"]
    assert (coordinator.view.level(agv), coordinator.view.capacity(agv)) == (None, None)
    assert coordinator.view.energy(agv, bare.nodes["N1"], bare.nodes["WH_B_IN"]) == 0.0


def test_the_energy_of_a_profile_without_limits_is_the_routes_length_at_its_average_speed() -> None:
    w = line_world(activate=False, agv_type=builder_type(speed_profile=Plain()))
    c = Coordinator(env=w.env, fleets=[w.fleet])
    w.env.activate()
    agv = w.agvs["vehicle-0"]
    battery = agv.battery
    assert battery is not None
    assert c.view.energy(agv, w.nodes["N1"], w.nodes["WH_B_IN"]) == battery.estimate_energy(15.0, 0.0, 2.0)
    assert c.view.energy(agv, w.nodes["N1"], w.nodes["N1"]) == battery.estimate_energy(0.0, 0.0, 0.0)


def test_positions_and_pallets() -> None:
    w, c = world()
    view, sink, walled = c.view, w.sink, w.holders["W"]
    first, second = (position.pallet for position in w.source.positions)
    assert first is not None and second is not None
    w.fleet.assign(first, sink.positions[0], w.agvs["vehicle-1"])
    assert view.free_positions(sink) == (sink.positions[1],)
    assert view.first_free(sink) is sink.positions[1]
    assert view.first_free(sink.positions[0]) is None and view.first_free(sink.positions[1]) is sink.positions[1]
    assert view.first_free(walled) is walled.positions[0]
    assert view.first_free(walled, w.agvs["vehicle-0"]) is walled.positions[1]
    assert view.first_free(walled, w.agvs["vehicle-1"]) is walled.positions[0]
    assert view.pallets() == (first, second)
    assert view.pallets(SKU_A, holder=w.source) == (first, second)
    assert view.pallets(holder=sink) == ()
    assert view.pallets(available=True) == (second,)  # the first has an exit reservation
    request = c.request(second, sink)
    assert view.pallets(SKU_A, available=True) == () and view.requests() == (request,)


def test_route_costs_and_energies() -> None:
    w, c = world()
    view, fleet, agv, nodes = c.view, w.fleet, w.agvs["vehicle-0"], w.nodes
    graph_view = fleet.traffic_controller.view
    route = fleet.router.route(RouteRequest(agv, nodes["N1"], nodes["WH_B_IN"], 0.0), graph_view)
    assert route is not None
    assert view.route_cost(agv, nodes["N1"], nodes["WH_B_IN"]) == route.cost == 15.0
    assert view.route_cost(agv, nodes["N1"], w.sink.positions[0]) == route.cost  # a position stands for its node
    assert view.route_cost(agv, w.source.positions[0], w.sink.positions[1], loaded=True) == 20.0
    assert view.route_cost(agv, nodes["N1"], nodes["ISLE"]) == math.inf
    assert view.energy(agv, nodes["N1"], nodes["ISLE"]) == math.inf

    battery = agv.battery
    assert battery is not None
    graph = fleet.graph
    for weight in (0.0, SKU_A.weight):
        kin = agv.agv_type.speed_profile.limits(weight, 50.0 / 100.0)  # type: ignore[union-attr]
        parts = [
            estimate_arc_energy(battery, kin, graph.length(u, v), weight, graph.arc_between(u, v).speed_limit)  # type: ignore[union-attr]
            for u, v in zip(route.nodes, route.nodes[1:], strict=False)
        ]
        expected = math.fsum(parts)
        assert view.energy(agv, nodes["N1"], nodes["WH_B_IN"], load_weight=weight) == expected
        assert view.energy(agv, nodes["N1"], w.sink.positions[0], load_weight=weight, loaded=True) == expected
    assert view.energy(agv, nodes["N1"], nodes["WH_B_IN"]) > 0


SPEED_PROFILE = TrapezoidalProfile(
    2.0, 1.0, 1.0, battery_degradation_fn=lambda _: 1.0, load_speed_factor_fn=lambda weight: -1.0 if weight else 1.0
)
"""2 m/s, 1 m/s² both ways, at every battery level; any load makes ``v_max`` -2 m/s, a vehicle that cannot move."""


def speed_world() -> Any:
    """``A(0,0) -- B(10,0) -- C(20,0)``, two-way arcs of 10 m, ``B -- C`` limited to 1 m/s; one vehicle ``AGV-1`` on
    ``A`` of :data:`SPEED_PROFILE` with a battery of 1000 whose depletion function is the distance times the speed
    (review of plan 1, I4); a coordinator without slots, free flow."""
    from simulatte.intralogistics.agv import AGVType
    from simulatte.intralogistics.control import Controller
    from simulatte.intralogistics.graph import Arc, LayoutGraph

    from tests.intralogistics.test_fleet import model

    a, b, c = Node("A", 0.0, 0.0), Node("B", 10.0, 0.0), Node("C", 20.0, 0.0)
    graph = LayoutGraph([a, b, c], [Arc(a, b), Arc(b, c, speed_limit=1.0)])
    kind = AGVType(
        name="speed",
        speed_profile=SPEED_PROFILE,
        battery_capacity=1000.0,
        depletion_fn=lambda distance, load_weight, speed: distance * speed,
    )
    return model(
        Environment(), graph, vehicles={"AGV-1": "A"}, agv_type=kind, source=None, sink=None, controller=Controller()
    )


def test_the_energy_of_a_route_is_drawn_at_each_arc_cap() -> None:
    """``View.energy`` from ``A`` to ``C`` with a depletion function ``distance * speed``, by hand: ``A -> B`` at its
    cap ``min(v_max, no limit) = 2``, 10 * 2 = 20; ``B -> C`` at ``min(2, 1) = 1``, 10 * 1 = 10; 30 in all (40 if the
    arc's limit were not read). With a load ``v_max`` is -2, so both caps are -2 and the estimate is at speed 0, the
    floor: 0 (-40 without the floor)."""
    m = speed_world()
    m.env.activate()
    view, agv = m.coordinator.view, m.agvs["AGV-1"]
    assert view.energy(agv, m.node("A"), m.node("C")) == 30.0
    assert view.energy(agv, m.node("A"), m.node("C"), load_weight=5.0) == 0.0


def test_the_route_cost_asks_the_router_for_the_travel_of_the_vehicle() -> None:
    """The router is asked as for the travel the cost is for: the vehicle, the two nodes, the load weight, no node to
    avoid and the purpose ``travel``, as 0.18.0's dispatch and repositioning contexts asked it."""

    class Spy:
        def __init__(self) -> None:
            self.requests: list[RouteRequest] = []

        def route(self, request: RouteRequest, view: Any) -> Route | None:
            self.requests.append(request)
            return ShortestDistanceRouter().route(request, view)

    spy = Spy()
    w, c = world(router=spy)
    agv, nodes = w.agvs["vehicle-0"], w.nodes
    assert c.view.route_cost(agv, nodes["N1"], nodes["N3"]) == 10.0
    assert c.view.route_cost(agv, nodes["N1"], nodes["WH_A_OUT"], load_weight=7.5, purpose="rest") == 5.0
    assert [(r.agv, r.origin, r.destination, r.load_weight, r.avoid, r.purpose) for r in spy.requests] == [
        (agv, nodes["N1"], nodes["N3"], 0.0, frozenset(), "travel"),
        (agv, nodes["N1"], nodes["WH_A_OUT"], 7.5, frozenset(), "rest"),
    ]


def test_an_invalid_route_raises_naming_the_router_in_the_energy_estimate() -> None:
    """A router's answer that visits a node twice is refused by the energy estimate, which walks its arcs, with the
    ``ValueError`` a travel's route raises (0.18.0's charger estimate refused it so); without the check the estimate
    failed on an assertion. The route cost passes the answer on unchecked, as 0.18.0's rankings did: a travel checks
    the route it follows."""

    class Detour:
        def route(self, request: RouteRequest, view: Any) -> Route:
            return Route((request.origin, request.origin, request.destination), 1.0)

    w, c = world(router=Detour())
    agv, nodes = w.agvs["vehicle-0"], w.nodes
    assert c.view.route_cost(agv, nodes["N1"], nodes["WH_B_IN"]) == 1.0
    with pytest.raises(ValueError, match="Detour returned an invalid route from N1 to WH_B_IN: it visits a node twice"):
        c.view.energy(agv, nodes["N1"], nodes["WH_B_IN"])


@pytest.mark.parametrize(
    ("route", "problem"),
    [
        (("N2", "N3", "WH_B_IN"), "it does not start at N1"),
        (("N1", "N2", "N3"), "it does not end at WH_B_IN"),
        (("N1", "N3", "WH_B_IN"), "there is no arc from N1 to N3"),
    ],
    ids=["wrong-start", "wrong-end", "missing-arc"],
)
def test_an_invalid_route_is_refused_by_the_energy_estimate_whatever_the_shape(
    route: tuple[str, ...], problem: str
) -> None:
    """The estimate walks the route's arcs: a route that does not start where asked, does not end where asked or jumps
    over a node raises the ``ValueError`` of a travel's route, naming the router (the other shape, a node visited
    twice, is the test above)."""

    class Crooked:
        def route(self, request: RouteRequest, view: Any) -> Route:
            return Route(tuple(nodes[name] for name in route), 1.0)

    w, c = world(router=Crooked())
    nodes = w.nodes
    agv = w.agvs["vehicle-0"]
    with pytest.raises(ValueError, match=f"Crooked returned an invalid route from N1 to WH_B_IN: {problem}"):
        c.view.energy(agv, nodes["N1"], nodes["WH_B_IN"])


def test_a_node_equal_to_the_graphs_answers_as_the_graphs_own() -> None:
    """A caller's node equal to the graph's node and another object is accepted as origin or destination: the route
    cost and the energy are those of the graph's own node."""
    w, c = world()
    agv, nodes = w.agvs["vehicle-0"], w.nodes
    n1, end = nodes["N1"], nodes["WH_B_IN"]
    copy = Node(n1.id, n1.x, n1.y)
    assert copy == n1 and copy is not n1
    assert c.view.route_cost(agv, copy, end) == c.view.route_cost(agv, n1, end) == 15.0
    assert c.view.route_cost(agv, end, copy) == c.view.route_cost(agv, end, n1) == 15.0
    assert c.view.energy(agv, copy, end) == c.view.energy(agv, n1, end) > 0


def test_places_service_nodes_and_the_standard_search() -> None:
    w, c = world()
    view, agvs = c.view, w.agvs
    area = w.areas["PA"]
    assert view.parking_free(area) == 2
    w.fleet.send(agvs["vehicle-0"], area, "rest")
    assert view.parking_free(area) == 1  # the reservation counts
    assert not view.on_service_node(agvs["vehicle-3"])  # on WH_A_OUT, under free flow
    assert view.standard_target(agvs["vehicle-1"]) == standard_target(
        w.fleet.executor, agvs["vehicle-1"], idle=True, purpose="rest"
    )


def test_on_a_service_node_under_a_controller_of_occupancy() -> None:
    w, c = world(
        agv_type=builder_type(length=0.0),
        controller=lambda env, graph: ReservationController(env=env, graph=graph),
    )
    assert c.view.on_service_node(w.agvs["vehicle-3"])  # WH_A_OUT, the source's node
    assert not c.view.on_service_node(w.agvs["vehicle-0"])


def test_a_vehicle_of_no_fleet_of_the_coordinator_is_refused() -> None:
    w, c = world()
    other = line_world()
    with pytest.raises(ValueError, match="not a vehicle of a fleet of coordinator-0"):
        c.view.node(other.agvs["vehicle-0"])


def test_a_position_with_an_approach_and_no_lanes_costs_the_routers_route() -> None:
    """Without lane nodes a position's approach does not change the route: the router is asked once."""

    class Approached(Buffer):
        def approach(self, position: Position, operation: Operation) -> tuple[Any, ...]:
            return (position.node,)

    w = line_world(
        activate=False,
        holders=lambda env, ref: {"AP": Approached(env=env, name="AP", node=ref("N2"), capacity=1, sink=True)},
    )
    c = Coordinator(env=w.env, fleets=[w.fleet])
    w.env.activate()
    agv, position = w.agvs["vehicle-0"], w.holders["AP"].positions[0]
    assert w.fleet.executor.lane_nodes == frozenset()
    assert c.view.route_cost(agv, w.nodes["N1"], position) == c.view.route_cost(agv, w.nodes["N1"], w.nodes["N2"])
    assert c.view.route_cost(agv, position, w.nodes["N1"], loaded=True) == c.view.route_cost(
        agv, w.nodes["N2"], w.nodes["N1"]
    )


def test_the_view_exposes_queries_only() -> None:
    _, c = world()
    public = {name for name in dir(c.view) if not name.startswith("_")}
    assert public == QUERIES
