# Tutorial: run a plant and compare two policies

This tutorial builds a study of the plant warehouse from an empty file. You run a small plant with named
policies, read its KPIs, replace one policy by another, write a retrieval policy of your own, and compare it
with a named one over ten replications.

After it you can run any plant configuration, choose and write policies, and tell a difference between two
policies from the noise of the demand.

You need Simulatte [installed](../introduction/installation.md) and some Python. Read the
[overview](index.md) first: it says what the lines, the rack, the staging areas, the docks and the three fleets
do. Steps 1 to 4 also run in your browser: press **Run** on a block. Step 5 needs a project made with
[uv](https://docs.astral.sh/uv/).

## 1. Run a plant with named policies

Make an empty directory and, in it, a file `plant.py`:

```python { .run }
from simulatte.intralogistics.plant import (
    Dist,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)

config = sr01_config().with_overrides(
    {
        "demand.order_interarrival_time": Dist.uniform(200, 1200),  # an order every 200 to 1200 s
        "run.observation_duration": 4 * 3600,  # four hours
        "run.seed": 4,
    }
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
plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
plant.run()

orders = plant.orders()
print(f"t = {env.now:.0f} s: {len(orders)} orders issued, {sum(order.completed for order in orders)} completed")
first = orders[0]
print(f"order 1: {first.quantity} pallets, issued at {first.issue:.0f} s, truck due at {first.appointment:.0f} s")
print(f"order 1: loaded at {first.loading_end:.0f} s, deadline {first.deadline:.0f} s")
```

Run it with `python plant.py`:

```text
t = 14400 s: 21 orders issued, 19 completed
order 1: 6 pallets, issued at 872 s, truck due at 2072 s
order 1: loaded at 2324 s, deadline 2672 s
```

The program has four parts:

- **The configuration.** `sr01_config()` returns the small reference plant: one production line, a rack of 24
  slots, one dock with two staging areas and one vehicle in each of the fleets A, B and C. Each order is six
  pallets. `with_overrides` returns a copy with three values changed, each named by its path in the
  configuration. [Configuration](reference/configuration.md) lists every path.
- **The controller.** A plant has nine slots and no default for any of them. `plant_controller` fills
  each slot with the named policy you give. The battery of this plant is off, so the ninth slot, `charging`,
  stays empty. [Reference policies](reference/policies.md) says what each name does.
- **The plant.** `plant_environment(config)` makes the environment with the configuration's seed.
  `build_plant` checks the configuration and the controller, then builds the network, the holders and the
  fleets. `builtin_demand` is the plant's own order generator, and `FixedComposer` gives every order the
  composition that this configuration fixes, four pallets of one SKU and two of another.
- **The run.** `plant.run()` runs to the end of the observed window, here four hours, and `plant.orders()` lists
  the orders issued so far.

The first order shows the life of an order. It is issued at 872 s with a truck due 1200 s later. Its truck is
loaded at 2324 s, before the deadline, so the order is not late.

## 2. Read the KPIs

Counting orders by hand does not go far. `plant.attach_kpis()` attaches the plant's collectors, which measure
over the observed window. Attach them before `plant.run()` and replace the prints, so that the end of the program
becomes:

```python
collectors = plant.attach_kpis()  # new: before the run
plant.run()

kpis = collectors.plant.scalars()  # new
for name in ("orders_due", "orders_due_completed", "late_share", "b_mission_time_mean", "rack_occupancy_mean"):
    print(f"{name}: {kpis[f'coordinator/{name}']:.2f}")
for key, fleet in collectors.fleets.items():
    print(f"fleet {key} utilization: {fleet.scalars()[f'fleet-{key}/utilization']:.2f}")
```

The whole program is now:

```python { .run }
from simulatte.intralogistics.plant import (
    Dist,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)

config = sr01_config().with_overrides(
    {
        "demand.order_interarrival_time": Dist.uniform(200, 1200),
        "run.observation_duration": 4 * 3600,
        "run.seed": 4,
    }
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
plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
collectors = plant.attach_kpis()  # new: before the run
plant.run()

kpis = collectors.plant.scalars()  # new
for name in ("orders_due", "orders_due_completed", "late_share", "b_mission_time_mean", "rack_occupancy_mean"):
    print(f"{name}: {kpis[f'coordinator/{name}']:.2f}")
for key, fleet in collectors.fleets.items():
    print(f"fleet {key} utilization: {fleet.scalars()[f'fleet-{key}/utilization']:.2f}")
```

```text
orders_due: 18.00
orders_due_completed: 18.00
late_share: 0.00
b_mission_time_mean: 55.00
rack_occupancy_mean: 4.22
fleet A utilization: 0.30
fleet B utilization: 0.50
fleet C utilization: 0.35
```

`collectors.plant` holds the plant's KPIs, each named `coordinator/<name>`, and `collectors.fleets` one
collector for each fleet. The five KPIs printed here are the ones to read first:

| KPI | Meaning |
|---|---|
| `orders_due` | the orders whose deadline falls in the window |
| `orders_due_completed` | those of them that were completed |
| `late_share` | the share of the completed ones whose truck was loaded after the deadline |
| `b_mission_time_mean` | the mean time of a mission of fleet B, rack to staging area, in seconds |
| `rack_occupancy_mean` | the mean number of pallets in the rack |

Step 1 counted 19 completed orders and this step counts 18, because an order completed in the window whose
deadline falls after its end is not among the orders due. A fleet's `utilization` is the share of the window in
which its vehicles were busy. The plant has more than 70 KPIs: [KPIs](reference/kpis.md) defines each.

## 3. Replace a named policy

The area assignment policy decides when an order gets its staging area. `AssignAtRetrievalStart` waits until
fleet B must start retrieving for the pallets to be staged in time. The other named policy of the slot,
`AssignAtRelease`, gives the area as soon as production of the order may start.

To compare the two, move the run into a function that takes the slots to replace. Replace the file with:

```python { .run }
from simulatte.intralogistics.plant import (
    Dist,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)

config = sr01_config().with_overrides(
    {
        "demand.order_interarrival_time": Dist.uniform(200, 1200),
        "run.observation_duration": 4 * 3600,
        "run.seed": 4,
    }
)
NAMES = {
    "area_assignment": "AssignAtRetrievalStart",
    "storage": "RandomNearestSlot",
    "retrieval": "FifoPallet",
    "missions_ab": "OldestRequestNearestVehicle",
    "missions_c": "ByAssignmentNearestVehicle",
    "rest": "NearestParking",
    "traffic": "WaitOnly",
    "routing": "ShortestDistanceRouter",
}
SHOWN = ("orders_due_completed", "late_share", "b_mission_time_mean", "rack_occupancy_mean", "staging_pallets_mean")


def run(**slots):
    """One run of the plant with the named policies, except the slots given; its KPIs."""
    env = plant_environment(config)
    controller = plant_controller(**(NAMES | slots))
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    collectors = plant.attach_kpis()
    plant.run()
    return collectors.plant.scalars()


def compare(first, second):
    """Print the KPIs of two runs side by side."""
    for name in SHOWN:
        print(f"{name:22} {first[f'coordinator/{name}']:8.2f} {second[f'coordinator/{name}']:8.2f}")


compare(run(), run(area_assignment="AssignAtRelease"))
```

```text
orders_due_completed      18.00    18.00
late_share                 0.00     0.00
b_mission_time_mean       55.00    55.90
rack_occupancy_mean        4.22     2.06
staging_pallets_mean       5.23     7.02
```

The first column is the run of step 2 and the second the run with `AssignAtRelease`. Both complete the same
orders, none late. The pallets wait in a different place: with `AssignAtRelease` the rack holds half as many
and the staging areas hold more, because a pallet can go to its area as soon as it is stored.

Both runs have the same seed, so they face the same orders: the difference comes from the policy.

## 4. Write a retrieval policy

When fleet B needs a pallet of a SKU for an order, the retrieval policy says which one. `FifoPallet` answers
the pallet that entered the rack first. A policy of your own is a class with one method,
`choose(view, order, sku)`, that returns the candidate pallets, best first.

The policy below prefers a pallet on the lowest level, which needs no lift, and among those the one nearest to
the order's staging area. Add the class above `run`:

```python
class LowestThenNearest:
    """Retrieval: the pallets of a SKU, lowest rack level first, then nearest to the order's staging area."""

    def choose(self, view, order, sku):
        destination = view.drop_position(order)  # where the order's next pallet goes
        if destination is None:
            return []
        return sorted(
            view.stock(sku),
            key=lambda pallet: (
                view.level_height(pallet.holder),
                view.distance(pallet.holder, destination, loaded=True),
                view.ordinal(pallet),
            ),
        )
```

Then change the last line, to compare the named policy with yours:

```python
compare(run(), run(retrieval=LowestThenNearest()))
```

The whole program is now:

```python { .run }
from simulatte.intralogistics.plant import (
    Dist,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    plant_environment,
    sr01_config,
)

config = sr01_config().with_overrides(
    {
        "demand.order_interarrival_time": Dist.uniform(200, 1200),
        "run.observation_duration": 4 * 3600,
        "run.seed": 4,
    }
)
NAMES = {
    "area_assignment": "AssignAtRetrievalStart",
    "storage": "RandomNearestSlot",
    "retrieval": "FifoPallet",
    "missions_ab": "OldestRequestNearestVehicle",
    "missions_c": "ByAssignmentNearestVehicle",
    "rest": "NearestParking",
    "traffic": "WaitOnly",
    "routing": "ShortestDistanceRouter",
}
SHOWN = ("orders_due_completed", "late_share", "b_mission_time_mean", "rack_occupancy_mean", "staging_pallets_mean")


class LowestThenNearest:
    """Retrieval: the pallets of a SKU, lowest rack level first, then nearest to the order's staging area."""

    def choose(self, view, order, sku):
        destination = view.drop_position(order)  # where the order's next pallet goes
        if destination is None:
            return []
        return sorted(
            view.stock(sku),
            key=lambda pallet: (
                view.level_height(pallet.holder),
                view.distance(pallet.holder, destination, loaded=True),
                view.ordinal(pallet),
            ),
        )


def run(**slots):
    """One run of the plant with the named policies, except the slots given; its KPIs."""
    env = plant_environment(config)
    controller = plant_controller(**(NAMES | slots))
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    collectors = plant.attach_kpis()
    plant.run()
    return collectors.plant.scalars()


def compare(first, second):
    """Print the KPIs of two runs side by side."""
    for name in SHOWN:
        print(f"{name:22} {first[f'coordinator/{name}']:8.2f} {second[f'coordinator/{name}']:8.2f}")


compare(run(), run(retrieval=LowestThenNearest()))
```

```text
orders_due_completed      18.00    18.00
late_share                 0.00     0.00
b_mission_time_mean       55.00    54.69
rack_occupancy_mean        4.22     4.18
staging_pallets_mean       5.23     5.26
```

The policy reads the plant only through `view`, a [`PlantView`](reference/view.md):

- `view.stock(sku)` lists the pallets of the SKU that a mission may take;
- `view.drop_position(order)` is the position of the staging area where the order's next pallet goes;
- `view.level_height(position)` is the height of a rack slot, 0 on the floor;
- `view.distance(origin, destination, loaded=True)` is the length of the route between two positions, in
  metres;
- `view.ordinal(pallet)` is the pallet's order of creation, a last key that makes the sort deterministic.

You pass the object where a name was: `run(retrieval=LowestThenNearest())`. The plant checks every answer. A pallet
that is not in `view.stock(sku)`, or one given twice, fails the run with a
[`RunFailure`](reference/failures.md#invalid_decision) of kind `invalid_decision`; the plant never corrects an
answer.

In this run the mean B mission is 0.3 s shorter with your policy. One run is one sample: the next step finds
out whether the difference holds.

## 5. Compare over replications

An experiment runs a model in several configurations, each over several replications, and reports the
differences with confidence intervals. Replication *i* has the same seed in every configuration, so both
policies face the same orders at each replication, as in step 4.

An experiment needs the model in a file of its own, in a project. In the same directory, write `model.py`. It
holds your policy and a function that builds the plant in the environment it is given. The decorator
declares the parameter and the horizon, and the experiment runs the model:

```python
# file: model.py
from dataclasses import dataclass

import simulatte
from simulatte.intralogistics.plant import (
    Dist,
    FixedComposer,
    build_plant,
    builtin_demand,
    plant_controller,
    sr01_config,
)

HOURS = 4


class LowestThenNearest:
    """Retrieval: the pallets of a SKU, lowest rack level first, then nearest to the order's staging area."""

    def choose(self, view, order, sku):
        destination = view.drop_position(order)  # where the order's next pallet goes
        if destination is None:
            return []
        return sorted(
            view.stock(sku),
            key=lambda pallet: (
                view.level_height(pallet.holder),
                view.distance(pallet.holder, destination, loaded=True),
                view.ordinal(pallet),
            ),
        )


@dataclass(frozen=True)
class Params:
    retrieval: str = "FifoPallet"  # a named retrieval policy, or "LowestThenNearest"


@simulatte.model(params=Params, horizon=HOURS * 3600.0, warmup=0.0)
def build(env, layout, params):
    config = sr01_config().with_overrides(
        {"demand.order_interarrival_time": Dist.uniform(200, 1200), "run.observation_duration": HOURS * 3600}
    )
    retrieval = LowestThenNearest() if params.retrieval == "LowestThenNearest" else params.retrieval
    controller = plant_controller(
        area_assignment="AssignAtRetrievalStart",
        storage="RandomNearestSlot",
        retrieval=retrieval,
        missions_ab="OldestRequestNearestVehicle",
        missions_c="ByAssignmentNearestVehicle",
        rest="NearestParking",
        traffic="WaitOnly",
        routing="ShortestDistanceRouter",
    )
    plant = build_plant(env, config, controller=controller, demand=builtin_demand(composer=FixedComposer()))
    plant.attach_kpis()
```

The experiment calls `build` once for each replication, with three arguments: `env` is the environment of that
replication, already seeded; `layout` is `env.layout`, which this model does not use, since `build_plant` lays
the plant out itself; `params` is a `Params` with the values of the configuration.

Then `pyproject.toml`, which makes the directory a project and says which files a run captures:

```toml
# file: pyproject.toml
[project]
name = "plant-tutorial"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["simulatte"]

[tool.simulatte.bundle]
include = ["model.py"]
```

Then the experiment, `retrieval.experiment.json`: two configurations of the parameter, ten replications each,
and the KPIs to report.

```json
{
  "schema": 1,
  "name": "retrieval",
  "model": "model.py:build",
  "replications": {"count": 10, "base_seed": 1},
  "configurations": {
    "explicit": [
      {"label": "FifoPallet", "parameters": {"retrieval": "FifoPallet"}},
      {"label": "LowestThenNearest", "parameters": {"retrieval": "LowestThenNearest"}}
    ]
  },
  "kpis": ["coordinator/orders_due_completed", "coordinator/b_mission_time_mean", "coordinator/dock_stay_mean"]
}
```

These three blocks have no Run button, because an experiment starts worker processes. Run the experiment from
the directory:

```bash
uv run simulatte experiment run retrieval.experiment.json
```

It takes about fifteen seconds. The first line it prints holds the id of the run, shown here as `<run id>`, and
the table counts the replications by state:

```text
retrieval <run id> completed
configuration	pending	dispatched	succeeded	failed	lost	cancelled	reused
FifoPallet/base	0	0	10	0	0	0	0
LowestThenNearest/base	0	0	10	0	0	0	0
```

The experiment names a configuration by its label and its layout variant, joined by `/`. This experiment lists
no layout variants, so it has the one of the project, labelled `base`, and the two configurations are
`FifoPallet/base` and `LowestThenNearest/base`.

Ask for the results with the first configuration as the baseline. Write the id from the first line of the output
above in place of `RUN_ID`:

```bash
uv run simulatte experiment results RUN_ID --baseline "FifoPallet/base"
```

```text
retrieval <run id> completed
pointwise 95 % t intervals
configuration           kpi                                 succeeded    n      mean    half-width     lower     upper  state
----------------------  --------------------------------  -----------  ---  --------  ------------  --------  --------  -------
FifoPallet/base         coordinator/b_mission_time_mean            10   10   55.7891     0.274471    55.5146   56.0635  ok
FifoPallet/base         coordinator/dock_stay_mean                 10   10  252.899      0.09136    252.808   252.991   ok
FifoPallet/base         coordinator/orders_due_completed           10   10   17          1.11844     15.8816   18.1184  ok
LowestThenNearest/base  coordinator/b_mission_time_mean            10   10   54.8992     0.371326    54.5279   55.2706  ok
LowestThenNearest/base  coordinator/dock_stay_mean                 10   10  252.909      0.0766721  252.833   252.986   ok
LowestThenNearest/base  coordinator/orders_due_completed           10   10   17          1.11844     15.8816   18.1184  ok

paired differences, configuration - FifoPallet/base: pointwise 95 % t intervals
configuration           kpi                                 n       mean    half-width       lower       upper  state         missing    removed_by_failure
----------------------  --------------------------------  ---  ---------  ------------  ----------  ----------  ----------  ---------  --------------------
LowestThenNearest/base  coordinator/b_mission_time_mean    10  -0.889846     0.292573   -1.18242    -0.597273   ok                  0                     0
LowestThenNearest/base  coordinator/dock_stay_mean         10   0.01         0.0226216  -0.0126216   0.0326216  ok                  0                     0
LowestThenNearest/base  coordinator/orders_due_completed   10   0            0           0           0          degenerate          0                     0
```

A list of the demand of each replication follows the tables; it is left out here.

The first table has a row for each configuration and KPI: the mean over the ten replications and a 95 %
confidence interval. The intervals of the two policies for `b_mission_time_mean` overlap, so this table alone
does not separate them.

The second table is the one to read. Each row is the **paired difference**, your policy minus the baseline,
taken replication by replication:

- **`b_mission_time_mean`**: -0.89 s, with an interval from -1.18 to -0.60. The interval excludes 0, so your
  policy shortens the B missions. Pairing removes the variation of the demand, which is why this interval is
  narrow where the two of the first table overlap.
- **`dock_stay_mean`**: +0.01 s, with an interval that contains 0. The time a truck spends at the dock shows no
  difference.
- **`orders_due_completed`**: the difference is 0 in every pair, and the row is marked `degenerate`. An interval
  of zero width says that the ten pairs agree, not that the estimate is precise.

So the policy does what it was written for, and the orders are served as before: in a plant this small, fleet B
is not what limits the trucks.

## Where next

- **More about experiments.** [Run a plant experiment](how-to/run-an-experiment.md) reads a configuration from
  a file, varies its fields, and handles replications that fail.
- **Other slots.** [Write a decision slot](how-to/write-a-decision-slot.md) writes an area assignment policy,
  and the example [A policy of your own in every slot](examples/plant-warehouse.md) the missions policies too.
- **A larger plant.** [Size a plant](how-to/size-a-plant.md) computes the lines, docks, rack and vehicles for
  a demand, and [A realistic plant](examples/plant-realistic.md) runs one with 22 vehicles.
- **Demand of your own.** [Use your own demand and demand traces](how-to/demand-and-traces.md).
- **See a run.** Record it as the [overview's first plant](index.md#a-first-plant) does and open it in
  [Studio](../studio/index.md).
