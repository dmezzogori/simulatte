# Release: triggers and starvation avoidance

This gallery runs two minimal release rules against a shop with no pool: one releases a job when its first
machine is idle, the other empties the pool on a clock. After it you know the parts a release rule is made of
and what the moment of release does.

You need the [Production control](../guides/production-planning.md) overview. The program runs in your browser:
press **Run**.

## The parts

A release rule is a function that releases jobs, and something that calls it:

| Called by | When |
|---|---|
| `psp.on_arrival(f)` | a job enters the pool |
| `shop_floor.on_processing_end(f)` | a machine finishes an operation |
| `periodic_trigger(psp, interval, f)` | every `interval` time units |

The two rules of the program:

- **Starvation-only**, `build_starvation_avoidance_system`: an arriving job is released if its first machine is
  idle, and a machine that becomes idle takes a job from the pool.
- **Periodic-release**: `periodic_trigger` calls a function that releases the whole pool every ten time units.

[Writing a release rule](../production/reference.md#writing-a-release-rule) lists what a rule can call.

## The program

```python { .run }
"""Release triggers and starvation avoidance.

Exercises the periodic_trigger primitive directly (in the Periodic-release
system) and contrasts a starvation-avoidance pull — built via the callback API
(psp.on_arrival / shop_floor.on_processing_end) — and a periodic-release pull
against the immediate-release baseline:

  - Immediate        : push baseline (no PSP).
  - Starvation-only  : release only when a job's first server is idle.
  - Periodic-release : release the whole pool every fixed interval.

Run: uv run python examples/gallery_release_triggers.py
"""

from __future__ import annotations

from simulatte.builders import (
    build_immediate_release_system,
    build_starvation_avoidance_system,
)
from simulatte.distributions import Exponential, TruncatedErlang, Uniform, pure_job_shop_routing
from simulatte.environment import Environment
from simulatte.policies.triggers import periodic_trigger
from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.scenario import Scenario
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor
from simulatte.typing import BuiltSystem

SEED = 42
HORIZON = 800.0
N_SERVERS = 6
# Derive the arrival rate from the same Scenario the builder rows use, so all
# three compared systems share one rate and the comparison can never drift.
ARRIVAL_RATE = Scenario().resolved_arrival_rate()
SERVICE_RATE = 2.0


def build_periodic_release(env: Environment, interval: float = 10.0):
    """A custom pull system: release the entire pool every `interval` units.

    Its entities carry the builders' ids (``wc-<i>``, ``shopfloor``, ``psp``,
    ``router``), so its random streams, which are named after those ids, draw
    the same arrivals and service times as the builder rows.
    """
    shop_floor = ShopFloor(env=env, name="shopfloor")
    servers = tuple(Server(env=env, capacity=1, shopfloor=shop_floor, name=f"wc-{i}") for i in range(N_SERVERS))
    psp = PreShopPool(env=env, shopfloor=shop_floor, name="psp")
    router = Router(
        env=env,
        name="router",
        shopfloor=shop_floor,
        servers=servers,
        psp=psp,
        inter_arrival_distribution=Exponential(ARRIVAL_RATE),
        sku_distributions={"F1": 1},
        sku_routings={"F1": pure_job_shop_routing(servers)},
        sku_service_times={"F1": {s: TruncatedErlang(rate=SERVICE_RATE, shape=2, max_value=4.0) for s in servers}},
        due_date_offset_distribution={"F1": Uniform(30, 45)},
    )

    def release_all(pool: PreShopPool) -> None:
        for job in list(pool.jobs):
            pool.release(job)

    env.process(periodic_trigger(psp, interval, release_all))
    return BuiltSystem(psp=psp, servers=servers, shop_floor=shop_floor, router=router, policy=None)


def run_system(builder) -> tuple[int, float, float, float]:
    with Environment(seed=SEED) as env:
        _psp, _servers, shop_floor, _router, _policy = builder(env)
        env.run(until=HORIZON)
        done = shop_floor.jobs_done
        n = len(done)
        avg_tis = shop_floor.average_time_in_system
        tardiness = [max(0.0, j.lateness) for j in done]
        mean_tard = sum(tardiness) / n if n else 0.0
        pct_tardy = 100.0 * sum(1 for t in tardiness if t > 0) / n if n else 0.0
        return n, avg_tis, mean_tard, pct_tardy


SYSTEMS = {
    "Immediate": lambda env: build_immediate_release_system(env=env),
    "Starvation-only": lambda env: build_starvation_avoidance_system(env=env),
    "Periodic-release": build_periodic_release,
}


def main() -> None:
    print("Release triggers & starvation avoidance (seed=42)")
    print(f"{'System':<18}{'Done':>6}{'AvgTIS':>9}{'MeanTard':>10}{'%Tardy':>8}")
    for name, builder in SYSTEMS.items():
        n, tis, mt, pt = run_system(builder)
        print(f"{name:<18}{n:>6}{tis:>9.2f}{mt:>10.2f}{pt:>7.1f}%")


if __name__ == "__main__":
    main()
```

On your machine, from a checkout of the repository:

```bash
uv run python examples/gallery_release_triggers.py
```

## Output

```text
Release triggers & starvation avoidance (seed=42)
System              Done   AvgTIS  MeanTard  %Tardy
Immediate           1162    18.69      0.52    8.1%
Starvation-only     1161    10.72      0.59    6.8%
Periodic-release    1154    19.19      1.18   15.7%
```

## Reading the output

`AvgTIS` is the mean time on the shop floor, `MeanTard` the mean tardiness and `%Tardy` the share of jobs
completed after their due date. The three runs have the same arrivals, processing times and due dates, so the
differences come from the moment of release.

- **Starvation-only shortens the time on the floor**, from 18.69 to 10.72, and leaves tardiness close to that of
  the shop with no pool. The time on the floor leaves out the wait in the pool; tardiness counts it.
- **Periodic-release is the worst of the three**: 15.7 % of jobs tardy. Jobs that arrive between two checks
  wait, and then enter the floor together.

Both rules are minimal on purpose. The library's policies call rules that look at the load or at the number of
jobs from the same three places.
