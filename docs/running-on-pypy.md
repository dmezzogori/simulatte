# Running on PyPy

The supported built-in simulation engine, release/dispatching policies, intralogistics modules, text/JSON/SQLite logging and trace recording have been exercised on PyPy 3.12 with seeded outputs matching CPython for the tested workloads.

You can use PyPy when it helps your workload — typically long, compute-heavy simulations and
large multi-run studies — without changing any of your code.

## Which PyPy?

Simulatte is tested on **PyPy 3.12** (the PyPy release that implements the Python 3.12 language). PyPy no
longer updates its 3.11 line ([pypy/pypy#5838](https://github.com/pypy/pypy/issues/5838)), so CI stopped
testing it in December 2026. Simulatte's source stays within the Python 3.11 language
(`requires-python = ">=3.11"`, tested on CPython 3.11), so PyPy 3.11 will probably still run it, untested.

## Installation (with uv)

[`uv`](https://docs.astral.sh/uv/) can download and manage a PyPy interpreter for you:

```bash
# 1. Install a PyPy 3.12 interpreter
uv python install pypy-3.12

# 2. Create a PyPy virtual environment
uv venv --python pypy-3.12 .venv-pypy

# 3. Install simulatte into it
uv pip install --python .venv-pypy simulatte

# 4. Run your simulation on PyPy
.venv-pypy/bin/python my_simulation.py
```

Your simulation scripts are unchanged — only the interpreter differs. The base install excludes NumPy,
Matplotlib, and Gymnasium, and on PyPy 3.12 it has to: NumPy no longer supports PyPy
([numpy/numpy#30416](https://github.com/numpy/numpy/issues/30416)) and no NumPy release installs on PyPy 3.12,
so `simulatte[plot]`, `simulatte[rl]` and `simulatte[all]` do not install there. Plot on CPython, for example
from a trace recorded on PyPy.

## Supported features on PyPy

| Capability | PyPy 3.12 |
|---|---|
| Simulation engine + all release/dispatching policies | ✅ fully supported |
| Intralogistics (AGV fleet, warehouse, graph, routing, traffic control) | ✅ fully supported |
| Text / JSON logging | ✅ supported |
| Trace recording and reading (`TraceRecorder`, `Trace`) | ✅ supported |
| SQLite logging (`Environment(log_db_path=…)`) | ✅ supported |
| Plotting (collector `plot_*`, …) | ❌ matplotlib needs NumPy, which does not install on PyPy 3.12 |
| `simulatte.experimental` (Gymnasium RL wrapper) | ❌ Gymnasium needs NumPy, which does not install on PyPy 3.12 |

Notes:

- The pure-Python dependencies (`simpy`, `tqdm`, `tabulate`) are first-class on PyPy.
- `matplotlib` and `numpy` are only needed for **plotting** and the experimental RL module —
  they are never on the simulation hot path, so their absence on PyPy 3.12 costs no simulation feature. Headless simulations that do not use the RL wrapper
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

Recording costs more on PyPy 8.0 than it did when Simulatte's recording budgets were first set (on
PyPy 7.3.18). On the Linux x86-64 runners used by CI, with PyPy 8.0.1 / Python 3.11.17, the production
benchmark (`jobshop10-u90-5k`) took the following multiples of the time of the same simulation with metrics
and recording disabled, over ten CI runs (nine for CPython) on 30 November and 1 December 2026:

| Recording | PyPy 8.0.1 | PyPy budget | Budget until December 2026 | CPython 3.14.10 |
|---|---:|---:|---:|---:|
| Semantic digest | 5.4–6.6× | 7.3× | 4.3× | 2.9–3.1× |
| KPI trace | 5.6–7.2× | 7.9× | 4.5× | 3.3–3.5× |
| Full trace | 7.0–9.6× | 10.5× | 7.0× | 4.3–6.0× |

The budgets are regression budgets, the worst measured ratio plus 10 %, and are reported by CI without
failing it. They were recalibrated on this runtime in December 2026 and return to the earlier values when
PyPy ships a faster BLAKE2 (see below). The tested runs give the same trajectories and semantic digests on
both interpreters.

The largest single part of the cost is PyPy's own BLAKE2. The semantic digest is a BLAKE2b-256 hash computed
with `hashlib.blake2b`, and the `_blake2` module shipped with PyPy hashes more than ten times slower than
CPython's: 52 to 92 MB/s against 660 to 920 MB/s on the CI runners, and about 145 MB/s against about
1,500 MB/s on an Apple M4 Pro (PyPy 8.0.1 and PyPy 7.3.22 alike), while SHA-256 runs at the same speed on
both interpreters. The BLAKE2b source that PyPy ships, compiled on the M4 Pro, gives 151 MB/s without
optimization and 1,535 MB/s with `-O2`.

On the CI runners the digest takes 5.3 to 6.3× the unrecorded run, and 3.1 to 3.5× without the time spent in
`hashlib.blake2b` (four runs); the rest is building the events, projecting them and encoding them with
MessagePack. This part, the one Simulatte controls, has its own budget on PyPy, 3.8×, also reported by CI.
`benchmarks/digest_split.py` measures the split, and its `--hash-probe` option the hash alone.

Simulatte has no supported way around the hash: the digest is defined as BLAKE2b-256 over fixed bytes, the
standard library is the only implementation it uses, and fewer or larger `update` calls do not change the
time, which follows the number of bytes hashed. In absolute time a recorded run can still be faster on PyPy
than on CPython, since the unrecorded run is. If recording cost matters, compare CPython and PyPy on your own
model and exact interpreter version.

The figures above were measured on PyPy 3.11, before CI moved to PyPy 3.12, which shares the same `_blake2`
build. PyPy has fixed the cause upstream ([pypy/pypy#5838](https://github.com/pypy/pypy/issues/5838)): its
bundled C extensions were compiled without optimization, and its BLAKE2 sources are now CPython's. The fix is
expected in the next PyPy 3.12 release, not in PyPy 3.11.

This is tracked in [issue #59](https://github.com/dmezzogori/simulatte/issues/59).
