# Intralogistics examples

For generated lattices, lanes, ports and handles, see the [layout guide](../intralogistics/explanation/layouts.md).

Ten runnable scripts in [`examples/`](https://github.com/dmezzogori/simulatte/tree/main/examples) form a progressive learning path --- from a minimal setup to a full-shift distribution hub, then traffic control, then a model with the warehouse holders, then a mini warehouse of the plant model that records its run for Studio, then the plant warehouse model in full, then the same plant with its built-in demand and its named policies, then with a policy of your own, then a realistic plant of 1,080 rack slots whose docks and vehicles the sizer counts from target utilisations with headroom. The first three run under the default `FreeFlowController`, in which vehicles never wait for one another; the others use `ReservationController`. In the first five a `Coordinator` with a `Controller` of slots decides which vehicle takes which transport request and where idle vehicles rest; see [Decision slots](../intralogistics/explanation/decision-round.md). The plant examples open no transport request: their coordinator asks the plant's own slots. Only the realistic plant has an active battery and charges; the other plant examples are SR-01, whose battery is inactive, so no vehicle charges in them although the map shows the charging stations.

See also: [Intralogistics API](../api/intralogistics.md)

| Example | Layout | AGVs | SKUs | Key features |
|---------|--------|------|------|--------------|
| [Simple](#simple) | 5 nodes (preset) | 2 | 1 | `build_simple_system`, transport requests, text output |
| [Intermediate](#intermediate) | 10 nodes (manual) | 3 | 3 | Custom graph, dispatch and rest slots, parking, staggered orders, plots |
| [Advanced](#advanced) | 16 nodes (manual) | 5 | 5 | 4 buffers, battery lifecycle, charging slot, replenishment process, `FleetKPIs`, plots |
| [Traffic](#traffic) | 13 nodes (manual) | 3 | 1 | `ReservationController`, `FastestRouter`, a passing place, `TrafficKPIs` |
| [Components](#components) | 54 nodes (manual) | 6 | 1 | `Stand`, `Rack` with levels, `StagingArea` rows as lanes, `Dock` and `Truck`, three fleets, `WaitOnly` |
| [Plant mini](#plant-mini) | 124 nodes (generated) | 3 | 2 | `sr01_config()`, `FixedComposer`, `plant_controller` with registry names, `TraceRecorder`, `simulatte view` |
| [Plant warehouse](#plant-warehouse) | 124 nodes (generated) | 3 | 2 | `PlantConfig`, `size`, a policy for every plant slot, `DemandTrace`, `attach_kpis()`, `WaitOnly` |
| [Plant reference](#plant-reference) | 124 nodes (generated) | 3 | 12 | `prepare_demand`, `builtin_demand()`, `DemandReport`, `plant_controller` with registry names |
| [Plant user policy](#plant-user-policy) | 124 nodes (generated) | 3 | 12 | a retrieval policy of your own among named ones, a demand trace written and replayed |
| [Plant realistic](#plant-realistic) | 719 nodes (generated) | 22 | 40 | `Profiles.automatic()`, `size` from target utilisations with headroom, a rack of nine aisles, `k` above `k_reference`, an active battery with `EnergyAware`, `StandardTrafficPolicy` |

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

The commands under "Run it" on this page are written for a checkout of the repository, from its root: `examples/<name>.py` is a path in the checkout, and `uv run --extra plot` and `uv run --all-extras` select the checkout's own extras. With the package installed in your own project ([Installation](../introduction/installation.md)), download the script from `examples/` into the project and run `uv run python <name>.py`, after `uv add "simulatte[plot]"` for the scripts that plot; the viewer needs `uv add "simulatte[studio]"`, and then `uv run simulatte view <file>.simtrace` is the command (in a checkout, `uv sync --all-extras` installs the extras once, and the viewer also needs Studio's frontend built, as [Studio: development and verification](../development/studio.md#build-the-workspace) describes: without it, `simulatte view` stops with "Studio assets missing or stale").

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

Two bays at the ends of a single-lane corridor exchange crates in both directions; each bay holds a source buffer and a
sink buffer. Each bay sits on a one-way loop, so a vehicle never meets another head-on at a bay. In the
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
    """Twelve transfers of one crate, one every 30 s, alternating west to east and east to west; each end is a
    (source, sink) pair of buffers."""
    for i in range(12):
        (origin, _), (_, destination) = (west, east) if i % 2 == 0 else (east, west)
        pallet = origin.available(sku)
        assert pallet is not None
        requests.append(coordinator.request(pallet, destination))
        yield env.timeout(30.0)


def main() -> None:
    with Environment() as env:
        # --- Layout: one-way loops at the bays, a two-way corridor with a siding in the middle ---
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

        # --- Buffers: a source and a sink buffer on each bay ---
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

## Components

**File:** [`examples/intralogistics_components.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/intralogistics_components.py)

A line puts a pallet on a `Stand` every 30 s while it is free. Fleet A takes it into a `Rack` of two spans by two places, on both sides and at three levels, fleet B takes it from the rack into a row of a 3 by 4 `StagingArea`, entering from the start side, and fleet C takes it from the end side of the area into the `Truck` at a `Dock`. A truck of six positions arrives every 600 s, later when the dock still holds the previous one, and departs when it is full. Every road is one-way, so no two vehicles meet head-on; the rows of the staging area are the only two-way pieces, and each is a lane, a zone of capacity 1 with hold-back over the row's positions and its two access nodes. The traffic controller is `ReservationController` with `WaitOnly`, which breaks no deadlock, so the model avoids them: each fleet's dispatch slot never sends a vehicle into a row that another vehicle holds.

**What it demonstrates:**

- **The holders of the warehouse** --- a stand, a rack with a lift and a descent at each level above the floor, rows of a staging area entered by their two ends, and a truck loaded from the dock's node that departs when it is full
- **Lanes** --- one zone for each row, the junction of each row as a service node, routes composed with the row's path, a vehicle that leaves a row by the end it entered
- **A dispatch slot of your own** --- one slot for each fleet, written from the view's queries, `StagingArea.reachable` and `view.route_cost`
- **Lay-bys** --- each parking area, charging station and the dock stands beside its road, so a vehicle resting, charging or loading blocks nobody
- **Three fleets under one coordinator** --- the forklifts of A and B lift, the loaders of C serve the floor only

**Output:**

```
A stand, a rack, a staging area and a dock
Layout: 54 nodes; fleets: A, B, C of 2 vehicles each; horizon 3600 s
Pallets created: 61
Pallets stored:  60
Pallets staged:  36
Pallets loaded:  30
Trucks departed: 5
Failures:        none

Rack:    24 of 24 slots occupied
Staging: 6 of 12 positions occupied
Dock:    empty
```

The counts agree: 61 pallets were created, 60 were stored and one stands on the stand; of the 60 stored, 36 were staged and 24 are still in the rack, which is full; of the 36 staged, 30 were loaded, five trucks of six, and six are in the staging area. The run fails nothing, and no vehicle waits for a row, by the rule of the dispatch slots.

**Run it:**

```bash
uv run python examples/intralogistics_components.py
```

### Run it in the browser

```python { .run }
r"""A stand, a multi-level rack, a staging area whose rows are lanes, and a dock with trucks, served by three fleets.

A production line puts a pallet on the stand every 30 s while the stand is free. Fleet A takes it into the rack, fleet
B takes it from the rack into a row of the staging area, entering from the start side, and fleet C takes it from the
end side of the area into the truck at the dock. A truck of 6 positions arrives every 600 s (later when the dock still
holds the previous one) and departs when it is full. Every road is one-way, so no two vehicles ever meet head-on; the
rows of the staging area are the only two-way pieces, and each is a lane: a zone of capacity 1 with hold-back over the
row's positions and its two access nodes::

    AT ---------> WT <------------------ ST           ET <--------------- ERT
    ^             |                      ^            |                   ^
    AU            R0  rack aisle,        SJ2 =row 2= EJ2                  |
    ^             R1  southward          SJ1 =row 1= EJ1                  E2 <- PC (parking C)
    AS (stand)    R2                     SJ0 =row 0= EJ0                  ^
    ^  <- PA      R3                     ^            |                   E1 <- CC (charging C)
    AM (parking A)|                      SB           EB -> DI ---------> DO
    ^  <- CA      v                      ^                   \-> DK --/
    AB <--------- WB -> B1 -> B2 -> B3 --+                       (dock)
    (charging A)         CB    PB
                    (charging B, parking B)

Each parking area and charging station stands on a lay-by beside its road (``PA`` is entered from ``AM`` and left to
``AS``), so a vehicle resting or charging there blocks nobody. The traffic controller is ``ReservationController``
with ``WaitOnly``: no deadlock is broken, so the controller of this example avoids them. Its dispatch has one slot per
fleet, each written here from the view's queries and the area's ``reachable``; like the plant's reference policies it
never sends a vehicle into a row that another vehicle holds: a row with a reserved position, a pallet promised to a
mission, or a vehicle on its nodes. Charging (``ThresholdThenFull``) and rest (``NearestParking``) are the stock
slots. The run stops after one hour.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from enum import StrEnum

from simpy.events import ProcessGenerator

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics import (
    AGV,
    AGVType,
    Arc,
    Assign,
    ChargingStation,
    Controller,
    Coordinator,
    Decision,
    Dock,
    Fleet,
    Holder,
    LayoutGraph,
    LiftSpeeds,
    Mission,
    MissionRules,
    NearestParking,
    Node,
    Pallet,
    ParkingArea,
    Position,
    PositionState,
    Rack,
    ReservationController,
    SKU,
    StagingArea,
    Stand,
    ThresholdThenFull,
    TrapezoidalProfile,
    Trigger,
    Truck,
    View,
    Wait,
    WaitOnly,
    create_pallet,
)
from simulatte.layout import Explicit

HORIZON = 3600.0
"""Seconds simulated."""
STAND_EVERY = 30.0
"""The line puts a pallet on the stand at every multiple of this many seconds at which the stand is free."""
TRUCK_EVERY = 600.0
"""A truck arrives at every multiple of this many seconds, or when the previous one departs if that is later."""
TRUCK_CAPACITY = 6
RETRY = 5.0
"""When a fleet has work but every row it could use is held, its slot asks again this many seconds later: a vehicle
leaving a row raises no trigger."""

ROWS, COLUMNS = 3, 4
LISTENS: frozenset[StrEnum] = frozenset(
    {
        Trigger.PALLET_CREATED,
        Trigger.POSITION_FILLED,
        Trigger.POSITION_FREED,
        Trigger.VEHICLE_IDLE,
        Trigger.TRUCK_ARRIVED,
    }
)


# --- The network ----------------------------------------------------------------------------------------------------


def network() -> tuple[LayoutGraph, dict[str, dict[str, object]]]:
    """The graph drawn in the module's docstring and the lane zone of each row of the staging area."""
    nodes: dict[str, Node] = {}
    arcs: list[Arc] = []

    def node(name: str, x: float, y: float) -> None:
        nodes[name] = Node(name, x, y)

    def road(*names: str) -> None:
        """One-way arcs along `names`."""
        for a, b in zip(names, names[1:]):
            arcs.append(Arc(nodes[a], nodes[b], bidirectional=False))

    def two_way(a: str, b: str) -> None:
        arcs.append(Arc(nodes[a], nodes[b], bidirectional=True))

    # The staging area: row r at y = 4 + 2r; its start access node, four positions and end access node 1.5 m apart.
    zones: dict[str, dict[str, object]] = {}
    for row in range(ROWS):
        y = 4.0 + 2.0 * row
        node(f"SJ{row}", 0.0, y)
        node(f"EJ{row}", 10.5, y)
        chain = [f"SA{row}", *(f"P{row}{column}" for column in range(COLUMNS)), f"EA{row}"]
        for index, name in enumerate(chain):
            node(name, 1.5 * (index + 1), y)
        for a, b in zip([f"SJ{row}", *chain], [*chain, f"EJ{row}"]):
            two_way(a, b)
        zones[f"row:{row}"] = {"members": [*chain, *zip(chain, chain[1:])], "capacity": 1, "hold_back": True}
    # West: the start aisle north, the rack's aisle south, fleet A's road north with the stand, fleet B's road east.
    for name, x, y in (
        ("SB", 0.0, 2.0),
        ("ST", 0.0, 10.0),
        ("WT", -4.0, 10.0),
        ("R0", -4.0, 8.0),
        ("R1", -4.0, 6.75),
        ("R2", -4.0, 5.5),
        ("R3", -4.0, 4.25),
        ("WB", -4.0, 2.0),
        ("AB", -8.5, 2.0),
        ("CA", -10.0, 3.0),
        ("AM", -8.5, 4.0),
        ("PA", -10.0, 5.0),
        ("AS", -8.5, 6.0),
        ("AU", -8.5, 8.0),
        ("AT", -8.5, 10.0),
        ("B1", -4.0, 0.0),
        ("CB", -3.0, -1.5),
        ("B2", -2.0, 0.0),
        ("PB", -1.0, -1.5),
        ("B3", 0.0, 0.0),
    ):
        node(name, x, y)
    road("SB", "SJ0", "SJ1", "SJ2", "ST", "WT", "R0", "R1", "R2", "R3", "WB")
    road("WB", "AB", "AM", "AS", "AU", "AT", "WT")
    road("AB", "CA", "AM")  # the lay-by of fleet A's charging station
    road("AM", "PA", "AS")  # the lay-by of fleet A's parking area
    road("WB", "B1", "B2", "B3", "SB")
    road("B1", "CB", "B2")  # the lay-by of fleet B's charging station
    road("B2", "PB", "B3")  # the lay-by of fleet B's parking area
    # East: the end aisle south, the dock on its lay-by, fleet C's road north.
    for name, x, y in (
        ("ET", 10.5, 10.0),
        ("EB", 10.5, 2.0),
        ("DI", 12.0, 2.0),
        ("DK", 13.5, 0.5),
        ("DO", 15.0, 2.0),
        ("CC", 16.5, 3.0),
        ("E1", 15.0, 4.0),
        ("PC", 16.5, 5.0),
        ("E2", 15.0, 6.0),
        ("ERT", 15.0, 10.0),
    ):
        node(name, x, y)
    road("ET", "EJ2", "EJ1", "EJ0", "EB", "DI", "DO", "E1", "E2", "ERT", "ET")
    road("DI", "DK", "DO")  # the lay-by of the dock
    road("DO", "CC", "E1")  # the lay-by of fleet C's charging station
    road("E1", "PC", "E2")  # the lay-by of fleet C's parking area
    return LayoutGraph(nodes.values(), arcs), zones


# --- The controller -------------------------------------------------------------------------------------------------


class FleetDispatch:
    """The dispatch slot of one fleet: its nearest idle vehicle takes the first pallet it can move, as `pick` orders
    them, to the position `place` gives for that vehicle; ``Wait`` while it has work and every row it could use is
    held (`waits`).

    The state it reads comes from the view's queries and the area's ``reachable``. Outside the view, the functions this
    example passes it also read ``dock.truck`` (the view has no query for the truck at a dock) and the staging area's
    structure, which does not change during a run: ``address``, ``positions``, ``rows``, ``lane(row).nodes`` and the
    ``drop_off`` and ``pick_up`` sides."""

    listens = LISTENS

    def __init__(
        self,
        name: str,
        fleet: Fleet,
        pick: Callable[[View], Iterator[Pallet]],
        place: Callable[[View, AGV], Position | None],
        waits: Callable[[View], bool] = lambda view: False,
    ) -> None:
        self.name = name
        self.fleet = fleet
        self.pick = pick
        self.place = place
        self.waits = waits

    def decide(self, view: View) -> Assign | Wait | None:
        vehicles = view.idle_vehicles(self.fleet)
        if not vehicles:
            return None
        for pallet in self.pick(view):
            origin = pallet.holder
            assert isinstance(origin, Position)
            best: tuple[float, str, AGV, Position] | None = None
            for agv in vehicles:
                destination = self.place(view, agv)
                if destination is None:
                    continue
                cost = view.route_cost(agv, view.node(agv), origin)
                weight = float(pallet.sku.weight)
                if not math.isfinite(cost) or not math.isfinite(
                    view.route_cost(agv, origin, destination, load_weight=weight, loaded=True)
                ):
                    continue
                if best is None or (cost, agv.id) < best[:2]:
                    best = (cost, agv.id, agv, destination)
            if best is not None:
                return Assign(pallet, best[3], best[2])
        return Wait(view.now + RETRY) if self.waits(view) else None


class Rows:
    """The rows of the staging area, read through the view: which are held, where to drop off and what to pick up."""

    def __init__(self, area: StagingArea) -> None:
        self.area = area

    def held(self, view: View) -> set[int]:
        """The rows with a reserved position, a pallet promised to a mission, or a vehicle on their nodes."""
        area = self.area
        untouched = set(view.free_positions(area)) | {
            pallet.holder for pallet in view.pallets(holder=area, available=True)
        }
        held = {area.address(position)[0] for position in area.positions if position not in untouched}
        nodes = {node: row for row in range(area.rows) for node in area.lane(row).nodes}
        for fleet in view.fleets():
            for agv in fleet.vehicles:
                row = nodes.get(view.node(agv))
                if row is not None:
                    held.add(row)
        return held

    def drop_off(self, view: View) -> Position | None:
        """The deepest free position, reachable from the drop-off side, of a row nobody holds; the lowest row first.

        This order is a heuristic of the example, which spreads the pallets over the rows; it is not a column sequence
        of the plant."""
        area, held = self.area, self.held(view)
        best: tuple[int, int, Position] | None = None
        for position in view.free_positions(area):
            row, column = area.address(position)
            if row in held or not area.reachable(position, area.drop_off):
                continue
            if best is None or (-column, row) < best[:2]:
                best = (-column, row, position)
        return None if best is None else best[2]

    def pick_up(self, view: View) -> Iterator[Pallet]:
        """The pallets reachable from the pick-up side in the rows nobody holds, oldest first."""
        area, held = self.area, self.held(view)
        for pallet in view.pallets(available=True):
            position = pallet.holder
            if not isinstance(position, Position) or position.holder is not area:
                continue
            if area.address(position)[0] not in held and area.reachable(position, area.pick_up):
                yield pallet

    def blocked(self, view: View, *, pallets: Callable[[], bool]) -> bool:
        """Whether some row is held while the fleet has pallets to move: freed, it may be usable."""
        return bool(self.held(view)) and pallets()


def available(view: View, holder: Holder) -> Iterator[Pallet]:
    """The pallets of `holder` that no mission takes yet, oldest first."""
    for pallet in view.pallets(available=True):
        position = pallet.holder
        if isinstance(position, Position) and position.holder is holder:
            yield pallet


class PerFleet(Controller):
    """The stock charging slot, one dispatch slot per fleet in the order given, the stock rest slot."""

    def __init__(self, *, charging: ThresholdThenFull, dispatch: list[FleetDispatch], rest: NearestParking) -> None:
        super().__init__(charging=charging, rest=rest)
        self.slots = dispatch

    def listens(self) -> frozenset[StrEnum]:
        return frozenset(super().listens() | LISTENS)

    def decide(self, view: View) -> Iterator[Decision | Wait]:
        raised = view.raised()
        named = [("charging", self.charging), *((slot.name, slot) for slot in self.slots), ("rest", self.rest)]
        for name, slot in named:
            if slot is None:
                continue
            # the rule of the stock controller (``control._listening``): a slot is asked for a trigger it listens to,
            # compared by identity, or for a TIMER whose subject is its name (its own Wait)
            if not any(
                (trigger is Trigger.TIMER and subject == name) or any(trigger is member for member in slot.listens)
                for trigger, subject in raised
            ):
                continue
            self.asking = name
            while (answer := slot.decide(view)) is not None:
                yield answer
                if isinstance(answer, Wait):
                    break


# --- Counting and the trucks ----------------------------------------------------------------------------------------


class Concluded(MissionRules):
    """Counts the missions its fleet concludes, and tells `then` of each."""

    def __init__(self, then: Callable[[Mission], None] | None = None) -> None:
        self.count = 0
        self.then = then

    def concluded(self, mission: Mission) -> None:
        self.count += 1
        if self.then is not None:
            self.then(mission)


class Yard:
    """Trucks of `capacity` positions arrive at `dock` every `every` seconds and depart when full."""

    def __init__(self, env: Environment, dock: Dock, *, capacity: int, every: float) -> None:
        self.env, self.dock, self.capacity, self.every = env, dock, capacity, every
        self.departed = 0
        self._full = env.event()

    def trucks(self) -> ProcessGenerator:
        env = self.env
        arrival = 0.0
        while True:
            arrival += self.every
            yield env.timeout(max(0.0, arrival - env.now))
            Truck(env=env, dock=self.dock, capacity=self.capacity)
            self._full = env.event()
            yield self._full
            truck = self.dock.truck
            assert truck is not None
            truck.depart()
            self.departed += 1

    def loaded(self, mission: Mission) -> None:
        """Called as each mission of the loading fleet concludes: the truck is full when it holds `capacity` pallets."""
        truck = mission.destination.holder
        if isinstance(truck, Truck) and len(truck.pallets()) == truck.capacity and not self._full.triggered:
            self._full.succeed()


def line(env: Environment, stand: Stand, sku: SKU, created: list[Pallet]) -> ProcessGenerator:
    """A pallet on the stand at every multiple of `STAND_EVERY` at which the stand is free."""
    while True:
        if stand.position.state is PositionState.FREE:
            created.append(create_pallet(stand.position, sku))
        yield env.timeout(STAND_EVERY)


# --- The model ------------------------------------------------------------------------------------------------------


def main() -> None:
    with Environment() as env:
        graph, zones = network()
        layout = env.layout
        layout.set_network(Explicit(graph, zones=zones))
        ref = layout.node

        stand = Stand(env=env, name="Line output", node=ref("AS"))
        rack = Rack(
            env=env,
            name="Rack",
            aisle=[ref(name) for name in ("R0", "R1", "R2", "R3")],
            levels=(0.0, 1.5, 3.0),
            sides=("left", "right"),
            places_per_span=2,
            bay_width=1.25,
            depth=1.2,
            aisle_width=3.0,
        )
        area = StagingArea(
            env=env,
            name="Staging",
            rows=[[ref(f"P{row}{column}") for column in range(COLUMNS)] for row in range(ROWS)],
            access=[(ref(f"SA{row}"), ref(f"EA{row}")) for row in range(ROWS)],
            drop_off="start",
            pick_up="end",
            pitch=(1.5, 2.0),
            margin=(0.25, 0.25),
        )
        dock = Dock(env=env, name="Dock", node=ref("DK"))

        def vehicle_type(name: str, lift: LiftSpeeds | None) -> AGVType:
            return AGVType(
                name=name,
                speed_profile=TrapezoidalProfile(
                    max_speed=1.5, acceleration=0.5, deceleration=0.5, battery_degradation_fn=lambda level: 1.0
                ),
                battery_capacity=1000.0,  # one unit per metre travelled
                recharge_fn=lambda level, target: (target - level) / 5.0,  # five units per second
                load_time=5.0,
                unload_time=5.0,
                length=1.0,
                width=0.8,
                min_gap=0.2,
                lift=lift,
            )

        forklift = vehicle_type(
            "forklift", LiftSpeeds(up_loaded=0.25, up_unloaded=0.4, down_loaded=0.3, down_unloaded=0.5)
        )
        loader = vehicle_type("loader", None)  # it serves the floor only: the staging area and the truck

        traffic = ReservationController(env=env, graph=layout.graph(), policy=WaitOnly())
        yard = Yard(env, dock, capacity=TRUCK_CAPACITY, every=TRUCK_EVERY)
        fleets: dict[str, Fleet] = {}
        counts: dict[str, Concluded] = {}
        for name, kind, parking, charger in (
            ("A", forklift, "PA", "CA"),
            ("B", forklift, "PB", "CB"),
            ("C", loader, "PC", "CC"),
        ):
            vehicles = [AGV(env=env, agv_type=kind, agv_id=f"{name}-{i}", initial_node=ref(parking)) for i in (1, 2)]
            counts[name] = Concluded(yard.loaded if name == "C" else None)
            fleets[name] = Fleet(
                env=env,
                graph=layout.graph(),
                vehicles=vehicles,
                parking_areas=[ParkingArea(env=env, name=f"Parking {name}", node=ref(parking), capacity=2)],
                charging_stations=[ChargingStation(env=env, name=f"Charger {name}", node=ref(charger), n_slots=2)],
                traffic_controller=traffic,
                rules=counts[name],
                name=name,
            )

        # One dispatch slot per fleet: what it picks up, oldest first, and where the chosen vehicle drops it off.
        rows = Rows(area)

        def into_truck(view: View, agv: AGV) -> Position | None:
            truck = dock.truck
            return None if truck is None else view.first_free(truck, agv)

        def b_waits(view: View) -> bool:
            return rows.blocked(view, pallets=lambda: any(available(view, rack)))

        def c_waits(view: View) -> bool:
            return dock.truck is not None and rows.blocked(view, pallets=lambda: any(available(view, area)))

        dispatch = [
            FleetDispatch(
                "dispatch A",
                fleets["A"],
                pick=lambda view: available(view, stand),
                place=lambda view, agv: view.first_free(rack, agv),
            ),
            FleetDispatch(
                "dispatch B",
                fleets["B"],
                pick=lambda view: available(view, rack),
                place=lambda view, agv: rows.drop_off(view),
                waits=b_waits,
            ),
            FleetDispatch("dispatch C", fleets["C"], pick=rows.pick_up, place=into_truck, waits=c_waits),
        ]
        Coordinator(
            env=env,
            fleets=list(fleets.values()),
            controller=PerFleet(charging=ThresholdThenFull(threshold=0.3), dispatch=dispatch, rest=NearestParking()),
        )

        sku = SKU("case", weight=200.0, volume=1.0)
        created: list[Pallet] = []
        env.process(line(env, stand, sku, created))
        env.process(yard.trucks())
        try:
            env.run(until=HORIZON)
            failure = "none"
        except RunFailure as error:
            failure = f"{error.kind} at t = {error.diagnosis.time:.1f} s: {error.message}"

        truck = dock.truck
        print("A stand, a rack, a staging area and a dock")
        print(f"Layout: {len(graph.nodes)} nodes; fleets: A, B, C of 2 vehicles each; horizon {HORIZON:.0f} s")
        print(f"Pallets created: {len(created)}")
        print(f"Pallets stored:  {counts['A'].count}")
        print(f"Pallets staged:  {counts['B'].count}")
        print(f"Pallets loaded:  {counts['C'].count}")
        print(f"Trucks departed: {yard.departed}")
        print(f"Failures:        {failure}")
        print()
        print(f"Rack:    {len(rack.pallets())} of {rack.capacity} slots occupied")
        print(f"Staging: {len(area.pallets())} of {area.capacity} positions occupied")
        print(f"Dock:    {'empty' if truck is None else f'{truck.id} with {len(truck.pallets())} of {truck.capacity}'}")


if __name__ == "__main__":
    main()
```

---

## Plant mini

**File:** [`examples/plant_mini.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_mini.py)

A mini warehouse in one short script: SR-01 of the plant model (one production line, a rack block of 24 slots, a dock with two staging areas, one vehicle in each of the three fleets) with its own orders (4 pallets of S1 and 2 of S2) one every 900 s, every slot filled by a named reference policy, run for three simulated hours. It is also the [plant guide's](../guides/plant.md#a-first-plant) first plant.

**What it demonstrates:**

- **A public reference configuration** --- `sr01_config()` with two overrides (`with_overrides`: the interarrival time and the length of the run) and its orders from `builtin_demand(composer=FixedComposer())`
- **Policies by name** --- `plant_controller` with the reference set of the registry, the area assignment being `AssignAtRetrievalStart`
- **The plant's KPIs** --- `attach_kpis()` before the run, then the orders completed as `plant.orders()` lists them beside the KPIs `orders_due_completed` (of the orders whose deadline is in the window) and `orders_completed` (completed in it), which count other orders ([why](../guides/plant.md#a-first-plant)), the late share and the utilisation of each fleet
- **A recording for Studio** --- a `TraceRecorder` on the environment before `build_plant` and `env.close()` after the run write `plant_mini.simtrace` to the current directory; open it with `simulatte view plant_mini.simtrace` (the `studio` extra)

**Output:**

```
t = 10800 s; 11 orders issued, 10 completed
orders_due_completed 9 of 9 due in the window, orders_completed 10
late share 0.0, mean lateness 0.0 s
fleet A: utilisation 0.17
fleet B: utilisation 0.37
fleet C: utilisation 0.24
```

The script takes about a second. The orders of the next examples are drawn from profiles.

**Run it:**

```bash
uv run python examples/plant_mini.py
uv run simulatte view plant_mini.simtrace
```

The block below is the script as it stands. It has no Run button: the browser's Python cannot start the thread that writes the trace.

```python
"""A mini warehouse: SR-01's plant and orders, named policies, three hours, recorded for Studio."""

from simulatte import TraceRecorder
from simulatte.intralogistics.plant import (
    Dist,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)

# SR-01: one line, 24 rack slots, one dock, one vehicle per fleet, an order of 6 pallets (4 of S1, 2 of S2) per arrival.
# Two overrides: an order every 900 s, not 600 s (nominal staging utilisation 1.246), and a run of three hours.
config = sr01_config().with_overrides(
    {"demand.order_interarrival_time": Dist.constant(900), "run.observation_duration": 3 * 3600}
)
controller = plant_controller(
    area_assignment="AssignAtRetrievalStart",
    storage="RandomNearestSlot",
    retrieval="FifoPallet",
    missions_ab="OldestRequestNearestVehicle",
    missions_c="ByAssignmentNearestVehicle",
    rest="NearestParking",
    traffic="WaitOnly",
    routing="ShortestDistanceRouter",
)
env = plant_environment(config)
TraceRecorder(env, "plant_mini.simtrace", level="full")  # before the build, to record the whole run
plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
collectors = plant.attach_kpis()
plant.run()
env.close()  # the trace file is complete only after this; open it with `simulatte view plant_mini.simtrace`

kpis = collectors.plant.scalars()
orders = plant.orders()
print(f"t = {env.now:.0f} s; {len(orders)} orders issued, {sum(order.completed for order in orders)} completed")
completed, due = kpis["coordinator/orders_due_completed"], kpis["coordinator/orders_due"]
print(
    f"orders_due_completed {completed:.0f} of {due:.0f} due in the window, "
    f"orders_completed {kpis['coordinator/orders_completed']:.0f}"
)
print(f"late share {kpis['coordinator/late_share']}, mean lateness {kpis['coordinator/lateness_mean']} s")
for key, fleet in collectors.fleets.items():
    print(f"fleet {key}: utilisation {fleet.scalars()[f'fleet-{key}/utilization']:.2f}")
```

---

## Plant warehouse

**File:** [`examples/plant_warehouse.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_warehouse.py)

The plant model of `simulatte.intralogistics.plant`, in its first reference scenario (SR-01): one production line, a longitudinal rack block of 24 slots, a dock with two staging areas, one vehicle in each of the three fleets, and five orders of six pallets, one every 600 s, in a run of one hour. The library builds the network and fixes the physical rules; the script writes the policy of every slot that is left to the user. See the [plant guide](../guides/plant.md).

**What it demonstrates:**

- **The configuration as a file** --- `PlantConfig` written to a temporary JSON file and read back, as an experiment declares it
- **The sizer** --- `size` computes the counts that the configuration gives by hand from the demand, with exact arithmetic, and reports `k_reference` and the nominal utilisations
- **A policy of your own for every slot** --- area assignment, storage, retrieval and the missions of fleets A and B and of fleet C are written in the script; rest and charging are the fleet layer's stock slots, traffic is `WaitOnly` and routing `ShortestDistanceRouter`. The missions slots keep the two rules of the reference policies, at most one active mission per staging row (`view.held_rows`, for fleets B and C) and per rack aisle (`view.held_aisles`)
- **A demand trace** --- the five orders are a `DemandTrace`, so the run calls no generator and its orders are identified by a SHA-256 hash that the run writes back unchanged
- **The plant's KPIs** --- `attach_kpis()` before the run, then the window means of the missions by type, read from `coordinator/<name>`

**Output:**

```
SR-01 plant warehouse
Sizer: the counts it computes equal the given ones: True; k_reference 484 s
Nominal utilisation: lines 0.19, A 0.31, B 0.45, C 0.51, docks 0.49, staging 1.25, staging_from_retrieval 0.47, aisles 0.55
Horizon 3600 s; orders issued 5, completed 3
Order 1: loading end 2052.3 s, deadline 2400.0 s
Lateness of order 1: 0.0 s
A missions: 30 concluded, mean 27.7 s from confirmation
B missions: 30 concluded, mean 61.5 s from confirmation
C missions: 18 concluded, mean 42.1 s from confirmation
Demand trace: 5 orders, sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c
Failures: none
```

Three of the five orders are complete at 3600 s. The nominal staging utilisation of 1.25 is SR-01's design, counted with each area held from the release, and the scenario is accepted on its first order. Order 1 leaves at 2052.3 s, 347.7 s before its deadline. The 30 A and 30 B missions are the 30 pallets of the five orders, all of them produced and stored by the end; the 18 C missions are the pallets of the three trucks that were loaded.

**Run it:**

```bash
uv run python examples/plant_warehouse.py
```

### Run it in the browser

```python { .run }
r"""The plant warehouse model: a configuration, the sizer, a policy of your own for every slot, a demand trace.

The plant is the finished-goods warehouse of a production plant: production lines, a block of multi-level racks,
staging areas of three rows, docks with trucks and three fleets of vehicles (A from the lines into the racks, B from the
racks into the staging areas, C from the staging areas into the trucks). The library fixes the physical rules and the
network; every decision they leave open belongs to a slot that you fill. This script is the first reference scenario,
SR-01: one line, one dock with two staging areas, one vehicle in each fleet and five orders of six pallets.

1. The configuration is written to a JSON file and read back, as an experiment declares it as an input file.
2. The sizer computes the counts that the configuration gives by hand, from the demand, as a check on SR-01's.
3. The controller fills every slot: area assignment, storage, retrieval and the missions of fleets A and B and of fleet
   C are written here; rest and charging are the stock slots of the fleet layer; traffic is ``WaitOnly`` and routing
   ``ShortestDistanceRouter``. Charging is asked for only when the configuration has an active battery.
4. The five orders are a ``DemandTrace``, so the run calls no generator and its orders are identified by a hash.
5. The plant's KPIs are attached before the run, which stops at 3600 s.

The policies are written for this scenario, not reference policies. They keep the two rules of the reference policies
that a plant under ``WaitOnly`` needs: at most one active mission in a staging row, for fleet B and fleet C alike, and
at most one in a rack aisle. Each fleet has one vehicle here, but the rules are what keeps the policies sound when you
add vehicles: without the row rule two C vehicles can deadlock at a dock with one staging area (see the guide's known
limits).
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics import Assign, NearestParking, ShortestDistanceRouter, ThresholdThenFull, Wait, WaitOnly
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    AssignArea,
    CustomComposer,
    DemandConfig,
    DemandSummary,
    DemandTrace,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    Order,
    PlantConfig,
    PlantController,
    ProductionConfig,
    RunConfig,
    SkuRecord,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    size,
)

if TYPE_CHECKING:
    from enum import StrEnum

    from simulatte.intralogistics import AGV, Pallet, Position
    from simulatte.intralogistics.plant import PlantView, ShippingOrder
    from simulatte.intralogistics.sku import SKU

# --- The configuration ----------------------------------------------------------------------------------------------


def vehicle(*, lifts: bool) -> VehicleConfig:
    """A vehicle of 1 m/s with the service times of SR-01; fleets A and B lift at 0.5 m/s, fleet C does not."""
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    return VehicleConfig(
        v_loaded=1,
        v_unloaded=1,
        acceleration=0.5,
        deceleration=0.5,
        t_pickup_base=4,
        t_dropoff_base=4,
        vehicle_length=0,
        min_gap=0,
        **(lift if lifts else {}),
    )


def sr01() -> PlantConfig:
    """SR-01 (companion section 16.1): a longitudinal warehouse of 2 x 1 modules, every count given by hand."""
    return PlantConfig(
        demand=DemandConfig(
            skus=(SkuRecord("S1"), SkuRecord("S2")),
            sku_count=2,
            Q=6,
            composition=CustomComposer(
                identity="fixed", version="1", parameters={"composition": [["S1", 4], ["S2", 2]]}
            ),
            order_interarrival_time=Dist.constant(600),
            order_lead_time=Dist.constant(1200),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=600,
        ),
        production=ProductionConfig(pallet_production_time=5, N_lines=1, line_utilization=1, k=1200, safety_factor_k=1),
        docks=DockConfig(N_docks=1, staging_areas_by_dock=2, g_s=0.8, g_d=0.8, dock_utilization=1),
        warehouse=WarehouseConfig(
            warehouse_layout="longitudinal",
            rack_span_positions=3,
            n_levels=2,
            n_cross_aisles=0,
            N_x=2,
            N_y=1,
            aspect_ratio=0.5,
            target_occupancy=0.8,
            search_radius=0,
            aisle_clear_width=3,
        ),
        network=NetworkConfig(d_1=5, d_2=5, d_3=5, node_capacity=1, congestion=True),
        fleets=FleetsConfig(
            A=vehicle(lifts=True),
            B=vehicle(lifts=True),
            C=vehicle(lifts=False),
            N_A=1,
            N_B=1,
            N_C=1,
            fleet_utilization={"A": 1, "B": 1, "C": 1},
            fleet_availability={"A": 1, "B": 1, "C": 1},
            management_AB="separate",
            management_C="shared",
        ),
        energy=EnergyConfig(battery="inactive"),
        # The plant uses the environment's seed, never run.seed (a replication's seed is the environment's).
        run=RunConfig(warm_up=0, observation_duration=3600, replication_count=1, seed=20261129),
    )


def five_orders() -> DemandTrace:
    """SR-01's orders: one every 600 s from 600 s, each of 4 pallets of S1 and 2 of S2, the truck due 1200 s after the
    issue and the loading deadline 600 s after that."""
    return DemandTrace(
        ("S1", "S2"),
        tuple(
            Order(
                sequence=n,
                issue=600.0 * n,
                composition=(("S1", 4), ("S2", 2)),
                appointment=600.0 * n + 1200.0,
                deviation=0.0,
                deadline=600.0 * n + 1800.0,
            )
            for n in range(1, 6)
        ),
    )


# --- The slots -------------------------------------------------------------------------------------------------------


class AssignWhenReleasable:
    """Area assignment: orders by appointment; the first that is releasable (appointment less ``k``) gets the first
    free area. With no free area it answers None and is asked again when an area is freed; with none releasable it asks
    again at the next release."""

    listens: frozenset[StrEnum] = AREA_ASSIGNMENT_TRIGGERS

    def decide(self, view: PlantView) -> AssignArea | Wait | None:
        free = view.free_areas()
        if not free:
            return None
        later = []
        for order in sorted(view.eligible(), key=lambda order: (order.appointment, order.sequence)):
            if order.release <= view.now:
                return AssignArea(order, free[0])
            later.append(order.release)
        return Wait(until=min(later)) if later else None


class NearestSlots:
    """Storage: the free rack slots by route distance from the pallet's line, nearest first. A helper slot proposes and
    reserves nothing: the missions slot chooses among its answers."""

    def choose(self, view: PlantView, pallet: Pallet) -> list[Position]:
        origin = pallet.holder
        assert origin is not None
        ranked = [(view.distance(origin, slot, loaded=True), n, slot) for n, slot in enumerate(view.free_slots())]
        return [slot for distance, _, slot in sorted(ranked, key=lambda entry: entry[:2]) if distance < float("inf")]


class OldestPallets:
    """Retrieval: the available pallets of a SKU, the one that entered the warehouse first first."""

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> list[Pallet]:
        return sorted(view.stock(sku), key=lambda pallet: (view.entered_at(pallet) or 0.0, view.ordinal(pallet)))


def nearest(view: PlantView, vehicles: tuple[AGV, ...], pallet: Pallet) -> AGV | None:
    """The vehicle with the cheapest route to the pallet from where its next travel would start, or None."""
    origin = pallet.holder
    assert origin is not None
    costs = [
        (view.route_cost(agv, view.start_node(agv, pick_up=origin), origin), n, agv) for n, agv in enumerate(vehicles)
    ]
    costs = [entry for entry in costs if entry[0] < float("inf")]
    return min(costs, key=lambda entry: entry[:2])[2] if costs else None


class StoreThenRetrieve:
    """Missions of fleets A and B, one mission per answer and none queued. A pallet ready on a line goes, with the
    nearest free A vehicle, to the first slot the storage slot proposes; else, for the assigned orders by appointment,
    the first pallet the retrieval slot proposes for a SKU with a positive residual goes to the order's next drop-off
    position with the nearest free B vehicle. A request whose rack slot lies in an aisle held for the vehicle, or whose
    drop-off position lies in a row held for it, is passed over: the reference policies keep one active mission per
    rack aisle and per staging row (rules of the policies, not of the plant)."""

    listens: frozenset[StrEnum] = MISSIONS_AB_TRIGGERS

    def decide(self, view: PlantView) -> Assign | None:
        for pallet in view.ready_pallets():
            agv = nearest(view, view.free_vehicles(view.fleet_of("A")), pallet)
            if agv is None:
                continue
            held = view.held_aisles(agv)
            slot = next((slot for slot in view.storage(pallet) if view.aisle_of(slot) not in held), None)
            if slot is not None:
                return Assign(pallet, slot, agv)
        vehicles = view.free_vehicles(view.fleet_of("B"))
        if not vehicles:
            return None
        for order in sorted((order for order in view.orders() if order.area is not None), key=lambda o: o.appointment):
            destination = view.drop_position(order)
            if destination is None:
                continue
            for sku, _ in order.composition:
                if order.residual(sku) <= 0:
                    continue
                for pallet in view.retrieval(order, sku):
                    agv = nearest(view, vehicles, pallet)
                    if agv is None or view.row_of(destination) in view.held_rows(agv):
                        continue
                    if view.aisle_of(pallet.holder) not in view.held_aisles(agv):
                        return Assign(pallet, destination, agv)
        return None


class LoadNextPallet:
    """Missions of fleet C: for the orders whose truck is at its dock, the pallets of the current column by decreasing
    row go to the truck's first free position with the nearest free C vehicle that the dedication allows; a pallet in a
    row held for that vehicle is passed over (one active mission per staging row, as for fleet B)."""

    listens: frozenset[StrEnum] = MISSIONS_C_TRIGGERS

    def decide(self, view: PlantView) -> Assign | None:
        vehicles = view.free_vehicles(view.fleet_of("C"))
        for order in sorted((order for order in view.orders() if order.truck is not None), key=lambda o: o.assignment):
            destination, truck = view.truck_position(order), order.truck
            if destination is None or truck is None:
                continue
            dedicated = view.dedicated_to(truck)
            allowed = tuple(
                agv for agv in vehicles if dedicated in (None, agv) and view.dedication(agv) in (None, truck)
            )
            for pallet in view.pick_pallets(order):
                agv = nearest(view, allowed, pallet)
                if agv is not None and view.row_of(pallet.holder) not in view.held_rows(agv):
                    return Assign(pallet, destination, agv)
        return None


def controller(config: PlantConfig) -> PlantController:
    """Every slot filled: the five above, the stock rest slot and, with an active battery, the stock charging slot,
    ``WaitOnly`` for traffic and the shortest route."""
    battery = config.with_defaults().energy.battery == "active"
    return PlantController(
        area_assignment=AssignWhenReleasable(),
        storage=NearestSlots(),
        retrieval=OldestPallets(),
        missions_ab=StoreThenRetrieve(),
        missions_c=LoadNextPallet(),
        rest=NearestParking(),
        charging=ThresholdThenFull(threshold=0.2) if battery else None,
        traffic=WaitOnly(),
        routing=ShortestDistanceRouter(),
    )


# --- The run ---------------------------------------------------------------------------------------------------------


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "plant.json"
        sr01().write(path)
        config = PlantConfig.read(path)  # an experiment declares this file as an input

        # The sizer computes, from the demand, the counts that SR-01 gives by hand (here the same ones).
        counts = ("production.N_lines", "docks.N_docks", "warehouse.N_x", "warehouse.N_y", "fleets.N_A", "fleets.N_B")
        base = config.with_overrides(dict.fromkeys((*counts, "fleets.N_C"), None))
        report = size(DemandSummary.from_config(base), Targets.from_config(base), base)
        assert report.ok and report.config is not None
        same = all(report.config.get(path) == config.get(path) for path in (*counts, "fleets.N_C"))
        utilization = ", ".join(f"{key} {float(value):.2f}" for key, value in report.utilizations.items())
        print("SR-01 plant warehouse")
        print(
            f"Sizer: the counts it computes equal the given ones: {same}; k_reference {report.values['k_reference']} s"
        )
        print(f"Nominal utilisation: {utilization}")

        # plant_environment(config) is the usual constructor (the environment's seed is run.seed, its warm-up
        # run.warm_up); the plain Environment() here has the same warm-up, 0, and lets the fixture generator record it.
        with Environment() as env:
            plant = build_plant(env, config, controller=controller(config), demand=five_orders())
            collectors = plant.attach_kpis()
            try:
                plant.run()
                failure = "none"
            except RunFailure as error:
                failure = f"{error.kind} at t = {error.diagnosis.time:.1f} s"
            kpis = collectors.plant.scalars()

            orders = plant.orders()
            done = [order for order in orders if order.completed]
            stopped = "Horizon" if env.failure is None else "Stopped"
            print(f"{stopped} {env.now:.0f} s; orders issued {len(orders)}, completed {len(done)}")
            if orders and orders[0].loading_end is not None:
                first = orders[0]
                print(f"Order 1: loading end {first.loading_end:.1f} s, deadline {first.deadline:.1f} s")
                print(f"Lateness of order 1: {max(0.0, first.loading_end - first.deadline):.1f} s")
            else:
                print("Order 1: not complete")
            for kind in "abc":
                count = kpis.get(f"coordinator/{kind}_missions", 0.0)
                mean = kpis.get(f"coordinator/{kind}_mission_time_mean")  # absent when no mission concluded
                mean_text = "no mission concluded" if mean is None else f"mean {mean:.1f} s from confirmation"
                print(f"{kind.upper()} missions: {count:.0f} concluded, {mean_text}")
            written = Path(directory) / "demand-trace.jsonl"
            plant.demand_trace.write(written)
            print(f"Demand trace: {len(plant.demand_trace.orders)} orders, {DemandTrace.read(written).sha256}")
            print(f"Failures: {failure}")


if __name__ == "__main__":
    main()
```

---

## Plant reference

**File:** [`examples/plant_reference.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_reference.py)

The plant of the previous example with its orders drawn by the plant's **built-in demand generator** and every slot filled by a **named reference policy**: twelve SKUs in three classes, four profiles constructed from the shares of the classes, `Q` of 6 and orders about every 600 s, run for an hour. Nothing in the script is a policy of yours. The [plant tutorial](../tutorials/plant-warehouse.md) reads it piece by piece, and the guide's sections on [the demand generator](../guides/plant.md#the-built-in-demand-generator) and [the reference policies](../guides/plant.md#reference-policies) give the rules.

**What it demonstrates:**

- **Automatic profiles and their report** --- `prepare_demand` constructs the profiles from the shares of the three classes, calibrates their concentrations so that 45 % of the orders hold one SKU, saves both in the configuration and reports what it did (`DemandReport`); `demand_shares` gives the sizer the pallet shares of the saved profiles
- **Policies by name** --- `plant_controller` fills every slot from the registry (`REFERENCE_POLICIES`); a slot left out is refused by `build_plant` before anything is built, which the script shows
- **The built-in demand** --- `builtin_demand()` draws the orders of the run, and `report.versus(...)` sets the shares that the profiles lead one to expect beside those of the orders: the five orders of the hour, then 2000 orders drawn from the generator alone
- **The plant's KPIs and a demand trace** --- order 1's lateness, the mean mission time by type, the trace hash and what ended the run

**Output:**

```
SR-01 with the built-in demand generator
Registry: 18 policies in 9 slots
Profiles: 4 constructed in 1 attempt(s)
Calibration: simplified mode, target mono-SKU share 0.450, expected 0.450
Notices: 0; warnings: 0
Expected class shares: A 0.500, B 0.300, C 0.200
Sizer: the counts it computes equal SR-01's: True
Without a rest policy: build_plant: the controller leaves the required slots empty: rest (F-20); nothing was built
Horizon 3600 s; orders issued 5, completed 3
Demand, expected against observed over the 5 orders of the run:
  class A: share 0.500 against 0.800
  class B: share 0.300 against 0.033
  class C: share 0.200 against 0.167
  orders of one SKU: 0.450 against 0.800
Demand, expected against observed over 2000 orders drawn alone:
  SKU  1 (A): share 0.333 against 0.314, in 0.41 of the orders against 0.38
  SKU  2 (A): share 0.167 against 0.164, in 0.27 of the orders against 0.27
  SKU  3 (B): share 0.100 against 0.105, in 0.22 of the orders against 0.24
  SKU  4 (B): share 0.083 against 0.085, in 0.13 of the orders against 0.14
  SKU  5 (B): share 0.067 against 0.071, in 0.16 of the orders against 0.17
  SKU  6 (B): share 0.050 against 0.056, in 0.11 of the orders against 0.12
  SKU  7 (C): share 0.044 against 0.044, in 0.13 of the orders against 0.13
  SKU  8 (C): share 0.040 against 0.042, in 0.12 of the orders against 0.13
  SKU  9 (C): share 0.036 against 0.036, in 0.09 of the orders against 0.08
  SKU 10 (C): share 0.031 against 0.029, in 0.05 of the orders against 0.05
  SKU 11 (C): share 0.027 against 0.030, in 0.06 of the orders against 0.07
  SKU 12 (C): share 0.022 against 0.024, in 0.04 of the orders against 0.04
  class A: share 0.500 against 0.477
  class B: share 0.300 against 0.317
  class C: share 0.200 against 0.205
  orders of one SKU: 0.450 against 0.436
Order 1: loading end 2130.3 s, deadline 2478.0 s
Lateness of order 1: 0.0 s
A missions: 25 concluded, mean 27.1 s from confirmation
B missions: 24 concluded, mean 56.1 s from confirmation
C missions: 18 concluded, mean 41.8 s from confirmation
Demand trace: 5 orders, sha256:99395afec5c2f53c48c7f63e6e84db599c3d78c92a5fa680309a7d16404114ce
Failures: none
```

The orders are drawn with the methods of `random.Random`: for a seed they were the same on every CPython from 3.12 to 3.15 and on PyPy 3.12 on one platform and are not guaranteed to be the same on another platform (the maths library can differ in the last place of a `log`), so the numbers computed from them (the observed shares, the missions, the trace hash) can differ on your machine. The expected class shares, the calibration's target, the result of the sizer, the refusal of a controller without a rest policy and `Failures: none` do not depend on the draws; the number of attempts of the construction is a draw too.

**Run it:**

```bash
uv run python examples/plant_reference.py
```

### Run it in the browser

```python { .run }
r"""The plant warehouse with its built-in demand generator and its named reference policies.

SR-01 is the first reference scenario of the plant model: one production line, a rack block of 24 slots, a dock with two
staging areas, one vehicle in each of the three fleets. Its orders here are drawn, not listed: twelve SKUs in three
classes, four profiles that are constructed from the shares of the classes, and orders of six pallets that arrive about
every 600 s. Nothing in the script is a policy of yours: every slot is filled by a registry name.

1. The configuration says what the demand is: the shares of the three classes, how many profiles there are and how many
   of them each SKU belongs to, and that 45 % of the orders are of one SKU alone (the mono-SKU share).
2. ``prepare_demand`` constructs the profiles, calibrates their concentrations to the mono-SKU share and reports what
   it did. A run uses the profiles it saved in the configuration and never builds them again; the sizer reads the
   pallet shares that ``demand_shares`` computes from them.
3. ``plant_controller`` fills every slot from ``REFERENCE_POLICIES``. A slot that is not named stays empty and
   ``build_plant`` refuses the controller before it builds anything: the plant has no default policy.
4. ``builtin_demand()`` is the demand of the run. The plant's KPIs are attached before it, and the run stops at 3600 s.
5. The orders that the run issued are summarised and printed beside what the profiles lead one to expect.

The orders are drawn with the methods of ``random.Random`` from streams of the run's seed. For one seed they were the
same on every CPython from 3.12 to 3.15 and on PyPy 3.12 on one platform, and they are not guaranteed to be the same on
another platform (the maths library can differ in the last place of a ``log``): the numbers this script prints for the
drawn orders can differ between machines. To give two runs the same orders on any machine, record the demand trace of
one (``plant.demand_trace``) and replay it in the other (``examples/plant_user_policy.py``); the trace's hash is the
identity of a demand.
"""

from __future__ import annotations

from decimal import Decimal

from simulatte.environment import Environment
from simulatte.failures import RunFailure
from simulatte.intralogistics.plant import (
    REFERENCE_POLICIES,
    DemandConfig,
    DemandContext,
    DemandSummary,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    PlantController,
    PreflightError,
    ProductionConfig,
    Profiles,
    RunConfig,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    demand_shares,
    observed_summary,
    plant_controller,
    plant_environment,
    prepare_demand,
    size,
)

# --- The configuration ----------------------------------------------------------------------------------------------


def vehicle(*, lifts: bool) -> VehicleConfig:
    """A vehicle of 1 m/s with the service times of SR-01; fleets A and B lift at 0.5 m/s, fleet C does not."""
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    return VehicleConfig(
        v_loaded=1,
        v_unloaded=1,
        acceleration=0.5,
        deceleration=0.5,
        t_pickup_base=4,
        t_dropoff_base=4,
        vehicle_length=0,
        min_gap=0,
        **(lift if lifts else {}),
    )


def reference_plant() -> PlantConfig:
    """SR-01's plant (every count given by hand) with orders drawn from automatic profiles.

    Twelve SKUs named "1" to "12" are ranked by share and split into classes A, B and C, by the shares of the classes in
    the SKU codes (0.2, 0.3 and 0.5) and in the pallets (0.5, 0.3 and 0.2). Four profiles are built over them, each SKU
    in one or two profiles; ``profile_seed`` is the seed of that construction. In simplified mode the concentration of
    each profile is calibrated so that 45 % of the orders hold one SKU. An order draws six pallets in total: the
    interarrival time is exponential with a mean of 600 s and the lead time is 1200 s, which is the production lead
    ``k``."""
    return PlantConfig(
        demand=DemandConfig(
            sku_count=12,
            Q=6,
            composition=Profiles(
                profile_count=4,
                profile_mode="automatic",
                code_shares={"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")},
                pallet_shares={"A": Decimal("0.5"), "B": Decimal("0.3"), "C": Decimal("0.2")},
                profiles_per_sku_min=1,
                profiles_per_sku_max=2,
                profile_seed=9960710,
                concentration_mode="simplified",
                mono_sku_percentage=45,
            ),
            order_interarrival_time=Dist.exponential(600),
            order_lead_time=Dist.constant(1200),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=600,
        ),
        production=ProductionConfig(pallet_production_time=5, N_lines=1, line_utilization=1, k=1200, safety_factor_k=1),
        docks=DockConfig(N_docks=1, staging_areas_by_dock=2, g_s=0.8, g_d=0.8, dock_utilization=1),
        warehouse=WarehouseConfig(
            warehouse_layout="longitudinal",
            rack_span_positions=3,
            n_levels=2,
            n_cross_aisles=0,
            N_x=2,
            N_y=1,
            aspect_ratio=0.5,
            target_occupancy=0.8,
            search_radius=0,
            aisle_clear_width=3,
        ),
        network=NetworkConfig(d_1=5, d_2=5, d_3=5, node_capacity=1, congestion=True),
        fleets=FleetsConfig(
            A=vehicle(lifts=True),
            B=vehicle(lifts=True),
            C=vehicle(lifts=False),
            N_A=1,
            N_B=1,
            N_C=1,
            fleet_utilization={"A": 1, "B": 1, "C": 1},
            fleet_availability={"A": 1, "B": 1, "C": 1},
            management_AB="separate",
            management_C="shared",
        ),
        energy=EnergyConfig(battery="inactive"),
        run=RunConfig(warm_up=0, observation_duration=3600, replication_count=1, seed=20261129),
    )


# --- The policies: names from the registry -------------------------------------------------------------------------

REFERENCE_SET = {
    "area_assignment": "AssignAtRetrievalStart",
    "storage": "RandomNearestSlot",
    "retrieval": "FifoPallet",
    "missions_ab": "OldestRequestNearestVehicle",
    "missions_c": "ByAssignmentNearestVehicle",
    "rest": "NearestParking",
    "traffic": "WaitOnly",
    "routing": "ShortestDistanceRouter",
}
"""The reference set: one registry name for each slot SR-01 needs; charging is left out because its battery is
inactive. ``AssignAtRetrievalStart`` gives an order its staging area when its retrieval must start, so that its pallets
wait in the rack until then; SR-01 as the companion lists it names ``AssignAtRelease``, which gives the area at the
order's release."""


def controller(**slots: object) -> PlantController:
    """The controller of the reference set; a slot given here replaces its name, by another name or an object."""
    return plant_controller(**(REFERENCE_SET | slots))


def show(rows: tuple[dict, ...], label: str, *, every_sku: bool = False) -> None:
    """Print the expected and the observed shares of a ``DemandReport.versus`` table."""
    print(f"Demand, expected against observed over {label}:")
    for row in rows:
        if row["kind"] == "class":
            print(f"  class {row['key']}: share {row['expected_share']:.3f} against {row['observed_share']:.3f}")
        elif row["kind"] == "mono":
            print(f"  orders of one SKU: {row['expected_share']:.3f} against {row['observed_share']:.3f}")
        elif every_sku:
            print(
                f"  SKU {row['key']:>2} ({row['class']}): share {row['expected_share']:.3f} against "
                f"{row['observed_share']:.3f}, in {row['expected_presence']:.2f} of the orders against "
                f"{row['observed_presence']:.2f}"
            )


# --- The run ---------------------------------------------------------------------------------------------------------


def main() -> None:
    config = reference_plant()
    print("SR-01 with the built-in demand generator")
    named = sum(len(names) for names in REFERENCE_POLICIES.values())
    print(f"Registry: {named} policies in {len(REFERENCE_POLICIES)} slots")

    # The profiles are constructed and calibrated once. The result is a configuration with them saved (origin
    # "computed"), and a report of what the construction and the calibration did.
    prepared = prepare_demand(config)
    report = prepared.report
    config = prepared.config
    construction, calibration = report.construction, report.calibration
    assert construction is not None and calibration is not None
    print(f"Profiles: {len(config.demand.composition.profiles)} constructed in {construction.attempts} attempt(s)")
    print(
        f"Calibration: {calibration.mode} mode, target mono-SKU share {float(calibration.target):.3f}, "
        f"expected {float(calibration.expected_mono):.3f}"
    )
    print(f"Notices: {len(report.notices)}; warnings: {len(report.warnings)}")
    expected = report.expected.class_shares
    print("Expected class shares: " + ", ".join(f"{name} {expected[name]:.3f}" for name in "ABC"))

    # The sizer reads the demand through the pallet shares of the saved profiles.
    shares = demand_shares(config)
    assert shares is not None
    counts = ("production.N_lines", "docks.N_docks", "warehouse.N_x", "warehouse.N_y", "fleets.N_A", "fleets.N_B")
    base = config.with_overrides(dict.fromkeys((*counts, "fleets.N_C"), None))
    sizing = size(DemandSummary.from_config(base, pallet_shares=shares), Targets.from_config(base), base)
    assert sizing.ok and sizing.config is not None
    same = all(sizing.config.get(path) == config.get(path) for path in (*counts, "fleets.N_C"))
    print(f"Sizer: the counts it computes equal SR-01's: {same}")

    # No slot has a default: a controller that leaves one empty is refused before anything is built.
    try:
        build_plant(plant_environment(config), config, controller=controller(rest=None), demand=builtin_demand())
    except PreflightError as error:
        print(f"Without a rest policy: {error}")

    env = plant_environment(config)
    plant = build_plant(env, config, controller=controller(), demand=builtin_demand())
    collectors = plant.attach_kpis()
    try:
        plant.run()
        failure = "none"
    except RunFailure as error:
        failure = f"{error.kind} at t = {error.diagnosis.time:.1f} s"
    kpis = collectors.plant.scalars()

    orders = plant.orders()
    done = [order for order in orders if order.completed]
    print(f"Horizon {env.now:.0f} s; orders issued {len(orders)}, completed {len(done)}")

    # What the profiles lead one to expect, beside what the orders of this run show: five orders say little.
    demand = config.with_defaults().demand
    skus, classes = demand.skus, dict(construction.classes)
    drawn = plant.demand_trace.orders
    show(report.versus(observed_summary(drawn, skus, classes)), f"the {len(drawn)} orders of the run")

    # The same comparison over orders drawn from the generator alone, which a run of an hour could not give.
    ids = tuple(r.id for r in skus)
    context = DemandContext(ids, demand.Q, demand, float(config.production.k), Environment(seed=1))
    generator = builtin_demand()(context)
    many = tuple(generator.next_order() for _ in range(2000))
    show(report.versus(observed_summary(many, skus, classes)), f"{len(many)} orders drawn alone", every_sku=True)

    if orders and orders[0].loading_end is not None:
        first = orders[0]
        print(f"Order 1: loading end {first.loading_end:.1f} s, deadline {first.deadline:.1f} s")
        print(f"Lateness of order 1: {max(0.0, first.loading_end - first.deadline):.1f} s")
    else:
        print("Order 1: not complete")
    for kind in "abc":
        count = kpis.get(f"coordinator/{kind}_missions", 0.0)
        mean = kpis.get(f"coordinator/{kind}_mission_time_mean")  # absent when no mission concluded
        mean_text = "no mission concluded" if mean is None else f"mean {mean:.1f} s from confirmation"
        print(f"{kind.upper()} missions: {count:.0f} concluded, {mean_text}")
    print(f"Demand trace: {len(drawn)} orders, {plant.demand_trace.sha256}")
    print(f"Failures: {failure}")


if __name__ == "__main__":
    main()
```

---

## Plant user policy

**File:** [`examples/plant_user_policy.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_user_policy.py)

The same plant and demand with **one slot of your own**. `LowestLevelPallet`, a retrieval policy written in the script (the available pallet on the lowest level, ties by the time it entered the warehouse; it reads only the view's queries), replaces `FifoPallet` in `plant_controller`. The first run uses `FifoPallet` and the built-in demand and writes its demand trace; the second uses `LowestLevelPallet` and replays that trace, so that it calls no generator and its orders are the first run's.

**What it demonstrates:**

- **A policy of your own beside named ones** --- a `choose(view, order, sku)` method that answers the pallets best first, and `controller(retrieval=LowestLevelPallet())` in place of the name
- **A demand trace** --- `plant.demand_trace` written by the first run and read back as the `demand` of the second (D-71); both runs have the same trace hash, on every machine, and a difference between their KPIs is the effect of the policy
- **Side by side KPIs** --- the orders and the missions of the two runs, over three hours (in the first hour of SR-01 a retrieval policy has little to choose from)

**Output:**

```
SR-01, retrieval by FifoPallet and by LowestLevelPallet, one demand
First run, FifoPallet, built-in demand: 24 orders, failures: none
Second run, LowestLevelPallet, the trace replayed: 24 orders, failures: none
Trace hash, first run:  sha256:fdf8658fcc897912697cbf778ee396ee9f5c65f3a4eb5e9e5a1bbeee3904bf49
Trace hash, second run: sha256:fdf8658fcc897912697cbf778ee396ee9f5c65f3a4eb5e9e5a1bbeee3904bf49
The two traces are equal: True
KPI over the window                   FifoPallet   LowestLevel
orders due                                  17.0          17.0
due orders completed                        17.0          17.0
mean lateness (s)                           11.3          10.9
A missions                                 126.0         127.0
B missions                                 110.0         111.0
C missions                                 107.0         108.0
A mission time, mean (s)                    29.0          28.7
B mission time, mean (s)                    53.6          53.6
C mission time, mean (s)                    42.4          42.3
B loaded distance, mean (m)                 22.6          22.6
rack occupancy, mean (pallets)               8.4           8.4
```

The counts and the means come from the drawn orders and differ on another machine; the two hashes are equal everywhere.

**Run it:**

```bash
uv run python examples/plant_user_policy.py
```

### Run it in the browser

```python { .run }
r"""A reference plant with one slot of your own, and a demand trace that makes the comparison fair.

The plant and its demand are those of ``examples/plant_reference.py``: SR-01 with orders drawn from four automatic
profiles over twelve SKUs, and the reference set of named policies in every slot. Here one slot, retrieval, is replaced
by a policy written in this script, ``LowestLevelPallet``: of the pallets that a SKU has in the racks, the one on the
lowest level, ties by the time it entered the warehouse. It reads the plant only through the view's queries.

1. The first run uses the registry's retrieval policy, ``FifoPallet``, and the built-in demand. The orders it issues are
   written to a demand trace.
2. The second run uses ``LowestLevelPallet`` and replays that trace. It calls no generator, so its orders are the first
   run's orders, whatever the interpreter or the machine, and the two traces have the same hash. A difference between
   the two runs is the effect of the policy and of nothing in the demand.
3. The KPIs of the two runs are printed side by side. The runs last three hours: in the first hour of SR-01 the racks
   hold a pallet or two of each SKU and a retrieval policy has little to choose from.

A policy that draws takes the stream that ``attach(rng)`` gives it. This one draws nothing. Both runs have the same
seed, so the streams of the plant and of the other policies are the same too.
"""

from __future__ import annotations

import tempfile
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from simulatte.failures import RunFailure
from simulatte.intralogistics.plant import (
    DemandConfig,
    DemandTrace,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    PlantController,
    ProductionConfig,
    Profiles,
    RunConfig,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    prepare_demand,
)

if TYPE_CHECKING:
    from simulatte.intralogistics import Pallet
    from simulatte.intralogistics.plant import DemandFactory, PlantView, ShippingOrder
    from simulatte.intralogistics.sku import SKU

# --- The configuration ----------------------------------------------------------------------------------------------


def vehicle(*, lifts: bool) -> VehicleConfig:
    """A vehicle of 1 m/s with the service times of SR-01; fleets A and B lift at 0.5 m/s, fleet C does not."""
    lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
    return VehicleConfig(
        v_loaded=1,
        v_unloaded=1,
        acceleration=0.5,
        deceleration=0.5,
        t_pickup_base=4,
        t_dropoff_base=4,
        vehicle_length=0,
        min_gap=0,
        **(lift if lifts else {}),
    )


def reference_plant() -> PlantConfig:
    """SR-01's plant (every count given by hand) with orders drawn from automatic profiles.

    Twelve SKUs named "1" to "12" are ranked by share and split into classes A, B and C, by the shares of the classes in
    the SKU codes (0.2, 0.3 and 0.5) and in the pallets (0.5, 0.3 and 0.2). Four profiles are built over them, each SKU
    in one or two profiles; ``profile_seed`` is the seed of that construction. In simplified mode the concentration of
    each profile is calibrated so that 45 % of the orders hold one SKU. An order draws six pallets in total: the
    interarrival time is exponential with a mean of 600 s and the lead time is 1200 s, which is the production lead
    ``k``."""
    return PlantConfig(
        demand=DemandConfig(
            sku_count=12,
            Q=6,
            composition=Profiles(
                profile_count=4,
                profile_mode="automatic",
                code_shares={"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")},
                pallet_shares={"A": Decimal("0.5"), "B": Decimal("0.3"), "C": Decimal("0.2")},
                profiles_per_sku_min=1,
                profiles_per_sku_max=2,
                profile_seed=9960710,
                concentration_mode="simplified",
                mono_sku_percentage=45,
            ),
            order_interarrival_time=Dist.exponential(600),
            order_lead_time=Dist.constant(1200),
            arrival_deviation=Dist.constant(0),
            loading_time_allowance=600,
        ),
        production=ProductionConfig(pallet_production_time=5, N_lines=1, line_utilization=1, k=1200, safety_factor_k=1),
        docks=DockConfig(N_docks=1, staging_areas_by_dock=2, g_s=0.8, g_d=0.8, dock_utilization=1),
        warehouse=WarehouseConfig(
            warehouse_layout="longitudinal",
            rack_span_positions=3,
            n_levels=2,
            n_cross_aisles=0,
            N_x=2,
            N_y=1,
            aspect_ratio=0.5,
            target_occupancy=0.8,
            search_radius=0,
            aisle_clear_width=3,
        ),
        network=NetworkConfig(d_1=5, d_2=5, d_3=5, node_capacity=1, congestion=True),
        fleets=FleetsConfig(
            A=vehicle(lifts=True),
            B=vehicle(lifts=True),
            C=vehicle(lifts=False),
            N_A=1,
            N_B=1,
            N_C=1,
            fleet_utilization={"A": 1, "B": 1, "C": 1},
            fleet_availability={"A": 1, "B": 1, "C": 1},
            management_AB="separate",
            management_C="shared",
        ),
        energy=EnergyConfig(battery="inactive"),
        run=RunConfig(warm_up=0, observation_duration=3600, replication_count=1, seed=20261129),
    )


# --- The policies: names from the registry -------------------------------------------------------------------------

REFERENCE_SET = {
    "area_assignment": "AssignAtRetrievalStart",
    "storage": "RandomNearestSlot",
    "retrieval": "FifoPallet",
    "missions_ab": "OldestRequestNearestVehicle",
    "missions_c": "ByAssignmentNearestVehicle",
    "rest": "NearestParking",
    "traffic": "WaitOnly",
    "routing": "ShortestDistanceRouter",
}
"""The reference set: one registry name for each slot SR-01 needs; charging is left out because its battery is
inactive. ``AssignAtRetrievalStart`` gives an order its staging area when its retrieval must start, so that its pallets
wait in the rack until then; SR-01 as the companion lists it names ``AssignAtRelease``, which gives the area at the
order's release."""


def controller(**slots: object) -> PlantController:
    """The controller of the reference set; a slot given here replaces its name, by another name or an object."""
    return plant_controller(**(REFERENCE_SET | slots))


# --- The policy of your own -----------------------------------------------------------------------------------------


class LowestLevelPallet:
    """Retrieval: the available pallets of a SKU, the one on the lowest level first, ties by warehouse entry time, then
    by creation order. It reads only the view: ``stock`` (the pallets a mission may take), ``level_height`` of a rack
    slot, ``entered_at`` and ``ordinal`` of a pallet. Every answer is a pallet of ``view.stock(sku)``, given once, which
    is what the plant checks; the first is the one its missions slot takes unless that mission is refused for a reason
    of its own (a held aisle or row), when it takes the next."""

    def choose(self, view: PlantView, order: ShippingOrder, sku: SKU) -> list[Pallet]:
        def key(pallet: Pallet) -> tuple[float, float, int]:
            entered = view.entered_at(pallet)
            return (
                view.level_height(pallet.holder),
                float(pallet.created_at) if entered is None else entered,
                view.ordinal(pallet),
            )

        return sorted(view.stock(sku), key=key)


# --- The runs ---------------------------------------------------------------------------------------------------------


def run(
    config: PlantConfig, controller: PlantController, demand: DemandFactory | DemandTrace
) -> tuple[DemandTrace, dict[str, float], str]:
    """One run to the horizon: the demand trace of its orders, the plant's KPIs and what ended it."""
    plant = build_plant(plant_environment(config), config, controller=controller, demand=demand)
    collectors = plant.attach_kpis()
    try:
        plant.run()
        failure = "none"
    except RunFailure as error:
        failure = f"{error.kind} at t = {error.diagnosis.time:.1f} s"
    return plant.demand_trace, collectors.plant.scalars(), failure


def main() -> None:
    # The profiles are constructed and saved once. Three hours, not one: with five orders the stock of a SKU is a pallet
    # or two and no retrieval policy has a choice to make.
    config = prepare_demand(reference_plant()).config.replace("run.observation_duration", 10800)
    print("SR-01, retrieval by FifoPallet and by LowestLevelPallet, one demand")
    with tempfile.TemporaryDirectory() as directory:
        first, kpis, failure = run(config, controller(), builtin_demand())
        written = Path(directory) / "demand-trace.jsonl"
        first.write(written)
        print(f"First run, FifoPallet, built-in demand: {len(first.orders)} orders, failures: {failure}")

        replayed, other, failure = run(config, controller(retrieval=LowestLevelPallet()), DemandTrace.read(written))
        print(f"Second run, LowestLevelPallet, the trace replayed: {len(replayed.orders)} orders, failures: {failure}")
    print(f"Trace hash, first run:  {first.sha256}")
    print(f"Trace hash, second run: {replayed.sha256}")
    print(f"The two traces are equal: {first.sha256 == replayed.sha256}")

    print(f"{'KPI over the window':<34}{'FifoPallet':>14}{'LowestLevel':>14}")
    for name, label in (
        ("orders_due", "orders due"),
        ("orders_due_completed", "due orders completed"),
        ("lateness_mean", "mean lateness (s)"),
        ("a_missions", "A missions"),
        ("b_missions", "B missions"),
        ("c_missions", "C missions"),
        ("a_mission_time_mean", "A mission time, mean (s)"),
        ("b_mission_time_mean", "B mission time, mean (s)"),
        ("c_mission_time_mean", "C mission time, mean (s)"),
        ("b_loaded_distance_mean", "B loaded distance, mean (m)"),
        ("rack_occupancy_mean", "rack occupancy, mean (pallets)"),
    ):
        cells = [kpis.get(f"coordinator/{name}"), other.get(f"coordinator/{name}")]
        print(f"{label:<34}" + "".join(f"{'absent' if cell is None else format(cell, '.1f'):>14}" for cell in cells))


if __name__ == "__main__":
    main()
```

---

## Plant realistic

**File:** [`examples/plant_realistic.py`](https://github.com/dmezzogori/simulatte/blob/main/examples/plant_realistic.py)

A plant of a realistic size with drawn orders, whose docks and vehicles the sizer counts from target utilisations. Four production lines make pallets for 40 SKUs; fleet A (6 vehicles) stores them in a longitudinal rack block of 1,080 slots (4 x 9 modules of 3 places, two sides and 5 levels, so nine aisles); fleet B (8 vehicles) takes them into the 12 staging areas of 6 docks; fleet C (8 vehicles) loads them into the trucks. A truck of 33 pallets is ordered about every 12 minutes (exponential interarrival with a mean of 720 s), its appointment is 5 to 6 hours after the order and it has an hour to load (`loading_time_allowance`); every truck arrives exactly at its appointment (`arrival_deviation` is 0). The battery is active, 1 kWh at 0.0001 kWh per metre (10 km of travel) charged at 0.001 kWh/s, and the vehicles charge under `EnergyAware` by its registry name. Traffic is `StandardTrafficPolicy`, the policy the [plant guide](../guides/plant.md#traffic-policies-under-the-reference-policies) names for larger fleets and for fleets that charge. The network has 719 nodes. The other slots name the reference set's policies, with `AssignAtRetrievalStart` for area assignment (below); the reference set itself names `WaitOnly` and no charging policy, which this plant replaces by the two above.

**What it demonstrates:**

- **Drawn demand in its short form** --- `Profiles.automatic()` over 40 SKUs, `prepare_demand`, `builtin_demand()`
- **The sizer from target utilisations** --- the script gives the demand, the targets, `k` and the rack's shape; `size` counts the lines, the docks and the vehicles and sizes the rack, as described below
- **A rack that holds stock** --- `k` of 5 hours, far above the sizer's estimate, with `AssignAtRetrievalStart`
- **An active battery with a named charging policy** --- `EnergyAware` by its name, and the charges of each fleet
- **The KPIs of punctuality** --- orders due and completed, the late share, the mean lateness, the trucks' wait in the yard and the rack's occupancy
- **The sizer's warnings in full** --- the script prints the text of each warning, or that there is none

**Output:**

```
sizer: no warning
1080 rack slots, 4 lines, 6 docks, vehicles {'A': 6, 'B': 8, 'C': 8}
t = 39600 s; 18 orders due, 18 completed
late share 0.000, mean lateness 0 s
yard wait 56 s on average over 19 trucks
rack occupancy 566 pallets on average, 671 at most
fleet A: utilisation 0.57, 3 charges
fleet B: utilisation 0.54, 3 charges
fleet C: utilisation 0.45, 0 charges
```

The script observes 4 hours after a warm-up of 7 hours and takes about 27 s on an Apple M4 Pro (CPython 3.14.3 on macOS, arm64; load averages 1.82 at its start and 2.37 at its end, from other work). An order's appointment is 5 to 6 hours after it and its truck then has an hour to load, so an order issued at the start is due 6 to 7 hours later; a truck leaves once it is loaded (with `SEED = 1`, the first at 6.8 hours), and the window opens at 7 hours, once every deadline of the orders issued at the start has passed, rather than at 6 hours, among them. A KPI of a window in which no order due was completed, or no truck left the yard, is absent, and the script says so instead of printing a number. `HOURS = 24` observes a full day. The orders are drawn with the methods of `random.Random`, which are not guaranteed to give the same draws on another platform ([W91](../guides/plant.md#the-built-in-demand-generator)), so the counts and means it prints can differ on another machine; the sizer's line and the line of counts do not depend on the draws.

**How it is sized.** The script gives the demand, `k`, the target utilisations and the shape of the rack, and the sizer computes every count that the script does not give (`size`, S-01 to S-42; the plant guide's [sizing](../guides/plant.md#sizing)). The counts the script prints are the sizer's, so the method can be redone with another demand or other targets by changing the lines that hold them.

- *The targets.* This plant was first written with an order every 600 s, `k` of 4 hours and counts chosen by hand, 6, 8 and 8 vehicles and 6 docks. Their nominal utilisations there are 0.663, 0.591, 0.428 and 0.451; rounded up to the next multiple of 0.05 they are the targets 0.7, 0.6 and 0.45 for fleets A, B and C and 0.5 for the docks, for which the sizer gives those counts (other targets give them too: the step is taken from these). The script sets each of these targets one step of 0.05 lower, to 0.65, 0.55, 0.40 and 0.45, so that the plant has room above its demand, and gives an order every 720 s, so that the plant keeps about 20 vehicles: the sizer counts 6, 8 and 8 vehicles and 6 docks, at nominal utilisations of 0.59, 0.52, 0.38 and 0.38. A nominal utilisation grows in proportion to the orders, so fleet B, the first to reach its earlier target, reaches it with 16 % more orders (0.6 / 0.5185 = 1.16), fleets A and C with 19 % and the docks with 33 %. The lines' target is 0.85, the threshold of the sizer's warning: with the default of 1 the sizer counts 3 lines at a nominal 0.94 and warns (S-42); with 0.85 it counts 4, at 0.71, a value that counts the time a finished pallet waits for an A vehicle.
- *A rack of nine aisles.* `aspect_ratio=4` and `search_radius=0` make the sizer choose 4 x 9 modules (1,080 slots) instead of the 5 x 7 (1,050) that it chooses with its defaults and a radius of 1; the other counts are the same with either. The named missions policies keep one active mission per rack aisle, and the nominal utilisation of the aisles (S-41's `aisles`) is 0.66 with nine against 0.80 with seven. The choice comes from a measurement on an intermediate configuration of this example (an order every 600 s, `k` of 4 hours, the targets above, 7, 9 and 9 vehicles, 7 docks and the sizer's 5 x 7 rack, `aisles` 0.97) under `AssignAtRelease` with 10 % more orders (`benchmarks/plant_realistic_seeds.py --area-assignment AssignAtRelease --interarrival 540`, a day each on seeds 2001 to 2004): 79 of the 646 orders completed of the 658 due were late and 12 were not completed, while the lines waited for a pick-up 0.54 to 0.64 of the day and fleets A, B and C were busy 0.50 to 0.53, 0.64 to 0.70 and 0.54 to 0.59; with nine aisles, and 7, 10 and 10 vehicles, none was late. That is consistent with the aisles limiting the pick-ups, not a proof of it, since the vehicles changed too. At this demand, on seeds 2001 to 2005 under `AssignAtRelease`, no order was late with either rack, at the demand given or with 10 % more orders (624 and 689 orders due), and the lines waited for a pick-up 0.26 to 0.49 of the day with nine aisles against 0.33 to 0.62 with seven.
- *`k` of 5 hours.* The sizer's estimate of `k`, `k_reference`, is 1,957.6 s for this plant (the production of an order and its retrieval by fleet B, at nominal times); with a `k` near it the rack would hold little, since production would start barely in time for the retrieval. A larger `k` starts production earlier, so the pallets wait in the rack until the order's retrieval starts (W96). `k` must not exceed the least lead time (S-33, `L_min >= k`), so the lead time is 5 to 6 hours. The sizer sizes the rack for the stock that `k` implies: 33 / 720 = 0.0458 pallets/s x 18,000 s = 825 pallets, 1,032 slots at the target occupancy of 0.8, and 1,080 by the modules of 30 slots. With `k` left to the sizer, it iterates `k` to 1,663 s and sizes a rack of 2 x 2 modules, 120 slots: two aisles then carry every storage and retrieval, at a nominal 2.06, and the sizer warns of them.
- *No warning.* The script prints each of the sizer's warnings in full (its path, value, text and rule), or `sizer: no warning`; for this plant there is none: its largest nominal utilisations are the lines' 0.71 and the aisles' 0.66. The staging utilisation from the release (`staging`, 2.27 here) counts each area as held from the order's release, `k` before the appointment, and is not warned. Counted from the retrieval start (`staging_from_retrieval`) it is 0.30, a lower bound: it counts an area from the sizer's nominal `T_B`, 995.5 s, before the appointment, while `AssignAtRetrievalStart` gives an order its area 3,841.2 s before it (below), so the areas are held longer than that value says.
- *The reference set's area assignment.* The script names `AssignAtRetrievalStart` by its registry name, as the reference set does. It gives an order a staging area when the order's retrieval must start, two estimates of fleet B's work for that order before its appointment, `2 x T_B(q)` (`margin_factor` 1, W103), where `T_B(q)` assumes fleet B working for that order alone (1,920.6 s for an order of 33 pallets here, so 3,841.2 s); among the free areas it takes one of the dock with the least committed work (W111). `AssignAtRelease` gives the area at the release, `k` before the appointment, and takes the first free area. The factor and the dock rule were chosen on SR-04 (its warm-up and seven days a run) and on this plant (a day a run), each on seeds 5101 to 5110, and confirmed on seeds 5211 to 5220: on this plant, against `AssignAtRelease` on the same seeds, the mean yard wait differed by -12.9 s [-32.9, 7.1] and -32.5 s [-43.9, -21.1] (95 % intervals of the paired difference), and no order of the 1,241 and 1,195 due was late under either. Those seeds are not among the seeds measured below.

**Measured over ten seeds.** Seeds 3001 to 3010 (`SEED`), each observing a full day (`HOURS = 24`) after the warm-up of 7 hours, on the platform above, four runs at a time. None of them was used to size or tune the plant: its counts were tuned on seeds 2001 to 2005, and the area assignment's factor on the seeds above. The script as it stands ran on each seed, its area assignment the reference set's with the script's traffic and charging policies, and so did the same script with `AssignAtRelease` in the area assignment slot and the other slots unchanged, so each seed gives a pair. The difference is the script's figure minus `AssignAtRelease`'s, as a mean over the ten seeds with its 95 % t interval (`simulatte.statistics.paired`). In a checkout, [`benchmarks/plant_realistic_seeds.py`](https://github.com/dmezzogori/simulatte/blob/main/benchmarks/plant_realistic_seeds.py) runs the script itself on these seeds by default and writes a record a run with `--json`, and [`benchmarks/plant_realistic_compare.py`](https://github.com/dmezzogori/simulatte/blob/main/benchmarks/plant_realistic_compare.py) prints the table below from the two files:

```bash
uv run --all-extras python benchmarks/plant_realistic_seeds.py --json script.jsonl
uv run --all-extras python benchmarks/plant_realistic_seeds.py --area-assignment AssignAtRelease --json release.jsonl
uv run --all-extras python benchmarks/plant_realistic_compare.py release.jsonl script.jsonl \
  --labels '`AssignAtRelease`' "Reference set's area assignment (the script)"
```

A run of a day took 109 to 150 s there, and ten runs 6 minutes. The window is a day, so the charges are a day's.

| KPI | Reference set's area assignment (the script) | `AssignAtRelease` | Difference [95 % interval] |
|---|---|---|---|
| Orders due, completed | 1,169, 1,169 (109 to 129 due on a seed) | 1,169, 1,169 (109 to 129 due on a seed) | 0 (the same on every seed, no interval) |
| Late orders (difference: of the late share) | 0 on every seed | 0 on every seed | 0.0000 (the same on every seed, no interval) |
| Yard wait, mean | 41 s over 1,156 trucks; 1 to 74 s on a seed | 65 s over 1,160 trucks; 41 to 87 s on a seed | -23.7 s [-44.5, -3.0] |
| Yard wait, largest | 1,481 s; 100 to 1,481 s on a seed | 1,341 s; 629 to 1,341 s on a seed | -113 s [-394, 168] |
| Rack stock, mean (pallets) | 601; 554 to 661 on a seed | 421; 356 to 509 on a seed | +179 [170, 189] |
| Rack stock, largest (pallets) | 912; 763 to 912 on a seed | 852; 637 to 852 on a seed | +119 [93, 145] |
| Charges in the window, fleets A, B, C | 20.0, 29.4, 15.8 (19 to 22, 27 to 34, 13 to 17) | 18.0, 31.4, 16.4 (16 to 21, 28 to 34, 14 to 17) | +2.0 [1.0, 3.0], -2.0 [-3.1, -0.9], -0.6 [-1.1, -0.1] |
| Line idle (share of the window), lines L1, L2, L3, L4 | 0.34, 0.32, 0.31, 0.33 (0.23 to 0.43 on a line and seed) | 0.36, 0.35, 0.34, 0.36 (0.26 to 0.43 on a line and seed) | -0.018 [-0.034, -0.002], -0.029 [-0.045, -0.013], -0.031 [-0.063, 0.002], -0.030 [-0.053, -0.007] |
| Line's wait for a pick-up (share of the window), lines L1, L2, L3, L4 | 0.31, 0.34, 0.37, 0.37 (0.27 to 0.41 on a line and seed) | 0.28, 0.32, 0.34, 0.34 (0.26 to 0.40 on a line and seed) | +0.025 [0.010, 0.040], +0.025 [0.015, 0.035], +0.029 [0.006, 0.052], +0.033 [0.015, 0.052] |
| Utilisation, fleets A, B, C (least to largest of a seed) | 0.49 to 0.61, 0.50 to 0.62, 0.42 to 0.49 | 0.44 to 0.56, 0.52 to 0.60, 0.42 to 0.50 |  |

No run failed, and no order was late on any seed under either policy, so the late share is 0 in both columns. Every truck arrives exactly at its appointment (`arrival_deviation` is 0), so its wait in the yard is a wait from its appointment for its dock; under the script it was 41 s on average and reached 1,481 s on one seed. The script kept 179 more pallets in the rack on average than `AssignAtRelease` [170, 189], 601 pallets or 56 % of the 1,080 slots, which is the purpose of its area assignment: an order gets its area, and its pallets leave the rack, only when its retrieval must start; and its trucks waited 23.7 s less in the yard on average [-44.5, -3.0]. Its lines waited a little longer for a pick-up, 0.025 to 0.033 of the day more on each line, and were idle a little less (L3's interval reaches 0). By Little's law a pallet stays in the rack about 3.7 hours on average (601 pallets at the realised rate of 1,169 x 33 pallets in ten days, 0.0446 pallets/s). A line is idle while it is `free` (neither producing nor holding a finished pallet), and waits for a pick-up while a finished pallet stands on its stand for an A vehicle (W92). Ten seeds are a sample: a late order on another seed or on another platform is possible.

**With 10 % more orders.** The same ten seeds with an order about every 654.5 s (an exponential interarrival of mean 720 / 1.1 s, `--interarrival 654.5454545454545` added to both runs above), the plant as the script sizes it for 720 s (the sizer is not run again, so the counts, the rack and `k` are the script's), under both policies; a run took 119 to 172 s.

| KPI | Reference set's area assignment (the script) | `AssignAtRelease` | Difference [95 % interval] |
|---|---|---|---|
| Orders due, completed | 1,275, 1,275 (117 to 142 due on a seed) | 1,275, 1,275 (117 to 142 due on a seed) | 0 (the same on every seed, no interval) |
| Late orders (difference: of the late share) | 0 on every seed | 0 on every seed | 0.0000 (the same on every seed, no interval) |
| Yard wait, mean | 46 s over 1,263 trucks; 19 to 69 s on a seed | 59 s over 1,266 trucks; 34 to 90 s on a seed | -13.1 s [-28.0, 1.9] |
| Yard wait, largest | 1,073 s; 776 to 1,073 s on a seed | 1,374 s; 660 to 1,374 s on a seed | -110 s [-275, 55] |
| Rack stock, mean (pallets) | 648; 604 to 691 on a seed | 492; 428 to 568 on a seed | +156 [145, 168] |
| Rack stock, largest (pallets) | 913; 811 to 913 on a seed | 854; 711 to 854 on a seed | +91 [71, 112] |
| Charges in the window, fleets A, B, C | 22.3, 32.3, 17.2 (19 to 26, 29 to 36, 16 to 19) | 20.2, 33.4, 17.2 (17 to 24, 30 to 37, 17 to 19) | +2.1 [1.2, 3.0], -1.1 [-2.1, -0.1], +0.0 [-0.5, 0.5] |
| Line idle (share of the window), lines L1, L2, L3, L4 | 0.26, 0.24, 0.27, 0.23 (0.12 to 0.36 on a line and seed) | 0.30, 0.27, 0.26, 0.28 (0.11 to 0.38 on a line and seed) | -0.036 [-0.052, -0.021], -0.036 [-0.063, -0.009], +0.005 [-0.024, 0.033], -0.050 [-0.068, -0.031] |
| Line's wait for a pick-up (share of the window), lines L1, L2, L3, L4 | 0.35, 0.39, 0.40, 0.43 (0.30 to 0.48 on a line and seed) | 0.32, 0.36, 0.39, 0.38 (0.27 to 0.48 on a line and seed) | +0.027 [0.014, 0.040], +0.034 [0.016, 0.051], +0.012 [-0.003, 0.026], +0.050 [0.034, 0.067] |
| Utilisation, fleets A, B, C (least to largest of a seed) | 0.54 to 0.68, 0.55 to 0.66, 0.44 to 0.54 | 0.49 to 0.65, 0.54 to 0.67, 0.44 to 0.54 |  |

With 10 % more orders no order was late on any of the ten seeds under either policy. Under the script the lines were idle less (0.23 to 0.27 of the day on average, against 0.31 to 0.34 at the demand given) and waited longer for a pick-up (0.35 to 0.43 against 0.31 to 0.37), the rack held more, and the yard wait changed little; its shorter yard wait than `AssignAtRelease`'s is not established at this demand (the interval reaches above 0).

**Run it:**

```bash
uv run python examples/plant_realistic.py
```

The block below is the script as it stands. It has no Run button: its run takes about 27 s here and longer in the browser.

```python
"""A realistic plant sized from target utilisations: 1,080 rack slots, 22 vehicles, trucks of 33 pallets."""

from simulatte.intralogistics.plant import (
    DemandConfig,
    DemandSummary,
    Dist,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    ProductionConfig,
    Profiles,
    RunConfig,
    Targets,
    VehicleConfig,
    WarehouseConfig,
    build_plant,
    builtin_demand,
    demand_shares,
    plant_controller,
    plant_environment,
    prepare_demand,
    size,
)

HOURS = 4  # the hours observed after the warm-up of 7 h; HOURS = 24 is a full day
SEED = 1

# How the plant is sized. The demand is given (below), and the sizer computes every count that is not given from
# target utilisations: 0.65, 0.55 and 0.40 for fleets A, B and C and 0.45 for the docks, each one step of 0.05 below
# 0.7, 0.6, 0.45 and 0.5, so that the plant has room above its demand. Those are the nominal utilisations of the counts
# once chosen by hand for this plant at an order every 600 s (6, 8 and 8 vehicles and 6 docks: 0.663, 0.591, 0.428 and
# 0.451), each rounded up to the next multiple of 0.05; the sizer gives those counts for them. The lines' target is
# 0.85, the threshold of the sizer's warning (S-42): with the default of 1 the sizer counts 3 lines at a nominal 0.94.
FLEET_TARGETS = {"A": 0.65, "B": 0.55, "C": 0.40}
DOCK_TARGET = 0.45
LINE_TARGET = 0.85

# Vehicles of 1 m/s; fleets A and B lift and lower at 0.5 m/s, fleet C works on the floor.
motion = dict(v_loaded=1, v_unloaded=1, acceleration=0.5, deceleration=0.5, t_pickup_base=4, t_dropoff_base=4)
lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)

config = PlantConfig(
    # 40 SKUs; a truck of 33 pallets about every 12 minutes, due 5 to 6 hours after its order, with an hour to load.
    demand=DemandConfig(
        sku_count=40,
        Q=33,
        composition=Profiles.automatic(),
        order_interarrival_time=Dist.exponential(720),
        order_lead_time=Dist.uniform(5 * 3600, 6 * 3600),
        arrival_deviation=Dist.constant(0),
        loading_time_allowance=3600,
    ),
    # A pallet every 30 s on a line. k is given: production starts 5 h before the appointment, so that the pallets wait
    # in the rack, and the sizer sizes the rack for the stock k holds, about 1,000 slots; k may not exceed the least
    # lead time (S-33). Left to the sizer, k is 28 min and the rack 120 slots in two aisles, which carry every storage
    # and retrieval (a nominal utilisation of 2.06).
    production=ProductionConfig(pallet_production_time=30, k=5 * 3600, line_utilization=LINE_TARGET),
    # The lines, the docks and the vehicles are counted by the sizer against the targets above.
    docks=DockConfig(dock_utilization=DOCK_TARGET),
    # Nine aisles: an aspect ratio of 4 and a search radius of 0 make the sizer choose 4 x 9 modules (1,080 slots)
    # rather than 5 x 7 (1,050). The named policies keep one active mission per rack aisle, so the aisles' nominal
    # utilisation (S-41's aisles) is kept well below 1: 0.66 with nine aisles, 0.80 with seven.
    warehouse=WarehouseConfig(
        warehouse_layout="longitudinal", rack_span_positions=3, n_levels=5, aspect_ratio=4, search_radius=0
    ),
    network=NetworkConfig(),
    fleets=FleetsConfig(
        A=VehicleConfig(**motion, **lift),
        B=VehicleConfig(**motion, **lift),
        C=VehicleConfig(**motion),
        fleet_utilization=FLEET_TARGETS,
        management_AB="separate",
        management_C="shared",
    ),
    # 1 kWh at 0.0001 kWh per metre is 10 km of travel; a charge from empty takes 1,000 s.
    energy=EnergyConfig(battery="active", E_max=1, consumption_by_meter=0.0001, charging_rate=0.001),
    # A warm-up of 7 h: an order's appointment is 5 to 6 h after it and its truck then has an hour to load, so an order
    # issued at the start is due 6 to 7 h later; the window opens at 7 h, once every deadline of those orders has
    # passed, rather than at 6 h, among them.
    run=RunConfig(warm_up=7 * 3600, observation_duration=HOURS * 3600, seed=SEED),
)

# The profiles of the demand, then the sizer: it computes what is not given, the counts and the rack.
config = prepare_demand(config).config
report = size(
    DemandSummary.from_config(config, pallet_shares=demand_shares(config)), Targets.from_config(config), config
)
if not report.warnings:
    print("sizer: no warning")
for warning in report.warnings:  # each warning in full: its path, value, text and rule
    print(f"sizer, {warning}")
config = report.config

# Policies by registry name: the reference set's for area assignment, storage, retrieval, the missions, rest and
# routing; StandardTrafficPolicy and EnergyAware where the reference set names WaitOnly and no charging, for 22
# vehicles with an active battery. An order's retrieval starts 2 x T_B(q) before its appointment, two estimates of it,
# in an area of the dock with the least committed work; the fleets charge by need.
controller = plant_controller(
    area_assignment="AssignAtRetrievalStart",
    storage="RandomNearestSlot",
    retrieval="FifoPallet",
    missions_ab="OldestRequestNearestVehicle",
    missions_c="ByAssignmentNearestVehicle",
    rest="NearestParking",
    charging="EnergyAware",
    traffic="StandardTrafficPolicy",
    routing="ShortestDistanceRouter",
)
env = plant_environment(config)
plant = build_plant(env, config, controller=controller, demand=builtin_demand())
collectors = plant.attach_kpis()
plant.run()

vehicles = {key: len(fleet.vehicles) for key, fleet in plant.fleets.items()}
print(f"{plant.geometry.capacity} rack slots, {len(plant.lines)} lines, {len(plant.docks)} docks, vehicles {vehicles}")
kpis = {name.split("/")[1]: value for name, value in collectors.plant.scalars().items()}
print(f"t = {env.now:.0f} s; {kpis['orders_due']:.0f} orders due, {kpis['orders_due_completed']:.0f} completed")
if kpis.get("late_share") is None:  # absent when no order due in the window was completed
    print("late share: no order due in the window was completed")
else:
    print(f"late share {kpis['late_share']:.3f}, mean lateness {kpis['lateness_mean']:.0f} s")
if kpis.get("yard_wait_mean") is None:  # absent when no truck left the yard in the window
    print("yard wait: no truck left the yard in the window")
else:
    print(f"yard wait {kpis['yard_wait_mean']:.0f} s on average over {kpis['yard_wait_count']:.0f} trucks")
print(f"rack occupancy {kpis['rack_occupancy_mean']:.0f} pallets on average, {kpis['rack_occupancy_max']:.0f} at most")
for key, fleet in collectors.fleets.items():
    own = {name.split("/")[1]: value for name, value in fleet.scalars().items()}
    print(f"fleet {key}: utilisation {own['utilization']:.2f}, {own['charges']:.0f} charges")
```

**Record it for Studio.** The script records no trace. As in the [mini example](#plant-mini), three lines record the run: a `TraceRecorder` on the environment before `build_plant`, `env.close()` after the run, and the viewer on the file it writes. The block below replaces the script's four lines from `env = plant_environment(config)` to `plant.run()`, with the import at the top of the script.

```python
from simulatte import TraceRecorder

env = plant_environment(config)
TraceRecorder(env, "plant_realistic.simtrace", level="full")  # before the build, to record the whole run
plant = build_plant(env, config, controller=controller, demand=builtin_demand())
collectors = plant.attach_kpis()
plant.run()
env.close()  # the trace file is complete only after this
```

```bash
uv run simulatte view plant_realistic.simtrace
```

The viewer needs the `studio` extra. With `HOURS = 4` and `SEED = 1`, the recorded run took 36.5 s here and wrote a trace of 28.2 MB, which `Trace.verify()` and `Trace.check()` accept; a trace grows with `HOURS`.

---

## Feature progression

| Concept | Simple | Intermediate | Advanced | Traffic | Components | Plant |
|---------|--------|--------------|---------|---------|------------|-------|
| Graph construction | `build_simple_system()` | Manual `Node`/`Arc`/`LayoutGraph` | Manual, 16 nodes | Manual, 13 nodes, one-way loops and a siding | Manual, 54 nodes, one-way roads, lay-bys and two-way rows | Generated from the configuration, 124 nodes, two-lane backbones |
| Buffers | 2 (a source and a sink) | 2 | 4 | 4 (a source and a sink per store) | None: a stand, a rack, a staging area and a truck take their place | None: lines with stands, a rack, two staging areas, a dock |
| SKUs | 1 | 3 (varied weight/volume) | 5 | 1 | 1 | 2 |
| Fleet size | 2 | 3 | 5 | 3 | 3 fleets of 2 | 3 fleets of 1 |
| Dispatch slot | `NearestIdle` (default of the builder) | `NearestIdle` | `RoundRobin` | `NearestIdle` | One slot of its own for each fleet | None: slots of the plant (area assignment, storage, retrieval, missions A and B, missions C) |
| Rest slot | `StayInPlace` (default of the builder) | `NearestParking` | `NearestParking` | `NearestParking`, in the siding | `NearestParking`, in a lay-by | `NearestParking` |
| Charging slot | `ThresholdThenFull(0.6)` (default of the builder) | None | `ThresholdThenFull(0.2)` | None | `ThresholdThenFull(0.3)` | `ThresholdThenFull` only with an active battery (inactive here) |
| Battery | 100 units, a charging station | Not a concern | Realistic drain + `ChargingStation` | Not a concern | 1000 units, a charging station for each fleet | Inactive |
| Speed profile | Default | Basic `TrapezoidalProfile` | With battery/load degradation | `TrapezoidalProfile` without battery degradation | `TrapezoidalProfile` without battery degradation | Trapezoidal: 1 m/s, 0.5 m/s² (lift 0.5 m/s) |
| Replenishment | None | None | A process of the example that opens requests | None | A process of the example puts a pallet on the stand | Production lines, one batch for each order and SKU |
| KPIs | None | None | `FleetKPIs` | `TrafficKPIs` | None: counts of concluded missions | `PlantKPIs` (and `FleetKPIs`, `TrafficKPIs`) |
| Time-series | None | 2 plots | 4 plots | None | None | None |
| Order flow | All at once | Staggered batches | Continuous random arrivals | Every 30 s, alternating directions | A pallet every 30 s while the stand is free | Five orders, one every 600 s, as a demand trace |
| Due dates | None | None | Random due dates | None | None | Appointment and deadline of each order |
| Simulation duration | 2 min | 2 hours | 8 hours (full shift) | Until the last order is delivered (~15 min) | 1 hour | 1 hour |
| Traffic control | Free flow | Free flow | Free flow | `ReservationController` + `FastestRouter` | `ReservationController` + `WaitOnly` | `ReservationController` + `WaitOnly` |

The first two plant examples after `plant_warehouse.py`, `plant_reference.py` and `plant_user_policy.py`, build the same plant as its Plant column, with twelve SKUs and orders drawn by the built-in generator (an order about every 600 s, `Q` of 6) instead of five listed ones, the named reference policies in every slot but the retrieval slot of the second (a policy of your own), and the KPIs of `PlantKPIs`. `plant_mini.py` is the same plant with SR-01's own orders (4 pallets of S1 and 2 of S2, every 900 s) and the named policies, and `plant_realistic.py` is a larger plant of its own, which the table does not describe.
