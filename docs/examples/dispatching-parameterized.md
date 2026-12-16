# Dispatching: parameterized rules

This gallery runs the five dispatching rules that take a parameter, on the shop of the
[stateless gallery](dispatching-stateless.md) and the same seed. After it you can construct each rule and know
what its parameter trades.

You need the [Production control](../guides/production-planning.md) overview. The program runs in your browser:
press **Run**.

## The rules

Each of these is a factory: call it with its parameter and pass what it returns as the dispatching rule.

| Rule | Factory | Parameter |
|---|---|---|
| PST, planned slack time | `planned_slack_time(allowance=)` | queueing time allowed for each operation left |
| S/RO, slack per remaining operation | `slack_per_remaining_operation(allowance=)` | the same allowance |
| ATC, apparent tardiness cost | `apparent_tardiness_cost(lookahead=)` | how far ahead a job's slack is discounted |
| COVERT, cost over time | `cost_over_time(lookahead=)` | the same, on the work left |
| Raghu and Rajendran | `raghu_rajendran()` | none required; `utilization=` fixes the machine's utilization |

The due dates are those of the stateless gallery: 10 to 18 time units after arrival.
[Dispatching rules](../production/reference.md#dispatching-rules) is the reference.

## The program

```python { .run }
"""Parameterized dispatching rules compared on one seeded multi-stage shop.

Runs PST, S/RO, ATC, COVERT, and Raghu-Rajendran. Each is a factory: call it
with its parameter(s) to obtain the queue-ordering callable.

Run: uv run python examples/gallery_dispatching_parameterized.py
"""

from __future__ import annotations

from simulatte.builders import build_immediate_release_system
from simulatte.dispatching_rules import (
    apparent_tardiness_cost,
    cost_over_time,
    planned_slack_time,
    raghu_rajendran,
    slack_per_remaining_operation,
)
from simulatte.distributions import Uniform
from simulatte.environment import Environment
from simulatte.scenario import Scenario

SEED = 42
HORIZON = 800.0

RULES = {
    "PST": planned_slack_time(allowance=2.0),
    "S/RO": slack_per_remaining_operation(allowance=2.0),
    "ATC": apparent_tardiness_cost(lookahead=2.0),
    "COVERT": cost_over_time(lookahead=2.0),
    "Raghu": raghu_rajendran(),
}


def run_rule(rule) -> tuple[int, float, float, float]:
    with Environment(seed=SEED) as env:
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
    print("Parameterized dispatching rules (immediate release, seed=42)")
    print(f"{'Rule':<8}{'Done':>6}{'AvgTIS':>9}{'MeanTard':>10}{'%Tardy':>8}")
    for name, rule in RULES.items():
        n, tis, mt, pt = run_rule(rule)
        print(f"{name:<8}{n:>6}{tis:>9.2f}{mt:>10.2f}{pt:>7.1f}%")


if __name__ == "__main__":
    main()
```

On your machine, from a checkout of the repository:

```bash
uv run python examples/gallery_dispatching_parameterized.py
```

## Output

```text
Parameterized dispatching rules (immediate release, seed=42)
Rule      Done   AvgTIS  MeanTard  %Tardy
PST       1162    16.77      4.79   69.4%
S/RO      1160    17.49      5.29   73.4%
ATC       1162    14.09      2.86   50.3%
COVERT    1164    13.76      2.13   49.8%
Raghu     1164    12.24      2.67   34.5%
```

## Reading the output

`AvgTIS` is the mean time on the shop floor, `MeanTard` the mean tardiness and `%Tardy` the share of jobs
completed after their due date.

- **The slack rules, PST and S/RO, have the longest times on the floor**, about 17, and about 70 % of jobs tardy.
  They look only at the due date.
- **ATC and COVERT also prefer short operations**, since they divide by the processing time. Both lower the
  time on the floor to about 14 and the share of tardy jobs to about 50 %.
- **Raghu and Rajendran has the shortest time on the floor**, 12.24, and the fewest tardy jobs, 34.5 %. It adds
  a processing-time term and the load of the next machine.

A larger `allowance` or `lookahead` makes a rule act earlier on a job's due date. Change the values in the
program and run it again.
