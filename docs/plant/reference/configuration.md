# Configuration

A `PlantConfig` describes one plant completely: its demand, production lines, docks, warehouse, network, fleets,
batteries and run. This page is the reference for every field, with its unit, range and default, for the origin
that each value carries, for validation and for the JSON file form.

Read the [plant warehouse overview](../index.md) first if you have not run a plant yet. The
[reference plants](reference-plants.md) are complete configurations to start from,
[Size a plant](../how-to/size-a-plant.md) computes the counts of one from its demand, and
[Building and running a plant](building-a-plant.md) says what `build_plant` does with a configuration.

## The tree

`PlantConfig` is a frozen tree of dataclasses, all imported from `simulatte.intralogistics.plant`:

| Field | Class | Holds |
|---|---|---|
| `demand` | `DemandConfig` | SKUs, order size, composition, the laws of the order times |
| `production` | `ProductionConfig` | lines, production time, the production lead `k` |
| `docks` | `DockConfig` | docks and their staging areas |
| `warehouse` | `WarehouseConfig` | the rack block and the pallet format |
| `network` | `NetworkConfig` | interface distances, capacities, congestion, parking |
| `fleets` | `FleetsConfig` | a `VehicleConfig` for each of `A`, `B` and `C`, counts, management |
| `energy` | `EnergyConfig` | the battery |
| `run` | `RunConfig` | warm-up, observation, seed |
| `origins` | mapping | the origin of each value that was not given |

A field that is `None` was not given. Every method that changes a configuration returns a new one.

**Units.** Times are seconds, distances metres, speeds m/s, accelerations m/s², energies kWh, consumption kWh/m,
charging kWh/s. Quantities and capacities are integers counted in pallets or places.

**Numbers.** A count is an `int`; a boolean or a decimal is never rounded into one. Every other number is stored
as a `Decimal`, and a float is read through its shortest text, so `0.1` stays `0.1`. The configuration, the
[sizer](sizing.md) and the [geometry](geometry.md) therefore never meet binary rounding.

## Reading and changing values

| Call | Does |
|---|---|
| `config.get(path)` | the value at a dotted path, such as `"fleets.A.v_loaded"` or `"network.parking_capacity.B"`; `KeyError` for a path that names nothing |
| `config.origin(path)` | `"given"`, `"default"` or `"computed"` |
| `config.replace(path, value)` | a copy with `value` at `path`, as given |
| `config.with_overrides({path: value, ...})` | a copy with several paths set as given; a key may write `__` for `.` (`energy__E_max`), the form of a model parameter name |
| `config.with_defaults()` | a copy in which every absent field that has a default holds it |

```python { .run }
from simulatte.intralogistics.plant import sr01_config, validate

config = sr01_config()
print(config.get("fleets.A.v_loaded"), config.origin("warehouse.N_x"))

# A change returns a new configuration; `__` may stand for `.` in a key.
larger = config.with_overrides({"fleets.N_B": 2, "network__parking_capacity__B": 2})
print(larger.get("fleets.N_B"), config.get("fleets.N_B"))

# A default is recorded as a default.
bare = config.replace("docks.g_s", None)
print(bare.get("docks.g_s"), "->", bare.with_defaults().get("docks.g_s"), bare.with_defaults().origin("docks.g_s"))

# Validation lists every problem, not the first.
broken = config.with_overrides({"fleets.A.v_loaded": 0, "demand.Q": 40})
for problem in validate(broken):
    print(problem.severity, problem.path, "|", problem.constraint)
```

```text
1 given
2 1
None -> 0.8 default
error demand.Q | demand.Q must be at least 1 and at most 33
error fleets.A.v_loaded | fleets.A.v_loaded must be greater than 0
```

## Origins

Each value has an origin, kept in `config.origins`:

| Origin | The value was |
|---|---|
| `given` | set by you; also the answer for a field that was never set |
| `default` | filled by `with_defaults()` |
| `computed` | filled by the [sizer](sizing.md) or by [`prepare_demand`](profiles.md#automatic-profiles) |

An entry of `config.origins` holds for the value at its path and for every part of it: after `prepare_demand`, the
entry `computed` of `demand.composition.profiles` holds for `demand.composition.profiles.0.alpha` too. A part with an
entry of its own has that origin. When you set a part with `replace`, it is `given`, and the other parts keep the
origin they had: each gets an entry of its own in place of the one of the whole.

`origin(path)` answers `given` for an absent field too, so read `config.get(path)` with it: a `given` origin with
a value of `None` means the field is absent.

**Dependent defaults.** Five defaults depend on another value:

| Default | Follows |
|---|---|
| `demand.skus` | `demand.sku_count` |
| `demand.sku_count` | `demand.skus` |
| `network.parking_capacity.<f>` | the fleet's count `fleets.N_<f>` |
| `warehouse.aspect_ratio` | `warehouse.warehouse_layout` |
| `demand.composition.mono_sku_percentage` | `demand.composition.concentration_mode` |

While its origin is `default`, such a value is recomputed whenever the value it follows changes, and whenever
`with_defaults()` is called. The validator, the sizer and the builder all call it.

!!! warning "Editing a dependent default in a file"
    If you edit one of these five values in a file written after `with_defaults()`, remove its entry from
    `origins` as well. Otherwise the value is still a default, and your edit is replaced.

## Demand

Fields of `DemandConfig`, at `demand.<name>`. [Demand](demand.md) explains how they are used.

| Field | Type, unit | Range | Default |
|---|---|---|---|
| `skus` | ordered list of `SkuRecord(id, sku_class=None, pallet_production_time=None)` | unique, non-empty ids | ids `"1"` to `"<sku_count>"` |
| `sku_count` | int | > 0 | 100 |
| `Q` | int, pallets per order | 1 to 33 | 33 |
| `composition` | `Profiles` or `CustomComposer` | | required by the built-in generator; not read with a generator of your own or a demand trace |
| `order_interarrival_time` | `Dist`, s | positive | exponential, mean 3600 |
| `order_lead_time` | `Dist`, s | lower bound at least `k` | uniform, 172800 to 345600 |
| `arrival_deviation` | `Dist`, s | may be negative; lead time plus deviation never below 0 | constant 0 |
| `loading_time_allowance` | real, s | ≥ 0 | 7200 |

A SKU's `pallet_production_time` overrides `production.pallet_production_time` for that SKU. Its `sku_class` is
`"A"`, `"B"` or `"C"`.

### Distributions

A `Dist` has a form and its parameters. Its mean is computed, never given.

| Constructor | Mean | Requires |
|---|---|---|
| `Dist.constant(value)` | `value` | |
| `Dist.exponential(mean)` | `mean` | `mean > 0` |
| `Dist.uniform(min, max)` | `(min + max) / 2` | `min < max` |
| `Dist.triangular(min, mode, max)` | `(min + mode + max) / 3` | `min < max`, `min ≤ mode ≤ max` |
| `Dist.gamma(shape, scale)` | `shape × scale` | both > 0 |

A single value is written `constant`: a uniform or a triangular with equal bounds is refused. The forms allowed
depend on the field:

| Field | Allowed forms | Further check |
|---|---|---|
| `order_interarrival_time` | constant, exponential, uniform, gamma | a constant's value and a uniform's `min` are > 0 |
| `order_lead_time` | constant, uniform, triangular | its lower bound is at least `k` |
| `arrival_deviation` | constant, uniform, triangular | the lower bounds of lead time and deviation sum to 0 or more |

The lower bound of a distribution is the value of a constant and the `min` of a uniform or a triangular.

### Composition by profiles

Fields of `Profiles`, at `demand.composition.<name>`.

| Field | Type | Range | Default |
|---|---|---|---|
| `profile_count` | int | > 0 | required |
| `profile_mode` | `"manual"` or `"automatic"` | | required |
| `profiles` | list of `ProfileSpec(id, skus, weights, probability, alpha=None)` | unique ids; distinct known SKUs; weights > 0; probabilities in [0, 1] summing to 1 | required in manual mode; saved by `prepare_demand` in automatic mode |
| `code_shares` | mapping of `A`, `B`, `C` to a real | each in [0, 1], sum 1 | required in automatic mode |
| `pallet_shares` | mapping of `A`, `B`, `C` to a real | each in [0, 1], sum 1 | required in automatic mode |
| `profiles_per_sku_min`, `profiles_per_sku_max` | int | 1 ≤ min ≤ max ≤ `profile_count` | required in automatic mode |
| `class_share_ratio` | real | ≥ 1 | 2 |
| `profile_seed` | int | | required in automatic mode |
| `concentration_mode` | `"simplified"` or `"advanced"` | | `"simplified"`; must be named when manual profiles give `alpha` |
| `mono_sku_percentage` | real, % | 0 to 100 | 45 in simplified mode |
| `max_profile_attempts` | int | > 0 | 500 |
| `share_split_concentration` | real | > 0 | 2 |
| `base_alpha_min`, `base_alpha_max` | real | > 0, min ≤ max | 0.3, 15 |
| `scale_alpha_min`, `scale_alpha_max` | real | > 0, min < max | 0.000001, 1000000 |
| `max_iterations_alpha` | int | > 0 | 100 |
| `mono_tolerance` | real, a probability | > 0 | 0.00000001 |
| `construction`, `calibration` | records | | written by `prepare_demand`, origin `computed` |

Shares and probabilities that must sum to 1 are accepted within 10⁻¹². `Profiles.automatic()` is a short form
with the required values of automatic mode filled in; see [automatic profiles](profiles.md#automatic-profiles).

### Custom composer

`CustomComposer(identity, version, parameters)` records which composer of your own made the orders. `identity`
and `version` are non-empty text and `parameters` is a record that JSON can hold. See
[custom composers](demand.md#custom-composers).

## Production

Fields of `ProductionConfig`, at `production.<name>`.

| Field | Type, unit | Range | Default |
|---|---|---|---|
| `pallet_production_time` | real, s | > 0 | 5 |
| `N_lines` | int | > 0 | none: given, or computed by the sizer |
| `line_utilization` | real, a sizing target | (0, 1] | 1 |
| `k` | real, s | ≥ 0, at most the lead time's lower bound | none: given, or estimated by the sizer |
| `safety_factor_k` | real | ≥ 1 | 1 |
| `k_initial` | real, s | ≥ 0 | 86400 |
| `max_iterations_k` | int | > 0 | 100 |

`k` is the production lead: an order's production is released `k` seconds before its appointment. An omitted `k`
and `k = 0` are different cases. The last three fields are read only by the sizer.

## Docks and staging areas

Fields of `DockConfig`, at `docks.<name>`.

| Field | Type, unit | Range | Default |
|---|---|---|---|
| `N_docks` | int | > 0 | none: given, or computed by the sizer |
| `staging_areas_by_dock` | int | 1 or 2 | 2 |
| `g_s` | real, m: the gap between the two areas of a dock | ≥ 0 | 0.8 |
| `g_d` | real, m: the gap between the groups of two docks | ≥ 0 | 0.8 |
| `dock_utilization` | real, a sizing target | (0, 1] | 1 |

Four sizes are constants of the model and not fields:

| Constant | Value |
|---|---|
| staging area, length by width | 13.6 m by 2.4 m |
| truck bed, length by width | 13.6 m by 2.4 m |
| truck capacity | 33 pallets |
| staging grid | 3 rows by 11 columns |

## Warehouse and pallet

Fields of `WarehouseConfig`, at `warehouse.<name>`. [Geometry](geometry.md) gives the formulas that use them.

| Field | Type, unit | Range | Default |
|---|---|---|---|
| `warehouse_layout` | `"longitudinal"` or `"transverse"` | | required |
| `rack_span_positions` | int, pallets side by side in a span | 1, 2 or 3 | 3 |
| `n_levels` | int, the ground level included | > 0 | 4 |
| `pallet_side_1`, `pallet_side_2`, `pallet_height` | real, m | > 0 | 0.8, 1.2, 1.5 |
| `pallet_front` | real, m: the side that faces the rack aisle | one of the two sides | 0.8 |
| `upright_thickness` | real, m | > 0 | 0.1 |
| `beam_height` | real, m | > 0 | 0.1 |
| `inter_pallet_clearance`, `side_clearance`, `top_clearance`, `rear_clearance` | real, m | ≥ 0 | 0.1 each |
| `aisle_clear_width` | real, m | > 0 | 3 |
| `n_cross_aisles` | int, internal cross aisles | ≥ 0, fewer than the modules along the spans | 0 |
| `l_cross_aisles` | real, m: the width of a cross aisle | > 0 | 6 |
| `N_x`, `N_y` | int, modules along x and y | > 0 | none: given, or computed together by the sizer |
| `aspect_ratio` | real: the nominal height of the warehouse over its length | > 0 | 1.5 longitudinal, 1 transverse |
| `target_occupancy` | real, a sizing target | (0, 1] | 0.8 |
| `search_radius` | int, modules | ≥ 0 | none: required when the sizer computes `N_x` and `N_y` |

One pallet format holds for the whole plant. It must fit the staging grid and the truck bed, whatever `Q` is:
eleven times its longer horizontal side within 13.6 m, and three times its shorter one within 2.4 m. A format that
does not fit is refused; it is not rotated.

## Network

Fields of `NetworkConfig`, at `network.<name>`. [Geometry](geometry.md#capacities) says which nodes take which
capacity.

| Field | Type, unit | Range | Default |
|---|---|---|---|
| `d_1` | real, m: lines to warehouse | > 2 | 5 |
| `d_2` | real, m: warehouse to staging areas | > 2 | 5 |
| `d_3` | real, m: staging areas to docks | > 2 | 5 |
| `interface_movements` | `"orthogonal"` | | `"orthogonal"` |
| `node_capacity` | int, vehicles on a node | > 0 | 1 |
| `cross_aisle_capacity` | int | > 0 | 2 |
| `congestion` | bool | | `True`; `False` selects [free flow](fixed-rules.md#free-flow) |
| `passing_speed` | real, m/s: the speed of a vehicle on an arc where it passes an oncoming one | > 0 | none: absent turns the rule off |
| `parking_capacity` | mapping of `A`, `B`, `C` to an int | > 0, at least the vehicles that start there | `N_A`, `N_B`, `N_C` |

A charging station has as many places as its fleet has vehicles; that is not a field. `interface_movements` has one
value and changes nothing in a run.

`passing_speed` has no default and nothing fills it. It acts only under `congestion`, on the two-lane arcs of the
backbones and of the cross and end aisles, by the rule of
[Traffic control](../../intralogistics/reference/traffic.md#passing-speed). [Validation](#validation) warns when it
is set while every vehicle is a point, where it has no effect.

An experiment's parameter cannot be absent. To switch the rule off in a sweep, give the vehicles' highest speed,
`v_loaded` or `v_unloaded`, or more: no vehicle is slowed to a speed it does not exceed, so the results are those
of an absent `passing_speed`. [Run a plant experiment](../how-to/run-an-experiment.md#sweep-the-passing-speed)
shows such a sweep.

## Fleets

Fields of `FleetsConfig`, at `fleets.<name>`.

| Field | Type | Range | Default |
|---|---|---|---|
| `A`, `B`, `C` | `VehicleConfig` | | required |
| `N_A`, `N_B`, `N_C` | int | > 0 | none: given, or computed by the sizer |
| `fleet_utilization` | mapping of `A`, `B`, `C` to a real, a sizing target | (0, 1] | 1 each |
| `fleet_availability` | mapping of `A`, `B`, `C` to a real, a sizing target | (0, 1] | 1 each |
| `management_AB` | `"separate"` or `"shared"` | | required |
| `management_C` | `"shared"` or `"dedicated"` | | required |

`fleet_availability` is nominal: it lowers the sizer's count and adds no stops to a run.
[Fleet management](fixed-rules.md#fleets) says what the two management fields do. Under shared management fleets
A and B must have the same vehicle parameters.

Fields of `VehicleConfig`, at `fleets.A.<name>`, `fleets.B.<name>` and `fleets.C.<name>`:

| Field | Type, unit | Range | Default | Fleets |
|---|---|---|---|---|
| `v_loaded`, `v_unloaded` | real, m/s | > 0 | required | A, B, C |
| `acceleration`, `deceleration` | real, m/s² | > 0 | required | A, B, C |
| `t_pickup_base`, `t_dropoff_base` | real, s | ≥ 0 | required | A, B, C |
| `v_lift_loaded`, `v_lift_unloaded`, `v_descent_loaded`, `v_descent_unloaded` | real, m/s | > 0 | required | A, B |
| `vehicle_length`, `min_gap` | real, m | ≥ 0 | 0 each | A, B, C |
| `vehicle_width` | real, m | > 0 | none: absent leaves half the length | A, B, C |

`vehicle_width` changes only how a vehicle is drawn. Under shared management A and B must give the same width; one
given and one absent is a disagreement.

With the default length and gap of 0 a vehicle is a point: it releases a node the instant it leaves it, and two
points pass free. When a point meets a vehicle with a body, the one granted the arc second is slowed over half
the body's length plus gap; see [fixed rules](fixed-rules.md#traffic).
[Known limits](known-limits.md#vehicles-with-a-length) says what a vehicle with a length can meet, and
[validation](#validation) warns about one too long for a service point.

## Energy

Fields of `EnergyConfig`, at `energy.<name>`.

| Field | Type, unit | Range | Default |
|---|---|---|---|
| `battery` | `"active"` or `"inactive"` | | `"inactive"` |
| `E_max` | real, kWh | > 0 | required when active |
| `consumption_by_meter` | real, kWh/m | ≥ 0 | required when active |
| `charging_rate` | real, kWh/s | > 0 | required when active |
| `initial_charge` | real, a fraction of `E_max` | [0, 1] | 1 |

With an inactive battery nothing drains, no vehicle charges and no charging policy is required. The threshold at
which a vehicle charges belongs to the [charging policy](policies.md), not to the configuration.

## Run

Fields of `RunConfig`, at `run.<name>`.

| Field | Type, unit | Range | Default |
|---|---|---|---|
| `warm_up` | real, s | ≥ 0 | 604800 (7 days) |
| `observation_duration` | real, s | > 0 | 2592000 (30 days) |
| `replication_count` | int | > 0 | 10 |
| `seed` | int | 0 to 2⁶³ − 1 | required |

`replication_count` changes nothing: a configuration is one run, and an experiment states its own number of
[replications](../../observe/experiment-reference.md#the-experiment-file).

A run lasts from 0 to `warm_up + observation_duration`. `plant_environment(config)` makes an environment with the
seed `run.seed` and the KPI warm-up `run.warm_up`. The plant itself draws from the environment's seed and never
reads `run.seed`, so in an experiment the seed of each replication is the one that counts.

## Validation

`validate(config)` returns a tuple of `Problem`s: every problem it finds, not the first. It never rounds or
corrects a value.

| Field of `Problem` | Holds |
|---|---|
| `path` | the dotted path of the parameter |
| `value` | the value, as text |
| `constraint` | the violated constraint, in words |
| `severity` | `"error"`, `"warning"` or `"notice"` |
| `rule` | the name of the violated rule, from the [table of problem rules](#problem-rules); two problems with the same `rule` break the same rule |

Read `path` and `constraint` to see what is wrong, as the [example above](#reading-and-changing-values) prints
them. `rule` is for a program that groups or filters problems. `str(problem)` prints the problem on one line, its
`rule` at the end in brackets.

`build_plant` and `plant_geometry` raise `ConfigError` when a problem is an error; `error.problems` holds them.
`size` raises it for an error in [its inputs](sizing.md#inputs) and lists the others in its report. Besides the ranges
of the tables above, validation checks:

- every required field is present. Parameters of a mode you did not select are neither required nor checked;
- the pallet format against the staging grid and the truck bed;
- the lead time and the deviation against `k`, as the [distributions](#distributions) table says;
- `n_cross_aisles` against the number of modules along the spans (`N_x` longitudinal, `N_y` transverse);
- each parking capacity against the vehicles that start in that area;
- equal vehicle parameters, the width included, for fleets A and B under shared management;
- `d_1`, `d_2` and `d_3` above 2 m.

`validate` returns up to three kinds of warning, and the configuration is accepted with each:

- a transverse warehouse under congestion with `cross_aisle_capacity` 1, which can
  [deadlock at the end aisles](known-limits.md#a-transverse-warehouse-needs-two-lane-cross-aisles);
- under congestion, a fleet whose `vehicle_length` plus `min_gap` is more than the distance from a service point to
  its junction: a vehicle that long holds the junction while it serves. The distance is exact and the comparison
  strict, so equal values give no warning. The warning is for the nearest service point the fleet uses and names it
  and its distance. Under shared management A and B are one fleet, warned once at `fleets.A.vehicle_length`;
- a `passing_speed` under congestion while `vehicle_length` plus `min_gap` is 0 in every fleet, since it then does
  nothing.

Fleet A serves lines and rack slots, B rack slots and staging rows, C staging rows and docks. The distance from each
service point to its junction is:

| Service point | Distance to its junction |
|---|---|
| Production line | `d_1` / 2 |
| Dock | `d_3` / 2 |
| First position of a staging row | `d_2` / 2 (fleet B) or `d_3` / 2 (fleet C), plus (13.6 − 10 × the longer pallet side) / 2 |
| First rack slot of an aisle | `upright_thickness` + `side_clearance` + `pallet_front` / 2, plus `d_1` / 2 (fleet A) or `d_2` / 2 (fleet B) in a longitudinal warehouse, or `l_cross_aisles` / 2 to the crossing with an end or cross aisle |

In a longitudinal warehouse with cross aisles, both distances of a rack slot apply and the nearer counts; in a
transverse warehouse only the crossing counts. In the small reference plant the distances are 2.5 m for a line and a
dock, 3.1 m for a rack slot and 3.3 m for a row; in the transverse reference plant a rack slot is 3.6 m from its
crossing.

The sizer adds [warnings of its own](sizing.md#warnings) to its report.

### Problem rules

The `rule` of a `Problem` is one of these names. Validation, the sizer and the preparation of the demand each
report their own; severity is `error` unless the table says otherwise.

| Rule | Reported by | The problem |
|---|---|---|
| `missing_value` | `validate`, `size` | a required value is absent, or alphas are given and no concentration mode is named |
| `wrong_type` | `validate` | a count that is not an integer, a number that is not finite, a flag that is not a boolean |
| `invalid_value` | `validate` | a value outside its range or not one of its choices, a malformed record, or two values in the wrong order |
| `shares_sum` | `validate` | shares or probabilities that do not sum to 1 within 10⁻¹² |
| `distribution_form` | `validate` | a distribution that is not one, has an unknown form or the wrong parameters |
| `distribution_parameters` | `validate` | a distribution whose parameters break its form's constraints, such as `min < max` |
| `distribution_not_allowed` | `validate` | a form the parameter does not allow, or an interarrival time without a positive lower bound |
| `lead_time_bounds` | `validate` | `L_min >= k >= 0` or `L_min + deviation_min >= 0` is broken |
| `profile_record` | `validate` | a malformed manual profile: no SKUs, unknown or repeated SKUs, missing or non-positive weights |
| `pallet_format` | `validate` | the 3 × 11 pallet grid does not fit the staging area or the truck bed |
| `shared_fleet_vehicles` | `validate` | fleets A and B under shared management with different vehicle parameters, or a `vehicle_width` given for one and absent for the other |
| `backbone_spacing` | `validate` | `d_1`, `d_2` or `d_3` not above 2 m |
| `parking_capacity` | `validate` | a parking capacity below the number of vehicles that start in that area |
| `end_aisle_deadlock` | `validate` | warning: a transverse warehouse under congestion with `cross_aisle_capacity` 1 |
| `vehicle_blocks_junction` | `validate` | warning: under congestion, a fleet whose `vehicle_length` plus `min_gap` is above the distance from a service point it uses to its junction |
| `passing_speed_unused` | `validate` | warning: a `passing_speed` under congestion while `vehicle_length` plus `min_gap` is 0 in every fleet |
| `sizing_input` | `size` | pallet shares that the sizer needs and does not get, or cannot use |
| `warehouse_pair` | `size` | one of `N_x` and `N_y` given without the other |
| `zero_capacity` | `size` | a required capacity of 0 with the warehouse left to the sizer |
| `no_admissible_warehouse` | `size` | no pair `N_x`, `N_y` within `search_radius` holds the required capacity |
| `k_above_lead_time` | `size` | the computed `k` is above `L_min` |
| `k_not_converged` | `size` | the iteration of `k` stops, revisits a value or does not converge |
| `below_nominal` | `size` | warning: a given count, capacity or `k` below what the sizer computes; it is kept |
| `high_utilization` | `size` | warning: a nominal utilisation at or above its threshold |
| `empty_class` | `construct_profiles` | a class with a positive pallet share and no SKU |
| `class_mismatch` | `construct_profiles` | a SKU given a class other than the one the construction derives |
| `profile_supports` | `construct_profiles` | no active SKU, too few for the profiles, or every attempt leaves a profile empty |
| `profile_weights` | `construct_profiles` | a weight that is not a positive finite number, or weights that do not sum to 1 |
| `class_share_order` | `prepare_demand` | notice: a class's smallest share is not above the next class's largest |
| `mono_target_degenerate` | `calibrate` | a mono-SKU target other than 100 % when every order is mono-SKU |
| `mono_target_unreachable` | `calibrate` | a mono-SKU target outside what the search interval reaches |
| `mono_search_failed` | `calibrate` | the search for the target does not converge in `max_iterations_alpha` steps |
| `missing_composition` | `prepare_demand`, `BuiltinDemand.check` | no composition |
| `custom_composer` | `prepare_demand`, `BuiltinDemand.check` | a custom composition without its composer, a composer whose identity or version differs, or a composer for a composition by profiles |
| `stale_calibration` | `prepare_demand`, `BuiltinDemand.check` | simplified mode without a calibration, or with one made for other profiles, `Q`, parameters or target |
| `stale_construction` | `prepare_demand`, `BuiltinDemand.check` | automatic mode without saved profiles or their record, or with a record that no longer matches the configuration |
| `missing_alpha` | `prepare_demand`, `BuiltinDemand.check` | a profile without its concentration alpha where one is needed |
| `lost_share` | `prepare_demand` | warning: edited profiles give 0 to a SKU that had a positive target share |
| `absent_sku` | `prepare_demand` | notice: a SKU in no active profile or no order, or a custom composer whose report has no expected values |

## The JSON form

A configuration has one form as data, in a file, as text and as a dictionary:

| Call | Gives or takes |
|---|---|
| `config.write(path)`, `PlantConfig.read(path)` | a UTF-8 JSON file |
| `config.to_json()`, `PlantConfig.from_json(text)` | the same JSON as text |
| `config.to_dict()`, `PlantConfig.from_dict(data)` | the same structure as a dictionary, with each decimal a `Decimal` |

The text is canonical: keys sorted, two-space indent, a trailing newline. Two equal configurations therefore
write the same bytes.

| Part | Written as |
|---|---|
| the top level | `"schema": "simulatte.plant-config"`, `"version": 1`, the eight groups by name, and `origins` |
| a group or a record | an object with a key for each field; a field that is `None` is left out |
| a count, a boolean, a choice | a JSON integer, `true` or `false`, a string |
| any other number | a JSON number with exactly the digits of its decimal, so `0.1` is written `0.1` |
| a `Dist` | an object with its `form` and that form's parameters: `{"form": "uniform", "min": 200, "max": 1200}` |
| a mapping by fleet or by class | an object with the keys `A`, `B` and `C` |
| a SKU | `{"id": ...}`, with `"class"` for its `sku_class` and `pallet_production_time` when given |
| `demand.composition` | an object with `"type": "profiles"` and the fields of [`Profiles`](#composition-by-profiles), or `"type": "custom"` and `identity`, `version` and `parameters` |
| `origins` | an object of path to `"default"` or `"computed"`; a path whose origin is `given` has no entry, and neither has a value around it |

**Reading.** Numbers are read from their text, never through a float. `ValueError` is raised for a schema or a
version that is not this one, for an unknown key anywhere, for an `origins` entry whose path names nothing, and
for `NaN` or an infinity. Reading checks the form only: [validation](#validation) checks the values. Nothing is
filled as a default when a file is read; `with_defaults()` does that.

The file of the small reference plant, `sr01_config()`, with its defaults filled, abridged here to a few fields
of four groups:

```json
{
  "demand": {
    "Q": 6,
    "arrival_deviation": {
      "form": "constant",
      "value": 0
    },
    "composition": {
      "identity": "fixed",
      "parameters": {"composition": [["S1", 4], ["S2", 2]]},
      "type": "custom",
      "version": "1"
    },
    "loading_time_allowance": 600
  },
  "origins": {
    "network.cross_aisle_capacity": "default",
    "production.k_initial": "default"
  },
  "run": {
    "observation_duration": 3600,
    "replication_count": 1,
    "seed": 20261129,
    "warm_up": 0
  },
  "schema": "simulatte.plant-config",
  "version": 1
}
```
