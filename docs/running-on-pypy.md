# Running on PyPy

The supported built-in simulation engine, release/dispatching policies, intralogistics modules, text/JSON/SQLite logging and trace recording have been exercised on PyPy 3.11 with seeded outputs matching CPython for the tested workloads.

You can use PyPy when it helps your workload — typically long, compute-heavy simulations and
large multi-run studies — without changing any of your code.

## Why 3.11?

PyPy's latest release implements the **Python 3.11** language. simulatte therefore keeps its
source within the 3.11 language (`requires-python = ">=3.11"`) so it runs on PyPy as well as on
CPython 3.11+. When PyPy ships a 3.12 release, this floor can rise.

## Installation (with uv)

[`uv`](https://docs.astral.sh/uv/) can download and manage a PyPy interpreter for you:

```bash
# 1. Install a PyPy 3.11 interpreter
uv python install pypy-3.11

# 2. Create a PyPy virtual environment
uv venv --python pypy-3.11 .venv-pypy

# 3. Install simulatte into it
uv pip install --python .venv-pypy simulatte

# 4. Run your simulation on PyPy
.venv-pypy/bin/python my_simulation.py
```

Your simulation scripts are unchanged — only the interpreter differs. The base install excludes NumPy,
Matplotlib, and Gymnasium. For plots, install `simulatte[plot]`; for the experimental Gymnasium wrapper,
install `simulatte[rl]` (or `simulatte[all]` for both).

## Supported features on PyPy

| Capability | PyPy 3.11 |
|---|---|
| Simulation engine + all release/dispatching policies | ✅ fully supported |
| Intralogistics (AGV fleet, warehouse, graph, routing, traffic control) | ✅ fully supported |
| Text / JSON logging | ✅ supported |
| Trace recording and reading (`TraceRecorder`, `Trace`) | ✅ supported |
| SQLite logging (`Environment(log_db_path=…)`) | ✅ supported |
| Plotting (collector `plot_*`, …) | ⚠️ works, but matplotlib/numpy run through PyPy's slower `cpyext` C-extension bridge |
| `simulatte.experimental` (Gymnasium RL wrapper) | ⚠️ best-effort — depends on numpy/gymnasium via `cpyext`; the module is unstable regardless |

Notes:

- The pure-Python dependencies (`simpy`, `tqdm`, `tabulate`) are first-class on PyPy.
- `matplotlib` and `numpy` are only needed for **plotting** and the experimental RL module —
  they are never on the simulation hot path. Headless simulations that do not use the RL wrapper
  need neither extra. The PyPy CI lane runs the core and intralogistics suites without either extra;
  dependency-related skips are limited to NumPy-specific checks and the optional RL export check. Plotting and RL tests
  run on CPython with all extras installed.

## Determinism across interpreters

Within one interpreter, runs are fully deterministic under a fixed `Environment(seed=...)`. Across
CPython and PyPy, the standard-library `random.Random` streams are **byte-identical**, so seeded
simulations evolve the same way.

Simulatte sums floating-point values that feed events, dispatching priorities, due dates or KPIs with
`math.fsum`, which is exactly rounded on every interpreter. (The builtin `sum()` is compensated on
CPython 3.12+ and plain on CPython 3.11 and PyPy, so it can differ in the last bit under cancellation.) The
reference workloads therefore give the same semantic digest on CPython and PyPy. The guarantee covers the
library's own sums and the tested workloads: a custom model that sums signed terms of very different
magnitudes with `sum()` on the decision path can still diverge, and results that go through the platform's
`libm` (`log`, `exp`) may differ in the last bit between platforms. The run manifest records the interpreter,
so a digest mismatch can be explained. If you need cross-interpreter bit-reproducibility, validate your own
model.

## Performance

PyPy's JIT can improve throughput on long, compute-heavy runs (it pays off after warmup, so
short one-shot simulations may see little benefit or a small startup cost). The gain is
workload-dependent — benchmark your own model. Keep CPython as your default for development,
plotting, and the experimental RL module.

### Recording overhead on PyPy

Recording costs more on PyPy than Simulatte's accepted targets. On the Linux x86-64 runners used by CI, with
PyPy 8.0.1 / Python 3.11.17, the production benchmark (`jobshop10-u90-5k`) took the following multiples of the
time of the same simulation with metrics and recording disabled, over five CI runs on 30 November and
1 December 2026:

| Recording | PyPy 8.0.1 | PyPy target | CPython 3.14.10 |
|---|---:|---:|---:|
| Semantic digest | 5.4–6.3× | 4.3× | 2.9–3.1× |
| KPI trace | 5.6–6.6× | 4.5× | 3.3–3.5× |
| Full trace | 7.0–8.6× | 7.0× | 4.3–4.6× |

The recording measurements are report-only, so passing CI does not imply that the PyPy targets are met. The
tested runs give the same trajectories and semantic digests on both interpreters.

The largest single part of the cost is PyPy's own BLAKE2. The semantic digest is a BLAKE2b-256 hash computed
with `hashlib.blake2b`, and the `_blake2` module shipped with PyPy hashes about ten times slower than
CPython's. On an Apple M4 Pro (macOS arm64) PyPy 8.0.1 and PyPy 7.3.22 both hash about 145 MB/s where
CPython 3.14 hashes about 1,500 MB/s; the BLAKE2b source that PyPy ships, compiled on the same machine, gives
151 MB/s without optimization and 1,535 MB/s with `-O2`. In the production benchmark on that machine the
digest adds 0.89 s to a run of 0.23 s (4.9×), and 0.43 s of it is spent in `hashlib.blake2b`; the rest is
building the events (0.15 s), projecting them (0.10 s) and encoding them with MessagePack (0.22 s), which
together take 3.0× the unrecorded run. `benchmarks/digest_split.py` reproduces this split, and its
`--hash-probe` option measures the hash alone.

Simulatte has no supported way around it: the digest is defined as BLAKE2b-256 over fixed bytes, the standard
library is the only implementation it uses, and fewer or larger `update` calls do not change the time, which
follows the number of bytes hashed. If recording cost matters, compare CPython and PyPy on your own model and
exact interpreter version, and consider CPython for digest-heavy and trace-heavy runs.

This is tracked in [issue #59](https://github.com/dmezzogori/simulatte/issues/59). The targets remain
unchanged.
