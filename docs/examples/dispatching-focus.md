# Dispatching: FOCUS

This gallery runs FOCUS, the dispatching rule that reads the state of the whole shop, with three sets of weights
against first come first served. After it you can build a shop with FOCUS and choose its weights.

You need the [Production control](../guides/production-planning.md) overview. The program runs in your browser:
press **Run**.

## The rule

FOCUS scores each queued job by five mechanisms and serves the highest weighted sum first. The weights are a
tuple of five numbers between 0 and 1 that sum to 1, in this order:

| Position | Mechanism | Favours |
|---|---|---|
| 1 | shortest processing time | short operations at the machine |
| 2 | starvation response | jobs whose next machine has an empty queue |
| 3 | slack timing | jobs with little or negative slack |
| 4 | pacing | jobs behind the pace their due date asks of each operation |
| 5 | WIP balancing | choices that even the load among the machines |

FOCUS needs the shop floor, so it is not a plain function of a job and a server.
`build_focus_system(focus_weights=...)` builds a shop with it. [FOCUS](../production/reference.md#focus) in the
reference says how to use the class directly.

## The program

```python { .run }
"""FOCUS with three sets of weights, compared with first come first served on one seed.

FOCUS scores a queued job by five mechanisms and reads the state of the whole shop, so a builder of its own,
build_focus_system, makes the shop. The shop has six machines, no pool and tight due dates.

Run: python gallery_dispatching_focus.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_focus_system, build_immediate_release_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.dispatching_rules import first_come_first_served
from simulatte.distributions import Uniform
from simulatte.scenario import Scenario

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0
# A job is due 10 to 18 time units after it arrives.
SHOP = Scenario(due_date_offset=Uniform(10.0, 18.0))

# The weights of shortest processing time, starvation response, slack timing, pacing and WIP balancing.
# None stands for the shop under first come first served.
ROWS = {
    "first come first served": None,
    "FOCUS, default weights": (0.25, 0.25, 0.25, 0.25, 0.0),
    "FOCUS, mostly SPT": (0.6, 0.1, 0.1, 0.1, 0.1),
    "FOCUS, equal weights": (0.2, 0.2, 0.2, 0.2, 0.2),
}


def run(weights) -> dict[str, float]:
    """Run the shop under one set of weights and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        if weights is None:
            system = build_immediate_release_system(env=env, scenario=SHOP, priority_policies=first_come_first_served)
        else:
            system = build_focus_system(env=env, scenario=SHOP, focus_weights=weights)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'rule':<25}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}")
    for name, weights in ROWS.items():
        k = run(weights)
        print(
            f"{name:<25}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}"
        )


if __name__ == "__main__":
    main()
```

To run it on your machine, download the script into your project:

```bash
curl -O https://raw.githubusercontent.com/dmezzogori/simulatte/main/examples/gallery_dispatching_focus.py
python gallery_dispatching_focus.py
```

## Output

```text
rule                      makespan   tardy  tardiness  jobs on floor
first come first served      17.79   57.4%       6.54          26.10
FOCUS, default weights       12.43   33.2%       1.70          18.07
FOCUS, mostly SPT            10.59   20.9%       2.13          15.39
FOCUS, equal weights         12.99   37.7%       2.31          18.85
```

## Reading the output

The columns are KPIs of `ShopFloorKPIs`, measured after a warm-up of 200 time units. `makespan` is the mean
time from a job's arrival to its completion, `tardy` the share of jobs completed after their due date, and
`tardiness` the mean delay, counting zero for a job on time. `jobs on floor` is the mean number of jobs on the shop floor. The due dates are those of the other
dispatching galleries, and the first row is the FCFS row of the [stateless gallery](dispatching-stateless.md).

- **Every set of weights beats first come first served** on the makespan and on tardiness.
- **`(0.6, 0.1, 0.1, 0.1, 0.1)`, mostly shortest processing time**, has the shortest makespan, 10.59, and the
  fewest tardy jobs, 20.9 %.
- **`(0.25, 0.25, 0.25, 0.25, 0.0)`, the default**, leaves WIP balancing off and has the lowest mean tardiness,
  1.70.
- **`(0.2, 0.2, 0.2, 0.2, 0.2)`, all five**, is the weakest of the three: the weight given to WIP balancing is
  taken from the mechanisms that shorten the queues.
