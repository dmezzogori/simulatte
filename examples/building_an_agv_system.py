"""Building an AGV system from scratch: layout, buffers, fleet, and metrics.

Demonstrates how to assemble a complete intralogistics simulation using
simulatte's intralogistics modules step by step:

1. Define a layout graph (nodes + arcs) and declare it on the environment's layout
2. Create buffers holding pallets
3. Configure an AGV fleet with a trapezoidal speed profile
4. Wire everything together with a Fleet and a Coordinator whose controller dispatches and parks
5. Open transport requests, one per pallet, and run the simulation
6. Read per-mission times and fleet utilisation

Simplification note: a generous battery capacity (1000.0) is used and no
charging station is added, so the AGVs never need to recharge during the
run. This keeps the example focused on the core wiring steps; see the
advanced intralogistics example for battery lifecycle and charging.
"""

from __future__ import annotations

import math

from simulatte.environment import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Controller,
    Coordinator,
    Fleet,
    FreeFlowController,
    LayoutGraph,
    MissionState,
    NearestIdle,
    NearestParking,
    Node,
    ParkingArea,
    SKU,
    ShortestDistanceRouter,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit


def fmt_time(value: float | None) -> str:
    return "-" if value is None else f"{value:7.1f}"


def main() -> None:
    with Environment() as env:
        # ------------------------------------------------------------------ #
        # 1. Layout graph                                                     #
        # ------------------------------------------------------------------ #
        # Simple T-shaped layout:
        #
        #   STORE_OUT(0,0) -- C1(10,0) -- C2(20,0) -- LINE_IN(30,0)
        #                         |
        #                      PARK(10,10)
        #
        store_out = Node(id="STORE_OUT", x=0.0, y=0.0)
        c1 = Node(id="C1", x=10.0, y=0.0)
        c2 = Node(id="C2", x=20.0, y=0.0)
        line_in = Node(id="LINE_IN", x=30.0, y=0.0)
        park_node = Node(id="PARK", x=10.0, y=10.0)

        arcs = [
            Arc(source=store_out, target=c1, bidirectional=True),
            Arc(source=c1, target=c2, bidirectional=True),
            Arc(source=c2, target=line_in, bidirectional=True),
            Arc(source=c1, target=park_node, bidirectional=True),
        ]
        graph = LayoutGraph([store_out, c1, c2, line_in, park_node], arcs)

        # The graph is the network of the environment's layout. Every component below refers to its nodes and to the
        # graph through handles; the layout resolves them when the run starts.
        layout = env.layout
        layout.set_network(Explicit(graph))

        # ------------------------------------------------------------------ #
        # 2. SKUs and buffers                                                 #
        # ------------------------------------------------------------------ #
        sku_a = SKU(id="ComponentA", weight=5.0, volume=0.2)
        sku_b = SKU(id="ComponentB", weight=10.0, volume=0.4)
        products = [sku_a, sku_b]

        # A buffer is a set of positions served from one node, each holding at most one pallet.
        storage = Buffer(
            env=env,
            name="Storage",
            node=layout.node("STORE_OUT"),
            capacity=80,
            initial={sku_a: 50, sku_b: 30},
            pick_time=7.0,
            put_time=4.0,
        )

        production_line = Buffer(
            env=env,
            name="ProductionLine",
            node=layout.node("LINE_IN"),
            capacity=20,
            pick_time=2.0,
            put_time=2.0,
        )

        # ------------------------------------------------------------------ #
        # 3. AGV fleet                                                        #
        # ------------------------------------------------------------------ #
        speed_profile = TrapezoidalProfile(
            max_speed=1.5,
            acceleration=0.8,
            deceleration=0.8,
        )
        agv_type = AGVType(
            name="standard",
            speed_profile=speed_profile,
            battery_capacity=1000.0,
            weight_capacity=50.0,
            volume_capacity=2.0,
            load_time=5.0,
            unload_time=5.0,
        )
        # Two AGVs starting at C1 (ids are generated: agv-0, agv-1)
        agvs = [AGV(env=env, agv_type=agv_type, initial_node=layout.node("C1")) for _ in range(2)]

        # ------------------------------------------------------------------ #
        # 4. Parking area, fleet and coordinator                              #
        # ------------------------------------------------------------------ #
        parking = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=2)

        fleet = Fleet(
            env=env,
            graph=layout.graph(),
            vehicles=agvs,
            parking_areas=[parking],
            traffic_controller=FreeFlowController(),
            router=ShortestDistanceRouter(),
        )
        # The controller's slots decide: the nearest idle vehicle takes the oldest open request, an idle vehicle
        # goes to the nearest parking area with a place.
        coordinator = Coordinator(
            env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
        )

        # ------------------------------------------------------------------ #
        # 5. Open transport requests, one per pallet                          #
        # ------------------------------------------------------------------ #
        requests = []
        for sku in [sku_a, sku_b, sku_a, sku_b, sku_a]:
            pallet = storage.available(sku)
            assert pallet is not None
            requests.append(coordinator.request(pallet, production_line))

        # Record initial stock
        inv_start = {buffer: {s: len(buffer.pallets(s)) for s in products} for buffer in [storage, production_line]}

        # ------------------------------------------------------------------ #
        # 6. Run and print metrics                                            #
        # ------------------------------------------------------------------ #
        env.run(until=300.0)

        missions = [request.mission for request in requests]
        completed = [m for m in missions if m is not None and m.state is MissionState.CONCLUDED]

        avg_fulfillment = 0.0
        if completed:
            avg_fulfillment = math.fsum((m.concluded_at or 0.0) - m.confirmed_at for m in completed) / len(completed)

        print("Building an AGV System — step-by-step example")
        print(f"Layout: {len(graph.nodes)} nodes, {len(arcs)} arcs")
        print(f"Fleet: {len(agvs)} AGVs")
        print(f"Requests: {len(requests)} opened")
        print(f"Simulation time: {env.now:.1f}s")
        print()

        print(f"Completed missions: {len(completed)}/{len(requests)}")
        print(f"Avg mission time: {avg_fulfillment:.1f}s")
        print()

        print("request sku            state      confirm   pick   drop agv")
        for idx, (request, mission) in enumerate(zip(requests, missions, strict=True), start=1):
            state = "open" if mission is None else mission.state.value
            print(
                f"{idx:>7} {request.pallet.sku.id:<14} {state:<10}"
                f" {fmt_time(None if mission is None else mission.confirmed_at)}"
                f" {fmt_time(None if mission is None else mission.picked_up_at)}"
                f" {fmt_time(None if mission is None else mission.dropped_off_at)}"
                f" {'-' if mission is None else mission.agv.id}"
            )

        print()
        print("Inventory (start -> end):")
        for buffer in [storage, production_line]:
            print(f"  {buffer.name}:")
            for sku in products:
                start = inv_start[buffer][sku]
                end = len(buffer.pallets(sku))
                print(f"    {sku.id:<14} {start:>3} -> {end:>3}")

        print()
        print("Fleet report:")
        utilization = math.fsum(agv.utilization() for agv in agvs) / len(agvs)
        print(f"  Overall utilization: {utilization:.1%}")
        for agv in agvs:
            level = agv.battery_level_now() or 0.0
            print(
                f"  {agv.id}: state={agv.state.name},"
                f" battery={level / agv_type.battery_capacity:.0%},"
                f" node={agv.current_node.id}"
            )


if __name__ == "__main__":
    main()
