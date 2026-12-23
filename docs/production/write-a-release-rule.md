# Write a release rule

This page shows how to put a release rule of your own on a shop that a builder makes: write the function that
releases jobs, choose what calls it, and measure the shop against one with no pool. After it you can try a
release rule without writing a policy class.

You need the [Production control](../guides/production-planning.md) overview.
[Release control and dispatching](../tutorials/release-control-and-dispatching.md) teaches the same parts step by
step on a shop built by hand.

## 1. Start from a shop with a pool

`build_starvation_avoidance_system` builds the shop of a `Scenario` with a pre-shop pool and the smallest release
rule there is: a job is released when its first machine is idle. Rules add up, so yours works beside it, and no
machine stands idle while a job that starts on it waits in the pool.

```python
system = build_starvation_avoidance_system(env=env)
```

`system.psp` is the pool and `system.shop_floor` the shop floor.

## 2. Write the function

A release rule is a function that looks at the pool and calls `psp.release(job)` for the jobs it lets onto the
floor. This one releases a job when its planned release date has come. The planned release date is the due date
less the job's processing times and an allowance of queueing time for each machine it visits:

```python
ALLOWANCE = 3.0  # queueing time allowed for each operation of a job


def release_due(psp):
    """Release the jobs of the pool whose planned release date has come."""
    now = psp.env.now
    for job in list(psp.jobs):
        if job.planned_release_date(allowance=ALLOWANCE) <= now:
            psp.release(job)
```

Iterate over a copy, `list(psp.jobs)`, because a release takes the job out of the pool.
[Writing a release rule](reference.md#writing-a-release-rule) lists what else a rule can read and call.

## 3. Choose what calls it

| You want the rule to run | Use | The function takes |
|---|---|---|
| every so many time units | `env.process(periodic_trigger(psp, interval, f))` | `(psp)` |
| when a job enters the pool | `psp.on_arrival(f)` | `(job, psp)` |
| when a machine finishes an operation | `shop_floor.on_processing_end(f)` | `(job, server)` |

A rule that reads the clock belongs on a clock:

```python
INTERVAL = 5.0  # time between two checks of the pool

env.process(periodic_trigger(system.psp, INTERVAL, release_due))
```

`periodic_trigger` does not call the function while the pool is empty.

## 4. Measure it

Run the shop with the rule and the shop with no pool on the same seed, so that both face the same jobs, and
measure both with `ShopFloorKPIs` after a warm-up. The complete program:

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system, build_starvation_avoidance_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.policies.triggers import periodic_trigger

ALLOWANCE = 3.0  # queueing time allowed for each operation of a job
INTERVAL = 5.0  # time between two checks of the pool


def release_due(psp):
    """Release the jobs of the pool whose planned release date has come."""
    now = psp.env.now
    for job in list(psp.jobs):
        if job.planned_release_date(allowance=ALLOWANCE) <= now:
            psp.release(job)


def run(with_rule):
    with Environment(seed=42) as env:
        env.configure_kpis(warmup=500)
        if with_rule:
            system = build_starvation_avoidance_system(env=env)
            env.process(periodic_trigger(system.psp, INTERVAL, release_due))
        else:
            system = build_immediate_release_system(env=env)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=5000)
        return {name.split("/")[1]: value for name, value in kpis.scalars().items()}


print(f"{'release':<12}{'makespan':>9}{'tardy':>8}{'tardiness':>11}{'jobs on floor':>15}")
for name, with_rule in {"immediate": False, "your rule": True}.items():
    k = run(with_rule)
    print(
        f"{name:<12}{k['makespan']:>9.2f}{k['tardy_fraction']:>8.1%}{k['tardiness']:>11.2f}{k['jobs_in_system']:>15.2f}"
    )
```

```text
release      makespan   tardy  tardiness  jobs on floor
immediate       19.87   11.3%       1.77          30.52
your rule       19.87   13.1%       1.49          15.94
```

The rule takes about half of the jobs off the floor and leaves the makespan where it was: the waiting has moved to
the pool. A rule earns more than that when it also chooses which job to release, as the library's policies do.

## See also

- [Release policies](reference.md#release-policies): the rules of the library's policies, to compare yours with.
- [Release: triggers and starvation avoidance](../examples/release-triggers.md): a gallery of two minimal rules.
- [Many seeds with Runner](../tutorials/multi-run-experiments.md): one seed is one sample; repeat the comparison
  before you conclude.
