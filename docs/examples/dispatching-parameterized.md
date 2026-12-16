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
"""The dispatching rules that take a parameter, compared on one shop and one seed.

Each rule is made by a factory: call it with its parameter and pass what it returns as the dispatching rule. The
shop has six machines, no pool and tight due dates.

Run: python gallery_dispatching_parameterized.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.dispatching_rules import (
    apparent_tardiness_cost,
    cost_over_time,
    planned_slack_time,
    raghu_rajendran,
    slack_per_remaining_operation,
)
from simulatte.distributions import Uniform
from simulatte.scenario import Scenario

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0
# A job is due 10 to 18 time units after it arrives.
SHOP = Scenario(due_date_offset=Uniform(10.0, 18.0))

RULES = {
    "PST": planned_slack_time(allowance=2.0),
    "S/RO": slack_per_remaining_operation(allowance=2.0),
    "ATC": apparent_tardiness_cost(lookahead=2.0),
    "COVERT": cost_over_time(lookahead=2.0),
    "Raghu": raghu_rajendran(),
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
    print(f"{'rule':<8}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}")
    for name, rule in RULES.items():
        k = run(rule)
        print(
            f"{name:<8}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}"
        )


if __name__ == "__main__":
    main()
```

To run it on your machine, download the script into your project:

```bash
curl -O https://raw.githubusercontent.com/dmezzogori/simulatte/main/examples/gallery_dispatching_parameterized.py
python gallery_dispatching_parameterized.py
```

## Output

```text
rule     makespan   tardy  tardiness  jobs on floor
PST         16.27   68.5%       4.01          24.00
S/RO        17.20   72.8%       4.67          25.40
ATC         14.23   49.3%       2.80          20.81
COVERT      13.67   47.9%       1.91          19.88
Raghu       11.88   32.7%       2.30          17.49
```

## Reading the output

The columns are KPIs of `ShopFloorKPIs`, measured after a warm-up of 200 time units. `makespan` is the mean
time from a job's arrival to its completion, `tardy` the share of jobs completed after their due date, and
`tardiness` the mean delay, counting zero for a job on time. `jobs on floor` is the mean number of jobs on the shop floor. The shop has no pool, so a job's
makespan is its time on the floor.

- **The slack rules, PST and S/RO, have the longest makespans**, 16 to 17, and about 70 % of jobs tardy. They
  look only at the due date.
- **ATC and COVERT also prefer short operations**, since they divide by the processing time. Both lower the
  makespan to about 14 and the share of tardy jobs to just under 50 %. COVERT has the lowest mean tardiness,
  1.91.
- **Raghu and Rajendran has the shortest makespan**, 11.88, and the fewest tardy jobs, 32.7 %. It adds a
  processing-time term and the load of the next machine.

A larger `allowance` or `lookahead` makes a rule act earlier on a job's due date. Change the values in the
program and run it again.
