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
"""The two release policies that limit the number of jobs on the floor, compared on one seed.

ConWIP keeps at most a fixed number of jobs on the floor. DRACO takes release and dispatching as one decision
for each machine. Every run has the same seed, so both policies face the same jobs.

Run: python gallery_release_wip.py
"""

from __future__ import annotations

from simulatte import Environment
from simulatte.builders import build_conwip_system, build_draco_system
from simulatte.collectors import ShopFloorKPIs

SEED = 42
WARMUP = 200.0
UNTIL = 1200.0

# Each row is a builder and the parameters of its policy.
POLICIES = {
    "ConWIP": (build_conwip_system, {"wip_cap": 18}),
    "DRACO": (build_draco_system, {"wip_target": 8, "loop_target": 4}),
}


def run(build, **parameters) -> dict[str, float]:
    """Run the default shop under one policy and return its KPIs without the owner's prefix."""
    with Environment(seed=SEED) as env:
        env.configure_kpis(warmup=WARMUP)
        system = build(env=env, **parameters)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=UNTIL)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


def main() -> None:
    print(f"{'policy':<8}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}{'throughput':>12}")
    for name, (build, parameters) in POLICIES.items():
        k = run(build, **parameters)
        print(
            f"{name:<8}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}"
            f"{k['jobs_in_system']:>15.2f}{k['throughput']:>12.3f}"
        )


if __name__ == "__main__":
    main()
```

To run it on your machine, download the script into your project:

```bash
curl -O https://raw.githubusercontent.com/dmezzogori/simulatte/main/examples/gallery_release_wip.py
python gallery_release_wip.py
```

## Output

```text
policy   makespan   tardy  tardiness  jobs on floor  throughput
ConWIP      48.82   83.4%      11.83          18.00       1.436
DRACO       12.33    1.2%       0.18          11.40       1.488
```

## Reading the output

The columns are KPIs of `ShopFloorKPIs`, measured after a warm-up of 200 time units. `makespan` is the mean
time from a job's arrival to its completion, `tardy` the share of jobs completed after their due date, and
`tardiness` the mean delay, counting zero for a job on time. `jobs on floor` is the mean number of jobs on the shop floor and `throughput`
the number of jobs completed per time unit.

- **ConWIP with a cap of 18 is too tight for this shop.** The floor stays at the cap and completes 1.44 jobs per
  time unit, fewer than arrive, so the pool grows for the whole run: the makespan is 48.82 and 83.4 % of the
  jobs are tardy.
- **DRACO keeps 11.40 jobs on the floor with 1.2 % tardy** and a makespan of 12.33. It chooses which job to
  release for each machine, where ConWIP counts jobs on the whole floor.

A cap under what the load needs releases jobs more slowly than they arrive, so the pool grows and most jobs are
late. Change `wip_cap` in the program to see both sides: a lower cap is far worse, a higher one approaches a
shop with no pool.
