# Intralogistics examples

Five complete models, each a script you can read, run and change. This page says what each one shows, so that
you can pick the one nearest to what you want to build. Each example has a page with its map, what to look at, its
output and the whole script, which also runs in your browser.

Read the [tutorial](../tutorial/network-and-buffers.md) first if you have not built a model yet: the examples
are larger and explain less.

| Example | Network | Vehicles | What it shows |
|---|---|---|---|
| [Simple](simple.md) | 5 nodes, from the builder | 2 | `build_simple_system`, transport requests, reading missions |
| [Intermediate](intermediate.md) | 10 nodes | 3 | a network written by hand, three SKUs, parking, orders in batches, plots |
| [Advanced](advanced.md) | 16 nodes | 5 | four buffers, batteries and charging, a replenishment process, `FleetKPIs`, plots |
| [Traffic](traffic.md) | 13 nodes | 3 | `ReservationController`, a passing place, `FastestRouter`, `TrafficKPIs` |
| [Components](components.md) | 54 nodes | 6, in three fleets | a stand, a rack, a staging area and a dock with trucks; dispatch slots written for them |

## What each example uses

| | Simple | Intermediate | Advanced | Traffic | Components |
|---|---|---|---|---|---|
| Dispatch slot | `NearestIdle` | `NearestIdle` | `RoundRobin` | `NearestIdle` | one written for each fleet |
| Rest slot | `StayInPlace` | `NearestParking` | `NearestParking` | `NearestParking` | `NearestParking` |
| Charging slot | `ThresholdThenFull(0.6)` | none | `ThresholdThenFull(0.2)` | none | `ThresholdThenFull(0.3)` |
| Traffic control | free flow | free flow | free flow | `ReservationController` | `ReservationController` with `WaitOnly` |
| Demand | four requests at the start | three batches of orders | orders at random intervals | a request every 30 s | a pallet every 30 s, a truck every 600 s |
| Simulated time | 2 minutes | 2 hours | 8 hours | until the last delivery, 15 minutes | 1 hour |

## Run an example

The scripts are in [`examples/`](https://github.com/dmezzogori/simulatte/tree/main/examples) of the repository.
In a checkout, run one from the repository's root:

```bash
uv run python examples/intralogistics_simple.py
```

With Simulatte installed in a project of your own, copy the script from its page and run it with
`python <name>.py`. The intermediate and the advanced examples draw plots, which need the `plot` extra
([Installation](../../introduction/installation.md)).

The examples of the plant warehouse are in the [plant warehouse section](../../plant/index.md).
