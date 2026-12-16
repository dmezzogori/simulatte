# Release control and dispatching

This tutorial adds the two controls of a job shop to the shop of the previous tutorial: a pre-shop pool with a
release rule, which decides when a job enters the shop floor, and a dispatching rule, which decides the order of
each machine's queue. After it you can write both kinds of rule yourself and replace yours with one of the
library's.

You need [Build a shop by hand](basic-manufacturing-system.md), whose last program is the starting point. Every
block runs in your browser: press **Run**.

## 1. A pool and a release rule

In the shop as you left it every job goes to the floor when it arrives, 18 % of the jobs are late, and a job
spends ten time units on the floor. A `PreShopPool` holds arriving jobs until something releases them. The pool
decides nothing: you register functions that it calls when a job arrives, and that the shop floor calls when a
machine finishes an operation.

Write a rule that keeps at most six jobs on the floor. Replace `shop.py` with:

```python { .run }
from simulatte import Environment
from simulatte.distributions import Exponential, PureJobShopRouting, Uniform
from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

WIP_CAP = 6

env = Environment(seed=42)
shop_floor = ShopFloor(env=env)
servers = [Server(env=env, capacity=1, shopfloor=shop_floor, name=name) for name in ("cutting", "welding", "painting")]
psp = PreShopPool(env=env, shopfloor=shop_floor)  # new
router = Router(
    env=env,
    shopfloor=shop_floor,
    servers=servers,
    psp=psp,  # new: arrivals go to the pool
    inter_arrival_distribution=Exponential(1.35),
    sku_distributions={"A": 0.7, "B": 0.3},
    sku_routings={"A": PureJobShopRouting(servers), "B": PureJobShopRouting(servers)},
    sku_service_times={
        "A": {server: Uniform(0.5, 1.5) for server in servers},
        "B": {server: Exponential(1.0) for server in servers},
    },
    due_date_offset_distribution={"A": Uniform(10.0, 20.0), "B": 25.0},
)


def release_under_cap(job, _):
    """Release the oldest jobs of the pool while the floor holds fewer than WIP_CAP jobs."""
    while not psp.empty and len(shop_floor.jobs) < WIP_CAP:
        psp.release(next(iter(psp.jobs)))


psp.on_arrival(release_under_cap)  # called with (job, psp) when a job enters the pool
shop_floor.on_processing_end(release_under_cap)  # called with (job, server) when an operation ends
env.run(until=5000)

done = shop_floor.jobs_done
print(f"jobs completed: {len(done)}, in the pool: {len(psp)}, on the floor: {len(shop_floor.jobs)}")
print(f"mean time on the floor: {shop_floor.average_time_in_system:.2f}")
print(f"mean makespan: {sum(job.makespan for job in done) / len(done):.2f}")
print(f"late jobs: {sum(job.late for job in done) / len(done):.1%}")
print(f"mean utilization: {sum(server.utilization_rate for server in servers) / len(servers):.1%}")
```

```text
jobs completed: 6158, in the pool: 576, on the floor: 6
mean time on the floor: 4.57
mean makespan: 234.13
late jobs: 92.9%
mean utilization: 81.8%
```

The floor is calm: a job spends 4.6 time units on it instead of 10.2. The shop is worse all the same. Hundreds of
jobs wait in the pool, the makespan, which counts the wait in the pool, is over 200, and nearly every job is late.

The utilization shows why: it fell from 90 % to 82 %. When the six jobs on the floor queue at one machine, the
other two stand idle while jobs that start on them wait in the pool. A cap on the number of jobs cannot see that.

## 2. Keep the machines fed

Add two rules that release a job when a machine would otherwise stand idle. The library has the first:
`starvation_avoidance` releases an arriving job whose first machine is idle. Write the second: when a machine
finishes an operation and has nothing else to do, release the oldest job of the pool that starts on it.

Add the import, the function and the two registrations marked `# new`:

```python { .run }
from simulatte import Environment
from simulatte.distributions import Exponential, PureJobShopRouting, Uniform
from simulatte.policies.starvation_avoidance import starvation_avoidance  # new
from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

WIP_CAP = 6

env = Environment(seed=42)
shop_floor = ShopFloor(env=env)
servers = [Server(env=env, capacity=1, shopfloor=shop_floor, name=name) for name in ("cutting", "welding", "painting")]
psp = PreShopPool(env=env, shopfloor=shop_floor)
router = Router(
    env=env,
    shopfloor=shop_floor,
    servers=servers,
    psp=psp,
    inter_arrival_distribution=Exponential(1.35),
    sku_distributions={"A": 0.7, "B": 0.3},
    sku_routings={"A": PureJobShopRouting(servers), "B": PureJobShopRouting(servers)},
    sku_service_times={
        "A": {server: Uniform(0.5, 1.5) for server in servers},
        "B": {server: Exponential(1.0) for server in servers},
    },
    due_date_offset_distribution={"A": Uniform(10.0, 20.0), "B": 25.0},
)


def release_under_cap(job, _):
    """Release the oldest jobs of the pool while the floor holds fewer than WIP_CAP jobs."""
    while not psp.empty and len(shop_floor.jobs) < WIP_CAP:
        psp.release(next(iter(psp.jobs)))


def feed(job, server):  # new
    """Release a job that starts on a machine that has just become idle."""
    waiting = psp.jobs_starting_at(server)
    if server.is_idle and waiting:
        psp.release(waiting[0])


psp.on_arrival(starvation_avoidance)  # new
psp.on_arrival(release_under_cap)
shop_floor.on_processing_end(feed)  # new
shop_floor.on_processing_end(release_under_cap)
env.run(until=5000)

done = shop_floor.jobs_done
print(f"jobs completed: {len(done)}, in the pool: {len(psp)}, on the floor: {len(shop_floor.jobs)}")
print(f"mean time on the floor: {shop_floor.average_time_in_system:.2f}")
print(f"mean makespan: {sum(job.makespan for job in done) / len(done):.2f}")
print(f"late jobs: {sum(job.late for job in done) / len(done):.1%}")
print(f"mean utilization: {sum(server.utilization_rate for server in servers) / len(servers):.1%}")
```

```text
jobs completed: 6708, in the pool: 26, on the floor: 6
mean time on the floor: 4.43
mean makespan: 10.50
late jobs: 18.4%
mean utilization: 89.3%
```

The utilization is back at 89 % and the pool stays short. A job now spends 4.4 time units on the floor and the
rest of its makespan in the pool. The share of late jobs is that of the shop without a pool: this release rule
moved the waiting from the floor to the pool and did not shorten it. Which job waits is the next step.

Several functions can be registered on the same pool and shop floor. They are called in the order of their
registration.

## 3. A dispatching rule

A dispatching rule orders the queue of a machine. It is a function of a job and a server that returns a number,
and the job with the lowest number is served first. The router gives the rule to every job it creates, through
`priority_policies`. Without a rule a queue is served in order of arrival.

To compare rules on the same shop, move the model into a function that takes the rule. The library's
`shortest_processing_time` is one rule; `slack_per_operation` below is one of your own. Replace the file with:

```python { .run }
from simulatte import Environment
from simulatte.dispatching_rules import shortest_processing_time
from simulatte.distributions import Exponential, PureJobShopRouting, Uniform
from simulatte.policies.starvation_avoidance import starvation_avoidance
from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

WIP_CAP = 6


def slack_per_operation(job, server):
    """The time left to the due date, shared among the operations still to do."""
    return (job.due_date - server.env.now) / len(job.unfinished_routing)


def run(rule):
    env = Environment(seed=42)
    shop_floor = ShopFloor(env=env)
    servers = [
        Server(env=env, capacity=1, shopfloor=shop_floor, name=name) for name in ("cutting", "welding", "painting")
    ]
    psp = PreShopPool(env=env, shopfloor=shop_floor)
    Router(
        env=env,
        shopfloor=shop_floor,
        servers=servers,
        psp=psp,
        inter_arrival_distribution=Exponential(1.35),
        sku_distributions={"A": 0.7, "B": 0.3},
        sku_routings={"A": PureJobShopRouting(servers), "B": PureJobShopRouting(servers)},
        sku_service_times={
            "A": {server: Uniform(0.5, 1.5) for server in servers},
            "B": {server: Exponential(1.0) for server in servers},
        },
        due_date_offset_distribution={"A": Uniform(10.0, 20.0), "B": 25.0},
        priority_policies=rule,
    )

    def release_under_cap(job, _):
        while not psp.empty and len(shop_floor.jobs) < WIP_CAP:
            psp.release(next(iter(psp.jobs)))

    def feed(job, server):
        waiting = psp.jobs_starting_at(server)
        if server.is_idle and waiting:
            psp.release(waiting[0])

    psp.on_arrival(starvation_avoidance)
    psp.on_arrival(release_under_cap)
    shop_floor.on_processing_end(feed)
    shop_floor.on_processing_end(release_under_cap)
    env.run(until=5000)

    done = shop_floor.jobs_done
    makespan = sum(job.makespan for job in done) / len(done)
    late = sum(job.late for job in done) / len(done)
    return shop_floor.average_time_in_system, makespan, late


rules = {
    "order of arrival": None,
    "shortest processing time": shortest_processing_time,
    "slack per operation": slack_per_operation,
}
for name, rule in rules.items():
    floor, makespan, late = run(rule)
    print(f"{name:<25} floor {floor:5.2f}   makespan {makespan:5.2f}   late {late:.1%}")
```

```text
order of arrival          floor  4.43   makespan 10.50   late 18.4%
shortest processing time  floor  4.16   makespan  8.78   late 12.6%
slack per operation       floor  4.37   makespan  9.98   late 13.8%
```

Both rules lower the share of late jobs on the same arrivals. Each run starts from `Environment(seed=42)`, and the
rule draws no random number, so the three runs see the same jobs.

A rule is called again for every queued job each time a machine chooses its next job, so a rule that reads the
clock, like `slack_per_operation`, stays current. Keep a rule cheap, and make it depend only on the job, the
server and the state of the simulation: it must not draw random numbers or change anything.
[Dispatching rules](../production/reference.md#dispatching-rules) lists the library's rules and states the
contract.

## 4. A release policy of the library

The library's release policies are classes that register their own functions on the pool and the shop floor when
you construct them. Replace your release rule with SLAR, which releases a job when a machine runs out of work or
when an urgent job waits in the pool. SLAR also sets its own dispatching rule on the router. Replace the file
with:

```python { .run }
from simulatte import Environment
from simulatte.distributions import Exponential, PureJobShopRouting, Uniform
from simulatte.policies.slar import Slar
from simulatte.psp import PreShopPool
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

env = Environment(seed=42)
shop_floor = ShopFloor(env=env)
servers = [Server(env=env, capacity=1, shopfloor=shop_floor, name=name) for name in ("cutting", "welding", "painting")]
psp = PreShopPool(env=env, shopfloor=shop_floor)
router = Router(
    env=env,
    shopfloor=shop_floor,
    servers=servers,
    psp=psp,
    inter_arrival_distribution=Exponential(1.35),
    sku_distributions={"A": 0.7, "B": 0.3},
    sku_routings={"A": PureJobShopRouting(servers), "B": PureJobShopRouting(servers)},
    sku_service_times={
        "A": {server: Uniform(0.5, 1.5) for server in servers},
        "B": {server: Exponential(1.0) for server in servers},
    },
    due_date_offset_distribution={"A": Uniform(10.0, 20.0), "B": 25.0},
)
Slar(shopfloor=shop_floor, psp=psp, router=router, allowance_factor=3.0)  # the whole release control
env.run(until=5000)

done = shop_floor.jobs_done
print(f"jobs completed: {len(done)}, in the pool: {len(psp)}, on the floor: {len(shop_floor.jobs)}")
print(f"mean time on the floor: {shop_floor.average_time_in_system:.2f}")
print(f"mean makespan: {sum(job.makespan for job in done) / len(done):.2f}")
print(f"late jobs: {sum(job.late for job in done) / len(done):.1%}")
```

```text
jobs completed: 6708, in the pool: 23, on the floor: 9
mean time on the floor: 4.92
mean makespan: 10.12
late jobs: 6.6%
```

One line replaces the rules of steps 1 to 3, and the share of late jobs falls again.

## What you built

A shop with a pool, a release rule and a dispatching rule that you wrote, and then the same shop under a release
policy of the library. You saw that a release rule can starve the machines, and that the time on the floor says
little about lateness when jobs wait in a pool.

- [Release policies](../production/reference.md#release-policies) lists the library's policies with their
  parameters, and the builder that makes a whole shop with each.
- [Extend the shop floor](shopfloor-extensibility.md), the next tutorial, adds setup times and a KPI of your own
  to the shop.
- [Comparing release policies](comparing-release-policies.md) measures several policies on one shop.
