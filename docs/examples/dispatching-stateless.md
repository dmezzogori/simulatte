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
"""Stateless dispatching rules compared on one seeded multi-stage shop.

Runs SPT, EDD, ODD, MODD, CR, FCFS, and WINQ as the queue-ordering rule of an
immediate-release (push) shop and prints a comparison table. The shop has
variable multi-operation routings and due dates, so every rule produces a
distinct ordering.

Run: uv run python examples/gallery_dispatching_stateless.py
"""

from __future__ import annotations

from simulatte.builders import build_immediate_release_system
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
from simulatte.environment import Environment
from simulatte.scenario import Scenario

SEED = 42
HORIZON = 800.0

RULES = {
    "SPT": shortest_processing_time,
    "EDD": earliest_due_date,
    "ODD": operational_due_date,
    "MODD": modified_operational_due_date,
    "CR": critical_ratio,
    "FCFS": first_come_first_served,
    "WINQ": work_in_next_queue,
}


def run_rule(rule) -> tuple[int, float, float, float]:
    with Environment(seed=SEED) as env:  # identical seeded streams for every rule -> fair comparison
        _, _servers, shop_floor, _, _ = build_immediate_release_system(
            env=env, scenario=Scenario(due_date_offset=Uniform(10.0, 18.0)), priority_policies=rule
        )
        env.run(until=HORIZON)
        done = shop_floor.jobs_done
        n = len(done)
        avg_tis = shop_floor.average_time_in_system
        tardiness = [max(0.0, j.lateness) for j in done]
        mean_tard = sum(tardiness) / n if n else 0.0
        pct_tardy = 100.0 * sum(1 for t in tardiness if t > 0) / n if n else 0.0
        return n, avg_tis, mean_tard, pct_tardy


def main() -> None:
    print("Stateless dispatching rules (immediate release, seed=42)")
    print(f"{'Rule':<6}{'Done':>6}{'AvgTIS':>9}{'MeanTard':>10}{'%Tardy':>8}")
    for name, rule in RULES.items():
        n, tis, mt, pt = run_rule(rule)
        print(f"{name:<6}{n:>6}{tis:>9.2f}{mt:>10.2f}{pt:>7.1f}%")


if __name__ == "__main__":
    main()
```

On your machine, from a checkout of the repository:

```bash
uv run python examples/gallery_dispatching_stateless.py
```

## Output

```text
Stateless dispatching rules (immediate release, seed=42)
Rule    Done   AvgTIS  MeanTard  %Tardy
SPT     1164    10.38      2.66   20.8%
EDD     1159    16.54      4.87   61.9%
ODD     1164    16.51      4.53   67.7%
MODD    1164    13.02      1.98   32.0%
CR      1161    16.54      4.43   72.4%
FCFS    1162    18.69      7.45   59.6%
WINQ    1164    14.29      4.89   41.2%
```

## Reading the output

`AvgTIS` is the mean time on the shop floor, `MeanTard` the mean tardiness and `%Tardy` the share of jobs
completed after their due date.

- **SPT has the shortest time on the floor**, 10.38 against 18.69 for FCFS, and the fewest tardy jobs, though it
  reads no due date: it empties the queues fast enough.
- **FCFS has the longest time on the floor and the highest mean tardiness**, 7.45.
- **MODD is the best of the due-date rules.** It lowers the mean tardiness to 1.98 with 32.0 % of jobs tardy,
  because it turns to short operations once a job is behind.
- **EDD, ODD and CR lower the mean tardiness and raise the share of tardy jobs.** They spread the delay: more
  jobs are a little late and fewer are very late.

No rule here controls how many jobs are on the floor. For that, add a release policy: see
[Release: workload control](release-workload.md).
