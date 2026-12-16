# Release: WIP cap

This gallery runs the two release policies that limit the number of jobs on the floor, ConWIP and DRACO, on one
seed. After it you can build a shop under either and know why a cap on the number of jobs must be sized.

You need the [Production control](../guides/production-planning.md) overview. The program runs in your browser:
press **Run**.

## The policies

- **ConWIP**, `build_conwip_system(wip_cap=)`, keeps at most `wip_cap` jobs on the floor. It releases the job
  with the earliest due date whenever the floor holds fewer.
- **DRACO**, `build_draco_system(wip_target=, loop_target=)`, takes release and dispatching as one decision. When
  a machine finishes an operation, it scores the jobs of its queue and the jobs of the pool that start on it,
  and processes the best next. Its dispatching part is [FOCUS](dispatching-focus.md).

[Release policies](../production/reference.md#release-policies) states the rules and parameters of each.

## The program

```python { .run }
"""WIP-cap release policies compared on one seeded shop.

ConWIP (constant WIP, EDD release) vs DRACO (non-hierarchical WIP control that
merges release, authorisation, and dispatching). Both keep shop WIP near a
target; DRACO additionally governs dispatching with FOCUS internally.

Run: uv run python examples/gallery_release_wip.py
"""

from __future__ import annotations

from simulatte.builders import build_conwip_system, build_draco_system
from simulatte.environment import Environment

SEED = 42
HORIZON = 800.0

SYSTEMS = {
    "ConWIP": lambda env: build_conwip_system(env=env, wip_cap=18),
    "DRACO": lambda env: build_draco_system(env=env, wip_target=8, loop_target=4),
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
    print("WIP-cap release policies (seed=42)")
    print(f"{'Policy':<8}{'Done':>6}{'AvgTIS':>9}{'MeanTard':>10}{'%Tardy':>8}")
    for name, builder in SYSTEMS.items():
        n, tis, mt, pt = run_system(builder)
        print(f"{name:<8}{n:>6}{tis:>9.2f}{mt:>10.2f}{pt:>7.1f}%")


if __name__ == "__main__":
    main()
```

On your machine, from a checkout of the repository:

```bash
uv run python examples/gallery_release_wip.py
```

## Output

```text
WIP-cap release policies (seed=42)
Policy    Done   AvgTIS  MeanTard  %Tardy
ConWIP    1105    12.60      6.71   62.0%
DRACO     1164     7.84      0.21    1.3%
```

## Reading the output

`AvgTIS` is the mean time on the shop floor, `MeanTard` the mean tardiness and `%Tardy` the share of jobs
completed after their due date.

- **ConWIP with a cap of 18 is too tight for this shop.** The floor stays at the cap, about 50 jobs wait in the
  pool at the end, and 62.0 % of the jobs are tardy.
- **DRACO completes 1,164 jobs with 1.3 % tardy** and a shorter time on the floor, 7.84. It chooses which job to
  release for each machine, where ConWIP counts jobs on the whole floor.

A cap under what the load needs releases jobs more slowly than they arrive, so the pool grows and most jobs are
late. Change `wip_cap` in the program to see both sides: a lower cap is far worse, a higher one approaches a
shop with no pool.
