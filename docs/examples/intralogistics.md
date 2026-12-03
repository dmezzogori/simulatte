# Intralogistics examples

For generated lattices, lanes, ports and handles, see the [layout guide](../guides/layout.md).

Four runnable scripts in [`examples/`](https://github.com/dmezzogori/simulatte/tree/main/examples) form a progressive learning path --- from a minimal setup to a full-shift distribution hub, then traffic control. The first three run under the default `FreeFlowController`, in which vehicles never wait for one another; the fourth uses `ReservationController`. In all four a `Coordinator` with a `Controller` of slots decides which vehicle takes which transport request and where idle vehicles rest; see [Decision slots](../guides/decisions.md).

See also: [Intralogistics API](../api/intralogistics.md)

| Example | Layout | AGVs | SKUs | Key features |
|---------|--------|------|------|--------------|
| [Simple](#simple) | 5 nodes (preset) | 2 | 1 | `build_simple_system`, transport requests, text output |
| [Intermediate](#intermediate) | 10 nodes (manual) | 3 | 3 | Custom graph, dispatch and rest slots, parking, staggered orders, plots |
| [Advanced](#advanced) | 16 nodes (manual) | 5 | 5 | 4 buffers, battery lifecycle, charging slot, replenishment process, `FleetKPIs`, plots |
| [Traffic](#traffic) | 13 nodes (manual) | 3 | 1 | `ReservationController`, `FastestRouter`, a passing place, `TrafficKPIs` |

---

## Simple

**File:** [`examples/intralogistics_simple.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/intralogistics_simple.py)

The minimal starting point. Uses `build_simple_system()`, on the environment's layout, to create a 5-node linear graph with a source buffer `WH-A`, a sink buffer `WH-B`, two AGVs and a coordinator whose controller dispatches, parks and charges. Opens four transport requests of one pallet each and prints results.

```mermaid
graph LR
    WH_A --- N1 --- N2 --- N3 --- WH_B
```

The two buffers sit at the ends (`WH_A_OUT` and `WH_B_IN` in the builder's node names), a parking area at `N1` and a charging station at `N2`.

**What it demonstrates:**

- Using `build_simple_system()` for quick setup
- Opening transport requests with `system.transfer()`, which calls `coordinator.request(pallet, destination)`, and reading the mission each request was closed with (`request.mission`)
- Reading results: mission state and times (`confirmed_at`, `picked_up_at`, `dropped_off_at`), buffer stock (a source refills each position, a sink removes each pallet), fleet utilization and battery levels

**Output:**

```
Simple intralogistics example
Layout nodes: 5
AGVs: 2
Simulation time: 120.0
Completed transfers: 4/4

WH-A pallets of A: 50 (a source refills each position)
WH-B pallets received: 4 (a sink removes each pallet)

transfer pallet    state      confirm   pick   drop agv
       1 pallet-0  concluded     0.0    6.5   21.0 vehicle-0
       2 pallet-2  concluded     0.0    6.5   21.0 vehicle-1
       3 pallet-4  concluded    21.0   38.1   59.8 vehicle-0
       4 pallet-6  concluded    21.0   38.1   59.8 vehicle-1

Fleet utilization: 62.9%
vehicle-0: state=CHARGING, battery=25.0%, node=N2
vehicle-1: state=CHARGING, battery=25.0%, node=N2
```

The vehicles start parked at `N1` with a full battery. The default charging slot, `ThresholdThenFull(threshold=0.6)`, sends each of them to the charging station after its second mission, when its level is at or below 60 %; the run ends at 120 s while both are charging. The transfers are four requests of one pallet each, since a vehicle carries one pallet.

**Run it:**

```bash
uv run python examples/intralogistics_simple.py
```

### Run it in the browser

```python { .run }
from __future__ import annotations

import math

from simulatte.environment import Environment
from simulatte.intralogistics import SKU, MissionState
from simulatte.intralogistics.builders import build_simple_system


def fmt_time(value: float | None) -> str:
    return "-" if value is None else f"{value:6.1f}"


def main() -> None:
    with Environment() as env:
        # The builder declares its five-node line on the environment's layout and builds everything on handles: a
        # source buffer WH-A, a sink buffer WH-B, a fleet of two vehicles and the coordinator that dispatches them.
        system = build_simple_system(env)

        sku = SKU("A", weight=1.0, volume=0.1)

        # Four transfers of one pallet each from WH-A to WH-B: transport requests the coordinator's dispatch slot
        # assigns to the vehicles.
        requests = [system.transfer(sku) for _ in range(4)]

        env.run(until=120.0)

        missions = [request.mission for request in requests]
        completed = sum(mission is not None and mission.state is MissionState.CONCLUDED for mission in missions)

        print("Simple intralogistics example")
        print(f"Layout nodes: {len(system.fleet.graph.nodes)}")
        print(f"AGVs: {len(system.agvs)}")
        print(f"Simulation time: {env.now:.1f}")
        print(f"Completed transfers: {completed}/{len(requests)}")
        print()
        print(f"WH-A pallets of {sku.id}: {len(system.source.pallets(sku))} (a source refills each position)")
        print(f"WH-B pallets received: {completed} (a sink removes each pallet)")
        print()
        print("transfer pallet    state      confirm   pick   drop agv")
        for idx, (request, mission) in enumerate(zip(requests, missions, strict=True), start=1):
            state = "open" if mission is None else mission.state.value
            print(
                f"{idx:>8} {request.pallet.id:<9} {state:<10}"
                f" {fmt_time(None if mission is None else mission.confirmed_at)}"
                f" {fmt_time(None if mission is None else mission.picked_up_at)}"
                f" {fmt_time(None if mission is None else mission.dropped_off_at)}"
                f" {'-' if mission is None else mission.agv.id}"
            )

        print()
        utilization = math.fsum(agv.utilization() for agv in system.agvs) / len(system.agvs)
        print(f"Fleet utilization: {utilization:.1%}")
        for agv in system.agvs:
            level = agv.battery_level_now()
            battery = "-" if level is None or agv.battery is None else f"{level / agv.battery.capacity:.1%}"
            print(f"{agv.id}: state={agv.state.name}, battery={battery}, node={agv.current_node.id}")


if __name__ == "__main__":
    main()
```

---

The examples that plot require `pip install "simulatte[plot]"`; call `main(plot=False)` for a headless run.

## Intermediate

**File:** [`examples/intralogistics_intermediate.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/intralogistics_intermediate.py)

A manufacturing plant with a Raw Materials buffer and a Finished Goods buffer connected by a corridor with production floor branches. Builds everything manually --- no builder functions.

```mermaid
graph LR
    RM_IN --- RM_OUT --- C1 --- C2 --- C3 --- FG_IN --- FG_OUT
    C1 --- P[P<br>Parking]
    C1 --- PROD_A
    C3 --- PROD_B
    PROD_A -->|one-way| PROD_B
```

All corridor arcs are bidirectional. `PROD_A → PROD_B` is one-way, providing a forward bypass when the main corridor is busy.

**What it demonstrates:**

- **Custom graph construction** --- manual `Node`, `Arc`, and `LayoutGraph`, declared as the network of `env.layout` with `Explicit`, instead of a builder
- **Multiple SKUs** --- Steel Sheets (80 kg), Plastic Pellets (15 kg), Electronics (2 kg), 20 pallets of each in the Raw Materials buffer; an order of `n` pallets is `n` transport requests
- **Dispatch slot** --- `NearestIdle` gives each open request to the closest idle AGV
- **Parking and rest** --- `ParkingArea` at node P with the `NearestParking` rest slot sending idle AGVs back to parking
- **Staggered order batches** --- three batches at t=0, t=30 min, and t=60 min to show queuing dynamics
- **Time-series plots** --- `FleetTimeSeries` with `plot_fleet_utilization()` and `plot_open_requests()`

**Key configuration:**

```python
# 3 AGVs with trapezoidal speed profile
speed_profile = TrapezoidalProfile(max_speed=1.5, acceleration=0.8, deceleration=1.0)
agv_type = AGVType(
    name="standard",
    speed_profile=speed_profile,
    battery_capacity=200.0,
    ...
)

# 8 orders across 3 batches, all Raw Materials -> Finished Goods; one request per pallet
batches = [
    (0,    [(steel, 1), (plastic, 2), (electronics, 3)]),
    (1800, [(steel, 1), (plastic, 3), (plastic, 2)]),
    (1800, [(electronics, 3), (steel, 1)]),
]
```

**Sample output:**

```
Manufacturing Plant Floor — Intermediate Example
Layout: 10 nodes, 10 arcs
Fleet: 3 AGVs
Simulation time: 7200s (120 min)
Orders: 8 submitted, 8 completed, 0 open
Avg fulfillment time: 217.1s
```

**Run it:**

```bash
uv run --extra plot python examples/intralogistics_intermediate.py
```

### Run it in the browser

Click ▶ Run --- the time-series plots render below the text output.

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

---

## Advanced

**File:** [`examples/intralogistics_advanced.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/intralogistics_advanced.py)

A distribution hub with three stores --- Receiving (inbound), Bulk Storage (central), and Dispatch (outbound) --- running a full 8-hour shift. Bulk Storage ships from one bay and receives at another, so it is two buffers, and its stock is the sum of the two. Goods flow inbound through a replenishment process of the example and outbound via continuous customer orders, each a set of transport requests.

```mermaid
graph LR
    RCV_IN --- RCV_OUT --- R1 --- R2 --- BULK_IN
    R2 --- CHRG[CHRG<br>Charger] --- PARK[PARK<br>Parking]
    R2 --- B2
    BULK_OUT --- B1 --- B2 --- B3 --- DSP_IN --- DSP_OUT
    B2 -->|one-way| B4 --> B5 --> B6 -->|one-way| B3
```

Main corridors are bidirectional. The `B2 → B4 → B5 → B6 → B3` alternate route is one-way, giving the router a forward bypass option.

**What it demonstrates:**

- **Three stores on four buffers** --- Receiving, Bulk Storage (a shipping buffer and a receiving buffer) and Dispatch, each on the bay missions use
- **Battery lifecycle** --- `TrapezoidalProfile` with `battery_degradation_fn` (speed drops below 30% charge) and `load_speed_factor_fn` (heavier loads = slower)
- **Charging slot** --- `ChargingStation` at CHRG with 2 slots and the `ThresholdThenFull(threshold=0.2)` slot: a vehicle goes to charge when its level falls to 20 %, to full
- **Replenishment as a process** --- every minute the example's own process compares the pallets in Bulk Storage and on their way there with a reorder point per SKU and opens transport requests from Receiving; the dispatch slot treats them like any other request
- **Round-robin dispatch** --- `RoundRobin` cycles through idle AGVs for balanced fleet utilization
- **Window-aware KPIs** --- `FleetKPIs` reports missions, mission time, request wait, the two legs, distance, energy and charges
- **4 time-series plots** --- fleet utilization, throughput, open requests, and buffer fill over time

**Key configuration:**

```python
# 5 AGVs with battery degradation and load-dependent speed
speed_profile = TrapezoidalProfile(
    max_speed=2.0, acceleration=0.8, deceleration=1.0,
    battery_degradation_fn=lambda level: 1.0 if level >= 0.3 else 0.7 + level,
    load_speed_factor_fn=lambda weight: max(0.5, 1.0 - weight / 300),
)

# A coordinator whose controller dispatches in turns, charges at 20 % and parks idle vehicles
controller = Controller(charging=ThresholdThenFull(threshold=0.2), dispatch=RoundRobin(), rest=NearestParking())

# Continuous outbound orders at random intervals (5-10 min): one request per pallet
def outbound_order_stream(env, coordinator, ...):
    interval = env.bind(Uniform(300, 600), kind="scalar", stream="outbound-orders/interval", owner="outbound-orders")
    while True:
        yield env.timeout(interval())
        ...
        coordinator.request(pallet, dispatch)
```

**Sample output:**

```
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
```

The script goes on to print the stock of each store at the start and at the end of the shift, a report per vehicle, and the fleet KPIs: 98 missions, a mean mission time of 196.5 s, a mean request wait of 2.2 s, 6 charges and 639.5 units of energy consumed. "Failed" counts the orders that the stock could not supply when they were placed; none was short.

**Run it:**

```bash
uv run --extra plot python examples/intralogistics_advanced.py
```

### Run it in the browser

Click ▶ Run --- the time-series plots render below the text output. The full 8-hour shift still completes in a few seconds (showing at least one charging event and the late-shift replenishment).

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

---

## Traffic

**File:** [`examples/intralogistics_traffic.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/intralogistics_traffic.py)

Two stores at the ends of a single-lane corridor, each a source buffer and a sink buffer on its bay, exchange crates in both directions, under a `ReservationController`: vehicles hold the nodes, lane segments and corridors they move on, wait when another vehicle holds what they need, and never meet head-on on a lane.

```mermaid
graph LR
    J1 --> W_N --> W --> W_S --> J1
    J1 --- M1 --- C --- D --- M2 --- J2
    C ---|1 m/s| S[S<br>Parking] ---|1 m/s| D
    J2 --> E_S --> E --> E_N --> J2
```

Each bay (`W`, `E`) is on a one-way loop, so vehicles never meet head-on at a bay. The corridor `J1 - M1 - C` and the corridor `D - M2 - J2` are one lane each: vehicles in a corridor all travel in the same direction, and a vehicle going the other way waits at the port. Between `C` and `D` the main lane and the siding through `S` form the passing place. `S` is also the parking area, with three slots, where the AGVs start and return when idle. The siding has a speed limit of 1 m/s, so `FastestRouter` prefers the main lane. The vehicle type overrides the default battery degradation (speed proportional to the battery level) with full speed at any level; without the override speed falls as the batteries drain and the same script takes about twice as long.

**What it demonstrates:**

- **Traffic control** --- `ReservationController`, with the vehicle `length` and `min_gap` it requires
- **Layout design for two-way traffic** --- one-way loops at the bays, a siding as the passing place, parking off the main lane
- **Routing by time** --- `FastestRouter` ranks routes, AGVs and parking by travel time
- **Traffic KPIs** --- `TrafficKPIs` reports blocked time, waits, deadlocks, stuck waits, reroutes and make-way moves
- **A run that ends** --- with a finite order stream, `env.run()` returns once the last order is delivered and every AGV is parked

**Output:**

```
Two-way corridor with a passing place
Layout: 13 nodes; fleet: 3 AGVs
Completed orders: 12/12 at t = 907.1 s

Traffic:
  Blocked time:   260.9 s over 20 waits
  Deadlocks:      4 resolved, 0 unresolved
  Stuck waits:    0
  Reroutes:       0
  Make-way moves: 0

AGV-1: state=IDLE, node=S
AGV-2: state=IDLE, node=S
AGV-3: state=IDLE, node=S
```

The four deadlocks (at 131.2, 317.4, 444.0 and 570.6 s) are head-on meetings on the main lane: an eastbound AGV at `C` needs `D` and the corridor beyond it, and a westbound AGV at `D` needs `C` and the corridor beyond that. Each is resolved by the victim, AGV-2 each time, stepping aside from `C` or `D` into the siding (`S`), after which the other passes and the AGV in the siding continues. The waits are mostly AGVs queuing for a corridor that oncoming traffic holds and for the bay of each store. The transport requests are served by the `NearestIdle` slot, and idle vehicles go back to the siding through the `NearestParking` rest slot.

**Run it:**

```bash
uv run python examples/intralogistics_traffic.py
```

### Run it in the browser

```python { .run }
"""Traffic control on a two-way corridor with a passing place.

Two warehouses at the ends of a single-lane corridor exchange crates in both directions; each is a source buffer and a
sink buffer on its bay. Each bay sits on a one-way loop, so a vehicle never meets another head-on at a bay. In the
middle of the corridor a siding (``C - S - D``) is the passing place, and its node ``S`` is the parking area::

                        S (parking, 3 slots)
                       / \\
    W loop -- J1 -- M1 -- C ----- D -- M2 -- J2 -- E loop

A ``ReservationController`` grants every move as a claim on nodes, lane segments and corridors, so two vehicles never
share a lane in opposite directions. ``FastestRouter`` ranks routes by travel time: the main lane ``C - D`` is faster
than the siding, whose speed limit is 1 m/s. ``TrafficKPIs`` counts the waits and deadlocks of the fleet.
"""

from __future__ import annotations

from simpy.events import ProcessGenerator

from simulatte.environment import Environment
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Buffer,
    Controller,
    Coordinator,
    FastestRouter,
    Fleet,
    LayoutGraph,
    MissionState,
    NearestIdle,
    NearestParking,
    Node,
    ParkingArea,
    ReservationController,
    SKU,
    TrafficKPIs,
    TransportRequest,
    TrapezoidalProfile,
)
from simulatte.layout import Explicit


def order_stream(
    env: Environment,
    coordinator: Coordinator,
    west: tuple[Buffer, Buffer],
    east: tuple[Buffer, Buffer],
    sku: SKU,
    requests: list[TransportRequest],
) -> ProcessGenerator:
    """Twelve transfers of one crate, one every 30 s, alternating west to east and east to west; each warehouse is a
    (source, sink) pair of buffers."""
    for i in range(12):
        (origin, _), (_, destination) = (west, east) if i % 2 == 0 else (east, west)
        pallet = origin.available(sku)
        assert pallet is not None
        requests.append(coordinator.request(pallet, destination))
        yield env.timeout(30.0)


def main() -> None:
    with Environment() as env:
        # --- Layout: one-way loops at the warehouses, a two-way corridor with a siding in the middle ---
        w_north, west_bay, w_south, j1 = Node("W_N", 0, 5), Node("W", -5, 0), Node("W_S", 0, -5), Node("J1", 5, 0)
        m1, c, s, d, m2 = Node("M1", 20, 0), Node("C", 35, 0), Node("S", 45, 6), Node("D", 55, 0), Node("M2", 70, 0)
        j2, e_north, east_bay, e_south = Node("J2", 85, 0), Node("E_N", 90, 5), Node("E", 95, 0), Node("E_S", 90, -5)
        nodes = [w_north, west_bay, w_south, j1, m1, c, s, d, m2, j2, e_north, east_bay, e_south]
        arcs = [
            # one-way loops around the bays
            Arc(j1, w_north, bidirectional=False),
            Arc(w_north, west_bay, bidirectional=False),
            Arc(west_bay, w_south, bidirectional=False),
            Arc(w_south, j1, bidirectional=False),
            Arc(j2, e_south, bidirectional=False),
            Arc(e_south, east_bay, bidirectional=False),
            Arc(east_bay, e_north, bidirectional=False),
            Arc(e_north, j2, bidirectional=False),
            # the two-way corridor
            Arc(j1, m1),
            Arc(m1, c),
            Arc(c, d),
            Arc(d, m2),
            Arc(m2, j2),
            # the siding: the passing place, slower than the main lane
            Arc(c, s, speed_limit=1.0),
            Arc(s, d, speed_limit=1.0),
        ]
        graph = LayoutGraph(nodes, arcs)

        # The graph is the network of the environment's layout; everything below refers to it through handles.
        layout = env.layout
        layout.set_network(Explicit(graph))

        # --- Warehouses: a source and a sink buffer on each bay ---
        crate = SKU("crate", weight=20.0, volume=0.5)
        west = (
            Buffer(env=env, name="West", node=layout.node("W"), capacity=50, source=[crate], pick_time=20.0),
            Buffer(env=env, name="West-In", node=layout.node("W"), capacity=50, sink=True, put_time=15.0),
        )
        east = (
            Buffer(env=env, name="East", node=layout.node("E"), capacity=50, source=[crate], pick_time=20.0),
            Buffer(env=env, name="East-In", node=layout.node("E"), capacity=50, sink=True, put_time=15.0),
        )

        # --- Fleet: a vehicle length is required by the reservation controller ---
        tugger = AGVType(
            name="tugger",
            speed_profile=TrapezoidalProfile(
                max_speed=1.5,
                acceleration=0.5,
                deceleration=0.5,
                battery_degradation_fn=lambda level: 1.0,  # full speed at any battery level
            ),
            battery_capacity=1000.0,
            length=1.2,
            min_gap=0.3,
            load_time=5.0,
            unload_time=5.0,
        )
        agvs = [AGV(env=env, agv_type=tugger, agv_id=f"AGV-{i + 1}", initial_node=layout.node("S")) for i in range(3)]
        parking = ParkingArea(env=env, name="Siding", node=layout.node("S"), capacity=3)

        # --- Traffic control, routing and the coordinator ---
        traffic = ReservationController(env=env, graph=layout.graph())
        fleet = Fleet(
            env=env,
            graph=layout.graph(),
            vehicles=agvs,
            parking_areas=[parking],
            traffic_controller=traffic,
            router=FastestRouter(),
            name="tuggers",
        )
        coordinator = Coordinator(
            env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle(), rest=NearestParking())
        )
        kpis = TrafficKPIs(fleet).attach(env)

        requests: list[TransportRequest] = []
        env.process(order_stream(env, coordinator, west, east, crate, requests))
        env.run()  # ends when the last crate is delivered and every vehicle is parked

        # --- Output ---
        completed = sum(r.mission is not None and r.mission.state is MissionState.CONCLUDED for r in requests)
        values = kpis.scalars()

        def kpi(name: str) -> float:
            return values.get(f"tuggers/{name}", 0.0)

        print("Two-way corridor with a passing place")
        print(f"Layout: {len(graph.nodes)} nodes; fleet: {len(agvs)} AGVs")
        print(f"Completed orders: {completed}/{len(requests)} at t = {env.now:.1f} s")
        print()
        print("Traffic:")
        print(f"  Blocked time:   {kpi('blocked_time'):.1f} s over {kpi('waits'):.0f} waits")
        resolved, unresolved = kpi("deadlocks_resolved"), kpi("deadlocks_unresolved")
        print(f"  Deadlocks:      {resolved:.0f} resolved, {unresolved:.0f} unresolved")
        print(f"  Stuck waits:    {kpi('stuck_waits'):.0f}")
        print(f"  Reroutes:       {kpi('reroutes'):.0f}")
        print(f"  Make-way moves: {kpi('make_way_moves'):.0f}")
        print()
        for agv in agvs:
            print(f"{agv.id}: state={agv.state.name}, node={agv.current_node.id}")


if __name__ == "__main__":
    main()
```

---

## Feature progression

| Concept | Simple | Intermediate | Advanced | Traffic |
|---------|--------|--------------|---------|---------|
| Graph construction | `build_simple_system()` | Manual `Node`/`Arc`/`LayoutGraph` | Manual, 16 nodes | Manual, 13 nodes, one-way loops and a siding |
| Buffers | 2 (a source and a sink) | 2 | 4 | 4 (a source and a sink per store) |
| SKUs | 1 | 3 (varied weight/volume) | 5 | 1 |
| Fleet size | 2 | 3 | 5 | 3 |
| Dispatch slot | `NearestIdle` (default of the builder) | `NearestIdle` | `RoundRobin` | `NearestIdle` |
| Rest slot | `StayInPlace` (default of the builder) | `NearestParking` | `NearestParking` | `NearestParking`, in the siding |
| Charging slot | `ThresholdThenFull(0.6)` (default of the builder) | None | `ThresholdThenFull(0.2)` | None |
| Battery | 100 units, a charging station | Not a concern | Realistic drain + `ChargingStation` | Not a concern |
| Speed profile | Default | Basic `TrapezoidalProfile` | With battery/load degradation | `TrapezoidalProfile` without battery degradation |
| Replenishment | None | None | A process of the example that opens requests | None |
| KPIs | None | None | `FleetKPIs` | `TrafficKPIs` |
| Time-series | None | 2 plots | 4 plots | None |
| Order flow | All at once | Staggered batches | Continuous random arrivals | Every 30 s, alternating directions |
| Due dates | None | None | Random due dates | None |
| Simulation duration | 2 min | 2 hours | 8 hours (full shift) | Until the last order is delivered (~15 min) |
| Traffic control | Free flow | Free flow | Free flow | `ReservationController` + `FastestRouter` |
