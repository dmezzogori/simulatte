# Production control reference

This page is the reference for production models: what a `Scenario` describes, the builders, the release
policies and dispatching rules with their parameters, the functions you can register on the pool and the shop
floor with the moment each is called, the collectors and `Runner`.

It states facts to look up. To learn the parts in order, follow the tutorials from
[Build a shop by hand](../tutorials/basic-manufacturing-system.md); the signatures of every class are in the
[API reference](../api/core.md).

## Scenario

A `Scenario` (`simulatte.scenario`) describes a shop and its demand. Every builder takes one as `scenario=`.

| Field | Default | Meaning |
|---|---|---|
| `shop_type` | `ShopType.PJS` | the routing of the jobs, see the table below |
| `n_servers` | `6` | number of machines, each of capacity 1 |
| `target_utilization` | `0.90` | utilization the arrival rate is derived from, in (0, 1] |
| `families` | one `SkuFamily()` | the products |
| `due_date_offset` | `Uniform(30.0, 45.0)` | delay from arrival to due date, for a family that sets none |
| `arrival_process` | `Exponential` | called with the arrival rate; returns the distribution of the time between arrivals |
| `arrival_rate` | `None` | jobs per time unit; when given, it replaces the derived rate |

`Scenario()` with no argument is the library's default shop: a pure job shop of six machines at 90 %
utilization. `Scenario.pure_job_shop(...)`, `Scenario.general_flow_shop(...)` and `Scenario.pure_flow_shop(...)`
fix the shop type and take the other fields.

| Shop type | Routing of a job |
|---|---|
| `ShopType.PJS`, pure job shop | between 1 and `n_servers` machines, each at most once, in random order |
| `ShopType.GFS`, general flow shop | the same random choice, visited in the order of the machines |
| `ShopType.PFS`, pure flow shop | every machine, in the order of the machines |

A routing visits each machine at most once, also one of your own: `ProductionJob` raises `ValueError` for a routing
that repeats a machine.

A `SkuFamily` is one product:

| Field | Default | Meaning |
|---|---|---|
| `name` | `"F1"` | the product's name, the `sku` of its jobs |
| `weight` | `1.0` | its share of the arrivals, relative to the other families |
| `service_time` | `TruncatedErlang(rate=2.0, shape=2, max_value=4.0)` | processing time on each machine |
| `due_date_offset` | `None` | delay from arrival to due date; `None` takes the scenario's |
| `twk_allowance_factor` | `None` | when given, the due date is the arrival time plus this factor times the job's total processing time |
| `routing_factory` | `None` | a routing of your own; needs `expected_routing_length` |

**The derived arrival rate.** With `arrival_rate=None` the rate is
`target_utilization x n_servers / (mean routing length x mean processing time)`, averaged over the families by
weight. The mean routing length is `(n_servers + 1) / 2` for the two job-shop types and `n_servers` for the pure
flow shop. `scenario.resolved_arrival_rate()` returns the rate.

!!! warning "`arrival_process` receives a rate"
    The function you give as `arrival_process` is called with the rate and must return a distribution whose mean
    is `1 / rate`. `Exponential` does. `Erlang(rate)` has a mean of `shape / rate`, so it would load the shop to
    a different utilization without an error.

The distributions of `simulatte.distributions` are `Exponential(rate)`, `Erlang(rate, shape)`,
`TruncatedErlang(rate, shape, max_value)`, `LogNormal(mu, sigma)`, `Uniform(low, high)` and `Deterministic(value)`.

## Builders

Each builder of `simulatte.builders` makes a shop floor, the machines of the scenario, a router and, except for
the first two, a pre-shop pool with one release policy. The API calls the pre-shop pool `psp`.

| Builder | Release | Parameters of the policy |
|---|---|---|
| `build_immediate_release_system` | none: no pool | `priority_policies` (a dispatching rule) |
| `build_focus_system` | none: no pool, FOCUS dispatching | `focus_weights` |
| `build_starvation_avoidance_system` | an idle machine gets one job that starts on it: an arriving job, or the oldest of the pool | none |
| `build_lumscor_system` | [LUMS COR](#lums-cor) | `check_timeout`, `wl_norm_level`, `allowance_factor` |
| `build_slar_system` | [SLAR](#slar) | `allowance_factor` |
| `build_slar_limit_system` | [SLAR-Limit](#slar-limit) | `allowance_factor`, `wl_norm_level` |
| `build_continuous_release_system` | [Continuous release](#continuous-release) | `wl_norm_level`, `allowance_factor` (default 2) |
| `build_conwip_system` | [ConWIP](#conwip) | `wip_cap` |
| `build_draco_system` | [DRACO](#draco) | `wip_target`, `loop_target`, `focus_weights`, `total_impact_weights` |

Every builder also takes:

| Argument | Default | Meaning |
|---|---|---|
| `env` | required | the environment |
| `scenario` | `Scenario()` | the shop and its demand |
| `prefix` | `""` | put before every id the builder gives; use different prefixes to build several shops in one environment |
| `default_metrics` | `True` | attach the shop floor's `EMACollector` |
| `collect_workload` | `False` | attach a `CurrentWorkloadCollector` |

`build_immediate_release_system` also takes `collect_time_series` (a `ServerTimeSeries` on each machine).

A builder returns a `BuiltSystem`, a named tuple that also unpacks in this order:

| Field | Holds |
|---|---|
| `psp` | the `PreShopPool`, or `None` for a shop with no pool |
| `servers` | the machines, a tuple |
| `shop_floor` | the `ShopFloor` |
| `router` | the `Router` |
| `policy` | the policy object, or `None` when the builder registers plain functions |

**Ids.** A builder names the machines `wc-0`, `wc-1`, ..., and the others `shopfloor`, `router` and `psp`, each
after `prefix`. An object you construct yourself takes its `name=`, or `server-0`, `shopfloor-0` and so on in
order of creation. Jobs are `job-0`, `job-1`, ... in each environment.

## Release policies

A release policy is a class of `simulatte.policies`. Constructing it registers its functions on the pool and the
shop floor, so construction is all the wiring there is; the builders do it for you. A policy that sets a
dispatching rule sets it on the router, for the jobs created afterwards.

The workload policies measure the load of a machine with `CorrectedWIPStrategy`, which they set on the shop
floor: an operation counts for its processing time divided by its position in what is left of the job's routing.
A `wl_norm` is the highest load a machine may have; give one number for every machine or a dictionary from
server to norm. The builders take one number, `wl_norm_level`.

### LUMS COR

`LumsCor(shopfloor=, psp=, router=, wl_norm=, check_timeout=, allowance_factor=)`, in `simulatte.policies.lumscor`.

Every `check_timeout` time units it goes through the pool in order of planned release date and releases each
job that keeps every machine of its routing at or under its norm. A job's planned release date is its due date
less its total processing time and `allowance_factor` time units for each machine it visits. Between two checks
it prevents starvation:

- when a machine finishes an operation and its queue is empty, the job with the earliest planned release date
  among those that start on it is released;
- when one job is left in the queue, such a job is taken from the pool at once and enters the floor a moment
  later, after the queued job has taken the machine;
- an arriving job whose first machine is idle is released at once.

It sets planned slack time as the dispatching rule.
Thürer et al. (2012), [doi:10.1111/j.1937-5956.2011.01307.x](https://doi.org/10.1111/j.1937-5956.2011.01307.x).

### SLAR

`Slar(shopfloor=, psp=, router=, allowance_factor=2.0)`, in `simulatte.policies.slar`.

SLAR has no periodic check. When a machine finishes an operation, it looks at the jobs of the pool that start on
that machine and does the first of these that applies:

1. The queue is empty: release the most urgent of them, the one with the lowest planned slack time.
2. No queued job is urgent and some of them are: release the urgent one with the shortest first operation. A job
   is urgent when its planned slack time is negative.
3. One job is left in the queue: take the most urgent of them from the pool, to enter the floor a moment later.

An arriving job whose first machine is idle is released at once. SLAR sets planned slack time as the dispatching
rule.

**Planned slack time.** The planned slack time of a job at a machine is the time left to its due date, less
the processing time and an allowance of queueing time for each operation from that machine to the end of the
routing:

```text
planned slack time = (due date - now) - sum of (processing time + allowance_factor) over the operations left
```

A job of the pool is measured at its first machine, so the sum is over its whole routing. A higher
`allowance_factor` lowers the planned slack time, so a job becomes urgent earlier. The dispatching rule
`planned_slack_time(allowance=)` returns the same quantity.

Land and Gaalman (1998), [doi:10.1016/S0925-5273(98)00052-8](https://doi.org/10.1016/S0925-5273(98)00052-8).

### SLAR-Limit

`SlarLimit(shopfloor=, psp=, router=, wl_norm=, allowance_factor=2.0)`, in `simulatte.policies.slar_limit`.

SLAR with a norm on its second rule: the urgent jobs are tried in order of processing time and the first that
keeps every machine of its routing at or under its norm is released. If none fits, the third rule may still
apply. The other rules are SLAR's.
Thürer and Stevenson (2021), [doi:10.1016/j.ijpe.2020.107881](https://doi.org/10.1016/j.ijpe.2020.107881).

### Continuous release

`ContinuousRelease(shopfloor=, psp=, wl_norm=, allowance_factor=2)`, in `simulatte.policies.continuous_release`.

Whenever a machine finishes an operation, it releases the jobs of the pool, in order of planned release date,
that keep every machine of their routing at or under its norm. An arriving job is released at once if its first
machine is idle and the norms allow it. It sets no dispatching rule.
Fernandes and Carmo-Silva (2011), [doi:10.1016/j.ijpe.2010.09.026](https://doi.org/10.1016/j.ijpe.2010.09.026).

### ConWIP

`ConWIP(shopfloor=, psp=, wip_cap=)`, in `simulatte.policies.conwip`.

It keeps at most `wip_cap` jobs on the floor. When a machine finishes an operation or a job arrives, it releases
jobs in order of due date while the floor holds fewer than the cap. It sets no dispatching rule. `wip_cap` is
read at each decision, so you can change `policy.wip_cap` during a run.
Spearman, Woodruff and Hopp (1990), [doi:10.1080/00207549008942761](https://doi.org/10.1080/00207549008942761).

### DRACO

`Draco(shopfloor=, router=, wip_target=, loop_target=, focus_weights=, total_impact_weights=, psp=)`, in
`simulatte.policies.draco`.

DRACO takes release and dispatching as one decision. When a machine finishes an operation, it scores every job
queued at the machine and every job of the pool that starts on it, and the job with the highest score is
processed next, whether it comes from the queue or from the pool.

| Parameter | Default | Meaning |
|---|---|---|
| `wip_target` | required | target number of jobs on the floor |
| `loop_target` | required | target number of jobs between each pair of machines; one number, or with the class a dictionary by pair of servers |
| `total_impact_weights` | `(0.25, 0.25, 0.5)` | weights of the release, authorisation and dispatching parts of the score; they sum to 1 |
| `focus_weights` | `(0.25, 0.25, 0.25, 0.25, 0.0)` | weights of [FOCUS](#focus), which is the dispatching part |

The score of a job at the machine is the weighted sum of three parts, each between 0 and 1. *W* is the number
of jobs queued or in process on the floor.

| Part | Value |
|---|---|
| Release | for a job of the pool, `1 - W / (2 * wip_target)`, at least 0: high while the floor is under its target. For a queued job, `W / (2 * wip_target)`, at most 1 |
| Authorisation | 1 if this is the job's last operation. Otherwise `1 - a / loop_target`, at least 0, where `a` is the number of jobs in process at this machine plus those queued or in process at the job's next machine |
| Dispatching | the [FOCUS](#focus) score of the job at this machine |

An arriving job whose first machine is idle is released without a score, so that an empty shop starts. DRACO
needs machines of capacity 1.
Kasper, Land and Teunter (2023), [doi:10.1016/j.ijpe.2022.108768](https://doi.org/10.1016/j.ijpe.2022.108768).

## Writing a release rule

A release rule of your own is a function registered on the pool or on the shop floor.
[Write a release rule](write-a-release-rule.md) is the how-to, with a complete program.

| Registration | Called with | When |
|---|---|---|
| `psp.on_arrival(f)` | `(job, psp)` | a job enters the pool, inside `psp.add`, before anything else happens at that instant |
| `shop_floor.on_processing_end(f)` | `(job, server)` | an operation ends and the machine is free again; `job.previous_server` is the machine |

Functions registered on the same object are called in the order of their registration. What a rule can do with
the pool:

| Member | Does |
|---|---|
| `psp.jobs` | iterates over the jobs, oldest first |
| `psp.empty`, `len(psp)`, `job in psp` | the state of the pool |
| `psp.jobs_starting_at(server)` | the jobs whose first machine is `server`, oldest first |
| `psp.release(job)` | takes the job out and adds it to the shop floor |
| `psp.remove(job=job)` | takes the job out without releasing it; with no argument, the oldest job |

A subscriber of the event bus cannot make these two calls, nor `psp.add` and `shopfloor.add`: they raise `RuntimeError`.
See [A subscriber only observes](../observe/events-and-kpis.md#listen-to-events).

`simulatte.policies.starvation_avoidance.starvation_avoidance` is a ready function for `psp.on_arrival`: it
releases the arriving job when its first machine is idle.

`simulatte.policies.triggers` has three generators that call a function of yours from a SimPy process. Start one
with `env.process(...)`.

| Trigger | Calls | When |
|---|---|---|
| `periodic_trigger(psp, interval, f)` | `f(psp)` | every `interval` time units, if the pool is not empty |
| `on_arrival_trigger(psp, f)` | `f(job, psp)` | a job enters the pool, after the functions of `psp.on_arrival` |
| `on_completion_trigger(shop_floor, psp, f)` | `f(job, psp)` | an operation ends |

Use `periodic_trigger` for a rule on a clock. For the other two events prefer the registrations of the first
table, which need no process.

## Dispatching rules

A dispatching rule is a function `(job, server) -> float`. The job with the lowest value is served first, and
jobs with equal values in the order they joined the queue.

**Where a rule is given.** `Router(priority_policies=rule)` gives it to every job the router creates.
`build_immediate_release_system(priority_policies=rule)` passes it to the router. A job you construct takes
`priority_policy=rule`, and assigning `job.priority_policy` later changes its place in any queue it waits in.

**When it is called.** A machine calls the rule for every queued job each time a job joins its queue and each
time it becomes free. A rule that depends on the clock or on state of your own is therefore current at every
choice. `server.sort_queue()` re-orders a queue at once.

**The contract.** At one instant and in one state, a rule returns the same value however often it is called. It
draws no random number and changes nothing. A rule that breaks this still runs, and the order of the queue is
then unspecified. The cost of a choice grows with the length of the queue, so keep a rule cheap.

The rules of `simulatte.dispatching_rules`:

| Rule | Name | Serves first |
|---|---|---|
| Shortest processing time | `shortest_processing_time` | the shortest operation at this machine |
| First come first served | `first_come_first_served` | the job that joined the queue first; the same as no rule |
| Earliest due date | `earliest_due_date` | the earliest due date of the job |
| Operational due date | `operational_due_date` | the earliest due date of the operation, the job's allowance being shared equally among its operations |
| Modified operational due date | `modified_operational_due_date` | the larger of the operational due date and now plus the processing time |
| Critical ratio | `critical_ratio` | the lowest ratio of time to the due date over processing time left |
| Work in next queue | `work_in_next_queue` | the job whose next machine has the least work queued |
| Planned slack time | `planned_slack_time(allowance=0.0)` | the least time to the due date after the operations left, each with `allowance` of queueing |
| Slack per remaining operation | `slack_per_remaining_operation(allowance=0.0)` | the least planned slack time per operation left |
| Apparent tardiness cost | `apparent_tardiness_cost(lookahead, avg_processing=None, weight=None)` | the highest weight over processing time, discounted by the slack on a scale of `lookahead` mean processing times |
| Cost over time | `cost_over_time(lookahead, weight=None)` | the highest expected tardiness cost per unit of processing time |
| Raghu and Rajendran | `raghu_rajendran(utilization=None)` | the lowest sum of a processing-time term, a slack term and the work in the next queue, weighted by the machine's utilization |

The first seven are rules: pass the function. The last five are factories: call them with their parameters and
pass what they return. A rule that follows the job's routing returns infinity for a machine the job does not
visit or has left.

The galleries run every rule on one shop: [stateless rules](../examples/dispatching-stateless.md),
[parameterized rules](../examples/dispatching-parameterized.md) and [FOCUS](../examples/dispatching-focus.md).
The [API reference](../api/dispatching-rules.md) gives each formula and its source.

### FOCUS

FOCUS scores a job by five mechanisms, each between 0 and 1, and serves the highest weighted sum first. It reads
the state of the whole shop, so it is a class, `Focus(weights)`, made into a dispatching rule by
`FocusPriorityRule(focus, shopfloor, psp=None)`. `build_focus_system(focus_weights=...)` builds a shop with it.

The weights are a tuple of five numbers between 0 and 1 that sum to 1, in this order:

| Position | Mechanism | Favours |
|---|---|---|
| 1 | shortest processing time | short operations at the machine |
| 2 | starvation response | jobs whose next machine has an empty queue |
| 3 | slack timing | jobs with little or negative slack |
| 4 | pacing | jobs behind the pace their due date asks of each operation |
| 5 | WIP balancing | choices that even the load among the machines |

The default is `(0.25, 0.25, 0.25, 0.25, 0.0)`: WIP balancing is off.

!!! warning "The order is not that of the paper"
    The paper that introduces FOCUS lists WIP balancing second. Here it is fifth. To switch one mechanism off as
    the paper does, set the weight at its position in the table above to 0 and the other four to 0.25.

Kasper, Land and Teunter (2023), [doi:10.1016/j.omega.2022.102726](https://doi.org/10.1016/j.omega.2022.102726).

## Extension points of the shop floor

| Extension point | Given as | Called with | When |
|---|---|---|---|
| before-operation hook | `ShopFloor(on_before_operation=)` or `shop_floor.on_before_operation(f)` | `(job, server, op_index, processing_time)` | the job has the machine; before the processing |
| after-operation hook | `ShopFloor(on_after_operation=)` or `shop_floor.on_after_operation(f)` | the same | the processing has ended and the load is updated; the job still has the machine |
| processing-end function | `shop_floor.on_processing_end(f)` | `(job, server)` | the job has left the machine |
| job-finished function | `ShopFloor(on_job_finished=)` or `shop_floor.on_job_finished(f)` | `(job)` | the job has completed its routing |
| WIP strategy | `ShopFloor(wip_strategy=)` or `shop_floor.set_wip_strategy(s)` | | a job enters the floor; an operation ends |

A hook returns nothing, or is a generator that yields SimPy events, which the shop floor waits for with the
machine taken. Any other return value raises `TypeError`. The constructor takes one function or a list, and
functions of one kind run in the order they were given.

`shop_floor.attach_dispatcher(obj, psp=None)` registers the methods of `obj` that have these names:
`on_before_operation`, `on_after_operation`, `on_job_finished`, `on_processing_end` and, with `psp=`,
`on_psp_arrival`.

`shop_floor.wip` maps each server to its load. `StandardWIPStrategy`, the default, adds the processing time of
every operation to come. `CorrectedWIPStrategy` divides each by its position in what is left of the routing.

## Collectors

A collector listens to the events of a shop and keeps results. Attach one with `Collector(owner).attach(env)`
before the run; `env.collectors` lists those attached. The collectors of `simulatte.collectors`:

| Collector | Owner | Results |
|---|---|---|
| `ShopFloorKPIs` | shop floor | `scalars()`: `makespan`, `lateness`, `tardiness`, `tardy_fraction`, `total_queue_time`, `throughput`, `utilization`, `jobs_in_system`, over the observation window |
| `EMACollector` | shop floor | exponential moving averages over every completed job: `ema_makespan`, `ema_tardy_jobs`, `ema_early_jobs`, `ema_in_window_jobs`, `ema_time_in_psp`, `ema_time_in_shopfloor`, `ema_total_queue_time` |
| `ShopFloorTimeSeries` | shop floor | lists of `(time, value)`: `wip_ts`, `job_count_ts`, `throughput_ts`, `lateness_ts`; `plot_wip()`, `plot_job_count()`, `plot_throughput()`, `plot_lateness()` |
| `CurrentWorkloadCollector` | shop floor | `wip_ts`: the processing time not yet done by the jobs on the floor, whatever the WIP strategy |
| `ServerTimeSeries` | server | `qt` and `ut`, the queue length and the utilization over time; `plot_qt()`, `plot_ut()` |

The plots need Matplotlib, which the `plot` extra installs.

The averages of `EMACollector` are over these values of each completed job:

| Average | Value of a job |
|---|---|
| `ema_makespan` | time from its arrival to its completion |
| `ema_time_in_psp` | time from its arrival to its release from the pool; 0 in a shop with no pool |
| `ema_time_in_shopfloor` | time from joining the queue of its first machine to leaving its last machine |
| `ema_total_queue_time` | the sum of its waits in the queues of the machines |
| `ema_tardy_jobs`, `ema_early_jobs`, `ema_in_window_jobs` | 1 if it finished more than 7 time units after its due date, more than 7 before it, or within 7 of it; else 0 |

Each average starts at 0 and moves by `ema_alpha` times its distance from the value of each job.

**The window.** `env.configure_kpis(warmup=t)` starts the observation window at `t`. The job KPIs of
`ShopFloorKPIs` count the jobs completed in the window, and `utilization` and `jobs_in_system` are means over
it. Results are named `<owner id>/<name>`.

**The default collector.** Every `ShopFloor` attaches an `EMACollector` as `shop_floor.metrics`, with the
smoothing factor `ema_alpha` (default 0.01); `default_metrics=False` leaves it out. Its averages include the
warm-up, and its tardy jobs are not those of `ShopFloorKPIs`, which calls tardy any job completed after its due
date.

[Extend the shop floor](../tutorials/shopfloor-extensibility.md#2-a-callback-and-a-kpi-of-your-own) writes a
collector, and [KPI declarations and the Collector class](../observe/kpi-reference.md) is the reference for writing one.

## Runner

`Runner` (`simulatte.runner`) runs a model once per seed.

| Argument | Default | Meaning |
|---|---|---|
| `builder` | required | called as `builder(env=env)` with a fresh `Environment(seed=seed)`; what it returns goes to `extract_fn` |
| `seeds` | required | one seed for each run, each from 0 to below 2^63 |
| `extract_fn` | required | called after the run with what the builder returned; its results are the runner's |
| `parallel` | `False` | run in worker processes |
| `n_jobs` | one per core | number of worker processes |
| `progress` | `None` | show a progress bar; `None` shows it when the output is a terminal |
| `log_dir` | `None` | a directory for one log file per run, `sim_<run>_seed_<seed>.log` |
| `log_format` | `"text"` | `"text"` or `"json"` |
| `log_level` | `"INFO"` | the log level of every run's environment |

`runner.run(until=t)` runs every environment to `t` and returns a list in the order of the seeds. Sequential and
parallel runs give the same results. With `parallel=True`, `builder` and `extract_fn` are functions defined at
the top level of a module, the results can be pickled, and the code that calls `run` is under
`if __name__ == "__main__":`.
