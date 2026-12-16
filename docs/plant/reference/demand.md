# Demand

The demand of a plant is its sequence of truck orders. It comes from the built-in generator, from a generator of
your own or from a recorded demand trace. This page is the reference for all three: what an order is and how it
is checked, how the built-in generator draws, how its profiles are constructed and calibrated, and the format
and hash of a demand trace.

You need the demand fields of the [configuration](configuration.md#demand).

## Passing a demand

`build_plant(env, config, controller=..., demand=...)` takes one of:

| `demand` | The run |
|---|---|
| `builtin_demand()` | draws orders from the profiles of the configuration |
| `builtin_demand(composer=c)` | draws order times as above and asks your composer `c` for each composition |
| a factory of your own | calls it once, at the start, for a generator |
| a `DemandTrace` | issues exactly the orders of the trace, at their times, and calls no generator |

## Orders

`Order(sequence, issue, composition, appointment, deviation, deadline, profile=None)`:

| Field | Holds |
|---|---|
| `sequence` | 1, 2, ... ; the order's `id` is `order-<sequence>` |
| `issue` | when the order becomes known, in seconds |
| `composition` | `(SKU id, quantity)` pairs, in the order the batches are produced; never re-sorted |
| `appointment` | when the truck is due |
| `deviation` | the truck's deviation from its appointment; negative for an early truck |
| `deadline` | when loading must be complete |
| `profile` | the index of the profile the order was drawn from, or `None` |
| `quantity`, `actual_arrival` | computed: the sum of the quantities, and `appointment + deviation` |

### The checks at the issue

The plant checks every order when it issues it, whatever its source:

- its SKUs are known and distinct, and its quantities positive integers;
- its quantity is between 1 and 33, and equals the size that its generator declares, if it declares one;
- the first issue is after 0, and each issue is strictly later than the previous one;
- `appointment >= issue + k`;
- `actual_arrival >= issue`;
- `deadline >= appointment`.

A violation stops the run with a `DemandError` that names the generator, the order and the constraint. Nothing is
corrected, resampled, split or merged. A `DemandError` is not a [`RunFailure`](failures.md#what-is-not-a-failure).

The two time constraints are tested in the form in which a generator computes the time, `issue + L`, so every
`appointment = issue + L` with `L >= k` passes whatever the rounding of the sum. `check_order(order, previous=,
skus=, k=, Q=)` makes the same checks outside a run and returns the first violated constraint, in words, or
`None`.

## A generator of your own

A demand factory is any callable that takes a `DemandContext` and returns a generator. The plant calls it once
for each run.

| `DemandContext` | Holds |
|---|---|
| `skus` | the SKU ids, in master order |
| `Q` | `demand.Q` |
| `config` | the `DemandConfig` |
| `k` | the production lead, in seconds |
| `stream(name)` | the environment's random stream `demand.<name>` |

The generator has a `name` and a method `next_order()` that returns an `Order`, or `None` to end the demand. The
plant asks for the first order at the start and for the next when the previous one is issued. A generator may
declare `quantity`, the size every order must have, and a factory may define `check(config)`, called before the
plant is built, which raises `ConfigError`.

A generator receives nothing of the simulation's state, so for one configuration and seed it yields the same
orders whatever the policies are.

```python { .run }
from simulatte.environment import Environment
from simulatte.intralogistics.plant import DemandConfig, DemandContext, Order, check_order


class Steady:
    """Orders of 4 S1 and 2 S2 with exponential gaps of mean 600 s."""

    name = "steady"  # names the generator in a DemandError
    quantity = 6  # the size the plant checks every order against

    def __init__(self, context):
        self.gap, self.skus, self.k = context.stream("interarrival"), context.skus, context.k
        self.issue, self.sequence = 0.0, 0

    def next_order(self):
        self.issue += self.gap.expovariate(1 / 600)
        self.sequence += 1
        appointment = self.issue + max(self.k, 1200.0)
        composition = ((self.skus[0], 4), (self.skus[1], 2))
        return Order(self.sequence, self.issue, composition, appointment, 0.0, appointment + 600.0)


def orders(seed):
    """The plant makes the context; here it is made by hand, to show the generator alone."""
    generator = Steady(DemandContext(("S1", "S2"), 6, DemandConfig(), 1200.0, Environment(seed=seed)))
    return [generator.next_order() for _ in range(3)]


print([order.id for order in orders(7)], [round(order.issue) for order in orders(7)])
print(orders(7) == orders(7), orders(7) == orders(8))  # one seed, one demand; another seed, another
print(check_order(orders(7)[0], previous=None, skus=("S1", "S2"), k=1200.0, Q=6))  # None: no constraint violated
print(check_order(orders(7)[0], previous=None, skus=("S1", "S2"), k=1500.0, Q=6)[:24])
```

```text
['order-1', 'order-2', 'order-3'] [373, 3575, 4642]
True False
None
appointment >= issue + k
```

Pass the class itself as the factory: `build_plant(..., demand=Steady)`.

## The built-in generator

`builtin_demand(composer=None)` draws each order from three components. Each has its own random stream, so
changing one never moves the draws of another:

| Component | Stream | Draws |
|---|---|---|
| arrivals | `demand.interarrival` | `issue_n = issue_(n−1) + Δ_n`, with `Δ_n` from `order_interarrival_time` and `issue_0 = 0` |
| composition | `demand.composition` | the order's pallets by SKU, from the profiles or from your composer |
| truck times | `demand.lead_time`, `demand.deviation` | `appointment = issue + L`, with `L` from `order_lead_time`; the deviation from `arrival_deviation` |

The deadline is `appointment + loading_time_allowance`. The first order is issued after the first interarrival
time, not at 0, and the process runs through the warm-up without a restart. Every order has `Q` pallets.

Each [distribution](configuration.md#distributions) is drawn with one method of Python's `random.Random`:

| Form | Draw |
|---|---|
| `constant(value)` | none |
| `exponential(mean)` | `expovariate(1 / mean)` |
| `uniform(min, max)` | `uniform(min, max)` |
| `triangular(min, mode, max)` | `triangular(min, max, mode)` |
| `gamma(shape, scale)` | `gammavariate(shape, scale)` |

!!! warning "A seed's orders are not guaranteed equal across platforms"
    The draws are those of the standard library, so they depend on the platform's maths library. A seed gives
    the same orders on every supported interpreter on one platform, but the last digit of a logarithm can differ
    between platforms, after which a stream is out of step: about one divergence in 5,000 orders between macOS and
    Linux. To give two machines the same demand, record a [demand trace](#the-demand-trace) on one and replay it
    on the other.

## Profiles

With `composition` a `Profiles`, an order's composition is drawn from **profiles**. A profile has:

| Field of `ProfileSpec` | Meaning |
|---|---|
| `id` | its name |
| `skus` | its SKUs, in master order; the order in which an order's batches are produced |
| `weights` | a positive weight for each SKU, summing to 1 |
| `probability` | the chance that an order is drawn from this profile; the probabilities sum to 1 |
| `alpha` | its concentration, above 0 |

For each order the generator draws a profile by its probability, then splits the order's `Q` pallets over the
profile's SKUs: a Dirichlet draw with parameters `alpha × weights`, then a multinomial draw of `Q` pallets. A
large `alpha` keeps the split close to the weights. A small one puts most pallets on one SKU. A profile of one SKU
gives `Q` pallets of it. SKUs that get no pallet are left out of the composition.

Profiles are fixed for a run: the same across replications and through the warm-up, whatever the state of the
plant.

`profile_mode` says where the profiles come from:

| `profile_mode` | The profiles are |
|---|---|
| `"manual"` | written by you, in `profiles` |
| `"automatic"` | constructed from three SKU classes by `prepare_demand` |

### Automatic profiles

`Profiles.automatic()` is the short form of a composition in automatic mode, with every required value given:

| Argument | Default | Meaning |
|---|---|---|
| `profile_count` | 4 | the number of profiles |
| `code_shares` | A 0.2, B 0.3, C 0.5 | the share of the SKUs in each class |
| `pallet_shares` | A 0.5, B 0.3, C 0.2 | the share of the pallets that each class carries |
| `profiles_per_sku_min`, `profiles_per_sku_max` | 1, 2 | how many profiles each SKU is placed in |
| `profile_seed` | 9960710 | the seed of the construction |

Any other field of `Profiles` may be passed with them, for instance `mono_sku_percentage=30`.

**Nothing is constructed when a plant is built.** `prepare_demand(config)` constructs the profiles once and
returns a `PreparedDemand`: its `config` holds the profiles, with origin `computed`, and its `report` describes
them. Build the plant from that configuration. Replications share the saved profiles.

```python { .run }
from simulatte.intralogistics.plant import ConfigError, DemandConfig, Profiles, prepare_demand, sr01_config


def plant(sku_count, mono):
    """The small reference plant with a demand of automatic profiles."""
    composition = Profiles.automatic(profile_count=3, profile_seed=1, mono_sku_percentage=mono)
    return sr01_config().with_overrides({"demand": DemandConfig(sku_count=sku_count, Q=6, composition=composition)})


prepared = prepare_demand(plant(10, 45))
report = prepared.report
classes = report.construction.classes
print({name: sum(1 for c in classes.values() if c == name) for name in "ABC"}, "SKUs in the classes A, B, C")
print([(sku, sku_class, round(share, 3)) for sku, sku_class, share in report.ranking[:3]], "the three largest shares")
calibration = report.calibration
print(calibration.mode, float(calibration.target), round(float(calibration.expected_mono), 6))
print(prepared.config.origin("demand.composition.profiles"))

# a class without a SKU; a share of one-SKU orders that no concentration gives
for sku_count, mono in ((2, 45), (10, 1)):
    try:
        prepare_demand(plant(sku_count, mono))
    except ConfigError as error:
        print(error.problems[0].constraint[:66])
```

```text
{'A': 2, 'B': 3, 'C': 5} SKUs in the classes A, B, C
[('1', 'A', 0.333), ('2', 'A', 0.167), ('3', 'B', 0.133)] the three largest shares
simplified 0.45 0.45
computed
class A has code share 0.2 and pallet share 0.5 but no SKU: 2 SKUs
the target is not reachable in the search interval: the target is 
```

The construction has four steps:

1. **Classes.** The classes are cut from the master order of the SKUs: the first are class A, then B, then C.
   Each class gets `sku_count × code_share` SKUs, rounded down, and the SKUs left over go one each to the classes
   with the largest dropped fractions, ties in the order A, B, C. Seven SKUs with code shares 0.2, 0.3 and 0.5
   give 1, 2 and 4. A SKU record that names another class than the one it falls in is an error.
2. **Target shares.** A class's pallet share is split over its SKUs by rank. With `n` SKUs and
   `r = class_share_ratio`, the SKU of rank `j` gets a share proportional to `r − (r − 1) × (j − 1) / (n − 1)`:
   the first has `r` times the share of the last. A class with a pallet share of 0 keeps its SKUs out of every
   profile.
3. **Supports.** Each active SKU is given a number of profiles between the two bounds and is placed in that many
   profiles at random. An attempt that leaves a profile empty is discarded; after `max_profile_attempts`
   discarded attempts the construction fails.
4. **Weights.** Each SKU's target share is split over its profiles by a symmetric Dirichlet draw with parameter
   `share_split_concentration`. A profile's probability is the sum of the shares it received, and its weights
   are those shares over that sum. Each SKU's total share stays exactly its target.

The draws of steps 3 and 4 come from a stream derived from `profile_seed` alone. They are never the plant's, so
the profiles do not depend on the seed of a run.

**Refused before any draw**, with a `ConfigError`: a class with a positive pallet share and no SKU after the
rounding; and fewer than `profile_count` places, that is `active SKUs × profiles_per_sku_max < profile_count`.

**A construction belongs to its parameters.** `prepare_demand` and `build_plant` refuse saved profiles that were
constructed under other values of `profile_seed`, `code_shares`, the SKUs, `pallet_shares`, `class_share_ratio`,
`profile_count`, the per-SKU bounds or `max_profile_attempts`, and name the parameter. To construct again, remove
the saved values and prepare again:

```python
for name in ("profiles", "construction", "calibration"):
    config = config.replace(f"demand.composition.{name}", None)
config = prepare_demand(config).config
```

An edit of `share_split_concentration` is not detected, since the record does not hold it; remove and prepare
again after one.

### The share of one-SKU orders

`concentration_mode` says how the concentrations `alpha` are set:

| Mode | You give | The generator |
|---|---|---|
| `"simplified"`, the default | `mono_sku_percentage`, 45 by default: the probability that an order holds one SKU | calibrates every `alpha` to reach it |
| `"advanced"` | every `alpha` | reports the expected share as a result |

The target of simplified mode is a probability for the whole mixture, not a count imposed on a sample.

**Calibration.** `prepare_demand` ranks the profiles by popularity and gives the profile of rank `r`, of `Z`
profiles, the base

```text
b_r = base_alpha_min × (base_alpha_max / base_alpha_min) ^ ((r − 1) / (Z − 1))
```

so the most popular profile is the most concentrated. Every concentration is `alpha = sigma × b`, with one
common scale `sigma` found by bisection on `log sigma` between `scale_alpha_min` and `scale_alpha_max`, until the
expected share is within `mono_tolerance` of the target.

**A target can be unreachable.** The share of one-SKU orders lies in an interval that the profiles fix. With
`Q = 1`, or profiles of one SKU only, it is 1, and only a target of 100 is accepted. A target outside the
interval, or a search that does not converge in `max_iterations_alpha` steps, raises a `ConfigError` before any
order is drawn. The target is never changed for you.

**A calibration belongs to its profiles.** An edit of a saved profile, of `Q`, of the target or of a parameter of
the calibration makes it stale, and `build_plant` refuses it. `prepare_demand` calibrates again.

Manual profiles that give `alpha` without naming a mode are refused: name `"advanced"` to use your values, or
`"simplified"` to have them calibrated.

### The demand report

`prepare_demand(config).report` is a `DemandReport`:

| Field | Holds |
|---|---|
| `expected` | the expected summary of the profiles |
| `ranking` | the SKUs by decreasing expected share, each with its class |
| `construction` | the record of the construction: classes, ranks, target shares, the requested and the effective code shares, the number of profiles of each SKU, the attempts and the seed |
| `calibration` | the record of the calibration: `mode`, `target`, `bases`, `sigma`, `iterations`, `error`, `expected_mono` |
| `deviations`, `warnings` | after an edit of saved profiles: each share's deviation from its target, and a warning for each SKU whose share the edit made zero |
| `notices` | for information only, see below |

A summary gives, for each SKU, its `share` of the pallets, its `presence` (the probability that an order holds
it) and its `mean_when_present`; and `mono_share` and `class_shares` for the whole demand. The expected summary is
computed in closed form, not by simulation. `observed_summary(orders, skus, classes)` computes the same from
orders, and `report.versus(observed)` puts the two side by side.

The expected values are means: over a few orders they say little, and over a few thousand the observed shares
come within a few hundredths of them.

Two notices change nothing: a SKU with no expected demand stays in the master data; and classes are not reordered
by sales, so an A SKU need not outsell a B SKU.

### Pallet shares for the sizer

`demand_shares(config)` returns the exact pallet shares of the saved profiles, for
`DemandSummary.from_config(base, pallet_shares=...)`. The [sizer](sizing.md#inputs) needs them only when SKUs
differ in production time. It returns `None` when no profile is saved.

## Custom composers

A composer replaces the profiles and keeps the built-in arrivals and truck times. It is an object with
`identity`, `version` and one method:

```python
def compose(self, *, skus, Q, sequence, issue, parameters, rng): ...
```

| Argument | Holds |
|---|---|
| `skus` | the SKU ids, in master order |
| `Q` | the order size |
| `sequence`, `issue` | the order's number and issue time |
| `parameters` | the `parameters` of the configuration's record |
| `rng` | the stream `demand.composition`; the composer draws from nothing else |

It returns the composition: `(SKU, quantity)` pairs, or an ordered mapping of SKU to quantity, with distinct SKUs
and quantities that are non-negative integers summing to `Q`. Entries with a quantity of 0 are dropped. Any other
violation is a `DemandError` at the order's issue.

The configuration holds a `CustomComposer(identity, version, parameters)` record in `demand.composition`, so that
the file says which composer made its orders. There is no registry: you pass the composer to
`builtin_demand(composer=...)`, and `build_plant` refuses one whose `identity` or `version` is not the record's.

A composer may declare `pallet_shares`, a mapping of SKU id to its share as decimal text;
`demand_shares(config, composer=composer)` hands them to the sizer.

`FixedComposer` is the composer of the [reference plants](reference-plants.md): it returns the same composition
for every order and draws nothing. `FixedComposer.record(("S1", 4), ("S2", 2))` writes its record.

## The demand trace

Every run records the orders it issues. `plant.demand_trace` is a `DemandTrace(skus, orders)` of the orders issued
so far. Given back as the `demand` of another run, it makes that run issue exactly those orders.

| Member | Does |
|---|---|
| `trace.sha256` | `"sha256:"` and the SHA-256 of the trace's file: the identity of a demand |
| `trace.to_bytes()`, `trace.write(path)` | the canonical file |
| `DemandTrace.read(path)`, `DemandTrace.from_bytes(data)` | read a canonical file; `ValueError` naming the first line that is not canonical |
| `trace.until(horizon)` | the trace of the orders issued before `horizon` |

```python { .run }
from simulatte.intralogistics.plant import DemandTrace, Order

orders = tuple(Order(n, 600 * n, (("S1", 4), ("S2", 2)), 600 * n + 1200, 0, 600 * n + 1800) for n in range(1, 6))
trace = DemandTrace(("S1", "S2"), orders)
lines = trace.to_bytes().decode().splitlines()
print(lines[0])
print(lines[1])
print(trace.sha256)

edited = trace.to_bytes().replace(b'"issue":1200', b'"issue": 1200')  # one space, added by hand
try:
    DemandTrace.from_bytes(edited)
except ValueError as error:
    print(str(error)[:42])

print(len(trace.until(1800.0).orders), "orders before 1800 s")
print(DemandTrace(("S1", "S2"), orders[:2]).sha256 == trace.until(1800.0).sha256)
```

```text
{"schema":"simulatte.demand-trace","skus":["S1","S2"],"version":1}
{"appointment":1800.0,"composition":[["S1",4],["S2",2]],"deadline":2400.0,"deviation":0.0,"issue":600.0,"profile":null,"sequence":1}
sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c
DemandTrace: line 3 is not canonical: '{"a
2 orders before 1800 s
True
```

**The file is canonical**: UTF-8, one JSON object on each line, each line ended by a newline, keys sorted, no
whitespace. The first line is the header shown above. Each following line is one order with the keys
`appointment`, `composition`, `deadline`, `deviation`, `issue`, `profile` and `sequence`. Times are written as
floats in the shortest text that reads back equal, so an integer time and its float give the same bytes.

Nothing else is written: no generator, seed or policy. The bytes are therefore a function of the orders alone,
and the hash is the same on every interpreter and platform. Two runs faced the same demand exactly when their
hashes are equal.

**What a run records.** Only the orders issued before the end of the run: an order whose issue would fall at or
after it is neither issued nor written. A trace keeps no horizon, so a replay to a longer horizon issues only the
recorded orders. `build_plant` refuses a trace whose SKUs are not the configuration's, in master order.

**The file of a run.** When `env.artifacts_dir` is set, the plant writes the trace there as
`demand-trace.jsonl`, the header at the start and each order's line as it is issued. A managed run, started by
`simulatte run` or an experiment, sets the directory and publishes the file among the replication's artifacts
after a successful run. The trace of a failed replication is not published; `plant.demand_trace` still holds its
orders in memory.

The trace records each order's deviation at its issue, before the truck arrives, since a replay needs it. It is
the run's record: a [policy may not read it](view.md#what-a-policy-may-read).
