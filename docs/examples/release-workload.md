# Release: workload control

This gallery runs a shop with no pool and four release policies that control the load of the machines, on one
seed. After it you can build a shop under each policy and read what release control changes.

You need the [Production control](../guides/production-planning.md) overview. The program runs in your browser:
press **Run**.

## The policies

| Row | Builder | Releases a job |
|---|---|---|
| immediate | `build_immediate_release_system` | on arrival; there is no pool |
| LUMS COR | `build_lumscor_system` | at a periodic check, while the load of its machines stays under a norm |
| SLAR | `build_slar_system` | when a machine runs out of work, or the job is urgent |
| SLAR-Limit | `build_slar_limit_system` | as SLAR, with a load norm on urgent jobs |
| continuous | `build_continuous_release_system` | at any completion, while the load stays under a norm |

[Release policies](../production/reference.md#release-policies) states the rules and parameters of each.

## The program

```python { .run }
"""Four release policies that control the load of the machines, compared with a shop with no pool.

LUMS COR, SLAR, SLAR-Limit and continuous release hold arriving jobs in a pre-shop pool and release them by
the load of the machines or the urgency of the jobs. Every run has the same seed, so every policy faces the
same jobs.

Run: python gallery_release_workload.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import (
    build_continuous_release_system,
    build_immediate_release_system,
    build_lumscor_system,
    build_slar_limit_system,
    build_slar_system,
)
from simulatte.collectors import ShopFloorKPIs

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0

# Each row is a builder and the parameters of its policy.
POLICIES = {
    "immediate": (build_immediate_release_system, {}),
    "LUMS COR": (build_lumscor_system, {"check_timeout": 10.0, "wl_norm_level": 6.0, "allowance_factor": 2}),
    "SLAR": (build_slar_system, {"allowance_factor": 3.0}),
    "SLAR-Limit": (build_slar_limit_system, {"allowance_factor": 3.0, "wl_norm_level": 6.0}),
    "continuous": (build_continuous_release_system, {"wl_norm_level": 6.0, "allowance_factor": 2}),
}


def run(build, **parameters) -> dict[str, float]:
    """Run the default shop under one policy and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build(env=env, **parameters)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'policy':<12}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}{'throughput':>12}")
    for name, (build, parameters) in POLICIES.items():
        k = run(build, **parameters)
        print(
            f"{name:<12}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}{k['throughput']:>12.3f}"
        )


if __name__ == "__main__":
    main()
```

To run it on your machine, download the script into your project:

```bash
curl -O https://raw.githubusercontent.com/dmezzogori/simulatte/main/examples/gallery_release_workload.py
python gallery_release_workload.py
```

## Output

```text
policy       makespan   tardy  tardiness  jobs on floor  throughput
immediate       17.79    6.3%       0.38          26.10       1.503
LUMS COR        15.71    3.7%       0.22          14.05       1.492
SLAR            16.41    0.1%       0.00          14.81       1.501
SLAR-Limit      16.05    1.7%       0.15          13.93       1.495
continuous      15.44    4.9%       0.79          14.93       1.489
```

## Reading the output

The columns are KPIs of `ShopFloorKPIs`, measured after a warm-up of 200 time units. `makespan` is the mean
time from a job's arrival to its completion, `tardy` the share of jobs completed after their due date, and
`tardiness` the mean delay, counting zero for a job on time. `jobs on floor` is the mean number of jobs on the shop floor and `throughput`
the number of jobs completed per time unit.

- **Every policy about halves the number of jobs on the floor**, from 26.10 to between 13.9 and 14.9.
- **The makespan shortens much less**, from 17.79 to between 15.4 and 16.4. It counts the wait in the pool:
  most of the waiting has moved from the floor to the pool, and a part of it is gone.
- **SLAR has almost no tardy job**, 0.1 %. When no queued job is urgent, it releases an urgent job of the pool ahead of the others.
- **The throughput is that of the shop with no pool.** No policy holds jobs back faster than it releases them.

[Comparing release policies](../tutorials/comparing-release-policies.md) builds a comparison like this one step
by step, and then tunes a parameter.
