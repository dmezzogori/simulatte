# Extend the shop floor

This tutorial adds behaviour of your own to the shop of the first tutorial: a setup time when a machine changes
product, a function called when a job finishes, a KPI that the library does not compute, and another way to
measure the load of the machines. After it you can change what happens around an operation and measure what you
need, without subclassing anything of the shop floor.

You need [Build a shop by hand](basic-manufacturing-system.md), whose last program is the starting point. Every
block runs in your browser: press **Run**.

## 1. A setup time

A hook is a function that the shop floor calls for every operation of every job, with the job, the server, the
index of the operation in the job's routing and its processing time. A hook given as `on_before_operation` runs
when the job has the machine and before the processing starts. If the hook is a generator, the shop floor waits
for the events it yields, and the machine stays taken meanwhile.

Write a hook that takes 0.1 time units when a machine changes product. It must remember the last product of each
machine, so make it a method of a small class. Replace `shop.py` with:

```python { .run }
from simulatte import Environment
from simulatte.distributions import Exponential, PureJobShopRouting, Uniform
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import ShopFloor


class Changeover:
    """A setup of `duration` before an operation whose product differs from the machine's last one."""

    def __init__(self, duration):
        self.duration = duration
        self.last_product = {}
        self.count = 0

    def before_operation(self, job, server, op_index, processing_time):
        if self.last_product.get(server) not in (None, job.sku):
            self.count += 1
            yield server.env.timeout(self.duration)
        self.last_product[server] = job.sku


changeover = Changeover(duration=0.1)

env = Environment(seed=42)
shop_floor = ShopFloor(env=env, on_before_operation=changeover.before_operation)  # new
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
print(f"jobs completed: {len(done)}, setups: {changeover.count}")
print(f"mean time on the floor: {shop_floor.average_time_in_system:.2f}")
print(f"late jobs: {sum(job.late for job in done) / len(done):.1%}")
print(f"mean utilization: {sum(server.utilization_rate for server in servers) / len(servers):.1%}")
```

```text
jobs completed: 6694, setups: 5600
mean time on the floor: 15.03
late jobs: 34.7%
mean utilization: 89.2%
```

A setup of a tenth of a time unit, less than one operation in two, raises the time on the floor from 10.2 to
15.0 and the share of late jobs from 18 % to 35 %: at 90 % utilization the shop has little capacity to spare.
The utilization printed has barely moved, because `utilization_rate` counts processing time only.

A hook is either a generator, like this one, or a plain function that returns nothing; a hook that returns
anything else raises `TypeError`. `on_after_operation` takes hooks that run when the processing ends, with the
machine still taken.

## 2. A callback and a KPI of your own

Two more extension points observe the shop instead of changing it:

- `on_job_finished` takes a function called with each job that completes its routing.
- A collector listens to the events of the simulation and turns them into KPIs. `ShopFloorKPIs` is one. You write
  another by subclassing `Collector`: declare the KPI, name the events to receive, and record an observation for
  each.

Count the late jobs of each product with a callback, and measure the worst lateness with a collector. Add the
lines marked `# new`:

```python { .run }
from typing import ClassVar  # new

from simulatte import Environment
from simulatte.distributions import Exponential, PureJobShopRouting, Uniform
from simulatte.kpi import KPI, Collector  # new
from simulatte.router import Router
from simulatte.server import Server
from simulatte.shopfloor import JobFinished, ShopFloor  # new: JobFinished


class Changeover:
    """A setup of `duration` before an operation whose product differs from the machine's last one."""

    def __init__(self, duration):
        self.duration = duration
        self.last_product = {}
        self.count = 0

    def before_operation(self, job, server, op_index, processing_time):
        if self.last_product.get(server) not in (None, job.sku):
            self.count += 1
            yield server.env.timeout(self.duration)
        self.last_product[server] = job.sku


class WorstLateness(Collector):  # new
    """The largest lateness among the jobs completed after the warm-up."""

    kpis: ClassVar = (KPI("worst_lateness", unit="time", aggregation="max"),)
    subscribes: ClassVar = (JobFinished,)
    scope_field: ClassVar = "shopfloor"

    def on_event(self, event):
        self.observe("worst_lateness", event.lateness)


late = {"A": 0, "B": 0}  # new


def count_late(job):  # new
    if job.late:
        late[job.sku] += 1


changeover = Changeover(duration=0.1)

env = Environment(seed=42)
env.configure_kpis(warmup=500)  # new
shop_floor = ShopFloor(
    env=env,
    on_before_operation=changeover.before_operation,
    on_job_finished=count_late,  # new
)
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
worst = WorstLateness(shop_floor).attach(env)  # new: before the run
env.run(until=5000)

print(f"late jobs by product: {late}")
for name, value in worst.scalars().items():
    print(f"{name}: {value:.2f}")
```

```text
late jobs by product: {'A': 1941, 'B': 384}
shopfloor-0/worst_lateness: 48.69
```

The collector has three class attributes. `kpis` declares the KPI and how its observations are aggregated.
`subscribes` names the event classes that `on_event` receives. `scope_field` names the field of the event that
holds the owner's id, so a collector attached to one shop floor ignores the jobs of another.

`observe` keeps an observation only when it is made after the warm-up, so the KPI covers the same window as those
of `ShopFloorKPIs`. The callback counts every job, the warm-up included.

A collector only observes: it reads the event and must not change the model, schedule anything or draw a random
number. The result is named `<owner>/<name>`; this shop floor has no `name=`, so its id is `shopfloor-0`.

## 3. Another measure of load

The shop floor keeps a load for each machine in `shop_floor.wip`: the processing time of the jobs on the floor
that still have to visit it. Release policies read it. A WIP strategy decides how that load is counted, and you
choose it with `wip_strategy=`.

This small program adds the three jobs of the first tutorial to two shop floors and prints the load before
anything runs:

```python { .run }
from simulatte import Environment
from simulatte.job import ProductionJob
from simulatte.server import Server
from simulatte.shopfloor import CorrectedWIPStrategy, ShopFloor, StandardWIPStrategy

for strategy in (StandardWIPStrategy(), CorrectedWIPStrategy()):
    env = Environment(seed=42)
    shop_floor = ShopFloor(env=env, wip_strategy=strategy)
    cutting = Server(env=env, capacity=1, shopfloor=shop_floor, name="cutting")
    welding = Server(env=env, capacity=1, shopfloor=shop_floor, name="welding")
    jobs = [
        ProductionJob(env=env, sku="A", servers=[cutting, welding], processing_times=[5.0, 3.0], due_date=12.0),
        ProductionJob(env=env, sku="A", servers=[cutting, welding], processing_times=[4.0, 2.0], due_date=12.0),
        ProductionJob(env=env, sku="B", servers=[welding], processing_times=[6.0], due_date=10.0),
    ]
    for job in jobs:
        shop_floor.add(job)
    load = {server.id: value for server, value in shop_floor.wip.items()}
    print(f"{type(strategy).__name__}: {load}")
```

```text
StandardWIPStrategy: {'cutting': 9.0, 'welding': 11.0}
CorrectedWIPStrategy: {'cutting': 9.0, 'welding': 8.5}
```

`StandardWIPStrategy`, the default, counts the whole processing time of every operation to come: welding carries
3 + 2 + 6. `CorrectedWIPStrategy` divides the time of an operation by its position in what is left of the job's
routing, so the two jobs that reach welding second count for half: 1.5 + 1 + 6. Work that is still upstream
weighs less, and the load of a machine is closer to what it will soon have to do.

The library's workload policies set the corrected strategy themselves. A strategy of your own is a class with
the two methods of [`WIPStrategy`](../api/core.md).

## What you built

A shop with a sequence-dependent setup, a callback, a collector with a KPI of its own, and a choice of WIP
strategy. [Extension points](../production/reference.md#extension-points-of-the-shop-floor) lists every hook
with its arguments and the moment it is called, and
[Collectors](../production/reference.md#collectors) the collectors the library provides.

The next tutorial, [Comparing release policies](comparing-release-policies.md), goes back to release control and
measures the library's policies on this shop.
