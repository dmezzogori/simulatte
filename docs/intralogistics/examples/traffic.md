# Traffic: a two-way corridor with a passing place

Three vehicles carry crates in both directions along a corridor with no room to pass, under `ReservationController`. Read
it to see a layout designed for two-way traffic, waits, and deadlocks that the traffic policy resolves.

You should know what traffic control is, as after [step 6 of the tutorial](../tutorial/traffic-control.md).

![The map of the model: a corridor between two diamond-shaped loops at the bays West and East, with a siding and its parking area in the middle; one vehicle, amber with a dashed ring, waits at the left end of the siding for a vehicle that comes toward it, and the floor the vehicles hold is tinted blue](../../assets/intralogistics/example-traffic.png)

<!-- The harness shot `corridor-symbol` (node studio/harness/render.mjs): the fixture corridor-wait of studio/fixtures/map, a frame of examples/intralogistics_traffic.py recorded with seed 19, at t = 128 s. -->

## The model

Each bay has a source buffer and a sink buffer, and a request every 30 s moves a crate from one bay to the
other, in alternate directions.

The layout is made for this traffic:

- **A one-way loop at each bay**, so that vehicles never meet head-on where they are served.
- **A corridor with no room to pass** on each side. Vehicles in it all travel one way, and a vehicle going the other way
  waits before its end.
- **A siding in the middle**, between `C` and `D`: a second way where two vehicles pass. It is also the parking
  area. Its speed limit is 1 m/s, so `FastestRouter` prefers the main way.

## What to look at

- **`AGVType(length=1.2, min_gap=0.3)`**: the length that traffic control requires.
- **`ReservationController`** is made once and given to the fleet with `traffic_controller=`.
- **`FastestRouter`** ranks routes, vehicles and parking by travel time.
- **`TrafficKPIs`** counts the waits, the deadlocks and how they ended.
- **`env.run()`** has no horizon: the run ends when the last crate is delivered and every vehicle is parked.

## The output

```text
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

All twelve orders are delivered. The 20 waits are mostly vehicles queuing for a corridor that oncoming traffic
holds, or for a bay.

The four deadlocks are head-on meetings on the main way between `C` and `D`: one vehicle at `C` needs `D` and
the corridor beyond it, and one at `D` needs `C`. The default traffic policy resolves each: one vehicle steps
aside into the siding, the other passes, and the first goes on.

## The script

```bash
uv run python examples/intralogistics_traffic.py
```

```python { .run }
"""Traffic control on a two-way corridor with a passing place.

Two bays at the ends of a corridor with no room to pass exchange crates in both directions; each bay holds a source
buffer and a sink buffer. Each bay sits on a one-way loop, so a vehicle never meets another head-on at a bay. In the
middle of the corridor a siding (``C - S - D``) is the passing place, and its node ``S`` is the parking area::

                        S (parking, 3 slots)
                       / \\
    W loop -- J1 -- M1 -- C ----- D -- M2 -- J2 -- E loop

A ``ReservationController`` grants every move as a claim on nodes, segments and corridors, so two vehicles never
share a segment in opposite directions. ``FastestRouter`` ranks routes by travel time: the main way ``C - D`` is faster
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
    with Environment(seed=19) as env:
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
            # the siding: the passing place, slower than the main way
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

[Design the layout](../how-to/enable-traffic-control.md#5-design-the-layout) gives the rules of layout this
example follows.
