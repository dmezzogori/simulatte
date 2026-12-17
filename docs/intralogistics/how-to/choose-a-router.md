# Choose a router

This how-to chooses how the vehicles of a fleet find their routes: by distance, by time, or around congestion.
After it you can give a fleet the router that fits your network and read which route a vehicle took.

You should have a model with a fleet, as after [step 2 of the tutorial](../tutorial/fleet-and-dispatch.md).

## 1. Pick a router

A router answers one question: the route from one node to another for a vehicle, and its cost.

| Router | Minimises | Use it when |
|---|---|---|
| `ShortestDistanceRouter()`, the default | the length of the route | arcs have one speed, or distance is what you count |
| `FastestRouter()` | the travel time of the vehicle that asks | arcs have speed limits, or vehicles slow down in turns or with their load |
| `CongestionAwareRouter()` | time, plus a penalty for the stretches that are held now | traffic is dense and there are alternative routes |

`FastestRouter` uses the vehicle's own speed, with its load and battery level, and each arc's `speed_limit`.

`CongestionAwareRouter` is a heuristic: it steers a route away from what is busy at the instant it is asked, so
its route is a good one and not always the best. It needs `ReservationController`; under free flow nothing is
held and it routes as its base router does. `CongestionAwareRouter(base=ShortestDistanceRouter())` penalises
distance and not time.

## 2. Give it to the fleet

```python
fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=agvs, router=FastestRouter())
```

Each fleet has its own router. The router also ranks the candidates of the stock slots: with `FastestRouter`,
`NearestIdle` takes the vehicle that arrives soonest, not the one with the shortest way.

!!! warning "A cost means something only within one router"
    `ShortestDistanceRouter` costs a route in metres and `FastestRouter` in seconds. Do not compare the costs
    of two routers, or a cost with a number of your own.

## 3. See which route was taken

Every route a vehicle takes is an `agv.routed` event with the nodes, the cost and a reason. Subscribe to
`AgvRouted`, as the program below does, or select the vehicle in
[Studio](../../studio/reading-the-map.md#selecting), which draws its route on the map.

## The complete program

The straight way from `A` to `B` is 40 m through a zone limited to 0.5 m/s. The way round by `N` is 50 m at the
vehicle's 2 m/s. The program carries one pallet under each router.

```mermaid
graph LR
    A -- "20 m, 0.5 m/s" --- M -- "20 m, 0.5 m/s" --- B
    A -- "25 m" --- N -- "25 m" --- B
```

```python { .run }
from simulatte import Environment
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
    NearestIdle,
    Node,
    ShortestDistanceRouter,
    SKU,
    TrapezoidalProfile,
)
from simulatte.intralogistics.events import AgvRouted
from simulatte.layout import Explicit


def run(router):
    env = Environment(seed=7)
    a, m, b, n = Node("A", 0, 0), Node("M", 20, 0), Node("B", 40, 0), Node("N", 20, 15)
    arcs = [
        Arc(a, m, speed_limit=0.5),  # the straight way: 40 m through a slow zone
        Arc(m, b, speed_limit=0.5),
        Arc(a, n),  # the way round: 50 m at full speed
        Arc(n, b),
    ]
    env.layout.set_network(Explicit(LayoutGraph([a, m, b, n], arcs)))
    box = SKU("box", weight=10.0, volume=0.1)
    store = Buffer(env=env, name="Store", node=env.layout.node("A"), capacity=2, source=[box])
    line = Buffer(env=env, name="Line", node=env.layout.node("B"), capacity=2, sink=True)
    profile = TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0)
    cart = AGVType(name="cart", speed_profile=profile, battery_capacity=None)
    agv = AGV(env=env, agv_type=cart, initial_node=env.layout.node("A"))
    fleet = Fleet(env=env, graph=env.layout.graph(), vehicles=[agv], router=router)  # the router of the fleet
    coordinator = Coordinator(env=env, fleets=[fleet], controller=Controller(dispatch=NearestIdle()))
    routes = []
    env.bus.subscribe(routes.append, (AgvRouted,))
    request = coordinator.request(store.available(box), line)
    env.run()
    loaded = routes[-1]  # the route of the loaded travel, from A to B
    print(
        f"{type(router).__name__}: {' > '.join(loaded.nodes)}, cost {loaded.cost:.1f}, delivered at {request.mission.dropped_off_at:.1f} s"
    )


run(ShortestDistanceRouter())
run(FastestRouter())
```

```text
ShortestDistanceRouter: A > M > B, cost 40.0, delivered at 80.5 s
FastestRouter: A > N > B, cost 25.0, delivered at 27.0 s
```

The shortest route costs 40.0, in metres, and delivers at 80.5 s. The fastest costs 25.0, in seconds, and
delivers at 27.0 s: the cost leaves out the acceleration at the start and the braking at the end.

[Routers](../reference/routing.md) gives each router's arguments and cost in full, and
[A router of your own](../reference/routing.md#a-router-of-your-own) says what one must do.
