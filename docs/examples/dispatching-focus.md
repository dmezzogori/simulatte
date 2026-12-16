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
"""FOCUS system-state dispatching rule across weight configurations.

FOCUS (Kasper, Land, Teunter 2023) blends five shop-state mechanisms. Because
it needs shop-wide state, it is wired by build_focus_system. This gallery
compares a few weight vectors against an FCFS baseline on one seeded shop.

Run: uv run python examples/gallery_dispatching_focus.py
"""

from __future__ import annotations

from simulatte.builders import build_focus_system, build_immediate_release_system
from simulatte.dispatching_rules import first_come_first_served
from simulatte.distributions import Uniform
from simulatte.environment import Environment
from simulatte.scenario import Scenario

SEED = 42
HORIZON = 800.0

# (label, focus_weights or None for the FCFS baseline)
CONFIGS = [
    ("FCFS baseline", None),
    ("FOCUS beta-dormant", (0.25, 0.25, 0.25, 0.25, 0.0)),
    ("FOCUS SPT-heavy", (0.6, 0.1, 0.1, 0.1, 0.1)),
    ("FOCUS balanced", (0.2, 0.2, 0.2, 0.2, 0.2)),
]


def metrics(shop_floor) -> tuple[int, float, float, float]:
    done = shop_floor.jobs_done
    n = len(done)
    avg_tis = shop_floor.average_time_in_system
    tardiness = [max(0.0, j.lateness) for j in done]
    mean_tard = sum(tardiness) / n if n else 0.0
    pct_tardy = 100.0 * sum(1 for t in tardiness if t > 0) / n if n else 0.0
    return n, avg_tis, mean_tard, pct_tardy


def run_config(weights) -> tuple[int, float, float, float]:
    with Environment(seed=SEED) as env:
        scenario = Scenario(due_date_offset=Uniform(10.0, 18.0))
        if weights is None:
            _, _s, shop_floor, _, _ = build_immediate_release_system(
                env=env, scenario=scenario, priority_policies=first_come_first_served
            )
        else:
            _, _s, shop_floor, _, _ = build_focus_system(env=env, scenario=scenario, focus_weights=weights)
        env.run(until=HORIZON)
        return metrics(shop_floor)


def main() -> None:
    print("FOCUS system-state dispatching (immediate release, seed=42)")
    print(f"{'Config':<20}{'Done':>6}{'AvgTIS':>9}{'MeanTard':>10}{'%Tardy':>8}")
    for label, weights in CONFIGS:
        n, tis, mt, pt = run_config(weights)
        print(f"{label:<20}{n:>6}{tis:>9.2f}{mt:>10.2f}{pt:>7.1f}%")


if __name__ == "__main__":
    main()
```

On your machine, from a checkout of the repository:

```bash
uv run python examples/gallery_dispatching_focus.py
```

## Output

```text
FOCUS system-state dispatching (immediate release, seed=42)
Config                Done   AvgTIS  MeanTard  %Tardy
FCFS baseline         1162    18.69      7.45   59.6%
FOCUS beta-dormant    1164    12.28      1.64   33.9%
FOCUS SPT-heavy       1164    10.69      2.09   21.5%
FOCUS balanced        1164    13.58      2.88   41.4%
```

## Reading the output

`AvgTIS` is the mean time on the shop floor, `MeanTard` the mean tardiness and `%Tardy` the share of jobs
completed after their due date. The due dates are those of the other dispatching galleries, and the first row is
the FCFS row of the [stateless gallery](dispatching-stateless.md).

- **Every set of weights beats first come first served** on the time on the floor and on tardiness.
- **`(0.6, 0.1, 0.1, 0.1, 0.1)`, mostly shortest processing time**, has the shortest time on the floor, 10.69,
  and the fewest tardy jobs, 21.5 %.
- **`(0.25, 0.25, 0.25, 0.25, 0.0)`, the default**, leaves WIP balancing off and has the lowest mean tardiness,
  1.64.
- **`(0.2, 0.2, 0.2, 0.2, 0.2)`, all five**, is the weakest of the three: the weight given to WIP balancing is
  taken from the mechanisms that shorten the queues.
