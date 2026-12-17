# Reproducibility

A run is reproducible when the same inputs give the same run again, on your machine or a reader's. This page
explains what Simulatte does for that: one seed per environment, a named random stream for each source of
randomness, a digest that says whether two runs are the same, and a manifest that records what a run was made
of. After it you can check that two runs are equal and write components whose randomness stays reproducible.

You should know the `Environment` from the [quickstart](../introduction/quickstart.md).

## One seed for the whole run

`Environment(seed=...)` takes an integer from 0 up to, and not including, 2^63. Every random draw of the run
derives from it, so the same seed and the same model give the same run. Without a seed the environment draws
one at random; `env.seed` returns it, so a run you did not seed can still be repeated.

Simulatte never uses Python's global `random` module, and nothing seeds it for you. Code of yours that calls
`random.random()` is outside the seed and makes a run differ from one execution to the next.

## Named streams

Randomness comes from named streams. `env.rng(name)` returns a `random.Random` whose seed is derived from the
environment's seed and the name:

```python { .run }
from simulatte import Environment

env = Environment(seed=1)
print(f"{env.rng('inspection').random():.4f}")
print(env.rng("inspection") is env.rng("inspection"))
```

```text
0.7230
True
```

Because a stream's seed depends only on those two values, streams are independent of one another and of the
order in which they are created. This has two consequences:

- Adding a source of randomness to a model does not change the draws of the others.
- Two variants of a model that use the same stream names face the same random inputs under the same seed. A
  comparison between them is then sharper; see
  [common random numbers](experiments.md#seeds-and-common-random-numbers).

The built-in components name their streams after their entity, for example `router/interarrival` for the
arrivals of the router `router`.

## Distributions are descriptions

A distribution of `simulatte.distributions`, such as `Exponential(2.0)`, holds no generator. It describes a
random variate, and a component binds it to one of its streams. In a component of your own, do the same with
`env.bind`:

```python { .run }
from simulatte import Environment
from simulatte.distributions import Exponential

env = Environment(seed=1)
duration = env.bind(Exponential(2.0), kind="scalar", stream="inspection/duration", owner="inspection")
setup = env.bind(1.5, kind="scalar", stream="inspection/setup", owner="inspection")
print(f"{duration():.4f} {duration():.4f} {setup()}")
```

```text
0.0723 1.2185 1.5
```

`bind` returns a function to call for each draw. It accepts a distribution or a plain number, so a user of your
component can pass either. `kind` says what the function looks like:

| `kind` | The function | Accepts |
|---|---|---|
| `"scalar"` | takes nothing, returns a number | a distribution, a number |
| `"routing"` | takes nothing, returns a sequence of servers | a routing description, a fixed sequence |
| `"contextual"` | takes any arguments, returns a number | a distribution, a number |

!!! warning "A plain function is accepted, and cannot be reproduced"
    `bind` also accepts any callable, such as `lambda: random.gauss(5, 1)`, and uses it unchanged. Simulatte
    cannot know what it draws from. The owner is added to `env.opaque_sampler_owners` and the run's manifest is
    marked incomplete. Pass a distribution, or draw from `env.rng(...)` inside your function.

## The digest

The digest is a hash of the run itself: the initial state and every domain event, with its time, its fields and
the state changes it makes. Two runs have the same digest exactly when the same things happened in them, in the
same order.

```python { .run }
from simulatte import Environment
from simulatte.builders import build_immediate_release_system
from simulatte.scenario import Scenario


def digest(seed: int) -> str:
    env = Environment(seed=seed)
    env.enable_digest()  # before the run starts
    build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
    env.run(until=200)
    return env.fingerprint().digest


print(f"same seed, same run: {digest(7) == digest(7)}")
print(f"another seed, same run: {digest(7) == digest(8)}")
```

```text
same seed, same run: True
another seed, same run: False
```

The digest leaves out what only observes the run. Log records, KPI samples, labels and the presence of
collectors, subscribers or a recorder do not change it. That is the rule behind every observer: you can attach
one to a run without changing the run.

`env.fingerprint()` returns the digest together with the KPI scalars of all collectors. A `TraceRecorder`
enables the digest by itself and writes the fingerprint at the end of the file, which is what
[`Trace.verify()`](traces.md#check-a-trace) checks.

Compare digests of runs made on the same platform and interpreter. Across platforms the last digit of a
floating-point result can differ, and with it the digest. The manifest records the platform and the interpreter,
so a mismatch can be explained.

## The run manifest

`env.manifest()` records what is needed to make the run again:

- the versions of Simulatte, Python and the installed packages, and the platform;
- the seed, as text, and the rule that derives stream seeds;
- the time unit and the warm-up;
- the hashes of the layout;
- once the run has ended, how it was stopped.

A manifest is **complete** when a reader could repeat the run from it. Three things make it incomplete:

- A hash of `Provenance` is missing. Simulatte cannot hash your model, source, inputs and dependencies by
  itself in a plain script, so you pass them.
- A plain function was bound where a distribution was expected.
- The run was stopped with `env.run(until=<a SimPy event>)`, which the manifest cannot describe.

```python { .run }
from simulatte import Environment, Provenance
from simulatte.builders import build_immediate_release_system
from simulatte.scenario import Scenario

provenance = Provenance(model="sha256:1f0c", source="sha256:9a41", inputs="sha256:77e2", dependencies="sha256:c3b8")
env = Environment(seed=7, time_unit="minute", provenance=provenance)
build_immediate_release_system(env=env, scenario=Scenario(n_servers=3))
env.run(until=200)

manifest = env.manifest()
print(f"complete: {manifest.complete}")
fields = manifest.merged()
for key in ("seed", "time_unit", "warmup", "rng_derivation"):
    print(f"{key}: {fields[key]!r}")
print(f"stopping_policy: {dict(fields['stopping_policy'])}")
```

```text
complete: True
seed: '7'
time_unit: 'minute'
warmup: 0.0
rng_derivation: 'simulatte-rng-v1'
stopping_policy: {'type': 'horizon', 'horizon': 200.0}
```

The hashes above are placeholders. When you run a model with [`simulatte run`](../studio/running-a-model.md) or
in an [experiment](experiments.md), the command captures the project's files, computes the hashes and fills
`Provenance` for you. A trace carries the manifest of its run as `trace.manifest`.

## See also

- [Experiments and comparisons](experiments.md): replications with seeds chosen for you, and replays that check
  a result.
- [Record and replay a trace](traces.md): a file that can be verified against its digest.
- [Writing components that emit events](emitting-events.md): debug mode, which refuses two different values
  bound to one stream.
