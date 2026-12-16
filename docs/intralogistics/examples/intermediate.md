# Intermediate: a plant floor written by hand

A network of ten nodes built from `Node` and `Arc`, three SKUs, three vehicles that park when idle, and orders
that arrive in three batches. Read it to see a model assembled without a builder, and time series plotted.

You should know the parts of a model, as after the [tutorial](../tutorial/network-and-buffers.md).

![The map of the model: a straight corridor from the buffer Raw Materials on the left to the buffer Finished Goods on the right, a parking area on a spur above it, a one-way bypass below it, and three vehicles carrying pallets to the right](../../assets/intralogistics/example-intermediate.png)

<!-- The harness shot `intermediate-fit` (node studio/harness/render.mjs): the fixture intermediate-moving of studio/fixtures/map, a frame of examples/intralogistics_intermediate.py recorded with seed 0, at t = 78 s. -->

## The model

Raw Materials holds 20 pallets of each of three SKUs, and every order moves pallets from it to Finished Goods,
80 m along a two-way corridor. A parking area sits on a spur, and a one-way arc from `PROD_A` to `PROD_B` is a
second way forward. The traffic is free flow, so vehicles do not wait for one another.

Eight orders arrive in three batches, at 0, 30 and 60 minutes. An order of `n` pallets is `n` transport requests.

## What to look at

- **The network** is declared with `Explicit(LayoutGraph(nodes, arcs))`, and every component takes a handle,
  `layout.node("C1")`.
- **`Order`** is a class of the example, not of the library: it groups the requests of one order and reads its
  times from their missions.
- **`order_batches`** is a process that opens the requests of a batch and waits for the next.
- **`FleetTimeSeries`** records the utilization and the open requests over time, and plots them.

## The output

```text
Manufacturing Plant Floor — Intermediate Example
Layout: 10 nodes, 10 arcs
Fleet: 3 AGVs
Simulation time: 7200s (120 min)
Orders: 8 submitted, 8 completed, 0 open
Avg fulfillment time: 217.1s

order sku                   qty confirm    pick conclude agv
    1 Steel Sheets             1     0.0    30.0   106.0 AGV-1
    2 Plastic Pellets          2     0.0    61.7   137.8 AGV-2,AGV-3
    3 Electronics              3   137.8   223.2   299.7 AGV-1,AGV-2,AGV-3
    4 Steel Sheets             1  1800.0  1862.2  1939.2 AGV-1
    5 Plastic Pellets          3  1939.2  2025.4  2102.9 AGV-1,AGV-2,AGV-3
    6 Plastic Pellets          2  1939.4  2025.7  2103.3 AGV-2,AGV-3
    7 Electronics              3  3600.0  3662.8  3741.0 AGV-1,AGV-2,AGV-3
    8 Steel Sheets             1  3740.8  3828.1  3906.6 AGV-1

Fleet report:
  AGV-1: utilization=14.7%, state=IDLE, node=P
  AGV-2: utilization=12.8%, state=IDLE, node=P
  AGV-3: utilization=12.8%, state=IDLE, node=P

Buffer stock:
  Steel Sheets           RM:  20 ->  17  FG:   0 ->   3
  Plastic Pellets        RM:  20 ->  13  FG:   0 ->   7
  Electronics            RM:  20 ->  14  FG:   0 ->   6
```

Three vehicles serve an order of three pallets together, and the next order waits for them: order 3 is confirmed
at 137.8 s, when the first vehicles are free. Between batches the vehicles are parked at `P`, so the utilization
over two hours is low.

## The script

The script draws two plots at the end, which need the `plot` extra; in the browser they appear under the output.

```bash
uv run --extra plot python examples/intralogistics_intermediate.py
```

```python { .run }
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
    with Environment(seed=0) as env:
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
        print("Buffer stock:")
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
```
