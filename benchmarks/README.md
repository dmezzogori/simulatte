# Benchmarks

Overhead benchmarks of spec `specs/2026-10-08-sp1-events-trace-design.md` §14 (budgets of the global design
§C1.9). They compare the current branch with `simulatte==0.12.0`, the last release before the event bus and the
trace, and measure the recording modes of the branch. Results of gate G3 are in `specs/research/sp1-g3-report.md`.

The scripts are not part of the package or of the test suite. They import `simulatte` from the environment of
the interpreter that runs them, so each version is installed in its own virtual environment.

## Files

| File | Purpose |
|---|---|
| `workload_gen.py` | Draws a job-shop workload once and writes it as JSON (arrival, SKU, routing as server indices, processing times, due date per job). |
| `feeder.py` | Builds a 10-server LumsCor job shop with constructors present in both versions and replays a workload through `PreShopPool.add`, without the router and without any random draw. Checks the job and operation counts and fingerprints the trajectory. |
| `run.py` | Times one mode (`none`, `default`, `default_logging`, `bare`, `kpi`, `digest`, `full`) on a workload: warm-up runs, timed runs, optionally in several fresh processes; peak memory in a separate process; in modes `kpi` and `full` the trace size, in mode `full` also the chunk count and cold-seek latency. Writes JSON. |
| `intralogistics.py` | Branch-only workload `intralogistics-buffers-v1`: `examples/intralogistics_advanced.py` on buffers, scaled up (20 AGVs, an outbound order of one to three pallets every 30 to 60 time units, 20 shifts of 28,800 time units: about 20,000 orders; receiving a source and dispatch a sink buffer). Modes `none`, `bare`, `kpi`, `digest` and `full`, the JSON of `run.py`; every mode is reported as a ratio to the branch's own `none`. |
| `compare.py` | Compares two results; exits 1 when both are mode `none` and the median overhead exceeds `--budget + --noise` (`--budget` has no default and is required for such a pair), 2 when the results are not comparable (`--allow-different-trajectory` accepts different counts and hashes, reported only). The Limit column shows the sum and its parts. |
| `bench_sampling.py` | Router-only workload: a `Scenario.pure_job_shop` router generates a fixed number of jobs into a counting sink (no processing); reports jobs and sampler calls per second. |
| `summarize.py` | Markdown tables of results (time, peak memory, trace, seeks, sampling) and of their provenance (commit, logging level, hardware). |
| `strip_debug.py` | Writes a copy of an installed 0.12.0 without its `env.debug(...)` calls, to isolate what SP1 added on the unobserved path; the CI gate's second baseline (D55). |
| `layout_safety.py` | The randomized safety check of layout-built traffic models (spec §8.4): worlds of `tests/intralogistics/random_worlds.py` (fleets, buffers and transport requests, with the battery mapping) by seed range, both traffic controllers and the three routers, `env.run()` without `until`, under the traffic monitor; prints what the monitor saw (runs that reached their end, arcs, waits, resolved deadlocks, stuck waits, missions concluded, simulated time) for all runs, the `ReservationController` runs and the undersized worlds apart; runs the `ReservationController` runs of the worlds that draw `WaitOnly` also under `StandardTrafficPolicy`, reported apart, so that the standard policy covers every world; exits 1 on a violation, an exception, a run that does not return within its wall-clock limit, or a failure that is a defect of these worlds (`stalled`, `invalid_decision`, `battery_depleted` outside the undersized worlds) (POSIX only). Not part of CI. |
| `large_fleet.py` | Branch-only intralogistics world and runner: 2,562 nodes (a 50 x 50 lattice of one-way aisles and the spurs of its facilities), 100 AGVs, 12 sites of four buffers on the border (two sources, two sinks), 8 parking areas, 6 charging stations and a seeded Poisson stream of transport requests (`--rate`, per AGV per hour), under `--controller reservation` or `free` and `--router default`, `astar`, `fastest` or `congestion`. Runs in slices of `--slice` simulated seconds and prints one line per slice (open requests, traffic waits, deadlocks, memory) and a summary; `--digest` adds the fingerprint of every slice, `--battery` sets the battery capacity, `--profile FILE` writes cProfile stats. Exit status 1 when the run fails (`RunFailure`; the kind and the diagnosis are printed), 2 when `--budget` cuts it after that many wall seconds or it is interrupted. A measurement, not a CI gate; `tests/intralogistics/test_large_fleet_benchmark.py` runs a small world. |
| `layout_overhead.py` | Branch-only measurement of what a layout costs a production model (spec `specs/2026-11-23-layout-only-models-design.md` §9): construction, `layout.prepare()`, activation, the first bundle hash, preparation of a transport network of 16 to 1,600 nodes (`Explicit` and `Lattice`), and the run of a 10-server job shop with the layout created while building and at activation. Prints the median and minimum of `--repeat` timed repetitions in milliseconds; `--json` writes them. Not part of CI. |
| `digest_split.py` | Branch-only measurement of where the time of mode `digest` goes (issue #59): the workload run in five stages, each in fresh interpreters (`none`; events built and delivered only; projection; MessagePack encoding; the digest as it ships), with the median wall time of each and what it adds to the one before. The last step is the time spent in `hashlib.blake2b`. `--hash-probe` measures `hashlib.blake2b` and `hashlib.sha256` alone, in MB/s, without importing simulatte. `--processes` pools the samples of several interpreters per stage; `--json` and `--summary` write the result, with the digest without hashing against `none` (budget on PyPy: D107). Run by the CI bench job, reported only. |
| `plant_policy_safety.py` | The legality benchmark of the plant's reference policies (plan 4, Task 56): the worlds of `tests/intralogistics/plant/test_policy_legality.py` by seed range (`--worlds`, `--first`; the gate runs 1,000 from 9961000), each a drawn plant (network as plan 3's generated networks, 1 to 3 vehicles per fleet, both management modes, `congestion` on or off), a built-in demand with automatic profiles, the battery inactive or active and one registry name per slot, run 4 simulated hours with `PlantInvariants` (`--no-invariants` leaves them out) in at most 4 worker processes (`--jobs`) of a `ProcessPoolExecutor`, which reuses each worker from world to world (every world builds its own environment and plant), with a wall-clock limit per world (`--limit`; a world cut by it is counted apart); prints the outcomes, the deadlocks by shape (W84's swap, W71's first residual, the aisle crossing, other), the worlds with `congestion` on (the only evidence of F-34) by traffic policy and those under free flow apart, the deadlocks and depletions by charging and rest policy, the waits naming a lane zone (held, gated, bundled), each deadlock with its diagnosis, and the runs that stood still (W82); exits 1 on an `invalid_decision`, a `stalled`, a wait for a row, a deadlock in which a vehicle holds a lane zone, or a world that raised (POSIX only). `--area-assignment NAME` puts that registry name in every world's area assignment slot instead of the drawn one (W96). Not part of CI; `tests/intralogistics/plant/test_plant_benchmarks.py` runs two worlds. |
| `plant_deadlock_survey.py` | The plant's reference scenarios with the named policies, by family (plan 4, Task 57; W85, W88): `--seeds` runs the SR-03A survey's constant part (AC-53's set-up: an order every 300 s by the built-in demand with `FixedComposer`, `run.seed` each seed; the survey is 20261129 and 9960200:9960400), `--random` its random part (the review's `sr03a-drawn`, `DrawnDemand` with interarrival exponential(300); 9960400:9960600), `--family` one of Task 57's table (the aisle investigation's nine, the review's eleven, `sr04-battery`, and W84's `swap` as `test_swap.py` builds it; `--first N` its first runs), under `WaitOnly` or `--traffic standard`, with `--policy as-first-worded` for W88's comparison (`AsFirstWorded`), `PlantInvariants` on except in the SR-04 families. Each run is a fresh worker process (`spawn`, `max_tasks_per_child=1`), at most 4 at once (`--jobs`), with the family's wall-clock limit (`--limit`; a cut run is counted apart, so is one past the table's step cap); `--in-process` runs them in this process. One JSON line per run, appended to `--out`: the commit (`+dirty` when the tree has changes), the interpreter, the demand trace's `sha256`, outcome, each `RunFailure`'s instant, vehicles, nodes, held and requested resources and deadlock shape, the two standstill rules (W82), orders issued and completed, every KPI of `Plant.attach_kpis`, the deadlocks resolved and unresolved with each `traffic.deadlock` counted once, and the time the lines wait for a pick-up; `--trace LABEL|SEED ... --trace-dir DIR` records a full trace of those runs; `--summary FILE ...` prints the counts per family, part, traffic and policy and flags repeated rows. `--area-assignment` names the area assignment policy (by default the reference set's `AssignAtRetrievalStart`, W96; `AssignAtRetrievalStart:F` for that `margin_factor`, W103; the figures measured before W96 ran `AssignAtRelease`). Exits 1 on an `invalid_decision`, a `stalled` or a run that raised (POSIX only). Not part of CI; `tests/intralogistics/plant/test_plant_benchmarks.py` runs two seeds. |
| `plant_load.py` | SR-04 under load with the named policies (plan 4, Task 58; companion §16.4, AC-54, P4-D17): `sr04_config()` with the built-in demand and `FixedComposer`, `run.seed` each of `--seeds` (AC-54: 20261129, 20261130, 20261131), to `t_1` = 3,196,800 s (`--horizon H`: warm-up 0 and observation H), under `WaitOnly` or `--traffic standard`, `--policy as-first-worded` for W88's comparison, `PlantInvariants` off (`--invariants on`), `--trace` for a full events trace (`--keep DIR` keeps it), `--profile` for a run under cProfile. Each run is a fresh worker process (`spawn`, `max_tasks_per_child=1`), one at a time unless `--jobs` (at most 4), with a wall-clock limit (`--limit`) and a step cap (`--steps`); a cut run is counted apart. One JSON line per run, appended to `--out`: the commit, machine, operating system, interpreter and package versions, the load averages before and after, the outcome (W82's standstill rules, a `RunFailure` with its diagnosis), wall seconds, SimPy steps, events emitted, peak memory (`ru_maxrss`), bytes of the events and demand traces, steps per second, simulated over wall time, pallets created, missions concluded by type, the final state (backlog past and not past its deadline, trucks in the yard and at docks, ready pallets on the stands, rack occupancy, staging), every KPI of `Plant.attach_kpis` (mission times from `PlantKPIs`, W87), the deadlocks counted once and the lines' wait for a pick-up (W88); with `--profile` the own time by part of the code (a builtin's given to its callers), the cumulative time of the policies' `decide` and `choose`, the routers' `route` and the decision rounds, and the functions of most own time. `--summary FILE ...` prints the rows again, with each profile's overhead against the unprofiled run of its seed. `--area-assignment` names the area assignment policy (by default `AssignAtRetrievalStart`, W96; `AssignAtRetrievalStart:F` for that `margin_factor`, W103; `AssignAtRelease` for the figures measured before it). Exits 1 on an `invalid_decision`, a `stalled` or a run that raised (POSIX only). Not part of CI; `tests/intralogistics/plant/test_plant_benchmarks.py` runs seed 20261129 to 200,000 s with and without a trace. |
| `plant_reference_table.py` | The reference table of the named policies (final fix round, Task 10; W93, with W91 and W92; the plant guide's "Reference table"): SR-01, SR-02, SR-03A-D and SR-04 on `--seeds` (by default AC-54's 20261129 to 20261131; `--scenarios` selects), with the policies that `named_controller` of `tests/intralogistics/plant/named.py` names, once under each area assignment policy (`--area-assignments`, both by default: `AssignAtRelease`, which SR-01 lists, and `AssignAtRetrievalStart`, the reference set's, W96; `AssignAtRetrievalStart:F` runs that `margin_factor`, W103), under `WaitOnly`, `builtin_demand(composer=FixedComposer())` and `PlantInvariants` off; SR-04 runs its warm-up of 604,800 s and `--sr04-observation` seconds (604,800 by default; 2,592,000 is the companion's window). Each run is a fresh worker process (the `spawn` start method, `bounded_runs.py`), at most `--jobs` at once (3 by default and at most), with a wall-clock limit (`--limit`) that the parent enforces by terminating the process, so it runs on Windows as on POSIX, and a step cap. Prints the table as Markdown (`--out` writes it to a file, `--json` one record per run; 24 runs by default, 272 and 267 s on bigboss at 76a2cc4b, each table with a column for the area assignment and its rows in the order scenario, seed, policy): each run's horizon, window, outcome, demand trace `sha256`, platform and interpreter; the orders, lateness, the missions' times, the yard wait, the rack stock's mean and maximum (W103) and the lines' wait for a pick-up (W92); and the fleets' utilisation, the traffic waits and deadlocks and the energy. The table is a pure function of the runs (wall time, load and commit go to standard error). Exits 1 on a failure, a standstill by the guide's filter (W82 as amended), a cut run or an exception. Not part of CI; `tests/intralogistics/plant/test_plant_benchmarks.py` runs SR-01 and SR-02 on one seed. |
| `plant_realistic_seeds.py` | The realistic plant on seeds, a row a seed and totals (W94; the examples page's "Plant realistic" compares two `--json` files of it with `plant_realistic_compare.py`): the text of `examples/plant_realistic.py` with `HOURS` (`--hours`, 24 by default) and `SEED` replaced, on `--seeds` (3001 to 3010 by default, the examples page's seeds, which tuned nothing), so that the table is the script's own. Each run is a fresh worker process (the `spawn` start method, `bounded_runs.py`), at most `--jobs` at once (4 by default and at most), with a wall-clock limit (`--limit`, 1,200 s) that the parent enforces by terminating the process, so it runs on Windows as on POSIX; a full day of the example as it stands took 109 to 150 s a run with four at once, under either area assignment, and 119 to 172 s with 10 % more orders. Prints a Markdown row a seed (orders due and completed, late orders and share, lateness, the yard wait's mean, count and maximum, rack occupancy, dock stay, utilisation and charges of each fleet, the least and largest idle share and wait for a pick-up of the lines, from an observer of the lines' events) and the totals over every seed and over the seeds outside `--screening` (by default the seeds used to tune the plant: 2001 to 2005 for its counts, 5101 to 5110 and 5211 to 5220 for the area assignment's margin factor, printed as ranges); `--json` writes one record a run (each line's idle share and wait for a pick-up included); `--area-assignment NAME` replaces the script's area assignment policy by a registry name or by `AssignAtRetrievalStart:F` (that `margin_factor`, W103), and `--interarrival MEAN` runs the plant as the script sized it with an exponential interarrival of that mean (the script's mean over 1.1, 654.5, for 10 % more orders), both made in the worker by wrapping `plant_controller` and `build_plant` and checked after the run against what the plant applied, which each record gives (`applied`), so that a script that no longer builds through them raises instead of running unchanged (W104); the table's first line reads the warm-up from the script's configuration; wall time and load go to standard error. Exits 1 on a `RunFailure`, a cut run or an exception. Not part of CI; `tests/intralogistics/plant/test_plant_benchmarks.py` runs one seed for one hour with both variants. |
| `plant_realistic_compare.py` | The examples page's tables of the realistic plant (W104): two `--json` files of `plant_realistic_seeds.py` on the same seeds (a baseline, then the runs compared with it; `--labels` names the columns), and a Markdown row for each KPI of the runs (orders due and completed, late orders, the yard wait's mean and maximum, rack stock's mean and maximum, charges of each fleet, each line's idle share and wait for a pick-up, utilisation of each fleet): the total or mean over the seeds with the least and largest of a seed, for each file, and the difference, second minus first, paired by seed with its 95 % t interval (`simulatte.statistics.paired`). A pure function of the files; `tests/intralogistics/plant/test_plant_benchmarks.py` runs it on two small files. |
| `workloads/` | The committed CI-size workloads. |

## Workloads

| File | Jobs | Utilization | Seed | Use |
|---|---|---|---|---|
| `workloads/jobshop10-u90-5k.json` | 5,000 | 0.90 | 1 | CI gate |
| `workloads/jobshop10-u95-5k.json` | 5,000 | 0.95 | 2 | CI gate, congested variant |
| `jobshop10-u90-50k.json` (not committed, 4.8 MB) | 50,000 | 0.90 | 3 | full size, local G3 report |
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
  | `default` | each version's default: `EMAMetricsCollector` called at each completion in 0.12.0, `EMACollector` on the branch, a bus subscriber of `job.finished` (so that event is built) | the default `EMACollector` only | no; budget accepted (D59), report-only until calibrated |
  | `default_logging` | disabled, as in `none` | none | no; budget accepted (D59), report-only until calibrated. Nothing on this shop logs at INFO, so the budget only guards the bus-subscription bookkeeping; measuring logging cost needs a workload that logs at INFO (follow-up) |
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
  difference is part of the comparison (the G3 report quantifies it separately).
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

- **Provenance** (C1.9): every result records `commit` (`git rev-parse HEAD` of the benchmark checkout, else
  `GITHUB_SHA`, else `unknown`; for `head` this is the measured branch, since `simulatte_version` still reads
  0.12.0 on both sides), `log_level` (`SimLogger.get_level()` in 0.12.0, the default of
  `Environment(log_level=...)` on the branch) and `hardware` (machine, CPU model, CPU count), besides the workload
  and interpreter.
- **Seeks** default to 200 per run (`--seeks`); the G3 report used 500.

## Baseline: 0.12.0 without its debug calls

0.12.0 builds an f-string and keyword arguments for `env.debug(...)` at every step even at the INFO level; the
branch removed these calls. To measure SP1's own cost on the unobserved path, strip them from a copy and put it
first on `PYTHONPATH`. The CI gate uses this copy as its second baseline (decision D55):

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
and are reported against each baseline without a budget. The budgets are job-level environment variables in `ci.yml` (decision D55):

| Baseline | Budget | Noise, CPython | Noise, PyPy | Limit, CPython | Limit, PyPy |
|---|---|---|---|---|---|
| Released 0.12.0 (the user-facing promise) | 3 % | 2 % | 7 % | 5 % | 10 % |
| 0.12.0 without `env.debug` calls | 10.5 % on CPython (D106; 6.5 % after the tuning of G3 report §9 until 2026-11-24), 3 % on PyPy | 2 % | 7 % | 12.5 % | 10 % |

The noise bands are the runner-calibrated ones used by CI after #55. The CPython budget against the stripped copy is the pooled worst-case overhead measured over ten interleaved rounds (8.45 %) plus 2.0 points of headroom, the rule of G3 report §9 (decision D106 in `specs/studio-decisions.md`).
The [0.13 release-check report](../specs/research/2026-10-10-013-release-checks.md) records the main-run
margins and the PyPy 8.0.0 recording limitation of that release. The PyPy recording budgets were recalibrated on
PyPy 8.0.1 on 2026-12-01 (decision D107, [issue #59](https://github.com/dmezzogori/simulatte/issues/59)): digest
≤ 7.3×, `kpi` ≤ 7.9× and `full` ≤ 10.5× the branch's `none`, and the digest without hashing ≤ 3.8×; the first three
return to 4.3×, 4.5× and 7.0× when PyPy's BLAKE2 is as fast as CPython's. None is gated.

The job fails when the median mode-`none` overhead exceeds `budget + noise` against either baseline; both
comparisons always run. The step summary has one row per baseline, workload and interpreter, with the limit and
its two parts. Modes `default` and `default_logging` (against each baseline's own), `default_logging` against the branch's `bare`,
modes `kpi`, `digest` and `full` (against the branch's `none`), the digest split of `digest_split.py` (with the digest
without hashing against `none` and the hash probe; its JSON is uploaded under `split/`), the sampling benchmark, the intralogistics modes
(against the branch's `none`, at half the local size: `--shifts 10`) and a details table are written to the step
summary without gating, and every result JSON is uploaded as an artifact.

## Pre-0.13 follow-up measurements

`run.py --log-info` adds one INFO log per job arrival, written to a temporary local file. Use the same option
for both `default_logging` and `bare`; the latter closes its sinks but still makes every log call. These pairs
are reported by CI and guarded against comparison with a workload without logging. File output is inside the
measured build/run/close interval. Normal workloads retain their original behavior.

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
bound without increasing false failures. Three processes give limited evidence: retain artifacts and revisit
calibration across multiple runner batches. The pre-0.13 results and limitations are recorded in
[`specs/research/2026-10-10-pre-013-hardening.md`](../specs/research/2026-10-10-pre-013-hardening.md).

`intralogistics.py` ran its workload on 0.12.0 too, through an API and RNG compatibility shim, until the warehouse
release: its workload `intralogistics-buffers-v1` is built on buffers and transport requests, which 0.12.0 does not
have, so the shim and the modes `default` and `default_logging` (each version's default collector; no collector is
attached by default any more) are gone. The earlier comparisons are kept in
[`intralogistics-baseline.md`](intralogistics-baseline.md).

## Studio local execution (SP4)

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
The backpressure harness writes a temporary 320 MiB artifact, withholds durable
artifact ACKs while draining control, and checks real spool bounds, heartbeat
gaps, cancellation/no-ACK timeout and execution PID disappearance. Allow at least
60 seconds for the timeout case and sufficient temporary disk. It uses internal
interfaces intentionally; neither script is installed as a public command. These
harnesses currently require POSIX `resource` and PID inspection; native Windows
containment is checked by the separate execution test lane.

`node benchmarks/studio_latency.mjs /absolute/installed/python /tmp/latency.json`
starts an installed Studio on a temporary 160-event model. It timestamps durable
receiver returns in a benchmark-only wrapper and observes the next animation
frame after the controller updates the displayed time. Same-host epoch clocks
include worker→coordinator→HTTP/websocket→reader/render delay; initial bootstrap
is excluded and Follow is explicitly enabled. It checks at least three committed
updates, zero page errors and ≤2 seconds per observed update. This does not change
the production websocket schema or package runtime.

## Studio replication throughput (SP5)

`studio_throughput.py` measures how fast the local coordinator turns replications into published runs. It
generates the same `@model` project as `studio_execution.py` (a counter emitting `--events` domain events), prepares
it once, then runs `--replications` replications as one experiment on the SP5 scheduler, each with a distinct seed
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
includes the isolated worker process, snapshot materialization, the full-level trace and its durable receipts, and
publication. Per replication it reports dispatch→ready, ready→publication, store commit (the time inside `publish`,
measured by a benchmark-only wrapper around the module function; no source change), the slot that ran it,
coordinator CPU time and the coordinator's RSS high-water. CPU time of the worker is only
visible once it is reaped at `close()`, so `children_cpu_per_execution` divides by replications plus the one inspection
run of `prepare()`. Numbers are single observations from hosts that were not quiesced, not warmed-throughput claims.
The results and their discussion are in `specs/research/2026-10-12-sp5-throughput.md`, raw JSON in
`specs/research/sp5-data/`.
