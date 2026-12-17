# Simple: a system from the builder

The smallest complete model: `build_simple_system` builds two buffers, two vehicles, a parking area, a charging
station and a coordinator on a line of 20 m, and the script carries four pallets across it. Read it to see how
requests become missions and how to read what happened.

You need nothing but Simulatte [installed](../../introduction/installation.md). The
[overview](../index.md#a-first-model) runs a shorter version of the same model.

![The map of the model: a straight line of 20 m from the buffer WH-A on the left to the buffer WH-B on the right, with a parking area and a charging station on it and two vehicles carrying a pallet each](../../assets/intralogistics/example-simple.png)

<!-- The harness shot `simple-fit` (node studio/harness/render.mjs): the fixture simple-moving of studio/fixtures/map, a frame of examples/intralogistics_simple.py recorded with seed 0, at t = 12 s. -->

## The model

`WH-A` is an endless source of pallets at one end of the line, and `WH-B` an endless sink at the other. The two
vehicles start in the parking area at `N1`; the charging station is at `N2`. The controller is the builder's
default: `NearestIdle` dispatches, `StayInPlace` leaves idle vehicles where they are, and
`ThresholdThenFull(threshold=0.6)` charges.

## What to look at

- **`system.transfer(sku)`** opens a transport request from the source to the sink, and returns it.
- **`request.mission`** is the mission the request was given to. Its `state`, `confirmed_at`, `picked_up_at`,
  `dropped_off_at` and `agv` say what happened.
- **`agv.utilization()`** and **`agv.battery_level_now()`** read a vehicle after the run.

## The output

```text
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

The two vehicles take two transfers each. After its second mission each is at 25 % of its battery, under the
threshold, and goes to charge: the run ends at 120 s while both are charging at `N2`.

## The script

```bash
uv run python examples/intralogistics_simple.py
```

```python { .run }
from __future__ import annotations

import math

from simulatte.environment import Environment
from simulatte.intralogistics import SKU, MissionState
from simulatte.intralogistics.builders import build_simple_system


def fmt_time(value: float | None) -> str:
    return "-" if value is None else f"{value:6.1f}"


def main() -> None:
    with Environment(seed=0) as env:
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
