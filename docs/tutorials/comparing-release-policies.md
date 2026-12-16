# Comparing release policies

This tutorial measures several release policies of the library on one shop, with the same arrivals for each, and
then tunes a parameter of one of them. After it you can describe a shop as a `Scenario`, build it under any
policy with one call, and compare policies on KPIs measured after a warm-up.

It is the fourth tutorial of the series. You need
[Release control and dispatching](release-control-and-dispatching.md) and the KPI collector of the
[Quickstart](../introduction/quickstart.md). Every block runs in your browser: press **Run**.

## 1. The shop as a scenario

In the first two tutorials you built the shop object by object. A `Scenario` describes the same shop as data: the
number of machines, the products with their shares, processing times and due dates, and the utilization to aim
at. A builder of `simulatte.builders` then makes the shop floor, the machines, the pool, the router and one
release policy from it.

Make an empty file, `compare.py`, and write:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.distributions import Deterministic, Exponential, Uniform
from simulatte.scenario import Scenario, SkuFamily

SHOP = Scenario(
    n_servers=3,
    target_utilization=0.90,
    families=(
        SkuFamily(name="A", weight=0.7, service_time=Uniform(0.5, 1.5), due_date_offset=Uniform(10.0, 20.0)),
        SkuFamily(name="B", weight=0.3, service_time=Exponential(1.0), due_date_offset=Deterministic(25.0)),
    ),
)
print(f"arrival rate: {SHOP.resolved_arrival_rate():.2f} jobs per time unit")

with Environment(seed=42) as env:
    env.configure_kpis(warmup=500)
    system = build_immediate_release_system(env=env, scenario=SHOP)
    kpis = ShopFloorKPIs(system.shop_floor).attach(env)
    env.run(until=5500)

for name, value in kpis.scalars().items():
    print(f"{name}: {value:.3f}")
```

```text
arrival rate: 1.35 jobs per time unit
shopfloor/makespan: 12.057
shopfloor/lateness: -5.885
shopfloor/tardiness: 1.933
shopfloor/tardy_fraction: 0.256
shopfloor/total_queue_time: 10.054
shopfloor/throughput: 1.330
shopfloor/utilization: 0.889
shopfloor/jobs_in_system: 16.036
```

The scenario does not give an arrival rate. It derives the rate that loads the machines to `target_utilization`:
1.35 jobs per time unit, the rate you wrote by hand in the first tutorial. A scenario's routing is that of a job
shop unless you choose another shop type; [Benchmark shops](../examples/benchmark-shops.md) compares the three.

`build_immediate_release_system` builds the shop with no pool. The machines are named `wc-0` to `wc-2`, so the
random streams differ from those of the shop you built by hand and the numbers are close to it, not equal.

## 2. One function, several policies

Every builder takes `env` and `scenario`, and then the parameters of its policy. Put the run in a function that
takes the builder and those parameters, and call it for each policy. Replace the file with:

```python { .run }
from simulatte import Environment
from simulatte.builders import (
    build_continuous_release_system,
    build_conwip_system,
    build_draco_system,
    build_immediate_release_system,
    build_lumscor_system,
    build_slar_system,
)
from simulatte.collectors import ShopFloorKPIs
from simulatte.distributions import Deterministic, Exponential, Uniform
from simulatte.scenario import Scenario, SkuFamily

SHOP = Scenario(
    n_servers=3,
    target_utilization=0.90,
    families=(
        SkuFamily(name="A", weight=0.7, service_time=Uniform(0.5, 1.5), due_date_offset=Uniform(10.0, 20.0)),
        SkuFamily(name="B", weight=0.3, service_time=Exponential(1.0), due_date_offset=Deterministic(25.0)),
    ),
)


def run(build, **parameters):
    """Run the shop under one policy and return its KPIs without the owner's prefix."""
    with Environment(seed=42) as env:
        env.configure_kpis(warmup=500)
        system = build(env=env, scenario=SHOP, **parameters)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=5500)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


policies = {
    "immediate": (build_immediate_release_system, {}),
    "ConWIP": (build_conwip_system, {"wip_cap": 8}),
    "LUMS COR": (build_lumscor_system, {"check_timeout": 5.0, "wl_norm_level": 4.0, "allowance_factor": 2}),
    "continuous": (build_continuous_release_system, {"wl_norm_level": 4.0, "allowance_factor": 2}),
    "SLAR": (build_slar_system, {"allowance_factor": 3.0}),
    "DRACO": (build_draco_system, {"wip_target": 6, "loop_target": 3}),
}

print(f"{'policy':<12}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}{'throughput':>12}")
for name, (build, parameters) in policies.items():
    k = run(build, **parameters)
    print(
        f"{name:<12}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
        f"{k['jobs_in_system']:>15.2f}{k['throughput']:>12.3f}"
    )
```

```text
policy       makespan   tardy  tardiness  jobs on floor  throughput
immediate       12.06   25.6%       1.93          16.04       1.330
ConWIP          84.26   98.1%      66.37           8.00       1.295
LUMS COR        11.79   21.6%       1.75           6.13       1.331
continuous       9.67   12.5%       1.64           6.20       1.324
SLAR            11.51   11.4%       0.88           6.80       1.330
DRACO            9.32   10.7%       0.88           5.95       1.330
```

Read the table by column:

- **Jobs on the floor.** Every policy with a pool holds the floor at six to eight jobs, against sixteen with
  immediate release.
- **Makespan** counts a job's wait in the pool, so it says what the customer sees. Only some of the policies
  shorten it.
- **Tardy** is the share of jobs completed after their due date, and **tardiness** the mean delay, counting zero
  for a job on time.
- **Throughput.** A policy cannot complete more jobs than arrive. One that completes fewer, as ConWIP does here,
  is holding jobs back faster than it releases them, and its pool grows for the whole run.

Each run starts from the same seed, and the router's random streams do not depend on the policy, so the six
policies face the same jobs with the same processing times and due dates. The differences in the table come from
the policies alone.

## 3. Tune a parameter

ConWIP with a cap of eight jobs is the worst line of the table. The cap is a parameter, and before you conclude
anything about a policy you must look at its parameters. Keep `SHOP` and `run`, and replace the rest with a sweep
of the cap:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_conwip_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.distributions import Deterministic, Exponential, Uniform
from simulatte.scenario import Scenario, SkuFamily

SHOP = Scenario(
    n_servers=3,
    target_utilization=0.90,
    families=(
        SkuFamily(name="A", weight=0.7, service_time=Uniform(0.5, 1.5), due_date_offset=Uniform(10.0, 20.0)),
        SkuFamily(name="B", weight=0.3, service_time=Exponential(1.0), due_date_offset=Deterministic(25.0)),
    ),
)


def run(build, **parameters):
    """Run the shop under one policy and return its KPIs without the owner's prefix."""
    with Environment(seed=42) as env:
        env.configure_kpis(warmup=500)
        system = build(env=env, scenario=SHOP, **parameters)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=5500)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


print(f"{'wip_cap':<9}{'makespan':>9}{'tardy':>8}{'jobs on floor':>15}{'throughput':>12}")
for wip_cap in (8, 12, 16, 24, 32):
    k = run(build_conwip_system, wip_cap=wip_cap)
    print(
        f"{wip_cap:<9}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['jobs_in_system']:>15.2f}{k['throughput']:>12.3f}"
    )
```

```text
wip_cap   makespan   tardy  jobs on floor  throughput
8            84.26   98.1%           8.00       1.295
12           24.58   62.1%          11.15       1.326
16           15.19   38.8%          13.26       1.329
24           12.32   26.7%          15.12       1.330
32           12.07   25.7%          15.88       1.330
```

A tight cap throttles the shop, and a loose one is immediate release under another name. ConWIP counts jobs and
does not see which machine they wait for, which is the fault of the rule you wrote in the previous tutorial; the
policies that look at the load of each machine do better on this shop at any cap.

## What you built

A comparison of six release policies on common arrivals, with KPIs measured after a warm-up, and a parameter
sweep. The table is one seed, so one sample: the next tutorial,
[Many seeds with Runner](multi-run-experiments.md), repeats a comparison over seeds and puts an interval on the
difference.

- [Release policies](../production/reference.md#release-policies) describes each policy and its parameters.
- The galleries [Release: workload control](../examples/release-workload.md) and
  [Release: WIP cap](../examples/release-wip.md) compare the policies on the library's default shop.
