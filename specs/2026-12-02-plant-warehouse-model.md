# Plant warehouse model

- **Status:** draft, 2026-12-02. Companion of the [warehouse design](2026-12-02-warehouse-design.md): the design
  decides the architecture; this document is the normative reference for the rules of the plant model. Plan 3 (the
  configuration, the sizer, the builder, the plant's rules and slots, the demand trace, the KPIs and the failures)
  implements it on `feature/warehouse`, and plan 4 the built-in demand generator and the named reference policies.
  What the building corrected or added in this document is in "Amendments from plan 3" and "Amendments from plan 4",
  at the end.
- **Scope:** the plant layer, `simulatte.intralogistics.plant` (design W21): geometry and network, sizing formulas,
  parameters and defaults, demand, production, storage, staging, trucks, fleets, energy, measures, reference
  policies, reference scenarios with worked numbers, and acceptance cases.
- **Rule ids:** `X-` configuration, numbers and validation; `G-` geometry and network; `S-` sizing; `D-` demand;
  `P-` production; `C-` pallets, commitment and conservation; `K-` racks and storage; `A-` staging areas; `T-` docks
  and trucks; `F-` fleets, missions and decisions; `E-` energy and charging; `R-` runs, random streams, failures and
  replications; `M-` measures. Reference scenarios are `SR-01` to `SR-04`; acceptance cases are `AC-01` to `AC-55`.
  An id is never reused for another rule.
- **Decisions:** the design's decisions are cited as `Wn`. Points that neither the design nor an earlier decision
  settled are settled here and listed in Appendix A with their reason. Davide, as maintainer, may overturn any of
  them. Rules amended while the plans were written (G-34, A-22, F-13, G-36, G-37, F-21, F-24, §2.2, §15, §16.1,
  AC-06, AC-07) follow the design's planning decisions W37, W39, W45, W50, W52, W54, W55 and W57; Appendix A lists
  each under "planning". Davide confirmed W37, W39, W50, W54 and W55 on 2026-12-02, and the others (W45, W52, W57)
  on 2026-12-05 with every decision that still awaited him (design §4). D-04 and R-05 state what Davide ruled on W53
  on 2026-12-02: the built-in generator draws with the
  methods of `random.Random`, and the demand it generates is reproducible on one interpreter version and platform
  (W91 words what was measured: across interpreters on one platform, not guaranteed across platforms).
  F-34 states his decision W59 of the same day: the reference mission policies never send a vehicle to a staging row
  that another vehicle holds. W72 to W76 are rulings of the evening of 2026-12-06 that the coordinator took on Davide's
  delegation (design §4): they amend G-36, add G-38, and word D-72, F-22 and the note on `StayInPlace` in §15. W77 and
  W78, taken later that evening, put the second half of W72 in force for the reference policies in F-34's neighbourhood,
  with W78's order of service. W79 to W87, rulings of 2026-12-07 on the review of stage 5 on the same delegation, word
  the check of D-02 as the generator computes it (W79), state what a policy may read (W80; D-72, F-22), make a count of
  the fleet collectors 0 for a window that was observed (W81; R-08, AC-34), add to the KPIs the age of the oldest open
  wait and the time since the last mission (W82; M-13), give the view its row queries and state the one-place node
  before a junction at a dock (W83; F-34, G-34, G-38), state the measured rates of deadlock (G-36, G-38), state the
  parking and station swap as a known limit (G-35), break the ties of W78's order of service by a key read from the view
  (§15, F-34) and amend M-10 to what is built. W88, a ruling of the same day and delegation, adds to W78's order of
  service a reservation within one question of the slot (§15). The last task of plan 3 checked every amended rule
  against what was built; its corrections (X-12, F-13, F-24, F-33, §15, R-06, R-08, M-10) are marked where they stand
  and gathered, each with its reason, in "Amendments from plan 3". The last task of plan 4 checked them again against
  the generator and the reference policies; its additions (X-24, §2.2, D-22, D-43 to D-45, D-48, D-49, D-51 to D-54,
  D-60, §15, F-34, G-38, §16.3) are marked where they stand and gathered in "Amendments from plan 4". W92, a ruling of
  2026-12-08 on the same delegation (finding I4 of the final review), adds the time the production lines wait for a
  pick-up to the measures (M-14).

## 1. Conventions

### 1.1 The model

The plant is the finished-goods warehouse of a production plant. Pallets flow from left to right: production lines,
a block of multi-level racks, staging areas, loading docks with trucks. Three fleets move them: fleet A from lines
to rack slots, fleet B from rack slots to staging positions, fleet C from staging positions into trucks. Parking
areas and charging stations lie below the layout. Each truck order triggers the production of its pallets (W3); a
pallet of one SKU can be shipped with any order that requests that SKU. The physical rules of this document are
fixed and checked by the simulator; every decision they leave open is taken by a slot that the user fills (W6, W7).

| Term | Meaning |
|---|---|
| Order | Exogenous request for 1 to 33 pallets, loaded onto one truck; never split or merged |
| Batch | The pair (order, SKU): the production of that order's quantity of that SKU, on one line |
| Pallet | An identified physical object of one SKU (W4, W14), not a stock counter |
| Commitment | Membership of a pallet in a shipping order, from the confirmation of its B mission until it is loaded |
| Reservation | Exclusive claim of a pallet's exit or of a destination position by a confirmed mission |
| Position occupancy | Physical presence of a pallet in a position, changed only at the end of a pick-up or a drop-off |
| Node occupancy | Presence of a vehicle on a network node; independent of the pallets |
| Available pallet | Physically at its position, compatible with the transport, with no commitment and no exit reservation |
| Assignment | Confirmation of a decision (order to area, mission to vehicle); not the start of the work |
| Mission start | Start of the unloaded travel to the pick-up, or start of the pick-up if the vehicle is already there |
| Truck service | The movement inside a truck and the drop-off there, for one vehicle at a time |
| Operational wait | A started mission waits for a condition that is not traffic; not an error |
| Deadlock | A cycle of blocked claims reported by the traffic controller; a long wait is not a deadlock |

### 1.2 Units and numbers

- **X-01.** Internal units: seconds, metres, m/s, m/s², kWh, kWh/m and kWh/s. Quantities and capacities are
  integers counted in pallets or places. No parameter or result uses another unit without an explicit conversion.
- **X-02.** Every number is finite. A count is an integer; a boolean is not an integer and a decimal is never
  rounded implicitly into one. Decimal values are allowed for distances, dimensions, times, speeds, accelerations,
  energies, consumptions, probabilities and ratios.
- **X-03.** Each value is of one kind, shown in the catalogue as **P** (a parameter given by the user), **C** (a
  value computed from parameters before the run, by the sizer or the builder) or **S** (a value set during the
  simulation, per order or per event). A count marked **P/C** is either given by hand or computed by the sizer.
- **X-04.** "Required" means that the parameter has no default: validation lists it as missing. A default value
  never selects a policy. (Amended on 2026-12-10, W98.) A default never discards a value the user gave: manual
  profiles that give an `alpha` (origin given) while `concentration_mode` is absent are refused, naming
  `concentration_mode`, since its default, `simplified`, would replace those concentrations by a calibration; the user
  names `advanced` to use them or `simplified` to have them calibrated. An `alpha` that `prepare_demand` wrote (origin
  computed) is not the user's.
- **X-05.** Simulation time is the engine's time in seconds. Two instants are simultaneous only when they are
  equal; no comparison within an epsilon merges instants, and boundaries of the measurement window (M-01) are
  compared exactly. Exact fractions are used only inside the sizer (S-02).
- **X-06.** Tolerances: a set of probabilities or shares that must sum to 1 is accepted within an absolute and a
  relative tolerance of 10⁻¹² each; geometric comparisons use a tolerance of 10⁻⁹ m, which never enlarges a
  capacity; integer quantities have no tolerance. Weights and concentrations that must be positive admit no
  tolerance towards zero.

### 1.3 Coordinates

- **G-01.** The origin is the bottom-left corner of the smallest rectangle that encloses the production lines, the
  warehouse, the staging areas and the docks. x grows to the right, in the direction of the flow; y grows upwards.
  The production lines lie on x = 0. Parking areas and charging stations have negative y. Distances between areas
  (`d_1`, `d_2`, `d_3`, `g_s`, `g_d`) are free distances between footprints, not between centres.

## 2. Configuration and validation

### 2.1 The configuration

- **X-10.** A `PlantConfig` describes one plant completely and is what the builder takes (W9, W20). The sizer
  (§4) is a separate pure function that fills the computed counts of a configuration from the demand; a count given
  by hand is left alone. A configuration distinguishes given values from computed ones and keeps, for each default
  it used, the fact that it is a default.
- **X-11.** Validation lists every problem it finds, not the first. Each message gives the parameter name, the
  value and the violated constraint. Validation never rounds, truncates, resamples or corrects a value; the
  roundings that the sizing formulas and the class split prescribe (§4, D-40) remain.
- **X-12.** Before a run starts, validation checks the given parameters and the sizer's results: types and ranges of
  §2.2 to §2.9; the distribution rules of §2.10; `L_min ≥ k ≥ 0` and `L_min + deviation_min ≥ 0` (D-12); the pallet
  format against the staging grid and the truck bed (G-10); `N_x > n_cross_aisles` for a longitudinal warehouse and
  `N_y > n_cross_aisles` for a transverse one; that parking capacities hold the vehicles placed in them at the start
  (G-35); and, under shared management, that fleets A and B have the same vehicle parameters (F-02). A physical or
  geometric violation prevents the run. A manual count below the sizer's nominal estimate is a warning, not an error
  (S-40). (Corrected after plan 3. As first written this rule also listed two checks that `validate` does not make.
  "That every network element is connected (G-30)": the network is generated from the configuration by one procedure
  and never given, so its connection is a property of the generator, checked by tests and not by `validate`
  (`test_network.py`: every service node of SR-01 reachable both ways, AC-49; the networks of SR-03A, of the taller
  docks of AC-13 and of 200 random plants strongly connected). No rule proves it for every configuration. "The
  compatibility of vehicles, services, parking areas and stations (F-04)": the builder sets it from each fleet's role
  and no parameter changes it. Severities: a problem has a severity, `error`, `warning` or `notice`, and `validate`
  returns errors only in 0.19.0 as plan 3 builds it; the warnings of S-40 and S-42 are problems of severity `warning`
  in the sizing report, not in `validate`'s result, and the notices of D-32 and D-47 belong to the built-in generator
  of plan 4. (Amended in the fix round after the review of stage 5, 2026-12-07: `validate` also returns the G-36
  warning for a transverse warehouse under `congestion` with `cross_aisle_capacity` 1; `size` carries it into the
  sizing report's warnings with the other non-errors of its base.))
- **X-13.** Parameters of a mode that is not selected need not be supplied, and are not checked.
- **X-14.** Changing a count recomputes the geometry and estimates that depend on it without overwriting any other
  count given by hand.

### 2.2 Demand parameters

| Parameter | Kind | Type and unit | Range | Default |
|---|---|---|---|---|
| `skus` | P | ordered list of SKU records: id, optional class (A, B or C), optional `pallet_production_time` | unique ids | ids `1` … `sku_count` in that order |
| `sku_count` | P | int | > 0 | 100 |
| `Q` | P | int, pallets | 1 … 33 | 33 |
| `composition` | P | `profiles` or `custom` | — | required by the built-in generator; not read when a user generator or a demand trace supplies the demand (W45) |
| `profile_count` | P | int | > 0 | required with `profiles` |
| `profile_mode` | P | `manual` or `automatic` | — | required with `profiles` |
| profile (manual): id, ordered SKU list, weights, `probability` | P | unique id; non-empty list of distinct known SKUs; weights > 0; probability in [0, 1] | probabilities sum to 1 (X-06) | required with `manual` |
| `code_shares` (A, B, C) | P | three reals | each in [0, 1], sum 1 | required with `automatic` |
| `pallet_shares` (A, B, C) | P | three reals | each in [0, 1], sum 1 | required with `automatic` |
| `profiles_per_sku_min`, `profiles_per_sku_max` | P | int | 1 ≤ min ≤ max ≤ `profile_count` | required with `automatic`; one limit is written min = max |
| `class_share_ratio` | P | real | ≥ 1 | 2 |
| `profile_seed` | P | int | — | required with `automatic` |
| `concentration_mode` | P | `simplified` or `advanced` | — | `simplified`, with `profiles` (W98; was required); must be named when manual profiles give `alpha` (X-04) |
| `mono_sku_percentage` | P | real, % | [0, 100] | 45, with `simplified` |
| concentration per profile `alpha_z` | P (advanced) / C (simplified) | real | > 0 | required with `advanced` |
| custom composer: identity, version, parameters | P | serialisable record | — | required with `custom` |
| `order_interarrival_time` | P | distribution, s | §2.10 | exponential, mean 3600 |
| `order_lead_time` | P | distribution, s | §2.10 | uniform, min 172800, max 345600 |
| `arrival_deviation` | P | distribution, s | §2.10; may be negative | constant 0 |
| `loading_time_allowance` | P | real, s | ≥ 0 | 7200 |
| `T` | C | mean of `order_interarrival_time`, s | > 0 | — |
| `lambda_p` | C | `Q / T`, pallets/s | > 0 | — |
| `issue`, `appointment`, `actual_arrival`, `deadline`, `release` | S | per order, s | D-10 to D-12 | — |

Technical parameters of the built-in generator (D-30 to D-52); they make its methods reproducible and do not widen
the admissible demand parameters:

| Parameter | Kind | Type | Range | Default |
|---|---|---|---|---|
| `max_profile_attempts` | P | int | > 0 | 500 |
| `share_split_concentration` | P | real | > 0 | 2 |
| `base_alpha_min`, `base_alpha_max` | P | reals | > 0, min ≤ max | 0.3; 15 |
| `scale_alpha_min`, `scale_alpha_max` | P | reals | > 0, min < max | 10⁻⁶; 10⁶ |
| `max_iterations_alpha` | P | int | > 0 | 100 |
| `mono_tolerance` | P | real, probability | > 0 | 10⁻⁸ |

Computed values of the composition (added by plan 4, P4-D3; D-48, D-49, D-54). They are stored in the configuration
with origin `computed`, written by `prepare_demand` and never by the builder:

| Parameter | Kind | Type | When |
|---|---|---|---|
| saved profiles (`profiles` in automatic mode) | C | as the manual profiles, with `alpha` once calibrated | automatic mode, after construction (D-49) |
| `construction` | C | record: classes, ranks, initial targets, requested and effective code shares, degrees, attempts, seed | automatic mode, after construction (D-49) |
| `alpha_z` | C (simplified) | real, the decimal text of `sigma × b_z` | simplified mode, after calibration (D-51) |
| `calibration` | C | record: mode, target, bases, interval, ends, steps, `sigma`, error, expected mono-SKU share, fingerprint | after calibration, in both modes (D-48, D-54) |

### 2.3 Production and lead parameters

| Parameter | Kind | Type and unit | Range | Default |
|---|---|---|---|---|
| `pallet_production_time` | P | real, s; scenario value, overridden per SKU in `skus` | > 0 | 5 |
| `N_lines` | P/C | int | > 0 | 3 when given by hand |
| `line_utilization` | P | real | (0, 1] | 1 |
| `k` | P/C | real, s | ≥ 0; `k` omitted and `k = 0` are different cases | omitted: estimated by the sizer (S-30) |
| `safety_factor_k` | P | real | ≥ 1 | 1 |
| `k_initial` | P | real, s | ≥ 0 | 86400; used only by the iteration of S-32 |
| `max_iterations_k` | P | int | > 0 | 100 |

### 2.4 Dock and staging parameters

| Parameter | Kind | Type and unit | Range | Default |
|---|---|---|---|---|
| `N_docks` | P/C | int | > 0 | required when given by hand |
| `staging_areas_by_dock` (`p`) | P | int | 1 or 2 | 2 |
| `g_s` (between the areas of one dock), `g_d` (between dock groups) | P | real, m | ≥ 0 | 0.8; 0.8 |
| `dock_utilization` | P | real | (0, 1] | 1 |
| `L_staging`, `staging_width` | constant | m | — | 13.6; 2.4 |
| `truck_bed_length`, `truck_bed_width` | constant | m | — | 13.6; 2.4 |
| `truck_capacity` | constant | pallets | — | 33 |
| staging grid | constant | rows × columns | — | 3 × 11 |
| `n_staging_areas` | C | `p × N_docks` | — | — |

### 2.5 Warehouse and pallet parameters

| Parameter | Kind | Type and unit | Range | Default |
|---|---|---|---|---|
| `warehouse_layout` | P | `longitudinal` or `transverse` | — | required |
| `rack_span_positions` (`R`) | P | int | 1, 2 or 3 | 3 |
| `n_levels` | P | int, including the ground level | > 0 | 4 |
| `pallet_side_1`, `pallet_side_2`, `pallet_height` | P | reals, m | > 0 | 0.8; 1.2; 1.5 |
| `pallet_front` | P | the side facing the rack aisle; must equal one of the two sides | — | 0.8 |
| `pallet_depth` | C | the other horizontal side | — | — |
| `upright_thickness` (`s`) | P | real, m | > 0 | 0.1 |
| `beam_height` | P | real, m | > 0 | 0.1 |
| `inter_pallet_clearance`, `side_clearance`, `top_clearance`, `rear_clearance` | P | reals, m | ≥ 0 | 0.1 each |
| `aisle_clear_width` | P | real, m | > 0 | 3 |
| `n_cross_aisles` (`n`) | P | int | ≥ 0 | 0 |
| `l_cross_aisles` | P | real, m | > 0 | 6 |
| `N_x`, `N_y` | P/C | int | > 0 | required when given by hand |
| `aspect_ratio` | P | real, nominal `Y_warehouse / X_warehouse` | > 0 | 1.5 longitudinal; 1 transverse |
| `target_occupancy` | P | real | (0, 1] | 0.8 |
| `search_radius` | P | int | ≥ 0 | required when the sizer computes `N_x`, `N_y` |

### 2.6 Interface and network parameters

| Parameter | Kind | Type and unit | Range | Default |
|---|---|---|---|---|
| `d_1` (lines to warehouse), `d_2` (warehouse to staging), `d_3` (staging to docks) | P | reals, m | > 2 (G-31) | 5 each |
| `interface_movements` | P | `orthogonal` | only `orthogonal` in this release (§18) | `orthogonal` |
| `node_capacity` | P | int | > 0 | 1 |
| `cross_aisle_capacity` | P | int | > 0 | 2 |
| `congestion` | P | bool | — | `true`; `false` selects free flow (F-33) |
| `parking_capacity` (A, B, C) | P | ints | > 0, at least the vehicles placed there at the start | `N_A`, `N_B`, `N_C` |
| `station_capacity` (A, B, C) | C | ints | — | `N_A`, `N_B`, `N_C` |

### 2.7 Fleet parameters

Each of fleets A, B and C has its own vehicle parameters. All are required; none has a default.

| Parameter | Kind | Type and unit | Range | Fleets |
|---|---|---|---|---|
| `v_loaded`, `v_unloaded` | P | reals, m/s | > 0 | A, B, C |
| `acceleration`, `deceleration` | P | reals, m/s² | > 0 | A, B, C |
| `t_pickup_base`, `t_dropoff_base` | P | reals, s | ≥ 0 | A, B, C |
| `v_lift_loaded`, `v_lift_unloaded`, `v_descent_loaded`, `v_descent_unloaded` | P | reals, m/s | > 0 | A, B |
| `vehicle_length`, `min_gap` | P | reals, m | ≥ 0 | A, B, C; default 0 each (point vehicles) |
| `N_A`, `N_B`, `N_C` | P/C | ints | > 0 | — |
| `fleet_utilization[f]`, `fleet_availability[f]` | P | reals | (0, 1] | default 1 each; availability is nominal and adds no stops |
| `management_AB` | P | `separate` or `shared` | — | required |
| `management_C` | P | `shared` or `dedicated` | — | required |

In formulas a fleet's parameter carries its letter as a suffix (`v_loaded_A`, `t_pickup_base_C`).

### 2.8 Energy parameters

| Parameter | Kind | Type and unit | Range | Default |
|---|---|---|---|---|
| `battery` | P | `active` or `inactive` | — | `inactive` |
| `E_max` | P | real, kWh | > 0 | required when active |
| `consumption_by_meter` | P | real, kWh/m | ≥ 0 | required when active |
| `charging_rate` | P | real, kWh/s | > 0 | required when active |
| `initial_charge` | P | real, fraction of `E_max` | [0, 1] | 1 |

The charging threshold is a parameter of the charging policy, not of the plant (§15).

### 2.9 Run parameters

| Parameter | Kind | Type and unit | Range | Default |
|---|---|---|---|---|
| `warm_up` (`t_0`) | P | real, s | ≥ 0 | 604800 (7 days), a starting value each experiment justifies |
| `observation_duration` (`D`) | P | real, s | > 0 | 2592000 (30 days) |
| `replication_count` | P | int | > 0 | 10, a starting value each experiment justifies |
| `seed` | P | int | — | required |

### 2.10 Distributions

- **X-20.** A distribution is given by its form and its parameters only; its mean is computed, never given beside
  them. Forms: `constant(value)`; `exponential(mean)`; `uniform(min, max)`; `gamma(shape, scale)` with mean
  `shape × scale`; `triangular(min, mode, max)`.
- **X-21.** `uniform` requires `min < max`; `triangular` requires `min < max` and `min ≤ mode ≤ max`; `gamma`
  requires `shape > 0` and `scale > 0`; `exponential` requires `mean > 0`. A single value is written `constant`: a
  uniform or triangular with equal bounds is rejected with a message that names `constant`, and is not converted.
- **X-22.** Allowed forms per parameter; any other form is rejected for that parameter:

| Parameter | Allowed forms | Further checks |
|---|---|---|
| `order_interarrival_time` | constant, exponential, uniform, gamma | the support has a positive lower bound: `constant` value > 0, `uniform` min > 0; exponential and gamma are positive almost surely |
| `order_lead_time` | constant, uniform, triangular | `L_min ≥ k` (D-12) |
| `arrival_deviation` | constant, uniform, triangular | `L_min + deviation_min ≥ 0` (D-12) |

- **X-23.** The lower bound of a support is the value of a `constant` and the `min` of a `uniform` or a
  `triangular`.
- **X-24.** (Added by plan 4, P4-D2, as built in `plant/draws.py`.) The built-in generator draws each form from its
  stream with one method of `random.Random`: `constant` draws nothing; `exponential(mean)` is `expovariate(1 / mean)`;
  `uniform(min, max)` is `uniform(min, max)`; `triangular(min, mode, max)` is `triangular(min, max, mode)`, the
  standard library's order of arguments; `gamma(shape, scale)` is `gammavariate(shape, scale)`. The parameters are
  converted from their decimal text to floats once, when the draw is set up. A reference policy that chooses among `n`
  candidates draws P-04's index `floor(random() × n)`, one `random()` per question whatever `n`, also when there is
  no candidate (the draw is then made and not used). What these draws give for a seed holds across interpreters on one
  platform and is not guaranteed across platforms (D-04, W91).

## 3. Geometry and network

### 3.1 Pallets and the staging grid

- **G-10.** One pallet format holds for the whole scenario (default 0.8 × 1.2 × 1.5 m). In a staging area and in a
  truck the longer horizontal side is longitudinal (along x) and the shorter is transverse; with equal sides the
  orientation does not matter. The orientation in the rack (`pallet_front`) is independent of it. Before the
  layout is built: `11 × pallet_longitudinal_side ≤ min(L_staging, truck_bed_length)` and
  `3 × pallet_transverse_side ≤ min(staging_width, truck_bed_width)`, for the whole grid even when `Q < 33`. A format
  that fails is rejected; it is not rotated, and no capacity is reduced and no resource enlarged. The pallet height
  sets the heights of the rack levels (K-02); the inner height of the truck and the building's height are not
  modelled and not checked.
- **G-11.** A staging area is a grid of 3 rows and 11 columns with one network node per position. Rows are numbered
  r = 1, 2, 3 from the bottom; columns c = 1 … 11 from the left (warehouse side); column 11 is on the truck side.
  The grid steps are the pallet sides, with no clearance between positions:
  `margin_x = (L_staging − 11 × pallet_longitudinal_side) / 2`,
  `margin_y = (staging_width − 3 × pallet_transverse_side) / 2`. The centre of position (r, c) of an area whose
  footprint starts at `(area_start, area_base)` is
  `x = area_start + margin_x + (c − 0.5) × pallet_longitudinal_side`,
  `y = area_base + margin_y + (r − 0.5) × pallet_transverse_side`. With the default pallet `margin_x = 0.2` m and
  `margin_y = 0`; for another format the margins are recomputed, not kept.

### 3.2 Warehouse modules

- **G-20.** A unit module is two single-depth rack spans facing each other across a service aisle. With
  `b = R × pallet_front + (R − 1) × inter_pallet_clearance + 2 × side_clearance + s` and
  `c = 2 × (pallet_depth + rear_clearance) + aisle_clear_width` (metres), a longitudinal warehouse has
  `l_x = b, l_y = c` (spans along x, service aisles along x) and a transverse warehouse has `l_x = c, l_y = b` (spans
  along y, service aisles along y). `l_x` and `l_y` are module steps, not pallet sides. The upright depth is not a
  parameter: rack depth is set by `pallet_depth + rear_clearance`.
- **G-21.** The `n` internal cross aisles (width `l_cross_aisles`) divide the modules along the span direction into
  `n + 1` blocks. With `N` the number of modules along that direction (`N_x` longitudinal, `N_y` transverse), each
  block gets `N // (n + 1)` modules and the first `N mod (n + 1)` blocks one more, counted from the left in a
  longitudinal warehouse and from the top in a transverse one. Example: `N = 10, n = 2` gives 4, 3, 3; `N = 5,
  n = 1` gives 3, 2. Spans are never split. `N > n` is required.
- **G-22.** Uprights: along the span direction (increasing x longitudinal, increasing y transverse) every span starts
  with its own upright of thickness `s`, and every block ends with one more end upright. The total upright length
  along that direction is `(N + n + 1) × s`.
- **G-23.** Footprint, with `n` internal cross aisles:

| Layout | `X_warehouse` | `Y_warehouse` |
|---|---|---|
| longitudinal | `N_x × l_x + n × l_cross_aisles + (n + 1) × s` | `N_y × l_y` |
| transverse | `N_x × l_x` | `N_y × l_y + (n + 2) × l_cross_aisles + (n + 1) × s` |

  A transverse warehouse has two end aisles of width `l_cross_aisles`, one below and one above the blocks; they are
  mandatory and not counted in `n`. A longitudinal warehouse has none. The space beside a smaller warehouse (G-24)
  holds no racks and adds no capacity.
- **G-24.** Placement: `Y_layout = max(Y_warehouse, Y_docks)` (S-11), in manual and automatic sizing alike; no
  module is added to fill the height of the docks. The warehouse occupies x from `d_1` to `d_1 + X_warehouse` and y
  from `y_offset_warehouse = (Y_layout − Y_warehouse) / 2` to `y_offset_warehouse + Y_warehouse`.
- **G-25.** Slot positions in a longitudinal warehouse: the module in column i (from the left, across blocks) and
  row j (from the bottom) has its lower rack, its aisle and its upper rack stacked in y; the aisle axis is
  `y = y_offset_warehouse + j × l_y + pallet_depth + rear_clearance + aisle_clear_width / 2`. Along x, a span
  starting at `x_s` has slot q = 1 … R centred at
  `x_s + s + side_clearance + (q − 1) × (pallet_front + inter_pallet_clearance) + pallet_front / 2`, and blocks are
  separated by the cross aisles. A transverse warehouse is the same with x and y exchanged: module columns stack
  rack, aisle, rack in x from `d_1`; spans run in y from `y_offset_warehouse + l_cross_aisles` upwards, blocks
  separated by the internal cross aisles.

### 3.3 Lines, staging areas and docks

- **G-26.** Production line i = 1 … `N_lines` is one node at `x = 0`,
  `y = y_offset_warehouse + i × Y_warehouse / (N_lines + 1)`.
- **G-27.** Staging areas and docks: dock groups occupy `Y_docks` (S-11), centred in `Y_layout` from
  `y_offset_docks = (Y_layout − Y_docks) / 2`. Group g = 0 … `N_docks − 1` starts at
  `y_offset_docks + g × (p × staging_width + (p − 1) × g_s + g_d)`; inside a group, area a = 0 … p − 1 has its base
  at the group start plus `a × (staging_width + g_s)`. Every area spans x from
  `area_start = d_1 + X_warehouse + d_2` to `area_start + L_staging`. The dock of a group is one node at
  `x = area_start + L_staging + d_3`, y at the centre of its group.

### 3.4 Network

- **G-30.** The network connects lines, rack service nodes, staging positions, docks, parking areas and charging
  stations, and nothing is reached except through it. Every arc is a straight segment with its Euclidean length;
  every crossing of two segments is a node; a segment shared by two connections is one arc, not two. Arcs are
  traversable in both directions. The builder generates the network from the configuration with one parametric
  procedure for both orientations, any number of cross aisles, docks and areas, and both directions of centring;
  no network is written by hand or selected by scenario.
- **G-31.** Interfaces: interface A lies between x = 0 and `d_1`, B between the warehouse and the staging areas,
  C between the staging areas and the docks. Each has a vertical backbone at its centre:
  `x_A = d_1 / 2`, `x_B = d_1 + X_warehouse + d_2 / 2`, `x_C = d_1 + X_warehouse + d_2 + L_staging + d_3 / 2`.
  A backbone runs from y = 0 to the highest height connected to it, with a node at y = 0 and at every height where
  something connects; it holds no other node. At y = 0 a base segment runs from `(x_f − 1, 0)` through `(x_f, 0)` to
  `(x_f + 1, 0)`. Because the accesses lie 1 m on each side of the backbone, every `d_f` must exceed 2 m.
- **G-32.** Horizontal connections to the backbones, each at the height of what it connects:
  - interface A: each line node `(0, y)` to `(x_A, y)`; each warehouse access at the left edge `(d_1, y)` to
    `(x_A, y)`;
  - interface B: each warehouse access at the right edge `(d_1 + X_warehouse, y)` to `(x_B, y)`; the left access
    node of each staging row `(area_start, y_r)` to `(x_B, y_r)`;
  - interface C: the right access node of each staging row `(area_start + L_staging, y_r)` to `(x_C, y_r)`; each
    dock node to `(x_C, y_dock)`.
- **G-33.** Inside the warehouse. Longitudinal: each service aisle is a horizontal chain at its axis from the
  warehouse access `(d_1, y)` to `(d_1 + X_warehouse, y)`, with a node at every slot x (G-25) and at the centre of
  every cross aisle it meets; each cross aisle is a vertical chain at its centre between its intersections with
  the service aisles. Transverse: each service aisle is a vertical chain at its axis from the centre of the lower
  end aisle to the centre of the upper end aisle, with a node at every slot y and at every cross or end aisle it
  meets; each end aisle and internal cross aisle is a horizontal chain at its centre from `(d_1, y)` to
  `(d_1 + X_warehouse, y)` with a node at every service aisle; the warehouse accesses are the ends of these
  horizontal chains. The slots of both sides at one aisle node, and all their levels, are served from that node
  (K-03). Rack levels share the ground node; there is no node per level.
- **G-34.** Staging rows: each row is a chain left access node `(area_start, y_r)`, the 11 position nodes, right
  access node `(area_start + L_staging, y_r)`. The connector from an access node to the nearest position is
  `margin_x + pallet_longitudinal_side / 2` long. There is no arc between rows and no access along the long sides
  of an area. Each row is a lane (A-20): the network declares a zone of capacity 1 with hold-back whose members are
  the row's left access node, its 11 position nodes and its right access node, and the 12 connections between
  consecutive ones (W37). The backbone node an access node joins is the row's junction on that side; it is a service
  node (G-36). With the access nodes in the zone, a vehicle waiting for the row stands on the node before the
  junction, and the junction, the row's only way out, stays free. The node before a junction can be a one-place
  service node, not only `L1` (G-38) but the dock node when a dock has one area (W83, from the review of stage 5): with
  `staging_areas_by_dock = 1` the dock stands at the height of row 2 (G-27), so the dock's backbone node is row 2's
  junction on the C side and the dock node is the node before it on the way from the dock into the row. A C vehicle
  that waits there for the row holds the one node a loaded C vehicle leaving the row for that dock needs, and the two
  deadlock under `WaitOnly`; the reference policies' row rule, kept for fleet C (F-34), excludes it.
- **G-35.** Parking areas and charging stations: one parking area and one station per interface, below the layout.
  For interface f, the parking node is `(x_f, −2)` with the path `(x_f, −2)`, `(x_f − 1, −2)`, `(x_f − 1, 0)`; the
  station node is `(x_f, −5)` with the path `(x_f, −5)`, `(x_f + 1, −5)`, `(x_f + 1, 0)`. There is no arc between a
  parking node and a station node: their accesses are distinct and not in series. A parking area or a station is one
  node whose capacity is its number of places; vehicles inside make no manoeuvres. Parking capacities are
  `parking_capacity`; station capacities are `N_A`, `N_B`, `N_C` for the stations of interfaces A, B, C. Parking
  categories: under separate management the parking area of interface A admits fleet A and that of B fleet B; under
  shared management both admit the AB fleet; that of C admits fleet C. Stations A and B admit vehicles of fleets A
  and B (or AB) under either management; station C admits fleet C. Known limit (W84, the review of stage 5): the
  parking path and the station path leave the base of the interface's backbone, `<f>:0`, by two dead-end branches
  (`<f>:base-` then `<f>:park`, `<f>:base+` then `<f>:charge`) that a vehicle claims whole. A vehicle that leaves its
  station to park and one that leaves the parking area to charge, of one fleet with an active battery, can each stand
  on the branch the other claims, asking for `<f>:0` and the other's branch, and deadlock under `WaitOnly`; the second
  place of `<f>:0` is not used. SR-01 with `N_B = 2` and the battery active shows it at 123.1 s (pinned in
  `tests/intralogistics/plant/test_swap.py`; it does not form with 3 s between the two sends); the review met it in 1
  of 30 runs of SR-04 with a battery of 0.1 kWh over two days. The rate is low per charge and every plant with an active
  battery and two vehicles in a fleet has it; SR-02 has one vehicle a fleet. `StandardTrafficPolicy` resolves the
  minimal case. The generic claim rule for a dead-end branch is not changed in 0.19.0.
- **G-36.** Capacities: every node admits `node_capacity` vehicles, except parking and station nodes (their places),
  the nodes on internal cross aisles, which admit `cross_aisle_capacity`, and the nodes of the interface backbones of
  G-31, from the node at y = 0 to the top, which admit 2 (two-lane backbones, W39). A connection admits one vehicle
  at a time, shared between its two directions; the arcs along an internal cross aisle admit `cross_aisle_capacity`
  vehicles and allow passing, and the arcs between consecutive backbone nodes allow passing. The base segment's two
  end nodes, the parking and station paths and the horizontal connectors keep the rules above. The end aisles of a
  transverse warehouse are two-lane like the internal cross aisles (W72): their nodes and arcs follow what is said above
  of those of an internal cross aisle, so that a vehicle held out of a rack aisle (G-38) waits on one of them or on a
  backbone. That needs `cross_aisle_capacity` 2: with 1 under `congestion` the SR-03A deadlock of W72 reopens under
  `WaitOnly` (a run of the review: `deadlock` at 445.5 naming AB-3 and AB-4, waiters on `H0:in` of capacity 1); the
  configuration is not refused, and `validate` returns a warning for it (rule G-36, a transverse warehouse under
  `congestion`). Line nodes, the nodes of the aisle zones (G-38: the rack service nodes and, in a longitudinal
  warehouse, each aisle's accesses `W<k>:in` and `W<k>:out`; W72 with W56, so that no vehicle rests in an aisle and
  holds it), staging positions, the row access nodes and their junctions (G-34), dock nodes and station nodes are
  service nodes (F-13); parking nodes are not. Capacities and occupancy rules are the same for every compared policy
  (R-04). Two-lane backbones break the cycle of a vehicle waiting for a row, the vehicle leaving it and through traffic.
  The example first given as their residual, two vehicles waiting on one backbone node whose occupants both leave
  through it, does not close a cycle (W71): each occupant frees its row's zone as it leaves the access node, and each
  waiter moves onto its own junction before the occupants need the shared node. They do not make the network free of
  deadlock: two consecutive backbone nodes each filled by two vehicles waiting for the other close a cycle, with or
  without a row (four vehicles head-on; or a row's waiter whose junction's second place is taken by through traffic when
  the row is freed); before W72 a third case was a backbone node filled by two vehicles waiting for a single-place
  neighbour held by a third that waits for that node, which now ends as a standstill (below). These need three or four
  vehicles on one backbone (possible in SR-03A, not in SR-01 or SR-04), and rest moves alone can reach it under
  `WaitOnly`. (Amended by W73's addition and W85, 2026-12-07: the first example also forms between a backbone node and
  the access of an internal cross aisle, `B:5` and `H1:out` or `H1:out` and `X0:1` in SR-03A, where that access is the
  gate between the warehouse and the staging rows. Its measured rate is in "Amendments from plan 3", under G-36: about 1
  in 50 one-hour runs of SR-03A under random demand, and more with more vehicles through one gate. Measured again by
  plan 4 with the named reference policies: "Amendments from plan 4", under G-36.) A user policy that
  sends a vehicle to a row another vehicle holds answers for what follows; the reference policies never do (F-34, W59).
  Waiters for a rack aisle (G-38) stand on the node before the aisle's junction, mostly a backbone or cross-aisle node,
  where the first two cases apply. W72 removed the third as a deadlock: its shape needs a single-place neighbour of a
  two-place backbone node outside a hold-back zone and a dead-end branch, which the plant's networks no longer have (the
  aisles' accesses are in their zones); its example, a hand-built case with two rest moves into the aisle, runs on
  two-lane backbones to a standstill (a stuck wait to the horizon, not a failure), and the plant refuses those rest
  moves, the aisle's nodes being service nodes; on single-lane backbones it deadlocks as a head-on. The first two stay
  pinned as deadlocks. The counts and runs are in the acceptance record of plan 3.
- **G-37.** Vehicles move only on the network, with the acceleration and deceleration of their fleet, without
  turning, reversing or manoeuvring time, and are not slowed as their battery drains (W52). Horizontal and vertical
  motion never overlap (K-04).
- **G-38.** Aisle zones (W72). Each service aisle is one zone `aisle:W<k>` of capacity 1 with hold-back, declared by
  the network as the lane of a staging row is (G-34, W37). Its members are the aisle's non-crossing nodes (in a
  longitudinal warehouse `W<k>:in`, the slot nodes of the verticals and `W<k>:out`; in a transverse one the slot nodes
  only) and the pairs of consecutive members inside each block; no node of a cross aisle or end aisle and no pair with
  one is a member. The zone is one for the whole aisle and not one for each block (G-21): a vehicle in one block that
  holds its zone and asks for the next block's across an internal cross aisle, while another does the reverse, closes a
  cycle. No corridor is derived over it: the plant builder gives the aisle zones' nodes to the reservation controller's
  `no_corridor` keyword (W67 extended). One vehicle is in an aisle at a time: a vehicle that finds the aisle held waits
  outside it, as a waiter for a row does (G-34), on the node before the aisle's junction (the node joined to the
  aisle's end it enters by: a backbone node, or a node of a cross or end aisle, G-36), not on the junction and never on
  a node of the aisle; the zone is claimed with the leg onto the junction. Every node of the zone is a service node
  (G-36, W56), so no vehicle rests in an aisle. Known limits: the node before the junction need not be a two-place
  node. In SR-01 a vehicle of fleet A coming from the line waits for the aisle on the line node `L1` (capacity 1, a
  service node); the known remainder of SR-01 with shared management under random demand (3 of 50 runs that still
  deadlock in the investigation's counts) has this shape. The node before a junction can be a one-place service node,
  not only `L1` but the dock node when a dock has one area (G-34, W83). Where a row's junction is also an aisle's
  junction, a vehicle leaving the row may wait for the aisle on the row's access node and so hold the row (reasoned
  from the claim rules, not run; the same shape existed under the corridor; SR-03A and SR-04 have no such node).
  (Added by plan 4, from its legality benchmark.) A route may cross a rack aisle: in a drawn plant of the benchmark a
  vehicle on a rest move after a drop-off in staging was routed through a rack aisle towards its parking and held the
  aisle's zone, while a vehicle whose A mission into that aisle had been confirmed before waited for the zone, loaded,
  on the one-place line node; the crossing vehicle, free on its rest move, was then given the next pallet of that
  line and waited at the aisle's entrance for the line node. Under `WaitOnly` the two deadlock (the shape
  `aisle_crossing`, 2 of the 266 congested `WaitOnly` worlds of 1,000 run with `AssignAtRelease`; no deadlock in the 258 congested worlds drawn
  under `StandardTrafficPolicy`, but the two worlds were not run again under it, so the shape is not shown
  resolved there); the
  reference policies' aisle rule looks only at the aisle of the slot a mission serves and cannot keep the crossing
  out, and no rule is added for it in 0.19.0. Under shared management with four AB vehicles in a longitudinal
  warehouse its relative forms with three vehicles, two waiting on a backbone node that the aisle's occupant needs
  (3 of 30 runs of the review's `sr04-shared` family under `WaitOnly`, none under the standard policy); the same
  relative formed once in the 1,000 legality worlds run again with the area assignment drawn (seed 9961320, three B
  vehicles, `AssignAtRetrievalStart`: two on the two-place node `B:1` wait for the zone of aisle `W0`, whose holder
  waits for a place on `B:1` to leave by; the world completes under `AssignAtRelease` and under
  `StandardTrafficPolicy`). It is the same mechanism under both area assignments: seed 7340110 forms it under
  `AssignAtRelease` (a shared fleet of six; two vehicles on the two-place node `B:12` wait for the zone of aisle `W2`,
  whose holder waits for a place on `B:12` to leave by; a deadlock at 1,422.65 s) and completes under
  `AssignAtRetrievalStart` and under the standard policy; in the review's run over 300 fresh worlds (seeds 7340000 to
  7340299) forced to each policy in turn, for which `benchmarks/plant_policy_safety.py --worlds 300 --first 7340000
  --no-invariants --area-assignment NAME` is the equivalent command, `WaitOnly` deadlocked in 2 of 66 congested worlds under `AssignAtRelease` and 3 of 66 under `AssignAtRetrievalStart`, the
  standard policy in 0 of 82 under either. This
  is infrastructure, not a rule of any policy: it holds whatever the slots decide, so that a policy cannot deadlock
  two vehicles inside an aisle, and `PlantInvariants` checks that no two vehicles are on the nodes of one aisle zone.
  `WaitOnly` stays the reference traffic policy (§15, W85); it does not make the plant free of deadlock, and the
  measured rates are in "Amendments from plan 3", under G-36. Beside the zone, the reference policies keep at most one
  active mission per rack aisle (F-34's neighbourhood, W77), giving a held aisle to the oldest open request whatever
  its fleet (W78); that is a rule of those policies, not of the plant: a user's policy that queues vehicles for one
  aisle meets W71's limit (G-36) under `WaitOnly`.

## 4. Sizing

### 4.1 Rules of the sizer

- **S-01.** `size(demand, targets, base)` computes the counts the configuration does not give (`N_docks`; `N_x`
  and `N_y` together; `N_lines`; `N_A`; `N_B`; `N_C`) and an estimate of `k`, and reports every intermediate value
  and warning (S-40, S-42). Each count is given by hand or computed, separately. The geometric and process parameters
  are required in both cases. The order of computation is: demand, docks, warehouse, nominal times, lines and fleets,
  placement, then `k`.
- **S-02.** Exact arithmetic. The sizer reads every decimal input as the exact rational of its decimal text: `0.8`
  is 4/5. A `Decimal` or a decimal string is taken as written; a value read from a configuration file keeps its
  decimal token (the JSON reader parses numbers as `Decimal`); a binary float given through the Python API is read
  through its shortest round-trip text (`repr`), never as `Fraction(float)`. Sums, products and quotients are exact
  fractions. For `x = a / b` with `a ≥ 0, b > 0`: `ceil(x) = (a + b − 1) // b`, `floor(x) = a // b`. For
  `sqrt(a / b)`: the integer q with `q² × b ≤ a < (q + 1)² × b` is the floor; the ceiling is q when `q² × b = a`,
  otherwise q + 1. No epsilon, rounding to fixed digits or float decides a ceiling, a floor or a search bound.
  Integer results are compared exactly. The results are converted to the engine's time only after sizing.
- **S-03.** The formulas are nominal: they use the maximum speeds, ignore acceleration and congestion, and
  guarantee neither punctuality nor the absence of queues. A nominal utilisation of 1 does not mean no queues.
- **S-04.** Demand inputs: `Q`, the mean interarrival time `T`, `lambda_p = Q / T`, `L_min`, `deviation_min`, and
  the mean production time `t_prod = Σ_s p_s × pallet_production_time[s]`, where `p_s` is the share of pallets of
  SKU s (not its frequency of presence). When every SKU with positive share has the same production time, `t_prod`
  is that time and no shares are needed. Otherwise the shares are normalised exactly to sum 1. The built-in
  generator supplies its shares (D-33); a custom composer or generator must declare them as decimal text, or the
  user estimates them from a calibration trace that no compared policy produced, records its window and seed, and
  freezes the estimate as decimal text before sizing. Equal shares are never assumed.

### 4.2 Docks

- **S-10.** With `p = staging_areas_by_dock`:

```text
d_transverse   = staging_width / 2 + g_s        if p = 2
               = staging_width / 2              if p = 1
d_C_outbound   = L_staging / 2 + d_3 + d_transverse + truck_bed_length / 2
d_C_return     = d_C_outbound
t_cycle_C      = t_pickup_base_C + d_C_outbound / v_loaded_C + t_dropoff_base_C + d_C_return / v_unloaded_C
t_dock_nominal = Q × t_cycle_C
N_docks_auto   = ceil(t_dock_nominal / (T × dock_utilization))
```

  The estimate assumes one C vehicle available at the dock and the distances of a full truck, even when `Q < 33`.
  `d_transverse` is a declared approximation; the simulation uses the real network.
- **S-11.** `Y_docks = N_docks × (p × staging_width + (p − 1) × g_s) + (N_docks − 1) × g_d` and
  `Y_layout = max(Y_warehouse, Y_docks)`.

### 4.3 Warehouse

- **S-20.** Capacity:

```text
warehouse_coverage   = lambda_p × k
required_capacity    = ceil(warehouse_coverage / target_occupancy)
unit_module_capacity = 2 × R × n_levels
module_count         = ceil(required_capacity / unit_module_capacity)
capacity             = N_x × N_y × unit_module_capacity
```

  With `k = 0` the required capacity is zero; the warehouse is still mandatory, so `N_x` and `N_y` must then be
  given by hand. An automatic warehouse with `k = 0` is a configuration error.
- **S-21.** Search. With `l_x`, `l_y` of G-20:

```text
estimate_N_x = sqrt(module_count × (l_y / l_x) / aspect_ratio)
estimate_N_y = sqrt(module_count × aspect_ratio / (l_y / l_x))
```

  Every integer pair in `[max(1, floor(estimate_N_x) − search_radius), ceil(estimate_N_x) + search_radius]` ×
  `[max(1, floor(estimate_N_y) − search_radius), ceil(estimate_N_y) + search_radius]` is examined; radius 0 covers
  the floor and the ceiling. A pair is admissible when `N_x × N_y × unit_module_capacity ≥ required_capacity` and
  `N > n` holds in the span direction. Among the admissible pairs the sizer takes the smallest by
  `(N_x × N_y, N_x)`. If none is admissible it reports the intervals and the failure; it never widens the search.
  `aspect_ratio` only guides the estimate; the final ratio is not constrained, and `Y_docks` is not a constraint on
  the modules. `X_warehouse` and `Y_warehouse` follow from G-23.

### 4.4 Nominal times, lines and fleets

- **S-22.** Level heights and the mean height:

```text
level_height(j) = j × (pallet_height + top_clearance + beam_height),   j = 0 … n_levels − 1
h               = (pallet_height + top_clearance + beam_height) × (n_levels − 1) / 2
```

- **S-23.** Lines and fleets:

```text
d_A               = d_1 + Y_warehouse / 3 + X_warehouse / 2
t_line_occupancy  = t_prod + d_A / v_unloaded_A + t_pickup_base_A
N_lines_auto      = max(1, ceil(lambda_p × t_line_occupancy / line_utilization))
t_mission_A       = d_A / v_loaded_A + d_A / v_unloaded_A + t_pickup_base_A
                    + h / v_lift_loaded_A + h / v_descent_unloaded_A + t_dropoff_base_A
d_B               = L_staging / 2 + d_2 + Y_layout / 3 + X_warehouse / 2
t_mission_B       = d_B / v_unloaded_B + d_B / v_loaded_B + t_pickup_base_B
                    + h / v_lift_unloaded_B + h / v_descent_loaded_B + t_dropoff_base_B
t_mission_C       = t_cycle_C + (Y_layout / 3) / v_unloaded_C
N_f_auto          = ceil(lambda_p × t_mission_f / (fleet_utilization[f] × fleet_availability[f])),  f = A, B, C
```

  `d_A` is both the unloaded distance from the warehouse to a line and the loaded distance back; `d_B` likewise for
  fleet B. `t_line_occupancy` is an optimistic estimate of how long a pallet stays on its line, assuming a vehicle
  starting on average from the middle of the warehouse. `Y_layout / 3` and `Y_warehouse / 3` are declared
  approximations of the mean transverse travel; they are not exact means when the footprints differ. A and B are
  sized separately even under shared management, which then has `N_A + N_B` vehicles. The vertical terms count
  each lift and descent once, in the sequence of K-04.

### 4.5 Production lead k

- **S-30.** With `M = min(N_lines, N_A)`, `c_Q = ceil(Q / 3)` and `r_j = min(3, Q − 3 × (j − 1))`:

```text
T_production_A  = ceil(Q / M) × (t_prod + t_mission_A)
T_B_preliminary = ceil(Q / N_B) × t_mission_B
T_B             = Σ_{j = 1 … c_Q} ceil(r_j / N_B) × t_mission_B
k_reference     = T_production_A + T_B
k_estimated     = ceil(safety_factor_k × k_reference)        (whole seconds)
k               = the value given by hand if present, otherwise k_estimated
margin_k        = k − k_reference
```

  `k_reference` assumes one reference order of `Q` pallets, an available staging area, enough warehouse capacity,
  and fleets A and B separate even when they are shared. It approximates production and A transport by groups of
  `M` pallets (with a dominant SKU this overestimates parallelism; no factor removes this), starts B after the
  whole order is in the warehouse, respects the column rule (a column's drop-offs end before the next column), and
  excludes truck loading, congestion, charging and other orders. `T_B_preliminary` is reported for comparison.
  `t_mission_A` and `t_mission_B` include the unloaded travel and the pick-up.
- **S-31.** Modes. A `k` given by hand is used as given, without the safety factor and without being overwritten;
  the estimate is computed and reported, and `k < k_reference` is a warning. A `k` omitted with the warehouse given
  by hand is estimated once on the given counts and geometry.
- **S-32.** A `k` omitted with the warehouse computed is a fixed point, because the warehouse depends on `k` and
  `k_reference` on the warehouse. Starting from `k_current = k_initial`:

```text
repeat at most max_iterations_k times:
    size the computed counts with k_current; compute geometry, times and new_k = k_estimated
    record (k_current, counts, geometry, new_k)
    if new_k = k_current: accept k = new_k and stop
    if new_k was visited before, or the geometry is invalid: fail
    k_current = new_k
fail if the limit is reached
```

  A failure reports the recorded iterations and asks for `k` by hand or other parameters; nothing falls back to
  another value. Convergence is not promised.
- **S-33.** After `k` is fixed, `L_min ≥ k` is checked (D-12). A `k` above `L_min` makes the configuration invalid;
  `k` is not truncated and the distribution not changed.
- **S-34.** `k` governs only the release of production (P-01). Area assignment is a separate decision (A-10);
  increasing `k` does not bring an assignment forward.

### 4.6 Report

- **S-40.** The sizing report holds every input as decimal text, every intermediate value of §4.2 to §4.5, the
  candidates of S-21 with their capacities, the iterations of S-32, the mode of `k` (given, estimated once,
  iterated), `safety_factor_k`, `k_reference` with its components, `k_estimated`, `k` and `margin_k`, and these
  warnings: a count given by hand below its nominal estimate; `k` below `k_reference`. Errors: automatic warehouse
  with `k = 0`; no admissible warehouse pair; `k > L_min`; a failed iteration.
- **S-41.** The report also gives the nominal utilisations on the final counts, in this order: lines `lambda_p ×
  t_line_occupancy / N_lines`; fleet f `lambda_p × t_mission_f / N_f`; docks `t_dock_nominal / (T × N_docks)`; staging
  areas from the release `staging`, `(k + Q × t_cycle_C) / (T × n_staging_areas)`; staging areas from the retrieval
  start `staging_from_retrieval`, `(min(k, T_B) + Q × t_cycle_C) / (T × n_staging_areas)`, with S-30's `T_B`; rack
  aisles `aisles`, `lambda_p × (t_mission_A + t_aisle_B) / n_aisles`, where `t_aisle_B = d_B / v_unloaded_B +
  t_pickup_base_B + h / v_lift_unloaded_B + h / v_descent_loaded_B` (S-23's `t_mission_B` without its loaded travel and
  its drop-off) and `n_aisles` is the number of service aisles, one per unit module across the spans (G-20): `N_y` in a
  longitudinal warehouse, `N_x` in a transverse one. `staging` assumes that an area is held from the release of its
  order until the end of loading, as under the named policy `AssignAtRelease` (§15). `staging_from_retrieval` counts an
  area from `min(k, T_B)` before the appointment, with S-30's nominal `T_B`, until the end of loading: a lower bound of
  the time an order holds an area under an area-assignment policy that has its pallets staged by the appointment, not
  the time a named policy holds one. `AssignAtRetrievalStart` starts at its own `T_B(q)` plus its margin,
  `margin_factor × T_B(q) + margin` (§15; one more `T_B(q)` in the reference set, W103), and its `T_B(q)` takes each
  term at its largest: 394.8 s against S-30's 267.8 s in SR-01, 3278 s against 5665/3 ≈ 1888.3 s in SR-04 and 1,920.6 s
  against 995.5 s in the realistic plant of `examples/plant_realistic.py` as it now stands (1.47 to 1.93 times; with
  the reference set's margin its window is 2.95 to 3.86 times S-30's `T_B`), so under it an area is held longer than
  this value counts, by that difference and the margin. Under `AssignAtRelease` a
  `staging` of 1 or more does not mean that the areas cannot keep up: orders wait for an area in the order of their
  appointments, and an order assigned later holds its area for less, down to the time `staging_from_retrieval` counts.
  `aisles` counts an aisle as held by an A mission from its confirmation to its end and by a B mission until its pick-up
  and the descent after it, as the named missions policies keep at most one active mission per rack aisle (W77); it
  leaves out the B vehicle's way out of the aisle, the A vehicle's stay in the aisle after its mission concludes (the
  aisle is held while a vehicle is in it, until it moves off), and the moves that cross an aisle. The model itself frees
  an area at its last C pick-up (A-13). None of these values guarantees stability or the absence of backlogs.
  (`staging_from_retrieval` and `aisles` added by W107, 2026-12-11.)
- **S-42.** (Added by W99, 2026-12-10; amended by W107, 2026-12-11.) The report warns, with severity `warning`, for each
  nominal utilisation of S-41 but `staging` (`lines`, `A`, `B`, `C`, `docks`, `staging_from_retrieval`, `aisles`) that
  is at or above 0.85 (the threshold, a constant of the sizer, `UTILIZATION_WARNING_THRESHOLD`; the comparison is exact,
  so a value equal to it is warned). The warning is a `Problem` with path `utilizations.<name>` and the value as decimal
  text, and its text gives the resource, the value (also to three digits when it has no finite decimal text), the
  threshold, for `staging_from_retrieval` and `aisles` what the value assumes (S-41), and that the formulas guarantee
  neither punctuality nor the absence of queues (S-03). It is in the report's warnings after those of S-40, in the order
  of S-41; it never changes the configuration and is never an error. The threshold is below the 0.90 (docks) and 0.98
  (fleet C) of a sized plant that was late under the named policies, and it is a prompt to look at the plant, not a
  boundary between plants that queue and plants that do not. `staging` is reported and not warned (W107): it is 1 or
  more in SR-01 by design (1.246, §16.1, a functional scenario whose acceptance rests on its first order) and in the
  realistic plant of `examples/plant_realistic.py` as first written (2.2255; 2.2713 as it now stands), which the scoped review of 2026-12-11 measured under
  `AssignAtRelease`, the policy the value assumes, on seeds 101 to 505, a day each: 1 late order of 707, a yard wait of
  94 s on average; and it is below 0.85 in the plant that was measured to collapse (the same plant with `k` left to the
  sizer, 0.4565), so no threshold on it separates them. That plant's `aisles` is 2.471 (two aisles for every A and B
  mission) against 0.959 for the plant as given (seven aisles); W107's row of the design gives the table.

## 5. Demand

### 5.1 Orders and the generator contract

- **D-01.** An order has a sequence number n = 1, 2, … (its id derives from it), an issue time, a composition, an
  appointment, an arrival deviation and a deadline (design §6.5). The composition is an ordered list of
  (SKU, quantity) pairs with distinct SKUs and positive integer quantities summing to the order's quantity `q`,
  1 ≤ q ≤ 33. Its order is the order in which the batches are produced (P-02); it is never re-sorted by code,
  quantity or class. Derived values: `actual_arrival = appointment + deviation` and `release = appointment − k`.
- **D-02.** The engine accepts any order that satisfies D-01 (W9). It checks each order when it is issued: SKUs
  known and distinct, quantities positive integers, `1 ≤ q ≤ 33` (and `q = Q` for the built-in generator),
  `issue_1 > 0` and each issue strictly later than the previous one, `appointment ≥ issue + k` and
  `appointment ≥ issue − deviation` (that is, `actual_arrival ≥ issue`), each tested in floats as the generator
  computes it (W79), `deadline ≥ appointment`. A violation stops the run with a demand error that names the
  generator, the order, the output and the violated constraint (R-07); nothing is corrected, resampled, split or
  merged, and no other generator is substituted.
- **D-03.** A `DemandGenerator` is asked for the first order at the start and for the next order when the previous
  one is issued. It receives the SKU list, its own parameters and its own named random streams (R-02), and nothing
  of the simulation's state: no stock, vehicles, queues, lines, areas, docks or decisions. A new instance is made
  for every replication; its initial state depends only on the configuration and its streams. For the same
  configuration and seed it yields the same orders whatever the policies are.
- **D-04.** The built-in generator has three independent components, each with its own stream: the arrival process
  (D-10), the composition (D-20 or a user composer, D-60) and the truck times (D-11). Replacing the composer does
  not change the draws of the other two. The generator and the profile construction (D-44, D-45) draw with the
  methods of `random.Random` named in these rules, from their streams (design W53). For a seed, the orders they
  produce were measured equal across interpreters on one platform and are not guaranteed
  equal across platforms (W91). Measured on 2026-12-08, two configurations of 21 seeds of 400 orders each: on macOS arm64 byte-equal
  on CPython 3.12.8, 3.13.9, 3.14.3 and 3.15.2 and PyPy 3.12.15; on Linux (glibc 2.36, CPython 3.14.2) 3 of the 42
  streams differ from macOS, from one order on and with nothing shared afterwards. The cause is `math.log`, which
  differs in the last place between the two maths libraries (6 of 6,004 probes); one such difference flips an
  acceptance inside `gammavariate`. That is about one divergence per 5,000 orders: rare in an hour of SR-01, likely in
  an SR-04 run of 880 orders (about one run in six). A change of interpreter version is not promised either (Python
  guarantees only `random()` across versions), though no difference showed in the measurement. Identical demand across platforms comes from a demand trace
  recorded on one and replayed on the other (D-71), whose `sha256` is the identity of a demand, and identical
  profiles from the saved profiles (D-49). A published comparison names the hashes of its demand traces.

### 5.2 Arrival process and truck times

- **D-10.** With interarrival times `Δ_n` drawn from `order_interarrival_time` (stream `demand.interarrival`):
  `issue_1 = Δ_1` and `issue_n = issue_(n−1) + Δ_n`. The first order is issued after the first interarrival time,
  not at 0. The process starts with the replication, runs through the warm-up and is not restarted at `t_0`. A
  drawn interarrival time equal to zero is a demand error (D-02), not redrawn.
- **D-11.** For each order, the lead time `L` (stream `demand.lead_time`) and the deviation (stream
  `demand.deviation`) are drawn once: `appointment = issue + L`, `actual_arrival = appointment + deviation`,
  `deadline = appointment + loading_time_allowance`. The deadline stays anchored to the appointment whatever the
  actual arrival. An actual arrival equal to the issue time is allowed.
- **D-12.** Before the run, over every combination of the supports: `L_min ≥ k ≥ 0` and
  `L_min + deviation_min ≥ 0` (X-23). A failure rejects the configuration and names the distributions, their
  parameters, the lower bounds and the violated constraint. A negative deviation is an early arrival.
- **D-13.** `T` is the mean of `order_interarrival_time`: the value of a constant, the mean of an exponential,
  `(min + max) / 2` of a uniform, `shape × scale` of a gamma.

### 5.3 Composition by profiles

- **D-20.** A profile z = 1 … Z has a probability `w_z ≥ 0` (the probabilities sum to 1), an ordered support `S_z`
  of distinct SKUs (non-empty), positive weights normalised in the profile to `p_zi` (Σ_i p_zi = 1), and a
  concentration `alpha_z > 0`. Profiles may overlap and may hold a single SKU. A profile with `w_z > 0` is active;
  a SKU with positive expected share (D-30) is active.
- **D-21.** For each order: draw a profile z with probabilities `w`; if `S_z` has one SKU the order is `Q` pallets
  of it; otherwise draw `theta ~ Dirichlet(alpha_z × p_z)` over `S_z` and quantities `~ Multinomial(Q, theta)`.
  SKUs outside `S_z` get zero; SKUs in `S_z` may get zero. Zero quantities are removed without reordering.
- **D-22.** Sampling, with the stream `demand.composition` (a `random.Random`), in this order per order:
  1. `u = random()`; z is the first profile in index order with `u < Σ_{y ≤ z} w_y`; if rounding leaves u above
     the total, z is the last active profile.
  2. For each SKU i of `S_z` in order, with `a_i = alpha_z × p_zi`: `G_i = gammavariate(a_i + 1, 1)`,
     `U_i = 1 − random()`, `g_i = log(G_i) + log(U_i) / a_i`. Then
     `theta_i = exp(g_i − max_j g_j) / Σ_j exp(g_j − max_j g_j)`. Working with logarithms keeps very small
     concentrations from underflowing.
  3. With `n = Q` and `m = 1`, for each SKU i of `S_z` except the last, in order: `x_i = binomialvariate(n,
     min(1, max(0, theta_i / m)))`, `n = n − x_i`, `m = m − theta_i`; stop drawing when `n = 0`. The last SKU gets
     the remaining `n`.

  (Amended by plan 4, P4-D1, as built in `plant/profiles.py`.) The draws are the methods of the stream named here,
  `random`, `gammavariate` and `binomialvariate`, and no other; nothing re-implements them. Every sum of floats is
  `math.fsum`: the prefix sums of step 1, computed once for the generator, and the normaliser of step 2. A profile of
  one SKU gives `Q` pallets of it after the draw of step 1, with no other draw (D-21). A SKU whose `a_i` is 0 in floats
  (a weight that underflows) is drawn as the others and gets `theta_i = 0`. The probability of step 3 is 0 when `m` is
  not positive.
- **D-23.** Profiles, weights, probabilities and concentrations are scenario configuration: fixed across
  replications and through the warm-up, independent of the time, of earlier orders and of the operational state.
  Concentrations are not redrawn per order. Observed frequencies may differ from the probabilities; nothing
  compensates for that, and no order is discarded or trimmed. Sequences, time bands or seasonality need a custom
  composer or generator.

### 5.4 Summaries

- **D-30.** With the rising factorial `(x)_[Q] = Π_{j = 0 … Q−1} (x + j)`, the expected summaries of the profile
  composer are:

```text
pallet_share_s       = Σ_z w_z × p_zs                                  (p_zs = 0 for s outside S_z)
P(presence s | z)    = 1 − (alpha_z × (1 − p_zs))_[Q] / (alpha_z)_[Q]
P(mono | z)          = Σ_{s ∈ S_z} (alpha_z × p_zs)_[Q] / (alpha_z)_[Q]
P(presence s)        = Σ_z w_z × P(presence s | z)
E[quantity s | present] = Q × pallet_share_s / P(presence s)
P(mono)              = Σ_z w_z × P(mono | z)
```

  The ratios are computed as products of `(x + j) / (alpha_z + j)` or with logarithms, and `p_zs = 0` and
  `p_zs = 1` are treated exactly (presence 0 and 1). `E[pallets of s per order] = P(presence s) × E[quantity s |
  present]`. A class's aggregate share is the sum of its SKUs' shares.
- **D-31.** The generator reports, before the run, the expected pallet share, presence probability and conditional
  mean quantity per SKU, the expected share of mono-SKU orders and the shares per class; and, from the orders
  generated, the observed counterparts (pallet share, frequency of presence, mean quantity when present, mono-SKU
  share, class shares). An order is mono-SKU when all its pallets are of one SKU.
- **D-32.** A SKU with zero expected demand (absent from every active profile, even if present in a zero-probability
  profile) stays in the master data and its class; its share and presence are reported as 0 and its conditional
  mean as undefined. This is a notice and does not block the run; no demand is added for it. A SKU with positive
  expected demand that never appears in the finite trace keeps its expected values; its observed count and
  frequency are 0 and its observed conditional mean is undefined. With a custom composer that declares no
  theoretical probabilities, only the observed absence is reported: nothing is inferred about its probability.
- **D-33.** The built-in generator gives the sizer (S-04) the pallet shares of D-30 computed exactly from the
  decimal text of the saved profiles, and its `T` (D-13).

### 5.5 Automatic construction of profiles

- **D-40.** Class counts: `sku_count × code_share` per class is rounded down; the remaining SKUs go one each to the
  classes in decreasing order of the dropped fraction, ties in the order A, B, C. Computed with exact fractions.
  Example: 7 SKUs with code shares 0.2, 0.3, 0.5 give 1.4, 2.1, 3.5 and the counts A = 1, B = 2, C = 4.
- **D-41.** A class with positive pallet share and zero SKUs after rounding rejects the configuration before any
  draw; the message gives the class, the requested code and pallet shares and the counts obtained. No SKU is moved
  between classes and no share changed. The report gives the requested code shares and the effective ones after
  rounding.
- **D-42.** Target shares: for a class with share S and n > 1 SKUs ranked j = 1 … n,
  `a_j = class_share_ratio − (class_share_ratio − 1) × (j − 1) / (n − 1)` and `p_j = S × a_j / Σ a`; with n = 1 the
  SKU gets S. With ratio 1 all SKUs of a class share equally; with 2 the first has twice the share of the last. The
  SKUs of a class with share 0 stay in the master data and are inactive: they enter no support.
- **D-43.** Classes and ranks: in the master order of `skus`, the first `n_A` SKUs are class A, the next `n_B`
  class B, the rest class C; the rank within a class is the position in the master order. Ids are compared by
  this order, never lexicographically. Classes assigned here are never reassigned from expected or observed sales,
  and an A SKU need not outsell a B SKU. (Amended by plan 4, P4-D7.) In automatic mode a SKU record of `skus` that
  names a class other than the one this rule gives it is a configuration error, reported before any draw and naming
  the SKU, the class given and the class derived; nothing is reassigned.
- **D-44.** Supports, with the stream `random.Random(derive_seed(profile_seed, "demand.profiles"))`, kept across
  attempts. Before any attempt: at least one active SKU, and `active SKUs × profiles_per_sku_max ≥ profile_count`;
  otherwise the incompatibility is reported. Per attempt, for each active SKU in master order: its degree is
  `randint(min, max)` (no draw when min = max), and its profiles a uniform subset of that size drawn without
  replacement (`sample`). When every SKU has its subset, an attempt in which some profile is empty is discarded and
  the next attempt starts. After `max_profile_attempts` discarded attempts the construction fails, reporting the
  attempts; this is not a proof that no construction exists. Supports need not be distinct, need not hold two SKUs,
  and a SKU need not be excluded from any profile. `profile_count ≤ sku_count` is not required. (Amended by plan 4,
  P4-D1.) `randint` and `sample` are the methods of the stream; the population of `sample` is the profile indices 1
  to Z in increasing order (`range(1, Z + 1)`), and the subset drawn is taken in increasing index. Every problem found
  before the first draw (D-41, D-43, this rule's precondition) is reported at once.
- **D-45.** Weights: for each active SKU i in master order, its target share `p_i` is split over its profiles,
  taken in increasing index, by a symmetric Dirichlet with parameter `share_split_concentration` (normalised
  `gammavariate(share_split_concentration, 1)` draws); with one profile it takes the whole share without a draw.
  With `J_zi = p_i × a_zi`: `w_z = Σ_i J_zi` and `p_zi = J_zi / w_z`, which preserves `Σ_z w_z × p_zi = p_i`. The
  construction checks the shares (X-06), finiteness and positivity; a numerical zero fails the construction rather
  than deactivating a SKU. (Amended by plan 4, P4-D1, as built.) The draws are one
  `gammavariate(share_split_concentration, 1)` of the stream for each profile of the SKU, in increasing index,
  normalised by their `math.fsum`; `w_z` is the `math.fsum` of the profile's `J_zi` in master order. The check of
  X-06 is made on the weights of each profile and on the probabilities, each of which must sum to 1 within X-06's
  absolute and relative tolerance of 1e-12; a failure names what does not sum to 1 and its sum. Weights and
  probabilities are saved as the decimal text of their floats (S-02), with no concentration.
- **D-46.** The ordered support of a profile is its SKUs in master order. This order is the batch order of the
  orders it composes (D-01).
- **D-47.** Diagnostics, before use: the profiles; the summaries of D-30; the ranking of SKUs by expected pallet
  share with their classes; and, for every pair of non-empty classes A–B, B–C and A–C, a notice when the minimum
  share of the preceding class is not greater than the maximum of the following one (ties included). Notices are
  information, not errors, and nothing is corrected. (Amended by plan 4, as built, with M1 and M2 of its acceptance
  review.) The report computes the ranking and the notices from the exact shares of the saved profiles (D-33's
  `exact_shares`), recomputed after every edit (D-48). The ranking orders the SKUs by decreasing exact share; a share
  within X-06's tolerance (1e-12, absolute and relative) of the one ranked before it is tied with it, and each run of
  tied shares keeps master order. A notice treats two shares within that tolerance as tied. The saved weights are the
  decimal text of floats, so a tie of the construction's exact targets may be broken by a rounding in either
  direction; the tolerance keeps it a tie, and the floats of the summary never order the ranking.
- **D-48.** After construction the user may edit supports, weights, probabilities and concentrations. Each edit is
  validated, and the summaries, class shares, ranking and notices are recomputed; the report shows the deviation of
  each SKU's and class's share from its initial target, and warns for every SKU whose initial target was positive
  and whose expected share the edit made zero. Nothing is rebalanced. An edit requires a new calibration in
  simplified mode (D-50) or new summaries in advanced mode. (Amended by plan 4, P4-D3, as built.) A calibration
  belongs to the profiles and `Q` it was made for: its record carries a fingerprint, `sha256:` over `Q` and each
  profile's SKUs, weights and probability as exact decimal text, the concentrations excluded. The built-in generator
  refuses before the plant is built, naming D-48, a simplified-mode calibration whose fingerprint is not that of the
  current profiles and `Q`, whose target is not the current `mono_sku_percentage / 100`, or whose concentrations are
  not the saved ones (an edited `alpha`). Nothing is recalibrated implicitly: `prepare_demand` calibrates again.
  (Amended after plan 4's acceptance review, finding I1.) In simplified mode the fingerprint also covers the
  parameters the calibration depends on besides its target: `base_alpha_min`, `base_alpha_max`, `scale_alpha_min`,
  `scale_alpha_max`, `max_iterations_alpha` and `mono_tolerance`, each as the exact decimal text of its value, or of
  its default when it is absent. An edit of any of them makes the calibration stale. Staleness is tested through the
  fingerprint and not by computing the bases again, which would compare results of `pow` across platforms. In
  advanced mode the fingerprint covers the profiles and `Q` only, as no search runs.
- **D-49.** The scenario saves the master order, classes and ranks, the initial targets, the profile indices, the
  parameters, the seed, the number of attempts and the final profiles. Replications use the saved profiles and do
  not rebuild them. (Amended by plan 4, P4-D3, as built.) The saved values are the configuration's own fields: the
  master order is `skus`, the parameters and the seed are the composition's, the final profiles are `profiles` (each
  with its id `P1` … `PZ`, its support in master order, its weights and probability as decimal text and, once
  calibrated, its `alpha`), and the record of the construction, `construction`, holds the classes, the ranks within
  their class, the initial targets and the requested and the effective code shares (D-41) as exact text (the decimal
  when it terminates, `"0.25"`, else the ratio in lowest terms, `"1/3"`, which has no finite decimal; both read back
  exactly), each active SKU's degree, the number of attempts and `profile_seed`. (Amended after the final review,
  finding C3: first worded "as exact decimal text".) In automatic mode the built-in generator uses only
  saved profiles with their record and refuses, before the plant is built, a configuration that lacks either; it
  checks the saved profiles as validation checks manual ones, since validation reads them only in manual mode
  (X-13). `prepare_demand(config)` constructs when nothing is saved, calibrates, reports, and returns the
  configuration with the computed values marked `computed` (X-10); nothing is constructed or calibrated when a plant
  is built. (Amended after plan 4's acceptance review, finding I1.) Saved profiles belong to the parameters they were
  constructed under. The built-in generator's check and `prepare_demand` both compare the record with the current
  configuration and refuse a stale construction, naming D-49 and the parameter: `seed` against `profile_seed`;
  `requested_code_shares` against `code_shares`, as exact values; the classes against those D-40 and D-43 give the
  current master order (an edit of the SKUs or of their number); the initial targets against D-42's for the current
  `pallet_shares` and `class_share_ratio`, each class's total against its pallet share first; the number of saved
  profiles against `profile_count`; each degree against `profiles_per_sku_min` and `profiles_per_sku_max`; and
  `attempts` against `max_profile_attempts` (exactly, since a construction keeps the first attempt that succeeds).
  Not checked, since the record holds no value for them: `share_split_concentration`, and a change of the per-SKU
  bounds that keeps every recorded degree within them; both change what a new construction would draw. Given a stale
  construction, `prepare_demand` raises instead of keeping the old profiles; the user replaces `profiles`,
  `construction` and `calibration` with nothing and prepares again, which constructs anew.

### 5.6 Share of mono-SKU orders

- **D-50.** Two exclusive modes. Simplified: the user gives `mono_sku_percentage`; its value / 100 is a target
  probability for the whole mixture, not a count imposed on the sample; the generator calibrates the
  concentrations, keeping `Q`, supports, weights and probabilities. Advanced: the user gives every `alpha_z`, and
  the expected mono-SKU share is a result. For a single-SKU profile the concentration has no effect.
- **D-51.** Bases: rank the profiles by popularity `Σ_i p_zi × pallet_share_i`, descending, ties by profile index;
  the profile of rank r gets `b_r = base_alpha_min × (base_alpha_max / base_alpha_min)^((r − 1) / (Z − 1))`, and
  `b = base_alpha_min` when Z = 1. No random factor. The concentrations are `alpha_z = sigma × b_z` with one common
  scale `sigma > 0`. (Amended by plan 4, as built.) The popularity is computed exactly, from the decimal text of the
  saved weights and of the exact pallet shares of D-33, so that a tie is a tie of the exact values and float rounding
  never decides one. A concentration is saved as the decimal text of the float product `sigma × b_z` (S-02).
- **D-52.** Calibration: `P(mono)` of D-30 does not increase with `sigma`. Over
  `[scale_alpha_min, scale_alpha_max]`, if `P(mono)` at the lower end is below the target, or at the upper end
  above it, by more than `mono_tolerance`, the target is not reachable in the search interval. Otherwise bisect on
  `log sigma` (the midpoint is the geometric mean) for at most `max_iterations_alpha` steps, and accept the first
  `sigma` with `|P(mono) − target| ≤ mono_tolerance`. As `sigma → 0`, `P(mono) → 1`; as `sigma → ∞`,
  `P(mono) → Σ_z w_z Σ_i p_zi^Q`. With an active profile of more than one SKU these limits are not reached by any
  finite concentration and are never declared reached.
- **D-53.** With `Q = 1`, or with every active profile of one SKU, `P(mono) = 1` exactly: only a target of 100 % is
  admitted, no calibration runs, and each profile keeps `alpha_z = b_z` so that the configuration stays complete.
- **D-54.** An unreachable target or a search that does not converge stops before any order is generated; the
  message gives the target, the theoretical interval, the values at the ends of the search interval and the reason.
  The target is not changed. The report gives the mode, the target, the bases, the search interval, the
  iterations, the final error, the concentrations, the expected mono-SKU share and the observed one.

  (Amended by plan 4, P4-D6, as built in `plant/profiles.py`.) D-52's search evaluates `P(mono)` at the two ends of
  the search interval first, and accepts an end within `mono_tolerance` of the target, the lower end first; then it
  declares the target unreachable when the lower end's value is below it or the upper end's above it; then it
  bisects, the midpoint being `exp((log lo + log hi) / 2)`, and a value above the target moves the lower bound up.
  D-53's degenerate case admits only a `mono_sku_percentage` equal to 100 as an exact decimal. The calibration's
  record (`calibration`, D-48) holds the mode, the target, the bases, the search interval, the values at its ends,
  each step of the search as (`sigma`, `P(mono)`), `sigma`, the final error, the expected mono-SKU share and the
  fingerprint. Where no search runs, the interval is the configured (`scale_alpha_min`, `scale_alpha_max`), the ends
  are the values at the two ends where they were computed and the expected share twice where they were not, and the
  steps are empty: in advanced mode (no target, bases, `sigma` or error), in D-53's case (`sigma` absent, each
  `alpha_z = b_z`), and when an end is accepted. The observed mono-SKU share is the report's comparison with a run's
  orders (D-31), not part of the record.

### 5.7 Custom composer

- **D-60.** With `composition = custom` the user supplies a composer: it receives the SKU list, `Q`, the order's
  sequence number and issue time, its own parameters and the stream `demand.composition`, and returns an ordered
  sequence of (SKU, quantity) pairs or an ordered mapping: no duplicate SKUs, non-negative integer quantities
  summing to `Q`. Zeros are removed without reordering. An invalid output stops the run as in D-02. The class,
  profile and mono-SKU rules of §5.3 to §5.6 do not apply to it.

  (Amended by plan 4, P4-D4 and P4-D5, as built in `plant/generator.py`.) A composer is an object passed to
  `builtin_demand(composer=...)`, with `identity`, `version` and a method `compose(skus, Q, sequence, issue,
  parameters, rng)`; its identity and version must equal those of the configuration's custom record, which supplies
  its parameters, and the factory's check refuses before the plant is built a composer that is missing or not the
  record's, or one given with a composition by profiles. There is no registry of composers. A composer may declare
  `pallet_shares` as decimal text, which `demand_shares` normalises exactly and hands to the sizer (S-04). The
  generator declares `Q` as its order size, so the intake checks `q = Q` at each issue with the other checks of D-02.
  Only an entry of two items whose quantity is the integer 0 is removed (a quantity `False` is not a zero); every
  other output goes into the order unchanged and is reported by the intake at the issue, naming the generator
  `custom:<identity>@<version>`. An output that is neither a sequence of pairs nor a mapping is reported by the
  generator itself, as a demand error, when it draws the order, one interarrival before the issue. The composer
  draws only from the stream it is given, so replacing it changes no draw of the arrival process or the truck
  times (D-04).

### 5.8 Trace and visibility

- **D-70.** Every run writes the orders it issued to a demand trace, a hashed file (W9): sequence number, issue,
  ordered composition, profile index when there is one, appointment, deviation and deadline. (As built by plan 3:
  every run records its issued orders, and the file is written when the environment has an artifacts directory,
  `env.artifacts_dir`; the format and the hash are fixed in "Amendments from plan 3".) An order whose issue
  time is at or after the end of the run is not issued and not written; the times of an issued order are kept even
  when they fall after the end.
- **D-71.** A run given a demand trace issues exactly its orders at their times and calls no generator; compared
  runs use the same trace hash.
- **D-72.** Slots see an order from its issue time: composition, appointment and deadline; they see the truck's
  actual arrival only when the truck arrives. They never see the realisation of the deviation before the arrival,
  future orders, the trace, or the random streams of the demand (design §6.5). A slot may read the demand's laws
  from the configuration (`view.config`), including the deviation law of truck arrivals, and never a realisation
  before its event (W76): knowing how punctual trucks are is what a real planner knows, and with a constant deviation
  the scenario is deterministic and knowing the arrival is the scenario's nature. What a policy may read is the plant
  view's listed queries and the listed fields of the objects they return; anything else (attributes reached through
  them, the environment, the fleets' commands called outside an answer, random streams) is outside the benchmark
  (W80). Rebuilding a random stream of the run from the seed the configuration shows (`view.config.run.seed`, the
  environment's seed when the environment comes from `plant_environment(config)`) is reading a realisation before
  its event; the seed is shown with the configuration and cannot be hidden from it. The demand trace records an
  order's deviation at its issue, since replay needs it and its hash is fixed; it is the run's record, not a slot's.

## 6. Production

- **P-01.** An order becomes releasable at `release = appointment − k`. Releasable orders are served in order of
  appointment, ties by sequence number (design §6.3).
- **P-02.** Each (order, SKU) pair of a composition is one indivisible batch of the order's quantity of that SKU.
  All pallets of a batch are produced on one line, one at a time. Batch states: pending, assigned, completed. Line
  states: free, producing, awaiting pick-up. A line holds at most one batch and one finished pallet.
- **P-03.** Whenever an order becomes releasable or a line becomes free, and at the start: while some line is free
  and some releasable order has a pending batch, the first such order (P-01) gives its first pending batch in
  composition order, and the batch is assigned to a free line (P-04). Once all batches of an order are assigned,
  batches of the next releasable order are assigned without waiting for the earlier ones to finish. When every line
  is busy, pending batches wait. Assignment needs no goods, no vehicle and no staging area.
- **P-04.** The line is drawn among the free lines sorted by index, with one draw per batch from the stream
  `plant.line_choice`: `index = floor(u × n_free)` with `u = random()`. Policies that leave different lines free
  get different lines from the same seed; the demand is unaffected.
- **P-05.** When a batch is assigned, its line starts the first pallet; after `pallet_production_time` of the SKU
  the pallet is created on the line's stand and the line awaits its pick-up. At the end of the A pick-up the stand
  is free and the line starts the next pallet of the batch at once, even while the vehicle is still on the line's
  node. After the pick-up of the batch's last pallet, the batch is completed and the line is free.
- **P-06.** Production commits no pallet to a shipping order. Shipping a pallet with another order than the one
  that caused its production does not change the production plan: producing every batch satisfies every order.
- **P-07.** Production is a fixed rule (W22), applied with the physical updates of an instant, before the decision
  round (F-21). No slot changes the batch sequence.
- **P-08.** At the end of the run, production timers and batches in progress stay open; no pallet is created in
  advance.

## 7. Pallets, commitment and conservation

- **C-01.** A pallet has an id, a SKU, its creation time, its holder (a position, a vehicle or a truck), its batch,
  its warehouse entry time (the end of its A drop-off) and, once committed, its shipping order (design §5.1, W14).
- **C-02.** A position holds at most one pallet and is updated at the physical event: a pallet leaves its position
  at the end of the base pick-up and reaches its destination at the end of the base drop-off. The vehicle's node
  stays occupied until the vehicle leaves it.
- **C-03.** Pallets on a line feed fleet A only, pallets in racks fleet B only, pallets in staging fleet C only.
  There is no direct transport from a line to staging: every pallet passes through the warehouse.
- **C-04.** For order o and SKU s, `committed[o, s]` is the number of distinct pallets committed to o, and
  `residual[o, s] = requested[o, s] − committed[o, s] ≥ 0`. A pallet is committed when its B mission is confirmed.
  A committed pallet is in exactly one of: in the rack awaiting pick-up, on board towards staging, in staging, on
  board towards the truck, delivered. The states sum to `committed[o, s]`; a change of state does not count again
  and delivery does not decrement.
- **C-05.** Revoking a B mission before its start releases the pallet's commitment and the mission's reservations.
  Replacing the pallet of a B mission before its start swaps it, in one step, for an available pallet of the same
  SKU; the order's committed count does not change. Revoking a C mission releases only its reservations: the pallet
  stays committed to its order in staging and is never offered to another order.
- **C-06.** Neither production nor an A mission commits a pallet.
- **C-07.** Conservation per SKU, after every event: pallets created = on lines + in racks + on vehicles + in
  staging + in trucks, trucks that have left included (counted as delivered). A reservation never subtracts stock.
  Physical capacity, services and traffic are separate registers.

## 8. Racks and storage

- **K-01.** A rack slot is identified by its module (column, row), span, side, position in the span and level, and
  has a service node (G-33). Storage is single-depth and shared: any slot holds any SKU, one pallet at a time.
- **K-02.** Levels j = 0 … `n_levels − 1` are at `level_height(j)` (S-22). A rack of one level is allowed (W31).
- **K-03.** All slots served from one aisle node, both sides and all levels, share one exclusive service: one
  vehicle serves at a time, from the start to the end of its service. Its node stays occupied until it leaves. In the
  plant under congestion two vehicles never meet at a rack node, since an aisle admits one vehicle (G-38): the second
  waits outside the aisle in `traffic_wait`, so K-03's exclusive service and the `operational_wait` of an arriving
  vehicle (F-33) arise at a rack node only under free flow.
- **K-04.** Services in a fixed sequence, with no overlap between horizontal and vertical motion and constant
  vertical speeds (no acceleration):
  - A drop-off into a slot at height `h_j`: lift loaded `h_j / v_lift_loaded_A`, base drop-off `t_dropoff_base_A`
    (the pallet is in the slot at its end), descend unloaded `h_j / v_descent_unloaded_A`.
  - B pick-up from a slot at height `h_j`: lift unloaded `h_j / v_lift_unloaded_B`, base pick-up `t_pickup_base_B`
    (the pallet is on board at its end), descend loaded `h_j / v_descent_loaded_B`.
  - Pick-up at a line, drop-off and pick-up in staging: the base time only, at height 0.
  At level 0 the vertical times are zero. Under shared management the AB fleet's parameters apply.
- **K-05.** Slot states: free, reserved (by a confirmed A mission), occupied; an occupied slot may carry an exit
  reservation (by a confirmed B mission). A slot becomes occupied, and the pallet's warehouse entry time is set, at
  the end of the base drop-off; it becomes free at the end of the base pick-up. A reserved slot is unavailable but
  not occupied; a pallet with an exit reservation is still in stock.
- **K-06.** An A mission can be confirmed only to a free, unreserved slot. When no slot is free the pallet waits on
  its line, and the line waits with it (P-05).

## 9. Staging areas

- **A-01.** Each staging area belongs to one dock (G-27), has 33 positions in the grid of G-11 and the rows of
  G-34, and serves at most one order at a time.

### 9.1 Assignment of orders to areas

- **A-10.** The area-assignment slot decides when a received order gets an area and which free area. It needs no
  goods and no free vehicle. There is no default timing and no standard lead: any timing belongs to the policy.
- **A-11.** An order is eligible when it has been issued, is not completed and has never been assigned. An order
  is assigned at most once in a replication; assigning it again, to any area, is an invalid decision, also after
  its area is freed and before its truck leaves. An area holds one order at a time. An assignment is never
  revoked. It records its instant and a sequence number that increases over the run and orders simultaneous
  assignments.
- **A-12.** An assignment reserves only the area. It fixes the order's dock and its place in the dock's queue
  (T-02), makes the order's requirements visible to the mission slots, and resets the area's position memory
  (A-32). It selects and reserves no pallet.
- **A-13.** The area stays assigned until the last C pick-up of its order, even while empty; empty does not mean
  free. It can then be assigned to another order. The previous order keeps its area id and sequence number, and its
  link to the dock lasts until its truck leaves. A vehicle of the previous order still in the area is unaffected:
  lanes protect its way out (A-20).

### 9.2 Lanes

- **A-20.** Each row is a lane that admits one vehicle at a time (W5, design §5.6). A vehicle enters along its row
  from its fleet's side (B from the left, warehouse side; C from the right, truck side), travels to its position,
  serves it and leaves by the side it entered. There are no row changes and no lateral accesses. Up to three
  vehicles are in an area at once, one per row, of any fleets.
- **A-21.** A position holding a pallet cannot be crossed. A mission whose path inside its row would cross an
  occupied position is refused at confirmation as an invalid decision. Entering a row to pick up the pallet of a
  position, and leaving it after a drop-off, are allowed. Under the column rules of §9.3 the path of a valid B or
  C mission inside its row is always free.
- **A-22.** No vehicle waits on a row's access node or on its junction for that row (hold-back over the zone of
  G-34). A loaded B vehicle that cannot enter its row waits on the node before the row's junction, with its pallet on
  board and its mission started, in state `traffic_wait`. There are no dedicated buffers and no removal from the
  network. (Checked by plan 2's stress after every event, not guaranteed by a rule. A vehicle can wait on a junction
  for something else, for example for the next aisle node after a step aside along the aisle, and while it does it
  blocks that row's way out. When two junctions are consecutive on an aisle, the node
  before one is the other, and a vehicle waiting for row `r` stands on the way out of row `r - 1`: a geometry with a node
  between consecutive junctions avoids it. Through traffic toward a waiter on a two-way aisle can close a cycle, a
  deadlock under `WaitOnly`. Plan 3 checks the plant's geometry against both; plan 2's stress used one-way and
  two-way aisles of its own, not the backbones of G-31 and G-36. On the plant's two-lane backbones the waiter waits for the row on the node before
  the junction; once the leaver has left the access node it may stand on the junction and wait there for the connector
  between the junction and the access node until the leaver reaches the junction, which holds both (W70): a wait for the
  connector, not for the row, that ends by itself.)

### 9.3 Columns

- **A-30.** The expected positions of an order of quantity q are the first q of the sequence: columns 11, 10, …, 1,
  and in each column rows 3, 2, 1. The last column used may be partial. Each expected position records, apart from
  its occupancy, its destination mission, whether its drop-off has happened and whether its pick-up has happened.
  Each drop-off of a pallet committed to the order in its area is recorded by `order.staged`, just after the drop-off's `pallet.moved`
  and before a column it completes opens the next, and counted in the order's `staged`, which never decreases; the
  area's own count says what stands in it now. (Added on 2026-12-10, W100.)
- **A-31.** The open column for drop-offs is column 11 from the assignment; each next column of the sequence opens
  when every expected drop-off of the previous column has happened, by the order's history and not by current
  occupancy: reserved positions and pallets on the way do not count, and pallets already picked up by C do. A B
  mission, in progress or queued, may only be confirmed to the first position of the sequence, in the open column,
  that is neither used nor reserved. Several B missions may coexist in the open column. A revoked B mission
  reopens its position; the sequence is never skipped.
- **A-32.** A position used by a drop-off of the order and then emptied stays unavailable for drop-offs of that
  order, and can be crossed again. The memory of used positions is reset when the area is assigned to a new order.
- **A-33.** The current column for pick-ups is the column of the sequence nearest the truck whose expected
  pick-ups are not all done. A C mission may only pick a pallet that is in that column and has no exit
  reservation; among them the C slot chooses, in any row order. C may pick the pallets present while others of the
  column are still to arrive, and does not move on until the column is done.
- **A-34.** A B vehicle that has dropped off and has no mission must leave the area (design §6.3): the rest slot or
  the charging slot must send it out (F-13); a queued mission starts from its position and leaves by the warehouse
  side. A C vehicle with no pallet to pick, dedicated or not, waits outside the area.

## 10. Docks and trucks

- **T-01.** Each order has one truck, which arrives at `actual_arrival` and waits in the yard: a queue of unlimited
  capacity outside the network, with no geometry and no interference with vehicles. No truck is refused, leaves
  early or spends manoeuvring time.
- **T-02.** Each dock keeps a queue of (assignment sequence number, order, truck) in the order in which orders were
  assigned to its areas, independent of which order an area currently serves. An order appears in it once.
- **T-03.** Admission is a fixed rule (W22), checked when a truck arrives, when an order is assigned to an area of
  the dock and when the dock is freed. When the dock is free, only the first entry of its queue whose truck has not
  entered is considered: the truck enters if it is in the yard; if it is not, no later truck enters. Appointment,
  arrival order and progress of preparation do not change the precedence. A truck may enter with its area empty; it
  waits at the dock and is loaded while B is still dropping off.
- **T-04.** A dock holds one truck. A truck holds at most `truck_capacity` pallets and accepts only pallets of its
  order.
- **T-05.** One vehicle at a time is inside a truck, from its entry to its exit, under shared and dedicated C and
  in a run with free flow (F-33). Other C vehicles wait on the network.
- **T-06.** The truck service of a loaded C vehicle at the dock node: internal loaded travel
  `(truck_bed_length / 2) / v_loaded_C`, base drop-off `t_dropoff_base_C` (the pallet is in the truck at its end),
  internal unloaded return `(truck_bed_length / 2) / v_unloaded_C`, after which the vehicle has exited. The truck is
  one node; the internal distance is `truck_bed_length` per pallet, counted once and beside the network; lateral
  movement inside the truck is neglected. Each of the three steps begins and ends with a recorded event.
- **T-07.** When the last pallet of its order is in the truck and the vehicle has exited, the truck leaves: the
  order is complete, `loading_end` is the departure instant, and the dock is free, all at that instant, with no
  manoeuvring time. At the end of the run a truck holding all its pallets whose vehicle has not exited is not
  complete.
- **T-08.** What is recorded of the orders and the yard (W100). Orders and trucks in the yard stay plain objects,
  not entities; the plant's coordinator, the entity `coordinator` of kind `plant_coordinator`, records them in its
  state, and the events of an order's life and of its truck in the yard change that state (design W44, which had
  every order event touch no entity, amended by W100). Besides the open transport `requests` the state holds `yard`,
  the trucks waiting for a dock (T-01), each `{order, arrival}`, by arrival, then order sequence; `orders`, the open
  orders by id, each with its `state` (the furthest of `issued`, `released`, `assigned`, `in_yard`, `at_dock`),
  `appointment`, `deadline`, `release`, `quantity`, `staged` (A-30) and `loaded` so far, `area`, `dock`, `area_freed`
  (A-13), `truck_arrival` and `truck`; and the counts `completed` and `completed_late`. Each of these events changes
  that state: `order.issued`, `order.released` and `order.assigned` put the order's record; `area.freed` (A-13) puts
  it with `area_freed` true; `order.staged` (A-30) puts it with `staged` one higher; `truck.yard_arrived` (T-01) puts
  it and inserts the truck into `yard`; `truck.admitted` (T-03) puts it with its truck and removes the truck from
  `yard`; `order.loaded` follows the `pallet.moved` of each drop-off into the order's truck (T-06) and puts it with
  `loaded` one higher; `order.completed` (T-07) deletes it and sets the counts. `request.opened` and
  `request.closed` change `requests`. Only what has happened is
  recorded (W76): a truck's arrival is not in the state before the truck reaches the yard, and no event marks a
  deadline, so an open order is late when the time is past its deadline. `completed` counts the orders completed
  since the start of the run, warm-up included, and `completed_late` those of them whose `loading_end` is after their
  deadline; neither is a measure of §14: `orders_due_completed` counts the completed orders of `O_W`, whose deadline is in
  W (M-02), and `orders_completed` the orders whose `loading_end` is in W, whatever their deadline (M-15).
  Studio shows the yard, the open orders and a legend of the map's marks; a plant recorded before W100 has neither
  yard nor orders. (Added on 2026-12-10, W100.)

## 11. Fleets, missions and decisions

### 11.1 Fleets

- **F-01.** Fleet A carries pallets from line stands to rack slots, fleet B from rack slots to staging positions,
  fleet C from staging positions into trucks (design §6.2).
- **F-02.** `management_AB = separate`: fleets A and B are two fleets; a vehicle serves only its own leg.
  `shared`: A and B are one `Fleet` of one vehicle type with `N_A + N_B` vehicles, every vehicle a candidate for
  both legs, with no hidden subgroup (W29). The configuration must then give A and B the same vehicle parameters;
  `N_A` and `N_B` serve only the sizing and the initial placement. Fleet C is always a fleet of its own.
- **F-03.** `management_C = shared`: any C vehicle may serve any truck, and several may serve one truck, one inside
  at a time (T-05). `dedicated`: from its first confirmed mission for a truck, a C vehicle serves only that truck
  and no other C vehicle serves it, until the truck leaves or the vehicle is sent to charge (E-08). The plant
  applies the dedication when the mission is confirmed; the slot does not apply it.
- **F-04.** Compatibility: vehicles of fleets A and B lift; they pick up at line stands and rack slots and drop off
  in rack slots and, from the left side, in staging positions. Vehicles of fleet C do not lift; they pick up in
  staging positions from the right side and drop off in trucks. Parking areas and stations admit the fleets of
  G-35. Every vehicle carries any pallet of the scenario's format, one at a time.
- **F-05.** At the start, under separate management, fleet A is in the parking area of interface A, fleet B in that
  of B and fleet C in that of C; under shared management the first `N_A` vehicles of the AB fleet are in the
  parking area of A and the other `N_B` in that of B. The vehicles occupy their places.

### 11.2 Missions

- **F-06.** A mission moves one pallet from its position to a destination with one vehicle (design §5.3): A from a
  line stand to a rack slot; B from a rack slot to a staging position, for an order; C from a staging position into
  its order's truck. Its states are those of the design: `confirmed`, `unloaded_travel`, `picking_up`,
  `loaded_travel`, `dropping_off`, `leaving`, `concluded`, and `revoked` for a confirmed mission revoked before its
  start. `picking_up` and `dropping_off` cover the whole service of K-04, lift and descent included. For C,
  `dropping_off` covers the internal loaded travel and the drop-off in the truck and `leaving` the internal return
  (T-06). An A mission concludes after the descent, a B mission at the end of its drop-off, a C mission when the
  vehicle has exited the truck.
- **F-07.** A mission starts with the unloaded travel towards the pallet, or with the pick-up when the vehicle is
  already at the pallet's node. Confirmation, also into a queue, is not a start. The start is recorded before the
  first motion.
- **F-08.** Confirmation is one transaction (design §5.3). It checks, on the live state: the vehicle's fleet and
  compatibility (F-02, F-04) and that it is not destined to charge (F-15); that the pallet is at its position and
  available (C-03); that the destination is free and not reserved; that a route exists from the vehicle's expected
  origin to the pallet's node and from there to the destination's node, without crossing an occupied staging
  position (A-21); and the vehicle's queue (F-09). By type: A, the pallet is on a line stand and the destination a
  rack slot (K-06); B, the order is assigned to an area, `residual[o, s] > 0` for the pallet's SKU, and the
  destination is the position A-31 allows; C, the pallet is in the current column of its order (A-33), its
  order's truck is at the dock, and the dedication of F-03 allows the vehicle. It then reserves the pallet's exit,
  the destination and the place in the queue together, and for B commits the pallet (C-04). If any check fails
  nothing changes. A route that exists but is blocked by vehicles at that moment does not fail the check.
- **F-09.** A vehicle has at most one mission in progress and an ordered queue of confirmed missions, each naming
  the mission it follows. A queued mission's expected origin is its predecessor's destination node. A revocation,
  a reassignment or a charge inserted before a queued mission recomputes the expected origins and routes of the
  missions after it. A queued B mission obeys A-31 as a current one does. A queued mission starts when its
  predecessor concludes, after the charging slot has been asked (E-04). The reservations of queued missions stay
  until revoked; their pallets are not in transit.
- **F-10.** Before its start a mission may be revoked, reassigned to another vehicle, or, for B only, given another
  pallet (C-05). Each is one step over the queue, the pallet, the destination, the commitment and the expected
  origins of the following missions; if any check fails nothing changes and the decision is invalid (F-25). A
  revoked B mission's position is reopened (A-31).
- **F-11.** After its start a mission is never revoked, reassigned, given another pallet or interrupted, by charging
  or anything else, and a loaded vehicle never abandons its pallet (W8). An unloaded vehicle may give up its travel
  to the pallet when its traffic policy says so (W28): the mission returns to `confirmed` at the head of the queue
  with its pallet and destination, can be revoked or reassigned, and otherwise starts again after the positive
  retry delay of the give-up. Abandoning a travel never counts as a delivery or creates a mission.
- **F-12.** A wait leaves the mission unchanged and records its reason; it is never a completion.

### 11.3 Idle vehicles

- **F-13.** A vehicle may not stay without a started mission on a service node: a line stand node, a rack service
  node, a staging position, a row's access node or junction (G-34), a dock node, or a station node at which it is not
  charging (design §5.4, W37, W56). When it is on one, the rest slot must name a target (a parking area or a node that
  is not a service node); `stay` is invalid. This makes a B vehicle leave the area after its drop-off (A-34) and a C
  vehicle leave the dock. The rule is checked under `congestion` only, at the two points and with the exceptions of
  design §5.4; under free flow it is not checked (F-33, corrected after plan 3). The nodes of the aisle zones are
  service nodes too (G-36, G-38).
- **F-14.** A move to a parking area or out of the way does not make the vehicle busy. When a mission or a charge
  is confirmed for a vehicle on such a move, the move ends at the first node at which the vehicle can stop under its
  deceleration, the parking reservation is released, the distance, time and energy spent stay counted, and the
  mission or the charge starts from there.
- **F-15.** A vehicle travelling to a station, holding a charging request (E-07) or charging receives no new mission
  until it has left the station (design §5.4).
- **F-16.** A parking place is reserved when a move to it is confirmed, occupied on arrival and released when the
  vehicle has physically left. Available places = capacity − occupants − reservations ≥ 0. A move to a parking
  area with no free compatible place is invalid.

### 11.4 Decision round and slots

- **F-20.** The plant's slots are area assignment, storage, retrieval, missions A and B, missions C, rest, charging,
  traffic and routing (design §5.4, §6.4). The preflight lists every required slot the controller does not fill,
  and the builder raises without building if the list is not empty (W7). Required: area assignment, missions A and
  B, missions C, rest, traffic, routing; charging when the battery is active; storage and retrieval unless the
  controller declares that it does not use them (a joint controller may ignore the helper slots). There is no
  default policy; reference policies are chosen by name (§15). The management modes of F-02 and F-03 are not
  policies.
- **F-21.** The decision round runs at an instant at which a trigger was raised, after every physical update of
  that instant: completions of services and travels, pallets created, production released and batches assigned
  (P-07), trucks arrived and admitted (T-03), positions and places freed. The fixed rules that react to the state of
  the instant run once per settle pass, after the other physical updates and before any slot is asked: production
  assignment (P-03, P-04) first, then admission (T-03) (W50). The round then asks the slots that listen to a raised
  trigger in this order: area assignment, charging, missions A and B, missions C, rest; and repeats the pass while
  some slot returned a decision. Each decision is validated on the live state and applied before the next is asked
  for (W6); applying an area assignment checks the dock's admission at once (T-03). Equal conditions give equal
  runs; the order of calls is recorded.
- **F-22.** Every slot asked at the barrier receives a read-only view of the live state. It holds what a real
  control system could know: issued orders with composition, residuals and commitment states, appointment,
  deadline, area, dock and sequence number, and the actual arrival once it has happened; pallets with SKU, holder,
  commitment, reservations and warehouse entry; positions with state and history; lines and batches; areas with
  open and current columns and expected positions; docks with queues and trucks; vehicles with fleet, node, load,
  energy, mission in progress, queue with expected origins, dedication and charging request; parking areas and
  stations with capacity, occupants, reservations and requests; the network with lengths, capacities and
  occupancies; the route cost between two nodes for a vehicle; and the answers of the storage and retrieval
  slots, and the configuration with its demand laws (D-72, W76). It holds no future order, no realisation of a deviation
  before the arrival, no demand trace and no random stream of another component (D-72), and nothing outside its listed
  queries and the listed fields of what they return is a policy's to read (W80). An alternative shown in the view is not a reservation.
- **F-23.** A slot returns a decision, `None` (nothing now) or `Wait(until=t)` with t later than now (W27). After
  `None` or `Wait` it stays subscribed to its triggers.
- **F-24.** What each slot decides and what is validated:

| Slot | Triggers | Decides | Validated against |
|---|---|---|---|
| Area assignment | order issued, area freed, pallet stored in a rack, timer | assign an eligible order to a free area | A-10, A-11; no revocation, no pallet reserved, no change of dock precedence |
| Storage (helper) | asked by the missions slot through the view | a free, unreserved rack slot for a pallet on a line, or several in order | reserves nothing; chooses no vehicle; adds no capacity |
| Retrieval (helper) | asked by the missions slot through the view | an available pallet of a given SKU for a given order, or several in order | reserves nothing; chooses no area and no vehicle |
| Missions A and B | pallet ready on a line, rack slot freed, pallet stored, area assigned, column opened, vehicle free (idle, a charged vehicle leaving its station's place, mission returned after a give-up), mission revoked, vehicle leaving a staging row (W59), vehicle leaving a service aisle (`AISLE_LEFT`, W77), timer | A and B missions now or queued; revocation and reassignment of missions not started; another pallet for a B mission not started | F-08 to F-11, F-15, A-31 (no B mission to a column not open, even queued), the fleet rules of F-02 |
| Missions C | truck admitted, pallet dropped off in staging, column done, vehicle free (as for A and B), mission revoked (E-08), dedication ended, vehicle leaving a staging row (W59), timer | C missions now or queued; revocation and reassignment of missions not started | F-08 to F-11, F-15, A-33, T-05, F-03 |
| Rest | vehicle idle, parking place released, timer (the stock rest slots answer no `Wait` and listen to no timer, and listen also to `WAY_FREED`, raised for a vehicle they kept when another vehicle releases what blocks it, W68) | stay (not on a service node), or move to a parking area or a non-service node | F-13, F-16 |
| Charging | vehicle idle (at the start, after a mission with no successor, after a charge), before a queued mission starts, timer | charge now: station and level | E-04 to E-09 |
| Traffic | blocked vehicle or deadlocked group, during a travel | wait, make way, reroute, give up (unloaded only) | F-11, F-30 |
| Routing | each travel | the route | F-31 |

  Under shared management one missions slot sees A and B requests together; under separate management it sees
  both and may give each only to a vehicle of its fleet.
- **F-25.** An invalid decision is not applied: the run fails with `RunFailure(invalid_decision)` (W18), whose
  diagnosis gives the slot, the view's inputs relevant to the decision, the decision, the violated rule, the
  instant and the entities involved. It is never corrected or replaced by another policy. A request that waits for
  goods, a vehicle, a place or a route free of traffic is a normal wait, not an invalid decision.

### 11.5 Traffic, routing and free flow

- **F-30.** The traffic slot is called by the traffic controller during a travel (W26). Reference: `WaitOnly`, in
  which a blocked vehicle waits, with no rerouting and no make-way moves; `StandardTrafficPolicy` stays selectable.
  For every policy: a loaded vehicle never gives up; a give-up follows F-11; a deadlock that the policy does not
  resolve fails the run with `RunFailure(deadlock)`; a long wait is not a deadlock, and `traffic.wait_stuck` is
  counted and does not fail the run (design §5.7).
- **F-31.** The routing slot gives the route of each travel; the reference is shortest distance. A route uses
  existing arcs and compatible nodes and never crosses an occupied staging position; inside a staging row the route
  is the area's path (design §5.6). Reservations of a whole route in time are not supported.
- **F-32.** A route and the authorisation to move are separate: a route that exists may be blocked for a while, and
  the vehicle then waits in `traffic_wait` holding the resources it already has. Capacities and occupancy rules
  are the same for every compared policy (G-36).
- **F-33.** `congestion = false` selects Simulatte's `FreeFlowController`: vehicles never wait for one another in
  circulation, so node and arc capacities and lanes are not enforced and no deadlock occurs. Every rule that is not
  circulation still holds, with the one exception below: one pallet per position and no crossing of an occupied
  staging position, all reservations, the exclusive services of rack nodes and trucks (a vehicle that arrives while
  another is served waits in `operational_wait`), one truck per dock, and parking and station places. The exception is
  F-13 (corrected after plan 3; as first written this rule had none): the service-node rule belongs to a traffic
  controller that controls occupancy, and nothing of it is checked under free flow (design §5.4; the view's
  `on_service_node` is always false there). A `Stay` on a service node is then accepted, the end of the round fails no
  vehicle left on one, and the stock rest slots move a vehicle off one only when it has charged and still stands on
  its station, so a vehicle may rest in an aisle, in a row or at a dock; a policy that reads the held rows or aisles
  (F-34) then sees that row or aisle held for as long as the vehicle rests there. Raising node capacities is not a
  substitute for this mode.

## 12. Energy and charging

- **E-01.** With `battery = inactive` nothing drains, no vehicle charges and no charging slot is required.
- **E-02.** Energy is drained only by horizontal motion: `consumption_by_meter × distance`, equal loaded and
  unloaded, drained per arc by the generic layer (design §5.7). Inside a truck the distance is `truck_bed_length`
  per pallet. Waiting, services, lifting and standing consume nothing: the plant's vehicles have no idle power.
- **E-03.** A drain that would take a level below zero fails the run with `RunFailure(battery_depleted)` at that
  event. Nothing is clamped, no energy is negative, and no vehicle is moved or recharged to hide it. The diagnosis
  gives the instant, the vehicle, its mission or move, its node or arc, its level before the drain,
  `consumption_by_meter`, the distance travelled and the planned route.
- **E-04.** The charging slot is asked at two decision points: when a vehicle becomes idle (every vehicle at the
  start, after a mission with no queued successor, after a charge) and before a queued mission starts. It decides
  whether the vehicle charges now, at which station and to which level (W8). No policy interrupts a started
  mission: a level that falls during a mission does not stop it. Vehicles do no energy planning of their own and
  the simulator estimates no energy. A mission confirmed for a vehicle on a rest or make-way move (F-14) is neither:
  it starts where the move ends, with no decision point before it (read as built on 2026-12-10, W97; §15 says what
  `EnergyAware` by its name does about it).
- **E-05.** `charge(vehicle, station, until)`: the station must admit the vehicle's fleet (G-35) and be reachable,
  and `until` must lie in (current level / `E_max`, 1]. The vehicle moves to the station (purpose charging), takes
  its place on arrival, charges for `(until × E_max − E_arrival) / charging_rate` without interruption, and is then
  idle at the station (E-04, F-13). Its place is released when it has physically left the station node, even after
  reaching the level.
- **E-06.** A place is reserved when the move to it is confirmed; available places = capacity − occupants −
  reservations ≥ 0; no place exists beyond capacity.
- **E-07.** A `charge` naming a compatible, reachable station with no free place records a request in that station's
  queue, first in first out, and reserves nothing. From then the vehicle is destined to charge (F-15) and in
  `charging_wait`; it may not stay on a service node, and the rest slot is asked for it as for an idle vehicle.
  When a place of the station is released, the oldest request gets it reserved and its vehicle is sent there at
  once (F-14 ends a parking move). There is no waiting buffer at a station.
- **E-08.** When a C vehicle is sent to charge or records a request, all its C missions not started are revoked:
  their reservations are released and their pallets stay committed to their orders in staging. Its dedication
  ends; another C vehicle may take over, and the charged vehicle does not regain the dedication by itself. An A or
  B vehicle keeps its queued missions, whose expected origins are recomputed after the charge.
- **E-09.** A charge naming an incompatible or unreachable station is invalid. A vehicle that no policy sends to
  charge may deplete, which fails the run (E-03); a policy's threshold does not guarantee that a station is
  reached.

## 13. Runs, random streams, failures and replications

- **R-01.** A run starts empty: no order, pallet or truck; lines free; vehicles in their parking areas (F-05) with
  `initial_charge × E_max`.
- **R-02.** Randomness uses the environment's named streams, `env.rng(name)`, one per purpose, never one per
  pallet, batch or order: `demand.interarrival`, `demand.composition`, `demand.lead_time`, `demand.deviation`,
  `plant.line_choice`, and one stream per policy, `policy.<slot>` (for example `policy.storage`). The profile
  construction draws from `profile_seed` outside the replication (D-44). A policy never draws from a demand or
  production stream, so changing a policy changes no demand draw, and recording more or less changes no draw.
- **R-03.** A run lasts from 0 to `t_1 = warm_up + observation_duration`. Events at `t_1` are not processed and
  nothing is completed at the end.
- **R-04.** Runs that are compared share the configuration, except the policy fields declared to vary; the demand
  (the same trace hash, or the same seed and generator); the network capacities and occupancy rules; and the seed.
  Line choices and trajectories may differ between them.
- **R-05.** Records use Simulatte's events, traces and digests. The same configuration, demand trace, controller and
  seed give the same digest on every supported interpreter; subscribers change nothing (design §9). Demand drawn by
  the built-in generator is reproducible for a seed across interpreters on one platform and not guaranteed across
  platforms (D-04, design W53, W91).
- **R-06.** A run fails with a `RunFailure` of one kind: `invalid_decision` (F-25), `deadlock` (F-30),
  `battery_depleted` (E-03) or `stalled` (settling repeats without a change of state, design §5.5). A failure has one
  terminal event; repeated reports of one cause are not counted twice. Resources are left as they were. A deadlock
  diagnosis gives the instant, the vehicles and missions, their positions and loads, held and requested resources with
  their holders, and the resolution attempts with their outcomes. (As built, an open deviation of the generic layer,
  recorded by plan 3 and not fixed: the deadlock diagnosis of plan 1's `ReservationController` gives the instant, the
  vehicles, what each holds, what each still requests and the vehicles whose resolution was tried
  (`detail["victims_tried"]`); its `missions` and `positions` are empty, also for a vehicle in a mission, and it gives
  no loads and no outcome per attempt. The environment is left as it was at the failure, so the vehicles' nodes,
  missions and pallets can be read from the fleets. The diagnoses of `invalid_decision` and `battery_depleted` carry
  what F-25 and E-03 ask.)
- **R-07.** A demand error (D-02), an invalid configuration or an exception in user or library code is not a
  `RunFailure`: the replication ends in error with its context, and no policy is blamed by default.
- **R-08.** A failed replication reports its measures over `[t_0, t_stop]`, closed at the failure's instant, with the
  effective duration `t_stop − t_0` as denominator (undefined if not positive) and the planned window kept. Orders
  incomplete at `t_stop` are censored, not treated as incomplete at the horizon. It is counted apart, by kind, is
  excluded from means and intervals, and is never replaced silently. (Corrected after plan 3. As first written the
  window was `[t_0, min(t_stop, t_1))`, half-open. A failure stops the run before `t_1`, so the minimum is `t_stop`;
  and the events processed at `t_stop`, among them those that led to the failure, belong to the run, so the window is
  closed there: Simulatte's `observation_window` gives `[warm-up, now]` for a run that did not reach its horizon, and
  `[warm-up, horizon)` only for one that did (M-01). A failure at exactly `t_0` gives the window `[t_0, t_0]`: the
  events at `t_0` are in it, the counts at its end are reported and every measure with the duration as denominator is
  undefined; a failure before `t_0` gives an empty window, in which the counts of `PlantKPIs` are 0. As built (W81),
  `FleetKPIs` and `TrafficKPIs` report nothing over such a window, since it was not observed: a count of theirs is 0
  only for a window that was.)
- **R-09.** Replications run through the experiments package with the configuration as a declared input file and
  scalar parameters overriding single fields (W20). Each KPI is computed per replication first; the summary gives
  the mean, the standard deviation and the 95 % t interval over completed replications (at least two); paired
  comparisons use differences on the same demand and report how many pairs a failure removed. The report gives
  the replications planned, completed and failed by kind. Orders of one replication are not replications.

## 14. Measures

- **M-01.** Window `W = [t_0, t_1)` with `t_0 = warm_up`, `t_1 = t_0 + D`, `D = observation_duration`. Events at
  `t_0` are inside and events at `t_1` outside; the final state is the state just before `t_1`. Nothing is emptied
  or restarted at `t_0`. The part of an activity `[a, b)` inside W is `max(0, min(b, t_1) − max(a, t_0))`; an
  activity still open uses `b = t_1` for this sum only and is not declared complete. A mean over no observations is
  undefined, with sample size 0. Every KPI states its unit, its population and its size.
- **M-02.** `O_W` is the set of orders whose deadline is in W, whatever their issue time. An order is completed if
  `loading_end < t_1`. Reported: completed and incomplete counts (`PlantKPIs`' `orders_due_completed` and
  `orders_incomplete`) and the incomplete share `incomplete / |O_W|`;
  for completed orders, lateness `max(0, loading_end − deadline)` with its mean, its maximum and the late share
  (denominator: completed orders); for incomplete orders already past their deadline, the minimum delay
  `t_1 − deadline` with count, mean and maximum, kept apart and never called a final delay.
- **M-03.** Backlog at `t_1`: every issued order not completed, split into past and not past its deadline, including
  orders whose deadline is outside W.
- **M-04.** Yard wait: `entry − actual_arrival`, complete for waits that ended in W, and open waits apart with their
  clipped duration. Dock stay: `departure − entry`, complete for departures in W, open stays apart.
- **M-05.** Throughput: trucks departed in W divided by D, and pallets dropped into trucks in W divided by D; not
  limited to `O_W`.
- **M-06.** Dock utilisation: the clipped occupation of all docks divided by `N_docks × D`.
- **M-07.** Racks: mean occupancy, the integral over W of the pallets physically present divided by D; relative
  occupancy, the mean divided by the capacity; the maximum; the mean number of free slots and of slots reserved for
  drop-offs. A pallet with an exit reservation counts as present until its pick-up ends, and once only.
- **M-08.** Staging areas, per area and in aggregate: mean pallets present; the fraction of time assigned to an
  order; the fraction of time assigned and empty.
- **M-09.** Missions concluded in W, per type: duration from confirmation to conclusion and from start to
  conclusion, apart; loaded and unloaded distances; service times. Missions open at `t_1`: counts and partial
  times apart.
- **M-10.** Vehicle time in W by the exclusive states of the design (§5.7), summing to D per vehicle:
  `unloaded_travel` (also moves to parking, to a station and out of the way), `loaded_travel`, `service` (pick-up,
  drop-off, lift and descent, and in a truck service the time on the truck bed, the travel in and the travel out),
  `traffic_wait` (waiting for a traffic claim, including a lane and the retry delay after a give-up),
  `operational_wait` (a started mission waiting for a condition that is not traffic), `charging_wait` (holding a
  charging request, E-07), `charging`, `idle`. The purpose of a travel (mission, parking, charging, clearing) is an
  attribute, not a state. (Amended by W87, 2026-12-07, to what is built. As first written, the travel inside a truck
  was counted once, apart from the drop-off, in `loaded_travel` and, for the return, `unloaded_travel`. Plan 1's
  `FleetKPIs` reports the vehicle's state, which stays `service` through every phase of a truck service, so for
  `FleetKPIs` the time on the truck bed is service time and `time_loaded_travel` and `time_unloaded_travel` leave it
  out. `PlantKPIs` keeps the split by mission phase: the travel inside a truck is travel, counted apart from the
  drop-off, and `<t>_service_time_mean` leaves it out, while its distances count it as loaded and unloaded travel.
  The two measure different things, the time of a vehicle by state and the time of a mission by phase, so the service
  share of fleet C and `c_service_time_mean` differ by the bed time: in SR-01 a C mission has 8 s of service by the
  mission's split and 21.6 s in the state. The eight shares still sum to 1. The guide's KPI section states this one
  definition.)
- **M-11.** Per fleet and in total: operational occupancy, the time with a started mission (its waits included)
  divided by `N × D`; a queue of confirmed missions alone is not activity. Productive activity, the time of
  mission travel and services divided by `N × D`, without moves to parking, to stations or out of the way.
- **M-12.** Traffic and energy: number and total duration of traffic waits; `traffic.wait_stuck` events; deadlocks
  detected and resolved; number and total duration of charges; energy consumed by horizontal motion, in kWh.
- **M-13.** Standstill, at the window's end: the age of the oldest traffic wait still open, its part inside W
  (`t_1 − max(a, t_0)` for a wait open since `a`), 0 when no wait is open; and the time since the last mission
  concluded, `t_1 − max(t_0, c)` with `c` the conclusion of the last mission concluded, so W's length D when no mission
  concluded in W. After a failure the window's end is `t_stop` (R-08); over a window of length 0 both are undefined.
  A stuck wait open at the window's end is not a failure: a replication with one is read before it is averaged.
  (Added by W82, 2026-12-07.)
- **M-14.** Production lines, per line and in aggregate: the time a finished pallet stands on the line's stand waiting
  for its pick-up, from its creation on the stand (P-05) to the end of its base pick-up (the pallet moved onto the
  vehicle), its part inside W, an activity open at the window's end counted up to it (`t_stop` after a failure, R-08),
  divided by D: the fraction of time the line waits for a pick-up (a stand holds one pallet). In aggregate the mean
  of the lines' fractions, the time summed over the lines divided by `N_lines × D`. Over a window of length 0 both
  are undefined. `PlantKPIs` reports them as `<line id>:pickup_wait_share` and `pickup_wait_share`. (Added by W92,
  2026-12-08: the measure on which W88 was decided, and on which the mission policies differ in SR-04, was computed
  only by a benchmark.)
- **M-15.** Orders completed in W: the number of orders whose `loading_end` is in W, whatever their deadline or
  their issue time. It is a count of the same completions as M-05's trucks departed (an order is complete at its
  truck's departure, T-07), kept as a count and not a rate; it differs from M-02's completed orders, which are those
  of `O_W` and so count only the orders whose deadline is in W: M-15 counts an order completed in W whose deadline
  is outside W, and leaves out an order of `O_W` that completed before `t_0`. After a failure W ends at `t_stop`
  (R-08); over a window that was not observed the count is 0. `PlantKPIs` reports it as
  `orders_completed`. (Added by W101, 2026-12-10, beside M-02's completed orders, which were then named
  `orders_completed`, read as "orders completed in the run" and disagreed with a count of `plant.orders()`; W108,
  2026-12-11, gave this count that name and M-02's completed orders the name `orders_due_completed`, with no alias;
  M-02's definition is unchanged.)

## 15. Reference policies

Reference policies are chosen by name (design §6.4, W7); none is selected by default. Policies that draw use their
own stream `policy.<slot>` (R-02). Ties not resolved below are broken by the smaller index (vehicle, slot, pallet,
area, station or parking area).

| Slot | Name | Behaviour |
|---|---|---|
| Area assignment | `AssignAtRelease` | Eligible orders ordered by (appointment, sequence number); an order is assigned once `t ≥ appointment − k`, to the first free area by (dock, area) index; it answers `Wait(until=next release)` for orders not yet releasable. The use of `k` belongs to this policy, not to the model (S-34) |
| Area assignment | `AssignAtRetrievalStart(margin_factor=1)` | Eligible orders ordered by (appointment, sequence number), as `AssignAtRelease`; an order is assigned once `t ≥ start(o)`, the later of its release and the instant at which its retrieval must start, by a nominal estimate of fleet B's work with a margin of `margin_factor` times that estimate (W103), aiming to have its pallets staged by its appointment, which it does not guarantee (W96, below the table), to a free area of the dock with the least committed work, ties by (dock, area) index (W111, below the table); it answers `Wait(until=least start)` for orders not yet assignable. The reference set's area-assignment policy from W96 |
| Storage | `RandomFreeSlot` | Uniform among all free, unreserved slots |
| Storage | `RandomNearestSlot` | Uniform among the free, unreserved slots with the least nominal time from the pallet's line: route distance to the slot's node divided by `v_loaded_A`, plus `level_height / v_lift_loaded_A` |
| Retrieval | `RandomPallet` | Uniform among the available pallets of the SKU |
| Retrieval | `FifoPallet` | The available pallet of the SKU with the earliest warehouse entry |
| Retrieval | `NearestPallet`, `FarthestPallet` | The available pallet of the SKU whose node has the shortest, or the longest, route distance to the destination position |
| Missions A and B | `OldestRequestNearestVehicle` | A requests (pallets ready on lines) and B requests (assigned orders' SKUs with positive residual; destination per A-31) in one queue by the request's opening time (W78): an A request opens when its pallet is ready (`PlantView.ready_at(pallet)`), a B request, one per SKU of the order's composition with a positive residual, when its order is assigned its area (`ShippingOrder.assigned_at`); ties go to retrieval first (it feeds a truck with an appointment), then by pallet id for A (its number, `PlantView.ordinal`, never the text of the id) and by order id and position for B (the order's sequence, then the SKU's position in its composition): a stateless key read from the view, no counter (W86, replacing W78's ties by request id, since the plant has no request id). The order by appointment is not a key of the queue; it agrees with it wherever production and area assignment follow the appointments (as written first, A requests by appointment went before B requests by appointment; W78 replaced that). For the first request that can be served: the free vehicle of the right fleet nearest by route distance to the pallet, the slot from the storage slot or the pallet from the retrieval slot; a B request whose destination lies in a held row cannot be served (F-34), and a request whose rack slot lies in an aisle held for the vehicle is passed over and keeps its place (W77); within one question a request passed over for the aisle rule reserves the aisles that blocked it against every younger request (W88, below the table); one mission per answer, no queues |
| Missions C | `ByAssignmentNearestVehicle` | Trucks at docks by assignment sequence number; pallets of the current column by decreasing row, skipping those in a held row (F-34); the free C vehicle nearest by route distance, restricted by dedication; one mission per answer, no queues |
| Rest | `NearestParking` | The nearest compatible parking area by route distance with a free place |
| Charging | `ThresholdThenFull(threshold=0.20)` | At a decision point, for an idle or ready vehicle whose level is below the target, if `level / E_max ≤ threshold`: charge to 1, at the compatible station of least route cost among those whose energy the level covers, or else at the compatible station of least route cost; a full station queues the vehicle (E-07) (W54) |
| Traffic | `WaitOnly` | A blocked vehicle waits; no reroute, no make-way move |
| Routing | `ShortestDistanceRouter` | Shortest route by length (the registry name is the class name, W57) |

A free vehicle has no mission in progress and none queued, is not destined to charge, and is idle or on a move of
F-14.

(Amended by plan 4, as built in `plant/reference.py`; P4-D11 to P4-D14, W88.)

- **Distances and ties (P4-D11).** "Route distance" is a length, whatever the router. For storage and retrieval it is
  `PlantView.distance(origin, destination, loaded=)`, the shortest length over the plant's network composed with
  in-row paths, ignoring vehicles; `RandomNearestSlot`'s nominal time is that loaded distance from the pallet's
  position over `v_loaded_A` plus `level_height / v_lift_loaded_A`. For the choice of a vehicle it is
  `PlantView.route_length`, the length of the route the fleet's router gives that vehicle from where a mission that
  picks up at the origin would start (`start_node(agv, pick_up=origin)`, W69). A candidate without a route is left
  out. Two distances, in metres, or nominal times, in seconds, within 1e-9 of each other are a tie (X-06's geometric
  tolerance): a group holds the least value left and every value within 1e-9 of it.
- **Indices (P4-D12).** The "smaller index" is, for a vehicle, its position in its fleet; for a pallet, its creation
  ordinal (`PlantView.ordinal`); for a slot or a position, its order in the view's query; for an area, (dock, area).
  Never the text of an id (`AB-10` comes after `AB-9`). Plan 1's stock slots that the registry names
  (`NearestParking`, `ThresholdThenFull`, `EnergyAware`) are generic and break their ties by the text of the vehicle's
  id, so from ten vehicles in a fleet `AB-10` precedes `AB-2` there; no reference scenario has ten vehicles in a fleet.
- **Helpers.** A storage or retrieval policy answers every candidate, best first, so that a missions slot that passes
  over the first takes the next. A policy that draws (`RandomFreeSlot`, `RandomNearestSlot`, `RandomPallet`) puts the
  drawn candidate first, then the others of its group and then the rest in the order above, and draws once per
  question by X-24, from the stream `attach` gave it (`policy.storage` or `policy.retrieval`, R-02); a second
  `attach` is refused, so that one instance serves one plant (P4-D14). `FifoPallet`'s warehouse entry is the end of
  the pallet's drop-off into its rack slot, or its creation for a pallet that never entered a slot by a drop-off.
- **The order of service of `OldestRequestNearestVehicle` within a question (W88).** The queue is walked by its key
  at each question (one call of the slot's `decide`). A request passed over because of the aisle rule (W77: a
  candidate's slot or pallet in an aisle held for its vehicle, or already reserved) reserves the aisles that blocked it
  against every younger request of either kind: no slot and no pallet in a reserved aisle is given to them. A
  candidate refused for its aisle reserves that aisle also when it was refused for its row too; a request offered no
  candidate (no free vehicle, no stock, no free slot, no destination, its row held for every free vehicle) reserves
  nothing. Nothing is kept from one question to the next, so a later question of the same round starts with no
  reservation. A B request whose destination's row is held for every free B vehicle is passed over without asking
  the retrieval slot; otherwise each pallet the retrieval slot answers is offered, in its order, to its nearest free
  vehicle. The storage and retrieval slots are asked only for a request with a free vehicle, once per request and
  question. The cost in a single-aisle plant: the A vehicle leaves the aisle and parks between its missions (in
  SR-01's first order, by hand, the sixth A mission concludes at 936.8 s against 756.9 s without the reservation, the
  sixth B mission at 994.9 s against 1101.0 s).
- **The registry (P4-D13, W57).** `REFERENCE_POLICIES` names, by slot, every class of the table and also
  `EnergyAware` (charging), `StandardTrafficPolicy` (traffic), `FastestRouter` and `CongestionAwareRouter` (routing):
  eighteen names in nine slots (seventeen before W96's `AssignAtRetrievalStart`), each the class name, one per
  class. `policy(slot, name, **params)` builds one, and `plant_controller` takes a name or an object per slot and fills
  no slot it is not given (W7). `StayInPlace` is not in it (W75).
- **`AssignAtRetrievalStart` (W96).** Under `AssignAtRelease` an order holds its area from its release, so fleet B takes
  each of its pallets out of the rack as soon as it is stored there, and the stock stands in the staging areas (G7 of
  the interactive review: in a plant the sizer computed for a truckload, the racks never held more than 6 of 96
  pallets). `AssignAtRetrievalStart` gives an order its area only when its retrieval must start, by a nominal estimate
  of fleet B's work, aiming to have its pallets in the area when its truck is due, so that they wait in the rack until
  then. How much they can wait there is bounded by `k`, under any area-assignment policy (below). It draws nothing and
  listens to `AREA_ASSIGNMENT_TRIGGERS` (an order issued, an area freed, a pallet stored, its timer; F-24), as
  `AssignAtRelease` does. For an order `o` of `view.eligible()` (A-11):

```text
start(o)  = max(o.release, o.appointment − (T_B(q) + margin_factor × T_B(q) + margin)),   q = o.quantity
T_B(q)    = rounds(q) × t_B
rounds(q) = Σ_{j = 1 … ceil(q / 3)} ceil(min(3, q − 3 × (j − 1)) / N_B)
t_B       = d_empty / v_unloaded_B + d_load / v_loaded_B + t_pickup_base_B
            + h_max / v_lift_unloaded_B + h_max / v_descent_loaded_B + t_dropoff_base_B
d_load    = the largest view.distance(s, p, loaded=True), over every rack slot s and every staging position p
d_empty   = the largest view.distance(p, s, loaded=False), over every slot s and staging position p
h_max     = the largest view.level_height(s), over every rack slot s
```

  Sources: `o.release` (`appointment − k`, D-01), `o.appointment` and `o.quantity` are fields of the `ShippingOrder`s
  that `view.eligible()` returns; `N_B` is `view.config.fleets.N_B`; `v_unloaded_B`, `v_loaded_B`, `t_pickup_base_B`,
  `v_lift_unloaded_B`, `v_descent_loaded_B` and `t_dropoff_base_B` are `view.config.fleets.B.v_unloaded`, `.v_loaded`,
  `.t_pickup_base`, `.v_lift_unloaded`, `.v_descent_loaded` and `.t_dropoff_base`; the rack slots are the `positions` of
  the racks of `view.racks()`, and the staging positions those of the areas of `view.areas()` (`Holder.positions`; it is
  among the documented members of `Rack` and `StagingArea` in `docs/api/intralogistics.md`, so that W80 lists it, and
  no view query is added); `view.distance` is the length over the plant's network, ignoring
  vehicles (P4-D11), and each maximum leaves out the pairs without that route (a pair may have a loaded route and no
  unloaded one, or the reverse). If a maximum leaves out every pair, it has no value and the policy raises `ValueError`
  at the question, naming itself; the plant's generated networks join every slot to every
  staging position (G-30, checked by `test_network.py`), so it does not arise in a plant built by `build_plant`.
  `view.level_height` is the height of the slot's level (K-02). `rounds(q)` is S-30's count of B missions made one after
  another, with the order's `q` for `Q`: fleet B fills an order column by column (A-31), three rows to a column, with at
  most `N_B` missions of a column at once. `t_B` is S-23's `t_mission_B` with each term at its largest: the longest
  loaded route from a slot to a staging position, the longest unloaded route back, and the top level (K-04: a B pick-up
  lifts unloaded and descends loaded; the drop-off in staging is at height 0). Under shared management `N_B` is the part
  of the AB fleet that the sizer counts for B (S-30 sizes A and B apart too), and fleet B's parameters are fleet A's
  (F-02).

  Arithmetic: binary floats, as the view's lengths are. Each parameter is read once with `float(exact(value))`, the
  counts and `rounds(q)` are integers, and each line is evaluated as written, left to right. The network and the racks
  do not change during a run (W16), so `d_load`, `d_empty` and `h_max` are computed at the first question that needs
  them and kept (as built, `N_B` and `t_B` are kept, which are computed from them and the constant parameters), and
  `start(o)` is the same value at every question: the instant of a `Wait` compares equal to it. Every comparison is
  exact (X-05): an order is assignable when `start(o) ≤ now`. The kept values are keyed by the view that asked (a
  plant's coordinator has one `PlantView` for its run), so a plant is told apart by its view object: they are held in a
  plain dict keyed by the view object, which `View` and `PlantView` hash and compare by identity (they define no
  `__eq__` or `__hash__`); they have no `__weakref__` slot, so no weak mapping is possible, and `id(view)` is not used,
  since an id can be reused once its object is gone. The instance therefore keeps a strong reference to each plant's
  view for its own life. An instance given to a second plant computes that plant's values at its first question there
  and raises nothing. It draws nothing and keeps nothing else, so, unlike a policy that draws (P4-D14) and unlike
  `EnergyAware` built by its name (W97), which draws nothing but takes its reserve from one plant and refuses a second,
  one instance may serve several plants.

  The answer at a question: with no free area, None, and the slot is asked again when an area is freed; otherwise the
  first eligible order by (`appointment`, `sequence`) whose `start(o) ≤ now` gets a free area of the dock with the
  least committed work (W111, below), as an `AssignArea`; otherwise, with eligible orders, `Wait(until=the least start(o))`, which is later than now (F-23);
  with no eligible order, None. An order whose start passes while every area is held gets an area at the first question
  with a free area, in that order, as under `AssignAtRelease`, and its retrieval then begins after its start. `start(o)`
  is never before the release: an order whose estimate reaches back to its release or earlier
  (`T_B(q) + margin_factor × T_B(q) + margin ≥ k`, a
  short production lead) is assignable from its release, as under `AssignAtRelease`. So no order is assigned before its
  release, the earliest instant at which `AssignAtRelease` can assign it; in a run, though, an order may get its area
  earlier than in the run of the same demand under `AssignAtRelease`, since areas are freed sooner (measured by the
  review's prototype on G7's plant, 4 hours, seed 42: 4 of 15 orders assigned earlier; order 12, released at 8673.7 s,
  got its area at 10181.1 s, against 10665.7 s under `AssignAtRelease`). Since `release ≥ issue` (D-02), no order is
  assignable before it is issued.

  The margin (W103, amending W96, which had none). `margin_factor` is a dimensionless factor, default 1 (the
  reference set's, chosen by measurement, below); the order's margin is `margin_factor × T_B(q)`, so that it scales
  with the plant and the order as the estimate does, not a number of seconds tuned on one scenario. `margin` is an
  absolute term in seconds added to it, default 0, for a user who wants one (an early truck, below). The two terms
  are evaluated with the window as written, left to right: `(T_B(q) + margin_factor × T_B(q)) + margin`, so that with
  `margin_factor` 0 and `margin` 0 the start is W96's to the last bit. That order is normative: a `Wait` compares the
  start exactly, and `(1 + margin_factor) × T_B(q)`, written elsewhere for brevity, can differ from it in the last
  place. Both parameters are keyword-only (the first positional was `margin`, in seconds, before W103). Each is
  checked the same way at construction:
  a bool, or a value that is not an `int`, `float`, `Decimal` or `Fraction` (`None`, text such as `"3"`), raises
  `TypeError` before any conversion, since `float()` would accept a bool and convert text; the configuration's numbers
  are `Decimal`s, so a `Decimal` is accepted. The value is then converted once with `float(...)`, and a negative one,
  or one that is not finite as a float (an infinity, a NaN, or an `int` or `Fraction` beyond the largest float, for
  which `float()` raises `OverflowError`), raises `ValueError`, naming the policy and the parameter. Each term of `t_B` is
  an upper bound of a B mission's time in free conditions (no waits, longest routes, top level); the window `T_B(q)` is
  not an upper bound of the time an order's staging takes, since it leaves out other orders' retrievals, the aisle rule
  and the travel to the first pallet (below). The buffer that absorbs the excess is the allowance less the loading, the
  time between a punctual truck's loading and its deadline, and the margin.

  "On time" is a departure by the deadline (D-11, M-02); the start is counted back from the appointment, not from the
  deadline, for this reason. A truck enters its dock only once its order holds an area of that dock (T-02, T-03), and is
  loaded only once it is there; a slot expects it at its appointment, since it does not see the deviation before the
  arrival (D-72). In the estimate, an order staged by its appointment lets a truck that arrives then enter and be loaded
  at once: it leaves at its arrival plus its loading, the earliest that any area assignment lets it leave, and so by its
  deadline whenever its loading fits in `loading_time_allowance`. A start counted back from the deadline (the deadline
  less the loading and `T_B`) would be later, keep a punctual truck in the yard and spend the allowance there, leaving
  none for the queues and traffic that the estimate ignores. Fleet C's loading and the dock therefore do not enter
  `start(o)`. The appointment's start is the latest that does not delay a punctual truck in the estimate, and it gives
  up `loading_time_allowance` less the loading of rack time for that. The deadline's start measured worse (the review's
  prototype, SR-04, one seed, six days: 2 of 78 trucks late and a yard wait of 2800 s, against 66 s under the
  appointment's start).

  The window measured against `T_B(q)` (the review's prototype, from the assignment to the last B drop-off): SR-01 340 s
  against 394.8 s, no order of 4 staged after its appointment; SR-03A at most 211 s against 331.2 s, none of 8; SR-04
  over five days a mean of 2985 s and a maximum of 5473 s against 3278 s, 19 of 58 orders staged after their appointment
  (the latest by 2195 s), and every truck still left by its deadline, the allowance less the loading absorbing the
  excess. Measured as W96 built it (no margin, the first free area), SR-04 to `t_1` on the three seeds of AC-54 (`benchmarks/plant_load.py`, which records the
  instant at which every expected position of an order (A-30) has received its drop-off): 201 of 778, 229 of 814 and
  203 of 762 orders staged after their appointment, the latest by 3496.0, 6124.0 and 6708.5 s, against 8, 41 and 21
  (at most 941.2, 3656.9 and 4668.5 s) under `AssignAtRelease`; no truck late under either policy (`late_share` 0), the
  same orders completed (777, 814 and 762), and a mean yard wait of 81.0, 97.8 and 113.3 s against 51.5, 59.0 and
  89.4 s: with no margin about a quarter of SR-04's orders are staged after their appointment (under the reference
  set's factor 1 and the dock rule, W111's gate below). A truck is loaded while fleet B still
  stages (T-03), so an order staged late still leaves by its deadline while the loading of its last pallets fits in the
  allowance; the worst order (seed 20261131) was staged 6708.5 s after its appointment, 491.5 s before its deadline, and
  seed 20261130 ends with one order past its appointment and not staged.

  The cost where lateness is not zero (SR-04's allowance of 7200 s hides it), measured as W96 built it, with no margin
  (`margin_factor` 0, `margin` 0): lateness rises. In the
  plant of `examples/plant_user_policy.py` (SR-01 with drawn demand, three hours, the same 17 orders) the mean lateness
  is 29.4 s with `FifoPallet` and 13.0 s with `LowestLevelPallet`, against 6.6 and 8.2 s under `AssignAtRelease`; in
  the tutorial's experiment (ten replications of three hours) `lateness_mean` is 19.48, 16.89 and 16.79 s for
  `FifoPallet`, `NearestPallet` and `LowestLevelPallet`, against 11.70, 10.02 and 10.21 s; in SR-03A's survey under
  random demand, over the 197 runs paired by seed that complete an order, 2.54 s against 1.82 s (a paired difference of
  0.73 s, 95 % interval about ± 0.55 s; higher in 15 runs, lower in 2), the late share 0.019 against 0.017 (not
  distinguishable), and the B mission time 59.8 s against 53.1 s (longer in 199 of 200 runs); the scoped review's runs of
  the survey on other seeds (`--random 5160000:5160200` under each policy), paired by seed over 200 runs, did not
  reproduce the lateness: +0.13 ± 0.61 s, not distinguishable from 0 (B missions +6.2 ± 0.7 s), so a rise in SR-03A is not established. W96 kept no margin (the
  controller's ruling of the review of the build, 2026-12-10).

  The reference set's margin (W103, amending W96). Stock held in the rack until closer to the appointment is the aim,
  not lateness, so the reference set has a margin: `margin_factor × T_B(q)`, a multiple of the order's own nominal
  retrieval time, which starts each retrieval that much earlier at the cost of that much less time in the rack. The
  factor was to be chosen by measurement, from the list 0, 0.25, 0.5 and 1: over SR-01, SR-03A (AC-53's set-up), SR-04 (to
  `warm_up` + 7 days, as the reference table runs it) and the realistic plant of `examples/plant_realistic.py` (a day),
  each on five seeds, each factor against `AssignAtRelease` on the same seeds; a factor is within noise of
  `AssignAtRelease` in a scenario when the paired difference by seed (the factor's run less `AssignAtRelease`'s) of the
  late share and of the mean yard wait each has a 95 % t interval (`simulatte.statistics.paired`) that contains 0 or
  lies below it, the smallest factor of the list within noise in every scenario to be taken. Measured on 2026-12-11
  (macOS arm64, CPython 3.14.3; `benchmarks/plant_reference_table.py --area-assignments AssignAtRelease
  AssignAtRetrievalStart:F ...` and `benchmarks/plant_realistic_seeds.py --area-assignment AssignAtRetrievalStart:F`,
  seeds 5101 to 5105 in SR-01 and SR-03A and 5101 to 5110 in SR-04 and the realistic plant, with the first free area,
  at commit 1b37c81c and, for the realistic plant, 542d8150; from W111 on the same commands run the dock rule and do not
  reproduce these figures):
  SR-01 and SR-03A do not tell the factors apart (no order late and no truck waiting in the yard under any policy on
  any seed). In SR-04 the yard wait's paired difference was +34.5 s [11.1, 57.9] at factor 0, +19.5 [4.5, 34.5] at 0.25,
  +15.2 [8.2, 22.2] at 0.5 and +2.9 [-2.8, 8.6] at 1, and at 1.5, 2 and 3 the policy decided as `AssignAtRelease`
  (above, degenerate case); the rack held a mean of 46.5, 39.4, 32.3 and 18.8 pallets against 14.4. In the realistic
  plant no factor up to 3 was within noise: +118.4 s [99.7, 137.1] at 0, +69.1 [48.9, 89.3] at 1, +32.6 [11.2, 54.0] at
  3 (rack mean 737.5, 648.3 and 520.7 against 486.6). A probe of that plant (one seed, a day) found the cause not in the
  estimate (orders staged in 0.87 of `T_B(q)` on average, none after its appointment, about 2.3 orders in retrieval at
  once under either policy) but in the docks: every yard wait was a truck waiting for its dock, the late assignments
  having gone to the lowest docks (W111, below). The coordinator ruled on 2026-12-11 (W111): the reference set's factor
  is 1, the smallest within noise in SR-04 with the first free area, which keeps a rack-stock gain there, with the dock
  rule below; the factors below 1 were not measured with the dock rule.

  The area of the dock with the least committed work (W111, amending W96, which took the first free area by (dock,
  area) as `AssignAtRelease` does). At an answer, the order gets the first area by (dock, area) of `view.free_areas()`
  whose dock `view.dock_of(area)` has the least committed work: the number of orders of `view.orders()` (issued, not
  completed, so not departed) whose `dock` is that dock, which counts every order assigned to the dock's areas and not
  departed, those whose truck waits in the yard for the dock among them; ties by dock order and then area order. It is
  what a dock scheduler does: the next order goes to the least loaded dock. A dock with no free area is not a
  candidate, so the answer is legal by construction (a free area, an eligible order). The reason (measured, below):
  under first-free, a policy that assigns late, when many areas are free, gives order after order to the lowest dock,
  whose trucks then queue at it (T-03: one truck at a dock) while other docks stand empty. `AssignAtRelease` keeps the
  first free area by (dock, area), by ruling (the hand-derived chronology of SR-01 and the pinned runs fix it). It
  assigns at the release, when the areas are scarcer, and how evenly that spreads its orders depends on the plant: in
  the realistic plant on one seed (a day) it gave 20, 20, 19, 19, 21 and 20 trucks to its six docks, against 31, 27,
  23, 21, 12 and 6 under `AssignAtRetrievalStart` with first-free and `margin_factor` 1 (every yard wait in that window
  a truck waiting for its dock, none an order waiting for an area); in SR-04 it is uneven, the areas of dock 0 assigned
  0.717 and 0.609 of the window against 0.476 and 0.302 for dock 1's (means over seeds 5101 to 5110; 0.728 and 0.626
  against 0.491 and 0.344 over 5211 to 5220), and it pays for that in yard wait: under the dock rule the policy's
  shares are 0.678 and 0.436 against 0.582 and 0.263, and its yard wait is 28.7 s shorter than `AssignAtRelease`'s,
  where with first-free at the same factor it was 2.9 s longer (below and above). In a plant of one dock (SR-01) the rule is first-free; SR-03A has two
  docks of one area each and SR-04 two docks of two areas each.
  Measured with the dock rule at factor 1, the reference set's policy by its name, against `AssignAtRelease` on the same
  seeds (2026-12-11, macOS arm64, CPython 3.14.3; the commands above; paired difference of the policy less
  `AssignAtRelease`, 95 % t interval; rack stock the mean of the runs' time-weighted means and the largest maximum):

  | Scenario, seeds | Late, `AssignAtRelease` / policy | Yard wait mean (s) | Yard wait difference (s) | Rack mean / max | Line's wait |
  |---|---|---|---|---|---|
  | SR-04, 5101 to 5110 (choice) | 0 / 0 of 1,615 due | 70.7 / 42.0 | −28.7 [−43.2, −14.3] | 14.4 / 219 against 18.8 / 219 | 0.119 / 0.120 |
  | SR-04, 5211 to 5220 (confirmation) | 1 / 1 of 1,701 due (seed 5211) | 105.8 / 71.4 | −34.3 [−47.0, −21.7] | 17.3 / 252 against 21.7 / 250 | 0.127 / 0.128 |
  | Realistic, 5101 to 5110 (choice) | 0 / 0 of 1,241 due | 54.7 / 41.7 | −12.9 [−32.9, 7.1] | 486.6 / 821 against 647.0 / 904 | 0.358 / 0.388 |
  | Realistic, 5211 to 5220 (confirmation) | 0 / 0 of 1,195 due | 57.3 / 24.8 | −32.5 [−43.9, −21.1] | 435.5 / 820 against 610.3 / 891 | 0.329 / 0.359 |

  SR-01 and SR-03A (seeds 5101 to 5105 and 5211 to 5215): no order late and no yard wait under either policy; rack mean
  3.6 against 1.6 (SR-01) and 11.2 against 9.7 (SR-03A). The late share is the same as `AssignAtRelease`'s in every
  scenario and the yard wait is shorter in SR-04 and in the realistic plant (within noise on the realistic plant's
  choice seeds, below 0 on its confirmation seeds), so the rule is accepted (W111). The rack holds more under the policy
  (on average 31 % and 25 % more in SR-04's two sets of seeds, 33 % and 40 % more in the realistic plant's), and the lines wait a little longer
  for a pick-up in the realistic plant (0.03 of the window). W85's gate under the final policy (the reference set by
  name, 2026-12-11, same platform): SR-03A's survey (`benchmarks/plant_deadlock_survey.py --seeds 20261129
  9960200:9960400` and `--random 9960400:9960600`) failed 0 of 201 runs at constant demand and 0 of 200 under random
  demand; one random run (seed 9960483) ends with a stuck wait and a wait open for 12.6 s, a mission having concluded
  0.8 s before the end, which the guide's filter lists and which is not a standstill. SR-04 to `t_1`
  (`benchmarks/plant_load.py --seeds 20261129 20261130 20261131`) ran to the end on the three seeds with no failure, no
  deadlock and no stuck wait (with no margin there were 3 on the first seed); 777, 814 and 762 orders completed, none
  late; 8, 42 and 22 orders staged after their appointment (at most 859.3, 3658.6 and 4570.3 s), against 8, 41 and 21
  under `AssignAtRelease` and 201, 229 and 203 with no margin; a mean yard wait of 37.0, 32.5 and 48.9 s against 51.5,
  59.0 and 89.4 s; rack occupancy mean 18.2, 19.2 and 19.3 and maximum 123, 138 and 173 pallets, against 13.7, 14.7
  and 15.2 and 119, 134 and 166. The gate holds.

  What the estimate ignores: a B vehicle's travel to its first pallet (from a parking area or from other work);
  acceleration and deceleration (S-03); the B missions of other orders; the A missions, which under shared management
  take the same vehicles and under either management hold a rack aisle against B (W77, W78: in SR-01's single aisle,
  storage and retrieval take turns); traffic waits, and the reference policies' rules of one active mission per staging
  row and per rack aisle (F-34, W77), under which B missions whose pallets share an aisle are made one after another;
  pallets not yet produced or stored at the start; a dock held by an earlier truck of its queue; charging; and the
  deviation. A truck that arrives before its order's assignment waits in the yard until it, and one that arrives after
  it can enter and be loaded while B still stages (T-03); for a deviation law whose lower bound (X-23) is negative, a
  `margin` of minus that bound covers early trucks in the estimate.

  What it guarantees: no order gets its area before its release, and an order gets it at its start when an area is free
  then and no order before it by (`appointment`, `sequence`) takes it. What it does not: punctuality (S-03; the queues,
  traffic and production above), that the order is staged by its appointment (the window above), nor that the order's
  pallets are in the rack at its start. The stock waits in the rack: each order's pallets from their storage until
  `start(o)`, at most `k − (1 + margin_factor) × T_B(q) − margin` after the release (`(1 + margin_factor) × T_B(q)` is
  the same quantity as `T_B(q) + margin_factor × T_B(q)` up to rounding; the start is evaluated in the latter order): about the production lead less the retrieval window, not
  the order's lead time `L`. Production is released at `appointment − k` (P-01), so no area-assignment policy holds more
  stock than `k` allows. With the sizer's default `safety_factor_k` of 1, `k` is about `T_production_A` plus S-30's
  nominal `T_B` (`k_reference`); `T_B(q)` takes each term at its largest where S-30 takes nominal means, so it is at
  least S-30's `T_B` for `q = Q`, and `k − T_B(q)` is at most about the time of the order's production and A transport.
  In a plant sized at the default the rack therefore holds little under either policy; a larger `k` (`safety_factor_k`,
  or `k` given, bounded by `L_min`, S-33) is what lets the rack hold stock. Measured by the review's prototype on one
  seed (rack occupancy, maximum and mean in pallets, `AssignAtRelease` against `AssignAtRetrievalStart`): G7's plant 6
  and 1.4 against 17 and 3.9; SR-04 84 and 8.4 against 151 and 27.2; SR-01 6 and 1.6 against 12 and 6.7. Measured again
  as W96 built it (no margin, the first free area): G7's plant, seed 42, 4 hours, 6 and 1.41 against 17 and 3.91 (2 hours, the test's run: 6 and 1.39 against 17
  and 5.25), with `late_share` 0.636 under both; SR-04 to `t_1`, seeds 20261129 to 20261131, 119, 134 and 166 and 13.7,
  14.7 and 15.2 against 177, 200 and 227 and 45.6, 47.2 and 45.8; the plant of `examples/plant_user_policy.py` (SR-01
  with drawn demand, three hours, `FifoPallet`) a mean of 6.8 against 10.9. Under the reference set's factor 1 and the
  dock rule (W103, W111) the figures are those of the reference table and of W111's measurement below. Degenerate case:
  SR-04 as given has `k` = 7200 s (§16.4), so with the reference set's factor 1 its start is `2 × T_B(33)` = 6556 s
  before the appointment (3278 s with no margin); a factor of 1.5 or more reaches back past `k` (`2.5 × 3278` = 8195 s),
  and the policy then decides as `AssignAtRelease` but for the dock rule (measured: SR-04 on ten seeds at factors 1.5, 2
  and 3 gave `AssignAtRelease`'s figures run for run, with the first free area). The same plant with `k` left to the
  sizer has `k` = 3202 s (S-30's `k_reference` 3201.3 s at `safety_factor_k` 1), and there `T_B(33)` = 3278 s alone
  exceeds `k`, `start(o)` is the release of every order and the policy decides as `AssignAtRelease`, the dock rule
  aside. SR-01 and SR-03A (`k` 1200 s, `T_B` 394.8 and 331.2 s, `2 × T_B` 789.6 and 662.4 s) are not degenerate. The racks hold more and the areas are held for less time than under `AssignAtRelease`; the
  sizer's coverage `lambda_p × k` (S-20) counts a pallet in the rack for up to `k`, and S-41's staging utilisation
  `staging`, which assumes `AssignAtRelease`, overstates the time an area is held under this policy
  (`staging_from_retrieval` counts it from the start, W107). B retrieves from a fuller
  rack, so the rack aisles see more traffic, which is why W85's gate is measured again under it. Dock precedence follows
  the assignments (T-02): with orders of one quantity (the built-in generator's `q = Q`, D-02) `start(o)` follows the
  appointments; with different quantities, which only a custom composer, generator or trace gives, a larger order due
  later can get its area before a smaller one due earlier, and at a dock they share the earlier-due truck then waits in
  the yard until the later-due truck has been loaded and has left (T-03).

  Worked values, with the lengths measured on the built networks with `view.distance`. SR-01 (`q` 6, `N_B` 1, one
  aisle): `d_load` = `d_empty` = 25.5 m (from the aisle's first service node, x = 5.6, to a position of column 11 in an
  outer row: 7.8 m along the aisle, 2.4 m along backbone B and 15.3 m into the row), `h_max` = 1.7 m; `t_B` = 25.5 +
  25.5 + 4 + 3.4 + 3.4 + 4 = 65.8 s; `rounds(6)` = 6; `T_B` = 394.8 s (394.79999999999995 in floats). With the
  reference set's `margin_factor` 1 (W103) the window is `T_B + 1 × T_B + 0` = 789.6 s (789.5999999999999 in floats):
  order 1 (appointment 1800 s, release 600 s) has its start at 1010.4 s (1010.4000000000001 in floats), against 600 s
  under `AssignAtRelease`, and orders 2 to 4 at 1610.4, 2210.4 and 2810.4 s. With `margin_factor` 0 (W96 as first
  built) the starts are 1405.2, 2005.2, 2605.2 and 3205.2 s. SR-03A (`q` 6, `N_B` 2): 34.0 m, 1.7 m, `t_B` = 82.8 s, `rounds(6)` = 4, `T_B` =
  331.2 s (82.80000000000001 and 331.20000000000005 in floats). SR-04 (`q` 33, `N_B` 2): 60.3 m, 5.1 m, `t_B` = 149.0 s,
  `rounds(33)` = 22, `T_B` = 3278 s (the lengths 60.300000000000004 in floats, `t_B` and `T_B` 149.0 and 3278.0
  exactly): with `margin_factor` 1 an order's start is 6556 s before its appointment (3278 s with `margin_factor` 0),
  against its release 7200 s (`k`) before it under `AssignAtRelease`.

  The registry and the reference set: `REFERENCE_POLICIES` names it in the area-assignment slot, and
  `policy("area_assignment", "AssignAtRetrievalStart", margin=...)` builds one with a margin. It is the reference set's
  area-assignment policy: the guide, the tutorial, the realistic example (W94) and the reference table (W93), which
  shows the scenarios under both policies, name it. `AssignAtRelease` stays a named policy. The scenarios of §16 keep
  the policies they list (SR-01's include `AssignAtRelease`), and SR-01's chronology derived by hand (AC-55) and the
  pinned regressions of SR-01 to SR-04 name `AssignAtRelease` explicitly, so that no oracle derived by hand is set to a
  run. W85's gate is measured again under `AssignAtRetrievalStart`: SR-03A's survey with no failure of a shape other
  than W71's first residual and a rate of at most 5 %, and SR-04 to its horizon; if it does not hold, the building stops
  with the evidence. (Worded on 2026-12-10, W96, before it is built.) As built and measured on 2026-12-10, on one
  platform (macOS arm64, CPython 3.14.3): SR-03A's survey under `AssignAtRetrievalStart` failed 0 of 201 runs at
  constant demand (`--seeds 20261129 9960200:9960400`) and 0 of 200 under random demand (`--random 9960400:9960600`),
  none standing still; under `AssignAtRelease` on the same commit 0 of 201 and 0 of 200, one run under random demand
  (seed 9960534) labelled as standing still by the survey's rule as first written, a lull that W82 as amended does not
  count; SR-04 to `t_1`, three
  seeds, ran to the end with no failure under both. The gate held, with no margin and the first free area (it is
  measured again under the final policy, W111, above). SR-04 under that first build has stuck
  waits where `AssignAtRelease` has none (3 on seed 20261129 to `t_1`; 1 on seed 20261129 and 3 on seed 20261131 in the
  reference table's runs of 7 days); the runs completed and none was open at the end. The reference table (W93) was
  regenerated with both policies and shows them side by side. The legality benchmark's 1,000 worlds, run again with the
  area assignment drawn (macOS arm64, CPython 3.14), had 4 `WaitOnly` deadlocks in the 456 worlds that draw
  `AssignAtRetrievalStart` (no margin, the first free area: W96 as first built) against 1 in the 544 that draw `AssignAtRelease`, none under `StandardTrafficPolicy` and no
  illegal run; one of the four is the `aisle_crossing` mechanism at a two-place node, with three vehicles (seed 9961320, described with
  G-38; the same shape deadlocks under `AssignAtRelease` in seed 7340110), a count and not a rate.
- **`EnergyAware` by its name (W97).** The missions slots give a mission to a free vehicle (F-14), and a vehicle on a
  rest or make-way move is free: its mission starts where the move ends with no decision point of the charging slot
  (E-04), so `EnergyAware`'s ready rule never sees it, nor the rest move that follows every mission. With the class's
  default reserve of 0 a vehicle can end mission after mission just above its way to a station until it cannot reach
  one (G10 of the interactive review: `battery_depleted` at 2750.7 s, the vehicle sent to charge from a staging row).
  So `policy("charging", "EnergyAware")` with no `reserve`, and the name given to `plant_controller`, build an
  `EnergyAware` whose reserve `build_plant` sets to the energy of `4 × (D + 2 × W) + truck_bed_length` metres over
  `E_max`, checked before the build and taken once the plant is built. Between two decision points a vehicle makes at
  most four travels: the rest of a rest or make-way move, a mission's unloaded and loaded travels and the way from its
  destination to a station; and a C vehicle travels the bed inside a truck (E-02). The fleet layer composes a travel
  (`lane_route`) from the way out of the row the vehicle stands in, by the side it entered, a route outside the rows
  that avoids every other row's nodes, and the way into the row of its destination by its approach. W is the longest
  way between a row's junction and the position farthest from it (the access node's arc to the junction and the
  in-row path; 15.3 m in the reference plants), D the longest of the shortest routes between two nodes outside the
  rows over the network without the rows' nodes (pairs that no such route joins, such as the C side and the A and B
  sides, joined only through the rows, are no travel's). With `ShortestDistanceRouter` the route outside the rows is
  the shortest such route, so no travel is longer than D + 2 × W, and a vehicle the slot leaves uncharged still
  reaches a station from the next decision point. `test_charging.py::test_w97_no_travel_is_longer_than_the_bound`
  composes every travel between the nodes outside the rows and the farthest positions of every row and side on the
  networks of SR-01 to SR-04 and G10 and finds none longer. In SR-02 D is 30.5 m and the reserve 0.0258 of 1 kWh.
  What it guarantees: no battery empties on the routes of `ShortestDistanceRouter` travelled as planned, which
  `WaitOnly` does. What it does not: a longer route (another router, a reroute or a give-up of
  `StandardTrafficPolicy`, a make-way move during a mission's retry delay), a vehicle moved off a service node while
  its request waits at a full station (E-07), and a battery too small for one mission (E-09). A large reserve keeps
  the batteries by sending vehicles to charge often, and their traffic to and from the stations meets W84's swap under
  `WaitOnly`. A reserve not below the policy's `until` cannot keep the bound (a vehicle charged to `until` would need
  another charge), and `build_plant` refuses it with `ValueError`, building nothing: an error of the set-up, not a
  result; with an inactive battery the reserve is 0. One instance serves one plant, as for a policy that draws: a
  second `build_plant` raises `RuntimeError` before it builds anything. With a `reserve` given, `policy` builds the
  class itself, unchanged; the object `EnergyAware()` keeps the reserve of 0 and is as unsafe in a plant as G10
  showed. (Added on 2026-12-10, W97.)

- **F-34.** Rows and the reference mission policies (W59). A staging row is held, for a vehicle v, while another
  mission that is confirmed and not concluded has its staging-side position in the row (the destination of a B
  mission, the origin of a C mission), or while a vehicle other than v stands on one of the row's nodes (G-34: its
  access nodes and positions), as a B vehicle does between the end of its drop-off, which concludes its mission, and
  its exit. `OldestRequestNearestVehicle`, under separate and shared management, and `ByAssignmentNearestVehicle`
  never assign v a mission whose staging-side position lies in a row held for v. At most one active mission is
  therefore in a row at a time, whichever side it enters by, and no vehicle of these policies waits for a row
  (A-22); with three rows per column up to three vehicles still work in one area at once (A-20). A B request whose
  destination (A-31) lies in a held row cannot be served and the policy passes to the next request; the C policy
  passes to the next pallet of the current column (A-33). When every row it could use is held, the policy answers
  None and is asked again on the triggers that free a row, to which both mission slots listen (F-24): a mission
  revoked (`MISSION_REVOKED`), a mission concluded, which leaves its vehicle idle (`VEHICLE_IDLE`), and a vehicle
  leaving a row by one of its access nodes (`ROW_LEFT`). The view answers `row_of(position)` (the row's lane zone),
  `vehicle_row(v)` and `held_rows(v)`, a vehicle counting as in a row by the node its motion goes to while it moves,
  so that it is out of the row at the instant of `ROW_LEFT` (W83). Both reference mission policies keep the rule,
  `ByAssignmentNearestVehicle` for fleet C as `OldestRequestNearestVehicle` for fleet B: without it two C vehicles can
  deadlock at a dock that has one area (G-34, W83). F-34 is a rule of the reference policies, not a fixed rule
  of the plant: the plant does not check it, a user policy may send several vehicles to one row, and a deadlock that
  follows (G-36) is a result about that policy. W72's second half, in force as W77, adds a second rule of the same
  kind for rack aisles: the reference policies keep at most one active mission per rack aisle (a mission whose pick-up
  or drop-off is a slot of that aisle). An aisle is held for a vehicle while another vehicle is in it (by the node its
  motion goes to) or another vehicle's confirmed mission has its rack service still to do there (an A mission until
  concluded, a B mission until its pallet is picked up); a request whose slot lies in a held aisle is passed over, and
  the policy is asked again when a vehicle leaves an aisle (`AISLE_LEFT`, which the missions A and B slot listens to,
  F-24). A held aisle is given to the oldest open request whatever its fleet, A storage and B retrieval in one queue
  by the request's opening time (W78), ties to retrieval first, then by pallet id for A and by order id and position for
  B, a stateless key read from the view (W86): serving A first starves retrieval in a single-aisle plant.
  Like F-34 it is a rule of the reference policies and not a check of the plant: a user's policy that queues vehicles
  for one aisle meets W71's limit (G-36) under `WaitOnly`. (Amended by plan 4, P4-D16 and the rulings of its Task 56,
  as built.) The rows release at different instants: a B mission holds its row until it concludes at the end of its
  drop-off and its vehicle then until it departs (`ROW_LEFT`); a C mission holds its row through its loaded travel
  until it concludes at the truck. The reference policies queue no mission, so a C conclusion leaves its vehicle idle
  and raises `VEHICLE_IDLE`, at which the freed row is asked about (with a queued follower it would raise
  `VEHICLE_READY`, which neither mission slot listens to); no rule relies on `ROW_LEFT` to free a C row. An aisle is
  freed for B at the mission's pick-up and by its vehicle at its departure (`AISLE_LEFT`). "No vehicle of these
  policies waits for a row" is read as: no vehicle waits while another holds the row's zone, or behind a vehicle whose
  earlier pending claim on the zone gates it. A lane zone is claimed with the leg onto its junction (G-34), so a
  vehicle that waits for the junction's capacity names the zone in its wait, the zone free and asked for by no one
  before; that is a wait for the junction, not for the row. Likewise a deadlock bears on F-34 only when a vehicle of
  its cycle holds a lane zone, not when a waiter's request merely names the row it is about to enter. The aisle rule
  looks at the aisle of the slot a mission serves, not at the aisles a route crosses; a rest move routed through a
  rack aisle can meet a waiter for that aisle on a one-place line node (G-38's known limits).

A `Stay` for a vehicle on a service node is invalid (F-13). The stock rest policy `StayInPlace` of the design is not
among the plant's named rest policies in 0.19.0 (W75). Every plant mission ends on a service node (a rack's aisle
node, a staging position, a dock node), where a `Stay` is invalid under a traffic controller that controls occupancy
(`stay_on_service_node`). Under `congestion` the stock slot does not answer `Stay` there: it sends the vehicle to the
node of the standard search (design §5.4), a parking area of its fleet when one has a place. So under congestion it
never stays in place: it behaves as a parking policy, whose choice of area can differ from `NearestParking`'s. Under
free flow the rule is not checked (F-33, design §5.4) and the slot does stay in place: it leaves vehicles on service
nodes, which with the aisle rule of the reference policies (F-34's neighbourhood, W77) stops retrieval. In neither
mode does it do what a reference rest policy of its name should. It does not fail the run; a rest slot that answers
`Stay` on a service node under congestion does. The generic slot stays in the library and a user may pass it.
(Corrected after plan 3: as first written under W75, this note said that `StayInPlace` is invalid in the plant
whenever a vehicle is on a service node and fails by construction. The decision of W75 stands; its reason is the one
given here.) `StandardTrafficPolicy` and `EnergyAware` (design §5.4) may be chosen too.

## 16. Reference scenarios

The scenarios are test data, not defaults and not a real plant. Their coordinates and numbers are oracles for the
one parametric builder and sizer: no network or value is entered by hand or selected by scenario name. Fractions
are exact; decimals with "…" are for reading only.

The configurations are public (W98): `simulatte.intralogistics.plant` exports `sr01_config()`, `sr02_config()`,
`sr03a_config()`, `sr03b_config()` and `sr04_config()`, each returning the `PlantConfig` of its scenario with every count
given, and `FixedComposer`, the composer of their custom composition (identity `fixed`, version `1`; its `record(*pairs)`
writes the record). The plant's tests import them from there. A configuration names no policy: the policies of §16.1
and the charging policy of §16.2 are chosen when the plant is built. (Added on 2026-12-10, W98.)

### 16.1 SR-01: functional scenario

| Group | Values |
|---|---|
| Run | seed 20261129; one replication; `warm_up` 0 s; `observation_duration` 3600 s |
| Demand | SKUs S1, S2 in this order; `Q` = 6; custom composer that always returns [(S1, 4), (S2, 2)]; no classes |
| Order times | interarrival constant 600 s; lead time constant 1200 s; deviation constant 0 s; `loading_time_allowance` 600 s; `k` = 1200 s given; `safety_factor_k` 1 |
| Production | `pallet_production_time` 5 s for both SKUs; `N_lines` = 1 |
| Counts | `N_docks` = 1; `staging_areas_by_dock` = 2; `N_A` = `N_B` = `N_C` = 1; `management_AB` separate; `management_C` shared |
| Warehouse | longitudinal; `N_x` = 2, `N_y` = 1; `rack_span_positions` 3; `n_levels` 2; `n_cross_aisles` 0 |
| Pallet and rack | pallet 0.8 × 1.2 × 1.5 m; `pallet_front` 0.8 m (depth 1.2 m); `upright_thickness` 0.1 m; `beam_height` 0.1 m; the four clearances 0.1 m |
| Aisles and interfaces | `aisle_clear_width` 3 m; `l_cross_aisles` 6 m (unused); `d_1` = `d_2` = `d_3` = 5 m; `g_s` = `g_d` = 0.8 m; orthogonal |
| Nominal parameters (sizing check) | all utilisations and availabilities 1; `target_occupancy` 0.8; `aspect_ratio` 0.5; `search_radius` 0 |
| Vehicles, all fleets | `v_loaded` = `v_unloaded` = 1 m/s; `acceleration` = `deceleration` = 0.5 m/s²; `t_pickup_base` = `t_dropoff_base` = 4 s; `vehicle_length` = `min_gap` = 0 |
| Vertical, fleets A and B | the four lift and descent speeds 0.5 m/s |
| Energy | inactive |
| Network | `congestion` true; `node_capacity` 1; parking areas and stations with 1 place each |
| Policies | `AssignAtRelease`, `RandomNearestSlot`, `FifoPallet`, `OldestRequestNearestVehicle`, `ByAssignmentNearestVehicle`, `NearestParking`, `WaitOnly`, `ShortestDistanceRouter` |

**Demand.** Orders are issued at 600, 1200, 1800, 2400 and 3000 s; none at 3600 s, which is the end of the run.
Appointments 1800, 2400, 3000, 3600, 4200 s; deadlines 2400, 3000, 3600, 4200, 4800 s; releases equal the issue
times. The trace holds 5 orders and 30 pallets, 20 of S1 and 10 of S2. `O_W` holds orders 1 and 2; order 3 has
its deadline exactly at `t_1` and is not in it. These are exogenous values; every operational count is left to the
simulation.

**Geometry.** `X_warehouse` = 5.9 m; `Y_warehouse` = `Y_docks` = `Y_layout` = 5.6 m; both offsets 0. Line L1 at
(0, 2.8). Warehouse x ∈ [5, 10.9], y ∈ [0, 5.6], one service aisle with axis y = 2.8 and service nodes at
x = 5.6, 6.5, 7.4, 8.5, 9.4, 10.3; level heights 0 and 1.7 m; each node serves two sides and two levels, 24 slots.
In this small case the two sides served from one node share that node of capacity 1: this doubles neither vehicle
nor service capacity. Staging areas x ∈ [15.9, 29.5], bases y = 0 and y = 3.2; rows at y = 0.4, 1.2, 2.0 and 3.6,
4.4, 5.2; position centres at x = 16.7 + 1.2 × (c − 1), from 16.7 to 28.7. Dock at (34.5, 2.8). Interfaces at
x_A = 2.5, x_B = 13.4, x_C = 32.

**Network.** For each interface f: base segment (x_f − 1, 0), (x_f, 0), (x_f + 1, 0); parking (x_f, −2),
(x_f − 1, −2), (x_f − 1, 0); station (x_f, −5), (x_f + 1, −5), (x_f + 1, 0). Backbone A from (2.5, 0) to (2.5, 2.8);
line arc (0, 2.8)–(2.5, 2.8); aisle chain (2.5, 2.8), (5, 2.8), the six service nodes, (10.9, 2.8), (13.4, 2.8).
Backbones B and C from y = 0 to y = 5.2 with nodes at 0, 0.4, 1.2, 2.0, 2.8, 3.6, 4.4, 5.2. Each row:
(13.4, y_r), (15.9, y_r), the 11 positions, (29.5, y_r), (32, y_r), with 0.8 m from each access node to the
nearest position. Dock arc (32, 2.8)–(34.5, 2.8). All arcs are straight, bidirectional, of Euclidean length,
with no diagonals.

**Worked sizing.** A separate check, with the sizer computing every count and `k` = 1200 s given:

1. `T` = 600 s, `Q` = 6, `lambda_p` = 1/100 pallets/s. Equal production times give `t_prod` = 5 s.
2. `d_transverse` = 2.4/2 + 0.8 = 2 m; `d_C_outbound` = `d_C_return` = 6.8 + 5 + 2 + 6.8 = 20.6 m;
   `t_cycle_C` = 4 + 20.6 + 4 + 20.6 = 49.2 s; `t_dock_nominal` = 6 × 49.2 = 295.2 s;
   `N_docks` = ceil(295.2 / 600) = 1; `Y_docks` = 2 × 2.4 + 0.8 = 5.6 m.
3. Coverage 1/100 × 1200 = 12 pallets; `required_capacity` = ceil(12 / 0.8) = 15; `unit_module_capacity` =
   2 × 3 × 2 = 12; `module_count` = ceil(15 / 12) = 2. `l_x` = 3 × 0.8 + 2 × 0.1 + 2 × 0.1 + 0.1 = 2.9 m;
   `l_y` = 2 × (1.2 + 0.1) + 3 = 5.6 m.
4. `estimate_N_x` = sqrt(224/29) ≈ 2.779233, `estimate_N_y` = sqrt(29/56) ≈ 0.719623. With radius 0,
   `N_x` ∈ {2, 3} and `N_y` ∈ {1} (floor 0 is raised to 1). Pairs (2, 1) with capacity 24 and (3, 1) with 36;
   (2, 1) is chosen. `X_warehouse` = 2 × 2.9 + 0.1 = 5.9 m, `Y_warehouse` = 5.6 m, `Y_layout` = 5.6 m.
5. `h` = (1.5 + 0.1 + 0.1) × 1 / 2 = 17/20 m; `d_A` = 5 + 5.6/3 + 5.9/2 = 589/60 ≈ 9.816667 m;
   `t_line_occupancy` = 5 + 589/60 + 4 = 1129/60 ≈ 18.816667 s; `N_lines` = ceil(1129/6000) = 1.
6. `t_mission_A` = 2 × 589/60 + 4 + 17/10 + 17/10 + 4 = 931/30 ≈ 31.033333 s, `N_A` = ceil(931/3000) = 1;
   `d_B` = 6.8 + 5 + 5.6/3 + 5.9/2 = 997/60 ≈ 16.616667 m; `t_mission_B` = 2 × 997/60 + 11.4 = 1339/30 ≈
   44.633333 s, `N_B` = 1; `t_mission_C` = 49.2 + 5.6/3 = 766/15 ≈ 51.066667 s, `N_C` = 1.
7. `M` = 1; two columns of 3. `T_production_A` = 6 × (5 + 931/30) = 1081/5 = 216.2 s; `T_B` = 2 × ceil(3/1) ×
   1339/30 = 1339/5 = 267.8 s, equal to `T_B_preliminary` here. `k_reference` = 484 s exactly; `k_estimated` =
   484 s; `k` stays 1200 s; `margin_k` = 716 s; `L_min` = 1200 ≥ `k`.

The same computation in binary floats, `h = (1.5+0.1+0.1)/2`, `A = 2*(5+5.6/3+5.9/2)+4+h/0.5+h/0.5+4`,
`B = 2*(6.8+5+5.6/3+5.9/2)+4+h/0.5+h/0.5+4`, `6*(5+A)+2*3*B`, gives 484.00000000000006, whose ceiling is 485: the
defect S-02 excludes. Nominal values ignore acceleration, congestion and moves to parking and stations, and are
not expected simulated times.

**Staging areas are saturated.** The nominal staging utilisation of S-41 from the release is (1200 + 295.2) / (600 × 2)
= 623/500 = 1.246 (S-42 warned of it until W107; since then it is reported and not warned): under `AssignAtRelease` an
area is held for about `k` plus the loading time, while an order arrives every 600 s and there are two areas. Counted
from the retrieval start, (1339/5 + 295.2) / (600 × 2) = 563/1200 ≈ 0.469; the rack aisle, the one aisle of SR-01, is at
1101/2000 = 0.5505 (S-41, W107), so S-42 warns of nothing in SR-01. SR-01 keeps these values because it is a functional
scenario of one hour, not a steady state: orders 1 and 2 get areas at their release (600 s and 1200 s) without waiting,
and orders 3 to 5 wait for an area. Its acceptance rests on order 1 (AC-55); its horizon must not be extended without
new values.

### 16.2 SR-02: energy

SR-01 with `battery` active, `E_max` 1 kWh, `consumption_by_meter` 0.0001 kWh/m, `charging_rate` 0.001 kWh/s,
`initial_charge` 0.20, and the charging policy `ThresholdThenFull(threshold=0.20)`. At t = 0 every vehicle is idle
with level / `E_max` = 0.20 ≤ 0.20, so each is sent to the station of its interface before any mission. The route
from a parking area to its station is 1 + 2 + 1 + 1 + 5 + 1 = 11 m; the energy on arrival is 0.2 − 0.0011 =
0.1989 kWh; the charge to 1 lasts (1 − 0.1989) / 0.001 = 801.1 s, not 800 s. Each vehicle receives no mission
before it has left the station. This scenario exercises the threshold and charging; depletion and the takeover of
a dedicated C vehicle are AC-16 and AC-11.

### 16.3 SR-03: geometry and several vehicles

**SR-03A** is SR-01 with: transverse warehouse, `N_x` = 2, `N_y` = 2, `n_cross_aisles` = 1, `N_lines` = 3,
`N_docks` = 2, `staging_areas_by_dock` = 1, `N_A` = `N_B` = `N_C` = 2, `management_AB` shared (four AB vehicles),
`management_C` shared, parking areas and stations with 2 places each; two AB vehicles start in the parking area of
A, two in that of B, two C vehicles in that of C. Everything else is SR-01's, all counts given by hand.

**SR-03A-S, static values**, derived from the formulas, not from the builder under test:

- Module: `l_x` = 5.6 m, `l_y` = 2.9 m. `X_warehouse` = 2 × 5.6 = 11.2 m; `Y_warehouse` = 2 × 2.9 + (1 + 2) × 6 +
  (1 + 1) × 0.1 = 24 m; capacity 2 × 2 × 12 = 48 pallets; blocks 1 + 1.
- `Y_docks` = 2 × 2.4 + 0.8 = 5.6 m; `Y_layout` = 24 m; `y_offset_warehouse` = 0; `y_offset_docks` = 9.2 m.
- Warehouse x ∈ [5, 16.2], y ∈ [0, 24]. Lines at x = 0, y = 6, 12, 18. Staging areas x ∈ [21.2, 34.8], bases
  y = 9.2 and 12.4; docks at (39.8, 10.4) and (39.8, 13.6). First and last position centres x = 22 and 34; rows at
  y = 9.6, 10.4, 11.2 and 12.8, 13.6, 14.4.
- In y: lower end aisle [0, 6], lower block [6, 9], internal cross aisle [9, 15], upper block [15, 18], upper end
  aisle [18, 24]. Each block holds one 2.9 m span and its 0.1 m end upright.
- Service aisle axes x = 7.8 and 13.4; slot nodes at y = 6.6, 7.5, 8.4 and 15.6, 16.5, 17.4; horizontal aisle axes
  y = 3, 12 (the internal cross aisle, nodes of capacity 2) and 21, with a node at every crossing; the end aisles at y = 3
  and 21 are two-lane like the internal cross aisle (G-36, W72). Levels share the ground nodes. Where the end aisles
  being two-lane or the aisle zones (G-38) move a value of this section, the acceptance record of plan 3 lists it and
  the value is corrected from it.
- Interfaces x_A = 2.5, x_B = 18.7, x_C = 37.3; parking areas at y = −2 and stations at y = −5 with the accesses of
  G-35. Backbones connect the heights of lines, aisles and rows actually produced.

**SR-03B-S** changes only `N_docks` to 9, one area per dock. `Y_docks` = 9 × 2.4 + 8 × 0.8 = 28 m; `Y_layout` = 28
m; `y_offset_warehouse` = 2; `y_offset_docks` = 0. Warehouse y ∈ [2, 26]; lines at y = 8, 14, 20; every warehouse
y of SR-03A moves up by 2, nodes and aisles included. For dock j = 0 … 8: area base 3.2 j, dock y 1.2 + 3.2 j, rows
0.4 + 3.2 j, 1.2 + 3.2 j, 2 + 3.2 j; the last base is 25.6 and the last row 27.6. The x values do not change and
the capacity stays 48: no rack is added. SR-03B-S exercises the other direction of centring and is not run.

**SR-03A-D** runs SR-03A with the policies of SR-01. Under shared management `OldestRequestNearestVehicle` takes the A
and B requests in one queue by opening time (W78), ties to retrieval first, then by pallet id for A and by order id and
position for B (W86), and gives each to the nearest free AB vehicle,
one mission per answer, without queues, never into an aisle held for that vehicle (W77), with W88's reservation within
a question (§15). The static and the dynamic parts are judged separately. (Amended by plan 4.) SR-03A inherits SR-01's
interarrival of 600 s; AC-53 and plan 4's survey run SR-03A-D with a constant interarrival of 300 s, under which the
built-in generator issues eleven orders, from 300 to 3300 s.

### 16.4 SR-04: load

SR-04 is SR-01 with these overrides; every other field, the policies included, is SR-01's.

| Field | SR-04 |
|---|---|
| Demand | `Q` = 33; SKUs S1, S2; custom composer that always returns [(S1, 22), (S2, 11)]; production 5 s each |
| Order times | interarrival exponential, mean 3600 s; lead time uniform [172800, 345600] s; deviation constant 0; `loading_time_allowance` 7200 s; `k` = 7200 s given; factor 1 |
| Run | `warm_up` 604800 s; `observation_duration` 2592000 s; three replications with seeds 20261129, 20261130, 20261131 |
| Warehouse | longitudinal; `N_x` = 10, `N_y` = 4, `n_levels` 4, `rack_span_positions` 3, `n_cross_aisles` 0; capacity 960 |
| Counts | `N_lines` = 2; `N_docks` = 2; two areas per dock; `N_A` = `N_B` = `N_C` = 2; AB separate; C shared; parking areas and stations with 2 places each |
| Energy | inactive |

**Geometry.** `X_warehouse` = 10 × 2.9 + 0.1 = 29.1 m; `Y_warehouse` = 4 × 5.6 = 22.4 m; `Y_docks` = 2 × 5.6 + 0.8
= 12 m; `Y_layout` = 22.4 m; `y_offset_docks` = 5.2 m. Lines at y = 22.4/3 and 44.8/3. Warehouse x ∈ [5, 34.1];
staging areas x ∈ [39.1, 52.7] with bases 5.2, 8.4, 11.6, 14.8; docks at x = 57.7, y = 8 and 14.4. Interfaces
x_A = 2.5, x_B = 36.6, x_C = 55.2.

**Nominal values.** `lambda_p` = 11/1200 pallets/s; `h` = 51/20 = 2.55 m; `d_A` = 1621/60 m; `d_B` = 2029/60 m;
`t_line_occupancy` = 2161/60 s; `t_mission_A` = 2167/30 s; `t_mission_B` = 515/6 s; `t_mission_C` = 170/3 s;
`t_cycle_C` = 49.2 s. Coverage 11/1200 × 7200 = 66 pallets; `required_capacity` = ceil(66 / 0.8) = 83 ≤ 960.
`M` = 2; `T_production_A` = ceil(33/2) × (5 + 2167/30) = 17 × 2317/30 = 39389/30; `T_B` = 11 × ceil(3/2) × 515/6 =
5665/3; `k_reference` = 32013/10 = 3201.3 s; `k_estimated` = 3202 s ≤ `k` = 7200 s ≤ `L_min` = 172800 s;
`T_B_preliminary` = 17 × 515/6 = 8755/6 s. Nominal utilisations (S-41), all below 0.65:

| Resource | Nominal utilisation |
|---|---:|
| Lines | 23771/144000 ≈ 0.16508 |
| Fleet A | 23837/72000 ≈ 0.33107 |
| Fleet B | 1133/2880 ≈ 0.39340 |
| Fleet C | 187/720 ≈ 0.25972 |
| Docks | 451/2000 = 0.2255 |
| Staging areas | (7200 + 33 × 49.2) / (3600 × 4) = 2451/4000 = 0.61275 |
| Staging areas from the retrieval start (W107) | (5665/3 + 33 × 49.2) / (3600 × 4) = 52679/216000 ≈ 0.24388 |
| Rack aisles (W107) | 11/1200 × (2167/30 + 2881/60) / 4 = 5291/19200 ≈ 0.27557 |

Expected pallets requested: 23760 in the window and 5544 in the warm-up; these are requested, not produced.

**Measurement.** Each seed is run with and without a trace subscriber. Each run reports wall-clock seconds, events
processed, peak memory, bytes written by kind, pallets and missions, events per second, the ratio of simulated to
wall-clock time, the final state, queues and backlogs, and the hardware, operating system, interpreter and
versions. Time spent in policies, in routing and traffic and in recording is reported apart when it can be
measured, with the profiling method: the reference policies scan slots and pallets linearly and that cost is part
of the total. A faster index in a reference policy must keep its choices and ties and pass a comparison against the
linear version. No time or memory budget is fixed before the first reproducible measurement; resources are never
raised to make a run pass.

## 17. Acceptance cases

Each case becomes a named test (design §9). Small configurations given by hand avoid depending on the sizer.
Counts, ids, assignments and the order of events at one instant are compared exactly; sizing results are compared
as exact fractions; simulated times are compared with a tolerance fixed before the comparison. Statistical cases
use declared samples, seeds and tolerances.

| Id | Initial conditions | Action | Expected outcome |
|---|---|---|---|
| AC-01 | One dock, two areas; O1 assigned before O2; O1's truck not arrived, O2's truck in the yard; dock free | Run until O1's truck arrives; repeat with both assignments at one instant | The dock stays free while O1's truck is absent; O1's truck enters on arrival; O2 never overtakes; at one instant the sequence number decides |
| AC-02 | O1 assigned to an empty area; O1 first in its dock's queue; its truck in the yard; dock free | Admission check | The truck enters and occupies the dock; no C mission is valid until a pallet is in the current column |
| AC-03 | One available pallet P of SKU s; O1 and O2 assigned with residual of s; two free B vehicles | (a) A joint controller returns [B mission (P, O1), B mission (P, O2)]; (b) the missions slot answers (P, O1) and is asked again in the same round | (a) The first is applied; the second fails the run with `invalid_decision`, diagnosis naming P, the slot and C-03; the state holds the first mission only. (b) The second view shows P committed to O1 and not available; no failure |
| AC-04 | A B mission confirmed in a queue, not started | Revoke it | Pallet available, commitment released (residual + 1), position reopened, queue and expected origins of the following missions updated; no reservation without owner |
| AC-05 | A B mission started (unloaded travel), pallet still in its slot | Revoke it; replace its pallet | Both fail with `invalid_decision`, nothing applied; the pallet is in its slot with its exit reservation |
| AC-06 | `Q` = 1; O1's last C pick-up done; the C vehicle still in row 3; O1's truck not departed | Assign O2 to the area; confirm O2's B mission to row 3 | Assignment valid; O2's B vehicle waits before the row's junction until the C vehicle has left row 3; O1 stays linked to the dock until its truck leaves; O2's truck queues behind O1's |
| AC-07 | One area; lanes declared | (a) A B and a C vehicle want row 2; (b) B drops off in row 1 while C picks up in row 3 and a second B enters row 2; (c) a B vehicle in row 3 finishes while vehicles pass the left backbone; (d) a mission whose path in its row crosses an occupied position | (a) One at a time; the other waits before the row's junction. (b) Three vehicles in the area at once, no wait. (c) It leaves by the left access; nothing enters row 3 meanwhile. (d) `invalid_decision` at confirmation |
| AC-08 | `Q` = 4; drop-offs at (3, 11), (2, 11), (1, 11) done; C has picked up (3, 11) | Ask which positions accept a B mission | Column 10 is open by history; only (3, 10) is accepted; column 10 is the last and holds only row 3; (3, 11) is not used again for the order |
| AC-09 | `Q` = 4; two drop-offs in column 11 done, the third pallet on board | Confirm a B mission, current or queued, to (3, 10); let C pick up | The B mission is invalid; C picks the two pallets present and does not move to column 10 before the third is picked |
| AC-10 | A B vehicle ends its drop-off with no mission; rest policy `NearestParking`; a new A request appears during its move | Rest; then the missions slot assigns the vehicle | It leaves the area (`stay` would be invalid); the move ends at the first node where it can stop; the parking reservation is released; time and energy of the move stay counted; the mission starts there |
| AC-11 | Dedicated C vehicle V1 with a mission in progress and two queued C missions for truck X; battery active; `ThresholdThenFull`; V1 reaches the threshold during the mission | Let the mission end | The mission completes; V1 is sent to charge; its two queued missions are revoked, their pallets still committed to X's order in staging; V1's dedication ends; V2 can take X over; V1 is not dedicated to X again by itself |
| AC-12 | Two lines; O1 = [(S1, 3), (S2, 1)] releasable; O2 releasable later | Run production | S1 is one batch on one line, each pallet after the pick-up of the previous one; S1 assigned before S2; O2's first batch assigned once all O1 batches are assigned and a line is free |
| AC-13 | `Y_warehouse < Y_docks`; then `N_docks` raised by hand | Build both | `Y_layout` grows; warehouse centred; `N_x`, `N_y` and capacity unchanged; every node connected |
| AC-14 | Same configuration and seed; two runs with different retrieval policies; a third replays the first run's demand trace with another policy | Run | Identical demand trace hash and orders; no generator called in the replay; line choices and trajectories may differ; no view before an arrival shows the actual arrival or the deviation |
| AC-15 | (a) `Q` = 1, simplified, target 45 %; (b) `Q` = 1, target 100 %; (c) `Q` > 1 with a non-singleton active profile, target below `Σ_z w_z Σ_i p_zi^Q` | Generate | (a) Rejected with the interval; (b) accepted without calibration; (c) rejected with the theoretical and search intervals; nothing corrected |
| AC-16 | Battery active; a vehicle without enough energy for its travel (to a pallet, loaded, or to a station) | Run | `RunFailure(battery_depleted)` at the drain that would go below zero; diagnosis of E-03; no negative level, detour or completion |
| AC-17 | (a) Two vehicles meeting head-on on a chain of capacity-1 arcs with no way round, `WaitOnly`; (b) a truck waiting long in the yard behind an absent earlier truck | Run | (a) `RunFailure(deadlock)` with held and requested resources and attempts; (b) the run continues; no failure |
| AC-18 | A mission, a production timer and a charge in progress at `t_1` | Reach the end | The run stops; nothing is completed; events at `t_1` are not processed; open activities are clipped |
| AC-19 | W = [10, 20); activities [5, 15) and [15, 25); order X with deadline 12 incomplete at `t_1`; order Y with deadline 14 completed at 17 | Compute measures | Clipped durations 5 and 5; X's minimum delay 8; Y's lateness 3; separate denominators; the open activity is not complete |
| AC-20 | Shared C; two C vehicles; one truck; the first inside dropping off, the second arriving loaded | Run | The second waits outside; one vehicle inside at a time; the truck leaves at the last exit, not at the last drop-off; the internal distance is counted once per pallet |
| AC-21 | Two slots of one vertical at levels 0 and 1; an A drop-off and a B pick-up at that node at once | Run | One service at a time, vertical times in the sequence of K-04; the slot is freed at the end of the base pick-up, the node when the vehicle leaves |
| AC-22 | A station and a parking area with one place each, both occupied; a second vehicle to charge and a third to park | Charging and rest decisions | The charge records a request and the vehicle is in `charging_wait`, with no place beyond capacity; the move to the full parking area is invalid; a charged vehicle that has not left keeps its place; when it leaves, the request gets the place |
| AC-23 | Shared AB, `N_A` = `N_B` = 1; first only A requests, then only B | Run | Both vehicles serve A, then both serve B; they start one in each parking area, capacity 1 + 1; no fixed partition |
| AC-24 | (a) `k` = 0 with the warehouse computed; (b) `k` given below `k_reference`; (c) `k` and warehouse computed with parameters that make the iteration cycle | Size | (a) Error asking for `N_x`, `N_y`; (b) a warning only; (c) failure with the iteration log, no fallback |
| AC-25 | `L_min` = 10 with `k` = 11; `L_min` = 10 with `deviation_min` = −11; `L_min` = 10, `k` = 10, `deviation_min` = −10 | Validate | The first two are rejected before any draw, naming distributions, parameters, bounds and constraint; the third is valid |
| AC-26 | A controller missing a required slot; separately, a slot naming an incompatible destination | Build; run | The preflight lists the missing slots and the builder raises; the invalid decision fails the run without being applied, naming slot and rule |
| AC-27 | 7 SKUs with code shares 0.2, 0.3, 0.5; a configuration in which a class with positive pallet share gets 0 SKUs; one whose class shares overlap | Construct | 1, 2, 4; the second rejected with class, shares and counts, nothing redistributed; the third gives notices only |
| AC-28 | A singleton profile; a zero-probability profile holding only SKU s0; an inactive SKU; an active SKU absent from a short trace | Summarise | s0 and the inactive SKU: share and presence 0, conditional mean undefined, a notice; the absent active SKU keeps its expected values with observed count 0 and observed mean undefined; classes unchanged |
| AC-29 | A custom composer returning duplicates; an unknown SKU; a sum other than `Q`; then a valid output with S2 before S1 | Run | Errors name composer, order, output and constraint; the valid output keeps S2 before S1 and batches follow it; time draws equal those of a run with another composer |
| AC-30 | At t = 10: a B drop-off ends, a truck arrives first in its queue, an A vehicle concludes below its policy's threshold, a pallet becomes ready | Run the instant | Physical updates first (pallet in staging, truck admitted); then area assignment, charging (the vehicle is sent to charge), missions A and B (that vehicle not available), missions C, rest; no queued mission starts before the charging slot was asked |
| AC-31 | A valid automatic construction; several replications; then a manual weight edit | Construct, run, edit | Class shares equal the targets within X-06; the same profiles in every replication; after the edit the summaries are recomputed and deviations shown, nothing rebalanced |
| AC-32 | A route exists but one node on it is held, later freed | Travel under `WaitOnly` | The vehicle waits in `traffic_wait` and resumes on the same route; no failure |
| AC-33 | `N` = 10, `n` = 2, both orientations; a search with radius 0 | Build; size | Blocks 4, 3, 3 from the left (longitudinal) and from the top (transverse); end aisles only in transverse; capacity and modules as S-20; the search examines floor and ceiling only |
| AC-34 | A replication with no order in `O_W`; another failing before `t_0` | Measure | Means undefined, counts 0; the failed one uses no nominal duration and is counted apart; its `PlantKPIs` counts are 0, and `FleetKPIs` and `TrafficKPIs` report nothing (W81) |
| AC-35 | Empty start; interarrival constant 5 s | Run | The first order at 5, none at 0; the warm-up does not restart the demand; production of an order starts at `appointment − k` |
| AC-36 | A B mission not started given another pallet of the same SKU; a C mission not started revoked; a B mission given a pallet of another SKU | Decide | One commitment kept; the C pallet stays committed to its order in staging and is offered to no other order; production plan unchanged; the other-SKU replacement is invalid |
| AC-37 | `congestion` false; two C vehicles and one truck; a full rack slot; a full station and parking area; a staging row with a pallet on the way | Run | No vehicle waits for another in circulation; one vehicle inside the truck at a time; no drop-off into an occupied slot; no place beyond capacity; no crossing of an occupied staging position |
| AC-38 | O1 assigned to area A1 | Assign O1 to A2; again after O1's last C pick-up (A1 free, truck not departed); again after O1 is complete; assign O2 to A1 | Every reassignment of O1 is invalid and changes nothing; O1 is once in its dock's queue; O2 gets A1; O1 keeps its history |
| AC-39 | Same master order, class shares, `profile_seed` and degrees, with 12 SKUs and min = max | Construct twice | Same classes, ranks, supports, attempts and SKU order; SKU 10 follows SKU 9 (no lexicographic order); no duplicate in a support; zeros removed without reordering; replications reuse the saved profiles |
| AC-40 | O1 and O2 assigned with residual of SKU s; pallets P1, P2; two free vehicles; the missions slot asks retrieval for O1, then O2 | The slot confirms (O2, P1) | Retrieval answers reserve nothing; only the confirmation commits P1 to O2; the next view excludes P1 for O1; O1 is not served first because it was asked first; an answer using P1 twice fails at its second decision |
| AC-41 | For each slot, a minimal live state | Return every permitted decision; then one with an unknown id or outside F-24; then `Wait(until=t)` | Permitted decisions change only what F-24 lists; the others fail with a diagnosis; `Wait` wakes at t and `Wait(until=now)` is invalid; no view shows a future order, a deviation or another component's stream |
| AC-42 | SR-01 | Generate demand; size with `k` given | 5 orders, 30 pallets (20 S1, 10 S2), dates and `O_W` of §16.1; every sizing value of §16.1 exactly; `k_reference` = 484 s; `k` = 1200 s |
| AC-43 | One dock occupied; 100 trucks arrive | Run | All wait in the yard, none refused, no network node occupied; admitted in precedence; the number of trucks is conserved |
| AC-44 | Pallets 0.8 × 1.2, 0.7 × 1.0 and 0.9 × 1.2, also with `Q` = 1 | Build | Margins 0.2 and 0; then 1.3 and 0.15 with positions and connectors moved; the third rejected since 3 × 0.9 > 2.4; changing `pallet_front` does not turn the staging grid; the height changes only the level heights |
| AC-45 | Two operations ending at 0.1 + 0.2 s and at 0.3 s; events at `t_0` and at `t_1`; a chain of zero-duration decisions | Run | The instants are ordered by their engine values and not merged; the order is deterministic; the event at `t_0` is measured, the one at `t_1` not processed; the chain settles or fails with `stalled` |
| AC-46 | uniform(5, 5); triangular(5, 5, 5); an exponential lead time; an interarrival uniform(0, 10); then constant(5) | Validate | The first four rejected with name, parameter and reason; the constant accepted, nothing converted |
| AC-47 | One scenario and seed, with and without a trace subscriber | Run | Same digest, demand hash, decisions, KPIs and random draws |
| AC-48 | SR-02 | Run the start | Every vehicle charges before any mission; 11 m to the station; 0.1989 kWh on arrival; charge of 801.1 s; parking places released when the vehicles leave, station places when they leave the stations |
| AC-49 | SR-01 | Build the network | Nodes, arcs and lengths of §16.1; parking and station accesses distinct; a node at every crossing; no duplicated arc; no access on the long sides; every service node reachable both ways in an empty plant |
| AC-50 | SR-01 sizing from decimal text; the float sequence of §16.1 | Size; run the control | Exactly 484 and ceiling 484; the float sequence gives 484.00000000000006 and 485; a sizer that computes in floats fails the test |
| AC-51 | Texts 483.99999999999999, 484, 484.00000000000001; radicands 3.99999999999999, 4, 4.00000000000001; JSON token 0.8; a `Decimal`; the float 0.1 + 0.2 | Apply S-02 | Ceilings 484, 484, 485 and floors 483, 484, 484; root floors 1, 2, 2 and ceilings 2, 2, 3; 0.8 is 4/5; the float reads as 0.30000000000000004, not 0.3 |
| AC-52 | SR-03A-S and SR-03B-S | Build and size statically | Every value of §16.3; `Y_layout` 24 to 28, `y_offset_warehouse` 0 to 2, `y_offset_docks` 9.2 to 0, capacity 48 in both; one procedure, no branch on the scenario |
| AC-53 | SR-03A-D | Run | All four AB vehicles serve both kinds; lanes respected; no vehicle waits for a row (F-34); no failure |
| AC-54 | SR-04 | Size check; run three seeds | The nominal values of §16.4 exactly, 960 ≥ 83, `k_reference` = 3201.3 s, `k_estimated` = 3202 s; the measurements of §16.4 reported |
| AC-55 | SR-01 with its reference policies | Derive the chronology of order 1 by hand or spreadsheet, without plant code: routes by coordinates, lengths, acceleration and braking, vertical services, precedences and derivable waits; compare with the run | Issue and release, each end of production, confirmation, start, pick-up and drop-off of every A, B and C mission of order 1, truck entry, last pick-up, last drop-off, exit and departure agree; counts and order exact; a difference is explained, never absorbed by updating the reference |

## 18. Later versions

These are outside this release and enabled by no parameter:

- A truck-admission slot: triggers (a truck arrives in the yard, an order is assigned, a truck leaves, preparation
  progresses, a timer); decision: which truck associated with the dock enters next, or a later evaluation;
  information: dock state, preparation of each area (pallets placed against those expected), trucks in the yard
  and their deadlines; the simulator validates the choice and reserves the dock.
- Revocation of an area assignment, only before the first B mission of the order starts and before its truck
  enters: reserved pallets become available again and the order's missions are revoked.
- A battery check before a mission: an estimate of the energy to the pallet, the transport and a compatible
  station, counting the queued missions before it, consistent with the consumption and the planned route, repeated
  before the start; a mission is assigned only if the vehicle stays above its threshold or can still reach a
  station.
- Other pallet schemes in staging areas and trucks: a free 3 × 11 grid or 2 × 15 + 3 with explicit empty
  positions, with the loading scheme then set per order.
- Custom batch sequences in production; appearance of goods on lines not driven by a timer; pallets arriving
  independently of orders.
- Manoeuvres and reversing in staging areas; lateral accesses to staging areas; diagonal movements in interfaces;
  parking areas at positions given by hand; stations of configurable number, position and capacity.
- Battery swap; consumption while lifting or idle.
- Vehicles carrying two pallets; a pallet grid inside the truck; staging areas and trucks of other sizes; areas
  reserved by vehicle class.
- Variable order sizes in the built-in generator and the sizer (the mono-SKU calibration, the summaries and the
  sizing then depend on the distribution of the size); a nominal estimate of `k` that simulates production by
  batches for a reference composition.

## Appendix A. Changes against the source documents

The rules of this document were ported from four source documents written before the design: a list of
requirements, a technical specification derived from it, a register of open questions and decisions, and a
verification plan. The table lists every rule this document changed, dropped or settled. Source ids (`R-`, `PT-`,
`D-`, `T-`, `DEC-`) refer to those documents. Reasons: a design decision (`Wn` or design section), an
inconsistency between the sources resolved here, a source proposal adopted as the rule, or a point settled here.
Rows whose reason begins with "Planning" were amended while the plans were written, by the design's decision named
there; each row says when Davide confirmed it.

| This document | Source | Change | Reason |
|---|---|---|---|
| A-20 to A-22 | R-24, PT-15, D-02; free movement and row changes in staging | Replaced by lanes: one vehicle per row, entry and exit by one side, no row change, up to three vehicles per area | W5, design §5.6 |
| A-34 | R-30: a dedicated C may wait on an emptied position | Dropped: it waits outside the area | W5 |
| F-20 to F-25 | PT-20, PT-21, PT-25, PT-26, PT-27: snapshots, versions, query service, `reevaluate`, batch proposals, catalogue | Replaced by slots asked at the barrier on a read-only live view, decisions validated and applied one at a time | W6, W25 to W27 |
| AC-03, AC-40 | T-03, T-40: concurrent proposals on a snapshot | Rewritten as validation on the live state; a second decision on a taken pallet fails the run | W6 |
| §17 | PT-26: identical queries in one evaluation reuse their answer | Dropped | W6: answers are reproducible from seed and call order |
| F-30 | R-33, PT-17: fixed wait without rerouting | Traffic is a slot; `WaitOnly` is the reference | W8, W26 |
| E-04 | R-34: charging fixed at a threshold, to 100 %, checked also before assignment | Charging is a slot with two decision points; `ThresholdThenFull` is the reference; no check at assignment | W8, design §5.4 |
| F-21 | R-38: vehicles under the threshold excluded before missions | The charging slot is asked before the mission slots in each round | W8, design §5.5 |
| E-03 | PT-18: exhaustion interpolated on the arc | The run fails at the drain that would go below zero | W8, design §5.7 |
| R-06, R-08 | Replication states `prepared`, `running`, `completed_at_horizon`, `interrupted_*` | `RunFailure` kinds; replication completed or failed by kind | W18; inconsistent state names in the sources |
| R-07 | Implementation errors as a distinct halt | Demand and configuration errors and exceptions are not `RunFailure` | W18 (closed set of kinds) |
| C-01, F-06, M-10 | Entity table; mission states `unloaded_trip`, `truck_exit`; vehicle state `charging_position_wait` | Plain objects; the design's mission and vehicle state names | W14, W19; two inconsistent sets in the sources |
| PT-03 | Benchmark ids with a prefix; version numbers on every record | Dropped | W14; Simulatte's ids and events |
| S-02 | NUM-01 for all nominal calculations; strict path rejecting floats; explicit import adapter | Exact fractions inside the sizer only; a float is read through its `repr` text | W9 |
| D-01, D-02 | Q constant for every order of the engine | The engine accepts 1 to 33 pallets per order; the built-in generator and the sizer keep one `Q` | W9 |
| D-03, D-04, D-60 | Composition generator, custom contract PT-09 | `DemandGenerator` contract; the built-in generator has three components and a replaceable composer | W9, design §6.5 |
| D-03 | R-03: no import of complete orders with dates | A user generator may produce orders from any source | W2, W9 |
| R-02 | PT-10: SHA-256 seed derivation; draws indexed per batch | Named environment streams, one per purpose; one line draw per batch from one stream | W9 |
| R-05, §16.4 | PT-23 file formats and manifests; PT-28 recording levels and buffer | Simulatte's traces and digests; runs with and without a subscriber | W9 |
| R-09 | PT-24 statistics | Adopted through the experiments package | Proposal adopted, W9 |
| F-02 | R-27: shared A/B pool | One fleet of one vehicle type; equal vehicle parameters required | W29 |
| F-33, AC-37 | R-33 optional no-congestion mode, DEC-01 | `FreeFlowController`; lanes lifted as circulation; all other constraints kept, except the service-node rule F-13, which is not checked under free flow (corrected after plan 3) | Design (item 10); settled; design §5.4 for F-13 |
| T-03, P-07 | Truck entry and batch sequence fixed | Kept as fixed rules | W22 |
| T-01 | DEC-02 yard | Kept, outside the network | Design §6.3 |
| K-02 | Levels given by `n_levels` | Kept; one level allowed | W31 |
| F-08 | R-31: a path absent before assignment means waiting | Confirmation requires a route; naming an unreachable destination is invalid | Design §5.3 |
| F-13, A-34 | R-29: after a B drop-off, parking is obligatory unless charging | The vehicle must leave the area; the rest slot chooses where | Design §6.3, §5.4 |
| F-13 | `idle_behavior = stay_in_place` | A `Stay` for a vehicle on a service node is invalid (as first written here: "`StayInPlace` is invalid on a service node"; under `congestion` the stock slot of that name answers no `Stay` there and moves the vehicle off, and under free flow the rule is not checked, see "Amendments from plan 3") | Design §5.4 |
| §2.3, S-04 | Production time per SKU against one scalar | A scenario value overridable per SKU | Inconsistency resolved |
| G-24, S-23 | `offset_warehouse` and `y_offset_warehouse`; `N_lines_auto` and `N_lines_computed`; `t_line_occupancy` and `t_line_occupancy_nominal`; `d_A` and `d_unloaded_A`/`d_loaded` | One name each: `y_offset_warehouse`, `N_lines_auto`, `t_line_occupancy`, `d_A` (and `d_B`) | Inconsistency resolved |
| F-24 | Area-assignment trigger "AGV available" | Dropped: assignment needs no vehicle | Inconsistency resolved; design §6.4 |
| G-20 | Upright section 0.1 × 0.1 while formulas use only the thickness | Only `upright_thickness`; no upright depth | Inconsistency resolved |
| X-22 | Positive interarrival times against a minimum above 0 | The support needs a positive lower bound: uniform(0, x) is rejected | Inconsistency resolved |
| §2.6 | `congestion` missing from the catalogue | Added, default `true` | Inconsistency resolved |
| D-20, D-53 | "Active profiles" undefined | A profile with positive probability; an active SKU has positive expected share | Inconsistency resolved |
| §16.1 | SR-01 saturates its staging areas (1.246) by the sources' own formula | Values kept; saturation stated; acceptance on order 1 | Inconsistency resolved |
| S-41 | Staging utilisation formula given only in SR-04 | Stated as a report value with its assumption | Settled |
| G-31 to G-35 | SR-01 connectors (backbones, ±1 m, parking at −2, stations at −5) given as test data | Adopted as the general rule; `d_f` > 2 m | Proposal adopted (PT-19, D-03, D-11) |
| G-11 | PT-06 position centres | Adopted | Proposal adopted |
| G-36 | D-03: capacity 2 on additional aisles without rules for passing | Cross-aisle nodes and arcs admit 2 and allow passing; end aisles are not cross aisles | Settled |
| G-35, §18 | Manual parking positions | Dropped; capacities stay settable | Settled: no rule connects a free position to the network |
| §2.6, §18 | `interface_movements = with_diagonals` | Not in this release | Settled: "visible nodes" has no rule that keeps crossings as nodes |
| §2.7 | RB-01: vehicle length and gap | Parameters with default 0 (point vehicles) | Proposal adopted |
| E-02 | No idle consumption | The plant's vehicles have no idle power | Settled against the generic idle power |
| K-04 | PT-12 service sequence | Adopted | Proposal adopted |
| T-06, F-06 | PT-16 truck service boundaries | Adopted; exit at the end of the internal return; `leaving` state | Proposal adopted; design §5.3 |
| P-01 | PT-11 ties by sequence number | Adopted | Proposal adopted |
| S-32 | PT-05, D-06: iteration of `k` | Adopted with `k_initial` 86400 s and 100 iterations | Proposal adopted |
| X-06 | PT-04 tolerances | Adopted | Proposal adopted |
| X-05, AC-45 | D-05: time representation | The engine's time; no merging within an epsilon | Settled |
| D-44 to D-46 | PT-07, PT-07a, D-09 | Adopted | Proposal adopted |
| D-51, D-52 | PT-08, D-09 | Adopted | Proposal adopted |
| D-22 | A fixed sampling algorithm required but not given | Profile draw, log-space Dirichlet, sequential binomials | Settled |
| S-04 | D-08: shares for custom demand | Declared, or estimated from an independent calibration trace | Proposal adopted |
| D-02 | A zero or invalid order as a diagnosed halt | A demand error, not a `RunFailure` | Settled (W18) |
| F-14 | R-29, D-04: recall of a parking move at the next node | Adopted: the first node where the vehicle can stop | Proposal adopted; design silent |
| E-07 | R-35: a distinct request at a full station | A first-in-first-out request per station; `charging_wait` | Settled; design §5.7 state |
| E-08 | R-30: revocation of queued C missions on charging | Kept as a plant rule, also for shared C | Design silent; source kept |
| F-20 | Storage and retrieval policies required | Required unless a controller declares it does not use them | Design §6.4 (helper slots) |
| M-10 | State during the retry delay of a give-up | `traffic_wait` | Settled |
| M-11 | PT-22 operational occupancy | Adopted | Proposal adopted |
| §15 | Demonstration policies `demo_*` of SR-01 | The design's reference policies with tie rules; A requests before B as in `demo_AB_order_v1` (replaced on 2026-12-06 by W78: one queue by opening time, with W77's aisle rule); nearest slot measured in nominal time | Design §6.4; settled; amended by W77, W78 |
| §16.1 | SR-01 storage "first free slot by index" | `RandomNearestSlot`: the side drawn does not change any time | Design §6.4 |
| §16.1 | SR-01 pallet mass and vehicle weight and volume | Dropped | Design §5.7 (no weight or volume capacity) |
| §16.4 | PT-28 buffer, log levels, ordinary and diagnostic runs | Runs with and without a subscriber; no buffer rule | W9 |
| §2.9 | Warm-up and replication count "to be verified" | Kept as starting values each experiment justifies | Settled |
| AC-07 | T-07 exit protection | Rewritten as lane cases | W5 |
| AC-47 | T-47 recording levels | Rewritten as runs with and without a subscriber | W9 |
| AC-55 | §23.8 baseline after D-05 | Kept; tolerance fixed before the comparison | Settled |
| §16.3 | SR-03 static conventions as test data to verify | Normative | Proposal adopted |
| Dropped | Commit pins, branch and version references, code-reading evidence, phases, traceability matrix, revision history, delivery instructions | Not carried | Not model rules |
| G-34, A-22, F-13, AC-06, AC-07 | This document as first written: the lane zone over the 11 positions; the wait "off the access node" | The zone covers the two access nodes too; a waiting vehicle stands on the node before the row's junction; the junction is a service node | Planning, W37 (plan 2 D1, D2; evidence in plan 2, Task 27); confirmed by Davide on 2026-12-02 |
| G-34, A-22 | The zone and the wait as amended by W37 | Built as G-34 says: `StagingArea` accepts exactly one zone for each row, of capacity 1 with hold-back, over the row's nodes, access nodes included, with the segments between consecutive nodes optional as members, and refuses any other declaration and any row joined to another row. Plan 2's evidence adds to A-22: the rule is checked by a stress, not established; consecutive junctions put a waiting vehicle on another row's way out; two-way aisles can close a cycle | Plan 2, Tasks 25 and 27 (acceptance record, Lane evidence) |
| G-36 | This document as first written: backbone nodes admit `node_capacity` | Backbone nodes admit 2 and backbone arcs allow passing; the residual cycle is stated (its first example withdrawn and others given by W71) | Planning, W39 (plan 3 P3-D1, evidence in plan 3, Task 37); confirmed by Davide on 2026-12-02 |
| F-34, F-24, §15 | This document as first written: the reference mission policies send a vehicle to any position the column rules allow, also into a row another vehicle holds | They never assign a mission into a row another vehicle holds and are asked again when a row is freed (`ROW_LEFT` added to the mission slots' triggers); no vehicle of theirs waits for a row; as amended by W71, the residual cycles of G-36 that need no row (vehicles meeting head-on on a backbone, rest moves under `WaitOnly`) are not excluded by them | W59, decided by Davide on 2026-12-02 with his confirmation of W39 (plan 4, Tasks 56 and 57) |
| G-36 | This document as first written: the end aisles of a transverse warehouse are not internal cross aisles (single-lane) | They are two-lane like the internal cross aisles | W72, the coordinator on Davide's delegation, 2026-12-06 (A2 of the aisle investigation); built in plan 3b's closing work |
| G-38 | This document as first written: a rack aisle is a chain of nodes with corridors derived by the controller | Each service aisle is one zone of capacity 1 with hold-back over its non-crossing nodes, no corridor over it (generic keyword `no_corridor`) | W72, the coordinator on Davide's delegation, 2026-12-06; extends W67 |
| K-03, AC-21 | An aisle node serves one vehicle at a time, the arriving vehicle waits (`operational_wait`) | In the plant under congestion the second vehicle waits outside the aisle (G-38); the `operational_wait` at a rack node arises under free flow only; AC-21's test is the generic rack test | W72 |
| F-34, §15 | W72 as first ruled: the reference policies keep at most one active mission per rack aisle | Suspended at 18:35, then in force: the reference policies keep at most one active mission per rack aisle, asked again at `AISLE_LEFT`, a held aisle going to the oldest open request whatever its fleet | W72 as amended at 18:35; W77 (19:50) and W78 (20:15), the coordinator on Davide's delegation, 2026-12-06 |
| F-13, §15 | `StayInPlace` listed as invalid on a service node | Not among the plant's named rest policies in 0.19.0; the generic slot stays and a user may pass it. Reason as corrected after plan 3: every plant mission ends on a service node; under `congestion` the stock slot never stays in place there (it sends the vehicle to the node of the standard search, a parking area when one has a place) and so behaves as a parking policy, whose choice of area can differ from `NearestParking`'s; under free flow it leaves vehicles on service nodes, which with the aisle rule stops retrieval. It does not fail the run, as the ruling's first wording had it | W75, the coordinator on Davide's delegation, 2026-12-06 (plan 4); wording corrected by plan 3, Task 50 |
| D-72, F-22 | This document as first written: slots never see the deviation before the arrival | A slot may read the demand's laws from the configuration, including the deviation law, and never a realisation before its event | W76, the coordinator on Davide's delegation, 2026-12-06 |
| G-37 | This document as first written: silent on speed and battery | Vehicles are not slowed as their battery drains | Planning, W52 (plan 3, Task 38); confirmed by Davide on 2026-12-05 (blanket confirmation, design §4) |
| F-21 | This document as first written: fixed rules applied "with the physical updates", in no stated order | Production assignment, then admission, once per settle pass, before the slots | Planning, W50 (plan 3 P3-D2); confirmed by Davide on 2026-12-02 |
| F-24 | This document as first written: mission slots triggered by a vehicle "free (idle, charged, …)" | A charged vehicle becomes free when it leaves its station, which frees its place; missions C are also asked after a revoked mission | Planning, W55 (plan 4 P4-D8); confirmed by Davide on 2026-12-02 |
| §2.2 | This document as first written: `composition` required | Required by the built-in generator only | Planning, W45 (plan 3 P3-D6); confirmed by Davide on 2026-12-05 (blanket confirmation, design §4) |
| §15 | This document as first written: `ThresholdThenFull` at the nearest station with a free place, else the nearest | The station of least route cost whose energy the level covers, else of least route cost; a full station queues; an answer only for an idle or ready vehicle below its target | Planning, W54 (plan 1, Task 11; plan 4 P4-D9, P4-D10); confirmed by Davide on 2026-12-02 |
| §15, §16.1 | This document as first written: routing reference `ShortestDistance` | `ShortestDistanceRouter`, the class name | Planning, W57 (plan 4 P4-D13); confirmed by Davide on 2026-12-05 (blanket confirmation, design §4) |
| D-04, R-05 | This document as first written: silent on interpreters | The generator and the construction draw with the methods of `random.Random`; generated demand is reproducible for a seed on one interpreter version and platform; a demand trace carries it to another | W53 (plan 4 P4-D1), ruled by Davide on 2026-12-02 |
| D-70 | This document as first written: "every run writes the orders it issued to a demand trace, a hashed file", with no format | The format is fixed: a canonical JSON Lines file whose SHA-256 is the trace's identity; every run records its issued orders, and writes the file when the environment has an artifacts directory | Plan 3, Task 45 ("Amendments from plan 3") |
| F-14, E-07 | This document as first written: stated among the plant's rules | Rules of the generic fleet layer, which the plant uses unchanged; content unchanged, with the refinements of W69 (F-14) and W62 (E-07) | W47, W48 (plan 1, Task 9); "Amendments from plan 3" |
| G-36 | The residual cycle of two-lane backbones as amended by W71 and W72, without the vehicles each scenario puts on a backbone | The counts measured in plan 3, Task 37: SR-01 and SR-02 one vehicle per backbone, SR-04 two, SR-03A four on backbones A and B; only SR-03A can form the residual | Plan 3, Task 37 (acceptance record, "Vehicles per backbone") |
| X-12 | This document as first written: validation checks that every network element is connected (G-30) and the compatibility of vehicles, services, parking areas and stations (F-04); a manual count below its estimate is a warning | Neither is a check of `validate`: the network is generated and its connection is tested; the compatibility is set by the builder. `validate` returns errors only; the warnings are the sizing report's | Plan 3, Tasks 34, 35 and 37, as built; corrected by Task 50 |
| F-33, F-13 | This document as first written: under free flow every rule that is not circulation still holds | F-13 is the exception: the service-node rule is not checked under free flow | Design §5.4 (plan 1's `View.on_service_node`); corrected by plan 3, Task 50 |
| F-24 | This document as first written: the rest slot's triggers are vehicle idle, parking place released, timer | The stock rest slots listen to no timer and also to `WAY_FREED` | W68 (plan 2's fix round); recorded by plan 3, Task 50 |
| R-06 | A deadlock diagnosis gives vehicles and missions, positions and loads, resources with their holders, attempts with their outcomes | As built it gives the vehicles, what each holds and requests, and the vehicles whose resolution was tried: an open deviation of the generic layer, not fixed | Plan 1's `ReservationController`; recorded by plan 3, Tasks 44, 49 and 50 |
| R-08 | This document as first written: a failed replication is measured over `[t_0, min(t_stop, t_1))` | Over `[t_0, t_stop]`, closed at the failure's instant | Simulatte's `observation_window`; plan 3, Task 46; corrected by Task 50 |
| M-10 | The travel inside a truck is counted once, apart from the drop-off | `PlantKPIs` does so; plan 1's `FleetKPIs` counts it in `time_service`: an open deviation of the generic layer, not fixed | Plan 3, Task 46 (review finding I1); recorded by Task 50 |
| M-10 | The travel inside a truck is counted once, apart from the drop-off; `PlantKPIs` does so and `FleetKPIs` does not (an open deviation) | For `FleetKPIs` the time on the truck bed is service time; `PlantKPIs` keeps the split by mission phase; one definition, stated in the guide | W87, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5) |
| D-02 | `appointment − issue ≥ k` and `actual_arrival ≥ issue`, as the intake first computed them | `appointment ≥ issue + k` and `appointment ≥ issue − deviation`, the forms in which D-11's formula computes the times; the differences refused orders that formula yields when `L = k` or the deviation equals minus the lead | W79, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5, finding B1) |
| §15, F-34 | W78's one queue by opening time with ties by request id, the ids numbering the requests in the order they open | The opening time of an A request is `PlantView.ready_at(pallet)`, of a B request `ShippingOrder.assigned_at`; ties go to retrieval first, then by pallet id for A and by order id and position for B: a stateless key read from the view, no counter; the plant has no request id | W86, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5) |
| G-36, G-38 | The residual stated with "none of the 450 runs" of the investigation's nine families deadlocking under `WaitOnly` with the aisle rule | The measured rates: none expected in SR-01, SR-02 and SR-04 as given (0 of 350); about 1 in 50 one-hour runs of SR-03A under random demand, of the shape of W71's first residual (also between a backbone node and a cross-aisle access); more with more vehicles through one gate; a failed replication reported apart and never averaged | W85, with W73's addition, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5) |
| G-34, G-38, F-34 | The node before a junction given as a backbone or cross-aisle node, with `L1` as the one-place exception; the view with no query of rows | The node before a junction can be a one-place service node, the dock node when a dock has one area, where two C vehicles deadlock without the row rule; the view answers `row_of`, `vehicle_row` and `held_rows`, and the reference policies keep the row rule for fleet C as for fleet B | W83, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5, T1) |
| D-72, F-22 | W76 as first ruled: a slot reads the demand's laws and never a realisation, a rule kept by convention only | What a policy may read is the view's listed queries and the listed fields of the objects they return, anything else being outside the benchmark; the links of the plant's holders, a fleet and the plant's rules to the coordinator or production are private; the demand trace keeps recording an order's deviation at its issue | W80, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5, finding I2) |
| M-13 | This document as first written: no measure of a standstill; a run that stands still to its horizon is reported as a completed run | M-13: the age of the oldest traffic wait open at the window's end and the time since the last mission concluded; a stuck wait to the horizon is not a `stalled` failure in 0.19.0 and is listed for the release after, with the measurement it needs | W82, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5, finding I6) |
| R-08, AC-34 | This document as first written: a run that fails before `t_0` has an empty window "with every count 0" | The counts of `PlantKPIs` are 0; `FleetKPIs` and `TrafficKPIs` report nothing, since the window was not observed (a count of a window that was observed is 0, W81) | W81, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5, finding I3) |
| G-35 | This document as first written: silent on two vehicles of one fleet moving between the parking area and the station | The parking and station swap is a known limit under `WaitOnly`, pinned, with its rate and `StandardTrafficPolicy` as what resolves it; the generic claim rule for a dead-end branch is not changed in 0.19.0 | W84, the coordinator on Davide's delegation, 2026-12-07 (review of stage 5, finding T2); the line added by plan 4, Task 60 |
| X-24 | This document as first written: X-20 gives the forms and their parameters, not how a form is drawn | The method of `random.Random` that draws each form, the order of `triangular`'s arguments, one conversion of the parameters; a policy's index `floor(random() × n)`, one draw per question | Plan 4, P4-D2 and the ruling on helpers of 2026-12-07 ("Amendments from plan 4") |
| D-22, D-44, D-45 | This document as first written: the methods named, with no rule on sums, on `sample`'s population or on the order of the subset | The methods of the stream and no other; every sum of floats `math.fsum`; `sample` over the indices 1 to Z, the subset in increasing index; D-45's X-06 check on each profile's weights and on the probabilities; weights saved as decimal text | Plan 4, P4-D1 (W53); D-45's check added after the review of Task 53 |
| D-43 | This document as first written: silent on a class given in `skus` in automatic mode | A class that differs from this rule's is a configuration error naming both; nothing is reassigned | Plan 4, P4-D7 |
| §2.2, D-48, D-49 | This document as first written: what is saved listed, not where; "an edit requires a new calibration" without a test of staleness | The saved profiles, the construction record and the calibration record are fields of the configuration with origin `computed`, written by `prepare_demand`; a calibration carries a fingerprint and the generator refuses one that is stale, a changed target or an edited concentration | Plan 4, P4-D3; the refusal of a changed target or concentration ruled at the review of Task 54 (D-48 and D-50 bind) |
| D-51 | This document as first written: popularity `Σ_i p_zi × pallet_share_i`, ties by profile index, silent on how the popularity is computed | Popularity computed exactly from decimal text, so that a tie is exact | Ruled at the review of Task 52 (the companion's "ties by profile index" binds) |
| D-47 | This document as first written: the ranking "by expected pallet share" and notices "ties included", silent on how the shares are computed | The ranking and the notices over the exact shares of the saved profiles; shares within X-06's tolerance (1e-12) tied, each run of ties in master order; never ordered by the floats of the summary | Plan 4, as built (the notices' tolerance); findings M1 and M2 of plan 4's acceptance review (the ranking, this line) |
| D-48 | Plan 4 as built: the calibration's fingerprint over `Q` and the profiles only, so an edit of `base_alpha_min` and the search's parameters went unseen | In simplified mode the fingerprint also covers `base_alpha_min`, `base_alpha_max`, `scale_alpha_min`, `scale_alpha_max`, `max_iterations_alpha` and `mono_tolerance`, defaults filled; staleness tested through the fingerprint, not by recomputing | Finding I1 of plan 4's acceptance review, with the controller's ruling (2026-12-08) |
| D-49 | Plan 4 as built: the construction record not compared with the configuration, so an edit of `profile_seed`, the shares or the construction's bounds kept the old profiles | The record compared with `profile_seed`, `code_shares`, the master order, `pallet_shares`, `class_share_ratio`, `profile_count`, the per-SKU bounds and `max_profile_attempts`; a stale construction refused by the check and by `prepare_demand`; `share_split_concentration` and bounds that keep every degree not checked | Finding I1 of plan 4's acceptance review, with the controller's ruling (2026-12-08) |
| D-52 to D-54 | This document as first written: the search and its record without an order of the end checks or a record for no search | The ends evaluated first, an end within tolerance accepted (lower first), bisection as P4-D6; the record's interval, ends and steps where no search runs | Plan 4, P4-D6; the record without a search ruled at the start of plan 4's stage 6 |
| D-60 | This document as first written: a composer "supplied", its output checked "as in D-02" | Passed to `builtin_demand`, identity and version equal to the record's, no registry, declared shares for the sizer; `q = Q` checked by the intake; only an integer zero removed; malformed output raised by the generator | Plan 4, P4-D4 and P4-D5 |
| §15 | This document as first written: "route distance" and "the smaller index" undefined; storage and retrieval answering one candidate; the registry as the table | Distances are lengths, ties within 1e-9; indices by fleet position, creation ordinal, query order, (dock, area), never id text, plan 1's stock slots excepted; helpers answer every candidate and draw once per question; the registry's seventeen names in nine slots | Plan 4, P4-D11 to P4-D14 and the ruling on helpers of 2026-12-07 |
| §15, §16.3 | W78 with W86: the first request that can be served is served | Within one question a request passed over for the aisle rule reserves the aisles that blocked it against younger requests; nothing kept between questions | W88, the coordinator on Davide's delegation, 2026-12-07, with the coordinator's rulings on its scope at the review of Task 56 |
| F-34 | W59 and W83: rows held, "no vehicle waits for a row" | When B and C rows and the aisles are released and which trigger asks again; a wait for the junction that names a free zone is not a wait for the row; a deadlock bears on F-34 only when a vehicle of its cycle holds a lane zone | Plan 4, P4-D16; the coordinator's rulings at the review of Task 56; the classifier corrected at the review of Task 57 |
| G-38 | The known limits of an aisle zone as plan 3 measured them | A route that crosses a rack aisle (`aisle_crossing`) can deadlock under `WaitOnly` with a waiter for that aisle; no rule added in 0.19.0 | Plan 4, Task 56 (its legality benchmark); recorded as a `WaitOnly` limit by the coordinator, 2026-12-07 |
| G-36, G-38 | The rates measured with plan 3b's test policies (W85) | Measured again with the named policies: none in 401 runs of SR-03A-D, in the 450 runs and on SR-04 as given; failures with more vehicles a fleet, all resolved under `StandardTrafficPolicy` | Plan 4, Task 57 ("Amendments from plan 4") |
| D-49 | This document as first written: the initial targets "as exact decimal text" | The targets and the code shares as the decimal when it terminates, else as the ratio `p/q` in lowest terms (a target of 1/3 has no finite decimal, and a rounded one would not equal D-42's target, which the check of a stale construction compares exactly); the record as plan 4 built it, unchanged | Final review, finding C3 (2026-12-08) |
| M-14 | This document as first written: no measure of the production lines; the time a line waits for a pick-up computed only by a benchmark | M-14: per line, the fraction of W in which a finished pallet waits on the line's stand for its pick-up, and its mean over the lines (`PlantKPIs`' `<line id>:pickup_wait_share` and `pickup_wait_share`) | W92, the coordinator on Davide's delegation, 2026-12-08 (final review, finding I4) |
| M-15 | This document as first written: the orders completed only as those of `O_W` (M-02), so a plain count of the orders completed in the window was not a KPI | M-15: the orders whose `loading_end` is in W, whatever their deadline (`PlantKPIs`' `orders_completed`); M-02's completed orders are `orders_due_completed`, its definition unchanged | W101 and W108 (the rename), the coordinator on Davide's delegation, 2026-12-10 and 2026-12-11 (G3 of the interactive review; A14 of the scoped review) |
| A-30, T-08 | Design W44: orders, the yard and their events recorded by events that touch no entity, so a trace's state held no order and no truck in the yard | T-08: the plant's coordinator (kind `plant_coordinator`) records the yard, the open orders and the counts `completed` and `completed_late`; `order.staged` and `order.loaded` added; orders stay plain objects | W100, Davide, 2026-12-10 (D6 and G9 of the interactive review); built by review round B |
| S-41, S-42 | W99: S-42 warned on every utilisation of S-41 at 0.85, the staging areas counted from the release among them; that value is above 1 in SR-01 by design and in the realistic example, with 1 late order of 707 under `AssignAtRelease`, and below 0.85 in the plant measured to collapse | `staging` reported and not warned; two values added and warned at 0.85: the staging areas from the retrieval start (`min(k, T_B)` before the appointment) and the rack aisles (one active mission per aisle, W77); each warning of the two says what it assumes | W107, the coordinator on Davide's delegation, 2026-12-11 (I8 of the scoped review) |

## Amendments from plan 3

Written on 2026-12-07 by the last task of plan 3 (Task 50), on the code of `f592cf7d`. Plan 3 built this document's
rules except the built-in demand generator (§5.2 to §5.7, D-10 to D-60, of which plan 3 builds only the bounds of D-12
and the mean of D-13) and the named reference policies of §15, which are plan 4's; where a rule names a reference
policy, plan 3's tests run the test policies of `tests/intralogistics/plant/policies.py`, which choose as the
reference policies do for SR-01's first order (the acceptance record of plan 3,
`specs/research/2026-12-02-warehouse-3-acceptance.md`, "The test policies choose as the reference policies"). Each
addition and each correction below has a line in Appendix A.

### What was checked

The rules amended while the plans were written, each against the code and its tests:

| Rule | Amended by | As built |
|---|---|---|
| G-34 | W37 | Holds. Each row's zone has the row's 13 nodes and the 12 pairs between them, capacity 1, hold-back; the junction is a service node (`test_ac49_sr01_network`: six lane zones) |
| A-22 | W37, W70 | Holds as its note says. On the plant's two-lane backbones a waiter stands on the node before the junction, and on the junction only for the connector once the leaver has left the access node (`assert_w70` in `test_backbones.py`); no rule establishes it beyond the zone |
| F-13 | W37, W56 | Holds under `congestion`, with the exceptions of design §5.4. Corrected: it is not checked under free flow (below). The aisles' accesses are service nodes too (W72) |
| G-36 | W39, W71, W72 | Holds: backbone nodes admit 2 and their arcs pass; the end aisles of a transverse warehouse are two-lane. Added: the vehicles per backbone (below) |
| G-37 | W52 | Holds: the builder gives every speed profile a battery degradation of 1 |
| F-21 | W50 | Holds: production assignment, then admission, once per settle pass in `before_round`; the five slots in the order written; admission checked at once after an area assignment |
| F-24 | W55, W59, W77 | Holds for the plant's four slots (`AREA_ASSIGNMENT_TRIGGERS`, `MISSIONS_AB_TRIGGERS`, `MISSIONS_C_TRIGGERS`, `CHARGING_TRIGGERS`). Corrected: the rest slot's triggers (below) |
| §2.2 | W45 | Holds: `composition` is validated only when present, and no run of plan 3 reads it |
| §15 | W54, W57 | `ThresholdThenFull` and `ShortestDistanceRouter` are plan 1's, as written. The named plant policies are plan 4's. Corrected: the note on `StayInPlace` (below) |
| §16.1, AC-06, AC-07 | W37 | Hold: AC-06's B vehicle waits on `B:4`, the node before the junction `B:3`; AC-07 is four tests, one per case |
| G-38 | W72 | Holds: SR-01's `aisle:W0` has 8 nodes and 7 pairs; in SR-03A each aisle zone has its six verticals and four pairs; no corridor is derived over an aisle; `PlantInvariants` checks one vehicle per zone |
| F-34's neighbourhood | W77, W78 | The aisle rule is built in the test policies (on by default) with `AISLE_LEFT` and the view's `aisle_of`, `vehicle_aisle` and `held_aisles`; W78's order of service is plan 4's |
| F-34 | W59, W83 | The view answers `row_of`, `vehicle_row` and `held_rows` (a row is free at the instant of `ROW_LEFT` raised by the vehicle leaving it; `test_rows.py`); the example's and the guide's policies keep the row rule for fleets B and C, the test policies do not, and plan 4's named policies carry it. Without it two C vehicles deadlock at a dock with one area: the review's case (seed 7144, three vehicles a fleet, the test policies) and a two-vehicle case of SR-03A are pinned, and with the rule both run to their horizon |
| D-72, F-22 | W76, W80 | Hold: `PlantView.config` shows the configuration with its demand laws, and no view shows a deviation or an actual arrival before the truck arrives (`test_ac14_compared_runs_face_identical_demand`, `test_ac41_the_view_shows_no_future_and_no_stream`); no public field of anything the view returns reaches a realisation of the demand before its event, the environment excepted, which is out of bounds by W80 (`test_w80_what_a_policy_may_read_reaches_no_realisation_of_the_demand`). Open, for plan 4: F-22's occupancies of nodes other than the rows and aisles (`vehicle_row`, W83; `vehicle_aisle`) are not a query of the view |
| §16.3 | W72 | No static value of SR-03A-S moved: the end aisles already had their width, and two-lane is a capacity and a passing rule. The values that moved are capacities, passing arcs and zones of `test_sr03a_network`, listed in the acceptance record |

### D-70 to D-72: the demand trace as built (plan 3, Task 45)

- **What is recorded.** The plant records every order it issues, in memory, as `plant.demand_trace`, a
  `DemandTrace(skus, orders)`: the master order of the configuration's SKUs and the orders by sequence number, 1, 2,
  ... without gaps. An order at or after the end of the run is neither issued nor recorded (D-70).
- **The file.** "Every run writes" of D-70 reads: every run records; the file is written when the environment has an
  artifacts directory (`env.artifacts_dir`), as `demand-trace.jsonl` there. The plant makes the directory, writes the
  header at activation and appends one line at each issue, closing the file each time, so a run stopped by an error
  leaves the orders it issued. A managed run collects its artifacts only after a successful run, so a failed
  replication's trace file is not kept by the experiment.
- **The format,** fixed: UTF-8, lines ended by a line feed, no other whitespace. Line 1 is the header
  `{"schema":"simulatte.demand-trace","skus":[...],"version":1}`. Each following line is one order,
  `{"appointment":...,"composition":[["S1",4],["S2",2]],"deadline":...,"deviation":...,"issue":...,"profile":null,"sequence":1}`:
  keys sorted, separators `,` and `:`, every time a JSON number in the shortest text that reads back as the same float
  (a time given as the integer 600 is written `600.0`, and `-0.0` as `0.0`), every count an integer, the composition in
  the order's order (D-01), `profile` the profile index or `null`. Nothing else is in the file: no generator, seed or
  policy.
- **The hash.** The bytes are a function of the orders alone, so the trace's identity is `sha256:` followed by the
  SHA-256 of the file's bytes, equal on every interpreter and under every hash seed. Reading refuses any byte that is
  not canonical (whitespace, reordered keys, another spelling of a number) with a `ValueError` that names the first
  such line, so a file's hash is always its trace's.
- **Replay (D-71).** `build_plant(..., demand=trace)` refuses, before anything is built, a trace whose SKUs differ
  from the configuration's master order; it then issues the trace's orders at their times through the checks of D-02
  and calls no generator and no factory. Its own trace at the end equals the given trace cut at its horizon, byte for
  byte. A trace keeps no horizon: a replay to a longer horizon issues only the recorded orders.
- **Draws.** The pinned bytes are those of SR-01's fixed demand; a demand drawn through `random.Random` is not pinned
  across interpreters or platforms (D-04, W91).

### F-14 and E-07: rules of the generic layer

F-14 (a mission or a charge confirmed for a vehicle on a move to park or out of the way ends the move at the first node
where the vehicle can stop) and E-07 (a charge naming a full station records a request in its queue) are rules of the
generic fleet layer, built by plan 1 (Task 9; design W47, W48). The plant adds nothing to them and their content is
unchanged. Two rulings of the generic layer refine them: a move interrupted for a mission does not stop on a junction
of the row that the mission's first travel enters (W69, for F-14), and a vehicle whose request is queued at a full
station is only moved off a service node by the rest slot, never sent to park (W62, for E-07's "the rest slot is asked
for it as for an idle vehicle").

### G-36: the residual cycle and the vehicles on each backbone

The residual of two-lane backbones needs three or four vehicles on one backbone. The counts, from the fleets and their
interfaces (plan 3, Task 37):

| Scenario | Backbone A | Backbone B | Backbone C | Can the residual form? |
|---|---|---|---|---|
| SR-01, SR-02 | 1 (fleet A) | 1 (fleet B) | 1 (fleet C) | No |
| SR-03A | 4 AB vehicles, shared over A and B | the same 4 | 2 (fleet C) | Yes, on A or B |
| SR-04 | 2 (fleet A) | 2 (fleet B) | 2 (fleet C) | No |

Under separate management fleets A and B keep to their own interfaces, and fleet C to backbone C, the rows' right side
and the docks. Two of the residual's three examples stay pinned as deadlocks (four vehicles head-on across two backbone
nodes; a row's waiter whose junction is full); the third no longer forms on the plant's networks (W72). The same
shape forms on the two-place nodes of a cross aisle: with the aisle zones alone, 8 of 150 runs of SR-03A's three
families in the aisle investigation still deadlocked under `WaitOnly`, each the first example on the internal cross
aisle (two vehicles on `X0:1` and two on `X0:0`); with the aisle rule of the test policies (W77) none of the 450 runs
of its nine families did. The 450 runs are the investigation's seeds, and that count is not a property of the plant
(W85, from the review of stage 5, which ran the same policies on other seeds). None of the pinned examples was run
under `StandardTrafficPolicy`.

The rates to claim under `WaitOnly`, the reference traffic policy of SR-01 to SR-04 (W85), with the aisle rule on, are
those the review measured, and a failed replication is reported apart and never averaged:

- None is expected in SR-01, SR-02 and SR-04 as given: 0 of 350 runs in the review.
- About 1 run in 50 of one hour of SR-03A under random demand (1 of 50, seed 7112, at 3512.1 s, and the same run in the
  6-hour family). It is the first residual of W71, four vehicles head-on across two two-place nodes, here between the
  backbone node `B:5` and the access `H1:out` of the internal cross aisle (`AB-1` and `AB-2` on `B:5` asking for
  `H1:out`, `AB-3` and `AB-4` on `H1:out` asking for `B:5`). The aisle rule does not bear on it.
- More with more vehicles through one gate: with 4 vehicles a fleet in SR-03A (8 AB, 4 C), the aisle rule of the test
  policies and a row rule of the review's own added to them for fleets B and C (before W83 put the row rule in the
  example's and the guide's policies), 2 of 50 runs failed, again two and two head-on between `H1:out` and `X0:1`.

### Corrections

Each was contradicted by what was built, and is corrected where it stands, with this reason.

- **§15 and W75: `StayInPlace`.** The note said that the stock rest policy is invalid in the plant whenever a vehicle
  is on a service node and fails by construction. It does not. On a service node under `congestion` the stock slot
  answers no `Stay`: it sends the vehicle to the node of the standard search, the node of a parking area of its fleet
  when one has a place (`simulatte.intralogistics.policies`, the stock rest slots). What is invalid is a `Stay` for a
  vehicle on a service node, which a rest slot of the user's may answer. The decision of W75 stands, for a truer
  reason, which has one half for each mode. Every plant mission ends on a service node. Under `congestion` the slot
  never stays in place and behaves as a parking policy. Measured by Task 50 with the test policies (acceptance record,
  Gates): SR-01 with `StayInPlace` as its rest slot has the digest of SR-01 with `NearestParking`; SR-03A completes the
  same seven orders at the same instants, every rest decision a move to a parking area and none a `Stay`, but it is
  another run with another digest, since with two parking areas the standard search does not always choose the one
  `NearestParking` does (40, 28 and 14 moves to the three areas against 37, 32 and 14). Under free flow the slot does
  stay in place, since nothing obliges a vehicle to move off a service node there, and with the aisle rule that stops
  retrieval (next point). This is a correction of the wording of a ruling of the coordinator, recorded as such.
- **F-33 and F-13: free flow.** F-33 said that every rule that is not circulation holds under free flow. F-13 does not:
  the service-node rule is checked only under a traffic controller that controls occupancy (design §5.4). Under free
  flow a `Stay` on a service node is accepted and a vehicle may rest in an aisle, a row or at a dock.
  `test_ac37_free_flow_keeps_every_rule_but_circulation` asserts the rules F-33 lists and not F-13. What follows for a
  policy that reads the held aisles, measured by Task 50: SR-01 under free flow with the stock `StayInPlace` and the
  test policies' aisle rule runs to its horizon without a failure and completes no order, the A vehicle resting in the
  aisle between its missions (with `NearestParking` it completes its three orders at SR-01's instants).
- **X-12: what validation checks.** `validate` makes neither the connectivity check (G-30) nor the compatibility check
  (F-04). The network is generated, and that it is connected is a property of the generator, checked by tests (SR-01,
  SR-03A, AC-13 and 200 random plants in `test_network.py`) and not by `validate`; the compatibility is set by the
  builder. It returns errors only; the warnings of S-40 and S-42 are in the sizing report, and the notices of D-32 and
  D-47 are the built-in generator's. (Amended in the fix round after the review of stage 5, 2026-12-07: it also
  returns the G-36 warning for a transverse warehouse under `congestion` with `cross_aisle_capacity` 1.)
- **F-24: the rest slot's triggers.** The stock rest slots answer no `Wait` and listen to no timer; they listen also to
  `WAY_FREED`, raised for a vehicle they kept when another vehicle releases what blocks it (W68). A rest slot that
  answers `Wait` adds the timer to its own triggers.
- **D-02: the check of the times (W79, 2026-12-07).** The intake first tested `appointment - issue >= k` and
  `appointment + deviation >= issue` as differences and sums in floats. D-11 computes `appointment = issue + L`; for
  `L = k` (SR-01: lead 1200 s, `k` 1200 s) `fl(issue + L) - issue` falls short of `k` by the rounding of the sum for
  some issue times (637 of 5,951 orders of 1,000 seeded one-hour runs, and 464 of those runs hold one), and for a
  deviation equal to minus the lead `fl(fl(issue + L) + deviation)` falls below `issue` in the same way, so the intake
  refused orders that D-11's own formula yields. It now tests `appointment >= issue + k` and
  `appointment >= issue - deviation`: a float sum is monotone in each operand, so `fl(issue + L)` passes both for every
  `L >= k` and every deviation `>= -L`. An order that passes by that rounding has an `actual_arrival` below its `issue`
  by at most half a unit in the last place of its appointment (a few units in the last place of the issue when the
  issue is small), and is carried out unchanged: its truck arrives at the issue. Likewise `release = appointment - k`
  can fall below `issue` by the same rounding; the coordinator releases such an order at once, so `OrderReleased.release`
  can be below the instant of the event.
- **R-08: the window of a failed replication** is `[t_0, t_stop]`, closed, not `[t_0, min(t_stop, t_1))`: the events
  at the failure's instant belong to the run.
- **R-08 and AC-34: a failure before `t_0` (W81, 2026-12-07).** R-08 and AC-34 said that the window is empty "with
  every count 0". As built, only the counts of `PlantKPIs` are 0 then. The collectors of the fleet layer follow the
  generic rule of W81, a count is 0 for a window that was observed and absent for one that was not: for a run that
  fails before the warm-up, `FleetKPIs` and `TrafficKPIs` report nothing (`test_ac34_no_order_due`, which asserts that
  the fingerprint holds no KPI outside `coordinator/`). A failure at exactly `t_0` closes an observed window, and their
  counts are 0 (`test_count_kpis_of_a_run_that_fails_at_the_warm_up_are_0`).

### Open deviations, recorded and not fixed

Both are in code of the generic layer that plan 3 leaves as plan 1 built it (plan 3's own generic changes are the
keyword `no_corridor` of `ReservationController`, W72, and the diagnosis kept in `experiments/results.py` and
`execution/store.py`):

- **R-06.** The diagnosis of a `deadlock` gives the instant, the vehicles, the resources each holds and requests and
  the vehicles whose resolution was tried; it gives no missions, positions, loads or outcome per attempt.
- **M-10.** Plan 1's `FleetKPIs` counts the travel inside a truck in `time_service`, since the vehicle's state stays
  `service` through the phases of a truck service. `PlantKPIs` follows M-10 for a mission's service time and distances.
  (Settled by W87, 2026-12-07: M-10 is amended to what is built, and this is no longer a deviation.)

## Amendments from plan 4

Written on 2026-12-08 by the last task of plan 4 (Task 60), on the code of `dd9ed5a2`. Plan 4 built the built-in
demand generator (§5.2 to §5.7: `plant/draws.py`, `profiles.py`, `construction.py` and `generator.py`) and the named
reference policies of §15 with their registry (`plant/reference.py`), and ran the reference scenarios with named
policies only (the acceptance record of plan 4, `specs/research/2026-12-02-warehouse-4-acceptance.md`). Each addition
and each correction is marked where it stands, "(Amended by plan 4 …)" or "(Added by plan 4 …)", and has a line in
Appendix A. No rule of plans 1 to 3 changed its content: what plan 4 adds states what the plan's decisions (P4-D1 to
P4-D18) and the rulings of its building fixed and the companion left open.

### What was checked

The rules amended while the plans were written and by the rulings of 2026-12-06 and 2026-12-07, each against the code
of plan 4 and its tests (paths under `tests/intralogistics/plant/`):

| Rule | Amended by | As built |
|---|---|---|
| D-04, R-05 | W53 (P4-D1), ruled by Davide on 2026-12-02 | Holds, and worded by what was measured in W91 (2026-12-08). The generator and the construction draw with the methods of `random.Random` that D-22, D-44 and D-45 name, from their streams, and re-implement none; every sum of floats is `math.fsum`. An `ast` check holds the five modules to it (`test_draws.py`: no module-level function of `random`, no `env.rng`, a `random.Random` constructed only by `construction.py`, no built-in `sum` of floats). No test pins a draw across interpreters: the pinned digests of SR-01, SR-02 and SR-03A come from fixed demand, and the drawn run is compared only within one process and across hash seeds (`test_named_scenarios.py::test_r05_*`). Observed once on bigboss (the record's "Demand across interpreters"): AC-31's plant (SR-01 with automatic profiles, interarrival exponential(600)), `run.seed` 20261129, gave the same saved profiles and the same demand trace, `sha256:99395afe…`, on CPython 3.12.8, 3.14.3 and 3.15.2 and PyPy 3.12.15; one seed and five orders, which is no guarantee for another seed or plant |
| R-02 | Plan 3 (streams), plan 4 (P4-D14) | Holds. The generator's four streams are `demand.interarrival`, `demand.composition`, `demand.lead_time` and `demand.deviation`, reached through `DemandContext.stream`; `build_plant` gives each slot that defines `attach` its stream `policy.<slot>` once (`test_registry.py::test_build_plant_attaches_the_policy_streams`), and a second `attach` raises (P4-D14). The states of the demand streams are equal at the end of runs under two controllers (`test_generator.py`) |
| F-24 | W55 (P4-D8), W59 (P4-D16), W77 | Holds: the mission trigger sets hold `PLACE_FREED`, `ROW_LEFT` and, for A and B, `AISLE_LEFT`, and C holds `MISSION_REVOKED`; the reference mission policies listen to them. In SR-02 the first A mission is confirmed at 814.1 s, the instant `A-1` leaves its station (`test_named_scenarios.py::test_sr02_runs_to_its_horizon_with_named_policies`, Review Focus 4) |
| §15, charging row | W54 (P4-D9, P4-D10) | Holds: the registry's `ThresholdThenFull` and `EnergyAware` are plan 1's classes, unchanged (on 2026-12-10, W97: `EnergyAware` by its name, with no reserve, takes a reserve that `build_plant` derives from the plant; the class is unchanged) |
| §15, §16.1, routing name | W57 (P4-D13) | Holds: every registry name is its class name, one per class; the routing reference is `ShortestDistanceRouter` (`test_registry.py::test_every_name_of_the_registry_resolves_to_its_class`) |
| F-34 | W59 (P4-D16), W83 | Holds: both mission policies never assign a staging-side position in a row held for the chosen vehicle (`view.row_of`, `view.held_rows`), `ByAssignmentNearestVehicle` for fleet C as `ByAppointmentNearestVehicle` for fleet B; the pinned C deadlock at a dock with one area does not form with the rule (`test_reference_missions.py::test_the_row_rule_keeps_fleet_c_out_of_the_dock_deadlock`). No wait for a row (`held` or `gated`) in the suite's 40 legality worlds, the benchmark's 1,000, the 450 runs of P4-D18 and the 401 of the SR-03A survey. Added: when each kind of row is released, and what "waits for a row" counts (F-34, amended) |
| F-34's neighbourhood, §15 | W72's second half as W77, W78, W86, W88 | Holds as `ByAppointmentNearestVehicle`: one queue by the key `(opening time, 0, sequence, position)` for B and `(opening time, 1, ordinal)` for A, built afresh at each question; a slot or pallet in an aisle held for the vehicle is passed over; W88's reservation within a question (`test_reference_missions.py::test_w88_the_reservation`, `::test_a_reserved_aisle_refuses_a_younger_b_request`, `::test_a_refusal_for_the_row_alone_reserves_nothing`). SR-01's first order matches its hand chronology under W88, 165 events with no difference (`test_named_scenarios.py::test_ac55_sr01_order_1_with_named_policies`). Added to §15: W88 and the readings of its building |
| §15, `StayInPlace` | W75 | Holds: not in the registry; a user may pass it as an object |
| D-72, F-22 | W76, W80 | Holds: the reference policies read only the view's listed queries and the documented fields of what they return (the `ast` check of `test_draws.py::test_w80_the_policy_modules_read_only_the_view_and_draw_by_random`); `RandomNearestSlot` reads fleet A's speeds from `view.config` (W76) |
| D-02 | W79 | Holds: the generator computes `appointment = issue + L` as the float sum and nothing else, so the intake accepts every lead `L ≥ k` (`test_generator.py::test_w79_a_lead_equal_to_k_never_breaks_d02`); SR-01's drawn runs, lead 1200 s equal to `k`, issued every order |
| M-13 | W82 | Holds: every measurement of plan 4 records `traffic_wait_open_max` and `time_since_last_mission`, and the runs that stood still are read one by one (the record: none a standstill of the plant; lulls of the drawn demand, plants too small for their demand) |
| G-34, G-38 | W83 | Hold: the one-place dock node before row 2's junction is where the pinned C deadlock forms; the named C policy keeps the row rule |
| G-35 | W84 | Holds: the swap's minimal case deadlocks under `WaitOnly` in each of its three delays and is resolved under `StandardTrafficPolicy` (one deadlock, victim `B-2`); in the review's `sr04-battery` family 1 of 30 runs under `WaitOnly` is the swap, none under the standard policy. Appendix A gains the line this rule lacked |
| G-36, G-38, rates | W73, W85 | Measured again with the named policies (below) |
| §15, F-34, §16.3 | W86 | Holds: the key above, read from the view; no request object, id or counter |
| M-10 | W87 | Holds: SR-04's mission times are `PlantKPIs`' (the record's "SR-04 measurements") |
| §16.4 | P4-D17 | Holds: the reference policies scan the view's queries linearly; SR-04 measured to `t_1` on three seeds, with and without a trace, under both traffic policies and under the profiler; the policies' `decide` is 18.8 % of a profiled traced run (the record) |

### G-36 and G-38: the rates with the named reference policies

The rates of "Amendments from plan 3", under G-36, were measured with plan 3b's test policies. With the named
reference policies, under `WaitOnly` and the aisle zones (the acceptance record of plan 4):

- SR-03A-D: 0 failures in 201 runs at a constant interarrival of 300 s and 0 in 200 runs under random demand
  (interarrival exponential(300); seeds 9960200 to 9960599 and AC-53's 20261129). It would occur with probability
  about 1.8 % if the named policies failed 1 run in 50, so their rate is likely below W85's figure, which stays the
  reading of the test policies; a one-sided 95 % upper bound on it is about 1.5 %. The review's 50 seeds of SR-03A
  under random demand give none either.
- The aisle investigation's nine families, 450 runs (its seeds): none fails. SR-04 as given, three seeds to `t_1`:
  none fails and no deadlock is met.
- More vehicles: SR-04 with four vehicles in each fleet, three lines and six docks fails in 30 of 30 runs, every one
  W71's first residual on backbone C beside a dock or on backbone A; four AB vehicles under shared management in
  SR-04 fail in 4 of 30 (one residual, three of the `aisle_crossing` relative of G-38); SR-04 with a battery of
  0.1 kWh, 1 of 30 (the swap of G-35). Under `StandardTrafficPolicy` none of the runs of these three families fails,
  nor any of the 943 runs of the 22 families measured under it.
- The legality worlds (drawn plants of 1 to 3 vehicles a fleet, 4 hours): of the 266 with `congestion` under
  `WaitOnly`, 5 deadlock under `AssignAtRelease` in every world (three of W71's first residual, two `aisle_crossing`);
  of the 258 under `StandardTrafficPolicy`, none. Run again on 2026-12-10 with the area assignment drawn (544 worlds
  `AssignAtRelease`, 456 `AssignAtRetrievalStart` with no margin and the first free area, W96 as first built; not run
  again under W103 and W111), the same congested worlds give 5 deadlocks under `WaitOnly`, none
  under `StandardTrafficPolicy` and no illegal run: 1 in the worlds with `AssignAtRelease` (`aisle_crossing`) and 4 in
  those with `AssignAtRetrievalStart` (two of W71's first residual, one `aisle_crossing`, and one of three vehicles, the
  same mechanism at a two-place node: two vehicles on a two-place backbone node wait for the zone of a rack aisle that a
  third holds while it waits for a place on that node to leave by; seed 9961320, which completes under `AssignAtRelease`
  and under `StandardTrafficPolicy`, and which has its counterpart under `AssignAtRelease` in seed 7340110).

`WaitOnly` stays the reference traffic policy of SR-01 to SR-04 (W85); a failed replication is reported apart and
never averaged.

### After the acceptance review

The fix after plan 4's acceptance review (2026-12-08) amended three rules where they stand, each with its line in
Appendix A:

- **D-48.** A prepared configuration ignored later edits of `base_alpha_min`, `base_alpha_max` and the search's
  parameters: the factory's check accepted them and the run drew demand from the old concentrations. The fingerprint
  now covers them in simplified mode, so the check refuses the calibration and `prepare_demand` calibrates again
  (`test_generator.py::test_check_refuses_a_calibration_made_under_other_parameters`).
- **D-49.** It ignored later edits of `profile_seed`, the code and pallet shares, `class_share_ratio` and the
  construction's bounds, and `prepare_demand` kept the old profiles and measured deviations against the old targets.
  The record is now compared with the configuration and a stale construction is refused by both
  (`::test_check_refuses_a_construction_made_under_other_parameters`,
  `::test_prepare_demand_refuses_a_stale_construction`). `share_split_concentration` is not checked, nor a change of
  the per-SKU bounds that keeps every recorded degree: the record holds no value for them, and plan 3's
  `ConstructionRecord` is not extended in 0.19.0.
- **D-47.** The ranking was ordered by the summary's floats, so a tie of the targets was ordered by rounding; it is
  now ordered by exact shares with ties in master order (`::test_d47_the_ranking_keeps_master_order_in_a_tie`,
  `test_demand_report.py::test_d47_the_ranking_orders_a_tie_by_master_order`).

### Open, and for whom

- **Davide.** P4-D5 deserved his ruling and has none of its own; it stands as built. W88 and the rulings of the
  stage that built plan 4 (the acceptance record's Decisions) were taken by the coordinator on his delegation or by
  the stage's controller and are his to overturn.
- **A later release.** An index in the reference policies (P4-D17): the storage scan of `RandomNearestSlot` and the
  view's scan of every issued order in `PlantView.orders()`, whose cost grows with the horizon; either must keep its
  choices and ties and pass a comparison against the linear version (§16.4). A rule for routes that cross a rack aisle
  (G-38's `aisle_crossing`). The swap of G-35.
- **Not verified.** Whether drawn demand agrees or differs between interpreter versions in general: the record holds
  one observation, in which it agreed (D-04 above), and W91's measurement of 21 seeds of two configurations, equal on
  five interpreters of one platform and different between two platforms; D-04's statement stands. Plant runs with vehicles of
  positive length.
