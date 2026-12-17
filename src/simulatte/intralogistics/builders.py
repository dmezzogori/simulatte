from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.fleet import Fleet
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import NearestIdle, StayInPlace, ThresholdThenFull
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile

if TYPE_CHECKING:
    from simulatte.environment import Environment
    from simulatte.intralogistics.routing import Router
    from simulatte.intralogistics.traffic import TrafficController
    from simulatte.layout import GraphRef, Layout, NodeRef, PortRef


@dataclass(frozen=True)
class SimpleSystem:
    """The system :func:`build_simple_system` builds: its components, by name.

    ``source`` is ``"<prefix>WH-A"`` at ``WH_A_OUT``, ``sink`` ``"<prefix>WH-B"`` at ``WH_B_IN``, ``charging_station``
    ``"<prefix>CS-CENTER"`` at ``N2``, ``parking_area`` ``"<prefix>PA-N1"`` at ``N1``; ``graph`` is the layout's
    ``GraphRef``.
    """

    coordinator: Coordinator
    fleet: Fleet
    agvs: tuple[AGV, ...]
    source: Buffer
    sink: Buffer
    charging_station: ChargingStation
    parking_area: ParkingArea
    graph: GraphRef

    def transfer(self, sku: SKU | None = None) -> TransportRequest:
        """Open a transport request of the first available pallet of `sku` (default: the first product) from the
        source to the sink.

        ``ValueError`` naming the SKU and the source, and no request, when the source has no pallet of `sku` available
        (every one is reserved for a mission or has an open request)."""
        if sku is None:
            sku = self.source.source[0]
        pallet = self.source.available(sku)
        if pallet is None:
            raise ValueError(f"transfer: no pallet of {sku.id!r} is available at {self.source.id}")
        return self.coordinator.request(pallet, self.sink)


def build_simple_system(
    env: Environment,
    *,
    n_agvs: int = 2,
    agv_max_speed: float = 2.0,
    agv_acceleration: float = 1.0,
    agv_battery_capacity: float | None = 100.0,
    products: Sequence[SKU] | None = None,
    source_capacity: int = 100,
    sink_capacity: int | None = None,
    prefix: str = "",
    layout: Layout | None = None,
    nodes: Mapping[str, NodeRef | PortRef] | None = None,
    traffic_controller: TrafficController | None = None,
    router: Router | None = None,
    agv_length: float | None = None,
    agv_width: float | None = None,
    controller: Controller | None = None,
) -> SimpleSystem:
    """Create a complete intralogistics system with sensible defaults.

    Builds a 5-node line with arcs in both directions::

        WH_A_OUT(0,0) -- N1(5,0) -- N2(10,0) -- N3(15,0) -- WH_B_IN(20,0)

    with a source buffer ``WH-A`` at the left end, a sink buffer ``WH-B`` at the right end, a charging station
    ``CS-CENTER`` at ``N2``, a parking area ``PA-N1`` at ``N1`` and a fleet ``fleet`` whose vehicles start parked at
    ``N1``. Both buffers have a pick or put time of 1.0, and the vehicle type a load and an unload time of 1.0.

    **Coordinator.** When the environment has a coordinator, the system's fleet joins it. Otherwise the builder
    creates the coordinator ``coordinator`` with `controller`.

    **Network.** If no network is declared on the layout, the builder declares the five-node line. Otherwise `nodes`
    is required and the builder never replaces the network. To compose independent lines in one environment, declare
    one network that holds them all, and give each system a `prefix` and its own `nodes`.

    **The default battery.** The default speed profile slows a vehicle in proportion to its battery level, so an
    undersized battery shows as a slow vehicle before it fails the run. With the default capacity of 100.0 (one unit
    of energy per metre) the worst case between two charging decisions costs 50 units: a mission started from
    ``WH_B_IN`` and then the way to the charger. The default charging threshold of 0.6 covers it;
    ``ThresholdThenFull()`` with its own default of 0.2 fails the run with ``battery_depleted``.

    Physical getters such as ``agv.current_node`` are available after ``layout.prepare()`` or activation.

    The buffers are placed with ``obstacle=False``. A buffer that is an obstacle needs a port connector: a plain node
    inside its footprint is not exempt from the clearance check.

    Args:
        env: The environment.
        n_agvs: The number of vehicles.
        agv_max_speed: The top speed of the vehicles, in metres per unit of time.
        agv_acceleration: Their acceleration.
        agv_battery_capacity: Their battery capacity; None switches the battery off.
        products: The SKUs of the source. Defaults to ``SKU("A", 1.0, 0.1)`` and ``SKU("B", 2.0, 0.2)``.
        source_capacity: The number of positions of the source buffer.
        sink_capacity: The number of positions of the sink buffer; ``max(2, n_agvs)`` by default.
        prefix: Prepended to every entity name, to keep several systems apart in one environment. Vehicles are named
            ``<prefix>agv-<i>`` with a prefix and ``vehicle-<i>`` without one.
        layout: The layout to build on; ``env.layout`` by default.
        nodes: The handles of the five nodes, keyed ``WH_A_OUT``, ``N1``, ``N2``, ``N3`` and ``WH_B_IN``. Required when
            the layout already has a network.
        traffic_controller: The fleet's traffic controller; free flow by default.
        router: The fleet's router; shortest distance by default.
        agv_length: The ``length`` of the vehicle type, which ``ReservationController`` requires.
        agv_width: The ``width`` of the vehicle type; half the length by default.
        controller: The slots of the coordinator the builder creates. Defaults to
            ``Controller(charging=ThresholdThenFull(threshold=0.6), dispatch=NearestIdle(), rest=StayInPlace())``. A
            controller without a rest slot keeps a charged vehicle on the charging station.

    Returns:
        A :class:`SimpleSystem` with the parts by name; ``system.transfer()`` opens a transport request from the source
        to the sink.

    Raises:
        ValueError: The environment has a coordinator and a `controller` is given: the coordinator's controller decides
            for every fleet.
    """
    layout = env.layout if layout is None else layout
    if layout.env is not env:
        from simulatte.layout import LayoutError

        raise LayoutError("builder layout belongs to another environment")
    existing = Coordinator.of(env)
    if existing is not None and controller is not None:
        raise ValueError(
            f"build_simple_system: the environment has the coordinator {existing.id}, whose controller decides for "
            "every fleet; a controller argument is not accepted"
        )

    if products is None:
        products = [SKU("A", 1.0, 0.1), SKU("B", 2.0, 0.2)]
    sink_capacity = max(2, n_agvs) if sink_capacity is None else sink_capacity

    graph, endpoints = _layout_graph(layout, nodes, prefix)
    wh_a_out, n1, n2, _, wh_b_in = endpoints

    source = Buffer(
        env=env,
        name=f"{prefix}WH-A",
        node=wh_a_out,
        capacity=source_capacity,
        source=products,
        pick_time=1.0,
    )
    sink = Buffer(
        env=env,
        name=f"{prefix}WH-B",
        node=wh_b_in,
        capacity=sink_capacity,
        sink=True,
        put_time=1.0,
    )
    layout.place(source, obstacle=False)
    layout.place(sink, obstacle=False)

    charging_station = ChargingStation(env=env, name=f"{prefix}CS-CENTER", node=n2, n_slots=max(1, n_agvs))

    agv_type = AGVType(
        name="standard",
        speed_profile=TrapezoidalProfile(
            max_speed=agv_max_speed, acceleration=agv_acceleration, deceleration=agv_acceleration
        ),
        battery_capacity=agv_battery_capacity,
        load_time=1.0,
        unload_time=1.0,
        length=agv_length,
        width=agv_width,
    )
    agvs = tuple(
        AGV(
            env=env,
            agv_type=agv_type,
            agv_id=f"{prefix}agv-{i}" if prefix else f"vehicle-{i}",
            initial_node=n1,
        )
        for i in range(n_agvs)
    )

    parking_area = ParkingArea(env=env, name=f"{prefix}PA-N1", node=n1, capacity=n_agvs)
    for agv in agvs:
        parking_area.arrive(agv)

    fleet = Fleet(
        env=env,
        graph=graph,
        vehicles=agvs,
        parking_areas=[parking_area],
        charging_stations=[charging_station],
        traffic_controller=traffic_controller,
        router=router,
        name=f"{prefix}fleet",
    )
    if existing is not None:
        existing.add(fleet)
        coordinator = existing
    else:
        coordinator = Coordinator(
            env=env,
            fleets=[fleet],
            controller=Controller(charging=ThresholdThenFull(threshold=0.6), dispatch=NearestIdle(), rest=StayInPlace())
            if controller is None
            else controller,
            name="coordinator",
        )
    return SimpleSystem(coordinator, fleet, agvs, source, sink, charging_station, parking_area, graph)


_ROLES = ("WH_A_OUT", "N1", "N2", "N3", "WH_B_IN")


def _simple_graph(prefix: str) -> LayoutGraph:
    wh_a_out = Node(id=f"{prefix}WH_A_OUT", x=0.0, y=0.0)
    n1 = Node(id=f"{prefix}N1", x=5.0, y=0.0)
    n2 = Node(id=f"{prefix}N2", x=10.0, y=0.0)
    n3 = Node(id=f"{prefix}N3", x=15.0, y=0.0)
    wh_b_in = Node(id=f"{prefix}WH_B_IN", x=20.0, y=0.0)

    arcs = [
        Arc(source=wh_a_out, target=n1, bidirectional=True),
        Arc(source=n1, target=n2, bidirectional=True),
        Arc(source=n2, target=n3, bidirectional=True),
        Arc(source=n3, target=wh_b_in, bidirectional=True),
    ]
    return LayoutGraph([wh_a_out, n1, n2, n3, wh_b_in], arcs)


def _layout_graph(
    layout: Layout, nodes: Mapping[str, NodeRef | PortRef] | None, prefix: str
) -> tuple[GraphRef, list[NodeRef | PortRef]]:
    from simulatte.layout import Explicit, LayoutError, NodeRef, PortRef
    from simulatte.layout.binding import reject_node

    for value in () if nodes is None else nodes.values():  # a concrete node is named before any other mistake
        reject_node(value, component="build_simple_system", parameter="nodes")
    # Inspect declarations only: graph reads would freeze/generate the network.
    # A partial file patch inherits defaults, but cannot erase an existing code
    # network and trick the builder into replacing it.
    coordinator = layout._coordinator
    declared = any("network" in patch for _, patch in coordinator._code) or (
        coordinator.values.at(("network", "type"), explicit=True).state == "present"
    )
    if declared:
        if nodes is None:
            raise LayoutError("existing network requires a nodes mapping for WH_A_OUT, N1, N2, N3, WH_B_IN")
    elif nodes is not None:
        raise LayoutError("nodes mapping requires an already declared network")
    endpoints: list[NodeRef | PortRef]
    if nodes is not None:
        if set(nodes) != set(_ROLES):
            raise LayoutError("nodes must have exactly the role keys WH_A_OUT, N1, N2, N3, WH_B_IN")
        for ref in nodes.values():
            layout._accept_reference(ref, (NodeRef, PortRef))
        endpoints = [nodes[role] for role in _ROLES]
    else:
        layout.set_network(Explicit(_simple_graph(prefix)))
        endpoints = [layout.node(f"{prefix}{role}") for role in _ROLES]
    return layout.graph(), endpoints
