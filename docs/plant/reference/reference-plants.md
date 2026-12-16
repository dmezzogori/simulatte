# Reference plants

The plant package ships five complete configurations, the reference plants. This page says what each is for,
gives its main figures, and holds a table of measured results that you can check an installation against.

Use them as a starting point for a plant of your own, and as the plants on which a comparison of policies can be
named and repeated. They are test data, small enough to check by hand or built to load one part of the model.
They are not a recommended plant.

| Function | Plain name | What it is for |
|---|---|---|
| `sr01_config()` | the small reference plant | the smallest complete plant: every rule on one line, one aisle, one dock |
| `sr02_config()` | the small reference plant with batteries | charging: the small reference plant with an active battery |
| `sr03a_config()` | the transverse reference plant | the other warehouse orientation, a cross aisle, shared fleets, several vehicles on one backbone |
| `sr03b_config()` | the transverse reference plant with nine docks | a layout in which the docks are taller than the warehouse |
| `sr04_config()` | the load reference plant | a month of drawn demand on a warehouse of 960 slots |

The pages of this section use the plain names, and give the function on first use. In the tables below the five
are headed Small, With batteries, Transverse, Nine docks and Load.

Each function returns a new `PlantConfig` with every count given. Change one like any
[configuration](configuration.md):
`sr01_config().with_overrides({"fleets.N_B": 2, "network.parking_capacity.B": 2})`.

## What the five have in common

- **No configuration chooses a policy.** Name the policies when you build the plant, for instance the
  [reference set](policies.md#the-reference-set).
- **Fixed compositions.** Every order has the same composition, made by `FixedComposer`, so build the plant with
  `demand=builtin_demand(composer=FixedComposer())`. To draw compositions from profiles instead, replace
  `demand` as [automatic profiles](demand.md#automatic-profiles) shows.
- **Point vehicles.** Every vehicle has a `vehicle_length` and a `min_gap` of 0.
- **The same vehicles.** Speeds of 1 m/s loaded and unloaded, accelerations of 0.5 m/s², pick-ups and drop-offs
  of 4 s, lifting and descent at 0.5 m/s.
- **The default pallet and distances**: a pallet of 0.8 by 1.2 by 1.5 m, and 5 m for each of `d_1`, `d_2` and
  `d_3`.
- **Congestion on**, with `node_capacity` 1.

## Main figures

| | Small | With batteries | Transverse | Nine docks | Load |
|---|---|---|---|---|---|
| Warehouse | longitudinal | longitudinal | transverse | transverse | longitudinal |
| Modules `N_x` by `N_y`, levels | 2 by 1, 2 | 2 by 1, 2 | 2 by 2, 2 | 2 by 2, 2 | 10 by 4, 4 |
| Internal cross aisles | 0 | 0 | 1 | 1 | 0 |
| Rack slots, rack aisles | 24, 1 | 24, 1 | 48, 2 | 48, 2 | 960, 4 |
| Lines | 1 | 1 | 3 | 3 | 2 |
| Docks, areas for each | 1, 2 | 1, 2 | 2, 1 | 9, 1 | 2, 2 |
| Vehicles `N_A`, `N_B`, `N_C` | 1, 1, 1 | 1, 1, 1 | 2, 2, 2 | 2, 2, 2 | 2, 2, 2 |
| Fleets A and B | separate | separate | shared | shared | separate |
| Fleet C | shared | shared | shared | shared | shared |
| Battery | inactive | active | inactive | inactive | inactive |
| Order size `Q`, composition | 6: 4 of S1, 2 of S2 | as small | as small | as small | 33: 22 of S1, 11 of S2 |
| An order every | 600 s | 600 s | 600 s | 600 s | 3600 s on average, exponential |
| Lead time | 1200 s | 1200 s | 1200 s | 1200 s | uniform, 2 to 4 days |
| Loading allowance | 600 s | 600 s | 600 s | 600 s | 7200 s |
| `k` | 1200 s | 1200 s | 1200 s | 1200 s | 7200 s |
| Warm-up, observation | 0, 1 hour | 0, 1 hour | 0, 1 hour | 0, 1 hour | 7 days, 30 days |
| Network nodes | 124 | 124 | 148 | 469 | 345 |

The seed of every configuration is 20261129, and the trucks' deviation is a constant 0.

## The small reference plant

`sr01_config()` is the plant that the [geometry page](geometry.md#the-plant-at-a-glance) draws. In its hour, orders
are issued at 600, 1200, 1800, 2400 and 3000 s, with appointments 1200 s later and deadlines 600 s after those.
Two orders are due in the hour: the third has its deadline exactly at the end of the run, which is outside the
window.

Its staging areas are saturated by design. The sizer's nominal `staging` utilisation is 1.246: under
`AssignAtRelease` an area is held for about `k` plus the loading time, while an order arrives every 600 s and
there are two areas. The first two orders get an area at their release and the others wait for one. It is a
functional plant of one hour, not a steady state.

[Sizing](sizing.md) uses it as its example: left without its counts, the sizer computes them back.

## The small reference plant with batteries

`sr02_config()` adds an active battery to the small reference plant: `E_max` 1 kWh, 0.0001 kWh for each metre,
charging at 0.001 kWh/s, and an initial charge of 0.20. It needs a charging policy.

With `ThresholdThenFull` and its default threshold of 0.2, every vehicle starts at the threshold and is sent to
charge before any mission. The route from a parking area to its station is 11 m, so a vehicle arrives with
0.1989 kWh and charges for 801.1 s.

## The transverse reference plant

`sr03a_config()` is the small reference plant with a transverse warehouse of 2 by 2 modules and one internal cross
aisle, three lines, two docks of one staging area each, and two vehicles in each fleet with A and B shared: four
`AB` vehicles on the backbones of interfaces A and B.

It is the reference plant in which [deadlocks on a backbone](../explanation/traffic.md#a-backbone) can form,
since they need three or four vehicles on one backbone. The measured results below run it with an order every
300 s instead of 600 s: `sr03a_config().with_overrides({"demand.order_interarrival_time": Dist.constant(300)})`.

`sr03b_config()` is the same plant with nine docks. Its docks are 28 m tall against the warehouse's 24 m, so the
warehouse is the part that is centred. It exists to check that layout and is not among the measured results.

## The load reference plant

`sr04_config()` has full truckloads of 33 pallets, about one an hour, for 30 days after a warm-up of 7 days:
about 880 orders. Its nominal utilisations are all below 0.65, so its service is at its ceiling: with the
reference set every order due is completed on time, whatever the seed.

Because of that, the completed orders and the lateness do not tell policies apart on this plant.
[Which KPIs separate policies](kpis.md#which-kpis-separate-policies) lists those that do. A run to its horizon
takes several minutes.

Its demand is drawn, so its orders for a seed can
[differ between platforms](demand.md#the-built-in-generator).

## Measured results

Check an installation against these tables. They give the [reference set](policies.md#the-reference-set) on four
plants, under both area assignment policies, each with the seed of its configuration, 20261129. Every run uses
`WaitOnly`, and `ThresholdThenFull` for the small reference plant with batteries. The load reference plant is run
to 14 days, a warm-up of 7 and a window of 7, so that the script takes a few minutes.

To reproduce it, from a checkout of the repository:

```bash
uv run --all-extras python benchmarks/plant_reference_table.py --seeds 20261129 --out table.md
```

The script runs each plant in a fresh process and exits with a status other than 0 when a run does not complete.
It prints the runs with the hash of each demand trace, then two wide tables of KPIs, and no wall time, so two
runs on one machine print the same bytes. The three tables below hold the figures of those two, with the rows in
the script's order and each plant under its plain name.

**Orders and trucks**

| Plant | Area assignment | Orders due / completed | Late share | Lateness mean / max (s) | Yard wait mean (s) |
| --- | --- | ---: | ---: | ---: | ---: |
| small | AssignAtRelease | 2 / 2 | 0.000 | 0.0 / 0.0 | 0.0 |
| small | AssignAtRetrievalStart | 2 / 2 | 0.000 | 0.0 / 0.0 | 0.0 |
| with batteries | AssignAtRelease | 2 / 2 | 0.000 | 0.0 / 0.0 | 0.0 |
| with batteries | AssignAtRetrievalStart | 2 / 2 | 0.000 | 0.0 / 0.0 | 0.0 |
| transverse | AssignAtRelease | 5 / 5 | 0.000 | 0.0 / 0.0 | 0.0 |
| transverse | AssignAtRetrievalStart | 5 / 5 | 0.000 | 0.0 / 0.0 | 0.0 |
| load | AssignAtRelease | 181 / 181 | 0.000 | 0.0 / 0.0 | 46.8 |
| load | AssignAtRetrievalStart | 181 / 181 | 0.000 | 0.0 / 0.0 | 44.4 |

**Missions, stock and the lines' wait**

| Plant | Area assignment | Mission time A / B / C (s) | Rack stock mean / max (pallets) | Line's wait for a pick-up (share) |
| --- | --- | --- | ---: | ---: |
| small | AssignAtRelease | 26.0 / 56.8 / 42.1 | 1.6 / 6 | 0.259 |
| small | AssignAtRetrievalStart | 26.3 / 56.0 / 42.1 | 3.6 / 6 | 0.248 |
| with batteries | AssignAtRelease | 26.1 / 56.8 / 42.1 | 1.6 / 6 | 0.319 |
| with batteries | AssignAtRetrievalStart | 26.5 / 56.0 / 42.1 | 3.2 / 6 | 0.307 |
| transverse | AssignAtRelease | 52.1 / 56.3 / 58.1 | 9.6 / 18 | 0.247 |
| transverse | AssignAtRetrievalStart | 51.8 / 60.8 / 58.1 | 11.2 / 18 | 0.256 |
| load | AssignAtRelease | 36.2 / 102.0 / 56.7 | 16.5 / 99 | 0.136 |
| load | AssignAtRetrievalStart | 36.2 / 101.5 / 56.7 | 21.4 / 103 | 0.136 |

**Fleets and traffic**

| Plant | Area assignment | Utilization by fleet | Traffic waits | Energy consumed / charged (kWh) |
| --- | --- | --- | ---: | --- |
| small | AssignAtRelease | A 0.267 / B 0.516 / C 0.220 | 0 | - |
| small | AssignAtRetrievalStart | A 0.265 / B 0.461 / C 0.220 | 0 | - |
| with batteries | AssignAtRelease | A 0.272 / B 0.523 / C 0.227 | 0 | 0.2668 / 2.4033 |
| with batteries | AssignAtRetrievalStart | A 0.270 / B 0.468 / C 0.227 | 0 | 0.2506 / 2.4033 |
| transverse | AssignAtRelease | AB 0.563 / C 0.378 | 49 | - |
| transverse | AssignAtRetrievalStart | AB 0.582 / C 0.378 | 51 | - |
| load | AssignAtRelease | A 0.206 / B 0.542 / C 0.287 | 2823 | - |
| load | AssignAtRetrievalStart | A 0.206 / B 0.539 / C 0.287 | 2906 | - |

No run has a stuck wait or a deadlock, resolved or unresolved: the script prints 0 for each in every row.

**The demand of each run.** The script prints the hash of each run's demand trace:

- small, with batteries: `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c`
- transverse, an order every 300 s: `sha256:650d33fca500bb1e9c04386fc7dcf92bc93cb0263b1a7c4622939193d67618c2`
- load, to 14 days: `sha256:ddc8ea1a8f90fc5826b7400611c52e7ad5d4a31dda0445523bca4e5aeab447e1`

### What to expect on another machine

Check the hash first: it says whether the demand was the same.

- **The first three plants** have a demand with no random draw, so their hashes are the same on every platform and
  interpreter, and their figures should agree with the table to the digits printed.
- **The load reference plant** draws its demand. Its hash is the same across interpreters on one platform and can
  differ on another platform. Where it differs, the orders differ, and so do the counts and the means. Expect the
  pattern and not the digits: no failure, no deadlock, no late order, A, B and C missions of about 36, 102 and 57
  s, a line's wait of 0.1 to 0.15 of the window, and a few pallets more in the rack under `AssignAtRetrievalStart`.

The tables were measured on macOS on arm64 with CPython 3.14. A figure that differs where the hash, the platform
and the interpreter are equal is a difference in the plant or in your configuration, and is worth reporting.

### Reading it

In every pair of rows the orders due and completed are the same and none is late, so the two area assignment
policies differ in times, waits and stock. Under `AssignAtRetrievalStart` the rack holds more, and the trucks of
the load reference plant wait less in the yard. These are single runs of a few orders each, not a measurement of the
policies: compare policies over replications.
