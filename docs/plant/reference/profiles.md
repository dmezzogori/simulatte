# Demand profiles

The built-in demand generator draws the composition of each order, its pallets by SKU, from profiles. This page
is the reference for a profile and its fields, for the construction of automatic profiles from three classes of
SKUs, for the calibration of the share of one-SKU orders, and for the report that describes the result.

You need it when your demand has many SKUs, some ordered far more often than others. Read
[Demand](demand.md#the-built-in-generator) first, for the generator that uses the profiles, and keep the
[fields of `Profiles`](configuration.md#composition-by-profiles) at hand.

## A profile

With `demand.composition` a `Profiles`, an order's composition is drawn from **profiles**. A profile has:

| Field of `ProfileSpec` | Meaning |
|---|---|
| `id` | its name |
| `skus` | its SKUs, in master order; the order in which an order's batches are produced |
| `weights` | a positive weight for each SKU; the weights are divided by their sum, so only their proportions count |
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

## Automatic profiles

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
constructed under other values of `profile_seed`, `code_shares`, the SKUs, `pallet_shares`, `class_share_ratio`
or `profile_count`, and name the parameter. They also refuse per-SKU bounds that a SKU's recorded number of
profiles falls outside, and a `max_profile_attempts` below the attempts the construction took. To construct again, remove
the saved values and prepare again:

```python
for name in ("profiles", "construction", "calibration"):
    config = config.replace(f"demand.composition.{name}", None)
config = prepare_demand(config).config
```

Three edits are not detected: of `share_split_concentration`, which the record does not hold, and of the
per-SKU bounds or `max_profile_attempts` to values that the recorded construction still satisfies. Remove and
prepare again after one.

## The share of one-SKU orders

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

## The demand report

`prepare_demand(config).report` is a `DemandReport`:

| Field | Holds |
|---|---|
| `expected` | the expected summary of the profiles |
| `ranking` | the SKUs by decreasing expected share, each with its class |
| `construction` | the record of the construction: classes, ranks, target shares, the requested and the effective code shares, the number of profiles of each SKU, the attempts and the seed |
| `calibration` | the record of the calibration: `mode`, `target`, `bases`, `sigma`, `iterations`, `error`, `expected_mono` |
| `deviations`, `warnings` | for constructed profiles: each share's deviation from its target, which is about 0 until a saved profile is edited, and a warning for each SKU whose share an edit made zero |
| `notices` | for information only, see below |

A summary gives, for each SKU, its `share` of the pallets, its `presence` (the probability that an order holds
it) and its `mean_when_present`; and `mono_share` and `class_shares` for the whole demand. The expected summary is
computed in closed form, not by simulation. `observed_summary(orders, skus, classes)` computes the same from
orders, and `report.versus(observed)` puts the two side by side.

The expected values are means: over a few orders they say little, and over a few thousand the observed shares
come within a few hundredths of them.

Two notices change nothing: a SKU with no expected demand stays in the master data; and classes are not reordered
by sales, so an A SKU need not outsell a B SKU.

## Pallet shares for the sizer

`demand_shares(config)` returns the exact pallet shares of the saved profiles, for
`DemandSummary.from_config(base, pallet_shares=...)`. The [sizer](sizing.md#inputs) needs them only when SKUs
differ in production time. It returns `None` when no profile is saved.
