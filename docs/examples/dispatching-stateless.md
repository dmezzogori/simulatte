# Dispatching: stateless rules

This gallery runs the seven dispatching rules that need no parameter on one shop and one seed. After it you can
pick a rule for a shop by what it does to the time on the floor and to tardiness.

You need the [Production control](../guides/production-planning.md) overview. The program runs in your browser:
press **Run**.

## The rules

A dispatching rule orders the queue of a machine. These seven read only the job, and for the last one the queue
of the job's next machine.

| Rule | Name | Serves first |
|---|---|---|
| SPT | `shortest_processing_time` | the shortest operation at the machine |
| EDD | `earliest_due_date` | the earliest due date |
| ODD | `operational_due_date` | the earliest due date of the operation |
| MODD | `modified_operational_due_date` | as ODD, and as SPT once the operation is past its due date |
| CR | `critical_ratio` | the least time to the due date for the work left |
| FCFS | `first_come_first_served` | the job that joined the queue first |
| WINQ | `work_in_next_queue` | the job whose next machine has the least work queued |

The shop has no pool, and its due dates are tight: a job is due 10 to 18 time units after it arrives, close to
the time a job needs. With loose due dates no job would be late under any rule.
[Dispatching rules](../production/reference.md#dispatching-rules) is the reference.

## The program

```python { .run }
"""The dispatching rules that take no parameter, compared on one shop and one seed.

The shop has six machines, no pool and tight due dates, so the order of each queue decides which jobs are late.
Every run has the same seed, so every rule faces the same jobs.

Run: python gallery_dispatching_stateless.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.dispatching_rules import (
    critical_ratio,
    earliest_due_date,
    first_come_first_served,
    modified_operational_due_date,
    operational_due_date,
    shortest_processing_time,
    work_in_next_queue,
)
from simulatte.distributions import Uniform
from simulatte.scenario import Scenario

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0
# A job is due 10 to 18 time units after it arrives.
SHOP = Scenario(due_date_offset=Uniform(10.0, 18.0))

RULES = {
    "SPT": shortest_processing_time,
    "EDD": earliest_due_date,
    "ODD": operational_due_date,
    "MODD": modified_operational_due_date,
    "CR": critical_ratio,
    "FCFS": first_come_first_served,
    "WINQ": work_in_next_queue,
}


def run(rule) -> dict[str, float]:
    """Run the shop under one dispatching rule and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build_immediate_release_system(env=env, scenario=SHOP, priority_policies=rule)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'rule':<6}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}")
    for name, rule in RULES.items():
        k = run(rule)
        print(
            f"{name:<6}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}"
        )


if __name__ == "__main__":
    main()
```

To run it on your machine, download the script into your project:

```bash
curl -O https://raw.githubusercontent.com/dmezzogori/simulatte/main/examples/gallery_dispatching_stateless.py
python gallery_dispatching_stateless.py
```

## Output

```text
rule   makespan   tardy  tardiness  jobs on floor
SPT       10.58   21.7%       2.78          15.08
EDD       16.22   62.5%       4.29          23.95
ODD       15.78   65.4%       3.68          23.29
MODD      13.15   32.3%       1.92          19.09
CR        16.67   73.3%       4.21          24.58
FCFS      17.79   57.4%       6.54          26.10
WINQ      13.67   39.0%       4.36          19.92
```

## Reading the output

The columns are KPIs of `ShopFloorKPIs`, measured after a warm-up of 200 time units. `makespan` is the mean
time from a job's arrival to its completion, `tardy` the share of jobs completed after their due date, and
`tardiness` the mean delay, counting zero for a job on time. `jobs on floor` is the mean number of jobs on the shop floor. The shop has no pool, so a job's
makespan is its time on the floor.

- **SPT has the shortest makespan**, 10.58 against 17.79 for FCFS, and the fewest tardy jobs, though it reads
  no due date: it empties the queues fast enough.
- **FCFS has the longest makespan and the highest mean tardiness**, 6.54.
- **MODD is the best of the due-date rules.** It lowers the mean tardiness to 1.92 with 32.3 % of jobs tardy,
  because it turns to short operations once a job is behind.
- **EDD, ODD and CR lower the mean tardiness and raise the share of tardy jobs.** They spread the delay: more
  jobs are a little late and fewer are very late.

No rule here controls how many jobs are on the floor: the number follows from the makespan. To limit it, add a
release policy: see [Release: workload control](release-workload.md).
