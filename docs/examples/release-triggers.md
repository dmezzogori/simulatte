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

- **The starvation rule**, `build_starvation_avoidance_system`: an arriving job is released if its first machine
  is idle, and a machine that becomes idle takes a job from the pool.
- **The periodic rule**, `build_periodic_release_system` in the program: `periodic_trigger` calls a function that
  releases the whole pool every ten time units.

[Writing a release rule](../production/reference.md#writing-a-release-rule) lists what a rule can call.

## The program

```python { .run }
"""Two minimal release rules compared with a shop with no pool, on one seed.

The starvation rule releases a job when its first machine is idle; a builder of the library makes its shop.
The periodic rule releases the whole pool every ten time units; this script builds its shop by hand and
starts the rule with periodic_trigger.

Run: python gallery_release_triggers.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_immediate_release_system, build_starvation_avoidance_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.distributions import Exponential, TruncatedErlang, Uniform, pure_job_shop_routing
from simulatte.policies.triggers import periodic_trigger
from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.scenario import Scenario
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor
from simulatte.typing import BuiltSystem

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0
N_MACHINES = 6
# The arrival rate of the default scenario, which the two builders use.
ARRIVAL_RATE = Scenario().resolved_arrival_rate()


def build_periodic_release_system(env: Environment, interval: float = 10.0) -> BuiltSystem:
    """Build the default shop with a pool that is emptied every `interval` time units.

    The machines, the shop floor, the pool and the router have the names the builders give them. The random
    streams are named after those names, so this shop draws the same jobs as the two built by the library.
    """
    shop_floor = ShopFloor(env=env, name="shopfloor")
    machines = tuple(Server(env=env, capacity=1, shopfloor=shop_floor, name=f"wc-{i}") for i in range(N_MACHINES))
    pool = PreShopPool(env=env, shopfloor=shop_floor, name="psp")
    router = Router(
        env=env,
        name="router",
        shopfloor=shop_floor,
        servers=machines,
        psp=pool,
        inter_arrival_distribution=Exponential(ARRIVAL_RATE),
        sku_distributions={"F1": 1},
        sku_routings={"F1": pure_job_shop_routing(machines)},
        sku_service_times={"F1": {m: TruncatedErlang(rate=2.0, shape=2, max_value=4.0) for m in machines}},
        due_date_offset_distribution={"F1": Uniform(30, 45)},
    )

    def release_all(pool: PreShopPool) -> None:
        for job in list(pool.jobs):
            pool.release(job)

    env.process(periodic_trigger(pool, interval, release_all))
    return BuiltSystem(psp=pool, servers=machines, shop_floor=shop_floor, router=router, policy=None)


SYSTEMS = {
    "immediate": build_immediate_release_system,
    "starvation": build_starvation_avoidance_system,
    "periodic": build_periodic_release_system,
}


def run(build) -> dict[str, float]:
    """Run the default shop under one rule and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build(env=env)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'rule':<12}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}{'throughput':>12}")
    for name, build in SYSTEMS.items():
        k = run(build)
        print(
            f"{name:<12}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}{k['throughput']:>12.3f}"
        )


if __name__ == "__main__":
    main()
```

To run it on your machine, download the script into your project:

```bash
curl -O https://raw.githubusercontent.com/dmezzogori/simulatte/main/examples/gallery_release_triggers.py
python gallery_release_triggers.py
```

## Output

```text
rule         makespan   tardy  tardiness  jobs on floor  throughput
immediate       17.79    6.3%       0.38          26.10       1.503
starvation      17.07    7.0%       0.62          16.01       1.492
periodic        23.51   13.9%       0.98          27.50       1.501
```

## Reading the output

The columns are KPIs of `ShopFloorKPIs`, measured after a warm-up of 200 time units. `makespan` is the mean
time from a job's arrival to its completion, `tardy` the share of jobs completed after their due date, and
`tardiness` the mean delay, counting zero for a job on time. `jobs on floor` is the mean number of jobs on the shop floor and `throughput`
the number of jobs completed per time unit. The three runs have the same arrivals, processing times and due dates,
so the differences come from the moment of release.

- **The starvation rule empties the floor and not the makespan.** The floor holds 16.01 jobs against 26.10, and
  a job still takes 17.07 time units against 17.79: the wait has moved from the floor to the pool.
- **The periodic rule is the worst of the three**: a makespan of 23.51 and 13.9 % of jobs tardy. Jobs that
  arrive between two checks wait, and then enter the floor together, so the floor is no emptier.

Both rules are minimal on purpose. The library's policies call rules that look at the load or at the number of
jobs from the same three places.
