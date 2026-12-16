# Benchmark shops

This gallery runs the three shop types of the workload-control literature on one seed: the pure job shop, the
general flow shop and the pure flow shop. After it you can choose a shop type for a `Scenario` and know what the
choice changes.

You need the [Production control](../guides/production-planning.md) overview. The program runs in your browser:
press **Run**.

## The three shops

A shop type fixes the routing of the jobs. Machines, processing times, target utilization and due dates are the
same in the three runs.

| Shop | Preset | Routing of a job |
|---|---|---|
| Pure job shop | `Scenario.pure_job_shop()` | between one and six machines, each at most once, in random order |
| General flow shop | `Scenario.general_flow_shop()` | the same random choice, visited in the order of the machines |
| Pure flow shop | `Scenario.pure_flow_shop()` | all six machines, in order |

Each preset is a `Scenario`, so it goes to any builder as `scenario=`. The program uses
`build_immediate_release_system`, a shop with no pool, to show the shops without a release policy.
[Scenario](../production/reference.md#scenario) lists the fields of a scenario.

## The program

```python { .run }
"""Preconfigured PPC benchmark shops compared on one seeded run.

Pure Job Shop (PJS, undirected routing), General Flow Shop (GFS, directed/sorted
routing), and Pure Flow Shop (PFS, every job visits all machines in a fixed
order) — the standard stylized shops of the workload-control literature
(Oosterman, Land & Gaalman 2000; Kasper, Land & Teunter 2023). Each shop runs at
an arrival rate derived from a common target utilization, so all three sit at the
same load despite different mean routing lengths (PFS visits every machine, so it
arrives slower than the job shop to hold the same utilization).

Run: uv run python examples/gallery_benchmark_shops.py
"""

from __future__ import annotations

from simulatte.builders import build_immediate_release_system
from simulatte.environment import Environment
from simulatte.scenario import Scenario

SEED = 42
HORIZON = 2000.0

# label -> builder thunk taking only env
SYSTEMS = {
    "PureJobShop": lambda env: build_immediate_release_system(env=env, scenario=Scenario.pure_job_shop()),
    "GeneralFlowShop": lambda env: build_immediate_release_system(env=env, scenario=Scenario.general_flow_shop()),
    "PureFlowShop": lambda env: build_immediate_release_system(env=env, scenario=Scenario.pure_flow_shop()),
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
    print("Benchmark shop environments (seed=42, rho=0.90)")
    print(f"{'Shop':<16}{'Done':>6}{'AvgTIS':>9}{'MeanTard':>10}{'%Tardy':>8}")
    for name, builder in SYSTEMS.items():
        n, tis, mt, pt = run_system(builder)
        print(f"{name:<16}{n:>6}{tis:>9.2f}{mt:>10.2f}{pt:>7.1f}%")


if __name__ == "__main__":
    main()
```

On your machine, from a checkout of the repository:

```bash
uv run python examples/gallery_benchmark_shops.py
```

## Output

```text
Benchmark shop environments (seed=42, rho=0.90)
Shop              Done   AvgTIS  MeanTard  %Tardy
PureJobShop       2963    19.40      1.10   10.5%
GeneralFlowShop   2972    17.99      0.70    7.6%
PureFlowShop      1710    24.26      0.27    7.2%
```

## Reading the output

`AvgTIS` is the mean time on the shop floor, `MeanTard` the mean tardiness and `%Tardy` the share of jobs
completed after their due date.

- **The two job shops complete the same number of jobs.** A job visits 3.5 machines on average in both, so the
  scenario derives the same arrival rate for both, one job every 0.64 time units.
- **Direction helps.** In the general flow shop a job never goes back to an earlier machine. In this run that
  shortens the time on the floor from 19.40 to 17.99 and the mean tardiness from 1.10 to 0.70.
- **The pure flow shop receives fewer jobs.** Every job visits all six machines, so the same 90 % utilization
  needs one arrival every 1.10 time units. It completes 1,710 jobs, each with six operations.

The arrival rate is derived for each shop type from `target_utilization` and the mean length of a routing. If
you give the flow shop the arrival rate of the job shop, its utilization passes 1 and its queues grow without
limit.
