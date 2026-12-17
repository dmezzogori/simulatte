# Reference plants

The plant package ships five complete configurations, the reference plants. This page says what each is for,
gives its main figures, and holds a table of results that you can check an installation against.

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
  `demand` as [automatic profiles](profiles.md#automatic-profiles) shows.
- **Vehicles with a body.** Every vehicle has a `vehicle_length` of 2.0 m, a `vehicle_width` of 0.8 m and a
  `min_gap` of 0.5 m, and the network has a `passing_speed` of 0.5 m/s: a vehicle slows to it on an arc where it
  passes an oncoming one. To run a plant with [point vehicles](#point-vehicles) instead, override them.
- **The same vehicles.** Speeds of 1 m/s loaded and unloaded, accelerations of 0.5 m/s², pick-ups and drop-offs
  of 4 s, lifting and descent at 0.5 m/s.
- **The default pallet and distances**: a pallet of 0.8 by 1.2 by 1.5 m, and 5 m for each of `d_1`, `d_2` and
  `d_3`.
- **Congestion on**, with `node_capacity` 1.

### Point vehicles

A point vehicle has no length, gap or width, and two vehicles pass on a two-lane strip at no cost in time. Give a
plant such vehicles by overriding the fleets' body and the passing speed:

```python
from simulatte.intralogistics.plant import sr01_config

point_vehicles = {
    **{f"fleets.{fleet}.{name}": 0 for fleet in "ABC" for name in ("vehicle_length", "min_gap")},
    **{f"fleets.{fleet}.vehicle_width": None for fleet in "ABC"},
    "network.passing_speed": None,
}
config = sr01_config().with_overrides(point_vehicles)
```

The benchmark scripts of [Checking an installation](#checking-an-installation) take the same overrides with
`--point-vehicles`. The vehicles' body changes the traffic of the plants with several vehicles, so the results below
are those of the plants with their bodies.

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
since they need three or four vehicles on one backbone. [Checking an installation](#checking-an-installation)
runs it with an order every 300 s instead of 600 s:
`sr03a_config().with_overrides({"demand.order_interarrival_time": Dist.constant(300)})`.

`sr03b_config()` is the same plant with nine docks. Its docks are 28 m tall against the warehouse's 24 m, so the
warehouse is the part that is centred. It exists to check that layout and is not among the plants of that check.

## The load reference plant

`sr04_config()` has full truckloads of 33 pallets, about one an hour, for 30 days after a warm-up of 7 days:
about 880 orders. Its nominal utilisations are all below 0.65, so its service is at its ceiling: with the
reference set every order due is completed on time, whatever the seed.

Because of that, the completed orders and the lateness do not tell policies apart on this plant.
[Which KPIs separate policies](kpis.md#which-kpis-separate-policies) lists those that do. A run to its horizon
takes several minutes.

Its demand is drawn, so its orders for a seed can
[differ between platforms](demand.md#the-built-in-generator).

## Checking an installation

The script below runs the [reference set](policies.md#the-reference-set) on four of the plants, under both area
assignment policies, each with the seed of its configuration. Run it from a checkout of the repository and compare
what it prints with this section:

```bash
uv run --all-extras python benchmarks/plant_reference_table.py --seeds 20261129 --out table.md
```

Every run uses `WaitOnly`, and `ThresholdThenFull` for the small reference plant with batteries. The transverse
reference plant runs with an order every 300 s, and the load reference plant to 14 days, a warm-up of 7 and a
window of 7, so that the script takes a few minutes. The script exits with a status other than 0 when a run does
not complete.

**The demand.** The script prints the hash of each run's [demand trace](demand.md#the-demand-trace). Check it
first: it says whether the demand was the same.

| Plant | Hash of the demand trace |
|---|---|
| small, with batteries | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` |
| transverse | `sha256:650d33fca500bb1e9c04386fc7dcf92bc93cb0263b1a7c4622939193d67618c2` |
| load | `sha256:ddc8ea1a8f90fc5826b7400611c52e7ad5d4a31dda0445523bca4e5aeab447e1` |

**The results.** Each row is one run, in the script's order, with each plant under its plain name. The script
prints these figures among others, in two wider tables.

| Plant | Area assignment | Orders due / completed | Mission time A / B / C (s) | Rack stock mean / max (pallets) | Traffic waits |
| --- | --- | ---: | --- | ---: | ---: |
| small | AssignAtRelease | 2 / 2 | 26.0 / 56.8 / 42.1 | 1.6 / 6 | 0 |
| small | AssignAtRetrievalStart | 2 / 2 | 26.3 / 56.0 / 42.1 | 3.6 / 6 | 0 |
| with batteries | AssignAtRelease | 2 / 2 | 26.1 / 56.8 / 42.1 | 1.6 / 6 | 0 |
| with batteries | AssignAtRetrievalStart | 2 / 2 | 26.5 / 56.0 / 42.1 | 3.2 / 6 | 0 |
| transverse | AssignAtRelease | 5 / 5 | 53.5 / 58.4 / 61.9 | 9.6 / 17 | 67 |
| transverse | AssignAtRetrievalStart | 5 / 5 | 53.6 / 60.2 / 61.9 | 11.2 / 18 | 64 |
| load | AssignAtRelease | 181 / 181 | 36.6 / 102.5 / 60.6 | 16.7 / 101 | 4706 |
| load | AssignAtRetrievalStart | 181 / 181 | 36.7 / 102.2 / 60.6 | 21.6 / 101 | 4763 |

No run has a late order, a stuck wait or a deadlock.

**What must agree.**

- **The small, with batteries and transverse plants** have a demand with no random draw. Their hashes are the
  same on every platform and interpreter, and their figures agree with the table to the digits printed.
- **The load reference plant** draws its demand. Its hash is the same across interpreters on one platform and can
  differ on another platform. Where it differs, the orders differ, and so do the counts and the means. Expect the
  pattern and not the digits: no failure, no deadlock, no late order, and a few pallets more in the rack under
  `AssignAtRetrievalStart`. A run on another seed can report a stuck wait that ends before the run does. That is
  not a failure.

A figure that differs where the hash is equal is a difference in the plant or in your configuration, and is worth
reporting.

These are single runs of a few orders each, not a measurement of the policies: compare policies
[over replications](../how-to/run-an-experiment.md).
