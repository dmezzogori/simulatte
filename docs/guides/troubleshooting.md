# Troubleshooting a production model

This page lists the mistakes that are easy to make in a production model, by what you see, with the cause and
the fix of each. Look up your symptom; nothing here needs to be read in order.

It assumes the names of the [Production control](production-planning.md) overview. For a failed run of a model
with vehicles, see [Diagnose a RunFailure](../intralogistics/how-to/diagnose-a-run-failure.md).

## Nothing happens, or jobs never finish

| You see | Cause | Fix |
|---|---|---|
| `env.run()` returns at once and no job is done | an object was built with another `Environment` | pass the same `env` to the shop floor, the servers, the pool, the router and the jobs |
| jobs arrive and none reaches the floor | the pool has no release rule: a `PreShopPool` releases nothing by itself | construct a release policy, register a function with `psp.on_arrival` or `shop_floor.on_processing_end`, or use a builder |
| the pool grows for the whole run and throughput is under the arrival rate | the release rule holds jobs back while machines stand idle, or a cap is too low | compare the machines' utilization with the shop without a pool; release a job when its first machine is idle; raise the cap |
| `shop_floor.servers` is empty | the servers were built without `shopfloor=` | pass `shopfloor=shop_floor` to each `Server`; release policies and `ShopFloorKPIs` read that list |

## Errors

| Error | Cause | Fix |
|---|---|---|
| `ValueError: zip() argument 2 is shorter than argument 1` from `ProductionJob` | `processing_times` and `servers` differ in length | give one processing time for each server of the routing |
| `ValueError: ProductionJob: a routing visits each server at most once` | a routing names a machine twice: one given to `ProductionJob`, or one that a `Router` takes from your list or function | write two operations in a row on one machine as one, with the sum of their times; a job that returns to a machine later is not supported |
| `TypeError: OperationHook must return None or a generator` | a hook returned a value, often `env.timeout(...)` | write `yield env.timeout(...)`, which makes the hook a generator |
| `ValueError: Job is not done or missing ...` | `time_in_system`, `lateness` or `time_in_psp` read on a job that has not got that far | read them on the jobs of `shop_floor.jobs_done` |
| `RuntimeError: configure_kpis() must be called before activation` | the warm-up was set after the run started | call `env.configure_kpis(warmup=...)` before the first `env.run()` |
| `KeyError` on a name of `kpis.scalars()` | a KPI with no observation is left out; the run ended before the warm-up, or no job was completed in the window | run past the warm-up, or read the KPI with `.get(name)` |
| `PicklingError: Can't pickle local object` from a parallel `Runner` | `builder` or `extract_fn` is a `lambda` or a function defined inside another | define both at the top level of the file |
| `RuntimeError: An attempt has been made to start a new process before the current process has finished its bootstrapping phase` from a parallel `Runner` | each worker imports your file, which starts the runs again | put the code that calls `runner.run` under `if __name__ == "__main__":` |

## Numbers that look wrong

| You see | Cause | Fix |
|---|---|---|
| every job is late, or none is | `due_date` is a time on the clock, not a delay | write `due_date=env.now + delay` for a job you construct; the router's `due_date_offset_distribution` is a delay already |
| utilization far from the target | `arrival_rate` and `Exponential(rate)` take a rate, not a mean time between arrivals | pass `1 / mean`; or leave `arrival_rate=None` and set `target_utilization` |
| `utilization_rate` falls as the run goes on | it is the time worked divided by `env.now`, and the run went on after the last job | stop the run earlier, or use the `utilization` of `ShopFloorKPIs`, measured over the observation window |
| a pool makes the time in the shop shorter and lateness no better | `average_time_in_system` and `time_in_system` start when the job reaches its first machine, and leave out the wait in the pool | compare `makespan`, which starts at the job's creation |
| `ema_tardy_jobs` is lower than `tardy_fraction` | the default collector counts a job as tardy only when it finishes more than 7 time units after its due date | use `ShopFloorKPIs` for the share of jobs completed late |
| a setup time in a hook does not show in `utilization_rate` | the machine counts processing time only | measure the setups in the hook |
| two runs with one seed differ | a function of yours draws from the `random` module; `env.opaque_sampler_owners` names the objects that were given such a function | pass distributions of `simulatte.distributions`, or draw from `env.rng("a-name")` |
| a dispatching rule has no effect | the rule was set on the router after its jobs were created, or it returns the same value for every job | pass `priority_policies=` to the `Router`; remember that LUMS COR, SLAR and DRACO set their own rule |

## A policy does not behave as described

- **DRACO needs machines of capacity 1.** The builder makes them; a shop built by hand must too.
- **The workload policies set the WIP strategy.** LUMS COR, SLAR-Limit and continuous release switch the shop
  floor to `CorrectedWIPStrategy`. Setting another strategy afterwards makes their norms mean something else.
- **A norm must cover every machine.** A `wl_norm` given as a dictionary needs an entry for each server of the
  shop floor, or the policy raises `ValueError` when it is constructed.

The [production control reference](../production/reference.md) states the rules of each policy and of the
functions you register.
