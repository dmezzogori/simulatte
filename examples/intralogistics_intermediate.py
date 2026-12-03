"""Intralogistics simulation with plots; install ``simulatte[plot]`` to run directly.

Call ``main(plot=False)`` to run without plotting dependencies.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from simpy.events import ProcessGenerator

from simulatte.environment import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Controller,
    Coordinator,
    Fleet,
    FleetTimeSeries,
    LayoutGraph,
    NearestIdle,
    NearestParking,
    Node,
    ParkingArea,
    SKU,
    TransportRequest,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit


def fmt_time(value: float | None) -> str:
    return "-" if value is None else f"{value:7.1f}"


@dataclass
class Order:
    """An order of `quantity` pallets of `sku`: one transport request per pallet, complete when every mission is."""

    sku: SKU
    quantity: int
    created_at: float
    requests: list[TransportRequest] = field(default_factory=list)

    def times(self, attribute: str) -> float | None:
        """The latest `attribute` of the order's missions (``confirmed_at``, ``picked_up_at``, ``concluded_at``), or
        None while one of them has none."""
        latest = 0.0
        for request in self.requests:
            value = None if request.mission is None else getattr(request.mission, attribute)
            if value is None:
                return None
            latest = max(latest, value)
        return latest

    @property
    def agvs(self) -> str:
        return ",".join(sorted({r.mission.agv.id for r in self.requests if r.mission is not None})) or "-"


def order_batches(
    env: Environment,
    coordinator: Coordinator,
    raw_materials: Buffer,
    finished_goods: Buffer,
    skus: list[SKU],
    orders: list[Order],
) -> ProcessGenerator:
    steel, plastic, electronics = skus
    batches: list[tuple[float, list[tuple[SKU, int]]]] = [
        (0, [(steel, 1), (plastic, 2), (electronics, 3)]),
        (1800, [(steel, 1), (plastic, 3), (plastic, 2)]),
        (1800, [(electronics, 3), (steel, 1)]),
    ]
    for delay, batch in batches:
        if delay > 0:
            yield env.timeout(delay)
        for sku, quantity in batch:
            order = Order(sku, quantity, env.now)
            for _ in range(quantity):  # one request per pallet of the order
                pallet = raw_materials.available(sku)
                assert pallet is not None, f"no pallet of {sku.id} left in {raw_materials.id}"
                order.requests.append(coordinator.request(pallet, finished_goods))
            orders.append(order)


def main(*, plot: bool = True) -> None:
    with Environment() as env:
        # --- Nodes ---
        rm_in = Node(id="RM_IN", x=0, y=0)
        rm_out = Node(id="RM_OUT", x=20, y=0)
        c1 = Node(id="C1", x=40, y=0)
        c2 = Node(id="C2", x=60, y=0)
        c3 = Node(id="C3", x=80, y=0)
        fg_in = Node(id="FG_IN", x=100, y=0)
        fg_out = Node(id="FG_OUT", x=120, y=0)
        prod_a = Node(id="PROD_A", x=40, y=-25)
        prod_b = Node(id="PROD_B", x=80, y=-25)
        p = Node(id="P", x=40, y=25)

        all_nodes = [rm_in, rm_out, c1, c2, c3, fg_in, fg_out, prod_a, prod_b, p]

        # --- Arcs ---
        arcs = [
            Arc(rm_in, rm_out, bidirectional=True),
            Arc(fg_in, fg_out, bidirectional=True),
            Arc(rm_out, c1, bidirectional=True),
            Arc(c1, c2, bidirectional=True),
            Arc(c2, c3, bidirectional=True),
            Arc(c3, fg_in, bidirectional=True),
            Arc(c1, p, bidirectional=True),
            Arc(c1, prod_a, bidirectional=True),
            Arc(c3, prod_b, bidirectional=True),
            Arc(prod_a, prod_b, bidirectional=False),
        ]

        graph = LayoutGraph(all_nodes, arcs)

        # The graph is the network of the environment's layout; everything below refers to it through handles.
        layout = env.layout
        layout.set_network(Explicit(graph))

        # --- SKUs ---
        steel = SKU(id="Steel Sheets", weight=80.0, volume=0.3)
        plastic = SKU(id="Plastic Pellets", weight=15.0, volume=0.8)
        electronics = SKU(id="Electronics", weight=2.0, volume=0.5)
        skus = [steel, plastic, electronics]

        # --- Buffers: raw materials ship from their output bay, finished goods arrive at their input bay; a pallet
        # takes 20 s to pick and 13 s to put away ---
        raw_materials = Buffer(
            env=env,
            name="Raw Materials",
            node=layout.node("RM_OUT"),
            capacity=60,
            initial={sku: 20 for sku in skus},
            pick_time=20.0,
            put_time=13.0,
        )

        finished_goods = Buffer(
            env=env,
            name="Finished Goods",
            node=layout.node("FG_IN"),
            capacity=60,
            pick_time=20.0,
            put_time=13.0,
        )

        # --- Fleet ---
        speed_profile = TrapezoidalProfile(
            max_speed=1.5,
            acceleration=0.8,
            deceleration=1.0,
        )
        agv_type = AGVType(
            name="standard",
            speed_profile=speed_profile,
            battery_capacity=200.0,
            weight_capacity=100.0,
            volume_capacity=3.0,
            depletion_fn=lambda distance, load_weight, speed: distance * 0.01,
            load_time=10.0,
            unload_time=8.0,
        )
        starting_nodes = [layout.node("RM_OUT"), layout.node("C2"), layout.node("P")]
        agvs = [
            AGV(env=env, agv_type=agv_type, agv_id=f"AGV-{i + 1}", initial_node=node)
            for i, node in enumerate(starting_nodes)
        ]

        # --- Parking ---
        parking = ParkingArea(env=env, name="Parking", node=layout.node("P"), capacity=3)

        # --- Fleet and coordinator: the nearest idle vehicle takes the oldest request, idle vehicles park ---
        fleet = Fleet(env=env, graph=layout.graph(), vehicles=agvs, parking_areas=[parking])
        coordinator = Coordinator(
            env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
        )

        # --- Metrics ---
        ts_collector = FleetTimeSeries(fleet).attach(env)

        # Record initial stock
        initial_rm = {sku: len(raw_materials.pallets(sku)) for sku in skus}
        initial_fg = {sku: len(finished_goods.pallets(sku)) for sku in skus}

        # Start order generation
        orders: list[Order] = []
        env.process(order_batches(env, coordinator, raw_materials, finished_goods, skus, orders))

        # Run simulation (120 minutes)
        env.run(until=7200.0)

        # --- Text output ---
        completed_orders = [o for o in orders if o.times("concluded_at") is not None]
        still_open = len(orders) - len(completed_orders)
        avg_fulfillment = 0.0
        if completed_orders:
            spans = [(o.times("concluded_at") or 0.0) - o.created_at for o in completed_orders]
            avg_fulfillment = math.fsum(spans) / len(spans)

        print("Manufacturing Plant Floor — Intermediate Example")
        print(f"Layout: {len(graph.nodes)} nodes, {len(arcs)} arcs")
        print(f"Fleet: {len(agvs)} AGVs")
        print(f"Simulation time: {env.now:.0f}s ({env.now / 60:.0f} min)")
        print(f"Orders: {len(orders)} submitted, {len(completed_orders)} completed, {still_open} open")
        print(f"Avg fulfillment time: {avg_fulfillment:.1f}s")
        print()

        print("order sku                   qty confirm    pick conclude agv")
        for idx, order in enumerate(orders, start=1):
            print(
                f"{idx:>5} {order.sku.id:<22} {order.quantity:>3}"
                f" {fmt_time(order.times('confirmed_at'))}"
                f" {fmt_time(order.times('picked_up_at'))}"
                f" {fmt_time(order.times('concluded_at'))} {order.agvs}"
            )

        print()
        print("Fleet report:")
        for agv in agvs:
            print(
                f"  {agv.id}: utilization={agv.utilization():.1%}, state={agv.state.name}, node={agv.current_node.id}"
            )

        print()
        print("Warehouse inventory:")
        for sku in skus:
            rm_now = len(raw_materials.pallets(sku))
            fg_now = len(finished_goods.pallets(sku))
            print(f"  {sku.id:<22} RM: {initial_rm[sku]:>3} -> {rm_now:>3}  FG: {initial_fg[sku]:>3} -> {fg_now:>3}")

        # --- Plots ---
        if plot:
            ts_collector.plot_fleet_utilization()
            ts_collector.plot_open_requests()


if __name__ == "__main__":
    main()
