---
name: simulatte:dev
description: >
  Use when building, configuring, debugging, or running simulations with the
  Simulatte discrete-event simulation library. Trigger whenever code imports
  from `simulatte`, references Simulatte classes (Environment, ShopFloor,
  Server, ProductionJob, Router, PreShopPool, Runner, SimulatteEnv), or the
  user asks about job-shop simulation in a Python project. Also trigger when
  the user mentions release policies (LumsCor, SLAR, immediate release), WIP
  strategies, workload control, dispatching rules, starvation avoidance,
  multi-run experiments with seed management, or training RL agents on
  simulations (Gymnasium, reinforcement learning, gym environment). Even if
  the user just says "set up a simulation", "compare scheduling policies", or
  "train an RL agent" in a repo that depends on simulatte, use this skill.
---

# Simulatte Development Guide

Simulatte is a discrete-event simulation framework for production planning
and control built on SimPy. It provides ready-made components for production servers,
release control policies, and multi-run experiments.

This skill helps you write correct Simulatte code. Read
`references/api-reference.md` (in this skill's directory) whenever you need
exact constructor signatures, parameter types, or configuration structures.

> **Intralogistics** (`simulatte.intralogistics`) — pallets and buffers, AGV
> fleets, missions, and material transport — is covered by the
> `simulatte-intralogistics` skill. Use that skill for layouts, fleets, the
> coordinator's decision slots, and traffic control. The plant warehouse model
> (`simulatte.intralogistics.plant`: a configuration, the sizer, a warehouse of
> lines, racks, staging areas and docks, a built-in demand generator or a demand
> trace, named reference policies for every slot and the plant's KPIs) is
> covered there too.

## Understanding the request

Before writing code, figure out which stage the researcher is at:

| They want to...                        | Start here                          |
|----------------------------------------|-------------------------------------|
| Get a quick baseline simulation        | Use a builder function              |
| Compare release policies               | Run multiple builders via `Runner`  |
| Customize dispatching or hooks         | Manual composition                  |
| Run stochastic experiments             | `Runner` with multiple seeds        |
| Train an RL agent on a simulation      | Gymnasium wrapper section           |
| Analyze or plot results                | Result inspection section           |
| Reproduce, record or compare runs      | Events, traces and KPIs section     |

## Choosing a release policy

Simulatte ships several system configurations (Immediate, LumsCor, SLAR,
SLAR-Limit, DRACO, ConWIP, and Continuous Release); ConWIP and Continuous
Release have first-class builders, while manual composition is an advanced
option for custom SKUs, multi-product routing, or non-standard distributions.
The choice depends on what the researcher wants to study.

### Immediate Release (push system)

Jobs enter the shopfloor the moment they arrive — no buffering, no WIP control.
Use this as a **baseline** to show what happens without release control.

```python
from simulatte.builders import build_immediate_release_system

_, servers, shopfloor, router, _ = build_immediate_release_system(env=env)
```

### LumsCor (workload-controlled pull)

Jobs wait in a Pre-Shop Pool and are released only when adding them would keep
each server's corrected WIP at or below a configured norm. Two triggers run
concurrently: a **periodic** check every `check_timeout` time units, and a
**starvation** trigger that fires on each job completion, releasing a PSP
candidate when the completing server's queue is empty or about to drain (only
one job left).

Use LumsCor when the researcher wants to study **WIP-limiting behavior** or
**workload balancing**. Key parameters to vary in experiments:
- `wl_norm_level`: workload norm per server (higher = more WIP allowed)
- `check_timeout`: release check interval (shorter = more responsive)

```python
from simulatte.builders import build_lumscor_system

psp, servers, shopfloor, router, _ = build_lumscor_system(
    env=env,
    check_timeout=10.0,
    wl_norm_level=5.0,
    allowance_factor=2,
)
```

LumsCor active construction sets CorrectedWIPStrategy, installs its PST priority
policy, and registers its release triggers. Manual composition therefore does
not require a separate set_wip_strategy call; use the builder or construct
LumsCor with the required shopfloor, PSP, and router references.

### SLAR (slack-based pull)

Jobs are released from the PSP on job-completion events and on PSP arrival (via
a starvation-avoidance hook) — no periodic checks. Release decisions are based
on planned slack time (PST): when a server queue empties, the most urgent PSP
candidate is released; when no queued job is urgent, an urgent candidate is
inserted; and when only one job remains queued, a postponed release replenishes
the queue before it drains.

Use SLAR when the researcher wants **due-date-driven, event-triggered release**.
Key parameter to vary:
- `allowance_factor`: slack allowance per operation (higher = more conservative)

```python
from simulatte.builders import build_slar_system

psp, servers, shopfloor, router, _ = build_slar_system(
    env=env,
    allowance_factor=3.0,
)
```

### DRACO (non-hierarchical WIP control)

DRACO merges release, authorization, and dispatching into one per-server
decision taken on every job completion. At each completion at server `k`, it
scores every candidate in `Q_k ∪ P_k` by `w^R·R + w^A·A + w^D·D` and dispatches
the maximum; its dispatching term `D` is the FOCUS rule. A PSP winner is forced
to dispatch first via a one-shot per-server flag.

Use DRACO when the researcher wants a **single integrated release+dispatch
policy** rather than separate workload-control and dispatching layers. Key
parameters to vary:
- `wip_target` (`τ`): target shop WIP as a job count (not a workload metric)
- `loop_target` (`ε`): target overlapping loop per server pair
- `total_impact_weights`: `(w^R, w^A, w^D)` — release vs. authorization vs. dispatch

```python
from simulatte.builders import build_draco_system

psp, servers, shopfloor, router, _ = build_draco_system(
    env=env,
    wip_target=8,
    loop_target=4,
)
```

`build_draco_system` also wires `psp.on_arrival(starvation_avoidance)` to avoid
a cold-start deadlock (the decision fires only on completions). That callback is
a liveness provision — it releases an arrival whose first server is idle
**without R/A/D scoring**, not a DRACO decision.

**Gotchas:**
- DRACO assumes `capacity == 1` per server (one freed slot per completion; the
  force-pin/dispatch ordering relies on it). The builder enforces this.
- A released job routing into an *idle downstream* server is granted by SimPy
  immediately, with no `decide_next_job` call — that decision moment passes
  without scoring (rare at high utilization).
- `beta` (FOCUS `w5`) is off by default (Kasper et al. report it
  counter-productive); enabling it adds an `O(|O|·|J|)` entropy pass per decision.

## Build workflow

### Quick path: use a builder

Builders return a `BuiltSystem` named tuple — `(psp, servers, shopfloor, router, policy)`.
For push systems `psp` is `None`; the no-policy builders (immediate-release,
focus, starvation-avoidance) return `policy=None`.

```python
from simulatte.environment import Environment
from simulatte.builders import build_lumscor_system

env = Environment(seed=42)  # always seed: streams are derived from it
psp, servers, shopfloor, router, _ = build_lumscor_system(
    env=env,
    check_timeout=10.0,
    wl_norm_level=5.0,
    allowance_factor=2,
)
env.run(until=10_000)
```

Builders name their entities `wc-<i>`, `shopfloor`, `router` and `psp`; to build
two systems in one environment pass distinct `prefix=` values (a second system
without a prefix raises a duplicate-id error).

Every builder takes a `scenario: Scenario | None = None` (a fresh `Scenario()`
when omitted) that owns the shop environment. The default `Scenario()` is a 6-server pure job shop held at
`target_utilization=0.90`, a single product family ("F1") with
`TruncatedErlang(rate=2.0, shape=2, max_value=4.0)` service times and random
routing through a subset of servers. The exponential arrival rate is **derived**
from utilization and the mix-weighted mean routing length and service-time mean
(≈1.5597 for the default, mean inter-arrival ≈0.641), so `rho` stays constant
across shop types. Override the environment via
`scenario=Scenario(n_servers=..., target_utilization=..., families=(...))` or
use `Scenario.single(service_time=..., n_servers=...)` for the common one-
product case, or a preset (`Scenario.pure_job_shop()` / `.general_flow_shop()`
/ `.pure_flow_shop()`). To pin an explicit rate instead of deriving it, set
`Scenario(arrival_rate=...)`.

### Manual composition

When the researcher needs custom SKUs, multi-product routing, or non-standard
distributions, build the system by hand. The canonical sequence:

1. Create `Environment(seed=...)`
2. Create `ShopFloor` (optionally with hooks, strategies; it attaches an
   `EMACollector` as `shopfloor.metrics` unless `default_metrics=False`)
3. Create `Server` instances (pass `shopfloor=` to auto-register; `name=` sets the id)
4. Create `PreShopPool` if using pull system
5. Create `Router` with distribution configuration
6. If pull system, use callback APIs (`on_arrival`, `on_processing_end`) for
   synchronous reactions, and trigger processes (`env.process(periodic_trigger(...))`)
   for periodic or timed checks
7. Run with `env.run(until=...)`

See `references/api-reference.md` for exact signatures.

## Custom dispatching rules

Priority policies are callables with signature `(job, server) -> float`. Lower
values get higher priority. Pass them to `Router(priority_policies=...)` for
stochastic jobs, or directly to `ProductionJob(priority_policy=...)` for
hand-crafted jobs.

Simulatte ships a full catalog in `simulatte.dispatching_rules`:

```python
from simulatte.dispatching_rules import (
    shortest_processing_time,  # SPT
    earliest_due_date,  # EDD
    operational_due_date,  # ODD
    modified_operational_due_date,  # MODD
    critical_ratio,  # CR
    first_come_first_served,  # FCFS
    planned_slack_time,  # PST factory — call with allowance=k
    slack_per_remaining_operation,  # S/OPN factory — call with allowance=k
)

# Tier-1: pass directly
router = Router(..., priority_policies=shortest_processing_time)

# Tier-2: call the factory first to fix the allowance parameter
pst_rule = planned_slack_time(allowance=2.0)
router = Router(..., priority_policies=pst_rule)
```

`Slar` and `LumsCor` install `planned_slack_time(allowance=allowance_factor)`
onto the router automatically on construction. `LumsCor` also registers its
release triggers; when composing it by hand, provide the required `shopfloor`,
`psp`, and `router` references. You can also use any dispatching rule with
`build_immediate_release_system` via its `priority_policies=` argument.

**FOCUS (system-state rule).** `simulatte.dispatching_rules.Focus` is a
self-establishing rule combining five weighted mechanisms (SPT, starvation,
slack timing, pacing, WIP balance). Unlike the Tier-1/2 rules it is a class
(it exposes per-mechanism methods and a shared `build_context`), wrapped for
the router by `FocusPriorityRule`. For a ready-made push system that
dispatches with FOCUS, use `build_focus_system(env=env, focus_weights=...)`. FOCUS
is also DRACO's dispatching component.

See `references/api-reference.md` — "Dispatching Rules" section — for full
signatures and the rule table.

## Operation hooks

Hooks inject logic before or after each processing operation. A hook can be
a **plain function returning None** (for synchronous side-effects) or a
**generator yielding SimPy events** (when the hook needs simulation time).
Both styles can coexist in the same hook list and execute in registration order.

```python
# Sync hook: no delay, just mutates state
def reorder_queue(job, server, op_index, processing_time):
    server.sort_queue()


# Generator hook: consumes simulation time
def setup_time(job, server, op_index, processing_time):
    delay = 2.0 if job.sku == "COMPLEX" else 0.5
    yield server.env.timeout(delay)
```

Pass hooks to `ShopFloor(on_before_operation=..., on_after_operation=...)`.
Multiple hooks can be passed as a list; they execute in order.

## Extension APIs

These APIs let you wire event-driven logic after construction, solving
chicken-and-egg problems where the hook object needs a reference to the
shopfloor or PSP it is being attached to.

### Post-construction hook registration

```python
shopfloor.on_before_operation(hook)  # same signature as constructor hooks
shopfloor.on_after_operation(hook)  # sync or generator, appended in order
shopfloor.on_job_finished(callback)  # callback(job) -> None
shopfloor.on_processing_end(callback)  # callback(job, server) -> None
```

`on_processing_end` fires after the server is released (servers_exit_at is
stamped), once per operation — not only when the job finishes its routing.

### PSP event subscription

```python
psp.on_arrival(callback)  # callback(job, psp) -> None
```

Fires synchronously inside `psp.add()`, before the SimPy `new_job` event.
No `env.process()` priming is needed.

### PSP helpers

```python
psp.release(job)  # remove(job=job) + shopfloor.add(job) in one call
psp.jobs_starting_at(server)  # jobs whose first routing server matches
```

### Server helpers

```python
server.is_idle  # True when no users and no queue
server.current_jobs  # tuple of jobs occupying active server slots
```

### Dispatcher objects

A dispatcher is any object implementing a subset of:
`on_before_operation`, `on_after_operation`, `on_job_finished`,
`on_processing_end`, `on_psp_arrival`. Only present methods are wired.

```python
class MyDispatcher:
    def on_before_operation(self, job, server, op_index, processing_time):
        server.sort_queue()  # sync hook, returns None

    def on_psp_arrival(self, job, psp):
        # Release immediately if the first routing server is idle
        if job.servers[0].is_idle:
            psp.release(job)


d = MyDispatcher()
shopfloor.attach_dispatcher(d, psp=psp)
```

## Multi-run experiments

Use `Runner` for stochastic experiments across multiple random seeds.

```python
from simulatte.runner import Runner
from simulatte.builders import build_lumscor_system


def builder(*, env):
    return build_lumscor_system(
        env=env,
        check_timeout=10.0,
        wl_norm_level=5.0,
        allowance_factor=2,
    )


def extract(system):
    psp, servers, shopfloor, router, _policy = system
    return {
        "completed": len(shopfloor.jobs_done),
        "avg_tis": shopfloor.average_time_in_system,
        "tardy_pct": sum(1 for j in shopfloor.jobs_done if j.late) / len(shopfloor.jobs_done),
        "avg_util": sum(s.utilization_rate for s in servers) / len(servers),
    }


runner = Runner(
    builder=builder,
    seeds=range(30),
    extract_fn=extract,
    parallel=True,
)
results = runner.run(until=10_000)
```

The `builder` callable must accept `*, env` (keyword-only). The `extract_fn`
receives the full system tuple and returns whatever metrics the researcher
needs. Results are a list, one entry per seed, in seed order. Each run gets
`Environment(seed=seed)`; the runner does not seed Python's global `random`
module. `log_dir=` writes per-run log files and `log_level=` sets their level.

## Gymnasium wrapper (RL integration)

> **Experimental**: `SimulatteEnv` is in `simulatte.experimental` and may
> change in future releases.

`SimulatteEnv` is a thin Gymnasium ABC that wraps a simulation as a
Gymnasium environment for RL training. Subclass it and implement six
abstract methods — the base class handles `reset()`, `step()`, and
`close()` lifecycle plumbing.

```python
from simulatte.experimental.gymnasium import SimulatteEnv
from gymnasium import spaces
import numpy as np


class MyEnv(SimulatteEnv):
    def __init__(self):
        super().__init__()
        self.observation_space = spaces.Box(low=0, high=np.inf, shape=(4,), dtype=np.float64)
        self.action_space = spaces.Discrete(2)

    def setup(self, *, seed, options):  # build fresh simulation
        ...
    def get_observation(self):  # extract state → numpy array
        ...
    def apply_action(self, action):  # apply action + advance sim
        ...
    def compute_reward(self, action):  # return float reward
        ...
    def is_terminated(self):  # natural episode end?
        ...
    def is_truncated(self):  # time budget exceeded?
        ...
```

**Key points:**

- `apply_action()` is where you advance the simulation (e.g.,
  `self.sim_env.run(until=...)`). You control when the simulation pauses.
- `compute_reward(action)` receives the action for action-dependent
  penalties. Access simulation state via `self`.
- `teardown()` (optional) cleans up resources between episodes. Called
  before `setup()` on every `reset()` after the first, and from `close()`.
- `get_info()` (optional) returns a step info dict, called last in
  `step()` — use it for reward decomposition or diagnostics.
- Use `self.np_random` (seeded automatically by Gymnasium) for all
  numpy-based randomness.
- Lifecycle guards raise `RuntimeError` if `step()` is called before
  `reset()` or after episode end.

The wrapper works with Stable-Baselines3, CleanRL, and any
Gymnasium-compatible RL library.

## Result inspection

### Job-level metrics (on completed jobs from `shopfloor.jobs_done`)

| Property              | Description                                          |
|-----------------------|------------------------------------------------------|
| `job.makespan`        | Time from creation to completion                     |
| `job.lateness`        | `finished_at - due_date` (negative = early)          |
| `job.late`            | `True` if finished after due date                    |
| `job.time_in_system`  | Time from first server entry to last server exit     |
| `job.time_in_psp`     | Time spent waiting in Pre-Shop Pool                  |
| `job.total_queue_time` | Sum of queue waits across all servers               |

### Server-level metrics

| Property                    | Description                               |
|-----------------------------|-------------------------------------------|
| `server.utilization_rate`   | Fraction of time busy (0 to 1)            |
| `server.average_queue_length` | Time-weighted average queue length      |
| `server.idle_time`          | Total idle time                           |

### ShopFloor-level metrics

| Property                            | Description                          |
|-------------------------------------|--------------------------------------|
| `shopfloor.average_time_in_system`  | Mean TIS across completed jobs       |
| `shopfloor.jobs_done`              | List of completed jobs               |
| `shopfloor.wip`                    | Current WIP dict `{server: float}`   |

### EMA metrics (default `EMACollector`)

Every `ShopFloor` attaches an `EMACollector` (`simulatte.collectors`) as
`shopfloor.metrics` (`None` with `default_metrics=False`). It tracks smoothed
metrics, counting a job as tardy only outside the +-7 due-date window:

- `ema_makespan`, `ema_tardy_jobs`, `ema_early_jobs`, `ema_in_window_jobs`
- `ema_time_in_psp`, `ema_time_in_shopfloor`, `ema_total_queue_time`

### Time-series plots

Collectors attach to their owner with `attach(env)` before the run;
`env.collectors` lists them. The builders' `collect_time_series=True` and
`collect_workload=True` attach them for you.

```python
from simulatte.collectors import ShopFloorTimeSeries, ServerTimeSeries

ts = ShopFloorTimeSeries(shopfloor).attach(env)
queue = ServerTimeSeries(servers[0]).attach(env)
env.run(until=10_000)
ts.plot_wip()
ts.plot_throughput()
ts.plot_lateness()
ts.plot_job_count()
queue.plot_qt()
queue.plot_ut()
```

The series are lists of `(time, value)`, so a peak is their maximum: the peak
total WIP is `max(wip for _, wip in ts.wip_ts)` and the peak number of jobs on
the floor `max(jobs for _, jobs in ts.job_count_ts)`.

### Window-aware KPIs

`env.configure_kpis(warmup=...)` (before the run) sets the warm-up.
`ShopFloorKPIs(shopfloor).attach(env)` then computes job means over the jobs
completed after the warm-up and time-weighted utilization; read
`kpis.scalars()` (keys `"<shop floor id>/<kpi>"`) or `env.fingerprint().kpis`.
Here "tardy" is any positive lateness, unlike the EMA's `ema_tardy_jobs`.

## Events, traces and KPIs

Every state change is a typed event on `env.bus`. Observers never change results.

```python
from simulatte.shopfloor import JobFinished

env.bus.subscribe(lambda e: print(e.t, e.job, e.lateness), (JobFinished,))
```

- Subscribe to event classes, `"*"` (domain events) or `"**"` (all). Guard custom
  emission with `if env.wants(MyEvent): env.emit(MyEvent(...))`.
- Entity ids: jobs `job-<n>`, servers `server-<n>` or `name=`; names must not
  contain `/` and must not look like `<kind>-<n>`.
- Randomness: `env.rng("name")` gives a named stream derived from `env.seed`.
  Never use the global `random` module in a model; draw from `env.rng(...)`.
- Reproducibility: `env.enable_digest()` (before the run), then
  `env.fingerprint().digest` and `env.manifest()`. `Provenance(model=, source=,
  inputs=, dependencies=)` makes the manifest complete; plain callables as
  samplers make it incomplete.
- Traces: `TraceRecorder(env, "run.simtrace", level="full")` before the run,
  `env.close()` after (or `with Environment() as env:`); read with
  `Trace.open(path)` (`state_at`, `events`, `kpis`, `check`, `verify`).
- Custom metrics: subclass `simulatte.kpi.Collector` (`kpis`, `subscribes`,
  `scope_field`, `on_event`), see the ShopFloor extensibility tutorial.
- `env.run()` activates the environment; when driving manually with
  `env.step()`, call `env.activate()` first.
- Logging: `env.info(...)` etc. emit `log` events written by sinks
  (`Environment(log_level=, log_file=, log_format=, log_db_path=)`,
  `env.log_history`, `env.log_db`). There is no `env.logger`.

## Common pitfalls

**Hook return values must be None or a generator.**
Operation hooks can be plain sync functions (return None) or generators
(yield SimPy events). A hook that returns a non-None, non-generator value
raises `TypeError` at runtime.

**`due_date` is absolute simulation time, not an offset.**
When hand-crafting `ProductionJob`, pass `due_date=env.now + offset`, not just
the offset. The `Router` does this automatically
(`due_date = env.now + due_date_offset_distribution[sku]()`), but manual job
creation requires you to add `env.now` yourself.

**`processing_times` must match `servers` length.**
`ProductionJob(servers=[S1, S2], processing_times=[5.0])` will raise
`ValueError` from `zip(..., strict=True)`. Every server in the routing needs a
corresponding processing time.

**A routing visits each server at most once.**
`ProductionJob` raises `ValueError` for a routing that repeats a server; a `Router`
given such a routing stops the run with it at the first arrival. Re-entrant flow is
not supported. Write two consecutive operations on one server as one operation.

**Arrival rate is a rate (lambda), not a mean.**
`Scenario(arrival_rate=1.5)` means 1.5 arrivals per time unit (mean
inter-arrival = 0.667). The `Scenario` passes it to
`Exponential(arrival_rate)`. If the researcher specifies a mean
inter-arrival time, convert: `arrival_rate = 1 / mean`. With `arrival_rate`
left as `None` (the default), the rate is derived from `target_utilization`,
`n_servers`, and the mean routing length.

**LumsCor wires itself on construction.**
LumsCor active construction sets CorrectedWIPStrategy, installs its PST priority
policy, and registers its release triggers. Manual composition therefore does
not require a separate set_wip_strategy call; use the builder or construct
LumsCor with the required shopfloor, PSP, and router references.

**Use distributions, not lambdas, for random service times and routings.**
`Router` accepts distribution descriptions (`Exponential`, `Uniform`,
`TruncatedErlang`, the routing factories), numbers, or plain callables. The
first two are *managed*: they draw from a named stream of `env.seed`, so the
run is reproducible. A callable is *opaque*: it is accepted but its draws are
not reproducible by the library and the run manifest becomes incomplete. If you
must use one, draw from `env.rng("my-stream")`, never from the global `random`
module, and beware the closure trap when building them in a loop (lambdas
capture the loop variable by reference; use a default argument,
`lambda s=server: env.rng("svc").expovariate(rates[s])`).

**Do not seed or draw from the global `random` module.**
`Runner` does not call `random.seed`; model code that uses the global
generator is not reproducible. Use `env.rng(name)`.

**Two systems in one environment need distinct prefixes.**
Entity ids are unique per environment; builders and `Scenario.build_floor` /
`build_router` use fixed names unless `prefix=` is given.

**`ShopFloor.jobs` is a dict, not a set.**
Use `shopfloor.jobs[job] = None` and `del shopfloor.jobs[job]` (insertion
ordered).

**Runner `builder` must accept keyword-only `env`.**
The signature must be `def builder(*, env):` — the Runner calls it as
`builder(env=env)`. A positional parameter will cause a `TypeError`.
