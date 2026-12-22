# Demand

The demand of a plant is its sequence of truck orders. It comes from the built-in generator, from a generator of
your own or from a recorded demand trace. This page is the reference for all three: what an order is and how it
is checked, how the built-in generator draws, what a composer of your own must do, and the format and hash of a
demand trace.

You need the demand fields of the [configuration](configuration.md#demand). The profiles that the built-in
generator draws compositions from have a page of their own, [Demand profiles](profiles.md).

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

The issue time is checked as soon as the generator gives the order, the rest at the issue.

A violation stops the run with a `DemandError` that names the generator, the order, what the generator gave and the
constraint. Nothing is corrected, resampled, split or merged. A `DemandError` is not a
[`RunFailure`](failures.md#what-is-not-a-failure).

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
plant asks for the first order at the start and for the next when the previous one is issued. An order whose issue
is at or after the end of the run also ends the demand: it is not checked, and the generator is not asked again. A
generator may declare `quantity`, the size every order must have, and a factory may define `check(config)`, called
before the plant is built, which raises `ConfigError`.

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

With `composition` a `Profiles`, the built-in generator draws each order's composition from **profiles**: it draws
a profile by its probability, then splits the order's `Q` pallets over the SKUs of that profile.
[Demand profiles](profiles.md) is the reference for a profile's fields, the construction of automatic profiles,
the calibration of the share of one-SKU orders and the demand report.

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
so far. Given back as the `demand` of another run, it makes that run issue exactly those orders. They pass the same
checks, except that a trace declares no order size, and a `DemandError` names the trace by its hash.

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

**The file of a run.** When `env.artifacts_dir` is set, the plant creates the directory if needed and writes the
trace there as `demand-trace.jsonl`, the header at the start and each order's line as it is issued, so a run that an
error stops leaves the orders it issued. A managed run, started by `simulatte run` or an experiment, sets the
directory and publishes the file among the replication's artifacts after a successful run. The trace of a failed
replication is not published; `plant.demand_trace` still holds its orders in memory.

The trace records each order's deviation at its issue, before the truck arrives, since a replay needs it. It is
the run's record: a [policy may not read it](view.md#what-a-policy-may-read).
