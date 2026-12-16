# Release: workload control

This gallery runs a shop with no pool and four release policies that control the load of the machines, on one
seed. After it you can build a shop under each policy and read what release control changes.

You need the [Production control](../guides/production-planning.md) overview. The program runs in your browser:
press **Run**.

## The policies

| Row | Builder | Releases a job |
|---|---|---|
| Immediate | `build_immediate_release_system` | on arrival; there is no pool |
| LumsCor | `build_lumscor_system` | at a periodic check, while the load of its machines stays under a norm |
| SLAR | `build_slar_system` | when a machine runs out of work, or the job is urgent |
| SLAR-Limit | `build_slar_limit_system` | as SLAR, with a load norm on urgent jobs |
| Continuous | `build_continuous_release_system` | at any completion, while the load stays under a norm |

[Release policies](../production/reference.md#release-policies) states the rules and parameters of each.

## The program

```python { .run }
"""Workload-control release policies compared on one seeded shop.

Immediate release (push baseline) vs LumsCor, SLAR, SLAR-Limit, and Continuous
Release — all workload-control pull policies that hold jobs in a Pre-Shop Pool
and release against load norms.

Run: uv run python examples/gallery_release_workload.py
"""

from __future__ import annotations

from simulatte.builders import (
    build_continuous_release_system,
    build_immediate_release_system,
    build_lumscor_system,
    build_slar_limit_system,
    build_slar_system,
)
from simulatte.environment import Environment

SEED = 42
HORIZON = 800.0

# label -> builder thunk taking only env
SYSTEMS = {
    "Immediate": lambda env: build_immediate_release_system(env=env),
    "LumsCor": lambda env: build_lumscor_system(env=env, check_timeout=10.0, wl_norm_level=6.0, allowance_factor=2),
    "SLAR": lambda env: build_slar_system(env=env, allowance_factor=3.0),
    "SLAR-Limit": lambda env: build_slar_limit_system(env=env, allowance_factor=3.0, wl_norm_level=6.0),
    "Continuous": lambda env: build_continuous_release_system(env=env, wl_norm_level=6.0, allowance_factor=2),
}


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


def main() -> None:
    print("Workload-control release policies (seed=42)")
    print(f"{'Policy':<12}{'Done':>6}{'AvgTIS':>9}{'MeanTard':>10}{'%Tardy':>8}")
    for name, builder in SYSTEMS.items():
        n, tis, mt, pt = run_system(builder)
        print(f"{name:<12}{n:>6}{tis:>9.2f}{mt:>10.2f}{pt:>7.1f}%")


if __name__ == "__main__":
    main()
```

On your machine, from a checkout of the repository:

```bash
uv run python examples/gallery_release_workload.py
```

## Output

```text
Workload-control release policies (seed=42)
Policy        Done   AvgTIS  MeanTard  %Tardy
Immediate     1162    18.69      0.52    8.1%
LumsCor       1162     9.46      0.58    5.5%
SLAR          1162    10.31      0.01    0.3%
SLAR-Limit    1161     9.39      0.37    2.8%
Continuous    1158     9.94      0.75    4.7%
```

## Reading the output

`AvgTIS` is the mean time on the shop floor, `MeanTard` the mean tardiness and `%Tardy` the share of jobs
completed after their due date.

- **Every policy halves the time on the floor**, from 18.69 to between 9.4 and 10.3: the floor holds fewer jobs
  and the queues are short.
- **The time on the floor leaves out the wait in the pool.** Tardiness is measured against the due date, so it
  counts that wait. This is why a policy can halve `AvgTIS` and leave tardiness where it was: part of the
  waiting has moved from the floor to the pool.
- **SLAR has almost no tardy job**, 0.3 %, while it shortens the time on the floor by about 45 %.

[Comparing release policies](../tutorials/comparing-release-policies.md) builds a comparison like this one step
by step, with KPIs measured after a warm-up.
