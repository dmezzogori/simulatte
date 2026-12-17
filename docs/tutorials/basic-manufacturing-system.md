# Build a shop by hand

This tutorial builds a job shop from its parts, without a builder: a shop floor, machines, jobs with a routing,
and then a router that generates jobs at random. After it you know what the objects of a production model are,
what a job records, and how to describe arrivals, routings and processing times.

It is the first of five tutorials that grow one shop. You need Simulatte [installed](../introduction/installation.md)
and the [Quickstart](../introduction/quickstart.md), which runs a ready-made shop. Every block runs in your browser:
press **Run**.

## 1. Two machines and three jobs

Make an empty file, `shop.py`, and write:

```python { .run }
from simulatte import Environment
from simulatte.job import ProductionJob
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

env = Environment(seed=42)
shop_floor = ShopFloor(env=env)
cutting = Server(env=env, capacity=1, shopfloor=shop_floor, name="cutting")
welding = Server(env=env, capacity=1, shopfloor=shop_floor, name="welding")

jobs = [
    ProductionJob(env=env, sku="A", servers=[cutting, welding], processing_times=[5.0, 3.0], due_date=12.0),
    ProductionJob(env=env, sku="A", servers=[cutting, welding], processing_times=[4.0, 2.0], due_date=12.0),
    ProductionJob(env=env, sku="B", servers=[welding], processing_times=[6.0], due_date=10.0),
]
for job in jobs:
    shop_floor.add(job)
env.run()

print(f"the run ends at t = {env.now}")
for job in shop_floor.jobs_done:
    print(
        f"{job.id} ({job.sku}): finished at {job.finished_at}, waited {job.total_queue_time}, lateness {job.lateness}"
    )
for server in (cutting, welding):
    print(f"{server.id}: utilization {server.utilization_rate:.1%}")
```

Run it with `python shop.py`:

```text
the run ends at t = 11.0
job-2 (B): finished at 6.0, waited 0.0, lateness -4.0
job-0 (A): finished at 9.0, waited 1.0, lateness -3.0
job-1 (A): finished at 11.0, waited 5.0, lateness -1.0
cutting: utilization 81.8%
welding: utilization 100.0%
```

The program has four kinds of object:

- The `Environment` is the simulation clock. Every other object takes it as `env`, and objects that share an
  environment are in the same simulation.
- The `ShopFloor` moves each job through its routing and keeps the jobs in progress (`shop_floor.jobs`) and the
  finished ones (`shop_floor.jobs_done`).
- A `Server` is a machine. It works on `capacity` jobs at a time and queues the others. Passing `shopfloor=`
  registers it on the shop floor.
- A `ProductionJob` has a routing (`servers`), one processing time for each machine of the routing, and a due
  date. `shop_floor.add(job)` releases it to its first machine.

The due date is a time on the simulation clock, not a delay. For a job due 12 time units after its creation,
write `due_date=env.now + 12`.

With no `until`, `env.run()` stops when nothing is left to do: here at 11, when the last job leaves welding.

## 2. Read what a job records

`job-2` needs only welding and takes it at time 0, so `job-0`, which leaves cutting at 5, waits one time unit for
welding. `job-1` waits five for cutting and finds welding free. Each job keeps these times. Add at the end of the
file:

```python
job = jobs[1]
print(f"{job.id}: created {job.created_at}, due {job.due_date}, finished {job.finished_at}")
for server in job.servers:
    print(
        f"  {server.id}: entered {job.servers_entry_at[server]}, left {job.servers_exit_at[server]}, "
        f"waited {job.queue_time_at(server)}"
    )
print(f"  makespan {job.makespan}, late: {job.late}")
```

```text
job-1: created 0, due 12.0, finished 11.0
  cutting: entered 0, left 9.0, waited 5.0
  welding: entered 9.0, left 11.0, waited 0.0
  makespan 11.0, late: False
```

A job enters a machine when it joins the queue, so `servers_entry_at` to `servers_exit_at` covers the wait and the
processing. `makespan` runs from the job's creation to its completion, and `lateness` is the completion time minus
the due date: negative for a job that finishes early.

## 3. Random arrivals

A shop with jobs written by hand ends quickly. A `Router` creates jobs for as long as the simulation runs: it draws
the time to the next arrival, the product, the routing, the processing times and the due date. Replace the file
with:

```python { .run }
from simulatte import Environment
from simulatte.distributions import Exponential, PureJobShopRouting, Uniform
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor

env = Environment(seed=42)
shop_floor = ShopFloor(env=env)
servers = [Server(env=env, capacity=1, shopfloor=shop_floor, name=name) for name in ("cutting", "welding", "painting")]

router = Router(
    env=env,
    shopfloor=shop_floor,
    servers=servers,
    psp=None,
    inter_arrival_distribution=Exponential(1.35),
    sku_distributions={"A": 0.7, "B": 0.3},
    sku_routings={"A": PureJobShopRouting(servers), "B": PureJobShopRouting(servers)},
    sku_service_times={
        "A": {server: Uniform(0.5, 1.5) for server in servers},
        "B": {server: Exponential(1.0) for server in servers},
    },
    due_date_offset_distribution={"A": Uniform(10.0, 20.0), "B": 25.0},
)
env.run(until=5000)

done = shop_floor.jobs_done
print(f"jobs completed: {len(done)}, still on the floor: {len(shop_floor.jobs)}")
print(f"mean time on the floor: {shop_floor.average_time_in_system:.2f}")
print(f"late jobs: {sum(job.late for job in done) / len(done):.1%}")
for server in servers:
    print(f"{server.id}: utilization {server.utilization_rate:.1%}, mean queue {server.average_queue_length:.2f}")
```

```text
jobs completed: 6703, still on the floor: 37
mean time on the floor: 10.19
late jobs: 18.2%
cutting: utilization 87.7%, mean queue 3.01
welding: utilization 91.3%, mean queue 4.58
painting: utilization 88.8%, mean queue 3.53
```

The arguments of the router describe the demand:

- `inter_arrival_distribution` is the time between two arrivals. `Exponential(1.35)` has a rate of 1.35 jobs per
  time unit, so a mean of 1 / 1.35.
- `sku_distributions` gives the share of each product: 70 % of the jobs are of product A.
- `sku_routings` gives each product a routing. `PureJobShopRouting(servers)` draws between one and three of the
  machines in a random order. A list of servers is a fixed routing.
- `sku_service_times` gives the processing time of each product on each machine, and
  `due_date_offset_distribution` the delay from a job's arrival to its due date. Each is a distribution or a
  number.
- `psp=None` sends every job straight to the shop floor. The next tutorial puts a pool there.

A job visits two machines on average and each visit takes one time unit on average, so each of the three machines
receives 1.35 x 2 / 3 = 0.9 time units of work per time unit. That is the utilization the run shows, and at 90 %
the queues are long: a job spends about ten time units on the floor for two of processing.

!!! warning "Use distributions, not functions of your own, for random times"
    The router also accepts a function with no arguments in place of a distribution. A distribution draws from a
    random stream of the environment, so the same seed gives the same run. A function that calls the `random`
    module does not, and the run can no longer be reproduced from its seed.

## What you built

A job shop of three machines at 90 % utilization, in which 18 % of the jobs finish late. The next tutorial,
[Release control and dispatching](release-control-and-dispatching.md), holds jobs back in a pool and changes the
order of the queues to lower that share.

`simulatte.builders` and `Scenario` build shops like this one in one call, as the Quickstart does; the
[production control reference](../production/reference.md#scenario) lists what a `Scenario` describes.
