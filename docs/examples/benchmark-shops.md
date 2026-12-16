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
"""The three benchmark shops compared on one seed.

A pure job shop, a general flow shop and a pure flow shop, each with six machines loaded to the same target
utilization and no release policy. The shops differ only in the routing of their jobs.

Run: python gallery_benchmark_shops.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.scenario import Scenario

SEED = 42
WARMUP = 200.0
UNTIL = 2200.0

SHOPS = {
    "pure job shop": Scenario.pure_job_shop(),
    "general flow shop": Scenario.general_flow_shop(),
    "pure flow shop": Scenario.pure_flow_shop(),
}


def run(scenario: Scenario) -> dict[str, float]:
    """Run one shop with no pool and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build_immediate_release_system(env=env, scenario=scenario)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'shop':<19}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'throughput':>12}{'utilization':>13}")
    for name, scenario in SHOPS.items():
        k = run(scenario)
        print(
            f"{name:<19}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['throughput']:>12.3f}{k['utilization']:>13.3f}"
        )


if __name__ == "__main__":
    main()
```

To run it on your machine, download the script into your project:

```bash
curl -O https://raw.githubusercontent.com/dmezzogori/simulatte/main/examples/gallery_benchmark_shops.py
python gallery_benchmark_shops.py
```

## Output

```text
shop                makespan   tardy  tardiness  throughput  utilization
pure job shop          22.97   16.5%       3.24       1.516        0.890
general flow shop      20.93   12.9%       2.30       1.524        0.892
pure flow shop         23.83    6.7%       0.25       0.874        0.861
```

## Reading the output

The columns are KPIs of `ShopFloorKPIs`, measured after a warm-up of 200 time units. `makespan` is the mean
time from a job's arrival to its completion, `tardy` the share of jobs completed after their due date, and
`tardiness` the mean delay, counting zero for a job on time. `throughput` is the number of jobs completed per time unit
and `utilization` the mean share of the machines in use.

- **The three shops are loaded alike.** The scenario derives each arrival rate from the target utilization of
  0.90 and the mean length of a routing, and the measured utilization is between 0.86 and 0.89.
- **The two job shops receive jobs at the same rate.** A job visits 3.5 machines on average in both, so both
  get one job every 0.64 time units and complete about 1.52 jobs per time unit.
- **Direction helps.** In the general flow shop a job never goes back to an earlier machine. In this run that
  shortens the makespan from 22.97 to 20.93 and the mean tardiness from 3.24 to 2.30.
- **The pure flow shop receives fewer jobs.** Every job visits all six machines, so the same utilization needs
  one arrival every 1.10 time units. It completes 0.87 jobs per time unit, each with six operations.

If you give the flow shop the arrival rate of the job shop, its utilization passes 1 and its queues grow without
limit.
