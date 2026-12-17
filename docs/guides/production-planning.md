# Production control

Simulatte's production model is a job shop: jobs arrive at random, each with a routing through some of the
machines and a due date, and wait in queues for the machines they need. Two controls decide how the shop
performs. A release policy holds arriving jobs in a pool and decides when each enters the shop floor. A
dispatching rule decides which job of a queue a machine takes next.

This page says what the model contains, runs a small comparison, and lists the release policies and dispatching
rules of the library. The model is for you if you study order release, workload control or dispatching, or need
a shop as the source and destination of the pallets of an [intralogistics](../intralogistics/index.md) model.

You need Simulatte [installed](../introduction/installation.md). The [Quickstart](../introduction/quickstart.md)
runs a first shop.

## The flow of a job

```mermaid
graph LR
    R["Router"] --> P["Pre-shop pool"]
    P -->|release policy| F["Shop floor"]
    R -.->|no pool| F
    F --> Q["Queue"]
    Q -->|dispatching rule| M["Machine"]
    M -->|next operation| Q
```

- The **router** creates jobs. It draws the time between arrivals, the product of each job, its routing, its
  processing times and its due date.
- The **pre-shop pool** holds the jobs that have arrived and are not yet released. The API calls it `psp`. A
  shop without a pool sends every job to the floor at once.
- The **release policy** takes jobs from the pool: on a clock, when a machine runs out of work, or when the load
  of the machines allows it.
- The **shop floor** moves a released job through its routing. At each machine the job queues, is processed, and
  goes to the next.
- The **dispatching rule** orders each queue again every time a machine chooses its next job.

A `Scenario` describes the shop and its demand, and a builder makes all of these from it for one release policy.

## A small example

This program runs the library's default shop, six machines at 90 % utilization, twice with the same seed: once
with no pool and once under the release policy SLAR.

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system, build_slar_system
from simulatte.collectors import ShopFloorKPIs
from simulatte.scenario import Scenario


def run(build, **parameters):
    with Environment(seed=42) as env:
        env.configure_kpis(warmup=500)
        system = build(env=env, scenario=Scenario(), **parameters)
        kpis = ShopFloorKPIs(system.shop_floor).attach(env)
        env.run(until=5000)
        return kpis.scalars()


for name, kpis in {
    "immediate release": run(build_immediate_release_system),
    "SLAR": run(build_slar_system, allowance_factor=3.0),
}.items():
    jobs = kpis["shopfloor/jobs_in_system"]
    makespan = kpis["shopfloor/makespan"]
    tardy = kpis["shopfloor/tardy_fraction"]
    print(f"{name:<18} jobs on the floor {jobs:5.1f}   makespan {makespan:5.1f}   tardy {tardy:.1%}")
```

```text
immediate release  jobs on the floor  30.5   makespan  19.9   tardy 11.3%
SLAR               jobs on the floor  16.0   makespan  18.9   tardy 3.6%
```

Both runs face the same jobs, since the seed fixes the arrivals. Under SLAR the floor holds fewer jobs and fewer
of them are completed after their due date; the makespan counts the wait in the pool.

## Release policies

Each policy has a builder in `simulatte.builders` and a class in `simulatte.policies`.

| Policy | Builder | Releases a job |
|---|---|---|
| Immediate release | `build_immediate_release_system` | on arrival; there is no pool |
| [LUMS COR](../production/reference.md#lums-cor) | `build_lumscor_system` | at a periodic check, while the load of its machines stays under a norm |
| [SLAR](../production/reference.md#slar) | `build_slar_system` | when a machine runs out of work, or the job is urgent |
| [SLAR-Limit](../production/reference.md#slar-limit) | `build_slar_limit_system` | as SLAR, with a load norm on urgent jobs |
| [Continuous release](../production/reference.md#continuous-release) | `build_continuous_release_system` | at any completion, while the load stays under a norm |
| [ConWIP](../production/reference.md#conwip) | `build_conwip_system` | while the floor holds fewer jobs than a cap |
| [DRACO](../production/reference.md#draco) | `build_draco_system` | when it wins the machine's next choice, taken over the queue and the pool together |

You can also write a release rule as a function, as
[Release control and dispatching](../tutorials/release-control-and-dispatching.md) does.

## Dispatching rules

A dispatching rule is a function of a job and a server; the lowest value is served first. The rules of
`simulatte.dispatching_rules`:

| Family | Rules |
|---|---|
| Processing time and order of arrival | `shortest_processing_time`, `first_come_first_served` |
| Due date | `earliest_due_date`, `operational_due_date`, `modified_operational_due_date` |
| Slack | `critical_ratio`, `planned_slack_time`, `slack_per_remaining_operation` |
| Load of the next machine | `work_in_next_queue` |
| Tardiness cost | `apparent_tardiness_cost`, `cost_over_time` |
| Composite | `raghu_rajendran` |
| State of the whole shop | `Focus` |

[Dispatching rules](../production/reference.md#dispatching-rules) says what each serves first and how a rule of
your own must behave.

## Where to go next

**Tutorials**, a series that grows one shop:

1. [Build a shop by hand](../tutorials/basic-manufacturing-system.md): machines, jobs and a router, without a
   builder.
2. [Release control and dispatching](../tutorials/release-control-and-dispatching.md): a pool, a release rule
   and a dispatching rule of your own.
3. [Extend the shop floor](../tutorials/shopfloor-extensibility.md): setup times, callbacks and a KPI of your
   own.
4. [Comparing release policies](../tutorials/comparing-release-policies.md): the library's policies on one shop.
5. [Many seeds with Runner](../tutorials/multi-run-experiments.md): replications and an interval on a
   difference.

**How-to**: [Write a release rule](../production/write-a-release-rule.md) of your own on a shop that a builder
makes.

**Galleries**: [runnable comparisons](../examples/index.md) of every policy and rule on one shop.

**Reference**: [Production control reference](../production/reference.md) for scenarios, builders, policies,
rules, hooks and collectors, and [Troubleshooting](troubleshooting.md) for the mistakes that are easy to make.

To record a shop and watch it, see the [Studio quickstart](../studio/index.md). To compare configurations over
replications with stored results, see [Experiments and comparisons](../observe/experiments.md).
