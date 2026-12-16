# The plant warehouse model

`simulatte.intralogistics.plant` is a first version of a warehouse benchmark: the finished-goods warehouse of a production plant, built from one configuration, run with the policies you write or choose by name, and measured by one set of KPIs. Production lines make pallets for the orders of trucks; three fleets of vehicles carry them into a block of multi-level racks, out of it into staging areas of three rows, and from there into the trucks at the docks. The library fixes the physical rules, the network and the measures. Every decision those rules leave open is taken by a slot that you fill, and the library checks it before it applies it.

This guide shows how to build the reference plant (SR-01 of the companion specification), plug in a policy of your own, run replications and read the KPIs, and states plainly where the model is known to fail or has not been tested. It covers a plant whose policies you write, or choose by name from the registry of reference policies ([Reference policies](#reference-policies)), and whose demand is the built-in generator ([The built-in demand generator](#the-built-in-demand-generator)), a generator of your own or a recorded trace. [The plant tutorial](../tutorials/plant-warehouse.md) walks through the two example scripts, [`plant_reference.py`](../examples/intralogistics.md#plant-reference) and [`plant_user_policy.py`](../examples/intralogistics.md#plant-user-policy), from a configuration to a compared experiment. All APIs are unstable. The plant is in 0.19.0 and later; 0.18.0 has none of it. The base install (`pip install simulatte`, or `uv add simulatte`) is enough for everything in this guide, experiments included; the extras (`plot`, `rl`, `studio`) are for plots, the gymnasium wrapper and Studio. To use a checkout of the repository, see [Trying a checkout from another project](https://github.com/dmezzogori/simulatte/blob/main/CONTRIBUTING.md#trying-a-checkout-from-another-project).

Rules are cited by their ids in parentheses. `G-36`, `A-31` and `F-34` are rules of the companion specification, `specs/2026-12-02-plant-warehouse-model.md`, which is the normative reference for every formula, default and rule; `W71` and the like are decisions of the design, `specs/2026-12-02-warehouse-design.md`, section 4. The plant is built on the fleet layer: read [Pallets, positions and missions](../intralogistics/explanation/pallets-holders-missions.md) and [Decision slots, the coordinator and the controller](../intralogistics/explanation/decision-round.md) first; the network, lanes and traffic are in the [intralogistics guide](../intralogistics/index.md) and the [layout guide](../intralogistics/explanation/layouts.md).

```python
from simulatte.intralogistics.plant import (
    PlantConfig,
    size,
    validate,
    build_plant,
    plant_environment,  # configuration, sizer, builder
    PlantController,
    PlantView,
    DemandTrace,
    Order,  # slots, view, demand
)
```

Neither `import simulatte` nor `import simulatte.intralogistics` loads the plant package, and nothing in the generic layer imports it.

## A first plant

The script below is a whole plant run, copied and run as it stands. It builds SR-01 ([Reference configurations](#reference-configurations)): one production line, a longitudinal rack block of 24 slots (2 x 1 modules of 2 levels), one dock with two staging areas and one vehicle in each of the three fleets. Its orders are SR-01's own: one every 900 s instead of 600 s (SR-01's nominal staging utilisation at 600 s is 1.246 by design, and this script with 600 s in place of 900 s still completes its 14 due orders, none late), each of 6 pallets, 4 of SKU S1 and 2 of S2, from the composer `fixed` that the configuration names, which is why the demand is `builtin_demand(composer=FixedComposer())`; the demand drawn from profiles is in [Automatic construction](#automatic-construction). Every slot is filled by a name from the registry of [reference policies](#reference-policies), the plant is built and run for three simulated hours, and the script prints the orders issued and completed, two KPI counts of the orders completed (`orders_due_completed` of the orders due, and `orders_completed`, which differ from each other and, for `orders_due_completed`, from the first count, as explained below the output), the share of the completed orders that were late and the utilisation of each fleet. The model, its slots and its KPIs are explained in the sections that follow.

Three lines of the script record the run for Studio: the import of `TraceRecorder` (line 3), its construction on the environment before `build_plant`, so that it sees the whole run, and `env.close()` after `plant.run()`, which completes the file (`TraceRecorder(env, ...)` and `env.close()` carry comments). The trace is written to `plant_mini.simtrace` in the current directory. Open it with `simulatte view plant_mini.simtrace`, the same command on Windows, which needs the `studio` extra (`pip install "simulatte[studio]"`, or `uv add "simulatte[studio]"`); [Recording a trace](../observe/traces.md#record-a-run) describes the recorder.

The plant is in 0.19.0 and later ([the tutorial's checkout note](../tutorials/plant-warehouse.md#0-before-you-start) says how to install a checkout instead).

```python
"""A mini warehouse: SR-01's plant and orders, named policies, three hours, recorded for Studio."""

from simulatte import TraceRecorder
from simulatte.intralogistics.plant import (
    Dist,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)

# SR-01: one line, 24 rack slots, one dock, one vehicle per fleet, an order of 6 pallets (4 of S1, 2 of S2) per arrival.
# Two overrides: an order every 900 s, not 600 s (nominal staging utilisation 1.246), and a run of three hours.
config = sr01_config().with_overrides(
    {"demand.order_interarrival_time": Dist.constant(900), "run.observation_duration": 3 * 3600}
)
controller = plant_controller(
    area_assignment="AssignAtRetrievalStart",
    storage="RandomNearestSlot",
    retrieval="FifoPallet",
    missions_ab="OldestRequestNearestVehicle",
    missions_c="ByAssignmentNearestVehicle",
    rest="NearestParking",
    traffic="WaitOnly",
    routing="ShortestDistanceRouter",
)
env = plant_environment(config)
TraceRecorder(env, "plant_mini.simtrace", level="full")  # before the build, to record the whole run
plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
collectors = plant.attach_kpis()
plant.run()
env.close()  # the trace file is complete only after this; open it with `simulatte view plant_mini.simtrace`

kpis = collectors.plant.scalars()
orders = plant.orders()
print(f"t = {env.now:.0f} s; {len(orders)} orders issued, {sum(order.completed for order in orders)} completed")
completed, due = kpis["coordinator/orders_due_completed"], kpis["coordinator/orders_due"]
print(
    f"orders_due_completed {completed:.0f} of {due:.0f} due in the window, "
    f"orders_completed {kpis['coordinator/orders_completed']:.0f}"
)
print(f"late share {kpis['coordinator/late_share']}, mean lateness {kpis['coordinator/lateness_mean']} s")
for key, fleet in collectors.fleets.items():
    print(f"fleet {key}: utilisation {fleet.scalars()[f'fleet-{key}/utilization']:.2f}")
```

It takes about a second and prints:

```
t = 10800 s; 11 orders issued, 10 completed
orders_due_completed 9 of 9 due in the window, orders_completed 10
late share 0.0, mean lateness 0.0 s
fleet A: utilisation 0.17
fleet B: utilisation 0.37
fleet C: utilisation 0.24
```

The first line counts what `plant.orders()` lists: 10 of the 11 orders issued are complete (the eleventh, issued at 9,900 s, is not loaded by three hours). The second line gives two counts of the same run: `orders_due_completed` counts the completed orders whose deadline falls in the window, 9 of the 9 due, and `orders_completed` counts every order completed in the window, 10, which agrees with the first line because the warm-up is 0 ([The KPIs](#the-kpis)). The block has no Run button in the browser: the browser's Python cannot start the thread that writes the trace. The [examples page](../examples/intralogistics.md) continues with larger plants, up to [a realistic plant](../examples/intralogistics.md#plant-realistic) of 1,080 rack slots, four lines, six docks and 22 vehicles, with orders drawn from profiles, an active battery and `StandardTrafficPolicy`, whose counts the sizer computes from target utilisations with headroom.

## The model in outline

Pallets flow from left to right. A **production line** makes the pallets of an order one at a time; fleet **A** takes each from its line's stand into a free **rack** slot; fleet **B** takes a pallet for an assigned order from a rack slot into a position of that order's **staging area**; fleet **C** takes it from the staging area into the order's **truck** at the dock. Parking areas and charging stations lie below the layout, and the **yard** where trucks wait is outside the network.

| Term | Meaning |
|---|---|
| Order | A request for 1 to 33 pallets, loaded onto one truck; never split or merged |
| Batch | An order and one of its SKUs: the production of that quantity, on one line |
| Commitment | Membership of a pallet in an order, from the confirmation of its B mission until it is loaded |
| Reservation | An exclusive claim, by a confirmed mission, on a pallet's exit or on a destination position |
| Mission | One pallet from its position to a destination with one vehicle; type A (line to rack), B (rack to staging) or C (staging to truck) |
| Operational wait | A started mission that waits for something other than traffic; not an error |

**What is fixed.** The plant applies these rules itself, whatever the slots decide:

- *Production* (P-01 to P-07). An order becomes releasable at its appointment less `k`. Releasable orders are served by appointment, ties by sequence number. Each (order, SKU) pair is one batch, made on one line chosen at random among the free ones (stream `plant.line_choice`), one pallet at a time; the line starts the next pallet at the end of the pick-up of the previous one, even while the vehicle is still on the line's node, and is free when the batch's last pallet is picked up. A pallet that finds no free rack slot waits on its line, and the line waits with it. Production needs no goods, no vehicle and no area, and at the end of the run production in progress stays open.
- *Racks* (K-01 to K-06). Storage is single-depth and shared: any slot holds any SKU, one pallet at a time. All slots served from one aisle node, both sides and every level, share one exclusive service. Above the floor a drop-off lifts loaded, drops off and descends unloaded, and a pick-up lifts unloaded, picks up and descends loaded, at the constant vertical speeds of the fleet; horizontal and vertical motion never overlap. A slot is free, reserved (by a confirmed A mission) or occupied, and an occupied slot may carry an exit reservation of a B mission.
- *Staging* (A-01 to A-34). An order is assigned once to a free area and keeps it until its last pallet has been picked up. Positions are used column by column from the truck side (column 11 first), three rows to a column; a column opens for drop-offs when every drop-off expected in the previous one has happened, and fleet C empties the column nearest the truck that still has pallets to give. A position used and emptied is not used again for the same order. Each row is a lane: one vehicle in it at a time, entered and left by the same end. A B vehicle that has dropped off must leave the area. The grid is the same whatever `Q` is: three rows by eleven columns are 33 positions, a truckload, and the validator checks the pallet format against the whole grid even when `Q` is smaller (G-10, G-11), so SR-01's orders of 6 pallets use two columns of the 11. The staging areas do not follow the demand, as the rack does: the sizer computes the rack from the demand and `k` (S-20) and the docks from the trucks' times (S-10), and an area always has its 33 positions. SR-01's proportions are those of a functional scenario, small enough to check by hand, and not those of a real plant: its two staging areas are saturated by design, a utilisation of 1.25, and its rack holds 24 pallets.
- *The yard and admission* (T-01 to T-07). A truck arrives at its appointment plus a deviation and waits in a yard of unlimited capacity. Each dock admits trucks in the order in which their orders were assigned to its areas: a later truck never overtakes an absent earlier one. One vehicle is inside a truck at a time: a loaded C vehicle travels half the bed's length into the truck, drops the pallet off and travels back. A truck accepts only pallets of its order.
- *Departure* (T-07). The truck leaves, and its order is complete, when its last pallet is in the truck and the vehicle has exited, all at that instant and with no manoeuvring time; `loading_end` is that instant and the dock is free. At the end of a run a truck that holds all its pallets but whose vehicle has not exited is not complete.
- *Commitment* (C-04 to C-06). A pallet is committed to an order when its B mission is confirmed; production and A missions commit nothing; revoking a B mission releases the commitment, and a replacement swaps it.
- *When they apply* (F-21). Production assignment, then admission, once per settle pass after the physical updates of the instant and before any slot is asked.

**What a slot decides.** Which order gets which free area, and when; which rack slot a pallet goes to; which pallet serves an order; which vehicle takes which mission, now or queued; where an idle vehicle rests; when a vehicle charges; how traffic reacts and how routes are found. There is no default for any of them. `build_plant` lists every slot your controller leaves empty and builds nothing until the list is empty.

## The configuration

A `PlantConfig` describes one plant completely. It is a frozen tree of dataclasses, `demand`, `production`, `docks`, `warehouse`, `network`, `fleets` (with a `VehicleConfig` for each of A, B and C), `energy` and `run`, whose field names are the companion's parameter names (`N_docks`, `rack_span_positions`, `v_loaded`, `d_1`). Distances are metres, times seconds, speeds metres per second, energies kWh. A field that is `None` was not given. Every method that changes a configuration returns a new one.

Each value has an **origin**, kept in `config.origins`: *given* (by you), *default* (filled by `with_defaults()`) or *computed* (filled by the sizer). `config.origin("warehouse.pallet_front")` reads it (`given` for every path that has no entry in `origins`, a field that was never set included, so read `config.get(path)` with it: *given or absent* is `given` with a value of `None`), `config.get("fleets.A.v_loaded")` reads a value by its dotted path, `config.replace(path, value)` and `config.with_overrides({"energy.E_max": 2.0})` set values as given. An override key may write `__` for `.`, the form of a model parameter name (`energy__E_max`).

**Numbers.** A count is an `int` and a bool or a decimal is never rounded into one. Every other number is held as a `Decimal`, a float through its shortest text (`0.1` stays `0.1`), so the configuration, the sizer and the geometry never meet binary rounding.

**JSON.** `config.write(path)` and `PlantConfig.read(path)` use the file form: schema `simulatte.plant-config`, version 1, keys sorted, two-space indent, each number written as its own text, and an `origins` object that lists only the paths that are not given. An experiment declares that file as an input. `to_json`, `from_json`, `to_dict` and `from_dict` give the same form in memory; an unknown key anywhere raises `ValueError`.

**A hand-edited dependent default.** A few defaults depend on another value: `skus` on `sku_count` (and the reverse), `parking_capacity` on the fleet counts, `aspect_ratio` on the layout, `mono_sku_percentage` on the concentration mode. A value with origin *default* is recomputed whenever the value it depends on changes, and again whenever `with_defaults()` is called, which the validator, the sizer and the builder do. So if you edit one of them in a file that came from `with_defaults()`, remove its entry from `origins`, or your edit is replaced by the default. The block in [Try it](#try-it) shows it.

**Validation.** `validate(config)` returns every problem it finds, not the first, each with the parameter, the value, the violated constraint, the rule id and a severity (`error`, `warning` or `notice`; `validate` returns errors, and one warning: a transverse warehouse under `congestion` with `cross_aisle_capacity` 1, G-36; the sizer's warnings are `Problem`s too, and `size` carries the warnings of `validate` into its report). It never rounds or corrects a value. `build_plant`, `plant_geometry` and `Targets.from_config` raise `ConfigError`, which carries the problems, when one of them is an error. The checks include the pallet format against the staging grid and the truck bed (G-10), `L_min >= k` and `L_min + deviation_min >= 0` (D-12), parking capacities against the vehicles placed in them, and equal vehicle parameters for fleets A and B under shared management (F-02). Parameters of a mode you did not select are not checked.

### Reference configurations

The companion's reference scenarios are public configurations (W98): `sr01_config()`, `sr02_config()`, `sr03a_config()`, `sr03b_config()` and `sr04_config()` return SR-01 (the functional scenario of this guide: one line, a longitudinal warehouse of 2 x 1 modules with 2 levels, one dock with two staging areas, one vehicle in each fleet, an hour), SR-02 (SR-01 with an active battery), SR-03A and SR-03B (a transverse warehouse, two vehicles in each fleet; SR-03B with nine docks) and SR-04 (the load scenario, 30 days after a week's warm-up). Each is a new `PlantConfig` with every count given and the values of the companion's section 16, which the plant's tests import from here; they are test data, not a recommended plant. SR-01 has `EnergyConfig(battery="inactive")`, as do SR-03 and SR-04: vehicles use no energy and never charge, whatever the network holds, so the map of an SR-01 trace still draws the parking areas and the charging stations (they belong to the network whatever the battery) and no vehicle goes to one. Only SR-02 has an active battery. Of the plant examples, [`plant_realistic.py`](../examples/intralogistics.md#plant-realistic) is the one that charges (`battery="active"` with `EnergyAware`); [`plant_mini.py`](../examples/intralogistics.md#plant-mini), `plant_warehouse.py`, `plant_reference.py` and `plant_user_policy.py` are SR-01 with the battery inactive, and so is the plant of the first blocks below until they switch the battery on to show a failure and an experiment. To charge, set `energy.battery` to `"active"` with `E_max`, `consumption_by_meter` and `charging_rate`, and give the controller a charging policy. No configuration chooses a policy: name them when you build the plant, as [Reference policies](#reference-policies) does. Their orders come from the custom composer `fixed` (every order of SR-01 to SR-03 is [(S1, 4), (S2, 2)], of SR-04 [(S1, 22), (S2, 11)]), so a plant built from one is given `builtin_demand(composer=FixedComposer())`; `FixedComposer.record(*pairs)` writes the record of another fixed composition. Change one like any configuration, `sr01_config().with_overrides({"fleets.N_B": 2, "network.parking_capacity.B": 2})`, or replace its demand by the short form of [Automatic construction](#automatic-construction).

## Sizing

`size(demand, targets, base)` computes the counts that the base configuration leaves out (`N_docks`, `N_x` and `N_y` together, `N_lines`, `N_A`, `N_B`, `N_C`) and an estimate of the production lead `k`, from the mean demand and the target utilisations.

**`warehouse.search_radius`.** It has no default, and it is required when the sizer computes `N_x` and `N_y`: `size` reports an error without it (X-04, S-21). If you give `N_x` and `N_y` the sizer does not read it. It is a count of modules, 0 or more, and says how far the search for the warehouse's size looks around its estimate. From the capacity that the demand needs (S-20) the sizer counts the modules and estimates `N_x` and `N_y` as real numbers, from that count and the `aspect_ratio`. It then examines every integer pair from `search_radius` below the floor to `search_radius` above the ceiling of each estimate: with radius 0 the floor and the ceiling of each, up to four pairs, and with radius 1 one module further each way. Of the admissible pairs, those whose capacity is at least the one needed and that have more modules along the span than there are internal cross aisles, it takes the one with the fewest modules, the smaller `N_x` on a tie. `aspect_ratio` only guides the estimate, so the chosen pair need not have that ratio. If no pair is admissible the sizer reports the intervals it examined and fails: it never widens the search itself. The reference scenarios and the guide's scripts give 0, which is enough when the estimate lies near an admissible pair. Give 1 or 2 when the sizer finds none, or to let it consider a pair that is further from the aspect ratio and has fewer modules (the realistic plant gives 0 with an aspect ratio of 4, so that its rack has nine aisles rather than the seven of the pair with fewer modules that a radius of 1 finds). A count you give is left alone, and is warned about when it is below the nominal estimate (S-40; a `Problem` of severity `warning` in `report.warnings`, not an error of `validate`). The report also warns, once for each nominal utilisation at or above 0.85 (S-42; `sizing.UTILIZATION_WARNING_THRESHOLD`, the threshold the warning states): the resource, its value, the threshold, and that the formulas guarantee neither punctuality nor the absence of queues. A plant the sizer sized with a utilisation of 0.90 for its docks and 0.98 for fleet C was late under the named policies, so such a value is a reason to simulate the plant, or to lower the target utilisations so that the sizer adds capacity, before relying on it; [the realistic plant](../examples/intralogistics.md#plant-realistic) of the examples page is sized this way, its targets for the fleets and the docks one step of 0.05 below those that give the counts it once had by hand. The warning is only a warning: it changes nothing in the configuration and the sizing succeeds. The staging areas' utilisation assumes that an area is held from its order's release to the end of its loading, as under `AssignAtRelease` (S-41): under `AssignAtRetrievalStart`, the reference set's policy, an area is held for less time, so that value overstates it (S-42 never warns on `staging`, as said below). All arithmetic is exact: every decimal is the exact rational of its text, and a ceiling or a floor is never decided by a float (S-02); for SR-01 the sizer gives `k_reference` of exactly 484 s, where the same formula in binary floats gives 484.00000000000006, whose ceiling is 485.

`DemandSummary.from_config(base)` reads `Q`, the mean interarrival time, the lower bounds of the lead time and the deviation, and the mean production time. `Targets.from_config(base)` reads the utilisations. The `SizingReport` holds every input as decimal text (`inputs`), every intermediate value by the companion's name (`values`: `t_cycle_C`, `module_count`, `d_A`, `t_mission_B`, `k_reference`, ...), the candidate warehouse pairs with their capacities (`candidates`), the iterations of a `k` that was computed together with the warehouse (`iterations`), the mode of `k` (`k_mode`: given, estimated once or iterated), the nominal utilisations (`utilizations`), the warnings and errors, and the completed configuration (`config`, with origin *computed* on what it filled; `None` after an error). `report.ok` says whether it succeeded. The formulas are nominal: they use top speeds, ignore acceleration and congestion, and guarantee neither punctuality nor the absence of queues. A nominal utilisation of 1 does not mean no queue.

**The utilisations and their warnings.** `report.utilizations` holds, in this order, the lines, fleets `A`, `B` and `C`, the docks, and three values that read the staging areas and the rack (S-41). `staging` counts an area as held from its order's release, `k` before the appointment, to the end of loading, which is what `AssignAtRelease` does; `staging_from_retrieval` counts it from the retrieval start, the lesser of `k` and the sizer's nominal `T_B` before the appointment, a lower bound of the time an order holds an area under a policy that stages it by its appointment: `AssignAtRetrievalStart` starts at its own `T_B(q)`, which takes each term at its largest (394.8 s against the sizer's 267.8 s in SR-01, 3,278 s against 1,888.3 s in SR-04, 1,920.6 s against 995.5 s in the realistic plant), plus its margin, one more `T_B(q)` in the reference set (W103), so it holds an area longer; `aisles` counts each A mission as holding its rack aisle from its confirmation to its end and each B mission until its pick-up, since the named missions policies keep one active mission per aisle, over the number of aisles (one a module across the spans); `report.values` holds both terms, `t_aisle_B` and `n_aisles`. The report warns (S-42, severity `warning`, never an error) for each of them at or above 0.85 except `staging`; the warnings of `staging_from_retrieval` and `aisles` say what they assume. `staging` is reported and not warned because it does not tell a plant that keeps up from one that does not: under `AssignAtRelease` an order that finds no free area waits for one and then holds it for less. SR-01's staging areas are at 1.246 from the release by design, 0.469 from the retrieval start, and its one rack aisle at 0.5505, so its report has no warning. The realistic plant of the [examples](../examples/intralogistics.md) as first written (an order every 600 s, `k` of 4 hours, counts chosen by hand) had 2.2255 from the release, and under `AssignAtRelease`, the policy that value assumes, it had 1 late order of 707 over five seeds of a day; the same plant with `k` left to the sizer gets a rack of 2 x 2 modules, so two aisles carry every storage and retrieval: its `aisles` is 2.471 (0.959 for that plant as given, with seven aisles), its staging values are below 0.5, and over a day on seed 101 it completed 59 of 138 orders due, 56 of them late.

**Sizing again.** A count already in the configuration is kept whatever its origin, a computed one included (P3-D5): `report.config` sized again after a change of `Q`, a target or any other sizing input keeps the earlier counts and `k`, and only warns, naming the origin "computed by an earlier sizing" (S-40) when one is below its new nominal estimate. The counts are not recomputed. To resize, start from the unsized configuration, or set the counts back to absent: `config.with_overrides(dict.fromkeys(counts, None))` with the seven paths of the block in [Try it](#try-it) and `production.k` (a path set to `None` is absent again, so the sizer computes it; a dependent default such as `parking_capacity` follows the new counts). Dropping only the `origins` entries would leave the values in place as given.

A `k` that is omitted with the warehouse also computed is a fixed point; the sizer iterates at most `max_iterations_k` times from `k_initial` and fails, with its log, when a value repeats or the limit is reached. Nothing falls back to another value.

## Geometry and node ids

`plant_geometry(config)` returns a `PlantGeometry` in exact fractions, and `plant_network(geometry, config)` the network the builder declares, by one procedure for both orientations of the warehouse, any number of cross aisles, docks and areas. The origin is the bottom-left corner of the smallest rectangle that encloses the lines, the warehouse, the staging areas and the docks; x grows in the direction of the flow. The lines lie on x = 0, parking areas and stations below y = 0. Interface A lies between the lines and the warehouse, B between the warehouse and the staging areas, C between the staging areas and the docks. Each interface has a vertical **backbone** at its centre, with a base segment at y = 0, and every distance `d_1`, `d_2`, `d_3` must exceed 2 m because the accesses lie 1 m either side of it (G-31).

A longitudinal warehouse has its service aisles along x, a transverse one along y with two end aisles of its own that count in no `n_cross_aisles` (G-23). The `n_cross_aisles` internal cross aisles divide the modules along the span direction into `n + 1` blocks: with `N` modules each block gets `N // (n + 1)` and the first `N mod (n + 1)` blocks one more (4, 3, 3 for `N` = 10 and `n` = 2), counted from the left in a longitudinal warehouse and from the top in a transverse one (G-21). Staging rows are chains of an access node, 11 position nodes and an access node, with no arc between rows and none along the long sides of an area (G-34).

**Node ids.** The parts of an id are separated by `:`, and the ids are fixed:

| Id | Node |
|---|---|
| `L<i>` | production line `i`, from 1 |
| `<f>:<j>` | backbone node `j` of interface `f` (`A`, `B`, `C`), from y = 0 up; `<f>:base-` and `<f>:base+` its base ends |
| `P<f>`, `<f>:park` | the parking area of interface `f` and its path node |
| `S<f>`, `<f>:charge` | the charging station of interface `f` and its path node |
| `W<k>:<v>` | vertical `v` of service aisle `k`; in a longitudinal warehouse `W<k>:in` and `W<k>:out` are its accesses at the left and right edge |
| `X<m>:<k>` | the crossing of internal cross aisle `m` with aisle `k` |
| `H<h>:<k>`, `H<h>:in`, `H<h>:out` | transverse only: horizontal aisle `h` is 0 for the lower end aisle, then the internal cross aisles, then the upper end aisle; `H<h>:<k>` is the crossing of an end aisle with aisle `k` (a crossing with an internal cross aisle is `X<h-1>:<k>`), and `H<h>:in` and `H<h>:out` are the ends of every horizontal aisle |
| `SA<g>.<a>:<r>.<c>` | position of row `r`, column `c` (both from 1) of area `a` of dock group `g`; `SA<g>.<a>:<r>.in` and `.out` are the row's access nodes |
| `D<g>` | dock `g` |
| `lane:SA<g>.<a>:<r>` and `aisle:W<k>` | the zones of a staging row and of a rack aisle |

**Rows and columns.** `StagingArea.address(position)` returns `(row, column)` counted from 0, and `area.position(row, column)` takes the same: address `(0, 0)` is the node `SA0.0:1.1` and `(2, 10)` the node `SA0.0:3.11`. The node ids, and the order's `open_column`, `pick_column` and `column(position)`, count from 1.

Component ids are `line-L<i>`, `stand-L<i>`, `rack-W<k>`, `area-<g>.<a>`, `dock-D<g>`, `parking-<f>`, `station-<f>`, `fleet-A`, `fleet-B`, `fleet-C` (`fleet-AB` and `fleet-C` under shared management), `coordinator`, vehicles `A-1`, `B-1`, `C-1` (`AB-1`, `AB-2`, ... under shared management of A and B), and the trucks that are admitted during the run, `truck-order-<n>`. Every node of the network also has a role (`plant_network(...).roles`) and a capacity.

### Try it

The block below builds SR-01 from its file form (a dictionary here; `PlantConfig.read` reads the same thing from a file), validates it and a broken copy, shows an origin and the rule for a hand-edited dependent default, sizes the plant from the demand and prints the geometry and network that the builder will declare. SR-01 is the companion's functional scenario: one line, a longitudinal warehouse of 2 x 1 modules with 2 levels, one dock with two staging areas, one vehicle in each fleet and orders of 6 pallets every 600 s.

```python { .run }
from simulatte.intralogistics.plant import (
    DemandSummary,
    PlantConfig,
    Targets,
    plant_geometry,
    plant_network,
    size,
    validate,
)

vehicle = {
    "v_loaded": 1,
    "v_unloaded": 1,
    "acceleration": 0.5,
    "deceleration": 0.5,
    "t_pickup_base": 4,
    "t_dropoff_base": 4,
    "vehicle_length": 0,
    "min_gap": 0,
}
lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
constant = lambda value: {"form": "constant", "value": value}
config = PlantConfig.from_dict(
    {
        "schema": "simulatte.plant-config",
        "version": 1,
        "demand": {
            "skus": [{"id": "S1"}, {"id": "S2"}],
            "sku_count": 2,
            "Q": 6,
            "loading_time_allowance": 600,
            "order_interarrival_time": constant(600),
            "order_lead_time": constant(1200),
            "arrival_deviation": constant(0),
        },
        "production": {"pallet_production_time": 5, "N_lines": 1, "k": 1200},
        "docks": {"N_docks": 1, "staging_areas_by_dock": 2},
        "warehouse": {
            "warehouse_layout": "longitudinal",
            "N_x": 2,
            "N_y": 1,
            "n_levels": 2,
            "rack_span_positions": 3,
            "aspect_ratio": 0.5,
            "search_radius": 0,
        },
        "network": {"d_1": 5, "d_2": 5, "d_3": 5},
        "fleets": {
            "A": vehicle | lift,
            "B": vehicle | lift,
            "C": vehicle,
            "N_A": 1,
            "N_B": 1,
            "N_C": 1,
            "management_AB": "separate",
            "management_C": "shared",
        },
        "run": {"warm_up": 0, "observation_duration": 3600, "seed": 20261129},
    }
)
print("problems:", validate(config))
assert PlantConfig.from_json(config.to_json()) == config  # the file form loses nothing

# Validation lists every problem, not the first.
broken = config.with_overrides({"fleets.A.v_loaded": 0, "warehouse.N_x": None, "demand.Q": 40})
for problem in validate(broken):
    print(problem)

# Origins: a default is recorded as such, and a dependent default follows its source.
filled = config.with_defaults()
print(
    config.origin("warehouse.pallet_front"),
    "->",
    filled.origin("warehouse.pallet_front"),
    filled.get("warehouse.pallet_front"),
)
data = filled.to_dict()
data["network"]["parking_capacity"]["A"] = 3  # a hand edit of a dependent default ...
print(PlantConfig.from_dict(data).with_defaults().get("network.parking_capacity.A"), "(recomputed)")
del data["origins"]["network.parking_capacity.A"]  # ... survives once its origins entry is removed
print(PlantConfig.from_dict(data).with_defaults().get("network.parking_capacity.A"), "(kept)")

# The sizer computes the counts that SR-01 gives by hand, from the demand.
counts = (
    "production.N_lines",
    "docks.N_docks",
    "warehouse.N_x",
    "warehouse.N_y",
    "fleets.N_A",
    "fleets.N_B",
    "fleets.N_C",
)
base = config.with_overrides(dict.fromkeys(counts, None))
report = size(DemandSummary.from_config(base), Targets.from_config(base), base)
print(report.ok, report.k_mode, "k_reference", report.values["k_reference"], "capacity", report.values["capacity"])
print({path: report.config.get(path) for path in counts}, report.config.origin("warehouse.N_x"))
print([(c.N_x, c.N_y, c.capacity) for c in report.candidates])
print({key: round(float(value), 3) for key, value in report.utilizations.items()}, len(report.warnings))

# The geometry in exact fractions, and the network the builder declares.
geometry = plant_geometry(config)
network = plant_network(geometry, config)
print(geometry.X_warehouse, geometry.Y_warehouse, geometry.capacity, len(network.graph.nodes))
print(network.capacities["B:3"], network.roles["B:3"], network.capacities["W0:2"], "W0:2" in network.service_nodes)
print(sorted(network.zones))
```

The `search_radius` of 0 in the dictionary is read only by the sizer, in the part of the block where the counts are set to `None` ([Sizing](#sizing) says what it is); the plant is built with the counts it gives. The sizer reproduces SR-01's counts and its `k_reference` of 484 s, offers the pairs (2, 1) with 24 slots and (3, 1) with 36, and chooses the smaller; the staging utilisation of 1.246 from the release is SR-01's nominal value by design (at 600 s between orders it still completes its 14 due orders on time), and the block counts no warning, since S-42 does not warn on that value and every other is below 0.85. The warehouse is 5.9 m by 5.6 m with 24 slots (the block prints the exact fractions, `59/10` and `28/5`), the network has 124 nodes, a backbone node holds 2 vehicles and a rack node 1, and the zones are the six staging rows and the one aisle.

## Traffic: backbones, rows and aisles

Capacities are the same for every compared policy (G-36, R-04). Every node holds `node_capacity` vehicles (1 by default) except the places of a parking area or station, the nodes of the internal cross aisles and, in a transverse warehouse, of its end aisles (`cross_aisle_capacity`, 2 by default), and the nodes of the three interface backbones, which hold 2 whatever `node_capacity` says. A connection admits one vehicle at a time, shared by both directions; the arcs along cross aisles and between consecutive backbone nodes allow passing. `WaitOnly` is the reference traffic policy: a blocked vehicle waits, with no rerouting and no make-way move, so that a benchmark's reference runs do not depend on a deadlock-breaking heuristic. `StandardTrafficPolicy` stays selectable, and [Reference policies](#traffic-policies-under-the-reference-policies) gives what was measured under each.

**Service nodes** (F-13). Under congestion, a vehicle that has no started mission may not stay on a line node, a rack's aisle node (all the nodes of an aisle zone, `W<k>:in` and `W<k>:out` included), a staging position, a row's access node or its junction, a dock node, or a station node where it is not charging. The rest slot must send it to a parking area or to a node that is not a service node.

**Two-lane backbones** (G-36, W39). The three interface backbones carry the traffic of every fleet, so each node of a backbone holds two vehicles and each arc between consecutive backbone nodes allows passing. That breaks a cycle that a single lane closes: a vehicle waiting on a backbone node for a row, the vehicle leaving that row through the same node, and through traffic. With one lane the scripted cases of the tests deadlock; with two they do not. Two lanes do not make the network free of deadlock; see the limits below. **Vehicles are points and passing is free.** SR-01 to SR-04 give every vehicle a `vehicle_length` and a `min_gap` of 0, so a backbone node of two places holds two points, and passing on the arcs between backbone nodes costs nothing: no room, no time, no slowing. A real vehicle has a body, and passing costs it width and time; the model has neither, so its runs do not show what passing costs on a backbone. [Issue #115](https://github.com/dmezzogori/simulatte/issues/115) tracks vehicles with a body and a cost for passing. [The geometry limits against a vehicle's length](#traffic-backbones-rows-and-aisles) below says what is known of a positive `vehicle_length`.

**Rows are lanes** (G-34, A-22). Each staging row is a zone of capacity 1 with hold-back over its access nodes, its 11 positions and the pairs between them. A vehicle that finds the row held waits on the node before the row's junction (the backbone node that the access joins), never on the junction or the access node, so the row's way out stays free. Once the vehicle leaving the row has left the access node, the waiter may stand on the junction and wait there for the connector until the leaver reaches the junction (W70); that wait ends by itself.

**Rack aisles are exclusive blocks** (G-38, W72). Each service aisle is one zone `aisle:W<k>` of capacity 1 with hold-back over the aisle's non-crossing nodes (in a longitudinal warehouse its accesses and the slot nodes; in a transverse one the slot nodes). It is one zone for the whole aisle, not one for each block: with a zone for each block a vehicle in one block that asks for the next across an internal cross aisle, while another does the reverse, closes a cycle. One vehicle is in an aisle at a time, and a vehicle that finds it held waits outside it, on the node before the aisle's junction (a backbone node, or a node of a cross or end aisle), never on a node of the aisle. No traffic corridor is derived over an aisle's nodes (the builder gives them to `ReservationController(no_corridor=)`), nor over a row's; on the plant's networks that leaves no corridor at all. This is infrastructure and holds whatever the slots decide, so a policy cannot deadlock two vehicles inside an aisle. In a transverse warehouse the end aisles are two-lane like the internal cross aisles, so a vehicle held out of an aisle waits on one of them or on a backbone. That needs `cross_aisle_capacity` of 2: with 1 under `congestion` the SR-03A deadlock that the end aisles' capacity removes returns under `WaitOnly`; validation warns (rule G-36) and does not refuse the configuration.

**Free flow.** `congestion=False` selects `FreeFlowController`: vehicles never wait for one another in circulation, so node and arc capacities and lanes are not enforced and no deadlock occurs. The rules that are not circulation hold: one pallet per position, the exclusive services of rack nodes and trucks (a vehicle that arrives while another is served waits in `operational_wait`), one truck per dock, the places of parking areas and stations. **The service-node rule (F-13) is not checked under free flow**: a `Stay` on a service node is accepted, and the stock `StayInPlace` leaves a vehicle where its mission ended. A policy that reads `held_aisles` or `held_rows` then sees the aisle or row where that vehicle rests held for good, and a missions policy such as the one in [The first runs](#the-first-runs) stops serving that aisle (`held_aisles(agv)` leaves out the vehicle itself, so the other vehicles lose the aisle). **With `StayInPlace` under free flow the whole plant stops, and nothing says so.** In the policies of [The first runs](#the-first-runs) on SR-01 and its five orders, with `network.congestion` false, the run ends at its horizon with 24 A missions (the rack's 24 slots), no B or C mission, 0 of the 2 orders due completed, no failure and no warning. It is a standstill, not a failure (see [Failures](#failures)); `NearestParking` in the same run completes both orders.

**The geometry limits against a vehicle's length.** The reference scenarios use `vehicle_length` 0, point vehicles. A vehicle with a positive `vehicle_length` plus `min_gap` can break two assumptions of the network, and the plant does not check either; `validate` runs before the geometry exists. First, a row's junction to its first position is 3.3 m on every row and side of SR-01 to SR-04 (`d_2 / 2` or `d_3 / 2`, plus the margin and half a pallet): a vehicle whose length plus gap exceeds it holds the junction, and the backbone segment behind it, through the whole service at the first column. Second, a rest or make-way target whose last leg is shorter than the vehicle and comes from a node of capacity 1 (in SR-01 and SR-02, 12 segments of 1 m, each with its two arcs: the base pieces into `<f>:0` and the parking and station paths) can leave a vehicle with its tail on the node or segment that a waiting vehicle was asked to clear; the chain behind it then stands as a stuck wait to the horizon. The standard search checks the target node against the waiter's route and only the last leg's segment, zone or corridor against pending claims, so checking a layout for `length + min_gap` against its last legs is a heuristic, not a guarantee. Plant runs with vehicles of positive length have been built and activated, not run to a horizon in the tests.

## Known limits of traffic

These are properties of the model that you should expect to meet; each is pinned by a test or recorded with its evidence in the acceptance records (`specs/research/2026-12-02-warehouse-3-acceptance.md` for the plant and its test policies, `specs/research/2026-12-02-warehouse-4-acceptance.md` for the demand generator and the reference policies, with the data of its runs in `specs/research/2026-12-02-warehouse-4-data/`).

- **Three or four vehicles on one backbone can deadlock under `WaitOnly`** (G-36, W71, W73). Two-lane backbones break the cycle of a vehicle waiting for a row, the vehicle leaving it and through traffic; two waiters on one backbone node whose occupants both leave through it do not close a cycle with two lanes (with one lane they do). They do not make the network free of deadlock. Two examples are pinned as deadlocks: four vehicles head-on across two consecutive backbone nodes, each filled by two vehicles that wait for the other node, with no row at all, which rest moves alone can reach; and a row's waiter whose junction's second place is taken by through traffic when the row is freed. A third example, a backbone node filled by two vehicles that wait for a single-place neighbour that a third vehicle holds while it waits for that node, no longer forms in the plant, whose waiters stand off the backbone node; its hand-built run ends as a standstill and not as a failure. They need three or four vehicles on one backbone, which is possible in SR-03A (four AB vehicles on backbones A and B) and not in SR-01, SR-02 or SR-04. The first example also forms between a backbone node and the access of an internal cross aisle, which in SR-03A is the gate between the warehouse and the staging rows (`B:5` and `H1:out`: two vehicles on each node, each pair asking for the other node). `WaitOnly` is the reference traffic policy of SR-01 to SR-04, so what to expect is a rate and not a guarantee: none in SR-01, SR-02 and SR-04 as given (0 of 350 runs of the review of stage 5, the review of the plant's first build, before the reference policies existed; and none in 300 runs with the named reference policies, of SR-01 as specified with fixed demand, SR-01 with `N_B` 2 and SR-01 with shared A and B management with fixed and with random demand, and of SR-04, nor in three runs of SR-04 to its `t_1`; the same policies also ran 150 runs of three SR-03A families without a failure); in SR-03A about 1 run in 50 of one hour under random demand, of the shape of that first example, as the review measured it with the repository's test policies, and none with the named policies (0 of 201 runs with a constant demand and 0 of 200 under random demand): the second is a count on one platform and not a rate, it would occur with a probability of about 1.8 % if the named policies failed 1 run in 50, so their rate is likely lower, and it does not show the residual absent (a one-sided 95 % upper bound of about 1.5 %); and more with more vehicles through one gate (2 of 50 runs of SR-03A with four vehicles a fleet, run with the aisle rule of the test policies and a row rule that the review added to them, before W83 put the row rule in this guide's and the example's policies; 30 of 30 runs of the review's larger fleets of four vehicles a fleet on six docks, with the named policies). A replication that fails is reported apart and never averaged (see Failures). Under `StandardTrafficPolicy` every run of those measurements ended without failure, the larger fleets included, and the minimal case of the swap below is resolved: see [Reference policies](#traffic-policies-under-the-reference-policies), which also names the policy to use for larger fleets and for fleets that charge. The hand-built examples pinned above (the file `tests/intralogistics/plant/test_backbones.py`) were not run under `StandardTrafficPolicy`; what was measured is the first shape in a plant, which the standard policy resolved 331 times in the 30 runs of `sr04x-drawn`. The second shape, a row's waiter whose junction's second place is taken by through traffic, is unmeasured under it.
- **The parking and station swap, under `WaitOnly`** (G-35, W84). Two vehicles of one fleet with an active battery can deadlock at the base of their interface's backbone: one leaves its station to park while the other leaves the parking area to charge. The first, on `<f>:base+`, asks in one claim for `<f>:0`, `<f>:base-`, `<f>:park` and the parking area; the second, on `<f>:base-`, for `<f>:0`, `<f>:base+`, `<f>:charge` and the station. Each stands in the dead-end branch that the other claims whole, and the second place of `<f>:0` is never used. The geometry is every plant's, so every plant with an active battery and two vehicles in a fleet has it, at a low rate per charge: the review of stage 5 met it in 1 of 30 runs of SR-04 with a battery of 0.1 kWh over two days. SR-02 has one vehicle a fleet and cannot show it. The minimal case is pinned in `tests/intralogistics/plant/test_swap.py`: SR-01 with two vehicles in fleet B and the battery active, the vehicle at the station sent to park by `NearestParking` and the other sent from the parking area to the station 0, 1 or 2 s later, `RunFailure("deadlock")` at 123.1 s; with 3 s between them it does not form. `StandardTrafficPolicy` resolves the minimal case (the same cycle forms and its reviews break it) and the SR-04 family: with the named policies, 1 of 30 runs of SR-04 with that battery fails as the swap under `WaitOnly` and none under the standard policy, which met and resolved one deadlock. The generic claim rule for a dead-end branch is not changed in 0.19.0, so under `WaitOnly` a replication that meets the swap fails as a deadlock and is reported apart (see Failures).
- **A policy that queues vehicles for one rack aisle meets that limit** (F-34, W77, W78, W86). The companion's reference mission policies keep at most one active mission per rack aisle, a mission being active in an aisle while its pick-up or drop-off slot lies there, and keep at most one in a staging row (W59, below). Where an aisle is held they give it to the oldest open request whatever its fleet, an A storage or a B retrieval, by the instant it opened: an A request when its pallet is ready on its line (`view.ready_at(pallet)`), a B request when its order is assigned its area (`order.assigned_at`). Ties go to retrieval first, since it feeds a truck with an appointment, then by pallet id for A (its number, `view.ordinal(pallet)`, not the text of the id) and by order id and position for B (the order's sequence, then the SKU's position in its composition): a key read from the view, with no counter. Serving one fleet first starves the other in a single-aisle plant. These are rules of those policies, not checks of the plant. A policy of your own that sends several vehicles to one aisle, so that waiters fill the backbone node that the vehicle leaving the aisle needs, answers for what follows under `WaitOnly`. With the rule as the repository's test policies implement it (A requests served before B requests), none of the 450 runs of the nine scenario families of the aisle investigation deadlocked, and with the aisle zones alone 11 of 450 did. Those 450 runs are the investigation's seeds: the count is not a property of the plant, and the rate to expect is the one given in the first item of this list (about 1 run in 50 of one hour of SR-03A, which the aisle rule does not bear on). The aisle rule looks only at the aisle of the slot that a mission serves, not at the aisles a route crosses. Under shared management of A and B in a longitudinal warehouse, and with internal cross aisles, the aisles are on the way of vehicles whose missions serve another aisle, and the review of stage 5 counted thousands of waits for an aisle there (13,194 in 30 two-day runs of SR-04 with shared A and B, one of which deadlocked; 16,943 in 30 runs of SR-04 with two internal cross aisles, none deadlocked, the longest wait 107 s; one of 50 runs of SR-03A with two cross aisles deadlocked). The review ran these families under `WaitOnly` only. The named reference policies, whose order of service is the oldest open request with W88's reservation, were run on the investigation's nine families under `WaitOnly` (the seeds of the investigation again): all 450 runs reached their horizon with no failure, SR-04 to 432,000 s, and so did the same runs under `StandardTrafficPolicy`, which met no deadlock in them. On other seeds and larger fleets the aisles on the way of a route fail more often: four AB vehicles under shared management (`sr04-shared`) deadlocked in 4 of 30 two-day runs of SR-04 with the named policies, against 1 of 30 with the test policies, and the standard policy in none. See [Reference policies](#rows-aisles-and-the-order-of-service).
- **Rows, W59.** The reference mission policies never give a vehicle a mission whose staging-side position lies in a row that another vehicle holds: a row where another mission that is confirmed and not concluded has its staging-side position (a B mission's destination, a C mission's origin, through the C mission's loaded travel to the truck), or where another vehicle stands. They keep the rule for fleet C as for fleet B (W83). At most one active mission is therefore in a row at a time, and no vehicle of theirs waits for a row; with three rows to a column up to three vehicles still work in one area. A B request whose destination lies in a held row cannot be served, a C policy passes to the next pallet of the column, and the policy is asked again when a row is freed (`ROW_LEFT`, `MISSION_REVOKED`, a vehicle idle), except in the two cases that free a row with no trigger the slots listen to (the last item of this list). The view gives what the rule needs: `row_of(position)` (the row's lane zone, `lane:SA<g>.<a>:<r>`), `vehicle_row(agv)` (by the node its motion goes to, so a vehicle leaving a row is out of it at the instant of `ROW_LEFT`) and `held_rows(agv)`. A policy of your own that sends several vehicles to one row can deadlock; that is a result about that policy.
- **Without the row rule, fleet C deadlocks at a dock with one staging area** (F-34, W83, G-27, G-34). With `staging_areas_by_dock = 1` the dock stands at the centre of its group, at the height of its area's row 2 (G-27), so the dock's backbone node is row 2's junction, and the node before that junction, where a vehicle held back from the row waits (G-34), is the dock node itself, of one place. A C vehicle that has just loaded the truck and is given a pallet in row 2 while another C vehicle is in that row waits on the dock node; the vehicle in the row, loaded for the same truck, waits for the junction and the dock node, and the two deadlock under `WaitOnly`. Two C vehicles can close it, and both pinned deadlocks are of two C vehicles (one case has three C vehicles, two of them in the deadlock). The numbers that follow were measured on SR-03A of the companion (§16.3: a transverse warehouse of 2 x 2 modules with one cross aisle, three lines, two docks of one staging area each, two vehicles in each fleet, A and B shared), which this guide does not define, with the orders of service and, where it is named, the fleet sizes that the run changes (six AB vehicles, or three vehicles in each fleet) given in each; the guide's own policies keep the row rule and do not meet it. How often a C policy without the row rule meets it depends on its order of service. A policy that gives each free C vehicle the pick pallet nearest to it, which from the dock node is the pallet of row 2, deadlocked SR-03A's two C vehicles in 1 of 50 one-hour runs under random demand (mean interarrival 300 s), and in 11 of 50 two-hour runs with six AB vehicles and a mean interarrival of 200 s, every one of this shape (runs of the fix that added the row queries). The order of the repository's test policies, whose missions C have no row rule (pallets by decreasing row, the nearest free vehicle, one mission each), met it in 8 of 50 two-hour runs of SR-03A with three vehicles a fleet (six AB and three C; the review of stage 5) and in none of 50 such runs with two C vehicles (the same fix's runs). Both cases, at 3432 s and at 3026 s, are pinned in `tests/intralogistics/plant/test_rows.py`; with the row rule added to the same policy their orders run to the horizon. The policies of this guide and of the example keep the rule for fleet C for this reason.
- **A waiter for an aisle may stand on a capacity-1 node** (G-38). The node before an aisle's junction need not hold two vehicles: in SR-01 a vehicle of fleet A coming from the line waits for the aisle on the line node `L1`. The remaining deadlocks of SR-01 with shared management under random demand (3 of 50 runs of the acceptance record's SR-01 family, with the zones alone and no aisle rule) have this shape. Where a row's junction is also an aisle's junction, a vehicle leaving the row may wait for the aisle on the row's access node and so hold the row; this is reasoned from the claim rules and not run, and SR-03A and SR-04 have no such node.
- **The corridor limit that no longer occurs.** A traffic corridor derived over an aisle let a second vehicle follow the first in one direction while every node of an aisle is a destination where a vehicle stops and turns back; a vehicle that holds a corridor in one direction and waits to reverse still counts in its old direction, so two vehicles can refuse each other (W67). It deadlocked SR-01 with shared management at 2158.4 s before the aisles became zones. It is a property of the generic controller, not changed in 0.19.0, and it does not occur in the plant, which derives no corridor.
- **The stock rest slots decide once** (W68). `NearestParking` and `StayInPlace` decide a vehicle's rest when it ends a mission or a charge, not again at the end of a move of `Fleet.send`; a vehicle that must move and has no target is kept, and asked again when another vehicle releases what blocks it (`Trigger.WAY_FREED`) or a place is freed. `ReservationController` calls `Coordinator.released(agv, resources)` at every release; **a traffic controller of your own that controls occupancy owes the same call**, or a vehicle kept under it is asked again only at a `PLACE_FREED` or its own `VEHICLE_IDLE`.
- **W69, a mission that interrupts a move.** A rest or make-way move interrupted for a mission does not come to rest on a junction of the row that the mission's first travel enters while the move's route has a later node: it goes on to the first later node that is not one, and the mission starts there. This costs the way back to the junction, and has limits. The move refuses every reaction while it waits on the junction, so under the standard traffic policy a deadlock in which it is the only vehicle that could give way (head-on with a loaded vehicle that has no way round) fails the run `deadlock`. The first mission's announcement holds through revoke-and-reassign and `replace_pallet`, so the rule is not applied to the second mission. A stalled run, or a wait the traffic policy has already decided, keeps the junction. Two cases are open and not covered by the tests: a make-way move whose goal is the junction, and a vehicle that a make-way move leaves idle on a junction and that is then given a mission into that row. When the wait on the junction is a stuck wait behind an idle vehicle, the mission stays `confirmed` and holds its reservations; revoking it is the remedy.
- **`ROW_LEFT` and `AISLE_LEFT` come from `PlantRules.departed`.** A fleet whose rules are replaced, or a subclass of `PlantRules` that overrides `departed` without calling `super()`, raises neither trigger, and a slot that waits for a row or an aisle to be freed is then never asked.
- **Four changes raise no trigger the slots listen to.** A `replace_pallet` makes the previous pallet available in its rack and raises nothing for it (inside a round, the repeated pass shows it to the slots asked for the instant's triggers; a call outside the round asks no slot, and a slot sees the pallet at its next trigger). A `replace_pallet` that moves a B mission's origin to another aisle frees the first aisle with no `AISLE_LEFT`. A vehicle whose segment out of an aisle or a row stalls (an infinite travel time) counts as out of that aisle or row from the stall, with no departure told. A C mission concluded at the truck by a vehicle that has a queued follower raises `VEHICLE_READY`, not `VEHICLE_IDLE`, and neither mission set holds `VEHICLE_READY`, so the row that mission held is freed with no trigger (the reference policies queue no mission and meet this only if a policy of your own does). A policy that passed over a request or a pallet for that aisle or row is asked again only at the next trigger it listens to (`view.held_aisles` and `view.held_rows` state the same).

## The decision round

The plant's coordinator, `plant.coordinator`, runs a round at each instant at which a trigger was raised, after every physical update of that instant: services and travels completed, pallets created, production released and batches assigned, trucks arrived and admitted, positions and places freed. The round asks the slots that listen to a raised trigger, in this order (F-21): **area assignment, charging, missions A and B, missions C, rest**. Each decision is validated on the live state and applied before the next is asked for; the round repeats until no slot returns a decision. Applying an area assignment checks the dock's admission at once. A slot answers a decision, `None` (nothing now) or `Wait(until=t)` with `t` later than now; after `None` or `Wait` it stays subscribed to its triggers. Storage and retrieval are helper slots: the missions slots call them through the view and a joint controller may ignore them. The plant opens no transport requests and has no dispatch slot.

An invalid decision is not applied: it fails the run with `RunFailure("invalid_decision")` and is never corrected or replaced by another policy. A request that waits for goods, a vehicle, a place or a route free of traffic is a normal wait.

### The controller and the preflight

`PlantController(area_assignment=, storage=, retrieval=, missions_ab=, missions_c=, rest=, charging=, traffic=, routing=, uses_helpers=True)` holds the slots, all keyword-only and `None` when not given. `preflight(config, controller)` returns a `Preflight` whose `required` and `missing` name the slots (in the order of `SLOT_NAMES`); `build_plant` raises `PreflightError`, with that list, before it builds anything. Before that list, `preflight` (and so `build_plant`) raises `TypeError` naming every slot that holds a class instead of an instance, or an object without the slot's interface: `listens` and `decide` for a decision slot, `choose` for storage and retrieval, the methods of a `TrafficPolicy` for traffic and `route` for routing. Required: area assignment, missions A and B, missions C, rest, traffic and routing; charging when the battery is active; storage and retrieval unless `uses_helpers` is false. A **joint controller** subclasses `PlantController` and overrides `decide`: it then decides for the five barrier slots itself and is required only traffic and routing; its rest decisions are held to the service-node rule as a rest slot's are. A slot that draws defines `attach(rng)`, called once with the environment's stream `policy.<slot name>`; a policy never draws from a demand or production stream (R-02). Rest and charging are the fleet layer's slots (`NearestParking`, `StayInPlace`, `ThresholdThenFull`, `EnergyAware`), traffic is a `TrafficPolicy` (`WaitOnly`, `StandardTrafficPolicy`) and routing a `Router`.

**`StayInPlace` is not among the plant's named rest policies** (W75). Under congestion every plant mission ends on a service node (a line, a rack, a row or a dock), where a `Stay` is invalid (F-13). The stock `StayInPlace` does not answer `Stay` there: it sends the vehicle to the node of the standard search, a parking area of its fleet when one has a place, so in the plant it never stays in place and is not a distinct reference policy. You may still pass the generic slot. A rest slot of your own that answers `Stay` on a service node fails the run with `invalid_decision` (rule `stay_on_service_node`); [The first runs](#the-first-runs) show it. Under free flow the rule is not checked (see above).

**A rest slot of your own must move the vehicles that have charged** (E-05 to E-07). With the battery active, a vehicle that has finished its charge stays on its station's node, holding the place, and takes no mission until it leaves, and `view.charging(agv)` is true from the charge decision until it does. It is not in `view.idle_vehicles()`, so a rest slot that sends each idle vehicle to its parking area never moves it: the station stays held, a vehicle that queues for it waits in `CHARGING_WAIT`, and a row or an aisle that they or the missions need stays held, with no failure. Find them among the fleet's vehicles: charged, `IDLE` (not `CHARGING_WAIT`, queued for a place, and not `CHARGING`) and standing on the node of one of the fleet's stations. Fleets A and B may charge at either of stations A and B (G-35), so a vehicle of fleet A can be found on the station of interface B; station C serves fleet C only. The slot below moves both kinds of vehicle (the stock `NearestParking` does the same):

```python
from simulatte.intralogistics import AGVState, Send
from simulatte.intralogistics.plant import REST_TRIGGERS


class ParkIdleAndCharged:
    """Rest: an idle vehicle that is not in a parking area, or one that has charged and still stands on a station of
    its fleet, goes to a parking area of its fleet with a place."""

    listens = REST_TRIGGERS

    def decide(self, view):
        for fleet in view.fleets():
            areas, stations, idle = view.parking(fleet), view.stations(fleet), view.idle_vehicles(fleet)
            for agv in fleet.vehicles:
                at = view.node(agv)
                charged = view.charging(agv) and agv.state is AGVState.IDLE and any(at == s.node for s in stations)
                if charged or (agv in idle and not any(at == area.node for area in areas)):
                    area = next((area for area in areas if view.parking_free(area)), None)
                    if area is not None:
                        return Send(agv, area, "rest")
```

In the guide's SR-01 with its five orders, an active battery of 0.05 kWh, `consumption_by_meter` 0.0001 and `charging_rate` 0.001, a rest slot that sends only `view.idle_vehicles()` to parking completed 1 order of 2 in the hour, with one vehicle left on a station, and this slot completed both.

**`ThresholdThenFull(0.2)` does not protect a battery that is small for one mission.** It charges a vehicle that is idle or ready when its level is at most a fifth of the capacity, at the station it can reach. It does not look at the mission that follows, so a vehicle that is idle just above the threshold starts a mission that it may not finish: where one mission takes more than a fifth of the capacity, the battery can empty in the middle of the mission and fail the run `battery_depleted`. The model allows it (E-09: a policy's threshold does not guarantee that a station is reached, and a battery check before a mission is outside this release). In the guide's SR-01 run with the energy values above, a battery of 0.02 kWh fails with `battery_depleted` and one of 0.03 kWh does not, whichever of the two rest slots above runs (measured with `ParkIdleAndCharged`, and with the slot that sends only idle vehicles to parking). `EnergyAware` charges before a mission whose energy the level does not cover, with a margin of `reserve` times the capacity; by its registry name it takes a margin that `build_plant` derives from the plant, so that it does not empty a battery (W97, [Reference policies](#reference-policies)); with a `reserve` of your own, size the battery or the margin for the longest mission, and read the failure, which is a result about the policy and the battery, not an error of the model (see [Failures](#failures)). By its name a battery too small for the derived margin is refused before the run instead: `build_plant` raises `ValueError`, which is an error of the set-up, with no result. The threshold of refusal is not a size to run at: where the derived margin is more than half of `until`, `build_plant` warns, with a `BatteryWarning`, that the battery is too small to run at, and then builds the plant ([Reference policies](#reference-policies)).

### The slots

| Slot | Listens to | Decides | Refused as |
|---|---|---|---|
| Area assignment | `ORDER_ISSUED`, `AREA_FREED`, `PALLET_STORED`, `TIMER` | `AssignArea(order, area)` of an eligible order to a free area, or `Wait` | `unknown_order`, `unknown_area`, `order_completed`, `order_assigned_once`, `area_not_free` (A-01, A-11) |
| Storage | asked by the missions slot | `choose(view, pallet)`: free, unreserved rack slots, best first | `not_a_free_slot` |
| Retrieval | asked by the missions slot | `choose(view, order, sku)`: available pallets of the SKU, best first | `pallet_not_available`, `wrong_sku` |
| Missions A and B | `PALLET_READY`, `POSITION_FREED`, `PALLET_STORED`, `AREA_ASSIGNED`, `COLUMN_OPENED`, `VEHICLE_IDLE`, `MISSION_RETURNED`, `MISSION_REVOKED`, `PLACE_FREED`, `ROW_LEFT`, `AISLE_LEFT`, `TIMER` | `Assign`, `Revoke`, `ReplacePallet` of A and B missions only | `wrong_fleet`, `not_a_rack_slot`, `no_order`, `no_residual`, `wrong_position`, `pallet_committed`, `pallet_not_available`, `not_b_mission`, `wrong_sku` and the fleet's own rules |
| Missions C | `TRUCK_ADMITTED`, `PALLET_STAGED`, `COLUMN_DONE`, `VEHICLE_IDLE`, `MISSION_RETURNED`, `MISSION_REVOKED`, `DEDICATION_ENDED`, `PLACE_FREED`, `ROW_LEFT`, `TIMER` | `Assign`, `Revoke` of C missions only | `lane_blocked`, then `truck_absent`, `wrong_truck`, `column_not_current`, `dedicated_elsewhere`, `truck_dedicated` (the checks and their order are below the table) |
| Rest | `VEHICLE_IDLE`, `PLACE_FREED`, `WAY_FREED` | `Send` to a parking area or a node that is not a service node, or `Stay` | `stay_on_service_node` (F-13), `parking_full` (F-16), `target_is_service_node` |
| Charging | `VEHICLE_IDLE`, `VEHICLE_READY`, `TIMER` | `Charge(agv, station, until)` | `incompatible`, `unknown_station`, `invalid_level`, `level_reached` (E-05, E-09) |
| Traffic, routing | during a travel | the traffic policy's reaction; the route | F-30, F-31 |

**The order of the checks of an `Assign`.** The fleet validates the whole decision and refuses it at the first check that fails, in this order. Before the fleet, the controller refuses an answer outside the slot's row with `not_permitted`. Then: the vehicle (`unknown_vehicle`); the pallet (`pallet_not_at_position`, `pallet_taken` when another mission holds its exit, `same_position`); the destination (`holder_retired`, `destination_not_free`); `incompatible`; `vehicle_charging`; `vehicle_busy`, or `queue_order` with `after=`; **the holders' rules**, the origin's pick-up first and then the destination's drop-off; **the plant's rules**; and last `unreachable`, a leg with no route. The holders' rules that a plant mission meets: a rack refuses `no_lift`; a staging area refuses `lane_blocked` (A-21) a pick-up or a drop-off for which a position on the in-row path from the side of that operation, other than the position itself, is occupied or reserved, and a drop-off `lane_conflict` when the position lies on the in-row path of a mission already confirmed in the row; a truck refuses `no_pick_up`. The plant's rules, in their order: `wrong_fleet`, `not_a_rack_slot` (A), `not_a_staging_position`, `no_order`, `no_residual`, `wrong_position` (B), `no_order`, `truck_absent`, `wrong_truck`, `column_not_current`, `dedicated_elsewhere`, `truck_dedicated` (C). So for a C mission a pallet with an occupied or reserved position between it and the truck side of its row, one behind the pick column for instance, is refused `lane_blocked`, and the column rule is not reached; `column_not_current` refuses a pallet that its row lets through but that is not in the order's pick column (`order.pick_column`, A-33). `view.pick_pallets(order)` lists only the pallets of the pick column that a C mission may pick now.

The trigger sets are exported (`AREA_ASSIGNMENT_TRIGGERS`, `MISSIONS_AB_TRIGGERS`, `MISSIONS_C_TRIGGERS`, `REST_TRIGGERS`, `CHARGING_TRIGGERS`) and `PlantTrigger` has the plant's own members, each raised by the rule that makes its change: `ORDER_ISSUED`, `ORDER_RELEASED`, `LINE_FREED`, `PALLET_READY`, `PALLET_STORED`, `MISSION_REVOKED`, `AREA_ASSIGNED`, `COLUMN_OPENED`, `PALLET_STAGED`, `ROW_LEFT` (a vehicle leaves a row's access node, in either direction; subject the area), `AISLE_LEFT` (a vehicle departs from a node of an aisle's zone to a node outside it; subject the zone's id), `COLUMN_DONE`, `AREA_FREED`, `TRUCK_IN_YARD`, `TRUCK_ADMITTED`, `DOCK_FREED`, `ORDER_COMPLETED` and `DEDICATION_ENDED`. A slot declares `listens: frozenset[StrEnum]` and is asked only when one of them was raised; a slot that answers `Wait` adds `TIMER`. A slot is not asked at a trigger it does not listen to, so list every trigger that can change your answer; a slot that answers `None` and is never asked again leaves its work undone.

A slot may answer only the decisions of its row (the table is `PERMITTED`), and a missions slot only the mission types of its own: `missions_ab` decides A and B missions, `missions_c` C missions. An answer outside them is refused `not_permitted`. `PLANT_RULES` lists the plant's own rule names and `PLANT_RULE_IDS` maps every rule name the plant can meet, its own and the fleet layer's, to its companion id; the diagnosis of an invalid plant decision carries that id as `inputs["rule_id"]`.

### What a slot sees: `PlantView`

Every slot receives the plant's read-only view of the live state (F-22): everything of the generic `View`, and:

- *Orders*: `orders()` (issued, not completed), `releasable()`, `eligible()` (assignable); each `ShippingOrder` shows its `id`, `sequence`, `issue`, `appointment`, `deadline`, `release`, `composition` (SKU objects and quantities in production order), `quantity`, `requested(sku)`, `residual(sku)`, `committed(sku)`, its `area`, `dock`, `assignment` (number) and `assigned_at`, `actual_arrival` (`None` until the truck has arrived), `truck`, `entered_at`, `loading_end`, `completed`, its columns (`expected`, `open_column`, `pick_column`, `column(position)`) and its history in its area (`dropped(position)`, `used(position)`, `picked(position)`).
- *Production and racks*: `lines()`, `batches()`, `ready_pallets()`, `ready_at(pallet)`, `racks()`, `free_slots()`, `level_height(slot)`, `entered_at(pallet)`, `aisle_of(slot)`, `vehicle_aisle(agv)`, `held_aisles(agv)` (the aisles another vehicle is in or has rack service still to do in; W77), `stock(sku)`, `commitment(pallet)`, `commitment_states(order)`, `ordinal(pallet)` (the pallet's creation order).
- *Staging and docks*: `areas()`, `free_areas()`, `order_of(area)`, `row_of(position)`, `vehicle_row(agv)`, `held_rows(agv)` (the rows another vehicle is in or another vehicle's mission has its staging-side position in; F-34, W83), `drop_position(order)` (the position the next B mission may drop off at, A-31), `pick_pallets(order)` (what a C mission may pick now, A-33), `docks()`, `dock_of(area)` (the dock an area belongs to), `dock_queue(dock)`, `yard()`, `truck_position(order)`.
- *Fleets*: `fleet_of(role)`, `free_vehicles(fleet)`, `dedication(agv)`, `dedicated_to(truck)`, `start_node(agv, pick_up=)`, `route_cost`, `distance`, `route_length`, and the answers of the helper slots, `storage(pallet)` and `retrieval(order, sku)`.
- *The configuration*: `view.config`, with its defaults, and `view.k`.

An alternative shown in the view is not a reservation.

The signatures of the queries that a first policy needs and the list above does not spell out:

| Query | Answers |
|---|---|
| `free_vehicles(fleet)` | the vehicles of `fleet` with no mission in progress or queued, not charging and idle or on a rest or make-way move, in index order; a vehicle without a node is left out |
| `start_node(agv, *, pick_up=None) -> Node` | where the next travel of `agv` starts; with `pick_up` (a `Position`), where a mission that picks up there would start (W69) |
| `distance(origin, destination, *, loaded=False) -> float` | the length of the shortest route over the network, ignoring vehicles and batteries; `inf` without a route; a `Position` stands for its node |
| `route_length(agv, origin, destination, *, loaded=False) -> float` | the length of the route the fleet's router gives `agv`; `inf` without a route; fails the run `battery_depleted` for a vehicle whose battery is empty, as `route_cost` does |
| `route_cost(agv, origin, destination, *, load_weight=0.0, purpose="travel", loaded=False) -> float` | the router's cost, comparable within one router |
| `truck_position(order) -> Position \| None` | the first free, unreserved position of the order's truck; `None` when the truck is not at its dock or is full |
| `ordinal(pallet) -> int` | the pallet's creation order over the run, from 1; its id is `pallet-<n>` with `n` from 0 |
| `k` (a property) | the production lead `k` in seconds |

**Names from the generic view and decisions.** A policy of your own also uses these, which are documented in [Decision slots](../intralogistics/explanation/decision-round.md) and [Pallets, positions and missions](../intralogistics/explanation/pallets-holders-missions.md) and not in this guide: `Send(agv, target, purpose="rest")`, `Stay(agv)` and `Charge(agv, station, until=1.0)` (`from simulatte.intralogistics import Send, Stay, Charge`); `view.fleets()`, `view.idle_vehicles(fleet=None)`, `view.node(agv)`, `view.charging(agv)`, `view.stations(fleet)`, `view.parking(fleet)` (the fleet's `ParkingArea`s), `view.parking_free(area)` (its places neither taken nor reserved), `view.pallets(sku=None, *, holder=None, available=False)`; `ParkingArea.node` and `ChargingStation.node`; `AGVState` (`agv.state`, from `simulatte.intralogistics`).

**What a slot may know of the demand.** Slots see an order from its issue time: composition, appointment and deadline. They see the truck's actual arrival only when the truck arrives. They never see the realisation of the deviation before the arrival, future orders, the demand trace or the random streams of the demand (D-72, F-22). A slot **may read the demand's laws** from `view.config`, including the deviation law of truck arrivals (W76): knowing how punctual trucks are is what a real planner knows, and with a constant deviation the scenario is deterministic and knowing the arrival is the scenario's nature. What it may not read is a realisation before its event.

**What a policy may read** (W80). A policy may read the view's queries listed above and the documented fields of the objects they return: an order's fields as listed above and, for every other object the view returns (a vehicle, a fleet, a mission, a pallet, a position, a holder, that is a rack, a staging area, a stand, a dock or a truck, a production line, a batch, a transport request, a node, a SKU, a charging station and a parking area), the fields that the [API reference](../api/intralogistics.md) documents for its class, in the class's description or among the members it lists. Anything else is outside the benchmark:

- an attribute reached through those objects that is not one of their documented fields;
- the environment, which every component holds as the public attribute `.env`, so that any holder the view returns reaches it (`view.areas()[0].env`): through it `env.entities` reaches the plant's coordinator, and with it the demand trace, and `env.rng(name)` reaches every random stream, `view.areas()[0].env.rng("demand.deviation")` the deviations of the trucks' arrivals among them (a slot that draws has its own stream, given by `attach(rng)`);
- a method that changes the state, called outside an answer, a fleet's commands (`assign`, `revoke`, `replace_pallet`, `send`, `charge`) among them: the mission rules check such a call, but `PERMITTED` and the round do not;
- rebuilding a random stream of the run from the seed the configuration shows (`view.config.run.seed`, the environment's seed when the environment comes from `plant_environment(config)`; in an experiment the replication's seed differs), for example `Environment(seed=view.config.run.seed).rng("demand.deviation")`: that is reading a realisation before its event. The seed is shown with the configuration and cannot be hidden from it;
- the `Plant` returned by `build_plant`, its `coordinator` and its `demand_trace`, and the trace's file, which are the run's records and not given to a slot.

Python cannot make the view a sandbox, so the rule is written here, and the cheap paths are closed: the links of a rack, a staging area and a line's stand to the plant's coordinator or production, and those of a fleet and of the plant's rules to the coordinator, are private. The environment is not, and cannot be: every component of the generic layer holds it and reads its clock, bus and registry through it, so a rename would move every interface of that layer; it is out of bounds by this rule, as is the seed. A test walks every public field of everything the view returns, at the issue of orders with a random deviation, and finds no realisation of the demand before its event. That covers only the links closed here: it enters no environment, calls no method of a returned object and does not rebuild a stream from the seed, so the environment, those methods and the seed are kept out by this rule alone.

`forbidden_reads(source)` checks the text of a policy module for the direct forms of these reads and returns one line per read found, `"line <n>: <what>"`: an attribute `env` or `coordinator`, an attribute whose name starts with `_` read on anything but `self`, `super()` or `type(self)`, a `getattr` of such a name or of a computed one, and `vars`, `attrgetter`, `eval` and the other names that read attributes by a computed name. The suite holds the reference policies to it, and the plant examples pass it. Run it on your own module before you publish a comparison: `forbidden_reads(Path("my_policies.py").read_text())` is empty for a module that keeps to the rule in these forms. It parses the text and runs nothing (text that does not parse raises `SyntaxError`), so it sees only direct forms: what a helper of another module, or a method of a returned object, reads is not seen, nor is an environment or coordinator that the policy was given and keeps under another name (`self._env.rng(...)`), an alias of `getattr` or of `operator.attrgetter`, `inspect.getattr_static` or a `match` class pattern, and an empty list is not a proof.

### The missions: vehicles and rules

A mission moves one pallet from its position to a destination with one vehicle. A vehicle has at most one mission in progress and an ordered queue of confirmed ones. Confirmation is one transaction (F-08): the vehicle's fleet and compatibility, that the pallet is at its position and available, that the destination is free and unreserved, that a route exists from the vehicle's expected origin to the pallet and on to the destination without crossing an occupied staging position, and the queue. Before its start a mission may be revoked or reassigned, and a B mission given another pallet of the same SKU; after its start it is never revoked, reassigned or interrupted, and a loaded vehicle never abandons its pallet (F-10, F-11). An unloaded vehicle may give up its travel to the pallet when its traffic policy says so; the mission then returns to `confirmed` at the head of the queue.

Fleet C is **shared** (any C vehicle may serve any truck, one inside at a time) or **dedicated** (from its first confirmed mission for a truck, a vehicle serves only that truck until the truck leaves or the vehicle is sent to charge; the plant applies the dedication, the slot does not). Under shared management of A and B one `Fleet` of one vehicle type, `fleet-AB`, serves both legs, with `N_A + N_B` vehicles and no hidden subgroup; fleets A and B must then have the same vehicle parameters.

Vehicles start in the parking area of their interface. Parking areas and stations have the places the configuration gives; a place is reserved when the move to it is confirmed, taken on arrival and released when the vehicle has left. With the battery active a vehicle drains by horizontal motion only (`consumption_by_meter` times the distance, the same loaded and unloaded; inside a truck `truck_bed_length` per pallet), is not slowed as it drains, and charges only when the charging slot decides it, at two decision points: when it becomes idle and before a queued mission starts (a mission given to a vehicle on a rest or make-way move starts where the move ends, with neither). A charge to a full station records a request, first in first out, and the vehicle waits in `charging_wait`. A C vehicle sent to charge has its unstarted C missions revoked, their pallets staying committed to their orders, and loses its dedication.

## Running a plant

```python
config = PlantConfig.read("plant.json")
env = plant_environment(config)  # seed run.seed, KPI warm-up run.warm_up
plant = build_plant(env, config, controller=controller, demand=trace)
collectors = plant.attach_kpis()
plant.run()  # to plant.horizon = warm_up + observation_duration
print(collectors.plant.scalars())
```

`build_plant(env, config, *, controller, demand)` checks everything before it declares or creates anything: `ConfigError` for an invalid configuration, `TypeError` for a slot that holds a class or an object without the slot's interface, `PreflightError` for a controller that leaves required slots empty, `ValueError` for an environment that has a coordinator, whose `warmup` differs from `run.warm_up`, or whose entity names clash with the plant's, `RuntimeError` for an activated environment, and `LayoutError` for one whose layout already declares a network. Then it declares the network on `env.layout`, builds every component, the vehicles, the fleets and the coordinator, and returns a `Plant` with handles to them: `config`, `geometry`, `network`, `coordinator`, `lines`, `stands`, `racks`, `areas`, `docks`, `fleets` by key, `parking` and `stations` by interface, `traffic_controller`, `router` and `horizon`. `plant.orders()` lists the orders issued so far and `plant.fleet_of("A")` the fleet that serves a role. The run lasts from 0 to `t_1 = warm_up + observation_duration`; events at `t_1` are not processed and nothing is completed at the end (R-03).

To record the run for Studio, add a `TraceRecorder` to the environment before `build_plant` and close the environment after `plant.run()`: the three lines of the script of [A first plant](#a-first-plant) do it, and `simulatte view` opens the file.

**What the trace records of orders and trucks.** Orders and trucks in the yard are plain objects, not entities; the plant's coordinator records them (W100). It is the entity `coordinator` of kind `plant_coordinator`, and besides the open transport `requests` its state holds `yard`, the trucks waiting for a dock, each the map `{order, arrival}`, ordered by arrival, then order sequence; `orders`, the open orders by id, each with its `state` (the furthest of `issued`, `released`, `assigned`, `in_yard` and `at_dock`), `appointment`, `deadline`, `release`, `quantity`, `staged` and `loaded` so far, `area`, `dock`, `area_freed`, `truck_arrival` and `truck`; and the counts `completed` and `completed_late`. Only what has happened is recorded: a truck's arrival is not in the state before the truck reaches the yard, and a deadline has no event, so an open order is late when the frame's time is past its deadline. `order.staged` follows the `pallet.moved` of a drop-off of a pallet committed to the order in its area, and `order.loaded` that of a drop-off into its truck; `staged` never decreases, and the area's own count says what stands in it now. An order leaves `orders` at its completion. `completed` counts the orders completed since the start of the run, warm-up included, and `completed_late` those of them whose `loading_end` is after their deadline; neither is a KPI: `orders_due_completed` counts the completed orders of `O_W`, whose deadline is in the window (M-02), and `orders_completed` the orders whose `loading_end` is in the window, whatever their deadline (M-15). `Trace.open(path).state_at(cursor)["coordinator"]` reads the record at any instant ([Recording a trace](../observe/traces.md#record-a-run)).

Studio shows the yard, the open orders and a legend of the map's marks: the Overview's Yard and Orders sections, the yard's text beside the docks (in amber when a truck in it serves a late order), each dock's truck filled by its order's progress, and the count of a staging area in amber while the order it holds is past its deadline ([The Studio map](../studio/reading-the-map.md#two-levels-of-detail)). A plant trace recorded before the coordinator recorded them, by a development build of 0.19.0, has neither yard nor orders. The realistic example ([a realistic plant](../examples/intralogistics.md#plant-realistic)) does not record; with the same three lines its trace of nine simulated hours, as first written (an order every 600 s, seven aisles), was about 27 MB, opened in Studio in a few seconds and drew at about 6 ms a frame fitted to the window (on an Apple M4 Pro); as the example now stands, its eleven simulated hours with `HOURS = 4` make a trace of 28.2 MB.

**The seed and the warm-up.** The plant uses the **environment's** seed and never `run.seed` (W51): `plant_environment(config)` builds the environment from `run.seed`, and an experiment's replication seed is the environment's seed. `build_plant` refuses an environment whose KPI warm-up differs from `run.warm_up`; `plant_environment(config)` sets both.

**Demand.** `demand` is a **factory** or a **trace**. A factory, `DemandFactory = Callable[[DemandContext], DemandGenerator]`, is called once per run at activation with a `DemandContext` (the SKU ids in master order, `Q`, the demand configuration, `k`, and `context.stream(name)`, the environment's stream `demand.<name>`). The `DemandGenerator` it returns has a `name` and `next_order() -> Order | None`: the plant asks for the first order at the start and for the next when the previous one is issued, and `None` ends the demand. A generator receives nothing of the simulation's state, and a new one is made for every replication (D-03). It may declare `quantity: int`, the size every order must have, and a factory may define `check(config)` raising `ConfigError`. An `Order` is `(sequence, issue, composition, appointment, deviation, deadline, profile=None)`, where the composition is the `(SKU id, quantity)` pairs in the order the batches are produced, never re-sorted.

The plant checks every order when it issues it (D-02, `check_order`): known and distinct SKUs, positive integer quantities, `1 <= q <= 33`, the first issue after 0 and each issue strictly later than the previous one, `appointment >= issue + k`, `actual_arrival >= issue` (tested as `appointment >= issue - deviation`), `deadline >= appointment`. Both time constraints are tested in the form in which a generator computes the time, `issue + L`, so that every `appointment = issue + L` with `L >= k` passes whatever the rounding of the float sum (W79). A violation stops the run with a **`DemandError`** that names the generator, the order, the output and the constraint. A demand error is not a `RunFailure` (R-07); nothing is corrected, resampled, split or merged.

```python { .run }
import math
from dataclasses import replace

from simulatte.environment import Environment
from simulatte.intralogistics.plant import DemandConfig, DemandContext, Order, check_order


class Steady:
    """Orders of 4 S1 and 2 S2 with exponential gaps of mean 600 s, drawn from the stream `demand.interarrival`."""

    name = "steady"  # names the generator in a DemandError
    quantity = 6  # the size the plant checks every order against

    def __init__(self, context):
        self.gap, self.skus, self.k = context.stream("interarrival"), context.skus, context.k
        self.issue, self.sequence = 0.0, 0

    def next_order(self):  # asked for the first order at the start, then for each next one when an order is issued
        self.issue += self.gap.expovariate(1 / 600)
        self.sequence += 1
        appointment = self.issue + max(self.k, 1200.0)
        composition = ((self.skus[0], 4), (self.skus[1], 2))
        return Order(self.sequence, self.issue, composition, appointment, 0.0, appointment + 600.0)


def orders(seed):
    """The plant makes the context; here it is built by hand to show the generator alone."""
    generator = Steady(DemandContext(("S1", "S2"), 6, DemandConfig(), 1200.0, Environment(seed=seed)))
    return [generator.next_order() for _ in range(3)]


print([round(order.issue, 1) for order in orders(7)])
print(orders(7) == orders(7), orders(7) == orders(8))  # one seed, one demand; another seed, another

# The check on its boundary: Steady's appointment is exactly issue + k, which is accepted; the float below is refused.
skus, order = ("S1", "S2"), orders(7)[0]
print(order.appointment == order.issue + 1200.0, check_order(order, previous=None, skus=skus, k=1200.0, Q=6))
short = replace(order, appointment=math.nextafter(order.appointment, 0.0))
print(check_order(short, previous=None, skus=skus, k=1200.0, Q=6))  # names both sides
```

The last two lines are the boundary: the first prints `True None`, the order is on the boundary and violates no constraint; the second prints the violated constraint with both sides of the comparison.

A factory such as `Steady` is passed as `demand=Steady` to `build_plant`; the plant calls it once with the real context.

### The demand trace

Every run writes the orders it issued to a **demand trace** (D-70), which can be given back as the `demand` of another run (D-71): the run then issues exactly those orders at their times and calls no generator. `plant.demand_trace` holds the orders issued so far as a `DemandTrace(skus, orders)`. It records each order, its deviation included, at the order's issue, before the truck arrives: a replay needs the deviation, and the trace's bytes and hash are fixed. The trace is the run's record, not something a slot reads (W80). A run to a horizon records only the orders issued before it; an order issued at or after the end is neither issued nor written, though the times of an issued order are kept even when they fall after the end. A trace keeps no horizon, so a replay to a longer horizon issues only the recorded orders: no demand follows the last one.

The file is **canonical**: UTF-8, one JSON object per line, ended by `\n`, keys sorted, separators `,` and `:`, no other whitespace. Line 1 is the header `{"schema":"simulatte.demand-trace","skus":[...],"version":1}`; each following line is one order with the keys `appointment`, `composition` (`[[SKU, quantity], ...]`), `deadline`, `deviation`, `issue`, `profile` (`null` when there is none) and `sequence`; times are JSON numbers in the shortest text that round-trips the float (`600` and `600.0` are the same), counts are integers. Nothing else is written, no generator, seed or policy, so the bytes are a function of the orders alone and `trace.sha256`, their SHA-256, is the trace's identity, the same on every interpreter and under every `PYTHONHASHSEED`. Compared runs use the same trace hash (R-04). `DemandTrace.read(path)` and `from_bytes` refuse any file that is not canonical, whitespace, key order, a number's spelling or a missing line ending included, with a `ValueError` that names the first line, so the hash of a file read is always the trace's. `trace.until(horizon)` is the trace of the orders issued before a horizon: a trace replayed to a shorter horizon issues, writes and hashes exactly that. `build_plant` refuses a trace whose SKUs are not the configuration's in master order.

```python { .run }
import tempfile
from pathlib import Path

from simulatte.intralogistics.plant import DemandTrace, Order

orders = tuple(
    Order(n, 600 * n, (("S1", 4), ("S2", 2)), 600 * n + 1200, 0, 600 * n + 1800)
    for n in range(1, 6)  # int times
)
trace = DemandTrace(("S1", "S2"), orders)
lines = trace.to_bytes().decode().splitlines()
print(lines[0])
print(lines[1])
print(trace.sha256)

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / "demand-trace.jsonl"
    trace.write(path)
    assert DemandTrace.read(path) == trace  # a canonical file reads back as the same trace
    path.write_bytes(path.read_bytes().replace(b'"issue":1200', b'"issue": 1200'))  # one space, added by hand
    try:
        DemandTrace.read(path)
    except ValueError as error:
        print(str(error)[:70])

print(len(trace.until(1800.0).orders), "orders before 1800 s")  # the orders issued at 600 and 1200
print(DemandTrace(("S1", "S2"), orders[:2]).sha256 == trace.until(1800.0).sha256)
```

The times are integers here and floats in the file: `600` and `600.0` give the same bytes and the same hash. The file read after the hand edit is refused, naming line 3.

When `env.artifacts_dir` is set, the plant creates it, writes the trace's header at activation and appends each order's line as it is issued (`TRACE_FILE`, `demand-trace.jsonl`), closing the file after each append, so a run stopped by an error leaves the orders it issued. A managed run (`simulatte run`, an experiment) sets `env.artifacts_dir` and publishes the file only after a successful run, to `.simulatte/results/<attempt>/artifacts/demand-trace.jsonl` of the project, and an experiment's results list its hash for each replication ([Experiments with a plant](#experiments-with-a-plant)): **a failed replication's demand trace is not shipped as an artifact**; `plant.demand_trace` holds the orders it issued before the failure in memory, and you write it yourself if you want to keep it.

A trace is also how the demand crosses machines. A generator that draws random numbers gives, for a seed, orders that were measured equal across interpreters on one platform (byte-equal on CPython 3.12.8, 3.13.9, 3.14.3 and 3.15.2 and PyPy 3.12.15 on macOS arm64, for 21 seeds of 400 orders in each of two configurations) and that are not guaranteed equal across platforms: on Linux (glibc 2.36, CPython 3.14.2) 3 of those 42 streams differ from macOS, from one order on. The cause is the maths library: `math.log` differs in the last place between the two, and one such difference flips an acceptance inside `gammavariate`, after which the stream is out of step. That is about one divergence per 5,000 orders, rare in an hour of SR-01 and likely in an SR-04 run of 880 orders (about one run in six). The measurement does not show that a change of interpreter version leaves every draw unchanged for every parameter, so that is not promised either. A trace recorded on one machine and replayed on another is identical, and its hash (`sha256`, below) is the identity of a demand: [Experiments with a plant](#experiments-with-a-plant) shows where an experiment's results list it and how to check that two configurations faced the same demand.

## The built-in demand generator

`builtin_demand(composer=None)` is a `DemandFactory` that draws a run's orders from the demand parameters of the configuration, so that a plant needs no generator of your own. The generator it makes for a run draws each order from three components, and each component has its own stream of the environment (R-02, D-04), so that changing one never moves the draws of another:

- *Arrivals*, stream `demand.interarrival`: `issue_n = issue_(n-1) + delta_n` from `issue_0 = 0`, `delta_n` drawn from `order_interarrival_time`.
- *Composition*, stream `demand.composition`: the order's pallets by SKU, from the profiles of the configuration (below), or from a composer of your own.
- *Truck times*, streams `demand.lead_time` and `demand.deviation`: `appointment = issue + L` as the float sum, `L` drawn from `order_lead_time`; the deviation from `arrival_deviation`; `deadline = appointment + loading_time_allowance`. `L` must not fall below `k` (D-12), and the intake's check of [Running a plant](#running-a-plant) accepts every `issue + L` with `L >= k` (W79).

A law is a `Dist`: `constant` draws nothing, and `exponential(mean)`, `uniform(min, max)`, `triangular(min, mode, max)` and `gamma(shape, scale)` draw with `expovariate(1 / mean)`, `uniform`, `triangular(min, max, mode)` and `gammavariate` of the stream. Replacing the composition, by other profiles or by a composer, changes no draw of arrivals or truck times: the issue times, appointments and deviations of a seed are the same.

**What the draws reproduce.** The generator draws with the methods of `random.Random` (`random`, `expovariate`, `uniform`, `triangular`, `gammavariate`, `binomialvariate`, `randint`, `sample`) from its named streams and re-implements none of them. Its demand for a seed is therefore whatever the standard library and the platform's maths library give (W53): equal across the interpreters measured on one platform, and not guaranteed equal across platforms, where the maths library can differ in the last place of a `log` (W91; the figures are in [The demand trace](#the-demand-trace)). To give two runs identical demand across machines, record a demand trace on one and replay it on the other: a replay calls no generator, and a published comparison names the hashes of its traces.

### Profiles and their summaries

An order's composition is drawn from **profiles**. A `ProfileSpec` has an id, a support of SKUs in master order, `weights` for each of them (summing to 1), a `probability` (the chance that an order is drawn from the profile; the probabilities sum to 1) and a concentration `alpha`. An order first draws a profile by its probability, then splits its `Q` pallets over the profile's SKUs: a Dirichlet draw with parameters `alpha * p`, followed by a multinomial draw of `Q` (a chain of `binomialvariate`). A large `alpha` keeps the order's split close to the weights; a small one puts most pallets on one SKU, so the orders are of one SKU. A profile of one SKU gives `Q` pallets of it, whatever its `alpha`. The pairs are listed in the order of the profile's support, which is the order in which the batches are produced.

The generator knows what its profiles lead one to expect: `expected_summary` computes, in closed form and not by simulation, each SKU's share of the pallets, its *presence* (the probability that an order holds it), its mean quantity when present, the share of orders of one SKU, and the share of each class. `observed_summary(orders, skus, classes)` computes the same from orders, and `DemandReport.versus(observed)` puts them side by side, one row for each SKU, class and the mono-SKU share. The expected values are a mean: over the five orders of an hour they say little, and over a few thousand orders the observed shares come within a few hundredths of them. A SKU with no expected demand (in no profile of positive probability) stays in the master data and is reported with a notice (D-32); a custom composer declares no probabilities, so its report has no expected values.

### Automatic construction

Profiles are written by hand (`profile_mode="manual"`) or constructed from three SKU classes (`"automatic"`, D-40 to D-49). The configuration gives `sku_count` (or the `skus`), `profile_count`, the `code_shares` and the `pallet_shares` of the classes A, B and C, `profiles_per_sku_min` and `profiles_per_sku_max`, `class_share_ratio` (default 2) and `profile_seed`:

- The classes are cut from the master order: the first SKUs are class A, then B, then C. Each class gets `sku_count x code_share` SKUs rounded down, and the SKUs left go one each to the classes with the largest dropped fractions (exact fractions throughout, D-40). Each class's pallet share is split over its SKUs by rank, the first having `class_share_ratio` times the share of the last (D-42).
- Every active SKU is given a degree, its number of profiles, between the two bounds, and is placed in that many profiles at random; an attempt in which a profile stays empty is discarded, and after `max_profile_attempts` (500) discarded attempts the construction fails (D-44). Each SKU's share is then split over its profiles by a symmetric Dirichlet draw (`share_split_concentration`, default 2), which keeps the SKU's share exactly. These draws come from `random.Random(derive_seed(profile_seed, "demand.profiles"))`, a stream of the construction alone: it is never the plant's.
- **Nothing is constructed at build time.** `prepare_demand(config)` constructs the profiles once and returns a `PreparedDemand` with the configuration that holds them, with their construction record, as values with origin *computed*, and a `DemandReport`. A run uses the saved profiles and never builds them again (D-49), so replications of one configuration share them, and `build_plant` refuses a configuration in automatic mode whose profiles are not saved, or whose calibration is stale. An edit of a saved profile (a support, a weight, a probability), of `Q` or of a parameter of the calibration (`base_alpha_min`, `base_alpha_max`, `scale_alpha_min`, `scale_alpha_max`, `max_iterations_alpha`, `mono_tolerance`) makes the calibration stale, since its fingerprint covers them with their defaults filled (D-48); `prepare_demand` again computes a new one. Nothing is rebalanced: the report gives each SKU's and class's deviation from its initial target, and warns of every SKU whose target was positive and whose share an edit made zero.
- **A construction belongs to its parameters.** The saved profiles are not constructed again implicitly, so an edit of a parameter they were constructed under makes the construction stale, and `build_plant` (through the factory's `check`) and `prepare_demand` both refuse it, naming D-49 and the parameter: `profile_seed`, `code_shares`, the SKUs or their number, `pallet_shares`, `class_share_ratio`, `profile_count`, a per-SKU bound that a recorded degree falls outside, or a `max_profile_attempts` below the attempts made. To construct under the new parameters, remove the saved profiles, the construction and the calibration (`config.replace("demand.composition.profiles", None)`, and the same for `construction` and `calibration`) and call `prepare_demand`. The record does not hold `share_split_concentration`, so an edit of it is not seen; neither is a change of the per-SKU bounds that keeps every recorded degree within them. Both change the profiles a new construction would draw: remove and prepare again after such an edit.

**The short form.** `Profiles.automatic()` is a composition in automatic mode with every value above given (W98): four profiles, code shares 0.2, 0.3 and 0.5 and pallet shares 0.5, 0.3 and 0.2 for the classes A, B and C, each SKU in one or two profiles, and `profile_seed` 9960710, the values of [`plant_reference.py`](../examples/intralogistics.md#plant-reference). Each is a keyword argument (`Profiles.automatic(profile_count=6, profile_seed=1)`), and any other field of `Profiles` may be passed with them (`mono_sku_percentage=30`). The constructor writes these values into the record, so their origin is *given* and the file form holds them; written out, the same composition is `Profiles(profile_mode="automatic", ...)` with all six, which the validator still requires. The concentration mode is left to its default, simplified, with a mono-SKU share of 45 %. With SR-01's plant the demand of a first run is then

```python
demand = DemandConfig(
    sku_count=12,
    Q=6,
    composition=Profiles.automatic(),
    order_interarrival_time=Dist.exponential(900),
    order_lead_time=Dist.constant(1200),
    arrival_deviation=Dist.constant(0),
    loading_time_allowance=600,
)
config = prepare_demand(sr01_config().with_overrides({"demand": demand})).config
```

and the plant is built with `builtin_demand()`. A `DemandConfig` that gives only `composition=Profiles.automatic()` takes the companion's demand defaults instead: 100 SKUs, `Q` 33, an order about every hour and a lead time of two to four days.

**Diagnostics.** A configuration that cannot be constructed is refused before any draw with a `ConfigError` that lists the problem and its rule: a class with a positive pallet share and no SKU after rounding (D-41), or `active SKUs x profiles_per_sku_max < profile_count` (D-44). The `DemandReport` carries `construction` (the classes and ranks, the targets, the requested and the effective code shares after rounding, the degrees, the attempts and the seed; the targets and the code shares are exact text, the decimal when it terminates, `"0.25"`, else the ratio in lowest terms, `"1/3"`), `ranking` (the SKUs by decreasing exact expected share, with their classes; shares within 10^-12 of each other are tied and keep master order, so a tie of the targets is not ordered by the rounding of the saved weights) and `notices`. A notice (D-47) says that, for two classes, the smallest share of the first is not greater than the largest share of the second: classes are not reassigned from shares, so an A SKU need not outsell a B SKU, and nothing is corrected.

### The mono-SKU share

Two modes (D-50), chosen by `concentration_mode`. In **simplified** mode, the default (W98: a configuration that does not name the mode is in simplified mode, with origin *default*), you give `mono_sku_percentage` (45 by default), the probability that an order holds one SKU, as a target for the whole mixture and not a count imposed on a sample. `prepare_demand` computes a concentration for each profile, `alpha_z = sigma x b_z`, where the bases `b_z` rank the profiles by popularity from `base_alpha_min` (0.3, the most popular, whose orders are the most concentrated) to `base_alpha_max` (15), and one common scale `sigma` is found by bisection on `log sigma` until the expected share is within `mono_tolerance` (10^-8) of the target (D-51, D-52). In **advanced** mode, which must be named (`concentration_mode="advanced"`), you give every `alpha_z` and the expected share is a result. The default never discards a concentration you gave: manual profiles that give `alpha` with no mode named are refused (X-04), and the message asks you to name `concentration_mode`, `"advanced"` to use those values or `"simplified"` to have them calibrated. The `alpha` values that `prepare_demand` writes have origin *computed* and are not yours, so a prepared configuration validates.

The target may fail. The share of orders of one SKU lies in an interval that the profiles fix: with `Q = 1`, or profiles of one SKU only, it is 1 and only a target of 100 % is accepted (D-53); otherwise a share below the limit of very large concentrations, or at 100 % while some profile has two SKUs, is unreachable. A target that is unreachable, or a search that does not converge within `max_iterations_alpha` (100) steps, raises a `ConfigError` before any order is drawn, whose message gives the target, the interval, the values at the ends of the search interval and the reason (D-54); the target is not changed. A successful calibration is recorded in `report.calibration` (`target`, `bases`, `sigma`, `iterations`, `error`, `expected_mono`).

```python { .run }
from decimal import Decimal

from simulatte.intralogistics.plant import (
    ConfigError,
    DemandConfig,
    DockConfig,
    EnergyConfig,
    FleetsConfig,
    NetworkConfig,
    PlantConfig,
    ProductionConfig,
    Profiles,
    RunConfig,
    VehicleConfig,
    WarehouseConfig,
    prepare_demand,
)


def plant(sku_count, mono):
    """A configuration of only its demand: `prepare_demand` reads nothing else."""
    composition = Profiles(
        profile_count=3,
        profile_mode="automatic",
        code_shares={"A": Decimal("0.2"), "B": Decimal("0.3"), "C": Decimal("0.5")},
        pallet_shares={"A": Decimal("0.5"), "B": Decimal("0.3"), "C": Decimal("0.2")},
        profiles_per_sku_min=1,
        profiles_per_sku_max=2,
        profile_seed=1,
        concentration_mode="simplified",
        mono_sku_percentage=mono,
    )
    return PlantConfig(
        demand=DemandConfig(sku_count=sku_count, Q=6, composition=composition),
        production=ProductionConfig(),
        docks=DockConfig(),
        warehouse=WarehouseConfig(),
        network=NetworkConfig(),
        fleets=FleetsConfig(A=VehicleConfig(), B=VehicleConfig(), C=VehicleConfig()),
        energy=EnergyConfig(),
        run=RunConfig(),
    )


report = prepare_demand(plant(10, 45)).report
classes = report.construction.classes
print({name: sum(1 for c in classes.values() if c == name) for name in "ABC"}, "SKUs in the classes A, B, C")
print([(sku, sku_class, round(share, 3)) for sku, sku_class, share in report.ranking[:3]], "the three largest shares")
calibration = report.calibration
print(
    calibration.mode, float(calibration.target), round(float(calibration.expected_mono), 6), len(calibration.iterations)
)

# a class without a SKU; a share of one-SKU orders that no concentration gives
for sku_count, mono in ((2, 45), (10, 1)):
    try:
        prepare_demand(plant(sku_count, mono))
    except ConfigError as error:
        problem = error.problems[0]
        print(problem.rule, problem.constraint[:100])
```

The block constructs profiles for ten SKUs (two, three and five of them in the classes A, B and C), calibrates them to 45 % and prints the report's ranking and calibration; the two refusals that follow are a class without a SKU (two SKUs cannot fill three classes) and a target of 1 % that the profiles cannot reach, both stopped before any draw of orders.

### Custom composers

A composer replaces the profiles. Its `compose(*, skus, Q, sequence, issue, parameters, rng)` receives the SKU ids in master order, `Q`, the order's sequence number and issue time, the `parameters` of the configuration's record and the stream `demand.composition`, and returns the order's composition: `(SKU, quantity)` pairs or an ordered mapping of SKU to quantity, with distinct SKUs and quantities that are non-negative integers summing to `Q`. The composer draws only from `rng`. The configuration holds a `CustomComposer(identity, version, parameters)` record in `demand.composition`, so that the file says which composer made its orders; the composer itself is passed to `builtin_demand(composer=...)`. There is no registry of composers: `check` (which `build_plant` calls first) refuses a composer whose `identity` or `version` is not the record's. Entries with the integer 0 are dropped without reordering; any other violation (an unknown SKU, a sum that is not `Q`) is reported at the issue as a `DemandError` (D-02). A composer may declare `pallet_shares`, a mapping of SKU id to its share as decimal text, which `demand_shares` hands to the sizer. [The plant tutorial](../tutorials/plant-warehouse.md#3-a-composer-of-your-own) writes one.

### The sizer

`demand_shares(config)` gives the sizer the exact pallet shares of the saved profiles (D-33): `DemandSummary.from_config(base, pallet_shares=demand_shares(config))`. They matter only when SKUs differ in production time; with one `pallet_production_time` for all, the sizer does not read them. `demand_shares(config, composer=composer)` does the same from the `pallet_shares` a composer declares, and is `None` where there are none (profiles not saved, no composer, or a composer that declares none).

The script [`examples/plant_reference.py`](../examples/intralogistics.md#plant-reference) runs SR-01 with twelve SKUs, four automatic profiles and the named policies, and prints the report beside what the orders of its run show.

## The first runs

The block below builds SR-01 from the file form of its configuration, writes the policies of its five slots, and runs it. The policies are deliberately plain, shortened forms of the policies of `examples/plant_warehouse.py` (which keeps the same class names); they are the shape of what you would write, not reference policies. The missions slots keep the two rules of the reference policies (`unheld` below): at most one active mission per staging row, for fleet C as for fleet B (F-34, W83, `view.held_rows`), and per rack aisle (W77, `view.held_aisles`). Each fleet has one vehicle here: the row rule changes nothing in this run, the aisle rule does (fleets A and B share the plant's one aisle), and a policy without them meets the known limits of traffic above as soon as you add vehicles. The `run` helper builds a fresh environment from the configuration, runs to the horizon and returns the plant, the plant's KPIs and what ended the run. It then shows: a run whose demand is a generator, and the trace it wrote; a replay of that trace, which calls no generator and whose digest and KPIs are those of the first run; a failure, an undersized battery that empties after a warm-up of 300 s, with its instant and the window its KPIs cover; an invalid decision, a rest slot that stays on a service node; and a demand error, which is not a failure.

```python { .run }
from simulatte.failures import RunFailure
from simulatte.intralogistics import (
    Assign,
    NearestParking,
    ShortestDistanceRouter,
    Stay,
    ThresholdThenFull,
    Wait,
    WaitOnly,
)
from simulatte.intralogistics.plant import (
    AREA_ASSIGNMENT_TRIGGERS,
    MISSIONS_AB_TRIGGERS,
    MISSIONS_C_TRIGGERS,
    REST_TRIGGERS,
    AssignArea,
    DemandError,
    DemandTrace,
    Order,
    PlantConfig,
    PlantController,
    build_plant,
    plant_environment,
)

vehicle = {
    "v_loaded": 1,
    "v_unloaded": 1,
    "acceleration": 0.5,
    "deceleration": 0.5,
    "t_pickup_base": 4,
    "t_dropoff_base": 4,
    "vehicle_length": 0,
    "min_gap": 0,
}
lift = dict.fromkeys(("v_lift_loaded", "v_lift_unloaded", "v_descent_loaded", "v_descent_unloaded"), 0.5)
constant = lambda value: {"form": "constant", "value": value}
config = PlantConfig.from_dict(
    {
        "schema": "simulatte.plant-config",
        "version": 1,
        "demand": {
            "skus": [{"id": "S1"}, {"id": "S2"}],
            "sku_count": 2,
            "Q": 6,
            "loading_time_allowance": 600,
            "order_interarrival_time": constant(600),
            "order_lead_time": constant(1200),
            "arrival_deviation": constant(0),
        },
        "production": {"pallet_production_time": 5, "N_lines": 1, "k": 1200},
        "docks": {"N_docks": 1, "staging_areas_by_dock": 2},
        "warehouse": {
            "warehouse_layout": "longitudinal",
            "N_x": 2,
            "N_y": 1,
            "n_levels": 2,
            "rack_span_positions": 3,
            "aspect_ratio": 0.5,
            "search_radius": 0,
        },
        "network": {"d_1": 5, "d_2": 5, "d_3": 5},
        "fleets": {
            "A": vehicle | lift,
            "B": vehicle | lift,
            "C": vehicle,
            "N_A": 1,
            "N_B": 1,
            "N_C": 1,
            "management_AB": "separate",
            "management_C": "shared",
        },
        "run": {"warm_up": 0, "observation_duration": 3600, "seed": 20261129},
    }
)


class AssignWhenReleasable:
    """Area assignment: the first releasable order, by appointment, gets the first free area."""

    listens = AREA_ASSIGNMENT_TRIGGERS

    def decide(self, view):
        free = view.free_areas()
        orders = sorted(view.eligible(), key=lambda order: (order.appointment, order.sequence))
        for order in orders if free else ():
            if order.release <= view.now:
                return AssignArea(order, free[0])
        return Wait(until=min(order.release for order in orders)) if free and orders else None


class NearestSlots:
    """Storage: the free rack slots, nearest to the pallet's line first."""

    def choose(self, view, pallet):
        return sorted(view.free_slots(), key=lambda slot: view.distance(pallet.holder, slot, loaded=True))


class OldestPallets:
    """Retrieval: the available pallets of the SKU, the one that entered the warehouse first first."""

    def choose(self, view, order, sku):
        return sorted(view.stock(sku), key=lambda pallet: view.entered_at(pallet) or 0.0)


def unheld(view, agv, *positions):
    """The rules of the reference policies: no position lies in a rack aisle or a staging row held for `agv`."""
    aisles, rows = view.held_aisles(agv), view.held_rows(agv)
    return all(view.aisle_of(p) not in aisles and view.row_of(p) not in rows for p in positions)


def nearest(view, vehicles, pallet):
    """The vehicle with the cheapest route to the pallet from where its next travel would start, or None."""
    costs = [
        (view.route_cost(agv, view.start_node(agv, pick_up=pallet.holder), pallet.holder), n, agv)
        for n, agv in enumerate(vehicles)
    ]
    costs = [cost for cost in costs if cost[0] < float("inf")]
    return min(costs, key=lambda cost: cost[:2])[2] if costs else None


class StoreThenRetrieve:
    """Missions A and B, one per answer. A pallet ready on a line goes to the nearest free slot; else a pallet of a SKU
    that an assigned order still lacks goes to the order's next drop-off position. A request whose rack slot lies in
    an aisle held for the vehicle, or whose drop-off position lies in a row held for it, is passed over."""

    listens = MISSIONS_AB_TRIGGERS

    def decide(self, view):
        for pallet in view.ready_pallets():
            agv = nearest(view, view.free_vehicles(view.fleet_of("A")), pallet)
            slots = [slot for slot in view.storage(pallet) if agv and unheld(view, agv, slot)]
            if agv and slots:
                return Assign(pallet, slots[0], agv)
        for order in sorted(filter(lambda o: o.area, view.orders()), key=lambda o: o.appointment):
            position = view.drop_position(order)
            for sku, _ in order.composition if position else ():
                for pallet in view.retrieval(order, sku) if order.residual(sku) > 0 else ():
                    agv = nearest(view, view.free_vehicles(view.fleet_of("B")), pallet)
                    if agv and unheld(view, agv, pallet.holder, position):
                        return Assign(pallet, position, agv)


class LoadNextPallet:
    """Missions C: the pallets of the current column, by decreasing row, go into the truck with a vehicle the
    dedication allows; a pallet in a row held for the vehicle is passed over."""

    listens = MISSIONS_C_TRIGGERS

    def decide(self, view):
        for order in filter(lambda o: o.truck, view.orders()):
            truck, position = order.truck, view.truck_position(order)
            vehicles = view.free_vehicles(view.fleet_of("C"))
            allowed = [
                agv
                for agv in vehicles
                if view.dedicated_to(truck) in (None, agv) and view.dedication(agv) in (None, truck)
            ]
            for pallet in view.pick_pallets(order):
                agv = nearest(view, allowed, pallet)
                if agv and position and unheld(view, agv, pallet.holder):
                    return Assign(pallet, position, agv)


class AlwaysStay:
    """A rest slot that leaves every idle vehicle where it is."""

    listens = REST_TRIGGERS

    def decide(self, view):
        return next((Stay(agv) for agv in view.idle_vehicles()), None)


def controller(config, rest=None):
    """Every slot filled; the charging slot only when the configuration has an active battery."""
    return PlantController(
        area_assignment=AssignWhenReleasable(),
        storage=NearestSlots(),
        retrieval=OldestPallets(),
        missions_ab=StoreThenRetrieve(),
        missions_c=LoadNextPallet(),
        rest=rest or NearestParking(),
        charging=ThresholdThenFull() if config.energy.battery == "active" else None,
        traffic=WaitOnly(),
        routing=ShortestDistanceRouter(),
    )


def run(config, *, demand, rest=None):
    """One run to the horizon, with the digest on: the plant, its KPIs and the failure or error that ended it, if one did."""
    env = plant_environment(config)
    env.enable_digest()
    plant = build_plant(env, config, controller=controller(config, rest), demand=demand)
    collectors = plant.attach_kpis()
    ended = None
    try:
        plant.run()
    except (RunFailure, DemandError) as error:
        ended = error
    return plant, collectors.plant.scalars(), ended


def five_orders(lead=1200.0):
    """SR-01's orders: one every 600 s, 4 pallets of S1 and 2 of S2, the truck due `lead` s after the issue."""
    return DemandTrace(
        ("S1", "S2"),
        tuple(
            Order(n, 600.0 * n, (("S1", 4), ("S2", 2)), 600.0 * n + lead, 0.0, 600.0 * n + lead + 600.0)
            for n in range(1, 6)
        ),
    )


class Listed:
    """A generator that issues the orders of a list, one at each call, then ends the demand."""

    name = "listed"

    def __init__(self, orders):
        self.pending = list(orders)

    def next_order(self):
        return self.pending.pop(0) if self.pending else None


trace = five_orders()
plant, kpis, ended = run(config, demand=lambda context: Listed(trace.orders))  # a factory: called once, at activation
print("orders completed", kpis["coordinator/orders_due_completed"], "of", kpis["coordinator/orders_due"], "due;", ended)
print("mean A, B, C mission times", [round(kpis[f"coordinator/{t}_mission_time_mean"], 1) for t in "abc"])
print("the run wrote the orders its generator issued:", plant.demand_trace.sha256 == trace.sha256)
again, again_kpis, _ = run(config, demand=plant.demand_trace)  # the recorded trace; no generator is called
digest = plant.env.fingerprint().digest
assert digest is not None  # the run helper enables the digest
print("the replay has the run's digest:", again.env.fingerprint().digest == digest, "and its KPIs:", again_kpis == kpis)

# A failure: a battery too small for the first A mission, after a warm-up of 300 s.
small = config.with_overrides(
    {
        "energy.battery": "active",
        "energy.E_max": 0.001,
        "energy.consumption_by_meter": 0.0001,
        "energy.charging_rate": 0.001,
        "run.warm_up": 300,
        "run.observation_duration": 3300,
    }
)
_, kpis, ended = run(small, demand=trace)
print(
    ended.kind,
    "at",
    ended.diagnosis.time,
    "s; its KPIs cover",
    round(kpis["coordinator/observed_duration"], 1),
    "s of the",
    kpis["coordinator/planned_duration"],
    "s planned",
)

# An invalid decision: a vehicle left on a service node.
_, _, ended = run(config, demand=trace, rest=AlwaysStay())
print(
    ended.kind,
    ended.diagnosis.slot,
    ended.diagnosis.rule,
    ended.diagnosis.inputs["rule_id"],
    "at",
    ended.diagnosis.time,
)

# A demand error is not a failure: the first order's appointment is less than k after its issue.
_, _, ended = run(config, demand=five_orders(lead=1000.0))
print(type(ended).__name__, "is not a RunFailure:", not isinstance(ended, RunFailure))
```

The output shows two orders completed of the two whose deadline is in the window (orders 1 and 2; order 3's deadline is exactly at the horizon), the three mean mission times, a replay of the first run's recorded trace with that run's digest and KPIs, a `battery_depleted` failure at 623.8 s whose KPIs cover the 323.8 s from the end of the warm-up, an `invalid_decision` at 771 s on the slot `rest`, and a `DemandError`. `coordinator/orders_due_completed` counts only the orders whose deadline lies in the window (`orders_due`), so this run's 2 are not the 3 of 5 issued orders that [the example](../examples/intralogistics.md#plant-warehouse) prints, which counts every issued order that completed: that count is `coordinator/orders_completed`.

**Averaging by hand.** `run` returns the KPIs of a run that ended in a failure or an error as well, over the window up to its stop: the run of the last case above ended by a `DemandError` and reports `observed_duration` 600 s, not 3600 s. A mean that includes such a run is wrong and says nothing. In a loop of your own keep only the runs with `ended is None`, and read the ones that stood still before you average them (see [Failures](#failures)). The loop uses `run`, `config` and `trace` of the block above, so it belongs in the same script:

```python
kept = []
for seed in range(1, 6):
    _, kpis, ended = run(config.with_overrides({"run.seed": seed}), demand=trace)
    if ended is None:  # a RunFailure or a DemandError is reported apart and never averaged
        kept.append(kpis["coordinator/orders_due_completed"])
```

The supported way to average replications is an experiment ([Experiments with a plant](#experiments-with-a-plant)): it leaves a failed replication out of every mean, interval and difference, lists it apart with its kind and instant, and pairs configurations by replication index.

The same scenario, as a script that also writes the configuration to a file, sizes it and prints a report, is the [plant warehouse example](../examples/intralogistics.md#plant-warehouse).

## Reference policies

The plant ships a reference policy for every slot, chosen **by name** from a registry, so that a first study needs no code of its own and a comparison has a baseline that others can name. None is selected by default (W7): `plant_controller` fills only the slots it is given, and `build_plant` lists the required slots that stay empty and builds nothing ([The controller and the preflight](#the-controller-and-the-preflight)). A name is the policy's class name, one for each class, with no alias (W57). They are baselines, not optima.

| Slot | Name | Rule | Ties, stream | Asked at |
|---|---|---|---|---|
| `area_assignment` | `AssignAtRelease` | eligible orders by (appointment, sequence); an order is assigned once `now >= appointment - k` to the first free area by (dock, area); `Wait` until the next release for orders not yet releasable | none; no draw | `AREA_ASSIGNMENT_TRIGGERS` |
| `area_assignment` | `AssignAtRetrievalStart` (`margin_factor=1`, `margin=0`) | as `AssignAtRelease`, with each order's release replaced by its start, `max(release, appointment - ((1 + margin_factor) x T_B(q) + margin))`: the instant at which fleet B must start its retrieval for the order to be staged by its appointment, by a nominal estimate with a margin of `margin_factor` times it (below), and the area a free one of the dock with the least committed work (W111); `Wait` until the least start | none; no draw | `AREA_ASSIGNMENT_TRIGGERS` |
| `storage` | `RandomFreeSlot` | one free, unreserved rack slot, uniformly | stream `policy.storage`; one `random()` per question | helper, asked by the missions slot |
| `storage` | `RandomNearestSlot` | uniformly among the free slots of least nominal time from the pallet's line: route distance over `v_loaded` of fleet A plus level height over its lifting speed | within 1e-9 s of the least; stream `policy.storage` | helper |
| `retrieval` | `RandomPallet` | one available pallet of the SKU, uniformly | stream `policy.retrieval` | helper |
| `retrieval` | `FifoPallet` | the available pallet that entered the warehouse first (its creation time if it never entered a slot by a drop-off) | by creation order (`view.ordinal`) | helper |
| `retrieval` | `NearestPallet`, `FarthestPallet` | the available pallet with the shortest, or the longest, loaded route to the order's drop position | within 1e-9 m, by creation order | helper |
| `missions_ab` | `OldestRequestNearestVehicle` | A requests (pallets ready on a line) and B requests (the assigned orders' SKUs with a residual) in one queue by the instant each opened; the first that can be served gets the nearest free vehicle of its fleet; one mission per answer, none queued; the rules of rows and aisles below | within 1e-9 m, by the vehicle's index in its fleet; no draw | `MISSIONS_AB_TRIGGERS` |
| `missions_c` | `ByAssignmentNearestVehicle` | the trucks at their docks by assignment number; the pallets of the pick column by decreasing row, skipping a held row; the nearest free C vehicle the dedication allows | as above; no draw | `MISSIONS_C_TRIGGERS` |
| `rest` | `NearestParking` | the nearest parking area of the fleet with a free place; the fleet layer's slot | the fleet's order of its areas | `REST_TRIGGERS` |
| `charging` | `ThresholdThenFull` (`threshold=0.2`, `until=1.0`) | charge to full at the station the level covers, nearest first, when the level is at most the threshold | by the text of the vehicle's id | `VEHICLE_IDLE`, `VEHICLE_READY` |
| `charging` | `EnergyAware` (`reserve` from the plant, `until=1.0`) | charge when the level does not cover the next mission and the way to a station, with a margin of `reserve` times the capacity; by its name the margin is derived from the plant's network (below, W97) | by the text of the vehicle's id | `VEHICLE_IDLE`, `VEHICLE_READY` |
| `traffic` | `WaitOnly`, `StandardTrafficPolicy` | the traffic policies of the fleet layer: a blocked vehicle waits; or the standard reactions (reroute, make way, give up, break a deadlock) | | during a travel |
| `routing` | `ShortestDistanceRouter`, `FastestRouter`, `CongestionAwareRouter` | the fleet layer's routers | | during a travel |

**The reference set** is the named policies of SR-01 with `AssignAtRetrievalStart` for area assignment (W96): `AssignAtRetrievalStart`, `RandomNearestSlot`, `FifoPallet`, `OldestRequestNearestVehicle`, `ByAssignmentNearestVehicle`, `NearestParking`, `WaitOnly` and `ShortestDistanceRouter`, with a charging policy when the battery is active. The examples and the tutorial use it. SR-01 as the companion lists it (§16.1) names `AssignAtRelease`, and so do the hand-derived chronology of its first order and the tests that pin a run's values; [the reference table](#the-reference-table) shows both policies.

**`AssignAtRetrievalStart` holds stock in the rack (W96).** Under `AssignAtRelease` an order holds its staging area from its release, `appointment - k`, so fleet B takes each of its pallets out of the rack as soon as fleet A has stored it, and the stock stands in the staging areas (in a plant that the sizer computed for orders of a truckload, the racks never held more than 6 of 96 pallets). `AssignAtRetrievalStart` gives an order its area only at its start, `start(o) = max(release, appointment - ((1 + margin_factor) x T_B(q) + margin))` (`margin_factor`, a multiple of the order's own `T_B(q)`, is 1 unless given, the reference set's (W103); `margin`, in seconds, is 0 unless given), so that its pallets wait in the rack until then. `T_B(q)` is a nominal estimate of fleet B's work for the order's `q` pallets: `rounds(q) x t_B`, where `rounds(q)` counts the B missions made one after another when fleet B fills the order column by column, three rows to a column, at most `N_B` at once (the sizer's count, S-30), and `t_B` is a B mission with each term at its largest: the longest unloaded route from a staging position to a rack slot and the longest loaded route back, both by `view.distance`, the top level lifted and descended, and fleet B's base times, all read from the view and `view.config`. These terms are computed at the first question of a plant and kept. In SR-01 (`q` 6, `N_B` 1) `t_B` is 65.8 s and `T_B` 394.8 s: order 1, released at 600 s with its appointment at 1800 s, gets its area at 1800 - (394.8 + 394.8) = 1010.4 s with the reference set's factor 1 (at 1405.2 s with no margin). The start is counted back from the appointment, not the deadline, because a truck enters its dock only once its order holds an area: a later start would keep a punctual truck in the yard. The estimate is not a bound: it leaves out other orders' retrievals, the A missions, the rules of rows and aisles, traffic and a vehicle's way to its first pallet, so an order can be staged after its appointment (with no margin about a quarter of SR-04's orders, [measured below](#traffic-policies-under-the-reference-policies)), and the allowance less the loading is what absorbs that. Where it does not, lateness rises with no margin: in the three hours of `examples/plant_user_policy.py` the mean lateness was 29.4 s against 6.6 s under `AssignAtRelease` on the same orders with no margin, and is 11.3 s with the reference set's margin (W103); in SR-03A under random demand no rise is shown (the review's runs of `benchmarks/plant_deadlock_survey.py --random 5160000:5160200` under each policy, paired by seed: +0.13 ± 0.61 s of mean lateness over 200 runs, which is not distinguishable from 0, and an earlier measurement of 2.5 s against 1.8 s did not reproduce). The reference set's margin is one more `T_B(q)` (`margin_factor` 1, W103): of 0, 0.25, 0.5 and 1 it is the smallest whose yard wait in SR-04 is within noise of `AssignAtRelease`'s, measured with the first free area before the dock rule below (W111) was added; the factors below 1 were not measured with the dock rule. It keeps a rack-stock gain there (a factor of 1.5 or more reaches back past SR-04's `k` and decides as `AssignAtRelease`). A larger `margin_factor`, or a `margin` in seconds, starts each retrieval earlier still, at the cost of less time in the rack.

**The area: the dock with the least committed work (W111).** Of the free areas, `AssignAtRetrievalStart` takes the first, by (dock, area), of the dock with the fewest orders assigned to it and not departed (those whose truck waits in the yard for it among them), read through `view.orders()` and `view.dock_of(area)`. `AssignAtRelease` takes the first free area by (dock, area) and is not changed (the hand-derived chronology of SR-01 and the pinned runs fix it). It assigns at the release, when the areas are scarcer; in the realistic plant that spread its trucks evenly (about 20 at each of six docks on one seed), but in SR-04 it is uneven (the areas of dock 0 assigned 0.72 and 0.61 of the window against 0.48 and 0.30 for dock 1's, over ten seeds) and it pays for that in yard wait, as the figures below show. A policy that assigns late finds many areas free, and first-free then gives order after order to the lowest dock: in the realistic plant with first-free at factor 1 (one seed, a day) the six docks took 31, 27, 23, 21, 12 and 6 trucks against about 20 each under `AssignAtRelease`, and every yard wait was a truck waiting for its dock. With the dock rule, on ten seeds each and against `AssignAtRelease` on the same seeds, the late share is the same and the yard wait shorter: in SR-04 by 28.7 s [14.3, 43.2] and 34.3 s [21.7, 47.0] (95 % intervals, two sets of ten seeds), in the realistic plant by 12.9 s [-7.1, 32.9] (within noise on the choice seeds) and 32.5 s [21.1, 43.9]; the rack holds a quarter to two fifths more, and the realistic plant's lines wait longer for a pick-up, by 0.031 of the window [0.023, 0.038] and 0.030 [0.024, 0.036]. With the first free area at the same factor, SR-04's yard wait was 2.9 s [-2.8, 8.6] longer than `AssignAtRelease`'s. The figures are in the companion's §15 and [the reference table](#the-reference-table). It never assigns an order before its release, and decides as `AssignAtRelease` for an order whose margin reaches back to its release, that is when `(1 + margin_factor) x T_B(q) + margin >= k` (here and above, `(1 + margin_factor) x T_B(q)` is the same quantity as the code's `T_B(q) + margin_factor x T_B(q)` up to rounding; the code evaluates the latter left to right, and the companion's §15 gives that order as normative, since a `Wait` compares the start exactly). A plant whose `k` the sizer computed with the default `safety_factor_k` of 1 often meets it: in one sized that way for orders of a truckload (`k` 1,660 s, `T_B(33)` 1,005.4 s) the reference set's window of `2 x T_B(33)` = 2,010.8 s reaches back past the release, so the policy decides as `AssignAtRelease` (the dock rule aside), while with `margin_factor` 0 each order starts `k - T_B(33)` = 654.6 s after its release; a larger `k` lets the rack hold more. `margin_factor` and `margin` are finite numbers at least 0 (an `int`, `float`, `Decimal` or `Fraction`), `margin` in seconds: `policy("area_assignment", "AssignAtRetrievalStart", margin=60)`. One instance may serve several plants.

`policy(slot, name, **params)` builds one (`policy("charging", "ThresholdThenFull", threshold=0.3)`), with a `KeyError` that lists the slots, or the slot's names, or names the slot a name belongs to. `plant_controller(area_assignment=, storage=, retrieval=, missions_ab=, missions_c=, rest=, charging=, traffic=, routing=)` takes a name or an object for each slot, so a policy of your own replaces one slot and the others stay names: `plant_controller(**(names | {"retrieval": LowestLevelPallet()}))` (a keyword given twice is a `TypeError`, so a dictionary of every slot is overridden by merging). A name is built without parameters; a reference policy given for another slot, or a reference class where an instance is wanted, raises a `TypeError` that says so. A slot not given stays empty. `OldestRequestNearestVehicle` asks the storage and retrieval helpers, so `uses_helpers=False` with it raises `ValueError`; `ByAssignmentNearestVehicle` asks none. `REFERENCE_POLICIES` is the read-only registry, by slot, in the order of the plant's slots.

```python { .run }
from simulatte.intralogistics.plant import REFERENCE_POLICIES, plant_controller, policy

for slot, names in REFERENCE_POLICIES.items():
    print(f"{slot:<16}{', '.join(names)}")

controller = plant_controller(retrieval="FifoPallet", charging=policy("charging", "ThresholdThenFull", threshold=0.3))
print(type(controller.retrieval).__name__, controller.charging.threshold, controller.rest)  # a slot not given is None

for call in (
    lambda: policy("retrieval", "FiFoPallet"),
    lambda: policy("storage", "FifoPallet"),
    lambda: plant_controller(rest="StayInPlace"),
):
    try:
        call()
    except KeyError as error:
        print(error.args[0])
```

**What every reference policy keeps to.** It reads only the view's listed queries and the documented fields of what they return (W80, [What a policy may read](#what-a-slot-sees-plantview)): no attribute that starts with `_` but its own, and neither `env` nor `coordinator`. A policy that draws (`RandomFreeSlot`, `RandomNearestSlot`, `RandomPallet`) draws only from the stream that `attach` gave it, `policy.storage` or `policy.retrieval`, and only with `random()`: one draw per question, whatever the number of candidates, by the index rule `floor(u x n)`, made and left unused when there is no candidate. So the draws of a run depend on the questions asked and not on the state the candidates come from, and one instance serves one plant (`attach` twice raises `RuntimeError`). Distances are lengths over the plant's network (`view.distance`, in metres) and nominal times are in seconds; two values within 1e-9 are a tie, broken by an index and never by the text of an id (`AB-10` comes after `AB-9`): a vehicle's position in its fleet, a pallet's creation order, a slot's order in the view, an area's (dock, area). The missions policies keep no memory between questions: what they decide is read from the view each time.

**`EnergyAware` by its name takes its margin from the plant (W97).** The missions slots give a mission to a free vehicle, and a vehicle on a rest or make-way move is free (F-14): its mission starts where the move ends, with no `VEHICLE_READY`, so `EnergyAware`'s check before a mission does not see it; nor does it see the rest move that follows every mission. With a margin of 0, a vehicle can end mission after mission just above the energy of its way to a station until it can no longer reach one: a plant of seven vehicles with a battery of 0.1 kWh (1,000 m of range) failed `battery_depleted` after 2,750 s, a B vehicle sent to charge from a staging row with about a tenth of that way left. So `policy("charging", "EnergyAware")`, and the name given to `plant_controller`, build an `EnergyAware` whose `reserve` `build_plant` sets to the energy of `4 x (D + 2 x W) + 13.6` metres as a share of `E_max`. Between two decision points of the charging slot a vehicle makes at most four travels: the rest of a rest or make-way move, a mission's unloaded and loaded travels, and the way from the mission's destination to a station; a C vehicle also travels the truck's bed, 13.6 m. The fleet layer composes each travel from the way out of the row the vehicle stands in, by the side it entered, a route outside the rows that keeps off every other row's nodes, and the way into the row of its destination: W is the longest way between a row's junction and the position farthest from it (15.3 m in the reference plants: 2.5 m to the access node, 12.8 m along the row), and D the longest of the shortest routes between two nodes outside the rows over the network without the rows' nodes. So no travel is longer than D + 2 x W, and a vehicle that the slot leaves uncharged can still reach a station at the next decision point, where the slot sends it. In SR-02 (D 30.5 m, from station A to station B; 1 kWh at 0.0001 kWh a metre) the reserve is 0.0258; in the plant above, 0.261. Read it after the build as `controller.charging.reserve`. A large reserve, near `until`, keeps the batteries but sends the vehicles to charge after a few missions each, and their traffic to and from the stations is what deadlocks under `WaitOnly` ([the parking and station swap](#known-limits-of-traffic), W84); use `StandardTrafficPolicy` with it. The plant above meets the swap once in three runs of four hours under `WaitOnly` with the derived reserve of 0.261, and none under `StandardTrafficPolicy`. A margin not below `until` cannot keep the bound, since a vehicle charged to `until` would need a charge again: `build_plant` then raises `ValueError` and builds nothing, which in an experiment is a failed replication with no result, not the `battery_depleted` result of a run (give a `reserve` of your own, or a larger battery); its message gives the bound's metres with D, W and the bed, `E_max`, and the least `E_max` that passes, or, when `until` is below 1 and is the small term, the `until` to raise it to, each the least value of four significant digits that the build's own test accepts. It also says that a battery that only passes is not a size to run at, and names the size below which the build warns. Nor is a battery just above that threshold a size to run at. In [the realistic plant](../examples/intralogistics.md#plant-realistic) as first written, with an order every 600 s and a rack of seven aisles (D 64.6 m, so 394.4 m and 0.03944 kWh) the derived margin is 0.79 of a battery of 0.05 kWh and 0.66 of one of 0.06 kWh. With 0.05 kWh, `HOURS = 8` and the seeds 1 and 2, both runs failed `deadlock` under `StandardTrafficPolicy`, seed 1 at 25,202 s and seed 2 at 18,029 s; with 0.06 kWh both completed (`examples/plant_realistic.py` as it then was, with `E_max=1` replaced; macOS arm64, CPython 3.14). So `build_plant` warns when the derived margin is more than half of `until`: the vehicles then keep more of each charge in reserve than they work with. The warning is a `BatteryWarning`, a `UserWarning` of its own category that `warnings.filterwarnings` can silence or turn into an error. It is raised before the build: silenced or shown, the plant is then built; made an error, it raises and nothing is built. It gives the same terms as the refusal and the least `E_max` that keeps the margin at half of `until` or below (0.07888 kWh in that plant, a margin of exactly 0.5, which does not warn; the least `E_max` that passes there, 0.03945 kWh, gives a margin of 0.9997 and warns), or the `until` to raise to when that is the small term. Half lies below the smallest margin measured to deadlock, 0.79, and it also warns for 0.06 kWh, whose two runs completed. What the bound does not cover: it counts the routes of `ShortestDistanceRouter` as planned, so a longer route (another router, a reroute or a give-up of `StandardTrafficPolicy`, a make-way move during a mission's retry delay) and a vehicle moved off a service node while its request waits at a full station are outside it, and a battery too small for one mission still fails the run (E-09). `policy("charging", "EnergyAware", reserve=r)` is the class itself with your margin, as before; the object `EnergyAware()`, given to `plant_controller` or `PlantController`, keeps the class's margin of 0 and empties batteries as the plant above did. Like a policy that draws, one instance serves one plant: a second `build_plant` with it raises `RuntimeError`, before it builds anything.

**The stock rest and charging slots break ties by the text of the vehicle's id.** `NearestParking`, `ThresholdThenFull` and `EnergyAware` are the fleet layer's slots, written before the plant's indices existed, and the plant does not change them: from ten vehicles in a fleet, `AB-10` precedes `AB-2` there. No fleet of the plant's tests and measurements has ten vehicles.

**Legality, in brief.** A reference answer is one the plant would accept, so that no reference policy ends a run in `invalid_decision`: an A answer names a free vehicle of fleet A and a slot the storage helper has validated; a B answer names an assigned order with a residual, the drop position that A-31 allows and a pallet the retrieval helper has validated; a C answer names an order whose truck is at its dock, a pallet of its pick column and the truck's first free position, and respects dedication; `AssignAtRelease` and `AssignAtRetrievalStart` name an eligible order and a free area; `NearestParking` sends a vehicle to an area with a free place, and a valid plant has a parking place for every vehicle of each fleet. Every line is a test of `tests/intralogistics/plant` (`test_reference_missions.py`, `test_reference_helpers.py`). Beside them the suite and `benchmarks/plant_policy_safety.py` run random worlds, drawn from the network of the plant's own tests, with one to three vehicles a fleet, shared or separate management, an active battery or none, automatic profiles and a name drawn for each slot (never `StayInPlace`, which is not in the registry): the suite's 40 worlds end without an invalid decision, a stalled round or a wait for a staging row, and so do the 1,000 worlds of the benchmark (`--worlds 1000 --first 9961000`) but for the failures below. The figures of the 1,000 worlds are those of `AssignAtRelease`, the only area assignment name of the registry when they were run: about half of the same worlds now draw `AssignAtRetrievalStart`, and `--area-assignment AssignAtRelease` puts the old name back in every world and leaves every other draw as it was; the 1,000 worlds were run again with the name drawn, as the suite's 40 worlds draw it, and that run is given after these figures. Of the 1,000, 524 have `congestion`, so a traffic controller that can wait or deadlock (`WaitOnly` 266, `StandardTrafficPolicy` 258): under `AssignAtRelease` in every world, five deadlocks, all under `WaitOnly` (three of W71's first residual and two of the shape `aisle_crossing`, described at the end of this section) and none under the standard policy. No run fails with `battery_depleted`: before W97 nine did, all with `EnergyAware` by its name and its reserve of 0, which covered no rest move and no mission given during one; the 278 worlds that draw it were run again with the derived reserve and all reach their horizon. The other runs reach their horizon too, 172 of them standing still by W82's second rule, which the record reads as lulls of the drawn demand and as plants too small for their demand.

**The 1,000 worlds with the reference set's area assignment as first built.** Run again with the area assignment drawn as in the suite (`--worlds 1000 --first 9961000`, no `--area-assignment`; macOS arm64, CPython 3.14, one run on a workstation under load): 544 worlds draw `AssignAtRelease` and 456 `AssignAtRetrievalStart` as the reference set then had it, with no margin and the first free area (W96 as first built; the worlds were not run again under W103's margin and W111's dock rule). Of the same 524 congested worlds, five deadlock, all under `WaitOnly` and none under `StandardTrafficPolicy`: one of the 544 worlds with `AssignAtRelease` (`aisle_crossing`) and four of the 456 with `AssignAtRetrievalStart` (two of W71's first residual, one `aisle_crossing`, and one that the benchmark names `other`, which is `aisle_crossing` at a two-place node, described at the end of this section). None is illegal (no `invalid_decision`, no `stalled`, no wait for a row, no deadlock in which a vehicle holds a lane zone), none raised, none fails with `battery_depleted` (546 worlds have an active battery), and 170 stand still by W82's second rule. So the worlds that draw `AssignAtRetrievalStart` met 4 deadlocks (4 of 456) where those that draw `AssignAtRelease` met 1 (1 of 544), all under `WaitOnly`: a count on one platform, not a rate; the old figures above stay `AssignAtRelease`'s. Seed 9961320, the world of the `other` shape, completes under `AssignAtRelease` and deadlocks under `AssignAtRetrievalStart`, and the same shape deadlocks under `AssignAtRelease` in another world (seed 7340110, below), so it belongs to neither area assignment.

### Rows, aisles and the order of service

**Rows are the policies' rule (F-34).** The reference mission policies never give a vehicle a mission whose staging-side position lies in a row that another vehicle holds, for fleet C as for fleet B, so that at most one active mission is in a row and no vehicle of theirs waits for a row ([Known limits of traffic](#known-limits-of-traffic)). It is not a rule of the plant: the plant checks only that a vehicle is not given a position the lane forbids, and a policy of your own may send several vehicles to one row. Without the rule, two C vehicles deadlock at a dock with one staging area (W83); with it, no wait for a row was met in the 1,000 worlds of the benchmark or in SR-03A's run of 3,600 s with a constant demand.

**Aisles are the plant's zone and the policies' rule (W72, W77).** The zone is the plant's: each rack aisle is one capacity-1 hold-back zone, so that a policy cannot put two vehicles inside an aisle. The rule that keeps vehicles from waiting for one is the policies': at most one active mission per aisle, a mission being active in an aisle while its pick-up or drop-off slot lies there (`view.held_aisles(agv)` leaves out the vehicle itself). A user's policy that queues vehicles for one aisle makes them wait on the backbone node that the vehicle leaving the aisle needs, and meets W71's limit under `WaitOnly`.

**The order of service (W78, W86, W88).** A held aisle goes to the oldest open request, whatever its fleet: A and B requests are one queue, ordered by the instant each opened (an A request when its pallet is ready on its line, `view.ready_at(pallet)`, a B request when its order is assigned its area, `order.assigned_at`), ties to retrieval first, since it feeds a truck with an appointment, then by pallet number for A and by order and position for B. Within one question of the policy, a request passed over because its aisle is held **reserves that aisle** against every younger request of either kind (W88): no slot or pallet of it is given to them in that question, and nothing is kept between questions. The reservation is what makes the order of service real. As first worded (the first request that can be served is served) the vehicle that had just concluded an A mission, standing idle in the aisle, kept taking the next A request into the aisle while an older retrieval was passed over, and in SR-01 B1 waited from 631.9 to 760.3 s.

The reservation has a **cost**, which this guide states with its figures. In a plant with one aisle the A vehicle leaves the aisle after each mission and parks until the retrieval has had its turn: in SR-01's first order, by hand, A6 concludes at 936.8 s against 756.9 s as first worded, and B6 at 994.9 s against 1101.0 s. Over the 50 runs of one hour of SR-01 with order spacings from 300 to 790 s (`benchmarks/plant_deadlock_survey.py --family sr01-fixed --area-assignment AssignAtRelease`, and `--policy as-first-worded` for the other column; all under `AssignAtRelease`), the production line waits longer for a pick-up with the reservation, 1,529.3 s of the hour (a share of 0.425) against 865.9 s (0.241) as first worded (the share is `PlantKPIs`' `coordinator/line-L1:pickup_wait_share`, and the time is that share times `observed_duration`, W92), longer in every one of the 50 runs, by 366.7 to 1,053.0 s; the orders completed are 3.72 against 3.58 a run, more in 7 runs and fewer in none, since retrieval completes the trucks sooner. On SR-04, which has two A vehicles, two B vehicles and four aisles, the orders are equal run by run (777, 814 and 762 orders in the three seeds of the next section) and the lines wait about 0.2 to 0.3 % less with the reservation. The reservation belongs to one method of `OldestRequestNearestVehicle`, `reserve`; the as-first-worded policy that these measurements use is a test helper (`AsFirstWorded`) and is not in the registry.

**Why `StayInPlace` is not a named rest policy (W75).** A plant mission ends on a service node, where a `Stay` is invalid under a traffic controller that controls occupancy (F-13). Under `congestion` the stock slot does not answer `Stay` there: it sends the vehicle to the node of the standard search, a parking area of its fleet when one has a place, so it behaves as a parking policy whose choice of area can differ from `NearestParking`'s. Under free flow the rule is not checked and the slot does stay in place, which with the aisle rule stops retrieval and the whole plant, silently ([Traffic](#traffic-backbones-rows-and-aisles)). It does not fail by construction, and a user may pass it as an object.

**What a slot may read.** The configuration's demand laws, the deviation law of truck arrivals included, and never a realisation before its event (W76); and the view's listed queries with the documented fields of what they return, nothing reached through the environment or the seed (W80). [What a slot may know of the demand](#what-a-slot-sees-plantview) states both, and `Pallet.created_at`, which `FifoPallet` reads, is a documented field.

### Traffic policies under the reference policies

`WaitOnly` is the reference traffic policy of SR-01 to SR-04 (W85), so that reference results depend on no deadlock-breaking heuristic. What to expect of it is a rate and a shape, not a guarantee. The measurements below used the named policies with the aisle zones, on CPython 3.14.3 on macOS (arm64), one process per run, and `AssignAtRelease` for area assignment unless a line names `AssignAtRetrievalStart`: they were taken before the reference set took it (W96), and only SR-03A's survey and SR-04 to `t_1` were taken again under it, first with no margin and then as the reference set now has it (W103, W111); `benchmarks/plant_deadlock_survey.py` and `plant_load.py` now run the reference set's policy unless given `--area-assignment AssignAtRelease`, which reproduces the others; a failed replication is reported apart and never averaged. They are on the seeds written beside them, not samples from which a rate generalises, except where a rate is said.

- **SR-01, SR-02 and SR-04 as given: no failure.** SR-02 runs to its horizon with no failure; 0 of 300 runs of six families of the aisle investigation under `WaitOnly` (50 runs each of SR-01 as specified, SR-01 with `N_B` 2 with fixed and with random demand, SR-01 with shared A and B management with fixed and with random demand, and SR-04 to 432,000 s); and 0 of 150 more in three SR-03A families, which have four AB vehicles on a backbone and are the next item's; and SR-04 to its `t_1` (the 604,800 s warm-up and the window of 2,592,000 s), seeds 20261129 to 20261131, ran to the end with no failure under both traffic policies.
- **SR-03A, which has four vehicles on a backbone: no failure either, a count and not a rate.** 0 of 201 runs with a constant demand (an order every 300 s, 20261129 and 9960200 to 9960399) and 0 of 200 under random demand (exponential interarrival with a mean of 300 s). That review measured about 1 run in 50 of one hour of SR-03A under random demand, the failure being W71's first residual (four vehicles head-on across two two-place nodes, `B:5` and `H1:out`); that figure was measured with the repository's test policies, a different aisle rule and an earlier generator, and it is not reproduced with the named policies. 0 of 200 would occur with a probability of about 1.8 % if the named policies failed 1 run in 50, so their rate is likely lower; it does not show the residual absent, since a one-sided 95 % upper bound on the rate is about 1.5 %. Both counts were taken on one platform (macOS arm64); under random demand the orders of a seed can differ on another platform ([What the draws reproduce](#the-built-in-demand-generator)). These counts are those of `AssignAtRelease`. The survey was run again with the reference set's `AssignAtRetrievalStart` (W96), which leaves more pallets in the rack and so more B missions in the rack aisles, on the same seeds (`benchmarks/plant_deadlock_survey.py --seeds 20261129 9960200:9960400` and `--random 9960400:9960600`): 0 of 201 and 0 of 200 failed and none stood still; under `AssignAtRelease` on the same commit 0 of 201 and 0 of 200 failed, and one run under random demand (seed 9960534) is labelled as standing still by the survey's rule as first written, a lull of the demand that W82 as amended does not count. Under the reference set as it now has it (`margin_factor` 1 and the dock rule, W103 and W111), on the same seeds: 0 of 201 and 0 of 200 failed; one run under random demand (seed 9960483) ends with a stuck wait and a wait open for 12.6 s, a mission having concluded 0.8 s before the end, which the filter of [Failures](#failures) lists and which is not a standstill. With no margin, the orders completed are the same (7.0 a run at constant demand under both, 6.87 against 6.90 under random demand); the lines wait longer for a pick-up at constant demand (a share of 0.316 of the window against 0.247) and as long under random demand (0.387 against 0.389). A rise in lateness is not established here: under random demand the 197 runs paired by seed that complete an order have a mean lateness of 2.54 s against 1.82 s (by 0.73 s, a 95 % interval of about ± 0.55 s), but the review's runs of the same survey on other seeds (`--random 5160000:5160200` under each policy), paired by seed over 200 runs, give +0.13 ± 0.61 s, which is not distinguishable from 0, and the late share is 0.019 against 0.017 (not distinguishable). B missions take 59.8 s against 53.1 s (longer in 199 of 200 runs; the reason was not measured), and +6.2 ± 0.7 s on the other seeds (longer in 198 of 200); at constant demand no order is late under either. Where lateness does rise, as in the three hours of `examples/plant_user_policy.py`, it is the cost of no margin, which the reference set no longer has: its margin of one more `T_B(q)` (W103) brings that script's mean lateness from 29.4 s to 11.3 s (6.6 s under `AssignAtRelease`), and a larger `margin_factor` or a `margin` in seconds starts each retrieval earlier still.
- **More vehicles, and fleets that charge: `StandardTrafficPolicy`.** Under `WaitOnly` with the named policies, 38 of the 943 survey runs of the families measured fail (the names are those of `benchmarks/plant_deadlock_survey.py --family`, run with `--area-assignment AssignAtRelease`): the review's larger fleets (SR-04 with four vehicles in each fleet, three lines and six docks, `sr04x-drawn`) 30 of 30, four AB vehicles under shared management (`sr04-shared`) 4 of 30, SR-04 with a battery of 0.1 kWh over two days (`sr04-battery`) 1 of 30, the parking and station swap of W84, and its minimal case 3 of 3. The first, all 30, are W71's first residual; of the second, one is that residual and three are of a shape in which two waiters fill the backbone node that the occupant of an aisle needs, which the aisle rule cannot keep out (it looks at the aisle of a mission's slot, not at those a route crosses); the third and fourth are the swap. Under `StandardTrafficPolicy` **none of the 943 runs fails**: it met and resolved 331, 2, 1 and 3 deadlocks in those four families and ran each of their runs to the horizon, and in every other family the two policies give the same counts (no failure, the same orders completed): the standard policy meets no deadlock there, though it reroutes waiting vehicles, 4,606 times in the 30 runs of one family whose routes cross aisles and at most 6 times in any other. **Use `StandardTrafficPolicy` for larger fleets and for fleets that charge**, and keep `WaitOnly` as the reference of SR-01 to SR-04 and for comparisons that must not depend on a heuristic that breaks deadlocks. Its price where it acts is time: `sr04x-drawn` takes a median of 505.7 s a run under it against 48.7 s under `WaitOnly`, whose runs end at their deadlock (11 deadlocks resolved a run, 31 reroutes and 3 make-way moves in all); on SR-04 as given the two traffic policies give the same run, every KPI and the SimPy steps equal, and the wall time of one run to `t_1` is within 1 % (351 to 379 s a run, on a workstation under load; a full trace adds about 72 %).
- **SR-04 to `t_1` under `AssignAtRetrievalStart` as the reference set has it** (`margin_factor` 1 and the dock rule, W103 and W111; `benchmarks/plant_load.py --seeds 20261129 20261130 20261131`; macOS arm64, CPython 3.14.3, 376 to 399 s a run, three at once, load about 5.5): no failure, no deadlock and no stuck wait; 777, 814 and 762 orders completed, none late. An order's start is 6,556 s before its appointment against 7,200 s (`k`) under `AssignAtRelease`, so the rack holds a little more: a mean of 18.2, 19.2 and 19.3 pallets against 13.7, 14.7 and 15.2, and a maximum of 123, 138 and 173 against 119, 134 and 166. 8, 42 and 22 orders were staged after their appointment (at most 859, 3,659 and 4,570 s), against 8, 41 and 21 under `AssignAtRelease`; trucks wait less in the yard (a mean of 37.0, 32.5 and 48.9 s against 51.5, 59.0 and 89.4 s), since the orders are spread over the two docks.
- **The same with no margin and the first free area** (W96 as first built, measured on 2026-12-10): no failure, and the same orders completed and due under both policies, none late. In SR-04 an order's start is 3,278 s before its appointment against 7,200 s (`k`) under `AssignAtRelease`, so the rack holds more: a mean of 45.6, 47.2 and 45.8 pallets against 13.7, 14.7 and 15.2, and a maximum of 177, 200 and 227 against 119, 134 and 166. The estimate is not a bound: about a quarter of the orders staged, 201 of 778, 229 of 814 and 203 of 762 (on seed 20261129 one more order was staged than completed by `t_1`, 778 against 777, its truck still at the dock), were staged after their appointment (by at most 3,496, 6,124 and 6,709 s), against 8, 41 and 21 under `AssignAtRelease` (at most 941, 3,657 and 4,669 s); every truck still left by its deadline, since a truck is loaded while fleet B still stages and the allowance is 7,200 s, though the worst order, seed 20261131, was staged 6,709 s after its appointment, 491 s before its deadline, and seed 20261130 ends with one order past its appointment and not staged. Trucks wait longer in the yard (a mean of 81, 98 and 113 s against 52, 59 and 89 s), A missions take about 3 s more (39 s against 36 s) and B missions the same (102 s). SR-04 under `AssignAtRetrievalStart` has stuck waits where `AssignAtRelease` has none (3 on seed 20261129 to `t_1`; 1 on seed 20261129 and 3 on seed 20261131 in the runs of 7 days of the reference table as it was then printed, under the policy of this bullet; the table now printed has none); the runs completed and none was open at the end.
- **SR-04 to `t_1`.** Under `AssignAtRelease`, 777, 814 and 762 orders are completed in the three seeds (684, 702 and 672 of the orders due in the window, none late), with A, B and C missions of about 36, 102 and 57 s; the B missions take about 16 s more than the sizer's nominal time and the A missions about half of it, the reason not measured. The profile of a traced run gives, as own time, traffic control 22.5 % and the event bus and recording 26.9 %, and the reference policies' own code 3.1 %; their `decide`, counting the view queries and distances it calls, takes 18.8 % of the profiled time: the policies' linear scans do not dominate.
- **Three shapes of `WaitOnly` the reference policies cannot remove.** W71's first residual, which needs three or four vehicles on one backbone; `aisle_crossing`, which the 1,000-world benchmark found twice under `AssignAtRelease` (and twice more in its run with the area assignment drawn) and which no rule of the policies prevents; and a third, `aisle_crossing` at a two-place node, seen once in that second run and once more under `AssignAtRelease`, described after the next paragraph. In the world that was traced, a vehicle (AB-2) on a rest move after a drop-off in staging is routed through a rack aisle on its way to its parking and holds the aisle's zone. Another vehicle (AB-3), whose A mission into that aisle was confirmed before, has picked its pallet on the line's dead-end node and waits there, loaded, for the zone. The crossing vehicle, free on its rest move, is then itself given the next pallet of that line, and waits at the aisle's entrance for the line node that AB-3 holds. The aisle rule looks at the aisle of the slot a mission serves, not at the aisles a route crosses, so it cannot keep the crossing out. Both are results about the traffic policy. Under `StandardTrafficPolicy` the first shape was resolved in every run that met it; for `aisle_crossing` what is measured is indirect: the two worlds that met it were `WaitOnly` worlds and were not rerun, none of the 258 congested worlds of the benchmark that ran under the standard policy ended in a deadlock and none of the 943 survey runs failed, and `sr04-shared`, whose three-vehicle failures under `WaitOnly` are the relative of this shape, met and resolved 2 deadlocks. The third shape, from the world of seed 9961320 (three B vehicles, separate management for A and B, shared for B and C; `AssignAtRetrievalStart`, `WaitOnly`), is the `aisle_crossing` mechanism at a two-place backbone node: two waiters fill the node that the occupant of an aisle needs, so it takes three vehicles where the two-vehicle form takes two; it resembles three of the four `sr04-shared` failures. B-1 and B-3 stand on the two-place backbone node `B:1`, each asking for the zone of rack aisle `W0` and its exit node `W0:out`; B-2 holds that zone and `W0:out` and asks for a place on `B:1` to leave by. B-2 waits for `B:1`, which its two waiters hold, and they wait for the zone that B-2 holds, so none moves. All three routes are missions, two of them given to vehicles whose rest moves were interrupted, and the aisle rule, which looks at the aisle of a mission's slot, does not keep two vehicles from queuing for an aisle that a third is leaving. The same shape occurs under `AssignAtRelease`: in world 7340110 (a shared fleet of six; AB-1 and AB-4 on the two-place node `B:12`, AB-5 holding `aisle:W2`, a deadlock at 1,422.65 s) it deadlocks under `AssignAtRelease` and completes under `AssignAtRetrievalStart`, while seed 9961320 does the reverse, so which policy meets it is chance. Both worlds complete under `StandardTrafficPolicy`. In the scoped review's run over 300 fresh worlds (seeds 7340000 to 7340299), each forced to each area assignment in turn (the equivalent command is `benchmarks/plant_policy_safety.py --worlds 300 --first 7340000 --no-invariants --area-assignment AssignAtRelease`, then `AssignAtRetrievalStart`), `WaitOnly` deadlocked in 2 of 66 congested worlds under `AssignAtRelease` (this shape and one of three vehicles at an aisle and a line) and in 3 of 66 under `AssignAtRetrievalStart` (two of W71's first residual and one `aisle_crossing`), and `StandardTrafficPolicy` in 0 of 82 under either, with no illegal run: counts on one platform, in which the two policies cannot be told apart. Use `StandardTrafficPolicy`, which this guide already names for larger fleets, where such a plant must not stop.

## The KPIs

`plant.attach_kpis()` attaches, before the run, the plant's own collector `PlantKPIs` to the coordinator and the fleet layer's `FleetKPIs` and `TrafficKPIs` to each fleet, and returns them as a `PlantCollectors` (`.plant`, `.fleets` and `.traffic` by fleet key). It raises `RuntimeError` naming `attach_kpis` once the environment is activated, because KPIs attached then would miss the start of the window, and `ValueError` when a collector of the environment already produces one of their KPIs; in both cases nothing is attached. Collectors are observers: attaching them changes no digest, draw or decision (R-05).

KPIs are measured over the window `W = [t_0, t_1)`, `t_0 = warm_up`, `t_1 = t_0 + observation_duration`; events at `t_0` are inside and events at `t_1` are not processed. Nothing is emptied or restarted at `t_0`. The part of an activity inside the window is clipped to it, and an activity still open at `t_1` is counted in a separate "open" KPI and not as complete. In `PlantKPIs`, a mean over no observation is **absent** from the scalars and its count is present and 0. A KPI is read as `collectors.plant.scalars()["coordinator/<name>"]`; the fleet collectors' keys are `fleet-<key>/<name>`.

`PlantKPIs` (M-01 to M-09, M-11, M-13 to M-15):

| Read name | Unit | Population and size |
|---|---|---|
| `planned_duration`, `observed_duration` | s | the observation duration; the window actually observed (the stop less the warm-up after a failure), absent when it is not positive |
| `orders_due` | orders | `O_W`: orders whose deadline is in the window, whatever their issue time |
| `orders_due_completed`, `orders_incomplete` | orders | of `O_W`; completed means `loading_end` before `t_1` |
| `orders_completed` | orders | every order whose `loading_end` is in the window, whatever its deadline (M-15): the plain count of the orders completed in it; it counts an order completed in the window whose deadline is outside it, and leaves out an order of `O_W` that was completed before `t_0`; the same completions as `truck_throughput` times `observed_duration` |
| `incomplete_share` | fraction | `orders_incomplete / orders_due` |
| `lateness_mean`, `lateness_max` | s | `max(0, loading_end - deadline)` over the completed orders of `O_W`; `lateness_mean` is a mean over the completed orders only, and its t interval is on replication means and is not clipped, so it can reach below 0 |
| `late_share` | fraction | completed orders of `O_W` with positive lateness, over `orders_due_completed` |
| `overdue_count` | orders | incomplete orders of `O_W` past their deadline at the window's end |
| `overdue_delay_mean`, `overdue_delay_max` | s | the window's end less the deadline, over the overdue orders: a minimum delay, never a final one |
| `backlog_past_deadline`, `backlog_not_past_deadline` | orders | every issued order not completed at the window's end, whatever its deadline |
| `yard_wait_count`, `yard_wait_mean` | trucks, s | waits that ended (truck admitted) in the window: `entry - actual_arrival` |
| `yard_wait_open_count`, `yard_wait_open_mean` | trucks, s | trucks in the yard at the window's end, with their clipped waits |
| `dock_stay_count`, `dock_stay_mean` | trucks, s | stays that ended (truck departed) in the window: `departure - entry` |
| `dock_stay_open_count`, `dock_stay_open_mean` | trucks, s | trucks at a dock at the window's end, with their clipped stays |
| `truck_throughput`, `pallet_throughput` | 1/s | trucks departed, and pallets dropped into trucks, in the window over `observed_duration`; not limited to `O_W` |
| `dock_utilization` | fraction | occupation of all docks over `N_docks x observed_duration` |
| `rack_occupancy_mean`, `rack_occupancy_max` | pallets | time-weighted pallets present in the racks, and their maximum; a pallet counts until its pick-up ends |
| `rack_occupancy_relative` | fraction | the mean over the racks' slots |
| `rack_free_mean`, `rack_reserved_mean` | slots | time-weighted free slots, and slots reserved for a drop-off |
| `staging_pallets_mean` | pallets | time-weighted pallets in all staging areas |
| `staging_assigned_share`, `staging_assigned_empty_share` | fraction | the mean over the areas of their share of time assigned, and assigned and empty |
| `<area id>:pallets_mean`, `:assigned_share`, `:assigned_empty_share` | pallets, fraction | the same for one area (`area-0.0:pallets_mean`) |
| `pickup_wait_share` | fraction | the mean over the production lines of their share of the window with a finished pallet on the stand waiting for its pick-up: the time summed over the lines over `N_lines x observed_duration` (W92) |
| `<line id>:pickup_wait_share` | fraction | the same for one line (`line-L1:pickup_wait_share`): from the pallet's creation on the line's stand to its pick-up, clipped to the window; times `observed_duration` it is the time the line waits for a pick-up |
| `<t>_missions` | missions | missions of type `<t>` (`a`, `b` or `c`, by the origin holder: stand, rack, staging area) concluded in the window |
| `<t>_mission_time_mean`, `<t>_active_time_mean` | s | confirmation to conclusion, and first start to conclusion, over `<t>_missions` |
| `<t>_loaded_distance_mean`, `<t>_unloaded_distance_mean` | m | distance with and without the pallet on board, including the truck bed |
| `<t>_service_time_mean` | s | time in service, without the travel inside a truck |
| `<t>_open_missions`, `<t>_open_partial_mean` | missions, s | missions started and not concluded at the window's end, with their clipped time since the first start |
| `operational_occupancy`, `productive_activity` | fraction | over all vehicles: time with a started mission, waits included, and time travelling or in service for a mission in progress, over `N x observed_duration` |
| `<fleet key>:operational_occupancy`, `<fleet key>:productive_activity` | fraction | the same for one fleet (`A:operational_occupancy`; `AB` under shared management) |
| `traffic_wait_open_max` | s | the age of the oldest traffic wait of the plant's vehicles still open at the window's end, clipped to the window; 0 when no wait is open (M-13, W82) |
| `time_since_last_mission` | s | the window's end less the conclusion of the last mission (type `a`, `b` or `c`) concluded in the window; the window's length when none concluded in it (M-13, W82) |

A mission that gives up and starts again keeps its first start, so its retry delay is part of its active time. A revoked mission is dropped. `traffic_wait_open_max` and `time_since_last_mission` are measured at the window's end, the failure's instant after a failure, and are absent with `observed_duration`; they show a plant that stopped (see [Failures](#failures)).

`FleetKPIs` and `TrafficKPIs` of each fleet (keys `fleet-A/...`) report the vehicle time by the eight exclusive states (`time_idle`, `time_unloaded_travel`, `time_loaded_travel`, `time_service`, `time_traffic_wait`, `time_operational_wait`, `time_charging_wait`, `time_charging`, the shares of the fleet's vehicle-time, summing to 1 for a fleet), `utilization`, `missions`, `throughput`, `mission_time`, `empty_leg_time`, `loaded_leg_time`, `mission_distance` and `charges`, with `energy_consumed` and `energy_charged` when the battery is active (`request_wait` is never reported: the plant opens no transport request), and the traffic counters (`blocked_time`, `waits`, `stuck_waits`, `deadlocks_resolved`, `deadlocks_unresolved`, `reroutes`, `make_way_moves`, `give_ups`); see [Fleet KPIs](../intralogistics/reference/kpis.md#fleetkpis) and [Traffic KPIs](../intralogistics/reference/kpis.md#traffickpis). **A count of the fleet collectors is 0, never absent, for a window that was observed** (W81), as in `PlantKPIs`: the traffic KPIs and `missions` and `charges` are reported in every run that reaches the warm-up (a plain SR-01 run reports 0 for each of its fleets' traffic counts), so the mean of `fleet-<key>/waits` in an experiment's table is over all the completed replications, a replication without a wait counting as 0. A mean over no observation (`mission_time` with no mission concluded) stays absent. **One definition of vehicle time** (M-10 as amended by W87). `FleetKPIs` reports the vehicle's state, and the state stays `service` through every phase of a truck service, so for `FleetKPIs` the time on the truck bed is service time: fleet C's `time_service` includes the travel into and out of the truck, and `time_loaded_travel` and `time_unloaded_travel` leave it out. `PlantKPIs` keeps the split by mission phase: the travel inside a truck is travel, counted apart from the drop-off, and `<t>_service_time_mean` leaves it out. The two measure different things, the time of a vehicle by state and the time of a mission by phase, so fleet C's service share and `c_service_time_mean` differ by the bed time.

**What separates policies in SR-04, the load scenario.** Its service is at its ceiling: in a run to `t_1` on seed 7700001, 709 of the 709 orders due were completed with `lateness_mean` 0 and `late_share` 0, the racks held 15.5 of their 960 slots on average, and the two traffic policies gave the same run; the three seeds of the record above are alike (684, 702 and 672 orders due, none late). A policy cannot do better than that on the orders completed or on lateness, so in SR-04 those KPIs do not tell policies apart. Policies differ there on the times of their missions (`a_mission_time_mean`, `b_mission_time_mean`, `c_mission_time_mean`), on the time a production line waits for a pick-up (`coordinator/pickup_wait_share`, and `coordinator/<line id>:pickup_wait_share` for one line; the time in seconds is the share times `observed_duration`), on the vehicle time by state of each fleet (`fleet-<key>/time_*`, with `utilization`), on the yard wait of the trucks (`yard_wait_mean`) and, in a variant with an active battery (SR-04 as given has none), on the energy that the vehicles consume and charge (`energy_consumed` and `energy_charged` of a fleet). A loaded variant, the sizer's targets set at utilisations near 1 so that service itself differs between policies, is for the release after this one.

### The reference table

This table is what to check an installation against: the named reference policies on SR-01 to SR-04, on three seeds, under both area assignment policies, with the identity of each run's demand, its platform and its interpreter (W93, W96). It is printed by `benchmarks/plant_reference_table.py` of a checkout, and regenerated by

```bash
uv run --all-extras python benchmarks/plant_reference_table.py --out table.md
```

which runs the twenty-four runs below, each in a fresh process and three at a time, with a wall-clock limit and a cap on the SimPy steps of each, and exits 1 when a run does not complete (a failure, a standstill by [the filter of Failures](#failures), a run cut by a limit, an exception). It took 272 and 267 s in two runs on the machine of the table, a workstation shared with other work (`uptime` load averages 2.94 4.70 5.42 before the first and 4.13 4.70 5.22 before the second); it writes the table to standard output and its progress, timings and load to standard error, and prints no wall time, load or commit in the table, so that two runs on one machine print the same bytes (the two runs here did, byte for byte). `--area-assignments AssignAtRelease` runs the twelve runs of SR-01's policies alone. The parent stops a run at its limit, so the script uses no `SIGALRM` and runs on Windows as on POSIX; a run it cuts is listed as `cut`, with no figures. It needs the repository's test support, which names the policies (`named_controller`).

What runs. Each run is the plant of its scenario with the policies that `named_controller` of `tests/intralogistics/plant/named.py` names, once under each area assignment policy: `AssignAtRelease`, as SR-01 lists the policies (§16.1), and `AssignAtRetrievalStart`, the reference set's (W96). The other slots are the same in both: `RandomNearestSlot`, `FifoPallet`, `OldestRequestNearestVehicle`, `ByAssignmentNearestVehicle`, `NearestParking`, `WaitOnly` and `ShortestDistanceRouter`, with `ThresholdThenFull` for the charging slot of SR-02, whose battery is active. The two runs of a pair have the configuration, the seed and the demand in common, so they differ by the area assignment alone, and they are adjacent rows, told apart by the column "Area assignment". The traffic policy is `WaitOnly`, the reference of SR-01 to SR-04, so every row meets the same one; a comparison of your own policies with these rows is fair under `WaitOnly` and not under `StandardTrafficPolicy`. The configurations are those of [Reference configurations](#reference-configurations), and the demand is the built-in generator with their fixed composer, `FixedComposer` (every order of SR-01 to SR-03A is [(S1, 4), (S2, 2)] and of SR-04 [(S1, 22), (S2, 11)]). `PlantInvariants` are off. The seeds are those of the companion's three replications, 20261129 to 20261131.

- **SR-01** and **SR-02** (companion §16.1 and §16.2) run 3,600 s from a warm-up of 0, with an order every 600 s: five orders issued, of which the two whose deadlines fall in the hour are due. SR-02 is SR-01 with the battery active, so its vehicles charge before the first mission (under `AssignAtRelease` the first A mission is confirmed at 814.1 s).
- **SR-03A-D** (§16.3, AC-53's set-up) runs 3,600 s with an order every 300 s: eleven orders issued, five due. SR-03B is not run by the companion and is not here.
- **SR-04** (§16.4) runs to **1,209,600 s**: the companion's warm-up of 604,800 s and an observation window of **604,800 s** (seven days), not its window of 2,592,000 s (`t_1` of 3,196,800 s), so that the script takes a few minutes. The orders due are those whose deadline falls in that window, and the demand trace is that of the orders issued to 1,209,600 s, so its hash differs from that of a run to `t_1`. `--sr04-observation 2592000` runs the companion's window, a run of the 351 to 379 s given above; its figures are those of "SR-04 to `t_1`" in [Traffic policies under the reference policies](#traffic-policies-under-the-reference-policies), and are not in this table.

**Runs**

| Scenario | Seed | Area assignment | Run to (s) | Window (s) | Outcome | Demand trace | Platform | Interpreter |
| --- | ---: | --- | ---: | ---: | --- | --- | --- | --- |
| SR-01 | 20261129 | AssignAtRelease | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-01 | 20261129 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-01 | 20261130 | AssignAtRelease | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-01 | 20261130 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-01 | 20261131 | AssignAtRelease | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-01 | 20261131 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-02 | 20261129 | AssignAtRelease | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-02 | 20261129 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-02 | 20261130 | AssignAtRelease | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-02 | 20261130 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-02 | 20261131 | AssignAtRelease | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-02 | 20261131 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:8f699a661d4af5e02f35504029f7be1f82d29e7a683255b4384097122193046c` | Darwin arm64 | CPython 3.14.3 |
| SR-03A-D | 20261129 | AssignAtRelease | 3600 | 3600 | completed | `sha256:650d33fca500bb1e9c04386fc7dcf92bc93cb0263b1a7c4622939193d67618c2` | Darwin arm64 | CPython 3.14.3 |
| SR-03A-D | 20261129 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:650d33fca500bb1e9c04386fc7dcf92bc93cb0263b1a7c4622939193d67618c2` | Darwin arm64 | CPython 3.14.3 |
| SR-03A-D | 20261130 | AssignAtRelease | 3600 | 3600 | completed | `sha256:650d33fca500bb1e9c04386fc7dcf92bc93cb0263b1a7c4622939193d67618c2` | Darwin arm64 | CPython 3.14.3 |
| SR-03A-D | 20261130 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:650d33fca500bb1e9c04386fc7dcf92bc93cb0263b1a7c4622939193d67618c2` | Darwin arm64 | CPython 3.14.3 |
| SR-03A-D | 20261131 | AssignAtRelease | 3600 | 3600 | completed | `sha256:650d33fca500bb1e9c04386fc7dcf92bc93cb0263b1a7c4622939193d67618c2` | Darwin arm64 | CPython 3.14.3 |
| SR-03A-D | 20261131 | AssignAtRetrievalStart | 3600 | 3600 | completed | `sha256:650d33fca500bb1e9c04386fc7dcf92bc93cb0263b1a7c4622939193d67618c2` | Darwin arm64 | CPython 3.14.3 |
| SR-04 | 20261129 | AssignAtRelease | 1209600 | 604800 | completed | `sha256:ddc8ea1a8f90fc5826b7400611c52e7ad5d4a31dda0445523bca4e5aeab447e1` | Darwin arm64 | CPython 3.14.3 |
| SR-04 | 20261129 | AssignAtRetrievalStart | 1209600 | 604800 | completed | `sha256:ddc8ea1a8f90fc5826b7400611c52e7ad5d4a31dda0445523bca4e5aeab447e1` | Darwin arm64 | CPython 3.14.3 |
| SR-04 | 20261130 | AssignAtRelease | 1209600 | 604800 | completed | `sha256:beb479629d16ff85decdf38ae47daf2a838533d592afc94fe114d6a3ad537d93` | Darwin arm64 | CPython 3.14.3 |
| SR-04 | 20261130 | AssignAtRetrievalStart | 1209600 | 604800 | completed | `sha256:beb479629d16ff85decdf38ae47daf2a838533d592afc94fe114d6a3ad537d93` | Darwin arm64 | CPython 3.14.3 |
| SR-04 | 20261131 | AssignAtRelease | 1209600 | 604800 | completed | `sha256:c945aed775ed79370460c00b8827447589986bd1c1e0285a9910dc1cc9d2a704` | Darwin arm64 | CPython 3.14.3 |
| SR-04 | 20261131 | AssignAtRetrievalStart | 1209600 | 604800 | completed | `sha256:c945aed775ed79370460c00b8827447589986bd1c1e0285a9910dc1cc9d2a704` | Darwin arm64 | CPython 3.14.3 |

**Orders, missions and the lines' wait**

| Scenario | Seed | Area assignment | Orders due | Completed | Late share | Lateness mean (s) | Lateness max (s) | Mission time A / B / C (s) | Yard wait mean (s) | Rack stock mean / max (pallets) | Line's wait for a pick-up (share) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| SR-01 | 20261129 | AssignAtRelease | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.0 / 56.8 / 42.1 | 0.0 | 1.6 / 6 | 0.259 |
| SR-01 | 20261129 | AssignAtRetrievalStart | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.3 / 56.0 / 42.1 | 0.0 | 3.6 / 6 | 0.248 |
| SR-01 | 20261130 | AssignAtRelease | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.0 / 56.8 / 42.1 | 0.0 | 1.6 / 6 | 0.259 |
| SR-01 | 20261130 | AssignAtRetrievalStart | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.3 / 56.0 / 42.1 | 0.0 | 3.6 / 6 | 0.248 |
| SR-01 | 20261131 | AssignAtRelease | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.0 / 56.8 / 42.1 | 0.0 | 1.6 / 6 | 0.259 |
| SR-01 | 20261131 | AssignAtRetrievalStart | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.3 / 56.0 / 42.1 | 0.0 | 3.6 / 6 | 0.248 |
| SR-02 | 20261129 | AssignAtRelease | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.1 / 56.8 / 42.1 | 0.0 | 1.6 / 6 | 0.319 |
| SR-02 | 20261129 | AssignAtRetrievalStart | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.5 / 56.0 / 42.1 | 0.0 | 3.2 / 6 | 0.307 |
| SR-02 | 20261130 | AssignAtRelease | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.1 / 56.8 / 42.1 | 0.0 | 1.6 / 6 | 0.319 |
| SR-02 | 20261130 | AssignAtRetrievalStart | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.5 / 56.0 / 42.1 | 0.0 | 3.2 / 6 | 0.307 |
| SR-02 | 20261131 | AssignAtRelease | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.1 / 56.8 / 42.1 | 0.0 | 1.6 / 6 | 0.319 |
| SR-02 | 20261131 | AssignAtRetrievalStart | 2 | 2 | 0.000 | 0.0 | 0.0 | 26.5 / 56.0 / 42.1 | 0.0 | 3.2 / 6 | 0.307 |
| SR-03A-D | 20261129 | AssignAtRelease | 5 | 5 | 0.000 | 0.0 | 0.0 | 52.1 / 56.3 / 58.1 | 0.0 | 9.6 / 18 | 0.247 |
| SR-03A-D | 20261129 | AssignAtRetrievalStart | 5 | 5 | 0.000 | 0.0 | 0.0 | 51.8 / 60.8 / 58.1 | 0.0 | 11.2 / 18 | 0.256 |
| SR-03A-D | 20261130 | AssignAtRelease | 5 | 5 | 0.000 | 0.0 | 0.0 | 51.1 / 56.4 / 58.1 | 0.0 | 9.7 / 18 | 0.242 |
| SR-03A-D | 20261130 | AssignAtRetrievalStart | 5 | 5 | 0.000 | 0.0 | 0.0 | 50.0 / 60.7 / 58.1 | 0.0 | 11.2 / 18 | 0.242 |
| SR-03A-D | 20261131 | AssignAtRelease | 5 | 5 | 0.000 | 0.0 | 0.0 | 51.5 / 54.9 / 58.1 | 0.0 | 9.6 / 18 | 0.246 |
| SR-03A-D | 20261131 | AssignAtRetrievalStart | 5 | 5 | 0.000 | 0.0 | 0.0 | 51.3 / 58.1 / 58.1 | 0.0 | 11.2 / 18 | 0.257 |
| SR-04 | 20261129 | AssignAtRelease | 181 | 181 | 0.000 | 0.0 | 0.0 | 36.2 / 102.0 / 56.7 | 46.8 | 16.5 / 99 | 0.136 |
| SR-04 | 20261129 | AssignAtRetrievalStart | 181 | 181 | 0.000 | 0.0 | 0.0 | 36.2 / 101.5 / 56.7 | 44.4 | 21.4 / 103 | 0.136 |
| SR-04 | 20261130 | AssignAtRelease | 171 | 171 | 0.000 | 0.0 | 0.0 | 36.5 / 102.0 / 56.8 | 89.0 | 18.3 / 134 | 0.126 |
| SR-04 | 20261130 | AssignAtRetrievalStart | 171 | 171 | 0.000 | 0.0 | 0.0 | 36.8 / 101.6 / 56.8 | 52.0 | 22.5 / 135 | 0.127 |
| SR-04 | 20261131 | AssignAtRelease | 163 | 163 | 0.000 | 0.0 | 0.0 | 36.1 / 102.1 / 56.7 | 85.4 | 14.8 / 139 | 0.117 |
| SR-04 | 20261131 | AssignAtRetrievalStart | 163 | 163 | 0.000 | 0.0 | 0.0 | 36.5 / 101.6 / 56.7 | 40.5 | 19.0 / 144 | 0.118 |

**Fleets and traffic**

| Scenario | Seed | Area assignment | Utilization by fleet | Traffic waits | Stuck waits | Deadlocks resolved / unresolved | Energy consumed / charged (kWh) |
| --- | ---: | --- | --- | ---: | ---: | --- | --- |
| SR-01 | 20261129 | AssignAtRelease | A 0.267 / B 0.516 / C 0.220 | 0 | 0 | 0 / 0 | - |
| SR-01 | 20261129 | AssignAtRetrievalStart | A 0.265 / B 0.461 / C 0.220 | 0 | 0 | 0 / 0 | - |
| SR-01 | 20261130 | AssignAtRelease | A 0.267 / B 0.516 / C 0.220 | 0 | 0 | 0 / 0 | - |
| SR-01 | 20261130 | AssignAtRetrievalStart | A 0.265 / B 0.461 / C 0.220 | 0 | 0 | 0 / 0 | - |
| SR-01 | 20261131 | AssignAtRelease | A 0.267 / B 0.516 / C 0.220 | 0 | 0 | 0 / 0 | - |
| SR-01 | 20261131 | AssignAtRetrievalStart | A 0.265 / B 0.461 / C 0.220 | 0 | 0 | 0 / 0 | - |
| SR-02 | 20261129 | AssignAtRelease | A 0.272 / B 0.523 / C 0.227 | 0 | 0 | 0 / 0 | 0.2668 / 2.4033 |
| SR-02 | 20261129 | AssignAtRetrievalStart | A 0.270 / B 0.468 / C 0.227 | 0 | 0 | 0 / 0 | 0.2506 / 2.4033 |
| SR-02 | 20261130 | AssignAtRelease | A 0.272 / B 0.523 / C 0.227 | 0 | 0 | 0 / 0 | 0.2668 / 2.4033 |
| SR-02 | 20261130 | AssignAtRetrievalStart | A 0.270 / B 0.468 / C 0.227 | 0 | 0 | 0 / 0 | 0.2506 / 2.4033 |
| SR-02 | 20261131 | AssignAtRelease | A 0.272 / B 0.523 / C 0.227 | 0 | 0 | 0 / 0 | 0.2668 / 2.4033 |
| SR-02 | 20261131 | AssignAtRetrievalStart | A 0.270 / B 0.468 / C 0.227 | 0 | 0 | 0 / 0 | 0.2506 / 2.4033 |
| SR-03A-D | 20261129 | AssignAtRelease | AB 0.563 / C 0.378 | 49 | 0 | 0 / 0 | - |
| SR-03A-D | 20261129 | AssignAtRetrievalStart | AB 0.582 / C 0.378 | 51 | 0 | 0 / 0 | - |
| SR-03A-D | 20261130 | AssignAtRelease | AB 0.553 / C 0.378 | 46 | 0 | 0 / 0 | - |
| SR-03A-D | 20261130 | AssignAtRetrievalStart | AB 0.567 / C 0.378 | 52 | 0 | 0 / 0 | - |
| SR-03A-D | 20261131 | AssignAtRelease | AB 0.549 / C 0.378 | 52 | 0 | 0 / 0 | - |
| SR-03A-D | 20261131 | AssignAtRetrievalStart | AB 0.557 / C 0.378 | 47 | 0 | 0 / 0 | - |
| SR-04 | 20261129 | AssignAtRelease | A 0.206 / B 0.542 / C 0.287 | 2823 | 0 | 0 / 0 | - |
| SR-04 | 20261129 | AssignAtRetrievalStart | A 0.206 / B 0.539 / C 0.287 | 2906 | 0 | 0 / 0 | - |
| SR-04 | 20261130 | AssignAtRelease | A 0.187 / B 0.494 / C 0.268 | 2564 | 0 | 0 / 0 | - |
| SR-04 | 20261130 | AssignAtRetrievalStart | A 0.188 / B 0.492 / C 0.268 | 2620 | 0 | 0 / 0 | - |
| SR-04 | 20261131 | AssignAtRelease | A 0.177 / B 0.469 / C 0.252 | 2453 | 0 | 0 / 0 | - |
| SR-04 | 20261131 | AssignAtRetrievalStart | A 0.179 / B 0.468 / C 0.251 | 2513 | 0 | 0 / 0 | - |

**Reading it.** No run failed, none stood still and none had a deadlock or a stuck wait. The 46 to 52 traffic waits of SR-03A-D and the 2,453 to 2,906 of SR-04 are counts over the fleets. In every pair of rows the orders due and completed are the same and none is late, so the two policies differ in times, waits and stock. `AssignAtRetrievalStart` is the reference set's (`margin_factor` 1 and the dock rule, W103 and W111). Under it the racks hold more: a mean of 3.6 against 1.6 pallets in SR-01, 3.2 against 1.6 in SR-02, 11.2 against 9.6 and 9.7 in SR-03A-D and 19.0 to 22.5 against 14.8 to 18.3 in SR-04 (the maximum the same in SR-01 to SR-03A-D and 1 to 5 pallets higher in SR-04). Fleet B's utilisation in SR-01 and SR-02 is lower (0.461 and 0.468 against 0.516 and 0.523), the B missions of SR-03A-D take longer (58.1 to 60.8 s against 54.9 to 56.4) and those of SR-04 about 0.5 s less; the trucks of SR-04 wait less in the yard (44.4, 52.0 and 40.5 s on average against 46.8, 89.0 and 85.4), since the dock rule spreads the orders over its two docks. The line's wait for a pick-up is shorter in SR-01 and SR-02 (0.248 and 0.307 against 0.259 and 0.319), and within 0.011 of `AssignAtRelease`'s in SR-03A-D and 0.001 in SR-04. These are single plants with a few orders each, not a measurement of the policies: the figures over many runs are those of the companion's §15 (W103, W111: ten seeds of SR-04 and of the realistic plant, and ten more to confirm) and of [Traffic policies under the reference policies](#traffic-policies-under-the-reference-policies). SR-01 and SR-02 print the same figures on the three seeds under each policy, and the same demand trace: their demand is fixed, and the seed only draws the side of a slot, which changes no time. In SR-03A-D the seeds differ in the times of the A and B missions and in the waits, with one demand trace. SR-04 is the load scenario: its service is at its ceiling (every order due is completed, none late, whatever the seed or the policy), so what to read there is the missions' times, the line's wait for a pick-up (`coordinator/pickup_wait_share`, a mean over the lines of their share of the window, W92), the vehicle time and the yard wait, as said above. Under `AssignAtRelease` the line's wait is about 0.26 of the hour in SR-01 with the reservation of W88 (SR-01 as given, an order every 600 s; the 0.425 above is the mean over spacings of 300 to 790 s) and 0.12 to 0.14 of the window in SR-04, where the measurement above found that reservation to cost nothing.

**What to expect on another machine.** Check the hash first: it says whether the demand was the same. The demand of SR-01, SR-02 and SR-03A-D holds no draw (constant interarrival and lead times, a fixed composition), so its trace is expected to have the same hash on every platform and interpreter (the table was measured on one: macOS 27.2.1 on arm64, `sw_vers -productVersion` and `uname -m`, the maths library of which is what W91 turns on); the semantic digests of SR-01, SR-02 and SR-03A on seed 20261129 under `AssignAtRelease` are pinned by the test suite, which the CI runs on Linux, so their figures are expected to agree with the table to the digits printed. The demand of SR-04 is drawn: its hashes are equal across the interpreters measured on one platform and are not guaranteed equal across platforms, because the maths library can differ in the last place of a `log`, and a divergence comes about once in 5,000 orders (W91: the figures and the replay of a trace are in [The demand trace](#the-demand-trace)). Where an SR-04 hash differs from the table's, the orders differ and so do the counts of orders and the means, to the last digit and more; what is expected is the pattern (no failure, no deadlock, no late order, B and C missions of about 102 and 57 s and A missions of about 36 s under both policies, a line's wait of 0.1 to 0.15 of the window, and a rack holding a few pallets more on average under `AssignAtRetrievalStart`), not the digits. A figure that differs where the hash and the interpreter are equal, on the same platform, is a difference in the plant or in your configuration and is worth reporting with the table's columns: scenario, seed, hash, platform and interpreter.

## Failures

A run fails with a `RunFailure` of one kind (R-06): `invalid_decision`, a slot's decision that breaks a rule (F-25); `deadlock`, a cycle of blocked claims that the traffic policy does not resolve (F-30); `battery_depleted`, a drain that would take a battery below zero (E-03); or `stalled`, an instant that never settles or a round that never ends. A failure has one terminal event, `run.failed`, and the run stops with the resources as they were. A long wait is not a deadlock: `traffic.wait_stuck` is counted and does not fail the run, and neither does a truck that waits long in the yard behind an absent earlier one.

The diagnosis, `error.diagnosis`, gives the instant (`time`), the vehicles, missions and positions involved, the resources each vehicle holds and requests, and, by kind:

- `invalid_decision`: the slot, the decision, the violated rule and `inputs`, the view's inputs relevant to the decision. The plant adds to them `rule_id` (the companion id of the rule), `type` (A, B or C), `order` and `area` of the decision, `helpers` (each helper slot asked in the round, with its subject and answers), `dedication` (the truck the decision's vehicle is dedicated to), and, for an order the decision bears on, what the view shows of it: `residual` per SKU, `open_column`, `pick_column`, `drop_position`, `truck` and `dock`. A decision about an A mission has no `order`.
- `battery_depleted`: the vehicle (`vehicles`) and its mission (`missions`), and in `detail`: `cause` (`arc`, `idle`, `empty` or `service`), `purpose` (what the vehicle was doing, `charging` for example), the `arc` (`"B:3->B:2"`, `None` for a drain at a node) and the `node`, the `level` before the drain, the energy `needed`, the `distance`, the `route` (its remaining node ids) and the `mission`. Nothing is clamped and no vehicle is moved or recharged to hide it.
- `deadlock`: `vehicles`, the vehicles of the blocked cycle and those that wait only behind it; `held` and `requested`, the resources each holds and asks for; and `detail["victims_tried"]`, the victims the traffic policy tried. The companion also asks for the missions, positions and loads (R-06); the diagnosis does not fill them yet, so read a vehicle's mission from the vehicle.

**A failed run reports its KPIs over the window up to the failure** (R-08): `[t_0, t_stop]`, with `observed_duration` as the denominator (the stop less the warm-up) and `planned_duration` kept. Orders incomplete at the stop are censored there, not treated as incomplete at `t_1`. A run that fails **before the warm-up ends** has an empty window: every duration-based KPI is absent, `observed_duration` included, every count of `PlantKPIs` is 0, the fleet collectors report nothing (their window was not observed), and nothing uses the planned duration as a denominator.

**A standstill is not a failure** (W82). A run can stand still to its horizon and end as a completed run: a vehicle waits behind another that nothing will move (a stuck wait open to the end), or the slots give no more missions (under [free flow](#traffic-backbones-rows-and-aisles) with `StayInPlace`, a vehicle left in the aisle holds it and retrieval stops; 24 A missions fill SR-01's rack, then no mission is given and no order completes). Its KPIs are those of a plant that stopped, and an experiment averages them with the good replications. Three KPIs point to it: `fleet-<key>/stuck_waits`, 0 when no wait was stuck (W81); `coordinator/traffic_wait_open_max`, the age of the oldest wait open at the end; and `coordinator/time_since_last_mission`. The last pools the three mission types, so it grows only when no mission of any type concludes: in the free-flow case above A missions keep concluding until the rack is full, and there are no waits under free flow. Read `coordinator/b_missions`, `coordinator/c_missions` and `coordinator/orders_due_completed` with it. A large `time_since_last_mission` alone does not show a standstill: a plant with no order to serve concludes no mission either, and the value is large in a lull of the demand (11,411 s in one SR-04 run in which every due order was completed). **A replication with a stuck wait open at its end must be read before it is averaged**: open its trace (a replication recorded at `kpi` level is rerun at `full` level with `simulatte replay REQUEST_ID`; the request id is the replication's and is read from the store, see [Replays](../observe/experiment-reference.md#replays); `replay` prints the result directory, whose trace `run.simtrace` opens with `Trace.open`, see [Reading and verifying a trace](../observe/traces.md#check-a-trace); only a completed replication can be replayed, a failed one has no result and `replay` answers `No committed result to replay`: read its `diagnosis`, or rerun its configuration with the `run` helper) and decide whether it measures the policy or a defect of it. To exclude such replications, filter the completed ones by these KPIs and compute the statistics again. The block below selects a replication with a stuck wait reported and a wait still open at its end (the KPIs cannot tell that the open wait is the stuck one; its trace can), a wait open for at least the last `limit` seconds, and one in which no mission concluded for at least the last `limit` seconds while work was pending (an order of the window not completed, an issued order past its deadline, or a truck in the yard). Without pending work a long time since the last mission is a lull of the demand and is not selected. The `limit` is yours to choose; 600 s is the value measured below:

```python
from simulatte.execution.store import RunStore
from simulatte.experiments import run
from simulatte.statistics import summarize

summary = run("plant.experiment.json")
with RunStore.open(".simulatte") as store:
    replications = store.replication_kpis(summary["run_id"])  # {(configuration, index): {name: value}}, completed only


def had_stuck_waits(kpis):
    """A wait reported stuck in the window, in any fleet, whether or not it cleared."""
    return any(value > 0 for name, value in kpis.items() if name.endswith("/stuck_waits"))


def stood_still(kpis, limit=600.0):
    """A stuck wait reported and a wait open at the end; or a wait open for `limit` s; or no mission concluded for
    `limit` s while work was pending (alone, a long time since the last mission marks a lull of the demand)."""
    open_wait = kpis["coordinator/traffic_wait_open_max"]
    if had_stuck_waits(kpis) and open_wait > 0:
        return True
    if open_wait >= limit:
        return True
    pending = any(
        kpis[f"coordinator/{name}"] > 0
        for name in ("orders_incomplete", "backlog_past_deadline", "yard_wait_open_count")
    )
    return pending and kpis["coordinator/time_since_last_mission"] >= limit


read_first = sorted(key for key, kpis in replications.items() if stood_still(kpis))
print("read before averaging:", read_first)
kept = [
    kpis["coordinator/orders_due_completed"]
    for key, kpis in replications.items()
    if key[0] == 0 and key not in read_first  # the first configuration, without the replications to read
]
print(summarize(kept, level=0.95))
```

The experiment's table and paired comparisons do not apply such a filter: `summarize` and `paired` of `simulatte.statistics` compute them again over the replications you keep (`paired` by replication index). In a by-hand loop, test each run's KPIs the same way before you add them to a mean. The `run` helper of [The first runs](#the-first-runs) returns the plant's KPIs only, so the by-hand test is the `coordinator/` part of `stood_still` (the last two conditions); `had_stuck_waits` reads the fleets' `stuck_waits`, which are in `collectors.traffic[key].scalars()` and not in what `run` returns. **Every name the block reads must be among the experiment's `kpis`, or that list left empty**: an experiment stores only the KPIs it lists, and `stood_still` raises `KeyError` on a replication stored without `coordinator/orders_incomplete`, for one (a list that names them is in [Experiments with a plant](#experiments-with-a-plant)).

**What the filter was measured on** (counts of this release, on a `limit` of 600 s; the records are the survey's, `specs/research/2026-12-02-warehouse-4-data/` of a checkout). A filter that read `time_since_last_mission` alone, as this block did before, flagged 11 of the 50 SR-04 runs of the survey under `WaitOnly` (and 11 of the 50 under the standard policy, where this filter flags 0): each had no wait open, every due order completed, and 64 to 91 issued orders not yet due, the demand having left the plant with nothing to do for 694 to 11,411 s at the end of the five days. This filter flags **0 of those 50**. Over the 2,316 recorded runs of the survey that did not fail (50 record files of SR-01, SR-03A and SR-04 families, horizons from one hour to 37 days; 520 of the runs had work pending at the end, and none of those had more than 49.3 s since its last mission) the old reading flagged 72 and this one flags 1: **1 false positive in 2,316**. It is an SR-03A run of one hour in which fleet C reported a stuck wait at 1,595 s that cleared 3.5 s later, and another wait, 8.2 s old, was open at the end; the first condition cannot tell that the open wait is not the stuck one, as said above. The 71 runs it releases had every due order completed. A run that fails (a deadlock, say) is not among the completed replications this block reads.

The standstills that W82 was written for are three, each reproduced in a bounded run of the plant (SR-01, five orders, one hour except the first): a stuck wait open to the horizon (a vehicle resting where another must pass, `test_w82_a_stuck_wait_open_to_the_horizon`, 600 s: a stuck wait reported and a wait open for 397 s); free flow with the stock `StayInPlace` (no wait; 983.5 s since the last mission, 24 A missions, 2 orders incomplete); and the vehicles left on charging stations by a rest slot that sends only idle vehicles to parking (described with the rest slots above; 1 of 2 orders completed, 528.5 s since the last mission, 1 order incomplete and 1 past its deadline). The filter flags the first two and **misses the third: 1 false negative in 3**, because the hour ended 528.5 s after the last mission and 528.5 is under 600; with a `limit` of 500 or less it is flagged, and no healthy run of the survey with work pending had more than 49.3 s since its last mission, so a `limit` in between is as good on these records. The general limit is that a standstill that begins less than `limit` before the horizon cannot be seen by the idle rule: the same station case run to 7,200 s has 4,128.5 s since the last mission (4 of 5 orders incomplete) and is flagged at 600. Choose a `limit` above the longest pause that a healthy plant with work pending makes (49.3 s in the records) and below the stretch of the window in which you would call a plant stopped; the limit stays yours. The `stood_still` label of the survey's records follows the rule as first written (the idle rule without the pending-work condition), so 71 of its 72 labelled runs are lulls that this filter releases.

What the filter cannot tell apart: a stopped plant whose only unfinished orders have their deadline after the window's end from a lull (`backlog_not_past_deadline`, which the filter does not read, because the 11 SR-04 lulls hold 64 to 91 such orders each), a false negative that was not found in the records and whose count is not measured; and a run in which a stuck wait cleared from one in which it stays, when another wait is open at the end, a false positive (the one above).

A stuck wait that lasts to the horizon is not made a `stalled` failure in 0.19.0: stuck waits also occur and clear in runs that complete, and a new failure kind without a measured criterion would fail good replications. It is listed for the release after, with the measurement it needs (the time a stuck wait that clears lasts, against the age of the waits that stay open in runs that stood still).

**What is not a `RunFailure`** (R-07). A `DemandError`, an invalid configuration and an exception in user or library code, a `KeyError` in one of your slots for instance, end the run as themselves: the replication is in error with its context, no policy is blamed by default, and in an experiment its `failure_kind` is `None`.

## Experiments with a plant

An experiment runs the plant as any decorated model (see [Experiments](../observe/experiments.md)). The configuration is a **declared input file**, scalar parameters override single fields of it, and the warm-up is declared on the decorator. The project below is complete: it runs SR-01 with the configuration, the policies and the five orders of [The first runs](#the-first-runs), in three configurations of one parameter pair, with no battery, a battery of 0.5 kWh and a battery of 0.02 kWh. It has five files in one directory, made with `uv init --bare plantstudy` (a project of `pyproject.toml` alone; a plain `uv init` also makes a `src` package, see below). The first-runs block is one script of your own (`config`, the policies, `controller`, `five_orders` and `run`): keep it as such, because the project's files are cut from it.

**`plant.json`** is the configuration of the first-runs block (`config`, the `vehicle`, `lift` and `constant` lines and the `PlantConfig.from_dict(...)` call, run in the same script), written with the warm-up of the experiment and the two energy values that an active battery needs and an inactive one does not read (X-04, X-13): the experiment's parameters switch the battery on and set its capacity, and the file must carry the rest, or the build fails validation.

```python
config.with_overrides(
    {
        "run.warm_up": 300,
        "run.observation_duration": 3300,
        "energy.consumption_by_meter": 0.0001,
        "energy.charging_rate": 0.001,
    }
).write("plant.json")
```

**`policies.py`** holds the imports of the first-runs block, everything it defines from `class AssignWhenReleasable` to `def controller` (the five policies, `unheld`, `nearest` and `controller(config, rest=None)`), and `five_orders`.

**`model.py`:**

```python
# model.py
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Literal

import simulatte
from policies import controller, five_orders
from simulatte.intralogistics.plant import PlantConfig, build_plant


@dataclass(frozen=True)
class Params:
    energy__battery: Literal["active", "inactive"] = "inactive"
    energy__E_max: float = 1.0


@simulatte.model(params=Params, horizon=3600.0, warmup=300.0, inputs=("plant.json",))
def build(env, layout, params):
    config = PlantConfig.read(Path(__file__).with_name("plant.json"))
    config = config.with_overrides({f.name: getattr(params, f.name) for f in fields(params) if "__" in f.name})
    plant = build_plant(env, config, controller=controller(config), demand=five_orders())
    plant.attach_kpis()
```

**`pyproject.toml`:**

```toml
# pyproject.toml
[project]
name = "plantstudy"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["simulatte"]

[tool.simulatte.bundle]
include = ["model.py", "policies.py"]
```

**`plant.experiment.json`:**

```json
{
  "schema": 1,
  "name": "plant",
  "model": "model.py:build",
  "replications": {"count": 3, "base_seed": 1},
  "configurations": {
    "explicit": [
      {"label": "no battery", "parameters": {}},
      {"label": "0.5 kWh", "parameters": {"energy__battery": "active", "energy__E_max": 0.5}},
      {"label": "0.02 kWh", "parameters": {"energy__battery": "active", "energy__E_max": 0.02}}
    ]
  }
}
```

The `pyproject.toml` above declares the dependency, so there is nothing to `uv add`; with a release of 0.19.0 or later, run it from the project directory:

```bash
uv run simulatte experiment run plant.experiment.json
uv run simulatte experiment results RUN_ID
```

With a checkout of Simulatte installed as [CONTRIBUTING.md](https://github.com/dmezzogori/simulatte/blob/main/CONTRIBUTING.md#trying-a-checkout-from-another-project) describes, write `uv run --no-sync` for every command: a plain `uv run` sees the dependency `simulatte` in this `pyproject.toml` and replaces the checkout with the release on PyPI, which has no plant.

`results` prints a row for every KPI of every configuration (about 150 for a plant), and the replications without a result come at the end, after a line `failures by kind: ...`. List the KPIs you want under `"kpis"` in the experiment file to shorten the table, for example `"kpis": ["coordinator/orders_due_completed", "coordinator/traffic_wait_open_max", "coordinator/time_since_last_mission", "coordinator/orders_incomplete", "coordinator/backlog_past_deadline", "coordinator/yard_wait_open_count", "fleet-A/stuck_waits", "fleet-B/stuck_waits", "fleet-C/stuck_waits"]`; the first is what the `kept` of the block in [Failures](#failures) reads, and the other eight are every name its `stood_still` reads (a plant that shares the AB vehicles has `fleet-AB/stuck_waits` and `fleet-C/stuck_waits`: use the keys of your fleets). A list that leaves one of them out stores no value for it.

The first two configurations complete their three replications. The third fails each of them with `battery_depleted` at 1036.5 s (see the note on `ThresholdThenFull` above), and `results` lists them under "replications without a result" with their kind and instant. The demand is the same five orders in every replication, so the replications of one configuration give the same numbers and their intervals are `degenerate`; a generator that draws from `context.stream(...)`, such as `Steady`, gives replications that differ.

- **What the run captures.** The child process imports only the project's snapshot and the runtime, so the model and its policies must live in the project, and the snapshot holds the files that Git tracks plus those that `[tool.simulatte.bundle] include` matches; an untracked file that is not included is not captured. A project made by a plain `uv init` is a Git project whose files are untracked until you add them, and one made by `uv init --bare` is not a Git project (it then needs `include`, which names what is captured); either way list the model and its modules in `include` (as above) or, in a Git project, `git add` them; without that the run fails with `Selected model is missing from source membership`. `plant.json` is a declared input and needs no entry. A plain `uv init` (current uv) also makes a package, `src/<name>/__init__.py`, with a build system; when the environment holds that package installed, its `src` directory is an import root, and while it is untracked the run fails with only `Snapshot import roots must be existing directories`, though the directory exists. The fix is `git add src`, or `src/<name>/__init__.py` under `include`; `uv init --bare` makes no package. The snapshot rules are in [Studio](../studio/running-a-model.md#what-a-run-captures).
- **The file.** `inputs=("plant.json",)` makes the configuration part of the request.
- **Overrides by `__` names.** A parameter name cannot hold a dot, so `energy__E_max` is the path `energy.E_max`. **`Params` defaults override the file's fields:** every field whose name holds `__` is applied in every run, its default included, and a parameter cannot default to `None`, so a path that should keep the value of `plant.json` must not be a field.
- **The warm-up** is declared on `@simulatte.model(warmup=...)` and equals `run.warm_up` of the file; `run.observation_duration` is the horizon less the warm-up. The driver applies the warm-up to the environment before the build and again after it, so the model calls no `configure_kpis`, and no `Params` field overrides `run.warm_up` or `run.observation_duration`; `build_plant` refuses an environment whose warm-up differs from `run.warm_up`. Nothing checks that the declared `horizon` equals `run.warm_up + run.observation_duration` (the build cannot read it); a model whose two disagree runs to the decorator's horizon, and its `observed_duration` then differs from `planned_duration`.
- **The seed** of replication *i* is `base_seed + i`, shared across configurations, and it is the environment's seed: `run.seed` is not read.
- **KPIs** are replication-level scalars keyed `coordinator/<name>` and `fleet-<key>/<name>`; the experiment's table gives their means and t intervals over the completed replications.
- **Failures.** A failed replication is excluded from every mean, interval and difference and never replaced. `ExperimentReport.failures()` counts them by kind (`{"battery_depleted": 4}`), and `missing()` lists, for each replication without a result, its `configuration` (an index into the run's configurations, not a label; `ExperimentReport.to_dict()["configurations"]` and `experiment status` give the labels), its `index`, its `failure_kind`, the instant `stopped_at`, its `kpis` over the window up to that instant, `observed_duration` included (absent before the warm-up), and its `diagnosis`, the failure's `Diagnosis` as a mapping (`diagnosis["detail"]["arc"]` and `["needed"]` for a `battery_depleted`, the plant's `inputs` for an `invalid_decision`). `paired(baseline, level)` reports in `removed_by_failure` how many pairs of replication indices a failure removed. A replication that ends in a `DemandError` or another exception is missing too, with `failure_kind` `None`, no instant, no KPIs and no diagnosis, and removes no pair from `removed_by_failure`; its message is `Missing.error` (`error` in `--json`) and its exception's type `Missing.exception`, and the text output of `experiment results` prints both in an `errors:` section after the table of replications without a result (`Raises/base, replication 3: KeyError: 'my bug on order order-6'`). With a failed replication, compare the configurations through the paired rows (`--baseline`): each pointwise row is over the replications that its configuration completed, and the text says so under the table when they differ.
- **The demand trace** of a replication that fails is not published as an artifact.

**The demand of each replication.** Every replication with a result publishes its demand trace to `.simulatte/results/<attempt>/artifacts/demand-trace.jsonl` of the project (`<attempt>` is the replication's `attempt` in `experiment results --json`), and the hash of that file is the trace's `sha256`, the identity of the demand (W91). `experiment results` lists it for each replication: in `--json` as `item["artifacts"]["demand-trace.jsonl"]` of each entry of `replications`, and in the text output in a table by replication index, ended by the line `demand-trace.jsonl: the same in every configuration at each index` when the configurations faced one demand at every index, or the indices at which they did not. Two configurations are comparable replication by replication only when their hashes are equal at each index; the same check in Python:

```python
from simulatte.execution.store import RunStore

with RunStore.open(".simulatte") as store:
    published = store.replication_artifacts("RUN_ID")  # every replication with a result, uncapped
demands = {}  # replication index -> the hashes of the demand traces of the configurations with a result
for (configuration, index), files in published.items():
    if "demand-trace.jsonl" in files:
        demands.setdefault(index, set()).add(files["demand-trace.jsonl"])
print(bool(demands) and all(len(hashes) == 1 for hashes in demands.values()))  # True: one demand at each index
```

`replication_artifacts` gives the bare hexadecimal digest, without the `sha256:` of the results; it reads every replication, where `--json` and `to_dict()` list the first 1,000 (`replications_total` counts them all) and the text's verdict then says "at each listed index".

A comparison that you publish names the hashes of its demand traces, by replication index, so that a reader can check that a rerun faced the same demand and can replay it from the trace (`DemandTrace.read` on the published file).

## Where the model ends

- The plant's topology is fixed: lines, a rack block, staging areas, docks, three interfaces, parking and charging below. Orders of 1 to 33 pallets, one pallet per vehicle, staging areas of 3 rows by 11 columns whatever `Q` is, one truck per dock, vehicles that are points and free passing on a two-lane backbone ([issue #115](https://github.com/dmezzogori/simulatte/issues/115)). Battery swap, consumption while lifting or idle, diagonal interface movements, parking areas at positions given by hand, a truck-admission slot, revocation of an area assignment and a battery check before a mission are outside this release.
- The traffic limits above, the vehicle-length limit and a transverse warehouse with `cross_aisle_capacity` 1 are the known ways a plant run fails or stalls without any rule of yours being broken; the second pinned shape of the first limit is unmeasured under `StandardTrafficPolicy`.
- Demand drawn by a generator is equal for a seed across the interpreters measured on one platform and not guaranteed across platforms (the maths library, W91); use a trace to compare runs on several, and name the trace's hash in what you publish.
- The sizer's formulas are nominal estimates, not predictions of simulated times.
