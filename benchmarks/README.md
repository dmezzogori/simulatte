# Benchmarks

Measurements of the library, run by hand or by the CI `bench` job. There are three groups:

- **Overhead benchmarks** compare the current branch with `simulatte==0.12.0`, the last release before the event
  bus and the trace, and measure the recording modes of the branch. Most of this page is about them.
- **Safety and throughput runs of the intralogistics layer** (`layout_safety.py`, `lane_safety.py`,
  `lane_throughput.py`, `large_fleet.py`) run random or large worlds under an independent monitor.
- **Plant scripts** (`plant_*.py`) reproduce the measured figures of the plant warehouse pages of the
  documentation.

Each script's module docstring and `--help` say what it measures, how to run it and what it prints.

The scripts are not part of the package or of the test suite. They import `simulatte` from the environment of
the interpreter that runs them, so for the overhead benchmarks each version is installed in its own virtual
environment. The intralogistics and plant scripts import helpers from `tests/` and run from the repository root.

## Files

| File | Purpose |
|---|---|
| `workload_gen.py` | Draws a job-shop workload once and writes it as JSON (arrival, SKU, routing as server indices, processing times, due date per job). |
| `feeder.py` | Builds a 10-server LumsCor job shop with constructors present in both versions and replays a workload through `PreShopPool.add`, without the router and without any random draw. Checks the job and operation counts and fingerprints the trajectory. |
| `run.py` | Times one mode (`none`, `default`, `default_logging`, `bare`, `kpi`, `digest`, `full`) on a workload: warm-up runs, timed runs, optionally in several fresh processes; peak memory in a separate process; in modes `kpi` and `full` the trace size, in mode `full` also the chunk count and cold-seek latency. Writes JSON. |
| `intralogistics.py` | Workload `intralogistics-buffers-v1`: `examples/intralogistics_advanced.py` on buffers, scaled up (20 AGVs, an outbound order of one to three pallets every 30 to 60 time units, 20 shifts of 28,800 time units: about 20,000 orders; receiving a source and dispatch a sink buffer). Modes `none`, `bare`, `kpi`, `digest` and `full`, the JSON of `run.py`; every mode is reported as a ratio to the branch's own `none`. |
| `compare.py` | Compares two results; exits 1 when both are mode `none` and the median overhead exceeds `--budget + --noise` (`--budget` has no default and is required for such a pair), 2 when the results are not comparable (`--allow-different-trajectory` accepts different counts and hashes, reported only). The Limit column shows the sum and its parts. |
| `bench_sampling.py` | Router-only workload: a `Scenario.pure_job_shop` router generates a fixed number of jobs into a counting sink (no processing); reports jobs and sampler calls per second. |
| `summarize.py` | Markdown tables of results (time, peak memory, trace, seeks, sampling) and of their provenance (commit, logging level, hardware). |
| `strip_debug.py` | Writes a copy of an installed 0.12.0 without its `env.debug(...)` calls, to isolate what the event bus costs a run that observes nothing; the CI gate's second baseline. |
| `digest_split.py` | Where the time of mode `digest` goes (issue #59): the workload run in five stages, each in fresh interpreters (`none`; events built and delivered only; projection; MessagePack encoding; the digest as it ships), with the median wall time of each and what it adds to the one before. `--hash-probe` measures `hashlib.blake2b` and `hashlib.sha256` alone, without importing simulatte. Run by the CI bench job, reported only. |
| `layout_overhead.py` | What a layout costs a production model: construction, `layout.prepare()`, activation, the first bundle hash, preparation of a transport network of 16 to 1,600 nodes, and the run of a 10-server job shop with the layout created while building and at activation. Not part of CI. |
| `layout_acceptance.py` | Writes reproducible layout fixtures and measures layout preparation on networks of a given size. |
| `layout_safety.py` | Random worlds of fleets, buffers and transport requests (`tests/intralogistics/random_worlds.py`) by seed range, under both traffic controllers and the three routers, checked by an independent monitor. Prints what the monitor saw and exits 1 on a violation, an exception, a run that does not return within its limit, or a failure that is a defect of these worlds (POSIX only). Not part of CI. |
| `lane_safety.py` | Random worlds of staging areas whose rows are lanes (`tests/intralogistics/lane_worlds.py`) under `WaitOnly` and the standard traffic policy, checked by the lane monitor: at most one vehicle in a row, a row left by the side it was entered. Counts outcomes, deadlocks by aisle style and rows held without a mission (POSIX only). Not part of CI. |
| `lane_throughput.py` | What a closed row costs: one staging area of 3 rows by 11 columns, 1 to 4 vehicles per fleet, under both traffic policies and free flow; pallets per hour, mission times and waits for a row. |
| `large_fleet.py` | A world of 2,562 nodes (a 50 x 50 lattice of one-way aisles and the spurs of its facilities) with 100 AGVs and a seeded Poisson stream of transport requests, under `--controller reservation` or `free` and `--router default`, `fastest` or `congestion`. Prints one line per slice of simulated time and a summary. Exit status 1 when the run fails (the kind and the diagnosis are printed), 2 when `--budget` cuts it. A measurement, not a CI gate; `tests/intralogistics/test_large_fleet_benchmark.py` runs a small world. |
| `plant_policy_safety.py` | Whether the plant's named policies take only legal decisions: randomly drawn plants (network, fleets, demand, battery and one registry name per slot), 4 simulated hours each with `PlantInvariants`. Prints outcomes, deadlocks by shape and by traffic policy, and waits for a staging row; exits 1 on an `invalid_decision`, a `stalled`, a wait for a row, a deadlock in which a vehicle holds a row, or a world that raised (POSIX only). Not part of CI; `tests/intralogistics/plant/test_plant_benchmarks.py` runs two worlds. |
| `plant_deadlock_survey.py` | How often the reference plants deadlock or stand still with the named policies: families of runs (`--seeds`, `--random`, `--family`) under `WaitOnly` or `--traffic standard`, a fresh process per run, one JSON line per run and a summary per family (`--summary`). Reproduces the deadlock rates of the plant's known limits (POSIX only). Not part of CI. |
| `plant_load.py` | What a month of the load plant, `sr04_config()`, costs to run with the named policies: wall time, SimPy steps, events, peak memory, trace size, the final state and the KPIs, one JSON line per run; `--trace` records the run, `--profile` gives the time by part of the code (POSIX only). Not part of CI. |
| `plant_reference_table.py` | The measured results of the reference plants with the named policies on fixed seeds, under both area assignment policies, as the Markdown tables of the plant's reference page; no wall time is in the tables, so two runs print the same bytes. Exits 1 for a run that does not complete. Runs on Windows too. Not part of CI. |
| `plant_realistic_seeds.py` | The text of `examples/plant_realistic.py` on several seeds, a day each: a Markdown row a seed and totals; `--area-assignment` and `--interarrival` run a variant. Runs on Windows too. Not part of CI. |
| `plant_realistic_compare.py` | Compares two `--json` files of `plant_realistic_seeds.py` on the same seeds: each KPI of both and the difference paired by seed with its 95 % t interval. |
| `limits.py` | The wall-clock limit of a run inside its own process, by a signal (POSIX only), and the types of the options that set limits; used by the safety and plant scripts. |
| `bounded_runs.py` | Runs in fresh worker processes that the parent stops at a wall-clock limit, without signals; used by the plant scripts that run on Windows. |
| `bench_replications.py`, `calibrate_noise.py` | Replications through `Runner`, sequential against parallel; the uncertainty of the overhead ratio from the artifacts of CI runs (see below). |
| `studio_execution.py`, `studio_backpressure.py`, `studio_latency.py`, `studio_latency.mjs`, `studio_throughput.py` | Studio's local execution: cold runs, backpressure, latency to the screen and replication throughput (see below). |
| `workloads/` | The committed CI-size workloads. |

## Workloads

| File | Jobs | Utilization | Seed | Use |
|---|---|---|---|---|
| `workloads/jobshop10-u90-5k.json` | 5,000 | 0.90 | 1 | CI gate |
| `workloads/jobshop10-u95-5k.json` | 5,000 | 0.95 | 2 | CI gate, congested variant |
| `jobshop10-u90-50k.json` (not committed, 4.8 MB) | 50,000 | 0.90 | 3 | full size, local runs |
| `jobshop10-u95-50k.json` (not committed, 4.8 MB) | 50,000 | 0.95 | 4 | full size, congested |

The shop follows the defaults of `Scenario.pure_job_shop(n_servers=10)`: routing length uniform in 1..10 with
distinct servers, truncated 2-Erlang processing times (rate 2, at most 4), Poisson arrivals at the rate of the
target utilization, due date arrival + Uniform(30, 45). LumsCor runs with `check_timeout=5`, norm 6 and allowance
factor 2. Each workload stops 1,000 time units after the last arrival; every job is finished by then.

The full-size files are regenerated with CPython (any 3.12+; PyPy draws different values from the same seed):

```bash
python benchmarks/workload_gen.py --servers 10 --jobs 50000 --util 0.9 --seed 3 > /tmp/jobshop10-u90-50k.json
python benchmarks/workload_gen.py --servers 10 --jobs 50000 --util 0.95 --seed 4 > /tmp/jobshop10-u95-50k.json
```

## Running locally

```bash
# Two environments with the same interpreter and dependency versions.
uv venv /tmp/head --python 3.14 && uv pip install --python /tmp/head .
uv pip freeze --python /tmp/head | grep -v '^simulatte' > /tmp/constraints.txt
uv venv /tmp/base --python 3.14 && uv pip install --python /tmp/base simulatte==0.12.0 --constraint /tmp/constraints.txt

cd benchmarks
W=workloads/jobshop10-u90-5k.json
/tmp/base/bin/python run.py --mode none --workload $W --warmup 1 --repeat 5 --processes 3 --json /tmp/base.json
/tmp/head/bin/python run.py --mode none --workload $W --warmup 1 --repeat 5 --processes 3 --json /tmp/head.json
python compare.py /tmp/base.json /tmp/head.json --budget 0.03 --noise 0.02   # released baseline; PyPy: --noise 0.07

/tmp/head/bin/python run.py --mode full --workload $W --warmup 1 --repeat 5 --json /tmp/full.json
python compare.py /tmp/head.json /tmp/full.json        # ratio only, never gated
/tmp/head/bin/python bench_sampling.py --jobs 20000 --json /tmp/sampling-head.json
python summarize.py /tmp/*.json
```

On PyPy use `--warmup 8`: the JIT settles after about seven runs of the CI workload, and different processes
settle at speeds up to about 10 % apart, which is why the gate pools three processes per side.

## What is measured

- **Wall time** of one run: creating the environment (and, in modes `digest` and `full`, enabling the digest or
  creating a `TraceRecorder` with default chunk limits), building the shop, `env.run(until=horizon)` and
  `env.close()` (which flushes the trace). Loading the workload JSON is excluded. `gc.collect()` runs before each
  run, outside the timing.
- **Observers.** Both versions log at their default level (INFO: `SimLogger` in 0.12.0, the default log sinks on
  the branch, which subscribe to `log` events only). The modes differ in the shop floor's default EMA metrics:

  | Mode | Shop floor metrics | Domain-event subscribers on the branch | Gated |
  |---|---|---|---|
  | `none` | disabled in both versions (`metrics_collector=None` in 0.12.0, which skips the per-job `record` call; `default_metrics=False` on the branch) | none; the feeder fails a run that finds one | yes |
  | `default` | each version's default: `EMAMetricsCollector` called at each completion in 0.12.0, `EMACollector` on the branch, a bus subscriber of `job.finished` (so that event is built) | the default `EMACollector` only | no; reported only, its budget is not calibrated on the runners |
  | `default_logging` | disabled, as in `none` | none | no; reported only. Nothing on this shop logs at INFO, so the figure only shows the bus-subscription bookkeeping; `run.py --log-info` measures a workload that logs |
  | `bare` (branch only) | disabled | none, and the default log sinks closed, so the bus has no subscription at all | no (diagnostic floor of the logging cost) |
  | `kpi` (branch only) | the default `EMACollector` | `TraceRecorder(level="kpi")` (which enables the digest), the `EMACollector` and a `ShopFloorKPIs` collector | no (ratio against `none`) |
  | `digest`, `full` (branch only) | disabled, as in `none` | the digest or the trace recorder | no (ratio against `none`) |

  Every mode runs with the default log sinks of its version, so `default_logging` is the same configuration as
  `none`: the mode makes it explicit (the feeder checks that the default logging is active) and names its budget,
  and `bare` is what the logging cost is measured against. The branch's sinks take `log` events only and nothing
  on the shop path emits one at INFO, so no domain event is built for them.

  0.12.0 calls `env.debug(...)` at every queue
  entry, release, processing start, PSP entry and exit and shop-floor step, building the f-string and keyword
  arguments before the level check; the branch replaced these calls with events guarded by `env.wants`. That
  difference is part of the comparison; the second baseline (below) takes it out.
- **Equal work.** Both versions replay the same jobs through the same constructors and finish all of them; the
  job and operation counts and a fingerprint of the trajectory (every finished job's due date, pool exit and
  finish time in completion order) must be equal, and `compare.py` refuses results that differ.
- **Peak memory** is the peak RSS (`ru_maxrss`) of a separate process that loads the workload and runs it once;
  `rss_before_mb` is the peak before the run.
- **Intralogistics** (`intralogistics.py`): the layout (declared on `env.layout`), SKUs, buffers, AGV type, slots and
  replenishment process of the advanced example, with more AGVs, a shorter order interval and a longer horizon. The
  run is seeded, so every mode does the same work (the order count, statuses and a fingerprint of the orders' missions
  are compared by `compare.py`). There is no 0.12.0 side: its intralogistics API has no buffers, so no equivalent-work
  feeder exists. No collector is attached in `none`; `kpi` adds a `FleetKPIs` collector and a
  `TraceRecorder(level="kpi")`.
- **Seeks** (mode `full`): `Trace.open` on the trace of the last run, then cold `state_at` calls (the reader's
  chunk cache is cleared before each) at uniformly random times, seed 0.
- **Sampling** (`bench_sampling.py`): sampler calls per job are the inter-arrival time, the SKU, the routing, one
  processing time per operation and the due-date offset.

- **Provenance**: every result records `commit` (`git rev-parse HEAD` of the benchmark checkout, else
  `GITHUB_SHA`, else `unknown`; for `head` this is the measured branch, since `simulatte_version` still reads
  0.12.0 on both sides), `log_level` (`SimLogger.get_level()` in 0.12.0, the default of
  `Environment(log_level=...)` on the branch) and `hardware` (machine, CPU model, CPU count), besides the workload
  and interpreter.
- **Seeks** default to 200 per run (`--seeks`).

## Baseline: 0.12.0 without its debug calls

0.12.0 builds an f-string and keyword arguments for `env.debug(...)` at every step even at the INFO level; the
branch removed these calls. To measure what the event bus costs a run that observes nothing, strip them from a copy
and put it first on `PYTHONPATH`. The CI gate uses this copy as its second baseline:

```bash
python strip_debug.py /tmp/base/lib/python3.14/site-packages/simulatte /tmp/stripped
PYTHONPATH=/tmp/stripped /tmp/base/bin/python -c 'import simulatte; print(simulatte.__file__)'   # must be under /tmp/stripped
PYTHONPATH=/tmp/stripped /tmp/base/bin/python run.py --mode none --workload $W --warmup 1 --repeat 5 --processes 3 \
    --label "0.12.0 without env.debug calls" --json /tmp/nolog.json
python compare.py /tmp/nolog.json /tmp/head.json --budget 0.105 --noise 0.02   # PyPy: --budget 0.03 --noise 0.07
```

## CI

Job `bench` in `.github/workflows/ci.yml` runs on CPython 3.14 and PyPy 3.12. It creates three environments: the
branch, `simulatte==0.12.0` (with the branch's dependency versions as constraints) and a stripped copy of that
release (on PyPy the branch is installed without extras and 0.12.0 without matplotlib and gymnasium, since NumPy
does not install on PyPy 3.12; `strip_debug.py` on the installed package, run with `PYTHONPATH`; the job prints `simulatte.__file__` and
fails unless the stripped copy is the one imported). It runs mode `none` on both CI workloads in all three and
compares the branch with each baseline. Modes `default` and `default_logging` run on the u90 workload in all three
and are reported against each baseline without a budget. The budgets are job-level environment variables in `ci.yml`,
the only place they are set:

| Baseline | Budget | Noise, CPython | Noise, PyPy | Limit, CPython | Limit, PyPy |
|---|---|---|---|---|---|
| Released 0.12.0 (what a user upgrading sees) | 3 % | 2 % | 7 % | 5 % | 10 % |
| 0.12.0 without `env.debug` calls | 10.5 % on CPython, 3 % on PyPy | 2 % | 7 % | 12.5 % | 10 % |

A noise band is the upward uncertainty of the overhead ratio between runs on the shared runners, measured with
`calibrate_noise.py` on the artifacts of earlier runs. The CPython budget against the stripped copy is the pooled
worst-case overhead measured over ten interleaved rounds on a development machine (8.45 %) plus 2.0 points of
headroom.

The recording modes are slower on PyPy because its BLAKE2 build is slow
([issue #59](https://github.com/dmezzogori/simulatte/issues/59)): on PyPy 8.0.1 expect digest ≤ 7.3×, `kpi` ≤ 7.9×
and `full` ≤ 10.5× the branch's `none`, and the digest without hashing ≤ 3.8×. With a BLAKE2 as fast as CPython's
the first three would be 4.3×, 4.5× and 7.0×. None is gated.

The job fails when the median mode-`none` overhead exceeds `budget + noise` against either baseline; both
comparisons always run. The step summary has one row per baseline, workload and interpreter, with the limit and
its two parts. Modes `default` and `default_logging` (against each baseline's own), `default_logging` against the branch's `bare`,
modes `kpi`, `digest` and `full` (against the branch's `none`), the digest split of `digest_split.py` (with the digest
without hashing against `none` and the hash probe; its JSON is uploaded under `split/`), the sampling benchmark, the intralogistics modes
(against the branch's `none`, at half the local size: `--shifts 10`) and a details table are written to the step
summary without gating, and every result JSON is uploaded as an artifact.

## Logging, warm seeks, replications and noise calibration

`run.py --log-info` adds one INFO log per job arrival, written to a temporary local file. Use the same option
for both `default_logging` and `bare`; the latter closes its sinks but still makes every log call. These pairs
are reported by CI and guarded against comparison with a workload without logging. File output is inside the
measured build/run/close interval.

`run.py --mode full` reports both cold seeks and immediate repetitions of the same cursor with a warm chunk
cache (`warm_seek_p50_ms`, `warm_seek_p95_ms`, `warm_seek_max_ms`). Cold still means empty reader cache,
not cold OS cache. The TypeScript equivalent, including isolated wire decoding, is documented in
[`studio/packages/trace/README.md`](../studio/packages/trace/README.md).

```sh
uv run python benchmarks/bench_replications.py --replications 8 --horizon 1000 --workers 2 --repeat 3
uv run python benchmarks/calibrate_noise.py /tmp/artifacts/bench-3.14 /tmp/artifacts/bench-pypy-3.12
```

The replication measurement includes Runner setup, model construction, simulation, result extraction, environment
close, and spawned-pool startup/teardown. It checks identical results for every seed across repeated sequential
and parallel runs. Short runs can be slower in parallel because startup is included.

The calibration tool resamples independent process medians, not individual repetitions, and reports uncertainty
in the head/baseline ratio. Its upper bound estimates false-failure noise; a slow baseline can widen the lower
bound without increasing false failures. Three processes give limited evidence: keep the artifacts of several
runner batches before changing a band.

## Studio local execution

Run each sample in a fresh interpreter, from an installed package or with
`PYTHONPATH=src` in a checkout:

```sh
uv run python benchmarks/studio_execution.py --events 100
uv run python benchmarks/studio_execution.py --events 20000
uv run python benchmarks/studio_backpressure.py --action cancel
uv run python benchmarks/studio_backpressure.py --action timeout
uv run python benchmarks/studio_backpressure.py --action quotas
```

The cold-run harness separates snapshot/setup/inspection/ready/publication/close.
It samples progress at 50 ms and reports OS high-water RSS; different dependency
inventories affect cold startup, so isolated samples are not interpreter rankings.
The backpressure harness writes a temporary 320 MiB artifact, withholds the ACKs
of its fragments while draining control, and checks real spool bounds, heartbeat
gaps, cancellation/no-ACK timeout and execution PID disappearance. Allow at least
60 seconds for the timeout case and sufficient temporary disk. It uses internal
interfaces intentionally; neither script is installed as a public command. These
harnesses currently require POSIX `resource` and PID inspection; native Windows
containment is checked by the separate execution test lane.

`node benchmarks/studio_latency.mjs /absolute/installed/python /tmp/latency.json`
starts an installed Studio on a temporary 160-event model. It timestamps the
receiver's returns in a benchmark-only wrapper and observes the next animation
frame after the controller updates the displayed time. Same-host epoch clocks
include worker→coordinator→HTTP/websocket→reader/render delay; initial bootstrap
is excluded and Follow is explicitly enabled. It checks at least three committed
updates, zero page errors and ≤2 seconds per observed update. This does not change
the production websocket schema or package runtime.

## Studio replication throughput

`studio_throughput.py` measures how fast the local coordinator turns replications into published runs. It
generates the same `@model` project as `studio_execution.py` (a counter emitting `--events` domain events), prepares
it once, then runs `--replications` replications as one experiment on the experiment scheduler, each with a distinct
seed and the same parameters. Run one configuration per fresh interpreter, from an installed package or with
and the same parameters. Run one configuration per fresh interpreter, from an installed package or with
`PYTHONPATH=src`:

```sh
uv run python benchmarks/studio_throughput.py --replications 32 --events 100 --worker eva --json /tmp/t100.json
uv run python benchmarks/studio_throughput.py --replications 32 --events 20000 --worker eva --json /tmp/t20000.json
```

`--slots` accepts 1, 2 and 4 and sets the number of local experiment slots (`SlotConfig(local=N)`). `--worker` is
a free label (host name) copied into the JSON.

After the coordinator closes, the script runs the same model, horizon and seeds through `Runner` (sequential,
in-process, no trace) and reports the per-replication difference as the coordinator's overhead. That difference
includes the isolated worker process, snapshot materialization, the full-level trace and its staging, and
publication. Per replication it reports dispatch→ready, ready→publication, store commit (the time inside `publish`,
measured by a benchmark-only wrapper around the module function; no source change), the slot that ran it,
coordinator CPU time and the coordinator's RSS high-water. CPU time of the worker is only
visible once it is reaped at `close()`, so `children_cpu_per_execution` divides by replications plus the one inspection
run of `prepare()`. Numbers are single observations from hosts that were not quiesced, not warmed-throughput claims.

