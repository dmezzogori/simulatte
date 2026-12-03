from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from simulatte.intralogistics.agv import AGV, AGVType
from simulatte.intralogistics.buffer import Buffer
from simulatte.intralogistics.charging import ChargingStation
from simulatte.intralogistics.control import Controller
from simulatte.intralogistics.coordinator import Coordinator, TransportRequest
from simulatte.intralogistics.fleet import Fleet, FleetCoordinator
from simulatte.intralogistics.graph import Arc, LayoutGraph, Node
from simulatte.intralogistics.parking import ParkingArea
from simulatte.intralogistics.policies import NearestIdle, StayInPlace, ThresholdThenFull
from simulatte.intralogistics.sku import SKU
from simulatte.intralogistics.speed import TrapezoidalProfile
from simulatte.intralogistics.warehouse import Warehouse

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

    Builds a 5-node linear graph::

        WH_A_OUT(0,0) -- N1(5,0) -- N2(10,0) -- N3(15,0) -- WH_B_IN(20,0)

    with bidirectional arcs, a source buffer ``WH-A`` of `products` at the left end (`source_capacity` positions, a
    pick time of 1.0), a sink buffer ``WH-B`` at the right end (`sink_capacity` positions, by default
    ``max(2, n_agvs)``; a put time of 1.0), a charging station at ``N2`` and a parking area at ``N1``, and *n_agvs*
    AGVs starting parked at ``N1`` (``parking_area.arrive`` is called for each before activation). The default
    products are ``SKU("A", 1.0, 0.1)`` and ``SKU("B", 2.0, 0.2)``. The vehicle type has a load and an unload time of
    1.0 and ``battery_capacity=agv_battery_capacity``.

    Entities are named ``f"{prefix}{default}"``: nodes as above, buffers ``WH-A`` and ``WH-B``, charging station
    ``CS-CENTER``, parking area ``PA-N1`` and fleet ``fleet``. AGVs are named ``f"{prefix}agv-{i}"`` when a prefix is
    given and ``vehicle-<i>`` without one. A prefix keeps several systems apart in one environment: they share the
    environment's one coordinator and each has its own fleet.

    ``layout`` defaults to ``env.layout``. All components receive handles of it and the result's ``graph`` is
    ``layout.graph()``, a ``GraphRef``. Physical getters become available after ``layout.prepare()`` or environment
    activation.

    If no network is declared, the builder declares the five-node line.
    Otherwise ``nodes`` is required: its exact role keys are ``WH_A_OUT``, ``N1``,
    ``N2``, ``N3``, ``WH_B_IN`` (unprefixed), with node/port refs from this layout.
    Declare a union network and pass distinct mappings to compose independent lines;
    the builder never replaces an existing network. Partial file network patches
    may override the builder defaults.

    ``traffic_controller`` and ``router`` go to the fleet (defaults: free flow, shortest distance);
    ``agv_length`` is the ``length`` of the AGV type, which ``ReservationController`` requires; ``agv_width`` is its
    ``width`` (by default half the length; the two give the vehicle's footprint on the layout).

    **Coordinator.** When the environment has a coordinator, the system's fleet joins it, and a `controller` argument
    raises ``ValueError``: the coordinator's controller decides for every fleet. Otherwise the builder creates the
    coordinator ``coordinator`` with `controller`, by default
    ``Controller(charging=ThresholdThenFull(threshold=0.6), dispatch=NearestIdle(), rest=StayInPlace())``. A
    `controller` without a rest slot keeps a charged vehicle on ``CS-CENTER``: it holds its station's place until a
    mission queued for it starts.

    **The default battery.** The vehicle's default speed profile slows it in proportion to its battery level, so the
    times of a run depend on the battery capacity, and an undersized battery shows as a slow vehicle before it shows
    as a failure. The default capacity is 100.0 (one unit of energy per metre) and the default charging slot
    threshold 0.6. The worst case between two charging decisions is a mission started just above the threshold from
    ``WH_B_IN`` (20 m unloaded, 20 m loaded: 40 units) and then 10 m to the charger at ``N2``: 50 units. A threshold
    of 0.5 is exactly enough and 0.6 leaves 10 units for a step aside, whereas ``ThresholdThenFull()`` (0.2) fails the
    run with ``battery_depleted`` after four deliveries. With the defaults the levels at the decisions of the
    first three transfers are 100 and 75.

    The buffers are placed with ``obstacle=False``. Plain bay nodes have no owner
    clearance exemption: use a port connector for an obstructing buffer.

    Returns:
        A :class:`SimpleSystem`; ``system.transfer()`` opens a transport request from the source to the sink.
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
        weight_capacity=500.0,
        volume_capacity=10.0,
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


def _legacy_simple_system(
    env: Environment,
    *,
    n_agvs: int = 2,
    agv_max_speed: float = 2.0,
    agv_acceleration: float = 1.0,
    agv_battery_capacity: float = 100.0,
    agv_weight_capacity: float = 500.0,
    agv_volume_capacity: float = 10.0,
    products: list[SKU] | None = None,
    initial_inventory_a: dict[SKU, int] | None = None,
    initial_inventory_b: dict[SKU, int] | None = None,
    prefix: str = "",
    layout: Layout | None = None,
    nodes: Mapping[str, NodeRef | PortRef] | None = None,
    traffic_controller: TrafficController | None = None,
    router: Router | None = None,
    agv_length: float | None = None,
    agv_width: float | None = None,
) -> tuple[FleetCoordinator, list[AGV], Warehouse, Warehouse, GraphRef]:
    """The builder of 0.18.0 on ``FleetCoordinator`` and ``Warehouse``, kept for the modules not migrated yet (Task 18
    deletes it). Create a complete intralogistics system with sensible defaults.

    Builds a 5-node linear graph::

        WH_A_OUT(0,0) -- N1(5,0) -- N2(10,0) -- N3(15,0) -- WH_B_IN(20,0)

    with bidirectional arcs, two warehouses (A at the left end, B at the right
    end), a charging station at N2, and *n_agvs* AGVs starting at N1.

    Entities are named ``f"{prefix}{default}"``: nodes as above, warehouses ``WH-A`` and ``WH-B``, charging
    station ``CS-CENTER``, parking area ``PA-N1`` and coordinator ``fleet``. AGVs are named ``f"{prefix}agv-{i}"``
    when a prefix is given and ``vehicle-<i>`` without one. A prefix keeps several systems apart in one environment.

    ``layout`` defaults to ``env.layout``. All components receive handles of it and the fifth return value is
    ``layout.graph()``, a ``GraphRef``. Physical getters become available after ``layout.prepare()`` or environment
    activation.

    If no network is declared, the builder declares the five-node line.
    Otherwise ``nodes`` is required: its exact role keys are ``WH_A_OUT``, ``N1``,
    ``N2``, ``N3``, ``WH_B_IN`` (unprefixed), with node/port refs from this layout.
    Declare a union network and pass distinct mappings to compose independent lines;
    the builder never replaces an existing network. Partial file network patches
    may override the builder defaults.

    ``traffic_controller`` and ``router`` go to the coordinator (defaults: free flow, shortest distance);
    ``agv_length`` is the ``length`` of the AGV type, which ``ReservationController`` requires; ``agv_width`` is its
    ``width`` (by default half the length; the two give the vehicle's footprint on the layout).

    The warehouses are placed with ``obstacle=False``. Plain bay nodes have no owner
    clearance exemption: use a port connector for an obstructing warehouse.

    Returns:
        ``(coordinator, agvs, warehouse_a, warehouse_b, graph)``
    """
    layout = env.layout if layout is None else layout
    if layout.env is not env:
        from simulatte.layout import LayoutError

        raise LayoutError("builder layout belongs to another environment")

    # -- Default products --
    if products is None:
        products = [SKU("A", 1.0, 0.1), SKU("B", 2.0, 0.2)]

    # -- Graph --
    graph, endpoints = _layout_graph(layout, nodes, prefix)
    wh_a_out, n1, n2, _, wh_b_in = endpoints
    bays_a, bays_b = [wh_a_out], [wh_b_in]

    # -- Default inventories --
    if initial_inventory_a is None:
        initial_inventory_a = {sku: 100 for sku in products}
    if initial_inventory_b is None:
        initial_inventory_b = {}

    # -- Warehouses --
    warehouse_a = Warehouse(
        env=env,
        name=f"{prefix}WH-A",
        input_bays=bays_a,
        output_bays=bays_a.copy(),
        n_slots=max(2, n_agvs),
        products=products,
        initial_inventory=initial_inventory_a,
        pick_time=1.0,
        put_time=1.0,
    )

    warehouse_b = Warehouse(
        env=env,
        name=f"{prefix}WH-B",
        input_bays=bays_b,
        output_bays=bays_b.copy(),
        n_slots=max(2, n_agvs),
        products=products,
        initial_inventory=initial_inventory_b,
        pick_time=1.0,
        put_time=1.0,
    )

    layout.place(warehouse_a, obstacle=False)
    layout.place(warehouse_b, obstacle=False)

    # -- Charging station at N2 (center) --
    charging_station = ChargingStation(
        env=env,
        name=f"{prefix}CS-CENTER",
        node=n2,
        n_slots=max(1, n_agvs),
    )

    # -- Speed profile and AGV type --
    speed_profile = TrapezoidalProfile(
        max_speed=agv_max_speed,
        acceleration=agv_acceleration,
        deceleration=agv_acceleration,
    )

    agv_type = AGVType(
        name="standard",
        speed_profile=speed_profile,
        battery_capacity=agv_battery_capacity,
        weight_capacity=agv_weight_capacity,
        volume_capacity=agv_volume_capacity,
        load_time=1.0,
        unload_time=1.0,
        length=agv_length,
        width=agv_width,
    )

    # -- Fleet --
    agvs: list[AGV] = [
        AGV(
            env=env,
            agv_type=agv_type,
            agv_id=f"{prefix}agv-{i}" if prefix else f"vehicle-{i}",
            initial_node=n1,
        )
        for i in range(n_agvs)
    ]

    # -- Parking area at N1 --
    parking_area = ParkingArea(
        env=env,
        name=f"{prefix}PA-N1",
        node=n1,
        capacity=n_agvs,
    )

    # -- Coordinator --
    coordinator = FleetCoordinator(
        env=env,
        graph=graph,
        fleet=agvs,
        warehouses=[warehouse_a, warehouse_b],
        charging_stations=[charging_station],
        parking_areas=[parking_area],
        traffic_controller=traffic_controller,
        router=router,
        name=f"{prefix}fleet",
    )

    return coordinator, agvs, warehouse_a, warehouse_b, graph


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
