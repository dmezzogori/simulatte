# Many seeds with Runner

This tutorial repeats the comparison of two release policies over many seeds, puts a confidence interval on their
difference, and then runs the seeds in parallel. After it you can say whether one policy is better than another
on your shop, and by how much.

It is the last tutorial of the series, after [Comparing release policies](comparing-release-policies.md). The
[Quickstart](../introduction/quickstart.md#3-several-seeds) introduces `Runner`. Steps 1 and 2 run in your
browser: press **Run**.

## 1. Two policies, ten seeds

`Runner` calls a function of yours once per seed with a fresh `Environment(seed=seed)`, runs the environment, and
passes what your function returned to `extract_fn`. Write one such function for each policy, on the shop of the
previous tutorial. Make an empty file, `seeds.py`, and write:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system, build_lumscor_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.distributions import Deterministic, Exponential, Uniform
from simulatte.runner import Runner
from simulatte.scenario import Scenario, SkuFamily
from simulatte.statistics import summarize

SHOP = Scenario(
    n_servers=3,
    target_utilization=0.90,
    families=(
        SkuFamily(name="A", weight=0.7, service_time=Uniform(0.5, 1.5), due_date_offset=Uniform(10.0, 20.0)),
        SkuFamily(name="B", weight=0.3, service_time=Exponential(1.0), due_date_offset=Deterministic(25.0)),
    ),
)
SEEDS = list(range(1, 11))


def immediate(env: Environment) -> ShopFloorKPIs:
    env.configure_kpis(warmup=500)
    system = build_immediate_release_system(env=env, scenario=SHOP)
    return ShopFloorKPIs(system.shop_floor).attach(env)


def lumscor(env: Environment) -> ShopFloorKPIs:
    env.configure_kpis(warmup=500)
    system = build_lumscor_system(env=env, scenario=SHOP, check_timeout=5.0, wl_norm_level=4.0, allowance_factor=2)
    return ShopFloorKPIs(system.shop_floor).attach(env)


def makespan(kpis: ShopFloorKPIs) -> float:
    return kpis.scalars()["shopfloor/makespan"]


results = {}
for build in (immediate, lumscor):
    runner = Runner(builder=build, seeds=SEEDS, extract_fn=makespan, progress=False)
    results[build.__name__] = runner.run(until=5500)

for name, values in results.items():
    estimate = summarize(values)
    print(f"{name:<10} makespan {estimate.mean:.2f}, 95 % interval {estimate.lower:.2f} to {estimate.upper:.2f}")
```

```text
immediate  makespan 13.95, 95 % interval 12.53 to 15.37
lumscor    makespan 13.37, 95 % interval 11.94 to 14.80
```

`runner.run` returns one value per seed, in the order of the seeds. `summarize`, of `simulatte.statistics`, gives
their mean and a t interval: each seed is one independent replication.

The mean under LUMS COR is lower, but the two intervals overlap almost entirely. From these two lines alone you
could not say that the policy shortens the makespan.

## 2. Pair the runs by seed

The intervals are wide because the seeds differ a great deal: some draw a busy shop and some a quiet one. Both
policies ran on the same ten seeds, though, and with the same seed they face the same jobs. Compare them seed by
seed, and that variation cancels. Add at the end of the file:

```python
from simulatte.statistics import paired

for seed, a, b in zip(SEEDS, results["immediate"], results["lumscor"]):
    print(f"seed {seed:>2}: immediate {a:5.2f}, lumscor {b:5.2f}, difference {b - a:+.2f}")

difference = paired(dict(zip(SEEDS, results["immediate"])), dict(zip(SEEDS, results["lumscor"]))).estimate
print(f"lumscor - immediate: {difference.mean:+.2f}, 95 % interval {difference.lower:+.2f} to {difference.upper:+.2f}")
```

```text
seed  1: immediate 13.56, lumscor 13.00, difference -0.56
seed  2: immediate 12.97, lumscor 12.71, difference -0.27
seed  3: immediate 12.86, lumscor 12.17, difference -0.69
seed  4: immediate 15.89, lumscor 15.07, difference -0.82
seed  5: immediate 14.26, lumscor 13.47, difference -0.79
seed  6: immediate 12.34, lumscor 11.72, difference -0.61
seed  7: immediate 11.52, lumscor 11.02, difference -0.50
seed  8: immediate 13.90, lumscor 13.48, difference -0.42
seed  9: immediate 13.68, lumscor 12.96, difference -0.72
seed 10: immediate 18.51, lumscor 18.11, difference -0.40
lumscor - immediate: -0.58, 95 % interval -0.71 to -0.45
```

LUMS COR has the shorter makespan on every seed, and the interval of the difference is far from zero: the policy
shortens the makespan by about half a time unit.
`paired` takes two mappings from a replication's index to its value and returns the differences, second minus
first, with their estimate.

This works because the random streams of a shop do not depend on its release policy. It stops working if a
policy, or a function you pass to the model, draws from the same streams as the arrivals.

## 3. Run the seeds in parallel

The runs are independent, so they can use every core. Pass `parallel=True` to the runner. Each worker process
imports your file, so every line that starts runs or reads their results must be under
`if __name__ == "__main__":`. A line left outside it runs again in each worker. Replace everything below the
`makespan` function, the lines of step 2 included, with:

```python
from simulatte.statistics import paired

if __name__ == "__main__":
    results = {}
    for build in (immediate, lumscor):
        runner = Runner(builder=build, seeds=SEEDS, extract_fn=makespan, parallel=True, progress=False)
        results[build.__name__] = runner.run(until=5500)

    for name, values in results.items():
        estimate = summarize(values)
        print(f"{name:<10} makespan {estimate.mean:.2f}, 95 % interval {estimate.lower:.2f} to {estimate.upper:.2f}")

    for seed, a, b in zip(SEEDS, results["immediate"], results["lumscor"]):
        print(f"seed {seed:>2}: immediate {a:5.2f}, lumscor {b:5.2f}, difference {b - a:+.2f}")

    difference = paired(dict(zip(SEEDS, results["immediate"])), dict(zip(SEEDS, results["lumscor"]))).estimate
    print(
        f"lumscor - immediate: {difference.mean:+.2f}, 95 % interval {difference.lower:+.2f} to {difference.upper:+.2f}"
    )
```

This block has no Run button: the browser's Python cannot start processes. On your machine it prints the lines
of steps 1 and 2, digit for digit, since a run depends on its seed and not on the process it runs in.

Two rules follow from the worker processes:

- The builder and `extract_fn` are functions defined at the top level of the file. A `lambda` or a function
  defined inside another cannot be sent to a worker.
- `extract_fn` runs in the worker and its result is sent back, so return numbers, strings, lists or dictionaries,
  not the shop.

`n_jobs` sets the number of workers; the default is one per core. Without `progress=False` the runner shows a
progress bar when it runs in a terminal.

## What you built

A comparison of two policies over ten replications with common random numbers, an interval on their difference,
and the same runs in parallel.

`Runner` is the short way to repeat a model that lives in one file. For a comparison you want to keep, with
configurations, replications, results stored on disk and intervals for every KPI, use
[Experiments and comparisons](../observe/experiments.md). [Troubleshooting](../guides/troubleshooting.md) lists the mistakes that
are easy to make in a production model.
