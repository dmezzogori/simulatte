# Running on PyPy

This page installs Simulatte on PyPy and says what works there. After it you can run your models on PyPy
without changing them, and you know what to check before you rely on it.

PyPy can shorten long, compute-heavy runs and large multi-run studies. You need
[uv](https://docs.astral.sh/uv/), or a PyPy 3.12 interpreter installed in another way.

## Which PyPy

Use **PyPy 3.12**, the PyPy release that implements Python 3.12. Simulatte requires Python 3.12 or later, so
earlier PyPy lines do not install it.

## Install

uv downloads and manages a PyPy interpreter:

```bash
uv python install pypy-3.12
uv venv --python pypy-3.12 .venv-pypy
uv pip install --python .venv-pypy simulatte
.venv-pypy/bin/python my_simulation.py
```

Your scripts are unchanged; only the interpreter differs.

Install the base package, not `simulatte[plot]`, `simulatte[rl]` or `simulatte[all]`: Matplotlib and Gymnasium
need NumPy, which no longer supports PyPy ([numpy/numpy#30416](https://github.com/numpy/numpy/issues/30416)) and
does not install on PyPy 3.12.

## What works

| Capability | PyPy 3.12 |
|---|---|
| Production control: every release policy and dispatching rule | supported |
| Intralogistics: fleets, holders, routing, traffic control | supported |
| Text, JSON and SQLite logging | supported |
| Trace recording and reading (`TraceRecorder`, `Trace`) | supported |
| Plotting (the collectors' `plot_*` methods) | not available: needs NumPy |
| The experimental Gymnasium wrapper | not available: needs NumPy |

No simulation feature needs NumPy. To plot results of a PyPy run, record a trace on PyPy and read it on CPython.

## Results across interpreters

Under one interpreter, a run with a fixed `Environment(seed=...)` is deterministic. The same seed also gives the
same run on CPython and PyPy: the random streams are identical, and Simulatte sums the floating-point values
that feed events, priorities, due dates and KPIs with `math.fsum`, which rounds exactly on both.

Two things in your own model can still make the interpreters differ in the last bit of a number:

- the builtin `sum()` over terms of very different magnitudes, on a path that feeds a decision. Use `math.fsum`
  there;
- functions of the platform's maths library, such as `log` and `exp`, when the two interpreters run on different
  platforms.

The run manifest records the interpreter. If you need the same digest on both, check it on your own model.

## Performance

PyPy's JIT pays off after a warm-up, so a long run gains and a short one may not. The gain depends on the model:
measure yours. Keep CPython for development, plotting and the Gymnasium wrapper.

!!! warning "Recording costs more on PyPy"
    The digest of a run is a BLAKE2 hash, and PyPy's BLAKE2 is more than ten times slower than CPython's. A
    recorded run, or one with the digest enabled, therefore loses more time to recording on PyPy than on
    CPython, although it can still be the faster of the two.
    `benchmarks/digest_split.py --hash-probe` measures the hash on your interpreter. PyPy has fixed the cause
    upstream ([pypy/pypy#5838](https://github.com/pypy/pypy/issues/5838)); the state of this limit is in
    [issue #59](https://github.com/dmezzogori/simulatte/issues/59).
