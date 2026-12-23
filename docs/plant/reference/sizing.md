# Sizing

`size(base)` computes the counts that a configuration leaves out, and an estimate of the production lead `k`, from
the mean demand and the target utilisations of that configuration. This page is the reference for its inputs, its
formulas, its report and its warnings.

You need the [configuration](configuration.md) fields, and [geometry](geometry.md) for the footprint formulas the
sizer uses. [Size a plant](../how-to/size-a-plant.md) sizes a plant step by step and runs it.

!!! warning "The formulas are nominal"
    The sizer uses top speeds and ignores acceleration, congestion, charging and the moves to parking. Its counts
    guarantee neither punctuality nor the absence of queues, and a nominal utilisation below 1 does not mean that
    nothing waits. Simulate a sized plant before you rely on it.

## What it computes

| Count | Path | Computed when absent from `base` |
|---|---|---|
| docks | `docks.N_docks` | yes |
| warehouse modules | `warehouse.N_x`, `warehouse.N_y` | yes, the two together; needs `warehouse.search_radius` |
| lines | `production.N_lines` | yes |
| vehicles | `fleets.N_A`, `fleets.N_B`, `fleets.N_C` | yes |
| production lead | `production.k` | estimated, see [the production lead](#the-production-lead-k) |

A count that `base` already holds is kept, whatever its origin, and only warned about when it is below its
estimate. Every other field the formulas read is required, as for a plant you build by hand.

```python { .run }
from simulatte.intralogistics.plant import size, sr01_config

counts = (
    "production.N_lines",
    "docks.N_docks",
    "warehouse.N_x",
    "warehouse.N_y",
    "fleets.N_A",
    "fleets.N_B",
    "fleets.N_C",
)
base = sr01_config().with_overrides(dict.fromkeys(counts, None))  # the small reference plant without its counts
report = size(base)

print(report.ok, report.k_mode, "k_reference", report.values["k_reference"])
print({path.split(".")[1]: report.config.get(path) for path in counts}, report.config.origin("warehouse.N_x"))
print([(c.N_x, c.N_y, c.capacity) for c in report.candidates])
print({name: round(float(value), 3) for name, value in report.utilizations.items()})
print(len(report.warnings), "warnings")
```

```text
True given k_reference 484
{'N_lines': 1, 'N_docks': 1, 'N_x': 2, 'N_y': 1, 'N_A': 1, 'N_B': 1, 'N_C': 1} computed
[(2, 1, 24), (3, 1, 36)]
{'lines': 0.188, 'A': 0.31, 'B': 0.446, 'C': 0.511, 'docks': 0.492, 'staging': 1.246, 'staging_from_retrieval': 0.469, 'aisles': 0.55}
0 warnings
```

**Sizing again.** `report.config` sized again after a change of the demand or of a target keeps its earlier
counts and `k`, since they are now present. To resize, start from the unsized configuration, or set the counts
back to absent with `config.with_overrides(dict.fromkeys(paths, None))`, `production.k` among the paths.

## Inputs

**The demand** is read from the `demand` and `production` parts of `base`, and the formulas below name it so:

| Name | Meaning |
|---|---|
| `Q` | pallets per order |
| `T` | the mean of `order_interarrival_time`, s |
| `L_min` | the lower bound of `order_lead_time`, s |
| `deviation_min` | the lower bound of `arrival_deviation`, s |
| `t_prod` | the mean production time of a pallet, s |

`t_prod` is the sum over the SKUs of their share of the pallets times their production time. When every SKU has
the same production time no share is needed. Otherwise give the shares:
`size(base, pallet_shares=demand_shares(config))` takes them from the
[saved profiles](profiles.md#pallet-shares-for-the-sizer). Equal shares are never assumed.

**The targets** are `production.line_utilization`, `docks.dock_utilization`, `warehouse.target_occupancy`, and
`fleets.fleet_utilization` and `fleets.fleet_availability` for each fleet, all 1 by default except
`target_occupancy`, 0.8. A lower target makes the sizer add capacity.

`size` raises `ConfigError` for a validation error in a field this section reads, and for pallet shares that are
missing or unusable. Every other error is in the [report](#the-report), a given `k` above `L_min` among them.

## Arithmetic

All arithmetic is exact. Every decimal input is the exact rational of its text (`0.8` is 4/5), sums, products and
quotients are fractions, and no float decides a ceiling, a floor or a square root. For the small reference plant
the sizer gives `k_reference` = 484 s exactly, where the same formula in binary floats gives 484.00000000000006,
whose ceiling is 485.

## Formulas

The order of computation is: demand, docks, warehouse, nominal times, lines and fleets, then `k`. In the
formulas a fleet's parameter carries its letter (`v_loaded_C`), `p` is `staging_areas_by_dock`, `R` is
`rack_span_positions`, and 13.6 m and 2.4 m are the length and width of a staging area and of a truck bed. The
footprint values `l_x`, `l_y`, `X_warehouse` and `Y_warehouse` are those of [geometry](geometry.md#the-warehouse).

### Demand

```text
lambda_p = Q / T                                     pallets per second
```

### Docks

```text
d_transverse   = 2.4 / 2 + g_s                       if p = 2
               = 2.4 / 2                             if p = 1
d_C_outbound   = 13.6 / 2 + d_3 + d_transverse + 13.6 / 2
d_C_return     = d_C_outbound
t_cycle_C      = t_pickup_base_C + d_C_outbound / v_loaded_C + t_dropoff_base_C + d_C_return / v_unloaded_C
t_dock_nominal = Q × t_cycle_C
N_docks        = ceil(t_dock_nominal / (T × dock_utilization))
Y_docks        = N_docks × (p × 2.4 + (p − 1) × g_s) + (N_docks − 1) × g_d
```

The estimate assumes one C vehicle at the dock and the distances of a full truck, even when `Q` is below 33.

### Warehouse

```text
warehouse_coverage   = lambda_p × k
required_capacity    = ceil(warehouse_coverage / target_occupancy)
unit_module_capacity = 2 × R × n_levels
module_count         = ceil(required_capacity / unit_module_capacity)
estimate_N_x         = sqrt(module_count × (l_y / l_x) / aspect_ratio)
estimate_N_y         = sqrt(module_count × aspect_ratio / (l_y / l_x))
capacity             = N_x × N_y × unit_module_capacity
Y_layout             = max(Y_warehouse, Y_docks)
```

The sizer examines every pair of integers from `search_radius` below the floor of each estimate, and at least 1,
to `search_radius` above its ceiling. With a radius of 0 that is the floor and the ceiling of each, up to four
pairs. A pair is admissible when its capacity is at least `required_capacity` and it has more modules along the
spans than there are internal cross aisles. Of the admissible pairs the sizer takes the one with the fewest
modules, and the smaller `N_x` on a tie.

`aspect_ratio` only guides the estimate: the chosen pair need not have that ratio. If no pair is admissible the
sizer reports the intervals it examined and fails; it never widens the search. Give a radius of 1 or 2 when it
finds none, or to let it consider a pair further from the aspect ratio that has fewer modules.

With `k = 0` the required capacity is zero, so a warehouse computed with `k = 0` is an error: give `N_x` and
`N_y`.

### Nominal times, lines and fleets

```text
level_height(j)  = j × (pallet_height + top_clearance + beam_height)        j = 0 … n_levels − 1
h                = (pallet_height + top_clearance + beam_height) × (n_levels − 1) / 2

d_A              = d_1 + Y_warehouse / 3 + X_warehouse / 2
t_line_occupancy = t_prod + d_A / v_unloaded_A + t_pickup_base_A
N_lines          = max(1, ceil(lambda_p × t_line_occupancy / line_utilization))
t_mission_A      = d_A / v_loaded_A + d_A / v_unloaded_A + t_pickup_base_A
                   + h / v_lift_loaded_A + h / v_descent_unloaded_A + t_dropoff_base_A

d_B              = 13.6 / 2 + d_2 + Y_layout / 3 + X_warehouse / 2
t_mission_B      = d_B / v_unloaded_B + d_B / v_loaded_B + t_pickup_base_B
                   + h / v_lift_unloaded_B + h / v_descent_loaded_B + t_dropoff_base_B

t_mission_C      = t_cycle_C + (Y_layout / 3) / v_unloaded_C

N_f              = ceil(lambda_p × t_mission_f / (fleet_utilization[f] × fleet_availability[f]))     f = A, B, C
```

`h` is the mean height of a slot. The thirds of `Y_warehouse` and `Y_layout` approximate the mean travel across
the flow. Fleets A and B are sized separately even under shared management, which then has `N_A + N_B` vehicles.

### The production lead `k`

With `M = min(N_lines, N_A)`, `c_Q = ceil(Q / 3)` columns, and `r_j = min(3, Q − 3 × (j − 1))` pallets in column
`j`:

```text
T_production_A  = ceil(Q / M) × (t_prod + t_mission_A)
T_B             = sum over j = 1 … c_Q of ceil(r_j / N_B) × t_mission_B
T_B_preliminary = ceil(Q / N_B) × t_mission_B                    reported for comparison only
k_reference     = T_production_A + T_B
k_estimated     = ceil(safety_factor_k × k_reference)            whole seconds
margin_k        = k − k_reference
```

`k_reference` is the nominal time to produce, store and stage one order of `Q` pallets with a staging area
available: production and storage in groups of `M` pallets, then retrieval column by column. It leaves out truck
loading, congestion, charging and every other order.

`report.k_mode` says how `k` was set:

| `k_mode` | When | `k` is |
|---|---|---|
| `given` | `base` holds `k` | the given value, without the safety factor; `k` below `k_reference` is a warning |
| `estimated_once` | `k` absent, `N_x` and `N_y` given | `k_estimated` on the given warehouse |
| `iterated` | `k` and the warehouse both absent | a fixed point, see below |

When both are absent the warehouse depends on `k` and `k` on the warehouse. The sizer starts from `k_initial`,
sizes the warehouse, computes `k_estimated`, and repeats with that value until it returns the value it started a
step with. It fails, with the steps it made in `report.iterations`, when a value repeats without being a fixed
point or after `max_iterations_k` steps. Nothing falls back to another value: give `k` by hand.

After `k` is set, a `k` above the lower bound of the lead time is an error. `k` governs only the release of
production; when an order gets a staging area is a decision of the
[area assignment slot](slots.md#the-slots).

## The report

`size` returns a `SizingReport`:

| Field | Holds |
|---|---|
| `ok` | whether the sizing succeeded |
| `config` | the completed configuration, with origin `computed` on what the sizer filled and its defaults filled; `None` after an error |
| `inputs` | every input: the fields read from `base` by their configuration path, and the five of the demand as `demand.Q`, `demand.T`, `demand.L_min`, `demand.deviation_min` and `demand.t_prod` |
| `values` | every intermediate value, by the names of the formulas above (`t_cycle_C`, `module_count`, `d_A`, `t_mission_B`, `k_reference`, ...), with the exceptions listed under the table |
| `candidates` | the warehouse pairs examined, each with `N_x`, `N_y`, `capacity` and `admissible` |
| `iterations` | the steps of an iterated `k`, each with `k_current`, `counts`, `X_warehouse`, `Y_warehouse` and `new_k` |
| `k_mode` | `given`, `estimated_once` or `iterated` |
| `utilizations` | the nominal utilisations on the final counts |
| `warnings`, `errors` | `Problem`s, as [validation](configuration.md#validation) returns them: read `path`, `value` and `constraint` |

Some keys of `values` are not the names of the formulas:

| Key | Holds |
|---|---|
| `N_docks_auto`, `N_lines_auto`, `N_A_auto`, `N_B_auto`, `N_C_auto` | the estimates of the counts, before a count that `base` holds replaces them |
| `estimate_N_x_squared`, `estimate_N_x_floor`, `estimate_N_x_ceil`, and the same for `N_y` | the square of each warehouse estimate, and the floor and ceiling of its root; the root itself is not stored |
| `level_height_0`, `level_height_1`, ... | the height of each level |

`report.to_dict()` gives the report as data that JSON can hold, with exact values as text.

**Errors.** A missing `search_radius` when the warehouse is computed; a warehouse computed with `k = 0`; no
admissible warehouse pair; a `k` above the lead time's lower bound; an iteration that fails; and every error of
validation that does not raise [`ConfigError`](#inputs).

## Nominal utilisations

`report.utilizations` holds, in this order:

| Key | Formula | Assumes |
|---|---|---|
| `lines` | `lambda_p × t_line_occupancy / N_lines` | |
| `A`, `B`, `C` | `lambda_p × t_mission_f / N_f` | |
| `docks` | `t_dock_nominal / (T × N_docks)` | |
| `staging` | `(k + Q × t_cycle_C) / (T × p × N_docks)` | an area is held from its order's release, `k` before the appointment, to the end of loading, as under `AssignAtRelease` |
| `staging_from_retrieval` | `(min(k, T_B) + Q × t_cycle_C) / (T × p × N_docks)` | an area is held from the nominal start of retrieval to the end of loading |
| `aisles` | `lambda_p × (t_mission_A + t_aisle_B) / n_aisles` | one active mission per rack aisle, as the reference mission policies keep |

`t_aisle_B` is `t_mission_B` without its loaded travel and its drop-off, and `n_aisles` is the number of rack
aisles: `N_y` in a longitudinal warehouse, `N_x` in a transverse one.

`staging_from_retrieval` is a lower bound of the time an order holds an area under a policy that stages it by its
appointment. The reference policy `AssignAtRetrievalStart` starts earlier than this value counts, since its own
estimate of the retrieval takes each term at its largest and adds a margin; see
[reference policies](policies.md#assignatretrievalstart).

## Warnings

A warning is a `Problem` of severity `warning` in `report.warnings`. It never changes the configuration and the
sizing still succeeds.

| Warning | When |
|---|---|
| a count below its estimate | a count that `base` holds is below the sizer's nominal estimate; the count is kept |
| `k` below `k_reference` | a given `k` is below the nominal time of one order |
| a high utilisation | a nominal utilisation is 0.85 or more; one warning for each, with path `utilizations.<key>` |
| validation's warnings | every warning of the [validation](configuration.md#validation), carried into the report |

The threshold is `sizing.UTILIZATION_WARNING_THRESHOLD`. Treat a utilisation warning as a reason to simulate the
plant, or to lower the target utilisations so that the sizer adds capacity. It is not a boundary between plants
that queue and plants that do not.

`staging` is reported and never warned about, because it does not tell a plant that keeps up from one that does
not: under `AssignAtRelease` an order that finds no free area waits for one and then holds it for less time. The
small reference plant has a `staging` of 1.246 and completes its orders on time.

`aisles` is the value to watch when the sizer computes the warehouse from a small `k`: a rack of few aisles
carries every storage and retrieval through them, and a plant with `aisles` above 1 falls behind however many
vehicles it has. A larger `k`, or an `aspect_ratio` that gives more aisles, lowers it.
