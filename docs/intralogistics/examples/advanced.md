# Advanced: a distribution hub over a shift

Three stores, five vehicles with batteries, orders at random intervals and a replenishment rule, over a shift
of eight hours. Read it to see charging, a process of your own that opens requests, and fleet KPIs.

You should know the parts of a model, as after the [tutorial](../tutorial/network-and-buffers.md).

![The map of the model: the buffer Receiving on an upper corridor that ends at Bulk Storage In, the buffers Bulk Storage and Dispatch on a lower corridor with a one-way bypass, and between the corridors a charging station with one vehicle charging and a parking area with three vehicles](../../assets/intralogistics/example-advanced.png)

<!-- The harness shot `advanced-symbol` (node studio/harness/render.mjs): the fixture advanced-charging of studio/fixtures/map, a frame of examples/intralogistics_advanced.py recorded with seed 42, at t = 11,600 s. -->

## The model

Goods come in at Receiving, are kept in Bulk Storage and leave from Dispatch. Bulk Storage ships from one bay
and receives at another, so it is two buffers. Customer orders move pallets from Bulk Storage to Dispatch, at
intervals of 5 to 10 minutes. A process of the example checks the stock of Bulk Storage every minute and, under
a reorder point, opens requests from Receiving.

The five vehicles slow down under 30 % of their battery and with a heavy load. A charging station with two
places and a parking area sit between the two corridors.

## What to look at

- **`TrapezoidalProfile`** takes `battery_degradation_fn` and `load_speed_factor_fn`, which make speed depend on
  the battery level and on the load.
- **The controller** is `Controller(charging=ThresholdThenFull(threshold=0.2), dispatch=RoundRobin(),
  rest=NearestParking())`: `RoundRobin` gives requests to idle vehicles in turns.
- **The random intervals** are drawn with `env.bind(Uniform(300, 600), ...)`, from a stream of the environment's
  seed, so the run is the same each time.
- **Replenishment** is a process of the script: to the dispatch slot its requests are like any other.
- **`FleetKPIs`** reports the missions, their times, the wait of requests, the energy and the charges.

## The output

```text
Multi-Buffer Distribution Hub — Advanced Example
Layout: 16 nodes, 16 arcs
Fleet: 5 AGVs
Simulation time: 28800s (480 min)

Shift summary:
  Total orders: 65 (63 outbound, 2 replenishment)
  Completed: 65, Failed: 0 (short of stock)
  Outbound:      63 completed, 0 failed
  Replenishment: 2 completed, 0 failed
  Avg outbound fulfillment time: 202.0s (3.4 min)
  Late outbound orders: 0

Buffer stock (start -> end):
  Receiving:
    Pallet-A-Heavy         200 ->   200
    Pallet-B-Medium        200 ->   200
    Pallet-C-Light         200 ->   190
    Pallet-D-Bulky         200 ->   200
    Pallet-E-Small         200 ->   200
  Bulk Storage:
    Pallet-A-Heavy          30 ->    14
    Pallet-B-Medium         30 ->    17
    Pallet-C-Light          30 ->    11
    Pallet-D-Bulky          30 ->    20
    Pallet-E-Small          30 ->    10
  Dispatch:
    Pallet-A-Heavy           0 ->    16
    Pallet-B-Medium          0 ->    13
    Pallet-C-Light           0 ->    29
    Pallet-D-Bulky           0 ->    10
    Pallet-E-Small           0 ->    20

Fleet report:
  AGV-1: utilization=12.7%, charging=0.3%, battery=80%, state=IDLE
  AGV-2: utilization=11.5%, charging=0.3%, battery=91%, state=IDLE
  AGV-3: utilization=20.5%, charging=0.5%, battery=17%, state=CHARGING
  AGV-4: utilization=17.9%, charging=0.3%, battery=41%, state=IDLE
  AGV-5: utilization=16.6%, charging=0.3%, battery=49%, state=IDLE
  Fleet utilization: 15.8%

Fleet KPIs:
  Missions:         98.00
  Mission time:     196.50s
  Request wait:     2.21s
  Travel (empty):   103.14s
  Travel (loaded):  93.37s
  Distance:         237.40 m
  Energy consumed:  639.52
  Charges:          6.00
```

All 65 orders are served and none is late. The vehicles are busy a sixth of the time: five is more than this
demand needs. A request waits 2.2 s for a vehicle on average, and the fleet charges six times in the shift.

## The script

The script draws four plots at the end, which need the `plot` extra; in the browser they appear under the
output.

```bash
uv run --extra plot python examples/intralogistics_advanced.py
```

```python { .run }
"""Intralogistics simulation with plots; install ``simulatte[plot]`` to run directly.

Call ``main(plot=False)`` to run without plotting dependencies.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from simpy.events import ProcessGenerator

from simulatte.distributions import Uniform
from simulatte.environment import Environment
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
    FleetKPIs,
    FleetTimeSeries,
    LayoutGraph,
    NearestParking,
    Node,
    Pallet,
    ParkingArea,
    RoundRobin,
    SKU,
    ThresholdThenFull,
    TransportRequest,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit


def fmt_kpi(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


@dataclass
class Order:
    """An order of pallets of `sku`: one transport request per pallet; complete when every mission has concluded.
    `short` counts the pallets the stock could not supply when the order was placed."""

    sku: SKU
    created_at: float
    due_date: float | None = None
    requests: list[TransportRequest] = field(default_factory=list)
    short: int = 0

    @property
    def concluded_at(self) -> float | None:
        """When the last of its missions concluded; None while one is open, or for an order short of stock."""
        if self.short or not self.requests:
            return None
        latest = 0.0
        for request in self.requests:
            mission = request.mission
            if mission is None or mission.concluded_at is None:
                return None
            latest = max(latest, mission.concluded_at)
        return latest


def first_available(buffers: list[Buffer], sku: SKU) -> Pallet | None:
    """The first pallet of `sku` without a request or a mission in `buffers`, taken in order."""
    for buffer in buffers:
        pallet = buffer.available(sku)
        if pallet is not None:
            return pallet
    return None


def place(coordinator: Coordinator, order: Order, quantity: int, sources: list[Buffer], to: Buffer) -> None:
    """Request `quantity` pallets of the order's SKU from `sources` to `to`, as many as the stock holds."""
    for _ in range(quantity):
        pallet = first_available(sources, order.sku)
        if pallet is None:
            order.short += 1
        else:
            order.requests.append(coordinator.request(pallet, to))


def outbound_order_stream(
    env: Environment,
    coordinator: Coordinator,
    bulk_storage: list[Buffer],
    dispatch: Buffer,
    skus: list[SKU],
    orders: list[Order],
    max_weight: float,
    max_volume: float,
) -> ProcessGenerator:
    rng = env.rng("outbound-orders")
    interval = env.bind(Uniform(300, 600), kind="scalar", stream="outbound-orders/interval", owner="outbound-orders")
    due_offset = env.bind(Uniform(1800, 3600), kind="scalar", stream="outbound-orders/due", owner="outbound-orders")
    while True:
        yield env.timeout(interval())
        sku = rng.choice(skus)
        max_by_weight = max(1, int(max_weight // sku.weight))
        max_by_volume = max(1, int(max_volume // sku.volume))
        max_qty = min(max_by_weight, max_by_volume)
        quantity = rng.randint(1, min(3, max_qty))
        order = Order(sku, env.now, due_date=env.now + due_offset())
        place(coordinator, order, quantity, bulk_storage, dispatch)  # one pallet per unit of the quantity
        orders.append(order)


def replenishment(
    env: Environment,
    coordinator: Coordinator,
    receiving: Buffer,
    bulk_storage: list[Buffer],
    reorder_points: dict[SKU, int],
    reorder_quantities: dict[SKU, int],
    orders: list[Order],
    every: float = 60.0,
) -> ProcessGenerator:
    """The example's own replenishment: every `every` seconds, a SKU whose pallets in bulk storage and on their way
    there fall below its reorder point gets an order of its reorder quantity from Receiving into the receiving bay of
    bulk storage. The coordinator's dispatch slot assigns these requests like any other."""
    bulk_in = bulk_storage[-1]
    while True:
        yield env.timeout(every)
        for sku, point in reorder_points.items():
            on_hand = sum(len(buffer.pallets(sku)) for buffer in bulk_storage)
            incoming = sum(
                1
                for order in orders
                if order.sku == sku and order.concluded_at is None
                for request in order.requests
                if request.mission is None or request.mission.concluded_at is None
            )
            if on_hand + incoming < point:
                order = Order(sku, env.now)
                place(coordinator, order, reorder_quantities[sku], [receiving], bulk_in)
                orders.append(order)


def main(*, plot: bool = True) -> None:
    with Environment(seed=42) as env:
        # --- Nodes (16) ---
        rcv_in = Node(id="RCV_IN", x=0, y=30)
        rcv_out = Node(id="RCV_OUT", x=20, y=30)
        r1 = Node(id="R1", x=50, y=30)
        r2 = Node(id="R2", x=80, y=30)
        bulk_in = Node(id="BULK_IN", x=110, y=30)
        chrg = Node(id="CHRG", x=80, y=15)
        park = Node(id="PARK", x=100, y=15)
        bulk_out = Node(id="BULK_OUT", x=20, y=0)
        b1 = Node(id="B1", x=50, y=0)
        b2 = Node(id="B2", x=80, y=0)
        b3 = Node(id="B3", x=110, y=0)
        dsp_in = Node(id="DSP_IN", x=140, y=0)
        dsp_out = Node(id="DSP_OUT", x=160, y=0)
        b4 = Node(id="B4", x=80, y=-20)
        b5 = Node(id="B5", x=100, y=-20)
        b6 = Node(id="B6", x=110, y=-20)

        all_nodes = [
            rcv_in,
            rcv_out,
            r1,
            r2,
            bulk_in,
            chrg,
            park,
            bulk_out,
            b1,
            b2,
            b3,
            dsp_in,
            dsp_out,
            b4,
            b5,
            b6,
        ]

        # --- Arcs (16) ---
        arcs = [
            # Buffer bays (bidirectional, adjacent pairs)
            Arc(rcv_in, rcv_out, bidirectional=True),
            Arc(dsp_in, dsp_out, bidirectional=True),
            # Upper corridor (bidirectional)
            Arc(rcv_out, r1, bidirectional=True),
            Arc(r1, r2, bidirectional=True),
            Arc(r2, bulk_in, bidirectional=True),
            # Lower corridor (bidirectional)
            Arc(bulk_out, b1, bidirectional=True),
            Arc(b1, b2, bidirectional=True),
            Arc(b2, b3, bidirectional=True),
            Arc(b3, dsp_in, bidirectional=True),
            # Vertical connector
            Arc(r2, b2, bidirectional=True),
            # Charging / parking branch
            Arc(r2, chrg, bidirectional=True),
            Arc(chrg, park, bidirectional=True),
            # Alternate lower route (one-way forward bypass)
            Arc(b2, b4, bidirectional=False),
            Arc(b4, b5, bidirectional=False),
            Arc(b5, b6, bidirectional=False),
            Arc(b6, b3, bidirectional=False),
        ]

        graph = LayoutGraph(all_nodes, arcs)

        # The graph is the network of the environment's layout; everything below refers to it through handles.
        layout = env.layout
        layout.set_network(Explicit(graph))

        # --- SKUs (5) ---
        pallet_a = SKU(id="Pallet-A-Heavy", weight=120.0, volume=0.5)
        pallet_b = SKU(id="Pallet-B-Medium", weight=50.0, volume=0.8)
        pallet_c = SKU(id="Pallet-C-Light", weight=10.0, volume=0.3)
        pallet_d = SKU(id="Pallet-D-Bulky", weight=30.0, volume=1.2)
        pallet_e = SKU(id="Pallet-E-Small", weight=5.0, volume=0.1)
        skus = [pallet_a, pallet_b, pallet_c, pallet_d, pallet_e]

        # --- Buffers: one per bay that missions use; a pallet's pick and put times are those of one unit ---
        receiving = Buffer(
            env=env,
            name="Receiving",
            node=layout.node("RCV_OUT"),
            capacity=1000,
            initial={sku: 200 for sku in skus},
            pick_time=23.0,
            put_time=12.0,
        )
        # Bulk storage ships from BULK_OUT and receives at BULK_IN: two buffers, its stock is the sum of the two.
        bulk_out = Buffer(
            env=env,
            name="Bulk Storage",
            node=layout.node("BULK_OUT"),
            capacity=150,
            initial={sku: 30 for sku in skus},
            pick_time=29.0,
            put_time=18.0,
        )
        bulk_in = Buffer(
            env=env, name="Bulk Storage In", node=layout.node("BULK_IN"), capacity=150, pick_time=29.0, put_time=18.0
        )
        bulk_storage = [bulk_out, bulk_in]
        dispatch = Buffer(
            env=env, name="Dispatch", node=layout.node("DSP_IN"), capacity=500, pick_time=17.0, put_time=12.0
        )

        # --- Fleet (5 AGVs) ---
        speed_profile = TrapezoidalProfile(
            max_speed=2.0,
            acceleration=0.8,
            deceleration=1.0,
            battery_degradation_fn=lambda level: 1.0 if level >= 0.3 else 0.7 + level,
            load_speed_factor_fn=lambda weight: max(0.5, 1.0 - weight / 300),
        )
        agv_type = AGVType(
            name="heavy-duty",
            speed_profile=speed_profile,
            battery_capacity=100.0,
            depletion_fn=lambda distance, load_weight, speed: distance * 0.02 * (1.0 + load_weight / 200),
            load_time=12.0,
            unload_time=10.0,
        )
        starting_nodes = [layout.node(n) for n in ("PARK", "BULK_OUT", "B1", "R1", "B3")]
        agvs = [
            AGV(env=env, agv_type=agv_type, agv_id=f"AGV-{i + 1}", initial_node=node)
            for i, node in enumerate(starting_nodes)
        ]

        # --- Parking & Charging ---
        parking_area = ParkingArea(env=env, name="Parking", node=layout.node("PARK"), capacity=3)
        charging_station = ChargingStation(env=env, name="Charger", node=layout.node("CHRG"), n_slots=2)

        # --- Fleet and coordinator: vehicles take requests in turn, charge at 20 %, and park when idle ---
        fleet = Fleet(
            env=env,
            graph=layout.graph(),
            vehicles=agvs,
            charging_stations=[charging_station],
            parking_areas=[parking_area],
        )
        coordinator = Coordinator(
            env=env,
            fleets=[fleet],
            controller=Controller(
                charging=ThresholdThenFull(threshold=0.2), dispatch=RoundRobin(), rest=NearestParking()
            ),
        )

        # --- Metrics ---
        kpis = FleetKPIs(fleet).attach(env)
        ts_collector = FleetTimeSeries(fleet).attach(env)

        # Record initial stock
        stock = {"Receiving": [receiving], "Bulk Storage": bulk_storage, "Dispatch": [dispatch]}
        initial_inv = {
            name: {sku: sum(len(b.pallets(sku)) for b in buffers) for sku in skus} for name, buffers in stock.items()
        }

        # Start the outbound order stream and the replenishment process
        outbound_orders: list[Order] = []
        replenishment_orders: list[Order] = []
        env.process(
            outbound_order_stream(
                env,
                coordinator,
                bulk_storage,
                dispatch,
                skus,
                outbound_orders,
                150.0,  # an order weighs at most 150 kg
                1.5,  # and takes at most 1.5 m3
            )
        )
        reorder_points = {sku: 10 for sku in skus}
        reorder_quantities = {pallet_a: 1, pallet_b: 1, pallet_c: 5, pallet_d: 1, pallet_e: 10}
        env.process(
            replenishment(
                env, coordinator, receiving, bulk_storage, reorder_points, reorder_quantities, replenishment_orders
            )
        )

        # Run simulation (8-hour shift = 28800 seconds)
        env.run(until=28800.0)

        # --- Classify orders ---
        completed_outbound = [o for o in outbound_orders if o.concluded_at is not None]
        failed_out = sum(1 for o in outbound_orders if o.short)
        completed_repl = sum(1 for o in replenishment_orders if o.concluded_at is not None)
        failed_repl = sum(1 for o in replenishment_orders if o.short)
        total_completed = len(completed_outbound) + completed_repl
        total_failed = failed_out + failed_repl
        late = sum(1 for o in completed_outbound if o.due_date is not None and (o.concluded_at or 0.0) > o.due_date)

        avg_fulfillment = 0.0
        if completed_outbound:
            spans = [(o.concluded_at or 0.0) - o.created_at for o in completed_outbound]
            avg_fulfillment = math.fsum(spans) / len(spans)

        # --- Text output ---
        print("Multi-Buffer Distribution Hub — Advanced Example")
        print(f"Layout: {len(graph.nodes)} nodes, {len(arcs)} arcs")
        print(f"Fleet: {len(agvs)} AGVs")
        print(f"Simulation time: {env.now:.0f}s ({env.now / 60:.0f} min)")
        print()

        print("Shift summary:")
        n_out = len(outbound_orders)
        n_repl = len(replenishment_orders)
        print(f"  Total orders: {n_out + n_repl} ({n_out} outbound, {n_repl} replenishment)")
        print(f"  Completed: {total_completed}, Failed: {total_failed} (short of stock)")
        print(f"  Outbound:      {len(completed_outbound)} completed, {failed_out} failed")
        print(f"  Replenishment: {completed_repl} completed, {failed_repl} failed")
        print(f"  Avg outbound fulfillment time: {avg_fulfillment:.1f}s ({avg_fulfillment / 60:.1f} min)")
        print(f"  Late outbound orders: {late}")
        print()

        print("Buffer stock (start -> end):")
        for name, buffers in stock.items():
            print(f"  {name}:")
            for sku in skus:
                start = initial_inv[name][sku]
                end = sum(len(b.pallets(sku)) for b in buffers)
                print(f"    {sku.id:<20} {start:>5} -> {end:>5}")
        print()

        print("Fleet report:")
        for agv in agvs:
            charging_pct = agv.state_percentage(AGVState.CHARGING_WAIT) + agv.state_percentage(
                AGVState.CHARGING
            )  # at a station: waiting for a place, then charging
            level = agv.battery_level_now() or 0.0
            print(
                f"  {agv.id}: utilization={agv.utilization():.1%},"
                f" charging={charging_pct:.1%},"
                f" battery={level / agv_type.battery_capacity:.0%},"
                f" state={agv.state.name}"
            )
        utilization = math.fsum(agv.utilization() for agv in agvs) / len(agvs)
        print(f"  Fleet utilization: {utilization:.1%}")
        print()

        values = kpis.scalars()

        def kpi(name: str) -> float | None:
            return values.get(f"{fleet.id}/{name}")

        print("Fleet KPIs:")
        print(f"  Missions:         {fmt_kpi(kpi('missions'))}")
        print(f"  Mission time:     {fmt_kpi(kpi('mission_time'))}s")
        print(f"  Request wait:     {fmt_kpi(kpi('request_wait'))}s")
        print(f"  Travel (empty):   {fmt_kpi(kpi('empty_leg_time'))}s")
        print(f"  Travel (loaded):  {fmt_kpi(kpi('loaded_leg_time'))}s")
        print(f"  Distance:         {fmt_kpi(kpi('mission_distance'))} m")
        print(f"  Energy consumed:  {fmt_kpi(kpi('energy_consumed'))}")
        print(f"  Charges:          {fmt_kpi(kpi('charges'))}")

        # --- Plots ---
        if plot:
            ts_collector.plot_fleet_utilization()
            ts_collector.plot_throughput()
            ts_collector.plot_open_requests()
            ts_collector.plot_buffer_fill()


if __name__ == "__main__":
    main()
```
